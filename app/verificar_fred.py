"""Suite offline determinista para Fase 2.8a: Integración FRED (`Federal Reserve Economic Data`, `ADR-027`)."""
import json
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
    fred_integracion,
    perfiles_mcp,
    proveedores,
    seguridad_azure,
    seguridad_llm,
    server,
    verificacion_seguridad_codigo,
)

# Llave sintética de 32 hex construida en tiempo de ejecución (cero llaves reales ni coincidencias estáticas)
_DUMMY_FRED_KEY = ("a1b2c3d4" * 3) + "e5f60718"


class VerificarFredIntegracion(unittest.TestCase):
    def test_01_anti_ssrf_estricto_stlouisfed(self):
        for url_ok in (
            "https://api.stlouisfed.org/fred/series?series_id=FEDFUNDS&file_type=json",
            "https://api.stlouisfed.org/fred/series/observations?series_id=CPIAUCSL&file_type=json",
            "https://api.stlouisfed.org/fred/series/search?search_text=inflation&file_type=json",
        ):
            self.assertEqual(fred_integracion.validar_url_fred_segura(url_ok), url_ok)

        for url_mal in (
            "http://api.stlouisfed.org/fred/series",
            "https://api.stlouisfed.org:8443/fred/series",
            "https://169.254.169.254/fred/series",
            "https://api.stlouisfed.org/other/endpoint",
            "https://api.stlouisfed.org/fred/series/../secret",
            "https://user:pass@api.stlouisfed.org/fred/series",
            "https://evil.stlouisfed.org.attacker.invalid/fred/series",
        ):
            with self.assertRaises(fred_integracion.ErrorSeguridadFred, msg=url_mal):
                fred_integracion.validar_url_fred_segura(url_mal)

    def test_02_custodia_dpapi_redaccion_sin_falso_positivo_md5_y_purga_entorno(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta_sec = Path(tmp) / "fred.dpapi"

            def _mock_verif(url: str, **_kw):
                self.assertIn("series_id=FEDFUNDS", url)
                return {"seriess": [{"id": "FEDFUNDS", "title": "Federal Funds Effective Rate", "last_updated": "2026-12-01"}]}

            sellado = fred_integracion.aprovisionar_y_sellar_fred(
                _DUMMY_FRED_KEY,
                ruta_secreto=ruta_sec,
                http_transport=_mock_verif,
            )
            self.assertTrue(sellado["configurado"])
            self.assertTrue(sellado["verificado_en_vivo"])
            self.assertEqual(sellado["serie_verificada"], "FEDFUNDS")
            self.assertNotIn(_DUMMY_FRED_KEY, json.dumps(sellado))

            rec = fred_integracion.obtener_credencial_fred(ruta=ruta_sec)
            self.assertEqual(rec["api_key"], _DUMMY_FRED_KEY)

        # Un MD5 ordinario de 32 hex NO debe activar falsos positivos en G0 ni DLP L1
        md5_archivo = "d41d8cd98f00b204e9800998ecf8427e"
        self.assertFalse(compuertas.evaluar_g0(f"Checksum MD5 del artefacto: {md5_archivo}")["contiene_sensibles"])
        self.assertEqual(seguridad_llm.redactar_pii_y_secretos_l1(f"MD5 {md5_archivo}")["total_redacciones"], 0)

        # Asignación contextual o query param ?api_key= SÍ deben ser bloqueados/redactados
        fuga_env = f'FRED_API_KEY="{_DUMMY_FRED_KEY}"'
        fuga_url = f"https://api.stlouisfed.org/fred/series?series_id=DGS10&api_key={_DUMMY_FRED_KEY}"
        self.assertTrue(compuertas.evaluar_g0(f"Usa {fuga_env}")["contiene_sensibles"])
        self.assertTrue(compuertas.evaluar_g0(f"Consulta {fuga_url}")["contiene_sensibles"])

        red = seguridad_llm.redactar_pii_y_secretos_l1(f"{fuga_env} y {fuga_url}")
        self.assertGreaterEqual(red["total_redacciones"], 2)
        self.assertNotIn(_DUMMY_FRED_KEY, red["texto"])

        sast = verificacion_seguridad_codigo.escanear_seguridad_entregables(
            [{"ruta": "macro.py", "contenido": f"{fuga_env}\n"}]
        )
        self.assertFalse(sast["aprobado"])
        self.assertTrue(any(h["regla"] == "SEC-SECRET-FRED-KEY" for h in sast["bloqueantes"]))

        limpio = seguridad_azure.entorno_modelo(
            base={"FRED_API_KEY": _DUMMY_FRED_KEY, "OR27_FRED_SECRET_PATH": "/tmp/f", "PATH": "/usr/bin"}
        )
        self.assertNotIn("FRED_API_KEY", limpio)
        self.assertNotIn("OR27_FRED_SECRET_PATH", limpio)

    def test_03_confinamiento_pii_y_strict_region(self):
        with self.assertRaises(fred_integracion.ErrorSeguridadFred):
            fred_integracion.obtener_serie_fred("FEDFUNDS", contiene_sensibles=True)
        with self.assertRaises(fred_integracion.ErrorSeguridadFred):
            fred_integracion.obtener_serie_fred("FEDFUNDS", strict_region="us-central1")
        with self.assertRaises(fred_integracion.ErrorSeguridadFred):
            fred_integracion.buscar_series_fred("datos de cliente@empresa.mx")

    def test_04_observaciones_alias_filtrado_puntos_faltantes_y_cero_api_key_en_respuesta(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "fred.dpapi"
            fred_integracion.guardar_credencial_fred_dpapi(_DUMMY_FRED_KEY, ruta=ruta_sec)

            def _mock_http(url: str, **_kw):
                if "/fred/series/observations" in url:
                    return {
                        "observations": [
                            {"date": "2026-12-01", "value": "."},
                            {"date": "2026-11-28", "value": "4.28"},
                            {"date": "2026-11-27", "value": "4.31"},
                        ]
                    }
                return {
                    "seriess": [
                        {
                            "id": "DGS10",
                            "title": "Market Yield on U.S. Treasury Securities at 10-Year Constant Maturity",
                            "units": "Percent",
                            "frequency_short": "D",
                            "seasonal_adjustment_short": "NSA",
                            "last_updated": "2026-12-01",
                        }
                    ]
                }

            with patch.object(db, "DB", base / "or27.sqlite"):
                res = fred_integracion.obtener_serie_fred(
                    "ust10y",
                    limite=5,
                    ruta_secreto=ruta_sec,
                    http_transport=_mock_http,
                )
                self.assertTrue(res["ok"])
                self.assertEqual(res["series_id"], "DGS10")
                self.assertEqual(res["total_observaciones"], 2)
                self.assertEqual(res["observaciones"][0]["valor"], 4.28)
                self.assertIn("<datos_no_confiables_or27", res["sobre_seguro"])
                self.assertNotIn(_DUMMY_FRED_KEY, json.dumps(res))
                self.assertNotIn("api_key=", json.dumps(res))

    def test_05_busqueda_series_y_redaccion_de_errores_http(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "fred.dpapi"
            fred_integracion.guardar_credencial_fred_dpapi(_DUMMY_FRED_KEY, ruta=ruta_sec)

            def _mock_search(url: str, **_kw):
                self.assertIn("search_text=mexico+exchange+rate", url)
                return {
                    "seriess": [
                        {
                            "id": "DEXMXUS",
                            "title": "Mexican Pesos to U.S. Dollar Spot Exchange Rate",
                            "frequency_short": "D",
                            "units_short": "MXN",
                            "popularity": 78,
                        }
                    ]
                }

            with patch.object(db, "DB", base / "or27.sqlite"):
                busq = fred_integracion.buscar_series_fred(
                    "mexico exchange rate",
                    ruta_secreto=ruta_sec,
                    http_transport=_mock_search,
                )
                self.assertEqual(busq["series"][0]["series_id"], "DEXMXUS")
                self.assertNotIn(_DUMMY_FRED_KEY, json.dumps(busq))

        texto_err = fred_integracion._sanitizar_texto_fred(
            f"Fallo en https://api.stlouisfed.org/fred/series?api_key={_DUMMY_FRED_KEY}&file_type=json",
            _DUMMY_FRED_KEY,
        )
        self.assertNotIn(_DUMMY_FRED_KEY, texto_err)
        self.assertIn("[REDACTED", texto_err)

    def test_06_guarda_mensual_preventiva_45000_de_50000(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta_sec = Path(tmp) / "fred.dpapi"
            fred_integracion.guardar_credencial_fred_dpapi(_DUMMY_FRED_KEY, ruta=ruta_sec)
            with patch.object(
                fred_integracion,
                "estado_cuota_mensual_fred",
                return_value={
                    "llamadas_mes_free": 50000,
                    "tope_preventivo_llamadas": 45000,
                    "llamadas_usadas_mes": 45000,
                    "llamadas_restantes_preventivo": 0,
                    "permitido": False,
                },
            ):
                with self.assertRaises(fred_integracion.ErrorCuotaFredPreventiva):
                    fred_integracion.obtener_serie_fred("FEDFUNDS", ruta_secreto=ruta_sec)

    def test_07_servidor_mcp_stdio_jsonrpc_y_montaje_en_perfil_p1(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "fred.dpapi"
            fred_integracion.guardar_credencial_fred_dpapi(_DUMMY_FRED_KEY, ruta=ruta_sec)

            init_msg = fred_integracion.manejar_mensaje_mcp_fred({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
            self.assertEqual(init_msg["result"]["serverInfo"]["name"], "or27-fred-macro")
            tools_msg = fred_integracion.manejar_mensaje_mcp_fred({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            self.assertEqual(len(tools_msg["result"]["tools"]), 2)

            with patch.object(db, "DB", base / "or27.sqlite"):
                call_msg = fred_integracion.manejar_mensaje_mcp_fred(
                    {
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "tools/call",
                        "params": {"name": "fred_series_observations", "arguments": {"series_id": "fedfunds", "limite": 2}},
                    },
                    ruta_secreto=ruta_sec,
                    http_transport=lambda _u, **_k: {"observations": [{"date": "2026-11-01", "value": "4.33"}], "seriess": [{"id": "FEDFUNDS"}]},
                )
                self.assertFalse(call_msg["result"]["isError"])
                self.assertIn("4.33", call_msg["result"]["content"][0]["text"])

            ruta_p1 = perfiles_mcp.seleccionar_buscador_especialista_p1(
                "Descarga la serie FEDFUNDS y SOFR de FRED de la Reserva Federal para el modelo macro"
            )
            self.assertEqual(ruta_p1["intencion"], "finanzas_y_macro_auditada")
            self.assertIn("or27-fred-macro", ruta_p1["conectores"])

            for cli_id in ("claude", "qwen", "codex", "opencode"):
                cfg = perfiles_mcp.generar_config_perfil_cli(
                    cli_id,
                    "P1",
                    base / cli_id,
                    solicitud="Analiza la curva de rendimiento DGS10 en FRED",
                )
                self.assertIn("or27-fred-macro", cfg["conectores_montados"])

    def test_08_finops_catalogo_v2026_12_95_y_panel(self):
        cat = finops.cargar_catalogo_precios()
        self.assertGreaterEqual(cat["version_catalogo"], "2026.12.95")
        self.assertIn("cuotas_fred", cat)
        self.assertEqual(cat["cuotas_fred"]["llamadas_tope_preventivo"], 45000)

        calc = finops.calcular_costo_operacion(
            proveedor_cli="fred-macro",
            modelo="fred-api-v1",
            familia="fred",
            input_tokens=2,
            output_tokens=24,
        )
        self.assertEqual(calc["desembolso_neto_usd"], 0.0)
        self.assertEqual(calc["modalidad_cobertura"], "fred_stlouisfed_free_sin_tarjeta")

        panel = finops.estado_suscripciones_y_guardas(filas_mes=[])
        self.assertIn("fred_macro", panel["guardas"])

    def test_09_endpoints_fastapi_fred(self):
        client = TestClient(server.app)
        est = client.get("/api/fred/estado")
        self.assertEqual(est.status_code, 200)
        self.assertEqual(est.json()["proveedor"], "fred_stlouisfed")

        cap = client.get("/api/capacidades")
        self.assertEqual(cap.status_code, 200)
        self.assertIn("fred", cap.json())

        pii_res = client.get("/api/fred/buscar?q=correo+privado+ana@empresa.mx")
        self.assertEqual(pii_res.status_code, 403)

    def test_10_skill_compartido_y_cero_secretos_fred_en_repo(self):
        rep_skills = proveedores.validar_repositorio_skills_unificado()
        self.assertTrue(rep_skills["valido"], rep_skills["errores"])

        raiz = Path(__file__).resolve().parent.parent
        skill = raiz / ".agents" / "skills" / "or27-fred-macro" / "SKILL.md"
        self.assertTrue(skill.is_file())
        self.assertIn("FEDFUNDS", skill.read_text(encoding="utf-8"))

        patron_fuga = re.compile(
            r"(?i)(?:\b(?:FRED_API_KEY|OR27_FRED_API_KEY)\s*[:=]\s*['\"][0-9a-fA-F]{32}['\"]|[?&]api_key=[0-9a-fA-F]{32}\b)"
        )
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
                self.assertIsNone(patron_fuga.search(texto), f"Posible llave FRED expuesta en {arch}")


if __name__ == "__main__":
    unittest.main()
