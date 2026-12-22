# Plan de Iteración 7 · Tríada Frontera Multi-Nube en OR27: Google AI Ultra 20x + Claude Max (`max_5x`) + ChatGPT Pro (\$200/mes) y Ecosistema Oficial MCP/LSP/DevSecOps

**Fecha:** 2026-12-21  
**Base actual:** OR27 v4.3 Enterprise GenAI (`or27-lab-2026`, `us-central1`) · **GitHub Actions CI 100 % en verde (`24/24` suites offline + Eval Gate + Caos MAST + UI)**  
**Documento de origen:** [MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md) (*Sección 2: Inventarios vivos verificados de Google AI Ultra 20x, Claude Max `max_5x` [`claude 2.1.354`] y ChatGPT Pro \$200/mes [`codex 0.179.0`] + Sección 6: Curaduría Grupo A y Grupo B*)  
**Estado de este plan:** **Plan unificado de la Tríada Frontera guardado en espera de aprobación del usuario (cero código runtime ni archivos JSON de inventario modificados todavía).**

---

## 1. Principios Rectores e Invariantes Intocables

1. **Cero secretos y cero PII (`AGENTS.md`):**
   - Jamás escribir correos electrónicos, UUIDs de organización, tokens OAuth, PATs de GitHub, tokens `setup-token` ni llaves `sk-ant-*` / `sk-proj-*` en el repositorio, en los tests, en los documentos ni en los logs.
   - Toda credencial externa requerida por puentes opcionales de créditos API o CI (**\$100 USD/mes Claude API**, **\$200 USD/mes OpenAI API** o **PAT *fine-grained* de solo lectura para `github-mcp-server`**) vivirá exclusivamente en **Google Cloud Secret Manager** (`or27-anthropic-api-credits-key`, `or27-openai-api-credits-key`, `or27-github-readonly-pat`), leída con caché TTL de 15 min por `app/secretos_gcp.py` y auditada en `credential_audit_log`. Los MCPs de Google Cloud se autentican exclusivamente por **IAM / OAuth efímero**.
2. **Arquitectura *Zero Context Bloat* en ambos CLIs (`claude` y `codex`):**
   - Instalar las extensiones de **Grupo A** y **Grupo B** no debe inflar el prompt de sistema ni quemar cuota en tareas ordinarias.
   - OR27 mantiene por defecto el perfil **`P0` (cero MCPs y cero herramientas de host)** tanto en `claude` (`--tools "" --strict-mcp-config`) como en `codex` (`--ephemeral --ignore-user-config -s read-only --disable ...`), y monta dinámicamente en `/tmp` solo los **2 a 4 conectores exactos** que requiera la estrategia activa (`--mcp-config <perfil.json>` en Claude / `-p <perfil>.config.toml` con `mcp_lazy_stdio_startup` y `code_mode_host` en Codex).
3. **Arbitraje inteligente de las 3 suscripciones pagadas (Google AI Ultra 20x + Claude Max `max_5x` + ChatGPT Pro \$200):**
   - El modo FinOps predeterminado permanece inamovible en **`simulacion_paralela`**: las rutas `"agy"`, `"claude"` y `"codex"` registran `desembolso_neto_usd = $0.00` y nunca se frenan por topes simulados Pay-as-You-Go.
   - **Complementariedad física de cuotas:** como **Claude Max (`max_5x`)** tiene ventanas móviles de **5 horas** (+ tope del 50 % semanal en `Fable 5.2`), mientras que **ChatGPT Pro \$200 NO tiene topes de 5 horas** (bolsa semanal amplia + `gpt-6.2-sol Ultrafast`) y **Google AI Ultra tiene capacidad 20x**, OR27 balancea la carga pesada continua entre **Google Ultra + ChatGPT Pro 200 + Claude Sonnet 5.6**, protegiendo siempre tu ventana interactiva personal de `Opus 5.6` y `Fable 5.2`.
