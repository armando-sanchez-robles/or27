import argparse
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import io
import json
import math
import os
if os.name == "nt":
    import msvcrt
else:
    import fcntl
from pathlib import Path, PurePosixPath
import re
import shlex
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile

from . import finops
from .contratos import ruta_valida
from .proveedores import Fallo
from .seguridad_azure import cargar_secreto, ruta_secreto

API_ACI = "2025-09-01"
IMAGEN = "python:3.13-alpine"
LIMITE = 32768
MAX_ARCHIVOS = 500
MAX_BYTES = 5 * 1024 * 1024
PRESUPUESTO_USD = int(finops.valor_catalogo("infraestructura", "azure_piloto_presupuesto_usd"))
ESPERA_MAXIMA = 15 * 60
_ACTIVOS = {}
_BLOQUEO = threading.Lock()
_COSTE_CACHE = {}
_COSTE_BLOQUEO = threading.Lock()
_COSTE_CACHE_SEGUNDOS = 10


class ErrorAzure(Exception):
    pass


@dataclass(frozen=True)
class ConfiguracionAzure:
    subscription_id: str
    resource_group: str
    location: str
    storage_account: str
    container: str = "trabajos"
    budget_usd: int = PRESUPUESTO_USD
    registry: str = ""

    @property
    def scope(self):
        return f"/subscriptions/{self.subscription_id}/resourceGroups/{self.resource_group}"


@dataclass(frozen=True)
class TrabajoAzure:
    id: str
    grupo: str
    blob: str
    creado: float
    plazo: int
    especificacion: dict = field(default_factory=dict)
    bloqueo: object = None


def ruta_configuracion():
    base = Path(os.getenv("OR27_WORKDIR") or Path(__file__).resolve().parent.parent)
    return base / "datos" / "azure-recursos.json"


def cargar_configuracion():
    try:
        datos = json.loads(ruta_configuracion().read_text(encoding="utf-8"))
        config = ConfiguracionAzure(**{k: datos[k] for k in (
            "subscription_id", "resource_group", "location", "storage_account", "container", "budget_usd")},
            registry=datos.get("registry", ""))
    except FileNotFoundError as exc:
        raise ErrorAzure("El piloto de Azure todavía no está aprovisionado.") from exc
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ErrorAzure("La configuración pública del intermediario Azure es inválida.") from exc
    if config.resource_group != "rg-or27-lab-centralus" or config.location != "centralus":
        raise ErrorAzure("El intermediario solo admite el grupo y la región del piloto autorizado.")
    if not re.fullmatch(r"[0-9a-f-]{36}", config.subscription_id):
        raise ErrorAzure("La suscripción de la configuración es inválida.")
    if not re.fullmatch(r"or27lab[0-9a-f]{10}", config.storage_account):
        raise ErrorAzure("La cuenta de almacenamiento no pertenece al esquema del piloto.")
    if config.container != "trabajos" or config.budget_usd != PRESUPUESTO_USD:
        raise ErrorAzure("Los límites públicos del piloto fueron modificados.")
    if config.registry and not re.fullmatch(r"or27acr[0-9a-f]{10}", config.registry):
        raise ErrorAzure("El registro de contenedores no pertenece al esquema del piloto.")
    return config


def control_coste_activo():
    return os.getenv("OR27_AZURE_VERIFICAR_COSTE", "0") == "1"


def disponible():
    try:
        cargar_configuracion()
        if not ruta_secreto().is_file():
            raise ErrorAzure("Falta la credencial protegida del intermediario.")
        return {"disponible": True, "motor": "Azure ACI · Python 3.13",
                "detalle": "Pruebas remotas solicitadas por OR27; los modelos no reciben credenciales de Azure."}
    except ErrorAzure as exc:
        return {"disponible": False, "motor": "Azure ACI", "detalle": str(exc)}


def _directorio_trabajos():
    base = Path(os.getenv("OR27_WORKDIR") or Path(__file__).resolve().parent.parent)
    ruta = base / "datos" / "azure-trabajos"
    ruta.mkdir(parents=True, exist_ok=True)
    return ruta


