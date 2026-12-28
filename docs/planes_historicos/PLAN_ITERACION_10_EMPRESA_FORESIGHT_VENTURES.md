# Plan de Iteración 10 · Transformación Corporativa de la Empresa #2: Instituto de Prospectiva Cuantitativa, Evolución Científica de Productos & Venture Studio (`OR27 v6.3` · Costo Incremental \$0.00)

**Fecha:** 2026-12-26  
**Estado:** Implementado y verificado (`OR27 v6.3` · `ADR-038` · Suite #46 `10/10` en verde)  
**Versión objetivo:** **OR27 v6.3** (`ADR-038`)  
**Empresa objetivo:** `agencia-radar-maquetas-saas` (**Empresa #2**, conservando su `id` canónico y circuito cerrado en 1 clic hacia **Empresa #1** `estudio-imagineering-hub`)  
**Invariantes obligatorios (`AGENTS.md`):**
1. **Cero secretos y cero PII** en código, pruebas, biblioteca científica y logs (bloqueo automático de conectores externos cuando `G0` detecte PII).
2. **No limitar Google AI Ultra 20x en operación diaria:** `modo_predeterminado` en `inventario/precios_modelos.json` permanece intacto en `simulacion_paralela`.
3. **Cero precios fijos en código:** todas las tarifas y guardas FinOps viven únicamente en `inventario/precios_modelos.json`.
4. **Compatibilidad total y CI en verde:** preservar el 100 % de las **45 suites existentes** y sumar la **Suite #46 (`app/verificar_empresa_foresight.py`)**, manteniendo en verde `node --check app/ui.js`, `node --check app/empresas_ui.js`, `python -X utf8 -B -m evaluacion.eval_gate` y `python -X utf8 -B -m app.ejecutar_pruebas`.

---

## 1. Diagnóstico Honesto del Estado Actual de la Empresa #2

Al auditar el código actual de `agencia-radar-maquetas-saas` en `app/empresas_gemelas.py`, encontramos **5 limitaciones reales** frente a lo que debe hacer una firma de frontera:

1. **No predice el futuro ni modela leyes de evolución de productos:** salta de un "observatorio" genérico directo a precios de micro-SaaS, sin escaneo de señales débiles (*fringe signals*), sin cienciometría de papers/patentes tempranas (`18–60` meses antes del mercado), sin probabilidades bayesianas calibradas (*Superforecasting*) y sin leyes formales de evolución tecnológica (`TRIZ`, `Wardley`, `Kano`, `Curva S de Bass`).
2. **No ejecuta herramientas empíricas vivas dentro de los departamentos:** pese a que OR27 ya tiene conectados y pagados `Tavily`, `Grok Live X`, `OpenAlex/arXiv`, `SEC EDGAR XBRL`, `FRED`, `Tiingo`, `Wolfram|Alpha` y `CodeAgent`, hoy la Empresa #2 no dispara ninguno durante sus corridas.
3. **Biblioteca científica incompleta (solo 4 obras en total y 5 departamentos vacíos):** `arquitectura_categoria`, `economia_unitaria`, `fundicion_maquetas_beta`, `laboratorio_experimentos` y `mesa_portafolio_g2` tienen hoy `literatura_base: []`.
4. **3 candidatas y 3 maquetas casi idénticas:** `_sintetizar_candidatas_radar` produce siempre los mismos tres subtítulos (`Wedge Operativo`, `Copilot Multi-Equipo`, `API & Compliance Vault`) con puntajes fijos (`88.8`, `83.2`, `84.3`), y las 3 maquetas HTML usan exactamente el mismo formulario de horas ahorradas.
5. **Aún no tiene la arquitectura corporativa completa de `ADR-037`:** le falta `00 · Dirección General / Managing Partner`, activación dinámica de *Pods* según si el encargo es *Predicción/Prospectiva pura* o *Invención + Lote de Prototipos*, cajas de herramientas por departamento (*Scoped Toolboxes*) y compuertas específicas de devolución de *Input* entre áreas científicas, econométricas y de prototipado.

---

## 2. Fundamento Científico e Industrial: Cómo Operan las Firmas Reales que Predicen el Futuro e Inventan Productos

El rediseño replica y combina **cuatro metodologías comprobadas empíricamente** en la industria y la literatura científica:

1. **Prospectiva Estratégica Cuantitativa (`Future Today Strategy Group / Amy Webb`, `IFTF`, `RAND Delphi & Horizon Scanning`):**
   - El futuro no se "adivina": se rastrea desde **los márgenes hacia el centro** (*Fringe → Mainstream*).
   - Proceso sistemático de 6–10 pasos de Amy Webb (*The Signals Are Talking* + *Convergence Outlook 2026*): **(1)** captura de **señales débiles** en ciencia/patentes (`arXiv`/`OpenAlex`), capital/regulación (`SEC`/`FRED`) y fricciones de comportamiento humano; **(2)** detección de patrones ocultos **`CIPHER`** (*Contradictions, Inflections, Practices, Hacks, Extremes, Rarities*); **(3)** cruce de incertidumbres **`STREEEP+W`**; **(4)** cálculo cuantitativo de **ETA (tiempo de llegada al mercado)**; **(5)** matriz de escenarios plausibles (`12m`, `36m`, `60m`); y **(6)** *pressure-testing* estratégico.
2. **Superforecasting Bayesiano y *"Sabiduría de la Multitud de Silicio"* (`Tetlock`, `Halawi et al. 2024 arXiv:2402.18563`, `ForecastBench ICLR 2025 arXiv:2409.19839`, `Schoenegger & Tetlock 2024`):**
   - Un solo LLM sufre sesgos de sobreconfianza o tibieza (*hedging*). En cambio, **Schoenegger y Tetlock (2024)** demostraron en torneos reales que **agregar predicciones independientes de un ensamble diverso de familias de LLMs (*Silicon Crowd*) anclado en tasas base (*Outside View*) y evidencia RAG alcanza la precisión de multitudes humanas calibradas por Brier Score** ($BS = \frac{1}{N}\sum (p_i - o_i)^2$). OR27 posee **10 familias matemáticas independientes**, ideal para operar un panel real de *Silicon Crowd Superforecasting*.
3. **Leyes Científicas de Evolución de Productos y Torneos de Ideas (`TRIZ` Altshuller / Fey & Rivin, `Wardley Maps`, `Curva S de Difusión de Bass 1969`, `Kano 1984` y `Wharton Innovation Tournaments` Terwiesch, Girotra & Mollick 2010–2026):**
   - **Evolución de sistemas (`TRIZ` + `Wardley` + `Kano`):** todo producto evoluciona aumentando su **Idealidad** ($\frac{\sum \text{Funciones Útiles}}{\sum \text{Costo + Fricción Cognitiva}}$), acortando la cadena de pasos humanos (*de herramienta manual → asistida → autónoma/invisible*), moviendo sus componentes de *Génesis → Custom → Producto → Commodity* (`Wardley`) y sufriendo decaimiento de atributos (`Kano`: lo que hoy deslumbra, en 24 meses es requisito básico).
   - **Torneos de Innovación contra la convergencia de IA (`Girotra, Terwiesch & Ulrich, Management Science 2010` + `Terwiesch, Meincke, Girotra, Mollick et al., POM 2026 DOI:10.1177/10591478261474243`):** Wharton demostró que pedir muchas ideas a un solo modelo colapsa la diversidad (*Nature Human Behaviour 2025*), pero **generar semillas independientes entre distintos proveedores de modelos con restricciones ortogonales y luego filtrarlas en torneo** multiplica por `7×` la probabilidad de hallar productos en el decil superior de intención de compra.
   - **Ecuación Diferencial de Difusión de Bass (`Management Science 1969`):** $\frac{f(t)}{1 - F(t)} = p + q F(t)$, donde $p$ (innovación externa), $q$ (imitación/efecto red) y $M$ (mercado potencial) permiten proyectar matemáticamente la curva S de adopción y el punto exacto de inflexión $t^* = \frac{\ln(q/p)}{p+q}$.
4. **Gobernanza de *Venture Studios* y Prototipado Paralelo (`Pioneer Square Labs`, `Atomic`, `Idealab / Bill Gross`, `Cooper Stage-Gate`, `Stanford HCI Dow et al. ACM TOCHI`):**
   - `Pioneer Square Labs` mató **412 ideas débiles** para graduar **36 empresas ganadoras**; `Bill Gross` (`Idealab`) demostró que el **Timing (42 %)** explica más el éxito que cualquier otro factor.
   - El **Comité de Inversión Escéptico (*Kill-Gate*)** aplica un *Pre-Mortem* de Gary Klein + auditoría de *Timing* + filtro anti-*wrapper*, rechazando candidatos flojos antes de movilizar a la **Fundición Paralela de Prototipos**, donde se construyen **3 prototipos interactivos radicalmente distintos** correspondientes a **Horizonte 1 (0–12m Cuña Inmediata)**, **Horizonte 2 (12–36m Producto Evolucionado)** y **Horizonte 3 (36–60m Nueva Categoría)**.

---

## 3. Nuevo Organigrama Corporativo de 12 Unidades de la Empresa #2 (`agencia-radar-maquetas-saas` v2.0)

Se preservan los 8 IDs existentes (100 % retrocompatibilidad con estanterías y suites) y se integran 4 nuevas divisiones científicas para conformar una corporación de **12 unidades** con Gerente, Especialistas, *Scoped Toolbox* y Biblioteca Científica verificada:

| Unidad / Departamento | Gerente de Área (*Accountable*) | Especialistas (*Responsible*) | Herramientas Reales en OR27 (*Scoped Toolbox*) | Familia IA |
| :--- | :--- | :--- | :--- | :--- |
| **`00` · Dirección General & Managing Partner (`direccion_general_venture`)** | `Managing Partner & Chief Foresight Officer` | `Foresight Scope Director`, `Portfolio & FinOps Controller` | Clasificador de misión (Prospectiva vs. Venture Lote), planificador RACI/Pod, arbitraje ejecutivo | `openai` (`gpt-6.3-astra`) |
| **`01` · Escaneo de Horizonte & Señales Débiles CIPHER (`observatorio_tendencias`)** | `Head of Horizon Scanning & Fringe Signals` | `Live Fringe & Cultural Friction Hunter`, `Macro & Regulatory Shift Scanner` | **`Tavily Search/Extract`**, **`Grok Live Pulse`**, **`FRED` + `SEC EDGAR`**, Estantería RAG L3 (`Cohere Rerank 5.0`) | `grok` (`grok-4.7`) |
| **`02` · Cienciometría, Patentes & Frontera Tecnológica (`inteligencia_cientifica_patentes`)** | `Director of Bibliometric & Tech-Readiness (TRL)` | `arXiv & OpenAlex Velocity Analyst`, `Technological Convergence Mapper` | **Cosechador vivo `OpenAlex` + `arXiv`** (aceleración de papers 18–60m antes del mercado), detector TRL, RAG L3 | `kimi` (`k3.1-pro-highspeed`) |
| **`03` · Ensamble Superforecasting Bayesiano & Escenarios (`superforecasting_y_escenarios`)** | `Chief Bayesian Superforecaster` | `Base-Rate & Brier Calibration Forecaster`, `STREEEP+W Scenario Architect (12m/36m/60m)` | **Panel *Silicon Crowd* multi-familia** (3 familias independientes votando probabilidades calibradas), matriz `STREEEP+W` | `gemini` (`gemini-4-neon`) |
| **`04` · Laboratorio de Evolución Sistemática & Torneo de Ideas (`evolucion_sistematica_productos`)** | `VP of Product Evolution & Innovation Tournaments` | `TRIZ 9-Laws & Wardley Evolution Architect`, `Wharton Multi-Vendor Tournament Lead` | **Motor de evolución `TRIZ + Wardley + Kano`**, **Torneo divergente multi-familia** (semillas H1, H2 y H3 ortogonales) | `glm` (`zai-coding-plan/glm-5.4`) |
| **`05` · Diseño de Categoría, JTBD & Foso Competitivo (`arquitectura_categoria`)** | `Head of Category Design & 7-Powers Moats` | `Circumstantial JTBD Strategist`, `7-Powers Defensibility Analyst` | Evaluador `7 Powers` (Helmer), matriz de contra-posicionamiento frente a incumbentes, RAG L3 | `mistral` (`mistral-large-4-0`) |
| **`06` · Econometría, Curvas S de Bass & Economía Unitaria (`economia_unitaria`)** | `Chief Quantitative Economist & Diffusion Modeler` | `Bass S-Curve (p, q, M) Forecaster`, `Unit-Economics & Willingness-to-Pay Modeler` | **Solver diferencial de Difusión de Bass ($p, q, M, t^*$)**, **`Tiingo` benchmarks**, **`Wolfram|Alpha` / `CodeAgent`**, calculadora `LTV/CAC` y margen IA | `claude` (`claude-opus-5-6`) |
| **`07` · Comité Escéptico Red-Team & Kill-Gate (`comite_socio_esceptico`)** | `Skeptical Investment Partner (Kill-Gate Chair)` *(Silla CEO opcional)* | `Gary Klein Pre-Mortem & Timing Auditor`, `Wrapper-Killer & Distribution Critic` | Auditor `Pre-Mortem` + `Idealab Timing Score`, veto de *wrappers* triviales, verificación Anti-MAST | `openai` (`gpt-6.3-astra`) |
| **`08A` · Fundición Paralela · Prototipos H1 & H2 (`fundicion_maquetas_alpha`)** | `VP of Rapid Prototyping (Horizons 1 & 2)` | `Prototyper H1 (0-12m Immediate Wedge)`, `Prototyper H2 (12-36m Evolved Product)` | **Generador de prototipos interactivos específicos del dominio** (flujos y controles distintos por horizonte), sandbox Firecracker | `kimi` (`k3.1-pro-highspeed`) |
| **`08B` · Fundición Paralela · Prototipo Disruptivo H3 & Showroom (`fundicion_maquetas_beta`)** | `VP of Disruptive Prototyping & Showroom` | `Prototyper H3 (36-60m Future Category)`, `Showroom & Telemetry Engineer (/healthz)` | **Generador de prototipo disruptivo H3** + Showroom comparador con radar visual de horizontes y `/healthz` | `deepseek` (`deepseek-v4-pro-0813`) |
| **`09` · Laboratorio de Pruebas de Humo & Señales Falsables (`laboratorio_experimentos`)** | `Head of Empirical Validation & Smoke Tests` | `7-Day Smoke-Test Designer`, `Signposts & Leading-Indicator Architect` | Diseñador de experimentos cuantitativos *Go / Pivot / Kill* y tablero de **señales tempranas confirmatorias/refutatorias** | `mistral` (`mistral-5-0-flash`) |
| **`10` · Mesa de Portafolio MCDA, Informe PDF/Excel & QA G2 (`mesa_portafolio_g2`)** | `Chief Portfolio Officer & G2 Auditor` | `MCDA & Bass S-Curve Excel Publisher`, `Executive Foresight PDF Editor & G2 Inspector` | **Excel 4 pestañas con fórmulas dinámicas** (`Señales`, `Pronósticos Bayesianos`, `Curvas S de Bass`, `Matriz MCDA`), **Informe Ejecutivo `.pdf`** (`Chromium`/`PyMuPDF` cero-jerga) y `G2-Sec/Test` | `qwen` (`qwen4-max`) |

---

## 4. Biblioteca Científica de Frontera Sembrada en las 12 Unidades (20 Obras Reales Verificadas)

Cada unidad nace con literatura fundacional y papers de frontera (`2024–2026`) indexados en `biblioteca_departamental` (SQLite + Cloud SQL) para consulta RAG L3 con `Cohere Rerank 5.0 Pro`:

- **Prospectiva y Señales Débiles (`00`, `01`, `02`):** Amy Webb (*The Signals Are Talking: Quantitative Strategic Foresight & CIPHER*, `ISBN:9781610396660`), Peter Schwartz (*The Art of the Long View: Scenario Planning*, `ISBN:9780385267328`), Rohit Talwar / IFTF (*Horizon Scanning & Weak Signals*), y cienciometría de detección temprana en `arXiv`/`OpenAlex`.
- **Superforecasting y Predicción con Ensambles IA (`03`):** Philip E. Tetlock & Dan Gardner (*Superforecasting: The Art and Science of Prediction*, `ISBN:9780804136693`), Schoenegger, Park, Karger & Tetlock (2024, *"Wisdom of the Silicon Crowd: LLM Ensemble Prediction Capabilities Match Human Crowd Accuracy"*, `arXiv:2402.19379`), Halawi et al. (2024, *"Approaching Human-Level Forecasting with Language Models"*, `arXiv:2402.18563`) y Karger, Tetlock et al. (2025, *"ForecastBench: A Dynamic Benchmark of AI Forecasting Capabilities"*, `ICLR 2025 / arXiv:2409.19839`).
- **Evolución Científica de Productos y Torneos de Ideas (`04`, `05`):** Altshuller / Fey & Rivin (*Innovation on Demand: TRIZ 9 Laws of Technical Systems Evolution*, `ISBN:9780521826204`), Chybowska & Chybowski (2019, `DOI:10.1515/mspe-2019-0028`), Simon Wardley (*Wardley Maps: Evolution from Genesis to Commodity*), Noriaki Kano (1984, *Dynamic Lifecycle of Quality Attributes*), Clayton M. Christensen (*Competing Against Luck: Jobs-to-be-Done*, `ISBN:9780062435613`), Hamilton Helmer (*7 Powers*, `ISBN:9780998116310`), Girotra, Terwiesch & Ulrich (2010, `Management Science DOI:10.1287/mnsc.1090.1144`) y Terwiesch, Meincke, Girotra, Mollick et al. (2026, *"AI and Its Impact on Creativity and Diversity"*, `DOI:10.1177/10591478261474243`).
- **Difusión Matemática, Kill-Gates y Prototipado Paralelo (`06`..`10`):** Frank M. Bass (1969, *"A New Product Growth for Model Consumer Durables"*, `Management Science DOI:10.1287/mnsc.15.5.215`), Everett M. Rogers (*Diffusion of Innovations*, `ISBN:9780743222099`), Gary Klein (2007, *Project Premortem*), Robert G. Cooper (*Winning at New Products: Stage-Gate*, `ISBN:9781465450074`), Steven P. Dow et al. (2010, *Parallel Prototyping*, `ACM TOCHI DOI:10.1145/1879831.1879836`) y Teresa Torres (*Continuous Discovery Habits*, `ISBN:9781736633304`).

---

## 5. Compuertas Bilaterales de *Input* y Productos Comerciales Reales Entregados

### A. Compuertas Bilaterales Específicas de Investigación y Predicción (*Turnover Input Gates*)
1. **`03 · Superforecasting` audita a `01 + 02`:** rechaza y devuelve el paquete si las señales carecen de evidencia empírica clasificada (`CIPHER` / fuente verificable) o si confunden opinión con señal medible.
2. **`06 · Econometría & Curvas S` audita a `04 + 05`:** rechaza propuestas que no especifiquen el vector de evolución (`TRIZ`/`Wardley`), el `Job-to-be-Done` concreto ni parámetros cuantificables ($p, q, M$, margen bruto).
3. **`07 · Comité Escéptico Kill-Gate` audita a `03..06`:** rechaza pronósticos sin **tasas base (*base rates*)**, sin **indicadores de refutación (*signposts*)** o candidatos que sean simples *wrappers* sin foso defensivo `7 Powers`.
4. **`08A / 08B · Fundición de Prototipos` audita a `07`:** exige que las 3 apuestas correspondan a **3 arquitecturas y horizontes diferenciados (`H1 0–12m`, `H2 12–36m`, `H3 36–60m`)** antes de programar las maquetas.

### B. Entregables Ejecutivos y Funcionales Terminados (Cero Moldes Genéricos)
En cada corrida, la Empresa #2 entrega un paquete ejecutivo y técnico completo:
1. **`informe_prospectiva_y_predicciones.pdf` (NUEVO · Producto Ejecutivo Listo para Comité/Clientes):** estudio maquetado multipágina (cero jerga interna de OR27, auditado por `G2-Producto`) con señales débiles detectadas, predicciones bayesianas calibradas a `12, 36 y 60 meses` con intervalos de confianza e indicadores tempranos de confirmación/refutación, mapa de evolución del producto (`TRIZ + Wardley + Kano`) y tesis de los 3 nuevos productos propuestos.
2. **`portafolio_viabilidad.xlsx` (Evolucionado a Modelo Cuantitativo de 4 Pestañas con Fórmulas Reales y `0` Errores):**
   - *Pestaña 1 (`Matriz Viabilidad`):* scoring MCDA ponderado + Timing Score + decisión `PROMOVER AL HUB #1`.
   - *Pestaña 2 (`Predicciones Bayesianas`):* hipótesis futuras a 12m/36m/60m, tasa base, probabilidades del ensamble *Silicon Crowd* y umbrales de monitoreo.
   - *Pestaña 3 (`Curva S Difusion Bass`):* proyección trimestral `Q1..Q12` calculada con fórmulas Excel de la ecuación de adopción de Bass ($p, q, M$) para las 3 propuestas.
   - *Pestaña 4 (`Experimentos Smoke Test`):* pruebas falsables de 7 días con métricas numéricas *Go / Kill*.
3. **Showroom Vivo + 3 Prototipos Interactivos Diferenciados por Horizonte (`index.html` + `maquetas/propuesta_1..3/index.html` + `server.py` `/healthz`):**
   - **Prototipo #1 (`Horizonte 1 · 0–12 meses`):** cuña operativa inmediata sobre el dolor agudo actual, con simulador interactivo propio del flujo operativo del dominio.
   - **Prototipo #2 (`Horizonte 2 · 12–36 meses`):** evolución autónoma/predictiva del producto aplicando leyes `TRIZ` (reducción de pasos humanos + orquestación inteligente).
   - **Prototipo #3 (`Horizonte 3 · 36–60 meses`):** apuesta de nueva categoría disruptiva (*counter-positioning* / cambio de paradigma en la cadena `Wardley`).
   - Listo en **1 clic** para enviarse a la **Empresa #1 (`estudio-imagineering-hub` Corporativo de 12 Unidades)** y fabricar la versión comercial final.

---

## 6. Etapas de Implementación en Código (`OR27 v6.3`)

- **Etapa 1 (`app/empresas_prospectiva.py`):** catálogo de las 12 unidades de Empresa #2, 20 obras científicas sembradas, *Scoped Toolboxes* de investigación/predicción (`Tavily` + `OpenAlex`/`arXiv` en vivo cuando está online, con corpus determinista en CI offline), motor de ensamble *Silicon Crowd* (probabilidades calibradas + intervalos), motor de evolución `TRIZ + Wardley + Kano` y solver matemático de la ecuación diferencial de Bass ($p, q, M, t^*$).
- **Etapa 2 (`app/empresas_taller_prospectiva.py`):** generador del **Informe Ejecutivo PDF (`informe_prospectiva_y_predicciones.pdf`)** auditado por `G2-Producto`, constructor del **Excel Cuantitativo de 4 Pestañas (`portafolio_viabilidad.xlsx`)** y sintetizador de **3 Prototipos Interactivos Diferenciados (`H1`, `H2`, `H3`)** + Showroom comparador con línea de tiempo de evolución futura.
- **Etapa 3 (`app/empresas_corporativo.py`, `app/empresas_gemelas.py`):** activación dinámica de *Pods* en Empresa #2 (*Pod Prospectiva Pura* vs. *Pod Venture Studio + Prototipos*), auto-actualización sin pérdida en SQLite/Cloud SQL (`< 12` → `12` unidades) y compuertas bilaterales de *Input* entre Ciencia, Superforecasting, Econometría, Kill-Gate y Fundición.
- **Etapa 4 (`app/empresas_ui.js`):** nuevos *presets* de frontera en Empresa #2 (predicción de evolución de industria a 5 años, radar tecnológico con curvas S y torneo de nuevos productos + prototipos).
- **Etapa 5 (`app/verificar_empresa_foresight.py` + `app/ejecutar_pruebas.py`):** nueva **Suite #46** (`10` pruebas E2E offline: 12 unidades + 20 obras científicas, Anti-MAST, ensamble *Silicon Crowd* + calibración Brier, solver Curva S de Bass, evolución `TRIZ/Wardley`, devolución de *Input* por falta de tasas base, PDF prospectivo cero-jerga, Excel de 4 hojas sin errores de fórmula, 3 prototipos H1/H2/H3 diferenciados y promoción en 1 clic hacia Empresa #1) logrando **`46/46` suites en verde**.