4. **Regla estricta sobre almacenamiento OpenAI (`100 GB`) vs. Google Cloud (`GCS + Cloud SQL + Drive 30 TB`):**
   - Los **100 GB de *Library Storage*** de ChatGPT Pro viven exclusivamente en la interfaz web/app de ChatGPT (sin API REST pública), mientras que los **100 GB de `OpenAI Files API` (`/v1/files`)** son gratuitos para archivos crudos de staging pero cobran `\$0.10/GB/día` si se indexan >1 GB en `Vector Stores`. Por tanto, **GCS + Cloud SQL `pgvector` + Google Drive 30 TB** permanecen como el único almacén autoritativo de OR27, usando `/v1/files` solo como staging efímero con expiración automática (`<= 1 GB` si se usa Vector Store temporal, `\$0.00` de cargo por almacenamiento).
5. **Cero precios fijos en código y confinamiento Zero-Trust (`G0 → G1 → G2`):**
   - Todas las tarifas de referencia viven únicamente en **`inventario/precios_modelos.json`** (protegido por AST en `app/verificar_finops.py`).
   - Ningún modelo ejecuta código en el host Windows: toda ejecución de software generado ocurre en **Cloud Run (`UID 65534`, 0 IAM)**, **Vertex AI Sandbox** o **Google Colab MCP**, y todo dato externo MCP pasa por el escudo `<datos_no_confiables_or27 nonce="...">` y el redactor PII L1.
6. **Commits atómicos, paridad Windows/Linux y CI siempre en verde:**
   - En cada capacidad se mantiene en verde `node --check app/ui.js`, `python -X utf8 -B -m evaluacion.eval_gate` y `python -X utf8 -B -m app.ejecutar_pruebas`, actualizando [MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md), [README.md](README.md) y [PLAN_MAESTRO_OR27.md](PLAN_MAESTRO_OR27.md).

---

## 2. Mapa Arquitectónico de la Tríada Frontera (`Google` + `Anthropic` + `OpenAI` + \$400/mes en Créditos)

