"""Gobierno de API Keys a escala: Broker multi-tenant de Virtual API Keys (HMAC-SHA256) e inspector GCP API Keys v2."""
from datetime import datetime, timezone
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from . import estado as db, finops, secretos_gcp
from .almacen import es_postgres
from .seguridad_gcp import ErrorSeguridadGCP, PROYECTO_AUTORIZADO, cargar_config_gcp, credenciales_gcp

PREFIJO_VIRTUAL_KEY = "or27_vk_"
_TABLAS_GOB_LISTAS: set[str] = set()
_GOB_LOCK = threading.Lock()
_CALLBACKS_AUDITORIA: list = []


def _max_edad_clave_gcp_dias() -> int:
    return int(finops.valor_catalogo("gobierno_claves_defecto", "max_edad_clave_gcp_dias"))


class ErrorGobiernoClave(PermissionError):
    def __init__(self, codigo_http: int, mensaje: str, *, motivo: str = "auth_error", key_prefix: str = ""):
        super().__init__(mensaje)
        self.codigo_http = int(codigo_http)
        self.motivo = motivo
        self.key_prefix = key_prefix


def registrar_hook_auditoria(fn) -> None:
    if fn not in _CALLBACKS_AUDITORIA:
        _CALLBACKS_AUDITORIA.append(fn)


def _emitir_auditoria(**evento) -> None:
    for fn in list(_CALLBACKS_AUDITORIA):
        try:
            fn(**evento)
        except Exception:
            pass


def asegurar_tablas_gobierno() -> None:
    clave_db = "postgres" if es_postgres() else f"sqlite:{db.DB}"
    with _GOB_LOCK:
        if clave_db in _TABLAS_GOB_LISTAS:
            return
        if es_postgres():
            from .almacen import postgres

            with postgres.conexion_pg() as conn:
                if not postgres.tablas_existen_pg(
                    "orquestador.virtual_api_keys",
                    "orquestador.credential_audit_log",
                    conn=conn,
                ):
                    conn.execute(
                        """CREATE TABLE IF NOT EXISTS orquestador.virtual_api_keys (
                            id TEXT PRIMARY KEY,
                            key_prefix TEXT NOT NULL,
                            key_hmac_sha256 TEXT NOT NULL UNIQUE,
                            nombre TEXT NOT NULL,
                            tenant_id TEXT NOT NULL,
                            allowed_models JSONB NOT NULL DEFAULT '[]'::jsonb,
                            rpm_limit INTEGER NOT NULL DEFAULT 0,
                            tpm_limit INTEGER NOT NULL DEFAULT 0,
                            max_daily_usd DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                            modo_finops TEXT NOT NULL DEFAULT 'simulacion_paralela',
                            status TEXT NOT NULL DEFAULT 'active',
                            replaced_by TEXT NOT NULL DEFAULT '',
                            grace_until DOUBLE PRECISION,
                            expires_at DOUBLE PRECISION,
                            last_used_at DOUBLE PRECISION,
                            created DOUBLE PRECISION NOT NULL
                        )"""
                    )
                    conn.execute(
                        "CREATE INDEX IF NOT EXISTS virtual_api_keys_tenant_idx ON orquestador.virtual_api_keys (tenant_id, status)"
                    )
                    conn.execute(
                        """CREATE TABLE IF NOT EXISTS orquestador.credential_audit_log (
                            id BIGSERIAL PRIMARY KEY,
                            action TEXT NOT NULL,
                            outcome TEXT NOT NULL,
                            actor TEXT NOT NULL DEFAULT '',
                            tenant_id TEXT NOT NULL DEFAULT '',
                            key_id TEXT NOT NULL DEFAULT '',
                            key_prefix TEXT NOT NULL DEFAULT '',
                            resource TEXT NOT NULL DEFAULT '',
                            detail JSONB NOT NULL DEFAULT '{}'::jsonb,
                            created DOUBLE PRECISION NOT NULL
                        )"""
                    )
                    conn.execute(
                        "CREATE INDEX IF NOT EXISTS credential_audit_created_idx ON orquestador.credential_audit_log (created DESC, outcome)"
                    )
        else:
            db.DB.parent.mkdir(parents=True, exist_ok=True)
            with db.conexion() as conn:
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS virtual_api_keys (
                        id TEXT PRIMARY KEY,
                        key_prefix TEXT NOT NULL,
                        key_hmac_sha256 TEXT NOT NULL UNIQUE,
                        nombre TEXT NOT NULL,
                        tenant_id TEXT NOT NULL,
                        allowed_models TEXT NOT NULL DEFAULT '[]',
                        rpm_limit INTEGER NOT NULL DEFAULT 0,
                        tpm_limit INTEGER NOT NULL DEFAULT 0,
                        max_daily_usd REAL NOT NULL DEFAULT 0.0,
                        modo_finops TEXT NOT NULL DEFAULT 'simulacion_paralela',
                        status TEXT NOT NULL DEFAULT 'active',
                        replaced_by TEXT NOT NULL DEFAULT '',
                        grace_until REAL,
                        expires_at REAL,
                        last_used_at REAL,
                        created REAL NOT NULL
                    )"""
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS virtual_api_keys_tenant_idx ON virtual_api_keys (tenant_id, status)"
                )
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS credential_audit_log (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        action TEXT NOT NULL,
                        outcome TEXT NOT NULL,
                        actor TEXT NOT NULL DEFAULT '',
                        tenant_id TEXT NOT NULL DEFAULT '',
                        key_id TEXT NOT NULL DEFAULT '',
                        key_prefix TEXT NOT NULL DEFAULT '',
                        resource TEXT NOT NULL DEFAULT '',
                        detail TEXT NOT NULL DEFAULT '{}',
                        created REAL NOT NULL
                    )"""
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS credential_audit_created_idx ON credential_audit_log (created DESC, outcome)"
                )
                # I16-3.4: la tabla nace aquí, después del arranque del almacén; las migraciones diferidas por su
                # ausencia (p. ej. la columna `rol`) se aplican en cuanto existe.
                from .almacen import migraciones

                migraciones.aplicar_migraciones_sqlite(conn)
        _TABLAS_GOB_LISTAS.add(clave_db)


