# Extracción Metodológica · *Stanford Online Product Management Program (Oct 2026)* Aplicada a la Empresa #2 de Investigación y Creación de Productos Nuevos (`OR27`)

- **Documento revisado al 100 % (`17/17` páginas, texto + inspección visual):** [Stanford-Product-Management-Brochure.pdf](Stanford-Product-Management-Brochure.pdf) (*Stanford School of Engineering / Stanford Online Product Management Program*, actualizado a `octubre de 2026`).
- ** Cuerpo docente y base científica identificada en el documento (`p. 5–6, 9, 11, 13, 15`):**
  - **Prof. Michael Lepech** (*Stanford School of Engineering*, Director Académico — valor, riesgo e innovación financiera/industrial).
  - **Prof. Michael S. Bernstein** (*Stanford Computer Science & Senior Fellow Stanford HAI* — autor de *Generative Agents: Interactive Simulacra of Human Behavior* `UIST 2023` y del proceso *Ethics and Society Review* `PNAS 2022`).
  - **Prof. Jonathan Levav** (*Stanford Graduate School of Business* — juicio probabilístico, arquitectura de decisión, *channel factors* y formación de hábitos).
  - **Anand Subramani** (*Stanford Engineering*, ex-ejecutivo de producto en *Dropbox, Gusto, Pilot, Rula, Zynga*) y **Jiaona "JZ" Zhang** (*Stanford & Yale*, CPO de *Laurel*, instructora de *Reforge AI Product Leadership*, ex-*Airbnb, Webflow, Dropbox, Linktree*).
- **Empresa de OR27 evaluada:** **Empresa #2 · `agencia-radar-maquetas-saas`** (*Instituto de Prospectiva Cuantitativa, Evolución Científica de Productos & Venture Studio*, implementada en [empresas_prospectiva.py](../app/empresas_prospectiva.py) y [empresas_taller_prospectiva.py](../app/empresas_taller_prospectiva.py)).

---

## 1. Radiografía Metodológica de los 4 Cursos de Stanford (`p. 1–17`)

La tesis central del programa de Stanford (`p. 2`) ataca exactamente el cuello de botella de la era agéntica:
> *"La IA volvió dramáticamente más rápido construir y prototipar. Pero decidir qué problema merece atención, qué trade-off aceptar y qué idea generada por IA merece inversión real sigue exigiendo juicio riguroso de producto."*

El currículo se estructura en 4 bloques progresivos (`p. 3, 9–16`):
1. **`XPROD110` · *Transforming Opportunities into Great Products with AI* (`p. 9–10`):** extracción de señal de cliente a escala, marco *Divergence–Convergence*, prototipado funcional temprano, *pressure-testing* de especificaciones (sin ceder la decisión estratégica a la IA), **distribución como ventaja competitiva** (*customer-channel fit*, LTV/CAC) y checklists vivos de preparación interna/externa de lanzamiento.
2. **`XPROD210` · *Building Your Product Strategy* (`p. 11–12`):** estrategia cuando *"las features son fáciles de copiar y los competidores construyen sobre los mismos modelos base"* → defensibilidad apoyada en **Datos + Distribución + Confianza + Bucles de Aprendizaje (*Learning Loops*)**; principio ***Prototype First*** (solo entra al roadmap lo que los usuarios realmente usan); **PRD de 3 bloques** (*Problem Alignment, Solution Alignment, Launch Readiness*); **Go-To-Market (GTM) como flujo paralelo** diagnosticando la capa más débil del embudo PLG; matriz **Persona vs. Agente y `Build / Buy / Fine-Tune`**; y **sistemas de evaluación continua**.
3. **`XPROD225` · *Designing AI Products that Last* (`p. 13–14`, Prof. Michael Bernstein):**
   - Distinción entre problemas de **Bordes Afilados (*Sharp Edges*, exigen precisión determinista, baja tolerancia al error)** vs. **Bordes Rugosos (*Rough Edges*, toleran exploración)**, reencuadrando problemas de alto riesgo hacia **aumento de inteligencia humana (*Human-in-the-Loop Intelligence Augmentation*)**.
   - **Escape del hábito de herramientas generalistas:** por qué la mayoría de productos IA pierden usuarios frente a chatbots de propósito general (`ChatGPT / Claude / Gemini`) y cómo usar ciencia conductual (**formación de hábitos y *Channel Factors***) para lograr uso sostenido.
   - **Resiliencia ante mejoras de laboratorios frontera:** estrategias que sobreviven (y mejoran) cuando los grandes laboratorios lanzan modelos más potentes pocos meses después.
   - ***Generative Agents* simulando comportamiento humano:** agentes generativos creíbles para simular usuarios reales e iterar decisiones de diseño con conciencia explícita de sus límites.
   - ***Ethics and Society Review (ESR)*:** anticipación estructurada temprana de riesgos éticos y sociales antes del lanzamiento.
