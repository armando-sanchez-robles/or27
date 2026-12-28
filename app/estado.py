"""SQLite es la autoridad. Los documentos de la tarea son copias legibles y versionadas."""
import hashlib
import json
import os
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from .almacen import es_postgres
from .almacen.sqlite_gcs_sync import resolver_directorio_datos_sqlite

ROOT = Path(__file__).resolve().parent.parent
BASE = Path(os.getenv("OR27_WORKDIR", ROOT)).resolve()
DATA_DIR = resolver_directorio_datos_sqlite(BASE)
DB = DATA_DIR / "orquestador.sqlite"
TASKS = BASE / "tareas"


class ConflictoEstado(Exception):
    pass


def serializar(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2)


def guardar(path, texto):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("." + uuid.uuid4().hex + ".tmp")
    try:
        if isinstance(texto, bytes):
            tmp.write_bytes(texto)
        else:
            tmp.write_text(texto, encoding="utf-8", newline="")
        for intento in range(4):
            try:
                os.replace(tmp, path)
                break
            except OSError:
                if intento == 3:
                    raise
                time.sleep(.05 * (2 ** intento))
    finally:
        tmp.unlink(missing_ok=True)


@contextmanager
def conexion():
    db = sqlite3.connect(DB, timeout=15)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA busy_timeout=15000")
    try:
        with db:
            yield db
    finally:
        db.close()