def calcular_hmac_clave(raw_key: str, *, gestor_secretos: secretos_gcp.GestorSecretosGCP | None = None) -> tuple[str, str]:
    pepper, fuente = secretos_gcp.obtener_pepper_hmac_claves(gestor=gestor_secretos)
    digest = hmac.new(pepper, raw_key.encode("utf-8"), hashlib.sha256).hexdigest()
    return digest, fuente


def extraer_prefijo_seguro(raw_key: str) -> str:
    limpia = (raw_key or "").strip()
    if limpia.startswith(PREFIJO_VIRTUAL_KEY) and len(limpia) >= 18:
        return limpia[:16]
    return "desconocido"


def _normalizar_fila_vk(fila: dict) -> dict:
    modelos = fila.get("allowed_models")
    if isinstance(modelos, str):
        try:
            modelos = json.loads(modelos)
        except ValueError:
            modelos = []
    if not isinstance(modelos, list):
        modelos = []
    cat_def = finops.cargar_catalogo_precios().get("gobierno_claves_defecto") or {}
    return {
        "id": fila["id"],
        "key_prefix": fila["key_prefix"],
        "nombre": fila["nombre"],
        "tenant_id": fila["tenant_id"],
        "allowed_models": [str(x) for x in modelos if str(x).strip()],
        "rpm_limit": int(fila["rpm_limit"] or cat_def["rpm_limit"]),
        "tpm_limit": int(fila["tpm_limit"] or cat_def["tpm_limit"]),
        "max_daily_usd": float(fila["max_daily_usd"] or cat_def["max_daily_usd"]),
        "modo_finops": fila["modo_finops"] or "simulacion_paralela",
        "rol": str(fila.get("rol") or "tenant"),
        "status": fila["status"],
        "replaced_by": fila.get("replaced_by") or "",
        "grace_until": fila.get("grace_until"),
        "expires_at": fila.get("expires_at"),
        "last_used_at": fila.get("last_used_at"),
        "created": float(fila["created"]),
    }


def modelo_permitido_por_lista(modelo: str, allowed_models: list[str] | tuple[str, ...]) -> bool:
    if not allowed_models:
        return True
    objetivo = (modelo or "").strip().casefold()
    if not objetivo:
        return True
    corto = objetivo.split(":", 1)[-1]
    for patron in allowed_models:
        p = str(patron or "").strip().casefold()
        if not p:
            continue
        if p.endswith("*"):
            base = p[:-1]
            if objetivo.startswith(base) or corto.startswith(base):
                return True
        elif objetivo == p or corto == p or p in (objetivo, corto):
            return True
    return False



def limites_clave() -> dict:
    """Mínimos y máximos admitidos para rpm, tpm y tope diario de una Virtual API Key, leídos del catálogo."""
    def _v(campo: str):
        return finops.valor_catalogo("gobierno_claves_defecto", campo)

    return {
        "rpm_limit_min": int(_v("rpm_limit_min")),
        "rpm_limit_max": int(_v("rpm_limit_max")),
        "tpm_limit_min": int(_v("tpm_limit_min")),
        "tpm_limit_max": int(_v("tpm_limit_max")),
        "max_daily_usd_min": float(_v("max_daily_usd_min")),
        "max_daily_usd_max": float(_v("max_daily_usd_max")),
    }


