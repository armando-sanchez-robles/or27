# Plan de Iteración 7 · Integración Integral de Claude Max (`max_5x` · Claude Code `2.1.354+` + \$100 USD/mes Claude API) y Ecosistema Oficial MCP/LSP/DevSecOps en Arquitectura Dual con Google AI Ultra 20x

**Fecha:** 2026-12-21  
**Base actual:** OR27 v4.3 Enterprise GenAI (`or27-lab-2026`, `us-central1`) · **GitHub Actions CI 100 % en verde (`24/24` suites offline + Eval Gate + Caos MAST + UI)**  
**Documento de origen:** [MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md) (*Sección 2: Inventario vivo de Claude Max `max_5x` + Sección 6: Curaduría Grupo A y Grupo B de MCPs, plugins oficiales, LSPs y hooks*)  
**Estado de este plan:** **Plan ampliado con Grupo A + Grupo B completos y guardado en espera de aprobación del usuario (cero código runtime ni archivos JSON de inventario modificados todavía).**

---

## 1. Principios Rectores e Invariantes Intocables

1. **Cero secretos y cero PII (`AGENTS.md`):**
   - Jamás escribir correos electrónicos, UUIDs de organización, tokens OAuth, PATs de GitHub, tokens `setup-token` ni llaves `sk-ant-*` en el repositorio, en los tests, en los documentos ni en los logs.
   - Toda credencial externa requerida por conectores opcionales (**\$100 USD/mes de créditos Claude API** o **PAT *fine-grained* de solo lectura para `github-mcp-server`**) vivirá exclusivamente en **Google Cloud Secret Manager** (`or27-anthropic-api-credits-key`, `or27-github-readonly-pat`), leída con caché TTL de 15 min por `app/secretos_gcp.py` y auditada en `credential_audit_log`. Los MCPs de Google Cloud (`BigQuery`, `Cloud SQL`, `Observability`, `Developer Knowledge`) se autenticarán exclusivamente por **IAM / OAuth efímero**, sin llaves JSON estáticas.
2. **Arquitectura *Zero Context Bloat* (carga dinámica por perfil, nunca todos los MCPs activos a la vez):**
   - Instalar todas las capacidades de **Grupo A** y **Grupo B** no debe inflar el prompt de sistema ni consumir tokens de herramientas en tareas ordinarias.
   - OR27 mantendrá el perfil predeterminado **`P0` (`--tools "" --strict-mcp-config`)** con **0 tokens de sobrecarga MCP**, y generará dinámicamente en `/tmp` archivos efímeros `<perfil>_mcp.json` para montar **únicamente los 2 a 4 conectores exactos** que requiera la estrategia o compuerta activa (`P1 Investigación`, `P2 Ejecutivo HITL`, `P3 GCP/IaC/CI`, `G2-Sec`, `G2-UI`).
3. **Aprovechamiento pleno sin degradar operación diaria + protección de tu cuota interactiva:**
   - El modo FinOps predeterminado permanece inamovible en **`simulacion_paralela`**: ni **Google AI Ultra 20x (`agy`)** ni **Claude Max (`claude`)** se bloquean por topes simulados Pay-as-You-Go, y ambos registran `desembolso_neto_usd = $0.00`.
   - Como **Claude Max (`max_5x`)** comparte su ventana móvil de **5 horas** y su **tope semanal** (incluyendo el 50 % semanal para `claude-fable-5-2`) con tu uso directo en Claude Web/Desktop/CLI, OR27 incorpora un **Protector Suave de Ventana Interactiva** que reserva margen para tu uso personal.
4. **Cero precios fijos en código:**
   - Todas las tarifas de lista de referencia (`claude-opus-5-6`, `claude-sonnet-5-6`, `claude-fable-5-2`, `claude-haiku-5-5`, caché efímera de 1 h y descuento `-50 %` de Message Batches) viven únicamente en **`inventario/precios_modelos.json`**, verificadas por el análisis AST de `app/verificar_finops.py`.
5. **Confinamiento Zero-Trust en el host (`G0 → G1 → G2`):**
   - Ninguna invocación a `claude` desde OR27 habilitará jamás `Bash`, `PowerShell`, `Write`, `Edit` ni `NotebookEdit` libres sobre el sistema Windows anfitrión; la ejecución del código generado permanece confinada en **Cloud Run (`UID 65534`, 0 IAM)**, **Vertex AI Sandbox** o **Google Colab MCP**.
   - Todo contenido externo recuperado por MCPs o buscadores pasa obligatoriamente por el escudo criptográfico `<datos_no_confiables_or27 nonce="...">` y el redactor PII L1 (`app/seguridad_llm.py`).
