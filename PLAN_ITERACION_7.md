# Plan de Iteración 7 · Cuarteto Frontera Multi-Nube en OR27: Google AI Ultra 20x + Claude Max (`max_5x`) + ChatGPT Pro (\$200/mes) + Kimi Allegro (\$99/mes) y Ecosistema Oficial MCP/LSP/DevSecOps

**Fecha:** 2026-12-21  
**Base actual:** OR27 v4.3 Enterprise GenAI (`or27-lab-2026`, `us-central1`) · **GitHub Actions CI 100 % en verde (`24/24` suites offline + Eval Gate + Caos MAST + UI)**  
**Documento de origen:** [MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md) (*Sección 2: Inventarios vivos verificados de Google AI Ultra 20x [`agy 1.6.1`], Claude Max `max_5x` [`claude 2.1.354`], ChatGPT Pro \$200/mes [`codex 0.179.0`] y Kimi Allegro \$99/mes [`kimi 2.10.0`] + Sección 6: Curaduría Grupo A y Grupo B*)  
**Estado de este plan:** **Plan unificado del Cuarteto Frontera guardado en espera de nuevas suscripciones o aprobación de ejecución (cero código runtime ni archivos JSON de inventario modificados todavía).**

---

## 1. Principios Rectores e Invariantes Intocables

1. **Cero secretos y cero PII (`AGENTS.md`):**
   - Jamás escribir correos electrónicos, UUIDs de organización, tokens OAuth, PATs de GitHub, tokens `setup-token` ni llaves `sk-*` en el repositorio, en los tests, en los documentos ni en los logs.
   - Toda credencial externa requerida por puentes opcionales de créditos API o CI (**\$100 USD/mes Claude API**, **\$200 USD/mes OpenAI API** o **PAT *fine-grained* de solo lectura para `github-mcp-server`**) vivirá exclusivamente en **Google Cloud Secret Manager** (`or27-anthropic-api-credits-key`, `or27-openai-api-credits-key`, `or27-github-readonly-pat`), leída con caché TTL de 15 min por `app/secretos_gcp.py` y auditada en `credential_audit_log`. Los MCPs de Google Cloud se autentican exclusivamente por **IAM / OAuth efímero**.
2. **Arquitectura *Zero Context Bloat* en todos los CLIs (`claude`, `codex` y `kimi`):**
   - Instalar las extensiones de **Grupo A** y **Grupo B** no debe inflar el prompt de sistema ni quemar cuota en tareas ordinarias.
   - OR27 mantiene por defecto el perfil **`P0` (cero MCPs y cero herramientas de host)** en `claude` (`--tools "" --strict-mcp-config`), en `codex` (`--ephemeral --ignore-user-config -s read-only --disable ...`) y en `kimi` (`--agent-file` con `tools: [], subagents: []`), montando dinámicamente en `/tmp` solo los **2 a 4 conectores exactos** que requiera la estrategia activa (`--mcp-config <perfil.json>` en Claude, `-p <perfil>.config.toml` con `code_mode_host` en Codex y `--agent-file <perfil>.md` en Kimi).
3. **Arbitraje inteligente de las 4 suscripciones planas pagadas (Google AI Ultra 20x + Claude Max `max_5x` + ChatGPT Pro \$200 + Kimi Allegro \$99):**
   - El modo FinOps predeterminado permanece inamovible en **`simulacion_paralela`**: las rutas `"agy"`, `"claude"`, `"codex"` y `"kimi"` registran `desembolso_neto_usd = $0.00` y jamás se frenan por topes simulados Pay-as-You-Go.
   - **Complementariedad física de cuotas:** **ChatGPT Pro \$200** (bolsa semanal sin topes de 5 h + `gpt-6.2-sol Ultrafast`) y **Google AI Ultra 20x** absorben cargas continuas de alto volumen, mientras que los protectores suaves de ventana móvil de 5 horas resguardan tu cupo interactivo personal de **Claude Max (`Fable 5.2` / `Opus 5.6`)** y el multiplicador `2x` de **Kimi Allegro (`K3.1 Pro Highspeed`, conmutando suavemente a `K3.1 Pro` `1x` cuando convenga)**.
