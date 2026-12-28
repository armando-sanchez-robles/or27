# Plan de Iteración 6 · Evolución Enterprise GenAI de OR27 (FinOps en Tiempo Real, Gobierno de API Keys, Seguridad y SRE en Google Cloud)

**Fecha:** 2026-12-21  
**Base actual:** OR27 v4.2 (`or27-lab-2026`, `us-central1`) · **CI en GitHub Actions en verde (19/19 suites offline + caos MAST + UI)**  
**Documento de origen:** [INVESTIGACION_ENTERPRISE_GENAI.md](../../INVESTIGACION_ENTERPRISE_GENAI.md)  
**Estado de este plan:** **Propuesta en espera de aprobación del usuario (Paso 2 — cero código de producto modificado todavía).**

---

## 1. Principios de Diseño y Reglas de Ejecución (Paso 3)

1. **Orden estricto orientado al impacto en entrevistas de AI Solutions Architect:**
   - **Etapa 6.1:** FinOps y observabilidad del costo de tokens en tiempo real (`FIN-01` a `FIN-05` + tokens/costo en spans `OBS-01`).
   - **Etapa 6.2:** Gobierno de credenciales, Secret Manager y API Keys a escala (`GOV-01` a `GOV-04`).
   - **Etapa 6.3:** Límites RPM/TPM, resiliencia compartida y seguridad LLM/agéntica (`RES-01` a `RES-03`, `SEC-01` a `SEC-03`).
   - **Etapa 6.4:** Exportación OTel/Cloud Monitoring, SLOs, versionado de prompts + Eval Gate y cumplimiento/auditoría (`OBS-02`, `OBS-03`, `QA-01`, `QA-02`, `COM-01` a `COM-03`, `ARC-01`, `ARC-02`).
2. **FinOps como ejercicio Enterprise en paralelo (sin limitar jamás tus cuotas de Google AI Ultra 20x ni tus \$100 USD de créditos):**
   - **Modo por defecto (`modo_finops = "simulacion_paralela"`):** cada llamada calcula en paralelo **cuánto costaría exactamente usando las APIs directas Pay-as-You-Go (Vertex AI / Anthropic API sin suscripción Ultra)** (`api_equivalente_usd`), además del costo bruto cubierto por créditos GCP (`gcp_creditos_usd`) y tu desembolso neto real (`desembolso_real_usd`, normalmente `\$0.00`). En este modo por defecto, **OR27 nunca bloquea, frena ni degrada tus modelos Ultra 20x (`Claude Opus/Sonnet 5.5`, `Gemini 4 Carbon/Neon`)**: solo registra las señales simuladas (*"Al 80 % habría degradado a Flash/Haiku; al 100 % habría cortado"*) y calcula el **ahorro real obtenido gracias a tu suscripción Ultra**.
   - **Modo de prueba conceptual / Demo Enterprise (`modo_finops = "aplicacion_activa"`, activable *opt-in* por tarea, por Virtual API Key o con 1 interruptor en la UI):** aplica en vivo la degradación automática de modelo al 80 % y el corte duro al 100 % tomando como base el `api_equivalente_usd`, permitiéndote demostrar el mecanismo real en una entrevista de arquitectura sin sacrificar tu operación diaria.
   - **Cero precios fijos en código:** todas las tarifas vivirán en **`inventario/precios_modelos.json`**, versionado con `fecha_vigencia`, `fuente_oficial_url` y `moneda`.
3. **Economía personal costo-cero (~USD \$0.00 – \$0.50/mes adicionales):** cada capacidad aprovecha las capas *Always Free* de Google Cloud (Secret Manager, BigQuery, Cloud Logging, Cloud Trace, Cloud Monitoring) y sustituye componentes con cargo fijo empresarial alto (como Apigee X o Looker Enterprise) por implementaciones nativas equivalentes en OR27, documentando explícitamente **qué se gana y qué se pierde** en el trade-off arquitectónico.
4. **Cero regresiones y commits atómicos:**
   - **1 capacidad = 1 commit pequeño** que conserva toda la funcionalidad actual sin borrar flujos existentes.
   - Cada capacidad añade pruebas deterministas offline dentro de `python -X utf8 -B -m app.ejecutar_pruebas`, manteniendo **GitHub Actions CI en verde**.
   - Ningún secreto, llave ni dato personal entra jamás al repositorio ni a los logs.
   - Al cerrar cada capacidad se actualizan `README.md` y `PLAN_MAESTRO_OR27.md`, y se entrega un resumen de **3–4 líneas de posicionamiento para entrevista de AI Solutions Architect**.

---

## 2. Decisiones de Costo Enterprise vs. Alternativa Personal en GCP (Trade-offs Transparentes)

Antes del desglose por capacidad, esta tabla resume las 5 decisiones donde un servicio enterprise de GCP sería caro o inviable para un proyecto personal, la alternativa de bajo costo elegida para `or27-lab-2026` y **exactamente qué se pierde**:

| Necesidad Enterprise | Servicio Enterprise Estándar (Costo alto) | Alternativa en `or27-lab-2026` (Costo ~\$0) | ¿Qué se conserva y qué se pierde? (Respuesta honesta de Arquitecto) |
|---|---|---|---|
| **AI Gateway y gobierno de Virtual API Keys por consumidor** | **Apigee X + Apigee AI Gateway** (~USD \$300 – \$1,500+/mes por entorno regional activo) | **Broker nativo de Virtual Keys en OR27 (`app/gobierno_claves.py`) + Cloud SQL + Secret Manager (HMAC pepper)** (\$0/mes) | **Se conserva:** emisión de llaves virtuales `or27_vk_*` almacenadas solo por hash HMAC-SHA256, rotación dual sin caída, revocación instantánea, cuotas RPM/TPM, lista blanca de modelos y presupuesto por `project_id`/`tenant_id`.<br>**Se pierde:** distribución global multi-región en el borde (*edge POPs*), portal de desarrolladores autogestionado out-of-the-box y políticas monetizadas de Apigee. |
| **Tablero ejecutivo de FinOps y Showback/Chargeback** | **Looker (Enterprise Platform)** (~USD \$3,000+/mes) | **Vista FinOps en vivo integrada en la UI de OR27 + BigQuery Free Tier + exportador FOCUS CSV/JSON** (\$0/mes) | **Se conserva:** visibilidad en tiempo real (0 s de latencia vs. horas en BI), gasto hoy/mes, por tarea/modelo/agente/proyecto, barra de presupuesto restante y conciliación SQL contra BigQuery.<br>**Se pierde:** modelado semántico LookML corporativo, SSO SAML para ejecutivos externos y programación de reportes PDF por correo corporativo. |
| **Inspección de PII y defensa contra Prompt Injection** | **Escaneo 100 % síncrono con Cloud DLP + Model Armor en cada chunk de consola/log** (pago por GiB/millón de tokens si el volumen crece) | **Pipeline híbrido L1 + L2:** redactor determinista L1 local/en-memoria (0 ms, \$0) en el 100 % del tráfico + **Cloud Sensitive Data Protection (`dlp.googleapis.com`)** bajo demanda / en tareas marcadas sensibles con tope mensual de bytes (~USD \$0.00 – \$0.20/mes) | **Se conserva:** enmascarado inmediato de tarjetas (Luhn), CURP, RFC, SSN, emails, teléfonos y llaves en entradas, salidas y spans OTel, más integración real con la API oficial de Cloud DLP.<br>**Se pierde:** clasificación ML contextual profunda de PII no estructurada (ej. nombres propios ambiguos en prosa libre) en tareas donde no se active el nivel L2 de Cloud DLP. |
| **Perímetro anti-exfiltración de datos** | **VPC Service Controls (VPC-SC) + Cloud KMS HSM / CMEK** (VPC-SC cuesta \$0 pero **exige Google Workspace / Cloud Identity Organization**; KMS cuesta ~USD \$0.06/llave/mes + operaciones) | **Arquitectura Zero-Trust de proyecto único** (Cloud Run `--no-allow-unauthenticated`, `or27-runner-exec` con 0 IAM, Signed URLs V4 por objeto, egress cerrado) + **política declarativa VPC-SC documentada como código (Terraform/YAML de referencia)** (\$0/mes) | **Se conserva:** aislamiento real de ejecución y diseño de referencia auditable para entrevistas.<br>**Se pierde (y no se puede verificar en vivo sin `Organization`):** bloqueo a nivel de plano de control de Google contra una credencial robada de administrador que intente copiar blobs GCS hacia otro proyecto GCP externo. |
| **Evaluación continua con juez LLM en cada commit de CI** | **Vertex AI Gen AI Evaluation Service corriendo en cada `git push`** (consumo continuo de tokens en CI) | **Eval Gate determinista offline en cada push de CI** (contratos, regresión de tokens/precios, *golden fixtures* y `pass^k` simulado, \$0) + **adaptador `Vertex AI Eval` bajo demanda (`--live-eval`)** | **Se conserva:** CI rápido (<2 min), determinista, sin secretos en PRs de Dependabot y detección inmediata de regresiones.<br>**Se pierde:** puntuación semántica con juez LLM en vivo en cada commit ordinario (se reserva para cambios mayores de modelo/prompt bajo demanda). |

---

## 3. Plan Detallado por Capacidad

---

### ETAPA 6.1 · FinOps y Observabilidad del Costo de Tokens en Tiempo Real *(Prioridad #1)*

#### Capacidad 6.1.1 — Catálogo Versionado de Precios y Motor de Tarificación Multi-Proveedor (`FIN-02` + base `FIN-01`)
- **Qué se construye:**
  - Archivo versionado **`inventario/precios_modelos.json`** (cero precios fijos en Python) con esquema validado: `version_catalogo`, `fecha_vigencia` (`2026-12-21`), `fuente_oficial_url` (`https://cloud.google.com/vertex-ai/generative-ai/pricing`), `moneda` (`USD`), tipo de cambio referencial configurable y entradas por modelo canónico (`gemini-3.1-pro-preview`, `gemini-3-flash-preview`, `gemini-2.5-flash-image`, `imagen-3.0-generate-002`, `gemini-embedding-001`, familias `gemini-4-*` y `claude-opus-5.5` / `claude-sonnet-5.5` / `claude-haiku-5.5`, más tarifas unitarias de `cloud_run_vcpu_s` y `cloud_run_gib_s`).
  - Soporta tramos de contexto (`<=200000` vs. `>200000` tokens), tarifas diferenciadas de `input_per_1m`, `output_per_1m`, `cache_read_per_1m`, `cache_write_per_1m`, `reasoning_per_1m`, recargo regional (`us-central1` vs. `global`) y triple contabilidad paralela alineada con **FOCUS**:
    - `api_equivalente_usd` (*ListCost*): lo que costaría la llamada pagando directamente la API empresarial por token sin suscripción Google AI Ultra 20x (base del ejercicio conceptual FinOps).
    - `gcp_bruto_usd` (*BilledCost*): consumo bruto de servicios GCP (Vertex AI directo, Cloud Run) cubierto por tus créditos de \$100 USD/mes.
    - `desembolso_neto_usd` (*EffectiveCost*): cargo real fuera de suscripción/créditos ( más métrica explícita `ahorro_ultra_usd = api_equivalente_usd - desembolso_neto_usd`).
  - Nuevo módulo **`app/finops.py`** que valida el catálogo y calcula el desglose exacto por operación.
- **Servicios de GCP:** Vertex AI Pricing SKUs (referencia declarativa).
- **Cómo se prueba:** suite offline `app/verificar_finops.py` validando integridad del JSON (fechas, URLs, ausencia de precios negativos), cálculo exacto con caché, contexto largo `>200k`, recargo regional y separación `billed_cost_usd` vs. `list_shadow_cost_usd`.
- **Costo mensual de operación en GCP:** **USD \$0.00**.

