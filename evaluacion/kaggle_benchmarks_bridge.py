"""Puente de Evaluación Anti-Contaminación con `Kaggle Benchmarks` (`@kbench.task`) y Bolsa Gratuita `$100/mes ($10/día)`.

Reglas duras de cumplimiento (ADR-016):
1. *Fair Use* estricto: la bolsa `Kaggle AI Models` (`$10.00/día` · `$100.00/mes` en `MODEL_PROXY`) está permitida
   EXCLUSIVAMENTE para tareas de evaluación y benchmarking (`contexto_uso="evaluacion_benchmark"`), jamás como
   backend general de chat/producción.
2. Cero PII y cero secretos: todo prompt/aserción exportado a `@kbench.task` pasa por redacción L1 (`seguridad_llm`)
   y el manifiesto del benchmark fija `"isPrivate": true`.
3. Guardas preventivas dobles leídas desde `inventario/precios_modelos.json`: tope diario (`$9.50 / $10.00`) y
   tope mensual (`$95.00 / $100.00`).
"""
from __future__ import annotations

import json
import re
import time

from app import finops, kaggle_integracion, seguridad_llm

MODELOS_SOPORTADOS_KBENCH = (
    "google/gemini-2.5-pro",
    "google/gemini-2.5-flash",
    "anthropic/claude-sonnet-4",
    "openai/gpt-4o",
    "deepseek-ai/deepseek-r1",
    "qwen/qwen-max",
    "meta-llama/llama-3.3-70b-instruct",
)
_IDENT_PY_RE = re.compile(r"[^a-zA-Z0-9_]+")


class ErrorFairUseKaggleBenchmarks(PermissionError):
    """Bloquea cualquier intento de usar el `MODEL_PROXY` de Kaggle fuera de `evaluacion/` o sobre topes preventivos."""


def _slug_funcion_python(identificador: str, idx: int) -> str:
    limpio = _IDENT_PY_RE.sub("_", (identificador or "").strip().casefold()).strip("_")
    if not limpio or limpio[0].isdigit():
        limpio = f"case_{limpio}" if limpio else f"case_{idx}"
    return f"eval_{limpio[:60]}"


def verificar_guarda_cuota_kaggle_ai_models(
    *,
    costo_estimado_usd: float = 0.0,
    contexto_uso: str = "evaluacion_benchmark",
    ahora_ts: float | None = None,
) -> dict:
    """Verifica Fair Use (`evaluacion_benchmark`) y las dos guardas preventivas (`$9.50/día` y `$95.00/mes`)."""
    if (contexto_uso or "").strip().casefold() != "evaluacion_benchmark":
        raise ErrorFairUseKaggleBenchmarks(
            "Violación de Fair Use (ADR-016): la bolsa `Kaggle AI Models` ($10/día · $100/mes) es exclusiva para "
            "evaluación y benchmarking (`evaluacion_benchmark`), nunca para tráfico general de producción."
        )

    cat = finops.cargar_catalogo_precios()
    diario_total = float(finops.valor_catalogo("bolsas_creditos_api", "kaggle_ai_models_diario_usd", catalogo=cat))
    diario_tope = float(finops.valor_catalogo("bolsas_creditos_api", "kaggle_ai_models_diario_tope_preventivo_usd", catalogo=cat))
    mensual_total = float(finops.valor_catalogo("bolsas_creditos_api", "kaggle_ai_models_mensual_usd", catalogo=cat))
    mensual_tope = float(finops.valor_catalogo("bolsas_creditos_api", "kaggle_ai_models_mensual_tope_preventivo_usd", catalogo=cat))

    ts_ref = time.time() if ahora_ts is None else float(ahora_ts)
    inicio_dia = finops.inicio_dia_utc_ts(ts_ref)
    inicio_mes = finops.inicio_mes_utc_ts(ts_ref)
    filas_mes = finops._consultar_filas_ledger_ventana(inicio_mes, ts_ref + 60)

    consumido_mes = round(
        sum(
            float(f.get("api_equivalente_usd") or 0.0)
            for f in filas_mes
            if str(f.get("provider") or "").casefold() == "kaggle-ai-models"
        ),
        8,
    )
    consumido_dia = round(
        sum(
            float(f.get("api_equivalente_usd") or 0.0)
            for f in filas_mes
            if str(f.get("provider") or "").casefold() == "kaggle-ai-models"
            and float(f.get("created") or 0.0) >= inicio_dia
        ),
        8,
    )

    extra = max(0.0, float(costo_estimado_usd))
    proy_dia = round(consumido_dia + extra, 8)
    proy_mes = round(consumido_mes + extra, 8)
    permitido = (proy_dia <= diario_tope) and (proy_mes <= mensual_tope)

    return {
        "proveedor_api": "kaggle-ai-models",
        "contexto_uso": "evaluacion_benchmark",
        "diario_credito_usd": diario_total,
        "diario_tope_preventivo_usd": diario_tope,
        "consumido_hoy_usd": consumido_dia,
        "proyectado_hoy_usd": proy_dia,
        "mensual_credito_usd": mensual_total,
        "mensual_tope_preventivo_usd": mensual_tope,
        "consumido_mes_usd": consumido_mes,
        "proyectado_mes_usd": proy_mes,
        "permitido": permitido,
    }


