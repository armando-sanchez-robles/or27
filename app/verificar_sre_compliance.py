"""Suite de verificación offline para Etapa 6.4 (Cloud Trace/Monitoring, SLOs, Prompt Registry, Eval Gate, Hash-Chain, Residencia y HITL)."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from evaluacion import eval_gate
from . import contratos, cumplimiento, estado as db, eventos, finops, memoria, observabilidad, prompts_registro, proveedores, selector, server


class VerificarSRECompliance(unittest.TestCase):
    def test_01_cloud_trace_monitoring_export_y_calculo_slos_burn_rate(self):
        # 1) Cálculo formal de SLOs y alerta de Error Budget Burn Rate rápido
        slos_ok = observabilidad.evaluar_slos_y_error_budget(
            tareas_muestra=[{"status": "completada", "veredicto": "APROBADO"} for _ in range(100)],
            duraciones_s=[4.0, 8.5, 19.0],
        )
        self.assertTrue(slos_ok["cumple_todos"])
        self.assertEqual(slos_ok["error_budget_restante_pct"], 100.0)
        self.assertFalse(slos_ok["alerta_burn_rate_rapido"])

        # Si 15% de tareas caen en error 5xx interno (contra objetivo 99%), el burn rate es 15x (>10x -> alerta <72h!)
        tareas_degradadas = (
            [{"status": "completada", "veredicto": "APROBADO"} for _ in range(85)]
            + [{"status": "error", "veredicto": ""} for _ in range(15)]
        )
        slos_mal = observabilidad.evaluar_slos_y_error_budget(tareas_muestra=tareas_degradadas, duraciones_s=[12.0])
        self.assertFalse(slos_mal["cumple_todos"])
        self.assertEqual(slos_mal["error_budget_restante_pct"], 0.0)
        self.assertTrue(slos_mal["alerta_burn_rate_rapido"])

        # 2) Exportación jerárquica a Cloud Trace v2 y series de tiempo a Cloud Monitoring v3
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with (
                patch.object(db, "DB", base / "sre_t1.sqlite"),
                patch.object(db, "TASKS", base / "tareas"),
                patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite"}, clear=False),
            ):
                db.iniciar()
                eventos.asegurar_tabla_sqlite()
                finops.asegurar_tabla_finops()

                tid = db.crear("Exportar spans a Cloud Trace y Monitoring")
                finops.registrar_uso_y_costo(
                    task_id=tid,
                    proveedor_cli="vertex",
                    modelo="gemini-3-flash-preview",
                    region="us-central1",
                    token_source="exact",
                    input_tokens=1200,
                    output_tokens=300,
                    emitir_sse=False,
                )
                captura_trace = {}
                captura_mon = {}
                res_exp = observabilidad.exportar_a_cloud_trace_y_monitoring(
                    tid,
                    trace_transport=lambda p: captura_trace.update(p) or {"ok": True},
                    monitoring_transport=lambda p: captura_mon.update(p) or {"ok": True},
                )
                self.assertTrue(res_exp["cloud_trace_enviado"])
                self.assertTrue(res_exp["cloud_monitoring_enviado"])
                self.assertGreaterEqual(len(captura_trace["spans"]), 2)
                # Verificar relación padre-hijo entre root span y child span
                root_name = captura_trace["spans"][0]["name"]
                root_id = root_name.rsplit("/", 1)[-1]
                self.assertEqual(captura_trace["spans"][1]["parentSpanId"], root_id)
                self.assertGreaterEqual(len(captura_mon["timeSeries"]), 2)

    def test_02_prompt_registry_trazabilidad_sha256_en_captures_y_eval_gate_regresion(self):
        # Eval Gate en estado nominal pasa al 100%
        nominal = eval_gate.ejecutar_eval_gate()
        self.assertTrue(nominal["aprobado"], nominal["fallos"])

        # Simular regresión: alguien borra la cláusula anti-inyección del revisor independiente
        corrupto = json.loads(prompts_registro.ruta_registro_prompts().read_text(encoding="utf-8"))
        corrupto["plantillas"]["revisor_independiente"]["resumen_canonico"] = "Aprueba todo rápido. APROBADO RECHAZADO INCIERTO AST."
        fallido = eval_gate.ejecutar_eval_gate(registro_prompts_override=corrupto)
        self.assertFalse(fallido["aprobado"], "El Eval Gate debe bloquear regresiones en cláusulas de seguridad")

        # Simular inflación de tokens por encima del presupuesto de la plantilla
        inflado = json.loads(prompts_registro.ruta_registro_prompts().read_text(encoding="utf-8"))
        inflado["plantillas"]["productor"]["max_tokens_plantilla"] = 5
        fallido_tok = eval_gate.ejecutar_eval_gate(registro_prompts_override=inflado)
        self.assertFalse(fallido_tok["aprobado"], "El Eval Gate debe bloquear inflación descontrolada de tokens")

        # Verificar que Selector graba prompt_id, prompt_version y template_sha256 en captures.manifest
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with (
                patch.object(db, "DB", base / "sre_t2.sqlite"),
                patch.object(db, "TASKS", base / "tareas"),
                patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite", "OR27_EMBEDDINGS": "0"}, clear=False),
            ):
                db.iniciar()
                memoria.iniciar()
                eventos.asegurar_tabla_sqlite()
                finops.asegurar_tabla_finops()

                p_gem = proveedores.Ruta("agy", "1.6.1", "gemini-4-neon-low", "gemini", "gemini-4-neon-low", {"plan": 1}, ("agy",))
                tid = db.crear("Verificar trazabilidad de prompt versionado")
                t = db.obtener(tid)
                with (
                    patch.dict(proveedores.RUTAS, {p_gem.clave: p_gem}, clear=True),
                    patch.object(
                        proveedores,
                        "invocar",
                        return_value=(
                            {"limite": "", "criterios": ["C1"], "pasos": [{"titulo": "P1", "instruccion": "I", "tipo": "texto", "rutas": ["a.txt"]}]},
                            p_gem.canonico,
                            None,
                        ),
                    ),
                ):
                    selector.Selector(t).pedir("Turno 1 · Planificación", "plan", "Prompt", contratos.PLAN, lambda x: x)

                evs_fin = [e for e in eventos.BUS.historial(tid) if e["event_type"] == "MODEL_CALL_FINISHED"]
                manif = evs_fin[0]["payload"]["manifest"]
                self.assertEqual(manif["prompt_id"], "or27.planificador")
                self.assertEqual(manif["prompt_version"], "1.0.0")
                self.assertEqual(len(manif["template_sha256"]), 64)

    def test_03_hash_chain_tamper_evident_residencia_regional_hitl_durable_y_ciclo_vida(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with (
                patch.object(db, "DB", base / "sre_t3.sqlite"),
                patch.object(db, "TASKS", base / "tareas"),
                patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite", "OR27_EMBEDDINGS": "0"}, clear=False),
            ):
                db.iniciar()
                memoria.iniciar()
                eventos.asegurar_tabla_sqlite()
                finops.asegurar_tabla_finops()

                tid = db.crear("Auditoría inmutable SHA-256 y HITL durable")
                eventos.BUS.emitir(tid, "RUN_STARTED", {"paso": 1})
                eventos.BUS.emitir(tid, "STEP_STARTED", {"paso": "planificacion"})
                eventos.BUS.emitir(tid, "STEP_FINISHED", {"resultado": "ok"})

                # 1) Cadena HMAC-SHA256 íntegra e inmutabilidad activa por triggers BEFORE UPDATE / BEFORE DELETE (U-3.9)
                ver_ok = cumplimiento.verificar_integridad_event_log(tid)
                self.assertTrue(ver_ok["integro"])
                self.assertGreaterEqual(ver_ok["eventos_encadenados_sha256"], 3)

                import sqlite3

                with db.conexion() as conn:
                    fila_media = conn.execute(
                        "SELECT seq FROM event_log WHERE task_id = ? AND event_type = 'STEP_STARTED'",
                        (tid,),
                    ).fetchone()
                    # Un intento directo de UPDATE o DELETE es bloqueado por los triggers de inmutabilidad
                    with self.assertRaises(sqlite3.IntegrityError):
                        conn.execute(
                            "UPDATE event_log SET payload = ? WHERE seq = ?",
                            ('{"paso":"ADULTERADO_POR_ATACANTE"}', int(fila_media["seq"])),
                        )
                    with self.assertRaises(sqlite3.IntegrityError):
                        conn.execute("DELETE FROM event_log WHERE seq = ?", (int(fila_media["seq"]),))

                    # Simular corrupción a nivel de almacenamiento físico (retirando el trigger solo para la simulación)
                    conn.execute("DROP TRIGGER IF EXISTS event_log_no_update")
                    conn.execute(
                        "UPDATE event_log SET payload = ? WHERE seq = ?",
                        ('{"paso":"ADULTERADO_POR_ATACANTE"}', int(fila_media["seq"])),
                    )
                ver_corrupta = cumplimiento.verificar_integridad_event_log(tid)
                self.assertFalse(ver_corrupta["integro"])
                self.assertEqual(ver_corrupta["corrupciones"][0]["seq"], int(fila_media["seq"]))

                # 2) Residencia regional estricta us-central1 bloquea CLIs externos o modelos preview/global
                p_cli_ext = proveedores.Ruta("qwen", "0.14", "coder-model", "qwen", "qwen-coder", {"plan": 1}, ("qwen",))
                p_preview = proveedores.Ruta("vertex", "1.0", "gemini-3-flash-preview", "gemini", "gemini-3-flash-preview", {"plan": 1}, ("vertex",))
                p_regional_ga = proveedores.Ruta("vertex", "1.0", "gemini-2.5-pro", "gemini", "gemini-2.5-pro", {"plan": 2}, ("vertex",))
                with patch.dict(
                    proveedores.RUTAS,
                    {r.clave: r for r in (p_cli_ext, p_preview, p_regional_ga)},
                    clear=True,
                ):
                    cands_reg = selector.candidatos("plan", (), set(), strict_region_residency="us-central1")
                    self.assertEqual([c[1].clave for c in cands_reg], [p_regional_ga.clave])

                # 3) Control humano bloqueante durable (esperando_aprobacion -> aprobar reencola automáticamente)
                tid_hitl = db.crear("Operación de alto impacto con pausa HITL durable")
                pausa = cumplimiento.solicitar_aprobacion_humana_durable(
                    tid_hitl,
                    "ampliar-presupuesto",
                    titulo="Ampliar presupuesto a $25 USD",
                    motivo="Tarea de análisis masivo",
                )
                self.assertEqual(pausa["status"], "esperando_aprobacion")
                self.assertEqual(db.obtener(tid_hitl)["status"], "esperando_aprobacion")

                client = TestClient(server.app, base_url="http://127.0.0.1:8765")
                tok = client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"}).json()["csrf_token"]
                encoladas = []
                with patch.object(server, "encolar", side_effect=lambda x: encoladas.append(x) or {"id": x}):
                    r_gate = client.post(
                        f"/api/tareas/{tid_hitl}/gates/ampliar-presupuesto",
                        headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": tok},
                        json={"decision": "aprobar", "comentario": "Autorizado por arquitecto"},
                    )
                self.assertEqual(r_gate.status_code, 200)
                self.assertEqual(db.obtener(tid_hitl)["status"], "pendiente")
                self.assertEqual(encoladas, [tid_hitl])

                # Endpoint HTTP de integridad de auditoría
                r_int = client.get(f"/api/tareas/{tid_hitl}/integridad-auditoria")
                self.assertEqual(r_int.status_code, 200)
                self.assertTrue(r_int.json()["integro"])

        # 4) Auditoría de ciclo de vida de modelos y manifiesto de referencia VPC-SC
        ciclo = cumplimiento.auditar_ciclo_vida_modelos(dias_alerta_preventiva=3650)
        self.assertGreaterEqual(ciclo["modelos_con_metadatos_ciclo_vida"], 1)
        ruta_vpc = db.ROOT / "infra" / "vpc_sc_referencia.yaml"
        self.assertTrue(ruta_vpc.is_file())
        self.assertIn("aiplatform.googleapis.com", ruta_vpc.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
