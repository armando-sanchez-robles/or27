"""Ingeniería de Sistemas de IA en Producción Aplicada a la Empresa #2 (`agencia-radar-maquetas-saas` · `OR27 v6.7` · `ADR-044`).

Destila e implementa las 5 adiciones técnicas validadas de `[Ebook] De Developer a AI Engineer - LIDR.pdf`
(*Álvaro Moya & Antonio Pérez, 2026*, Caps. 02–08, descartando el Cap. 09 comercial):

1. **Calculadora Bottom-Up de `Unit Economics por Request` y `Presupuesto de Latencia p50 / p95` (`Unidad 06`):**
   - Lee tarifas reales de tokens dinámicamente desde `inventario/precios_modelos.json` (`finops.cargar_catalogo_precios()`,
     cero precios fijos en código) para contrastar el `coste ingenuo por request` frente al `coste optimizado` con las
     **4 palancas arquitectónicas** (reparto fuera del LLM, schemas mínimos, modelo por fase y *Prompt Caching* `-90 %`),
     auditando margen bruto incluso en usuarios intensivos (`p90 = 2.5x` uso medio) y SLA de latencia `p50/p95`.
2. **Arquitectura de `5 Capas` y las `5 Decisiones de Sistemas Agénticos` + Filtro Anti-*Agent Washing* (`Unidad 04` y `08/09`):**
   - Especifica Capa 1 (`Datos y permisos pre-índice`), Capa 2 (`CAG` vs. `RAG Híbrido top-20 + Rerank`), Capa 3
     (`Orquestación con estado externo`), Capa 4 (`Guardrails I/O`) y Capa 5 (`Evaluación continua RAGAS en CI`),
     junto con el **reparto tripartito explícito**: `Código Determinista (0 ms)` vs. `Modelo de Decisión ML/SLM (<25 ms)`
     vs. `LLM`, umbral numérico $\tau$ de retorno humano y detección de *Agent Washing* (Gartner `>40 %` cancelación 2027).
3. **Compuerta *Kill-Gate* contra el `95 %` de Fracaso en P&L (*MIT NANDA GenAI Divide*) y Matriz `Demo vs. Sistema` (`Unidad 07`):**
   - Veta pilotos estáticos que no cierren el *Learning Gap* en el flujo diario del cliente, arquitecturas con estado
     atrapado en la conversación, *agent washing* o economía por request inviable.
4. **Entregable `Blueprint_Arquitectura_AI_Engineer.md` + Cuadro de Mando Semanal de `7 KPIs de Producción` + 3ra Hoja Excel:**
   - Genera la especificación ejecutable lista para ingeniería (y la adjunta automáticamente al promover hacia Empresa #1)
     más la pestaña `Unit Economics por Request IA` con fórmulas dinámicas y `0` errores Excel.
5. **Siembra de `+3` Estudios Empíricos Primarios en `biblioteca_departamental` (`MIT NANDA`, `RAGAS + LangChain 2026`, `LIDR 5-Layers`).**
"""
from __future__ import annotations

import re
from typing import Any

from . import empresas_corporativo as corp, finops

# ---------------------------------------------------------------------------
# Adición 5 · Las 3 Obras Empíricas y Técnicas Primarias para la Biblioteca de Empresa #2
# ---------------------------------------------------------------------------

OBRAS_CIENTIFICAS_LIDR_AI_ENGINEERING_POR_UNIDAD: dict[str, list[dict[str, Any]]] = {
    "observatorio_tendencias": [
        {
            "tipo_obra": "paper_cientifico",
            "titulo": "The GenAI Divide: State of AI in Business — Why 95% of GenAI Pilots Fail to Impact P&L and How Workflow Learning Loops Close the Gap",
            "autores": "MIT NANDA Initiative (Massachusetts Institute of Technology Synthesis)",
            "anio": 2026,
            "identificador_externo": "Ref:MIT-NANDA-GenAI-Divide-2026",
            "fuente": "MIT NANDA Empirical Enterprise AI Deployment Study (300 Deployments / 350 Surveys)",
            "contenido": (
                "El 95% de los pilotos corporativos de IA generativa no produce impacto medible en la cuenta de resultados "
                "debido al Learning Gap: herramientas horizontales estáticas que no aprenden del flujo operativo ni retienen "
                "estado del dominio, mientras que los sistemas verticales integrados con bucles de aprendizaje alcanzan ~67% de éxito."
            ),
        }
    ],
    "economia_unitaria": [
        {
            "tipo_obra": "libro_referencia",
            "titulo": "De Developer a AI Engineer: Las 5 Capas de Producción, Modelos de Decisión vs. LLMs y Economía de Tokens por Request",
            "autores": "Álvaro Moya & Antonio Pérez (LIDR Engineering & Gartner Agentic Architecture Synthesis)",
            "anio": 2026,
            "identificador_externo": "Ref:LIDR-AI-Engineer-5Layers-2026",
            "fuente": "Arquitectura de Sistemas de IA en Producción y Unit Economics por Request",
            "contenido": (
                "Un producto de IA rentable separa decisiones entre código determinista, modelos de decisión supervisados/SLMs "
                "de baja latencia y LLMs por fase con Prompt Caching, tratando el coste por request y la latencia p50/p95 "
                "como diagnósticos directos de arquitectura y evitando el Agent Washing."
            ),
        }
    ],
    "laboratorio_experimentos": [
        {
            "tipo_obra": "paper_cientifico",
            "titulo": "RAGAS: Automated Evaluation of Retrieval Augmented Generation & State of Agent Engineering Production Metrics",
            "autores": "Shahul Es, Jithin James, Luis Espinosa-Anke & Steven Schockaert (EACL) + LangChain Engineering Survey",
            "anio": 2026,
            "identificador_externo": "arXiv:2309.15217",
            "fuente": "EACL / arXiv Open Access & State of Agent Engineering (1,340 Teams)",
            "contenido": (
                "La observabilidad pasiva sin evaluación automatizada deja ciegos a los equipos en producción: todo cambio "
                "en prompts, chunking o modelos debe verificarse en CI sobre Golden Test Sets midiendo Faithfulness, "
                "Answer Relevancy, Context Precision y Context Recall junto con la tasa semanal de escalado a humano."
            ),
        }
    ],
}