---

#### Capacidad 6.1.2 — Extracción de Tokens en Tiempo Real, Libro Mayor (`cost_ledger`) y Streaming SSE `COST_UPDATED` (`FIN-01` + `OBS-01` tokens)
- **Qué se construye:**
  - Extracción real de uso de tokens en todos los adaptadores:
    - En `app/multimodal_gcp.py` y `app/gcp_ejecucion.py` (SDK `google-genai` sobre Vertex AI): lectura directa de `resp.usage_metadata` (`prompt_token_count`, `candidates_token_count`, `cached_content_token_count`, `thoughts_token_count`).
    - En `app/proveedores.py` y `app/cli_principales.py` / `app/cli_adicionales.py`: extracción de `usage` / `modelUsage` (`input_tokens`, `output_tokens`, `cache_read_input_tokens`, `cache_creation_input_tokens`) de los payloads JSON de `claude`, `agy`, `qwen`, `codex` y estimador determinista de respaldo (UTF-8 BPE calibrado y marcado explícitamente con `token_source="estimated"` cuando un CLI externo omita conteos).
  - Nueva tabla *append-only* **`cost_ledger`** (en SQLite `app/estado.py` y PostgreSQL `app/almacen/schema_postgres.sql`) con: `id`, `task_id`, `turno`, `event_id`, `tenant_id` (por defecto `"personal"` o el proyecto asociado a la Virtual Key), `agent_role` (`planificador`, `productor`, `corrector`, `verificador_g2`, `revisor`, `multimodal`, `sandbox`), `provider`, `model`, `pricing_version`, `token_source` (`exact` | `estimated`), `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens`, `reasoning_tokens`, `billed_cost_usd`, `list_shadow_cost_usd`, `created`.
  - Emisión en vivo del evento **`COST_UPDATED`** en `app/eventos.py` al finalizar cada llamada de modelo o ejecución de contenedor, alimentando la consola SSE en menos de 50 ms.
  - Enriquecimiento de `app/observabilidad.py` (`exportar_otlp_json`) con los atributos oficiales **OpenTelemetry GenAI**: `gen_ai.provider.name`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens`, `gen_ai.usage.reasoning.output_tokens`, `gen_ai.agent.name` y `or27.cost.billed_usd` / `or27.cost.list_usd`, más el histograma agregado `gen_ai.client.token.usage`.
- **Servicios de GCP:** Vertex AI (`usage_metadata`), Cloud SQL PostgreSQL (`orquestador.cost_ledger`).
- **Cómo se prueba:** pruebas offline en `app/verificar_finops.py` simulando respuestas de Vertex AI y CLIs con tokens exactos, caché y estimados, verificando persistencia en `cost_ledger`, emisión SSE `COST_UPDATED` y presencia de `gen_ai.usage.*` en `/api/tareas/{tid}/otel`.
- **Costo mensual de operación en GCP:** **USD \$0.00** (usa la instancia Cloud SQL ya existente).

---

#### Capacidad 6.1.3 — Presupuestos Multinivel en Modo Simulación Paralela (Default) y Modo Aplicación Activa / Demo Enterprise (`FIN-03`)
- **Qué se construye:**
  - Gestor de políticas presupuestarias en **`app/finops.py`** integrado con `app/selector.py`, `app/autonomia.py` y `app/motor.py` en tres niveles simultáneos (**por tarea**, **diario por proyecto/tenant** y **mensual global**) evaluados sobre el **costo equivalente de API directa (`api_equivalente_usd`)** en dos modos:
    - **`simulacion_paralela` (predeterminado global para tu uso personal):** evalúa los umbrales 50 % / 80 % / 100 % en paralelo y emite eventos auditables (`FINOPS_SIM_WARN_80`, `FINOPS_SIM_WOULD_DOWNGRADE`, `FINOPS_SIM_WOULD_STOP_100`) visibles en la UI y en spans OTel, **pero deja correr al 100 % tus perfiles Ultra 20x y tus créditos de \$100 USD sin degradarlos ni bloquearlos**.
    - **`aplicacion_activa` (*opt-in* por tarea, por Virtual API Key de prueba o switch *"Simular Enforcement Enterprise"* en la UI):** ejecuta la acción real del motor FinOps:
      1. **Alerta temprana (50 % y 80 %):** emite `DIAGNOSTIC_SIGNAL` (`FINOPS_BUDGET_WARN`).
      2. **Degradación automática de modelo (*Soft Cap*, 80 %):** el `Selector` redirige roles de producción/planificación de perfiles costosos (`opus`, `pro`, `carbon-high`) a perfiles eficientes (`flash`, `haiku`, `neon-low`) **conservando familia independiente en el revisor**.
      3. **Corte duro síncrono (*Hard Cap*, 100 %):** bloquea nuevas llamadas antes de invocar al proveedor y detiene limpiamente con `PRESUPUESTO_COSTO_AGOTADO` (o gate `HITL`).
  - Conector opcional receptor de alertas Pub/Sub de **Cloud Billing Budgets** para sincronizar el estado macro de `or27-lab-2026`.
- **Servicios de GCP:** Cloud Billing Budgets API (ya aprovisionados en `1,800 MXN` y `20 MXN`) + Policy Enforcer síncrono en OR27.
- **Cómo se prueba:** pruebas offline deterministas verificando que al cruzar el 80 % el `Selector` elige el modelo económico preservando familia independiente del revisor, y al cruzar el 100 % corta la ejecución sin realizar la llamada al modelo.
- **Costo mensual de operación en GCP:** **USD \$0.00**.

---

#### Capacidad 6.1.4 — Exportación de Cloud Billing a BigQuery (FOCUS) y Conciliación Contable (`FIN-04`)
- **Qué se construye:**
  - Comando idempotente en `app/gcp_provision.py` (`aprovisionar-finops-bq`) que crea el dataset regional **`or27_finops`** en **BigQuery (`us-central1`)** con expiración de particiones controlada y vistas SQL normalizadas al esquema **FOCUS 1.1** (`BilledCost`, `EffectiveCost`, `ListCost`, `ConsumedQuantity`, `ServiceName`, `SkuDescription`), listo para recibir el *Cloud Billing Standard & Detailed Usage Export*.
  - Conciliador **`app/finops_conciliacion.py`** y endpoint `GET /api/finops/conciliacion?dias=30`:
    - Cruza el libro mayor en tiempo real de OR27 (`cost_ledger`) por día y servicio (`Vertex AI`, `Cloud Run`, `Cloud SQL`, `Cloud Storage`) contra las filas reales exportadas por Cloud Billing en BigQuery (desglosando costo bruto, créditos aplicados del Google Developer Program y cargo neto a tarjeta).
    - Calcula la desviación (`drift_pct`) entre costo estimado en tiempo real y factura real, y funciona limpiamente en modo local/offline cuando el export de Cloud Billing aún está propagando sus primeras 24 h.
- **Servicios de GCP:** **BigQuery (`us-central1`)** + **Cloud Billing Export**.
- **Cómo se prueba:** pruebas offline con adaptador BigQuery simulado (validando consultas SQL parametrizadas con filtro obligatorio de partición `_PARTITIONDATE` / `usage_start_time` para no escanear tablas completas y cálculo exacto de varianza y créditos) + verificación en vivo de creación del dataset `or27_finops` en `or27-lab-2026`.
- **Costo mensual de operación en GCP:** **USD \$0.00** (BigQuery *Always Free* incluye **10 GiB de almacenamiento activo** y **1 TiB de consultas SQL/mes** gratis; una tabla de facturación personal pesa <50 MiB/mes y cada conciliación escanea <5 MiB).

---

#### Capacidad 6.1.5 — Vista FinOps en la UI y Reportes de Showback / Chargeback (`FIN-05`)
- **Qué se construye:**
  - Endpoints `GET /api/finops/resumen` y `GET /api/finops/showback?formato=json|csv&desde=...&hasta=...`:
    - Métricas en vivo: **gasto de hoy**, **acumulado del mes**, **presupuesto restante** (por tarea, diario y mensual), **economía unitaria** (*costo promedio por tarea aprobada* vs. *costo en rondas fallidas/reintentos*), desglose **por tarea**, **por modelo/familia**, **por rol de agente** y **por proyecto/tenant** (tanto en costo facturado GCP como en *shadow token cost* Ultra 20x).
    - Exportación descargable CSV/JSON compatible con columnas **FOCUS** para *showback/chargeback* por centro de costos.
  - Nueva vista dedicada **FinOps y Costos** accesible desde la barra lateral de la UI (`#finops`, junto a *Nueva tarea* e *Inventario IA Ultra*) + indicador vivo de costo equivalente API / tokens en la tira superior del workspace (`app/index.html`, `app/ui.js`, `app/style.css`), mostrando lado a lado **Costo Equivalente API Directa (ejercicio FinOps)** vs. **Ahorro Real con Ultra 20x + Créditos GCP** e incluyendo un selector rápido **Modo FinOps: `Simulación paralela (no limita Ultra)` / `Enforcement activo (Demo Enterprise)`**.
