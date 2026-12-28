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
_LOCK = threading.RLock()
_SPOOL_LOCK = threading.RLock()
_POOL = None


def ruta_spool() -> Path:
    from .sqlite_gcs_sync import resolver_directorio_datos_sqlite

    base = Path(os.getenv("OR27_WORKDIR") or Path(__file__).resolve().parent.parent.parent)
    datos_dir = resolver_directorio_datos_sqlite(base, permitir_migracion_auto=False)
    ruta = datos_dir / "spool-eventos.jsonl"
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
        self._lock = threading.RLock()

    def _asegurar_connector(self):
        if self._connector is not None:
            return self._connector
        with self._lock:
            if self._connector is None:
                import asyncio
                from google.cloud.sql.connector import Connector

                creds = seguridad_gcp.credenciales_gcp()
                tiene_loop_activo = False
                try:
                    asyncio.get_running_loop()
                    tiene_loop_activo = True
                except RuntimeError:
                    tiene_loop_activo = False

                if tiene_loop_activo:
                    caja: dict = {}

                    def _crear_en_hilo_limpio():
                        try:
                            caja["instancia"] = Connector(credentials=creds)
                        except Exception as exc:
                            caja["error"] = exc

                    hilo_c = threading.Thread(target=_crear_en_hilo_limpio, name="or27-sql-connector-init", daemon=True)
                    hilo_c.start()
                    hilo_c.join(timeout=20.0)
                    if "error" in caja:
                        raise caja["error"]
                    self._connector = caja["instancia"]
                else:
                    self._connector = Connector(credentials=creds)
        return self._connector

    def _crear_conexion(self):
        import psycopg
        from psycopg.rows import dict_row

        if self._dsn:
            conn = psycopg.connect(
                self._dsn,
                autocommit=False,
                row_factory=dict_row,
                connect_timeout=10,
                options="-c statement_timeout=30000",
            )
        else:
            connector = self._asegurar_connector()
            conn = connector.connect(
                self._cfg.sql_connection_name,
                "psycopg",
                user=self._cfg.iam_db_user,
                db=self._cfg.database,
                enable_iam_auth=True,
                connect_timeout=10,
            )
            conn.row_factory = dict_row
            conn.autocommit = False
            try:
                conn.execute("SET statement_timeout = 30000")
                conn.commit()
            except Exception:
                conn.rollback()
        try:
            from pgvector.psycopg import register_vector

            register_vector(conn)
            # U-4.9: Cerrar la transacción implícita abierta por register_vector para entregar la conexión en estado IDLE (no INTRANS)
            conn.commit()
        except Exception:
            try:
                conn.rollback()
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


def tablas_existen_pg(*tablas_calificadas: str, conn=None) -> bool:
    """Comprueba existencia en catálogo PostgreSQL con to_regclass() sin requerir permiso CREATE en el esquema."""
    nombres = [str(t).strip() for t in tablas_calificadas if str(t).strip()]
    if not nombres:
        return True
    sql = "SELECT COALESCE(bool_and(to_regclass(nombre) IS NOT NULL), FALSE) AS ok FROM unnest(%s::text[]) AS t(nombre)"
    if conn is not None:
        fila = conn.execute(sql, (nombres,)).fetchone()
        return bool(fila["ok"] if isinstance(fila, dict) else fila[0])
    with conexion_pg() as c:
        fila = c.execute(sql, (nombres,)).fetchone()
        return bool(fila["ok"] if isinstance(fila, dict) else fila[0])


