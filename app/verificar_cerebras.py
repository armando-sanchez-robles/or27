"""Suite offline determinista para Fase 2.6b: Integración Cerebras Wafer-Scale CS-3 y Par ASIC Dual (`ADR-024`)."""
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from . import (
    cerebras_integracion,
    compuertas,
    estado as db,
    finops,
    groq_integracion,
    proveedores,
    seguridad_azure,
    seguridad_llm,
    server,
    verificacion_seguridad_codigo,
)

# Llaves sintéticas construidas en tiempo de ejecución (cero secretos reales ni coincidencias estáticas)
_DUMMY_CSK = "cs" + "k-" + ("m1n2p3q4r5" * 4) + "abcd1234"
_DUMMY_GSK = "gs" + "k_" + ("A1b2C3d4E5" * 5) + "Xy"


class VerificarCerebrasIntegracion(unittest.TestCase):
    def test_01_anti_ssrf_estricto_y_validacion_credencial_csk(self):
        for url_ok in (
            "https://api.cerebras.ai/v1/models",
            "https://api.cerebras.ai/v1/chat/completions",
        ):
            self.assertEqual(cerebras_integracion.validar_url_cerebras_segura(url_ok), url_ok)

        for url_mal in (
            "http://api.cerebras.ai/v1/models",
            "https://api.cerebras.ai:8443/v1/models",
            "https://169.254.169.254/v1/models",
            "https://api.cerebras.ai/v2/other",
            "https://api.cerebras.ai/v1/../admin",
            "https://user:pass@api.cerebras.ai/v1/models",
            "https://evil.cerebras.ai.attacker.invalid/v1/models",
        ):
            with self.assertRaises(cerebras_integracion.ErrorSeguridadCerebras, msg=url_mal):
                cerebras_integracion.validar_url_cerebras_segura(url_mal)

        self.assertEqual(cerebras_integracion.validar_credencial_cerebras(_DUMMY_CSK), _DUMMY_CSK)
        for invalida in ("", "sk-123456", "\ufeff" + _DUMMY_CSK, "csk-corta"):
            with self.assertRaises(cerebras_integracion.ErrorCerebrasOR27):
                cerebras_integracion.validar_credencial_cerebras(invalida)

    def test_02_custodia_dpapi_y_aprovisionamiento_modelos_cs3(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta_sec = Path(tmp) / "cerebras.dpapi"
            payload = {"data": [{"id": "gpt-oss-120b"}, {"id": "qwen-3.8-27b"}, {"id": "inkling-2-small"}]}
            res = cerebras_integracion.aprovisionar_y_sellar_cerebras(
                _DUMMY_CSK,
                ruta_secreto=ruta_sec,
                http_transport=lambda *_a, **_k: (200, {}, json.dumps(payload).encode("utf-8")),
            )
            self.assertTrue(res["configurado"])
            self.assertEqual(res["total_modelos_activos"], 3)
            self.assertNotIn(_DUMMY_CSK, json.dumps(res))

            leida = cerebras_integracion.obtener_credencial_cerebras(ruta=ruta_sec)
            self.assertEqual(leida["api_key"], _DUMMY_CSK)

    def test_03_escudo_dlp_l1_g0_g2_sec_y_purga_entorno_modelo(self):
        fuga = "Llave Cerebras expuesta: " + _DUMMY_CSK
        red = seguridad_llm.redactar_pii_y_secretos_l1(fuga)
        self.assertGreaterEqual(red["total_redacciones"], 1)
        self.assertNotIn(_DUMMY_CSK, red["texto"])
        self.assertTrue(compuertas.evaluar_g0(fuga)["contiene_sensibles"])

        rep_sec = verificacion_seguridad_codigo.escanear_seguridad_entregables(
            [{"ruta": "cs3_client.py", "contenido": f"TOKEN = '{_DUMMY_CSK}'\n"}]
        )
        self.assertFalse(rep_sec["aprobado"])
        self.assertTrue(any(h["regla"] == "SEC-SECRET-CEREBRAS-KEY" for h in rep_sec["bloqueantes"]))

        limpio = seguridad_azure.entorno_modelo(
            {"PATH": "/usr/bin", "CEREBRAS_API_KEY": _DUMMY_CSK, "OR27_CEREBRAS_SECRET_PATH": "/tmp/c"}
        )
        self.assertNotIn("CEREBRAS_API_KEY", limpio)
        self.assertNotIn("OR27_CEREBRAS_SECRET_PATH", limpio)

    def test_04_confinamiento_pii_strict_region_y_disciplina_ventana_free(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta_sec = Path(tmp) / "cb.dpapi"
            cerebras_integracion.guardar_credencial_cerebras_dpapi(_DUMMY_CSK, ruta=ruta_sec)

            with self.assertRaises(cerebras_integracion.ErrorSeguridadCerebras):
                cerebras_integracion.ejecutar_inferencia_cerebras_cs3("sys", "dato", contiene_sensibles=True, ruta_secreto=ruta_sec)
            with self.assertRaises(cerebras_integracion.ErrorSeguridadCerebras):
                cerebras_integracion.ejecutar_inferencia_cerebras_cs3("sys", "dato", strict_region="us-central1", ruta_secreto=ruta_sec)
            with self.assertRaises(cerebras_integracion.ErrorSeguridadCerebras):
                cerebras_integracion.ejecutar_inferencia_cerebras_cs3("sys", "Correo privado paciente@hospital.mx", ruta_secreto=ruta_sec)
            with self.assertRaises(ValueError):
                cerebras_integracion.ejecutar_inferencia_cerebras_cs3("sys", "A" * 21000, ruta_secreto=ruta_sec)

    def test_05_inferencia_cs3_telemetria_velocidad_y_ledger_focus_cero_costo(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "cb.dpapi"
            cerebras_integracion.guardar_credencial_cerebras_dpapi(_DUMMY_CSK, ruta=ruta_sec)

            payload_resp = {
                "choices": [{"message": {"content": '{"clasificacion":"ALTA_PRIORIDAD"}'}}],
                "usage": {"prompt_tokens": 50, "completion_tokens": 24},
                "time_info": {"completion_time": 0.01},
            }
            with (
                patch.object(db, "DB", base / "cb_finops.sqlite"),
                patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite"}, clear=False),
            ):
                finops.asegurar_tabla_finops()
                res = cerebras_integracion.ejecutar_inferencia_cerebras_cs3(
                    "Clasifica en JSON.",
                    "Incidente crítico en balanceador.",
                    modelo="qwen-3.8-27b",
                    forzar_json=True,
                    ruta_secreto=ruta_sec,
                    http_transport=lambda *_a, **_k: (
                        200,
                        {"x-ratelimit-remaining-tokens-day": "999926"},
                        json.dumps(payload_resp).encode("utf-8"),
                    ),
                )
                self.assertTrue(res["ok"])
                self.assertEqual(res["tokens_por_segundo_cs3"], 2400.0)
                self.assertEqual(res["remaining_tokens_day_remoto"], 999926)
                self.assertEqual(res["desembolso_neto_usd"], 0.0)

                cuota = cerebras_integracion.resumen_cuota_diaria_cerebras()
                self.assertEqual(cuota["tokens_usados_hoy"], 74)

    def test_06_guarda_diaria_900k_tokens_bloquea_antes_de_llamar_red(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta_sec = Path(tmp) / "cb_cap.dpapi"
            cerebras_integracion.guardar_credencial_cerebras_dpapi(_DUMMY_CSK, ruta=ruta_sec)

            with patch.object(
                cerebras_integracion,
                "resumen_cuota_diaria_cerebras",
                return_value={
                    "tokens_usados_hoy": 899900,
                    "tope_preventivo_tokens_dia": 900000,
                    "limite_free_tokens_dia": 1000000,
                    "restantes_preventivo_tokens": 100,
                    "peticiones_usadas_hoy": 100,
                    "tope_preventivo_req_dia": 12500,
                    "limite_free_req_dia": 14400,
                    "permitido": True,
                },
            ):
                llamado = False

                def _no_llamar(*_a, **_k):
                    nonlocal llamado
                    llamado = True
                    return 200, {}, b"{}"

                with self.assertRaises(cerebras_integracion.ErrorCuotaCerebrasPreventiva):
                    cerebras_integracion.ejecutar_inferencia_cerebras_cs3(
                        "sys",
                        "consulta",
                        max_tokens=512,
                        ruta_secreto=ruta_sec,
                        http_transport=_no_llamar,
                    )
                self.assertFalse(llamado)

    def test_07_arbitraje_asic_dual_failover_automatico_cerebras_a_groq_lpu(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_cb = base / "cb.dpapi"
            ruta_gq = base / "gq.dpapi"
            cerebras_integracion.guardar_credencial_cerebras_dpapi(_DUMMY_CSK, ruta=ruta_cb)
            groq_integracion.guardar_credencial_groq_dpapi(_DUMMY_GSK, ruta=ruta_gq)

            resp_groq = {
                "choices": [{"message": {"content": '{"origen":"groq_backup"}'}}],
                "usage": {"prompt_tokens": 30, "completion_tokens": 12, "completion_time": 0.012},
            }
            with (
                patch.object(db, "DB", base / "dual.sqlite"),
                patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite"}, clear=False),
                patch.object(
                    cerebras_integracion,
                    "_http_cerebras_real",
                    side_effect=cerebras_integracion.ErrorCerebrasOR27("HTTP 503 CS-3 saturado"),
                ),
                patch.object(
                    groq_integracion,
                    "_http_groq_real",
                    return_value=(200, {}, json.dumps(resp_groq).encode("utf-8")),
                ),
            ):
                finops.asegurar_tabla_finops()
                res_dual = cerebras_integracion.ejecutar_subtarea_asic_dual(
                    "Extrae JSON.",
                    "Prueba failover dual",
                    nivel="120b",
                    forzar_json=True,
                    ruta_secreto_cerebras_override=ruta_cb,
                    ruta_secreto_groq_override=ruta_gq,
                )
                self.assertTrue(res_dual["ok"])
                self.assertTrue(res_dual["failover_aplicado"])
                self.assertEqual(res_dual["ruta_asic"], "respaldo_groq_lpu")
                self.assertEqual(res_dual["modelo"], "openai/gpt-oss-120b")

    def test_08_contabilidad_finops_y_catalogo_v2026_12_92(self):
        cat = finops.cargar_catalogo_precios()
        self.assertGreaterEqual(cat["version_catalogo"], "2026.12.92")
        self.assertEqual(cat["cuotas_cerebras"]["plan_mensual_usd"], 0.0)
        self.assertEqual(cat["cuotas_cerebras"]["tokens_dia_free"], 1000000)

        calc = finops.calcular_costo_operacion(
            proveedor_cli="cerebras-cs3",
            modelo="gpt-oss-120b",
            familia="cerebras_cs3",
            input_tokens=500,
            output_tokens=200,
        )
        self.assertEqual(calc["desembolso_neto_usd"], 0.0)
        self.assertEqual(calc["modalidad_cobertura"], "cerebras_cs3_free_1m_dia")

    def test_09_endpoints_rest_cerebras_estado_inferencia_y_asic_dual(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_cb = base / "cb_http.dpapi"
            cerebras_integracion.guardar_credencial_cerebras_dpapi(
                _DUMMY_CSK,
                modelos_verificados=["gpt-oss-120b", "qwen-3.8-27b", "inkling-2-small"],
                ruta=ruta_cb,
            )
            with (
                patch.object(db, "DB", base / "srv_cb.sqlite"),
                patch.object(db, "TASKS", base / "tareas"),
                patch.dict(
                    os.environ,
                    {"OR27_DB_BACKEND": "sqlite", "OR27_EMBEDDINGS": "0", "OR27_CEREBRAS_SECRET_PATH": str(ruta_cb)},
                    clear=False,
                ),
            ):
                with TestClient(server.app) as client:
                    cap = client.get("/api/capacidades")
                    self.assertEqual(cap.status_code, 200)
                    csrf = client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"}).json()["csrf_token"]
                    self.assertTrue(cap.json()["cerebras"]["listo"])

                    mock_resp = {
                        "choices": [{"message": {"content": '{"ok":true}'}}],
                        "usage": {"prompt_tokens": 15, "completion_tokens": 6},
                        "time_info": {"completion_time": 0.003},
                    }
                    with patch.object(
                        cerebras_integracion,
                        "_http_cerebras_real",
                        return_value=(200, {}, json.dumps(mock_resp).encode("utf-8")),
                    ):
                        r_inf = client.post(
                            "/api/cerebras/inferencia",
                            headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": csrf},
                            json={"entrada_usuario": "Ping JSON", "modelo": "inkling-2-small", "forzar_json": True},
                        )
                        self.assertEqual(r_inf.status_code, 200)
                        self.assertEqual(r_inf.json()["tokens_por_segundo_cs3"], 2000.0)

    def test_10_skill_or27_cerebras_cs3_y_cero_secretos_csk_en_repositorio(self):
        rep_skills = proveedores.validar_repositorio_skills_unificado()
        self.assertTrue(rep_skills["valido"], rep_skills["errores"])

        ruta_skill = db.ROOT / ".agents" / "skills" / "or27-cerebras-cs3" / "SKILL.md"
        self.assertTrue(ruta_skill.is_file())
        txt_skill = ruta_skill.read_text(encoding="utf-8")
        self.assertTrue(txt_skill.startswith("---\n"))
        self.assertLessEqual(len(txt_skill.encode("utf-8")), 8192)

        rx_csk = re.compile(r"\bcsk-[A-Za-z0-9]{36,80}\b")
        excluidos = {".git", ".venv", "node_modules", "__pycache__", "datos", "tareas", "resultados"}
        for ruta in db.ROOT.rglob("*"):
            if not ruta.is_file() or any(p in excluidos for p in ruta.parts):
                continue
            if ruta.name in {".neon", ".env"} or ruta.name.startswith(".env."):
                continue
            if ruta.suffix.casefold() not in {".py", ".json", ".md", ".html", ".js", ".css", ".yaml", ".yml", ".toml", ".ps1"}:
                continue
            texto = ruta.read_text(encoding="utf-8", errors="ignore")
            self.assertIsNone(rx_csk.search(texto), f"ALERTA ZERO-TRUST: llave Cerebras csk- detectada en {ruta.relative_to(db.ROOT)}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
