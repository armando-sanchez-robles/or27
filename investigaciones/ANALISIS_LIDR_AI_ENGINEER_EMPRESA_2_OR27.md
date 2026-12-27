# Análisis Arquitectónico de `[Ebook] De Developer a AI Engineer - LIDR.pdf` (`57/57` Páginas) para la Empresa #2 (`agencia-radar-maquetas-saas`)

- **Fuente analizada al 100 % (`57/57` páginas):** `[Ebook] De Developer a AI Engineer - LIDR.pdf` — *Álvaro Moya (CTO, fundador de LIDR.co) & Antonio Pérez (CIO, Director Técnico Máster AI Engineering)*, edición 2026.
- **Empresa objetivo en OR27:** **Empresa #2 (`agencia-radar-maquetas-saas` — *Instituto de Prospectiva Cuantitativa, Evolución de Productos & Venture Studio*)**, actualmente en `OR27 v6.6` (`ADR-038` + `ADR-042` Stanford PM).

---

## 1. Filtro Crítico: Qué Descartamos, Qué Ya Tiene OR27/Empresa #2 y Qué Aporta Valor Nuevo Real

### A. Descartado (0 % ruido comercial)
- **Capítulo 09 (`págs. 50–57`):** embudo comercial del Máster de LIDR, precios/financiación FUNDAE, testimonios de alumnos y formulario de admisión. Se descarta por completo.
- **Herramientas redundantes para el motor interno de OR27:** `Streamlit / Chainlit` como UI final o `LangChain` lineal (OR27 ya opera un grafo propio Zero-Trust sobre Cloud SQL + `pgvector` + `Cohere Rerank 5.0 Pro` + `10` familias independientes + `G0–G2`).

### B. Capacidades del Ebook que OR27 / Empresa #2 YA Cubren (No Duplicar)
- **Búsqueda híbrida `pgvector` + FTS + Cross-Encoder Rerank sobre top-K:** ya activa en `app/memoria.py` y `app/empresas_academia.py`.
- **Contratos JSON/Pydantic tipados entre nodos y estado durable fuera del prompt:** ya activos en `app/contratos.py`, `app/cola.py` y el expediente `OpenUSD` (`v0.1 -> v1.0`).
- **Separación de negocio *Sharp Edges vs. Rough Edges* y supervivencia frente a chatbots generalistas:** recién implementada con la metodología de **Stanford PM (`ADR-042`)** en `app/empresas_stanford_pm.py`.

### C. La Brecha Exacta que este Documento SÍ Cierra en la Empresa #2
Con `ADR-038` (Prospectiva/Bass/TRIZ/Wardley) y `ADR-042` (Stanford PM/Generative Users/GTM), la Empresa #2 ya piensa como un **Chief Futurist + VP of Product de Stanford**, pero **todavía no audita ni diseña sus propuestas (`H1`, `H2`, `H3`) con el rigor de un Principal AI Systems Architect / CTO de Producción**:
1. Hoy `Unidad 06 · Economía Unitaria` asume un margen bruto estático (`80–85 %`) sin calcular el **`coste por request` bottom-up en tokens** ni el **presupuesto de latencia `p50 / p95`** (la 2da barrera mundial a producción según LangChain jun-2026: `20 %`).
2. Hoy `Unidad 04 / 08` no obliga a separar cada flujo del nuevo producto en la tríada **`Código Determinista` (`0 ms`, `$0`) vs. `Modelo de Decisión ML/SLM` (`<25 ms`, probabilidad calibrada) vs. `LLM Frontera` (`Modelo por Fase + Prompt Caching -90 %`)**, ni decide explícitamente entre **`CAG` (*Cache-Augmented Generation*) y `RAG Híbrido`**, ni pasa un filtro **Anti-*Agent Washing*** (Gartner: `>40 %` de proyectos agénticos cancelados antes de fin de 2027 por meter agentes donde bastaba flujo determinista o un modelo de decisión).
3. Hoy `Unidad 07 · Comité Socio Escéptico` no evalúa formalmente la causa #1 del **`95 %` de fracaso en P&L del estudio MIT NANDA (*The GenAI Divide*)**: el **`Learning Gap`** y la matriz **`Demo vs. Sistema en Producción`** (`pág. 16`).
4. Al promover un prototipo ganador de la Empresa #2 a la Empresa #1 (`POST /api/empresas/corridas/{id}/promover-hub`), se envía el `PRD_Ejecutivo_Stanford.md` comercial/producto, pero falta adjuntar el **`Blueprint_Arquitectura_AI_Engineer.md` (5 Capas + 5 Decisiones + 7 KPIs semanales)** para que Ingeniería (`09`) construya un sistema operable y no solo una demo.

