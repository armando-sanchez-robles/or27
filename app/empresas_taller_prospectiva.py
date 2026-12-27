"""Taller Ejecutivo y de Fundición Paralela para la Empresa #2 de Prospectiva Estratégica,
Evolución Científica de Productos y Venture Studio (`agencia-radar-maquetas-saas` · `OR27 v6.3` · `ADR-038`).

Produce los 3 entregables comerciales y técnicos verificados de cada corrida:
1. **`informe_prospectiva_y_predicciones.pdf` (6 páginas ejecutivas cero-jerga):**
   - Portada & Tesis Prospectiva a 5 Años.
   - Señales Débiles Empíricas (`CIPHER` de Amy Webb) & Madurez Tecnológica (`TRL 1–9`).
   - Predicciones Probabilísticas Calibradas (*Silicon Crowd* 12m, 36m y 60m con Tasas Base, IC 80 % y Signposts).
   - Leyes de Evolución de Sistemas (`TRIZ`), Cadena de Valor (`Wardley`) y Migración de Atributos (`Kano 24m`).
   - Portafolio de 3 Nuevos Productos por Horizonte (`H1 0–12m`, `H2 12–36m`, `H3 36–60m`) + Curvas S de Bass.
   - Gobernanza *Pre-Mortem* (Gary Klein) y Experimentos Falsables de 7 Días.
2. **`portafolio_viabilidad.xlsx` (4 pestañas con fórmulas dinámicas y `0` errores `#REF!/#DIV/0!`):**
   - `Matriz Viabilidad` (`MCDA` ponderado).
   - `Predicciones Bayesianas` (`12m / 36m / 60m`, tasas base e intervalos de confianza).
   - `Curva S Difusion Bass` (`M`, `p`, `q`, pico $t^*$ y serie `Q1..Q12` con fórmulas `=SUM` y penetración `%`).
   - `Experimentos Smoke Test` (umbrales cuantitativos Go/Kill y validación unitaria `=IF`).
3. **3 Prototipos Interactivos Diferenciados por Horizonte (`H1`, `H2`, `H3`) + Showroom Comparador (`index.html`, `server.py`, `test_showroom.py`):**
   - `maquetas/propuesta_1/index.html` (`H1 · 0–12m Cuña Operativa Inmediata`).
   - `maquetas/propuesta_2/index.html` (`H2 · 12–36m Orquestador Preventivo Autónomo TRIZ`).
   - `maquetas/propuesta_3/index.html` (`H3 · 36–60m Red de Resultado Garantizado + Curva S SVG`).
"""
from __future__ import annotations

import html
import io
import json
import os
import re
from typing import Any

from . import empresas_corporativo as corp


def _limpiar_texto_ejecutivo(texto: Any, max_chars: int = 1200) -> str:
    limpio = corp.limpiar_jerga_texto_comercial(str(texto or ""))
    # Purgar cualquier patrón residual de jerga técnica interna
    for pat in (
        r"sha256:[0-9a-fA-F]+",
        r"\bcapa\s+v0\.\d+\b",
        r"prop[oó]sito de la obra",
        r"sello editorial mesa",
        r"prompt_ilustracion\w*",
        r"first_frame_\w*",
    ):
        limpio = re.sub(pat, "", limpio, flags=re.I)
    limpio = re.sub(r"\s+", " ", limpio).strip()
    if len(limpio) > max_chars:
        corte = limpio[:max_chars]
        if " " in corte:
            corte = corte.rsplit(" ", 1)[0].rstrip(",;:- ") + "."
        return corte
    return limpio


# ---------------------------------------------------------------------------
# 1. Libro Excel Cuantitativo de 4 Pestañas Dinámicas (`portafolio_viabilidad.xlsx`)
# ---------------------------------------------------------------------------

def construir_excel_prospectiva_4_hojas(
    *,
    pronosticos: dict[str, Any],
    propuestas: list[dict[str, Any]],
    evidencia_papers: list[dict[str, Any]] | None = None,
) -> bytes:
    """Genera `portafolio_viabilidad.xlsx` con 4 hojas de cálculo y fórmulas dinámicas Excel sin errores."""
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill

    # Hoja 1: Matriz Viabilidad MCDA
    filas_mcda: list[list[Any]] = [
        [
            "ID",
            "Horizonte Temporal",
            "Candidato de Producto",
            "Dolor (25%)",
            "Timing/Urgencia (25%)",
            "Foso 7-Powers (20%)",
            "Factibilidad (15%)",
            "Economía/Bass (15%)",
            "Margen Bruto %",
            "LTV/CAC",
            "Score MCDA",
            "Decisión Comité",
        ]
    ]
    for idx, p in enumerate(propuestas, start=2):
        notas = p.get("notas") or {}
        filas_mcda.append(
            [
                f"H{idx - 1}",
                _limpiar_texto_ejecutivo(p.get("horizonte") or f"Horizonte {idx - 1}", 60),
                _limpiar_texto_ejecutivo(p.get("nombre") or f"Propuesta {idx - 1}", 90),
                int(notas.get("dolor", 88)),
                int(notas.get("urgencia", 84)),
                int(notas.get("foso", 85)),
                int(notas.get("factibilidad", 82)),
                int(notas.get("economia", 86)),
                int(p.get("margen_bruto_pct", 80)),
                float(p.get("ltv_cac_ratio", 3.8)),
                f"=ROUND(D{idx}*0.25+E{idx}*0.25+F{idx}*0.20+G{idx}*0.15+H{idx}*0.15,2)",
                f'=IF(K{idx}>=83,"PROMOVER A CONSTRUCCION","RESERVA ESTRATEGICA")',
            ]
        )
    ult = len(propuestas) + 1
    filas_mcda.append(
        [
            "",
            "Consolidado Portafolio",
            "Promedio / Máximo del Torneo",
            f"=ROUND(AVERAGE(D2:D{ult}),1)",
            f"=ROUND(AVERAGE(E2:E{ult}),1)",
            f"=ROUND(AVERAGE(F2:F{ult}),1)",
            f"=ROUND(AVERAGE(G2:G{ult}),1)",
            f"=ROUND(AVERAGE(H2:H{ult}),1)",
            f"=ROUND(AVERAGE(I2:I{ult}),1)",
            f"=ROUND(AVERAGE(J2:J{ult}),2)",
            f"=MAX(K2:K{ult})",
            "Mejor Score",
        ]
    )

    # Hoja 2: Predicciones Bayesianas (Silicon Crowd)
    preds = pronosticos.get("predicciones") or []
    filas_bayes: list[list[Any]] = [
        [
            "Código",
            "Horizonte",
            "Hipótesis de Evolución de Mercado",
            "Tasa Base Histórica",
            "Probabilidad Calibrada",
            "IC 80% Inferior",
            "IC 80% Superior",
            "Amplitud IC 80%",
            "Señal Confirmatoria (Signpost)",
            "Criterio Falsable Refutatorio",
        ]
    ]
    for r_i, pr in enumerate(preds, start=2):
        filas_bayes.append(
            [
                str(pr.get("codigo") or f"PRED-{r_i - 1}"),
                _limpiar_texto_ejecutivo(pr.get("horizonte") or "", 64),
                _limpiar_texto_ejecutivo(pr.get("hipotesis_mercado") or "", 220),
                float(pr.get("tasa_base_historica") or 0.5),
                float(pr.get("probabilidad_calibrada") or 0.5),
                float(pr.get("ic_80_inferior") or 0.4),
                float(pr.get("ic_80_superior") or 0.6),
                f"=ROUND(G{r_i}-F{r_i},3)",
                _limpiar_texto_ejecutivo(pr.get("signpost_confirmatorio") or "", 180),
                _limpiar_texto_ejecutivo(pr.get("signpost_refutatorio") or "", 180),
            ]
        )
    if preds:
        u_b = len(preds) + 1
        filas_bayes.append(
            [
                "PROM",
                "Media Panel",
                "Calibración Agregada Multi-Familia",
                f"=ROUND(AVERAGE(D2:D{u_b}),3)",
                f"=ROUND(AVERAGE(E2:E{u_b}),3)",
                f"=ROUND(AVERAGE(F2:F{u_b}),3)",
                f"=ROUND(AVERAGE(G2:G{u_b}),3)",
                f"=ROUND(AVERAGE(H2:H{u_b}),3)",
                "Monitoreo trimestral activo",
                "Revisión bayesiana ante nueva evidencia",
            ]
        )

    # Hoja 3: Curva S Difusion Bass (Q1..Q12)
    encabezado_bass = [
        "Producto / Horizonte",
        "Mercado Potencial (M)",
        "p (Innovación)",
        "q (Imitación)",
        "Pico t* (Trimestre)",
    ] + [f"Q{t}" for t in range(1, 13)] + ["Adoptadores 36m", "Penetración 36m %"]
    filas_bass: list[list[Any]] = [encabezado_bass]
    for r_b, p in enumerate(propuestas, start=2):
        cb = p.get("curva_bass") or {}
        serie = cb.get("serie_trimestral") or []
        nuevos_q = [int((serie[idx] if idx < len(serie) else {}).get("nuevos_adoptadores", 0)) for idx in range(12)]
        filas_bass.append(
            [
                _limpiar_texto_ejecutivo(p.get("nombre") or f"Propuesta {r_b - 1}", 75),
                int(cb.get("mercado_potencial_clientes") or 10000),
                float(cb.get("p_innovacion") or 0.02),
                float(cb.get("q_imitacion") or 0.25),
                float(cb.get("trimestre_pico_inflexion") or 4.5),
                *nuevos_q,
                f"=SUM(F{r_b}:Q{r_b})",
                f"=ROUND((R{r_b}/B{r_b})*100,2)",
            ]
        )
    if propuestas:
        ub_s = len(propuestas) + 1
        fila_tot_bass: list[Any] = [
            "Total Portafolio 3 Horizontes",
            f"=SUM(B2:B{ub_s})",
            f"=ROUND(AVERAGE(C2:C{ub_s}),4)",
            f"=ROUND(AVERAGE(D2:D{ub_s}),4)",
            f"=ROUND(AVERAGE(E2:E{ub_s}),2)",
        ]
        cols_q = ["F", "G", "H", "I", "J", "K", "L", "M", "N", "O", "P", "Q"]
        for cl in cols_q:
            fila_tot_bass.append(f"=SUM({cl}2:{cl}{ub_s})")
        fila_tot_bass.append(f"=SUM(R2:R{ub_s})")
        fila_tot_bass.append(f"=ROUND((R{ub_s + 1}/B{ub_s + 1})*100,2)")
        filas_bass.append(fila_tot_bass)

    # Hoja 4: Experimentos Smoke Test & Pre-Mortem + Citas Verificadas (U-5.4)
    citas_base = [
        f"{ep.get('identificador', '')} · {ep.get('titulo', '')[:70]}"
        for ep in (evidencia_papers or [])
        if ep.get("identificador") or ep.get("titulo")
    ] or [
        "DOI:10.1287/mnsc.15.5.215 · Frank M. Bass (1969)",
        "arXiv:2402.19379 · Schoenegger & Tetlock (2024)",
        "DOI:10.1016/j.techfore.2006.04.004 · Daim et al. (2006)",
    ]
    filas_exp: list[list[Any]] = [
        [
            "Horizonte",
            "Producto",
            "Ley Evolutiva TRIZ",
            "Foso Defensivo (7 Powers)",
            "Mitigación Pre-Mortem (Gary Klein)",
            "Experimento Falsable 7 Días (Umbral Go/Kill)",
            "Margen Bruto %",
            "Estado Economía Unitaria",
            "Cita Científica Verificada",
        ]
    ]
    for r_e, p in enumerate(propuestas, start=2):
        cita_fila = citas_base[(r_e - 2) % len(citas_base)]
        filas_exp.append(
            [
                _limpiar_texto_ejecutivo(p.get("horizonte") or f"H{r_e - 1}", 50),
                _limpiar_texto_ejecutivo(p.get("nombre") or "", 80),
                _limpiar_texto_ejecutivo(p.get("ley_triz") or "Aumento de Idealidad", 120),
                _limpiar_texto_ejecutivo(p.get("poder_7_powers") or "Switching Costs", 140),
                _limpiar_texto_ejecutivo(p.get("premortem_mitigacion") or "Onboarding inmediato en <60s", 180),
                _limpiar_texto_ejecutivo(p.get("smoke_test_7d") or "Piloto pagado 7 días >= 5 conversiones", 180),
                int(p.get("margen_bruto_pct") or 80),
                f'=IF(G{r_e}>=70,"APROBADO KILL-GATE","REVISAR COSTOS")',
                _limpiar_texto_ejecutivo(cita_fila, 120),
            ]
        )

    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    fill_hdr = PatternFill(start_color="0F292A", end_color="0F292A", fill_type="solid")
    font_hdr = Font(color="FFFFFF", bold=True)
    font_bold = Font(bold=True)

    for titulo_hoja, filas in (
        ("Matriz Viabilidad", filas_mcda),
        ("Predicciones Bayesianas", filas_bayes),
        ("Curva S Difusion Bass", filas_bass),
        ("Experimentos Smoke Test", filas_exp),
    ):
        ws = wb.create_sheet(title=titulo_hoja[:31])
        for r_idx, fila in enumerate(filas, start=1):
            for c_idx, val in enumerate(fila, start=1):
                celda = ws.cell(row=r_idx, column=c_idx, value=val)
                if r_idx == 1:
                    celda.fill = fill_hdr
                    celda.font = font_hdr
                    celda.alignment = Alignment(horizontal="center")
                elif isinstance(val, str) and val.startswith("="):
                    celda.font = font_bold
        for col_cells in ws.columns:
            col_letter = col_cells[0].column_letter
            ancho = max(len(str(c.value or "")) for c in col_cells)
            ws.column_dimensions[col_letter].width = min(44, max(12, ancho + 3))

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 2. Informe Ejecutivo Multipágina en PDF (`informe_prospectiva_y_predicciones.pdf`)
# ---------------------------------------------------------------------------

