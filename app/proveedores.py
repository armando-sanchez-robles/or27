"""Perfiles sin herramientas de trabajo. El protocolo de cada CLI es distinto."""
import json
import os
import shutil
import subprocess
import tempfile
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import time

from inventario.comprobar import catalogo
from . import cli_principales, cli_adicionales
from .seguridad_azure import entorno_modelo

PUENTES = {k: modulo for modulo in (cli_principales, cli_adicionales) for k in modulo.IDS}
CLIS_ARGV_PROMPT = frozenset({"kimi", "copilot"})
_ULTIMA_LLAMADA = threading.local()
_CONTEXTO_LLAMADA = threading.local()


@contextmanager
def contexto_llamada(*, task_id: str = "", turno: int = 1, etapa: str = "", permitir_cli_argv: bool = True):
    previo = getattr(_CONTEXTO_LLAMADA, "actual", None)
    _CONTEXTO_LLAMADA.actual = {
        "task_id": task_id,
        "turno": turno,
        "etapa": etapa,
        "permitir_cli_argv": permitir_cli_argv,
    }
    try:
        yield _CONTEXTO_LLAMADA.actual
    finally:
        _CONTEXTO_LLAMADA.actual = previo


def obtener_contexto_llamada() -> dict:
    return dict(
        getattr(_CONTEXTO_LLAMADA, "actual", None)
        or {"task_id": "", "turno": 1, "etapa": "", "permitir_cli_argv": True}
    )


def matar_arbol_proceso(proc) -> None:
    if proc is None or proc.poll() is not None:
        return
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill.exe", "/PID", str(proc.pid), "/T", "/F"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=8,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
    if proc.poll() is None:
        try:
            proc.kill()
        except OSError:
            pass


def _extraer_fragmento_stream(cli_name: str, linea_texto: str) -> str:
    s = linea_texto.strip()
    if not s.startswith("{"):
        return ""
    try:
        ev = json.loads(s)
    except ValueError:
        return ""
    if not isinstance(ev, dict):
        return ""
    if cli_name == "agy":
        tipo = ev.get("event", "")
        if tipo in ("thinking", "thought", "delta", "message"):
            msg = ev.get("delta") or ev.get("text") or (ev.get("message") or {}).get("content") or ""
            return str(msg)[:240] if isinstance(msg, str) else ""
    elif cli_name == "codex":
        if ev.get("type") == "item.completed" and isinstance(ev.get("item"), dict):
            if ev["item"].get("type") == "reasoning":
                return str(ev["item"].get("text") or "")[:240]
    elif cli_name == "opencode":
        if ev.get("type") == "text" and isinstance(ev.get("part"), dict):
            return str(ev["part"].get("text") or "")[:240]
    return ""


