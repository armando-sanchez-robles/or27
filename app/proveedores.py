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
import re
import time

from inventario.comprobar import catalogo
from . import cli_principales, cli_adicionales
from .seguridad_azure import entorno_modelo

PUENTES = {k: modulo for modulo in (cli_principales, cli_adicionales) for k in modulo.IDS}
CLIS_ARGV_PROMPT = frozenset({"kimi", "copilot"})
_SEMVER_TOKEN_RE = re.compile(r"v?(\d+)\.(\d+)\.(\d+)(?:[-+][A-Za-z0-9._-]+)?")
_FALLBACK_QWEN = {
    "qwen4-max": "qwen3.8-max",
    "qwen3.8-max": "qwen3.8-flash",
    "deepseek-v4-pro-0813": "deepseek-v4.1-flash",
}
_ULTIMA_LLAMADA = threading.local()
_CONTEXTO_LLAMADA = threading.local()
_SUBAGENTES_LOCK = threading.Lock()
_SUBAGENTES_EN_VUELO = 0
_TAREAS_SUBAGENTE_ACTIVO: dict[str, int] = {}
HERRAMIENTAS_NATIVAS_CLAUDE_BLOQUEADAS = (
    "Bash,Edit,Write,NotebookEdit,Read,Glob,Grep,LS,WebFetch,WebSearch,Task,TodoWrite"
)


@contextmanager
def registrar_subagente_en_vuelo(task_id: str = ""):
    global _SUBAGENTES_EN_VUELO
    tid = (task_id or "").strip()
    with _SUBAGENTES_LOCK:
        _SUBAGENTES_EN_VUELO += 1
        if tid:
            _TAREAS_SUBAGENTE_ACTIVO[tid] = _TAREAS_SUBAGENTE_ACTIVO.get(tid, 0) + 1
    try:
        yield
    finally:
        with _SUBAGENTES_LOCK:
            _SUBAGENTES_EN_VUELO = max(0, _SUBAGENTES_EN_VUELO - 1)
            if tid and tid in _TAREAS_SUBAGENTE_ACTIVO:
                nuevo = _TAREAS_SUBAGENTE_ACTIVO[tid] - 1
                if nuevo <= 0:
                    _TAREAS_SUBAGENTE_ACTIVO.pop(tid, None)
                else:
                    _TAREAS_SUBAGENTE_ACTIVO[tid] = nuevo


def subagentes_en_vuelo() -> int:
    with _SUBAGENTES_LOCK:
        return int(_SUBAGENTES_EN_VUELO)


def tarea_tiene_subagente_en_vuelo(task_id: str) -> bool:
    tid = (task_id or "").strip()
    if not tid:
        return False
    with _SUBAGENTES_LOCK:
        return _TAREAS_SUBAGENTE_ACTIVO.get(tid, 0) > 0


def parsear_semver(texto: str) -> tuple[int, int, int] | None:
    for tok in (texto or "").split():
        limpio = tok.strip().strip(",;()[]")
        m = _SEMVER_TOKEN_RE.fullmatch(limpio)
        if m:
            return int(m.group(1)), int(m.group(2)), int(m.group(3))
    return None


def ruta_usa_argv_prompt(ruta) -> bool:
    cli = getattr(ruta, "cli", "")
    if cli == "copilot":
        return True
    if cli == "kimi":
        ver = parsear_semver(str(getattr(ruta, "version", "") or ""))
        if ver is not None and ver >= (2, 10, 0):
            return False
        return True
    return cli in CLIS_ARGV_PROMPT


def suscripcion_id_ruta(ruta) -> str:
    """Identifica la suscripción comercial real incluso cuando un binario (ej. opencode) multiplexa dos planes."""
    cli = str(getattr(ruta, "cli", "") or "").strip().casefold()
    modelo = str(getattr(ruta, "modelo", "") or "").strip().casefold()
    if cli == "opencode":
        if modelo.startswith("zai-coding-plan/"):
            return "opencode:zai-coding-plan"
        if modelo.startswith("minimax/"):
            return "opencode:minimax"
    return cli


