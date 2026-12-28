"""Suite offline determinista para Fase 2.10 (Cierre de Fase 2): Integración E2B Firecracker + Desktop GUI (`ADR-030`)."""
import json
import os
from pathlib import Path
import re
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from . import (
    compuertas,
    e2b_integracion,
    estado as db,
    finops,
    gcp_ejecucion,
    proveedores,
    seguridad_azure,
    seguridad_llm,
    server,
    verificacion_seguridad_codigo,
)

# Llave sintética construida en tiempo de ejecución (cero llaves reales ni coincidencias estáticas)
_DUMMY_E2B_KEY = "e2" + "b_" + ("a1b2c3d4e5" * 4)


class _FakeE2bSandbox:
    def __init__(self, *, stdout: str = "Hello from E2B\n", exit_code: int = 0):
        self.sandbox_id = "sbx_test_firecracker_01"
        self.killed = False
        self.written: dict[str, str] = {}
        self.commands_ran: list[str] = []
        self._stdout = stdout
        self._exit_code = exit_code
        self.files = SimpleNamespace(write=self._write)
        self.commands = SimpleNamespace(run=self._run)

    def _write(self, path: str, content: str):
        self.written[path] = content

    def _run(self, cmd: str, **_kw):
        self.commands_ran.append(cmd)
        return SimpleNamespace(stdout=self._stdout, stderr="", exit_code=self._exit_code)

    def wait(self, _ms: int):
        return None

    def screenshot(self) -> bytes:
        return b"\x89PNG\r\n\x1a\n" + (b"\x00" * 64)

    def kill(self):
        self.killed = True


