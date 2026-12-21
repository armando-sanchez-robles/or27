# Investigación de Arquitectura Enterprise para Plataformas de IA Generativa y Agentes en Producción (Google Cloud)

**Fecha de corte:** 2026-12-21  
**Proyecto auditado:** OR27 v4.2 (`or27-lab-2026`, `us-central1`)  
**Objetivo del documento:** Contrastar rigurosamente lo que los comités de arquitectura de grandes empresas (banca, retail global, salud, telecomunicaciones y SaaS enterprise) exigen a un **AI Solutions Architect** para operar una plataforma multiagente en producción sobre Google Cloud frente a lo que **OR27 tiene implementado hoy en su código**, identificando cada brecha sin maquillaje.

---

## 1. Marcos de Referencia y Fuentes Autorizadas Consultadas

1. **Google Cloud Architecture Framework (AI & ML / Cost Optimization / Security Pillars) & Vertex AI Production Guides**  
   - *Google Cloud Architecture Framework — AI and ML perspective & Cost Optimization*: diseño de cargas en Vertex AI, separación de planos de control/datos, cuotas regionales, Context Caching, Provisioned Throughput vs. Pay-as-You-Go y exportación de facturación.  
     Ref: https://cloud.google.com/architecture/framework  
   - *Vertex AI Generative AI Pricing & Partner Models (Gemini & Anthropic Claude)*: estructura de cobro por millón de tokens de entrada, salida, razonamiento, escritura/lectura de caché de contexto, recargo regional vs. endpoint `global` y Batch API (-50 %).  
     Ref: https://cloud.google.com/vertex-ai/generative-ai/pricing  
   - *Google Secure AI Framework (SAIF) & Google Cloud Model Armor*: defensa en profundidad para sistemas de IA, inspección runtime contra *prompt injection* directa/indirecta, detección de URLs maliciosas e integración con *Sensitive Data Protection (Cloud DLP)*.  
     Ref: https://cloud.google.com/security/ai  y  https://cloud.google.com/security-command-center/docs/model-armor-overview  
   - *Google Cloud API Keys API v2, Secret Manager & Cloud Audit Logs*: rotación automática de secretos, restricciones de API e IP/Referrer en API Keys, e inventario forense en *Admin Activity* y *Data Access Audit Logs*.  
     Ref: https://cloud.google.com/docs/authentication/api-keys-best-practices  y  https://cloud.google.com/secret-manager/docs/best-practices

2. **FinOps Foundation — "FinOps for AI" & Especificación FOCUS (v1.1+)**  
   - *FinOps for AI Overview & Unit Economics*: transición del cómputo determinista (vCPU/hora) al consumo volátil por tokens y bucles agénticos; atribución multi-nivel (*por llamada → agente → tarea → equipo/centro de costos*); madurez *Crawl → Walk → Run* (*Showback* antes de *Chargeback*); y **economía unitaria** (*Costo por Tarea Aprobada* frente a desperdicio por reintentos/alucinaciones).  
     Ref: https://www.finops.org/wg/finops-for-ai/  
   - *FOCUS (FinOps Open Cost and Usage Specification)*: normalización de facturación multi-proveedor (`BilledCost`, `EffectiveCost`, `ListCost`, `ConsumedQuantity`, `ConsumedUnit`) para conciliar estimaciones en tiempo real de tokens frente a la factura oficial exportada a BigQuery, incluyendo modelos bajo suscripción o créditos promocionales (*shadow/amortized list cost*).  
     Ref: https://focus.finops.org/

3. **OWASP GenAI Security Project — Top 10 for LLM Applications (2025) & Top 10 for Agentic Applications**  
   - *OWASP Top 10 for LLM Applications 2025*: `LLM01:2025 Prompt Injection`, `LLM02 Sensitive Information Disclosure`, `LLM03 Supply Chain`, `LLM05 Improper Output Handling`, `LLM06 Excessive Agency`, `LLM07 System Prompt Leakage`, `LLM08 Vector and Embedding Weaknesses`, `LLM09 Misinformation`, `LLM10 Unbounded Consumption` (ataques de agotamiento económico / DoW — *Denial of Wallet*).  
     Ref: https://genai.owasp.org/llm-top-10/  
   - *OWASP Top 10 for Agentic Applications (ASI01–ASI10)*: `ASI01 Agent Goal Hijack`, `ASI02 Tool Misuse`, `ASI03 Identity & Privilege Abuse`, `ASI05 Unexpected Code Execution`, `ASI06 Memory & Context Poisoning`, `ASI07 Insecure Inter-Agent Communication`, `ASI08 Cascading Failures`, `ASI10 Rogue Agents`.  
     Ref: https://genai.owasp.org/

