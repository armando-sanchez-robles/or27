"""Verificación del Sandbox Interactivo Privado (Full-Stack, API REST y Frontend) en Google Cloud Run Services."""
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from . import estado as db, eventos, gcp_preview, memoria, server


def _cargar_modulo_preview_server():
    ruta = Path(__file__).resolve().parent.parent / "runner" / "polyglot" / "preview_server.py"
    spec = importlib.util.spec_from_file_location("or27_preview_server_test", ruta)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class VerificarPreviewSandbox(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.base = base
        self.enterContext(patch.object(db, "DB", base / "preview_test.sqlite"))
        self.enterContext(patch.object(db, "TASKS", base / "tareas"))
        self.enterContext(
            patch.dict(
                os.environ,
                {"OR27_DB_BACKEND": "sqlite", "OR27_EMBEDDINGS": "0", "OR27_MOTOR_PRUEBAS": "local"},
                clear=False,
            )
        )
        db.iniciar()
        memoria.iniciar()
        eventos.asegurar_tabla_sqlite()
        self.client = self.enterContext(TestClient(server.app))

    def test_01_clasificacion_y_autodeteccion_runtime(self):
        self.assertEqual(gcp_preview.clasificar_tipo_preview(["app.py", "static/index.html"]), "fullstack")
        self.assertEqual(gcp_preview.clasificar_tipo_preview(["app.py", "test_api.py"]), "api")
        self.assertEqual(gcp_preview.clasificar_tipo_preview(["src/server.ts"]), "api")
        self.assertEqual(gcp_preview.clasificar_tipo_preview(["index.html", "styles.css"]), "frontend")
        self.assertEqual(gcp_preview.clasificar_tipo_preview(["finanzas.py", "reporte.xlsx"]), "")
        self.assertFalse(gcp_preview.es_proyecto_previsualizable(["finanzas.py"]))
        self.assertTrue(gcp_preview.es_proyecto_previsualizable(["main.py"]))

        srv = _cargar_modulo_preview_server()
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            # 1. FastAPI con anotación de tipo y uvicorn.run con puerto fijo 8000 -> fuerza uvicorn en puerto interno 9001
            (ws / "app.py").write_text(
                "from fastapi import FastAPI\napp: FastAPI = FastAPI()\n"
                "if __name__ == '__main__':\n    import uvicorn\n    uvicorn.run(app, port=8000)\n",
                encoding="utf-8",
            )
            cmd, desc = srv._detectar_comando_app(ws, 9001, "/opt/or27-tools/bin/python")
            self.assertIn("uvicorn", cmd)
            self.assertIn("9001", cmd)
            self.assertIn("FastAPI", desc)

            # 2. Flask sin __main__ -> lanza flask --app app run
            (ws / "app.py").write_text("from flask import Flask\napp = Flask(__name__)\n", encoding="utf-8")
            cmd_f, desc_f = srv._detectar_comando_app(ws, 9001, "/opt/or27-tools/bin/python")
            self.assertIn("flask", cmd_f)
            self.assertIn("Flask", desc_f)

            # 3. Script stdlib que sí lee PORT del entorno -> ejecuta python -B app.py
            (ws / "app.py").write_text(
                "import os\nfrom http.server import HTTPServer\n"
                "if __name__ == '__main__':\n    p = int(os.getenv('PORT', '8080'))\n",
                encoding="utf-8",
            )
            cmd_s, _ = srv._detectar_comando_app(ws, 9001, "/opt/or27-tools/bin/python")
            self.assertEqual(cmd_s[:2], ["/opt/or27-tools/bin/python", "-B"])

            # 4. SPA estática con app.js de navegador (document.getElementById) no debe confundirse con servidor Node
            (ws / "app.py").unlink()
            (ws / "index.html").write_text("<!doctype html><h1>SPA</h1><script src='app.js'></script>", encoding="utf-8")
            (ws / "app.js").write_text("document.body.dataset.ok = '1';", encoding="utf-8")
            cmd_spa, desc_spa = srv._detectar_comando_app(ws, 9001, "/opt/or27-tools/bin/python")
            self.assertIn("http.server", cmd_spa)
            self.assertIn("Frontend Estático", desc_spa)

    def test_02_reescritura_html_y_aislamiento_headers_cookies(self):
        tid = "20261221-demo-prev"
        html_original = (
            b"<!doctype html><html><head><link rel='stylesheet' href='/static/app.css'></head>"
            b"<body><form action=\"/api/login\"></form>"
            b"<script src='https://cdn.jsdelivr.net/npm/swagger-ui.js'></script>"
            b"<script>SwaggerUIBundle({ url: '/openapi.json' });</script></body></html>"
        )
        reescrito = gcp_preview.reescribir_html_preview(html_original, tid).decode("utf-8")
        self.assertIn(f'<base href="/preview/{tid}/">', reescrito)
        self.assertIn("data-or27-preview-shim", reescrito)
        self.assertIn(f"href='/preview/{tid}/static/app.css'", reescrito)
        self.assertIn(f'action="/preview/{tid}/api/login"', reescrito)
        self.assertIn(f"url: '/preview/{tid}/openapi.json'", reescrito)
        self.assertIn("https://cdn.jsdelivr.net/npm/swagger-ui.js", reescrito)

        # Filtrado estricto de cookie anti-CSRF de OR27 y acotamiento de Set-Cookie de la app
        self.assertEqual(gcp_preview._filtrar_cookie_entrante("or27_csrf=SECRETO; sid_app=abc123"), "sid_app=abc123")
        self.assertEqual(gcp_preview._filtrar_cookie_entrante("or27_csrf=SECRETO"), "")
        self.assertIsNone(gcp_preview._acotar_set_cookie_preview("or27_csrf=FALSO; Path=/", tid))
        acotada = gcp_preview._acotar_set_cookie_preview("sid_app=abc123; Path=/; HttpOnly; SameSite=Lax", tid)
        self.assertIn(f"Path=/preview/{tid}/", acotada)
        self.assertIn("SameSite=Strict", acotada)

        # Proxy HTTP real contra un servidor local efímero verificando preservación de JWT de app + OIDC de Cloud Run
        capturas: dict = {}

        class FakeCloudRun(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_POST(self):
                ln = int(self.headers.get("Content-Length") or "0")
                capturas["oidc_auth"] = self.headers.get("Authorization")
                capturas["app_auth"] = self.headers.get("X-OR27-App-Authorization")
                capturas["cookie"] = self.headers.get("Cookie")
                capturas["body"] = self.rfile.read(ln).decode("utf-8")
                self.send_response(302)
                self.send_header("Content-Type", "application/json")
                self.send_header("Location", "/panel")
                self.send_header("Set-Cookie", "user_sess=ok1; Path=/")
                out = b'{"creado":true}'
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), FakeCloudRun)
        puerto = httpd.server_address[1]
        hilo = threading.Thread(target=httpd.serve_forever, daemon=True)
        hilo.start()
        try:
            with patch.object(gcp_preview, "obtener_id_token_oidc", return_value="OIDC-ID-TOKEN-GCP"):
                st, hdrs, body = gcp_preview.proxificar_peticion_preview(
                    f"http://127.0.0.1:{puerto}",
                    "POST",
                    "api/items",
                    "activo=1",
                    {
                        "Authorization": "Bearer APP-USER-JWT-999",
                        "Cookie": "or27_csrf=NO_FILTRAR; tema=oscuro",
                        "Content-Type": "application/json",
                    },
                    b'{"nombre":"teclado"}',
                    tid,
                )
            self.assertEqual(st, 302)
            self.assertEqual(capturas["oidc_auth"], "Bearer OIDC-ID-TOKEN-GCP")
            self.assertEqual(capturas["app_auth"], "Bearer APP-USER-JWT-999")
            self.assertEqual(capturas["cookie"], "tema=oscuro")
            self.assertEqual(hdrs.get("Location"), f"/preview/{tid}/panel")
            self.assertIn(f"Path=/preview/{tid}/", hdrs.get("Set-Cookie", ""))
            self.assertEqual(json.loads(body.decode("utf-8")), {"creado": True})
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_03_endpoints_ciclo_vida_y_seguridad_csrf_preview(self):
        self.client.cookies.clear()
        r_ses = self.client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"})
        tok = r_ses.json()["csrf_token"]

        tid = db.crear("Construye app Full-Stack con FastAPI y SQLite")
        codigo_py = b"from fastapi import FastAPI\napp = FastAPI()\n"
        codigo_html = b"<!doctype html><html><body><h1>Demo</h1></body></html>"
        db.guardar(db.TASKS / tid / "resultado" / "app.py", codigo_py)
        db.guardar(db.TASKS / tid / "resultado" / "index.html", codigo_html)
        t = db.obtener(tid)
        t["flujo"]["entregas"] = {
            "app.py": {"modelo": "m", "evento": 1, "turno": 1, "version": 1, "sha256": hashlib.sha256(codigo_py).hexdigest()},
            "index.html": {"modelo": "m", "evento": 1, "turno": 1, "version": 1, "sha256": hashlib.sha256(codigo_html).hexdigest()},
        }
        db.actualizar(t, status="completada", stage="Entrega aprobada", veredicto="APROBADO")

        det = self.client.get(f"/api/tareas/{tid}").json()
        self.assertTrue(det["previsualizable"])
        self.assertEqual(det["tipo_preview"], "fullstack")

        # Antes de desplegar, /preview/{tid}/ devuelve 409
        self.assertEqual(self.client.get(f"/preview/{tid}/").status_code, 409)

        meta_falsa = {
            "estado": "activo",
            "service_name": gcp_preview.nombre_servicio_preview(tid),
            "service_uri": "https://or27-prev-demo.a.run.app",
            "tipo": "fullstack",
            "motor_detectado": "FastAPI/ASGI (app.py)",
            "privado_iam": True,
            "local_url": f"/preview/{tid}/",
            "console_url": f"/preview/{tid}/_or27_console",
            "docs_url": f"/preview/{tid}/docs",
            "turno": 1,
        }
        with patch.object(gcp_preview, "desplegar_preview", return_value=meta_falsa) as mock_dep:
            r_dep = self.client.post(
                f"/api/tareas/{tid}/preview",
                headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": tok},
            )
            self.assertEqual(r_dep.status_code, 200, r_dep.text)
            archivos_enviados = mock_dep.call_args.args[1]
            self.assertEqual([a["ruta"] for a in archivos_enviados], ["app.py", "index.html"])

        # Bloquear cross-site contra /preview/{tid}/api/items
        r_cross = self.client.post(
            f"/preview/{tid}/api/items",
            json={"x": 1},
            headers={"Sec-Fetch-Site": "cross-site"},
        )
        self.assertEqual(r_cross.status_code, 403)

        # Bloquear invocación desde una página /preview/ o desde origen opaco null hacia /api/ interna de OR27
        r_escape = self.client.get(
            "/api/sesion",
            headers={"Sec-Fetch-Site": "same-origin", "Referer": f"http://testserver/preview/{tid}/"},
        )
        self.assertEqual(r_escape.status_code, 403)
        r_null_origin = self.client.get("/api/sesion", headers={"Origin": "null"})
        self.assertEqual(r_null_origin.status_code, 403)

        # U-1.7: El puerto de control (:8765) jamás renderiza HTML no confiable inline; redirige 307 al origen aislado (:8766)
        r_redir = self.client.get(f"/preview/{tid}/", follow_redirects=False)
        self.assertEqual(r_redir.status_code, 307)
        self.assertIn(":8766/preview/", r_redir.headers.get("location", ""))
        self.assertIn("sandbox allow-scripts allow-forms", r_redir.headers.get("content-security-policy", ""))
        # Mutaciones directas a /preview/ en :8765 son bloqueadas (403)
        r_post_ctrl = self.client.post(
            f"/preview/{tid}/api/items",
            json={"nombre": "monitor"},
            headers={"Sec-Fetch-Site": "same-origin", "Origin": "http://testserver", "X-OR27-Token": tok},
        )
        self.assertEqual(r_post_ctrl.status_code, 403)

        # En el origen aislado de preview (preview_app :8766), la app funciona con CSP sandbox opaco (sin allow-same-origin) y 0 endpoints /api/
        with TestClient(server.preview_app) as prev_client:
            self.assertEqual(prev_client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"}).status_code, 404)
            with patch.object(
                gcp_preview,
                "proxificar_peticion_preview",
                return_value=(
                    201,
                    {"Content-Type": "application/json", "Content-Security-Policy": gcp_preview.CSP_SANDBOX_PREVIEW},
                    b'{"id":7,"ok":true}',
                ),
            ):
                r_app_post = prev_client.post(
                    f"/preview/{tid}/api/items",
                    json={"nombre": "monitor"},
                    headers={"Origin": "null", "Sec-Fetch-Site": "cross-site"},
                )
                self.assertEqual(r_app_post.status_code, 201, r_app_post.text)
                csp = r_app_post.headers.get("content-security-policy", "")
                self.assertIn("sandbox allow-scripts allow-forms", csp)
                self.assertNotIn("allow-same-origin", csp)
                self.assertEqual(r_app_post.json()["id"], 7)
            # Origen externo arbitrario contra :8766 es bloqueado con 403
            r_ext_evil = prev_client.post(
                f"/preview/{tid}/api/items",
                json={"nombre": "ataque"},
                headers={"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"},
            )
            self.assertEqual(r_ext_evil.status_code, 403)

        # Destruir sandbox
        with patch.object(gcp_preview, "destruir_preview", return_value={"estado": "detenido", "eliminado_cloud_run": True}):
            r_del = self.client.delete(
                f"/api/tareas/{tid}/preview",
                headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": tok},
            )
            self.assertEqual(r_del.status_code, 200, r_del.text)
        self.assertEqual(self.client.get(f"/preview/{tid}/").status_code, 409)


if __name__ == "__main__":
    unittest.main(verbosity=2)