def iniciar(reconciliar: bool = True):
    """Crea o migra el almacén. Con `reconciliar=True` (arranque del servidor) marca como interrumpidas las tareas
    en curso sin trabajo vivo. Quien solo abre el almacén desde una petición o un cliente (MCP) debe pasar
    `reconciliar=False`: no es dueño de las tareas en vuelo y no puede tocarlas (I16-2.2)."""
    try:
        from . import resiliencia

        resiliencia.CIRCUITOS.reiniciar()
        resiliencia.LIMITADOR_CUOTAS.reiniciar()
    except Exception:
        pass
    TASKS.mkdir(parents=True, exist_ok=True)
    if es_postgres():
        from .almacen import repositorio_pg

        interrupted_ids, faltantes, viejas_ids = repositorio_pg.iniciar_orquestador(TERMINALES)
        for tid in (interrupted_ids if reconciliar else ()):
            t = obtener(tid)
            for step in t["plan"]:
                if step.get("estado") == "ejecutando":
                    step["estado"] = "interrumpido"
            actualizar(t, status="interrumpida", stage="Interrumpida",
                       error="El servicio se detuvo. El progreso guardado sigue disponible.")
        for row in faltantes:
            guardar_mensaje(row["id"], 1, "user", row["request"], row["created"])
            actualizar(obtener(row["id"]))
        for tid in viejas_ids:
            if (TASKS / tid).is_dir():
                exportar(obtener(tid))
        return
    DB.parent.mkdir(parents=True, exist_ok=True)
    with conexion() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=NORMAL")
        db.execute("""CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY, request TEXT, status TEXT,
            stage TEXT, plan TEXT, review TEXT, error TEXT, created REAL, updated REAL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, task_id TEXT, stage TEXT,
            model TEXT, duration REAL, cost REAL, status TEXT, detail TEXT, created REAL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY, task_id TEXT NOT NULL,
            turno INTEGER NOT NULL, rol TEXT NOT NULL, contenido TEXT NOT NULL, created REAL NOT NULL,
            sha256 TEXT NOT NULL, UNIQUE(task_id,turno,rol))""")
        db.execute("""CREATE TABLE IF NOT EXISTS turns (task_id TEXT NOT NULL, turno INTEGER NOT NULL,
            request TEXT NOT NULL, status TEXT NOT NULL, stage TEXT NOT NULL, plan TEXT NOT NULL,
            review TEXT NOT NULL, error TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL,
            veredicto TEXT NOT NULL, PRIMARY KEY(task_id,turno))""")
        db.execute("""CREATE TABLE IF NOT EXISTS snapshots (task_id TEXT NOT NULL, turno INTEGER NOT NULL,
            manifest TEXT NOT NULL, review TEXT NOT NULL, status TEXT NOT NULL, veredicto TEXT NOT NULL,
            created REAL NOT NULL, PRIMARY KEY(task_id,turno))""")
        db.execute("""CREATE TABLE IF NOT EXISTS decisions (proyecto TEXT NOT NULL, clave TEXT NOT NULL,
            turno INTEGER NOT NULL, valor TEXT NOT NULL, origen TEXT NOT NULL, sustituida_en INTEGER,
            PRIMARY KEY(proyecto,clave,turno))""")
        db.execute("""CREATE TABLE IF NOT EXISTS snapshot_revisions (task_id TEXT NOT NULL, turno INTEGER NOT NULL,
            revision INTEGER NOT NULL, manifest TEXT NOT NULL, review TEXT NOT NULL, status TEXT NOT NULL,
            veredicto TEXT NOT NULL, created REAL NOT NULL, PRIMARY KEY(task_id,turno,revision))""")
        db.execute("""CREATE TABLE IF NOT EXISTS captures (task_id TEXT NOT NULL, stage TEXT NOT NULL,
            profile TEXT NOT NULL, input_sha256 TEXT NOT NULL, payload TEXT NOT NULL, real TEXT NOT NULL,
            cost REAL, event_id INTEGER, created REAL NOT NULL,
            PRIMARY KEY(task_id,stage,profile,input_sha256))""")
        from .almacen import migraciones

        migraciones.aplicar_migraciones_sqlite(db)
        db.execute("""INSERT OR IGNORE INTO snapshot_revisions(task_id,turno,revision,manifest,review,status,veredicto,created)
                      SELECT task_id,turno,0,manifest,review,status,veredicto,created FROM snapshots""")
        db.execute("CREATE INDEX IF NOT EXISTS por_tarea ON events(task_id,id)")
        db.execute("CREATE INDEX IF NOT EXISTS mensajes_por_tarea ON messages(task_id,turno,id)")
        db.execute("CREATE INDEX IF NOT EXISTS decisiones_vigentes ON decisions(proyecto,clave,sustituida_en)")
        # Mantener las revisiones antiguas intactas. Nunca inferir una aprobación sin veredicto.
        viejas = db.execute("SELECT id,review FROM tasks WHERE status='completada' AND veredicto=''").fetchall()
        for fila in viejas:
            linea = re.sub(r"^[#* \t]+", "", (fila["review"] or "").strip().upper())
            match = re.match(r"(?:VEREDICTO\s*:\s*[* ]*)?(APROBADO|RECHAZADO|INCIERTO)\b", linea)
            verdict = match[1] if match else "INCIERTO"
            status, stage = TERMINALES[verdict]
            db.execute("UPDATE tasks SET status=?,stage=?,veredicto=? WHERE id=?",
                       (status, stage, verdict, fila["id"]))
        tiene_jobs = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='jobs'"
        ).fetchone() is not None
        ahora_lease = time.time()
        if tiene_jobs:
            interrupted = db.execute(
                """SELECT t.id FROM tasks t
                   WHERE t.status IN ('pendiente','ejecutando')
                     AND NOT EXISTS (
                         SELECT 1 FROM jobs j
                         WHERE j.task_id = t.id
                           AND j.cancel_requested = 0
                           AND (
                               j.status = 'queued'
                               OR (j.status = 'leased' AND j.lease_until IS NOT NULL AND j.lease_until > ?)
                           )
                     )""",
                (ahora_lease,),
            ).fetchall()
        else:
            interrupted = db.execute("SELECT id FROM tasks WHERE status IN ('pendiente','ejecutando')").fetchall()
        faltantes = db.execute("""SELECT t.id,t.request,t.created FROM tasks t
                                  LEFT JOIN messages m ON m.task_id=t.id AND m.turno=1 AND m.rol='user'
                                  WHERE m.id IS NULL""").fetchall()
    for row in (interrupted if reconciliar else ()):
        t = obtener(row["id"])
        for step in t["plan"]:
            if step.get("estado") == "ejecutando":
                step["estado"] = "interrumpido"
        actualizar(t, status="interrumpida", stage="Interrumpida", error="El servicio se detuvo. El progreso guardado sigue disponible.")
    for row in faltantes:
        guardar_mensaje(row["id"], 1, "user", row["request"], row["created"])
        actualizar(obtener(row["id"]))
    for row in viejas:
        if (TASKS / row["id"]).is_dir():
            exportar(obtener(row["id"]))


TERMINALES = {"APROBADO": ("completada", "Entrega aprobada"),
              "RECHAZADO": ("rechazada", "Requiere cambios"),
              "INCIERTO": ("incierta", "Revisión no concluyente")}