4. **Frontera Zero-Trust para Almacenamiento y Agentes Externos (`100 GB OpenAI`, `50 GB Kimi Web` y `Kimi Claw`):**
   - **GCS + Cloud SQL `pgvector` + Google Drive 30 TB** permanecen como el único almacén autoritativo con API REST completa; `/v1/files` de OpenAI se usa solo como staging efímero gratuito (`$0.00`) con borrado inmediato (bloqueando crear `Vector Stores > 1 GB`).
   - Si despliegas **`Kimi Claw`** (OpenClaw 24/7 en la nube de Moonshot conectado a Telegram/WhatsApp), **jamás recibirá credenciales de Google Cloud**: solo podrá comunicarse con OR27 mediante una **Virtual API Key (`or27_vk_*`)** acotada por RBAC, cuotas RPM/TPM y pausa HITL durable `esperando_aprobacion`.
5. **Cero precios fijos en código y confinamiento de ejecución (`G0 → G1 → G2`):**
   - Todas las tarifas de referencia viven únicamente en **`inventario/precios_modelos.json`** (protegido por AST en `app/verificar_finops.py`).
   - Toda ejecución de código generado ocurre aislada en **Cloud Run (`UID 65534`, 0 IAM)**, **Vertex AI Sandbox** o **Google Colab MCP**, y todo contenido externo MCP pasa por el escudo `<datos_no_confiables_or27 nonce="...">` y el redactor PII L1.
6. **Commits atómicos, paridad Windows/Linux y CI siempre en verde:**
   - Mantener en verde `node --check app/ui.js`, `python -X utf8 -B -m evaluacion.eval_gate` y `python -X utf8 -B -m app.ejecutar_pruebas`, actualizando [MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md), [README.md](README.md) y [PLAN_MAESTRO_OR27.md](PLAN_MAESTRO_OR27.md).

---

## 2. Mapa Arquitectónico del Cuarteto Frontera (`Google` + `Anthropic` + `OpenAI` + `Moonshot Kimi` + \$400/mes en Créditos)