def emitir_clave_virtual(
    *,
    nombre: str,
    tenant_id: str,
    allowed_models: list[str] | None = None,
    rpm_limit: int | None = None,
    tpm_limit: int | None = None,
    max_daily_usd: float | None = None,
    modo_finops: str = "simulacion_paralela",
    ttl_dias: float | None = 90.0,
    actor: str = "admin_local",
    ahora_ts: float | None = None,
    gestor_secretos: secretos_gcp.GestorSecretosGCP | None = None,
) -> dict:
    """Emite una Virtual API Key devolviendo el secreto en claro UNA SOLA VEZ y persistiendo solo su HMAC-SHA256."""
    asegurar_tablas_gobierno()
    nombre_limpio = (nombre or "").strip()[:120]
    tenant_limpio = re.sub(r"[^A-Za-z0-9_.:-]+", "-", (tenant_id or "").strip())[:80].strip("-")
    if not nombre_limpio or not tenant_limpio:
        raise ValueError("nombre y tenant_id son obligatorios para emitir una Virtual API Key.")
    if modo_finops not in finops.MODOS_FINOPS_VALIDOS:
        raise ValueError(f"modo_finops inválido: {modo_finops!r}")

    ahora = time.time() if ahora_ts is None else float(ahora_ts)
    key_id = uuid.uuid4().hex
    etiqueta_pref = secrets.token_hex(4)
    cuerpo_secreto = secrets.token_urlsafe(32)
    raw_key = f"{PREFIJO_VIRTUAL_KEY}{etiqueta_pref}_{cuerpo_secreto}"
    key_prefix = f"{PREFIJO_VIRTUAL_KEY}{etiqueta_pref}"
    hmac_hex, fuente_pepper = calcular_hmac_clave(raw_key, gestor_secretos=gestor_secretos)

    lista_modelos = [str(m).strip() for m in (allowed_models or []) if str(m).strip()]
    expira = (ahora + float(ttl_dias) * 86400.0) if ttl_dias is not None and float(ttl_dias) > 0 else None
    rpm_val = int(finops.valor_catalogo("gobierno_claves_defecto", "rpm_limit")) if rpm_limit is None else int(rpm_limit)
    tpm_val = int(finops.valor_catalogo("gobierno_claves_defecto", "tpm_limit")) if tpm_limit is None else int(tpm_limit)
    usd_val = float(finops.valor_catalogo("gobierno_claves_defecto", "max_daily_usd")) if max_daily_usd is None else float(max_daily_usd)
    lim = limites_clave()
    rpm = max(lim["rpm_limit_min"], min(lim["rpm_limit_max"], rpm_val))
    tpm = max(lim["tpm_limit_min"], min(lim["tpm_limit_max"], tpm_val))
    tope_usd = max(lim["max_daily_usd_min"], min(lim["max_daily_usd_max"], usd_val))

    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            conn.execute(
                """INSERT INTO orquestador.virtual_api_keys (
                    id, key_prefix, key_hmac_sha256, nombre, tenant_id, allowed_models,
                    rpm_limit, tpm_limit, max_daily_usd, modo_finops, status, expires_at, created
                ) VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, 'active', %s, %s)""",
                (
                    key_id,
                    key_prefix,
                    hmac_hex,
                    nombre_limpio,
                    tenant_limpio,
                    json.dumps(lista_modelos),
                    rpm,
                    tpm,
                    tope_usd,
                    modo_finops,
                    expira,
                    ahora,
                ),
            )
    else:
        with db.conexion() as conn:
            conn.execute(
                """INSERT INTO virtual_api_keys (
                    id, key_prefix, key_hmac_sha256, nombre, tenant_id, allowed_models,
                    rpm_limit, tpm_limit, max_daily_usd, modo_finops, status, expires_at, created
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)""",
                (
                    key_id,
                    key_prefix,
                    hmac_hex,
                    nombre_limpio,
                    tenant_limpio,
                    json.dumps(lista_modelos),
                    rpm,
                    tpm,
                    tope_usd,
                    modo_finops,
                    expira,
                    ahora,
                ),
            )

    _emitir_auditoria(
        action="virtual_key_issued",
        outcome="allow",
        actor=actor,
        tenant_id=tenant_limpio,
        key_id=key_id,
        key_prefix=key_prefix,
        resource=f"pepper:{fuente_pepper}",
        detail={"allowed_models": lista_modelos, "rpm_limit": rpm, "tpm_limit": tpm, "modo_finops": modo_finops},
        created=ahora,
    )
    return {
        "id": key_id,
        "api_key": raw_key,  # Único momento en que se devuelve la llave completa
        "key_prefix": key_prefix,
        "pepper_source": fuente_pepper,
        "nombre": nombre_limpio,
        "tenant_id": tenant_limpio,
        "allowed_models": lista_modelos,
        "rpm_limit": rpm,
        "tpm_limit": tpm,
        "max_daily_usd": tope_usd,
        "modo_finops": modo_finops,
        "status": "active",
        "expires_at": expira,
        "created": ahora,
    }


MODELOS_PERMITIDOS_KIMI_CLAW_TRIGGER = (
    "grok:grok-4.7",
    "codex:gpt-6.2-sol",
    "opencode:minimax/MiniMax-M4",
    "vibe:mistral-5-0-flash",
)