- **Servicios de GCP:** Cloud SQL (`cost_ledger`) + BigQuery (conciliación opcional).
- **Cómo se prueba:** pruebas HTTP en `app/verificar_finops.py` validando agregaciones hoy/mes/modelo/tarea/proyecto, exportación CSV FOCUS sin inyección de fórmulas, actualización SSE en vivo y coherencia 1 a 1 de IDs DOM con `node --check app/ui.js`.
- **Costo mensual de operación en GCP:** **USD \$0.00**.

---

### ETAPA 6.2 · Gobierno de Credenciales, Secret Manager y API Keys a Escala *(Prioridad #2)*

#### Capacidad 6.2.1 — Integración con Google Cloud Secret Manager y Caché en Memoria con Rotación (`GOV-01`)
- **Qué se construye:**
  - Nuevo proveedor de secretos **`app/secretos_gcp.py`** conectado a **Google Cloud Secret Manager** (`secretmanager.googleapis.com`):
    - Lectura por versión explícita o `latest` con **caché en memoria protegida por TTL** (ej. 15 min, evitando llamadas repetidas a la API y manteniéndose dentro de la cuota gratuita), purga automática en caso de `401/403` (*cache invalidation on auth failure*) y destrucción/deshabilitación de versiones antiguas tras rotar.
    - Jerarquía limpia sin secretos sueltos: **Secret Manager** como fuente primaria en GCP, conservando DPAPI local únicamente como *bootstrap* mínimo en Windows cuando no exista ADC/WIF, y cero secretos jamás en variables de entorno globales, código, SQLite o logs.
- **Servicios de GCP:** **Google Cloud Secret Manager** (`us-central1` / replicación automática).
- **Cómo se prueba:** suite offline `app/verificar_gobierno_claves.py` validando caché TTL, rotación de versión `v1 → v2` sin reiniciar el servidor, invalidación ante `401` y ausencia absoluta del valor del secreto en logs/excepciones.
- **Costo mensual de operación en GCP:** **USD \$0.00** (la capa *Always Free* de Secret Manager incluye **6 versiones de secretos activas**, **10,000 operaciones de acceso/mes** y **3 notificaciones de rotación/mes** sin costo; cualquier versión extra cuesta solo USD \$0.06/mes).

---

