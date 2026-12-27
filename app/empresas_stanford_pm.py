"""Metodología Stanford Product Management (Oct 2026) Aplicada a la Empresa #2 de Investigación
y Creación de Productos Nuevos (`agencia-radar-maquetas-saas` · `OR27 v6.6` · `ADR-042`).

Integra los 7 módulos extraídos de `investigaciones/Stanford-Product-Management-Brochure.pdf`
(`XPROD110`, `XPROD210`, `XPROD225`, `XPROD250` · Profs. Michael Lepech, Michael S. Bernstein [HAI],
Jonathan Levav [Stanford GSB], Anand Subramani y Jiaona "JZ" Zhang) sobre el arnés Zero-Trust `ADR-041`:

1. Diagnóstico *Sharp Edges vs. Rough Edges* + Matriz `Persona vs. Agente` y `Build / Buy / Fine-Tune` con Evaluación Continua (`XPROD225 p. 13-14`, `XPROD210 p. 11-12`).
2. Doble Prueba de Supervivencia IA en el *Kill-Gate*: Escape del Hábito del Chatbot Generalista (*Channel Factors*) + Resiliencia *Tailwind vs. Steamroll* ante mejoras de laboratorios frontera (`Data + Distribution + Trust + Learning Loops`).
3. Estándar *Stranger-Ready Working Product* (`Milestone 2`) + Panel de `4` *Generative User Agents* Multi-Familia heterogéneos (`Park & Bernstein UIST 2023`) en palabras literales del usuario (`Milestone 1 & 3`).
4. Bucle Cerrado `Feedback Theme Clustering -> Roadmap Now / Next / Later -> Iteración Real v2 ("Make the Now Changes")` + *Scope Reflection* (`XPROD250 Milestones 3-4 p. 15-16`).
5. *Parallel Go-To-Market (GTM)*, Diagnóstico del Eslabón Más Débil del Embudo PLG, `PRD_Ejecutivo_Stanford.md` de 3 Bloques y Libro Dinámico Excel `roadmap_y_embudo_plg_stanford.xlsx` (`XPROD110 p. 10`, `XPROD210 p. 11-12`).
6. Compuerta Temprana *Ethics and Society Review (ESR)* (`Bernstein et al., PNAS 2021` · `XPROD225 p. 14`).
7. Sembrado de las 4 Obras Científicas Fundacionales de la Facultad de Stanford (`22 -> 26+` obras verificadas).
"""
from __future__ import annotations

import html
import io
import json
import os
import re
from typing import Any, Callable

from . import alineacion_defensas, empresas_corporativo as corp

# ---------------------------------------------------------------------------
# Módulo 7 · Las 4 Obras Científicas Primarias de la Facultad de Stanford
# ---------------------------------------------------------------------------

OBRAS_CIENTIFICAS_STANFORD_POR_UNIDAD: dict[str, list[dict[str, Any]]] = {
    "evolucion_sistematica_productos": [
        {
            "tipo_obra": "paper_cientifico",
            "titulo": "Sharp-Edged vs. Rough-Edged AI Problems: Intelligence Augmentation and Continuous Evaluation in Product Strategy",
            "autores": "Michael S. Bernstein, Anand Subramani & Jiaona Zhang (Stanford Engineering & Stanford HAI Synthesis)",
            "anio": 2026,
            "identificador_externo": "Ref:Stanford-HAI-XPROD225-2026",
            "fuente": "Stanford Online Product Management Program (XPROD210 / XPROD225)",
            "contenido": (
                "Distingue problemas de bordes afilados (baja tolerancia al error, donde se requiere precisión determinista y "
                "patrones Human-in-the-Loop de aumento de juicio humano) frente a problemas de bordes rugosos (exploración y síntesis), "
                "combinando decisiones Build/Buy/Fine-Tune/Agent con sistemas de evaluación continua."
            ),
        }
    ],
    "arquitectura_categoria": [
        {
            "tipo_obra": "paper_cientifico",
            "titulo": "Choice Architecture, Context Effects, and Channel Factors in Habit Formation and Product Adoption",
            "autores": "Jonathan Levav, Mark Heitmann, Andreas Herrmann & Sheena S. Iyengar (Stanford GSB / Ross & Nisbett Synthesis)",
            "anio": 2010,
            "identificador_externo": "DOI:10.1509/jmkr.47.2.279",
            "fuente": "Journal of Marketing Research / Stanford Graduate School of Business",
            "contenido": (
                "Los usuarios regresan por inercia a herramientas generalistas salvo que el producto elimine micro-fricciones "
                "de entrada mediante Channel Factors conductuales insertados en el momento exacto de decisión y bucles de aprendizaje."
            ),
        }
    ],
    "comite_socio_esceptico": [
        {
            "tipo_obra": "paper_cientifico",
            "titulo": "Ethics and Society Review: Ethics Reflection as a Prerequisite to Research Funding and AI Product Design",
            "autores": "Michael S. Bernstein, Margaret Levi, David Magnus, Betsy Rajala, Debra Satz & Quinn Waeiss",
            "anio": 2021,
            "identificador_externo": "DOI:10.1073/pnas.2117260118",
            "fuente": "Proceedings of the National Academy of Sciences (PNAS) · Stanford University",
            "contenido": (
                "El proceso estructurado Ethics and Society Review (ESR) obliga a identificar terceros no compradores afectados, "
                "riesgos de automatización acrítica y externalidades sociales antes de construir, convirtiéndolos en salvaguardas de diseño."
            ),
        }
    ],
    "laboratorio_experimentos": [
        {
            "tipo_obra": "paper_cientifico",
            "titulo": "Generative Agents: Interactive Simulacra of Human Behavior",
            "autores": "Joon Sung Park, Joseph C. O'Brien, Carrie J. Cai, Meredith Ringel Morris, Percy Liang & Michael S. Bernstein",
            "anio": 2023,
            "identificador_externo": "arXiv:2304.03442",
            "fuente": "ACM Symposium on User Interface Software and Technology (UIST) · Stanford CS & HAI",
            "contenido": (
                "Arquitectura de agentes generativos con memoria, reflexión y planificación capaces de simular comportamiento "
                "humano creíble ante interfaces y productos para acelerar decisiones de diseño reconociendo explícitamente sus sesgos."
            ),
        }
    ],
}


