"""Operaciones de repositorio PostgreSQL + pgvector equivalentes a estado.py y memoria.py."""
import hashlib
import json
import re
import time

from . import postgres
from .. import embeddings_gcp


def iniciar_orquestador(terminales: dict):
    postgres.drenar_spool()
    with postgres.conexion_pg() as conn:
        viejas = conn.execute(
            "SELECT id, review FROM orquestador.tasks WHERE status = 'completada' AND veredicto = ''"
        ).fetchall()
        for fila in viejas:
            linea = re.sub(r"^[#* \t]+", "", (fila["review"] or "").strip().upper())
            match = re.match(r"(?:VEREDICTO\s*:\s*[* ]*)?(APROBADO|RECHAZADO|INCIERTO)\b", linea)
            verdict = match[1] if match else "INCIERTO"
            status, stage = terminales[verdict]
            conn.execute(
                "UPDATE orquestador.tasks SET status = %s, stage = %s, veredicto = %s WHERE id = %s",
                (status, stage, verdict, fila["id"]),
            )
        ahora_lease = time.time()
        interrupted = conn.execute(
            """SELECT t.id FROM orquestador.tasks t
               WHERE t.status IN ('pendiente', 'ejecutando')
                 AND NOT EXISTS (
                     SELECT 1 FROM orquestador.jobs j
                     WHERE j.task_id = t.id
                       AND NOT j.cancel_requested
                       AND (
                           j.status = 'queued'
                           OR (j.status = 'leased' AND j.lease_until IS NOT NULL AND j.lease_until > %s)
                       )
                 )""",
            (ahora_lease,),
        ).fetchall()
        faltantes = conn.execute(
            """SELECT t.id, t.request, t.created
               FROM orquestador.tasks t
               LEFT JOIN orquestador.messages m
                 ON m.task_id = t.id AND m.turno = 1 AND m.rol = 'user'
               WHERE m.id IS NULL"""
        ).fetchall()
    return [r["id"] for r in interrupted], [dict(r) for r in faltantes], [r["id"] for r in viejas]


def actualizar_etapa_en_ejecucion(tid: str, stage: str, ahora: float, exc_conflicto) -> None:
    with postgres.conexion_pg() as conn:
        cur = conn.execute(
            "UPDATE orquestador.tasks SET stage = %s, updated = %s WHERE id = %s AND status IN ('pendiente', 'ejecutando')",
            (stage, ahora, tid),
        )
        if cur.rowcount != 1:
            raise exc_conflicto(tid)


def listar_tareas(limit: int | None = None, offset: int = 0, status: str | None = None) -> list[dict]:
    sql = "SELECT id, request, status, stage, created, updated, veredicto FROM orquestador.tasks"
    params: list = []
    if status:
        sql += " WHERE status = %s"
        params.append(status)
    sql += " ORDER BY created DESC"
    if limit is not None:
        sql += " LIMIT %s OFFSET %s"
        params.extend((limit, offset))
    with postgres.conexion_pg() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def obtener_tarea(tid: str) -> dict:
    with postgres.conexion_pg() as conn:
        row = conn.execute("SELECT * FROM orquestador.tasks WHERE id = %s", (tid,)).fetchone()
    if not row:
        raise KeyError(tid)
    t = dict(row)
    t["plan"] = json.loads(t["plan"])
    t["flujo"] = json.loads(t["flujo"] or "{}")
    return t


def eventos_tarea(tid: str) -> list[dict]:
    with postgres.conexion_pg() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM orquestador.events WHERE task_id = %s ORDER BY id", (tid,)).fetchall()]


def mensajes(tid: str) -> list[dict]:
    with postgres.conexion_pg() as conn:
        return [
            dict(r)
            for r in conn.execute("SELECT * FROM orquestador.messages WHERE task_id = %s ORDER BY turno, id", (tid,)).fetchall()
        ]


def mensajes_recientes(tid: str, turno: int, limite: int = 2) -> list[dict]:
    with postgres.conexion_pg() as conn:
        return [
            dict(r)
            for r in conn.execute(
                """SELECT * FROM orquestador.messages
                   WHERE task_id = %s AND rol = 'user' AND turno > 1 AND turno < %s
                   ORDER BY turno DESC LIMIT %s""",
                (tid, turno, limite),
            ).fetchall()
        ]


