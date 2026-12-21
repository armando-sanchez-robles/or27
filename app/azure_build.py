from dataclasses import dataclass, field
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import time
import uuid
import zipfile

from . import azure_recursos as recursos, ejecucion_contratos as contratos
from runner.python import resolver as resolver_py

PREFIJO = "build-v1/"
ETIQUETA = "build-test-v1"
MOTOR = "Azure ACI · Python 3.13"


@dataclass
class TrabajoBuild:
    id: str
    grupo: str
    blob: str
    creado: float
    plazo: int
    especificacion: dict = field(default_factory=dict)
    bloqueo: object = None
    blob_productor: str = ""
    blob_requisitos: str = ""
    blob_salida_url: str = ""
    directorio_evidencias: str = ""
    share: str = ""
    resolver_pendiente: bool = False
    recursos: dict = field(default_factory=dict)
    proyecto_sha: str = ""
    dependencias_sha: str = ""


INICIALIZADOR = r'''
import hashlib, io, os, pathlib, urllib.request, zipfile
for variable_url, variable_hash, destino in (
    ("OR27_PROJECT_URL", "OR27_PROJECT_SHA256", "/input"),
    ("OR27_DEPS_URL", "OR27_DEPS_SHA256", "/wheelhouse"),
):
    url = os.environ.pop(variable_url)
    esperado = os.environ.pop(variable_hash)
    with urllib.request.urlopen(url, timeout=60) as response:
        datos = response.read(100 * 1024 * 1024 + 1)
    if len(datos) > 100 * 1024 * 1024 or hashlib.sha256(datos).hexdigest() != esperado:
        raise ValueError("Paquete inválido")
    base = pathlib.Path(destino)
    base.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(datos)) as paquete:
        for item in paquete.infolist():
            ruta = pathlib.PurePosixPath(item.filename)
            if ruta.is_absolute() or ".." in ruta.parts or item.is_dir() or ((item.external_attr >> 16) & 0o170000) == 0o120000:
                raise ValueError("Entrada inválida")
            target = base.joinpath(*ruta.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with paquete.open(item) as origen, target.open("xb") as salida:
                salida.write(origen.read(item.file_size + 1))
            target.chmod(0o444)
    for directorio in sorted(base.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        if directorio.is_dir():
            directorio.chmod(0o555)
    base.chmod(0o555)
pathlib.Path("/tmp").chmod(0o1777)
'''


def directorio_estado():
    base = Path(os.getenv("OR27_WORKDIR") or Path(__file__).resolve().parent.parent)
    ruta = base / "datos" / "azure-build"
    ruta.mkdir(parents=True, exist_ok=True)
    return ruta


def guardar_estado(trabajo, datos):
    destino = directorio_estado() / (trabajo.id + ".json")
    temporal = destino.with_suffix(".tmp")
    temporal.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporal, destino)


