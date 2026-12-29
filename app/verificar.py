"""Pruebas de regresión aisladas. Ejecutar con python -m app.verificar."""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from . import estado as db
from . import motor
from . import proveedores as cli
from .contratos import PLAN, REVISION_REQUISITOS, ruta_valida
from .server import app
from .selector import candidatos


def paso(nombre="guia.txt"):
    return {"titulo": "Redactar", "instruccion": "Entregar " + nombre, "tipo": "texto", "rutas": [nombre]}


def plan(*nombres):
    return {"limite": "", "criterios": ["Guía completa"], "pasos": [paso(n) for n in nombres or ["guia.txt"]]}


def archivo(texto, nombre="guia.txt"):
    return {"archivos": [{"ruta": nombre, "contenido": texto}]}


def dictamen(v):
    estado = "CUMPLE" if v == "APROBADO" else "FALLA" if v == "RECHAZADO" else "INCIERTO"
    return {"veredicto": v, "evidencia": "Comprobación de la guía", "cambios": "Completar patrones." if v != "APROBADO" else "",
            "evaluaciones": [{"id": "R1", "requisito": "Guía completa", "estado": estado,
                              "evidencia": "Comprobación de la guía"}]}


class Pruebas(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # Incluso con el servidor real en uso, no importar ni migrar la base del usuario.
        base = Path(tmp.name)
        self.enterContext(patch.object(db, "DB", base / "test.sqlite"))
        self.enterContext(patch.object(db, "TASKS", base / "tareas"))
        self.enterContext(patch.dict(os.environ, {k: "" for k in os.environ if k.startswith("OR27_") and k != "OR27_CONFIG_OPERATIVA"}))
        for r in cli.RUTAS.values():
            self.enterContext(patch.dict(cli.RUTAS, {r.clave: cli.Ruta(**{**vars(r), "binario": ("simulado",)})}))
        self.client = self.enterContext(TestClient(app))

    def ejecutar(self, fake, mensaje="Crea un archivo de texto con patrones de diseño.", endpoint="/api/tareas"):
        with patch.object(cli, "invocar", side_effect=fake):
            res = self.client.post(endpoint, json={"mensaje": mensaje})
            self.assertEqual(res.status_code, 200, res.text)
            limite = time.monotonic() + 25.0
            while time.monotonic() < limite:
                t = self.client.get("/api/tareas/" + res.json()["id"]).json()
                if t["status"] not in ("pendiente", "ejecutando"):
                    return t
                time.sleep(.025)
        self.fail("No terminó")

    def test_respaldo_y_correccion(self):
        intentos = []
        largo = "Principio de la guía\n" + "á" * 26000 + "Final"
        def fake(r, prompt, schema):
            intentos.append(r)
            n = len(intentos)
            if n == 1:
                raise cli.Fallo("cuota", "Proveedor saturado")
            if n == 2:
                data = plan()
            if n == 3:
                data = archivo("Apéndice", "otra.md")
            if n == 4:
                data = archivo(largo)
            if n == 5:
                self.assertIn("Principio de la guía", prompt)
                self.assertIn("Final", prompt)
                self.assertNotEqual(intentos[3].clave, r.clave)
                data = dictamen("RECHAZADO")
            if n == 6:
                self.assertIn("Completar patrones", prompt)
                data = archivo("Guía corregida")
            if n == 7:
                self.assertIn("Guía corregida", prompt)
                self.assertNotIn("Apéndice", prompt)
                self.assertNotEqual(intentos[5].clave, r.clave)
                data = dictamen("APROBADO")
            return data, r.canonico, None
        t = self.ejecutar(fake)
        self.assertEqual(t["status"], "completada", t)
        self.assertEqual(t["archivos"], ["guia.txt"])
        self.assertEqual(len(t["flujo"]["dictamenes"]), 2)
        self.assertTrue(all(x.cli != intentos[0].cli for x in intentos[1:]))
        self.assertEqual(self.client.get(f"/api/tareas/{t['id']}/archivo/guia.txt").content, "Guía corregida".encode())
        self.assertEqual(len(list((db.TASKS / t["id"] / "registros").rglob("guia.txt"))), 2)
        (db.TASKS / t["id"] / "resultado/guia.txt").write_text("otra versión", encoding="utf-8")
        self.assertEqual(self.client.get(f"/api/tareas/{t['id']}/archivo/guia.txt").status_code, 409)

    def test_rechazo_e_incertidumbre(self):
        for v, status, llamadas in [("INCIERTO", "incierta", 3), ("RECHAZADO", "rechazada", 5)]:
            def fake(r, prompt, schema):
                return (plan() if schema == PLAN else dictamen(v) if schema == REVISION_REQUISITOS else archivo("incompleto")), r.canonico, None
            t = self.ejecutar(fake)
            self.assertEqual((t["status"], len(t["eventos"])), (status, llamadas))
            self.assertEqual(self.client.post(f"/api/tareas/{t['id']}/reanudar").status_code, 409)

    def test_reanudar_sin_repetir(self):
        def falla(r, prompt, schema):
            if schema == PLAN:
                return plan("uno.txt", "dos.txt"), r.modelo, None
            if "uno.txt" in prompt and "dos.txt" not in prompt:
                return archivo("primero", "uno.txt"), r.modelo, None
            raise cli.Fallo("tiempo", "Límite")
        t = self.ejecutar(falla, "Genera dos documentos")
        self.assertTrue(t["reanudable"])
        self.assertFalse(t["archivos"])
        self.assertEqual(t["plan"][0]["estado"], "completado")
        def continua(r, prompt, schema):
            self.assertNotEqual(schema, PLAN)
            self.assertIn("primero", prompt)
            return (dictamen("APROBADO") if schema == REVISION_REQUISITOS else archivo("segundo", "dos.txt")), r.modelo, None
        t2 = self.ejecutar(continua, endpoint=f"/api/tareas/{t['id']}/reanudar")
        self.assertEqual(t2["archivos"], ["dos.txt", "uno.txt"])
        self.assertEqual(t2["id"], t["id"])
        self.assertEqual(t2["status"], "completada")
        self.assertEqual(t2["snapshots"][0]["status"], "completada")
        self.assertEqual(t2["snapshots"][0]["veredicto"], "APROBADO")
        with db.conexion() as conn:
            estados = {fila["status"] for fila in conn.execute(
                "SELECT status FROM snapshot_revisions WHERE task_id=? AND turno=1", (t["id"],))}
        self.assertEqual(estados, {"error", "completada"})

    def test_recupera_captura_sin_reinferir(self):
        original = motor.conservar
        interrumpida = {"hecha": False}

        def conservar(t, archivos, modelo, evento):
            if not interrumpida["hecha"]:
                interrumpida["hecha"] = True
                raise RuntimeError("Caída simulada después de capturar")
            return original(t, archivos, modelo, evento)

        def primera(r, prompt, schema):
            if schema == PLAN:
                return plan(), r.canonico, None
            return archivo("Contenido recuperado"), r.canonico, None

        with patch.object(motor, "conservar", side_effect=conservar):
            t = self.ejecutar(primera)
        self.assertEqual(t["status"], "error")

        def segunda(r, prompt, schema):
            if schema == REVISION_REQUISITOS:
                return dictamen("APROBADO"), r.canonico, None
            raise AssertionError("Se repitió inferencia a pesar de la captura")

        t2 = self.ejecutar(segunda, endpoint=f"/api/tareas/{t['id']}/reanudar")
        self.assertEqual(t2["status"], "completada", t2)
        self.assertEqual(self.client.get(f"/api/tareas/{t['id']}/archivo/guia.txt").text,
                         "Contenido recuperado")
        pasos = [e for e in t2["eventos"] if "Paso 1" in e["stage"]]
        self.assertEqual(len(pasos), 1)

    def test_doble_reclamo_rechaza_version_obsoleta(self):
        tid = db.crear("Reclamo duplicado")
        primero, segundo = db.obtener(tid), db.obtener(tid)
        anterior = primero["generation"]
        db.actualizar(primero, status="ejecutando")
        with self.assertRaises(db.ConflictoEstado):
            db.actualizar(segundo, status="ejecutando")
        actual = db.obtener(tid)
        self.assertEqual(actual["status"], "ejecutando")
        self.assertEqual(actual["generation"], anterior + 1)

    def test_estado_y_snapshot_se_confirman_juntos(self):
        tid = db.crear("Publicación atómica")
        actual = db.obtener(tid)
        db.actualizar(actual, status="completada", stage="Entrega aprobada",
                      veredicto="APROBADO", snapshot=True)
        snap = db.snapshot(tid, 1)
        self.assertEqual(snap["status"], "completada")
        self.assertEqual(snap["veredicto"], "APROBADO")
        with db.conexion() as conn:
            revision = conn.execute("SELECT revision,status FROM snapshot_revisions WHERE task_id=? AND turno=1 "
                                    "ORDER BY revision DESC LIMIT 1", (tid,)).fetchone()
        self.assertEqual(revision["revision"], db.obtener(tid)["generation"])
        self.assertEqual(revision["status"], "completada")

    def test_resultado_tardio_no_sobrescribe_estado_vigente(self):
        tid = db.crear("Resultado tardío")

        def tardia(r, prompt, schema):
            self.assertEqual(schema, PLAN)
            actual = db.obtener(tid)
            db.actualizar(actual, status="completada", stage="Publicación vigente", veredicto="APROBADO")
            return plan(), r.canonico, None

        with patch.object(cli, "invocar", side_effect=tardia):
            motor.ejecutar(tid)
        actual = db.obtener(tid)
        self.assertEqual(actual["status"], "completada")
        self.assertEqual(actual["stage"], "Publicación vigente")
        self.assertEqual(actual["error"], "")

    def test_rutas_y_contratos(self):
        for n in ("../f", "C:/f", "foo:datos", "sub/CON.txt", "a/../b", "x\\y", "/archivo"):
            with self.assertRaises(cli.Fallo):
                ruta_valida(n)
        for salida in (plan("uno.txt", "dos.txt"), plan("guia.md"), plan("a.txt", "A.txt"), {"pasos": []}):
            t = self.ejecutar(lambda r, p, s: (salida, r.modelo, None))
            self.assertEqual(t["status"], "error")
            self.assertEqual(len(t["eventos"]), 3)
            self.assertFalse(t["archivos"])

    def test_interrupcion_y_limite(self):
        tid = db.crear("Crea una imagen a partir del audio")
        db.actualizar(db.obtener(tid), status="ejecutando")
        db.iniciar()
        t = self.client.get("/api/tareas/" + tid).json()
        self.assertEqual(t["status"], "interrumpida")
        self.assertTrue(t["reanudable"])
        t = self.ejecutar(lambda r, p, s: ({"limite": "Se requiere audio", "pasos": [],
                                          "criterios": []}, r.modelo, None),
                          endpoint=f"/api/tareas/{tid}/reanudar")
        self.assertEqual(t["status"], "bloqueada")
        self.assertEqual(len(t["eventos"]), 1)
        self.assertFalse(t["archivos"])

    def test_historial_por_rol_y_reservas(self):
        tid = db.crear("Prueba de asignación")
        antes = candidatos("texto", (), set())
        self.assertNotIn("claude:fable", [r.clave for _, r, _ in antes])
        preferido = antes[0][1]
        for _ in range(3):
            db.registrar(tid, "Redacción", "texto", preferido, "", 1, "", None,
                         cli.Fallo("cuota", "Sin cuota"))
        self.assertNotEqual(candidatos("texto", (), set())[0][1], preferido)
        self.assertEqual(db.metricas("revision"), {})
        self.assertFalse(any(r.clave == preferido.clave
                             for _, r, _ in candidatos("revision", {preferido.clave}, set())))

    def test_formatos_de_los_transportes(self):
        obj = {"texto": "Diseño"}
        fin = {"type": "result", "subtype": "success", "is_error": False}
        for key, out in [
            ("claude:sonnet", {**fin, "structured_output": obj}),
            ("qwen:qwen3.8-flash", [{"type": "system"}, {**fin, "structured_result": obj}]),
            ("agy:gemini-4-hydrogen-low", {"event":"result","result":{"status":"SUCCESS","response":"{}{}","structured_output":obj}}),
            ("vibe:zai-glm-5-3-flash", [{}, {"role":"assistant","content":[{"type":"text","text":json.dumps(obj)}]}])
        ]:
            ruta = cli.RUTAS[key]
            self.assertEqual(cli.leer(ruta, json.dumps(out))[0], obj)
            with self.assertRaises(cli.Fallo):
                cli.leer(ruta, '{"parcial":{"ok":true}')


if __name__ == "__main__":
    unittest.main(verbosity=2)
