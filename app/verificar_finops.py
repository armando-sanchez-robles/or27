"""Suite de verificación offline para Capacidad 6.1 (FinOps para IA, catálogo versionado y contabilidad paralela FOCUS)."""
import ast
import json
from pathlib import Path
import tempfile
import unittest

from . import finops, proveedores


class VerificarFinOps(unittest.TestCase):
    def test_01_catalogo_versionado_valido_y_cero_precios_hardcodeados_en_codigo(self):
        cat = finops.cargar_catalogo_precios()
        self.assertRegex(cat["fecha_vigencia"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertTrue(cat["fuente_oficial_url"].startswith("https://cloud.google.com/"))
        self.assertEqual(cat["moneda"], "USD")
        self.assertEqual(cat["presupuestos_defecto"]["modo_predeterminado"], "simulacion_paralela")

        # Todos los perfiles inventariados en RUTAS deben resolver a una tarifa válida sin excepción
        for clave, ruta in proveedores.RUTAS.items():
            nombre_tarifa, tarifa = finops.resolver_tarifa_modelo(ruta.canonico or ruta.modelo, familia=ruta.familia, catalogo=cat)
            self.assertIn(tarifa["tier_economico"], finops.TIERS_VALIDOS, clave)
            self.assertTrue(nombre_tarifa)

        # Inspección AST: app/finops.py no debe contener constantes flotantes de precios de modelos en el código Python
        ruta_py = Path(finops.__file__)
        arbol = ast.parse(ruta_py.read_text(encoding="utf-8"))
        flotantes_no_triviales = [
            nodo.value
            for nodo in ast.walk(arbol)
            if isinstance(nodo, ast.Constant)
            and isinstance(nodo.value, float)
            and nodo.value not in (0.0, 1.0)
        ]
        self.assertEqual(
            flotantes_no_triviales,
            [],
            f"Se detectaron literales flotantes fijos en app/finops.py en vez de leer precios_modelos.json: {flotantes_no_triviales}",
        )

    def test_02_validacion_rechaza_catalogo_sin_fecha_fuente_o_con_precio_negativo(self):
        base = json.loads(finops.ruta_catalogo_precios().read_text(encoding="utf-8"))

        mal_fecha = dict(base, fecha_vigencia="21-12-2026")
        with self.assertRaises(finops.ErrorCatalogoFinOps):
            finops.validar_catalogo_precios(mal_fecha)

        mal_url = dict(base, fuente_oficial_url="http://sin-tls.local/precios")
        with self.assertRaises(finops.ErrorCatalogoFinOps):
            finops.validar_catalogo_precios(mal_url)

        mal_precio = json.loads(json.dumps(base))
        mal_precio["modelos"]["gemini-3-flash-preview"]["input_por_1m_usd"] = -0.01
        with self.assertRaises(finops.ErrorCatalogoFinOps):
            finops.validar_catalogo_precios(mal_precio)

    def test_03_triple_contabilidad_focus_paralela_y_tramos_contexto_cache_region(self):
        # 1) Llamada por Antigravity Ultra 20x (agy:claude-opus-5-5-low):
        # Calcula el costo equivalente de API directa ($5/1M in, $25/1M out, $0.50/1M cache_read), pero desembolso_neto = $0.00
        res_ultra = finops.calcular_costo_operacion(
            proveedor_cli="agy",
            modelo="claude-opus-5-5-low",
            familia="claude",
            region="global",
            input_tokens=100_000,
            output_tokens=20_000,
            cache_read_tokens=200_000,
        )
        # 0.1M * 5.0 ($0.50) + 0.02M * 25.0 ($0.50) + 0.2M * 0.5 ($0.10)?
        # Ojo: total contexto = 100k + 200k = 300k > 200k -> activa tramo de contexto largo ($10/1M in, $37.5/1M out)!
        self.assertEqual(res_ultra["tramo_contexto"], "largo")
        esperado_largo = (0.1 * 10.0) + (0.02 * 37.5) + (0.2 * 0.5)
        self.assertAlmostEqual(res_ultra["api_equivalente_usd"], esperado_largo, places=6)
        self.assertEqual(res_ultra["gcp_bruto_usd"], 0.0)
        self.assertEqual(res_ultra["desembolso_neto_usd"], 0.0)
        self.assertAlmostEqual(res_ultra["ahorro_ultra_usd"], esperado_largo, places=6)
        self.assertEqual(res_ultra["modalidad_cobertura"], "google_ai_ultra_20x")

        # 2) Llamada directa a Vertex AI en región us-central1 (multiplicador 1.1x) dentro de contexto estándar (<=200k)
        res_vtx = finops.calcular_costo_operacion(
            proveedor_cli="vertex",
            modelo="gemini-2.5-flash-image",
            region="us-central1",
            input_tokens=10_000,
            output_tokens=2_000,
            imagenes_generadas=1,
            cubierto_por_creditos_gcp=True,
        )
        self.assertEqual(res_vtx["tramo_contexto"], "estandar")
        self.assertAlmostEqual(res_vtx["multiplicador_region"], 1.1)
        self.assertGreater(res_vtx["gcp_bruto_usd"], 0.039)
        self.assertEqual(res_vtx["desembolso_neto_usd"], 0.0)
        self.assertEqual(res_vtx["modalidad_cobertura"], "gcp_creditos_100usd")

        # 3) Recarga dinámica cuando cambia un archivo externo de catálogo
        with tempfile.TemporaryDirectory() as tmp:
            ruta_custom = Path(tmp) / "precios.json"
            custom = json.loads(finops.ruta_catalogo_precios().read_text(encoding="utf-8"))
            custom["version_catalogo"] = "2026.12.99-test"
            ruta_custom.write_text(json.dumps(custom), encoding="utf-8")
            cat_cargado = finops.cargar_catalogo_precios(ruta_custom)
            self.assertEqual(cat_cargado["version_catalogo"], "2026.12.99-test")


if __name__ == "__main__":
    unittest.main(verbosity=2)
