# Plan de Iteración 7 · Federación Multi-Nube de 7 Familias Frontera sobre 6 Suscripciones en OR27: Google AI Ultra 20x + Claude Max (`max_5x`) + ChatGPT Pro (\$200/mes) + Kimi Allegro (\$99/mes) + QwenCloud Token Plan + Z.ai GLM Coding Plan (`GLM-5.4`) y Ecosistema Oficial MCP/LSP/DevSecOps

**Fecha:** 2026-12-22  
**Base actual:** OR27 v4.3 Enterprise GenAI (`or27-lab-2026`, `us-central1`) · **GitHub Actions CI 100 % en verde (`24/24` suites offline + Eval Gate + Caos MAST + UI)**  
**Documento de origen:** [MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md) (*Sección 2: Inventarios vivos verificados de Google AI Ultra 20x [`agy 1.6.1`], Claude Max `max_5x` [`claude 2.1.354`], ChatGPT Pro \$200/mes [`codex 0.179.0`], Kimi Allegro \$99/mes [`kimi 2.10.0`], QwenCloud AI Token Plan [`qwen 0.30.8`: Qwen 4 + DeepSeek V4 + GLM 5.3] y Z.ai GLM Coding Plan [`opencode 1.19.3`: GLM 5.4 Loop Transformer `1M/128k` Multimodal + MCPs oficiales `zread`/Vision] + Sección 6: Curaduría Grupo A y Grupo B*)  
**Estado de este plan:** **Plan unificado de 6 suscripciones planas y 7 familias frontera guardado en espera de revisar la siguiente suscripción del usuario (cero código runtime ni archivos JSON de inventario modificados todavía).**

---

## 1. Principios Rectores e Invariantes Intocables

1. **Cero secretos y cero PII (`AGENTS.md`):**
   - Jamás escribir correos electrónicos, UUIDs de organización, tokens OAuth, PATs de GitHub, tokens `setup-token` ni llaves `sk-*` en el repositorio, en los tests, en los documentos ni en los logs.
   - Toda credencial externa requerida por puentes opcionales de créditos API, MCPs remotos o CI (**\$100 USD/mes Claude API**, **\$200 USD/mes OpenAI API**, **llave del GLM Coding Plan para `zread` / Z.ai MCPs remotos** o **PAT *fine-grained* de solo lectura para `github-mcp-server`**) vivirá exclusivamente en **Google Cloud Secret Manager** (`or27-anthropic-api-credits-key`, `or27-openai-api-credits-key`, `or27-zai-coding-plan-mcp-key`, `or27-github-readonly-pat`), leída con caché TTL de 15 min por `app/secretos_gcp.py` y auditada en `credential_audit_log`. Los MCPs de Google Cloud se autentican exclusivamente por **IAM / OAuth efímero**.
2. **Arquitectura *Zero Context Bloat* en los 5 CLIs (`claude`, `codex`, `kimi`, `qwen` y `opencode`):**
   - Instalar las extensiones de **Grupo A**, **Grupo B** y los MCPs de Z.ai no debe inflar el prompt de sistema ni quemar cuota compartida en tareas ordinarias.
   - OR27 mantiene por defecto el perfil **`P0` (cero MCPs y cero herramientas ordinarias de host)**:
     - En `claude`: `--tools "" --strict-mcp-config`.
     - En `codex`: `--ephemeral --ignore-user-config -s read-only --disable ...`.
     - En `kimi`: `--agent-file` con `tools: [], subagents: []` vía `kimi acp`.
     - En `qwen`: `--safe-mode --approval-mode plan --core-tools structured_output --max-tool-calls 0` (evita de raíz el error `rc=55` `FatalBudgetExceededError` en `qwen4-max` y `qwen3.8-max`).
     - En `opencode`: `run --pure --format json` con `OPENCODE_DISABLE_DEFAULT_PLUGINS=1` y `OPENCODE_CONFIG_CONTENT={"permission":{"*":"deny"},"mcp":{}}` (cero consumo de créditos MCP del Coding Plan).
   - En estrategias especializadas (`P1`, `P2`, `P3`, `G2-Sec`, `G2-UI`), OR27 monta dinámicamente solo los **2 a 4 conectores exactos** requeridos (`--mcp-config` en Claude y Qwen, `-p <perfil>.config.toml` con `code_mode_host` en Codex, `--agent-file` en Kimi y `OPENCODE_CONFIG_CONTENT` efímero en OpenCode).