def listar_tareas(limit=None, offset=0, status=None):
    if es_postgres():
        from .almacen import repositorio_pg

        return repositorio_pg.listar_tareas(limit=limit, offset=offset, status=status)
    sql = "SELECT id,request,status,stage,created,updated,veredicto FROM tasks"
    params = []
    if status:
        sql += " WHERE status=?"
        params.append(status)
    sql += " ORDER BY created DESC"
    if limit is not None:
        sql += " LIMIT ? OFFSET ?"
        params.extend((limit, offset))
    with conexion() as db:
        return [dict(x) for x in db.execute(sql, params)]


def eventos_tarea(tid):
    if es_postgres():
        from .almacen import repositorio_pg

        return repositorio_pg.eventos_tarea(tid)
    with conexion() as db:
        return [dict(r) for r in db.execute("SELECT * FROM events WHERE task_id=? ORDER BY id", (tid,))]


def obtener(tid):
    if es_postgres():
        from .almacen import repositorio_pg

        return repositorio_pg.obtener_tarea(tid)
    with conexion() as db:
        row = db.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
    if not row:
        raise KeyError(tid)
    t = dict(row)
    t["plan"] = json.loads(t["plan"])
    t["flujo"] = json.loads(t["flujo"] or "{}")
    return t


def turno_actual(t):
    return t["flujo"].get("turno", 1)


def mensajes(tid):
    if es_postgres():
        from .almacen import repositorio_pg

        return repositorio_pg.mensajes(tid)
    with conexion() as db:
        return [dict(r) for r in db.execute(
            "SELECT * FROM messages WHERE task_id=? ORDER BY turno,id", (tid,))]


def mensajes_recientes(tid, turno, limite=2):
    if es_postgres():
        from .almacen import repositorio_pg

        return repositorio_pg.mensajes_recientes(tid, turno, limite=limite)
    with conexion() as db:
        return [dict(r) for r in db.execute(
            "SELECT * FROM messages WHERE task_id=? AND rol='user' AND turno>1 AND turno<? ORDER BY turno DESC LIMIT ?",
            (tid, turno, limite))]


def guardar_mensaje(tid, turno, rol, contenido, created=None):
    created = created or time.time()
    digest = hashlib.sha256(contenido.encode("utf-8")).hexdigest()
    if es_postgres():
        from .almacen import repositorio_pg

        repositorio_pg.guardar_mensaje(tid, turno, rol, contenido, created, digest)
    else:
        with conexion() as db:
            db.execute("INSERT INTO messages(task_id,turno,rol,contenido,created,sha256) VALUES(?,?,?,?,?,?)",
                       (tid, turno, rol, contenido, created, digest))
    guardar(TASKS / tid / "mensajes" / f"turno-{turno:04d}-{rol}.json",
            serializar(dict(task_id=tid, turno=turno, rol=rol, contenido=contenido,
                            created=created, sha256=digest)))


def _snapshot_en_db(db, t):
    tid, turno = t["id"], turno_actual(t)
    revision = int(t.get("generation", 0) or 0)
    manifest = {"plan": t["plan"], "entregas": t["flujo"].get("entregas", {}),
                "dictamenes": t["flujo"].get("dictamenes", []),
                "criterios": t["flujo"].get("criterios", []),
                "pruebas": t["flujo"].get("pruebas", []),
                "memoria": t["flujo"].get("memoria", {}),
                "proyecto": t["flujo"].get("snapshot_actual", {})}
    contenido = serializar(manifest)
    now = time.time()
    cursor = db.execute("""INSERT OR IGNORE INTO snapshot_revisions(
                              task_id,turno,revision,manifest,review,status,veredicto,created)
                           VALUES(?,?,?,?,?,?,?,?)""",
                        (tid, turno, revision, contenido, t["review"], t["status"], t["veredicto"], now))
    db.execute("""INSERT INTO snapshots(task_id,turno,manifest,review,status,veredicto,created)
                  VALUES(?,?,?,?,?,?,?) ON CONFLICT(task_id,turno) DO UPDATE SET
                  manifest=excluded.manifest,review=excluded.review,status=excluded.status,
                  veredicto=excluded.veredicto,created=excluded.created""",
               (tid, turno, contenido, t["review"], t["status"], t["veredicto"], now))
    exportado = serializar(dict(id=tid, turno=turno, revision=revision, status=t["status"],
                                veredicto=t["veredicto"], review=t["review"], **manifest))
    return cursor.rowcount, exportado