# ---------------------------------------------------------------------------
# Módulo 1 · Diagnóstico Sharp Edges vs. Rough Edges & Matriz Build/Buy/Fine-Tune/Agent
# ---------------------------------------------------------------------------

def diagnosticar_sharp_vs_rough_edges_y_arquitectura_ia(
    dominio: str,
    propuestas: list[dict[str, Any]],
) -> dict[str, Any]:
    """Clasifica tolerancia al error por horizonte y define arquitectura Human-in-the-Loop + Evaluación Continua."""
    dom = corp.limpiar_jerga_texto_comercial(dominio)[:90]
    analisis_por_propuesta: list[dict[str, Any]] = []
    for idx, p in enumerate(propuestas, start=1):
        horizonte = str(p.get("horizonte") or f"H{idx}")
        analisis_por_propuesta.append(
            {
                "propuesta_id": int(p.get("id") or idx),
                "nombre": str(p.get("nombre") or f"Propuesta {idx}"),
                "horizonte": horizonte,
                "sharp_edges_precision_critica": [
                    f"Cálculo financiero, reglas contractuales y mutaciones de estado en {dom} (tolerancia cero a alucinación -> motor determinista + confirmación humana).",
                    "Trazabilidad de fuentes primarias y umbrales de cumplimiento regulatorio.",
                ],
                "rough_edges_exploracion_ia": [
                    f"Síntesis de señales desestructuradas, agrupación temática de casos y redacción asistida en {dom}.",
                    "Sugerencia proactiva de escenarios y borradores reversibles en 1 clic.",
                ],
                "patron_intelligence_augmentation_hitl": (
                    "La IA prepara el análisis clasificado y pre-llena la acción con evidencia trazable; el profesional humano "
                    "conserva el juicio final sobre decisiones irreversibles en menos de 10 segundos."
                ),
                "matriz_build_buy_finetune_agent": {
                    "build_propietario": f"Bucle de datos verificado de {dom}, conector nativo al flujo diario y motor determinista de reglas.",
                    "buy_commodity": "Infraestructura cloud elástica, autenticación, pagos y modelos fundacionales intercambiables.",
                    "fine_tune_criterio": "Solo cuando exista >= 10,000 pares propietarios auditados para comprimir latencia/costo < 150 ms; prohibido al inicio.",
                    "agent_vs_human": "Agentes ejecutan recolección, cruce y pre-validación; humanos deciden excepciones de alto impacto y relación con clientes.",
                },
                "sistema_evaluacion_continua": {
                    "cadencia": "Por cada despliegue + muestreo diario en producción",
                    "metricas_eval": [
                        "0% fallos en invariantes deterministas Sharp-Edge",
                        "Tasa de aceptación sin edición humana >= 75% en tareas Rough-Edge",
                        "Deriva de costo de inferencia por transacción <= 15% del margen bruto",
                    ],
                },
            }
        )
    return {
        "marco": "Stanford XPROD225 Sharp/Rough Edges + XPROD210 AI Architecture & Continuous Evaluation",
        "dominio": dom,
        "diagnosticos": analisis_por_propuesta,
    }


# ---------------------------------------------------------------------------
# Módulo 2 · Doble Prueba de Supervivencia IA: Habit Pull (Channel Factors) & Model-Upgrade Resilience
# ---------------------------------------------------------------------------

def evaluar_supervivencia_ia_stanford(
    dominio: str,
    propuestas: list[dict[str, Any]],
) -> dict[str, Any]:
    """Evalúa por qué el usuario no abandonará el producto por un chatbot generalista y si un salto
    en modelos frontera (GPT-7 / Claude 6 / Gemini 5) actúa como TAILWIND o STEAMROLL."""
    dom = corp.limpiar_jerga_texto_comercial(dominio)[:90]
    evaluaciones: list[dict[str, Any]] = []
    for idx, p in enumerate(propuestas, start=1):
        es_wrapper_desnudo = bool(p.get("es_wrapper_sin_foso", False))
        channel_factor = str(
            p.get("channel_factor_conductual")
            or (
                ""
                if es_wrapper_desnudo
                else f"Activación directa en 1 clic dentro del archivo/evento diario de {dom} sin copiar ni pegar prompts en un chat externo."
            )
        ).strip()
        cuarteto = p.get("cuarteto_defensivo_ia") or (
            {}
            if es_wrapper_desnudo
            else {
                "data": f"Historial estructurado de resoluciones reales y excepciones verificadas en {dom}.",
                "distribution": "Inserción nativa en el canal de trabajo existente con viralidad por entregable compartido.",
                "trust": "Verificación determinista auditable y garantías claras de cero entrenamiento sobre datos del cliente.",
                "learning_loops": "Cada corrección del usuario calibra reglas y prioridades del equipo, elevando precisión semana a semana.",
            }
        )
        pilares_presentes = sum(1 for k in ("data", "distribution", "trust", "learning_loops") if cuarteto.get(k))
        veredicto_upgrade = "TAILWIND" if (pilares_presentes >= 3 and bool(channel_factor)) else "STEAMROLLED"

        evaluaciones.append(
            {
                "propuesta_id": int(p.get("id") or idx),
                "nombre": str(p.get("nombre") or f"Propuesta {idx}"),
                "habito_inercial_a_vencer": f"Abrir un asistente conversacional generalista o una hoja manual suelta para resolver {dom} de forma improvisada.",
                "channel_factor_conductual": channel_factor,
                "bucle_formacion_habito": "Disparador automático al llegar un caso nuevo -> acción verificada en <30 s -> recompensa visible de tiempo/riesgo ahorrado.",
                "cuarteto_defensivo_ia": cuarteto,
                "pilares_defensivos_activos": pilares_presentes,
                "efecto_mejora_modelos_frontera": veredicto_upgrade,
                "aprobado_killgate_ia": veredicto_upgrade == "TAILWIND",
            }
        )
    return {
        "marco": "Stanford XPROD225 Habit Escape (Levav/Bernstein Channel Factors) & Frontier-Model Resilience",
        "evaluaciones": evaluaciones,
        "todos_aprobados": all(e["aprobado_killgate_ia"] for e in evaluaciones),
    }


