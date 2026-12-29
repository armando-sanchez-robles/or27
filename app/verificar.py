"""Pruebas de regresión aisladas. Ejecutar con python -m app.verificar."""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from . import cola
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


# `Pruebas.ejecutar` no limita la duración total de la tarea (depende de la carga
# de la máquina), sino el tiempo que la tarea pasa sin ningún cambio observable.
# Con la espera entre reintentos anulada (ver `setUp`) no hay pausas legítimas.
PLAZO_SIN_AVANCE_S = 5.0
PLAZO_TOTAL_S = 120.0  # guarda contra un bucle que avanza sin terminar nunca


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
        # Los reintentos durables se reencolan disponibles de inmediato: el calendario
        # 2 s, 4 s… se prueba aparte con reloj inyectado (PruebasTiempoCola).
        self.esperas_pedidas = []
        self.enterContext(patch.object(cola, "RETARDO_REINTENTO", self.sin_espera))
        self.client = self.enterContext(TestClient(app))

    def sin_espera(self, intento, base):
        self.esperas_pedidas.append((intento, base))
        return 0.0

    def ejecutar(self, fake, mensaje="Crea un archivo de texto con patrones de diseño.", endpoint="/api/tareas"):
        with patch.object(cli, "invocar", side_effect=fake):
            res = self.client.post(endpoint, json={"mensaje": mensaje})
            self.assertEqual(res.status_code, 200, res.text)
            inicio = ultimo_avance = time.monotonic()
            visto = None
            while time.monotonic() - ultimo_avance < PLAZO_SIN_AVANCE_S and time.monotonic() - inicio < PLAZO_TOTAL_S:
                t = self.client.get("/api/tareas/" + res.json()["id"]).json()
                if t["status"] not in ("pendiente", "ejecutando"):
                    return t
                foto = json.dumps(t, sort_keys=True, ensure_ascii=False)
                if foto != visto:
                    visto, ultimo_avance = foto, time.monotonic()
                time.sleep(.025)
        self.fail(f"No terminó: {time.monotonic() - ultimo_avance:.1f} s sin avance, {time.monotonic() - inicio:.1f} s en total")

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
        # El fallo transitorio se reintentó dos veces por la cola durable; la espera de cada
        # reintento (2 s y 4 s con la política real) la decidió la política inyectada: ninguna.
        self.assertEqual(self.esperas_pedidas, [(1, 2.0), (2, 2.0)])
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


class PruebasTiempoCola(unittest.TestCase):
    """Reloj y espera entre reintentos de la cola, inyectados: ninguna prueba duerme."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.enterContext(patch.object(db, "DB", base / "test.sqlite"))
        self.enterContext(patch.object(db, "TASKS", base / "tareas"))
        self.enterContext(patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite"}))
        db.iniciar()
        cola.asegurar_tabla_sqlite()
        self.hora = [1_900_000_000.0]
        self.enterContext(patch.object(cola, "RELOJ", lambda: self.hora[0]))

    def avanzar(self, segundos):
        self.hora[0] += segundos

    def test_backoff_exponencial_con_reloj_inyectado(self):
        tid = db.crear("Reintentos con espera creciente")
        job = cola.encolar_trabajo(tid, turno=1, max_attempts=4)
        inicio = time.monotonic()
        for intento, espera in [(1, 2.0), (2, 4.0), (3, 8.0)]:
            reclamado = cola.reclamar_siguiente("w1", lease_seconds=60.0)
            self.assertIsNotNone(reclamado, f"intento {intento}")
            self.assertEqual((reclamado["id"], reclamado["attempt"]), (job["id"], intento))
            self.assertEqual(cola.fallar_trabajo(job["id"], "w1", "fallo transitorio"), "queued")
            self.assertIsNone(cola.reclamar_siguiente("w1"), f"disponible sin esperar tras el intento {intento}")
            self.avanzar(espera - 0.01)
            self.assertIsNone(cola.reclamar_siguiente("w1"), f"disponible antes de {espera} s tras el intento {intento}")
            self.avanzar(0.01)
        ultimo = cola.reclamar_siguiente("w1", lease_seconds=60.0)
        self.assertEqual(ultimo["attempt"], 4)
        self.assertEqual(cola.fallar_trabajo(job["id"], "w1", "fallo definitivo"), "dead_letter")
        self.avanzar(3600.0)
        self.assertIsNone(cola.reclamar_siguiente("w1"))
        self.assertLess(time.monotonic() - inicio, 2.0, "la prueba no debe esperar el backoff en tiempo real")

    def test_base_y_politica_de_espera_sustituibles(self):
        tid = db.crear("Política de espera sustituida")
        job = cola.encolar_trabajo(tid, turno=1, max_attempts=3)
        cola.reclamar_siguiente("w1")
        self.assertEqual(cola.fallar_trabajo(job["id"], "w1", "fallo", base_backoff=10.0), "queued")
        self.avanzar(9.99)
        self.assertIsNone(cola.reclamar_siguiente("w1"))
        self.avanzar(0.01)
        self.assertEqual(cola.reclamar_siguiente("w1")["attempt"], 2)
        pedidos = []

        def fija(intento, base):
            pedidos.append((intento, base))
            return 0.5

        with patch.object(cola, "RETARDO_REINTENTO", fija):
            self.assertEqual(cola.fallar_trabajo(job["id"], "w1", "fallo"), "queued")
        self.assertEqual(pedidos, [(2, 2.0)])
        self.assertIsNone(cola.reclamar_siguiente("w1"))
        self.avanzar(0.5)
        self.assertEqual(cola.reclamar_siguiente("w1")["attempt"], 3)

    def test_lease_vencido_se_recupera_al_avanzar_el_reloj(self):
        tid = db.crear("Lease que vence")
        job = cola.encolar_trabajo(tid, turno=1, max_attempts=2)
        self.assertEqual(cola.reclamar_siguiente("w1", lease_seconds=30.0)["attempt"], 1)
        self.avanzar(29.0)
        self.assertIsNone(cola.reclamar_siguiente("w2"))
        self.assertTrue(cola.latido(job["id"], "w1", lease_seconds=30.0)["activo"])
        self.avanzar(29.0)
        self.assertIsNone(cola.reclamar_siguiente("w2"), "el latido debe extender el lease")
        self.avanzar(2.0)
        recuperado = cola.reclamar_siguiente("w2", lease_seconds=30.0)
        self.assertEqual((recuperado["id"], recuperado["attempt"]), (job["id"], 2))


if __name__ == "__main__":
    unittest.main(verbosity=2)
