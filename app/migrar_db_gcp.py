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
    parser.add_argument("--verificar-real", action="store_true", help="Ejecuta prueba real E2E contra Cloud SQL, Vertex y GCS.")
    args = parser.parse_args(argv)
    salida = {}
    try:
        if args.aplicar_esquema:
            salida["esquema"] = postgres.aplicar_esquema_admin_gcp()
        if args.migrar:
            salida["migracion"] = migrar_sqlite_a_cloud_sql()
        if args.verificar_real:
            salida["verificacion_real"] = verificar_integracion_real_gcp()
    finally:
        postgres.cerrar_pool()
    print(json.dumps(salida, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
