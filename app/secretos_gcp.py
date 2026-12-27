"""Integración con Google Cloud Secret Manager: caché en memoria con TTL, rotación limpia y cero fugas en logs."""
import base64
import json
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from .seguridad_gcp import ErrorSeguridadGCP, PROYECTO_AUTORIZADO, cargar_config_gcp, credenciales_gcp

SECRETO_PEPPER_VIRTUAL_KEYS = "or27-vk-hmac-pepper"
TTL_DEFECTO_S = 900.0  # 15 minutos (<3,000 accesos/mes, muy por debajo de los 10,000 gratis de Secret Manager)
ID_SECRETO_RE = re.compile(r"^[A-Za-z0-9_-]{2,120}$")


class ErrorSecretManagerGCP(RuntimeError):
    """Excepción sanitizada: describe fallos operativos jamás incluyendo el contenido del secreto."""


def _validar_id_secreto(secret_id: str, version: str = "latest") -> None:
    if not ID_SECRETO_RE.fullmatch(secret_id or ""):
        raise ErrorSecretManagerGCP(f"Identificador de secreto inválido: {secret_id!r}")
    if version != "latest" and not re.fullmatch(r"[0-9]{1,8}", str(version)):
        raise ErrorSecretManagerGCP(f"Versión de secreto inválida para {secret_id!r}: {version!r}")


