# Plan de Iteración 7 · Federación Multi-Nube de 10 Familias Frontera sobre 9 Suscripciones en OR27: Google AI Ultra 20x + Claude Max (`max_5x`) + ChatGPT Pro (\$200/mes) + Kimi Allegro (\$99/mes) + QwenCloud Token Plan + Z.ai GLM Coding Plan (`GLM-5.4`) + MiniMax Explore (\$55/mes · `M4` & Estudio `H3`) + xAI Grok Build (`Grok 4.7` & Live X) + Mistral Vibe (`Mistral Large 4` / `Mistral 5` & `OCR 4.1`) y Ecosistema Oficial MCP/LSP/DevSecOps

**Fecha:** 2026-12-22  
**Base actual:** OR27 v4.3 Enterprise GenAI (`or27-lab-2026`, `us-central1`) · **GitHub Actions CI 100 % en verde (`24/24` suites offline + Eval Gate + Caos MAST + UI)**  
**Documento de origen:** [MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md) (*Sección 2: Inventarios vivos verificados de Google AI Ultra 20x [`agy 1.6.1`], Claude Max `max_5x` [`claude 2.1.354`], ChatGPT Pro \$200/mes [`codex 0.179.0`], Kimi Allegro \$99/mes [`kimi 2.10.0`], QwenCloud AI Token Plan [`qwen 0.30.8`: Qwen 4 + DeepSeek V4 + GLM 5.3], Z.ai GLM Coding Plan [`opencode 1.19.3`: GLM 5.4 Loop Transformer `1M/128k` Multimodal + MCPs `zread`/Vision], MiniMax M Plan `Explore` [`opencode` + `mmx 1.0.19`: MiniMax-M4 `2.74T MoE` `1M/256k` + Estudio H3 Video 2K / Speech 2.8 HD / Music 3.0], xAI Grok Build [`grok 1.0.116`: Grok 4.7 `500k` ctx en `1.34 s` API + Live X Search] y Mistral Vibe [`vibe 3.2.3`: Mistral Large 4 + Mistral 5 Flash/Nano `1.05M` ctx + Redundancia Europea + Mistral OCR 4.1] + Sección 6: Curaduría Grupo A y Grupo B*)  
**Estado de este plan:** **Auditoría final de coherencia, consistencia con el código real y reglas de no-colisión completada (`ADR-015`). Listo para iniciar ejecución de Etapa 7.1 tras confirmación del usuario (cero código runtime, cero secretos y cero archivos JSON de inventario modificados todavía).**

---

## 1. Principios Rectores e Invariantes Intocables

1. **Cero secretos y cero PII (`AGENTS.md`):**
   - Jamás escribir correos electrónicos, UUIDs de organización, tokens OAuth, PATs de GitHub, tokens `setup-token` ni llaves `sk-*` en el repositorio, en los tests, en los documentos ni en los logs.
   - Toda credencial externa requerida por puentes opcionales de créditos API, MCPs remotos, multimodales, OCR o CI (**\$100 USD/mes Claude API**, **\$200 USD/mes OpenAI API**, **llave del GLM Coding Plan para `zread` / Z.ai MCPs remotos**, **llave M Plan `sk-cp-*` de MiniMax `Explore` [y rotación recomendada tras su exposición en chat]**, **credencial de Mistral Vibe / `Mistral OCR 4.1`** o **PAT *fine-grained* de solo lectura para `github-mcp-server`**) vivirá exclusivamente en **Google Cloud Secret Manager** (`or27-anthropic-api-credits-key`, `or27-openai-api-credits-key`, `or27-zai-coding-plan-mcp-key`, `or27-minimax-mplan-key`, `or27-mistral-vibe-key`, `or27-github-readonly-pat`), leída con caché TTL de 15 min por `app/secretos_gcp.py`, inyectada por directorio/entorno efímero (jamás por `argv` `--api-key`, y eliminando de paso los ~4.5 s del keyring de Windows en `vibe`) y auditada en `credential_audit_log`. Los MCPs de Google Cloud se autentican exclusivamente por **IAM / OAuth efímero**, y en `~/.minimax/config.yaml` se desactiva `dataContribution.enabled: false`.
2. **Arquitectura *Zero Context Bloat* y Control Determinista en los 9 CLIs Activos (`1 CLI Google Ultra [agy]` + `7 CLIs de código [claude, codex, kimi, qwen, opencode, grok, vibe]` + `1 CLI multimodal determinista [mmx]`):**
   - Instalar las extensiones de **Grupo A**, **Grupo B** y los conectores de Z.ai / MiniMax / Grok / Mistral no debe inflar el prompt de sistema ni quemar cuota compartida en tareas ordinarias.
   - OR27 mantiene por defecto el perfil **`P0` (cero MCPs y cero herramientas ordinarias de host)**:
     - En `agy`: `--mode plan --settings <deny_all.json> --disable-slash-commands`.
     - En `claude`: `--tools "" --strict-mcp-config`.
     - En `codex`: `--ephemeral --ignore-user-config -s read-only --disable ...`.
     - En `kimi`: `--agent-file` con `tools: [], subagents: []` vía `kimi acp`.
     - En `qwen`: `--safe-mode --approval-mode plan --core-tools structured_output --max-tool-calls 0` (evita de raíz el error `rc=55` `FatalBudgetExceededError` en `qwen4-max` y `qwen3.8-max`).
     - En `opencode` (`zai-coding-plan/*` y `minimax/*`): `run --pure --format json` con `OPENCODE_DISABLE_DEFAULT_PLUGINS=1` y `OPENCODE_CONFIG_CONTENT={"permission":{"*":"deny"},"mcp":{}}`.
     - En `grok`: `--no-memory --disable-web-search --no-subagents --permission-mode dontAsk` con aislamiento `GROK_CONFIG` + `GROK_CLAUDE_*_ENABLED=0` / `GROK_CURSOR_*_ENABLED=0` / `GROK_MANAGED_MCPS_ENABLED=0` (`1.26–1.34 s` API).
     - En `vibe`: `$VIBE_HOME` efímero limpio con `--disabled-tools "*" --approval-policy ask --max-turns 1 --output json --output-dir <tmp>/export -p` (manteniendo apagados sus 15 conectores OAuth duplicados).
     - En `mmx` (`MiniMax-H3` Video / `Speech 2.8 HD` / `Music 3.0`): invocación **100 % determinista desde el DAG de OR27** (`--non-interactive --output json --no-color` con `MMX_CONFIG_DIR` efímero).
   - En estrategias especializadas (`P1`, `P2`, `P3`, `G2-Sec`, `G2-UI`), OR27 monta dinámicamente solo los **2 a 4 conectores exactos** requeridos en los **7 CLIs de código** (`--mcp-config` en Claude y Qwen, `-p <perfil>.config.toml` en Codex, `--agent-file` en Kimi, `OPENCODE_CONFIG_CONTENT` en OpenCode, `GROK_CONFIG` en Grok y `$VIBE_HOME/config.toml` en Vibe), mientras `agy` permanece confinado en `P0` y `mmx` opera como ejecutor multimodal/cuota sin MCPs.
3. **Arbitraje inteligente de las 9 suscripciones (10 familias matemáticas independientes), blindaje anti-cobros accidentales y respeto de *Fair Use*:**
   - El modo FinOps predeterminado permanece inamovible en **`simulacion_paralela`**: las rutas cubiertas por suscripción plana (`"agy"`, `"claude"`, `"codex"`, `"kimi"`, `"qwen"`, `"opencode"` [`zai-coding-plan/*` y `minimax/*` M Plan], `"mmx"`, `"grok"` [solo modelos 1P `grok-4.*`] y `"vibe"` [con detección `has_paid_vibe_entitlement` OAuth Pro o guarda mensual protectora de tokens reales en modo `api_key`]) operan sin bloquear elecciones del usuario.
   - **Triple redundancia intercontinental (`Asia/Global ↔ EE. UU. ↔ Europa`) y complementariedad de cuotas:** **ChatGPT Pro \$200** y **MiniMax `Explore` \$55** operan sin topes de 5 horas; **Grok Build** duplica alcance priorizando `grok-4.7` (`1×`); y **Mistral Vibe** añade soberanía europea (`Mistral Large 4` + `Mistral 5 Flash/Nano` `1.05M` ctx) y completa **triple failover geográfico** tanto para **`glm` (`Z.ai` ↔ `QwenCloud` ↔ `Mistral EU`)** como para **`deepseek-flash` (`QwenCloud` ↔ `MiniMax` ↔ `Mistral EU`)**. Las baterías nocturnas masivas desatendidas (60 turnos / `pass^5`) usan exclusivamente los **\$300 USD/mes de créditos API oficiales de Anthropic + OpenAI**.