#### Capacidad 6.2.2 — Gobierno de API Keys a Escala: Llaves GCP Restringidas + Broker de Virtual API Keys tipo AI Gateway (`GOV-02`)
- **Qué se construye:**
  - **Plano Saliente (GCP API Keys API v2 — `apikeys.googleapis.com`):** inspector y aprovisionador declarativo que verifica que ninguna API Key del proyecto `or27-lab-2026` esté abierta (*unrestricted*), exigiendo `apiTargets` explícitos (ej. solo el servicio requerido), restricciones de IP/aplicación y alerta de llaves con antigüedad $> 90$ días.
  - **Plano Entrante Multi-Tenant (Virtual API Keys / AI Gateway en `app/gobierno_claves.py`):**
    - Emisión de llaves virtuales por equipo, proyecto o aplicación (`or27_vk_<prefijo>_<secreto>`), almacenando en base de datos **únicamente** `key_prefix` + `hmac_sha256(key, secret_manager_pepper)` (nunca la llave en texto claro).
    - Cada llave virtual define: `tenant_id` / `cost_center`, `allowed_models` (lista blanca), `rpm_limit`, `tpm_limit`, `max_daily_usd`, `expires_at`, estado (`active`, `rotating_grace`, `revoked`) y **rotación sin tiempo de inactividad** (ventana de gracia configurable donde coexisten llave saliente y entrante antes de revocar la anterior).
    - Endpoints administrativos protegidos (`POST /api/gobierno/claves`, `POST /api/gobierno/claves/{id}/rotar`, `DELETE /api/gobierno/claves/{id}`) y soporte del header `Authorization: Bearer or27_vk_...` / `X-OR27-Virtual-Key` para atribuir automáticamente tareas, cuotas y costos al `tenant_id` correspondiente (manteniendo intacto el uso local sin fricción desde la UI con sesión CSRF).
- **Servicios de GCP:** **API Keys API (`apikeys.googleapis.com`)**, **Secret Manager** (pepper HMAC), **Cloud SQL** (registro de metadatos y hashes de llaves virtuales).
- **Cómo se prueba:** pruebas offline verificando hashing HMAC irreversible, autenticación por Virtual Key, bloqueo `403` al pedir un modelo fuera de `allowed_models`, ventana de gracia en rotación dual, revocación inmediata y auditoría de llaves GCP sin restricciones.
- **Costo mensual de operación en GCP:** **USD \$0.00** (sustituye Apigee X ahorrando ~USD \$300–\$1,500/mes).

---

#### Capacidad 6.2.3 — Separación de Service Accounts por Componente e Identidades Efímeras (`GOV-03`)
- **Qué se construye:**
  - Actualización idempotente de `app/gcp_provision.py` para separar privilegios por componente siguiendo el principio de mínimo privilegio (*Least Privilege*):
    1. `or27-sa-orchestrator`: solo `cloudsql.client`, `cloudsql.instanceUser` y acceso de lectura a secretos autorizados en Secret Manager.
    2. `or27-sa-ai-caller`: solo `aiplatform.user` y `dlp.user` (invocación de modelos Vertex AI y DLP, sin poder tocar bases de datos ni desplegar contenedores).
    3. `or27-sa-sandbox-admin`: solo despliegue de `Cloud Run Jobs/Services`, lectura de `or27-runners` en Artifact Registry, `iam.serviceAccountUser` exclusivamente sobre `or27-runner-exec` y objetos bajo `staging/*` / `previews/*` / `artefactos/*` en GCS.
    4. `or27-runner-exec`: **0 permisos IAM** (ejecución no confiable en `UID 65534`).
  - Soporte de emisión de **tokens efímeros de corta duración (TTL 15–60 min)** mediante **IAM Service Account Credentials API (`iamcredentials.googleapis.com`: `generateAccessToken` / `generateIdToken`)** (*Service Account Impersonation*), eliminando la necesidad de descargar nuevas llaves JSON estáticas para cada componente.
- **Servicios de GCP:** **Cloud IAM**, **IAM Service Account Credentials API**, **Workload Identity Federation**.
- **Cómo se prueba:** pruebas offline validando que cada cliente de subsistema (DB, Vertex, Cloud Run) solicite únicamente los *scopes* e identidad de su componente y verificación de matriz IAM en `or27-lab-2026`.
- **Costo mensual de operación en GCP:** **USD \$0.00** (IAM, Service Accounts e Impersonation son gratuitos en GCP).

---

#### Capacidad 6.2.4 — Bitácora Forense de Uso de Credenciales y Consulta de Cloud Audit Logs (`GOV-04`)
- **Qué se construye:**
  - Tabla *append-only* `credential_audit_log` (quién usó, creó, rotó, degradó o falló autenticación con qué `key_prefix` / Service Account, desde qué origen, hacia qué modelo/recurso y cuándo, **jamás** guardando el secreto).
  - Conector de auditoría en `app/gobierno_claves.py` y endpoint `GET /api/gobierno/auditoria` que correlaciona eventos internos de llaves virtuales con entradas reales de **Cloud Audit Logs** (`cloudaudit.googleapis.com%2Factivity` y `data_access` sobre `secretmanager.googleapis.com` e `iam.googleapis.com`) vía Cloud Logging API.
- **Servicios de GCP:** **Cloud Audit Logs** (*Admin Activity* gratuito + *Data Access* acotado únicamente a `secretmanager.googleapis.com` para no inflar volumen).
- **Cómo se prueba:** pruebas offline verificando trazabilidad de accesos permitidos/denegados (`401/403`) y parseo de entradas `ProtoPayload` de Cloud Audit Logs.
- **Costo mensual de operación en GCP:** **USD \$0.00** (Cloud Logging incluye **50 GiB/mes gratis** por proyecto; los logs de acceso a Secret Manager ocupan <5 MiB/mes).

---

### ETAPA 6.3 · Límites RPM/TPM, Resiliencia Compartida y Seguridad LLM/Agéntica *(Prioridad #3 — Alta)*

