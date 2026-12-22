# Plan de Iteración 7 · Integración Integral de Claude Max (`max_5x` · Claude Code `2.1.354+` + \$100 USD/mes Claude API) en Arquitectura Dual con Google AI Ultra 20x

**Fecha:** 2026-12-21  
**Base actual:** OR27 v4.3 Enterprise GenAI (`or27-lab-2026`, `us-central1`) · **GitHub Actions CI 100 % en verde (`24/24` suites offline + Eval Gate + Caos MAST + UI)**  
**Documento de origen:** [MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md) (*Sección 2: Inventario vivo verificado de suscripción Claude Max `max_5x` y Claude Code `2.1.354`*)  
**Estado de este plan:** **Plan guardado en espera de preguntas / aprobación del usuario (cero código runtime ni archivos JSON de inventario modificados todavía).**

---

## 1. Principios Rectores e Invariantes Intocables

1. **Cero secretos y cero PII (`AGENTS.md`):**
   - Jamás escribir correos electrónicos, UUIDs de organización, tokens OAuth, tokens `setup-token` ni llaves `sk-ant-*` en el repositorio, en los tests, en los documentos ni en los logs.
   - Si se activa el aprovechamiento de los **\$100 USD/mes en créditos de Claude Developer Platform (API)** (Etapa `7.3`), la llave vivirá exclusivamente en **Google Cloud Secret Manager** (`or27-anthropic-api-credits-key`), leída con caché TTL de 15 min por `app/secretos_gcp.py` y auditada en `credential_audit_log`.
2. **Aprovechamiento pleno sin degradar operación diaria + protección de tu cuota interactiva:**
   - El modo FinOps predeterminado permanece inamovible en **`simulacion_paralela`**: ni **Google AI Ultra 20x (`agy`)** ni **Claude Max (`claude`)** se bloquean por topes simulados Pay-as-You-Go, y ambos registran `desembolso_neto_usd = $0.00`.
   - Como **Claude Max (`max_5x`)** comparte su ventana móvil de **5 horas** y su **tope semanal** (incluyendo el cupo del 50 % semanal para `claude-fable-5-2`) con tu uso personal en Claude Web, Desktop y terminal, OR27 incorpora un **Protector Suave de Ventana Interactiva** que reserva margen para tu uso directo y evita gastar `Fable 5.2` en pasos rutinarios.
3. **Cero precios fijos en código:**
   - Todas las tarifas de lista de referencia (`claude-opus-5-6`, `claude-sonnet-5-6`, `claude-fable-5-2`, `claude-haiku-5-5`, multiplicadores de caché efímera de 1 h y descuento `-50 %` de Message Batches) viven únicamente en **`inventario/precios_modelos.json`**, verificadas por el análisis AST de `app/verificar_finops.py`.
4. **Confinamiento Zero-Trust en el host (`G0 → G1 → G2`):**
   - Ninguna invocación a `claude` desde OR27 habilitará jamás `Bash`, `PowerShell`, `Write`, `Edit` ni `NotebookEdit` sobre el sistema Windows anfitrión; toda ejecución de código generado permanece confinada en **Cloud Run (`UID 65534`, 0 IAM)**, **Vertex AI Sandbox** o **Google Colab MCP**.
   - Los servidores MCP solo se habilitan mediante perfiles confinados con listas blancas explícitas (`--strict-mcp-config --mcp-config <allowlist_efimera.json>`), pasando todo dato externo por el escudo criptográfico `<datos_no_confiables_or27 nonce="...">` (`app/seguridad_llm.py`).
5. **Commits atómicos, paridad Windows/Linux y CI siempre en verde:**
   - Cada capacidad se implementa en un commit pequeño con pruebas deterministas offline que corren tanto en Windows local como en el runner `ubuntu-latest` de GitHub Actions (sin exigir que el runner de CI tenga `claude` instalado ni sesión activa).
   - En cada cierre se mantiene en verde `node --check app/ui.js`, `python -X utf8 -B -m evaluacion.eval_gate` y `python -X utf8 -B -m app.ejecutar_pruebas`, actualizando [MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md), [README.md](README.md) y [PLAN_MAESTRO_OR27.md](PLAN_MAESTRO_OR27.md).

---

