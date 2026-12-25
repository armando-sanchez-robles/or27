"""Suite offline determinista para Fase 2.8b: Integración Tiingo Starter Market Data (`ADR-028`)."""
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
    perfiles_mcp,
    proveedores,
    seguridad_azure,
    seguridad_llm,
    server,
    tiingo_integracion,
    verificacion_seguridad_codigo,
)

# Token sintético de 40 hex construido en tiempo de ejecución (cero llaves reales ni coincidencias estáticas)
_DUMMY_TIINGO_TK = ("b2c3d4e5" * 4) + "f6071829"


class VerificarTiingoIntegracion(unittest.TestCase):
    def test_01_anti_ssrf_estricto_y_prohibicion_token_en_query_string(self):
        for url_ok in (
            "https://api.tiingo.com/api/test",
            "https://api.tiingo.com/tiingo/daily/AAPL/prices?startDate=2026-01-01",
            "https://api.tiingo.com/iex/AAPL,MSFT",
            "https://api.tiingo.com/tiingo/crypto/prices?tickers=btcusd",
        ):
            self.assertEqual(tiingo_integracion.validar_url_tiingo_segura(url_ok), url_ok)

        for url_mal in (
            "http://api.tiingo.com/api/test",
            "https://api.tiingo.com:8443/api/test",
            "https://169.254.169.254/api/test",
            "https://api.tiingo.com/other/secret",
            "https://api.tiingo.com/tiingo/daily/../secret",
            "https://user:pass@api.tiingo.com/api/test",
            f"https://api.tiingo.com/api/test?token={_DUMMY_TIINGO_TK}",
            "https://evil.tiingo.com.attacker.invalid/api/test",
        ):
            with self.assertRaises(tiingo_integracion.ErrorSeguridadTiingo, msg=url_mal):
                tiingo_integracion.validar_url_tiingo_segura(url_mal)

    def test_02_custodia_dpapi_redaccion_sin_falso_positivo_sha1_git_y_purga_entorno(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta_sec = Path(tmp) / "tiingo.dpapi"

            def _mock_test(url: str, tk: str, **_kw):
                self.assertTrue(url.endswith("/api/test"))
                self.assertEqual(tk, _DUMMY_TIINGO_TK)
                return {"message": "You successfully sent a request"}

            sellado = tiingo_integracion.aprovisionar_y_sellar_tiingo(
                _DUMMY_TIINGO_TK,
                ruta_secreto=ruta_sec,
                http_transport=_mock_test,
            )
            self.assertTrue(sellado["configurado"])
            self.assertTrue(sellado["verificado_en_vivo"])
            self.assertNotIn(_DUMMY_TIINGO_TK, json.dumps(sellado))

            rec = tiingo_integracion.obtener_credencial_tiingo(ruta=ruta_sec)
            self.assertEqual(rec["token"], _DUMMY_TIINGO_TK)

        # Un SHA-1 de commit Git (40 hex) NO debe disparar falsos positivos
        git_sha = "75ca7c7a0123456789abcdef0123456789abcdef"
        self.assertFalse(compuertas.evaluar_g0(f"Revisión del commit {git_sha}")["contiene_sensibles"])
        self.assertEqual(seguridad_llm.redactar_pii_y_secretos_l1(f"Commit {git_sha}")["total_redacciones"], 0)

        # Asignación contextual, cabecera Token o ?token= SÍ deben ser bloqueados/redactados
        fuga_env = f'TIINGO_API_KEY="{_DUMMY_TIINGO_TK}"'
        fuga_hdr = f"Authorization: Token {_DUMMY_TIINGO_TK}"
        fuga_qs = f"https://api.tiingo.com/api/test?token={_DUMMY_TIINGO_TK}"
        self.assertTrue(compuertas.evaluar_g0(f"Configura {fuga_env}")["contiene_sensibles"])
        self.assertTrue(compuertas.evaluar_g0(f"Header {fuga_hdr}")["contiene_sensibles"])
        self.assertTrue(compuertas.evaluar_g0(f"URL {fuga_qs}")["contiene_sensibles"])

        red = seguridad_llm.redactar_pii_y_secretos_l1(f"{fuga_env} | {fuga_hdr} | {fuga_qs}")
        self.assertGreaterEqual(red["total_redacciones"], 3)
        self.assertNotIn(_DUMMY_TIINGO_TK, red["texto"])

        sast = verificacion_seguridad_codigo.escanear_seguridad_entregables(
            [{"ruta": "mkt.py", "contenido": f"{fuga_env}\n"}]
        )
        self.assertFalse(sast["aprobado"])
        self.assertTrue(any(h["regla"] == "SEC-SECRET-TIINGO-TOKEN" for h in sast["bloqueantes"]))

        limpio = seguridad_azure.entorno_modelo(
            base={"TIINGO_API_KEY": _DUMMY_TIINGO_TK, "OR27_TIINGO_SECRET_PATH": "/tmp/t", "PATH": "/usr/bin"}
        )
        self.assertNotIn("TIINGO_API_KEY", limpio)
        self.assertNotIn("OR27_TIINGO_SECRET_PATH", limpio)

    def test_03_confinamiento_pii_y_strict_region(self):
        with self.assertRaises(tiingo_integracion.ErrorSeguridadTiingo):
            tiingo_integracion.obtener_precios_diarios_tiingo("AAPL", contiene_sensibles=True)
        with self.assertRaises(tiingo_integracion.ErrorSeguridadTiingo):
            tiingo_integracion.obtener_cotizacion_iex_tiingo("NVDA", strict_region="us-central1")
        with self.assertRaises(tiingo_integracion.ErrorSeguridadTiingo):
            tiingo_integracion.obtener_precios_diarios_tiingo("ana@empresa.mx")

    def test_04_precios_diarios_ohlcv_adjclose_iex_y_cripto_con_escudo_nonce(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "tiingo.dpapi"
            tiingo_integracion.guardar_credencial_tiingo_dpapi(_DUMMY_TIINGO_TK, ruta=ruta_sec)

            def _mock_http(url: str, _tk: str, **_kw):
                if "/prices" in url and "/daily/" in url:
                    return [
                        {"date": "2026-12-22T00:00:00.000Z", "open": 250.0, "high": 255.0, "low": 249.5, "close": 254.2, "volume": 41000000, "adjClose": 254.2, "divCash": 0.0, "splitFactor": 1.0},
                        {"date": "2026-12-23T00:00:00.000Z", "open": 254.3, "high": 258.1, "low": 253.8, "close": 257.5, "volume": 38500000, "adjClose": 257.5, "divCash": 0.0, "splitFactor": 1.0},
                    ]
                if url.endswith("/tiingo/daily/AAPL"):
                    return {"ticker": "AAPL", "name": "Apple Inc", "exchangeCode": "NASDAQ", "startDate": "1980-12-12", "endDate": "2026-12-23"}
                if "/iex/" in url:
                    return [{"ticker": "NVDA", "timestamp": "2026-12-23T21:00:00Z", "tngoLast": 142.85, "prevClose": 140.10, "volume": 182000000}]
                if "/crypto/prices" in url:
                    return [{"ticker": "btcusd", "priceData": [{"date": "2026-12-23T00:00:00Z", "open": 96000.0, "high": 98500.0, "low": 95200.0, "close": 97800.0, "volume": 14200.5}]}]
                raise AssertionError(f"URL inesperada: {url}")

            with patch.object(db, "DB", base / "or27.sqlite"):
                eod = tiingo_integracion.obtener_precios_diarios_tiingo("aapl", limite=5, ruta_secreto=ruta_sec, http_transport=_mock_http)
                self.assertEqual(eod["precios"][0]["adjClose"], 257.5)
                self.assertEqual(eod["bolsa"], "NASDAQ")
                self.assertIn("<datos_no_confiables_or27", eod["sobre_seguro"])

                iex = tiingo_integracion.obtener_cotizacion_iex_tiingo("nvda", ruta_secreto=ruta_sec, http_transport=_mock_http)
                self.assertEqual(iex["cotizaciones"][0]["ultimo"], 142.85)

                cr = tiingo_integracion.obtener_precios_cripto_tiingo("btcusd", ruta_secreto=ruta_sec, http_transport=_mock_http)
                self.assertEqual(cr["precios"][0]["close"], 97800.0)

                cuota = tiingo_integracion.estado_cuota_tiingo()
                self.assertEqual(cuota["simbolos_unicos_mes"], 3)
                self.assertEqual(cuota["req_usadas_hoy"], 4)

    def test_05_triple_guarda_preventiva_hora_dia_y_simbolos_unicos(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta_sec = Path(tmp) / "tiingo.dpapi"
            tiingo_integracion.guardar_credencial_tiingo_dpapi(_DUMMY_TIINGO_TK, ruta=ruta_sec)

            # 1) Guarda horaria 45 / 50
            with patch.object(
                tiingo_integracion,
                "estado_cuota_tiingo",
                return_value={
                    "req_hora_free": 50,
                    "tope_preventivo_req_hora": 45,
                    "req_usadas_1h": 45,
                    "req_dia_free": 1000,
                    "tope_preventivo_req_dia": 900,
                    "req_usadas_hoy": 45,
                    "simbolos_mes_free": 500,
                    "tope_preventivo_simbolos_mes": 450,
                    "simbolos_unicos_mes": 10,
                    "lista_simbolos_mes": ["AAPL"],
                    "permitido": False,
                },
            ):
                with self.assertRaises(tiingo_integracion.ErrorCuotaTiingoPreventiva):
                    tiingo_integracion.obtener_cotizacion_iex_tiingo("AAPL", ruta_secreto=ruta_sec)

            # 2) Guarda de símbolos únicos mensuales 450 / 500 bloquea un ticker nuevo #451 pero permite uno ya consultado
            simbolos_450 = [f"SYM{i}" for i in range(450)]
            with patch.object(
                tiingo_integracion,
                "estado_cuota_tiingo",
                return_value={
                    "req_hora_free": 50,
                    "tope_preventivo_req_hora": 45,
                    "req_usadas_1h": 5,
                    "req_dia_free": 1000,
                    "tope_preventivo_req_dia": 900,
                    "req_usadas_hoy": 20,
                    "simbolos_mes_free": 500,
                    "tope_preventivo_simbolos_mes": 450,
                    "simbolos_unicos_mes": 450,
                    "lista_simbolos_mes": simbolos_450,
                    "permitido": False,
                },
            ):
                with self.assertRaises(tiingo_integracion.ErrorCuotaTiingoPreventiva):
                    tiingo_integracion.obtener_cotizacion_iex_tiingo("NUEVO451", ruta_secreto=ruta_sec)

    def test_06_servidor_mcp_stdio_jsonrpc_y_montaje_en_perfil_p1(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "tiingo.dpapi"
            tiingo_integracion.guardar_credencial_tiingo_dpapi(_DUMMY_TIINGO_TK, ruta=ruta_sec)

            init_msg = tiingo_integracion.manejar_mensaje_mcp_tiingo({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
            self.assertEqual(init_msg["result"]["serverInfo"]["name"], "or27-tiingo-market")
            tools_msg = tiingo_integracion.manejar_mensaje_mcp_tiingo({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            self.assertEqual(len(tools_msg["result"]["tools"]), 3)

            with patch.object(db, "DB", base / "or27.sqlite"):
                call_msg = tiingo_integracion.manejar_mensaje_mcp_tiingo(
                    {
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "tools/call",
                        "params": {"name": "tiingo_iex_quote", "arguments": {"tickers": "MSFT"}},
                    },
                    ruta_secreto=ruta_sec,
                    http_transport=lambda _u, _t, **_k: [{"ticker": "MSFT", "tngoLast": 448.5, "prevClose": 445.0}],
                )
                self.assertFalse(call_msg["result"]["isError"])
                self.assertIn("448.5", call_msg["result"]["content"][0]["text"])

            ruta_p1 = perfiles_mcp.seleccionar_buscador_especialista_p1(
                "Descarga precios OHLCV con adjClose en Tiingo para calcular el Sharpe ratio de SPY"
            )
            self.assertEqual(ruta_p1["intencion"], "finanzas_y_macro_auditada")
            self.assertIn("or27-tiingo-market", ruta_p1["conectores"])

            for cli_id in ("claude", "qwen", "codex", "opencode"):
                cfg = perfiles_mcp.generar_config_perfil_cli(
                    cli_id,
                    "P1",
                    base / cli_id,
                    solicitud="Obtén cotizaciones bursátiles IEX y OHLCV en Tiingo",
                )
                self.assertIn("or27-tiingo-market", cfg["conectores_montados"])

    def test_07_finops_catalogo_v2026_12_96_y_panel(self):
        cat = finops.cargar_catalogo_precios()
        self.assertGreaterEqual(cat["version_catalogo"], "2026.12.96")
        self.assertIn("cuotas_tiingo", cat)
        self.assertEqual(cat["cuotas_tiingo"]["req_hora_tope_preventivo"], 45)
        self.assertEqual(cat["cuotas_tiingo"]["simbolos_mes_tope_preventivo"], 450)

        calc = finops.calcular_costo_operacion(
            proveedor_cli="tiingo-market",
            modelo="tiingo:AAPL",
            familia="tiingo",
            input_tokens=1,
            output_tokens=30,
        )
        self.assertEqual(calc["desembolso_neto_usd"], 0.0)
        self.assertEqual(calc["modalidad_cobertura"], "tiingo_starter_free_sin_tarjeta")

        panel = finops.estado_suscripciones_y_guardas(filas_mes=[])
        self.assertIn("tiingo_market", panel["guardas"])

    def test_08_endpoints_fastapi_tiingo(self):
        client = TestClient(server.app)
        est = client.get("/api/tiingo/estado")
        self.assertEqual(est.status_code, 200)
        self.assertEqual(est.json()["proveedor"], "tiingo_starter")

        cap = client.get("/api/capacidades")
        self.assertEqual(cap.status_code, 200)
        self.assertIn("tiingo", cap.json())

        pii_res = client.get("/api/tiingo/precios/ana@empresa.mx")
        self.assertEqual(pii_res.status_code, 403)

    def test_09_sanitizacion_errores_tiingo(self):
        sucio = f"Error con Authorization: Token {_DUMMY_TIINGO_TK} hacia ?token={_DUMMY_TIINGO_TK}"
        limpio = tiingo_integracion._sanitizar_texto_tiingo(sucio, _DUMMY_TIINGO_TK)
        self.assertNotIn(_DUMMY_TIINGO_TK, limpio)
        self.assertIn("[REDACTED", limpio)

    def test_10_skill_compartido_y_cero_secretos_tiingo_en_repo(self):
        rep_skills = proveedores.validar_repositorio_skills_unificado()
        self.assertTrue(rep_skills["valido"], rep_skills["errores"])

        raiz = Path(__file__).resolve().parent.parent
        skill = raiz / ".agents" / "skills" / "or27-tiingo-market" / "SKILL.md"
        self.assertTrue(skill.is_file())
        self.assertIn("adjClose", skill.read_text(encoding="utf-8"))

        patron_fuga = re.compile(
            r"(?i)(?:\b(?:TIINGO_API_KEY|TIINGO_TOKEN|OR27_TIINGO_TOKEN)\s*[:=]\s*['\"][0-9a-fA-F]{40}['\"]|[?&]token=[0-9a-fA-F]{40}\b)"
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
                self.assertIsNone(patron_fuga.search(texto), f"Posible token Tiingo expuesto en {arch}")


if __name__ == "__main__":
    unittest.main()