3. **Arbitraje inteligente de las 6 suscripciones planas pagadas (7 familias matemáticas independientes), blindaje anti-cobros `zai/*` y respeto de *Fair Use*:**
   - El modo FinOps predeterminado permanece inamovible en **`simulacion_paralela`**: las rutas `"agy"`, `"claude"`, `"codex"`, `"kimi"`, `"qwen"` y `"opencode"` (acotado por lista blanca dura a **`zai-coding-plan/*`**, bloqueando el proveedor Pay-as-You-Go `zai/*`) registran `desembolso_neto_usd = $0.00` y jamás se bloquean por topes simulados Pay-as-You-Go.
   - **Complementariedad de cuotas, redundancia doble nube y cumplimiento de ToS:** **ChatGPT Pro \$200** (sin topes de 5 h + `gpt-6.2-sol Ultrafast`), **Google AI Ultra 20x**, **QwenCloud AI Token Plan** (`DeepSeek V4`, `Qwen 4`, `GLM 5.3`) y **Z.ai GLM Coding Plan** (**`GLM-5.4` Loop Transformer `1M/128k` Multimodal**, con 1.5x mejor eficiencia de cuota y failover automático entre nubes hacia `qwen:glm-5.3`) absorben alta concurrencia de ingeniería, mientras los protectores suaves resguardan las ventanas de 5 h de **Claude Max (`Fable 5.2` / `Opus 5.6`)**, **Z.ai (`GLM-5.4`)** y el consumo `2x` de **Kimi Allegro (`K3.1 Pro Highspeed`)**. Las baterías nocturnas masivas desatendidas (60 turnos / `pass^5`) usan exclusivamente los **\$300 USD/mes de créditos API oficiales de Anthropic + OpenAI**, respetando el *Fair Use* interactivo de los planes de Qwen, Z.ai y Kimi.
4. **Frontera Zero-Trust para Almacenamiento y Agentes Externos (`100 GB OpenAI`, `50 GB Kimi Web` y `Kimi Claw`):**
   - **GCS + Cloud SQL `pgvector` + Google Drive 30 TB** permanecen como el único almacén autoritativo con API REST completa; `/v1/files` de OpenAI se usa solo como staging efímero gratuito (`$0.00`) con borrado inmediato (bloqueando crear `Vector Stores > 1 GB`).
   - Una instancia opcional de **`Kimi Claw`** jamás recibirá credenciales de Google Cloud: solo podrá hablar con OR27 mediante una **Virtual API Key (`or27_vk_*`)** acotada por RBAC, cuotas RPM/TPM y pausa HITL durable `esperando_aprobacion`.
5. **Cero precios fijos en código y confinamiento de ejecución (`G0 → G1 → G2`):**
   - Todas las tarifas de referencia viven únicamente en **`inventario/precios_modelos.json`** (protegido por AST en `app/verificar_finops.py`).
   - Toda ejecución de código generado ocurre aislada en **Cloud Run (`UID 65534`, 0 IAM)**, **Vertex AI Sandbox** o **Google Colab MCP**, y todo contenido externo MCP pasa por el escudo `<datos_no_confiables_or27 nonce="...">` y el redactor PII L1.
6. **Commits atómicos, paridad Windows/Linux y CI siempre en verde:**
   - Mantener en verde `node --check app/ui.js`, `python -X utf8 -B -m evaluacion.eval_gate` y `python -X utf8 -B -m app.ejecutar_pruebas`, actualizando [MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md), [README.md](README.md) y [PLAN_MAESTRO_OR27.md](PLAN_MAESTRO_OR27.md).

---

## 2. Mapa Arquitectónico de las 6 Suscripciones y 7 Familias Frontera (+ \$400/mes en Créditos)