#### Capacidad 6.3.1 — Rate Limiting y Cuotas Multinivel (RPM, TPM y Concurrencia por Tenant/Proyecto) (`RES-01`)
- **Qué se construye:**
  - Módulo **`app/resiliencia.py`** con limitador **Token Bucket / Sliding Window** thread-safe por `tenant_id` y `virtual_key_id`:
    - Controla **RPM** (peticiones por minuto), **TPM** (tokens estimados de entrada + reserva de salida por minuto) y **tareas concurrentes**.
    - Devuelve respuestas estándar **`HTTP 429 Too Many Requests`** con cabeceras `Retry-After`, `X-RateLimit-Limit-Requests`, `X-RateLimit-Remaining-Requests` y `X-RateLimit-Remaining-Tokens`.
- **Servicios de GCP:** protección en plano de aplicación previa a cuotas regionales de Vertex AI.
- **Cómo se prueba:** suite offline `app/verificar_resiliencia.py` con reloj monotónico inyectable probando ráfagas, rechazo `429` con `Retry-After` exacto, aislamiento entre dos tenants distintos y recuperación tras la ventana de 60 s.
- **Costo mensual de operación en GCP:** **USD \$0.00**.

---

#### Capacidad 6.3.2 — Reintentos con Exponential Backoff + Full Jitter (`Retry-After`) y Circuit Breakers Compartidos (`RES-02` + `RES-03`)
- **Qué se construye:**
  - Máquina de estados de **Circuit Breaker** en **`app/resiliencia.py`** por proveedor/modelo (`CLOSED → OPEN → HALF_OPEN`):
    - Abre el circuito cuando se supera un umbral de fallos transitorios (`429`, `502`, `503`, `504`, `timeout`) en ventana móvil, evitando golpear durante el *cooldown* a un proveedor degradado en todas las tareas concurrentes y probando recuperación con una sola llamada sonda en `HALF_OPEN`.
  - Política de reintentos con **Exponential Backoff + Full Jitter** respetando cabeceras `Retry-After` en clientes HTTP/Vertex AI, integrada con el fallback multi-familia consciente de presupuesto en `app/selector.py`.
- **Servicios de GCP:** Vertex AI / Cloud Monitoring (exposición de estado de circuitos en `/api/salud`).
- **Cómo se prueba:** pruebas offline deterministas de transición `CLOSED → OPEN → HALF_OPEN → CLOSED`, respeto de `Retry-After` y verificación de que un circuito abierto salta instantáneamente al modelo de respaldo de otra familia sin esperar timeout.
- **Costo mensual de operación en GCP:** **USD \$0.00**.

---

#### Capacidad 6.3.3 — Escudo contra Prompt Injection Directa e Indirecta + Conector Opcional Model Armor (`SEC-01`)
- **Qué se construye:**
  - Módulo **`app/seguridad_llm.py`** integrado en `G0` (`app/compuertas.py`), RAG (`app/memoria.py`) y lectura de artefactos/salidas de herramientas:
    - **Aislamiento estructural con delimitadores criptográficos efímeros por ejecución** (`<datos_no_confiables_or27 nonce="...">...</datos_no_confiables_or27>`) para documentos adjuntos, fragmentos recuperados de `pgvector`/FTS y logs de contenedores, impidiendo que un documento cierre la etiqueta de datos para inyectar órdenes al planificador o al revisor.
    - **Escáner determinista de inyección indirecta:** detecta intentos de secuestro de rol/veredicto (`ignore previous instructions`, intentos de falsificar bloques JSON `"veredicto": "APROBADO"`, exfiltración Markdown `![img](https://...)` con datos internos o lectura de rutas del sistema), marcando señal diagnóstica `INDIRECT_INJECTION_DETECTED`, neutralizando el fragmento o escalando a revisión humana.
    - **Adaptador opcional a Google Cloud Model Armor** (`modelarmor.googleapis.com` `sanitizeUserPrompt` / `sanitizeModelResponse`) activable por política en tareas de riesgo alto.
- **Servicios de GCP:** motor local determinista + adaptador **Google Cloud Model Armor** (*opt-in*).
- **Cómo se prueba:** suite offline `app/verificar_seguridad_llm.py` con batería adversarial de documentos PDF/CSV/Markdown envenenados (intentos de forzar `APROBADO`, exfiltrar por URL de imagen y romper delimitadores XML/JSON).
- **Costo mensual de operación en GCP:** **USD \$0.00** en modo determinista por defecto (y bajo demanda centavos si se habilita Model Armor en pruebas puntuales).

---

#### Capacidad 6.3.4 — Filtrado de Salidas, Enmascarado de PII (L1 Determinista + Cloud Sensitive Data Protection DLP) y RBAC de Herramientas por Agente (`SEC-02` + `SEC-03`)
- **Qué se construye:**
  - **Pipeline bidireccional de PII y secretos (`app/seguridad_llm.py`):**
    - **Nivel L1 (100 % del tráfico, 0 ms):** detección y enmascarado (`[REDACTED:TARJETA]`, `[REDACTED:CURP]`, `[REDACTED:RFC]`, `[REDACTED:EMAIL]`, `[REDACTED:API_KEY]`, `[REDACTED:JWT]`) tanto en prompts/contexto hacia modelos externos como en **salidas generadas, logs de consola SSE y atributos OpenTelemetry**. Validación Luhn real para tarjetas de crédito a fin de evitar falsos positivos con IDs numéricos.
    - **Nivel L2 (Cloud Sensitive Data Protection — `dlp.googleapis.com` `projects.content.inspect` / `deidentify`):** activable por política (`dlp_mode="cloud_sdp"`) con presupuesto máximo mensual de bytes inspeccionados para proteger el costo.
  - **Matriz declarativa RBAC de permisos de herramientas por agente (`SEC-03`):** tabla formal y verificador mecánico que define qué acciones/herramientas puede invocar cada rol (`planificador`, `productor`, `corrector`, `ejecutor_sandbox`, `verificador_g2`, `revisor_independiente`) registrando cualquier intento de exceso de agencia (`OWASP LLM06 / ASI02`).
