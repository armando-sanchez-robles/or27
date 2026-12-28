# Plan de Iteración 9 · Empresa Gemela Digital Corporativa y Hub Creativo Multidisciplinario (`OR27 v6.2` · Costo Incremental \$0.00)

**Fecha:** 2026-12-26  
**Estado:** Implementado y verificado (`45/45` suites offline en verde)  
**Versión objetivo:** **OR27 v6.2** (`ADR-037`)  
**Invariantes obligatorios (`AGENTS.md`):**
1. **Cero secretos y cero PII** en código, pruebas, artefactos y logs (confinamiento automático a GCP/local cuando `G0` detecte datos sensibles).
2. **No limitar Google AI Ultra 20x en operación diaria:** `modo_predeterminado` en `inventario/precios_modelos.json` permanece intacto en `simulacion_paralela`.
3. **Cero precios fijos en código:** todas las tarifas, topes y guardas de cuota viven únicamente en `inventario/precios_modelos.json`.
4. **Compatibilidad total y CI en verde:** preservar el 100 % de las **44 suites existentes** y sumar la **Suite #45 (`app/verificar_empresa_corporativa.py`)**, manteniendo en verde `node --check app/ui.js`, `node --check app/empresas_ui.js`, `python -X utf8 -B -m evaluacion.eval_gate` y `python -X utf8 -B -m app.ejecutar_pruebas`.

---

## 1. Fundamento Empírico: Cómo Trabajan en la Vida Real estos Estudios (Cero Invención en el Aire)

El diseño de esta iteración destila las prácticas operativas verificadas en **cinco industrias reales de producción digital** y en la literatura reciente de sistemas multi-agente organizacionales:

1. **Estudios de Cine y Animación (`Pixar`, `DreamWorks Animation`, estándar `MovieLabs 2030` y `Autodesk ShotGrid / Flow Production Tracking`):**
   - **Separación de líneas bajo una cabeza ejecutiva:** arriba operan el **Director General / Studio Head**, el **Director Creativo / Showrunner** (dueño de la visión) y el **Productor Ejecutivo / Line Producer** (dueño del cronograma, cuotas y asignación de departamentos).
   - **Jerarquía interna por departamento:** cada área tiene un **Head of Department / Supervisor** (gerente), **Leads** y **Artists / Specialists**. El equipo arranca con sesiones de ***Dailies / Sweatbox*** donde los especialistas presentan avances, reciben notas puntuales del supervisor/director e iteran antes de declarar una toma *"Final"*.
   - **Traspaso controlado (*Turnover*: `Publish → Validate → Ingest`):** ningún departamento aguas abajo (*Lighting*, *Animation*, *Editorial*, *Sound*) arranca a ciegas; un validador de esquema y el supervisor receptor verifican que el activo publicado cumpla el contrato técnico. Si falta geometría, referencias o nomenclatura, el *turnover* se rechaza y regresa al departamento emisor antes de gastar horas de render.
2. **Estudios Multidisciplinarios de Diseño, Entretenimiento y Tecnología (`BUCK`, `IDEO`, agencias integradas):**
   - Operan como una **matriz de Gremios permanentes (*Guilds*: Diseño/Arte, Animación/Cine, Sonido, Tecnología/Web/3D, Editorial, Producción)** de la cual el Productor Ejecutivo convoca dinámicamente un **Pod a medida por proyecto** con una matriz **RACI / IDEAS** clara (`Responsible` = Especialista, `Accountable / Signed` = Gerente de Área, `Consulted` = Braintrust, `Answerable` = Director General). Nunca se movilizan todos los departamentos para todos los encargos.
3. **Casas Productoras de Podcast y Ficción Sonora (`Gimlet Media / Spotify Studios`, `PRX`, `Pacific Content`):**
   - Flujo real en 5 eslabones: **Executive Producer** (alcance y formato) → **Showrunner / Story Editor + Scriptwriters** (guion oral *table-read* sin acotaciones mezcladas en líneas habladas) → **Voice Director & Talent** (voces diferenciadas por personaje/host con respuesta acústica uniforme) → **In-House Composer & Sound Designer** (60–70 % de música original compuesta en casa y diseño sonoro) → **Mastering Audio Engineer** (mezcla multipista, *ducking* y normalización broadcast **`-16 LUFS`** + notas/transcripción).