def emitir_clave_virtual_kimi_claw(
    *,
    tenant_id: str = "kimi-claw-external",
    actor: str = "admin_local",
    ttl_dias: float = 30.0,
    ahora_ts: float | None = None,
    gestor_secretos: secretos_gcp.GestorSecretosGCP | None = None,
) -> dict:
    """Emite una Virtual API Key (`external_claw_trigger`) de privilegio mínimo para disparadores remotos Kimi Claw (0 llaves GCP)."""
    return emitir_clave_virtual(
        nombre="external_claw_trigger · Kimi Claw Zero-Trust Bridge",
        tenant_id=tenant_id,
        allowed_models=list(MODELOS_PERMITIDOS_KIMI_CLAW_TRIGGER),
        rpm_limit=int(finops.valor_catalogo("gobierno_claves_defecto", "kimi_claw_rpm_limit")),
        tpm_limit=int(finops.valor_catalogo("gobierno_claves_defecto", "kimi_claw_tpm_limit")),
        max_daily_usd=float(finops.valor_catalogo("gobierno_claves_defecto", "kimi_claw_max_daily_usd")),
        modo_finops="simulacion_paralela",
        ttl_dias=ttl_dias,
        actor=actor,
        ahora_ts=ahora_ts,
        gestor_secretos=gestor_secretos,
    )


def listar_claves_virtuales(*, tenant_id: str = "") -> list[dict]:
    """Lista metadatos de llaves virtuales jamás exponiendo hashes ni valores secretos."""
    asegurar_tablas_gobierno()
    tenant = (tenant_id or "").strip()
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            if tenant:
                filas = conn.execute(
                    "SELECT * FROM orquestador.virtual_api_keys WHERE tenant_id = %s ORDER BY created DESC",
                    (tenant,),
                ).fetchall()
            else:
                filas = conn.execute("SELECT * FROM orquestador.virtual_api_keys ORDER BY created DESC").fetchall()
            return [_normalizar_fila_vk(dict(r)) for r in filas]
    with db.conexion() as conn:
        if tenant:
            filas = conn.execute(
                "SELECT * FROM virtual_api_keys WHERE tenant_id = ? ORDER BY created DESC",
                (tenant,),
            ).fetchall()
        else:
            filas = conn.execute("SELECT * FROM virtual_api_keys ORDER BY created DESC").fetchall()
        return [_normalizar_fila_vk(dict(r)) for r in filas]


def obtener_clave_virtual(key_id: str) -> dict:
    asegurar_tablas_gobierno()
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            fila = conn.execute("SELECT * FROM orquestador.virtual_api_keys WHERE id = %s", (key_id,)).fetchone()
    else:
        with db.conexion() as conn:
            fila = conn.execute("SELECT * FROM virtual_api_keys WHERE id = ?", (key_id,)).fetchone()
    if not fila:
        raise KeyError(f"Virtual API Key no encontrada: {key_id}")
    return _normalizar_fila_vk(dict(fila))


def rotar_clave_virtual(
    key_id: str,
    *,
    ventana_gracia_s: float = 3600.0,
    ttl_dias: float | None = 90.0,
    actor: str = "admin_local",
    ahora_ts: float | None = None,
    gestor_secretos: secretos_gcp.GestorSecretosGCP | None = None,
) -> dict:
    """Rotación dual sin caída: deja la llave saliente en rotating_grace durante ventana_gracia_s y emite la nueva."""
    actual = obtener_clave_virtual(key_id)
    if actual["status"] == "revoked":
        raise ValueError("No se puede rotar una Virtual API Key ya revocada.")
    ahora = time.time() if ahora_ts is None else float(ahora_ts)
    nueva = emitir_clave_virtual(
        nombre=actual["nombre"],
        tenant_id=actual["tenant_id"],
        allowed_models=actual["allowed_models"],
        rpm_limit=actual["rpm_limit"],
        tpm_limit=actual["tpm_limit"],
        max_daily_usd=actual["max_daily_usd"],
        modo_finops=actual["modo_finops"],
        ttl_dias=ttl_dias,
        actor=actor,
        ahora_ts=ahora,
        gestor_secretos=gestor_secretos,
    )
    gracia_hasta = ahora + max(0.0, float(ventana_gracia_s))
    nuevo_estado = "rotating_grace" if gracia_hasta > ahora else "revoked"
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            conn.execute(
                """UPDATE orquestador.virtual_api_keys
                   SET status = %s, replaced_by = %s, grace_until = %s
                   WHERE id = %s""",
                (nuevo_estado, nueva["id"], gracia_hasta, key_id),
            )
    else:
        with db.conexion() as conn:
            conn.execute(
                """UPDATE virtual_api_keys
                   SET status = ?, replaced_by = ?, grace_until = ?
                   WHERE id = ?""",
                (nuevo_estado, nueva["id"], gracia_hasta, key_id),
            )
    _emitir_auditoria(
        action="virtual_key_rotated",
        outcome="allow",
        actor=actor,
        tenant_id=actual["tenant_id"],
        key_id=key_id,
        key_prefix=actual["key_prefix"],
        resource=f"replaced_by:{nueva['key_prefix']}",
        detail={"grace_until": gracia_hasta, "new_key_id": nueva["id"]},
        created=ahora,
    )
    return {
        "outgoing_key_id": key_id,
        "outgoing_key_prefix": actual["key_prefix"],
        "outgoing_status": nuevo_estado,
        "grace_until": gracia_hasta,
        "new_key": nueva,
    }


