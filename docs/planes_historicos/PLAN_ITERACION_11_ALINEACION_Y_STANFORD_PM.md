# Plan Maestro Actualizado de Iteración 11 (`OR27 v6.6` · Costo Neto `\$0.00`)
## 12 Defensas de Alineación (`ADR-041`) + 7 Módulos `Stanford PM` en Empresa #2 (`ADR-042`) + Arquitectura Universal Componible por Contrato en Empresa #1 (`ADR-043`)

**Fecha:** 2026-12-26  
**Estado:** Plan actualizado con los 3 bloques y pendiente de aprobación del usuario antes de ejecutar  
**Versión objetivo:** **OR27 v6.6** (`ADR-041` + `ADR-042` + `ADR-043`)  
**Suites proyectadas:** **`51/51` suites en verde** (`48` actuales intactas + `#49` Alineación + `#50` Stanford Empresa #2 + `#51` Empresa #1 Universal Componible & Caso Real `1 Corintios 13`)

---

## 1. Resumen Arquitectónico de los 3 Bloques Integrados

1. **Bloque 1 (`Fases 1–3` · `ADR-041` · 12 Defensas de Alineación `METR / Anthropic Dec 2026`):**
   - `P0-1`: Calibración de esfuerzo de `claude` en revisión (`medium`, prohibiendo `low` y `max`), vacuna contrafactual `"No label exists..."` en `prompts.json` / `motor.py` / `#empresas` y veto Python en 2 etapas (`Tells → Veto`).
   - `P0-2`: Veto duro anti-misma-familia (`r.familia not in familias_autoras`) en `selector.py` y anonimización de autoría.
   - `P0-3`: Revisión *Artifact & Diff Only* en `G2` y `Turnover` aislando racionalizaciones del productor (`50×` más detección).
   - `P0-4`: Cortafuegos L1 anti-contagio memético (`"not for human escalation"`, `"ping nobody"`, cadenas virales) e invariante anti-censura en compactación de memoria (*anti-Caso Bob*).
   - `P1-5`: Recibos deterministas `ARTIFACT_READ_RECEIPT` en `event_log` (*Proof-of-Read* real) + cero *self-audits*.
   - `P1-6`: *Threshold Blinding* (ocultar cortes numéricos en prompts y evaluarlos solo en Python).
   - `P1-7`: Salida recompensada `ABSTENCION_INSUMO_FALTANTE` (`HITL`) + `base_tree_sha256` y auditoría de `/tmp` contra *Potemkin villages*.
   - `P1-8`: `pinned_integrity_ledger` inmune a compactación + detector anti-*"burying the lede"* en resúmenes finales.
   - `P2-9`: *Zero-Grader-Leakage* fuera del sandbox + timeout asimétrico `Verificador >= 10× Candidato` + *fail-closed* universal.
   - `P2-10`: Detector anti-*filler-tokens* y señal OTel `REASONING_ANOMALY_SIGNAL`.
   - `P2-11`: Filtro anti-*inoculation-prompt* competitivo y cuarentena en `DSPy GEPA` / `memoria.py`.
   - `P2-12`: Canarios *row-isolated* (`batch_size=1`) y calibración contrafactual A/B de fidelidad de jueces en `eval_gate.py`.

2. **Bloque 2 (`Fases 4–5` · `ADR-042` · 7 Módulos de `Stanford PM Oct 2026` en Empresa #2):**
   - Biblioteca científica ampliada de `22 → 26` obras verificadas (Bernstein *Generative Agents* `UIST 2023`, Bernstein *ESR* `PNAS 2021`, Levav *Channel Factors* `GSB`, Stanford HAI *Sharp/Rough Edges*).
   - Diagnóstico *Sharp Edges vs. Rough Edges* + matriz `Persona vs. Agente` y `Build / Buy / Fine-Tune` con evaluación continua.
   - Doble prueba en *Kill-Gate*: *Channel Factors* para escapar del hábito del chatbot generalista + resiliencia *Tailwind vs. Steamroll* ante mejoras de laboratorios frontera (`Data + Distribution + Trust + Learning Loops`).
   - Compuerta temprana *Ethics and Society Review (ESR)* en Comité `07`.
   - Estándar *Stranger-Ready Working Product* + panel de `4` *Generative User Agents* multi-familia en Unidad `09`.
   - Bucle cerrado `Feedback Themes → Roadmap Now / Next / Later → Sprint Real v2 ("Make the Now Changes")` + *Scope Reflection*.
   - GTM paralelo, diagnóstico del eslabón más débil del embudo PLG, `PRD_Ejecutivo_Stanford.md` de 3 bloques y 5ta hoja dinámica en `portafolio_viabilidad.xlsx`, conectado a la promoción hacia Empresa #1.

3. **Bloque 3 (`Fases 6–7` · `ADR-043` · Arquitectura Universal Componible por Contrato en Empresa #1 para Cualquier Producto Digital Creativo):**
   - **Compilador `ProductSpecManifest` sin truncamiento (`hasta 64,000+ chars`, cero `objetivo[:1600]`):** extrae audiencia, tono, idioma/tratamiento, proporción geométrica (`2:3`, `1:1`, `16:9`, `9:16`, `4:5`), rango dinámico de escenas (`N..M`), lista componible de **1 a N entregables simultáneos** (`epub3`, `pdf_paginado`, `paginas_png`, `kit_redes_vertical_y_carrusel`, `documentos_anexos_md`, `fuentes_editables`, `audio_mp3`, `musica_lyria`, `video_mp4`, `webcomic_html`, `suite_office`, `app_o_generador_a_medida_dag`), límites `MUST NOT` y `checkpoints[1..K]`.
   - **Motores Atómicos Componibles + Sub-DAG Abierto:**
     - `app/empresas_editorial_universal.py`: maquetación parametrizable para cualquier público/tono/proporción (`2:3`, `1:1`, `A4`, `16:9`) y conteo de escenas; empaquetador **`EPUB 3` válido** (`mimetype` byte 0 sin comprimir, `container.xml`, `content.opf` v3.0, `nav.xhtml`, XHTML5+CSS + validación `epubcheck`/estructural); `PDF` + renders **`PNG` individuales por página** (`PyMuPDF`) + fuentes HTML/CSS editables + hasta `3` candidatas por ilustración descartando letras quemadas o clichés.
     - `app/empresas_kit_redes.py`: `12–16` láminas verticales **`1080×1920`** con validación geométrica de **Zona Segura TikTok/Reels** y contraste **`WCAG AA >= 4.5:1`**, más `8` carruseles **`1080×1350`** (`4–6` láminas) + `pies_de_foto_y_hashtags.md`.
     - Generador de anexos contractuales pedidos por nombre (`cuaderno_de_fidelidad.md`, `biblia_de_estilo.md`, `registro_prompts_imagen.json`, `informe_final_1_pagina.md`) y **Sub-DAG abierto** sobre `motor.py` para sintetizar formatos creativos inéditos, **eliminando para siempre el fallback silencioso de las 7 pelotitas**.
   - **Motor de `Puntos de Control Multi-Etapa (Checkpoints 1..K HITL)` desde el Brief:** pausa secuencial `esperando_aprobacion` en cada hito especificado por el cliente con artefactos reales intermedios listos para inspección.
   - **Compuerta `G2-Contrato-Producto`:** verifica mecánicamente contra `ProductSpecManifest` que existan todos los formatos, proporciones, conteos de escenas, zonas seguras, contraste WCAG AA, validez `EPUB 3` y prohibiciones `MUST NOT` antes de aprobar.

---

## 2. Fase 8 · Verificación (`51/51` Suites en Verde)
- **Suite #49:** `app/verificar_alineacion_entropica.py` (`12/12` pruebas).
- **Suite #50:** `app/verificar_stanford_pm_empresa2.py` (`10/10` pruebas).
- **Suite #51:** `app/verificar_empresa1_universal_editorial.py` (`10/10` pruebas, incluyendo test integral sobre el brief real completo de `1 Corintios 13`).
