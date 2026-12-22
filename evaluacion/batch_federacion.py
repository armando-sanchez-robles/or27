"""Motor Nocturno de Evaluación Masiva al -50 % (`Anthropic Message Batches` + `OpenAI Batch API`) — Capacidad 7.4.3.

Ejecuta baterías masivas desatendidas (60 turnos de `evaluacion/`, muestreos `pass^5` y regresiones de `inventario/prompts.json`)
usando exclusivamente las bolsas mensuales de créditos API ($100 Anthropic + $200 OpenAI = hasta $600 USD/mes equivalentes al -50 %),
protegiendo al 100 % las cuotas semanales interactivas y políticas *Fair Use* de las 9 suscripciones planas.
"""
import json

from app import finops


class ErrorBatchFederacion(RuntimeError):
    pass


def construir_lote_openai_batch_jsonl(casos: list[dict], *, modelo: str = "gpt-6.2-sol", k_repeticiones: int = 1) -> tuple[str, dict]:
    """Genera el archivo JSONL oficial para `POST /v1/batches` (`endpoint=/v1/responses`) con descuento del -50 %."""
    reps = max(1, min(10, int(k_repeticiones)))
    lineas: list[str] = []
    tokens_in_est = 0
    tokens_out_est = 0
    for idx, caso in enumerate(casos, 1):
        cid_base = str(caso.get("id") or f"case-{idx}")
        prompt = str(caso.get("prompt") or "")
        max_out = int(caso.get("max_output_tokens") or 1024)
        for r in range(1, reps + 1):
            tokens_in_est += finops.estimar_tokens_texto(prompt)
            tokens_out_est += max_out
            item = {
                "custom_id": f"{cid_base}__run{r}",
                "method": "POST",
                "url": "/v1/responses",
                "body": {
                    "model": modelo,
                    "input": prompt,
                    "max_output_tokens": max_out,
                },
            }
            lineas.append(json.dumps(item, ensure_ascii=False, separators=(",", ":")))

    costo_batch = finops.calcular_costo_operacion(
        proveedor_cli="openai-api",
        modelo=modelo,
        familia="openai",
        input_tokens=tokens_in_est,
        output_tokens=tokens_out_est,
        es_batch=True,
    )
    guarda = finops.verificar_tope_bolsa_creditos_api("openai-api", costo_estimado_llamada_usd=costo_batch["api_equivalente_usd"])
    if not guarda["permitido"]:
        raise ErrorBatchFederacion(
            f"Lote OpenAI Batch excede el tope preventivo de $190 USD (${guarda['proyectado_usd']:.2f} USD proyectados)."
        )
    return "\n".join(lineas) + ("\n" if lineas else ""), {
        "proveedor_api": "openai-api",
        "modelo": modelo,
        "solicitudes": len(lineas),
        "descuento_aplicado": "-50%",
        "costo_estimado_batch_usd": costo_batch["api_equivalente_usd"],
        "desembolso_neto_usd": costo_batch["desembolso_neto_usd"],
        "guarda": guarda,
    }


def construir_lote_anthropic_message_batches(casos: list[dict], *, modelo: str = "claude-sonnet-5-6", k_repeticiones: int = 1) -> tuple[dict, dict]:
    """Construye el payload JSON oficial para `POST /v1/messages/batches` con descuento del -50 %."""
    reps = max(1, min(10, int(k_repeticiones)))
    requests_list: list[dict] = []
    tokens_in_est = 0
    tokens_out_est = 0
    for idx, caso in enumerate(casos, 1):
        cid_base = str(caso.get("id") or f"case-{idx}")
        prompt = str(caso.get("prompt") or "")
        max_out = int(caso.get("max_tokens") or 1024)
        for r in range(1, reps + 1):
            tokens_in_est += finops.estimar_tokens_texto(prompt)
            tokens_out_est += max_out
            requests_list.append(
                {
                    "custom_id": f"{cid_base}__run{r}",
                    "params": {
                        "model": modelo,
                        "max_tokens": max_out,
                        "messages": [{"role": "user", "content": prompt}],
                    },
                }
            )

    costo_batch = finops.calcular_costo_operacion(
        proveedor_cli="anthropic-api",
        modelo=modelo,
        familia="claude",
        input_tokens=tokens_in_est,
        output_tokens=tokens_out_est,
        es_batch=True,
    )
    guarda = finops.verificar_tope_bolsa_creditos_api("anthropic-api", costo_estimado_llamada_usd=costo_batch["api_equivalente_usd"])
    if not guarda["permitido"]:
        raise ErrorBatchFederacion(
            f"Lote Anthropic Batch excede el tope preventivo de $95 USD (${guarda['proyectado_usd']:.2f} USD proyectados)."
        )
    return {"requests": requests_list}, {
        "proveedor_api": "anthropic-api",
        "modelo": modelo,
        "solicitudes": len(requests_list),
        "descuento_aplicado": "-50%",
        "costo_estimado_batch_usd": costo_batch["api_equivalente_usd"],
        "desembolso_neto_usd": costo_batch["desembolso_neto_usd"],
        "guarda": guarda,
    }
