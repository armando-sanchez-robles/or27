"""Suite #58 · Iteración 16 · Almacén: migraciones, componentes, spool, una sola base y respaldo de la auditoría (I16-3.4 · I16-3.5 · I16-5.1 a 5.3).

Cada prueba ejerce comportamiento real: procesos reales contra un archivo SQLite con esquema antiguo, la fusión de
informes y el spool en disco con un PostgreSQL simulado en memoria. Ninguna inspecciona texto de código fuente.
"""
import json
import os
from contextlib import contextmanager
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from app import informe
from app.almacen import migraciones, postgres

RAIZ = Path(__file__).resolve().parent.parent

_ESQUEMA_ANTIGUO = (
    "CREATE TABLE tasks (id TEXT PRIMARY KEY, request TEXT, status TEXT, stage TEXT)",
    "CREATE TABLE events (id INTEGER PRIMARY KEY, task_id TEXT, stage TEXT, model TEXT)",
    "CREATE TABLE captures (task_id TEXT, stage TEXT, profile TEXT, input_sha256 TEXT, payload TEXT, real TEXT)",
    "CREATE TABLE event_log (seq INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT NOT NULL, created REAL NOT NULL)",
    "CREATE TABLE virtual_api_keys (id TEXT PRIMARY KEY, nombre TEXT NOT NULL, tenant_id TEXT NOT NULL)",
    "CREATE TABLE corridas_empresa (id TEXT PRIMARY KEY, estado TEXT)",
)

_HIJO_MIGRADOR = """
import sqlite3, sys, time
from app.almacen import migraciones
ruta, arranque = sys.argv[1], float(sys.argv[2])
time.sleep(max(0.0, arranque - time.time()))
conn = sqlite3.connect(ruta, timeout=15)
conn.row_factory = sqlite3.Row
try:
    with conn:
        migraciones.aplicar_migraciones_sqlite(conn)
finally:
    conn.close()
print("MIGRADO")
"""


def _columnas(ruta, tabla):
    con = sqlite3.connect(ruta)
    try:
        return {r[1] for r in con.execute(f"PRAGMA table_info({tabla})")}
    finally:
        con.close()


def _versiones(ruta):
    con = sqlite3.connect(ruta)
    try:
        return {r[0] for r in con.execute("SELECT version FROM schema_migrations")}
    finally:
        con.close()


def _crear_base(ruta, sentencias=_ESQUEMA_ANTIGUO):
    con = sqlite3.connect(ruta)
    try:
        con.execute("PRAGMA journal_mode=WAL")
        for sql in sentencias:
            con.execute(sql)
        con.commit()
    finally:
        con.close()