def _exportar_snapshot(t, nuevo, exportado):
    tid, turno = t["id"], turno_actual(t)
    revision = int(t.get("generation", 0) or 0)
    if nuevo:
        guardar(TASKS / tid / "snapshots" / f"turno-{turno:04d}-revision-{revision}.json", exportado)
    guardar(TASKS / tid / "snapshots" / f"turno-{turno:04d}.json", exportado)


def registrar_snapshot(t):
    if es_postgres():
        from .almacen import repositorio_pg

        nuevo, exportado = repositorio_pg.registrar_snapshot(t, turno_actual(t), serializar)
    else:
        with conexion() as db:
            nuevo, exportado = _snapshot_en_db(db, t)
    _exportar_snapshot(t, nuevo, exportado)


def snapshots(tid):
    if es_postgres():
        from .almacen import repositorio_pg

        return repositorio_pg.snapshots(tid)
    with conexion() as db:
        return [dict(r) for r in db.execute(
            "SELECT * FROM snapshots WHERE task_id=? ORDER BY turno", (tid,))]


def snapshot(tid, turno):
    if es_postgres():
        from .almacen import repositorio_pg

        return repositorio_pg.snapshot(tid, turno)
    with conexion() as db:
        row = db.execute("SELECT * FROM snapshots WHERE task_id=? AND turno=?", (tid, turno)).fetchone()
    if not row:
        raise KeyError((tid, turno))
    return dict(row)


def nuevo_turno(t, mensaje):
    registrar_snapshot(t)
    flow = t["flujo"]
    turno = turno_actual(t) + 1
    now = time.time()
    guardar_mensaje(t["id"], turno, "user", mensaje, now)
    flow.update(turno=turno, ronda=1, actual=mensaje, turno_creado=now,
                dictamenes=[], pruebas=[], correccion=None)
    for clave_efimera in (
        "correccion",
        "no_convergencia",
        "abstencion_estructurada",
        "incertidumbre",
        "historial_convergencia",
        "convergencia",
        "verificacion_cierre",
        "consenso_multifamilia",
        "gates_pendientes",
        "gates_resueltos",
        "g2_sec",
        "g2_ui",
        "g2_hardware_twin",
        "g2_plus_quadruple",
        "g2_plus_ejecutadas",
        "carril_degradado_por_pii",
    ):
        flow.pop(clave_efimera, None)
    db_t = obtener(t["id"])
    db_t["flujo"] = flow
    actualizar(db_t, status="pendiente", stage="Nuevo mensaje en espera", plan=[],
               review="", error="", veredicto="")
    return db_t


def exportar(t):
    root = TASKS / t["id"]
    guardar(root / "plan.json", serializar(t["plan"]))
    guardar(root / "estado.json", serializar(t))


def actualizar_etapa_en_ejecucion(tid: str, stage: str) -> None:
    """Actualiza únicamente `stage` y `updated` mientras la tarea siga activa (`pendiente`/`ejecutando`), sin pisar `flujo`/`generation` (B2)."""
    ahora = time.time()
    if es_postgres():
        from .almacen import repositorio_pg

        repositorio_pg.actualizar_etapa_en_ejecucion(tid, stage, ahora, ConflictoEstado)
        return
    with conexion() as conn:
        cur = conn.execute(
            "UPDATE tasks SET stage = ?, updated = ? WHERE id = ? AND status IN ('pendiente', 'ejecutando')",
            (stage, ahora, tid),
        )
        if cur.rowcount != 1:
            raise ConflictoEstado(tid)