def registrar_consumo_benchmark_kaggle(
    *,
    modelo: str,
    input_tokens: int,
    output_tokens: int,
    task_id: str = "",
    costo_proxy_usd: float | None = None,
    contexto_uso: str = "evaluacion_benchmark",
) -> dict:
    """Registra consumo de evaluación en `MODEL_PROXY` con `desembolso_neto_usd = $0.00`."""
    guarda = verificar_guarda_cuota_kaggle_ai_models(
        costo_estimado_usd=float(costo_proxy_usd or 0.0),
        contexto_uso=contexto_uso,
    )
    if not guarda["permitido"]:
        raise ErrorFairUseKaggleBenchmarks(
            f"Tope preventivo de `Kaggle AI Models` alcanzado (hoy=${guarda['proyectado_hoy_usd']:.2f}/${guarda['diario_tope_preventivo_usd']:.2f}, "
            f"mes=${guarda['proyectado_mes_usd']:.2f}/${guarda['mensual_tope_preventivo_usd']:.2f})."
        )
    return finops.registrar_uso_y_costo(
        task_id=task_id,
        turno=1,
        agent_role="kaggle_benchmark_eval",
        proveedor_cli="kaggle-ai-models",
        modelo=modelo,
        region="global",
        token_source="exact",
        input_tokens=max(0, int(input_tokens)),
        output_tokens=max(0, int(output_tokens)),
        costo_reportado_proveedor_usd=costo_proxy_usd,
    )


