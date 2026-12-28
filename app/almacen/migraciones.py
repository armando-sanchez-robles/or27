"""Migraciones versionadas e idempotentes de columnas SQL (`schema_migrations`) para SQLite y PostgreSQL (U-7.3 · ADR-047).

Resuelve el problema de deriva de esquema cuando las tablas ya existen pero nuevas iteraciones añaden columnas
(`tasks.veredicto`, `tasks.flujo`, `tasks.generation`, `captures.manifest`, `event_log.prev_hash`,
`event_log.entry_hash`, `virtual_api_keys.rol`, `empresas_corridas.checkpoint_actual`, etc.).
"""
from __future__ import annotations

import time
from typing import Any, Callable


def _columnas_sqlite(conn, tabla: str) -> set[str]:
    filas = conn.execute(f"PRAGMA table_info({tabla})").fetchall()
    return {str(r["name"] if isinstance(r, dict) or hasattr(r, "keys") else r[1]) for r in filas}


def _tabla_existe_sqlite(conn, tabla: str) -> bool:
    fila = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (tabla,),
    ).fetchone()
    return fila is not None


def _mig_sqlite_0001_tasks_columnas(conn) -> None:
    if not _tabla_existe_sqlite(conn, "tasks"):
        return
    cols = _columnas_sqlite(conn, "tasks")
    if "veredicto" not in cols:
        conn.execute("ALTER TABLE tasks ADD COLUMN veredicto TEXT DEFAULT ''")
    if "flujo" not in cols:
        conn.execute("ALTER TABLE tasks ADD COLUMN flujo TEXT DEFAULT ''")
    if "generation" not in cols:
        conn.execute("ALTER TABLE tasks ADD COLUMN generation INTEGER NOT NULL DEFAULT 0")


def _mig_sqlite_0002_events_columnas(conn) -> None:
    if not _tabla_existe_sqlite(conn, "events"):
        return
    cols = _columnas_sqlite(conn, "events")
    for col in ("categoria", "motivo", "modelo_real", "version", "calidad", "codigo"):
        if col not in cols:
            conn.execute(f"ALTER TABLE events ADD COLUMN {col} TEXT DEFAULT ''")


def _mig_sqlite_0003_captures_manifest(conn) -> None:
    if not _tabla_existe_sqlite(conn, "captures"):
        return
    cols = _columnas_sqlite(conn, "captures")
    if "manifest" not in cols:
        conn.execute("ALTER TABLE captures ADD COLUMN manifest TEXT NOT NULL DEFAULT '{}'")


def _mig_sqlite_0004_event_log_merkle(conn) -> None:
    if not _tabla_existe_sqlite(conn, "event_log"):
        return
    cols = _columnas_sqlite(conn, "event_log")
    if "prev_hash" not in cols:
        conn.execute("ALTER TABLE event_log ADD COLUMN prev_hash TEXT NOT NULL DEFAULT ''")
    if "entry_hash" not in cols:
        conn.execute("ALTER TABLE event_log ADD COLUMN entry_hash TEXT NOT NULL DEFAULT ''")


def _mig_sqlite_0005_virtual_keys_rol(conn) -> None:
    if not _tabla_existe_sqlite(conn, "virtual_api_keys"):
        return
    cols = _columnas_sqlite(conn, "virtual_api_keys")
    if "rol" not in cols:
        conn.execute("ALTER TABLE virtual_api_keys ADD COLUMN rol TEXT NOT NULL DEFAULT 'tenant'")


def _mig_sqlite_0006_empresas_corridas_modo_degradado(conn) -> None:
    if not _tabla_existe_sqlite(conn, "empresas_corridas"):
        return
    cols = _columnas_sqlite(conn, "empresas_corridas")
    if "modo_degradado" not in cols:
        conn.execute("ALTER TABLE empresas_corridas ADD COLUMN modo_degradado INTEGER NOT NULL DEFAULT 0")


def _mig_sqlite_0007_corridas_empresa_real(conn) -> None:
    if not _tabla_existe_sqlite(conn, "corridas_empresa"):
        return
    cols = _columnas_sqlite(conn, "corridas_empresa")
    if "modo_degradado" not in cols:
        conn.execute("ALTER TABLE corridas_empresa ADD COLUMN modo_degradado INTEGER NOT NULL DEFAULT 0")


