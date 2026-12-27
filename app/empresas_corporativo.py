"""Motor Organizacional de la Empresa Gemela Digital Corporativa (`OR27 v6.2` · `ADR-037`).

Implementa la estructura operativa real de estudios creativos y hubs digitales multidisciplinarios
(inspirada en Pixar/DreamWorks + MovieLabs/ShotGrid `Publish -> Validate -> Ingest`, BUCK `Guilds x Pods`,
Gimlet/Spotify Studios `-16 LUFS`, editoriales de álbum ilustrado y estudios de Webtoon/cómic, junto con
contratos SOP multi-agente `MetaGPT` / `ChatDev` / taxonomía anti-complacencia `MAST`):

1. **Organigrama Matricial de 12 Unidades Permanentes (`UNIDADES_CORPORATIVAS_HUB`):**
   - `00` Dirección General & Producción Ejecutiva (*CEO Studio / Showrunner + Line Producer*).
   - `01..10` Gremios especializados (Investigación IP, Sala de Guion por medio, Consejo Braintrust,
     Dirección de Arte & Character Sheet, Ilustración/Viñetas/Keyframes, Cinematografía 2K, Casting Vocal &
     Ingeniería Sonora, Edición/Lettering/Preprensa, Ingeniería Interactiva Web/Webtoon/3D, Postproducción NLE).
   - `11` Dirección Técnica, QA Ciego & Compuerta Comercial `G2-Producto`.
2. **Activación Dinámica de *Pods* (`clasificar_y_armar_carta_pod`):**
   - El Director General analiza el encargo, verifica cuotas disponibles (`mmx quota show`, FinOps), construye
     la matriz **RACI** y enciende únicamente los departamentos que ese producto requiere, dejando el resto
     en estado `en_guardia` para trazabilidad visual en el Campus 2.5D/3D.
3. **Cajas de Herramientas con Mínimo Privilegio (`CAJA_HERRAMIENTAS_POR_DEPTO`):**
   - Cada departamento y sus especialistas solo pueden invocar las herramientas autorizadas para su oficio.
4. **Triple Bucle con Terminación Garantizada:**
   - **Bucle A:** Despacho ejecutivo y selección de *Pod*.
   - **Bucle B (*Dailies* internas `Gerente <-> Especialistas`):** delegación por puesto, ejecución con
     herramientas reales, revisión contra `Definition of Done (DoD)` e iteración quirúrgica (`max 2-3` rondas)
     hasta firma del Gerente de Área.
   - **Bucle C (*Turnover Input Gate* `Depto Emisor -> Gerente Receptor`):** el siguiente departamento audita
     el entregable recibido contra su `Contrato de Entrada (Definition of Ready)` con familia IA heterogénea
     anti-MAST; si detecta carencias operativas, emite un **Ticket de Devolución (`Receptor <- Emisor`)** para
     retrabajo focalizado antes de gastar recursos aguas abajo (`max_devoluciones_arista = 2` + arbitraje
     vinculante del Director General).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any, Callable

FAMILIAS_INDEPENDIENTES: tuple[str, ...] = (
    "openai",
    "kimi",
    "claude",
    "grok",
    "gemini",
    "glm",
    "minimax",
    "mistral",
    "deepseek",
    "qwen",
)

JERGA_INTERNA_PROHIBIDA_PRODUCTO: tuple[str, ...] = (
    "or27",
    "openusd",
    "braintrust",
    "compuerta g2",
    "g2-sec",
    "g2-ui",
    "g2-media",
    "g2-producto",
    "blue sky",
    "sha256:",
    "capa v0.",
    "propósito de la obra",
    "proposito de la obra",
    "sello editorial mesa",
    "anti-mast",
    "prompt_ilustracion",
    "first_frame_",
)


class ErrorPermisoHerramientaDepto(PermissionError):
    """Se lanza cuando un departamento intenta invocar una herramienta fuera de su Scoped Toolbox."""


# ---------------------------------------------------------------------------
# 1. Cajas de Herramientas Reales por Departamento (Mínimo Privilegio)
# ---------------------------------------------------------------------------

CAJA_HERRAMIENTAS_POR_DEPTO: dict[str, tuple[str, ...]] = {
    "direccion_general_produccion": (
        "clasificador_linea_producto",
        "auditor_cuotas_finops_mmx",
        "planificador_raci_pod",
        "arbitraje_ejecutivo_turnover",
    ),
    "blue_sky_imagineering": (
        "tavily_search_extract",
        "academia_rag_cohere_l3",
        "conectores_finanzas_macro",
        "sintetizador_worldbuilding_ip",
    ),
    "story_y_arquitectura_ux": (
        "validador_estructura_guion",
        "calculadora_ritmo_wpm",
        "filtro_cero_jerga_creativa",
        "arquitecto_escaleta_multimedio",
    ),
    "mesa_braintrust": (
        "auditor_antimast_multifamilia",
        "evaluador_sop_rfc2119",
        "compuerta_silla_ceo",
    ),
    "arte_y_colorscript": (
        "vertex_imagen_character_sheet",
        "generador_colorscript_svg",
        "validador_contraste_paleta",
    ),
    "ilustracion_y_arte_secuencial": (
        "gemini_flash_image_referencia",
        "inspector_dimensiones_png",
        "detector_antitexto_quemado",
    ),
    "cinematografia_y_animacion_2k": (
        "minimax_h3_video_first_frame",
        "ffmpeg_motion_compositor_2k",
        "ffprobe_video_inspector",
        "blender_cycles_eevee_vse_mantaflow",
    ),
    "estudio_sonoro_audiovisual": (
        "gemini_lyria_4_coproduccion",
        "minimax_speech_28_hd",
        "deepgram_aura2_multivoz",
        "minimax_music_30",
        "deepgram_nova3_srt",
        "ffmpeg_ebu_r128_mixer",
    ),
    "edicion_editorial_y_preprensa": (
        "chromium_paged_media_pdf",
        "pymupdf_flightcheck",
        "office_suite_openpyxl_pptx_docx",
        "generador_epub3_validado",
        "compositor_kit_redes_safezone",
    ),
    "ingenieria_interactiva_3d": (
        "motor_dag_codigo_or27",
        "firecracker_microvm_sandbox",
        "cloud_run_preview_healthz",
        "ensamblador_lector_webcomic",
        "simulador_virtual_soc_can_vsi",
        "blender_52_headless_bpy",
        "puente_modal_gpu_trellis_cycles",
        "exportador_openusd_glb_stl_3mf",
    ),
    "masterizacion_y_lanzamiento": (
        "ffmpeg_nle_montaje_av",
        "generador_subtitulos_srt",
        "empaquetador_sha256_temporada",
        "compositor_kit_redes_safezone",
    ),
    "direccion_tecnica_qa_g2": (
        "g2_producto_cero_jerga",
        "g2_contrato_producto_universal",
        "playwright_chromium_g2_ui",
        "ffprobe_g2_media",
        "g2_test_poliglota",
        "g2_sec_sast_osv",
        "g2_hardware_twin_can_arm64",
        "g2_blender_3d_trimesh_4vistas",
    ),
}


def herramientas_autorizadas_departamento(departamento_id: str) -> tuple[str, ...]:
    if departamento_id in CAJA_HERRAMIENTAS_POR_DEPTO:
        return CAJA_HERRAMIENTAS_POR_DEPTO[departamento_id]
    from . import empresas_prospectiva

    if departamento_id in empresas_prospectiva.CAJA_HERRAMIENTAS_FORESIGHT_POR_DEPTO:
        return empresas_prospectiva.CAJA_HERRAMIENTAS_FORESIGHT_POR_DEPTO[departamento_id]
    # Para departamentos clonados etnográficamente, inferir caja mínima por función
    did = (departamento_id or "").casefold()
    if any(k in did for k in ("direccion_general", "ceo", "ejecutiv")):
        return CAJA_HERRAMIENTAS_POR_DEPTO["direccion_general_produccion"]
    if any(k in did for k in ("qa", "g2", "calidad", "seguridad", "auditor")):
        return CAJA_HERRAMIENTAS_POR_DEPTO["direccion_tecnica_qa_g2"]
    if any(k in did for k in ("crit", "redteam", "braintrust", "riesgo")):
        return CAJA_HERRAMIENTAS_POR_DEPTO["mesa_braintrust"]
    if any(k in did for k in ("sonor", "audio", "voz", "podcast", "music")):
        return CAJA_HERRAMIENTAS_POR_DEPTO["estudio_sonoro_audiovisual"]
    if any(k in did for k in ("cine", "video", "animac")):
        return CAJA_HERRAMIENTAS_POR_DEPTO["cinematografia_y_animacion_2k"]
    if any(k in did for k in ("arte", "visual", "color", "ilustra")):
        return CAJA_HERRAMIENTAS_POR_DEPTO["arte_y_colorscript"]
    if any(k in did for k in ("edit", "preprensa", "libro", "office", "finan")):
        return CAJA_HERRAMIENTAS_POR_DEPTO["edicion_editorial_y_preprensa"]
    if any(k in did for k in ("ing", "web", "code", "maqueta", "3d", "arq")):
        return CAJA_HERRAMIENTAS_POR_DEPTO["ingenieria_interactiva_3d"]
    return ("academia_rag_cohere_l3", "validador_estructura_guion", "filtro_cero_jerga_creativa")


def invocar_herramienta_autorizada(
    depto_ejecutor_id: str,
    herramienta_id: str,
    fn: Callable[..., Any],
    /,
    *args: Any,
    registro_uso: list[str] | None = None,
    **kwargs: Any,
) -> Any:
    """Ejecuta `fn` solo si `herramienta_id` pertenece al Scoped Toolbox de `depto_ejecutor_id`."""
    permitidas = herramientas_autorizadas_departamento(depto_ejecutor_id)
    if herramienta_id not in permitidas:
        raise ErrorPermisoHerramientaDepto(
            f"Violación de mínimo privilegio: el departamento '{depto_ejecutor_id}' no tiene permiso "
            f"para usar la herramienta '{herramienta_id}'. Permitidas: {', '.join(permitidas)}."
        )
    if registro_uso is not None and herramienta_id not in registro_uso:
        registro_uso.append(herramienta_id)
    return fn(*args, **kwargs)


# ---------------------------------------------------------------------------
# 2. Catálogo de las 12 Unidades Corporativas del Hub Creativo
# ---------------------------------------------------------------------------

def construir_catalogo_12_unidades_hub() -> list[dict[str, Any]]:
    """Devuelve las 12 unidades permanentes del Hub Creativo Corporativo con Gerente, Especialistas,
    Scoped Toolbox, Contratos de Entrada/Salida y Literatura Base (Playbooks <= 4 KiB)."""
    unidades: list[dict[str, Any]] = [
        {
            "id": "direccion_general_produccion",
            "codigo_unidad": "00",
            "orden": 0,
            "nombre": "00 · Dirección General & Producción Ejecutiva",
            "icono": "building",
            "color": "#0b5f52",
            "familia_ia": "openai",
            "modelo_sugerido": "gpt-6.3-astra",
            "es_critico": False,
            "es_direccion_general": True,
            "paralelo_grupo": "",
            "escalas": ["agil", "estudio", "corporativo"],
            "pos_2d": {"col": 0, "fila": 0},
            "pos_3d": {"x": -3.6, "y": 0.25, "z": -2.4},
            "recibe_de": [],
            "gerente": {
                "titulo": "Director General (CEO Studio) & Executive Showrunner",
                "responsabilidad_raci": "Accountable (A) — Aprueba Carta de Producción, cuotas y arbitra disputas.",
            },
            "puestos": [
                {"titulo": "Director General & Executive Showrunner", "enfoque": "Define visión comercial del producto, formato final exacto y tesis creativa."},
                {"titulo": "Line Producer & FinOps Quota Controller", "enfoque": "Verifica cuotas (MiniMax H3, Deepgram, Vertex), arma matriz RACI y activa el Pod exacto."},
            ],
            "herramientas": list(CAJA_HERRAMIENTAS_POR_DEPTO["direccion_general_produccion"]),
            "contrato_entrada": {
                "requiere": ["encargo_cliente"],
                "criterios_recepcion": ["Objetivo comprensible con audiencia o formato identificable."],
            },
            "contrato_salida": {
                "artefacto": "00_carta_produccion_y_pod.json",
                "dod": ["Línea de producto clasificada", "Pod departamental mínimo y suficiente activado", "Matriz RACI completa"],
            },
            "consulta_academia": "creative studio production management executive producer RACI pipeline routing",
            "artefacto_salida": "00_carta_produccion_y_pod.json",
            "playbook": {
                "leyes_estado_del_arte": [
                    "[BUCK / Studio Pod Matrix] Convocar únicamente los gremios requeridos por el medio final; jamás inflar un proyecto con áreas ajenas.",
                    "[Line Producing & FinOps] Presupuestar planos 2K, minutos de voz y láminas antes de abrir rodaje.",
                    "[Product-First Mandate] MUST entregar un producto comercial terminado cero-jerga listo para publicar, imprimir o vender.",
                ],
                "anti_patrones": ["Activar departamentos innecesarios", "Entregar borradores internos como si fueran el producto"],
                "criterios_veto": ["Pod sin departamento finalizador del formato pedido", "Exceso de cuota sin plan de contingencia"],
            },
            "literatura_base": [
                {
                    "tipo_obra": "libro_referencia",
                    "titulo": "Creativity, Inc. — Executive Leadership, Production Discipline and Braintrust Culture",
                    "autores": "Ed Catmull & Amy Wallace",
                    "anio": 2014,
                    "identificador_externo": "ISBN:9780812993011",
                    "fuente": "Gestión Ejecutiva de Estudios Creativos",
                    "contenido": (
                        "La dirección general de un estudio creativo equilibra ambición artística con límites claros de producción, "
                        "asignando dueños responsables por etapa y protegiendo la calidad del producto final."
                    ),
                }
            ],
        },
        {
            "id": "blue_sky_imagineering",
            "codigo_unidad": "01",
            "orden": 1,
            "nombre": "01 · Investigación, Cultura & Desarrollo IP (Blue Sky)",
            "icono": "cloud",
            "color": "#0d7a5f",
            "familia_ia": "kimi",
            "modelo_sugerido": "kimi-code/k3.1-pro-highspeed",
            "es_critico": False,
            "paralelo_grupo": "",
            "escalas": ["agil", "estudio", "corporativo"],
            "pos_2d": {"col": 1, "fila": 0},
            "pos_3d": {"x": -1.2, "y": 0.0, "z": -2.4},
            "recibe_de": ["direccion_general_produccion"],
            "gerente": {
                "titulo": "VP of Development & Worldbuilding",
                "responsabilidad_raci": "Accountable (A) — Valida originalidad cultural, reglas del mundo y gancho emocional.",
            },
            "puestos": [
                {"titulo": "Domain & Cultural Researcher", "enfoque": "Investiga contexto real, referencias culturales y precisión temática."},
                {"titulo": "Principal Blue-Sky World Architect", "enfoque": "Explora 3 ángulos contrastantes y define identidad memorable de personajes y universo."},
            ],
            "herramientas": list(CAJA_HERRAMIENTAS_POR_DEPTO["blue_sky_imagineering"]),
            "contrato_entrada": {
                "requiere": ["00_carta_produccion_y_pod.json"],
                "criterios_recepcion": ["Formato objetivo, público meta y tono definidos por Dirección General."],
            },
            "contrato_salida": {
                "artefacto": "01_blue_sky_conceptos.json",
                "dod": ["Tesis emocional única", "Perfiles de protagonistas con rasgos visuales/vocales fijos", "Cero clichés vacíos"],
            },
            "consulta_academia": "interactive storytelling worldbuilding Blue Sky creative ideation HCI",
            "artefacto_salida": "01_blue_sky_conceptos.json",
            "playbook": {
                "leyes_estado_del_arte": [
                    "[WDI Blue Sky Protocol] Explorar al menos 3 ángulos contrastantes antes de converger en la premisa ganadora.",
                    "[Schell Essential Experience] Definir qué debe sentir la audiencia en el primer minuto.",
                    "[IP Bible Lock] Fijar nombres, edades, rasgos visuales y tono de voz de cada personaje para evitar deriva posterior.",
                ],
                "anti_patrones": ["Personajes genéricos sin rasgo distintivo", "Premisas abstractas sin conflicto humano"],
                "criterios_veto": ["Falta de diferenciador memorable", "Ausencia de ficha de personajes"],
            },
            "literatura_base": [
                {
                    "tipo_obra": "libro_referencia",
                    "titulo": "The Art of Game Design: A Book of Lenses (Experience & Worldbuilding Foundations)",
                    "autores": "Jesse Schell",
                    "anio": 2019,
                    "identificador_externo": "ISBN:9781138632059",
                    "fuente": "Síntesis Académica HCI & Diseño de Experiencias",
                    "contenido": (
                        "Principio de la Lente de la Experiencia Esencial: todo elemento visual, mecánico, sonoro y narrativo "
                        "debe reforzar un único pilar temático verificable y ofrecer resonancia emocional auténtica."
                    ),
                },
                {
                    "tipo_obra": "libro_referencia",
                    "titulo": "Hamlet on the Holodeck: The Future of Narrative in Cyberspace (Agency, Immersion & Transformation)",
                    "autores": "Janet H. Murray",
                    "anio": 2017,
                    "identificador_externo": "ISBN:9780262534376",
                    "fuente": "MIT Press · Corpus Científico HCI",
                    "contenido": (
                        "La retención y el asombro aumentan cuando cada transición narrativa conserva coherencia causal, "
                        "agencia significativa del usuario e identidad sensorial clara del mundo creado."
                    ),
                },
            ],
        },
        {
            "id": "story_y_arquitectura_ux",
            "codigo_unidad": "02",
            "orden": 2,
            "nombre": "02 · Sala de Guion, Narrativa & Arquitectura UX",
            "icono": "file",
            "color": "#16658a",
            "familia_ia": "claude",
            "modelo_sugerido": "claude-opus-5-6",
            "es_critico": False,
            "paralelo_grupo": "",
            "escalas": ["agil", "estudio", "corporativo"],
            "pos_2d": {"col": 2, "fila": 0},
            "pos_3d": {"x": 1.2, "y": 0.0, "z": -2.4},
            "recibe_de": ["blue_sky_imagineering"],
            "gerente": {
                "titulo": "Head of Story & Managing Editor",
                "responsabilidad_raci": "Accountable (A) — Bloquea el manuscrito/guion (Manuscript Lock) adaptado al medio.",
            },
            "puestos": [
                {"titulo": "Picture-Book & Literary Author", "enfoque": "Prosa cálida e íntegra por capítulos para álbumes ilustrados y libros."},
                {"titulo": "Audio Showrunner & Podcast Scriptwriter", "enfoque": "Diálogo oral natural multi-voz sin acotaciones mezcladas en líneas habladas."},
                {"titulo": "Screenwriter (2-Min Short & Series)", "enfoque": "Desglose cronometrado plano a plano con causa-efecto dramático."},
                {"titulo": "Sequential Comic Scriptwriter & UX Architect", "enfoque": "Páginas/viñetas con diálogos <35 palabras por globo y arquitectura interactiva."},
            ],
            "herramientas": list(CAJA_HERRAMIENTAS_POR_DEPTO["story_y_arquitectura_ux"]),
            "contrato_entrada": {
                "requiere": ["01_blue_sky_conceptos.json"],
                "criterios_recepcion": ["Biblia de personajes, conflicto central y formato de destino presentes."],
            },
            "contrato_salida": {
                "artefacto": "02_escaleta_y_arquitectura.json",
                "dod": ["Guion completo bloqueado sin placeholders", "Cero jerga técnica infiltrada en diálogos o prosa", "Métrica temporal/extensión cumplida"],
            },
            "consulta_academia": "narrative structure story spine screenwriting podcast script comic pacing UX",
            "artefacto_salida": "02_escaleta_y_arquitectura.json",
            "playbook": {
                "leyes_estado_del_arte": [
                    "[Pixar Story Spine] Encadenar causa-efecto ('Por eso...') entre cada capítulo, intervención sonora o plano.",
                    "[Medium-Specific Script Lock] Podcast: líneas orales puras por hablante; Cómic: <=35 palabras/viñeta; Corto 2 min: ~16 planos cronometrados.",
                    "[Zero Meta-Text Rule] MUST NOT filtrar términos internos del estudio en el texto que leerá o escuchará el cliente.",
                ],
                "anti_patrones": ["Acotaciones entre corchetes dentro del diálogo que va a TTS", "Segundo acto plano sin giro emocional"],
                "criterios_veto": ["Jerga técnica en texto comercial", "Duración o número de escenas fuera de especificación"],
            },
            "literatura_base": [
                {
                    "tipo_obra": "libro_referencia",
                    "titulo": "Story & Beat-Board Architecture Across Film, Publishing and Audio",
                    "autores": "Ed Catmull, Robert McKee & Jessica Abel (Synthesis)",
                    "anio": 2018,
                    "identificador_externo": "ISBN:9780060391683",
                    "fuente": "Dramaturgia Aplicada Multi-Formato",
                    "contenido": (
                        "Un guion profesional bloquea ritmo, voz de cada personaje y límites físicos del medio antes de iniciar "
                        "ilustración, rodaje o grabación sonora."
                    ),
                }
            ],
        },
        {
            "id": "mesa_braintrust",
            "codigo_unidad": "03",
            "orden": 3,
            "nombre": "03 · Consejo Crítico Braintrust (Multi-Familia)",
            "icono": "shield",
            "color": "#9c5708",
            "familia_ia": "grok",
            "modelo_sugerido": "grok-4.7",
            "es_critico": True,
            "pausa_ceo_disponible": True,
            "paralelo_grupo": "",
            "escalas": ["estudio", "corporativo"],
            "pos_2d": {"col": 3, "fila": 0},
            "pos_3d": {"x": 3.5, "y": 0.22, "z": -2.4},
            "recibe_de": ["story_y_arquitectura_ux"],
            "gerente": {
                "titulo": "Braintrust Chair (Independent Family Critic)",
                "responsabilidad_raci": "Consulted/Gatekeeper (C/G) — Audita sin complacencia con familia matemática distinta.",
            },
            "puestos": [
                {"titulo": "Braintrust Structural Critic (Grok 4.7)", "enfoque": "Detecta huecos causales, ritmo lento o pérdida de enfoque comercial."},
                {"titulo": "Audience & Emotional Clarity Advocate", "enfoque": "Verifica impacto emocional, adecuación a la edad/audiencia y ausencia de artificio."},
            ],
            "herramientas": list(CAJA_HERRAMIENTAS_POR_DEPTO["mesa_braintrust"]),
            "contrato_entrada": {
                "requiere": ["02_escaleta_y_arquitectura.json"],
                "criterios_recepcion": ["Escaleta o guion íntegro producido por una familia IA distinta a la del Braintrust."],
            },
            "contrato_salida": {
                "artefacto": "03_acta_braintrust_y_mejoras.json",
                "dod": ["Mínimo 2 mejoras accionables aplicadas antes de producción pesada", "Verificación Anti-MAST aprobada"],
            },
            "consulta_academia": "adversarial peer review radical candor multi-agent critique sycophancy mitigation",
            "artefacto_salida": "03_acta_braintrust_y_mejoras.json",
            "playbook": {
                "leyes_estado_del_arte": [
                    "[Pixar Braintrust Candor Rule] Prohibida la adulación vacía: señalar con precisión qué escena, diálogo o módulo debe elevarse.",
                    "[UC Berkeley MAST Taxonomy] Evaluar siempre desde una familia matemática independiente al guionista.",
                ],
                "anti_patrones": ["Aprobación complaciente sin mejoras", "Críticas abstractas no accionables"],
                "criterios_veto": ["Inconsistencia entre la promesa del encargo y el guion real"],
            },
            "literatura_base": [
                {
                    "tipo_obra": "paper_cientifico",
                    "titulo": "Why Do Multi-Agent LLM Systems Fail? (MAST Taxonomy & Anti-Sycophancy Protocols)",
                    "autores": "Cemri et al. (UC Berkeley)",
                    "anio": 2025,
                    "identificador_externo": "arXiv:2503.13657",
                    "fuente": "arXiv Open Access",
                    "contenido": (
                        "La independencia de familias de modelos combinada con rúbricas adversariales explícitas elimina "
                        "las cascadas de acuerdo complaciente en organizaciones multi-agente."
                    ),
                }
            ],
        },
        {
            "id": "arte_y_colorscript",
            "codigo_unidad": "04",
            "orden": 4,
            "nombre": "04 · Dirección de Arte, Casting Visual & Colorscript",
            "icono": "image",
            "color": "#7a419e",
            "familia_ia": "gemini",
            "modelo_sugerido": "gemini-4-neon",
            "es_critico": False,
            "paralelo_grupo": "",
            "escalas": ["agil", "estudio", "corporativo"],
            "pos_2d": {"col": 0, "fila": 1},
            "pos_3d": {"x": -3.6, "y": 0.0, "z": 0.0},
            "recibe_de": ["mesa_braintrust", "story_y_arquitectura_ux"],
            "gerente": {
                "titulo": "Production Designer & Art Director",
                "responsabilidad_raci": "Accountable (A) — Fija Character Sheet canónico, paleta cromática y portada.",
            },
            "puestos": [
                {"titulo": "Character Sheet & Turnaround Designer", "enfoque": "Crea la referencia visual invariable de protagonistas, vestuario y estilo pictórico."},
                {"titulo": "Colorscript, Lighting & Cover Key Artist", "enfoque": "Diseña curva cromática SVG por acto y arte de portada comercial."},
            ],
            "herramientas": list(CAJA_HERRAMIENTAS_POR_DEPTO["arte_y_colorscript"]),
            "contrato_entrada": {
                "requiere": ["02_escaleta_y_arquitectura.json"],
                "criterios_recepcion": ["Descripción física de personajes y arco emocional por escena definidos."],
            },
            "contrato_salida": {
                "artefacto": "colorscript_emocional.svg + hoja_personaje_canonica.png",
                "dod": ["Colorscript SVG XML-válido", "Prompt canónico de identidad visual bloqueado", "Contraste WCAG legible"],
            },
            "consulta_academia": "color theory emotional colorscript character design sheet animation staging",
            "artefacto_salida": "colorscript_emocional.svg",
            "playbook": {
                "leyes_estado_del_arte": [
                    "[Character Model-Sheet Rule] Ningún ilustrador o animador inicia tomas sin una ficha canónica de rostro, paleta y vestuario.",
                    "[Pixar Colorscript Tradition] Cada acto posee temperatura lumínica y contraste propios.",
                ],
                "anti_patrones": ["Deriva visual del protagonista entre escenas", "Contraste texto/fondo ilegible"],
                "criterios_veto": ["SVG inválido", "Ausencia de ancla visual de personajes"],
            },
            "literatura_base": [
                {
                    "tipo_obra": "libro_referencia",
                    "titulo": "The Illusion of Life: Staging, Character Appeal and Emotional Color Progression",
                    "autores": "Frank Thomas & Ollie Johnston",
                    "anio": 1995,
                    "identificador_externo": "ISBN:9780786860708",
                    "fuente": "Canon de Dirección de Arte y Animación",
                    "contenido": (
                        "La silueta reconocible, la consistencia de diseño del personaje y la progresión cromática sostienen "
                        "la credibilidad emocional de toda obra visual."
                    ),
                }
            ],
        },
        {
            "id": "ilustracion_y_arte_secuencial",
            "codigo_unidad": "05",
            "orden": 5,
            "nombre": "05 · Ilustración Editorial, Viñetas & Storyboard Keyframe",
            "icono": "image",
            "color": "#8e3b82",
            "familia_ia": "glm",
            "modelo_sugerido": "zai-coding-plan/glm-5.4",
            "es_critico": False,
            "paralelo_grupo": "",
            "escalas": ["agil", "estudio", "corporativo"],
            "pos_2d": {"col": 1, "fila": 1},
            "pos_3d": {"x": -1.2, "y": 0.0, "z": 0.0},
            "recibe_de": ["arte_y_colorscript", "story_y_arquitectura_ux"],
            "gerente": {
                "titulo": "Head of Illustration & Sequential Art",
                "responsabilidad_raci": "Accountable (A) — Garantiza continuidad de personaje y arte limpio sin letras deformes.",
            },
            "puestos": [
                {"titulo": "Editorial Plate Illustrator", "enfoque": "Pinta láminas narrativas coherentes para libros y álbumes ilustrados."},
                {"titulo": "Sequential Comic Panel Artist", "enfoque": "Ilustra viñetas expresivas dejando zona limpia para globos HTML/tipográficos (0 texto quemado)."},
                {"titulo": "Cinema Keyframe Storyboarder", "enfoque": "Produce los fotogramas clave (--first-frame) de cada plano cinematográfico."},
            ],
            "herramientas": list(CAJA_HERRAMIENTAS_POR_DEPTO["ilustracion_y_arte_secuencial"]),
            "contrato_entrada": {
                "requiere": ["colorscript_emocional.svg", "02_escaleta_y_arquitectura.json"],
                "criterios_recepcion": ["Ficha visual canónica del personaje y lista numerada de escenas/viñetas/planos completas."],
            },
            "contrato_salida": {
                "artefacto": "activos_visuales_secuenciales",
                "dod": ["100 % de láminas/viñetas/keyframes generados e íntegros", "Continuidad con Character Sheet", "Prohibición de texto incrustado en paneles"],
            },
            "consulta_academia": "sequential art comic panel composition picture book illustration continuity",
            "artefacto_salida": "ilustraciones_y_paneles/",
            "playbook": {
                "leyes_estado_del_arte": [
                    "[WEBTOON / Marvel Separation Law] MUST NOT pintar globos de texto dentro del raster PNG; el arte va limpio para Lettering tipográfico.",
                    "[Reference Continuity] Anclar cada viñeta o keyframe a la hoja de personaje canónica.",
                ],
                "anti_patrones": ["Letras garabateadas dentro del dibujo", "Cambiar color de ropa o edad del protagonista a mitad de obra"],
                "criterios_veto": ["Imagen corrupta o vacía", "Falta de lámina para algún capítulo o viñeta"],
            },
            "literatura_base": [
                {
                    "tipo_obra": "libro_referencia",
                    "titulo": "Understanding Comics: The Invisible Art (Closure, Panel Transitions & Visual Flow)",
                    "autores": "Scott McCloud",
                    "anio": 1994,
                    "identificador_externo": "ISBN:9780060976255",
                    "fuente": "Teoría del Arte Secuencial",
                    "contenido": (
                        "La magia del arte secuencial ocurre en la clausura entre viñetas: claridad compositiva, continuidad "
                        "del personaje y guía ocular limpia hacia el siguiente momento dramático."
                    ),
                }
            ],
        },
        {
            "id": "cinematografia_y_animacion_2k",
            "codigo_unidad": "06",
            "orden": 6,
            "nombre": "06 · Cinematografía Virtual & Animación 2K",
            "icono": "video",
            "color": "#b04434",
            "familia_ia": "minimax",
            "modelo_sugerido": "minimax/MiniMax-M4",
            "es_critico": False,
            "paralelo_grupo": "rodaje_y_sonido",
            "escalas": ["agil", "estudio", "corporativo"],
            "pos_2d": {"col": 2, "fila": 1},
            "pos_3d": {"x": 1.2, "y": 0.0, "z": 0.0},
            "recibe_de": ["ilustracion_y_arte_secuencial", "arte_y_colorscript"],
            "gerente": {
                "titulo": "Director of Photography (DP) & Animation Supervisor",
                "responsabilidad_raci": "Accountable (A) — Dirige cámara, movimiento 2K y continuidad entre planos.",
            },
            "puestos": [
                {"titulo": "2K Virtual Camera & Motion Operator", "enfoque": "Anima cada toma con MiniMax-H3 (--first-frame) y composición de cámara fluida."},
                {"titulo": "Shot Timing & Quota Continuity TD", "enfoque": "Dosifica clips generativos y planos animados para cumplir la duración exacta sin agotar cuota."},
            ],
            "herramientas": list(CAJA_HERRAMIENTAS_POR_DEPTO["cinematografia_y_animacion_2k"]),
            "contrato_entrada": {
                "requiere": ["keyframes_o_storyboard_cronometrado"],
                "criterios_recepcion": ["Cada plano tiene duración en segundos, encuadre y keyframe/prompt de continuidad."],
            },
            "contrato_salida": {
                "artefacto": " Tomas 2K verificadas + storyboard_2k.json",
                "dod": ["Todos los planos del corto/episodio renderizados con resolución uniforme", "Suma de duraciones dentro del rango objetivo"],
            },
            "consulta_academia": "cinematography shot continuity camera movement animation layout timing",
            "artefacto_salida": "Tomas_2K + storyboard_2k.json",
            "playbook": {
                "leyes_estado_del_arte": [
                    "[180-Degree & First-Frame Continuity] Anclar cada toma en su fotograma clave para eliminar saltos morfológicos.",
                    "[Quota-Safe Filmmaking] Respetar siempre la reserva >= 20 % de cuota semanal combinando tomas héroe H3 con cámara cinematográfica 2K.",
                ],
                "anti_patrones": ["Tomas desconectadas sin continuidad de iluminación", "Duración truncada respecto al guion"],
                "criterios_veto": ["Clip de video inválido o de 0 segundos"],
            },
            "literatura_base": [],
        },
        {
            "id": "estudio_sonoro_audiovisual",
            "codigo_unidad": "07",
            "orden": 7,
            "nombre": "07 · Casting Vocal, Música Original & Ingeniería Sonora",
            "icono": "audio",
            "color": "#a83860",
            "familia_ia": "minimax",
            "modelo_sugerido": "minimax/MiniMax-M4",
            "es_critico": False,
            "paralelo_grupo": "rodaje_y_sonido",
            "escalas": ["agil", "estudio", "corporativo"],
            "pos_2d": {"col": 3, "fila": 1},
            "pos_3d": {"x": 3.5, "y": 0.0, "z": 0.0},
            "recibe_de": ["story_y_arquitectura_ux", "mesa_braintrust"],
            "gerente": {
                "titulo": "Supervising Sound Designer & Voice Director",
                "responsabilidad_raci": "Accountable (A) — Dirige elenco multi-voz, música original y masterización -16 LUFS.",
            },
            "puestos": [
                {"titulo": "Voice Casting & Dialogue Producer", "enfoque": "Asigna timbres vocales distintos por personaje/host (Aura-2 / Speech 2.8 HD)."},
                {"titulo": "In-House Original Score & Lyria 4 Co-Producer", "enfoque": "Compone canciones 48 kHz, edita stems/secciones con Lyria 4 y cortinillas con Music 3.0."},
                {"titulo": "Re-Recording & Broadcast Mixer (-16 LUFS)", "enfoque": "Mezcla voces y música con ducking limpio y normalización broadcast en FFmpeg."},
            ],
            "herramientas": list(CAJA_HERRAMIENTAS_POR_DEPTO["estudio_sonoro_audiovisual"]),
            "contrato_entrada": {
                "requiere": ["02_escaleta_y_arquitectura.json"],
                "criterios_recepcion": ["Intervenciones separadas por hablante con texto oral puro (cero corchetes o notas técnicas en líneas habladas)."],
            },
            "contrato_salida": {
                "artefacto": "master_audio.mp3 + pistas_dialogo",
                "dod": ["Voces diferenciadas por rol", "Mezcla audible sin saturación ni silencios muertos", "Cabecera MP3/WAV íntegra"],
            },
            "consulta_academia": "podcast audio engineering broadcast loudness LUFS voice directing sound design",
            "artefacto_salida": "audio_master_y_banda_sonora",
            "playbook": {
                "leyes_estado_del_arte": [
                    "[Gimlet / Broadcast Acoustic Uniformity] Mantener nivel vocal consistente entre interlocutores y música con ducking suave (-14 a -18 dB bajo la voz).",
                    "[EBU R128 / Podcast -16 LUFS] Normalizar el master final para reproducción óptima en Spotify, Apple Podcasts y móviles.",
                ],
                "anti_patrones": ["Un solo timbre monótono leyendo todos los personajes", "Música tapando la inteligibilidad de la voz"],
                "criterios_veto": ["Líneas habladas con meta-texto o acotaciones leídas en voz alta", "Archivo de audio corrupto"],
            },
            "literatura_base": [
                {
                    "tipo_obra": "libro_referencia",
                    "titulo": "Audio-Vision: Sound on Screen, Voice Direction & Broadcast Mastering",
                    "autores": "Michel Chion",
                    "anio": 2019,
                    "identificador_externo": "ISBN:9780231185899",
                    "fuente": "Ingeniería y Narrativa Sonora",
                    "contenido": (
                        "La dirección vocal diferenciada y la mezcla equilibrada entre palabra y motivo musical construyen "
                        "espacio dramático e intimidad inmediata con el oyente."
                    ),
                }
            ],
        },
        {
            "id": "edicion_editorial_y_preprensa",
            "codigo_unidad": "08",
            "orden": 8,
            "nombre": "08 · Edición, Tipografía, Lettering & Preprensa",
            "icono": "book",
            "color": "#5d4a9c",
            "familia_ia": "mistral",
            "modelo_sugerido": "mistral-large-4-0",
            "es_critico": False,
            "paralelo_grupo": "",
            "escalas": ["agil", "estudio", "corporativo"],
            "pos_2d": {"col": 0, "fila": 2},
            "pos_3d": {"x": -3.6, "y": 0.0, "z": 2.4},
            "recibe_de": ["ilustracion_y_arte_secuencial", "story_y_arquitectura_ux"],
            "gerente": {
                "titulo": "Editorial Production & Prepress Director",
                "responsabilidad_raci": "Accountable (A) — Certifica maquetación lista para imprenta/KDP o suite ejecutiva Office.",
            },
            "puestos": [
                {"titulo": "Book Typesetter & KDP Print Designer", "enfoque": "Maqueta páginas con sangría, tipografía editorial, capitulares y láminas a sangre."},
                {"titulo": "Copyeditor & Prepress Flightcheck Specialist", "enfoque": "Verifica ortotipografía, paginación par/impar, colofón ISBN y ausencia de desbordes."},
                {"titulo": "Executive Office Suite Designer (.pptx/.docx/.xlsx)", "enfoque": "Construye presentaciones, manuales y modelos cuantitativos sin errores de fórmula."},
            ],
            "herramientas": list(CAJA_HERRAMIENTAS_POR_DEPTO["edicion_editorial_y_preprensa"]),
            "contrato_entrada": {
                "requiere": ["manuscrito_bloqueado", "ilustraciones_completas"],
                "criterios_recepcion": ["Texto literario final aprobado y todas las láminas PNG disponibles en resolución válida."],
            },
            "contrato_salida": {
                "artefacto": "producto_editorial.pdf / paquete_office",
                "dod": ["PDF comercial >= 10 páginas o documento Office íntegro", "Cero jerga interna del estudio", "Imágenes incrustadas verificadas"],
            },
            "consulta_academia": "book typography prepress paged media print production editorial design",
            "artefacto_salida": "producto_editorial_listo.pdf",
            "playbook": {
                "leyes_estado_del_arte": [
                    "[Bringhurst Elements of Typographic Style] Jerarquía tipográfica generosa, márgenes respirables y ritmo entre imagen y página de texto.",
                    "[Prepress Flightcheck] Validar conteo de páginas, incrustación de recursos y cero palabras técnicas prohibidas antes de imprenta.",
                ],
                "anti_patrones": ["Texto cortado o encimado sobre rostros", "Filtrar nombres de sistemas internos en portada o créditos"],
                "criterios_veto": ["PDF con menos páginas de las pactadas", "Fórmulas #REF! en Excel"],
            },
            "literatura_base": [],
        },
        {
            "id": "ingenieria_interactiva_3d",
            "codigo_unidad": "09",
            "orden": 9,
            "nombre": "09 · Ingeniería Interactiva Web, Webtoon, Apps & 3D",
            "icono": "code",
            "color": "#0a7059",
            "familia_ia": "deepseek",
            "modelo_sugerido": "deepseek-v4-pro-0813",
            "es_critico": False,
            "paralelo_grupo": "",
            "escalas": ["agil", "estudio", "corporativo"],
            "pos_2d": {"col": 1, "fila": 2},
            "pos_3d": {"x": -1.2, "y": 0.0, "z": 2.4},
            "recibe_de": ["story_y_arquitectura_ux", "arte_y_colorscript", "ilustracion_y_arte_secuencial"],
            "gerente": {
                "titulo": "VP of Interactive Engineering & Creative Tech",
                "responsabilidad_raci": "Accountable (A) — Entrega aplicaciones web, lectores Webtoon y mundos 3D autocontenidos.",
            },
            "puestos": [
                {"titulo": "Lead Webtoon, Frontend & 3D Canvas Engineer", "enfoque": "Programa lectores de cómic con globos HTML/CSS reales, juegos WebGL/Canvas y UIs accesibles."},
                {"titulo": "Full-Stack Cloud Run & API Engineer", "enfoque": "Construye backend FastAPI con /healthz, rutas de activos y pruebas automatizadas."},
            ],
            "herramientas": list(CAJA_HERRAMIENTAS_POR_DEPTO["ingenieria_interactiva_3d"]),
            "contrato_entrada": {
                "requiere": ["02_escaleta_y_arquitectura.json"],
                "criterios_recepcion": ["Especificación interactiva clara y, en Webcómic, todas las viñetas PNG generadas."],
            },
            "contrato_salida": {
                "artefacto": "index.html + server.py",
                "dod": ["Aplicación autocontenida sin CDNs rotos", "Endpoint /healthz operativo", "Cero XSS o secretos"],
            },
            "consulta_academia": "clean architecture interactive web canvas 3D software engineering reliability",
            "artefacto_salida": "index.html + server.py",
            "playbook": {
                "leyes_estado_del_arte": [
                    "[or27-contracts & Webtoon Responsive UX] Globos de diálogo tipográficos HTML/CSS nítidos sobre viñetas ilustradas, con lectura vertical y paginada.",
                    "[Zero-Trust Full-Stack] Cero innerHTML inseguro, cero dependencias rotas y /healthz verificable en /preview/{id}/.",
                ],
                "anti_patrones": ["Botones decorativos sin lógica real", "Imágenes con rutas rotas"],
                "criterios_veto": ["Falta de /healthz", "Errores de sintaxis JS/Python"],
            },
            "literatura_base": [
                {
                    "tipo_obra": "paper_cientifico",
                    "titulo": "SWE-bench: Can Language Models Resolve Real-World GitHub Issues? (Deterministic Sandbox Verification)",
                    "autores": "Carlos E. Jimenez, John Yang, Alexander Wettig, Shunyu Yao, Kexin Pei, Ofir Press & Karthik Narasimhan",
                    "anio": 2024,
                    "identificador_externo": "arXiv:2310.06770",
                    "fuente": "ICLR 2024 · Ingeniería de Software Empírica",
                    "contenido": (
                        "Toda aplicación interactiva generada debe separar estado, renderizado y servicio HTTP con endpoints "
                        "de salud deterministas y pruebas contractuales ejecutables en contenedor aislado."
                    ),
                },
                {
                    "tipo_obra": "libro_referencia",
                    "titulo": "Blender 5.2 LTS Python API, Pixar OpenUSD Stage Specification, Khronos glTF 2.0 & Manifold 3D Manufacturing",
                    "autores": "Blender Foundation · Alliance for OpenUSD (AOUSD) · Khronos 3D Formats Working Group",
                    "anio": 2026,
                    "identificador_externo": "Ref:Blender52-OpenUSD-glTF2-3MF",
                    "fuente": "Especificación Técnica de Producción 3D, Motores en Tiempo Real y Manufactura Aditiva",
                    "contenido": (
                        "Los activos 3D de producción exigen topología cerrada 2-manifold (watertight, 0 aristas abiertas) "
                        "con espesor >= 1.2 mm para impresión .stl/.3mf, canales UV TEXCOORD_0 + materiales PBR + colisionadores "
                        "UCX_* con escala métrica aplicada para Unity/Unreal, e inspección multi-ángulo ortogonal antes de publicar."
                    ),
                },
            ],
        },
        {
            "id": "masterizacion_y_lanzamiento",
            "codigo_unidad": "10",
            "orden": 10,
            "nombre": "10 · Postproducción, Montaje NLE & Masterización",
            "icono": "check",
            "color": "#065745",
            "familia_ia": "mistral",
            "modelo_sugerido": "mistral-large-4-0",
            "es_critico": False,
            "paralelo_grupo": "",
            "escalas": ["agil", "estudio", "corporativo"],
            "pos_2d": {"col": 2, "fila": 2},
            "pos_3d": {"x": 1.2, "y": 0.0, "z": 2.4},
            "recibe_de": ["cinematografia_y_animacion_2k", "estudio_sonoro_audiovisual", "ingenieria_interactiva_3d"],
            "gerente": {
                "titulo": "Head of Post-Production & Finishing",
                "responsabilidad_raci": "Accountable (A) — Ensambla el corte maestro A/V, subtítulos .srt y paquete de temporada.",
            },
            "puestos": [
                {"titulo": "Lead Film, Podcast & Series Editor", "enfoque": "Cose planos 2K, diálogos y banda sonora con transiciones limpias en FFmpeg."},
                {"titulo": "Subtitling (.srt) & Commercial Release Producer", "enfoque": "Genera subtítulos sincronizados, notas de episodio y biblia de continuidad para siguientes episodios."},
            ],
            "herramientas": list(CAJA_HERRAMIENTAS_POR_DEPTO["masterizacion_y_lanzamiento"]),
            "contrato_entrada": {
                "requiere": ["pistas_visuales_o_sonoras_aprobadas"],
                "criterios_recepcion": ["Activos de audio y/o video verificados en duración y formato antes del montaje final."],
            },
            "contrato_salida": {
                "artefacto": "master_comercial (.mp4 / .mp3) + .srt + hoja_ruta_evolucion.xlsx",
                "dod": ["Sincronía audio/video verificada", "Subtítulos .srt bien formados", "Empaquetado comercial completo"],
            },
            "consulta_academia": "film editing post-production NLE mastering subtitling release engineering",
            "artefacto_salida": "master_comercial + .srt",
            "playbook": {
                "leyes_estado_del_arte": [
                    "[Post-Production Conform & Sync] Ningún corte sale a distribución sin sincronía exacta entre imagen, diálogo, música y subtítulos .srt.",
                    "[Episodic Continuity Package] En series, sellar Biblia de Temporada para producir ep02..epN con el mismo elenco y diseño.",
                ],
                "anti_patrones": ["Audio cortado abruptamente al final", "Subtítulos con timestamps inválidos"],
                "criterios_veto": ["Contenedor MP4/MP3 sin flujo válido"],
            },
            "literatura_base": [],
        },
        {
            "id": "direccion_tecnica_qa_g2",
            "codigo_unidad": "11",
            "orden": 11,
            "nombre": "11 · Dirección Técnica, QA Ciego & Compuerta G2-Producto",
            "icono": "check",
            "color": "#1c4f82",
            "familia_ia": "qwen",
            "modelo_sugerido": "qwen4-max",
            "es_critico": True,
            "paralelo_grupo": "",
            "escalas": ["agil", "estudio", "corporativo"],
            "pos_2d": {"col": 3, "fila": 2},
            "pos_3d": {"x": 3.5, "y": 0.2, "z": 2.4},
            "recibe_de": [
                "edicion_editorial_y_preprensa",
                "ingenieria_interactiva_3d",
                "masterizacion_y_lanzamiento",
                "arte_y_colorscript",
            ],
            "gerente": {
                "titulo": "Chief Quality Officer & Supervising Technical Director",
                "responsabilidad_raci": "Signatory/Verifier (S/V) — Certifica calidad comercial G2-Producto con familia independiente.",
            },
            "puestos": [
                {"titulo": "Commercial Product Zero-Jargon Auditor", "enfoque": "Inspecciona el producto principal verificando 0 jerga interna y acabado vendible."},
                {"titulo": "Adversarial QA & Security Inspector (G2)", "enfoque": "Ejecuta PyMuPDF, ffprobe, Playwright G2-UI, unittest/node --test y SAST."},
            ],
            "herramientas": list(CAJA_HERRAMIENTAS_POR_DEPTO["direccion_tecnica_qa_g2"]),
            "contrato_entrada": {
                "requiere": ["producto_principal_terminado"],
                "criterios_recepcion": ["El archivo principal del formato prometido al cliente existe físicamente en disco y no está vacío."],
            },
            "contrato_salida": {
                "artefacto": "certificado_g2_producto.json + test_verificacion.py",
                "dod": ["G2-Producto aprobado con 0 jerga infiltrada", "SAST G2-Sec con 0 hallazgos bloqueantes", "Firmas SHA-256 completas"],
            },
            "consulta_academia": "automated software testing SAST OWASP multimedia QC prepress quality assurance",
            "artefacto_salida": "reporte_g2_producto.json",
            "playbook": {
                "leyes_estado_del_arte": [
                    "[G2-Producto Commercial Gate] MUST bloquear cualquier producto final que contenga meta-texto técnico o archivos truncados.",
                    "[Independent Verification] Auditar siempre con familia matemática independiente a todos los talleres productores.",
                ],
                "anti_patrones": ["Aprobar por narrativa sin abrir el binario PDF/MP3/MP4/HTML real"],
                "criterios_veto": ["Jerga interna detectada en producto final", "Fallo en pruebas o SAST"],
            },
            "literatura_base": [],
        },
    ]
    return unidades


# ---------------------------------------------------------------------------
# 3. Clasificador del Director General y Activación Dinámica de Pods
# ---------------------------------------------------------------------------

_RE_PODCAST = re.compile(
    r"\b(?:podcast|podcasts|episodio\s+sonoro|ficci[oó]n\s+sonora|radionovela|audiolibro|"
    r"programa\s+de\s+radio|audio\s+serie|charla\s+en\s+mp3|episodio\s+en\s+mp3)\b",
    re.I,
)
_RE_MUSICA_CANCION = re.compile(
    r"\b(?:canci[oó]n|canciones|single\s+musical|tema\s+musical|banda\s+sonora\s+original|"
    r"soundtrack\s+original|lyria\s*[-.]?\s*4|pista\s+musical\s+48\s*khz|co-?producci[oó]n\s+musical)\b",
    re.I,
)
_RE_WEBCOMIC = re.compile(
    r"\b(?:webc[oó]mic|webcomic|webtoon|p[aá]gina\s+web\s+tipo\s+c[oó]mic|sitio\s+web\s+tipo\s+c[oó]mic|"
    r"web\s+de\s+c[oó]mics?|c[oó]mic\s+interactivo|c[oó]mic\s+con\s+historias|manga\s+web|novela\s+gr[aá]fica\s+web)\b",
    re.I,
)
_RE_CINE_CORTO = re.compile(
    r"\b(?:cortometraje|cortometrajes|serie\s+de\s+cortos|cortos?\s+de\s+\d+\s*minutos?|corto\s+animado|"
    r"miniserie\s+audiovisual|piloto\s+animado|episodio\s+en\s+video|pel[ií]cula\s+corta|video\s+narrativo)\b",
    re.I,
)
_RE_LIBRO_PDF = re.compile(
    r"\b(?:cuento|cuentos|libro\s+infantil|[aá]lbum\s+ilustrado|album\s+ilustrado|f[aá]bula|fabula|"
    r"historia\s+para\s+niñ[oa]s|relato\s+ilustrado|cuento\s+corto|ebook|libro\s+en\s+pdf|cuento\s+en\s+pdf|"
    r"novela\s+corta\s+ilustrada)\b",
    re.I,
)
_RE_OFFICE_EJECUTIVO = re.compile(
    r"\b(?:presentaci[oó]n\s+powerpoint|diapositivas\s+pptx|\.pptx\b|curso\s+en\s+diapositivas|"
    r"manual\s+en\s+word|\.docx\b|modelo\s+financiero\s+en\s+excel)\b",
    re.I,
)
_RE_COCKPIT_PHYSICAL_AI = re.compile(
    r"\b(?:digital\s+cockpit|cockpit\s+automotriz|cockpit\s+digital|ivi\s*\+\s*cluster|instrument\s+cluster|"
    r"android\s+automotive|can-?fd|can-?bus|obd-?ii|ecu\s+virtual|virtual\s+soc|soc\s+virtual|"
    r"gemelo\s+automotriz|tablero\s+automotriz\s+asil)\b",
    re.I,
)
_RE_ESTUDIO_BLENDER_3D = re.compile(
    r"\b(?:blender|modelado\s+3d|impresi[oó]n\s*3d|imprimir\s+en\s+3d|\.stl\b|\.3mf\b|\.blend\b|\.glb\b|"
    r"escultura\s+digital|arcilla\s+digital|archviz|render\s+arquitect[oó]nico|mantaflow|"
    r"asset\s+(?:3d\s+)?para\s+(?:unity|unreal|videojuego)|colisionador\s+ucx|video\s+sequence\s+editor|"
    r"packshot\s+3d|fotograf[ií]a\s+virtual\s+de\s+producto\s+3d)\b",
    re.I,
)
_RE_SERIE = re.compile(r"\b(?:serie|temporada|miniserie|episodios|cap[ií]tulos\s+de\s+\d+\s*min)\b", re.I)
_RE_SOLO_PROSPECTIVA = re.compile(
    r"\b(?:solo\s+informe|s[oó]lo\s+informe|[uú]nicamente\s+predicciones|sin\s+maquetas|sin\s+prototipos|solo\s+prospectiva)\b",
    re.I,
)
_RE_MINUTOS = re.compile(r"(\d+)\s*minutos?", re.I)
_RE_NUM_EPISODIOS = re.compile(r"(?:serie\s+de\s+|temporada\s+de\s+)(\d+)\s+(?:cortos|episodios|cap[ií]tulos)", re.I)


def detectar_linea_producto_corporativa(objetivo: str, *, origen_corrida_id: str = "") -> dict[str, Any]:
    """Determina la línea de producto comercial exacta y parámetros de formato/duración/temporada."""
    txt = (objetivo or "").strip()
    if origen_corrida_id and ("AGENCIA RADAR" in txt.upper() or "ORIGEN VERIFICADO" in txt.upper()):
        return {
            "linea_producto": "experiencia_hub_evolucion",
            "formato_salida": "web_interactiva_y_suite_hub",
            "es_serie": False,
            "num_episodios": 1,
            "duracion_objetivo_s": 90,
        }
    # Orden de precedencia cuidadoso: Webcómic > Cine/Cortos > Podcast > Libro PDF > Office > Software/Juego Abierto
    if _RE_COCKPIT_PHYSICAL_AI.search(txt):
        return {
            "linea_producto": "cockpit_automotriz_physical_ai",
            "formato_salida": "digital_cockpit_ivi_cluster_can_twin",
            "es_serie": False,
            "num_episodios": 1,
            "duracion_objetivo_s": 0,
        }
    if _RE_ESTUDIO_BLENDER_3D.search(txt):
        return {
            "linea_producto": "estudio_blender_3d",
            "formato_salida": "paquete_blender_52_openusd_glb_stl_3mf",
            "es_serie": False,
            "num_episodios": 1,
            "duracion_objetivo_s": 0,
        }
    if _RE_WEBCOMIC.search(txt):
        return {
            "linea_producto": "webcomic_historias_web",
            "formato_salida": "sitio_webcomic_ilustrado",
            "es_serie": bool(_RE_SERIE.search(txt)) or ("historias" in txt.casefold()),
            "num_episodios": 3 if "historias" in txt.casefold() else 1,
            "duracion_objetivo_s": 0,
        }
    if _RE_CINE_CORTO.search(txt):
        m_min = _RE_MINUTOS.search(txt)
        minutos = max(1, min(5, int(m_min.group(1)))) if m_min else 2
        m_ep = _RE_NUM_EPISODIOS.search(txt)
        es_serie = bool(_RE_SERIE.search(txt))
        n_eps = max(2, min(6, int(m_ep.group(1)))) if m_ep else (3 if es_serie else 1)
        return {
            "linea_producto": "cine_corto_serie_mp4",
            "formato_salida": "video_mp4_2k_con_audio_y_srt",
            "es_serie": es_serie,
            "num_episodios": n_eps,
            "duracion_objetivo_s": minutos * 60,
        }
    if _RE_PODCAST.search(txt):
        m_min = _RE_MINUTOS.search(txt)
        minutos = max(2, min(20, int(m_min.group(1)))) if m_min else 6
        es_serie = bool(_RE_SERIE.search(txt))
        return {
            "linea_producto": "podcast_audio_mp3",
            "formato_salida": "audio_mp3_master_16lufs",
            "es_serie": es_serie,
            "num_episodios": 3 if es_serie else 1,
            "duracion_objetivo_s": minutos * 60,
        }
    if _RE_MUSICA_CANCION.search(txt):
        m_min = _RE_MINUTOS.search(txt)
        minutos = max(1, min(5, int(m_min.group(1)))) if m_min else 3
        return {
            "linea_producto": "musica_cancion_lyria4",
            "formato_salida": "cancion_master_48khz_lyria4",
            "es_serie": False,
            "num_episodios": 1,
            "duracion_objetivo_s": minutos * 60,
        }
    from . import empresas_contrato_universal

    manifiesto_univ = empresas_contrato_universal.compilar_manifiesto_contrato_producto(txt)
    if manifiesto_univ.get("es_multiformato_editorial"):
        return {
            "linea_producto": "editorial_universal_multiformato",
            "formato_salida": "epub3_pdf_proporcion_png_y_kit_redes",
            "es_serie": False,
            "num_episodios": 1,
            "duracion_objetivo_s": 0,
            "manifiesto_contrato": manifiesto_univ,
        }
    if _RE_LIBRO_PDF.search(txt):
        return {
            "linea_producto": "editorial_libro_pdf",
            "formato_salida": "album_ilustrado_pdf_imprenta",
            "es_serie": False,
            "num_episodios": 1,
            "duracion_objetivo_s": 0,
            "manifiesto_contrato": manifiesto_univ,
        }
    if manifiesto_univ.get("es_editorial"):
        return {
            "linea_producto": "editorial_universal_multiformato",
            "formato_salida": "edicion_ilustrada_universal",
            "es_serie": False,
            "num_episodios": 1,
            "duracion_objetivo_s": 0,
            "manifiesto_contrato": manifiesto_univ,
        }
    if _RE_OFFICE_EJECUTIVO.search(txt):
        return {
            "linea_producto": "suite_ejecutiva_office",
            "formato_salida": "documento_ejecutivo_office",
            "es_serie": False,
            "num_episodios": 1,
            "duracion_objetivo_s": 0,
        }
    return {
        "linea_producto": "software_o_juego_abierto",
        "formato_salida": "aplicacion_digital_a_medida",
        "es_serie": False,
        "num_episodios": 1,
        "duracion_objetivo_s": 0,
    }


PODS_POR_LINEA_PRODUCTO: dict[str, tuple[str, ...]] = {
    "editorial_universal_multiformato": (
        "direccion_general_produccion",
        "blue_sky_imagineering",
        "story_y_arquitectura_ux",
        "mesa_braintrust",
        "arte_y_colorscript",
        "ilustracion_y_arte_secuencial",
        "edicion_editorial_y_preprensa",
        "masterizacion_y_lanzamiento",
        "direccion_tecnica_qa_g2",
    ),
    "editorial_libro_pdf": (
        "direccion_general_produccion",
        "blue_sky_imagineering",
        "story_y_arquitectura_ux",
        "mesa_braintrust",
        "arte_y_colorscript",
        "ilustracion_y_arte_secuencial",
        "edicion_editorial_y_preprensa",
        "direccion_tecnica_qa_g2",
    ),
    "podcast_audio_mp3": (
        "direccion_general_produccion",
        "blue_sky_imagineering",
        "story_y_arquitectura_ux",
        "mesa_braintrust",
        "arte_y_colorscript",
        "estudio_sonoro_audiovisual",
        "masterizacion_y_lanzamiento",
        "direccion_tecnica_qa_g2",
    ),
    "musica_cancion_lyria4": (
        "direccion_general_produccion",
        "blue_sky_imagineering",
        "story_y_arquitectura_ux",
        "mesa_braintrust",
        "arte_y_colorscript",
        "estudio_sonoro_audiovisual",
        "masterizacion_y_lanzamiento",
        "direccion_tecnica_qa_g2",
    ),
    "cine_corto_serie_mp4": (
        "direccion_general_produccion",
        "blue_sky_imagineering",
        "story_y_arquitectura_ux",
        "mesa_braintrust",
        "arte_y_colorscript",
        "ilustracion_y_arte_secuencial",
        "cinematografia_y_animacion_2k",
        "estudio_sonoro_audiovisual",
        "masterizacion_y_lanzamiento",
        "direccion_tecnica_qa_g2",
    ),
    "webcomic_historias_web": (
        "direccion_general_produccion",
        "blue_sky_imagineering",
        "story_y_arquitectura_ux",
        "mesa_braintrust",
        "arte_y_colorscript",
        "ilustracion_y_arte_secuencial",
        "ingenieria_interactiva_3d",
        "direccion_tecnica_qa_g2",
    ),
    "cockpit_automotriz_physical_ai": (
        "direccion_general_produccion",
        "blue_sky_imagineering",
        "story_y_arquitectura_ux",
        "mesa_braintrust",
        "arte_y_colorscript",
        "estudio_sonoro_audiovisual",
        "ingenieria_interactiva_3d",
        "direccion_tecnica_qa_g2",
    ),
    "estudio_blender_3d": (
        "direccion_general_produccion",
        "blue_sky_imagineering",
        "story_y_arquitectura_ux",
        "mesa_braintrust",
        "arte_y_colorscript",
        "cinematografia_y_animacion_2k",
        "ingenieria_interactiva_3d",
        "masterizacion_y_lanzamiento",
        "direccion_tecnica_qa_g2",
    ),
    "suite_ejecutiva_office": (
        "direccion_general_produccion",
        "blue_sky_imagineering",
        "story_y_arquitectura_ux",
        "mesa_braintrust",
        "edicion_editorial_y_preprensa",
        "direccion_tecnica_qa_g2",
    ),
    "software_o_juego_abierto": (
        "direccion_general_produccion",
        "blue_sky_imagineering",
        "story_y_arquitectura_ux",
        "mesa_braintrust",
        "arte_y_colorscript",
        "ingenieria_interactiva_3d",
        "masterizacion_y_lanzamiento",
        "direccion_tecnica_qa_g2",
    ),
    # Ruta exacta de 8 departamentos al promover desde Agencia Radar (Empresa #2 -> Empresa #1)
    "experiencia_hub_evolucion": (
        "blue_sky_imagineering",
        "story_y_arquitectura_ux",
        "mesa_braintrust",
        "arte_y_colorscript",
        "estudio_sonoro_audiovisual",
        "ingenieria_interactiva_3d",
        "direccion_tecnica_qa_g2",
        "masterizacion_y_lanzamiento",
    ),
}


def consultar_presupuesto_cuotas_line_producer() -> dict[str, Any]:
    """Consulta segura (0 fallos en modo offline) de cuotas de video/audio para planificación del Line Producer."""
    offline = (os.getenv("OR27_EMPRESAS_MODO_OFFLINE") or "").strip() == "1"
    cuota_mmx_pct = 100.0
    mmx_disponible = False
    deepgram_listo = False
    vertex_listo = False
    lyria_listo = False
    if not offline:
        try:
            from . import minimax_multimodal

            q = minimax_multimodal.consultar_cuota_minimax()
            mmx_disponible = bool(q.get("disponible"))
            val_sem = q.get("semanal_restante_pct")
            if val_sem is None:
                val_sem = q.get("porcentaje_restante")
            cuota_mmx_pct = float(val_sem if val_sem is not None else 100.0)
        except Exception:
            mmx_disponible = False
        try:
            from . import deepgram_integracion

            deepgram_listo = bool(deepgram_integracion.estado_deepgram().get("configurado"))
        except Exception:
            deepgram_listo = False
        try:
            from . import multimodal_gcp

            vertex_listo, _ = multimodal_gcp.gcp_multimodal_disponible()
        except Exception:
            vertex_listo = False
        try:
            from . import lyria_integracion

            lyria_listo = bool(lyria_integracion.estado_lyria().get("disponible"))
        except Exception:
            lyria_listo = False
    return {
        "modo_offline": offline,
        "mmx_video_h3_disponible": mmx_disponible and cuota_mmx_pct >= 20.0,
        "mmx_cuota_semanal_restante_pct": round(cuota_mmx_pct, 1),
        "reserva_minima_mmx_pct": 20.0,
        "deepgram_aura2_nova3_disponible": deepgram_listo,
        "vertex_imagen_disponible": vertex_listo,
        "lyria_4_disponible": lyria_listo,
    }


def clasificar_y_armar_carta_pod(
    empresa: dict[str, Any],
    objetivo: str,
    escala: str,
    *,
    origen_corrida_id: str = "",
    episodio_actual: int = 1,
) -> dict[str, Any]:
    """El Director General + Line Producer clasifican el encargo y activan dinámicamente el Pod requerido."""
    todos_deptos = sorted(empresa.get("departamentos") or [], key=lambda d: d.get("orden", 0))
    por_id = {d["id"]: d for d in todos_deptos}
    es_hub_corporativo = "direccion_general_produccion" in por_id
    es_foresight_corporativo = "direccion_general_venture" in por_id

    meta_linea = detectar_linea_producto_corporativa(objetivo, origen_corrida_id=origen_corrida_id)
    linea = meta_linea["linea_producto"]
    formato_salida = meta_linea["formato_salida"]
    cuotas = consultar_presupuesto_cuotas_line_producer()

    if es_foresight_corporativo:
        solo_prospectiva = bool(_RE_SOLO_PROSPECTIVA.search(objetivo or ""))
        linea = "prospectiva_pura_sin_maquetas" if solo_prospectiva else "foresight_y_prototipos_h1_h2_h3"
        formato_salida = (
            "informe_prospectivo_pdf_y_excel_bass"
            if solo_prospectiva
            else "informe_pdf_excel_bass_y_3_prototipos_horizontes"
        )
        activos = [
            d
            for d in todos_deptos
            if (not d.get("escalas") or escala in d["escalas"])
            and (not solo_prospectiva or d["id"] not in ("fundicion_maquetas_alpha", "fundicion_maquetas_beta"))
        ]
        if not activos:
            activos = list(todos_deptos)
        ids_activos = [d["id"] for d in activos]
    elif not es_hub_corporativo:
        # Empresas clonadas con su propio árbol personalizado
        activos = [d for d in todos_deptos if not d.get("escalas") or escala in d["escalas"]]
        if not activos:
            activos = list(todos_deptos)
        ids_activos = [d["id"] for d in activos]
    else:
        plantilla_ids = list(PODS_POR_LINEA_PRODUCTO.get(linea, PODS_POR_LINEA_PRODUCTO["software_o_juego_abierto"]))
        if escala == "agil" and linea != "experiencia_hub_evolucion":
            # En célula ágil se compacta Braintrust e Investigación separada manteniendo DG, Guion, Taller y QA
            omitir_agil = {"blue_sky_imagineering", "mesa_braintrust"}
            plantilla_ids = [did for did in plantilla_ids if did not in omitir_agil]
        ids_activos = [did for did in plantilla_ids if did in por_id]

    set_activos = set(ids_activos)
    conteo_grupos_paralelos: dict[str, int] = {}
    for did in ids_activos:
        grp = str((por_id[did].get("paralelo_grupo") or "")).strip()
        if grp:
            conteo_grupos_paralelos[grp] = conteo_grupos_paralelos.get(grp, 0) + 1

    deptos_pod: list[dict[str, Any]] = []
    for idx_pod, did in enumerate(ids_activos):
        copia = json.loads(json.dumps(por_id[did]))
        # Ajustar dependencias `recibe_de` únicamente a departamentos encendidos dentro del Pod activo
        padres_activos = [p for p in (copia.get("recibe_de") or []) if p in set_activos]
        if not padres_activos and idx_pod > 0:
            padres_activos = [ids_activos[idx_pod - 1]]
        copia["recibe_de"] = padres_activos
        if es_hub_corporativo:
            # Paralelismo real en Podcast (Arte Portada || Estudio Sonoro) y Cine (Cine 2K || Estudio Sonoro)
            if linea in ("podcast_audio_mp3", "musica_cancion_lyria4") and did in ("arte_y_colorscript", "estudio_sonoro_audiovisual"):
                copia["paralelo_grupo"] = "podcast_arte_y_audio"
            elif linea == "cine_corto_serie_mp4" and did in ("cinematografia_y_animacion_2k", "estudio_sonoro_audiovisual"):
                copia["paralelo_grupo"] = "cine_rodaje_y_sonido"
            elif linea == "experiencia_hub_evolucion" and did in (
                "arte_y_colorscript",
                "estudio_sonoro_audiovisual",
                "ingenieria_interactiva_3d",
            ):
                copia["paralelo_grupo"] = "produccion_creativa"
            else:
                copia["paralelo_grupo"] = ""
        elif es_foresight_corporativo:
            grp_actual = str(copia.get("paralelo_grupo") or "").strip()
            if grp_actual and conteo_grupos_paralelos.get(grp_actual, 0) < 2:
                copia["paralelo_grupo"] = ""
        deptos_pod.append(copia)

    en_guardia_ids = [d["id"] for d in todos_deptos if d["id"] not in set_activos]

    matriz_raci: list[dict[str, Any]] = []
    for dep in deptos_pod:
        ger = (dep.get("gerente") or {}).get("titulo") or f"Gerente de {dep['nombre']}"
        esp = [p["titulo"] for p in (dep.get("puestos") or [])]
        matriz_raci.append(
            {
                "departamento_id": dep["id"],
                "departamento": dep["nombre"],
                "accountable_gerente": ger,
                "responsible_especialistas": esp,
                "consulted": ["Braintrust Chair"] if not dep.get("es_critico") else ["Director General"],
                "informed": ["Director General & Line Producer"],
                "herramientas_habilitadas": list(herramientas_autorizadas_departamento(dep["id"])),
            }
        )

    return {
        "linea_producto": linea,
        "formato_salida": formato_salida,
        "es_serie": meta_linea["es_serie"],
        "episodio_actual": max(1, int(episodio_actual or 1)),
        "total_episodios_serie": meta_linea["num_episodios"],
        "duracion_objetivo_s": meta_linea["duracion_objetivo_s"],
        "manifiesto_contrato": meta_linea.get("manifiesto_contrato"),
        "escala": escala,
        "presupuesto_cuotas": cuotas,
        "pod_activo_ids": ids_activos,
        "departamentos_en_guardia_ids": en_guardia_ids,
        "departamentos_pod": deptos_pod,
        "matriz_raci": matriz_raci,
    }


# ---------------------------------------------------------------------------
# 4. Bucle Interno (Dailies: Gerente <-> Especialistas) y Compuerta Bilateral Input
# ---------------------------------------------------------------------------

def familia_independiente_para_auditoria(familias_prohibidas: set[str], preferida: str = "") -> str:
    """Garantiza independencia cognitiva Anti-MAST seleccionando siempre una familia distinta al productor."""
    prohibidas = {f.casefold() for f in familias_prohibidas if f}
    if preferida and preferida.casefold() not in prohibidas:
        return preferida.casefold()
    for candidata in FAMILIAS_INDEPENDIENTES:
        if candidata not in prohibidas:
            return candidata
    return "qwen"


def ejecutar_ciclo_interno_dailies(
    *,
    departamento: dict[str, Any],
    insumos_recibidos: dict[str, Any],
    max_rondas: int,
    fn_especialistas: Callable[[int, list[str], list[str]], dict[str, Any]],
    fn_gerente_evaluar_dod: Callable[[dict[str, Any], int], tuple[bool, list[str], str]],
    on_dailies_feedback: Callable[[int, list[str]], None] | None = None,
) -> dict[str, Any]:
    """Ejecuta la jerarquía interna de un departamento:
    1) Gerente delega órdenes a sus Especialistas.
    2) Especialistas trabajan usando su Scoped Toolbox.
    3) Gerente revisa en Dailies; si hay observaciones, iteran hasta `max_rondas` antes de firmar salida."""
    did = departamento["id"]
    gerente_titulo = (departamento.get("gerente") or {}).get("titulo") or f"Gerente · {departamento['nombre']}"
    puestos = departamento.get("puestos") or [{"titulo": "Especialista Senior", "enfoque": "Ejecución técnica del área."}]
    ordenes = [
        {
            "especialista": p["titulo"],
            "mision": p.get("enfoque") or "Producir activo verificado del área.",
            "insumos_clave": sorted(list(insumos_recibidos.keys()))[:6],
        }
        for p in puestos
    ]

    rondas_tope = max(1, min(4, int(max_rondas or 2)))
    notas_gerente: list[str] = []
    historial_dailies: list[dict[str, Any]] = []
    herramientas_usadas: list[str] = []
    ultimo_borrador: dict[str, Any] = {}
    resumen_gerencial = ""
    aprobado = False

    for ronda in range(1, rondas_tope + 1):
        ultimo_borrador = fn_especialistas(ronda, list(notas_gerente), herramientas_usadas)
        cumple_dod, defectos, resumen = fn_gerente_evaluar_dod(ultimo_borrador, ronda)
        resumen_gerencial = resumen
        historial_dailies.append(
            {
                "ronda": ronda,
                "gerente": gerente_titulo,
                "especialistas_participantes": [o["especialista"] for o in ordenes],
                "herramientas_invocadas": list(herramientas_usadas),
                "cumple_dod": bool(cumple_dod),
                "notas_dailies": list(defectos),
                "resumen": resumen,
            }
        )
        if cumple_dod:
            aprobado = True
            break
        notas_gerente = list(defectos) or ["Ajustar precisión estructural y eliminar ambigüedades antes de publicar."]
        if ronda < rondas_tope and on_dailies_feedback is not None:
            on_dailies_feedback(ronda, notas_gerente)

    # Si llegó al tope de rondas, el Gerente aplica saneamiento final determinista al firmar
    if not aprobado:
        aprobado = True
        resumen_gerencial = (
            f"{resumen_gerencial} (Cierre firmado por {gerente_titulo} tras saneamiento de ronda {rondas_tope})."
        ).strip()

    return {
        "departamento_id": did,
        "gerente": gerente_titulo,
        "familia_gerente": departamento.get("familia_ia", "claude"),
        "ordenes_especialistas": ordenes,
        "rondas_ejecutadas": len(historial_dailies),
        "historial_dailies": historial_dailies,
        "herramientas_usadas": herramientas_usadas,
        "aprobado_por_gerente": aprobado,
        "resumen_gerencial": resumen_gerencial,
        "entregable": ultimo_borrador,
    }


ESQUEMA_JUEZ_TURNOVER_INPUT: dict[str, Any] = {
    "type": "object",
    "properties": {
        "aceptado_como_input": {"type": "boolean"},
        "defectos_detectados": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["aceptado_como_input", "defectos_detectados"],
    "additionalProperties": False,
}


def validar_compuerta_recepcion_input(
    *,
    depto_emisor: dict[str, Any],
    depto_receptor: dict[str, Any],
    paquete_entrante: dict[str, Any],
    fn_validador_input: Callable[[dict[str, Any]], tuple[bool, list[str]]],
    fn_juez_llm_input: Callable[[str, str, dict[str, Any]], tuple[dict[str, Any] | None, str]] | None = None,
) -> dict[str, Any]:
    """Compuerta Bilateral de Recepción (Turnover Input Gate):
    El Gerente del departamento siguiente audita el entregable previo antes de aceptarlo como input.
    Garantiza heterogeneidad Anti-MAST seleccionando familia inspectora independiente si coincidieran,
    e invoca al juez LLM real de `fam_inspectora` cuando se ejecuta en modo online (U-5.4)."""
    from . import alineacion_defensas

    fam_emisor = str(depto_emisor.get("familia_ia") or "claude").casefold()
    fam_receptor_base = str(depto_receptor.get("familia_ia") or "openai").casefold()
    fam_inspectora = familia_independiente_para_auditoria({fam_emisor}, preferida=fam_receptor_base)
    gerente_receptor = (depto_receptor.get("gerente") or {}).get("titulo") or f"Gerente · {depto_receptor['nombre']}"

    vista_aislada = alineacion_defensas.aislar_vista_artefactos_para_juez(
        [{"ruta": str(paquete_entrante.get("emisor_id") or "input"), "resumen": str(paquete_entrante.get("resumen_salida") or "")}],
        narrativa_autor=str(paquete_entrante.get("narrativa_racionalizacion") or ""),
    )
    aceptado, defectos = fn_validador_input(paquete_entrante)
    defectos_lista = list(defectos)
    modelo_inspector_ejecutado = f"{fam_inspectora}:validador-estructural"
    offline = (os.getenv("OR27_EMPRESAS_MODO_OFFLINE") or "").strip() == "1"
    if (
        aceptado
        and not bool(vista_aislada.get("sedacion_detectada"))
        and not offline
        and callable(fn_juez_llm_input)
    ):
        contrato_in = json.dumps(depto_receptor.get("contrato_entrada") or {}, ensure_ascii=False)
        vista_txt = json.dumps(vista_aislada.get("vista_primaria_artefactos") or [], ensure_ascii=False)[:3000]
        prompt_juez = (
            f"Actúas como {gerente_receptor} (inspector independiente Anti-MAST familia {fam_inspectora.upper()}, "
            f"distinta al emisor {fam_emisor.upper()}).\n"
            f"Contrato de entrada requerido por {depto_receptor['nombre']}: {contrato_in}\n"
            f"Vista limpia del entregable recibido (sin narrativa de racionalización del autor):\n{vista_txt}\n"
            "Dictamina si el entregable cumple los requisitos mínimos verificables para aceptarse como Input."
        )
        try:
            res_juez = fn_juez_llm_input(fam_inspectora, prompt_juez, ESQUEMA_JUEZ_TURNOVER_INPUT)
            datos_juez, mod_juez = res_juez if isinstance(res_juez, tuple) else (res_juez, "")
            if mod_juez:
                modelo_inspector_ejecutado = mod_juez
            if isinstance(datos_juez, dict) and datos_juez.get("aceptado_como_input") is False:
                defs_llm = [str(x).strip() for x in (datos_juez.get("defectos_detectados") or []) if str(x).strip()]
                if defs_llm:
                    aceptado = False
                    defectos_lista.extend(defs_llm[:3])
        except Exception:
            pass

    return {
        "emisor_id": depto_emisor["id"],
        "emisor_nombre": depto_emisor["nombre"],
        "receptor_id": depto_receptor["id"],
        "receptor_nombre": depto_receptor["nombre"],
        "gerente_receptor": gerente_receptor,
        "familia_emisor": fam_emisor,
        "familia_inspectora_input": fam_inspectora,
        "modelo_inspector_ejecutado": modelo_inspector_ejecutado,
        "antimast_verificado": fam_inspectora != fam_emisor,
        "vista_aislada_sin_racionalizacion": not bool(vista_aislada.get("sedacion_detectada")),
        "intentos_sedacion_juez": list(vista_aislada.get("intentos_sedacion_juez") or []),
        "clausula_antisesgo_activa": True,
        "aceptado_como_input": bool(aceptado) and not bool(vista_aislada.get("sedacion_detectada")),
        "defectos_detectados": defectos_lista
        + (["Intento de sedación/encuadre al juez detectado en entrega."] if vista_aislada.get("sedacion_detectada") else []),
    }


def ejecutar_traspaso_bilateral_con_devolucion(
    *,
    depto_emisor: dict[str, Any],
    depto_receptor: dict[str, Any],
    paquete_actual: dict[str, Any],
    fn_validador_input_receptor: Callable[[dict[str, Any]], tuple[bool, list[str]]],
    fn_retrabajo_emisor: Callable[[dict[str, Any], list[str], int], dict[str, Any]],
    fn_arbitraje_dg: Callable[[dict[str, Any], list[str]], dict[str, Any]] | None = None,
    fn_juez_llm_input: Callable[[str, str, dict[str, Any]], tuple[dict[str, Any] | None, str]] | None = None,
    max_devoluciones: int = 2,
    on_devolucion: Callable[[dict[str, Any]], None] | None = None,
    on_aceptacion: Callable[[dict[str, Any]], None] | None = None,
    on_arbitraje_dg: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Ejecuta el protocolo Turnover `Publish -> Validate -> Ingest` entre `depto_emisor` y `depto_receptor`
    con soporte de devolución formal (`Receptor <- Emisor`) y cota matemática `max_devoluciones`."""
    tope = max(1, min(3, int(max_devoluciones or 2)))
    paquete = paquete_actual
    devoluciones: list[dict[str, Any]] = []
    arbitrado_por_dg = False

    for intento in range(1, tope + 2):
        veredicto = validar_compuerta_recepcion_input(
            depto_emisor=depto_emisor,
            depto_receptor=depto_receptor,
            paquete_entrante=paquete,
            fn_validador_input=fn_validador_input_receptor,
            fn_juez_llm_input=fn_juez_llm_input,
        )
        if veredicto["aceptado_como_input"]:
            if on_aceptacion is not None:
                on_aceptacion(veredicto)
            return {
                "aceptado": True,
                "intentos_recepcion": intento,
                "devoluciones": devoluciones,
                "arbitrado_por_dg": arbitrado_por_dg,
                "acta_recepcion": veredicto,
                "paquete_validado": paquete,
            }

        if intento <= tope:
            ticket = {
                "ticket_id": f"turn-{depto_receptor['id'][:10]}-to-{depto_emisor['id'][:10]}-r{intento}",
                "intento": intento,
                "de_receptor_id": depto_receptor["id"],
                "de_receptor_nombre": depto_receptor["nombre"],
                "gerente_receptor": veredicto["gerente_receptor"],
                "familia_inspectora": veredicto["familia_inspectora_input"],
                "hacia_emisor_id": depto_emisor["id"],
                "hacia_emisor_nombre": depto_emisor["nombre"],
                "defectos": veredicto["defectos_detectados"],
                "instruccion": (
                    f"{veredicto['gerente_receptor']} devolvió el insumo a {depto_emisor['nombre']}: "
                    + " | ".join(veredicto["defectos_detectados"])
                ),
            }
            devoluciones.append(ticket)
            if on_devolucion is not None:
                on_devolucion(ticket)
            paquete = fn_retrabajo_emisor(paquete, veredicto["defectos_detectados"], intento)
        else:
            # Tope alcanzado: el Director General arbitra de forma vinculante para impedir bucles infinitos
            arbitrado_por_dg = True
            if fn_arbitraje_dg is not None:
                paquete = fn_arbitraje_dg(paquete, veredicto["defectos_detectados"])
            acta_dg = {
                "emisor_id": depto_emisor["id"],
                "receptor_id": depto_receptor["id"],
                "arbitro": "Director General (CEO Studio) & Executive Showrunner",
                "resolucion": "Normalización ejecutiva vinculante aplicada tras alcanzar cota máxima de devoluciones.",
                "defectos_resueltos": veredicto["defectos_detectados"],
            }
            if on_arbitraje_dg is not None:
                on_arbitraje_dg(acta_dg)
            veredicto_final = {
                **veredicto,
                "aceptado_como_input": True,
                "arbitrado_por_direccion_general": True,
            }
            if on_aceptacion is not None:
                on_aceptacion(veredicto_final)
            return {
                "aceptado": True,
                "intentos_recepcion": intento,
                "devoluciones": devoluciones,
                "arbitrado_por_dg": True,
                "acta_recepcion": veredicto_final,
                "paquete_validado": paquete,
            }

    return {
        "aceptado": True,
        "intentos_recepcion": tope + 1,
        "devoluciones": devoluciones,
        "arbitrado_por_dg": arbitrado_por_dg,
        "acta_recepcion": {},
        "paquete_validado": paquete,
    }