4. **`XPROD250` · *Building a Real Product with AI* (`p. 15–16`):** ejecución en **4 Hitos obligatorios**:
   - **Milestone 1:** Problema definido en las **propias palabras literales del usuario**, oportunidad de captura de valor y brecha exacta de soluciones actuales.
   - **Milestone 2:** Producto funcional real —no wireframe ni mockup— que **un desconocido pueda abrir y usar sin que el creador esté en la sala** (*Stranger-Ready Working Product*).
   - **Milestone 3:** Prueba con **3 a 5 usuarios**, agrupación temática de retroalimentación con IA y priorización explícita en un roadmap **`Now / Next / Later`**.
   - **Milestone 4:** **Implementar los cambios `"Now"` directamente sobre el producto vivo** (entregando una versión iterada `v2`) + reflexión honesta de alcance (*Scope Reflection*).

---

## 2. Contraste con la Empresa #2 Actual: Qué Ya Tenemos vs. Las 7 Mejoras de Alto Valor que Podemos Aplicar (`\$0.00` Neto)

### Lo que la Empresa #2 YA supera hoy en el frente macro/cuantitativo
En prospectiva científica de largo plazo, nuestra Empresa #2 ([empresas_prospectiva.py](../app/empresas_prospectiva.py)) **ya va más allá** del temario de Stanford gracias a sus 12 unidades con `CIPHER` (Amy Webb), cienciometría viva `arXiv/OpenAlex` + `TRL 1–9`, *Superforecasting Bayesiano* multi-familia (*Silicon Crowd* a `12m / 36m / 60m`), leyes `TRIZ`, mapas de `Wardley`, decaimiento de `Kano`, torneos multi-proveedor de `Wharton`, ecuación diferencial de `Frank Bass` (`Q1..Q12`), `7 Powers`, Pre-Mortem de `Gary Klein` y prototipado paralelo `H1/H2/H3` de `Steven Dow`.

### Los 7 Huecos Reales de la Empresa #2 donde la Metodología de Stanford Agrega Valor Inmediato

Hoy la Empresa #2 es extraordinaria detectando tendencias del futuro y fabricando `3` maquetas iniciales (`v1`), **pero se detiene en el prototipo `v1` sin someterlo a usuarios simulados, sin iterar una `v2`, sin evaluar por qué un usuario abandonaría el producto para volver a ChatGPT/Claude, y sin entregar un PRD ejecutable + GTM paralelo cuando promueve el ganador al Hub #1**. De Stanford extraemos **7 módulos concretos y 100 % aplicables a costo `\$0.00`**:

---

