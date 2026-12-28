"""Primitivas compartidas Zero-Trust para conectores externos de OR27 (`E17` · `ADR-048`).

Consolida en un módulo único y auditable los bloques repetidos entre integraciones:
1. Custodia atómica cifrada con Windows DPAPI (`%LOCALAPPDATA%\\OR27\\seguridad\\<nombre>.dpapi`) y fallback POSIX `0o600`.
2. Validación anti-SSRF estricta sobre listas blancas HTTPS en puerto 443 y URLs públicas de extracción.
3. Limitador de ventana deslizante (`req/min`) thread-safe de cortesía frente a APIs externas.
4. Redacción determinista de llaves, tokens y parámetros sensibles en mensajes de excepción HTTP.
"""
from __future__ import annotations

from collections import deque
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import time
from typing import Iterable
import urllib.parse

from . import seguridad_llm
from .seguridad_azure import desproteger, proteger, restringir_acl

_HOSTS_INTERNOS_PROHIBIDOS = frozenset({"localhost", "metadata.google.internal", "metadata", "instance-data"})
_SUFIJOS_INTERNOS_PROHIBIDOS = (".local", ".internal", ".localhost", ".lan", ".corp", ".home.arpa")
_QUERY_SECRET_RE = re.compile(
    r"(?i)([?&](?:api_key|apikey|token|key|access_token|secret|appid)=)([^&#\s\"']+)"
)


class LimitadorVentanaDeslizanteRpm:
    """Limitador thread-safe de ventana móvil de 60 s para respetar topes de cortesía de APIs externas."""

    def __init__(self, max_por_minuto: int) -> None:
        self._max = max(1, int(max_por_minuto))
        self._lock = threading.Lock()
        self._marcas: deque[float] = deque()

    @property
    def max_por_minuto(self) -> int:
        return self._max

    def intentar_consumir(self) -> tuple[bool, float]:
        with self._lock:
            ahora = time.monotonic()
            while self._marcas and (ahora - self._marcas[0]) >= 60.0:
                self._marcas.popleft()
            if len(self._marcas) < self._max:
                self._marcas.append(ahora)
                return True, 0.0
            espera = max(0.05, 60.0 - (ahora - self._marcas[0]))
            return False, espera

    def esperar_turno(self, *, max_espera_paso_s: float = 0.5) -> None:
        while True:
            ok, espera = self.intentar_consumir()
            if ok:
                return
            time.sleep(min(espera, max_espera_paso_s))


