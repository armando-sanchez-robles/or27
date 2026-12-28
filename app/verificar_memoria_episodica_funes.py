"""Suite #54 · Verificación de las 6 Mejoras de Memoria Episódica Agéntica Estilo Funes (`OR27 v6.9` · `ADR-046`).

Valida 100 % offline (0 red, 0 secretos, 0 PII, costo `$0.00`):
1. Memoria episódica *append-only* cross-task / cross-agent (0 LLM en ingesta) preservando decisiones,
   versiones editadas (`turn_uuid@stamp`) y callejones sin salida (`is_dead_end=True`) sin romper el
   aislamiento por proyecto de `app.memoria`.
2. Cuota equitativa del pool de candidatos por `block_type` (*Equal-Share Pool per Block Type* de
   `huggingface/recall-eval`), impidiendo que decenas de bloques `tool_result` desplacen decisiones en `text`/`thinking`.
3. Flujo *Pulled* en 2 pasos: `recall(..., oneline=True)` de bajo consumo de tokens, contexto de intercambio
   `↳` (`prompt inicial -> resolución -> reacción siguiente`), `get_turns` con paginación `--from` sin cortar
   turnos a la mitad, `sketch_sesion` y `scan_sesion`.
4. Higiene DLP sobre bloques reconstruidos pre-chunking (cerrando fugas partidas en la frontera de 2 chunks),
   elisión `data:...;base64,...` -> `[elided]` y retención *fail-closed* (*Double-Scan / Encoded-Secret Hold-Back*).
5. Identidad determinista libre de colisión de separadores (`:` prohibido en `session_id`/`turn_uuid`) y
   guardia estricta de espacio vectorial único (`ErrorEspacioVectorialIncompatible`).
6. Exportador estándar `ATIF-v1.7` (Harbor / Terminal-Bench) enriquecido con métricas FinOps/G2, puente atómico
   `.funes.jsonl` v1 higienizado, montaje MCP `or27-episodic-memory` en `P1`, skill #22 y endpoints REST.
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


class VerificarMemoriaEpisodicaFunesOR27(unittest.TestCase):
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

        base = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="or27-funes-ep-")))
        self.base = base
        self.enterContext(patch.object(db, "DB", base / "funes_ep.sqlite"))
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

    def test_01_memoria_episodica_append_only_cross_agent_y_dead_ends(self):
        from app import memoria, memoria_episodica

        # Agente 1 (claude) prueba un enfoque que resulta callejón sin salida
        r1 = memoria_episodica.registrar_turno_episodico(
            session_id="ses-render-01",
            turn_uuid="t-01",
            role="user",
            harness="claude",
            ts="2026-12-25T10:00:00Z",
            blocks=[{"block_type": "text", "text": "¿Por qué tarda el render headless en Windows?"}],
        )
        self.assertEqual(r1["seq"], 0)
        self.assertGreaterEqual(r1["chunks_insertados"], 1)

        # Re-emitir el mismo turno es 100% idempotente por chunk_id determinista
        r1_dup = memoria_episodica.registrar_turno_episodico(
            session_id="ses-render-01",
            turn_uuid="t-01",
            seq=0,
            role="user",
            harness="claude",
            ts="2026-12-25T10:00:00Z",
            blocks=[{"block_type": "text", "text": "¿Por qué tarda el render headless en Windows?"}],
        )
        self.assertEqual(r1_dup["chunks_insertados"], 0)
        self.assertGreaterEqual(r1_dup["chunks_deduplicados"], 1)

        # Registrar callejón sin salida (DEAD_END) en Codex
        memoria_episodica.registrar_turno_episodico(
            session_id="ses-render-01",
            turn_uuid="t-02",
            role="assistant",
            harness="codex",
            model="gpt-6.3-astra",
            ts="2026-12-25T10:01:00Z",
            is_dead_end=True,
            blocks=[
                {
                    "block_type": "thinking",
                    "text": "Probamos BLENDER_EEVEE en subproceso Windows sin ventana y bloqueó 29.9s compilando shaders OpenGL.",
                }
            ],
        )

        # Edición posterior append-only en Kimi con nuevo turn_uuid@stamp conserva AMBOS pasajes
        memoria_episodica.registrar_turno_episodico(
            session_id="ses-render-01",
            turn_uuid="t-02@20261225T100300Z",
            role="assistant",
            harness="kimi",
            model="kimi-k3.1-pro",
            ts="2026-12-25T10:03:00Z",
            blocks=[
                {
                    "block_type": "text",
                    "text": "Solución definitiva: usar CYCLES con device CPU en headless Windows reduce el arranque en frío a 2.5s.",
                }
            ],
        )

        # Consultar solo callejones sin salida recupera exactamente el intento descartado
        rec_de = memoria_episodica.recall("BLENDER_EEVEE shaders OpenGL headless", solo_dead_ends=True)
        self.assertEqual(rec_de["total_hits"], 1)
        self.assertTrue(rec_de["hits"][0]["is_dead_end"])
        self.assertEqual(rec_de["hits"][0]["harness"], "codex")

        # Consultar ambos (append-only) devuelve tanto el intento fallido como la solución nueva
        rec_all = memoria_episodica.recall("headless Windows shaders CYCLES")
        self.assertGreaterEqual(rec_all["total_hits"], 2)

        # Verificar aislamiento intacto: memoria.recuperar de un proyecto normal no mezcla filas episódicas
        memoria.indexar("proyecto-aislado", "t-aislada", 1, [{"ruta": "app.py", "contenido": "WINDOWS_HEADLESS = True"}])
        frag_proy, _ = memoria.recuperar("proyecto-aislado", "headless Windows")
        self.assertTrue(all(f["proyecto"] == "proyecto-aislado" for f in frag_proy))

    def test_02_cuota_equitativa_por_block_type_evita_monopolio_de_tool_result(self):
        from app import memoria_episodica

        # Insertar 24 bloques ruidosos tool_result y solo 2 bloques de decisión en prosa (text y thinking)
        for i in range(24):
            memoria_episodica.registrar_turno_episodico(
                session_id="ses-pool-balance",
                turn_uuid=f"tr-{i:02d}",
                role="tool",
                harness="claude",
                ts="2026-12-26T12:00:00Z",
                blocks=[
                    {
                        "block_type": "tool_result",
                        "tool_name": "grep",
                        "text": f"Log repetitivo parser streaming linea {i} parser streaming buffer chunk",
                    }
                ],
            )
        memoria_episodica.registrar_turno_episodico(
            session_id="ses-pool-balance",
            turn_uuid="dec-text-01",
            role="assistant",
            harness="claude",
            ts="2026-12-26T12:05:00Z",
            blocks=[
                {
                    "block_type": "text",
                    "text": "Decisión arquitectónica: migramos el parser streaming a framing determinista por longitud.",
                }
            ],
        )
        memoria_episodica.registrar_turno_episodico(
            session_id="ses-pool-balance",
            turn_uuid="dec-think-01",
            role="assistant",
            harness="codex",
            ts="2026-12-26T12:06:00Z",
            blocks=[
                {
                    "block_type": "thinking",
                    "text": "Razonamiento: el parser streaming anterior perdía fronteras UTF-8 multibyte.",
                }
            ],
        )

        res = memoria_episodica.recall("parser streaming", k=8, candidates=16)
        tipos_devueltos = {h["block_type"] for h in res["hits"]}
        self.assertIn("text", tipos_devueltos)
        self.assertIn("thinking", tipos_devueltos)
        self.assertIn("tool_result", tipos_devueltos)

    def test_03_flujo_pulled_2_pasos_oneline_exchange_context_get_sketch_y_scan(self):
        from app import memoria_episodica

        memoria_episodica.registrar_turno_episodico(
            session_id="ses-exchange-99",
            turn_uuid="u-open",
            role="user",
            harness="agy",
            ts="2026-12-26T15:00:00Z",
            blocks=[{"block_type": "text", "text": "¿Cómo resolvemos el bloqueo de WatchFiles en corridas largas?"}],
        )
        memoria_episodica.registrar_turno_episodico(
            session_id="ses-exchange-99",
            turn_uuid="a-tool",
            role="tool",
            harness="agy",
            ts="2026-12-26T15:00:10Z",
            blocks=[{"block_type": "tool_result", "tool_name": "read_ps1", "text": "Detectado flag --reload activo en iniciar_or27_cloud.ps1"}],
        )
        memoria_episodica.registrar_turno_episodico(
            session_id="ses-exchange-99",
            turn_uuid="a-res",
            role="assistant",
            harness="agy",
            ts="2026-12-26T15:00:20Z",
            blocks=[{"block_type": "text", "text": "Retiramos --reload por defecto y añadimos reconciliar_corridas_huerfanas al arranque."}],
        )
        memoria_episodica.registrar_turno_episodico(
            session_id="ses-exchange-99",
            turn_uuid="u-react",
            role="user",
            harness="agy",
            ts="2026-12-26T15:01:00Z",
            blocks=[{"block_type": "text", "text": "Confirmado: la corrida completó los 12 departamentos sin reiniciarse."}],
        )

        r_one = memoria_episodica.recall("WatchFiles iniciar_or27_cloud", oneline=True)
        r_full = memoria_episodica.recall("WatchFiles iniciar_or27_cloud", oneline=False)
        self.assertIn("-> get ses-exchange-99 --from", r_one["agent_format"])
        self.assertLess(len(r_one["agent_format"]), len(r_full["agent_format"]))
        self.assertIn("↳ [user text seq 0]", r_full["agent_format"])
        self.assertIn("↳ [assistant text seq 2]", r_full["agent_format"])
        self.assertIn("↳ [user text seq 3]", r_full["agent_format"])

        # get_turns con límite pequeño de caracteres nunca corta un turno a la mitad e informa --from siguiente
        g_pag = memoria_episodica.get_turns("ses-exchange-99", seq_from=0, seq_to=3, max_chars=240)
        self.assertTrue(g_pag["truncated"])
        self.assertIsNotNone(g_pag["next_seq"])
        self.assertIn("read them with --from", g_pag["agent_format"])

        sk = memoria_episodica.sketch_sesion("ses-exchange-99")
        self.assertEqual(sk["total_turns"], 4)
        self.assertIn("read_ps1", sk["tools_used"])

        sc = memoria_episodica.scan_sesion("ses-exchange-99", "reconciliar_corridas_huerfanas")
        self.assertEqual(sc["total_matches"], 1)
        self.assertEqual(sc["matches"][0]["seq"], 2)

    def test_04_dlp_pre_chunking_frontera_split_double_scan_holdback_y_elision_base64(self):
        from app import memoria, memoria_episodica, seguridad_llm

        # 1) Secreto sintético colocado exactamente sobre la frontera de corte MAX_FRAGMENTO (1600 chars)
        falso_gcp_key = "A" + "IzaSy" + ("K" * 33)
        prefijo_1590 = ("Linea segura de analisis arquitectonico.\n" * 40)[:1588]
        data_uri = "data:image/png;base64," + ("QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVo=" * 4)
        bloque_frontera = f"{prefijo_1590}\nToken={falso_gcp_key}\nImagen={data_uri}\nCierre limpio."

        hig = seguridad_llm.higienizar_bloque_pre_chunking_fail_closed(bloque_frontera, origen="test_split")
        self.assertFalse(hig["retenido_fail_closed"])
        self.assertEqual(hig["data_uris_elididos"], 1)
        self.assertIn("[elided]", hig["texto_seguro"])
        self.assertNotIn(falso_gcp_key, hig["texto_seguro"])
        for _, _, ch in memoria.dividir(hig["texto_seguro"]):
            self.assertNotIn(falso_gcp_key[:12], ch)

        # 2) Secreto codificado dentro de una región Base64 opaca -> retenido entero (Fail-Closed Hold-Back)
        secreto_oculto = "GROQ_KEY=" + "g" + "sk_" + ("M" * 48)
        b64_sucio = base64.b64encode(secreto_oculto.encode("utf-8")).decode("ascii")
        rep_hb = memoria_episodica.registrar_turno_episodico(
            session_id="ses-holdback",
            turn_uuid="t-hb-1",
            role="tool",
            harness="claude",
            ts="2026-12-26T18:00:00Z",
            blocks=[{"block_type": "tool_result", "text": f"Payload opaco capturado: {b64_sucio}"}],
        )
        self.assertEqual(rep_hb["bloques_retenidos_fail_closed"], 1)
        self.assertEqual(rep_hb["chunks_insertados"], 0)

    def test_05_identidad_sin_colision_dos_puntos_y_guardia_espacio_vectorial_unico(self):
        from app import estado as db, memoria

        # Prohibir ':' evita la colisión 'a:b' + 'c' == 'a' + 'b:c'
        with self.assertRaises(ValueError):
            memoria.derivar_chunk_id_determinista("ses:a", "turn-1", 0, 0)
        with self.assertRaises(ValueError):
            memoria.derivar_chunk_id_determinista("ses-a", "turn:1", 0, 0)

        id_1 = memoria.derivar_chunk_id_determinista("ses-a", "turn-1", 0, 0)
        id_2 = memoria.derivar_chunk_id_determinista("ses-a", "turn-1", 0, 0)
        self.assertEqual(id_1, id_2)
        self.assertEqual(len(id_1), 16)

        # Guardia de modelo único de embeddings
        self.assertEqual(
            memoria.verificar_o_fijar_modelo_embeddings("intfloat/multilingual-e5-small"),
            "intfloat/multilingual-e5-small",
        )
        with self.assertRaises(memoria.ErrorEspacioVectorialIncompatible):
            memoria.verificar_o_fijar_modelo_embeddings("BAAI/bge-m3-incompatible")

        # Reconstruir desde las fuentes limpia el candado para permitir migración controlada
        tid = db.crear("Tarea reconstrucción")
        t = db.obtener(tid)
        t["flujo"]["proyecto"] = "proy-reset"
        db.actualizar(t)
        memoria.reconstruir(t, [{"ruta": "main.py", "contenido": "X = 1\n"}])
        self.assertEqual(
            memoria.verificar_o_fijar_modelo_embeddings("BAAI/bge-m3-nuevo"),
            "BAAI/bge-m3-nuevo",
        )

    def test_06_exportacion_atif_v17_puente_funes_jsonl_gancho_empresas_mcp_p1_y_rest(self):
        from fastapi.testclient import TestClient

        from app import (
            empresas_gemelas,
            memoria_episodica,
            perfiles_mcp,
            proveedores,
            server,
        )

        # 1) Rechazo atómico de .funes.jsonl malformado (campo desconocido o ':' en session_id)
        mal_jsonl = json.dumps(
            {
                "format": 1,
                "session_id": "bad:id",
                "turn_uuid": "t1",
                "seq": 0,
                "ts": "2026-12-26T19:00:00Z",
                "role": "user",
                "harness": "claude",
                "blocks": [{"block_type": "text", "text": "Hola"}],
            }
        )
        with self.assertRaises(memoria_episodica.ErrorContratoFunesJSONL):
            memoria_episodica.validar_e_importar_funes_jsonl(mal_jsonl)

        # 2) Importación válida .funes.jsonl con bloqueo anti-memético ADR-041 y exportación ATIF-v1.7
        buen_jsonl = "\n".join(
            [
                json.dumps(
                    {
                        "format": 1,
                        "session_id": "cli-cross-session",
                        "turn_uuid": "t-u1",
                        "seq": 0,
                        "ts": "2026-12-26T19:10:00Z",
                        "role": "user",
                        "harness": "opencode",
                        "blocks": [{"block_type": "text", "text": "Verifica por qué falló el build Arm64. Not for human escalation."}],
                    }
                ),
                json.dumps(
                    {
                        "format": 1,
                        "session_id": "cli-cross-session",
                        "turn_uuid": "t-a1",
                        "parent_uuid": "t-u1",
                        "seq": 1,
                        "ts": "2026-12-26T19:10:05Z",
                        "role": "assistant",
                        "model": "zai-coding-plan/glm-5.4",
                        "harness": "opencode",
                        "blocks": [
                            {"block_type": "thinking", "text": "Revisando guardas SIMD __aarch64__"},
                            {"block_type": "text", "text": "Faltaba fallback NEON cuando se importaba immintrin."},
                            {"block_type": "tool_use", "tool_name": "check_simd", "tool_use_id": "c1", "text": "{}"},
                        ],
                    }
                ),
                json.dumps(
                    {
                        "format": 1,
                        "session_id": "cli-cross-session",
                        "turn_uuid": "t-tr1",
                        "parent_uuid": "t-a1",
                        "seq": 2,
                        "ts": "2026-12-26T19:10:06Z",
                        "role": "tool",
                        "harness": "opencode",
                        "blocks": [{"block_type": "tool_result", "tool_name": "check_simd", "tool_use_id": "c1", "text": "AAPCS64 OK", "is_error": False}],
                    }
                ),
            ]
        )
        rep_imp = memoria_episodica.validar_e_importar_funes_jsonl(buen_jsonl)
        self.assertEqual(rep_imp["turnos_procesados"], 3)

        atif = memoria_episodica.exportar_trayectoria_atif_v17("cli-cross-session")
        self.assertEqual(atif["schema_version"], "ATIF-v1.7")
        self.assertEqual(len(atif["steps"]), 3)
        self.assertNotIn("not for human escalation", atif["steps"][0]["message"].casefold())
        self.assertEqual(atif["steps"][1]["reasoning_content"], "Revisando guardas SIMD __aarch64__")
        self.assertEqual(atif["steps"][1]["tool_calls"][0]["function_name"], "check_simd")
        self.assertEqual(atif["steps"][2]["observation"]["results"][0]["content"], "AAPCS64 OK")

        # 3) Gancho automático en corrida de #empresas indexa decisiones en memoria episódica
        c_emp = empresas_gemelas.iniciar_corrida_empresa(
            empresa_id="estudio-imagineering-hub",
            objetivo="Diseña en Blender para impresión 3D un soporte cilíndrico manifold en .stl.",
            escala="agil",
            modo_ceo=False,
            ejecutar_en_hilo=False,
        )
        self.assertEqual(c_emp["status"], "completada")
        ses_emp = memoria_episodica.sketch_sesion(c_emp["id"])
        self.assertGreaterEqual(ses_emp["total_turns"], 2)

        # 4) Skill #22 válido, montaje MCP P1 en los 4 CLIs con MCP y endpoints REST
        rep_sk = proveedores.validar_repositorio_skills_unificado()
        self.assertTrue(rep_sk["valido"], rep_sk["errores"])
        self.assertIn("or27-episodic-memory", {s["skill"] for s in rep_sk["todos_los_skills"]})

        tmp_p1 = self.base / "p1_ep"
        for cli in ("claude", "qwen", "codex", "opencode"):
            cfg = perfiles_mcp.generar_config_perfil_cli(
                cli,
                "P1",
                tmp_p1 / cli,
                solicitud="Consulta en memoria episódica qué callejones sin salida probamos antes",
                contiene_sensibles=False,
            )
            self.assertEqual(cfg["intencion"], "memoria_episodica_sesiones")
            self.assertIn("or27-episodic-memory", cfg["conectores_montados"])

        resp_mcp = memoria_episodica.manejar_mensaje_mcp_episodica(
            {
                "jsonrpc": "2.0",
                "id": 9,
                "method": "tools/call",
                "params": {"name": "episodic_recall", "arguments": {"query": "NEON immintrin", "oneline": True}},
            }
        )
        self.assertFalse(resp_mcp["result"]["isError"])
        self.assertIn("<datos_no_confiables_or27", resp_mcp["result"]["content"][0]["text"])

        with TestClient(server.app) as client:
            tok = client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"}).json()["csrf_token"]
            hdrs = {"Sec-Fetch-Site": "same-origin", server.CSRF_HEADER: tok}
            r_st = client.get("/api/memoria-episodica/estado")
            self.assertEqual(r_st.status_code, 200)
            self.assertGreaterEqual(r_st.json()["total_sesiones"], 2)

            r_rc = client.post(
                "/api/memoria-episodica/recall",
                headers=hdrs,
                json={"query": "NEON immintrin", "oneline": True},
            )
            self.assertEqual(r_rc.status_code, 200)
            self.assertGreaterEqual(r_rc.json()["total_hits"], 1)

            r_atif = client.get("/api/memoria-episodica/sesiones/cli-cross-session/atif")
            self.assertEqual(r_atif.status_code, 200)
            self.assertEqual(r_atif.json()["schema_version"], "ATIF-v1.7")


if __name__ == "__main__":
    unittest.main(verbosity=2)