| Pilar / Origen | Recurso Verificado | ¿Para qué tareas en OR27? | ¿En qué flujo / compuerta entra? | Gobierno, Seguridad y Costo |
|---|---|---|---|---|
| **Google AI Ultra 20x (`agy 1.6.1+`)** | **`Gemini 4 Carbon / Neon / Helium / Hydrogen`** + **Vertex Multimodal** + **Colab GPU** + **Drive 30 TB** | Planificación, producción políglota de alto volumen, imagen/audio/embeddings y cómputo GPU NVIDIA | **Pilar 1 de la Tríada** + ejecución aislada en `or27-lab-2026` | Cuota 20x + \$100/mes créditos GCP; \$0 neto |
| **Claude Max `max_5x` (`claude 2.1.354+`)** | **`claude-fable-5-2`**, **`claude-opus-5-6`**, **`claude-sonnet-5-6`**, **`claude-haiku-5-5`** (`1M` / `128k` / caché `1 h`) | Razonamiento profundo extremo (`Fable 5.2`), repositorios/documentos de `1M` con `128k` de salida continua y revisión cruzada | **Pilar 2 de la Tríada** + Árbitro de alta entropía y rescate en ronda $\ge 2$ | Protector suave de ventana 5 h / 50 % semanal + caché 1 h (`-80 %`); \$0 neto |
| **ChatGPT Pro \$200 (`codex 0.179.0+`)** | **`gpt-6.3-astra`** (`272k/872k`, esfuerzos hasta `ultra`/`persistent`, `text/image/audio`), **`gpt-6.2-sol`** (**`500k` `Ultrafast`**), **`gpt-6.1-terra`** (`500k` visual), **`gpt-6-luna`** | Caballo de batalla diario ultrarrápido de `500k` sin tope de 5 horas (`Sol Ultrafast`), arquitectura frontera (`Astra`) e inspección visual UI (`Terra`) | **Pilar 3 de la Tríada:** consenso **2-de-3 tri-proveedor** (`Google` vs `Anthropic` vs `OpenAI`) y absorción de ráfagas sin topes de 5 h | Bolsa semanal Pro 200 + esfuerzos dinámicos por rol; \$0 neto |
| **Auditoría Cloud Dual (Max + Pro)** | **`claude ultrareview --json --no-post`** + **`codex review`** (`codex-auto-review`) | Doble auditoría adversarial de bugs sutiles, condiciones de carrera, lógica y seguridad | **Compuerta `G2+ Dual Cloud Review`** sobre *worktree* temporal limpio | Redacción previa L1 de secretos/PII + `execpolicy` solo lectura; \$0 neto |
| **Grupo A.1 (UI/E2E)** | **`playwright@claude-plugins-official`** + **`chrome-devtools-mcp`** *(y `browser_use` CDP en Codex)* | Prueba funcional y visual en navegador real (`0 console.error`, formularios, móvil/escritorio) | **Compuerta `G2-UI`** contra el Sandbox privado `http://127.0.0.1:8765/preview/{id}/` | Filtro anti-SSRF estricto a `127.0.0.1:8765/preview/*`; \$0 neto |
| **Grupo A.2 (DevSecOps)** | **`semgrep`** + **`security-guidance`** + **`42crunch-api-security-testing`** | Escaneo determinista SAST OWASP Top 10 (SQLi, XSS, JWT, SSRF, `pickle`) y contratos `/openapi.json` | **Compuerta `G2-Sec`** en milisegundos antes de aprobar código o APIs REST | Análisis estático local sin exfiltrar código; \$0 neto |
| **Grupo A.3 + B.8 (GCP & IaC)** | **Suite Oficial Google Cloud MCP** (`developerknowledge`, `googleapis/mcp-toolbox`, `BigQuery`, `Cloud SQL`, `Observability`) + **`terraform`** | Analítica SQL de solo lectura sobre `or27_finops.v_focus_1_1` y `or27-pg-central`, diagnóstico OTel/SLOs y validación IaC `hashicorp/google` | **Perfil Confinado `P3` (`gcp_arquitectura_diagnostico`)** disponible en Claude y Codex | IAM OAuth efímero + queries parametrizadas `SELECT` (`<= 50 MiB` BQ); \$0 neto |
| **Grupo A.4 + B.6 + Plantillas Codex** | **`pyright-lsp`** + **`typescript-lsp`** + **`frontend-design`** + **`openai-templates 0.1.1` / `visualize 1.1.1`** | Tipado estático instantáneo (`-80 %` tokens), UIs Full-Stack de alto diseño y entregables Office (`.xlsx/.pptx/.docx`) con acabado ejecutivo | **Perfil `P0-Web` y `P0-Office`** + pre-chequeo de tipos antes de Cloud Run | Análisis estático local y plantillas locales verificadas; \$0 neto |
| **Grupo A.5 (CI/CD)** | **`github@claude-plugins-official`** (`github-mcp-server`) | Diagnóstico de workflows de GitHub Actions (`OR27 CI`, `runners-cd.yml`) y PRs de Dependabot | Extensión de solo lectura en **Perfil `P3`** | PAT *fine-grained* **solo lectura** (repo `or27`) en Secret Manager; \$0 neto |
| **MCPs Existentes + Grupo B.7** | **8 MCPs científicos** (ya en Claude y Codex) + **`claudeai-claude-science`** + **`markitdown-mcp`** + **`context7`** | Revisiones sistemáticas con DOIs reales y conversión limpia Office/PDF → Markdown | **Perfil Confinado `P1` (`investigacion_verificada`)** en Claude y Codex (`code_mode_host`) | Solo lectura + escudo `nonce` anti-*prompt injection*; \$0 neto |
| **Grupo B.8 (Skills Cross-CLI)** | **`.agents/skills/or27-contracts/SKILL.md`** + **`skill-creator` / `claude plugin eval`** + **`.rules` Codex** | Enseñar contratos de OR27 simultáneamente a Claude y Codex y medir su ganancia A/B | **Proceso LLMOps Cross-Agent** | Validado con `claude plugin eval` y pruebas offline; \$0 neto |
| **Conectores `claude.ai`** | **`Gmail`, `Google Calendar`, `Google Drive`, `Claude Docs`** | Productividad ejecutiva personal conectada (agenda + correo + documentos Drive → entregables) | **Perfil Confinado `P2` (`ejecutivo_personal`, 100 % *opt-in*)** | Redacción PII L1 + escudo `nonce` + pausa HITL `esperando_aprobacion`; \$0 neto |
| **Bolsas API (\$100 Claude + \$200 OpenAI)** | **Anthropic `Citations API` + `Message Batches (-50 %)`** y **OpenAI `Responses API` + `Batch API (-50 %)`** | Dictámenes forenses sobre PDFs con citas exactas, razonamiento asíncrono `background` y baterías nocturnas `evaluacion/` / `pass^5` (equivalentes a \$600 de inferencia batch!) | **Flujo de Evidencia Forense + Motor Nocturno de Evaluación Masiva** | Llaves en **Secret Manager** + topes duros preventivos (**`\$95`** Claude / **`\$190`** OpenAI = \$0 tarjeta) |

