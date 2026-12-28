"""Integración Serverless Redis HTTPS + QStash + MCP con Upstash en OR27 (Fase 2.3 · ADR-020).

Capacidades e Invariantes Zero-Trust:
1. Regla financiera inquebrantable: **SOLO `plan="free"` ($0.00/mes sin tarjeta)**. El código rechaza por diseño
   cualquier intento de crear bases o índices con `plan != "free"`.
2. Custodia cifrada con Windows DPAPI (`%LOCALAPPDATA%\\OR27\\seguridad\\upstash-token.dpapi`), almacenando email,
   Developer API Key, endpoint HTTPS Redis, tokens REST y llaves QStash sin exponer jamás PII ni secretos en Git/logs.
3. Lista blanca estricta anti-SSRF hacia `api.upstash.com/v2/...`, `mcp.upstash.com/mcp`, `qstash.upstash.io/v2/...`
   y endpoints de datos `https://<slug>.upstash.io`.
4. Aislamiento por aplicación Full-Stack en Cloud Run Preview (`/preview/{id}/`): inyecta `UPSTASH_REDIS_REST_URL`,
   `UPSTASH_REDIS_REST_TOKEN`, `UPSTASH_REDIS_NAMESPACE=or27:app:{slug}:` y `QSTASH_TOKEN`, limpiando automáticamente
   las claves del namespace (`SCAN` + `DEL`) al apagar el Sandbox.
5. Guardas preventivas Free Plan (`450,000 / 500,000` comandos Redis/mes y `900 / 1,000` mensajes QStash/día) y
   bloqueo automático ante `contiene_sensibles=True` (`G0` / DLP L1) o `strict_region`.
"""
from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import time
from typing import Callable
import urllib.error
import urllib.parse
import urllib.request

from . import compuertas, estado as db, finops, seguridad_llm
from .almacen import es_postgres
from .seguridad_azure import desproteger, proteger, restringir_acl

UPSTASH_API_BASE = "https://api.upstash.com/v2"
UPSTASH_MCP_URL = "https://mcp.upstash.com/mcp"
QSTASH_API_BASE = "https://qstash.upstash.io/v2"
TIMEOUT_UPSTASH_S = 15.0

LIMITE_REDIS_COMANDOS_MES_FREE = int(finops.valor_catalogo("cuotas_upstash", "redis_comandos_mes_free"))
TOPE_PREVENTIVO_REDIS_COMANDOS_MES = int(finops.valor_catalogo("cuotas_upstash", "redis_comandos_tope_preventivo"))
LIMITE_QSTASH_MSG_DIA_FREE = int(finops.valor_catalogo("cuotas_upstash", "qstash_mensajes_dia_free"))
TOPE_PREVENTIVO_QSTASH_MSG_DIA = int(finops.valor_catalogo("cuotas_upstash", "qstash_mensajes_tope_preventivo"))

_PATRON_UUID_KEY = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_PATRON_EMAIL_BASICO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PATRON_HOST_REDIS_UPSTASH = re.compile(r"^[a-z0-9][a-z0-9-]{2,80}\.upstash\.io$")
_PATRON_DETECTAR_UPSTASH_CODIGO = re.compile(
    r"(?:@upstash/(?:redis|ratelimit|qstash|workflow|vector|search)|"
    r"\b(?:upstash_redis|UPSTASH_REDIS_REST_URL|QSTASH_TOKEN)\b)",
    re.I,
)
_COMANDOS_REDIS_PELIGROSOS_BLOQUEADOS = frozenset(
    {"FLUSHALL", "FLUSHDB", "CONFIG", "SHUTDOWN", "DEBUG", "ACL", "REPLICAOF", "SLAVEOF", "SCRIPT"}
)

_LOCK_CONTADORES = threading.Lock()
_CONTADOR_QSTASH_DIA: dict[str, int] = {}
_CONTADOR_REDIS_MES: dict[str, int] = {}
_UPSTASH_REINICIO_TEST_TS: float = 0.0
_DB_PRODUCCION_DEFECTO = db.ROOT / "datos" / "orquestador.sqlite"


class ErrorUpstashOR27(RuntimeError):
    """Error operativo sanitizado de Upstash (jamás expone email, API key ni tokens REST/QStash)."""


class ErrorSeguridadUpstash(PermissionError):
    """Violación de frontera Zero-Trust, anti-SSRF, intento de plan de pago, PII o cuota preventiva."""


