import unittest

from precios_nuevos import aplicar_descuento, resumen_lineas, total_linea


class Precios(unittest.TestCase):
    def test_redondeo(self):
        self.assertEqual(total_linea("2.675", 1, 0), 2.68)

    def test_errores(self):
        with self.assertRaises(ValueError):
            total_linea(-1, 1)
        with self.assertRaises(ValueError):
            aplicar_descuento(100, 101)

    def test_resumen(self):
        datos = [dict(precio=10, cantidad=2, impuesto=.1, descuento=10)]
        self.assertEqual(resumen_lineas(datos)["total"], 19.8)


if __name__ == "__main__":
    unittest.main()
