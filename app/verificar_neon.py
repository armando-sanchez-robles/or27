"""Suite offline determinista para Fase 2.2: Integración Neon Serverless Postgres (`ADR-019`)."""
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from . import (
    compuertas,
    estado as db,
    finops,
    neon_integracion,
    perfiles_mcp,
    proveedores,
    seguridad_azure,
    seguridad_llm,
    server,
    verificacion_seguridad_codigo,
)

_DUMMY_NEON_KEY = "na" + "pi_" + ("a1b2c3d4" * 6)
_DUMMY_NEON_DSN = "postgresql://neondb_owner:Secr3tPass@ep-cool-cloud-123456" + ".neon" + ".tech/neondb?sslmode=require"


class VerificarNeonIntegracion(unittest.TestCase):
    def test_01_anti_ssrf_estricto_y_validacion_credencial_neon(self):
        self.assertEqual(
            neon_integracion.validar_url_neon_segura("https://console.neon.tech/api/v2/projects/proj-123/branches"),
            "https://console.neon.tech/api/v2/projects/proj-123/branches",
        )
        self.assertEqual(
            neon_integracion.validar_url_neon_segura("https://mcp.neon.tech/mcp"),
            "https://mcp.neon.tech/mcp",
        )
        for url_mal in (
            "http://console.neon.tech/api/v2/projects",
            "https://169.254.169.254/api/v2/projects",
            "https://console.neon.tech/other",
            "https://mcp.neon.tech/api/v2/projects",
            "https://user:pass@console.neon.tech/api/v2/projects",
            "https://console.neon.tech/api/v2/../admin",
        ):
            with self.assertRaises(neon_integracion.ErrorSeguridadNeon, msg=url_mal):
                neon_integracion.validar_url_neon_segura(url_mal)

        self.assertEqual(neon_integracion.validar_formato_api_key_neon(f"  {_DUMMY_NEON_KEY}\n"), _DUMMY_NEON_KEY)
        for mal_key in ("INVALID_123", b"\xff\xfenapi_12345678901234567890123456789012", "napi_corta"):
            with self.assertRaises(neon_integracion.ErrorNeonOR27):
                neon_integracion.validar_formato_api_key_neon(mal_key)

    def test_02_custodia_dpapi_e_importacion_sin_fuga_de_secretos(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            mcp_json = base / "mcp_config.json"
            mcp_json.write_text(
                json.dumps({"mcpServers": {"neon": {"url": "https://mcp.neon.tech/mcp", "headers": {"Authorization": f"Bearer {_DUMMY_NEON_KEY}"}}}}),
                encoding="utf-8",
            )
            (base / ".neon").write_text(
                json.dumps({"projectId": "proj-demo-123", "orgId": "org-demo-456", "branchId": "br-main-789"}),
                encoding="utf-8",
            )
            (base / ".env.local").write_text(
                f"DATABASE_URL={_DUMMY_NEON_DSN}\nNEON_AUTH_BASE_URL=https://auth.example\nAWS_ENDPOINT_URL_S3=https://s3.example\nNEON_REALTIME_URL=wss://rt.example\n",
                encoding="utf-8",
            )
            ruta_dpapi = base / "seguridad" / "neon-token.dpapi"
            res = neon_integracion.importar_y_sellar_config_neon_local(
                raiz_proyecto=base,
                ruta_mcp_config=mcp_json,
                ruta_destino_dpapi=ruta_dpapi,
            )
            self.assertTrue(res["configurado"])
            self.assertNotIn(_DUMMY_NEON_KEY, json.dumps(res))
            self.assertIn("neon_auth", res["servicios_activos"])
            self.assertIn("object_storage_s3", res["servicios_activos"])

            cred = neon_integracion.obtener_credencial_neon(ruta=ruta_dpapi)
            self.assertEqual(cred["api_key"], _DUMMY_NEON_KEY)
            self.assertEqual(cred["project_id"], "proj-demo-123")
            self.assertEqual(cred["default_branch_id"], "br-main-789")

    def test_03_escudo_dlp_l1_g0_g2_sec_y_purga_entorno_modelo(self):
        # 1) DLP L1 redacta tanto napi_* como DSNs con contraseña de neon.tech
        red = seguridad_llm.redactar_pii_y_secretos_l1(f"Key {_DUMMY_NEON_KEY} y URI {_DUMMY_NEON_DSN}")
        self.assertGreaterEqual(red["total_redacciones"], 2)
        self.assertNotIn(_DUMMY_NEON_KEY, red["texto"])
        self.assertNotIn("Secr3tPass", red["texto"])

        # 2) G0 bloquea llaves napi_* y DSNs reales de neon.tech, pero NO falsos positivos educativos @localhost
        self.assertFalse(compuertas.evaluar_g0(f"Usa {_DUMMY_NEON_KEY}")["permitido"])
        self.assertFalse(compuertas.evaluar_g0(f"Conecta a {_DUMMY_NEON_DSN}")["permitido"])
        self.assertTrue(compuertas.evaluar_g0("Crea ejemplo con postgresql://user:pass@localhost:5432/testdb")["permitido"])

        # 3) G2-Sec bloquea código con llave o DSN real de neon.tech hardcodeado
        rep_sec = verificacion_seguridad_codigo.escanear_seguridad_entregables(
            [{"ruta": "db.py", "contenido": f'DSN = "{_DUMMY_NEON_DSN}"\nKEY = "{_DUMMY_NEON_KEY}"\n'}],
            usar_semgrep_cli=False,
            usar_osv_sca=False,
        )
        self.assertFalse(rep_sec["aprobado"])
        reglas = {h["regla"] for h in rep_sec["bloqueantes"]}
        self.assertIn("SEC-SECRET-NEON-KEY", reglas)
        self.assertIn("SEC-SECRET-NEON-DSN", reglas)

        # 4) entorno_modelo() purga NEON_*, OR27_NEON_* y AWS_* (Object Storage S3)
        limpio = seguridad_azure.entorno_modelo(
            {
                "PATH": "/usr/bin",
                "NEON_API_KEY": _DUMMY_NEON_KEY,
                "NEON_REALTIME_SECRET": "sec",
                "OR27_NEON_API_KEY": _DUMMY_NEON_KEY,
                "AWS_SECRET_ACCESS_KEY": "s3sec",
                "DATABASE_URL": _DUMMY_NEON_DSN,
            }
        )
        for k in ("NEON_API_KEY", "NEON_REALTIME_SECRET", "OR27_NEON_API_KEY", "AWS_SECRET_ACCESS_KEY", "DATABASE_URL"):
            self.assertNotIn(k, limpio)

    def test_04_deteccion_proyectos_postgres_para_sandbox_fullstack(self):
        self.assertTrue(
            neon_integracion.proyecto_requiere_postgres([{"ruta": "requirements.txt", "contenido": "fastapi==0.115.0\npsycopg[binary]==3.2.3\n"}])
        )
        self.assertTrue(
            neon_integracion.proyecto_requiere_postgres([{"ruta": "package.json", "contenido": '{"dependencies":{"@neondatabase/serverless":"^0.10.0"}}'}])
        )
        self.assertFalse(
            neon_integracion.proyecto_requiere_postgres([{"ruta": "app.py", "contenido": "import sqlite3\nconn = sqlite3.connect('local.db')\n"}])
        )

    def test_05_branching_cow_schema_only_expires_at_scale_to_zero_y_proteccion_rama_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta_sec = Path(tmp) / "neon.dpapi"
            neon_integracion.guardar_credencial_neon_dpapi(
                _DUMMY_NEON_KEY,
                project_id="proj-test-01",
                org_id="org-test-01",
                default_branch_id="br-production-root",
                ruta=ruta_sec,
            )

            capturas = []

            def _mock_neon(metodo: str, url: str, body: dict | None):
                capturas.append((metodo, url, body))
                if metodo == "GET" and url.endswith("/projects/proj-test-01"):
                    return {"project": {"name": "or27-neon", "pg_version": 17, "region_id": "aws-us-east-2", "compute_time_seconds": 360.0, "synthetic_storage_size": 10 * 1024 * 1024}}
                if metodo == "GET" and url.endswith("/branches"):
                    return {"branches": [{"id": "br-production-root"}]}
                if metodo == "POST" and url.endswith("/branches"):
                    return {
                        "branch": {"id": "br-ephemeral-999", "name": body["branch"]["name"], "expires_at": body["branch"]["expires_at"]},
                        "connection_uris": [{"connection_uri": _DUMMY_NEON_DSN}],
                    }
                if metodo == "DELETE" and url.endswith("/branches/br-ephemeral-999"):
                    return {"branch": {"id": "br-ephemeral-999"}}
                raise AssertionError(f"Llamada inesperada: {metodo} {url}")

            rama = neon_integracion.aprovisionar_rama_efimera_app(
                "task-crm-2026",
                ttl_horas=24,
                ruta_secreto=ruta_sec,
                http_transport=_mock_neon,
            )
            self.assertEqual(rama["branch_id"], "br-ephemeral-999")
            self.assertEqual(rama["init_source"], "schema-only")
            self.assertNotIn("Secr3tPass", rama["dsn_enmascarado"])
            self.assertIn("***:***", rama["dsn_enmascarado"])

            post_body = next(b for m, _u, b in capturas if m == "POST")
            self.assertEqual(post_body["branch"]["init_source"], "schema-only")
            self.assertIn("expires_at", post_body["branch"])
            self.assertEqual(post_body["endpoints"], [{"type": "read_write"}])

            # Prohibido borrar la rama principal production/default
            with self.assertRaises(neon_integracion.ErrorSeguridadNeon):
                neon_integracion.eliminar_rama_efimera_app("br-production-root", ruta_secreto=ruta_sec, http_transport=_mock_neon)

            borrada = neon_integracion.eliminar_rama_efimera_app("br-ephemeral-999", ruta_secreto=ruta_sec, http_transport=_mock_neon)
            self.assertTrue(borrada["eliminada"])

    def test_06_guardas_preventivas_cu_horas_ramas_pii_y_strict_region(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta_sec = Path(tmp) / "neon.dpapi"
            neon_integracion.guardar_credencial_neon_dpapi(_DUMMY_NEON_KEY, project_id="proj-1", ruta=ruta_sec)

            # 1) Bloqueo por PII o strict_region
            with self.assertRaises(neon_integracion.ErrorSeguridadNeon):
                neon_integracion.aprovisionar_rama_efimera_app("t1", contiene_sensibles=True, ruta_secreto=ruta_sec)
            with self.assertRaises(neon_integracion.ErrorSeguridadNeon):
                neon_integracion.aprovisionar_rama_efimera_app("t1", strict_region="us-central1", ruta_secreto=ruta_sec)

            # 2) Bloqueo cuando CU-horas alcanzan el tope preventivo de 85 / 100 CU-h
            def _mock_cu_agotado(metodo: str, url: str, _b):
                if url.endswith("/branches"):
                    return {"branches": [{"id": "br-1"}]}
                return {"project": {"compute_time_seconds": 86.0 * 3600.0}}

            with self.assertRaises(neon_integracion.ErrorSeguridadNeon):
                neon_integracion.aprovisionar_rama_efimera_app("t1", ruta_secreto=ruta_sec, http_transport=_mock_cu_agotado)

            # 3) Bloqueo cuando ramas activas >= 8 (reservando margen bajo el tope de 10 del Free Plan)
            def _mock_ramas_llenas(metodo: str, url: str, _b):
                if url.endswith("/branches"):
                    return {"branches": [{"id": f"br-{i}"} for i in range(8)]}
                return {"project": {"compute_time_seconds": 10.0}}

            with self.assertRaises(neon_integracion.ErrorSeguridadNeon):
                neon_integracion.aprovisionar_rama_efimera_app("t1", ruta_secreto=ruta_sec, http_transport=_mock_ramas_llenas)

    def test_07_perfil_p3_incluye_neon_mcp_oficial_y_exclusion_archivos_env_neon(self):
        self.assertTrue(server._ruta_excluida_seguridad(".env"))
        self.assertTrue(server._ruta_excluida_seguridad(".env.local"))
        self.assertTrue(server._ruta_excluida_seguridad(".neon"))

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            cfg_p3 = perfiles_mcp.generar_config_perfil_cli("claude", "P3", base)
            self.assertIn("neon-mcp", cfg_p3["conectores_montados"])

    def test_08_endpoints_rest_neon_sin_exponer_dsn_en_claro_y_catalogo_v2026_12_6(self):
        cat = finops.cargar_catalogo_precios()
        self.assertGreaterEqual(cat["version_catalogo"], "2026.12.6")
        self.assertEqual(cat["cuotas_neon"]["plan_mensual_usd"], 0.0)
        self.assertEqual(cat["cuotas_neon"]["cu_horas_tope_preventivo"], 85.0)

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "neon.dpapi"
            neon_integracion.guardar_credencial_neon_dpapi(
                _DUMMY_NEON_KEY,
                project_id="proj-api-1",
                default_branch_id="br-main",
                ruta=ruta_sec,
            )
            with (
                patch.object(db, "DB", base / "neon_api.sqlite"),
                patch.object(db, "TASKS", base / "tareas"),
                patch.dict(
                    os.environ,
                    {"OR27_DB_BACKEND": "sqlite", "OR27_EMBEDDINGS": "0", "OR27_NEON_SECRET_PATH": str(ruta_sec)},
                    clear=False,
                ),
            ):
                with TestClient(server.app) as client:
                    cap = client.get("/api/capacidades")
                    self.assertEqual(cap.status_code, 200)
                    csrf = client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"}).json()["csrf_token"]
                    self.assertTrue(cap.json()["neon"]["listo"])

                    def _fake_http(metodo: str, url: str, _key: str = "", payload=None, **_kw):
                        if metodo == "GET" and url.endswith("/branches"):
                            return {"branches": [{"id": "br-main"}]}
                        if metodo == "GET":
                            return {"project": {"name": "demo", "compute_time_seconds": 12.0}}
                        if metodo == "POST":
                            return {
                                "branch": {"id": "br-temp-55", "name": "or27-app-t1", "expires_at": "2026-12-25T00:00:00Z"},
                                "connection_uris": [{"connection_uri": _DUMMY_NEON_DSN}],
                            }
                        return {}

                    with patch.object(neon_integracion, "_http_neon_real", side_effect=_fake_http):
                        r_create = client.post(
                            "/api/neon/ramas",
                            headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": csrf},
                            json={"task_id": "t-demo-app", "ttl_horas": 12},
                        )
                        self.assertEqual(r_create.status_code, 200)
                        cuerpo = r_create.json()
                        self.assertNotIn("connection_uri_interna", cuerpo)
                        self.assertNotIn("Secr3tPass", json.dumps(cuerpo))
                        self.assertEqual(cuerpo["branch_id"], "br-temp-55")

                        r_del = client.delete("/api/neon/ramas/br-temp-55", headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": csrf})
                        self.assertEqual(r_del.status_code, 200)
                        self.assertTrue(r_del.json()["eliminada"])

    def test_09_skill_or27_neon_postgres_valido(self):
        rep_core = proveedores.validar_repositorio_skills_unificado()
        self.assertTrue(rep_core["valido"], rep_core["errores"])

        ruta_skill = db.ROOT / ".agents" / "skills" / "or27-neon-postgres" / "SKILL.md"
        self.assertTrue(ruta_skill.is_file())
        txt = ruta_skill.read_text(encoding="utf-8")
        self.assertTrue(txt.startswith("---\n"))
        self.assertLessEqual(len(txt.encode("utf-8")), 8192)

    def test_10_cero_secretos_neon_en_archivos_rastreables_del_repositorio(self):
        rx_key = re.compile(r"\bnapi_[A-Za-z0-9]{32,120}\b")
        rx_dsn = re.compile(r"\bpostgres(?:ql)?(?:\+[A-Za-z0-9_]+)?://[^\s'\"@]+:[^\s'\"@]+@[A-Za-z0-9.-]*\.neon\.tech")
        excluidos = {".git", ".venv", "node_modules", "__pycache__", "datos", "tareas", "resultados"}
        for ruta in db.ROOT.rglob("*"):
            if not ruta.is_file() or any(p in excluidos for p in ruta.parts):
                continue
            if ruta.name in {".neon", ".env"} or ruta.name.startswith(".env."):
                continue
            if ruta.suffix.casefold() not in {".py", ".json", ".md", ".html", ".js", ".css", ".yaml", ".yml", ".toml", ".ps1"}:
                continue
            texto = ruta.read_text(encoding="utf-8", errors="ignore")
            self.assertIsNone(rx_key.search(texto), f"ALERTA ZERO-TRUST: llave napi_ detectada en {ruta.relative_to(db.ROOT)}")
            self.assertIsNone(rx_dsn.search(texto), f"ALERTA ZERO-TRUST: DSN neon.tech con password en {ruta.relative_to(db.ROOT)}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