def tablas_requeridas_esquema(ruta_sql: Path | None = None) -> tuple[str, ...]:
    """Extrae dinámicamente las tablas calificadas (`esquema.tabla`) declaradas en `schema_postgres.sql`."""
    import re

    archivo = Path(ruta_sql) if ruta_sql is not None else SCHEMA_SQL
    if not archivo.is_file():
        return ()
    texto = archivo.read_text(encoding="utf-8")
    halladas = re.findall(
        r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+([A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*)\b",
        texto,
        flags=re.I,
    )
    return tuple(dict.fromkeys(h.casefold() for h in halladas))


def tablas_faltantes_pg(tablas: tuple[str, ...] | list[str] | None = None, *, conn=None) -> list[str]:
    """Devuelve la lista exacta de tablas de `schema_postgres.sql` que aún no existen en PostgreSQL."""
    objetivo = list(tablas if tablas is not None else tablas_requeridas_esquema())
    if not objetivo:
        return []
    sql = "SELECT nombre FROM unnest(%s::text[]) AS t(nombre) WHERE to_regclass(nombre) IS NULL"
    if conn is not None:
        filas = conn.execute(sql, (objetivo,)).fetchall()
    else:
        with conexion_pg() as c:
            filas = c.execute(sql, (objetivo,)).fetchall()
    return [str(r["nombre"] if isinstance(r, dict) else r[0]) for r in filas]


def columnas_faltantes_esquema_pg(*, conn=None) -> list[str]:
    """Detecta columnas nuevas ausentes en tablas existentes de PostgreSQL (`U-7.3`)."""
    from . import migraciones

    if conn is not None:
        return migraciones.columnas_faltantes_pg(conn=conn)
    if not os.getenv("OR27_DB_DSN") and not os.getenv("OR27_PG_DSN") and not os.getenv("OR27_CLOUDSQL_CONNECTION_NAME"):
        return []
    try:
        with conexion_pg() as c:
            return migraciones.columnas_faltantes_pg(conn=c)
    except Exception:
        return []


def asegurar_esquema_postgres_completo(*, auto_migrar: bool = True, conn=None) -> dict:
    """Verifica todas las tablas y columnas versionadas (`schema_migrations`) de PostgreSQL (`U-7.3`)."""
    from . import migraciones

    requeridas = tablas_requeridas_esquema()
    faltantes = tablas_faltantes_pg(requeridas, conn=conn)
    cols_faltantes = columnas_faltantes_esquema_pg(conn=conn)
    if not faltantes and not cols_faltantes:
        if conn is not None:
            try:
                migraciones.aplicar_migraciones_postgres(conn)
            except Exception:
                pass
        return {
            "completo": True,
            "migracion_ejecutada": False,
            "total_tablas": len(requeridas),
            "faltantes": [],
            "columnas_faltantes": [],
        }
    if not auto_migrar:
        return {
            "completo": False,
            "migracion_ejecutada": False,
            "total_tablas": len(requeridas),
            "faltantes": faltantes,
            "columnas_faltantes": cols_faltantes,
        }
    res_admin = {}
    dsn_directo = (os.getenv("OR27_DB_DSN") or os.getenv("OR27_PG_DSN") or "").strip()
    if conn is not None and not faltantes and cols_faltantes:
        migraciones.aplicar_migraciones_postgres(conn)
    elif dsn_directo:
        import psycopg

        boot_conn = psycopg.connect(dsn_directo, autocommit=True)
        try:
            boot_conn.execute(SCHEMA_SQL.read_text(encoding="utf-8"))
        finally:
            boot_conn.close()
        with conexion_pg() as c_mig:
            migraciones.aplicar_migraciones_postgres(c_mig)
        res_admin = {"instance": "dsn_directo", "database": "postgres"}
    else:
        res_admin = aplicar_esquema_admin_gcp()
        try:
            with conexion_pg() as c_mig:
                migraciones.aplicar_migraciones_postgres(c_mig)
        except Exception:
            pass
    restantes = tablas_faltantes_pg(requeridas, conn=conn)
    cols_restantes = columnas_faltantes_esquema_pg(conn=conn)
    return {
        "completo": len(restantes) == 0 and len(cols_restantes) == 0,
        "migracion_ejecutada": True,
        "total_tablas": len(requeridas),
        "migradas": faltantes,
        "columnas_migradas": cols_faltantes,
        "faltantes": restantes,
        "columnas_faltantes": cols_restantes,
        "admin_detalle": {"instance": res_admin.get("instance", ""), "database": res_admin.get("database", "")},
    }


# Spool de eventos (I16-3.5). Tres clases de archivo junto a `spool-eventos.jsonl`:
#   spool-eventos.jsonl                  -> donde se anota; solo se toca con el candado entre procesos tomado.
#   spool-eventos.drenando-<pid>-<ns>.jsonl -> lote reclamado por un drenado (renombrado atómico del anterior).
#   spool-eventos.aparte-<pid>-<id>.jsonl   -> evento anotado sin poder tomar el candado a tiempo; nunca se pierde.
# El drenado es idempotente por identidad de evento (tarea, tipo, instante y payload canónico), comprobada en la misma
# transacción que inserta: repetir un lote tras un corte entre el COMMIT y el borrado del archivo no duplica nada.
_DRENADO_LOCK = threading.Lock()
_ESPERA_CANDADO_APPEND_S = 1.0
_EDAD_LOTE_AJENO_S = 120.0
_INTERVALO_REVISION_RESTOS_S = 30.0
_RESTOS = {"hay": True, "revisado": 0.0}


def _lock_spool_interproceso(lock_path, espera_s: float = 5.0):
    from contextlib import contextmanager

    @contextmanager
    def _ctx():
        fd = None
        inicio = time.monotonic()
        while True:
            try:
                lock_path.parent.mkdir(parents=True, exist_ok=True)
                fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode("ascii"))
                break
            except FileExistsError:
                try:
                    if time.time() - lock_path.stat().st_mtime > 30.0:
                        lock_path.unlink(missing_ok=True)
                        continue
                except OSError:
                    pass
            except PermissionError:
                pass  # Windows: el otro proceso está borrando el candado en este instante
            if time.monotonic() - inicio >= espera_s:
                break
            time.sleep(0.02)
        try:
            yield fd is not None
        finally:
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
                try:
                    lock_path.unlink(missing_ok=True)
                except OSError:
                    pass

    return _ctx()