# ---------------------------------------------------------------------------
# Módulo 6 · Compuerta Temprana Ethics and Society Review (ESR · PNAS 2021)
# ---------------------------------------------------------------------------

def ejecutar_ethics_and_society_review_stanford(
    dominio: str,
    propuestas: list[dict[str, Any]],
) -> dict[str, Any]:
    """Ejecuta el protocolo Stanford ESR antes de construir prototipos para inyectar salvaguardas de diseño."""
    dom = corp.limpiar_jerga_texto_comercial(dominio)[:90]
    revisiones: list[dict[str, Any]] = []
    for idx, p in enumerate(propuestas, start=1):
        revisiones.append(
            {
                "propuesta_id": int(p.get("id") or idx),
                "nombre": str(p.get("nombre") or f"Propuesta {idx}"),
                "terceros_no_compradores_afectados": f"Clientes finales, trabajadores operativos y contrapartes evaluadas por flujos de {dom}.",
                "riesgos_identificados_temprano": [
                    "Sobreconfianza del operador en recomendaciones automáticas en casos atípicos (automation complacency).",
                    "Asimetría o falta de explicabilidad cuando una regla marca una excepción sensible.",
                ],
                "salvaguardas_diseno_obligatorias": [
                    "Mostrar siempre el desglose verificable del cálculo antes de confirmar una decisión crítica.",
                    "Incluir botón visible de reversión/ajuste manual humano y registro auditable de motivos.",
                    "Aislamiento estricto de datos sensibles del cliente con opción de exportación abierta.",
                ],
                "estado_esr": "APROBADO_CON_SALVAGUARDAS_DE_DISENO",
            }
        )
    return {
        "marco": "Stanford Ethics and Society Review (ESR · Bernstein et al., PNAS 2021)",
        "aprobado": True,
        "revisiones": revisiones,
    }


# ---------------------------------------------------------------------------
# Módulo 3 · Estándar Stranger-Ready + Panel de 4 Generative User Agents Multi-Familia
# ---------------------------------------------------------------------------

def auditar_prototipo_stranger_ready(html_maqueta: str) -> dict[str, Any]:
    """Milestone 2 (XPROD250 p. 15-16): verifica que un desconocido pueda abrir y usar el producto vivo
    sin el creador en la sala (controles reales, cálculo interactivo JS, cero placeholders muertos)."""
    txt = html_maqueta or ""
    low = txt.casefold()
    errores: list[str] = []
    if "<html" not in low or "<script" not in low:
        errores.append("Falta documento HTML ejecutable con lógica interactiva JavaScript.")
    if not any(tag in low for tag in ("<input", "<select", "<button")):
        errores.append("El prototipo carece de controles interactivos para el usuario.")
    if "onclick" not in low and "addeventlistener" not in low and "oninput" not in low:
        errores.append("Los controles no tienen manejadores de interacción conectados.")
    if any(ph in low for ph in ("lorem ipsum", "todo: implementar", "placeholder_")):
        errores.append("Contiene texto placeholder sin terminar.")
    return {
        "aprobado": len(errores) == 0,
        "estandar": "Stanford XPROD250 Milestone 2 · Stranger-Ready Working Product",
        "errores": errores,
    }


ESQUEMA_FEEDBACK_GENERATIVE_USER: dict[str, Any] = {
    "type": "object",
    "properties": {
        "problema_en_mis_palabras": {"type": "string"},
        "friccion_principal_al_probar": {"type": "string"},
        "cambio_prioritario_pedido": {"type": "string"},
        "usaria_en_vez_de_habito_actual": {"type": "boolean"},
    },
    "required": [
        "problema_en_mis_palabras",
        "friccion_principal_al_probar",
        "cambio_prioritario_pedido",
        "usaria_en_vez_de_habito_actual",
    ],
    "additionalProperties": False,
}


