"""Puentes de texto para clientes adicionales. OR27 controla el esquema y las escrituras."""
import json
import os
import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

IDS = {"codex", "kimi", "grok", "gemini", "mmx", "ollama"}
_TIMEOUT = {"codex": 180, "kimi": 210, "grok": 150, "gemini": 150, "mmx": 180, "ollama": 210}
_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_KIMI_PROFILE = """---
name: or27-check
description: Format requested text
tools: []
subagents: []
---
Return precisely the requested text. No tools.
"""


@lru_cache(maxsize=None)
def comando(cli, version):
    """Resolver rutas de ejecutables sin atravesar un .cmd ni interpolar argumentos."""
    if cli not in IDS:
        return ()
    if cli in {"codex", "mmx", "gemini"} and os.name == "nt":
        npm = Path(os.getenv("APPDATA", "")) / "npm/node_modules"
        pkg = npm / {"codex": "@openai/codex", "mmx": "mmx-cli", "gemini": "@google/gemini-cli"}[cli]
        try:
            if json.loads((pkg / "package.json").read_text(encoding="utf-8-sig"))["version"] != version:
                return ()
        except (ValueError, KeyError, OSError):
            return ()
        if cli == "codex":
            binary = pkg / "node_modules/@openai/codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe"
            return (str(binary),) if binary.is_file() else ()
        js = pkg / ("bundle/gemini.js" if cli == "gemini" else "dist/mmx.mjs")
        node = shutil.which("node")
        return (node, str(js)) if node and js.is_file() else ()
    binary = shutil.which(cli + (".exe" if os.name == "nt" else ""))
    if not binary:
        return ()
    try:
        check = subprocess.run([binary, "--version"], capture_output=True, timeout=12,
                               stdin=subprocess.DEVNULL, creationflags=_FLAGS)
        if check.returncode or version and version not in check.stdout.decode("utf-8", "replace").split():
            return ()
    except (OSError, subprocess.TimeoutExpired):
        return ()
    return (binary,)