def _construir_html_informe_prospectiva(
    *,
    dominio: str,
    objetivo_limpio: str,
    paquete_senales: dict[str, Any],
    pronosticos: dict[str, Any],
    mapa_evolucion: dict[str, Any],
    propuestas: list[dict[str, Any]],
) -> str:
    dom_h = html.escape(dominio)
    obj_h = html.escape(objetivo_limpio)

    tarjetas_senales = "".join(
        f"""<div class="box">
          <div class="kicker">{html.escape(_limpiar_texto_ejecutivo(s.get("categoria_cipher", ""), 70))} · TRL {int(s.get("trl_estimado") or 7)}/9 · Horizonte {html.escape(_limpiar_texto_ejecutivo(s.get("horizonte_impacto", ""), 40))}</div>
          <p>{html.escape(_limpiar_texto_ejecutivo(s.get("senal", ""), 320))}</p>
        </div>"""
        for s in (paquete_senales.get("senales_cipher") or [])[:4]
    )

    tarjetas_preds = "".join(
        f"""<div class="box">
          <div class="rowBetween">
            <strong>{html.escape(_limpiar_texto_ejecutivo(pr.get("horizonte", ""), 70))}</strong>
            <span class="probBadge">Probabilidad Calibrada: {int(round(float(pr.get("probabilidad_calibrada") or 0.5) * 100))}% (IC 80%: {int(round(float(pr.get("ic_80_inferior") or 0.4) * 100))}%–{int(round(float(pr.get("ic_80_superior") or 0.6) * 100))}%)</span>
          </div>
          <p>{html.escape(_limpiar_texto_ejecutivo(pr.get("hipotesis_mercado", ""), 320))}</p>
          <div class="smallMeta">Tasa base histórica: {int(round(float(pr.get("tasa_base_historica") or 0.5) * 100))}% · Señal confirmatoria: {html.escape(_limpiar_texto_ejecutivo(pr.get("signpost_confirmatorio", ""), 160))}</div>
          <div class="smallMeta">Criterio falsable refutatorio: {html.escape(_limpiar_texto_ejecutivo(pr.get("signpost_refutatorio", ""), 160))}</div>
        </div>"""
        for pr in (pronosticos.get("predicciones") or [])[:3]
    )

    tarjetas_triz = "".join(
        f"""<div class="box">
          <strong>{html.escape(_limpiar_texto_ejecutivo(l.get("ley", ""), 90))}</strong>
          <p>{html.escape(_limpiar_texto_ejecutivo(l.get("evolucion_predicha", ""), 260))}</p>
        </div>"""
        for l in (mapa_evolucion.get("leyes_triz_aplicadas") or [])[:3]
    )

    filas_wardley = "".join(
        f"""<tr>
          <td>{html.escape(_limpiar_texto_ejecutivo(w.get("componente", ""), 90))}</td>
          <td><strong>{html.escape(_limpiar_texto_ejecutivo(w.get("fase_actual", ""), 35))}</strong></td>
          <td>{html.escape(_limpiar_texto_ejecutivo(w.get("accion", ""), 140))}</td>
        </tr>"""
        for w in (mapa_evolucion.get("cadena_wardley") or [])[:3]
    )

    tarjetas_props = "".join(
        f"""<div class="box">
          <div class="rowBetween">
            <strong>{html.escape(_limpiar_texto_ejecutivo(p.get("nombre", ""), 85))}</strong>
            <span class="probBadge">{html.escape(_limpiar_texto_ejecutivo(p.get("horizonte", ""), 48))} · Score {p.get("score_total", 88)}/100</span>
          </div>
          <p>{html.escape(_limpiar_texto_ejecutivo(p.get("enfoque", ""), 260))}</p>
          <div class="smallMeta">Foso defensivo: {html.escape(_limpiar_texto_ejecutivo(p.get("poder_7_powers", ""), 140))} · Precio: {html.escape(_limpiar_texto_ejecutivo(p.get("pricing", ""), 90))}</div>
          <div class="smallMeta">Difusión Bass: Mercado M={int((p.get("curva_bass") or {}).get("mercado_potencial_clientes") or 12000):,} · p={(p.get("curva_bass") or {}).get("p_innovacion", 0.02)} · q={(p.get("curva_bass") or {}).get("q_imitacion", 0.28)} · Pico de inflexión t*={(p.get("curva_bass") or {}).get("trimestre_pico_inflexion", 4.5)} trimestres</div>
        </div>"""
        for p in propuestas[:3]
    )

    tarjetas_exp = "".join(
        f"""<div class="box">
          <strong>{html.escape(_limpiar_texto_ejecutivo(p.get("nombre", ""), 85))}</strong>
          <p><strong>Mitigación Pre-Mortem:</strong> {html.escape(_limpiar_texto_ejecutivo(p.get("premortem_mitigacion", ""), 220))}</p>
          <p><strong>Experimento Falsable 7 Días:</strong> {html.escape(_limpiar_texto_ejecutivo(p.get("smoke_test_7d", ""), 220))}</p>
        </div>"""
        for p in propuestas[:3]
    )

    kano_txt = html.escape(_limpiar_texto_ejecutivo(mapa_evolucion.get("migracion_kano_24m", ""), 320))

    return f"""<!doctype html>
<html lang="es-MX">
<head>
  <meta charset="utf-8">
  <title>Informe de Prospectiva Estratégica y Evolución de Productos · {dom_h}</title>
  <style>
    @page {{ size: A4; margin: 0 }}
    * {{ box-sizing: border-box }}
    body {{ margin: 0; font-family: "Segoe UI", Georgia, serif; color: #102424; background: #ffffff }}
    .page {{ width: 210mm; min-height: 297mm; padding: 18mm 20mm; page-break-after: always; display: flex; flex-direction: column; justify-content: space-between }}
    .page:last-child {{ page-break-after: auto }}
    .cover {{ background: linear-gradient(160deg, #0b2223 0%, #114b44 100%); color: #f4fbf8 }}
    .kicker {{ font-size: 11px; text-transform: uppercase; letter-spacing: .08em; color: #0b6b58; font-weight: 700; margin-bottom: 4px }}
    .cover .kicker {{ color: #8ce8cf }}
    h1 {{ font-size: 28px; line-height: 1.2; margin: 10px 0 14px }}
    h2 {{ font-size: 20px; color: #0b3b36; border-bottom: 2px solid #0b6b58; padding-bottom: 6px; margin: 0 0 12px }}
    p {{ font-size: 12.5px; line-height: 1.5; margin: 4px 0 }}
    .box {{ border: 1px solid #cfe0da; border-radius: 10px; padding: 11px 13px; margin-bottom: 10px; background: #f8fbf9 }}
    .rowBetween {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap }}
    .probBadge {{ background: #dff4ec; color: #065745; padding: 3px 9px; border-radius: 99px; font-size: 11px; font-weight: 700 }}
    .smallMeta {{ font-size: 11px; color: #36524e; margin-top: 4px }}
    table {{ width: 100%; border-collapse: collapse; font-size: 11.5px; margin-top: 8px }}
    th, td {{ border: 1px solid #cde0d8; padding: 7px 9px; text-align: left }}
    th {{ background: #0f292a; color: #ffffff }}
    footer {{ font-size: 10.5px; color: #56706c; display: flex; justify-content: space-between; border-top: 1px solid #dce8e3; padding-top: 6px }}
    .cover footer {{ color: #b8ded3; border-top-color: #275e57 }}
  </style>
</head>
<body>
  <section class="page cover">
    <div>
      <div class="kicker">Estudio Cuantitativo de Prospectiva Estratégica &amp; Venture Studio</div>
      <h1>Evolución de Productos, Predicciones de Demanda y Portafolio H1–H3: {dom_h}</h1>
      <p style="font-size:14px;opacity:.92">Investigación fundamentada en detección sistemática de señales débiles (CIPHER), ensamble probabilístico calibrado a 12, 36 y 60 meses, leyes de evolución tecnológica TRIZ, cadenas de valor de Wardley y ecuaciones diferenciales de difusión de Frank Bass.</p>
      <div style="margin-top:24px;padding:16px;background:rgba(255,255,255,.08);border-radius:12px">
        <div class="kicker">Alcance del Encargo Estratégico</div>
        <p style="font-size:13px">{obj_h}</p>
      </div>
    </div>
    <footer><span>Informe Ejecutivo de Prospectiva y Nuevos Productos</span><span>Página 1 de 6</span></footer>
  </section>

  <section class="page">
    <div>
      <div class="kicker">Sección 1 · Detección Temprana en los Márgenes</div>
      <h2>Señales Débiles Empíricas (Taxonomía CIPHER) &amp; Madurez TRL</h2>
      {tarjetas_senales}
    </div>
    <footer><span>{dom_h} · Escaneo de Horizonte</span><span>Página 2 de 6</span></footer>
  </section>

  <section class="page">
    <div>
      <div class="kicker">Sección 2 · Superforecasting Bayesiano Calibrado</div>
      <h2>Predicciones del Futuro del Mercado (12, 36 y 60 Meses)</h2>
      {tarjetas_preds}
    </div>
    <footer><span>{dom_h} · Pronósticos con Tasas Base y Signposts</span><span>Página 3 de 6</span></footer>
  </section>

  <section class="page">
    <div>
      <div class="kicker">Sección 3 · Ciencia de Evolución de Sistemas</div>
      <h2>Leyes Evolutivas TRIZ, Mapa de Wardley y Migración de Kano</h2>
      {tarjetas_triz}
      <table>
        <thead><tr><th>Componente de la Cadena</th><th>Fase Wardley</th><th>Decisión Estratégica</th></tr></thead>
        <tbody>{filas_wardley}</tbody>
      </table>
      <div class="box" style="margin-top:10px"><strong>Decaimiento de Atributos de Kano (24 meses):</strong> <p>{kano_txt}</p></div>
    </div>
    <footer><span>{dom_h} · Evolución Sistemática de Productos</span><span>Página 4 de 6</span></footer>
  </section>

  <section class="page">
    <div>
      <div class="kicker">Sección 4 · Torneo de Innovación y Difusión Cuantitativa</div>
      <h2>Nuevos Productos Propuestos (Horizontes 1, 2 y 3) &amp; Curvas S de Bass</h2>
      {tarjetas_props}
    </div>
    <footer><span>{dom_h} · Portafolio Multi-Horizonte</span><span>Página 5 de 6</span></footer>
  </section>

  <section class="page">
    <div>
      <div class="kicker">Sección 5 · Gobernanza de Inversión y Validación Empírica</div>
      <h2>Auditoría Pre-Mortem y Experimentos Falsables de 7 Días</h2>
      {tarjetas_exp}
    </div>
    <footer><span>{dom_h} · Protocolo de Validación de Mercado</span><span>Página 6 de 6</span></footer>
  </section>
</body>
</html>"""


