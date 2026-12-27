# Propuesta Arquitectónica y de Producto · Gemelos Organizacionales y Estudios Digitales Vivos en OR27 (`#empresas`)

**Fecha:** 25 de diciembre de 2026  
**Estado:** Primera propuesta formal e investigación del estado del arte (pendiente de revisión y decisiones del usuario antes de implementar)  
**Línea base:** `OR27 v6.0` (10 Familias Frontera · 8 Carriles Aislados · 17 Conectores Zero-Trust · Compuertas `G0 → G1 → G2 → G2+`)

---

## 1. Por qué funcionó tan extraordinariamente bien tu experimento de Disney / Pixar

Lo que descubriste empíricamente con tu libro de cuentos infantil tiene una explicación profunda en ingeniería cognitiva y diseño organizacional:

1. **Ruptura del colapso a la media (*Mode Collapse*):** cuando le pides a un solo modelo *«haz un libro de cuentos para niños»*, el modelo comprime en un único paso cinco disciplinas opuestas (imaginación divergente, estructura dramática, ritmo fonético infantil, dirección de color/arte y edición crítica). El resultado tiende al promedio estadístico.
2. **Tensión creativa institucionalizada:** en **Walt Disney Imagineering (WDI)** y **Pixar**, la calidad nace de separar explícitamente **quién sueña** (*Blue Sky* sin censura), **quién estructura** (*Story Artist / Beat Board*), **quién diagnostica fallas sin complacencia** (*The Braintrust*, que tiene prohibido ordenar pero obligado a señalar dónde cae la emoción), **quién diseña el arco visual** (*Colorscript Artist*, mapeando luz y paleta a emociones antes de dibujar páginas finales) y **quién pule el entregable final**.
3. **Evolución por artefactos intermedios concretos:** ningún departamento real pasa "un chat suelto" al siguiente; entrega un **artefacto formal** (*Concept Pitch → Story Spine / Escaleta → Notas del Braintrust → Colorscript → Bocetos + Texto Medido → Maqueta Final*).

---

## 2. Investigación del Estado del Arte Global (2024–2026): ¿Qué existe hoy y qué les falta?

Investigamos las cuatro corrientes mundiales actuales en literatura científica (ICLR, ACL, IJCAI, arXiv) e industria enterprise (Gartner):

| Corriente / Plataforma | Ejemplos reales (2024–2026) | Qué logran hacer bien | Sus 3 grandes límites (donde fallan hoy) |
|---|---|---|---|
| **1. Casas de Software Virtuales con SOPs** | **ChatDev / ChatDev 2.0 (`DevAll`)** (Tsinghua), **MetaGPT** (DeepWisdom), **CrewAI**, **AutoGen Studio** | Modelan roles (`CEO`, `PM`, `Coder`, `Tester`), usan *Standard Operating Procedures* (`Code = SOP(Team)`) y muestran oficinas 2D tipo pixel-art o lienzos de nodos. | **No investigan empresas reales primero** (usan roles genéricos prefabricados); sufren **adulación (*sycophancy*)** al usar 1 solo modelo base para todos los puestos; y casi siempre se limitan a código o texto plano. |
| **2. Descubrimiento Automático de Roles y Flujos** | **AutoAgents** (IJCAI), **ADAS** (Hu & Clune, ICLR 2025), **AFlow** (MCTS de SOPs), **MegaAgent** (hasta ~600 agentes) | Generan automáticamente perfiles de agentes y grafos de colaboración para una tarea abierta sin programarlos a mano. | Inventan roles abstractos desde la memoria del LLM en vez de **investigar etnográficamente cómo opera de verdad** Pixar, Apple, Stripe, McKinsey o un hospital; carecen de visualización espacial del producto evolucionando. |
| **3. Mundos y Organizaciones Visuales Simulados** | **Stanford Generative Agents (`Smallville`)**, **AI Town**, **Agent Hospital** (Tsinghua), **TheAgentCompany** (CMU) | Muestran salas visuales con avatares, memoria episódica e interacciones entre departamentos (ej. triaje $\rightarrow$ consulta $\rightarrow$ laboratorio en *Agent Hospital*). | *AI Town* prioriza charla social emergente sin fabricar productos reales; *Agent Hospital* es de dominio único; *TheAgentCompany* es un benchmark de evaluación, no un estudio generativo. |
| **4. Gemelos Digitales de una Organización (`DTO`)** | **Gartner DTO Platforms** (**Celonis**, **SAP Signavio**, **ARIS**, **Mavim**) | Modelan departamentos, procesos BPMN, cuellos de botella y KPIs reales de corporativos. | Son **tableros analíticos pasivos** de minería de procesos (>\$100k USD/año): simulan métricas, pero **no instancian a los departamentos con IA para fabricar y entregarte un producto real**. |

