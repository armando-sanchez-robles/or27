# Plan Maestro de Evolución · OR27 (Arquitectura 100 % Google Cloud + Google AI Ultra)

Fecha: 2026-12-21  
Objetivo: **Ejecutar de forma general cualquier tipo de tarea de manera independiente y automática**, aprovechando al 100 % la suscripción **Google AI Ultra 20x + 30 TB** y los créditos mensuales de **Google Cloud (`or27-lab-2026`)**, con **persistencia 100 % en Google Cloud**, **cómputo aislado 100 % en contenedores/sandboxes de Google (incluyendo GPUs NVIDIA vía Cloud Run L4 y Google Colab MCP)** y una **UI/UX moderna con progreso y observabilidad reales en tiempo real**.

---

## 0. Base real ya aprovisionada en Google (`cuenta-gcp-lab@ejemplo.invalid`)

- **Configuración aislada de `gcloud`:** `[or27]` (separada de `[default]` para no cruzar entornos).
- **Proyecto GCP activo:** `or27-lab-2026` (*Nombre:* `OR27`, *Project Number:* `14036266998`).
- **Facturación y créditos activos:** vinculado a `BMAD-ORCHESTRATION` (`billingAccounts/0184DD-A5EBB7-685B51`, saldo de tarjeta `MX$0.00`), con **`MX$3,090.96` activos en créditos promocionales** + **`~MX$1,965/mes` ($100 USD/mes)** recurrentes del Google Developer Program Premium.
- **Doble red de presupuestos activa en GCP:**
  1. `OR27 Consumo Creditos 1800 MXN` (`90c50a58-b071-4ce0-8420-09729024d4b8`, `exclude-all-credits`): alertas al 50 %, 80 %, 95 % y 100 % del consumo mensual bruto de créditos en `or27-lab-2026`.
  2. `OR27 Proteccion Tarjeta Neto 20 MXN` (`7a9cf900-83ba-4d06-b8cf-69b7d50fae16`, `include-all-credits`): alertas al 10 % (`MX$2`), 50 % (`MX$10`) y 100 % (`MX$20`) si cualquier cargo neto después de créditos llegara a tocar el método de pago.
- **Cuota de inferencia Ultra 20x verificada en el equipo (`agy 1.5.31`):** 23 perfiles activos en dos familias independientes (**Gemini 4 Neon, Carbon, Helium, Hydrogen** + **Claude Opus 5.5 y Sonnet 5.5**), más **1,000–2,000 Compute Units/mes en Google Colab** y **30 TB en Google One (Drive)**.

---

## Principios rectores

1. **Economía costo-cero adicional:** priorizar siempre los recursos ya cubiertos por **Google AI Ultra 20x** (`agy` / `google-antigravity` SDK para inferencia, Colab MCP para GPU pesada, Drive API 30 TB para archivo histórico) y por los **$100 USD/mes de créditos GCP** (Cloud SQL, Cloud Run Jobs, Vertex Sandbox, GCS y APIs multimodales `google-genai`), retirando gradualmente la dependencia de Azure y eliminando Docker/WASI local.
2. **Persistencia 100 % en Google Cloud:** **Cloud SQL for PostgreSQL + `pgvector`** conectado mediante **Cloud SQL Python Connector + IAM Auth** (sin IPs `/32` manuales en firewall ni contraseñas estáticas), `psycopg_pool`, búsqueda híbrida `'simple' + 'spanish'` + HNSW RRF, más **Google Cloud Storage (`gs://`)** para artefactos calientes y **Google Drive (30 TB)** como bóveda histórica de respaldos y entregables.
3. **Cómputo aislado 100 % en la nube de Google (CPU y GPU NVIDIA):** ningún código generado corre en el host ni en Docker local. Todo se enruta mediante `ExecutionBackend` hacia **Vertex AI Agent Engine Code Execution Sandbox**, **Cloud Run Jobs** (CPU y **GPU NVIDIA L4** serverless por segundo) o **Google Colab MCP** (GPUs **NVIDIA T4/L4/A100** y TPUs con las CCUs mensuales de Ultra).
4. **Observabilidad real en tiempo real:** streaming desde el origen (`google-antigravity` SDK asíncrono / `Popen` incremental + *tail* de Cloud Logging y Colab → bus local `asyncio.Queue` + persistencia agrupada en `event_log` → SSE tipado estilo AG-UI con reconexión `Last-Event-ID`).
5. **Frontera de confianza estricta y privilegio mínimo pre-exposición:** los modelos jamás reciben credenciales de GCP/Drive (`entorno_modelo` limpia `GOOGLE_*`, `GCLOUD_*`, `CLOUDSDK_*`, `GEMINI_API_KEY`, además de variables heredadas de BD/nube); se usa una Service Account dedicada por rol con alcance mínimo; *zero-tool canary* para cada versión de CLI; y rol SQL *append-only* (`INSERT, SELECT`, sin `UPDATE/DELETE`) sobre `event_log` y `captures`.
6. **Determinismo confinado (*compilar → validar → ejecutar*):** el LLM propone artefactos tipados (`RuntimeSpec`, planes DAG, código/parches) y un motor determinista valida y ejecuta (`G0 → G1 → G2`). Los verificadores mecánicos (de código y de artefactos binarios/documentales) tienen poder de veto sin filtrar su fuente al modelo corrector, nada entra al estado autoritativo sin evidencia ejecutada y el replay se logra por *event sourcing* (nunca dependiendo de `temperature=0`).