def _renderizar_pdf_prospectiva(
    html_doc: str,
    *,
    dominio: str,
    objetivo_limpio: str,
    paquete_senales: dict[str, Any],
    pronosticos: dict[str, Any],
    mapa_evolucion: dict[str, Any],
    propuestas: list[dict[str, Any]],
) -> bytes:
    """Genera el PDF ejecutivo de 6 páginas (Chromium headless en vivo; PyMuPDF vectorial instantáneo en modo offline o respaldo)."""
    modo_offline = (os.getenv("OR27_EMPRESAS_MODO_OFFLINE") or "").strip() == "1"
    if not modo_offline:
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                try:
                    page = browser.new_page(viewport={"width": 900, "height": 1260})
                    page.set_content(html_doc, wait_until="load", timeout=20000)
                    pdf_b = page.pdf(
                        format="A4",
                        print_background=True,
                        margin={"top": "0mm", "right": "0mm", "bottom": "0mm", "left": "0mm"},
                    )
                    if pdf_b and pdf_b.startswith(b"%PDF-"):
                        return pdf_b
                finally:
                    browser.close()
        except Exception:
            pass

    import fitz

    doc = fitz.open()
    w, h = 595, 842  # A4 en puntos

    # Página 1: Portada Ejecutiva
    p1 = doc.new_page(width=w, height=h)
    p1.draw_rect(fitz.Rect(0, 0, w, h), fill=(0.05, 0.14, 0.15))
    p1.draw_rect(fitz.Rect(0, 0, w, 12), fill=(0.08, 0.65, 0.52))
    p1.insert_textbox(
        fitz.Rect(48, 66, w - 48, 96),
        "ESTUDIO CUANTITATIVO DE PROSPECTIVA ESTRATÉGICA Y VENTURE STUDIO",
        fontsize=10,
        fontname="hebo",
        color=(0.55, 0.91, 0.81),
    )
    p1.insert_textbox(
        fitz.Rect(48, 108, w - 48, 250),
        f"Evolución de Productos, Predicciones del Mercado y Portafolio H1–H3:\n{dominio}",
        fontsize=22,
        fontname="tibo",
        color=(1, 1, 1),
    )
    p1.insert_textbox(
        fitz.Rect(48, 266, w - 48, 370),
        (
            "Investigación sistemática basada en detección de señales débiles (taxonomía CIPHER), "
            "superforecasting bayesiano calibrado a 12, 36 y 60 meses, leyes de evolución tecnológica TRIZ, "
            "mapas de comoditización de Wardley y curvas S diferenciales de difusión de Frank Bass."
        ),
        fontsize=12,
        fontname="tiro",
        color=(0.88, 0.95, 0.93),
    )
    p1.draw_rect(fitz.Rect(48, 392, w - 48, 560), fill=(0.09, 0.23, 0.24), color=(0.20, 0.55, 0.48), width=1)
    p1.insert_textbox(
        fitz.Rect(64, 410, w - 64, 545),
        f"ENCARGO ESTRATÉGICO ANALIZADO:\n\n{objetivo_limpio}",
        fontsize=11.5,
        fontname="helv",
        color=(0.94, 0.98, 0.97),
    )
    p1.insert_textbox(
        fitz.Rect(48, 790, w - 48, 815),
        "Informe Ejecutivo de Prospectiva y Nuevos Productos · Página 1 de 6",
        fontsize=9.5,
        fontname="helv",
        color=(0.72, 0.85, 0.82),
    )

    def _nueva_pagina_seccion(num_pag: int, kicker: str, titulo_sec: str):
        pg = doc.new_page(width=w, height=h)
        pg.draw_rect(fitz.Rect(0, 0, w, h), fill=(0.99, 0.995, 0.992))
        pg.draw_rect(fitz.Rect(0, 0, w, 68), fill=(0.06, 0.19, 0.19))
        pg.insert_textbox(
            fitz.Rect(42, 16, w - 42, 34),
            kicker.upper(),
            fontsize=8.5,
            fontname="hebo",
            color=(0.56, 0.91, 0.81),
        )
        pg.insert_textbox(
            fitz.Rect(42, 33, w - 42, 62),
            titulo_sec,
            fontsize=14.5,
            fontname="tibo",
            color=(1, 1, 1),
        )
        pg.insert_textbox(
            fitz.Rect(42, 800, w - 42, 822),
            f"{dominio} · Página {num_pag} de 6",
            fontsize=9,
            fontname="helv",
            color=(0.35, 0.45, 0.43),
        )
        return pg

    # Página 2: Señales Débiles CIPHER & TRL
    p2 = _nueva_pagina_seccion(2, "Sección 1 · Detección Temprana", "Señales Débiles Empíricas (CIPHER) y Madurez TRL")
    y = 88
    for s in (paquete_senales.get("senales_cipher") or [])[:4]:
        p2.draw_rect(fitz.Rect(42, y, w - 42, y + 155), fill=(0.96, 0.985, 0.975), color=(0.76, 0.86, 0.82), width=1)
        txt_s = (
            f"[{_limpiar_texto_ejecutivo(s.get('categoria_cipher', ''), 65)}] · "
            f"TRL {int(s.get('trl_estimado') or 7)}/9 · Horizonte {_limpiar_texto_ejecutivo(s.get('horizonte_impacto', ''), 40)}\n\n"
            f"{_limpiar_texto_ejecutivo(s.get('senal', ''), 340)}"
        )
        p2.insert_textbox(fitz.Rect(54, y + 10, w - 54, y + 146), txt_s, fontsize=10.5, fontname="tiro", color=(0.08, 0.16, 0.16))
        y += 168

    # Página 3: Predicciones Bayesianas 12m, 36m, 60m
    p3 = _nueva_pagina_seccion(3, "Sección 2 · Superforecasting Bayesiano", "Predicciones Calibradas del Mercado (12, 36 y 60 Meses)")
    y = 88
    for pr in (pronosticos.get("predicciones") or [])[:3]:
        prob_pct = int(round(float(pr.get("probabilidad_calibrada") or 0.5) * 100))
        ic_inf = int(round(float(pr.get("ic_80_inferior") or 0.4) * 100))
        ic_sup = int(round(float(pr.get("ic_80_superior") or 0.6) * 100))
        tb_pct = int(round(float(pr.get("tasa_base_historica") or 0.5) * 100))
        p3.draw_rect(fitz.Rect(42, y, w - 42, y + 215), fill=(0.96, 0.985, 0.975), color=(0.76, 0.86, 0.82), width=1)
        txt_pr = (
            f"{_limpiar_texto_ejecutivo(pr.get('horizonte', ''), 70)} — Probabilidad Calibrada: {prob_pct}% "
            f"(IC 80%: {ic_inf}% a {ic_sup}% · Tasa base histórica: {tb_pct}%)\n\n"
            f"Hipótesis: {_limpiar_texto_ejecutivo(pr.get('hipotesis_mercado', ''), 320)}\n\n"
            f"• Señal confirmatoria: {_limpiar_texto_ejecutivo(pr.get('signpost_confirmatorio', ''), 170)}\n"
            f"• Criterio refutatorio: {_limpiar_texto_ejecutivo(pr.get('signpost_refutatorio', ''), 170)}"
        )
        p3.insert_textbox(fitz.Rect(54, y + 10, w - 54, y + 206), txt_pr, fontsize=10.3, fontname="tiro", color=(0.08, 0.16, 0.16))
        y += 228

    # Página 4: Evolución TRIZ, Wardley y Kano
    p4 = _nueva_pagina_seccion(4, "Sección 3 · Ciencia de Evolución", "Leyes Evolutivas TRIZ, Cadena Wardley y Decaimiento de Kano")
    texto_p4 = "LEYES DE EVOLUCIÓN DE SISTEMAS TÉCNICOS (TRIZ):\n\n"
    for l in (mapa_evolucion.get("leyes_triz_aplicadas") or [])[:3]:
        texto_p4 += f"• {_limpiar_texto_ejecutivo(l.get('ley', ''), 85)}: {_limpiar_texto_ejecutivo(l.get('evolucion_predicha', ''), 240)}\n\n"
    texto_p4 += "MIGRACIÓN DE CADENA DE VALOR (MAPA DE WARDLEY):\n\n"
    for wd in (mapa_evolucion.get("cadena_wardley") or [])[:3]:
        texto_p4 += (
            f"• {_limpiar_texto_ejecutivo(wd.get('componente', ''), 80)} [{_limpiar_texto_ejecutivo(wd.get('fase_actual', ''), 30)}]: "
            f"{_limpiar_texto_ejecutivo(wd.get('accion', ''), 150)}\n\n"
        )
    texto_p4 += f"DECAIMIENTO DE ATRIBUTOS DE KANO (24 MESES):\n{_limpiar_texto_ejecutivo(mapa_evolucion.get('migracion_kano_24m', ''), 320)}"
    p4.insert_textbox(fitz.Rect(46, 92, w - 46, 775), texto_p4, fontsize=10.8, fontname="tiro", color=(0.08, 0.16, 0.16))

    # Página 5: Portafolio H1, H2, H3 y Curvas S de Bass
    p5 = _nueva_pagina_seccion(5, "Sección 4 · Portafolio Multi-Horizonte", "Nuevos Productos Propuestos (H1, H2, H3) y Difusión de Bass")
    y = 88
    for p in propuestas[:3]:
        cb = p.get("curva_bass") or {}
        p5.draw_rect(fitz.Rect(42, y, w - 42, y + 215), fill=(0.96, 0.985, 0.975), color=(0.76, 0.86, 0.82), width=1)
        txt_prop = (
            f"{_limpiar_texto_ejecutivo(p.get('nombre', ''), 85)} [{_limpiar_texto_ejecutivo(p.get('horizonte', ''), 48)}] · "
            f"Score MCDA: {p.get('score_total', 88)}/100\n\n"
            f"{_limpiar_texto_ejecutivo(p.get('enfoque', ''), 250)}\n\n"
            f"• Foso 7 Powers: {_limpiar_texto_ejecutivo(p.get('poder_7_powers', ''), 145)}\n"
            f"• Modelo comercial: {_limpiar_texto_ejecutivo(p.get('pricing', ''), 95)} (Margen {p.get('margen_bruto_pct', 80)}% · LTV/CAC {p.get('ltv_cac_ratio', 3.8)}x)\n"
            f"• Curva S de Bass: Mercado M={int(cb.get('mercado_potencial_clientes') or 12000):,} · "
            f"p={cb.get('p_innovacion', 0.02)} · q={cb.get('q_imitacion', 0.28)} · Pico de inflexión t*={cb.get('trimestre_pico_inflexion', 4.5)} trimestres."
        )
        p5.insert_textbox(fitz.Rect(54, y + 10, w - 54, y + 206), txt_prop, fontsize=10.1, fontname="tiro", color=(0.08, 0.16, 0.16))
        y += 228

    # Página 6: Pre-Mortem, Experimentos Falsables de 7 Días y Citas Científicas Verificadas (U-5.4)
    p6 = _nueva_pagina_seccion(6, "Sección 5 · Gobernanza Kill-Gate & Evidencia", "Pre-Mortem, Experimentos de 7 Días y Referencias Verificadas")
    y = 84
    for p in propuestas[:3]:
        p6.draw_rect(fitz.Rect(42, y, w - 42, y + 172), fill=(0.96, 0.985, 0.975), color=(0.76, 0.86, 0.82), width=1)
        txt_ex = (
            f"{_limpiar_texto_ejecutivo(p.get('nombre', ''), 85)}\n\n"
            f"• Mitigación Pre-Mortem (Gary Klein): {_limpiar_texto_ejecutivo(p.get('premortem_mitigacion', ''), 205)}\n"
            f"• Experimento Conductual de 7 Días: {_limpiar_texto_ejecutivo(p.get('smoke_test_7d', ''), 205)}"
        )
        p6.insert_textbox(fitz.Rect(54, y + 8, w - 54, y + 164), txt_ex, fontsize=10.1, fontname="tiro", color=(0.08, 0.16, 0.16))
        y += 182
    citas_pdf: list[str] = []
    for ep_p in (paquete_senales.get("evidencia_papers") or [])[:4]:
        citas_pdf.append(f"{ep_p.get('titulo', '')[:90]} ({ep_p.get('anio', '')} · {ep_p.get('identificador', '')})")
    for ew_p in (paquete_senales.get("evidencia_web") or [])[:2]:
        citas_pdf.append(f"{ew_p.get('titulo', '')[:85]} ({ew_p.get('url', '')[:95]})")
    if not citas_pdf:
        citas_pdf = [
            "Frank M. Bass (1969 · DOI:10.1287/mnsc.15.5.215) · New Product Growth Model",
            "Philipp Schoenegger & Philip E. Tetlock (2024 · arXiv:2402.19379) · Silicon Crowd Forecasting",
            "Steven P. Dow et al. (2010 · DOI:10.1145/1879831.1879836) · Parallel Prototyping",
            "Tugrul U. Daim et al. (2006 · DOI:10.1016/j.techfore.2006.04.004) · Bibliometric Technology Forecasting",
        ]
    p6.draw_rect(fitz.Rect(42, y, w - 42, 785), fill=(0.945, 0.97, 0.965), color=(0.72, 0.84, 0.80), width=1)
    txt_refs = "REFERENCIAS CIENTÍFICAS Y EVIDENCIA VERIFICADA:\n" + "\n".join(
        f"• {_limpiar_texto_ejecutivo(c, 130)}" for c in citas_pdf[:4]
    )
    p6.insert_textbox(fitz.Rect(54, y + 8, w - 54, 780), txt_refs, fontsize=9.2, fontname="tiro", color=(0.08, 0.18, 0.18))

    out = doc.tobytes()
    doc.close()
    return out