6. **Commits atómicos, paridad Windows/Linux y CI siempre en verde:**
   - Cada capacidad añade pruebas deterministas offline que corren tanto en Windows local como en `ubuntu-latest` de GitHub Actions (sin requerir que el runner de CI tenga `claude` ni los plugins instalados).
   - En cada cierre se mantiene en verde `node --check app/ui.js`, `python -X utf8 -B -m evaluacion.eval_gate` y `python -X utf8 -B -m app.ejecutar_pruebas`, actualizando [MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md), [README.md](README.md) y [PLAN_MAESTRO_OR27.md](PLAN_MAESTRO_OR27.md).

---

## 2. Mapa Arquitectónico Completo (Suscripción Estándar + Conectores Existentes + Grupo A + Grupo B)

### 2.A · Matriz Tareas × Flujos × Procesos × Recursos

| Origen | Recurso / Extensión | ¿Para qué tareas en OR27? | ¿En qué flujo / compuerta entra? | Gobierno, Seguridad y Costo |
|---|---|---|---|---|
| **Plan Max Estándar** | **`claude-fable-5-2`** (`1M` / `128k`, exclusivo Max/Ultra) | Algoritmos críticos, arquitectura formal, finanzas cuantitativas y rescate de bugs raíz | **Árbitro Supremo:** desempate en alta entropía ($H > 0.90$), rescate en ronda $\ge 2$ tras fallo `G2` o elección explícita | Protector suave de ventana 5 h / 50 % semanal; \$0 neto |
| **Plan Max Estándar** | **`claude-opus-5-6`** y **`claude-sonnet-5-6`** (`1M` / `128k` / caché `1 h`) | Planificación compleja, repositorios completos en 1 paso (`128k` salida), Full-Stack y revisión cruzada contra Gemini 4 | **Doble Infraestructura (`Google` ↔ `Anthropic 1P`)** con *failover* `CircuitBreaker` en $0\text{ ms}$ | `--exclude-dynamic-system-prompt-sections` (`-80 %` cuota por caché 1 h); \$0 neto |
| **Plan Max Estándar** | **`claude-haiku-5-5`** (`1M` / `128k` / `thinkingTokens`) | Clasificación rápida, extracción estructurada ligera y nivel `economico` independiente | Peldaño económico independiente frente a `Gemini 4 Hydrogen/Helium` | `tier_economico = "economico"` en `precios_modelos.json`; \$0 neto |
| **Plan Max Estándar** | **`claude ultrareview --json --no-post`** | Auditoría profunda multiagente de bugs sutiles, concurrencia y seguridad | **Compuerta `G2+ UltraReview`** sobre *worktree* temporal limpio tras pasar Cloud Run | Redacción previa L1 de secretos/PII; \$0 neto |
| **Plan Max Estándar** | **\$100 USD/mes Créditos Claude API** (`Citations API`, `Files API`, `Message Batches -50 %`) | Dictámenes sobre PDFs con citas exactas por página/carácter y baterías nocturnas `evaluacion/` / `pass^k` sin tocar ventana de 5 h | **Síntesis con Evidencia Forense + Eval Nocturno Batch** (+ válvula *opt-in* de desborde) | Llave en **Secret Manager** + corte duro preventivo en **`\$95.00 USD/mes`** (\$0 tarjeta) |
| **Ya instalado + Grupo B.6** | **`frontend-design@claude-plugins-official`** *(reactivar)* + **`context7`** | Aplicaciones Web / Full-Stack modernas sin estética genérica y con APIs actuales de frameworks | **Perfil de Generación Web/Full-Stack** antes de desplegar en Cloud Run Preview | Cero acceso a host; \$0 neto |
| **Grupo A.1** | **`playwright@claude-plugins-official`** + **`chrome-devtools-mcp`** | Verificación visual, navegación E2E, formularios, trazas de red y `0 console.error` sobre apps creadas | **Compuerta `G2-UI` en Navegador Real** apuntando exclusivamente a `http://127.0.0.1:8765/preview/{id}/` | Restringido a `127.0.0.1:8765/preview/*` (bloqueo SSRF externo); \$0 neto |
| **Grupo A.2** | **`semgrep`** + **`security-guidance`** + **`42crunch-api-security-testing`** (`@claude-plugins-official`) | Detección determinista SAST de OWASP Top 10 (SQLi, XSS, JWT, SSRF, `pickle`) y auditoría de contratos `/openapi.json` | **Compuerta `G2-Sec` DevSecOps** ejecutada en milisegundos antes del dictamen final | Motor estático local/aislado sin exfiltrar código; \$0 neto (modo OSS/local) |
| **Grupo A.3 + Grupo B.8** | **Suite Google Cloud MCP** (`developerknowledge`, `googleapis/mcp-toolbox`, `bigquery-data-analytics`, `cloud-sql-postgresql`, `Cloud Observability`) + **`terraform@claude-plugins-official`** | Analítica conversacional sobre `or27_finops.v_focus_1_1` y `or27-pg-central`, diagnóstico de trazas/SLOs Cloud Run y diseño IaC GCP validado | **Perfil Confinado `P3` (`gcp_arquitectura_diagnostico`)** | IAM OAuth efímero + herramientas SQL parametrizadas **100 % solo lectura** (`maximumBytesBilled = 50 MiB`); \$0 neto |
| **Grupo A.4** | **`pyright-lsp@claude-plugins-official`** + **`typescript-lsp@claude-plugins-official`** | Chequeo estático de tipos e inteligencia simbólica en **Python 3.13** y **TypeScript (`tsx`)/JS** | Pre-chequeo instantáneo de tipos antes de lanzar Cloud Run Jobs y ahorro de ~80 % de tokens en refactorizaciones | Ejecución local de solo análisis estático; \$0 neto |
| **Grupo A.5** | **`github@claude-plugins-official`** (`github-mcp-server`) | Inspección de corridas y logs de GitHub Actions (`OR27 CI`, `runners-cd.yml`) y auditoría de PRs de Dependabot | Extensión de solo lectura dentro del **Perfil `P3`** para gobierno CI/CD del repositorio `or27` | PAT *fine-grained* **solo lectura** acotado al repo `or27` en Secret Manager; \$0 neto |
| **Ya instalado + Grupo B.7** | **8 MCPs científicos locales** + **`claudeai-claude-science`** + **`markitdown-mcp`** (Microsoft OSS) | Revisiones sistemáticas con DOIs reales, flujos científicos y conversión limpia de `.docx/.pptx/.xlsx/.pdf` a Markdown | **Perfil Confinado `P1` (`investigacion_verificada`)** | Solo lectura + escudo `nonce` anti-*prompt injection*; \$0 neto |
| **Grupo B.8** | **`skill-creator@claude-plugins-official`** + **`claude plugin eval`** | Empaquetar contratos de OR27 (`CONTRATO_ARRANQUE_WEB`, reglas FinOps y Zero-Trust) como plugin/skill nativo y medir su mejora A/B | **Proceso LLMOps de Mejora Continua** (`or27-contracts@skills-dir`) | Evaluado offline/bajo demanda con `claude plugin eval`; \$0 neto |
| **Ya conectado** | **4 conectores `claude.ai`** (`Gmail`, `Google Calendar`, `Google Drive`, `Claude Docs`) | Productividad ejecutiva personal conectada (cruzar agenda, correos y Drive para producir minutas/reportes) | **Perfil Confinado `P2` (`ejecutivo_personal`, 100 % *opt-in*)** | Redacción PII L1 + escudo `nonce` + pausa HITL durable `esperando_aprobacion` antes de escribir; \$0 neto |

