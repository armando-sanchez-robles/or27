import shutil
import tempfile
import unittest
from pathlib import Path

from . import ejecutar
from .azure_oraculos import comprobar_oraculos


class OraculosRealesAzure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.backend = comprobar_oraculos()
        cls.caso = next(c for c in ejecutar.cargar_casos()["casos"] if c["id"] == "N1")
        cls.control = ejecutar.BASE / "controles" / "N1"

    def test_n1_cuatro_turnos_superados(self):
        for turno in range(1, 5):
            with self.subTest(turno=turno), tempfile.TemporaryDirectory() as tmp:
                raiz = Path(tmp)
                shutil.copytree(self.control, raiz / "proyecto")
                shutil.copytree(self.control, raiz / "entrega")
                resultado = self.backend.ejecutar(self.caso, raiz, turno)
                self.assertEqual(resultado["estado"], "superado", resultado)
                self.assertEqual(resultado["codigo"], 0)
                self.assertEqual(resultado["estado_recursos"], "terminado")

    def test_estado_inicial_es_rechazado(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            (raiz / "proyecto").mkdir()
            (raiz / "entrega").mkdir()
            resultado = self.backend.ejecutar(self.caso, raiz, 1)
            self.assertEqual(resultado["estado"], "fallo", resultado)
            self.assertNotEqual(resultado["codigo"], 0)
            self.assertEqual(resultado["estado_recursos"], "terminado")


if __name__ == "__main__":
    unittest.main(verbosity=2)