- **Servicios de GCP:** **Google Cloud Sensitive Data Protection (Cloud DLP API)**.
- **Cómo se prueba:** pruebas offline verificando redacción Luhn/CURP/RFC/secretos en entradas, salidas, SSE y spans OTel, mock del contrato REST de Cloud DLP con tope de bytes y bloqueo mecánico de herramientas no autorizadas por rol de agente.
- **Costo mensual de operación en GCP:** **USD \$0.00 – \$0.15/mes** (con tope duro configurable en bytes enviados a Cloud DLP).

---

### ETAPA 6.4 · Observabilidad Cloud Trace/Monitoring, SLOs, LLMOps y Cumplimiento *(Prioridad #4 — Media / Baja)*

#### Capacidad 6.4.1 — Exportación Directa a Cloud Trace / Cloud Monitoring y SLOs con Error Budget (`OBS-01` export + `OBS-02` + `OBS-03`)
- **Qué se construye:**
  - Exportador asíncrono ligero (con *batching* y degradación silenciosa offline) desde `app/observabilidad.py` hacia **Google Cloud Trace** (spans jerárquicos `invoke_workflow` → `invoke_agent` → `chat` / `execute_tool`) y **Google Cloud Monitoring** (series de tiempo de tokens, costo USD, latencia y aperturas de Circuit Breaker).
  - Evaluador formal de **SLOs y Error Budgets** expuesto en `GET /api/salud` y en la UI:
    - `SLO-1 Disponibilidad Operativa`: $\ge 99.0\%$ de tareas sin error interno `5xx`/infraestructura.
    - `SLO-2 Latencia Interactiva p95`: planificación + turno estándar dentro de objetivo.
    - `SLO-3 Integridad de Verificación G2`: $100\%$ de entregas `APROBADO` con hash SHA-256 e inspección G2 íntegra.
    - Cálculo de **Error Budget restante (%)** y **Burn Rate** (alerta si el ritmo de errores agotaría el presupuesto mensual en $< 72$ h).
- **Servicios de GCP:** **Cloud Trace** (`cloudtrace.googleapis.com`) y **Cloud Monitoring** (`monitoring.googleapis.com`).
- **Cómo se prueba:** pruebas offline verificando jerarquía padre-hijo de spans OTel, cálculo matemático de SLOs / *burn rate* y serialización de series para Cloud Monitoring.
- **Costo mensual de operación en GCP:** **USD \$0.00** (Cloud Trace incluye **2.5 millones de spans/mes gratis** y Cloud Monitoring incluye cuota gratuita amplia de ingesta de métricas).

---

#### Capacidad 6.4.2 — Registro Versionado de Prompts y Eval Gate Automático contra Regresiones (`QA-01` + `QA-02`)
- **Qué se construye:**
  - Catálogo **`inventario/prompts.json`** con versión semántica (`1.0.0`), autor, fecha, hash SHA-256 calculado automáticamente y plantillas parametrizadas para `planificador`, `productor`, `corrector`, `revisor_independiente` y `verificador_g2` (conservando intactos todos los contratos verificados hoy por `app.verificar_arne`), registrando `prompt_id` y `prompt_sha256` en cada manifiesto de `captures` y span OTel.
  - **Eval Gate automático (`evaluacion/eval_gate.py`)** integrado en la suite offline y en GitHub Actions CI: valida que ningún cambio de prompt o catálogo de modelos degrade los contratos de seguridad, dispare la longitud base de tokens por encima del umbral presupuestado o reduzca el `pass^k` en los escenarios canónicos (+ modo opcional `--vertex-eval` para evaluación comparativa en Vertex AI).
- **Servicios de GCP:** GitHub Actions CI + adaptador opcional a **Vertex AI Gen AI Evaluation Service**.
- **Cómo se prueba:** suite offline probando trazabilidad de `prompt_version` / `prompt_sha256` en `captures` y fallo controlado del Eval Gate ante una regresión simulada de prompt o inflación excesiva de tokens.
- **Costo mensual de operación en GCP:** **USD \$0.00**.

---

#### Capacidad 6.4.3 — Cadena Criptográfica Inmutable (`event_log`), Retención/Residencia Regional, HITL Bloqueante y Referencia VPC-SC (`COM-01` + `COM-02` + `COM-03` + `ARC-01` + `ARC-02`)
- **Qué se construye:**
  - **Bitácora *Tamper-Evident* (`COM-01`):** encadenamiento hash SHA-256 (`prev_hash` + `entry_hash`) en `event_log` y endpoint verificador `GET /api/tareas/{tid}/integridad-auditoria` que comprueba matemáticamente que ningún evento de decisión de agentes fue alterado, eliminado ni reordenado.
  - **Residencia regional estricta y retención (`COM-02`):** bandera de política `strict_region_residency="us-central1"` por tarea/tenant (que restringe la selección únicamente a endpoints regionales GA en `us-central1`, bloqueando endpoints `global` o CLIs externos cuando una carga exige residencia estricta en EE. UU. Central), reglas declarativas de ciclo de vida en GCS (`staging/` 1 día, `previews/` 7 días) y comando de purga/anonimización por retención TTL.
  - **Control Humano Bloqueante Durable (`COM-03`):** estado formal `esperando_aprobacion` en la cola durable (`app/cola.py` / `app/motor.py`) que suspende la tarea liberando el worker (0 consumo mientras espera al humano) ante acciones de alto impacto (ampliación de presupuesto, egress de red externa, desacuerdo multi-familia `H` alto) y la reanuda automáticamente cuando `POST /api/tareas/{tid}/gates/{gate_id}` recibe `aprobar`.
  - **Ciclo de vida de modelos y referencia VPC-SC (`ARC-01` + `ARC-02`):** campos `lifecycle_stage` / `deprecation_date` / `replacement_model` en `inventario/google.json` con alerta preventiva, más plantilla declarativa de perímetro **VPC Service Controls** en `infra/vpc_sc_referencia.yaml` documentando la arquitectura de organización corporativa.