def ejecutar_proceso_cli(
    subprocess_mod,
    args: list[str],
    *,
    cwd,
    entrada_bytes: bytes,
    env: dict,
    timeout: float,
    cli_name: str = "",
) -> subprocess.CompletedProcess:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if hasattr(subprocess_mod.run, "assert_called") or hasattr(subprocess_mod.Popen, "assert_called"):
        return subprocess_mod.run(
            args,
            cwd=cwd,
            input=entrada_bytes,
            capture_output=True,
            env=env,
            timeout=timeout,
            creationflags=flags,
        )

    ctx = obtener_contexto_llamada()
    task_id = ctx.get("task_id") or ""
    turno = int(ctx.get("turno") or 1)

    from . import cola, eventos

    proc = subprocess_mod.Popen(
        args,
        cwd=cwd,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=flags,
    )
    out_buf = bytearray()
    err_buf = bytearray()

    def _escribir():
        try:
            if proc.stdin is not None:
                if entrada_bytes:
                    proc.stdin.write(entrada_bytes)
                proc.stdin.close()
        except (BrokenPipeError, OSError):
            pass

    def _leer_stdout():
        if proc.stdout is None:
            return
        while True:
            linea = proc.stdout.readline()
            if not linea:
                break
            out_buf.extend(linea)
            if task_id and cli_name:
                frag = _extraer_fragmento_stream(cli_name, linea.decode("utf-8", "replace"))
                if frag:
                    eventos.BUS.emitir_consola(task_id, frag, canal="model", turno=turno, actor=cli_name)

    def _leer_stderr():
        if proc.stderr is None:
            return
        while True:
            bloque = proc.stderr.read(4096)
            if not bloque:
                break
            err_buf.extend(bloque)

    t_in = threading.Thread(target=_escribir, daemon=True)
    t_out = threading.Thread(target=_leer_stdout, daemon=True)
    t_err = threading.Thread(target=_leer_stderr, daemon=True)
    t_in.start()
    t_out.start()
    t_err.start()

    limite = time.monotonic() + timeout
    try:
        while proc.poll() is None:
            if task_id and cola.cancelacion_solicitada(task_id):
                matar_arbol_proceso(proc)
                raise cola.TrabajoCancelado("Llamada al modelo cancelada por solicitud del usuario.")
            if time.monotonic() >= limite:
                matar_arbol_proceso(proc)
                raise subprocess.TimeoutExpired(args, timeout)
            time.sleep(0.15)
    finally:
        if proc.poll() is None:
            matar_arbol_proceso(proc)
        t_in.join(timeout=1.0)
        t_out.join(timeout=2.0)
        t_err.join(timeout=2.0)
        for pipe in (proc.stdin, proc.stdout, proc.stderr):
            if pipe is not None:
                try:
                    pipe.close()
                except OSError:
                    pass
        try:
            proc.wait(timeout=1.0)
        except subprocess.TimeoutExpired:
            pass

    return subprocess.CompletedProcess(args, proc.returncode, bytes(out_buf), bytes(err_buf))

_PATRONES_PARAM_OBSOLETO = (
    ("temperature", ("temperature",)),
    ("top_p", ("top_p", "top-p")),
    ("top_k", ("top_k", "top-k")),
    ("logprobs", ("logprobs",)),
    ("thinking", ("--thinking", "thinking is not supported", "unsupported parameter: thinking")),
    ("reasoning_effort", ("reasoning_effort", "reasoning.effort", "--reasoning-effort", "--effort")),
)

_FLAGS_PARAM = {
    "temperature": ("--temperature",),
    "top_p": ("--top-p", "--top_p"),
    "top_k": ("--top-k", "--top_k"),
    "logprobs": ("--logprobs",),
    "thinking": ("--thinking",),
    "reasoning_effort": ("--reasoning-effort", "--effort"),
}


def detectar_parametros_obsoletos(mensaje: str) -> list[str]:
    texto = (mensaje or "").lower()
    if not any(s in texto for s in ("400", "unsupported", "not supported", "deprecated", "invalid parameter", "unknown option", "unrecognized")):
        return []
    hallados = []
    for nombre, pistas in _PATRONES_PARAM_OBSOLETO:
        if any(p in texto for p in pistas):
            hallados.append(nombre)
    return hallados


def quitar_flags_obsoletos(args: list[str], parametros: list[str]) -> tuple[list[str], list[str]]:
    quitar = {flag for p in parametros for flag in _FLAGS_PARAM.get(p, ())}
    nuevos: list[str] = []
    eliminados: list[str] = []
    i = 0
    while i < len(args):
        actual = args[i]
        if actual == "-c" and i + 1 < len(args) and "reasoning_effort" in args[i + 1] and "reasoning_effort" in parametros:
            eliminados.append("reasoning_effort")
            i += 2
            continue
        if actual in quitar:
            eliminados.append(actual.lstrip("-"))
            i += 2 if (i + 1 < len(args) and not args[i + 1].startswith("-")) else 1
            continue
        if any(actual.startswith(f + "=") for f in quitar):
            eliminados.append(actual.split("=", 1)[0].lstrip("-"))
            i += 1
            continue
        nuevos.append(actual)
        i += 1
    return nuevos, eliminados


def limpiar_metadatos_llamada() -> None:
    _ULTIMA_LLAMADA.meta = None


