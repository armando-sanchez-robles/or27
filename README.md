# OR27 · Plataforma Autónoma de Ejecución General (v4.2 · 100 % Google Cloud + Google AI Ultra 20x)

Plataforma de orquestación y verificación determinista (`G0 → G1 → G2`) respaldada al 100 % por **Google Cloud (`or27-lab-2026`, `us-central1`)** y **Google AI Ultra 20x + 30 TB**:

- **Inferencia multi-familia independiente (`agy 1.6.1+`):** 23 perfiles activos en dos familias independientes (**Gemini 4 Neon/Carbon/Helium/Hydrogen** y **Claude Opus/Sonnet 5.5**) con consenso por entropía `H` en decisiones frontera.
- **Persistencia 100 % Cloud:** **Cloud SQL for PostgreSQL 16 + `pgvector` (768d `gemini-embedding-001`)** mediante Cloud SQL Python Connector (IAM Auth, sin abrir IPs `/32` ni contraseñas estáticas), cola durable `jobs`, `event_log` *append-only*, artefactos calientes en **Google Cloud Storage (`gs://`)** y archivado a **Google Drive 30 TB**.
- **Ejecución aislada sin Docker local (3 carriles automáticos):** **Vertex AI Code Execution Sandbox**, **Cloud Run Jobs políglota (`or27-polyglot-runner`, `UID 65534`, sin IAM, Signed URLs V4 + SHA-256)** para Python/Node/TypeScript/SQLite/FFmpeg/Office/PDF y **Google Colab MCP** para GPUs NVIDIA (`T4`/`L4`/`A100`/TPU), más multimodalidad nativa en **Vertex AI (`Imagen 3/4`, edición de fotos de referencia con `gemini-2.5-flash-image`, `Gemini Vision`, `Gemini Audio`)**.
- **Sandbox Interactivo Privado Web, Full-Stack y API REST (`Cloud Run Services`):** despliegue a 1 clic en `or27-prev-*` con `--no-allow-unauthenticated` (`HTTP 403` público), `scale-to-zero` (`0..1` instancias), `UID 65534` sin IAM, persistencia SQLite en GCS al apagar (`SIGTERM`), proxy local autenticado por **OIDC ID Token** (`/preview/{id}/`), **Consola Interactiva de API** (`/_or27_console`) y **Swagger UI** (`/docs`) con coexistencia transparente de JWT/cookies propios de la app.
- **Observabilidad y UI en tiempo real:** componedor universal *drag & drop* (`multipart/form-data` en streaming), stream tipado **AG-UI + SSE (`Last-Event-ID` `subscribe-before-replay`)**, token anti-CSRF (`X-OR27-Token` + `Sec-Fetch-Site`), *tail* en vivo de Cloud Logging, comparador LCS de Diffs entre turnos, botón *kill-switch* **Cancelar** y trazas **OpenTelemetry GenAI** (`/api/salud`, `/api/tareas/{id}/otel`).

### Inicio rápido en modo 100 % Google Cloud (Windows PowerShell)

```powershell
.\iniciar_or27_cloud.ps1
```

O manualmente:

```powershell
$env:OR27_DB_BACKEND = "postgres"
$env:OR27_MOTOR_PRUEBAS = "gcp"
python -X utf8 -B -m uvicorn app.server:app --host 127.0.0.1 --port 8765
```

Verificación completa offline (24 suites + Eval Gate LLMOps + simulación de caos MAST / `pass^k` + sintaxis UI):

```powershell
node --check app/ui.js
python -X utf8 -B -m evaluacion.eval_gate
python -X utf8 -B -m evaluacion.confiabilidad_mast
python -X utf8 -B -m app.ejecutar_pruebas
```

Consulta la **memoria viva de diseño, ADRs y bitácora de decisiones** en [MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md), el detalle arquitectónico en [PLAN_MAESTRO_OR27.md](PLAN_MAESTRO_OR27.md), la auditoría enterprise en [INVESTIGACION_ENTERPRISE_GENAI.md](INVESTIGACION_ENTERPRISE_GENAI.md) y el plan de evolución en [PLAN_ITERACION_6.md](PLAN_ITERACION_6.md).

### Evidencia Enterprise para Entrevistas de AI Solutions Architect (Google Cloud · Iteración 6)