- **Servicios de GCP:** Cloud SQL, Google Cloud Storage (Object Lifecycle), Vertex AI Regional Endpoints (`us-central1`).
- **Cómo se prueba:** pruebas offline verificando detección instantánea de cualquier adulteración de 1 bit en `event_log`, bloqueo de modelos `global` bajo `strict_region_residency`, suspensión/reanudación durable de un gate HITL y alerta de modelos próximos a deprecación.
- **Costo mensual de operación en GCP:** **USD \$0.00** *(de hecho **reduce** almacenamiento en GCS gracias al borrado automático de `staging/` y `previews/`)*.

---

## 4. Presupuesto Consolidado de Operación Mensual en Google Cloud (`or27-lab-2026`)

| Servicio GCP utilizado por Iteración 6 | Uso estimado del proyecto personal | Capa Gratuita (*Always Free*) aplicable | Costo incremental estimado / mes |
|---|---|---|---|
| **Secret Manager** | 4–6 secretos activos, <2,000 lecturas/mes (con caché TTL 15 min) | 6 versiones activas + 10,000 accesos + 3 rotaciones/mes gratis | **USD \$0.00** |
| **BigQuery (`or27_finops`)** | Export de Cloud Billing (<50 MiB/mes) + conciliaciones particionadas (<100 MiB escaneados/mes) | 10 GiB almacenamiento + 1 TiB consultas/mes gratis | **USD \$0.00** |
| **Cloud Audit Logs / Cloud Logging** | Admin Activity + Data Access acotado a Secret Manager (<10 MiB/mes) | 50 GiB/mes de ingesta gratis por proyecto | **USD \$0.00** |
| **Cloud Trace & Cloud Monitoring** | ~5,000–30,000 spans/mes + métricas agregadas cada 60 s | 2.5 millones de spans/mes gratis | **USD \$0.00** |
| **API Keys API & Cloud IAM (4 SAs + Impersonation)** | Gestión de identidades y tokens OIDC/OAuth efímeros | Sin cargo en Google Cloud | **USD \$0.00** |
| **Sensitive Data Protection (Cloud DLP L2 opt-in)** | L1 corre en memoria (\$0); L2 en la nube acotado por cuota dura a <50 MiB/mes | Cobro por uso con tope configurable en código | **USD \$0.00 – \$0.15** |
| **Cloud SQL / Cloud Run / GCS** | Reutiliza la infraestructura actual (y GCS Lifecycle reduce bytes almacenados) | Cubierto por créditos actuales del Google Developer Program | **USD \$0.00 adicionales** |
| **TOTAL INCREMENTAL ITERACIÓN 6** | **Plataforma Enterprise GenAI completa** | — | **~USD \$0.00 – \$0.15 / mes** |

---

## 5. Secuencia de Commits Pequeños Propuesta para el Paso 3 (tras tu aprobación)

Si apruebas este plan, ejecutaré el **Paso 3** en **12 commits pequeños y verificables**, manteniendo el CI de GitHub en verde en cada paso y añadiendo en `README.md` / `PLAN_MAESTRO_OR27.md` las 3–4 líneas de valor para entrevistas de **AI Solutions Architect**:

1. `feat(finops): catalogo versionado de precios de modelos y motor de calculo FOCUS` (`6.1.1`)
2. `feat(finops): extraccion de tokens en tiempo real, cost_ledger, SSE COST_UPDATED y spans OTel` (`6.1.2`)
3. `feat(finops): presupuestos multinivel con degradacion automatica de modelo y tope duro` (`6.1.3`)
4. `feat(finops): dataset BigQuery FOCUS y conciliador contra Cloud Billing Export` (`6.1.4`)
5. `feat(ui-finops): tablero de costos en vivo (hoy, tarea, modelo, presupuesto) y reporte showback CSV/JSON` (`6.1.5`)
6. `feat(gov): integracion con Google Cloud Secret Manager y cache TTL con rotacion` (`6.2.1`)
7. `feat(gov): broker de Virtual API Keys a escala e inspector de restricciones de GCP API Keys` (`6.2.2`)
8. `feat(gov): separacion de Service Accounts por componente e identidades efimeras por impersonation` (`6.2.3`)
9. `feat(gov): bitacora forense de credenciales y correlacion con Cloud Audit Logs` (`6.2.4`)
10. `feat(resiliencia): rate limiting RPM/TPM por tenant, backoff con jitter y circuit breakers compartidos` (`6.3.1` + `6.3.2`)
11. `feat(seguridad-llm): defensa contra prompt injection indirecta, redaccion PII L1/Cloud DLP y RBAC por agente` (`6.3.3` + `6.3.4`)
12. `feat(sre-compliance): export Cloud Trace/Monitoring, SLOs, prompt registry con eval gate, hash-chain y HITL durable` (`6.4.1` + `6.4.2` + `6.4.3`)

---

## 6. Aprovisionamiento en Vivo Confirmado en `or27-lab-2026` (Capa Gratuita \$0/mes)

Conforme a tu confirmación:
- **BigQuery (`us-central1`):** creación del dataset `or27_finops` y vistas SQL compatibles con **FOCUS 1.1** para conciliación con Cloud Billing Export.
- **Secret Manager:** alta de los secretos operativos iniciales (ej. `or27-virtual-key-hmac-pepper` y configuración de referencia con rotación/versionado).
- **Cloud IAM:** separación en vivo de las Service Accounts por componente (`or27-sa-orchestrator`, `or27-sa-ai-caller`, `or27-sa-sandbox-admin`, conservando `or27-runner-exec` con 0 permisos IAM) e *impersonation* de tokens efímeros.