def revocar_clave_virtual(key_id: str, *, actor: str = "admin_local", ahora_ts: float | None = None) -> dict:
    actual = obtener_clave_virtual(key_id)
    ahora = time.time() if ahora_ts is None else float(ahora_ts)
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            conn.execute(
                "UPDATE orquestador.virtual_api_keys SET status = 'revoked', grace_until = %s WHERE id = %s",
                (ahora, key_id),
            )
    else:
        with db.conexion() as conn:
            conn.execute(
                "UPDATE virtual_api_keys SET status = 'revoked', grace_until = ? WHERE id = ?",
                (ahora, key_id),
            )
    _emitir_auditoria(
        action="virtual_key_revoked",
        outcome="allow",
        actor=actor,
        tenant_id=actual["tenant_id"],
        key_id=key_id,
        key_prefix=actual["key_prefix"],
        resource="virtual_api_keys",
        detail={},
        created=ahora,
    )
    return obtener_clave_virtual(key_id)


def autenticar_clave_virtual(
    raw_key: str,
    *,
    modelo_solicitado: str = "",
    recurso: str = "/api/tareas",
    origen: str = "api",
    ahora_ts: float | None = None,
    gestor_secretos: secretos_gcp.GestorSecretosGCP | None = None,
) -> dict:
    """Valida una Virtual API Key por HMAC-SHA256, expiración, ventana de gracia de rotación y lista blanca de modelos."""
    asegurar_tablas_gobierno()
    limpia = (raw_key or "").strip()
    ahora = time.time() if ahora_ts is None else float(ahora_ts)
    pref = extraer_prefijo_seguro(limpia)

    if not limpia.startswith(PREFIJO_VIRTUAL_KEY) or "_" not in limpia[len(PREFIJO_VIRTUAL_KEY) :]:
        _emitir_auditoria(
            action="virtual_key_auth",
            outcome="deny",
            actor=origen,
            tenant_id="",
            key_id="",
            key_prefix=pref,
            resource=recurso,
            detail={"reason": "invalid_format"},
            created=ahora,
        )
        raise ErrorGobiernoClave(401, "Formato de Virtual API Key inválido.", motivo="invalid_format", key_prefix=pref)

    peppers_candidatos = secretos_gcp.obtener_peppers_hmac_vigentes(gestor=gestor_secretos)
    hmacs_buscados = [
        hmac.new(pep, limpia.encode("utf-8"), hashlib.sha256).hexdigest()
        for pep, _ in peppers_candidatos
    ]
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            fila = conn.execute(
                "SELECT * FROM orquestador.virtual_api_keys WHERE key_prefix = %s",
                (pref,),
            ).fetchall()
    else:
        with db.conexion() as conn:
            fila = conn.execute(
                "SELECT * FROM virtual_api_keys WHERE key_prefix = ?",
                (pref,),
            ).fetchall()

    coincidencia = None
    for candidata in fila:
        d_cand = dict(candidata)
        almacenado = str(d_cand.get("key_hmac_sha256") or "")
        if any(hmac.compare_digest(almacenado, h_cand) for h_cand in hmacs_buscados):
            coincidencia = d_cand
            break

    if coincidencia is None:
        _emitir_auditoria(
            action="virtual_key_auth",
            outcome="deny",
            actor=origen,
            tenant_id="",
            key_id="",
            key_prefix=pref,
            resource=recurso,
            detail={"reason": "hmac_mismatch"},
            created=ahora,
        )
        raise ErrorGobiernoClave(401, "Virtual API Key inválida o desconocida.", motivo="hmac_mismatch", key_prefix=pref)

    info = _normalizar_fila_vk(coincidencia)
    if info["status"] == "revoked":
        _emitir_auditoria(
            action="virtual_key_auth",
            outcome="deny",
            actor=origen,
            tenant_id=info["tenant_id"],
            key_id=info["id"],
            key_prefix=info["key_prefix"],
            resource=recurso,
            detail={"reason": "revoked"},
            created=ahora,
        )
        raise ErrorGobiernoClave(401, "La Virtual API Key fue revocada.", motivo="revoked", key_prefix=info["key_prefix"])

    if info["status"] == "rotating_grace" and info["grace_until"] is not None and ahora > float(info["grace_until"]):
        _emitir_auditoria(
            action="virtual_key_auth",
            outcome="deny",
            actor=origen,
            tenant_id=info["tenant_id"],
            key_id=info["id"],
            key_prefix=info["key_prefix"],
            resource=recurso,
            detail={"reason": "rotation_grace_expired"},
            created=ahora,
        )
        raise ErrorGobiernoClave(
            401,
            "La ventana de gracia de rotación de esta Virtual API Key expiró; utiliza la llave rotada vigente.",
            motivo="rotation_grace_expired",
            key_prefix=info["key_prefix"],
        )

    if info["expires_at"] is not None and ahora > float(info["expires_at"]):
        _emitir_auditoria(
            action="virtual_key_auth",
            outcome="deny",
            actor=origen,
            tenant_id=info["tenant_id"],
            key_id=info["id"],
            key_prefix=info["key_prefix"],
            resource=recurso,
            detail={"reason": "expired"},
            created=ahora,
        )
        raise ErrorGobiernoClave(401, "La Virtual API Key ha expirado.", motivo="expired", key_prefix=info["key_prefix"])

    if modelo_solicitado and not modelo_permitido_por_lista(modelo_solicitado, info["allowed_models"]):
        _emitir_auditoria(
            action="virtual_key_auth",
            outcome="deny",
            actor=origen,
            tenant_id=info["tenant_id"],
            key_id=info["id"],
            key_prefix=info["key_prefix"],
            resource=f"model:{modelo_solicitado}",
            detail={"reason": "model_not_allowed", "allowed_models": info["allowed_models"]},
            created=ahora,
        )
        raise ErrorGobiernoClave(
            403,
            f"El modelo {modelo_solicitado!r} no está autorizado por la lista blanca allowed_models de esta Virtual API Key.",
            motivo="model_not_allowed",
            key_prefix=info["key_prefix"],
        )

    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            conn.execute("UPDATE orquestador.virtual_api_keys SET last_used_at = %s WHERE id = %s", (ahora, info["id"]))
    else:
        with db.conexion() as conn:
            conn.execute("UPDATE virtual_api_keys SET last_used_at = ? WHERE id = ?", (ahora, info["id"]))

    info["last_used_at"] = ahora
    _emitir_auditoria(
        action="virtual_key_auth",
        outcome="allow",
        actor=origen,
        tenant_id=info["tenant_id"],
        key_id=info["id"],
        key_prefix=info["key_prefix"],
        resource=f"{recurso}:{modelo_solicitado or 'auto'}",
        detail={"status": info["status"]},
        created=ahora,
    )
    return info


