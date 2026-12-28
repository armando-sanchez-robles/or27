"""Suite offline determinista para Fase 2.1: Integración Serverless GPU con Modal.com (`ADR-018`)."""
import ast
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
    eventos,
    finops,
    gcp_ejecucion,
    memoria,
    modal_integracion,
    seguridad_azure,
    seguridad_llm,
    server,
    verificacion_seguridad_codigo,
)

_DUMMY_ID = "a" + "k-" + ("0" * 20) + "T1"
_DUMMY_SEC = "a" + "s-" + ("0" * 20) + "S1"


class VerificarModalIntegracion(unittest.TestCase):
    def test_01_formato_credencial_modal_bom_y_custodia_cifrada(self):
        tid, tsec = modal_integracion.validar_formato_credencial_modal(f"  {_DUMMY_ID}\n", f" {_DUMMY_SEC}\r\n")
        self.assertEqual(tid, _DUMMY_ID)
        self.assertEqual(tsec, _DUMMY_SEC)

        for mal_id, mal_sec in (
            ("INVALID_PREFIX_1234567890", _DUMMY_SEC),
            (_DUMMY_ID, "a" + "k-equivocado00000000000001"),
            (b"\xff\xfe" + b"a" + b"k-utf16bom0000000000001", _DUMMY_SEC),
            ("ak-corto", _DUMMY_SEC),
        ):
            with self.assertRaises(modal_integracion.ErrorModalOR27):
                modal_integracion.validar_formato_credencial_modal(mal_id, mal_sec)

        with tempfile.TemporaryDirectory() as tmp:
            ruta_sec = Path(tmp) / "seguridad" / "modal-token.dpapi"
            guardado = modal_integracion.guardar_credencial_modal_dpapi(
                _DUMMY_ID,
                _DUMMY_SEC,
                profile="or27-test-profile",
                ruta=ruta_sec,
            )
            self.assertTrue(guardado["configurado"])
            self.assertNotIn(_DUMMY_ID, str(guardado))
            self.assertNotIn(_DUMMY_SEC, str(guardado))

            leido = modal_integracion.obtener_credencial_modal(ruta=ruta_sec)
            self.assertEqual(leido["token_id"], _DUMMY_ID)
            self.assertEqual(leido["token_secret"], _DUMMY_SEC)
            self.assertEqual(leido["fingerprint_sha256_12"], guardado["fingerprint_sha256_12"])

    def test_02_escudo_dlp_l1_g0_g2_sec_y_purga_entorno_modelo(self):
        muestra = f"Token expuesto {_DUMMY_ID} y secreto {_DUMMY_SEC} en log."
        red = seguridad_llm.redactar_pii_y_secretos_l1(muestra)
        self.assertGreaterEqual(red["total_redacciones"], 2)
        self.assertNotIn(_DUMMY_ID, red["texto"])
        self.assertNotIn(_DUMMY_SEC, red["texto"])

        g0 = compuertas.evaluar_g0(f"Ejecuta este script con {_DUMMY_SEC}")
        self.assertFalse(g0["permitido"])
        self.assertEqual(g0["errores"][0]["code"], "RAW_SECRET_IN_PROMPT")

        g2_sec = verificacion_seguridad_codigo.escanear_seguridad_entregables(
            [{"ruta": "worker.py", "contenido": f'TOKEN = "{_DUMMY_SEC}"\n'}],
            usar_semgrep_cli=False,
            usar_osv_sca=False,
        )
        self.assertFalse(g2_sec["aprobado"])
        self.assertEqual(g2_sec["bloqueantes"][0]["regla"], "SEC-SECRET-MODAL-TOKEN")

        env_sucio = {
            "PATH": "/usr/bin",
            "MODAL_TOKEN_ID": _DUMMY_ID,
            "MODAL_TOKEN_SECRET": _DUMMY_SEC,
            "MODAL_CONFIG_PATH": "/tmp/modal.toml",
            "OR27_MODAL_TOKEN_SECRET": _DUMMY_SEC,
        }
        env_limpio = seguridad_azure.entorno_modelo(env_sucio)
        for k in ("MODAL_TOKEN_ID", "MODAL_TOKEN_SECRET", "MODAL_CONFIG_PATH", "OR27_MODAL_TOKEN_SECRET"):
            self.assertNotIn(k, env_limpio)

    def test_03_frontera_zero_trust_block_network_no_region_multiplier_y_pii_confinement(self):
        modal_integracion.auditar_seguridad_carga_modal("import math\nprint(math.sqrt(16))\n")

        # 1) Prohibido abrir red sin autorización explícita
        with self.assertRaises(modal_integracion.ErrorSeguridadModal):
            modal_integracion.auditar_seguridad_carga_modal("print(1)\n", block_network=False)

        # 2) Prohibido fijar región (evita multiplicador 1.25x-2.0x)
        with self.assertRaises(modal_integracion.ErrorSeguridadModal):
            modal_integracion.auditar_seguridad_carga_modal("print(1)\n", region_fijada="us-east")

        # 3) Prohibido enviar PII o tareas con strict_region_residency fuera de GCP Enterprise
        with self.assertRaises(modal_integracion.ErrorSeguridadModal):
            modal_integracion.auditar_seguridad_carga_modal("print(1)\n", contiene_sensibles=True)
        with self.assertRaises(modal_integracion.ErrorSeguridadModal):
            modal_integracion.auditar_seguridad_carga_modal("print(1)\n", strict_region="us-central1")

        # 4) Prohibido invocar modal.Secret o credenciales GCP dentro del código generado
        for codigo_mal in ("import modal\ns = modal.Secret.from_name('prod')\n", "import os\nos.getenv('MODAL_TOKEN_SECRET')\n"):
            with self.assertRaises(modal_integracion.ErrorSeguridadModal):
                modal_integracion.auditar_seguridad_carga_modal(codigo_mal)

    def test_04_calculo_exacto_por_segundo_gpus_desde_catalogo(self):
        c_cpu = modal_integracion.calcular_costo_segundos_modal(10.0, gpu="CPU")
        c_t4 = modal_integracion.calcular_costo_segundos_modal(10.0, gpu="T4")
        c_l4 = modal_integracion.calcular_costo_segundos_modal(10.0, gpu="L4")
        c_a100 = modal_integracion.calcular_costo_segundos_modal(10.0, gpu="A100-80GB")
        c_h100 = modal_integracion.calcular_costo_segundos_modal(10.0, gpu="H100")
        c_b200 = modal_integracion.calcular_costo_segundos_modal(10.0, gpu="B200")
        self.assertTrue(0.0 < c_cpu < c_t4 < c_l4 < c_a100 < c_h100 < c_b200)

    def test_05_tope_preventivo_duro_28_usd_bloquea_antes_de_arrancar_contenedor(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "modal.dpapi"
            modal_integracion.guardar_credencial_modal_dpapi(_DUMMY_ID, _DUMMY_SEC, ruta=ruta_sec)
            with (
                patch.object(db, "DB", base / "modal_cap.sqlite"),
                patch.object(db, "TASKS", base / "tareas"),
                patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite", "OR27_EMBEDDINGS": "0"}, clear=False),
            ):
                db.iniciar()
                eventos.asegurar_tabla_sqlite()
                finops.asegurar_tabla_finops()

                # Simular $27.99 ya consumidos en el mes -> la reserva de una nueva ejecución supera $28.00
                finops.registrar_uso_y_costo(
                    task_id="t-previa",
                    proveedor_cli="modal-compute",
                    modelo="modal-sandbox-h100",
                    familia="infra",
                    token_source="compute",
                    costo_reportado_proveedor_usd=27.99,
                    emitir_sse=False,
                )
                invocaciones = []
                with self.assertRaises(modal_integracion.ErrorCuotaModalPreventiva):
                    modal_integracion.ejecutar_sandbox_modal(
                        "print('no debe correr')\n",
                        gpu="H100",
                        ruta_secreto=ruta_sec,
                        sandbox_runner=lambda **kw: invocaciones.append(kw) or {"returncode": 0, "stdout": "", "stderr": "", "duracion_s": 1.0},
                    )
                self.assertEqual(invocaciones, [], "El contenedor jamás debe arrancar tras alcanzar el tope de $28.00.")

    def test_06_ejecucion_sandbox_modal_ledger_focus_cero_desembolso_neto_y_sse(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "modal.dpapi"
            modal_integracion.guardar_credencial_modal_dpapi(_DUMMY_ID, _DUMMY_SEC, ruta=ruta_sec)
            with (
                patch.object(db, "DB", base / "modal_ok.sqlite"),
                patch.object(db, "TASKS", base / "tareas"),
                patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite", "OR27_EMBEDDINGS": "0"}, clear=False),
            ):
                db.iniciar()
                memoria.iniciar()
                eventos.asegurar_tabla_sqlite()
                finops.asegurar_tabla_finops()

                tid = db.crear("Simulación GPU en Modal T4")
                recibido = {}

                def _fake_modal_runner(**kwargs):
                    recibido.update(kwargs)
                    return {
                        "returncode": 0,
                        "stdout": "Tesla T4, 15360 MiB\n",
                        "stderr": "",
                        "duracion_s": 2.4,
                    }

                res = modal_integracion.ejecutar_sandbox_modal(
                    "print('gpu check')\n",
                    gpu="t4",
                    task_id=tid,
                    ruta_secreto=ruta_sec,
                    sandbox_runner=_fake_modal_runner,
                )
                self.assertTrue(res["ok"])
                self.assertTrue(recibido["block_network"])
                self.assertEqual(res["gpu"], "T4")
                self.assertEqual(res["desembolso_neto_usd"], 0.0)
                self.assertGreater(res["costo_credito_modal_usd"], 0.0)

                costos = finops.listar_costos_tarea(tid)
                self.assertEqual(len(costos), 1)
                self.assertEqual(costos[0]["modalidad_cobertura"], "modal_starter_30usd")
                self.assertEqual(float(costos[0]["desembolso_neto_usd"]), 0.0)

                estados_sse = [
                    e["payload"]["state"]
                    for e in eventos.BUS.historial(tid)
                    if e["event_type"] == "SANDBOX_STATE" and e["payload"].get("lane") == "modal_gpu"
                ]
                self.assertEqual(estados_sse, ["asignando_gpu_modal", "limpio"])

    def test_07_enrutamiento_carril_gcp_ejecucion_h100_b200_y_failback_pii(self):
        with (
            patch.object(gcp_ejecucion, "modal_ejecucion_lista", return_value=True),
            patch.object(gcp_ejecucion, "colab_configurado", return_value=False),
            patch.object(gcp_ejecucion, "kaggle_ejecucion_lista", return_value=True),
        ):
            self.assertEqual(gcp_ejecucion.seleccionar_carril({"runtime": "modal_gpu"}), "modal_gpu")
            self.assertEqual(gcp_ejecucion.seleccionar_carril({"gpu": "h100"}), "modal_gpu")
            self.assertEqual(gcp_ejecucion.seleccionar_carril({"gpu": "b200"}), "modal_gpu")
            # Para corridas GPU cortas/interactivas (<= 15 min) prefiere Modal (<2s) sobre batch Kaggle (~60s)
            self.assertEqual(gcp_ejecucion.seleccionar_carril({"gpu": "t4", "timeout_s": 180}), "modal_gpu")
            # Para entrenamientos largos (> 15 min) en T4 cae a las 30 h/semana de Kaggle Batch 2xT4
            self.assertEqual(gcp_ejecucion.seleccionar_carril({"gpu": "t4", "timeout_s": 3600}), "kaggle_gpu")
            # Con PII o residencia estricta jamás sale a Modal: vuelve a Cloud Run en GCP Enterprise
            self.assertEqual(
                gcp_ejecucion.seleccionar_carril({"runtime": "modal_gpu", "contiene_sensibles": True}),
                "cloud_run_job",
            )
            self.assertEqual(
                gcp_ejecucion.seleccionar_carril({"gpu": "h100", "strict_region": "us-central1"}),
                "cloud_run_job",
            )

    def test_08_endpoints_rest_modal_estado_ejecutar_csrf_y_bloqueo_pii_universal(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "modal.dpapi"
            modal_integracion.guardar_credencial_modal_dpapi(_DUMMY_ID, _DUMMY_SEC, ruta=ruta_sec)
            with (
                patch.object(db, "DB", base / "modal_api.sqlite"),
                patch.object(db, "TASKS", base / "tareas"),
                patch.dict(
                    os.environ,
                    {"OR27_DB_BACKEND": "sqlite", "OR27_EMBEDDINGS": "0", "OR27_MODAL_SECRET_PATH": str(ruta_sec)},
                    clear=False,
                ),
            ):
                with TestClient(server.app) as client:
                    cap = client.get("/api/capacidades")
                    self.assertEqual(cap.status_code, 200)
                    csrf = client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"}).json()["csrf_token"]
                    self.assertIn("modal", cap.json())

                    est = client.get("/api/modal/estado")
                    self.assertEqual(est.status_code, 200)
                    self.assertTrue(est.json()["credencial_configurada"])
                    self.assertEqual(est.json()["cuota_mensual"]["tope_preventivo_usd"], 28.0)

                    with patch.object(
                        modal_integracion,
                        "_ejecutar_en_sdk_modal_real",
                        return_value={"returncode": 0, "stdout": "CUDA OK\n", "stderr": "", "duracion_s": 1.1},
                    ):
                        resp_exec = client.post(
                            "/api/modal/ejecutar",
                            headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": csrf},
                            json={"codigo": "print('CUDA OK')\n", "gpu": "L4"},
                        )
                        self.assertEqual(resp_exec.status_code, 200)
                        self.assertTrue(resp_exec.json()["ok"])

                    resp_pii = client.post(
                        "/api/tareas/universal",
                        headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": csrf},
                        data={
                            "mensaje": "Procesa expediente de paciente@clinica-privada.mx",
                            "modo": "ejecutar",
                            "carril": "modal_gpu",
                            "perfil_mcp": "P0",
                        },
                    )
                    self.assertEqual(resp_pii.status_code, 400)

    def test_09_tablero_finops_bolsa_modal_starter_30usd_y_cero_floats_ast(self):
        cat = finops.cargar_catalogo_precios()
        self.assertGreaterEqual(cat["version_catalogo"], "2026.12.5")
        self.assertEqual(cat["bolsas_creditos_api"]["modal_starter_creditos_mensuales_usd"], 30.0)
        self.assertEqual(cat["bolsas_creditos_api"]["modal_starter_tope_preventivo_usd"], 28.0)

        arbol = ast.parse(Path(finops.__file__).read_text(encoding="utf-8"))
        flotantes = [
            n.value for n in ast.walk(arbol) if isinstance(n, ast.Constant) and isinstance(n.value, float) and n.value not in (0.0, 1.0)
        ]
        self.assertEqual(flotantes, [])

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with (
                patch.object(db, "DB", base / "finops_modal.sqlite"),
                patch.object(db, "TASKS", base / "tareas"),
                patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite"}, clear=False),
            ):
                db.iniciar()
                finops.asegurar_tabla_finops()
                tab = finops.resumen_tablero_finops()
                bolsa_m = tab["federacion_suscripciones"]["bolsas_creditos_mensuales"]["modal_starter_30usd"]
                self.assertEqual(bolsa_m["credito_usd"], 30.0)
                self.assertEqual(bolsa_m["tope_preventivo_usd"], 28.0)

    def test_10_escaneo_repositorio_cero_tokens_modal_reales_persistidos(self):
        patron_modal = re.compile(r"\ba[ks]-[A-Za-z0-9]{20,32}\b")
        excluidos = {".git", ".venv", "node_modules", "__pycache__", "datos", "tareas", "resultados"}
        for ruta in db.ROOT.rglob("*"):
            if not ruta.is_file() or any(p in excluidos for p in ruta.parts):
                continue
            if ruta.suffix.casefold() not in {".py", ".json", ".md", ".html", ".js", ".css", ".yaml", ".yml", ".toml", ".ps1"}:
                continue
            texto = ruta.read_text(encoding="utf-8", errors="ignore")
            self.assertIsNone(
                patron_modal.search(texto),
                f"ALERTA ZERO-TRUST: token Modal literal detectado en {ruta.relative_to(db.ROOT)}",
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
