"""Suite offline determinista para Fase 2.9: Integración NVIDIA NIM Developer (`ADR-029`)."""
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
    nvidia_nim_integracion,
    perfiles_mcp,
    proveedores,
    seguridad_azure,
    seguridad_llm,
    server,
    verificacion_seguridad_codigo,
)

# Llave sintética construida en tiempo de ejecución (cero llaves reales ni coincidencias estáticas)
_DUMMY_NVAPI = "nv" + "api-" + ("K9m8N7p6Q5r4" * 4)


class VerificarNvidiaNimIntegracion(unittest.TestCase):
    def test_01_anti_ssrf_estricto_dominios_nvidia(self):
        for url_ok in (
            "https://integrate.api.nvidia.com/v1/models",
            "https://integrate.api.nvidia.com/v1/chat/completions",
            "https://integrate.api.nvidia.com/v1/embeddings",
            "https://optimize.api.nvidia.com/v2/nvidia/cuopt/routes",
            "https://health.api.nvidia.com/v1/biology/nvidia/esmfold",
        ):
            self.assertEqual(nvidia_nim_integracion.validar_url_nvidia_nim_segura(url_ok), url_ok)

        for url_mal in (
            "http://integrate.api.nvidia.com/v1/models",
            "https://integrate.api.nvidia.com:8443/v1/models",
            "https://169.254.169.254/v1/models",
            "https://integrate.api.nvidia.com/v1/secret",
            "https://integrate.api.nvidia.com/v1/models/../secret",
            "https://user:pass@integrate.api.nvidia.com/v1/models",
            "https://evil.nvidia.com.attacker.invalid/v1/models",
        ):
            with self.assertRaises(nvidia_nim_integracion.ErrorSeguridadNvidiaNim, msg=url_mal):
                nvidia_nim_integracion.validar_url_nvidia_nim_segura(url_mal)

    def test_02_custodia_dpapi_escudo_dlp_l1_g0_g2_sec_y_purga_entorno(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta_sec = Path(tmp) / "nvidia.dpapi"

            def _mock_models(metodo: str, url: str, _hdrs: dict, _body, **_kw):
                self.assertEqual(metodo, "GET")
                self.assertTrue(url.endswith("/v1/models"))
                return 200, {}, json.dumps(
                    {
                        "data": [
                            {"id": "nvidia/nemotron-3.5-lightning-30b-a3b"},
                            {"id": "nvidia/nemotron-3.5-super-vl-120b-a12b"},
                            {"id": "poolside/laguna-xs-2.1"},
                        ]
                    }
                ).encode("utf-8")

            sellado = nvidia_nim_integracion.aprovisionar_y_sellar_nvidia_nim(
                _DUMMY_NVAPI,
                ruta_secreto=ruta_sec,
                http_transport=_mock_models,
            )
            self.assertTrue(sellado["configurado"])
            self.assertTrue(sellado["verificado_en_vivo"])
            self.assertEqual(sellado["total_modelos_catalogo"], 3)
            self.assertNotIn(_DUMMY_NVAPI, json.dumps(sellado))

            rec = nvidia_nim_integracion.obtener_credencial_nvidia_nim(ruta=ruta_sec)
            self.assertEqual(rec["api_key"], _DUMMY_NVAPI)

        fuga = f"Llave NVIDIA NIM expuesta: {_DUMMY_NVAPI}"
        self.assertTrue(compuertas.evaluar_g0(fuga)["contiene_sensibles"])
        red = seguridad_llm.redactar_pii_y_secretos_l1(fuga)
        self.assertGreaterEqual(red["total_redacciones"], 1)
        self.assertNotIn(_DUMMY_NVAPI, red["texto"])

        sast = verificacion_seguridad_codigo.escanear_seguridad_entregables(
            [{"ruta": "nim_cfg.py", "contenido": f"NVIDIA_API_KEY = '{_DUMMY_NVAPI}'\n"}]
        )
        self.assertFalse(sast["aprobado"])
        self.assertTrue(any(h["regla"] == "SEC-SECRET-NVIDIA-NIM-KEY" for h in sast["bloqueantes"]))

        limpio = seguridad_azure.entorno_modelo(
            base={"NVIDIA_API_KEY": _DUMMY_NVAPI, "NGC_API_KEY": _DUMMY_NVAPI, "OR27_NVIDIA_NIM_SECRET_PATH": "/tmp/nv", "PATH": "/usr/bin"}
        )
        self.assertNotIn("NVIDIA_API_KEY", limpio)
        self.assertNotIn("NGC_API_KEY", limpio)
        self.assertNotIn("OR27_NVIDIA_NIM_SECRET_PATH", limpio)

    def test_03_confinamiento_pii_y_strict_region(self):
        with self.assertRaises(nvidia_nim_integracion.ErrorSeguridadNvidiaNim):
            nvidia_nim_integracion.ejecutar_nim_especializado("hola", contiene_sensibles=True)
        with self.assertRaises(nvidia_nim_integracion.ErrorSeguridadNvidiaNim):
            nvidia_nim_integracion.ejecutar_nim_especializado("hola", strict_region="us-central1")
        with self.assertRaises(nvidia_nim_integracion.ErrorSeguridadNvidiaNim):
            nvidia_nim_integracion.ejecutar_nim_especializado("procesa el correo cliente@empresa.mx")

    def test_04_inferencia_nim_con_failover_automatico_ante_funcion_degradada(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "nvidia.dpapi"
            nvidia_nim_integracion.guardar_credencial_nvidia_nim_dpapi(_DUMMY_NVAPI, ruta=ruta_sec)

            llamadas = []

            def _mock_failover(metodo: str, _url: str, _hdrs: dict, body: bytes, **_kw):
                payload = json.loads(body.decode("utf-8"))
                mod = payload["model"]
                llamadas.append(mod)
                self.assertGreaterEqual(payload["max_tokens"], 512)
                if mod == "nvidia/ising-calibration-1.5-31b":
                    raise nvidia_nim_integracion.ErrorNvidiaNimOR27("HTTP 400: DEGRADED function cannot be invoked")
                return 200, {}, json.dumps(
                    {
                        "choices": [{"message": {"content": "Solución óptima verificada en GPU NIM."}}],
                        "usage": {"prompt_tokens": 28, "completion_tokens": 12},
                    }
                ).encode("utf-8")

            with patch.object(db, "DB", base / "or27.sqlite"):
                res = nvidia_nim_integracion.ejecutar_nim_especializado(
                    "Verifica invariante de grafo acíclico.",
                    modelo="nvidia/ising-calibration-1.5-31b",
                    max_tokens=64,
                    permitir_failover=True,
                    ruta_secreto=ruta_sec,
                    http_transport=_mock_failover,
                )
                self.assertTrue(res["ok"])
                self.assertTrue(res["failover_utilizado"])
                self.assertEqual(res["modelo"], "nvidia/nemotron-3.5-lightning-30b-a3b")
                self.assertEqual(len(llamadas), 2)

    def test_05_solver_vrp_cuopt_remoto_y_respaldo_exacto_held_karp_y_capacitado(self):
        # Matriz 4x4 simétrica cuyo tour óptimo exacto 0->1->3->2->0 cuesta 10 + 15 + 20 + 12 = 57
        matriz = [
            [0.0, 10.0, 12.0, 35.0],
            [10.0, 0.0, 30.0, 15.0],
            [12.0, 30.0, 0.0, 20.0],
            [35.0, 15.0, 20.0, 0.0],
        ]
        # 1) Si cuOpt serverless devuelve 404, Held-Karp exacto DP resuelve a costo óptimo 57.0
        def _mock_404(*_a, **_kw):
            raise nvidia_nim_integracion.ErrorNvidiaNimOR27("HTTP 404 Not Found")

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "nvidia.dpapi"
            nvidia_nim_integracion.guardar_credencial_nvidia_nim_dpapi(_DUMMY_NVAPI, ruta=ruta_sec)
            with patch.object(db, "DB", base / "or27.sqlite"):
                sol_hk = nvidia_nim_integracion.resolver_ruteo_vrp_nim(
                    matriz,
                    ruta_secreto=ruta_sec,
                    http_transport=_mock_404,
                )
                self.assertEqual(sol_hk["motor"], "held_karp_exacto_dp")
                self.assertEqual(sol_hk["costo_total"], 57.0)
                self.assertEqual(sol_hk["rutas"][0][0], 0)
                self.assertEqual(sol_hk["rutas"][0][-1], 0)

                # 2) VRP capacitado con demandas [6, 6, 6] y capacidad 12 -> exige al menos 2 vehículos
                sol_cvrp = nvidia_nim_integracion.resolver_ruteo_vrp_nim(
                    matriz,
                    demandas=[6.0, 6.0, 6.0],
                    capacidad_vehiculo=12.0,
                    intentar_cuopt_remoto=False,
                )
                self.assertEqual(sol_cvrp["motor"], "vrp_capacitado_2opt")
                self.assertEqual(len(sol_cvrp["rutas"]), 2)

                # 3) Si cuOpt remoto responde 200, usa cuOpt GPU directamente
                def _mock_cuopt_200(*_a, **_kw):
                    return 200, {}, json.dumps(
                        {"response": {"solver_response": {"solution_cost": 57.0, "vehicle_data": {"0": {"route": [0, 1, 3, 2, 0]}}}}}
                    ).encode("utf-8")

                sol_cu = nvidia_nim_integracion.resolver_ruteo_vrp_nim(
                    matriz,
                    ruta_secreto=ruta_sec,
                    http_transport=_mock_cuopt_200,
                )
                self.assertEqual(sol_cu["motor"], "cuopt_v2_remoto")
                self.assertEqual(sol_cu["costo_total"], 57.0)

    def test_06_guarda_mensual_preventiva_900_de_1000(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta_sec = Path(tmp) / "nvidia.dpapi"
            nvidia_nim_integracion.guardar_credencial_nvidia_nim_dpapi(_DUMMY_NVAPI, ruta=ruta_sec)
            with patch.object(
                nvidia_nim_integracion,
                "estado_cuota_mensual_nvidia_nim",
                return_value={
                    "llamadas_mes_free": 1000,
                    "tope_preventivo_llamadas": 900,
                    "llamadas_usadas_mes": 900,
                    "llamadas_restantes_preventivo": 0,
                    "max_rpm_cortesia": 36,
                    "permitido": False,
                },
            ):
                with self.assertRaises(nvidia_nim_integracion.ErrorCuotaNvidiaNimPreventiva):
                    nvidia_nim_integracion.ejecutar_nim_especializado("hola", ruta_secreto=ruta_sec)

    def test_07_servidor_mcp_stdio_jsonrpc_y_montaje_en_perfil_p1(self):
        init_msg = nvidia_nim_integracion.manejar_mensaje_mcp_nvidia_nim({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(init_msg["result"]["serverInfo"]["name"], "or27-nvidia-nim")
        tools_msg = nvidia_nim_integracion.manejar_mensaje_mcp_nvidia_nim({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        self.assertEqual(len(tools_msg["result"]["tools"]), 2)

        call_msg = nvidia_nim_integracion.manejar_mensaje_mcp_nvidia_nim(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "nvidia_cuopt_vrp_solver", "arguments": {"matriz_costos": [[0, 7], [7, 0]]}},
            }
        )
        self.assertFalse(call_msg["result"]["isError"])
        self.assertIn("14.0", call_msg["result"]["content"][0]["text"])

        ruta_p1 = perfiles_mcp.seleccionar_buscador_especialista_p1(
            "Resuelve este problema de ruteo vehicular VRP con cuOpt de NVIDIA NIM"
        )
        self.assertEqual(ruta_p1["intencion"], "optimizacion_gpu_y_nim")
        self.assertIn("or27-nvidia-nim", ruta_p1["conectores"])

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for cli_id in ("claude", "qwen", "codex", "opencode"):
                cfg = perfiles_mcp.generar_config_perfil_cli(
                    cli_id,
                    "P1",
                    base / cli_id,
                    solicitud="Optimización logística VRP con cuOpt",
                )
                self.assertIn("or27-nvidia-nim", cfg["conectores_montados"])

    def test_08_finops_catalogo_v2026_12_97_y_panel(self):
        cat = finops.cargar_catalogo_precios()
        self.assertGreaterEqual(cat["version_catalogo"], "2026.12.97")
        self.assertIn("cuotas_nvidia_nim", cat)
        self.assertEqual(cat["cuotas_nvidia_nim"]["llamadas_tope_preventivo"], 900)

        calc = finops.calcular_costo_operacion(
            proveedor_cli="nvidia-nim",
            modelo="nvidia/nemotron-3.5-lightning-30b-a3b",
            familia="nvidia_nim",
            input_tokens=100,
            output_tokens=60,
        )
        self.assertEqual(calc["desembolso_neto_usd"], 0.0)
        self.assertEqual(calc["modalidad_cobertura"], "nvidia_nim_developer_free_40rpm")

        panel = finops.estado_suscripciones_y_guardas(filas_mes=[])
        self.assertIn("nvidia_nim", panel["guardas"])

    def test_09_endpoints_fastapi_nvidia_nim_con_csrf(self):
        client = TestClient(server.app)
        ses = client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"})
        hdrs = {"Sec-Fetch-Site": "same-origin", server.CSRF_HEADER: ses.json()["csrf_token"]}

        est = client.get("/api/nvidia-nim/estado")
        self.assertEqual(est.status_code, 200)
        self.assertEqual(est.json()["proveedor"], "nvidia_nim")

        cap = client.get("/api/capacidades")
        self.assertIn("nvidia_nim", cap.json())

        vrp_res = client.post(
            "/api/nvidia-nim/optimizar-rutas",
            headers=hdrs,
            json={"matriz_costos": [[0, 5, 9], [5, 0, 6], [9, 6, 0]], "intentar_cuopt_remoto": False},
        )
        self.assertEqual(vrp_res.status_code, 200)
        self.assertEqual(vrp_res.json()["costo_total"], 20.0)

        pii_res = client.post(
            "/api/nvidia-nim/inferencia",
            headers=hdrs,
            json={"entrada_usuario": "envia correo a ana@empresa.mx"},
        )
        self.assertEqual(pii_res.status_code, 403)

    def test_10_skill_compartido_y_cero_secretos_nvapi_en_repo(self):
        rep_skills = proveedores.validar_repositorio_skills_unificado()
        self.assertTrue(rep_skills["valido"], rep_skills["errores"])

        raiz = Path(__file__).resolve().parent.parent
        skill = raiz / ".agents" / "skills" / "or27-nvidia-nim" / "SKILL.md"
        self.assertTrue(skill.is_file())

        rx_nv = re.compile(r"\bnvapi-[A-Za-z0-9_-]{32,128}\b")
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
                self.assertIsNone(rx_nv.search(texto), f"Posible llave nvapi- expuesta en {arch}")


if __name__ == "__main__":
    unittest.main()