def ruta_secreto_upstash() -> Path:
    override = (os.getenv("OR27_UPSTASH_SECRET_PATH") or "").strip()
    if override:
        return Path(override)
    if os.name == "nt" and os.getenv("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "upstash-token.dpapi"
    base_posix = Path(os.getenv("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base_posix / "or27" / "seguridad" / "upstash-token.sec"


def validar_credencial_developer_upstash(email: str, api_key: str) -> tuple[str, str]:
    em = (email or "").strip()
    ak = (api_key or "").strip()
    if "\ufeff" in em or "\ufeff" in ak or "\x00" in em or "\x00" in ak:
        raise ErrorUpstashOR27("Se detectó BOM o bytes nulos en la credencial de Upstash.")
    if not _PATRON_EMAIL_BASICO.fullmatch(em):
        raise ErrorUpstashOR27("Formato de cuenta de correo Upstash inválido.")
    if not _PATRON_UUID_KEY.fullmatch(ak):
        raise ErrorUpstashOR27("Formato de Developer API Key de Upstash inválido (se esperaba UUID).")
    return em, ak


def validar_url_upstash_segura(url: str) -> str:
    """Garantiza anti-SSRF estricto hacia endpoints oficiales HTTPS de Upstash."""
    texto = (url or "").strip()
    parsed = urllib.parse.urlsplit(texto)
    host = (parsed.hostname or "").casefold()
    if parsed.scheme != "https" or parsed.port not in (None, 443):
        raise ErrorSeguridadUpstash(f"URL bloqueada fuera de HTTPS Upstash: {url!r}")
    if parsed.username or parsed.password or parsed.fragment or ".." in parsed.path:
        raise ErrorSeguridadUpstash("Credenciales en URL o path traversal prohibidos en cliente Upstash.")
    if host == "api.upstash.com" and parsed.path.startswith("/v2/"):
        return texto
    if host == "mcp.upstash.com" and parsed.path == "/mcp":
        return texto
    if host in ("qstash.upstash.io", "qstash-us-east-1.upstash.io", "qstash-eu-central-1.upstash.io") and parsed.path.startswith("/v2/"):
        return texto
    if _PATRON_HOST_REDIS_UPSTASH.fullmatch(host) and host not in ("api.upstash.com", "mcp.upstash.com"):
        return texto
    raise ErrorSeguridadUpstash(f"Host o ruta no autorizada en lista blanca Upstash: {host}{parsed.path}")


def validar_destino_webhook_qstash(destino_url: str) -> str:
    """Evita usar QStash como vector SSRF: exige HTTPS público y bloquea IPs privadas/loopback/metadata."""
    texto = (destino_url or "").strip()
    parsed = urllib.parse.urlsplit(texto)
    host = (parsed.hostname or "").strip().casefold()
    if parsed.scheme != "https" or not host or parsed.username or parsed.password:
        raise ErrorSeguridadUpstash("El destino QStash debe ser una URL HTTPS pública sin credenciales embebidas.")
    if host in ("localhost", "metadata.google.internal", "metadata") or host.endswith((".local", ".internal", ".localhost")):
        raise ErrorSeguridadUpstash(f"Destino QStash interno/local bloqueado: {host!r}")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
            raise ErrorSeguridadUpstash(f"IP privada o reservada bloqueada en destino QStash: {host!r}")
    except ValueError:
        pass
    return texto


def huella_credencial_upstash(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("ascii")).hexdigest()[:12]


def _proteger_blob_upstash(raw: bytes) -> tuple[bytes, str]:
    if os.name == "nt":
        return proteger(raw), "dpapi_windows"
    sobre = json.dumps({"modo": "posix_0600", "b64": base64.b64encode(raw).decode("ascii")}).encode("utf-8")
    return sobre, "posix_0600"


def _desproteger_blob_upstash(blob: bytes) -> bytes:
    if os.name == "nt":
        return desproteger(blob)
    datos = json.loads(blob.decode("utf-8"))
    if not isinstance(datos, dict) or datos.get("modo") != "posix_0600":
        raise ErrorUpstashOR27("Sobre de credencial local de Upstash inválido.")
    return base64.b64decode(str(datos.get("b64") or ""))


def guardar_credencial_upstash_dpapi(
    email: str,
    api_key: str,
    *,
    nombre_token: str = "or27-upstash-apikey",
    redis_database_id: str = "",
    redis_rest_url: str = "",
    redis_rest_token: str = "",
    redis_read_only_token: str = "",
    qstash_token: str = "",
    qstash_current_signing_key: str = "",
    qstash_next_signing_key: str = "",
    ruta: Path | None = None,
) -> dict:
    """Cifra y sella credenciales de Upstash en DPAPI fuera de Git y OneDrive. Cero PII/secretos en salida."""
    em, ak = validar_credencial_developer_upstash(email, api_key)
    if redis_rest_url:
        validar_url_upstash_segura(redis_rest_url)

    destino = Path(ruta) if ruta is not None else ruta_secreto_upstash()
    destino.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        restringir_acl(destino.parent)
    else:
        os.chmod(destino.parent, 0o700)

    payload = {
        "provider": "upstash",
        "plan_enforced": "free",
        "token_name": (nombre_token or "or27-upstash-apikey").strip()[:80],
        "email": em,
        "api_key": ak,
        "redis_database_id": (redis_database_id or "").strip(),
        "redis_rest_url": (redis_rest_url or "").strip().rstrip("/"),
        "redis_rest_token": (redis_rest_token or "").strip(),
        "redis_read_only_token": (redis_read_only_token or "").strip(),
        "qstash_token": (qstash_token or "").strip(),
        "qstash_current_signing_key": (qstash_current_signing_key or "").strip(),
        "qstash_next_signing_key": (qstash_next_signing_key or "").strip(),
        "updated_at": time.time(),
    }
    cifrado, esquema = _proteger_blob_upstash(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    temporal: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=destino.parent, prefix="upstash-", delete=False) as fh:
            temporal = Path(fh.name)
            fh.write(cifrado)
            fh.flush()
            os.fsync(fh.fileno())
        if os.name == "nt":
            restringir_acl(temporal)
        else:
            os.chmod(temporal, 0o600)
        os.replace(temporal, destino)
    finally:
        if temporal is not None and temporal.exists():
            temporal.unlink(missing_ok=True)

    host_redis = urllib.parse.urlsplit(payload["redis_rest_url"]).hostname or "" if payload["redis_rest_url"] else ""
    return {
        "configurado": True,
        "almacen": esquema,
        "ruta_almacen": str(destino),
        "token_name": payload["token_name"],
        "redis_configurado": bool(payload["redis_rest_url"] and payload["redis_rest_token"]),
        "redis_host": host_redis,
        "qstash_configurado": bool(payload["qstash_token"]),
        "fingerprint_sha256_12": huella_credencial_upstash(ak),
    }


def obtener_credencial_upstash(*, ruta: Path | None = None) -> dict:
    """Recupera en memoria el paquete cifrado de Upstash desde DPAPI."""
    origen = Path(ruta) if ruta is not None else ruta_secreto_upstash()
    if not origen.is_file():
        raise ErrorUpstashOR27("No hay credencial de Upstash sellada en DPAPI.")
    try:
        datos = json.loads(_desproteger_blob_upstash(origen.read_bytes()).decode("utf-8"))
    except Exception as exc:
        raise ErrorUpstashOR27("No se pudo descifrar el almacén DPAPI de Upstash.") from exc
    em, ak = validar_credencial_developer_upstash(datos.get("email", ""), datos.get("api_key", ""))
    return {
        "email": em,
        "api_key": ak,
        "token_name": str(datos.get("token_name") or "or27-upstash-apikey"),
        "redis_database_id": str(datos.get("redis_database_id") or ""),
        "redis_rest_url": str(datos.get("redis_rest_url") or ""),
        "redis_rest_token": str(datos.get("redis_rest_token") or ""),
        "redis_read_only_token": str(datos.get("redis_read_only_token") or ""),
        "qstash_token": str(datos.get("qstash_token") or ""),
        "qstash_current_signing_key": str(datos.get("qstash_current_signing_key") or ""),
        "qstash_next_signing_key": str(datos.get("qstash_next_signing_key") or ""),
        "fuente": "dpapi_local",
        "fingerprint_sha256_12": huella_credencial_upstash(ak),
    }


def upstash_disponible(*, ruta_secreto: Path | None = None) -> bool:
    try:
        cred = obtener_credencial_upstash(ruta=ruta_secreto)
        return bool(cred.get("redis_rest_url") and cred.get("redis_rest_token"))
    except ErrorUpstashOR27:
        return False


def proyecto_requiere_upstash(archivos: list[dict]) -> bool:
    """Detecta estáticamente si una aplicación generada solicita Upstash Redis, Ratelimit, QStash o Workflow."""
    for item in archivos or ():
        ruta = str(item.get("ruta") or "").casefold()
        if not ruta.endswith((".py", ".txt", ".toml", ".json", ".js", ".mjs", ".ts", ".tsx")):
            continue
        raw = item.get("contenido", "")
        texto = bytes(raw).decode("utf-8", "ignore") if isinstance(raw, (bytes, bytearray)) else str(raw or "")
        if _PATRON_DETECTAR_UPSTASH_CODIGO.search(texto):
            return True
    return False


def namespace_redis_tarea(task_id: str) -> str:
    slug = re.sub(r"[^a-z0-9_-]+", "-", (task_id or "default").casefold()).strip("-")[:36] or "default"
    return f"or27:app:{slug}:"


def _http_upstash_real(
    metodo: str,
    url: str,
    *,
    headers: dict[str, str],
    payload: dict | list | bytes | None = None,
    timeout_s: float = TIMEOUT_UPSTASH_S,
) -> dict | list:
    url_ok = validar_url_upstash_segura(url)
    if isinstance(payload, (bytes, bytearray)):
        cuerpo = bytes(payload)
    elif payload is not None:
        cuerpo = json.dumps(payload).encode("utf-8")
    else:
        cuerpo = None
    hdrs = {"Accept": "application/json", "User-Agent": "OR27-ControlPlane-Upstash/4.9", **headers}
    if cuerpo is not None and "Content-Type" not in hdrs:
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url_ok, data=cuerpo, headers=hdrs, method=metodo.upper())
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = resp.read(4 * 1024 * 1024)
            return json.loads(raw.decode("utf-8")) if raw else {}
    except urllib.error.HTTPError as exc:
        msg = ""
        try:
            msg = seguridad_llm.redactar_pii_y_secretos_l1(exc.read(2048).decode("utf-8", "replace"))["texto"][:220]
        except Exception:
            pass
        raise ErrorUpstashOR27(f"Upstash devolvió HTTP {exc.code}: {msg}") from exc
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        msg = seguridad_llm.redactar_pii_y_secretos_l1(str(exc))["texto"][:200]
        raise ErrorUpstashOR27(f"Error de red consultando Upstash: {msg}") from exc


def aprovisionar_y_sellar_upstash_free(
    email: str,
    api_key: str,
    *,
    nombre_db: str = "or27-redis",
    region_primaria: str = "us-east-1",
    plan_solicitado: str = "free",
    actualizar_mcp_antigravity: bool = False,
    ruta_mcp_config: Path | None = None,
    ruta_secreto: Path | None = None,
    http_transport: Callable[[str, str, dict[str, str], dict | list | None], dict | list] | None = None,
) -> dict:
    """Asegura una base Redis Serverless en `plan="free"` + credenciales QStash y sella todo en DPAPI."""
    if (plan_solicitado or "").strip().casefold() != "free":
        raise ErrorSeguridadUpstash(
            f"Política FinOps de OR27 bloqueó plan={plan_solicitado!r}: en Upstash solo se permite plan='free' ($0 sin tarjeta)."
        )
    em, ak = validar_credencial_developer_upstash(email, api_key)
    basic = base64.b64encode(f"{em}:{ak}".encode("utf-8")).decode("ascii")
    hdr_basic = {"Authorization": f"Basic {basic}"}

    def _call(metodo: str, url: str, body: dict | list | None = None) -> dict | list:
        u_ok = validar_url_upstash_segura(url)
        if http_transport is not None:
            return http_transport(metodo, u_ok, hdr_basic, body)
        return _http_upstash_real(metodo, u_ok, headers=hdr_basic, payload=body)

    dbs = _call("GET", f"{UPSTASH_API_BASE}/redis/databases")
    lista_dbs = dbs if isinstance(dbs, list) else []
    elegida = next((d for d in lista_dbs if isinstance(d, dict) and d.get("database_name") == nombre_db), None)
    if elegida is None and lista_dbs and isinstance(lista_dbs[0], dict):
        elegida = lista_dbs[0]

    creada_nueva = False
    if elegida is None:
        elegida = _call(
            "POST",
            f"{UPSTASH_API_BASE}/redis/database",
            {
                "database_name": (nombre_db or "or27-redis").strip()[:40],
                "platform": "aws",
                "primary_region": (region_primaria or "us-east-1").strip(),
                "plan": "free",
                "tls": True,
                "eviction": True,
            },
        )
        creada_nueva = True

    if not isinstance(elegida, dict):
        raise ErrorUpstashOR27("Respuesta inesperada al consultar/crear base Redis Free en Upstash.")

    db_id = str(elegida.get("database_id") or "")
    endpoint = str(elegida.get("endpoint") or "").strip()
    rest_url = f"https://{endpoint}" if endpoint and not endpoint.startswith("https://") else endpoint
    rest_tok = str(elegida.get("rest_token") or "")
    ro_tok = str(elegida.get("read_only_rest_token") or "")

    qstash_obj = _call("GET", f"{UPSTASH_API_BASE}/qstash/user")
    qs_dict = qstash_obj if isinstance(qstash_obj, dict) else {}

    sellado = guardar_credencial_upstash_dpapi(
        em,
        ak,
        redis_database_id=db_id,
        redis_rest_url=rest_url,
        redis_rest_token=rest_tok,
        redis_read_only_token=ro_tok,
        qstash_token=str(qs_dict.get("token") or ""),
        qstash_current_signing_key=str(qs_dict.get("current_signing_key") or ""),
        qstash_next_signing_key=str(qs_dict.get("next_signing_key") or ""),
        ruta=ruta_secreto,
    )

    if actualizar_mcp_antigravity:
        mcp_path = (
            Path(ruta_mcp_config)
            if ruta_mcp_config is not None
            else (Path.home() / ".gemini" / "config" / "mcp_config.json")
        )
        mcp_path.parent.mkdir(parents=True, exist_ok=True)
        actual = {}
        if mcp_path.is_file():
            try:
                actual = json.loads(mcp_path.read_text(encoding="utf-8"))
            except ValueError:
                actual = {}
        if not isinstance(actual, dict):
            actual = {}
        servers = actual.get("mcpServers") if isinstance(actual.get("mcpServers"), dict) else {}
        # Conservar intactas todas las entradas previas (ej. Neon)
        servers["Upstash"] = {
            "serverUrl": UPSTASH_MCP_URL,
            "headers": {"Authorization": f"Bearer {em}:{ak}"},
        }
        actual["mcpServers"] = servers
        mcp_path.write_text(json.dumps(actual, indent=2) + "\n", encoding="utf-8")

    return {
        **sellado,
        "redis_creada_nueva": creada_nueva,
        "plan_verificado": "free",
        "mcp_antigravity_actualizado": bool(actualizar_mcp_antigravity),
    }


def _clave_mes_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def _clave_dia_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def reiniciar_contadores_upstash_test() -> None:
    global _UPSTASH_REINICIO_TEST_TS
    with _LOCK_CONTADORES:
        _CONTADOR_QSTASH_DIA.clear()
        _CONTADOR_REDIS_MES.clear()
        _UPSTASH_REINICIO_TEST_TS = time.time() + 0.000001


def _persistencia_upstash_activa(*, es_transporte_simulado: bool = False) -> bool:
    if es_postgres():
        return True
    if db.DB != _DB_PRODUCCION_DEFECTO:
        return True
    return not es_transporte_simulado


def comandos_redis_usados_mes() -> int:
    mes = _clave_mes_utc()
    with _LOCK_CONTADORES:
        mem = int(_CONTADOR_REDIS_MES.get(mes, 0))
        desde_test = _UPSTASH_REINICIO_TEST_TS
    if es_postgres() or db.DB.is_file():
        tope_r = int(finops.valor_catalogo("cuotas_upstash", "redis_comandos_tope_preventivo"))
        desde = max(finops.inicio_mes_utc_ts(), desde_test)
        uso = finops.consultar_uso_conector_sql(
            "upstash-redis",
            tope_preventivo=tope_r,
            metrica="operaciones_count",
            desde_ts=desde,
        )
        return max(mem, int(round(float(uso["usado"]))))
    return mem


def mensajes_qstash_usados_hoy() -> int:
    dia = _clave_dia_utc()
    with _LOCK_CONTADORES:
        mem = int(_CONTADOR_QSTASH_DIA.get(dia, 0))
        desde_test = _UPSTASH_REINICIO_TEST_TS
    if es_postgres() or db.DB.is_file():
        tope_q = int(finops.valor_catalogo("cuotas_upstash", "qstash_mensajes_tope_preventivo"))
        desde = max(finops.inicio_dia_utc_ts(), desde_test)
        uso = finops.consultar_uso_conector_sql(
            "upstash-qstash",
            tope_preventivo=tope_q,
            metrica="operaciones_count",
            desde_ts=desde,
        )
        return max(mem, int(round(float(uso["usado"]))))
    return mem


def ejecutar_comando_redis(
    comando: list[str | int | float],
    *,
    solo_lectura: bool = False,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    ruta_secreto: Path | None = None,
    http_transport: Callable[[str, str, dict[str, str], list], dict] | None = None,
) -> dict:
    """Ejecuta un comando Redis Serverless por HTTPS (`POST https://<endpoint>.upstash.io`) sin sockets TCP."""
    if contiene_sensibles:
        raise ErrorSeguridadUpstash("Bloqueado en Upstash Redis Free: la carga contiene PII o datos sensibles.")
    if (strict_region or "").strip():
        raise ErrorSeguridadUpstash(f"Bloqueado en Upstash Redis por strict_region_residency ({strict_region!r}).")
    if not comando or not isinstance(comando, list):
        raise ValueError("El comando Redis debe ser una lista no vacía (ej. ['GET', 'clave']).")

    verbo = str(comando[0] or "").strip().upper()
    if verbo in _COMANDOS_REDIS_PELIGROSOS_BLOQUEADOS:
        raise ErrorSeguridadUpstash(f"Comando administrativo destructivo prohibido en Upstash compartido: {verbo}")

    mes = _clave_mes_utc()
    tope_redis = int(finops.valor_catalogo("cuotas_upstash", "redis_comandos_tope_preventivo"))
    usar_sql_r = _persistencia_upstash_activa(es_transporte_simulado=(http_transport is not None))
    res_r_id = ""
    if usar_sql_r:
        desde_r = max(finops.inicio_mes_utc_ts(), _UPSTASH_REINICIO_TEST_TS)
        res_r = finops.verificar_y_reservar_cuota_conector(
            "upstash-redis",
            tope_preventivo=tope_redis,
            unidades=1.0,
            metrica="operaciones_count",
            desde_ts=desde_r,
        )
        if not res_r["permitido"]:
            raise ErrorSeguridadUpstash(
                f"Guarda preventiva mensual de Upstash Redis alcanzada ({int(res_r['usado'])}/{tope_redis} comandos)."
            )
        res_r_id = res_r["reserva_id"]
    usados = comandos_redis_usados_mes()
    if (not usar_sql_r) and (usados + 1 > tope_redis):
        raise ErrorSeguridadUpstash(
            f"Guarda preventiva mensual de Upstash Redis alcanzada ({usados}/{tope_redis} comandos)."
        )

    try:
        cred = obtener_credencial_upstash(ruta=ruta_secreto)
        url = validar_url_upstash_segura(cred["redis_rest_url"])
        tok = cred["redis_read_only_token"] if (solo_lectura and cred.get("redis_read_only_token")) else cred["redis_rest_token"]
        if not tok:
            raise ErrorUpstashOR27("No hay token REST de Redis configurado en DPAPI.")

        hdrs = {"Authorization": f"Bearer {tok}"}
        cuerpo = [str(x) for x in comando]
        resp = http_transport("POST", url, hdrs, cuerpo) if http_transport is not None else _http_upstash_real("POST", url, headers=hdrs, payload=cuerpo)
        if not isinstance(resp, dict) or ("error" in resp and resp["error"]):
            err_txt = seguridad_llm.redactar_pii_y_secretos_l1(str((resp or {}).get("error") or "Error Redis REST"))["texto"]
            raise ErrorUpstashOR27(f"Error en comando Upstash Redis ({verbo}): {err_txt[:200]}")

        with _LOCK_CONTADORES:
            _CONTADOR_REDIS_MES[mes] = _CONTADOR_REDIS_MES.get(mes, 0) + 1
        if usar_sql_r:
            finops.registrar_uso_y_costo(
                task_id="upstash-redis",
                agent_role="conector_upstash",
                proveedor_cli="upstash-redis",
                modelo="redis-serverless-free",
                familia="upstash",
                token_source="compute",
                emitir_sse=False,
            )
    finally:
        finops.liberar_reserva_cuota_conector(res_r_id)

    return {"ok": True, "comando": verbo, "result": resp.get("result")}


def limpiar_namespace_redis_tarea(
    task_id: str,
    *,
    ruta_secreto: Path | None = None,
    http_transport: Callable[[str, str, dict[str, str], list], dict] | None = None,
) -> dict:
    """Limpia únicamente las claves `or27:app:{slug}:*` de una tarea al apagar su Sandbox (nunca usa FLUSHDB)."""
    prefijo = namespace_redis_tarea(task_id)
    cursor = "0"
    eliminadas = 0
    for _ in range(10):
        res_scan = ejecutar_comando_redis(
            ["SCAN", cursor, "MATCH", f"{prefijo}*", "COUNT", "100"],
            ruta_secreto=ruta_secreto,
            http_transport=http_transport,
        )
        par = res_scan.get("result")
        if not isinstance(par, list) or len(par) < 2:
            break
        cursor = str(par[0])
        claves = [str(k) for k in (par[1] or ()) if str(k).startswith(prefijo)]
        if claves:
            res_del = ejecutar_comando_redis(
                ["DEL", *claves],
                ruta_secreto=ruta_secreto,
                http_transport=http_transport,
            )
            eliminadas += int(res_del.get("result") or 0)
        if cursor == "0":
            break
    return {"namespace": prefijo, "claves_eliminadas": eliminadas}


def publicar_mensaje_qstash(
    destino_url: str,
    payload: dict | list | str,
    *,
    delay_segundos: int = 0,
    reintentos: int = 3,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    ruta_secreto: Path | None = None,
    http_transport: Callable[[str, str, dict[str, str], dict | list | bytes | None], dict] | None = None,
) -> dict:
    """Encola un mensaje o webhook HTTP diferido en `Upstash QStash` bajo guarda de `900 / 1,000 msg/día`."""
    if contiene_sensibles:
        raise ErrorSeguridadUpstash("Bloqueado en QStash Free: el mensaje contiene PII o datos sensibles.")
    if (strict_region or "").strip():
        raise ErrorSeguridadUpstash(f"Bloqueado en QStash por strict_region_residency ({strict_region!r}).")

    texto_inspeccion = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    if (
        compuertas.evaluar_g0(texto_inspeccion[:24000] if len(texto_inspeccion) >= 3 else "ok_msg")["contiene_sensibles"]
        or seguridad_llm.redactar_pii_y_secretos_l1(texto_inspeccion)["total_redacciones"] > 0
    ):
        raise ErrorSeguridadUpstash("El cuerpo del mensaje QStash contiene PII o credenciales detectadas por G0/DLP L1.")

    dest_ok = validar_destino_webhook_qstash(destino_url)
    dia = _clave_dia_utc()
    tope_qstash = int(finops.valor_catalogo("cuotas_upstash", "qstash_mensajes_tope_preventivo"))
    usar_sql_q = _persistencia_upstash_activa(es_transporte_simulado=(http_transport is not None))
    res_q_id = ""
    if usar_sql_q:
        desde_q = max(finops.inicio_dia_utc_ts(), _UPSTASH_REINICIO_TEST_TS)
        res_q = finops.verificar_y_reservar_cuota_conector(
            "upstash-qstash",
            tope_preventivo=tope_qstash,
            unidades=1.0,
            metrica="operaciones_count",
            desde_ts=desde_q,
        )
        if not res_q["permitido"]:
            raise ErrorSeguridadUpstash(
                f"Guarda preventiva diaria de QStash alcanzada ({int(res_q['usado'])}/{tope_qstash} mensajes hoy)."
            )
        res_q_id = res_q["reserva_id"]
    usados_hoy = mensajes_qstash_usados_hoy()
    if (not usar_sql_q) and (usados_hoy + 1 > tope_qstash):
        raise ErrorSeguridadUpstash(
            f"Guarda preventiva diaria de QStash alcanzada ({usados_hoy}/{tope_qstash} mensajes hoy)."
        )

    try:
        cred = obtener_credencial_upstash(ruta=ruta_secreto)
        if not cred.get("qstash_token"):
            raise ErrorUpstashOR27("No hay token QStash sellado en DPAPI.")

        url_pub = validar_url_upstash_segura(f"{QSTASH_API_BASE}/publish/{dest_ok}")
        hdrs: dict[str, str] = {
            "Authorization": f"Bearer {cred['qstash_token']}",
            "Upstash-Retries": str(max(0, min(3, int(reintentos)))),
        }
        if int(delay_segundos or 0) > 0:
            hdrs["Upstash-Delay"] = f"{min(604800, int(delay_segundos))}s"

        cuerpo_envio: dict | list | bytes = payload.encode("utf-8") if isinstance(payload, str) else payload
        if isinstance(cuerpo_envio, bytes):
            hdrs["Content-Type"] = "text/plain; charset=utf-8"

        resp = (
            http_transport("POST", url_pub, hdrs, cuerpo_envio)
            if http_transport is not None
            else _http_upstash_real("POST", url_pub, headers=hdrs, payload=cuerpo_envio)
        )
        if not isinstance(resp, dict) or not resp.get("messageId"):
            raise ErrorUpstashOR27("QStash no devolvió un messageId válido.")

        with _LOCK_CONTADORES:
            _CONTADOR_QSTASH_DIA[dia] = _CONTADOR_QSTASH_DIA.get(dia, 0) + 1
        if usar_sql_q:
            finops.registrar_uso_y_costo(
                task_id="upstash-qstash",
                agent_role="conector_upstash",
                proveedor_cli="upstash-qstash",
                modelo="qstash-free",
                familia="upstash",
                token_source="compute",
                emitir_sse=False,
            )
    finally:
        finops.liberar_reserva_cuota_conector(res_q_id)

    return {
        "encolado": True,
        "message_id": str(resp["messageId"]),
        "destino": dest_ok,
        "delay_segundos": max(0, int(delay_segundos or 0)),
        "costo_usd": 0.0,
    }


def verificar_mcp_remoto_upstash(
    *,
    ruta_secreto: Path | None = None,
    http_transport: Callable[[str, str, dict[str, str], dict], dict] | None = None,
) -> dict:
    """Invoca `redis_list_databases` (solo lectura) en `https://mcp.upstash.com/mcp` y blinda la salida con `nonce`."""
    from . import perfiles_mcp

    cred = obtener_credencial_upstash(ruta=ruta_secreto)
    url = validar_url_upstash_segura(UPSTASH_MCP_URL)
    hdrs = {
        "Authorization": f"Bearer {cred['email']}:{cred['api_key']}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    init_body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "or27-upstash-verifier", "version": "4.9.0"},
        },
    }
    call_body = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {"name": "redis_list_databases", "arguments": {}},
    }

    if http_transport is not None:
        _ = http_transport("POST", url, hdrs, init_body)
        resp_call = http_transport("POST", url, hdrs, call_body)
    else:
        req_init = urllib.request.Request(url, data=json.dumps(init_body).encode("utf-8"), headers=hdrs, method="POST")
        sid = ""
        with urllib.request.urlopen(req_init, timeout=TIMEOUT_UPSTASH_S) as r1:
            sid = r1.headers.get("Mcp-Session-Id") or r1.headers.get("mcp-session-id") or ""
            _ = r1.read(256 * 1024)
        hdrs_call = dict(hdrs)
        if sid:
            hdrs_call["Mcp-Session-Id"] = sid
        req_call = urllib.request.Request(url, data=json.dumps(call_body).encode("utf-8"), headers=hdrs_call, method="POST")
        with urllib.request.urlopen(req_call, timeout=TIMEOUT_UPSTASH_S) as r2:
            cuerpo_txt = r2.read(1024 * 1024).decode("utf-8", "replace")
        json_line = cuerpo_txt.strip()
        for ln in cuerpo_txt.splitlines():
            if ln.startswith("data:"):
                cand = ln[5:].strip()
                if cand.startswith("{"):
                    json_line = cand
                    break
        resp_call = json.loads(json_line)

    if isinstance(resp_call, dict) and "error" in resp_call:
        raise ErrorUpstashOR27(f"Upstash MCP devolvió error en redis_list_databases: {resp_call['error']}")
    res_obj = (resp_call.get("result") if isinstance(resp_call, dict) else {}) or {}
    es_err = bool(res_obj.get("isError"))
    blindado = perfiles_mcp.blindar_respuesta_conector_externo(
        json.dumps(res_obj, ensure_ascii=False)[:4000],
        conector="upstash_mcp",
    )
    return {
        "ok": not es_err,
        "herramienta": "redis_list_databases",
        "nonce": blindado["nonce"],
        "sobre_seguro": blindado["sobre_seguro"],
    }