4. **NIST AI Risk Management Framework (AI RMF 1.0) & NIST AI 600-1 (Generative AI Profile, jul. 2024)**  
   - Funciones continuas **Govern, Map, Measure, Manage** aplicadas a los 12 riesgos específicos de GenAI (confabulación, integridad de la información, privacidad/PII, seguridad de la cadena de valor, trazabilidad y supervisión humana en acciones de alto impacto).  
     Ref: https://www.nist.gov/itl/ai-risk-management-framework  y  https://doi.org/10.6028/NIST.AI.600-1

5. **OpenTelemetry GenAI Semantic Conventions (`semconv` `gen_ai.*`)**  
   - Convenciones estándar para spans (`{gen_ai.operation.name} {gen_ai.request.model}`, operaciones `chat`, `embeddings`, `execute_tool`, `invoke_agent`), atributos de tokens (`gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens`, `gen_ai.usage.reasoning.output_tokens`), privacidad por defecto (prompts/salidas *opt-in*) e histogramas de métricas (`gen_ai.client.token.usage`, `gen_ai.client.operation.duration`).  
     Ref: https://opentelemetry.io/docs/specs/semconv/gen-ai/

6. ** Marcos Complementarios de Producción Enterprise**  
   - **ISO/IEC 42001:2023** (*AI Management System — AIMS*): controles auditables de ciclo de vida, registro de cambios en prompts/modelos y retención documental.  
   - **Google SRE Workbook (SLOs & Error Budgets)**: definición de SLIs/SLOs de latencia, disponibilidad y calidad con alertas por *burn rate* de presupuesto de error.  
     Ref: https://sre.google/workbook/implementing-slos/

---

## 2. Diagnóstico Ejecutivo: Por Qué las Grandes Empresas Rechazan Arquitecturas sin Estos 3 Pilares

Cuando un candidato presenta una plataforma multiagente funcional, el entrevistador de **AI Solutions Architect** asume que la orquestación funciona y pasa de inmediato a evaluar **riesgo operativo Día 2**:

1. **FinOps y control activo del gasto (*Denial of Wallet*, `OWASP LLM10`):** en una arquitectura multiagente con rondas de autocorrección y revisión cruzada, una sola tarea mal acotada multiplica por 6×–15× el consumo de tokens respecto a un chatbot simple. Las empresas exigen **cálculo determinista del costo en cada span**, **catálogos de precios versionados fuera del código**, **degradación automática de modelo** (*model routing* de Opus/Pro a Flash/Haiku al acercarse al límite) y **conciliación contable contra BigQuery Cloud Billing Export**.
2. **Observabilidad del costo de tokens en tiempo real (`OTel GenAI` + `FinOps for AI`):** esperar las 4–24 horas de latencia del *Cloud Billing Export* es inaceptable para frenar un bucle agéntico en vivo. El plano de ejecución debe extraer `input_tokens`, `output_tokens`, `cache_read_tokens` y `reasoning_tokens` en caliente, calcular el costo al vuelo (tanto costo facturado real como *shadow/list cost* cuando se opera sobre cuotas fijas o créditos), emitirlo por streaming SSE y exportarlo en cada span OTel.
3. **Gobierno de credenciales y API Keys a escala (`Secret Manager` + `AI Gateway` + `IAM`):** una empresa con 40 equipos internos jamás reparte llaves crudas de Vertex AI o Anthropic ni almacena llaves JSON de Service Accounts de larga vida con permisos amplios. Exige **Secret Manager** con rotación, **1 Service Account por microcomponente**, **API Keys de GCP restringidas por API e IP**, un **AI Gateway con llaves virtuales por proyecto/equipo** (almacenadas por hash HMAC, con cuota RPM/TPM y presupuesto propio) y trazabilidad completa en **Cloud Audit Logs**.

---

## 3. Matriz Maestra de Capacidades Enterprise vs. Estado Real de OR27 Hoy

> **Criterio de auditoría:** cada estado (`Sí`, `Parcial`, `No`) fue verificado directamente sobre el código fuente actual de OR27 (`app/*.py`, `app/almacen/schema_postgres.sql`, `runner/polyglot/*`, `.github/workflows/*`).

### Categoría 1 · FinOps e Inteligencia de Costos para IA

