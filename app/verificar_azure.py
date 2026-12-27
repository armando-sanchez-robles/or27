from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from . import azure_build, azure_provision, azure_recursos as recursos, cli_principales, ejecucion, proveedores
from .azure_recursos import ConfiguracionAzure, ControlAzure, ErrorAzure, IntermediarioAzure, TrabajoAzure
from .seguridad_azure import cargar_secreto, entorno_modelo, guardar_secreto


class CredencialFalsa:
    def get_token(self, scope):
        return type("Token", (), {"token": "TOKEN-SENSIBLE"})()


class ControlFalso:
    def __init__(self, salida="Ran 1 test\nOK\n", codigo=0, fallo_crear=False):
        self.salida = salida
        self.codigo = codigo
        self.fallo_crear = fallo_crear
        self.subido = b""
        self.borrado_grupo = False
        self.borrado_blob = False
        self.cuerpo = None

    def close(self):
        pass

    def comprobar_presupuesto(self):
        return 0.0

    def subir_entrada(self, trabajo, datos):
        self.subido = datos

    def url_temporal(self, trabajo):
        return "https://example.invalid/entrada.zip?sig=NO-PERSISTIR"

    def crear_grupo(self, trabajo, url, patron):
        if self.fallo_crear:
            raise ErrorAzure("Fallo controlado")
        self.cuerpo = recursos.cuerpo_grupo(CONFIG, trabajo, url, patron)

    def estado_grupo(self, trabajo):
        return {"properties": {"instanceView": {"state": "Succeeded"}, "containers": [
            {"name": "pruebas", "properties": {"instanceView": {"currentState": {
                "state": "Terminated", "exitCode": self.codigo}}}}]}}

    def registros(self, trabajo, contenedor="pruebas"):
        return self.salida if contenedor == "pruebas" else ""

    def borrar_grupo(self, trabajo):
        self.borrado_grupo = True

    def borrar_entrada(self, trabajo):
        self.borrado_blob = True


CONFIG = ConfiguracionAzure("00000000-0000-0000-0000-000000000001", "rg-or27-lab-centralus",
                            "centralus", "or27labaaaaaaaaaa")


def trabajo(especificacion=None):
    identificador = "a" * 32
    return TrabajoAzure(identificador, "or27-j" + "a" * 20, identificador + "/entrada.zip", time.time(), 60,
                        especificacion or {})