---

## 3. Plan Detallado de Implementación en 4 Etapas (12 Capacidades Atómicas)

---

### ETAPA 7.1 · Activación de la Tríada Frontera (`Claude 5.6/Fable` + `Codex GPT-6.3/Sol Ultrafast` + `Gemini 4`), LSPs, Diseño y FinOps Tri-Suscripción *(Prioridad #1)*

#### Capacidad 7.1.1 — Adaptadores Resilientes SemVer (`claude >= 2.1.354` y `codex >= 0.179.0`), Streaming SSE, Caché 1 h, Esfuerzo Dinámico, LSPs y Diseño Web/Office
- **Qué se construye e instala:**
  1. **Reactivación resiliente de `claude` en `app/proveedores.py` e `inventario/claude-qwen.json`:**
     - Compatibilidad SemVer `>= 2.1.354`, canónicos `claude-opus-5-6`, `claude-sonnet-5-6`, `claude-fable-5-2` y `claude-haiku-5-5` con validación gobernada por serie (`claude-opus-5-*`, etc.), `--effort` contextual, `--exclude-dynamic-system-prompt-sections` (caché efímera de 1 h) y streaming NDJSON hacia `CONSOLE_CHUNK` SSE.
  2. **Reactivación resiliente y modernización de `codex` en `app/cli_principales.py`, `inventario/adicionales.json` e `inventario/perfiles_principales.json`:**
     - Reemplazar comparación exacta `"0.177.4"` por compatibilidad SemVer `>= 0.179.0` sobre el binario nativo `codex.exe`.
     - Habilitar los **4 modelos verificados en vivo de ChatGPT Pro \$200**: **`gpt-6.3-astra`** (`272k/872k`), **`gpt-6.2-sol`** (`500k/872k` con tier **`Ultrafast`**), **`gpt-6.1-terra`** (`500k/872k` visual/UI) y **`gpt-6-luna`** (`272k/872k` económico).
     - Sustituir el esfuerzo fijo `low` por **esfuerzo dinámico según rol y ronda** (`low` en `luna`/texto simple, `medium`/`high` en `gpt-6.2-sol` para código/revisión diaria, `high`/`xhigh`/`ultra` en `gpt-6.3-astra` para planificación compleja y rescate) y activar resúmenes de progreso JSONL hacia la consola SSE.
  3. **LSPs, Diseño Frontend y Plantillas Ejecutivas (Grupo A.4 + Grupo B.6 + OpenAI Templates/Visualize):**
     - Instalar **`pyright-lsp@claude-plugins-official`** y **`typescript-lsp@claude-plugins-official`** para chequeo estático instantáneo en Python 3.13 y TypeScript (`tsx`)/JS.
     - Reactivar contextualmente **`frontend-design@claude-plugins-official`** en tareas `web_poliglota` y exponer guías estructurales de diseño ejecutivo (inspiradas en `openai-templates` / `visualize`) para entregables `.xlsx`, `.pptx`, `.docx` y dashboards HTML.
