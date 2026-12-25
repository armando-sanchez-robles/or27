"""Clientes de texto adicionales. Solo ejecutar perfiles con validación registrada."""
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

IDS = {"opencode", "copilot", "codebuddy", "muse", "zai", "openclaw"}
PREFIJOS_OPENCODE_PLANOS = ("zai-coding-plan/", "minimax/")
MODELOS_OPENCODE_BLOQUEADOS = frozenset({"minimax/MiniMax-M4-Highspeed"})
_SEMVER_RE = re.compile(r"v?(\d+)\.(\d+)\.(\d+)(?:[-+][A-Za-z0-9._-]+)?")
PAQUETES = {
    "opencode": ("opencode-ai", "bin/opencode.exe"),
    "copilot": ("@github/copilot", "node_modules/@github/copilot-win32-x64/copilot.exe"),
    "codebuddy": ("@tencent-ai/codebuddy-code", "bin/codebuddy"),
}


def _semver_compatible(esperada: str, actual: str) -> bool:
    if not esperada:
        return True
    if esperada == actual:
        return True
    m_e = _SEMVER_RE.fullmatch(esperada.strip())
    m_a = _SEMVER_RE.fullmatch((actual or "").strip())
    if not (m_e and m_a):
        return False
    t_e = (int(m_e.group(1)), int(m_e.group(2)), int(m_e.group(3)))
    t_a = (int(m_a.group(1)), int(m_a.group(2)), int(m_a.group(3)))
    return (t_a[0] == 0 and t_a >= t_e) if t_e[0] == 0 else (t_a[0] == t_e[0] and t_a >= t_e)


def validar_modelo_opencode_plano(modelo: str) -> None:
    """Garantiza que OpenCode solo invoque rutas cubiertas por suscripción plana (bloquea zai/* PAYG y M4-Highspeed)."""
    from .proveedores import Fallo

    cand = (modelo or "").strip()
    if cand in MODELOS_OPENCODE_BLOQUEADOS or not cand.startswith(PREFIJOS_OPENCODE_PLANOS):
        raise Fallo(
            "perfil",
            f"Modelo {cand!r} bloqueado en OpenCode: solo se permiten suscripciones planas zai-coding-plan/* y minimax/* Explore.",
        )


