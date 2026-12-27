import io
import json
import os
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from runner.python import ejecutar as runner, unittest_runner as reporter
from app import ejecucion_contratos as c


class RunnerPython(unittest.TestCase):
    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporal.cleanup)
        self.base = Path(self.temporal.name)
        self.entrada = self.base / "entrada"
        self.entrada.mkdir()
        self.salida = self.base / "output"
        self.wheelhouse = self.base / "wheelhouse"
        self.wheelhouse.mkdir()
        self.hashes = {"manifiesto_sha256": "m", "proyecto_sha256": "p", "dependencias_sha256": "d", "imagen_digest": "i"}

    def escribir(self, nombre, contenido):
        ruta = self.entrada / nombre
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(contenido, encoding="utf-8")

    def ejecutar(self, framework="unittest", patron="test*.py", arranque_web=False):
        return runner.ejecutar(self.entrada, self.salida, self.wheelhouse, framework, patron, 1, self.hashes, 120,
                               arranque_web=arranque_web)

    def test_unittest_verde_genera_evidencias(self):
        self.escribir("test_simple.py", "import unittest\nclass T(unittest.TestCase):\n    def test_ok(self): self.assertTrue(True)\n")
        actual = self.ejecutar()
        self.assertEqual(actual["categoria"], "exito", actual)
        self.assertEqual(actual["pruebas_descubiertas"], 1)
        self.assertEqual(actual["exit_code"], 0)
        self.assertEqual(actual["proyecto_sha256"], "p")
        for nombre in ("resultado.json", "junit.xml", "pruebas.log", "build.log", "servidor.log"):
            self.assertTrue((self.salida / nombre).is_file(), nombre)
        guardado = json.loads((self.salida / "resultado.json").read_text(encoding="utf-8"))
        self.assertEqual(guardado["categoria"], "exito")

    def test_unittest_rojo_es_fallo_funcional(self):
        self.escribir("test_simple.py", "import unittest\nclass T(unittest.TestCase):\n    def test_ok(self): self.fail('rojo')\n")
        actual = self.ejecutar()
        self.assertEqual(actual["categoria"], "pruebas_fallidas", actual)
        self.assertEqual(actual["pruebas_fallidas"], 1)
        self.assertEqual(actual["exit_code"], 1)

    def test_error_setup_class_es_fallo_funcional(self):
        self.escribir("test_simple.py", "import unittest\nclass T(unittest.TestCase):\n"
                      "    @classmethod\n    def setUpClass(cls): raise RuntimeError('preparacion')\n"
                      "    def test_ok(self): pass\n")
        actual = self.ejecutar()
        self.assertEqual(actual["categoria"], "pruebas_fallidas", actual)
        self.assertEqual(actual["pruebas_descubiertas"], 1)
        self.assertEqual(actual["pruebas_ejecutadas"], 0)
        self.assertEqual(actual["errores"], 1)
        xml = (self.salida / "junit.xml").read_text(encoding="utf-8")
        self.assertIn("setUpClass", xml)
        self.assertIn("preparacion", xml)

    def test_descubre_pruebas_anidadas_sin_init(self):
        self.escribir("tests/test_simple.py", "import unittest\nclass T(unittest.TestCase):\n"
                      "    def test_ok(self): self.assertTrue(True)\n")
        actual = self.ejecutar()
        self.assertEqual(actual["categoria"], "exito", actual)
        self.assertEqual(actual["pruebas_descubiertas"], 1)
        self.assertEqual(actual["pruebas_ejecutadas"], 1)

    def test_cero_pruebas_no_es_exito(self):
        self.escribir("test_simple.py", "import unittest\n")
        actual = self.ejecutar()
        self.assertEqual(actual["categoria"], "sin_pruebas", actual)
        self.assertEqual(actual["pruebas_descubiertas"], 0)

    def test_error_de_sintaxis_es_build_fallido(self):
        self.escribir("app.py", "def roto(:\n")
        actual = self.ejecutar()
        self.assertEqual(actual["categoria"], "build_fallido", actual)
        self.assertFalse(actual["build_ok"])

    def test_dependencia_offline_ausente_es_no_soportada(self):
        self.escribir("test_simple.py", "import unittest\nclass T(unittest.TestCase):\n    def test_ok(self): pass\n")
        (self.wheelhouse / "requirements.lock").write_text("paquete-inexistente-or27==99.0\n", encoding="utf-8")
        actual = self.ejecutar()
        self.assertEqual(actual["categoria"], "dependencia_no_soportada", actual)

    def test_timeout_y_evidencia_invalida(self):
        self.escribir("test_simple.py", "import unittest\nclass T(unittest.TestCase):\n    def test_ok(self): pass\n")
        with patch.object(runner, "preparar_build", side_effect=c.ErrorEjecucion("timeout", "plazo agotado")):
            actual = self.ejecutar()
        self.assertEqual(actual["categoria"], "timeout")
        self.assertFalse(actual["supervisor_ok"])

    def test_junit_invalido_es_evidencia_invalida(self):
        self.escribir("test_simple.py", "import unittest\nclass T(unittest.TestCase):\n    def test_ok(self): pass\n")
        with patch.object(runner, "analizar_junit", side_effect=c.ErrorEjecucion("evidencia_invalida", "XML inválido")):
            actual = self.ejecutar()
        self.assertEqual(actual["categoria"], "evidencia_invalida")

    def test_launcher_web_usa_contrato_y_expone_url(self):
        self.escribir("app.py", '''import json
import os
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

db = sqlite3.connect(os.environ["DB_PATH"])
db.execute("create table productos (id integer primary key)")
db.close()

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({"port": os.environ["PORT"]}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *args):
        pass

print("SERVIDOR_LISTO", os.environ["PORT"], flush=True)
ThreadingHTTPServer((os.environ["HOST"], int(os.environ["PORT"])), Handler).serve_forever()
''')
        self.escribir("test_web.py", '''import json
import os
import unittest
import urllib.request
from pathlib import Path

class Web(unittest.TestCase):
    def test_contrato(self):
        with urllib.request.urlopen(os.environ["OR27_BASE_URL"] + "/") as response:
            data = json.load(response)
        self.assertEqual(data["port"], os.environ["PORT"])
        self.assertTrue(Path(os.environ["OR27_DB_PATH"]).is_file())
''')
        actual = self.ejecutar(arranque_web=True)
        self.assertEqual(actual["categoria"], "exito", actual)
        self.assertEqual(actual["arranque"], "correcto")
        self.assertEqual(actual["etapa"], "pruebas")
        self.assertEqual(actual["pruebas_ejecutadas"], 1)
        self.assertIsInstance(actual["puerto"], int)
        self.assertIn("SERVIDOR_LISTO", (self.salida / "servidor.log").read_text(encoding="utf-8"))

    def test_launcher_web_puerto_ignorado_es_fallo_diagnosticable(self):
        self.escribir("app.py", '''from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
    def log_message(self, *args):
        pass

server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
print("OTRO_PUERTO", server.server_port, flush=True)
server.serve_forever()
''')
        self.escribir("test_web.py", "import unittest\nclass T(unittest.TestCase):\n    def test_ok(self): pass\n")
        with patch.object(runner, "READINESS_SEGUNDOS", 1.5 if os.name == "nt" else 0.3):
            actual = self.ejecutar(arranque_web=True)
        self.assertEqual(actual["categoria"], "pruebas_fallidas", actual)
        self.assertEqual(actual["etapa"], "arranque")
        self.assertEqual(actual["arranque"], "fallido")
        self.assertEqual(actual["pruebas_ejecutadas"], 0)
        self.assertEqual(actual["errores"], 1)
        self.assertIsInstance(actual["puerto"], int)
        self.assertIn("HOST y PORT", actual["error"])
        self.assertIn("OTRO_PUERTO", (self.salida / "servidor.log").read_text(encoding="utf-8"))
        conteos = c.analizar_junit((self.salida / "junit.xml").read_bytes())
        self.assertEqual(conteos["errores"], 1)

    def test_launcher_web_salida_anticipada_conserva_log(self):
        self.escribir("app.py", "print('FALLO_DE_ARRANQUE', flush=True)\nraise SystemExit(3)\n")
        self.escribir("test_web.py", "import unittest\nclass T(unittest.TestCase):\n    def test_ok(self): pass\n")
        actual = self.ejecutar(arranque_web=True)
        self.assertEqual(actual["categoria"], "pruebas_fallidas", actual)
        self.assertEqual(actual["etapa"], "arranque")
        self.assertIn("código 3", actual["error"])
        self.assertIn("FALLO_DE_ARRANQUE", (self.salida / "servidor.log").read_text(encoding="utf-8"))

    def test_pytest_y_discrepancia_de_codigo(self):
        self.escribir("test_simple.py", "def test_ok(): pass\n")
        with patch.object(runner, "preparar_build", return_value=None), \
                patch.object(runner, "comando", side_effect=self._pytest_simulado):
            actual = self.ejecutar("pytest")
        self.assertEqual(actual["categoria"], "exito", actual)
        self.assertEqual(actual["pruebas_descubiertas"], 1)

    def test_proceso_fallido_sin_fallos_junit_es_evidencia_invalida(self):
        self.escribir("test_simple.py", "def test_ok(): pass\n")
        self.codigo_pytest = 1
        with patch.object(runner, "preparar_build", return_value=None), \
                patch.object(runner, "comando", side_effect=self._pytest_simulado):
            actual = self.ejecutar("pytest")
        self.assertEqual(actual["categoria"], "evidencia_invalida", actual)

    def _pytest_simulado(self, args, plazo, log=None, cwd=None, env=None):
        destino = next(x.split("=", 1)[1] for x in args if x.startswith("--junitxml="))
        codigo = getattr(self, "codigo_pytest", 0)
        Path(destino).write_text("<testsuite tests='1' failures='0' errors='0' skipped='0'/>", encoding="utf-8")
        if log:
            log.write("1 passed\n" if not codigo else "1 failed\n")
        return codigo, "1 passed\n" if not codigo else "1 failed\n"