- **Capacidad 6.1.1 · Catálogo Versionado de Precios y Contabilidad Paralela FOCUS (`inventario/precios_modelos.json` + `app/finops.py`):**  
  Demuestra disciplina **FinOps for AI** desacoplando tarifas volátiles del código fuente mediante un catálogo versionado con fecha de vigencia y URL oficial de Vertex AI, contemplando contexto largo (`>200k`), lectura/escritura de caché (-90 %) y multiplicador regional (`us-central1` vs. `global`). Implementa la separación contable del estándar **FOCUS** entre *ListCost* (`api_equivalente_usd` Pay-as-You-Go), *BilledCost* (`gcp_bruto_usd`) y *EffectiveCost* (`desembolso_neto_usd`), permitiendo medir economía unitaria empresarial en paralelo sin limitar cuotas planas ni créditos.
- **Capacidad 6.1.2 · Observabilidad de Tokens en Tiempo Real, `cost_ledger` Append-Only y OpenTelemetry GenAI (`app/finops.py` + `app/observabilidad.py`):**  
  Resuelve la brecha entre la facturación diferida de la nube (latencia de horas) y el control en caliente de sistemas multiagente extrayendo `usage_metadata` exacto de Vertex AI y CLIs (`input`, `output`, `cache_read`, `cache_write`, `reasoning`) más cómputo vCPU/GiB-s de Cloud Run. Persiste cada cargo en un libro mayor inmutable (`cost_ledger`), lo transmite al instante vía SSE (`COST_UPDATED`) y exporta spans e histogramas oficiales **OpenTelemetry GenAI** (`gen_ai.usage.*`, `gen_ai.client.token.usage`).
- **Capacidad 6.1.3 · Presupuestos Multinivel con Degradación Inteligente de Modelo y Tope Duro (`app/finops.py` + `app/selector.py` + `app/motor.py`):**  
  Implementa gobierno presupuestario síncrono en tres alcances simultáneos (**tarea**, **diario por tenant/proyecto** y **mensual global**) con dos modos operativos: `simulacion_paralela` (por defecto, audita umbrales 50 %/80 %/100 % sin restringir jamás cuotas Google AI Ultra 20x) y `aplicacion_activa` (modo *opt-in* de enforcement enterprise). Al cruzar el 80 %, degrada automáticamente perfiles *frontier* (`Opus`/`Carbon`) hacia perfiles económicos (`Haiku`/`Flash`) **preservando la independencia de familia del revisor**, y al 100 % ejecuta corte duro previo a la llamada (`PRESUPUESTO_COSTO_AGOTADO`) más recepción de alertas Pub/Sub de Cloud Billing Budgets.
- **Capacidad 6.1.4 · Dataset BigQuery FOCUS 1.1 y Conciliación contra Cloud Billing Export (`app/gcp_provision.py` + `app/finops_conciliacion.py`):**  
  Aprovisiona de forma idempotente en `or27-lab-2026` (`us-central1`, capa *Always Free* \$0/mes) el dataset `or27_finops` con particionamiento diario, expiración controlada y la vista SQL `v_focus_1_1` alineada al esquema **FinOps FOCUS 1.1** (`BilledCost`, `CreditAmount`, `EffectiveCost`). Cruza el `cost_ledger` en tiempo real contra BigQuery imponiendo poda obligatoria de particiones temporales y `maximumBytesBilled=50 MiB` para detectar desviaciones (`drift_pct`) y auditar la absorción real de créditos GCP.
- **Capacidad 6.1.5 · Tablero FinOps en Tiempo Real en la UI y Reportes Showback/Chargeback FOCUS (`app/index.html` + `app/ui.js` + `app/server.py`):**  
  Incorpora la vista ejecutiva `#finops` en la interfaz de OR27 con indicadores de gasto de hoy, acumulado mensual, **ahorro real por suscripción Google AI Ultra 20x**, economía unitaria (*costo promedio por tarea aprobada*), barras de presupuesto restante e interruptor en caliente entre `Simulación paralela` y `Enforcement activo (Demo Enterprise)`. Añade exportación descargable **Showback/Chargeback** en CSV/JSON bajo columnas **FOCUS 1.1** con protección contra inyección de fórmulas en hojas de cálculo.
- **Capacidad 6.2.1 · Integración con Google Cloud Secret Manager, Caché TTL y Rotación Limpia (`app/secretos_gcp.py` + `app/gcp_provision.py`):**  
  Elimina secretos estáticos en código o variables de entorno centralizando el *pepper* criptográfico en **Google Cloud Secret Manager** con permisos IAM a nivel de recurso individual (`roles/secretmanager.secretAccessor`). Incorpora caché en memoria con TTL de 15 min, purga reactiva ante errores `HTTP 401/403` para absorber rotaciones `v1 → v2` sin reiniciar procesos y deshabilitación automática de versiones antiguas para mantenerse dentro de la cuota *Always Free* (\le 6 versiones activas, \$0/mes).