| ID | Capacidad Enterprise | Por qué la exigen las empresas grandes | Servicio(s) de Google Cloud que la resuelven | ¿Qué tiene OR27 hoy? | Evidencia técnica en OR27 hoy | Prioridad |
|---|---|---|---|---|---|---|
| **FIN-01** | **Cálculo de costo en tiempo real por llamada, paso/agente, tarea, modelo y proyecto/tenant** (tokens de entrada, salida, lectura/escritura de caché, razonamiento y medios) | Permite conocer la **economía unitaria** (*costo por tarea aprobada* vs. desperdicio en reintentos) y frenar fugas financieras al instante (*FinOps for AI*, `OWASP LLM10`). | **Vertex AI `usage_metadata`** + motor local/Cloud Run de tarificación + **Cloud SQL (`cost_ledger`)** + **Cloud Monitoring** | **Parcial** | `orquestador.events` guarda `cost DOUBLE PRECISION`, pero solo `claude` CLI reporta `total_cost_usd` (`app/proveedores.py:443`). El adaptador `agy` devuelve `costo = None` (`proveedores.py:418`), `multimodal_gcp.py` no lee `usage_metadata`, no existen columnas `input_tokens` / `output_tokens` / `cached_tokens`, no hay `tenant_id`/`cost_center` y el evento `COST_UPDATED` está declarado en `eventos.py:28` pero **nunca se emite**. | **Alta** |
| **FIN-02** | **Catálogo versionado de precios de modelos y recursos** (con fecha de vigencia, URL oficial, niveles de contexto largo y modo *shadow cost* vs. facturado) | Los precios de Gemini y Claude cambian varias veces al año y varían por tamaño de contexto (`<=200k` vs. `>200k`), caché (90 % dto.) y endpoint (`global` vs. regional +10 %). Hardcodear precios invalida auditorías históricas. | **Cloud Billing Catalog API** / archivo declarativo versionado en Git + **GCS / BigQuery** | **No** | No existe archivo de precios de modelos en `inventario/`. Solo hay una constante histórica aislada de ACI en `azure_provision.py:164` (`0.05926`). | **Alta** |
| **FIN-03** | **Presupuestos multinivel con alertas tempranas, degradación automática de modelo (*soft cap*) y corte duro (*hard cap*)** | Cloud Billing Budgets alerta por correo/PubSub con retraso; no corta llamadas síncronas por sí solo. El orquestador debe degradar de modelos frontera (Opus/Pro) a económicos (Flash/Haiku) al 75–80 % y cortar al 100 %. | **Cloud Billing Budgets API + Pub/Sub** (macro) + **Policy Enforcer síncrono en el Orquestador / AI Gateway** (micro en tiempo real) | **Parcial** | Existen 2 presupuestos macro en GCP (`1,800 MXN` créditos y `20 MXN` tarjeta neta) y `PresupuestoTarea.max_costo_usd = 2.50` en `autonomia.py:18`. Sin embargo, como `costo` es `None` en `agy`/Vertex, `costo_acum` en `motor.py:480` vale `0.0` casi siempre; además no existe presupuesto diario/mensual por proyecto/usuario ni degradación automática a un modelo más barato. | **Alta** |
| **FIN-04** | **Exportación de Cloud Billing a BigQuery (esquema estándar/detallado y FOCUS) y conciliación contra el costo estimado** | Finanzas exige conciliar la telemetría estimada de la app contra la factura real de Google Cloud (descontando créditos promocionales, CUDs, caché e impuestos). | **Cloud Billing Export to BigQuery** + vistas **FOCUS 1.1** + job de conciliación SQL/Python | **No** | OR27 no tiene dataset de BigQuery configurado ni conector de conciliación entre `orquestador.events` y los SKUs facturados de Cloud Billing. | **Alta** |
| **FIN-05** | **Tablero FinOps en vivo y reporte de Showback / Chargeback exportable** | Los líderes de plataforma necesitan ver gasto de hoy, acumulado mensual, desglose por modelo/familia/agente/proyecto, presupuesto restante y exportar cargos por centro de costos (*FinOps Crawl → Walk → Run*). | **Looker Studio / BigQuery** (enterprise) o **Vista FinOps integrada en UI + API CSV/JSON FOCUS** (bajo costo) | **No** | La UI (`index.html` / `ui.js`) solo muestra un texto estático de protección de presupuesto y el costo puntual de llamadas individuales en el acordeón de eventos; no existe tablero agregado ni reporte de *showback/chargeback*. | **Alta** |

---