def guardar_mensaje(tid: str, turno: int, rol: str, contenido: str, created: float, digest: str) -> None:
    with postgres.conexion_pg() as conn:
        conn.execute(
            """INSERT INTO orquestador.messages (task_id, turno, rol, contenido, created, sha256)
               VALUES (%s, %s, %s, %s, %s, %s)
               ON CONFLICT (task_id, turno, rol) DO NOTHING""",
            (tid, turno, rol, contenido, created, digest),
        )


def _snapshot_en_conn(conn, t: dict, turno: int, serializar) -> tuple[int, str]:
    tid = t["id"]
    revision = int(t.get("generation", 0) or 0)
    manifest = {
        "plan": t["plan"],
        "entregas": t["flujo"].get("entregas", {}),
        "dictamenes": t["flujo"].get("dictamenes", []),
        "criterios": t["flujo"].get("criterios", []),
        "pruebas": t["flujo"].get("pruebas", []),
        "memoria": t["flujo"].get("memoria", {}),
        "proyecto": t["flujo"].get("snapshot_actual", {}),
    }
    contenido = serializar(manifest)
    now = time.time()
    cur = conn.execute(
        """INSERT INTO orquestador.snapshot_revisions
           (task_id, turno, revision, manifest, review, status, veredicto, created)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (task_id, turno, revision) DO NOTHING""",
        (tid, turno, revision, contenido, t["review"], t["status"], t["veredicto"], now),
    )
    conn.execute(
        """INSERT INTO orquestador.snapshots
           (task_id, turno, manifest, review, status, veredicto, created)
           VALUES (%s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (task_id, turno) DO UPDATE SET
             manifest = EXCLUDED.manifest,
             review = EXCLUDED.review,
             status = EXCLUDED.status,
             veredicto = EXCLUDED.veredicto,
             created = EXCLUDED.created""",
        (tid, turno, contenido, t["review"], t["status"], t["veredicto"], now),
    )
    exportado = serializar(
        dict(id=tid, turno=turno, revision=revision, status=t["status"], veredicto=t["veredicto"], review=t["review"], **manifest)
    )
    return cur.rowcount, exportado


def registrar_snapshot(t: dict, turno: int, serializar) -> tuple[int, str]:
    with postgres.conexion_pg() as conn:
        return _snapshot_en_conn(conn, t, turno, serializar)


def snapshots(tid: str) -> list[dict]:
    with postgres.conexion_pg() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM orquestador.snapshots WHERE task_id = %s ORDER BY turno", (tid,)).fetchall()]


def snapshot(tid: str, turno: int) -> dict:
    with postgres.conexion_pg() as conn:
        row = conn.execute("SELECT * FROM orquestador.snapshots WHERE task_id = %s AND turno = %s", (tid, turno)).fetchone()
    if not row:
        raise KeyError((tid, turno))
    return dict(row)


def actualizar_tarea(t: dict, anterior: int, turno: int, snapshot: bool, serializar, cls_conflicto):
    with postgres.conexion_pg() as conn:
        cur = conn.execute(
            """UPDATE orquestador.tasks
               SET status = %s, stage = %s, plan = %s, review = %s, error = %s,
                   updated = %s, veredicto = %s, flujo = %s, generation = %s
               WHERE id = %s AND generation = %s""",
            (
                t["status"], t["stage"], serializar(t["plan"]), t["review"], t["error"],
                t["updated"], t["veredicto"], serializar(t["flujo"]), t["generation"], t["id"], anterior,
            ),
        )
        if cur.rowcount != 1:
            raise cls_conflicto("La tarea cambió mediante otra ejecución; se descarta la escritura obsoleta.")
        conn.execute(
            """INSERT INTO orquestador.turns
               (task_id, turno, request, status, stage, plan, review, error, created, updated, veredicto)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (task_id, turno) DO UPDATE SET
                 status = EXCLUDED.status,
                 stage = EXCLUDED.stage,
                 plan = EXCLUDED.plan,
                 review = EXCLUDED.review,
                 error = EXCLUDED.error,
                 updated = EXCLUDED.updated,
                 veredicto = EXCLUDED.veredicto""",
            (
                t["id"], turno, t["flujo"].get("actual", t["request"]), t["status"], t["stage"],
                serializar(t["plan"]), t["review"], t["error"],
                t["flujo"].get("turno_creado", t["created"]), t["updated"], t["veredicto"],
            ),
        )
        return _snapshot_en_conn(conn, t, turno, serializar) if snapshot else None


