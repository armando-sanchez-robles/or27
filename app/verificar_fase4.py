"""Verificación integral de Fase 4: anti-CSRF (X-OR27-Token + Sec-Fetch-Site), SSE Last-Event-ID, componedor universal multipart, gates, Drive 30 TB y coherencia DOM/UI."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import openpyxl

from . import audio, estado as db, eventos, gcp_storage, memoria, motor, proveedores, server


def _xlsx_muestra() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["A1"] = "Region"
    ws["B1"] = "Ventas"
    ws["A2"] = "Norte"
    ws["B2"] = 950
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _parsear_sse(texto: str) -> list[dict]:
    bloques = []
    for chunk in texto.split("\n\n"):
        lineas = [ln for ln in chunk.splitlines() if ln and not ln.startswith(":")]
        if not lineas:
            continue
        item = {}
        for ln in lineas:
            if ln.startswith("id: "):
                item["id"] = int(ln[4:].strip())
            elif ln.startswith("event: "):
                item["event"] = ln[7:].strip()
            elif ln.startswith("data: "):
                item["data"] = json.loads(ln[6:])
        if "data" in item:
            bloques.append(item)
    return bloques


class VerificarFase4(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.base = base
        self.enterContext(patch.object(db, "DB", base / "fase4.sqlite"))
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
        # Evitar ejecución asíncrona de modelos reales al crear tareas desde endpoints HTTP
        self.encoladas: list[str] = []
        self.enterContext(
            patch.object(server, "encolar", side_effect=lambda tid: (self.encoladas.append(tid), {"id": tid})[1])
        )
        self.client = self.enterContext(TestClient(server.app))

    def test_01_seguridad_csrf_y_sec_fetch_site(self):
        # 1. Limpiar cookies previas y obtener token de sesión
        self.client.cookies.clear()
        r_ses = self.client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"})
        self.assertEqual(r_ses.status_code, 200)
        tok = r_ses.json()["csrf_token"]
        self.assertGreaterEqual(len(tok), 32)
        self.assertIn("telemetria", r_ses.json())

        # 2. Petición cross-site bloqueada incluso con token válido
        r_cross = self.client.post(
            "/api/tareas",
            json={"mensaje": "Prueba cross-site"},
            headers={"Sec-Fetch-Site": "cross-site", "X-OR27-Token": tok},
        )
        self.assertEqual(r_cross.status_code, 403)

        # 3. Petición de navegador same-origin SIN X-OR27-Token es rechazada (403)
        r_sin_tok = self.client.post(
            "/api/tareas",
            json={"mensaje": "Prueba sin token CSRF"},
            headers={"Sec-Fetch-Site": "same-origin"},
        )
        self.assertEqual(r_sin_tok.status_code, 403)

        # 4. Petición de navegador same-origin CON X-OR27-Token válido es aceptada (200)
        r_ok = self.client.post(
            "/api/tareas",
            json={"mensaje": "Prueba autenticada con token CSRF"},
            headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": tok},
        )
        self.assertEqual(r_ok.status_code, 200, r_ok.text)
        tid = r_ok.json()["id"]

        # 5. Stream SSE bloquea cross-site, rechaza ?token= en URL (E9) y exige cabecera o cookie HttpOnly
        self.client.cookies.clear()
        r_sse_qs_tok = self.client.get(
            f"/api/tareas/{tid}/stream?token={tok}&once=1",
            headers={"Sec-Fetch-Site": "same-origin"},
        )
        self.assertEqual(r_sse_qs_tok.status_code, 403)

        r_sse_ok = self.client.get(
            f"/api/tareas/{tid}/stream?once=1",
            headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": tok},
        )
        self.assertEqual(r_sse_ok.status_code, 200)
        self.assertIn("text/event-stream", r_sse_ok.headers["content-type"])

    def test_02_stream_sse_tipado_y_reconexion_last_event_id(self):
        tid = db.crear("Tarea con eventos SSE")
        ev1 = eventos.BUS.emitir(tid, "DIAGNOSTIC_SIGNAL", {"gate": "G0", "estado": "OK", "runtimes_permitidos": ["python"]})
        ev2 = eventos.BUS.emitir(tid, "SANDBOX_STATE", {"lane": "cloud_run_job", "state": "ejecutando"})
        eventos.BUS.emitir_consola(tid, "Ejecutando suite en Cloud Run...\n", actor="cloud-run")
        ev4 = eventos.BUS.emitir(tid, "RUN_FINISHED", {"job_id": "job-1"})

        # Marcar tarea como completada para cierre automático del stream vivo
        t = db.obtener(tid)
        db.actualizar(t, status="completada", stage="Entrega aprobada", veredicto="APROBADO")

        r_all = self.client.get(f"/api/tareas/{tid}/stream")
        self.assertEqual(r_all.status_code, 200)
        recibidos = _parsear_sse(r_all.text)
        tipos = [x["event"] for x in recibidos]
        self.assertIn("DIAGNOSTIC_SIGNAL", tipos)
        self.assertIn("SANDBOX_STATE", tipos)
        self.assertIn("CONSOLE_CHUNK", tipos)
        self.assertIn("RUN_FINISHED", tipos)
        seqs = [x["id"] for x in recibidos]
        self.assertEqual(seqs, sorted(seqs))

        # Reconexión con Last-Event-ID solo entrega eventos posteriores a ev2["seq"]
        r_resume = self.client.get(
            f"/api/tareas/{tid}/stream",
            headers={"Last-Event-ID": str(ev2["seq"])},
        )
        self.assertEqual(r_resume.status_code, 200)
        posteriores = _parsear_sse(r_resume.text)
        self.assertTrue(posteriores)
        self.assertTrue(all(x["id"] > ev2["seq"] for x in posteriores))
        self.assertNotIn(ev1["seq"], [x["id"] for x in posteriores])
        self.assertIn(ev4["seq"], [x["id"] for x in posteriores])

    def test_03_componedor_universal_multipart_mixto_y_audio(self):
        tok = self.client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"}).json()["csrf_token"]
        xlsx = _xlsx_muestra()
        archivos_mp = [
            ("archivos", ("app.py", b"def total():\n    return 950\n", "text/x-python")),
            ("archivos", ("ventas.xlsx", xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
            ("archivos", (".env", b"SECRET=123", "text/plain")),
        ]
        res = self.client.post(
            "/api/tareas/universal",
            data={
                "mensaje": "Cruza ventas.xlsx con app.py y genera el reporte.",
                "modo": "auto",
                "carril": "cloud_run_job",
                "rutas_relativas": json.dumps(["src/app.py", "datos/ventas.xlsx", ".env"]),
            },
            files=archivos_mp,
            headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": tok},
        )
        self.assertEqual(res.status_code, 200, res.text)
        tid = res.json()["id"]
        t = db.obtener(tid)
        self.assertEqual(t["flujo"]["carril_preferido"], "cloud_run_job")
        self.assertIn("src/app.py", t["flujo"]["archivos_proyecto"])
        self.assertIn("datos/ventas.xlsx", t["flujo"]["adjuntos_input"])
        self.assertNotIn(".env", t["flujo"]["archivos_proyecto"])
        self.assertEqual(
            t["flujo"]["adjuntos_input"]["datos/ventas.xlsx"]["sha256"],
            hashlib.sha256(xlsx).hexdigest(),
        )

        # Rechazar ejecutable prohibido (.exe)
        r_exe = self.client.post(
            "/api/tareas/universal",
            data={"mensaje": "Procesa este binario", "rutas_relativas": json.dumps(["virus.exe"])},
            files=[("archivos", ("virus.exe", b"MZ1234", "application/octet-stream"))],
            headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": tok},
        )
        self.assertEqual(r_exe.status_code, 400)

        # Un único adjunto de audio en modo auto se enruta a tubería de audio
        r_aud = self.client.post(
            "/api/tareas/universal",
            data={"mensaje": "Transcribe los acuerdos de la llamada", "modo": "auto"},
            files=[("archivos", ("llamada.wav", b"RIFF0000WAVEfmt ", "audio/wav"))],
            headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": tok},
        )
        self.assertEqual(r_aud.status_code, 200, r_aud.text)
        t_aud = db.obtener(r_aud.json()["id"])
        self.assertEqual(t_aud["flujo"]["modo"], "audio")
        self.assertEqual(t_aud["flujo"]["entrada"], "audio.wav")

        # Edición / generación de imagen con foto de referencia adjunta enruta automáticamente a modo='imagen'
        from PIL import Image as _PILImage

        buf_jpg = io.BytesIO()
        _PILImage.new("RGB", (96, 96), (120, 80, 60)).save(buf_jpg, format="JPEG")
        jpg_bytes = buf_jpg.getvalue()
        r_img_edit = self.client.post(
            "/api/tareas/universal",
            data={
                "mensaje": "creame una imagen usando la imagen de ejemplo en donde la persona salga montada en un caballo blanco por la orilla del mar",
                "modo": "auto",
                "rutas_relativas": json.dumps(["FOTO ARMANDO.jpg"]),
            },
            files=[("archivos", ("FOTO ARMANDO.jpg", jpg_bytes, "image/jpeg"))],
            headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": tok},
        )
        self.assertEqual(r_img_edit.status_code, 200, r_img_edit.text)
        tid_img = r_img_edit.json()["id"]
        t_img = db.obtener(tid_img)
        self.assertEqual(t_img["flujo"]["modo"], "imagen")
        self.assertIn("FOTO ARMANDO.jpg", t_img["flujo"]["adjuntos_input"])

        # Y si una tarea antigua bloqueada tenía modo='texto' con FOTO ARMANDO.jpg, /reiniciar corrige a modo='imagen'
        t_img["flujo"]["modo"] = "texto"
        db.actualizar(t_img, status="bloqueada", stage="Falta una capacidad", error="Legado")
        r_retry = self.client.post(
            f"/api/tareas/{tid_img}/reiniciar",
            headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": tok},
        )
        self.assertEqual(r_retry.status_code, 200, r_retry.text)
        self.assertEqual(db.obtener(r_retry.json()["id"])["flujo"]["modo"], "imagen")

        self.assertEqual(proveedores._version_compatible("agy", "1.6.1", "1.6.1\n"), "1.6.1")
        self.assertEqual(proveedores._version_compatible("agy", "1.6.1", "1.6.9\n"), "1.6.9")

    def test_04_gates_humanos_descarga_binaria_sha256_y_boveda_drive(self):
        tok = self.client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"}).json()["csrf_token"]
        tid = db.crear("Generar libro Excel auditado")
        xlsx = _xlsx_muestra()
        sha = hashlib.sha256(xlsx).hexdigest()
        ruta_res = db.TASKS / tid / "resultado" / "reportes/consolidado.xlsx"
        db.guardar(ruta_res, xlsx)
        t = db.obtener(tid)
        t["flujo"]["entregas"]["reportes/consolidado.xlsx"] = {
            "modelo": "gcp:cloud-run",
            "evento": 1,
            "turno": 1,
            "version": 1,
            "sha256": sha,
        }
        t["flujo"].setdefault("gates_pendientes", {})["egress-api"] = {"gate_id": "egress-api", "titulo": "Salida a API"}
        db.actualizar(t, status="completada", stage="Entrega aprobada", veredicto="APROBADO")

        # Un gate que nadie emitió no se puede resolver (I16-3.3)
        r_inexistente = self.client.post(
            f"/api/tareas/{tid}/gates/nunca-emitido",
            json={"decision": "aprobar"},
            headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": tok},
        )
        self.assertEqual(r_inexistente.status_code, 409)

        # Resolución de gate de aprobación humana
        r_gate = self.client.post(
            f"/api/tareas/{tid}/gates/egress-api",
            json={"decision": "aprobar", "comentario": "Autorizado para esta tarea"},
            headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": tok},
        )
        self.assertEqual(r_gate.status_code, 200)
        self.assertEqual(db.obtener(tid)["flujo"]["gates_resueltos"]["egress-api"]["decision"], "aprobar")

        # Descarga verificada del entregable binario .xlsx
        r_dl = self.client.get(f"/api/tareas/{tid}/archivo/reportes/consolidado.xlsx")
        self.assertEqual(r_dl.status_code, 200)
        self.assertEqual(r_dl.content, xlsx)

        # Exportación a bóveda Cloud / Drive 30 TB
        with (
            patch.object(
                gcp_storage,
                "subir_artefacto",
                return_value={"gs_uri": f"gs://or27-artefactos/boveda/{tid}/consolidado.xlsx", "sha256": sha},
            ),
            patch.object(gcp_storage, "url_firmada_v4", return_value="https://storage.googleapis.com/signed"),
        ):
            r_drv = self.client.post(
                f"/api/tareas/{tid}/archivar-drive",
                json={"ruta": "reportes/consolidado.xlsx"},
                headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": tok},
            )
        self.assertEqual(r_drv.status_code, 200, r_drv.text)
        self.assertEqual(r_drv.json()["sha256"], sha)

        # Alterar el archivo en disco bloquea la descarga con 409 Conflict
        ruta_res.write_bytes(b"corrupto")
        self.assertEqual(self.client.get(f"/api/tareas/{tid}/archivo/reportes/consolidado.xlsx").status_code, 409)

    def test_05_coherencia_dom_ui_y_retiro_texto_docker_legado(self):
        html = self.client.get("/").text
        js = self.client.get("/static/ui.js").text
        css = self.client.get("/static/style.css").text
        self.assertIn("universalComposer", html)
        self.assertIn("universalComposer", css)
        self.assertIn("EventSource", js)
        self.assertIn("X-OR27-Token", js)

        # Prohibir textos legados de Docker local / Codex fijo en la UI
        for obsoleto in ("ejecuta en Docker", "Inicia Docker Desktop", "Codex genera una imagen"):
            self.assertNotIn(obsoleto, html)
            self.assertNotIn(obsoleto, js)

        # Todos los IDs referenciados con $("id") en ui.js deben existir en index.html
        ids_html = set(re.findall(r'\bid="([^"]+)"', html))
        ids_js = set(re.findall(r'\$\("([A-Za-z0-9_-]+)"\)', js))
        faltantes = ids_js - ids_html
        self.assertEqual(faltantes, set(), f"IDs usados en ui.js ausentes en index.html: {faltantes}")

    def test_06_guia_maestra_interactiva_128_tareas_y_diagramas_svg(self):
        html = self.client.get("/").text
        js = self.client.get("/static/ui.js").text
        css = self.client.get("/static/style.css").text
        r_guia = self.client.get("/static/guia_datos.js")
        self.assertEqual(r_guia.status_code, 200)
        guia = r_guia.text

        # Coherencia de montaje en frontend
        self.assertIn('/static/guia_datos.js', html)
        self.assertIn('id="guideLink"', html)
        self.assertIn('href="#guia"', html)
        self.assertIn('id="guide"', html)
        self.assertIn("loadGuideTaskIntoComposer", js)
        self.assertIn(".guideTaskCard", css)

        # 5 diagramas SVG interactivos, 16 categorías y 128 tipos de tareas ejecutables
        self.assertEqual(len(re.findall(r"<svg viewBox=", guia)), 5)
        self.assertEqual(len(re.findall(r'\bid:\s*"cat-\d{2}-', guia)), 16)
        codigos = re.findall(r'\bcodigo:\s*"(T-\d{2}\.\d)"', guia)
        self.assertEqual(len(codigos), 128)
        self.assertEqual(len(set(codigos)), 128)

        # Cero textos legados y cero prefijos de secretos reales en el catálogo
        for prohibido in (
            "ejecuta en Docker",
            "Inicia Docker Desktop",
            "Codex genera una imagen",
            "KGAT_",
            "nvapi-",
            "tvly-",
            "gsk_",
        ):
            self.assertNotIn(prohibido, guia)


if __name__ == "__main__":
    unittest.main(verbosity=2)
