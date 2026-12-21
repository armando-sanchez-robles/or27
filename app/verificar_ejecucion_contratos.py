import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from . import ejecucion_contratos as c, motor


def archivo(ruta, contenido):
    return {"ruta": ruta, "contenido": contenido}


class ContratosEjecucion(unittest.TestCase):
    def test_manifiesto_pytest_y_hash_estable(self):
        archivos = [archivo("requirements.txt", "Flask==3.0.3\npytest==8.3.3\n"), archivo("app.py", "import flask\n")]
        manifest = c.manifiesto_para(archivos)
        self.assertEqual(manifest["pruebas"]["framework"], "pytest")
        self.assertEqual(manifest["dependencias"]["modo"], "resolver_wheels")
        self.assertEqual(c.hash_manifiesto(manifest), c.hash_manifiesto(dict(manifest)))

    def test_detecta_pytest_por_import_y_unittest_independiente(self):
        self.assertEqual(c.detectar_framework([archivo("tests/test_x.py", "import pytest\n")]), "pytest")
        self.assertEqual(c.detectar_framework([archivo("tests/test_x.py", "import unittest\n")]), "unittest")
        self.assertEqual(c.detectar_framework([archivo("tests/test_x.py", "import pytest\n")], True), "unittest")

    def test_manifiesto_sin_dependencias(self):
        manifest = c.manifiesto_para([archivo("pruebas.py", "import unittest\n")])
        self.assertEqual(manifest["dependencias"], {"archivo": "", "modo": "sin_dependencias"})

    def test_manifiesto_ignora_comentarios_y_conserva_pytest(self):
        comentarios = "# Sin dependencias externas\n\n  # Solo biblioteca estándar\n"
        manifest = c.manifiesto_para([archivo("requirements.txt", comentarios), archivo("test_x.py", "import unittest\n")])
        self.assertEqual(manifest["dependencias"], {"archivo": "", "modo": "sin_dependencias"})
        manifest_pytest = c.manifiesto_para([archivo("requirements.txt", comentarios), archivo("test_x.py", "import pytest\n")])
        self.assertEqual(manifest_pytest["dependencias"], {"archivo": "requirements.txt", "modo": "resolver_wheels"})
        self.assertEqual(manifest_pytest["pruebas"]["framework"], "pytest")

    def test_manifiesto_web_tiene_arranque_y_log_cerrados(self):
        plan = [{"titulo": "Backend", "instruccion": "API JSON", "rutas": ["app.py"]},
                {"titulo": "Interfaz", "instruccion": "HTML", "rutas": ["static/index.html"]}]
        self.assertTrue(c.es_app_web(plan))
        self.assertFalse(c.es_app_web([{"rutas": ["app.py"], "titulo": "Utilidad", "instruccion": "CLI"}]))
        self.assertTrue(c.es_app_web(
            [{"titulo": "Pruebas", "instruccion": "Corrige tests", "rutas": ["tests/test_app.py"]}],
            [archivo("app.py", "import os\n"), archivo("static/index.html", "<html></html>")]))
        manifest = c.manifiesto_para([archivo("app.py", "import os\n")], arranque_web=True)
        self.assertEqual(manifest["arranque"], {"tipo": "web_python", "entrada": "app.py"})
        self.assertIn("servidor.log", manifest["salidas"])
        manifest["arranque"]["entrada"] = "otro.py"
        with self.assertRaises(c.ErrorEjecucion):
            c.validar_manifiesto(manifest)

    def test_manifiesto_rechaza_framework_y_campos_desconocidos(self):
        manifest = c.manifiesto_para([archivo("pruebas.py", "import unittest\n")])
        manifest["pruebas"]["framework"] = "robot"
        with self.assertRaises(c.ErrorEjecucion) as ctx:
            c.validar_manifiesto(manifest)
        self.assertEqual(ctx.exception.categoria, "contrato_invalido")
        manifest = c.manifiesto_para([archivo("pruebas.py", "import unittest\n")])
        manifest["comando"] = "sh"
        with self.assertRaises(c.ErrorEjecucion):
            c.validar_manifiesto(manifest)

    def test_limites_y_salidas_son_cerrados(self):
        manifest = c.manifiesto_para([archivo("pruebas.py", "import unittest\n")])
        manifest["limites"]["segundos"] = 601
        with self.assertRaises(c.ErrorEjecucion):
            c.validar_manifiesto(manifest)
        manifest = c.manifiesto_para([archivo("pruebas.py", "import unittest\n")])
        manifest["salidas"] = ["resultado.json"]
        with self.assertRaises(c.ErrorEjecucion):
            c.validar_manifiesto(manifest)

    def test_requirements_acepta_paquetes_y_versiones(self):
        self.assertTrue(c.validar_requirements("# comentario\nFlask==3.0.3\nrequests[security]>=2.0\npytest==8.3.3 # fijado\n"))

    def test_requirements_rechaza_fuentes_y_opciones(self):
        for requisito in ("git+https://example.invalid/repo", "-e .", "--index-url https://example.invalid", "paquete @ file:///tmp/x", "paquete; python_version>'3.12'", "paquete==1.0 \\"):
            with self.subTest(requisito=requisito), self.assertRaises(c.ErrorEjecucion):
                c.validar_requirements(requisito)

    def test_junit_suma_suites_y_fallos(self):
        datos = b"<testsuites><testsuite tests='2' failures='1' errors='0' skipped='0'/><testsuite tests='3' failures='0' errors='1' skipped='1'/></testsuites>"
        self.assertEqual(c.analizar_junit(datos), {"pruebas_descubiertas": 5, "pruebas_ejecutadas": 4,
                                                   "pruebas_fallidas": 1, "errores": 1, "omitidas": 1})

    def test_junit_acepta_cero_pero_rechaza_incoherencia(self):
        self.assertEqual(c.analizar_junit(b"<testsuite tests='0' failures='0' errors='0' skipped='0'/>")["pruebas_descubiertas"], 0)
        with self.assertRaises(c.ErrorEjecucion):
            c.analizar_junit(b"<testsuite tests='1' failures='2' errors='0' skipped='0'/>")

    def test_junit_distingue_descubrimiento_ejecucion_y_preparacion(self):
        datos = (b"<testsuite tests='1' discovered='5' executed='0' failures='0' errors='1' skipped='0'>"
                 b"<testcase classname='OR27.preparacion' name='setUpClass demo.T'>"
                 b"<error message='no inicia'/></testcase></testsuite>")
        self.assertEqual(c.analizar_junit(datos), {
            "pruebas_descubiertas": 5, "pruebas_ejecutadas": 0,
            "pruebas_fallidas": 0, "errores": 1, "omitidas": 0})
        with self.assertRaises(c.ErrorEjecucion):
            c.analizar_junit(b"<testsuite tests='1' discovered='0' executed='1' errors='0'/>")

    def test_junit_rechaza_dtd_malformado_y_raiz_incorrecta(self):
        for datos in (b"<!DOCTYPE testsuite><testsuite tests='0'/>", b"<testsuite>", b"<otro/>"):
            with self.subTest(datos=datos), self.assertRaises(c.ErrorEjecucion):
                c.analizar_junit(datos)

    def test_categorias_mantienen_mapping(self):
        for categoria, esperado in c.OK_CATEGORIA.items():
            with self.subTest(categoria=categoria):
                actual = c.resultado(categoria, "detalle", trabajo_id="x")
                self.assertEqual(actual["ok"], esperado)
                self.assertEqual(actual["categoria"], categoria)
                self.assertEqual(actual["trabajo_id"], "x")

    def test_normaliza_resultados_heredados(self):
        self.assertEqual(c.normalizar_resultado({"ok": True, "salida": "OK"})["categoria"], "exito")
        self.assertEqual(c.normalizar_resultado({"ok": False, "error": "rojo"})["categoria"], "pruebas_fallidas")
        self.assertEqual(c.normalizar_resultado({"ok": None, "error": "No se descubrieron pruebas unittest."})["categoria"], "sin_pruebas")
        self.assertEqual(c.normalizar_resultado({"ok": None, "error": "Docker no disponible"})["categoria"], "infraestructura")

    def test_normaliza_cero_pruebas_y_limpieza_pendiente(self):
        actual = c.normalizar_resultado({"ok": True, "pruebas_descubiertas": 0})
        self.assertIsNone(actual["ok"])
        self.assertEqual(actual["categoria"], "sin_pruebas")
        actual = c.normalizar_resultado({"ok": True, "categoria": "exito", "estado": "terminado_con_limpieza_pendiente", "limpieza": "pendiente"})
        self.assertIsNone(actual["ok"])
        self.assertEqual(actual["categoria"], "infraestructura")

    def test_categoria_desconocida_es_rechazada(self):
        with self.assertRaises(ValueError):
            c.resultado("desconocida")
        with self.assertRaises(ValueError):
            c.normalizar_resultado({"ok": True, "categoria": "desconocida"})

    def test_aprobacion_exige_evidencia_del_productor(self):
        tarea = {"id": "tarea-x", "request": "Crea una app", "flujo": {
            "modo": "texto", "ronda": 1, "actual": "Crea una app", "criterios": [], "entregas": {}}}
        tarea["plan"] = [{"rutas": ["app.py"]}]
        with patch.object(motor, "guardar_juicio") as juicio:
            motor.dictaminar(tarea, object(), [], contexto={"pruebas": [{"ok": None, "error": "sin motor"}]},
                             proyecto=[], independiente={"ok": True})
        self.assertEqual(juicio.call_args.args[1]["veredicto"], "INCIERTO")
        self.assertIn("productor", juicio.call_args.args[1]["evidencia"])

    def test_evento_sin_evidencia_no_se_registra_como_correcto(self):
        tarea = {"id": "tarea-x", "flujo": {"ronda": 1, "pruebas": []}}
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(motor.db, "TASKS", Path(tmp) / "tareas"), \
                patch.object(motor.db, "actualizar"), \
                patch.object(motor.db, "registrar") as registrar, \
                patch.object(motor.ejecucion, "ejecutar_proyecto", return_value={
                    "ok": None, "salida": "", "error": "Docker no está disponible", "motor": "Docker"}):
            motor.probar_proyecto(tarea, [archivo("test_x.py", "import unittest\n")])
        self.assertEqual(registrar.call_count, 1)
        self.assertEqual(registrar.call_args.args[-1].codigo, "evidencia")
    def test_probar_proyecto_detecta_web_por_archivos_actuales(self):
        tarea = {"id": "tarea-web", "plan": [{"rutas": ["tests/test_app.py"]}],
                 "flujo": {"ronda": 1, "pruebas": []}}
        archivos = [archivo("app.py", "import os\n"), archivo("static/index.html", "<html></html>"),
                    archivo("tests/test_app.py", "import unittest\n")]
        with tempfile.TemporaryDirectory() as tmp, \
                patch.dict(os.environ, {"OR27_MOTOR_PRUEBAS": "azure", "OR27_AZURE_PIPELINE": "build-v1"}), \
                patch.object(motor.db, "TASKS", Path(tmp) / "tareas"), \
                patch.object(motor.db, "actualizar"), patch.object(motor.db, "registrar"), \
                patch.object(motor.ejecucion, "ejecutar_proyecto", return_value={
                    "ok": True, "salida": "OK", "error": "", "motor": "Azure ACI · Python 3.13"}) as ejecutar:
            motor.probar_proyecto(tarea, archivos)
        self.assertTrue(ejecutar.call_args.kwargs["arranque_web"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