---

## 1. Mapa de recursos del ecosistema Google asignados a OR27

| Capa | Servicio / API adoptado | Ventaja frente al diseño anterior (SQLite / Azure ACI / parches locales) |
|---|---|---|
| **Inferencia y revisión cruzada** | **`google-antigravity` SDK** + **`agy 1.5.31`** (23 perfiles Ultra 20x: familias **Gemini 4** y **Claude 5.5**) + CLIs secundarios en reserva. | Streaming nativo de tokens/pensamiento, **dos familias independientes (Gemini vs. Claude) a costo $0 extra** y fin del bloqueo por versión `1.5.30` en `inventario/google.json`. |
| **Embeddings y multimodalidad** | **`google-genai` SDK** (`gemini-embedding-001` / `Embedding 2`, **Imagen 3/4**, **Veo**, **Chirp 2/3** STT, PDF nativo y **Batch API -50 %**). | Elimina el pico local de 481 MiB RAM de `fastembed`/ONNX, el hack de PNG vía Codex y la carga CPU local de Whisper. |
| **Base de datos y cola durable** | **Cloud SQL for PostgreSQL + `pgvector`** (`us-central1`) con **Cloud SQL Python Connector (IAM Auth)** y `psycopg_pool`. | Sin SQLite en OneDrive, sin abrir firewall IP `/32` residencial ni gestionar rotación de passwords estáticos. |
| **Artefactos y bóveda 30 TB** | **Google Cloud Storage (`gs://`)** (Signed URLs V4 + SHA-256) + **Google Drive API v3 (30 TB)** + exportación opcional a Docs/Sheets/Slides. | Soporta entradas y salidas binarias reales (`.xlsx`, `.pdf`, `.png`, `.zip`, `.mp4`, datasets) y archivo histórico ilimitado en los 30 TB de Ultra. |
| **Sandboxes CPU y GPU NVIDIA** | 1) **Vertex AI Agent Engine Sandbox** (Python stateful rápido)<br>2) **Cloud Run Jobs + Artifact Registry** (multi-runtime + **GPU NVIDIA L4**)<br>3) **Google Colab MCP** (`colaboratory.googleapis.com/mcp`, **A100/L4/T4/TPU**)<br>4) *Opcional:* **NVIDIA NIM API Catalog** para pruebas comparativas. | Arranque en segundos vs. ~60–90 s de ACI frío, capa *Always Free* en Cloud Run, sin tope artificial de 10 jobs/día y **acceso inmediato a GPUs NVIDIA** pese al `GPUS_ALL_REGIONS = 0` inicial de Compute Engine. |

---

## 2. Brechas actuales del código que este plan corrige (auditoría adversarial)

1. **`agy 1.5.31` deshabilitado hoy:** `inventario/google.json` fija `"1.5.30"` y solo habilita 2 de los 23 perfiles, dejando fuera toda la cuota Google AI Ultra 20x.
2. **Filtrado incompleto de entorno hacia modelos:** `app/seguridad_azure.py` (`entorno_modelo`) aún no purga `GOOGLE_*`, `GCLOUD_*`, `CLOUDSDK_*` ni `GEMINI_API_KEY` ( y dirige `CLOUDSDK_CONFIG` solo para Azure).
3. **Falso tiempo real:** `app/proveedores.py`, `app/cli_principales.py` y `app/cli_adicionales.py` usan llamadas bloqueantes (`subprocess.run`/`communicate`) sin streaming, y los logs remotos solo se recogen al terminar.
4. **Esquema PostgreSQL perfectible:** `app/almacen/schema_postgres.sql` usa solo `to_tsvector('spanish', ...)` (rompe búsqueda de código/`snake_case`), `BYTEA` en `memoria.consultas` y dimensión fija `384` de `fastembed` en vez de parametrizar `768` (MRL de `gemini-embedding-001`).
5. **Cuello de botella en `app/contratos.py`:** prohíbe extensiones binarias/documentales (`.pdf`, `.xlsx`, `.docx`, `.pptx`, `.png`, `.zip`, `.mp4`), limita a 6 pasos / 24 archivos / 120 KB, impide editar una misma ruta en dos pasos y obliga a meter todo entregable dentro del JSON textual del LLM.
6. **Verificación independiente atada a Python:** `app/verificacion.py` solo genera `unittest` para `.py` y en multi-ronda existe riesgo de *reward hacking* si se expone el código del verificador al corrector.
7. **Seguridad HTTP local y UX rígida:** falta token anti-CSRF (`X-OR27-Token` + `Sec-Fetch-Site`) en `app/server.py`, y la UI obliga a elegir entre 5 modos excluyentes leyendo carpetas enteras en la RAM del navegador.

---

## 3. Plan de acción en 5 fases (secuencia optimizada sin retrabajo)

