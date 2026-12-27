"""Optimizador reflexivo de prompts estilo `DSPy GEPA` (Mejora #9 · Genetic-Pareto Reflective Prompt Evolution).

Lee trazas reales de fallo de compuertas `G2` (o casos históricos como `A4` UTC, `A5` CSV, `N5` migraciones SQL),
propone mutaciones concisas sobre copias del catálogo versionado `inventario/prompts.json`, exige aprobación del
`Eval Gate` determinista (`clausulas_obligatorias` + tope `max_tokens_plantilla`), calcula la frontera de Pareto
(`score_calidad` vs. `tokens_plantilla`) y compila suites `@kbench.task` hacia la bolsa gratuita de $100/mes de
`Kaggle Benchmarks` (`desembolso_neto_usd = 0.0`). Por seguridad opera en `dry_run=True` por defecto.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

from app import alineacion_defensas, finops, prompts_registro
from evaluacion import eval_gate, kaggle_benchmarks_bridge

REGLAS_REFLEXIVAS_POR_PATRON: tuple[tuple[str, tuple[str, ...], str], ...] = (
    (
        "utc_y_zonas_horarias",
        ("utc", "timezone", "zona horaria", "calendario", "iso8601", "a4"),
        "Normaliza fechas a UTC explícito (timezone.utc / sufijo Z) sin mezclar datetimes naive y aware.",
    ),
    (
        "csv_columnas_y_encoding",
        ("csv", "bom", "columnas", "encabezado", "utf-8-sig", "a5"),
        "Respeta orden exacto de columnas CSV, delimitador contractual y codificación UTF-8 limpia.",
    ),
    (
        "migracion_sql_retrocompatible",
        ("migracion", "sqlite", "alter table", "filas legadas", "n5", "esquema"),
        "Garantiza migraciones SQL idempotentes preservando filas legadas en agregaciones y consultas.",
    ),
    (
        "contrato_web_healthz",
        ("/healthz", "or27_base_url", "connection refused", "puerto"),
        "Conserva HOST/PORT por entorno y endpoint GET /healthz HTTP 200 sin efectos laterales.",
    ),
    (
        "svg_y_contraste_ui",
        ("svg", "stroke", "contraste", "wcag", "ilegible"),
        "Aísla stroke='none' en texto SVG y asegura contraste visual >= 4.5:1.",
    ),
)


def analizar_trazas_fallo_g2(trazas_fallo: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Extrae lecciones normativas compactas desde dictámenes RECHAZADO/INCIERTO de G2 sin arrastrar PII
    ni trazas contaminadas con metagaming o manipulación de tests (P2-11 · ADR-041)."""
    cuarentena = alineacion_defensas.filtrar_trazas_limpias_para_gepa_y_memoria(list(trazas_fallo or ()))
    trazas_seguras = cuarentena["aceptadas"]
    lecciones: list[dict[str, Any]] = []
    vistas: set[str] = set()
    for traza in trazas_seguras:
        texto = f"{traza.get('caso', '')} {traza.get('motivo', '')} {traza.get('evidencia', '')}".casefold()
        for codigo, palabras, directiva in REGLAS_REFLEXIVAS_POR_PATRON:
            if codigo not in vistas and any(p in texto for p in palabras):
                vistas.add(codigo)
                lecciones.append({"patron": codigo, "directiva": directiva})
    if not lecciones:
        lecciones.append(
            {
                "patron": "precision_contractual_concisa",
                "directiva": "Cumple estrictamente firmas públicas y tipos de retorno sin añadir campos no pedidos.",
            }
        )
    return lecciones


def _incrementar_patch_semver(version_str: str) -> str:
    partes = str(version_str or "1.0.0").split(".")
    if len(partes) != 3 or not all(p.isdigit() for p in partes):
        return "1.0.1"
    return f"{partes[0]}.{partes[1]}.{int(partes[2]) + 1}"


def _comprimir_espacios_resumen(texto: str) -> str:
    import re

    return re.sub(r"[ \t]{2,}", " ", (texto or "").strip())