class PruebasAzure(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.base = Path(temporal.name)
        self.enterContext(patch.dict(os.environ, {"OR27_WORKDIR": str(self.base),
                                                  "OR27_AZURE_VERIFICAR_COSTE": "0",
                                                  "OR27_AZURE_LOCK": str(self.base / "bloqueo.lock"),
                                                  "OR27_AZURE_LOCK_WAIT": "0.1"}))
        recursos._ACTIVOS.clear()
        recursos._COSTE_CACHE.clear()
        self.addCleanup(recursos._ACTIVOS.clear)
        self.addCleanup(recursos._COSTE_CACHE.clear)

    def test_dpapi_cifra_y_recupera(self):
        if os.name != "nt":
            self.skipTest("DPAPI requiere Windows")
        ruta = self.base / "privado" / "credencial.dpapi"
        secreto = {"clientId": "cliente", "clientSecret": "secreto-de-prueba",
                   "tenantId": "tenant", "subscriptionId": "subscription"}
        guardar_secreto(secreto, ruta)
        self.assertNotIn(b"secreto-de-prueba", ruta.read_bytes())
        self.assertEqual(cargar_secreto(ruta), secreto)

    def test_entorno_del_modelo_no_hereda_azure(self):
        entorno = entorno_modelo({"PATH": "conservado", "ANTHROPIC_AUTH_TOKEN": "sesion-proveedor",
                                  "AZURE_CLIENT_SECRET": "secreto", "ARM_ACCESS_KEY": "clave",
                                  "OR27_AZURE_CONFIG": "ruta", "IDENTITY_HEADER": "token"},
                                 self.base / "azure-vacia")
        self.assertEqual(entorno["PATH"], "conservado")
        self.assertEqual(entorno["ANTHROPIC_AUTH_TOKEN"], "sesion-proveedor")
        heredadas = [k for k in entorno if k.startswith(("AZURE_", "ARM_", "IDENTITY_", "OR27_AZURE_"))
                     and k != "AZURE_CONFIG_DIR"]
        self.assertEqual(heredadas, [])
        self.assertEqual(entorno["AZURE_CONFIG_DIR"], str(self.base / "azure-vacia"))
        self.assertEqual(entorno["CLOUDSDK_CONFIG"], str(self.base / "azure-vacia"))
        self.assertEqual(list((self.base / "azure-vacia").iterdir()), [])

    def test_entorno_del_modelo_no_hereda_gcp_ni_db(self):
        entorno = entorno_modelo({
            "PATH": "conservado",
            "GOOGLE_APPLICATION_CREDENTIALS": "C:/secreto/sa.json",
            "GOOGLE_CLOUD_PROJECT": "or27-lab-2026",
            "GOOGLE_API_KEY": "clave-api",
            "GEMINI_API_KEY": "clave-gemini",
            "GCLOUD_PROJECT": "or27-lab-2026",
            "CLOUDSDK_CORE_ACCOUNT": "cuenta-gcp-lab@ejemplo.invalid",
            "VERTEX_LOCATION": "us-central1",
            "OR27_GCP_BUCKET": "gs://privado",
            "PGPASSWORD": "pg-secret",
            "DATABASE_URL": "postgresql://secreto",
            "OR27_DB_DSN": "postgresql://dsn",
        }, self.base / "cloud-vacia")
        self.assertEqual(entorno["PATH"], "conservado")
        prohibidas = ("GOOGLE_", "GCLOUD_", "GEMINI_API_KEY", "VERTEX_", "OR27_GCP_", "PG", "DATABASE_URL", "OR27_DB_")
        heredadas = [k for k in entorno if k.startswith(prohibidas)]
        self.assertEqual(heredadas, [])
        self.assertEqual(entorno["CLOUDSDK_CONFIG"], str(self.base / "cloud-vacia"))
        self.assertNotIn("CLOUDSDK_CORE_ACCOUNT", entorno)

    def test_adaptador_invoca_con_entorno_filtrado(self):
        ruta = proveedores.RUTAS["claude:sonnet"]
        captura = {}
        final = {"type": "result", "subtype": "success", "is_error": False,
                 "structured_output": {"texto": "ok"}, "modelUsage": {ruta.canonico: {}}}
        def ejecutar(*args, **kwargs):
            captura.update(kwargs)
            return subprocess.CompletedProcess(args[0], 0, json.dumps(final).encode(), b"")
        with patch.object(proveedores.subprocess, "run", side_effect=ejecutar), \
                patch.dict(os.environ, {"AZURE_CLIENT_SECRET": "no-heredar"}):
            proveedores.invocar(ruta, "prompt", {"type": "object"})
        self.assertNotIn("AZURE_CLIENT_SECRET", captura["env"])
        self.assertTrue(captura["env"]["AZURE_CONFIG_DIR"].endswith("azure-sin-sesion"))

    def test_limpieza_temporal_no_invalida_respuestas(self):
        ruta = proveedores.RUTAS["claude:sonnet"]
        final = {"type": "result", "subtype": "success", "is_error": False,
                 "structured_output": {"texto": "ok"}, "modelUsage": {ruta.canonico: {}}}
        with patch.object(proveedores.subprocess, "run", return_value=subprocess.CompletedProcess(
                ["fake"], 0, json.dumps(final).encode(), b"")), \
                patch.object(proveedores.tempfile, "TemporaryDirectory",
                             wraps=proveedores.tempfile.TemporaryDirectory) as temporal:
            proveedores.invocar(ruta, "prompt", {"type": "object"})
        self.assertTrue(temporal.call_args.kwargs["ignore_cleanup_errors"])

        ruta = next(r for r in proveedores.RUTAS.values() if r.cli == "codex")
        with patch.object(cli_principales, "_preparar", return_value=(["fake"], "")), \
                patch.object(cli_principales, "_leer", return_value=({}, ruta.modelo, None)), \
                patch.object(cli_principales.subprocess, "run", return_value=subprocess.CompletedProcess(
                    ["fake"], 0, b"{}", b"")), \
                patch.object(cli_principales.tempfile, "TemporaryDirectory",
                             wraps=cli_principales.tempfile.TemporaryDirectory) as temporal:
            cli_principales.invocar(ruta, "prompt", {})
        self.assertTrue(temporal.call_args.kwargs["ignore_cleanup_errors"])

    def test_validacion_de_archivos_y_patron(self):
        for archivos in ([{"ruta": "../fuera.py", "contenido": "x"}],
                         [{"ruta": ".env", "contenido": "x"}],
                         [{"ruta": "acceso.PublishSettings", "contenido": "x"}],
                         [{"ruta": None, "contenido": "x"}]):
            with self.assertRaises(ErrorAzure):
                recursos.empaquetar(archivos)
        with self.assertRaises(ErrorAzure):
            recursos.cuerpo_grupo(CONFIG, trabajo(), "https://invalid", "../fuera")

    def test_contenedor_principal_no_recibe_credenciales(self):
        cuerpo = recursos.cuerpo_grupo(CONFIG, trabajo(), "https://storage/entrada?sig=SECRETO", "test*.py")
        self.assertNotIn("identity", cuerpo)
        self.assertNotIn("ipAddress", cuerpo["properties"])
        principal = cuerpo["properties"]["containers"][0]
        self.assertNotIn("SECRETO", json.dumps(principal))
        self.assertNotIn("OR27_ARTIFACT_URL", json.dumps(principal))
        inicial = cuerpo["properties"]["initContainers"][0]["properties"]
        self.assertIn("SECRETO", inicial["environmentVariables"][0]["secureValue"])
        self.assertEqual(principal["properties"]["command"][:5], ["/bin/su", "nobody", "-s", "/bin/sh", "-c"])
        self.assertFalse(principal["properties"].get("securityContext", {}).get("privileged", False))
        self.assertTrue(principal["properties"]["volumeMounts"][0]["readOnly"])

    def test_oraculo_tiene_comando_fijo_y_catalogo_cerrado(self):
        actual = trabajo({"tipo": "oraculo", "nombre": "N1.py", "turno": 4})
        cuerpo = recursos.cuerpo_grupo(CONFIG, actual, "https://storage/entrada?sig=SAS", "test*.py")
        self.assertEqual(cuerpo["tags"]["or27"], "oraculo")
        comando = cuerpo["properties"]["containers"][0]["properties"]["command"][-1]
        self.assertIn("timeout 120", comando)
        self.assertIn("/trabajo/oraculos/N1.py /trabajo/caso 4", comando)
        for operacion in ({"tipo": "oraculo", "nombre": "../N1.py", "turno": 1},
                          {"tipo": "oraculo", "nombre": "comun.py", "turno": 1},
                          {"tipo": "oraculo", "nombre": "N1.py", "turno": 0},
                          {"tipo": "oraculo", "nombre": "N1.py", "turno": 1, "comando": "sh"},
                          {"tipo": "desconocido"}):
            with self.assertRaises(ErrorAzure):
                recursos.validar_operacion(operacion)

    def test_oraculo_conserva_codigo_y_limpieza(self):
        control = ControlFalso("AssertionError: fallo de oráculo\n", 1)
        with IntermediarioAzure(control) as intermediario:
            resultado = intermediario.ejecutar_oraculo(
                [{"ruta": "oraculos/N1.py", "contenido": "print('control')\n"}], "N1.py", 2)
        self.assertFalse(resultado["ok"])
        self.assertEqual(resultado["codigo"], 1)
        self.assertEqual(control.cuerpo["tags"]["or27"], "oraculo")
        self.assertTrue(control.borrado_grupo)
        self.assertTrue(control.borrado_blob)

    def test_acr_credencial_solo_en_pull_del_grupo(self):
        config = replace(CONFIG, registry="or27acrbbbbbbbbbb")
        cuerpo = recursos.cuerpo_grupo(config, trabajo(), "https://storage/entrada?sig=SAS", "test*.py",
                                       ("client-id", "REGISTRY-SECRET"))
        principal = cuerpo["properties"]["containers"][0]
        self.assertNotIn("REGISTRY-SECRET", json.dumps(principal))
        self.assertNotIn("REGISTRY-SECRET", json.dumps(cuerpo["properties"]["initContainers"][0]))
        self.assertEqual(cuerpo["properties"]["imageRegistryCredentials"][0]["password"], "REGISTRY-SECRET")
        self.assertEqual(principal["properties"]["image"], "or27acrbbbbbbbbbb.azurecr.io/library/python:3.13-alpine")
        self.assertNotIn("identity", cuerpo)

    def test_error_http_no_revela_token_ni_sas(self):
        def transporte(metodo, url, cabeceras, cuerpo, plazo):
            mensaje = "sig=SECRETO Bearer TOKEN-SENSIBLE"
            if cuerpo:
                mensaje += " password='BODY-SECRET' secureValue=\"SAS-SECRET\""
            return 403, {}, {"error": {"code": "Denied", "message": mensaje}}
        control = ControlAzure(CONFIG, CredencialFalsa(), transporte)
        for cuerpo in (None, {"password": "BODY-SECRET", "anidado": [{"secureValue": "SAS-SECRET"}]}):
            with self.assertRaises(ErrorAzure) as error:
                control._arm("GET", CONFIG.scope, cuerpo)
            for secreto in ("SECRETO", "TOKEN-SENSIBLE", "BODY-SECRET", "SAS-SECRET"):
                self.assertNotIn(secreto, str(error.exception))

    def test_storage_account_key_tambien_se_filtra(self):
        cuerpo = {"volumes": [{"azureFile": {"storageAccountKey": "CLAVE-MONTAJE"}}]}
        self.assertEqual(recursos._secretos_cuerpo(cuerpo), ["CLAVE-MONTAJE"])
        mensaje = recursos._limpiar_mensaje("storageAccountKey='CLAVE-MONTAJE'")
        self.assertNotIn("CLAVE-MONTAJE", mensaje)

    def test_registros_esperan_a_grupo_no_listo(self):
        respuestas = iter([
            (400, {}, {"error": {"code": "ContainerGroupDeploymentNotReady", "message": "aún no"}}),
            (400, {}, {"error": {"code": "ContainerGroupDeploymentNotReady", "message": "aún no"}}),
            (200, {}, {"content": "OK · turno 1\n"})])
        llamadas = []
        def transporte(*args):
            llamadas.append(args)
            return next(respuestas)
        control = ControlAzure(CONFIG, CredencialFalsa(), transporte)
        with patch.object(recursos.time, "sleep", return_value=None):
            self.assertEqual(control.registros(trabajo()), "OK · turno 1\n")
        self.assertEqual(len(llamadas), 3)

    def test_ciclo_exitoso_limpia_y_no_persiste_sas(self):
        control = ControlFalso()
        with IntermediarioAzure(control) as intermediario:
            resultado = intermediario.ejecutar([{"ruta": "test_ok.py", "contenido": "import unittest\n"}])
        self.assertTrue(resultado["ok"], resultado)
        self.assertTrue(control.borrado_grupo)
        self.assertTrue(control.borrado_blob)
        self.assertFalse(recursos._ACTIVOS)
        guardado = recursos.obtener_trabajo(resultado["trabajo_id"])
        self.assertNotIn("NO-PERSISTIR", json.dumps(guardado))
        self.assertGreater(len(control.subido), 0)

    def test_cero_pruebas_es_falta_de_evidencia(self):
        control = ControlFalso("Ran 0 tests\nNO TESTS RAN\n", 5)
        with IntermediarioAzure(control) as intermediario:
            resultado = intermediario.ejecutar([{"ruta": "pruebas.py", "contenido": "print('ok')\n"}], "pruebas*.py")
        self.assertIsNone(resultado["ok"])
        self.assertIn("No se descubrieron", resultado["error"])

    def test_fallo_tambien_limpia(self):
        control = ControlFalso(fallo_crear=True)
        with IntermediarioAzure(control) as intermediario:
            with self.assertRaises(ErrorAzure):
                intermediario.solicitar([{"ruta": "test_ok.py", "contenido": "import unittest\n"}])
        self.assertFalse(control.borrado_grupo)
        self.assertTrue(control.borrado_blob)
        self.assertFalse(recursos._ACTIVOS)

    def test_bloqueo_compartido_entre_procesos(self):
        codigo = """import os, time
f = open(os.environ['OR27_AZURE_LOCK'], 'a+b')
f.seek(0, 2)
if f.tell() == 0:
    f.write(b'0')
    f.flush()
f.seek(0)
if os.name == 'nt':
    import msvcrt
    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
else:
    import fcntl
    fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
print('listo', flush=True)
time.sleep(10)
"""
        proceso = subprocess.Popen([sys.executable, "-c", codigo], env=os.environ.copy(),
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            self.assertEqual(proceso.stdout.readline().strip(), "listo")
            control = ControlFalso()
            with IntermediarioAzure(control) as intermediario:
                with self.assertRaises(ErrorAzure):
                    intermediario.solicitar([{"ruta": "test_ok.py", "contenido": "import unittest\n"}])
            self.assertEqual(control.subido, b"")
            self.assertFalse(recursos._ACTIVOS)
        finally:
            proceso.kill()
            proceso.wait(timeout=5)
            proceso.stdout.close()
            proceso.stderr.close()

    def test_un_solo_trabajo_activo(self):
        control = ControlFalso()
        with IntermediarioAzure(control) as intermediario:
            actual = intermediario.solicitar([{"ruta": "test_ok.py", "contenido": "import unittest\n"}])
            with self.assertRaises(ErrorAzure):
                intermediario.solicitar([{"ruta": "test_ok.py", "contenido": "import unittest\n"}])
            intermediario.esperar(actual)
        self.assertFalse(recursos._ACTIVOS)

    def test_no_hay_cupo_diario_de_trabajos(self):
        directorio = recursos._directorio_trabajos()
        for numero in range(200):
            (directorio / f"{time.strftime('%Y%m%d', time.gmtime())}-{numero:032x}.json").write_text("{}")
        control = ControlFalso()
        with IntermediarioAzure(control) as intermediario:
            actual = intermediario.solicitar([{"ruta": "test_ok.py", "contenido": "import unittest\n"}])
            intermediario.esperar(actual)
        self.assertTrue(control.subido)

    def test_consulta_de_gasto_y_pausa_en_50_usd(self):
        llamadas = []

        def control_con_coste(coste):
            def transporte(metodo, url, cabeceras, cuerpo, plazo):
                llamadas.append((metodo, url, cuerpo))
                return 200, {}, {"properties": {"nextLink": None,
                    "columns": [{"name": "PreTaxCost"}, {"name": "Currency"}], "rows": [[coste, "USD"]]}}

            return ControlAzure(CONFIG, CredencialFalsa(), transporte)

        self.assertEqual(control_con_coste(49.99).comprobar_presupuesto(), 49.99)
        metodo, url, cuerpo = llamadas[0]
        self.assertEqual(metodo, "POST")
        self.assertTrue(url.startswith("https://management.azure.com" + CONFIG.scope +
                                       "/providers/Microsoft.CostManagement/query?"))
        self.assertIn("api-version=2023-11-01", url)
        self.assertEqual(cuerpo["timeframe"], "MonthToDate")
        self.assertEqual(cuerpo["dataset"]["aggregation"]["totalCost"]["name"], "PreTaxCost")
        recursos._COSTE_CACHE.clear()
        with self.assertRaisesRegex(ErrorAzure, r"50[.]00 USD"):
            control_con_coste(50).comprobar_presupuesto()

    def test_coste_reutiliza_una_lectura_valida_durante_diez_segundos(self):
        llamadas = []

        def transporte(*args):
            llamadas.append(args)
            return 200, {}, {"properties": {"nextLink": None,
                "columns": [{"name": "PreTaxCost"}, {"name": "Currency"}], "rows": [[0.5, "USD"]]}}

        self.assertEqual(ControlAzure(CONFIG, CredencialFalsa(), transporte).comprobar_presupuesto(), 0.5)

        def no_repetir(*args):
            raise AssertionError("Consulta duplicada dentro de la ventana")

        control = ControlAzure(CONFIG, CredencialFalsa(), no_repetir)
        self.assertEqual(control.comprobar_presupuesto(), 0.5)
        self.assertEqual(len(llamadas), 1)
        recursos._COSTE_CACHE[CONFIG.scope] = (time.monotonic() - 11, 0.5)
        with self.assertRaisesRegex(AssertionError, "Consulta duplicada"):
            control.comprobar_presupuesto()

    def test_coste_reintenta_429_respetando_retry_after(self):
        respuestas = iter([
            (429, {"x-ms-ratelimit-microsoft-costmanagement-clienttype-retry-after": "17"},
             {"error": {"message": "Demasiadas solicitudes"}}),
            (200, {}, {"properties": {"nextLink": None,
                "columns": [{"name": "PreTaxCost"}, {"name": "Currency"}], "rows": [[0.25, "USD"]]}}),
        ])

        def transporte(*args):
            return next(respuestas)

        with patch.object(recursos.time, "sleep") as espera:
            control = ControlAzure(CONFIG, CredencialFalsa(), transporte)
            self.assertEqual(control.coste_mensual(), 0.25)
        espera.assert_called_once_with(17.0)
        recursos._COSTE_CACHE.clear()
        llamadas = []

        def limitado(*args):
            llamadas.append(args)
            return 429, {}, {"error": {"message": "Demasiadas solicitudes"}}

        with patch.object(recursos.time, "sleep"):
            with self.assertRaisesRegex(ErrorAzure, "429"):
                ControlAzure(CONFIG, CredencialFalsa(), limitado).coste_mensual()
        self.assertEqual(len(llamadas), 6)

    def test_no_se_crea_un_trabajo_si_el_control_de_gasto_lo_pausa(self):
        from unittest.mock import MagicMock
        control = ControlFalso()
        control.comprobar_presupuesto = MagicMock(side_effect=ErrorAzure("ALERTA DE GASTO Azure: 50.00 USD"))
        bloqueo = object()
        with patch.dict(os.environ, {"OR27_AZURE_VERIFICAR_COSTE": "1"}), \
                patch.object(recursos, "_adquirir_bloqueo", return_value=bloqueo) as adquirir, \
                patch.object(recursos, "_liberar_bloqueo") as liberar, \
                IntermediarioAzure(control) as intermediario:
            with self.assertRaisesRegex(ErrorAzure, "ALERTA DE GASTO"):
                intermediario.solicitar([{"ruta": "test_ok.py", "contenido": "import unittest\n"}])
        adquirir.assert_called_once_with()
        liberar.assert_called_once_with(bloqueo)
        self.assertEqual(control.subido, b"")
        self.assertFalse(recursos._ACTIVOS)

    def test_trabajo_omite_temporalmente_la_consulta_de_coste(self):
        from unittest.mock import MagicMock
        control = ControlFalso()
        control.comprobar_presupuesto = MagicMock(side_effect=AssertionError("No debe consultarse Cost Management"))
        with IntermediarioAzure(control) as intermediario:
            actual = intermediario.solicitar([{"ruta": "test_ok.py", "contenido": "import unittest\n"}])
            intermediario.esperar(actual)
        control.comprobar_presupuesto.assert_not_called()
        self.assertTrue(control.subido)

    def test_configuracion_no_admite_otro_grupo(self):
        ruta = recursos.ruta_configuracion()
        ruta.parent.mkdir(parents=True)
        ruta.write_text(json.dumps({"subscription_id": CONFIG.subscription_id, "resource_group": "labfruscoRecursos",
                                    "location": "centralus", "storage_account": CONFIG.storage_account,
                                    "container": "trabajos", "budget_usd": 50}))
        with self.assertRaises(ErrorAzure):
            recursos.cargar_configuracion()

    def test_limpieza_solo_recursos_etiquetados(self):
        from unittest.mock import MagicMock
        control = MagicMock()
        control.config = CONFIG
        control.__enter__.return_value = control
        control._arm.side_effect = [{"value": [
            {"id": "/scope/aci-etiquetado", "tags": {"or27": "pruebas"}},
            {"id": "/scope/aci-oraculo", "tags": {"or27": "oraculo"}},
            {"id": "/scope/aci-ajeno", "tags": {"or27": "otro"}}]}, {}, {}, {}]
        servicio = MagicMock()
        servicio.__enter__.return_value = servicio
        contenedor = servicio.get_container_client.return_value
        contenedor.list_blobs.return_value = [type("Blob", (), {"name": "antiguo/entrada.zip"})()]
        control._servicio_storage.return_value = servicio
        with patch.object(recursos, "ControlAzure", return_value=control):
            resultado = recursos.limpiar_recursos()
        self.assertEqual(resultado, {"grupos": 2, "blobs": 1})
        borrados = [call.args[1] for call in control._arm.call_args_list if call.args[0] == "DELETE"]
        self.assertEqual(borrados, ["/scope/aci-etiquetado", "/scope/aci-oraculo"])
        contenedor.delete_blob.assert_called_once_with("antiguo/entrada.zip", timeout=60)

    def test_limpieza_no_interrumpe_trabajo_activo(self):
        recursos._ACTIVOS["activo"] = object()
        with patch.object(recursos, "ControlAzure", side_effect=AssertionError("No debe consultar Azure")):
            with self.assertRaises(ErrorAzure):
                recursos.limpiar_recursos()

    def test_selector_de_motor_no_inicia_docker(self):
        esperado = {"ok": True, "salida": "OK", "error": "", "motor": "Azure ACI · Python 3.13", "categoria": "exito"}
        with patch.dict(os.environ, {"OR27_MOTOR_PRUEBAS": "azure"}), \
                patch.object(recursos, "ejecutar_proyecto", return_value=esperado) as remoto, \
                patch.object(ejecucion, "_imagen", side_effect=AssertionError("Docker no debe consultarse")):
            self.assertEqual(ejecucion.ejecutar_proyecto([{"ruta": "test.py", "contenido": "x"}]), esperado)
        remoto.assert_called_once()

    def test_selector_build_v1_usa_nuevo_pipeline(self):
        esperado = {"ok": True, "salida": "OK", "error": "", "motor": "Azure ACI · Python 3.13", "categoria": "exito"}
        with patch.dict(os.environ, {"OR27_MOTOR_PRUEBAS": "azure", "OR27_AZURE_PIPELINE": "build-v1"}), \
                patch.object(azure_build, "ejecutar_proyecto", return_value=dict(esperado)) as remoto, \
                patch.object(ejecucion, "_imagen", side_effect=AssertionError("Docker no debe consultarse")):
            self.assertEqual(ejecucion.ejecutar_proyecto([{"ruta": "test.py", "contenido": "x"}]), esperado)
        remoto.assert_called_once()

    def test_selector_rechaza_pipeline_desconocido(self):
        with patch.dict(os.environ, {"OR27_MOTOR_PRUEBAS": "azure", "OR27_AZURE_PIPELINE": "otro"}), \
                patch.object(ejecucion, "_imagen", side_effect=AssertionError("Docker no debe consultarse")):
            resultado = ejecucion.ejecutar_proyecto([{"ruta": "test.py", "contenido": "x"}])
        self.assertIsNone(resultado["ok"])
        self.assertEqual(resultado["categoria"], "contrato_invalido")

    def test_rol_usa_object_id_con_tipo_service_principal(self):
        llamadas = []
        def az(*args, **kwargs):
            llamadas.append(args)
            if args[:3] == ("ad", "sp", "show"):
                return "object-id"
            return []
        with patch.object(azure_provision, "_az", side_effect=az):
            azure_provision._rol("client-id", "/scope", "Storage Blob Data Contributor")
        creacion = next(args for args in llamadas if args[:3] == ("role", "assignment", "create"))
        self.assertIn("--assignee-object-id", creacion)
        self.assertEqual(creacion[creacion.index("--assignee-object-id") + 1], "object-id")
        self.assertNotIn("client-id", creacion)

    def test_presupuesto_existente_conserva_alertas(self):
        objeto = {"properties": {"amount": "50.0", "timeGrain": "Monthly", "notifications": {
            f"actual_GreaterThan_{umbral}_Percent": {"enabled": True, "threshold": umbral,
                                                      "contactEmails": ["admin@example.invalid"]}
            for umbral in (50, 80, 100)}}}
        self.assertTrue(azure_provision._presupuesto_valido(objeto))
        objeto["properties"]["notifications"]["actual_GreaterThan_80_Percent"]["enabled"] = False
        self.assertFalse(azure_provision._presupuesto_valido(objeto))

    def test_comprobacion_usa_configuracion_tipada(self):
        from unittest.mock import MagicMock
        control = MagicMock()
        control.__enter__.return_value = control
        control._arm.return_value = {"properties": {"provisioningState": "Succeeded"}}
        control.comprobar_presupuesto.side_effect = AssertionError("No debe consultarse Cost Management")
        with patch.object(azure_provision, "cargar_configuracion", return_value=CONFIG), \
                patch.object(azure_provision, "ControlAzure", return_value=control):
            resultado = azure_provision.comprobar()
        self.assertEqual(resultado["estado"], "Succeeded")
        self.assertEqual(resultado["subscription_id"], CONFIG.subscription_id)
        self.assertNotIn("gasto_mensual_usd", resultado)
        self.assertEqual(resultado["presupuesto_usd"], 50)
        control.comprobar_presupuesto.assert_not_called()

    def test_error_de_identidad_no_imprime_secreto(self):
        resultado = subprocess.CompletedProcess(["az"], 1, b"", b"clientSecret=NO-MOSTRAR")
        with patch.object(azure_provision.subprocess, "run", return_value=resultado), \
                patch.object(azure_provision.shutil, "which", return_value="az"):
            with self.assertRaises(azure_provision.ErrorAprovisionamiento) as error:
                azure_provision._az("ad", "sp", "create-for-rbac", sensible=True)
        self.assertNotIn("NO-MOSTRAR", str(error.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