### Fase 1 · Cierre de base, activación de `agy 1.5.31` Ultra 20x y blindaje de entorno GCP *(inmediata)*
- Confirmar el refactor actual ya verificado (`app/turnos.py`, `app/informe.py`, prompts generalizados en `app/motor.py` y `app/verificacion.py`, `app/verificar_arne.py` 30/30 OK).
- Corregir el sondeo local de readiness en `runner/python/ejecutar.py` con `ProxyHandler({})` y ajustar el timeout por suite en `app/ejecutar_pruebas.py` para dejar **14/14 suites en verde**.
- Actualizar `inventario/google.json` a **`agy 1.5.31`** habilitando los perfiles verificados de **Google AI Ultra 20x** (`Gemini 4 Neon`, `Carbon`, `Helium`, `Hydrogen` y `Claude Sonnet/Opus 5.5` con sus familias respectivas para revisión independiente).
- Ampliar el filtro `entorno_modelo` para purgar variables y sesiones de Google Cloud (`GOOGLE_*`, `GCLOUD_*`, `CLOUDSDK_*`, `GEMINI_API_KEY`, redirigiendo `CLOUDSDK_CONFIG` a un directorio temporal vacío en cada invocación de CLI).

### Fase 2 · Persistencia en Cloud SQL (`pgvector`), GCS + Drive 30 TB, contrato de eventos y cola durable
- **Aprovisionamiento seguro en `or27-lab-2026` (`us-central1`):**
  - Habilitar APIs base (`sqladmin`, `run`, `artifactregistry`, `cloudbuild`, `storage`, `aiplatform`, `speech`, `drive`) y crear Service Accounts separadas de privilegio mínimo (plano de control OR27 vs. ejecución de contenedores sin permisos sobre GCP). Credencial local cifrada con DPAPI fuera de OneDrive.
  - Aprovisionar **Cloud SQL for PostgreSQL + `pgvector`** conectado vía **Cloud SQL Python Connector (IAM Auth)** y bucket privado en **Google Cloud Storage (`gs://`)** con ciclo de vida automático, más integración opcional con **Google Drive API (30 TB)** para respaldos comprimidos diarios y archivo histórico.
- **Esquema SQL endurecido y embeddings en nube:**
  - Actualizar `app/almacen/schema_postgres.sql`: FTS híbrido `'simple'` (código/símbolos/rutas) + `'spanish'` (prosa), columnas vectoriales `vector(768)` para **`gemini-embedding-001`** (con caché en `memoria.consultas` y Batch API para indexación masiva, retirando el pico de RAM local de ONNX), y rol SQL de runtime donde `event_log` y `captures` sean estrictamente *append-only* (`INSERT, SELECT`, sin `UPDATE` ni `DELETE`).
  - Implementar `app/almacen/` con `psycopg_pool`, reconexión automática y *spool* local breve ante cortes de red.
- **Contrato único `OR27Event` (estilo AG-UI), bus local y cola durable:**
  - Definir el esquema tipado de eventos (`seq` monótono, `trace_id`, `parent_event_id`, ciclo de vida, pasos, sub-estados de sandbox GCP/Colab, chunks de consola, `STATE_DELTA`, gates y costes).
  - Implementar **fan-out local en memoria (`asyncio.Queue`)** (latencia 0 ms hacia UI) con persistencia agrupada (batching de logs cada 500 ms / 4 KB; inmediata en cambios de estado/gates) hacia `event_log`.
  - Crear tabla **`jobs`** con `lease_until`, *heartbeat*, reintentos con *backoff*, **cancelación real** y manifiesto completo por llamada para replay por registro (con degradación limpia ante parámetros obsoletos como `temperature`).

### Fase 3 · Ejecución 100 % Google Multi-Runtime (CPU + GPU NVIDIA), doble canal de artefactos y compuertas `G0 → G1 → G2`
- **Doble canal de artefactos y evolución de `app/contratos.py`:**
  - *Canal Agente (código, scripts, configs, Markdown):* soportar planes DAG amplios, ediciones/parches verificados y múltiples pasos ordenados sobre una misma ruta.
  - *Canal Sandbox (`/input` ↔ `/output` en GCS + archivado en Drive 30 TB):* admitir adjuntos generales (`.pdf`, `.xlsx`, `.csv`, `.zip`, imágenes, audio, video, repositorios) montados/descargados en solo lectura en `/input`, y recolectar cualquier artefacto producido en `/output` directo a **GCS** con validación de SHA-256, MIME y cuotas (sin pasar binarios por el JSON del LLM).
- **`ExecutionBackend` en Google (3 carriles automáticos, retiro de Docker local, WASI y Azure ACI):**
  1. *Carril rápido con estado (`Vertex AI Agent Engine Sandbox`):* ejecución Python stateful inmediata para cálculos, exploración tabular y verificaciones cortas.
  2. *Carril contenedores generales (`Cloud Run Jobs` + `Artifact Registry` + `Cloud Build`):* imágenes multi-runtime por digest inmutable (Python 3.13 + ciencia de datos/Office/PDF, Node.js/TypeScript, Shell/FFmpeg/Pandoc/SQL), caché de dependencias en GCS indexada por hash del lockfile, ejecución paralela por `job_id`, VPC/egress restringido por defecto y perfil opcional con **GPU NVIDIA L4 (24 GB VRAM)** serverless por segundo.
  3. *Carril GPU pesada / ML (`Google Colab MCP` `colaboratory.googleapis.com/mcp`):* asignación programática de runtimes **NVIDIA T4/L4/A100 o TPU** consumiendo las CCUs mensuales de Ultra 20x para entrenamientos, cargas CUDA pesadas o procesamiento largo en segundo plano.
