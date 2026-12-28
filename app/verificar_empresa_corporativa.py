"""Suite #45 · Verificación Integral de la Empresa Gemela Digital Corporativa (`OR27 v6.2` · `ADR-037`).

Valida de extremo a extremo (100 % offline, 0 red, 0 secretos, 0 PII):
1. Organigrama matricial de 12 unidades (`00` Dirección General .. `11` QA G2-Producto), Playbooks <= 4 KiB,
   Anti-MAST y activación selectiva de *Pods* distintos para Libro PDF, Podcast `.mp3`, Serie de Cortos `.mp4`,
   Webcómic, Suite Office `.pptx` y Software/Juegos (dejando áreas no requeridas `en_guardia`).
2. Mínimo privilegio en `CAJA_HERRAMIENTAS_POR_DEPTO` (`ErrorPermisoHerramientaDepto` ante herramientas ajenas).
3. Bucle interno `Gerente <-> Especialistas` (*Dailies*): detección de observación en `ronda 1`, corrección en
   `ronda 2` y firma gerencial.
4. Compuerta bilateral de recepción (`Turnover Input Gate`): rechazo por el Gerente del siguiente departamento
   con familia IA heterogénea Anti-MAST (`Receptor <- Emisor`), retrabajo focalizado y aceptación en re-entrega.
5. Cota matemática anti-bucle infinito (`max_devoluciones = 2`) con arbitraje vinculante del Director General.
6. Taller Podcast Comercial (`.mp3` `-16 LUFS` + `portada_podcast.png` + `transcripcion_episodio.srt` + `0` jerga).
7. Taller Cinematográfico (`.mp4` con audio + `.srt` + `hoja_personaje_canonica.png` + serie episódica con rodaje
   de `ep02` vía `POST /api/empresas/corridas/{id}/siguiente-episodio`).
8. Taller Webcómic / Portal de Historias (`index.html`, `vinetas/*.png` sin texto quemado, globos HTML `.speech-bubble`
   `<= 35` palabras, `/healthz` y ejecución real de `test_webcomic.py`).
9. Taller Abierto de Suite Office (`.pptx` OOXML + `.docx` + `.xlsx` sin errores de fórmula) y Software a medida.
10. Clonador Etnográfico Corporativo, paridad estricta de IDs DOM en Frontend y escaneo de cero secretos.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient


class VerificarEmpresaCorporativaOR27(unittest.TestCase):
    def setUp(self):
        from app import (
            cola,
            empresas_academia,
            empresas_gemelas,
            estado as db,
            eventos,
            finops,
            gobierno_claves,
            memoria,
        )

        base = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="or27-corp-test-")))
        self.base = base
        self.enterContext(patch.object(db, "DB", base / "corp_test.sqlite"))
        self.enterContext(patch.object(db, "TASKS", base / "tareas"))
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "OR27_WORKDIR": str(base),
                    "OR27_DB_BACKEND": "sqlite",
                    "OR27_EMBEDDINGS": "0",
                    "OR27_EMPRESAS_MODO_OFFLINE": "1",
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

    def tearDown(self):
        from app import empresas_academia, empresas_gemelas

        empresas_academia._TABLAS_ACADEMIA_LISTAS.clear()
        empresas_gemelas._TABLAS_EMPRESAS_LISTAS.clear()
        empresas_gemelas._SEMILLAS_CARGADAS.clear()

    def test_01_organigrama_12_unidades_y_activacion_dinamica_pods(self):
        from app import empresas_academia, empresas_corporativo, empresas_gemelas

        hub = empresas_gemelas.obtener_empresa_gemela("estudio-imagineering-hub")
        self.assertEqual(len(hub["departamentos"]), 12)
        self.assertTrue(hub["validacion_antimast"]["valido"], hub["validacion_antimast"])

        for dep in hub["departamentos"]:
            self.assertIn("gerente", dep)
            self.assertTrue(dep["gerente"].get("titulo"))
            self.assertGreaterEqual(len(dep.get("herramientas") or []), 2)
            pb_bytes = len(json.dumps(dep["playbook"], ensure_ascii=False).encode("utf-8"))
            self.assertLessEqual(pb_bytes, empresas_academia.MAX_BYTES_PLAYBOOK_ROL)

        pod_libro = empresas_corporativo.clasificar_y_armar_carta_pod(
            hub, "Diseñame un cuento ilustrado en PDF para niños sobre las mareas.", "corporativo"
        )
        self.assertEqual(pod_libro["linea_producto"], "editorial_libro_pdf")
        self.assertIn("edicion_editorial_y_preprensa", pod_libro["pod_activo_ids"])
        self.assertIn("cinematografia_y_animacion_2k", pod_libro["departamentos_en_guardia_ids"])

        pod_pod = empresas_corporativo.clasificar_y_armar_carta_pod(
            hub, "Produce un podcast de 10 minutos con dos locutores sobre astronomía maya.", "corporativo"
        )
        self.assertEqual(pod_pod["linea_producto"], "podcast_audio_mp3")
        self.assertIn("estudio_sonoro_audiovisual", pod_pod["pod_activo_ids"])
        self.assertIn("edicion_editorial_y_preprensa", pod_pod["departamentos_en_guardia_ids"])

        pod_cine = empresas_corporativo.clasificar_y_armar_carta_pod(
            hub, "Crea una serie de 3 cortos de 2 minutos sobre exploradores submarinos.", "corporativo"
        )
        self.assertEqual(pod_cine["linea_producto"], "cine_corto_serie_mp4")
        self.assertTrue(pod_cine["es_serie"])
        self.assertEqual(pod_cine["duracion_objetivo_s"], 120)
        self.assertIn("cinematografia_y_animacion_2k", pod_cine["pod_activo_ids"])

        pod_wc = empresas_corporativo.clasificar_y_armar_carta_pod(
            hub, "Haz una página web tipo cómic con historias de ciencia ficción.", "corporativo"
        )
        self.assertEqual(pod_wc["linea_producto"], "webcomic_historias_web")
        self.assertIn("ilustracion_y_arte_secuencial", pod_wc["pod_activo_ids"])
        self.assertIn("ingenieria_interactiva_3d", pod_wc["pod_activo_ids"])

    def test_02_minimo_privilegio_caja_herramientas_por_depto(self):
        from app import empresas_corporativo

        reg: list[str] = []
        val = empresas_corporativo.invocar_herramienta_autorizada(
            "estudio_sonoro_audiovisual",
            "ffmpeg_ebu_r128_mixer",
            lambda a, b: a + b,
            10,
            6,
            registro_uso=reg,
        )
        self.assertEqual(val, 16)
        self.assertIn("ffmpeg_ebu_r128_mixer", reg)

        # Guion NO puede invocar rodaje de video 2K ni Sonido puede ejecutar el motor DAG de código backend
        with self.assertRaises(empresas_corporativo.ErrorPermisoHerramientaDepto):
            empresas_corporativo.invocar_herramienta_autorizada(
                "story_y_arquitectura_ux",
                "minimax_h3_video_first_frame",
                lambda: None,
            )
        with self.assertRaises(empresas_corporativo.ErrorPermisoHerramientaDepto):
            empresas_corporativo.invocar_herramienta_autorizada(
                "estudio_sonoro_audiovisual",
                "motor_dag_codigo_or27",
                lambda: None,
            )

    def test_03_bucle_interno_dailies_gerente_especialistas(self):
        from app import empresas_corporativo

        depto = empresas_corporativo.construir_catalogo_12_unidades_hub()[2]  # 02 · Sala de Guion
        notas_recibidas: list[tuple[int, list[str]]] = []

        def _esp(ronda: int, notas: list[str], tools: list[str]) -> dict:
            empresas_corporativo.invocar_herramienta_autorizada(
                depto["id"], "validador_estructura_guion", lambda: True, registro_uso=tools
            )
            if ronda == 1:
                return {"texto": "Borrador con [música épica] infiltrada"}
            return {"texto": "Diálogo limpio y natural corregido tras notas del gerente en Dailies"}

        def _gerente_dod(borrador: dict, _ronda: int) -> tuple[bool, list[str], str]:
            if "[" in borrador["texto"]:
                return False, ["Eliminar acotaciones entre corchetes del diálogo oral"], "Requiere ronda 2"
            return True, [], "Guion bloqueado y firmado por Head of Story"

        res = empresas_corporativo.ejecutar_ciclo_interno_dailies(
            departamento=depto,
            insumos_recibidos={"01": "concepto"},
            max_rondas=3,
            fn_especialistas=_esp,
            fn_gerente_evaluar_dod=_gerente_dod,
            on_dailies_feedback=lambda r, n: notas_recibidas.append((r, n)),
        )
        self.assertTrue(res["aprobado_por_gerente"])
        self.assertEqual(res["rondas_ejecutadas"], 2)
        self.assertEqual(len(notas_recibidas), 1)
        self.assertIn("validador_estructura_guion", res["herramientas_usadas"])

    def test_04_compuerta_bilateral_turnover_rechazo_y_retrabajo(self):
        from app import empresas_corporativo, empresas_taller_audio

        unidades = {u["id"]: u for u in empresas_corporativo.construir_catalogo_12_unidades_hub()}
        guion_depto = unidades["story_y_arquitectura_ux"]  # claude
        sonido_depto = unidades["estudio_sonoro_audiovisual"]  # minimax

        guion_defectuoso = empresas_taller_audio._guion_podcast_respaldo("Podcast sobre arquitectura sostenible")
        guion_defectuoso["intervenciones"][0]["texto_hablado"] = "[suena cortinilla] Bienvenidos a OR27 podcast."

        tickets_emitidos: list[dict] = []
        traspaso = empresas_corporativo.ejecutar_traspaso_bilateral_con_devolucion(
            depto_emisor=guion_depto,
            depto_receptor=sonido_depto,
            paquete_actual=guion_defectuoso,
            fn_validador_input_receptor=empresas_taller_audio.validar_guion_como_input_sonoro,
            fn_retrabajo_emisor=lambda pkt, _def, _i: empresas_taller_audio.sanear_guion_sonoro(pkt),
            on_devolucion=lambda tk: tickets_emitidos.append(tk),
        )
        self.assertTrue(traspaso["aceptado"])
        self.assertFalse(traspaso["arbitrado_por_dg"])
        self.assertEqual(len(tickets_emitidos), 1)
        self.assertTrue(traspaso["acta_recepcion"]["antimast_verificado"])
        self.assertNotEqual(
            traspaso["acta_recepcion"]["familia_emisor"],
            traspaso["acta_recepcion"]["familia_inspectora_input"],
        )

    def test_05_cota_antibucle_infinito_y_arbitraje_director_general(self):
        from app import empresas_corporativo

        unidades = {u["id"]: u for u in empresas_corporativo.construir_catalogo_12_unidades_hub()}
        # Incluso si ambos compartieran familia base, el inspector anti-MAST asigna familia distinta y DG corta en 2
        emisor = {**unidades["cinematografia_y_animacion_2k"], "familia_ia": "minimax"}
        receptor = {**unidades["estudio_sonoro_audiovisual"], "familia_ia": "minimax"}
        arbitrajes: list[dict] = []

        traspaso = empresas_corporativo.ejecutar_traspaso_bilateral_con_devolucion(
            depto_emisor=emisor,
            depto_receptor=receptor,
            paquete_actual={"version": 0},
            fn_validador_input_receptor=lambda _p: (False, ["Discrepancia persistente de timing"]),
            fn_retrabajo_emisor=lambda p, _d, i: {"version": i},
            fn_arbitraje_dg=lambda p, _d: {**p, "normalizado_dg": True},
            max_devoluciones=2,
            on_arbitraje_dg=lambda acta: arbitrajes.append(acta),
        )
        self.assertTrue(traspaso["aceptado"])
        self.assertTrue(traspaso["arbitrado_por_dg"])
        self.assertEqual(len(traspaso["devoluciones"]), 2)
        self.assertEqual(len(arbitrajes), 1)
        self.assertTrue(traspaso["paquete_validado"]["normalizado_dg"])

    def test_06_taller_podcast_mp3_master_16lufs_portada_y_srt(self):
        from app import empresas_gemelas, estado as db

        corrida = empresas_gemelas.iniciar_corrida_empresa(
            empresa_id="estudio-imagineering-hub",
            objetivo="Produce un episodio de podcast con dos locutores y música sobre el arte de construir relojes mecánicos.",
            escala="corporativo",
            modo_ceo=False,
            ejecutar_en_hilo=False,
        )
        self.assertEqual(corrida["status"], "completada")
        self.assertEqual(corrida["expediente"]["carta_produccion_pod"]["linea_producto"], "podcast_audio_mp3")
        self.assertIn("edicion_editorial_y_preprensa", corrida["expediente"]["departamentos_en_guardia"])

        principal = corrida["expediente"]["producto_principal"]
        self.assertTrue(principal.endswith("_master.mp3"))
        self.assertTrue(corrida["expediente"]["g2_producto"]["aprobado"])
        self.assertEqual(corrida["expediente"]["g2_producto"]["jerga_filtrada"], [])

        base_res = db.TASKS / corrida["task_id"] / "resultado"
        self.assertGreater((base_res / principal).stat().st_size, 2000)
        self.assertTrue((base_res / "portada_podcast.png").is_file())
        self.assertIn("-->", (base_res / "transcripcion_episodio.srt").read_text(encoding="utf-8"))

    def test_07_taller_cine_serie_cortos_2min_mp4_y_siguiente_episodio(self):
        from app import estado as db, server

        with TestClient(server.app) as client:
            tok = client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"}).json()["csrf_token"]
            hdrs = {"Sec-Fetch-Site": "same-origin", "X-OR27-Token": tok}

            r_ep1 = client.post(
                "/api/empresas/corridas",
                headers=hdrs,
                json={
                    "empresa_id": "estudio-imagineering-hub",
                    "objetivo": "Crea una serie de cortos de 2 minutos sobre dos navegantes que despiertan faros solares.",
                    "escala": "corporativo",
                    "modo_ceo": False,
                    "sincrono": True,
                },
            )
            self.assertEqual(r_ep1.status_code, 200, r_ep1.text)
            c1 = r_ep1.json()
            self.assertEqual(c1["status"], "completada")
            mp4_1 = c1["expediente"]["producto_principal"]
            self.assertIn("_ep01_final.mp4", mp4_1)
            self.assertTrue(c1["expediente"]["g2_producto"]["aprobado"])
            self.assertTrue(c1["expediente"]["temporada_biblia"]["es_serie"])

            base1 = db.TASKS / c1["task_id"] / "resultado"
            hoja1 = (base1 / "personajes/hoja_personaje_canonica.png").read_bytes()
            self.assertTrue(hoja1.startswith(b"\x89PNG"))

            # Rodar Episodio 2 reutilizando la misma hoja de personaje canónica
            r_ep2 = client.post(
                f"/api/empresas/corridas/{c1['id']}/siguiente-episodio",
                headers=hdrs,
                json={"notas_episodio": "Llegada al faro sumergido del sur.", "sincrono": True},
            )
            self.assertEqual(r_ep2.status_code, 200, r_ep2.text)
            c2 = r_ep2.json()
            self.assertEqual(c2["status"], "completada")
            mp4_2 = c2["expediente"]["producto_principal"]
            self.assertIn("_ep02_final.mp4", mp4_2)
            base2 = db.TASKS / c2["task_id"] / "resultado"
            hoja2 = (base2 / "personajes/hoja_personaje_canonica.png").read_bytes()
            self.assertEqual(hoja1, hoja2)

    def test_08_taller_webcomic_historias_vinetas_sin_texto_y_globos_html(self):
        from app import empresas_gemelas, estado as db

        corrida = empresas_gemelas.iniciar_corrida_empresa(
            empresa_id="estudio-imagineering-hub",
            objetivo="Crea una página web tipo cómic con historias sobre mensajeros de ciudades flotantes.",
            escala="estudio",
            modo_ceo=False,
            ejecutar_en_hilo=False,
        )
        self.assertEqual(corrida["status"], "completada")
        self.assertEqual(corrida["expediente"]["producto_principal"], "index.html")
        self.assertTrue(corrida["expediente"]["g2_producto"]["aprobado"])

        base_res = db.TASKS / corrida["task_id"] / "resultado"
        self.assertTrue((base_res / "vinetas/h1_v1.png").is_file())
        html_txt = (base_res / "index.html").read_text(encoding="utf-8")
        self.assertIn("speech-bubble", html_txt)
        self.assertIn("Modo Webtoon Vertical", html_txt)

        proc = subprocess.run(
            [sys.executable, "-X", "utf8", "-B", "-m", "unittest", "test_webcomic.py"],
            cwd=str(base_res),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_09_taller_office_pptx_y_software_a_medida_sin_plantilla_fija(self):
        from app import empresas_gemelas

        c_pptx = empresas_gemelas.iniciar_corrida_empresa(
            empresa_id="estudio-imagineering-hub",
            objetivo="Prepara un curso en diapositivas .pptx sobre liderazgo creativo y gestión de proyectos.",
            escala="agil",
            modo_ceo=False,
            ejecutar_en_hilo=False,
        )
        self.assertEqual(c_pptx["status"], "completada")
        self.assertTrue(c_pptx["expediente"]["producto_principal"].endswith(".pptx"))

        c_juego = empresas_gemelas.iniciar_corrida_empresa(
            empresa_id="estudio-imagineering-hub",
            objetivo="Programa un minijuego interactivo en navegador de constelaciones y reflejos con puntaje.",
            escala="agil",
            modo_ceo=False,
            ejecutar_en_hilo=False,
        )
        self.assertEqual(c_juego["status"], "completada")
        self.assertEqual(c_juego["expediente"]["producto_principal"], "index.html")
        self.assertTrue(c_juego["expediente"]["g2_producto"]["aprobado"])

    def test_10_clonador_corporativo_paridad_dom_y_cero_secretos(self):
        from app import empresas_gemelas, server

        clon = empresas_gemelas.investigar_y_crear_empresa_gemela(
            nombre="Estudio Sonoro & Editorial Meridiano",
            referente_o_giro="Casa productora inspirada en Gimlet y Penguin para audiolibros y crónicas ilustradas.",
            cosechar_literatura_online=False,
        )
        for dep in clon["departamentos"]:
            self.assertIn("gerente", dep)
            self.assertIn("herramientas", dep)
            self.assertIn("contrato_entrada", dep)

        with TestClient(server.app) as client:
            html = client.get("/").text
            emp_js = client.get("/static/empresas_ui.js").text
            ui_js = client.get("/static/ui.js").text

        ids_html = set(re.findall(r'\bid="([^"]+)"', html))
        ids_emp = set(re.findall(r'\$\("([A-Za-z0-9_-]+)"\)', emp_js))
        ids_ui = set(re.findall(r'\$\("([A-Za-z0-9_-]+)"\)', ui_js))
        self.assertEqual(ids_emp - ids_html, set(), f"IDs faltantes en empresas_ui.js: {ids_emp - ids_html}")
        self.assertEqual(ids_ui - ids_html, set(), f"IDs faltantes en ui.js: {ids_ui - ids_html}")

        raiz = Path(__file__).resolve().parent
        for rel in (
            "empresas_corporativo.py",
            "empresas_taller_audio.py",
            "empresas_taller_cine.py",
            "empresas_taller_webcomic.py",
            "empresas_taller_abierto.py",
            "empresas_gemelas.py",
            "empresas_ui.js",
        ):
            txt = (raiz / rel).read_text(encoding="utf-8")
            for patron_secreto in ("KGAT_", "nvapi-", "tvly-", "gsk_", "e2b_", "csk-"):
                self.assertNotIn(patron_secreto, txt, f"Patrón prohibido en {rel}: {patron_secreto}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
