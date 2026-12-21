import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from . import estado as db, server


class EvidenciasAPI(unittest.TestCase):
    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporal.cleanup)
        base = Path(self.temporal.name)
        self.enter = patch.object(db, "DB", base / "test.sqlite")
        self.enter.start()
        self.addCleanup(self.enter.stop)
        self.tareas = patch.object(db, "TASKS", base / "tareas")
        self.tareas.start()
        self.addCleanup(self.tareas.stop)
        db.iniciar()
        self.tid = db.crear("Valida evidencias")
        relativo = "pruebas/artefactos/turno-1-ronda-1-productor-test.py"
        contenido = b'{"categoria":"exito"}\n'
        ruta = db.TASKS / self.tid / relativo / "resultado.json"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(contenido)
        t = db.obtener(self.tid)
        t["flujo"]["pruebas"] = [{
            "ok": True, "salida": "OK", "error": "", "patron": "test*.py", "turno": 1, "ronda": 1,
            "origen": "productor", "directorio": relativo,
            "evidencias": [{"ruta": "resultado.json", "bytes": len(contenido), "sha256": hashlib.sha256(contenido).hexdigest()}],
        }]
        db.actualizar(t)
        self.ruta = ruta
        self.client = TestClient(server.app)

    def test_descarga_evidencia_valida(self):
        respuesta = self.client.get(f"/api/tareas/{self.tid}/evidencias/1/1/productor/resultado.json")
        self.assertEqual(respuesta.status_code, 200, respuesta.text)
        self.assertEqual(respuesta.content, b'{"categoria":"exito"}\n')

    def test_ruta_desconocida_es_404(self):
        respuesta = self.client.get(f"/api/tareas/{self.tid}/evidencias/1/1/productor/otro.json")
        self.assertEqual(respuesta.status_code, 404)

    def test_evidencia_modificada_es_409(self):
        self.ruta.write_text("{}", encoding="utf-8")
        respuesta = self.client.get(f"/api/tareas/{self.tid}/evidencias/1/1/productor/resultado.json")
        self.assertEqual(respuesta.status_code, 409)


if __name__ == "__main__":
    unittest.main(verbosity=2)
