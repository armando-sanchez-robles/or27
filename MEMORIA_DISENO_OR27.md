# Memoria Viva de Diseño, Decisiones (ADRs) y Bitácora de Solución · OR27

**Última actualización:** 2026-12-21  
**Estado operativo:** Producción personal activa en **Google Cloud (`or27-lab-2026`, `us-central1`)** + **Google AI Ultra 20x + 30 TB** + **Discovery verificado de Claude Max (`max_5x` · `claude 2.1.354`)** + **ChatGPT Pro (\$200/mes · `codex 0.179.0`)** + **Kimi Allegro (\$99/mes · `kimi 2.10.0`)** + **QwenCloud Token Plan (`qwen 0.30.8` · Qwen4 / DeepSeek V4 / GLM 5.3)** · **GitHub Actions CI 100 % en verde (`24/24` suites offline + Eval Gate + Caos MAST + UI)**  
**Documentos hermanos:** [README.md](README.md) · [PLAN_MAESTRO_OR27.md](PLAN_MAESTRO_OR27.md) · [INVESTIGACION_ENTERPRISE_GENAI.md](INVESTIGACION_ENTERPRISE_GENAI.md) · [PLAN_ITERACION_6.md](PLAN_ITERACION_6.md) · [PLAN_ITERACION_7.md](PLAN_ITERACION_7.md) · [RECORDATORIO_SESION.md](RECORDATORIO_SESION.md)

> **Propósito de este documento:** servir como **memoria única y permanente de diseño** de OR27. Todo lo que se revise, decida, descarte, corrija o proponga en las sesiones de trabajo debe registrarse aquí (como *Architecture Decision Record* o entrada fechada en la bitácora) para conservar el contexto completo entre conversaciones y contar con respaldo técnico inmediato para entrevistas de **AI Solutions Architect**.

---

## 1. Visión y Propósito Dual de OR27

1. **Plataforma personal de ejecución general autónoma (costo incremental ~\$0.00/mes):**
   - Capaz de recibir cualquier objetivo (proyectos de software, aplicaciones Full-Stack y APIs REST previsualizables, ciencia de datos, documentos Office/PDF, edición y generación de imágenes, análisis DSP/transcripción de audio o cómputo con GPU NVIDIA), planificar un DAG, ejecutarlo en contenedores/sandboxes aislados en la nube de Google y verificarlo con compuertas deterministas `G0 → G1 → G2`.
   - Aprovecha sin restricciones las cuotas incluidas en **Google AI Ultra 20x** (`agy 1.6.1+` con 23 perfiles de **Gemini 4** y **Claude 5.5**, **Google Colab MCP GPU**, **Google Drive 30 TB**) y los **\$100 USD/mes de créditos de Google Cloud**.
2. **Evidencia práctica Enterprise GenAI en Google Cloud (Portafolio AI Solutions Architect):**
   - Demuestra con código real, infraestructura viva en GCP y pruebas deterministas cómo resolver las exigencias de producción de grandes corporativos: **FinOps for AI (FOCUS 1.1) en tiempo real**, **gobierno de API keys a escala**, **privilegio mínimo con identidades efímeras**, **resiliencia multi-tenant**, **defensa contra *prompt injection* indirecta y fuga de PII (Cloud DLP)**, **SLOs/OTel GenAI**, **Eval Gate en CI** y **auditoría criptográfica inmutable**.

---

## 2. Arquitectura Vigente e Inventario Vivo en Google Cloud (`or27-lab-2026`)

```mermaid
flowchart TD
    UI["UI Web Local + SSE Last-Event-ID<br/>(#nueva · #detail · #inventario · #finops)"]
    API["Plano de Control FastAPI (app/server.py)<br/>CSRF + Virtual API Keys Broker + Rate Limiter RPM/TPM"]
    G0["Compuerta G0 + Escudo LLM (app/compuertas.py · app/seguridad_llm.py)<br/>Cuotas · Anti-Injection Nonce · PII L1 / Cloud DLP · RBAC Agéntico"]
    SEL["Selector Multi-Familia + FinOps + Circuit Breakers<br/>(app/selector.py · app/finops.py · app/resiliencia.py)"]
    FAM["Inferencia Multi-Familia Independiente<br/>Gemini 4 (Neon/Carbon/Helium/Hydrogen) + Claude 5.5 (Opus/Sonnet/Haiku)"]
    VTX["Vertex AI Multimodal & Embeddings (us-central1)<br/>Imagen 3/4 · gemini-2.5-flash-image · Gemini Vision/Audio · embedding-001 (768d)"]
    RUNJ["Ejecución Aislada (3 Carriles)<br/>1. Vertex Sandbox · 2. Cloud Run Jobs (UID 65534, 0 IAM) · 3. Colab MCP GPU"]
    PREV["Sandbox Interactivo Privado Web/API<br/>Cloud Run Services (or27-prev-*, --no-allow-unauthenticated, OIDC Proxy)"]
    SQL["Cloud SQL PostgreSQL 16 + pgvector (or27-pg-central)<br/>IAM Auth · jobs · event_log (SHA-256 chain) · cost_ledger · virtual_api_keys"]
    GCS["Google Cloud Storage (gs://or27-artefactos-14036266998)<br/>Signed URLs V4 + Lifecycle (staging 1d, previews 7d) + Drive 30 TB"]
    GOV["Gobierno y Observabilidad GCP<br/>Secret Manager · BigQuery FOCUS (or27_finops) · Cloud Audit Logs · Cloud Trace/Monitoring"]

    UI <--> API
    API --> G0 --> SEL
    SEL --> FAM
    SEL --> VTX
    API --> RUNJ
    API --> PREV
    API <--> SQL
    RUNJ <--> GCS
    PREV <--> GCS
    API <--> GOV
    SEL --> GOV
```

### Inventario vivo verificado en `or27-lab-2026` (`us-central1`)

| Capa | Recurso vivo en GCP | Configuración de seguridad y costo |
|---|---|---|
| **Proyecto y Facturación** | `or27-lab-2026` (`14036266998`) | Perfil `gcloud` aislado `[or27]`; presupuestos `1,800 MXN` (créditos) y `20 MXN` (alerta tarjeta neta). |
| **Base de datos y vectores** | Cloud SQL `or27-pg-central` (`POSTGRES_16`, BD `or27`) | `cloudsql.iam_authentication=on`, Cloud SQL Python Connector (sin IP `/32` abierta ni contraseñas), `pgvector` HNSW `768d`, FTS híbrido `'simple' + 'spanish'`. |
| **Tablas Append-Only** | `orquestador.event_log`, `cost_ledger`, `credential_audit_log` | Rol runtime restringido a `GRANT SELECT, INSERT` (sin `UPDATE` ni `DELETE`); `event_log` encadenado con `prev_hash` / `entry_hash` SHA-256. |
| **Almacenamiento caliente** | `gs://or27-artefactos-14036266998` | Acceso uniforme privado, prevención de acceso público, Signed URLs V4 por objeto y expiración automática (`staging/` y `tmp/` 1 día; `previews/` 7 días). |
| **Registro e imagen runner** | Artifact Registry `or27-runners/polyglot` | Fijada por digest inmutable `@sha256:5d89ce015dd3b9abf8c83b594af3cc480335c04d8e908e7d79148e5ccc95da27` (Python 3.13, FastAPI, Flask, SQLAlchemy, JWT, Office/PDF, FFmpeg, Node/TS `tsx`, SQLite). |
| **Cómputo batch y preview** | Cloud Run Job `or27-polyglot-runner` + Services `or27-prev-*` | Ejecución en `UID 65534` con `or27-runner-exec` (**0 permisos IAM**); servicios de preview con `--no-allow-unauthenticated` y `scale-to-zero` (`0..1`). |
| **Secretos** | Secret Manager `or27-vk-hmac-pepper` | Versión `1` activa ($\le 6$ versiones en capa *Always Free* \$0/mes), IAM por recurso individual, caché en memoria con TTL 15 min. |
| **Identidades IAM** | `or27-sa-orchestrator`, `or27-sa-ai-caller`, `or27-sa-sandbox-admin`, `or27-runner-exec` | Segregación por componente; emisión de tokens efímeros ($\text{TTL} \le 3600\text{ s}$) vía `iamcredentials.googleapis.com` sin llaves JSON nuevas. |
| **FinOps Data Warehouse** | BigQuery `or27-lab-2026.or27_finops` (`us-central1`) | Tabla particionada `billing_export_staging` y vista `v_focus_1_1` (**FOCUS 1.1**); consultas acotadas por `maximumBytesBilled = 50 MiB` (\$0/mes *Always Free*). |

### Inventario vivo verificado de suscripción Claude Max (`max_5x`) y Claude Code `2.1.354`

> **Estado de integración en OR27:** *Discovery completado y plan detallado guardado en [PLAN_ITERACION_7.md](PLAN_ITERACION_7.md); pendiente de preguntas / aprobación del usuario antes de modificar `app/proveedores.py`, `inventario/claude-qwen.json` o `inventario/precios_modelos.json`.*

#### A. Identidad de suscripción y modelos frontera activos sondeados en vivo (`firstParty`)
- **Binario y sesión autenticada (cero PII/secretos almacenados):** paquete `@anthropic-ai/claude-code` versión **`2.1.354`**, `loggedIn: true`, `authMethod: "claude.ai"`, `apiProvider: "firstParty"`, `subscriptionType: "max"`, **`planTier: "max_5x"`** (capacidad **5x** frente a Pro en ventanas móviles de 5 horas y tope semanal compartido entre Web/Desktop y Claude Code; hasta 50 % del cupo semanal elegible para `Fable`).
- **Controles deterministas por llamada verificados en el CLI:** `--effort low|medium|high|xhigh|max`, `--fallback-model`, `--json-schema`, `--output-format json|stream-json`, `--include-partial-messages`, `--max-budget-usd`, `--system-prompt-snapshot on|off`, `--exclude-dynamic-system-prompt-sections` (maximiza aciertos de caché efímera de 1 hora), `--strict-mcp-config`, `--tools` / `--allowedTools` / `--disallowedTools` y `--permission-prompts none`.

| Alias CLI | Modelo canónico resuelto (`modelUsage`) | Generación vs. `agy` actual | Ventana entrada / salida | Caché y razonamiento verificados | Peso relativo lista (sonda mínima) | Rol estratégico óptimo |
|---|---|---|---|---|---:|---|
| `opus` | **`claude-opus-5-6`** | **Gen 5.6** *(más reciente que `claude-opus-5-5` en `agy`)* | `1,000,000` / `128,000` | Caché efímera **1 h** (`cacheCreationEphemeral1hInputTokens`) + `--effort` hasta `max` | `\$0.01529` | Planificación compleja, refactorización de repositorios completos (1M), revisión adversarial profunda |
| `sonnet` | **`claude-sonnet-5-6`** | **Gen 5.6** *(más reciente que `claude-sonnet-5-5` en `agy`)* | `1,000,000` / `128,000` | Caché efímera **1 h** + salida estructurada rápida `128k` | `\$0.00903` | Caballo de batalla diario en código, documentos extensos, revisión cruzada contra Gemini 4 |
| `fable` | **`claude-fable-5-2`** | **Exclusivo Claude Max/Ultra** *(no existe en `agy` ni Vertex estándar)* | `1,000,000` / `128,000` | Caché efímera **1 h** + razonamiento profundo ultra-frontera | `\$0.04872` | **Árbitro supremo** en alta entropía ($H > 0.90$), algoritmos formales, rescate de bugs raíz en ronda 2/3 |
| `haiku` | **`claude-haiku-5-5`** | Gen 5.5 con `thinkingTokens` adaptativos | `1,000,000` / `128,000` | Caché efímera **1 h** + baja latencia | `\$0.00077` | Clasificación, validación rápida, extracción ligera y nivel `economico` independiente |

#### B. Servicios cloud alojados en Anthropic, subcomandos multiagente y herramientas del CLI `2.1.354`

