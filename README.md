# OR27 · Plataforma Autónoma de Ejecución General (`v7.0.0` · Federación de 10 Familias Frontera sobre 9 Suscripciones Planas + Ejecución Aislada Zero-Trust en Google Cloud)

Plataforma autónoma de orquestación multiagente, verificación determinista independiente (`G0 → G1 → G2-Test/Media/Office/Math/Blender/HardwareTwin → G2-Sec → G2-UI → G2+`) y gemelos organizacionales vivos (`#empresas`), construida sobre una topología híbrida honesta y auditada (**`ADR-047`**):

- **Plano de Control Local Autenticado en Windows 11 + Cómputo y Persistencia Remota en Google Cloud (`or27-lab-2026`, `us-central1`):**
  - El plano de control FastAPI (`app/server.py` + routers modulares `app/api/*.py` protegidos por construcción con `Depends(verificar_acceso_router)`) corre en `127.0.0.1:8765`, invocando **9 CLIs locales autenticados** sobre **9 suscripciones planas** (`desembolso_neto_usd = $0.00` en tráfico cubierto) con credenciales custodiadas por **Windows DPAPI** fuera de OneDrive (`%LOCALAPPDATA%\OR27\seguridad\`).
  - Por defecto en modo local/offline utiliza **SQLite WAL** (`datos/orquestador.sqlite` con `schema_migrations` versionadas); al arrancar con `.\iniciar_or27_cloud.ps1` (`OR27_DB_BACKEND=postgres`, `OR27_MOTOR_PRUEBAS=gcp`) conmuta a **Cloud SQL for PostgreSQL 16 + `pgvector` (768d)** vía Cloud SQL Python Connector (IAM Auth, sin abrir IPs `/32`), **Google Cloud Storage** (`Signed URLs V4` verificadas por `SHA-256`) y **Cloud Run**. Al cerrar sesión, `.\detener_or27_cloud.ps1` recolecta servicios `or27-prev-*` expirados y apaga `or27-pg-central` (`activationPolicy=NEVER`, `$0` costo en reposo).
- **Cero Ejecución de Código Generado en el Host y Origen Aislado para Previews (`Zero-Trust P0`):**
  - Ningún código Python, Node.js/TypeScript, `CodeAgent`, controlador `CAN-FD` o script `bpy` no confiable generado por modelos se ejecuta en `sys.executable` ni `node.exe` del host: toda ejecución ocurre en contenedores sin privilegios (`or27-polyglot-runner` con `UID 65534`, `0 IAM` y egress externo deshabilitado `OR27_NETWORK_DISABLED=1`, Docker local `--network=none --read-only`, `Modal GPU`, `E2B Firecracker`, `Vertex Sandbox`, `Colab MCP` o `Kaggle Batch GPU/TPU`) bajo listas blancas estrictas de entorno (`entorno_sandbox_minimo` / `entorno_cli_suscripcion`).
  - Las aplicaciones interactivas desplegadas en Cloud Run (`or27-prev-*`) se sirven exclusivamente desde un **origen local separado (`http://127.0.0.1:8766/preview/{tid}/`)** con `Content-Security-Policy: sandbox allow-scripts allow-forms;` (sin `allow-same-origin` y sin exponer secretos CSRF ni tokens maestros de Upstash/QStash al contenedor).
- **Federación de 10 Familias Matemáticas Independientes y Veto Determinista Real (`ADR-015`, `ADR-041`, `ADR-047`):**
  - **`Gemini 4`** (`agy`), **`Claude 5.6 / Fable 5.2`** (`claude`), **`GPT-6.3 Astra / Sol`** (`codex`), **`Kimi K3.1`** (`kimi acp`), **`Qwen 4 Max`** y **`DeepSeek V4`** (`qwen`), **`GLM 5.4`** (`opencode`), **`MiniMax M4 + Estudio H3`** (`opencode` + `mmx`), **`Grok 4.7`** (`grok`) y **`Mistral Large 4 / Mistral 5 + OCR 4.1`** (`vibe`).
  - Veto duro inter-familia en revisión, reparación de pruebas independientes (`or27_verificacion.py` y `or27_verificacion.test.mjs`) e inspección multimodal (`imagen` y `multimedia`), exigiendo conservar o aumentar aserciones AST; lectura real de bytes en `G0` (*fail-closed* ante PII/secretos); y cadena de auditoría `HMAC-SHA256` en `event_log` con lock transaccional y trigger *append-only*.
- **FinOps FOCUS 1.1 Sin Precios Fijos en Código, `#empresas` Gobernado por `Selector`, `Blender 5.2.3 LTS`, `Lyria 4`, `CAN-FD ISO 11898-1` y Memoria Episódica `ATIF-v1.7`:**
  - Todas las tarifas, bolsas gratuitas y umbrales viven únicamente en [inventario/precios_modelos.json](inventario/precios_modelos.json) con fecha y fuente oficial (auditado por AST en todo `app/` y `evaluacion/`). El modo predeterminado **`simulacion_paralela`** calcula costos equivalentes API sin frenar jamás las cuotas de Google AI Ultra 20x; `aplicacion_activa` es exclusivamente *opt-in*.
  - Los gemelos organizacionales (`#empresas`) enrutan todas sus llamadas por `Selector` (con `cost_ledger`, `Circuit Breakers` y confinamiento PII), marcando honestamente `modo_degradado: True` con veredicto **`INCIERTO`** (jamás `APROBADO`) si una corrida online cae a plantillas de respaldo o síntesis acústica local.

---

## Inicio y Apagado Rápido en Windows PowerShell

### 1. Operación Cloud Completa (`Cloud SQL pgvector` + `Cloud Run` + `Vertex AI`)

```powershell
# Arranca/verifica Cloud SQL + migraciones y levanta el plano de control en http://127.0.0.1:8765
# (y el listener aislado de Previews en http://127.0.0.1:8766)
.\iniciar_or27_cloud.ps1
```

Al terminar tu sesión de trabajo, limpia previews expirados y detén Cloud SQL para mantener costo `$0` en reposo:

```powershell
.\detener_or27_cloud.ps1
```

### 2. Operación Local / Offline (SQLite WAL con `schema_migrations`)

```powershell
python -m pip install -r requirements.txt
python -X utf8 -B -m uvicorn app.server:app --host 127.0.0.1 --port 8765
```

### 3. Autenticación y Gobierno (`Virtual API Keys`, `Admin Token`, `MCP` y `ACP`)

- En navegador local, OR27 emite cookie `HttpOnly; SameSite=Strict` (`or27_csrf`) y valida cabecera `X-OR27-Token` en mutaciones (sin exponer tokens en URLs SSE).
- Con `OR27_REQUIRE_AUTH=1`, los ~60 endpoints de `/api/*` exigen sesión CSRF válida, `OR27_ADMIN_TOKEN` (`X-OR27-Admin-Token`) o una **Virtual API Key** (`Authorization: Bearer or27_vk_...`) autenticada con `HMAC-SHA256` sobre *pepper* en Secret Manager (con soporte de rotación dual `N` / `N-1`, cuotas RPM/TPM y aislamiento `tenant_id`).
- Servidor **MCP** oficial (`stdio` y Streamable HTTP `2025-03-26` en `POST /api/mcp`, SSE en `GET /api/mcp` con `Accept: text/event-stream` y discovery en `GET /api/mcp/estado`) y **ACP v1** (`POST /api/acp`).

---

## Verificación Integral y Calidad (`55/55` Suites Offline + Integración + Eval Gate `6/6`)

```powershell
# 1. Validación sintáctica de los 3 módulos Frontend
node --check app/ui.js
node --check app/empresas_ui.js
node --check app/guia_datos.js

# 2. Catálogo de modelos/precios, Eval Gate (6/6 controles + 10/10 semillas negativas con 0% falsos aprobados) y Caos MAST (pass^3)
python -X utf8 -B inventario/comprobar.py
python -X utf8 -B -m evaluacion.eval_gate
python -X utf8 -B -m evaluacion.confiabilidad_mast

# 3. Batería completa de 55 suites offline en workers paralelos aislados (reporta tests ejecutados y skipped)
python -X utf8 -B -m app.ejecutar_pruebas --workers 4

# 4. Perfil de integración viva local (SQLite + Blender 5.2 / PostgreSQL / Docker según disponibilidad)
python -X utf8 -B -m app.ejecutar_pruebas --perfil integracion
```

### Batería Progresiva Multi-Turno Real (`15 casos × 4 turnos × k=3` · *Opt-In*)

Para ejecutar la batería progresiva completa con inferencia real multi-familia, oráculos externos aislados en **Google Cloud Run (`or27-polyglot-runner`, `UID 65534`, `0 IAM`)** y cálculo automático de `pass@k` y `pass^k` (requiere autorización explícita de consumo de cuota):

```powershell
python -X utf8 -B -m evaluacion.ejecutar --repeticiones 3 --concurrencia 4 --confirmar-inferencia
```

- **Línea base empírica `OR27 v7.0.0` sin selección de intentos (`20261227-095007-efd1c6` · `45` conversaciones / `10` familias):** **`pass@1 = 0.5333`** (`24/45`), **`pass@3 = 0.6667`** (`10/15`), **`pass^3 = 0.3333`** (`5/15`: `A1, A2, N2, N3, N4`), **`120/148` (`81.08 %`)** turnos evaluados superados (**Creación** `pass@3 = 0.80` / `pass^3 = 0.60`, **Análisis** `pass@3 = 0.80` / `pass^3 = 0.40`, **Cambios** `pass@3 = 0.40` / `pass^3 = 0.00`), aprobación interna completa `18/45` (`40.00 %`) y precisión de aprobación del juez frente al oráculo externo de **`82.24 %`** (`88 TP / 107`, evidencia en [evaluacion/resultados/20261227-095007-efd1c6/resumen.md](evaluacion/resultados/20261227-095007-efd1c6/resumen.md)).

---

## Documentación Arquitectónica y Memoria Viva

- **[MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md):** Fuente única de verdad arquitectónica (`ADR-001` a `ADR-047`), topología GCP, inventario de suscripciones/modelos y bitácora cronológica completa.
- **[PLAN_ITERACION_14.md](PLAN_ITERACION_14.md):** Plan maestro ejecutado para las 66 mejoras de saneamiento Zero-Trust, integridad determinista del veredicto y cierre `OR27 v7.0.0`.
- **[RECORDATORIO_SESION.md](RECORDATORIO_SESION.md):** Estado operativo actual, comandos de arranque/apagado y resumen de iteraciones.
- **[PLAN_MAESTRO_OR27.md](PLAN_MAESTRO_OR27.md)** e **[INVESTIGACION_ENTERPRISE_GENAI.md](INVESTIGACION_ENTERPRISE_GENAI.md):** Especificación base de compuertas `G0–G2` y patrones Enterprise GenAI en Google Cloud (`AZURE.md` se conserva únicamente como referencia histórica del piloto v4 desactivado por defecto).