### El hallazgo científico clave a resolver: la taxonomía `MAST` (UC Berkeley, 2025)
El estudio *«Why Do Multi-Agent LLM Systems Fail?»* demostró sobre miles de trazas de `ChatDev` y `MetaGPT` que las empresas virtuales fallan cuando:
1. **Todos los puestos usan la misma familia de LLM (*Monocultivo Cognitivo*):** el "Crítico" comparte exactamente los mismos puntos ciegos que el "Autor" y cae en **cascadas de cortesía** (*politeness cascades*) o sumisión jerárquica ante el "Jefe".
2. **Efecto «Juego del Teléfono»:** al pasar conversaciones largas entre 6 áreas, se pierden restricciones tempranas o un área contradice el diseño de otra.
3. **Verificación cosmética:** los agentes "aprueban" por diálogo sin pasar pruebas físicas reales.

---

## 3. Por qué OR27 v6.0 tiene una ventaja única para construir esto de verdad

A diferencia de cualquier framework externo, **OR27 ya posee los 5 pilares físicos pagados (costo marginal \$0.00)** para que una Empresa Gemela no sea un "teatro de chatbots", sino una **fábrica cognitiva real**:

1. **10 Familias Matemáticas Independientes para poblar departamentos distintos:** podemos sentar a `Kimi K3.1` o `Gemini 4 Neon` en *Blue Sky / 3D*, a `Claude Opus 5.6` en *Guion y Narrativa Profunda*, a `GPT-6.3 Astra` + `Grok 4.7` + `Claude Fable 5.2` en la *Mesa Crítica Braintrust / Red Team* (cero puntos ciegos compartidos y cero adulación), y a `DeepSeek V4` / `GPT-6.2 Sol` en *Ingeniería Técnica*.
2. **Motor de Investigación Real en Perfil `P1`:** antes de simular una empresa, OR27 puede usar `Tavily + Cohere Rerank 5.0 Pro + 8 MCPs científicos + zread + Live X + Mistral` para **investigar de verdad los departamentos, puestos, perfiles psicológicos/técnicos, rituales y entregables intermedios** de la empresa o tipo de equipo que pidas.
3. **Fábrica Multimodal Completa para que cada departamento produzca piezas físicas reales:**
   - *Depto. de Ilustración y Arte:* **Vertex AI Imagen 3/4** + `gemini-2.5-flash-image` + revisor visual `gemini-3.1-pro-preview`.
   - *Depto. de Cine, Voz y Música:* **MiniMax-H3 Video 2K** + **Speech 2.8 HD** + **Music 3.0** + **Deepgram Aura-2** + **FFmpeg Cloud Run**.
   - *Depto. de Ingeniería / 3D / Interactivos:* **Cloud Run Jobs**, **E2B Firecracker**, **Modal GPU** y despliegue vivo en **`/preview/{id}/`** con `Neon PostgreSQL 18` + `Upstash Redis`.
   - *Depto. de Finanzas, Estrategia y Ciencia:* **SEC EDGAR XBRL + FRED + Tiingo + Wolfram|Alpha + NVIDIA cuOpt** exportando `.xlsx` (0 errores `#REF!`), `.pdf`, `.docx` y `.pptx`.