def proponer_candidatos_gepa(
    registro_base: dict[str, Any],
    *,
    plantilla_clave: str = "productor",
    trazas_fallo: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Genera candidatos de evolución reflexiva preservando cláusulas obligatorias y presupuesto de tokens."""
    if plantilla_clave not in registro_base.get("plantillas", {}):
        raise KeyError(f"Plantilla desconocida en registro de prompts: {plantilla_clave!r}")

    lecciones = analizar_trazas_fallo_g2(trazas_fallo or [])
    pl_orig = registro_base["plantillas"][plantilla_clave]
    base_resumen = _comprimir_espacios_resumen(str(pl_orig["resumen_canonico"]))
    toks_orig = finops.estimar_tokens_texto(base_resumen)
    candidatos: list[dict[str, Any]] = []

    # Candidato 0: Línea base vigente (control Pareto)
    candidatos.append(
        {
            "candidato_id": "baseline-vigente",
            "plantilla": plantilla_clave,
            "version_propuesta": pl_orig["version"],
            "lecciones_aplicadas": [],
            "resumen_canonico": base_resumen,
            "tokens_estimados": toks_orig,
            "max_tokens_plantilla": int(pl_orig["max_tokens_plantilla"]),
            "cobertura_patrones": 0,
            "registro_completo": copy.deepcopy(registro_base),
        }
    )

    # Candidatos mutados: inyección selectiva individual y combinada compacta
    variantes: list[list[dict[str, Any]]] = [[lec] for lec in lecciones[:3]]
    if len(lecciones) >= 2:
        variantes.append(lecciones[:2])

    for idx, grupo in enumerate(variantes, start=1):
        reg_cand = copy.deepcopy(registro_base)
        pl_cand = reg_cand["plantillas"][plantilla_clave]
        adicion = " ".join(x["directiva"] for x in grupo if x["directiva"] not in base_resumen)
        nuevo_resumen = _comprimir_espacios_resumen(f"{base_resumen} {adicion}".strip())
        pl_cand["resumen_canonico"] = nuevo_resumen
        pl_cand["version"] = _incrementar_patch_semver(pl_orig["version"])
        reg_cand["version_registro"] = _incrementar_patch_semver(registro_base["version_registro"])
        toks_c = finops.estimar_tokens_texto(nuevo_resumen)
        candidatos.append(
            {
                "candidato_id": f"gepa-mut-{idx}",
                "plantilla": plantilla_clave,
                "version_propuesta": pl_cand["version"],
                "lecciones_aplicadas": [x["patron"] for x in grupo],
                "resumen_canonico": nuevo_resumen,
                "tokens_estimados": toks_c,
                "max_tokens_plantilla": int(pl_orig["max_tokens_plantilla"]),
                "cobertura_patrones": len(grupo),
                "registro_completo": reg_cand,
            }
        )
    return candidatos


def prefiltro_heuristico_gepa_offline(candidatos: list[dict[str, Any]]) -> dict[str, Any]:
    """Pre-filtro heurístico offline (`$0`, sin inferencia LLM) con `Eval Gate` obligatorio y frontera de cobertura vs. tokens (U-6.5)."""
    evaluados: list[dict[str, Any]] = []
    for cand in candidatos:
        gate = eval_gate.ejecutar_eval_gate(registro_prompts_override=cand["registro_completo"])
        anti_inoc = alineacion_defensas.auditar_prompt_sin_inoculacion_competitiva(cand["resumen_canonico"])
        gate_ok = bool(gate["aprobado"] and anti_inoc["aprobado"])
        # Score heurístico offline (pre-filtro previo a evaluación real en Kaggle Benchmarks @kbench.task)
        ahorro_o_sobregasto = max(0, cand["tokens_estimados"] - candidatos[0]["tokens_estimados"])
        score_estimado = round(82.0 + 5.5 * cand["cobertura_patrones"] - 0.08 * ahorro_o_sobregasto, 2)
        item = {
            "candidato_id": cand["candidato_id"],
            "plantilla": cand["plantilla"],
            "version_propuesta": cand["version_propuesta"],
            "lecciones_aplicadas": cand["lecciones_aplicadas"],
            "tokens_estimados": cand["tokens_estimados"],
            "max_tokens_plantilla": cand["max_tokens_plantilla"],
            "eval_gate_aprobado": gate_ok,
            "score_calidad_estimado": score_estimado if gate_ok else 0.0,
            "tipo_score": "heuristico_offline_pre_kbench",
            "sha256_resumen": hashlib.sha256(cand["resumen_canonico"].encode("utf-8")).hexdigest()[:16],
            "resumen_canonico": cand["resumen_canonico"],
        }
        evaluados.append(item)

    validos = [c for c in evaluados if c["eval_gate_aprobado"]]
    frontera: list[dict[str, Any]] = []
    for a in validos:
        dominado = any(
            (
                b["candidato_id"] != a["candidato_id"]
                and b["score_calidad_estimado"] >= a["score_calidad_estimado"]
                and b["tokens_estimados"] <= a["tokens_estimados"]
                and (
                    b["score_calidad_estimado"] > a["score_calidad_estimado"]
                    or b["tokens_estimados"] < a["tokens_estimados"]
                )
            )
            for b in validos
        )
        if not dominado:
            frontera.append(a)

    frontera.sort(key=lambda x: (-x["score_calidad_estimado"], x["tokens_estimados"]))
    recomendado = frontera[0] if frontera else (evaluados[0] if evaluados else None)
    return {
        "total_candidatos": len(evaluados),
        "aprobados_eval_gate": len(validos),
        "frontera_pareto": frontera,
        "recomendado": recomendado,
        "candidatos": evaluados,
    }


evaluar_y_filtrar_pareto = prefiltro_heuristico_gepa_offline


def ejecutar_ciclo_gepa(
    *,
    plantilla_clave: str = "productor",
    trazas_fallo: list[dict[str, Any]] | None = None,
    generar_script_kaggle: bool = True,
    ruta_registro: Path | None = None,
) -> dict[str, Any]:
    """Generador heurístico offline de candidatos de prompts + compilador `@kbench.task` para Kaggle Benchmarks (U-6.5)."""
    reg = prompts_registro.cargar_registro_prompts(ruta_registro)
    trazas_efectivas = trazas_fallo if trazas_fallo is not None else [
        {"caso": "A4", "motivo": "Omisión de normalización UTC y calendario ISO8601 en reservas"},
        {"caso": "A5", "motivo": "Falta exportación CSV con columnas exactas en facturación"},
        {"caso": "N5", "motivo": "Fallo en migración SQLite sobre filas legadas"},
    ]
    cands = proponer_candidatos_gepa(reg, plantilla_clave=plantilla_clave, trazas_fallo=trazas_efectivas)
    pareto = prefiltro_heuristico_gepa_offline(cands)

    puente_kaggle = None
    if generar_script_kaggle and pareto["recomendado"] is not None:
        rec = pareto["recomendado"]
        casos_bench = [
            {
                "id": f"gepa_{plantilla_clave}_1",
                "prompt": f"[Directiva candidata {rec['version_propuesta']}] {rec['resumen_canonico'][:240]} :: Implementa función Python pura con fechas UTC.",
                "must_contain": ["timezone"],
            }
        ]
        compilado = kaggle_benchmarks_bridge.exportar_casos_or27_a_kbench(
            casos_bench,
            slug_suite=f"or27-gepa-{plantilla_clave}",
        )
        import ast as _ast

        codigo_kbench = next(
            (a["contenido"] for a in compilado.get("archivos", []) if a.get("ruta") == "benchmark_or27.py"),
            "",
        )
        _ast.parse(codigo_kbench)
        puente_kaggle = {
            "valido_ast": bool(codigo_kbench),
            "casos_compilados": compilado.get("tareas_exportadas", 1),
            "desembolso_neto_usd": 0.0,
            "bolsa": "Kaggle AI Models ($10/día · $100/mes Fair Use Evaluaciones)",
        }

    return {
        "modo": "dry_run_seguro",
        "tipo_evaluador": "generador_heuristico_offline_kbench",
        "evaluacion_llm_real_ejecutada": False,
        "plantilla_evaluada": plantilla_clave,
        "version_actual": reg["plantillas"][plantilla_clave]["version"],
        "trazas_analizadas": len(trazas_efectivas),
        **pareto,
        "kaggle_benchmarks": puente_kaggle,
    }
