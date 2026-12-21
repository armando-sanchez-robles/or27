import json
import os
from pathlib import Path
import tempfile
import unittest
import uuid
from unittest.mock import patch

from . import azure_build, ejecucion, ejecucion_contratos as contratos

ORIGEN = Path("tareas/20261218-175900-5396c6da5a/proyecto/actual")
SUITE = Path("tareas/20261218-175900-5396c6da5a/verificacion/turno-1-or27_verificacion.py")


def archivos_historicos(independiente=False):
    archivos = [{"ruta": str(ruta.relative_to(ORIGEN).as_posix(),), "contenido": ruta.read_text(encoding="utf-8")}
                for ruta in sorted(ORIGEN.rglob("*")) if ruta.is_file()]
    if independiente:
        archivos.append({"ruta": "or27_verificacion.py", "contenido": SUITE.read_text(encoding="utf-8")})
    return archivos


def archivos_web(respeta_puerto=True):
    puerto = 'int(os.environ["PORT"])' if respeta_puerto else "0"
    app = '''import json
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

server = ThreadingHTTPServer((os.environ["HOST"], PUERTO), Handler)
print("SERVIDOR_AZURE", server.server_address, flush=True)
server.serve_forever()
'''.replace("PUERTO", puerto)
    suite = '''import json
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
'''
    return [{"ruta": "app.py", "contenido": app},
            {"ruta": "or27_verificacion.py", "contenido": suite}]