class ReporterUnittest(unittest.TestCase):
    def ejecutar(self, contenido):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            modulo = "test_" + uuid.uuid4().hex
            (base / (modulo + ".py")).write_text(contenido, encoding="utf-8")
            suite = unittest.TestLoader().discover(str(base), pattern="test*.py", top_level_dir=str(base))
            descubiertas = suite.countTestCases()
            resultado = unittest.TextTestRunner(
                stream=io.StringIO(), verbosity=0, resultclass=reporter.ResultadoJUnit).run(suite)
            destino = base / "junit.xml"
            reporter.escribir_junit(destino, resultado, descubiertas, 0.1)
            sys.modules.pop(modulo, None)
            return c.analizar_junit(destino.read_bytes()), destino.read_text(encoding="utf-8")

    def test_error_de_modulo_tiene_testcase(self):
        conteos, xml = self.ejecutar("import unittest\ndef setUpModule(): raise RuntimeError('modulo')\n"
                                     "class T(unittest.TestCase):\n    def test_ok(self): pass\n")
        self.assertEqual(conteos["pruebas_descubiertas"], 1)
        self.assertEqual(conteos["pruebas_ejecutadas"], 0)
        self.assertEqual(conteos["errores"], 1)
        self.assertIn("setUpModule", xml)

    def test_error_de_importacion_tiene_testcase(self):
        conteos, xml = self.ejecutar("raise RuntimeError('importacion')\n")
        self.assertEqual(conteos["errores"], 1)
        self.assertIn("importacion", xml)
        self.assertIn("testcase", xml)

    def test_error_de_limpieza_conserva_exito_y_error(self):
        conteos, xml = self.ejecutar("import unittest\nclass T(unittest.TestCase):\n"
                                     "    def test_ok(self): pass\n"
                                     "    @classmethod\n    def tearDownClass(cls): raise RuntimeError('limpieza')\n")
        self.assertEqual(conteos["pruebas_ejecutadas"], 1)
        self.assertEqual(conteos["errores"], 1)
        self.assertIn("test_ok", xml)
        self.assertIn("tearDownClass", xml)

    def test_subtest_fallido_es_coherente(self):
        conteos, xml = self.ejecutar("import unittest\nclass T(unittest.TestCase):\n"
                                     "    def test_ok(self):\n"
                                     "        with self.subTest(valor=1): self.assertEqual(1, 2)\n")
        self.assertEqual(conteos["pruebas_fallidas"], 1)
        self.assertIn("subTest", xml)


if __name__ == "__main__":
    unittest.main(verbosity=2)
