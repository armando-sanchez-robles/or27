"""Clientes de texto adicionales. Solo ejecutar perfiles con validación registrada."""
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

IDS = {"opencode", "copilot", "codebuddy", "muse", "zai", "openclaw"}
PAQUETES = {
    "opencode": ("opencode-ai", "bin/opencode.exe"),
    "copilot": ("@github/copilot", "node_modules/@github/copilot-win32-x64/copilot.exe"),
    "codebuddy": ("@tencent-ai/codebuddy-code", "bin/codebuddy"),
}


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
    if cli not in PAQUETES or not os.getenv("APPDATA"):
        return ()
    package, rel = PAQUETES[cli]
    base = Path(os.environ["APPDATA"]) / "npm/node_modules" / package
    try:
        instalado = json.loads((base / "package.json").read_text(encoding="utf-8-sig"))
    except (ValueError, OSError):
        return ()
    exe = base / rel
    if instalado.get("version") != version or not exe.is_file():
        return ()
    if cli == "codebuddy":
        node = shutil.which("node")
        return (node, str(exe)) if node else ()
    return (str(exe),)


def _preparar(ruta, prompt, esquema, carpeta):
    from .proveedores import Fallo

    args = list(ruta.binario)
    if not args:
        raise Fallo("inicio", "No se encontró el ejecutable del perfil.")
    formato = json.dumps(esquema, separators=(",", ":"))
    texto = prompt + "\nDevuelve solo el objeto JSON sin Markdown. Esquema obligatorio:\n" + formato
    from .seguridad_azure import entorno_modelo
    env = entorno_modelo(dict(os.environ, NO_COLOR="1", CI="1"), carpeta / "azure-sin-sesion")
    if ruta.cli == "opencode":
        env.update(OPENCODE_CONFIG_CONTENT=json.dumps({"permission": {"*": "deny"}}),
                   OPENCODE_DISABLE_AUTOUPDATE="1", OPENCODE_DISABLE_DEFAULT_PLUGINS="1")
        args.extend(["run", "--pure", "--format", "json", "-m", ruta.modelo])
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



def _leer(cli, stdout):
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
    if any(e.get("type", "").startswith(("tool", "permission")) for e in eventos):
        raise Fallo("herramientas", "Se recibió una solicitud de herramienta inesperada.")
    if cli == "opencode":
        partes = [e["part"] for e in eventos if e.get("type") == "text"]
        fin = [e["part"] for e in eventos if e.get("type") == "step_finish"][-1]
        if fin.get("reason") != "stop":
            raise Fallo("formato", "OpenCode no confirmó el final de la respuesta.")
        return "".join(p["text"] for p in partes), fin.get("cost"), None
    if cli == "copilot":
        turnos = [e["data"] for e in eventos if e.get("type") == "assistant.message"]
        if any(t.get("toolRequests") for t in turnos):
            raise Fallo("herramientas", "Copilot intentó usar herramientas.")
        return turnos[-1]["content"], None, None
    raise Fallo("perfil", "No hay analizador validado para este cliente.")


def invocar(ruta, prompt, esquema):
    from .proveedores import Fallo, diagnostico

    plazo = {"opencode": 180, "copilot": 150, "codebuddy": 180, "muse": 140}.get(ruta.cli)
    if not plazo:
        raise Fallo("perfil", "Cliente pendiente de un contrato de ejecución sin herramientas.")
    plazo = ruta.plazo(plazo)
    try:
        with tempfile.TemporaryDirectory(prefix="or27-cli-", ignore_cleanup_errors=True) as temporal:
            args, entrada, env = _preparar(ruta, prompt, esquema, Path(temporal))
            with subprocess.Popen(args, cwd=temporal, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
                try:
                    out, err = proc.communicate(entrada, timeout=plazo)
                except subprocess.TimeoutExpired as exc:
                    if os.name == "nt" and proc.poll() is None:
                        try:
                            subprocess.run(["taskkill.exe", "/PID", str(proc.pid), "/T", "/F"],
                                           capture_output=True, timeout=8, creationflags=subprocess.CREATE_NO_WINDOW)
                        except (OSError, subprocess.TimeoutExpired):
                            pass
                    if proc.poll() is None:
                        proc.kill()
                    raise Fallo("tiempo", f"El cliente superó el plazo de {plazo} s.") from exc
                if proc.returncode or not out.strip():
                    raise diagnostico((err + out).decode("utf-8", "replace"))
            datos, coste, modelo = _leer(ruta.cli, out.decode("utf-8-sig"))
            if isinstance(datos, str):
                datos = json.loads(datos)
            if not isinstance(datos, dict):
                raise ValueError("objeto requerido")
            return datos, modelo or ruta.modelo, coste if isinstance(coste, (int, float)) else None
    except (ValueError, IndexError, KeyError, AttributeError, TypeError) as exc:
        raise Fallo("formato", "El CLI no devolvió el objeto JSON final requerido.") from exc
    except OSError as exc:
        raise Fallo("inicio", "No se pudo iniciar el perfil del cliente adicional.") from exc
