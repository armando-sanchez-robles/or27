"""Prueba real opt-in del modelo local cuantizado y sqlite-vec."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from evaluacion.recursos import medir_proceso
from . import estado as db, memoria


class EmbeddingsReales(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        cache = (Path(__file__).resolve().parent.parent / "datos" / "modelos" / "fastembed").resolve()
        self.enterContext(patch.object(db, "DB", base / "test.sqlite"))
        self.enterContext(patch.object(db, "TASKS", base / "tareas"))
        self.enterContext(patch.dict(os.environ, {"OR27_EMBEDDINGS": "1", "OR27_FASTEMBED_CACHE": str(cache)}))
        permitido, motivo = memoria.embeddings_permitidos()
        self.assertTrue(permitido, f"Embeddings no disponibles: {motivo}")
        db.iniciar()
        memoria.iniciar()
        self.tid = db.crear("Analiza las cancelaciones")
        t = db.obtener(self.tid)
        t["flujo"]["proyecto"] = "proyecto-real"
        db.actualizar(t)

    def test_recuperacion_semantica_real(self):
        t = db.obtener(self.tid)
        archivos = [
            {"ruta": "reservas/politicas.py", "contenido": "def porcentaje_reembolso(horas):\n    if horas >= 24:\n        return 100\n    if horas >= 2:\n        return 50\n    return 0\n"},
            {"ruta": "ventas/formato.py", "contenido": "def formato_moneda(valor):\n    return f'{valor:.2f}'\n"},
            {"ruta": "inventario/stock.py", "contenido": "def unidades_disponibles(producto):\n    return producto.stock\n"}]
        resultado = memoria.sincronizar(t, archivos)
        self.assertEqual(resultado["embeddings"], "correcto", resultado)
        encontrados, _ = memoria.recuperar("proyecto-real", "¿cuánto dinero devuelven si aviso justo un día antes?")
        self.assertTrue(encontrados, "No hubo candidatos")
        self.assertEqual(encontrados[0]["ruta"], "reservas/politicas.py", encontrados)
        self.assertIn(encontrados[0]["origen"], ("hibrido", "vector"))
        with memoria.conexion() as conn:
            self.assertTrue(memoria.cargar_vec(conn))
            self.assertGreater(conn.execute("SELECT COUNT(*) FROM vec_chunks").fetchone()[0], 0)

    def test_pico_de_memoria_del_trabajador(self):
        consulta = json.dumps({"accion": "consulta", "texto": "reembolso por cancelación"}).encode()
        r = medir_proceso([sys.executable, "-B", "-X", "utf8", "-m", "app.memoria_worker",
                           "--db", str(memoria.ruta_db())], consulta, 60)
        self.assertEqual(r["codigo"], 0, r)
        datos = json.loads(r["salida"].strip().splitlines()[-1])
        self.assertTrue(datos["ok"], datos)
        self.assertEqual(len(datos["vector"]), 384)
        self.assertLessEqual(r["pico_mib"], 512, r)


if __name__ == "__main__":
    unittest.main(verbosity=2)