- **Capacidades multimodales nativas vía `google-genai`:** migrar generación de imagen/video a **Imagen 3/4 / Veo** y transcripción/análisis de audio a **Chirp 2/3 / Gemini Audio** (conservando FFmpeg en Cloud Run cuando se requiera edición física de medios).
- **Streaming real desde las fuentes y endurecimiento de adaptadores:**
  - Integrar **`google-antigravity` SDK** / `agy --output-format stream-json` y lectura incremental `Popen` en CLIs secundarios hacia el bus `OR27Event`, con terminación inmediata del árbol de procesos (`taskkill /T /F`) y cancelación de ejecuciones Cloud Run / Colab al cancelar.
  - Hacer *tail* incremental de **Cloud Logging** cada 2 s mientras corre un Cloud Run Job.
  - Incorporar *zero-tool canary* en `inventario/comprobar.py` y bloquear paso de prompts sensibles por línea de comandos.
- **Compuertas deterministas `G0 → G1 → G2` y verificadores universales con veto:**
  - **G0 (pre-LLM):** validación de completitud, tamaños, cuotas y PII/privacidad básica; abstención temprana si faltan datos obligatorios.
  - **G1 (post-plan):** validación de `RuntimeSpec` y DAG con asignación de privilegio mínimo antes de leer datos externos y errores estructurados legibles por máquina.
  - **G2 (compuerta de evidencia e inspectores de artefactos):** separación estricta *propuesto vs. ejecutado*; extender `app/verificacion.py` para ejecutar en Cloud Run / Vertex Sandbox tanto suites de código (Python/Node/SQL/Shell) como **inspectores deterministas de artefactos en `/output`** (`.xlsx` sin errores de fórmula, `.pdf` con páginas/texto válidos, esquemas `.csv`/`.json`, dimensiones `.png`/`.mp4`, ausencia de placeholders), sin exponer jamás el código del verificador independiente al modelo corrector.

### Fase 4 · UI/UX moderna con componedor universal y streaming en tiempo real (AG-UI + SSE)
- **Seguridad HTTP local y streaming SSE:**
  - Proteger mutaciones y streams en `app/server.py` con token anti-CSRF de sesión local (`X-OR27-Token`) y validación `Sec-Fetch-Site: same-origin`.
  - Exponer `GET /api/tareas/{id}/stream` (SSE) conectado al bus en memoria + replay desde Cloud SQL vía `Last-Event-ID` (*subscribe-before-replay*).
- **Componedor universal (fin de los 5 modos rígidos):**
  - Unificar la entrada en `app/index.html` y `app/ui.js` en una sola caja moderna con *drag & drop* y subida `multipart/form-data` en streaming directo a staging/GCS (código, `.zip`, `.pdf`, `.xlsx`, `.csv`, imágenes, audio, video), donde OR27 selecciona automáticamente el carril de ejecución (Vertex Sandbox, Cloud Run CPU/L4, Colab GPU o multimodal `google-genai`) con overrides avanzados opcionales.
- **Workspace de ejecución en vivo:**
  - **Barra de progreso y estado Cloud en tiempo real:** etapa exacta (*encolado → asignando sandbox/Cloud Run/Colab GPU → instalando deps → ejecutando → verificando artefactos → guardando en GCS/Drive → limpio*), temporizador en vivo y botón **Cancelar** (*kill-switch* real).
  - **Consola unificada con pestañas:** `Timeline` (árbol de pasos y pensamientos), `Logs Cloud` (stream en vivo de Cloud Run / Vertex / Colab), `Archivos, Artefactos y Diffs` (comparador entre rondas/turnos + vista previa/descarga desde GCS y botón *"Guardar en mi Google Drive 30 TB / Abrir como Google Sheet o Doc"*) y `Pruebas y Verificación`.
  - **Telemetría fija y supervisión selectiva (*gates vs. señales*):** modelo activo, cuota Ultra 20x restante (`agy usage`), consumo estimado de créditos GCP/CCUs Colab, incertidumbre/acuerdo de revisión, diferenciando señales informativas de tarjetas inline bloqueantes de aprobación humana (solo en acciones irreversibles, egress de red externo o alto consumo de GPU).