- **Cómo se prueba:** nueva suite offline `app/verificar_triada_frontera.py` validando SemVer `>=` tanto en `claude` (`2.1.354` → `2.1.400`) como en `codex` (`0.179.0` → `0.185.0`), esfuerzos dinámicos, streaming JSONL/NDJSON, caché 1 h y perfiles `P0`/`P0-Web` sin romper suites históricas.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.1.2 — Orquestación Tri-Proveedor (`Google` ↔ `Anthropic` ↔ `OpenAI`), Consenso 2-de-3 sin Empates, Salidas `128k`/`500k` y Skill Cross-Agent Evaluado
- **Qué se construye e instala:**
  1. **En `app/selector.py`, `app/autonomia.py`, `app/motor.py` y `app/informe.py`:**
     - **Independencia tri-nube y balanceo inteligente de cuotas:** rotar y revisar cruzando infraestructuras físicas distintas (**Gemini 4 en Google** ↔ **Claude 5.6 en Anthropic** ↔ **GPT-6.2 Sol Ultrafast / GPT-6.3 Astra en OpenAI**), aprovechando la bolsa semanal sin tope de 5 horas de **ChatGPT Pro 200** y la cuota **20x de Google Ultra** para absorber carga intensiva sin desgastar la ventana de 5 horas de Claude Max.
     - **Panel de Consenso Tri-Familia (2-de-3 real) y Árbitro `Fable 5.2` / `Astra Ultra`:** en decisiones frontera de alta entropía ($H > 0.90$) o rescates en Ronda $\ge 2$, consultar las **3 familias independientes (`gemini`, `claude`, `openai`)**, eliminando bloqueos 1-contra-1 y reservando `claude-fable-5-2` + `gpt-6.3-astra (xhigh/ultra)` para los casos de máxima complejidad algorítmica.
     - Aprovechar entradas de `500k–1M` y salidas continuas de `128k` para entregas masivas coherentes sin fragmentación innecesaria.
  2. **Skill Cross-Agent Estándar `.agents/skills/or27-contracts/` + Evaluación A/B (`skill-creator` + `claude plugin eval`):**
     - Instalar **`skill-creator@claude-plugins-official`** y crear `.agents/skills/or27-contracts/SKILL.md` (compatible simultáneamente con **Claude Code** y **OpenAI Codex CLI**), empaquetando `CONTRATO_ARRANQUE_WEB` (`HOST`/`PORT`/`DB_PATH`), invariantes FinOps y reglas Zero-Trust con suite de evaluación `claude plugin eval`.
- **Cómo se prueba:** pruebas offline verificando rotación entre las 3 familias/nubes, resolución determinista 2-de-3 en consenso tri-familia, failover en $0\text{ ms}$ si caen 1 o 2 proveedores y validación del manifiesto del skill cross-agent.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.1.3 — FinOps Paralelo Tri-Suscripción (`Ultra 20x + Max 5x + Pro 200`) y Protector Suave de Ventanas de Cuota
- **Qué se construye:**
  - En **`inventario/precios_modelos.json`** y **`app/finops.py`**:
    - Añadir tarifas oficiales de lista para `claude-opus-5-6`, `claude-sonnet-5-6`, `claude-fable-5-2`, `gpt-6.2-sol` y `gpt-6.1-terra` (junto a las ya presentes de `gpt-6.3-astra`, `gpt-6-luna` y `gemini-4-*`).
    - Registrar `"agy"`, `"claude"` y `"codex"` como rutas cubiertas por suscripción plana (`desembolso_neto_usd = $0.00`), desglosando en `#finops` y en el Showback FOCUS el ahorro aportado por cada una de tus 3 suscripciones (**Google AI Ultra 20x**, **Claude Max 5x** y **ChatGPT Pro \$200**).
    - Implementar el **Protector Suave de Ventana Interactiva** que vigila la ventana móvil de 5 h / cupo semanal de `Fable 5.2` en Claude Max y, cuando se acerca al margen de reserva personal en llamadas automáticas, desvía transparentemente hacia **`gpt-6.3-astra` / `gpt-6.2-sol` (sin tope de 5 h)** o **`Gemini 4 Carbon`**, sin bloquear jamás elecciones explícitas del usuario.
- **Cómo se prueba:** prueba AST de cero flotantes en `app/finops.py`, contabilidad FOCUS de las 3 suscripciones y conmutación automática hacia `codex`/`agy` al activarse la reserva protectora de 5 h de Claude.
- **Costo mensual de operación:** **USD \$0.00**.

---

### ETAPA 7.2 · Compuertas Deterministas y Doble Auditoría Cloud (`G2-Sec`, `G2-UI` y `G2+ Dual Review`)

#### Capacidad 7.2.1 — Compuerta `G2-Sec`: Seguridad Estática SAST (`semgrep` + `security-guidance`) y Contratos API (`42crunch`)
- **Qué se instala y construye (Grupo A.2):**
  - Instalar **`semgrep@claude-plugins-official`**, **`security-guidance@claude-plugins-official`** y **`42crunch-api-security-testing@claude-plugins-official`**, más `.agents/skills/sec-review/SKILL.md` compartido con Codex.
  - Nuevo módulo **`app/verificacion_seguridad_codigo.py`** integrado en `G2`: escanea determinísticamente Python, TypeScript/JS, SQL, HTML y esquemas `/openapi.json` contra OWASP Top 10 y OWASP API Security antes de aprobar entregas, inyectando `g2_sec_report.json` al bucle corrector cuando detecta severidad `CRITICAL`/`HIGH`.
