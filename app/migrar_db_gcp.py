"""Migración de SQLite local a Cloud SQL PostgreSQL + pgvector y verificación real contra GCP (or27-lab-2026)."""
import argparse
import json
from pathlib import Path
import sqlite3
import tempfile
import uuid

from . import embeddings_gcp, estado, gcp_storage
from .almacen import postgres

TABLAS_MIGRACION = (
    "tasks",
    "events",
    "messages",
    "turns",
    "snapshots",
    "snapshot_revisions",
    "decisions",
    "captures",
)
SECUENCIAS_SERIAL = ("events", "messages")


def migrar_sqlite_a_cloud_sql(db_path: Path | None = None) -> dict:
    ruta = db_path or estado.DB
    if not ruta.is_file():
        return {"origen": str(ruta), "existe": False, "tablas": {}}
    src = sqlite3.connect(ruta, timeout=30)
    src.row_factory = sqlite3.Row
    resumen: dict[str, dict] = {}
    try:
        existentes = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        with postgres.conexion_pg() as pg:
            for tabla in TABLAS_MIGRACION:
                if tabla not in existentes:
                    resumen[tabla] = {"sqlite": 0, "postgres": 0}
                    continue
                filas = src.execute(f"SELECT * FROM {tabla}").fetchall()
                if not filas:
                    total_pg = pg.execute(f"SELECT COUNT(*) AS n FROM orquestador.{tabla}").fetchone()["n"]
                    resumen[tabla] = {"sqlite": 0, "postgres": int(total_pg)}
                    continue
                columnas = list(filas[0].keys())
                cols_sql = ", ".join(columnas)
                placeholders = []
                for col in columnas:
                    placeholders.append("%s::jsonb" if (tabla == "captures" and col == "manifest") else "%s")
                ph_sql = ", ".join(placeholders)
                sql = f"INSERT INTO orquestador.{tabla} ({cols_sql}) VALUES ({ph_sql}) ON CONFLICT DO NOTHING"
                valores = []
                for fila in filas:
                    tupla = []
                    for col in columnas:
                        val = fila[col]
                        if tabla == "captures" and col == "manifest" and not val:
                            val = "{}"
                        tupla.append(val)
                    valores.append(tuple(tupla))
                with pg.cursor() as cur:
                    cur.executemany(sql, valores)
                total_pg = pg.execute(f"SELECT COUNT(*) AS n FROM orquestador.{tabla}").fetchone()["n"]
                resumen[tabla] = {"sqlite": len(filas), "postgres": int(total_pg)}

            for tabla_seq in SECUENCIAS_SERIAL:
                pg.execute(
                    f"""SELECT setval(
                            pg_get_serial_sequence('orquestador.{tabla_seq}', 'id'),
                            COALESCE((SELECT MAX(id) FROM orquestador.{tabla_seq}), 1),
                            EXISTS (SELECT 1 FROM orquestador.{tabla_seq})
                        )"""
                )
    finally:
        src.close()
    return {"origen": str(ruta), "existe": True, "tablas": resumen}


# --------------------------------------------------------------------------------------
# Fusión segura SQLite -> Cloud SQL (I16 · decisión del usuario 28-dic-2026: Cloud SQL es la base vigente)
# --------------------------------------------------------------------------------------
TABLAS_CLAVE_NATURAL = ("turns", "snapshots", "snapshot_revisions", "decisions", "captures")
TABLAS_SERIAL_POR_TAREA = {"events": "id", "messages": "id", "cost_ledger": "id", "event_log": "seq"}


def _tipos_pg(pg, esquema: str, tabla: str) -> dict[str, str]:
    filas = pg.execute(
        "SELECT column_name AS c, data_type AS t, is_generated AS g FROM information_schema.columns "
        "WHERE table_schema = %s AND table_name = %s",
        (esquema, tabla),
    ).fetchall()
    return {f["c"]: f["t"] for f in filas if f["g"] != "ALWAYS"}


