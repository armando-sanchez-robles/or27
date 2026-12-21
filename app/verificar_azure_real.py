import os
import unittest
from unittest.mock import patch

from . import ejecucion


class ProyectoAzure(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"OR27_MOTOR_PRUEBAS": "azure"}))

    def test_pruebas_verdes_y_aislamiento(self):
        archivos = [{"ruta": "test_aislamiento.py", "contenido": """import os
import unittest
from pathlib import Path

class Pruebas(unittest.TestCase):
    def test_recursos(self):
        self.assertEqual(os.getuid(), 65534)
        self.assertNotIn('OR27_ARTIFACT_URL', os.environ)
        self.assertFalse(any(k.startswith(('AZURE_', 'ARM_', 'MSI_', 'IDENTITY_')) for k in os.environ))
        with self.assertRaises(OSError):
            Path('/trabajo/no-permitido.txt').write_text('x')
        Path('/tmp/or27-ok').write_text('ok')
"""}]
        resultado = ejecucion.ejecutar_proyecto(archivos)
        self.assertTrue(resultado["ok"], resultado)
        self.assertIn("OK", resultado["salida"])
        self.assertEqual(resultado["estado"], "terminado")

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