class BuildAzureReal(unittest.TestCase):
    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporal.cleanup)
        self.evidencias_base = Path("datos/azure-build-real") / uuid.uuid4().hex[:12]
        self.evidencias_base.mkdir(parents=True, exist_ok=True)
        self.enter = patch.dict(os.environ, {"OR27_MOTOR_PRUEBAS": "azure", "OR27_AZURE_PIPELINE": "build-v1"})
        self.enter.start()
        self.addCleanup(self.enter.stop)

    def evidencias(self, nombre):
        return str(self.evidencias_base / nombre)

    def test_app_historica_productor(self):
        resultado = ejecucion.ejecutar_proyecto(archivos_historicos(), "test*.py", self.evidencias("productor"))
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual(resultado["categoria"], "exito")
        self.assertEqual(resultado["pruebas_descubiertas"], 28)
        junit = Path(self.evidencias("productor")) / "junit.xml"
        self.assertEqual(contratos.analizar_junit(junit.read_bytes())["pruebas_descubiertas"], 28)

    def test_app_historica_independiente(self):
        resultado = ejecucion.ejecutar_proyecto(archivos_historicos(True), "or27*_verificacion.py",
                                                self.evidencias("independiente"))
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual(resultado["categoria"], "exito")
        self.assertEqual(resultado["pruebas_descubiertas"], 4)
        self.assertEqual(resultado["pruebas_fallidas"], 0)
        self.assertIn("Ran 4 tests", resultado["salida"])

    def test_requirements_solo_comentarios_real(self):
        archivos = archivos_web() + [{"ruta": "requirements.txt", "contenido": "# Sin dependencias externas\n"}]
        resultado = ejecucion.ejecutar_proyecto(
            archivos, "or27*_verificacion.py", self.evidencias("web-sin-requisitos"), arranque_web=True)
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual(resultado["categoria"], "exito")
        self.assertEqual(resultado["pruebas_ejecutadas"], 1)

    def test_contrato_web_real(self):
        resultado = ejecucion.ejecutar_proyecto(
            archivos_web(), "or27*_verificacion.py", self.evidencias("web-contrato"), arranque_web=True)
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual(resultado["categoria"], "exito")
        self.assertEqual(resultado["arranque"], "correcto")
        self.assertEqual(resultado["pruebas_ejecutadas"], 1)
        log = Path(self.evidencias("web-contrato")) / "servidor.log"
        self.assertIn("SERVIDOR_AZURE", log.read_text(encoding="utf-8"))

    def test_arranque_incompatible_real_es_fallo_diagnosticable(self):
        resultado = ejecucion.ejecutar_proyecto(
            archivos_web(False), "or27*_verificacion.py", self.evidencias("web-arranque"), arranque_web=True)
        self.assertFalse(resultado["ok"], resultado)
        self.assertEqual(resultado["categoria"], "pruebas_fallidas")
        self.assertEqual(resultado["etapa"], "arranque")
        self.assertEqual(resultado["pruebas_ejecutadas"], 0)
        self.assertEqual(resultado["errores"], 1)
        self.assertIsInstance(resultado["puerto"], int)
        self.assertIn("HOST y PORT", resultado["error"])
        log = Path(self.evidencias("web-arranque")) / "servidor.log"
        self.assertIn("SERVIDOR_AZURE", log.read_text(encoding="utf-8"))

    def test_aislamiento_real(self):
        archivos = [{"ruta": "test_aislamiento.py", "contenido": r'''import os, unittest, urllib.request
from pathlib import Path
class Aislamiento(unittest.TestCase):
    def test_aislamiento(self):
        self.assertEqual((os.getuid(), os.getgid()), (65534, 65534))
        with open('/proc/self/status') as f:
            caps = {line.split(':', 1)[0]: line.split(':', 1)[1].strip() for line in f if line.startswith(('CapEff', 'NoNewPrivs'))}
        self.assertEqual(caps['CapEff'], '0000000000000000')
        self.assertEqual(caps['NoNewPrivs'], '1')
        self.assertFalse(any(k.startswith(('AZURE_', 'ARM_', 'MSI_', 'IDENTITY_')) for k in os.environ))
        with self.assertRaises(OSError):
            Path('/input/no-permitido.txt').write_text('x')
        Path('/workspace/or27-ok').write_text('ok')
        with self.assertRaises(Exception):
            urllib.request.urlopen('https://example.com', timeout=2)
        with self.assertRaises(Exception):
            urllib.request.urlopen('http://169.254.169.254/metadata/identity/oauth2/token', timeout=2)
'''}]
        resultado = ejecucion.ejecutar_proyecto(archivos, "test*.py", self.evidencias("aislamiento"))
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual(resultado["pruebas_descubiertas"], 1)

    def test_cero_pruebas_es_falta_de_evidencia(self):
        resultado = ejecucion.ejecutar_proyecto([{"ruta": "pruebas.py", "contenido": "assert True\n"}],
                                                "pruebas*.py", self.evidencias("cero"))
        self.assertIsNone(resultado["ok"], resultado)
        self.assertEqual(resultado["categoria"], "sin_pruebas")

    def test_dependencia_no_soportada(self):
        archivos = [{"ruta": "requirements.txt", "contenido": "git+https://example.invalid/repo.git\n"},
                    {"ruta": "test_x.py", "contenido": "import unittest\n"}]
        resultado = ejecucion.ejecutar_proyecto(archivos, "test*.py", self.evidencias("dependencia"))
        self.assertIsNone(resultado["ok"], resultado)
        self.assertEqual(resultado["categoria"], "dependencia_no_soportada")

    def test_zz_limpieza_final(self):
        eliminados = azure_build.limpiar_recursos_build()
        self.assertIsInstance(eliminados, dict)
        config = azure_build.recursos.cargar_configuracion()
        with azure_build.ControlBuild(config) as control:
            grupos = control._arm("GET", config.scope + "/providers/Microsoft.ContainerInstance/containerGroups").get("value", [])
            self.assertFalse([g for g in grupos if g.get("tags", {}).get("or27") == azure_build.ETIQUETA])
            base = control._base_archivos()
            shares = control._arm("GET", base + "/fileServices/default/shares", api="2025-01-01", esperar=False).get("value", [])
            self.assertFalse([s for s in shares if s.get("name", "").startswith("or27bv1")])
            with control._servicio_storage() as servicio:
                contenedor = servicio.get_container_client(config.container)
                self.assertFalse([b for b in contenedor.list_blobs() if b.name.startswith(azure_build.PREFIJO)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