## 2. Mapa Arquitectónico: Tareas × Flujos × Procesos × Recursos Claude Max

| Recurso verificado en tu suscripción Claude Max | ¿Para qué tareas en OR27? | ¿En qué flujo de orquestación entra? | ¿Qué proceso de gobierno / FinOps lo controla? |
|---|---|---|---|
| **`claude-fable-5-2`** (`1M` entrada / `128k` salida, exclusivo Max/Ultra) | Algoritmos críticos, diseño formal, matemáticas/finanzas cuantitativas y rescate de bugs raíz complejos | **Flujo B (Árbitro Supremo):** invocado en desempate de alta entropía ($H > 0.90$), rescate en ronda $\ge 2$ tras fallo `G2` o elección explícita en UI | Protector suave de ventana de 5 h y reserva semanal del 50 %; FinOps registra `api_equivalente_usd` con `desembolso_neto_usd = $0.00` |
| **`claude-opus-5-6`** (`1M` / `128k` / caché `1 h` / `--effort` hasta `max`) | Planificación arquitectónica compleja, refactorización de repositorios completos y entregas masivas en 1 solo paso | **Flujos A y B:** planificador/revisor frontera independiente frente a Gemini 4 Carbon y producción continua de `128k` sin fragmentación artificial | `--exclude-dynamic-system-prompt-sections` para maximizar aciertos de caché efímera de 1 hora entre turnos (`-80 %` consumo de cuota) |
| **`claude-sonnet-5-6`** (`1M` / `128k` / caché `1 h`) | Desarrollo Full-Stack/API diario, revisión cruzada multi-nube, informes técnicos y síntesis documental | **Flujo A (Doble Infraestructura):** caballo de batalla diario en Anthropic `firstParty` haciendo par cruzado con Gemini 4 en Google `agy` | `CircuitBreaker` compartido (`0 ms` failover entre Google Cloud y Anthropic Cloud) + streaming NDJSON en vivo a consola SSE |
| **`claude-haiku-5-5`** (`1M` / `128k` / `thinkingTokens`) | Clasificación rápida, extracciones estructuradas ligeras y degradación `economico` de familia independiente | **Flujo B (Peldaño Económico):** par independiente de `Gemini 4 Hydrogen/Helium` cuando se activa `aplicacion_activa` al 80 % del presupuesto | Catalogado como `tier_economico = "economico"` en `inventario/precios_modelos.json` |
| **8 MCPs científicos locales + `context7` + `WebSearch`** | Revisiones sistemáticas de literatura con DOIs verificados y código con documentación viva de SDKs recientes | **Flujo C · Perfil `P1` (`investigacion_verificada`):** lista blanca MCP estrictamente de **solo lectura**, sin acceso a shell ni disco del host | Escudo anti-*prompt injection* `<datos_no_confiables_or27 nonce="...">` + matriz `MATRIZ_RBAC_AGENTES` |
| **`claude ultrareview --json --no-post`** | Auditoría profunda de seguridad, inyecciones, fugas de recursos y condiciones de carrera en apps/APIs | **Flujo D · Compuerta `G2+ UltraReview`:** tras superar `pytest`/OpenAPI en Cloud Run (`G2`), audita un *worktree* temporal limpio e inyecta `bugs.json` al revisor | Redacción previa L1 de secretos/PII antes de subir al motor cloud + degradación limpia si se agota el timeout |
| **4 conectores `claude.ai` (`Gmail`, `Calendar`, `Drive`, `Claude Docs`)** | Productividad ejecutiva personal conectada (cruzar agenda, correos y documentos de Drive para generar entregables) | **Flujo C · Perfil `P2` (`ejecutivo_personal`, 100 % *opt-in*):** lectura bajo solicitud explícita y pausa antes de cualquier escritura externa | Redacción PII L1 en SSE/OTel + escudo `nonce` en correos entrantes + compuerta HITL durable `esperando_aprobacion` |
| **\$100 USD/mes Créditos Claude Developer Platform (API)** | (1) Dictámenes sobre PDFs con citas verificables exactas (**Citations API**)<br>(2) Baterías nocturnas `evaluacion/` y `pass^k` al **-50 %** (**Message Batches API**) | **Flujo E + Proceso "Use-It-Or-Lose-It":** aprovecha mensualmente los \$100 USD no acumulables sin gastar un solo token de la ventana de 5 h de Claude Code | API Key solo en **Secret Manager** (`or27-anthropic-api-credits-key`) + tope duro preventivo FinOps en **`\$95.00 USD/mes`** (0 cargo a tarjeta) |

