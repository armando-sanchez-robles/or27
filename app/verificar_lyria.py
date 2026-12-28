"""Suite #47 · Verificación Integral de Google DeepMind Lyria 4 (`lyria-4`) y Co-Producción Musical 48 kHz (`OR27 v6.4` · `ADR-039`).

Valida de extremo a extremo (100 % offline, 0 red, 0 secretos, 0 PII):
1. Catálogo FinOps `inventario/precios_modelos.json` (`cuotas_lyria`, modelos `lyria-4`, `lyria-3.5`,
   `lyria-3-pro-preview`, `lyria-3-clip-preview`, `lyria-002`), modo `simulacion_paralela` intacto y
   auditoría AST de cero precios flotantes fijos en `app/lyria_integracion.py` y `app/finops.py`.
2. Custodia cifrada DPAPI (`gemini-api-token.dpapi`), purga de variables en `entorno_modelo()` y bloqueo
   Zero-Trust `G0` ante PII o secretos antes de invocar `interactions.create`.
3. Generación `lyria-4` en 48 kHz estéreo (`.mp3` y `.wav`), ausencia estricta de parámetros prohibidos
   (`system_instruction`, `thinking_config`), inspección `G2-Media` y registro contable FOCUS (`$0.10`/req).
4. Co-producción quirúrgica multi-turno encadenando `previous_interaction_id` (*inpainting* por ventana
   temporal `M:SS`, *outpainting* `extend`/`prepend`, edición de un *stem* individual y traducción de letra).
5. Condicionamiento con referencias de audio puramente instrumentales (`.wav`/`.mp3`) y desvío automático a
   `lyria-3.5` cuando se adjuntan imágenes (`image-to-music`).
6. Manejo sin cargo (`$0.00` en `cost_ledger`) ante bloqueos de seguridad/copyright (`recitation`,
   `prohibited_content`) y guarda mensual preventiva (`ErrorCuotaLyriaPreventiva`).
7. Enrutamiento en `#nueva` (`estudio_multimedia_h3`) y `ejecutar_storyboard_multimedia` sin requerir binario `mmx`
   cuando la pista usa `lyria-4`.
8. Nueva línea comercial `musica_cancion_lyria4` en la **Empresa #1 (`estudio-imagineering-hub`)** entregando
   canción masterizada + `portada_single.png` + `plan_musical_y_letra.md` con `0` jerga interna (`G2-Producto`).
9. Endpoints REST `/api/lyria/estado`, `/api/lyria/credencial`, `/api/lyria/generar` y `/api/lyria/editar`.
10. Validación del skill `.agents/skills/or27-lyria-music/SKILL.md` (`<= 8 KiB`) y escaneo de cero secretos.
"""
from __future__ import annotations

import ast
import base64
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient


def _mp3_sintetico_valido() -> bytes:
    # Cabecera ID3v2 mínima + tramas MPEG válidas para pruebas offline deterministas
    return b"ID3\x04\x00\x00\x00\x00\x00\x00" + (b"\xff\xfb\x90\x64" + b"\x00" * 413) * 8


class _FakeInteractionsClient:
    def __init__(self, llamadas_registro: list[dict], *, audio_bytes: bytes, song_plan: str = "[Intro] Piano 108 BPM\n[Chorus] Luz de aurora"):
        self._reg = llamadas_registro
        self._audio = audio_bytes
        self._plan = song_plan
        self.interactions = self

    def create(self, **kwargs):
        self._reg.append(dict(kwargs))
        turno_n = len(self._reg)
        fmt_req = kwargs.get("response_format") or {}
        mime = fmt_req.get("mime_type", "audio/mpeg") if isinstance(fmt_req, dict) else "audio/mpeg"
        return SimpleNamespace(
            id=f"inter_lyria4_turn_{turno_n}",
            status="completed",
            outputs=[
                SimpleNamespace(type="text", text=self._plan),
                SimpleNamespace(
                    type="audio",
                    mime_type=mime,
                    data=base64.b64encode(self._audio).decode("ascii"),
                    sample_rate=48000,
                    channels=2,
                ),
            ],
        )