| Pilar / Suscripción | Familias y Modelos Verificados en Vivo | ¿Para qué tareas en OR27? | ¿En qué flujo / compuerta entra? | Gobierno, Seguridad y Costo |
|---|---|---|---|---|
| **1. Google AI Ultra 20x (`agy 1.6.1+`)** | **Familia 1 (`gemini`):** `Gemini 4 Carbon / Neon / Helium / Hydrogen` + **Vertex Multimodal** + **Colab GPU** + **Drive 30 TB** | Planificación, producción políglota masiva, edición/creación de imágenes, audio DSP y GPU NVIDIA | **Pilar 1** + ejecución aislada en `or27-lab-2026` | Cuota 20x + \$100/mes créditos GCP; \$0 neto |
| **2. Claude Max `max_5x` (`claude 2.1.354+`)** | **Familia 2 (`claude`):** `claude-fable-5-2`, `claude-opus-5-6`, `claude-sonnet-5-6`, `claude-haiku-5-5` (`1M` / `128k` / caché `1 h`) | Razonamiento profundo extremo (`Fable 5.2`), repositorios de `1M` con `128k` de salida continua y revisión adversarial | **Pilar 2** + Árbitro Supremo en alta entropía y rescate en ronda $\ge 2$ | Protector suave ventana 5 h / 50 % semanal + caché 1 h (`-80 %`); \$0 neto |
| **3. ChatGPT Pro \$200 (`codex 0.179.0+`)** | **Familia 3 (`openai`):** `gpt-6.3-astra` (`272k/872k`, hasta `ultra`/`persistent`, `text/image/audio`), `gpt-6.2-sol` (**`500k` `Ultrafast`**), `gpt-6.1-terra` (`500k` visual), `gpt-6-luna` | Caballo de batalla diario ultrarrápido de `500k` sin tope de 5 horas (`Sol Ultrafast`), arquitectura frontera (`Astra`) e inspección UI (`Terra`) | **Pilar 3** + absorción de ráfagas sin topes de 5 horas | Bolsa semanal Pro 200 + esfuerzos dinámicos por rol; \$0 neto |
| **4. Kimi Allegro \$99 (`kimi 2.10.0+` vía `kimi acp`)** | **Familia 4 (`kimi`):** `k3.1-pro-highspeed` y `k3.1-pro` (**2.8T MoE**, **`1.05M` ctx**, `image_in` + **`video_in`**), `kimi-for-coding` (**K2.8** `1.05M`), `kimi-for-coding-highspeed` (`256k`) | **Modelado y Apps 3D Web (`Three.js`/WebGL/simulaciones)**, análisis de `1.05M` tokens a alta velocidad (`7.48 s`) y video `.mp4` | **Pilar 4** + **Carril Especialista `web_3d_interactiva`** + transporte `kimi acp` por `stdin` (0 exposición `argv`) | 5x créditos Allegro (guarda suave `2x` → `1x`); \$0 neto |
| **5. QwenCloud AI Token Plan (`qwen 0.30.8+`)** | **Familia 5 (`qwen`):** `qwen4-max` (**2.4T MoE**, `1M` ctx, `image+video`), `qwen3.8-max`, `qwen3.8-flash`, `qwen3.7-plus`<br>**Familia 6 (`deepseek`):** `deepseek-v4-pro-0813` (**1.6T MoE**, *SWE-bench* ~`96.4 %`, `1M` ctx), `deepseek-v4.1-flash` (`1M` ctx)<br>**Respaldo Familia 7 (`glm`):** `glm-5.3` (`1M` ctx texto) | Ingeniería de código y algoritmos de élite (`DeepSeek V4 Pro`), síntesis legal/financiera/empresarial de `1M` (`Qwen4-Max`) y respaldo entre nubes para `GLM` | **Pilar 5:** producción/revisión cruzada con `--core-tools structured_output` y `--fallback-model` | Suscripción Token Plan (`telemetry.target="gcp"` opcional); \$0 neto |
| **6. Z.ai GLM Coding Plan (`opencode 1.19.3+`)** | **Titular Familia 7 (`glm`):** **`zai-coding-plan/glm-5.4`** (**Loop Transformer**, **`1M` ctx / `128k` out**, **`texto+imagen+video+PDF`**, 1.5x eficiencia de cuota), `glm-5.3` (`1M/128k`, caché auto), `glm-5.3-flash` (`1M/128k` multimodal rápido) | Arquitectura profunda Loop Transformer, refactorización multi-archivo de `1M`, conversión UI/diagrama/video/PDF → código y 7mo juez independiente | **Pilar 6 (Titular multimodal `GLM` + failover cruzado con `qwen:glm-5.3`):** `--variant <low\|high\|max>` anti-*marathon thinking* + telemetría real `step_finish.tokens` | Lista blanca dura `zai-coding-plan/*` (bloqueo `zai/*` Pay-as-You-Go); \$0 neto |
| **Triple Auditoría de Código (`G2+`)** | **`claude ultrareview --json`** + **`codex review`** (`codex-auto-review`) + **`qwen review run --json`** | Triple auditoría estática/semántica independiente sobre condiciones de carrera, lógica y seguridad | **Compuerta `G2+ Triple Review`** sobre *worktree* temporal limpio | Redacción previa L1 de secretos/PII + `execpolicy` solo lectura; \$0 neto |
| **Grupo A.1 + Z.ai Vision (UI, E2E & WebGL 3D)** | **`playwright@claude-plugins-official`** + **`chrome-devtools-mcp`** + **`@z_ai/mcp-server` (Z.ai Vision)** | Prueba funcional, visual, diff de mockups y contexto `<canvas>`/WebGL 3D (`0 console.error`, formularios, móvil/escritorio) | **Compuerta `G2-UI`** contra el Sandbox privado `http://127.0.0.1:8765/preview/{id}/` | Filtro anti-SSRF estricto a `127.0.0.1:8765/preview/*`; \$0 neto |
| **Grupo A.2 (DevSecOps)** | **`semgrep`** + **`security-guidance`** + **`42crunch-api-security-testing`** | Escaneo determinista SAST OWASP Top 10 (SQLi, XSS, JWT, SSRF, `pickle`) y contratos `/openapi.json` | **Compuerta `G2-Sec`** en milisegundos antes de aprobar código o APIs REST | Análisis estático local sin exfiltrar código; \$0 neto |
| **Grupo A.3 + B.8 (GCP & IaC)** | **Suite Oficial Google Cloud MCP** (`developerknowledge`, `googleapis/mcp-toolbox`, `BigQuery`, `Cloud SQL`, `Observability`) + **`terraform`** | Analítica SQL de solo lectura sobre `or27_finops.v_focus_1_1` y `or27-pg-central`, diagnóstico OTel/SLOs y validación IaC `hashicorp/google` | **Perfil Confinado `P3` (`gcp_arquitectura_diagnostico`)** | IAM OAuth efímero + queries parametrizadas `SELECT` (`<= 50 MiB` BQ); \$0 neto |
| **Grupo A.4 + B.6 + Plantillas + 3D** | **`pyright-lsp`** + **`typescript-lsp`** (`--experimental-lsp` en Qwen / LSP en OpenCode) + **`frontend-design`** + **`openai-templates` / `visualize`** + **`or27-3d-web`** | Tipado estático instantáneo (`-80 %` tokens), UIs Full-Stack modernas, escenas 3D interactivas y entregables Office ejecutivos | **Perfiles `P0-Web`, `P0-3D` y `P0-Office`** | Análisis estático local y plantillas/skills locales; \$0 neto |
| **Grupo A.5 (CI/CD)** | **`github@claude-plugins-official`** (`github-mcp-server`) | Diagnóstico de workflows de GitHub Actions (`OR27 CI`, `runners-cd.yml`) y PRs de Dependabot | Extensión de solo lectura en **Perfil `P3`** | PAT *fine-grained* **solo lectura** (repo `or27`) en Secret Manager; \$0 neto |
| **MCPs Científicos + B.7 + Z.ai `zread` / Web** | **`zread` (GitHub Repos sin clonar)** + **`web_search_prime` / `web_reader`** + **8 MCPs científicos** + **`claudeai-claude-science`** + **`markitdown-mcp`** + **`context7`** + **`moonshot_search/fetch`** | Radiografía instantánea de cualquier repo público de GitHub sin clonarlo (`zread`), papers con DOIs reales, búsqueda técnica viva y Office/PDF → Markdown | **Perfil Confinado `P1` (`investigacion_verificada`)** en Claude, Codex, Kimi, Qwen y OpenCode | Solo lectura + montaje exclusivo en `P1` (cuota cuidada) + escudo `nonce`; \$0 neto |
| **Grupo B.8 (Skills Cross-Agent)** | **`.agents/skills/`** (`or27-contracts`, `sec-review`, `or27-3d-web`) + **`skill-creator` / `claude plugin eval`** | Un único repositorio de skills `SKILL.md` compartido simultáneamente por **los 5 CLIs (`Claude`, `Codex`, `Kimi`, `Qwen` y `OpenCode`)** | **Proceso LLMOps Cross-Agent** | Validado con `claude plugin eval` y pruebas offline; \$0 neto |
| **Conectores `claude.ai` + `Kimi Claw`** | **`Gmail`, `Google Calendar`, `Google Drive`, `Claude Docs`** + disparador opcional **`Kimi Claw` (`or27_vk_*`)** | Productividad ejecutiva personal conectada y recepción segura opcional de encargos móviles 24/7 sin llaves GCP | **Perfil Confinado `P2` (`ejecutivo_personal`, *opt-in*) + Broker Virtual Keys** | Redacción PII L1 + escudo `nonce` + pausa HITL `esperando_aprobacion`; \$0 neto |
| **Bolsas API (\$100 Claude + \$200 OpenAI)** | **Anthropic `Citations API` + `Message Batches (-50 %)`** y **OpenAI `Responses API` + `Batch API (-50 %)`** | Dictámenes forenses sobre PDFs con citas exactas, razonamiento asíncrono `background` y baterías nocturnas `evaluacion/` / `pass^5` | **Evidencia Forense + Motor Nocturno de Evaluación Masiva** | Llaves en **Secret Manager** + topes duros (**`\$95`** Claude / **`\$190`** OpenAI = \$0 tarjeta) |