4. **Frontera Zero-Trust para Almacenamiento y Agentes Externos (`100 GB OpenAI`, `50 GB Kimi Web` y `Kimi Claw`):**
   - **GCS + Cloud SQL `pgvector` + Google Drive 30 TB** permanecen como el único almacén autoritativo con API REST completa; `/v1/files` de OpenAI se usa solo como staging efímero gratuito (`$0.00`) con borrado inmediato (bloqueando crear `Vector Stores > 1 GB`).
   - Una instancia opcional de **`Kimi Claw`** jamás recibirá credenciales de Google Cloud: solo podrá hablar con OR27 mediante una **Virtual API Key (`or27_vk_*`)** acotada por RBAC, cuotas RPM/TPM y pausa HITL durable `esperando_aprobacion`.
5. **Cero precios fijos en código y confinamiento de ejecución (`G0 → G1 → G2`):**
   - Todas las tarifas de referencia viven únicamente en **`inventario/precios_modelos.json`** (protegido por AST en `app/verificar_finops.py`).
   - Toda ejecución de código generado ocurre aislada en **Cloud Run (`UID 65534`, 0 IAM)**, **Vertex AI Sandbox** o **Google Colab MCP**, y todo contenido externo MCP pasa por el escudo `<datos_no_confiables_or27 nonce="...">` y el redactor PII L1.
6. **Commits atómicos, paridad Windows/Linux y CI siempre en verde:**
   - Mantener en verde `node --check app/ui.js`, `python -X utf8 -B -m evaluacion.eval_gate` y `python -X utf8 -B -m app.ejecutar_pruebas`, actualizando [MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md), [README.md](README.md) y [PLAN_MAESTRO_OR27.md](PLAN_MAESTRO_OR27.md).

---

## 2. Mapa Arquitectónico de las 9 Suscripciones y 10 Familias Frontera (+ \$400/mes en Créditos)

