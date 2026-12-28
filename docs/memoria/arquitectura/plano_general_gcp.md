## 2. Arquitectura Vigente e Inventario Vivo en Google Cloud (`or27-lab-2026`)

```mermaid
flowchart TD
    UI["UI Web Local + SSE Last-Event-ID<br/>(#nueva · #guia [16 Cat / 128 Tareas] · #detail · #inventario · #finops)"]
    API["Plano de Control FastAPI (app/server.py)<br/>CSRF + Virtual API Keys Broker + Rate Limiter RPM/TPM"]
    G0["Compuerta G0 + Escudo LLM (app/compuertas.py · app/seguridad_llm.py)<br/>Cuotas · Anti-Injection Nonce · PII L1 / Cloud DLP · RBAC Agéntico"]
    SEL["Selector Multi-Familia + FinOps + Circuit Breakers<br/>(app/selector.py · app/finops.py · app/resiliencia.py)"]
    FAM["Inferencia Multi-Familia Independiente<br/>Gemini 4 (Neon/Carbon/Helium/Hydrogen) + Claude 5.5 (Opus/Sonnet/Haiku)"]
    VTX["Vertex AI Multimodal & Embeddings (us-central1)<br/>Imagen 3/4 · gemini-2.5-flash-image · Gemini Vision/Audio · embedding-001 (768d)"]
    RUNJ["Ejecución Aislada (3 Carriles)<br/>1. Vertex Sandbox · 2. Cloud Run Jobs (UID 65534, 0 IAM) · 3. Colab MCP GPU"]
    PREV["Sandbox Interactivo Privado Web/API<br/>Cloud Run Services (or27-prev-*, --no-allow-unauthenticated, OIDC Proxy)"]
    SQL["Cloud SQL PostgreSQL 16 + pgvector (or27-pg-central)<br/>IAM Auth · jobs · event_log (SHA-256 chain) · cost_ledger · virtual_api_keys"]
    GCS["Google Cloud Storage (gs://or27-artefactos-14036266998)<br/>Signed URLs V4 + Lifecycle (staging 1d, previews 7d) + Drive 30 TB"]
    GOV["Gobierno y Observabilidad GCP<br/>Secret Manager · BigQuery FOCUS (or27_finops) · Cloud Audit Logs · Cloud Trace/Monitoring"]

    UI <--> API
    API --> G0 --> SEL
    SEL --> FAM
    SEL --> VTX
    API --> RUNJ
    API --> PREV
    API <--> SQL
    RUNJ <--> GCS
    PREV <--> GCS
    API <--> GOV
    SEL --> GOV
```

### Inventario vivo verificado en `or27-lab-2026` (`us-central1`)

| Capa | Recurso vivo en GCP | Configuración de seguridad y costo |
|---|---|---|
| **Proyecto y Facturación** | `or27-lab-2026` (`14036266998`) | Perfil `gcloud` aislado `[or27]`; presupuestos `1,800 MXN` (créditos) y `20 MXN` (alerta tarjeta neta). |
| **Base de datos y vectores** | Cloud SQL `or27-pg-central` (`POSTGRES_16`, BD `or27`) | `cloudsql.iam_authentication=on`, Cloud SQL Python Connector (sin IP `/32` abierta ni contraseñas), `pgvector` HNSW `768d`, FTS híbrido `'simple' + 'spanish'`. |
| **Tablas Append-Only** | `orquestador.event_log`, `cost_ledger`, `credential_audit_log` | Rol runtime restringido a `GRANT SELECT, INSERT` (sin `UPDATE` ni `DELETE`); `event_log` encadenado con `prev_hash` / `entry_hash` SHA-256. |
| **Almacenamiento caliente** | `gs://or27-artefactos-14036266998` | Acceso uniforme privado, prevención de acceso público, Signed URLs V4 por objeto y expiración automática (`staging/` y `tmp/` 1 día; `previews/` 7 días). |
| **Registro e imagen runner** | Artifact Registry `or27-runners/polyglot` | Fijada por digest inmutable `@sha256:5d89ce015dd3b9abf8c83b594af3cc480335c04d8e908e7d79148e5ccc95da27` (Python 3.13, FastAPI, Flask, SQLAlchemy, JWT, Office/PDF, FFmpeg, Node/TS `tsx`, SQLite). |
| **Cómputo batch y preview** | Cloud Run Job `or27-polyglot-runner` + Services `or27-prev-*` | Ejecución en `UID 65534` con `or27-runner-exec` (**0 permisos IAM**); servicios de preview con `--no-allow-unauthenticated` y `scale-to-zero` (`0..1`). |
| **Secretos** | Secret Manager `or27-vk-hmac-pepper` | Versión `1` activa ($\le 6$ versiones en capa *Always Free* \$0/mes), IAM por recurso individual, caché en memoria con TTL 15 min. |
| **Identidades IAM** | `or27-sa-orchestrator`, `or27-sa-ai-caller`, `or27-sa-sandbox-admin`, `or27-runner-exec` | Segregación por componente; emisión de tokens efímeros ($\text{TTL} \le 3600\text{ s}$) vía `iamcredentials.googleapis.com` sin llaves JSON nuevas. |
| **FinOps Data Warehouse** | BigQuery `or27-lab-2026.or27_finops` (`us-central1`) | Tabla particionada `billing_export_staging` y vista `v_focus_1_1` (**FOCUS 1.1**); consultas acotadas por `maximumBytesBilled = 50 MiB` (\$0/mes *Always Free*). |