---

## 3. Plan Detallado de Implementación en 4 Etapas (12 Capacidades Atómicas)

---

### ETAPA 7.1 · Activación de las 6 Suscripciones y 7 Familias Frontera, LSPs, Diseño/3D y FinOps Multi-Suscripción *(Prioridad #1)*

#### Capacidad 7.1.1 — Adaptadores Resilientes SemVer (`claude >= 2.1.354`, `codex >= 0.179.0`, `kimi >= 2.10.0` vía `kimi acp`, `qwen >= 0.30.8` con `structured_output`, `opencode >= 1.19.3` con `GLM-5.4` y telemetría real), Streaming SSE y LSPs
- **Qué se construye e instala:**
  1. **`claude` en `app/proveedores.py` e `inventario/claude-qwen.json`:**
     - Compatibilidad SemVer `>= 2.1.354`, canónicos `claude-opus-5-6`, `claude-sonnet-5-6`, `claude-fable-5-2` y `claude-haiku-5-5` con validación gobernada por serie, `--effort` contextual, `--exclude-dynamic-system-prompt-sections` (caché efímera de 1 h) y streaming NDJSON hacia SSE.
  2. **`codex` en `app/cli_principales.py`, `inventario/adicionales.json` e `inventario/perfiles_principales.json`:**
     - Compatibilidad SemVer `>= 0.179.0`, activación de **`gpt-6.3-astra`**, **`gpt-6.2-sol`** (`500k` `Ultrafast`), **`gpt-6.1-terra`** (`500k` visual) y **`gpt-6-luna`**, esfuerzo dinámico por rol (`low` a `ultra`/`persistent`) y streaming JSONL a SSE.
  3. **`kimi` en `app/cli_principales.py`, `app/proveedores.py`, `inventario/kimi-vibe-grok.json` e `inventario/perfiles_principales.json`:**
     - Resolución automática de `~/.kimi-code/bin/kimi.exe` + SemVer `>= 2.10.0`, retiro del autobloqueo por `~/.kimi-code/mcp.json` (aislando `P0` mediante `--agent-file` con `tools: []`), cliente **`kimi acp` (JSON-RPC 2.0 por `stdin/stdout`)** para desbloquear `1,048,576` tokens sin exponer prompts en `argv`, y activación de **`k3.1-pro-highspeed`**, **`k3.1-pro`**, **`kimi-for-coding`** y **`kimi-for-coding-highspeed`** (limpiando `k3`/`k3-256k` retirados).
  4. **`qwen` en `app/proveedores.py` e `inventario/claude-qwen.json` + Higiene local de `~/.qwen/`:**
     - Compatibilidad SemVer `>= 0.30.8` en Windows/POSIX.
     - **Corrección definitiva del fallo `rc=55` (`FatalBudgetExceededError`) en `qwen4-max` y `qwen3.8-max`:** reemplazar `--approval-mode default` por `--approval-mode plan --core-tools structured_output --max-tool-calls 0`, dejando disponible únicamente la herramienta sintética de esquema JSON.
     - Activar `--fallback-model` entre modelos de la misma suscripción ante picos `429/503/529`, streaming incremental `--output-format stream-json --include-partial-messages` hacia `CONSOLE_CHUNK` SSE, y habilitar las **3 familias verificadas (`qwen4-max`, `qwen3.8-max`, `qwen3.8-flash`, `qwen3.7-plus`, `deepseek-v4-pro-0813`, `deepseek-v4.1-flash` y `glm-5.3`)**.
     - Utilidad de saneamiento no destructivo (con respaldo `.bak`) para aislar las 6 entradas antiguas `coding-intl` con `401` en `~/.qwen/settings.json` (desbloqueando `qwen3.7-plus` `1M` ctx) y limpiar los archivos temporales `.openai-logs-cleanup-*`.
  5. **`opencode` (`zai-coding-plan`) en `app/cli_adicionales.py`, `inventario/adicionales.json` e `inventario/perfiles_adicionales.json` + Higiene de `~/.config/opencode/opencode.jsonc`:**
     - Compatibilidad SemVer `>= 1.19.3` (evitando apagones tras `opencode upgrade`) y **guardarraíl duro `ruta.modelo.startswith("zai-coding-plan/")`** para bloquear cualquier llamada accidental al proveedor Pay-as-You-Go `zai/*` (manteniendo descartado `@guizmo-ai/zai-cli 0.3.5`).
     - Activar con prioridades verificadas **`zai-coding-plan/glm-5.4`** (**Loop Transformer `1M/128k`** multimodal `texto+imagen+video+PDF`), **`zai-coding-plan/glm-5.3`** (`1M/128k` con caché automática) y **`zai-coding-plan/glm-5.3-flash`** (`1M/128k` multimodal rápido), retirando `glm-5.2` y `glm-4.7` obsoletos tanto de `inventario/` como de `~/.config/opencode/opencode.jsonc` (respaldo `.bak` → `model: glm-5.4`, `small_model: glm-5.3-flash`).
     - **Extracción real de tokens y caché en `_leer()`:** capturar `step_finish.tokens` (`input`, `output`, `reasoning`, `cache.read`, `cache.write`) y persistirlos vía `guardar_uso_ultima_llamada()` para telemetría OTel GenAI y `cost_ledger` exactos.
     - Mapeo dinámico de `--variant <low|high|max>` (evitando *marathon thinking* en pasos simples con `glm-5.3-flash` / `low`, y reservando `max` con plazo `300 s` y streaming NDJSON a SSE para arquitectura compleja), más reenvío de adjuntos multimodales `-f` (`imagen/video/PDF`).
  6. **LSPs, Diseño Frontend y Plantillas Ejecutivas (Grupo A.4 + Grupo B.6 + OpenAI Templates):**
     - Instalar **`pyright-lsp@claude-plugins-official`** y **`typescript-lsp@claude-plugins-official`** (aprovechados también por `--experimental-lsp` en Qwen y LSP en OpenCode), reactivar **`frontend-design@claude-plugins-official`** en tareas `web_poliglota` e integrar guías ejecutivas de diseño Office (`openai-templates` / `visualize`).