---

## 3. Plan Detallado de Implementación por Etapas y Capacidades

---

### ETAPA 7.1 · Núcleo Multi-Proveedor Resiliente, Generación `5.6` / `Fable 5.2` y FinOps Dual *(Prioridad #1 — Impacto Inmediato)*

#### Capacidad 7.1.1 — Adaptador Resiliente `claude >= 2.1.354`, Resolución Canónica Gobernada, Streaming SSE y Caché de 1 Hora
- **Problema actual que resuelve:**
  - [proveedores.py](app/proveedores.py) (línea 329) exige `info["version"] == "2.1.332"` (descartando `2.1.354`) y (línea 459) exige `real == ruta.canonico` contra `5-5` (rechazando `claude-opus-5-6` y `claude-sonnet-5-6`). Además invoca `claude` en modo JSON bloqueante sin emitir fragmentos en vivo a la consola SSE ni estabilizar el prompt de sistema para la caché de 1 hora.
- **Qué se construye:**
  - En **`app/proveedores.py`**:
    1. Reemplazar la validación rígida de versión de `claude` por `_version_compatible("claude", version_minima, version_detectada)` (`>= 2.1.354` dentro de la misma versión mayor `2.x`), tanto en instalación npm de Windows como en binario POSIX/PATH.
    2. Reemplazar la comparación rígida `real != ruta.canonico` por un validador gobernado `_canonico_compatible(ruta, real)` que verifica que el modelo resuelto en `modelUsage` pertenezca exactamente a la misma familia y línea solicitada (`claude-opus-5-*`, `claude-sonnet-5-*`, `claude-fable-5-*`, `claude-haiku-5-*`), registrando siempre el `canonicalModel` exacto (`claude-opus-5-6`, etc.) en `captures`, `event_log` y `cost_ledger`.
    3. Soportar `--effort` parametrizado por rol/complejidad (`low`/`medium` en `haiku`/tareas ligeras, `high` en `plan`/`revision`/`codigo` con `sonnet`/`opus`, `xhigh` en `complejo`/rescate) y añadir `--exclude-dynamic-system-prompt-sections` para maximizar aciertos en `cacheCreationEphemeral1hInputTokens` (caché efímera de 1 hora).
    4. Soportar salida NDJSON en streaming (`--output-format stream-json --verbose`) en `preparar()`, `leer()` y `_extraer_fragmento_stream("claude", ...)`, emitiendo deltas de razonamiento/progreso hacia `CONSOLE_CHUNK` (previamente filtrados por el redactor PII L1) y conservando compatibilidad total en `leer()` con respuestas JSON de objeto único para no romper ninguna prueba existente.
  - En **`inventario/claude-qwen.json`** e **`inventario/claude-qwen.md`**:
    - Actualizar ficha de `claude` a versión base `"2.1.354"` y canónicos verificados en vivo: `claude-haiku-5-5`, `claude-sonnet-5-6`, `claude-opus-5-6` y `claude-fable-5-2`.
- **Cómo se prueba (offline y en vivo):**
  - Pruebas unitarias deterministas en `app/verificar_claude_max.py` simulando: auto-actualización `2.1.354` → `2.1.400` (aceptada), desvío inválido de modelo `opus` → `haiku` (rechazado con `Fallo("perfil")`), parseo tanto de `json` clásico como de `stream-json` con `cacheCreationEphemeral1hInputTokens`, y degradación limpia de flags si alguna bandera cambiara en el futuro.
- **Costo mensual de operación:** **USD \$0.00** (incluido en suscripción Claude Max).

---