4. **Triaje PMO ultrarrápido (`~2,100 tok/s` en `Cerebras CS-3 <-> Groq LPU`):** coordina transiciones y validaciones de formato entre departamentos en `<350 ms` sin inflar la latencia.
5. **Compuertas `G0 → G1 → G2` y Pausa Humana `HITL`:** garantizan que el producto final funcione físicamente y te permiten actuar como **CEO / Director Ejecutivo** cuando quieras aprobar un hito clave.

---

## 4. Propuesta de Diseño: Nueva Sección `#empresas` («Estudio de Gemelos Organizacionales»)

### Fase A · El Motor Etnográfico y Compilador de Empresas (`Investigación → Blueprint Reusable`)

Cuando quieras crear una nueva Empresa o Equipo Gemelo, tendrás **3 formas de instanciarla**:
1. **Clonación por Investigación Profunda (`P1`):** escribes un referente real o híbrido (ej. *«Estudio creativo combinando Walt Disney Imagineering + Pixar»*, *«Consultora estratégica estilo McKinsey + Banca de Inversión»*, *«Equipo de Producto e Ingeniería estilo Stripe + Linear»*, *«Agencia de Marketing y Lanzamientos estilo Apple + Ogilvy»*, *«Laboratorio Farmacéutico / Revisión Sistemática Clínica»*).
   - OR27 investiga en fuentes reales y extrae:
     - **Mapa de Departamentos y Topología de Flujo (DAG con bucles de crítica acotados):** fases secuenciales, carriles paralelos y mesas de revisión.
     - **Inventario de Puestos y Perfiles Humanos (`Role Cards`):** misión del puesto, competencias duras, vocabulario propio del oficio, qué obsesiona a ese perfil, qué defectos jamás deja pasar (*veto criteria*), qué herramientas de OR27 utiliza y qué **Familia Frontera** le queda mejor.
     - **Contratos de Handoff (*Artefactos de Entrada $\rightarrow$ Transformación $\rightarrow$ Artefacto de Salida*).**
2. **Biblioteca de Gemelos Pre-Destilados Listos en 1 Clic:** 6–8 organizaciones maestras ya curadas para usar al instante.
3. **Editor / Fusión de Organizaciones («Org-Mixer»):** guarda tus empresas en una biblioteca persistente; puedes agregar/quitar departamentos, editar el prompt/rúbrica de un puesto o fusionar departamentos de dos empresas distintas.

---

### Fase B · El «Expediente Vivo estilo OpenUSD» (*Project Bible*)

Para evitar el *juego del teléfono* donde el departamento 5 olvida lo que decidió el departamento 1:
- El producto viaja dentro de una **Cápsula Evolutiva Versionada (`expediente_producto/`)**:
  - `00_biblia_maestra.json`: visión inmutable, público objetivo, restricciones duras, estilo y decisiones aprobadas.
  - `01_concepto/`, `02_arquitectura_o_guion/`, `03_critica_braintrust/`, `04_produccion_arte_codigo_datos/`, `05_qa_y_ensamble/`, `06_entrega_final/`.
- Cada departamento recibe **la Biblia Maestra + las capas exactas de los departamentos previos**, añade o refina su propia capa sin destruir las demás, y registra un **sello de evolución (`v0.1 → v0.2 → ... → v1.0`)** con diff auditable.

---

### Fase C · La Experiencia Visual en Vivo («Campus Digital / Piso de Operaciones»)

Al lanzar un encargo a tu Empresa Gemela, la pantalla `#empresas` cobra vida en tiempo real mediante el bus **SSE (`OR27Event`)** con **3 paneles visuales integrados**:

```
┌──────────────────────────────────────────────────────────────────────────────────────────┐
│  EMPRESA GEMELA: Estudio Narrativo & Visual (Inspirado en WDI + Pixar)   [Modo: Director]│
│  ENCARGO: "Libro ilustrado + audiocuento interactivo sobre una luciérnaga astrónoma"     │
├──────────────────────────────────────────────────────────────────────────────────────────┤
│  MAPA VIVO DEL CAMPUS DIGITAL (SVG Isométrico 2.5D / Vista 3D WebGL opcional)            │
│                                                                                          │
│  [1. BLUE SKY POD] ──(v0.2)──▶ [2. STORY & ESCALETA] ──(v0.3)──▶ [3. MESA BRAINTRUST]    │
│   • Imagineer (Kimi K3.1)       • Story Lead (Claude Opus)        • Crítico Arco (GPT-6.3)│
│   • Worldbuilder (Gemini 4)     • Guionista (Sonnet 5.6)          • Crítico Ritmo (Grok) │
│        ✓ Completado                  ✓ Completado                  ↻ Devolvió 2 mejoras  │
│                                           ▲                              │               │
│                                           └────── Ciclo de Mejora ───────┘               │
│                                                          │ (v0.5 Escaleta Aprobada)      │
│                     ┌────────────────────────────────────┼───────────────────────┐       │
│                     ▼                                    ▼                       ▼       │
│        [4A. ARTE & COLORSCRIPT]             [4B. VOZ & MÚSICA]       [4C. EDICIÓN & WEB] │
│         • Dir. Arte (Vertex Imagen)          • Narrador (Speech 2.8)  • Maquetador PDF   │
│         • Revisor Visual (Gemini Vision)     • Compositor (Music 3.0) • Ing. Web 3D      │
│              ● Trabajando en vivo                 ● Trabajando             ○ En espera   │
│                     └────────────────────────────────────┼───────────────────────┘       │
│                                                          ▼                               │
│                                      [5. POST-PRODUCCIÓN, QA G2 & LANZAMIENTO]           │
│                                       • Libro PDF + Audiocuento MP3 + App /preview/{id}/ │
├───────────────────────────────────────────┬──────────────────────────────────────────────┤
│  INSPECTOR DE DEPARTAMENTO & BRAINTRUST   │  METAMORFOSIS DEL PRODUCTO (v0.1 ──▶ v1.0)   │
│  • Puesto activo, perfil y familia IA     │  • [v0.1] 3 semillas Blue Sky                │
│  • Debate real y objeciones resueltas     │  • [v0.3] Escaleta de 12 páginas (antes)     │
│  • Silla del CEO: [Aprobar] [Pedir giro]  │  • [v0.5] Escaleta tras Braintrust (diff)    │
│                                           │  • [v0.8] Láminas PNG + pistas de voz        │
└───────────────────────────────────────────┴──────────────────────────────────────────────┘
```

1. **Mapa Visual de Departamentos y Cápsula Viajera:**
   - Ves cada departamento como una estación/sala iluminada según su estado (`En espera`, `Procesando`, `En sesión crítica Braintrust`, `Retrabajando`, `Aprobado`).
   - Una **cápsula animada del producto** se desplaza por los conductos entre departamentos; cuando el flujo entra a producción, ves cómo se **bifurca en paralelo** (ej. Arte, Audio y Código trabajando al mismo tiempo) y vuelve a converger en Ensamble Final y Compuerta `G2`.
2. **Inspector de Sala y Mesa de Crítica (*Glass-Box Office*):**
   - Al hacer clic en cualquier departamento o puesto, ves quién trabaja ahí (perfil investigado + modelo frontera asignado), qué recibió del área anterior, las objeciones reales de la mesa crítica (*sin texto de relleno ni halagos vacíos*) y cómo mejoró la pieza.
3. **Línea del Tiempo de Evolución del Producto (*Time-Travel Slider `v0.1 → v1.0`*):**
   - Te permite deslizar desde la idea cruda inicial hasta el producto terminado viendo exactamente **qué valor agregó cada departamento** en cada estación.