def _extraer_tarifas_referencia_catalogo() -> dict[str, float]:
    """Lee dinámicamente tarifas de modelo frontera (planificación) y económico (ejecución) desde precios_modelos.json."""
    catalogo = finops.cargar_catalogo_precios()
    modelos = catalogo.get("modelos") or {}
    frontera = modelos.get("claude-opus-5-6") or next(
        (m for m in modelos.values() if m.get("tier_economico") == "frontier"),
        next(iter(modelos.values())),
    )
    economico = modelos.get("gpt-6-luna") or next(
        (m for m in modelos.values() if m.get("tier_economico") == "economico"),
        frontera,
    )
    return {
        "version_catalogo": str(catalogo.get("version_catalogo") or ""),
        "frontera_in_1m": float(frontera["input_por_1m_usd"]),
        "frontera_out_1m": float(frontera["output_por_1m_usd"]),
        "frontera_cache_1m": float(frontera["cache_read_por_1m_usd"]),
        "economico_in_1m": float(economico["input_por_1m_usd"]),
        "economico_out_1m": float(economico["output_por_1m_usd"]),
        "economico_cache_1m": float(economico["cache_read_por_1m_usd"]),
    }


def _extraer_ingreso_mensual_referencia_usd(propuesta: dict[str, Any], idx_horizonte: int) -> float:
    """Extrae el ingreso mensual base conservador por cliente desde la cadena de pricing de la propuesta."""
    if propuesta.get("ingreso_mensual_estimado_usd") is not None:
        return max(1.0, float(propuesta["ingreso_mensual_estimado_usd"]))
    txt = str(propuesta.get("pricing") or "")
    nums = [float(x) for x in re.findall(r"\$\s*(\d+(?:\.\d+)?)", txt)]
    if "transacción" in txt.casefold() or "resultado" in txt.casefold():
        # Modelo H3 Outcome-based: tarifa por resultado verificado * ~180 resultados/mes por cuenta empresarial
        unit_fee = nums[0] if nums else 1.5
        return round(max(45.0, unit_fee * 180.0), 2)
    if nums:
        return max(15.0, nums[0])
    return (49.0, 249.0, 220.0)[min(2, max(0, idx_horizonte - 1))]


# ---------------------------------------------------------------------------
# Adición 1 · Calculadora Bottom-Up de Coste por Request y Presupuesto de Latencia p50/p95
# ---------------------------------------------------------------------------

