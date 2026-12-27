"""Gateway aislado dentro de Cloud Run Services para previsualizar en vivo aplicaciones Full-Stack y APIs REST de OR27 (UID 65534, sin IAM)."""
import ast
import ctypes
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import mimetypes
import os
from pathlib import Path, PurePosixPath
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile

UID_NOBODY = 65534
GID_NOBODY = 65534
PR_SET_NO_NEW_PRIVS = 38
MAX_INPUT_BYTES = 100 * 1024 * 1024
MAX_PROXY_BODY_BYTES = 16 * 1024 * 1024

HTML_CONSOLA_API = """<!doctype html>
<html lang="es-MX">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Consola Interactiva de API · OR27 Sandbox</title>
<style>
  :root { font: 14px/1.5 system-ui, sans-serif; color: #e7f3ef; background: #0c1818; }
  * { box-sizing: border-box; }
  body { margin: 0; padding: 20px; max-width: 1080px; margin-inline: auto; }
  header { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 16px; border-bottom: 1px solid #1e3838; padding-bottom: 12px; }
  h1 { font-size: 1.15rem; margin: 0; color: #96e6c7; }
  .links a { color: #96e6c7; margin-left: 12px; font-size: .86rem; }
  .grid { display: grid; grid-template-columns: 280px 1fr; gap: 16px; }
  @media (max-width: 780px) { .grid { grid-template-columns: 1fr; } }
  .card { background: #132525; border: 1px solid #213f3f; border-radius: 12px; padding: 14px; }
  h2 { font-size: .85rem; text-transform: uppercase; letter-spacing: .06em; color: #8fb3aa; margin: 0 0 10px; }
  .ep { display: flex; align-items: center; gap: 7px; width: 100%; text-align: left; padding: 7px 9px; border-radius: 8px; border: 1px solid #224242; background: #0e1d1d; color: #dff2ec; cursor: pointer; margin-bottom: 6px; font: inherit; }
  .ep:hover { border-color: #3e8e75; }
  .m { font-weight: 700; font-size: .73rem; padding: 2px 6px; border-radius: 5px; background: #1a4d3e; color: #96e6c7; min-width: 52px; text-align: center; }
  .bar { display: flex; gap: 8px; margin-bottom: 10px; flex-wrap: wrap; }
  select, input, textarea { background: #0b1616; color: #e9f5f1; border: 1px solid #294a4a; border-radius: 8px; padding: 8px 10px; font: 13px/1.4 ui-monospace, Consolas, monospace; }
  input { flex: 1; min-width: 180px; }
  textarea { width: 100%; min-height: 110px; resize: vertical; margin-top: 6px; }
  button.send { background: #0c7c61; color: #fff; border: 0; border-radius: 8px; padding: 8px 16px; font-weight: 650; cursor: pointer; }
  button.send:hover { background: #09634d; }
  pre { background: #081111; border: 1px solid #1d3636; border-radius: 9px; padding: 12px; overflow: auto; max-height: 52vh; margin: 10px 0 0; font: 12.5px/1.5 ui-monospace, Consolas, monospace; color: #c7f7e4; white-space: pre-wrap; }
  .meta { font-size: .8rem; color: #93b5ac; }
</style>
</head>
<body>
  <header>
    <div>
      <h1>OR27 · Consola Interactiva de API y Sandbox</h1>
      <span class="meta" id="runtimeInfo">Conectado al contenedor aislado en Google Cloud Run</span>
    </div>
    <div class="links">
      <a href="./">Raíz (/)</a>
      <a href="./docs" id="swaggerLink">Swagger UI (/docs)</a>
      <a href="./openapi.json" target="_blank">openapi.json</a>
    </div>
  </header>
  <div class="grid">
    <aside class="card">
      <h2>Endpoints detectados</h2>
      <div id="endpoints"><span class="meta">Buscando esquema OpenAPI…</span></div>
    </aside>
    <main class="card">
      <h2>Probar petición HTTP en vivo</h2>
      <div class="bar">
        <select id="method">
          <option>GET</option><option>POST</option><option>PUT</option><option>PATCH</option><option>DELETE</option>
        </select>
        <input id="path" value="/" placeholder="/ruta?param=1">
        <button class="send" id="runBtn" type="button">Enviar</button>
      </div>
      <label class="meta">Cabeceras JSON opcionales (ej. {"Authorization": "Bearer ..."})</label>
      <textarea id="headers" style="min-height:54px">{}</textarea>
      <label class="meta" style="display:block;margin-top:8px">Cuerpo JSON (para POST / PUT / PATCH)</label>
      <textarea id="body">{}</textarea>
      <div class="meta" id="statusInfo" style="margin-top:10px">Listo para enviar.</div>
      <pre id="response">Selecciona un endpoint o escribe una ruta y presiona Enviar.</pre>
    </main>
  </div>
<script>
const $ = id => document.getElementById(id);
async function discover() {
  try {
    const r = await fetch("./openapi.json");
    if (!r.ok) throw new Error("sin openapi");
    const spec = await r.json();
    const list = [];
    for (const [p, methods] of Object.entries(spec.paths || {})) {
      for (const [m, info] of Object.entries(methods)) {
        if (!["get","post","put","patch","delete"].includes(m.toLowerCase())) continue;
        const btn = document.createElement("button");
        btn.className = "ep";
        btn.type = "button";
        btn.innerHTML = `<span class="m">${m.toUpperCase()}</span><span style="overflow:hidden;text-overflow:ellipsis">${p}</span>`;
        btn.title = info.summary || p;
        btn.onclick = () => {
          $("method").value = m.toUpperCase();
          $("path").value = p;
        };
        list.push(btn);
      }
    }
    $("endpoints").replaceChildren(...(list.length ? list : [document.createTextNode("Esquema sin rutas registradas.")]));
  } catch (_) {
    $("endpoints").innerHTML = '<span class="meta">API sin /openapi.json automático (Flask/Node/stdlib). Escribe cualquier ruta a la derecha para probarla.</span>';
  }
}
$("runBtn").onclick = async () => {
  const method = $("method").value;
  let rel = $("path").value.trim() || "/";
  if (rel.startsWith("/")) rel = "." + rel;
  let hdrs = {};
  try { hdrs = JSON.parse($("headers").value || "{}"); } catch (e) { alert("Cabeceras JSON inválidas"); return; }
  const opts = { method, headers: new Headers(hdrs) };
  if (!["GET", "HEAD"].includes(method)) {
    const rawBody = $("body").value.trim();
    if (rawBody && rawBody !== "{}") {
      if (!opts.headers.has("Content-Type")) opts.headers.set("Content-Type", "application/json");
      opts.body = rawBody;
    } else if (rawBody === "{}" && ["POST", "PUT", "PATCH"].includes(method)) {
      if (!opts.headers.has("Content-Type")) opts.headers.set("Content-Type", "application/json");
      opts.body = "{}";
    }
  }
  $("statusInfo").textContent = "Enviando…";
  const t0 = performance.now();
  try {
    const res = await fetch(rel, opts);
    const ms = Math.round(performance.now() - t0);
    const ct = res.headers.get("content-type") || "";
    const txt = await res.text();
    $("statusInfo").textContent = `HTTP ${res.status} ${res.statusText} · ${ms} ms · ${ct}`;
    try {
      $("response").textContent = JSON.stringify(JSON.parse(txt), null, 2);
    } catch (_) {
      $("response").textContent = txt.slice(0, 50000);
    }
  } catch (err) {
    $("statusInfo").textContent = "Error de conexión: " + err.message;
  }
};
discover();
</script>
</body>
</html>
"""


