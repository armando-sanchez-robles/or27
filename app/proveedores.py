"""Perfiles sin herramientas de trabajo. El protocolo de cada CLI es distinto."""
import json
import os
import shutil
import subprocess
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

from inventario.comprobar import catalogo
from . import cli_principales, cli_adicionales
from .seguridad_azure import entorno_modelo

PUENTES = {k: modulo for modulo in (cli_principales, cli_adicionales) for k in modulo.IDS}
_ULTIMA_LLAMADA = threading.local()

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
            if check.returncode or version not in check.stdout.decode("utf-8", "replace").split():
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
            else:
                final = obj
                real = next(iter(final.get("modelUsage", {})), ruta.canonico)
                campo = "structured_output"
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
    _ULTIMA_LLAMADA.meta = {"accepted_params": {"cli": ruta.cli, "complejo": ruta.complejo}, "degraded_params": []}
    if ruta.cli in PUENTES:
        return PUENTES[ruta.cli].invocar(ruta, prompt, esquema)
    tiempos = {"claude": 180, "qwen": 160, "agy": 130, "vibe": 210}
    limite = ruta.plazo(tiempos[ruta.cli])
    with tempfile.TemporaryDirectory(prefix="or27-", ignore_cleanup_errors=True) as tmp:
        args, datos = preparar(ruta, prompt, esquema, Path(tmp), limite)
        env = entorno_modelo(config_dir=Path(tmp) / "azure-sin-sesion")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            result = subprocess.run(args, cwd=tmp, input=datos.encode("utf-8"), capture_output=True,
                                    env=env, timeout=limite + 5, creationflags=flags)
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
                    result = subprocess.run(args_deg, cwd=tmp, input=datos.encode("utf-8"), capture_output=True,
                                            env=env, timeout=limite + 5, creationflags=flags)
        if result.returncode:
            raise diagnostico((result.stderr + result.stdout).decode("utf-8", "replace"))
        try:
            return leer(ruta, result.stdout.decode("utf-8-sig"))
        except UnicodeError as exc:
            raise Fallo("formato", "El resultado no es UTF-8 válido.") from exc