#### Capacidad 7.1.2 — Independencia de Doble Infraestructura, Salida Continua `128k` y Árbitro Supremo `claude-fable-5-2`
- **Qué se construye:**
  - **Preferencia de doble infraestructura física en `app/selector.py`:**
    - Al ordenar candidatos para revisión o segunda opinión, además de exigir familia distinta (`r.familia not in familias`), desempatar priorizando **canal/infraestructura física independiente** (`r.cli not in clis_autores`): si `agy` (`Gemini 4 Carbon`) produjo el artefacto, el revisor preferido es `claude:sonnet` / `claude:opus` (`Anthropic firstParty 5.6`) antes que `agy:claude-*`, y viceversa. Si uno de los dos canales abre su `CircuitBreaker`, el otro absorbe la carga en $0\text{ ms}$.
  - **Aprovechamiento de ventana `1M` entrada / `128k` salida continua en `app/motor.py` y `app/informe.py`:**
    - Cuando el perfil activo tiene `contexto >= 1000000` y `salida >= 128000` (`claude-opus-5-6`, `claude-sonnet-5-6`), permitir entregas extensas coherentes en un solo paso sin forzar la partición en 3 fragmentos salvo que el tamaño estimado supere el umbral seguro de salida única o se requiera recuperación parcial por fragmentos.
  - **Gobernanza del Árbitro Supremo `claude:fable` (`claude-fable-5-2`) en `app/autonomia.py`, `app/selector.py` y `app/motor.py`:**
    - Mantener `claude:fable` fuera del desgaste de turnos triviales y activarlo automáticamente en tres disparadores de alto retorno:
      1. **Desempate de alta entropía ($H > 0.90$):** cuando `Gemini 4` y `Sonnet/Opus` discrepan en `evaluar_consenso_frontera`.
      2. **Rescate cognitivo en Ronda $\ge 2$:** cuando una ronda previa de corrección falló contra la suite ejecutable independiente `G2` en Cloud Run.
      3. **Selección explícita del usuario** (`preferencia = "claude:fable"`).
- **Cómo se prueba:**
  - Pruebas offline verificando que ante autor `agy:gemini-4-carbon-high` el selector elige primero `claude:sonnet`/`claude:opus` (`firstParty`), que un empate de entropía $H = 1.0$ convoca a `claude:fable` como tercer juez desempatador, y que en ronda 2 tras fallo `G2` se promueve `claude:fable` si el protector de cuota lo permite.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.1.3 — FinOps Paralelo Dual (`Ultra 20x + Max 5x`) y Protector Suave de Ventana Interactiva (5 h / Semanal)
- **Qué se construye:**
  - En **`inventario/precios_modelos.json`** (cero literales flotantes en código Python):
    - Añadir fichas tarifarias de referencia Pay-as-You-Go para `claude-opus-5-6`, `claude-sonnet-5-6` y `claude-fable-5-2` (incluyendo tarifas de lectura/escritura de caché efímera de 1 h).
    - Añadir `"claude"` junto a `"agy"` en rutas cubiertas por suscripción plana, diferenciando metadatos de origen (`suscripcion_origen: "google_ai_ultra_20x"` vs. `"claude_max_5x"`) para que `#finops` y el reporte Showback FOCUS muestren el **ahorro desglosado por cada suscripción** y el ahorro combinado total.
    - Declarar en `presupuestos_defecto` los parámetros del protector suave de cuota Max (`ventana_claude_5h_api_equiv_suave_usd` y `semanal_fable_api_equiv_suave_usd`).
  - En **`app/finops.py`**:
    - Función `evaluar_reserva_ventana_claude(modelo, explicitamente_solicitado=False)` que consulta `cost_ledger` en las últimas 5 horas y 7 días:
      - Si el usuario pidió explícitamente el modelo, **siempre lo permite**.
      - Si es selección automática y `claude-fable-5-2` ya consumió su presupuesto suave de reserva semanal/5 h, sugiere degradación transparente a `claude-opus-5-6` o `agy:gemini-4-carbon-high` emitiendo señal diagnóstica `CLAUDE_MAX_RESERVE_GUARD`, protegiendo tu sesión interactiva personal.
- **Cómo se prueba:**
  - Extensión de `app/verificar_finops.py` y `app/verificar_claude_max.py` comprobando AST sin flotantes, `desembolso_neto_usd == 0.0` para `claude:*`, cálculo exacto de `ahorro_suscripciones_usd` y activación del protector suave de ventana de 5 h para `Fable 5.2` sin bloquear elecciones explícitas del usuario.
