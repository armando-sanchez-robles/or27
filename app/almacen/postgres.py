"""Pool de conexiones PostgreSQL (Cloud SQL IAM Connector o DSN) con reconexión y spool local."""
from contextlib import contextmanager
import json
import logging
import os
from pathlib import Path
from queue import Empty, LifoQueue
import shutil
import subprocess
import threading
import time

from .. import seguridad_gcp

SCHEMA_SQL = Path(__file__).resolve().parent / "schema_postgres.sql"
_LOCK = threading.Lock()
_POOL = None


def ruta_spool() -> Path:
    base = Path(os.getenv("OR27_WORKDIR") or Path(__file__).resolve().parent.parent.parent)
    ruta = base / "datos" / "spool-eventos.jsonl"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    return ruta


class PoolCloudSQL:
    """Pool ligero y thread-safe sobre Cloud SQL Python Connector (IAM Auth) o DSN directo con tope activo."""

    def __init__(self, max_size: int | None = None, max_active: int | None = None):
        tam = max(1, int(max_size if max_size is not None else (os.getenv("OR27_PG_POOL_SIZE") or "6")))
        tope = max(tam, int(max_active if max_active is not None else (os.getenv("OR27_PG_MAX_ACTIVE") or str(tam * 2))))
        self.max_size = tam
        self.max_active = tope
        self._semaforo = threading.BoundedSemaphore(tope)
        self._libres = LifoQueue(maxsize=tam)
        self._connector = None
        self._dsn = os.getenv("OR27_DB_DSN", "").strip()
        self._cfg = None if self._dsn else seguridad_gcp.cargar_config_gcp()
        self._lock = threading.Lock()

    def _asegurar_connector(self):
        if self._connector is None:
            from google.cloud.sql.connector import Connector

            creds = seguridad_gcp.credenciales_gcp()
            self._connector = Connector(credentials=creds)
        return self._connector

    def _crear_conexion(self):
        import psycopg
        from psycopg.rows import dict_row

        if self._dsn:
            conn = psycopg.connect(self._dsn, autocommit=False, row_factory=dict_row)
        else:
            connector = self._asegurar_connector()
            conn = connector.connect(
                self._cfg.sql_connection_name,
                "psycopg",
                user=self._cfg.iam_db_user,
                db=self._cfg.database,
                enable_iam_auth=True,
            )
            conn.row_factory = dict_row
            conn.autocommit = False
        try:
            from pgvector.psycopg import register_vector

            register_vector(conn)
        except Exception:
            pass
        return conn

    def obtener(self):
        if not self._semaforo.acquire(timeout=30.0):
            raise TimeoutError("Se alcanzó el límite de conexiones PostgreSQL activas (OR27_PG_MAX_ACTIVE).")
        try:
            while True:
                try:
                    conn = self._libres.get_nowait()
                except Empty:
                    return self._crear_conexion()
                try:
                    if not conn.closed:
                        conn.execute("SELECT 1")
                        conn.rollback()
                        return conn
                except Exception:
                    try:
                        conn.close()
                    except Exception:
                        pass
        except Exception:
            self._semaforo.release()
            raise

    def devolver(self, conn) -> None:
        try:
            if conn is None or getattr(conn, "closed", True):
                return
            try:
                conn.rollback()
                self._libres.put_nowait(conn)
            except Exception:
                try:
                    conn.close()
                except Exception:
                    pass
        finally:
            try:
                self._semaforo.release()
            except ValueError:
                pass

    def cerrar(self) -> None:
        while True:
            try:
                conn = self._libres.get_nowait()
                conn.close()
            except Empty:
                break
            except Exception:
                pass
        if self._connector is not None:
            try:
                self._connector.close()
            except Exception:
                pass
            self._connector = None


def obtener_pool() -> PoolCloudSQL:
    global _POOL
    with _LOCK:
        if _POOL is None:
            _POOL = PoolCloudSQL()
        return _POOL


def cerrar_pool() -> None:
    global _POOL
    with _LOCK:
        if _POOL is not None:
            _POOL.cerrar()
            _POOL = None


@contextmanager
def conexion_pg():
    pool = obtener_pool()
    conn = pool.obtener()
    try:
        yield conn
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        try:
            conn.close()
        except Exception:
            pass
        pool.devolver(None)
        conn = None
        raise
    finally:
        if conn is not None:
            pool.devolver(conn)


def guardar_en_spool(evento: dict) -> None:
    linea = json.dumps(evento, ensure_ascii=False, separators=(",", ":")) + "\n"
    with _LOCK:
        with ruta_spool().open("a", encoding="utf-8") as handle:
            handle.write(linea)
            handle.flush()