- **Cómo se prueba:** suite offline `app/verificar_federacion_frontera.py` validando SemVer `>=` en `claude`, `codex`, `kimi`, `qwen` y `opencode`, flags `--core-tools structured_output` en Qwen, lista blanca `zai-coding-plan/*` y extracción de `step_finish.tokens` en OpenCode, transporte JSON-RPC `kimi acp` por `stdin`, esfuerzos dinámicos y streaming SSE.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.1.2 — Orquestación de 7 Familias Independientes con Redundancia Doble Nube (`GLM`), Estrategia `3D Web` y Repositorio Único `.agents/skills/` para los 5 CLIs
- **Qué se construye e instala:**
  1. **En `app/selector.py`, `app/autonomia.py`, `app/estrategias.py`, `app/motor.py` y `app/informe.py`:**
     - **Independencia real sobre 7 familias (`gemini`, `claude`, `openai`, `kimi`, `deepseek`, `qwen`, `glm`):** asignación por fortaleza empírica (ej. `deepseek-v4-pro-0813` + `claude-sonnet-5-6` + `gpt-6.2-sol Ultrafast` + **`zai-coding-plan/glm-5.4`** en código e ingeniería; `qwen4-max` + `k3.1-pro` + `claude-opus-5-6` + `glm-5.4` en síntesis multimodal de `1M` tokens; `claude-fable-5-2` + `gpt-6.3-astra ultra` + `glm-5.4 max` en arbitraje de alta entropía $H > 0.90$ y rescate de Ronda $\ge 2$) con `CircuitBreaker` en $0\text{ ms}$.
     - **Redundancia cruzada de doble nube para la familia `glm`:** titular multimodal **`opencode:zai-coding-plan/glm-5.4`** (Z.ai directo) con failover automático sin pérdida de familia hacia **`qwen:glm-5.3`** (Alibaba QwenCloud).
     - **Estrategia especialista `web_3d_interactiva` (`Three.js` / `WebGL` / simulaciones espaciales):** prioriza `kimi:kimi-code/k3.1-pro-highspeed` con despliegue automático al Sandbox privado de Cloud Run (`/preview/{id}/`).
     - Aprovechamiento de entradas `500k–1.05M` y salidas continuas `128k` sin fragmentación artificial.
  2. **Repositorio Unificado `.agents/skills/` compartido por los 5 CLIs (`Claude`, `Codex`, `Kimi`, `Qwen` y `OpenCode`) + Evaluación A/B (`skill-creator` + `claude plugin eval`):**
     - Instalar **`skill-creator@claude-plugins-official`** y publicar en `.agents/skills/` tres skills universales (`or27-contracts`, `sec-review`, `or27-3d-web`) consumidos simultáneamente por los 5 CLIs, evaluados cuantitativamente con `claude plugin eval`.