- **Cómo se prueba:** payloads sintéticos vulnerables (SQLi, XSS, `pickle`, JWT débil, OpenAPI inseguro) verificados offline.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.2.2 — Compuerta `G2-UI`: Verificación Visual y E2E en Navegador Real (`playwright` + `chrome-devtools-mcp` / `gpt-6.1-terra` Vision)
- **Qué se instala y construye (Grupo A.1 + Multimodalidad Codex/Vertex):**
  - Instalar **`playwright@claude-plugins-official`** y **`chrome-devtools-mcp@claude-plugins-official`**.
  - Nuevo verificador **`app/verificacion_ui_preview.py`** sobre el túnel privado `http://127.0.0.1:8765/preview/{id}/` (con lista blanca estricta anti-SSRF): recorre el árbol de accesibilidad DOM en escritorio y móvil, prueba interacciones/formularios, exige `0 console.error` / `0 HTTP 5xx`, captura screenshot PNG y permite evaluación visual cruzada (`gpt-6.1-terra` con `supports_image_detail_original` o `gemini-3.1-pro-preview`).
- **Cómo se prueba:** pruebas offline del bloqueo anti-SSRF, detección de `console.error` / `HTTP 500` sobre servidor efímero local y generación de `g2_ui_report.json`.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.2.3 — Compuerta `G2+ Dual Cloud Review`: `claude ultrareview` + `codex review` (`codex-auto-review`)
- **Qué se construye:**
  - Nuevo módulo **`app/auditoria_cloud_codigo.py`** que combina los dos motores independientes de revisión de tus suscripciones sobre un *worktree* Git efímero limpio de secretos/PII (con `execpolicy` `or27_readonly.rules` en Codex):
    1. **`claude ultrareview --json --no-post --trust-workspace`** (flota multiagente en la nube de Anthropic → `bugs.json`).
    2. **`codex review --uncommitted` / `codex exec review`** (motor dedicado `codex-auto-review` de OpenAI).
    3. Deduplica y cruza hallazgos de ambos proveedores: los defectos confirmados por ambos reciben prioridad crítica inmediata para `corregir()`.
- **Cómo se prueba:** pruebas offline de orquestación dual, deduplicación de hallazgos cruzados, bloqueo por PII previa y degradación limpia ante timeout de cualquiera de los dos servicios.
- **Costo mensual de operación:** **USD \$0.00** (incluido en Claude Max + ChatGPT Pro 200).

---

### ETAPA 7.3 · Perfiles MCP Confinados Zero-Bloat en Claude y Codex: Ciencia/Docs (`P1`), GCP/IaC (`P3`) y CI (`GitHub`)

#### Capacidad 7.3.1 — Perfil Confinado `P1` (`investigacion_verificada`) Paritario en Claude y Codex (`code_mode_host`)
- **Qué se instala y construye (Grupo B.7 + 8 MCPs científicos + `context7` en ambos CLIs):**
  - Registrar **`claudeai-claude-science`**, instalar **`markitdown-mcp`** (conversión local limpia `.docx/.pptx/.xlsx/.pdf` → Markdown) y añadir **`context7`** + **`markitdown-mcp`** también al perfil aislado de Codex para lograr paridad total entre `claude` y `codex` (aprovechando `mcp_lazy_stdio_startup` y composición programática `code_mode_host` de Codex `0.179.0`).
  - Montaje dinámico de solo lectura (`mcp_p1_investigacion.json` en Claude / `p1_investigacion.config.toml` en Codex) sin shell ni escritura en host, bloqueo en `G0` si `contiene_sensibles=True` y escudo `<datos_no_confiables_or27 nonce="...">`.