| Pilar / Suscripción | Familias y Modelos Verificados en Vivo | ¿Para qué tareas en OR27? | ¿En qué flujo / compuerta entra? | Gobierno, Seguridad y Costo |
|---|---|---|---|---|
| **1. Google AI Ultra 20x (`agy 1.6.1+`)** | **Familia 1 (`gemini`):** `Gemini 4 Carbon / Neon / Helium / Hydrogen` + **Vertex Multimodal** + **Colab GPU** + **Drive 30 TB** | Planificación, producción políglota masiva, edición/creación de imágenes, audio DSP y GPU NVIDIA | **Pilar 1** + ejecución aislada en `or27-lab-2026` | Cuota 20x + \$100/mes créditos GCP; \$0 neto |
| **2. Claude Max `max_5x` (`claude 2.1.354+`)** | **Familia 2 (`claude`):** `claude-fable-5-2`, `claude-opus-5-6`, `claude-sonnet-5-6`, `claude-haiku-5-5` (`1M` / `128k` / caché `1 h`) | Razonamiento profundo extremo (`Fable 5.2`), repositorios de `1M` con `128k` de salida continua y revisión adversarial | **Pilar 2** + Árbitro Supremo en alta entropía y rescate en ronda $\ge 2$ | Protector suave ventana 5 h / 50 % semanal + caché 1 h (`-80 %`); \$0 neto |
| **3. ChatGPT Pro \$200 (`codex 0.179.0+`)** | **Familia 3 (`openai`):** `gpt-6.3-astra` (`272k/872k`, hasta `ultra`/`persistent`, `text/image/audio`), `gpt-6.2-sol` (**`500k` `Ultrafast`**), `gpt-6.1-terra` (`500k` visual), `gpt-6-luna` | Caballo de batalla diario ultrarrápido de `500k` sin tope de 5 horas (`Sol Ultrafast`), arquitectura frontera (`Astra`) e inspección UI (`Terra`) | **Pilar 3** + absorción de ráfagas sin topes de 5 horas | Bolsa semanal Pro 200 + esfuerzos dinámicos por rol; \$0 neto |
| **4. Kimi Allegro \$99 (`kimi 2.10.0+` vía `kimi acp`)** | **Familia 4 (`kimi`):** `k3.1-pro-highspeed` y `k3.1-pro` (**2.8T MoE**, **`1.05M` ctx**, `image_in` + **`video_in`**), `kimi-for-coding` (**K2.8** `1.05M`), `kimi-for-coding-highspeed` (`256k`) | **Modelado y Apps 3D Web (`Three.js`/WebGL/simulaciones)**, análisis de `1.05M` tokens a alta velocidad (`7.48 s`) y video `.mp4` | **Pilar 4** + **Carril Especialista `web_3d_interactiva`** + transporte `kimi acp` por `stdin` (0 exposición `argv`) | 5x créditos Allegro (guarda suave `2x` → `1x`); \$0 neto |
| **5. QwenCloud AI Token Plan (`qwen 0.30.8+`)** | **Familia 5 (`qwen`):** `qwen4-max` (**2.4T MoE**, `1M` ctx, `image+video`), `qwen3.8-max`, `qwen3.8-flash`, `qwen3.7-plus`<br>**Familia 6 (`deepseek`):** `deepseek-v4-pro-0813` (**1.6T MoE**, *SWE-bench* ~`96.4 %`, `1M` ctx), `deepseek-v4.1-flash` (`1M` ctx)<br>**Respaldo Familia 7 (`glm`):** `glm-5.3` (`1M` ctx texto) | Ingeniería de código y algoritmos de élite (`DeepSeek V4 Pro`), síntesis legal/financiera/empresarial de `1M` (`Qwen4-Max`) y respaldo entre nubes para `GLM` | **Pilar 5:** producción/revisión cruzada con `--core-tools structured_output` y `--fallback-model` | Suscripción Token Plan (`telemetry.target="gcp"` opcional); \$0 neto |
| **6. Z.ai GLM Coding Plan (`opencode 1.19.3+`)** | **Titular Familia 7 (`glm`):** **`zai-coding-plan/glm-5.4`** (**Loop Transformer**, **`1M` ctx / `128k` out**, **`texto+imagen+video+PDF`**, 1.5x eficiencia de cuota), `glm-5.3` (`1M/128k`, caché auto), `glm-5.3-flash` (`1M/128k` multimodal rápido) | Arquitectura profunda Loop Transformer, refactorización multi-archivo de `1M`, conversión UI/diagrama/video/PDF → código y juez independiente cross-familia | **Pilar 6 (Titular multimodal `GLM` + Anillo 1 de failover):** `--variant <low\|high\|max>` anti-*marathon thinking* + telemetría real `step_finish.tokens` | Lista blanca dura `zai-coding-plan/*` (bloqueo `zai/*` Pay-as-You-Go); \$0 neto |
| **7. MiniMax M Plan `Explore` \$55 (`opencode` + `mmx 1.0.19`)** | **Familia 8 (`minimax`):** **`minimax/MiniMax-M4`** (**`2.74T MoE`**, **`1M` ctx / `256k` out**, `texto+imagen+video`, **sin tope 5 h**), `MiniMax-M3.1-Flash` (`1M/512k`), `minimax/DeepSeek-Flash` (`1M/384k` **sin tope 5 h**)<br>**Estudio Generativo:** **`MiniMax-H3` Video 2K + audio estéreo**, **`speech-2.8-hd`**, **`music-3.0`**, **`image-01`** | **8va familia independiente sin límite de 5 h** (salidas de `256k–512k` tokens) + **producción nativa de Video `.mp4` 2K con sonido, Locución HD `.mp3` y Música** + ensamblaje FFmpeg | **Pilar 7 + Carril `estudio_multimedia_h3` (`app/minimax_multimodal.py` → Cloud Run FFmpeg → `G2`)** + cuota real en vivo `mmx quota show` | Llave en **Secret Manager** + `MMX_CONFIG_DIR` efímero + guarda `<20 %` semanal + `dataContribution=false`; \$0 neto |
| **8. xAI Grok Build (`grok 1.0.116+`)** | **Familia 9 (`grok`):** **`grok-4.7`** (`256k/500k` ctx, `low..xhigh`, **`1×` cuota**, **`1.34 s` API**), `grok-4.7-build-fast` (`256k/500k`, `2×` cuota, **`1.26 s` API**), `grok-4.6`, `grok-4.5` + **Live X (Twitter) & Web Search** + 28 skills / 7 roles | **9na familia independiente de latencia ultrabaja (`1.34 s`)**, **inteligencia en tiempo real sobre X (Twitter)** (outages, CVEs/releases al minuto, mercado) y 4to auditor de código/seguridad | **Pilar 8** + **Pulso en Vivo X/Twitter en `P1`** + **4to Auditor `security-auditor.toml` en `G2+`** con `GROK_CLAUDE_*=0` | `coding_data_retention_opt_out=true` + solo modelos 1P `grok-4.*` + guarda semanal; \$0 neto |
| **9. Mistral Vibe (`vibe 3.2.3+` · Soberanía Europea)** | **Familia 10 (`mistral`):** **`mistral-large-4-0`** (`1.05M` ctx, visión), **`mistral-5-0-flash`** (`1.05M` ctx, `~3.2 s` neto, caché auto), **`mistral-5-0-nano`** (`1.05M` ctx) + **Failover EU:** `zai-glm-5-3` (`1.05M`) y `deepseek-v4-1-flash-1017` (`1.05M`) + **`Mistral OCR 4.1`** + `web_search` (**AFP/AP**) | **10ma familia independiente europea** (multilingüe ES/FR/EN, síntesis de `1.05M`), **3er anillo europeo de failover** para `GLM` y `DeepSeek`, y **OCR de PDFs escaneados/ecuaciones LaTeX** | **Pilar 9** + **Escalón `Mistral OCR 4.1` y Prensa AFP/AP en `P1`** + telemetría exacta `--output-dir export.json` (`-4.5 s` sin keyring) | `or27-mistral-vibe-key` en **Secret Manager** / OAuth Pro + guarda mensual FinOps |
| **Cuádruple Auditoría de Código (`G2+`)** | **`claude ultrareview --json`** + **`codex review`** + **`qwen review run --json`** + **`grok --agent security-auditor` (`BUGBOT.md`)** | Cuádruple auditoría estática/semántica independiente sobre condiciones de carrera, lógica y seguridad | **Compuerta `G2+ Quadruple Review`** sobre *worktree* temporal limpio | Redacción previa L1 de secretos/PII + `execpolicy` / `--sandbox enabled`; \$0 neto |
| **Grupo A.1 + Z.ai Vision (UI, E2E & WebGL 3D)** | **`playwright@claude-plugins-official`** + **`chrome-devtools-mcp`** + **`@z_ai/mcp-server` (Z.ai Vision)** | Prueba funcional, visual, diff de mockups y contexto `<canvas>`/WebGL 3D (`0 console.error`, formularios, móvil/escritorio) | **Compuerta `G2-UI`** contra el Sandbox privado `http://127.0.0.1:8765/preview/{id}/` | Filtro anti-SSRF estricto a `127.0.0.1:8765/preview/*`; \$0 neto |
| **Grupo A.2 (DevSecOps)** | **`semgrep`** + **`security-guidance`** + **`42crunch-api-security-testing`** | Escaneo determinista SAST OWASP Top 10 (SQLi, XSS, JWT, SSRF, `pickle`) y contratos `/openapi.json` | **Compuerta `G2-Sec`** en milisegundos antes de aprobar código o APIs REST | Análisis estático local sin exfiltrar código; \$0 neto |
| **Grupo A.3 + B.8 (GCP & IaC)** | **Suite Oficial Google Cloud MCP** (`developerknowledge`, `googleapis/mcp-toolbox`, `BigQuery`, `Cloud SQL`, `Observability`) + **`terraform`** | Analítica SQL de solo lectura sobre `or27_finops.v_focus_1_1` y `or27-pg-central`, diagnóstico OTel/SLOs y validación IaC `hashicorp/google` | **Perfil Confinado `P3` (`gcp_arquitectura_diagnostico`)** | IAM OAuth efímero + queries parametrizadas `SELECT` (`<= 50 MiB` BQ); \$0 neto |
| **Grupo A.4 + B.6 + Plantillas + 3D + Media** | **`pyright-lsp`** + **`typescript-lsp`** + **`frontend-design`** + **`openai-templates` / `visualize`** + **`or27-3d-web`** (`threejs-frame-conventions` / `game-*`) + **`or27-media-studio`** | Tipado estático instantáneo (`-80 %` tokens), UIs Full-Stack, escenas/juegos 3D WebGL, guiones multicorte Video/Voz/Música y entregables Office ejecutivos | **Perfiles `P0-Web`, `P0-3D`, `P0-Media` y `P0-Office`** | Análisis estático local y plantillas/skills locales; \$0 neto |
| **Grupo A.5 (CI/CD)** | **`github@claude-plugins-official`** (`github-mcp-server`) | Diagnóstico de workflows de GitHub Actions (`OR27 CI`, `runners-cd.yml`) y PRs de Dependabot | Extensión de solo lectura en **Perfil `P3`** | PAT *fine-grained* **solo lectura** (repo `or27`) en Secret Manager; \$0 neto |
| **Inteligencia `P1` (X + `zread` + Ciencia + AFP/AP + `OCR 4.1`)** | **Live X Search (`grok-4.7`)** + **`zread` (GitHub sin clonar)** + **`Mistral OCR 4.1` + `web_search` AFP/AP** + **`web_search_prime`/`web_reader`** + **`mmx search`** + **8 MCPs científicos** + **`claudeai-claude-science`** + **`markitdown-mcp`** + **`context7`** + **`moonshot_search/fetch`** | Pulso en vivo sobre X, cables periodísticos verificados AFP/AP, repos GitHub sin clonar (`zread`), papers con DOIs reales, Office/PDF digital (`markitdown`) y PDFs escaneados/LaTeX (`Mistral OCR 4.1`) | **Perfil Confinado `P1` (`investigacion_verificada`)** en los 7 CLIs de código | Solo lectura + montaje exclusivo en `P1` + escudo `nonce` + tope de páginas OCR |
| **Grupo B.8 (Skills Cross-Agent)** | **`.agents/skills/`** (`or27-contracts`, `sec-review`, `or27-3d-web`, `or27-media-studio`) + **`skill-creator` / `claude plugin eval`** | Un único repositorio de skills `SKILL.md` compartido simultáneamente por **los 7 CLIs de código (`Claude`, `Codex`, `Kimi`, `Qwen`, `OpenCode`, `Grok` y `Mistral Vibe`)** | **Proceso LLMOps Cross-Agent** | Validado con `claude plugin eval`, `grok inspect` y pruebas offline; \$0 neto |
| **Conectores `claude.ai` + `Kimi Claw`** | **`Gmail`, `Google Calendar`, `Google Drive`, `Claude Docs`** + disparador opcional **`Kimi Claw` (`or27_vk_*`)** | Productividad ejecutiva personal conectada y recepción segura opcional de encargos móviles 24/7 sin llaves GCP | **Perfil Confinado `P2` (`ejecutivo_personal`, *opt-in*) + Broker Virtual Keys** | Redacción PII L1 + escudo `nonce` + pausa HITL `esperando_aprobacion`; \$0 neto |
| **Bolsas API (\$100 Claude + \$200 OpenAI)** | **Anthropic `Citations API` + `Message Batches (-50 %)`** y **OpenAI `Responses API` + `Batch API (-50 %)`** | Dictámenes forenses sobre PDFs con citas exactas, razonamiento asíncrono `background` y baterías nocturnas `evaluacion/` / `pass^5` | **Evidencia Forense + Motor Nocturno de Evaluación Masiva** | Llaves en **Secret Manager** + topes duros (**`\$95`** Claude / **`\$190`** OpenAI = \$0 tarjeta) |

---

### 2.1 Arquitectura de Arbitraje, Precedencia y No-Colisión entre Proveedores (`ADR-015`)

Para que **9 suscripciones, 10 familias matemáticas y 9 CLIs activos** sumen capacidades complementarias sin pisarse, sin agotar ventanas de 5 horas en tareas triviales y sin disparar herramientas duplicadas, OR27 aplica **7 reglas deterministas de arbitraje**:

1. **Escalera de Prioridades sin Empates Alfabéticos y Respeto de Regímenes de Cuota (`app/selector.py` + `inventario/*.json`):**
   - Hoy `candidatos()` desempata pesos iguales por orden alfabético de `r.clave` (`agy:` y `claude:` ganarían todos los empates quemando primero sus ventanas móviles). En Iteración 7 cada rol tiene una **escalera estricta sin empates accidentales** alineada al régimen de cuota:
     - **`plan` (DAG rápido y preciso):** `1.` `grok:grok-4.7` (`1.34 s`, `1×`) → `2.` `codex:gpt-6.2-sol` (`2.74 s`, `500k` **sin tope 5 h**) → `3.` `agy:gemini-4-neon-low` (20x) → `4.` `claude:sonnet` (`5.6`) → `5.` `qwen:qwen4-max` → `6.` `vibe:mistral-large-4-0`.
     - **`codigo` (Volumen diario absorbido sin topes de 5 h):** `1.` `codex:gpt-6.2-sol` (**sin tope 5 h**) → `2.` `qwen:deepseek-v4-pro-0813` (*SWE-bench* ~`96.4 %`) → `3.` `opencode:minimax/MiniMax-M4` (**sin tope 5 h**, `256k` out) → `4.` `opencode:zai-coding-plan/glm-5.4` (Loop Transformer multimodal, 1.5x) → `5.` `agy:gemini-helium-low` → `6.` `claude:sonnet` → `7.` `vibe:mistral-5-0-flash` → `8.` `kimi:kimi-code/k3.1-pro`.
     - **`complejo` (Arquitectura `1M` y rescate):** `1.` `claude:sonnet` (`5.6`) → `2.` `codex:gpt-6.3-astra` → `3.` `agy:gemini-4-carbon-low` → `4.` `opencode:zai-coding-plan/glm-5.4` → `5.` `qwen:deepseek-v4-pro-0813` → `6.` `kimi:kimi-code/k3.1-pro` (`1.05M`) → `7.` `vibe:mistral-large-4-0` (`1.05M`). **Reserva Élite protegida (solo Ronda $\ge 2$, arbitraje $H > 0.90$ o carril especialista):** `claude:fable` (`5.2`), `claude:opus` (`5.6`), `gpt-6.3-astra` (`ultra`), `kimi:k3.1-pro-highspeed` (`2×`, titular en `web_3d_interactiva`) y `grok-4.7-build-fast` (`2×`).
     - **`texto` (Síntesis multilingüe y salidas continuas masivas):** `1.` `vibe:mistral-large-4-0` (ES/FR/EN `1.05M`) → `2.` `qwen:qwen4-max` (`1M`) → `3.` `opencode:minimax/MiniMax-M4` (**sin tope 5 h**, `256k` out; `M3.1-Flash` `512k` out) → `4.` `claude:haiku` → `5.` `agy:gemini-helium-low`.
     - **`revision` (Juez adversarial obligatorio de familia distinta a `autores`):** `1.` `claude:sonnet` → `2.` `agy:gemini-4-carbon-low` → `3.` `grok:grok-4.7` → `4.` `qwen:qwen4-max` → `5.` `vibe:mistral-large-4-0` → `6.` `opencode:zai-coding-plan/glm-5.4` → `7.` `opencode:minimax/MiniMax-M4`.
   - **Anillos de failover sin competencia interna:** las réplicas de una misma familia en otras nubes (`GLM`: Z.ai `P` → QwenCloud `P+3` → Mistral EU `P+5`; `DeepSeek-Flash`: QwenCloud `P` → MiniMax `P+3` → Mistral EU `P+5`; `Claude`: `claude` `P` → `agy` `P+3`) comparten etiqueta `familia` (jamás se auto-revisan) y solo entran si el anillo titular entra en enfriamiento.
2. **Aislamiento de Enfriamiento por Suscripción (`suscripcion_id`), NO por Binario Compartido (`app/selector.py`):**
   - `Selector.inactivos` deja de indexarse por `ruta.cli` plano cuando un binario multiplexa varias suscripciones (`opencode` transporta tanto `zai-coding-plan/*` como `minimax/*`). Así, un `429` de ventana 5 h en Z.ai enfría únicamente `opencode:zai-coding-plan` y **jamás desactiva** a MiniMax `M4` (ni viceversa).
3. **Precedencia Determinista de Carriles Multimodales y Despacho Pre-`planificar()` (`app/estrategias.py` + `app/motor.py`):**
   - Orden de evaluación estricto en `REGISTRO` para evitar secuestros entre Vertex AI, MiniMax y Kimi:
     1. **`estudio_multimedia_h3` (`modo_flujo="multimedia"`, MiniMax `mmx` + Cloud Run FFmpeg):** se evalúa **antes** de `imagen_multimodal` y se despacha **antes** del `planificar()` de solo-texto (`app/motor.py:38`, donde el LLM solo genera `storyboard.json` y nunca bloquea por pedir binarios `.mp4`/`.mp3`). Titular único de **Video 2K con audio (`MiniMax-H3`), Locución TTS (`speech-2.8-hd`) y Música (`music-3.0`)** (incluso con foto adjunta para *Image-to-Video*).
     2. **`imagen_multimodal` (`modo_flujo="imagen"`, Google Vertex AI Imagen / `gemini-2.5-flash-image`):** excluye explícitamente términos de video/animación/locución/música. **Titular único de creación y edición de imagen estática** (`mmx image-01` queda solo como fallback o referencia `--subject-ref` dentro de un video `H3`).
     3. **`audio_dsp` (`modo_flujo="audio"`, Google Cloud / faster-whisper):** **titular único para audio entrante adjunto** (transcripción y métricas DSP LUFS/RMS).
     4. **`web_3d_interactiva` (`Kimi K3.1 Pro Highspeed` + `or27-3d-web`):** se evalúa **antes** de `web_poliglota` general cuando la petición incluye `Three.js`, WebGL, shaders, escenas/simuladores o juegos 3D.
4. **Enrutamiento Sin Estampida en `Perfil P1` (1 Buscador por Intención + Cascada Documental de 3 Escalones):**
   - **Búsqueda externa sin duplicidad:** nunca se disparan los 5 buscadores sobre la misma consulta; se selecciona por intención (*pulso social / outages / CVEs al minuto* → `Grok Live X`; *prensa y agencias verificadas* → `Mistral web_search AFP/AP`; *arquitectura/código de GitHub público* → `Z.ai zread` sin clonar; *papers y SDKs* → `8 MCPs científicos + context7`; *búsqueda web generalista* → solo el buscador nativo incluido en el CLI activo).
   - **Cascada documental/PDF de 3 escalones:** **Escalón 1 (\$0 local, por defecto):** `pypdf` / `markitdown-mcp` para `.docx/.xlsx/.pptx` y PDF digital limpio → **Escalón 2 (solo si PDF escaneado `< 50` chars/pág, tablas multicelda complejas o LaTeX):** `Mistral OCR 4.1` con tope mensual duro de páginas → **Escalón 3 (solo dictámenes legales/forenses que exijan citas verificables por carácter/página):** `Anthropic Citations API` contra el pool de \$100 API.
5. **Secuencia *Fail-Fast* de Compuertas `G2` (Sin Atropellar `dictaminar()` ni Quemar Cuota en Bucle):**
   - `G2-Test` (Cloud Run) → **`G2-Sec` (`Semgrep`/`42crunch` local en `< 2 s` y 0 tokens; corta directo a `corregir()` ante `CRITICAL/HIGH` antes de invocar LLMs)** → **`G2-UI` (`Playwright` solo en `web_poliglota` y `web_3d_interactiva`)** → **`dictaminar()`** (1 juez adversarial cross-familia; 2do juez solo si `consenso_frontera`) → **`G2+ Quadruple Code Review` estrictamente *opt-in* (`auditoria_profunda=True`) o una sola pasada final al cierre de proyectos críticos multi-archivo** (en paralelo con `quorum >= 2/4`, jamás repetida en cada ronda de corrección).
6. **Contabilidad FOCUS Exacta sin Falsos Cargos Netos (`app/finops.py`):**
   - Los `total_cost_usd` de lista reportados por `claude`, `grok` u `opencode` en llamadas cubiertas por cualquiera de las **9 suscripciones planas** alimentan `api_equivalente_usd` / validación pero **fijan `desembolso_neto_usd = 0.0`**, corrigiendo la suma indebida actual en `app/finops.py:283`.
7. **Precedencia Absoluta de Cumplimiento Regional (`strict_region_residency`):**
   - Cuando una tarea activa `strict_region_residency` (`app/cumplimiento.py`), el filtro regional tiene precedencia absoluta sobre la escalera de las 9 suscripciones (`us-central1` → solo rutas GA regionales en Vertex AI; `eu` opcional → solo rutas soberanas europeas).

---

## 3. Plan Detallado de Implementación en 4 Etapas (12 Capacidades Atómicas)

---

### ETAPA 7.1 · Activación de las 9 Suscripciones y 10 Familias Frontera, Estudio Multimodal `MiniMax-H3`, LSPs y FinOps Multi-Suscripción *(Prioridad #1)*