### 2.B · Regla de Montaje Dinámico (*Zero Context Bloat*) y Exclusiones Deliberadas

- **Montaje efímero por perfil (`--strict-mcp-config`):**
  - `P0` (Código/Texto general y datos sensibles): **0 MCPs** (`--tools ""`).
  - `P0-Web` (Generación Frontend / Full-Stack): `frontend-design` + `context7` + LSPs (`pyright-lsp`, `typescript-lsp`).
  - `P1` (Investigación Científica y Documental): 8 MCPs científicos + `claudeai-claude-science` + `markitdown-mcp` + `context7` + `WebSearch`.
  - `P2` (Ejecutivo Personal *opt-in*): `Gmail` + `Google Calendar` + `Google Drive` + `Claude Docs` (con HITL).
  - `P3` (Arquitectura GCP, FinOps e Ingeniería CI/CD): `developerknowledge` + `mcp-toolbox` (`BigQuery` / `Cloud SQL` solo lectura) + `Cloud Observability` + `terraform` + `github` (solo lectura).
  - `G2-Sec` / `G2-UI` (Verificación post-build): `semgrep` + `security-guidance` + `42crunch` (en `G2-Sec`) y `playwright` + `chrome-devtools-mcp` (en `G2-UI` contra `/preview/{id}/`).
