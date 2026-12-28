"""Suite #57 · Iteración 16 · Cierre por rutas completas.

Cada prueba ejerce comportamiento real (sin inspeccionar texto de código fuente ni documentos).
"""
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock

from app import almacen, config_operativa


class ConfiguracionOperativa(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="or27-i16-cfg-")
        self.addCleanup(self.tmp.cleanup)
        self.ruta = Path(self.tmp.name) / "operacion.json"
        entorno = {k: v for k, v in os.environ.items() if k not in ("OR27_DB_BACKEND", "OR27_MOTOR_PRUEBAS")}
        entorno["OR27_CONFIG_OPERATIVA"] = str(self.ruta)
        parche = mock.patch.dict(os.environ, entorno, clear=True)
        parche.start()
        self.addCleanup(parche.stop)

    def test_sin_archivo_la_biblioteca_sigue_en_sqlite(self):
        self.assertEqual(config_operativa.aplicar_en_punto_de_entrada(), {})
        self.assertEqual(almacen.backend_activo(), "sqlite")

    def test_el_archivo_no_afecta_a_la_biblioteca_sin_punto_de_entrada(self):
        config_operativa.escribir(db_backend="postgres")
        self.assertEqual(almacen.backend_activo(), "sqlite")

    def test_punto_de_entrada_aplica_la_base_vigente(self):
        config_operativa.escribir(db_backend="postgres")
        self.assertEqual(config_operativa.aplicar_en_punto_de_entrada(), {"OR27_DB_BACKEND": "postgres"})
        self.assertTrue(almacen.es_postgres())

    def test_variable_de_entorno_explicita_prevalece(self):
        config_operativa.escribir(db_backend="postgres")
        os.environ["OR27_DB_BACKEND"] = "sqlite"
        self.assertEqual(config_operativa.aplicar_en_punto_de_entrada(), {})
        self.assertEqual(almacen.backend_activo(), "sqlite")

    def test_archivo_invalido_detiene_el_arranque_en_vez_de_caer_a_sqlite(self):
        self.ruta.write_text(json.dumps({"db_backend": "oracle"}), encoding="utf-8")
        with self.assertRaises(ValueError):
            config_operativa.aplicar_en_punto_de_entrada()
        self.ruta.write_text("{no es json", encoding="utf-8")
        with self.assertRaises(ValueError):
            config_operativa.aplicar_en_punto_de_entrada()

    def test_clave_desconocida_se_rechaza(self):
        with self.assertRaises(ValueError):
            config_operativa.escribir(db_dsn="postgresql://x")