#### Capacidad 7.1.1 — Adaptadores Resilientes SemVer en los 9 CLIs (`agy >= 1.6.1`, `claude >= 2.1.354`, `codex >= 0.179.0`, `kimi >= 2.10.0` vía `kimi acp`, `qwen >= 0.30.8`, `opencode >= 1.19.3`, `mmx >= 1.0.19`, `grok >= 1.0.116` y `vibe >= 3.2.3`), Sincronización `estado_v3.json`, Streaming SSE y LSPs
- **Qué se construye e instala:**
  1. **`claude` en `app/proveedores.py` e `inventario/claude-qwen.json`:**
     - Compatibilidad SemVer `>= 2.1.354`, canónicos `claude-opus-5-6`, `claude-sonnet-5-6`, `claude-fable-5-2` y `claude-haiku-5-5` con validación gobernada por serie, `--effort` contextual, `--exclude-dynamic-system-prompt-sections` (caché efímera de 1 h) y streaming NDJSON hacia SSE.
  2. **`codex` en `app/cli_principales.py`, `inventario/adicionales.json` e `inventario/perfiles_principales.json`:**
     - Compatibilidad SemVer `>= 0.179.0`, activación de **`gpt-6.3-astra`**, **`gpt-6.2-sol`** (`500k` `Ultrafast`), **`gpt-6.1-terra`** (`500k` visual) y **`gpt-6-luna`**, esfuerzo dinámico por rol (`low` a `ultra`/`persistent`) y streaming JSONL a SSE.
  3. **`kimi` en `app/cli_principales.py`, `app/proveedores.py`, `inventario/kimi-vibe-grok.json` e `inventario/perfiles_principales.json`:**
     - Resolución automática de `~/.kimi-code/bin/kimi.exe` + SemVer `>= 2.10.0`, retiro del autobloqueo por `~/.kimi-code/mcp.json` (aislando `P0` mediante `--agent-file` con `tools: []`), cliente **`kimi acp` (JSON-RPC 2.0 por `stdin/stdout`)** para desbloquear `1,048,576` tokens sin exponer prompts en `argv` (retirando a `"kimi"` de `CLIS_ARGV_PROMPT` en `app/proveedores.py:18`), y activación de **`k3.1-pro-highspeed`**, **`k3.1-pro`**, **`kimi-for-coding`** y **`kimi-for-coding-highspeed`** (limpiando `k3`/`k3-256k` retirados).
  4. **`qwen` en `app/proveedores.py` e `inventario/claude-qwen.json` + Higiene local de `~/.qwen/`:**
     - Compatibilidad SemVer `>= 0.30.8` en Windows/POSIX.
     - **Corrección definitiva del fallo `rc=55` (`FatalBudgetExceededError`) en `qwen4-max` y `qwen3.8-max`:** reemplazar `--approval-mode default` por `--approval-mode plan --core-tools structured_output --max-tool-calls 0`, dejando disponible únicamente la herramienta sintética de esquema JSON.
     - Activar `--fallback-model` entre modelos de la misma suscripción ante picos `429/503/529`, streaming incremental `--output-format stream-json --include-partial-messages` hacia `CONSOLE_CHUNK` SSE, y habilitar las **3 familias verificadas (`qwen4-max`, `qwen3.8-max`, `qwen3.8-flash`, `qwen3.7-plus`, `deepseek-v4-pro-0813`, `deepseek-v4.1-flash` y `glm-5.3`)**.
     - Utilidad de saneamiento no destructivo (con respaldo `.bak`) para aislar las 6 entradas antiguas `coding-intl` con `401` en `~/.qwen/settings.json` (desbloqueando `qwen3.7-plus` `1M` ctx) y limpiar los archivos temporales `.openai-logs-cleanup-*`.
  5. **`opencode` (`zai-coding-plan/*` y `minimax/*`) en `app/cli_adicionales.py`, `inventario/adicionales.json` e `inventario/perfiles_adicionales.json` + Higiene de `~/.config/opencode/` y `~/.minimax/`:**
     - Compatibilidad SemVer `>= 1.19.3` y **lista blanca dura de proveedores planos (`zai-coding-plan/*` y `minimax/*`)**, bloqueando `zai/*` Pay-as-You-Go, `minimax/MiniMax-M4-Highspeed` (`APIError 2013` fuera de `Explore`) y manteniendo descartado `@guizmo-ai/zai-cli 0.3.5`.
     - Activar con prioridades verificadas tanto la familia **`glm` en Z.ai** (**`zai-coding-plan/glm-5.4`** Loop Transformer `1M/128k` multimodal, `glm-5.3`, `glm-5.3-flash`) como la **8va familia independiente `minimax` en M Plan `Explore`** (**`minimax/MiniMax-M4`** `2.74T MoE` `1M/256k` sin límite de 5 h, **`minimax/DeepSeek-Flash`** `1M/384k` sin límite de 5 h, `minimax/MiniMax-M3.1-Flash` `1M/512k` y `minimax/MiniMax-M3`).
     - Saneamiento con respaldo `.bak` de `~/.config/opencode/opencode.jsonc` (`glm-5.2/4.7` → `glm-5.4/5.3-flash`) y endurecimiento Zero-Trust en `~/.minimax/config.yaml` (`dataContribution.enabled: false`).
     - **Extracción real de tokens y caché en `_leer()`:** capturar `step_finish.tokens` (`input`, `output`, `reasoning`, `cache.read`, `cache.write`) hacia `guardar_uso_ultima_llamada()`, mapeo dinámico `--variant <low|medium|high|xhigh|max>` y reenvío multimodal `-f` (`imagen/video/PDF`).
  6. **Desbloqueo seguro de `mmx >= 1.0.19` y Estudio Generativo Multimodal (`app/minimax_multimodal.py`):**
     - Custodiar la credencial M Plan en **Google Cloud Secret Manager (`or27-minimax-mplan-key`)** e inyectarla mediante un `MMX_CONFIG_DIR` efímero en `/tmp` (evitando exponer `--api-key` en `argv` y eliminando el bloqueo `rc=3` por el OAuth expirado en `~/.mmx/config.json`).
     - Ejecutar determinísticamente desde el DAG de OR27: **`MiniMax-H3` Video 2K con audio estéreo** (`mmx video generate`), **Locución HD** (`mmx speech synthesize` · `speech-2.8-hd`), **Música** (`mmx music generate` · `music-3.0`) e **Imagen consistente** (`mmx image generate` · `--subject-ref`), ensamblando cortes/subtítulos/audio en Cloud Run `or27-polyglot-runner` (FFmpeg) con verificación binaria `G2` (`ffprobe` resolución, duración, canales estéreo no mudos y SHA-256 en GCS).
  7. **`grok` (`Grok Build`) en `app/cli_principales.py`, `inventario/kimi-vibe-grok.json` e `inventario/perfiles_principales.json` (Corrección de los 5 Bugs Reales en Windows):**
     - Resolver automáticamente `~/.grok/bin/grok.exe` cuando no figure en el `PATH` no interactivo y validar SemVer `>= 1.0.116`.
     - **Eliminar el cuelgue >45 s por importación cruzada de Claude:** inyectar en `P0` `GROK_CONFIG` + `GROK_CLAUDE_MCPS_ENABLED=0`, `GROK_CLAUDE_HOOKS_ENABLED=0`, `GROK_CLAUDE_AGENTS_ENABLED=0`, `GROK_CLAUDE_RULES_ENABLED=0`, `GROK_CLAUDE_SKILLS_ENABLED=0`, `GROK_CURSOR_MCPS_ENABLED=0`, `GROK_CURSOR_HOOKS_ENABLED=0` y `GROK_MANAGED_MCPS_ENABLED=0` (`1.26–1.34 s` API), usando captura de salida a archivo temporal con `ignore_cleanup_errors=True` (`WinError 32`).
     - **Validación canónica `{ruta.modelo, f"{ruta.modelo}-build"}` en `modelUsage`:** desbloquea **`grok-4.7` (`1×` cuota, `256k/500k` ctx)** como titular principal de la **9na familia independiente (`grok`)** junto con `grok-4.7-build-fast` (`2×`, ráfagas urgentes) y `grok-4.6` / `grok-4.5` (bloqueando modelos de terceros).
  8. **`vibe` (`Mistral Vibe`) en `app/proveedores.py` e `inventario/kimi-vibe-grok.json` (10ma Familia Independiente + `-4.5 s` sin Keyring + Telemetría `export.json`):**
     - Extender `_version_compatible` a `"vibe"` (`>= 3.2.3`) con fallback explícito a `~/.local/bin/vibe.exe`.
     - Activar la **10ma familia matemática independiente (`mistral`)** con **`mistral-large-4-0`** (`1.05M` ctx, visión), **`mistral-5-0-flash`** (`1.05M` ctx, visión) y **`mistral-5-0-nano`** (`1.05M` ctx), además del **tercer anillo europeo de redundancia** `zai-glm-5-3` y `deepseek-v4-1-flash-1017` junto a `zai-glm-5-3-flash`.
     - Añadir `--output-dir <tmp>/export` y leer `export.json["usage"]` (`input_tokens`, `output_tokens`, `cached_input_tokens`) hacia `guardar_uso_ultima_llamada()`, inyectando `or27-mistral-vibe-key` desde **Secret Manager** en memoria (cuando use modo API key) para eliminar los **~4.5 s** de lectura del keyring de Windows.
  9. **Sincronización integral de `inventario/google.json` y `inventario/estado_v3.json` + LSPs y Plantillas Ejecutivas (Grupo A.4 + Grupo B.6 + OpenAI Templates):**
     - Sincronizar `inventario/google.json` (`agy >= 1.6.1`) e **`inventario/estado_v3.json`** (que en `inventario/comprobar.py:55` sobrescribe `interfaces[key]` al final de la carga) para que ningún metadato legado pise las versiones y pruebas verificadas en vivo.
     - Instalar **`pyright-lsp@claude-plugins-official`** y **`typescript-lsp@claude-plugins-official`** (aprovechados también por `--experimental-lsp` en Qwen y LSP en OpenCode), reactivar **`frontend-design@claude-plugins-official`** en tareas `web_poliglota` e integrar guías ejecutivas de diseño Office (`openai-templates` / `visualize`).