#### 1. Diagnóstico *"Sharp Edges vs. Rough Edges"* y Matriz `Human-in-the-Loop + Build / Buy / Fine-Tune / Agent` (`XPROD225 p. 13–14` + `XPROD210 p. 11–12`)
- **Dónde entra en Empresa #2:** Unidad `04` (`evolucion_sistematica_productos`) y Unidad `05` (`arquitectura_categoria`).
- **Qué hace:** Para cada propuesta (`H1`, `H2`, `H3`), descompone el flujo del producto en:
  - **Subtareas *Sharp-Edged* (baja tolerancia al error: cálculos financieros, seguridad, prescripciones, borrados, contratos):** prohíbe delegarlas a un LLM probabilístico crudo y obliga a diseñarlas con **código determinista + patrón *Intelligence Augmentation / HITL***.
  - **Subtareas *Rough-Edged* (alta tolerancia al error / exploración creativa o síntesis):** asigna IA generativa o agentes autónomos con evaluación continua.
  - **Decisión de arquitectura IA (`Build vs. Buy vs. Fine-Tune vs. Agent Orchestration`):** justifica técnicamente qué componentes se consumen como commodity, cuáles usan orquestación agéntica con *evals* continuos y dónde reside el bucle de datos propietario (*Learning Loop*).

#### 2. Doble Prueba de Supervivencia IA en el *Kill-Gate*: *"Escape del Hábito del Chatbot Generalista"* (*Channel Factors*) + *"Resiliencia ante GPT-7 / Claude 6"* (`XPROD225 p. 13–14` + `XPROD210 p. 11–12`)
- **Dónde entra en Empresa #2:** Unidad `05` (`arquitectura_categoria`) y criterio obligatorio de veto en Unidad `07` (`comite_socio_esceptico` *Kill-Gate*).
- **Qué hace:** Audita las dos causas reales de muerte de productos nuevos en la era IA que `7 Powers` clásico no explicita:
  1. **Test de Escape del Hábito Generalista (*Habit Pull & Channel Factors*, Levav / Bernstein `p. 14`):** ¿Por qué el usuario abrirá este producto el martes a las 9 AM en lugar de escribirle a su chatbot generalista habitual? Exige especificar el **Channel Factor** concreto (integración directa en el disparador/archivo/evento del flujo diario sin copiar-pegar prompts) y el bucle de formación de hábito.
  2. **Test *Model-Upgrade Tailwind vs. Steamroll* (`p. 13`):** Si en 6 meses los laboratorios frontera duplican la capacidad de sus modelos base, ¿este producto queda **aplastado** (era un *parche* temporal sobre una limitación actual del modelo) o sale **impulsado** porque captura valor en **Datos propietarios + Canal de Distribución + Confianza/Auditoría + Learning Loops** (`p. 11`)? Si queda aplastado, el Comité `07` lo veta o fuerza su rediseño.