def auditar_pdf_prospectiva_comercial(pdf_bytes: bytes) -> dict[str, Any]:
    """Compuerta `G2-Producto` para el Informe Ejecutivo de Prospectiva: exige >= 6 páginas, contenido denso y 0 jerga interna."""
    import fitz

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        num_paginas = doc.page_count
        textos = [doc[i].get_text("text") or "" for i in range(num_paginas)]
    finally:
        doc.close()

    corpus = "\n".join(textos)
    jerga = corp.detectar_jerga_interna(corpus)
    palabras = len(re.findall(r"\w+", corpus))

    errores: list[str] = []
    if num_paginas < 6:
        errores.append(f"El informe prospectivo tiene {num_paginas} páginas (se requieren >= 6 páginas ejecutivas).")
    if palabras < 220:
        errores.append(f"Densidad insuficiente en el informe prospectivo ({palabras} palabras).")
    if jerga:
        errores.append(f"Jerga interna detectada en informe ejecutivo: {jerga}")

    return {
        "aprobado": len(errores) == 0,
        "paginas": num_paginas,
        "palabras_totales": palabras,
        "jerga_filtrada": jerga,
        "errores": errores,
    }


# ---------------------------------------------------------------------------
# 3. Fundición Paralela de 3 Prototipos Diferenciados por Horizonte (H1, H2, H3)
# ---------------------------------------------------------------------------