def calcular_unit_economics_por_request_y_latencia(
    dominio: str,
    propuestas: list[dict[str, Any]],
) -> dict[str, Any]:
    """Calcula bottom-up el coste en tokens por request (ingenuo vs. 4 palancas LIDR), el margen bruto real
    incluso bajo usuarios intensivos p90 y el presupuesto de latencia p50/p95 en milisegundos."""
    tarifas = _extraer_tarifas_referencia_catalogo()
    escala_1m = float(finops.ESCALA_MILLON)
    dom = corp.limpiar_jerga_texto_comercial(dominio)[:90]

    perfiles_horizonte = (
        # H1: Cuña de alta frecuencia (<1.4s p95), CAG + Código 50% + Modelo Decisión 30% + LLM rápido 20%
        {
            "requests_mes_promedio": 650,
            "tokens_in_ingenuo": 18000,
            "tokens_out_ingenuo": 1800,
            "llamadas_llm_ingenuas": 3,
            "tokens_estaticos_cacheados": 2200,
            "tokens_schema_dinamico": 650,
            "tokens_salida_estructurada": 320,
            "ratio_requests_que_invocan_llm": 0.35,  # 65% resuelto por código + modelo de decisión sin tocar LLM
            "ratio_fase_planificador_frontera": 0.15,
            "latencia_codigo_ms": 6,
            "latencia_modelo_decision_ms": 18,
            "latencia_retrieval_rerank_ms": 65,
            "latencia_llm_p50_ms": 480,
            "latencia_llm_p95_ms": 1120,
            "sla_p95_objetivo_ms": 1500,
        },
        # H2: Orquestador preventivo autónomo (<2.8s p95), RAG Híbrido top-20 + Código 35% + Modelo Decisión 35% + LLM 30%
        {
            "requests_mes_promedio": 1400,
            "tokens_in_ingenuo": 28000,
            "tokens_out_ingenuo": 2600,
            "llamadas_llm_ingenuas": 4,
            "tokens_estaticos_cacheados": 3400,
            "tokens_schema_dinamico": 1100,
            "tokens_salida_estructurada": 520,
            "ratio_requests_que_invocan_llm": 0.45,
            "ratio_fase_planificador_frontera": 0.25,
            "latencia_codigo_ms": 9,
            "latencia_modelo_decision_ms": 24,
            "latencia_retrieval_rerank_ms": 145,
            "latencia_llm_p50_ms": 820,
            "latencia_llm_p95_ms": 1980,
            "sla_p95_objetivo_ms": 2800,
        },
        # H3: Red Outcome-Based (<3.5s p95), RAG Multi-Índice + Verificador Determinista + Modelo Decisión + LLM
        {
            "requests_mes_promedio": 950,
            "tokens_in_ingenuo": 34000,
            "tokens_out_ingenuo": 3100,
            "llamadas_llm_ingenuas": 5,
            "tokens_estaticos_cacheados": 4000,
            "tokens_schema_dinamico": 1350,
            "tokens_salida_estructurada": 620,
            "ratio_requests_que_invocan_llm": 0.50,
            "ratio_fase_planificador_frontera": 0.30,
            "latencia_codigo_ms": 12,
            "latencia_modelo_decision_ms": 28,
            "latencia_retrieval_rerank_ms": 185,
            "latencia_llm_p50_ms": 960,
            "latencia_llm_p95_ms": 2450,
            "sla_p95_objetivo_ms": 3500,
        },
    )

    resultados: list[dict[str, Any]] = []
    for idx, prop in enumerate(propuestas, start=1):
        pf = perfiles_horizonte[min(2, idx - 1)]
        req_mes = int(prop.get("requests_mes_override") or pf["requests_mes_promedio"])
        ingreso_mes = _extraer_ingreso_mensual_referencia_usd(prop, idx)

        # 1) Coste Ingenuo (antipatrón Cap. 08 p. 47: pasar toda la conversación al LLM frontera sin caché en cada nodo)
        coste_ingenuo_req = (
            pf["llamadas_llm_ingenuas"]
            * (
                (pf["tokens_in_ingenuo"] / escala_1m) * tarifas["frontera_in_1m"]
                + (pf["tokens_out_ingenuo"] / escala_1m) * tarifas["frontera_out_1m"]
            )
        )

        # 2) Coste Optimizado con las 4 Palancas LIDR (Reparto Tripartito + Schemas + Modelo por Fase + Prompt Caching)
        r_front = pf["ratio_fase_planificador_frontera"]
        r_econ = 1.0 - r_front
        in_ponderado = r_front * tarifas["frontera_in_1m"] + r_econ * tarifas["economico_in_1m"]
        out_ponderado = r_front * tarifas["frontera_out_1m"] + r_econ * tarifas["economico_out_1m"]
        cache_ponderado = r_front * tarifas["frontera_cache_1m"] + r_econ * tarifas["economico_cache_1m"]

        coste_una_invocacion_llm_opt = (
            (pf["tokens_estaticos_cacheados"] / escala_1m) * cache_ponderado
            + (pf["tokens_schema_dinamico"] / escala_1m) * in_ponderado
            + (pf["tokens_salida_estructurada"] / escala_1m) * out_ponderado
        )
        if prop.get("forzar_sin_optimizacion_tokens"):
            coste_opt_req = coste_ingenuo_req
        else:
            coste_opt_req = pf["ratio_requests_que_invocan_llm"] * coste_una_invocacion_llm_opt

        ahorro_pct = round((1.0 - (coste_opt_req / max(1e-9, coste_ingenuo_req))) * 100.0, 2)
        gasto_mes_promedio = round(req_mes * coste_opt_req, 4)
        gasto_mes_p90_heavy = round(req_mes * 2.5 * coste_opt_req, 4)

        margen_promedio_pct = round(((ingreso_mes - gasto_mes_promedio) / max(1.0, ingreso_mes)) * 100.0, 2)
        margen_p90_heavy_pct = round(((ingreso_mes - gasto_mes_p90_heavy) / max(1.0, ingreso_mes)) * 100.0, 2)

        # 3) Presupuesto de Latencia p50 / p95
        lat_base_no_llm = pf["latencia_codigo_ms"] + pf["latencia_modelo_decision_ms"]
        p50_ms = int(
            round(
                lat_base_no_llm
                + pf["ratio_requests_que_invocan_llm"] * (pf["latencia_retrieval_rerank_ms"] + pf["latencia_llm_p50_ms"])
            )
        )
        p95_ms = int(
            round(
                lat_base_no_llm + pf["latencia_retrieval_rerank_ms"] + pf["latencia_llm_p95_ms"]
            )
        )
        if prop.get("latencia_p95_forzada_ms") is not None:
            p95_ms = int(prop["latencia_p95_forzada_ms"])
        sla_ms = int(pf["sla_p95_objetivo_ms"])

        resultados.append(
            {
                "propuesta_id": int(prop.get("id") or idx),
                "nombre": str(prop.get("nombre") or f"Propuesta {idx}"),
                "horizonte": str(prop.get("horizonte") or f"H{idx}"),
                "ingreso_mensual_base_usd": round(ingreso_mes, 2),
                "requests_mensuales_estimados": req_mes,
                "coste_ingenuo_por_request_usd": round(coste_ingenuo_req, 6),
                "coste_optimizado_por_request_usd": round(coste_opt_req, 6),
                "ahorro_4_palancas_pct": ahorro_pct,
                "costo_mensual_ia_promedio_usd": gasto_mes_promedio,
                "costo_mensual_ia_p90_heavy_usd": gasto_mes_p90_heavy,
                "margen_bruto_real_ia_pct": margen_promedio_pct,
                "margen_p90_heavy_user_pct": margen_p90_heavy_pct,
                "latencia_p50_ms": p50_ms,
                "latencia_p95_ms": p95_ms,
                "sla_objetivo_p95_ms": sla_ms,
                "cumple_sla_latencia": p95_ms <= sla_ms,
                "palancas_aplicadas": [
                    f"1. Reparto por tipo: {int(round((1.0 - pf['ratio_requests_que_invocan_llm']) * 100))}% de eventos resueltos por Código + Modelo de Decisión sin invocar LLM.",
                    f"2. Contexto mínimo por paso: schema tipado de {pf['tokens_schema_dinamico']} tokens en vez de transcripción cruda de {pf['tokens_in_ingenuo']} tokens.",
                    f"3. Modelo por fase: {int(round(r_front * 100))}% planificador profundo / {int(round(r_econ * 100))}% ejecutor rápido económico.",
                    f"4. Prompt Caching: {pf['tokens_estaticos_cacheados']} tokens estáticos al inicio del prompt servidos desde caché (~90% ahorro).",
                ],
            }
        )

    return {
        "marco": "LIDR AI Engineering Cap. 08 · Token Diagnostics, 4 Cost/Latency Levers & Per-Request Unit Economics",
        "dominio": dom,
        "version_catalogo_tarifas": tarifas["version_catalogo"],
        "analisis_por_propuesta": resultados,
    }