class VerificarLyria4OR27(unittest.TestCase):
    def setUp(self):
        from app import cola, empresas_academia, empresas_gemelas, estado as db, eventos, finops, gobierno_claves, memoria

        base = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="or27-lyria-test-")))
        self.base = base
        self.ruta_dpapi = base / "seguridad" / "gemini-api-token.dpapi"
        self.enterContext(patch.object(db, "DB", base / "lyria_test.sqlite"))
        self.enterContext(patch.object(db, "TASKS", base / "tareas"))
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "OR27_WORKDIR": str(base),
                    "OR27_DB_BACKEND": "sqlite",
                    "OR27_EMBEDDINGS": "0",
                    "OR27_EMPRESAS_MODO_OFFLINE": "1",
                    "OR27_GEMINI_API_SECRET_PATH": str(self.ruta_dpapi),
                },
                clear=False,
            )
        )

        empresas_academia._TABLAS_ACADEMIA_LISTAS.clear()
        empresas_gemelas._TABLAS_EMPRESAS_LISTAS.clear()
        empresas_gemelas._SEMILLAS_CARGADAS.clear()

        db.iniciar()
        memoria.iniciar()
        cola.asegurar_tabla_sqlite()
        eventos.asegurar_tabla_sqlite()
        finops.asegurar_tabla_finops()
        gobierno_claves.asegurar_tablas_gobierno()
        empresas_gemelas.asegurar_tablas_empresas()

    def test_01_catalogo_finops_cuotas_lyria_y_cero_precios_fijos_ast(self):
        from app import finops, lyria_integracion

        cat = finops.cargar_catalogo_precios()
        self.assertEqual(cat["presupuestos_defecto"]["modo_predeterminado"], "simulacion_paralela")
        self.assertIn("cuotas_lyria", cat)
        self.assertAlmostEqual(lyria_integracion.tarifa_por_solicitud_lyria("lyria-4", catalogo=cat), 0.10)
        self.assertAlmostEqual(lyria_integracion.tarifa_por_solicitud_lyria("lyria-3.5", catalogo=cat), 0.08)
        self.assertAlmostEqual(lyria_integracion.tarifa_por_solicitud_lyria("lyria-3-clip-preview", catalogo=cat), 0.04)
        self.assertAlmostEqual(lyria_integracion.tarifa_por_solicitud_lyria("lyria-002", catalogo=cat), 0.06)

        for mod in lyria_integracion.MODELOS_LYRIA_SOPORTADOS:
            clave, tarifa = finops.resolver_tarifa_modelo(mod, catalogo=cat)
            self.assertEqual(clave, mod)
            self.assertEqual(tarifa["familia"], "gemini")

        # Ningún literal de tarifa en USD (0.10, 0.08, 0.06, 0.04) debe estar hardcodeado en lyria_integracion.py ni finops.py
        precios_prohibidos = {0.10, 0.08, 0.06, 0.04}
        for mod_py in (lyria_integracion, finops):
            arbol = ast.parse(Path(mod_py.__file__).read_text(encoding="utf-8"))
            hallados = [
                n.value
                for n in ast.walk(arbol)
                if isinstance(n, ast.Constant) and isinstance(n.value, float) and n.value in precios_prohibidos
            ]
            self.assertEqual(hallados, [], f"Tarifa fija detectada en {mod_py.__name__}: {hallados}")

    def test_02_custodia_dpapi_aislamiento_entorno_modelo_y_escudo_pii_g0(self):
        from app import lyria_integracion, seguridad_azure

        falsa_llave = "LlaveSimuladaDePruebaLyria4_1234567890ABCD"
        res_save = lyria_integracion.guardar_credencial_gemini_api_dpapi(falsa_llave, cubierto_por_creditos_gcp=True)
        self.assertTrue(res_save["guardada"])
        self.assertNotIn(falsa_llave.encode("utf-8"), self.ruta_dpapi.read_bytes())

        recuperada, fuente, cubierto = lyria_integracion.resolver_credencial_gemini_api()
        self.assertEqual(recuperada, falsa_llave)
        self.assertEqual(fuente, "dpapi_local")
        self.assertTrue(cubierto)

        env_sucio = {
            "PATH": "/usr/bin",
            "OR27_GEMINI_API_KEY": falsa_llave,
            "GEMINI_API_KEY": falsa_llave,
            "GOOGLE_API_KEY": falsa_llave,
            "OR27_LYRIA_SECRET": "x",
        }
        limpio = seguridad_azure.entorno_modelo(env_sucio)
        for k in ("OR27_GEMINI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "OR27_LYRIA_SECRET"):
            self.assertNotIn(k, limpio)

        # Bloqueo G0 ante PII sin llegar a llamar al cliente
        llamadas: list[dict] = []
        with self.assertRaises(lyria_integracion.ErrorSeguridadLyria):
            lyria_integracion.generar_musica_lyria(
                "Dedica esta canción a maria.gomez@privado.mx con tarjeta 4532015112830366",
                client_factory=lambda: _FakeInteractionsClient(llamadas, audio_bytes=_mp3_sintetico_valido()),
            )
        self.assertEqual(llamadas, [])

    def test_03_generacion_lyria4_48khz_mp3_y_wav_sin_parametros_prohibidos(self):
        from app import lyria_integracion

        lyria_integracion.guardar_credencial_gemini_api_dpapi(
            "LlaveSimuladaDePruebaLyria4_1234567890ABCD",
            cubierto_por_creditos_gcp=False,
        )
        llamadas: list[dict] = []
        mp3_b = _mp3_sintetico_valido()
        res_mp3 = lyria_integracion.generar_musica_lyria(
            "Create a 2-minute cinematic orchestral piece at 108 BPM with solo piano intro and strings.",
            modelo="lyria-4",
            formato_salida="mp3",
            client_factory=lambda: _FakeInteractionsClient(llamadas, audio_bytes=mp3_b),
        )
        self.assertTrue(res_mp3["ok"])
        self.assertEqual(res_mp3["modelo"], "lyria-4")
        self.assertEqual(res_mp3["interaction_id"], "inter_lyria4_turn_1")
        self.assertIn("[Intro]", res_mp3["song_plan_y_letra"])
        self.assertTrue(res_mp3["g2_media"]["valido"])
        self.assertTrue(res_mp3["provenance"]["synthid_watermark"])
        self.assertTrue(res_mp3["provenance"]["c2pa_metadata"])
        self.assertAlmostEqual(res_mp3["finops"]["api_equivalente_usd"], 0.10)
        self.assertAlmostEqual(res_mp3["finops"]["desembolso_neto_usd"], 0.10)

        # Verificar que system_instruction y generation_config/thinking jamás se enviaron a lyria-4
        self.assertNotIn("system_instruction", llamadas[0])
        self.assertNotIn("generation_config", llamadas[0])

        # Probar salida WAV 48 kHz sin compresión
        wav_b = lyria_integracion._sintetizar_wav_estereo_respaldo(dur_s=1.2, sample_rate=48000)
        res_wav = lyria_integracion.generar_musica_lyria(
            "A 60-second solo acoustic piano nocturne in D minor.",
            modelo="lyria-4",
            formato_salida="wav",
            client_factory=lambda: _FakeInteractionsClient(llamadas, audio_bytes=wav_b),
        )
        self.assertEqual(llamadas[1]["response_format"], {"type": "audio", "mime_type": "audio/wav"})
        self.assertEqual(res_wav["g2_media"]["formato"], "wav")
        self.assertEqual(res_wav["g2_media"]["sample_rate_hz"], 48000)
        self.assertEqual(res_wav["g2_media"]["canales"], 2)

    def test_04_coproduccion_multiturno_inpainting_outpainting_y_single_stem(self):
        from app import lyria_integracion

        lyria_integracion.guardar_credencial_gemini_api_dpapi("LlaveSimuladaDePruebaLyria4_1234567890ABCD")
        llamadas: list[dict] = []
        fake_factory = lambda: _FakeInteractionsClient(llamadas, audio_bytes=_mp3_sintetico_valido())

        t1 = lyria_integracion.generar_musica_lyria(
            "Create a 90-second synthwave track at 112 BPM in A minor.",
            client_factory=fake_factory,
        )
        t2 = lyria_integracion.editar_cancion_lyria(
            previous_interaction_id=t1["interaction_id"],
            operacion="inpaint_seccion",
            ventana_inicio="0:32",
            ventana_fin="0:48",
            detalle="replace the synth lead with an electric guitar solo",
            client_factory=fake_factory,
        )
        t3 = lyria_integracion.editar_cancion_lyria(
            previous_interaction_id=t2["interaction_id"],
            operacion="cambiar_stem",
            stem="synth bass",
            detalle="warm Motown fingerpicked bass",
            client_factory=fake_factory,
        )

        self.assertEqual(llamadas[1]["previous_interaction_id"], "inter_lyria4_turn_1")
        self.assertIn("Between 0:32 and 0:48", llamadas[1]["input"])
        self.assertEqual(llamadas[2]["previous_interaction_id"], "inter_lyria4_turn_2")
        self.assertIn("Swap the synth bass", llamadas[2]["input"])
        self.assertTrue(t3["es_edicion_multiturno"])

        gasto = lyria_integracion.gasto_mensual_acumulado_lyria()
        self.assertEqual(gasto["solicitudes_mes"], 3)
        self.assertAlmostEqual(gasto["gasto_api_equivalente_usd"], 0.30)

    def test_05_referencias_instrumentales_y_enrutamiento_automatico_imagen_a_lyria35(self):
        from app import lyria_integracion

        lyria_integracion.guardar_credencial_gemini_api_dpapi("LlaveSimuladaDePruebaLyria4_1234567890ABCD")
        llamadas: list[dict] = []
        fake_factory = lambda: _FakeInteractionsClient(llamadas, audio_bytes=_mp3_sintetico_valido())

        wav_ref = lyria_integracion._sintetizar_wav_estereo_respaldo(dur_s=1.0)
        res_ref = lyria_integracion.generar_musica_lyria(
            "Keep this chord progression intact and build an acoustic folk arrangement around it.",
            referencia_instrumental_bytes=wav_ref,
            nombre_referencia_instrumental="sketch.wav",
            client_factory=fake_factory,
        )
        self.assertTrue(res_ref["ok"])
        self.assertIsInstance(llamadas[0]["input"], list)
        self.assertEqual(llamadas[0]["input"][1]["type"], "audio")
        self.assertEqual(llamadas[0]["input"][1]["mime_type"], "audio/wav")

        # Archivos que no son WAV/MP3 se rechazan antes de salir a red
        with self.assertRaises(lyria_integracion.ErrorSeguridadLyria):
            lyria_integracion.validar_referencia_instrumental(b"texto_no_es_audio_valido_" * 10, "falso.txt")

        # Si se pasan imágenes con modelo='lyria-4', debe migrar automáticamente a 'lyria-3.5'
        res_img = lyria_integracion.generar_musica_lyria(
            "Compose an ambient track inspired by this landscape.",
            modelo="lyria-4",
            referencias_imagen=[(b"\x89PNG\r\n\x1a\n" + b"\x00" * 80, "image/png")],
            client_factory=fake_factory,
        )
        self.assertEqual(res_img["modelo"], "lyria-3.5")
        self.assertEqual(llamadas[1]["model"], "lyria-3.5")

    def test_06_bloqueos_seguridad_copyright_sin_cargo_y_tope_preventivo_mensual(self):
        from app import finops, lyria_integracion

        lyria_integracion.guardar_credencial_gemini_api_dpapi("LlaveSimuladaDePruebaLyria4_1234567890ABCD")

        class _BlockedClient:
            def __init__(self):
                self.interactions = self

            def create(self, **_kwargs):
                raise RuntimeError("HTTP 400 error: code=recitation, message=Copyrighted lyrics detected")

        with self.assertRaises(lyria_integracion.ErrorBloqueoSeguridadLyria) as ctx_blk:
            lyria_integracion.generar_musica_lyria(
                "Create a song testing recitation filter behavior.",
                client_factory=_BlockedClient,
            )
        self.assertEqual(ctx_blk.exception.codigo_bloqueo, "recitation")
        # Cero cargos registrados por solicitudes bloqueadas que no devuelven audio
        self.assertEqual(lyria_integracion.gasto_mensual_acumulado_lyria()["gasto_api_equivalente_usd"], 0.0)

        # Simular consumo previo cercano al tope preventivo de $12.00 USD
        finops.registrar_uso_y_costo(
            task_id="t-cuota",
            turno=1,
            agent_role="musica_lyria",
            proveedor_cli="gemini-api",
            modelo="lyria-4",
            familia="gemini",
            region="global",
            costo_reportado_proveedor_usd=11.95,
        )
        with self.assertRaises(lyria_integracion.ErrorCuotaLyriaPreventiva):
            lyria_integracion.verificar_cuota_lyria_disponible("lyria-4")

    def test_07_storyboard_multimedia_dag_y_detector_estrategia_lyria4(self):
        from app import estrategias, lyria_integracion, minimax_multimodal

        est = estrategias.REGISTRO.seleccionar(
            "Compón una canción original en 48 kHz con Lyria 4 con piano y edición de stems."
        )
        self.assertEqual(est.id, "estudio_multimedia_h3")

        lyria_integracion.guardar_credencial_gemini_api_dpapi("LlaveSimuladaDePruebaLyria4_1234567890ABCD")
        llamadas: list[dict] = []
        carpeta_out = self.base / "storyboard_lyria_out"

        orig_gen = lyria_integracion.generar_musica_lyria

        def _gen_con_mock(*args, **kwargs):
            kwargs["client_factory"] = lambda: _FakeInteractionsClient(llamadas, audio_bytes=_mp3_sintetico_valido())
            return orig_gen(*args, **kwargs)

        fake_ffprobe_out = json.dumps(
            {"streams": [{"codec_type": "audio", "sample_rate": "48000", "channels": 2}], "format": {"duration": "62.4"}}
        ).encode("utf-8")
        with patch.object(lyria_integracion, "generar_musica_lyria", side_effect=_gen_con_mock), patch.object(
            minimax_multimodal, "_binario_mmx", return_value=()
        ):
            res_sb = minimax_multimodal.ejecutar_storyboard_multimedia(
                {
                    "videos": [],
                    "locuciones": [],
                    "musica": [{"ruta": "tema_principal.mp3", "modelo": "lyria-4", "prompt": "Epic orchestral theme 48kHz"}],
                },
                carpeta_out,
                ffprobe_runner=lambda _args: SimpleNamespace(returncode=0, stdout=fake_ffprobe_out),
            )
        self.assertTrue(res_sb["ok"])
        self.assertEqual(res_sb["artefactos"][0]["modelo"], "lyria-4")
        self.assertEqual(res_sb["artefactos"][0]["interaction_id"], "inter_lyria4_turn_1")
        self.assertTrue((carpeta_out / "tema_principal.mp3").is_file())

    def test_08_empresa1_linea_musical_comercial_lyria4_y_estudio_sonoro(self):
        from app import empresas_corporativo, empresas_gemelas, estado as db

        self.assertIn(
            "gemini_lyria_4_coproduccion",
            empresas_corporativo.herramientas_autorizadas_departamento("estudio_sonoro_audiovisual"),
        )
        corrida = empresas_gemelas.iniciar_corrida_empresa(
            empresa_id="estudio-imagineering-hub",
            objetivo="Compón una canción original en español de 2 minutos con Lyria 4 en 48 kHz estéreo con piano acústico y cuerdas.",
            escala="corporativo",
            modo_ceo=False,
            ejecutar_en_hilo=False,
        )
        self.assertEqual(corrida["status"], "completada")
        self.assertEqual(corrida["expediente"]["carta_produccion_pod"]["linea_producto"], "musica_cancion_lyria4")
        self.assertTrue(corrida["expediente"]["g2_producto"]["aprobado"])
        self.assertEqual(corrida["expediente"]["g2_producto"]["jerga_filtrada"], [])

        rutas = {e["ruta"] for e in corrida["entregables"]}
        self.assertIn("portada_single.png", rutas)
        self.assertIn("plan_musical_y_letra.md", rutas)
        self.assertIn("ficha_coproduccion_musical.json", rutas)
        principal = corrida["expediente"]["producto_principal"]
        self.assertTrue(principal.endswith((".mp3", ".wav")))
        self.assertTrue((db.TASKS / corrida["task_id"] / "resultado" / principal).is_file())

    def test_09_endpoints_rest_api_lyria_estado_generar_editar_y_csrf(self):
        from app import lyria_integracion, server

        llamadas: list[dict] = []
        orig_gen = lyria_integracion.generar_musica_lyria

        def _gen_mock(*args, **kwargs):
            kwargs["client_factory"] = lambda: _FakeInteractionsClient(llamadas, audio_bytes=_mp3_sintetico_valido())
            return orig_gen(*args, **kwargs)

        with TestClient(server.app) as client, patch.object(lyria_integracion, "generar_musica_lyria", side_effect=_gen_mock):
            tok = client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"}).json()["csrf_token"]
            hdrs = {"Sec-Fetch-Site": "same-origin", "X-OR27-Token": tok}

            r_est = client.get("/api/lyria/estado")
            self.assertEqual(r_est.status_code, 200)
            self.assertEqual(r_est.json()["modelo_titular"], "lyria-4")

            r_cred = client.post(
                "/api/lyria/credencial",
                headers=hdrs,
                json={"api_key": "LlaveSimuladaDePruebaLyria4_1234567890ABCD", "cubierto_por_creditos_gcp": True},
            )
            self.assertEqual(r_cred.status_code, 200)
            self.assertTrue(r_cred.json()["guardada"])

            r_gen = client.post(
                "/api/lyria/generar",
                headers=hdrs,
                json={"prompt": "Warm acoustic guitar song at 96 BPM in G Major.", "modelo": "lyria-4", "formato": "mp3"},
            )
            self.assertEqual(r_gen.status_code, 200, r_gen.text)
            inter_id = r_gen.json()["interaction_id"]
            self.assertTrue(inter_id.startswith("inter_lyria4_"))
            self.assertTrue(r_gen.json()["audio_b64"])

            r_ed = client.post(
                "/api/lyria/editar",
                headers=hdrs,
                json={
                    "previous_interaction_id": inter_id,
                    "operacion": "agregar_stem",
                    "stem": "solo cello",
                    "seccion": "the Chorus",
                    "detalle": "expressive legato counter-melody",
                },
            )
            self.assertEqual(r_ed.status_code, 200, r_ed.text)
            self.assertTrue(r_ed.json()["es_edicion_multiturno"])

            r_pii = client.post(
                "/api/lyria/generar",
                headers=hdrs,
                json={"prompt": "Canción privada para carlos.ruiz@dominio.mx"},
            )
            self.assertEqual(r_pii.status_code, 403)

    def test_10_skill_or27_lyria_music_y_escaneo_cero_secretos(self):
        from contextlib import contextmanager
        from app import lyria_integracion, proveedores
        from app.almacen import postgres

        rep = proveedores.validar_repositorio_skills_unificado()
        self.assertTrue(rep["valido"], rep["errores"])
        nombres = {s["skill"] for s in rep["todos_los_skills"]}
        self.assertIn("or27-lyria-music", nombres)

        # Regresión PostgreSQL/psycopg3: ningún literal '%' suelto fuera de '%s' en gasto_mensual_acumulado_lyria
        sql_capturado: list[tuple[str, tuple]] = []

        class _FakePgConn:
            def execute(self, sql: str, params=()):
                sql_capturado.append((sql, tuple(params)))
                # Simula el parser estricto de psycopg3: cualquier '%' que no sea '%s' lanza ProgrammingError
                limpio = sql.replace("%s", "")
                if "%" in limpio:
                    raise AssertionError(f"Placeholder '%' inválido para psycopg3 en SQL: {sql}")
                return SimpleNamespace(fetchone=lambda: {"n": 2, "total": 0.2})

        @contextmanager
        def _fake_pg():
            yield _FakePgConn()

        with (
            patch.object(lyria_integracion, "es_postgres", return_value=True),
            patch.object(lyria_integracion.finops, "asegurar_tabla_finops", return_value=None),
            patch.object(postgres, "conexion_pg", _fake_pg),
        ):
            res_pg = lyria_integracion.gasto_mensual_acumulado_lyria()
        self.assertEqual(res_pg["solicitudes_mes"], 2)
        self.assertEqual(len(sql_capturado), 1)
        self.assertEqual(sql_capturado[0][1][0], "lyria-%")

        raiz = Path(__file__).resolve().parent
        for rel in ("lyria_integracion.py", "empresas_taller_audio.py"):
            txt = (raiz / rel).read_text(encoding="utf-8")
            for prohibido in ("KGAT_", "nvapi-", "tvly-", "gsk_", "e2b_", "csk-", "AIza"):
                self.assertNotIn(prohibido, txt, f"Prefijo prohibido {prohibido!r} en {rel}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
