"""Suite offline determinista para Fase 2.7b: Integración Cohere Cross-Encoder Rerank (`ADR-026`)."""
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from . import (
    cohere_integracion,
    compuertas,
    estado as db,
    finops,
    memoria,
    seguridad_azure,
    seguridad_llm,
    server,
    tavily_integracion,
    verificacion_seguridad_codigo,
)

# Llaves sintéticas construidas en tiempo de ejecución (cero llaves reales ni coincidencias estáticas)
_DUMMY_CO_KEY = "coTrial" + ("A9b8C7d6" * 4) + "Zz12"
_DUMMY_TV_KEY = "tv" + "ly-dev-" + ("X9y8Z7w6" * 4)


class VerificarCohereIntegracion(unittest.TestCase):
    def test_01_anti_ssrf_estricto_api_cohere(self):
        for url_ok in (
            "https://api.cohere.com/v2/rerank",
            "https://api.cohere.com/v1/rerank",
            "https://api.cohere.com/v1/models?endpoint=rerank",
            "https://api.cohere.ai/v2/rerank",
        ):
            self.assertEqual(cohere_integracion.validar_url_cohere_segura(url_ok), url_ok)

        for url_mal in (
            "http://api.cohere.com/v2/rerank",
            "https://api.cohere.com:8443/v2/rerank",
            "https://169.254.169.254/v2/rerank",
            "https://api.cohere.com/v2/chat",
            "https://api.cohere.com/v2/rerank/../chat",
            "https://user:pass@api.cohere.com/v2/rerank",
            "https://evil.cohere.com.attacker.invalid/v2/rerank",
        ):
            with self.assertRaises(cohere_integracion.ErrorSeguridadCohere, msg=url_mal):
                cohere_integracion.validar_url_cohere_segura(url_mal)

    def test_02_custodia_dpapi_redaccion_contextual_sin_falso_positivo_sha1_y_purga_entorno(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta_sec = Path(tmp) / "cohere.dpapi"

            def _mock_models(metodo: str, url: str, _hdrs: dict, _body, **_kw):
                self.assertEqual(metodo, "GET")
                self.assertIn("/v1/models", url)
                return 200, {}, json.dumps(
                    {"models": [{"name": "rerank-v5.0-pro"}, {"name": "rerank-v5.0-fast"}, {"name": "rerank-v3.5"}]}
                ).encode("utf-8")

            sellado = cohere_integracion.aprovisionar_y_sellar_cohere(
                _DUMMY_CO_KEY,
                ruta_secreto=ruta_sec,
                http_transport=_mock_models,
            )
            self.assertTrue(sellado["configurado"])
            self.assertTrue(sellado["verificado_en_vivo"])
            self.assertEqual(sellado["total_modelos_rerank"], 3)
            self.assertNotIn(_DUMMY_CO_KEY, json.dumps(sellado))

            rec = cohere_integracion.obtener_credencial_cohere(ruta=ruta_sec)
            self.assertEqual(rec["api_key"], _DUMMY_CO_KEY)
            self.assertEqual(cohere_integracion.estado_cohere(ruta_secreto=ruta_sec)["modelo_titular"], "rerank-v5.0-pro")

        # Redacción contextual detecta COHERE_API_KEY=... sin disparar falso positivo sobre SHA-1 de Git (40 hex)
        git_sha = "75ca7c7a0123456789abcdef0123456789abcdef"
        self.assertFalse(compuertas.evaluar_g0(f"Revisa el commit {git_sha} del repositorio")["contiene_sensibles"])
        self.assertEqual(seguridad_llm.redactar_pii_y_secretos_l1(f"Commit {git_sha}")["total_redacciones"], 0)

        fuga = f'COHERE_API_KEY="{_DUMMY_CO_KEY}"'
        self.assertTrue(compuertas.evaluar_g0(f"Configura {fuga}")["contiene_sensibles"])
        red = seguridad_llm.redactar_pii_y_secretos_l1(f"Llave {fuga}")
        self.assertGreaterEqual(red["total_redacciones"], 1)
        self.assertNotIn(_DUMMY_CO_KEY, red["texto"])

        sast = verificacion_seguridad_codigo.escanear_seguridad_entregables([{"ruta": "cfg.py", "contenido": f"{fuga}\n"}])
        self.assertFalse(sast["aprobado"])
        self.assertTrue(any(h["regla"] == "SEC-SECRET-COHERE-KEY" for h in sast["bloqueantes"]))

        limpio = seguridad_azure.entorno_modelo(
            base={"COHERE_API_KEY": _DUMMY_CO_KEY, "CO_API_KEY": _DUMMY_CO_KEY, "OR27_COHERE_SECRET_PATH": "/tmp/x", "PATH": "/usr/bin"}
        )
        self.assertNotIn("COHERE_API_KEY", limpio)
        self.assertNotIn("CO_API_KEY", limpio)
        self.assertNotIn("OR27_COHERE_SECRET_PATH", limpio)

    def test_03_confinamiento_pii_y_strict_region(self):
        with self.assertRaises(cohere_integracion.ErrorSeguridadCohere):
            cohere_integracion.reordenar_documentos_cohere("arquitectura", ["doc 1"], contiene_sensibles=True)
        with self.assertRaises(cohere_integracion.ErrorSeguridadCohere):
            cohere_integracion.reordenar_documentos_cohere("arquitectura", ["doc 1"], strict_region="us-central1")
        with self.assertRaises(cohere_integracion.ErrorSeguridadCohere):
            cohere_integracion.reordenar_documentos_cohere("consulta limpia", ["contacto cliente@empresa.mx"])

    def test_04_rerank_cross_encoder_y_contabilidad_finops_cero_usd(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "cohere.dpapi"
            cohere_integracion.guardar_credencial_cohere_dpapi(_DUMMY_CO_KEY, ruta=ruta_sec)

            def _mock_rerank(metodo: str, url: str, hdrs: dict, body: bytes, **_kw):
                self.assertEqual(metodo, "POST")
                self.assertEqual(url, "https://api.cohere.com/v2/rerank")
                self.assertEqual(hdrs["Authorization"], f"Bearer {_DUMMY_CO_KEY}")
                datos_in = json.loads(body.decode("utf-8"))
                self.assertEqual(datos_in["model"], "rerank-v5.0-pro")
                return 200, {}, json.dumps(
                    {
                        "results": [
                            {"index": 2, "relevance_score": 0.9941},
                            {"index": 0, "relevance_score": 0.1423},
                        ]
                    }
                ).encode("utf-8")

            with patch.object(db, "DB", base / "or27.sqlite"):
                res = cohere_integracion.reordenar_documentos_cohere(
                    "¿Cuál es el tope preventivo de Deepgram en OR27?",
                    [
                        "Receta de cocina tradicional mexicana.",
                        "Manual de estilos CSS para botones.",
                        "ADR-021: Deepgram Nova-3 opera con bolsa de $200 USD y tope preventivo duro en $190.00 USD.",
                    ],
                    top_n=2,
                    ruta_secreto=ruta_sec,
                    http_transport=_mock_rerank,
                )
                self.assertTrue(res["ok"])
                self.assertEqual(res["desembolso_neto_usd"], 0.0)
                self.assertEqual(res["resultados"][0]["index_original"], 2)
                self.assertGreater(res["resultados"][0]["relevance_score"], 0.99)
                cuota = cohere_integracion.estado_cuota_mensual_cohere()
                self.assertEqual(cuota["llamadas_usadas_mes"], 1)

    def test_05_guarda_mensual_preventiva_900_de_1000(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "cohere.dpapi"
            cohere_integracion.guardar_credencial_cohere_dpapi(_DUMMY_CO_KEY, ruta=ruta_sec)
            with patch.object(
                cohere_integracion,
                "estado_cuota_mensual_cohere",
                return_value={
                    "llamadas_mes_free": 1000,
                    "tope_preventivo_llamadas": 900,
                    "llamadas_usadas_mes": 900,
                    "llamadas_restantes_preventivo": 0,
                    "permitido": False,
                },
            ):
                with self.assertRaises(cohere_integracion.ErrorCuotaCoherePreventiva):
                    cohere_integracion.reordenar_documentos_cohere("arquitectura cloud", ["doc limpio"], ruta_secreto=ruta_sec)

    def test_06_integracion_etapa_l3_sobre_memoria_hibrida_y_degradacion_limpia(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "cohere.dpapi"
            cohere_integracion.guardar_credencial_cohere_dpapi(_DUMMY_CO_KEY, ruta=ruta_sec)
            candidatos = [
                {"ruta": "docs/ruido.md", "texto": "Notas generales de interfaz.", "origen": "fts5", "linea_inicio": 1, "linea_fin": 5, "sha256": "a1", "turno": 1},
                {"ruta": "app/finops.py", "texto": "Modo predeterminado simulacion_paralela para proteger Google AI Ultra 20x.", "origen": "hibrido", "linea_inicio": 10, "linea_fin": 30, "sha256": "b2", "turno": 2},
            ]

            def _mock_rk(_m, _u, _h, _b, **_kw):
                return 200, {}, json.dumps({"results": [{"index": 1, "relevance_score": 0.988}, {"index": 0, "relevance_score": 0.05}]}).encode("utf-8")

            with patch.object(db, "DB", base / "or27.sqlite"):
                reord = memoria.reordenar_fragmentos_con_cohere(
                    "modo finops simulacion paralela ultra",
                    candidatos,
                    limite=2,
                    ruta_secreto=ruta_sec,
                    http_transport=_mock_rk,
                )
                self.assertEqual(reord[0]["ruta"], "app/finops.py")
                self.assertIn("cohere_rerank", reord[0]["origen"])
                self.assertAlmostEqual(reord[0]["rerank_score"], 0.988, places=3)

                # Si contiene_sensibles=True, degrada en silencio al orden RRF local sin tocar red
                sin_red = memoria.reordenar_fragmentos_con_cohere(
                    "modo finops",
                    candidatos,
                    limite=2,
                    contiene_sensibles=True,
                    ruta_secreto=ruta_sec,
                )
                self.assertEqual(sin_red[0]["ruta"], "docs/ruido.md")

    def test_07_composicion_tavily_search_mas_cohere_rerank(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_tv = base / "tavily.dpapi"
            ruta_co = base / "cohere.dpapi"
            tavily_integracion.guardar_credencial_tavily_dpapi(_DUMMY_TV_KEY, ruta=ruta_tv)
            cohere_integracion.guardar_credencial_cohere_dpapi(_DUMMY_CO_KEY, ruta=ruta_co)

            def _mock_tv(_m, _u, _h, _b, **_kw):
                return 200, {}, json.dumps(
                    {
                        "answer": "Síntesis.",
                        "results": [
                            {"title": "Resultado genérico", "url": "https://example.org/1", "content": "Introducción general.", "score": 0.81},
                            {"title": "Especificación exacta", "url": "https://example.org/2", "content": "Detalle técnico exacto de Cloud Run.", "score": 0.79},
                        ],
                    }
                ).encode("utf-8")

            def _mock_co(_m, _u, _h, _b, **_kw):
                return 200, {}, json.dumps({"results": [{"index": 1, "relevance_score": 0.995}, {"index": 0, "relevance_score": 0.21}]}).encode("utf-8")

            with patch.object(db, "DB", base / "or27.sqlite"):
                out = tavily_integracion.buscar_web_tavily(
                    "especificación Cloud Run",
                    rerank_cohere=True,
                    ruta_secreto=ruta_tv,
                    ruta_secreto_cohere=ruta_co,
                    http_transport=_mock_tv,
                    http_transport_cohere=_mock_co,
                )
                self.assertTrue(out["rerank_cohere_aplicado"])
                self.assertEqual(out["resultados"][0]["url"], "https://example.org/2")
                self.assertEqual(out["resultados"][0]["rerank_score"], 0.995)

    def test_08_finops_catalogo_v2026_12_94_y_panel(self):
        cat = finops.cargar_catalogo_precios()
        self.assertGreaterEqual(cat["version_catalogo"], "2026.12.94")
        self.assertIn("cuotas_cohere", cat)
        self.assertEqual(cat["cuotas_cohere"]["llamadas_tope_preventivo"], 900)

        calc = finops.calcular_costo_operacion(
            proveedor_cli="cohere-rerank",
            modelo="rerank-v5.0-pro",
            familia="cohere",
            input_tokens=320,
            output_tokens=5,
        )
        self.assertEqual(calc["desembolso_neto_usd"], 0.0)
        self.assertEqual(calc["modalidad_cobertura"], "cohere_trial_free_1000_mes")

        panel = finops.estado_suscripciones_y_guardas(filas_mes=[])
        self.assertIn("cohere_rerank", panel["guardas"])

    def test_09_endpoints_fastapi_cohere_con_csrf(self):
        client = TestClient(server.app)
        ses = client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"})
        self.assertEqual(ses.status_code, 200)
        token = ses.json()["csrf_token"]
        hdrs = {"Sec-Fetch-Site": "same-origin", server.CSRF_HEADER: token}

        est = client.get("/api/cohere/estado")
        self.assertEqual(est.status_code, 200)
        self.assertEqual(est.json()["proveedor"], "cohere_rerank")

        cap = client.get("/api/capacidades")
        self.assertEqual(cap.status_code, 200)
        self.assertIn("cohere", cap.json())

        pii_res = client.post(
            "/api/cohere/rerank",
            headers=hdrs,
            json={"consulta": "buscar", "documentos": ["correo privado ana@empresa.mx"]},
        )
        self.assertEqual(pii_res.status_code, 403)

    def test_10_skill_compartido_y_cero_secretos_cohere_en_repo(self):
        raiz = Path(__file__).resolve().parent.parent
        skill = raiz / ".agents" / "skills" / "or27-cohere-rerank" / "SKILL.md"
        self.assertTrue(skill.is_file())
        self.assertIn("rerank-v5.0-pro", skill.read_text(encoding="utf-8"))

        patron_fuga = re.compile(r"(?i)\b(?:COHERE_API_KEY|CO_API_KEY|OR27_COHERE_API_KEY)\s*[:=]\s*['\"][A-Za-z0-9_-]{32,128}['\"]")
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
                self.assertIsNone(patron_fuga.search(texto), f"Posible llave Cohere expuesta en {arch}")


if __name__ == "__main__":
    unittest.main()