def _preparar(ruta, prompt, esquema, folder):
    from .proveedores import Fallo

    args = list(ruta.binario)
    if not args:
        raise Fallo("inicio", "El ejecutable o la versión solicitada no están disponibles.")
    model = ruta.modelo
    schema = json.dumps(esquema, separators=(",", ":"))
    instruccion = "Devuelve solo un objeto JSON sin Markdown, sin herramientas, según este esquema:\n" + schema
    if ruta.cli == "codex":
        (folder / "schema.json").write_text(schema, encoding="utf-8")
        args += ["exec", "--skip-git-repo-check", "--ephemeral", "--ignore-user-config",
                 "--output-schema", "schema.json", "-m", model, "-s", "read-only",
                 "-c", 'web_search="disabled"', "-c", 'model_reasoning_effort="low"']
        for flag in ("shell_tool", "unified_exec", "apps", "multi_agent", "image_generation", "view_image"):
            args += ["--disable", flag]
        args += ["--json", "-o", "respuesta.json", "-"]
    elif ruta.cli == "kimi":
        if (Path.home() / ".kimi-code/mcp.json").exists():
            raise Fallo("perfil", "Kimi tiene integraciones MCP adicionales. Revalida el perfil de texto.")
        profile, skills = folder / "agent.md", folder / "empty"
        profile.write_text(_KIMI_PROFILE, encoding="utf-8")
        skills.mkdir()
        # Kimi 2.10.0 no acepta stdin para -p. Limitar longitud antes de crear el proceso en Windows.
        args += ["-m", model, "--agent-file", str(profile), "--skills-dir", str(skills),
                 "--output-format", "stream-json", "-p", instruccion + "\n" + prompt]
        if len(subprocess.list2cmdline(args).encode("utf-16-le")) > 64000:
            raise Fallo("contexto", "La solicitud excede la línea de comandos disponible para Kimi.")
        prompt = ""
    elif ruta.cli == "grok":
        source = folder / "prompt.txt"
        source.write_text(prompt, encoding="utf-8")
        # Un nombre de herramienta desconocido deja disponibles las demás. Usar una real y retirarla.
        args += ["--model", model, "--effort", "low", "--no-memory", "--disable-web-search",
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


def _leer(ruta, stdout, folder):
    from .proveedores import Fallo, diagnostico, guardar_uso_ultima_llamada

    real, cost = ruta.modelo, None
    if ruta.cli == "codex":
        events = [json.loads(s) for s in stdout.splitlines() if s.strip()]
        if not events or events[-1].get("type") != "turn.completed":
            raise diagnostico(stdout)
        guardar_uso_ultima_llamada(events[-1].get("usage"))
        for e in events:
            if e.get("type") in ("error", "turn.failed"):
                raise diagnostico(stdout)
            if e.get("type", "").startswith("item.") and e["item"]["type"] not in ("agent_message", "reasoning"):
                raise Fallo("herramientas", "Codex intentó una acción fuera del perfil de texto.")
        target = folder / "respuesta.json"
        if not target.is_file() or target.is_symlink():
            raise Fallo("formato", "Codex no entregó una respuesta final.")
        obj = json.loads(target.read_text(encoding="utf-8-sig"))
    elif ruta.cli == "kimi":
        msgs = [json.loads(s) for s in stdout.splitlines() if s.strip()]
        if any(x.get("tool_calls") or x.get("role") == "tool" for x in msgs):
            raise Fallo("herramientas", "Kimi intentó emplear una herramienta.")
        obj = json.loads([x["content"] for x in msgs if x.get("role") == "assistant"][-1])
    elif ruta.cli == "grok":
        d = json.loads(stdout)
        if (d.get("is_error") or d.get("subtype") != "success" or
                d.get("stopReason") != "end_turn" or d.get("num_turns") != 1):
            raise diagnostico(stdout)
        real = next(iter(d.get("modelUsage", {})), real)
        if real != ruta.modelo:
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


def invocar(ruta, prompt, esquema):
    from .proveedores import (
        CLIS_ARGV_PROMPT,
        Fallo,
        diagnostico,
        ejecutar_proceso_cli,
        obtener_contexto_llamada,
    )

    if ruta.cli in CLIS_ARGV_PROMPT and not obtener_contexto_llamada().get("permitir_cli_argv", True):
        raise Fallo("seguridad", f"El perfil {ruta.cli} pasa prompts por argv y fue bloqueado por datos sensibles.")
    timeout = ruta.plazo(_TIMEOUT[ruta.cli])
    try:
        with tempfile.TemporaryDirectory(prefix="or27-cli-", ignore_cleanup_errors=True) as tmp:
            folder = Path(tmp)
            args, contenido = _preparar(ruta, prompt, esquema, folder)
            from .seguridad_azure import entorno_modelo
            proc = ejecutar_proceso_cli(
                subprocess,
                args,
                cwd=folder,
                entrada_bytes=contenido.encode("utf-8"),
                env=entorno_modelo(config_dir=folder / "azure-sin-sesion"),
                timeout=timeout,
                cli_name=ruta.cli,
            )
            if proc.returncode:
                error = (proc.stderr + proc.stdout).decode("utf-8", "replace")
                if "UNSUPPORTED_CLIENT" in error:
                    raise Fallo("sesion", "La sesión de Gemini CLI requiere Antigravity.")
                raise diagnostico(error)
            return _leer(ruta, proc.stdout.decode("utf-8-sig"), folder)
    except subprocess.TimeoutExpired as exc:
        raise Fallo("tiempo", f"Se agotó el plazo del perfil de {ruta.cli}.") from exc
    except OSError as exc:
        raise Fallo("inicio", "No se pudo ejecutar el adaptador de texto.") from exc
    except (KeyError, IndexError, ValueError, TypeError, AttributeError, RecursionError) as exc:
        raise Fallo("formato", "El CLI no devolvió una respuesta JSON final válida.") from exc