# ---------------------------------------------------------------------------
# Adición 2 · Las 5 Capas de un Producto de IA + Las 5 Decisiones Agénticas + Anti-Agent-Washing
# ---------------------------------------------------------------------------

def disenar_arquitectura_5_capas_y_5_decisiones(
    dominio: str,
    propuestas: list[dict[str, Any]],
    unit_economics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Construye para H1, H2 y H3 la arquitectura completa de 5 Capas (Cap. 05) y 5 Decisiones (Cap. 06),
    incluyendo la decisión CAG vs. RAG Híbrido, el reparto Código/Modelo de Decisión/LLM y el filtro Anti-Agent-Washing."""
    dom = corp.limpiar_jerga_texto_comercial(dominio)[:90]
    econ_por_id = {
        int(e["propuesta_id"]): e
        for e in ((unit_economics or {}).get("analisis_por_propuesta") or ())
    }

    fichas: list[dict[str, Any]] = []
    for idx, prop in enumerate(propuestas, start=1):
        pid = int(prop.get("id") or idx)
        ec = econ_por_id.get(pid) or {}
        agent_washing = bool(prop.get("usa_multiagente_sin_necesidad", False))

        if idx == 1:
            estrategia_conocimiento = "CAG (Cache-Augmented Generation) + Prompt Caching Estático"
            justificacion_cag_rag = (
                f"En Horizonte 1 el catálogo normativo y plantillas operativas de {dom} caben en un prefijo estático "
                "cacheado (<3,000 tokens al 10% del costo), logrando menor latencia (<600 ms p50) y cero complejidad vectorial innecesaria."
            )
            topologia = "Pipeline Determinista + Modelo de Decisión Ligero + 1 Agente Puntual con Tools Acotadas"
            reparto = {"codigo_determinista_pct": 50, "modelo_decision_ml_slm_pct": 30, "llm_generativo_pct": 20}
            umbral_tau = 0.85
        elif idx == 2:
            estrategia_conocimiento = "RAG Híbrido (FTS Léxico + Vectorial pgvector HNSW + Cross-Encoder Rerank sobre Top-20)"
            justificacion_cag_rag = (
                f"En Horizonte 2 el historial multi-cuenta de {dom} crece dinámicamente; se aplica filtrado SQL por permisos "
                "de rol antes de recuperar 20 candidatos híbridos y re-rankear solo el top-5 relevante."
            )
            topologia = "Grafo de Ejecución con Estado Persistente (Planificador -> Clasificador ML -> Ejecutor con Checkpoints)"
            reparto = {"codigo_determinista_pct": 35, "modelo_decision_ml_slm_pct": 35, "llm_generativo_pct": 30}
            umbral_tau = 0.82
        else:
            estrategia_conocimiento = "RAG Híbrido Multi-Índice + Memoria Episódica de Resultados Auditados"
            justificacion_cag_rag = (
                f"En Horizonte 3 la facturación por resultado garantizado en {dom} exige recuperar precedentes verificados, "
                "contratos activos y trazas históricas con precisión auditada en CI mediante RAGAS."
            )
            topologia = "Grafo Multi-Nodo Gobernado por Contratos Tipados con Verificador Determinista Independiente"
            reparto = {"codigo_determinista_pct": 35, "modelo_decision_ml_slm_pct": 30, "llm_generativo_pct": 35}
            umbral_tau = 0.88

        fichas.append(
            {
                "propuesta_id": pid,
                "nombre": str(prop.get("nombre") or f"Propuesta {idx}"),
                "horizonte": str(prop.get("horizonte") or f"H{idx}"),
                "agent_washing_detectado": agent_washing,
                "cinco_capas": {
                    "capa_1_datos": (
                        f"Normalización de esquemas de {dom}, limpieza de duplicados, redacción de datos sensibles "
                        "y etiquetado de permisos de acceso por usuario/rol ANTES de indexar o cachear."
                    ),
                    "capa_2_conocimiento": {
                        "patron_elegido": estrategia_conocimiento,
                        "justificacion": justificacion_cag_rag,
                    },
                    "capa_3_orquestacion": (
                        f"{topologia}; comunicación estrictamente mediante schemas JSON/Pydantic validados."
                    ),
                    "capa_4_guardrails": (
                        "Guardrail de entrada (detección de prompt injection, PII y validación de tipos) + "
                        "Guardrail de salida (invariantes aritméticos, límites de negocio y bloqueo de acciones fuera de rango)."
                    ),
                    "capa_5_evaluacion_y_observabilidad": (
                        "Golden Test Set ejecutado en CI en cada cambio de prompt/chunking/modelo (métricas RAGAS) + "
                        f"trazas por paso con presupuesto de coste <= ${ec.get('coste_optimizado_por_request_usd', 0.002):.5f} USD/req "
                        f"y latencia p95 <= {ec.get('sla_objetivo_p95_ms', 2000)} ms."
                    ),
                },
                "cinco_decisiones_agenticas": {
                    "decision_1_un_agente_o_varios": {
                        "arquitectura_elegida": "Multi-agente inflado injustificado (AGENT WASHING)" if agent_washing else topologia,
                        "criterio_anti_agent_washing": (
                            "No usar conversación libre entre múltiples agentes donde una arista determinista o un solo agente con herramientas tipadas resuelve el flujo con menor latencia y costo."
                        ),
                    },
                    "decision_2_contexto_por_agente": (
                        "Schemas estructurados mínimos por paso (`case_id`, `structured_facts`, `decision_score`, `policy_constraints`); "
                        "prohibido reenviar transcripciones completas entre nodos."
                    ),
                    "decision_3_estado_y_errores": (
                        "Estado transaccional persistido en PostgreSQL fuera del modelo con checkpoints idempotentes: "
                        "si un proveedor falla o expira timeout, el flujo reanuda desde el último paso confirmado sin perder trabajo."
                    ),
                    "decision_4_reparto_codigo_modelo_decision_llm": {
                        **reparto,
                        "que_resuelve_codigo": "Validación de esquemas, cálculos financieros/aritméticos exactos, permisos ACL y reglas fijas (0 ms, $0).",
                        "que_resuelve_modelo_decision": f"Clasificación de triaje, scoring de riesgo/prioridad (0..1) y detección de anomalías repetitivas en {dom} (<25 ms).",
                        "que_resuelve_llm": "Síntesis contextual de entradas ambiguas, explicación clara para el usuario y planificación de casos no estándar.",
                    },
                    "decision_5_umbral_confianza_y_escalado_humano": {
                        "umbral_confianza_tau": umbral_tau,
                        "protocolo_escalado": (
                            f"Si la confianza calibrada del Modelo de Decisión es < {umbral_tau:.2f} o un guardrail detecta "
                            "impacto irreversible, el sistema detiene la ejecución automática y entrega el expediente pre-armado "
                            "a una persona para decisión en 1 clic, registrando esa resolución en el bucle de aprendizaje."
                        ),
                    },
                },
            }
        )

    return {
        "marco": "LIDR AI Engineering Caps. 05–06 · 5 Production Layers, 5 Agent Decisions & Anti-Agent-Washing",
        "dominio": dom,
        "fichas_arquitectura": fichas,
    }


# ---------------------------------------------------------------------------
# Adición 3 · Compuerta Kill-Gate MIT GenAI Divide (95% P&L Failure) & Demo vs. Sistema
# ---------------------------------------------------------------------------

def auditar_killgate_mit_genai_divide_y_produccion(
    dominio: str,
    propuestas: list[dict[str, Any]],
    *,
    arquitectura_5x5: dict[str, Any] | None = None,
    unit_economics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evalúa los 4 criterios de supervivencia en producción (MIT NANDA Learning Gap, Anti-Agent-Washing Gartner,
    Matriz Demo vs. Sistema p. 16 y Viabilidad de Coste/Request + Latencia p95)."""
    econ = unit_economics or calcular_unit_economics_por_request_y_latencia(dominio, propuestas)
    arq = arquitectura_5x5 or disenar_arquitectura_5_capas_y_5_decisiones(dominio, propuestas, econ)

    econ_map = {int(e["propuesta_id"]): e for e in econ.get("analisis_por_propuesta") or ()}
    arq_map = {int(a["propuesta_id"]): a for a in arq.get("fichas_arquitectura") or ()}

    dictamenes: list[dict[str, Any]] = []
    defectos_globales: list[str] = []

    for idx, prop in enumerate(propuestas, start=1):
        pid = int(prop.get("id") or idx)
        nom = str(prop.get("nombre") or f"Propuesta {idx}")
        ec = econ_map.get(pid) or {}
        aq = arq_map.get(pid) or {}

        cierra_learning_gap = not bool(prop.get("es_piloto_estatico_sin_aprendizaje", False))
        sin_agent_washing = not bool(aq.get("agent_washing_detectado", False))
        estado_externo_y_retorno = not bool(prop.get("estado_solo_en_conversacion", False))
        margen_heavy_ok = float(ec.get("margen_p90_heavy_user_pct", 75.0)) >= 50.0
        latencia_ok = bool(ec.get("cumple_sla_latencia", True))

        motivos_rechazo: list[str] = []
        if not cierra_learning_gap:
            motivos_rechazo.append(
                f"MIT NANDA GenAI Divide (95% P&L failure): '{nom}' es un piloto estático sin bucle de aprendizaje operativo en el flujo del cliente (Learning Gap)."
            )
        if not sin_agent_washing:
            motivos_rechazo.append(
                f"Gartner Anti-Agent-Washing (>40% cancelación): '{nom}' introduce multi-agentes conversacionales donde basta Código + Modelo de Decisión."
            )
        if not estado_externo_y_retorno:
            motivos_rechazo.append(
                f"Fallo Demo-vs-Sistema: '{nom}' mantiene el estado dentro de la conversación sin persistencia externa ni punto de retorno humano."
            )
        if not margen_heavy_ok:
            motivos_rechazo.append(
                f"Unit Economics por Request inviable: '{nom}' cae a {ec.get('margen_p90_heavy_user_pct')}% de margen bruto en usuarios p90 (< 50% mínimo)."
            )
        if not latencia_ok:
            motivos_rechazo.append(
                f"Barrera de Latencia p95: '{nom}' proyecta {ec.get('latencia_p95_ms')} ms > SLA permitido de {ec.get('sla_objetivo_p95_ms')} ms."
            )

        defectos_globales.extend(motivos_rechazo)
        dictamenes.append(
            {
                "propuesta_id": pid,
                "nombre": nom,
                "clasificacion_madurez": "SISTEMA_PRODUCCION_VERIFICADO" if not motivos_rechazo else "DEMO_FRAGIL_VETADA",
                "cierra_learning_gap_mit_nanda": cierra_learning_gap,
                "mecanismo_aprendizaje_flujo": (
                    "Cada ajuste o excepción resuelta por el usuario actualiza la memoria operativa por cuenta, "
                    "recalibra pesos del Modelo de Decisión y añade casos borde al Golden Set semanal."
                ),
                "sin_agent_washing_gartner": sin_agent_washing,
                "estado_fuera_del_modelo_y_retorno_humano": estado_externo_y_retorno,
                "economia_request_y_latencia_viable": margen_heavy_ok and latencia_ok,
                "aprobado": len(motivos_rechazo) == 0,
                "motivos_rechazo": motivos_rechazo,
            }
        )

    return {
        "marco": "MIT NANDA GenAI Divide (95% P&L Filter) + Gartner Anti-Agent-Washing + LIDR Demo-vs-System Gate",
        "todos_aprobados": len(defectos_globales) == 0,
        "defectos": defectos_globales,
        "dictamenes": dictamenes,
    }


# ---------------------------------------------------------------------------
# Adición 4 · Cuadro de Mando Semanal de 7 KPIs + Blueprint_Arquitectura_AI_Engineer.md + Filas Excel
# ---------------------------------------------------------------------------

def construir_cuadro_mando_semanal_7_kpis(
    ficha_ganadora: dict[str, Any],
    econ_ganadora: dict[str, Any],
) -> list[dict[str, str]]:
    """Construye la tabla operativa semanal de 7 métricas de producción (Cap. 08 p. 49)."""
    coste_req = float(econ_ganadora.get("coste_optimizado_por_request_usd") or 0.0012)
    p50 = int(econ_ganadora.get("latencia_p50_ms") or 520)
    p95 = int(econ_ganadora.get("latencia_p95_ms") or 1250)
    sla = int(econ_ganadora.get("sla_objetivo_p95_ms") or 1500)
    tau = float(
        ((ficha_ganadora.get("cinco_decisiones_agenticas") or {}).get("decision_5_umbral_confianza_y_escalado_humano") or {}).get(
            "umbral_confianza_tau", 0.85
        )
    )
    return [
        {
            "metrica": "1. Coste por request y por paso (USD)",
            "objetivo_produccion": f"<= ${coste_req:.5f} USD/req (margen p90 >= {econ_ganadora.get('margen_p90_heavy_user_pct', 78)}%)",
            "senal_diagnostica": "Detecta qué nodo o prompt está consumiendo presupuesto innecesario o perdiendo caché.",
        },
        {
            "metrica": "2. Latencia p50 / p95 extremo a extremo",
            "objetivo_produccion": f"p50 <= {p50} ms · p95 <= {p95} ms (SLA tope {sla} ms)",
            "senal_diagnostica": "Segunda barrera mundial a producción (20%): identifica cuellos en retrieval o exceso de pasos secuenciales.",
        },
        {
            "metrica": "3. Faithfulness y Answer Relevancy (RAGAS)",
            "objetivo_produccion": "Faithfulness >= 0.94 · Answer Relevancy >= 0.91",
            "senal_diagnostica": "Mide si el sistema inventa afirmaciones fuera del contexto recuperado o desvía la respuesta.",
        },
        {
            "metrica": "4. Context Precision y Context Recall (Top-20)",
            "objetivo_produccion": "Precision >= 0.88 · Recall >= 0.90 sobre top-20 re-rankeado",
            "senal_diagnostica": "Verifica si la capa CAG/RAG entrega exactamente la evidencia necesaria sin meter ruido.",
        },
        {
            "metrica": "5. Tasa de escalado a humano (%)",
            "objetivo_produccion": f"Entre 6% y 18% de casos (umbral calibrado tau = {tau:.2f})",
            "senal_diagnostica": "Si supera 25% falta cobertura del flujo; si cae a ~0% el umbral tau está demasiado laxo y oculta riesgo.",
        },
        {
            "metrica": "6. Confianza media del Modelo de Decisión",
            "objetivo_produccion": f"Media estable >= {min(0.94, tau + 0.05):.2f} (alerta de drift si cae > 0.06)",
            "senal_diagnostica": "Detecta degradación temprana ante datos nuevos del mercado antes de que fallen las respuestas finales.",
        },
        {
            "metrica": "7. Resultado de Evals en CI (Golden Test Set)",
            "objetivo_produccion": "100% invariantes críticos + 0 regresión respecto a la versión previa",
            "senal_diagnostica": "Convierte cada despliegue de prompt, chunking o modelo en una mejora demostrable.",
        },
    ]


def construir_blueprint_arquitectura_ai_engineer_md(
    *,
    dominio: str,
    propuesta_ganadora: dict[str, Any],
    arquitectura_5x5: dict[str, Any],
    unit_economics: dict[str, Any],
    killgate_produccion: dict[str, Any],
) -> str:
    """Genera `Blueprint_Arquitectura_AI_Engineer.md` libre de jerga interna y listo para Ingeniería / Hub #1."""
    dom = corp.limpiar_jerga_texto_comercial(dominio)
    pid = int(propuesta_ganadora.get("id") or 1)
    nombre = corp.limpiar_jerga_texto_comercial(str(propuesta_ganadora.get("nombre") or dom))

    fichas = arquitectura_5x5.get("fichas_arquitectura") or []
    ficha = next((f for f in fichas if int(f.get("propuesta_id") or 0) == pid), fichas[0] if fichas else {})
    econs = unit_economics.get("analisis_por_propuesta") or []
    econ = next((e for e in econs if int(e.get("propuesta_id") or 0) == pid), econs[0] if econs else {})
    dicts = killgate_produccion.get("dictamenes") or []
    dictamen = next((d for d in dicts if int(d.get("propuesta_id") or 0) == pid), dicts[0] if dicts else {})

    capas = ficha.get("cinco_capas") or {}
    decs = ficha.get("cinco_decisiones_agenticas") or {}
    rep = decs.get("decision_4_reparto_codigo_modelo_decision_llm") or {}
    esc = decs.get("decision_5_umbral_confianza_y_escalado_humano") or {}
    kpis = construir_cuadro_mando_semanal_7_kpis(ficha, econ)

    lineas = [
        f"# Blueprint de Arquitectura AI Engineering (De Prototipo a Sistema en Producción) · {nombre}",
        "",
        f"**Dominio:** {dom}  ",
        f"**Clasificación de Ingeniería:** `{dictamen.get('clasificacion_madurez', 'SISTEMA_PRODUCCION_VERIFICADO')}`  ",
        f"**Coste Optimizado por Request:** `${econ.get('coste_optimizado_por_request_usd', 0.001):.6f} USD` "
        f"(ahorro del `{econ.get('ahorro_4_palancas_pct', 90)}%` frente a `${econ.get('coste_ingenuo_por_request_usd', 0.02):.6f} USD` sin arquitectura de fases/caché)  ",
        f"**Presupuesto de Latencia:** `p50 = {econ.get('latencia_p50_ms', 500)} ms` · `p95 = {econ.get('latencia_p95_ms', 1200)} ms` "
        f"(SLA objetivo `<= {econ.get('sla_objetivo_p95_ms', 1500)} ms`)",
        "",
        "---",
        "",
        "## 1. Cierre del *Learning Gap* (Supervivencia frente al 95% de Pilotos sin Impacto en P&L)",
        "",
        f"- **Por qué es un Sistema y no una Demo:** {corp.limpiar_jerga_texto_comercial(str(dictamen.get('mecanismo_aprendizaje_flujo') or ''))}",
        f"- **Protección de Margen Bruto Real:** con `{econ.get('requests_mensuales_estimados', 650)}` peticiones/mes por cliente sobre un ingreso base de `${econ.get('ingreso_mensual_base_usd', 49):.2f} USD/mes`, el margen bruto tras cómputo es **`{econ.get('margen_bruto_real_ia_pct', 95)}%`** (y **`{econ.get('margen_p90_heavy_user_pct', 88)}%`** incluso en usuarios intensivos `p90` a `2.5x` volumen).",
        "",
        "---",
        "",
        "## 2. Las 5 Capas del Sistema en Producción",
        "",
        f"1. **Capa 1 · Datos y Permisos Pre-Índice:** {corp.limpiar_jerga_texto_comercial(str(capas.get('capa_1_datos') or ''))}",
        f"2. **Capa 2 · Conocimiento (`{(capas.get('capa_2_conocimiento') or {}).get('patron_elegido', 'CAG / RAG')}`):** {corp.limpiar_jerga_texto_comercial(str((capas.get('capa_2_conocimiento') or {}).get('justificacion') or ''))}",
        f"3. **Capa 3 · Orquestación y Contratos:** {corp.limpiar_jerga_texto_comercial(str(capas.get('capa_3_orquestacion') or ''))}",
        f"4. **Capa 4 · Guardrails de Entrada y Salida:** {corp.limpiar_jerga_texto_comercial(str(capas.get('capa_4_guardrails') or ''))}",
        f"5. **Capa 5 · Evaluación Continua en CI y Trazabilidad:** {corp.limpiar_jerga_texto_comercial(str(capas.get('capa_5_evaluacion_y_observabilidad') or ''))}",
        "",
        "---",
        "",
        "## 3. Las 5 Decisiones Explícitas de Arquitectura Agéntica (Cero *Agent Washing*)",
        "",
        f"- **Decisión 1 · ¿Un agente o varios?:** `{corp.limpiar_jerga_texto_comercial(str((decs.get('decision_1_un_agente_o_varios') or {}).get('arquitectura_elegida') or ''))}` — {corp.limpiar_jerga_texto_comercial(str((decs.get('decision_1_un_agente_o_varios') or {}).get('criterio_anti_agent_washing') or ''))}",
        f"- **Decisión 2 · Presupuesto de contexto por paso:** {corp.limpiar_jerga_texto_comercial(str(decs.get('decision_2_contexto_por_agente') or ''))}",
        f"- **Decisión 3 · Estado persistente y recuperación ante fallos:** {corp.limpiar_jerga_texto_comercial(str(decs.get('decision_3_estado_y_errores') or ''))}",
        "- **Decisión 4 · Reparto Tripartito (`Código Determinista` vs. `Modelo de Decisión ML/SLM` vs. `LLM`):**",
        f"  - **`{rep.get('codigo_determinista_pct', 50)}%` Código Determinista (`0 ms`, `$0`):** {corp.limpiar_jerga_texto_comercial(str(rep.get('que_resuelve_codigo') or ''))}",
        f"  - **`{rep.get('modelo_decision_ml_slm_pct', 30)}%` Modelo de Decisión Supervisado / SLM (`<25 ms`):** {corp.limpiar_jerga_texto_comercial(str(rep.get('que_resuelve_modelo_decision') or ''))}",
        f"  - **`{rep.get('llm_generativo_pct', 20)}%` LLM por Fase + Prompt Caching:** {corp.limpiar_jerga_texto_comercial(str(rep.get('que_resuelve_llm') or ''))}",
        f"- **Decisión 5 · Umbral de confianza (`tau = {esc.get('umbral_confianza_tau', 0.85)}`) y retorno humano:** {corp.limpiar_jerga_texto_comercial(str(esc.get('protocolo_escalado') or ''))}",
        "",
        "---",
        "",
        "## 4. Las 4 Palancas de Ahorro de Tokens y Latencia Activas",
        "",
        *[f"- {corp.limpiar_jerga_texto_comercial(pal)}" for pal in (econ.get("palancas_aplicadas") or [])],
        "",
        "---",
        "",
        "## 5. Cuadro de Mando Operativo Semanal del AI Engineer (7 KPIs de Producción)",
        "",
        "| Métrica Semanal | Meta Operativa en Producción | Qué Diagnostica |",
        "| :--- | :--- | :--- |",
        *[
            f"| **{k['metrica']}** | `{k['objetivo_produccion']}` | {corp.limpiar_jerga_texto_comercial(k['senal_diagnostica'])} |"
            for k in kpis
        ],
        "",
    ]
    return "\n".join(lineas)


def construir_filas_excel_unit_economics_request(
    unit_economics: dict[str, Any],
    arquitectura_5x5: dict[str, Any],
) -> list[list[Any]]:
    """Construye las filas con fórmulas dinámicas Excel (`0` errores) para la 3ra hoja `Unit Economics por Request IA`."""
    arq_map = {
        int(f["propuesta_id"]): f
        for f in (arquitectura_5x5.get("fichas_arquitectura") or ())
    }
    filas: list[list[Any]] = [
        [
            "Horizonte / Candidato",
            "Ingreso Base USD/Mes",
            "Requests/Mes",
            "Coste Ingenuo/Req USD",
            "Coste Optimizado/Req USD",
            "Ahorro 4 Palancas %",
            "Gasto IA Mes USD",
            "Margen Bruto Real IA %",
            "Margen Heavy User p90 %",
            "Latencia p95 ms",
            "SLA Tope p95 ms",
            "Estado Producción",
        ]
    ]
    lista = unit_economics.get("analisis_por_propuesta") or []
    for idx, item in enumerate(lista, start=2):
        pid = int(item["propuesta_id"])
        ficha = arq_map.get(pid) or {}
        rep = ((ficha.get("cinco_decisiones_agenticas") or {}).get("decision_4_reparto_codigo_modelo_decision_llm") or {})
        etiqueta = (
            f"{corp.limpiar_jerga_texto_comercial(item['nombre'])[:52]} "
            f"[{rep.get('codigo_determinista_pct', 40)}% Cod / {rep.get('modelo_decision_ml_slm_pct', 30)}% ML / {rep.get('llm_generativo_pct', 30)}% LLM]"
        )
        filas.append(
            [
                etiqueta,
                float(item["ingreso_mensual_base_usd"]),
                int(item["requests_mensuales_estimados"]),
                float(item["coste_ingenuo_por_request_usd"]),
                float(item["coste_optimizado_por_request_usd"]),
                f"=ROUND((1-E{idx}/MAX(0.000001,D{idx}))*100,2)",
                f"=ROUND(C{idx}*E{idx},4)",
                f"=ROUND((B{idx}-G{idx})/MAX(1,B{idx})*100,2)",
                f"=ROUND((B{idx}-(G{idx}*2.5))/MAX(1,B{idx})*100,2)",
                int(item["latencia_p95_ms"]),
                int(item["sla_objetivo_p95_ms"]),
                f'=IF(AND(I{idx}>=50,J{idx}<=K{idx}),"SISTEMA VIABLE PRODUCCION","REVISAR ARQUITECTURA")',
            ]
        )
    ult = max(2, len(lista) + 1)
    filas.append(
        [
            "PROMEDIO / CONSOLIDADO PORTAFOLIO",
            f"=ROUND(AVERAGE(B2:B{ult}),2)",
            f"=ROUND(AVERAGE(C2:C{ult}),0)",
            f"=ROUND(AVERAGE(D2:D{ult}),6)",
            f"=ROUND(AVERAGE(E2:E{ult}),6)",
            f"=ROUND(AVERAGE(F2:F{ult}),2)",
            f"=ROUND(SUM(G2:G{ult}),4)",
            f"=ROUND(AVERAGE(H2:H{ult}),2)",
            f"=MIN(I2:I{ult})",
            f"=MAX(J2:J{ult})",
            f"=MAX(K2:K{ult})",
            "Auditado Bottom-Up",
        ]
    )
    return filas