def _mig_sqlite_0008_event_log_orden_tarea(conn) -> None:
    if not _tabla_existe_sqlite(conn, "event_log"):
        return
    cols = _columnas_sqlite(conn, "event_log")
    if "orden_tarea" not in cols:
        conn.execute("ALTER TABLE event_log ADD COLUMN orden_tarea INTEGER NOT NULL DEFAULT 0")


MIGRACIONES_SQLITE: tuple[tuple[str, str, Callable[[Any], None]], ...] = (
    ("0001_tasks_veredicto_flujo_generation", "Columnas veredicto, flujo y generation en tasks", _mig_sqlite_0001_tasks_columnas),
    ("0002_events_columnas_extendidas", "Columnas extendidas de auditoría en events", _mig_sqlite_0002_events_columnas),
    ("0003_captures_manifest", "Columna manifest JSON en captures", _mig_sqlite_0003_captures_manifest),
    ("0004_event_log_merkle_hmac", "Columnas prev_hash y entry_hash HMAC-SHA256 en event_log", _mig_sqlite_0004_event_log_merkle),
    ("0005_virtual_keys_rol_tenant_admin", "Columna rol (tenant/admin) en virtual_api_keys", _mig_sqlite_0005_virtual_keys_rol),
    ("0006_empresas_corridas_modo_degradado", "Migración histórica deprecada (alias legado)", _mig_sqlite_0006_empresas_corridas_modo_degradado),
    ("0007_corridas_empresa_modo_degradado", "Columna modo_degradado en tabla real corridas_empresa", _mig_sqlite_0007_corridas_empresa_real),
    ("0008_event_log_orden_tarea", "Columna orden_tarea monotónica en event_log", _mig_sqlite_0008_event_log_orden_tarea),
)