- **Exclusiones deliberadas documentadas (Grupo C — no instalar):** `sequential-thinking` (redundante con `thinkingTokens` nativos de Claude 5.6 / Fable 5.2), MCPs genéricos de `filesystem`/`bash`/`sqlite` sin guardrails, `memory`/`qdrant` locales (inferiores a Cloud SQL `pgvector` 768d + FTS híbrido ya activo) y SaaS externos de trazas como `langfuse`/`dash0` (OR27 ya exporta OTel GenAI nativo a Cloud Trace, Cloud Monitoring y BigQuery FOCUS).

---

## 3. Plan Detallado de Implementación en 4 Etapas (12 Capacidades Atómicas)

---

### ETAPA 7.1 · Núcleo Multi-Proveedor Resiliente (`5.6` / `Fable 5.2`), LSPs, Diseño UI y FinOps Dual *(Prioridad #1)*

#### Capacidad 7.1.1 — Adaptador Resiliente `claude >= 2.1.354`, Streaming SSE, Caché 1 h, LSPs (`pyright` / `typescript`) y Reactivación de `frontend-design`
- **Qué se construye e instala:**
  1. **En `app/proveedores.py`, `inventario/claude-qwen.json` e `inventario/claude-qwen.md`:**
     - Sustituir validación exacta `version == "2.1.332"` por compatibilidad SemVer `_version_compatible("claude", "2.1.354", ...)` en Windows y POSIX.
     - Actualizar canónicos verificados (`claude-opus-5-6`, `claude-sonnet-5-6`, `claude-fable-5-2`, `claude-haiku-5-5`) con validador gobernado por prefijo de serie (`claude-opus-5-*`, etc.), grabando siempre el `canonicalModel` exacto de `modelUsage` en `captures`, `event_log` y `cost_ledger`.
     - Soportar `--effort` contextual por rol (`low`/`medium`/`high`/`xhigh`), `--exclude-dynamic-system-prompt-sections` (maximiza aciertos en `cacheCreationEphemeral1hInputTokens` de 1 h) y `--output-format stream-json --verbose` hacia `CONSOLE_CHUNK` SSE (conservando compatibilidad con JSON de bloque único).
  2. **Instalación y cableado limpio de inteligencia de código y diseño (Grupo A.4 + Grupo B.6):**
     - Instalar **`pyright-lsp@claude-plugins-official`** y **`typescript-lsp@claude-plugins-official`** (verificando binarios `pyright` y `typescript-language-server` en entorno local) e integrar pre-diagnóstico estático rápido de tipos Python/TypeScript antes de despachar jobs pesados.
     - Reactivar selectivamente **`frontend-design@claude-plugins-official`** (actualmente instalado pero `disabled`) dentro del perfil `P0-Web` cuando `estrategias.py` detecta `web_poliglota` (generación de SPAs y aplicaciones Full-Stack).
- **Cómo se prueba:** suite offline `app/verificar_claude_max.py` validando SemVer `>= 2.1.354`, rechazo de desvíos de familia, streaming NDJSON, extracción de caché 1 h y selección del perfil `P0-Web` sin romper `P0`.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.1.2 — Doble Infraestructura (`Google Ultra` ↔ `Anthropic 1P`), Salida `128k`, Árbitro `Fable 5.2` y Skill Nativo Evaluado (`skill-creator` + `plugin eval`)
- **Qué se construye e instala:**
  1. **En `app/selector.py`, `app/autonomia.py`, `app/motor.py` y `app/informe.py`:**
     - Priorizar **independencia de infraestructura física** además de familia: si el autor fue `agy` (`Gemini 4`), preferir `claude` (`Anthropic firstParty 5.6`) como revisor independiente, y viceversa, con *failover* instantáneo por `CircuitBreaker`.
     - Aprovechar la salida continua de `128,000` tokens en `Opus 5.6` / `Sonnet 5.6` para producir entregas extensas coherentes en un solo paso cuando quepan dentro del margen seguro de salida única.
     - Configurar **`claude:fable` (`claude-fable-5-2`)** como **Árbitro Supremo**: activado automáticamente en desempates de alta entropía ($H > 0.90$), rescates de Ronda $\ge 2$ tras fallo `G2` o elección explícita en UI.
  2. **Creación y evaluación A/B del Skill nativo de contratos OR27 (Grupo B.8):**
     - Instalar **`skill-creator@claude-plugins-official`** y estructurar el paquete declarativo versionado `skills/or27-contracts/` (con `CONTRATO_ARRANQUE_WEB` `HOST`/`PORT`/`DB_PATH`, reglas de cero precios fijos y patrones de seguridad Zero-Trust), junto con casos de evaluación reproducibles para `claude plugin eval` comparando *con skill vs. baseline sin skill*.
