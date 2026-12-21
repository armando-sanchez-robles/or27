import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from app import azure_recursos as recursos
from . import ejecutar
from . import azure_oraculos


class OraculosRemotos(unittest.TestCase):
    def test_paquete_incluye_dependencias_y_excluye_detalles(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            (raiz / "proyecto").mkdir()
            (raiz / "entrega").mkdir()
            (raiz / "proyecto" / "precios_nuevos.py").write_text("def total_linea(): pass\n")
            (raiz / "entrega" / "precios_nuevos.py").write_text("def total_linea(): pass\n")
            (raiz / "detalle.json").write_text('{"historial": "no se envía"}')
            archivos = azure_oraculos.OraculosAzure()._archivos({"oraculo": "N1.py"}, raiz, 1)
        rutas = {a["ruta"] for a in archivos}
        self.assertIn("caso/proyecto/precios_nuevos.py", rutas)
        self.assertIn("caso/entrega/precios_nuevos.py", rutas)
        self.assertIn("oraculos/comun.py", rutas)
        self.assertIn("oraculos/C1.py", rutas)
        self.assertIn("oraculos/N1.py", rutas)
        self.assertFalse(any("detalle.json" in ruta for ruta in rutas))

    def test_paquete_ignora_binarios_y_pycache_de_oraculos(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            (raiz / "proyecto").mkdir()
            (raiz / "entrega").mkdir()
            fuente = raiz / "oraculos"
            (fuente / "__pycache__").mkdir(parents=True)
            for nombre in ("comun.py", "C1.py", "N1.py"):
                (fuente / nombre).write_text("# oráculo\n")
            (fuente / "__pycache__" / "N1.cpython-313.pyc").write_bytes(b"\xf3\x00\x00\x00")
            with patch.object(azure_oraculos, "ORACULOS", fuente):
                archivos = azure_oraculos.OraculosAzure()._archivos({"oraculo": "N1.py"}, raiz, 1)
        self.assertTrue(all(a["ruta"].endswith(".py") for a in archivos))
        self.assertFalse(any("__pycache__" in a["ruta"] for a in archivos))

    def test_paquete_valida_turno_antes_de_leer(self):
        with self.assertRaises(recursos.ErrorAzure):
            azure_oraculos.OraculosAzure()._archivos({"oraculo": "N1.py"}, Path("/no-existe"), 5)

    def test_mapeo_de_estados_y_recursos(self):
        for resultado, esperado in [
            ({"ok": True, "codigo": 0, "salida": "OK"}, "superado"),
            ({"ok": False, "codigo": 1, "salida": "fallo", "error": "fallo"}, "fallo"),
            ({"ok": False, "codigo": 124, "salida": "plazo", "error": "plazo"}, "no_verificado"),
            ({"ok": None, "codigo": None, "salida": "", "error": "infra"}, "no_verificado"),
        ]:
            with self.subTest(esperado=esperado):
                broker = MagicMock()
                broker.__enter__.return_value = broker
                broker.ejecutar_oraculo.return_value = dict(resultado, motor="Azure ACI · Python 3.13",
                                                              trabajo_id="a" * 32, estado="terminado")
                with patch.object(azure_oraculos.OraculosAzure, "_archivos", return_value=[]), \
                        patch.object(azure_oraculos.recursos, "IntermediarioAzure", return_value=broker):
                    salida = azure_oraculos.OraculosAzure().ejecutar(
                        {"oraculo": "N1.py"}, Path("/caso"), 2)
                self.assertEqual(salida["estado"], esperado)
                self.assertEqual(salida["estado_recursos"], "terminado")
                self.assertEqual(salida["trabajo_id"], "a" * 32)

    def test_wrapper_no_invoca_docker(self):
        backend = MagicMock()
        backend.ejecutar.return_value = {"estado": "superado"}
        with tempfile.TemporaryDirectory() as tmp:
            salida = ejecutar.ejecutar_oraculo(backend, {"oraculo": "N1.py"}, Path(tmp), 1)
        self.assertEqual(salida["estado"], "superado")
        backend.ejecutar.assert_called_once()

    def test_disponibilidad_se_comprueba_antes_de_inferencia(self):
        with patch.object(azure_oraculos.recursos, "disponible", return_value={"disponible": False, "detalle": "sin acceso"}), \
                patch.object(azure_oraculos.azure_provision, "comprobar", side_effect=AssertionError("No debe llamar ARM")):
            with self.assertRaises(RuntimeError):
                azure_oraculos.comprobar_oraculos()


if __name__ == "__main__":
    unittest.main(verbosity=2)