def _insertar(pg, destino: str, columnas: list[str], tipos: dict[str, str], filas: list, conflicto: str = "") -> int:
    if not filas:
        return 0
    ph = ", ".join("%s::jsonb" if tipos[c] == "jsonb" else "%s" for c in columnas)
    sql = f"INSERT INTO {destino} ({', '.join(columnas)}) VALUES ({ph}) {conflicto}"
    valores = []
    for f in filas:
        t = []
        for c in columnas:
            v = f[c]
            if tipos[c] == "boolean" and v is not None:
                v = bool(v)
            elif tipos[c] == "jsonb" and not v:
                v = "{}"
            t.append(v)
        valores.append(tuple(t))
    # executemany de psycopg 3 agrupa los envíos; rowcount devuelve el total de filas realmente insertadas
    with pg.cursor() as cur:
        cur.executemany(sql, valores)
        return max(0, cur.rowcount)


def fusionar_sqlite_en_cloud_sql(db_path: Path | None = None, mem_path: Path | None = None, *, aplicar: bool = False) -> dict:
    """Añade a Cloud SQL lo que solo existe en SQLite, sin pisar ni duplicar lo ya presente.

    - Tablas con clave natural: `ON CONFLICT DO NOTHING`.
    - Tablas con identificador serial (`events`, `messages`, `cost_ledger`, `event_log`): solo se copian las filas de
      tareas que no tienen ninguna fila en esa tabla de destino, y el identificador lo asigna PostgreSQL. Así un `id`
      local nunca choca con un `id` distinto del destino.
    - `event_log` se copia tal cual (hashes incluidos, sin re-firmar): son cadenas heredadas que el verificador debe
      reportar como legado, no como íntegras.
    - `jobs` no se copia: es cola transitoria.
    - Memoria: se copia el texto de los fragmentos sin vector (los vectores locales son de 384 dimensiones y el destino
      usa 768); la búsqueda por texto funciona y los vectores quedan pendientes de regenerar.
    Con `aplicar=False` ejecuta todo dentro de una transacción y la revierte (ensayo).
    """
    ruta = db_path or estado.DB
    resumen: dict = {"origen": str(ruta), "aplicado": bool(aplicar), "tablas": {}, "memoria": {}}
    src = sqlite3.connect(f"file:{ruta.as_posix()}?mode=ro", uri=True, timeout=30)
    src.row_factory = sqlite3.Row

    class _Ensayo(Exception):
        pass

    try:
        try:
            with postgres.conexion_pg() as pg:
                with pg.transaction():
                    existentes = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                    # 1) tareas
                    tipos = _tipos_pg(pg, "orquestador", "tasks")
                    filas = src.execute("SELECT * FROM tasks").fetchall()
                    cols = [c for c in filas[0].keys() if c in tipos] if filas else []
                    n = _insertar(pg, "orquestador.tasks", cols, tipos, filas, "ON CONFLICT DO NOTHING")
                    resumen["tablas"]["tasks"] = {"sqlite": len(filas), "insertadas": n}
                    # 2) clave natural
                    for tabla in TABLAS_CLAVE_NATURAL:
                        if tabla not in existentes:
                            continue
                        tipos = _tipos_pg(pg, "orquestador", tabla)
                        filas = src.execute(f"SELECT * FROM {tabla}").fetchall()
                        cols = [c for c in filas[0].keys() if c in tipos] if filas else []
                        n = _insertar(pg, f"orquestador.{tabla}", cols, tipos, filas, "ON CONFLICT DO NOTHING")
                        resumen["tablas"][tabla] = {"sqlite": len(filas), "insertadas": n}
                    # 3) serial por tarea
                    for tabla, col_id in TABLAS_SERIAL_POR_TAREA.items():
                        if tabla not in existentes:
                            continue
                        tipos = _tipos_pg(pg, "orquestador", tabla)
                        en_destino = {r["task_id"] for r in pg.execute(f"SELECT DISTINCT task_id FROM orquestador.{tabla}").fetchall()}
                        filas = [f for f in src.execute(f"SELECT * FROM {tabla} ORDER BY {col_id}").fetchall() if f["task_id"] not in en_destino]
                        omitidas = 0
                        if tabla == "event_log":
                            # event_log tiene clave foránea a tasks: los eventos de pseudo-tareas de prueba no se copian
                            tareas_pg = {r["id"] for r in pg.execute("SELECT id FROM orquestador.tasks").fetchall()}
                            antes = len(filas)
                            filas = [f for f in filas if f["task_id"] in tareas_pg]
                            omitidas = antes - len(filas)
                        cols = [c for c in filas[0].keys() if c in tipos and c != col_id] if filas else []
                        n = _insertar(pg, f"orquestador.{tabla}", cols, tipos, filas)
                        resumen["tablas"][tabla] = {
                            "omitidas_sin_tarea": omitidas,
                            "sqlite_solo_origen": len(filas),
                            "insertadas": n,
                            "tareas": len({f["task_id"] for f in filas}),
                        }
                    # 4) memoria (texto sin vector)
                    if mem_path and Path(mem_path).is_file():
                        mem = sqlite3.connect(f"file:{Path(mem_path).as_posix()}?mode=ro", uri=True, timeout=30)
                        mem.row_factory = sqlite3.Row
                        try:
                            tipos = _tipos_pg(pg, "memoria", "chunks")
                            filas = mem.execute("SELECT * FROM chunks").fetchall()
                            cols = [c for c in filas[0].keys() if c in tipos and c != "id"] if filas else []
                            filas_d = [{**dict(f), "modelo": ""} for f in filas]
                            n = _insertar(pg, "memoria.chunks", cols, tipos, filas_d, "ON CONFLICT DO NOTHING")
                            resumen["memoria"]["chunks"] = {"sqlite": len(filas), "insertadas": n, "vectores": "pendientes (768d)"}
                        finally:
                            mem.close()
                    resumen["conteos_destino"] = {
                        t: int(pg.execute(f"SELECT COUNT(*) AS n FROM {t}").fetchone()["n"])
                        for t in (
                            "orquestador.tasks", "orquestador.events", "orquestador.messages", "orquestador.turns",
                            "orquestador.snapshots", "orquestador.snapshot_revisions", "orquestador.cost_ledger",
                            "orquestador.event_log", "memoria.chunks",
                        )
                    }
                    if not aplicar:
                        raise _Ensayo()
                for tabla_seq in SECUENCIAS_SERIAL:
                    pg.execute(
                        f"""SELECT setval(pg_get_serial_sequence('orquestador.{tabla_seq}', 'id'),
                                COALESCE((SELECT MAX(id) FROM orquestador.{tabla_seq}), 1),
                                EXISTS (SELECT 1 FROM orquestador.{tabla_seq}))"""
                    )
        except _Ensayo:
            pass
    finally:
        src.close()
    return resumen