- **Costo mensual de operación:** **USD \$0.00**.

---

### ETAPA 7.2 · Investigación Científica Verificada (`Perfil P1`), Auditoría Cloud `G2+ UltraReview` y Controles UI

#### Capacidad 7.2.1 — Perfil Confinado `P1` (`investigacion_verificada`): 8 MCPs Científicos + `context7` + `WebSearch` con Escudo `nonce`
- **Qué se construye:**
  - En **`app/proveedores.py`** y **`app/seguridad_llm.py`**:
    - Soporte formal de **Perfiles de Confinamiento de Herramientas** en `preparar()` para `claude`:
      - **`P0` (`confinado_cero_herramientas`, default):** `--tools "" --strict-mcp-config` (exactamente el aislamiento actual).
      - **`P1` (`investigacion_solo_lectura`):** genera en la carpeta temporal de la llamada un archivo `mcp_readonly.json` con únicamente los servidores MCP permitidos de solo lectura disponibles en el equipo (`openalex`, `arxiv`, `semantic-scholar`, `crossref`, `pubmed`, `europepmc`, `google-scholar`, `core`, `context7`, `claude.ai Claude Docs`), pasa `--tools "WebSearch" --strict-mcp-config --mcp-config <mcp_readonly.json>` y bloquea explícitamente con `--disallowedTools "Bash,PowerShell,Write,Edit,NotebookEdit,Task,Workflow,CronCreate"` (excluyendo siempre `codex-agent` y `claude-agent` para impedir recursión fuera de OR27).
    - Registro de permisos `P0`/`P1`/`P2` en `MATRIZ_RBAC_AGENTES` (`app/seguridad_llm.py`) y envoltura automática de resultados externos con `<datos_no_confiables_or27 nonce="...">` + escáner anti-*prompt injection*.
  - En **`app/estrategias.py`**:
    - Nueva estrategia `investigacion_verificada` para consultas de literatura científica, estado del arte con referencias/DOIs o síntesis de documentación oficial reciente (`context7`).
- **Cómo se prueba:**
  - Pruebas offline verificando los flags exactos generados en `P0` vs. `P1`, la ausencia garantizada de `Bash`/`PowerShell`/`Write`/`codex-agent` en `mcp_readonly.json`, el bloqueo automático de `P1` si la compuerta `G0` detectó `contiene_sensibles=True` (para jamás enviar datos confidenciales locales a buscadores externos) y el filtrado anti-*injection* con `nonce`.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.2.2 — Compuerta `G2+ UltraReview`: Auditoría Multiagente Cloud de Seguridad y Concurrencia
- **Qué se construye:**
  - Nuevo módulo **`app/ultrareview_claude.py`** integrado opcionalmente tras `probar_proyecto()` (`G2`) en `app/motor.py`:
    1. Materializa los archivos del snapshot candidato en un directorio Git temporal aislado (`git init` efímero fuera de OneDrive), pasando cada archivo por el verificador de cero secretos/PII L1 antes de invocar la revisión remota.
    2. Ejecuta `claude ultrareview --json --no-post --trust-workspace --timeout <min>` (sin publicar jamás comentarios en GitHub, solo recuperando el payload estructurado `bugs.json`).
    3. Normaliza los hallazgos (`severidad`, `categoria`, `archivo`, `linea`, `descripcion`) como evidencia determinista complementaria `G2+` para el revisor independiente; si `ultrareview` detecta vulnerabilidades críticas o de alta severidad verificables, alimenta una ronda acotada de `corregir()`.
    4. Si el usuario no activó `ultrareview` o el servicio remoto no está disponible, degrada limpiamente registrando `DIAGNOSTIC_SIGNAL` sin bloquear la validación `G2` de Cloud Run.
- **Cómo se prueba:**
  - Pruebas offline con *mocks* deterministas de `bugs.json` (caso limpio `0 bugs`, caso con condición de carrera/SQLi de severidad alta que dispara ronda de corrección y caso de timeout remoto con degradación segura).
- **Costo mensual de operación:** **USD \$0.00** (incluido en Claude Max).

---

