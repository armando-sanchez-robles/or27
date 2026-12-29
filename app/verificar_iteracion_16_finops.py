"""Suite offline de la Iteración 16 · Bloque 4 (I16-4.2): reserva atómica del peor caso en las bolsas de dinero.

Cada prueba reproduce un ataque que funcionaba con el patrón leer-luego-gastar:

- muchas llamadas simultáneas contra una bolsa con saldo para pocas (F2);
- una operación larga cuya reserva vencía antes de terminar (F4);
- una reserva que quedaba viva cuando la llamada fallaba;
- una MicroVM de E2B que falla después de crearse y no dejaba costo asentado (F4);
- Modal apartando solo una fracción del plazo en vez del plazo completo.

Todo corre contra una base SQLite temporal y transportes simulados: cero red y cero credenciales reales.
"""
import concurrent.futures
import copy
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from . import (
    anthropic_api,
    deepgram_integracion,
    e2b_integracion,
    estado as db,
    finops,
    modal_integracion,
    openai_api,
)

# Credenciales sintéticas construidas en tiempo de ejecución (cero llaves reales ni coincidencias estáticas)
_DUMMY_E2B_KEY = "e2" + "b_" + ("a1b2c3d4e5" * 4)
_DUMMY_MODAL_ID = "a" + "k-" + ("0" * 20) + "T1"
_DUMMY_MODAL_SEC = "a" + "s-" + ("0" * 20) + "S1"
_DUMMY_DG_HEX = "a1b2c3d4" * 5

_HILOS = 20
_OPERACIONES_QUE_CABEN = 3
_ESPERA_HILOS_S = 30.0


class _SandboxE2bSimulado:
    """MicroVM simulada: permite inyectar un fallo o una observación en mitad de la ejecución."""

    def __init__(self, *, al_ejecutar=None):
        self.sandbox_id = "sbx_i16_finops"
        self.killed = False
        self._al_ejecutar = al_ejecutar
        self.files = SimpleNamespace(write=lambda _ruta, _contenido: None)
        self.commands = SimpleNamespace(run=self._run)

    def _run(self, _cmd: str, **_kw):
        if self._al_ejecutar is not None:
            self._al_ejecutar()
        return SimpleNamespace(stdout="ok\n", stderr="", exit_code=0)

    def wait(self, _ms: int):
        return None

    def screenshot(self) -> bytes:
        return b"\x89PNG\r\n\x1a\n" + (b"\x00" * 64)

    def kill(self):
        self.killed = True


def _lanzar(mensaje: str):
    raise RuntimeError(mensaje)


