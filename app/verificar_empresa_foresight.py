"""Suite #46 · Verificación Integral de la Empresa #2 de Prospectiva Cuantitativa, Evolución Científica
de Productos & Venture Studio (`agencia-radar-maquetas-saas` · `OR27 v6.3` · `ADR-038`).

Valida de extremo a extremo (100 % offline, 0 red, 0 secretos, 0 PII):
1. Organigrama corporativo de 12 unidades (`00` Managing Partner .. `10` Mesa Portafolio & QA G2), 20 obras
   científicas y libros fundacionales sembrados en `biblioteca_departamental`, Playbooks `<= 4 KiB`, regla
   Anti-MAST y activación dinámica de *Pods* (`foresight_y_prototipos_h1_h2_h3` vs. `prospectiva_pura_sin_maquetas`).
2. Mínimo privilegio estricto en `CAJA_HERRAMIENTAS_FORESIGHT_POR_DEPTO`.
3. Escáner empírico `CIPHER` + `TRL 1–9` y Compuerta Bilateral de Recepción (`Turnover Input Gate`) hacia
   `03 · Superforecasting` con rechazo de señales incompletas, ticket de devolución Anti-MAST y retrabajo.
4. Ensamble Bayesiano *Silicon Crowd* (`12m`, `36m`, `60m`) con tasas base históricas, extremización en log-odds,
   intervalos de confianza del 80 % y *signposts* confirmatorios/refutatorios.
5. Exactitud analítica de la Ecuación Diferencial de Difusión de Frank Bass (Curva S `Q1..Q12` y punto exacto
   de inflexión $t^* = \\ln(q/p)/(p+q)$).
6. Motor de Evolución Sistemática (`TRIZ` + `Wardley` + `Kano 24m`), torneo de 3 horizontes ortogonales (`H1`,
   `H2`, `H3`) y validación de entrada del Comité Escéptico *Kill-Gate*.
7. Corrida corporativa completa de 12 unidades verificando:
   - `informe_prospectiva_y_predicciones.pdf` (`>= 6` páginas ejecutivas con `0` jerga interna).
   - `portafolio_viabilidad.xlsx` (**4 pestañas** con fórmulas dinámicas y `0` errores `#REF!/#DIV/0!`).
   - 3 prototipos HTML/JS genuinamente diferenciados por horizonte (`H1`, `H2`, `H3`) + `test_showroom.py` verde.
8. Ejecución del *Pod* `prospectiva_pura_sin_maquetas` dejando `08A` y `08B` en guardia.
9. Sinergia en 1 clic (`Empresa #2 -> Empresa #1`) promoviendo el prototipo evolucionado `H2` al Hub Corporativo.
10. Paridad DOM Frontend, nuevos presets de prospectiva a 5 años y escaneo de cero secretos.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient


class VerificarEmpresaForesightOR27(unittest.TestCase):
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

        base = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="or27-foresight-test-")))
        self.base = base
        self.enterContext(patch.object(db, "DB", base / "foresight_test.sqlite"))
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

    def test_01_organigrama_12_unidades_20_obras_playbooks_y_pods_foresight(self):
        from app import empresas_academia, empresas_corporativo, empresas_gemelas

        emp = empresas_gemelas.obtener_empresa_gemela("agencia-radar-maquetas-saas")
        self.assertEqual(len(emp["departamentos"]), 12)
        self.assertTrue(emp["validacion_antimast"]["valido"], emp["validacion_antimast"])
        self.assertGreaterEqual(emp["total_obras_biblioteca"], 20)

        obras = empresas_academia.listar_estanteria_empresa("agencia-radar-maquetas-saas")
        autores_concat = " | ".join(o.get("autores", "") + " " + o.get("titulo", "") for o in obras)
        for referente in (
            "Amy Webb",
            "Tetlock",
            "Schoenegger",
            "Frank M. Bass",
            "TRIZ",
            "Terwiesch",
            "Noriaki Kano",
            "Hamilton Helmer",
            "Christensen",
            "Gary Klein",
            "Steven P. Dow",
            "Teresa Torres",
            "Keeney",
        ):
            self.assertIn(referente, autores_concat)

        for dep in emp["departamentos"]:
            self.assertIn("gerente", dep)
            self.assertTrue(dep["gerente"].get("titulo"))
            self.assertGreaterEqual(len(dep.get("herramientas") or []), 3)
            self.assertIn("contrato_entrada", dep)
            self.assertIn("contrato_salida", dep)
            pb_bytes = len(json.dumps(dep["playbook"], ensure_ascii=False).encode("utf-8"))
            self.assertLessEqual(pb_bytes, empresas_academia.MAX_BYTES_PLAYBOOK_ROL)

        pod_full = empresas_corporativo.clasificar_y_armar_carta_pod(
            emp,
            "Investiga el futuro de los agentes financieros y fabrica 3 prototipos por horizonte.",
            "corporativo",
        )
        self.assertEqual(pod_full["linea_producto"], "foresight_y_prototipos_h1_h2_h3")
        self.assertEqual(len(pod_full["pod_activo_ids"]), 12)
        self.assertEqual(pod_full["departamentos_en_guardia_ids"], [])

        pod_puro = empresas_corporativo.clasificar_y_armar_carta_pod(
            emp,
            "Entrégame solo informe de predicción sin maquetas sobre biotecnología agrícola a 5 años.",
            "corporativo",
        )
        self.assertEqual(pod_puro["linea_producto"], "prospectiva_pura_sin_maquetas")
        self.assertIn("fundicion_maquetas_alpha", pod_puro["departamentos_en_guardia_ids"])
        self.assertIn("fundicion_maquetas_beta", pod_puro["departamentos_en_guardia_ids"])

    def test_02_scoped_toolbox_minimo_privilegio_foresight(self):
        from app import empresas_corporativo

        reg: list[str] = []
        val = empresas_corporativo.invocar_herramienta_autorizada(
            "economia_unitaria",
            "solver_curva_s_difusion_bass",
            lambda m: m * 2,
            500,
            registro_uso=reg,
        )
        self.assertEqual(val, 1000)
        self.assertIn("solver_curva_s_difusion_bass", reg)

        with self.assertRaises(empresas_corporativo.ErrorPermisoHerramientaDepto):
            empresas_corporativo.invocar_herramienta_autorizada(
                "observatorio_tendencias",
                "sintetizador_prototipo_disruptivo_h3",
                lambda: "prohibido",
            )

    def test_03_escaner_cipher_y_compuerta_bilateral_hacia_superforecasting(self):
        from app import empresas_corporativo, empresas_gemelas, empresas_prospectiva

        emp = empresas_gemelas.obtener_empresa_gemela("agencia-radar-maquetas-saas")
        por_id = {d["id"]: d for d in emp["departamentos"]}
        emisor = por_id["observatorio_tendencias"]
        receptor = por_id["superforecasting_y_escenarios"]

        paquete_ok = empresas_prospectiva.escanear_senales_debiles_y_frontera(
            "Automatización de laboratorios clínicos",
            offline=True,
        )
        valido_ok, def_ok = empresas_prospectiva.validar_senales_como_input_forecasting(paquete_ok)
        self.assertTrue(valido_ok, def_ok)
        self.assertGreaterEqual(len(paquete_ok["senales_cipher"]), 4)

        # Simular entrega inicial sin clasificación CIPHER ni TRL para probar rechazo y devolución bilateral
        paquete_incompleto = {
            "dominio_analizado": "Automatización clínica",
            "senales_cipher": [
                {"id": "S1", "categoria_cipher": "", "trl_estimado": 0, "senal": "Corto"},
            ],
        }
        devoluciones_emitidas: list[dict] = []

        def _retrabajar_senales(_pkt: dict, _defectos: list[str], _intento: int) -> dict:
            return paquete_ok

        res_turn = empresas_corporativo.ejecutar_traspaso_bilateral_con_devolucion(
            depto_emisor=emisor,
            depto_receptor=receptor,
            paquete_actual=paquete_incompleto,
            fn_validador_input_receptor=empresas_prospectiva.validar_senales_como_input_forecasting,
            fn_retrabajo_emisor=_retrabajar_senales,
            on_devolucion=lambda tk: devoluciones_emitidas.append(tk),
        )
        self.assertTrue(res_turn["aceptado"])
        self.assertEqual(res_turn["intentos_recepcion"], 2)
        self.assertEqual(len(devoluciones_emitidas), 1)
        self.assertTrue(res_turn["acta_recepcion"]["antimast_verificado"])

    def test_04_superforecasting_bayesiano_silicon_crowd_log_odds_e_ic80(self):
        from app import empresas_prospectiva

        agg = empresas_prospectiva.agregar_probabilidades_silicon_crowd(
            {"gemini": 0.72, "claude": 0.68, "grok": 0.75},
            tasa_base=0.65,
        )
        self.assertGreater(agg["probabilidad_calibrada"], 0.65)
        self.assertLess(agg["ic_80_inferior"], agg["probabilidad_calibrada"])
        self.assertGreater(agg["ic_80_superior"], agg["probabilidad_calibrada"])

        senales = empresas_prospectiva.escanear_senales_debiles_y_frontera("Plataformas de energía distribuida", offline=True)
        ensamble = empresas_prospectiva.ejecutar_ensamble_superforecasting_silicon_crowd(senales, offline=True)
        preds = ensamble["predicciones"]
        self.assertEqual(len(preds), 3)
        codigos = [p["codigo"] for p in preds]
        self.assertEqual(codigos, ["PRED-H1-12M", "PRED-H2-36M", "PRED-H3-60M"])
        for p in preds:
            self.assertIsNotNone(p.get("tasa_base_historica"))
            self.assertTrue(p.get("signpost_confirmatorio"))
            self.assertTrue(p.get("signpost_refutatorio"))

    def test_05_ecuacion_diferencial_curva_s_difusion_bass(self):
        from app import empresas_prospectiva

        curva = empresas_prospectiva.calcular_curva_s_difusion_bass(
            mercado_potencial_m=20000,
            coef_innovacion_p=0.02,
            coef_imitacion_q=0.32,
            trimestres=12,
        )
        t_esperado = round(math.log(0.32 / 0.02) / (0.02 + 0.32), 2)
        self.assertEqual(curva["trimestre_pico_inflexion"], t_esperado)
        serie = curva["serie_trimestral"]
        self.assertEqual(len(serie), 12)
        acumulados = [q["adoptadores_acumulados"] for q in serie]
        self.assertEqual(acumulados, sorted(acumulados))
        self.assertGreater(acumulados[-1], acumulados[0])

        # Cuando p >= q no hay pico interno de imitación (t* = 0.0)
        sin_inflexion = empresas_prospectiva.calcular_curva_s_difusion_bass(
            mercado_potencial_m=5000,
            coef_innovacion_p=0.18,
            coef_imitacion_q=0.10,
            trimestres=8,
        )
        self.assertEqual(sin_inflexion["trimestre_pico_inflexion"], 0.0)

    def test_06_evolucion_triz_wardley_kano_y_compuerta_killgate(self):
        from app import empresas_prospectiva

        senales = empresas_prospectiva.escanear_senales_debiles_y_frontera("Sistemas ERP para manufactura ligera", offline=True)
        pron = empresas_prospectiva.ejecutar_ensamble_superforecasting_silicon_crowd(senales, offline=True)
        port = empresas_prospectiva.evolucionar_portafolio_productos_cientifico(
            "Sistemas ERP para manufactura ligera",
            paquete_senales=senales,
            pronosticos=pron,
        )
        self.assertEqual(len(port["mapa_evolucion"]["leyes_triz_aplicadas"]), 3)
        self.assertEqual(len(port["mapa_evolucion"]["cadena_wardley"]), 3)
        self.assertEqual(len(port["propuestas"]), 3)

        ok_kg, def_kg = empresas_prospectiva.validar_expediente_como_input_killgate(
            {"pronosticos": pron, "propuestas": port["propuestas"]}
        )
        self.assertTrue(ok_kg, def_kg)

        # Un expediente con propuestas clonadas en el mismo horizonte o margen < 65% es vetado por el Kill-Gate
        propuestas_malas = json.loads(json.dumps(port["propuestas"]))
        propuestas_malas[1]["arquetipo_ui"] = propuestas_malas[0]["arquetipo_ui"]
        propuestas_malas[2]["margen_bruto_pct"] = 48
        ok_mal, def_mal = empresas_prospectiva.validar_expediente_como_input_killgate(
            {"pronosticos": pron, "propuestas": propuestas_malas}
        )
        self.assertFalse(ok_mal)
        self.assertGreaterEqual(len(def_mal), 2)

    def test_07_corrida_corporativa_completa_pdf_6p_cero_jerga_excel_4_hojas_y_3_horizontes(self):
        import openpyxl
        from app import artefactos, empresas_gemelas, empresas_taller_prospectiva, estado as db

        corrida = empresas_gemelas.iniciar_corrida_empresa(
            empresa_id="agencia-radar-maquetas-saas",
            objetivo="Investiga cómo evolucionarán las plataformas de gestión clínica dental en 12, 36 y 60 meses y construye 3 prototipos nuevos.",
            escala="corporativo",
            modo_ceo=False,
            ejecutar_en_hilo=False,
        )
        self.assertEqual(corrida["status"], "completada")
        self.assertEqual(corrida["version_usd"], "v1.0")
        self.assertEqual(corrida["expediente"]["producto_principal"], "informe_prospectiva_y_predicciones.pdf")
        self.assertEqual(len(corrida["expediente"]["departamentos"]), 12)

        # Verificar que ocurrieron las 2 olas paralelas (01||02 escaneo_empirico y 08A||08B fundicion_masiva)
        olas_ev = [e for e in corrida["eventos"] if e.get("tipo") == "COMPANY_PARALLEL_WAVE_STARTED"]
        self.assertGreaterEqual(len(olas_ev), 2)

        base_res = db.TASKS / corrida["task_id"] / "resultado"
        pdf_bytes = (base_res / "informe_prospectiva_y_predicciones.pdf").read_bytes()
        rep_pdf = empresas_taller_prospectiva.auditar_pdf_prospectiva_comercial(pdf_bytes)
        self.assertTrue(rep_pdf["aprobado"], rep_pdf)
        self.assertGreaterEqual(rep_pdf["paginas"], 6)
        self.assertEqual(rep_pdf["jerga_filtrada"], [])

        xlsx_bytes = (base_res / "portafolio_viabilidad.xlsx").read_bytes()
        insp_xlsx = artefactos.inspeccionar_artefacto("portafolio_viabilidad.xlsx", xlsx_bytes)
        self.assertTrue(insp_xlsx["valido"], insp_xlsx)
        wb = openpyxl.load_workbook(base_res / "portafolio_viabilidad.xlsx", data_only=False)
        self.assertEqual(
            wb.sheetnames,
            ["Matriz Viabilidad", "Predicciones Bayesianas", "Curva S Difusion Bass", "Experimentos Smoke Test"],
        )
        self.assertTrue(str(wb["Matriz Viabilidad"]["K2"].value).startswith("=ROUND("))
        self.assertTrue(str(wb["Curva S Difusion Bass"]["R2"].value).startswith("=SUM("))

        proc = subprocess.run(
            [sys.executable, "-X", "utf8", "-B", "-m", "unittest", "test_showroom.py"],
            cwd=str(base_res),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_08_pod_prospectiva_pura_sin_maquetas(self):
        from app import empresas_gemelas

        corrida = empresas_gemelas.iniciar_corrida_empresa(
            empresa_id="agencia-radar-maquetas-saas",
            objetivo="Entrégame solo informe de predicción sin maquetas sobre la evolución de pagos transfronterizos B2B a 5 años.",
            escala="corporativo",
            modo_ceo=False,
            ejecutar_en_hilo=False,
        )
        self.assertEqual(corrida["status"], "completada")
        en_guardia = corrida["expediente"].get("departamentos_en_guardia") or {}
        self.assertIn("fundicion_maquetas_alpha", en_guardia)
        self.assertIn("fundicion_maquetas_beta", en_guardia)

        rutas = {e["ruta"] for e in corrida["entregables"]}
        self.assertIn("informe_prospectiva_y_predicciones.pdf", rutas)
        self.assertIn("portafolio_viabilidad.xlsx", rutas)
        self.assertIn("pronostico_curvas_s_y_escenarios.json", rutas)
        self.assertNotIn("maquetas/propuesta_1/index.html", rutas)

    def test_09_sinergia_h2_hacia_empresa1_hub_corporativo(self):
        from app import empresas_gemelas

        c_foresight = empresas_gemelas.iniciar_corrida_empresa(
            empresa_id="agencia-radar-maquetas-saas",
            objetivo="Explorar el futuro de laboratorios educativos interactivos de física y robótica para jóvenes.",
            escala="estudio",
            modo_ceo=False,
            ejecutar_en_hilo=False,
        )
        self.assertEqual(c_foresight["status"], "completada")

        c_hub = empresas_gemelas.promover_maqueta_al_hub_evolucion(
            c_foresight["id"],
            propuesta_idx=2,
            escala_hub="corporativo",
            modo_ceo=False,
            notas_adicionales="Evolucionar el prototipo H2 hacia una experiencia espacial inmersiva con sonido.",
            ejecutar_en_hilo=False,
        )
        self.assertEqual(c_hub["status"], "completada")
        self.assertEqual(c_hub["empresa_id"], "estudio-imagineering-hub")
        self.assertEqual(c_hub["origen_corrida_id"], c_foresight["id"])

    def test_10_integridad_frontend_presets_y_cero_secretos(self):
        from app import server

        with TestClient(server.app) as client:
            html = client.get("/").text
            emp_js = client.get("/static/empresas_ui.js").text

        self.assertIn("Predicción a 5 Años & Evolución de Productos (H1–H3)", emp_js)
        self.assertIn("Empresa #2 · Prospectiva & Venture Studio", emp_js)

        ids_html = set(re.findall(r'\bid="([^"]+)"', html))
        ids_emp_js = set(re.findall(r'\$\("([A-Za-z0-9_-]+)"\)', emp_js))
        self.assertEqual(ids_emp_js - ids_html, set())

        raiz = Path(__file__).resolve().parent
        for rel in (
            "empresas_prospectiva.py",
            "empresas_taller_prospectiva.py",
            "empresas_corporativo.py",
            "empresas_gemelas.py",
            "empresas_ui.js",
        ):
            contenido = (raiz / rel).read_text(encoding="utf-8")
            for patron_prohibido in ("KGAT_", "nvapi-", "tvly-", "gsk_", "e2b_", "csk-"):
                self.assertNotIn(patron_prohibido, contenido, f"Prefijo prohibido {patron_prohibido!r} en {rel}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