### Categoría 2 · Gobierno de Credenciales, Identidades y API Keys a Escala

| ID | Capacidad Enterprise | Por qué la exigen las empresas grandes | Servicio(s) de Google Cloud que la resuelven | ¿Qué tiene OR27 hoy? | Evidencia técnica en OR27 hoy | Prioridad |
|---|---|---|---|---|---|---|
| **GOV-01** | **Bóveda centralizada en Secret Manager** (cero secretos en código, disco compartido o variables de entorno sueltas; caché en memoria con TTL y fijación de versión) | Evita exfiltración de llaves en laptops, repositorios o volcados de entorno (`OWASP LLM02`, `NIST Govern`). | **Google Cloud Secret Manager** (`secretmanager.googleapis.com`) | **Parcial** | OR27 nunca guarda secretos en el repo ni en OneDrive y purga variables `GOOGLE_*`/`PG*`/`AZURE_*` antes de invocar modelos (`seguridad_azure.py:112`), pero almacena las credenciales en archivos locales cifrados con Windows DPAPI (`%LOCALAPPDATA%\OR27\seguridad\*.dpapi`) en vez de **Secret Manager** en GCP. | **Alta** |
| **GOV-02** | **Gobierno de API Keys a escala (salientes de GCP restringidas + llaves virtuales entrantes tipo AI Gateway con rotación y revocación)** | 1) Toda API Key de GCP sin restricción de API + IP es un hallazgo crítico de auditoría.<br>2) A escala interna, los equipos consumen la plataforma mediante *Virtual API Keys* con hash HMAC, expiración, ventana de rotación dual, lista blanca de modelos y presupuesto propio. | **Google Cloud API Keys API v2** (`apikeys.googleapis.com`) + **Apigee X AI Gateway** (enterprise) o **Broker de Virtual Keys en Cloud Run/FastAPI + Cloud SQL + Secret Manager** (bajo costo) | **No** | No existe módulo de inspección/restricción de GCP API Keys ni emisión/rotación/revocación de *Virtual API Keys* por consumidor/proyecto; la UI local solo usa una cookie efímera anti-CSRF (`or27_csrf`) para un único usuario local. | **Alta** |
| **GOV-03** | **Una Service Account por componente con mínimo privilegio e identidades efímeras (WIF / Impersonation sin llaves JSON largas)** | Limita el radio de explosión (*blast radius*) si un componente es comprometido (`OWASP ASI03`). | **Cloud IAM Service Accounts** + **IAM Service Account Credentials API (`generateAccessToken` / `generateIdToken`)** + **Workload Identity Federation (OIDC)** | **Parcial** | Excelente separación entre `or27-runner-exec` (**0 permisos IAM**) y el plano de control, más WIF OIDC ya preparado en `.github/workflows/runners-cd.yml`. Brecha: `or27-control-broker` concentra en **una sola SA** permisos de Cloud SQL, Storage Admin, Cloud Run Admin y Vertex AI, y usa una llave JSON local protegida por DPAPI en lugar de roles separados por componente / *impersonation* de corta vida. | **Alta** |
| **GOV-04** | **Auditoría forense de credenciales (quién usó, rotó o rechazó qué clave y cuándo)** | Requisito obligatorio en SOC 2, PCI-DSS, ISO 27001/42001 para investigar incidentes y accesos anómalos. | **Cloud Audit Logs** (*Admin Activity* + *Data Access Logs* para Secret Manager / IAM / Vertex AI) + bitácora de uso de Virtual Keys | **Parcial** | GCP registra *Admin Activity* por defecto en `or27-lab-2026`, pero OR27 no habilita ni consulta *Data Access Logs* acotados de Secret Manager ni mantiene una bitácora auditable de uso/rotación de llaves por consumidor. | **Alta** |

---

### Categoría 3 · Límites de Tráfico, Cuotas y Resiliencia Operativa

