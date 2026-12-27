"""Integración Serverless PostgreSQL con Neon (`neon.tech` / `neon.com`) en OR27 (Fase 2.2 · ADR-019).

Capacidades e Invariantes Zero-Trust:
1. Custodia cifrada con Windows DPAPI (`%LOCALAPPDATA%\\OR27\\seguridad\\neon-token.dpapi`), absorbiendo en memoria
   la llave API `napi_*` y metadatos del proyecto vinculado sin imprimir jamás DSNs, contraseñas ni llaves en logs/chat.
2. Aprovisionamiento en `<500 ms` de ramas PostgreSQL aisladas Copy-on-Write (`init_source="schema-only"`, `expires_at`
   automático para recolección de basura del lado del servidor y `suspend_timeout_seconds=300` scale-to-zero `0.25 CU`)
   para aplicaciones Full-Stack desplegadas en el Sandbox de Cloud Run (`/preview/{id}/`), sin tocar jamás `or27-pg-central`.
3. Lista blanca estricta anti-SSRF exclusiva a `https://console.neon.tech/api/v2/...` y `https://mcp.neon.tech/mcp`.
4. Confinamiento Enterprise: bloquea cargas con `contiene_sensibles=True` (`G0` / DLP L1) o `strict_region`
   (manteniéndolas en `or27-lab-2026` `us-central1` bajo términos GCP Enterprise).
5. Guardas preventivas sobre el Free Plan ($0.00/mes sin tarjeta: hasta 100 proyectos, <= 8/10 ramas simultáneas por
   proyecto y <= 85/100 CU-horas/mes).
"""
from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time
from typing import Callable
import urllib.error
import urllib.parse
import urllib.request

from . import estado as db, finops
from .seguridad_azure import desproteger, proteger, restringir_acl

NEON_API_BASE = "https://console.neon.tech/api/v2"
NEON_MCP_URL = "https://mcp.neon.tech/mcp"
HOSTS_NEON_PERMITIDOS = frozenset({"console.neon.tech", "mcp.neon.tech"})
TIMEOUT_NEON_S = 15.0

MAX_RAMAS_ACTIVA_GUARD = int(finops.valor_catalogo("cuotas_neon", "ramas_activas_guarda_max"))
LIMITE_RAMAS_PROYECTO_FREE = int(finops.valor_catalogo("cuotas_neon", "ramas_por_proyecto_free"))
LIMITE_PROYECTOS_FREE = int(finops.valor_catalogo("cuotas_neon", "proyectos_free_max"))
LIMITE_CU_HORAS_MES_FREE = float(finops.valor_catalogo("cuotas_neon", "cu_horas_mes_free"))
TOPE_PREVENTIVO_CU_HORAS_MES = float(finops.valor_catalogo("cuotas_neon", "cu_horas_tope_preventivo"))

_PATRON_API_KEY_NEON = re.compile(r"^napi_[A-Za-z0-9]{32,120}$")
_PATRON_ID_NEON = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{2,95}$")
_PATRON_DETECTAR_POSTGRES_CODIGO = re.compile(
    r"(?:\b(?:psycopg2?(?:-binary)?|asyncpg|pg-promise|drizzle-orm/neon)\b|"
    r"@neondatabase/serverless|postgresql(?:\+asyncpg|\+psycopg)?://)",
    re.I,
)


class ErrorNeonOR27(RuntimeError):
    """Error operativo sanitizado de Neon (jamás incluye `napi_*` ni contraseñas PostgreSQL)."""


class ErrorSeguridadNeon(PermissionError):
    """Violación de frontera Zero-Trust, anti-SSRF, PII o cuota preventiva del plan gratuito."""