- **Cómo se prueba:** pruebas offline de selección multi-nube, desempate de entropía $H=1.0$ con `Fable 5.2`, rescate en ronda 2 y validación estructural del manifiesto del skill (`claude plugin validate`).
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.1.3 — FinOps Paralelo Dual (`Ultra 20x + Max 5x`) y Protector Suave de Ventana Interactiva (5 h / Semanal)
- **Qué se construye:**
  - En **`inventario/precios_modelos.json`** y **`app/finops.py`**:
    - Añadir tarifas de lista oficiales de `claude-opus-5-6`, `claude-sonnet-5-6` y `claude-fable-5-2`, registrar `"claude"` como ruta cubierta por suscripción plana (`desembolso_neto_usd = $0.00`) y desglosar `ahorro_ultra_usd` vs. `ahorro_claude_max_usd`.
    - Implementar `evaluar_reserva_ventana_claude()` sobre ventanas móviles de 5 horas y 7 días en `cost_ledger` para proteger tu cupo interactivo personal de `Fable 5.2` / `Opus 5.6` (conmutando suavemente selecciones automáticas a `Opus 5.6` / `Gemini 4 Carbon` cuando se alcance el umbral de reserva, sin bloquear jamás elecciones explícitas tuyas).
- **Cómo se prueba:** pruebas AST (cero literales flotantes en `app/finops.py`), cálculo FOCUS dual y regresión del protector de ventana de 5 h.
- **Costo mensual de operación:** **USD \$0.00**.

---

### ETAPA 7.2 · Compuertas Deterministas y Multiagente `G2-Sec`, `G2-UI` y `G2+ UltraReview` *(Grupo A.1, Grupo A.2 y Plan Max)*

#### Capacidad 7.2.1 — Compuerta `G2-Sec`: Seguridad Estática SAST (`semgrep` + `security-guidance`) y Contratos API (`42crunch`)
- **Qué se instala y construye (Grupo A.2):**
  - Instalar **`semgrep@claude-plugins-official`**, **`security-guidance@claude-plugins-official`** y **`42crunch-api-security-testing@claude-plugins-official`**.
  - Nuevo módulo **`app/verificacion_seguridad_codigo.py`** conectado a la fase `G2` (`app/verificacion.py` / `app/motor.py`):
    1. Escanea determinísticamente los archivos fuente generados (Python, TypeScript/JS, SQL, HTML, Dockerfile) buscando vulnerabilidades OWASP Top 10 (inyección SQL/comandos, XSS `innerHTML`, `eval`, deserialización `pickle`, secretos hardcodeados, algoritmos JWT débiles y SSRF).
    2. Cuando la entrega es una API REST (`FastAPI`/`Flask`/`Node`) que genera o declara esquema OpenAPI (`openapi.json`), valida la higiene de seguridad del contrato REST (autenticación declarada, esquemas acotados, códigos de error y ausencia de exposición masiva).
    3. Devuelve un reporte estructurado `g2_sec_report.json` al revisor independiente; cualquier hallazgo de severidad `CRITICAL`/`HIGH` verificado bloquea `APROBADO` y alimenta instrucciones exactas de remediación a `corregir()`.
- **Cómo se prueba:** pruebas offline con payloads vulnerables sintéticos (SQLi concatenado, XSS, `pickle.loads`, OpenAPI sin esquemas) confirmando detección determinista y disparo del bucle corrector, más degradación limpia en entornos CI donde el binario externo no esté instalado.
- **Costo mensual de operación:** **USD \$0.00** (reglas locales OSS / plugin oficial).

---

#### Capacidad 7.2.2 — Compuerta `G2-UI`: Verificación Visual y E2E en Navegador Real (`playwright` + `chrome-devtools-mcp`) sobre el Sandbox `/preview/{id}/`
- **Qué se instala y construye (Grupo A.1):**
  - Instalar **`playwright@claude-plugins-official`** y **`chrome-devtools-mcp@claude-plugins-official`**.
  - Nuevo verificador **`app/verificacion_ui_preview.py`** integrado con `app/gcp_preview.py`:
    1. En entregas clasificadas como `web_poliglota` (SPAs y aplicaciones Full-Stack con vista previa activa), levanta o reutiliza el túnel local autenticado `http://127.0.0.1:8765/preview/{id}/`.
    2. Ejecuta una sonda E2E confinada (restringiendo navegación estrictamente a `127.0.0.1:8765/preview/{id}/*` para impedir SSRF hacia red interna o internet): inspecciona el árbol de accesibilidad DOM, verifica renderizado real en viewport escritorio y móvil, comprueba interacciones básicas/formularios, captura errores de `console.error` / respuestas HTTP `5xx` de red y guarda captura PNG como artefacto auditable de la ronda.
    3. Incorpora la evidencia visual y de consola en el contexto del revisor independiente antes de emitir veredicto.