def extraer_clave_virtual_headers(headers) -> str:
    """Extrae Virtual API Key desde X-OR27-Virtual-Key o Authorization: Bearer or27_vk_..."""
    directa = (headers.get("x-or27-virtual-key") or "").strip()
    if directa:
        return directa
    auth = (headers.get("authorization") or "").strip()
    if auth.lower().startswith("bearer "):
        cand = auth[7:].strip()
        if cand.startswith(PREFIJO_VIRTUAL_KEY):
            return cand
    return ""


def _listar_gcp_api_keys_en_vivo(project_id: str) -> list[dict]:
    from google.auth.transport.requests import Request

    creds = credenciales_gcp(scopes=("https://www.googleapis.com/auth/cloud-platform",))
    creds.refresh(Request())
    url = f"https://apikeys.googleapis.com/v2/projects/{urllib.parse.quote(project_id)}/locations/global/keys"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {creds.token}"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        datos = json.loads(resp.read().decode("utf-8") or "{}")
    return list(datos.get("keys") or [])


def auditar_gcp_api_keys(*, keys_fetcher=None, ahora_ts: float | None = None) -> dict:
    """Audita las API Keys salientes del proyecto GCP exigiendo restricciones de API, IP/App y rotación <=90 días."""
    ahora = time.time() if ahora_ts is None else float(ahora_ts)
    try:
        project_id = cargar_config_gcp().project_id if keys_fetcher is None else PROYECTO_AUTORIZADO
        raw_keys = (keys_fetcher or _listar_gcp_api_keys_en_vivo)(project_id)
        accesible = True
        error_msg = ""
    except (ErrorSeguridadGCP, urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raw_keys = []
        accesible = False
        project_id = PROYECTO_AUTORIZADO
        error_msg = str(exc)[:240]

    hallazgos = []
    evaluadas = []
    for k in raw_keys:
        uid = str(k.get("uid") or str(k.get("name") or "").rsplit("/", 1)[-1])
        display = str(k.get("displayName") or uid)
        restr = k.get("restrictions") if isinstance(k.get("restrictions"), dict) else {}
        api_targets = restr.get("apiTargets") or []
        tiene_red_o_app = any(
            bool(restr.get(campo))
            for campo in (
                "serverKeyRestrictions",
                "browserKeyRestrictions",
                "androidKeyRestrictions",
                "iosKeyRestrictions",
            )
        )
        create_str = str(k.get("createTime") or "")
        edad_dias = 0.0
        if create_str:
            try:
                dt = datetime.fromisoformat(create_str.replace("Z", "+00:00"))
                edad_dias = max(0.0, (ahora - dt.astimezone(timezone.utc).timestamp()) / 86400.0)
            except ValueError:
                edad_dias = 0.0

        problemas = []
        if not restr:
            problemas.append("API_KEY_SIN_RESTRICCIONES")
        else:
            if not api_targets:
                problemas.append("SIN_RESTRICCION_API_TARGETS")
            if not tiene_red_o_app:
                problemas.append("SIN_RESTRICCION_IP_O_APLICACION")
        if edad_dias > _max_edad_clave_gcp_dias():
            problemas.append("ROTACION_VENCIDA_MAS_90_DIAS")

        item = {
            "uid": uid,
            "display_name": display,
            "api_targets": [str(t.get("service") or "") for t in api_targets if isinstance(t, dict)],
            "tiene_restriccion_red_o_app": tiene_red_o_app,
            "edad_dias": round(edad_dias, 1),
            "cumple_politica": len(problemas) == 0,
            "hallazgos": problemas,
        }
        evaluadas.append(item)
        if problemas:
            hallazgos.append(item)

    return {
        "project_id": project_id,
        "api_accesible": accesible,
        "total_gcp_api_keys": len(evaluadas),
        "claves_conformes": sum(1 for x in evaluadas if x["cumple_politica"]),
        "claves_con_riesgo": len(hallazgos),
        "cumple_postura_zero_unrestricted_keys": accesible and len(hallazgos) == 0,
        "claves": evaluadas,
        "nota": (
            "OR27 opera con IAM / OIDC sin requerir GCP API Keys estáticas (0 llaves abiertas es la postura óptima)."
            if accesible and len(evaluadas) == 0
            else error_msg
        ),
    }


_PATRON_SECRETO_EN_LOG = re.compile(r"or27_vk_[0-9a-f]{8}_[A-Za-z0-9_-]{8,}")


def _sanitizar_texto_auditoria(texto: str) -> str:
    return _PATRON_SECRETO_EN_LOG.sub("or27_vk_<redacted>", str(texto or ""))[:400]


def _sanitizar_detalle_auditoria(detalle: dict | None) -> dict:
    if not isinstance(detalle, dict):
        return {}
    limpio = {}
    for k, v in detalle.items():
        ks = str(k)
        if ks.casefold() in ("api_key", "raw_key", "private_key", "pepper", "secret", "token", "authorization"):
            continue
        if isinstance(v, (int, float, bool)) or v is None:
            limpio[ks] = v
        elif isinstance(v, (list, tuple)):
            limpio[ks] = [_sanitizar_texto_auditoria(str(x)) for x in v[:30]]
        else:
            limpio[ks] = _sanitizar_texto_auditoria(str(v))
    return limpio


def registrar_evento_credencial(
    *,
    action: str,
    outcome: str,
    actor: str = "",
    tenant_id: str = "",
    key_id: str = "",
    key_prefix: str = "",
    resource: str = "",
    detail: dict | None = None,
    created: float | None = None,
) -> int:
    """Inserta un evento inmutable en credential_audit_log garantizando cero secretos en claro."""
    asegurar_tablas_gobierno()
    ahora = time.time() if created is None else float(created)
    detalle_seguro = json.dumps(_sanitizar_detalle_auditoria(detail), ensure_ascii=False)
    params = (
        _sanitizar_texto_auditoria(action),
        "allow" if outcome == "allow" else "deny",
        _sanitizar_texto_auditoria(actor),
        _sanitizar_texto_auditoria(tenant_id),
        _sanitizar_texto_auditoria(key_id),
        _sanitizar_texto_auditoria(key_prefix)[:24],
        _sanitizar_texto_auditoria(resource),
        detalle_seguro,
        ahora,
    )
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            fila = conn.execute(
                """INSERT INTO orquestador.credential_audit_log (
                    action, outcome, actor, tenant_id, key_id, key_prefix, resource, detail, created
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s) RETURNING id""",
                params,
            ).fetchone()
            return int(fila["id"])
    with db.conexion() as conn:
        cur = conn.execute(
            """INSERT INTO credential_audit_log (
                action, outcome, actor, tenant_id, key_id, key_prefix, resource, detail, created
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            params,
        )
        return int(cur.lastrowid)


registrar_hook_auditoria(registrar_evento_credencial)


def listar_bitacora_credenciales(*, tenant_id: str = "", outcome: str = "", limite: int = 100) -> list[dict]:
    asegurar_tablas_gobierno()
    tope = max(1, min(500, int(limite)))
    conds = []
    vals: list = []
    ph = "%s" if es_postgres() else "?"
    if tenant_id.strip():
        conds.append(f"tenant_id = {ph}")
        vals.append(tenant_id.strip())
    if outcome in ("allow", "deny"):
        conds.append(f"outcome = {ph}")
        vals.append(outcome)
    where_sql = ("WHERE " + " AND ".join(conds)) if conds else ""
    tabla = "orquestador.credential_audit_log" if es_postgres() else "credential_audit_log"
    sql = f"SELECT * FROM {tabla} {where_sql} ORDER BY id DESC LIMIT {tope}"

    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            filas = [dict(r) for r in conn.execute(sql, tuple(vals)).fetchall()]
    else:
        with db.conexion() as conn:
            filas = [dict(r) for r in conn.execute(sql, tuple(vals)).fetchall()]

    for f in filas:
        if isinstance(f.get("detail"), str):
            try:
                f["detail"] = json.loads(f["detail"])
            except ValueError:
                f["detail"] = {}
    return filas


def parsear_entrada_cloud_audit_log(entry: dict) -> dict:
    """Normaliza una entrada ProtoPayload de Google Cloud Audit Logs (Admin Activity / Data Access)."""
    proto = entry.get("protoPayload") if isinstance(entry.get("protoPayload"), dict) else {}
    auth_info = proto.get("authenticationInfo") if isinstance(proto.get("authenticationInfo"), dict) else {}
    status_obj = proto.get("status") if isinstance(proto.get("status"), dict) else {}
    req_meta = proto.get("requestMetadata") if isinstance(proto.get("requestMetadata"), dict) else {}
    codigo = int(status_obj.get("code") or 0)
    return {
        "timestamp": str(entry.get("timestamp") or ""),
        "log_name": str(entry.get("logName") or "").rsplit("/", 1)[-1],
        "service_name": str(proto.get("serviceName") or ""),
        "method_name": str(proto.get("methodName") or ""),
        "principal_email": str(auth_info.get("principalEmail") or ""),
        "caller_ip": str(req_meta.get("callerIp") or ""),
        "resource_name": _sanitizar_texto_auditoria(str(proto.get("resourceName") or "")),
        "outcome": "allow" if codigo == 0 else "deny",
        "status_code": codigo,
        "severity": str(entry.get("severity") or "INFO"),
    }


def _consultar_cloud_logging_audit_en_vivo(project_id: str, limite: int = 30) -> list[dict]:
    from google.auth.transport.requests import Request

    creds = credenciales_gcp(scopes=("https://www.googleapis.com/auth/logging.read", "https://www.googleapis.com/auth/cloud-platform"))
    creds.refresh(Request())
    filtro = (
        'logName:("cloudaudit.googleapis.com%2Factivity" OR "cloudaudit.googleapis.com%2Fdata_access") '
        'AND protoPayload.serviceName=("secretmanager.googleapis.com" OR "iam.googleapis.com" '
        'OR "iamcredentials.googleapis.com" OR "apikeys.googleapis.com")'
    )
    cuerpo = json.dumps(
        {
            "resourceNames": [f"projects/{project_id}"],
            "filter": filtro,
            "orderBy": "timestamp desc",
            "pageSize": max(1, min(100, int(limite))),
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://logging.googleapis.com/v2/entries:list",
        data=cuerpo,
        method="POST",
        headers={"Authorization": f"Bearer {creds.token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        datos = json.loads(resp.read().decode("utf-8") or "{}")
    return list(datos.get("entries") or [])


def auditoria_forense_credenciales(
    *,
    tenant_id: str = "",
    outcome: str = "",
    limite: int = 50,
    incluir_cloud_audit_logs: bool = True,
    cloud_logging_fetcher=None,
) -> dict:
    """Correlaciona la bitácora interna de Virtual Keys con Google Cloud Audit Logs (Secret Manager / IAM)."""
    locales = listar_bitacora_credenciales(tenant_id=tenant_id, outcome=outcome, limite=limite)
    denegados = sum(1 for x in locales if x["outcome"] == "deny")

    cloud_entries = []
    cloud_ok = False
    cloud_nota = ""
    if incluir_cloud_audit_logs:
        try:
            proj = cargar_config_gcp().project_id if cloud_logging_fetcher is None else PROYECTO_AUTORIZADO
            raw_entries = (cloud_logging_fetcher or _consultar_cloud_logging_audit_en_vivo)(proj, min(50, int(limite)))
            cloud_entries = [parsear_entrada_cloud_audit_log(e) for e in raw_entries]
            cloud_ok = True
        except (ErrorSeguridadGCP, urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            cloud_nota = f"Cloud Audit Logs no consultado en modo offline ({str(exc)[:180]})."

    return {
        "project_id": PROYECTO_AUTORIZADO,
        "virtual_keys_audit": {
            "total_eventos": len(locales),
            "denegaciones_detectadas": denegados,
            "eventos": locales,
        },
        "gcp_cloud_audit_logs": {
            "disponible": cloud_ok,
            "total_eventos": len(cloud_entries),
            "servicios_monitoreados": [
                "secretmanager.googleapis.com",
                "iam.googleapis.com",
                "iamcredentials.googleapis.com",
                "apikeys.googleapis.com",
            ],
            "eventos": cloud_entries,
            "nota": cloud_nota,
        },
    }
