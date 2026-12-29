# OR27 · Plataforma Autónoma de Ejecución General (`v7.1.0` · Federación de 10 Familias Frontera sobre 9 Suscripciones Planas + Ejecución Aislada Zero-Trust en Google Cloud)

Plataforma autónoma de orquestación multiagente y verificación determinista independiente (`G0 → G1 → G2-Test/Media/Office/Math/Blender/HardwareTwin → G2-Sec → G2-UI → G2+`), construida sobre una topología híbrida honesta, probada adversariamente y auditada (**`ADR-047`, `ADR-048`**):

- **Plano de Control Local de Nodo Único en Windows 11 + Cómputo y Persistencia Remota en Google Cloud (`or27-lab-2026`, `us-central1`):**
  - El plano de control FastAPI ([app/server.py](app/server.py) + routers modulares `app/api/*.py` protegidos con `Depends(verificar_acceso_router)` y `CSP` estricta `script-src 'self'`) corre en `127.0.0.1:8765`, invocando **9 CLIs locales autenticados** sobre **9 suscripciones planas** (`desembolso_neto_usd = $0.00` en tráfico cubierto) con credenciales y llaves HMAC de auditoría custodiadas por **Windows DPAPI** fuera de OneDrive (`%LOCALAPPDATA%\OR27\seguridad\`).
  - **Doble Persistencia Cloud-Backed fuera de OneDrive (`ADR-048`):**
    1. En modo local/SQLite, la base activa WAL opera automáticamente fuera de OneDrive en `%LOCALAPPDATA%\OR27\datos\` (o `OR27_DATA_DIR`) y se sincroniza mediante instantáneas calientes consistentes (`sqlite3.Connection.backup()`, `SHA-256`, `PRAGMA quick_check` y bloqueo optimista CAS `if_generation_match`) contra **Google Cloud Storage** (`gs://or27-artefactos-14036266998/sqlite-sync/`).
    2. En modo Cloud SQL (`.\iniciar_or27_cloud.ps1`, `OR27_DB_BACKEND=postgres`, `OR27_MOTOR_PRUEBAS=gcp`), opera contra **Cloud SQL for PostgreSQL 16 + `pgvector` (768d)** vía Cloud SQL Python Connector (IAM Auth, migraciones transaccionales versionadas `0001..0007`). Al cerrar sesión, `.\detener_or27_cloud.ps1` recolecta de forma paginada servicios `or27-prev-*` expirados (junto con ramas efímeras Neon y claves Upstash Redis) y apaga el cómputo de `or27-pg-central` (`activationPolicy=NEVER`: `\$0.00/h` de vCPU/RAM; almacenamiento SSD/backups residual `~\$1.70–\$3.00 USD/mes` cubierto por créditos GCP vigentes).
- **Cero Ejecución de Código Generado en el Host, Aislamiento de Red Kernel y Origen Separado para Previews (`Zero-Trust P0`):**
  - Ningún código Python, Node.js/TypeScript, `CodeAgent`, controlador `CAN-FD` o script `bpy` generado por modelos se ejecuta en el host: toda ejecución ocurre en contenedores sin privilegios (`or27-polyglot-runner` con `UID 65534`, `0 IAM`, sin binarios `curl`/`wget` y con `unshare(CLONE_NEWNET)` cuando `OR27_NETWORK_DISABLED=1`, además de los **8 carriles canónicos de cómputo**: `cloud_run_job`, `axion_arm64`, `vertex_sandbox`, `colab_mcp`, `modal_gpu`, `e2b_sandbox`, `kaggle_gpu` y `kaggle_tpu`).
  - Las aplicaciones interactivas desplegadas en Cloud Run (`or27-prev-*`) se sirven exclusivamente desde el **origen local separado (`http://127.0.0.1:8766/preview/{tid}/`)** con `Content-Security-Policy: sandbox allow-scripts allow-forms;`, poda de cabeceras administrativas y ticket `HMAC` por `tenant_id`.
- **Federación de 10 Familias Matemáticas Primarias (+ CLI Auxiliar `codebuddy`) y Cadena Forense `hmac-v3` Infalsificable (`ADR-015`, `ADR-041`, `ADR-048`):**
  - **10 familias primarias:** **`Gemini 4`** (`agy`: Neon/Carbon/Helium/Hydrogen), **`Claude`** (`agy` Ultra incluye perfiles `Claude 5.5 Opus/Sonnet/Haiku`; `claude` CLI Max 5x provee `Claude 5.6 Opus/Sonnet` y `Fable 5.2`), **`GPT-6.3 Astra / Sol`** (`codex`), **`Kimi K3.1`** (`kimi acp`), **`Qwen 4 Max`** y **`DeepSeek V4`** (`qwen`), **`GLM 5.4`** (`opencode`), **`MiniMax M4 + Estudio H3`** (`opencode` + `mmx` con entorno aislado), **`Grok 4.7`** (`grok`) y **`Mistral Large 4 / Mistral 5 + OCR 4.1`** (`vibe`), más el perfil CLI auxiliar **`codebuddy`** inventariado por separado.
  - Veto duro inter-familia en revisión, reparación de suites independientes (`>= 3` aserciones sustantivas AST), verificación DOM/WCAG/WebGL y `ffprobe`; cadena `event_log` firmada exclusivamente con **`hmac-v3`** (incluyendo `seq` y `orden_tarea`) + ancla externa firmada anti-truncamiento (`audit-anchors.json`).
- **FinOps FOCUS 1.1 Exacto, Reserva SQL Transaccional *Fail-Closed* y Multi-Tenant Transversal:**
  - Cero precios, topes ni umbrales fijos en código fuera de [inventario/precios_modelos.json](inventario/precios_modelos.json) (verificado por AST ampliado sobre defaults de parámetros, `.get(k, literal)` y kwargs). Modo predeterminado **`simulacion_paralela`** (Google AI Ultra 20x 100 % libre), resta exacta de `reasoning_output_tokens` en Codex, reserva atómica de cuota en SQL (`BEGIN IMMEDIATE` / `pg_advisory_xact_lock`) en los 11 conectores y aislamiento `tenant_id` transversal en `/api/tareas`, `/api/finops/*`, `/api/memoria-episodica/*`, conectores, MCP/ACP y `:8766/preview`.
- **Nota de Alcance sobre `#empresas`:** el módulo visual de Gemelos Organizacionales (`#empresas`, `app/empresas_*.py`, `app/empresas_ui.js`, `app/api/empresas.py`) se mantiene **congelado en su estado demostrativo/experimental `v7.0.0`** por decisión explícita del usuario mientras el endurecimiento `v7.1.0` se concentra en el núcleo, seguridad, FinOps, evaluación y operación Cloud.

---

## Inicio y Apagado Rápido en Windows PowerShell

### 1. Operación Cloud Completa (`Cloud SQL pgvector` + `Cloud Run` + `Vertex AI`)

```powershell
# Verifica Cloud SQL + migraciones transaccionales (aborta si falla) y levanta http://127.0.0.1:8765 (:8766 previews)
.\iniciar_or27_cloud.ps1

# Alternativa ligera: SQLite local fuera de OneDrive respaldada en Google Cloud Storage (gs://.../sqlite-sync/)
.\iniciar_or27_cloud.ps1 -Backend sqlite -SqliteGcsSync
```

Al terminar tu sesión, recolecta previews expirados (Cloud Run + ramas Neon + claves Upstash), respalda SQLite si aplica y apaga el cómputo de Cloud SQL:

```powershell
.\detener_or27_cloud.ps1
```

### 2. Operación Local / Offline y Gestión de SQLite en Google Cloud Storage

```powershell
python -m pip install -r requirements.txt
python -X utf8 -B -m app.almacen.sqlite_gcs_sync status
python -X utf8 -B -m uvicorn app.server:app --host 127.0.0.1 --port 8765
```

### 3. Autenticación y Gobierno (`Virtual API Keys`, `Admin Token`, `MCP` y `ACP`)

- Con `OR27_REQUIRE_AUTH=1`, `/api/*` exige credencial positiva verificada: `OR27_ADMIN_TOKEN` (`X-OR27-Admin-Token`) o **Virtual API Key** (`Authorization: Bearer or27_vk_...`). El token anti-CSRF de navegador (`X-OR27-Token`) protege sesiones locales contra ataques cross-site pero **jamás** sustituye una credencial positiva bajo `OR27_REQUIRE_AUTH=1`.
- Las rutas administrativas (`/api/gobierno/*`, `/api/finops/modo`, `/api/finops/conciliacion`, `/api/evaluacion/gepa*`) exigen `rol="admin"` o sesión local verificada con `X-OR27-Token` rotado.
- Servidor **MCP** oficial (`stdio` y Streamable HTTP `2025-03-26` en `POST /api/mcp`, SSE en `GET /api/mcp` y discovery en `GET /api/mcp/estado`) y **ACP v1** (`POST /api/acp`) con escudo anti-recursión `HMAC-SHA256` en todas las mutaciones `/api/*`.

---

## Verificación Integral y Calidad (`56/56` Suites Offline Herméticas + JS Unit Tests + Postgres 16 CI)

```powershell
# 1. Validación sintáctica y suite unitaria de funciones puras del Frontend
node --check app/ui.js
node --check app/empresas_ui.js
node --check app/guia_datos.js
node --test app/test_ui_helpers.mjs

# 2. Catálogo FinOps, Compuerta Offline de Contratos y Semillas E2E (6/6) y Simulación de Resiliencia MAST
python -X utf8 -B inventario/comprobar.py
python -X utf8 -B -m evaluacion.eval_gate
python -X utf8 -B -m evaluacion.confiabilidad_mast

# 3. Batería completa de 56 suites offline 100 % herméticas (fail-closed ante 0 tests o 100 % skip, incluida Suite #56 adversaria)
python -X utf8 -B -m app.ejecutar_pruebas --workers 4

# 4. Perfil de integración viva local
python -X utf8 -B -m app.ejecutar_pruebas --perfil integracion
```

### Batería Progresiva Multi-Turno Real (`15 casos × 4 turnos × k=3` · *Opt-In*)

Para ejecutar la batería progresiva completa con inferencia real multi-familia, oráculos externos aislados en **Google Cloud Run (`evaluacion/gcp_oraculos.py` → `or27-polyglot-runner`, `UID 65534`, `0 IAM`)** y cálculo automático de `pass@k` y `pass^k`:

```powershell
python -X utf8 -B -m evaluacion.ejecutar --repeticiones 3 --concurrencia 4 --confirmar-inferencia
```

- **Línea base empírica `OR27 v7.0.0` congelada sin selección de intentos (`20261227-095007-efd1c6` · `45` conversaciones, `180` turnos previstos, `18` perfiles en `8` familias), recalculada el 29-dic-2026 sin repetir inferencia** (`python -m evaluacion.metricas`):
  - Con los oráculos del día de la corrida: `24/45` conversaciones completas (`0.53`, IC 95 % por clúster de caso `[0.31, 0.73]`) y `120` turnos superados de `180` previstos (`148` llegaron a evaluarse).
  - Con los oráculos actuales: `31/45` (`0.69`, IC `[0.49, 0.87]`) y `136/180`. **`16` rechazos de aquel día eran del oráculo, no de la entrega** (`C1` y `N1` por un requisito que el enunciado no pedía; `A3` y `A4` por comparar subcadenas).
  - **El juez interno no discrimina:** sensibilidad `0.72`, especificidad `0.25` (`3` de `12` entregas incorrectas rechazadas), kappa `-0.01`. Aprobarlo todo daría más precisión que la suya.
  - Costo conocido **`$48.31`** (no `$100.80`: se sumaban los eventos acumulados en cada turno) y es un piso: el `47 %` de las llamadas a modelo no tiene precio.
  - Esa corrida es anterior a los arreglos de `v7.1.0` y de la Iteración 16: **ningún arreglo está validado todavía con una corrida viva**. Detalle y límites de la medición en [docs/memoria/sesiones/evaluacion_y_baterias.md](docs/memoria/sesiones/evaluacion_y_baterias.md).

---

## Documentación Arquitectónica y Memoria Viva

- **[MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md):** Fuente única de verdad arquitectónica (`ADR-001` a `ADR-048`), topología GCP, inventario de suscripciones/modelos y bitácora cronológica completa.
- **[PLAN_ITERACION_15.md](PLAN_ITERACION_15.md):** Plan maestro ejecutado de endurecimiento adversario `OR27 v7.1.0` (`ADR-048`, Suite #56, SQLite en GCS fuera de OneDrive y congelamiento intacto de `#empresas`).
- **[docs/planes_historicos/](docs/planes_historicos/):** Archivo histórico de planes ejecutados `PLAN_ITERACION_1.md` .. `PLAN_ITERACION_14.md`.
- **[RECORDATORIO_SESION.md](RECORDATORIO_SESION.md):** Estado operativo vigente, comandos de arranque/apagado y bitácora resumida por iteración.
- **[PLAN_MAESTRO_OR27.md](PLAN_MAESTRO_OR27.md)** e **[INVESTIGACION_ENTERPRISE_GENAI.md](INVESTIGACION_ENTERPRISE_GENAI.md):** Especificación base de compuertas `G0–G2` y patrones Enterprise GenAI en Google Cloud.
