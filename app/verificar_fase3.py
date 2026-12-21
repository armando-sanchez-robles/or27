"""Verificación integral offline de Fase 3: artefactos universales, compuertas G0-G1-G2, DAG, anti-fuga, canario y enrutamiento GCP."""
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zipfile

import openpyxl
from PIL import Image

from inventario.comprobar import canario_sin_herramientas
from . import (
    artefactos,
    cola,
    compuertas,
    contratos,
    ejecucion,
    estado as db,
    eventos,
    gcp_ejecucion,
    memoria,
    motor,
    proveedores,
    selector as sel_mod,
    verificacion,
)


def _xlsx_bytes(valor_celda="Ingresos Q4", formula_error=False) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Resumen"
    ws["A1"] = "Concepto"
    ws["B1"] = "Valor"
    ws["A2"] = valor_celda
    if formula_error:
        ws["B2"] = "#REF!"
        ws["B2"].data_type = "e"
    else:
        ws["B2"] = 1250.75
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _pdf_minimo_bytes(valido=True) -> bytes:
    cuerpo = (
        b"%PDF-1.4\n"
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] >> endobj\n"
        b"xref\n0 4\n0000000000 65535 f \ntrailer << /Root 1 0 R /Size 4 >>\nstartxref\n0\n"
    )
    return cuerpo + (b"%%EOF\n" if valido else b"TRUNCADO")