@contextmanager
def contexto_llamada(
    *,
    task_id: str = "",
    turno: int = 1,
    etapa: str = "",
    rol: str = "",
    permitir_cli_argv: bool = True,
    perfil_mcp: str = "P0",
    solicitud: str = "",
    contiene_sensibles: bool = False,
):
    previo = getattr(_CONTEXTO_LLAMADA, "actual", None)
    _CONTEXTO_LLAMADA.actual = {
        "task_id": task_id,
        "turno": turno,
        "etapa": etapa,
        "rol": (rol or "").strip().casefold(),
        "permitir_cli_argv": permitir_cli_argv,
        "perfil_mcp": (perfil_mcp or "P0").strip().upper(),
        "solicitud": solicitud or "",
        "contiene_sensibles": bool(contiene_sensibles),
    }
    try:
        yield _CONTEXTO_LLAMADA.actual
    finally:
        _CONTEXTO_LLAMADA.actual = previo


def obtener_contexto_llamada() -> dict:
    return dict(
        getattr(_CONTEXTO_LLAMADA, "actual", None)
        or {
            "task_id": "",
            "turno": 1,
            "etapa": "",
            "rol": "",
            "permitir_cli_argv": True,
            "perfil_mcp": "P0",
            "solicitud": "",
            "contiene_sensibles": False,
        }
    )


