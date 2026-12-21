"""Suite de verificación offline para Capacidades 6.3.1 y 6.3.2 (Rate Limiting RPM/TPM, Backoff Jitter y Circuit Breakers)."""
import os
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from . import contratos, estado as db, eventos, finops, gobierno_claves, memoria, proveedores, resiliencia, selector, server


class VerificarResiliencia(unittest.TestCase):
    def setUp(self):
        resiliencia.LIMITADOR_CUOTAS.reiniciar()
        resiliencia.CIRCUITOS.reiniciar()

    def tearDown(self):
        resiliencia.LIMITADOR_CUOTAS.reiniciar()
        resiliencia.CIRCUITOS.reiniciar()

    def test_01_rate_limiting_rpm_tpm_aislamiento_entre_tenants_y_headers_429(self):
        reloj = [100.0]
        lim = resiliencia.LimitadorCuotasTenant(ventana_s=60.0, clock=lambda: reloj[0])

        # Tenant A con límite estricto de 2 RPM y 2000 TPM
        r1 = lim.verificar_y_consumir("tenant:alfa", rpm_limit=2, tpm_limit=2000, tokens_estimados=700)
        self.assertTrue(r1["permitido"])
        self.assertEqual(r1["headers"]["X-RateLimit-Remaining-Requests"], "1")

        reloj[0] += 10.0
        r2 = lim.verificar_y_consumir("tenant:alfa", rpm_limit=2, tpm_limit=2000, tokens_estimados=700)
        self.assertTrue(r2["permitido"])
        self.assertEqual(r2["headers"]["X-RateLimit-Remaining-Requests"], "0")

        # Tercera petición dentro del mismo minuto: HTTP 429 con Retry-After exacto (50s restantes desde t=100)
        reloj[0] += 0.5
        r3 = lim.verificar_y_consumir("tenant:alfa", rpm_limit=2, tpm_limit=2000, tokens_estimados=200)
        self.assertFalse(r3["permitido"])
        self.assertEqual(r3["retry_after_s"], 50)
        self.assertEqual(r3["headers"]["Retry-After"], "50")

        # Tenant B está completamente aislado del agotamiento de Tenant A
        rb = lim.verificar_y_consumir("tenant:beta", rpm_limit=2, tpm_limit=2000, tokens_estimados=500)
        self.assertTrue(rb["permitido"])

        # Al avanzar la ventana 60s, Tenant A se recupera automáticamente, pero un exceso de TPM también dispara 429
        reloj[0] += 61.0
        r_ok = lim.verificar_y_consumir("tenant:alfa", rpm_limit=10, tpm_limit=1000, tokens_estimados=800)
        self.assertTrue(r_ok["permitido"])
        r_tpm = lim.verificar_y_consumir("tenant:alfa", rpm_limit=10, tpm_limit=1000, tokens_estimados=500)
        self.assertFalse(r_tpm["permitido"])
        self.assertIn("TPM", r_tpm["motivo"])

    def test_02_backoff_full_jitter_retry_after_y_circuit_breaker_closed_open_half_open(self):
        rng = random.Random(42)
        # Retry-After explícito tiene prioridad determinista
        self.assertAlmostEqual(resiliencia.calcular_backoff_jitter(1, retry_after="7.5", rng=rng), 7.5)

        # Full Jitter acotado por techo exponencial
        esperas = [resiliencia.calcular_backoff_jitter(3, base_s=0.5, tope_s=10.0, rng=rng) for _ in range(20)]
        self.assertTrue(all(0.0 <= w <= 2.0 for w in esperas))

        # Máquina de estados CLOSED -> OPEN -> HALF_OPEN (1 sola sonda) -> CLOSED
        reloj = [500.0]
        cb = resiliencia.GestorCircuitBreakers(failure_threshold=2, window_s=60.0, cooldown_s=30.0, clock=lambda: reloj[0])

        # Errores de contrato NO abren el circuito de infraestructura
        cb.registrar_fallo("agy:claude-opus", es_transitorio=False)
        cb.registrar_fallo("agy:claude-opus", es_transitorio=False)
        self.assertEqual(cb.estado_actual("agy:claude-opus"), "CLOSED")

        # 2 errores transitorios (429 / timeout) abren el circuito
        cb.registrar_fallo("agy:claude-opus", es_transitorio=True)
        self.assertEqual(cb.estado_actual("agy:claude-opus"), "CLOSED")
        cb.registrar_fallo("agy:claude-opus", es_transitorio=True)
        self.assertEqual(cb.estado_actual("agy:claude-opus"), "OPEN")
        self.assertEqual(cb.permite_ejecucion("agy:claude-opus"), (False, "OPEN"))

        # Tras el cooldown de 30s entra en HALF_OPEN dejando pasar UNA sola llamada sonda
        reloj[0] += 31.0
        self.assertEqual(cb.permite_ejecucion("agy:claude-opus"), (True, "HALF_OPEN"))
        self.assertEqual(cb.permite_ejecucion("agy:claude-opus"), (False, "HALF_OPEN_BUSY"))

        # Si la sonda falla, reabre inmediatamente; tras otro cooldown y éxito, cierra a CLOSED
        self.assertEqual(cb.registrar_fallo("agy:claude-opus", es_transitorio=True), "OPEN")
        reloj[0] += 31.0
        self.assertEqual(cb.permite_ejecucion("agy:claude-opus"), (True, "HALF_OPEN"))
        self.assertEqual(cb.registrar_exito("agy:claude-opus"), "CLOSED")
        self.assertEqual(cb.permite_ejecucion("agy:claude-opus"), (True, "CLOSED"))

    def test_03_failover_instantaneo_en_selector_y_http_429_en_virtual_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with (
                patch.object(db, "DB", base / "res_t3.sqlite"),
                patch.object(db, "TASKS", base / "tareas"),
                patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite", "OR27_EMBEDDINGS": "0"}, clear=False),
            ):
                db.iniciar()
                memoria.iniciar()
                eventos.asegurar_tabla_sqlite()
                finops.asegurar_tabla_finops()
                gobierno_claves.asegurar_tablas_gobierno()

                p_primario = proveedores.Ruta("agy", "1.6.1", "claude-opus-5-5-high", "claude", "claude-opus-5-5-high", {"plan": 1}, ("agy",))
                p_respaldo = proveedores.Ruta("agy", "1.6.1", "gemini-4-neon-low", "gemini", "gemini-4-neon-low", {"plan": 2}, ("agy",))

                # Si el circuito del primario está OPEN, Selector salta instantáneamente al respaldo de otra familia (0 ms)
                for _ in range(3):
                    resiliencia.CIRCUITOS.registrar_fallo(p_primario.clave, es_transitorio=True)
                self.assertEqual(resiliencia.CIRCUITOS.estado_actual(p_primario.clave), "OPEN")

                tid = db.crear("Probar failover por circuit breaker abierto")
                t = db.obtener(tid)
                invocadas = []

                def _mock_invocar(ruta, prompt, schema):
                    invocadas.append(ruta.clave)
                    return (
                        {"limite": "", "criterios": ["C1"], "pasos": [{"titulo": "P1", "instruccion": "I", "tipo": "texto", "rutas": ["x.txt"]}]},
                        ruta.canonico,
                        None,
                    )

                with (
                    patch.dict(proveedores.RUTAS, {p_primario.clave: p_primario, p_respaldo.clave: p_respaldo}, clear=True),
                    patch.object(proveedores, "invocar", side_effect=_mock_invocar),
                ):
                    _, elegido, _ = selector.Selector(t).pedir("Turno 1 · Planificación", "plan", "Prompt", contratos.PLAN, lambda x: x)

                self.assertEqual(elegido, p_respaldo.clave)
                self.assertEqual(invocadas, [p_respaldo.clave], "No debió tocar al proveedor con circuito OPEN")

                # Verificar respuesta HTTP 429 con Retry-After en FastAPI para una Virtual Key con rpm_limit=1
                vk = gobierno_claves.emitir_clave_virtual(
                    nombre="Cliente Cuota Baja",
                    tenant_id="tenant-cuota-1",
                    rpm_limit=1,
                    tpm_limit=100_000,
                )
                client = TestClient(server.app, base_url="http://127.0.0.1:8765")
                with patch.object(server, "encolar", side_effect=lambda x: {"id": x}):
                    ok_1 = client.post(
                        "/api/tareas",
                        headers={"X-OR27-Virtual-Key": vk["api_key"]},
                        json={"mensaje": "Primera tarea dentro de cuota RPM"},
                    )
                    self.assertEqual(ok_1.status_code, 200)
                    r_429 = client.post(
                        "/api/tareas",
                        headers={"X-OR27-Virtual-Key": vk["api_key"]},
                        json={"mensaje": "Segunda tarea inmediata excede 1 RPM"},
                    )
                    self.assertEqual(r_429.status_code, 429)
                    self.assertIn("Retry-After", r_429.headers)
                    self.assertEqual(r_429.headers["X-RateLimit-Limit-Requests"], "1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