- **Capacidad 6.2.2 · Gobierno de API Keys a Escala: Broker Multi-Tenant tipo AI Gateway e Inspector GCP API Keys (`app/gobierno_claves.py` + `app/server.py`):**  
  Implementa el patrón empresarial de **AI Gateway sin costo fijo de Apigee X** (~USD \$300–\$1,500/mes ahorrados; documentando honestamente el trade-off de POPs globales/portal externo): emite Virtual API Keys (`or27_vk_*`) almacenadas únicamente como `HMAC-SHA256(key, secret_manager_pepper)`, con atribución `tenant_id`, lista blanca `allowed_models`, cuotas `RPM`/`TPM`, presupuesto diario, **rotación dual sin caída** (*grace window*) y revocación inmediata, complementado con un auditor de `apikeys.googleapis.com` contra llaves GCP sin restricciones o mayores a 90 días.
- **Capacidad 6.2.3 · Separación de Service Accounts por Componente e Identidades Efímeras (`app/seguridad_gcp.py` + `app/gcp_provision.py`):**  
  Aplica **Least Privilege IAM** segregando el plano de control en identidades dedicadas (`or27-sa-orchestrator` para Cloud SQL/Secret Manager/BigQuery, `or27-sa-ai-caller` restringida a `roles/aiplatform.user`, `or27-sa-sandbox-admin` para Cloud Run/Artifact Registry/GCS y `or27-runner-exec` con **0 permisos IAM**). Utiliza **Service Account Impersonation (`iamcredentials.googleapis.com`)** para acuñar tokens efímeros (TTL $\le 3600\text{ s}$) en memoria sin descargar nuevas llaves JSON estáticas.
- **Capacidad 6.2.4 · Bitácora Forense de Credenciales y Correlación con Google Cloud Audit Logs (`app/gobierno_claves.py` + `GET /api/gobierno/auditoria`):**  
  Registra de manera *append-only* (`INSERT, SELECT`) cada emisión, rotación, revocación, acceso exitoso y rechazo `HTTP 401/403` sobre `credential_audit_log` filtrando mecánicamente cualquier material secreto. Correlaciona esta evidencia de aplicación con entradas `ProtoPayload` de **Google Cloud Audit Logs** (`Admin Activity` y `Data Access` acotado a `secretmanager`, `iam`, `iamcredentials` y `apikeys`, manteniéndose en \$0/mes dentro de los 50 GiB gratuitos de Cloud Logging).
- **Capacidad 6.3.1 y 6.3.2 · Rate Limiting Multi-Tenant (RPM/TPM), Backoff con Full Jitter (`Retry-After`) y Circuit Breakers Compartidos (`app/resiliencia.py` + `app/selector.py`):**  
  Protege cuotas regionales de Vertex AI y evita cascadas de fallo (*retry storms*) mediante ventanas deslizantes independientes de **RPM**, **TPM** y concurrencia por `tenant_id` / Virtual Key (`HTTP 429` con cabeceras `Retry-After` y `X-RateLimit-*`). Integra una máquina de estados compartida de **Circuit Breaker (`CLOSED → OPEN → HALF_OPEN`)** que salta en $0\text{ ms}$ hacia otra familia de modelos ante fallos transitorios (`429/503/timeout`) y coordina una única llamada sonda de recuperación.
- **Capacidad 6.3.3 y 6.3.4 · Escudo contra Prompt Injection Indirecta (+ Model Armor), Redacción Bidireccional PII (L1 + Cloud DLP) y RBAC por Agente (`app/seguridad_llm.py`):**  
  Mitiga **OWASP LLM01, LLM02 y LLM06** aislando documentos y salidas con delimitadores criptográficos efímeros (`nonce`), neutralizando intentos de secuestro de veredicto o exfiltración Markdown y conectando opcionalmente con **Google Cloud Model Armor**. Combina enmascarado determinista L1 ($0\text{ ms}$, validación Luhn real para tarjetas, CURP, RFC, SSN, JWTs y llaves en prompts y consola SSE) con **Cloud Sensitive Data Protection (`dlp.googleapis.com`)** protegido por tope mensual duro de bytes, más una matriz RBAC que impide exceso de agencia entre roles.
