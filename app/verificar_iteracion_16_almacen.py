"""Suite #58 · Iteración 16 · Almacén: migraciones, componentes del informe y spool de eventos (I16-3.4 · I16-3.5).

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
