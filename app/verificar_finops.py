"""Suite de verificación offline para Capacidad 6.1 (FinOps para IA, catálogo versionado y contabilidad paralela FOCUS)."""
import ast
import re
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from . import contratos, estado as db, eventos, finops, finops_conciliacion, memoria, observabilidad, proveedores, selector, server



_RX_NOMBRE_IMPORTE = re.compile(r"(_usd|usd_|creditos_)", re.I)
_RX_NOMBRE_LIMITE = re.compile(r"(_usd|usd_|creditos_|rpm_limit|tpm_limit|tope_preventivo)", re.I)
_RX_ENV_LIMITE = re.compile(r"(USD|LIMIT|TOPE|CUOTA|PRESUPUESTO)")
_RX_NUMERO_TEXTO = re.compile(r"\d+(\.\d+)?")


def _es_literal_numerico(nodo) -> bool:
    if isinstance(nodo, ast.Constant):
        return isinstance(nodo.value, (int, float)) and not isinstance(nodo.value, bool)
    if isinstance(nodo, ast.UnaryOp):
        return _es_literal_numerico(nodo.operand)
    if isinstance(nodo, ast.BinOp):
        return _es_literal_numerico(nodo.left) and _es_literal_numerico(nodo.right)
    return False


def _valor_literal(nodo):
    try:
        return ast.literal_eval(nodo) if isinstance(nodo, ast.Constant) else eval(compile(ast.Expression(nodo), "<literal>", "eval"), {"__builtins__": {}})
    except Exception:
        return None


def _es_trivial(nodo) -> bool:
    return _valor_literal(nodo) in (0, 1)


def _lee_entorno(nodo) -> str:
    """Nombre de la variable si `nodo` es `os.getenv("X", …)` u `os.environ.get("X", …)`; si no, cadena vacía."""
    if not (isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Attribute) and nodo.args):
        return ""
    es_getenv = nodo.func.attr == "getenv"
    es_environ_get = nodo.func.attr == "get" and isinstance(nodo.func.value, ast.Attribute) and nodo.func.value.attr == "environ"
    if not (es_getenv or es_environ_get):
        return ""
    primero = nodo.args[0]
    return str(primero.value) if isinstance(primero, ast.Constant) and isinstance(primero.value, str) else ""


def _respaldo_numerico(nodo) -> bool:
    if not isinstance(nodo, ast.Constant):
        return False
    if isinstance(nodo.value, bool):
        return False
    if isinstance(nodo.value, (int, float)):
        return nodo.value not in (0, 1)
    return isinstance(nodo.value, str) and bool(_RX_NUMERO_TEXTO.fullmatch(nodo.value)) and nodo.value not in ("0", "1")


def _literales_monetarios_encubiertos(tree, rel: str) -> list[str]:
    """Topes e importes escritos en código con formas que la inspección de `test_01` no reconoce."""
    out: list[str] = []
    for nodo in ast.walk(tree):
        if isinstance(nodo, ast.BoolOp) and isinstance(nodo.op, ast.Or):
            var = _lee_entorno(nodo.values[0])
            if var and _RX_ENV_LIMITE.search(var) and _respaldo_numerico(nodo.values[-1]):
                out.append(f"{rel}:{nodo.lineno}: env {var} or {nodo.values[-1].value!r}")
        var = _lee_entorno(nodo)
        if var and _RX_ENV_LIMITE.search(var) and len(nodo.args) == 2 and _respaldo_numerico(nodo.args[1]):
            out.append(f"{rel}:{nodo.lineno}: env {var}, {nodo.args[1].value!r}")

        if isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name) and nodo.func.id in ("min", "max"):
            literales = [a for a in nodo.args if _es_literal_numerico(a) and not _es_trivial(a)]
            nombres = [
                x.id
                for a in nodo.args
                if not _es_literal_numerico(a) and not (isinstance(a, ast.Call) and isinstance(a.func, ast.Name) and a.func.id in ("min", "max"))
                for x in ast.walk(a)
                if isinstance(x, ast.Name)
            ]
            if literales and any(_RX_NOMBRE_IMPORTE.search(n) for n in nombres):
                out.append(f"{rel}:{nodo.lineno}: {nodo.func.id}({', '.join(str(_valor_literal(a)) for a in literales)}, …)")

        if (
            isinstance(nodo, ast.AnnAssign)
            and isinstance(nodo.target, ast.Name)
            and _RX_NOMBRE_LIMITE.search(nodo.target.id)
            and isinstance(nodo.value, ast.Call)
            and isinstance(nodo.value.func, ast.Name)
            and nodo.value.func.id == "Field"
        ):
            for kw in nodo.value.keywords:
                if kw.arg in ("le", "lt", "ge", "gt", "default") and _es_literal_numerico(kw.value) and not _es_trivial(kw.value):
                    out.append(f"{rel}:{nodo.lineno}: Field {nodo.target.id} {kw.arg}={_valor_literal(kw.value)}")

        if isinstance(nodo, ast.Assign) and isinstance(nodo.value, (ast.BinOp, ast.UnaryOp)) and _es_literal_numerico(nodo.value) and not _es_trivial(nodo.value):
            for tgt in nodo.targets:
                if isinstance(tgt, ast.Name) and _RX_NOMBRE_IMPORTE.search(tgt.id):
                    out.append(f"{rel}:{nodo.lineno}: {tgt.id} = {_valor_literal(nodo.value)}")

        if isinstance(nodo, ast.Call):
            for kw in nodo.keywords:
                if not kw.arg:
                    continue
                if "ttl_reserva" in kw.arg and _es_literal_numerico(kw.value):
                    out.append(f"{rel}:{nodo.lineno}: kw {kw.arg}={_valor_literal(kw.value)}")
                elif _RX_NOMBRE_IMPORTE.search(kw.arg) and isinstance(kw.value, (ast.BinOp, ast.UnaryOp)) and _es_literal_numerico(kw.value) and not _es_trivial(kw.value):
                    out.append(f"{rel}:{nodo.lineno}: kw {kw.arg}={_valor_literal(kw.value)}")

        if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args_pos = [*nodo.args.posonlyargs, *nodo.args.args]
            defs_pos = [None] * (len(args_pos) - len(nodo.args.defaults)) + list(nodo.args.defaults)
            for arg_n, def_n in [*zip(args_pos, defs_pos), *zip(nodo.args.kwonlyargs, nodo.args.kw_defaults)]:
                if def_n is None or not _es_literal_numerico(def_n):
                    continue
                if "ttl_reserva" in arg_n.arg:
                    out.append(f"{rel}:{nodo.lineno}: def {nodo.name}({arg_n.arg}={_valor_literal(def_n)})")
                elif _RX_NOMBRE_IMPORTE.search(arg_n.arg) and not isinstance(def_n, ast.Constant) and not _es_trivial(def_n):
                    out.append(f"{rel}:{nodo.lineno}: def {nodo.name}({arg_n.arg}={_valor_literal(def_n)})")
    return out