#### Capacidad 7.2.3 — Controles en UI para Estrategias Claude Max y Visibilidad FinOps Dual (`#nueva`, `#inventario`, `#finops`)
- **Qué se construye:**
  - En **`app/index.html`**, **`app/ui.js`** y **`app/style.css`**:
    - En *Opciones avanzadas* del componedor universal: exposición clara de los perfiles `Claude Opus 5.6`, `Claude Sonnet 5.6`, `Claude Fable 5.2 (Árbitro Max)` y `Claude Haiku 5.5`, más interruptores opcionales **`Investigación verificada (MCPs científicos + Context7)`** y **`Auditoría Cloud G2+ (UltraReview)`**.
    - En la vista **`#finops`**: tarjetas separadas o desglose de **Ahorro Google AI Ultra 20x** + **Ahorro Claude Max 5x**, e indicador de salud del **Protector de Ventana Interactiva (5 h / Fable semanal)**.
- **Cómo se prueba:**
  - `node --check app/ui.js` y pruebas DOM/API en `app/verificar_claude_max.py` asegurando cero regresiones en `app/verificar_fase4.py` y `app/verificar_finops.py`.
- **Costo mensual de operación:** **USD \$0.00**.

---

### ETAPA 7.3 · Productividad Ejecutiva Conectada (`Perfil P2` con HITL) y Pool de \$100 USD/mes de Créditos Claude API

#### Capacidad 7.3.1 — Perfil Confinado `P2` (*Opt-in*): Conectores `claude.ai` (`Gmail`, `Google Calendar`, `Google Drive`, `Claude Docs`) con HITL Durable
- **Qué se construye:**
  - Nuevo coordinador **`app/conectores_ejecutivos.py`** bajo estrategia **100 % *opt-in*** (`ejecutivo_personal` — nunca se activa sola sin que el usuario marque explícitamente el conector personal en la tarea):
    - **Fase de lectura confinada:** permite consultar únicamente los conectores remotos `claude.ai` autorizados por el usuario para esa tarea (`Gmail`, `Calendar`, `Drive`, `Claude Docs`), redactando automáticamente PII L1 en logs/consola SSE y envolviendo cuerpos de correos/documentos en `<datos_no_confiables_or27 nonce="...">` para impedir que un correo externo malicioso inyecte instrucciones al agente (`OWASP LLM01`).
    - **Compuerta HITL obligatoria antes de efectos externos (`OWASP LLM06`):** cualquier acción con efecto lateral externo (guardar borrador en Gmail, crear/modificar evento en Google Calendar o publicar documento en Claude Docs) genera primero una propuesta auditable y pone la tarea en pausa durable **`esperando_aprobacion`** (`app/cumplimiento.py`, 0 consumo de worker) hasta recibir aprobación humana explícita en `/api/tareas/{id}/gate`.
- **Cómo se prueba:**
  - Pruebas offline verificando que: (1) sin flag *opt-in* explícito jamás se montan conectores personales; (2) un correo simulado con *indirect prompt injection* es neutralizado por el escudo `nonce`; y (3) toda acción de escritura pasa obligatoriamente a `esperando_aprobacion` antes de ejecutarse.
- **Costo mensual de operación:** **USD \$0.00**.

---

#### Capacidad 7.3.2 — Puente HTTPS a Claude Developer Platform (\$100 USD/mes Créditos API): `Citations API` + `Files API` con Secret Manager
- **Qué se construye:**
  - Nuevo cliente HTTPS ligero **`app/anthropic_api.py`** (`urllib`/`httpx` estándar, sin dependencias pesadas nuevas) hacia `https://api.anthropic.com/v1/messages` y `v1/files`:
    - Recupera la API Key exclusivamente desde **Google Cloud Secret Manager** (`or27-anthropic-api-credits-key`) vía `app/secretos_gcp.py` (0 secretos en disco o variables sueltas, con auditoría en `credential_audit_log`).
    - Implementa extracción y dictamen documental con **`Citations API` (`citations: {"enabled": true}`)** sobre PDFs y textos normativos/técnicos, devolviendo junto con el entregable un anexo estructurado `citas_verificadas.json` con citas exactas (`documento`, `página` / `offset`, `texto_citado`).
    - Registra cada llamada en `cost_ledger` bajo un tercer cubo contable claro en `app/finops.py`: **Créditos Mensuales Anthropic API (\$100 USD/mes)**, con un **tope duro preventivo predeterminado en `\$95.00 USD/mes`** (incluso en operación normal de ese puente API) para garantizar matemáticamente `\$0.00` de cargo a tarjeta al agotarse el crédito mensual incluido.