class ReservasDeBolsas(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="or27_i16_finops_")
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        for parche in (
            patch.object(db, "DB", self.base / "i16_finops.sqlite"),
            patch.object(db, "TASKS", self.base / "tareas"),
            patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite", "OR27_EMBEDDINGS": "0"}, clear=False),
        ):
            parche.start()
            self.addCleanup(parche.stop)
        finops.asegurar_tabla_finops()

    # ------------------------------------------------------------------ utilidades
    def _reservas_vivas(self, proveedor: str) -> list[dict]:
        """Lee directamente la tabla de reservas; si aún no existe, no hay reservas."""
        conn = sqlite3.connect(db.DB, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            filas = conn.execute(
                "SELECT units, expires_at, created FROM connector_quota_reservations WHERE provider = ? AND status = 'reserved'",
                (proveedor,),
            ).fetchall()
            return [dict(f) for f in filas]
        except sqlite3.OperationalError:
            return []
        finally:
            conn.close()

    def _filas_ledger(self, proveedor: str) -> list[dict]:
        conn = sqlite3.connect(db.DB, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            filas = conn.execute(
                "SELECT model, api_equivalente_usd FROM cost_ledger WHERE LOWER(provider) = ?",
                (proveedor,),
            ).fetchall()
            return [dict(f) for f in filas]
        finally:
            conn.close()

    def _catalogo_con_tope(self, campo_tope: str, tope_usd: float) -> dict:
        cat = copy.deepcopy(finops.cargar_catalogo_precios())
        cat["bolsas_creditos_api"][campo_tope] = float(tope_usd)
        return cat

    def _credencial_e2b(self) -> Path:
        ruta = self.base / "e2b.dpapi"
        e2b_integracion.guardar_credencial_e2b_dpapi(_DUMMY_E2B_KEY, ruta=ruta)
        return ruta

    # ------------------------------------------------------------------ F2: concurrencia
    def test_01_veinte_hilos_contra_bolsa_con_saldo_para_tres_reservan_exactamente_tres(self):
        costo_operacion = 1.0
        cat = self._catalogo_con_tope("openai_api_tope_preventivo_usd", costo_operacion * _OPERACIONES_QUE_CABEN + 0.5)
        barrera = threading.Barrier(_HILOS)

        def _intentar(_i: int) -> dict:
            barrera.wait(timeout=_ESPERA_HILOS_S)
            return finops.reservar_bolsa_creditos_api(
                "openai-api",
                costo_peor_caso_usd=costo_operacion,
                catalogo=cat,
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=_HILOS) as pool:
            resultados = list(pool.map(_intentar, range(_HILOS)))

        permitidas = [r for r in resultados if r["permitido"]]
        self.assertEqual(len(permitidas), _OPERACIONES_QUE_CABEN)
        self.assertEqual(len({r["reserva_id"] for r in permitidas}), _OPERACIONES_QUE_CABEN)
        self.assertTrue(all(r["reservado_usd"] == costo_operacion for r in permitidas))
        self.assertTrue(all(not r["reserva_id"] and r["reservado_usd"] == 0.0 for r in resultados if not r["permitido"]))
        self.assertEqual(len(self._reservas_vivas("openai-api")), _OPERACIONES_QUE_CABEN)

        # Al liberar una, cabe exactamente una más.
        finops.liberar_reserva_cuota_conector(permitidas[0]["reserva_id"])
        self.assertTrue(finops.reservar_bolsa_creditos_api("openai-api", costo_peor_caso_usd=costo_operacion, catalogo=cat)["permitido"])
        self.assertFalse(finops.reservar_bolsa_creditos_api("openai-api", costo_peor_caso_usd=costo_operacion, catalogo=cat)["permitido"])

    def test_02_veinte_llamadas_simultaneas_a_anthropic_solo_pasan_las_que_caben(self):
        """El ataque real: 20 llamadas ven el mismo saldo y, con leer-luego-gastar, las 20 llegaban al proveedor."""
        documento = "La vigencia del contrato marco inicia el primer día del ejercicio siguiente."
        respuesta = {"content": [{"type": "text", "text": "Inicia el primer día."}], "usage": {"input_tokens": 40, "output_tokens": 12}}

        # 1) Sonda: cuánto aparta una llamada mientras está en vuelo.
        apartado: list[float] = []

        def _transporte_sonda(_payload):
            apartado.extend(float(r["units"]) for r in self._reservas_vivas("anthropic-api"))
            return respuesta

        anthropic_api.dictaminar_documento_con_citas(pregunta="¿Cuándo inicia?", documento_texto_o_pdf=documento, http_transport=_transporte_sonda)
        self.assertEqual(len(apartado), 1, "Durante la llamada debe existir exactamente una reserva viva de la bolsa.")
        costo_peor_caso = apartado[0]
        self.assertGreater(costo_peor_caso, 0.0)
        self.assertEqual(self._reservas_vivas("anthropic-api"), [])

        # 2) Bolsa con saldo para 3 llamadas y 20 hilos disparando a la vez; nadie termina hasta que todos intentaron.
        cat = self._catalogo_con_tope("anthropic_api_tope_preventivo_usd", costo_peor_caso * (_OPERACIONES_QUE_CABEN + 0.5))
        barrera = threading.Barrier(_HILOS)
        avance = threading.Semaphore(0)
        soltar = threading.Event()
        en_proveedor: list[int] = []

        def _transporte_lento(_payload):
            en_proveedor.append(1)
            avance.release()
            soltar.wait(timeout=_ESPERA_HILOS_S)
            return respuesta

        def _llamar(_i: int) -> str:
            barrera.wait(timeout=_ESPERA_HILOS_S)
            try:
                anthropic_api.dictaminar_documento_con_citas(
                    pregunta="¿Cuándo inicia?",
                    documento_texto_o_pdf=documento,
                    http_transport=_transporte_lento,
                )
                return "permitida"
            except anthropic_api.ErrorAnthropicCredits:
                avance.release()
                return "rechazada"

        with patch.object(finops, "cargar_catalogo_precios", return_value=cat):
            with concurrent.futures.ThreadPoolExecutor(max_workers=_HILOS) as pool:
                futuros = [pool.submit(_llamar, i) for i in range(_HILOS)]
                try:
                    for _ in range(_HILOS):
                        self.assertTrue(avance.acquire(timeout=_ESPERA_HILOS_S), "Un hilo no llegó ni al proveedor ni al rechazo.")
                    vivas_en_vuelo = len(self._reservas_vivas("anthropic-api"))
                finally:
                    soltar.set()
                resultados = [f.result(timeout=_ESPERA_HILOS_S) for f in futuros]

        self.assertEqual(len(en_proveedor), _OPERACIONES_QUE_CABEN, "Solo las llamadas que caben en la bolsa pueden llegar al proveedor.")
        self.assertEqual(resultados.count("permitida"), _OPERACIONES_QUE_CABEN)
        self.assertEqual(resultados.count("rechazada"), _HILOS - _OPERACIONES_QUE_CABEN)
        self.assertEqual(vivas_en_vuelo, _OPERACIONES_QUE_CABEN)
        self.assertEqual(self._reservas_vivas("anthropic-api"), [])

    # ------------------------------------------------------------------ F4: vida de la reserva
    def test_03_operacion_de_600_s_conserva_su_reserva_pasado_el_plazo_por_defecto(self):
        ttl_defecto = finops.ttl_reserva_segundos()
        plazo_operacion = 600
        self.assertLess(ttl_defecto, plazo_operacion, "La prueba necesita una operación más larga que el plazo por defecto.")
        self.assertGreater(finops.ttl_reserva_segundos(plazo_operacion), plazo_operacion)
        self.assertEqual(finops.ttl_reserva_segundos(1), ttl_defecto, "Una operación corta nunca recibe menos que el plazo por defecto.")

        tope = float(finops.valor_catalogo("bolsas_creditos_api", "e2b_hobby_tope_preventivo_usd"))
        observado: dict = {}

        def _a_mitad_de_ejecucion():
            vivas = self._reservas_vivas("e2b-sandbox")
            observado["vivas"] = vivas
            # El reloj avanza más allá del plazo por defecto mientras la MicroVM sigue corriendo.
            with patch("time.time", return_value=time.time() + ttl_defecto + 1):
                observado["uso_tras_plazo_defecto"] = finops.consultar_uso_conector_sql(
                    "e2b-sandbox", tope_preventivo=tope, metrica="api_equivalente_usd"
                )["usado"]

        sb = _SandboxE2bSimulado(al_ejecutar=_a_mitad_de_ejecucion)
        res = e2b_integracion.ejecutar_sandbox_e2b(
            "print(6 * 7)",
            timeout_s=plazo_operacion,
            ruta_secreto=self._credencial_e2b(),
            sandbox_factory=lambda _k: sb,
        )
        self.assertTrue(res["ok"])

        self.assertEqual(len(observado["vivas"]), 1)
        reserva = observado["vivas"][0]
        # La MicroVM se crea con el plazo más 30 s: esa es su vida máxima y lo que debe durar y cubrir la reserva.
        vida_max_s = plazo_operacion + 30
        self.assertGreaterEqual(reserva["expires_at"] - reserva["created"], vida_max_s)
        tarifa_seg = float(finops.valor_catalogo("cuotas_e2b", "firecracker_2vcpu_1gib_segundo_usd"))
        self.assertAlmostEqual(reserva["units"], vida_max_s * tarifa_seg, places=6)
        self.assertGreater(reserva["units"], float(finops.valor_catalogo("cuotas_e2b", "costo_minimo_sandbox_usd")))
        self.assertGreaterEqual(
            observado["uso_tras_plazo_defecto"],
            reserva["units"],
            "Pasado el plazo por defecto la reserva de la operación larga debe seguir contando.",
        )
        self.assertEqual(self._reservas_vivas("e2b-sandbox"), [])

    def test_04_e2b_desktop_y_hello_apartan_su_vida_maxima(self):
        ruta_sec = self._credencial_e2b()
        vistas: dict[str, list[dict]] = {}

        sb_desk = _SandboxE2bSimulado(al_ejecutar=lambda: vistas.__setitem__("desktop", self._reservas_vivas("e2b-sandbox")))
        e2b_integracion.ejecutar_desktop_gui_e2b("xclock &", timeout_s=300, ruta_secreto=ruta_sec, desktop_factory=lambda _k: sb_desk)
        vida_desk = 300 + 30
        tarifa_desk = float(finops.valor_catalogo("cuotas_e2b", "desktop_gui_2vcpu_4gib_segundo_usd"))
        self.assertEqual(len(vistas["desktop"]), 1)
        self.assertAlmostEqual(vistas["desktop"][0]["units"], vida_desk * tarifa_desk, places=6)
        self.assertGreaterEqual(vistas["desktop"][0]["expires_at"] - vistas["desktop"][0]["created"], vida_desk)

        sb_hello = _SandboxE2bSimulado(al_ejecutar=lambda: vistas.__setitem__("hello", self._reservas_vivas("e2b-sandbox")))
        e2b_integracion.ejecutar_ejemplo_oficial_e2b(ruta_secreto=ruta_sec, sandbox_factory=lambda _k: sb_hello)
        vida_hello = int(finops.valor_catalogo("cuotas_e2b", "timeout_defecto_segundos"))
        tarifa_core = float(finops.valor_catalogo("cuotas_e2b", "firecracker_2vcpu_1gib_segundo_usd"))
        self.assertEqual(len(vistas["hello"]), 1)
        self.assertAlmostEqual(vistas["hello"][0]["units"], vida_hello * tarifa_core, places=6)
        self.assertGreaterEqual(vistas["hello"][0]["expires_at"] - vistas["hello"][0]["created"], vida_hello)
        self.assertEqual(self._reservas_vivas("e2b-sandbox"), [])

    # ------------------------------------------------------------------ liberación al fallar
    def test_05_anthropic_libera_la_reserva_cuando_la_llamada_falla(self):
        en_vuelo: list[int] = []

        def _transporte_que_falla(_payload):
            en_vuelo.append(len(self._reservas_vivas("anthropic-api")))
            raise RuntimeError("fallo simulado del proveedor")

        with self.assertRaises(RuntimeError):
            anthropic_api.dictaminar_documento_con_citas(
                pregunta="¿Cuál es la vigencia?",
                documento_texto_o_pdf="Texto de prueba del contrato marco.",
                http_transport=_transporte_que_falla,
            )
        self.assertEqual(en_vuelo, [1], "La llamada debe viajar con su peor caso apartado.")
        self.assertEqual(self._reservas_vivas("anthropic-api"), [], "Una llamada fallida no puede dejar saldo apartado.")
        self.assertEqual(self._filas_ledger("anthropic-api"), [])

    def test_06_openai_libera_la_reserva_cuando_la_llamada_falla_y_asienta_cuando_termina(self):
        en_vuelo: list[int] = []

        def _files(op: str, _ident: str, _raw: bytes):
            return {"id": "file-efimero-i16"}

        def _responses_que_falla(_payload):
            en_vuelo.append(len(self._reservas_vivas("openai-api")))
            raise RuntimeError("fallo simulado tras subir el archivo")

        with self.assertRaises(RuntimeError):
            openai_api.ejecutar_responses_estructurado(
                prompt="Analiza el adjunto",
                esquema_json={"type": "object"},
                archivo_efimero=("muestra.pdf", b"%PDF-1.4 muestra"),
                files_transport=_files,
                responses_transport=_responses_que_falla,
            )
        self.assertEqual(en_vuelo, [1])
        self.assertEqual(self._reservas_vivas("openai-api"), [])
        self.assertEqual(self._filas_ledger("openai-api"), [])

        # Camino feliz: el costo real queda asentado y la reserva tampoco sobrevive.
        res = openai_api.ejecutar_responses_estructurado(
            prompt="Devuelve un objeto vacío",
            esquema_json={"type": "object"},
            task_id="i16-openai-ok",
            files_transport=_files,
            responses_transport=lambda _p: {"output_text": "{}", "usage": {"input_tokens": 30, "output_tokens": 4}},
        )
        self.assertIsNotNone(res["finops"])
        self.assertEqual(len(self._filas_ledger("openai-api")), 1)
        self.assertEqual(self._reservas_vivas("openai-api"), [])

    def test_07_deepgram_viaja_con_reserva_y_la_libera_si_el_transporte_falla(self):
        ruta_sec = self.base / "dg.dpapi"
        deepgram_integracion.guardar_credencial_deepgram_dpapi(_DUMMY_DG_HEX, ruta=ruta_sec)
        texto = "Hola desde OR27 con síntesis de voz."
        en_vuelo: list[list[dict]] = []

        def _transporte_que_falla(*_a, **_k):
            en_vuelo.append(self._reservas_vivas("deepgram-api"))
            raise RuntimeError("fallo simulado de red")

        with self.assertRaises(RuntimeError):
            deepgram_integracion.sintetizar_voz_aura(texto, ruta_secreto=ruta_sec, http_transport=_transporte_que_falla)
        self.assertEqual(len(en_vuelo[0]), 1)
        self.assertAlmostEqual(
            en_vuelo[0][0]["units"],
            deepgram_integracion.calcular_costo_tts_deepgram(len(texto), modelo="aura-2-selena-es"),
            places=8,
        )
        self.assertEqual(self._reservas_vivas("deepgram-api"), [])

        en_vuelo.clear()
        with self.assertRaises(RuntimeError):
            deepgram_integracion.transcribir_audio_nova3(
                b"RIFF" + (b"\x00" * 256),
                duracion_estimada_s=30.0,
                ruta_secreto=ruta_sec,
                http_transport=_transporte_que_falla,
            )
        self.assertEqual(len(en_vuelo[0]), 1)
        self.assertGreater(en_vuelo[0][0]["units"], 0.0)
        self.assertEqual(self._reservas_vivas("deepgram-api"), [])
        self.assertEqual(self._filas_ledger("deepgram-api"), [])

    # ------------------------------------------------------------------ F4: E2B fallidas que el proveedor cobra
    def test_08_e2b_que_falla_tras_crear_la_microvm_asienta_su_costo_y_sin_microvm_no(self):
        ruta_sec = self._credencial_e2b()
        minimo_sb = float(finops.valor_catalogo("cuotas_e2b", "costo_minimo_sandbox_usd"))

        # 1) La fábrica falla: nunca hubo MicroVM, nada que cobrar.
        with self.assertRaises(e2b_integracion.ErrorE2BOR27):
            e2b_integracion.ejecutar_sandbox_e2b(
                "print(1)",
                ruta_secreto=ruta_sec,
                sandbox_factory=lambda _k: _lanzar("no se pudo crear la MicroVM"),
            )
        self.assertEqual(self._filas_ledger("e2b-sandbox"), [])
        self.assertEqual(self._reservas_vivas("e2b-sandbox"), [])

        # 2) La MicroVM se crea y la ejecución falla: E2B la cobra y debe quedar una fila.
        sb_falla = _SandboxE2bSimulado(al_ejecutar=lambda: _lanzar("la ejecución se cayó dentro de la MicroVM"))
        with self.assertRaises(e2b_integracion.ErrorE2BOR27):
            e2b_integracion.ejecutar_sandbox_e2b("print(1)", ruta_secreto=ruta_sec, sandbox_factory=lambda _k: sb_falla)
        self.assertTrue(sb_falla.killed)
        filas = self._filas_ledger("e2b-sandbox")
        self.assertEqual(len(filas), 1, "Una ejecución fallida con MicroVM creada debe dejar exactamente un asiento.")
        self.assertEqual(filas[0]["model"], "e2b-firecracker-microvm")
        self.assertGreaterEqual(float(filas[0]["api_equivalente_usd"]), minimo_sb)
        self.assertEqual(self._reservas_vivas("e2b-sandbox"), [])

        # 3) El camino feliz sigue asentando una sola vez.
        res_ok = e2b_integracion.ejecutar_sandbox_e2b("print(1)", ruta_secreto=ruta_sec, sandbox_factory=lambda _k: _SandboxE2bSimulado())
        self.assertTrue(res_ok["ok"])
        self.assertGreaterEqual(res_ok["credito_consumido_usd"], minimo_sb)
        self.assertEqual(len(self._filas_ledger("e2b-sandbox")), 2)

    def test_09_e2b_desktop_y_hello_fallidos_tambien_asientan_solo_si_hubo_microvm(self):
        ruta_sec = self._credencial_e2b()

        with self.assertRaises(e2b_integracion.ErrorE2BOR27):
            e2b_integracion.ejecutar_desktop_gui_e2b("xclock &", ruta_secreto=ruta_sec, desktop_factory=lambda _k: _lanzar("sin escritorio"))
        with self.assertRaises(e2b_integracion.ErrorE2BOR27):
            e2b_integracion.ejecutar_ejemplo_oficial_e2b(ruta_secreto=ruta_sec, sandbox_factory=lambda _k: _lanzar("sin sandbox"))
        self.assertEqual(self._filas_ledger("e2b-sandbox"), [])

        sb_desk = _SandboxE2bSimulado(al_ejecutar=lambda: _lanzar("el comando gráfico falló"))
        with self.assertRaises(e2b_integracion.ErrorE2BOR27):
            e2b_integracion.ejecutar_desktop_gui_e2b("xclock &", ruta_secreto=ruta_sec, desktop_factory=lambda _k: sb_desk)
        self.assertEqual([f["model"] for f in self._filas_ledger("e2b-sandbox")], ["e2b-desktop-linux-gui"])

        sb_hello = _SandboxE2bSimulado(al_ejecutar=lambda: _lanzar("el comando de ejemplo falló"))
        with self.assertRaises(e2b_integracion.ErrorE2BOR27):
            e2b_integracion.ejecutar_ejemplo_oficial_e2b(ruta_secreto=ruta_sec, sandbox_factory=lambda _k: sb_hello)
        filas = self._filas_ledger("e2b-sandbox")
        self.assertEqual([f["model"] for f in filas], ["e2b-desktop-linux-gui", "e2b-firecracker-base"])
        # El ejemplo deja la MicroVM viva hasta su timeout por defecto: se asienta ese tiempo completo.
        vida_hello = int(finops.valor_catalogo("cuotas_e2b", "timeout_defecto_segundos"))
        tarifa_core = float(finops.valor_catalogo("cuotas_e2b", "firecracker_2vcpu_1gib_segundo_usd"))
        self.assertAlmostEqual(float(filas[1]["api_equivalente_usd"]), vida_hello * tarifa_core, places=6)

        # Camino feliz del ejemplo: un solo asiento más.
        e2b_integracion.ejecutar_ejemplo_oficial_e2b(ruta_secreto=ruta_sec, sandbox_factory=lambda _k: _SandboxE2bSimulado())
        self.assertEqual(len(self._filas_ledger("e2b-sandbox")), 3)
        self.assertEqual(self._reservas_vivas("e2b-sandbox"), [])

    # ------------------------------------------------------------------ Modal: plazo completo
    def test_10_modal_aparta_el_costo_del_plazo_completo_y_lo_libera(self):
        ruta_sec = self.base / "modal.dpapi"
        modal_integracion.guardar_credencial_modal_dpapi(_DUMMY_MODAL_ID, _DUMMY_MODAL_SEC, ruta=ruta_sec)
        plazo = 600
        en_vuelo: list[list[dict]] = []

        def _runner(**_kw):
            en_vuelo.append(self._reservas_vivas("modal-compute"))
            return {"returncode": 0, "stdout": "ok\n", "stderr": "", "duracion_s": 2.0}

        res = modal_integracion.ejecutar_sandbox_modal(
            "print('gpu')\n",
            gpu="T4",
            timeout_s=plazo,
            ruta_secreto=ruta_sec,
            sandbox_runner=_runner,
        )
        self.assertTrue(res["ok"])
        self.assertEqual(len(en_vuelo[0]), 1, "El contenedor debe arrancar con su peor caso apartado.")
        reserva = en_vuelo[0][0]
        costo_plazo_completo = modal_integracion.calcular_costo_segundos_modal(float(plazo), gpu="T4", cpu_cores=2.0, memoria_gib=4.0)
        self.assertAlmostEqual(reserva["units"], costo_plazo_completo, places=8)
        self.assertGreater(reserva["units"], res["costo_credito_modal_usd"])
        self.assertGreaterEqual(reserva["expires_at"] - reserva["created"], plazo)
        self.assertEqual(self._reservas_vivas("modal-compute"), [])
        self.assertEqual(len(self._filas_ledger("modal-compute")), 1)

        # Si el contenedor falla, la reserva tampoco queda viva.
        with self.assertRaises(modal_integracion.ErrorModalOR27):
            modal_integracion.ejecutar_sandbox_modal(
                "print('gpu')\n",
                gpu="T4",
                timeout_s=plazo,
                ruta_secreto=ruta_sec,
                sandbox_runner=lambda **_kw: _lanzar("el runner se cayó"),
            )
        self.assertEqual(self._reservas_vivas("modal-compute"), [])

    def test_11_modal_rechaza_cuando_el_plazo_completo_no_cabe_aunque_una_fraccion_si(self):
        """Con el cálculo anterior (una fracción del plazo) esta ejecución pasaba y podía rebasar el tope."""
        ruta_sec = self.base / "modal.dpapi"
        modal_integracion.guardar_credencial_modal_dpapi(_DUMMY_MODAL_ID, _DUMMY_MODAL_SEC, ruta=ruta_sec)
        plazo = 1800
        costo_plazo_completo = modal_integracion.calcular_costo_segundos_modal(float(plazo), gpu="H100", cpu_cores=2.0, memoria_gib=4.0)
        tope = float(finops.valor_catalogo("bolsas_creditos_api", "modal_starter_tope_preventivo_usd"))
        # Queda saldo para la mitad del plazo, no para el plazo completo.
        finops.registrar_uso_y_costo(
            task_id="i16-modal-previo",
            proveedor_cli="modal-compute",
            modelo="modal-sandbox-h100",
            familia="infra",
            token_source="compute",
            costo_reportado_proveedor_usd=round(tope - costo_plazo_completo / 2, 6),
            emitir_sse=False,
        )
        arrancados: list[dict] = []
        with self.assertRaises(modal_integracion.ErrorCuotaModalPreventiva):
            modal_integracion.ejecutar_sandbox_modal(
                "print('no debe correr')\n",
                gpu="H100",
                timeout_s=plazo,
                ruta_secreto=ruta_sec,
                sandbox_runner=lambda **kw: arrancados.append(kw) or {"returncode": 0, "stdout": "", "stderr": "", "duracion_s": 1.0},
            )
        self.assertEqual(arrancados, [])
        self.assertEqual(self._reservas_vivas("modal-compute"), [])

    def test_12_lyria_aparta_cada_solicitud_y_cuenta_cualquier_proveedor(self):
        """El presupuesto de Lyria se mide por modelo: las filas llegan como `vertex` o como `gemini-api`."""
        from . import lyria_integracion

        costo = lyria_integracion.tarifa_por_solicitud_lyria("lyria-4")
        cat = copy.deepcopy(finops.cargar_catalogo_precios())
        cat["cuotas_lyria"]["presupuesto_mensual_tope_preventivo_usd"] = costo * (_OPERACIONES_QUE_CABEN + 2) + costo / 2
        for proveedor in ("vertex", "gemini-api"):
            finops.registrar_uso_y_costo(
                task_id="lyria-previa", proveedor_cli=proveedor, modelo="lyria-4", familia="gemini",
                costo_reportado_proveedor_usd=costo, emitir_sse=False,
            )

        barrera = threading.Barrier(_HILOS)
        resultados: list[bool] = []
        candado = threading.Lock()

        def intento():
            barrera.wait(timeout=_ESPERA_HILOS_S)
            try:
                lyria_integracion.reservar_cuota_lyria("lyria-4", costo_solicitud_usd=costo)
                ok = True
            except lyria_integracion.ErrorCuotaLyriaPreventiva:
                ok = False
            with candado:
                resultados.append(ok)

        with patch.object(finops, "cargar_catalogo_precios", return_value=cat):
            hilos = [threading.Thread(target=intento) for _ in range(_HILOS)]
            for h in hilos:
                h.start()
            for h in hilos:
                h.join(timeout=_ESPERA_HILOS_S)
        self.assertEqual(len(resultados), _HILOS)
        self.assertEqual(sum(resultados), _OPERACIONES_QUE_CABEN, "dos filas ya asentadas más tres reservas agotan el tope")

    def test_13_lyria_libera_la_reserva_cuando_la_generacion_falla(self):
        from . import lyria_integracion

        visto = {}

        def fabrica_que_falla(*_a, **_kw):
            visto["reservas_durante_la_llamada"] = len(self._reservas_vivas("lyria"))
            raise RuntimeError("fallo simulado del cliente")

        with self.assertRaises(Exception):
            lyria_integracion.generar_musica_lyria(
                "pieza instrumental breve para piano", modelo="lyria-4", client_factory=fabrica_que_falla
            )
        self.assertEqual(visto.get("reservas_durante_la_llamada"), 1, "la llamada debe viajar con su reserva viva")
        self.assertEqual(self._reservas_vivas("lyria"), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