---

## 2. Las 5 Adiciones de Alto Valor Real para la Empresa #2 (Costo Neto `$0.00`)

### Adición 1 · Calculadora Bottom-Up de `Unit Economics por Request` y `Presupuesto de Latencia p50/p95` (`Unidad 06 · Economía Unitaria` + 3ra Hoja en `roadmap_y_embudo_plg_stanford.xlsx`)
- **Base en el PDF:** *Cap. 03 (`p. 14–16`, LangChain State of Agent Engineering jun-2026: Latencia `20 %` 2da barrera mundial) y Cap. 08 (`p. 46–48`, Las 4 palancas de ahorro: reparto de decisiones, schemas mínimos por nodo, modelo por fase y prompt caching al `10 %` del precio base).*
- **Qué suma a Empresa #2:**
  - Sustituye el margen supuesto por un **modelo cuantitativo bottom-up por acción del usuario** para cada candidato (`H1`, `H2`, `H3`):
    - Calcula `Coste_Ingenuo_USD_por_Request` (*pasar toda la transcripción a un LLM frontera sin caché*) vs. `Coste_Optimizado_USD_por_Request` aplicando las **4 palancas arquitectónicas** (`% resuelto por código/modelo de decisión`, `reducción por schemas tipados`, `ruteo modelo planificador -> modelo ejecutor/SLM` y `hit-rate de Prompt Caching al 90 % de descuento`).
    - Calcula `Latencia_p50_ms` y `Latencia_p95_ms` estimadas por paso (`Retrieval top-20 + Rerank`, `Modelo de Decisión`, `LLM Streaming`) verificando que cumpla el SLA de experiencia del usuario.
    - Añade la 3ra pestaña dinámica **`Unit Economics por Request IA`** en `roadmap_y_embudo_plg_stanford.xlsx` con fórmulas Excel auditadas (`0` errores y preservando intactas las 4 hojas de `portafolio_viabilidad.xlsx`).

### Adición 2 · Diseñador de las `5 Capas` y las `5 Decisiones de Arquitectura Agéntica` + Test Anti-*Agent Washing* (`Unidad 04 · Evolución Sistemática` & `Unidad 08/09 · Fundición`)
- **Base en el PDF:** *Cap. 03 (`p. 15`, Gartner `>40 %` cancelación por Agent Washing), Cap. 05 (`p. 24–32`, Las 5 Capas: Datos, CAG vs. RAG, Orquestación, Guardrails, Evaluación) y Cap. 06 (`p. 33–41`, Las 5 Decisiones).*
- **Qué suma a Empresa #2:**
  - Para cada producto propuesto (`H1`, `H2`, `H3`), genera automáticamente su **Ficha de Arquitectura de 5 Capas y 5 Decisiones**:
    1. **Decisión 1 (Anti-*Agent Washing*):** justifica si la arquitectura óptima es `Flujo Determinista + LLM puntual`, `Agente Único con Tools Acotadas` o `Grafo Multi-Agente con Estado`, vetando arquitecturas multi-agente infladas sin necesidad real.
    2. **Decisión 2 (Presupuesto de Contexto):** define los **schemas tipados exactos** que cruzan entre pasos (cero paso de historial crudo).
    3. **Decisión 3 (Estado y Resiliencia):** especifica qué estado vive fuera del modelo (checkpoints transaccionales e idempotencia).
    4. **Decisión 4 (Reparto Tripartito `Código` / `Modelo de Decisión ML-SLM` / `LLM`):** desglosa explícitamente qué porcentaje y qué subtareas del producto resuelve código puro (`0 ms`), qué subtareas resuelve un **modelo de decisión supervisado o SLM especializado** (clasificación, scoring, detección de anomalías con score `0..1`) y cuáles van a un LLM, más la elección fundamentada **`CAG` vs. `RAG Híbrido`**.
    5. **Decisión 5 (Umbral de Confianza $\tau$ y Retorno Humano):** define el umbral numérico de confianza bajo el cual el sistema no ejecuta solo y escala a humano con expediente pre-armado.