| Servicio / Capacidad en `claude 2.1.354` | Mecanismo técnico verificado | Valor directo para OR27 |
|---|---|---|
| **`claude ultrareview`** | `claude ultrareview [target] --json --no-post --trust-workspace` | Ejecuta en la nube de Anthropic una flota multiagente de auditoría de bugs, condiciones de carrera y seguridad sobre una rama o entrega, devolviendo `bugs.json` estructurado (`Compuerta G2+`). |
| **Sesiones Cloud y Teleport** | `--cloud`, `--teleport`, `--environment` | Descarga ejecuciones largas a cómputo remoto en `claude.ai/code` y recupera el estado localmente. |
| **Agentes en segundo plano y Worktrees** | `claude agents --json`, `--bg`, `--worktree`, `attach`, `logs`, `stop`, `respawn` | Aislamiento por árbol Git (`EnterWorktree`/`ExitWorktree`) y monitoreo no bloqueante JSON de subagentes (`Explore`, `Plan`, `general-purpose`, `web-fetch`). |
| **28 herramientas nativas + 54 skills** | `Task`, `Workflow`, `WebSearch`, `CronCreate`, `ScheduleWakeup`, `RemoteTrigger`, `Monitor`, `ReportFindings`, `/deep-research`, `/security-review`, `/advisor`, `/eval-builder`, `/dataviz`, `/batch` | Capacidades de búsqueda web viva, investigación profunda y revisión de seguridad activables selectivamente bajo listas blancas estrictas. |
| **Puentes de navegador, remoto y token headless** | `--chrome`, `--remote-control`, `--desktop`, `claude setup-token`, `claude auto-mode`, `claude gateway` | Token de suscripción de larga duración para ejecución desatendida (`setup-token`) e inspección de reglas `auto-mode` (`allow` / `soft_deny` / `hard_deny`). |

#### C. Ecosistema MCP conectado (4 conectores cloud `claude.ai` + plugins oficiales + 10 MCPs locales)

| Categoría | Conectores / Servidores detectados | Estado verificado | Frontera de seguridad requerida en OR27 |
|---|---|---|---|
| **Conectores remotos `claude.ai` (OAuth 1P)** | **Claude Docs** (`pages/mcp`), **Google Calendar**, **Google Drive**, **Gmail** | `4/4 √ Connected` | Solo bajo perfil explícito *opt-in*, redacción PII L1 y compuerta HITL durable `esperando_aprobacion` antes de cualquier escritura externa. |
| **Suite local de Literatura Científica (8 MCPs)** | `openalex`, `arxiv`, `semantic-scholar`, `crossref`, `pubmed`, `europepmc`, `google-scholar`, `core` | Registrados en perfil local | Habilitables en perfil de **solo lectura** (`--strict-mcp-config`) envolviendo resultados con escudo `nonce` anti-*prompt injection*. |
| **Plugins oficiales de ingeniería y diseño** | `context7` (docs vivos de SDKs), `superpowers 6.1.1`, `figma 2.2.81`, `frontend-design` | `context7` y `superpowers` habilitados (`figma` requiere OAuth) | `context7` ideal en modo solo lectura para evitar APIs deprecadas al generar código con frameworks recientes. |
| **Puentes locales multiagente** | `codex-agent`, `claude-agent` (`.NET` MCP locales) | Registrados en perfil local | Mantener **deshabilitados** desde OR27 (`--strict-mcp-config`) para evitar recursión de orquestadores fuera de las compuertas `G0–G2`. |

#### D. Beneficios adicionales del plan Claude Max fuera del CLI y diagnóstico de brecha actual en OR27
1. **\$100 USD/mes incluidos en créditos de Claude Developer Platform (Anthropic API, no acumulables mes a mes):**
   - Permiten consumir directamente por HTTPS capacidades exclusivas de la API que no gastan la ventana interactiva de 5 horas de Claude Code: **Message Batches API (-50 % de costo)** para evaluaciones masivas asíncronas, **Citations API** para anclar afirmaciones a carácter/página exacta sobre PDFs, **Files API**, **Prompt Caching de 1 hora** y **Claude Agent SDK**.
2. **Claude Web y Desktop (`claude.ai`):** Deep Research multi-paso, Claude Cowork, Projects persistentes y Artifacts/Pages compartibles.
3. **Causa técnica exacta por la que `claude` figura hoy desactivado en OR27 (sin modificar código todavía):**
   - `app/proveedores.py:329` exige igualdad estricta `info["version"] == "2.1.332"` frente a la versión instalada **`2.1.354`** (a diferencia de `agy`, que ya usa `_version_compatible` `>=`).
   - `app/proveedores.py:459` exige igualdad estricta `real == ruta.canonico`, pero `inventario/claude-qwen.json` sigue declarando `claude-opus-5-5` y `claude-sonnet-5-5` mientras la suscripción Max resuelve **`claude-opus-5-6`** y **`claude-sonnet-5-6`**.
   - `inventario/precios_modelos.json` aún no incluye `"claude"` dentro de las rutas cubiertas por suscripción plana ni las entradas explícitas de tarifas de referencia para `claude-opus-5-6`, `claude-sonnet-5-6` y `claude-fable-5-2`.

### Inventario vivo verificado de suscripción ChatGPT Pro (\$200 USD/mes) y OpenAI Codex CLI `0.179.0`

> **Estado de integración en OR27:** *Discovery completado y registrado en memoria; pendiente de decisión del usuario para incorporar la tercera pata de la tríada frontera (`Google` + `Anthropic` + `OpenAI`) antes de modificar `app/cli_principales.py` o `inventario/`.*

#### A. Identidad de suscripción y modelos frontera activos sondeados en vivo (`chatgpt_plan_type: "pro"`)
- **Binario nativo y sesión autenticada (cero PII/secretos almacenados):** paquete `@openai/codex` versión **`0.179.0`** (binario nativo Rust `codex.exe` + helpers `codex-command-runner.exe`, `codex-windows-sandbox-setup.exe`, `codex-code-mode-host.exe`, `codex-voice-host.exe`), `Logged in using ChatGPT`, `auth_mode: "chatgpt"`, **`chatgpt_plan_type: "pro"`** (**ChatGPT Pro \$200 USD/mes**).
- **Ventaja clave de cuota frente a Claude Max (`max_5x`):** **sin topes móviles de 5 horas (*no 5-hour rolling caps*)** — opera sobre una **bolsa semanal amplia compartida** (10x–20x Plus), incluye el tier de velocidad **`Ultrafast`** en `gpt-6.2-sol` y chats `Instant` ilimitados.