def drenar_spool() -> int:
    archivo = ruta_spool()
    if not archivo.is_file() or archivo.stat().st_size == 0:
        return 0
    with _LOCK:
        lineas = [l for l in archivo.read_text(encoding="utf-8").splitlines() if l.strip()]
        if not lineas:
            archivo.unlink(missing_ok=True)
            return 0
        pendientes = [json.loads(l) for l in lineas]
        try:
            with conexion_pg() as conn:
                with conn.cursor() as cur:
                    for ev in pendientes:
                        cur.execute(
                            """INSERT INTO orquestador.event_log
                               (task_id, turno, event_type, trace_id, parent_event_id, actor, payload, created)
                               VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s)""",
                            (
                                ev["task_id"],
                                ev.get("turno", 1),
                                ev["event_type"],
                                ev.get("trace_id", ""),
                                ev.get("parent_event_id"),
                                ev.get("actor", ""),
                                json.dumps(ev.get("payload", {}), ensure_ascii=False),
                                ev.get("created", time.time()),
                            ),
                        )
            archivo.unlink(missing_ok=True)
            return len(pendientes)
        except Exception as exc:
            logging.warning("Spool pendiente de drenar a Cloud SQL: %s", exc)
            return 0


def aplicar_esquema_admin_gcp() -> dict:
    """Aplica schema_postgres.sql usando la sesión IAM administrativa de gcloud (otorgando cloudsqlsuperuser una vez)."""
    from datetime import datetime, timedelta, timezone
    import secrets
    import google.auth.credentials
    from google.cloud.sql.connector import Connector
    import psycopg

    cfg = seguridad_gcp.cargar_config_gcp()
    exe = shutil.which("gcloud") or shutil.which("gcloud.cmd")
    if not exe and os.name == "nt" and os.getenv("LOCALAPPDATA"):
        cand = Path(os.environ["LOCALAPPDATA"]) / "Google/Cloud SDK/google-cloud-sdk/bin/gcloud.cmd"
        if cand.is_file():
            exe = str(cand)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    cuenta = subprocess.run(
        [exe, "config", "get-value", "account", "--quiet"],
        capture_output=True, text=True, check=True, creationflags=flags,
    ).stdout.strip()

    class _CredGcloud(google.auth.credentials.Scoped, google.auth.credentials.Credentials):
        def __init__(self, scopes=None):
            super().__init__()
            self._scopes = scopes

        @property
        def requires_scopes(self):
            return False

        def with_scopes(self, scopes, default_scopes=None):
            return _CredGcloud(scopes=scopes or default_scopes)

        def refresh(self, request):
            self.token = subprocess.run(
                [exe, "auth", "print-access-token", "--quiet"],
                capture_output=True, text=True, check=True, creationflags=flags,
            ).stdout.strip()
            self.expiry = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=45)

    creds = _CredGcloud()
    creds.refresh(None)
    sql = SCHEMA_SQL.read_text(encoding="utf-8")
    connector = Connector(credentials=creds)
    try:
        try:
            conn = connector.connect(
                cfg.sql_connection_name, "psycopg", user=cuenta, db=cfg.database, enable_iam_auth=True
            )
            try:
                conn.autocommit = True
                conn.execute(sql)
            finally:
                conn.close()
        except psycopg.errors.InsufficientPrivilege:
            efimero = secrets.token_urlsafe(32)
            descarte = secrets.token_urlsafe(36)
            try:
                subprocess.run(
                    [exe, "sql", "users", "set-password", "postgres",
                     f"--instance={cfg.sql_instance}", f"--project={cfg.project_id}",
                     f"--password={efimero}", "--quiet"],
                    capture_output=True, check=True, creationflags=flags,
                )
                boot = connector.connect(
                    cfg.sql_connection_name, "psycopg", user="postgres", password=efimero, db=cfg.database
                )
                try:
                    boot.autocommit = True
                    ident_seguro = '"' + cuenta.replace('"', '""') + '"'
                    boot.execute(f"GRANT cloudsqlsuperuser TO {ident_seguro}")
                finally:
                    boot.close()
            finally:
                subprocess.run(
                    [exe, "sql", "users", "set-password", "postgres",
                     f"--instance={cfg.sql_instance}", f"--project={cfg.project_id}",
                     f"--password={descarte}", "--quiet"],
                    capture_output=True, check=False, creationflags=flags,
                )
                del efimero, descarte
            conn = connector.connect(
                cfg.sql_connection_name, "psycopg", user=cuenta, db=cfg.database, enable_iam_auth=True
            )
            try:
                conn.autocommit = True
                conn.execute(sql)
            finally:
                conn.close()
    finally:
        connector.close()
    return {"instance": cfg.sql_connection_name, "database": cfg.database, "admin": cuenta, "esquema": "aplicado"}