class _BaseCadena(unittest.TestCase):
    """Base temporal con una cadena de cuatro eventos; sin pruebas propias."""

    def setUp(self):
        from app import cumplimiento, estado as db, eventos

        self.cumplimiento, self.db, self.eventos = cumplimiento, db, eventos
        self._tmp = tempfile.TemporaryDirectory(prefix="or27-i16-aud-", ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        raiz = Path(self._tmp.name)
        orig = (db.DB, db.TASKS)
        db.DB, db.TASKS = raiz / "orquestador.sqlite", raiz / "tareas"
        self.addCleanup(lambda: (setattr(db, "DB", orig[0]), setattr(db, "TASKS", orig[1])))
        entorno = {k: v for k, v in os.environ.items() if k not in ("OR27_DB_BACKEND", "OR27_AUDIT_HMAC_KEY", "OR27_AUDIT_KEY_MODE")}
        parche = mock.patch.dict(os.environ, entorno, clear=True)
        parche.start()
        self.addCleanup(parche.stop)
        self._limpiar_caches()
        self.addCleanup(self._limpiar_caches)
        db.iniciar()
        eventos.asegurar_tabla_sqlite(forzar=True)
        self.tid = db.crear("tarea victima de la cadena de auditoria")
        self.evs = [
            eventos.BUS.emitir(self.tid, t, p, turno=1, actor="motor")
            for t, p in (("RUN_STARTED", {"p": 1}), ("STEP_FINISHED", {"veredicto": "RECHAZADO"}),
                         ("GATE_RESOLVED", {"decision": "rechazar"}), ("RUN_FINISHED", {"fin": 1}))
        ]
        self.ancla = cumplimiento._ruta_anclas_auditoria()
        self.marca = cumplimiento._ruta_marca_anclas()

    def _limpiar_caches(self):
        self.cumplimiento._AUDIT_KEY_CACHE.clear()
        self.eventos._SQLITE_EVENT_LOG_LISTO.clear()

    def _reiniciar(self):
        """Simula un reinicio del proceso: se vuelve a ejecutar la inicialización de tablas."""
        self._limpiar_caches()
        self.eventos.asegurar_tabla_sqlite(forzar=True)

    def _crudo(self, *sentencias):
        con = sqlite3.connect(self.db.DB)
        try:
            con.execute("DROP TRIGGER IF EXISTS event_log_no_update")
            con.execute("DROP TRIGGER IF EXISTS event_log_no_delete")
            for sql, params in sentencias:
                con.execute(sql, params)
            con.commit()
        finally:
            con.close()

    def _ver(self, tid=None):
        return self.cumplimiento.verificar_integridad_event_log(tid or self.tid)

    def _motivos(self, tid=None):
        return [c.get("motivo", "HASH_NO_COINCIDE") for c in self._ver(tid)["corrupciones"]]

class AuditoriaSellada(_BaseCadena):
    """I16-1.1 a 1.3 · Los ataques que funcionaban sobre v7.1.0, reproducidos contra una base temporal."""

    def test_cadena_limpia_es_integra_desde_el_primer_evento(self):
        v = self._ver()
        self.assertTrue(v["integro"], v)
        self.assertTrue(v["ancla_externa_verificada"])
        self.assertEqual(v["garantia"], "desde_el_primer_evento")

    def test_s1_adulterar_y_marcar_orden_cero_no_se_resella_al_reiniciar(self):
        self._crudo(
            ("UPDATE event_log SET payload = ?, orden_tarea = 0 WHERE task_id = ? AND event_type = 'STEP_FINISHED'",
             (json.dumps({"veredicto": "APROBADO", "forjado": True}), self.tid)),
            ("UPDATE event_log SET payload = ? WHERE task_id = ? AND event_type = 'GATE_RESOLVED'",
             (json.dumps({"decision": "aprobar"}), self.tid)),
        )
        self._reiniciar()
        self.assertFalse(self._ver()["integro"], "El arranque no puede re-firmar filas adulteradas")
        fila = sqlite3.connect(self.db.DB).execute(
            "SELECT entry_hash FROM event_log WHERE task_id = ? AND event_type = 'STEP_FINISHED'", (self.tid,)).fetchone()
        self.assertEqual(fila[0], self.evs[1]["entry_hash"], "El arranque no debe reescribir ningún hash")

    def test_s1_fila_sin_hash_inyectada_no_se_firma_al_reiniciar(self):
        fantasma = self.db.crear("tarea fantasma")
        self._crudo(("INSERT INTO event_log (task_id, turno, event_type, actor, payload, prev_hash, entry_hash, orden_tarea, created) "
                     "VALUES (?, 1, 'RUN_FINISHED', 'motor', ?, '', '', 0, 1700000000.0)",
                     (fantasma, json.dumps({"veredicto": "APROBADO"}))))
        self._reiniciar()
        self.assertFalse(self._ver(fantasma)["integro"])

    def test_s2_truncar_y_borrar_el_documento_de_anclas(self):
        self._crudo(("DELETE FROM event_log WHERE task_id = ? AND seq > ?", (self.tid, int(self.evs[1]["seq"]))))
        self.ancla.unlink()
        self.assertEqual(self._motivos(), ["ANCLAS_BORRADAS"])

    def test_s2_truncar_y_borrar_anclas_y_marca(self):
        self._crudo(("DELETE FROM event_log WHERE task_id = ? AND seq > ?", (self.tid, int(self.evs[1]["seq"]))))
        self.ancla.unlink()
        self.marca.unlink()
        self.assertEqual(self._motivos(), ["ANCLA_EXTERNA_AUSENTE"])

    def test_s2_truncar_y_restaurar_una_copia_antigua_del_ancla(self):
        tid2 = self.db.crear("segunda tarea, solo para tener una copia antigua válida del ancla")
        e1 = self.eventos.BUS.emitir(tid2, "RUN_STARTED", {"p": 1}, turno=1, actor="motor")
        copia = self.ancla.read_text(encoding="utf-8")
        self.eventos.BUS.emitir(tid2, "RUN_FINISHED", {"p": 2}, turno=1, actor="motor")
        self._crudo(("DELETE FROM event_log WHERE task_id = ? AND seq > ?", (tid2, int(e1["seq"]))))
        self.ancla.write_text(copia, encoding="utf-8")
        self.assertEqual(self._motivos(tid2), ["ANCLAS_RETROCEDIDAS"])
        self.assertFalse(self._ver()["integro"], "Un documento de anclas retrocedido invalida todas las verificaciones")

    def test_s2_quitar_del_documento_solo_el_ancla_de_la_tarea(self):
        doc = json.loads(self.ancla.read_text(encoding="utf-8"))
        del doc["anclas"][self.tid]
        self.ancla.write_text(json.dumps(doc), encoding="utf-8")
        self.assertEqual(self._motivos(), ["ANCLAS_ADULTERADAS"])

    def test_s2_borrar_la_cadena_entera_dejando_el_ancla(self):
        self._crudo(("DELETE FROM event_log WHERE task_id = ?", (self.tid,)))
        self.assertEqual(self._motivos(), ["TRUNCAMIENTO_DETECTADO_CONTRA_ANCLA_EXTERNA"])

    def test_ancla_atrasada_se_reporta_sin_darla_por_verificada(self):
        with mock.patch.object(self.cumplimiento, "_guardar_documento_anclas", side_effect=OSError("disco lleno")):
            self.eventos.BUS.emitir(self.tid, "STEP_FINISHED", {"x": 1}, turno=1, actor="motor")
        v = self._ver()
        self.assertTrue(v["integro"], v)
        self.assertTrue(v["ancla_atrasada"])
        self.assertFalse(v["ancla_externa_verificada"])

    def test_sello_de_legado_no_reescribe_es_de_un_solo_uso_y_detecta_cambios_posteriores(self):
        legada = self.db.crear("tarea con eventos heredados sin sello vigente")
        self._crudo(
            ("INSERT INTO event_log (task_id, turno, event_type, actor, payload, prev_hash, entry_hash, orden_tarea, created) "
             "VALUES (?, 1, 'RUN_STARTED', 'motor', '{}', '', '', 0, 1700000000.0)", (legada,)),
            ("INSERT INTO event_log (task_id, turno, event_type, actor, payload, prev_hash, entry_hash, orden_tarea, created) "
             "VALUES (?, 1, 'RUN_FINISHED', 'motor', ?, '', 'hash-de-otra-llave', 0, 1700000001.0)",
             (legada, json.dumps({"veredicto": "RECHAZADO"}))),
        )
        self._reiniciar()
        self.assertFalse(self._ver(legada)["integro"])
        antes = sqlite3.connect(self.db.DB).execute("SELECT entry_hash FROM event_log WHERE task_id = ? ORDER BY seq", (legada,)).fetchall()
        ensayo = self.cumplimiento.sellar_legado_event_log(confirmar=False)
        self.assertFalse(ensayo["aplicado"])
        self.assertFalse(self._ver(legada)["integro"], "El ensayo no sella")
        res = self.cumplimiento.sellar_legado_event_log(confirmar=True)
        self.assertTrue(res["aplicado"])
        self.assertEqual(list(res["candidatas"]), [legada])
        self.assertEqual(res["omitidas"][self.tid], "INTEGRA_SIN_NECESIDAD_DE_SELLO")
        despues = sqlite3.connect(self.db.DB).execute("SELECT entry_hash FROM event_log WHERE task_id = ? ORDER BY seq", (legada,)).fetchall()
        self.assertEqual(antes, despues, "Sellar no reescribe filas")
        v = self._ver(legada)
        self.assertTrue(v["integro"], v)
        self.assertEqual(v["garantia"], "desde_el_sellado_de_legado")
        # Un evento nuevo continúa la cadena y sigue verificando
        self.eventos.BUS.emitir(legada, "STEP_FINISHED", {"x": 1}, turno=1, actor="motor")
        self.assertTrue(self._ver(legada)["integro"], self._ver(legada))
        # Segundo sellado: nada que sellar
        self.assertEqual(self.cumplimiento.sellar_legado_event_log(confirmar=True)["omitidas"][legada], "YA_SELLADA")
        # Adulterar el tramo sellado se detecta
        self._crudo(("UPDATE event_log SET payload = ? WHERE task_id = ? AND event_type = 'RUN_FINISHED'",
                     (json.dumps({"veredicto": "APROBADO"}), legada)))
        self.assertIn("LEGADO_SELLADO_ADULTERADO", self._motivos(legada))

    def test_sello_de_legado_no_blanquea_una_cadena_adulterada_despues_del_corte(self):
        legada = self.db.crear("legado real")
        self._crudo(("INSERT INTO event_log (task_id, turno, event_type, actor, payload, prev_hash, entry_hash, orden_tarea, created) "
                     "VALUES (?, 1, 'RUN_STARTED', 'motor', '{}', '', '', 0, 1700000000.0)", (legada,)))
        self.assertTrue(self.cumplimiento.sellar_legado_event_log(confirmar=True)["aplicado"])
        # Después del corte, el atacante adultera una cadena vigente e intenta "sellarla como legado"
        self._crudo(("UPDATE event_log SET payload = ? WHERE task_id = ? AND event_type = 'STEP_FINISHED'",
                     (json.dumps({"veredicto": "APROBADO"}), self.tid)))
        res = self.cumplimiento.sellar_legado_event_log([self.tid], confirmar=True)
        self.assertEqual(res["omitidas"][self.tid], "LEGADO_CERRADO")
        self.assertFalse(res["aplicado"])
        self.assertFalse(self._ver()["integro"])

    def test_s9_fallo_de_custodia_no_deja_llave_en_claro(self):
        ruta_real = self.db.DB
        with tempfile.TemporaryDirectory(prefix="or27-i16-home-") as casa:
            falso_local = Path(casa) / "lad"
            falso_local.mkdir()
            entorno = dict(os.environ, LOCALAPPDATA=str(falso_local), XDG_DATA_HOME=str(Path(casa) / "xdg"), HOME=casa, USERPROFILE=casa)
            with mock.patch.dict(os.environ, entorno, clear=True), \
                    mock.patch.object(self.cumplimiento, "_es_almacen_temporal_prueba", return_value=False):
                self.cumplimiento._AUDIT_KEY_CACHE.clear()
                if os.name == "nt":
                    from app import seguridad_azure

                    with mock.patch.object(seguridad_azure, "proteger", side_effect=OSError("DPAPI no disponible")):
                        with self.assertRaises(RuntimeError):
                            self.cumplimiento._obtener_clave_hmac_auditoria()
                else:
                    with self.assertRaises(RuntimeError):
                        self.cumplimiento._obtener_clave_hmac_auditoria()
                self.assertEqual([p for p in Path(casa).rglob("*") if p.is_file() and "key" in p.name.lower()], [])
        self.assertEqual(self.db.DB, ruta_real)


class _AlmacenFalso:
    """Bucket con retención: se puede crear y leer, nunca sobrescribir ni borrar."""

    def __init__(self):
        self.objetos: dict[str, bytes] = {}
        self.caido = False

    def crear(self, nombre, datos):
        if self.caido:
            raise ConnectionError("sin red")
        if nombre in self.objetos:
            return False
        self.objetos[nombre] = bytes(datos)
        return True

    def listar(self, prefijo):
        if self.caido:
            raise ConnectionError("sin red")
        return [n for n in self.objetos if n.startswith(prefijo)]

    def leer(self, nombre):
        if self.caido:
            raise ConnectionError("sin red")
        return self.objetos[nombre]


class AnclaRemota(_BaseCadena):
    """I16-1.2 ampliado · El ataque que el ancla local no ve: restaurar documento y marca a una copia antigua coherente."""

    def setUp(self):
        super().setUp()
        from app import ancla_remota

        self.remota, self.almacen = ancla_remota, _AlmacenFalso()

    def test_desactivada_por_defecto_y_sin_hilos_en_pruebas(self):
        self.assertFalse(self.remota.activa())
        self.assertFalse(self.remota.programar_publicacion())
        self.assertEqual(self.remota.verificar(), {"ancla_remota": "desactivada"})

    def test_publicar_es_idempotente_y_la_cadena_limpia_verifica(self):
        r1, r2 = self.remota.publicar(self.almacen), self.remota.publicar(self.almacen)
        self.assertTrue(r1["nuevo"])
        self.assertTrue(r2["publicado"])
        self.assertFalse(r2["nuevo"])
        self.assertEqual(len(self.almacen.objetos), 1)
        v = self.remota.verificar(self.almacen)
        self.assertEqual(v["ancla_remota"], "verificada", v)
        self.assertEqual(v["tareas_cubiertas"], 1)

    def test_cadena_que_crece_tras_publicar_sigue_verificando(self):
        self.remota.publicar(self.almacen)
        self.eventos.BUS.emitir(self.tid, "STEP_FINISHED", {"mas": 1}, turno=2, actor="motor")
        v = self.remota.verificar(self.almacen)
        self.assertEqual(v["ancla_remota"], "verificada", v)
        self.assertGreater(v["cambios_locales_sin_publicar"], 0)

    def test_restaurar_documento_y_marca_antiguos_tras_truncar_se_detecta(self):
        copia_doc, copia_marca = self.ancla.read_bytes(), self.marca.read_bytes()
        corte = int(self.evs[-1]["seq"])
        self.eventos.BUS.emitir(self.tid, "STEP_FINISHED", {"veredicto": "RECHAZADO", "tardio": True}, turno=2, actor="motor")
        self.remota.publicar(self.almacen)
        # El atacante borra el evento incómodo y devuelve documento y marca a la copia previa, coherente entre sí
        self._crudo(("DELETE FROM event_log WHERE task_id = ? AND seq > ?", (self.tid, corte)))
        self.ancla.write_bytes(copia_doc)
        self.marca.write_bytes(copia_marca)
        self.assertTrue(self._ver()["integro"], "Premisa: en local este retroceso coherente no se distingue")
        v = self.remota.verificar(self.almacen)
        self.assertEqual(v["ancla_remota"], "DIVERGENCIA", v)
        motivos = {h["motivo"] for h in v["hallazgos"]}
        self.assertIn("ANCLAS_LOCALES_RETROCEDIDAS_RESPECTO_DE_LA_REMOTA", motivos)
        self.assertIn("CADENA_MAS_CORTA_QUE_EL_PUNTO_REMOTO", motivos)

    def test_reescribir_la_fila_que_era_punta_se_detecta_aunque_la_cadena_crezca(self):
        self.remota.publicar(self.almacen)
        self.eventos.BUS.emitir(self.tid, "STEP_FINISHED", {"mas": 1}, turno=2, actor="motor")
        self._crudo(("UPDATE event_log SET entry_hash = ? WHERE seq = ?", ("0" * 64, int(self.evs[-1]["seq"]))))
        v = self.remota.verificar(self.almacen)
        self.assertEqual(v["ancla_remota"], "DIVERGENCIA")
        self.assertEqual([h["motivo"] for h in v["hallazgos"]], ["PUNTA_REMOTA_NO_COINCIDE_CON_LA_CADENA"])

    def test_sin_red_nunca_se_reporta_verificada(self):
        self.remota.publicar(self.almacen)
        self.almacen.caido = True
        self.assertEqual(self.remota.verificar(self.almacen)["ancla_remota"], "no_disponible")

    def test_punto_remoto_con_otra_firma_no_se_acepta(self):
        self.remota.publicar(self.almacen)
        nombre = next(iter(self.almacen.objetos))
        doc = json.loads(self.almacen.objetos[nombre])
        doc["anclas"] = {}
        self.almacen.objetos[nombre] = json.dumps(doc).encode("utf-8")
        self.assertEqual(self.remota.verificar(self.almacen)["ancla_remota"], "PUNTO_REMOTO_CON_FIRMA_INVALIDA")


class _CursorFalso:
    def __init__(self, pg):
        self.pg = pg
        self.rowcount = 0

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def executemany(self, sql, valores):
        self.pg.inserciones.append((sql, list(valores)))
        self.rowcount = len(valores)


class _ResultadoFalso:
    def __init__(self, filas):
        self._filas = filas

    def fetchall(self):
        return self._filas

    def fetchone(self):
        return self._filas[0] if self._filas else {"n": 0}


class _PgFalso:
    """Destino mínimo en memoria: registra lo que la fusión intentaría insertar."""

    def __init__(self, columnas, tareas_con_filas, tareas):
        self.columnas, self.tareas_con_filas, self.tareas = columnas, tareas_con_filas, tareas
        self.inserciones = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def transaction(self):
        return self

    def cursor(self):
        return _CursorFalso(self)

    def execute(self, sql, params=None):
        if "information_schema.columns" in sql:
            return _ResultadoFalso([{"c": c, "t": "text", "g": "NEVER"} for c in self.columnas.get(params[1], [])])
        if "SELECT DISTINCT task_id" in sql:
            tabla = sql.rsplit(".", 1)[1].strip()
            return _ResultadoFalso([{"task_id": t} for t in self.tareas_con_filas.get(tabla, [])])
        if "SELECT id FROM orquestador.tasks" in sql:
            return _ResultadoFalso([{"id": t} for t in self.tareas])
        return _ResultadoFalso([{"n": 0}])


class FusionSqliteCloudSql(unittest.TestCase):
    def test_serial_solo_copia_tareas_ausentes_sin_reutilizar_id_y_respeta_clave_foranea(self):
        from app import migrar_db_gcp

        with tempfile.TemporaryDirectory(prefix="or27-i16-fus-") as tmp:
            origen = Path(tmp) / "o.sqlite"
            con = sqlite3.connect(origen)
            con.executescript(
                """CREATE TABLE tasks(id TEXT PRIMARY KEY, status TEXT);
                   CREATE TABLE events(id INTEGER PRIMARY KEY, task_id TEXT, msg TEXT);
                   CREATE TABLE event_log(seq INTEGER PRIMARY KEY, task_id TEXT, payload TEXT, entry_hash TEXT);
                   INSERT INTO tasks VALUES('comun','completada'),('nueva','completada');
                   INSERT INTO events VALUES(1,'comun','ya esta'),(2,'nueva','falta');
                   INSERT INTO event_log VALUES(1,'comun','a','h1'),(2,'nueva','b','h2'),(3,'pseudo-sin-tarea','c','h3');"""
            )
            con.commit()
            con.close()
            pg = _PgFalso(
                columnas={"tasks": ["id", "status"], "events": ["id", "task_id", "msg"],
                          "event_log": ["seq", "task_id", "payload", "entry_hash"]},
                tareas_con_filas={"events": ["comun"], "event_log": ["comun"]},
                tareas=["comun", "nueva"],
            )
            with mock.patch.object(migrar_db_gcp.postgres, "conexion_pg", return_value=pg):
                res = migrar_db_gcp.fusionar_sqlite_en_cloud_sql(origen, aplicar=False)
        por_tabla = {sql.split()[2]: (sql, vals) for sql, vals in pg.inserciones}
        sql_ev, vals_ev = por_tabla["orquestador.events"]
        self.assertEqual(vals_ev, [("nueva", "falta")])  # ni la fila común ni el id local
        self.assertNotIn("(id,", sql_ev.replace(" ", ""))
        _, vals_log = por_tabla["orquestador.event_log"]
        self.assertEqual(vals_log, [("nueva", "b", "h2")])  # hash copiado tal cual, sin re-firmar
        self.assertEqual(res["tablas"]["event_log"]["omitidas_sin_tarea"], 1)
        self.assertFalse(res["aplicado"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