def zip_determinista(archivos):
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as paquete:
        for nombre, contenido in archivos.items():
            info = zipfile.ZipInfo(nombre, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100444 << 16
            paquete.writestr(info, contenido)
    return salida.getvalue()


def validar_paquete(datos, dependencias=False):
    if len(datos) > contratos.LIMITES["bytes_dependencias_comprimidas"]:
        raise contratos.ErrorEjecucion("dependencia_no_soportada", "El paquete supera el máximo comprimido.")
    with zipfile.ZipFile(io.BytesIO(datos)) as paquete:
        vistos = set()
        total = 0
        for item in paquete.infolist():
            ruta = PurePosixPath(item.filename)
            clave = item.filename.casefold()
            if (ruta.is_absolute() or ".." in ruta.parts or item.is_dir() or clave in vistos
                    or ((item.external_attr >> 16) & 0o170000) == 0o120000):
                raise contratos.ErrorEjecucion("evidencia_invalida", "El paquete contiene rutas inválidas.")
            vistos.add(clave)
            total += item.file_size
        if total > contratos.LIMITES["bytes_dependencias_extraidas"]:
            raise contratos.ErrorEjecucion("dependencia_no_soportada", "El paquete supera el máximo extraído.")
        if dependencias:
            if "requirements.lock" not in paquete.namelist():
                raise contratos.ErrorEjecucion("dependencia_no_soportada", "Falta requirements.lock.")
            hashes = resolver_py.hashes_lock(paquete.read("requirements.lock").decode("utf-8"))
            wheels = [x for x in paquete.namelist() if x.endswith(".whl")]
            for nombre in wheels:
                contenido = paquete.read(nombre)
                nombre_paquete, version = resolver_py.metadatos_wheel(contenido, nombre)
                esperado = hashes.get(resolver_py.normalizar_nombre(nombre_paquete))
                if not esperado or esperado[0] != version or hashlib.sha256(contenido).hexdigest() not in esperado[1]:
                    raise contratos.ErrorEjecucion("dependencia_no_soportada", f"Hash o versión incorrecta para {nombre}.")
            if not wheels and paquete.read("requirements.lock").strip():
                raise contratos.ErrorEjecucion("dependencia_no_soportada", "El lock tiene requisitos pero no hay wheels.")
    return hashlib.sha256(datos).hexdigest()


class ControlBuild(recursos.ControlAzure):
    def subir_blob(self, nombre, datos):
        with self._servicio_storage() as servicio:
            servicio.get_blob_client(self.config.container, nombre).upload_blob(datos, overwrite=True, timeout=60)

    def descargar_blob(self, nombre):
        with self._servicio_storage() as servicio:
            return servicio.get_blob_client(self.config.container, nombre).download_blob().readall()

    def borrar_blob(self, nombre):
        try:
            with self._servicio_storage() as servicio:
                servicio.get_blob_client(self.config.container, nombre).delete_blob(timeout=60)
        except Exception as exc:
            raise recursos.ErrorAzure("No se pudo borrar el blob temporal.") from exc

    def url_blob(self, nombre, escritura=False):
        from datetime import datetime, timedelta, timezone
        from azure.storage.blob import BlobSasPermissions, generate_blob_sas
        ahora = datetime.now(timezone.utc)
        with self._servicio_storage() as servicio:
            clave = servicio.get_user_delegation_key(ahora - timedelta(minutes=2), ahora + timedelta(minutes=20))
        permisos = BlobSasPermissions(create=True, write=True) if escritura else BlobSasPermissions(read=True)
        sas = generate_blob_sas(self.config.storage_account, self.config.container, nombre,
                                user_delegation_key=clave, permission=permisos,
                                start=ahora - timedelta(minutes=2), expiry=ahora + timedelta(minutes=20))
        return f"https://{self.config.storage_account}.blob.core.windows.net/{self.config.container}/{nombre}?{sas}"

    def _base_archivos(self):
        return self.config.scope + "/providers/Microsoft.Storage/storageAccounts/" + self.config.storage_account

    def crear_share(self, nombre):
        self._arm("PUT", self._base_archivos() + "/fileServices/default/shares/" + nombre,
                  {"properties": {"shareQuota": 1}, "metadata": {"or27": ETIQUETA}}, api="2025-01-01")

    def borrar_share(self, nombre):
        self._arm("DELETE", self._base_archivos() + "/fileServices/default/shares/" + nombre, api="2025-01-01")

    def clave_storage(self):
        claves = self._arm("POST", self._base_archivos() + "/listKeys", api="2025-01-01", esperar=False)
        return claves["keys"][0]["value"]

    def descargar_evidencias(self, share, destino):
        try:
            from azure.storage.fileshare import ShareClient
            cliente = ShareClient(
                account_url=f"https://{self.config.storage_account}.file.core.windows.net",
                share_name=share,
                credential={"account_name": self.config.storage_account, "account_key": self.clave_storage()},
            )
            esperados = set(contratos.SALIDAS)
            elementos = list(cliente.list_directories_and_files())
            nombres = {item.name for item in elementos}
            if len(elementos) > contratos.LIMITES["archivos_evidencias"] or nombres != esperados:
                raise contratos.ErrorEjecucion("evidencia_invalida", "El catálogo de evidencias no coincide con el esperado.")
            destino = Path(destino)
            destino.mkdir(parents=True, exist_ok=True)
            manifiesto = []
            total = 0
            for nombre in sorted(esperados):
                archivo = cliente.get_file_client(nombre)
                tamano = archivo.get_file_properties().size
                total += tamano
                if tamano > contratos.LIMITES["bytes_por_evidencia"] or total > contratos.LIMITES["bytes_evidencias"]:
                    raise contratos.ErrorEjecucion("evidencia_invalida", "Las evidencias superan los límites.")
                contenido = archivo.download_file().readall()
                (destino / nombre).write_bytes(contenido)
                manifiesto.append({"ruta": nombre, "bytes": len(contenido), "sha256": hashlib.sha256(contenido).hexdigest()})
            return json.loads((destino / "resultado.json").read_text(encoding="utf-8")), manifiesto
        except contratos.ErrorEjecucion:
            raise
        except Exception as exc:
            raise contratos.ErrorEjecucion("error_recoleccion", "No se pudieron descargar las evidencias.") from exc


def imagen(config):
    datos = json.loads(recursos.ruta_configuracion().read_text(encoding="utf-8"))
    build = datos.get("build_v1", {})
    imagen = build.get("image", "")
    if not imagen.startswith(config.registry + ".azurecr.io/or27/python-runner@sha256:"):
        raise contratos.ErrorEjecucion("contrato_invalido", "Falta build_v1.image con digest del runner aprobado.")
    subnet = build.get("subnet_id", "")
    if not subnet.startswith(config.scope + "/providers/Microsoft.Network/virtualNetworks/"):
        raise contratos.ErrorEjecucion("contrato_invalido", "Falta build_v1.subnet_id del runner privado.")
    return imagen, subnet


def base_grupo(config, trabajo, imagen_runner, control):
    return {
        "location": config.location,
        "tags": {"or27": ETIQUETA, "trabajo": trabajo.id},
        "properties": {
            "osType": "Linux", "restartPolicy": "Never",
            "imageRegistryCredentials": [{"server": config.registry + ".azurecr.io",
                                          "username": control.registro[0], "password": control.registro[1]}],
        },
    }


def init_desarrollo(trabajo, imagen_runner, proyecto_url, dependencias_url, proyecto_sha, dependencias_sha):
    return {"name": "preparar", "properties": {
        "image": imagen_runner, "command": ["python", "-I", "-B", "-c", INICIALIZADOR],
        "environmentVariables": [
            {"name": "OR27_PROJECT_URL", "secureValue": proyecto_url},
            {"name": "OR27_DEPS_URL", "secureValue": dependencias_url},
            {"name": "OR27_PROJECT_SHA256", "value": proyecto_sha},
            {"name": "OR27_DEPS_SHA256", "value": dependencias_sha},
        ],
        "volumeMounts": [{"name": "entrada", "mountPath": "/input"},
                         {"name": "dependencias", "mountPath": "/wheelhouse"},
                         {"name": "tmp", "mountPath": "/tmp"}],
    }}


def cuerpo_resolver(config, trabajo, control, imagen_runner, urls, hashes, framework):
    cuerpo = base_grupo(config, trabajo, imagen_runner, control)
    cuerpo["properties"].update({
        "initContainers": [init_desarrollo(trabajo, imagen_runner, *urls, *hashes)],
        "containers": [{"name": "pruebas", "properties": {
            "image": imagen_runner,
            "command": ["/bin/bash", "-c",
                        "prlimit --nproc=64:64 --fsize=4194304:4194304 --cpu=90:90 setpriv --reuid=65534 --regid=65534 --clear-groups --no-new-privs --inh-caps=-all --ambient-caps=-all --bounding-set=-all python /opt/or27/resolver.py --requirements /input/requirements.txt --salida /output/dependencias.zip --framework " + framework],
            "environmentVariables": [{"name": "OR27_DEPENDENCIAS_URL", "secureValue": trabajo.blob_salida_url}],
            "resources": {"requests": {"cpu": 1, "memoryInGB": 2}, "limits": {"cpu": 1, "memoryInGB": 2}},
            "volumeMounts": [{"name": "entrada", "mountPath": "/input", "readOnly": True},
                             {"name": "dependencias", "mountPath": "/wheelhouse", "readOnly": True},
                             {"name": "salida", "mountPath": "/output"},
                             {"name": "tmp", "mountPath": "/tmp"}],
        }}],
        "volumes": [{"name": "entrada", "emptyDir": {}}, {"name": "dependencias", "emptyDir": {}},
                    {"name": "salida", "emptyDir": {}}, {"name": "tmp", "emptyDir": {}}],
    })
    return cuerpo


def cuerpo_runner(config, trabajo, control, imagen_runner, subnet, urls, hashes, manifest, share, clave):
    cuerpo = base_grupo(config, trabajo, imagen_runner, control)
    argumentos = ["--framework", manifest["pruebas"]["framework"], "--patron", manifest["pruebas"]["patron"],
                  "--minimo", str(manifest["pruebas"]["minimo"]), "--segundos", str(manifest["limites"]["segundos"]),
                  "--manifiesto-sha256", hashes[0], "--proyecto-sha256", hashes[1],
                  "--dependencias-sha256", hashes[2], "--imagen-digest", imagen_runner.rsplit("@", 1)[-1]]
    if manifest["arranque"]["tipo"] == "web_python":
        argumentos.append("--arranque-web")
    cuerpo["properties"].update({
        "subnetIds": [{"id": subnet}],
        "initContainers": [init_desarrollo(trabajo, imagen_runner, *urls, *hashes[1:])],
        "containers": [{"name": "pruebas", "properties": {
            "image": imagen_runner, "command": ["/opt/or27/entrada.sh", *argumentos],
            "environmentVariables": [{"name": "PYTHONDONTWRITEBYTECODE", "value": "1"},
                                     {"name": "PYTHONUNBUFFERED", "value": "1"}, {"name": "HOME", "value": "/tmp"}],
            "resources": {"requests": {"cpu": 1, "memoryInGB": 2}, "limits": {"cpu": 1, "memoryInGB": 2}},
            "volumeMounts": [{"name": "entrada", "mountPath": "/input", "readOnly": True},
                             {"name": "dependencias", "mountPath": "/wheelhouse", "readOnly": True},
                             {"name": "workspace", "mountPath": "/workspace"},
                             {"name": "tmp", "mountPath": "/tmp"},
                             {"name": "evidencias", "mountPath": "/output", "readOnly": False}],
        }}],
        "volumes": [{"name": "entrada", "emptyDir": {}}, {"name": "dependencias", "emptyDir": {}},
                    {"name": "workspace", "emptyDir": {}}, {"name": "tmp", "emptyDir": {}},
                    {"name": "evidencias", "azureFile": {"shareName": share,
                        "storageAccountName": config.storage_account, "storageAccountKey": clave}}],
    })
    return cuerpo


class IntermediarioBuild:
    def __init__(self, control=None):
        self.control = control or ControlBuild()

    def close(self):
        self.control.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def solicitar(self, archivos, patron="test*.py", directorio_evidencias=None, arranque_web=False):
        independiente = patron.startswith("or27")
        manifest = contratos.manifiesto_para(archivos, independiente, arranque_web)
        manifest["pruebas"]["patron"] = patron
        contratos.validar_manifiesto(manifest)
        requisitos = next((a for a in archivos if a["ruta"].casefold() == "requirements.txt"), None)
        if requisitos:
            contratos.validar_requirements(requisitos["contenido"])
        identificador = uuid.uuid4().hex
        blob_base = PREFIJO + identificador
        trabajo = TrabajoBuild(identificador, "or27-b" + identificador[:20], blob_base + "/dependencias.zip",
                               time.time(), 1500, {"manifest": manifest})
        trabajo.blob_productor = blob_base + "/productor.zip"
        trabajo.blob_requisitos = blob_base + "/requisitos.zip"
        trabajo.directorio_evidencias = directorio_evidencias or str(directorio_estado() / identificador / "evidencias")
        trabajo.share = "or27bv1" + identificador[:20]
        trabajo.resolver_pendiente = manifest["dependencias"]["modo"] == "resolver_wheels"
        trabajo.recursos = {"grupos": [], "shares": [], "blobs": [trabajo.blob, trabajo.blob_productor, trabajo.blob_requisitos]}
        with recursos._BLOQUEO:
            if recursos._ACTIVOS:
                raise recursos.ErrorAzure("Ya hay una ejecución remota activa; espera a que termine.")
            trabajo.bloqueo = recursos._adquirir_bloqueo()
            recursos._ACTIVOS[identificador] = trabajo
        try:
            proyecto = recursos.empaquetar(archivos)
            dependencias = zip_determinista({"requirements.lock": ""})
            self.control.subir_blob(trabajo.blob_productor, proyecto)
            self.control.subir_blob(trabajo.blob, dependencias)
            self.control.subir_blob(trabajo.blob_requisitos, zip_determinista({"requirements.txt": requisitos["contenido"]}) if requisitos else b"")
            trabajo.proyecto_sha = validar_paquete(proyecto)
            trabajo.dependencias_sha = validar_paquete(dependencias, True)
            trabajo.blob_salida_url = self.control.url_blob(trabajo.blob, True)
            guardar_estado(trabajo, {"id": identificador, "estado": "resolviendo" if requisitos else "ejecutando",
                                     "recursos": trabajo.recursos, "manifiesto_sha256": contratos.hash_manifiesto(manifest),
                                     "proyecto_sha256": trabajo.proyecto_sha, "dependencias_sha256": trabajo.dependencias_sha})
            return trabajo
        except Exception:
            self._liberar(trabajo)
            raise

    def _esperar_grupo(self, trabajo):
        fin = time.monotonic() + trabajo.plazo
        while time.monotonic() < fin:
            objeto = self.control.estado_grupo(trabajo)
            principal = next((c for c in objeto.get("properties", {}).get("containers", []) if c.get("name") == "pruebas"), {})
            actual = principal.get("properties", {}).get("instanceView", {}).get("currentState", {})
            estado = objeto.get("properties", {}).get("instanceView", {}).get("state", "")
            if actual.get("exitCode") is not None or estado in ("Succeeded", "Failed"):
                return actual.get("exitCode"), self.control.registros(trabajo)
            time.sleep(3)
        raise contratos.ErrorEjecucion("timeout", "El grupo ACI superó el plazo global.")

    def _ejecutar_resolver(self, trabajo, manifest):
        urls = (self.control.url_blob(trabajo.blob_requisitos), self.control.url_blob(trabajo.blob))
        hashes = (contratos.hash_manifiesto(manifest), validar_paquete(self.control.descargar_blob(trabajo.blob_requisitos)), trabajo.dependencias_sha)
        imagen_runner, _ = imagen(self.control.config)
        cuerpo = cuerpo_resolver(self.control.config, trabajo, self.control, imagen_runner, urls, hashes[1:], manifest["pruebas"]["framework"])
        self.control._arm("PUT", self.control._grupo(trabajo.grupo), cuerpo)
        trabajo.recursos["grupos"].append(trabajo.grupo)
        codigo, salida = self._esperar_grupo(trabajo)
        if codigo is None:
            raise contratos.ErrorEjecucion("infraestructura", "El resolver no llegó a ejecutarse.")
        if codigo:
            raise contratos.ErrorEjecucion("dependencia_no_soportada", salida[-4000:] or "El resolver falló.")
        datos = self.control.descargar_blob(trabajo.blob)
        trabajo.dependencias_sha = validar_paquete(datos, True)
        trabajo.grupo += "r"
        return datos

    def _ejecutar_runner(self, trabajo, manifest):
        imagen_runner, subnet = imagen(self.control.config)
        self.control.crear_share(trabajo.share)
        trabajo.recursos["shares"].append(trabajo.share)
        urls = (self.control.url_blob(trabajo.blob_productor), self.control.url_blob(trabajo.blob))
        hashes = (contratos.hash_manifiesto(manifest), trabajo.proyecto_sha, trabajo.dependencias_sha)
        cuerpo = cuerpo_runner(self.control.config, trabajo, self.control, imagen_runner, subnet,
                               urls, hashes, manifest, trabajo.share, self.control.clave_storage())
        self.control._arm("PUT", self.control._grupo(trabajo.grupo), cuerpo)
        trabajo.recursos["grupos"].append(trabajo.grupo)
        codigo, salida = self._esperar_grupo(trabajo)
        if codigo is None:
            raise contratos.ErrorEjecucion("infraestructura", "El runner no llegó a ejecutarse.")
        actual, evidencias = self.control.descargar_evidencias(trabajo.share, trabajo.directorio_evidencias)
        if not isinstance(actual, dict) or actual.get("categoria") not in contratos.OK_CATEGORIA:
            raise contratos.ErrorEjecucion("evidencia_invalida", "resultado.json inválido.")
        esperados = {"manifiesto_sha256": hashes[0], "proyecto_sha256": hashes[1], "dependencias_sha256": hashes[2]}
        for clave, valor in esperados.items():
            if actual.get(clave) != valor:
                raise contratos.ErrorEjecucion("evidencia_invalida", f"El resultado no coincide en {clave}.")
        if actual.get("imagen_digest") != imagen_runner.rsplit("@", 1)[-1]:
            raise contratos.ErrorEjecucion("evidencia_invalida", "El digest de imagen no coincide.")
        conteos = contratos.analizar_junit((Path(trabajo.directorio_evidencias) / "junit.xml").read_bytes())
        for clave, valor in conteos.items():
            if actual.get(clave) != valor:
                raise contratos.ErrorEjecucion("evidencia_invalida", f"Conteo JUnit/supervisor discrepante en {clave}.")
        if actual["categoria"] == "exito" and codigo != 0:
            raise contratos.ErrorEjecucion("evidencia_invalida", "El grupo falló pero el supervisor declara éxito.")
        if actual["categoria"] != "exito" and codigo == 0:
            raise contratos.ErrorEjecucion("evidencia_invalida", "El grupo terminó verde con una categoría no exitosa.")
        detalle_adicional = ""
        for nombre in ("build.log", "pruebas.log", "servidor.log"):
            ruta = Path(trabajo.directorio_evidencias) / nombre
            if ruta.exists():
                detalle_adicional += "\n" + ruta.read_text(encoding="utf-8", errors="replace")
        actual.update({"motor": MOTOR, "salida": (salida + detalle_adicional)[-contratos.LIMITES.get("bytes_por_evidencia", 32768):],
                       "error": actual.get("error", "") if actual["categoria"] != "exito" else "",
                       "evidencias": evidencias, "codigo": codigo, "trabajo_id": trabajo.id})
        return contratos.normalizar_resultado(actual)

    def esperar(self, trabajo):
        resultado = None
        try:
            manifest = trabajo.especificacion["manifest"]
            if trabajo.resolver_pendiente:
                self._ejecutar_resolver(trabajo, manifest)
            resultado = self._ejecutar_runner(trabajo, manifest)
        except contratos.ErrorEjecucion as exc:
            resultado = contratos.resultado(exc.categoria, str(exc), motor=MOTOR, trabajo_id=trabajo.id)
        except (recursos.ErrorAzure, OSError, ValueError) as exc:
            resultado = contratos.resultado("infraestructura", str(exc), motor=MOTOR, trabajo_id=trabajo.id)
        limpieza = self._liberar(trabajo)
        if limpieza:
            resultado["estado"] = "terminado_con_limpieza_pendiente"
            resultado["limpieza"] = limpieza
            resultado = contratos.normalizar_resultado(resultado)
        else:
            resultado["estado"] = "terminado"
        guardar_estado(trabajo, dict(resultado, recursos=trabajo.recursos))
        return resultado

    def _liberar(self, trabajo):
        errores = []
        for grupo in trabajo.recursos["grupos"]:
            try:
                self.control._arm("DELETE", self.control._grupo(grupo))
            except Exception as exc:
                errores.append("grupo: " + recursos._limpiar_mensaje(exc))
        for share in trabajo.recursos["shares"]:
            try:
                self.control.borrar_share(share)
            except Exception as exc:
                errores.append("share: " + recursos._limpiar_mensaje(exc))
        for blob in trabajo.recursos["blobs"]:
            try:
                self.control.borrar_blob(blob)
            except Exception as exc:
                errores.append("blob: " + recursos._limpiar_mensaje(exc))
        with recursos._BLOQUEO:
            recursos._ACTIVOS.pop(trabajo.id, None)
        if trabajo.bloqueo:
            recursos._liberar_bloqueo(trabajo.bloqueo)
            trabajo.bloqueo = None
        return "; ".join(errores)

    def ejecutar(self, archivos, patron="test*.py", directorio_evidencias=None, arranque_web=False):
        trabajo = self.solicitar(archivos, patron, directorio_evidencias, arranque_web)
        return self.esperar(trabajo)


def ejecutar_proyecto(archivos, patron="test*.py", directorio_evidencias=None, arranque_web=False):
    try:
        with IntermediarioBuild() as intermediario:
            return intermediario.ejecutar(archivos, patron, directorio_evidencias, arranque_web)
    except (recursos.ErrorAzure, contratos.ErrorEjecucion, OSError, ValueError) as exc:
        categoria = exc.categoria if isinstance(exc, contratos.ErrorEjecucion) else "infraestructura"
        return contratos.resultado(categoria, str(exc), motor=MOTOR)


def limpiar_recursos_build():
    with recursos._BLOQUEO:
        if recursos._ACTIVOS:
            raise recursos.ErrorAzure("Espera al trabajo activo antes de limpiar los recursos del piloto.")
        bloqueo = recursos._adquirir_bloqueo(0)
    eliminados = {"grupos": 0, "blobs": 0, "shares": 0}
    try:
        with ControlBuild() as control:
            grupos = control._arm("GET", control.config.scope + "/providers/Microsoft.ContainerInstance/containerGroups").get("value", [])
            for grupo in grupos:
                if grupo.get("tags", {}).get("or27") == ETIQUETA:
                    control._arm("DELETE", grupo["id"])
                    eliminados["grupos"] += 1
            base = control._base_archivos()
            shares = control._arm("GET", base + "/fileServices/default/shares", api="2025-01-01", esperar=False).get("value", [])
            for share in shares:
                if share.get("name", "").startswith("or27bv1"):
                    control._arm("DELETE", base + "/fileServices/default/shares/" + share["name"], api="2025-01-01")
                    eliminados["shares"] += 1
            with control._servicio_storage() as servicio:
                contenedor = servicio.get_container_client(control.config.container)
                for blob in list(contenedor.list_blobs()):
                    if blob.name.startswith(PREFIJO):
                        contenedor.delete_blob(blob.name, timeout=60)
                        eliminados["blobs"] += 1
        return eliminados
    finally:
        recursos._liberar_bloqueo(bloqueo)


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("operacion", choices=("limpiar",))
    args = parser.parse_args()
    print(json.dumps(limpiar_recursos_build(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