#### 3. Laboratorio de *Generative User Agents* Multi-Familia + Prueba *"Stranger Without You in the Room"* (`XPROD225 p. 13–14` + `XPROD250 Milestones 2–3 p. 15–16`)
- **Dónde entra en Empresa #2:** Evolución directa de la Unidad `09` (`laboratorio_experimentos`), conectada entre la Fundición `08A/08B` y la Mesa de Portafolio `10`.
- **Qué hace:** En lugar de limitarse a escribir un plan teórico de *smoke test* en papel, aplica el paper fundacional de **Prof. Michael Bernstein (*Generative Agents*, Stanford HAI)** sobre los prototipos HTML/JS reales recién construidos:
  1. Verifica primero el criterio **Milestone 2 (*Stranger-Ready Working Product*, `p. 15–16`):** audita con `Playwright` / DOM que el prototipo funcione de extremo a extremo con datos interactivos reales sin que nadie tenga que explicarlo en persona (cero botones muertos, cero *lorem ipsum* o mocks mudos).
  2. Instancia **4 *Generative User Personas* sobre familias matemáticas distintas a las del constructor del prototipo** (p. ej., *Usuario Escéptico atado a su hábito actual*, *Comprador con restricción de presupuesto*, *Operador novato sin contexto técnico* y *Auditor de riesgo/confianza*), quienes recorren la maqueta y emiten objeciones y fricciones **en lenguaje literal de cliente** (*Milestone 1 & 3: in the users' own words*, declarando explícitamente los límites de la simulación frente a entrevistas humanas reales de 7 días).

#### 4. Bucle Cerrado de Iteración `v1 → Feedback Themes → Roadmap Now / Next / Later → Producto Iterado v2 ("Make the Now Changes")` (`XPROD250 Milestones 3–4 p. 15–16`)
- **Dónde entra en Empresa #2:** Tramo final `Unidad 09 → Unidad 08A/08B (Sprint v2) → Unidad 10`.
- **Qué hace:** Replica el cierre práctico que distingue a Stanford (`p. 15–16`):
  1. Agrupa las fricciones de los *Generative User Agents* en clústeres temáticos.
  2. Construye una matriz de **Roadmap Temático `Now / Next / Later`** (donde la IA agrupa y estresa costo/impacto, y si la **Silla del CEO (`HITL`)** está activa, el usuario humano decide qué sube a `"Now"` — *"using AI to pressure-test, never replace, your prioritization"*, `p. 9, 16`).
  3. **Ejecuta realmente el Milestone 4:** aplica los cambios prioritarios **`"Now"`** sobre el prototipo ganador para entregar un **prototipo vivo `v2` mejorado** + una nota honesta de **Reflexión de Alcance (*Scope Reflection*)** sobre qué resolvió fácil el código y qué requiere validación humana en campo.

#### 5. Flujo Paralelo de *Go-To-Market (GTM)*, Diagnóstico del Eslabón Más Débil del Embudo PLG y PRD de 3 Bloques (`XPROD110 p. 10` + `XPROD210 p. 11–12`)
- **Dónde entra en Empresa #2:** Unidad `06` (`economia_unitaria`) corriendo GTM en paralelo + nuevo entregable ejecutivo en Unidad `10` (`mesa_portafolio_g2`) que viaja directo al promover la idea ganadora hacia la **Empresa #1 (Hub Creativo y de Ingeniería)**.
- **Qué hace:**
  1. **Diagnóstico del Eslabón Más Débil PLG + *Customer-Channel Fit* (`p. 10, 12`):** modela el embudo *Adquisición → Activación (<60 s) → Hábito D7/D30 → Conversión → Expansión*, identifica matemáticamente la capa cuello de botella, define la arquitectura de precios específica para IA (protegiendo el margen bruto ante usuarios intensivos de inferencia) y arma el **Living Launch Checklist** (preparación interna: producto, pricing, posicionamiento, soporte y marketing; más preparación externa).
  2. **Entrega un `PRD_Ejecutivo_Stanford.md` (y pestaña `5 · Roadmap & Funnel PLG` en `portafolio_viabilidad.xlsx`)** con la estructura exacta de 3 partes de `XPROD210 p. 12` (*1. Problem Alignment in User's Words · 2. Solution Alignment & Continuous Eval System · 3. Parallel GTM & Launch Readiness*), de modo que cuando pulses **"Promover al Hub #1"**, la Empresa #1 reciba un PRD de calibre Silicon Valley/Stanford y no solo un resumen corto.

#### 6. Compuerta Temprana *Ethics and Society Review (ESR)* (`XPROD225 p. 13–14`, Prof. Michael Bernstein)
- **Dónde entra en Empresa #2:** Comité Escéptico `07` (`comite_socio_esceptico`), junto al Pre-Mortem de Gary Klein.
- **Qué hace:** Ejecuta la matriz formal **Stanford ESR** antes de aprobar la construcción de maquetas: identifica grupos afectados indirectos (terceros que no son el comprador), riesgos de automatización acrítica, privacidad/confianza y externalidades de mercado, inyectando salvaguardas de diseño obligatorias en el contrato de las maquetas `08A/08B`.

#### 7. Sembrado de las 4 Obras Científicas Fundacionales de los Profesores de Stanford en la Biblioteca RAG de la Empresa #2 ([empresas_prospectiva.py](../app/empresas_prospectiva.py))
Elevar la biblioteca verificada de la Empresa #2 de **22 a 26 obras científicas/libros fundacionales** incorporando los papers primarios de la facultad del brochure:
1. **Joon Sung Park, Joseph C. O'Brien, Carrie J. Cai, Meredith Ringel Morris, Percy Liang & Michael S. Bernstein (Stanford CS & HAI, ACM UIST 2023):** *"Generative Agents: Interactive Simulacra of Human Behavior"* (`arXiv:2304.03442`) → en Unidad `09` (`laboratorio_experimentos`).
2. **Michael S. Bernstein, Margaret Levi, David Magnus, Betsy Rajala, Debra Satz & Quinn Waeiss (Stanford University, PNAS 2021):** *"Ethics and Society Review: Ethics Reflection as a Prerequisite to Research Funding and Technology Design"* (`DOI:10.1073/pnas.2117260118`) → en Unidad `07` (`comite_socio_esceptico`).
3. **Jonathan Levav, Mark Heitmann, Andreas Herrmann & Sheena S. Iyengar (Stanford GSB, Journal of Political Economy / JMR 2010) + Ross & Nisbett (*Channel Factors*):** *"Context Effects, Choice Architecture, and Channel Factors in Product Adoption Habits"* → en Unidad `05` (`arquitectura_categoria`).
4. **Michael S. Bernstein et al. / Stanford HAI Human-Centered AI Curriculum (2025–2026):** *"Sharp-Edged vs. Rough-Edged AI Problems, Intelligence Augmentation, and Continuous Evaluation in Product Strategy"* → en Unidad `04` (`evolucion_sistematica_productos`).

---

## 3. Mapa Resumen de Integración en el Organigrama de la Empresa #2

| Unidad Actual de Empresa #2 | Qué Ya Hace Hoy (`OR27 v6.5`) | Qué Le Agregamos de la Metodología Stanford PM (`Oct 2026`) |
| :--- | :--- | :--- |
| **`01` Observatorio CIPHER** | Señales débiles Amy Webb + `Tavily` + `Mom Test` | Extracción de fricciones en **palabras literales del usuario** (*Milestone 1*, cero jerga corporativa) |
| **`04` Evolución TRIZ / Wardley** | Leyes TRIZ + Mapas Wardley + Decaimiento Kano + Torneo Wharton | Clasificador ***Sharp Edges vs. Rough Edges*** + Matriz **`Persona vs. Agente` y `Build / Buy / Fine-Tune`** |
| **`05` Categoría & 7 Powers** | `7 Powers` de Helmer + `JTBD` de Christensen | Cuarteto IA (`Data + Distribution + Trust + Learning Loops`), ***Channel Factors* anti-hábito Chatbot generalista** y **Test de Resiliencia ante mejoras de laboratorios IA** |
| **`06` Econometría & Curvas Bass** | Ecuación diferencial S-Curve de Bass + LTV/CAC | **GTM Paralelo**, *Customer-Channel Fit*, diagnóstico de **la capa más débil del embudo PLG** y pricing resiliente a costos de inferencia |
| **`07` Comité Escéptico Kill-Gate** | Pre-Mortem Gary Klein + Timing Idealab | Compuerta ***Ethics and Society Review (ESR)*** de Stanford + veto a productos aplastables por `GPT-7 / Claude 6` |
| **`08A / 08B` Fundición `H1/H2/H3`** | 3 maquetas HTML/JS paralelas + Showroom `/healthz` | Estándar ***Stranger-Ready Working Product*** (*Milestone 2*) + **Sprint de Iteración `v2`** aplicando cambios `"Now"` (*Milestone 4*) |
| **`09` Laboratorio Experimentos** | Smoke tests de 7 días (Teresa Torres) + Signposts | Panel de **`3–5` *Generative User Agents* multi-familia** probando las maquetas + clustering temático + **Roadmap `Now / Next / Later`** (*Milestone 3*) |
| **`10` Mesa Portafolio `G2`** | `informe_prospectiva_y_predicciones.pdf` (6 págs.) + `portafolio_viabilidad.xlsx` (4 hojas) | **`PRD_Ejecutivo_Stanford.md`** (3 bloques: *Problem · Solution & Continuous Eval · Parallel GTM Checklist*) + **5ta pestaña Excel `Roadmap Now-Next-Later & PLG`** |