def _opener_directo():
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _reducir_privilegios():
    if os.name == "nt" or os.geteuid() != 0:
        return None

    def _preexec():
        os.setgroups([])
        os.setgid(GID_NOBODY)
        os.setuid(UID_NOBODY)
        try:
            libc = ctypes.CDLL("libc.so.6")
            libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0)
        except Exception:
            pass

    return _preexec


def _descargar_zip(url: str, sha256_esperado: str, destino: Path) -> None:
    with _opener_directo().open(url, timeout=90) as resp:
        datos = resp.read(MAX_INPUT_BYTES + 1)
    if len(datos) > MAX_INPUT_BYTES:
        raise ValueError("El paquete excede 100 MiB.")
    real = hashlib.sha256(datos).hexdigest()
    if sha256_esperado and real != sha256_esperado:
        raise ValueError(f"SHA-256 inválido: {real} != {sha256_esperado}")
    destino.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(datos)) as zf:
        for info in zf.infolist():
            p = PurePosixPath(info.filename)
            if p.is_absolute() or ".." in p.parts or info.is_dir():
                continue
            target = destino.joinpath(*p.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(zf.read(info))


def _inspeccionar_python_entry(ruta_py: Path) -> tuple[str, str]:
    """Detecta si un módulo Python arranca su propio servidor (respetando PORT) o expone una instancia ASGI/WSGI 'app'."""
    texto = ruta_py.read_text(encoding="utf-8", errors="replace")
    tiene_main = "__main__" in texto or ".serve_forever(" in texto or "uvicorn.run(" in texto or "app.run(" in texto
    respeta_port_env = "PORT" in texto
    tipo_app = "script"
    try:
        arbol = ast.parse(texto)
        nombres_asignados: set[str] = set()
        for nodo in arbol.body:
            if isinstance(nodo, ast.Assign):
                for t in nodo.targets:
                    if isinstance(t, ast.Name):
                        nombres_asignados.add(t.id)
            elif isinstance(nodo, ast.AnnAssign) and isinstance(nodo.target, ast.Name):
                nombres_asignados.add(nodo.target.id)
        usa_fastapi = "FastAPI" in texto or "Starlette" in texto
        usa_flask = "Flask" in texto
        if "app" in nombres_asignados and (not tiene_main or not respeta_port_env):
            if usa_fastapi:
                tipo_app = "asgi"
            elif usa_flask:
                tipo_app = "wsgi_flask"
    except SyntaxError:
        pass
    return tipo_app, ruta_py.stem


def _detectar_comando_app(workspace: Path, puerto_app: int, py_tools: str) -> tuple[list[str], str]:
    for cand_py in ("app.py", "main.py", "server.py", "api.py", "src/app.py", "backend/app.py"):
        ruta = workspace / cand_py
        if ruta.is_file():
            modo, stem = _inspeccionar_python_entry(ruta)
            mod_import = cand_py[:-3].replace("/", ".")
            if modo == "asgi":
                return [py_tools, "-m", "uvicorn", f"{mod_import}:app", "--host", "127.0.0.1", "--port", str(puerto_app)], f"FastAPI/ASGI ({cand_py})"
            if modo == "wsgi_flask":
                return [py_tools, "-m", "flask", "--app", mod_import, "run", "--host", "127.0.0.1", "--port", str(puerto_app)], f"Flask ({cand_py})"
            return [py_tools, "-B", str(ruta)], f"Python Web/API ({cand_py})"

    for cand_ts in ("server.ts", "app.ts", "index.ts", "src/server.ts", "src/index.ts"):
        if (workspace / cand_ts).is_file():
            return ["tsx", str(workspace / cand_ts)], f"TypeScript ({cand_ts})"

    for cand_js in ("server.mjs", "server.js", "app.js", "index.mjs", "index.js"):
        ruta_js = workspace / cand_js
        if ruta_js.is_file():
            # Evitar confundir un script JS de navegador (document/window) con un servidor Node
            txt = ruta_js.read_text(encoding="utf-8", errors="replace")
            if any(k in txt for k in ("http", "createServer", "express", "listen(", "process.env")):
                return ["node", str(ruta_js)], f"Node.js ({cand_js})"

    return [py_tools, "-m", "http.server", str(puerto_app), "--bind", "127.0.0.1", "--directory", str(workspace)], "Frontend Estático / SPA"


def main() -> int:
    input_url = os.environ.pop("OR27_INPUT_URL", "")
    input_sha = os.environ.pop("OR27_INPUT_SHA256", "")
    db_get_url = os.environ.pop("OR27_DB_GET_URL", "")
    db_put_url = os.environ.pop("OR27_DB_PUT_URL", "")
    puerto_externo = int(os.getenv("PORT") or "8080")
    puerto_interno = 9001

    workspace = Path("/workspace")
    data_dir = Path("/tmp/or27_preview_data")
    workspace.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)
    db_path = data_dir / "app.sqlite3"

    if input_url:
        _descargar_zip(input_url, input_sha, workspace)

    if db_get_url:
        try:
            with _opener_directo().open(db_get_url, timeout=30) as r_db:
                if r_db.status == 200:
                    db_path.write_bytes(r_db.read(50 * 1024 * 1024))
        except Exception:
            pass

    if os.name != "nt" and os.geteuid() == 0:
        for base in (workspace, data_dir, Path("/tmp")):
            os.chown(base, UID_NOBODY, GID_NOBODY)
            base.chmod(0o755)
            for sub in base.rglob("*"):
                os.chown(sub, UID_NOBODY, GID_NOBODY)
                sub.chmod(0o755 if sub.is_dir() else 0o644)

    py_tools = "/opt/or27-tools/bin/python" if Path("/opt/or27-tools/bin/python").is_file() else sys.executable
    cmd_app, descripcion_motor = _detectar_comando_app(workspace, puerto_interno, py_tools)

    database_url_externa = (os.environ.pop("DATABASE_URL", "") or "").strip()
    upstash_ns = (os.environ.pop("UPSTASH_REDIS_NAMESPACE", "") or "").strip()
    # Garantizar que jamás pasen tokens maestros de Upstash/QStash si existieran en el entorno externo
    os.environ.pop("UPSTASH_REDIS_REST_TOKEN", None)
    os.environ.pop("QSTASH_TOKEN", None)

    env_app = {
        "PATH": "/opt/or27-tools/bin:/usr/local/bin:/usr/bin:/bin",
        "HOME": "/tmp",
        "TMPDIR": "/tmp",
        "LANG": "C.UTF-8",
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": str(workspace),
        "HOST": "127.0.0.1",
        "PORT": str(puerto_interno),
        "DB_PATH": str(db_path),
        "DATABASE_URL": database_url_externa or f"sqlite:///{db_path.as_posix()}",
        "OR27_DB_PATH": str(db_path),
        "NO_PROXY": "127.0.0.1,localhost",
    }
    if upstash_ns:
        env_app["UPSTASH_REDIS_NAMESPACE"] = upstash_ns

    print(f"[OR27-PREVIEW] Iniciando {descripcion_motor} en 127.0.0.1:{puerto_interno}", flush=True)
    proc_app = subprocess.Popen(
        cmd_app,
        cwd=workspace,
        env=env_app,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
        preexec_fn=_reducir_privilegios(),
    )
    ultimos_logs = bytearray()

    def _drenar_logs():
        if proc_app.stdout is None:
            return
        for linea in iter(proc_app.stdout.readline, b""):
            ultimos_logs.extend(linea)
            if len(ultimos_logs) > 16384:
                del ultimos_logs[:-8192]
            sys.stdout.write(linea.decode("utf-8", "replace"))
            sys.stdout.flush()

    import threading as _threading

    _threading.Thread(target=_drenar_logs, daemon=True).start()

    opener = _opener_directo()
    fin_ready = time.monotonic() + 15.0
    while time.monotonic() < fin_ready:
        if proc_app.poll() is not None:
            break
        try:
            with opener.open(f"http://127.0.0.1:{puerto_interno}/", timeout=0.4):
                break
        except urllib.error.HTTPError:
            break
        except Exception:
            time.sleep(0.1)

    es_estatico = "Frontend Estático" in descripcion_motor

    class ProxyHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            pass

        def _responder_bytes(self, codigo: int, cuerpo: bytes, content_type: str, extra_headers=None):
            self.send_response(codigo)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(cuerpo)))
            self.send_header("Cache-Control", "no-store")
            if isinstance(extra_headers, dict):
                pares_hdr = list(extra_headers.items())
            else:
                pares_hdr = list(extra_headers or ())
            for k, v in pares_hdr:
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(cuerpo)

        def _manejar(self):
            ruta_limpia = self.path.split("?", 1)[0]
            if ruta_limpia == "/_or27_health":
                vivo = proc_app.poll() is None
                cuerpo = json.dumps({"ok": vivo, "motor": descripcion_motor}).encode("utf-8")
                self._responder_bytes(200 if vivo else 502, cuerpo, "application/json")
                return

            if ruta_limpia == "/_or27_console":
                self._responder_bytes(200, HTML_CONSOLA_API.encode("utf-8"), "text/html; charset=utf-8")
                return

            try:
                body_len = int(self.headers.get("Content-Length") or "0")
            except ValueError:
                body_len = -1
            if body_len < 0 or body_len > MAX_PROXY_BODY_BYTES:
                err_413 = json.dumps(
                    {"error": f"Content-Length inválido o superior al límite permitido ({MAX_PROXY_BODY_BYTES} bytes)."}
                ).encode("utf-8")
                self._responder_bytes(413, err_413, "application/json; charset=utf-8")
                return
            body = self.rfile.read(body_len) if body_len > 0 else None

            fwd_headers = {}
            for k, v in self.headers.items():
                kl = k.lower()
                if kl in ("host", "connection", "transfer-encoding", "accept-encoding", "authorization"):
                    continue
                if kl == "x-or27-app-authorization":
                    fwd_headers["Authorization"] = v
                else:
                    fwd_headers[k] = v
            fwd_headers["Host"] = f"127.0.0.1:{puerto_interno}"

            url_destino = f"http://127.0.0.1:{puerto_interno}{self.path}"
            req = urllib.request.Request(url_destino, data=body, method=self.command, headers=fwd_headers)
            try:
                with opener.open(req, timeout=45) as resp:
                    status = resp.status
                    raw_header_pairs = list(resp.headers.items())
                    resp_body = resp.read()
            except urllib.error.HTTPError as exc:
                status = exc.code
                raw_header_pairs = list(exc.headers.items()) if exc.headers else []
                resp_body = exc.read() if exc.fp else b""
            except Exception as exc:
                cola_log = bytes(ultimos_logs[-4096:]).decode("utf-8", "replace").strip()
                err_json = json.dumps(
                    {
                        "error": f"La aplicación en el sandbox no respondió: {exc}",
                        "motor": descripcion_motor,
                        "log_reciente": cola_log,
                    },
                    ensure_ascii=False,
                ).encode("utf-8")
                self._responder_bytes(502, err_json, "application/json; charset=utf-8")
                return

            # Si es una API pura (sin index.html en /) y el navegador abre / pidiendo text/html y recibe 404, mostrar Consola Interactiva de API
            accept = (self.headers.get("Accept") or "").lower()
            if (
                self.command == "GET"
                and ruta_limpia == "/"
                and status == 404
                and "text/html" in accept
                and not es_estatico
            ):
                self._responder_bytes(200, HTML_CONSOLA_API.encode("utf-8"), "text/html; charset=utf-8")
                return

            ct = "application/octet-stream"
            limpios_pares = []
            for k, v in raw_header_pairs:
                kl = k.lower()
                if kl == "content-type":
                    ct = v
                elif kl not in ("content-length", "transfer-encoding", "connection", "content-encoding", "server", "date"):
                    limpios_pares.append((k, v))
            self._responder_bytes(status, resp_body, ct, limpios_pares)

        do_GET = _manejar
        do_POST = _manejar
        do_PUT = _manejar
        do_PATCH = _manejar
        do_DELETE = _manejar
        do_OPTIONS = _manejar
        do_HEAD = _manejar

    servidor = ThreadingHTTPServer(("0.0.0.0", puerto_externo), ProxyHandler)

    def _apagar(*_args):
        if db_put_url and db_path.is_file():
            try:
                raw_db = db_path.read_bytes()
                req_put = urllib.request.Request(db_put_url, data=raw_db, method="PUT", headers={"Content-Type": "application/octet-stream"})
                with opener.open(req_put, timeout=20):
                    pass
            except Exception:
                pass
        if proc_app.poll() is None:
            try:
                os.killpg(proc_app.pid, signal.SIGTERM)
            except Exception:
                proc_app.terminate()
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, _apagar)
    signal.signal(signal.SIGINT, _apagar)

    print(f"[OR27-PREVIEW] Gateway listo en 0.0.0.0:{puerto_externo}", flush=True)
    servidor.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