def _guardar_registro(trabajo, datos):
    fecha = datetime.fromtimestamp(trabajo.creado, timezone.utc).strftime("%Y%m%d")
    destino = _directorio_trabajos() / f"{fecha}-{trabajo.id}.json"
    temporal = destino.with_suffix(".tmp")
    temporal.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporal, destino)


def obtener_trabajo(identificador):
    if not re.fullmatch(r"[0-9a-f]{32}", identificador):
        raise KeyError(identificador)
    for ruta in _directorio_trabajos().glob(f"*-{identificador}.json"):
        return json.loads(ruta.read_text(encoding="utf-8"))
    raise KeyError(identificador)


def validar_archivos(archivos):
    if not isinstance(archivos, list) or not 1 <= len(archivos) <= MAX_ARCHIVOS:
        raise ErrorAzure("El proyecto debe contener entre 1 y 500 archivos.")
    vistos = set()
    total = 0
    for archivo in archivos:
        if not isinstance(archivo, dict) or set(archivo) != {"ruta", "contenido"}:
            raise ErrorAzure("Cada archivo debe tener exactamente ruta y contenido.")
        nombre, contenido = archivo["ruta"], archivo["contenido"]
        if not isinstance(nombre, str) or not isinstance(contenido, str):
            raise ErrorAzure("La ruta y el contenido de cada archivo deben ser texto.")
        try:
            ruta_valida(nombre)
        except Fallo as exc:
            raise ErrorAzure(str(exc)) from exc
        partes = nombre.split("/")
        if (any(p in (".git", ".venv", "node_modules", "__pycache__") for p in partes)
                or partes[-1].casefold() in (".env", "id_rsa", "id_ed25519")
                or partes[-1].casefold().endswith((".pem", ".key", ".pfx", ".p12", ".publishsettings"))):
            raise ErrorAzure("El proyecto contiene una ruta excluida por seguridad.")
        if not isinstance(contenido, str) or "\0" in contenido or re.search(r"[\ud800-\udfff]", contenido):
            raise ErrorAzure("Los archivos deben contener texto UTF-8 válido.")
        clave = nombre.casefold()
        if clave in vistos:
            raise ErrorAzure("Hay rutas de proyecto duplicadas.")
        vistos.add(clave)
        total += len(contenido.encode("utf-8"))
    if total > MAX_BYTES:
        raise ErrorAzure("El proyecto supera el límite de 5 MiB.")