def ruta_secreto_conector(nombre_archivo_base: str, *, env_override: str = "") -> Path:
    """Resuelve la ruta del secreto cifrado del conector en `%LOCALAPPDATA%\\OR27\\seguridad` o `~/.config/or27/seguridad`."""
    if env_override:
        val = (os.getenv(env_override) or "").strip()
        if val:
            return Path(val)
    limpio = re.sub(r"[^A-Za-z0-9_.-]+", "-", nombre_archivo_base.strip()).strip("-")
    if os.name == "nt" and os.getenv("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / f"{limpio}.dpapi"
    base_posix = Path(os.getenv("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base_posix / "or27" / "seguridad" / f"{limpio}.sec"


def guardar_secreto_dpapi_json(datos: dict, destino: Path) -> Path:
    """Serializa y cifra un diccionario JSON con DPAPI (Windows) y escritura atómica con ACL restringida."""
    ruta = Path(destino)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        restringir_acl(ruta.parent)
    raw = json.dumps(datos, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    cifrado = proteger(raw) if os.name == "nt" else raw
    temporal: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=ruta.parent, prefix=f".{ruta.stem}-", delete=False) as fh:
            temporal = Path(fh.name)
            fh.write(cifrado)
            fh.flush()
            os.fsync(fh.fileno())
        if os.name == "nt":
            restringir_acl(temporal)
        else:
            os.chmod(temporal, 0o600)
        os.replace(temporal, ruta)
    finally:
        if temporal is not None:
            temporal.unlink(missing_ok=True)
    return ruta


def cargar_secreto_dpapi_json(origen: Path) -> dict:
    """Lee y descifra un diccionario JSON sellado por `guardar_secreto_dpapi_json`."""
    ruta = Path(origen)
    if not ruta.is_file():
        raise FileNotFoundError(f"No existe almacén de credenciales en {ruta}")
    blob = ruta.read_bytes()
    plano = desproteger(blob) if os.name == "nt" else blob
    obj = json.loads(plano.decode("utf-8"))
    if not isinstance(obj, dict):
        raise ValueError("El almacén de credenciales descifrado no contiene un objeto JSON.")
    return obj


def huella_sha256_12(secreto: str) -> str:
    return hashlib.sha256((secreto or "").encode("utf-8")).hexdigest()[:12]


def redactar_secreto_en_error(texto: str, *secretos_conocidos: str, max_len: int = 260) -> str:
    """Elimina cualquier ocurrencia literal del secreto, query-params sensibles y patrones DLP L1."""
    limpio = str(texto or "")
    for sec in secretos_conocidos:
        s = (sec or "").strip()
        if len(s) >= 6:
            limpio = limpio.replace(s, "<redacted>")
    limpio = _QUERY_SECRET_RE.sub(r"\1<redacted>", limpio)
    limpio = seguridad_llm.redactar_pii_y_secretos_l1(limpio)["texto"]
    return limpio[:max_len]


def validar_url_https_lista_blanca(
    url: str,
    *,
    hosts_rutas_permitidas: dict[str, Iterable[str] | None],
    permitir_prefijos_ruta: bool = False,
    exc_cls: type[Exception] = PermissionError,
) -> str:
    """Valida que una URL sea HTTPS en puerto 443, sin credenciales ni traversal, hacia un host/ruta autorizado."""
    texto = (url or "").strip()
    parsed = urllib.parse.urlsplit(texto)
    host = (parsed.hostname or "").casefold()
    if parsed.scheme != "https" or parsed.port not in (None, 443) or not host:
        raise exc_cls(f"URL bloqueada fuera de HTTPS puerto 443: {redactar_secreto_en_error(texto)}")
    if parsed.username or parsed.password or parsed.fragment or ".." in (parsed.path or ""):
        raise exc_cls("Credenciales en URL, fragmentos o path traversal prohibidos por política Zero-Trust.")
    if host not in hosts_rutas_permitidas:
        raise exc_cls(f"Host no autorizado en lista blanca anti-SSRF: {host!r}")
    rutas = hosts_rutas_permitidas[host]
    if rutas is not None:
        conjunto = tuple(rutas)
        if permitir_prefijos_ruta:
            if not any((parsed.path or "").startswith(pref) for pref in conjunto):
                raise exc_cls(f"Ruta no autorizada en lista blanca anti-SSRF: {host}{parsed.path}")
        elif (parsed.path or "") not in conjunto:
            raise exc_cls(f"Ruta no autorizada en lista blanca anti-SSRF: {host}{parsed.path}")
    return texto


def validar_url_publica_anti_ssrf(
    url_objetivo: str,
    *,
    permitir_http: bool = True,
    exc_cls: type[Exception] = PermissionError,
) -> str:
    """Bloquea hosts internos, loopback, RFC1918, link-local (169.254.169.254) y credenciales embebidas."""
    texto = (url_objetivo or "").strip()
    parsed = urllib.parse.urlsplit(texto)
    esquemas = ("https", "http") if permitir_http else ("https",)
    host = (parsed.hostname or "").strip().casefold()
    if parsed.scheme not in esquemas or not host or parsed.username or parsed.password:
        raise exc_cls("URL objetivo inválida, esquema no permitido o credenciales embebidas.")
    if host in _HOSTS_INTERNOS_PROHIBIDOS or host.endswith(_SUFIJOS_INTERNOS_PROHIBIDOS):
        raise exc_cls(f"Host interno/local bloqueado por anti-SSRF: {host!r}")
    try:
        ip = ipaddress.ip_address(host)
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            raise exc_cls(f"IP privada, loopback o reservada bloqueada por anti-SSRF: {host!r}")
    except ValueError:
        pass
    return texto
