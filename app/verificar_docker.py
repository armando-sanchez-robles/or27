"""Controles reales opt-in de ejecución Docker para proyectos."""
import unittest

from . import ejecucion


class ProyectoDocker(unittest.TestCase):
    def test_pruebas_verdes_y_aislamiento(self):
        archivos = [
            {"ruta": "modulo.py", "contenido": "def sumar(a, b):\n    return a + b\n"},
            {"ruta": "test_modulo.py", "contenido": """import tempfile
import unittest
from pathlib import Path
from modulo import sumar

class Pruebas(unittest.TestCase):
    def test_suma(self):
        self.assertEqual(sumar(2, 3), 5)

    def test_tmp(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'ok.txt').write_text('ok')

    def test_solo_lectura(self):
        with self.assertRaises(OSError):
            Path('/trabajo/no-permitido.txt').write_text('x')
"""}]
        resultado = ejecucion.ejecutar_proyecto(archivos)
        self.assertTrue(resultado["ok"], resultado)
        self.assertIn("OK", resultado["salida"])

    def test_cero_pruebas_es_falta_de_evidencia(self):
        archivos = [{"ruta": "pruebas.py", "contenido": "assert 1 + 1 == 2\nprint('Script correcto')\n"}]
        resultado = ejecucion.ejecutar_proyecto(archivos)
        self.assertIsNone(resultado["ok"], resultado)
        self.assertIn("No se descubrieron", resultado["error"])

    def test_prueba_roja_devuelve_fallo_real(self):
        archivos = [{"ruta": "test_fallo.py", "contenido":
            "import unittest\nclass F(unittest.TestCase):\n    def test_fallo(self):\n        self.fail('fallo controlado')\n"}]
        resultado = ejecucion.ejecutar_proyecto(archivos)
        self.assertFalse(resultado["ok"], resultado)
        self.assertIn("fallo controlado", resultado["error"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