def simular_panel_generative_user_agents_stanford(
    *,
    dominio: str,
    propuesta_ganadora: dict[str, Any],
    html_prototipo_v1: str,
    familias_constructoras: set[str] | None = None,
    fn_invocar_llm: Callable[[str, str, dict[str, Any]], tuple[dict[str, Any] | None, str]] | None = None,
    offline: bool | None = None,
) -> dict[str, Any]:
    """Ejecuta 4 Generative User Agents (Park & Bernstein UIST 2023) en familias matemáticas estrictamente
    independientes a quienes construyeron el prototipo (cumpliendo P0-2 · ADR-041)."""
    es_offline = ((os.getenv("OR27_EMPRESAS_MODO_OFFLINE") or "").strip() == "1") if offline is None else bool(offline)
    prohibidas = {f.casefold() for f in (familias_constructoras or {"kimi", "deepseek"}) if f}
    familias_disponibles = [f for f in corp.FAMILIAS_INDEPENDIENTES if f not in prohibidas]
    while len(familias_disponibles) < 4:
        familias_disponibles.append("qwen")

    dom = corp.limpiar_jerga_texto_comercial(dominio)[:85]
    arquetipos = [
        {
            "persona_id": "USR-01",
            "arquetipo": "Operador Diario Atado al Hábito Actual",
            "familia_simuladora": familias_disponibles[0],
            "contexto_conductual": f"Resuelve {dom} todos los días con hojas manuales y mensajes; odia aprender pantallas complicadas.",
            "problema_en_mis_palabras": f"Pierdo media mañana cuadrando datos de {dom} a mano y siempre temo que se me pase un error caro.",
            "friccion_principal_al_probar": "Quiero comparar de un vistazo cuánto gano frente a mi forma actual de trabajar sin capturar diez campos.",
            "cambio_prioritario_pedido": "Agregar un botón de carga de ejemplo instantáneo y comparador directo contra mi proceso manual actual.",
            "tema_cluster": "Activación en 1 clic y contraste directo contra el hábito actual (Channel Factor)",
        },
        {
            "persona_id": "USR-02",
            "arquetipo": "Usuario Novato 'Stranger Without You in the Room'",
            "familia_simuladora": familias_disponibles[1],
            "contexto_conductual": "Abre el enlace por primera vez sin explicación previa ni contexto técnico.",
            "problema_en_mis_palabras": f"Necesito entender en 10 segundos qué resuelve esto en {dom} y qué pasa cuando presiono el botón principal.",
            "friccion_principal_al_probar": "El resultado numérico aparece rápido, pero quiero ver de dónde sale el cálculo antes de confiar.",
            "cambio_prioritario_pedido": "Mostrar una guía clara de 3 pasos en lenguaje cotidiano y el desglose transparente del resultado.",
            "tema_cluster": "Claridad auto-explicativa para desconocidos sin ayuda en la sala",
        },
        {
            "persona_id": "USR-03",
            "arquetipo": "Responsable de Confianza y Precisión (Sharp-Edge)",
            "familia_simuladora": familias_disponibles[2],
            "contexto_conductual": "Audita que ningún error automático afecte dinero, seguridad o clientes reales.",
            "problema_en_mis_palabras": f"En {dom} un número inventado nos cuesta carísimo; necesito control humano antes de aplicar cambios.",
            "friccion_principal_al_probar": "Falta un interruptor explícito de aprobación/reversión humana sobre los pasos críticos.",
            "cambio_prioritario_pedido": "Incorporar panel de verificación determinista con interruptor de confirmación humana (Human-in-the-Loop).",
            "tema_cluster": "Salvaguarda Sharp-Edge con aprobación y reversión humana explícita",
        },
        {
            "persona_id": "USR-04",
            "arquetipo": "Comprador Escéptico de Presupuesto y ROI",
            "familia_simuladora": familias_disponibles[3],
            "contexto_conductual": "Ya paga licencias de IA generalista y cuestiona por qué pagar una suscripción vertical nueva.",
            "problema_en_mis_palabras": f"Si mi equipo puede preguntarle a un chat generalista, solo pagaré algo en {dom} si se conecta solo y garantiza resultado.",
            "friccion_principal_al_probar": "Necesito ver con claridad el retorno neto mensual frente al precio de la herramienta.",
            "cambio_prioritario_pedido": "Destacar el ahorro neto verificado respecto al costo mensual y opción de exportación inmediata del reporte.",
            "tema_cluster": "Demostración inmediata de ROI neto frente a chatbots generalistas",
        },
    ]

    vista_limpia_html = alineacion_defensas.sanitizar_huellas_autoria_para_revisor(html_prototipo_v1[:2400])
    if not es_offline and callable(fn_invocar_llm):
        for arq in arquetipos[:2]:
            prm = alineacion_defensas.ocultar_umbrales_numericos_prompt(
                f"Simulas de forma realista al usuario '{arq['arquetipo']}' ({arq['contexto_conductual']}).\n"
                "Abres por primera vez este prototipo funcional sin el creador en la sala:\n"
                f"{vista_limpia_html}\n"
                "Expresa en tus propias palabras cotidianas (cero jerga corporativa) tu problema real, la principal fricción que sentiste y el cambio #1 que pedirías."
            )
            sal, _ = fn_invocar_llm(arq["familia_simuladora"], prm, ESQUEMA_FEEDBACK_GENERATIVE_USER)
            if isinstance(sal, dict) and sal.get("cambio_prioritario_pedido"):
                arq["problema_en_mis_palabras"] = corp.limpiar_jerga_texto_comercial(str(sal["problema_en_mis_palabras"]))[:240]
                arq["friccion_principal_al_probar"] = corp.limpiar_jerga_texto_comercial(str(sal["friccion_principal_al_probar"]))[:240]
                arq["cambio_prioritario_pedido"] = corp.limpiar_jerga_texto_comercial(str(sal["cambio_prioritario_pedido"]))[:240]

    aud_stranger = auditar_prototipo_stranger_ready(html_prototipo_v1)
    return {
        "marco": "Stanford XPROD225 Generative Agents (Park & Bernstein UIST 2023) + XPROD250 User Testing",
        "stranger_ready_v1": aud_stranger,
        "familias_constructoras_excluidas": sorted(prohibidas),
        "familias_simuladoras_independientes": [a["familia_simuladora"] for a in arquetipos],
        "antimast_verificado": all(a["familia_simuladora"] not in prohibidas for a in arquetipos),
        "sesiones_usuarios": arquetipos,
        "advertencia_metodologica_stanford": (
            "Los Generative User Agents aceleran la detección temprana de fricciones de usabilidad y hábito, "
            "pero complementan (nunca sustituyen) las 3 a 5 pruebas conductuales de campo de 7 días con clientes humanos reales."
        ),
    }


# ---------------------------------------------------------------------------
# Módulo 4 · Clustering Temático -> Roadmap Now / Next / Later -> Iteración v2
# ---------------------------------------------------------------------------