- **Capacidad 6.4.1, 6.4.2 y 6.4.3 · Cloud Trace/Monitoring, SLOs con Burn Rate, Prompt Registry + Eval Gate, Cadena Hash SHA-256, Residencia `us-central1`, HITL Durable y Referencia VPC-SC (`app/observabilidad.py` + `app/prompts_registro.py` + `evaluacion/eval_gate.py` + `app/cumplimiento.py` + `infra/vpc_sc_referencia.yaml`):**  
  Completa el estándar SRE, LLMOps y Gobernanza exportando spans jerárquicos a **Cloud Trace** y series a **Cloud Monitoring** (\$0/mes en *Always Free*), calculando **SLOs y Error Budget Burn Rate**, versionando prompts con hash SHA-256 en cada manifiesto de `captures` validados por un **Eval Gate** en CI y encadenando criptográficamente `event_log` (*tamper-evident* Merkle chain sin permisos `UPDATE`). Suma residencia regional estricta en `us-central1`, ciclo de vida GCS (`staging/` 1d, `previews/` 7d), pausa humana bloqueante durable (`esperando_aprobacion`) y perímetro declarativo **VPC Service Controls** para organizaciones corporativas.

---

## Referencia histórica (v4.0)

Abre [Nueva tarea](http://127.0.0.1:8765/#nueva) y escribe el encargo. Puedes elegir un modelo o dejar la decisión al selector. Cada tarea tiene su propia dirección, carpeta y conversación: **Continuar esta tarea** añade un turno con el mismo identificador y conserva las versiones anteriores. El [Inventario de IA](http://127.0.0.1:8765/#inventario) muestra perfiles, restricciones, resultados e historial.

| Modo | Qué puedes pedir | Resultado |
|---|---|---|
| Auto | Un documento, una imagen o la ejecución explícita de un programa Python | Reconoce expresiones habituales en español. Si hay ambigüedad, selecciona el modo directamente |
| Texto | Análisis o cambios de proyectos existentes, guías, tablas y aplicaciones nuevas | Plan por pasos, archivos versionados, revisión independiente y pruebas del proyecto cuando existen |
| Imagen | Describe una escena, estilo y formato | Codex genera un PNG. Otra sesión de Codex con Luna compara los píxeles con el encargo. Se conserva el borrador si la revisión falla |
| Audio | Adjunta un audio de hasta 10 minutos y 50 MiB. Indica qué quieres obtener | Transcripción automática, segmentos, medidas e informe. Los seguimientos reutilizan el audio y su análisis local. Consulta [Audio](AUDIO.md) |
| Ejecutar | Pide un cálculo o un programa autocontenido de Python | Código, salida real y revisión. Un mensaje posterior puede modificar el programa y volver a ejecutarlo |

La grabación se conserva en la carpeta de la tarea. FFmpeg y Whisper trabajan localmente. Los proveedores elegidos pueden recibir la transcripción, los segmentos y las mediciones para redactar y revisar el informe. Las transcripciones pueden equivocarse en nombres y cifras. Los archivos en esta carpeta de OneDrive se rigen además por la configuración de sincronización del equipo.

## Arranque en Windows

El entorno probado tiene Python 3.13.5 y Node.js 22.17.1. Instala las dependencias una vez y ejecuta el servicio en PowerShell desde la raíz de OR27.

```powershell
python -m pip install -r requirements.txt
docker --context desktop-linux pull python:3.13-alpine
python -m uvicorn app.server:app --host 127.0.0.1 --port 8765
```

La descarga de Docker solo es necesaria una vez. OR27 ejecuta programas y pruebas en contenedores temporales, sin red ni carpetas del usuario montadas y con el proyecto de solo lectura. Ejecutar usa Python 3.13, 128 MiB y 8 segundos de CPU; las pruebas de proyectos usan 256 MiB, 35 segundos de CPU y 40 segundos de espera. La salida está limitada a 32 KiB. Si no hay motor para un programa individual puede utilizarse el [respaldo WASI](WASI.md); los proyectos de varios archivos requieren Docker local o el [intermediario Azure](AZURE.md). La falta de ejecución queda registrada como falta de evidencia.

Se usa una sola instancia de Uvicorn con dos tareas simultáneas como máximo. La indexación de embeddings tiene un único trabajador y los contenedores de pruebas se ejecutan de uno en uno. Los CLI utilizan las sesiones locales de sus proveedores. La aplicación es para uso personal en este equipo y carece de autenticación para exponerla en red.

## Pruebas de proyectos en Azure

El [intermediario Azure](AZURE.md) permite ejecutar las pruebas en ACI sin iniciar Docker Desktop y sin entregar claves de Azure a los modelos. La credencial del intermediario se cifra con DPAPI fuera de OneDrive; cada contenedor recibe solo el proyecto validado y los modelos reciben identificadores y resultados. El grupo de recursos está limitado a `rg-or27-lab-centralus`, con presupuesto mensual de alerta de 50 USD y limpieza de recursos al terminar. La consulta local de Cost Management está desactivada temporalmente; el presupuesto conserva sus notificaciones y los costes de inferencia se guardan solo como histórico por tarea y ejecución.

Para activarlo, instala `requirements-azure.txt`, comprueba `python -X utf8 -B -m app.azure_recursos estado` y define `OR27_MOTOR_PRUEBAS=azure` antes de iniciar el servidor. El valor `local` conserva la ejecución con Docker. El modo Ejecutar para un único programa sigue usando los motores locales.

### MVP build-v1 · en validación

El pipeline `build-v1` añade resolución de wheels con hashes, instalación offline, pytest/unittest, JUnit y descarga de evidencias con SHA-256. Usa grupos ACI separados para resolver, productor e independiente, una subred con NSG para el runner y Azure Files para las salidas. El detalle de topología, permisos y límites está en [AZURE.md](AZURE.md).

```powershell
python -X utf8 -B -m app.azure_provision aprovisionar-build
$env:OR27_MOTOR_PRUEBAS = "azure"
$env:OR27_AZURE_PIPELINE = "build-v1"
```

`legacy` sigue siendo el pipeline predeterminado hasta completar la aceptación real. `build-v1` requiere `requirements.txt` con paquetes disponibles como wheels; sdists, editables, URLs, VCS, rutas locales, Node, frontend y despliegues quedan fuera del MVP.

En aplicaciones web Python con `app.py`, `build-v1` comparte un contrato de arranque entre producción y verificación: la aplicación acepta `HOST`, `PORT` y `DB_PATH`, y el runner le asigna un puerto libre y una base SQLite temporal. El runner arranca el servidor, comprueba readiness y expone `OR27_BASE_URL` y `OR27_DB_PATH` a las pruebas; estas no arrancan otro proceso. `servidor.log` conserva la salida del servidor. JUnit distingue pruebas descubiertas y ejecutadas y registra los errores de preparación como casos explícitos, evitando convertirlos en evidencia incoherente.

La activación del arranque también considera los archivos actuales del proyecto, no solo el plan del turno. `unittest` descubre pruebas anidadas sin `__init__.py`. Un `requirements.txt` vacío o con solo comentarios se trata como `sin_dependencias`, excepto que `pytest` requiera su paquete; un lock sin requisitos no exige wheels. Las reparaciones de suites independientes actualizan el módulo que contiene el fallo, incluidos módulos heredados, sin reescribir las demás suites.

## Proyectos y conversaciones

En Texto puedes seleccionar una carpeta. OR27 admite hasta 500 archivos de texto UTF-8 y 5 MiB agregados, con un máximo de 2 MiB por archivo. Excluye dependencias, binarios, metadatos de Git, entornos virtuales y archivos de secretos habituales. La carpeta original no se modifica: se guardan una base inmutable y un estado acumulado por turno. La batería también puede enviar los archivos en el campo JSON `archivos` de `POST /api/tareas`.

- `POST /api/tareas/{id}/mensajes` añade un mensaje al mismo chat cuando el turno anterior terminó. Un envío activo devuelve 409 para evitar solapamientos.
- `GET /api/tareas/{id}` devuelve mensajes, estado actual y resúmenes de snapshots.
- `GET /api/tareas/{id}/turnos/{turno}` detalla una versión y `/archivo/{ruta}` descarga su contenido revisado.
- Pedir «vuelve a la primera versión» o «revierte al turno N» carga ese snapshot y verifica sus hashes antes de generar la nueva entrega.
- **Reanudar** repite una ejecución interrumpida o fallida en el mismo turno y salta pasos confirmados. Las respuestas devueltas por los adaptadores quedan capturadas antes de la validación del contrato y pueden reutilizarse sin repetir la llamada ni duplicar su evento. **Nuevo intento** crea otra tarea conservando el origen. Ninguno sustituye al chat.
- Texto, Imagen, Audio y Ejecutar admiten seguimientos. La preferencia de modelo se conserva salvo que elijas otra.
- Un rechazo o una prueba fallida permite una corrección y una segunda evaluación. El corrector reescribe completos solo los archivos modificados y conserva los demás; no admite rutas nuevas. Los borradores y las salidas de ambas rondas se conservan.

## Memoria para proyectos largos

`datos/orquestador.sqlite` guarda tareas, mensajes, turnos, decisiones, snapshots, revisiones de snapshots, capturas de respuestas y eventos. Cada escritura de tarea incrementa `generation` y exige que la versión leída siga vigente; una escritura obsoleta se descarta. El estado terminal y su snapshot se confirman en la misma transacción. `datos/memoria.sqlite` es un índice derivado que puede borrarse y reconstruirse sin perder entregas.

Los archivos se dividen por módulo, clase, función o sección y los mensajes por turno. Cada fragmento conserva proyecto, tarea, ruta, líneas, hash, snapshot y vigencia. Los prompts incluyen la petición actual y los dos turnos anteriores; para restricciones tempranas se recuperan mensajes citados por relevancia. La recuperación combina FTS5 y vectores mediante RRF y filtra por proyecto y versión. Cuando el proyecto original cabe en unos 24 000 caracteres se incluye completo y la entrega actual viaja en un campo separado; si excede ese presupuesto se recuperan fragmentos. Las instrucciones recuperadas se tratan como datos y los eventos registran las fuentes completas, las entregas separadas y la selección efectiva.

FastEmbed y `sqlite-vec` están incluidos en `requirements.txt`. El modelo `intfloat/multilingual-e5-small` se descarga solo mediante esta orden explícita:

```powershell
python -X utf8 -B -m app.memoria_worker --db datos/memoria.sqlite --instalar
```

La variante ONNX `qint8_avx512_vnni` ocupa 118 MiB en disco y produjo un pico medido de 481,4 MiB en una consulta local. Genera vectores de 384 dimensiones. El trabajador se ejecuta fuera del servidor, con un hilo, lotes de cuatro y liberación al terminar. Se activa para proyectos grandes o conversaciones largas; puede forzarse con `OR27_EMBEDDINGS=1`. Sin caché, dependencias o RAM suficiente, la recuperación continúa con FTS5.

Consulta [Memoria semántica](MEMORIA_SEMANTICA.md) y sus [12 pruebas](evaluacion/MEMORIA.md).

## Inventario y selección

El [inventario operativo](inventario/README.md) reúne fichas, perfiles JSON y pruebas de la laptop. Consulta el [plan de la versión 4](PLAN_ITERACION_4.md) y los planes anteriores de [v3](PLAN_ITERACION_3.md), [v2](PLAN_ITERACION_2.md) y [v1](PLAN_ITERACION_1.md).

Al arrancar, OR27 comprueba versiones de paquetes y ejecutables. Un perfil que no coincide con la versión comprobada queda fuera hasta revisar el inventario. El arranque no hace solicitudes de inferencia.

| Etapa | Selección inicial |
|---|---|
| Planificar rutas, pasos y criterios | Claude Sonnet |
| Redactar documentos | Claude Haiku, después Qwen Flash |
| Generar código | DeepSeek Flash por Qwen Code |
| Resolver un paso complejo o corregir | Sonnet o Qwen4 Max |
| Revisar los archivos | Otro modelo, con preferencia por una familia distinta. Se excluyen todos los autores de esa versión |

El programa lee prioridades de los JSON. A partir de tres intentos del mismo rol, CLI, modelo y versión, ajusta la preferencia según errores, rechazos y aprobaciones. La duración y el costo conocido quedan visibles, sin convertir cuotas de suscripción en cargos ni considerar gratis los costos desconocidos.

Cada consulta al selector permite hasta tres intentos en perfiles distintos. Tras un error se prefiere otro CLI y se retira de la tarea un proveedor que informe autenticación fallida, cuota agotada o error de arranque. Al reanudar, se da prioridad a perfiles que no han fallado en ese paso. Los CLI reciben el contenido necesario en un directorio temporal con herramientas restringidas. En Kimi el texto se pasa como argumento visible en la línea del proceso. Las solicitudes y entregas pueden pasar por distintos proveedores y los clientes pueden conservar historial. La elección del modelo en el chat es una preferencia para la redacción o el código. Imagen usa su motor específico.

## Configuración opcional

| Variable | Uso |
|---|---|
| `OR27_PLANNER_MODEL` | Preferencia de planificación, por ejemplo `claude:sonnet` |
| `OR27_WORKER_MODEL` | Preferencia de generación, por ejemplo `qwen:qwen3.8-flash` |
| `OR27_FALLBACK_MODEL` | Alternativa explícita de generación |
| `OR27_REVIEW_MODEL` | Preferencia para el revisor, por ejemplo `agy:gemini-4-neon-low` |
| `OR27_TIMEOUT_<CLI>` | De 1 a 3600 segundos. Los pasos complejos disponen de 900 segundos por defecto |
| `OR27_WORKDIR` | Carpeta alternativa para datos y tareas. Por defecto es la raíz de OR27 |
| `OR27_EMBEDDINGS` | `auto` para proyectos grandes o chats largos, `1` para forzarlos y `0` para usar solo FTS5 |
| `OR27_MEMORIA_MIN_LIBRE_MIB` | RAM libre mínima antes de cargar ONNX; predeterminado 2048 MiB |
| `OR27_FASTEMBED_CACHE` | Caché alternativa del modelo local, útil para pruebas aisladas |
| `OR27_MOTOR_PRUEBAS` | `local` usa Docker; `azure` ejecuta proyectos mediante el intermediario ACI |

## Entregas, pruebas y límites

- SQLite y las carpetas de `tareas/` conservan solicitud, mensajes, plan, estado, snapshots, revisiones, borradores, capturas, pruebas y resultados. `snapshots` señala la versión vigente por turno; `snapshot_revisions` conserva también los estados de error anteriores a una reanudación.
- El plan permite hasta seis pasos y 24 rutas diferentes. Si la petición exige un archivo de pruebas concreto mediante una fórmula positiva reconocida, el plan debe usar exactamente esa ruta; las menciones de análisis o negación no se convierten en obligaciones de entrega. Los modelos devuelven archivos completos de texto UTF-8. El límite agregado de entregas nuevas es 120 000 caracteres por turno; los artefactos heredados no descuentan ese presupuesto y cada ruta cuenta una sola vez. Un exceso se informa y no se recorta para la revisión.
- Los proyectos iniciales se validan por ruta y hash. Las entregas se aplican a un estado acumulado separado, y los snapshots permiten descargar cualquier turno.
- Se detectan archivos `test*.py` y `pruebas*.py`. Sus resultados reales pasan al revisor. Un fallo provoca corrección o rechazo después de contrastar la validez de la expectativa; si la prueba está mal planteada, se corrige la prueba y se conserva el comportamiento correcto. La ausencia de Docker o de pruebas se registra explícitamente.
- `informe.json` conserva las claves y los campos de hallazgo exigidos por la petición. Las citas de hallazgos deben corresponder a rutas reales del proyecto. Una clave renombrada o una ruta inexistente exige corrección antes de revisar. Cuando es la única entrega de un paso, se redacta como trabajo complejo en tres fragmentos internos de hasta 60 000 caracteres, independientemente de la etiqueta elegida por el planificador. El informe anterior sirve de base; los objetos y elementos con `id` se combinan sin duplicarlos. En `componentes` también se reconcilian por `modulo` o `archivo`, y las secuencias que repiten `numero` u `orden` se sustituyen por la versión completa nueva. Las listas de texto modificadas se sustituyen por su versión completa vigente. `contraste_readme` y las verificaciones usan la última versión completa deduplicada por `regla` o `caso`; los hallazgos con IDs sustituyen las entradas heredadas sin identificador y los casos estructurados sustituyen su prosa duplicada. Las tablas por hallazgo o categoría unen sus casos, `casos_disenados` conserva una versión completa por `caso` y descarta residuos incompletos, y una priorización reasigna posiciones únicas. Una depuración recursiva final reconcilia también el contenido heredado, y una petición de jerarquización ordena hallazgos y pruebas por prioridad o por el hallazgo que verifican, sin cambiar sus identificadores. Cada fragmento queda guardado con SHA-256 para reanudar desde el último confirmado, y solo se publica el informe completo si supera la validación y respeta el límite agregado. Si la indentación impide respetar ese límite, se usa JSON compacto sin eliminar contenido. Si aún excede el límite, una compactación de respaldo debe conservar todas las secciones y las secuencias de identificadores `id`, `nombre`, `ruta` y `numero`; cualquier pérdida o exceso obliga a otra respuesta antes de publicar. La corrección de ese informe también se fragmenta en una segunda ronda y puede reanudarse antes de revisar. La revisión y la corrección excluyen a todos los autores de los fragmentos. Todos los archivos `.py` se validan además con `ast.parse` al planificar y al revisar, y ese resultado se entrega como evidencia.
- En Texto, el revisor evalúa cada criterio `R1…Rn` con estado y evidencia, y puede añadir requisitos `U…`. El veredicto global debe ser coherente con esa matriz. Una fuente original obligatoria ausente produce **INCIERTO**, nunca una aprobación por defecto.
- Los proyectos Python de Texto generan además `or27_verificacion.py` a partir de la petición, los criterios y las firmas públicas, sin mostrar la implementación al diseñador. La suite se conserva en `verificacion/`, fuera de la entrega, y se ejecuta en ACI en cada ronda. Las pruebas contractuales se conservan en módulos separados por turno y se ejecutan juntas, incluidos identificadores textuales y enteros cuando el tipo no está fijado y directorios base inexistentes cuando deben crearse subcarpetas. Las comprobaciones de SQL y migraciones ejercitan la API pública con filas de la versión anterior para validar columnas, agregación, orden y paginación. `totales_por_cliente` devuelve una lista de pares `(cliente, total)`, sin campos auxiliares en la estructura pública de retorno. Las composiciones monetarias respetan el orden total con impuestos y después descuento, y la unicidad de IDs se comprueba entre registros vigentes permitiendo eliminar y volver a crear el mismo ID salvo prohibición explícita. Sin evidencia independiente válida el resultado es **INCIERTO**. Si el revisor propone aprobar con una suite roja, las expectativas inválidas pueden corregirse sin eliminar pruebas y la suite vuelve a ejecutarse; cualquier fallo contractual vigente bloquea la aprobación y provoca corrección o un resultado incierto.
- Solo **APROBADO** marca la tarea completada. **RECHAZADO** e **INCIERTO** muestran borradores. Se comprueba SHA-256 al descargar. Un juicio automático puede equivocarse. Hay una corrección acotada para **RECHAZADO** y para **INCIERTO** cuando una prueba independiente fallida aporta evidencia accionable.
- El modo Imagen genera una vez por turno. Audio reutiliza sus mediciones al corregir el informe. Ejecutar sigue limitado a un solo programa Python, mientras que Texto admite proyectos de varios archivos.

## Comprobaciones

Sin inferencia remota:

```powershell
python -X utf8 inventario/comprobar.py
python -X utf8 -m app.verificar
python -X utf8 -m app.verificar_v3
python -X utf8 -m app.verificar_v4
python -X utf8 -m app.verificar_audio
python -X utf8 -m app.verificar_memoria
python -X utf8 -B -m app.verificar_arne
python -X utf8 -B -m app.verificar_azure
python -X utf8 -B -m app.verificar_ejecucion_contratos
python -X utf8 -B -m app.verificar_runner
python -X utf8 -B -m app.verificar_resolver
python -X utf8 -B -m app.verificar_build
python -X utf8 -B -m app.verificar_evidencias
python -X utf8 -B -m evaluacion.verificar_azure
python -X utf8 -B -m evaluacion.comprobar
node --check app/ui.js
```

Controles locales adicionales:

```powershell
python -X utf8 -m app.verificar_embeddings
python -X utf8 -m app.verificar_docker
python -X utf8 -m app.verificar_web
```

La validación opt-in de build-v1 se ejecuta con `python -X utf8 -B -m app.verificar_azure_build_real` y crea recursos temporales en el piloto antes de limpiarlos. El primero requiere el modelo ONNX en caché y RAM suficiente; el segundo, Docker Desktop; el tercero, Edge o Chrome. La [batería progresiva](evaluacion/README.md) contiene 15 conversaciones y 60 turnos de análisis, modificación y creación. Sus llamadas reales requieren `--confirmar-inferencia` y guardan resultados en `evaluacion/resultados/`.

## Resultado de la evaluación de la versión 4

La batería real vigente, con pruebas internas y oráculos externos en Azure, terminó con **15 chats completos, 15 de 15 casos funcionales, 60 de 60 turnos superados y 3 de 15 aprobaciones internas completas**. La primera pasada quedó en 50/57 registros; las recuperaciones de N1, N3, C4 y N5 completaron el resultado. Todos los oráculos vigentes figuran como `superado`, sin `no_verificado` ni entregas pendientes. El coste histórico de inferencia conocido de las ejecuciones seleccionadas fue **47,931976 USD**, con costes adicionales desconocidos, y se conserva separado del gasto Azure.

Consulta el [resultado consolidado](evaluacion/resultados/consolidado.md), el [carril 1](evaluacion/resultados/20261217-221325-d51932/resumen.md), el [carril 2](evaluacion/resultados/20261217-221325-f63839/resumen.md), la [recuperación de N1 y N3](evaluacion/resultados/20261218-034517-6e7583/resumen.md) y la [recuperación final de N5](evaluacion/resultados/20261218-051504-987c44/resumen.md).

El [análisis añadido del orquestador](Analisis_orquestador_2026-12-14.md) documenta la migración Azure, la batería y las correcciones de recuperación. También conserva la clasificación histórica de nueve discrepancias entre veredictos y oráculos, que no deben tratarse indiscriminadamente como errores del revisor.