### Fase 5 · Orquestación autónoma general, políticas y observabilidad
- Sustituir el límite de 1 ronda en `app/motor.py` por un **bucle agéntico acotado por presupuesto** (iteraciones, tiempo, créditos GCP y CCUs Colab) con **detección determinista de bucles y no-convergencia** (hashes repetidos de error/estado y firmas repetidas de acciones).
- Añadir un **verificador de respuesta final** que contraste lo que el agente afirma haber hecho contra el `event_log` y los artefactos reales verificados por SHA-256 en GCS antes de cerrar la tarea.
- Tratar **`INCIERTO` / *abstenido*** como salida legítima de primera clase con motivo estructurado; ignorar la confianza autodeclarada del modelo y, en decisiones frontera o de alto impacto, ejecutar **2–3 evaluaciones de familias distintas** (p. ej. **Gemini 4 Carbon** vs. **Claude Opus 5.5**, ambos dentro de Ultra 20x) midiendo su desacuerdo (entropía **H**) para escalar a regla o humano cuando `H` sea alto.
- Desacoplar flujos específicos (`informe.json`, `audio`, `imagen/video`, `web`, `datos/GPU`) como **estrategias/plugins** fuera del núcleo, manteniendo la topología **planificador → ejecutor → verificador independiente**.
- Instrumentar **política de capacidades por tarea** (*egress allowlist*, cuotas de disco/tiempo/GPU) y trazas **OpenTelemetry GenAI** exportables a Cloud Trace / BigQuery con panel de salud (tasas de éxito, latencia, cuotas Ultra y saldo de créditos GCP).

---

## 4. GitHub, CI/CD y evaluación de confiabilidad (`armando-sanchez-robles/or27`)

- **Flujo de versionamiento:** ramas/commits y PRs por fase o hito hacia `main`, con *tags* semánticos (`v4.1.0`, `v5.0.0`, etc.) al cerrar cada fase.
- **GitHub Actions (CI offline e inyección de fallas):** en cada push y PR, ejecutar las suites offline (`app.ejecutar_pruebas`), pruebas de caos/fallas inyectadas simuladas en `Selector`, bus SSE y runners (timeouts, `429`, corte de red Cloud SQL, JSON parcial, cambio de esquema), validación de UI (`node --check app/ui.js`), linting (`ruff`) y controles de seguridad (secret scanning y Dependabot).
- **GitHub → Google Artifact Registry (CD de runners):** compilar y publicar por digest inmutable en **Artifact Registry (`or27-lab-2026`)** las imágenes multi-runtime de `runner/` cuando cambien, autenticando mediante **Workload Identity Federation (OIDC)** sin guardar llaves JSON en GitHub.
- **Evaluación periódica de confiabilidad (opt-in):** etiquetar fallas con la taxonomía **MAST**, medir **`pass^k`** (k=3–5, aprovechando cuota Ultra 20x y Gemini Batch API al -50 %) por estado final verificable además de `pass@1`, coste/latencia, tasa de falsos positivos de `G0–G2` y regresión ante cambios de versión de modelo/CLI.

---

## 5. Alcance deliberado: qué descartamos explícitamente y por qué

Con base en `investigaciones/agentes-ia-confiables-produccion.md`, `investigaciones/inteligencia-artificial-deterministica.md`, la auditoría del código y el *discovery* de Google:

1. **Docker local, WASI local y doble nube permanente con Azure:** Docker/WASI local quedan descartados; los módulos de Azure se conservan temporalmente solo para referencia/migración de respaldo hasta activar Cloud SQL + Cloud Run en Fase 2–3, evitando pagar infraestructura duplicada fuera de los créditos incluidos en Google AI Ultra.
2. **Usar Google Drive (30 TB) como base de datos o sistema de archivos en caliente de contenedores:** Drive API tiene latencia y límites de rate-limit propios de almacenamiento documental; se usa **Cloud SQL + GCS** para operación en caliente y **Google Drive 30 TB** para archivo histórico, respaldos y entregables de usuario.
3. **Inferencia determinista bit a bit autoalojada** (*batch invariance*, *CoRun*, *TBIK*, FP32): inviable sobre modelos frontier alojados; la reproducibilidad y auditoría se garantizan mediante *event sourcing* inmutable y replay por registro.
4. **Guardrails aprendidos (*DreamGuard*, *safety games*), apilamiento de filtros de texto y debate entre pares sin verificador:** degradan utilidad y exactitud; se mantiene **planificador → ejecutor → verificador independiente con veto mecánico (`G0–G2`)** y defensa en infraestructura.
5. **Muestreo masivo (`k=8`) en cada tarea interactiva:** innecesario en operación normal; `k=2–3` se aplica selectivamente en decisiones frontera (aprovechando Gemini 4 + Claude 5.5 en Ultra 20x) y `pass^k` en evaluaciones periódicas.

---

## 6. Iteración 6 · Capacidades Enterprise GenAI en Producción (FinOps, Gobierno de API Keys, Seguridad LLM y SRE)

Documentación de referencia: **[MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md)** (*bitácora viva de decisiones, ADRs e ideas*), [INVESTIGACION_ENTERPRISE_GENAI.md](INVESTIGACION_ENTERPRISE_GENAI.md) y [PLAN_ITERACION_6.md](docs/planes_historicos/PLAN_ITERACION_6.md).

