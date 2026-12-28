"""Compuerta determinista `G2-Sec` (Capacidad 7.2.1 + SCA Google `OSV.dev`): SAST OWASP Top 10, OpenAPI y CVEs.

**Alcance (I16-2.4): es defensa en profundidad, no una frontera.** Un análisis estático siempre es evadible por código
suficientemente indirecto; la frontera que impide el daño es el sandbox sin red ni credenciales. `subprocess` con lista
de argumentos y sin `shell=True` se permite a propósito: es el uso correcto.

Defensa estática en profundidad fail-fast (0 tokens, antes del revisor LLM; complementaria a la frontera real de contenedor
sin privilegios) sobre Python, JS/TS/HTML, SQL, esquemas `openapi.json`/`swagger.json` y manifiestos de dependencias
(`requirements.txt`, `package.json`, lockfiles, `go.mod`, `Cargo.toml` vía Google `OSV.dev` costo-$0).
"""
import ast
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Callable

from . import osv_sca

SEVERIDADES_BLOQUEANTES = frozenset({"CRITICAL", "HIGH"})
_PATRONES_SECRETO_CODIGO = (
    ("SEC-SECRET-PRIVATE-KEY", "CRITICAL", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("SEC-SECRET-GCP-KEY", "CRITICAL", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("SEC-SECRET-OPENAI-KEY", "CRITICAL", re.compile(r"\bsk-(?:proj-|cp-)?[A-Za-z0-9_-]{24,}\b")),
    ("SEC-SECRET-GITHUB-PAT", "CRITICAL", re.compile(r"\b(?:(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{22,120})\b")),
    ("SEC-SECRET-HF-TOKEN", "CRITICAL", re.compile(r"\bhf_[A-Za-z0-9]{28,80}\b")),
    ("SEC-SECRET-SLACK-TOKEN", "CRITICAL", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{16,120}\b")),
    ("SEC-SECRET-STRIPE-LIVE", "CRITICAL", re.compile(r"\b(?:sk|rk)_live_[A-Za-z0-9]{20,120}\b")),
    ("SEC-SECRET-GITLAB-PAT", "CRITICAL", re.compile(r"\bglpat-[A-Za-z0-9_-]{20,80}\b")),
    ("SEC-SECRET-NPM-TOKEN", "CRITICAL", re.compile(r"\bnpm_[A-Za-z0-9]{24,80}\b")),
    ("SEC-SECRET-GOOGLE-OAUTH", "CRITICAL", re.compile(r"\bya29\.[A-Za-z0-9._-]{24,512}\b")),
    ("SEC-SECRET-AWS-AKIA", "CRITICAL", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("SEC-SECRET-MODAL-TOKEN", "CRITICAL", re.compile(r"\ba[ks]-[A-Za-z0-9]{20,32}\b")),
    ("SEC-SECRET-NEON-KEY", "CRITICAL", re.compile(r"\bnapi_[A-Za-z0-9]{32,120}\b")),
    ("SEC-SECRET-NEON-DSN", "CRITICAL", re.compile(r"\bpostgres(?:ql)?(?:\+[A-Za-z0-9_]+)?://[^\s'\"@]+:[^\s'\"@]+@[A-Za-z0-9.-]*\.neon\.tech[^\s'\"]*")),
    ("SEC-SECRET-UPSTASH-TOKEN", "CRITICAL", re.compile(r"\b(?:UPSTASH_REDIS_REST_TOKEN|QSTASH_TOKEN)\s*=\s*['\"][A-Za-z0-9_=.-]{24,}['\"]")),
    ("SEC-SECRET-DEEPGRAM-KEY", "CRITICAL", re.compile(r"(?i)(?:\bdg_[A-Za-z0-9_-]{24,80}\b|\b(?:DEEPGRAM_API_KEY|OR27_DEEPGRAM_API_KEY)\s*=\s*['\"][0-9a-fA-F]{32,64}['\"]|\bAuthorization['\"]?\s*:\s*['\"]Token\s+[0-9a-fA-F]{32,64}['\"])")),
    ("SEC-SECRET-WOLFRAM-APPID", "CRITICAL", re.compile(r"(?i)(?:\b(?:WOLFRAM_APP_ID|WOLFRAM_ALPHA_APPID|OR27_WOLFRAM_APP_ID)\s*=\s*['\"][A-Z0-9]{6,16}(?:-[A-Z0-9]{6,16})?['\"]|[?&]appid=[A-Z0-9]{6,16}(?:-[A-Z0-9]{6,16})?\b)")),
    ("SEC-SECRET-GROQ-KEY", "CRITICAL", re.compile(r"\bgsk_[A-Za-z0-9]{40,80}\b")),
    ("SEC-SECRET-CEREBRAS-KEY", "CRITICAL", re.compile(r"\bcsk-[A-Za-z0-9]{36,80}\b")),
    ("SEC-SECRET-TAVILY-KEY", "CRITICAL", re.compile(r"\btvly-[A-Za-z0-9_-]{24,120}\b")),
    ("SEC-SECRET-COHERE-KEY", "CRITICAL", re.compile(r"(?i)\b(?:COHERE_API_KEY|CO_API_KEY|OR27_COHERE_API_KEY)\s*[:=]\s*['\"][A-Za-z0-9_-]{32,128}['\"]")),
    ("SEC-SECRET-FRED-KEY", "CRITICAL", re.compile(r"(?i)(?:\b(?:FRED_API_KEY|OR27_FRED_API_KEY)\s*[:=]\s*['\"][0-9a-fA-F]{32}['\"]|[?&]api_key=[0-9a-fA-F]{32}\b)")),
    ("SEC-SECRET-TIINGO-TOKEN", "CRITICAL", re.compile(r"(?i)(?:\b(?:TIINGO_API_KEY|TIINGO_TOKEN|OR27_TIINGO_TOKEN)\s*[:=]\s*['\"][0-9a-fA-F]{40}['\"]|[?&]token=[0-9a-fA-F]{40}\b)")),
    ("SEC-SECRET-NVIDIA-NIM-KEY", "CRITICAL", re.compile(r"\bnvapi-[A-Za-z0-9_-]{32,128}\b")),
    ("SEC-SECRET-E2B-KEY", "CRITICAL", re.compile(r"\be2b_[0-9a-fA-F]{32,64}\b")),
)
_SQL_VERBOS_RE = re.compile(r"\b(?:SELECT|INSERT\s+INTO|UPDATE|DELETE\s+FROM|DROP\s+TABLE)\b", re.I)


def _hallazgo(regla: str, severidad: str, ruta: str, detalle: str, linea: int = 1, cwe: str = "") -> dict:
    return {
        "regla": regla,
        "severidad": severidad,
        "ruta": ruta,
        "linea": max(1, int(linea or 1)),
        "cwe": cwe,
        "detalle": detalle,
    }


def _escanear_python_ast(ruta: str, contenido: str) -> list[dict]:
    hallazgos: list[dict] = []
    try:
        arbol = ast.parse(contenido, filename=ruta)
    except SyntaxError as exc:
        hallazgos.append(
            _hallazgo(
                "SEC-PY-SYNTAX-ERROR-FAIL-CLOSED",
                "HIGH",
                ruta,
                f"SyntaxError impide auditar el AST Python de forma segura (fail-closed): {exc.msg}",
                getattr(exc, "lineno", 1),
                "CWE-20",
            )
        )
        return hallazgos

    # I16-2.4: tabla de alias para que `import os as o; o.system(...)` o `from subprocess import run as r` resuelvan
    # al nombre calificado real antes de aplicar las reglas.
    alias_mod: dict[str, str] = {}
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            for alias in nodo.names:
                alias_mod[alias.asname or alias.name.split(".")[0]] = alias.name if alias.asname else alias.name.split(".")[0]
                if alias.name.split(".")[0] in ("ctypes", "pty"):
                    hallazgos.append(
                        _hallazgo("SEC-PY-NATIVE-OR-PTY-IMPORT", "HIGH", ruta, f"Importación de `{alias.name}`: acceso nativo o pseudo-terminal fuera del alcance de un entregable.", getattr(nodo, "lineno", 1), "CWE-829")
                    )
        elif isinstance(nodo, ast.ImportFrom) and nodo.module and not nodo.level:
            for alias in nodo.names:
                alias_mod[alias.asname or alias.name] = f"{nodo.module}.{alias.name}"
            if nodo.module.split(".")[0] in ("ctypes", "pty"):
                hallazgos.append(
                    _hallazgo("SEC-PY-NATIVE-OR-PTY-IMPORT", "HIGH", ruta, f"Importación desde `{nodo.module}`.", getattr(nodo, "lineno", 1), "CWE-829")
                )

    def _calificado(fn) -> str:
        cadena = []
        actual = fn
        while isinstance(actual, ast.Attribute):
            cadena.append(actual.attr)
            actual = actual.value
        if not isinstance(actual, ast.Name):
            return cadena[0] if cadena else ""
        raiz = alias_mod.get(actual.id, actual.id)
        return ".".join([raiz, *reversed(cadena)])

    alias_os_exec: set[str] = set()
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.ImportFrom) and nodo.module in ("os", "posix", "nt"):
            for alias in nodo.names:
                if alias.name in ("system", "popen", "execl", "execle", "execlp", "execv", "execve", "execvp", "spawnl", "spawnv"):
                    alias_os_exec.add(alias.asname or alias.name)
                    hallazgos.append(
                        _hallazgo(
                            "SEC-PY-OS-EXEC-IMPORT",
                            "HIGH",
                            ruta,
                            f"Importación directa de primitiva de ejecución `{nodo.module}.{alias.name}`.",
                            getattr(nodo, "lineno", 1),
                            "CWE-78",
                        )
                    )

    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Call):
            fn = nodo.func
            nombre_fn = _calificado(fn) if isinstance(fn, (ast.Name, ast.Attribute)) else ""
            if nombre_fn.startswith(("posix.", "nt.")):
                nombre_fn = "os." + nombre_fn.split(".", 1)[1]

            # 0a) Acceso por nombre a un módulo de ejecución: getattr(os, "system")(...) (CWE-95)
            if nombre_fn in ("getattr", "builtins.getattr") and nodo.args and isinstance(nodo.args[0], ast.Name) and alias_mod.get(
                nodo.args[0].id, nodo.args[0].id
            ).split(".")[0] in ("os", "subprocess", "builtins", "importlib", "ctypes", "posix", "nt"):
                hallazgos.append(
                    _hallazgo("SEC-PY-GETATTR-EXEC-MODULE", "HIGH", ruta, "getattr sobre un módulo de ejecución oculta la primitiva invocada.", getattr(nodo, "lineno", 1), "CWE-95")
                )
                continue

            # 0) Ejecución/importación dinámica arbitraria (eval / exec / __import__) (CWE-95)
            if nombre_fn in ("eval", "exec", "builtins.eval", "builtins.exec"):
                hallazgos.append(
                    _hallazgo("SEC-PY-DYNAMIC-EVAL-EXEC", "HIGH", ruta, f"Uso de `{nombre_fn}(...)` permite ejecución arbitraria de código.", getattr(nodo, "lineno", 1), "CWE-95")
                )
            elif nombre_fn in ("__import__", "builtins.__import__", "importlib.import_module") and nodo.args:
                arg_mod = nodo.args[0]
                if not isinstance(arg_mod, ast.Constant) or str(arg_mod.value) in ("os", "subprocess", "posix", "nt", "ctypes", "pty"):
                    hallazgos.append(
                        _hallazgo("SEC-PY-DYNAMIC-IMPORT", "HIGH", ruta, f"Importación dinámica riesgosa vía `{nombre_fn}`.", getattr(nodo, "lineno", 1), "CWE-95")
                    )

            # 1) Deserialización insegura (CWE-502)
            elif nombre_fn in ("pickle.loads", "pickle.load", "marshal.loads", "marshal.load"):
                hallazgos.append(
                    _hallazgo("SEC-PY-UNSAFE-DESERIALIZATION", "HIGH", ruta, f"Uso inseguro de {nombre_fn} (RCE por deserialización).", getattr(nodo, "lineno", 1), "CWE-502")
                )
            elif nombre_fn == "yaml.load":
                tiene_safe_loader = any(
                    kw.arg == "Loader" and "SafeLoader" in ast.dump(kw.value) for kw in nodo.keywords
                )
                if not tiene_safe_loader:
                    hallazgos.append(
                        _hallazgo("SEC-PY-YAML-UNSAFE-LOAD", "HIGH", ruta, "yaml.load sin SafeLoader permite ejecución arbitraria.", getattr(nodo, "lineno", 1), "CWE-502")
                    )

            # 2) Ejecución de comandos con shell=True u os.system / alias importados (CWE-78)
            elif nombre_fn in (
                "os.system", "os.popen", "os.execl", "os.execle", "os.execlp", "os.execv", "os.execve", "os.execvp",
                "os.spawnl", "os.spawnv", "os.startfile",
            ) or nombre_fn in alias_os_exec:
                hallazgos.append(
                    _hallazgo("SEC-PY-OS-SYSTEM", "HIGH", ruta, "os.system expone a inyección de comandos; usa subprocess con lista de argumentos.", getattr(nodo, "lineno", 1), "CWE-78")
                )
            elif nombre_fn.startswith("subprocess.") and any(
                kw.arg == "shell"
                and not (isinstance(kw.value, ast.Constant) and kw.value.value in (False, None))
                for kw in nodo.keywords
            ):
                hallazgos.append(
                    _hallazgo("SEC-PY-SUBPROCESS-SHELL-TRUE", "HIGH", ruta, "subprocess con shell=True o dinámico detectado.", getattr(nodo, "lineno", 1), "CWE-78")
                )

            # 2b) SSRF hacia servicios de metadata cloud o URL directa sin validar desde request/input (CWE-918)
            elif nombre_fn in (
                "urllib.request.urlopen",
                "urlopen",
                "requests.get",
                "requests.post",
                "httpx.get",
                "httpx.post",
            ) and nodo.args:
                volcado_url = ast.unparse(nodo.args[0]) if hasattr(ast, "unparse") else ast.dump(nodo.args[0])
                if any(m_host in volcado_url for m_host in ("169.254.169.254", "metadata.google.internal", "100.100.100.200")):
                    hallazgos.append(
                        _hallazgo("SEC-PY-SSRF-CLOUD-METADATA", "CRITICAL", ruta, "Acceso SSRF hacia endpoint de metadata cloud.", getattr(nodo, "lineno", 1), "CWE-918")
                    )

            # 3) SQL Injection por f-string o concatenación directa en .execute(...) (CWE-89)
            elif nombre_fn.endswith(".execute") and nodo.args:
                arg0 = nodo.args[0]
                if isinstance(arg0, ast.JoinedStr):
                    literales = "".join(v.value for v in arg0.values if isinstance(v, ast.Constant) and isinstance(v.value, str))
                    if _SQL_VERBOS_RE.search(literales):
                        hallazgos.append(
                            _hallazgo("SEC-PY-SQL-INJECTION-FSTRING", "CRITICAL", ruta, "Consulta SQL interpolada con f-string en .execute(); usa parámetros (?, %s).", getattr(nodo, "lineno", 1), "CWE-89")
                        )
                elif isinstance(arg0, ast.BinOp) and isinstance(arg0.op, (ast.Add, ast.Mod)):
                    volcado = ast.dump(arg0)
                    if _SQL_VERBOS_RE.search(volcado):
                        hallazgos.append(
                            _hallazgo("SEC-PY-SQL-INJECTION-CONCAT", "CRITICAL", ruta, "Consulta SQL concatenada dinámicamente en .execute().", getattr(nodo, "lineno", 1), "CWE-89")
                        )

            # 4) JWT sin verificación de firma o algoritmo 'none' (CWE-347)
            elif nombre_fn == "decode" or nombre_fn.endswith(".decode"):
                for kw in nodo.keywords:
                    if kw.arg == "options" and "verify_signature" in ast.dump(kw.value) and "False" in ast.dump(kw.value):
                        hallazgos.append(
                            _hallazgo("SEC-PY-JWT-NO-VERIFY", "CRITICAL", ruta, "Decodificación JWT con verify_signature=False.", getattr(nodo, "lineno", 1), "CWE-347")
                        )
                    if kw.arg == "algorithms" and re.search(r"['\"]none['\"]", ast.dump(kw.value), re.I):
                        hallazgos.append(
                            _hallazgo("SEC-PY-JWT-ALG-NONE", "CRITICAL", ruta, "JWT acepta algoritmo 'none' sin firma criptográfica.", getattr(nodo, "lineno", 1), "CWE-347")
                        )
    return hallazgos


def _escanear_js_html(ruta: str, contenido: str) -> list[dict]:
    hallazgos: list[dict] = []
    for num, linea in enumerate(contenido.splitlines(), 1):
        if re.search(r"\.innerHTML\s*=\s*(?:`[^`]*\$\{|[^;'\"\n]+\+)", linea):
            hallazgos.append(
                _hallazgo("SEC-WEB-XSS-INNERHTML", "HIGH", ruta, "Asignación dinámica sin sanitizar a innerHTML (riesgo DOM XSS).", num, "CWE-79")
            )
        if re.search(r"\beval\s*\(", linea):
            hallazgos.append(
                _hallazgo("SEC-JS-EVAL", "HIGH", ruta, "Uso de eval() en JavaScript/TypeScript.", num, "CWE-95")
            )
        if re.search(r"\b(?:new\s+)?Function\s*\(", linea):
            hallazgos.append(
                _hallazgo("SEC-JS-NEW-FUNCTION", "HIGH", ruta, "Uso de Function(...) / new Function(...) equivalente a eval dinámico.", num, "CWE-95")
            )
        if re.search(r"\b(?:window|globalThis|self|global)\s*\[\s*(?:[^\]'\"\s]+|['\"][^'\"]*['\"]\s*\+)", linea):
            hallazgos.append(
                _hallazgo("SEC-JS-DYNAMIC-GLOBAL-LOOKUP", "HIGH", ruta, "Indexación dinámica sobre objeto global (evasión potencial de eval).", num, "CWE-95")
            )
        if any(m_host in linea for m_host in ("169.254.169.254", "metadata.google.internal")):
            hallazgos.append(
                _hallazgo("SEC-WEB-SSRF-CLOUD-METADATA", "CRITICAL", ruta, "Referencia a endpoint de metadata cloud en JS/HTML.", num, "CWE-918")
            )
        if re.search(r"""(?:require\s*\(\s*['"](?:node:)?child_process['"]\s*\)|from\s+['"](?:node:)?child_process['"])""", linea):
            hallazgos.append(
                _hallazgo("SEC-JS-CHILD-PROCESS", "HIGH", ruta, "Uso de child_process: ejecución de comandos del sistema desde JavaScript.", num, "CWE-78")
            )
    return hallazgos


_SHELL_REMOTO_RE = re.compile(r"(?:curl|wget)\b[^|\n]*\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b")


def _escanear_shell_y_dockerfile(ruta: str, contenido: str) -> list[dict]:
    """Reglas mínimas para `.sh`, `.ps1` y `Dockerfile` (I16-2.4): descarga-y-ejecuta y metadata cloud."""
    hallazgos: list[dict] = []
    for num, linea in enumerate(contenido.splitlines(), 1):
        if _SHELL_REMOTO_RE.search(linea) or re.search(r"(?i)\b(?:iwr|irm|invoke-webrequest|invoke-restmethod)\b[^|\n]*\|\s*iex\b", linea):
            hallazgos.append(
                _hallazgo("SEC-SHELL-PIPE-TO-INTERPRETER", "HIGH", ruta, "Descarga remota canalizada a un intérprete (curl|sh, iwr|iex).", num, "CWE-494")
            )
        if any(m_host in linea for m_host in ("169.254.169.254", "metadata.google.internal", "100.100.100.200")):
            hallazgos.append(
                _hallazgo("SEC-SHELL-SSRF-CLOUD-METADATA", "CRITICAL", ruta, "Referencia a endpoint de metadata cloud.", num, "CWE-918")
            )
    return hallazgos


def _escanear_openapi(ruta: str, contenido: str) -> list[dict]:
    """Auditoría determinista estilo 42Crunch sobre contratos OpenAPI 3.x / Swagger 2.0."""
    hallazgos: list[dict] = []
    try:
        spec = json.loads(contenido)
    except ValueError:
        return hallazgos
    if not isinstance(spec, dict) or not ("openapi" in spec or "swagger" in spec):
        return hallazgos

    for srv in spec.get("servers") or ():
        if isinstance(srv, dict):
            url = str(srv.get("url") or "")
            if url.startswith("http://") and not any(loc in url for loc in ("127.0.0.1", "localhost")):
                hallazgos.append(
                    _hallazgo("SEC-OPENAPI-CLEARTEXT-HTTP", "HIGH", ruta, f"Servidor OpenAPI declarado sin TLS: {url}", 1, "CWE-319")
                )

    seg_global = spec.get("security")
    paths = spec.get("paths") if isinstance(spec.get("paths"), dict) else {}
    for path_key, metodos in paths.items():
        if not isinstance(metodos, dict):
            continue
        for verbo, op in metodos.items():
            if verbo.casefold() not in ("post", "put", "delete", "patch") or not isinstance(op, dict):
                continue
            seg_op = op.get("security", seg_global)
            es_ruta_sensible = any(seg_kw in path_key.casefold() for seg_kw in ("admin", "delete", "users", "keys", "payments"))
            if seg_op == [] and es_ruta_sensible:
                hallazgos.append(
                    _hallazgo("SEC-OPENAPI-UNPROTECTED-MUTATION", "HIGH", ruta, f"Operación mutadora sensible {verbo.upper()} {path_key} deshabilita autenticación (security: []).", 1, "CWE-306")
                )
            resps = op.get("responses") if isinstance(op.get("responses"), dict) else {}
            if not any(code in resps for code in ("400", "401", "403", "422")):
                hallazgos.append(
                    _hallazgo("SEC-OPENAPI-MISSING-ERROR-RESPONSES", "MEDIUM", ruta, f"{verbo.upper()} {path_key} no declara respuestas de error/validación (400/401/403/422).", 1, "CWE-20")
                )
    return hallazgos


def escanear_seguridad_entregables(
    archivos: list[dict],
    *,
    usar_semgrep_cli: bool | None = None,
    usar_osv_sca: bool | None = None,
    osv_transport: Callable[[str, str, dict | None], dict] | None = None,
) -> dict:
    """Ejecuta la compuerta G2-Sec (SAST + OpenAPI + SCA Google OSV.dev) sobre `[{'ruta': str, 'contenido': str|bytes}]`."""
    hallazgos: list[dict] = []
    for item in archivos or ():
        ruta = str(item.get("ruta") or "")
        raw = item.get("contenido", "")
        if isinstance(raw, (bytes, bytearray)):
            try:
                texto = bytes(raw).decode("utf-8")
            except UnicodeDecodeError:
                continue
        else:
            texto = str(raw or "")

        # 1) Detección universal de secretos hardcodeados en cualquier archivo entregado
        for num, ln in enumerate(texto.splitlines(), 1):
            for cod, sev, rx in _PATRONES_SECRETO_CODIGO:
                if rx.search(ln):
                    hallazgos.append(_hallazgo(cod, sev, ruta, "Credencial o llave privada hardcodeada en entregable.", num, "CWE-798"))

        ext = Path(ruta).suffix.casefold()
        nombre_low = Path(ruta).name.casefold()
        if ext == ".py":
            hallazgos.extend(_escanear_python_ast(ruta, texto))
        elif ext in (".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".html", ".htm"):
            hallazgos.extend(_escanear_js_html(ruta, texto))
        elif ext in (".sh", ".bash", ".ps1") or nombre_low == "dockerfile" or nombre_low.startswith("dockerfile."):
            hallazgos.extend(_escanear_shell_y_dockerfile(ruta, texto))
        elif nombre_low in ("openapi.json", "swagger.json") or (ext == ".json" and '"openapi"' in texto[:400]):
            hallazgos.extend(_escanear_openapi(ruta, texto))

    # 2) Integración opcional con binario local `semgrep` si está instalado y habilitado
    activar_semgrep = usar_semgrep_cli if usar_semgrep_cli is not None else ((os.getenv("OR27_USAR_SEMGREP_CLI") or "") == "1")
    semgrep_bin = shutil.which("semgrep") if activar_semgrep else None
    motor = "or27-sast-ast+42crunch-openapi"
    if semgrep_bin and archivos:
        with tempfile.TemporaryDirectory(prefix="or27-g2sec-", ignore_cleanup_errors=True) as tmp:
            base = Path(tmp)
            for item in archivos:
                r = str(item.get("ruta") or "")
                c = item.get("contenido", "")
                if r and isinstance(c, str):
                    dest = (base / r).resolve()
                    if dest.is_relative_to(base.resolve()):
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        dest.write_text(c, encoding="utf-8")
            try:
                proc = subprocess.run(
                    [semgrep_bin, "scan", "--json", "--quiet", "--metrics=off", str(base)],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    timeout=35,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if proc.stdout:
                    rep = json.loads(proc.stdout.decode("utf-8", "replace"))
                    motor = "or27-sast+semgrep-local"
                    for r_sg in rep.get("results") or ():
                        sev_sg = str(((r_sg.get("extra") or {}).get("severity")) or "WARNING").upper()
                        sev_norm = "HIGH" if sev_sg in ("ERROR", "HIGH", "CRITICAL") else "MEDIUM"
                        rel_p = str(r_sg.get("path") or "").replace("\\", "/")
                        hallazgos.append(
                            _hallazgo(
                                str(r_sg.get("check_id") or "SEMGREP-FINDING"),
                                sev_norm,
                                rel_p,
                                str(((r_sg.get("extra") or {}).get("message")) or "Hallazgo Semgrep")[:280],
                                int(((r_sg.get("start") or {}).get("line")) or 1),
                            )
                        )
            except (OSError, ValueError, subprocess.TimeoutExpired):
                pass

    # 3) Auditoría SCA determinista costo-$0 contra Google OSV.dev (con degradación limpia offline si no hay red)
    activar_osv = usar_osv_sca if usar_osv_sca is not None else ((os.getenv("OR27_OSV_OFFLINE") or "").strip() != "1")
    resumen_sca = {"estado": "desactivado", "paquetes_analizados": 0, "total_vulnerabilidades": 0}
    if activar_osv and archivos:
        rep_osv = osv_sca.auditar_dependencias_osv(
            archivos,
            http_transport=osv_transport,
            permitir_degradacion_offline=True,
        )
        resumen_sca = {
            "estado": rep_osv["estado"],
            "paquetes_analizados": rep_osv["paquetes_analizados"],
            "total_vulnerabilidades": rep_osv.get("total_vulnerabilidades", 0),
        }
        if rep_osv["estado"] == "auditado_osv":
            motor = f"{motor}+osv-sca"
            hallazgos.extend(rep_osv["hallazgos_g2_sec"])

    bloqueantes = [h for h in hallazgos if h["severidad"] in SEVERIDADES_BLOQUEANTES]
    advertencias = [h for h in hallazgos if h["severidad"] not in SEVERIDADES_BLOQUEANTES]
    return {
        "aprobado": len(bloqueantes) == 0,
        "motor": motor,
        "archivos_analizados": len(archivos or ()),
        "total_hallazgos": len(hallazgos),
        "bloqueantes": bloqueantes,
        "advertencias": advertencias,
        "sca_osv": resumen_sca,
    }