def _linea_spool(evento: dict) -> str:
    return json.dumps(evento, ensure_ascii=False, separators=(",", ":")) + "\n"


def _anotar_en_spool(texto: str) -> None:
    """Añade líneas al spool con el candado entre procesos; si no lo obtiene a tiempo, las deja en un archivo aparte."""
    import uuid

    archivo = ruta_spool()
    with _SPOOL_LOCK:
        with _lock_spool_interproceso(archivo.with_suffix(".lock"), _ESPERA_CANDADO_APPEND_S) as obtuvo_lock:
            if obtuvo_lock:
                with archivo.open("a", encoding="utf-8") as handle:
                    handle.write(texto)
                    handle.flush()
                return
        aparte = archivo.with_name(f"{archivo.stem}.aparte-{os.getpid()}-{uuid.uuid4().hex}.jsonl")
        tmp = aparte.with_suffix(".tmp")
        tmp.write_text(texto, encoding="utf-8")
        os.replace(tmp, aparte)
        _RESTOS["hay"] = True


def guardar_en_spool(evento: dict) -> None:
    _anotar_en_spool(_linea_spool(evento))


def _reclamar_lotes_spool(archivo) -> list:
    """Renombra el spool a un lote propio (bajo candado) y suma lotes pendientes de drenados anteriores."""
    propio = None
    if archivo.is_file():
        with _SPOOL_LOCK, _lock_spool_interproceso(archivo.with_suffix(".lock")) as obtuvo_lock:
            if obtuvo_lock and archivo.is_file():
                try:
                    if archivo.stat().st_size == 0:
                        archivo.unlink(missing_ok=True)
                    else:
                        destino = archivo.with_name(f"{archivo.stem}.drenando-{os.getpid()}-{time.time_ns()}.jsonl")
                        os.replace(archivo, destino)
                        propio = destino
                except OSError:
                    propio = None  # otro proceso lo tiene abierto: se reintenta en el siguiente drenado
    ahora_mono = time.monotonic()
    revisar = propio is not None or _RESTOS["hay"] or ahora_mono - _RESTOS["revisado"] >= _INTERVALO_REVISION_RESTOS_S
    if not revisar:
        return []
    _RESTOS["revisado"] = ahora_mono
    _RESTOS["hay"] = False
    marca_propia = f".drenando-{os.getpid()}-"
    ahora = time.time()
    previos = []
    for lote in archivo.parent.glob(f"{archivo.stem}.drenando-*.jsonl"):
        if lote == propio:
            continue
        try:
            mtime = lote.stat().st_mtime
        except OSError:
            continue
        # Un lote de otro proceso puede estar drenándose ahora mismo: solo se adopta si lleva tiempo abandonado.
        if marca_propia in lote.name or ahora - mtime > _EDAD_LOTE_AJENO_S:
            previos.append((mtime, lote))
    lotes = [l for _m, l in sorted(previos, key=lambda x: (x[0], x[1].name))]
    if propio is not None:
        lotes.append(propio)
    lotes.extend(sorted(archivo.parent.glob(f"{archivo.stem}.aparte-*.jsonl")))
    return lotes