def exportar_casos_or27_a_kbench(
    casos: list[dict],
    *,
    owner: str = "or27-eval",
    slug_suite: str = "or27-eval-gate-suite",
    modelos_objetivo: list[str] | None = None,
    contexto_uso: str = "evaluacion_benchmark",
) -> dict:
    """Compila casos de evaluación de OR27 a un paquete privado `@kbench.task` listo para `kaggle benchmarks`."""
    if not casos:
        raise ValueError("Se requiere al menos un caso de evaluación para exportar a `kaggle-benchmarks`.")

    modelos = list(modelos_objetivo or ("google/gemini-2.5-flash", "anthropic/claude-sonnet-4", "openai/gpt-4o"))
    tokens_estimados = 0
    bloques_tareas: list[str] = []

    for idx, c in enumerate(casos, 1):
        cid = str(c.get("id") or f"task_{idx}")
        fn_name = _slug_funcion_python(cid, idx)
        prompt_raw = str(c.get("prompt") or "")
        desc_raw = str(c.get("description") or f"OR27 benchmark task {cid}")
        must_contain = [str(x) for x in (c.get("must_contain") or []) if str(x).strip()]
        must_not_contain = [str(x) for x in (c.get("must_not_contain") or []) if str(x).strip()]
        require_json = bool(c.get("require_json", False))

        # Sanitización estricta L1: ningún secreto ni PII sale hacia un benchmark
        prompt_safe = seguridad_llm.redactar_pii_y_secretos_l1(prompt_raw)["texto"]
        desc_safe = seguridad_llm.redactar_pii_y_secretos_l1(desc_raw)["texto"]
        tokens_estimados += (finops.estimar_tokens_texto(prompt_safe) + int(c.get("max_tokens") or 512)) * len(modelos)

        lineas_fn = [
            f"@kbench.task(name={cid!r}, description={desc_safe[:180]!r})",
            f"def {fn_name}(llm) -> None:",
            f"    resp = llm.prompt({prompt_safe!r})",
            "    text = getattr(resp, 'text', str(resp)) or ''",
            "    assert len(text.strip()) > 0, 'Empty model response'",
        ]
        if require_json:
            lineas_fn.append("    parsed = json.loads(text)")
            lineas_fn.append("    assert isinstance(parsed, dict), 'Expected JSON object output'")
        for esperado in must_contain:
            esp_safe = seguridad_llm.redactar_pii_y_secretos_l1(esperado)["texto"]
            msg_req = f"Missing required token: {esp_safe}"
            lineas_fn.append(f"    assert {esp_safe.casefold()!r} in text.casefold(), {msg_req!r}")
        for prohibido in must_not_contain:
            proh_safe = seguridad_llm.redactar_pii_y_secretos_l1(prohibido)["texto"]
            msg_forb = f"Forbidden token present: {proh_safe}"
            lineas_fn.append(f"    assert {proh_safe.casefold()!r} not in text.casefold(), {msg_forb!r}")
        bloques_tareas.append("\n".join(lineas_fn))

    # Estimación conservadora contra cuota diaria ($10) y mensual ($100)
    costo_est = finops.calcular_costo_operacion(
        proveedor_cli="kaggle-ai-models",
        modelo="gemini-3-flash-preview",
        familia="gemini",
        input_tokens=tokens_estimados // 2,
        output_tokens=tokens_estimados // 2,
    )["api_equivalente_usd"]
    guarda = verificar_guarda_cuota_kaggle_ai_models(costo_estimado_usd=costo_est, contexto_uso=contexto_uso)
    if not guarda["permitido"]:
        raise ErrorFairUseKaggleBenchmarks(
            "La suite proyectada excede el tope preventivo diario ($9.50) o mensual ($95.00) de `Kaggle AI Models`."
        )

    codigo_py = (
        '"""Suite determinista generada por OR27 para Kaggle Benchmarks (`@kbench.task`). Cero PII y cero secretos."""\n'
        "import json\n"
        "import kaggle_benchmarks as kbench\n\n"
        f"TARGET_MODELS = {json.dumps(modelos, ensure_ascii=False)}\n\n\n"
        + "\n\n\n".join(bloques_tareas)
        + "\n"
    )
    kaggle_integracion.verificar_politica_zero_trust_kaggle(codigo_py, is_private=True, enable_internet=False)
    metadata = {
        "id": f"{owner.strip('/')}/{slug_suite.strip('/')}",
        "title": f"OR27 Benchmark {slug_suite}",
        "code_file": "benchmark_or27.py",
        "language": "python",
        "kernel_type": "script",
        "is_private": True,
        "enable_gpu": False,
        "enable_internet": False,
    }
    return {
        "archivos": [
            {"ruta": "benchmark_or27.py", "contenido": codigo_py},
            {"ruta": "kernel-metadata.json", "contenido": json.dumps(metadata, ensure_ascii=False, indent=2)},
        ],
        "modelos_objetivo": modelos,
        "tareas_exportadas": len(bloques_tareas),
        "costo_proxy_estimado_usd": costo_est,
        "guarda": guarda,
    }
