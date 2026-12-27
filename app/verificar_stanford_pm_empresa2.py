"""Suite #50 · Verificación de los 7 Módulos de Stanford Product Management en Empresa #2 (`OR27 v6.6` · `ADR-042`).

Valida 100 % offline (0 red, 0 secretos, 0 PII) la integración completa de la metodología
`Stanford-Product-Management-Brochure.pdf` (Oct 2026 · `XPROD110`, `XPROD210`, `XPROD225`, `XPROD250`) en
`agencia-radar-maquetas-saas`:
1. Biblioteca científica ampliada a `>= 26` obras verificadas (incluyendo las 4 obras de la facultad de Stanford:
   Bernstein `Generative Agents UIST 2023`, Bernstein `ESR PNAS 2021`, Levav `Channel Factors`, HAI `Sharp/Rough Edges`).
2. Diagnóstico *Sharp Edges vs. Rough Edges*, patrón *Intelligence Augmentation (HITL)*, matriz `Build/Buy/Fine-Tune/Agent`
   y sistema de Evaluación Continua.
3. Doble Prueba de Supervivencia IA en el *Kill-Gate*: bloqueo de *wrappers* sin *Channel Factor* y clasificación
   `TAILWIND` vs. `STEAMROLLED` sobre el cuarteto `Data + Distribution + Trust + Learning Loops`.
4. Compuerta temprana *Ethics and Society Review (ESR)* identificando terceros no compradores y salvaguardas de diseño.
5. Auditoría *Stranger-Ready Working Product* (`Milestone 2`) sobre los prototipos interactivos.
6. Panel de `4` *Generative User Agents* con familias estrictamente disjuntas de los constructores y quejas en palabras
   literales del usuario (`Milestone 1 & 3`), con advertencia explícita de sesgos de datos sintéticos.
7. Bucle cerrado `Feedback Theme Clustering -> Roadmap Now / Next / Later -> Iteración Real v2 ("Make the Now Changes")`,
   preservando `v1_inicial.html` y evolucionando `index.html` a `v2` con controles interactivos nuevos y *Scope Reflection*.
8. *Parallel Go-To-Market*, diagnóstico matemático del eslabón más débil del embudo PLG, `PRD_Ejecutivo_Stanford.md`
   de 3 bloques y `roadmap_y_embudo_plg_stanford.xlsx` con fórmulas dinámicas y 0 errores (conservando intactas las
   4 pestañas canónicas de `portafolio_viabilidad.xlsx`).
9. Corrida E2E completa de Empresa #2 y promoción en 1 clic hacia Empresa #1 adjuntando automáticamente el PRD Stanford.
"""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import openpyxl