def _drenar_lote_spool(lote) -> int | None:
    """Inserta en `event_log` los eventos de un lote. Devuelve los insertados, o `None` si la base no respondió."""
    try:
        lineas = [l for l in lote.read_text(encoding="utf-8").splitlines() if l.strip()]
    except FileNotFoundError:
        return 0
    pendientes: list[dict] = []
    ilegibles: list[str] = []
    for linea in lineas:
        try:
            ev_leido = json.loads(linea)
            if not isinstance(ev_leido, dict) or "task_id" not in ev_leido or "event_type" not in ev_leido:
                raise ValueError("evento incompleto")
            pendientes.append(ev_leido)
        except ValueError:
            ilegibles.append(linea)
    retenidos_huerfanos: list[dict] = []
    drenados = 0
    ahora_ts = time.time()
    try:
        if pendientes:
            from .. import cumplimiento, eventos as ev_mod

            with conexion_pg() as conn:
                with conn.cursor() as cur:
                    for ev in pendientes:
                        tid_ev = str(ev["task_id"])
                        cur.execute("SELECT 1 AS ok FROM orquestador.tasks WHERE id = %s", (tid_ev,))
                        if cur.fetchone() is None:
                            # B8: Conservar eventos en cuarentena hasta 24 h por si la tarea aún se está confirmando, en vez de descartar en silencio
                            if ahora_ts - float(ev.get("created") or ahora_ts) < 86400.0:
                                retenidos_huerfanos.append(ev)
                            continue
                        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (tid_ev,))
                        created_ev = round(float(ev.get("created") or time.time()), 6)
                        payload_limpio = ev_mod._sanitizar_valor_evento_dlp(ev.get("payload", {}))
                        payload_canon = cumplimiento.payload_canonico_json(payload_limpio)
                        cur.execute(
                            """SELECT 1 AS ok FROM orquestador.event_log
                               WHERE task_id = %s AND event_type = %s AND created = %s AND payload = %s::jsonb
                               LIMIT 1""",
                            (tid_ev, str(ev["event_type"]), created_ev, payload_canon),
                        )
                        if cur.fetchone() is not None:
                            continue  # ya confirmado por un drenado anterior de este mismo lote
                        cur.execute("SELECT nextval(pg_get_serial_sequence('orquestador.event_log', 'seq')) AS next_seq")
                        next_seq_ev = int((cur.fetchone() or {}).get("next_seq") or 0)
                        cur.execute(
                            """SELECT COUNT(*) AS n,
                                      (SELECT entry_hash FROM orquestador.event_log
                                       WHERE task_id = %s AND entry_hash <> ''
                                       ORDER BY seq DESC LIMIT 1) AS tip
                               FROM orquestador.event_log
                               WHERE task_id = %s AND entry_hash <> ''""",
                            (tid_ev, tid_ev),
                        )
                        st_row = cur.fetchone() or {}
                        orden_ev = int(st_row.get("n") or 0) + 1
                        prev_h = str(st_row.get("tip") or "") or cumplimiento.HASH_GENESIS
                        turno_ev = int(ev.get("turno", 1))
                        actor_ev = str(ev.get("actor", ""))
                        entry_h = cumplimiento.calcular_hash_evento_auditoria(
                            task_id=tid_ev,
                            turno=turno_ev,
                            event_type=str(ev["event_type"]),
                            actor=actor_ev,
                            payload_canonico=payload_canon,
                            prev_hash=prev_h,
                            created=created_ev,
                            orden_tarea=orden_ev,
                            seq=next_seq_ev if next_seq_ev > 0 else None,
                        )
                        cur.execute(
                            """INSERT INTO orquestador.event_log
                               (seq, task_id, turno, event_type, trace_id, parent_event_id, actor, payload, prev_hash, entry_hash, orden_tarea, created)
                               VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s)""",
                            (
                                next_seq_ev,
                                tid_ev,
                                turno_ev,
                                ev["event_type"],
                                ev.get("trace_id", ""),
                                ev.get("parent_event_id"),
                                actor_ev,
                                payload_canon,
                                prev_h,
                                entry_h,
                                orden_ev,
                                created_ev,
                            ),
                        )
                        if next_seq_ev > 0:
                            cumplimiento.registrar_ancla_externa_event_log(
                                tid_ev, last_seq=next_seq_ev, count=orden_ev, tip_hash=entry_h
                            )
                        drenados += 1
    except Exception as exc:
        logging.warning("Spool pendiente de drenar a Cloud SQL: %s", exc)
        return None
    # La transacción ya está confirmada. Si el proceso muere antes de borrar el lote, el siguiente drenado lo repite
    # y la comprobación de identidad descarta lo ya insertado.
    try:
        if retenidos_huerfanos:
            _anotar_en_spool("".join(_linea_spool(x) for x in retenidos_huerfanos))
        if ilegibles:
            logging.warning("Spool: %d línea(s) ilegible(s) apartadas en cuarentena.", len(ilegibles))
            with lote.with_name(lote.name.split(".", 1)[0] + ".ilegible.txt").open("a", encoding="utf-8") as handle:
                handle.write("\n".join(ilegibles) + "\n")
        lote.unlink(missing_ok=True)
    except OSError as exc:
        logging.warning("Spool: no se pudo cerrar el lote %s: %s", lote.name, exc)
    return drenados


def drenar_spool() -> int:
    archivo = ruta_spool()
    if not _DRENADO_LOCK.acquire(blocking=False):
        return 0
    try:
        lotes = _reclamar_lotes_spool(archivo)
        total = 0
        fallo = False
        for lote in lotes:
            insertados = _drenar_lote_spool(lote)
            if insertados is None:
                fallo = True
                break
            total += insertados
        if lotes:
            _RESTOS["hay"] = fallo or any(archivo.parent.glob(f"{archivo.stem}.*-*.jsonl"))
        return total
    finally:
        _DRENADO_LOCK.release()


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