| Pilar / Origen | Recurso Verificado | ¿Para qué tareas en OR27? | ¿En qué flujo / compuerta entra? | Gobierno, Seguridad y Costo |
|---|---|---|---|---|
| **1. Google AI Ultra 20x (`agy 1.6.1+`)** | **`Gemini 4 Carbon / Neon / Helium / Hydrogen`** + **Vertex Multimodal** + **Colab GPU** + **Drive 30 TB** | Planificación, producción políglota masiva, imagen/audio/embeddings y cómputo GPU NVIDIA | **Pilar 1 del Cuarteto** + ejecución aislada en `or27-lab-2026` | Cuota 20x + \$100/mes créditos GCP; \$0 neto |
| **2. Claude Max `max_5x` (`claude 2.1.354+`)** | **`claude-fable-5-2`**, **`claude-opus-5-6`**, **`claude-sonnet-5-6`**, **`claude-haiku-5-5`** (`1M` / `128k` / caché `1 h`) | Razonamiento profundo extremo (`Fable 5.2`), repositorios de `1M` con `128k` de salida continua y revisión adversarial | **Pilar 2 del Cuarteto** + Árbitro Supremo en alta entropía y rescate en ronda $\ge 2$ | Protector suave ventana 5 h / 50 % semanal + caché 1 h (`-80 %`); \$0 neto |
| **3. ChatGPT Pro \$200 (`codex 0.179.0+`)** | **`gpt-6.3-astra`** (`272k/872k`, esfuerzos hasta `ultra`/`persistent`, `text/image/audio`), **`gpt-6.2-sol`** (**`500k` `Ultrafast`**), **`gpt-6.1-terra`** (`500k` visual), **`gpt-6-luna`** | Caballo de batalla diario ultrarrápido de `500k` sin tope de 5 horas (`Sol Ultrafast`), arquitectura frontera (`Astra`) e inspección UI (`Terra`) | **Pilar 3 del Cuarteto** + absorción de ráfagas sin topes de 5 horas | Bolsa semanal Pro 200 + esfuerzos dinámicos por rol; \$0 neto |
| **4. Kimi Allegro \$99 (`kimi 2.10.0+` vía `kimi acp`)** | **`k3.1-pro-highspeed`** y **`k3.1-pro`** (**2.8T MoE**, **`1.05M` ctx**, `image_in` + **`video_in`**), **`kimi-for-coding`** (**K2.8** `1.05M`), **`kimi-for-coding-highspeed`** (`256k`) | **Modelado y Apps 3D Web (`Three.js`/WebGL/simulaciones)**, auditoría financiera/código de `1.05M` tokens a alta velocidad (`7.48 s`) y análisis de video `.mp4` | **Pilar 4 del Cuarteto** + **Carril Especialista `web_3d_interactiva`** + transporte `kimi acp` por `stdin` (0 exposición `argv`) | 5x créditos Allegro (guarda suave `2x` → `1x` entre `highspeed` y `k3.1-pro`); \$0 neto |
| **Auditoría Cloud Dual (Max + Pro)** | **`claude ultrareview --json --no-post`** + **`codex review`** (`codex-auto-review`) | Doble auditoría adversarial de bugs sutiles, condiciones de carrera, lógica y seguridad | **Compuerta `G2+ Dual Cloud Review`** sobre *worktree* temporal limpio | Redacción previa L1 de secretos/PII + `execpolicy` solo lectura; \$0 neto |
| **Grupo A.1 (UI, E2E & WebGL 3D)** | **`playwright@claude-plugins-official`** + **`chrome-devtools-mcp`** | Prueba funcional, visual y de contexto `<canvas>`/WebGL 3D (`0 console.error`, formularios, móvil/escritorio) | **Compuerta `G2-UI`** contra el Sandbox privado `http://127.0.0.1:8765/preview/{id}/` | Filtro anti-SSRF estricto a `127.0.0.1:8765/preview/*`; \$0 neto |
| **Grupo A.2 (DevSecOps)** | **`semgrep`** + **`security-guidance`** + **`42crunch-api-security-testing`** | Escaneo determinista SAST OWASP Top 10 (SQLi, XSS, JWT, SSRF, `pickle`) y contratos `/openapi.json` | **Compuerta `G2-Sec`** en milisegundos antes de aprobar código o APIs REST | Análisis estático local sin exfiltrar código; \$0 neto |
| **Grupo A.3 + B.8 (GCP & IaC)** | **Suite Oficial Google Cloud MCP** (`developerknowledge`, `googleapis/mcp-toolbox`, `BigQuery`, `Cloud SQL`, `Observability`) + **`terraform`** | Analítica SQL de solo lectura sobre `or27_finops.v_focus_1_1` y `or27-pg-central`, diagnóstico OTel/SLOs y validación IaC `hashicorp/google` | **Perfil Confinado `P3` (`gcp_arquitectura_diagnostico`)** | IAM OAuth efímero + queries parametrizadas `SELECT` (`<= 50 MiB` BQ); \$0 neto |
| **Grupo A.4 + B.6 + Plantillas + 3D** | **`pyright-lsp`** + **`typescript-lsp`** + **`frontend-design`** + **`openai-templates` / `visualize`** + **`or27-3d-web`** | Tipado estático instantáneo (`-80 %` tokens), UIs Full-Stack modernas, escenas 3D interactivas y entregables Office ejecutivos | **Perfiles `P0-Web`, `P0-3D` y `P0-Office`** | Análisis estático local y plantillas/skills locales; \$0 neto |
| **Grupo A.5 (CI/CD)** | **`github@claude-plugins-official`** (`github-mcp-server`) | Diagnóstico de workflows de GitHub Actions (`OR27 CI`, `runners-cd.yml`) y PRs de Dependabot | Extensión de solo lectura en **Perfil `P3`** | PAT *fine-grained* **solo lectura** (repo `or27`) en Secret Manager; \$0 neto |
| **MCPs Existentes + Grupo B.7** | **8 MCPs científicos** (ya en Claude, Codex y Kimi) + **`claudeai-claude-science`** + **`markitdown-mcp`** + **`context7`** + **`moonshot_search/fetch`** | Revisiones sistemáticas con DOIs reales, búsqueda técnica autenticada y conversión limpia Office/PDF → Markdown | **Perfil Confinado `P1` (`investigacion_verificada`)** en Claude, Codex y Kimi | Solo lectura + escudo `nonce` anti-*prompt injection*; \$0 neto |
| **Grupo B.8 (Skills Cross-Agent)** | **`.agents/skills/`** (`or27-contracts`, `sec-review`, `or27-3d-web`) + **`skill-creator` / `claude plugin eval`** | Un único repositorio de skills `SKILL.md` compartido simultáneamente por **Claude Code, Codex CLI y Kimi Code** | **Proceso LLMOps Cross-Agent** | Validado con `claude plugin eval` y pruebas offline; \$0 neto |
| **Conectores `claude.ai` + `Kimi Claw`** | **`Gmail`, `Google Calendar`, `Google Drive`, `Claude Docs`** + disparador opcional **`Kimi Claw` (`or27_vk_*`)** | Productividad ejecutiva personal conectada y recepción segura opcional de encargos móviles 24/7 sin llaves GCP | **Perfil Confinado `P2` (`ejecutivo_personal`, *opt-in*) + Broker Virtual Keys** | Redacción PII L1 + escudo `nonce` + pausa HITL `esperando_aprobacion`; \$0 neto |
| **Bolsas API (\$100 Claude + \$200 OpenAI)** | **Anthropic `Citations API` + `Message Batches (-50 %)`** y **OpenAI `Responses API` + `Batch API (-50 %)`** | Dictámenes forenses sobre PDFs con citas exactas, razonamiento asíncrono `background` y baterías nocturnas `evaluacion/` / `pass^5` | **Evidencia Forense + Motor Nocturno de Evaluación Masiva** | Llaves en **Secret Manager** + topes duros (**`\$95`** Claude / **`\$190`** OpenAI = \$0 tarjeta) |