### Capacidades completadas y evidencia para entrevistas de AI Solutions Architect
- **6.1.1 · Catálogo Versionado de Precios y Motor FOCUS (`inventario/precios_modelos.json`, `app/finops.py`, `app/verificar_finops.py`):** elimina cualquier tarifa fija en código, versiona precios por modelo/tramo de contexto/caché/región con fecha y fuente oficial de Google Cloud, y calcula en paralelo `api_equivalente_usd` (*ListCost*), `gcp_bruto_usd` (*BilledCost*), `desembolso_neto_usd` (*EffectiveCost*) y `ahorro_ultra_usd` sin restringir el aprovechamiento de Google AI Ultra 20x.
- **6.1.2 · Extracción de Tokens en Tiempo Real, `cost_ledger` Append-Only, SSE `COST_UPDATED` y OTel GenAI (`app/selector.py`, `app/multimodal_gcp.py`, `app/gcp_ejecucion.py`, `app/observabilidad.py`):** captura uso exacto de tokens/caché/razonamiento y vCPU-s de Cloud Run en cada paso de agente, lo asienta en `orquestador.cost_ledger` (`INSERT, SELECT`), emite eventos en vivo `COST_UPDATED` y publica spans/histogramas `gen_ai.usage.*` y `gen_ai.client.token.usage`.
- **6.1.3 · Presupuestos Multinivel en Simulación Paralela y Enforcement Activo (`app/finops.py`, `app/selector.py`, `app/motor.py`):** controla gasto equivalente por tarea, día/tenant y mes; mantiene `simulacion_paralela` por defecto (0 bloqueo sobre Ultra 20x, con señales `FINOPS_SIM_*`) y permite activar `aplicacion_activa` para degradar automáticamente a modelos económicos al 80 % respetando independencia multi-familia del revisor y cortar síncronamente al 100 % antes de invocar al proveedor.
- **6.1.4 · BigQuery `or27_finops` (FOCUS 1.1) y Conciliador Contable (`app/gcp_provision.py`, `app/finops_conciliacion.py`, `GET /api/finops/conciliacion`):** aprovisiona el dataset regional `or27_finops` y la vista `v_focus_1_1` en BigQuery (`us-central1`, \$0/mes *Always Free*), conciliando el `cost_ledger` de OR27 contra Cloud Billing Export con filtros de partición obligatorios y tope `maximumBytesBilled` de 50 MiB.
- **6.1.5 · Vista UI FinOps en Vivo y Exportador Showback/Chargeback FOCUS (`app/index.html`, `app/ui.js`, `app/style.css`, `GET /api/finops/resumen`, `GET /api/finops/showback`, `POST /api/finops/modo`):** expone en la interfaz el gasto equivalente de hoy/mes, ahorro Ultra 20x, economía unitaria por tarea aprobada, barras de presupuesto restante, desglose por tarea/modelo/rol/proyecto, interruptor `Simulación paralela` vs. `Enforcement activo` y exportación CSV/JSON compatible con FOCUS 1.1.
- **6.2.1 · Google Cloud Secret Manager con Caché TTL y Rotación (`app/secretos_gcp.py`, `app/gcp_provision.py`, `app/verificar_gobierno_claves.py`):** gestiona `or27-vk-hmac-pepper` en Secret Manager con IAM por recurso, caché TTL de 15 min, invalidación automática ante `401/403` y deshabilitación de versiones excedentes (\$0/mes en capa *Always Free*).
- **6.2.2 · Broker de Virtual API Keys Multi-Tenant e Inspector GCP API Keys v2 (`app/gobierno_claves.py`, `app/selector.py`, `app/server.py`):** almacena únicamente `key_prefix` + `HMAC-SHA256` con pepper de Secret Manager, aplica lista blanca de modelos por llave, presupuestos por `tenant_id`, rotación dual con ventana de gracia sin caída y auditoría de restricciones en `apikeys.googleapis.com`.
- **6.2.3 · Service Accounts por Componente e Impersonation Efímera (`app/seguridad_gcp.py`, `app/gcp_provision.py`, `app/multimodal_gcp.py`):** segrega `or27-sa-orchestrator`, `or27-sa-ai-caller`, `or27-sa-sandbox-admin` y `or27-runner-exec` (0 IAM), emitiendo tokens efímeros vía `iamcredentials.googleapis.com` (TTL $\le 60\text{ min}$) sin crear nuevas llaves JSON estáticas.
- **6.2.4 · Bitácora Forense `credential_audit_log` y Correlación con Cloud Audit Logs (`app/gobierno_claves.py`, `GET /api/gobierno/auditoria`):** audita en modo *append-only* quién usó, rotó o falló autenticación con cada `key_prefix` (0 secretos almacenados) y cruza entradas reales `ProtoPayload` de Cloud Audit Logs sobre Secret Manager e IAM (\$0/mes en Cloud Logging Free Tier).
- **6.3.1 + 6.3.2 · Rate Limiting RPM/TPM Multi-Tenant, Exponential Backoff + Full Jitter y Circuit Breakers Compartidos (`app/resiliencia.py`, `app/selector.py`, `app/server.py`, `app/verificar_resiliencia.py`):** controla RPM/TPM/concurrencia por tenant con cabeceras estándar `HTTP 429` (`Retry-After`, `X-RateLimit-*`) y salta instantáneamente proveedores degradados mediante circuitos `CLOSED → OPEN → HALF_OPEN` expuestos en `/api/salud`.
- **6.3.3 + 6.3.4 · Escudo Anti-Injection Indirecta, Redacción PII Bidireccional (L1 + Cloud DLP) y RBAC Agéntico (`app/seguridad_llm.py`, `app/compuertas.py`, `app/eventos.py`, `app/verificar_seguridad_llm.py`):** envuelve datos no confiables con `nonce` criptográfico, bloquea exfiltración Markdown y falsificación de `APROBADO`, integra adaptadores REST a **Model Armor** y **Cloud Sensitive Data Protection (DLP)** con presupuesto máximo mensual de bytes, y hace cumplir permisos RBAC por rol de agente.
- **6.4.1 + 6.4.2 + 6.4.3 · Cloud Trace/Monitoring, SLOs, Prompt Registry + Eval Gate, Cadena Hash `event_log`, Residencia Regional, HITL Durable y VPC-SC (`app/observabilidad.py`, `inventario/prompts.json`, `app/prompts_registro.py`, `evaluacion/eval_gate.py`, `app/cumplimiento.py`, `infra/vpc_sc_referencia.yaml`, `app/verificar_sre_compliance.py`):** exporta spans/métricas a GCP, calcula Error Budget y Burn Rate en `/api/salud`, bloquea regresiones de prompts en CI, verifica integridad criptográfica SHA-256 en `/api/tareas/{id}/integridad-auditoria`, aplica residencia `us-central1` + expiración GCS (`staging/` 1d, `previews/` 7d) y pausa tareas de alto impacto en `esperando_aprobacion`.