4. **Modo «Silla del CEO / Productor Ejecutivo» (Opcional):**
   - **100 % Autónomo:** das el objetivo inicial y ves a toda la organización operar de principio a fin.
   - **Con Checkpoints Ejecutivos (`HITL`):** marcas en qué salas quieres que la empresa te pida luz verde (por ejemplo, elegir cuál de los 3 conceptos *Blue Sky* pasa a producción, o aprobar el guion antes de gastar cuota de generación de imágenes/video 2K).

---

## 5. Cuatro Ejemplos de Empresas / Equipos Gemelos y Qué Producto Real Entregarían en OR27

| Empresa / Equipo Gemelo | Departamentos que se investigan y simulan | Familias y motores OR27 que intervienen | Producto final físico verificado por `G2` |
|---|---|---|---|
| **1. Estudio Narrativo & Animación** *(estilo Disney Imagineering + Pixar)* | *Blue Sky Pod* → *Story & Beat Board* ↔ *Braintrust* → *Colorscript & Ilustración* + *Voz/Música* → *Editorial & Web Interactiva* | `Kimi K3.1`, `Claude Opus 5.6`, `GPT-6.3` + `Grok 4.7` (Braintrust), `Vertex Imagen`, `MiniMax Speech 2.8 + Music 3.0 / H3` | **Libro ilustrado `.pdf`** + **Audiocuento `.mp3`** + **Cuento interactivo vivo en `/preview/{id}/`** |
| **2. Productora de Software SaaS Élite** *(estilo Stripe + Linear + Vercel)* | *Product Discovery (PR/FAQ)* → *RFC Arquitectura & OpenAPI* ↔ *Principal Bar-Raiser* → *Backend Neon/Upstash* + *Frontend UI* → *QA Ciego + Red-Team SAST/OSV* | `Claude 5.6`, `GPT-6.2 Sol`, `DeepSeek V4`, `Qwen 4`, `OSV.dev`, `Cloud Run + Neon PG18` | **App SaaS Full-Stack funcionando en `/preview/{id}/`** + **Suite ciega `G2` en verde** + **Reporte SAST/SCA** |
| **3. Agencia de Marketing, Marca y Lanzamiento 360** *(estilo Ogilvy + Apple Product Marketing)* | *Inteligencia de Mercado & Audiencia (`P1`)* → *Posicionamiento & Copywriting* ↔ *Focus Group Sintético Adversario* → *Key Visuals + Spot Video 2K + Landing Page* | `Tavily + Cohere + Grok Live X`, `Claude Sonnet 5.6`, `GPT-6.3`, `Vertex Imagen`, `MiniMax-H3 2K` | **Landing page viva `/preview/{id}/`** + **Spot `.mp4` 2K con voz y música** + **Deck de campaña `.pptx`** + **Plan de medios `.xlsx`** |
| **4. Firma de Estrategia y Banca de Inversión** *(estilo McKinsey + Goldman Sachs)* | *Árbol de Hipótesis MECE* → *Research Macro/XBRL (`P1`)* + *Modelado Cuantitativo DCF/Riesgo* ↔ *Comité de Inversión Red-Team* → *Publicación Ejecutiva* | `SEC EDGAR + FRED + Tiingo + Wolfram`, `Claude Opus 5.6`, `GPT-6.3 Astra`, `Fable 5.2` | **Modelo financiero `.xlsx` (0 errores `#REF!`)** + **Memorando `.pdf`** + **Presentación de consejo `.pptx`** |

---

## 6. Decisiones Acordadas con el Usuario y Arquitectura de «Academia + Estantería Científica/Libros por Departamento» (25-dic-2026)