| ID | Capacidad Enterprise | Por qué la exigen las empresas grandes | Servicio(s) de Google Cloud que la resuelven | ¿Qué tiene OR27 hoy? | Evidencia técnica en OR27 hoy | Prioridad |
|---|---|---|---|---|---|---|
| **RES-01** | **Rate Limiting y cuotas multinivel (RPM, TPM y concurrencia por usuario, proyecto o llave virtual)** | Evita que un cliente ruidoso o un script desbocado agote la cuota regional de Vertex AI (`429 RESOURCE_EXHAUSTED`) afectando a otros equipos (`OWASP LLM10`). | **Cloud Armor / Apigee Quotas** (enterprise) + **Vertex AI Quota Overrides** + **Limitador Sliding-Window / Token-Bucket en el Orquestador** | **Parcial** | Existe límite global de concurrencia (`BoundedSemaphore(4)` en `gcp_ejecucion.py:20` y `workers=2` en `cola.py`), más cuotas de tamaño de archivos (`artefactos.py:30`). **No** existe rate limiting HTTP/API por RPM ni cuota de Tokens Por Minuto (TPM) por usuario/proyecto/llave. | **Alta** |
| **RES-02** | **Reintentos con *exponential backoff + full jitter* respetando `Retry-After` y Circuit Breakers por proveedor/modelo** | En picos de tráfico en Vertex AI o Anthropic, reintentar sin *jitter* causa *thundering herd*; seguir llamando a un proveedor caído degrada la latencia p99 de toda la plataforma (`OWASP ASI08`). | ** Diseño resiliente en cliente Vertex AI / Orquestador** + estado compartido en **Cloud SQL / memoria** + alertas en **Cloud Monitoring** | **Parcial** | `cola.py` tiene reintentos con *backoff* para jobs de fondo y `azure_recursos.py` respeta `Retry-After`, pero `Selector.pedir` (`selector.py:156`) marca un CLI como inactivo solo dentro de la tarea actual al primer fallo de cuota, **sin** *exponential backoff + jitter* en llamadas a Vertex/CLIs y **sin** un **Circuit Breaker** (`CLOSED/OPEN/HALF_OPEN`) compartido entre tareas. | **Alta** |
| **RES-03** | **Fallback inteligente entre modelos/familias y timeouts granulares por etapa** | Garantiza continuidad de negocio cuando un modelo sufre caída regional, sin violar las reglas de independencia de revisión ni políticas de costo. | **Vertex AI Global Endpoint** + **Selector Multi-Familia de OR27** | **Sí** | Implementado con alta madurez en `app/selector.py` y `app/proveedores.py`: timeouts por perfil/complejidad, terminación limpia del árbol de procesos (`matar_arbol_proceso`), fallback automático entre 23 perfiles activos (Gemini 4 y Claude 5.5) preservando independencia de familia entre productor y revisor. Solo falta integrar conciencia de costo/presupuesto en el fallback. | **Media** |

---

### Categoría 4 · Seguridad de LLM y Sistemas Agénticos (`OWASP LLM 2025` + `Agentic Top 10`)

| ID | Capacidad Enterprise | Por qué la exigen las empresas grandes | Servicio(s) de Google Cloud que la resuelven | ¿Qué tiene OR27 hoy? | Evidencia técnica en OR27 hoy | Prioridad |
|---|---|---|---|---|---|---|
| **SEC-01** | **Defensa contra Prompt Injection directa e indirecta (documentos adjuntos, RAG, salidas de código/herramientas)** | El vector #1 (`OWASP LLM01:2025`, `ASI01`, `ASI06`): un PDF, Excel o repositorio analizado por un agente puede contener instrucciones ocultas para secuestrar el objetivo o forzar un veredicto `APROBADO`. | **Google Cloud Model Armor** (inspección de prompts y documentos) + aislamiento estructural de plano de datos y compuertas deterministas | **Parcial** | OR27 separa instrucciones y datos en `turnos.py:10`, sanitiza `revision.md` contra *reward hacking* (`verificacion.py`), asigna privilegios `G1` **antes** de leer datos externos (`compuertas.py:181`) y prueba inyección en memoria (`verificar_memoria.py:test_m6`). Brecha: falta un detector dedicado de *prompt injection* indirecta sobre adjuntos/salidas de herramientas, envoltorios con delimitadores criptográficos por sesión y conector opcional a **Model Armor**. | **Alta** |
| **SEC-02** | **Detección, clasificación y enmascarado de PII / secretos a la entrada, en logs y en el filtrado de salidas** | Impide que el modelo filtre tarjetas bancarias, CURP/RFC/SSN, correos o llaves internas en entregables, trazas OTel o registros (`OWASP LLM02`, `LLM05`). | **Google Cloud Sensitive Data Protection (Cloud DLP API `content.inspect` / `content.deidentify`)** + filtro determinista L1 de baja latencia | **Parcial** | `compuertas.py` (`evaluar_g0`) detecta 5 patrones de secretos (bloqueando el prompt) y 2 de PII (`email`, `curp_mx`, desactivando `argv` en CLIs). **No** enmascara/redacta PII, **no** inspecciona las salidas generadas por los modelos ni los chunks de consola/OTel, y **no** integra **Cloud Sensitive Data Protection (DLP)**. | **Alta** |
| **SEC-03** | **Permisos estrictos de herramientas y capacidades por rol de agente (*Least Agency*)** | Mitiga `OWASP LLM06 (Excessive Agency)` y `ASI02 (Tool Misuse)`: un agente planificador o revisor nunca debe poder escribir archivos ni abrir red. | **Cloud IAM** + **Cloud Run Sandbox (`UID 65534`, sin IAM)** + matriz declarativa RBAC por rol de agente | **Sí (mejorable a matriz explícita)** | Todos los CLIs de modelos corren con herramientas locales deshabilitadas (*zero-tool canary* en `inventario/comprobar.py`), `CATALOGO_COMANDOS` en `compuertas.py` es cerrado y los contenedores corren como `UID 65534` sin IAM. Falta exponer una **matriz RBAC auditable por rol de agente** (`planificador`, `productor`, `ejecutor`, `verificador`, `revisor`) con eventos de denegación explícitos. | **Media** |