def actualizar(t, snapshot=False, **fields):
    anterior = int(t.get("generation", 0) or 0)
    t.update(fields, updated=time.time(), generation=anterior + 1)
    if es_postgres():
        from .almacen import repositorio_pg

        snapshot_data = repositorio_pg.actualizar_tarea(
            t, anterior, turno_actual(t), snapshot, serializar, ConflictoEstado
        )
    else:
        with conexion() as db:
            cursor = db.execute("""UPDATE tasks SET status=?,stage=?,plan=?,review=?,error=?,updated=?,veredicto=?,
                          flujo=?,generation=? WHERE id=? AND generation=?""",
                       (t["status"], t["stage"], serializar(t["plan"]), t["review"], t["error"],
                        t["updated"], t["veredicto"], serializar(t["flujo"]), t["generation"], t["id"], anterior))
            if cursor.rowcount != 1:
                raise ConflictoEstado("La tarea cambió mediante otra ejecución; se descarta la escritura obsoleta.")
            turno = turno_actual(t)
            db.execute("""INSERT INTO turns(task_id,turno,request,status,stage,plan,review,error,created,updated,veredicto)
                          VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(task_id,turno) DO UPDATE SET
                          status=excluded.status,stage=excluded.stage,plan=excluded.plan,review=excluded.review,
                          error=excluded.error,updated=excluded.updated,veredicto=excluded.veredicto""",
                       (t["id"], turno, t["flujo"].get("actual", t["request"]), t["status"], t["stage"],
                        serializar(t["plan"]), t["review"], t["error"], t["flujo"].get("turno_creado", t["created"]),
                        t["updated"], t["veredicto"]))
            snapshot_data = _snapshot_en_db(db, t) if snapshot else None
    exportar(t)
    if snapshot:
        _exportar_snapshot(t, *snapshot_data)
    if fields.keys() & {"status", "stage", "veredicto", "plan", "error"}:
        try:
            from . import eventos

            eventos.BUS.emitir(
                t["id"],
                "STATE_DELTA",
                {
                    "status": t["status"],
                    "stage": t["stage"],
                    "veredicto": t["veredicto"],
                    "error": t["error"],
                    "generation": t["generation"],
                    "plan": [
                        {"titulo": p.get("titulo", ""), "estado": p.get("estado", ""), "modelo": p.get("modelo", "")}
                        for p in (t.get("plan") or [])
                    ],
                },
                turno=turno_actual(t),
            )
        except Exception:
            pass


def crear(mensaje, origen=None, modo="texto", preferencia="", adjunto=None, archivos=None, proyecto_id=None, adjuntos_binarios=None):
    tid = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:10]
    root = TASKS / tid
    for name in ("resultado", "registros", "revisiones"):
        (root / name).mkdir(parents=True)
    guardar(root / "solicitud.md", mensaje)
    now = time.time()
    flow = {"version": 4, "origen": origen, "ronda": 1, "turno": 1, "turno_creado": now,
            "actual": mensaje, "entregas": {}, "dictamenes": [], "proyecto": proyecto_id or uuid.uuid4().hex,
            "modo": modo, "preferencia": preferencia, "archivos_proyecto": {}}
    for nombre, contenido in archivos or []:
        for carpeta in ("base", "actual"):
            guardar(root / "proyecto" / carpeta / nombre, contenido)
        flow["archivos_proyecto"][nombre] = hashlib.sha256(contenido.encode("utf-8")).hexdigest()
    flow["snapshot_actual"] = flow["archivos_proyecto"].copy()
    if adjunto:
        extension, contenido = adjunto
        flow["entrada"] = "audio" + extension
        guardar(root / "entrada" / flow["entrada"], contenido)
    if adjuntos_binarios:
        flow["adjuntos_input"] = {}
        for nombre_bin, datos_bin in adjuntos_binarios:
            guardar(root / "input" / nombre_bin, datos_bin)
            flow["adjuntos_input"][nombre_bin] = {
                "bytes": len(datos_bin),
                "sha256": hashlib.sha256(datos_bin).hexdigest(),
            }
    if es_postgres():
        from .almacen import repositorio_pg

        repositorio_pg.insertar_tarea(tid, mensaje, now, serializar(flow))
    else:
        with conexion() as db:
            db.execute("""INSERT INTO tasks (id,request,status,stage,plan,review,error,created,updated,flujo)
                          VALUES(?,?,'pendiente','En espera','[]','','',?,?,?)""",
                       (tid, mensaje, now, now, serializar(flow)))
    guardar_mensaje(tid, 1, "user", mensaje, now)
    actualizar(obtener(tid))
    return tid


