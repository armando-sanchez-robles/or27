"""Verificación integral de Fase 5: bucle autónomo multi-ronda con detección de ciclos, verificador de cierre final, entropía multi-familia H, estrategias, OpenTelemetry y MAST/pass^k."""
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from evaluacion import confiabilidad_mast as mast
from . import (
    autonomia,
    compuertas,
    contratos,
    estado as db,
    estrategias,
    eventos,
    memoria,
    motor,
    observabilidad,
    proveedores,
    server,
)


def _perfil(cli, modelo, familia, **prioridad):
    return proveedores.Ruta(cli, "1", modelo, familia, modelo, prioridad, ("simulado",))


def _dictamen_req(veredicto, detalle="Evaluación contractual"):
    est = "CUMPLE" if veredicto == "APROBADO" else "FALLA" if veredicto == "RECHAZADO" else "INCIERTO"
    return {
        "veredicto": veredicto,
        "evidencia": detalle,
        "cambios": "" if veredicto == "APROBADO" else "Corregir requisito R1",
        "evaluaciones": [{"id": "R1", "requisito": "Cumplir contrato", "estado": est, "evidencia": detalle}],
    }


class VerificarFase5(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.base = base
        self.enterContext(patch.object(db, "DB", base / "fase5.sqlite"))
        self.enterContext(patch.object(db, "TASKS", base / "tareas"))
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "OR27_DB_BACKEND": "sqlite",
                    "OR27_EMBEDDINGS": "0",
                    "OR27_MOTOR_PRUEBAS": "local",
                    "OR27_MAX_RONDAS": "4",
                },
                clear=False,
            )
        )
        db.iniciar()
        memoria.iniciar()
        eventos.asegurar_tabla_sqlite()

    def test_01_bucle_autonomo_tres_rondas_y_deteccion_ciclo(self):
        perfiles = [
            _perfil("agy", "gemini-4-carbon", "gemini", plan=1, texto=1, codigo=1, complejo=1, revision=2),
            _perfil("claude", "claude-opus-5-5", "claude", texto=2, codigo=2, complejo=2, revision=1),
            _perfil("codex", "gpt-5", "openai", complejo=3, revision=3),
        ]
        self.enterContext(patch.dict(proveedores.RUTAS, {r.clave: r for r in perfiles}, clear=True))

        # Caso A: Progreso real durante 3 rondas hasta alcanzar APROBADO
        tid_ok = db.crear("Redacta una especificación técnica completa en guia.txt")
        versiones = iter(["Borrador v1 incompleto", "Borrador v2 mejorado", "Especificación v3 completa y verificada"])
        veredictos = iter(["RECHAZADO", "RECHAZADO", "APROBADO"])

        def _fake_progresivo(ruta, prompt, schema):
            if schema == contratos.PLAN:
                return {
                    "limite": "",
                    "criterios": ["Cumplir contrato"],
                    "pasos": [{"titulo": "Redactar", "instruccion": "Escribir guia.txt", "tipo": "texto", "rutas": ["guia.txt"]}],
                }, ruta.canonico, 0.01
            if schema == contratos.REVISION_REQUISITOS:
                return _dictamen_req(next(veredictos)), ruta.canonico, 0.01
            return {"archivos": [{"ruta": "guia.txt", "contenido": next(versiones)}]}, ruta.canonico, 0.01

        with patch.object(proveedores, "invocar", side_effect=_fake_progresivo):
            motor.ejecutar(tid_ok)

        t_ok = db.obtener(tid_ok)
        self.assertEqual(t_ok["status"], "completada")
        self.assertEqual(t_ok["veredicto"], "APROBADO")
        self.assertEqual(t_ok["flujo"]["ronda"], 3)
        self.assertEqual(t_ok["flujo"]["convergencia"]["motivo_paro"], "OBJETIVO_ALCANZADO")
        self.assertTrue(t_ok["flujo"]["verificacion_cierre"]["integro"])
        self.assertEqual(
            (db.TASKS / tid_ok / "resultado" / "guia.txt").read_text(encoding="utf-8"),
            "Especificación v3 completa y verificada",
        )

        # Caso B: Ciclo determinista (ronda 2 devuelve el mismo contenido de ronda 1) -> corta en ronda 2 sin gastar rondas 3 y 4
        tid_ciclo = db.crear("Redacta documento estancado en guia.txt")

        def _fake_estancado(ruta, prompt, schema):
            if schema == contratos.PLAN:
                return {
                    "limite": "",
                    "criterios": ["Cumplir contrato"],
                    "pasos": [{"titulo": "Redactar", "instruccion": "Escribir guia.txt", "tipo": "texto", "rutas": ["guia.txt"]}],
                }, ruta.canonico, 0.01
            if schema == contratos.REVISION_REQUISITOS:
                return _dictamen_req("RECHAZADO", "Sigue faltando sección"), ruta.canonico, 0.01
            return {"archivos": [{"ruta": "guia.txt", "contenido": "Contenido idéntico sin avance"}]}, ruta.canonico, 0.01

        with patch.object(proveedores, "invocar", side_effect=_fake_estancado):
            motor.ejecutar(tid_ciclo)

        t_ciclo = db.obtener(tid_ciclo)
        self.assertEqual(t_ciclo["status"], "rechazada")
        self.assertEqual(t_ciclo["flujo"]["ronda"], 2)
        self.assertEqual(t_ciclo["flujo"]["convergencia"]["motivo_paro"], "NO_CONVERGENCIA_ESTADO_REPETIDO")
        self.assertEqual(mast.clasificar_fallo_mast(t_ciclo)["codigo"], "MAST-2.1")

    def test_02_verificador_cierre_final_detecta_discrepancia(self):
        tid = db.crear("Verifica integridad final de entregables")
        t = db.obtener(tid)
        contenido = "Reporte final verificado"
        ruta_res = db.TASKS / tid / "resultado" / "reporte.txt"
        db.guardar(ruta_res, contenido)
        ev_id = db.registrar(
            tid, "Paso 1", "texto", _perfil("agy", "gemini-4", "gemini", texto=1),
            "Prueba", 0.5, "gemini-4", 0.0, None
        )
        t["veredicto"] = "APROBADO"
        t["flujo"]["entregas"]["reporte.txt"] = {
            "modelo": "agy:gemini-4",
            "evento": ev_id,
            "turno": 1,
            "version": 1,
            "sha256": hashlib.sha256(contenido.encode("utf-8")).hexdigest(),
        }
        cierre_ok = autonomia.verificar_cierre_final(t)
        self.assertTrue(cierre_ok["integro"], cierre_ok)

        # Corromper el archivo físico invalida el cierre final
        ruta_res.write_text("Contenido alterado fuera del event_log", encoding="utf-8")
        cierre_mal = autonomia.verificar_cierre_final(t)
        self.assertFalse(cierre_mal["integro"])
        self.assertTrue(any("SHA-256 divergente" in d for d in cierre_mal["discrepancias"]))

    def test_03_consenso_multifamilia_entropia_h_gemini_vs_claude(self):
        # Acuerdo entre Gemini 4 y Claude 5.5 -> H = 0.0, APROBADO
        acuerdo = autonomia.evaluar_consenso_multifamilia([
            {"familia": "gemini", "modelo": "agy:gemini-4-carbon", "veredicto": "APROBADO", "evidencia": "OK"},
            {"familia": "claude", "modelo": "agy:claude-opus-5-5", "veredicto": "APROBADO", "evidencia": "OK"},
        ])
        self.assertEqual(acuerdo["entropia_h"], 0.0)
        self.assertEqual(acuerdo["veredicto_consenso"], "APROBADO")
        self.assertFalse(acuerdo["escalar_a_humano"])

        # Desacuerdo frontal Gemini 4 (APROBADO) vs Claude 5.5 (RECHAZADO) -> H = 1.0 bit -> escala a INCIERTO + GATE_REQUESTED
        perfiles = [
            _perfil("agy", "gemini-4-carbon", "gemini", revision=1),
            _perfil("agy", "claude-opus-5-5", "claude", revision=2),
        ]
        self.enterContext(patch.dict(proveedores.RUTAS, {r.clave: r for r in perfiles}, clear=True))

        tid = db.crear("Decisión frontera de arquitectura")
        t = db.obtener(tid)
        t["plan"] = [{"titulo": "Diseño", "instruccion": "Escribir", "tipo": "texto", "rutas": ["arq.txt"]}]
        t["flujo"].update(criterios=["Cumplir contrato"], consenso_frontera=True, entregas={})
        db.actualizar(t)

        respuestas_jueces = iter([
            (_dictamen_req("APROBADO", "Gemini aprueba"), "gemini-4-carbon", 0.0),
            (_dictamen_req("RECHAZADO", "Claude detecta riesgo"), "claude-opus-5-5", 0.0),
        ])
        with patch.object(proveedores, "invocar", side_effect=lambda r, p, s: next(respuestas_jueces)):
            sel = motor.Selector(t)
            motor.dictaminar(t, sel, [{"ruta": "arq.txt", "contenido": "propuesta"}], contexto={}, fuentes=[], proyecto=[])

        self.assertEqual(t["veredicto"], "INCIERTO")
        self.assertEqual(t["flujo"]["consenso_multifamilia"]["entropia_h"], 1.0)
        self.assertEqual(t["flujo"]["incertidumbre"]["codigo"], "DESACUERDO_MULTIFAMILIA")
        self.assertIn("U-ENTROPIA-H", t["review"])
        tipos_ev = [e["event_type"] for e in eventos.BUS.historial(tid)]
        self.assertIn("GATE_REQUESTED", tipos_ev)

    def test_04_estrategias_politica_egress_y_endpoints_otel_salud(self):
        self.assertEqual(estrategias.REGISTRO.seleccionar("Entrena red con PyTorch y GPU CUDA en Colab").id, "datos_gpu")
        self.assertEqual(estrategias.REGISTRO.seleccionar("Crea una imagen minimalista de un faro").id, "imagen_multimodal")
        self.assertEqual(estrategias.REGISTRO.seleccionar("Analiza", ["grabacion.mp3"]).id, "audio_dsp")
        self.assertEqual(estrategias.REGISTRO.seleccionar("Entrega informe.json de auditoría").id, "informe_auditoria")

        priv = compuertas.asignar_privilegios_minimos("Procesa datos locales")
        pol = observabilidad.PoliticaCapacidadesTarea.para_solicitud(
            priv, {"politica_capacidades": {"egress_allowlist": ["googleapis.com"]}}
        )
        self.assertTrue(pol.validar_url_egress("https://storage.googleapis.com/bucket/a.zip")[0])
        self.assertFalse(pol.validar_url_egress("https://sitio-externo.invalid/exfiltrar")[0])
        self.assertTrue(
            pol.validar_url_egress("https://sitio-externo.invalid/api", {"egress_red": {"decision": "aprobar"}})[0]
        )

        tid = db.crear("Tarea trazada con OpenTelemetry GenAI")
        db.registrar(tid, "Planificación", "plan", _perfil("agy", "gemini-4-carbon", "gemini", plan=1), "Prioridad 1", 1.25, "gemini-4-carbon", 0.0, None)
        eventos.BUS.emitir(tid, "SANDBOX_STATE", {"lane": "cloud_run_job", "state": "ejecutando"})

        with patch.object(server, "encolar", return_value={"id": tid}):
            client = TestClient(server.app)
            r_salud = client.get("/api/salud")
            self.assertEqual(r_salud.status_code, 200)
            datos_salud = r_salud.json()
            self.assertIn("tareas", datos_salud)
            self.assertIn("modelos", datos_salud)
            self.assertGreaterEqual(len(datos_salud["estrategias"]), 6)

            r_otel = client.get(f"/api/tareas/{tid}/otel")
            self.assertEqual(r_otel.status_code, 200)
            spans = r_otel.json()["resourceSpans"][0]["scopeSpans"][0]["spans"]
            nombres = [s["name"] for s in spans]
            self.assertTrue(any(n.startswith("or27.task.") for n in nombres))
            self.assertTrue(any("gen_ai.chat" in n for n in nombres))

    def test_05_confiabilidad_mast_pass_hat_k_y_caos(self):
        self.assertEqual(mast.pass_at_k(5, 5, 3), 1.0)
        self.assertEqual(mast.pass_hat_k(5, 5, 3), 1.0)
        # Con 4 éxitos de 5 corridas: pass@3 = 1.0, pero pass^3 estricto es menor (0.4)
        self.assertEqual(mast.pass_at_k(5, 4, 3), 1.0)
        self.assertLess(mast.pass_hat_k(5, 4, 3), 0.5)

        caos = mast.ejecutar_simulacion_caos()
        self.assertTrue(caos["ok"], caos)
        self.assertTrue(all(caos["escenarios"].values()), caos)


if __name__ == "__main__":
    unittest.main(verbosity=2)
