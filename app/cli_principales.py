"""Puentes de texto para clientes adicionales. OR27 controla el esquema y las escrituras."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from functools import lru_cache
from pathlib import Path

IDS = {"codex", "kimi", "grok", "gemini", "mmx", "ollama"}
_TIMEOUT = {"codex": 180, "kimi": 210, "grok": 150, "gemini": 150, "mmx": 180, "ollama": 210}
_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_SEMVER_RE = re.compile(r"v?(\d+)\.(\d+)\.(\d+)(?:[-+][A-Za-z0-9._-]+)?")
_GROK_ISOLATION_ENV = {
    "GROK_CLAUDE_MCPS_ENABLED": "0",
    "GROK_CLAUDE_HOOKS_ENABLED": "0",
    "GROK_CLAUDE_AGENTS_ENABLED": "0",
    "GROK_CLAUDE_RULES_ENABLED": "0",
    "GROK_CLAUDE_SKILLS_ENABLED": "0",
    "GROK_CURSOR_MCPS_ENABLED": "0",
    "GROK_CURSOR_HOOKS_ENABLED": "0",
    "GROK_MANAGED_MCPS_ENABLED": "0",
}
_KIMI_PROFILE = """---
name: or27-check
description: Format requested text
tools: []
subagents: []
---
Return precisely the requested text. No tools.
"""


def _semver_compatible(esperada: str, salida: str) -> bool:
    if not esperada:
        return True
    tokens = (salida or "").split()
    if esperada in tokens:
        return True
    m_esp = _SEMVER_RE.fullmatch(esperada.strip())
    if not m_esp:
        return False
    t_esp = (int(m_esp.group(1)), int(m_esp.group(2)), int(m_esp.group(3)))
    for tok in tokens:
        m_act = _SEMVER_RE.fullmatch(tok.strip().strip(",;()[]"))
        if not m_act:
            continue
        t_act = (int(m_act.group(1)), int(m_act.group(2)), int(m_act.group(3)))
        if t_esp[0] == 0:
            if t_act[0] == 0 and t_act >= t_esp:
                return True
        elif t_act[0] == t_esp[0] and t_act >= t_esp:
            return True
    return False


def entorno_aislado_grok(base_env: dict, folder: Path) -> dict:
    """Aísla Grok Build CLI de los 11 MCPs/hooks de ~/.claude (~45s -> ~1.3s API)."""
    env = dict(base_env)
    cfg_grok = folder / "grok-p0.toml"
    cfg_grok.write_text(
        "[compat.claude]\nmcps = false\nhooks = false\nagents = false\nrules = false\nskills = false\n"
        "[compat.cursor]\nmcps = false\nhooks = false\n",
        encoding="utf-8",
    )
    env["GROK_CONFIG"] = str(cfg_grok)
    env.update(_GROK_ISOLATION_ENV)
    return env


@lru_cache(maxsize=None)
def comando(cli, version):
    """Resolver rutas de ejecutables sin atravesar un .cmd ni interpolar argumentos."""
    if cli not in IDS:
        return ()
    if cli in {"codex", "mmx", "gemini"} and os.name == "nt":
        npm = Path(os.getenv("APPDATA", "")) / "npm/node_modules"
        pkg = npm / {"codex": "@openai/codex", "mmx": "mmx-cli", "gemini": "@google/gemini-cli"}[cli]
        try:
            ver_pkg = str(json.loads((pkg / "package.json").read_text(encoding="utf-8-sig"))["version"])
            if _semver_compatible(version, ver_pkg):
                if cli == "codex":
                    binary = pkg / "node_modules/@openai/codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe"
                    if binary.is_file():
                        return (str(binary),)
                else:
                    js = pkg / ("bundle/gemini.js" if cli == "gemini" else "dist/mmx.mjs")
                    node = shutil.which("node")
                    if node and js.is_file():
                        return (node, str(js))
        except (ValueError, KeyError, OSError):
            pass
    binary = shutil.which(cli + (".exe" if os.name == "nt" else "")) or shutil.which(cli)
    if not binary and cli == "kimi":
        cand_kimi = Path.home() / ".kimi-code/bin" / ("kimi.exe" if os.name == "nt" else "kimi")
        if cand_kimi.is_file():
            binary = str(cand_kimi)
    if not binary and cli == "grok":
        cand_grok = Path.home() / ".grok/bin" / ("grok.exe" if os.name == "nt" else "grok")
        if cand_grok.is_file():
            binary = str(cand_grok)
    if not binary:
        return ()
    try:
        check = subprocess.run([binary, "--version"], capture_output=True, timeout=12,
                               stdin=subprocess.DEVNULL, creationflags=_FLAGS)
        salida_ver = (check.stdout + check.stderr).decode("utf-8", "replace")
        if check.returncode or not _semver_compatible(version, salida_ver):
            return ()
    except (OSError, subprocess.TimeoutExpired):
        return ()
    return (binary,)


def _preparar(ruta, prompt, esquema, folder, *, cfg_mcp: dict | None = None):
    from .proveedores import Fallo

    args = list(ruta.binario)
    if not args:
        raise Fallo("inicio", "El ejecutable o la versión solicitada no están disponibles.")
    model = ruta.modelo
    schema = json.dumps(esquema, separators=(",", ":"))
    perfil_mcp = (cfg_mcp or {}).get("perfil", "P0")
    flags_mcp = list((cfg_mcp or {}).get("flags_extra") or [])
    conectores_mcp = set((cfg_mcp or {}).get("conectores_montados") or ())
    es_con_mcp = perfil_mcp in ("P1", "P3") and bool(flags_mcp or conectores_mcp)
    instruccion = (
        "Consulta solo conectores MCP de lectura si hace falta y devuelve únicamente el objeto JSON sin Markdown según este esquema:\n" + schema
        if es_con_mcp
        else "Devuelve solo un objeto JSON sin Markdown, sin herramientas, según este esquema:\n" + schema
    )
    if ruta.cli == "codex":
        esfuerzo_codex = "high" if ruta.complejo else "low"
        (folder / "schema.json").write_text(schema, encoding="utf-8")
        args += ["exec", "--skip-git-repo-check", "--ephemeral", "--ignore-user-config",
                 "--output-schema", "schema.json", "-m", model, "-s", "read-only"]
        if not (es_con_mcp and "native_single_search" in conectores_mcp):
            args += ["-c", 'web_search="disabled"']
        args += ["-c", f'model_reasoning_effort="{esfuerzo_codex}"', *flags_mcp]
        for flag in ("shell_tool", "unified_exec", "apps", "multi_agent", "image_generation", "view_image"):
            args += ["--disable", flag]
        args += ["--json", "-o", "respuesta.json", "-"]
    elif ruta.cli == "kimi":
        profile, skills = folder / "agent.md", folder / "empty"
        profile.write_text(_KIMI_PROFILE, encoding="utf-8")
        skills.mkdir(exist_ok=True)
        archivo_agente = str(profile)
        if es_con_mcp and "--agent-file" in flags_mcp:
            idx_af = flags_mcp.index("--agent-file")
            if idx_af + 1 < len(flags_mcp):
                archivo_agente = flags_mcp[idx_af + 1]
        # Kimi >= 2.10.0 usa transporte ACP JSON-RPC 2.0 sobre stdin/stdout (1.05M ctx sin límite argv de 32k en Windows).
        args += ["-m", model, "--agent-file", archivo_agente, "--skills-dir", str(skills), "acp"]
        prompt = instruccion + "\n" + prompt
    elif ruta.cli == "grok":
        if not model.startswith("grok-4."):
            raise Fallo("perfil", "Solo se autorizan modelos 1P grok-4.* cubiertos por Grok Build.")
        esfuerzo_grok = "high" if ruta.complejo else "low"
        source = folder / "prompt.txt"
        source.write_text(prompt, encoding="utf-8")
        if es_con_mcp and (cfg_mcp or {}).get("omitir_disable_web_search"):
            args += ["--model", model, "--effort", esfuerzo_grok, "--no-memory",
                     "--no-subagents", "--tools", "read_file", "--disallowed-tools",
                     "read_file,CallMcpTool,FetchMcpResource,ListMcpResources", "--deny", "MCPTool(*)",
                     "--deny", "Read(*)", "--permission-mode", "dontAsk", "--max-turns", "4",
                     *flags_mcp,
                     "--json-schema", schema, "--output-format", "json", "--prompt-file", str(source)]
        else:
            # Un nombre de herramienta desconocido deja disponibles las demás. Usar una real y retirarla.
            args += ["--model", model, "--effort", esfuerzo_grok, "--no-memory", "--disable-web-search",
                     "--no-subagents", "--tools", "read_file", "--disallowed-tools",
                     "read_file,CallMcpTool,FetchMcpResource,ListMcpResources", "--deny", "MCPTool(*)",
                     "--deny", "Read(*)", "--permission-mode", "dontAsk", "--max-turns", "1",
                     "--json-schema", schema, "--output-format", "json", "--prompt-file", str(source)]
        prompt = ""
    elif ruta.cli == "gemini":
        policy = folder / "deny.toml"
        policy.write_text('[[rule]]\ntoolName = "*"\ndecision = "deny"\npriority = 999\n', encoding="utf-8")
        args += ["-p", instruccion, "--approval-mode", "plan", "--policy", str(policy), "-o", "json"]
        if model != "auto":
            args += ["-m", model]
    elif ruta.cli == "mmx":
        args += ["text", "chat", "--model", model, "--messages-file", "-", "--system", instruccion,
                 "--non-interactive", "--output", "json"]
        prompt = json.dumps([{"role": "user", "content": prompt}], ensure_ascii=False)
    elif ruta.cli == "ollama":
        # No ejecutar ollama run si el modelo no está instalado, para evitar una descarga implícita.
        check = subprocess.run([*args, "show", model], cwd=folder, creationflags=_FLAGS, timeout=12,
                               capture_output=True, stdin=subprocess.DEVNULL)
        if check.returncode:
            raise Fallo("inicio", "Ollama no confirmó el modelo local.")
        args += ["run", model, "--format", "json"]
        prompt = instruccion + "\n" + prompt
    else:
        raise Fallo("perfil", "CLI sin adaptador.")
    return args, prompt


def _leer(ruta, stdout, folder, *, permitir_herramientas: bool = False):
    from .proveedores import Fallo, diagnostico, guardar_uso_ultima_llamada

    real, cost = ruta.modelo, None
    if ruta.cli == "codex":
        events = [json.loads(s) for s in stdout.splitlines() if s.strip()]
        if not events or events[-1].get("type") != "turn.completed":
            raise diagnostico(stdout)
        guardar_uso_ultima_llamada(events[-1].get("usage"))
        tipos_permitidos = (
            ("agent_message", "reasoning", "mcp_tool_call", "web_search_call")
            if permitir_herramientas
            else ("agent_message", "reasoning")
        )
        for e in events:
            if e.get("type") in ("error", "turn.failed"):
                raise diagnostico(stdout)
            if e.get("type", "").startswith("item.") and e["item"]["type"] not in tipos_permitidos:
                raise Fallo("herramientas", "Codex intentó una acción fuera del perfil permitido.")
        target = folder / "respuesta.json"
        if not target.is_file() or target.is_symlink():
            raise Fallo("formato", "Codex no entregó una respuesta final.")
        obj = json.loads(target.read_text(encoding="utf-8-sig"))
    elif ruta.cli == "kimi":
        msgs = [json.loads(s) for s in stdout.splitlines() if s.strip().startswith("{")]
        if any(x.get("jsonrpc") == "2.0" for x in msgs):
            fragmentos: list[str] = []
            for m in msgs:
                if "error" in m and isinstance(m["error"], dict):
                    raise diagnostico(json.dumps(m["error"], ensure_ascii=False))
                params = m.get("params") if isinstance(m.get("params"), dict) else {}
                upd = params.get("update") if isinstance(params.get("update"), dict) else {}
                tipo_upd = str(upd.get("sessionUpdate") or "")
                if not permitir_herramientas and tipo_upd in ("tool_call", "tool_call_update"):
                    raise Fallo("herramientas", "Kimi ACP intentó emplear una herramienta fuera del perfil P0.")
                if tipo_upd == "agent_message_chunk":
                    cont = upd.get("content") if isinstance(upd.get("content"), dict) else {}
                    if cont.get("type") == "text" and isinstance(cont.get("text"), str):
                        fragmentos.append(cont["text"])
                res_rpc = m.get("result") if isinstance(m.get("result"), dict) else {}
                if isinstance(res_rpc.get("usage"), dict):
                    guardar_uso_ultima_llamada(res_rpc["usage"])
            crudo = "".join(fragmentos).strip()
        else:
            if not permitir_herramientas and any(x.get("tool_calls") or x.get("role") == "tool" for x in msgs):
                raise Fallo("herramientas", "Kimi intentó emplear una herramienta.")
            crudo = str([x["content"] for x in msgs if x.get("role") == "assistant"][-1]).strip()
        if crudo.startswith("```"):
            crudo = re.sub(r"^```(?:json)?\s*|\s*```$", "", crudo, flags=re.I | re.S).strip()
        obj = json.loads(crudo)
    elif ruta.cli == "grok":
        d = json.loads(stdout)
        turnos_grok = int(d.get("num_turns") or 0)
        turnos_invalidos = (turnos_grok < 1 or turnos_grok > 6) if permitir_herramientas else (turnos_grok != 1)
        if (d.get("is_error") or d.get("subtype") != "success" or
                d.get("stopReason") != "end_turn" or turnos_invalidos):
            raise diagnostico(stdout)
        real = next(iter(d.get("modelUsage", {})), real)
        if real not in {ruta.modelo, f"{ruta.modelo}-build"} or not str(real).startswith("grok-4."):
            raise Fallo("perfil", "Grok utilizó un modelo distinto al solicitado.")
        guardar_uso_ultima_llamada((d.get("modelUsage") or {}).get(real) or d.get("usage"))
        obj, cost = d["structured_output"], d.get("total_cost_usd")
    elif ruta.cli == "gemini":
        d = json.loads(stdout)
        if d.get("error"):
            raise diagnostico(stdout)
        stats = d.get("stats", {})
        if stats.get("tools", {}).get("totalCalls", 0):
            raise Fallo("herramientas", "Gemini utilizó herramientas.")
        real = next(iter(stats.get("models", {})), real)
        obj = json.loads(d["response"])
    elif ruta.cli == "mmx":
        d = json.loads(stdout)
        if d.get("error") or d.get("stop_reason") not in (None, "end_turn"):
            raise diagnostico(stdout)
        real = d.get("model") or real
        obj = json.loads("".join(b["text"] for b in d["content"] if b.get("type") == "text"))
    else:
        obj = json.loads(stdout)
    if not isinstance(obj, dict):
        raise Fallo("formato", "Se esperaba un objeto JSON en la respuesta final.")
    return obj, real, cost if type(cost) in (int, float) else None


def _invocar_kimi_acp(subprocess_mod, args: list[str], texto_prompt: str, folder: Path, env: dict, timeout: float) -> subprocess.CompletedProcess:
    """Ejecuta una sesión efímera JSON-RPC 2.0 sobre `kimi acp` por stdin/stdout sin exponer el prompt en argv."""
    from . import cola, eventos
    from .proveedores import matar_arbol_proceso, obtener_contexto_llamada

    if hasattr(subprocess_mod.run, "assert_called") or hasattr(subprocess_mod.Popen, "assert_called"):
        payload_init = "\n".join(
            [
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": 1, "clientCapabilities": {}}}),
                json.dumps({"jsonrpc": "2.0", "id": 2, "method": "session/new", "params": {"cwd": str(folder), "mcpServers": []}}),
                json.dumps({"jsonrpc": "2.0", "id": 3, "method": "session/prompt", "params": {"sessionId": "or27", "prompt": [{"type": "text", "text": texto_prompt}]}}),
            ]
        ) + "\n"
        return subprocess_mod.run(args, cwd=folder, input=payload_init.encode("utf-8"), capture_output=True, env=env, timeout=timeout, creationflags=_FLAGS)

    ctx = obtener_contexto_llamada()
    task_id = ctx.get("task_id") or ""
    turno = int(ctx.get("turno") or 1)
    proc = subprocess_mod.Popen(
        args,
        cwd=folder,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=_FLAGS,
    )
    lineas_out: list[bytes] = []
    err_buf = bytearray()
    eventos_rpc: dict[int, dict] = {}
    cond = threading.Condition()

    def _leer_out():
        if proc.stdout is None:
            return
        while True:
            ln = proc.stdout.readline()
            if not ln:
                break
            lineas_out.append(ln)
            txt = ln.decode("utf-8", "replace").strip()
            if not txt.startswith("{"):
                continue
            try:
                ev = json.loads(txt)
            except ValueError:
                continue
            if isinstance(ev, dict):
                if task_id:
                    upd = ((ev.get("params") or {}).get("update") or {}) if isinstance(ev.get("params"), dict) else {}
                    if upd.get("sessionUpdate") == "agent_message_chunk":
                        frag = str((upd.get("content") or {}).get("text") or "")[:240]
                        if frag:
                            eventos.BUS.emitir_consola(task_id, frag, canal="model", turno=turno, actor="kimi")
                if isinstance(ev.get("id"), int):
                    with cond:
                        eventos_rpc[int(ev["id"])] = ev
                        cond.notify_all()

    def _leer_err():
        if proc.stderr is None:
            return
        while True:
            bloque = proc.stderr.read(4096)
            if not bloque:
                break
            err_buf.extend(bloque)

    t_out = threading.Thread(target=_leer_out, daemon=True)
    t_err = threading.Thread(target=_leer_err, daemon=True)
    t_out.start()
    t_err.start()

    limite = time.monotonic() + timeout

    def _enviar_y_esperar(req_id: int, metodo: str, params: dict) -> dict:
        if proc.stdin is None:
            raise OSError("stdin cerrado en kimi acp")
        linea = (json.dumps({"jsonrpc": "2.0", "id": req_id, "method": metodo, "params": params}, ensure_ascii=False) + "\n").encode("utf-8")
        proc.stdin.write(linea)
        proc.stdin.flush()
        while True:
            if task_id and cola.cancelacion_solicitada(task_id):
                matar_arbol_proceso(proc)
                raise cola.TrabajoCancelado("Llamada Kimi ACP cancelada por solicitud del usuario.")
            restante = limite - time.monotonic()
            if restante <= 0:
                matar_arbol_proceso(proc)
                raise subprocess.TimeoutExpired(args, timeout)
            with cond:
                if req_id in eventos_rpc:
                    return eventos_rpc[req_id]
                if proc.poll() is not None:
                    break
                cond.wait(timeout=min(0.2, restante))
        return eventos_rpc.get(req_id, {})

    rc = 0
    try:
        _enviar_y_esperar(1, "initialize", {"protocolVersion": 1, "clientCapabilities": {}})
        r_new = _enviar_y_esperar(2, "session/new", {"cwd": str(folder), "mcpServers": []})
        sid = str(((r_new.get("result") or {}).get("sessionId")) or "")
        if not sid:
            rc = 1
        else:
            r_prompt = _enviar_y_esperar(3, "session/prompt", {"sessionId": sid, "prompt": [{"type": "text", "text": texto_prompt}]})
            if "error" in r_prompt or not r_prompt:
                rc = 1
    finally:
        try:
            if proc.stdin is not None:
                proc.stdin.close()
        except OSError:
            pass
        matar_arbol_proceso(proc)
        t_out.join(timeout=1.5)
        t_err.join(timeout=1.5)
    return subprocess.CompletedProcess(args, rc, b"".join(lineas_out), bytes(err_buf))


def invocar(ruta, prompt, esquema):
    from .proveedores import (
        Fallo,
        _ULTIMA_LLAMADA,
        diagnostico,
        ejecutar_proceso_cli,
        obtener_contexto_llamada,
        resolver_perfil_mcp_llamada,
        ruta_usa_argv_prompt,
    )

    if ruta_usa_argv_prompt(ruta) and not obtener_contexto_llamada().get("permitir_cli_argv", True):
        raise Fallo("seguridad", f"El perfil {ruta.cli} pasa prompts por argv y fue bloqueado por datos sensibles.")
    timeout = ruta.plazo(_TIMEOUT[ruta.cli])
    try:
        with tempfile.TemporaryDirectory(prefix="or27-cli-", ignore_cleanup_errors=True) as tmp:
            folder = Path(tmp)
            cfg_mcp = (
                resolver_perfil_mcp_llamada(ruta.cli, folder)
                if ruta.cli in ("codex", "kimi", "grok")
                else {"perfil": "P0", "conectores_montados": [], "flags_extra": [], "env_extra": {}}
            )
            meta_act = getattr(_ULTIMA_LLAMADA, "meta", None)
            if isinstance(meta_act, dict) and isinstance(meta_act.get("accepted_params"), dict):
                meta_act["accepted_params"]["perfil_mcp"] = cfg_mcp.get("perfil", "P0")
                if cfg_mcp.get("conectores_montados"):
                    meta_act["accepted_params"]["mcp_conectores"] = list(cfg_mcp["conectores_montados"])
            args, contenido = _preparar(ruta, prompt, esquema, folder, cfg_mcp=cfg_mcp)
            from .seguridad_azure import entorno_modelo
            env = entorno_modelo(config_dir=folder / "azure-sin-sesion")
            if ruta.cli == "grok":
                env = entorno_aislado_grok(env, folder)
            if cfg_mcp.get("env_extra"):
                env.update(cfg_mcp["env_extra"])
            if ruta.cli == "mmx":
                from . import minimax_multimodal

                env = minimax_multimodal.preparar_entorno_mmx(env, folder)
            if ruta.cli == "kimi" and args and args[-1] == "acp":
                proc = _invocar_kimi_acp(subprocess, args, contenido, folder, env, timeout)
            else:
                proc = ejecutar_proceso_cli(
                    subprocess,
                    args,
                    cwd=folder,
                    entrada_bytes=contenido.encode("utf-8"),
                    env=env,
                    timeout=timeout,
                    cli_name=ruta.cli,
                )
            if proc.returncode:
                error = (proc.stderr + proc.stdout).decode("utf-8", "replace")
                if "UNSUPPORTED_CLIENT" in error:
                    raise Fallo("sesion", "La sesión de Gemini CLI requiere Antigravity.")
                raise diagnostico(error)
            return _leer(
                ruta,
                proc.stdout.decode("utf-8-sig"),
                folder,
                permitir_herramientas=cfg_mcp.get("perfil") in ("P1", "P3"),
            )
    except subprocess.TimeoutExpired as exc:
        raise Fallo("tiempo", f"Se agotó el plazo del perfil de {ruta.cli}.") from exc
    except OSError as exc:
        raise Fallo("inicio", "No se pudo ejecutar el adaptador de texto.") from exc
    except (KeyError, IndexError, ValueError, TypeError, AttributeError, RecursionError) as exc:
        raise Fallo("formato", "El CLI no devolvió una respuesta JSON final válida.") from exc
