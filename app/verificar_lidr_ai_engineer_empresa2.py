"""Suite #52 · Verificación de Ingeniería de Sistemas de IA en Producción (LIDR) en Empresa #2 (`OR27 v6.7` · `ADR-044`).

Valida 100 % offline (0 red, 0 secretos, 0 PII, 0 precios fijos en código) las 5 adiciones extraídas
de `[Ebook] De Developer a AI Engineer - LIDR.pdf` (Álvaro Moya & Antonio Pérez, 2026) en
`agencia-radar-maquetas-saas`:
1. Biblioteca científica departamental ampliada a `>= 29` obras verificadas offline (`+3`: MIT NANDA
   *The GenAI Divide 95%*, `RAGAS` `arXiv:2309.15217` + LangChain 2026, y LIDR *5 Capas & Modelos de Decisión*)
   y 5 nuevas herramientas en los *Scoped Toolboxes* con mínimo privilegio.
2. Calculadora Bottom-Up de `Unit Economics por Request` y `Presupuesto de Latencia p50 / p95` conectada
   dinámicamente a `inventario/precios_modelos.json` (`0` tarifas hardcodeadas), logrando `>= 85 %` de ahorro
   mediante las 4 palancas arquitectónicas, margen `p90` *heavy-user* `>= 50 %` y cumplimiento de SLA `p95`.
3. Diseño explícito de las `5 Capas de Producción` (`CAG` en H1 vs. `RAG Híbrido + Rerank top-20` en H2/H3)
   y las `5 Decisiones de Sistemas Agénticos` con reparto porcentual `Código Determinista + Modelo de Decisión ML/SLM + LLM = 100 %`,
   umbral calibrado `tau` de escalado humano y filtro Anti-*Agent Washing*.
4. Compuerta *Kill-Gate* de Supervivencia en Producción (MIT NANDA `95 %` *Learning Gap*, Gartner Anti-*Agent Washing*,
   Matriz `Demo vs. Sistema` de estado externo, margen `p90` y barrera de latencia `p95`).
5. Corrida E2E completa de Empresa #2 emitiendo `Blueprint_Arquitectura_AI_Engineer.md` (con los `7 KPIs` semanales
   y `0` jerga interna), 3ra pestaña dinámica `"Unit Economics por Request IA"` en `roadmap_y_embudo_plg_stanford.xlsx`
   (`0` errores de fórmula, preservando las 4 hojas canónicas de `portafolio_viabilidad.xlsx`) y handoff en 1 clic
   hacia Empresa #1 adjuntando tanto el PRD Stanford como el Blueprint AI Engineer.
"""
from __future__ import annotations

import copy
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import openpyxl