- **Cómo se prueba:** pruebas offline verificando independencia entre las 7 familias, failover doble nube `Z.ai GLM-5.4 → QwenCloud GLM-5.3`, enrutamiento de `web_3d_interactiva`, consenso multi-familia sin empates y carga cross-CLI de `.agents/skills/`.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.1.3 — FinOps Paralelo de 6 Suscripciones Planas (`Ultra 20x + Max 5x + Pro 200 + Allegro 99 + Qwen Token Plan + Z.ai GLM Coding Plan`) y Protectores de Cuota
- **Qué se construye:**
  - En **`inventario/precios_modelos.json`** y **`app/finops.py`**:
    - Añadir tarifas oficiales de lista con fecha y fuente (`docs.z.ai`, etc.) para `claude-opus-5-6`, `claude-sonnet-5-6`, `claude-fable-5-2`, `gpt-6.2-sol`, `gpt-6.1-terra`, `kimi-code/k3.1-pro`, `kimi-code/k3.1-pro-highspeed`, `qwen4-max`, `qwen3.8-max`, `qwen3.8-flash`, `deepseek-v4-pro-0813`, `deepseek-v4.1-flash`, **`glm-5.4`** (`\$1.40` input / `\$0.26` caché / `\$4.40` output por 1M), **`glm-5.3`** (`\$1.40` / `\$0.26` / `\$4.40`) y **`glm-5.3-flash`** (`\$0.15` / `\$0.03` / `\$0.50`).
    - Registrar `"agy"`, `"claude"`, `"codex"`, `"kimi"`, `"qwen"` y `"opencode"` (`zai-coding-plan/*`) como rutas cubiertas por suscripción plana (`desembolso_neto_usd = $0.00`), desglosando en `#finops` y en Showback FOCUS el ahorro generado por cada una de tus **6 suscripciones**.
    - Protectores suaves de ventana interactiva para resguardar `Fable 5.2` (5 h / 50 % semanal en Claude Max), `GLM-5.4` (5 h en Z.ai → conmutando suavemente a `qwen:glm-5.3` o `glm-5.3-flash`) y `K3.1 Pro Highspeed` (`2x` en Kimi Allegro), sin bloquear elecciones explícitas del usuario.
