"""Cola durable de trabajos con leases, heartbeats, reintentos con backoff, idempotencia y cancelación real."""
from contextlib import contextmanager
import json
import logging
import threading
import time
import uuid

from . import estado as db
from . import eventos
from .almacen import es_postgres


class TrabajoCancelado(Exception):
    pass


_DESPACHADOR_ACTIVO = None
_DESPACHADOR_LOCK = threading.Lock()
_CTX_JOB = threading.local()


@contextmanager
def contexto_job_activo(
    job_id: str,
    *,
    attempt: int = 1,
    max_attempts: int = 3,
    lease_perdido_event: threading.Event | None = None,
):
    previo = getattr(_CTX_JOB, "actual", None)
    _CTX_JOB.actual = {
        "job_id": (job_id or "").strip(),
        "attempt": int(attempt or 1),
        "max_attempts": int(max_attempts or 3),
        "lease_perdido": lease_perdido_event,
    }
    try:
        yield _CTX_JOB.actual
    finally:
        _CTX_JOB.actual = previo


def obtener_job_activo() -> str:
    ctx = getattr(_CTX_JOB, "actual", None) or {}
    return str(ctx.get("job_id") or "")


def lease_perdido_job_activo() -> bool:
    ctx = getattr(_CTX_JOB, "actual", None) or {}
    ev = ctx.get("lease_perdido")
    return bool(ev is not None and ev.is_set())


def intentos_restantes_job_activo() -> int:
    ctx = getattr(_CTX_JOB, "actual", None) or {}
    if not ctx.get("job_id"):
        return 0
    return max(0, int(ctx.get("max_attempts", 0)) - int(ctx.get("attempt", 0)))


def despachador_activo():
    with _DESPACHADOR_LOCK:
        return _DESPACHADOR_ACTIVO