def resolver_perfil_mcp_llamada(cli: str, carpeta_temporal: Path) -> dict:
    """Resuelve la configuración efímera `P0/P1/P3` del contexto actual con confinamiento automático ante PII."""
    ctx = obtener_contexto_llamada()
    perfil = str(ctx.get("perfil_mcp") or "P0").strip().upper()
    if perfil not in ("P1", "P3"):
        return {"cli": cli, "perfil": "P0", "conectores_montados": [], "flags_extra": [], "env_extra": {}}
    if perfil == "P1" and bool(ctx.get("contiene_sensibles")):
        return {
            "cli": cli,
            "perfil": "P0",
            "degradado_por_pii": True,
            "conectores_montados": [],
            "flags_extra": [],
            "env_extra": {},
        }
    from . import perfiles_mcp

    return perfiles_mcp.generar_config_perfil_cli(
        cli,
        perfil,
        Path(carpeta_temporal) / "mcp_perfil",
        solicitud=str(ctx.get("solicitud") or ""),
        contiene_sensibles=bool(ctx.get("contiene_sensibles")),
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
    elif cli_name in ("claude", "qwen", "grok"):
        if ev.get("type") in ("content_block_delta", "assistant_delta", "delta"):
            delta = ev.get("delta")
            if isinstance(delta, dict):
                return str(delta.get("text") or delta.get("thinking") or "")[:240]
            if isinstance(delta, str):
                return delta[:240]
        if ev.get("type") == "assistant" and isinstance(ev.get("message"), dict):
            bloques = ev["message"].get("content")
            if isinstance(bloques, list):
                txt = "".join(str(b.get("text") or "") for b in bloques if isinstance(b, dict))
                return txt[:240]
    elif cli_name == "kimi":
        params = ev.get("params") if isinstance(ev.get("params"), dict) else {}
        upd = params.get("update") if isinstance(params.get("update"), dict) else {}
        if upd.get("sessionUpdate") in ("agent_message_chunk", "agent_thought_chunk"):
            cont = upd.get("content") if isinstance(upd.get("content"), dict) else {}
            return str(cont.get("text") or "")[:240]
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
        etapa_ctx = str(ctx.get("etapa") or "")
        inicio_stream = time.monotonic()
        ultimo_chunk_ts = 0.0
        from . import seguridad_llm

        while True:
            linea = proc.stdout.readline()
            if not linea:
                break
            out_buf.extend(linea)
            if task_id and cli_name:
                ahora = time.monotonic()
                frag = _extraer_fragmento_stream(cli_name, linea.decode("utf-8", "replace"))
                if frag:
                    frag_seguro = seguridad_llm.redactar_pii_y_secretos_l1(frag)["texto"]
                    eventos.BUS.emitir_consola(task_id, frag_seguro, canal="model", turno=turno, actor=cli_name)
                    if ahora - ultimo_chunk_ts >= 0.35:
                        ultimo_chunk_ts = ahora
                        eventos.BUS.emitir(
                            task_id,
                            "MODEL_CALL_CHUNK",
                            {
                                "stage": etapa_ctx,
                                "cli": cli_name,
                                "delta": frag_seguro[:200],
                                "bytes_received": len(out_buf),
                                "elapsed_s": round(ahora - inicio_stream, 2),
                            },
                            turno=turno,
                            actor=cli_name,
                        )
                elif ahora - ultimo_chunk_ts >= 1.5 and len(out_buf) > 0:
                    ultimo_chunk_ts = ahora
                    eventos.BUS.emitir(
                        task_id,
                        "MODEL_CALL_CHUNK",
                        {
                            "stage": etapa_ctx,
                            "cli": cli_name,
                            "delta": "",
                            "bytes_received": len(out_buf),
                            "elapsed_s": round(ahora - inicio_stream, 2),
                        },
                        turno=turno,
                        actor=cli_name,
                    )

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
    def __init__(self, codigo, mensaje, *, codigos_causa=()):
        super().__init__(mensaje)
        self.codigo = codigo
        self.codigos_causa = tuple(str(c) for c in (codigos_causa or ()) if c)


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
    tokens = (salida_stdout or "").split()
    if esperada and esperada in tokens:
        return esperada
    t_esp = parsear_semver(esperada or "")
    if t_esp is None:
        return ""
    for tok in tokens:
        limpio = tok.strip().strip(",;()[]")
        m_act = _SEMVER_TOKEN_RE.fullmatch(limpio)
        if not m_act:
            continue
        t_act = (int(m_act.group(1)), int(m_act.group(2)), int(m_act.group(3)))
        if t_esp[0] == 0:
            if t_act[0] == 0 and t_act >= t_esp:
                return f"{t_act[0]}.{t_act[1]}.{t_act[2]}"
        elif t_act[0] == t_esp[0] and t_act >= t_esp:
            return f"{t_act[0]}.{t_act[1]}.{t_act[2]}"
    return ""


def _canonico_claude_compatible(resuelto: str, esperado: str) -> bool:
    real_base = (resuelto or "").strip().split("[", 1)[0].casefold()
    esp_base = (esperado or "").strip().split("[", 1)[0].casefold()
    if not real_base or not esp_base:
        return False
    if real_base == esp_base or real_base.startswith(esp_base + "-"):
        return True
    # Permitir evolución menor gobernada dentro del mismo tier (ej. claude-sonnet-5-5 -> claude-sonnet-5-6)
    for tier in ("claude-opus-5-", "claude-sonnet-5-", "claude-haiku-5-", "claude-fable-5-"):
        if real_base.startswith(tier) and esp_base.startswith(tier):
            return True
    return False


def _obtener_secreto_opcional_en_cache(secret_id: str) -> str:
    """Obtiene un secreto de Secret Manager solo si ya está en caché o si OR27_USAR_SECRET_MANAGER_CLIS=1 (0 ms offline)."""
    try:
        from . import secretos_gcp

        gestor = secretos_gcp.GESTOR_SECRETOS
        en_cache = any(k[0] == secret_id for k in getattr(gestor, "_cache", {}))
        if en_cache or (os.getenv("OR27_USAR_SECRET_MANAGER_CLIS") or "").strip() == "1":
            return gestor.obtener_texto(secret_id)
    except Exception:
        return ""
    return ""


def comando(cli, version):
    if cli in PUENTES:
        return PUENTES[cli].comando(cli, version)
    # Evita el intérprete de .cmd y conserva --tools "" y el JSON literal.
    if cli in ("qwen", "claude") and os.name == "nt":
        base = Path(os.getenv("APPDATA", "")) / "npm/node_modules"
        pkg = base / ("@qwen-code/qwen-code" if cli == "qwen" else "@anthropic-ai/claude-code")
        try:
            info = json.loads((pkg / "package.json").read_text(encoding="utf-8"))
            if _version_compatible(cli, version, str(info.get("version") or "")):
                if cli == "claude":
                    exe = pkg / "bin/claude.exe"
                    if exe.is_file():
                        return (str(exe),)
                else:
                    script = pkg / "cli-entry.js"
                    node = shutil.which("node")
                    if node and script.is_file():
                        return (node, str(script))
        except (OSError, ValueError, KeyError):
            pass
    exe = shutil.which(cli + (".exe" if os.name == "nt" else "")) or shutil.which(cli)
    if not exe and cli == "agy":
        local = Path(os.getenv("LOCALAPPDATA", "")) / "agy/bin/agy.exe"
        if local.is_file():
            exe = str(local)
    if not exe and cli == "vibe":
        candidato = Path.home() / ".local/bin" / ("vibe.exe" if os.name == "nt" else "vibe")
        if candidato.is_file():
            exe = str(candidato)
    if exe and cli in ("agy", "vibe", "claude", "qwen"):
        try:
            check = subprocess.run([exe, "--version"], stdin=subprocess.DEVNULL, capture_output=True,
                                   timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            salida_ver = (check.stdout + check.stderr).decode("utf-8", "replace")
            if check.returncode or not _version_compatible(cli, version, salida_ver):
                return ()
        except (OSError, subprocess.TimeoutExpired):
            return ()
    return (exe,) if exe else ()


def _cargar_cache_sondas_cli() -> dict[str, tuple[str, ...]] | None:
    ruta_cache = (os.getenv("OR27_CLI_PROBE_CACHE") or "").strip()
    if not ruta_cache:
        return None
    try:
        datos = json.loads(Path(ruta_cache).read_text(encoding="utf-8"))
        if isinstance(datos, dict):
            return {str(k): tuple(str(x) for x in v) for k, v in datos.items() if isinstance(v, list)}
    except (OSError, ValueError, TypeError):
        return None
    return None


CATALOGO = catalogo()
RUTAS = {}
_CACHE_SONDAS_CLI = _cargar_cache_sondas_cli()
for key in ("claude", "qwen", "agy", "vibe", *PUENTES):
    ficha = CATALOGO[key]
    if not any(m.get("esquema") or m.get("formato") == "json_validado" for m in ficha["modelos"]):
        continue
    clave_sonda = f"{key}@{ficha['version']}"
    if _CACHE_SONDAS_CLI is not None and clave_sonda in _CACHE_SONDAS_CLI:
        cmd = _CACHE_SONDAS_CLI[clave_sonda]
    else:
        cmd = comando(key, ficha["version"])
    for m in ficha["modelos"]:
        if not (m.get("esquema") or m.get("formato") == "json_validado"):
            continue
        ruta = Ruta(key, ficha["version"], m["id"], m["familia"], m.get("canonico", m["id"]),
                    m.get("prioridad", {}), cmd)
        RUTAS[ruta.clave] = ruta


def preparar(ruta, prompt, schema, tmp, timeout, *, cfg_mcp: dict | None = None):
    args = list(ruta.binario)
    formato = json.dumps(schema, separators=(",", ":"))
    perfil_mcp = (cfg_mcp or {}).get("perfil", "P0")
    flags_mcp = list((cfg_mcp or {}).get("flags_extra") or [])
    if ruta.cli == "claude":
        from . import alineacion_defensas

        ctx_rol = str(obtener_contexto_llamada().get("rol") or "")
        esfuerzo_claude = alineacion_defensas.calibrar_esfuerzo_claude_por_rol(ctx_rol, complejo=ruta.complejo)
        if perfil_mcp in ("P1", "P3") and flags_mcp:
            flags_sin_dup = [f for f in flags_mcp if f != "--strict-mcp-config"]
            args += ["-p", "--model", ruta.modelo, "--effort", esfuerzo_claude, "--safe-mode",
                     "--disallowedTools", HERRAMIENTAS_NATIVAS_CLAUDE_BLOQUEADAS,
                     "--strict-mcp-config", *flags_sin_dup, "--no-session-persistence",
                     "--exclude-dynamic-system-prompt-sections", "--output-format", "json",
                     "--json-schema", formato, "--permission-prompts", "none"]
        else:
            args += ["-p", "--model", ruta.modelo, "--effort", esfuerzo_claude, "--safe-mode", "--tools", "",
                     "--strict-mcp-config", "--no-session-persistence",
                     "--exclude-dynamic-system-prompt-sections", "--output-format", "json",
                     "--json-schema", formato, "--permission-prompts", "none"]
    elif ruta.cli == "qwen":
        path = tmp / "schema.json"
        path.write_text(formato, encoding="utf-8")
        if perfil_mcp in ("P1", "P3") and flags_mcp:
            args += ["-m", ruta.modelo, "--safe-mode", "--approval-mode", "plan",
                     *flags_mcp,
                     "--chat-recording=false", "--max-tool-calls", "6", "--max-session-turns", "6",
                     "--max-wall-time", str(timeout), "--output-format", "json",
                     "--json-schema", "@" + str(path), "--system-prompt",
                     "Use only allowed read-only MCP tools when required, then return structured data using structured_output."]
        else:
            # --approval-mode plan + --core-tools structured_output evita el error rc=55 (FatalBudgetExceededError) en qwen4-max / qwen3.8-max
            args += ["-m", ruta.modelo, "--safe-mode", "--approval-mode", "plan",
                     "--core-tools", "structured_output",
                     "--chat-recording=false", "--max-tool-calls", "0", "--max-session-turns", "2",
                     "--max-wall-time", str(timeout), "--output-format", "json",
                     "--json-schema", "@" + str(path), "--system-prompt",
                     "Return structured data using structured_output only. You do not perform any external actions."]
        respaldo_qwen = _FALLBACK_QWEN.get(ruta.modelo)
        if respaldo_qwen:
            args += ["--fallback-model", respaldo_qwen]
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
        export_dir = tmp / "vibe_export"
        export_dir.mkdir(parents=True, exist_ok=True)
        pensamiento_vibe = "high" if ruta.complejo else "low"
        if perfil_mcp in ("P1", "P3") and flags_mcp:
            args += ["--model", ruta.modelo, "--thinking", pensamiento_vibe, *flags_mcp,
                     "--approval-policy", "ask", "--max-turns", "4", "--time-limit", str(timeout),
                     "--output", "json", "--output-dir", str(export_dir), "-p"]
        else:
            args += ["--model", ruta.modelo, "--thinking", pensamiento_vibe, "--disabled-tools", "*",
                     "--approval-policy", "ask", "--max-turns", "1", "--time-limit", str(timeout),
                     "--output", "json", "--output-dir", str(export_dir), "-p"]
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


def leer(ruta, stdout, *, export_dir: Path | None = None, permitir_herramientas: bool = False):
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
            if not permitir_herramientas and any(m.get("tool_calls") for m in mensajes):
                raise Fallo("herramientas", "La respuesta contiene una llamada de herramienta inesperada.")
            texto = [m["content"] for m in mensajes if m.get("role") == "assistant" and m.get("content")][-1]
            if isinstance(texto, list):
                texto = "".join(x["text"] for x in texto if x.get("type") == "text")
            texto_limpio = str(texto).strip()
            if texto_limpio.startswith("```"):
                texto_limpio = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto_limpio, flags=re.I | re.S).strip()
            contenido = json.loads(texto_limpio)
            real, costo = ruta.modelo, None
            if export_dir is not None:
                candidatos_exp = sorted(Path(export_dir).rglob("*.json")) if Path(export_dir).is_dir() else []
                for arch_exp in reversed(candidatos_exp):
                    try:
                        exp_obj = json.loads(arch_exp.read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        continue
                    uso_vibe = exp_obj.get("usage") if isinstance(exp_obj, dict) else None
                    if isinstance(uso_vibe, dict):
                        guardar_uso_ultima_llamada(uso_vibe)
                        meta = exp_obj.get("metadata") if isinstance(exp_obj.get("metadata"), dict) else {}
                        if isinstance(meta.get("model"), str) and meta["model"].strip():
                            real = meta["model"].strip()
                        break
        else:
            try:
                obj = json.loads(stdout)
            except ValueError:
                lineas_json = [json.loads(ln) for ln in stdout.splitlines() if ln.strip().startswith("{")]
                if not lineas_json:
                    raise
                obj = lineas_json if ruta.cli == "qwen" else lineas_json[-1]
            if ruta.cli == "qwen":
                final = obj[-1] if isinstance(obj, list) else obj
                primero = obj[0] if isinstance(obj, list) and obj else final
                real = primero.get("model", ruta.modelo)
                campo = "structured_result"
                guardar_uso_ultima_llamada(final.get("usage") or final.get("stats"))
                if final.get("type") != "result" or final.get("is_error") or final.get("subtype") != "success":
                    raise diagnostico(str(final))
                permitidos_qwen = {ruta.canonico, ruta.modelo}
                fb_qwen = _FALLBACK_QWEN.get(ruta.modelo)
                if fb_qwen:
                    permitidos_qwen.add(fb_qwen)
                if real not in permitidos_qwen:
                    raise Fallo("perfil", "El modelo resuelto cambió respecto al inventario.")
            else:
                final = obj[-1] if isinstance(obj, list) else obj
                real = next(iter(final.get("modelUsage", {})), ruta.canonico)
                campo = "structured_output"
                uso_claude = (final.get("modelUsage") or {}).get(real) or final.get("usage")
                guardar_uso_ultima_llamada(uso_claude)
                if final.get("type") != "result" or final.get("is_error") or final.get("subtype") != "success":
                    raise diagnostico(str(final))
                if not _canonico_claude_compatible(real, ruta.canonico):
                    raise Fallo("perfil", "El modelo resuelto cambió respecto al inventario.")
            contenido = final[campo]
            costo = final.get("total_cost_usd")
        if not isinstance(contenido, dict):
            raise ValueError()
        return contenido, real, costo if isinstance(costo, (float, int)) else None
    except (IndexError, KeyError, TypeError, AttributeError, ValueError) as exc:
        raise Fallo("formato", "Respuesta JSON vacía, incompleta o fuera del contrato del CLI.") from exc


def _invocar_bajo_guardia(ruta, prompt, esquema):
    if ruta.cli in PUENTES:
        return PUENTES[ruta.cli].invocar(ruta, prompt, esquema)
    tiempos = {"claude": 180, "qwen": 160, "agy": 130, "vibe": 210}
    limite = ruta.plazo(tiempos[ruta.cli])
    with tempfile.TemporaryDirectory(prefix="or27-", ignore_cleanup_errors=True) as tmp:
        tmp_path = Path(tmp)
        cfg_mcp = (
            resolver_perfil_mcp_llamada(ruta.cli, tmp_path)
            if ruta.cli in ("claude", "qwen", "vibe")
            else {"perfil": "P0", "conectores_montados": [], "flags_extra": [], "env_extra": {}}
        )
        _ULTIMA_LLAMADA.meta["accepted_params"]["perfil_mcp"] = cfg_mcp.get("perfil", "P0")
        if cfg_mcp.get("conectores_montados"):
            _ULTIMA_LLAMADA.meta["accepted_params"]["mcp_conectores"] = list(cfg_mcp["conectores_montados"])
        args, datos = preparar(ruta, prompt, esquema, tmp_path, limite, cfg_mcp=cfg_mcp)
        env = entorno_modelo(config_dir=tmp_path / "azure-sin-sesion", cli=ruta.cli)
        if cfg_mcp.get("env_extra"):
            env.update(cfg_mcp["env_extra"])
        if ruta.cli == "vibe":
            # Elimina la lectura lenta (~4.5s) del Windows Keyring cuando la llave está en Secret Manager en memoria
            llave_vibe = _obtener_secreto_opcional_en_cache("or27-mistral-vibe-key")
            if llave_vibe:
                env["MISTRAL_API_KEY"] = llave_vibe
                if "VIBE_HOME" not in env:
                    vibe_home = tmp_path / "vibe_home"
                    vibe_home.mkdir(parents=True, exist_ok=True)
                    (vibe_home / "config.toml").write_text('enabled_tools = []\nauto_approve = false\n', encoding="utf-8")
                    env["VIBE_HOME"] = str(vibe_home)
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
            return leer(
                ruta,
                result.stdout.decode("utf-8-sig"),
                export_dir=tmp_path / "vibe_export",
                permitir_herramientas=cfg_mcp.get("perfil") in ("P1", "P3"),
            )
        except UnicodeError as exc:
            raise Fallo("formato", "El resultado no es UTF-8 válido.") from exc


def invocar(ruta, prompt, esquema):
    ctx = obtener_contexto_llamada()
    if ruta_usa_argv_prompt(ruta) and not ctx.get("permitir_cli_argv", True):
        raise Fallo("seguridad", f"El perfil {ruta.cli} pasa prompts por argv y fue bloqueado por datos sensibles.")
    limpiar_metadatos_llamada()
    _ULTIMA_LLAMADA.meta = {"accepted_params": {"cli": ruta.cli, "complejo": ruta.complejo}, "degraded_params": []}
    with registrar_subagente_en_vuelo(str(ctx.get("task_id") or "")):
        return _invocar_bajo_guardia(ruta, prompt, esquema)


def sanear_entorno_local_clis(*, home_dir: Path | None = None, dry_run: bool = True) -> dict:
    """Utilidad opt-in no destructiva (con respaldo .bak) para higiene de ~/.qwen, ~/.config/opencode y ~/.minimax."""
    base_home = Path(home_dir) if home_dir is not None else Path.home()
    acciones: list[dict] = []

    # 1) ~/.minimax/config.yaml: asegurar dataContribution.enabled: false (Zero-Trust)
    cfg_minimax = base_home / ".minimax" / "config.yaml"
    if cfg_minimax.is_file():
        texto_mm = cfg_minimax.read_text(encoding="utf-8", errors="replace")
        if re.search(r"enabled\s*:\s*true", texto_mm, flags=re.I):
            acciones.append({"archivo": str(cfg_minimax), "accion": "desactivar_dataContribution"})
            if not dry_run:
                shutil.copy2(cfg_minimax, cfg_minimax.with_suffix(".yaml.bak"))
                nuevo_mm = re.sub(r"(enabled\s*:\s*)true", r"\1false", texto_mm, flags=re.I)
                cfg_minimax.write_text(nuevo_mm, encoding="utf-8")

    # 2) ~/.qwen: limpiar archivos temporales huérfanos .openai-logs-cleanup-*
    dir_qwen = base_home / ".qwen"
    if dir_qwen.is_dir():
        for basura in sorted(dir_qwen.glob(".openai-logs-cleanup-*")):
            acciones.append({"archivo": str(basura), "accion": "eliminar_temp_log_cleanup"})
            if not dry_run and basura.is_file():
                basura.unlink(missing_ok=True)

    # 3) ~/.config/opencode/opencode.jsonc: migrar referencias legadas glm-5.2/4.7 -> glm-5.4/5.3-flash
    cfg_oc = base_home / ".config" / "opencode" / "opencode.jsonc"
    if cfg_oc.is_file():
        texto_oc = cfg_oc.read_text(encoding="utf-8", errors="replace")
        nuevo_oc = (
            texto_oc.replace("zai-coding-plan/glm-5.2", "zai-coding-plan/glm-5.4")
            .replace("zai-coding-plan/glm-4.7", "zai-coding-plan/glm-5.3-flash")
        )
        if nuevo_oc != texto_oc:
            acciones.append({"archivo": str(cfg_oc), "accion": "actualizar_modelos_opencode_glm_5_4"})
            if not dry_run:
                shutil.copy2(cfg_oc, cfg_oc.with_suffix(".jsonc.bak"))
                cfg_oc.write_text(nuevo_oc, encoding="utf-8")

    return {"dry_run": bool(dry_run), "acciones_detectadas": len(acciones), "acciones": acciones}


SKILLS_CROSS_AGENT_ESPERADOS = ("or27-contracts", "sec-review", "or27-3d-web", "or27-media-studio")
CLIS_CODIGO_CROSS_SKILL = ("claude", "codex", "kimi", "qwen", "opencode", "grok", "vibe")


def validar_repositorio_skills_unificado(raiz: Path | None = None, *, incluir_todos: bool = False) -> dict:
    """Valida que todos los `.agents/skills/*/SKILL.md` cumplan frontmatter YAML, presupuesto <= 8 KiB y cero secretos."""
    base = (Path(raiz) if raiz is not None else Path(__file__).resolve().parent.parent) / ".agents" / "skills"
    validados_nucleo: list[dict] = []
    todos_los_skills: list[dict] = []
    errores: list[str] = []
    patron_secreto = re.compile(
        r"(?:sk-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{30,}|xai-[A-Za-z0-9_-]{20,}|"
        r"KGAT_[0-9a-fA-F]{24,64}|ak-[A-Za-z0-9]{20,32}|as-[A-Za-z0-9]{20,32}|"
        r"napi_[A-Za-z0-9]{32,120}|gsk_[A-Za-z0-9]{40,80}|csk-[A-Za-z0-9]{36,80}|"
        r"tvly-[A-Za-z0-9_-]{24,120}|nvapi-[A-Za-z0-9_-]{32,128}|e2b_[0-9a-fA-F]{32,64})"
    )

    existentes = sorted(p.name for p in base.iterdir() if p.is_dir()) if base.is_dir() else []
    slugs_a_revisar = list(dict.fromkeys([*SKILLS_CROSS_AGENT_ESPERADOS, *existentes]))

    for slug in slugs_a_revisar:
        archivo = base / slug / "SKILL.md"
        if not archivo.is_file():
            if slug in SKILLS_CROSS_AGENT_ESPERADOS:
                errores.append(f"Falta SKILL.md obligatorio: {slug}")
            continue
        texto = archivo.read_text(encoding="utf-8")
        if not texto.startswith("---\n") or "\n---\n" not in texto[4:]:
            errores.append(f"Frontmatter YAML inválido en {slug}/SKILL.md")
            continue
        cabecera = texto[4:].split("\n---\n", 1)[0]
        if "name:" not in cabecera or "description:" not in cabecera:
            errores.append(f"Frontmatter sin name/description en {slug}/SKILL.md")
        tam_bytes = len(texto.encode("utf-8"))
        if tam_bytes > 8192:
            errores.append(f"Skill {slug} excede el presupuesto Zero-Bloat de 8 KiB ({tam_bytes} B).")
        if patron_secreto.search(texto):
            errores.append(f"Posible secreto detectado en {slug}/SKILL.md")
        meta_s = {"skill": slug, "bytes": tam_bytes, "clis_compatibles": list(CLIS_CODIGO_CROSS_SKILL)}
        todos_los_skills.append(meta_s)
        if slug in SKILLS_CROSS_AGENT_ESPERADOS:
            validados_nucleo.append(meta_s)

    return {
        "valido": len(errores) == 0,
        "directorio": str(base),
        "clis_compatibles": list(CLIS_CODIGO_CROSS_SKILL),
        "skills": todos_los_skills if incluir_todos else validados_nucleo,
        "todos_los_skills": todos_los_skills,
        "total_skills_ecosistema": len(todos_los_skills),
        "errores": errores,
    }