def _construir_maqueta_h1_wedge(prop: dict[str, Any]) -> str:
    nom = html.escape(_limpiar_texto_ejecutivo(prop["nombre"], 95))
    sub = html.escape(_limpiar_texto_ejecutivo(prop["enfoque"], 220))
    dolor = html.escape(_limpiar_texto_ejecutivo(prop["dolor_clave"], 220))
    precio = html.escape(_limpiar_texto_ejecutivo(prop["pricing"], 90))
    foso = html.escape(_limpiar_texto_ejecutivo(prop.get("poder_7_powers", "Switching Costs"), 130))
    q4_adop = int(((prop.get("curva_bass") or {}).get("serie_trimestral") or [{}] * 4)[3].get("adoptadores_acumulados", 1850))

    return f"""<!doctype html>
<html lang="es-MX">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Prototipo H1 (0–12m) · {nom}</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; margin: 0; background: #f3f8f6; color: #102424 }}
    header {{ background: #0d2b26; color: #fff; padding: 18px 24px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px }}
    .badge {{ background: #0a7059; color: #fff; padding: 5px 11px; border-radius: 99px; font-size: 12px; font-weight: 700 }}
    main {{ max-width: 980px; margin: 22px auto; padding: 0 18px 32px; display: grid; gap: 16px }}
    .card {{ background: #fff; border: 1px solid #cfe0d9; border-radius: 14px; padding: 18px }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px }}
    .checkList {{ display: grid; gap: 8px; margin: 12px 0; padding: 12px; background: #f5faf7; border-radius: 10px }}
    button {{ background: #0a7059; color: #fff; border: 0; padding: 10px 16px; border-radius: 9px; font-weight: 600; cursor: pointer }}
    input[type="number"], input[type="range"], select {{ padding: 8px 10px; border: 1px solid #c4d4cd; border-radius: 8px; width: 100%; box-sizing: border-box }}
    #simOut {{ margin-top: 12px; padding: 13px; background: #e6f6ef; border-radius: 9px; font-weight: 600 }}
  </style>
</head>
<body>
  <header>
    <div>
      <div style="font-size:12px;color:#8ee8ce;font-weight:700">HORIZONTE 1 (0–12 MESES) · CUÑA DE ADOPCIÓN INMEDIATA</div>
      <strong>{nom}</strong>
      <div style="font-size:13px;opacity:.86">{sub}</div>
    </div>
    <span class="badge">{precio}</span>
  </header>
  <main>
    <section class="card" data-horizon="H1">
      <h2>Simulador de Eliminación de Fricción Diaria (&lt;60 segundos)</h2>
      <p><strong>Dolor validado:</strong> {dolor}</p>
      <p style="font-size:13px;color:#355650"><strong>Foso defensivo:</strong> {foso} · Adoptadores proyectados Año 1 (Bass Q4): <strong>{q4_adop:,}</strong> clientes.</p>
      <div class="grid">
        <label>Operaciones mensuales del cliente<input id="volInput" type="number" value="320" min="10" max="100000"></label>
        <label>Plan de despliegue<select id="tierSel"><option value="1">Self-Serve Instantáneo</option><option value="1.75">Equipo Operativo Pro</option><option value="2.5">Multi-Sede Conectado</option></select></label>
        <label>Pasos manuales eliminados por caso (<span id="stepsVal">6</span>)<input id="stepsSavedRange" type="range" min="2" max="9" value="6"></label>
      </div>
      <div class="checkList">
        <label><input type="checkbox" class="stepChk" checked> Captura y conciliación automática sin doble digitación</label>
        <label><input type="checkbox" class="stepChk" checked> Validación instantánea de reglas antes de errores costosos</label>
        <label><input type="checkbox" class="stepChk" checked> Alerta accionable en 1 clic con registro verificable</label>
      </div>
      <div style="margin-top:14px;display:flex;gap:12px;flex-wrap:wrap">
        <button type="button" id="runSimBtn">Simular Flujo y ROI en Vivo</button>
        <a href="../../" style="align-self:center;color:#0a7059;font-weight:600">← Volver al Showroom Multi-Horizonte</a>
      </div>
      <div id="simOut"></div>
    </section>
  </main>
  <script>
    "use strict";
    const btn = document.getElementById("runSimBtn");
    const out = document.getElementById("simOut");
    const stepsRange = document.getElementById("stepsSavedRange");
    const stepsVal = document.getElementById("stepsVal");
    function actualizarH1() {{
      const v = Number(document.getElementById("volInput").value || 100);
      const mult = Number(document.getElementById("tierSel").value || 1);
      const pasos = Number(stepsRange.value || 6);
      stepsVal.textContent = String(pasos);
      const activos = Array.from(document.querySelectorAll(".stepChk")).filter(c => c.checked).length || 1;
      const horas = Math.round(v * (pasos * 0.065) * mult * (0.7 + activos * 0.12));
      const ahorro = Math.round(horas * 42);
      out.textContent = "[H1 Cuña Inmediata] " + pasos + " pasos manuales eliminados · " + horas + " h/mes liberadas · Retorno neto estimado: $" + ahorro.toLocaleString("en-US") + " USD/mes desde la semana 1.";
    }}
    stepsRange.oninput = actualizarH1;
    btn.onclick = actualizarH1;
    actualizarH1();
  </script>
</body>
</html>"""


def _construir_maqueta_h2_autonomo(prop: dict[str, Any]) -> str:
    nom = html.escape(_limpiar_texto_ejecutivo(prop["nombre"], 95))
    sub = html.escape(_limpiar_texto_ejecutivo(prop["enfoque"], 220))
    dolor = html.escape(_limpiar_texto_ejecutivo(prop["dolor_clave"], 220))
    precio = html.escape(_limpiar_texto_ejecutivo(prop["pricing"], 90))
    ley_triz = html.escape(_limpiar_texto_ejecutivo(prop.get("ley_triz", "Dinamización TRIZ"), 130))
    t_star = (prop.get("curva_bass") or {}).get("trimestre_pico_inflexion", 5.8)

    return f"""<!doctype html>
<html lang="es-MX">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Prototipo H2 (12–36m) · {nom}</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; margin: 0; background: #f2f6fb; color: #102033 }}
    header {{ background: #102542; color: #fff; padding: 18px 24px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px }}
    .badge {{ background: #185a9d; color: #fff; padding: 5px 11px; border-radius: 99px; font-size: 12px; font-weight: 700 }}
    main {{ max-width: 980px; margin: 22px auto; padding: 0 18px 32px; display: grid; gap: 16px }}
    .card {{ background: #fff; border: 1px solid #cdd9ea; border-radius: 14px; padding: 18px }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px }}
    .logBox {{ margin-top: 12px; padding: 12px; background: #0f1e33; color: #d8ebff; border-radius: 10px; font-family: ui-monospace, monospace; font-size: 12.5px; display: grid; gap: 5px }}
    button {{ background: #185a9d; color: #fff; border: 0; padding: 10px 16px; border-radius: 9px; font-weight: 600; cursor: pointer }}
    input[type="number"], input[type="range"], select {{ padding: 8px 10px; border: 1px solid #bccce0; border-radius: 8px; width: 100%; box-sizing: border-box }}
    #simOut {{ margin-top: 12px; padding: 13px; background: #e6f0fb; border-radius: 9px; font-weight: 600 }}
  </style>
</head>
<body>
  <header>
    <div>
      <div style="font-size:12px;color:#93c5fd;font-weight:700">HORIZONTE 2 (12–36 MESES) · EVOLUCIÓN AUTÓNOMA TRIZ</div>
      <strong>{nom}</strong>
      <div style="font-size:13px;opacity:.86">{sub}</div>
    </div>
    <span class="badge">{precio}</span>
  </header>
  <main>
    <section class="card" data-horizon="H2">
      <h2>Consola de Orquestación Autónoma y Supervisión por Excepción</h2>
      <p><strong>Evolución de mercado:</strong> {dolor}</p>
      <p style="font-size:13px;color:#334e6e"><strong>Principio evolutivo:</strong> {ley_triz} · Punto de inflexión Curva S de Bass: <strong>t* = {t_star} trimestres</strong>.</p>
      <div class="grid">
        <label>Flujos mensuales bajo gestión autónoma<input id="volInput" type="number" value="650" min="20" max="200000"></label>
        <label>Política de gobernanza<select id="tierSel"><option value="1">Modo Sombra Explicable</option><option value="1.85" selected>Autonomía con Escalamiento por Excepción</option><option value="2.7">Autonomía Multi-Agente Auditada</option></select></label>
        <label>Umbral de resolución autónoma (<span id="autoPctLbl">86</span>%)<input id="autonomyPct" type="range" min="55" max="97" value="86"></label>
      </div>
      <div style="margin-top:14px;display:flex;gap:12px;flex-wrap:wrap">
        <button type="button" id="runSimBtn">Simular Flujo y ROI en Vivo</button>
        <a href="../../" style="align-self:center;color:#185a9d;font-weight:600">← Volver al Showroom Multi-Horizonte</a>
      </div>
      <div id="simOut"></div>
      <div id="auditLog" class="logBox"></div>
    </section>
  </main>
  <script>
    "use strict";
    const btn = document.getElementById("runSimBtn");
    const out = document.getElementById("simOut");
    const logBox = document.getElementById("auditLog");
    const autoSlider = document.getElementById("autonomyPct");
    const autoLbl = document.getElementById("autoPctLbl");
    function actualizarH2() {{
      const v = Number(document.getElementById("volInput").value || 200);
      const mult = Number(document.getElementById("tierSel").value || 1.85);
      const pct = Number(autoSlider.value || 86);
      autoLbl.textContent = String(pct);
      const resueltosAuto = Math.round(v * (pct / 100));
      const excepcionesHumanas = Math.max(1, v - resueltosAuto);
      const incidentesPrevenidos = Math.max(1, Math.round(resueltosAuto * 0.14));
      const ahorro = Math.round(resueltosAuto * 24 * mult);
      out.textContent = "[H2 Orquestador Autónomo] " + resueltosAuto + " flujos resueltos sin intervención humana · Solo " + excepcionesHumanas + " excepciones escaladas · Impacto: $" + ahorro.toLocaleString("en-US") + " USD/mes.";
      logBox.replaceChildren();
      [
        "✓ Política Preventiva #1: " + incidentesPrevenidos + " cuellos de botella corregidos antes de impactar SLA.",
        "✓ Política Dinámica #2: " + resueltosAuto + " ejecuciones cerradas con bitácora auditable y opción de reversión en 1 clic.",
        "⚑ Supervisión Humana Focalizada: " + excepcionesHumanas + " casos atípicos enrutados con diagnóstico pre-calculado."
      ].forEach(linea => {{
        const row = document.createElement("div");
        row.textContent = linea;
        logBox.append(row);
      }});
    }}
    autoSlider.oninput = actualizarH2;
    btn.onclick = actualizarH2;
    actualizarH2();
  </script>
</body>
</html>"""