def ruta_secreto_neon() -> Path:
    override = (os.getenv("OR27_NEON_SECRET_PATH") or "").strip()
    if override:
        return Path(override)
    if os.name == "nt" and os.getenv("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "neon-token.dpapi"
    base_posix = Path(os.getenv("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base_posix / "or27" / "seguridad" / "neon-token.sec"


def validar_formato_api_key_neon(api_key_cruda: str | bytes) -> str:
    """Valida prefijo `napi_*` rechazando corrupción BOM/UTF-16 sin exponer el secreto en errores."""
    if isinstance(api_key_cruda, bytes):
        if api_key_cruda.startswith((b"\xff\xfe", b"\xfe\xff", b"\xef\xbb\xbf")):
            raise ErrorNeonOR27("La llave API de Neon contiene marca BOM; usa UTF-8 puro sin BOM.")
        try:
            txt = api_key_cruda.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ErrorNeonOR27("La llave API de Neon no es UTF-8 válido.") from exc
    else:
        txt = str(api_key_cruda or "")
    if txt.startswith("\ufeff") or "\x00" in txt:
        raise ErrorNeonOR27("Se detectó BOM o bytes nulos en la llave API de Neon.")
    limpio = txt.strip()
    if not _PATRON_API_KEY_NEON.fullmatch(limpio):
        raise ErrorNeonOR27("Formato inválido de llave API Neon (se esperaba `napi_` + caracteres alfanuméricos).")
    return limpio


def validar_url_neon_segura(url: str) -> str:
    """Garantiza anti-SSRF estricto hacia `console.neon.tech/api/v2/...` o `mcp.neon.tech/mcp`."""
    texto = (url or "").strip()
    parsed = urllib.parse.urlsplit(texto)
    if parsed.scheme != "https" or parsed.hostname not in HOSTS_NEON_PERMITIDOS or parsed.port not in (None, 443):
        raise ErrorSeguridadNeon(f"URL bloqueada fuera de la lista blanca oficial de Neon: {url!r}")
    if parsed.username or parsed.password or parsed.fragment or ".." in parsed.path:
        raise ErrorSeguridadNeon("Credenciales en URL o path traversal prohibidos en cliente Neon.")
    if parsed.hostname == "console.neon.tech" and not parsed.path.startswith("/api/v2/"):
        raise ErrorSeguridadNeon(f"Ruta no autorizada en console.neon.tech: {parsed.path!r}")
    if parsed.hostname == "mcp.neon.tech" and parsed.path != "/mcp":
        raise ErrorSeguridadNeon(f"Ruta no autorizada en mcp.neon.tech: {parsed.path!r}")
    return texto


def huella_api_key_neon(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("ascii")).hexdigest()[:12]


def sanitizar_dsn_postgres(dsn: str) -> str:
    """Enmascara usuario/contraseña en cualquier URI PostgreSQL antes de exponer metadatos diagnósticos."""
    if not dsn:
        return ""
    return re.sub(r"(postgres(?:ql)?(?:\+[A-Za-z0-9_]+)?://)[^/@\s]+@", r"\1***:***@", str(dsn))


def _proteger_blob_neon(raw: bytes) -> tuple[bytes, str]:
    if os.name == "nt":
        return proteger(raw), "dpapi_windows"
    sobre = json.dumps({"modo": "posix_0600", "b64": base64.b64encode(raw).decode("ascii")}).encode("utf-8")
    return sobre, "posix_0600"


def _desproteger_blob_neon(blob: bytes) -> bytes:
    if os.name == "nt":
        return desproteger(blob)
    datos = json.loads(blob.decode("utf-8"))
    if not isinstance(datos, dict) or datos.get("modo") != "posix_0600":
        raise ErrorNeonOR27("Sobre de credencial local de Neon inválido.")
    return base64.b64decode(str(datos.get("b64") or ""))


def guardar_credencial_neon_dpapi(
    api_key: str | bytes,
    *,
    project_id: str = "",
    org_id: str = "",
    default_branch_id: str = "",
    servicios_activos: list[str] | tuple[str, ...] = (),
    ruta: Path | None = None,
) -> dict:
    """Cifra y sella la llave `napi_*` y el vínculo de proyecto en DPAPI fuera de Git y OneDrive."""
    llave = validar_formato_api_key_neon(api_key)
    proj = (project_id or "").strip()
    org = (org_id or "").strip()
    br = (default_branch_id or "").strip()
    for etiqueta, val in (("project_id", proj), ("org_id", org), ("default_branch_id", br)):
        if val and not _PATRON_ID_NEON.fullmatch(val):
            raise ErrorNeonOR27(f"Identificador Neon inválido en {etiqueta}.")

    destino = Path(ruta) if ruta is not None else ruta_secreto_neon()
    destino.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        restringir_acl(destino.parent)
    else:
        os.chmod(destino.parent, 0o700)

    payload = {
        "provider": "neon",
        "api_key": llave,
        "project_id": proj,
        "org_id": org,
        "default_branch_id": br,
        "servicios_activos": [str(s)[:40] for s in (servicios_activos or ())],
        "updated_at": time.time(),
    }
    cifrado, esquema = _proteger_blob_neon(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    temporal: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=destino.parent, prefix="neon-", delete=False) as fh:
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

    return {
        "configurado": True,
        "almacen": esquema,
        "ruta_almacen": str(destino),
        "project_vinculado": bool(proj),
        "org_vinculada": bool(org),
        "servicios_activos": payload["servicios_activos"],
        "fingerprint_sha256_12": huella_api_key_neon(llave),
    }


def importar_y_sellar_config_neon_local(
    *,
    raiz_proyecto: Path | None = None,
    ruta_mcp_config: Path | None = None,
    ruta_destino_dpapi: Path | None = None,
) -> dict:
    """Importa en memoria la llave `napi_*` configurada por `neon init` + `.neon` + `.env.local` hacia DPAPI.

    Endurece además las ACLs NTFS de `.env.local` y `.neon` sin imprimir jamás ningún valor secreto.
    """
    raiz = Path(raiz_proyecto) if raiz_proyecto is not None else db.ROOT
    mcp_cfg_path = (
        Path(ruta_mcp_config)
        if ruta_mcp_config is not None
        else (Path.home() / ".gemini" / "config" / "mcp_config.json")
    )

    api_key_hallada = ""
    if mcp_cfg_path.is_file():
        texto_mcp = mcp_cfg_path.read_text(encoding="utf-8", errors="ignore")
        m_key = re.search(r"\bnapi_[A-Za-z0-9]{32,120}\b", texto_mcp)
        if m_key:
            api_key_hallada = m_key.group(0)

    if not api_key_hallada:
        env_key = (os.getenv("OR27_NEON_API_KEY") or os.getenv("NEON_API_KEY") or "").strip()
        if env_key:
            api_key_hallada = env_key

    if not api_key_hallada:
        raise ErrorNeonOR27("No se encontró una llave `napi_*` en la configuración MCP local ni en variables de entorno.")

    proj_id = ""
    org_id = ""
    branch_id = ""
    archivo_neon = raiz / ".neon"
    if archivo_neon.is_file():
        if os.name == "nt":
            try:
                restringir_acl(archivo_neon)
            except Exception:
                pass
        try:
            meta_neon = json.loads(archivo_neon.read_text(encoding="utf-8"))
            if isinstance(meta_neon, dict):
                proj_id = str(meta_neon.get("projectId") or meta_neon.get("project_id") or "").strip()
                org_id = str(meta_neon.get("orgId") or meta_neon.get("org_id") or "").strip()
                branch_id = str(meta_neon.get("branchId") or meta_neon.get("branch_id") or "").strip()
        except ValueError:
            pass

    servicios: list[str] = []
    archivo_env = raiz / ".env.local"
    if archivo_env.is_file():
        if os.name == "nt":
            try:
                restringir_acl(archivo_env)
            except Exception:
                pass
        claves_env = {
            ln.split("=", 1)[0].strip()
            for ln in archivo_env.read_text(encoding="utf-8", errors="ignore").splitlines()
            if "=" in ln and not ln.lstrip().startswith("#")
        }
        if "DATABASE_URL" in claves_env:
            servicios.append("postgres")
        if "NEON_AUTH_BASE_URL" in claves_env:
            servicios.append("neon_auth")
        if "NEON_FUNCTION_HOST_SUFFIX" in claves_env:
            servicios.append("neon_functions")
        if "AWS_ENDPOINT_URL_S3" in claves_env:
            servicios.append("object_storage_s3")
        if "NEON_REALTIME_URL" in claves_env:
            servicios.append("neon_realtime")
        if not branch_id:
            for ln in archivo_env.read_text(encoding="utf-8", errors="ignore").splitlines():
                if ln.startswith("NEON_BRANCH_ID="):
                    val_b = ln.split("=", 1)[1].strip().strip("\"'")
                    if _PATRON_ID_NEON.fullmatch(val_b):
                        branch_id = val_b
                    break

    return guardar_credencial_neon_dpapi(
        api_key_hallada,
        project_id=proj_id,
        org_id=org_id,
        default_branch_id=branch_id,
        servicios_activos=servicios or ["postgres"],
        ruta=ruta_destino_dpapi,
    )


def obtener_credencial_neon(*, ruta: Path | None = None) -> dict:
    """Lee en memoria la credencial cifrada de Neon desde DPAPI (o override efímero en pruebas)."""
    env_key = (os.getenv("OR27_NEON_API_KEY") or "").strip()
    if env_key and ruta is None:
        llave = validar_formato_api_key_neon(env_key)
        return {
            "api_key": llave,
            "project_id": (os.getenv("OR27_NEON_PROJECT_ID") or "").strip(),
            "org_id": (os.getenv("OR27_NEON_ORG_ID") or "").strip(),
            "default_branch_id": (os.getenv("OR27_NEON_BRANCH_ID") or "").strip(),
            "servicios_activos": ["postgres"],
            "fuente": "env_or27",
            "fingerprint_sha256_12": huella_api_key_neon(llave),
        }

    origen = Path(ruta) if ruta is not None else ruta_secreto_neon()
    if not origen.is_file():
        raise ErrorNeonOR27("No hay credencial de Neon sellada en DPAPI.")
    try:
        datos = json.loads(_desproteger_blob_neon(origen.read_bytes()).decode("utf-8"))
    except Exception as exc:
        raise ErrorNeonOR27("No se pudo descifrar el almacén DPAPI de Neon.") from exc
    llave = validar_formato_api_key_neon(datos.get("api_key", ""))
    return {
        "api_key": llave,
        "project_id": str(datos.get("project_id") or ""),
        "org_id": str(datos.get("org_id") or ""),
        "default_branch_id": str(datos.get("default_branch_id") or ""),
        "servicios_activos": list(datos.get("servicios_activos") or ["postgres"]),
        "fuente": "dpapi_local",
        "fingerprint_sha256_12": huella_api_key_neon(llave),
    }


def neon_disponible(*, ruta_secreto: Path | None = None) -> bool:
    try:
        cred = obtener_credencial_neon(ruta=ruta_secreto)
        return bool(cred.get("api_key") and cred.get("project_id"))
    except ErrorNeonOR27:
        return False


def proyecto_requiere_postgres(archivos: list[dict]) -> bool:
    """Detecta estáticamente si una aplicación Full-Stack/API generada solicita PostgreSQL en lugar de SQLite."""
    for item in archivos or ():
        ruta = str(item.get("ruta") or "").casefold()
        if not ruta.endswith((".py", ".txt", ".toml", ".json", ".js", ".mjs", ".ts", ".tsx", ".sql")):
            continue
        raw = item.get("contenido", "")
        if isinstance(raw, (bytes, bytearray)):
            try:
                texto = bytes(raw).decode("utf-8")
            except UnicodeDecodeError:
                continue
        else:
            texto = str(raw or "")
        if _PATRON_DETECTAR_POSTGRES_CODIGO.search(texto):
            return True
    return False


def _http_neon_real(
    metodo: str,
    url: str,
    *,
    api_key: str,
    payload: dict | None = None,
    timeout_s: float = TIMEOUT_NEON_S,
) -> dict:
    url_ok = validar_url_neon_segura(url)
    cuerpo = json.dumps(payload).encode("utf-8") if payload is not None else None
    cabeceras = {
        "Accept": "application/json",
        "Authorization": f"Bearer {api_key}",
        "User-Agent": "OR27-ControlPlane-Neon/4.8",
    }
    if cuerpo is not None:
        cabeceras["Content-Type"] = "application/json"
    req = urllib.request.Request(url_ok, data=cuerpo, headers=cabeceras, method=metodo.upper())
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = resp.read(4 * 1024 * 1024)
            return json.loads(raw.decode("utf-8")) if raw else {}
    except urllib.error.HTTPError as exc:
        detalle = ""
        try:
            err_body = exc.read(4096).decode("utf-8", "replace")
            detalle = sanitizar_dsn_postgres(err_body)[:240]
        except Exception:
            pass
        raise ErrorNeonOR27(f"Neon API v2 devolvió HTTP {exc.code}: {detalle}") from exc
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise ErrorNeonOR27(f"Error de red consultando Neon API v2: {sanitizar_dsn_postgres(str(exc))[:200]}") from exc


def consultar_salud_proyecto_neon(
    *,
    project_id: str = "",
    ruta_secreto: Path | None = None,
    http_transport: Callable[[str, str, dict | None], dict] | None = None,
) -> dict:
    """Consulta consumo real de CU-horas, almacenamiento y ramas activas del proyecto vinculado en Neon API v2."""
    cred = obtener_credencial_neon(ruta=ruta_secreto)
    pid = (project_id or cred["project_id"]).strip()
    if not pid or not _PATRON_ID_NEON.fullmatch(pid):
        raise ErrorNeonOR27("No hay un project_id de Neon válido vinculado.")

    def _call(metodo: str, path: str, body: dict | None = None) -> dict:
        url = validar_url_neon_segura(f"{NEON_API_BASE}{path}")
        if http_transport is not None:
            return http_transport(metodo, url, body)
        return _http_neon_real(metodo, url, api_key=cred["api_key"], payload=body)

    info_proj = _call("GET", f"/projects/{urllib.parse.quote(pid, safe='')}")
    info_branches = _call("GET", f"/projects/{urllib.parse.quote(pid, safe='')}/branches")

    proj_obj = info_proj.get("project") if isinstance(info_proj.get("project"), dict) else info_proj
    ramas_lista = info_branches.get("branches") if isinstance(info_branches.get("branches"), list) else []

    compute_seconds = float(proj_obj.get("compute_time_seconds") or 0.0)
    cu_horas_mes = round(compute_seconds / 3600.0, 4)
    bytes_sinteticos = int(proj_obj.get("synthetic_storage_size") or 0)
    storage_mib = round(bytes_sinteticos / (1024 * 1024), 2)

    return {
        "proveedor": "neon",
        "costo_usd": 0.0,
        "project_nombre": str(proj_obj.get("name") or "neon-project"),
        "pg_version": proj_obj.get("pg_version"),
        "region_id": str(proj_obj.get("region_id") or ""),
        "ramas_activas": len(ramas_lista),
        "limite_ramas_free": LIMITE_RAMAS_PROYECTO_FREE,
        "guarda_ramas_max": MAX_RAMAS_ACTIVA_GUARD,
        "cu_horas_consumidas_mes": cu_horas_mes,
        "tope_preventivo_cu_horas": TOPE_PREVENTIVO_CU_HORAS_MES,
        "limite_cu_horas_free": LIMITE_CU_HORAS_MES_FREE,
        "storage_mib": storage_mib,
        "en_guarda_preventiva": (len(ramas_lista) >= MAX_RAMAS_ACTIVA_GUARD) or (cu_horas_mes >= TOPE_PREVENTIVO_CU_HORAS_MES),
        "servicios_activos": cred["servicios_activos"],
    }


def aprovisionar_rama_efimera_app(
    task_id: str,
    *,
    ttl_horas: int = 24,
    schema_only: bool = True,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    project_id: str = "",
    database_name: str = "neondb",
    role_name: str = "neondb_owner",
    ruta_secreto: Path | None = None,
    http_transport: Callable[[str, str, dict | None], dict] | None = None,
) -> dict:
    """Crea en `<500 ms` una rama PostgreSQL aislada Copy-on-Write (`schema-only`, scale-to-zero, TTL automático).

    Devuelve `connection_uri` únicamente en memoria interna para inyectar al contenedor Cloud Run; el resumen
    público expone solo `dsn_enmascarado` (`postgresql://***:***@...`).
    """
    if contiene_sensibles:
        raise ErrorSeguridadNeon(
            "Aprovisionamiento bloqueado en Neon Free: la tarea contiene PII o datos sensibles (confinada a GCP Enterprise)."
        )
    if (strict_region or "").strip():
        raise ErrorSeguridadNeon(
            f"Aprovisionamiento bloqueado en Neon por política strict_region_residency ({strict_region!r})."
        )

    cred = obtener_credencial_neon(ruta=ruta_secreto)
    pid = (project_id or cred["project_id"]).strip()
    if not pid or not _PATRON_ID_NEON.fullmatch(pid):
        raise ErrorNeonOR27("Falta project_id válido de Neon para crear rama efímera.")

    def _call(metodo: str, path: str, body: dict | None = None) -> dict:
        url = validar_url_neon_segura(f"{NEON_API_BASE}{path}")
        if http_transport is not None:
            return http_transport(metodo, url, body)
        return _http_neon_real(metodo, url, api_key=cred["api_key"], payload=body)

    salud = consultar_salud_proyecto_neon(project_id=pid, ruta_secreto=ruta_secreto, http_transport=http_transport)
    if salud["cu_horas_consumidas_mes"] >= TOPE_PREVENTIVO_CU_HORAS_MES:
        raise ErrorSeguridadNeon(
            f"Guarda preventiva de cómputo Neon alcanzada ({salud['cu_horas_consumidas_mes']} / {TOPE_PREVENTIVO_CU_HORAS_MES} CU-h)."
        )
    if salud["ramas_activas"] >= MAX_RAMAS_ACTIVA_GUARD:
        raise ErrorSeguridadNeon(
            f"Guarda preventiva de ramas Neon alcanzada ({salud['ramas_activas']} / {MAX_RAMAS_ACTIVA_GUARD} ramas activas)."
        )

    slug_tarea = re.sub(r"[^a-z0-9-]+", "-", (task_id or "sandbox").casefold()).strip("-")[:24] or "sandbox"
    sufijo = hashlib.sha256(f"{task_id}:{time.time()}".encode("utf-8")).hexdigest()[:6]
    nombre_rama = f"or27-app-{slug_tarea}-{sufijo}"
    horas = max(1, min(168, int(ttl_horas)))
    expira_dt = datetime.now(timezone.utc) + timedelta(hours=horas)
    expira_iso = expira_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    branch_spec: dict = {
        "name": nombre_rama,
        "expires_at": expira_iso,
    }
    if schema_only:
        branch_spec["init_source"] = "schema-only"
    if cred.get("default_branch_id") and _PATRON_ID_NEON.fullmatch(cred["default_branch_id"]):
        branch_spec["parent_id"] = cred["default_branch_id"]

    # En Neon Free Plan scale-to-zero (5 min, 0.25 CU) ya está forzado del lado del servidor;
    # enviar suspend_timeout_seconds explícito devuelve HTTP 412 en cuentas Free.
    payload_create = {
        "branch": branch_spec,
        "endpoints": [{"type": "read_write"}],
    }

    t0 = time.monotonic()
    creado = _call("POST", f"/projects/{urllib.parse.quote(pid, safe='')}/branches", payload_create)
    latencia_ms = round((time.monotonic() - t0) * 1000.0, 1)

    branch_obj = creado.get("branch") if isinstance(creado.get("branch"), dict) else {}
    branch_id = str(branch_obj.get("id") or "").strip()
    if not branch_id:
        raise ErrorNeonOR27("Neon API v2 no devolvió un branch.id al crear la rama efímera.")

    uris = creado.get("connection_uris") if isinstance(creado.get("connection_uris"), list) else []
    connection_uri = ""
    if uris and isinstance(uris[0], dict):
        connection_uri = str(uris[0].get("connection_uri") or "")

    if not connection_uri:
        # Descubrir database/role reales de la rama si difieren de neondb/neondb_owner
        db_usar = database_name
        rol_usar = role_name
        dbs_resp = creado.get("databases") if isinstance(creado.get("databases"), list) else []
        if dbs_resp and isinstance(dbs_resp[0], dict):
            db_usar = str(dbs_resp[0].get("name") or db_usar)
            rol_usar = str(dbs_resp[0].get("owner_name") or rol_usar)
        else:
            try:
                lista_dbs = _call("GET", f"/projects/{urllib.parse.quote(pid, safe='')}/branches/{urllib.parse.quote(branch_id, safe='')}/databases")
                arr_dbs = lista_dbs.get("databases") if isinstance(lista_dbs.get("databases"), list) else []
                if arr_dbs and isinstance(arr_dbs[0], dict):
                    db_usar = str(arr_dbs[0].get("name") or db_usar)
                    rol_usar = str(arr_dbs[0].get("owner_name") or rol_usar)
            except ErrorNeonOR27:
                pass
        qs = urllib.parse.urlencode(
            {
                "branch_id": branch_id,
                "database_name": db_usar,
                "role_name": rol_usar,
                "pooled": "true",
            }
        )
        uri_resp = _call("GET", f"/projects/{urllib.parse.quote(pid, safe='')}/connection_uri?{qs}")
        connection_uri = str(uri_resp.get("uri") or "")

    if not connection_uri:
        raise ErrorNeonOR27("No se obtuvo connection_uri para la rama efímera de Neon.")

    return {
        "branch_id": branch_id,
        "branch_name": str(branch_obj.get("name") or nombre_rama),
        "expires_at": str(branch_obj.get("expires_at") or expira_iso),
        "init_source": "schema-only" if schema_only else "parent-data",
        "scale_to_zero": True,
        "latencia_creacion_ms": latencia_ms,
        "connection_uri_interna": connection_uri,
        "dsn_enmascarado": sanitizar_dsn_postgres(connection_uri),
    }


def eliminar_rama_efimera_app(
    branch_id: str,
    *,
    project_id: str = "",
    ruta_secreto: Path | None = None,
    http_transport: Callable[[str, str, dict | None], dict] | None = None,
) -> dict:
    """Destruye inmediatamente una rama PostgreSQL efímera al apagar el Sandbox de Cloud Run."""
    bid = (branch_id or "").strip()
    if not bid or not _PATRON_ID_NEON.fullmatch(bid):
        raise ValueError("Identificador de rama Neon inválido.")

    cred = obtener_credencial_neon(ruta=ruta_secreto)
    pid = (project_id or cred["project_id"]).strip()
    if not pid or not _PATRON_ID_NEON.fullmatch(pid):
        raise ErrorNeonOR27("Falta project_id válido de Neon para eliminar la rama.")
    # Proteger la rama principal por defecto contra eliminación accidental
    if cred.get("default_branch_id") and bid == cred["default_branch_id"]:
        raise ErrorSeguridadNeon("Prohibido eliminar la rama principal (production/default) del proyecto Neon.")

    url = validar_url_neon_segura(
        f"{NEON_API_BASE}/projects/{urllib.parse.quote(pid, safe='')}/branches/{urllib.parse.quote(bid, safe='')}"
    )
    if http_transport is not None:
        http_transport("DELETE", url, None)
    else:
        _http_neon_real("DELETE", url, api_key=cred["api_key"], payload=None)
    return {"eliminada": True, "branch_id": bid}


def estado_neon(*, ruta_secreto: Path | None = None, consultar_remoto: bool = False) -> dict:
    """Estado seguro sin secretos ni DSNs para `/api/neon/estado`, `/api/capacidades` y `#finops`."""
    cred_ok = False
    fuente = "no_configurado"
    huella = ""
    proj_vinculado = False
    servicios: list[str] = []
    try:
        cred = obtener_credencial_neon(ruta=ruta_secreto)
        cred_ok = True
        fuente = cred["fuente"]
        huella = cred["fingerprint_sha256_12"]
        proj_vinculado = bool(cred["project_id"])
        servicios = list(cred["servicios_activos"])
    except ErrorNeonOR27:
        pass

    remoto = None
    if consultar_remoto and cred_ok and proj_vinculado:
        try:
            remoto = consultar_salud_proyecto_neon(ruta_secreto=ruta_secreto)
        except Exception as exc:
            remoto = {"error": sanitizar_dsn_postgres(str(exc))[:180]}

    return {
        "proveedor": "neon",
        "plan": "Free Plan ($0.00/mes sin tarjeta · 100 proyectos · 100 CU-h/mes · Branching CoW <500 ms)",
        "credencial_configurada": cred_ok,
        "proyecto_vinculado": proj_vinculado,
        "fuente_credencial": fuente,
        "fingerprint_sha256_12": huella,
        "listo": bool(cred_ok and proj_vinculado),
        "mcp_url": NEON_MCP_URL,
        "servicios_detectados": servicios,
        "guardas_free_tier": {
            "max_ramas_activas": MAX_RAMAS_ACTIVA_GUARD,
            "limite_ramas_free": LIMITE_RAMAS_PROYECTO_FREE,
            "tope_preventivo_cu_horas_mes": TOPE_PREVENTIVO_CU_HORAS_MES,
            "limite_cu_horas_free": LIMITE_CU_HORAS_MES_FREE,
            "init_source_default": "schema-only",
            "scale_to_zero_s": 300,
        },
        "telemetria_remota": remoto,
    }