def insertar_tarea(tid: str, mensaje: str, now: float, flow_json: str) -> None:
    with postgres.conexion_pg() as conn:
        conn.execute(
            """INSERT INTO orquestador.tasks
               (id, request, status, stage, plan, review, error, created, updated, flujo)
               VALUES (%s, %s, 'pendiente', 'En espera', '[]', '', '', %s, %s, %s)""",
            (tid, mensaje, now, now, flow_json),
        )


def registrar_evento(tid: str, etapa: str, rol: str, ruta, motivo: str, segundos: float, real: str, costo, error) -> int:
    with postgres.conexion_pg() as conn:
        fila = conn.execute(
            """INSERT INTO orquestador.events
               (task_id, stage, model, duration, cost, status, detail, created,
                categoria, motivo, modelo_real, version, codigo)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               RETURNING id""",
            (
                tid, etapa, ruta.clave, segundos, costo, "error" if error else "correcto",
                str(error) if error else "", time.time(), rol, motivo, real, ruta.version,
                error.codigo if error else "",
            ),
        ).fetchone()
        return int(fila["id"])


def evaluar_eventos(ids, veredicto: str) -> None:
    lista = list(ids)
    if not lista:
        return
    with postgres.conexion_pg() as conn:
        conn.execute("UPDATE orquestador.events SET calidad = %s WHERE id = ANY(%s)", (veredicto, lista))


def fallos_previos(tid: str, etapa: str) -> set[str]:
    with postgres.conexion_pg() as conn:
        filas = conn.execute(
            "SELECT DISTINCT model FROM orquestador.events WHERE task_id = %s AND stage = %s AND status = 'error'",
            (tid, etapa),
        ).fetchall()
        return {f["model"] for f in filas}


def guardar_captura(tid: str, etapa: str, perfil: str, digest: str, payload_json: str, real: str, costo, manifest: dict | None = None) -> None:
    with postgres.conexion_pg() as conn:
        conn.execute(
            """INSERT INTO orquestador.captures
               (task_id, stage, profile, input_sha256, payload, real, cost, manifest, created)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)
               ON CONFLICT (task_id, stage, profile, input_sha256) DO NOTHING""",
            (tid, etapa, perfil, digest, payload_json, real, costo, json.dumps(manifest or {}, ensure_ascii=False), time.time()),
        )


def obtener_captura(tid: str, etapa: str, perfil: str, digest: str) -> dict | None:
    with postgres.conexion_pg() as conn:
        fila = conn.execute(
            """SELECT c.*, e.status AS event_status
               FROM orquestador.captures c
               LEFT JOIN orquestador.events e ON e.id = c.event_id
               WHERE c.task_id = %s AND c.stage = %s AND c.profile = %s AND c.input_sha256 = %s""",
            (tid, etapa, perfil, digest),
        ).fetchone()
    if not fila:
        return None
    salida = dict(fila)
    salida["datos"] = json.loads(salida.pop("payload"))
    return salida


def vincular_captura(tid: str, etapa: str, perfil: str, digest: str, evento: int) -> None:
    with postgres.conexion_pg() as conn:
        conn.execute(
            """UPDATE orquestador.captures
               SET event_id = %s
               WHERE task_id = %s AND stage = %s AND profile = %s
                 AND input_sha256 = %s AND event_id IS NULL""",
            (evento, tid, etapa, perfil, digest),
        )


def metricas(rol: str | None = None) -> dict:
    params = (rol,) if rol else ()
    sql = (
        """SELECT model, version,
                  COUNT(*)::int AS intentos,
                  COUNT(*) FILTER (WHERE status = 'error')::int AS errores,
                  COUNT(*) FILTER (WHERE calidad = 'APROBADO')::int AS aprobados,
                  COUNT(*) FILTER (WHERE calidad = 'RECHAZADO')::int AS rechazados,
                  AVG(duration) AS duracion
           FROM orquestador.events
           WHERE version != '' """
        + (" AND categoria = %s " if rol else "")
        + " GROUP BY model, version"
    )
    with postgres.conexion_pg() as conn:
        filas = conn.execute(sql, params).fetchall()
    return {(r["model"], r["version"]): dict(r) for r in filas}