def estado_upstash(*, ruta_secreto: Path | None = None) -> dict:
    """Estado sanitizado (0 email, 0 llaves, 0 tokens) para `/api/upstash/estado`, `/api/capacidades` y `#finops`."""
    cred_ok = False
    redis_ok = False
    qstash_ok = False
    huella = ""
    redis_host = ""
    try:
        cred = obtener_credencial_upstash(ruta=ruta_secreto)
        cred_ok = True
        huella = cred["fingerprint_sha256_12"]
        redis_ok = bool(cred["redis_rest_url"] and cred["redis_rest_token"])
        qstash_ok = bool(cred["qstash_token"])
        if cred["redis_rest_url"]:
            redis_host = urllib.parse.urlsplit(cred["redis_rest_url"]).hostname or ""
    except ErrorUpstashOR27:
        pass

    cmd_mes = comandos_redis_usados_mes()
    msg_dia = mensajes_qstash_usados_hoy()

    return {
        "proveedor": "upstash",
        "plan": "Free Plan ($0.00/mes SIN tarjeta · Redis 500k cmd/mes + QStash 1,000 msg/día)",
        "credencial_configurada": cred_ok,
        "redis_listo": redis_ok,
        "redis_host": redis_host,
        "qstash_listo": qstash_ok,
        "listo": bool(cred_ok and redis_ok and qstash_ok),
        "fingerprint_sha256_12": huella,
        "mcp_url": UPSTASH_MCP_URL,
        "guardas_free_tier": {
            "plan_unico_permitido": "free",
            "redis_comandos_mes_usados_sesion": cmd_mes,
            "redis_tope_preventivo_mes": TOPE_PREVENTIVO_REDIS_COMANDOS_MES,
            "redis_limite_free_mes": LIMITE_REDIS_COMANDOS_MES_FREE,
            "qstash_mensajes_hoy_sesion": msg_dia,
            "qstash_tope_preventivo_dia": TOPE_PREVENTIVO_QSTASH_MSG_DIA,
            "qstash_limite_free_dia": LIMITE_QSTASH_MSG_DIA_FREE,
        },
    }