- **Cómo se prueba:**
  - Pruebas offline simulando respuestas `citations` (`page_location` y `char_location`), rotación/lectura desde Secret Manager mockeado y corte preventivo exacto al alcanzar `\$95.00 USD/mes` del pool de créditos API.
- **Costo mensual de operación:** **USD \$0.00 netos** (cubierto al 100 % por los \$100 USD/mes incluidos en Claude Max, protegido con corte duro en \$95 USD).

---

#### Capacidad 7.3.3 — Evaluaciones Masivas al -50 % (`Message Batches API`) y Válvula Opcional de Desborde
- **Qué se construye:**
  - Nuevo módulo **`evaluacion/batch_anthropic.py`** sobre `https://api.anthropic.com/v1/messages/batches` (tarifa oficial al **-50 %**):
    - Permite empaquetar corridas de evaluación offline (`evaluacion.eval_gate` extendido, comparativas A/B entre versiones de `inventario/prompts.json` o muestreos `pass^5`) y ejecutarlas de forma asíncrona contra los **\$100 USD/mes de créditos API** ("use-it-or-lose-it"), **sin tocar ni un solo token de la ventana interactiva de 5 horas de Claude Code**.
  - **Válvula opcional de continuidad (*opt-in*, desactivada por defecto):**
    - Si el usuario habilita `permitir_desborde_api_credits=True` en una tarea urgente y el CLI `claude` devuelve `Fallo("cuota")` por límite temporal de ventana de 5 h, `Selector` puede respaldarse en `app/anthropic_api.py` siempre que el consumo mensual del pool API esté por debajo del tope duro de `\$95.00 USD`.
- **Cómo se prueba:**
  - Pruebas offline del serializador JSONL/payloads de `Message Batches`, descuento exacto del 50 % en `app/finops.py` y verificación de que el desborde permanece inactivo salvo autorización explícita y saldo disponible bajo `\$95.00 USD`.
- **Costo mensual de operación:** **USD \$0.00 netos**.

---

## 4. Verificación, Gobernanza CI y Valor para Entrevistas de AI Solutions Architect

### Compuerta de calidad obligatoria en cada commit
1. `node --check app/ui.js` → **OK**.
2. `python -X utf8 -B -m evaluacion.eval_gate` → **OK**.
3. `python -X utf8 -B -m evaluacion.confiabilidad_mast` → **OK**.
4. `python -X utf8 -B -m app.ejecutar_pruebas` → **25/25 suites en verde** (las 24 actuales + la nueva suite `app.verificar_claude_max`), tanto localmente en Windows como en GitHub Actions (`ubuntu-latest`).

### Qué demuestra esta Iteración 7 en una entrevista de AI Solutions Architect
- **Arquitectura Multi-Cloud / Multi-Vendor GenAI sin Lock-in:** orquestación real entre **Google Cloud (`Gemini 4` + Vertex AI + Cloud Run)** y **Anthropic First-Party (`Claude 5.6` + `Fable 5.2` + `UltraReview` + `Citations/Batches API`)** con *circuit breakers* compartidos y revisión cruzada sobre infraestructuras físicas independientes.
- **Arbitraje Cognitivo y FinOps Multi-Pool:** gestión simultánea de cuotas planas (Ultra 20x + Max 5x con protección de ventanas móviles de 5 h) y bolsas mensuales de créditos cloud/API (\$100 GCP + \$100 Anthropic con Message Batches al -50 % y corte duro preventivo antes de facturar tarjeta), modelado bajo **FOCUS 1.1**.
- **Seguridad Agéntica Zero-Trust para MCPs y Conectores Personales:** segregación formal de perfiles de herramientas (`P0` sin red/herramientas, `P1` MCPs científicos de solo lectura con escudo anti-*prompt injection* `nonce`, y `P2` conectores ejecutivos Gmail/Calendar/Drive con redacción PII L1 y compuerta HITL durable `esperando_aprobacion` antes de cualquier escritura).