---

### Categoría 5 · Observabilidad Enterprise (`OpenTelemetry GenAI` + `Cloud Monitoring` + `SLOs`)

| ID | Capacidad Enterprise | Por qué la exigen las empresas grandes | Servicio(s) de Google Cloud que la resuelven | ¿Qué tiene OR27 hoy? | Evidencia técnica en OR27 hoy | Prioridad |
|---|---|---|---|---|---|---|
| **OBS-01** | **Trazas OpenTelemetry GenAI de punta a punta con tokens, latencia, agente, herramienta y costo en cada span** | Estándar de la industria para depurar cuellos de botella y auditar costos en cadenas multiagente heterogéneas sin *vendor lock-in*. | **Google Cloud Trace** (`cloudtrace.googleapis.com`) + **OTel GenAI Semantic Conventions (`gen_ai.*`)** | **Parcial** | `app/observabilidad.py` genera OTLP/JSON en `/api/tareas/{tid}/otel`, pero usa `gen_ai.system` (convención antigua en vez de `gen_ai.provider.name`), **carece de tokens (`gen_ai.usage.input_tokens`, `output_tokens`, `cache_read.input_tokens`) y de costo en los spans**, no modela spans `invoke_agent` / `execute_tool` jerárquicos y aún no exporta directo a **Cloud Trace**. | **Alta** |
| **OBS-02** | **Métricas estandarizadas y alertas proactivas en Cloud Monitoring** | Permite alertar a SRE/FinOps cuando sube la tasa de errores `429/5xx`, se abre un Circuit Breaker o se dispara el gasto por minuto. | **Google Cloud Monitoring** (`monitoring.googleapis.com` Custom/OTel Metrics + Alerting Policies) | **No** | `/api/salud` calcula p50/p95 y tasas en pull JSON local, pero OR27 no emite histogramas OTel (`gen_ai.client.token.usage`, `gen_ai.client.operation.duration`) ni series de tiempo/alertas hacia **Cloud Monitoring**. | **Media** |
| **OBS-03** | **SLOs formales de latencia, disponibilidad, calidad y *Error Budget Burn Rate*** | Define objetivamente cuándo la plataforma está saludable y cuándo congelar cambios de modelos/prompts para proteger la confiabilidad (*Google SRE*). | **Cloud Monitoring Service Monitoring (SLOs)** + motor determinista de SLI/Error Budget en `/api/salud` | **No** | `/api/salud` reporta métricas descriptivas (tasa de aprobación, p50/p95), pero no evalúa objetivos SLO formales (ej. disponibilidad $\ge 99.5\%$, latencia p95 por etapa, 0 violaciones G2) ni calcula el consumo del *Error Budget*. | **Media** |

---

### Categoría 6 · Calidad, Ingeniería de Prompts y Evaluación Continua (`LLMOps`)

