"""Contrato único OR27Event (estilo AG-UI), bus local asyncio.Queue, batching de consola y replay por seq."""
import asyncio
import json
import threading
import time
from typing import AsyncIterator

from . import estado as db
from .almacen import es_postgres

TIPOS_EVENTO = frozenset({
    "RUN_STARTED",
    "RUN_FINISHED",
    "RUN_ERROR",
    "RUN_CANCELLED",
    "STEP_STARTED",
    "STEP_FINISHED",
    "STEP_ERROR",
    "MODEL_CALL_STARTED",
    "MODEL_CALL_CHUNK",
    "MODEL_CALL_FINISHED",
    "TEXT_MESSAGE_CONTENT",
    "SANDBOX_STATE",
    "CONSOLE_CHUNK",
    "STATE_DELTA",
    "GATE_REQUESTED",
    "GATE_RESOLVED",
    "DIAGNOSTIC_SIGNAL",
    "COST_UPDATED",
    "ARTIFACT_READ_RECEIPT",
    "REASONING_ANOMALY_SIGNAL",
})


def construir_manifiesto_llamada(
    *,
    modelo_solicitado: str,
    modelo_resuelto: str,
    ruta_cli: str,
    version_cli: str,
    input_sha256: str,
    context_sha256: str = "",
    parametros_aceptados: dict | None = None,
    parametros_degradados: list[str] | None = None,
    procedencia: str = "orquestador",
    prompt_meta: dict | None = None,
    usage: dict | None = None,
) -> dict:
    salida = {
        "model_requested": modelo_solicitado,
        "model_resolved": modelo_resuelto,
        "route_cli": ruta_cli,
        "cli_version": version_cli,
        "input_sha256": input_sha256,
        "context_sha256": context_sha256,
        "accepted_params": parametros_aceptados or {},
        "degraded_params": parametros_degradados or [],
        "provenance": procedencia,
    }
    if isinstance(usage, dict) and usage:
        salida["usage"] = dict(usage)
    if isinstance(prompt_meta, dict):
        salida.update(prompt_meta)
    return salida


_SQLITE_EVENT_LOG_LISTO: set[str] = set()
_SQLITE_DDL_LOCK = threading.Lock()


