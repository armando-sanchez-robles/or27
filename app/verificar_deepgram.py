"""Suite offline determinista para Fase 2.4: Integración Deepgram Nova-3 STT + Aura-2 TTS (`ADR-021`)."""
import io
import json
import math
import os
from pathlib import Path
import re
import struct
import tempfile
import unittest
from unittest.mock import patch
import wave

from fastapi.testclient import TestClient

from . import (
    audio,
    compuertas,
    deepgram_integracion,
    estado as db,
    finops,
    proveedores,
    seguridad_azure,
    seguridad_llm,
    server,
    verificacion_seguridad_codigo,
)

# Token sintético construido dinámicamente (jamás coincide con una llave real ni activa escáneres estáticos)
_DUMMY_DG_HEX = ("a1b2c3d4" * 5)
_DUMMY_DG_PREF = "d" + "g_" + ("SyntheticDeepgramKey01" * 2)


def _generar_wav_tono_bytes(segundos: float = 1.5, frecuencia_hz: int = 440, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    total = int(segundos * sample_rate)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        muestras = [int(12000 * math.sin(2.0 * math.pi * frecuencia_hz * i / sample_rate)) for i in range(total)]
        wf.writeframes(struct.pack(f"<{total}h", *muestras))
    return buf.getvalue()


class VerificarDeepgramIntegracion(unittest.TestCase):
    def test_01_anti_ssrf_estricto_y_validacion_credencial_deepgram(self):
        for url_ok in (
            "https://api.deepgram.com/v1/projects",
            "https://api.deepgram.com/v1/listen?model=nova-3&diarize=true",
            "https://api.deepgram.com/v1/speak?model=aura-2-selena-es&encoding=mp3",
        ):
            self.assertEqual(deepgram_integracion.validar_url_deepgram_segura(url_ok), url_ok)

        for url_mal in (
            "http://api.deepgram.com/v1/listen",
            "https://api.deepgram.com:8443/v1/listen",
            "https://169.254.169.254/v1/projects",
            "https://api.deepgram.com/v2/other",
            "https://api.deepgram.com/v1/../admin",
            "https://user:pass@api.deepgram.com/v1/projects",
            "https://evil.deepgram.com.attacker.invalid/v1/listen",
        ):
            with self.assertRaises(deepgram_integracion.ErrorSeguridadDeepgram, msg=url_mal):
                deepgram_integracion.validar_url_deepgram_segura(url_mal)

        self.assertEqual(deepgram_integracion.validar_credencial_deepgram(_DUMMY_DG_HEX), _DUMMY_DG_HEX)
        self.assertEqual(deepgram_integracion.validar_credencial_deepgram(_DUMMY_DG_PREF), _DUMMY_DG_PREF)
        for invalida in ("", "corta123", "\ufeff" + _DUMMY_DG_HEX, "con espacios " + _DUMMY_DG_HEX):
            with self.assertRaises(deepgram_integracion.ErrorDeepgramOR27):
                deepgram_integracion.validar_credencial_deepgram(invalida)

    def test_02_custodia_dpapi_y_aprovisionamiento_con_saldo_200usd(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta_sec = Path(tmp) / "deepgram.dpapi"

            def _mock_http(metodo: str, url: str, hdrs: dict, _body, **_kw):
                self.assertEqual(metodo, "GET")
                self.assertTrue(hdrs["Authorization"].startswith("Token "))
                if url.endswith("/v1/projects"):
                    return 200, {}, json.dumps({"projects": [{"project_id": "11111111-2222-3333-4444-555555555555", "name": "OR27 Audio"}]}).encode("utf-8")
                if "/balances" in url:
                    return 200, {}, json.dumps({"balances": [{"balance_id": "b1", "amount": 200.0, "units": "usd"}]}).encode("utf-8")
                raise AssertionError(f"URL inesperada: {url}")

            res = deepgram_integracion.aprovisionar_y_sellar_deepgram(
                _DUMMY_DG_HEX,
                ruta_secreto=ruta_sec,
                http_transport=_mock_http,
            )
            self.assertTrue(res["configurado"])
            self.assertTrue(res["verificado_en_vivo"])
            self.assertEqual(res["balance_verificado_usd"], 200.0)
            self.assertNotIn(_DUMMY_DG_HEX, json.dumps(res))

            leida = deepgram_integracion.obtener_credencial_deepgram(ruta=ruta_sec)
            self.assertEqual(leida["api_key"], _DUMMY_DG_HEX)
            self.assertEqual(leida["project_id"], "11111111-2222-3333-4444-555555555555")

    def test_03_escudo_dlp_l1_g0_g2_sec_sin_falso_positivo_sha1_git_y_purga_entorno(self):
        # Un hash SHA-1 normal de commit Git (40 hex) NO debe marcarse como secreto
        sha_git = "Commit verificado: 75ca7c70123456789abcdef0123456789abcdef0 en main."
        self.assertEqual(seguridad_llm.redactar_pii_y_secretos_l1(sha_git)["total_redacciones"], 0)
        self.assertFalse(compuertas.evaluar_g0(sha_git)["contiene_sensibles"])

        # Una asignación o cabecera Deepgram SÍ debe detectarse y redactarse en L1, G0 y G2-Sec
        fuga_hdr = "Cabecera expuesta Authorization: Token " + _DUMMY_DG_HEX
        red = seguridad_llm.redactar_pii_y_secretos_l1(fuga_hdr)
        self.assertGreaterEqual(red["total_redacciones"], 1)
        self.assertNotIn(_DUMMY_DG_HEX, red["texto"])
        self.assertTrue(compuertas.evaluar_g0(fuga_hdr)["contiene_sensibles"])

        cod_inseguro = "DEEPGRAM_" + "API_KEY = '" + _DUMMY_DG_HEX + "'\n"
        rep_sec = verificacion_seguridad_codigo.escanear_seguridad_entregables([{"ruta": "cliente_voz.py", "contenido": cod_inseguro}])
        self.assertFalse(rep_sec["aprobado"])
        self.assertTrue(any(h["regla"] == "SEC-SECRET-DEEPGRAM-KEY" for h in rep_sec["bloqueantes"]))

        limpio = seguridad_azure.entorno_modelo(
            {
                "PATH": "/usr/bin",
                "DEEPGRAM_API_KEY": _DUMMY_DG_HEX,
                "OR27_DEEPGRAM_SECRET_PATH": "/tmp/x",
            }
        )
        self.assertNotIn("DEEPGRAM_API_KEY", limpio)
        self.assertNotIn("OR27_DEEPGRAM_SECRET_PATH", limpio)

    def test_04_confinamiento_pii_y_strict_region_bloquean_envio_externo(self):
        with self.assertRaises(deepgram_integracion.ErrorSeguridadDeepgram):
            deepgram_integracion.auditar_seguridad_carga_deepgram(contiene_sensibles=True)
        with self.assertRaises(deepgram_integracion.ErrorSeguridadDeepgram):
            deepgram_integracion.auditar_seguridad_carga_deepgram(strict_region="us-central1")
        with self.assertRaises(deepgram_integracion.ErrorSeguridadDeepgram):
            deepgram_integracion.auditar_seguridad_carga_deepgram(texto_opcional="Contactar a paciente@clinica.mx con SSN 123-45-6789")

    def test_05_transcripcion_nova3_diarizacion_escudo_nonce_y_ledger_focus(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "dg.dpapi"
            deepgram_integracion.guardar_credencial_deepgram_dpapi(_DUMMY_DG_HEX, ruta=ruta_sec)
            wav_bytes = _generar_wav_tono_bytes(2.0)

            payload_dg = {
                "metadata": {"request_id": "req-nova3-01", "duration": 120.0, "channels": 1},
                "results": {
                    "channels": [
                        {
                            "detected_language": "es",
                            "language_confidence": 0.994,
                            "alternatives": [{"transcript": "Revisemos la arquitectura. Todo está en verde."}],
                        }
                    ],
                    "utterances": [
                        {"start": 0.4, "end": 2.1, "speaker": 0, "confidence": 0.98, "transcript": "Revisemos la arquitectura."},
                        {"start": 2.5, "end": 4.8, "speaker": 1, "confidence": 0.97, "transcript": "Todo está en verde."},
                    ],
                },
            }

            with (
                patch.object(db, "DB", base / "finops_dg.sqlite"),
                patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite"}, clear=False),
            ):
                finops.asegurar_tabla_finops()
                res = deepgram_integracion.transcribir_audio_nova3(
                    wav_bytes,
                    mime_type="audio/wav",
                    duracion_estimada_s=120.0,
                    diarizar=True,
                    task_id="tarea-dg-stt",
                    ruta_secreto=ruta_sec,
                    http_transport=lambda *_a, **_k: (200, {}, json.dumps(payload_dg).encode("utf-8")),
                )
                self.assertEqual(res["modelo"], "nova-3")
                self.assertEqual(res["hablantes_detectados"], 2)
                self.assertEqual(res["idioma"], "es")
                self.assertIn("[Hablante 0", res["transcripcion_diarizada"])
                self.assertIn("[Hablante 1", res["transcripcion_diarizada"])
                self.assertIn("<datos_no_confiables_or27", res["sobre_no_confiable"])
                self.assertEqual(res["desembolso_neto_usd"], 0.0)
                # 2 min * ($0.0052 multilingüe + $0.0020 diarización) = $0.0144
                self.assertAlmostEqual(res["costo_credito_usd"], 0.0144, places=6)

                guarda = finops.verificar_tope_bolsa_creditos_api("deepgram-api")
                self.assertAlmostEqual(guarda["consumido_mes_usd"], 0.0144, places=6)
                self.assertTrue(guarda["permitido"])

    def test_06_sintesis_aura2_tts_validacion_binaria_g2_media_y_rechazo_corrupto(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "dg.dpapi"
            deepgram_integracion.guardar_credencial_deepgram_dpapi(_DUMMY_DG_HEX, ruta=ruta_sec)
            mp3_falso_valido = b"ID3" + (b"\x00" * 128)

            with (
                patch.object(db, "DB", base / "finops_tts.sqlite"),
                patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite"}, clear=False),
            ):
                finops.asegurar_tabla_finops()
                salida_mp3 = base / "voz.mp3"
                res = deepgram_integracion.sintetizar_voz_aura(
                    "Hola desde OR27 Cloud con síntesis Aura dos.",
                    modelo="aura-2-selena-es",
                    formato="mp3",
                    ruta_salida=salida_mp3,
                    ruta_secreto=ruta_sec,
                    http_transport=lambda *_a, **_k: (200, {"dg-char-count": "44", "dg-request-id": "tts-01"}, mp3_falso_valido),
                )
                self.assertTrue(res["ok"])
                self.assertTrue(salida_mp3.is_file())
                self.assertEqual(res["caracteres"], 44)
                self.assertAlmostEqual(res["costo_credito_usd"], 44 * 0.03 / 1000.0, places=7)

                # Payload corrupto sin cabecera ID3/MPEG o RIFF debe ser bloqueado por G2-Media
                with self.assertRaises(deepgram_integracion.ErrorDeepgramOR27):
                    deepgram_integracion.sintetizar_voz_aura(
                        "Prueba de rechazo binario.",
                        formato="mp3",
                        ruta_secreto=ruta_sec,
                        http_transport=lambda *_a, **_k: (200, {}, b"NOT_AN_AUDIO_HEADER_" * 4),
                    )

    def test_07_tope_preventivo_historico_190usd_sin_caducidad_bloquea_antes_de_llamar_red(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "dg.dpapi"
            deepgram_integracion.guardar_credencial_deepgram_dpapi(_DUMMY_DG_HEX, ruta=ruta_sec)

            with (
                patch.object(db, "DB", base / "finops_cap.sqlite"),
                patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite"}, clear=False),
            ):
                finops.asegurar_tabla_finops()
                # Registrar consumo histórico de meses anteriores ($189.995 USD): al no caducar la bolsa de $200,
                # la ventana histórica (desde_ventana=0.0) debe acumularlo y cortar en $190.00 USD
                with patch("app.finops.time.time", return_value=1700000000.0):
                    finops.registrar_uso_y_costo(
                        task_id="hist-mes-anterior",
                        turno=1,
                        agent_role="multimodal",
                        proveedor_cli="deepgram-api",
                        modelo="nova-3-diarize",
                        familia="deepgram",
                        costo_reportado_proveedor_usd=189.995,
                        emitir_sse=False,
                    )
                llamado_red = False

                def _no_debe_ejecutarse(*_a, **_k):
                    nonlocal llamado_red
                    llamado_red = True
                    return 200, {}, b"{}"

                with self.assertRaises(deepgram_integracion.ErrorCuotaDeepgramPreventiva):
                    deepgram_integracion.transcribir_audio_nova3(
                        _generar_wav_tono_bytes(1.0),
                        duracion_estimada_s=120.0,  # ~$0.0144 -> proyectado > $190.00
                        ruta_secreto=ruta_sec,
                        http_transport=_no_debe_ejecutarse,
                    )
                self.assertFalse(llamado_red)

    def test_08_motor_audio_streaming_masivo_y_fallback_seguro_ante_pii(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "dg.dpapi"
            deepgram_integracion.guardar_credencial_deepgram_dpapi(_DUMMY_DG_HEX, ruta=ruta_sec)
            clip = base / "reunion.wav"
            clip.write_bytes(_generar_wav_tono_bytes(1.5))

            with (
                patch.dict(os.environ, {"OR27_DEEPGRAM_SECRET_PATH": str(ruta_sec), "OR27_DB_BACKEND": "sqlite"}, clear=False),
                patch.object(db, "DB", base / "audio_dg.sqlite"),
            ):
                finops.asegurar_tabla_finops()
                self.assertEqual(audio.limite_bytes_audio(), audio.MAX_BYTES_MASIVO)

                with patch.object(
                    deepgram_integracion,
                    "transcribir_audio_nova3",
                    return_value={
                        "transcripcion": "Acuerdo cerrado.",
                        "transcripcion_diarizada": "[Hablante 0 · 00.00s - 01.50s] Acuerdo cerrado.",
                        "segmentos": [{"inicio": 0.0, "fin": 1.5, "texto": "Acuerdo cerrado.", "hablante": 0}],
                        "hablantes_detectados": 1,
                        "idioma": "es",
                        "probabilidad_idioma": 0.99,
                    },
                ) as mock_dg:
                    info = audio.analizar(clip, base / "work", permitir_masivo_deepgram=True)
                    self.assertEqual(info["estado_transcripcion"], "completa")
                    self.assertEqual(info["transcripcion"], "Acuerdo cerrado.")
                    self.assertEqual(mock_dg.call_count, 1)

                # Si contiene_sensibles=True, audio.analizar NO debe enviar el audio a Deepgram
                with (
                    patch.object(deepgram_integracion, "transcribir_audio_nova3") as mock_dg_pii,
                    patch("app.multimodal_gcp.gcp_multimodal_disponible", return_value=(False, "desactivado_test")),
                    patch.object(audio, "_modelo", return_value=None),
                ):
                    audio.analizar(clip, base / "work_pii", permitir_masivo_deepgram=True, contiene_sensibles=True)
                    self.assertEqual(mock_dg_pii.call_count, 0)

    def test_09_endpoints_rest_deepgram_y_catalogo_v2026_12_8(self):
        cat = finops.cargar_catalogo_precios()
        self.assertGreaterEqual(cat["version_catalogo"], "2026.12.8")
        self.assertEqual(cat["cuotas_deepgram"]["creditos_sin_caducidad_usd"], 200.0)
        self.assertEqual(cat["cuotas_deepgram"]["tope_preventivo_usd"], 190.0)

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ruta_sec = base / "dg_api.dpapi"
            deepgram_integracion.guardar_credencial_deepgram_dpapi(_DUMMY_DG_HEX, project_id="proj-1", balance_verificado_usd=200.0, ruta=ruta_sec)

            with (
                patch.object(db, "DB", base / "server_dg.sqlite"),
                patch.object(db, "TASKS", base / "tareas"),
                patch.dict(
                    os.environ,
                    {"OR27_DB_BACKEND": "sqlite", "OR27_EMBEDDINGS": "0", "OR27_DEEPGRAM_SECRET_PATH": str(ruta_sec)},
                    clear=False,
                ),
            ):
                with TestClient(server.app) as client:
                    cap = client.get("/api/capacidades")
                    self.assertEqual(cap.status_code, 200)
                    csrf = client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"}).json()["csrf_token"]
                    self.assertTrue(cap.json()["deepgram"]["listo"])
                    self.assertEqual(cap.json()["deepgram"]["max_audio_mib"], 250)

                    st = client.get("/api/deepgram/estado")
                    self.assertEqual(st.status_code, 200)
                    self.assertEqual(st.json()["bolsa_creditos_usd"], 200.0)

                    with patch.object(
                        deepgram_integracion,
                        "_http_deepgram_real",
                        return_value=(200, {"dg-char-count": "18"}, b"ID3" + (b"\x00" * 64)),
                    ):
                        r_tts = client.post(
                            "/api/deepgram/tts",
                            headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": csrf},
                            json={"texto": "Prueba HTTP Aura 2", "modelo": "aura-2-selena-es", "formato": "mp3"},
                        )
                        self.assertEqual(r_tts.status_code, 200)
                        self.assertTrue(r_tts.json()["audio_base64"])

    def test_10_skill_or27_deepgram_audio_y_cero_secretos_en_repositorio(self):
        rep_skills = proveedores.validar_repositorio_skills_unificado()
        self.assertTrue(rep_skills["valido"], rep_skills["errores"])

        ruta_skill = db.ROOT / ".agents" / "skills" / "or27-deepgram-audio" / "SKILL.md"
        self.assertTrue(ruta_skill.is_file())
        txt_skill = ruta_skill.read_text(encoding="utf-8")
        self.assertTrue(txt_skill.startswith("---\n"))
        self.assertLessEqual(len(txt_skill.encode("utf-8")), 8192)

        rx_dg = re.compile(
            r"(?i)(?:\bdg_[A-Za-z0-9_-]{24,80}\b|"
            r"\b(?:DEEPGRAM_API_KEY|OR27_DEEPGRAM_API_KEY)\s*=\s*['\"][0-9a-fA-F]{32,64}['\"]|"
            r"\bAuthorization['\"]?\s*:\s*['\"]Token\s+[0-9a-fA-F]{32,64}['\"])"
        )
        excluidos = {".git", ".venv", "node_modules", "__pycache__", "datos", "tareas", "resultados"}
        for ruta in db.ROOT.rglob("*"):
            if not ruta.is_file() or any(p in excluidos for p in ruta.parts):
                continue
            if ruta.name in {".neon", ".env"} or ruta.name.startswith(".env."):
                continue
            if ruta.suffix.casefold() not in {".py", ".json", ".md", ".html", ".js", ".css", ".yaml", ".yml", ".toml", ".ps1"}:
                continue
            texto = ruta.read_text(encoding="utf-8", errors="ignore")
            self.assertIsNone(rx_dg.search(texto), f"ALERTA ZERO-TRUST: llave Deepgram detectada en {ruta.relative_to(db.ROOT)}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
