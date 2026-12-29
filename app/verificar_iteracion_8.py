"""Suite #44 · Verificación integral de OR27 v6.1 (Iteración 8 · 10 Mejoras de Valor Real Costo-$0 · `ADR-035`).

Valida de extremo a extremo y 100% offline (0 red, 0 secretos, 0 PII):
1. Arranque rápido Cloud SQL (`omitido_patch=True` cuando `RUNNABLE`/`ALWAYS`) y autoesquema `schema_postgres.sql`.
2. Olas paralelas en DAG (`niveles_topologicos_dag`, `ThreadPoolExecutor` en `motor.producir`) y parches quirúrgicos `SEARCH/REPLACE`.
3. `Just-in-Time Steering` (`proceed | deny | guide | confirm | transform`) y auditor determinista `Agent SOPs` RFC 2119 (`MUST` / `MUST NOT`).
4. Streaming incremental en vivo (`MODEL_CALL_CHUNK` SSE) con redacción DLP L1.
5. Compuerta visual `G2-UI` con ratio de contraste WCAG 2.1, auditoría de herencia `stroke` en `<svg><text>` y persistencia de captura `.png`.
6. Descubrimiento y ejecución aislada políglota `Node.js / TypeScript` (`node --test` + `--experimental-strip-types`) y validador de suite ciega.
7. Modo `CodeAgent` analítico de 1 turno con sandbox AST 0-red, insumos de solo lectura y verificación `G2`.
8. `#empresas` sobre cola durable (`kind="ejecutar_corrida_empresa"`), olas departamentales paralelas reales y auditoría SOP RFC 2119.
9. Optimizador reflexivo de prompts estilo `DSPy GEPA` con frontera de Pareto, `Eval Gate` obligatorio y puente `@kbench.task` costo-$0.
10. Nueva vista frontend `#gobierno` (paridad estricta DOM) y adaptador `ACP` (`Agent Client Protocol` en `/api/acp` y `stdio --acp`).
"""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

PNG_1X1_VALIDO = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82"
)