def registrar(tid, etapa, rol, ruta, motivo, segundos, real, costo, error):
    if es_postgres():
        from .almacen import repositorio_pg

        return repositorio_pg.registrar_evento(tid, etapa, rol, ruta, motivo, segundos, real, costo, error)
    with conexion() as db:
        return db.execute("""INSERT INTO events(task_id,stage,model,duration,cost,status,detail,created,
              categoria,motivo,modelo_real,version,codigo) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
              (tid, etapa, ruta.clave, segundos, costo, "error" if error else "correcto",
               str(error) if error else "", time.time(), rol, motivo, real, ruta.version,
               error.codigo if error else "")).lastrowid


def evaluar(ids, veredicto):
    if es_postgres():
        from .almacen import repositorio_pg

        repositorio_pg.evaluar_eventos(ids, veredicto)
        return
    with conexion() as db:
        db.executemany("UPDATE events SET calidad=? WHERE id=?", [(veredicto, i) for i in ids])


def fallos_previos(tid, etapa):
    if es_postgres():
        from .almacen import repositorio_pg

        return repositorio_pg.fallos_previos(tid, etapa)
    with conexion() as db:
        return {fila["model"] for fila in db.execute(
            "SELECT DISTINCT model FROM events WHERE task_id=? AND stage=? AND status='error'",
            (tid, etapa))}


def guardar_captura(tid, etapa, perfil, digest, datos, real, costo, manifest=None):
    if es_postgres():
        from .almacen import repositorio_pg

        repositorio_pg.guardar_captura(tid, etapa, perfil, digest, serializar(datos), real, costo, manifest=manifest)
        return
    with conexion() as db:
        cols = {r["name"] for r in db.execute("PRAGMA table_info(captures)")}
        if "manifest" in cols:
            db.execute("""INSERT OR IGNORE INTO captures(task_id,stage,profile,input_sha256,payload,real,cost,manifest,created)
                          VALUES(?,?,?,?,?,?,?,?,?)""",
                       (tid, etapa, perfil, digest, serializar(datos), real, costo, serializar(manifest or {}), time.time()))
        else:
            db.execute("""INSERT OR IGNORE INTO captures(task_id,stage,profile,input_sha256,payload,real,cost,created)
                          VALUES(?,?,?,?,?,?,?,?)""",
                       (tid, etapa, perfil, digest, serializar(datos), real, costo, time.time()))


def captura(tid, etapa, perfil, digest):
    if es_postgres():
        from .almacen import repositorio_pg

        return repositorio_pg.obtener_captura(tid, etapa, perfil, digest)
    with conexion() as db:
        fila = db.execute("""SELECT c.*,e.status AS event_status FROM captures c
                             LEFT JOIN events e ON e.id=c.event_id
                             WHERE c.task_id=? AND c.stage=? AND c.profile=? AND c.input_sha256=?""",
                          (tid, etapa, perfil, digest)).fetchone()
    if not fila:
        return None
    salida = dict(fila)
    salida["datos"] = json.loads(salida.pop("payload"))
    if isinstance(salida.get("manifest"), str):
        salida["manifest"] = json.loads(salida["manifest"] or "{}")
    return salida


def vincular_captura(tid, etapa, perfil, digest, evento):
    if es_postgres():
        from .almacen import repositorio_pg

        repositorio_pg.vincular_captura(tid, etapa, perfil, digest, evento)
        return
    with conexion() as db:
        db.execute("""UPDATE captures SET event_id=? WHERE task_id=? AND stage=? AND profile=?
                      AND input_sha256=? AND event_id IS NULL""",
                   (evento, tid, etapa, perfil, digest))


def metricas(rol=None):
    if es_postgres():
        from .almacen import repositorio_pg

        return repositorio_pg.metricas(rol=rol)
    params = (rol,) if rol else ()
    with conexion() as db:
        filas = db.execute("""SELECT model,version,COUNT(*) intentos, SUM(status='error') errores,
            SUM(calidad='APROBADO') aprobados, SUM(calidad='RECHAZADO') rechazados,
            AVG(duration) duracion FROM events WHERE version!='' """ +
            (" AND categoria=? " if rol else "") + " GROUP BY model,version", params).fetchall()
    return {(r["model"], r["version"]): dict(r) for r in filas}


def actualizar_decisiones(proyecto, turno, criterios, origen_tid):
    if es_postgres():
        from .almacen import repositorio_pg

        repositorio_pg.actualizar_decisiones(proyecto, turno, criterios, origen_tid)
        return
    with conexion() as conn:
        conn.execute("UPDATE decisions SET sustituida_en=? WHERE proyecto=? AND sustituida_en IS NULL", (turno, proyecto))
        for i, criterio in enumerate(criterios):
            conn.execute("INSERT OR REPLACE INTO decisions(proyecto,clave,turno,valor,origen,sustituida_en) VALUES(?,?,?,?,?,NULL)",
                         (proyecto, f"criterio:{i}", turno, criterio, origen_tid))


if __name__ == "__main__":
    import sys
    from .almacen import sqlite_gcs_sync

    if "--migrar-fuera-onedrive" in sys.argv[1:]:
        raise SystemExit(sqlite_gcs_sync.main(["migrar-fuera-onedrive"]))
    raise SystemExit(sqlite_gcs_sync.main(sys.argv[1:]))