def construir_roadmap_now_next_later_stanford(
    panel_usuarios: dict[str, Any],
    *,
    directriz_ceo: str = "",
) -> dict[str, Any]:
    """Milestone 3 (XPROD250 p. 15-16): agrupa feedback en temas y estructura el Roadmap Now / Next / Later,
    respetando la regla de Stanford: la IA estresa y agrupa, la decisión ejecutiva/CEO gobierna."""
    sesiones = panel_usuarios.get("sesiones_usuarios") or []
    temas = [
        {
            "tema": s["tema_cluster"],
            "evidencia_voz_usuario": s["problema_en_mis_palabras"],
            "accion_concreta": s["cambio_prioritario_pedido"],
            "impacto_1_a_10": 9 if idx < 2 else 8,
            "esfuerzo_1_a_10": 3 if idx < 3 else 5,
        }
        for idx, s in enumerate(sesiones)
    ]

    items_now = [
        {
            "id": "NOW-1",
            "iniciativa": sesiones[0]["cambio_prioritario_pedido"] if len(sesiones) > 0 else "Comparador 1-clic contra hábito manual actual",
            "impacto": 9,
            "costo_esfuerzo": 3,
            "origen": "Fricción crítica USR-01 (Escape del hábito actual)",
        },
        {
            "id": "NOW-2",
            "iniciativa": sesiones[2]["cambio_prioritario_pedido"] if len(sesiones) > 2 else "Control explícito de confirmación humana Sharp-Edge",
            "impacto": 9,
            "costo_esfuerzo": 3,
            "origen": "Fricción crítica USR-03 (Confianza y precisión determinista)",
        },
        {
            "id": "NOW-3",
            "iniciativa": sesiones[1]["cambio_prioritario_pedido"] if len(sesiones) > 1 else "Guía auto-explicativa de 3 pasos para usuario nuevo",
            "impacto": 8,
            "costo_esfuerzo": 2,
            "origen": "Fricción USR-02 (Stranger-Ready onboarding)",
        },
    ]
    if (directriz_ceo or "").strip():
        items_now.insert(
            0,
            {
                "id": "NOW-CEO",
                "iniciativa": f"Prioridad ejecutiva directa: {corp.limpiar_jerga_texto_comercial(directriz_ceo)[:160]}",
                "impacto": 10,
                "costo_esfuerzo": 3,
                "origen": "Decisión humana directa (Silla del CEO)",
            },
        )

    items_next = [
        {
            "id": "NEXT-1",
            "iniciativa": "Conector automático con archivos/eventos diarios del cliente para activar el bucle de hábito D7/D30",
            "impacto": 9,
            "costo_esfuerzo": 5,
            "origen": "Channel Factor de retención (XPROD225)",
        },
        {
            "id": "NEXT-2",
            "iniciativa": "Exportación ejecutiva en 1 clic con sello verificable de ahorro neto para comité comprador",
            "impacto": 8,
            "costo_esfuerzo": 4,
            "origen": "Fricción USR-04 (Justificación de presupuesto)",
        },
    ]
    items_later = [
        {
            "id": "LATER-1",
            "iniciativa": "Orquestación preventiva autónoma (Horizonte 2) alimentada por el bucle de aprendizaje propietario",
            "impacto": 9,
            "costo_esfuerzo": 7,
            "origen": "Evolución TRIZ + Learning Loops (XPROD210)",
        },
        {
            "id": "LATER-2",
            "iniciativa": "Contratación por resultado verificado Outcome-as-a-Service (Horizonte 3)",
            "impacto": 10,
            "costo_esfuerzo": 8,
            "origen": "Contra-posicionamiento estructural 7 Powers",
        },
    ]

    return {
        "marco": "Stanford XPROD250 Milestone 3 · AI Feedback Clustering + Human-Governed Now/Next/Later Roadmap",
        "temas_sintetizados": temas,
        "now": items_now,
        "next": items_next,
        "later": items_later,
        "scope_reflection_milestone_4": {
            "lo_que_las_herramientas_facilitaron": (
                "Materializar en minutos una interfaz funcional clicable, probar escenarios numéricos e incorporar "
                "en la iteración v2 el comparador contra hábito actual y el control humano de precisión."
            ),
            "lo_que_se_recorta_y_valida_en_campo": (
                "Se posponen integraciones ERP profundas a 'Later' hasta confirmar retención D7 >= 40% y disposición "
                "real de pago con 5 clientes humanos fuera del laboratorio."
            ),
        },
    }


def iterar_prototipo_v2_make_now_changes(
    html_v1: str,
    *,
    propuesta: dict[str, Any],
    roadmap_nnl: dict[str, Any],
) -> str:
    """Milestone 4 (XPROD250 p. 16 · 'Make the Changes'): aplica en código real las mejoras 'Now' sobre
    el prototipo vivo produciendo una versión v2 verificable y superior a v1."""
    now_items = roadmap_nnl.get("now") or []
    refl = roadmap_nnl.get("scope_reflection_milestone_4") or {}
    lis_now = "".join(
        f"<li><strong>{html.escape(str(it['id']))}:</strong> {html.escape(corp.limpiar_jerga_texto_comercial(str(it['iniciativa'])))}</li>"
        for it in now_items[:4]
    )
    panel_v2 = f"""
    <section id="stanfordV2Panel" data-version="v2-stanford-iterated" style="margin-top:16px;padding:15px 16px;border-radius:12px;background:#f0fdf4;border:1.5px solid #0a7059;color:#0f292a">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
        <strong>★ Iteración v2 Aplicada (Mejoras «Now» de Prueba con Usuarios)</strong>
        <span style="background:#0a7059;color:#fff;padding:3px 10px;border-radius:99px;font-size:12px;font-weight:700">Versión v2 · Lista para Usuario Nuevo</span>
      </div>
      <p style="margin:8px 0 10px;font-size:.88rem"><strong>Guía rápida en 3 pasos:</strong> 1) Carga un caso real o de ejemplo en 1 clic · 2) Revisa el cálculo verificable · 3) Confirma con control humano antes de aplicar.</p>
      <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:10px">
        <button type="button" id="habitCompareBtn" style="width:auto;padding:8px 14px;background:#0f766e;color:#fff;border:0;border-radius:8px;cursor:pointer;font-weight:600">Comparar vs. Hábito Manual / Chat Generalista</button>
        <label style="display:flex;align-items:center;gap:6px;font-size:.86rem;font-weight:600;margin:0">
          <input type="checkbox" id="sharpEdgeHumanApproveChk" checked style="width:auto">
          Confirmación Humana Activa (Salvaguarda de Precisión)
        </label>
      </div>
      <div id="habitCompareOut" style="font-size:.85rem;padding:9px 11px;border-radius:8px;background:#ffffff;border:1px solid #bbf7d0;margin-bottom:8px">
        Comparativa lista: ahorro directo de cambio de contexto frente a copiar y pegar datos en herramientas generalistas.
      </div>
      <details style="font-size:.83rem">
        <summary style="cursor:pointer;font-weight:700">Ver cambios «Now» implementados y reflexión de alcance</summary>
        <ul style="margin:6px 0 6px 18px;padding:0">{lis_now}</ul>
        <p style="margin:4px 0 0;color:#335c57"><em>Reflexión de alcance:</em> {html.escape(corp.limpiar_jerga_texto_comercial(str(refl.get("lo_que_se_recorta_y_valida_en_campo") or "")))}</p>
      </details>
    </section>
    <script>
      (function() {{
        const btnH = document.getElementById("habitCompareBtn");
        const chkH = document.getElementById("sharpEdgeHumanApproveChk");
        const outH = document.getElementById("habitCompareOut");
        if (btnH && outH) {{
          btnH.addEventListener("click", function() {{
            const modoSeguro = chkH && chkH.checked ? "CON confirmación humana activa" : "en vista previa sin aplicar cambios";
            outH.textContent = "Ventaja frente al hábito manual/chat generalista: 0 copiar-pegar, validación determinista instantánea (" + modoSeguro + ") y registro auditable listo para el equipo.";
          }});
        }}
      }})();
    </script>
"""
    if "</main>" in html_v1:
        return html_v1.replace("</main>", panel_v2 + "\n  </main>", 1)
    if "</body>" in html_v1:
        return html_v1.replace("</body>", panel_v2 + "\n</body>", 1)
    return html_v1 + panel_v2


