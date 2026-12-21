"""Utilidad de migración de SQLite local a Azure Database for PostgreSQL + pgvector."""
import argparse
import json
import os
import sqlite3
import tempfile
from pathlib import Path

from . import estado, seguridad_azure

TABLAS_ORQUESTADOR = (
    "tasks", "events", "messages", "turns", "snapshots",
    "snapshot_revisions", "decisions", "captures",
)
SCHEMA_SQL = Path(__file__).resolve().parent / "almacen" / "schema_postgres.sql"


def ruta_secreto_pg() -> Path:
    if os.name != "nt" or not os.getenv("LOCALAPPDATA"):
        raise seguridad_azure.ErrorSeguridadAzure("El almacén DPAPI requiere Windows y LOCALAPPDATA.")
    return Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "azure-postgres.dpapi"


def guardar_secreto_pg(dsn: str, ruta: Path | None = None) -> None:
    if not dsn or not isinstance(dsn, str) or "sslmode=" not in dsn.lower():
        raise ValueError("El DSN de PostgreSQL debe incluir sslmode=require.")
    destino = Path(ruta) if ruta else ruta_secreto_pg()
    destino.parent.mkdir(parents=True, exist_ok=True)
    seguridad_azure.restringir_acl(destino.parent)
    cifrado = seguridad_azure.proteger(json.dumps({"dsn": dsn}, separators=(",", ":")).encode("utf-8"))
    temporal = None
    try:
        with tempfile.NamedTemporaryFile(dir=destino.parent, prefix="pg-", delete=False) as archivo:
            temporal = Path(archivo.name)
            archivo.write(cifrado)
            archivo.flush()
            os.fsync(archivo.fileno())
        seguridad_azure.restringir_acl(temporal)
        os.replace(temporal, destino)
    finally:
        if temporal and temporal.exists():
            temporal.unlink()


def cargar_dsn_pg(ruta: Path | None = None) -> str:
    env_dsn = os.getenv("OR27_DB_DSN", "")
    if env_dsn:
        return env_dsn
    origen = Path(ruta) if ruta else ruta_secreto_pg()
    datos = json.loads(seguridad_azure.desproteger(origen.read_bytes()).decode("utf-8"))
    return datos["dsn"]


def inventario_local(db_path: Path | None = None) -> dict:
    ruta = db_path or estado.DB
    if not ruta.is_file():
        return {"ruta": str(ruta), "existe": False, "conteos": {}}
    conn = sqlite3.connect(ruta, timeout=15)
    try:
        conteos = {}
        existentes = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for tabla in TABLAS_ORQUESTADOR:
            if tabla in existentes:
                conteos[tabla] = conn.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0]
        return {"ruta": str(ruta), "existe": True, "conteos": conteos}
    finally:
        conn.close()


def aplicar_esquema(dsn: str) -> None:
    import psycopg

    sql = SCHEMA_SQL.read_text(encoding="utf-8")
    with psycopg.connect(dsn, autocommit=True) as pg:
        pg.execute(sql)


def migrar_orquestador(dsn: str, db_path: Path | None = None) -> dict:
    import psycopg

    ruta = db_path or estado.DB
    src = sqlite3.connect(ruta, timeout=30)
    src.row_factory = sqlite3.Row
    resumen = {}
    try:
        with psycopg.connect(dsn) as pg:
            for tabla in TABLAS_ORQUESTADOR:
                filas = src.execute(f"SELECT * FROM {tabla}").fetchall()
                if not filas:
                    resumen[tabla] = {"sqlite": 0, "postgres": 0}
                    continue
                columnas = list(filas[0].keys())
                cols_sql = ", ".join(columnas)
                placeholders = ", ".join(["%s"] * len(columnas))
                sql = f"INSERT INTO orquestador.{tabla} ({cols_sql}) VALUES ({placeholders}) ON CONFLICT DO NOTHING"
                valores = [tuple(fila[c] for c in columnas) for fila in filas]
                with pg.cursor() as cur:
                    cur.executemany(sql, valores)
                    total_pg = cur.execute(f"SELECT COUNT(*) FROM orquestador.{tabla}").fetchone()[0]
                resumen[tabla] = {"sqlite": len(filas), "postgres": total_pg}
            pg.commit()
    finally:
        src.close()
    return resumen


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Migración de OR27 SQLite -> Azure PostgreSQL + pgvector.")
    parser.add_argument("--verificar-local", action="store_true", help="Muestra conteos locales y valida el esquema.")
    parser.add_argument("--aplicar-esquema", action="store_true", help="Aplica schema_postgres.sql en PostgreSQL.")
    parser.add_argument("--migrar", action="store_true", help="Copia orquestador.sqlite a PostgreSQL y compara conteos.")
    args = parser.parse_args(argv)
    if args.verificar_local or not (args.aplicar_esquema or args.migrar):
        info = {
            "esquema_sql": str(SCHEMA_SQL),
            "esquema_bytes": SCHEMA_SQL.stat().st_size,
            "orquestador": inventario_local(),
        }
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return 0
    dsn = cargar_dsn_pg()
    salida = {}
    if args.aplicar_esquema:
        aplicar_esquema(dsn)
        salida["esquema"] = "aplicado"
    if args.migrar:
        salida["migracion"] = migrar_orquestador(dsn)
    print(json.dumps(salida, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