def empaquetar(archivos):
    validar_archivos(archivos)
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as paquete:
        for archivo in archivos:
            info = zipfile.ZipInfo(archivo["ruta"], (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100444 << 16
            paquete.writestr(info, archivo["contenido"].encode("utf-8"))
    datos = salida.getvalue()
    if len(datos) > MAX_BYTES + 1024 * 1024:
        raise ErrorAzure("El paquete comprimido supera el límite admitido.")
    return datos


def _transporte_http(metodo, url, cabeceras, cuerpo, plazo):
    datos = None if cuerpo is None else json.dumps(cuerpo, separators=(",", ":")).encode("utf-8")
    solicitud = urllib.request.Request(url, data=datos, headers=cabeceras, method=metodo)
    try:
        with urllib.request.urlopen(solicitud, timeout=plazo) as respuesta:
            estado, headers = respuesta.status, dict(respuesta.headers.items())
            contenido = respuesta.read(4 * 1024 * 1024 + 1)
    except urllib.error.HTTPError as exc:
        estado, headers = exc.code, dict(exc.headers.items())
        contenido = exc.read(4 * 1024 * 1024 + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ErrorAzure("No se pudo comunicar con Azure Resource Manager.") from exc
    if len(contenido) > 4 * 1024 * 1024:
        raise ErrorAzure("Azure devolvió una respuesta demasiado grande.")
    try:
        objeto = json.loads(contenido.decode("utf-8")) if contenido else {}
    except (UnicodeError, ValueError) as exc:
        raise ErrorAzure("Azure devolvió una respuesta no JSON.") from exc
    return estado, {str(k).casefold(): v for k, v in headers.items()}, objeto


def _limpiar_mensaje(texto):
    texto = re.sub(r"(?i)(sig|client_secret|clientsecret|password|authorization|securevalue|storageaccountkey)([\"']?\s*[:=]\s*[\"']?)[^\s&;,}\"']+",
                   r"\1\2<oculto>", str(texto))
    texto = re.sub(r"(?i)bearer\s+[a-z0-9._~+/-]+=*", "Bearer <oculto>", texto)
    return texto[:600]


def _secretos_cuerpo(cuerpo):
    encontrados = []
    if isinstance(cuerpo, dict):
        for clave, valor in cuerpo.items():
            if clave.casefold() in ("password", "securevalue", "clientsecret", "storageaccountkey") and isinstance(valor, str):
                encontrados.append(valor)
            else:
                encontrados.extend(_secretos_cuerpo(valor))
    elif isinstance(cuerpo, list):
        for valor in cuerpo:
            encontrados.extend(_secretos_cuerpo(valor))
    return encontrados


class ControlAzure:
    def __init__(self, config=None, credencial=None, transporte=None, ruta_credencial=None):
        self.config = config or cargar_configuracion()
        self.registro = None
        if credencial is None:
            secreto = cargar_secreto(ruta_credencial)
            if secreto["subscriptionId"] != self.config.subscription_id:
                raise ErrorAzure("La credencial protegida pertenece a otra suscripción.")
            try:
                from azure.identity import ClientSecretCredential
            except ImportError as exc:
                raise ErrorAzure("Instala las dependencias de requirements-azure.txt.") from exc
            credencial = ClientSecretCredential(secreto["tenantId"], secreto["clientId"], secreto["clientSecret"])
            if self.config.registry:
                self.registro = (secreto["clientId"], secreto["clientSecret"])
        self.credencial = credencial
        self.transporte = transporte or _transporte_http

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        cerrar = getattr(self.credencial, "close", None)
        if cerrar:
            cerrar()

    def _token(self, scope="https://management.azure.com/.default"):
        try:
            return self.credencial.get_token(scope).token
        except Exception as exc:
            raise ErrorAzure("Azure rechazó la autenticación del intermediario.") from exc

    def _arm(self, metodo, ruta, cuerpo=None, api=API_ACI, esperar=True, intentos=3):
        url = ruta if ruta.startswith("https://management.azure.com/") else "https://management.azure.com" + ruta
        separador = "&" if "?" in url else "?"
        url += separador + urllib.parse.urlencode({"api-version": api})
        cabeceras = {"Authorization": "Bearer " + self._token(), "Content-Type": "application/json"}
        for intento in range(intentos):
            estado, headers, objeto = self.transporte(metodo, url, cabeceras, cuerpo, 60)
            detalle = objeto.get("error", {}) if isinstance(objeto, dict) else {}
            codigo_error = detalle.get("code", "")
            transitorio = estado in (429, 500, 502, 503, 504) or (
                metodo == "GET" and estado == 400 and codigo_error == "ContainerGroupDeploymentNotReady")
            if not transitorio or intento == intentos - 1:
                break
            espera = min(2 ** intento, 5)
            if estado == 429:
                try:
                    indicada = float(headers.get("x-ms-ratelimit-microsoft-costmanagement-clienttype-retry-after")
                                     or headers.get("retry-after", 0))
                    if math.isfinite(indicada):
                        espera = max(espera, min(indicada, 60.0))
                except (TypeError, ValueError):
                    pass
            time.sleep(espera)
        if estado == 404 and metodo == "DELETE":
            return {}
        if estado not in (200, 201, 202, 204):
            detalle = objeto.get("error", {}) if isinstance(objeto, dict) else {}
            codigo = detalle.get("code", f"HTTP {estado}")
            mensaje = _limpiar_mensaje(detalle.get("message", "Azure rechazó la operación."))
            for secreto in _secretos_cuerpo(cuerpo):
                mensaje = mensaje.replace(secreto, "<oculto>")
            raise ErrorAzure(f"{codigo}: {mensaje}")
        if esperar and estado == 202:
            siguiente = headers.get("azure-asyncoperation") or headers.get("location")
            if not siguiente or not siguiente.startswith("https://management.azure.com/"):
                raise ErrorAzure("Azure no devolvió una operación de seguimiento válida.")
            return self._esperar_operacion(siguiente)
        return objeto

    def coste_mensual(self):
        with _COSTE_BLOQUEO:
            previo = _COSTE_CACHE.get(self.config.scope)
            if previo and time.monotonic() - previo[0] < _COSTE_CACHE_SEGUNDOS:
                return previo[1]
            consulta = {
                "type": "Usage",
                "timeframe": "MonthToDate",
                "dataset": {
                    "granularity": "None",
                    "aggregation": {"totalCost": {"name": "PreTaxCost", "function": "Sum"}},
                },
            }
            objeto = self._arm("POST", self.config.scope + "/providers/Microsoft.CostManagement/query",
                               consulta, api="2023-11-01", esperar=False, intentos=6)
            propiedades = objeto.get("properties", {})
            if propiedades.get("nextLink"):
                raise ErrorAzure("La consulta de gasto Azure quedó incompleta.")
            nombres = [columna.get("name") for columna in propiedades.get("columns", [])]
            if "PreTaxCost" not in nombres or "Currency" not in nombres:
                raise ErrorAzure("Azure no devolvió el gasto mensual en el formato esperado.")
            indice_coste = nombres.index("PreTaxCost")
            indice_moneda = nombres.index("Currency")
            total = 0.0
            try:
                for fila in propiedades.get("rows", []):
                    if fila[indice_moneda] != "USD":
                        raise ErrorAzure("El gasto Azure contiene una moneda distinta de USD.")
                    coste = float(fila[indice_coste])
                    if not math.isfinite(coste):
                        raise ValueError("Coste no finito")
                    total += coste
            except (IndexError, TypeError, ValueError) as exc:
                raise ErrorAzure("Azure devolvió un importe de gasto inválido.") from exc
            _COSTE_CACHE[self.config.scope] = (time.monotonic(), total)
            return total

    def comprobar_presupuesto(self):
        try:
            gasto = self.coste_mensual()
        except ErrorAzure as exc:
            raise ErrorAzure("Pausa preventiva de trabajos ACI: no se pudo comprobar el gasto mensual Azure. " + str(exc)) from exc
        if gasto >= self.config.budget_usd:
            raise ErrorAzure(
                f"ALERTA DE GASTO Azure: {gasto:.2f} USD en el mes para {self.config.resource_group}. "
                f"Nuevos trabajos ACI pausados al alcanzar {self.config.budget_usd:.2f} USD.")
        return gasto

    def _esperar_operacion(self, url):
        fin = time.monotonic() + 180
        while time.monotonic() < fin:
            estado, headers, objeto = self.transporte("GET", url, {
                "Authorization": "Bearer " + self._token(), "Content-Type": "application/json"}, None, 60)
            if estado != 202:
                if estado != 200:
                    raise ErrorAzure("La operación de Azure no terminó correctamente.")
                estado_operacion = objeto.get("status", "Succeeded")
                if estado_operacion not in ("Succeeded", "NoContent"):
                    raise ErrorAzure("La operación de Azure terminó en estado " + str(estado_operacion)[:80])
                return objeto
            time.sleep(2)
        raise ErrorAzure("Azure superó el plazo de una operación administrativa.")

    def _grupo(self, nombre):
        return self.config.scope + "/providers/Microsoft.ContainerInstance/containerGroups/" + nombre

    def _blob(self, nombre):
        return f"{nombre}/entrada.zip"

    def _servicio_storage(self):
        try:
            from azure.storage.blob import BlobServiceClient
        except ImportError as exc:
            raise ErrorAzure("Instala las dependencias de requirements-azure.txt.") from exc
        return BlobServiceClient(f"https://{self.config.storage_account}.blob.core.windows.net", self.credencial)

    def subir_entrada(self, trabajo, datos):
        with self._servicio_storage() as servicio:
            blob = servicio.get_blob_client(self.config.container, trabajo.blob)
            blob.upload_blob(datos, overwrite=True, timeout=60)

    def url_temporal(self, trabajo):
        try:
            from azure.storage.blob import BlobSasPermissions, generate_blob_sas
        except ImportError as exc:
            raise ErrorAzure("Instala las dependencias de requirements-azure.txt.") from exc
        ahora = datetime.now(timezone.utc)
        inicio, fin = ahora - timedelta(minutes=2), ahora + timedelta(minutes=15)
        with self._servicio_storage() as servicio:
            clave = servicio.get_user_delegation_key(inicio, fin, timeout=60)
        sas = generate_blob_sas(self.config.storage_account, self.config.container, trabajo.blob,
                                user_delegation_key=clave, permission=BlobSasPermissions(read=True),
                                start=inicio, expiry=fin)
        return f"https://{self.config.storage_account}.blob.core.windows.net/{self.config.container}/{trabajo.blob}?{sas}"

    def borrar_entrada(self, trabajo):
        try:
            with self._servicio_storage() as servicio:
                servicio.get_blob_client(self.config.container, trabajo.blob).delete_blob(timeout=60)
        except Exception as exc:
            raise ErrorAzure("No se pudo borrar el artefacto temporal.") from exc

    def crear_grupo(self, trabajo, url, patron):
        cuerpo = cuerpo_grupo(self.config, trabajo, url, patron, self.registro)
        return self._arm("PUT", self._grupo(trabajo.grupo), cuerpo)

    def estado_grupo(self, trabajo):
        return self._arm("GET", self._grupo(trabajo.grupo))

    def registros(self, trabajo, contenedor="pruebas"):
        objeto = self._arm("GET", self._grupo(trabajo.grupo) + f"/containers/{contenedor}/logs", intentos=8)
        return str(objeto.get("content", ""))[-LIMITE:]

    def borrar_grupo(self, trabajo):
        self._arm("DELETE", self._grupo(trabajo.grupo))


INICIALIZADOR = r'''
import io, os, pathlib, urllib.request, zipfile
url = os.environ.pop("OR27_ARTIFACT_URL")
with urllib.request.urlopen(url, timeout=60) as response:
    data = response.read(6 * 1024 * 1024 + 1)
if len(data) > 6 * 1024 * 1024:
    raise ValueError("Paquete demasiado grande")
base = pathlib.Path("/trabajo")
with zipfile.ZipFile(io.BytesIO(data)) as package:
    items = package.infolist()
    if not 1 <= len(items) <= 500 or sum(i.file_size for i in items) > 5 * 1024 * 1024:
        raise ValueError("Contenido fuera de límites")
    for item in items:
        path = pathlib.PurePosixPath(item.filename)
        if path.is_absolute() or ".." in path.parts or item.is_dir() or ((item.external_attr >> 16) & 0o170000) == 0o120000:
            raise ValueError("Entrada inválida")
        target = base.joinpath(*path.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        with package.open(item) as source, target.open("xb") as output:
            output.write(source.read(item.file_size + 1))
        target.chmod(0o444)
for directory in sorted(base.rglob("*"), key=lambda p: len(p.parts), reverse=True):
    if directory.is_dir():
        directory.chmod(0o555)
base.chmod(0o555)
pathlib.Path("/tmp").chmod(0o1777)
'''


def validar_operacion(operacion):
    if not isinstance(operacion, dict) or operacion.get("tipo") not in ("pruebas", "oraculo"):
        raise ErrorAzure("La operación remota no está permitida.")
    if operacion["tipo"] == "pruebas":
        if set(operacion) != {"tipo", "patron"}:
            raise ErrorAzure("La operación de pruebas contiene parámetros inesperados.")
        patron = operacion["patron"]
        if not isinstance(patron, str) or not re.fullmatch(r"[A-Za-z0-9_*?.-]{1,40}", patron) or not patron.endswith(".py"):
            raise ErrorAzure("El patrón de pruebas es inválido.")
        return
    if set(operacion) != {"tipo", "nombre", "turno"}:
        raise ErrorAzure("La operación de oráculo contiene parámetros inesperados.")
    nombre, turno = operacion["nombre"], operacion["turno"]
    if not isinstance(nombre, str) or not re.fullmatch(r"[ACN][1-5]\.py", nombre):
        raise ErrorAzure("El oráculo solicitado no pertenece al catálogo permitido.")
    if type(turno) is not int or not 1 <= turno <= 4:
        raise ErrorAzure("El turno del oráculo debe estar entre 1 y 4.")


def cuerpo_grupo(config, trabajo, url, patron, registro=None):
    operacion = trabajo.especificacion or {"tipo": "pruebas", "patron": patron}
    validar_operacion(operacion)
    if bool(config.registry) != bool(registro):
        raise ErrorAzure("La configuración del registro y su credencial no coinciden.")
    imagen = f"{config.registry}.azurecr.io/library/python:3.13-alpine" if config.registry else IMAGEN
    credenciales = ([{"server": f"{config.registry}.azurecr.io", "username": registro[0], "password": registro[1]}]
                    if registro else [])
    if operacion["tipo"] == "oraculo":
        comando = (f"exec timeout 120 /usr/local/bin/python -B -X utf8 /trabajo/oraculos/{operacion['nombre']} "
                   f"/trabajo/caso {operacion['turno']}")
    else:
        comando = ("exec /usr/local/bin/python -B -X utf8 -m unittest discover "
                   "-s /trabajo -t /trabajo -p " + shlex.quote(operacion["patron"]) + " -v")
    return {
        "location": config.location,
        "tags": {"or27": operacion["tipo"], "creado": str(int(trabajo.creado)), "trabajo": trabajo.id},
        "properties": {
            "osType": "Linux",
            "restartPolicy": "Never",
            "imageRegistryCredentials": credenciales,
            "initContainers": [{"name": "preparar", "properties": {
                "image": imagen,
                "command": ["python", "-I", "-B", "-c", INICIALIZADOR],
                "environmentVariables": [{"name": "OR27_ARTIFACT_URL", "secureValue": url}],
                "volumeMounts": [{"name": "trabajo", "mountPath": "/trabajo"},
                                 {"name": "tmp", "mountPath": "/tmp"}]
            }}],
            "containers": [{"name": "pruebas", "properties": {
                "image": imagen,
                "command": ["/bin/su", "nobody", "-s", "/bin/sh", "-c", comando],
                "environmentVariables": [{"name": "PYTHONDONTWRITEBYTECODE", "value": "1"},
                                         {"name": "PYTHONUNBUFFERED", "value": "1"},
                                         {"name": "HOME", "value": "/tmp"}],
                "resources": {"requests": {"cpu": 1, "memoryInGB": 2},
                              "limits": {"cpu": 1, "memoryInGB": 2}},
                "volumeMounts": [{"name": "trabajo", "mountPath": "/trabajo", "readOnly": True},
                                 {"name": "tmp", "mountPath": "/tmp"}]
            }}],
            "volumes": [{"name": "trabajo", "emptyDir": {}}, {"name": "tmp", "emptyDir": {}}]
        }
    }


def ruta_bloqueo():
    return Path(os.getenv("OR27_AZURE_LOCK") or (ruta_secreto().parent / "ejecuciones.lock"))


def _adquirir_bloqueo(plazo=None):
    if plazo is None:
        try:
            plazo = float(os.getenv("OR27_AZURE_LOCK_WAIT", "1800"))
        except ValueError:
            plazo = 1800
    ruta = ruta_bloqueo()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    archivo = ruta.open("a+b")
    try:
        archivo.seek(0, os.SEEK_END)
        if archivo.tell() == 0:
            archivo.write(b"\0")
            archivo.flush()
        fin = time.monotonic() + max(0, plazo)
        while True:
            try:
                archivo.seek(0)
                if os.name == "nt":
                    msvcrt.locking(archivo.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(archivo.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return archivo
            except OSError:
                if time.monotonic() >= fin:
                    raise ErrorAzure("Otro proceso tiene una ejecución Azure activa; no se obtuvo el turno.")
                time.sleep(.2)
    except Exception:
        archivo.close()
        raise


def _liberar_bloqueo(archivo):
    if archivo is None:
        return
    try:
        archivo.seek(0)
        if os.name == "nt":
            msvcrt.locking(archivo.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            fcntl.flock(archivo.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass
    finally:
        archivo.close()


class IntermediarioAzure:
    def __init__(self, control=None):
        self.control = control or ControlAzure()

    def close(self):
        self.control.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def solicitar(self, archivos, patron="test*.py"):
        return self._solicitar(archivos, {"tipo": "pruebas", "patron": patron})

    def solicitar_oraculo(self, archivos, nombre, turno):
        return self._solicitar(archivos, {"tipo": "oraculo", "nombre": nombre, "turno": turno})

    def _solicitar(self, archivos, especificacion):
        validar_operacion(especificacion)
        datos = empaquetar(archivos)
        identificador = uuid.uuid4().hex
        plazo = 180 if especificacion["tipo"] == "oraculo" else ESPERA_MAXIMA
        with _BLOQUEO:
            if _ACTIVOS:
                raise ErrorAzure("Ya hay una ejecución remota activa; espera a que termine.")
            bloqueo = _adquirir_bloqueo()
            try:
                if control_coste_activo():
                    self.control.comprobar_presupuesto()
            except Exception:
                _liberar_bloqueo(bloqueo)
                raise
            trabajo = TrabajoAzure(identificador, "or27-j" + identificador[:20],
                                   identificador + "/entrada.zip", time.time(), plazo, especificacion, bloqueo)
            _ACTIVOS[identificador] = trabajo
        creado = False
        try:
            _guardar_registro(trabajo, {"id": identificador, "estado": "solicitada", "creado": trabajo.creado,
                                        "operacion": especificacion["tipo"], "motor": "Azure ACI · Python 3.13"})
            self.control.subir_entrada(trabajo, datos)
            url = self.control.url_temporal(trabajo)
            self.control.crear_grupo(trabajo, url, especificacion.get("patron", "test*.py"))
            creado = True
            _guardar_registro(trabajo, {"id": identificador, "estado": "ejecutando", "creado": trabajo.creado,
                                        "operacion": especificacion["tipo"], "motor": "Azure ACI · Python 3.13"})
            return trabajo
        except Exception:
            self._limpiar(trabajo, creado)
            raise

    def esperar(self, trabajo):
        fin = time.monotonic() + trabajo.plazo
        try:
            while True:
                if time.monotonic() >= fin:
                    resultado = {"ok": False, "salida": "", "error": "La operación remota superó su plazo.",
                                 "codigo": None, "motor": "Azure ACI · Python 3.13", "trabajo_id": trabajo.id}
                    break
                objeto = self.control.estado_grupo(trabajo)
                contenedores = objeto.get("properties", {}).get("containers", [])
                principal = next((c for c in contenedores if c.get("name") == "pruebas"), {})
                actual = principal.get("properties", {}).get("instanceView", {}).get("currentState", {})
                grupo_estado = objeto.get("properties", {}).get("instanceView", {}).get("state", "")
                if actual.get("exitCode") is None and grupo_estado not in ("Succeeded", "Failed"):
                    time.sleep(3)
                    continue
                codigo = actual.get("exitCode")
                salida = self.control.registros(trabajo)
                if codigo is None:
                    salida_inicial = self.control.registros(trabajo, "preparar")
                    resultado = {"ok": None, "salida": (salida + salida_inicial)[-LIMITE:],
                                 "error": "El contenedor de pruebas no llegó a ejecutarse.", "codigo": None,
                                 "motor": "Azure ACI · Python 3.13", "trabajo_id": trabajo.id}
                elif "Ran 0 tests" in salida and "NO TESTS RAN" in salida:
                    resultado = {"ok": None, "salida": salida, "error": "No se descubrieron pruebas unittest.",
                                 "codigo": codigo, "motor": "Azure ACI · Python 3.13", "trabajo_id": trabajo.id}
                else:
                    resultado = {"ok": codigo == 0, "salida": salida,
                                 "error": "" if codigo == 0 else salida[-4000:], "codigo": codigo,
                                 "motor": "Azure ACI · Python 3.13", "trabajo_id": trabajo.id}
                break
        except ErrorAzure as exc:
            resultado = {"ok": None, "salida": "", "error": str(exc), "codigo": None,
                         "motor": "Azure ACI · Python 3.13", "trabajo_id": trabajo.id}
        limpieza = self._limpiar(trabajo, True)
        resultado["estado"] = "terminado" if not limpieza else "terminado_con_limpieza_pendiente"
        if limpieza:
            resultado["limpieza"] = limpieza
        _guardar_registro(trabajo, resultado)
        return resultado

    def _limpiar(self, trabajo, creado):
        errores = []
        try:
            if creado:
                self.control.borrar_grupo(trabajo)
        except Exception as exc:
            errores.append("contenedor: " + _limpiar_mensaje(exc))
        try:
            self.control.borrar_entrada(trabajo)
        except Exception as exc:
            errores.append("artefacto: " + _limpiar_mensaje(exc))
        with _BLOQUEO:
            _ACTIVOS.pop(trabajo.id, None)
        _liberar_bloqueo(trabajo.bloqueo)
        return "; ".join(errores)

    def ejecutar(self, archivos, patron="test*.py"):
        trabajo = self.solicitar(archivos, patron)
        return self.esperar(trabajo)

    def ejecutar_oraculo(self, archivos, nombre, turno):
        trabajo = self.solicitar_oraculo(archivos, nombre, turno)
        return self.esperar(trabajo)


def ejecutar_proyecto(archivos, patron="test*.py"):
    try:
        with IntermediarioAzure() as intermediario:
            return intermediario.ejecutar(archivos, patron)
    except ErrorAzure as exc:
        return {"ok": None, "salida": "", "error": str(exc), "motor": "Azure ACI · Python 3.13"}


def limpiar_recursos():
    with _BLOQUEO:
        if _ACTIVOS:
            raise ErrorAzure("Espera al trabajo activo antes de limpiar los recursos del piloto.")
        bloqueo = _adquirir_bloqueo(0)
    try:
        eliminados = {"grupos": 0, "blobs": 0}
        with ControlAzure() as control:
            grupos = control._arm("GET", control.config.scope +
                                  "/providers/Microsoft.ContainerInstance/containerGroups").get("value", [])
            for grupo in grupos:
                if grupo.get("tags", {}).get("or27") in ("pruebas", "oraculo"):
                    control._arm("DELETE", grupo["id"])
                    eliminados["grupos"] += 1
            with control._servicio_storage() as servicio:
                contenedor = servicio.get_container_client(control.config.container)
                for blob in list(contenedor.list_blobs()):
                    contenedor.delete_blob(blob.name, timeout=60)
                    eliminados["blobs"] += 1
        return eliminados
    finally:
        _liberar_bloqueo(bloqueo)


def main():
    parser = argparse.ArgumentParser(description="Intermediario de ejecuciones Azure para OR27")
    parser.add_argument("operacion", choices=("estado", "demo", "limpiar"))
    args = parser.parse_args()
    if args.operacion == "estado":
        print(json.dumps(disponible(), ensure_ascii=False, indent=2))
        return
    if args.operacion == "limpiar":
        print(json.dumps(limpiar_recursos(), ensure_ascii=False, indent=2))
        return
    archivos = [{"ruta": "test_aislamiento.py", "contenido": """import os
import pathlib
import unittest

class Aislamiento(unittest.TestCase):
    def test_recursos(self):
        self.assertEqual(os.getuid(), 65534)
        self.assertNotIn('OR27_ARTIFACT_URL', os.environ)
        self.assertFalse(any(k.startswith(('AZURE_', 'ARM_', 'MSI_', 'IDENTITY_')) for k in os.environ))
        with self.assertRaises(OSError):
            pathlib.Path('/trabajo/escritura.txt').write_text('x')
        pathlib.Path('/tmp/or27-ok').write_text('ok')
"""}]
    print(json.dumps(ejecutar_proyecto(archivos), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