- **Cómo se prueba:** suite offline `app/verificar_federacion_frontera.py` validando SemVer `>=` en los 9 CLIs (`agy`, `claude`, `codex`, `kimi`, `qwen`, `opencode`, `mmx`, `grok`, `vibe`), consistencia de `inventario/estado_v3.json`, aislamiento `GROK_CLAUDE_*=0` + equivalencia `-build`, telemetría `export.json` en `vibe`, aislamiento `MMX_CONFIG_DIR`, listas blancas `zai-coding-plan/*` / `minimax/*`, extracción de `step_finish.tokens`, `kimi acp` por `stdin` (fuera de `CLIS_ARGV_PROMPT`) y validación binaria `G2` de video/audio.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.1.2 — Orquestación de 10 Familias Independientes con Triple Redundancia Intercontinental, Estrategias `3D Web` + `Estudio Multimedia H3` y `.agents/skills/` Unificado en 7 CLIs
- **Qué se construye e instala:**
  1. **En `app/selector.py`, `app/autonomia.py`, `app/estrategias.py`, `app/motor.py` y `app/informe.py`:**
     - **Independencia real sobre 10 familias (`gemini`, `claude`, `openai`, `kimi`, `deepseek`, `qwen`, `glm`, `minimax`, `grok`, `mistral`), escalera sin empates alfabéticos y enfriamiento por `suscripcion_id`:** aplicar la matriz de prioridades por régimen de cuota de la Sección 2.1, separar `Selector.inactivos` por `suscripcion_id` (`opencode:zai-coding-plan` vs. `opencode:minimax`) y reservar `claude-fable-5-2` + `gpt-6.3-astra ultra` + `glm-5.4 max` + `grok-4.7 xhigh` + `mistral-large-4-0 high` para rescate en Ronda $\ge 2$ y arbitraje de alta entropía ($H > 0.90$) con `CircuitBreaker` en $0\text{ ms}$.
     - **Triple redundancia intercontinental entre nubes (`Asia/Global ↔ EE. UU. ↔ Europa`) con anillos escalonados (`P`, `P+3`, `P+5`):** **`glm` (`Z.ai GLM-5.4` → `QwenCloud GLM-5.3` → `Mistral EU zai-glm-5-3`)** y **`deepseek-flash` (`QwenCloud deepseek-v4.1-flash` → `MiniMax DeepSeek-Flash` → `Mistral EU deepseek-v4-1-flash-1017`)**.
     - **Precedencia determinista de estrategias especialistas (`estudio_multimedia_h3` → `imagen_multimodal` → `audio_dsp` y `web_3d_interactiva` → `web_poliglota`):** `estudio_multimedia_h3` opera con `modo_flujo="multimedia"` despachado antes del `planificar()` de solo-texto (`MiniMax-M4` `storyboard.json` → `mmx` Video `H3` 2K + Voz `speech-2.8-hd` + Música `music-3.0` → Cloud Run FFmpeg → `G2`), preservando a **Vertex AI Imagen** como titular único de imagen estática y a **Google Cloud / faster-whisper** para audio entrante; `web_3d_interactiva` (`kimi:k3.1-pro-highspeed` + `threejs-frame-conventions` / `game-*`) se evalúa antes de `web_poliglota`.
  2. **Repositorio Unificado `.agents/skills/` compartido por los 7 CLIs de código (`Claude`, `Codex`, `Kimi`, `Qwen`, `OpenCode`, `Grok` y `Mistral Vibe`) + Evaluación A/B (`skill-creator` + `claude plugin eval`):**
     - Instalar **`skill-creator@claude-plugins-official`** y publicar en `.agents/skills/` cuatro skills universales (`or27-contracts`, `sec-review`, `or27-3d-web`, `or27-media-studio`), descubiertos nativamente por los **7 CLIs de código** y evaluados cuantitativamente con `claude plugin eval`.
- **Cómo se prueba:** pruebas offline verificando independencia entre las 10 familias, triple failover intercontinental (`GLM` y `DeepSeek-Flash`), enrutamiento de `web_3d_interactiva` y `estudio_multimedia_h3`, y carga cross-CLI de `.agents/skills/`.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.1.3 — FinOps Paralelo de 9 Suscripciones y Telemetría Real de Cuotas (`mmx quota show` + Guardas `Grok` y `Mistral Vibe`)
- **Qué se construye:**
  - En **`inventario/precios_modelos.json`** y **`app/finops.py`**:
    - Añadir tarifas oficiales de lista con fecha y fuente para las 10 familias, incluyendo **`mistral-large-4-0`** (`\$0.70` input / `\$0.07` caché / `\$2.10` output por 1M), **`mistral-5-0-flash`** (`\$0.20` / `\$0.02` / `\$0.60`), **`mistral-5-0-nano`** (`\$0.10` / `\$0.01` / `\$0.30`), **`mistral-ocr-4.1`** (`\$4.00 / 1,000 págs`), `grok-4.7` (`\$2.00` / `\$0.50` / `\$6.00`), `grok-4.7-build-fast` (`\$4.00` / `\$1.00` / `\$12.00`), `MiniMax-M4` (`\$0.80` / `\$0.05` / `\$3.10`), `MiniMax-H3`, `speech-2.8-hd`, `music-3.0`, `glm-5.4`/`5.3`, `qwen4-max`, `deepseek-v4-pro-0813`, `k3.1-pro`, `gpt-6.2-sol` y `claude-opus-5-6`/`fable-5-2`.
    - Registrar `"agy"`, `"claude"`, `"codex"`, `"kimi"`, `"qwen"`, `"opencode"` (`zai-coding-plan/*` y `minimax/*` desglosados por prefijo de suscripción), `"mmx"`, `"grok"` (`grok-4.*`) y **`"vibe"`** como las **9 suscripciones** monitoreadas en `#finops` y Showback FOCUS, corrigiendo `app/finops.py:283` para que todas las rutas cubiertas por suscripción plana fijen **`desembolso_neto_usd = 0.0`** (sin confundir `total_cost_usd` estimado del CLI con gasto neto real), incorporando `minimax` y `mistral` en `_inferir_familia()` / `familias_respaldo`, y normalizando `cached_input_tokens` (`vibe`) + `cache.{read,write}` (`opencode`) en `extraer_tokens_dict_uso()`.
    - **Protectores de cuota reales y preventivos:** `consultar_cuota_minimax()` (`mmx quota show --output json`, guarda `<20 %` semanal), guarda semanal de `grok` (`total_cost_usd` acumulado), verificación de `has_paid_vibe_entitlement` en `vibe` (aplicando tope mensual protector sobre los tokens reales de `export.json` si opera en modo `api_key`, porque `export.json` reporta `cost_usd: 0.0` local), y guardas de ventana 5 h en `Fable 5.2`, `GLM-5.4` y `K3.1 Pro Highspeed`.
- **Cómo se prueba:** prueba AST de cero flotantes en `app/finops.py`, contabilidad FOCUS de las 9 suscripciones y regresiones de protectores de cuota.
- **Costo mensual de operación:** **USD \$0.00**.

---

### ETAPA 7.2 · Compuertas Deterministas, Validación 3D/WebGL y Cuádruple Auditoría de Código (`G2-Sec`, `G2-UI` y `G2+ Quadruple Review`)