class MigracionesSqlite(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="or27-i16-mig-", ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.raiz = Path(self._tmp.name)

    def _conexion(self, ruta):
        con = sqlite3.connect(ruta, timeout=15)
        con.row_factory = sqlite3.Row
        self.addCleanup(con.close)
        return con

    def test_m1_cuatro_procesos_por_doce_arranques_sobre_esquema_antiguo(self):
        entorno = {**os.environ, "PYTHONPATH": str(RAIZ)}
        fallos = []
        for ronda in range(12):
            ruta = self.raiz / f"antigua-{ronda}.sqlite"
            _crear_base(ruta)
            arranque = time.time() + 1.5
            hijos = [
                subprocess.Popen(
                    [sys.executable, "-X", "utf8", "-B", "-c", _HIJO_MIGRADOR, str(ruta), repr(arranque)],
                    cwd=str(RAIZ), env=entorno, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                )
                for _ in range(4)
            ]
            for hijo in hijos:
                salida = hijo.communicate(timeout=120)[0]
                if hijo.returncode != 0 or "MIGRADO" not in salida:
                    fallos.append((ronda, salida.strip().splitlines()[-1:] or [""]))
            self.assertIn("rol", _columnas(ruta, "virtual_api_keys"))
            self.assertTrue({"veredicto", "flujo", "generation"} <= _columnas(ruta, "tasks"))
            self.assertTrue({"prev_hash", "entry_hash", "orden_tarea"} <= _columnas(ruta, "event_log"))
        self.assertEqual(fallos, [], f"{len(fallos)} de 48 arranques concurrentes fallaron")

    def test_m2_migracion_sin_tabla_no_queda_registrada_y_se_aplica_cuando_la_tabla_existe(self):
        ruta = self.raiz / "nueva.sqlite"
        _crear_base(ruta, ("CREATE TABLE tasks (id TEXT PRIMARY KEY, request TEXT, status TEXT)",))
        con = self._conexion(ruta)
        with con:
            rep = migraciones.aplicar_migraciones_sqlite(con)
        self.assertIn("0001_tasks_veredicto_flujo_generation", rep["aplicadas_nuevas"])
        self.assertIn("0005_virtual_keys_rol_tenant_admin", rep["diferidas"])
        self.assertNotIn("0005_virtual_keys_rol_tenant_admin", _versiones(ruta))

        # La tabla aparece después (así la crea el módulo de claves en una base nueva): la migración ya no se pierde.
        with con:
            con.execute("CREATE TABLE virtual_api_keys (id TEXT PRIMARY KEY, nombre TEXT NOT NULL)")
        with con:
            rep2 = migraciones.aplicar_migraciones_sqlite(con)
        self.assertIn("0005_virtual_keys_rol_tenant_admin", rep2["aplicadas_nuevas"])
        self.assertIn("rol", _columnas(ruta, "virtual_api_keys"))
        self.assertIn("0005_virtual_keys_rol_tenant_admin", _versiones(ruta))

        estados = {m["version"]: m["estado"] for m in migraciones.listar_migraciones_sqlite(con)}
        self.assertEqual(estados["0005_virtual_keys_rol_tenant_admin"], "aplicada")
        self.assertEqual(estados["0004_event_log_merkle_hmac"], "diferida")

    def test_m3_base_nueva_del_modulo_de_claves_tiene_rol(self):
        from app import estado as db, gobierno_claves

        orig = (db.DB, db.TASKS)
        db.DB, db.TASKS = self.raiz / "orquestador.sqlite", self.raiz / "tareas"
        self.addCleanup(lambda: (setattr(db, "DB", orig[0]), setattr(db, "TASKS", orig[1])))
        entorno = {k: v for k, v in os.environ.items() if k != "OR27_DB_BACKEND"}
        parche = mock.patch.dict(os.environ, entorno, clear=True)
        parche.start()
        self.addCleanup(parche.stop)
        previas = set(gobierno_claves._TABLAS_GOB_LISTAS)
        gobierno_claves._TABLAS_GOB_LISTAS.clear()
        self.addCleanup(lambda: (gobierno_claves._TABLAS_GOB_LISTAS.clear(), gobierno_claves._TABLAS_GOB_LISTAS.update(previas)))
        db.iniciar()
        gobierno_claves.asegurar_tablas_gobierno()
        self.assertIn("rol", _columnas(db.DB, "virtual_api_keys"))

    def test_m4_fallo_a_mitad_no_deja_registro_ni_columna_parcial(self):
        ruta = self.raiz / "mitad.sqlite"
        _crear_base(ruta)
        con = self._conexion(ruta)

        def revienta(conn):
            conn.execute("ALTER TABLE event_log ADD COLUMN prev_hash TEXT NOT NULL DEFAULT ''")
            raise RuntimeError("fallo simulado a mitad de la migración")

        alteradas = tuple((v, d, revienta if v.startswith("0004") else f) for v, d, f in migraciones.MIGRACIONES_SQLITE)
        with mock.patch.object(migraciones, "MIGRACIONES_SQLITE", alteradas):
            with self.assertRaises(RuntimeError):
                with con:
                    migraciones.aplicar_migraciones_sqlite(con)
        self.assertNotIn("prev_hash", _columnas(ruta, "event_log"))
        registradas = {m["version"] for m in migraciones.listar_migraciones_sqlite(con) if m["estado"] == "aplicada"}
        self.assertEqual(registradas, set(), "un fallo a mitad dejó migraciones registradas")
        with con:
            rep = migraciones.aplicar_migraciones_sqlite(con)
        self.assertIn("0004_event_log_merkle_hmac", rep["aplicadas_nuevas"])
        self.assertIn("prev_hash", _columnas(ruta, "event_log"))

    def test_m5_segunda_pasada_no_escribe(self):
        ruta = self.raiz / "quieta.sqlite"
        _crear_base(ruta)
        con = self._conexion(ruta)
        with con:
            migraciones.aplicar_migraciones_sqlite(con)
        # Otro proceso mantiene una transacción de escritura abierta: un arranque sin nada pendiente no debe esperar ni fallar.
        escritor = sqlite3.connect(ruta, timeout=0.2, isolation_level=None)
        self.addCleanup(escritor.close)
        escritor.execute("BEGIN IMMEDIATE")
        try:
            rapida = sqlite3.connect(ruta, timeout=0.2)
            rapida.row_factory = sqlite3.Row
            self.addCleanup(rapida.close)
            rep = migraciones.aplicar_migraciones_sqlite(rapida)
        finally:
            escritor.execute("ROLLBACK")
        self.assertEqual(rep["aplicadas_nuevas"], [])


class _ConnPgMigraciones:
    """PostgreSQL mínimo en memoria para `aplicar_migraciones_postgres`: tablas existentes y registro de versiones."""

    def __init__(self, tablas):
        self.tablas, self.registradas, self.ddl = set(tablas), {}, []

    def execute(self, sql, params=()):
        texto = " ".join(sql.split())
        filas = []
        if texto.startswith("SELECT to_regclass"):
            filas = [{"reg": params[0] if params[0] in self.tablas else None}]
        elif texto.startswith("SELECT version FROM orquestador.schema_migrations"):
            filas = [{"version": v} for v in self.registradas]
        elif texto.startswith("INSERT INTO orquestador.schema_migrations"):
            nueva = params[0] not in self.registradas
            self.registradas.setdefault(params[0], params[1])
            return mock.Mock(rowcount=1 if nueva else 0)
        elif texto.startswith("ALTER TABLE"):
            self.ddl.append(texto)
        return mock.Mock(fetchone=lambda: (filas[0] if filas else None), fetchall=lambda: filas, rowcount=len(filas))


class MigracionesPostgres(unittest.TestCase):
    def test_p1_tabla_ausente_no_se_registra_y_se_aplica_al_aparecer(self):
        conn = _ConnPgMigraciones({"orquestador.tasks", "orquestador.event_log"})
        rep = migraciones.aplicar_migraciones_postgres(conn)
        self.assertIn("0001_tasks_veredicto_flujo_generation", rep["aplicadas_nuevas"])
        self.assertNotIn("0005_virtual_keys_rol_tenant_admin", conn.registradas)
        self.assertIn("0005_virtual_keys_rol_tenant_admin", rep["diferidas"])
        self.assertFalse(any("virtual_api_keys" in s for s in conn.ddl))

        conn.tablas.add("orquestador.virtual_api_keys")
        rep2 = migraciones.aplicar_migraciones_postgres(conn)
        self.assertEqual(rep2["aplicadas_nuevas"], ["0005_virtual_keys_rol_tenant_admin"])
        self.assertTrue(any("virtual_api_keys" in s and "rol" in s for s in conn.ddl))


class ComponentesDelInforme(unittest.TestCase):
    def test_c1_dos_modulos_con_el_mismo_nombre_base_coexisten(self):
        t1 = [{"modulo": "pkg/util.py", "rol": "fechas"}]
        t2 = [{"modulo": "otro/util.py", "rol": "texto"}]
        salida = informe.fusionar_valor(t1, t2, "componentes")
        self.assertEqual(salida, t1 + t2)
        # El mismo turno también puede traer ambos: depurar no los colapsa.
        self.assertEqual(informe.depurar_informe({"componentes": t1 + t2})["componentes"], t1 + t2)

    def test_c2_la_misma_ruta_se_actualiza_aunque_cambie_la_forma_de_escribirla(self):
        t1 = [{"modulo": "pkg/util.py", "rol": "fechas"}, {"modulo": "otro/util.py", "rol": "texto"}]
        t2 = [{"archivo": ".\\Pkg\\util.py", "rol": "fechas y zonas"}]
        salida = informe.fusionar_valor(t1, t2, "componentes")
        self.assertEqual(salida, [t2[0], t1[1]])

    def test_c3_eliminacion_explicita_de_un_componente_obsoleto(self):
        base = {"componentes": [{"modulo": "pkg/util.py", "rol": "fechas"}, {"modulo": "otro/util.py", "rol": "texto"},
                                {"modulo": "viejo.py", "rol": "obsoleto"}]}
        parte = {"componentes": [{"modulo": "viejo.py", "estado": "eliminado"},
                                 {"modulo": "otro/util.py", "estado": "Eliminado"}]}
        salida = informe.depurar_informe(informe.fusionar_valor(base, parte))
        self.assertEqual(salida["componentes"], [{"modulo": "pkg/util.py", "rol": "fechas"}])

    def test_c4_eliminacion_por_id_y_marca_sin_destino_no_deja_rastro(self):
        base = [{"id": "C1", "nombre": "Base"}, {"id": "C2", "nombre": "Otro"}]
        salida = informe.fusionar_valor(base, [{"id": "C2", "estado": "eliminado"},
                                               {"modulo": "nunca_existio.py", "estado": "eliminado"}], "componentes")
        self.assertEqual(salida, [{"id": "C1", "nombre": "Base"}])

    def test_c5_formas_previas_siguen_fusionando_igual(self):
        t1 = [{"id": "C1", "orden": 1, "modulo": "calendario.py"}, {"id": "C3", "orden": 3, "modulo": "persistencia.py"}]
        t2 = [{"id": "C1", "orden": 1, "modulo": "calendario.py", "rol": "tz"}]
        salida = informe.fusionar_valor(t1, t2, "componentes")
        self.assertEqual([c["modulo"] for c in salida], ["calendario.py", "persistencia.py"])
        self.assertEqual(salida[0]["rol"], "tz")
        mixto = informe.fusionar_valor({"a.py": {"rol": "x"}}, [{"modulo": "b.py", "rol": "y"}], "componentes")
        self.assertEqual([c["modulo"] for c in mixto], ["a.py", "b.py"])


class _PgSpool:
    """`event_log` de PostgreSQL en memoria con confirmación por transacción, para drenar el spool sin red."""

    def __init__(self, tareas):
        self.tareas, self.filas, self.seq = set(tareas), [], 0
        self.al_insertar = None
        self.fallar_tras_confirmar = 0
        self._bloqueo = threading.Lock()

    @contextmanager
    def conexion(self):
        pendientes = []
        yo = self

        class _Cursor:
            def __enter__(self_c):
                return self_c

            def __exit__(self_c, *a):
                return False

            def execute(self_c, sql, params=()):
                texto = " ".join(sql.split())
                self_c._fila = None
                visibles = yo.filas + pendientes
                if "FROM orquestador.tasks WHERE id" in texto:
                    self_c._fila = {"ok": 1} if params[0] in yo.tareas else None
                elif "nextval" in texto:
                    yo.seq += 1
                    self_c._fila = {"next_seq": yo.seq}
                elif "COUNT(*)" in texto:
                    propias = [f for f in visibles if f["task_id"] == params[0]]
                    self_c._fila = {"n": len(propias), "tip": propias[-1]["entry_hash"] if propias else None}
                elif texto.startswith("INSERT INTO orquestador.event_log"):
                    seq, tid, turno, tipo, _tr, _par, actor, payload, _prev, entry, _ord, created = params
                    pendientes.append({"seq": seq, "task_id": tid, "event_type": tipo, "payload": json.loads(payload),
                                       "entry_hash": entry, "created": created})
                    if yo.al_insertar:
                        yo.al_insertar()
                elif texto.startswith("SELECT") and "FROM orquestador.event_log" in texto:
                    tid, tipo, created, payload = params[0], params[1], params[2], json.loads(params[3])
                    hay = any(f["task_id"] == tid and f["event_type"] == tipo and f["created"] == created
                              and f["payload"] == payload for f in visibles)
                    self_c._fila = {"ok": 1} if hay else None

            def fetchone(self_c):
                return self_c._fila

        class _Conn:
            def cursor(self_n):
                return _Cursor()

        with self._bloqueo:
            yield _Conn()
            self.filas.extend(pendientes)
            if self.fallar_tras_confirmar > 0:
                self.fallar_tras_confirmar -= 1
                raise ConnectionError("corte simulado justo después de confirmar")


def _evento(tid, n, created=None):
    return {"task_id": tid, "turno": 1, "event_type": "STEP_FINISHED", "actor": "motor",
            "payload": {"n": n}, "created": created if created is not None else 1_800_000_000.0 + n}


class SpoolDeEventos(unittest.TestCase):
    def setUp(self):
        from app import cumplimiento

        self._tmp = tempfile.TemporaryDirectory(prefix="or27-i16-spool-", ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.datos = Path(self._tmp.name) / "datos"
        parche = mock.patch.dict(os.environ, {"OR27_DATA_DIR": str(self.datos)})
        parche.start()
        self.addCleanup(parche.stop)
        self.pg = _PgSpool({"t1"})
        for objetivo, nombre, valor in (
            (postgres, "conexion_pg", self.pg.conexion),
            (cumplimiento, "registrar_ancla_externa_event_log", lambda *a, **k: None),
            (cumplimiento, "calcular_hash_evento_auditoria", lambda **k: f"h{k['orden_tarea']}"),
        ):
            p = mock.patch.object(objetivo, nombre, valor)
            p.start()
            self.addCleanup(p.stop)

    def _numeros(self):
        return sorted(f["payload"]["n"] for f in self.pg.filas)

    def _en_disco(self):
        encontrados = []
        for archivo in self.datos.glob("spool-eventos*.jsonl"):
            encontrados += [json.loads(l)["payload"]["n"] for l in archivo.read_text(encoding="utf-8").splitlines() if l.strip()]
        return sorted(encontrados)

    def test_s1_drenado_basico_vacia_el_spool(self):
        for n in (1, 2, 3):
            postgres.guardar_en_spool(_evento("t1", n))
        self.assertEqual(postgres.drenar_spool(), 3)
        self.assertEqual(self._numeros(), [1, 2, 3])
        self.assertEqual(self._en_disco(), [])
        self.assertEqual(postgres.drenar_spool(), 0)

    def test_s2_corte_tras_confirmar_no_duplica_al_reintentar(self):
        for n in (1, 2):
            postgres.guardar_en_spool(_evento("t1", n))
        self.pg.fallar_tras_confirmar = 1
        postgres.drenar_spool()
        self.assertEqual(self._numeros(), [1, 2])
        postgres.drenar_spool()
        postgres.drenar_spool()
        self.assertEqual(self._numeros(), [1, 2], "el reintento duplicó eventos ya confirmados")
        self.assertEqual(self._en_disco(), [])

    def test_s3_append_de_otro_proceso_durante_el_drenado_no_se_pierde_ni_duplica(self):
        postgres.guardar_en_spool(_evento("t1", 1))
        hijo = (
            "import json, sys\n"
            "from app.almacen import postgres\n"
            "postgres.guardar_en_spool(json.loads(sys.argv[1]))\n"
            "print('ANOTADO')\n"
        )
        salidas = []

        def otro_proceso():
            if salidas:
                return
            res = subprocess.run(
                [sys.executable, "-X", "utf8", "-B", "-c", hijo, json.dumps(_evento("t1", 2))],
                cwd=str(RAIZ), env={**os.environ, "PYTHONPATH": str(RAIZ)}, capture_output=True, text=True, timeout=120,
            )
            salidas.append(res.stdout + res.stderr)

        self.pg.al_insertar = otro_proceso
        postgres.drenar_spool()
        self.pg.al_insertar = None
        self.assertIn("ANOTADO", salidas[0])
        self.assertEqual(sorted(self._numeros() + self._en_disco()), [1, 2], "el evento anotado durante el drenado se perdió")
        postgres.drenar_spool()
        self.assertEqual(self._numeros(), [1, 2])
        self.assertEqual(self._en_disco(), [])

    def test_s4_append_respeta_el_candado_entre_procesos(self):
        postgres.guardar_en_spool(_evento("t1", 1))
        principal = postgres.ruta_spool()
        antes = principal.read_text(encoding="utf-8")
        candado = principal.with_suffix(".lock")
        candado.write_text("otro-proceso", encoding="ascii")
        try:
            postgres.guardar_en_spool(_evento("t1", 2))
            self.assertEqual(principal.read_text(encoding="utf-8"), antes,
                             "se escribió en el spool principal con el candado tomado por otro proceso")
            self.assertEqual(self._en_disco(), [1, 2])
        finally:
            candado.unlink(missing_ok=True)
        postgres.drenar_spool()
        postgres.drenar_spool()
        self.assertEqual(self._numeros(), [1, 2])
        self.assertEqual(self._en_disco(), [])

    def test_s5_huerfanos_se_conservan_y_entran_una_sola_vez_cuando_existe_la_tarea(self):
        ahora = time.time()
        postgres.guardar_en_spool(_evento("t1", 1, created=ahora))
        postgres.guardar_en_spool(_evento("t-futura", 2, created=ahora + 0.5))
        self.assertEqual(postgres.drenar_spool(), 1)
        self.assertEqual(self._en_disco(), [2])
        self.pg.tareas.add("t-futura")
        self.assertEqual(postgres.drenar_spool(), 1)
        self.assertEqual(self._numeros(), [1, 2])
        self.assertEqual(self._en_disco(), [])

    def test_s6_fallo_de_base_conserva_todos_los_eventos(self):
        for n in (1, 2):
            postgres.guardar_en_spool(_evento("t1", n))

        @contextmanager
        def caida():
            raise ConnectionError("Cloud SQL no disponible")
            yield

        with mock.patch.object(postgres, "conexion_pg", caida):
            self.assertEqual(postgres.drenar_spool(), 0)
        self.assertEqual(self._en_disco(), [1, 2])
        self.assertEqual(postgres.drenar_spool(), 2)
        self.assertEqual(self._numeros(), [1, 2])


class UnaSolaBase(unittest.TestCase):
    """I16-5.1 e I16-5.2 · Ningún servicio arranca en SQLite por descuido y los fallos de respaldo quedan a la vista."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="or27-i16-base-", ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.raiz = Path(self._tmp.name)
        self.config = self.raiz / "operacion.json"

    def _entorno(self, **extra):
        limpio = {k: v for k, v in os.environ.items() if k not in ("OR27_DB_BACKEND", "OR27_CONFIG_OPERATIVA")}
        limpio["OR27_CONFIG_OPERATIVA"] = str(self.config)
        limpio.update(extra)
        return mock.patch.dict(os.environ, limpio, clear=True)

    def test_sin_variable_y_con_otra_base_declarada_el_arranque_se_detiene(self):
        from app import config_operativa

        with self._entorno():
            self.assertEqual(config_operativa.exigir_base_vigente()["backend"], "sqlite", "sin declaración, SQLite es legítimo")
            self.config.write_text(json.dumps({"db_backend": "postgres"}), encoding="utf-8")
            with self.assertRaises(config_operativa.BaseVigenteNoAplicada) as ctx:
                config_operativa.exigir_base_vigente()
            self.assertIn("iniciar_or27_cloud.ps1", str(ctx.exception))
            estado = config_operativa.estado_almacen()
            self.assertEqual((estado["backend"], estado["origen"], estado["coherente"]), ("sqlite", "defecto", False))
        with self._entorno(OR27_DB_BACKEND="sqlite"):
            estado = config_operativa.exigir_base_vigente()
            self.assertEqual((estado["backend"], estado["origen"]), ("sqlite", "entorno"), "una elección explícita se respeta")
        self.config.write_text("{no es json", encoding="utf-8")
        with self._entorno(), self.assertRaises(ValueError):
            config_operativa.exigir_base_vigente()

    def test_el_servidor_no_arranca_en_sqlite_si_la_instalacion_declara_cloud_sql(self):
        from fastapi.testclient import TestClient

        from app import config_operativa, estado as db, server

        self.config.write_text(json.dumps({"db_backend": "postgres"}), encoding="utf-8")
        base_antes = (self.raiz / "orquestador.sqlite")
        with mock.patch.object(db, "DB", base_antes), mock.patch.object(db, "TASKS", self.raiz / "tareas"), self._entorno():
            with self.assertRaises(config_operativa.BaseVigenteNoAplicada):
                with TestClient(server.app, base_url="http://127.0.0.1:8765"):
                    pass
        self.assertFalse(base_antes.exists(), "el arranque fallido no debe crear una base vacía")

    def test_salud_dice_que_base_usa_el_proceso(self):
        from fastapi.testclient import TestClient

        from app import estado as db, server

        with mock.patch.object(db, "DB", self.raiz / "orquestador.sqlite"), mock.patch.object(db, "TASKS", self.raiz / "tareas"), \
                self._entorno(OR27_DB_BACKEND="sqlite"):
            with TestClient(server.app, base_url="http://127.0.0.1:8765") as cliente:
                almacen = cliente.get("/api/salud", headers={"Sec-Fetch-Site": "same-origin"}).json()["almacen"]
        self.assertEqual((almacen["backend"], almacen["origen"]), ("sqlite", "entorno"))
        self.assertEqual(Path(almacen["directorio_sqlite"]), self.raiz)

    def test_sin_directorio_fuera_de_onedrive_hay_error_y_no_base_vacia(self):
        from app.almacen import sqlite_gcs_sync

        base = self.raiz / "OneDrive" / "ws"
        base.mkdir(parents=True)
        limpio = {k: v for k, v in os.environ.items() if k not in ("OR27_DATA_DIR", "OR27_WORKDIR", "LOCALAPPDATA")}
        with mock.patch.dict(os.environ, limpio, clear=True):
            if os.name == "nt":
                with self.assertRaises(sqlite_gcs_sync.DirectorioDatosNoDisponible) as ctx:
                    sqlite_gcs_sync.resolver_directorio_datos_sqlite(base)
                self.assertIn("OR27_DATA_DIR", str(ctx.exception))
                self.assertFalse((base / "datos").exists())
                local = self.raiz / "local"
                with mock.patch.dict(os.environ, {"LOCALAPPDATA": str(local)}):
                    with mock.patch.object(sqlite_gcs_sync, "migrar_bases_fuera_de_onedrive", side_effect=OSError("disco lleno")), \
                            self.assertLogs("or27.almacen", level="WARNING") as registro:
                        destino = sqlite_gcs_sync.resolver_directorio_datos_sqlite(base)
                    self.assertEqual(destino, (local / "OR27" / "datos").resolve())
                    self.assertIn("disco lleno", "\n".join(registro.output), "un fallo de migración ya no se traga")
            else:
                self.assertEqual(sqlite_gcs_sync.resolver_directorio_datos_sqlite(base), base.resolve() / "datos")

    def test_un_respaldo_que_falla_queda_registrado(self):
        from app.almacen import sqlite_gcs_sync

        def subida_rota(_dir):
            raise ConnectionError("sin red hacia el bucket")

        sqlite_gcs_sync.ULTIMO_SYNC.clear()
        self.addCleanup(sqlite_gcs_sync.ULTIMO_SYNC.clear)
        with self.assertLogs("or27.almacen", level="ERROR"):
            self.assertFalse(sqlite_gcs_sync.ejecutar_registrando("push", subida_rota, self.raiz))
        self.assertTrue(sqlite_gcs_sync.ejecutar_registrando("pull", lambda _d: None, self.raiz))
        estado = sqlite_gcs_sync.estado_sqlite_gcs_sync(self.raiz, self.raiz / "orquestador.sqlite")
        self.assertFalse(estado["ultimo_push"]["ok"])
        self.assertIn("sin red", estado["ultimo_push"]["error"])
        self.assertTrue(estado["ultimo_pull"]["ok"])


class RespaldoDeLaAuditoria(unittest.TestCase):
    """I16-5.3 · La llave y las anclas se pueden llevar a otro equipo, cifradas con contraseña."""

    CONTRASENA = "frase de paso de prueba 2026"

    def setUp(self):
        from app import cumplimiento, estado as db

        self.cumplimiento = cumplimiento
        self._tmp = tempfile.TemporaryDirectory(prefix="or27-i16-resp-", ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.raiz = Path(self._tmp.name)
        for parche in (
            mock.patch.object(db, "DB", self.raiz / "base" / "orquestador.sqlite"),
            # La base de la prueba vive en un temporal; aquí interesa la custodia real en archivo, no la efímera.
            mock.patch.object(cumplimiento, "_es_almacen_temporal_prueba", return_value=False),
        ):
            parche.start()
            self.addCleanup(parche.stop)
        self._equipo("equipo-a")
        self.addCleanup(cumplimiento._AUDIT_KEY_CACHE.clear)

    def _equipo(self, nombre):
        """Cambia de "equipo": otro perfil local, sin llave ni anclas."""
        if getattr(self, "_parche_equipo", None):
            self._parche_equipo.stop()
        perfil = self.raiz / nombre
        perfil.mkdir(exist_ok=True)
        entorno = {k: v for k, v in os.environ.items() if k not in ("OR27_AUDIT_HMAC_KEY", "OR27_DB_BACKEND", "OR27_DATA_DIR")}
        entorno.update({"LOCALAPPDATA": str(perfil), "XDG_DATA_HOME": str(perfil), "OR27_AUDIT_KEY_MODE": "archivo",
                        "OR27_DB_BACKEND": "sqlite", "OR27_DATA_DIR": str(perfil / "datos")})
        self._parche_equipo = mock.patch.dict(os.environ, entorno, clear=True)
        self._parche_equipo.start()
        self.addCleanup(self._parche_equipo.stop)
        self.cumplimiento._AUDIT_KEY_CACHE.clear()

    def _sembrar_equipo_a(self):
        llave = self.cumplimiento._obtener_clave_hmac_auditoria()
        anclas = self.cumplimiento._ruta_anclas_auditoria()
        anclas.parent.mkdir(parents=True, exist_ok=True)
        anclas.write_text(json.dumps({"v": 2, "n": 7, "anclas": {"t1": {"n": 7}}}), encoding="utf-8")
        self.cumplimiento._ruta_marca_anclas().write_text("7", encoding="utf-8")
        return llave, anclas.read_text(encoding="utf-8")

    def test_ida_y_vuelta_a_un_equipo_nuevo(self):
        from app import respaldo_auditoria as ra

        llave, anclas = self._sembrar_equipo_a()
        archivo = self.raiz / "respaldo.bak"
        resumen = ra.exportar(archivo, self.CONTRASENA)
        self.assertTrue(resumen["incluye_anclas"] and resumen["incluye_marca"])
        crudo = archivo.read_text(encoding="utf-8")
        self.assertNotIn(llave.hex(), crudo, "la llave no puede ir en claro")
        self.assertNotIn(self.CONTRASENA, crudo)
        self.assertTrue(ra.comprobar(archivo, self.CONTRASENA)["misma_llave_que_este_equipo"])

        self._equipo("equipo-b")
        self.assertFalse(self.cumplimiento.ruta_llave_auditoria_persistida().is_file(), "el equipo nuevo empieza sin llave")
        resultado = ra.importar(archivo, self.CONTRASENA)
        self.assertEqual((resultado["llave"], resultado["anclas"], resultado["marca"]), ("instalada", "instaladas", "instalada"))
        self.assertEqual(self.cumplimiento._obtener_clave_hmac_auditoria(), llave)
        self.assertEqual(self.cumplimiento._ruta_anclas_auditoria().read_text(encoding="utf-8"), anclas)
        self.assertEqual(ra.importar(archivo, self.CONTRASENA)["llave"], "sin_cambios", "importar dos veces no cambia nada")

    def test_contrasena_equivocada_respaldo_alterado_y_contrasena_corta(self):
        from app import respaldo_auditoria as ra

        self._sembrar_equipo_a()
        archivo = self.raiz / "respaldo.bak"
        with self.assertRaises(ra.ErrorRespaldo):
            ra.exportar(archivo, "corta")
        ra.exportar(archivo, self.CONTRASENA)
        with self.assertRaises(ra.ErrorRespaldo):
            ra.comprobar(archivo, self.CONTRASENA + "x")
        sobre = json.loads(archivo.read_text(encoding="utf-8"))
        medio = len(sobre["cifrado"]) // 2
        sobre["cifrado"] = sobre["cifrado"][:medio] + ("A" if sobre["cifrado"][medio] != "A" else "B") + sobre["cifrado"][medio + 1:]
        archivo.write_text(json.dumps(sobre), encoding="utf-8")
        with self.assertRaises(ra.ErrorRespaldo):
            ra.comprobar(archivo, self.CONTRASENA)

    def test_no_pisa_otra_llave_salvo_que_se_fuerce_y_entonces_guarda_copia(self):
        from app import respaldo_auditoria as ra

        llave_a, _ = self._sembrar_equipo_a()
        archivo = self.raiz / "respaldo.bak"
        ra.exportar(archivo, self.CONTRASENA)

        self._equipo("equipo-c")
        llave_c = self.cumplimiento._obtener_clave_hmac_auditoria()
        self.assertNotEqual(llave_a, llave_c)
        self.assertFalse(ra.comprobar(archivo, self.CONTRASENA)["misma_llave_que_este_equipo"])
        with self.assertRaises(ra.ErrorRespaldo):
            ra.importar(archivo, self.CONTRASENA)
        self.assertEqual(self.cumplimiento._obtener_clave_hmac_auditoria(), llave_c, "un intento rechazado no cambia nada")

        self.assertEqual(ra.importar(archivo, self.CONTRASENA, forzar=True)["llave"], "reemplazada")
        self.assertEqual(self.cumplimiento._obtener_clave_hmac_auditoria(), llave_a)
        ruta = self.cumplimiento.ruta_llave_auditoria_persistida()
        self.assertEqual(len(list(ruta.parent.glob(ruta.name + ".previo-*"))), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
