"""Suite #48 · Verificación Integral de Google Axion Arm64 (`Armv9`), Compuerta `G2-HardwareTwin`
(`VSI CAN-FD CRC-15`), Tesis Physical AI en Empresa #2, Digital Cockpit Automotriz en Empresa #1
y Playbook GCP AI Solutions Architect (`OR27 v6.5` · `ADR-040`).

Valida de extremo a extremo los 5 pilares a costo neto `$0.00` (100 % offline, 0 red, 0 secretos, 0 PII):
1. Catálogo FinOps `inventario/precios_modelos.json` (`v2026.12.100`, `cuotas_axion_arm64`), bloqueo duro de
   instancias bare-metal `c4a-highmem-96-metal` y auditoría AST de cero tarifas fijas en Python.
2. Especificación Zero-Trust de VM efímera `Axion Spot` (`0 IAM`, `--no-service-account`, `DELETE`, `TTL <= 900s`)
   y compatibilidad estricta de placeholders `%s` para `psycopg3` / Cloud SQL PostgreSQL.
3. Auditor multi-arquitectura `x86_64 -> Armv9 (AAPCS64)` para C/C++, Rust, Makefiles, Dockerfiles y wheels.
4. Ejecución aislada en el carril `axion_arm64` con `entorno_modelo()` y registro FinOps FOCUS (`desembolso_neto_usd = 0.0`).
5. Simulador `SimuladorSoCVirtualOR27` (`VSI`): arbitraje dominante `CAN-FD` (`0x010` vs. `0x350`), polinomio
   real `CRC-15 (0x4599)`, contadores `TEC/REC`, derating térmico BMS y reset determinista por Watchdog.
6. Compuerta `G2-HardwareTwin` rechazando código no portable / deadlines inseguros y aprobando controladores ASIL-D.
7. Pilar #3 en **Empresa #2 (`agencia-radar-maquetas-saas`)**: obras sembradas de `Simon Wardley` y `Physical AI Armv9`,
   señales `CIPHER` especializadas y cadena de Wardley `Custom -> Cloud Utility`.
8. Pilar #4 en **Empresa #1 (`estudio-imagineering-hub`)**: corrida completa de `cockpit_automotriz_physical_ai`
   (`index.html` doble pantalla + canvas 60 FPS, `server.py`, `ecu_controller.py`, `android_automotive_manifest.json`
   y `test_cockpit_twin.py` ejecutado en verde con `0` jerga interna y contraste WCAG limpio).
9. Pilar #5 en **Playbook GCP Architect, UI y API REST**: `/api/physical-ai/*`, `#carrilSelect` `axion_arm64`,
   presets en `empresas_ui.js` y `playbookArquitecturaAxionPhysicalAI` en `guia_datos.js`.
10. Skill #21 `.agents/skills/or27-physical-ai-twin/SKILL.md` (`<= 8 KiB`) y escaneo de cero secretos.
"""
from __future__ import annotations

import ast
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient


class VerificarPhysicalAiAxionOR27(unittest.TestCase):
    def setUp(self):
        from app import (
            cola,
            empresas_academia,
            empresas_gemelas,
            estado as db,
            eventos,
            finops,
            gobierno_claves,
            memoria,
        )

        base = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="or27-axion-test-")))
        self.base = base
        self.enterContext(patch.object(db, "DB", base / "axion_test.sqlite"))
        self.enterContext(patch.object(db, "TASKS", base / "tareas"))
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "OR27_WORKDIR": str(base),
                    "OR27_DB_BACKEND": "sqlite",
                    "OR27_EMBEDDINGS": "0",
                    "OR27_EMPRESAS_MODO_OFFLINE": "1",
                },
                clear=False,
            )
        )

        empresas_academia._TABLAS_ACADEMIA_LISTAS.clear()
        empresas_gemelas._TABLAS_EMPRESAS_LISTAS.clear()
        empresas_gemelas._SEMILLAS_CARGADAS.clear()

        db.iniciar()
        memoria.iniciar()
        cola.asegurar_tabla_sqlite()
        eventos.asegurar_tabla_sqlite()
        finops.asegurar_tabla_finops()
        gobierno_claves.asegurar_tablas_gobierno()
        empresas_gemelas.asegurar_tablas_empresas()

    def tearDown(self):
        from app import empresas_academia, empresas_gemelas

        empresas_academia._TABLAS_ACADEMIA_LISTAS.clear()
        empresas_gemelas._TABLAS_EMPRESAS_LISTAS.clear()
        empresas_gemelas._SEMILLAS_CARGADAS.clear()

    def test_01_catalogo_finops_axion_cero_precios_fijos_y_bloqueo_c4a_metal(self):
        from app import axion_physical_ai, finops

        cat = finops.cargar_catalogo_precios()
        self.assertEqual(cat["presupuestos_defecto"]["modo_predeterminado"], "simulacion_paralela")
        self.assertIn("cuotas_axion_arm64", cat)
        self.assertFalse(cat["cuotas_axion_arm64"]["permitir_c4a_metal"])

        self.assertAlmostEqual(axion_physical_ai.tarifa_hora_axion_spot("c4a-highcpu-2", catalogo=cat), 0.0068)
        self.assertAlmostEqual(axion_physical_ai.tarifa_hora_axion_spot("n4a-standard-2", catalogo=cat), 0.0077)

        with self.assertRaises(axion_physical_ai.ErrorPoliticaAxionFinOps):
            axion_physical_ai.validar_maquina_axion_permitida("c4a-highmem-96-metal", catalogo=cat)
        with self.assertRaises(axion_physical_ai.ErrorPoliticaAxionFinOps):
            axion_physical_ai.validar_maquina_axion_permitida("c4a-standard-64", catalogo=cat)

        # Ningún literal de tarifa Spot/metal en USD debe estar hardcodeado en axion_physical_ai.py
        tarifas_prohibidas = {0.0068, 0.0077, 0.0090, 0.0757, 4.50}
        arbol = ast.parse(Path(axion_physical_ai.__file__).read_text(encoding="utf-8"))
        hallados = [
            n.value
            for n in ast.walk(arbol)
            if isinstance(n, ast.Constant) and isinstance(n.value, float) and n.value in tarifas_prohibidas
        ]
        self.assertEqual(hallados, [], f"Tarifas flotantes hardcodeadas en axion_physical_ai.py: {hallados}")

    def test_02_especificacion_vm_efimera_zero_trust_y_postgres_placeholders(self):
        from app import axion_physical_ai
        from app.almacen import postgres

        spec = axion_physical_ai.construir_especificacion_vm_axion_efimera(
            "job-sdv-01",
            machine_type="c4a-highcpu-2",
            ttl_segundos=1800,  # Debe recortarse automáticamente al tope de 900 s
        )
        self.assertEqual(spec["provisioning_model"], "SPOT")
        self.assertEqual(spec["instance_termination_action"], "DELETE")
        self.assertEqual(spec["max_run_duration_seconds"], 900)
        self.assertEqual(spec["service_accounts"], [])
        self.assertIn("--no-service-account", spec["gcloud_args"])
        self.assertIn("--no-scopes", spec["gcloud_args"])
        self.assertIn("--no-address", spec["gcloud_args"])

        # Verificar compatibilidad estricta psycopg3 (ningún '%' fuera de '%s')
        sql_capturado: list[tuple[str, tuple]] = []

        class _FakePg:
            def execute(self, sql: str, params=()):
                sql_capturado.append((sql, tuple(params)))
                if "%" in sql.replace("%s", ""):
                    raise AssertionError(f"SQL inválido para psycopg3: {sql}")
                return SimpleNamespace(fetchone=lambda: {"n": 3, "total": 0.0012})

        @contextmanager
        def _fake_conn():
            yield _FakePg()

        with (
            patch.object(axion_physical_ai, "es_postgres", return_value=True),
            patch.object(axion_physical_ai.finops, "asegurar_tabla_finops", return_value=None),
            patch.object(postgres, "conexion_pg", _fake_conn),
        ):
            uso = axion_physical_ai.gasto_mensual_acumulado_axion()
        self.assertEqual(uso["corridas_mes"], 3)
        self.assertEqual(sql_capturado[0][1][0], "axion:%")

    def test_03_auditor_portabilidad_armv9_c_rust_docker_wheels(self):
        from app import axion_physical_ai

        archivos_no_portables = [
            {"ruta": "src/dsp.c", "contenido": '#include <immintrin.h>\nchar c = getchar();\n'},
            {"ruta": "Makefile", "contenido": "CFLAGS = -O3 -march=x86-64 -mavx2\n"},
            {"ruta": "Dockerfile", "contenido": "FROM --platform=linux/amd64 python:3.13-slim\n"},
            {"ruta": "requirements.txt", "contenido": "fastlib-1.0-cp313-manylinux2014_x86_64.whl\n"},
            {"ruta": "src/simd.rs", "contenido": "use std::arch::x86_64::_mm256_add_ps;\n"},
        ]
        rep_bad = axion_physical_ai.auditar_portabilidad_arm64_axion(archivos_no_portables)
        self.assertFalse(rep_bad["compatible_arm64"])
        reglas = {h["regla"] for h in rep_bad["hallazgos"]}
        for esperada in (
            "ARM64-SIMD-X86-ONLY",
            "ARM64-CHAR-UNSIGNED-AAPCS64",
            "ARM64-COMPILER-FLAGS-X86",
            "ARM64-DOCKER-AMD64-PIN",
            "ARM64-WHEEL-X86-ONLY",
            "ARM64-RUST-ARCH-UNCONDITIONAL",
        ):
            self.assertIn(esperada, reglas)

        archivos_portables = [
            {
                "ruta": "src/dsp.c",
                "contenido": (
                    "#ifdef __aarch64__\n#include <arm_neon.h>\n#else\n#include <immintrin.h>\n#endif\n"
                    "int ch = getchar();\n"
                ),
            },
            {"ruta": "Dockerfile", "contenido": "FROM --platform=$TARGETPLATFORM python:3.13-slim\n"},
        ]
        rep_ok = axion_physical_ai.auditar_portabilidad_arm64_axion(archivos_portables)
        self.assertTrue(rep_ok["compatible_arm64"], rep_ok["bloqueantes"])

    def test_04_carril_axion_arm64_ejecucion_aislada_y_g1_privilegios(self):
        from app import axion_physical_ai, compuertas, estado as db, finops, gcp_ejecucion

        self.assertIn("axion_arm64", compuertas.RUNTIMES_VALIDOS)
        priv = compuertas.asignar_privilegios_minimos(
            "Compila y valida nodo CAN-FD nativo en Google Axion Armv9 aarch64",
            contiene_sensibles=False,
        )
        self.assertIn("axion_arm64", priv.runtimes_permitidos)
        self.assertEqual(gcp_ejecucion.seleccionar_carril({"runtime": "axion_arm64"}), "axion_arm64")

        # U-1.3 / A3: Sin runner Arm64 remoto real aprovisionado, NO ejecuta en host x86_64 ni registra cargos ficticios en cost_ledger
        tid = db.crear("Benchmark portable en Google Axion Arm64", modo="ejecutar")
        codigo = 'import os\nprint("ISA_TARGET=" + os.environ.get("OR27_TARGET_ISA", ""))\n'
        res = axion_physical_ai.ejecutar_en_axion_arm64_efimero(codigo, task_id=tid, turno=1)
        self.assertIsNone(res["ok"])
        self.assertFalse(res["disponible_remoto"])
        self.assertTrue(res["auditoria_arm64"]["compatible_arm64"])

        resumen_fin = finops.resumen_costo_tarea(tid)
        self.assertEqual(resumen_fin["operaciones"], 0)
        self.assertEqual(resumen_fin["api_equivalente_usd"], 0.0)
        self.assertEqual(resumen_fin["desembolso_neto_usd"], 0.0)

    def test_05_simulador_soc_virtual_vsi_arbitraje_can_crc15_y_asil_d(self):
        from app import axion_physical_ai

        sim = axion_physical_ai.SimuladorSoCVirtualOR27({"deadline_seguridad_ms": 10.0, "watchdog_timeout_ms": 20.0})
        # Emitir colisión exacta en t=2.0 ms: info 0x300 vs emergencia ASIL-D 0x010
        sim.emitir_trama_can(0x300, b"MEDIA_PLAY", origen="cortex_a_ivi", timestamp_ms=2.0)
        sim.emitir_trama_can(0x010, b"\xFF\x01", origen="cortex_r_safety", timestamp_ms=2.0)
        sim.emitir_trama_can(0x010, b"\x00\x00", origen="emi_noise", timestamp_ms=2.5, corromper_crc=True)

        despachadas = sim.arbitrar_y_despachar_bus_can()
        self.assertEqual(despachadas[0]["can_id"], 0x010)
        self.assertTrue(despachadas[0]["aceptada"])
        self.assertLessEqual(despachadas[0]["latencia_respuesta_ms"], 10.0)
        self.assertEqual(sim.estado_vehiculo["modo_operativo"], "SAFE_TORQUE_OFF")
        self.assertFalse(despachadas[2]["aceptada"])
        self.assertEqual(despachadas[2]["motivo"], "CRC15_MISMATCH")
        self.assertGreater(sim.can_tec, 0)

        wdt = sim.simular_pulso_watchdog(32.0)
        self.assertTrue(wdt["reset_disparado"])

    def test_06_compuerta_g2_hardware_twin_rechaza_defectos_y_aprueba_controlador(self):
        from app import axion_physical_ai

        malos = [
            {"ruta": "hardware_twin_spec.json", "contenido": json.dumps({"deadline_seguridad_ms": 500.0})},
            {"ruta": "src/fast.c", "contenido": "#include <immintrin.h>\nint x = 1;\n"},
        ]
        self.assertTrue(axion_physical_ai.requiere_verificacion_hardware_twin(malos))
        rep_bad = axion_physical_ai.ejecutar_verificacion_g2_hardware_twin(malos)
        self.assertFalse(rep_bad["aprobado"])
        self.assertGreaterEqual(len(rep_bad["hallazgos_bloqueantes"]), 2)

        buenos = [
            {"ruta": "hardware_twin_spec.json", "contenido": json.dumps({"deadline_seguridad_ms": 10.0})},
            {"ruta": "ecu_controller.py", "contenido": 'print("ECU_OK")\n'},
        ]
        from app import ejecucion

        with patch.object(
            ejecucion,
            "ejecutar",
            return_value={"ok": True, "salida": "ECU_OK\n", "error": "", "motor": "Docker · Python 3.13"},
        ):
            rep_ok = axion_physical_ai.ejecutar_verificacion_g2_hardware_twin(buenos)
        self.assertTrue(rep_ok["aprobado"], rep_ok["hallazgos_bloqueantes"])
        self.assertIn("ECU_OK", rep_ok["salida_controlador"])

    def test_07_empresa2_tesis_physical_ai_cipher_wardley_y_22_obras(self):
        from app import empresas_academia, empresas_gemelas, empresas_prospectiva

        emp2 = empresas_gemelas.obtener_empresa_gemela("agencia-radar-maquetas-saas")
        self.assertGreaterEqual(emp2["total_obras_biblioteca"], 22)
        obras = empresas_academia.listar_estanteria_empresa("agencia-radar-maquetas-saas")
        titulos = " | ".join(o["titulo"] + " " + o["autores"] for o in obras)
        self.assertIn("Simon Wardley", titulos)
        self.assertIn("Shift-Left Physical AI", titulos)

        prompt_pai = "Investiga el futuro de Physical AI y Virtual SoCs Armv9 para vehículos definidos por software (SDV) y robótica."
        self.assertTrue(empresas_prospectiva.es_dominio_physical_ai(prompt_pai))
        senales = empresas_prospectiva.escanear_senales_debiles_y_frontera(prompt_pai, offline=True)
        val_ok, defectos = empresas_prospectiva.validar_senales_como_input_forecasting(senales)
        self.assertTrue(val_ok, defectos)
        self.assertIn("Armv9", json.dumps(senales, ensure_ascii=False))

        prons = empresas_prospectiva.ejecutar_ensamble_superforecasting_silicon_crowd(
            senales,
            offline=True,
        )
        port = empresas_prospectiva.evolucionar_portafolio_productos_cientifico(
            prompt_pai,
            paquete_senales=senales,
            pronosticos=prons,
        )
        self.assertIn("Cloud Utility (Armv9 Virtual SoCs)", json.dumps(port["mapa_evolucion"]["cadena_wardley"]))

    def test_08_empresa1_digital_cockpit_automotriz_can_twin_y_aaos(self):
        from app import empresas_corporativo, empresas_gemelas, verificacion_ui_preview

        encargo = (
            "Diseña un Digital Cockpit automotriz interactivo (IVI + Cluster) con bus CAN-FD virtual, "
            "inyección de fallos ISO 26262 y manifiesto Android Automotive."
        )
        det = empresas_corporativo.detectar_linea_producto_corporativa(encargo)
        self.assertEqual(det["linea_producto"], "cockpit_automotriz_physical_ai")

        corrida = empresas_gemelas.iniciar_corrida_empresa(
            empresa_id="estudio-imagineering-hub",
            objetivo=encargo,
            escala="corporativo",
            modo_ceo=False,
            ejecutar_en_hilo=False,
        )
        self.assertEqual(corrida["status"], "completada", corrida.get("error"))
        self.assertEqual(corrida["expediente"]["producto_principal"], "index.html")
        self.assertTrue(corrida["expediente"]["g2_producto"]["aprobado"])

        tid = corrida["task_id"]
        dir_res = self.base / "tareas" / tid / "resultado"
        for esperado in (
            "index.html",
            "server.py",
            "ecu_controller.py",
            "hardware_twin_spec.json",
            "android_automotive_manifest.json",
            "guia_homologacion_cockpit.md",
            "test_cockpit_twin.py",
        ):
            self.assertTrue((dir_res / esperado).is_file(), f"Falta entregable {esperado}")

        # Ejecutar la suite unittest generada del Cockpit en proceso aislado
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", "-B", "-m", "unittest", "test_cockpit_twin.py"],
            cwd=str(dir_res),
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

        # Auditar contraste WCAG / legibilidad visual sobre el HTML generado
        html_cockpit = (dir_res / "index.html").read_text(encoding="utf-8")
        rep_wcag = verificacion_ui_preview.auditar_contraste_y_svg_legible(html_cockpit)
        self.assertTrue(rep_wcag["aprobado"], rep_wcag)

    def test_09_endpoints_rest_physical_ai_playbook_gcp_architect_y_ui(self):
        from app import server

        with TestClient(server.app) as client:
            tok = client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"}).json()["csrf_token"]
            hdrs = {"Sec-Fetch-Site": "same-origin", "X-OR27-Token": tok}

            r_est = client.get("/api/physical-ai/estado")
            self.assertEqual(r_est.status_code, 200)
            self.assertTrue(r_est.json()["carril_axion_arm64"]["c4a_metal_bloqueado_por_finops"])

            r_pb = client.get("/api/physical-ai/playbook-gcp-axion")
            self.assertEqual(r_pb.status_code, 200)
            self.assertEqual(len(r_pb.json()["matriz_instancias"]), 3)

            r_aud = client.post(
                "/api/physical-ai/auditar-arm64",
                headers=hdrs,
                json={"archivos": [{"ruta": "main.c", "contenido": "#include <immintrin.h>\n"}]},
            )
            self.assertEqual(r_aud.status_code, 200)
            self.assertFalse(r_aud.json()["compatible_arm64"])

            r_metal = client.post(
                "/api/physical-ai/simular-twin",
                headers=hdrs,
                json={"machine_type_axion": "c4a-highmem-96-metal", "archivos": []},
            )
            self.assertEqual(r_metal.status_code, 403)

            r_sim = client.post(
                "/api/physical-ai/simular-twin",
                headers=hdrs,
                json={"machine_type_axion": "c4a-highcpu-2", "archivos": []},
            )
            self.assertEqual(r_sim.status_code, 200)
            self.assertTrue(r_sim.json()["aprobado"])

            html = client.get("/").text
            emp_js = client.get("/static/empresas_ui.js").text
            guia_js = client.get("/static/guia_datos.js").text
            self.assertIn('value="axion_arm64"', html)
            self.assertIn("Digital Cockpit Automotriz IVI + Cluster", emp_js)
            self.assertIn("Physical AI & Virtual SoCs", emp_js)
            self.assertIn("playbookArquitecturaAxionPhysicalAI", guia_js)

    def test_10_skill_or27_physical_ai_twin_y_escaneo_cero_secretos(self):
        from app import proveedores

        rep = proveedores.validar_repositorio_skills_unificado()
        self.assertTrue(rep["valido"], rep["errores"])
        nombres = {s["skill"] for s in rep["todos_los_skills"]}
        self.assertIn("or27-physical-ai-twin", nombres)

        raiz = Path(__file__).resolve().parent
        for rel in ("axion_physical_ai.py", "empresas_taller_cockpit.py"):
            txt = (raiz / rel).read_text(encoding="utf-8")
            for prohibido in ("KGAT_", "nvapi-", "tvly-", "gsk_", "e2b_", "csk-", "AIza"):
                self.assertNotIn(prohibido, txt, f"Prefijo prohibido {prohibido!r} en {rel}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