- **Cómo se prueba:** pruebas offline validando el filtro anti-SSRF de URLs permitidas, captura de un `console.error` / `HTTP 500` en un servidor local efímero de prueba y adjunción del reporte `g2_ui_report.json`.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.2.3 — Compuerta `G2+ UltraReview`: Auditoría Multiagente Cloud (`claude ultrareview --json --no-post`)
- **Qué se construye:**
  - Nuevo módulo **`app/ultrareview_claude.py`**:
    - Tras superar `pytest` en Cloud Run (`G2`), `G2-Sec` y `G2-UI`, en proyectos críticos o cuando el usuario active `Auditoría Cloud G2+ (UltraReview)`, materializa la entrega en un repositorio Git temporal limpio fuera de OneDrive (previa pasada del redactor PII/secretos L1), ejecuta `claude ultrareview --json --no-post --trust-workspace --timeout <min>` y fusiona `bugs.json` (condiciones de carrera, lógica de negocio y bordes multi-archivo) con el dictamen independiente.
- **Cómo se prueba:** pruebas offline con fixtures de `bugs.json` (limpio, defecto severo que dispara `corregir()` y timeout con degradación controlada).
- **Costo mensual de operación:** **USD \$0.00** (incluido en Claude Max).

---

### ETAPA 7.3 · Perfiles MCP Confinados Zero-Bloat: Investigación Científica/Documental (`P1`) y Arquitectura GCP / IaC / CI (`P3`) *(Grupo A.3, A.5 y Grupo B.7, B.8)*

#### Capacidad 7.3.1 — Perfil Confinado `P1` (`investigacion_verificada`): 8 MCPs Científicos + `claudeai-claude-science` + `markitdown-mcp` + `context7`
- **Qué se instala y construye (Grupo B.7 + MCPs existentes):**
  - Registrar el marketplace oficial **`claudeai-claude-science`** e instalar **`markitdown-mcp`** (Microsoft Open Source, ejecución local sin APIs de pago).
  - Implementar en `app/proveedores.py`, `app/estrategias.py` y `app/seguridad_llm.py`:
    1. Pre-procesador documental opcional con `MarkItDown` para convertir adjuntos complejos (`.docx`, `.pptx`, `.xlsx`, `.pdf`, HTML) en Markdown estructurado limpio, reduciendo drásticamente el consumo de tokens de entrada.
    2. Generador dinámico de `mcp_p1_investigacion.json` (`--strict-mcp-config`) habilitando únicamente **solo lectura** sobre los 8 MCPs académicos (`openalex`, `arxiv`, `semantic-scholar`, `crossref`, `pubmed`, `europepmc`, `google-scholar`, `core`), `claudeai-claude-science`, `markitdown-mcp`, `context7`, `claude.ai Claude Docs` y `WebSearch`, manteniendo bloqueados `Bash`, `PowerShell`, `Write`, `Edit` y los puentes recursivos `codex-agent`/`claude-agent`.
    3. Bloqueo automático en `G0` si `contiene_sensibles=True` y envoltura de todo fragmento recuperado en `<datos_no_confiables_or27 nonce="...">`.
- **Cómo se prueba:** pruebas offline validando la generación de `mcp_p1_investigacion.json`, conversión Markdown limpia, bloqueo ante datos sensibles y neutralización de *prompt injection* bibliográfica.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.3.2 — Perfil Confinado `P3` (`gcp_arquitectura_diagnostico`): Suite Oficial Google Cloud MCP (`mcp-toolbox`, `BigQuery`, `Cloud SQL`, `Developer Knowledge`, `Observability`) + `terraform`
- **Qué se instala y construye (Grupo A.3 + Grupo B.8):**
  - Instalar/configurar los conectores oficiales de Google Cloud e IaC:
    1. **Google Developer Knowledge MCP (`https://developerknowledge.googleapis.com/mcp`)**: documentación oficial viva de Vertex AI, Cloud Run, BigQuery, Cloud DLP e IAM.
    2. **`googleapis/mcp-toolbox` (*MCP Toolbox for Databases*) + `bigquery-data-analytics@claude-plugins-official` + `cloud-sql-postgresql@claude-plugins-official`**: archivo declarativo versionado `infra/mcp_toolbox_or27_readonly.yaml` con herramientas SQL parametrizadas **estrictamente de solo lectura (`SELECT`)** autenticadas por IAM (`or27-sa-orchestrator` / token efímero OAuth2) hacia **`or27-lab-2026.or27_finops.v_focus_1_1`** (con guarda `maximumBytesBilled = 50 MiB`) y hacia las vistas de auditoría/métricas de **`or27-pg-central`** (`event_log`, `cost_ledger`, `jobs`).
    3. **Google Cloud Observability MCP**: consulta en solo lectura de spans en Cloud Trace, series SLO en Cloud Monitoring y entradas de Cloud Logging de `or27-polyglot-runner` / `or27-prev-*`.
    4. **`terraform@claude-plugins-official`**: validación oficial de esquemas y recursos del provider `hashicorp/google` al generar arquitecturas e IaC enterprise en GCP.