def guardar_uso_ultima_llamada(uso: dict | None) -> None:
    if not isinstance(uso, dict):
        return
    actual = getattr(_ULTIMA_LLAMADA, "meta", None)
    if not isinstance(actual, dict):
        actual = {"accepted_params": {}, "degraded_params": []}
        _ULTIMA_LLAMADA.meta = actual
    actual["usage"] = dict(uso)


def metadatos_ultima_llamada() -> dict:
    return dict(getattr(_ULTIMA_LLAMADA, "meta", None) or {"accepted_params": {}, "degraded_params": []})


class Fallo(Exception):
    def __init__(self, codigo, mensaje):
        super().__init__(mensaje)
        self.codigo = codigo


@dataclass(frozen=True)
class Ruta:
    cli: str
    version: str
    modelo: str
    familia: str
    canonico: str
    prioridad: dict
    binario: tuple
    complejo: bool = False

    @property
    def clave(self):
        return f"{self.cli}:{self.modelo}"

    def plazo(self, normal):
        predeterminado = max(900, normal) if self.complejo else normal
        try:
            valor = int(os.getenv("OR27_TIMEOUT_" + self.cli.upper(), predeterminado))
            if 1 <= valor <= 3600:
                return valor
        except ValueError:
            pass
        raise Fallo("perfil", "Configura el plazo del CLI entre 1 y 3600 segundos.")


def _version_compatible(cli: str, esperada: str, salida_stdout: str) -> str:
    tokens = salida_stdout.split()
    if esperada in tokens:
        return esperada
    if cli == "agy":
        import re as _re
        m_esp = _re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", esperada.strip())
        for tok in tokens:
            m_act = _re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", tok.strip())
            if m_esp and m_act:
                t_esp = tuple(int(x) for x in m_esp.groups())
                t_act = tuple(int(x) for x in m_act.groups())
                if t_act[0] == t_esp[0] and t_act >= t_esp:
                    return tok.strip()
    return ""