### A. Decisiones confirmadas
1. **Visualización completa dual:** Mapa Arquitectónico Vivo 2.5D ultranítido por SSE (salas, puestos, diálogos, estantería bibliográfica y cápsula viajera con bifurcación paralela) + interruptor a **Vista Maqueta 3D WebGL**.
2. **3 escalas operativas:** *Célula Ágil* (~4 áreas), *Estudio Completo* (~6 áreas con paralelos + *Braintrust*) y *Hub Corporativo Profundo* (8+ áreas + doble crítica + `G2+`).
3. **Gobierno híbrido:** **Piloto Automático** por defecto con interruptor opcional **«Silla del CEO / Director (`HITL`)»** para aprobar o redirigir en compuertas clave.
4. **Arranque con 2 Empresas Gemelas simbióticas conectadas entre sí:**
   - **Empresa Gemela #2 · Agencia Radar de Tendencias de Software & Fábrica Masiva de Maquetas (*Venture & Mockup Foundry*):** dedicada exclusivamente a investigar tendencias reales de mercado/dolores no resueltos, evaluar viabilidad y **fabricar en paralelo lotes de 3 a 5 borradores y maquetas interactivas clicables** (`/preview/{id}/` + scorecard `.xlsx`/`.pdf`) para comparar y descartar rápido.
   - **Empresa Gemela #1 · Estudio de Experiencias Digitales de Entretenimiento (estilo Disney/Pixar) & Hub Complejo de Evolución Total:** crea experiencias digitales memorables (cuentos interactivos, mundos 3D, narrativas audiovisuales 2K, apps) y funciona como el **Hub maestro** capaz de tomar cualquier idea —o una **maqueta ganadora promovida en 1 clic desde la Empresa #2**— y evolucionarla por todos los departamentos hasta llevar el producto o servicio al límite.

### B. Arquitectura de «Academia y Estantería Departamental» (Papers Científicos + Libros Open-Access + Biblioteca Propia)
- **Por qué eleva radicalmente la calidad:** la búsqueda web convencional solo captura descripciones superficiales de blogs/RR. HH.; descargar papers revisados por pares y libros técnicos/monografías dota a cada puesto de **modelos mentales formales, teoremas, taxonomías de fallo y rúbricas empíricas del estado del arte**.
- **Cómo evitar los 3 riesgos reales (Token Bloat, Copyright y Ruido OCR):**
  1. **Cero piratería — 3 canales 100 % legítimos:** (a) descarga automática de PDFs/XML de acceso abierto desde **`arXiv`, `OpenAlex`, `Semantic Scholar`, `EuropePMC`, `PubMed`, `CORE` y `CrossRef`**; (b) descarga de libros académicos y monografías abiertas desde **`DOAB` (Directory of Open Access Books), `Open Library` / `Internet Archive OA`, `NCBI Bookshelf`** y manuales técnicos abiertos; y (c) **Bandeja de Libros Propios por Departamento** para arrastrar tus propios PDFs/EPUBs procesados con `Mistral OCR 4.1` + `MarkItDown`.
  2. **Destilación en 2 Capas (Sin saturar la ventana de contexto en runtime):**
     - **Capa Offline («Fase de Academia del Puesto»):** un modelo de `1M` de contexto lee los papers y libros descargados, verifica sus DOIs/fuentes y destila un **Playbook Cognitivo de Élite (`<= 4 KiB`)** con heurísticas accionables, anti-patrones y criterios de veto citados.
     - **Capa Online («Estantería RAG L3 del Departamento»):** los textos completos quedan indexados en `pgvector 768d + FTS` particionados por `empresa_id + departamento_id`; durante la simulación el agente lleva su Playbook ligero de `4 KiB` y consulta pasajes exactos con **`Cohere Rerank 5.0 Pro`** en `<400 ms` solo cuando necesita fundamentar una decisión técnica o creativa.
  3. **Saneamiento `G0`:** todo PDF/libro descargado pasa por `DLP L1 + Prompt Guard 2 + sobre Nonce` y huella SHA-256 antes de indexarse.