4. **Editoriales de Libros Ilustrados y Estudios de Webtoon / Cómic (`Penguin Random House`, `WEBTOON Studios`, `KP Comics Studios`, pipeline clásico de 7 etapas):**
   - Regla de oro industrial: **bloqueo de manuscrito/guion antes del arte final** (*Manuscript Lock* y límite de `<35 palabras por viñeta` en cómic), **Character Sheets obligatorios** antes de dibujar páginas para conservar rostro y vestuario del protagonista, separación estricta entre **Arte del Panel (Pencils/Inks/Colors sin letras incrustadas)** y **Lettering / Tipografía** (globos y textos vectoriales/HTML compuestos encima para evitar letras deformes y respetar márgenes de corte/*bleed*), y **Preprensa (*Flightcheck*)** antes de exportar PDF o publicar web.
5. **Ingeniería Multi-Agente Basada en SOPs (`MetaGPT` ICLR 2024, `ChatDev` ACL 2024, `MacNet` ICLR 2025 y Taxonomía `MAST` UC Berkeley 2025):**
   - `Code = SOP(Team)`: los traspasos entre roles solo escalan sin degradarse cuando intercambian **artefactos estructurados con esquema** (no charla libre).
   - *Communicative Dehallucination* (`ChatDev`) + mitigación anti-complacencia (`MAST`): el agente que aprueba o recibe un insumo como *input* **debe pertenecer a una familia matemática distinta** a la del productor para evitar cascadas de adulación (*sycophancy*), y todo bucle de retrabajo debe tener cota superior determinista (`max_rondas`) con arbitraje ejecutivo.

---

## 2. Nuevo Organigrama Corporativo del Hub Creativo (`estudio-imagineering-hub` v2.0)

La empresa pasa de una fila rígida de nodos a una **corporación matricial de 12 unidades** (**1 Dirección General**, **1 Consejo Crítico Independiente**, **9 Departamentos Gremiales Especializados** y **1 Dirección de QA Ciego & Certificación Comercial `G2-Producto`**), gobernada por **10 familias frontera independientes**:

| Unidad / Departamento | Gerente de Área (*Accountable*) | Especialistas Internos (*Responsible*) | Caja de Herramientas Reales en OR27 (*Scoped Toolbox*) | Familia IA Base |
| :--- | :--- | :--- | :--- | :--- |
| **`00` · Dirección General & Producción Ejecutiva** | `Director General (CEO Studio) & Executive Showrunner` | `Line Producer & FinOps Quota Planner`, `RACI & Pod Router` | Clasificador de líneas de producto, `finops` + `mmx quota show` + `deepgram_estado`, planificador DAG de *Pods* | `openai` (`gpt-6.3-astra`) |
| **`01` · Investigación, Cultura & Desarrollo IP (Blue Sky)** | `VP of Development & Worldbuilding` | `Domain & Cultural Researcher`, `Blue-Sky World Architect` | `Tavily Search/Extract`, `OpenAlex / arXiv`, Estantería RAG L3 (`Cohere Rerank 5.0`), `FRED/Tiingo/SEC` | `kimi` (`k3.1-pro-highspeed`) |
| **`02` · Sala de Guion, Narrativa & Arquitectura UX** | `Head of Story & Managing Editor` | `Picture-Book / Literary Author`, `Audio Podcast Scriptwriter`, `Screenwriter (Episodic/2-min)`, `Comic Scriptwriter (<35 w/panel)`, `UX Story Architect` | Validador estructural de guion por medio, calculador de tiempo oral (`WPM → s`), filtro cero-jerga en texto creativo | `claude` (`claude-opus-5-6`) |
| **`03` · Consejo Crítico Braintrust (Multi-Familia)** | `Braintrust Chair` (*pausa Silla del CEO opcional*) | `Dramatic & Structural Critic`, `Audience Rhythm & Clarity Advocate` | Verificador anti-MAST multi-familia, auditor `Agent SOPs` RFC 2119 (`MUST` / `MUST NOT`) | `grok` (`grok-4.7`) + `openai` |
| **`04` · Dirección de Arte, Casting Visual & Colorscript** | `Production Designer & Art Director` | `Character Sheet & Turnaround Designer`, `Colorscript & Lighting Key Artist` | **`Vertex AI Imagen 3`** + **`gemini-2.5-flash-image`** (genera `hoja_personaje_canonica.png` y portada), generador `Colorscript SVG` | `gemini` (`gemini-4-neon`) |
| **`05` · Ilustración Editorial, Viñetas & Storyboard Keyframe** | `Head of Illustration & Sequential Art` | `Editorial Plate Illustrator`, `Sequential Comic Panel Artist`, `Cinema First-Frame Storyboarder` | **`gemini-2.5-flash-image` con imagen de referencia del protagonista** (continuidad visual real), inspector de dimensiones y detector anti-texto quemado en PNG | `gemini` + crítico visual `glm` (`glm-5.4`) |
| **`06` · Cinematografía Virtual & Animación 2K** | `Director of Photography (DP) & Animation Supervisor` | `2K Camera & Motion Operator`, `Shot Continuity Technical Director` | **`mmx video generate` (`MiniMax-H3` / `Hailuo` `--first-frame`)**, guarda `mmx quota >= 20 %`, compositor de movimiento 2K `FFmpeg`, `ffprobe` | `minimax` (`MiniMax-M4` + `H3`) |
| **`07` · Casting Vocal, Música Original & Ingeniería Sonora** | `Supervising Sound Designer & Voice Director` | `Multi-Voice Dialogue Producer`, `Original Score Composer`, `Broadcast Audio Mixer (-16 LUFS)` | **`MiniMax Speech 2.8 HD`**, **`Deepgram Aura-2`** (múltiples voces por rol), **`MiniMax Music 3.0`**, **`Deepgram Nova-3`** (alineación `.srt`), **`FFmpeg` EBU R128 / `-16 LUFS` + *ducking*** | `minimax` + `deepgram` |
| **`08` · Edición, Tipografía, Lettering & Preprensa** | `Editorial Production & Prepress Director` | `Book Typesetter & KDP Designer`, `Comic Letterer`, `Corporate Office Designer` | **`Chromium Headless CSS Paged Media` (`page.pdf()`)**, **`PyMuPDF (fitz)`** *flightcheck*, `openpyxl`, `python-pptx`, `python-docx` | `mistral` (`mistral-large-4-0`) |
| **`09` · Ingeniería Interactiva Web, Webtoon, Apps & 3D** | `VP of Interactive Engineering` | `Frontend / Webtoon Reader / Three.js Engineer`, `Backend FastAPI & Cloud Run Engineer` | **Motor DAG de código (`app/motor.py`)**, parches `SEARCH/REPLACE`, **`E2B Firecracker Sandbox`**, **`Cloud Run /preview/{id}/`** | `deepseek` (`deepseek-v4-pro-0813`) |
| **`10` · Postproducción, Montaje NLE & Masterización** | `Head of Post-Production & Finishing` | `Lead Picture & Episode Editor`, `Subtitling (.srt) & Packaging Specialist` | **`FFmpeg` NLE programático** (corte multipista, transiciones, sincronía A/V, subtítulos `.srt`, carpetas por temporada), sellado SHA-256 | `glm` (`zai-coding-plan/glm-5.4`) |
| **`11` · Dirección Técnica, QA Ciego & Compuerta `G2-Producto`** | `Chief Quality Officer & Supervising TD` | `Commercial Product Zero-Jargon Auditor`, `Automated Test, Visual & Security Inspector` | **`Playwright Chromium G2-UI`** (contraste WCAG + captura), **`PyMuPDF G2-Producto`**, **`ffprobe G2-Media`**, `unittest` / `node --test`, `SAST + OSV.dev` | `qwen` (`qwen4-max`) |

---

## 3. Protocolo Operativo de 3 Bucles: Cómo Fluye y se Aprueba el Trabajo

### Bucle A · Despacho Ejecutivo y Activación Dinámica del *Pod* (`00 · Dirección General`)
Al recibir cualquier encargo del usuario (o una promoción desde la Empresa #2), el **Director General + Line Producer**:
1. Clasifica el **arquetipo de producto** (o combinación transmedia) y calcula el presupuesto de recursos (`cuota mmx`, tiempo estimado, páginas/minutos/episodios).
2. Emite la **`00_carta_produccion_y_pod.json`** encendiendo **únicamente los departamentos necesarios** (*Pod Activo*) y marcando el resto como `en_guardia_no_requerido`:
   - **Libro / Cuento Ilustrado PDF:** `00 → 01 → 02 → 03 → 04 → 05 → 08 → 11` *(8 unidades; apaga Cine 2K, Sonido e Ingeniería Web)*.
   - **Podcast / Audiolibro / Ficción Sonora `.mp3`:** `00 → 01 → 02 → 03 → [04 Portada || 07 Voces + Música + Mezcla -16 LUFS] → 10 → 11` *(8 unidades; apaga Preprensa PDF, Viñetas e Ingeniería Web)*.
   - **Cortometraje o Serie de Cortos de 2 min `.mp4`:** `00 → 01 → 02 → 03 → 04 → 05 (Keyframes) → [06 Cine 2K || 07 Voces + Música] → 10 (Montaje + .srt) → 11` *(10 unidades cinematográficas completas)*.
   - **Página Web tipo Cómic / Webtoon con Historias:** `00 → 01 → 02 → 03 → 04 → 05 (Viñetas sin texto) → 09 (Lector Web + Globos HTML/CSS + /healthz) → 11 (G2-UI Chromium)` *(8 unidades)*.
   - **Videojuego 3D, App SaaS, Curso `.pptx` o Producto Digital Abierto:** `00 → 01 → 02 → 03 → [04 si requiere arte] → [08 Office ó 09 Ingeniería DAG motor.py] → 11` *(cero caída en plantillas fijas)*.

### Bucle B · Trabajo Interno por Departamento (`Gerente → Especialistas → Dailies → Firma`)
Dentro de cada departamento activado `D`:
1. **Asignación (`Manager Brief`):** el Gerente de `D` traduce los insumos recibidos en órdenes concretas para sus Especialistas.
2. **Ejecución con Herramientas (`Specialist Execution`):** cada Especialista ejecuta su trabajo con su *Scoped Toolbox* y deposita los artefactos reales (`ronda 1`) en el área de trabajo de la tarea.
3. **Sesión de *Dailies* (`Especialista ↔ Gerente`, hasta `2` rondas en `estudio` y `3` en `corporativo`):**
   - El Gerente audita el entregable contra la **Definición de Terminado (`DoD`)** de su área (combinando chequeos deterministas de la herramienta + revisión experta).
   - Si no cumple, emite **`Notas de Dailies`** quirúrgicas (`COMPANY_DEPT_DAILIES_REVISION`) y el Especialista corrige solo lo señalado antes de volver a presentar.
4. **Aprobación Gerencial (`COMPANY_DEPT_MANAGER_APPROVED`):** el Gerente firma el **`Acta de Salida`** del departamento `D`.

### Bucle C · Compuerta Bilateral de Recepción (`Aprobación como Input por el Siguiente Departamento`)
Exactamente como ocurre en *Turnovers* reales de cine/editorial (`Publish → Validate → Ingest`):
1. Antes de que el departamento siguiente `D_next` inicie a sus especialistas, el **Gerente de `D_next`** (siempre de **familia IA independiente** cuando hay frontera crítica) inspecciona el paquete entrante contra su **Contrato de Entrada (`Definition of Ready / Intake Checklist`)**.
2. **Si el insumo es apto:** firma **`COMPANY_INPUT_ACCEPTED`** y arranca su equipo.
3. **Si el insumo tiene defectos para la siguiente fase** (ej. Sonido detecta acotaciones técnicas mezcladas en parlamentos; Cine 2K detecta que falta el `first_frame` de un plano o que los tiempos no suman 2 min; Ingeniería Webtoon detecta viñetas faltantes o diálogos de 90 palabras que tapan el dibujo):
   - El Gerente de `D_next` emite un **`Ticket de Devolución de Input` (`COMPANY_INPUT_REJECTED_RETURNED`)** hacia el departamento responsable `D_prev`.
   - `D_prev` reabre su ciclo focalizado, corrige el defecto con sus herramientas, su Gerente re-aprueba y `D_next` vuelve a validar la recepción.
   - **Garantía matemática anti-bucle infinito:** máximo `2` devoluciones por arista; si persiste discrepancia en el tercer intento, el **Director General (`00`)** arbitra y destraba con una directriz vinculante.

---

## 4. Arquitectura de Implementación por Etapas en el Código de OR27

### Etapa 1 · Contratos Organizacionales, Cajas de Herramientas por Área y Motor de 3 Bucles (`app/empresas_corporativo.py`, `app/empresas_gemelas.py`)
- Crear el módulo **`app/empresas_corporativo.py`** (manteniendo `app/empresas_gemelas.py` limpio y 100 % retrocompatible con la API REST actual `/api/empresas*`):
  - Esquemas formales de **`CartaProduccionPod`**, **`OrdenEspecialista`**, **`RevisionDailies`**, **`ContratoEntradaInput`** y **`TicketDevolucionInput`**.
  - Registro **`CAJA_HERRAMIENTAS_POR_DEPTO`** con permisos estrictos de mínimo privilegio (un especialista de Guion no puede disparar `mmx video`; un especialista de Sonido no puede tocar `server.py`).
  - Ejecutor **`ejecutar_pod_corporativo()`** con soporte de olas paralelas (`ThreadPoolExecutor`), bucle interno `Gerente ↔ Especialista` y compuerta bilateral `Turnover Input Gate` con tope `max_devoluciones_arista = 2` + desempate del Director General.
  - Actualizar el **Clonador Etnográfico (`investigar_y_crear_empresa_gemela`)** para que cualquier empresa nueva creada por el usuario herede automáticamente la jerarquía `Director General → Gerentes → Especialistas + Contratos de Input + Toolboxes`.

### Etapa 2 · Los 4 Nuevos Talleres de Producción Real con Herramientas (junto al Editorial PDF `ADR-036` ya activo)
Cada departamento de producción materializa activos reales verificables (con modo determinista offline limpio cuando `OR27_EMPRESAS_MODO_OFFLINE=1` para CI):
1. **`app/empresas_taller_audio.py` (Podcast, Audiolibro y Ficción Sonora `.mp3`):**
   - Guion multi-hablante validado → síntesis por turno de voz alternando voces reales (`MiniMax Speech 2.8 HD` / `Deepgram Aura-2`) → música original de apertura/cierre (`MiniMax Music 3.0`) → mezcla, *ducking* y normalización **`-16 LUFS`** con `FFmpeg` → `episodio_master.mp3` + portada `3000×3000` (`Vertex Imagen`) + `transcripcion.srt` y `notas_programa.md`, auditado por `G2-Media` (`ffprobe`).
2. **`app/empresas_taller_cine.py` (Cortometraje y Serie de Cortos de 2 Minutos `.mp4`):**
   - Escaleta cronometrada (`120 s` en ~`16` planos de `7.5 s`) → `hoja_personaje_canonica.png` (`04`) → fotogramas clave consistentes por plano (`05`, `gemini-2.5-flash-image` con referencia del protagonista) → rodaje 2K con `MiniMax-H3 --first-frame` (dosificado automáticamente según `mmx quota show >= 20 %`, combinando clips `H3` + animación de cámara 2K `FFmpeg zoompan` de alta fluidez si el usuario pide múltiples episodios o la cuota semanal está ajustada) → voces por personaje + score `Music 3.0` + subtítulos `.srt` → `cortometraje_2k_final.mp4` (y en series: `temporada_biblia.json` + `ep01_piloto.mp4` + endpoint/botón **«Producir Siguiente Episodio (`ep02`, `ep03`...)»** conservando elenco vocal y hoja de personaje).
3. **`app/empresas_taller_webcomic.py` (Página Web tipo Cómic / Webtoon con Historias):**
   - Guion secuencial (`<35 palabras/viñeta`) → `hoja_personaje_canonica.png` → generación de viñetas `.png` consistentes *sin texto incrustado* (`05`) → construcción por Ingeniería Interactiva (`09`) de una aplicación web responsiva propia (`index.html` + estilos + JS + `server.py` `/healthz`) con modo *Webtoon* vertical y modo Página de Cómic, **globos de diálogo y cartelas HTML/CSS reales**, selector de capítulos/historias y verificación visual real con `Playwright G2-UI`.
4. **`app/empresas_taller_abierto.py` (Software, Juegos 3D, Apps SaaS y Paquetes Office a Medida):**
   - Conecta el expediente aprobado por `00..03` directamente con el planificador/productor DAG general de OR27 (`app/motor.py`) y los generadores Office (`openpyxl`, `python-pptx`, `python-docx`), erradicando el antiguo fallback estático `_construir_paquete_estudio_hub` en corridas reales.

### Etapa 3 · Compuerta Universal `G2-Producto` por Medio (`app/empresas_corporativo.py`, `app/empresas_libro_editorial.py`)
Extender la filosofía `G2-Producto` (`ADR-036`) a **todos los formatos**:
- **Cero meta-texto interno en el producto del cliente final:** ni el `.pdf`, ni la locución del `.mp3`, ni los diálogos/subtítulos del `.mp4`, ni las historias del Webcómic pueden mencionar *"OpenUSD"*, *"Braintrust"*, *"G2"*, *"Prompt"*, *"Stage"* o nombres de modelos IA.
- **Inspección física real del binario principal:** `PyMuPDF` para PDFs, `ffprobe` (duración mínima, pista de video + pista de audio no muda) para `.mp3`/`.mp4`, `Playwright Chromium` (imágenes de viñetas cargadas `naturalWidth > 0`, contraste legible y `0` errores JS) para Webcómics/Apps, y validación de fórmulas/diapositivas para Office.

### Etapa 4 · Campus Corporativo Vivo en Frontend (`app/empresas_ui.js`, `app/index.html`, `app/style.css`, `app/server.py`)
- **Visualización del *Pod* Dinámico en 2.5D (SVG) y 3D (`<canvas>`):**
  - Nodo superior de **Dirección General & Line Producer**; los departamentos convocados al proyecto se iluminan con conectores activos y los departamentos no requeridos muestran estado discreto `En guardia (no requerido)`.
  - Animación visual de **flechas ámbar de devolución (`B ↺ A`)** cuando un departamento rechaza un *input* en el *Turnover* y solicita corrección al anterior.
- **Inspector Jerárquico de 3 Niveles al hacer clic en cualquier departamento:**
  - Tarjeta del **Gerente de Área** + lista de **Especialistas** con sus **Herramientas asignadas**.
  - Pestaña de **Dailies Internas (`Especialista ↔ Gerente`)** y **Contrato de Recepción / Devolución de Input**.
  - Acción en 1 clic para series: **«Rodar Siguiente Episodio (`ep02`...)»** cuando el producto es una serie episódica.

### Etapa 5 · Suite de Verificación Integral #45 (`app/verificar_empresa_corporativa.py` + `app/ejecutar_pruebas.py`)
10 pruebas automatizadas offline (`$0`, deterministas para CI):
1. Clasificación del Director General y activación selectiva de *Pods* distintos para Libro PDF, Podcast `.mp3`, Corto/Serie `.mp4`, Webcómic Web y App/Juego 3D.
2. Permisos de mínimo privilegio en `CAJA_HERRAMIENTAS_POR_DEPTO` (bloqueo de herramientas fuera del rol).
3. Ciclo interno `Gerente ↔ Especialista` (*Dailies*): detección de defecto en `ronda 1`, corrección en `ronda 2` y firma gerencial.
4. Compuerta bilateral de *Input* (`Turnover`): rechazo formal por el departamento receptor (`D_next ↺ D_prev`), retrabajo focalizado y aceptación en re-entrega.
5. Cota anti-bucle infinito (`max_devoluciones_arista = 2`) con arbitraje vinculante del Director General.
6. Heterogeneidad obligatoria anti-MAST entre departamento productor y gerente receptor/crítico.
7. Taller Podcast/Audio: generación y verificación `G2-Media` de `.mp3` multipista + `.srt` + cero jerga técnica.
8. Taller Cine/Series: generación de storyboard con continuidad de personaje, `.mp4` verificado, `.srt` y soporte multi-episodio con guarda `mmx quota`.
9. Taller Webcómic: lector HTML/CSS/JS con viñetas `.png`, globos tipográficos reales, `/healthz` y auditoría `G2-UI`.
10. Clonador Etnográfico Corporativo + compatibilidad intacta con las 44 suites previas.