- **Cómo se prueba:** pruebas offline de generación de configs efímeras para ambos CLIs, conversión Markdown y defensa anti-*injection*.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.3.2 — Perfil Confinado `P3` (`gcp_arquitectura_diagnostico`): Suite Oficial Google Cloud MCP (`mcp-toolbox`, `BigQuery`, `Cloud SQL`, `Developer Knowledge`, `Observability`) + `terraform`
- **Qué se instala y construye (Grupo A.3 + Grupo B.8):**
  - Configurar **Google Developer Knowledge MCP (`https://developerknowledge.googleapis.com/mcp`)**, **`googleapis/mcp-toolbox`** (`infra/mcp_toolbox_or27_readonly.yaml` con queries SQL parametrizadas `SELECT` autenticadas por IAM sobre `or27_finops.v_focus_1_1` [`<= 50 MiB`] y `or27-pg-central`), **Google Cloud Observability MCP** y **`terraform@claude-plugins-official`**, accesibles bajo perfil `P3` tanto por Claude como por Codex.
- **Cómo se prueba:** validación estática de `infra/mcp_toolbox_or27_readonly.yaml` (prohibición de DDL/DML mutante, tope `50 MiB`, cero credenciales en texto) y ruteo exclusivo a tareas de arquitectura/diagnóstico GCP.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.3.3 — Gobierno CI/CD con `github` MCP (Solo Lectura) y Panel UI de la Tríada Frontera (`#nueva`, `#inventario`, `#finops`)
- **Qué se instala y construye (Grupo A.5 + UI):**
  - Configurar **`github@claude-plugins-official`** (`github-mcp-server` en solo lectura acotado al repo `or27` con PAT *fine-grained* en Secret Manager) para diagnosticar runs de GitHub Actions CI y PRs de Dependabot.
  - Actualizar **`app/index.html`**, **`app/ui.js`** y **`app/style.css`**:
    - Selector unificado de la **Tríada Frontera** (`Gemini 4` · `Claude 5.6 / Fable 5.2` · `GPT-6.3 Astra / GPT-6.2 Sol Ultrafast / Terra / Luna`), selector de perfiles *Zero-Bloat* (`P0`, `P1 Ciencia/Docs`, `P2 Ejecutivo HITL`, `P3 GCP/IaC/CI`) y compuertas (`G2-Sec`, `G2-UI`, `G2+ Dual Cloud Review`).
    - Vista **`#finops`** actualizada con las **3 suscripciones planas** y el monitoreo de las **3 bolsas mensuales de créditos (\$100 GCP + \$100 Claude API + \$200 OpenAI API = \$400 USD/mes)**.
- **Cómo se prueba:** `node --check app/ui.js` y pruebas integrales DOM/API sin regresiones.
- **Costo mensual de operación:** **USD \$0.00**.

---

### ETAPA 7.4 · Productividad Ejecutiva Conectada (`Perfil P2` con HITL) y Aprovechamiento de los \$300 USD/mes en Créditos API (\$100 Anthropic + \$200 OpenAI)

#### Capacidad 7.4.1 — Perfil Confinado `P2` (*Opt-in*): Conectores `claude.ai` (`Gmail`, `Google Calendar`, `Google Drive`, `Claude Docs`) con HITL Durable
- **Qué se construye:**
  - Coordinador **`app/conectores_ejecutivos.py`** estrictamente *opt-in* (`ejecutivo_personal`) con lectura protegida por redacción PII L1 + escudo `nonce`, y pausa obligatoria en estado durable **`esperando_aprobacion`** (`app/cumplimiento.py`) antes de cualquier escritura externa (borrador Gmail, evento Calendar o página Claude Docs).
- **Cómo se prueba:** pruebas offline de *opt-in*, neutralización de *prompt injection* en correos y compuerta HITL obligatoria.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.4.2 — Puentes HTTPS Seguros a Créditos Mensuales API (`Anthropic Citations API` + `OpenAI Responses API`) con Secret Manager y Cero Cargo por Storage
- **Qué se construye:**
  - Clientes HTTPS ligeros **`app/anthropic_api.py`** y **`app/openai_api.py`** leyendo llaves exclusivamente desde **Google Cloud Secret Manager** (`or27-anthropic-api-credits-key` y `or27-openai-api-credits-key`):
    1. **Anthropic `Citations API` + `Files API`:** dictámenes regulatorios/arquitectónicos sobre PDFs con citas verificables exactas por página y carácter (`citas_verificadas.json`).
    2. **OpenAI `Responses API` (`strict: true` + `background: true` opcional) + Staging Efímero en `/v1/files`:** razonamiento profundo asíncrono sin riesgo de timeout local y limpieza automática inmediata de archivos subidos a `/v1/files` (prohibiendo explícitamente crear `Vector Stores > 1 GB` para evitar el cargo de `\$0.10/GB/día` de OpenAI).
    3. **Topes duros preventivos en `app/finops.py`:** corte automático en **`\$95.00 USD/mes`** para el pool de Anthropic (sobre \$100 incluidos) y **`\$190.00 USD/mes`** para el pool de OpenAI (sobre \$200 incluidos), garantizando matemáticamente `\$0.00` de cargo a tarjeta.