---

## 3. Plan Detallado de Implementación en 4 Etapas (12 Capacidades Atómicas)

---

### ETAPA 7.1 · Activación del Cuarteto Frontera (`Claude 5.6/Fable` + `Codex GPT-6.3/Sol` + `Kimi K3.1 Highspeed ACP` + `Gemini 4`), LSPs, Diseño/3D y FinOps Cuádruple *(Prioridad #1)*

#### Capacidad 7.1.1 — Adaptadores Resilientes SemVer (`claude >= 2.1.354`, `codex >= 0.179.0`, `kimi >= 2.10.0` vía `kimi acp`), Streaming SSE, Caché 1 h y LSPs
- **Qué se construye e instala:**
  1. **`claude` en `app/proveedores.py` e `inventario/claude-qwen.json`:**
     - Compatibilidad SemVer `>= 2.1.354`, canónicos `claude-opus-5-6`, `claude-sonnet-5-6`, `claude-fable-5-2` y `claude-haiku-5-5` con validación gobernada por serie, `--effort` contextual, `--exclude-dynamic-system-prompt-sections` (caché efímera de 1 h) y streaming NDJSON hacia SSE.
  2. **`codex` en `app/cli_principales.py`, `inventario/adicionales.json` e `inventario/perfiles_principales.json`:**
     - Compatibilidad SemVer `>= 0.179.0`, activación de **`gpt-6.3-astra`**, **`gpt-6.2-sol`** (`500k` `Ultrafast`), **`gpt-6.1-terra`** (`500k` visual) y **`gpt-6-luna`**, esfuerzo dinámico por rol (`low` a `ultra`/`persistent`) y streaming JSONL a SSE.
  3. **`kimi` en `app/cli_principales.py`, `app/proveedores.py`, `inventario/kimi-vibe-grok.json` e `inventario/perfiles_principales.json`:**
     - Resolución automática de `~/.kimi-code/bin/kimi.exe` en Windows + compatibilidad SemVer `>= 2.10.0`.
     - **Eliminación del autobloqueo por presencia de `~/.kimi-code/mcp.json`**, garantizando aislamiento en `P0` mediante perfil explícito `--agent-file` (`tools: [], subagents: []`).
     - **Cliente ligero `kimi acp` (JSON-RPC 2.0 sobre `stdin`/`stdout`):** envía prompts de hasta **`1,048,576` tokens** + imágenes (`image: true`) + `embeddedContext` por `stdin` sin pasar texto por `argv` (eliminando el límite Windows de `32k` caracteres y retirando `"kimi"` de `CLIS_ARGV_PROMPT` para habilitar su uso seguro en tareas sensibles), conservando fallback limpio.
     - Activación de **`kimi-code/k3.1-pro-highspeed`**, **`kimi-code/k3.1-pro`**, **`kimi-code/kimi-for-coding`** (K2.8 Preview) y **`kimi-code/kimi-for-coding-highspeed`** (K2.7), limpiando `k3` y `k3-256k` expirados el 18-dic.
  4. **LSPs, Diseño Frontend y Plantillas Ejecutivas (Grupo A.4 + Grupo B.6 + OpenAI Templates):**
     - Instalar **`pyright-lsp@claude-plugins-official`** y **`typescript-lsp@claude-plugins-official`**, reactivar **`frontend-design@claude-plugins-official`** en tareas `web_poliglota` e integrar guías ejecutivas de diseño Office (`openai-templates` / `visualize`).
