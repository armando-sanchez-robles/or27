### Inventario vivo verificado de suscripción Claude Max (`max_5x`) y Claude Code `2.1.354`

> **Estado de integración en OR27:** *Discovery completado y plan detallado guardado en [PLAN_ITERACION_7.md](../../../../docs/planes_historicos/PLAN_ITERACION_7.md); pendiente de preguntas / aprobación del usuario antes de modificar `app/proveedores.py`, `inventario/claude-qwen.json` o `inventario/precios_modelos.json`.*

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