def actualizar_decisiones(proyecto: str, turno: int, criterios: list[str], origen_tid: str) -> None:
    with postgres.conexion_pg() as conn:
        conn.execute(
            "UPDATE orquestador.decisions SET sustituida_en = %s WHERE proyecto = %s AND sustituida_en IS NULL",
            (turno, proyecto),
        )
        for idx, criterio in enumerate(criterios):
            conn.execute(
                """INSERT INTO orquestador.decisions (proyecto, clave, turno, valor, origen, sustituida_en)
                   VALUES (%s, %s, %s, %s, %s, NULL)
                   ON CONFLICT (proyecto, clave, turno) DO UPDATE SET
                     valor = EXCLUDED.valor,
                     origen = EXCLUDED.origen,
                     sustituida_en = NULL""",
                (proyecto, f"criterio:{idx}", turno, criterio, origen_tid),
            )


# =========================================================================
# Memoria híbrida PostgreSQL ('simple' + 'spanish' FTS + HNSW vector 768)
# =========================================================================

def indexar_fragmentos_pg(proyecto: str, tarea: str, turno: int, entradas: list[dict], fn_fragmentos, ambito: str = "archivo", snapshot: str = "") -> list[int]:
    nuevos: list[int] = []
    with postgres.conexion_pg() as conn:
        if ambito in ("archivo", "criterio"):
            conn.execute(
                "UPDATE memoria.chunks SET vigente = FALSE WHERE proyecto = %s AND ambito = %s",
                (proyecto, ambito),
            )
        for entrada in entradas:
            ruta, contenido = entrada["ruta"], entrada["contenido"]
            for inicio, fin, simbolo, texto in fn_fragmentos(ruta, contenido, ambito):
                digest = hashlib.sha256(texto.encode("utf-8")).hexdigest()
                existente = conn.execute(
                    """SELECT id FROM memoria.chunks
                       WHERE proyecto = %s AND ambito = %s AND ruta = %s
                         AND linea_inicio = %s AND sha256 = %s""",
                    (proyecto, ambito, ruta, inicio, digest),
                ).fetchone()
                if existente:
                    conn.execute(
                        """UPDATE memoria.chunks
                           SET tarea = %s, turno = %s, simbolo = %s, tipo = %s,
                               linea_fin = %s, snapshot = %s, vigente = TRUE, texto = %s
                           WHERE id = %s""",
                        (tarea, turno, simbolo, entrada.get("tipo", ambito), fin, snapshot, texto, existente["id"]),
                    )
                else:
                    fila = conn.execute(
                        """INSERT INTO memoria.chunks
                           (proyecto, tarea, turno, ambito, ruta, simbolo, tipo,
                            linea_inicio, linea_fin, sha256, snapshot, vigente, texto)
                           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE, %s)
                           RETURNING id""",
                        (proyecto, tarea, turno, ambito, ruta, simbolo, entrada.get("tipo", ambito), inicio, fin, digest, snapshot, texto),
                    ).fetchone()
                    nuevos.append(int(fila["id"]))
    return nuevos


def indexar_embeddings_pg(proyecto: str, ids_nuevos: list[int]) -> tuple[bool, str]:
    from .. import memoria

    ok, motivo = embeddings_gcp.disponible_gcp()
    if not ok:
        return False, motivo
    memoria.verificar_o_fijar_modelo_embeddings(embeddings_gcp.MODELO_GCP)
    with postgres.conexion_pg() as conn:
        filas = conn.execute(
            """SELECT id, texto FROM memoria.chunks
               WHERE (id = ANY(%s))
                  OR (proyecto = %s AND vigente = TRUE AND embedding IS NULL)
               ORDER BY id ASC
               LIMIT 96""",
            (ids_nuevos, proyecto),
        ).fetchall()
    if not filas:
        return True, "correcto"
    try:
        vectores = embeddings_gcp.generar_vectores([f["texto"] for f in filas], tarea="RETRIEVAL_DOCUMENT")
    except Exception as exc:
        return False, f"error_genai:{type(exc).__name__}"
    with postgres.conexion_pg() as conn:
        with conn.cursor() as cur:
            for fila, vec in zip(filas, vectores):
                cur.execute(
                    "UPDATE memoria.chunks SET embedding = %s::vector, modelo = %s WHERE id = %s",
                    (vec, embeddings_gcp.MODELO_GCP, fila["id"]),
                )
    return True, "correcto"