| ID | Capacidad Enterprise | Por qué la exigen las empresas grandes | Servicio(s) de Google Cloud que la resuelven | ¿Qué tiene OR27 hoy? | Evidencia técnica en OR27 hoy | Prioridad |
|---|---|---|---|---|---|---|
| **QA-01** | **Versionado declarativo de prompts con hash inmutable y trazabilidad por ejecución** | Un cambio de dos líneas en un prompt de sistema altera costos, formato y seguridad en producción (`ISO/IEC 42001`, `NIST Map`). Debe saberse qué versión exacta de prompt produjo cada entregable. | **Git + Registro declarativo versionado (`inventario/prompts.json`)** + metadatos en **Cloud SQL / Vertex AI Experiments** | **No** | Los prompts de planificación, producción, revisión y verificación están incrustados como cadenas literales en `app/motor.py` y `app/verificacion.py` sin identificador semántico de versión en `captures.manifest`. | **Media** |
| **QA-02** | **Evaluaciones automáticas (*Eval Gate*) y detección de regresiones de calidad/costo antes de promover cambios de prompt o modelo** | Evita degradaciones silenciosas al actualizar de versión un modelo o editar un prompt (`NIST AI 600-1 Measure`). | **GitHub Actions CI** + suite determinista `pass^k` / MAST + **Vertex AI Gen AI Evaluation Service** (opcional bajo demanda) | **Parcial** | OR27 cuenta con `evaluacion/confiabilidad_mast.py` (`pass@k`, `pass^k`, taxonomía MAST) y 19 suites en CI. Falta un **gate automático de regresión de prompts/precios** que compare calidad, tokens y costo estimado contra una línea base (*golden dataset*) al cambiar `inventario/prompts.json` o `inventario/google.json`. | **Media** |

---

### Categoría 7 · Cumplimiento, Auditoría, Retención y Supervisión Humana (`Governance & Compliance`)

| ID | Capacidad Enterprise | Por qué la exigen las empresas grandes | Servicio(s) de Google Cloud que la resuelven | ¿Qué tiene OR27 hoy? | Evidencia técnica en OR27 hoy | Prioridad |
|---|---|---|---|---|---|---|
| **COM-01** | **Bitácora inmutable y verificable criptográficamente (*tamper-evident*) de decisiones de agentes** | En auditorías regulatorias no basta con decir "nadie borró filas"; se exige encadenamiento criptográfico (`prev_hash → hash`) y retención WORM para demostrar que ningún log fue alterado. | **Cloud SQL PostgreSQL** (permisos `INSERT, SELECT`) + cadena SHA-256 por evento + **GCS Bucket Retention Policy / Object Versioning** | **Parcial** | Muy buena base: `orquestador.event_log` revoca `UPDATE` y `DELETE` al rol de runtime (`schema_postgres.sql:231`) y `verificar_cierre_final` contrasta hashes de archivos. Falta **encadenamiento criptográfico SHA-256 (`prev_hash`, `entry_hash`)** verificable con un endpoint/comando de auditoría forense. | **Media** |
| **COM-02** | **Políticas de retención de datos, ciclo de vida en almacenamiento y residencia de datos por región** | Regulaciones (GDPR, LFPDPPP, políticas bancarias) exigen fijar en qué región residen los datos (ej. `us-central1`), purgar PII vencida y borrar artefactos temporales automáticamente. | **Organization Policy (`gcp.resourceLocations`)** + **GCS Object Lifecycle Management** + control de región en **Vertex AI (`us-central1` vs. `global`)** + purga TTL en **Cloud SQL** | **Parcial** | `seguridad_gcp.py:13` bloquea proyecto y región de cómputo/BD/GCS a `us-central1`. Brechas: 1) `multimodal_gcp.py` y `gcp_ejecucion.py` usan `location="global"` para modelos Gemini 3 preview sin una política explícita `strict_region_residency` que fuerce modelos regionales GA cuando una tarea tenga restricción de residencia; 2) faltan reglas declarativas de retención/purga TTL de datos y ciclo de vida documentado/auditado. | **Media** |
| **COM-03** | **Control humano obligatorio (*Human-in-the-Loop / HITL*) que pause y reanude de verdad acciones de alto impacto** | `NIST Manage` y `EU AI Act` exigen intervención humana efectiva antes de ejecutar acciones costosas, habilitar red externa o aprobar desacuerdos críticos entre modelos. | **Cloud SQL Durable Queue + Compuertas HITL bloqueantes** en Orquestador y UI | **Parcial** | Existen los eventos `GATE_REQUESTED` / `GATE_RESOLVED`, el endpoint `POST /api/tareas/{tid}/gates/{gate_id}` y las tarjetas en la UI (`ui.js:479`). Sin embargo, hoy son principalmente **informativos o posteriores**: falta que el trabajador pause de forma durable la tarea en estado `esperando_aprobacion` antes de cruzar un umbral de costo/riesgo y la reencole automáticamente cuando el humano apruebe. | **Media** |

---

### Categoría 8 · Perímetro Cloud y Ciclo de Vida de Modelos (Diferenciador Senior / Principal Architect)

