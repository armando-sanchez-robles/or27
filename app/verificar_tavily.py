"""Suite offline determinista para Fase 2.7a: Integración Tavily AI Search, Extract & Remote MCP (`ADR-025`)."""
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
    tavily_integracion,
    verificacion_seguridad_codigo,
)

# Llaves sintéticas construidas en tiempo de ejecución (cero llaves reales ni coincidencias estáticas)
_DUMMY_TV_TICKET = "tv" + "ly-ticket-" + ("A1b2C3d4" * 4)
_DUMMY_TV_KEY = "tv" + "ly-dev-" + ("X9y8Z7w6" * 4)


class VerificarTavilyIntegracion(unittest.TestCase):
    def test_01_anti_ssrf_doble_endpoints_y_urls_extraccion(self):
        for url_ok in (
            "https://api.tavily.com/search",
            "https://api.tavily.com/extract",
            "https://api.tavily.com/usage",
            "https://api.tavily.com/v1/setup-tickets/redeem",
            "https://mcp.tavily.com/mcp/",
        ):
            self.assertEqual(tavily_integracion.validar_url_tavily_segura(url_ok), url_ok)

        for url_mal in (
            "http://api.tavily.com/search",
            "https://api.tavily.com:8443/search",
            "https://169.254.169.254/search",
            "https://api.tavily.com/other",
            "https://api.tavily.com/search/../admin",
            "https://user:pass@api.tavily.com/search",
            "https://evil.tavily.com.attacker.invalid/search",
        ):
            with self.assertRaises(tavily_integracion.ErrorSeguridadTavily, msg=url_mal):
                tavily_integracion.validar_url_tavily_segura(url_mal)

        self.assertEqual(
            tavily_integracion.validar_url_publica_extraccion("https://docs.python.org/3/library/asyncio.html"),
            "https://docs.python.org/3/library/asyncio.html",
        )
        for ssrf_target in (
            "http://127.0.0.1:8765/api/sesion",
            "https://169.254.169.254/computeMetadata/v1/",
            "https://localhost/admin",
            "http://10.0.0.8/secret",
            "https://metadata.google.internal/",
        ):
            with self.assertRaises(tavily_integracion.ErrorSeguridadTavily, msg=ssrf_target):
                tavily_integracion.validar_url_publica_extraccion(ssrf_target)

    def test_02_canje_setup_ticket_custodia_dpapi_y_fusion_mcp_antigravity(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "tavily.dpapi"
            ruta_mcp = base / "mcp_config.json"
            ruta_mcp.write_text(
                json.dumps({"mcpServers": {"Neon": {"serverUrl": "https://mcp.neon.tech/mcp"}, "Upstash": {"serverUrl": "https://mcp.upstash.com/mcp"}}}),
                encoding="utf-8",
            )

            def _mock_redeem(metodo: str, url: str, _hdrs: dict, _body, **_kw):
                if metodo == "POST" and url.endswith("/v1/setup-tickets/redeem"):
                    return 200, {}, json.dumps({"api_key": _DUMMY_TV_KEY}).encode("utf-8")
                if metodo == "GET" and url.endswith("/usage"):
                    return 200, {}, json.dumps({"account": {"current_plan": "Researcher", "plan_limit": 1000, "plan_usage": 2}}).encode("utf-8")
                raise AssertionError(f"Llamada inesperada: {metodo} {url}")

            res = tavily_integracion.aprovisionar_y_sellar_tavily(
                _DUMMY_TV_TICKET,
                actualizar_mcp_antigravity=True,
                ruta_mcp_config=ruta_mcp,
                ruta_secreto=ruta_sec,
                http_transport=_mock_redeem,
            )
            self.assertTrue(res["configurado"])
            self.assertTrue(res["canjeado_desde_setup_ticket"])
            self.assertEqual(res["plan_limit_credits"], 1000)
            volcado = json.dumps(res)
            self.assertNotIn(_DUMMY_TV_TICKET, volcado)
            self.assertNotIn(_DUMMY_TV_KEY, volcado)

            leida = tavily_integracion.obtener_credencial_tavily(ruta=ruta_sec)
            self.assertEqual(leida["api_key"], _DUMMY_TV_KEY)

            mcp_json = json.loads(ruta_mcp.read_text(encoding="utf-8"))
            self.assertIn("Neon", mcp_json["mcpServers"])
            self.assertIn("Upstash", mcp_json["mcpServers"])
            self.assertEqual(mcp_json["mcpServers"]["Tavily"]["serverUrl"], "https://mcp.tavily.com/mcp/")

    def test_03_escudo_dlp_l1_g0_g2_sec_y_purga_entorno_modelo(self):
        fuga = "Llave Tavily expuesta: " + _DUMMY_TV_KEY
        red = seguridad_llm.redactar_pii_y_secretos_l1(fuga)
        self.assertGreaterEqual(red["total_redacciones"], 1)
        self.assertNotIn(_DUMMY_TV_KEY, red["texto"])
        self.assertTrue(compuertas.evaluar_g0(fuga)["contiene_sensibles"])

        rep_sec = verificacion_seguridad_codigo.escanear_seguridad_entregables(
            [{"ruta": "buscador.py", "contenido": f"API_KEY = '{_DUMMY_TV_KEY}'\n"}]
        )
        self.assertFalse(rep_sec["aprobado"])
        self.assertTrue(any(h["regla"] == "SEC-SECRET-TAVILY-KEY" for h in rep_sec["bloqueantes"]))

        limpio = seguridad_azure.entorno_modelo(
            {"PATH": "/usr/bin", "TAVILY_API_KEY": _DUMMY_TV_KEY, "OR27_TAVILY_SECRET_PATH": "/tmp/tv"}
        )
        self.assertNotIn("TAVILY_API_KEY", limpio)
        self.assertNotIn("OR27_TAVILY_SECRET_PATH", limpio)

    def test_04_confinamiento_pii_y_strict_region_bloquean_busqueda_y_extract(self):
        with self.assertRaises(tavily_integracion.ErrorSeguridadTavily):
            tavily_integracion.auditar_seguridad_consulta_tavily("python asyncio", contiene_sensibles=True)
        with self.assertRaises(tavily_integracion.ErrorSeguridadTavily):
            tavily_integracion.auditar_seguridad_consulta_tavily("python asyncio", strict_region="us-central1")
        with self.assertRaises(tavily_integracion.ErrorSeguridadTavily):
            tavily_integracion.auditar_seguridad_consulta_tavily("buscar expediente de cliente@empresa.mx SSN 123-45-6789")

    def test_05_busqueda_y_extraccion_con_escudo_nonce_y_contabilidad_creditos(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "tv.dpapi"
            tavily_integracion.guardar_credencial_tavily_dpapi(_DUMMY_TV_KEY, ruta=ruta_sec)

            resp_search = {
                "answer": "Tavily es un motor de búsqueda optimizado para agentes RAG.",
                "results": [{"title": "Tavily Docs", "url": "https://docs.tavily.com/", "content": "Documentación oficial.", "score": 0.98}],
            }
            resp_ext = {"results": [{"url": "https://docs.tavily.com/", "raw_content": "# Tavily Documentation"}]}

            with (
                patch.object(db, "DB", base / "tv_finops.sqlite"),
                patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite"}, clear=False),
            ):
                finops.asegurar_tabla_finops()
                b = tavily_integracion.buscar_web_tavily(
                    "Tavily Search API documentation",
                    search_depth="advanced",
                    ruta_secreto=ruta_sec,
                    http_transport=lambda *_a, **_k: (200, {}, json.dumps(resp_search).encode("utf-8")),
                )
                self.assertTrue(b["ok"])
                self.assertEqual(b["creditos_consumidos"], 2)
                self.assertIn("<datos_no_confiables_or27", b["sobre_seguro"])

                e = tavily_integracion.extraer_urls_tavily(
                    ["https://docs.tavily.com/"],
                    ruta_secreto=ruta_sec,
                    http_transport=lambda *_a, **_k: (200, {}, json.dumps(resp_ext).encode("utf-8")),
                )
                self.assertTrue(e["ok"])
                self.assertEqual(e["creditos_consumidos"], 1)

                cuota = tavily_integracion.estado_cuota_mensual_tavily()
                self.assertEqual(cuota["creditos_usados_mes"], 3)

    def test_06_guarda_mensual_900_creditos_bloquea_antes_de_llamar_red(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta_sec = Path(tmp) / "tv_cap.dpapi"
            tavily_integracion.guardar_credencial_tavily_dpapi(_DUMMY_TV_KEY, ruta=ruta_sec)

            with patch.object(
                tavily_integracion,
                "estado_cuota_mensual_tavily",
                return_value={
                    "creditos_mes_free": 1000,
                    "tope_preventivo_creditos": 900,
                    "creditos_usados_mes": 900,
                    "creditos_restantes_preventivo": 0,
                    "permitido": False,
                },
            ):
                with self.assertRaises(tavily_integracion.ErrorCuotaTavilyPreventiva):
                    tavily_integracion.buscar_web_tavily("test query", ruta_secreto=ruta_sec)

    def test_07_montaje_tavily_remote_mcp_en_perfil_p1_clis(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "tv_p1.dpapi"
            tavily_integracion.guardar_credencial_tavily_dpapi(_DUMMY_TV_KEY, ruta=ruta_sec)
            with patch.dict(os.environ, {"OR27_TAVILY_SECRET_PATH": str(ruta_sec)}, clear=False):
                for cli in ("claude", "qwen", "codex", "opencode"):
                    cfg = perfiles_mcp.generar_config_perfil_cli(
                        cli,
                        "P1",
                        base / cli,
                        solicitud="Investiga las novedades recientes de WebAssembly Component Model 2026",
                    )
                    self.assertEqual(cfg["intencion"], "web_general")
                    self.assertIn("tavily_mcp", cfg["conectores_montados"])

    def test_08_contabilidad_finops_y_catalogo_v2026_12_93(self):
        cat = finops.cargar_catalogo_precios()
        self.assertGreaterEqual(cat["version_catalogo"], "2026.12.93")
        self.assertEqual(cat["cuotas_tavily"]["plan_mensual_usd"], 0.0)
        self.assertEqual(cat["cuotas_tavily"]["creditos_mes_tope_preventivo"], 900)

        calc = finops.calcular_costo_operacion(
            proveedor_cli="tavily-search",
            modelo="tavily-search-basic",
            familia="tavily",
            input_tokens=1,
            output_tokens=5,
        )
        self.assertEqual(calc["desembolso_neto_usd"], 0.0)
        self.assertEqual(calc["modalidad_cobertura"], "tavily_researcher_free_1000_mes")

    def test_09_endpoints_rest_tavily_estado_buscar_y_extraer(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "tv_http.dpapi"
            tavily_integracion.guardar_credencial_tavily_dpapi(_DUMMY_TV_KEY, ruta=ruta_sec)
            with (
                patch.object(db, "DB", base / "srv_tv.sqlite"),
                patch.object(db, "TASKS", base / "tareas"),
                patch.dict(
                    os.environ,
                    {"OR27_DB_BACKEND": "sqlite", "OR27_EMBEDDINGS": "0", "OR27_TAVILY_SECRET_PATH": str(ruta_sec)},
                    clear=False,
                ),
            ):
                with TestClient(server.app) as client:
                    cap = client.get("/api/capacidades")
                    self.assertEqual(cap.status_code, 200)
                    csrf = client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"}).json()["csrf_token"]
                    self.assertTrue(cap.json()["tavily"]["listo"])

                    mock_resp = {"answer": "Respuesta limpia", "results": [{"title": "Doc", "url": "https://example.org", "content": "ok", "score": 0.9}]}
                    with patch.object(
                        tavily_integracion,
                        "_http_tavily_real",
                        return_value=(200, {}, json.dumps(mock_resp).encode("utf-8")),
                    ):
                        r_b = client.post(
                            "/api/tavily/buscar",
                            headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": csrf},
                            json={"consulta": "Tavily Search API"},
                        )
                        self.assertEqual(r_b.status_code, 200)
                        self.assertEqual(r_b.json()["respuesta"], "Respuesta limpia")

    def test_10_skill_or27_tavily_search_y_cero_secretos_tvly_en_repositorio(self):
        rep_skills = proveedores.validar_repositorio_skills_unificado()
        self.assertTrue(rep_skills["valido"], rep_skills["errores"])

        ruta_skill = db.ROOT / ".agents" / "skills" / "or27-tavily-search" / "SKILL.md"
        self.assertTrue(ruta_skill.is_file())
        txt_skill = ruta_skill.read_text(encoding="utf-8")
        self.assertTrue(txt_skill.startswith("---\n"))
        self.assertLessEqual(len(txt_skill.encode("utf-8")), 8192)

        rx_tv = re.compile(r"\btvly-[A-Za-z0-9_-]{24,120}\b")
        excluidos = {".git", ".venv", "node_modules", "__pycache__", "datos", "tareas", "resultados"}
        for ruta in db.ROOT.rglob("*"):
            if not ruta.is_file() or any(p in excluidos for p in ruta.parts):
                continue
            if ruta.name in {".neon", ".env"} or ruta.name.startswith(".env."):
                continue
            if ruta.suffix.casefold() not in {".py", ".json", ".md", ".html", ".js", ".css", ".yaml", ".yml", ".toml", ".ps1"}:
                continue
            texto = ruta.read_text(encoding="utf-8", errors="ignore")
            self.assertIsNone(rx_tv.search(texto), f"ALERTA ZERO-TRUST: llave Tavily tvly- detectada en {ruta.relative_to(db.ROOT)}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