### Adición 3 · Compuerta Kill-Gate *MIT GenAI Divide (`95 %` P&L Failure) & Matriz Demo vs. Sistema* (`Unidad 07 · Comité Socio Escéptico`)
- **Base en el PDF:** *Cap. 02 (`p. 7`, Stack Overflow: `84 %` adopción vs. `29 %` confianza), Cap. 03 (`p. 13`, MIT NANDA: `95 %` de pilotos sin impacto en P&L por el `Learning Gap`; `67 %` éxito en soluciones verticales integradas vs. `22 %` genéricas) y Tabla `Demo vs. Sistema` (`p. 16`).*
- **Qué suma a Empresa #2:**
  - Amplía el *Kill-Gate* de `Unidad 07` con 3 verificaciones de ingeniería de producción:
    1. **Cierre del *Learning Gap* (MIT NANDA):** exige que todo candidato defina su mecanismo concreto de aprendizaje operativo en el flujo del cliente (captura de correcciones, memoria episódica/reglas por cuenta y mejora medible sin depender de reentrenar un LLM gigante).
    2. **Auditoría `Demo vs. Sistema` (5 invariantes de `p. 16`):** rechaza propuestas cuyo margen bruto real caiga por debajo del umbral al simular picos de `requests/usuario/mes` o que carezcan de estado externo y ruta de retorno humano.
    3. **Veto por *Agent Washing*:** devuelve a `Unidad 04` cualquier propuesta que use un bucle multi-agente costoso para una tarea resoluble con `Código + Modelo de Decisión`.

### Adición 4 · `Blueprint_Arquitectura_AI_Engineer.md` + Cuadro de Mando Semanal de `7 KPIs de Producción` y `RAGAS` Golden Set (`Unidad 10 · Laboratorio` & `Unidad 11 · Mesa G2`)
- **Base en el PDF:** *Cap. 03 (`p. 14`, paradoja `89 %` observabilidad vs. `52.4 %` evals offline / `37.3 %` evals online), Cap. 07 (`p. 44`, `RAGAS` en CI) y Cap. 08 (`p. 49`, Tabla «Qué mide un AI Engineer cada semana»).*
- **Qué suma a Empresa #2:**
  - Genera el entregable **`Blueprint_Arquitectura_AI_Engineer.md`** (100 % limpio de jerga interna de OR27) con las 5 capas, las 5 decisiones, el cálculo de `Coste por Request` y el **Cuadro de Mando Semanal de 7 KPIs** listo para operar el producto desde el día 1:
    1. `Coste por request y por paso` (presupuesto de tokens por nodo).
    2. `Latencia p50 / p95` (presupuesto en milisegundos por capa).
    3. `Faithfulness & Answer Relevancy (RAGAS)` (tasa máxima de alucinación tolerada).
    4. `Context Precision & Context Recall` (calidad del retrieval sobre top-20).
    5. `Tasa de escalado a humano (%)` (calibración del umbral $\tau$ de la Decisión 5).
    6. `Confianza media del modelo de decisión` (detector temprano de *data drift* en triaje).
    7. `Resultado de Evals en CI (Golden Test Set)` (compuerta de regresión en cada cambio de prompt, chunking o modelo).
  - **Sinergia automática Empresa #2 $\to$ Empresa #1:** al pulsar **«Promover al Hub #1»**, `promover_maqueta_al_hub_evolucion()` adjunta tanto el `PRD_Ejecutivo_Stanford.md` (qué construir y por qué ganará en el mercado) como el `Blueprint_Arquitectura_AI_Engineer.md` (cómo construirlo con las 5 capas, coste/request acotado y evals en CI).

### Adición 5 · Enriquecimiento de Señales `CIPHER` y Biblioteca Científica (`+3` Estudios Primarios Verificados en `biblioteca_departamental`)
- **Base en el PDF:** *Estudios empíricos primarios citados en Caps. 02, 03, 05 y 07.*
- **Qué suma a Empresa #2 (`32 -> 35` obras en Cloud SQL):**
  1. **MIT NANDA Initiative (2025/2026)** — *The GenAI Divide: State of AI in Business (`95 %` Pilot P&L Gap & Workflow Learning Loops)* en `01 · Observatorio de Tendencias`.
  2. **Es, James, Espinosa-Anke & Schockaert (EACL 2024, `arXiv:2309.15217`) + LangChain (2026)** — *RAGAS: Automated Evaluation of Retrieval Augmented Generation & State of Agent Engineering* en `10 · Laboratorio de Experimentos`.
  3. **Moya & Pérez (LIDR 2026) / Gartner Agentic Systems Synthesis** — *5-Layer Production AI Architecture, Decision Models vs. LLMs & Per-Request Token FinOps* en `06 · Economía Unitaria`.