class VerificarE2bIntegracion(unittest.TestCase):
    def test_01_validacion_credencial_e2b_y_rechazo_key_id_o_bom(self):
        self.assertEqual(e2b_integracion.validar_credencial_e2b(_DUMMY_E2B_KEY), _DUMMY_E2B_KEY)
        for invalida in ("", "id_1234567890", "e2b_corta", "\ufeff" + _DUMMY_E2B_KEY):
            with self.assertRaises(e2b_integracion.ErrorE2BOR27):
                e2b_integracion.validar_credencial_e2b(invalida)

    def test_02_custodia_dpapi_compatibilidad_env_dotenv_y_escudo_dlp_g0_g2sec(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "e2b.dpapi"
            ruta_env = base / ".env"

            with patch.dict(os.environ, {}, clear=False):
                os.environ.pop("E2B_API_KEY", None)
                sellado = e2b_integracion.guardar_credencial_e2b_dpapi(_DUMMY_E2B_KEY, ruta=ruta_sec)
                self.assertTrue(sellado["configurado"])
                self.assertNotIn(_DUMMY_E2B_KEY, json.dumps(sellado))

                rec = e2b_integracion.obtener_credencial_e2b(ruta=ruta_sec)
                self.assertEqual(rec["api_key"], _DUMMY_E2B_KEY)
                self.assertEqual(rec["fuente"], "dpapi_local")

                # Compatibilidad .env local ignorado por Git cuando no existe archivo DPAPI
                ruta_env.write_text(f"E2B_API_KEY={_DUMMY_E2B_KEY}\n", encoding="utf-8")
                rec_env = e2b_integracion.obtener_credencial_e2b(ruta=base / "ausente.dpapi", ruta_dotenv=ruta_env)
                self.assertEqual(rec_env["fuente"], "dotenv_gitignored")
                self.assertEqual(rec_env["api_key"], _DUMMY_E2B_KEY)

        fuga = f"Llave E2B expuesta: {_DUMMY_E2B_KEY}"
        self.assertTrue(compuertas.evaluar_g0(fuga)["contiene_sensibles"])
        red = seguridad_llm.redactar_pii_y_secretos_l1(fuga)
        self.assertGreaterEqual(red["total_redacciones"], 1)
        self.assertNotIn(_DUMMY_E2B_KEY, red["texto"])

        sast = verificacion_seguridad_codigo.escanear_seguridad_entregables(
            [{"ruta": "sb.py", "contenido": f"KEY = '{_DUMMY_E2B_KEY}'\n"}]
        )
        self.assertFalse(sast["aprobado"])
        self.assertTrue(any(h["regla"] == "SEC-SECRET-E2B-KEY" for h in sast["bloqueantes"]))

        limpio = seguridad_azure.entorno_modelo(
            base={"E2B_API_KEY": _DUMMY_E2B_KEY, "OR27_E2B_SECRET_PATH": "/tmp/e2b", "PATH": "/usr/bin"}
        )
        self.assertNotIn("E2B_API_KEY", limpio)
        self.assertNotIn("OR27_E2B_SECRET_PATH", limpio)

    def test_03_confinamiento_pii_strict_region_y_acceso_secretos_host(self):
        with self.assertRaises(e2b_integracion.ErrorSeguridadE2B):
            e2b_integracion.ejecutar_sandbox_e2b("print(1)", contiene_sensibles=True)
        with self.assertRaises(e2b_integracion.ErrorSeguridadE2B):
            e2b_integracion.ejecutar_sandbox_e2b("print(1)", strict_region="us-central1")
        with self.assertRaises(e2b_integracion.ErrorSeguridadE2B):
            e2b_integracion.ejecutar_sandbox_e2b("import os; print(os.environ['E2B_API_KEY'])")
        with self.assertRaises(e2b_integracion.ErrorSeguridadE2B):
            e2b_integracion.ejecutar_sandbox_e2b("print('correo ana@empresa.mx')")

    def test_04_ejemplo_hello_auto_expire_vs_carril_produccion_kill_garantizado(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "e2b.dpapi"
            e2b_integracion.guardar_credencial_e2b_dpapi(_DUMMY_E2B_KEY, ruta=ruta_sec)

            sb_hello = _FakeE2bSandbox(stdout="Hello from E2B\n")
            sb_prod = _FakeE2bSandbox(stdout="42\n")

            with patch.object(db, "DB", base / "or27.sqlite"):
                # 1) Onboarding --hello deja el sandbox vivo para expirar en su default timeout
                r_hello = e2b_integracion.ejecutar_ejemplo_oficial_e2b(
                    dejar_expirar_por_timeout=True,
                    ruta_secreto=ruta_sec,
                    sandbox_factory=lambda _k: sb_hello,
                )
                self.assertTrue(r_hello["ok"])
                self.assertEqual(r_hello["stdout"], "Hello from E2B")
                self.assertFalse(sb_hello.killed)

                # 2) Carril de producción OR27 SIEMPRE destruye la MicroVM en finally:
                r_prod = e2b_integracion.ejecutar_sandbox_e2b(
                    "print(6 * 7)",
                    ruta_secreto=ruta_sec,
                    sandbox_factory=lambda _k: sb_prod,
                )
                self.assertTrue(r_prod["ok"])
                self.assertEqual(r_prod["salida"], "42")
                self.assertTrue(sb_prod.killed)
                self.assertEqual(r_prod["desembolso_neto_usd"], 0.0)

    def test_05_desktop_linux_gui_captura_png_validada_y_kill_garantizado(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "e2b.dpapi"
            e2b_integracion.guardar_credencial_e2b_dpapi(_DUMMY_E2B_KEY, ruta=ruta_sec)
            sb_desk = _FakeE2bSandbox(stdout="GUI ready")

            with patch.object(db, "DB", base / "or27.sqlite"):
                res_d = e2b_integracion.ejecutar_desktop_gui_e2b(
                    "xclock &",
                    ruta_secreto=ruta_sec,
                    desktop_factory=lambda _k: sb_desk,
                )
                self.assertTrue(res_d["ok"])
                self.assertGreater(res_d["png_bytes"], 8)
                self.assertTrue(sb_desk.killed)

    def test_06_guarda_acumulada_historica_90_de_100_usd(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "e2b.dpapi"
            e2b_integracion.guardar_credencial_e2b_dpapi(_DUMMY_E2B_KEY, ruta=ruta_sec)
            with patch.object(db, "DB", base / "or27.sqlite"):
                finops.registrar_uso_y_costo(
                    task_id="hist-e2b",
                    proveedor_cli="e2b-sandbox",
                    modelo="e2b-firecracker-microvm",
                    familia="e2b",
                    token_source="compute",
                    costo_reportado_proveedor_usd=90.5,
                    emitir_sse=False,
                )
                cuota = e2b_integracion.estado_cuota_acumulada_e2b()
                self.assertFalse(cuota["permitido"])
                with self.assertRaises(e2b_integracion.ErrorCuotaE2BPreventiva):
                    e2b_integracion.ejecutar_sandbox_e2b("print(1)", ruta_secreto=ruta_sec)

    def test_07_enrutamiento_carril_e2b_sandbox_en_gcp_ejecucion(self):
        with patch.object(gcp_ejecucion, "e2b_ejecucion_lista", return_value=True):
            self.assertEqual(gcp_ejecucion.seleccionar_carril({"runtime": "e2b_sandbox"}), "e2b_sandbox")
            # Con PII detectada, degrada inmediatamente a Cloud Run Job en GCP Enterprise
            self.assertEqual(
                gcp_ejecucion.seleccionar_carril({"runtime": "e2b_sandbox", "contiene_sensibles": True}),
                "cloud_run_job",
            )

    def test_08_finops_catalogo_v2026_12_98_y_bolsa_100_usd(self):
        cat = finops.cargar_catalogo_precios()
        self.assertGreaterEqual(cat["version_catalogo"], "2026.12.98")
        self.assertEqual(cat["bolsas_creditos_api"]["e2b_hobby_creditos_unicos_usd"], 100.0)
        self.assertEqual(cat["bolsas_creditos_api"]["e2b_hobby_tope_preventivo_usd"], 90.0)

        calc = finops.calcular_costo_operacion(
            proveedor_cli="e2b-sandbox",
            modelo="e2b-firecracker-microvm",
            familia="e2b",
            costo_reportado_proveedor_usd=0.015,
        )
        self.assertEqual(calc["api_equivalente_usd"], 0.015)
        self.assertEqual(calc["desembolso_neto_usd"], 0.0)
        self.assertEqual(calc["modalidad_cobertura"], "e2b_hobby_creditos_100usd")

        panel = finops.estado_suscripciones_y_guardas(filas_mes=[])
        self.assertIn("e2b_hobby_100usd_unico", panel["bolsas_creditos_mensuales"])

    def test_09_endpoints_fastapi_e2b_con_csrf(self):
        client = TestClient(server.app)
        ses = client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"})
        hdrs = {"Sec-Fetch-Site": "same-origin", server.CSRF_HEADER: ses.json()["csrf_token"]}

        est = client.get("/api/e2b/estado")
        self.assertEqual(est.status_code, 200)
        self.assertEqual(est.json()["proveedor"], "e2b_firecracker")

        cap = client.get("/api/capacidades")
        self.assertIn("e2b", cap.json())

        pii_res = client.post(
            "/api/e2b/ejecutar",
            headers=hdrs,
            json={"codigo": "print('cliente@empresa.mx')"},
        )
        self.assertEqual(pii_res.status_code, 403)

    def test_10_skill_compartido_y_cero_secretos_e2b_en_repo(self):
        rep_skills = proveedores.validar_repositorio_skills_unificado()
        self.assertTrue(rep_skills["valido"], rep_skills["errores"])

        raiz = Path(__file__).resolve().parent.parent
        skill = raiz / ".agents" / "skills" / "or27-e2b-sandbox" / "SKILL.md"
        self.assertTrue(skill.is_file())

        rx_e2b = re.compile(r"\be2b_[0-9a-fA-F]{32,64}\b")
        for carpeta in ("app", "evaluacion", "inventario", "infra", ".agents"):
            base = raiz / carpeta
            if not base.exists():
                continue
            for arch in base.rglob("*"):
                if not arch.is_file() or "__pycache__" in arch.parts or "resultados" in arch.parts:
                    continue
                if arch.suffix.lower() not in {".py", ".json", ".md", ".yaml", ".yml", ".js", ".html", ".css"}:
                    continue
                texto = arch.read_text(encoding="utf-8", errors="ignore")
                self.assertIsNone(rx_e2b.search(texto), f"Posible llave e2b_ expuesta en {arch}")


if __name__ == "__main__":
    unittest.main()
