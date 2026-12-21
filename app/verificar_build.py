import hashlib
import io
import json
import os
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from . import azure_build as b, azure_provision, azure_recursos as r, ejecucion_contratos as c

DIGEST = "sha256:" + "a" * 64


def wheel():
    datos = io.BytesIO()
    with zipfile.ZipFile(datos, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("demo-1.0.dist-info/METADATA", "Metadata-Version: 2.1\nName: demo\nVersion: 1.0\n")
    return datos.getvalue()


def config_publica(base):
    scope = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-or27-lab-centralus"
    return {"subscription_id": "00000000-0000-0000-0000-000000000001", "resource_group": "rg-or27-lab-centralus",
            "location": "centralus", "storage_account": "or27labaaaaaaaaaa", "container": "trabajos", "budget_usd": 50,
            "registry": "or27acrbbbbbbbbbb", "build_v1": {"image": "or27acrbbbbbbbbbb.azurecr.io/or27/python-runner@" + DIGEST,
            "subnet_id": scope + "/providers/Microsoft.Network/virtualNetworks/or27/subnets/runner"}}


class ControlFalso:
    def __init__(self, codigo=0, categoria="exito", pruebas=1, fallos=0, errores=0):
        self.config = r.ConfiguracionAzure("00000000-0000-0000-0000-000000000001", "rg-or27-lab-centralus",
                                           "centralus", "or27labaaaaaaaaaa", registry="or27acrbbbbbbbbbb")
        self.registro = ("cliente", "secreto")
        self.codigo, self.categoria, self.pruebas, self.fallos, self.errores = codigo, categoria, pruebas, fallos, errores
        self.blobs, self.cuerpos, self.borrados_grupos, self.borrados_shares, self.borrados_blobs = {}, [], [], [], []
        self.rutas_grupos = []
        self.dependencia_real = None

    def close(self):
        pass

    def _grupo(self, nombre):
        return "/scope/groups/" + nombre

    def _arm(self, metodo, ruta, cuerpo=None, **kwargs):
        if metodo == "PUT":
            self.cuerpos.append(cuerpo)
            self.rutas_grupos.append(ruta)
            return {}
        if metodo == "DELETE":
            self.borrados_grupos.append(ruta)
            return {}
        raise AssertionError((metodo, ruta))

    def subir_blob(self, nombre, datos):
        self.blobs[nombre] = datos

    def descargar_blob(self, nombre):
        if nombre.endswith("dependencias.zip") and self.dependencia_real is not None:
            return self.dependencia_real
        return self.blobs[nombre]

    def borrar_blob(self, nombre):
        self.borrados_blobs.append(nombre)

    def url_blob(self, nombre, escritura=False):
        return "https://example.invalid/" + nombre + "?sig=NO-PERSISTIR"

    def crear_share(self, nombre):
        pass

    def borrar_share(self, nombre):
        self.borrados_shares.append(nombre)

    def clave_storage(self):
        return "CLAVE-DE-PRUEBA"

    def estado_grupo(self, trabajo):
        return {"properties": {"instanceView": {"state": "Succeeded"}, "containers": [
            {"name": "pruebas", "properties": {"instanceView": {"currentState": {"state": "Terminated", "exitCode": self.codigo}}}}]}}

    def registros(self, trabajo):
        return "salida simulada"

    def descargar_evidencias(self, share, destino):
        comando = self.cuerpos[-1]["properties"]["containers"][0]["properties"]["command"]
        hashes = {clave: comando[comando.index(clave) + 1] for clave in
                  ("--manifiesto-sha256", "--proyecto-sha256", "--dependencias-sha256", "--imagen-digest")}
        actual = {"ok": c.OK_CATEGORIA[self.categoria], "categoria": self.categoria, "fase": "terminado", "framework": "unittest",
                  "pruebas_descubiertas": self.pruebas, "pruebas_ejecutadas": self.pruebas,
                  "pruebas_fallidas": self.fallos, "errores": self.errores, "omitidas": 0,
                  "build_ok": True, "supervisor_ok": True, "exit_code": self.codigo,
                  "manifiesto_sha256": hashes["--manifiesto-sha256"], "proyecto_sha256": hashes["--proyecto-sha256"],
                  "dependencias_sha256": hashes["--dependencias-sha256"], "imagen_digest": hashes["--imagen-digest"]}
        destino = Path(destino)
        destino.mkdir(parents=True, exist_ok=True)
        (destino / "resultado.json").write_text(json.dumps(actual), encoding="utf-8")
        (destino / "junit.xml").write_text(
            f"<testsuite tests='{self.pruebas}' failures='{self.fallos}' errors='{self.errores}' skipped='0'/>", encoding="utf-8")
        (destino / "pruebas.log").write_text("OK", encoding="utf-8")
        (destino / "build.log").write_text("BUILD", encoding="utf-8")
        (destino / "servidor.log").write_text("", encoding="utf-8")
        return actual, [{"ruta": "junit.xml", "bytes": 10, "sha256": "x"}]


class BuildLocal(unittest.TestCase):
    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporal.cleanup)
        self.base = Path(self.temporal.name)
        (self.base / "datos").mkdir()
        (self.base / "datos" / "azure-recursos.json").write_text(json.dumps(config_publica(self.base)), encoding="utf-8")
        self.env = patch.dict(os.environ, {"OR27_WORKDIR": str(self.base), "OR27_AZURE_LOCK": str(self.base / "lock"),
                                           "OR27_AZURE_LOCK_WAIT": "0.1"})
        self.env.start()
        self.addCleanup(self.env.stop)
        r._ACTIVOS.clear()
        self.addCleanup(r._ACTIVOS.clear)

    def archivos(self, dependencias=False):
        salida = [{"ruta": "test_simple.py", "contenido": "import unittest\nclass T(unittest.TestCase):\n    def test_ok(self): pass\n"}]
        if dependencias:
            salida.append({"ruta": "requirements.txt", "contenido": "demo==1.0\n"})
        return salida

    def test_runner_sin_resolver_con_evidencias(self):
        control = ControlFalso()
        with b.IntermediarioBuild(control) as intermediario:
            actual = intermediario.ejecutar(self.archivos())
        self.assertTrue(actual["ok"], actual)
        self.assertEqual(actual["categoria"], "exito")
        self.assertEqual(actual["pruebas_descubiertas"], 1)
        self.assertEqual(actual["estado"], "terminado")
        self.assertEqual(len(control.cuerpos), 1)
        self.assertNotIn("OR27_DEPENDENCIAS_URL", json.dumps(control.cuerpos))
        self.assertTrue(control.borrados_grupos)
        self.assertTrue(control.borrados_shares)
        self.assertEqual(r._ACTIVOS, {})

    def test_requirements_solo_comentarios_omite_resolver(self):
        control = ControlFalso()
        archivos = self.archivos() + [{"ruta": "requirements.txt", "contenido": "# Sin dependencias\n\n# Comentario\n"}]
        with b.IntermediarioBuild(control) as intermediario:
            actual = intermediario.ejecutar(archivos)
        self.assertTrue(actual["ok"], actual)
        self.assertEqual(len(control.cuerpos), 1)
        self.assertNotIn("resolver", control.cuerpos[0]["properties"]["containers"][0]["properties"]["command"][0])

    def test_runner_recibe_arranque_web_explicito(self):
        control = ControlFalso()
        archivos = self.archivos() + [
            {"ruta": "app.py", "contenido": "import os\n"},
            {"ruta": "static/index.html", "contenido": "<html></html>\n"}]
        with b.IntermediarioBuild(control) as intermediario:
            actual = intermediario.ejecutar(archivos, arranque_web=True)
        self.assertTrue(actual["ok"], actual)
        comando = control.cuerpos[-1]["properties"]["containers"][0]["properties"]["command"]
        self.assertIn("--arranque-web", comando)

    def test_resolver_y_runner_tienen_grupos_y_redes_separadas(self):
        control = ControlFalso()
        rueda = wheel()
        lock = f"demo==1.0 --hash=sha256:{hashlib.sha256(rueda).hexdigest()}\n"
        control.dependencia_real = b.zip_determinista({"requirements.lock": lock, "wheelhouse/demo-1.0-py3-none-any.whl": rueda})
        with b.IntermediarioBuild(control) as intermediario:
            actual = intermediario.ejecutar(self.archivos(True))
        self.assertTrue(actual["ok"], actual)
        self.assertEqual(len(control.cuerpos), 2)
        resolver, runner = control.cuerpos
        self.assertNotIn("subnetIds", resolver["properties"])
        self.assertIn("subnetIds", runner["properties"])
        self.assertNotEqual(control.rutas_grupos[0], control.rutas_grupos[1])
        self.assertEqual(actual["categoria"], "exito")

    def test_pruebas_fallidas_no_se_convierten_en_infraestructura(self):
        control = ControlFalso(codigo=1, categoria="pruebas_fallidas", pruebas=1, fallos=1)
        with b.IntermediarioBuild(control) as intermediario:
            actual = intermediario.ejecutar(self.archivos())
        self.assertFalse(actual["ok"])
        self.assertEqual(actual["categoria"], "pruebas_fallidas")
        self.assertEqual(actual["estado"], "terminado")

    def test_cero_pruebas_es_falta_de_evidencia(self):
        control = ControlFalso(codigo=2, categoria="sin_pruebas", pruebas=0)
        with b.IntermediarioBuild(control) as intermediario:
            actual = intermediario.ejecutar(self.archivos())
        self.assertIsNone(actual["ok"])
        self.assertEqual(actual["categoria"], "sin_pruebas")

    def test_hash_discrepante_invalida_evidencia_y_limpia(self):
        class ControlInvalido(ControlFalso):
            def descargar_evidencias(self, share, destino):
                actual, evidencias = super().descargar_evidencias(share, destino)
                ruta = Path(destino) / "resultado.json"
                datos = json.loads(ruta.read_text())
                datos["proyecto_sha256"] = "incorrecto"
                ruta.write_text(json.dumps(datos), encoding="utf-8")
                return datos, evidencias
        control = ControlInvalido()
        with b.IntermediarioBuild(control) as intermediario:
            actual = intermediario.ejecutar(self.archivos())
        self.assertIsNone(actual["ok"])
        self.assertEqual(actual["categoria"], "evidencia_invalida")
        self.assertTrue(control.borrados_grupos)
        self.assertTrue(control.borrados_blobs)

    def test_paquete_rechaza_hash_de_wheel_incorrecto(self):
        rueda = wheel()
        datos = b.zip_determinista({"requirements.lock": "demo==1.0 --hash=sha256:" + "0" * 64,
                                    "wheelhouse/demo-1.0-py3-none-any.whl": rueda})
        with self.assertRaises(c.ErrorEjecucion):
            b.validar_paquete(datos, True)

    def test_resolver_fallido_es_dependencia_y_limpia(self):
        control = ControlFalso(codigo=1)
        with b.IntermediarioBuild(control) as intermediario:
            actual = intermediario.ejecutar(self.archivos(True))
        self.assertIsNone(actual["ok"])
        self.assertEqual(actual["categoria"], "dependencia_no_soportada")
        self.assertEqual(len(control.cuerpos), 1)
        self.assertTrue(control.borrados_grupos)
        self.assertTrue(control.borrados_blobs)

    def test_timeout_tambien_limpia(self):
        control = ControlFalso()
        with patch.object(b.IntermediarioBuild, "_esperar_grupo", side_effect=c.ErrorEjecucion("timeout", "plazo")):
            with b.IntermediarioBuild(control) as intermediario:
                actual = intermediario.ejecutar(self.archivos())
        self.assertIsNone(actual["ok"])
        self.assertEqual(actual["categoria"], "timeout")
        self.assertTrue(control.borrados_grupos)
        self.assertTrue(control.borrados_shares)

    def test_limpieza_pendiente_es_infraestructura(self):
        class ControlLimpieza(ControlFalso):
            def borrar_blob(self, nombre):
                raise r.ErrorAzure("fallo de limpieza")
        control = ControlLimpieza()
        with b.IntermediarioBuild(control) as intermediario:
            actual = intermediario.ejecutar(self.archivos())
        self.assertIsNone(actual["ok"])
        self.assertEqual(actual["categoria"], "infraestructura")
        self.assertEqual(actual["estado"], "terminado_con_limpieza_pendiente")

    def test_imagen_exige_digest_y_subnet(self):
        datos = config_publica(self.base)
        datos["build_v1"]["image"] = "or27acrbbbbbbbbbb.azurecr.io/or27/python-runner:1"
        (self.base / "datos" / "azure-recursos.json").write_text(json.dumps(datos), encoding="utf-8")
        with self.assertRaises(c.ErrorEjecucion):
            b.imagen(r.ConfiguracionAzure("00000000-0000-0000-0000-000000000001", "rg-or27-lab-centralus",
                                          "centralus", "or27labaaaaaaaaaa", registry="or27acrbbbbbbbbbb"))

    def test_azure_cli_usa_utf8(self):
        captura = {}
        def ejecutar(*args, **kwargs):
            captura.update(kwargs)
            return subprocess.CompletedProcess(args[0], 0, b"{}", b"")
        with patch.object(azure_provision.shutil, "which", return_value="/bin/az"), \
                patch.object(azure_provision.subprocess, "run", side_effect=ejecutar):
            azure_provision._az("account", "show")
        self.assertEqual(captura["env"]["PYTHONIOENCODING"], "utf-8")
        self.assertEqual(captura["env"]["PYTHONUTF8"], "1")

    def test_aprovisionamiento_build_es_acotado(self):
        llamadas = []
        def az(*args):
            llamadas.append(args)
            if args[:2] == ("acr", "build"):
                contexto = Path(args[-1])
                self.assertTrue((contexto / "runner/python/Dockerfile").is_file())
                self.assertTrue((contexto / "app/ejecucion_contratos.py").is_file())
                self.assertFalse((contexto / "tareas").exists())
            if args[:3] == ("acr", "repository", "show"):
                return {"digest": DIGEST}
            if args[:3] == ("network", "vnet", "show"):
                return {}
            if args[:4] == ("network", "vnet", "subnet", "show"):
                return {"id": "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-or27-lab-centralus/providers/Microsoft.Network/virtualNetworks/or27-build-vnet/subnets/runner",
                        "delegations": [{"serviceName": "Microsoft.ContainerInstance/containerGroups"}],
                        "networkSecurityGroup": {"id": "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-or27-lab-centralus/providers/Microsoft.Network/networkSecurityGroups/or27-build-nsg"},
                        "serviceEndpoints": [{"service": "Microsoft.Storage"}]}
            if args[:4] == ("network", "vnet", "subnet", "update"):
                return "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-or27-lab-centralus/providers/Microsoft.Network/virtualNetworks/or27-build-vnet/subnets/runner"
            return {}
        config = ControlFalso().config
        with patch.object(azure_provision, "cargar_configuracion", return_value=config), \
                patch.object(azure_provision, "_az", side_effect=az), \
                patch.object(azure_provision, "_guardar_config") as guardar:
            actual = azure_provision.aprovisionar_build_v1()
        self.assertEqual(actual["build_v1"]["image"], "or27acrbbbbbbbbbb.azurecr.io/or27/python-runner@" + DIGEST)
        self.assertTrue(any(x[:3] == ("acr", "build", "--registry") and "--no-logs" in x for x in llamadas))
        self.assertTrue(any("DenyInternet" in x for x in llamadas))
        self.assertTrue(any(x[:4] == ("network", "vnet", "subnet", "show") for x in llamadas))
        self.assertFalse(any(x[:4] == ("network", "vnet", "subnet", "update") for x in llamadas))
        self.assertFalse(any(x[:3] == ("network", "vnet", "create") for x in llamadas))
        guardar.assert_called_once_with(actual)


if __name__ == "__main__":
    unittest.main(verbosity=2)