---

## 7. Iteración 7 · Federación Multi-Nube de 10 Familias Frontera sobre 9 Suscripciones, Compuertas DevSecOps/UI/G2+, Perfiles MCP Zero-Bloat y Batch -50 % (OR27 v4.4)

Documentación de referencia: **[PLAN_ITERACION_7.md](docs/planes_historicos/PLAN_ITERACION_7.md)** y **[MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md)** (`ADR-015`).

### Capacidades completadas y verificadas (`25/25` suites offline en verde)
- **7.1.1 · Adaptadores Resilientes SemVer `>=` para los 9 CLIs Activos, `kimi acp`, `structured_output`, Listas Blancas Planas y Aislamiento Efímero (`app/proveedores.py`, `app/cli_principales.py`, `app/cli_adicionales.py`, `app/minimax_multimodal.py`, `inventario/*.json`):** activa los 9 CLIs (`agy`, `claude`, `codex`, `kimi`, `qwen`, `opencode`, `mmx`, `grok`, `vibe`), migra Kimi `2.10.0+` a JSON-RPC `kimi acp` por `stdin`, elimina el fallo `rc=55` en Qwen `4 Max`, bloquea cobros accidentales Pay-as-You-Go (`zai/*`, 3P Grok, `MiniMax-M4-Highspeed`), aísla `GROK_CLAUDE_*_ENABLED=0` (`1.34 s` API), extrae `step_finish.tokens` en OpenCode y `export.json` en Mistral Vibe, y opera `mmx` determinísticamente con `MMX_CONFIG_DIR` efímero desde Secret Manager.
- **7.1.2 · Arbitraje Determinista de 10 Familias (`ADR-015`), Triple Redundancia Intercontinental, Estudio Multimodal `H3`, `3D Web` y `.agents/skills/` (`app/selector.py`, `app/estrategias.py`, `app/especiales.py`, `app/motor.py`, `.agents/skills/`):** aísla enfriamientos por `suscripcion_id`, prioriza cuotas sin tope de 5 horas en volumen diario reservando `Fable 5.2` / `Astra` a Ronda $\ge 2$ o entropía $H > 0.90$, establece triple failover `Asia/Global ↔ EE. UU. ↔ Europa` para `GLM` y `DeepSeek`, añade `estudio_multimedia_h3` (`modo_flujo="multimedia"` pre-planificador → `mmx` → `G2-Media`) y `web_3d_interactiva` (`Kimi K3.1`), y unifica `.agents/skills/` para los 7 CLIs de código.
- **7.1.3 · Catálogo FinOps v2026.12.2 para las 10 Familias, 9 Suscripciones Planas (`$0.00` Neto), `mmx quota show` y Topes de Bolsas API (`inventario/precios_modelos.json`, `app/finops.py`):** asegura `desembolso_neto_usd = 0.0` en las 9 suscripciones planas (incluso si el CLI reporta `total_cost_usd` estimado), contabiliza `cached_input_tokens` y descuento Batch `-50 %`, monitorea cuota real MiniMax y aplica guardas preventivas desde JSON (`$95` Anthropic, `$190` OpenAI, `$25` Mistral Vibe API).
- **7.2.1 · Compuerta `G2-Sec`: SAST Determinista OWASP Top 10 y Auditoría OpenAPI 42Crunch (`app/verificacion_seguridad_codigo.py`, `app/motor.py`):** veto *fail-fast* pre-juez LLM en `dictaminar()` sobre vulnerabilidades AST Python, XSS DOM JS/HTML, contratos OpenAPI inseguros y `semgrep --json` opcional local.
- **7.2.2 · Compuerta `G2-UI`: Verificación E2E Anti-SSRF, Accesibilidad DOM y Salud `<canvas>`/WebGL 3D (`app/verificacion_ui_preview.py`, `POST /api/tareas/{id}/verificar-ui`):** inspección estrictamente confinada a `http://127.0.0.1:8765/preview/{id}/` validando estructura semántica, formularios y renderizado WebGL/`Three.js`.
- **7.2.3 · Compuerta `G2+ Quadruple Code Review`: Auditoría Multi-Laboratorio con Quórum y Redacción L1 (`app/auditoria_cloud_codigo.py`, `.grok/BUGBOT.md`, `POST /api/tareas/{id}/auditoria-profunda`):** ejecución paralela *opt-in* al cierre (`claude ultrareview`, `codex review`, `qwen review`, `grok security-auditor`) sobre *worktree* temporal sanitizado L1 con deduplicación inter-familia y `quorum >= 2/4`.
- **7.3.1 + 7.3.2 + 7.3.3 · Perfiles MCP Zero-Bloat (`P0/P1/P3`), Cascada `Mistral OCR 4.1`, `googleapis/mcp-toolbox` Read-Only y UI 10 Familias / 9 Suscripciones (`app/perfiles_mcp.py`, `app/mistral_ocr.py`, `infra/mcp_toolbox_or27_readonly.yaml`, `app/index.html`, `app/ui.js`, `app/style.css`):** monta solo los conectores necesarios por intención en los 7 CLIs de código (bloqueando `P1` si `contiene_sensibles=True`), cascada PDF `markitdown → Mistral OCR 4.1 (tope 1,000 págs/mes) → Anthropic Citations`, manifiesto `SELECT`-only por IAM (`<= 50 MiB` BQ) y controles completos en `#nueva` y `#finops`.
- **7.4.1 + 7.4.2 + 7.4.3 · Perfil Ejecutivo `P2` con HITL Durable, Virtual Key `Kimi Claw`, Puentes HTTPS `Citations`/`Responses` y Motor Nocturno Batch `-50 %` (`app/conectores_ejecutivos.py`, `app/gobierno_claves.py`, `app/anthropic_api.py`, `app/openai_api.py`, `evaluacion/batch_federacion.py`, `app/verificar_federacion_frontera.py`):** protege entradas Gmail/Calendar/Drive/Docs con PII L1 + sobre `nonce`, exige pausa `esperando_aprobacion` en escrituras, emite llaves `or27_vk_*` `external_claw_trigger` sin credenciales GCP, garantiza `DELETE /v1/files/{id}` en `finally:` (bloqueando `Vector Stores > 1 GiB`) y construye lotes nocturnos JSONL/Message Batches al `-50 %` bajo los topes preventivos de `$95` y `$190`.