def asegurar_tabla_sqlite() -> None:
    if es_postgres():
        return
    with db.conexion() as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                task_id TEXT NOT NULL,
                turno INTEGER NOT NULL DEFAULT 1,
                kind TEXT NOT NULL DEFAULT 'ejecutar_tarea',
                status TEXT NOT NULL,
                worker_id TEXT NOT NULL DEFAULT '',
                attempt INTEGER NOT NULL DEFAULT 0,
                max_attempts INTEGER NOT NULL DEFAULT 3,
                available_at REAL NOT NULL,
                lease_until REAL,
                heartbeat_at REAL,
                cancel_requested INTEGER NOT NULL DEFAULT 0,
                idempotency_key TEXT UNIQUE,
                last_error TEXT NOT NULL DEFAULT '',
                payload TEXT NOT NULL DEFAULT '{}',
                created REAL NOT NULL,
                updated REAL NOT NULL
            )"""
        )
        conn.execute("CREATE INDEX IF NOT EXISTS jobs_claim_idx ON jobs(status, available_at, lease_until)")
        conn.execute("CREATE INDEX IF NOT EXISTS jobs_task_idx ON jobs(task_id, created DESC)")


def _normalizar_job(fila) -> dict:
    d = dict(fila)
    d["cancel_requested"] = bool(d.get("cancel_requested"))
    if isinstance(d.get("payload"), str):
        d["payload"] = json.loads(d["payload"] or "{}")
    return d


def encolar_trabajo(
    task_id: str,
    *,
    turno: int = 1,
    kind: str = "ejecutar_tarea",
    payload: dict | None = None,
    idempotency_key: str | None = None,
    max_attempts: int = 3,
) -> dict:
    now = time.time()
    jid = "job-" + uuid.uuid4().hex[:16]
    payload_json = json.dumps(payload or {}, ensure_ascii=False)
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            if idempotency_key:
                existente = conn.execute(
                    "SELECT * FROM orquestador.jobs WHERE idempotency_key = %s",
                    (idempotency_key,),
                ).fetchone()
                if existente:
                    return _normalizar_job(existente)
            fila = conn.execute(
                """INSERT INTO orquestador.jobs
                   (id, task_id, turno, kind, status, attempt, max_attempts, available_at,
                    idempotency_key, payload, created, updated)
                   VALUES (%s, %s, %s, %s, 'queued', 0, %s, %s, %s, %s::jsonb, %s, %s)
                   RETURNING *""",
                (jid, task_id, turno, kind, max_attempts, now, idempotency_key, payload_json, now, now),
            ).fetchone()
            return _normalizar_job(fila)

    asegurar_tabla_sqlite()
    with db.conexion() as conn:
        if idempotency_key:
            existente = conn.execute("SELECT * FROM jobs WHERE idempotency_key = ?", (idempotency_key,)).fetchone()
            if existente:
                return _normalizar_job(existente)
        conn.execute(
            """INSERT INTO jobs
               (id, task_id, turno, kind, status, attempt, max_attempts, available_at,
                idempotency_key, payload, created, updated)
               VALUES (?, ?, ?, ?, 'queued', 0, ?, ?, ?, ?, ?, ?)""",
            (jid, task_id, turno, kind, max_attempts, now, idempotency_key, payload_json, now, now),
        )
        fila = conn.execute("SELECT * FROM jobs WHERE id = ?", (jid,)).fetchone()
    return _normalizar_job(fila)


def reclamar_siguiente(worker_id: str, lease_seconds: float = 60.0) -> dict | None:
    now = time.time()
    lease_until = now + lease_seconds
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            conn.execute(
                """UPDATE orquestador.jobs
                   SET status = 'dead_letter', updated = %s,
                       last_error = CASE WHEN last_error = '' THEN 'Lease expirado tras agotar intentos.' ELSE last_error END
                   WHERE status = 'leased' AND lease_until <= %s AND attempt >= max_attempts""",
                (now, now),
            )
            fila = conn.execute(
                """WITH candidato AS (
                       SELECT id FROM orquestador.jobs
                       WHERE (status = 'queued' AND available_at <= %s AND NOT cancel_requested)
                          OR (status = 'leased' AND lease_until <= %s AND attempt < max_attempts AND NOT cancel_requested)
                       ORDER BY created ASC
                       LIMIT 1
                       FOR UPDATE SKIP LOCKED
                   )
                   UPDATE orquestador.jobs j
                   SET status = 'leased',
                       worker_id = %s,
                       attempt = j.attempt + 1,
                       lease_until = %s,
                       heartbeat_at = %s,
                       updated = %s
                   FROM candidato
                   WHERE j.id = candidato.id
                   RETURNING j.*""",
                (now, now, worker_id, lease_until, now, now),
            ).fetchone()
            return _normalizar_job(fila) if fila else None

    asegurar_tabla_sqlite()
    with db.conexion() as conn:
        conn.execute(
            """UPDATE jobs
               SET status = 'dead_letter', updated = ?,
                   last_error = CASE WHEN last_error = '' THEN 'Lease expirado tras agotar intentos.' ELSE last_error END
               WHERE status = 'leased' AND lease_until <= ? AND attempt >= max_attempts""",
            (now, now),
        )
        cand = conn.execute(
            """SELECT id FROM jobs
               WHERE (status = 'queued' AND available_at <= ? AND cancel_requested = 0)
                  OR (status = 'leased' AND lease_until <= ? AND attempt < max_attempts AND cancel_requested = 0)
               ORDER BY created ASC LIMIT 1""",
            (now, now),
        ).fetchone()
        if not cand:
            return None
        cur = conn.execute(
            """UPDATE jobs
               SET status = 'leased', worker_id = ?, attempt = attempt + 1,
                   lease_until = ?, heartbeat_at = ?, updated = ?
               WHERE id = ? AND ((status = 'queued' AND available_at <= ?) OR (status = 'leased' AND lease_until <= ?))""",
            (worker_id, lease_until, now, now, cand["id"], now, now),
        )
        if cur.rowcount != 1:
            return None
        fila = conn.execute("SELECT * FROM jobs WHERE id = ?", (cand["id"],)).fetchone()
    return _normalizar_job(fila)


def latido(job_id: str, worker_id: str, lease_seconds: float = 60.0) -> dict:
    """Extiende el lease y devuelve {'activo': bool, 'cancel_requested': bool}."""
    now = time.time()
    nuevo_lease = now + lease_seconds
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            fila = conn.execute(
                """UPDATE orquestador.jobs
                   SET lease_until = %s, heartbeat_at = %s, updated = %s
                   WHERE id = %s AND worker_id = %s AND status = 'leased'
                   RETURNING cancel_requested""",
                (nuevo_lease, now, now, job_id, worker_id),
            ).fetchone()
            if not fila:
                return {"activo": False, "cancel_requested": False}
            return {"activo": True, "cancel_requested": bool(fila["cancel_requested"])}

    asegurar_tabla_sqlite()
    with db.conexion() as conn:
        cur = conn.execute(
            """UPDATE jobs SET lease_until = ?, heartbeat_at = ?, updated = ?
               WHERE id = ? AND worker_id = ? AND status = 'leased'""",
            (nuevo_lease, now, now, job_id, worker_id),
        )
        if cur.rowcount != 1:
            return {"activo": False, "cancel_requested": False}
        fila = conn.execute("SELECT cancel_requested FROM jobs WHERE id = ?", (job_id,)).fetchone()
    return {"activo": True, "cancel_requested": bool(fila["cancel_requested"])}


def solicitar_cancelacion(task_id: str) -> int:
    now = time.time()
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            cur1 = conn.execute(
                """UPDATE orquestador.jobs
                   SET status = 'cancelled', cancel_requested = TRUE, updated = %s
                   WHERE task_id = %s AND status = 'queued'""",
                (now, task_id),
            )
            cur2 = conn.execute(
                """UPDATE orquestador.jobs
                   SET cancel_requested = TRUE, updated = %s
                   WHERE task_id = %s AND status = 'leased'""",
                (now, task_id),
            )
            afectados = cur1.rowcount + cur2.rowcount
    else:
        asegurar_tabla_sqlite()
        with db.conexion() as conn:
            cur1 = conn.execute(
                "UPDATE jobs SET status = 'cancelled', cancel_requested = 1, updated = ? WHERE task_id = ? AND status = 'queued'",
                (now, task_id),
            )
            cur2 = conn.execute(
                "UPDATE jobs SET cancel_requested = 1, updated = ? WHERE task_id = ? AND status = 'leased'",
                (now, task_id),
            )
            afectados = cur1.rowcount + cur2.rowcount
    if afectados:
        eventos.BUS.emitir(task_id, "RUN_CANCELLED", {"motivo": "Cancelación solicitada por el usuario."})
    return afectados


def tiene_trabajo_en_vuelo(task_id: str) -> bool:
    """Indica si existe un worker activo con lease vigente sobre `task_id` (incluso con `cancel_requested=1`) (B1)."""
    ahora = time.time()
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            fila = conn.execute(
                """SELECT 1 AS ok FROM orquestador.jobs
                   WHERE task_id = %s AND status = 'leased' AND lease_until IS NOT NULL AND lease_until > %s
                   LIMIT 1""",
                (task_id, ahora),
            ).fetchone()
            return fila is not None
    asegurar_tabla_sqlite()
    with db.conexion() as conn:
        fila = conn.execute(
            """SELECT 1 AS ok FROM jobs
               WHERE task_id = ? AND status = 'leased' AND lease_until IS NOT NULL AND lease_until > ?
               LIMIT 1""",
            (task_id, ahora),
        ).fetchone()
    return fila is not None


def tiene_trabajo_posterior_activo(task_id: str, job_id_actual: str) -> bool:
    """Comprueba si otro job posterior ya fue encolado o reclamado para `task_id`, impidiendo que un worker viejo pise el estado (B1)."""
    jid = (job_id_actual or "").strip()
    if not jid:
        return False
    ahora = time.time()
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            fila = conn.execute(
                """SELECT 1 AS ok FROM orquestador.jobs
                   WHERE task_id = %s AND id <> %s
                     AND ((status = 'queued' AND NOT cancel_requested)
                          OR (status = 'leased' AND lease_until > %s AND NOT cancel_requested))
                   LIMIT 1""",
                (task_id, jid, ahora),
            ).fetchone()
            return fila is not None
    asegurar_tabla_sqlite()
    with db.conexion() as conn:
        fila = conn.execute(
            """SELECT 1 AS ok FROM jobs
               WHERE task_id = ? AND id <> ?
                 AND ((status = 'queued' AND cancel_requested = 0)
                      OR (status = 'leased' AND lease_until > ? AND cancel_requested = 0))
               LIMIT 1""",
            (task_id, jid, ahora),
        ).fetchone()
    return fila is not None


def cancelacion_solicitada(task_id: str, *, job_id: str = "") -> bool:
    """Verifica cancelación vinculada al `job_id` activo (o pérdida de lease por fencing), permitiendo Cancelar -> Reanudar limpio (U-2.4 · B1/B8)."""
    if lease_perdido_job_activo():
        raise db.ConflictoEstado(task_id)
    jid = (job_id or obtener_job_activo() or "").strip()
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            if jid:
                fila = conn.execute(
                    "SELECT cancel_requested FROM orquestador.jobs WHERE id = %s",
                    (jid,),
                ).fetchone()
                return bool(fila and fila["cancel_requested"])
            fila = conn.execute(
                """SELECT cancel_requested FROM orquestador.jobs
                   WHERE task_id = %s
                   ORDER BY created DESC
                   LIMIT 1""",
                (task_id,),
            ).fetchone()
            return bool(fila and fila["cancel_requested"])
    asegurar_tabla_sqlite()
    with db.conexion() as conn:
        if jid:
            fila = conn.execute("SELECT cancel_requested FROM jobs WHERE id = ?", (jid,)).fetchone()
            return bool(fila and fila["cancel_requested"])
        fila = conn.execute(
            """SELECT cancel_requested FROM jobs
               WHERE task_id = ?
               ORDER BY created DESC, rowid DESC
               LIMIT 1""",
            (task_id,),
        ).fetchone()
    return bool(fila and fila["cancel_requested"])


def completar_trabajo(job_id: str, worker_id: str) -> None:
    now = time.time()
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            conn.execute(
                """UPDATE orquestador.jobs
                   SET status = CASE WHEN cancel_requested THEN 'cancelled' ELSE 'succeeded' END,
                       lease_until = NULL, updated = %s
                   WHERE id = %s AND worker_id = %s""",
                (now, job_id, worker_id),
            )
        return
    asegurar_tabla_sqlite()
    with db.conexion() as conn:
        conn.execute(
            """UPDATE jobs
               SET status = CASE WHEN cancel_requested = 1 THEN 'cancelled' ELSE 'succeeded' END,
                   lease_until = NULL, updated = ?
               WHERE id = ? AND worker_id = ?""",
            (now, job_id, worker_id),
        )


def fallar_trabajo(job_id: str, worker_id: str, error_msg: str, base_backoff: float = 2.0) -> str:
    now = time.time()
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            fila = conn.execute("SELECT attempt, max_attempts, cancel_requested FROM orquestador.jobs WHERE id = %s", (job_id,)).fetchone()
            if not fila:
                return "desconocido"
            if fila["cancel_requested"]:
                nuevo_estado, prox = "cancelled", now
            elif fila["attempt"] < fila["max_attempts"]:
                nuevo_estado = "queued"
                prox = now + base_backoff * (2 ** max(0, fila["attempt"] - 1))
            else:
                nuevo_estado, prox = "dead_letter", now
            conn.execute(
                """UPDATE orquestador.jobs
                   SET status = %s, available_at = %s, lease_until = NULL, last_error = %s, updated = %s
                   WHERE id = %s AND worker_id = %s""",
                (nuevo_estado, prox, error_msg[:1500], now, job_id, worker_id),
            )
            return nuevo_estado

    asegurar_tabla_sqlite()
    with db.conexion() as conn:
        fila = conn.execute("SELECT attempt, max_attempts, cancel_requested FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not fila:
            return "desconocido"
        if fila["cancel_requested"]:
            nuevo_estado, prox = "cancelled", now
        elif fila["attempt"] < fila["max_attempts"]:
            nuevo_estado = "queued"
            prox = now + base_backoff * (2 ** max(0, fila["attempt"] - 1))
        else:
            nuevo_estado, prox = "dead_letter", now
        conn.execute(
            """UPDATE jobs
               SET status = ?, available_at = ?, lease_until = NULL, last_error = ?, updated = ?
               WHERE id = ? AND worker_id = ?""",
            (nuevo_estado, prox, error_msg[:1500], now, job_id, worker_id),
        )
    return nuevo_estado


class DespachadorDurable:
    """Ejecutor en segundo plano respaldado por la tabla jobs con leases y heartbeats automáticos."""

    def __init__(self, handler, workers: int = 2, lease_seconds: float = 90.0, poll_seconds: float = 0.25):
        self.handler = handler
        self.workers = workers
        self.lease_seconds = lease_seconds
        self.poll_seconds = poll_seconds
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._threads: list[threading.Thread] = []

    def iniciar(self) -> None:
        global _DESPACHADOR_ACTIVO
        asegurar_tabla_sqlite()
        self._stop.clear()
        with _DESPACHADOR_LOCK:
            _DESPACHADOR_ACTIVO = self
        for idx in range(self.workers):
            wid = f"or27-worker-{idx + 1}-{uuid.uuid4().hex[:6]}"
            hilo = threading.Thread(target=self._bucle, args=(wid,), name=wid, daemon=True)
            hilo.start()
            self._threads.append(hilo)

    def despertar(self) -> None:
        self._wake.set()

    def detener(self, timeout: float = 5.0) -> None:
        global _DESPACHADOR_ACTIVO
        self._stop.set()
        self._wake.set()
        with _DESPACHADOR_LOCK:
            if _DESPACHADOR_ACTIVO is self:
                _DESPACHADOR_ACTIVO = None
        for hilo in self._threads:
            hilo.join(timeout=timeout)
        self._threads.clear()

    def _bucle(self, worker_id: str) -> None:
        while not self._stop.is_set():
            try:
                job = reclamar_siguiente(worker_id, lease_seconds=self.lease_seconds)
            except Exception as exc:
                logging.warning("Error reclamando trabajo durable (%s): %s", worker_id, exc)
                self._wake.wait(timeout=1.0)
                continue
            if job is None:
                self._wake.clear()
                self._wake.wait(timeout=self.poll_seconds)
                continue
            fin_hb = threading.Event()
            lease_perdido = threading.Event()
            hb = threading.Thread(
                target=self._bucle_latido,
                args=(job["id"], worker_id, fin_hb, lease_perdido),
                daemon=True,
            )
            hb.start()
            try:
                eventos.BUS.emitir(
                    job["task_id"],
                    "RUN_STARTED",
                    {"job_id": job["id"], "attempt": job["attempt"], "worker_id": worker_id, "kind": job.get("kind", "ejecutar_tarea")},
                    turno=job["turno"],
                )
                with contexto_job_activo(
                    job["id"],
                    attempt=int(job.get("attempt") or 1),
                    max_attempts=int(job.get("max_attempts") or 3),
                    lease_perdido_event=lease_perdido,
                ):
                    if job.get("kind") == "ejecutar_corrida_empresa":
                        from . import empresas_gemelas

                        payload_emp = job.get("payload") or {}
                        empresas_gemelas.ejecutar_flujo_corrida(
                            str(payload_emp["corrida_id"]),
                            reanudando_ceo=bool(payload_emp.get("reanudando_ceo")),
                        )
                    else:
                        self.handler(job["task_id"])
                if not lease_perdido.is_set():
                    completar_trabajo(job["id"], worker_id)
                    eventos.BUS.emitir(
                        job["task_id"],
                        "RUN_FINISHED",
                        {"job_id": job["id"], "attempt": job["attempt"]},
                        turno=job["turno"],
                    )
            except TrabajoCancelado:
                try:
                    completar_trabajo(job["id"], worker_id)
                except Exception:
                    logging.exception("Error cerrando job cancelado %s", job["id"])
            except Exception as exc:
                # B8: Blindar el manejador de fallo para que una excepción secundaria de almacenamiento jamás mate al worker
                try:
                    estado_final = fallar_trabajo(job["id"], worker_id, str(exc))
                except Exception:
                    logging.exception("Error secundario registrando fallo en job %s", job["id"])
                    estado_final = "error_persistencia"
                if job.get("kind") == "ejecutar_corrida_empresa" and estado_final == "dead_letter":
                    try:
                        from . import empresas_gemelas

                        cid_err = str((job.get("payload") or {}).get("corrida_id") or "")
                        if cid_err:
                            empresas_gemelas.marcar_corrida_fallida(cid_err, str(exc))
                    except Exception:
                        pass
                try:
                    eventos.BUS.emitir(
                        job["task_id"],
                        "RUN_ERROR",
                        {"job_id": job["id"], "attempt": job["attempt"], "job_status": estado_final, "error": str(exc)[:500]},
                        turno=job["turno"],
                    )
                except Exception:
                    logging.exception("Error secundario emitiendo RUN_ERROR en job %s", job["id"])
            finally:
                fin_hb.set()
                hb.join(timeout=1.0)

    def _bucle_latido(
        self,
        job_id: str,
        worker_id: str,
        fin: threading.Event,
        lease_perdido: threading.Event | None = None,
    ) -> None:
        intervalo = max(1.0, self.lease_seconds / 3.0)
        while not fin.wait(timeout=intervalo):
            try:
                res = latido(job_id, worker_id, lease_seconds=self.lease_seconds)
                if not res.get("activo") and lease_perdido is not None:
                    lease_perdido.set()
                    break
            except Exception:
                pass