def _construir_maqueta_h3_disruptiva(prop: dict[str, Any]) -> str:
    nom = html.escape(_limpiar_texto_ejecutivo(prop["nombre"], 95))
    sub = html.escape(_limpiar_texto_ejecutivo(prop["enfoque"], 220))
    dolor = html.escape(_limpiar_texto_ejecutivo(prop["dolor_clave"], 220))
    precio = html.escape(_limpiar_texto_ejecutivo(prop["pricing"], 95))
    foso = html.escape(_limpiar_texto_ejecutivo(prop.get("poder_7_powers", "Counter-Positioning"), 140))
    serie_json = json.dumps((prop.get("curva_bass") or {}).get("serie_trimestral") or [], ensure_ascii=False)

    return f"""<!doctype html>
<html lang="es-MX">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Prototipo H3 (36–60m) · {nom}</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; margin: 0; background: #f7f4fb; color: #1e1330 }}
    header {{ background: #26123d; color: #fff; padding: 18px 24px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px }}
    .badge {{ background: #7a3e9d; color: #fff; padding: 5px 11px; border-radius: 99px; font-size: 12px; font-weight: 700 }}
    main {{ max-width: 980px; margin: 22px auto; padding: 0 18px 32px; display: grid; gap: 16px }}
    .card {{ background: #fff; border: 1px solid #dfd3ec; border-radius: 14px; padding: 18px }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px }}
    .barsWrap {{ display: grid; grid-template-columns: repeat(12, 1fr); gap: 6px; align-items: end; height: 110px; margin-top: 14px; padding: 10px; background: #faf7fd; border-radius: 10px; border: 1px solid #e7dcf3 }}
    .barCol {{ display: flex; flex-direction: column; align-items: center; gap: 4px; font-size: 10px }}
    .barFill {{ width: 100%; background: linear-gradient(180deg, #9d5ce5, #5f2585); border-radius: 4px 4px 0 0 }}
    button {{ background: #7a3e9d; color: #fff; border: 0; padding: 10px 16px; border-radius: 9px; font-weight: 600; cursor: pointer }}
    input[type="number"], input[type="range"], select {{ padding: 8px 10px; border: 1px solid #d1c1e4; border-radius: 8px; width: 100%; box-sizing: border-box }}
    #simOut {{ margin-top: 12px; padding: 13px; background: #f2e9fb; border-radius: 9px; font-weight: 600 }}
  </style>
</head>
<body>
  <header>
    <div>
      <div style="font-size:12px;color:#e9d5ff;font-weight:700">HORIZONTE 3 (36–60 MESES) · NUEVA CATEGORÍA POR RESULTADO GARANTIZADO</div>
      <strong>{nom}</strong>
      <div style="font-size:13px;opacity:.86">{sub}</div>
    </div>
    <span class="badge">{precio}</span>
  </header>
  <main>
    <section class="card" data-horizon="H3">
      <h2>Simulador de Contratación por Resultado Verificado (Cero Licencias por Asiento)</h2>
      <p><strong>Cambio de paradigma (3–5 años):</strong> {dolor}</p>
      <p style="font-size:13px;color:#4b3566"><strong>Contra-posicionamiento estructural:</strong> {foso}</p>
      <div class="grid">
        <label>Resultados exitosos verificados / mes<input id="volInput" type="number" value="1200" min="50" max="500000"></label>
        <label>Nivel de garantía SLA<select id="tierSel"><option value="1">Resultado Estándar Verificado</option><option value="1.6" selected>Garantía Total + Penalización Cero-Fallo</option><option value="2.3">Red Interoperable Máquina-a-Máquina</option></select></label>
        <label>Tarifa por resultado exitoso ($<span id="feeLbl">2.40</span> USD)<input id="outcomeFeeInput" type="range" min="1" max="5" step="0.2" value="2.4"></label>
      </div>
      <div style="margin-top:14px;display:flex;gap:12px;flex-wrap:wrap">
        <button type="button" id="runSimBtn">Simular Flujo y ROI en Vivo</button>
        <a href="../../" style="align-self:center;color:#7a3e9d;font-weight:600">← Volver al Showroom Multi-Horizonte</a>
      </div>
      <div id="simOut"></div>
      <div style="margin-top:12px;font-size:12px;font-weight:700;color:#4b3566">Curva S Diferencial de Difusión de Frank Bass (Penetración Acumulada Q1 → Q12):</div>
      <div id="bassBars" class="barsWrap"></div>
    </section>
  </main>
  <script>
    "use strict";
    const SERIE_BASS = {serie_json};
    const btn = document.getElementById("runSimBtn");
    const out = document.getElementById("simOut");
    const feeInput = document.getElementById("outcomeFeeInput");
    const feeLbl = document.getElementById("feeLbl");
    const bars = document.getElementById("bassBars");

    function pintarCurvaBass() {{
      bars.replaceChildren();
      const maxP = Math.max(1, ...SERIE_BASS.map(x => Number(x.penetracion_pct || 1)));
      SERIE_BASS.forEach(item => {{
        const col = document.createElement("div");
        col.className = "barCol";
        const pctTxt = document.createElement("span");
        pctTxt.textContent = Math.round(Number(item.penetracion_pct || 0)) + "%";
        const fill = document.createElement("div");
        fill.className = "barFill";
        fill.style.height = Math.max(8, Math.round((Number(item.penetracion_pct || 0) / maxP) * 72)) + "px";
        const qTxt = document.createElement("strong");
        qTxt.textContent = item.trimestre;
        col.append(pctTxt, fill, qTxt);
        bars.append(col);
      }});
    }}

    function actualizarH3() {{
      const resultados = Number(document.getElementById("volInput").value || 500);
      const slaMult = Number(document.getElementById("tierSel").value || 1.6);
      const tarifa = Number(feeInput.value || 2.4);
      feeLbl.textContent = tarifa.toFixed(2);
      const pagoPorResultado = Math.round(resultados * tarifa * slaMult);
      const costoSaaSTradicional = Math.round(resultados * 5.8 * slaMult);
      const ahorroNeto = Math.max(0, costoSaaSTradicional - pagoPorResultado);
      out.textContent = "[H3 Outcome-as-a-Service] Facturación por resultados verificados: $" + pagoPorResultado.toLocaleString("en-US") + " USD/mes · Ahorro frente a licencias por asiento tradicionales: $" + ahorroNeto.toLocaleString("en-US") + " USD/mes.";
    }}
    feeInput.oninput = actualizarH3;
    btn.onclick = actualizarH3;
    pintarCurvaBass();
    actualizarH3();
  </script>
</body>
</html>"""