def asegurar_tabla_migraciones_sqlite(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            descripcion TEXT NOT NULL,
            applied_at REAL NOT NULL
        )"""
    )


def aplicar_migraciones_sqlite(conn) -> dict[str, Any]:
    """Ejecuta únicamente las migraciones no registradas en `schema_migrations`, de forma transaccional y segura ante concurrencia (B9)."""
    asegurar_tabla_migraciones_sqlite(conn)
    aplicadas_previas = {
        str(r["version"] if isinstance(r, dict) or hasattr(r, "keys") else r[0])
        for r in conn.execute("SELECT version FROM schema_migrations").fetchall()
    }
    nuevas: list[str] = []
    now = time.time()
    for version, descripcion, fn_mig in MIGRACIONES_SQLITE:
        if version in aplicadas_previas:
            continue
        sp = "sp_mig_" + "".join(c if c.isalnum() else "_" for c in version)
        conn.execute(f"SAVEPOINT {sp}")
        try:
            ya = conn.execute("SELECT 1 FROM schema_migrations WHERE version = ?", (version,)).fetchone()
            if ya is None:
                fn_mig(conn)
                cur = conn.execute(
                    "INSERT OR IGNORE INTO schema_migrations (version, descripcion, applied_at) VALUES (?, ?, ?)",
                    (version, descripcion, now),
                )
                if cur.rowcount == 1:
                    nuevas.append(version)
            conn.execute(f"RELEASE SAVEPOINT {sp}")
        except Exception:
            conn.execute(f"ROLLBACK TO SAVEPOINT {sp}")
            conn.execute(f"RELEASE SAVEPOINT {sp}")
            raise
    return {
        "total_definidas": len(MIGRACIONES_SQLITE),
        "aplicadas_nuevas": nuevas,
        "version_actual": MIGRACIONES_SQLITE[-1][0] if MIGRACIONES_SQLITE else "",
    }


def listar_migraciones_sqlite(conn) -> list[dict[str, Any]]:
    asegurar_tabla_migraciones_sqlite(conn)
    filas = conn.execute("SELECT version, descripcion, applied_at FROM schema_migrations ORDER BY version").fetchall()
    return [
        {
            "version": str(r["version"] if isinstance(r, dict) or hasattr(r, "keys") else r[0]),
            "descripcion": str(r["descripcion"] if isinstance(r, dict) or hasattr(r, "keys") else r[1]),
            "applied_at": float(r["applied_at"] if isinstance(r, dict) or hasattr(r, "keys") else r[2]),
        }
        for r in filas
    ]


# ---------------------------------------------------------------------------
# PostgreSQL (`orquestador.schema_migrations` + columnas críticas requeridas)
# ---------------------------------------------------------------------------

COLUMNAS_REQUERIDAS_PG: tuple[tuple[str, str, str, str], ...] = (
    ("0001_tasks_veredicto", "orquestador.tasks", "veredicto", "ALTER TABLE orquestador.tasks ADD COLUMN IF NOT EXISTS veredicto TEXT NOT NULL DEFAULT ''"),
    ("0001_tasks_flujo", "orquestador.tasks", "flujo", "ALTER TABLE orquestador.tasks ADD COLUMN IF NOT EXISTS flujo TEXT NOT NULL DEFAULT '{}'"),
    ("0001_tasks_generation", "orquestador.tasks", "generation", "ALTER TABLE orquestador.tasks ADD COLUMN IF NOT EXISTS generation INTEGER NOT NULL DEFAULT 0"),
    ("0003_captures_manifest", "orquestador.captures", "manifest", "ALTER TABLE orquestador.captures ADD COLUMN IF NOT EXISTS manifest JSONB NOT NULL DEFAULT '{}'::jsonb"),
    ("0004_event_log_prev_hash", "orquestador.event_log", "prev_hash", "ALTER TABLE orquestador.event_log ADD COLUMN IF NOT EXISTS prev_hash TEXT NOT NULL DEFAULT ''"),
    ("0004_event_log_entry_hash", "orquestador.event_log", "entry_hash", "ALTER TABLE orquestador.event_log ADD COLUMN IF NOT EXISTS entry_hash TEXT NOT NULL DEFAULT ''"),
    ("0005_virtual_keys_rol", "orquestador.virtual_api_keys", "rol", "ALTER TABLE orquestador.virtual_api_keys ADD COLUMN IF NOT EXISTS rol TEXT NOT NULL DEFAULT 'tenant'"),
    ("0008_event_log_orden_tarea", "orquestador.event_log", "orden_tarea", "ALTER TABLE orquestador.event_log ADD COLUMN IF NOT EXISTS orden_tarea INTEGER NOT NULL DEFAULT 0"),
)

MIGRACIONES_POSTGRES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "0001_tasks_veredicto_flujo_generation",
        "Columnas veredicto, flujo y generation en orquestador.tasks",
        (
            "ALTER TABLE IF EXISTS orquestador.tasks ADD COLUMN IF NOT EXISTS veredicto TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE IF EXISTS orquestador.tasks ADD COLUMN IF NOT EXISTS flujo TEXT NOT NULL DEFAULT '{}'",
            "ALTER TABLE IF EXISTS orquestador.tasks ADD COLUMN IF NOT EXISTS generation INTEGER NOT NULL DEFAULT 0",
        ),
    ),
    (
        "0002_events_columnas_extendidas",
        "Columnas extendidas en orquestador.events",
        (
            "ALTER TABLE IF EXISTS orquestador.events ADD COLUMN IF NOT EXISTS categoria TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE IF EXISTS orquestador.events ADD COLUMN IF NOT EXISTS motivo TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE IF EXISTS orquestador.events ADD COLUMN IF NOT EXISTS modelo_real TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE IF EXISTS orquestador.events ADD COLUMN IF NOT EXISTS version TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE IF EXISTS orquestador.events ADD COLUMN IF NOT EXISTS calidad TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE IF EXISTS orquestador.events ADD COLUMN IF NOT EXISTS codigo TEXT NOT NULL DEFAULT ''",
        ),
    ),
    (
        "0003_captures_manifest",
        "Columna manifest en orquestador.captures",
        ("ALTER TABLE IF EXISTS orquestador.captures ADD COLUMN IF NOT EXISTS manifest JSONB NOT NULL DEFAULT '{}'::jsonb",),
    ),
    (
        "0004_event_log_merkle_hmac",
        "Columnas prev_hash y entry_hash en orquestador.event_log",
        (
            "ALTER TABLE IF EXISTS orquestador.event_log ADD COLUMN IF NOT EXISTS prev_hash TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE IF EXISTS orquestador.event_log ADD COLUMN IF NOT EXISTS entry_hash TEXT NOT NULL DEFAULT ''",
        ),
    ),
    (
        "0005_virtual_keys_rol_tenant_admin",
        "Columna rol en orquestador.virtual_api_keys",
        ("ALTER TABLE IF EXISTS orquestador.virtual_api_keys ADD COLUMN IF NOT EXISTS rol TEXT NOT NULL DEFAULT 'tenant'",),
    ),
    (
        "0006_empresas_corridas_modo_degradado",
        "Migración histórica deprecada (alias legado)",
        ("ALTER TABLE IF EXISTS orquestador.empresas_corridas ADD COLUMN IF NOT EXISTS modo_degradado BOOLEAN NOT NULL DEFAULT FALSE",),
    ),
    (
        "0007_corridas_empresa_modo_degradado",
        "Columna modo_degradado en tabla real orquestador.corridas_empresa",
        ("ALTER TABLE IF EXISTS orquestador.corridas_empresa ADD COLUMN IF NOT EXISTS modo_degradado BOOLEAN NOT NULL DEFAULT FALSE",),
    ),
    (
        "0008_event_log_orden_tarea",
        "Columna orden_tarea monotónica en orquestador.event_log",
        ("ALTER TABLE IF EXISTS orquestador.event_log ADD COLUMN IF NOT EXISTS orden_tarea INTEGER NOT NULL DEFAULT 0",),
    ),
)


def columnas_faltantes_pg(*, conn) -> list[str]:
    """Detecta columnas nuevas ausentes en tablas existentes de PostgreSQL (`information_schema.columns`)."""
    faltantes: list[str] = []
    for _ver, tabla_fq, col, _ddl in COLUMNAS_REQUERIDAS_PG:
        esquema, tabla = tabla_fq.split(".", 1)
        fila_t = conn.execute("SELECT to_regclass(%s) AS reg", (tabla_fq,)).fetchone()
        reg = fila_t["reg"] if isinstance(fila_t, dict) else (fila_t[0] if fila_t else None)
        if reg is None:
            continue
        fila_c = conn.execute(
            """SELECT 1 FROM information_schema.columns
               WHERE table_schema = %s AND table_name = %s AND column_name = %s""",
            (esquema, tabla, col),
        ).fetchone()
        if fila_c is None:
            faltantes.append(f"{tabla_fq}.{col}")
    return faltantes


def aplicar_migraciones_postgres(conn=None) -> dict[str, Any]:
    """Aplica únicamente las migraciones pendientes en PostgreSQL bajo `pg_advisory_xact_lock` y las registra en `schema_migrations` (B9)."""
    if conn is None:
        from . import postgres

        with postgres.conexion_pg() as c_auto:
            return aplicar_migraciones_postgres(c_auto)
    conn.execute("SELECT pg_advisory_xact_lock(270015)")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS orquestador.schema_migrations (
            version TEXT PRIMARY KEY,
            descripcion TEXT NOT NULL,
            applied_at DOUBLE PRECISION NOT NULL
        )"""
    )
    existentes = {
        str(r["version"] if isinstance(r, dict) else r[0])
        for r in conn.execute("SELECT version FROM orquestador.schema_migrations").fetchall()
    }
    aplicadas: list[str] = []
    now = time.time()
    for version, descripcion, sentencias in MIGRACIONES_POSTGRES:
        if version in existentes:
            continue
        for sql in sentencias:
            conn.execute(sql)
        cur = conn.execute(
            """INSERT INTO orquestador.schema_migrations (version, descripcion, applied_at)
               VALUES (%s, %s, %s)
               ON CONFLICT (version) DO NOTHING""",
            (version, descripcion, now),
        )
        if getattr(cur, "rowcount", 1) == 1:
            aplicadas.append(version)
    registradas = sorted(existentes | set(aplicadas))
    return {
        "total_definidas": len(MIGRACIONES_POSTGRES),
        "aplicadas_nuevas": aplicadas,
        "aplicadas_ahora": aplicadas,
        "versiones_registradas": registradas,
        "version_actual": MIGRACIONES_POSTGRES[-1][0] if MIGRACIONES_POSTGRES else "",
    }
