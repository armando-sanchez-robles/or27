"""Pruebas offline de la Fase 2: seguridad GCP, esquema Postgres, bus OR27Event, cola durable y degradación de parámetros."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from . import cola, estado as db, eventos, proveedores, seguridad_gcp
from .server import app


class PruebasFase2(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.enterContext(patch.object(db, "DB", self.base / "orquestador.sqlite"))
        self.enterContext(patch.object(db, "TASKS", self.base / "tareas"))
        self.enterContext(patch.dict(os.environ, {"OR27_WORKDIR": str(self.base), "OR27_DB_BACKEND": "sqlite"}))
        db.iniciar()
        cola.asegurar_tabla_sqlite()
        eventos.asegurar_tabla_sqlite()

    def test_seguridad_gcp_dpapi_y_validacion_config(self):
        sa = {
            "type": "service_account",
            "project_id": "or27-lab-2026",
            "private_key_id": "kid123",
            "private_key": "-----BEGIN PRIVATE KEY-----\nSECRETO_PRUEBA\n-----END PRIVATE KEY-----\n",
            "client_email": "or27-control-broker@or27-lab-2026.iam.gserviceaccount.com",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
        if os.name == "nt":
            destino = self.base / "sec" / "gcp.dpapi"
            seguridad_gcp.guardar_secreto_gcp(sa, destino)
            self.assertNotIn(b"SECRETO_PRUEBA", destino.read_bytes())
            self.assertEqual(seguridad_gcp.cargar_secreto_gcp(destino)["client_email"], sa["client_email"])

        with self.assertRaises(seguridad_gcp.ErrorSeguridadGCP):
            seguridad_gcp.validar_info_sa({**sa, "project_id": "otro-proyecto"})

        cfg_ok = {
            "project_id": "or27-lab-2026",
            "project_number": "14036266998",
            "region": "us-central1",
            "bucket": "or27-artefactos-14036266998",
            "sql_instance": "or27-pg-central",
            "sql_connection_name": "or27-lab-2026:us-central1:or27-pg-central",
            "database": "or27",
            "control_sa": "or27-control-broker@or27-lab-2026.iam.gserviceaccount.com",
            "runner_sa": "or27-runner-exec@or27-lab-2026.iam.gserviceaccount.com",
            "iam_db_user": "or27-control-broker@or27-lab-2026.iam",
        }
        cfg = seguridad_gcp.guardar_config_gcp(cfg_ok, self.base / "gcp.json")
        self.assertEqual(cfg.bucket, "or27-artefactos-14036266998")
        with self.assertRaises(seguridad_gcp.ErrorSeguridadGCP):
            seguridad_gcp.validar_config_gcp({**cfg_ok, "region": "europe-west1"})

    def test_esquema_postgres_fts_hibrido_vector768_y_append_only(self):
        sql = (Path(__file__).resolve().parent / "almacen" / "schema_postgres.sql").read_text(encoding="utf-8")
        self.assertIn("to_tsvector('simple'", sql)
        self.assertIn("to_tsvector('spanish'", sql)
        self.assertIn("vector(768)", sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS orquestador.event_log", sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS orquestador.jobs", sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS orquestador.biblioteca_departamental", sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS orquestador.empresas_gemelas", sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS orquestador.corridas_empresa", sql)
        self.assertIn("orquestador.biblioteca_departamental, orquestador.empresas_gemelas, orquestador.corridas_empresa", sql)
        self.assertIn("GRANT SELECT, INSERT ON orquestador.event_log", sql)
        self.assertNotIn("DELETE ON orquestador.event_log", sql)

    def test_asegurar_tablas_postgres_respeta_privilegio_minimo_sin_ddl(self):
        from contextlib import contextmanager
        from . import empresas_academia, empresas_gemelas, finops, gobierno_claves
        from .almacen import postgres

        sentencias: list[str] = []

        class _FakeConn:
            def execute(self, sql_stmt, params=None):
                sentencias.append(str(sql_stmt).strip())

                class _FakeRes:
                    def fetchone(self_inner):
                        return {"ok": True}

                return _FakeRes()

        @contextmanager
        def _fake_conexion_pg():
            yield _FakeConn()

        with (
            patch.object(postgres, "conexion_pg", _fake_conexion_pg),
            patch.object(finops, "es_postgres", return_value=True),
            patch.object(gobierno_claves, "es_postgres", return_value=True),
            patch.object(empresas_academia, "es_postgres", return_value=True),
            patch.object(empresas_gemelas, "es_postgres", return_value=True),
        ):
            finops._TABLA_LISTA.discard("postgres")
            gobierno_claves._TABLAS_GOB_LISTAS.discard("postgres")
            empresas_academia._TABLAS_ACADEMIA_LISTAS.discard("postgres")
            empresas_gemelas._TABLAS_EMPRESAS_LISTAS.discard("postgres")
            finops.asegurar_tabla_finops()
            gobierno_claves.asegurar_tablas_gobierno()
            empresas_gemelas.asegurar_tablas_empresas()

        self.assertEqual(len(sentencias), 4)
        for s in sentencias:
            self.assertIn("to_regclass", s)
            self.assertNotIn("CREATE TABLE", s)
            self.assertNotIn("CREATE INDEX", s)

    def test_bus_eventos_batching_orden_causal_y_replay(self):
        bus = eventos.BusEventos(batch_seconds=5.0, batch_bytes=4096)
        tid = db.crear("Probar bus de eventos")
        e1 = bus.emitir(tid, "STEP_STARTED", {"paso": 1}, turno=1)
        self.assertIsNone(bus.emitir_consola(tid, "línea 1\n", actor="runner"))
        self.assertIsNone(bus.emitir_consola(tid, "línea 2\n", actor="runner"))
        e3 = bus.emitir(tid, "STEP_FINISHED", {"paso": 1}, turno=1, parent_event_id=e1["seq"])

        hist = bus.historial(tid)
        self.assertEqual([x["event_type"] for x in hist], ["STEP_STARTED", "CONSOLE_CHUNK", "STEP_FINISHED"])
        self.assertEqual(hist[1]["payload"]["text"], "línea 1\nlínea 2\n")
        self.assertEqual(hist[2]["parent_event_id"], e1["seq"])
        self.assertLess(hist[0]["seq"], hist[1]["seq"])
        self.assertLess(hist[1]["seq"], e3["seq"])

        async def consumir_replay():
            recibidos = []
            gen = bus.suscribir_con_replay(tid, desde_seq=e1["seq"])
            recibidos.append(await anext(gen))
            recibidos.append(await anext(gen))
            bus.emitir(tid, "RUN_FINISHED", {"ok": True}, turno=1)
            recibidos.append(await anext(gen))
            await gen.aclose()
            return recibidos

        eventos_rx = asyncio.run(consumir_replay())
        self.assertEqual([x["event_type"] for x in eventos_rx], ["CONSOLE_CHUNK", "STEP_FINISHED", "RUN_FINISHED"])

    def test_cola_durable_idempotencia_recuperacion_lease_backoff_y_cancelacion(self):
        tid = db.crear("Probar cola durable")
        j1 = cola.encolar_trabajo(tid, turno=1, idempotency_key="idem-1", max_attempts=2)
        j2 = cola.encolar_trabajo(tid, turno=1, idempotency_key="idem-1", max_attempts=2)
        self.assertEqual(j1["id"], j2["id"])

        reclamado = cola.reclamar_siguiente("w1", lease_seconds=0.05)
        self.assertIsNotNone(reclamado)
        self.assertEqual(reclamado["attempt"], 1)
        time.sleep(0.08)

        # El lease expiró: otro trabajador debe recuperarlo automáticamente en intento 2
        recuperado = cola.reclamar_siguiente("w2", lease_seconds=30.0)
        self.assertIsNotNone(recuperado)
        self.assertEqual(recuperado["id"], j1["id"])
        self.assertEqual(recuperado["attempt"], 2)

        # Al fallar en intento 2 (max_attempts=2) pasa a dead_letter
        estado_fin = cola.fallar_trabajo(j1["id"], "w2", "Fallo definitivo")
        self.assertEqual(estado_fin, "dead_letter")
        self.assertIsNone(cola.reclamar_siguiente("w2"))

        # Cancelación real sobre trabajo en curso
        tid2 = db.crear("Probar cancelación")
        jc = cola.encolar_trabajo(tid2, turno=1)
        cola.reclamar_siguiente("w3", lease_seconds=30.0)
        self.assertEqual(cola.solicitar_cancelacion(tid2), 1)
        hb = cola.latido(jc["id"], "w3")
        self.assertTrue(hb["activo"])
        self.assertTrue(hb["cancel_requested"])
        self.assertTrue(cola.cancelacion_solicitada(tid2))

    def test_degradacion_parametros_obsoletos_y_manifiesto_en_endpoint(self):
        ruta = proveedores.RUTAS["vibe:zai-glm-5-3-flash"]
        llamadas = []

        def fake_run(args, **kwargs):
            llamadas.append(list(args))
            if "--thinking" in args:
                return subprocess.CompletedProcess(args, 1, b"", b"HTTP 400: unsupported parameter: --thinking")
            respuesta = [{"role": "assistant", "content": [{"type": "text", "text": json.dumps({"ok": "si"})}]}]
            return subprocess.CompletedProcess(args, 0, json.dumps(respuesta).encode("utf-8"), b"")

        esquema = {"type": "object", "properties": {"ok": {"type": "string"}}, "required": ["ok"], "additionalProperties": False}
        with patch.object(proveedores.subprocess, "run", side_effect=fake_run):
            datos, _, _ = proveedores.invocar(ruta, "Hola", esquema)
        self.assertEqual(datos, {"ok": "si"})
        self.assertEqual(len(llamadas), 2)
        self.assertNotIn("--thinking", llamadas[1])
        self.assertIn("thinking", proveedores.metadatos_ultima_llamada()["degraded_params"])

    def test_api_cancelar_y_eventos_con_despachador_durable(self):
        for r in proveedores.RUTAS.values():
            self.enterContext(patch.dict(proveedores.RUTAS, {r.clave: proveedores.Ruta(**{**vars(r), "binario": ("sim",)})}))
        bloqueo = asyncio.Event() if False else None
        import threading

        pausa = threading.Event()
        adentro = threading.Event()

        def fake_invocar(r, prompt, schema):
            adentro.set()
            pausa.wait(timeout=2.0)
            return {"limite": "Se requiere confirmación externa de archivo", "pasos": [], "criterios": []}, r.canonico, None

        with TestClient(app) as client, patch.object(proveedores, "invocar", side_effect=fake_invocar):
            res = client.post("/api/tareas", json={"mensaje": "Prueba durable y eventos"})
            self.assertEqual(res.status_code, 200)
            tid = res.json()["id"]
            adentro.wait(timeout=2.0)
            res_cancel = client.post(f"/api/tareas/{tid}/cancelar")
            self.assertEqual(res_cancel.status_code, 200)
            self.assertEqual(res_cancel.json()["status"], "interrumpida")
            pausa.set()
            evs = client.get(f"/api/tareas/{tid}/eventos").json()
            tipos = [e["event_type"] for e in evs]
            self.assertIn("RUN_STARTED", tipos)
            self.assertIn("MODEL_CALL_STARTED", tipos)
            self.assertIn("RUN_CANCELLED", tipos)


if __name__ == "__main__":
    unittest.main(verbosity=2)