def comando(cli, version):
    """Resuelve directamente el ejecutable o Node. No pasar peticiones a cmd.exe."""
    if cli == "muse":
        wsl = shutil.which("wsl.exe")
        path = Path.home() / ".local/bin/muse.cmd"
        if wsl and path.is_file():
            maestro = re.search(r"(?m)^wsl -d Ubuntu --exec (/home/[A-Za-z0-9_.-]+/\.local/bin/muse) %\*",
                                path.read_text(encoding="utf-8", errors="replace"))
            if maestro:
                return (wsl, "-d", "Ubuntu", "--exec", "/usr/bin/timeout", "120", maestro[1])
        return ()
    if cli in PAQUETES and os.getenv("APPDATA"):
        package, rel = PAQUETES[cli]
        base = Path(os.environ["APPDATA"]) / "npm/node_modules" / package
        try:
            instalado = json.loads((base / "package.json").read_text(encoding="utf-8-sig"))
            exe = base / rel
            if _semver_compatible(version, str(instalado.get("version") or "")) and exe.is_file():
                if cli == "codebuddy":
                    node = shutil.which("node")
                    return (node, str(exe)) if node else ()
                return (str(exe),)
        except (ValueError, OSError):
            pass
    exe_path = shutil.which(cli + (".exe" if os.name == "nt" else "")) or shutil.which(cli)
    if exe_path and cli in PAQUETES:
        try:
            chk = subprocess.run([exe_path, "--version"], stdin=subprocess.DEVNULL, capture_output=True,
                                 timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            ver_out = (chk.stdout + chk.stderr).decode("utf-8", "replace").strip().split()
            if not chk.returncode and any(_semver_compatible(version, tok) for tok in ver_out):
                return (exe_path,)
        except (OSError, subprocess.TimeoutExpired):
            return ()
    return ()


def _preparar(ruta, prompt, esquema, carpeta, *, cfg_mcp: dict | None = None):
    from .proveedores import Fallo

    args = list(ruta.binario)
    if not args:
        raise Fallo("inicio", "No se encontró el ejecutable del perfil.")
    formato = json.dumps(esquema, separators=(",", ":"))
    texto = prompt + "\nDevuelve solo el objeto JSON sin Markdown. Esquema obligatorio:\n" + formato
    from .seguridad_azure import entorno_modelo
    env = entorno_modelo(dict(os.environ, NO_COLOR="1", CI="1"), carpeta / "azure-sin-sesion")
    if ruta.cli == "opencode":
        validar_modelo_opencode_plano(ruta.modelo)
        variante = "high" if ruta.complejo else "low"
        env.update(
            OPENCODE_CONFIG_CONTENT=json.dumps({"permission": {"*": "deny"}, "mcp": {}}),
            OPENCODE_DISABLE_AUTOUPDATE="1",
            OPENCODE_DISABLE_DEFAULT_PLUGINS="1",
        )
        if (cfg_mcp or {}).get("perfil") in ("P1", "P3") and (cfg_mcp or {}).get("env_extra"):
            env.update(cfg_mcp["env_extra"])
        args.extend(["run", "--pure", "--format", "json", "--variant", variante, "-m", ruta.modelo])
    elif ruta.cli == "codebuddy":
        env["DISABLE_AUTOUPDATER"] = "1"
        args.extend(["-p", "--tools", "", "--strict-mcp-config", "--permission-mode", "dontAsk",
                     "--no-session-persistence", "--setting-sources", "project", "--model", ruta.modelo,
                     "--output-format", "json", "--max-turns", "3"])
    elif ruta.cli == "copilot":
        args.extend(["--no-auto-update", "--no-ask-user", "--no-custom-instructions", "--disable-builtin-mcps",
                     "--available-tools=or27_none", "--deny-tool=*", "--model", ruta.modelo,
                     "--stream", "off", "--output-format", "json", "--log-dir", str(carpeta / "logs"),
                     "-p", texto])
        if len(subprocess.list2cmdline(args).encode("utf-16-le")) > 60000:
            raise Fallo("contexto", "La petición sobrepasa el límite de argumentos de Copilot para Windows.")
        texto = ""
    elif ruta.cli == "muse":
        (carpeta / "peticion.txt").write_text(texto, encoding="utf-8")
        args.extend(["exec", "--json", "--disable-write", "--disable-shell", "--disable-web-tools",
                     "--max-model-steps", "1", "--no-foreign-personal-context", "--no-session-log",
                     "--worktree", "off", "--reasoning-effort", "low", "--prompt-file", "peticion.txt"])
        texto = ""
    else:
        raise Fallo("perfil", "El cliente carece de un perfil de texto sin herramientas comprobado.")
    return args, texto.encode("utf-8"), env



def _leer(cli, stdout, *, permitir_herramientas: bool = False):
    from .proveedores import Fallo, diagnostico

    if cli == "codebuddy":
        eventos = json.loads(stdout)
        if not isinstance(eventos, list):
            raise ValueError("Se requiere lista JSON")
        for evento in eventos:
            bloques = evento.get("content")
            if isinstance(bloques, list) and any(b.get("type") in ("tool_use", "tool_result", "tool_call", "function_call") for b in bloques):
                raise Fallo("herramientas", "CodeBuddy intentó usar herramientas.")
        obj = eventos[-1]
        if obj.get("type") != "result" or obj.get("is_error") or obj.get("subtype") != "success":
            raise diagnostico(str(obj))
        autor = next((e for e in reversed(eventos) if e.get("role") == "assistant"), {})
        modelo = autor.get("providerData", {}).get("model")
        if not isinstance(modelo, str) or not re.fullmatch(r"[A-Za-z0-9._:/-]{1,100}", modelo):
            modelo = None
        return obj["result"], obj.get("total_cost_usd"), modelo
    eventos = [json.loads(linea) for linea in stdout.splitlines() if linea.strip()]
    if cli == "muse":
        terminal = [e for e in eventos if e.get("payload_type", "").startswith("run.terminal.")][-1]
        if terminal.get("payload_type") != "run.terminal.completed":
            raise diagnostico(stdout)
        return terminal["payload"]["text"], None, None
    if any(e.get("type") in ("error", "session.error", "turn.failed") for e in eventos):
        raise diagnostico(stdout)
    prefijos_prohibidos = ("permission",) if (permitir_herramientas and cli == "opencode") else ("tool", "permission")
    if any(e.get("type", "").startswith(prefijos_prohibidos) for e in eventos):
        raise Fallo("herramientas", "Se recibió una solicitud de herramienta inesperada.")
    if cli == "opencode":
        from .proveedores import guardar_uso_ultima_llamada

        partes = [e["part"] for e in eventos if e.get("type") == "text"]
        fin = [e["part"] for e in eventos if e.get("type") == "step_finish"][-1]
        if fin.get("reason") != "stop":
            raise Fallo("formato", "OpenCode no confirmó el final de la respuesta.")
        toks = fin.get("tokens")
        if isinstance(toks, dict):
            cache_d = toks.get("cache") if isinstance(toks.get("cache"), dict) else {}
            guardar_uso_ultima_llamada(
                {
                    "input_tokens": toks.get("input", 0),
                    "output_tokens": toks.get("output", 0),
                    "reasoning_tokens": toks.get("reasoning", 0),
                    "cache_read_input_tokens": cache_d.get("read", 0),
                    "cache_write_tokens": cache_d.get("write", 0),
                }
            )
        texto_oc = "".join(p["text"] for p in partes).strip()
        if texto_oc.startswith("```"):
            texto_oc = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto_oc, flags=re.I | re.S).strip()
        return texto_oc, fin.get("cost"), None
    if cli == "copilot":
        turnos = [e["data"] for e in eventos if e.get("type") == "assistant.message"]
        if any(t.get("toolRequests") for t in turnos):
            raise Fallo("herramientas", "Copilot intentó usar herramientas.")
        return turnos[-1]["content"], None, None
    raise Fallo("perfil", "No hay analizador validado para este cliente.")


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
    plazo = {"opencode": 180, "copilot": 150, "codebuddy": 180, "muse": 140}.get(ruta.cli)
    if not plazo:
        raise Fallo("perfil", "Cliente pendiente de un contrato de ejecución sin herramientas.")
    plazo = ruta.plazo(plazo)
    try:
        with tempfile.TemporaryDirectory(prefix="or27-cli-", ignore_cleanup_errors=True) as temporal:
            tmp_dir = Path(temporal)
            cfg_mcp = (
                resolver_perfil_mcp_llamada(ruta.cli, tmp_dir)
                if ruta.cli == "opencode"
                else {"perfil": "P0", "conectores_montados": [], "flags_extra": [], "env_extra": {}}
            )
            meta_act = getattr(_ULTIMA_LLAMADA, "meta", None)
            if isinstance(meta_act, dict) and isinstance(meta_act.get("accepted_params"), dict):
                meta_act["accepted_params"]["perfil_mcp"] = cfg_mcp.get("perfil", "P0")
                if cfg_mcp.get("conectores_montados"):
                    meta_act["accepted_params"]["mcp_conectores"] = list(cfg_mcp["conectores_montados"])
            args, entrada, env = _preparar(ruta, prompt, esquema, tmp_dir, cfg_mcp=cfg_mcp)
            try:
                res = ejecutar_proceso_cli(
                    subprocess,
                    args,
                    cwd=temporal,
                    entrada_bytes=entrada,
                    env=env,
                    timeout=plazo,
                    cli_name=ruta.cli,
                )
            except subprocess.TimeoutExpired as exc:
                raise Fallo("tiempo", f"El cliente superó el plazo de {plazo} s.") from exc
            out, err = res.stdout, res.stderr
            if res.returncode or not out.strip():
                raise diagnostico((err + out).decode("utf-8", "replace"))
            datos, coste, modelo = _leer(
                ruta.cli,
                out.decode("utf-8-sig"),
                permitir_herramientas=cfg_mcp.get("perfil") in ("P1", "P3"),
            )
            if isinstance(datos, str):
                datos = json.loads(datos)
            if not isinstance(datos, dict):
                raise ValueError("objeto requerido")
            return datos, modelo or ruta.modelo, coste if isinstance(coste, (int, float)) else None
    except (ValueError, IndexError, KeyError, AttributeError, TypeError) as exc:
        raise Fallo("formato", "El CLI no devolvió el objeto JSON final requerido.") from exc
    except OSError as exc:
        raise Fallo("inicio", "No se pudo iniciar el perfil del cliente adicional.") from exc