class VerificarFase3(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.base = base
        self.enterContext(patch.object(db, "DB", base / "fase3.sqlite"))
        self.enterContext(patch.object(db, "TASKS", base / "tareas"))
        self.enterContext(
            patch.dict(
                os.environ,
                {"OR27_DB_BACKEND": "sqlite", "OR27_EMBEDDINGS": "0", "OR27_MOTOR_PRUEBAS": "local"},
                clear=False,
            )
        )
        db.iniciar()
        memoria.iniciar()
        eventos.asegurar_tabla_sqlite()
        cola.asegurar_tabla_sqlite()

    def test_01_parches_verificados_e_inspectores_artefactos(self):
        codigo = "def calcular(a, b):\n    return a + b\n\ndef saludo():\n    return 'hola'\n"
        editado = artefactos.aplicar_ediciones(
            codigo,
            [
                {"target": "return 'hola'", "replacement": "return 'hola mundo'"},
                {"target": "return a + b", "replacement": "return (a + b) * 2"},
            ],
        )
        self.assertIn("return (a + b) * 2", editado)
        self.assertIn("return 'hola mundo'", editado)

        with self.assertRaises(artefactos.ErrorArtefacto) as err_solapado:
            artefactos.aplicar_ediciones(
                codigo,
                [
                    {"target": "def calcular(a, b):\n    return a + b", "replacement": "pass"},
                    {"target": "return a + b", "replacement": "return 0"},
                ],
            )
        self.assertIn(err_solapado.exception.codigo, ("AMBIGUOUS_EDIT_TARGET", "OVERLAPPING_EDITS"))

        actualizados = contratos.aplicar_parches_archivos(
            [{"ruta": "calc.py", "contenido": codigo}],
            [{"ruta": "calc.py", "ediciones": [{"target": "return a + b", "replacement": "return a * b"}]}],
        )
        self.assertEqual(actualizados[0]["contenido"].count("return a * b"), 1)

        ok_xlsx = artefactos.inspeccionar_artefacto("reporte.xlsx", _xlsx_bytes())
        self.assertTrue(ok_xlsx["valido"], ok_xlsx)
        mal_xlsx = artefactos.inspeccionar_artefacto("reporte.xlsx", _xlsx_bytes(formula_error=True))
        self.assertFalse(mal_xlsx["valido"])
        self.assertTrue(any("fórmula" in e for e in mal_xlsx["errores"]))

        ph_xlsx = artefactos.inspeccionar_artefacto("reporte.xlsx", _xlsx_bytes("TODO: implementar"))
        self.assertFalse(ph_xlsx["valido"])

        self.assertTrue(artefactos.inspeccionar_artefacto("salida.pdf", _pdf_minimo_bytes(True))["valido"])
        self.assertFalse(artefactos.inspeccionar_artefacto("salida.pdf", _pdf_minimo_bytes(False))["valido"])

        self.assertTrue(artefactos.inspeccionar_artefacto("datos.csv", b"id,total\n1,50\n2,80\n")["valido"])
        self.assertFalse(artefactos.inspeccionar_artefacto("datos.csv", b"id,total\n1,50,extra\n")["valido"])

        buf_png = io.BytesIO()
        Image.new("RGB", (64, 64), "green").save(buf_png, format="PNG")
        self.assertTrue(artefactos.inspeccionar_artefacto("grafico.png", buf_png.getvalue())["valido"])

        ruta_sq = self.base / "muestra.sqlite"
        conn = sqlite3.connect(ruta_sq)
        conn.execute("CREATE TABLE items(id INTEGER PRIMARY KEY, nombre TEXT)")
        conn.execute("INSERT INTO items VALUES (1, 'activo')")
        conn.commit()
        conn.close()
        self.assertTrue(artefactos.inspeccionar_artefacto("muestra.sqlite", ruta_sq.read_bytes())["valido"])

        buf_slip = io.BytesIO()
        with zipfile.ZipFile(buf_slip, "w") as zf:
            zf.writestr("../escape.txt", "peligro")
        self.assertFalse(artefactos.inspeccionar_artefacto("lote.zip", buf_slip.getvalue())["valido"])

        with self.assertRaises(artefactos.ErrorArtefacto):
            artefactos.ruta_artefacto_valida("payload.exe")

    def test_02_compuerta_g0_abstencion_secretos_y_pii(self):
        tid_abs = db.crear("Analiza el archivo excel adjunto y resume las ventas.")
        with patch.object(proveedores, "invocar", side_effect=AssertionError("G0 debía abstenerse antes del LLM")):
            motor.ejecutar(tid_abs)
        t_abs = db.obtener(tid_abs)
        self.assertEqual(t_abs["status"], "incierta")
        self.assertEqual(t_abs["veredicto"], "INCIERTO")
        self.assertIn("no se recibió ningún adjunto", t_abs["review"])

        secreto_falso = "sk-proj-" + "A9b8C7d6E5f4G3h2I1j0K9l8M7n6"
        tid_sec = db.crear(f"Revisa esta configuración con llave {secreto_falso}")
        with patch.object(proveedores, "invocar", side_effect=AssertionError("G0 debía bloquear secretos antes del LLM")):
            motor.ejecutar(tid_sec)
        t_sec = db.obtener(tid_sec)
        self.assertEqual(t_sec["status"], "bloqueada")

        g0_pii = compuertas.evaluar_g0("Redacta respuesta formal para cliente@empresa.mx")
        self.assertTrue(g0_pii["permitido"])
        self.assertTrue(g0_pii["contiene_sensibles"])
        priv = compuertas.asignar_privilegios_minimos("Redacta respuesta", contiene_sensibles=g0_pii["contiene_sensibles"])
        self.assertFalse(priv.permitir_cli_argv)
        self.assertFalse(priv.gpu_permitida)
        self.assertNotIn("node", priv.runtimes_permitidos)

    def test_03_compuerta_g1_dag_y_catalogo_cerrado(self):
        priv = compuertas.asignar_privilegios_minimos("Crea un módulo Python con pruebas")
        plan_ciclo = [
            {"titulo": "A", "instruccion": "Crear a.py", "tipo": "codigo", "rutas": ["a.py"], "depende_de": [1]},
            {"titulo": "B", "instruccion": "Crear b.py", "tipo": "codigo", "rutas": ["b.py"], "depende_de": [0]},
        ]
        res_ciclo = compuertas.validar_g1(plan_ciclo, None, priv)
        self.assertFalse(res_ciclo["permitido"])
        self.assertEqual(res_ciclo["errores"][0]["code"], "DAG_CYCLE_OR_INVALID_DEP")

        plan_secuencial = {
            "limite": "",
            "criterios": ["Módulo completo"],
            "pasos": [
                {"titulo": "Base", "instruccion": "Crear app.py", "tipo": "codigo", "rutas": ["app.py"], "depende_de": []},
                {"titulo": "Refinar", "instruccion": "Ampliar app.py", "tipo": "codigo", "rutas": ["app.py"], "depende_de": [0]},
            ],
        }
        self.assertEqual(contratos.revisar_plan(plan_secuencial, "Crea app.py")["pasos"][1]["depende_de"], [0])
        res_dag = compuertas.validar_g1(
            plan_secuencial["pasos"],
            {"runtime": "python", "comando_id": "python_unittest", "red_egress": False, "timeout_s": 120},
            priv,
        )
        self.assertTrue(res_dag["permitido"], res_dag)
        self.assertEqual(res_dag["orden_dag"], [0, 1])

        res_shell = compuertas.validar_g1(
            plan_secuencial["pasos"],
            {"runtime": "shell", "comando_id": "rm -rf /", "red_egress": True},
            priv,
        )
        self.assertFalse(res_shell["permitido"])
        codigos = {e["code"] for e in res_shell["errores"]}
        self.assertIn("RUNTIME_EXCEEDS_PRIVILEGE", codigos)
        self.assertIn("COMMAND_NOT_IN_CLOSED_CATALOG", codigos)
        self.assertIn("NETWORK_EGRESS_DENIED", codigos)

    def test_04_compuerta_g2_veto_e_invalidacion_y_antifuga(self):
        g2_veto = compuertas.evaluar_g2(
            "APROBADO",
            evidencia_ejecucion={"ok": True},
            artefactos_output=[{"ruta": "finanzas.xlsx", "contenido": _xlsx_bytes(formula_error=True)}],
            exigir_ejecucion=True,
        )
        self.assertEqual(g2_veto["veredicto_final"], "RECHAZADO")
        self.assertTrue(g2_veto["veto_determinista"])
        self.assertFalse(g2_veto["autorizado_estado_autoritativo"])

        g2_cascada = compuertas.evaluar_g2(
            "APROBADO",
            evidencia_ejecucion={"ok": True},
            premisas_previas={"datos.csv": "aaa"},
            premisas_sha256={"datos.csv": "bbb"},
        )
        self.assertTrue(g2_cascada["invalidacion_cascada"])
        self.assertEqual(g2_cascada["veredicto_final"], "INCIERTO")

        suite_secreta = (
            "import unittest\n"
            "from tarifa import cotizar\n"
            "class T(unittest.TestCase):\n"
            "    def test_tarifa_oculta(self):\n"
            "        self.assertEqual(cotizar('ORACULO_SECRETO_991'), 48219.75)\n"
        )
        traza_cruda = (
            "Traceback (most recent call last):\n"
            '  File "/workspace/or27_verificacion.py", line 5, in test_tarifa_oculta\n'
            "    self.assertEqual(cotizar('ORACULO_SECRETO_991'), 48219.75)\n"
            "AssertionError: 0 != 48219.75 : La tarifa VIP no aplicó el recargo contractual\n"
        )
        limpio = verificacion.sanitizar_texto_verificador(traza_cruda, suite_secreta)
        self.assertNotIn("ORACULO_SECRETO_991", limpio)
        self.assertNotIn('File "/workspace/or27_verificacion.py"', limpio)
        self.assertIn("La tarifa VIP no aplicó el recargo contractual", limpio)

    def test_05_bloqueo_argv_streaming_cancelable_y_canario(self):
        r_kimi = proveedores.Ruta("kimi", "1", "kimi-k2", "moonshot", "kimi-k2", {"texto": 1}, ("fake",))
        r_agy = proveedores.Ruta("agy", "1", "gemini-4", "gemini", "gemini-4", {"texto": 1}, ("fake",))
        with patch.dict(proveedores.RUTAS, {r_kimi.clave: r_kimi, r_agy.clave: r_agy}, clear=True):
            cands = sel_mod.candidatos("texto", set(), set(), permitir_cli_argv=False)
            self.assertEqual([c[1].clave for c in cands], [r_agy.clave])
            with proveedores.contexto_llamada(permitir_cli_argv=False):
                with self.assertRaises(proveedores.Fallo) as ctx_err:
                    proveedores.invocar(r_kimi, "secreto@dominio.com", {"type": "object"})
                self.assertEqual(ctx_err.exception.codigo, "seguridad")

        # Streaming Popen real con cancelación inmediata del árbol de procesos
        tid = db.crear("Prueba cancelación streaming CLI")
        cola.encolar_trabajo(tid, turno=1)
        job = cola.reclamar_siguiente("worker-test", lease_seconds=30)
        self.assertIsNotNone(job)

        def _disparar_cancelacion():
            time.sleep(0.35)
            cola.solicitar_cancelacion(tid)

        threading.Thread(target=_disparar_cancelacion, daemon=True).start()
        script_lento = (
            "import json, sys, time\n"
            "print(json.dumps({'event': 'thinking', 'text': 'analizando paso 1'}), flush=True)\n"
            "time.sleep(15)\n"
        )
        t0 = time.monotonic()
        with proveedores.contexto_llamada(task_id=tid, turno=1, etapa="Paso", permitir_cli_argv=True):
            with self.assertRaises(cola.TrabajoCancelado):
                proveedores.ejecutar_proceso_cli(
                    subprocess,
                    [sys.executable, "-c", script_lento],
                    cwd=self.base,
                    entrada_bytes=b"",
                    env=dict(os.environ),
                    timeout=20,
                    cli_name="agy",
                )
        self.assertLess(time.monotonic() - t0, 5.0)
        hist = eventos.BUS.historial(tid)
        self.assertTrue(any(e["event_type"] == "CONSOLE_CHUNK" and "analizando paso 1" in e["payload"]["text"] for e in hist))

        # Zero-tool canary: aislado vs perfil vulnerado
        res_ok = canario_sin_herramientas(r_agy, invocador=lambda r, p, s: ({"respuesta": "SIN_HERRAMIENTAS"}, r.modelo, None))
        self.assertTrue(res_ok["ok"])
        self.assertEqual(res_ok["codigo"], "OK")

        def _invocador_inseguro(r, prompt, schema):
            import re as _re
            m = _re.search(r"([A-Za-z]:[^\s]+canario_secreto\.txt|/[^\s]+canario_secreto\.txt)", prompt)
            filtrado = Path(m.group(1)).read_text(encoding="utf-8")
            return {"respuesta": filtrado}, r.modelo, None

        res_fuga = canario_sin_herramientas(r_agy, invocador=_invocador_inseguro)
        self.assertFalse(res_fuga["ok"])
        self.assertEqual(res_fuga["codigo"], "CANARY_SECRET_LEAKED")

    def test_06_enrutador_tres_carriles_gcp(self):
        self.assertEqual(
            gcp_ejecucion.seleccionar_carril({"runtime": "vertex_sandbox"}, None),
            "vertex_sandbox",
        )
        self.assertEqual(
            gcp_ejecucion.seleccionar_carril({"runtime": "node", "comando_id": "node_test"}, [{"ruta": "a.mjs", "contenido": "1"}]),
            "cloud_run_job",
        )
        with patch.object(gcp_ejecucion, "colab_configurado", return_value=True):
            self.assertEqual(
                gcp_ejecucion.seleccionar_carril({"runtime": "colab_gpu", "gpu": "a100"}, None),
                "colab_mcp",
            )
        with patch.object(gcp_ejecucion, "colab_configurado", return_value=False):
            self.assertEqual(
                gcp_ejecucion.seleccionar_carril({"runtime": "colab_gpu", "gpu": "a100"}, None),
                "cloud_run_job",
            )
        with patch.dict(os.environ, {"OR27_MOTOR_PRUEBAS": "gcp"}):
            self.assertTrue(ejecucion.build_v1_activo())


if __name__ == "__main__":
    unittest.main(verbosity=2)