def _vector_consulta_pg(consulta: str) -> list[float] | None:
    ok, _ = embeddings_gcp.disponible_gcp()
    if not ok:
        return None
    digest = hashlib.sha256((embeddings_gcp.MODELO_GCP + consulta).encode("utf-8")).hexdigest()
    with postgres.conexion_pg() as conn:
        fila = conn.execute("SELECT embedding FROM memoria.consultas WHERE sha256 = %s", (digest,)).fetchone()
    if fila and fila["embedding"] is not None:
        emb = fila["embedding"]
        return [float(x) for x in emb]
    try:
        vec = embeddings_gcp.vector_consulta_gcp(consulta)
    except Exception:
        return None
    with postgres.conexion_pg() as conn:
        conn.execute(
            """INSERT INTO memoria.consultas (sha256, modelo, embedding, created)
               VALUES (%s, %s, %s::vector, %s)
               ON CONFLICT (sha256) DO UPDATE SET embedding = EXCLUDED.embedding, created = EXCLUDED.created""",
            (digest, embeddings_gcp.MODELO_GCP, vec, time.time()),
        )
    return vec


def recuperar_pg(proyecto: str, consulta: str, limite: int = 8) -> tuple[list[dict], float]:
    inicio = time.monotonic()
    candidatos: dict[int, list] = {}
    palabras = re.findall(r"[A-Za-z0-9_ÁÉÍÓÚÜÑáéíóúüñ]{2,}", consulta)[:12]
    if palabras:
        ts_or = " | ".join(palabras)
        with postgres.conexion_pg() as conn:
            filas = conn.execute(
                """WITH q AS (
                       SELECT to_tsquery('simple', %s) || plainto_tsquery('spanish', %s) AS query
                   )
                   SELECT c.id, c.proyecto, c.tarea, c.turno, c.ambito, c.ruta, c.simbolo, c.tipo,
                          c.linea_inicio, c.linea_fin, c.sha256, c.snapshot, c.vigente, c.modelo, c.texto
                   FROM memoria.chunks c, q
                   WHERE c.proyecto = %s AND c.vigente = TRUE AND c.tsv @@ q.query
                   ORDER BY ts_rank_cd(c.tsv, q.query) DESC
                   LIMIT 20""",
                (ts_or, consulta, proyecto),
            ).fetchall()
        for rango, fila in enumerate(filas, 1):
            candidatos[fila["id"]] = [dict(fila), 1 / (60 + rango), "fts_pg"]

    with postgres.conexion_pg() as conn:
        hay_vec = conn.execute(
            "SELECT 1 FROM memoria.chunks WHERE proyecto = %s AND vigente = TRUE AND embedding IS NOT NULL LIMIT 1",
            (proyecto,),
        ).fetchone()
    vector = _vector_consulta_pg(consulta) if hay_vec else None
    if vector:
        with postgres.conexion_pg() as conn:
            filas = conn.execute(
                """SELECT id, proyecto, tarea, turno, ambito, ruta, simbolo, tipo,
                          linea_inicio, linea_fin, sha256, snapshot, vigente, modelo, texto
                   FROM memoria.chunks
                   WHERE proyecto = %s AND vigente = TRUE AND embedding IS NOT NULL
                   ORDER BY embedding <=> %s::vector
                   LIMIT 20""",
                (proyecto, vector),
            ).fetchall()
        for rango, fila in enumerate(filas, 1):
            if fila["id"] in candidatos:
                candidatos[fila["id"]][1] += 1 / (60 + rango)
                candidatos[fila["id"]][2] = "hibrido"
            else:
                candidatos[fila["id"]] = [dict(fila), 1 / (60 + rango), "vector"]

    from .. import memoria

    ordenados = sorted(candidatos.values(), key=lambda x: (-x[1], -x[0]["turno"], x[0]["ruta"]))
    pool_items = [dict(fila, origen=origen, _score_fusion=sc) for fila, sc, origen in ordenados]
    equilibrados = memoria.repartir_pool_equitativo_por_tipo(pool_items, max(limite * 2, 16), campo_tipo="ambito")
    salida, por_ruta = [], {}
    for item in equilibrados:
        item.pop("_score_fusion", None)
        ruta_i = item["ruta"]
        if por_ruta.get(ruta_i, 0) >= 2:
            continue
        por_ruta[ruta_i] = por_ruta.get(ruta_i, 0) + 1
        salida.append(item)
        if len(salida) >= limite:
            break
    return salida, round(time.monotonic() - inicio, 4)


def reconstruir_pg(proyecto: str) -> None:
    with postgres.conexion_pg() as conn:
        conn.execute("DELETE FROM memoria.chunks WHERE proyecto = %s", (proyecto,))
        conn.execute("DELETE FROM memoria.consultas")