- **Cómo se prueba:** suite offline `app/verificar_cuarteto_frontera.py` validando SemVer `>=` en `claude`, `codex` y `kimi`, handshake y transporte JSON-RPC `kimi acp` por `stdin` con >100k caracteres simulados (0 exposición en `argv`), esfuerzos dinámicos y streaming SSE.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.1.2 — Orquestación Cuádruple (`Google` ↔ `Anthropic` ↔ `OpenAI` ↔ `Moonshot`), Estrategia `3D Web` y Directorio Único `.agents/skills/`
- **Qué se construye e instala:**
  1. **En `app/selector.py`, `app/autonomia.py`, `app/estrategias.py`, `app/motor.py` y `app/informe.py`:**
     - **Independencia física cuádruple y arbitraje de cuotas:** rotación y revisión cruzada sobre las **4 familias y nubes independientes (`gemini`, `claude`, `openai`, `kimi`)** con `CircuitBreaker` en $0\text{ ms}$, consenso multi-proveedor sin empates y árbitro supremo `claude-fable-5-2` / `gpt-6.3-astra (ultra)` / `k3.1-pro` en alta entropía ($H > 0.90$) y rescates de Ronda $\ge 2$.
     - **Nueva estrategia especialista `web_3d_interactiva` en `app/estrategias.py`:** detecta encargos de modelado/escenas 3D web (`Three.js`, `WebGL`, `React Three Fiber`, `GLTF`, visualizadores espaciales o simulaciones físicas), priorizando **`kimi:kimi-code/k3.1-pro-highspeed`** y desplegando el resultado en el Sandbox privado de Cloud Run (`/preview/{id}/`).
     - Aprovechamiento de entradas `500k–1.05M` y salidas continuas `128k` sin fragmentación artificial.
  2. **Repositorio Unificado `.agents/skills/` compatible con Claude, Codex y Kimi + Evaluación A/B (`skill-creator` + `claude plugin eval`):**
     - Instalar **`skill-creator@claude-plugins-official`** y publicar en `.agents/skills/` tres skills compartidos por los 3 CLIs (`--skills-dir`): **`or27-contracts`** (`HOST`/`PORT`/`DB_PATH` de Cloud Run Preview, reglas FinOps y Zero-Trust), **`sec-review`** (reglas OWASP) y **`or27-3d-web`** (arquitectura limpia `Three.js`/WebGL autocontenida para Cloud Run Preview), validados con `claude plugin eval`.
- **Cómo se prueba:** pruebas offline verificando rotación entre las 4 familias, activación automática de `web_3d_interactiva` hacia `k3.1-pro-highspeed`, consenso multi-proveedor y carga de `.agents/skills/` en los 3 adaptadores.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.1.3 — FinOps Paralelo de 4 Suscripciones Planas (`Ultra 20x + Max 5x + Pro 200 + Allegro 99`) y Protectores Suaves de Cuota
- **Qué se construye:**
  - En **`inventario/precios_modelos.json`** y **`app/finops.py`**:
    - Añadir tarifas oficiales de lista para `claude-opus-5-6`, `claude-sonnet-5-6`, `claude-fable-5-2`, `gpt-6.2-sol`, `gpt-6.1-terra`, `kimi-code/k3.1-pro` (`$2 / $10` por 1M), `kimi-code/k3.1-pro-highspeed` (`$4 / $20` por 1M) y `kimi-code/kimi-for-coding`.
    - Registrar `"agy"`, `"claude"`, `"codex"` y `"kimi"` como rutas cubiertas por suscripción plana (`desembolso_neto_usd = $0.00`), desglosando en `#finops` y en Showback FOCUS el ahorro generado por cada una de tus 4 suscripciones.
    - Protectores suaves de ventana interactiva: resguarda tanto la ventana de 5 h / cupo semanal de `Fable 5.2` (Claude Max) como el consumo `2x` de `K3.1 Pro Highspeed` (Kimi Allegro, conmutando suavemente llamadas automáticas a `K3.1 Pro` `1x`, `GPT-6.2 Sol Ultrafast` o `Gemini 4 Carbon` cuando se acerque al margen de reserva personal, sin bloquear jamás elecciones explícitas tuyas).
- **Cómo se prueba:** prueba AST de cero flotantes en `app/finops.py`, contabilidad FOCUS de las 4 suscripciones y regresiones de ambos protectores suaves de cuota.
- **Costo mensual de operación:** **USD \$0.00**.