- **Cómo se prueba:** prueba AST de cero flotantes en `app/finops.py`, contabilidad FOCUS de las 6 suscripciones y regresiones de los protectores suaves de cuota.
- **Costo mensual de operación:** **USD \$0.00**.

---

### ETAPA 7.2 · Compuertas Deterministas, Validación 3D/WebGL y Triple Auditoría de Código (`G2-Sec`, `G2-UI` y `G2+ Triple Review`)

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

#### Capacidad 7.2.3 — Compuerta `G2+ Triple Code Review`: `claude ultrareview` + `codex review` + `qwen review run --json`
- **Qué se construye:**
  - Módulo **`app/auditoria_cloud_codigo.py`** que ejecuta los tres motores independientes de revisión no interactiva sobre un *worktree* Git efímero limpio de secretos/PII (con `execpolicy` `or27_readonly.rules` en Codex):
    1. **`claude ultrareview --json --no-post --trust-workspace`** (`bugs.json` multiagente en Anthropic Cloud).
    2. **`codex review --uncommitted`** (`codex-auto-review` de OpenAI).
    3. **`qwen review run --json`** (revisor estructurado con `--severity-floor` y `--effort` de Qwen Code `0.30.8`).
  - Deduplica y pondera hallazgos por coincidencia multi-proveedor para alimentar rondas precisas de `corregir()`.
- **Cómo se prueba:** pruebas offline de fusión/deduplicación de los 3 formatos de salida, redacción PII previa y degradación limpia ante timeout parcial.
- **Costo mensual de operación:** **USD \$0.00**.

---

### ETAPA 7.3 · Perfiles MCP Confinados Zero-Bloat en los 5 CLIs: Repositorios/Ciencia/Docs (`P1` con `zread`), GCP/IaC (`P3`) y CI (`GitHub`)

#### Capacidad 7.3.1 — Perfil Confinado `P1` (`investigacion_verificada`) Paritario en Claude, Codex, Kimi, Qwen y OpenCode + `zread` (GitHub sin Clonar)
- **Qué se instala y construye (Z.ai `zread` / `web_search_prime` / `web_reader` + Grupo B.7 + 8 MCPs científicos + `context7` en los 5 CLIs):**
  - Registrar **`claudeai-claude-science`**, instalar **`markitdown-mcp`** (conversión local limpia `.docx/.pptx/.xlsx/.pdf` → Markdown), integrar los MCPs remotos oficiales incluidos en tu **Z.ai GLM Coding Plan** — en especial **`zread` (`https://api.z.ai/api/mcp/zread/mcp`)** para radiografiar estructura, código fuente, READMEs e issues de **cualquier repositorio público de GitHub sin clonarlo en disco**, más `web_search_prime` y `web_reader` — y generar dinámicamente configs efímeras de solo lectura para los **5 CLIs**:
    - Claude: `--strict-mcp-config --mcp-config <mcp_p1.json>` (`zread` + 8 MCPs científicos + `context7` + `markitdown-mcp`) + `WebSearch`.
    - Codex: `-p p1_investigacion.config.toml` (`mcp_lazy_stdio_startup` + `code_mode_host`).
    - Kimi: `--agent-file kimi_p1_science.md` + `moonshot_search`/`moonshot_fetch`.
    - Qwen: `--mcp-config <mcp_p1.json> --allowed-mcp-server-names ...`.
    - OpenCode (`GLM-5.4`): `OPENCODE_CONFIG_CONTENT` efímero habilitando solo los MCPs de lectura (`zread`, `web_search_prime`, `web_reader`, `context7`, `markitdown-mcp`, 8 MCPs científicos) con `bash: "deny"`, `edit: "deny"`, `write: "deny"` (garantizando `0` gasto de créditos MCP del Coding Plan fuera de `P1`).
  - Bloqueo automático en `G0` si `contiene_sensibles=True` y escudo `<datos_no_confiables_or27 nonce="...">`.
- **Cómo se prueba:** pruebas offline de generación de perfiles `P1` para los 5 CLIs, aislamiento de `zread` en `P0`, conversión Markdown y neutralización de *prompt injection*.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.3.2 — Perfil Confinado `P3` (`gcp_arquitectura_diagnostico`): Suite Oficial Google Cloud MCP (`mcp-toolbox`, `BigQuery`, `Cloud SQL`, `Developer Knowledge`, `Observability`) + `terraform`
- **Qué se instala y construye (Grupo A.3 + Grupo B.8):**
  - Configurar **Google Developer Knowledge MCP (`https://developerknowledge.googleapis.com/mcp`)**, **`googleapis/mcp-toolbox`** (`infra/mcp_toolbox_or27_readonly.yaml` con consultas SQL parametrizadas `SELECT` autenticadas por IAM sobre `or27_finops.v_focus_1_1` [`<= 50 MiB`] y `or27-pg-central`), **Google Cloud Observability MCP** y **`terraform@claude-plugins-official`**, montables bajo perfil `P3` en Claude, Codex y Qwen (incluyendo exportación opcional `telemetry.target = "gcp"`).