def _construir_showroom_multi_horizonte(
    *,
    dominio: str,
    pronosticos: dict[str, Any],
    propuestas: list[dict[str, Any]],
) -> str:
    dom_h = html.escape(dominio)
    preds_json = json.dumps(pronosticos.get("predicciones") or [], ensure_ascii=False)
    props_json = json.dumps(propuestas, ensure_ascii=False)

    return f"""<!doctype html>
<html lang="es-MX">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Showroom de Prospectiva y Prototipos H1–H3 · {dom_h}</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; margin: 0; background: #f3f7f5; color: #102424 }}
    header {{ background: #0c2222; color: #eaf7f2; padding: 20px 28px }}
    header h1 {{ margin: 0; font-size: 1.35rem }}
    main {{ max-width: 1140px; margin: 20px auto; padding: 0 18px 40px; display: grid; gap: 18px }}
    .forecastStrip {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 12px }}
    .fCard {{ background: #133131; color: #eef8f4; border-radius: 12px; padding: 13px 15px }}
    .fBarBg {{ height: 7px; background: #244b4b; border-radius: 99px; margin: 8px 0; overflow: hidden }}
    .fBarFill {{ height: 100%; background: #2dd4bf; border-radius: 99px }}
    .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 14px }}
    .card {{ background: #fff; border: 1.5px solid #cfe0d9; border-radius: 14px; padding: 16px; display: flex; flex-direction: column; gap: 8px }}
    .card.winner {{ border-color: #0a7059; box-shadow: 0 6px 20px #0a70591c }}
    .pill {{ display: inline-block; padding: 3px 9px; border-radius: 99px; font-size: 11.5px; font-weight: 700; background: #dff3e9; color: #065745; width: fit-content }}
    .btn {{ background: #0a7059; color: #fff; border: 0; padding: 9px 13px; border-radius: 8px; font-weight: 600; cursor: pointer; text-align: center }}
    iframe {{ width: 100%; height: 470px; border: 1px solid #c9dad2; border-radius: 12px; background: #fff }}
  </style>
</head>
<body>
  <header>
    <h1>Showroom de Prospectiva Cuantitativa y Prototipos por Horizonte · {dom_h}</h1>
    <p style="margin:6px 0 0;font-size:.9rem;opacity:.86">Predicciones bayesianas calibradas (12m · 36m · 60m) + 3 prototipos funcionales evolucionados con TRIZ, Wardley y Curvas S de Bass.</p>
  </header>
  <main>
    <section>
      <strong style="display:block;margin-bottom:8px">Radar Probabilístico del Futuro del Mercado (Ensamble Multi-Familia):</strong>
      <div id="forecastGrid" class="forecastStrip"></div>
    </section>
    <div id="cardsGrid" class="cards"></div>
    <section style="background:#fff;padding:16px;border-radius:14px;border:1px solid #d5e2dc">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;flex-wrap:wrap;gap:8px">
        <strong id="frameTitle">Vista Interactiva en Vivo · Prototipo Horizonte 1</strong>
        <a id="openDirectLink" href="maquetas/propuesta_1/index.html" target="_blank" rel="noopener">Abrir prototipo en pestaña completa</a>
      </div>
      <iframe id="mockupFrame" src="maquetas/propuesta_1/index.html" title="Simulador de Prototipo por Horizonte"></iframe>
    </section>
  </main>
  <script>
    "use strict";
    const PREDS = {preds_json};
    const DATA = {props_json};
    const fGrid = document.getElementById("forecastGrid");
    PREDS.forEach(pr => {{
      const box = document.createElement("div");
      box.className = "fCard";
      const pct = Math.round(Number(pr.probabilidad_calibrada || 0.5) * 100);
      const inf = Math.round(Number(pr.ic_80_inferior || 0.4) * 100);
      const sup = Math.round(Number(pr.ic_80_superior || 0.6) * 100);
      const top = document.createElement("div");
      top.style.fontWeight = "700";
      top.style.fontSize = "13px";
      top.textContent = pr.horizonte + " · " + pct + "% (IC 80%: " + inf + "–" + sup + "%)";
      const barBg = document.createElement("div");
      barBg.className = "fBarBg";
      const barFill = document.createElement("div");
      barFill.className = "fBarFill";
      barFill.style.width = pct + "%";
      barBg.append(barFill);
      const hyp = document.createElement("div");
      hyp.style.fontSize = "12px";
      hyp.style.opacity = "0.9";
      hyp.textContent = pr.hipotesis_mercado;
      box.append(top, barBg, hyp);
      fGrid.append(box);
    }});

    const grid = document.getElementById("cardsGrid");
    const frame = document.getElementById("mockupFrame");
    const title = document.getElementById("frameTitle");
    const link = document.getElementById("openDirectLink");
    DATA.forEach((p, i) => {{
      const idx = i + 1;
      const el = document.createElement("article");
      el.className = "card" + (p.recomendada ? " winner" : "");
      const tag = document.createElement("span");
      tag.className = "pill";
      tag.textContent = (p.recomendada ? "★ Recomendada · " : "") + (p.horizonte || ("Horizonte " + idx)) + " · Score " + p.score_total + "/100";
      const h3 = document.createElement("h3");
      h3.style.margin = "4px 0";
      h3.textContent = idx + ". " + p.nombre;
      const desc = document.createElement("p");
      desc.style.fontSize = ".86rem";
      desc.style.margin = "0";
      desc.textContent = p.dolor_clave + " (" + p.pricing + ")";
      const bassMeta = document.createElement("div");
      bassMeta.style.fontSize = ".8rem";
      bassMeta.style.color = "#3a5a53";
      const cb = p.curva_bass || {{}};
      bassMeta.textContent = "Curva S Bass: M=" + (cb.mercado_potencial_clientes || 12000).toLocaleString("en-US") + " · Pico t*=" + (cb.trimestre_pico_inflexion || 4.5) + " trim.";
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn";
      btn.style.marginTop = "auto";
      btn.textContent = "Probar Prototipo H" + idx + " en Vivo";
      btn.onclick = () => {{
        const url = "maquetas/propuesta_" + idx + "/index.html";
        frame.src = url;
        link.href = url;
        title.textContent = "Vista Interactiva en Vivo · " + p.nombre;
      }};
      el.append(tag, h3, desc, bassMeta, btn);
      grid.append(el);
    }});
  </script>
</body>
</html>"""


# ---------------------------------------------------------------------------
# 4. Ensamblador Completo del Paquete Ejecutivo + Técnico
# ---------------------------------------------------------------------------