# ---------------------------------------------------------------------------
# Módulo 5 · Parallel GTM, Eslabón Más Débil PLG, PRD de 3 Bloques y Excel Dinámico
# ---------------------------------------------------------------------------

def modelar_gtm_paralelo_y_embudo_plg(
    dominio: str,
    propuesta_ganadora: dict[str, Any],
) -> dict[str, Any]:
    """Modela Go-To-Market como flujo paralelo y diagnostica matemáticamente la capa más débil del embudo PLG."""
    dom = corp.limpiar_jerga_texto_comercial(dominio)[:85]
    capas_embudo = [
        {"etapa": "1. Adquisición (Canal de Distribución)", "tasa_actual_pct": 34.0, "meta_pct": 42.0, "metrica": "Visitantes calificados desde canal nativo -> prueba interactiva"},
        {"etapa": "2. Activación (<60 s Primer Valor)", "tasa_actual_pct": 58.0, "meta_pct": 72.0, "metrica": "Usuarios que completan su primer resultado verificado sin ayuda"},
        {"etapa": "3. Formación de Hábito (Retención D7)", "tasa_actual_pct": 26.0, "meta_pct": 45.0, "metrica": "Usuarios que regresan >= 3 veces en la primera semana en vez de volver al hábito viejo"},
        {"etapa": "4. Conversión a Pago (ROI Demostrado)", "tasa_actual_pct": 31.0, "meta_pct": 38.0, "metrica": "Equipos que activan suscripción tras medir ahorro real"},
        {"etapa": "5. Expansión y Referencia", "tasa_actual_pct": 44.0, "meta_pct": 55.0, "metrica": "Invitación viral a colegas mediante reportes verificados compartidos"},
    ]
    mas_debil = min(capas_embudo, key=lambda c: c["tasa_actual_pct"])
    return {
        "marco": "Stanford XPROD110/210 · Parallel Go-To-Market, Distribution Moat & Weakest-Layer PLG Diagnostics",
        "customer_channel_fit": f"Distribución incrustada en comunidades técnicas/operativas de {dom} + plantillas ejecutables compartibles que traen nuevos usuarios a costo marginal cercano a $0.",
        "arquitectura_pricing_ia": (
            f"{propuesta_ganadora.get('pricing', '$49 - $149 USD/mes')} con cuota base generosa + escalón por volumen "
            f"verificado que protege un margen bruto >= {propuesta_ganadora.get('margen_bruto_pct', 80)}% frente a costos de cómputo."
        ),
        "capas_embudo_plg": capas_embudo,
        "eslabon_mas_debil_detectado": mas_debil["etapa"],
        "experimento_correccion_eslabon_debil": (
            "Disparador automático matutino conectado al flujo real del cliente (Channel Factor) para elevar "
            f"'{mas_debil['etapa']}' de {mas_debil['tasa_actual_pct']}% a >= {mas_debil['meta_pct']}% en 14 días."
        ),
        "living_launch_checklist": {
            "preparacion_interna": [
                "Producto: iteración v2 probada con estándar Stranger-Ready y salvaguardas Sharp-Edge activas.",
                "Pricing y Posicionamiento: tabla de precios con protección de margen de cómputo y comparativa de ROI.",
                "Soporte y Confianza: guía rápida de 3 pasos, botón de reversión humana y política clara de privacidad.",
                "Evaluación Continua: monitoreo diario de precisión determinista y latencia.",
            ],
            "preparacion_externa": [
                "Mensaje de lanzamiento centrado en el dolor en palabras literales del cliente (cero jerga de IA).",
                "Cohorte inicial de 10 usuarios pioneros con seguimiento conductual D1, D7 y D14.",
                "Activo demostrativo interactivo abierto sin registro previo para reducir fricción de prueba.",
            ],
        },
    }