---

### ETAPA 7.2 · Compuertas Deterministas, Validación 3D/WebGL y Doble Auditoría Cloud (`G2-Sec`, `G2-UI` y `G2+ Dual Review`)

#### Capacidad 7.2.1 — Compuerta `G2-Sec`: Seguridad Estática SAST (`semgrep` + `security-guidance`) y Contratos API (`42crunch`)
- **Qué se instala y construye (Grupo A.2):**
  - Instalar **`semgrep@claude-plugins-official`**, **`security-guidance@claude-plugins-official`** y **`42crunch-api-security-testing@claude-plugins-official`**.
  - Módulo **`app/verificacion_seguridad_codigo.py`** integrado en `G2`: escanea determinísticamente Python, TypeScript/JS, SQL, HTML y esquemas `/openapi.json` contra OWASP Top 10 y OWASP API Security antes de aprobar entregas, enviando `g2_sec_report.json` a `corregir()` ante hallazgos `CRITICAL`/`HIGH`.
- **Cómo se prueba:** payloads sintéticos vulnerables (SQLi, XSS, `pickle`, JWT débil, OpenAPI inseguro) verificados offline.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.2.2 — Compuerta `G2-UI`: Verificación Visual, E2E y `<canvas>`/WebGL 3D en Navegador Real (`playwright` + `chrome-devtools-mcp`)
- **Qué se instala y construye (Grupo A.1 + Validación 3D Web):**
  - Instalar **`playwright@claude-plugins-official`** y **`chrome-devtools-mcp@claude-plugins-official`**.
  - Verificador **`app/verificacion_ui_preview.py`** apuntando estrictamente al túnel privado `http://127.0.0.1:8765/preview/{id}/` (lista blanca anti-SSRF): recorre el árbol DOM de accesibilidad en escritorio y móvil, prueba formularios, exige `0 console.error` / `0 HTTP 5xx`, verifica inicialización válida de `<canvas>` / escena WebGL cuando la estrategia es `web_3d_interactiva`, captura screenshot PNG y permite dictamen visual cruzado (`gpt-6.1-terra`, `k3.1-pro` o `gemini-3.1-pro-preview`).
- **Cómo se prueba:** pruebas offline del filtro anti-SSRF, captura de errores JS / WebGL / `HTTP 500` sobre servidor local efímero y generación de `g2_ui_report.json`.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.2.3 — Compuerta `G2+ Dual Cloud Review`: `claude ultrareview` + `codex review` (`codex-auto-review`)
- **Qué se construye:**
  - Módulo **`app/auditoria_cloud_codigo.py`** que ejecuta en paralelo o secuencia ambos motores cloud de auditoría sobre un *worktree* Git efímero limpio de secretos/PII (con `execpolicy` `or27_readonly.rules` en Codex): **`claude ultrareview --json --no-post --trust-workspace`** (`bugs.json`) + **`codex review --uncommitted`**, priorizando hallazgos confirmados para `corregir()`.
- **Cómo se prueba:** pruebas offline de fusión/deduplicación de hallazgos, redacción PII previa y degradación limpia ante timeout.
- **Costo mensual de operación:** **USD \$0.00**.

---

### ETAPA 7.3 · Perfiles MCP Confinados Zero-Bloat en Claude, Codex y Kimi: Ciencia/Docs (`P1`), GCP/IaC (`P3`) y CI (`GitHub`)

#### Capacidad 7.3.1 — Perfil Confinado `P1` (`investigacion_verificada`) Paritario en Claude, Codex (`code_mode_host`) y Kimi (`--agent-file` + `moonshot_search/fetch`)
- **Qué se instala y construye (Grupo B.7 + 8 MCPs científicos + `context7` en los 3 CLIs):**
  - Registrar **`claudeai-claude-science`**, instalar **`markitdown-mcp`** (conversión local limpia `.docx/.pptx/.xlsx/.pdf` → Markdown) y habilitar paridad de **`context7`** + **`markitdown-mcp`** + los **8 MCPs científicos** en perfiles efímeros de solo lectura para los 3 CLIs (`mcp_p1.json` en Claude, `p1.config.toml` en Codex y `kimi_p1_science.md` con `moonshot_search`/`moonshot_fetch` en Kimi), además de soportar inspección multimodal de grabaciones `.mp4`/`.webm` (`video_in`) en Kimi K3.1 Pro para depuración visual.
  - Bloqueo automático en `G0` si `contiene_sensibles=True` y escudo `<datos_no_confiables_or27 nonce="...">`.