| Modelo sondeado en vivo (`rc=0`) | Ventana estándar / máxima | Niveles de esfuerzo (`reasoning_effort`) | Modalidades y velocidad | Latencia sonda JSON Schema | Rol estratégico óptimo |
|---|---|---|---|---:|---|
| **`gpt-6.3-astra`** *(Flagship #1)* | `272,000` / `872,000` | **7 niveles:** `low`, `medium`, `high`, `xhigh`, `max`, **`ultra`** *(delegación automática)*, **`persistent`** *(tareas largas)* | `text`, `image`, **`audio`** · `Fast (2x)` · `multi_agent v2 (xhigh)` · `literature_search_query` | `3.74 s` (`OK`) | Arquitectura frontera, algoritmos complejos, 3er juez independiente en consenso tri-proveedor (`Gemini 4` vs `Claude 5.6` vs `GPT-6.3`) |
| **`gpt-6.2-sol`** *(Workhorse Pro 200)* | **`500,000`** / `872,000` | **6 niveles:** `low`, `medium`, `high`, `xhigh`, `max`, `ultra` | `text`, `image` · **`Ultrafast`** *(exclusivo Pro 200)* y `Fast (2x)` | `2.74 s` (`OK`) | Caballo de batalla diario ultrarrápido de medio millón de tokens para código, Full-Stack y documentos extensos |
| **`gpt-6.1-terra`** *(Visual / Computer Use)* | **`500,000`** / `872,000` | **6 niveles:** `low`, `medium`, `high`, `xhigh`, `max`, `ultra` | `text`, `image` (`supports_image_detail_original`) | `3.14 s` (`OK`) | Comprensión visual de alta precisión, revisión UI/UX de capturas y flujos de `browser_use` / `computer_use` |
| **`gpt-6-luna`** *(Económico / Rápido)* | `272,000` / `872,000` | **5 niveles:** `low`, `medium`, `high`, `xhigh`, `max` | `text`, `image` · `Fast (1.5x)` | `2.60 s` (`OK`) | Tareas ligeras de alto volumen y peldaño `economico` de la familia OpenAI |
| **Otros en `models_cache.json` (9 adicionales)** | `272k–500k` / `872k` | `low`..`ultra` | Visibles: `gpt-6.2-astra`, `gpt-6.1-sol`, `gpt-6-astra`, `gpt-6-sol`, `gpt-5.6-luna`<br>Internos: **`codex-auto-review`**, `gpt-reserve`, `gpt-5.6-sol`, `gpt-5.6-terra` | Catálogo verificado | **`codex-auto-review`** impulsa revisiones dedicadas y `guardian_approval` |

#### B. Servicios estándar de Codex CLI `0.179.0` y beneficios incluidos en ChatGPT Pro (\$200 USD/mes)

| Categoría | Capacidades verificadas en `codex 0.179.0` / suscripción Pro 200 | Valor potencial para OR27 |
|---|---|---|
| **Revisión dedicada y Cloud** | `codex review` / `codex exec review` (`--uncommitted`, `--base`, `--commit`), `codex-auto-review`, `guardian_approval` (`stable`), **`--cloud` / `--env`** (**Codex Cloud**) | Segundo auditor estático/semántico independiente frente a `claude ultrareview` y descarga de tareas largas a contenedores de Codex Cloud. |
| **Ejecución y herramientas avanzadas (`stable: true`)** | **`code_mode_host`** (`tool_mode: "code_mode_only"` para composición programática de MCPs), `browser_use` + `browser_use_full_cdp_access` + `computer_use`, `image_generation` (`.system/imagegen`), `codex-voice-host.exe`, `--worktree`, `--subagents` (`multi_agent_v2`), `goals`, `queue`, `hooks`, `--search` (`text_and_image`), `--cyber-access-program` (`standard`/`daybreak_*`) | Ejecución sin interacción con `--output-schema`, telemetría exacta (`input_tokens`, `cached_input_tokens`, `reasoning_output_tokens`) y aislamiento `--ephemeral --ignore-user-config -s read-only`. |
| **Plugins remotos oficiales de OpenAI (`openai-curated-remote`)** | `cloud-environment 0.2.12` (`cloud-desktop`, `runtime`), **`visualize 1.1.1`** (dashboards, gráficas avanzadas, mapas, mockups, ilustraciones técnicas), `pages`, `sites`, `video-tool`, `openai-templates 0.1.1` | Ya sincronizados en caché local `~/.codex/plugins/`. |
| **Créditos mensuales API + Suite Web/Desktop Pro 200** | **\$200 USD/mes incluidos en créditos de OpenAI API** (al vincular suscripción Pro con organización en OpenAI Platform, no acumulables) + **ChatGPT Work**, **Deep Research** Pro, **Operator**, **Sora** y **Codex Desktop/Web** | Eleva la bolsa combinada gratuita de créditos cloud/API del proyecto a **\$400 USD/mes** (\$100 GCP + \$100 Anthropic API + \$200 OpenAI API). |

#### C. Capacidades agregadas personalmente por el usuario en `~/.codex` y diagnóstico de brechas actuales en OR27
1. **Lo agregado por el usuario en `~/.codex/config.toml`:** configuración predeterminada `model = "gpt-6.3-astra"` (`personality = "pragmatic"`, `windows.sandbox = "elevated"`) y los mismos **8 servidores MCP de literatura científica** (`arxiv`, `core`, `crossref`, `europepmc`, `google-scholar`, `openalex`, `pubmed`, `semantic-scholar`) habilitados (`enabled`). Aún no tiene agregados en Codex `context7`, `playwright`, `semgrep`, `github` ni los MCPs de Google Cloud.
2. **Por qué OR27 está desaprovechando hoy ChatGPT Pro \$200 (`codex` actualmente INACTIVO en runtime):**
   - **Bloqueo por versión exacta:** `inventario/adicionales.json` fija `"0.177.4"` y `app/cli_principales.py:32` exige igualdad exacta (`"0.179.0" != "0.177.4"`), devolviendo `()` y dejando fuera el 100 % de los modelos de OpenAI en OR27.
   - **Omisión de `gpt-6.2-sol` (`500k` Ultrafast) y `gpt-6.1-terra` (`500k`) + esfuerzo congelado en `low`:** `inventario/perfiles_principales.json` solo registraba `gpt-6-luna` y `gpt-6.3-astra`, y `app/cli_principales.py:68` fuerza `-c model_reasoning_effort="low"` en todas las llamadas (desperdiciando `medium`, `high`, `xhigh`, `max`, `ultra` y `persistent`).
   - **Brecha FinOps:** `inventario/precios_modelos.json` no incluye `"codex"` en las rutas cubiertas por suscripción plana (`desembolso_neto_usd = $0.00`) ni cataloga las tarifas de lista de `gpt-6.2-sol` y `gpt-6.1-terra`.

### Inventario vivo verificado de suscripción Kimi Allegro (\$99 USD/mes) y Kimi Code CLI `2.10.0`

> **Estado de integración en OR27:** *Discovery completado e integrado formalmente en [PLAN_ITERACION_7.md](PLAN_ITERACION_7.md) como el 4to pilar del Cuarteto Frontera (`Google` + `Anthropic` + `OpenAI` + `Moonshot Kimi`), pendiente de revisar si existen más suscripciones antes de modificar código runtime.*

#### A. Identidad de suscripción y modelos frontera activos sondeados en vivo (`managed:kimi-code`, `source=oauth`)
- **Suscripción confirmada:** **Moonshot AI Kimi `Allegro` (Premium mode · \$99 USD/mes)** con **5x créditos de agente**, hasta **4 tareas de agente concurrentes** (`background.max_running_tasks = 4`) / **8 subtareas Swarm**, acceso completo a **Kimi Code** (`https://api.kimi.com/coding/v1`) y desbloqueo de **`K3.1 Pro Highspeed`**.
- **Binario local verificado:** `C:\Users\arman\.kimi-code\bin\kimi.exe` versión **`2.10.0`** (`kimi doctor` 100 % `OK`, proveedor OAuth `managed:kimi-code` con servicios autenticados `moonshot_search` `/coding/v1/search` y `moonshot_fetch` `/coding/v1/fetch`).

| Modelo sondeado en vivo (`rc=0`) | Arquitectura y ventana | Esfuerzos y modalidades | Latencia sonda JSON real | Estado y rol estratégico óptimo |
|---|---|---|---:|---|
| **`kimi-code/k3.1-pro-highspeed`** *(Desbloqueado por Allegro \$99)* | **2.8T Sparse MoE** (`104B` activos, Gated DSA) · **`1,048,576` tokens (1.05M)** | `low`, `high`, `max` · `thinking` + `image_in` + **`video_in`** (`MoonViT-V2`) · velocidad **2x–3x** (`2x quota`) | **`7.48 s`** (`OK`) | **4ta familia independiente de alta velocidad**, especialista en **3D Web (`Three.js`/WebGL)**, código de largo horizonte (`65.7 %` Terminal-Bench 4.0) y análisis de `1.05M` tokens |
| **`kimi-code/k3.1-pro`** *(Flagship estándar)* | **2.8T Sparse MoE** · **`1,048,576` tokens (1.05M)** | `low`, `high`, `max` · `thinking` + `image_in` + **`video_in`** + `dynamically_loaded_tools` | **`10.54 s`** (`OK`) | Auditoría financiera/documental de `1.05M` tokens, código complejo a 1x consumo de cuota y 4to juez en consenso multi-proveedor |
| **`kimi-code/kimi-for-coding`** *(K2.8 Preview)* | **`1,048,576` tokens (1.05M)** | `low`, `high`, `max` · `thinking` + `image_in` + `video_in` | **`7.20 s`** (`OK`) | Respaldo ágil de generación de código con ventana de 1 millón de tokens |
| **`kimi-code/kimi-for-coding-highspeed`** *(K2.7 Code Highspeed)* | `262,144` tokens (`256k`) | `thinking` + `image_in` + `video_in` | Disponible en catálogo | Peldaño `economico`/rápido de la familia Kimi |
| `kimi-code/k3` y `kimi-code/k3-256k` | Marcados `Retiring Dec 18` en `config.toml` | Retirados en favor de `k3.1-pro` | Excluir de selección | Limpiar del catálogo activo |

#### B. Frontera de capacidades del plan Allegro (\$99/mes): qué es utilizable directo en OR27 vs. exclusivo de `kimi.com` Web
1. **Directamente utilizables desde OR27:**
   - **Hallazgo técnico clave — Transporte `kimi acp` (JSON-RPC 2.0 por `stdin`/`stdout`, verificado hoy `rc=0`):** soporta `promptCapabilities: {"image": true, "embeddedContext": true}` y `mcpCapabilities: {"http": true, "sse": true}` por `stdin`. Migrar OR27 de `kimi -p <argv>` a `kimi acp` **elimina el límite Windows de `32k` caracteres en línea de comandos** (desbloqueando el **1.05M de contexto real**) y **elimina la exposición del prompt en `argv`** (permitiendo retirar a `"kimi"` de `CLIS_ARGV_PROMPT` para tareas sensibles).
   - **Especialización en `3D Modeling / 3D Web`, `Full-Stack con BD` y `Docs/Sheets/Slides`:** K3.1 Pro tiene post-entrenamiento RL específico en **Three.js / WebGL / escenas 3D interactivas y simulaciones físicas**, que OR27 puede compilar, verificar con Playwright (`G2-UI`) y servir en vivo en el Sandbox privado de Cloud Run (`/preview/{id}/`).
   - **Servicios OAuth nativos `moonshot_search` y `moonshot_fetch` + endpoint compatible `/coding/v1` + perfiles `--agent-file` / `--skills-dir`.**
2. **Exclusivos del portal web `kimi.com` (o cubiertos nativamente por OR27 en GCP):**
   - El *Dashboard con task widgets*, los *50 GB de almacenamiento de proyectos web*, el *Website deployment* público en `kimi.com` y el *Swarm / Goal mode / Scheduled tasks* de la UI web no exponen API REST externa para OR27 (OR27 ya provee su propio motor DAG, `autonomia.py` y Cloud Run Preview privado).
   - **`Kimi Claw` (OpenClaw alojado 24/7 en la nube de Kimi):** útil como puente externo opcional de mensajería móvil (Telegram/WhatsApp/Discord), pero por Zero-Trust nunca debe recibir credenciales GCP; si se conecta a OR27, debe hacerlo únicamente como cliente externo autenticado con una **Virtual API Key (`or27_vk_*`)** acotada por RBAC y compuerta HITL.

#### C. Lo agregado personalmente por el usuario en `~/.kimi-code` y los 3 bloqueos actuales detectados en OR27
1. **Lo agregado por el usuario:** `~/.kimi-code/mcp.json` ya contiene la misma **suite de 8 MCPs científicos** (`openalex`, `arxiv`, `semantic-scholar`, `crossref`, `pubmed`, `europepmc`, `google-scholar`, `core`), y `config.toml` fija `default_model = "kimi-code/k3.1-pro"` con `effort = "max"`.
2. **Por qué `kimi` está hoy BLOQUEADO y limitado en OR27 (`app/cli_principales.py`):**
   - **Autobloqueo por `mcp.json` (`cli_principales.py:73-74`):** el adaptador actual lanza `raise Fallo("perfil", "Kimi tiene integraciones MCP adicionales")` en cuanto detecta que existe `~/.kimi-code/mcp.json`, **apagando por completo a Kimi** pese a que verificamos hoy en vivo que `--agent-file` con `tools: []` bloquea el 100 % de herramientas y MCPs.
   - **Resolución de ruta en Windows (`cli_principales.py:42`):** busca solo en `PATH` sin fallback explícito a `~/.kimi-code/bin/kimi.exe`.
   - **Cuello de botella `-p <argv>` (`cli_principales.py:80-82`) + omisión de `k3.1-pro-highspeed` + brecha FinOps:** trunca a `32k` unidades UTF-16 (desperdiciando el 98.5 % de la ventana de `1.05M`), no habilita `k3.1-pro-highspeed` y `precios_modelos.json` aún no registra `"kimi"` como suscripción plana pagada (`desembolso_neto_usd = $0.00`).

### Inventario vivo verificado de suscripción QwenCloud AI Token Plan (Global/Intl) y Qwen Code CLI `0.30.8`

> **Estado de integración en OR27:** *Discovery completado e integrado formalmente en [PLAN_ITERACION_7.md](PLAN_ITERACION_7.md) como el 5to pilar de suscripción plana (sumando 3 familias independientes: `Qwen 4`, `DeepSeek V4` y `GLM 5.3` para un total de 7 familias frontera en OR27), en espera de inventariar la siguiente suscripción del usuario.*

#### A. Identidad de suscripción y las 3 familias frontera sondeadas en vivo (`token-plan.maas.qwencloudapi.com`)
- **Suscripción activa verificada (cero PII/secretos almacenados):** **QwenCloud AI Token Plan for Global/Intl** (`https://token-plan.maas.qwencloudapi.com/compatible-mode/v1`) sobre `@qwen-code/qwen-code` versión **`0.30.8`** (`cli-entry.js`). *(El segundo endpoint histórico en `settings.json`, `coding-intl.dashscope.aliyuncs.com`, devuelve `HTTP 401` y debe limpiarse/aislarse).*
- **Multiplicador estratégico:** una sola suscripción activa habilita **3 familias matemáticas frontera adicionales (`Alibaba Qwen 4`, `DeepSeek V4` y `Zhipu GLM 5.3`), todas con `1,000,000` (1M) de tokens de contexto**, elevando a **7** las familias independientes disponibles para OR27 a costo marginal \$0.00.

| Modelo sondeado en vivo (`rc=0`) | Familia y Arquitectura | Ventana y Modalidades | Esfuerzos configurables | Latencia sonda JSON Schema | Rol estratégico óptimo |
|---|---|---|---|---:|---|
| **`qwen4-max`** | **Alibaba Qwen 4** (`2.4T MoE`, `71B` activos + `328B` engram) | `1,000,000` ctx · `texto + imagen + video` | `low`, `high` *(default)*, `xhigh` | **`6.90 s`** (`OK` con `--core-tools structured_output`) | Automatización empresarial larga (*AutomationBench* `72.5 %`), síntesis legal/financiera/OCR de `1M` tokens |
| **`deepseek-v4-pro-0813`** | **DeepSeek V4** (`1.6T MoE`, `49B` activos, CSA/HCA + mHC) | `1,000,000` ctx · `texto` | `low`, `high` *(default)*, `max` | **`8.01 s`** (`OK`) | **Élite mundial en ingeniería de software y terminal (*SWE-bench Verified* ~`96.4 %`)**, algoritmos y matemáticas |
| **`deepseek-v4.1-flash`** | **DeepSeek V4.1** | `1,000,000` ctx · `texto + imagen` | `low`, `high` *(default)*, `max` | **`5.53 s`** (`OK`) | Generación y revisión rápida de código con `1M` de contexto y visión/OCR |
| **`glm-5.3`** | **Zhipu AI GLM 5** (~`753B` open-weights) | `1,000,000` ctx · `texto` | `enable_thinking: true` | **`7.00 s`** (`OK`) | Ingeniería multi-archivo de largo horizonte y 7ma familia independiente para consenso |
| **`qwen3.8-max`** | **Alibaba Qwen 3.8** | `1,000,000` ctx · `texto + imagen + video` | `low`, `medium`, `xhigh` *(default)* | **`7.74 s`** (`OK` con `--core-tools structured_output`) | Respaldo multimodal de alta capacidad (`1M` ctx) |
| **`qwen3.8-flash`** | **Alibaba Qwen 3.8** | `1,000,000` ctx · `texto + imagen + video` | `low`, `medium`, `xhigh` *(default)* | **`6.08 s`** (`OK`) | Peldaño `economico` ultrarrápido de `1M` tokens con visión y video |
| **`qwen3.7-plus`** *(ruta `token-plan`)* | **Alibaba Qwen 3.7** | `1,000,000` ctx · `texto + imagen + video` | `enable_thinking` toggle | Activo tras retirar duplicado `coding-intl` | Respaldo multimodal adicional |

#### B. Capacidades nativas de `Qwen Code 0.30.8` y estado local en `~/.qwen/`
1. **Nuevos motores del CLI `0.30.8`:**
   - **`qwen review run [target] --json`** (+ `capture-local`, `plan-diff`, `fetch-pr`, `capture-tui`): **tercer auditor de código no interactivo** con salida JSON estructurada (`--effort`, `--severity-floor`), complementario a `claude ultrareview` y `codex review`.
   - **Cargador Cross-Marketplace (`qwen extensions` / `-e`):** compatible de fábrica con plugins de **Claude Code Marketplace, Gemini CLI Extensions Gallery, Qoder y Agent Plugins v1**.
   - **Controles nativos Zero-Bloat, Failover y Telemetría GCP:** `--core-tools`, `--exclude-tools`, `--mcp-config`, `--allowed-mcp-server-names`, `--fallback-model` (hasta 3 modelos ante `429/503/529`), `--output-format stream-json --include-partial-messages`, `--experimental-lsp`, `--acp`, `qwen serve`/`daemon`, `qwen board`/`agents` y exportación OTel nativa **`telemetry.target = "gcp"`**.
   - **Nota de cumplimiento (*Fair Use*):** `qwen batch` apunta a DashScope Batch API Pay-as-You-Go; las suscripciones *Token/Coding Plan* están destinadas a flujos de desarrollo asistido, por lo que las baterías masivas nocturnas deben mantenerse en los \$300 USD/mes de créditos API de OpenAI + Anthropic.
2. **Estado personalizado actual en `~/.qwen/`:** `0` servidores MCP configurados, `0` extensiones instaladas, `2` skills locales (`find-skills`, `slack-agent`) y ~700 archivos temporales `.openai-logs-cleanup-*` pendientes de limpieza.
3. **Los 3 bloqueos actuales de `qwen` detectados hoy en OR27 (`app/proveedores.py` e `inventario/`):**
   - **Apagón por versión exacta (`0.30.0` vs. `0.30.8`):** `app/proveedores.py:329` exige `info["version"] == "0.30.0"`, dejando inactivo todo el canal `qwen` (y con él `Qwen 4`, `DeepSeek V4` y `GLM 5.3`).
   - **Fallo `rc=55` (`FatalBudgetExceededError`) en `qwen4-max` y `qwen3.8-max` (`app/proveedores.py:380-384`):** al usar `--approval-mode default --max-tool-calls 0` sin `--core-tools structured_output`, el CLI exponía las herramientas ordinarias al modelo y abortaba con código `55` al primer intento de inspección. **Solución comprobada hoy en vivo (`rc=0` en `6.90 s`):** añadir `--approval-mode plan --core-tools structured_output`.
   - **Brecha FinOps:** `inventario/precios_modelos.json` aún no registra `"qwen"` como ruta cubierta por suscripción plana (`desembolso_neto_usd = $0.00`).

### Inventario vivo verificado de suscripción Z.ai GLM Coding Plan y OpenCode CLI `1.19.3`

> **Estado de integración en OR27:** *Discovery empírico en vivo e investigación de ecosistema completados (cero código runtime modificado aún), listos para integrarse en [PLAN_ITERACION_7.md](PLAN_ITERACION_7.md) como la **6ta suscripción plana** de OR27 (elevando la familia `glm` de `GLM-5.3` solo texto en QwenCloud al flagship multimodal **`GLM-5.4` Loop Transformer `1M/128k`** directo en primera parte sobre Z.ai con redundancia cruzada de doble nube).*

#### A. Identidad de suscripción y modelos frontera sondeados en vivo (`zai-coding-plan` · `api.z.ai/api/coding/paas/v4`)
- **Suscripción activa verificada (cero PII/secretos almacenados):** **Z.ai GLM Coding Plan** autenticada en `~/.local/share/opencode/auth.json` bajo el proveedor **`zai-coding-plan`** (`https://api.z.ai/api/coding/paas/v4`) sobre **OpenCode CLI `1.19.3`** (`opencode-ai`).
- **Alerta crítica de frontera de facturación detectada en `auth.json`:** en el mismo archivo existe también una credencial separada para **`zai`** (API general Pay-as-You-Go con 21 modelos). **Regla dura para OR27:** enrutar **exclusivamente** al prefijo **`zai-coding-plan/*`** (donde `cost = 0` cubierto por cuota móvil de 5 h y semanal del plan plano) y **prohibir `zai/*`** en ejecución automática para evitar cargos por token fuera de la suscripción.

| Modelo sondeado en vivo (`rc=0`) | Arquitectura y lanzamiento | Ventana, salida y modalidades nativas | Variantes (`--variant`) | Latencia y telemetría real (`step_finish`) | Estado hoy en OR27 y rol estratégico óptimo |
|---|---|---|---|---|---|
| **`zai-coding-plan/glm-5.4`** *(Flagship Z.ai)* | **Loop Transformer** (~`750B` base reutilizando 28 capas en 2 pasadas + DSA, profundidad equivalente `2T–3T`, **1.5x más eficiente en créditos** del Coding Plan que `5.3`) · `2026-11-23` | **`1,000,000` ctx** · **`131,072` (`128k`) salida** · **`texto + imagen + video + PDF`** (`attachment: true`) | `low`, `high`, `max` (`reasoning_content`) | **`10.38 s`** (`rc=0`, `cost=0`, `input=4244, output=10, reasoning=20`) | Hoy **`verificado: false` y `prioridad: {}`** (inactivo). **Titular de familia `glm`:** arquitectura profunda, refactorización multi-archivo, análisis multimodal UI/video/PDF y juez independiente |
| **`zai-coding-plan/glm-5.3`** | Flagship previo (~`753B` MoE) · `2026-08-14` | **`1,000,000` ctx** · **`131,072` (`128k`) salida** · `texto` (`attachment: false`) | `low`, `high`, `max` | **`4.83 s`** (`rc=0`, `cost=0`, **`cache.read=1792`** automático verificado) | Hoy **`verificado: false` y `prioridad: {}`** (inactivo). Respaldo estable de código/auditoría `1M` con caché automática de prefijos y paridad directa con `qwen:glm-5.3` |
| **`zai-coding-plan/glm-5.3-flash`** | Modelo ligero multimodal de alta velocidad · `2026-08-26` | **`1,000,000` ctx** · **`131,072` (`128k`) salida** · **`texto + imagen + video + PDF`** (`attachment: true`) | `low`, `high`, `max` | **`5.21 s`** (`rc=0`, `cost=0`, `input=4246, output=10, reasoning=21`) | Único perfil `opencode` activo hoy (`prioridad` 4–5). Peldaño `economico`/rápido multimodal para evitar *marathon thinking* de `GLM-5.4` en subtareas simples |
| `zai-coding-plan/glm-5.2` y `glm-4.7` | Retirados del catálogo activo `zai-coding-plan` | Ya no listados por `opencode models zai-coding-plan` | — | Sonda histórica fallida | Siguen configurados por error en `~/.config/opencode/opencode.jsonc` e `inventario/adicionales.json`; deben limpiarse |

#### B. Servicios exclusivos incluidos sin costo extra en la suscripción GLM Coding Plan (4 servidores MCP oficiales de Z.ai)
Además de los 3 modelos de `1M` de contexto, el **GLM Coding Plan** desbloquea **4 servidores MCP de primera parte operados por Z.ai** que consumen del mismo pool compartido de créditos (5 h / semanal) sin cargos adicionales:
1. **`zread` (`https://api.z.ai/api/mcp/zread/mcp` · HTTP Streamable):** análisis directo de **cualquier repositorio público de GitHub sin clonarlo en disco** (`get_repo_structure`, `read_file`, `search_doc` sobre código, READMEs, issues y PRs vía `zread.ai`). **Aporta una capacidad inédita que ninguna de las otras 5 suscripciones incluía de fábrica.**
2. **`web_search_prime` (`https://api.z.ai/api/mcp/web_search_prime/mcp` · HTTP Streamable):** búsqueda web técnica en tiempo real optimizada para agentes (`webSearchPrime`).
3. **`web_reader` (`https://api.z.ai/api/mcp/web_reader/mcp` · HTTP Streamable):** extracción limpia de páginas y documentación técnica URL → Markdown estructurado con metadatos y enlaces (`webReader`).
4. **Z.ai Vision MCP (`@z_ai/mcp-server` · `stdio` local):** inspección visual especializada (conversión mockup UI → código, diagnóstico de errores en capturas/videos y lectura de diagramas técnicos).

#### C. Estado local actual en `~/.config/opencode` y `~/.zai`, y las 5 brechas detectadas hoy en OR27
1. **Estado local del usuario:**
   - `opencode mcp list` reporta **`0` servidores MCP configurados** (los 4 MCPs oficiales incluidos en su plan Z.ai están desaprovechados).
   - `~/.config/opencode/opencode.jsonc` sigue apuntando a `"model": "zai-coding-plan/glm-5.2"` y `"small_model": "zai-coding-plan/glm-4.7"` (ambos retirados por Z.ai).
   - El CLI comunitario antiguo `~/.zai` (`@guizmo-ai/zai-cli 0.3.5`) sigue apuntando a `glm-4.6`/`4.5` y padece el bug `parseInt(maxToolRounds) || 400`, por lo que permanece descartado frente a `opencode 1.19.3` (que además incluye `opencode acp`, `opencode serve`, soporte nativo `.agents/skills/` e inyección efímera por proceso con `OPENCODE_CONFIG_CONTENT`).
2. **Las 5 brechas actuales en OR27 (`app/cli_adicionales.py` e `inventario/`):**
   - **`GLM-5.4` y `GLM-5.3` apagados:** marcados `verificado: false` con `prioridad: {}` en `inventario/perfiles_adicionales.json`, dejando a toda la familia `glm` en Z.ai reducida únicamente a `glm-5.3-flash`.
   - **Bloqueo latente por versión exacta (`app/cli_adicionales.py:38`):** exige `instalado.get("version") == "1.19.3"`, por lo que cualquier `opencode upgrade` apagará silenciosamente el canal.
   - **Pérdida total de telemetría real de tokens y caché (`app/cli_adicionales.py:116-119`):** OpenCode devuelve en `step_finish.tokens` el desglose exacto (`input`, `output`, `reasoning`, `cache.read`, `cache.write`), pero `_leer()` lo descarta y no llama a `guardar_uso_ultima_llamada()`, degradando `app/finops.py` a estimación aproximada por bytes.
   - **Sin control `--variant` (`low`/`high`/`max`) ni paso multimodal `-f` (`imagen/video/PDF`):** `GLM-5.4` con razonamiento profundo puede entrar en *marathon thinking* si se usa sin variante adecuada o con timeout rígido sin streaming, y hoy no se aprovecha su entrada multimodal nativa.
   - **Brecha FinOps (`inventario/precios_modelos.json`):** `"opencode"` (`zai-coding-plan`) no figura aún como 6ta suscripción plana cubierta (`desembolso_neto_usd = $0.00`), ni tiene registradas las tarifas públicas oficiales de `docs.z.ai` para `simulacion_paralela` (`glm-5.4` y `glm-5.3`: `\$1.40` input / `\$0.26` caché / `\$4.40` output por 1M; `glm-5.3-flash`: `\$0.15` input / `\$0.03` caché / `\$0.50` output por 1M).

---

## 3. Registro de Decisiones de Arquitectura (ADRs)

### `ADR-001` · Migración a 100 % Google Cloud y retiro de Docker local / doble nube permanente
- **Contexto:** OR27 inició con SQLite dentro de OneDrive, Docker Desktop local y un piloto intermedio en Azure ACI (`build-v1`). Mantener OneDrive sobre bases SQLite provocaba bloqueos de sincronización, Docker local no se usaría y sostener dos nubes duplicaba complejidad.
- **Decisión:** Migrar persistencia, contenedores, multimodalidad, observabilidad y gobierno al 100 % sobre **Google Cloud (`or27-lab-2026`)** combinándolo con **Google AI Ultra 20x + 30 TB**. Los módulos históricos de Azure se conservan solo como compatibilidad de suite offline sin gasto activo.

### `ADR-002` · Determinismo confinado (`G0 → G1 → G2`) y revisión cruzada multi-familia
- **Contexto:** Las investigaciones en `investigaciones/` confirmaron que `temperature=0` no garantiza reproducibilidad bit a bit en LLMs alojados y que el debate libre entre agentes sin verificador mecánico degrada exactitud y amplifica *reward hacking*.
- **Decisión:** Separar estrictamente **proposición estocástica** (plan DAG, código, dictamen) de **verificación determinista con poder de veto** (`G0` pre-LLM, `G1` privilegio mínimo y DAG acíclico, `G2` ejecución aislada real + inspectores binarios `.xlsx/.pdf/.csv/.png/.mp4` + verificación final contra `event_log`/SHA-256). El revisor nunca pertenece a la misma familia que produjo la entrega (**Gemini 4** revisa a **Claude 5.5** y viceversa), midiendo entropía `H` en decisiones frontera.

### `ADR-003` · Cloud SQL (`pgvector` + IAM Auth) para estado caliente vs. Google Drive 30 TB para archivo frío
- **Contexto:** Se evaluó dónde ubicar la base de datos y los artefactos aprovechando los 30 TB de Google One.
- **Decisión:** Nunca usar Google Drive ni OneDrive como motor transaccional en caliente (por latencia y límites de *rate-limit* documental). Operar el estado caliente en **Cloud SQL PostgreSQL 16 + `pgvector` (768d)** autenticado por IAM + **GCS** para `/input ↔ /output`, reservando **Google Drive 30 TB** para exportación y bóveda histórica a 1 clic.

### `ADR-004` · Frontera cero-credenciales en 3 carriles de ejecución (CPU y GPU NVIDIA)
- **Contexto:** Los modelos y el código generado jamás deben recibir credenciales de nube ni acceso al host, pero ciertas cargas exigen paquetes políglotas o GPUs NVIDIA (`GPUS_ALL_REGIONS = 0` en cuotas iniciales de VMs Compute Engine).
- **Decisión:** Enrutar automáticamente entre: (1) **Vertex AI Code Execution Sandbox** para cálculos Python rápidos, (2) **Cloud Run Jobs** (`or27-polyglot-runner`, `UID 65534`, 0 IAM, intercambio exclusivo por Signed URLs V4 de objeto individual) y (3) **Google Colab MCP** para GPUs NVIDIA (`T4`/`L4`/`A100`/TPU) usando las Compute Units de Ultra. `entorno_modelo` purga `GOOGLE_*`, `GCLOUD_*`, `CLOUDSDK_*`, `GEMINI_API_KEY` y llaves de BD antes de invocar cualquier CLI.

### `ADR-005` · Edición multimodal de imágenes con referencia mediante `gemini-2.5-flash-image`
- **Contexto (incidente real resuelto el 21-dic-2026):** Al adjuntar una fotografía personal (`FOTO ARMANDO.jpg`) pidiendo generar una escena nueva montado a caballo en la playa, el componedor universal clasificaba cualquier tarea con adjuntos binarios como `modo="texto"`, enviándola al planificador de código (que se abstenía con *"Falta una capacidad"* porque no recibía los píxeles). Además, `agy` se autoactualizó de `1.5.31` a `1.6.1`, exigiendo compatibilidad `>=` de versión.
- **Decisión:** Detectar intención visual con imágenes de referencia adjuntas tanto en backend (`app/estrategias.py`, `app/server.py`) como en UI (`app/ui.js`), enrutando creación pura a **Imagen 3/4** y edición/composición con fotos de referencia a **`gemini-2.5-flash-image`** en Vertex AI, seguida de revisión visual independiente con **`gemini-3.1-pro-preview`** (que recibe tanto la foto original como la generada para validar fidelidad). Soportar versiones `>=` inventariadas en `app/proveedores.py`.

### `ADR-006` · Sandbox Interactivo Privado Full-Stack y API REST en Cloud Run Services
- **Contexto:** Cuando el usuario pide una aplicación web Full-Stack (frontend + backend + BD) o una API REST pura, necesita probarla de inmediato en el navegador sin exponerla públicamente a internet ni romper la autenticación propia (JWT/cookies) de la app creada.
- **Decisión (`app/gcp_preview.py`):** Desplegar a 1 clic un servicio privado `or27-prev-<hash>` en **Cloud Run Services** (`--no-allow-unauthenticated` -> `HTTP 403` externo, `minScale=0, maxScale=1`, `UID 65534` sin IAM). El servidor local de OR27 actúa como proxy autenticado en `/preview/{id}/` inyectando el OIDC ID Token en **`X-Serverless-Authorization`** para dejar libre la cabecera `Authorization` al JWT propio de la aplicación, reescribiendo `Path` de cookies e inyectando `<base href="/preview/{id}/">`. `preview_server.py` añade **Consola Interactiva de API** (`/_or27_console`), descubrimiento OpenAPI (`/docs`) y sincronización automática de SQLite hacia GCS al recibir `SIGTERM` antes del *scale-to-zero*.

### `ADR-007` · FinOps for AI en Simulación Paralela (Default) vs. Aplicación Activa (Opt-in Demo Enterprise)
- **Contexto (requisito explícito del usuario):** En entrevistas de AI Solutions Architect exigen demostrar mecanismos reales de control de costos FinOps (presupuestos, degradación de modelo y corte duro), pero en el uso diario personal OR27 corre sobre la suscripción pagada **Google AI Ultra 20x** y **\$100 USD/mes de créditos**, por lo que bloquear o degradar tareas normales desperdiciaría cuotas ya incluidas.
- **Decisión (`app/finops.py`):** Diseñar un motor dual evaluado sobre `api_equivalente_usd` (*cuánto costaría exactamente la carga usando APIs empresariales Pay-as-You-Go sin Ultra*):
  1. **`simulacion_paralela` (modo por defecto inamovible):** calcula en tiempo real `api_equivalente_usd`, `gcp_bruto_usd`, `desembolso_neto_usd` (`\$0.00`) y `ahorro_ultra_usd`, emitiendo señales diagnósticas (`FINOPS_SIM_WOULD_DOWNGRADE_80`, `FINOPS_SIM_WOULD_STOP_100`) **sin bloquear ni degradar jamás los modelos Ultra 20x**.
  2. **`aplicacion_activa` (modo *opt-in* por tarea, por Virtual Key o interruptor UI):** ejecuta en vivo la degradación automática a modelos `economico` al 80 % (**conservando familia independiente en el revisor**) y el corte duro síncrono al 100 % (`PRESUPUESTO_COSTO_AGOTADO`) para pruebas conceptuales y demostraciones en entrevistas.

### `ADR-008` · Catálogo externo de tarifas (`precios_modelos.json`) y conciliación BigQuery FOCUS 1.1
- **Contexto:** Hardcodear precios de tokens en Python genera deuda técnica inmediata y fallos de auditoría financiera.
- **Decisión:** Externalizar todas las tarifas, umbrales y multiplicadores regionales en [precios_modelos.json](inventario/precios_modelos.json) con `fecha_vigencia` y `fuente_oficial_url`, protegido por una prueba AST (`verificar_finops.py`) que prohíbe literales flotantes de precios en `app/finops.py`. Conciliar contra BigQuery (`or27_finops.v_focus_1_1`) exigiendo filtros de partición temporal y `maximumBytesBilled = 50 MiB`.

### `ADR-009` · Gobierno de API Keys a escala mediante Broker Nativo vs. Apigee X (Trade-off de costo)
- **Contexto:** Apigee X + AI Gateway resuelve llaves virtuales corporativas pero cuesta ~USD \$300–\$1,500+/mes por entorno activo, inviable para un laboratorio personal permanente.
- **Decisión (`app/gobierno_claves.py`):** Construir un broker nativo de **Virtual API Keys (`or27_vk_*`)** respaldado por Cloud SQL + *pepper* HMAC en Secret Manager (\$0/mes), con lista blanca `allowed_models`, cuotas RPM/TPM, presupuesto por `tenant_id`, **rotación dual con ventana de gracia sin caída** e inspector de restricciones en `apikeys.googleapis.com`.
- **Qué se pierde (respuesta honesta de arquitecto):** distribución global en POPs de borde (*edge*), portal externo autogestionado para desarrolladores terceros y monetización nativa de Apigee.

### `ADR-010` · Service Accounts segregadas por componente e Impersonation Efímera
- **Contexto:** Usar una sola Service Account amplia o múltiples archivos JSON estáticos incrementa el radio de impacto ante credenciales comprometidas.
- **Decisión (`app/seguridad_gcp.py`):** Segregar `or27-sa-orchestrator`, `or27-sa-ai-caller`, `or27-sa-sandbox-admin` y `or27-runner-exec` (0 IAM), acuñando tokens OAuth2 efímeros ($\text{TTL} \le 3600\text{ s}$) vía `iamcredentials.googleapis.com` y correlacionando cada evento en `credential_audit_log` con **Google Cloud Audit Logs**.

### `ADR-011` · Resiliencia Multi-Tenant: Rate Limiting RPM/TPM, Full Jitter y Circuit Breakers
- **Contexto:** Un tenant ruidoso o un proveedor temporalmente degradado (`429`/`503`) no debe arrastrar al resto de las tareas ni generar tormentas de reintentos sincronizados.
- **Decisión (`app/resiliencia.py`):** Ventanas deslizantes independientes de RPM y TPM por Virtual Key/tenant (`HTTP 429` + `Retry-After` + `X-RateLimit-*`), *Exponential Backoff + Full Jitter* y máquina de estados compartida `CLOSED → OPEN → HALF_OPEN` en `Selector` que conmuta en $0\text{ ms}$ hacia otra familia saludable.

### `ADR-012` · Seguridad LLM en profundidad: Anti-Injection `nonce`, PII L1 + Cloud DLP L2 y RBAC por Agente
- **Contexto:** Documentos adjuntos o fragmentos RAG pueden contener órdenes ocultas (*indirect prompt injection*) para forzar `"veredicto": "APROBADO"` o exfiltrar secretos vía imágenes Markdown; asimismo, escanear el 100 % de logs de consola en Cloud DLP sin tope podría generar cargos variables.
- **Decisión (`app/seguridad_llm.py`):** (1) Envolver datos externos en etiquetas `<datos_no_confiables_or27 nonce="...">` neutralizando cierres inyectados + adaptador REST a **Model Armor**; (2) aplicar redacción determinista L1 ($0\text{ ms}$, \$0: algoritmo Luhn real para tarjetas, CURP, RFC, SSN, emails, JWTs y llaves) en el 100 % del tráfico y consola SSE, reservando **Cloud Sensitive Data Protection (`dlp.googleapis.com`)** como Nivel L2 con **tope mensual duro de bytes**; (3) imponer una matriz RBAC declarativa por rol de agente (`OWASP LLM06`).

### `ADR-013` · SRE, Eval Gate LLMOps, Cadena Hash sin `UPDATE`, Residencia Regional y HITL Durable
- **Contexto:** Una plataforma enterprise requiere demostrar cumplimiento matemático de auditoría, control de regresiones al editar prompts, SLOs medibles y suspensión sin consumo humano-en-el-bucle.
- **Decisión (`app/observabilidad.py`, `app/prompts_registro.py`, `evaluacion/eval_gate.py`, `app/cumplimiento.py`):**
  - Exportación jerárquica a **Cloud Trace** y **Cloud Monitoring** + cálculo de **SLOs y Error Budget Burn Rate** en `/api/salud`.
  - Registro SemVer [prompts.json](inventario/prompts.json) grabando `prompt_id` y `template_sha256` en `captures`, validado en cada push por `evaluacion.eval_gate`.
  - Cadena criptográfica SHA-256 (`prev_hash` + `entry_hash`) calculada *antes* del `INSERT` en `event_log` para preservar la restricción `SELECT, INSERT` (0 `UPDATE`) y verificable en `GET /api/tareas/{id}/integridad-auditoria`.
  - Política `strict_region_residency="us-central1"`, pausa durable `esperando_aprobacion` (0 consumo de worker mientras el humano aprueba/rechaza) y referencia declarativa **VPC-SC** en [vpc_sc_referencia.yaml](infra/vpc_sc_referencia.yaml) (documentando honestamente que VPC-SC en vivo requiere nodo `Organization` de Google Workspace / Cloud Identity).

### `ADR-014` · Paridad determinista entre Windows (desarrollo local) y Linux (GitHub Actions CI)
- **Contexto (incidente de Paso 0 y cierre de Paso 3):** El CI en `ubuntu-latest` falló inicialmente por `import msvcrt` exclusivo de Windows, directorios `datos/` ignorados en Git y dependencias opcionales (`sqlite-vec`, `google-auth`).
- **Decisión:** Abstraer bloqueos de archivo (`msvcrt` en Windows / `fcntl.flock` en POSIX), garantizar `mkdir(parents=True, exist_ok=True)` antes de crear archivos temporales bajo `datos/`, mantener degradación limpia cuando paquetes opcionales de nube no estén presentes e instalar explícitamente el stack de verificación en [.github/workflows/ci.yml](.github/workflows/ci.yml).

---

## 4. Mapa de Capacidades para el Usuario y Alcance del Sandbox de Aplicaciones

### ¿Qué tipos de tareas se le pueden pedir hoy a OR27?
1. **Ingeniería de software y arquitectura multi-archivo:** creación, auditoría, refactorización y migración de proyectos en Python, Node.js/TypeScript (`tsx`) y SQL, con generación automática de suite de aceptación independiente y ejecución aislada en Cloud Run.
2. **Aplicaciones Web, Full-Stack y APIs REST con prueba viva en navegador (`Cloud Run Preview Sandbox`):**
   - **Frontend SPA / estático rico:** HTML5/CSS3/JS vanilla, tableros interactivos, calculadoras financieras, visualizadores SVG/Canvas.
   - **APIs REST / Microservicios backend:** FastAPI, Flask o Node.js/TypeScript con validación Pydantic, autenticación propia **JWT + Bcrypt**, paginación, OpenAPI/Swagger (`/docs`) y prueba inmediata desde la **Consola Interactiva (`/_or27_console`)**.
   - **Aplicaciones Full-Stack completas con base de datos:** Frontend + Backend + **SQLite transaccional** (con SQLAlchemy/aiosqlite o `sqlite3`), cuya base de datos persiste automáticamente en GCS (`previews/{id}/state/preview.sqlite3`) cuando el contenedor escala a cero.
   - **Límite honesto de complejidad del Sandbox actual:** aplicaciones contenidas en un servicio unificado (hasta decenas de módulos/rutas, autenticación JWT/sesiones, CRUD relacional SQLite, generación de reportes PDF/Excel/CSV dentro de la app, hasta `2 GiB RAM / 2 vCPU`). **Quedan fuera del contenedor efímero único:** microservicios distribuidos multi-contenedor con Kafka/RabbitMQ/Redis dedicados, WebSockets permanentes de larga duración sin actividad HTTP, motores pesados de navegador headless dentro del preview o bases externas dedicadas por app salvo que se les inyecte DSN explícito.
3. **Ciencia de datos, finanzas cuantitativas y reportería ejecutiva verificada por `G2`:** procesamiento de `.csv`, `.xlsx`, `.json`, `.sqlite` y `.zip`, generando libros **Excel (`.xlsx`)** verificados sin errores de fórmula (`#REF!`, `#DIV/0!`), reportes **PDF**, **Word (`.docx`)** y **PowerPoint (`.pptx`)** validados estructuralmente.
4. **Imagen y diseño visual (creación y edición con foto de referencia):** ilustraciones nuevas con **Imagen 3/4** y composición/edición guiada por fotos subidas por el usuario con **`gemini-2.5-flash-image`** + dictamen visual de **`gemini-3.1-pro-preview`**.
5. **Audio y multimedia:** extracción/normalización FFmpeg, métricas DSP reales (LUFS/RMS/silencios) y transcripción con marcas de tiempo vía **Gemini Audio** sobre Vertex AI.
6. **Cómputo intensivo y ML con GPU NVIDIA:** simulaciones Monte Carlo, PyTorch/CUDA o entrenamiento ligero enrutado a **Google Colab MCP** (`T4`/`L4`/`A100`/TPU) o **Cloud Run L4**.

---

## 5. Bitácora Cronológica de Sesiones, Decisiones e Ideas

### 2026-12-13 a 2026-12-19 · Iteraciones 1 a 5 (Base determinista, Memoria Híbrida y Piloto Azure `build-v1`)
- Construcción del núcleo multi-CLI, chat multi-turno con snapshots inmutables, memoria semántica híbrida FTS + vectores, batería progresiva de **15 conversaciones / 60 turnos (60/60 turnos superados con oráculos externos)** y contrato de arranque web verificable (`HOST`, `PORT`, `DB_PATH`). Ver detalle histórico íntegro en [RECORDATORIO_SESION.md](RECORDATORIO_SESION.md) y [Analisis_orquestador_2026-12-14.md](Analisis_orquestador_2026-12-14.md).

### 2026-12-21 (Mañana / Mediodía) · Discovery Google AI Ultra 20x, Migración 100 % GCP (Fases 1–5), Edición de Imagen y Sandbox Full-Stack
- **Discovery de cuenta (`armandoenlared@gmail.com`):** verificación de saldo tarjeta `MX$0.00` sin adeudos, activación de créditos del Google Developer Program + Google AI Ultra 20x (23 perfiles Gemini 4 + Claude 5.5, 30 TB Drive, Colab CCUs) y creación del proyecto aislado `or27-lab-2026` con doble presupuesto de protección (`1,800 MXN` y `20 MXN`).
- **Ejecución completa de Fases 1 a 5 (`eba616e` → `acb9fe7`):** Cloud SQL `pgvector` por IAM, GCS + Drive 30 TB, Cloud Run Jobs políglota + Vertex Sandbox + Colab MCP, compuertas `G0–G2` universales, UI con componedor universal + streaming SSE `Last-Event-ID` + token anti-CSRF, bucle autónomo con detector de ciclos, entropía multi-familia `H` y trazas OTel GenAI.
- **Corrección de edición de imagen con referencia (`2f27f4e`):** integración de `gemini-2.5-flash-image` + revisión `gemini-3.1-pro-preview` y enrutamiento automático cuando el usuario adjunta fotos con instrucciones de transformación visual.
- **Sandbox Interactivo Privado Web/Full-Stack/API (`a690ff3`):** despliegue bajo demanda en Cloud Run Services con proxy OIDC local (`/preview/{id}/`), consola REST interactiva (`/_or27_console`), Swagger `/docs` y persistencia SQLite en GCS al apagar.

### 2026-12-21 (Tarde) · Iteración 6: Evolución Enterprise GenAI para Entrevistas de AI Solutions Architect
- **Motivación originada en el chat:** cubrir de forma práctica y verificable los motivos reales de rechazo en procesos enterprise para **AI Solutions Architect** (*FinOps y control de costos*, *observabilidad de tokens en tiempo real* y *gobierno de API keys a escala*), más las 25 capacidades de producción levantadas en [INVESTIGACION_ENTERPRISE_GENAI.md](INVESTIGACION_ENTERPRISE_GENAI.md).
- **Paso 0 (`9dae065`, `3e9d3e6`):** reparación total del workflow `OR27 CI · Verificación Offline, UI y Caos` en GitHub Actions (`ubuntu-latest`).
- **Acuerdo clave de diseño con el usuario:** el motor FinOps opera por defecto en **`simulacion_paralela`** calculando el costo equivalente de API directa sin suscripción Ultra (para ejercicio conceptual y visibilidad ejecutiva **sin limitar jamás las cuotas de Google AI Ultra 20x**), con opción `aplicacion_activa` para demostrar en vivo la degradación al 80 % y el corte al 100 %; y se autorizó aprovisionar en capa gratuita de `or27-lab-2026` BigQuery `or27_finops`, Secret Manager y Service Accounts segregadas.
- **Ejecución de los 12 commits de Paso 3 (`013b6de` → `14a362f`):** entrega completa de Etapas `6.1` (FinOps FOCUS, `cost_ledger`, presupuestos, BigQuery, vista `#finops` UI y Showback CSV), `6.2` (Secret Manager TTL, Virtual API Keys HMAC con rotación dual, 4 Service Accounts con *impersonation* efímera y Cloud Audit Logs), `6.3` (Rate limiting RPM/TPM `429`, Full Jitter, Circuit Breakers, escudo anti-injection `nonce`, PII L1 + Cloud DLP L2 y RBAC por agente) y `6.4` (Cloud Trace/Monitoring, SLOs + *Burn Rate*, Prompt Registry + Eval Gate en CI, cadena criptográfica SHA-256 en `event_log`, residencia `us-central1`, HITL durable `esperando_aprobacion` y referencia VPC-SC). CI verificado 100 % en verde (`run 50911178596`).
- **Consolidación de Memoria de Diseño:** por solicitud del usuario, se establece este archivo (`MEMORIA_DISENO_OR27.md`) junto con `RECORDATORIO_SESION.md` como bitácora viva permanente de todas las conversaciones, decisiones e ideas del proyecto.

### 2026-12-21 (Noche) · Discovery de Suscripción Claude Max (`max_5x`) desde Claude Code `2.1.354`
- **Verificación local en vivo (`claude auth status` / sondas JSON sin herramientas):** sesión activa de primera parte (`claude.ai`, `subscriptionType: "max"`, `planTier: "max_5x"`) sobre **Claude Code `2.1.354`**.
- **Modelos frontera verificados en vivo (todos con `1,000,000` tokens de contexto, `128,000` tokens de salida y caché efímera de 1 hora):**
  - `opus` → **`claude-opus-5-6`** *(generación 5.6 más reciente que el `claude-opus-5-5` expuesto hoy por `agy`)*
  - `sonnet` → **`claude-sonnet-5-6`** *(generación 5.6)*
  - `fable` → **`claude-fable-5-2`** *(modelo de razonamiento profundo exclusivo de planes Max/Ultra, no disponible en `agy`)*
  - `haiku` → **`claude-haiku-5-5`** *(con pensamiento adaptativo `thinkingTokens`)*
- **Servicios y conectores verificados en el entorno Claude Max / Claude Code `2.1.354`:**
  - **Conectores remotos `claude.ai` ya autenticados (`Connected`):** Claude Docs (`pages/mcp`), Google Calendar, Google Drive y Gmail.
  - **Capacidades cloud y multiagente de Claude Code `2.1.354`:** `claude ultrareview` (revisión multiagente en la nube para ramas/PRs), sesiones en la nube (`--cloud`, `--teleport`), Remote Control (`--remote-control`), agentes en segundo plano (`--bg`, `claude agents`, `RemoteTrigger`, `CronCreate`/`ScheduleWakeup`, `Workflow`), `Claude in Chrome` (`--chrome`), puente con Claude Desktop (`--desktop`), `WebSearch` nativo y **\$100 USD/mes incluidos en créditos de Claude API / Developer Platform** al vincular organización en Claude Console.
  - **Ecosistema MCP y Plugins instalados localmente:** plugins oficiales (`superpowers 6.1.1`, `context7`, `figma 2.2.81`, `frontend-design`) + 10 servidores MCP locales (`codex-agent`, `claude-agent` y 8 MCPs científicos: `openalex`, `arxiv`, `semantic-scholar`, `crossref`, `pubmed`, `europepmc`, `google-scholar`, `core`).
- **Brecha detectada en OR27 (registrada sin tocar código aún):** `inventario/claude-qwen.json` sigue fijado en `"2.1.332"` con canónicos `5-5`, y `app/proveedores.py` exige igualdad exacta de versión (`info["version"] != version`) y de modelo canónico (`real != ruta.canonico`), por lo que OR27 tiene actualmente desactivado el carril `claude` directo pese a contar con la suscripción `max_5x` activa.
- **Propuesta arquitectónica integral formulada para validación del usuario (antes de tocar código):** diseño de aprovechamiento dual **Google AI Ultra 20x + Claude Max (`max_5x`) + \$100/mes Claude API** guardado formalmente en [PLAN_ITERACION_7.md](PLAN_ITERACION_7.md).
- **Investigación de ecosistema externo (MCPs, plugins oficiales, LSPs y hooks de alto valor para Claude Code → OR27) e incorporación de Grupo A + Grupo B completos en [PLAN_ITERACION_7.md](PLAN_ITERACION_7.md):** tras revisar prácticas de producción, servidores MCP oficiales de Google Cloud y los 256 paquetes de `anthropics/claude-plugins-official`, el usuario indicó insertar en el plan **todo el Grupo A y todo el Grupo B** bajo una arquitectura *Zero Context Bloat* (montaje dinámico `--strict-mcp-config` en 4 etapas / 12 capacidades `7.1.1` → `7.4.3`).
- **Discovery completo en vivo de suscripción ChatGPT Pro (\$200 USD/mes) y OpenAI Codex CLI `0.179.0` + integración en [PLAN_ITERACION_7.md](PLAN_ITERACION_7.md):** verificación de sesión activa (`auth_mode: "chatgpt"`, `chatgpt_plan_type: "pro"`, cuota semanal amplia sin topes móviles de 5 horas + \$200 USD/mes de créditos OpenAI API), sondeo exitoso en vivo (`rc=0` con JSON Schema UTF-8) de **`gpt-6.3-astra`** (`272k/872k`, 7 niveles hasta `ultra`/`persistent`, `text/image/audio`), **`gpt-6.2-sol`** (`500k/872k`, **`Ultrafast`**), **`gpt-6.1-terra`** (`500k/872k`, visual) y **`gpt-6-luna`** (`272k/872k`), actualización de [PLAN_ITERACION_7.md](PLAN_ITERACION_7.md) a la **Tríada Frontera (`Google` + `Anthropic` + `OpenAI` + \$400/mes en créditos)** e investigación verificada sobre los **dos límites separados de 100 GB de OpenAI**: (1) los *100 GB de Library Storage* de ChatGPT Pro viven solo en Web/App sin API REST pública; y (2) los *100 GB de `OpenAI Files API` (`/v1/files`)* sí son accesibles por API sin costo para archivos crudos de staging, pero indexar `>1 GB` en `Vector Stores` cuesta `\$0.10/GB/día`, por lo que OR27 mantiene **GCS + Cloud SQL `pgvector` + Google Drive 30 TB** como único almacén permanente y usa `/v1/files` solo como staging efímero con limpieza automática.
- **Discovery completo en vivo de suscripción Moonshot AI Kimi Allegro (\$99 USD/mes) y Kimi Code CLI `2.10.0` + integración en [PLAN_ITERACION_7.md](PLAN_ITERACION_7.md):** verificación de binario `~/.kimi-code/bin/kimi.exe`, sesión OAuth `managed:kimi-code`, sondeo exitoso en vivo (`rc=0` JSON sin fuga de herramientas) de **`kimi-code/k3.1-pro-highspeed`** (`7.48 s`, `1.05M` ctx, 2.8T MoE), **`kimi-code/k3.1-pro`** (`10.54 s`, `1.05M` ctx) y **`kimi-code/kimi-for-coding`** (`7.20 s`, K2.8 Preview `1.05M` ctx), verificación del protocolo **`kimi acp` (JSON-RPC 2.0 por `stdin/stdout`)** que elimina el límite de `32k` caracteres `argv` de Windows, detección del autobloqueo actual en `app/cli_principales.py:73` por presencia de `~/.kimi-code/mcp.json` e integración en [PLAN_ITERACION_7.md](PLAN_ITERACION_7.md).
- **Discovery completo en vivo de suscripción QwenCloud AI Token Plan (Global/Intl) y Qwen Code CLI `0.30.8` + integración en [PLAN_ITERACION_7.md](PLAN_ITERACION_7.md):** verificación de **6 modelos activos en 3 familias independientes (`rc=0`, `1M` ctx)** — **`qwen4-max`** (`6.90 s`, 2.4T MoE, `image+video`), **`qwen3.8-max`** (`7.74 s`), **`qwen3.8-flash`** (`6.08 s`), **`deepseek-v4-pro-0813`** (`8.01 s`, 1.6T MoE *SWE-bench* ~96.4 %), **`deepseek-v4.1-flash`** (`5.53 s`) y **`glm-5.3`** (`7.00 s`) —, diagnóstico y solución en vivo del bug `rc=55` (`FatalBudgetExceededError`) mediante `--approval-mode plan --core-tools structured_output`, inspección de `qwen review run --json`, `qwen extensions` cross-marketplace y `telemetry.target="gcp"`, e integración formal en [PLAN_ITERACION_7.md](PLAN_ITERACION_7.md).
- **Discovery completo en vivo de suscripción Z.ai GLM Coding Plan y OpenCode CLI `1.19.3`:** verificación de credenciales activas `zai-coding-plan` (separándolas estrictamente de `zai` Pay-as-You-Go para garantizar `desembolso_neto_usd = $0.00`), sondeo exitoso en vivo (`rc=0` JSON UTF-8 con cero herramientas) de los 3 modelos de `1,000,000` de tokens y `131,072` (`128k`) de salida — **`zai-coding-plan/glm-5.4`** (`10.38 s`, **Loop Transformer** multimodal `texto+imagen+video+PDF`, 1.5x eficiencia de cuota), **`zai-coding-plan/glm-5.3`** (`4.83 s`, `cache.read=1792` automático) y **`zai-coding-plan/glm-5.3-flash`** (`5.21 s`, multimodal rápido) —, identificación de los **4 servidores MCP oficiales incluidos gratis en el plan** (`zread` para inspeccionar repositorios públicos de GitHub sin clonarlos, `web_search_prime`, `web_reader` y `@z_ai/mcp-server` Vision), detección de las 5 brechas actuales en `app/cli_adicionales.py` / `inventario/` (incluyendo descarte de `step_finish.tokens` y `opencode.jsonc` apuntando a `glm-5.2`/`4.7` retirados) y propuesta de integración y adiciones para OR27.

---

## 6. Ideas y Evoluciones Futuras Registradas (Backlog Opcional Costo-Cero)

1. **Activación manual única del conector Cloud Billing Export → `or27_finops` en GCP Console:** vincular en *Billing → Billing export* el Standard Usage Cost Export hacia `or27-lab-2026.or27_finops` para que `/api/finops/conciliacion` pase automáticamente de `export_pendiente_sin_filas` a conciliación contable diaria con filas reales tras la ventana inicial de 24 h.
2. **Panel visual de Gobierno de Virtual API Keys y SLOs dentro de la UI (`#gobierno`):** los endpoints REST (`/api/gobierno/claves`, `/api/gobierno/gcp-api-keys`, `/api/gobierno/auditoria`, `/api/salud` SLOs y `/api/tareas/{id}/integridad-auditoria`) ya están operativos; si se desea para demos visuales rápidas sin usar `curl`/Postman, puede añadirse una pestaña hermana en la UI para emitir/rotar Virtual Keys y verificar la cadena hash SHA-256 con 1 clic.
3. **Ejecución selectiva de `--vertex-eval` en vivo antes de cambios mayores de modelo frontera:** aprovechar el constructor `construir_payload_vertex_eval_service` de [eval_gate.py](evaluacion/eval_gate.py) para comparar pares de versiones de prompts sobre Vertex AI Gen AI Evaluation Service cuando salgan nuevas generaciones de Gemini o Claude.
4. **Arquitectura Dual Google AI Ultra 20x + Claude Max (`max_5x` · Claude Code `2.1.354+`) + \$100 USD/mes Claude API en OR27 (Plan formal guardado en [PLAN_ITERACION_7.md](PLAN_ITERACION_7.md), pendiente de preguntas/aprobación del usuario):**
   - **Capa 1 · Reactivación resiliente e independencia de doble infraestructura:** compatibilidad SemVer `>= 2.1.354` en `app/proveedores.py`, actualización a `claude-opus-5-6`, `claude-sonnet-5-6`, `claude-fable-5-2` y `claude-haiku-5-5` en `inventario/claude-qwen.json`, streaming NDJSON en vivo + `--exclude-dynamic-system-prompt-sections` (caché 1 h), y cobertura de suscripción plana en `inventario/precios_modelos.json` con protector de ventana 5 h/semanal para `Fable 5.2`.
   - **Capa 2 · Escalera cognitiva, árbitro `Fable 5.2` y entregas de `128k` sin fragmentación:** usar `Fable 5.2` como juez de desempate en alta entropía ($H > 0.90$) y rescate de bugs complejos en ronda 2/3, y aprovechar `1M` entrada / `128k` salida de `Opus 5.6` / `Sonnet 5.6` para auditorías e informes masivos coherentes en un solo paso.
   - **Capa 3 · Perfiles confinados `P1` (Investigación Científica + `context7`) y `P2` (Productividad Ejecutiva Gmail/Calendar/Drive/Docs con HITL):** listas blancas MCP estrictas (`--strict-mcp-config`) sin `Bash`/`Write` en host, protegidas por escudo `nonce` anti-*injection*, redacción PII L1 y pausa `esperando_aprobacion`.
   - **Capa 4 · Compuerta `G2+ UltraReview` y aprovechamiento de los \$100 USD/mes de créditos Claude API:** auditoría multiagente cloud `claude ultrareview --json --no-post` sobre entregables críticos, y consumo mensual de los \$100 USD de créditos API (con llave custodiada en Secret Manager) para **Citations API** sobre PDFs y **Message Batches API (-50 %)** en baterías nocturnas `evaluacion/` / `pass^k` sin gastar cuota interactiva de Claude Max.
5. **Curaduría de Capacidades Adicionales Externas (Grupo A + Grupo B incorporados íntegramente en [PLAN_ITERACION_7.md](PLAN_ITERACION_7.md) bajo montaje dinámico *Zero Context Bloat*):**
   - **Prioridad A (Impacto directo en compuertas `G1/G2`, sandboxes y GCP de OR27 — costo \$0):**
     1. **`playwright@claude-plugins-official` (+ `chrome-devtools-mcp`):** verificación E2E y visual en navegador real (árbol de accesibilidad + consola JS/red) sobre los sandboxes privados `http://127.0.0.1:8765/preview/{id}/` de OR27 (`Compuerta G2-UI`).
     2. **`semgrep@claude-plugins-official` + `security-guidance@claude-plugins-official` (+ `42crunch-api-security-testing` para OpenAPI):** análisis estático SAST determinista OWASP Top 10 y *hooks* preventivos antes de aprobar código o APIs REST generadas (`Compuerta G2-Sec`).
     3. **Suite Oficial Google Cloud MCP (`bigquery-data-analytics`, `cloud-sql-postgresql` / `googleapis/mcp-toolbox`, Google Developer Knowledge MCP `developerknowledge.googleapis.com/mcp` y Cloud Observability MCP):** consultas parametrizadas de solo lectura por IAM sobre `or27_finops.v_focus_1_1` y `or27-pg-central`, documentación viva de GCP y diagnóstico directo de Cloud Trace/Logging/Monitoring.
     4. **`pyright-lsp@claude-plugins-official` + `typescript-lsp@claude-plugins-official`:** inteligencia simbólica y chequeo estático de tipos para el stack exacto de OR27 (Python 3.13 + TypeScript `tsx` + JS), reduciendo ~80 % el gasto de tokens frente a búsquedas por texto.
     5. **`github@claude-plugins-official`:** inspección en solo lectura (PAT *fine-grained* acotado al repo `or27`) de corridas de GitHub Actions CI, logs de fallos y PRs de Dependabot.
   - **Prioridad B (Selectivos de alto valor según flujo):** activar `frontend-design@claude-plugins-official` (ya instalado pero `disabled`) en generación de UIs Full-Stack; `markitdown-mcp` (Microsoft OSS, conversión limpia Office/PDF → Markdown); marketplace oficial `claudeai-claude-science` (complemento de los 8 MCPs científicos ya instalados); `terraform@claude-plugins-official` para IaC GCP; y `skill-creator` + `claude plugin eval` para empaquetar y evaluar contratos propios de OR27.
   - **Descartados explícitamente por redundancia o *token bloat* en OR27:** `sequential-thinking` (obsoleto frente a `thinkingTokens` nativos de Claude 5.6 / Fable 5.2), MCPs genéricos de `filesystem`/`bash`/`sqlite` (rompen Zero-Trust), `memory`/`qdrant` locales (OR27 ya opera Cloud SQL `pgvector` 768d + FTS híbrido) y SaaS externos de trazas como `langfuse`/`dash0` (OR27 ya exporta OTel GenAI nativo a Cloud Trace, Cloud Monitoring y BigQuery FOCUS). **Regla operativa:** mantenerlos desactivados en el perfil global por defecto y cargarlos solo por lista blanca efímera `--strict-mcp-config --mcp-config` según la estrategia de cada tarea.
6. **Tríada Frontera Tri-Proveedor e Investigación de Adiciones para OpenAI/Codex (Integrada formalmente en [PLAN_ITERACION_7.md](PLAN_ITERACION_7.md)):**
   - **En el plan unificado:** compatibilidad SemVer `codex >= 0.179.0`, activación de `gpt-6.3-astra`, `gpt-6.2-sol` (`500k` `Ultrafast`), `gpt-6.1-terra` (`500k` visual) y `gpt-6-luna` con esfuerzo dinámico, consenso 2-de-3 tri-proveedor (`Google` vs. `Anthropic` vs. `OpenAI`), doble auditoría `claude ultrareview` + `codex review`, FinOps tri-suscripción y aprovechamiento del pool de **\$200 USD/mes de créditos OpenAI API** (`Batch API -50 %` + `Responses API` con tope preventivo en `\$190 USD/mes` y prohibición de `Vector Stores > 1 GB`).
   - **Adiciones específicas de alto valor para OpenAI/Codex en OR27:** (a) paridad de perfiles MCP efímeros (`-p p1_investigacion` con `context7` + `markitdown-mcp` + 8 MCPs científicos, y `-p p3_gcp` con Google `mcp-toolbox` + `developerknowledge` + `github` solo lectura) aprovechando `mcp_lazy_stdio_startup` y `code_mode_host` de Codex `0.179.0`; (b) aprovechamiento de las 19 plantillas ejecutivas locales de `openai-templates 0.1.1` (`.xlsx/.pptx/.docx`) y patrones de `visualize 1.1.1`; (c) skills compartidos `.agents/skills/` (`or27-contracts`, `sec-review`) + política `execpolicy` (`or27_readonly.rules`) y exclusión recomendada en Windows Defender detectada por `codex doctor`.
7. **Incorporación del 4to Pilar Independiente — Moonshot Kimi Allegro (\$99/mes · `K3.1 Pro Highspeed` `1.05M` ctx) y Adiciones para Kimi Code (Integrada formalmente en [PLAN_ITERACION_7.md](PLAN_ITERACION_7.md)):**
   - **Desbloqueo técnico en OR27:** resolver `~/.kimi-code/bin/kimi.exe`, retirar el bloqueo artificial por `~/.kimi-code/mcp.json` usando aislamiento explícito `--agent-file` (`tools: []`), migrar de `-p <argv>` a **`kimi acp` (JSON-RPC por `stdin/stdout`)** para aprovechar el **1.05M de contexto real** y datos sensibles, activar `kimi-code/k3.1-pro-highspeed` + `kimi-for-coding` (retirando `k3`/`k3-256k` expirados el 18-dic) y sumar `"kimi"` como 4ta suscripción plana en `inventario/precios_modelos.json` (`desembolso_neto_usd = $0.00`).
   - **Especialización y adiciones de alto valor para Kimi:** (a) estrategia/skill **`or27-3d-web` (Three.js / WebGL / React Three Fiber / simulaciones 3D)** explotando la fortaleza RL espacial de `K3.1 Pro` desplegada en el Sandbox `/preview/{id}/` de Cloud Run; (b) compartir `.agents/skills/` vía `--skills-dir` / `extra_skill_dirs` (un solo estándar `SKILL.md` para Claude, Codex y Kimi); (c) perfiles `--agent-file` por estrategia (`P0` puro vs. `P1` con 8 MCPs científicos + `context7` + `markitdown-mcp` + `moonshot_search`/`fetch`); y (d) si se despliega `Kimi Claw` para mensajería móvil, autenticarlo contra OR27 mediante una **Virtual API Key (`or27_vk_*`)** sin credenciales GCP.
8. **Incorporación de la 5ta Suscripción Plana — QwenCloud AI Token Plan (`qwen 0.30.8+` · 3 Familias Adicionales: `Qwen 4` + `DeepSeek V4` + `GLM 5.3`) y Adiciones para Qwen Code (Integrada formalmente en [PLAN_ITERACION_7.md](PLAN_ITERACION_7.md)):**
   - **Desbloqueo técnico en OR27:** compatibilidad SemVer `qwen >= 0.30.8` en `app/proveedores.py`, corrección del fallo `rc=55` (`FatalBudgetExceededError`) en `qwen4-max` y `qwen3.8-max` añadiendo `--approval-mode plan --core-tools structured_output`, streaming en vivo `--output-format stream-json --include-partial-messages`, `--fallback-model`, tercera auditoría no interactiva `qwen review run --json` en `G2+` y registro de `"qwen"` como 5ta suscripción plana (`desembolso_neto_usd = $0.00`) en `inventario/precios_modelos.json` (habilitando **7 familias frontera independientes** en OR27).
   - **Adiciones específicas de alto valor para Qwen Code:** (a) paridad de perfiles MCP efímeros `--mcp-config` + `--allowed-mcp-server-names` para `P1` (8 MCPs científicos + `context7` + `markitdown-mcp`, hoy Qwen tiene 0 MCPs) y `P3` (Google `mcp-toolbox` / `developerknowledge`); (b) activar `--experimental-lsp` (`Pyright` + `TypeScript`) y compartir `.agents/skills/` vía `qwen extensions` cross-marketplace; y (c) limpieza en `~/.qwen/` de las 6 rutas antiguas `coding-intl` con `401` (desbloqueando `qwen3.7-plus` `1M` ctx) y de los ~700 archivos residuales `.openai-logs-cleanup-*`.
9. **Propuesta de Incorporación de la 6ta Suscripción Plana — Z.ai GLM Coding Plan (`opencode 1.19.3+` · `GLM-5.4` Loop Transformer `1M/128k` Multimodal) y Adiciones para GLM/OpenCode (Pendiente de validación del usuario para integrar en [PLAN_ITERACION_7.md](PLAN_ITERACION_7.md)):**
   - **Desbloqueo técnico y FinOps en OR27:** activar `zai-coding-plan/glm-5.4` (titular multimodal `1M/128k` Loop Transformer) y `zai-coding-plan/glm-5.3` junto a `glm-5.3-flash` con bloqueo estricto de `zai/*` Pay-as-You-Go, redundancia cruzada de doble nube para la familia `glm` (`Z.ai directo` ↔ `QwenCloud glm-5.3`), SemVer `opencode >= 1.19.3` en `app/cli_adicionales.py`, extracción real de `step_finish.tokens` (`input`, `output`, `reasoning`, `cache.read/write`) hacia `guardar_uso_ultima_llamada`, mapeo dinámico de `--variant <low|high|max>` + adjuntos `-f`, y alta de `"opencode"` (`zai-coding-plan`) como 6ta suscripción plana (`desembolso_neto_usd = $0.00`) con tarifas oficiales `docs.z.ai` en `inventario/precios_modelos.json`.
   - **Adiciones específicas de alto valor para GLM / OpenCode:** (a) montaje efímero en `P1` (`investigacion_verificada`) de los **4 MCPs oficiales incluidos en el GLM Coding Plan**, en especial **`zread`** (`api.z.ai/api/mcp/zread/mcp`, inspección de estructura, código e issues de repositorios públicos de GitHub sin clonarlos en disco, reutilizable transversalmente en `P1`) + `web_search_prime` + `web_reader`, y `@z_ai/mcp-server` (Vision) como apoyo visual en `G2-UI`; (b) perfiles efímeros por proceso mediante `OPENCODE_CONFIG_CONTENT` (*Zero Context Bloat*) compartiendo `.agents/skills/` entre los 5 CLIs (`claude`, `codex`, `kimi`, `qwen`, `opencode`); y (c) actualización de `~/.config/opencode/opencode.jsonc` de los modelos retirados `glm-5.2`/`glm-4.7` a `zai-coding-plan/glm-5.4` y `glm-5.3-flash`, manteniendo descartado `@guizmo-ai/zai-cli 0.3.5`.

---

## 7. Guía Rápida de Demostración para Entrevistas de AI Solutions Architect

1. **FinOps y Observabilidad de Tokens en Vivo:** abrir `#finops` en la UI → mostrar el catálogo versionado (`precios_modelos.json` sin precios fijos en código), la diferencia FOCUS entre *Costo Equivalente API Pay-as-You-Go* y *Desembolso Neto* + *Ahorro Ultra*, descargar el **Showback CSV (FOCUS)**, pulsar **Conciliar BigQuery** (`or27_finops.v_focus_1_1` con `maximumBytesBilled=50 MiB`) y activar momentáneamente **`Enforcement activo`** para enseñar cómo al 80 % degrada de `Opus`/`Carbon` a `Haiku`/`Flash` manteniendo revisor de familia independiente y al 100 % corta antes de invocar al modelo.
2. **Gobierno de API Keys y Secret Manager a Escala:** mostrar `POST /api/gobierno/claves` (`HMAC-SHA256` con *pepper* en Secret Manager `or27-vk-hmac-pepper` con caché TTL 15 min), ejecutar una **rotación dual sin caída** (`POST /api/gobierno/claves/{id}/rotar`), probar un rechazo `HTTP 403` por `allowed_models` y un `HTTP 429` con `Retry-After` por RPM/TPM, y consultar la correlación forense en `GET /api/gobierno/auditoria`.
3. **Seguridad Zero-Trust, DLP y Cumplimiento Inmutable:** mostrar las 4 Service Accounts segregadas con *impersonation* efímera (`or27-runner-exec` con 0 IAM en `UID 65534`), el sandbox privado Cloud Run `--no-allow-unauthenticated` con proxy OIDC (`X-Serverless-Authorization`), el escudo `nonce` + Cloud DLP con tope mensual de bytes en `app/seguridad_llm.py`, la verificación matemática de la cadena hash en `GET /api/tareas/{id}/integridad-auditoria` y el perímetro de referencia [vpc_sc_referencia.yaml](infra/vpc_sc_referencia.yaml).

---

### Regla de mantenimiento continuo para próximas sesiones
Cada vez que en el chat se tome una nueva decisión arquitectónica, se resuelva un incidente, se ajuste una política o surja una nueva idea de producto/entrevista, se añadirá una entrada fechada en la **Sección 5** (y un `ADR-0XX` en la **Sección 3** si cambia arquitectura) dentro del mismo commit o cierre de sesión.