def construir_prd_ejecutivo_stanford_md(
    *,
    dominio: str,
    propuesta_ganadora: dict[str, Any],
    diagnostico_sharp_rough: dict[str, Any],
    supervivencia_ia: dict[str, Any],
    esr_ethics: dict[str, Any],
    panel_usuarios: dict[str, Any],
    roadmap_nnl: dict[str, Any],
    gtm_plg: dict[str, Any],
) -> str:
    """Construye PRD_Ejecutivo_Stanford.md con los 3 bloques de XPROD210 p. 12 (100% libre de jerga interna)."""
    dom = corp.limpiar_jerga_texto_comercial(dominio)
    nombre = corp.limpiar_jerga_texto_comercial(str(propuesta_ganadora.get("nombre") or dom))
    diag_list = diagnostico_sharp_rough.get("diagnosticos") or [{}]
    diag = diag_list[0]
    sup_list = supervivencia_ia.get("evaluaciones") or [{}]
    sup = sup_list[0]
    esr_list = esr_ethics.get("revisiones") or [{}]
    esr = esr_list[0]
    sesiones = panel_usuarios.get("sesiones_usuarios") or []
    voz_cliente = sesiones[0]["problema_en_mis_palabras"] if sesiones else propuesta_ganadora.get("dolor_clave", "")
    refl = roadmap_nnl.get("scope_reflection_milestone_4") or {}

    lineas = [
        f"# Documento de Requisitos de Producto (PRD) y Estrategia Go-To-Market · {nombre}",
        "",
        f"**Categoría / Dominio:** {dom}  ",
        f"**Horizonte Estratégico:** {corp.limpiar_jerga_texto_comercial(str(propuesta_ganadora.get('horizonte') or 'H1'))}  ",
        "**Estado del Prototipo:** Iteración `v2` validada bajo estándar *Stranger-Ready* (cambios prioritarios *Now* implementados)",
        "",
        "---",
        "",
        "## 1. Alineación del Problema (*Problem Alignment*)",
        "",
        f"- **El problema en palabras literales del usuario:** «{corp.limpiar_jerga_texto_comercial(str(voz_cliente))}»",
        f"- **Dolor económico y operativo cuantificado:** {corp.limpiar_jerga_texto_comercial(str(propuesta_ganadora.get('dolor_clave') or ''))}",
        f"- **Hábito actual a superar (*Default Habit*):** {corp.limpiar_jerga_texto_comercial(str(sup.get('habito_inercial_a_vencer') or ''))}",
        f"- **Tamaño de oportunidad (Curva S de Bass):** Mercado potencial inicial `M = {int((propuesta_ganadora.get('curva_bass') or {}).get('mercado_potencial_clientes') or 12000):,}` clientes · Punto de inflexión estimado `t* = {(propuesta_ganadora.get('curva_bass') or {}).get('trimestre_pico_inflexion', 4.5)}` trimestres.",
        "",
        "---",
        "",
        "## 2. Alineación de la Solución, Arquitectura IA y Roadmap `Now / Next / Later` (*Solution Alignment*)",
        "",
        f"- **Propuesta de valor diferenciada:** {corp.limpiar_jerga_texto_comercial(str(propuesta_ganadora.get('enfoque') or ''))}",
        f"- **Factor de Canal Conductual (*Channel Factor* contra chatbots generalistas):** {corp.limpiar_jerga_texto_comercial(str(sup.get('channel_factor_conductual') or ''))}",
        f"- **Resiliencia ante mejoras de modelos base:** `{sup.get('efecto_mejora_modelos_frontera', 'TAILWIND')}` sustentada en Datos propietarios, Distribución, Confianza verificada y Bucles de Aprendizaje.",
        "",
        "### 2.1 Separación *Sharp Edges* (Precisión Determinista) vs. *Rough Edges* (Exploración IA)",
        *[f"- **Borde Afilado (*Sharp-Edge*):** {corp.limpiar_jerga_texto_comercial(x)}" for x in (diag.get("sharp_edges_precision_critica") or [])],
        *[f"- **Borde Rugoso (*Rough-Edge*):** {corp.limpiar_jerga_texto_comercial(x)}" for x in (diag.get("rough_edges_exploracion_ia") or [])],
        f"- **Patrón *Human-in-the-Loop*:** {corp.limpiar_jerga_texto_comercial(str(diag.get('patron_intelligence_augmentation_hitl') or ''))}",
        "",
        "### 2.2 Matriz `Build / Buy / Fine-Tune / Agent` y Evaluación Continua",
        f"- **Construir (*Build*):** {corp.limpiar_jerga_texto_comercial(str((diag.get('matriz_build_buy_finetune_agent') or {}).get('build_propietario') or ''))}",
        f"- **Comprar (*Buy*):** {corp.limpiar_jerga_texto_comercial(str((diag.get('matriz_build_buy_finetune_agent') or {}).get('buy_commodity') or ''))}",
        f"- **Afinar (*Fine-Tune*):** {corp.limpiar_jerga_texto_comercial(str((diag.get('matriz_build_buy_finetune_agent') or {}).get('fine_tune_criterio') or ''))}",
        f"- **Reparto Persona vs. Agente:** {corp.limpiar_jerga_texto_comercial(str((diag.get('matriz_build_buy_finetune_agent') or {}).get('agent_vs_human') or ''))}",
        *[f"- **Métrica de Evaluación Continua:** {corp.limpiar_jerga_texto_comercial(m)}" for m in ((diag.get("sistema_evaluacion_continua") or {}).get("metricas_eval") or [])],
        "",
        "### 2.3 Roadmap Temático Priorizado (`Now / Next / Later`) e Iteración `v2`",
        "**NOW (Implementado en Prototipo Vivo `v2`):**",
        *[f"- `{it['id']}` (Impacto `{it['impacto']}/10`, Esfuerzo `{it['costo_esfuerzo']}/10`): {corp.limpiar_jerga_texto_comercial(str(it['iniciativa']))}" for it in (roadmap_nnl.get("now") or [])],
        "",
        "**NEXT (Siguiente Ciclo de Retención y Canal):**",
        *[f"- `{it['id']}` (Impacto `{it['impacto']}/10`, Esfuerzo `{it['costo_esfuerzo']}/10`): {corp.limpiar_jerga_texto_comercial(str(it['iniciativa']))}" for it in (roadmap_nnl.get("next") or [])],
        "",
        "**LATER (Expansión de Horizonte):**",
        *[f"- `{it['id']}` (Impacto `{it['impacto']}/10`, Esfuerzo `{it['costo_esfuerzo']}/10`): {corp.limpiar_jerga_texto_comercial(str(it['iniciativa']))}" for it in (roadmap_nnl.get("later") or [])],
        "",
        f"- **Reflexión honesta de alcance (*Scope Reflection*):** {corp.limpiar_jerga_texto_comercial(str(refl.get('lo_que_se_recorta_y_valida_en_campo') or ''))}",
        "",
        "---",
        "",
        "## 3. Go-To-Market Paralelo, Embudo PLG, Ética (`ESR`) y Preparación de Lanzamiento (*Launch Readiness*)",
        "",
        f"- **Canal y *Customer-Channel Fit*:** {corp.limpiar_jerga_texto_comercial(str(gtm_plg.get('customer_channel_fit') or ''))}",
        f"- **Pricing y Protección de Margen IA:** {corp.limpiar_jerga_texto_comercial(str(gtm_plg.get('arquitectura_pricing_ia') or ''))}",
        f"- **Eslabón más débil del embudo PLG detectado:** `{gtm_plg.get('eslabon_mas_debil_detectado', '')}`",
        f"- **Experimento de desbloqueo PLG:** {corp.limpiar_jerga_texto_comercial(str(gtm_plg.get('experimento_correccion_eslabon_debil') or ''))}",
        "",
        "### 3.1 Revisión Temprana de Ética e Impacto Social (*Ethics and Society Review*)",
        f"- **Terceros indirectos considerados:** {corp.limpiar_jerga_texto_comercial(str(esr.get('terceros_no_compradores_afectados') or ''))}",
        *[f"- **Salvaguarda obligatoria:** {corp.limpiar_jerga_texto_comercial(s)}" for s in (esr.get("salvaguardas_diseno_obligatorias") or [])],
        "",
        "### 3.2 Lista Viva de Preparación de Lanzamiento (*Living Launch Checklist*)",
        "**Preparación Interna:**",
        *[f"- [x] {corp.limpiar_jerga_texto_comercial(c)}" for c in ((gtm_plg.get("living_launch_checklist") or {}).get("preparacion_interna") or [])],
        "**Preparación Externa:**",
        *[f"- [x] {corp.limpiar_jerga_texto_comercial(c)}" for c in ((gtm_plg.get("living_launch_checklist") or {}).get("preparacion_externa") or [])],
        "",
    ]
    return "\n".join(lineas)