#### Capacidad 7.2.1 — Compuerta `G2-Sec`: Seguridad Estática SAST (`semgrep` + `security-guidance`) y Contratos API (`42crunch`)
- **Qué se instala y construye (Grupo A.2):**
  - Instalar **`semgrep@claude-plugins-official`**, **`security-guidance@claude-plugins-official`** y **`42crunch-api-security-testing@claude-plugins-official`**.
  - Módulo **`app/verificacion_seguridad_codigo.py`** integrado en `G2`: escanea determinísticamente Python, TypeScript/JS, SQL, HTML y esquemas `/openapi.json` contra OWASP Top 10 y OWASP API Security antes de aprobar entregas, enviando `g2_sec_report.json` a `corregir()` ante hallazgos `CRITICAL`/`HIGH`.
- **Cómo se prueba:** payloads sintéticos vulnerables (SQLi, XSS, `pickle`, JWT débil, OpenAPI inseguro) verificados offline.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.2.2 — Compuerta `G2-UI`: Verificación Visual, E2E y `<canvas>`/WebGL 3D en Navegador Real (`playwright` + `chrome-devtools-mcp` + Z.ai Vision MCP)
- **Qué se instala y construye (Grupo A.1 + Validación 3D Web + `@z_ai/mcp-server`):**
  - Instalar **`playwright@claude-plugins-official`**, **`chrome-devtools-mcp@claude-plugins-official`** y **`@z_ai/mcp-server`** (Z.ai Vision MCP incluido en el GLM Coding Plan).
  - Verificador **`app/verificacion_ui_preview.py`** apuntando estrictamente al túnel privado `http://127.0.0.1:8765/preview/{id}/` (lista blanca anti-SSRF): recorre el árbol DOM de accesibilidad en escritorio y móvil, prueba formularios, exige `0 console.error` / `0 HTTP 5xx`, comprueba inicialización `<canvas>` / escena WebGL en tareas `web_3d_interactiva`, captura screenshot PNG y permite dictamen visual / diff de mockups cruzado (`zai-coding-plan/glm-5.4` + `@z_ai/mcp-server`, `gpt-6.1-terra`, `qwen4-max`, `k3.1-pro` o `gemini-3.1-pro-preview`).
- **Cómo se prueba:** pruebas offline del filtro anti-SSRF, captura de errores JS / WebGL / `HTTP 500` sobre servidor local efímero y generación de `g2_ui_report.json`.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.2.3 — Compuerta `G2+ Quadruple Code Review`: `claude ultrareview` + `codex review` + `qwen review run --json` + `grok security-auditor` (`BUGBOT.md`)
- **Qué se construye:**
  - Módulo **`app/auditoria_cloud_codigo.py`** (con reglas de invariantes `.cursor/BUGBOT.md` / `.grok/`) que ejecuta cuatro motores independientes de revisión no interactiva sobre un *worktree* Git efímero limpio de secretos/PII (con `execpolicy` `or27_readonly.rules` en Codex y `--sandbox enabled` + `GROK_CLAUDE_*=0` en Grok):
    1. **`claude ultrareview --json --no-post --trust-workspace`** (`bugs.json` multiagente en Anthropic Cloud).
    2. **`codex review --uncommitted`** (`codex-auto-review` de OpenAI).
    3. **`qwen review run --json`** (revisor estructurado con `--severity-floor` y `--effort` de Qwen Code `0.30.8`).
    4. **`grok --model grok-4.7 --agent ~/.grok/bundled/roles/security-auditor.toml --json-schema ...`** (4to auditor independiente de seguridad y lógica de xAI).
  - Deduplica y pondera hallazgos por coincidencia multi-laboratorio para alimentar rondas precisas de `corregir()`. **Activación sin colisión (`Fail-Fast`):** corre en paralelo (`ThreadPoolExecutor(max_workers=4)`, `quorum >= 2/4`) únicamente después de que `G2-Test` y `G2-Sec` estén en verde, bajo modalidad *opt-in* (`auditoria_profunda=True`) o como **única pasada de cierre** en proyectos críticos multi-archivo (jamás en bucle repetido por cada ronda de `dictaminar()`).
- **Cómo se prueba:** pruebas offline de fusión/deduplicación de los 4 formatos de salida, redacción PII previa y degradación limpia ante timeout parcial.
- **Costo mensual de operación:** **USD \$0.00**.

---

### ETAPA 7.3 · Perfiles MCP Confinados Zero-Bloat en los 7 CLIs: Pulso X / GitHub `zread` / Ciencia / `Mistral OCR 4.1` (`P1`), GCP/IaC (`P3`) y CI (`GitHub`)

#### Capacidad 7.3.1 — Perfil Confinado `P1` (`investigacion_verificada`) en los 7 CLIs + Live X (`Grok 4.7`) + `zread` (GitHub sin Clonar) + `Mistral OCR 4.1` & Prensa AFP/AP
- **Qué se instala y construye (Live X Search + Z.ai `zread` + `Mistral OCR 4.1` + Grupo B.7 + 8 MCPs científicos + `context7` en los 7 CLIs):**
  - Registrar **`claudeai-claude-science`**, instalar **`markitdown-mcp`** (conversión local limpia `.docx/.pptx/.xlsx/.pdf` → Markdown), añadir el escalón especialista **`app/mistral_ocr.py` (`mistral-ocr-latest` / OCR 4.1 con tope mensual duro de páginas)** para PDFs escaneados complejos, tablas multicelda y ecuaciones LaTeX, integrar **`zread` (`https://api.z.ai/api/mcp/zread/mcp`)** para radiografiar repositorios públicos de GitHub sin clonarlos, y habilitar **Inteligencia en Tiempo Real sobre X (Twitter)** en `grok-4.7` y cables periodísticos verificados **AFP/AP** en `vibe`:
    - Claude: `--strict-mcp-config --mcp-config <mcp_p1.json>` (`zread` + 8 MCPs científicos + `context7` + `markitdown-mcp`) + `WebSearch`.
    - Codex: `-p p1_investigacion.config.toml` (`mcp_lazy_stdio_startup` + `code_mode_host`).
    - Kimi: `--agent-file kimi_p1_science.md` + `moonshot_search`/`moonshot_fetch`.
    - Qwen: `--mcp-config <mcp_p1.json> --allowed-mcp-server-names ...`.
    - OpenCode (`GLM-5.4` y `MiniMax-M4`): `OPENCODE_CONFIG_CONTENT` efímero de solo lectura (`zread`, `web_search_prime`, `web_reader`, `/v1/coding_plan/search`, `context7`, `markitdown-mcp`, 8 MCPs científicos) con `bash/edit/write: "deny"`.
    - Grok (`grok-4.7`): omite `--disable-web-search` únicamente en `P1` bajo `GROK_SANDBOX=enabled` y `GROK_CONFIG` efímero de solo lectura (pulso en vivo sobre X + Web).
    - Mistral Vibe (`mistral-large-4-0` / `mistral-5-0-flash`): `$VIBE_HOME` efímero habilitando solo el conector nativo `web_search` (**AFP/AP**) y los 8 MCPs científicos en TOML (manteniendo apagados los 15 conectores OAuth duplicados).
  - **Enrutamiento sin estampida y bloqueo de datos sensibles:** selección de **1 buscador especialista por intención** (X en vivo → `grok-4.7`; prensa/cables → `vibe` AFP/AP; GitHub público → `zread`; ciencia/docs → 8 MCPs científicos + `context7`), **cascada documental de 3 escalones** (`pypdf`/`markitdown-mcp` local \$0 → `Mistral OCR 4.1` solo para escaneos/tablas complejas/LaTeX → `Anthropic Citations API` solo para dictámenes forenses con citas por carácter), bloqueo automático en `G0` si `contiene_sensibles=True` y escudo `<datos_no_confiables_or27 nonce="...">`.
- **Cómo se prueba:** pruebas offline de generación de perfiles `P1` para los 7 CLIs, tope de páginas de `Mistral OCR 4.1`, activación exclusiva de búsqueda X / AFP-AP en `P1`, aislamiento de `zread` y neutralización de *prompt injection*.
- **Costo mensual de operación:** **USD \$0.00** (con tope duro preventivo de páginas OCR).

---

#### Capacidad 7.3.2 — Perfil Confinado `P3` (`gcp_arquitectura_diagnostico`): Suite Oficial Google Cloud MCP (`mcp-toolbox`, `BigQuery`, `Cloud SQL`, `Developer Knowledge`, `Observability`) + `terraform`
- **Qué se instala y construye (Grupo A.3 + Grupo B.8):**
  - Configurar **Google Developer Knowledge MCP (`https://developerknowledge.googleapis.com/mcp`)**, **`googleapis/mcp-toolbox`** (`infra/mcp_toolbox_or27_readonly.yaml` con consultas SQL parametrizadas `SELECT` autenticadas por IAM sobre `or27_finops.v_focus_1_1` [`<= 50 MiB`] y `or27-pg-central`), **Google Cloud Observability MCP** y **`terraform@claude-plugins-official`**, montables bajo perfil `P3` en Claude, Codex y Qwen (incluyendo exportación opcional `telemetry.target = "gcp"`).