- **Cómo se prueba:** validación estática de `infra/mcp_toolbox_or27_readonly.yaml` (solo `SELECT`, tope `50 MiB`, cero credenciales fijas) y activación exclusiva en perfil `P3`.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.3.3 — Gobierno CI/CD con `github` MCP (Solo Lectura) y Panel UI de las 7 Familias Frontera (`#nueva`, `#inventario`, `#finops`)
- **Qué se instala y construye (Grupo A.5 + UI):**
  - Configurar **`github@claude-plugins-official`** (`github-mcp-server` en solo lectura sobre el repo `or27` con PAT *fine-grained* en Secret Manager) para diagnosticar GitHub Actions CI y PRs de Dependabot.
  - Actualizar **`app/index.html`**, **`app/ui.js`** y **`app/style.css`**:
    - Selector unificado agrupado por las **7 Familias Frontera** (`Gemini 4` · `Claude 5.6 / Fable 5.2` · `GPT-6.3 Astra / Sol Ultrafast / Terra` · `Kimi K3.1 Pro Highspeed` · `DeepSeek V4 Pro / Flash` · `Qwen 4 Max` · `GLM 5.4 Loop Multimodal [Z.ai + Failover QwenCloud]`), selector de estrategias/perfiles (`Estándar P0`, `3D Web Interactivo`, `Investigación & GitHub Zread P1`, `Arquitectura GCP & CI P3`, `Ejecutivo Personal P2 · HITL`) y compuertas (`G2-Sec`, `G2-UI`, `G2+ Triple Review`).
    - Vista **`#finops`** mostrando el ahorro desglosado de las **6 suscripciones planas** y el estado de las **3 bolsas mensuales de créditos (\$100 GCP + \$100 Claude API + \$200 OpenAI API = \$400 USD/mes)**.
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
  - Módulo **`evaluacion/batch_federacion.py`** que aprovecha el descuento del **-50 %** en **Anthropic Message Batches** y **OpenAI Batch API** (hasta **\$600 USD/mes equivalentes** de evaluación asíncrona cubierta por tus \$300 USD/mes de créditos API, respetando el *Fair Use* interactivo de Qwen, Z.ai y Kimi) para correr la batería de 60 turnos de `evaluacion/`, muestreos `pass^5` y pruebas de regresión de `inventario/prompts.json`.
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
1. **Federación Agnóstica de 7 Familias Frontera sobre 6 Nubes (`Gemini 4`, `Claude 5.6/Fable`, `GPT-6.3/Sol`, `Kimi K3.1`, `Qwen 4`, `DeepSeek V4`, `GLM 5.4 Loop Transformer`):** interoperabilidad real sobre modelos propietarios, MoE dispersos y arquitecturas Loop Transformer (`1M+` ctx, `128k` out) con redundancia cruzada entre nubes (`Z.ai directo` ↔ `Alibaba QwenCloud`) mediante adaptadores heterogéneos resilientes (`stream-json`, **ACP JSON-RPC por `stdin`**, configuración efímera `OPENCODE_CONFIG_CONTENT`, herramientas sintéticas `structured_output` y APIs HTTPS Batch/Responses/Citations).
2. **Ruteo por Especialización Empírica y Verificación Multicapa (`G0 → G1 → G2-Test → G2-Sec → G2-UI/WebGL → G2+ Triple Review`):** combina lo mejor de cada laboratorio (`DeepSeek V4 Pro` en algoritmos, `GLM-5.4` en refactorización multimodal Loop Transformer + `zread` sobre repositorios GitHub sin clonado, `Fable 5.2` en razonamiento formal, `GPT-6.2 Sol Ultrafast` en iteración rápida de `500k`, `K3.1 Pro Highspeed` en `3D Web`, `Qwen4-Max` en síntesis empresarial de `1M` y `Gemini 4 / Vertex` en ejecución/medios GCP) bajo validación aislada en Cloud Run, SAST (`Semgrep`), navegador real (`Playwright` + `Z.ai Vision`) y triple revisión de código.
3. **Gobernanza Enterprise Zero-Trust y FinOps FOCUS Multi-Suscripción (6 Suscripciones + \$400/mes en Créditos):** MCPs de Google Cloud por IAM (`mcp-toolbox`), blindaje anti-cobros accidentales (`zai-coding-plan/*` vs `zai/*`), *Zero Context Bloat* dinámico en los 5 CLIs, respeto estricto de políticas *Fair Use* vs. pools Batch API con topes duros preventivos y broker de Virtual API Keys (`or27_vk_*`) con HITL durable.
