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


# Lista blanca mínima para herramientas/sandboxes locales (0 perfiles de usuario, 0 llaves API/Cloud/DB)
_VARIABLES_SANDBOX_MINIMO = frozenset({
    "systemroot",
    "windir",
    "comspec",
    "pathext",
    "path",
    "temp",
    "tmp",
    "tmpdir",
    "lang",
    "lc_all",
    "lc_ctype",
    "tz",
    "os",
    "processor_architecture",
    "number_of_processors",
    "pythonioencoding",
    "pythonutf8",
    "pythondontwritebytecode",
    "no_color",
    "term",
})

# Variables de directorio de perfil de usuario necesarias únicamente para CLIs con sesión OAuth/suscripción local
_VARIABLES_PERFIL_OS_CLI = frozenset({
    "userprofile",
    "home",
    "homedrive",
    "homepath",
    "appdata",
    "localappdata",
    "xdg_config_home",
    "xdg_cache_home",
    "xdg_data_home",
    "xdg_state_home",
    "programdata",
    "programfiles",
    "programfiles(x86)",
    "commonprogramfiles",
    "commonprogramfiles(x86)",
    "username",
    "user",
    "logname",
    "computername",
    "userdomain",
    "ssl_cert_file",
    "ssl_cert_dir",
    "requests_ca_bundle",
    "curl_ca_bundle",
    "node_extra_ca_certs",
    "http_proxy",
    "https_proxy",
    "no_proxy",
})

# Variables específicas de sesión OAuth/suscripción permitidas únicamente para su propio CLI (jamás API keys PAYG)
_VARIABLES_ESPECIFICAS_POR_CLI: dict[str, frozenset[str]] = {
    "claude": frozenset({"claude_config_dir", "anthropic_auth_token"}),
    "codex": frozenset({"codex_home"}),
    "qwen": frozenset({"qwen_home"}),
    "kimi": frozenset({"kimi_home"}),
    "grok": frozenset({"grok_config"}),
    "vibe": frozenset({"vibe_home"}),
    "agy": frozenset({"agy_home"}),
    "opencode": frozenset({"opencode_config_dir"}),
    "ollama": frozenset({"ollama_host"}),
    "mmx": frozenset({"minimax_config_dir"}),
    "gemini": frozenset({"gemini_cli_home"}),
}

_EXCEPCIONES_OAUTH_SUSCRIPCION_CLI = frozenset({"anthropic_auth_token"})

# Lista adicional de bloqueo explícito en caso de colisión accidental: jamás heredar ningún token/secreto/CSRF
_PATRONES_SECRETO_NUNCA_HEREDAR = (
    "_api_key",
    "_apikey",
    "_secret",
    "_token",
    "_password",
    "_passwd",
    "_dsn",
    "database_url",
    "or27_csrf_",
    "or27_virtual_",
    "or27_vk_",
    "or27_mcp_",
    "google_application_credentials",
    "cloudsdk_core_account",
)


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


_ANTI_RECURSION_SECRET = os.urandom(32)


def generar_token_anti_recursion_hmac(actor: str = "subagente") -> str:
    """Genera un token HMAC-SHA256 por proceso padre para detectar recursión de subagentes CLI (C5)."""
    import hashlib
    import hmac
    import time

    limpio = "".join(c for c in (actor or "subagente")[:32] if c.isalnum() or c in "-_") or "subagente"
    ts = int(time.time())
    mensaje = f"ar-hmac-v1|{ts}|{limpio}".encode("utf-8")
    firma = hmac.new(_ANTI_RECURSION_SECRET, mensaje, hashlib.sha256).hexdigest()
    return f"ar-hmac-v1|{ts}|{limpio}|{firma}"


def verificar_token_anti_recursion_hmac(token: str) -> bool:
    """Verifica criptográficamente si un token anti-recursión fue firmado por este plano de control."""
    import hashlib
    import hmac

    partes = (token or "").strip().split("|")
    if len(partes) != 4 or partes[0] != "ar-hmac-v1":
        return False
    mensaje = f"{partes[0]}|{partes[1]}|{partes[2]}".encode("utf-8")
    esperado = hmac.new(_ANTI_RECURSION_SECRET, mensaje, hashlib.sha256).hexdigest()
    return hmac.compare_digest(partes[3], esperado)


def _aplicar_aislamiento_directorios_cloud(salida: dict[str, str], config_dir, *, actor: str = "subagente") -> dict[str, str]:
    salida["OR27_SUBAGENTE_INTERNO"] = "1"
    salida["OR27_ANTI_RECURSION_HMAC"] = generar_token_anti_recursion_hmac(actor)
    if config_dir is not None:
        Path(config_dir).mkdir(parents=True, exist_ok=True)
        salida["AZURE_CONFIG_DIR"] = str(config_dir)
        salida["CLOUDSDK_CONFIG"] = str(config_dir)
        salida["KAGGLE_CONFIG_DIR"] = str(config_dir)
    return salida


def entorno_sandbox_minimo(base=None, config_dir=None) -> dict[str, str]:
    """Lista blanca estricta mínima para procesos/herramientas locales (0 llaves API, 0 perfil de usuario)."""
    origen = os.environ if base is None else base
    salida: dict[str, str] = {}
    for clave, valor in origen.items():
        low = clave.casefold()
        if low in _VARIABLES_SANDBOX_MINIMO and not any(p in low for p in _PATRONES_SECRETO_NUNCA_HEREDAR):
            salida[clave] = str(valor)
    salida.setdefault("PYTHONUTF8", "1")
    salida.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    return _aplicar_aislamiento_directorios_cloud(salida, config_dir, actor="sandbox")


def entorno_cli_suscripcion(cli: str = "", base=None, config_dir=None) -> dict[str, str]:
    """Lista blanca estricta por CLI de suscripción (0 herencia de ANTHROPIC_API_KEY, OPENAI_API_KEY, GITHUB_TOKEN, CSRF, Cloud o BD)."""
    origen = os.environ if base is None else base
    cli_norm = (cli or "").strip().casefold()
    extras_cli = (
        _VARIABLES_ESPECIFICAS_POR_CLI.get(cli_norm, frozenset())
        if cli_norm
        else frozenset().union(*_VARIABLES_ESPECIFICAS_POR_CLI.values())
    )
    permitidas = _VARIABLES_SANDBOX_MINIMO | _VARIABLES_PERFIL_OS_CLI | extras_cli
    salida: dict[str, str] = {}
    for clave, valor in origen.items():
        low = clave.casefold()
        if low in permitidas and (
            low in _EXCEPCIONES_OAUTH_SUSCRIPCION_CLI
            or not any(p in low for p in _PATRONES_SECRETO_NUNCA_HEREDAR)
        ):
            salida[clave] = str(valor)
    return _aplicar_aislamiento_directorios_cloud(salida, config_dir, actor=cli_norm or "cli")


def entorno_modelo(base=None, config_dir=None, *, cli: str = ""):
    """Construye el entorno purgado por lista blanca estricta para invocaciones a modelos/CLIs."""
    return entorno_cli_suscripcion(cli, base=base, config_dir=config_dir)