| ID | Capacidad Enterprise | Por qué la exigen las empresas grandes | Servicio(s) de Google Cloud que la resuelven | ¿Qué tiene OR27 hoy? | Evidencia técnica en OR27 hoy | Prioridad |
|---|---|---|---|---|---|---|
| **ARC-01** | **Gobierno de catálogo de modelos permitidos, ciclo de deprecación y bloqueo de *Shadow AI*** | Evita que desarrolladores consuman modelos experimentales no aprobados por Legal/Seguridad o que una deprecación de Vertex AI rompa producción sin reemplazo probado. | **Vertex AI Model Garden Policy** + catálogo gobernado por esquema y versión (`inventario/*.json`) | **Sí (ampliable con fechas de retiro)** | `inventario/*.json` e `inventario/comprobar.py` ya actúan como registro estricto de modelos aprobados, familias y versiones verificadas. Solo conviene añadir metadatos de estado de ciclo de vida (`ga`, `preview`, `deprecation_date`, `replacement_model`). | **Baja** |
| **ARC-02** | **Perímetro contra exfiltración de datos (VPC Service Controls) y cifrado CMEK (Cloud KMS)** | En banca y salud, aunque roben una credencial IAM válida, **VPC-SC** impide copiar datos del bucket GCS o Vertex AI hacia un proyecto externo. | **VPC Service Controls** (\$0 software; requiere GCP Organization) + **Cloud KMS (CMEK)** | **No (documentar referencia + controles compensatorios)** | `or27-lab-2026` es un proyecto personal sin recurso `Organization` de Google Workspace/Cloud Identity (requisito obligatorio de GCP para VPC-SC), y KMS CMEK genera costo fijo por llave/versión. Se debe documentar la arquitectura enterprise con Terraform/referencia y aplicar controles compensatorios de costo \$0 (egress cerrado, Signed URLs V4 por objeto, bucket privado sin `allUsers`, Cloud Run `--no-allow-unauthenticated`). | **Baja** |

---

## 4. Resumen Cuantitativo de la Auditoría de Brechas

| Categoría | Total capacidades | `Sí` hoy | `Parcial` hoy | `No` hoy | Prioridad dominante |
|---|---:|---:|---:|---:|---|
| 1. FinOps e Inteligencia de Costos | 5 | 0 | 2 | 3 | **Alta (Bloque 1)** |
| 2. Gobierno de Credenciales y API Keys | 4 | 0 | 3 | 1 | **Alta (Bloque 2)** |
| 3. Límites, Cuotas y Resiliencia | 3 | 1 | 2 | 0 | **Alta (Bloque 3)** |
| 4. Seguridad de LLM y Agentes | 3 | 1 | 2 | 0 | **Alta (Bloque 3)** |
| 5. Observabilidad OTel GenAI y SLOs | 3 | 0 | 1 | 2 | **Alta / Media (Bloques 1 y 4)** |
| 6. Calidad, Prompts y Evals | 2 | 0 | 1 | 1 | **Media (Bloque 4)** |
| 7. Cumplimiento, Retención y HITL | 3 | 0 | 3 | 0 | **Media (Bloque 4)** |
| 8. Perímetro VPC-SC y Ciclo de Modelos | 2 | 1 | 0 | 1 | **Baja (Bloque 4 / Referencia)** |
| **Total Plataforma OR27** | **25** | **3 (12 %)** | **14 (56 %)** | **8 (32 %)** | — |

### Conclusión Arquitectónica Clave
OR27 ya tiene resuelta la parte más difícil de ingeniería de ejecución que el 90 % de los portafolios personales **no** tienen: **ejecución aislada real en Cloud Run (`UID 65534`, cero IAM), persistencia en Cloud SQL `pgvector` con IAM Auth, revisión cruzada multi-familia con entropía `H`, compuertas deterministas `G0 → G1 → G2` y sandbox interactivo autenticado por OIDC**.  

Sus vacíos están concentrados exactamente donde las grandes corporaciones ponen la lupa en entrevistas de **AI Solutions Architect**: **FinOps de tokens en tiempo real (0/5 completo)**, **gobierno de Secret Manager y API Keys a escala (0/4 completo)** y **telemetría OTel GenAI / controles DLP / resiliencia compartida**. Cerrar esas brechas en el `PLAN_ITERACION_6.md` convierte a OR27 en un caso de referencia completo de arquitectura GenAI empresarial sobre Google Cloud manteniendo el gasto mensual prácticamente en **\$0 USD adicionales**.