class VerificarLIDRAIEngineerEmpresa2OR27(unittest.TestCase):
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

        base = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="or27-lidr-ai-eng-")))
        self.base = base
        self.enterContext(patch.object(db, "DB", base / "lidr_ai_eng.sqlite"))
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

    def test_01_biblioteca_cientifica_29_obras_y_scoped_toolboxes_lidr(self):
        from app import empresas_academia, empresas_gemelas, empresas_prospectiva

        emp2 = empresas_gemelas.obtener_empresa_gemela("agencia-radar-maquetas-saas")
        self.assertGreaterEqual(emp2["total_obras_biblioteca"], 29)
        obras = empresas_academia.listar_estanteria_empresa("agencia-radar-maquetas-saas")
        self.assertGreaterEqual(len(obras), 29)
        corpus = " | ".join(
            f"{ob.get('titulo', '')} {ob.get('autores', '')} {ob.get('identificador_externo', '')}"
            for ob in obras
        )
        self.assertIn("MIT NANDA", corpus)
        self.assertIn("GenAI Divide", corpus)
        self.assertIn("arXiv:2309.15217", corpus)
        self.assertIn("RAGAS", corpus)
        self.assertIn("Álvaro Moya", corpus)

        cajas = empresas_prospectiva.CAJA_HERRAMIENTAS_FORESIGHT_POR_DEPTO
        self.assertIn("arquitecto_5_capas_5_decisiones_lidr", cajas["evolucion_sistematica_productos"])
        self.assertIn("calculadora_coste_por_request_latencia_p95", cajas["economia_unitaria"])
        self.assertIn("auditor_killgate_mit_genai_divide_95", cajas["comite_socio_esceptico"])
        self.assertIn("evaluador_ragas_golden_set_ci", cajas["laboratorio_experimentos"])
        self.assertIn("publicador_blueprint_ai_engineer", cajas["mesa_portafolio_g2"])
        # Mínimo privilegio por departamento
        self.assertNotIn("publicador_blueprint_ai_engineer", cajas["observatorio_tendencias"])
        self.assertNotIn("auditor_killgate_mit_genai_divide_95", cajas["fundicion_maquetas_alpha"])

    def test_02_unit_economics_por_request_sin_precios_fijos_y_4_palancas(self):
        from app import empresas_ai_engineering, empresas_prospectiva, finops

        senales = empresas_prospectiva.escanear_senales_debiles_y_frontera("Conciliación fiscal automatizada para clínicas")
        pron = empresas_prospectiva.ejecutar_ensamble_superforecasting_silicon_crowd(senales)
        port = empresas_prospectiva.evolucionar_portafolio_productos_cientifico(
            "Conciliación fiscal automatizada para clínicas",
            paquete_senales=senales,
            pronosticos=pron,
        )

        econ_base = empresas_ai_engineering.calcular_unit_economics_por_request_y_latencia(
            "Clínicas médicas",
            port["propuestas"],
        )
        self.assertEqual(len(econ_base["analisis_por_propuesta"]), 3)
        for item in econ_base["analisis_por_propuesta"]:
            self.assertGreaterEqual(item["ahorro_4_palancas_pct"], 85.0)
            self.assertGreaterEqual(item["margen_p90_heavy_user_pct"], 50.0)
            self.assertTrue(item["cumple_sla_latencia"])
            self.assertLessEqual(item["latencia_p95_ms"], item["sla_objetivo_p95_ms"])
            self.assertEqual(len(item["palancas_aplicadas"]), 4)

        # Verificar invariante Cero Precios Fijos: duplicar tarifas del catálogo duplica exactamente el coste por request
        cat_orig = copy.deepcopy(finops.cargar_catalogo_precios())
        for m in (cat_orig.get("modelos") or {}).values():
            for k in ("input_por_1m_usd", "output_por_1m_usd", "cache_read_por_1m_usd"):
                if k in m and isinstance(m[k], (int, float)):
                    m[k] = float(m[k]) * 2.0
        with patch.object(finops, "cargar_catalogo_precios", return_value=cat_orig):
            econ_doble = empresas_ai_engineering.calcular_unit_economics_por_request_y_latencia(
                "Clínicas médicas",
                port["propuestas"],
            )
        c1 = econ_base["analisis_por_propuesta"][0]["coste_optimizado_por_request_usd"]
        c2 = econ_doble["analisis_por_propuesta"][0]["coste_optimizado_por_request_usd"]
        self.assertAlmostEqual(c2, c1 * 2.0, places=5)

    def test_03_arquitectura_5_capas_cag_vs_rag_y_5_decisiones_reparto_tripartito(self):
        from app import empresas_ai_engineering, empresas_prospectiva

        senales = empresas_prospectiva.escanear_senales_debiles_y_frontera("Automatización logística de última milla")
        pron = empresas_prospectiva.ejecutar_ensamble_superforecasting_silicon_crowd(senales)
        port = empresas_prospectiva.evolucionar_portafolio_productos_cientifico(
            "Automatización logística de última milla",
            paquete_senales=senales,
            pronosticos=pron,
        )
        econ = empresas_ai_engineering.calcular_unit_economics_por_request_y_latencia("Logística", port["propuestas"])
        arq = empresas_ai_engineering.disenar_arquitectura_5_capas_y_5_decisiones("Logística", port["propuestas"], econ)

        fichas = arq["fichas_arquitectura"]
        self.assertEqual(len(fichas), 3)
        self.assertIn("CAG", fichas[0]["cinco_capas"]["capa_2_conocimiento"]["patron_elegido"])
        self.assertIn("RAG Híbrido", fichas[1]["cinco_capas"]["capa_2_conocimiento"]["patron_elegido"])
        self.assertIn("RAG Híbrido", fichas[2]["cinco_capas"]["capa_2_conocimiento"]["patron_elegido"])

        for f in fichas:
            self.assertFalse(f["agent_washing_detectado"])
            rep = f["cinco_decisiones_agenticas"]["decision_4_reparto_codigo_modelo_decision_llm"]
            suma_pct = (
                rep["codigo_determinista_pct"]
                + rep["modelo_decision_ml_slm_pct"]
                + rep["llm_generativo_pct"]
            )
            self.assertEqual(suma_pct, 100)
            tau = f["cinco_decisiones_agenticas"]["decision_5_umbral_confianza_y_escalado_humano"]["umbral_confianza_tau"]
            self.assertGreaterEqual(tau, 0.70)
            self.assertLessEqual(tau, 0.95)

    def test_04_killgate_mit_genai_divide_95_agent_washing_estado_y_latencia(self):
        from app import empresas_ai_engineering, empresas_prospectiva

        senales = empresas_prospectiva.escanear_senales_debiles_y_frontera("Gestión de cobranza B2B")
        pron = empresas_prospectiva.ejecutar_ensamble_superforecasting_silicon_crowd(senales)
        port = empresas_prospectiva.evolucionar_portafolio_productos_cientifico(
            "Gestión de cobranza B2B",
            paquete_senales=senales,
            pronosticos=pron,
        )

        # Caso sano pasa el Kill-Gate completo (Forecasting + Stanford + LIDR AI Engineering)
        ok_sano, def_sano = empresas_prospectiva.validar_expediente_como_input_killgate(
            {"dominio": "Cobranza B2B", "pronosticos": pron, "propuestas": port["propuestas"]}
        )
        self.assertTrue(ok_sano, def_sano)

        # 1) Piloto estático sin bucle de aprendizaje (MIT NANDA 95% GenAI Divide)
        p_learning_gap = copy.deepcopy(port["propuestas"])
        p_learning_gap[0]["es_piloto_estatico_sin_aprendizaje"] = True
        ok_lg, def_lg = empresas_prospectiva.validar_expediente_como_input_killgate(
            {"dominio": "Cobranza B2B", "pronosticos": pron, "propuestas": p_learning_gap}
        )
        self.assertFalse(ok_lg)
        self.assertTrue(any("MIT NANDA" in d or "Learning Gap" in d for d in def_lg), def_lg)

        # 2) Agent Washing (Gartner >40% cancelación)
        p_washing = copy.deepcopy(port["propuestas"])
        p_washing[1]["usa_multiagente_sin_necesidad"] = True
        ok_aw, def_aw = empresas_prospectiva.validar_expediente_como_input_killgate(
            {"dominio": "Cobranza B2B", "pronosticos": pron, "propuestas": p_washing}
        )
        self.assertFalse(ok_aw)
        self.assertTrue(any("Agent-Washing" in d for d in def_aw), def_aw)

        # 3) Estado atrapado en conversación (Demo vs. Sistema) y barrera de latencia p95 + colapso de margen p90
        p_fragil = copy.deepcopy(port["propuestas"])
        p_fragil[0]["estado_solo_en_conversacion"] = True
        p_fragil[1]["latencia_p95_forzada_ms"] = 9500
        p_fragil[2]["forzar_sin_optimizacion_tokens"] = True
        p_fragil[2]["ingreso_mensual_estimado_usd"] = 19.0
        p_fragil[2]["requests_mes_override"] = 1500
        rep_fragil = empresas_ai_engineering.auditar_killgate_mit_genai_divide_y_produccion("Cobranza B2B", p_fragil)
        self.assertFalse(rep_fragil["todos_aprobados"])
        texto_def = " | ".join(rep_fragil["defectos"])
        self.assertIn("Demo-vs-Sistema", texto_def)
        self.assertIn("Barrera de Latencia p95", texto_def)
        self.assertIn("Unit Economics por Request inviable", texto_def)

    def test_05_corrida_e2e_blueprint_excel_3_hojas_7_kpis_y_handoff_empresa1(self):
        from app import artefactos, empresas_gemelas, estado as db

        corrida = empresas_gemelas.iniciar_corrida_empresa(
            empresa_id="agencia-radar-maquetas-saas",
            objetivo="Investiga tendencias y diseña nuevos productos SaaS de auditoría aduanera automatizada a 1, 3 y 5 años.",
            escala="corporativo",
            modo_ceo=False,
            ejecutar_en_hilo=False,
        )
        self.assertEqual(corrida["status"], "completada")
        base_res = db.TASKS / corrida["task_id"] / "resultado"

        # 1) Blueprint_Arquitectura_AI_Engineer.md presente, con 5 capas, 5 decisiones, 7 KPIs y 0 jerga interna OR27
        bp_file = base_res / "Blueprint_Arquitectura_AI_Engineer.md"
        self.assertTrue(bp_file.is_file())
        bp_txt = bp_file.read_text(encoding="utf-8")
        self.assertIn("Las 5 Capas del Sistema en Producción", bp_txt)
        self.assertIn("Las 5 Decisiones Explícitas de Arquitectura Agéntica", bp_txt)
        self.assertIn("Modelo de Decisión Supervisado / SLM", bp_txt)
        self.assertIn("Faithfulness y Answer Relevancy (RAGAS)", bp_txt)
        self.assertIn("Resultado de Evals en CI (Golden Test Set)", bp_txt)
        for jerga in ("OR27", "G2-UI", "task_id", "corrida_id"):
            self.assertNotIn(jerga, bp_txt)

        # 2) Excel Stanford + LIDR ahora tiene 3 hojas dinámicas sin errores; portafolio_viabilidad conserva sus 4 hojas
        wb_port = openpyxl.load_workbook(io.BytesIO((base_res / "portafolio_viabilidad.xlsx").read_bytes()), data_only=False)
        self.assertEqual(
            wb_port.sheetnames,
            ["Matriz Viabilidad", "Predicciones Bayesianas", "Curva S Difusion Bass", "Experimentos Smoke Test"],
        )

        xlsx_st_bytes = (base_res / "roadmap_y_embudo_plg_stanford.xlsx").read_bytes()
        insp = artefactos.inspeccionar_artefacto("roadmap_y_embudo_plg_stanford.xlsx", xlsx_st_bytes)
        self.assertTrue(insp["valido"], insp)
        wb_st = openpyxl.load_workbook(io.BytesIO(xlsx_st_bytes), data_only=False)
        self.assertEqual(
            wb_st.sheetnames,
            ["Roadmap Now Next Later", "Embudo PLG y GTM", "Unit Economics por Request IA"],
        )
        ws_ue = wb_st["Unit Economics por Request IA"]
        self.assertTrue(str(ws_ue["F2"].value).startswith("=ROUND("))
        self.assertTrue(str(ws_ue["L2"].value).startswith("=IF(AND("))

        # 3) biblia_openusd.json incluye el bloque completo ai_engineering_production
        bib = json.loads((base_res / "biblia_openusd.json").read_text(encoding="utf-8"))
        self.assertIn("ai_engineering_production", bib)
        self.assertTrue(bib["ai_engineering_production"]["killgate_mit_genai_divide_y_produccion"]["todos_aprobados"])

        # 4) Promoción en 1 clic hacia Empresa #1 adjunta tanto PRD Stanford como Blueprint AI Engineer
        c_hub = empresas_gemelas.promover_maqueta_al_hub_evolucion(
            corrida["id"],
            propuesta_idx=1,
            escala_hub="agil",
            modo_ceo=False,
            ejecutar_en_hilo=False,
        )
        self.assertEqual(c_hub["status"], "completada")
        self.assertIn("PRD EJECUTIVO STANFORD", c_hub["objetivo"])
        self.assertIn("BLUEPRINT ARQUITECTURA AI ENGINEER", c_hub["objetivo"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