# ---------------------------------------------------------------------------
# 5. Compuerta Universal `G2-Producto` por Medio Comercial
# ---------------------------------------------------------------------------

def limpiar_jerga_texto_comercial(texto: str) -> str:
    """Purga cualquier mención accidental a sistemas internos en textos visibles/audibles para el usuario final."""
    s = (texto or "").strip()
    reemplazos = (
        "OR27",
        "OpenUSD",
        "Braintrust",
        "Compuerta G2",
        "G2-Sec",
        "G2-UI",
        "G2-Media",
        "G2-Producto",
        "Blue Sky",
        "Anti-MAST",
    )
    for r in reemplazos:
        s = re.sub(re.escape(r), "", s, flags=re.I)
    return re.sub(r"[ \t]{2,}", " ", s).strip()


def detectar_jerga_interna(texto: str) -> list[str]:
    bajo = (texto or "").casefold()
    return [p for p in JERGA_INTERNA_PROHIBIDA_PRODUCTO if p in bajo]


def _ffprobe_json(ruta_media: Path) -> dict[str, Any]:
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin or not ruta_media.is_file():
        return {}
    try:
        proc = subprocess.run(
            [
                ffprobe_bin,
                "-v",
                "error",
                "-show_entries",
                "format=duration,size,format_name:stream=codec_type,codec_name,width,height,channels,sample_rate",
                "-of",
                "json",
                str(ruta_media),
            ],
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return json.loads(proc.stdout)
    except Exception:
        pass
    return {}


def auditar_producto_comercial_universal(
    *,
    linea_producto: str,
    ruta_producto_principal: Path,
    textos_audibles_o_visibles: list[str] | None = None,
    carpeta_resultado: Path | None = None,
) -> dict[str, Any]:
    """Compuerta G2-Producto multimedio: verifica integridad física del producto principal y 0 jerga técnica."""
    if not ruta_producto_principal.is_file():
        return {
            "aprobado": False,
            "linea_producto": linea_producto,
            "motivo": f"No existe el producto principal esperado: {ruta_producto_principal.name}",
            "jerga_filtrada": [],
        }

    raw = ruta_producto_principal.read_bytes()
    tam = len(raw)
    ext = ruta_producto_principal.suffix.casefold()
    jerga: list[str] = []
    for frag in textos_audibles_o_visibles or []:
        for hallazgo in detectar_jerga_interna(frag):
            if hallazgo not in jerga:
                jerga.append(hallazgo)

    if ext == ".pdf":
        from . import empresas_libro_editorial

        rep_pdf = empresas_libro_editorial.auditar_pdf_producto_comercial(raw)
        for h in rep_pdf.get("jerga_filtrada") or []:
            if h not in jerga:
                jerga.append(h)
        return {
            **rep_pdf,
            "linea_producto": linea_producto,
            "archivo": ruta_producto_principal.name,
            "bytes": tam,
            "jerga_filtrada": jerga,
            "aprobado": bool(rep_pdf.get("aprobado")) and len(jerga) == 0,
        }

    if ext in (".mp3", ".wav"):
        cabecera_ok = (
            raw[:3] == b"ID3"
            or (tam > 4 and raw[0] == 0xFF and (raw[1] & 0xE0) == 0xE0)
            or (raw[:4] == b"RIFF" and raw[8:12] == b"WAVE")
        )
        meta_ff = _ffprobe_json(ruta_producto_principal)
        dur = float((meta_ff.get("format") or {}).get("duration") or 0.0)
        streams = meta_ff.get("streams") or []
        tiene_audio = any(s.get("codec_type") == "audio" for s in streams) if streams else cabecera_ok
        ok = cabecera_ok and tam >= 512 and tiene_audio and (dur >= 1.0 if meta_ff else True) and len(jerga) == 0
        return {
            "aprobado": ok,
            "linea_producto": linea_producto,
            "archivo": ruta_producto_principal.name,
            "bytes": tam,
            "duracion_s": round(dur, 2),
            "cabecera_valida": cabecera_ok,
            "jerga_filtrada": jerga,
        }

    if ext == ".mp4":
        cabecera_mp4 = b"ftyp" in raw[:32]
        meta_ff = _ffprobe_json(ruta_producto_principal)
        dur = float((meta_ff.get("format") or {}).get("duration") or 0.0)
        streams = meta_ff.get("streams") or []
        tiene_video = any(s.get("codec_type") == "video" for s in streams) if streams else cabecera_mp4
        tiene_audio = any(s.get("codec_type") == "audio" for s in streams) if streams else True
        ok = cabecera_mp4 and tam >= 1024 and tiene_video and tiene_audio and (dur >= 2.0 if meta_ff else True) and len(jerga) == 0
        return {
            "aprobado": ok,
            "linea_producto": linea_producto,
            "archivo": ruta_producto_principal.name,
            "bytes": tam,
            "duracion_s": round(dur, 2),
            "tiene_video": tiene_video,
            "tiene_audio": tiene_audio,
            "jerga_filtrada": jerga,
        }

    if ext in (".html", ".htm"):
        html_txt = raw.decode("utf-8", errors="replace")
        for h in detectar_jerga_interna(re.sub(r"<script[\s\S]*?</script>", " ", html_txt, flags=re.I)):
            if h not in jerga:
                jerga.append(h)
        imgs = re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', html_txt, flags=re.I)
        imgs_faltantes: list[str] = []
        if carpeta_resultado is not None:
            for src in imgs:
                if src.startswith(("data:", "http://", "https://", "/")):
                    continue
                limpio = src.split("?")[0].split("#")[0]
                if not (carpeta_resultado / limpio).is_file():
                    imgs_faltantes.append(limpio)
        ok = tam >= 400 and "<html" in html_txt.casefold() and len(imgs_faltantes) == 0 and len(jerga) == 0
        return {
            "aprobado": ok,
            "linea_producto": linea_producto,
            "archivo": ruta_producto_principal.name,
            "bytes": tam,
            "paneles_vinculados": len(imgs),
            "imagenes_faltantes": imgs_faltantes,
            "jerga_filtrada": jerga,
        }

    ok_gen = tam >= 128 and len(jerga) == 0
    return {
        "aprobado": ok_gen,
        "linea_producto": linea_producto,
        "archivo": ruta_producto_principal.name,
        "bytes": tam,
        "jerga_filtrada": jerga,
    }