def asegurar_tabla_sqlite(*, forzar: bool = False) -> None:
    if es_postgres():
        return
    clave_db = str(db.DB.resolve())
    if not forzar and clave_db in _SQLITE_EVENT_LOG_LISTO and db.DB.is_file():
        return
    with _SQLITE_DDL_LOCK:
        if not forzar and clave_db in _SQLITE_EVENT_LOG_LISTO and db.DB.is_file():
            return
        from . import cumplimiento

        with db.conexion() as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS event_log (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL,
                    turno INTEGER NOT NULL DEFAULT 1,
                    event_type TEXT NOT NULL,
                    trace_id TEXT NOT NULL DEFAULT '',
                    parent_event_id INTEGER,
                    actor TEXT NOT NULL DEFAULT '',
                    payload TEXT NOT NULL DEFAULT '{}',
                    prev_hash TEXT NOT NULL DEFAULT '',
                    entry_hash TEXT NOT NULL DEFAULT '',
                    orden_tarea INTEGER NOT NULL DEFAULT 0,
                    created REAL NOT NULL
                )"""
            )
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(event_log)").fetchall()}
            if "prev_hash" not in cols:
                conn.execute("ALTER TABLE event_log ADD COLUMN prev_hash TEXT NOT NULL DEFAULT ''")
            if "entry_hash" not in cols:
                conn.execute("ALTER TABLE event_log ADD COLUMN entry_hash TEXT NOT NULL DEFAULT ''")
            if "orden_tarea" not in cols:
                conn.execute("ALTER TABLE event_log ADD COLUMN orden_tarea INTEGER NOT NULL DEFAULT 0")
            conn.execute("CREATE INDEX IF NOT EXISTS event_log_task_seq ON event_log(task_id, seq)")

            # I15-1.1: Resellar de una sola vez filas históricas sin HMAC antes de activar los triggers append-only
            pend_hist = conn.execute(
                "SELECT DISTINCT task_id FROM event_log WHERE entry_hash = '' OR orden_tarea = 0"
            ).fetchall()
            if pend_hist:
                conn.execute("DROP TRIGGER IF EXISTS event_log_no_update")
                for row_t in pend_hist:
                    tid_h = str(row_t["task_id"])
                    filas_h = conn.execute(
                        "SELECT seq, task_id, turno, event_type, actor, payload, created FROM event_log WHERE task_id = ? ORDER BY seq ASC",
                        (tid_h,),
                    ).fetchall()
                    prev_h = cumplimiento.HASH_GENESIS
                    ultimo_seq_h = 0
                    for idx_h, fh in enumerate(filas_h, 1):
                        seq_h = int(fh["seq"])
                        canon_h = cumplimiento.payload_canonico_json(fh["payload"])
                        eh = cumplimiento.calcular_hash_evento_auditoria(
                            task_id=tid_h,
                            turno=int(fh["turno"] or 1),
                            event_type=str(fh["event_type"]),
                            actor=str(fh["actor"] or ""),
                            payload_canonico=canon_h,
                            prev_hash=prev_h,
                            created=float(fh["created"]),
                            orden_tarea=idx_h,
                            seq=seq_h,
                        )
                        conn.execute(
                            "UPDATE event_log SET prev_hash = ?, entry_hash = ?, orden_tarea = ? WHERE seq = ?",
                            (prev_h, eh, idx_h, seq_h),
                        )
                        prev_h = eh
                        ultimo_seq_h = seq_h
                    if ultimo_seq_h > 0:
                        cumplimiento.registrar_ancla_externa_event_log(
                            tid_h, last_seq=ultimo_seq_h, count=len(filas_h), tip_hash=prev_h
                        )

            # Triggers de inmutabilidad append-only contra UPDATE/DELETE en event_log
            conn.execute(
                """CREATE TRIGGER IF NOT EXISTS event_log_no_update
                   BEFORE UPDATE ON event_log
                   BEGIN
                       SELECT RAISE(ABORT, 'event_log es append-only inmutable');
                   END"""
            )
            conn.execute(
                """CREATE TRIGGER IF NOT EXISTS event_log_no_delete
                   BEFORE DELETE ON event_log
                   BEGIN
                       SELECT RAISE(ABORT, 'event_log es append-only inmutable');
                   END"""
            )
        _SQLITE_EVENT_LOG_LISTO.add(clave_db)


def _sanitizar_valor_evento_dlp(valor):
    from . import seguridad_llm

    if isinstance(valor, str):
        return seguridad_llm.redactar_pii_y_secretos_l1(valor, redactar_emails=True)["texto"]
    if isinstance(valor, dict):
        return {str(k): _sanitizar_valor_evento_dlp(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_sanitizar_valor_evento_dlp(v) for v in valor]
    return valor


class BusEventos:
    def __init__(self, batch_seconds: float = 0.5, batch_bytes: int = 4096):
        self.batch_seconds = batch_seconds
        self.batch_bytes = batch_bytes
        self._lock = threading.RLock()
        self._subs: dict[str, list[tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = {}
        self._buffers: dict[tuple[str, int, str, str], dict] = {}
        self._timers: dict[tuple[str, int, str, str], threading.Timer] = {}

    def _persistir(self, evento: dict) -> dict:
        import sqlite3
        from . import cumplimiento

        payload_obj = _sanitizar_valor_evento_dlp(evento.get("payload", {}))
        payload_canon = cumplimiento.payload_canonico_json(payload_obj)
        created = round(float(evento.get("created") or time.time()), 6)
        tid = evento["task_id"]
        turno_ev = int(evento.get("turno", 1))
        actor_ev = evento.get("actor", "")

        with self._lock:
            if es_postgres():
                from .almacen import postgres

                postgres.drenar_spool()
                try:
                    with postgres.conexion_pg() as conn:
                        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (tid,))
                        next_row = conn.execute(
                            "SELECT nextval(pg_get_serial_sequence('orquestador.event_log', 'seq')) AS next_seq"
                        ).fetchone()
                        seq = int((next_row or {}).get("next_seq") or 0)
                        stats_row = conn.execute(
                            """SELECT COUNT(*) AS n,
                                      (SELECT entry_hash FROM orquestador.event_log
                                       WHERE task_id = %s AND entry_hash <> ''
                                       ORDER BY seq DESC LIMIT 1) AS tip
                               FROM orquestador.event_log
                               WHERE task_id = %s AND entry_hash <> ''""",
                            (tid, tid),
                        ).fetchone()
                        orden_ev = int((stats_row or {}).get("n") or 0) + 1
                        prev_hash = str((stats_row or {}).get("tip") or "") or cumplimiento.HASH_GENESIS
                        entry_hash = cumplimiento.calcular_hash_evento_auditoria(
                            task_id=tid,
                            turno=turno_ev,
                            event_type=evento["event_type"],
                            actor=actor_ev,
                            payload_canonico=payload_canon,
                            prev_hash=prev_hash,
                            created=created,
                            orden_tarea=orden_ev,
                            seq=seq if seq > 0 else None,
                        )
                        fila = conn.execute(
                            """INSERT INTO orquestador.event_log
                               (seq, task_id, turno, event_type, trace_id, parent_event_id, actor, payload, prev_hash, entry_hash, created)
                               VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s)
                               RETURNING seq""",
                            (
                                seq,
                                tid,
                                turno_ev,
                                evento["event_type"],
                                evento.get("trace_id", ""),
                                evento.get("parent_event_id"),
                                actor_ev,
                                payload_canon,
                                prev_hash,
                                entry_hash,
                                created,
                            ),
                        ).fetchone()
                        seq = int(fila["seq"])
                        cumplimiento.registrar_ancla_externa_event_log(
                            tid, last_seq=seq, count=orden_ev, tip_hash=entry_hash
                        )
                except Exception:
                    prev_hash = ""
                    entry_hash = ""
                    postgres.guardar_en_spool({**evento, "payload": payload_obj, "created": created})
                    seq = -int(created * 1000000)
            else:
                asegurar_tabla_sqlite()
                conn_imm = sqlite3.connect(db.DB, timeout=30, isolation_level=None)
                conn_imm.row_factory = sqlite3.Row
                try:
                    conn_imm.execute("PRAGMA busy_timeout = 30000")
                    conn_imm.execute("BEGIN IMMEDIATE")
                    prev_row = conn_imm.execute(
                        "SELECT seq, entry_hash, orden_tarea FROM event_log WHERE task_id = ? AND entry_hash <> '' ORDER BY seq DESC LIMIT 1",
                        (tid,),
                    ).fetchone()
                    if prev_row is not None and int(prev_row["orden_tarea"] or 0) > 0:
                        orden_ev = int(prev_row["orden_tarea"]) + 1
                        prev_hash = str(prev_row["entry_hash"])
                    elif prev_row is not None:
                        n_row = conn_imm.execute(
                            "SELECT COUNT(*) AS n FROM event_log WHERE task_id = ? AND entry_hash <> ''",
                            (tid,),
                        ).fetchone()
                        orden_ev = int(n_row["n"] or 0) + 1
                        prev_hash = str(prev_row["entry_hash"])
                    else:
                        orden_ev = 1
                        prev_hash = cumplimiento.HASH_GENESIS

                    seq_row = conn_imm.execute(
                        "SELECT COALESCE((SELECT seq FROM sqlite_sequence WHERE name = 'event_log'), 0) AS s, COALESCE((SELECT MAX(seq) FROM event_log), 0) AS m"
                    ).fetchone()
                    seq = max(int(seq_row["s"] or 0), int(seq_row["m"] or 0)) + 1
                    entry_hash = cumplimiento.calcular_hash_evento_auditoria(
                        task_id=tid,
                        turno=turno_ev,
                        event_type=evento["event_type"],
                        actor=actor_ev,
                        payload_canonico=payload_canon,
                        prev_hash=prev_hash,
                        created=created,
                        orden_tarea=orden_ev,
                        seq=seq,
                    )
                    conn_imm.execute(
                        """INSERT INTO event_log
                           (seq, task_id, turno, event_type, trace_id, parent_event_id, actor, payload, prev_hash, entry_hash, orden_tarea, created)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            seq,
                            tid,
                            turno_ev,
                            evento["event_type"],
                            evento.get("trace_id", ""),
                            evento.get("parent_event_id"),
                            actor_ev,
                            payload_canon,
                            prev_hash,
                            entry_hash,
                            orden_ev,
                            created,
                        ),
                    )
                    conn_imm.execute("COMMIT")
                    cumplimiento.registrar_ancla_externa_event_log(
                        tid, last_seq=seq, count=orden_ev, tip_hash=entry_hash
                    )
                except Exception:
                    try:
                        conn_imm.execute("ROLLBACK")
                    except Exception:
                        pass
                    raise
                finally:
                    conn_imm.close()
        guardado = {
            "seq": seq,
            "task_id": tid,
            "turno": turno_ev,
            "event_type": evento["event_type"],
            "trace_id": evento.get("trace_id", ""),
            "parent_event_id": evento.get("parent_event_id"),
            "actor": actor_ev,
            "payload": payload_obj,
            "prev_hash": prev_hash,
            "entry_hash": entry_hash,
            "created": created,
        }
        self._notificar(guardado)
        return guardado

    def _notificar(self, guardado: dict) -> None:
        with self._lock:
            destinos = list(self._subs.get(guardado["task_id"], ()))
        for loop, cola in destinos:
            try:
                loop.call_soon_threadsafe(cola.put_nowait, guardado)
            except RuntimeError:
                pass

    def emitir(
        self,
        task_id: str,
        event_type: str,
        payload: dict | None = None,
        *,
        turno: int = 1,
        actor: str = "OR27",
        trace_id: str = "",
        parent_event_id: int | None = None,
    ) -> dict:
        if event_type not in TIPOS_EVENTO:
            raise ValueError(f"Tipo de evento OR27 inválido: {event_type!r}")
        if event_type != "CONSOLE_CHUNK":
            self.flush_consola(task_id)
        return self._persistir({
            "task_id": task_id,
            "turno": turno,
            "event_type": event_type,
            "trace_id": trace_id,
            "parent_event_id": parent_event_id,
            "actor": actor,
            "payload": payload or {},
            "created": time.time(),
        })

    def emitir_consola(
        self,
        task_id: str,
        texto: str,
        *,
        canal: str = "stdout",
        turno: int = 1,
        actor: str = "sandbox",
        trace_id: str = "",
    ) -> dict | None:
        if not texto:
            return None
        from . import seguridad_llm

        texto = seguridad_llm.redactar_pii_y_secretos_l1(texto, redactar_emails=True)["texto"]
        clave = (task_id, turno, actor, canal)
        with self._lock:
            buf = self._buffers.get(clave)
            if buf is None:
                buf = {"chunks": [], "bytes": 0, "trace_id": trace_id}
                self._buffers[clave] = buf
            buf["chunks"].append(texto)
            buf["bytes"] += len(texto.encode("utf-8"))
            if buf["bytes"] >= self.batch_bytes:
                return self._flush_clave(clave)
            if clave not in self._timers:
                timer = threading.Timer(self.batch_seconds, self._flush_clave_seguro, args=(clave,))
                timer.daemon = True
                self._timers[clave] = timer
                timer.start()
            return None

    def _flush_clave_seguro(self, clave) -> None:
        with self._lock:
            self._flush_clave(clave)

    def _flush_clave(self, clave) -> dict | None:
        timer = self._timers.pop(clave, None)
        if timer is not None:
            timer.cancel()
        buf = self._buffers.pop(clave, None)
        if not buf or not buf["chunks"]:
            return None
        task_id, turno, actor, canal = clave
        unido = "".join(buf["chunks"])
        return self._persistir({
            "task_id": task_id,
            "turno": turno,
            "event_type": "CONSOLE_CHUNK",
            "trace_id": buf["trace_id"],
            "parent_event_id": None,
            "actor": actor,
            "payload": {"stream": canal, "text": unido, "bytes": buf["bytes"]},
            "created": time.time(),
        })

    def flush_consola(self, task_id: str | None = None) -> list[dict]:
        emitidos = []
        with self._lock:
            claves = [c for c in list(self._buffers) if task_id is None or c[0] == task_id]
            for clave in claves:
                ev = self._flush_clave(clave)
                if ev is not None:
                    emitidos.append(ev)
        return emitidos

    def historial(self, task_id: str, desde_seq: int = 0, limite: int = 1000) -> list[dict]:
        self.flush_consola(task_id)
        if es_postgres():
            from .almacen import postgres

            postgres.drenar_spool()
            with postgres.conexion_pg() as conn:
                filas = conn.execute(
                    """SELECT seq, task_id, turno, event_type, trace_id, parent_event_id, actor, payload, created
                       FROM orquestador.event_log
                       WHERE task_id = %s AND seq > %s
                       ORDER BY seq ASC
                       LIMIT %s""",
                    (task_id, desde_seq, limite),
                ).fetchall()
                return [
                    {
                        **dict(f),
                        "payload": f["payload"] if isinstance(f["payload"], dict) else json.loads(f["payload"]),
                    }
                    for f in filas
                ]
        asegurar_tabla_sqlite()
        with db.conexion() as conn:
            filas = conn.execute(
                """SELECT seq, task_id, turno, event_type, trace_id, parent_event_id, actor, payload, created
                   FROM event_log
                   WHERE task_id = ? AND seq > ?
                   ORDER BY seq ASC
                   LIMIT ?""",
                (task_id, desde_seq, limite),
            ).fetchall()
        return [{**dict(f), "payload": json.loads(f["payload"] or "{}")} for f in filas]

    async def suscribir_con_replay(self, task_id: str, desde_seq: int = 0) -> AsyncIterator[dict]:
        """Protocolo subscribe-before-replay: cero eventos perdidos ni duplicados al reconectar SSE."""
        loop = asyncio.get_running_loop()
        cola: asyncio.Queue = asyncio.Queue()
        with self._lock:
            self._subs.setdefault(task_id, []).append((loop, cola))
        ultimo_seq = desde_seq
        try:
            previos = self.historial(task_id, desde_seq=desde_seq)
            for ev in previos:
                if ev["seq"] > ultimo_seq:
                    ultimo_seq = ev["seq"]
                    yield ev
            while True:
                ev = await cola.get()
                if ev["seq"] > 0 and ev["seq"] <= ultimo_seq:
                    continue
                if ev["seq"] > 0:
                    ultimo_seq = ev["seq"]
                yield ev
        finally:
            with self._lock:
                lista = self._subs.get(task_id, [])
                if (loop, cola) in lista:
                    lista.remove((loop, cola))
                if not lista:
                    self._subs.pop(task_id, None)


BUS = BusEventos()
