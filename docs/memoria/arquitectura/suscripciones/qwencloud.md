### Inventario vivo verificado de suscripción QwenCloud AI Token Plan (Global/Intl) y Qwen Code CLI `0.30.8`

> **Estado de integración en OR27:** *Discovery completado e integrado formalmente en [PLAN_ITERACION_7.md](../../../../docs/planes_historicos/PLAN_ITERACION_7.md) como el 5to pilar de suscripción plana (sumando 3 familias independientes: `Qwen 4`, `DeepSeek V4` y `GLM 5.3` para un total de 7 familias frontera en OR27), en espera de inventariar la siguiente suscripción del usuario.*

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