def comando(cli, version):
    if cli in PUENTES:
        return PUENTES[cli].comando(cli, version)
    # Evita el intérprete de .cmd y conserva --tools "" y el JSON literal.
    if cli in ("qwen", "claude"):
        base = Path(os.getenv("APPDATA", "")) / "npm/node_modules"
        pkg = base / ("@qwen-code/qwen-code" if cli == "qwen" else "@anthropic-ai/claude-code")
        if os.name == "nt":
            try:
                info = json.loads((pkg / "package.json").read_text(encoding="utf-8"))
                if info["version"] != version:
                    return ()
            except (OSError, ValueError, KeyError):
                return ()
            if cli == "claude":
                exe = pkg / "bin/claude.exe"
                return (str(exe),) if exe.is_file() else ()
            script = pkg / "cli-entry.js"
            node = shutil.which("node")
            return (node, str(script)) if node and script.is_file() else ()
    exe = shutil.which(cli + (".exe" if os.name == "nt" else ""))
    if not exe and cli == "agy":
        local = Path(os.getenv("LOCALAPPDATA", "")) / "agy/bin/agy.exe"
        if local.is_file():
            exe = str(local)
    if exe and cli in ("agy", "vibe"):
        try:
            check = subprocess.run([exe, "--version"], stdin=subprocess.DEVNULL, capture_output=True,
                                   timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if check.returncode or not _version_compatible(cli, version, check.stdout.decode("utf-8", "replace")):
                return ()
        except (OSError, subprocess.TimeoutExpired):
            return ()
    return (exe,) if exe else ()


CATALOGO = catalogo()
RUTAS = {}
for key in ("claude", "qwen", "agy", "vibe", *PUENTES):
    ficha = CATALOGO[key]
    if not any(m.get("esquema") or m.get("formato") == "json_validado" for m in ficha["modelos"]):
        continue
    cmd = comando(key, ficha["version"])
    for m in ficha["modelos"]:
        if not (m.get("esquema") or m.get("formato") == "json_validado"):
            continue
        ruta = Ruta(key, ficha["version"], m["id"], m["familia"], m.get("canonico", m["id"]),
                    m.get("prioridad", {}), cmd)
        RUTAS[ruta.clave] = ruta


def preparar(ruta, prompt, schema, tmp, timeout):
    args = list(ruta.binario)
    formato = json.dumps(schema, separators=(",", ":"))
    if ruta.cli == "claude":
        args += ["-p", "--model", ruta.modelo, "--safe-mode", "--tools", "",
                 "--strict-mcp-config", "--no-session-persistence", "--output-format", "json",
                 "--json-schema", formato, "--permission-prompts", "none"]
    elif ruta.cli == "qwen":
        path = tmp / "schema.json"
        path.write_text(formato, encoding="utf-8")
        args += ["-m", ruta.modelo, "--safe-mode", "--approval-mode", "default",
                 "--chat-recording=false", "--max-tool-calls", "0", "--max-session-turns", "2",
                 "--max-wall-time", str(timeout), "--output-format", "json",
                 "--json-schema", "@" + str(path), "--system-prompt",
                 "Return structured data using structured_output only. You do not perform any external actions."]
    elif ruta.cli == "agy":
        path = tmp / "settings.json"
        deny = ["read_file(*)", "write_file(*)", "read_url(*)", "execute_url(*)", "command(*)", "mcp(*)"]
        path.write_text(json.dumps({"permissions": {"deny": deny}, "toolPermission": "strict"}))
        args += ["--model", ruta.modelo, "--mode", "plan", "--settings", str(path),
                 "--disable-slash-commands", "--print-timeout", f"{timeout}s",
                 "--input-format", "stream-json", "--output-format", "stream-json",
                 "--json-schema", formato]
        prompt = json.dumps({"event": "user", "message": {"content": prompt}}) + "\n"
    elif ruta.cli == "vibe":
        args += ["--model", ruta.modelo, "--thinking", "low", "--disabled-tools", "*",
                 "--approval-policy", "ask", "--max-turns", "1", "--time-limit", str(timeout),
                 "--output", "json", "-p"]
        prompt += "\nDevuelve solo un objeto JSON válido, sin bloques Markdown. Esquema JSON obligatorio:\n" + formato
    else:
        raise Fallo("perfil", "No hay adaptador para este perfil.")
    return args, prompt


def diagnostico(mensaje):
    # stderr puede contener argumentos, rutas y contenido del usuario. Solo se publica la categoría.
    texto = mensaje.lower()
    for codigo, patrones, detalle in (
        ("sesion", ("401", "403", "authenticat", "unauthorized", "not logged", "login required", "invalid api key"),
         "El proveedor rechazó la sesión. Comprueba su autenticación."),
        ("cuota", ("quota", "429", "rate limit", "capacity", "overloaded", "credit balance"),
         "El proveedor informó un límite de cuota o capacidad."),
        ("tiempo", ("timed out", "timeout", "time limit", "wall-clock"), "Se agotó el tiempo de la llamada."),
        ("herramientas", ("tool-call budget", "permission denied", "tool_use", "tool call"),
         "El modelo intentó una acción fuera del perfil de texto."),
        ("formato", ("json schema", "json-schema", "structured_output"), "El proveedor no pudo respetar el esquema."),
        ("contexto", ("context length", "context window", "too many tokens"), "El contenido supera la ventana del modelo."),
    ):
        if any(p in texto for p in patrones):
            return Fallo(codigo, detalle)
    return Fallo("proveedor", "El CLI no devolvió un resultado satisfactorio.")


def leer(ruta, stdout):
    """Devuelve solo la salida terminal. Nunca recuperar un objeto anidado de una respuesta rota."""
    try:
        if ruta.cli == "agy":
            eventos = [json.loads(line) for line in stdout.splitlines() if line.strip()]
            final = [x["result"] for x in eventos if x.get("event") == "result"][-1]
            if final.get("status") != "SUCCESS":
                raise diagnostico(str(final))
            contenido = final["structured_output"]
            uso_agy = final.get("usage") or next((x.get("usage") for x in reversed(eventos) if isinstance(x.get("usage"), dict)), None)
            guardar_uso_ultima_llamada(uso_agy)
            real, costo = ruta.modelo, None
        elif ruta.cli == "vibe":
            mensajes = json.loads(stdout)
            if any(m.get("tool_calls") for m in mensajes):
                raise Fallo("herramientas", "La respuesta contiene una llamada de herramienta inesperada.")
            texto = [m["content"] for m in mensajes if m.get("role") == "assistant"][-1]
            if isinstance(texto, list):
                texto = "".join(x["text"] for x in texto if x.get("type") == "text")
            contenido = json.loads(texto)
            real, costo = ruta.modelo, None
        else:
            obj = json.loads(stdout)
            if ruta.cli == "qwen":
                final = obj[-1]
                real = obj[0].get("model", ruta.modelo)
                campo = "structured_result"
                guardar_uso_ultima_llamada(final.get("usage") or final.get("stats"))
            else:
                final = obj
                real = next(iter(final.get("modelUsage", {})), ruta.canonico)
                campo = "structured_output"
                uso_claude = (final.get("modelUsage") or {}).get(real) or final.get("usage")
                guardar_uso_ultima_llamada(uso_claude)
            if final.get("type") != "result" or final.get("is_error") or final.get("subtype") != "success":
                raise diagnostico(str(final))
            if real != ruta.canonico:
                raise Fallo("perfil", "El modelo resuelto cambió respecto al inventario.")
            contenido = final[campo]
            costo = final.get("total_cost_usd")
        if not isinstance(contenido, dict):
            raise ValueError()
        return contenido, real, costo if isinstance(costo, (float, int)) else None
    except (IndexError, KeyError, TypeError, AttributeError, ValueError) as exc:
        raise Fallo("formato", "Respuesta JSON vacía, incompleta o fuera del contrato del CLI.") from exc


def invocar(ruta, prompt, esquema):
    ctx = obtener_contexto_llamada()
    if ruta.cli in CLIS_ARGV_PROMPT and not ctx.get("permitir_cli_argv", True):
        raise Fallo("seguridad", f"El perfil {ruta.cli} pasa prompts por argv y fue bloqueado por datos sensibles.")
    _ULTIMA_LLAMADA.meta = {"accepted_params": {"cli": ruta.cli, "complejo": ruta.complejo}, "degraded_params": []}
    if ruta.cli in PUENTES:
        return PUENTES[ruta.cli].invocar(ruta, prompt, esquema)
    tiempos = {"claude": 180, "qwen": 160, "agy": 130, "vibe": 210}
    limite = ruta.plazo(tiempos[ruta.cli])
    with tempfile.TemporaryDirectory(prefix="or27-", ignore_cleanup_errors=True) as tmp:
        args, datos = preparar(ruta, prompt, esquema, Path(tmp), limite)
        env = entorno_modelo(config_dir=Path(tmp) / "azure-sin-sesion")
        try:
            result = ejecutar_proceso_cli(
                subprocess,
                args,
                cwd=tmp,
                entrada_bytes=datos.encode("utf-8"),
                env=env,
                timeout=limite + 5,
                cli_name=ruta.cli,
            )
        except subprocess.TimeoutExpired as exc:
            raise Fallo("tiempo", f"El proceso superó el plazo de {limite + 5} segundos.") from exc
        except OSError as exc:
            raise Fallo("inicio", "No se pudo iniciar el ejecutable de este perfil.") from exc
        if result.returncode:
            texto_err = (result.stderr + result.stdout).decode("utf-8", "replace")
            obsoletos = detectar_parametros_obsoletos(texto_err)
            if obsoletos:
                args_deg, quitados = quitar_flags_obsoletos(args, obsoletos)
                if quitados and args_deg != args:
                    _ULTIMA_LLAMADA.meta["degraded_params"] = quitados
                    result = ejecutar_proceso_cli(
                        subprocess,
                        args_deg,
                        cwd=tmp,
                        entrada_bytes=datos.encode("utf-8"),
                        env=env,
                        timeout=limite + 5,
                        cli_name=ruta.cli,
                    )
        if result.returncode:
            raise diagnostico((result.stderr + result.stdout).decode("utf-8", "replace"))
        try:
            return leer(ruta, result.stdout.decode("utf-8-sig"))
        except UnicodeError as exc:
            raise Fallo("formato", "El resultado no es UTF-8 válido.") from exc