class VerificarStanfordPMEmpresa2OR27(unittest.TestCase):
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

        base = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="or27-stanford-pm-")))
        self.base = base
        self.enterContext(patch.object(db, "DB", base / "stanford.sqlite"))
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

    def test_01_biblioteca_cientifica_26_obras_con_facultad_stanford(self):
        from app import empresas_academia, empresas_gemelas

        emp2 = empresas_gemelas.obtener_empresa_gemela("agencia-radar-maquetas-saas")
        self.assertGreaterEqual(emp2["total_obras_biblioteca"], 26)
        obras = empresas_academia.listar_estanteria_empresa("agencia-radar-maquetas-saas")
        self.assertGreaterEqual(len(obras), 26)
        corpus_autores = " | ".join(f"{ob.get('titulo', '')} {ob.get('autores', '')}" for ob in obras)
        self.assertIn("Bernstein", corpus_autores)
        self.assertIn("Generative Agents", corpus_autores)
        self.assertIn("Ethics and Society Review", corpus_autores)
        self.assertIn("Levav", corpus_autores)

    def test_02_sharp_vs_rough_edges_hitl_y_evaluacion_continua(self):
        from app import empresas_prospectiva, empresas_stanford_pm

        senales = empresas_prospectiva.escanear_senales_debiles_y_frontera("Automatización contable para clínicas")
        pron = empresas_prospectiva.ejecutar_ensamble_superforecasting_silicon_crowd(senales)
        port = empresas_prospectiva.evolucionar_portafolio_productos_cientifico("Automatización contable para clínicas", paquete_senales=senales, pronosticos=pron)
        diag = empresas_stanford_pm.diagnosticar_sharp_vs_rough_edges_y_arquitectura_ia("Clínicas médicas", port["propuestas"])
        self.assertEqual(len(diag["diagnosticos"]), 3)
        d0 = diag["diagnosticos"][0]
        self.assertTrue(d0["sharp_edges_precision_critica"])
        self.assertTrue(d0["rough_edges_exploracion_ia"])
        self.assertIn("build_propietario", d0["matriz_build_buy_finetune_agent"])
        self.assertGreaterEqual(len(d0["sistema_evaluacion_continua"]["metricas_eval"]), 3)

    def test_03_killgate_doble_supervivencia_ia_channel_factors_y_tailwind(self):
        from app import empresas_prospectiva, empresas_stanford_pm

        wrapper_fragil = [
            {
                "id": 1,
                "nombre": "Chat Wrapper Simple",
                "es_wrapper_sin_foso": True,
                "poder_7_powers": "Switching Costs",
                "smoke_test_7d": "Landing 7d",
                "curva_bass": {"mercado_potencial_clientes": 5000},
            }
        ]
        sup_mal = empresas_stanford_pm.evaluar_supervivencia_ia_stanford("Soporte genérico", wrapper_fragil)
        self.assertFalse(sup_mal["todos_aprobados"])
        self.assertEqual(sup_mal["evaluaciones"][0]["efecto_mejora_modelos_frontera"], "STEAMROLLED")

        # El Kill-Gate de Empresa #2 debe rechazar formalmente wrappers sin Channel Factor ni foso ante upgrades
        ok_kg, defectos = empresas_prospectiva.validar_expediente_como_input_killgate(
            {
                "pronosticos": {"predicciones": [{"probabilidad_calibrada": 0.6}, {"probabilidad_calibrada": 0.55}, {"probabilidad_calibrada": 0.5}]},
                "propuestas": wrapper_fragil * 3,
            }
        )
        self.assertFalse(ok_kg)
        self.assertTrue(any("Stanford" in d or "Channel Factor" in d or "STEAMROLLED" in d for d in defectos), defectos)

    def test_04_ethics_and_society_review_esr_temprano(self):
        from app import empresas_stanford_pm

        esr = empresas_stanford_pm.ejecutar_ethics_and_society_review_stanford(
            "Triaje clínico asistido",
            [{"id": 1, "nombre": "Triaje Pro"}],
        )
        self.assertTrue(esr["aprobado"])
        rev = esr["revisiones"][0]
        self.assertIn("clientes finales", rev["terceros_no_compradores_afectados"].casefold())
        self.assertGreaterEqual(len(rev["salvaguardas_diseno_obligatorias"]), 3)

    def test_05_panel_generative_user_agents_multifamilia_y_iteracion_v2(self):
        from app import empresas_stanford_pm

        html_v1 = """<!doctype html><html><body><main>
        <input id="volInput" type="number" value="100">
        <button id="runSimBtn">Simular</button>
        <div id="simOut">OK</div>
        </main><script>document.getElementById("runSimBtn").onclick = () => {};</script></body></html>"""

        aud_sr = empresas_stanford_pm.auditar_prototipo_stranger_ready(html_v1)
        self.assertTrue(aud_sr["aprobado"], aud_sr)

        constructores = {"kimi", "deepseek"}
        panel = empresas_stanford_pm.simular_panel_generative_user_agents_stanford(
            dominio="Gestión dental",
            propuesta_ganadora={"id": 1, "nombre": "DentalFlow H1"},
            html_prototipo_v1=html_v1,
            familias_constructoras=constructores,
            offline=True,
        )
        self.assertEqual(len(panel["sesiones_usuarios"]), 4)
        self.assertTrue(panel["antimast_verificado"])
        for ses in panel["sesiones_usuarios"]:
            self.assertNotIn(ses["familia_simuladora"], constructores)
            self.assertTrue(ses["problema_en_mis_palabras"])
        self.assertIn("complementan", panel["advertencia_metodologica_stanford"].casefold())

        rm = empresas_stanford_pm.construir_roadmap_now_next_later_stanford(panel, directriz_ceo="Añadir exportación rápida a recepción")
        self.assertGreaterEqual(len(rm["now"]), 2)
        self.assertTrue(rm["next"])
        self.assertTrue(rm["later"])

        html_v2 = empresas_stanford_pm.iterar_prototipo_v2_make_now_changes(
            html_v1,
            propuesta={"id": 1, "nombre": "DentalFlow H1"},
            roadmap_nnl=rm,
        )
        self.assertNotEqual(html_v1, html_v2)
        self.assertIn('data-version="v2-stanford-iterated"', html_v2)
        self.assertIn("sharpEdgeHumanApproveChk", html_v2)
        self.assertIn("habitCompareBtn", html_v2)

    def test_06_corrida_e2e_empresa2_prd_excel_stanford_y_promocion_empresa1(self):
        from app import artefactos, empresas_gemelas, estado as db

        corrida = empresas_gemelas.iniciar_corrida_empresa(
            empresa_id="agencia-radar-maquetas-saas",
            objetivo="Investiga tendencias y propón nuevos productos de automatización financiera para PyMEs latinoamericanas a 1, 3 y 5 años.",
            escala="corporativo",
            modo_ceo=False,
            ejecutar_en_hilo=False,
        )
        self.assertEqual(corrida["status"], "completada")
        base_res = db.TASKS / corrida["task_id"] / "resultado"

        # 1) Compatibilidad intacta de portafolio_viabilidad.xlsx (4 hojas exactas de Suite #46)
        wb_base = openpyxl.load_workbook(io.BytesIO((base_res / "portafolio_viabilidad.xlsx").read_bytes()), data_only=False)
        self.assertEqual(
            wb_base.sheetnames,
            ["Matriz Viabilidad", "Predicciones Bayesianas", "Curva S Difusion Bass", "Experimentos Smoke Test"],
        )

        # 2) Nuevos artefactos Stanford PM verificados
        self.assertTrue((base_res / "PRD_Ejecutivo_Stanford.md").is_file())
        prd_txt = (base_res / "PRD_Ejecutivo_Stanford.md").read_text(encoding="utf-8")
        self.assertIn("Alineación del Problema", prd_txt)
        self.assertIn("Now / Next / Later", prd_txt)
        self.assertIn("Go-To-Market Paralelo", prd_txt)

        xlsx_st_bytes = (base_res / "roadmap_y_embudo_plg_stanford.xlsx").read_bytes()
        insp_xlsx = artefactos.inspeccionar_artefacto("roadmap_y_embudo_plg_stanford.xlsx", xlsx_st_bytes)
        self.assertTrue(insp_xlsx["valido"], insp_xlsx)
        wb_st = openpyxl.load_workbook(io.BytesIO(xlsx_st_bytes), data_only=False)
        self.assertEqual(wb_st.sheetnames[:2], ["Roadmap Now Next Later", "Embudo PLG y GTM"])

        # 3) Iteración v1 -> v2 verificada en disco sobre la maqueta ganadora
        self.assertTrue((base_res / "maquetas/propuesta_1/v1_inicial.html").is_file())
        v1_disk = (base_res / "maquetas/propuesta_1/v1_inicial.html").read_text(encoding="utf-8")
        v2_disk = (base_res / "maquetas/propuesta_1/index.html").read_text(encoding="utf-8")
        self.assertNotIn('data-version="v2-stanford-iterated"', v1_disk)
        self.assertIn('data-version="v2-stanford-iterated"', v2_disk)

        # 4) Promoción en 1 clic hacia Empresa #1 incluye automáticamente el PRD Ejecutivo Stanford
        c_hub = empresas_gemelas.promover_maqueta_al_hub_evolucion(
            corrida["id"],
            propuesta_idx=1,
            escala_hub="agil",
            modo_ceo=False,
            ejecutar_en_hilo=False,
        )
        self.assertEqual(c_hub["status"], "completada")
        self.assertIn("PRD EJECUTIVO STANFORD", c_hub["objetivo"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