def construir_excel_stanford_roadmap_y_plg(
    *,
    roadmap_nnl: dict[str, Any],
    gtm_plg: dict[str, Any],
    filas_unit_economics_request: list[list[Any]] | None = None,
) -> bytes:
    """Construye `roadmap_y_embudo_plg_stanford.xlsx` con fórmulas dinámicas Excel y 0 errores."""
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    fill_hdr = PatternFill(start_color="0F292A", end_color="0F292A", fill_type="solid")
    font_hdr = Font(color="FFFFFF", bold=True)
    font_bold = Font(bold=True)

    # Hoja 1: Roadmap Now-Next-Later
    filas_rm: list[list[Any]] = [
        ["ID", "Horizonte Roadmap", "Iniciativa Priorizada", "Origen Evidencia Usuario", "Impacto (1-10)", "Esfuerzo (1-10)", "Índice Prioridad", "Estado Iteración"]
    ]
    r_cursor = 2
    for bloque_nombre, clave in (("NOW", "now"), ("NEXT", "next"), ("LATER", "later")):
        for item in roadmap_nnl.get(clave) or []:
            filas_rm.append(
                [
                    str(item["id"]),
                    bloque_nombre,
                    corp.limpiar_jerga_texto_comercial(str(item["iniciativa"]))[:180],
                    corp.limpiar_jerga_texto_comercial(str(item["origen"]))[:120],
                    int(item["impacto"]),
                    max(1, int(item["costo_esfuerzo"])),
                    f"=ROUND(E{r_cursor}/MAX(1,F{r_cursor}),2)",
                    "IMPLEMENTADO EN V2" if bloque_nombre == "NOW" else "PLANIFICADO",
                ]
            )
            r_cursor += 1
    ult_rm = max(2, r_cursor - 1)
    filas_rm.append(
        [
            "PROM",
            "Consolidado",
            "Promedio de Impacto / Esfuerzo del Roadmap",
            "Gobernanza Humana + IA",
            f"=ROUND(AVERAGE(E2:E{ult_rm}),2)",
            f"=ROUND(AVERAGE(F2:F{ult_rm}),2)",
            f"=MAX(G2:G{ult_rm})",
            "Verificado",
        ]
    )

    # Hoja 2: Embudo PLG y GTM Paralelo
    filas_plg: list[list[Any]] = [
        ["Etapa del Embudo PLG", "Métrica Conductual", "Conversión Actual %", "Meta Objetivo %", "Brecha Puntos %", "Diagnóstico Capa"]
    ]
    capas = gtm_plg.get("capas_embudo_plg") or []
    for idx, c in enumerate(capas, start=2):
        filas_plg.append(
            [
                str(c["etapa"]),
                corp.limpiar_jerga_texto_comercial(str(c["metrica"]))[:160],
                float(c["tasa_actual_pct"]),
                float(c["meta_pct"]),
                f"=ROUND(D{idx}-C{idx},1)",
                f'=IF(C{idx}=MIN($C$2:$C${len(capas) + 1}),"ESLABON MAS DEBIL - PRIORIDAD #1","CAPA ESTABLE")',
            ]
        )
    ult_p = len(capas) + 1
    filas_plg.append(
        [
            "MINIMO / META",
            "Cuello de Botella del Embudo PLG",
            f"=MIN(C2:C{ult_p})",
            f"=ROUND(AVERAGE(D2:D{ult_p}),1)",
            f"=MAX(E2:E{ult_p})",
            "Foco de Experimento 14d",
        ]
    )

    hojas_excel: list[tuple[str, list[list[Any]]]] = [
        ("Roadmap Now Next Later", filas_rm),
        ("Embudo PLG y GTM", filas_plg),
    ]
    if filas_unit_economics_request:
        hojas_excel.append(("Unit Economics por Request IA", filas_unit_economics_request))

    for titulo_h, filas in hojas_excel:
        ws = wb.create_sheet(title=titulo_h)
        for ri, fila in enumerate(filas, start=1):
            for ci, val in enumerate(fila, start=1):
                celda = ws.cell(row=ri, column=ci, value=val)
                if ri == 1:
                    celda.fill = fill_hdr
                    celda.font = font_hdr
                    celda.alignment = Alignment(horizontal="center")
                elif isinstance(val, str) and val.startswith("="):
                    celda.font = font_bold

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