- **Cómo se prueba:** pruebas offline de generación de perfiles `P1` para los 3 CLIs, conversión Markdown y neutralización de *prompt injection*.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.3.2 — Perfil Confinado `P3` (`gcp_arquitectura_diagnostico`): Suite Oficial Google Cloud MCP (`mcp-toolbox`, `BigQuery`, `Cloud SQL`, `Developer Knowledge`, `Observability`) + `terraform`
- **Qué se instala y construye (Grupo A.3 + Grupo B.8):**
  - Configurar **Google Developer Knowledge MCP (`https://developerknowledge.googleapis.com/mcp`)**, **`googleapis/mcp-toolbox`** (`infra/mcp_toolbox_or27_readonly.yaml` con consultas SQL parametrizadas `SELECT` autenticadas por IAM sobre `or27_finops.v_focus_1_1` [`<= 50 MiB`] y `or27-pg-central`), **Google Cloud Observability MCP** y **`terraform@claude-plugins-official`**.
- **Cómo se prueba:** validación estática de `infra/mcp_toolbox_or27_readonly.yaml` (solo `SELECT`, tope `50 MiB`, cero credenciales fijas) y activación exclusiva en perfil `P3`.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.3.3 — Gobierno CI/CD con `github` MCP (Solo Lectura) y Panel UI del Cuarteto Frontera (`#nueva`, `#inventario`, `#finops`)
- **Qué se instala y construye (Grupo A.5 + UI):**
  - Configurar **`github@claude-plugins-official`** (`github-mcp-server` en solo lectura sobre el repo `or27` con PAT *fine-grained* en Secret Manager) para diagnosticar GitHub Actions CI y PRs de Dependabot.
  - Actualizar **`app/index.html`**, **`app/ui.js`** y **`app/style.css`**:
    - Selector unificado del **Cuarteto Frontera** (`Gemini 4` · `Claude 5.6 / Fable 5.2` · `GPT-6.3 Astra / GPT-6.2 Sol Ultrafast / Terra` · `Kimi K3.1 Pro Highspeed / K3.1 Pro`), selector de estrategias/perfiles (`Estándar P0`, `3D Web Interactivo`, `Investigación P1`, `Arquitectura GCP & CI P3`, `Ejecutivo Personal P2 · HITL`) y compuertas (`G2-Sec`, `G2-UI`, `G2+ Dual Cloud Review`).
    - Vista **`#finops`** mostrando el ahorro desglosado de las **4 suscripciones planas** y el estado de las **3 bolsas mensuales de créditos (\$100 GCP + \$100 Claude API + \$200 OpenAI API = \$400 USD/mes)**.
- **Cómo se prueba:** `node --check app/ui.js` y pruebas integrales DOM/API sin regresiones.
- **Costo mensual de operación:** **USD \$0.00**.

---

### ETAPA 7.4 · Productividad Ejecutiva Conectada (`Perfil P2` + Puente Seguro `Kimi Claw`) y Pool de \$300 USD/mes en Créditos API

#### Capacidad 7.4.1 — Perfil Confinado `P2` (*Opt-in* `Gmail/Calendar/Drive/Claude Docs`) y Perfil de Virtual Key Segura para `Kimi Claw`
- **Qué se construye:**
  - Coordinador **`app/conectores_ejecutivos.py`** estrictamente *opt-in* (`ejecutivo_personal`) con redacción PII L1, escudo `nonce` y pausa durable obligatoria **`esperando_aprobacion`** (`app/cumplimiento.py`) antes de cualquier escritura externa.
  - Plantilla de **Virtual API Key (`or27_vk_*`)** de alcance mínimo (`external_claw_trigger`) en `app/gobierno_claves.py` para permitir que una instancia opcional de **`Kimi Claw`** (Telegram/WhatsApp 24/7) encole encargos en OR27 sin recibir jamás credenciales de Google Cloud y quedando siempre bajo cuotas RPM/TPM y aprobación HITL para acciones de alto impacto.