- **Cómo se prueba:** pruebas offline validando que `infra/mcp_toolbox_or27_readonly.yaml` rechace por construcción cualquier sentencia fuera de `SELECT` (`INSERT/UPDATE/DELETE/DROP/ALTER`), conserve el límite de `50 MiB` en BigQuery, no contenga secretos y active el perfil `P3` únicamente en tareas de arquitectura GCP, FinOps o diagnóstico operativo.
- **Costo mensual de operación:** **USD \$0.00** (capas *Always Free* de IAM, BigQuery `<50 MiB`, Cloud Trace/Monitoring).

---

#### Capacidad 7.3.3 — Gobierno CI/CD con `github@claude-plugins-official` (Solo Lectura) y Controles Multi-Perfil en la UI
- **Qué se instala y construye (Grupo A.5 + UI):**
  - Configurar **`github@claude-plugins-official`** (`github-mcp-server`) acotado estrictamente en modo **solo lectura** al repositorio `or27` (leyendo el PAT *fine-grained* desde Secret Manager `or27-github-readonly-pat` o sesión `gh` local sin exponerlo en disco/logs), permitiendo pedirle a OR27 diagnósticos automáticos de corridas de GitHub Actions (`OR27 CI`, `runners-cd.yml`) y auditorías de seguridad sobre PRs de `dependabot.yml`.
  - Actualizar **`app/index.html`**, **`app/ui.js`** y **`app/style.css`**:
    - Selector de modelos `Claude 5.6 / Fable 5.2 (Max 5x)` y selector limpio de perfil/compuertas opcionales (*Zero Bloat*): **`Estándar P0`**, **`Investigación Científica y Docs (P1)`**, **`Arquitectura GCP, FinOps & CI (P3)`**, **`Ejecutivo Personal (P2 · HITL)`**, y casillas de verificación **`G2-Sec (Semgrep/OpenAPI)`**, **`G2-UI (Playwright sobre Preview)`** y **`G2+ (Claude UltraReview)`**.
    - Panel dual en **`#finops`** mostrando el ahorro separado **Google AI Ultra 20x** + **Claude Max 5x** y el estado del **Protector de Ventana Interactiva (5 h / semanal)**.
- **Cómo se prueba:** `node --check app/ui.js`, pruebas de render/controles DOM y verificación de que `github-mcp-server` nunca exponga herramientas de escritura (`push`, `merge`, `delete`) sin compuerta explícita.
- **Costo mensual de operación:** **USD \$0.00**.

---

### ETAPA 7.4 · Productividad Ejecutiva Conectada (`Perfil P2` con HITL) y Pool de \$100 USD/mes de Créditos Claude API

#### Capacidad 7.4.1 — Perfil Confinado `P2` (*Opt-in*): Conectores `claude.ai` (`Gmail`, `Google Calendar`, `Google Drive`, `Claude Docs`) con HITL Durable
- **Qué se construye:**
  - Coordinador **`app/conectores_ejecutivos.py`** **100 % *opt-in*** (`ejecutivo_personal` — jamás activado por heurística automática sin elección explícita del usuario):
    - Lectura confinada de `Gmail`, `Calendar`, `Drive` y `Claude Docs` con redacción PII L1 en SSE/OTel y escudo `<datos_no_confiables_or27 nonce="...">` contra *indirect prompt injection* en correos entrantes (`OWASP LLM01`).
    - Cualquier acción con efecto externo (crear borrador en Gmail, agendar evento en Calendar o publicar en Claude Docs) suspende obligatoriamente el trabajo en estado durable **`esperando_aprobacion`** (`app/cumplimiento.py`, 0 consumo de worker) mostrando vista previa exacta hasta recibir aprobación humana en `POST /api/tareas/{id}/gate`.