class TransporteSecretManagerREST:
    """Cliente REST v1 hacia secretmanager.googleapis.com autenticado por IAM / OAuth2."""

    def __init__(self, project_id: str = PROYECTO_AUTORIZADO, token_provider=None):
        self.project_id = project_id
        self._token_provider = token_provider

    def _token(self) -> str:
        if self._token_provider is not None:
            return self._token_provider()
        from google.auth.transport.requests import Request

        creds = credenciales_gcp(scopes=("https://www.googleapis.com/auth/cloud-platform",))
        creds.refresh(Request())
        if not creds.token:
            raise ErrorSecretManagerGCP("No se pudo obtener token OAuth para Google Cloud Secret Manager.")
        return creds.token

    def _llamar(self, ruta: str, *, metodo: str = "GET", payload: dict | None = None) -> dict:
        url = f"https://secretmanager.googleapis.com/v1/{ruta.lstrip('/')}"
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(
            url,
            data=data,
            method=metodo,
            headers={
                "Authorization": f"Bearer {self._token()}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            raise ErrorSecretManagerGCP(
                f"Secret Manager devolvió HTTP {exc.code} en {metodo} sobre recurso protegido."
            ) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ErrorSecretManagerGCP(f"Error de red contactando Secret Manager ({type(exc).__name__}).") from None

    def acceder_version(self, secret_id: str, version: str = "latest") -> tuple[bytes, str]:
        _validar_id_secreto(secret_id, version)
        recurso = (
            f"projects/{urllib.parse.quote(self.project_id)}/secrets/"
            f"{urllib.parse.quote(secret_id)}/versions/{urllib.parse.quote(str(version))}:access"
        )
        datos = self._llamar(recurso, metodo="GET")
        nombre_resuelto = str(datos.get("name") or f"{secret_id}/versions/{version}")
        ver_num = nombre_resuelto.rsplit("/", 1)[-1]
        b64 = (datos.get("payload") or {}).get("data") or ""
        if not b64:
            raise ErrorSecretManagerGCP(f"El secreto {secret_id!r} devolvió payload vacío.")
        return base64.b64decode(b64), ver_num

    def asegurar_secreto(self, secret_id: str) -> dict:
        _validar_id_secreto(secret_id)
        base = f"projects/{urllib.parse.quote(self.project_id)}/secrets"
        try:
            return self._llamar(f"{base}/{urllib.parse.quote(secret_id)}", metodo="GET")
        except ErrorSecretManagerGCP as exc:
            if "HTTP 404" not in str(exc):
                raise
        return self._llamar(
            f"{base}?secretId={urllib.parse.quote(secret_id)}",
            metodo="POST",
            payload={"replication": {"automatic": {}}, "labels": {"app": "or27", "managed_by": "or27-gov"}},
        )

    def agregar_version(self, secret_id: str, valor: bytes) -> str:
        _validar_id_secreto(secret_id)
        if not isinstance(valor, (bytes, bytearray)) or len(valor) == 0:
            raise ErrorSecretManagerGCP("El nuevo valor del secreto no puede ser vacío.")
        recurso = f"projects/{urllib.parse.quote(self.project_id)}/secrets/{urllib.parse.quote(secret_id)}:addVersion"
        b64 = base64.b64encode(bytes(valor)).decode("ascii")
        res = self._llamar(recurso, metodo="POST", payload={"payload": {"data": b64}})
        return str(res.get("name") or "").rsplit("/", 1)[-1]

    def listar_versiones(self, secret_id: str) -> list[dict]:
        _validar_id_secreto(secret_id)
        recurso = f"projects/{urllib.parse.quote(self.project_id)}/secrets/{urllib.parse.quote(secret_id)}/versions"
        res = self._llamar(recurso, metodo="GET")
        salida = []
        for v in res.get("versions") or []:
            num = str(v.get("name") or "").rsplit("/", 1)[-1]
            salida.append({"version": num, "state": str(v.get("state") or "")})
        return salida

    def deshabilitar_version(self, secret_id: str, version: str) -> dict:
        _validar_id_secreto(secret_id, version)
        recurso = (
            f"projects/{urllib.parse.quote(self.project_id)}/secrets/"
            f"{urllib.parse.quote(secret_id)}/versions/{urllib.parse.quote(str(version))}:disable"
        )
        return self._llamar(recurso, metodo="POST", payload={})


class GestorSecretosGCP:
    """Caché en memoria con TTL, purga ante fallo 401/403 y rotación respetando la capa gratuita (<=6 versiones)."""

    def __init__(self, transporte=None, *, clock=time.monotonic, ttl_defecto_s: float = TTL_DEFECTO_S):
        self._transporte = transporte
        self._clock = clock
        self._ttl_defecto_s = max(1.0, float(ttl_defecto_s))
        self._lock = threading.Lock()
        self._cache: dict[tuple[str, str], tuple[bytes, float, str]] = {}
        self._lecturas_remotas = 0
        self._aciertos_cache = 0

    def _cliente(self):
        if self._transporte is not None:
            return self._transporte
        cfg = cargar_config_gcp()
        self._transporte = TransporteSecretManagerREST(project_id=cfg.project_id)
        return self._transporte

    def obtener_bytes(
        self,
        secret_id: str,
        *,
        version: str = "latest",
        ttl_s: float | None = None,
        forzar_recarga: bool = False,
    ) -> bytes:
        _validar_id_secreto(secret_id, version)
        llave = (secret_id, str(version))
        ahora = float(self._clock())
        entrada_previa = None
        if not forzar_recarga:
            with self._lock:
                entrada = self._cache.get(llave)
                if entrada is not None and ahora < entrada[1]:
                    self._aciertos_cache += 1
                    return entrada[0]
                entrada_previa = entrada

        try:
            valor, ver_resuelta = self._cliente().acceder_version(secret_id, str(version))
        except ErrorSecretManagerGCP:
            # U-4.4 Stale-on-error: ante fallo transitorio tras expirar TTL (sin invalidación explícita), conservar secreto válido previo
            if entrada_previa is not None and not forzar_recarga:
                with self._lock:
                    self._cache[llave] = (entrada_previa[0], ahora + min(60.0, self._ttl_defecto_s), entrada_previa[2])
                return entrada_previa[0]
            raise
        expira = ahora + (self._ttl_defecto_s if ttl_s is None else max(1.0, float(ttl_s)))
        with self._lock:
            self._lecturas_remotas += 1
            self._cache[llave] = (valor, expira, ver_resuelta)
        return valor

    def obtener_texto(self, secret_id: str, *, version: str = "latest", ttl_s: float | None = None) -> str:
        return self.obtener_bytes(secret_id, version=version, ttl_s=ttl_s).decode("utf-8").strip()

    def invalidar(self, secret_id: str | None = None) -> int:
        with self._lock:
            if secret_id is None:
                n = len(self._cache)
                self._cache.clear()
                return n
            borrar = [k for k in self._cache if k[0] == secret_id]
            for k in borrar:
                self._cache.pop(k, None)
            return len(borrar)

    def notificar_fallo_autenticacion(self, secret_id: str, codigo_http: int = 401) -> bool:
        """Purga inmediatamente la caché ante HTTP 401/403 para recargar versiones recién rotadas sin reiniciar."""
        if int(codigo_http) in (401, 403):
            return self.invalidar(secret_id) > 0
        return False

    def rotar_secreto(
        self,
        secret_id: str,
        nuevo_valor: bytes,
        *,
        max_versiones_activas: int = 2,
    ) -> dict:
        """Publica una nueva versión, invalida caché y deshabilita versiones excedentes (protege cuota Always Free)."""
        _validar_id_secreto(secret_id)
        cli = self._cliente()
        cli.asegurar_secreto(secret_id)
        nueva_ver = cli.agregar_version(secret_id, nuevo_valor)
        self.invalidar(secret_id)

        versiones = cli.listar_versiones(secret_id)
        habilitadas = sorted(
            (v["version"] for v in versiones if v["state"] == "ENABLED" and v["version"].isdigit()),
            key=int,
        )
        tope = max(1, int(max_versiones_activas))
        deshabilitadas: list[str] = []
        while len(habilitadas) > tope:
            antigua = habilitadas.pop(0)
            cli.deshabilitar_version(secret_id, antigua)
            deshabilitadas.append(antigua)

        return {
            "secret_id": secret_id,
            "nueva_version": nueva_ver,
            "versiones_activas": habilitadas,
            "versiones_deshabilitadas": deshabilitadas,
        }

    def estadisticas_cache(self) -> dict:
        """Devuelve métricas seguras de caché (jamás expone valores de secretos)."""
        with self._lock:
            return {
                "entradas_en_cache": len(self._cache),
                "secretos_cacheados": sorted({k[0] for k in self._cache}),
                "lecturas_remotas": self._lecturas_remotas,
                "aciertos_cache": self._aciertos_cache,
                "ttl_defecto_s": self._ttl_defecto_s,
            }


GESTOR_SECRETOS = GestorSecretosGCP()
_PEPPER_LOCAL_EFIMERO = secrets.token_bytes(32)


def obtener_pepper_hmac_claves(*, gestor: GestorSecretosGCP | None = None) -> tuple[bytes, str]:
    """Obtiene el pepper HMAC desde Secret Manager en GCP o usa un CSPRNG estable en memoria para pruebas offline."""
    g = gestor or GESTOR_SECRETOS
    try:
        raw = g.obtener_bytes(SECRETO_PEPPER_VIRTUAL_KEYS)
        if len(raw) >= 16:
            return raw, "gcp_secret_manager"
    except (ErrorSecretManagerGCP, ErrorSeguridadGCP):
        pass
    return _PEPPER_LOCAL_EFIMERO, "memoria_efimera_local"


def obtener_peppers_hmac_vigentes(*, gestor: GestorSecretosGCP | None = None) -> list[tuple[bytes, str]]:
    """Devuelve el pepper HMAC activo (latest) y, si existe en Secret Manager, la versión N-1 habilitada para rotación sin caída (U-4.4)."""
    g = gestor or GESTOR_SECRETOS
    primario, fuente = obtener_pepper_hmac_claves(gestor=g)
    candidatos: list[tuple[bytes, str]] = [(primario, fuente)]
    if fuente != "gcp_secret_manager":
        return candidatos
    try:
        versiones = g._cliente().listar_versiones(SECRETO_PEPPER_VIRTUAL_KEYS)
        habilitadas = sorted(
            (v["version"] for v in versiones if v.get("state") == "ENABLED" and str(v.get("version") or "").isdigit()),
            key=int,
            reverse=True,
        )
        for ver_num in habilitadas[:2]:
            raw_v = g.obtener_bytes(SECRETO_PEPPER_VIRTUAL_KEYS, version=ver_num)
            if len(raw_v) >= 16 and not any(raw_v == prev[0] for prev in candidatos):
                candidatos.append((raw_v, f"gcp_secret_manager:v{ver_num}"))
    except (ErrorSecretManagerGCP, ErrorSeguridadGCP):
        pass
    return candidatos