class VerificarFinOps(unittest.TestCase):
    def test_01_catalogo_versionado_valido_y_cero_precios_hardcodeados_en_codigo(self):
        cat = finops.cargar_catalogo_precios()
        self.assertRegex(cat["fecha_vigencia"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertTrue(cat["fuente_oficial_url"].startswith("https://cloud.google.com/"))
        self.assertEqual(cat["moneda"], "USD")
        self.assertEqual(cat["presupuestos_defecto"]["modo_predeterminado"], "simulacion_paralela")

        # U-3.4: Todos los perfiles inventariados en RUTAS deben resolver a entrada explícita en "modelos" (0 respaldos "familia:*")
        for clave, ruta in proveedores.RUTAS.items():
            nombre_tarifa, tarifa = finops.resolver_tarifa_modelo(ruta.canonico or ruta.modelo, familia=ruta.familia, catalogo=cat)
            self.assertIn(tarifa["tier_economico"], finops.TIERS_VALIDOS, clave)
            self.assertTrue(nombre_tarifa)
            self.assertFalse(
                nombre_tarifa.startswith("familia:"),
                f"El perfil {clave} ({ruta.canonico or ruta.modelo}) cayó a respaldo genérico {nombre_tarifa}; debe existir en precios_modelos.json['modelos'].",
            )

        # Inspección AST 1: app/finops.py no debe contener constantes flotantes de precios de modelos en el código Python
        ruta_py = Path(finops.__file__)
        arbol = ast.parse(ruta_py.read_text(encoding="utf-8"))
        flotantes_no_triviales = [
            nodo.value
            for nodo in ast.walk(arbol)
            if isinstance(nodo, ast.Constant)
            and isinstance(nodo.value, float)
            and nodo.value not in (0.0, 1.0)
        ]
        self.assertEqual(
            flotantes_no_triviales,
            [],
            f"Se detectaron literales flotantes fijos en app/finops.py en vez de leer precios_modelos.json: {flotantes_no_triviales}",
        )

        # U-3.2 + I15-3.1 (C1/C2): Inspección AST extendida a todo app/ y evaluacion/ (excluyendo suites verificar_* y módulo congelado #empresas):
        # Cero asignaciones literales, diccionarios, defaults de parámetros, .get(k, literal) o kwargs con semántica monetaria/cuota.
        self.assertIn("metadatos_familias", cat)
        self.assertIn("tipo_cambio_referencial", cat)
        self.assertGreater(float(cat["tipo_cambio_referencial"]["mxn_por_usd"]), 0.0)
        for fam_k in cat["familias_respaldo"]:
            self.assertIn(fam_k, cat["metadatos_familias"])
            self.assertTrue(str(cat["metadatos_familias"][fam_k]["fuente_oficial_url"]).startswith("https://"))

        violaciones_ast = []
        prefijos_prohibidos = ("PRECIO_", "TARIFA_", "CREDITO_", "TOPE_PREVENTIVO_")
        sufijos_prohibidos = ("_USD", "_COMANDOS_MES_FREE", "_MSG_DIA_FREE", "_LLAMADAS_MES_FREE", "_LLAMADAS_MES", "_CREDITOS_MES", "_TOKENS_DIA")
        patrones_arg_monetario = ("_usd", "tope_preventivo", "umbral_alerta_semanal_pct", "creditos_")
        for carpeta in (db.ROOT / "app", db.ROOT / "evaluacion"):
            for py_file in sorted(carpeta.rglob("*.py")):
                if py_file.name.startswith("verificar") or "empresas" in py_file.name:
                    continue
                tree = ast.parse(py_file.read_text(encoding="utf-8"))
                rel = py_file.relative_to(db.ROOT)
                for nodo in ast.walk(tree):
                    if isinstance(nodo, ast.Assign) and isinstance(nodo.value, ast.Constant) and isinstance(nodo.value.value, (int, float)) and not isinstance(nodo.value.value, bool):
                        if nodo.value.value in (0, 0.0):
                            continue
                        for tgt in nodo.targets:
                            if isinstance(tgt, ast.Name) and (
                                tgt.id.startswith(prefijos_prohibidos) or tgt.id.endswith(sufijos_prohibidos)
                            ):
                                violaciones_ast.append(f"{rel}:{nodo.lineno}:{tgt.id}={nodo.value.value}")
                    elif isinstance(nodo, ast.Dict):
                        for k_node, v_node in zip(nodo.keys, nodo.values):
                            if (
                                isinstance(k_node, ast.Constant)
                                and isinstance(k_node.value, str)
                                and (k_node.value.endswith("_usd") or "tope_preventivo" in k_node.value or k_node.value.startswith("creditos_"))
                                and isinstance(v_node, ast.Constant)
                                and isinstance(v_node.value, (int, float))
                                and not isinstance(v_node.value, bool)
                                and v_node.value not in (0, 0.0)
                            ):
                                violaciones_ast.append(f"{rel}:{nodo.lineno}:{k_node.value}={v_node.value}")
                    elif isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        args_pos = [*nodo.args.posonlyargs, *nodo.args.args]
                        defs_pos = [None] * (len(args_pos) - len(nodo.args.defaults)) + list(nodo.args.defaults)
                        for arg_n, def_n in [*zip(args_pos, defs_pos), *zip(nodo.args.kwonlyargs, nodo.args.kw_defaults)]:
                            if (
                                def_n is not None
                                and isinstance(def_n, ast.Constant)
                                and isinstance(def_n.value, (int, float))
                                and not isinstance(def_n.value, bool)
                                and def_n.value not in (0, 0.0)
                                and any(p in arg_n.arg for p in patrones_arg_monetario)
                            ):
                                violaciones_ast.append(f"{rel}:{nodo.lineno}:def {nodo.name}({arg_n.arg}={def_n.value})")
                    elif isinstance(nodo, ast.Call):
                        if (
                            isinstance(nodo.func, ast.Attribute)
                            and nodo.func.attr == "get"
                            and len(nodo.args) == 2
                            and isinstance(nodo.args[0], ast.Constant)
                            and isinstance(nodo.args[0].value, str)
                            and isinstance(nodo.args[1], ast.Constant)
                            and isinstance(nodo.args[1].value, (int, float))
                            and not isinstance(nodo.args[1].value, bool)
                            and nodo.args[1].value not in (0, 0.0)
                            and any(p in nodo.args[0].value for p in (*patrones_arg_monetario, "min_pct", "_free"))
                        ):
                            violaciones_ast.append(f"{rel}:{nodo.lineno}:.get({nodo.args[0].value!r}, {nodo.args[1].value})")
                        for kw in nodo.keywords:
                            if (
                                kw.arg
                                and any(p in kw.arg for p in patrones_arg_monetario)
                                and isinstance(kw.value, ast.Constant)
                                and isinstance(kw.value.value, (int, float))
                                and not isinstance(kw.value.value, bool)
                                and kw.value.value not in (0, 0.0)
                            ):
                                violaciones_ast.append(f"{rel}:{nodo.lineno}:kw {kw.arg}={kw.value.value}")
        self.assertEqual(
            violaciones_ast,
            [],
            f"Se detectaron precios, créditos o cuotas literales fuera de precios_modelos.json: {violaciones_ast}",
        )

    def test_01b_literales_que_la_inspeccion_anterior_no_veia(self):
        """I16-4.3 (F3): formas de escribir un tope en código que escapaban a `test_01`.

        Cubre el respaldo numérico de una variable de entorno, el literal
        posicional de `min`/`max` junto a un importe, los límites de
        `Field(le=…)`, las expresiones aritméticas de literales y el plazo de
        las reservas. Primero comprueba que el detector ve cada forma en un
        fragmento sembrado; después que el código real no tiene ninguna.
        """
        sembrado = (
            'import os\n'
            'from pydantic import BaseModel, Field\n'
            'a = int(os.getenv("OR27_LOCAL_RPM_LIMIT") or "240")\n'
            'b = float(os.environ.get("OR27_TOPE_USD", "12.5"))\n'
            'tope_usd = max(0.05, min(50_000.0, usd_val))\n'
            'class M(BaseModel):\n'
            '    max_daily_usd: float = Field(default=None, gt=0, le=50000)\n'
            'PRECIO_BASE_USD = 5 * 3\n'
            'def f(x, ttl_reserva_s=180):\n'
            '    return g(x, costo_usd=2 * 1.5)\n'
        )
        vistos = _literales_monetarios_encubiertos(ast.parse(sembrado), "sembrado.py")
        for esperado in ("env OR27_LOCAL_RPM_LIMIT", "env OR27_TOPE_USD", "min(50000.0", "Field max_daily_usd", "PRECIO_BASE_USD", "ttl_reserva_s", "kw costo_usd"):
            self.assertTrue(any(esperado in v for v in vistos), f"El detector no vio {esperado!r}: {vistos}")

        hallazgos = []
        for carpeta in (db.ROOT / "app", db.ROOT / "evaluacion"):
            for py_file in sorted(carpeta.rglob("*.py")):
                if py_file.name.startswith("verificar") or "empresas" in py_file.name:
                    continue
                hallazgos.extend(
                    _literales_monetarios_encubiertos(
                        ast.parse(py_file.read_text(encoding="utf-8")), str(py_file.relative_to(db.ROOT))
                    )
                )
        self.assertEqual(hallazgos, [], f"Topes o importes literales fuera de precios_modelos.json: {hallazgos}")

    def test_02_validacion_rechaza_catalogo_sin_fecha_fuente_o_con_precio_negativo(self):
        base = json.loads(finops.ruta_catalogo_precios().read_text(encoding="utf-8"))

        mal_fecha = dict(base, fecha_vigencia="21-12-2026")
        with self.assertRaises(finops.ErrorCatalogoFinOps):
            finops.validar_catalogo_precios(mal_fecha)

        mal_url = dict(base, fuente_oficial_url="http://sin-tls.local/precios")
        with self.assertRaises(finops.ErrorCatalogoFinOps):
            finops.validar_catalogo_precios(mal_url)

        mal_precio = json.loads(json.dumps(base))
        mal_precio["modelos"]["gemini-3-flash-preview"]["input_por_1m_usd"] = -0.01
        with self.assertRaises(finops.ErrorCatalogoFinOps):
            finops.validar_catalogo_precios(mal_precio)

    def test_03_triple_contabilidad_focus_paralela_y_tramos_contexto_cache_region(self):
        # 1) Llamada por Antigravity Ultra 20x (agy:claude-opus-5-5-low):
        # Calcula el costo equivalente de API directa ($5/1M in, $25/1M out, $0.50/1M cache_read), pero desembolso_neto = $0.00
        res_ultra = finops.calcular_costo_operacion(
            proveedor_cli="agy",
            modelo="claude-opus-5-5-low",
            familia="claude",
            region="global",
            input_tokens=100_000,
            output_tokens=20_000,
            cache_read_tokens=200_000,
        )
        # 0.1M * 5.0 ($0.50) + 0.02M * 25.0 ($0.50) + 0.2M * 0.5 ($0.10)?
        # Ojo: total contexto = 100k + 200k = 300k > 200k -> activa tramo de contexto largo ($10/1M in, $37.5/1M out)!
        self.assertEqual(res_ultra["tramo_contexto"], "largo")
        esperado_largo = (0.1 * 10.0) + (0.02 * 37.5) + (0.2 * 0.5)
        self.assertAlmostEqual(res_ultra["api_equivalente_usd"], esperado_largo, places=6)
        self.assertEqual(res_ultra["gcp_bruto_usd"], 0.0)
        self.assertEqual(res_ultra["desembolso_neto_usd"], 0.0)
        self.assertAlmostEqual(res_ultra["ahorro_ultra_usd"], esperado_largo, places=6)
        self.assertEqual(res_ultra["modalidad_cobertura"], "google_ai_ultra_20x")

        # 2) Llamada directa a Vertex AI en región us-central1 (multiplicador 1.1x) dentro de contexto estándar (<=200k)
        res_vtx = finops.calcular_costo_operacion(
            proveedor_cli="vertex",
            modelo="gemini-2.5-flash-image",
            region="us-central1",
            input_tokens=10_000,
            output_tokens=2_000,
            imagenes_generadas=1,
            cubierto_por_creditos_gcp=True,
        )
        self.assertEqual(res_vtx["tramo_contexto"], "estandar")
        self.assertAlmostEqual(res_vtx["multiplicador_region"], 1.1)
        self.assertGreater(res_vtx["gcp_bruto_usd"], 0.039)
        self.assertEqual(res_vtx["desembolso_neto_usd"], 0.0)
        self.assertEqual(res_vtx["modalidad_cobertura"], "gcp_creditos_100usd")

        # 3) Recarga dinámica cuando cambia un archivo externo de catálogo
        with tempfile.TemporaryDirectory() as tmp:
            ruta_custom = Path(tmp) / "precios.json"
            custom = json.loads(finops.ruta_catalogo_precios().read_text(encoding="utf-8"))
            custom["version_catalogo"] = "2026.12.99-test"
            ruta_custom.write_text(json.dumps(custom), encoding="utf-8")
            cat_cargado = finops.cargar_catalogo_precios(ruta_custom)
            self.assertEqual(cat_cargado["version_catalogo"], "2026.12.99-test")

    def test_04_extraccion_tokens_cost_ledger_sse_y_otel_genai(self):
        # 1) Verificar descuento de cached_content_token_count en Vertex AI usage_metadata
        fake_resp = SimpleNamespace(
            usage_metadata=SimpleNamespace(
                prompt_token_count=1500,
                candidates_token_count=400,
                cached_content_token_count=500,
                thoughts_token_count=200,
            )
        )
        toks_vtx = finops.extraer_tokens_vertex_response(fake_resp)
        self.assertTrue(toks_vtx["exacto"])
        self.assertEqual(toks_vtx["input"], 1000)
        self.assertEqual(toks_vtx["cache_read"], 500)
        self.assertEqual(toks_vtx["output"], 400)
        self.assertEqual(toks_vtx["reasoning"], 200)

        # 2) Selector.pedir -> cost_ledger -> COST_UPDATED en SSE -> spans y métricas OTel GenAI
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with (
                patch.object(db, "DB", base / "finops_t4.sqlite"),
                patch.object(db, "TASKS", base / "tareas"),
                patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite", "OR27_EMBEDDINGS": "0"}, clear=False),
            ):
                db.iniciar()
                memoria.iniciar()
                eventos.asegurar_tabla_sqlite()
                finops.asegurar_tabla_finops()

                perfil = proveedores.Ruta("agy", "1.6.1", "claude-sonnet-5-5-low", "claude", "claude-sonnet-5-5-low", {"plan": 1}, ("agy",))
                tid = db.crear("Diseña arquitectura FinOps en tiempo real")
                t = db.obtener(tid)
                t["flujo"]["tenant_id"] = "equipo-arquitectura"
                db.actualizar(t)

                def _invocar_con_uso(ruta, prompt, schema):
                    proveedores.guardar_uso_ultima_llamada(
                        {
                            "input_tokens": 2500,
                            "output_tokens": 600,
                            "cache_read_input_tokens": 1000,
                            "reasoning_tokens": 300,
                        }
                    )
                    return (
                        {
                            "limite": "",
                            "criterios": ["Registrar tokens"],
                            "pasos": [{"titulo": "Diseño", "instruccion": "Escribir", "tipo": "texto", "rutas": ["finops.txt"]}],
                        },
                        ruta.canonico,
                        None,
                    )

                with (
                    patch.dict(proveedores.RUTAS, {perfil.clave: perfil}, clear=True),
                    patch.object(proveedores, "invocar", side_effect=_invocar_con_uso),
                ):
                    sel = selector.Selector(t)
                    sel.pedir("Turno 1 · Planificación", "plan", "Prompt de prueba", contratos.PLAN, lambda x: x)

                resumen = finops.resumen_costo_tarea(tid)
                self.assertEqual(resumen["operaciones"], 1)
                self.assertEqual(resumen["input_tokens"], 2500)
                self.assertEqual(resumen["output_tokens"], 600)
                self.assertEqual(resumen["cache_read_tokens"], 1000)
                self.assertEqual(resumen["reasoning_tokens"], 300)
                self.assertGreater(resumen["api_equivalente_usd"], 0.0)
                self.assertEqual(resumen["desembolso_neto_usd"], 0.0)

                hist_sse = eventos.BUS.historial(tid)
                ev_cost = [e for e in hist_sse if e["event_type"] == "COST_UPDATED"]
                self.assertEqual(len(ev_cost), 1)
                self.assertEqual(ev_cost[0]["payload"]["token_source"], "exact")

                otlp = observabilidad.exportar_otlp_json(tid)
                spans = otlp["resourceSpans"][0]["scopeSpans"][0]["spans"]
                span_chat = next(s for s in spans if s["name"].startswith("gen_ai.chat"))
                mapa_attr = {a["key"]: a["value"] for a in span_chat["attributes"]}
                self.assertEqual(mapa_attr["gen_ai.provider.name"]["stringValue"], "agy")
                self.assertEqual(mapa_attr["gen_ai.agent.name"]["stringValue"], "plan")
                self.assertEqual(mapa_attr["gen_ai.usage.input_tokens"]["intValue"], "2500")
                self.assertEqual(mapa_attr["gen_ai.usage.output_tokens"]["intValue"], "600")
                self.assertEqual(mapa_attr["gen_ai.usage.cache_read.input_tokens"]["intValue"], "1000")
                self.assertEqual(mapa_attr["gen_ai.usage.reasoning.output_tokens"]["intValue"], "300")
                self.assertGreater(mapa_attr["or27.finops.api_equivalent_usd"]["doubleValue"], 0.0)
                self.assertEqual(mapa_attr["or27.tenant.id"]["stringValue"], "equipo-arquitectura")

                metricas = otlp["resourceMetrics"][0]["scopeMetrics"][0]["metrics"]
                nombres_m = {m["name"] for m in metricas}
                self.assertIn("gen_ai.client.token.usage", nombres_m)
                self.assertIn("gen_ai.client.operation.duration", nombres_m)

    def test_05_presupuestos_simulacion_paralela_no_limita_ultra_y_aplicacion_activa_degrada_y_corta(self):
        import base64

        finops.restablecer_politica_finops()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                with (
                    patch.object(db, "DB", base / "finops_t5.sqlite"),
                    patch.object(db, "TASKS", base / "tareas"),
                    patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite", "OR27_EMBEDDINGS": "0"}, clear=False),
                ):
                    db.iniciar()
                    memoria.iniciar()
                    eventos.asegurar_tabla_sqlite()
                    finops.asegurar_tabla_finops()

                    # Perfiles multi-familia: frontier vs económico en Claude y Gemini
                    p_opus = proveedores.Ruta("agy", "1.6.1", "claude-opus-5-5-high", "claude", "claude-opus-5-5-high", {"plan": 1, "codigo": 1, "revision": 1}, ("agy",))
                    p_haiku = proveedores.Ruta("agy", "1.6.1", "claude-haiku-5-5", "claude", "claude-haiku-5-5", {"plan": 5, "codigo": 5, "revision": 5}, ("agy",))
                    p_carbon = proveedores.Ruta("agy", "1.6.1", "gemini-4-carbon-high", "gemini", "gemini-4-carbon-high", {"plan": 2, "codigo": 2, "revision": 1}, ("agy",))
                    p_flash = proveedores.Ruta("agy", "1.6.1", "gemini-3-flash-preview", "gemini", "gemini-3-flash-preview", {"plan": 6, "codigo": 6, "revision": 6}, ("agy",))
                    mapa_rutas = {r.clave: r for r in (p_opus, p_haiku, p_carbon, p_flash)}

                    # A) Modo por defecto simulacion_paralela: aunque supere 150% del presupuesto equivalente,
                    # NO degrada Opus 5.5 ni bloquea la llamada, pero sí emite señal FINOPS_SIM_WOULD_STOP_100
                    tid_sim = db.crear("Tarea pesada con Google AI Ultra 20x")
                    t_sim = db.obtener(tid_sim)
                    t_sim["flujo"]["presupuesto"] = {"tarea_max_api_usd": 1.0}
                    db.actualizar(t_sim)
                    finops.registrar_uso_y_costo(
                        task_id=tid_sim,
                        proveedor_cli="agy",
                        modelo="claude-opus-5-5-high",
                        familia="claude",
                        token_source="exact",
                        input_tokens=100_000,
                        output_tokens=40_000,  # $0.50 + $1.00 = $1.50 > $1.00 (150%)
                    )
                    pol_sim = finops.evaluar_politica_presupuesto(tid_sim, flujo=t_sim["flujo"], emitir_senales=True)
                    self.assertEqual(pol_sim["modo_finops"], "simulacion_paralela")
                    self.assertTrue(pol_sim["permitido"])
                    self.assertFalse(pol_sim["forzar_tier_economico"])
                    self.assertEqual(pol_sim["accion_simulada"], "corte_duro_100")
                    self.assertEqual(pol_sim["accion_efectiva"], "permitir_ultra_sin_limite")

                    def _ok_plan(ruta, prompt, schema):
                        proveedores.guardar_uso_ultima_llamada({"input_tokens": 500, "output_tokens": 120})
                        return (
                            {"limite": "", "criterios": ["C1"], "pasos": [{"titulo": "P1", "instruccion": "I", "tipo": "texto", "rutas": ["a.txt"]}]},
                            ruta.canonico,
                            None,
                        )

                    with (
                        patch.dict(proveedores.RUTAS, mapa_rutas, clear=True),
                        patch.object(proveedores, "invocar", side_effect=_ok_plan),
                    ):
                        _, perfil_elegido_sim, _ = selector.Selector(t_sim).pedir("Plan Ultra", "plan", "Prompt", contratos.PLAN, lambda x: x)
                    self.assertEqual(perfil_elegido_sim, p_opus.clave, "En simulacion_paralela jamás debe degradar Opus 5.5")

                    # B) Modo opt-in aplicacion_activa (Demo Enterprise):
                    # Al 85% degrada de Opus -> Haiku en producción y en revisión elige Gemini Flash (conservando familia independiente!)
                    tid_enf = db.crear("Demo Enterprise enforcement FinOps")
                    t_enf = db.obtener(tid_enf)
                    t_enf["flujo"]["modo_finops"] = "aplicacion_activa"
                    t_enf["flujo"]["presupuesto"] = {"tarea_max_api_usd": 1.0}
                    db.actualizar(t_enf)
                    finops.registrar_uso_y_costo(
                        task_id=tid_enf,
                        proveedor_cli="agy",
                        modelo="claude-opus-5-5-high",
                        familia="claude",
                        token_source="exact",
                        input_tokens=70_000,
                        output_tokens=20_000,  # $0.35 + $0.50 = $0.85 (85% -> degradacion_80)
                    )
                    with patch.dict(proveedores.RUTAS, mapa_rutas, clear=True):
                        pol_85 = finops.evaluar_politica_presupuesto(tid_enf, flujo=t_enf["flujo"], emitir_senales=True)
                        self.assertTrue(pol_85["permitido"])
                        self.assertTrue(pol_85["forzar_tier_economico"])
                        self.assertEqual(pol_85["accion_efectiva"], "degradar_modelo_80")

                        cands_plan = selector.candidatos("plan", (), set(), forzar_tier_economico=True)
                        self.assertEqual(cands_plan[0][1].clave, p_haiku.clave)

                        # Si el autor fue Claude (p_haiku), el revisor DEBE seguir siendo familia independiente (Gemini) Y económico (Flash, no Carbon)!
                        cands_rev = selector.candidatos("revision", {p_haiku.clave}, set(), forzar_tier_economico=True)
                        self.assertEqual(cands_rev[0][1].familia, "gemini")
                        self.assertEqual(cands_rev[0][1].clave, p_flash.clave)

                    # C) Al llegar al 100% en aplicacion_activa: corte duro síncrono ANTES de invocar al modelo
                    finops.registrar_uso_y_costo(
                        task_id=tid_enf,
                        proveedor_cli="agy",
                        modelo="claude-opus-5-5-high",
                        familia="claude",
                        token_source="exact",
                        input_tokens=40_000,
                        output_tokens=10_000,  # +$0.45 => $1.30 >= $1.00 (130% -> tope_duro_100)
                    )
                    llamadas = []
                    with (
                        patch.dict(proveedores.RUTAS, mapa_rutas, clear=True),
                        patch.object(proveedores, "invocar", side_effect=lambda *a, **k: llamadas.append(1)),
                    ):
                        with self.assertRaises(proveedores.Fallo) as ctx_err:
                            selector.Selector(t_enf).pedir("Paso bloqueado", "plan", "Prompt", contratos.PLAN, lambda x: x)
                    self.assertEqual(ctx_err.exception.codigo, "presupuesto")
                    self.assertIn("PRESUPUESTO_COSTO_AGOTADO", str(ctx_err.exception))
                    self.assertEqual(llamadas, [], "El corte duro al 100% no debe invocar al proveedor")

                    # D) Receptor de alertas Pub/Sub de Cloud Billing Budgets
                    msg_b64 = base64.b64encode(
                        json.dumps(
                            {
                                "budgetDisplayName": "OR27 Creditos Mensuales",
                                "costAmount": 920.5,
                                "budgetAmount": 1800.0,
                                "alertThresholdExceeded": 0.5,
                                "currencyCode": "MXN",
                            }
                        ).encode("utf-8")
                    ).decode("ascii")
                    alerta = finops.procesar_alerta_cloud_billing_pubsub({"message": {"data": msg_b64}})
                    self.assertEqual(alerta["budget_name"], "OR27 Creditos Mensuales")
                    self.assertAlmostEqual(alerta["threshold_exceeded"], 0.5)
        finally:
            finops.restablecer_politica_finops()

    def test_06_bigquery_focus_sql_particionado_y_conciliacion_creditos_y_drift(self):
        # 1) Validar que las consultas SQL generadas exijan obligatoriamente filtro de partición temporal y rechacen inyección SQL
        sql_focus = finops_conciliacion.construir_sql_conciliacion_focus("or27-lab-2026", "or27_finops", "v_focus_1_1")
        self.assertIn("ChargePeriodStart >= TIMESTAMP(@desde_iso)", sql_focus)
        self.assertIn("ChargePeriodStart < TIMESTAMP(@hasta_iso)", sql_focus)

        sql_nativo = finops_conciliacion.construir_sql_conciliacion_focus(
            "or27-lab-2026",
            "or27_finops",
            "gcp_billing_export_v1_0184DD",
            es_tabla_export_nativa=True,
        )
        self.assertIn("usage_start_time >= TIMESTAMP(@desde_iso)", sql_nativo)
        self.assertIn("UNNEST(credits)", sql_nativo)

        with self.assertRaises(ValueError):
            finops_conciliacion.construir_sql_conciliacion_focus("or27-lab-2026", "or27_finops; DROP TABLE x", "v_focus_1_1")

        # 2) Conciliación determinista cruzando cost_ledger vs filas BigQuery FOCUS simuladas (con créditos GCP que dejan EffectiveCost = $0.00)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with (
                patch.object(db, "DB", base / "finops_t6.sqlite"),
                patch.object(db, "TASKS", base / "tareas"),
                patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite"}, clear=False),
            ):
                db.iniciar()
                finops.asegurar_tabla_finops()

                reg = finops.registrar_uso_y_costo(
                    task_id="t-bq-1",
                    proveedor_cli="vertex",
                    modelo="gemini-2.5-flash-image",
                    region="us-central1",
                    token_source="exact",
                    input_tokens=10_000,
                    output_tokens=2_000,
                    imagenes_generadas=2,
                    emitir_sse=False,
                )
                dia_hoy = finops_conciliacion._fecha_utc_iso(reg["created"])
                bruto_esperado = reg["gcp_bruto_usd"]

                def _mock_bq(*, desde_iso, hasta_iso, dataset_id):
                    return {
                        "disponible": True,
                        "dataset": dataset_id,
                        "tabla_origen": "gcp_billing_export_v1_0184DD",
                        "tabla_export_detectada": True,
                        "bytes_procesados": 2048,
                        "filas": [
                            {
                                "fecha_utc": dia_hoy,
                                "service_name": "Vertex AI",
                                "currency": "USD",
                                "billed_cost": round(bruto_esperado * 1.02, 8),
                                "credit_amount": round(-bruto_esperado * 1.02, 8),
                                "effective_cost": 0.0,
                            }
                        ],
                    }

                rep = finops_conciliacion.conciliar_costos(dias=7, bq_fetcher=_mock_bq)
                self.assertEqual(rep["estado_conciliacion"], "conciliado")
                self.assertLessEqual(rep["drift_pct"], 3.0)
                self.assertEqual(rep["bigquery_focus"]["effective_cost_usd"], 0.0)
                self.assertLess(rep["bigquery_focus"]["credit_amount_usd"], 0.0)
                self.assertEqual(len(rep["comparativa_diaria"]), 1)

                # Caso honesto: dataset BigQuery activo pero export de 24h aún sin filas
                rep_vacio = finops_conciliacion.conciliar_costos(
                    dias=7,
                    bq_fetcher=lambda **k: {
                        "disponible": True,
                        "dataset": "or27_finops",
                        "tabla_origen": "v_focus_1_1",
                        "tabla_export_detectada": False,
                        "bytes_procesados": 0,
                        "filas": [],
                    },
                )
                self.assertEqual(rep_vacio["estado_conciliacion"], "export_pendiente_sin_filas")
                self.assertIn("24 h", rep_vacio["nota_arquitectura"])

    def test_07_endpoints_tablero_finops_showback_csv_seguro_y_cambio_modo(self):
        finops.restablecer_politica_finops()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                with (
                    patch.object(db, "DB", base / "finops_t7.sqlite"),
                    patch.object(db, "TASKS", base / "tareas"),
                    patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite", "OR27_EMBEDDINGS": "0"}, clear=False),
                ):
                    db.iniciar()
                    memoria.iniciar()
                    eventos.asegurar_tabla_sqlite()
                    finops.asegurar_tabla_finops()

                    tid = db.crear("Auditoría FinOps UI y Showback")
                    t = db.obtener(tid)
                    db.actualizar(t, status="completada", veredicto="APROBADO")

                    # Tenant con prefijo '=CMD()' para verificar sanitización contra CSV formula injection
                    finops.registrar_uso_y_costo(
                        task_id=tid,
                        tenant_id="=SUM(1,2)-equipo",
                        agent_role="plan",
                        proveedor_cli="agy",
                        modelo="claude-opus-5-5-low",
                        familia="claude",
                        token_source="exact",
                        input_tokens=50_000,
                        output_tokens=10_000,
                        cache_read_tokens=5_000,
                        emitir_sse=False,
                    )

                    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
                    r_res = client.get("/api/finops/resumen")
                    self.assertEqual(r_res.status_code, 200)
                    datos = r_res.json()
                    self.assertGreater(datos["hoy"]["api_equivalente_usd"], 0.0)
                    self.assertGreater(datos["mes"]["ahorro_ultra_usd"], 0.0)
                    self.assertEqual(datos["economia_unitaria"]["tareas_aprobadas"], 1)
                    self.assertEqual(len(datos["por_modelo"]), 1)
                    self.assertEqual(len(datos["por_tarea"]), 1)

                    r_csv = client.get("/api/finops/showback?formato=csv&dias=7")
                    self.assertEqual(r_csv.status_code, 200)
                    self.assertIn("text/csv", r_csv.headers["content-type"])
                    texto_csv = r_csv.text
                    self.assertIn("ChargePeriodStart,CostCenterTenant,TaskId", texto_csv)
                    self.assertIn("'=SUM(1,2)-equipo", texto_csv, "El CSV debe neutralizar fórmulas Excel/Sheets")

                    tok = client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"}).json()["csrf_token"]
                    r_modo = client.post(
                        "/api/finops/modo",
                        headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": tok},
                        json={"modo_finops": "aplicacion_activa", "tarea_max_api_usd": 1.25},
                    )
                    self.assertEqual(r_modo.status_code, 200)
                    self.assertEqual(r_modo.json()["modo_finops"], "aplicacion_activa")
                    self.assertAlmostEqual(r_modo.json()["tarea_max_api_usd"], 1.25)
        finally:
            finops.restablecer_politica_finops()


if __name__ == "__main__":
    unittest.main(verbosity=2)