- **Cómo se prueba:** pruebas offline de citas verificadas, limpieza automática de `/v1/files`, bloqueo de `Vector Stores` persistentes `>1 GB` y cortes duros exactos en `\$95` y `\$190 USD/mes`.
- **Costo mensual de operación:** **USD \$0.00 netos** (100 % cubierto por créditos mensuales incluidos).

---

#### Capacidad 7.4.3 — Motor Nocturno de Evaluación Masiva al -50 % (`Anthropic Message Batches` + `OpenAI Batch API`)
- **Qué se construye:**
  - Módulo **`evaluacion/batch_triada.py`** que aprovecha el descuento oficial del **-50 %** tanto en **Anthropic Message Batches API** como en **OpenAI Batch API** (convirtiendo tus \$300 USD/mes de créditos API no acumulables en hasta **\$600 USD/mes de capacidad de evaluación asíncrona**) para ejecutar baterías completas de regresión (`evaluacion/` 60 turnos, `pass^5` y comparativas de `inventario/prompts.json`) sin consumir tus cuotas interactivas de CLI, más válvula *opt-in* de respaldo ante picos extremos.
- **Cómo se prueba:** pruebas offline de empaquetado JSONL multi-proveedor, cálculo exacto del descuento `-50 %` en `app/finops.py` y respeto estricto de los techos preventivos de créditos.
- **Costo mensual de operación:** **USD \$0.00 netos**.

---

## 4. Verificación, Gobernanza CI y Posicionamiento para Entrevistas de AI Solutions Architect

### Compuerta de calidad obligatoria en cada commit
1. `node --check app/ui.js` → **OK**.
2. `python -X utf8 -B -m evaluacion.eval_gate` → **OK**.
3. `python -X utf8 -B -m evaluacion.confiabilidad_mast` → **OK**.
4. `python -X utf8 -B -m app.ejecutar_pruebas` → **25/25 suites en verde** (las 24 actuales + `app.verificar_triada_frontera`), tanto en Windows local como en GitHub Actions (`ubuntu-latest`).

### Qué demuestra esta Iteración 7 en una entrevista de AI Solutions Architect
1. **Arquitectura Tri-Cloud / Tri-Vendor Real sin Single Point of Failure (`Google` + `Anthropic` + `OpenAI`):** orquestación unificada sobre **Gemini 4**, **Claude 5.6 / Fable 5.2** y **GPT-6.3 Astra / GPT-6.2 Sol Ultrafast** con consenso 2-de-3 independiente, *circuit breakers* compartidos y doble auditoría cloud cruzada (`claude ultrareview` + `codex review`).
2. **DevSecOps Cerrado (`G0 → G1 → G2-Test → G2-Sec → G2-UI → G2+ Dual Review`):** validación funcional aislada en Cloud Run (`UID 65534`, 0 IAM), SAST determinista (`Semgrep` + `42Crunch`), pruebas visuales E2E reales (`Playwright` contra Cloud Run Preview OIDC) y revisión multiagente cruzada.
3. **Estándar Oficial Google Cloud MCP (`mcp-toolbox` + IAM Auth) y *Zero Context Bloat*:** herramientas SQL parametrizadas de solo lectura hacia **BigQuery FOCUS (`v_focus_1_1`)** y **Cloud SQL `pgvector`**, cargadas dinámicamente por perfil tanto en Claude como en Codex (`code_mode_host`).
4. **Ingeniería FinOps Multi-Pool (\$400 USD/mes en créditos + 3 suscripciones planas):** arbitraje consciente de física de cuotas (ventanas móviles de 5 h vs. bolsas semanales sin tope vs. créditos mensuales "use-it-or-lose-it" al `-50 %` en Batch) con prevención determinista de cargos ocultos (como el costo diario de Vector Stores >1 GB en OpenAI).