def verificar_integracion_real_gcp() -> dict:
    """Prueba real extremo a extremo: Cloud SQL IAM + append-only + pgvector 768 + gemini-embedding-001 + GCS SHA-256."""
    import psycopg.errors

    reporte: dict = {}

    # 1. Conexión IAM a Cloud SQL y garantía append-only en event_log
    with postgres.conexion_pg() as conn:
        info = conn.execute("SELECT current_user AS usr, current_database() AS db, extversion FROM pg_extension WHERE extname='vector'").fetchone()
        reporte["cloud_sql"] = dict(info)

    append_only_ok = False
    try:
        with postgres.conexion_pg() as conn:
            conn.execute("DELETE FROM orquestador.event_log WHERE seq = -1")
    except psycopg.errors.InsufficientPrivilege:
        append_only_ok = True
    reporte["event_log_append_only_enforced"] = append_only_ok
    if not append_only_ok:
        raise RuntimeError("El rol IAM de runtime permitió DELETE sobre orquestador.event_log.")

    # 2. Embeddings reales gemini-embedding-001 (768d) + búsqueda híbrida FTS ('simple'+'spanish') + HNSW en Cloud SQL
    vec_doc = embeddings_gcp.generar_vectores(
        ["def calcular_impuesto_total(monto): return monto * 1.16 # cálculo fiscal en México"],
        tarea="RETRIEVAL_DOCUMENT",
    )[0]
    vec_q = embeddings_gcp.vector_consulta_gcp("calcular_impuesto_total cálculo fiscal")
    proy_tmp = "verify-" + uuid.uuid4().hex[:12]
    try:
        with postgres.conexion_pg() as conn:
            conn.execute(
                """INSERT INTO memoria.chunks
                   (proyecto, tarea, turno, ambito, ruta, simbolo, tipo, linea_inicio, linea_fin,
                    sha256, snapshot, vigente, modelo, texto, embedding)
                   VALUES (%s, 't-verify', 1, 'archivo', 'fiscal/calculo.py', 'FunctionDef:calcular_impuesto_total',
                           'archivo', 1, 2, 'sha-test', 'snap-test', TRUE, %s,
                           'def calcular_impuesto_total(monto): return monto * 1.16 # cálculo fiscal', %s::vector)""",
                (proy_tmp, embeddings_gcp.MODELO_GCP, vec_doc),
            )
            fts_hit = conn.execute(
                """SELECT ruta, simbolo, 1 - (embedding <=> %s::vector) AS similitud
                   FROM memoria.chunks
                   WHERE proyecto = %s
                     AND tsv @@ (to_tsquery('simple', 'calcular_impuesto_total') || plainto_tsquery('spanish', 'cálculo fiscal'))
                   ORDER BY embedding <=> %s::vector LIMIT 1""",
                (vec_q, proy_tmp, vec_q),
            ).fetchone()
            reporte["pgvector_fts_hibrido"] = {
                "dimensiones": len(vec_doc),
                "modelo": embeddings_gcp.MODELO_GCP,
                "hallado": dict(fts_hit) if fts_hit else None,
            }
    finally:
        with postgres.conexion_pg() as conn:
            conn.execute("DELETE FROM memoria.chunks WHERE proyecto = %s", (proy_tmp,))

    # 3. Google Cloud Storage: subida con SHA-256, URL firmada V4, descarga verificada y limpieza
    blob_prueba = f"staging/verificacion-{uuid.uuid4().hex[:12]}.txt"
    with tempfile.TemporaryDirectory(prefix="or27-gcs-verify-") as tmp:
        origen = Path(tmp) / "origen.txt"
        destino = Path(tmp) / "destino.txt"
        origen.write_text("Prueba de integridad SHA-256 en GCS para OR27 · áéíóú", encoding="utf-8")
        subido = gcp_storage.subir_artefacto(origen, blob_prueba, content_type="text/plain; charset=utf-8")
        firmada = gcp_storage.url_firmada_v4(blob_prueba, metodo="GET", minutos=5)
        descargado = gcp_storage.descargar_artefacto(blob_prueba, destino, sha256_esperado=subido["sha256"])
        cliente, cfg = gcp_storage._cliente_gcs()
        cliente.bucket(cfg.bucket).blob(blob_prueba).delete()
        reporte["gcs"] = {
            "bucket": subido["bucket"],
            "sha256_coincide": subido["sha256"] == descargado["sha256"],
            "url_firmada_v4_generada": firmada.startswith("https://storage.googleapis.com/"),
        }

    return reporte


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Migración y verificación real de Cloud SQL + pgvector + GCS en GCP.")
    parser.add_argument("--aplicar-esquema", action="store_true", help="Aplica schema_postgres.sql como propietario IAM.")
    parser.add_argument("--migrar", action="store_true", help="Copia datos/orquestador.sqlite a Cloud SQL.")
    parser.add_argument("--fusionar", action="store_true", help="Ensayo de fusión segura SQLite -> Cloud SQL (no escribe sin --aplicar).")
    parser.add_argument("--aplicar", action="store_true", help="Con --fusionar: confirma la transacción.")
    parser.add_argument("--origen", default="", help="Ruta de orquestador.sqlite de origen.")
    parser.add_argument("--origen-memoria", default="", help="Ruta de memoria.sqlite de origen.")
    parser.add_argument("--verificar-real", action="store_true", help="Ejecuta prueba real E2E contra Cloud SQL, Vertex y GCS.")
    args = parser.parse_args(argv)
    salida = {}
    try:
        if args.aplicar_esquema:
            salida["esquema"] = postgres.aplicar_esquema_admin_gcp()
        if args.migrar:
            salida["migracion"] = migrar_sqlite_a_cloud_sql()
        if args.fusionar:
            salida["fusion"] = fusionar_sqlite_en_cloud_sql(
                Path(args.origen) if args.origen else None,
                Path(args.origen_memoria) if args.origen_memoria else None,
                aplicar=args.aplicar,
            )
        if args.verificar_real:
            salida["verificacion_real"] = verificar_integracion_real_gcp()
    finally:
        postgres.cerrar_pool()
    print(json.dumps(salida, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