---

## 8. Extensión v4.5 · Integración Integral Costo-\$0 de Kaggle con Frontera Zero-Trust `NO-LINK` (`ADR-016` · `26/26` suites offline en verde)

- **Gobierno Zero-Trust y Custodia DPAPI (`app/kaggle_integracion.py`, `app/seguridad_llm.py`, `app/compuertas.py`, `app/seguridad_azure.py`):** almacena `KGAT_*` cifrado en `%LOCALAPPDATA%\OR27\seguridad\kaggle-token.dpapi` (0 versiones consumidas en GCP Secret Manager, proyección efímera UTF-8 sin BOM), redacta tokens `KGAT_*` en `G0`/DLP L1, purga `KAGGLE_*` en `entorno_modelo()`, prohíbe OAuth vinculado GCP/GitHub (`NO-LINK`), fuerza `is_private=True` y bloquea salida a Kaggle ante PII o `strict_region_residency`.
- **4 capacidades gratuitas activadas (+ \$100/mes en `Kaggle AI Models` = \$500 USD/mes total en créditos):**
  1. **Kaggle Official Remote MCP (`https://www.kaggle.com/mcp`)** como 5ta intención especialista (`ciencia_datos_y_datasets`) en Perfil `P1` (`app/perfiles_mcp.py`).
  2. **Carriles Batch Headless `kaggle_gpu` (`2× NVIDIA T4 = 32 GB`, `30 h/sem`) y `kaggle_tpu` (`TPU v5e-8`, `20 h/sem`) + `429.5 GB` Privados** en `app/gcp_ejecucion.py` y `#nueva`.
  3. **Ingesta Gobernada de Datasets Reales → GCS `staging/` (`POST /api/kaggle/datasets/staging`)** con inspección anti-*zip-bomb*, SHA-256 y Signed URLs V4 de solo lectura para `or27-polyglot-runner`.
  4. **Puente `Kaggle Benchmarks` (`evaluacion/kaggle_benchmarks_bridge.py` + `.agents/skills/or27-kaggle-benchmarks/SKILL.md`)** reservando los `\$10/día · \$100/mes` de `MODEL_PROXY` exclusivamente a `evaluacion_benchmark` (`@kbench.task`, guardas `\$9.50/día` y `\$95/mes` en `inventario/precios_modelos.json` `v2026.12.3`), validado por `app/verificar_kaggle.py`.
