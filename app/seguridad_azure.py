import ctypes
from ctypes import wintypes
import getpass
import json
import os
from pathlib import Path
import subprocess
import tempfile


class ErrorSeguridadAzure(Exception):
    pass


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def ruta_secreto():
    if os.name != "nt" or not os.getenv("LOCALAPPDATA"):
        raise ErrorSeguridadAzure("El almacén protegido requiere Windows y LOCALAPPDATA.")
    return Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "azure-control-plane.dpapi"


def _blob(datos):
    buffer = ctypes.create_string_buffer(datos, max(1, len(datos)))
    return DATA_BLOB(len(datos), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte))), buffer


def _dpapi(datos, descifrar):
    if os.name != "nt":
        raise ErrorSeguridadAzure("DPAPI solo está disponible en Windows.")
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    funcion = crypt32.CryptUnprotectData if descifrar else crypt32.CryptProtectData
    funcion.argtypes = [ctypes.POINTER(DATA_BLOB), wintypes.LPWSTR, ctypes.POINTER(DATA_BLOB),
                        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(DATA_BLOB)]
    funcion.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    entrada, buffer = _blob(datos)
    entropia, buffer_entropia = _blob(b"OR27/azure-recursos/v1")
    salida = DATA_BLOB()
    referencias = (buffer, buffer_entropia)
    if not funcion(ctypes.byref(entrada), None, ctypes.byref(entropia), None, None, 1, ctypes.byref(salida)):
        raise ErrorSeguridadAzure("Windows no pudo proteger o descifrar la credencial.")
    try:
        return ctypes.string_at(salida.pbData, salida.cbData)
    finally:
        kernel32.LocalFree(salida.pbData)
        del referencias


def proteger(datos):
    return _dpapi(datos, False)


def desproteger(datos):
    return _dpapi(datos, True)


def restringir_acl(ruta):
    if os.name != "nt":
        raise ErrorSeguridadAzure("La protección de credenciales requiere Windows.")
    usuario = getpass.getuser()
    dominio = os.getenv("USERDOMAIN", "")
    principal = f"{dominio}\\{usuario}" if dominio else usuario
    resultado = subprocess.run(["icacls", str(ruta), "/inheritance:r", "/grant:r", principal + ":(F)"],
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=15,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if resultado.returncode:
        raise ErrorSeguridadAzure("No se pudo limitar el archivo protegido al usuario actual de Windows.")


def guardar_secreto(datos, ruta=None):
    if not {"clientId", "clientSecret", "tenantId", "subscriptionId"} <= datos.keys():
        raise ErrorSeguridadAzure("La credencial de Azure está incompleta.")
    if not all(isinstance(datos[k], str) and datos[k] for k in
               ("clientId", "clientSecret", "tenantId", "subscriptionId")):
        raise ErrorSeguridadAzure("La credencial de Azure contiene valores inválidos.")
    destino = Path(ruta) if ruta else ruta_secreto()
    destino.parent.mkdir(parents=True, exist_ok=True)
    restringir_acl(destino.parent)
    cifrado = proteger(json.dumps(datos, separators=(",", ":")).encode("utf-8"))
    temporal = None
    try:
        with tempfile.NamedTemporaryFile(dir=destino.parent, prefix="azure-", delete=False) as archivo:
            temporal = Path(archivo.name)
            archivo.write(cifrado)
            archivo.flush()
            os.fsync(archivo.fileno())
        restringir_acl(temporal)
        os.replace(temporal, destino)
    finally:
        if temporal and temporal.exists():
            temporal.unlink()


def cargar_secreto(ruta=None):
    origen = Path(ruta) if ruta else ruta_secreto()
    try:
        datos = json.loads(desproteger(origen.read_bytes()).decode("utf-8"))
    except FileNotFoundError as exc:
        raise ErrorSeguridadAzure("El intermediario Azure todavía no tiene una credencial protegida.") from exc
    except (OSError, UnicodeError, ValueError) as exc:
        raise ErrorSeguridadAzure("No se pudo leer la credencial protegida de Azure.") from exc
    if not {"clientId", "clientSecret", "tenantId", "subscriptionId"} <= datos.keys():
        raise ErrorSeguridadAzure("La credencial protegida de Azure está incompleta.")
    return datos


def entorno_modelo(base=None, config_dir=None):
    entorno = dict(os.environ if base is None else base)
    prefijos = ("azure_", "arm_", "msi_", "imds_", "identity_", "tf_var_arm_", "or27_azure_",
                "pg", "postgres", "database_url", "or27_db_",
                "google_application_credentials", "google_cloud_", "google_api_key",
                "gcloud_", "cloudsdk_", "gemini_api_key", "vertex_", "or27_gcp_", "or27_google_",
                "or27_gemini_", "or27_lyria_", "lyria_",
                "kaggle_", "or27_kaggle_", "modal_", "or27_modal_", "neon_", "or27_neon_", "aws_",
                "upstash_", "qstash_", "or27_upstash_", "deepgram_", "or27_deepgram_",
                "wolfram_", "or27_wolfram_", "groq_", "or27_groq_",
                "cerebras_", "or27_cerebras_", "tavily_", "or27_tavily_",
                "cohere_", "co_api_", "or27_cohere_", "fred_", "or27_fred_",
                "tiingo_", "or27_tiingo_", "nvidia_", "ngc_", "nim_", "or27_nvidia_",
                "e2b_", "or27_e2b_", "or27_virtual_", "or27_mcp_", "or27_vk_")
    for clave in list(entorno):
        if clave.casefold().startswith(prefijos):
            entorno.pop(clave, None)
    # Blindaje anti-recursión: impide que un subagente interno invocado por OR27 re-invoque el servidor MCP de OR27
    entorno["OR27_SUBAGENTE_INTERNO"] = "1"
    if config_dir is not None:
        Path(config_dir).mkdir(parents=True, exist_ok=True)
        entorno["AZURE_CONFIG_DIR"] = str(config_dir)
        entorno["CLOUDSDK_CONFIG"] = str(config_dir)
        entorno["KAGGLE_CONFIG_DIR"] = str(config_dir)
    return entorno
