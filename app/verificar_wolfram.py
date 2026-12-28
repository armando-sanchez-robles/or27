"""Suite offline determinista para Fase 2.5: Integración Wolfram|Alpha LLM API en P1 y G2-Math (`ADR-022`)."""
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
    perfiles_mcp,
    proveedores,
    seguridad_azure,
    seguridad_llm,
    server,
    verificacion_seguridad_codigo,
    wolfram_integracion,
)

# AppIDs sintéticos construidos en tiempo de ejecución (cero secretos reales ni literales estáticos)
_DUMMY_APPID_COMPACTO = "Z9X8" + "Y7W6V5"
_DUMMY_APPID_GUION = "Z9X8Y7" + "-" + "1234567890"


class VerificarWolframIntegracion(unittest.TestCase):
    def test_01_anti_ssrf_estricto_y_validacion_ambos_formatos_appid(self):
        for url_ok in (
            "https://www.wolframalpha.com/api/v1/llm-api?input=integrate+x%5E2",
            "https://api.wolframalpha.com/v1/llm-api?input=pi",
            "https://api.wolframalpha.com/v2/query?input=mass+of+electron",
        ):
            self.assertEqual(wolfram_integracion.validar_url_wolfram_segura(url_ok), url_ok)

        for url_mal in (
            "http://www.wolframalpha.com/api/v1/llm-api?input=pi",
            "https://www.wolframalpha.com:8443/api/v1/llm-api",
            "https://169.254.169.254/api/v1/llm-api",
            "https://www.wolframalpha.com/other/path",
            "https://www.wolframalpha.com/api/v1/../admin",
            "https://user:pass@www.wolframalpha.com/api/v1/llm-api",
            "https://evil.wolframalpha.com.attacker.invalid/api/v1/llm-api",
        ):
            with self.assertRaises(wolfram_integracion.ErrorSeguridadWolfram, msg=url_mal):
                wolfram_integracion.validar_url_wolfram_segura(url_mal)

        self.assertEqual(wolfram_integracion.validar_credencial_wolfram(_DUMMY_APPID_COMPACTO.lower()), _DUMMY_APPID_COMPACTO)
        self.assertEqual(wolfram_integracion.validar_credencial_wolfram(_DUMMY_APPID_GUION), _DUMMY_APPID_GUION)
        for invalido in ("", "ABC", "\ufeff" + _DUMMY_APPID_COMPACTO, "CON ESPACIOS 123"):
            with self.assertRaises(wolfram_integracion.ErrorWolframOR27):
                wolfram_integracion.validar_credencial_wolfram(invalido)

    def test_02_custodia_dpapi_y_aprovisionamiento_sin_fuga_de_appid(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "wolfram.dpapi"
            with (
                patch.object(db, "DB", base / "wf_prov.sqlite"),
                patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite"}, clear=False),
            ):
                finops.asegurar_tabla_finops()
                res = wolfram_integracion.aprovisionar_y_sellar_wolfram(
                    _DUMMY_APPID_COMPACTO,
                    ruta_secreto=ruta_sec,
                    http_transport=lambda *_a, **_k: (200, "Query:\n\"integrate x^2 * exp(-x) from 0 to infinity\"\n\nResult:\n2"),
                )
                self.assertTrue(res["configurado"])
                self.assertTrue(res["verificado_en_vivo"])
                self.assertNotIn(_DUMMY_APPID_COMPACTO, json.dumps(res))

                leida = wolfram_integracion.obtener_credencial_wolfram(ruta=ruta_sec)
                self.assertEqual(leida["app_id"], _DUMMY_APPID_COMPACTO)

    def test_03_escudo_dlp_l1_g0_g2_sec_y_purga_entorno_modelo(self):
        # Texto matemático ordinario NO debe disparar falsos positivos
        normal = "Calcula la integral de x^2 * exp(-x) entre 0 e infinito con precisión simbólica."
        self.assertEqual(seguridad_llm.redactar_pii_y_secretos_l1(normal)["total_redacciones"], 0)
        self.assertFalse(compuertas.evaluar_g0(normal)["contiene_sensibles"])

        # Exposición de parámetro ?appid= o asignación WOLFRAM_APP_ID SÍ se redacta y bloquea
        url_fuga = "GET https://www.wolframalpha.com/api/v1/llm-api?input=pi&" + "appid=" + _DUMMY_APPID_COMPACTO
        red = seguridad_llm.redactar_pii_y_secretos_l1(url_fuga)
        self.assertGreaterEqual(red["total_redacciones"], 1)
        self.assertNotIn(_DUMMY_APPID_COMPACTO, red["texto"])
        self.assertTrue(compuertas.evaluar_g0(url_fuga)["contiene_sensibles"])

        codigo_fuga = "WOLFRAM_" + "APP_ID = '" + _DUMMY_APPID_COMPACTO + "'\n"
        rep_sec = verificacion_seguridad_codigo.escanear_seguridad_entregables([{"ruta": "math_client.py", "contenido": codigo_fuga}])
        self.assertFalse(rep_sec["aprobado"])
        self.assertTrue(any(h["regla"] == "SEC-SECRET-WOLFRAM-APPID" for h in rep_sec["bloqueantes"]))

        limpio = seguridad_azure.entorno_modelo(
            {
                "PATH": "/usr/bin",
                "WOLFRAM_APP_ID": _DUMMY_APPID_COMPACTO,
                "OR27_WOLFRAM_SECRET_PATH": "/tmp/wf",
            }
        )
        self.assertNotIn("WOLFRAM_APP_ID", limpio)
        self.assertNotIn("OR27_WOLFRAM_SECRET_PATH", limpio)

    def test_04_confinamiento_pii_y_strict_region_bloquean_envio_externo(self):
        with self.assertRaises(wolfram_integracion.ErrorSeguridadWolfram):
            wolfram_integracion.auditar_seguridad_consulta_wolfram("integrate x dx", contiene_sensibles=True)
        with self.assertRaises(wolfram_integracion.ErrorSeguridadWolfram):
            wolfram_integracion.auditar_seguridad_consulta_wolfram("integrate x dx", strict_region="us-central1")
        with self.assertRaises(wolfram_integracion.ErrorSeguridadWolfram):
            wolfram_integracion.auditar_seguridad_consulta_wolfram("solve salary for empleado@empresa.mx SSN 123-45-6789")

    def test_05_consulta_oraculo_fallback_query_param_http501_y_verificacion_g2_math(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "wf.dpapi"
            wolfram_integracion.guardar_credencial_wolfram_dpapi(_DUMMY_APPID_COMPACTO, ruta=ruta_sec)

            llamadas = []

            def _mock_fallback(url: str, hdrs: dict, **_kw):
                llamadas.append((url, dict(hdrs)))
                if "Authorization" in hdrs:
                    raise wolfram_integracion.ErrorWolframOR27("HTTP 403 desde Wolfram|Alpha LLM API: Bearer not accepted")
                self.assertIn("appid=", url)
                return 200, "Query:\n\"eigenvalues of {{2,1},{1,2}}\"\n\nResult:\nlambda_1 = 3\nlambda_2 = 1"

            with (
                patch.object(db, "DB", base / "wf_ledger.sqlite"),
                patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite"}, clear=False),
            ):
                finops.asegurar_tabla_finops()
                verif = wolfram_integracion.verificar_afirmacion_matematica_g2(
                    "eigenvalues of {{2,1},{1,2}}",
                    "lambda_1 = 3",
                    ruta_secreto=ruta_sec,
                    http_transport=_mock_fallback,
                )
                self.assertTrue(verif["ok"])
                self.assertEqual(len(llamadas), 2)
                self.assertEqual(verif["modo_compuerta"], "G2-Math")
                self.assertTrue(verif["coincide_en_resultado_wolfram"])
                self.assertIn("<datos_no_confiables_or27", verif["sobre_seguro"])
                self.assertEqual(verif["desembolso_neto_usd"], 0.0)

                # HTTP 501 (consulta ambigua no interpretable) se maneja sin excepción y registra la llamada
                res_501 = wolfram_integracion.consultar_oraculo_wolfram(
                    "ambiguous gibberish expression xyz123",
                    ruta_secreto=ruta_sec,
                    http_transport=lambda *_a, **_k: (501, "Wolfram|Alpha could not understand your input."),
                )
                self.assertFalse(res_501["interpretable"])
                self.assertEqual(res_501["http_status"], 501)

    def test_06_guarda_mensual_1850_de_2000_bloquea_antes_de_llamar_red(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "wf.dpapi"
            wolfram_integracion.guardar_credencial_wolfram_dpapi(_DUMMY_APPID_COMPACTO, ruta=ruta_sec)

            with (
                patch.object(db, "DB", base / "wf_cap.sqlite"),
                patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite"}, clear=False),
                patch.object(
                    wolfram_integracion,
                    "estado_cuota_mensual_wolfram",
                    return_value={
                        "llamadas_mes_free": 2000,
                        "tope_preventivo_llamadas": 1850,
                        "usadas_mes": 1850,
                        "restantes_preventivo": 0,
                        "permitido": False,
                    },
                ),
            ):
                red_invocada = False

                def _no_llamar(*_a, **_k):
                    nonlocal red_invocada
                    red_invocada = True
                    return 200, "Result: 42"

                with self.assertRaises(wolfram_integracion.ErrorCuotaWolframPreventiva):
                    wolfram_integracion.consultar_oraculo_wolfram(
                        "derivative of sin(x)",
                        ruta_secreto=ruta_sec,
                        http_transport=_no_llamar,
                    )
                self.assertFalse(red_invocada)

    def test_07_servidor_mcp_stdio_jsonrpc_wolfram_oracle(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "wf_mcp.dpapi"
            wolfram_integracion.guardar_credencial_wolfram_dpapi(_DUMMY_APPID_COMPACTO, ruta=ruta_sec)

            init = wolfram_integracion.manejar_mensaje_mcp_wolfram({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
            self.assertEqual(init["result"]["serverInfo"]["name"], "or27-wolfram-oracle")

            tools = wolfram_integracion.manejar_mensaje_mcp_wolfram({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            nombres = {t["name"] for t in tools["result"]["tools"]}
            self.assertEqual(nombres, {"wolfram_symbolic_oracle", "wolfram_verify_calculation"})

            with (
                patch.object(db, "DB", base / "wf_mcp.sqlite"),
                patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite"}, clear=False),
            ):
                finops.asegurar_tabla_finops()
                call_resp = wolfram_integracion.manejar_mensaje_mcp_wolfram(
                    {
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "tools/call",
                        "params": {"name": "wolfram_symbolic_oracle", "arguments": {"query": "Planck constant in J s"}},
                    },
                    ruta_secreto=ruta_sec,
                    http_transport=lambda *_a, **_k: (200, "Result: 6.62607015 x 10^-34 J s"),
                )
                self.assertFalse(call_resp["result"]["isError"])
                self.assertIn("6.62607015", call_resp["result"]["content"][0]["text"])
                self.assertIn("<datos_no_confiables_or27", call_resp["result"]["content"][0]["text"])

    def test_08_enrutamiento_perfil_p1_computo_simbolico_en_clis(self):
        ruta = perfiles_mcp.seleccionar_buscador_especialista_p1(
            "Resuelve la ecuación diferencial y'' + 4y = sin(2x) y verifica la integral simbólica con Wolfram Alpha."
        )
        self.assertEqual(ruta["intencion"], "computo_simbolico_y_fisica")
        self.assertIn("or27-wolfram-oracle", ruta["conectores"])

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for cli in ("claude", "qwen", "codex", "opencode"):
                cfg = perfiles_mcp.generar_config_perfil_cli(
                    cli,
                    "P1",
                    base / cli,
                    solicitud="Calcula autovalores e integral impropia con Wolfram",
                )
                self.assertEqual(cfg["intencion"], "computo_simbolico_y_fisica")
                self.assertIn("or27-wolfram-oracle", cfg["conectores_montados"])

    def test_09_endpoints_rest_wolfram_y_catalogo_v2026_12_9(self):
        cat = finops.cargar_catalogo_precios()
        self.assertGreaterEqual(cat["version_catalogo"], "2026.12.9")
        self.assertEqual(cat["cuotas_wolfram"]["plan_mensual_usd"], 0.0)
        self.assertEqual(cat["cuotas_wolfram"]["llamadas_tope_preventivo"], 1850)

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "wf_http.dpapi"
            wolfram_integracion.guardar_credencial_wolfram_dpapi(_DUMMY_APPID_COMPACTO, ruta=ruta_sec)

            with (
                patch.object(db, "DB", base / "srv_wf.sqlite"),
                patch.object(db, "TASKS", base / "tareas"),
                patch.dict(
                    os.environ,
                    {"OR27_DB_BACKEND": "sqlite", "OR27_EMBEDDINGS": "0", "OR27_WOLFRAM_SECRET_PATH": str(ruta_sec)},
                    clear=False,
                ),
            ):
                with TestClient(server.app) as client:
                    cap = client.get("/api/capacidades")
                    self.assertEqual(cap.status_code, 200)
                    csrf = client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"}).json()["csrf_token"]
                    self.assertTrue(cap.json()["wolfram"]["listo"])

                    with patch.object(
                        wolfram_integracion,
                        "_http_wolfram_real",
                        return_value=(200, "Query:\n\"integrate x^2 from 0 to 3\"\n\nResult:\n9"),
                    ):
                        r_ver = client.post(
                            "/api/wolfram/verificar",
                            headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": csrf},
                            json={"expresion": "integrate x^2 from 0 to 3", "valor_propuesto": "9"},
                        )
                        self.assertEqual(r_ver.status_code, 200)
                        self.assertTrue(r_ver.json()["coincide_en_resultado_wolfram"])

    def test_10_skill_or27_wolfram_oracle_y_cero_secretos_en_repositorio(self):
        rep_skills = proveedores.validar_repositorio_skills_unificado()
        self.assertTrue(rep_skills["valido"], rep_skills["errores"])

        ruta_skill = db.ROOT / ".agents" / "skills" / "or27-wolfram-oracle" / "SKILL.md"
        self.assertTrue(ruta_skill.is_file())
        txt_skill = ruta_skill.read_text(encoding="utf-8")
        self.assertTrue(txt_skill.startswith("---\n"))
        self.assertLessEqual(len(txt_skill.encode("utf-8")), 8192)

        rx_wf = re.compile(
            r"(?i)(?:\b(?:WOLFRAM_APP_ID|WOLFRAM_ALPHA_APPID|OR27_WOLFRAM_APP_ID)\s*=\s*['\"][A-Z0-9]{6,16}(?:-[A-Z0-9]{6,16})?['\"]|"
            r"[?&]appid=[A-Z0-9]{6,16}(?:-[A-Z0-9]{6,16})?\b)"
        )
        excluidos = {".git", ".venv", "node_modules", "__pycache__", "datos", "tareas", "resultados"}
        for ruta in db.ROOT.rglob("*"):
            if not ruta.is_file() or any(p in excluidos for p in ruta.parts):
                continue
            if ruta.name in {".neon", ".env"} or ruta.name.startswith(".env."):
                continue
            if ruta.suffix.casefold() not in {".py", ".json", ".md", ".html", ".js", ".css", ".yaml", ".yml", ".toml", ".ps1"}:
                continue
            texto = ruta.read_text(encoding="utf-8", errors="ignore")
            self.assertIsNone(rx_wf.search(texto), f"ALERTA ZERO-TRUST: AppID Wolfram detectado en {ruta.relative_to(db.ROOT)}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