class VerificarIteracion8OR27(unittest.TestCase):
    def setUp(self):
        from app import (
            cola,
            empresas_gemelas,
            estado as db,
            eventos,
            finops,
            gobierno_claves,
            mcp_servidor,
            memoria,
        )

        base = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="or27-iter8-test-")))
        self.base = base
        self.enterContext(patch.object(db, "DB", base / "iter8.sqlite"))
        self.enterContext(patch.object(db, "TASKS", base / "tareas"))
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "OR27_WORKDIR": str(base),
                    "OR27_DB_BACKEND": "sqlite",
                    "OR27_EMBEDDINGS": "0",
                    "OR27_EMPRESAS_MODO_OFFLINE": "1",
                    "OR27_MCP_BACKEND": "direct",
                },
                clear=False,
            )
        )
        os.environ.pop("OR27_SUBAGENTE_INTERNO", None)
        os.environ.pop("OR27_MCP_REQUIRE_VIRTUAL_KEY", None)
        os.environ.pop("OR27_VIRTUAL_API_KEY", None)

        mcp_servidor._DBS_INICIALIZADAS.clear()
        mcp_servidor._SESIONES_ACP.clear()
        db.iniciar()
        memoria.iniciar()
        cola.asegurar_tabla_sqlite()
        eventos.asegurar_tabla_sqlite()
        finops.asegurar_tabla_finops()
        gobierno_claves.asegurar_tablas_gobierno()
        empresas_gemelas.asegurar_tablas_empresas()

    def tearDown(self):
        from app import cola, mcp_servidor

        desp = getattr(cola, "_DESPACHADOR_ACTIVO", None)
        if desp is not None:
            desp.detener(timeout=2.0)
        mcp_servidor._DBS_INICIALIZADAS.clear()
        mcp_servidor._SESIONES_ACP.clear()

    def test_01_cloud_sql_fast_path_y_autoesquema(self):
        from app import gcp_provision
        from app.almacen import postgres

        tablas = postgres.tablas_requeridas_esquema()
        self.assertGreaterEqual(len(tablas), 15)
        for esperada in (
            "orquestador.tasks",
            "orquestador.jobs",
            "orquestador.virtual_api_keys",
            "orquestador.credential_audit_log",
            "orquestador.empresas_gemelas",
            "orquestador.corridas_empresa",
            "memoria.chunks",
        ):
            self.assertIn(esperada, tablas)

        cfg_falsa = SimpleNamespace(project_id="or27-lab-2026", sql_instance="or27-pg-central")
        llamadas_gcloud: list[tuple[str, ...]] = []

        def _fake_gcloud(*args, **_kwargs):
            llamadas_gcloud.append(tuple(str(a) for a in args))
            if args[:3] == ("sql", "instances", "describe"):
                return {"state": "RUNNABLE", "settings": {"activationPolicy": "ALWAYS"}}
            return {}

        with patch.object(gcp_provision, "cargar_config_gcp", return_value=cfg_falsa), patch.object(
            gcp_provision, "_gcloud", side_effect=_fake_gcloud
        ):
            res_fast = gcp_provision.controlar_sql(True)
            self.assertTrue(res_fast["omitido_patch"])
            self.assertEqual(res_fast["state"], "RUNNABLE")
            self.assertEqual(len(llamadas_gcloud), 1)

        with patch.object(postgres, "tablas_faltantes_pg", return_value=[]) as m_faltan, patch.object(
            postgres, "aplicar_esquema_admin_gcp"
        ) as m_admin:
            ok_esq = postgres.asegurar_esquema_postgres_completo(auto_migrar=True)
            self.assertTrue(ok_esq["completo"])
            self.assertFalse(ok_esq["migracion_ejecutada"])
            m_faltan.assert_called_once()
            m_admin.assert_not_called()

        secuencia_faltantes = [["orquestador.empresas_gemelas"], []]
        with patch.object(postgres, "tablas_faltantes_pg", side_effect=secuencia_faltantes), patch.object(
            postgres,
            "aplicar_esquema_admin_gcp",
            return_value={"instance": "or27-pg-central", "database": "or27_estado"},
        ) as m_admin2:
            mig_esq = postgres.asegurar_esquema_postgres_completo(auto_migrar=True)
            self.assertTrue(mig_esq["completo"])
            self.assertTrue(mig_esq["migracion_ejecutada"])
            self.assertEqual(mig_esq["migradas"], ["orquestador.empresas_gemelas"])
            m_admin2.assert_called_once()

    def test_01b_cloud_sql_relee_politica_tras_patch(self):
        """I16-5.4 (O5): `controlar_sql` informa la política observada tras el patch, no la pedida."""
        from app import gcp_provision

        cfg_falsa = SimpleNamespace(project_id="or27-lab-2026", sql_instance="or27-pg-central")

        def _simular(politicas_releidas: list[str]):
            llamadas: list[tuple[str, ...]] = []
            pendientes = list(politicas_releidas)

            def _fake_gcloud(*args, **_kwargs):
                llamadas.append(tuple(str(a) for a in args))
                if args[:3] == ("sql", "instances", "describe"):
                    return {"state": "RUNNABLE", "settings": {"activationPolicy": pendientes.pop(0)}}
                return {}  # el patch "tiene éxito" (gcloud devolvió código 0)

            return llamadas, _fake_gcloud

        # 1) La orden de apagado "tiene éxito" pero la relectura sigue en ALWAYS -> no aplicado (la base sigue facturando)
        llamadas, falso = _simular(["ALWAYS", "ALWAYS"])
        with patch.object(gcp_provision, "cargar_config_gcp", return_value=cfg_falsa), patch.object(
            gcp_provision, "_gcloud", side_effect=falso
        ):
            with self.assertRaises(gcp_provision.ErrorAprovisionamientoGCP) as ctx:
                gcp_provision.controlar_sql(False)
        self.assertIn("NEVER", str(ctx.exception))
        self.assertIn("ALWAYS", str(ctx.exception))
        self.assertEqual([c[2] for c in llamadas], ["describe", "patch", "describe"])
        self.assertIn("--activation-policy=NEVER", llamadas[1])

        # 2) El CLI `sql-stop` termina con código distinto de 0 (lo que detener_or27_cloud.ps1 comprueba)
        llamadas, falso = _simular(["ALWAYS", "ALWAYS"])
        with patch.object(gcp_provision, "cargar_config_gcp", return_value=cfg_falsa), patch.object(
            gcp_provision, "_gcloud", side_effect=falso
        ):
            with self.assertRaises(SystemExit) as salida:
                gcp_provision.main(["sql-stop"])
        self.assertNotIn(salida.exception.code, (0, None))

        # 3) Encendido que no se aplica -> tampoco se informa como aplicado
        llamadas, falso = _simular(["NEVER", "NEVER"])
        with patch.object(gcp_provision, "cargar_config_gcp", return_value=cfg_falsa), patch.object(
            gcp_provision, "_gcloud", side_effect=falso
        ):
            with self.assertRaises(gcp_provision.ErrorAprovisionamientoGCP):
                gcp_provision.controlar_sql(True)

        # 4) Cambio confirmado por la relectura -> se devuelve la política observada
        llamadas, falso = _simular(["ALWAYS", "NEVER"])
        with patch.object(gcp_provision, "cargar_config_gcp", return_value=cfg_falsa), patch.object(
            gcp_provision, "_gcloud", side_effect=falso
        ):
            res = gcp_provision.controlar_sql(False)
        self.assertEqual(res["activationPolicy"], "NEVER")
        self.assertFalse(res["omitido_patch"])
        self.assertEqual(len(llamadas), 3)

    def test_02_olas_paralelas_dag_y_parches_quirurgicos_search_replace(self):
        from app import compuertas, contratos, estado as db, eventos, motor
        from app.proveedores import Fallo

        pasos = [
            {"titulo": "Base", "instruccion": "Crea core.py", "tipo": "codigo", "rutas": ["core.py"], "depende_de": [], "estado": "pendiente", "modelo": ""},
            {"titulo": "Rama A", "instruccion": "Crea mod_a.py", "tipo": "codigo", "rutas": ["mod_a.py"], "depende_de": [0], "estado": "pendiente", "modelo": ""},
            {"titulo": "Rama B", "instruccion": "Crea mod_b.py", "tipo": "codigo", "rutas": ["mod_b.py"], "depende_de": [0], "estado": "pendiente", "modelo": ""},
            {"titulo": "Síntesis", "instruccion": "Crea app.py", "tipo": "codigo", "rutas": ["app.py"], "depende_de": [1, 2], "estado": "pendiente", "modelo": ""},
        ]
        aciclico, olas = compuertas.niveles_topologicos_dag(pasos)
        self.assertTrue(aciclico)
        self.assertEqual(olas, [[0], [1, 2], [3]])

        # Si dos pasos paralelos declaran la misma ruta de salida, deben subdividirse para evitar colisión
        pasos_colision = [
            {"rutas": ["compartido.py"], "depende_de": []},
            {"rutas": ["compartido.py"], "depende_de": []},
        ]
        ok_col, olas_col = compuertas.niveles_topologicos_dag(pasos_colision)
        self.assertTrue(ok_col)
        self.assertEqual(len(olas_col), 2)

        # Parches quirúrgicos SEARCH/REPLACE
        base_py = "def calcular(x: int) -> int:\n    return x + 1\n\ndef auxiliar() -> str:\n    return 'ok'\n"
        parche_sr = (
            "<<<<<<< SEARCH\n"
            "def calcular(x: int) -> int:\n"
            "    return x + 1\n"
            "=======\n"
            "def calcular(x: int) -> int:\n"
            "    return (x * 2) + 1\n"
            ">>>>>>> REPLACE"
        )
        resuelto = contratos.resolver_archivos_con_parches_quirurgicos(
            {"archivos": [{"ruta": "calc.py", "contenido": parche_sr}]},
            [{"ruta": "calc.py", "contenido": base_py}],
        )
        self.assertIn("return (x * 2) + 1", resuelto["archivos"][0]["contenido"])
        self.assertIn("def auxiliar()", resuelto["archivos"][0]["contenido"])

        with self.assertRaises(Fallo):
            contratos.expandir_bloques_search_replace(
                base_py,
                "<<<<<<< SEARCH\ndef inexistente():\n    pass\n=======\ndef nuevo():\n    pass\n>>>>>>> REPLACE",
                ruta="calc.py",
            )

        # Ejecución real concurrente de una ola paralela en motor.producir()
        tid = db.crear("Construir módulos independientes en paralelo", modo="texto")
        tarea = db.obtener(tid)
        tarea["plan"] = pasos
        tarea["flujo"]["criterios"] = ["Módulos A y B válidos"]
        db.actualizar(tarea)

        barrera = threading.Barrier(2, timeout=4.0)
        hilos_ola: set[int] = set()
        candado = threading.Lock()

        class _SelectorParaleloFalso:
            def __init__(self, t_ref):
                self.tarea = t_ref

            def pedir(self, etapa, rol, prompt, esquema, validador, **kwargs):
                rutas_p = kwargs["step"]["rutas"]
                if rutas_p in (["mod_a.py"], ["mod_b.py"]):
                    with candado:
                        hilos_ola.add(threading.get_ident())
                    barrera.wait()
                archivos_gen = [{"ruta": r, "contenido": f"VALOR = {r!r}\n"} for r in rutas_p]
                validados = validador({"archivos": archivos_gen})
                return validados, "gemini:gemini-pro", 1

        sel = _SelectorParaleloFalso(tarea)
        motor.producir(tarea, sel)
        eventos_capturados = eventos.BUS.historial(tid)

        self.assertEqual(len(hilos_ola), 2, "Los pasos paralelos p2a y p2b deben ejecutarse en 2 hilos concurrentes.")
        rutas_finales = sorted(a["ruta"] for a in motor.leer_version(tarea))
        self.assertEqual(rutas_finales, ["app.py", "core.py", "mod_a.py", "mod_b.py"])
        self.assertTrue(
            any(
                e.get("event_type") == "DIAGNOSTIC_SIGNAL"
                and (e.get("payload") or {}).get("signal") == "DAG_PARALLEL_WAVE"
                for e in eventos_capturados
            )
        )

    def test_03_just_in_time_steering_y_auditor_sops_rfc2119(self):
        from app import compuertas

        self.assertEqual(compuertas.evaluar_intervencion_compuerta()["verbo"], "proceed")
        self.assertEqual(
            compuertas.evaluar_intervencion_compuerta(errores_bloqueantes=["SQLi"])["verbo"],
            "deny",
        )
        self.assertEqual(compuertas.evaluar_intervencion_compuerta(requiere_hitl=True)["verbo"], "confirm")
        self.assertEqual(
            compuertas.evaluar_intervencion_compuerta(texto_original="a", texto_transformado="b")["verbo"],
            "transform",
        )
        self.assertEqual(
            compuertas.evaluar_intervencion_compuerta(guia_steering="Usa /healthz")["verbo"],
            "guide",
        )

        # Zero Context Bloat cuando no hay patrón de fallo coincidente
        self.assertEqual(compuertas.generar_steering_just_in_time("Ajusta redacción del párrafo 2."), "")

        guia = compuertas.generar_steering_just_in_time(
            "Fallo de arranque_web en /healthz, G2-Sec detectó eval( y fórmula #DIV/0! en reporte.xlsx",
            rutas=["server.py", "reporte.xlsx"],
        )
        self.assertGreater(len(guia), 40)
        self.assertLessEqual(len(guia), 600)
        self.assertIn("STEERING WEB", guia)
        self.assertIn("STEERING G2-SEC", guia)
        self.assertIn("STEERING EXCEL", guia)

        reglas_sop = [
            "El entregable MUST incluir `/healthz` y `portafolio_viabilidad.xlsx`.",
            "El código MUST NOT contener `TODO` ni `shell=True`.",
        ]
        ok_sop = compuertas.auditar_clausulas_sop_rfc2119(
            reglas_sop,
            [
                {"ruta": "server.py", "contenido": "def health(): return '/healthz'\n"},
                {"ruta": "portafolio_viabilidad.xlsx", "contenido": ""},
            ],
        )
        self.assertTrue(ok_sop["aprobado"])
        self.assertEqual(ok_sop["clausulas_evaluadas"], 2)

        mal_sop = compuertas.auditar_clausulas_sop_rfc2119(
            reglas_sop,
            [{"ruta": "server.py", "contenido": "# TODO arreglar\nsubprocess.run('ls', shell=True)\n"}],
        )
        self.assertFalse(mal_sop["aprobado"])
        tipos_v = {v["tipo"] for v in mal_sop["violaciones"]}
        self.assertEqual(tipos_v, {"MUST", "MUST_NOT"})

    def test_04_streaming_incremental_model_call_chunk(self):
        import subprocess
        from app import estado as db, eventos, proveedores

        self.assertIn("MODEL_CALL_CHUNK", eventos.TIPOS_EVENTO)
        tid = db.crear("Prueba streaming incremental", modo="texto")
        script = (
            "import json, sys, time; "
            "sys.stdout.write(json.dumps({'type':'content_block_delta','delta':{'text':'Analizando arquitectura limpia...'}}) + '\\n'); "
            "sys.stdout.flush(); "
            "time.sleep(0.42); "
            "sys.stdout.write(json.dumps({'type':'content_block_delta','delta':{'text':'Token or27_vk_abcd1234_SecretoDePrueba999999 listo.'}}) + '\\n'); "
            "sys.stdout.flush()"
        )
        with proveedores.contexto_llamada(task_id=tid, turno=1, etapa="produccion"):
            res = proveedores.ejecutar_proceso_cli(
                subprocess,
                [sys.executable, "-X", "utf8", "-c", script],
                cwd=self.base,
                entrada_bytes=b"",
                env=dict(os.environ),
                timeout=15,
                cli_name="claude",
            )
        self.assertEqual(res.returncode, 0)
        recibidos = [ev for ev in eventos.BUS.historial(tid) if ev.get("event_type") == "MODEL_CALL_CHUNK"]
        self.assertGreaterEqual(len(recibidos), 1)
        concat_deltas = " ".join(str(e["payload"].get("delta") or "") for e in recibidos)
        self.assertNotIn("SecretoDePrueba999999", concat_deltas)

    def test_05_g2_ui_contraste_wcag_svg_y_captura_png(self):
        from app import verificacion_ui_preview as vui

        self.assertGreater(vui.ratio_contraste_wcag("#f1f5f9", "#081414"), 12.0)
        self.assertLess(vui.ratio_contraste_wcag("#102424", "#081414"), 1.5)

        html_svg_malo = (
            "<!doctype html><html><head><style>svg { stroke: currentColor; stroke-width: 1.85; }</style></head>"
            "<body><main><h1>Campus</h1><svg><text x='10' y='20'>Nodo</text></svg></main></body></html>"
        )
        aud_malo = vui.auditar_contraste_y_svg_legible(html_svg_malo)
        self.assertFalse(aud_malo["aprobado"])

        html_svg_bueno = (
            "<!doctype html><html><head><style>svg { stroke: currentColor; } svg text { stroke: none; }</style></head>"
            "<body><main><h1 style='color:#f8fafc;background:#0f172a'>Campus Legible</h1>"
            "<svg><text x='10' y='20'>Nodo Nítido</text></svg></main></body></html>"
        )
        aud_bueno = vui.auditar_contraste_y_svg_legible(html_svg_bueno)
        self.assertTrue(aud_bueno["aprobado"])

        ruta_png = self.base / "evidencia_ui" / "g2_ui_preview.png"
        res_ui = vui.verificar_preview_ui(
            "http://127.0.0.1:8765/preview/demo1/",
            usar_navegador_headless=True,
            guardar_captura_en=ruta_png,
            browser_runner=lambda _url, exigir_webgl_3d=False: {
                "motor": "playwright-chromium-headless",
                "status_http": 200,
                "html": html_svg_bueno,
                "console_errors": [],
                "webgl_vivo": True,
                "screenshot_png": PNG_1X1_VALIDO,
            },
        )
        self.assertTrue(res_ui["aprobado"])
        self.assertTrue(ruta_png.is_file())
        self.assertEqual(res_ui["captura_png"]["bytes"], len(PNG_1X1_VALIDO))

        with self.assertRaises(vui.ErrorSeguridadPreviewUI):
            vui.verificar_preview_ui("http://169.254.169.254/latest/meta-data/")

    def test_06_descubrimiento_y_ejecucion_poliglota_node_ts(self):
        from app import ejecucion, verificacion
        from app.proveedores import Fallo

        archivos_ok = [
            {"ruta": "math_util.mjs", "contenido": "export function sumar(a, b) { return a + b; }\n"},
            {
                "ruta": "math_util.test.mjs",
                "contenido": (
                    "import test from 'node:test';\n"
                    "import assert from 'node:assert/strict';\n"
                    "import { sumar } from './math_util.mjs';\n"
                    "test('suma exacta', () => { assert.equal(sumar(7, 5), 12); });\n"
                ),
            },
            {
                "ruta": "typed.test.ts",
                "contenido": (
                    "import test from 'node:test';\n"
                    "import assert from 'node:assert/strict';\n"
                    "function doble(n: number): number { return n * 2; }\n"
                    "test('typescript strip-types', () => { assert.equal(doble(9), 18); });\n"
                ),
            },
        ]
        detectadas = ejecucion.detectar_pruebas_node(archivos_ok)
        self.assertEqual(detectadas, ["math_util.test.mjs", "typed.test.ts"])

        res_ok = ejecucion.ejecutar_pruebas_node_aisladas(archivos_ok)
        if res_ok["ok"] is not None:
            self.assertTrue(res_ok["ok"], res_ok.get("error"))

        archivos_fail = [
            archivos_ok[0],
            {
                "ruta": "math_util.test.mjs",
                "contenido": (
                    "import test from 'node:test';\n"
                    "import assert from 'node:assert/strict';\n"
                    "test('falla controlada', () => { assert.equal(2 + 2, 5); });\n"
                ),
            },
        ]
        res_fail = ejecucion.ejecutar_pruebas_node_aisladas(archivos_fail)
        if res_fail["ok"] is not None:
            self.assertFalse(res_fail["ok"])

        suite_limpia = {
            "archivos": [
                {
                    "ruta": verificacion.NOMBRE_NODE,
                    "contenido": "import test from 'node:test';\nimport assert from 'node:assert/strict';\nimport { sumar } from './calc.mjs';\n"
                    "test('r1', () => { assert.equal(sumar(1, 2), 3); assert.equal(sumar(0, 0), 0); assert.notEqual(sumar(1, 1), 3); });\n",
                }
            ]
        }
        self.assertEqual(len(verificacion.validar_suite_node(suite_limpia)), 1)

        with self.assertRaises(Fallo):
            verificacion.validar_suite_node(
                {
                    "archivos": [
                        {
                            "ruta": verificacion.NOMBRE_NODE,
                            "contenido": "import { execSync } from 'node:child_process';\ntest('x', () => {});\n",
                        }
                    ]
                }
            )

    def test_07_code_agent_analitico_un_turno_ast_y_confinamiento(self):
        from app import code_agent, ejecucion, server

        def _fake_container_exec(script_py: str, **_kwargs):
            ns: dict = {}
            exec(compile(script_py, "<contenedor_simulado>", "exec"), ns, ns)  # noqa: S102
            # Capturar stdout real con redirect_stdout
            import contextlib

            buf = io.StringIO()
            ns2: dict = {}
            with contextlib.redirect_stdout(buf):
                exec(compile(script_py, "<contenedor_simulado>", "exec"), ns2, ns2)  # noqa: S102
            return {"ok": True, "salida": buf.getvalue(), "error": "", "motor": "Docker · Python 3.13"}

        codigo_analitico = (
            "ventas = INSUMOS_OR27['series']\n"
            "media = round(statistics.mean(ventas), 2)\n"
            "acumulado = sum(ventas)\n"
            "publicar_resultado({'media': media, 'acumulado': acumulado, 'n': len(ventas)})\n"
        )
        # Sin contenedor disponible, jamás ejecuta en host sys.executable (U-1.2)
        with patch.object(ejecucion, "ejecutar", side_effect=ValueError("Sin contenedor local")):
            res_sin = code_agent.ejecutar_turno_code_agent(
                objetivo="Calcular media sin contenedor",
                insumos={"series": [1.0, 2.0]},
                codigo_python=codigo_analitico,
            )
            self.assertFalse(res_sin["ok"])
            self.assertTrue(res_sin["sin_sandbox_aislado"])

        with patch.object(ejecucion, "ejecutar", side_effect=_fake_container_exec):
            res = code_agent.ejecutar_turno_code_agent(
                objetivo="Calcular media y acumulado de ventas trimestrales",
                insumos={"series": [120.0, 150.0, 180.0, 230.0]},
                codigo_python=codigo_analitico,
            )
            self.assertTrue(res["ok"])
            self.assertTrue(res["g2_artefacto"]["valido"])
            self.assertEqual(res["resultado"], {"media": 170.0, "acumulado": 680.0, "n": 4})

            for prohibido in (
                "import subprocess\n",
                "import socket\n",
                "import os\n",
                "import nt\n",
                "import importlib\n",
                "from pathlib import Path\n",
                "x = eval('1+1')\n",
                "x = getattr(INSUMOS_OR27, 'keys')\n",
                "x = ().__class__\n",
            ):
                with self.assertRaises(code_agent.ErrorSeguridadCodeAgent):
                    code_agent.validar_ast_code_agent(prohibido)

            with TestClient(server.app) as client:
                # I16-2.1/2.6: estas rutas son administrativas; la prueba actúa como la página local con sesión
                client.headers.update({"Sec-Fetch-Site": "same-origin"})
                client.headers.update({"X-OR27-Token": client.get("/api/sesion").json()["csrf_token"]})
                r_est = client.get("/api/code-agent/estado")
                self.assertEqual(r_est.status_code, 200)
                self.assertTrue(r_est.json()["ejecucion_host_deshabilitada"])

                r_ok = client.post(
                    "/api/code-agent/ejecutar",
                    json={
                        "objetivo": "Cruce analítico de margen bruto",
                        "insumos": {"ingresos": 500, "costos": 320},
                        "codigo_python": "publicar_resultado({'margen': INSUMOS_OR27['ingresos'] - INSUMOS_OR27['costos']})",
                    },
                )
                self.assertEqual(r_ok.status_code, 200)
                self.assertTrue(r_ok.json()["ok"])
                self.assertEqual(r_ok.json()["resultado"]["margen"], 180)

                r_blk = client.post(
                    "/api/code-agent/ejecutar",
                    json={"objetivo": "Intento inválido", "insumos": {}, "codigo_python": "import socket\n"},
                )
                self.assertEqual(r_blk.status_code, 403)

    def test_08_empresas_cola_durable_olas_paralelas_y_enriquecimiento(self):
        from app import cola, empresas_gemelas, server

        emp = empresas_gemelas.obtener_empresa_gemela("agencia-radar-maquetas-saas")
        deptos_est = empresas_gemelas._departamentos_por_escala(emp, "estudio")
        olas = empresas_gemelas.agrupar_olas_departamentales(deptos_est)
        olas_paralelas = [o for o in olas if len(o) > 1]
        self.assertGreaterEqual(len(olas_paralelas), 1)
        self.assertGreaterEqual(len(olas_paralelas[0]), 2)

        with TestClient(server.app) as client:
            # I16-2.1/2.6: estas rutas son administrativas; la prueba actúa como la página local con sesión
            client.headers.update({"Sec-Fetch-Site": "same-origin"})
            client.headers.update({"X-OR27-Token": client.get("/api/sesion").json()["csrf_token"]})
            self.assertTrue(cola.despachador_activo())
            resp = client.post(
                "/api/empresas/corridas",
                json={
                    "empresa_id": "agencia-radar-maquetas-saas",
                    "objetivo": "Descubrir micro-SaaS vertical B2B para logística de cadena de frío farmacéutica",
                    "escala": "estudio",
                    "modo_ceo": False,
                    "sincrono": False,
                },
            )
            self.assertEqual(resp.status_code, 200)
            cid = resp.json()["id"]

            # Esperar a que el DespachadorDurable procese el job `ejecutar_corrida_empresa`
            # Plazo monotónico holgado: con la batería en paralelo el worker tarda más que los 8 s fijos originales
            final = None
            limite = time.monotonic() + 45.0
            while time.monotonic() < limite:
                r_det = client.get(f"/api/empresas/corridas/{cid}")
                self.assertEqual(r_det.status_code, 200)
                det = r_det.json()
                if det["status"] in ("completada", "fallida"):
                    final = det
                    break
                time.sleep(0.08)

            self.assertIsNotNone(final, "El worker durable no completó la corrida de empresa a tiempo.")
            self.assertEqual(final["status"], "completada")
            self.assertEqual(final["version_usd"], "v1.0")
            self.assertTrue(final["expediente"]["verificacion_g2"].get("sop_rfc2119_ok"))
            self.assertTrue(
                any(ev.get("tipo") == "COMPANY_PARALLEL_WAVE_STARTED" for ev in (final.get("eventos") or []))
            )

            # Simular corrida huérfana de Empresa 1 sin job activo y verificar auto-reconciliación + PDF multipágina G2
            corrida_hub = empresas_gemelas.iniciar_corrida_empresa(
                empresa_id="estudio-imagineering-hub",
                objetivo="Cuento corto ilustrado en PDF para niños sobre recordar con cariño a su abuelo",
                escala="agil",
                modo_ceo=False,
                ejecutar_en_hilo=False,
            )
            self.assertEqual(corrida_hub["status"], "completada")
            rutas_hub = {e["ruta"] for e in corrida_hub["entregables"]}
            self.assertTrue(any(r.endswith("_listo_para_imprimir.pdf") for r in rutas_hub))
            self.assertTrue(corrida_hub["expediente"]["g2_producto"]["aprobado"])
            self.assertEqual(corrida_hub["expediente"]["g2_producto"]["jerga_filtrada"], [])

            # Forzar estado huérfano `ejecutando` sin job activo y probar reconciliar_corridas_huerfanas()
            corrida_hub["status"] = "ejecutando"
            corrida_hub["expediente"]["durable_job_id"] = ""
            empresas_gemelas._guardar_corrida_db(corrida_hub)
            rec = empresas_gemelas.reconciliar_corridas_huerfanas()
            self.assertIn(corrida_hub["id"], rec["reanudadas"])
            for _ in range(250):
                if empresas_gemelas.obtener_corrida_empresa(corrida_hub["id"])["status"] == "completada":
                    break
                time.sleep(0.08)
            self.assertEqual(empresas_gemelas.obtener_corrida_empresa(corrida_hub["id"])["status"], "completada")

    def test_09_optimizador_reflexivo_gepa_pareto_y_eval_gate(self):
        from app import prompts_registro, server
        from evaluacion import optimizar_prompts_gepa as gepa

        sha_antes = prompts_registro.ruta_registro_prompts().read_bytes()
        ciclo = gepa.ejecutar_ciclo_gepa(plantilla_clave="productor", generar_script_kaggle=True)
        sha_despues = prompts_registro.ruta_registro_prompts().read_bytes()

        self.assertEqual(sha_antes, sha_despues, "GEPA dry-run jamás debe mutar inventario/prompts.json en disco.")
        self.assertEqual(ciclo["modo"], "dry_run_seguro")
        self.assertGreaterEqual(ciclo["aprobados_eval_gate"], 2)
        self.assertGreaterEqual(len(ciclo["frontera_pareto"]), 1)
        self.assertIsNotNone(ciclo["recomendado"])
        self.assertTrue(ciclo["kaggle_benchmarks"]["valido_ast"])
        self.assertEqual(ciclo["kaggle_benchmarks"]["desembolso_neto_usd"], 0.0)

        with TestClient(server.app) as client:
            # I16-2.1/2.6: estas rutas son administrativas; la prueba actúa como la página local con sesión
            client.headers.update({"Sec-Fetch-Site": "same-origin"})
            client.headers.update({"X-OR27-Token": client.get("/api/sesion").json()["csrf_token"]})
            r_get = client.get("/api/evaluacion/gepa?plantilla_clave=corrector")
            self.assertEqual(r_get.status_code, 200)
            self.assertEqual(r_get.json()["plantilla_evaluada"], "corrector")

            r_post = client.post(
                "/api/evaluacion/gepa/evolucionar",
                json={
                    "plantilla_clave": "productor",
                    "generar_script_kaggle": True,
                    "trazas_fallo": [{"caso": "UI-SVG", "motivo": "Texto SVG oscuro ilegible por herencia de stroke"}],
                },
            )
            self.assertEqual(r_post.status_code, 200)
            self.assertIn("svg_y_contraste_ui", r_post.json()["recomendado"]["lecciones_aplicadas"])

    def test_10_vista_gobierno_dom_parity_y_protocolo_acp(self):
        from app import estado as db, mcp_servidor, server

        with TestClient(server.app) as client:
            # I16-2.1/2.6: estas rutas son administrativas; la prueba actúa como la página local con sesión
            client.headers.update({"Sec-Fetch-Site": "same-origin"})
            client.headers.update({"X-OR27-Token": client.get("/api/sesion").json()["csrf_token"]})
            # 1) HTML / JS / CSS de la nueva vista #gobierno y paridad de IDs DOM
            html = client.get("/").text
            ui_js = client.get("/static/ui.js").text
            css = client.get("/static/style.css").text
            self.assertIn('id="governance"', html)
            self.assertIn('href="#gobierno"', html)
            self.assertIn("loadGovernance", ui_js)
            self.assertIn(".govKeyForm", css)

            ids_html = set(re.findall(r'\bid="([^"]+)"', html))
            ids_gov_js = set(re.findall(r'\$\(\s*["\'](gov[A-Za-z0-9_-]+)["\']\s*\)', ui_js))
            self.assertGreaterEqual(len(ids_gov_js), 10)
            self.assertEqual(ids_gov_js - ids_html, set())

            # 2) Protocolo ACP HTTP (/api/acp) desde un cliente IDE externo (sin cookies de sesión navegador)
            client.cookies.clear()
            r_info = client.get("/api/acp")
            self.assertEqual(r_info.status_code, 200)
            self.assertEqual(r_info.json()["protocol"], "ACP")

            r_init = client.post("/api/acp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
            self.assertEqual(r_init.status_code, 200)
            self.assertTrue(r_init.json()["result"]["agentCapabilities"]["loadSession"])

            r_new = client.post(
                "/api/acp",
                json={"jsonrpc": "2.0", "id": 2, "method": "session/new", "params": {"modo": "texto", "perfil_mcp": "P0"}},
            )
            sid = r_new.json()["result"]["sessionId"]
            self.assertTrue(sid.startswith("acp-"))

            tid_falso = db.crear("Tarea delegada desde editor ACP", modo="texto")
            with patch.object(
                mcp_servidor.PuenteControlOR27,
                "crear_tarea",
                return_value={"task_id": tid_falso, "status": "completada", "veredicto": "APROBADO", "review": "Entrega verificada G2."},
            ):
                r_prompt = client.post(
                    "/api/acp",
                    json={
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "session/prompt",
                        "params": {"sessionId": sid, "prompt": [{"type": "text", "text": "Genera módulo Python puro"}]},
                    },
                )
                res_p = r_prompt.json()["result"]
                self.assertEqual(res_p["taskId"], tid_falso)
                self.assertEqual(res_p["stopReason"], "end_turn")

            r_load = client.post(
                "/api/acp",
                json={"jsonrpc": "2.0", "id": 4, "method": "session/load", "params": {"sessionId": sid}},
            )
            self.assertEqual(r_load.json()["result"]["taskId"], tid_falso)

            # Guardia anti-recursión en ACP
            with patch.dict(os.environ, {"OR27_SUBAGENTE_INTERNO": "1"}, clear=False):
                r_rec = client.post("/api/acp", json={"jsonrpc": "2.0", "id": 5, "method": "initialize", "params": {}})
                self.assertIn("error", r_rec.json())

        # 3) ACP sobre stdio NDJSON (--acp)
        entrada = io.BytesIO(
            b'{"jsonrpc":"2.0","id":10,"method":"acp/initialize","params":{}}\n'
        )
        salida = io.BytesIO()
        rc = mcp_servidor.servir_mcp_stdio(entrada, salida, modo_acp=True)
        self.assertEqual(rc, 0)
        linea_out = json.loads(salida.getvalue().decode("utf-8").strip())
        self.assertEqual(linea_out["id"], 10)
        self.assertEqual(linea_out["result"]["agentInfo"]["name"], "or27-orchestrator")


if __name__ == "__main__":
    unittest.main()