- **Cómo se prueba:** pruebas offline de *opt-in*, defensa anti-*injection* en correos, emisión de Virtual Key `external_claw_trigger` y compuerta HITL obligatoria.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.4.2 — Puentes HTTPS Seguros a Créditos Mensuales API (`Anthropic Citations API` + `OpenAI Responses API`) con Secret Manager
- **Qué se construye:**
  - Clientes HTTPS ligeros **`app/anthropic_api.py`** y **`app/openai_api.py`** con llaves custodiadas en **Google Cloud Secret Manager** (`or27-anthropic-api-credits-key`, `or27-openai-api-credits-key`):
    - **Anthropic `Citations API` + `Files API`** para dictámenes sobre PDFs con citas exactas por página/carácter (`citas_verificadas.json`).
    - **OpenAI `Responses API` (`strict: true` + `background: true`)** con limpieza inmediata en `/v1/files` (y bloqueo de `Vector Stores > 1 GB`).
    - Topes duros preventivos en `app/finops.py`: **`\$95.00 USD/mes`** (Anthropic) y **`\$190.00 USD/mes`** (OpenAI) para garantizar `\$0.00` de cargo a tarjeta.
- **Cómo se prueba:** pruebas offline de citas verificadas, borrado automático de `/v1/files`, bloqueo de `Vector Stores > 1 GB` y cortes preventivos exactos.
- **Costo mensual de operación:** **USD \$0.00 netos**.

---

#### Capacidad 7.4.3 — Motor Nocturno de Evaluación Masiva al -50 % (`Anthropic Message Batches` + `OpenAI Batch API`)
- **Qué se construye:**
  - Módulo **`evaluacion/batch_cuarteto.py`** que aprovecha el descuento del **-50 %** en **Anthropic Message Batches** y **OpenAI Batch API** (hasta **\$600 USD/mes equivalentes** de evaluación asíncrona cubierta por tus \$300 USD/mes de créditos API) para correr la batería de 60 turnos de `evaluacion/`, muestreos `pass^5` y pruebas de regresión de `inventario/prompts.json` sin tocar cuotas interactivas.
- **Cómo se prueba:** pruebas offline de lotes JSONL, descuento `-50 %` en `app/finops.py` y respeto estricto de los topes preventivos.
- **Costo mensual de operación:** **USD \$0.00 netos**.

---

## 4. Verificación, Gobernanza CI y Posicionamiento para Entrevistas de AI Solutions Architect

### Compuerta de calidad obligatoria en cada commit
1. `node --check app/ui.js` → **OK**.
2. `python -X utf8 -B -m evaluacion.eval_gate` → **OK**.
3. `python -X utf8 -B -m evaluacion.confiabilidad_mast` → **OK**.
4. `python -X utf8 -B -m app.ejecutar_pruebas` → **25/25 suites en verde** (las 24 actuales + `app.verificar_cuarteto_frontera`), tanto en Windows local como en GitHub Actions (`ubuntu-latest`).

### Qué demuestra esta Iteración 7 en una entrevista de AI Solutions Architect
1. **Federación Agnóstica de 4 Arquitecturas Frontera (`Google Gemini 4` + `Anthropic Claude 5.6/Fable` + `OpenAI GPT-6.3/Sol` + `Moonshot Kimi K3.1 2.8T MoE`):** combina modelos propietarios estadounidenses y arquitectura Sparse MoE de pesos abiertos (`1.05M` ctx) sobre protocolos heterogéneos (CLI JSON, NDJSON streaming, **Agent Client Protocol `ACP` JSON-RPC por `stdin`** y APIs HTTPS Batch/Responses/Citations) sin *vendor lock-in*.
2. **Enrutamiento por Especialización Real + Verificación Cerrada (`G0 → G1 → G2-Test → G2-Sec → G2-UI/WebGL → G2+ Dual Review`):** asigna cada carga al motor con ventaja demostrable (ej. `Fable 5.2` en razonamiento formal, `GPT-6.2 Sol Ultrafast` en iteración rápida de `500k`, `K3.1 Pro Highspeed` en escenas `3D Web / Three.js`, `Gemini 4 / Vertex` en multimodalidad nativa y GPU GCP) y somete toda salida a pruebas aisladas en Cloud Run, SAST (`Semgrep`), navegador real (`Playwright`) y doble auditoría cloud.
3. **Gobierno Zero-Trust de Agentes Externos y MCPs (`mcp-toolbox` IAM + Virtual API Keys `or27_vk_*`):** acceso SQL parametrizado de solo lectura a BigQuery FOCUS y Cloud SQL, carga dinámica *Zero Context Bloat* y confinamiento de bots persistentes externos (`Kimi Claw`) mediante llaves virtuales con cuota y HITL durable.