- **Cómo se prueba:** validación estática de `infra/mcp_toolbox_or27_readonly.yaml` (solo `SELECT`, tope `50 MiB`, cero credenciales fijas) y activación exclusiva en perfil `P3`.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.3.3 — Gobierno CI/CD con `github` MCP (Solo Lectura) y Panel UI de las 10 Familias Frontera (`#nueva`, `#inventario`, `#finops`)
- **Qué se instala y construye (Grupo A.5 + UI):**
  - Configurar **`github@claude-plugins-official`** (`github-mcp-server` en solo lectura sobre el repo `or27` con PAT *fine-grained* en Secret Manager) para diagnosticar GitHub Actions CI y PRs de Dependabot.
  - Actualizar **`app/index.html`**, **`app/ui.js`** y **`app/style.css`**:
    - Selector unificado agrupado por las **10 Familias Frontera** (`Gemini 4` · `Claude 5.6 / Fable 5.2` · `GPT-6.3 Astra / Sol Ultrafast / Terra` · `Kimi K3.1 Pro Highspeed` · `DeepSeek V4 Pro / Flash` · `Qwen 4 Max` · `GLM 5.4 Loop Multimodal` · `MiniMax M4 + Estudio H3` · `Grok 4.7 + Live X` · **`Mistral Large 4 / Mistral 5 [1.05M EU + OCR 4.1]`**), selector de estrategias/perfiles (`Estándar P0`, `3D Web Interactivo`, `Estudio Multimedia Video 2K / Voz / Música (H3)`, `Investigación Científica, GitHub Zread, OCR 4.1 & Live X P1`, `Arquitectura GCP & CI P3`, `Ejecutivo Personal P2 · HITL`) y compuertas (`G2-Sec`, `G2-UI`, `G2+ Quadruple Review`).
    - Vista **`#finops`** mostrando el ahorro desglosado de las **9 suscripciones**, el medidor oficial en tiempo real de cuota MiniMax (`mmx quota show`), las guardas de Grok y Mistral Vibe (`export.json`), y el estado de las **3 bolsas mensuales de créditos (\$100 GCP + \$100 Claude API + \$200 OpenAI API = \$400 USD/mes)**.
- **Cómo se prueba:** `node --check app/ui.js` y pruebas integrales DOM/API sin regresiones.
- **Costo mensual de operación:** **USD \$0.00**.

---

### ETAPA 7.4 · Productividad Ejecutiva Conectada (`Perfil P2` + Puente Seguro `Kimi Claw`) y Pool de \$300 USD/mes en Créditos API

#### Capacidad 7.4.1 — Perfil Confinado `P2` (*Opt-in* `Gmail/Calendar/Drive/Claude Docs`) y Perfil de Virtual Key Segura para `Kimi Claw`
- **Qué se construye:**
  - Coordinador **`app/conectores_ejecutivos.py`** estrictamente *opt-in* (`ejecutivo_personal`) con redacción PII L1, escudo `nonce` y pausa durable obligatoria **`esperando_aprobacion`** (`app/cumplimiento.py`) antes de cualquier escritura externa.
  - Plantilla de **Virtual API Key (`or27_vk_*`)** de alcance mínimo (`external_claw_trigger`) en `app/gobierno_claves.py` para conectar opcionalmente **`Kimi Claw`** sin exponer credenciales de Google Cloud.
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
  - Módulo **`evaluacion/batch_federacion.py`** que aprovecha el descuento del **-50 %** en **Anthropic Message Batches** y **OpenAI Batch API** (hasta **\$600 USD/mes equivalentes** de evaluación asíncrona cubierta por tus \$300 USD/mes de créditos API, respetando el *Fair Use* y las cuotas semanales interactivas de Qwen, Z.ai, MiniMax, Grok y Kimi) para correr la batería de 60 turnos de `evaluacion/`, muestreos `pass^5` y pruebas de regresión de `inventario/prompts.json`.
- **Cómo se prueba:** pruebas offline de lotes JSONL, descuento `-50 %` en `app/finops.py` y respeto estricto de los topes preventivos.
- **Costo mensual de operación:** **USD \$0.00 netos**.

---

## 4. Verificación, Gobernanza CI y Posicionamiento para Entrevistas de AI Solutions Architect

### Compuerta de calidad obligatoria en cada commit
1. `node --check app/ui.js` → **OK**.
2. `python -X utf8 -B -m evaluacion.eval_gate` → **OK**.
3. `python -X utf8 -B -m evaluacion.confiabilidad_mast` → **OK**.
4. `python -X utf8 -B -m app.ejecutar_pruebas` → **25/25 suites en verde** (las 24 actuales + `app.verificar_federacion_frontera`), tanto en Windows local como en GitHub Actions (`ubuntu-latest`).

### Qué demuestra esta Iteración 7 en una entrevista de AI Solutions Architect
1. **Federación Agnóstica de 10 Familias Frontera sobre 9 Suscripciones en EE. UU., Europa y Asia (`Gemini 4`, `Claude 5.6/Fable`, `GPT-6.3/Sol`, `Grok 4.7`, `Mistral Large 4 / Mistral 5`, `Kimi K3.1`, `Qwen 4`, `DeepSeek V4`, `GLM 5.4 Loop Transformer`, `MiniMax M4 2.74T MoE`):** interoperabilidad real sobre modelos propietarios, MoE dispersos y Loop Transformers (`500k–1.05M` ctx, salidas hasta **`512k` tokens**, latencias desde **`1.26 s` API**) con **triple redundancia intercontinental (`Asia/Global ↔ EE. UU. ↔ Europa`)** mediante adaptadores heterogéneos resilientes (`stream-json`, **ACP JSON-RPC por `stdin`**, aislamiento efímero `GROK_CONFIG` / `OPENCODE_CONFIG_CONTENT` / `MMX_CONFIG_DIR` / `$VIBE_HOME`, `export.json`, `structured_output` y APIs HTTPS Batch/Responses/Citations/OCR).
2. **Ruteo por Especialización Empírica, Estudio Audiovisual Determinista y Verificación Multicapa (`G0 → G1 → G2-Test/Media → G2-Sec → G2-UI/WebGL → G2+ Quadruple Review`):** combina lo mejor de cada laboratorio (`DeepSeek V4 Pro` en algoritmos, `Mistral Large 4` + `Mistral OCR 4.1` en soberanía multilingüe europea y PDFs escaneados/LaTeX + prensa AFP/AP, `Grok 4.7` en baja latencia e inteligencia en vivo sobre X/Twitter, `MiniMax-M4` + `MiniMax-H3/Speech-2.8-HD/Music-3.0` en salidas largas sin tope de 5 h y producción audiovisual 2K en Cloud Run FFmpeg, `GLM-5.4` + `zread` en refactorización multimodal e inspección de GitHub sin clonar, `Fable 5.2` en razonamiento formal, `GPT-6.2 Sol Ultrafast` en ráfagas rápidas, `K3.1 Pro Highspeed` en `3D Web`, `Qwen4-Max` en síntesis empresarial y `Gemini 4 / Vertex` en GCP) bajo validación determinista en Cloud Run, SAST (`Semgrep`), navegador real (`Playwright` + `Z.ai Vision`), `ffprobe` y cuádruple revisión de código.
3. **Gobernanza Enterprise Zero-Trust y FinOps FOCUS Multi-Suscripción con Telemetría Real de Cuota (9 Suscripciones · 9 CLIs Activos + \$400/mes en Créditos):** custodia 100 % en **Google Cloud Secret Manager**, MCPs de Google Cloud por IAM (`mcp-toolbox`), blindaje anti-cobros accidentales (`zai-coding-plan/*`, `minimax/*` M Plan, solo 1P `grok-4.*` `1×`, guarda `export.json` en `vibe`, corrección `desembolso_neto_usd = 0.0` en suscripciones planas), aislamiento de fallos por `suscripcion_id`, monitoreo de cuota real en vivo (`mmx quota show`), *Zero Context Bloat* dinámico en los 9 CLIs, un solo repositorio `.agents/skills/` para los 7 CLIs de código, respeto estricto de políticas *Fair Use* vs. pools Batch API con topes duros preventivos y broker de Virtual API Keys (`or27_vk_*`) con HITL durable.