- **Cómo se prueba:** pruebas offline verificando desactivación sin *opt-in*, neutralización de *prompt injection* en un correo simulado y transición obligatoria a `esperando_aprobacion` antes de cualquier escritura.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.4.2 — Puente HTTPS a Claude Developer Platform (\$100 USD/mes Créditos API): `Citations API` + `Files API` con Secret Manager
- **Qué se construye:**
  - Cliente HTTPS ligero **`app/anthropic_api.py`** hacia `https://api.anthropic.com/v1/messages` y `v1/files`:
    - Custodia de llave exclusivamente en **Google Cloud Secret Manager** (`or27-anthropic-api-credits-key`) vía `app/secretos_gcp.py` + auditoría en `credential_audit_log`.
    - Dictamen documental sobre PDFs y normativas con **`Citations API` (`citations: {"enabled": true}`)**, generando `citas_verificadas.json` con anclaje exacto por documento, página y carácter.
    - Contabilidad separada en `app/finops.py` (**Pool \$100 USD/mes Créditos Anthropic API**) con **tope duro preventivo predeterminado en `\$95.00 USD/mes`** para garantizar `\$0.00` de cargo a tarjeta.
- **Cómo se prueba:** pruebas offline de parseo de `page_location` / `char_location`, custodia Secret Manager y corte duro exacto al llegar a `\$95.00 USD/mes`.
- **Costo mensual de operación:** **USD \$0.00 netos** (cubierto por los \$100 USD/mes incluidos en Claude Max).

---

#### Capacidad 7.4.3 — Evaluaciones Masivas al -50 % (`Message Batches API`) y Válvula Opcional de Desborde
- **Qué se construye:**
  - Módulo **`evaluacion/batch_anthropic.py`** sobre `v1/messages/batches` (tarifa oficial al **-50 %**) para ejecutar baterías nocturnas de calidad (`evaluacion/`, `pass^5` y comparativas A/B de `inventario/prompts.json`) consumiendo mensualmente los créditos API no acumulables **sin tocar la ventana interactiva de 5 horas de Claude Code**.
  - Conmutación opcional (*opt-in* `permitir_desborde_api_credits=False` por defecto) en `Selector` si `claude` CLI reporta `Fallo("cuota")` temporal de 5 h y existe saldo bajo el tope de `\$95.00 USD/mes`.
- **Cómo se prueba:** pruebas offline de lotes JSONL, descuento del 50 % en `app/finops.py` y respeto estricto del flag *opt-in* y del tope de `\$95.00 USD/mes`.
- **Costo mensual de operación:** **USD \$0.00 netos**.

---

## 4. Verificación, Gobernanza CI y Posicionamiento para Entrevistas de AI Solutions Architect

### Compuerta de calidad obligatoria en cada commit
1. `node --check app/ui.js` → **OK**.
2. `python -X utf8 -B -m evaluacion.eval_gate` → **OK**.
3. `python -X utf8 -B -m evaluacion.confiabilidad_mast` → **OK**.
4. `python -X utf8 -B -m app.ejecutar_pruebas` → **25/25 suites en verde** (las 24 actuales + `app.verificar_claude_max`), tanto en Windows local como en GitHub Actions (`ubuntu-latest`).

### Qué demuestra esta Iteración 7 completa en una entrevista de AI Solutions Architect
1. **Orquestación Multi-Cloud / Multi-Vendor Real (`Google Cloud` + `Anthropic First-Party`):** independencia simultánea de modelo, generación (`Gemini 4` vs. `Claude 5.6` / `Fable 5.2`) e infraestructura física con *circuit breakers* compartidos y arbitraje por entropía de Shannon $H$.
2. **DevSecOps y Verificación Cerrada de Extremo a Extremo (`G0 → G1 → G2-Test → G2-Sec → G2-UI → G2+ UltraReview`):** combina pruebas unitarias aisladas en Cloud Run (`UID 65534`, 0 IAM), SAST determinista (`Semgrep` + `42Crunch OpenAPI`), pruebas visuales E2E en navegador real (`Playwright` contra Cloud Run Preview OIDC) y auditoría multiagente en la nube (`UltraReview`).
3. **Integración Oficial Google Cloud MCP (`mcp-toolbox` + IAM Auth) y Zero Context Bloat:** acceso analítico gobernado en solo lectura a **BigQuery FOCUS (`v_focus_1_1`)**, **Cloud SQL `pgvector`**, **Cloud Observability** y **Terraform GCP** cargando herramientas dinámicamente por perfil (`--strict-mcp-config`) con 0 sobrecarga de tokens en el flujo base.
4. **FinOps Multi-Pool y Gobernanza HITL:** gestión unificada de dos suscripciones planas (Ultra 20x + Max 5x con protector de ventana de 5 h) y dos bolsas de \$100 USD/mes en créditos (GCP + Anthropic API con `Message Batches -50 %`, `Citations API` y tope duro en `\$95 USD`), más compuerta HITL durable `esperando_aprobacion` sobre conectores ejecutivos personales.