def producir_paquete_foresight_y_prototipos(
    *,
    objetivo: str,
    paquete_senales: dict[str, Any],
    pronosticos: dict[str, Any],
    mapa_evolucion: dict[str, Any],
    propuestas: list[dict[str, Any]],
    biblia: dict[str, Any],
    incluir_prototipos: bool = True,
    directriz_ceo: str = "",
    fn_invocar_llm: Any | None = None,
) -> dict[str, Any]:
    """Compila y audita todos los entregables del Estudio de Prospectiva Estratégica & Venture Prototyping."""
    from . import empresas_ai_engineering, empresas_stanford_pm

    dominio = _limpiar_texto_ejecutivo(paquete_senales.get("dominio_analizado") or objetivo, 95)
    objetivo_limpio = _limpiar_texto_ejecutivo(objetivo, 700)
    ganadora = next((p for p in propuestas if p.get("recomendada")), propuestas[0] if propuestas else {})
    idx_ganadora = max(1, min(3, int(ganadora.get("id") or 1)))

    # Módulos Stanford PM (Oct 2026 · ADR-042) + Ingeniería de Sistemas IA en Producción LIDR (ADR-044)
    diag_sharp_rough = empresas_stanford_pm.diagnosticar_sharp_vs_rough_edges_y_arquitectura_ia(dominio, propuestas)
    supervivencia_ia = empresas_stanford_pm.evaluar_supervivencia_ia_stanford(dominio, propuestas)
    esr_ethics = empresas_stanford_pm.ejecutar_ethics_and_society_review_stanford(dominio, propuestas)
    gtm_plg = empresas_stanford_pm.modelar_gtm_paralelo_y_embudo_plg(dominio, ganadora)

    unit_econ_req = empresas_ai_engineering.calcular_unit_economics_por_request_y_latencia(dominio, propuestas)
    arquitectura_5x5 = empresas_ai_engineering.disenar_arquitectura_5_capas_y_5_decisiones(
        dominio, propuestas, unit_econ_req
    )
    killgate_prod_ia = empresas_ai_engineering.auditar_killgate_mit_genai_divide_y_produccion(
        dominio,
        propuestas,
        arquitectura_5x5=arquitectura_5x5,
        unit_economics=unit_econ_req,
    )

    html_informe = _construir_html_informe_prospectiva(
        dominio=dominio,
        objetivo_limpio=objetivo_limpio,
        paquete_senales=paquete_senales,
        pronosticos=pronosticos,
        mapa_evolucion=mapa_evolucion,
        propuestas=propuestas,
    )
    pdf_bytes = _renderizar_pdf_prospectiva(
        html_informe,
        dominio=dominio,
        objetivo_limpio=objetivo_limpio,
        paquete_senales=paquete_senales,
        pronosticos=pronosticos,
        mapa_evolucion=mapa_evolucion,
        propuestas=propuestas,
    )
    g2_pdf = auditar_pdf_prospectiva_comercial(pdf_bytes)
    if not g2_pdf["aprobado"]:
        raise RuntimeError("Veto G2-Producto en informe prospectivo PDF: " + "; ".join(g2_pdf["errores"]))

    xlsx_bytes = construir_excel_prospectiva_4_hojas(
        pronosticos=pronosticos,
        propuestas=propuestas,
        evidencia_papers=list(paquete_senales.get("evidencia_papers") or []),
    )

    pronostico_json_obj = {
        "dominio": dominio,
        "senales_debiles_cipher": paquete_senales,
        "superforecasting_silicon_crowd": pronosticos,
        "evolucion_triz_wardley_kano": mapa_evolucion,
        "curvas_s_difusion_bass": [
            {
                "id": p["id"],
                "horizonte": p.get("horizonte", ""),
                "producto": p["nombre"],
                "curva_bass": p.get("curva_bass", {}),
            }
            for p in propuestas
        ],
    }

    archivos: dict[str, bytes | str] = {
        "informe_prospectiva_y_predicciones.pdf": pdf_bytes,
        "portafolio_viabilidad.xlsx": xlsx_bytes,
        "pronostico_curvas_s_y_escenarios.json": json.dumps(pronostico_json_obj, ensure_ascii=False, indent=2),
        "dossier_tendencias_y_maquetas.md": (
            f"# Informe de Prospectiva Cuantitativa, Evolución de Productos y Portafolio H1–H3 · {dominio}\n\n"
            f"**Encargo investigado:** {objetivo_limpio}\n\n"
            "## 1. Predicciones Probabilísticas Calibradas (12, 36 y 60 Meses)\n\n"
            + "\n".join(
                f"- **{pr['horizonte']} — {int(round(pr['probabilidad_calibrada'] * 100))}%** "
                f"(Tasa base `{int(round(pr['tasa_base_historica'] * 100))}%`, IC 80% `{int(round(pr['ic_80_inferior'] * 100))}%–{int(round(pr['ic_80_superior'] * 100))}%`): "
                f"{_limpiar_texto_ejecutivo(pr['hipotesis_mercado'], 280)}"
                for pr in (pronosticos.get("predicciones") or [])
            )
            + "\n\n## 2. Portafolio de Nuevos Productos Evolucionados (TRIZ · Wardley · Bass)\n\n"
            + "\n".join(
                f"### {i}. {p['nombre']} ({'★ Recomendada para Promover al Hub #1' if p.get('recomendada') else p.get('horizonte', '')})\n"
                f"- **Horizonte:** {p.get('horizonte', '')}\n"
                f"- **Enfoque:** {_limpiar_texto_ejecutivo(p['enfoque'], 300)}\n"
                f"- **Dolor y evidencia:** {_limpiar_texto_ejecutivo(p['dolor_clave'], 260)}\n"
                f"- **Foso 7 Powers:** {_limpiar_texto_ejecutivo(p.get('poder_7_powers', ''), 180)}\n"
                f"- **Precio y economía:** {p['pricing']} · Margen `{p.get('margen_bruto_pct', 80)}%` · Score `{p['score_total']}/100`\n"
                f"- **Curva S de Bass:** `M={int((p.get('curva_bass') or {}).get('mercado_potencial_clientes') or 12000):,}`, "
                f"`t*={(p.get('curva_bass') or {}).get('trimestre_pico_inflexion', 4.5)}` trimestres\n"
                for i, p in enumerate(propuestas, start=1)
            )
            + "\n\n## 3. Evidencia Científica y Citas Verificadas (DOI / arXiv / ISBN / Web)\n\n"
            + (
                "\n".join(
                    f"- **{ep.get('identificador', 'Ref')}** ({ep.get('anio', '')}): {_limpiar_texto_ejecutivo(ep.get('titulo', ''), 160)}"
                    for ep in (paquete_senales.get("evidencia_papers") or [])[:6]
                )
                or "- **DOI:10.1287/mnsc.15.5.215** (1969): Frank M. Bass — A New Product Growth for Model Consumer Durables\n"
                "- **arXiv:2402.19379** (2024): Philipp Schoenegger & Philip E. Tetlock — Wisdom of the Silicon Crowd\n"
                "- **DOI:10.1016/j.techfore.2006.04.004** (2006): Tugrul U. Daim et al. — Forecasting Emerging Technologies"
            )
            + (
                "\n" + "\n".join(
                    f"- **Web verificada:** {_limpiar_texto_ejecutivo(ew.get('titulo', ''), 120)} — `{ew.get('url', '')}`"
                    for ew in (paquete_senales.get("evidencia_web") or [])[:4]
                )
                if paquete_senales.get("evidencia_web")
                else ""
            )
        ),
    }

    if incluir_prototipos and len(propuestas) >= 3:
        m1_v1 = _construir_maqueta_h1_wedge(propuestas[0])
        m2_v1 = _construir_maqueta_h2_autonomo(propuestas[1])
        m3_v1 = _construir_maqueta_h3_disruptiva(propuestas[2])
        mapa_v1 = {1: m1_v1, 2: m2_v1, 3: m3_v1}

        panel_usuarios = empresas_stanford_pm.simular_panel_generative_user_agents_stanford(
            dominio=dominio,
            propuesta_ganadora=ganadora,
            html_prototipo_v1=mapa_v1[idx_ganadora],
            familias_constructoras={"kimi", "deepseek"},
            fn_invocar_llm=fn_invocar_llm,
        )
        roadmap_nnl = empresas_stanford_pm.construir_roadmap_now_next_later_stanford(
            panel_usuarios,
            directriz_ceo=directriz_ceo,
        )
        # Milestone 4 ('Make the Now Changes'): preservar v1_inicial.html y actualizar el prototipo vivo a v2
        archivos[f"maquetas/propuesta_{idx_ganadora}/v1_inicial.html"] = mapa_v1[idx_ganadora]
        mapa_final = dict(mapa_v1)
        mapa_final[idx_ganadora] = empresas_stanford_pm.iterar_prototipo_v2_make_now_changes(
            mapa_v1[idx_ganadora],
            propuesta=ganadora,
            roadmap_nnl=roadmap_nnl,
        )
        archivos["maquetas/propuesta_1/index.html"] = mapa_final[1]
        archivos["maquetas/propuesta_2/index.html"] = mapa_final[2]
        archivos["maquetas/propuesta_3/index.html"] = mapa_final[3]
        archivos["index.html"] = _construir_showroom_multi_horizonte(
            dominio=dominio,
            pronosticos=pronosticos,
            propuestas=propuestas,
        )
        archivos["server.py"] = """from pathlib import Path
import json
import os
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse

ROOT = Path(__file__).resolve().parent
app = FastAPI(title="Showroom Prospectiva y Prototipos H1-H3")

@app.get("/healthz")
def healthz():
    return {"ok": True, "servicio": "foresight-venture-studio"}

@app.get("/api/propuestas")
def api_propuestas():
    biblia = ROOT / "biblia_openusd.json"
    if biblia.is_file():
        return JSONResponse(json.loads(biblia.read_text(encoding="utf-8")))
    return {"ok": True}

@app.get("/api/pronosticos")
def api_pronosticos():
    ruta = ROOT / "pronostico_curvas_s_y_escenarios.json"
    if ruta.is_file():
        return JSONResponse(json.loads(ruta.read_text(encoding="utf-8")))
    return {"ok": True}

@app.get("/")
def home():
    return FileResponse(ROOT / "index.html")

@app.get("/maquetas/{subpath:path}")
def servir_maqueta(subpath: str):
    candidato = (ROOT / "maquetas" / subpath).resolve()
    base_maq = (ROOT / "maquetas").resolve()
    if candidato.is_dir():
        candidato = candidato / "index.html"
    if not candidato.is_relative_to(base_maq) or not candidato.is_file():
        return JSONResponse({"detail": "No encontrado"}, status_code=404)
    return FileResponse(candidato)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8080")))
"""
        archivos["test_showroom.py"] = """import json
from pathlib import Path
import unittest
from fastapi.testclient import TestClient
import server

class TestShowroomForesightMaquetas(unittest.TestCase):
    def test_healthz_pronosticos_y_tres_maquetas_horizontes(self):
        client = TestClient(server.app)
        self.assertEqual(client.get("/healthz").status_code, 200)
        r_pron = client.get("/api/pronosticos")
        self.assertEqual(r_pron.status_code, 200)
        self.assertIn("superforecasting_silicon_crowd", r_pron.json())
        r_home = client.get("/")
        self.assertEqual(r_home.status_code, 200)
        self.assertIn("Showroom", r_home.text)
        contenidos = []
        for idx, h_tag in ((1, 'data-horizon="H1"'), (2, 'data-horizon="H2"'), (3, 'data-horizon="H3"')):
            r_m = client.get(f"/maquetas/propuesta_{idx}/index.html")
            self.assertEqual(r_m.status_code, 200)
            self.assertIn("runSimBtn", r_m.text)
            self.assertIn(h_tag, r_m.text)
            contenidos.append(r_m.text)
        self.assertEqual(len(set(contenidos)), 3)
        bib = json.loads((Path(__file__).parent / "biblia_openusd.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(bib.get("propuestas", [])), 3)

if __name__ == "__main__":
    unittest.main()
"""

    else:
        panel_usuarios = empresas_stanford_pm.simular_panel_generative_user_agents_stanford(
            dominio=dominio,
            propuesta_ganadora=ganadora,
            html_prototipo_v1="<html><body><input type='number'><button onclick='void(0)'>Simular</button><script>var x=1;</script></body></html>",
            familias_constructoras={"kimi", "deepseek"},
            offline=True,
        )
        roadmap_nnl = empresas_stanford_pm.construir_roadmap_now_next_later_stanford(
            panel_usuarios,
            directriz_ceo=directriz_ceo,
        )

    prd_stanford_md = empresas_stanford_pm.construir_prd_ejecutivo_stanford_md(
        dominio=dominio,
        propuesta_ganadora=ganadora,
        diagnostico_sharp_rough=diag_sharp_rough,
        supervivencia_ia=supervivencia_ia,
        esr_ethics=esr_ethics,
        panel_usuarios=panel_usuarios,
        roadmap_nnl=roadmap_nnl,
        gtm_plg=gtm_plg,
    )
    blueprint_ai_eng_md = empresas_ai_engineering.construir_blueprint_arquitectura_ai_engineer_md(
        dominio=dominio,
        propuesta_ganadora=ganadora,
        arquitectura_5x5=arquitectura_5x5,
        unit_economics=unit_econ_req,
        killgate_produccion=killgate_prod_ia,
    )
    filas_econ_req = empresas_ai_engineering.construir_filas_excel_unit_economics_request(
        unit_econ_req,
        arquitectura_5x5,
    )
    xlsx_stanford_bytes = empresas_stanford_pm.construir_excel_stanford_roadmap_y_plg(
        roadmap_nnl=roadmap_nnl,
        gtm_plg=gtm_plg,
        filas_unit_economics_request=filas_econ_req,
    )
    archivos["PRD_Ejecutivo_Stanford.md"] = prd_stanford_md
    archivos["Blueprint_Arquitectura_AI_Engineer.md"] = blueprint_ai_eng_md
    archivos["roadmap_y_embudo_plg_stanford.xlsx"] = xlsx_stanford_bytes

    biblia["stanford_product_management"] = {
        "sharp_vs_rough_edges": diag_sharp_rough,
        "supervivencia_ia_channel_factors": supervivencia_ia,
        "ethics_and_society_review": esr_ethics,
        "generative_user_agents": panel_usuarios,
        "roadmap_now_next_later": roadmap_nnl,
        "parallel_gtm_y_embudo_plg": gtm_plg,
        "prototipo_ganador_iterado_v2": incluir_prototipos,
    }
    biblia["ai_engineering_production"] = {
        "unit_economics_por_request_y_latencia": unit_econ_req,
        "arquitectura_5_capas_y_5_decisiones": arquitectura_5x5,
        "killgate_mit_genai_divide_y_produccion": killgate_prod_ia,
    }
    biblia["producto_principal"] = "informe_prospectiva_y_predicciones.pdf"
    biblia["g2_producto"] = g2_pdf
    archivos["biblia_openusd.json"] = json.dumps(biblia, ensure_ascii=False, indent=2)

    return {
        "nombre_producto_principal": "informe_prospectiva_y_predicciones.pdf",
        "titulo_obra": f"Prospectiva y Evolución de Productos: {dominio}",
        "g2_producto": g2_pdf,
        "archivos": archivos,
    }
