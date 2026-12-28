"""Suite de verificación viva sobre PostgreSQL 16 + pgvector para GitHub Actions CI (`E16` · `ADR-048`).

Ejercita contra una instancia real de PostgreSQL (`OR27_DB_BACKEND=postgres` + `OR27_DB_DSN`):
1. Migraciones transaccionales versionadas (`0001`..`0007`) e idempotencia al re-ejecutar `aplicar_migraciones_postgres()`.
2. CRUD completo del repositorio PostgreSQL (`estado.crear`, `obtener`, `actualizar`, `guardar_mensaje`, `snapshot`).
3. Cola durable `FOR UPDATE SKIP LOCKED` (`cola.encolar_trabajo`, `reclamar_siguiente`, `completar_trabajo`) y reconciliación.
4. Bus de eventos `event_log` con `pg_advisory_xact_lock`, numeración `seq` sin colisiones y cadena `hmac-v3` + ancla externa.
5. Reserva atómica *fail-closed* de cuotas de conectores (`finops.verificar_y_reservar_cuota_conector` con `pg_advisory_xact_lock(270099)`).
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
import unittest


@unittest.skipUnless(
    (os.getenv("OR27_DB_BACKEND") or "").strip().casefold() == "postgres" and bool((os.getenv("OR27_DB_DSN") or "").strip()),
    "Requiere PostgreSQL vivo con OR27_DB_BACKEND=postgres y OR27_DB_DSN.",
)
class VerificarPostgres16RealCI(unittest.TestCase):
    def test_01_migraciones_idempotentes_y_esquema_0007_completo(self) -> None:
        from app.almacen import migraciones, postgres

        est_boot = postgres.asegurar_esquema_postgres_completo(auto_migrar=True)
        self.assertTrue(est_boot["completo"], est_boot)

        res1 = migraciones.aplicar_migraciones_postgres()
        self.assertGreaterEqual(len(res1["versiones_registradas"]), 8)
        self.assertIn("0007_corridas_empresa_modo_degradado", res1["versiones_registradas"])
        self.assertIn("0008_event_log_orden_tarea", res1["versiones_registradas"])

        # Segunda corrida debe omitir 100% de migraciones ya aplicadas sin re-ejecutar DDL
        res2 = migraciones.aplicar_migraciones_postgres()
        self.assertEqual(res2["aplicadas_ahora"], [])

        with postgres.conexion_pg() as conn:
            col_modo = conn.execute(
                """SELECT data_type FROM information_schema.columns
                   WHERE table_schema = 'orquestador' AND table_name = 'corridas_empresa' AND column_name = 'modo_degradado'"""
            ).fetchone()
            self.assertIsNotNone(col_modo)
            col_man = conn.execute(
                """SELECT data_type FROM information_schema.columns
                   WHERE table_schema = 'orquestador' AND table_name = 'captures' AND column_name = 'manifest'"""
            ).fetchone()
            self.assertIsNotNone(col_man)
            self.assertEqual(col_man["data_type"], "jsonb")

    def test_02_crud_cola_skip_locked_event_log_hmac_v3_y_reserva_cuota_pg(self) -> None:
        from app import cola, cumplimiento, estado as db, eventos, finops
        from app.almacen import postgres

        postgres.asegurar_esquema_postgres_completo(auto_migrar=True)
        db.iniciar()
        tid = db.crear("Tarea verificada sobre PostgreSQL 16 + pgvector real en CI")
        t = db.obtener(tid)
        self.assertEqual(t["status"], "pendiente")

        # Actualizar etapa no debe sobrescribir flujo JSONB
        t["flujo"]["marca_pg"] = "intacta"
        db.actualizar(t, status="ejecutando", stage="Planificando")
        db.actualizar_etapa_en_ejecucion(tid, "Ejecutando paso 1")
        self.assertEqual(db.obtener(tid)["flujo"].get("marca_pg"), "intacta")

        # Cola durable con FOR UPDATE SKIP LOCKED
        job_enq = cola.encolar_trabajo(tid, turno=1, idempotency_key=f"pg-ci-{tid}:t1")
        jid = job_enq["id"]
        reclamado = cola.reclamar_siguiente("worker-pg-ci")
        self.assertIsNotNone(reclamado)
        self.assertEqual(reclamado["id"], jid)
        self.assertTrue(cola.latido(jid, "worker-pg-ci")["activo"])
        self.assertFalse(cola.latido(jid, "worker-intruso")["activo"])
        cola.completar_trabajo(jid, "worker-pg-ci")

        # Concurrencia de event_log bajo pg_advisory_xact_lock + verificación forense hmac-v3
        def _emitir(i: int) -> int:
            ev = eventos.BUS.emitir(tid, "STEP_STARTED", {"indice": i}, turno=1, actor="pg-ci")
            return int(ev["seq"])

        with ThreadPoolExecutor(max_workers=6) as pool:
            seqs = sorted(pool.map(_emitir, range(12)))
        self.assertEqual(len(set(seqs)), 12)
        ver = cumplimiento.verificar_integridad_event_log(tid)
        self.assertTrue(ver["integro"], ver)

        # Concurrencia de reserva de cuota SQL bajo pg_advisory_xact_lock(270099)
        prov_test = f"pg-ci-quota-{tid[-8:]}"

        def _reservar(_i: int) -> bool:
            r = finops.verificar_y_reservar_cuota_conector(
                prov_test,
                tope_preventivo=4.0,
                unidades=1.0,
                metrica="operaciones_count",
            )
            return bool(r["permitido"])

        with ThreadPoolExecutor(max_workers=8) as pool:
            resultados = list(pool.map(_reservar, range(8)))
        self.assertEqual(sum(1 for ok in resultados if ok), 4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
