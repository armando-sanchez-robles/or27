# PLAN ITERACIÓN 15 · Blindaje Adversario del Núcleo, Exactitud FinOps/Multi-Tenant, Verdad de Evidencia y Operación Fuera de OneDrive (`OR27 v7.1.0` · `ADR-048` Propuesta)

**Fecha:** 27 de diciembre de 2026  
**Estado:** Plan maestro completo guardado en espera de autorización del usuario para iniciar ejecución bloque por bloque (`0` cambios de código aplicados todavía).  
**Origen:** Cobertura íntegra de [MEJORAS_REVISION_PROFUNDA_2026-12-27.md](MEJORAS_REVISION_PROFUNDA_2026-12-27.md) (`Bloques A, B, C y E`) + las **3 causas raíz empíricas (`#32`)** descubiertas en la batería viva sin selección `15 casos × 4 turnos × k=3` ([resumen.md](evaluacion/resultados/20261227-095007-efd1c6/resumen.md)), a **costo neto incremental `$0.00`**.

---

## 1. Reglas Rectores e Invariante de Congelamiento de `#empresas`

1. **Congelamiento estricto de `#empresas` (Decisión expresa del usuario):**
   - **Cero modificaciones** en `app/empresas_*.py`, `app/empresas_ui.js` y `app/api/empresas.py`.
   - Se verificará mecánicamente al cierre de cada bloque con `git diff --name-only` que ningún archivo de `#empresas` haya sido tocado.
   - Los puntos exclusivos de `#empresas` (`A4`, `D1–D10` y los subpuntos de `empresas_corporativo.py`, `api/empresas.py` y `empresas_ui.js`) quedan inventariados intactos en la **Sección 4 (Backlog Congelado de `#empresas`)** para cuando el usuario decida descongelarlos.
2. **Principio de Prueba Adversaria Obligatoria:**
   - Ningún ítem de seguridad o integridad se dará por cerrado con pruebas que solo verifiquen que una función existe: cada garantía deberá incluir una **prueba adversaria atómica que intente activamente romperla** (falsificar un evento con SHA-256 `v1`, truncar la última fila de `event_log`, usar el token CSRF de `GET /` para emitir una Virtual Key con `OR27_REQUIRE_AUTH=1`, abrir un socket externo con `python -S`, colar `.claude/settings.json` en `G2+`, lanzar 10 hilos contra 1 crédito restante, o pasar un informe `"todo está perfecto"` con palabras clave a `A1.py`).
3. **Invariantes permanentes de `AGENTS.md`:**
   - `0` secretos y `0` PII en código, logs y tests; modo FinOps predeterminado **`simulacion_paralela`** (sin limitar jamás Google AI Ultra 20x); `0` tarifas, topes ni cuotas hardcodeadas fuera de `inventario/precios_modelos.json`; y `100 %` de suites herméticas en verde.

---

## 2. Los 6 Bloques Secuenciales de Ejecución (`36` Mejoras del Núcleo + `#32`)

---

### Bloque 1 · `P0` · Garantías Criptográficas, Autenticación Positiva y Fronteras de Ejecución (`A1`, `A2`, `A3`, `A5`, `E4-parcial`, `E6`, `E7`, `E8`, `E9`)

#### `I15-1.1` · Integridad real e infalsificable de `event_log` y eliminación de sobrecosto DDL por evento (`A1`, `E6`)
- **Archivos:** `app/cumplimiento.py`, `app/eventos.py`, `app/almacen/migraciones.py`.
- **Acciones:**
  1. **Retirar la puerta trasera SHA-256 `v1` sin llave (`cumplimiento.py:197-200`):** exigir exclusivamente `hmac-v2` con `seq` real incluido en el material firmado (`hmac-v2|{task_id}|{seq}|{orden_tarea}|{created}|{turno}|{event_type}|{actor}|{prev_hash}|{payload_canonico}`). Si la base local existente contiene filas históricas previas, ejecutar una migración administrativa única firmada al arrancar o sellar un `max_seq_legado` inmutable anterior al corte; toda fila posterior con `v1` o `entry_hash == ''` falla cerrado (`integro=False`).
  2. **Custodia real de la llave HMAC fuera de OneDrive (`cumplimiento.py:35-87`):** corregir `db_defecto` (`datos/orquestador.sqlite` en lugar de `datos/tareas.sqlite`) para que en Windows la llave viva siempre cifrada en **DPAPI** (`%LOCALAPPDATA%\OR27\seguridad\audit-hmac.dpapi`) o en `OR27_AUDIT_HMAC_KEY` / Secret Manager; eliminar la escritura de `datos/.or27_audit_hmac.key` en texto claro dentro del árbol sincronizado y eliminar el fallback determinista derivado de la ruta (`hashlib.sha256(f"or27-audit-hmac::{alcance}")`), usando llave efímera aleatoria en memoria únicamente para bases temporales `tempfile` de tests.
  3. **Detección de truncamiento final (*Tail-Truncation Anchor*):** mantener un registro de ancla externa firmada (`last_seq`, `total_eventos`, `tip_hash`) por `task_id` fuera de la tabla `event_log` (sello DPAPI local / objeto GCS o Cloud Logging en modo GCP) actualizado al cerrar cada turno/tarea, de modo que `DELETE` o truncamiento de los últimos `N` eventos sea detectado matemáticamente.
  4. **Optimización de `eventos.emitir()` (`E6`):** mover los `CREATE TABLE / CREATE INDEX / CREATE TRIGGER` exclusivamente a la inicialización/migración una vez por almacén (cero DDL por evento) y sustituir `COUNT(*)` completo en cada inserción por lectura indexada `ORDER BY seq DESC LIMIT 1` + contador monotónico en la última fila.
- **Prueba adversaria:** (a) insertar directamente en SQLite un evento con hash SHA-256 `v1` válido sin conocer la llave HMAC → `integro == False`; (b) borrar el último evento de una tarea (deshabilitando temporalmente el trigger en copia cruda del archivo) → el ancla externa detecta truncamiento y devuelve `integro == False`.

#### `I15-1.2` · Separación estricta CSRF vs. Credencial de Autenticación y Rol `admin` Positivo (`A2`, `E9`)
- **Archivos:** `app/server.py`, `app/api/dependencias.py`, `app/gcp_preview.py`, `app/verificacion_ui_preview.py`.
- **Acciones:**
  1. **El token CSRF jamás equivale a credencial (`dependencias.py:36-44`, `server.py:370-420`):** con `OR27_REQUIRE_AUTH=1`, exigir siempre credencial positiva (`X-OR27-Admin-Token` / cookie de sesión admin autenticada con `OR27_ADMIN_TOKEN`, o `Authorization: Bearer or27_vk_...`). `GET /` no otorga acceso autenticado por el mero hecho de emitir una cookie anti-CSRF.
  2. **Credencial positiva obligatoria para operaciones `admin` (`server.py:129-136`):** en `_exigir_admin_local` / `exigir_rol_admin` (`/api/gobierno/*`, `/api/finops/modo`, `/api/lyria/credencial`, resolución de gates HITL):
     - Si `OR27_ADMIN_TOKEN` está configurado o `OR27_REQUIRE_AUTH=1`: exigir `admin_token_ok == True` o una Virtual API Key con `rol == "admin"` (rechazando con `401/403` cualquier petición sin cabeceras o solo con CSRF).
     - En modo desarrollo local sin `OR27_ADMIN_TOKEN`: generar al arranque un secreto de operador local en memoria/DPAPI vinculado únicamente a la sesión de navegador iniciada en `GET /` y rechazar llamadas crudas sin sesión ni cabeceras (bloqueando que subprocesos locales o agentes con Virtual Key limitada omitan su cabecera para auto-aprobarse un gate HITL).
  3. **Rotación CSRF y cierre de fugas menores (`E9`):** rotar token CSRF por sesión; eliminar aceptación de `?token=` en query string SSE (`server.py:397`); filtrar `x-or27-admin-token`, `x-or27-virtual-key`, `authorization` y `cookie` de control antes de reenviar peticiones en el proxy de `:8766` (`gcp_preview.py:617-630`); y restringir `G2-UI` exclusivamente al `/preview/{tid}/` de la tarea evaluada.
- **Prueba adversaria:** cliente HTTP pide `GET /` con `OR27_REQUIRE_AUTH=1`, copia la cookie `or27_csrf` a `X-OR27-Token` e intenta `POST /api/gobierno/claves` y `POST /api/tareas/{id}/gates/{gid}` → ambos responden `401/403`.

#### `I15-1.3` · Frontera Real de Red en `or27-polyglot-runner` y Cancelación de Jobs Huérfanos (`A3`, `E4-parcial`)
- **Archivos:** `runner/polyglot/supervisor.py`, `runner/polyglot/Dockerfile`, `app/gcp_provision.py`, `app/gcp_ejecucion.py`.
- **Acciones:**
  1. **Activar aislamiento de red a nivel kernel en Fase 2 (`supervisor.py:60-78, 301-340`):** tras descargar en Fase 1 el `.zip` de entrada por Signed URL como supervisor, invocar el código del usuario pasando `aislar_red_kernel=True` en `_reducir_privilegios` (`unshare(CLONE_NEWNET)` + levantamiento exclusivo de `lo` si aplica, o verificación pre-exec de que cualquier `connect()` externo falla con `ENETUNREACH`/`EPERM`), manteniendo `sitecustomize.py` y `--require netguard.cjs` únicamente como segunda capa en entornos sin `CAP_SYS_ADMIN`.
  2. **Adelgazar binarios de exfiltración en `runner/polyglot/Dockerfile`:** retirar `curl` de los paquetes persistentes de la imagen final (el supervisor descarga/sube Signed URLs con `urllib.request` de Python antes de reducir privilegios a `UID 65534`) y documentar/parametrizar `--vpc-egress=all-traffic` hacia subred aislada sin Cloud NAT cuando se aprovisione VPC dedicada en `gcp_provision.py`.
  3. **Limpieza de Cloud Run Jobs huérfanos (`gcp_ejecucion.py:447`, `E4`):** en el bloque `try/finally` del sondeo de ejecución remota, invocar `executions.cancel` si el cliente aborta por timeout o excepción de red mientras la ejecución sigue activa.
- **Prueba adversaria:** payload ejecutado bajo `supervisor.py` intenta `python -S -c "import _socket..."` hacia una IP pública fuera de loopback y verifica que es bloqueado.

#### `I15-1.4` · Confinamiento de `G2+` en Host, Listas Blancas en `mmx`/`Blender` y Endurecimiento DLP/SAST (`A5`, `E7`, `E8`)
- **Archivos:** `app/auditoria_cloud_codigo.py`, `app/minimax_multimodal.py`, `app/blender_estudio.py`, `app/seguridad_llm.py`, `app/seguridad_sast.py`.
- **Acciones:**
  1. **Bloquear ejecución indirecta por dotfiles en `G2+` (`auditoria_cloud_codigo.py:123-246`):** en `preparar_worktree_redactado`, rechazar/omitir cualquier segmento oculto (`.claude`, `.codex`, `.qwen`, `.grok`, `.cursor`, `.git`, `.vscode`, `.github`, `.mcp.json`, `.env*`) así como archivos de instrucciones/hooks de agentes (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `opencode.json*`); **eliminar `--trust-workspace`** de `claude ultrareview`, aplicar `--disallowedTools` / `--sandbox read-only` equivalentes al carril `P0` y usar `entorno_cli_suscripcion(cli)`.
  2. **Eliminar `os.environ` completo en `mmx` y acotar `Blender` (`A5`):** en `minimax_multimodal.py:117,297,347`, sustituir `dict(os.environ, ...)` por `entorno_cli_suscripcion("mmx")`; en `blender_estudio.py:1511`, usar `entorno_sandbox_minimo()`.
  3. **Ampliar DLP L1 (`E7`) y SAST (`E8`):** añadir patrones de redacción para `github_pat_`, `hf_`, `xoxb-`, `sk_live_`, `ya29.`, `glpat-`, `npm_`, `aws_secret_access_key=`, asignaciones `password=...`, IBAN y teléfonos de 10 dígitos; en `seguridad_sast.py`, detectar `Function(...)`, `window[expr]` dinámico, `from os import system/popen`, `__import__('os'|'subprocess')` y marcar `SyntaxError` en archivos `.py` auditados como hallazgo bloqueante (`HIGH`), documentando SAST explícitamente como defensa en profundidad (no frontera).
- **Prueba adversaria:** proyecto con `.claude/settings.json`, `.mcp.json`, `CLAUDE.md` y tokens `github_pat_...` / `hf_...` pasa por `G2+` y DLP L1 → `0` dotfiles en worktree, `0` `--trust-workspace` y `100 %` de tokens redactados.

---

### Bloque 2 · `P0/P1` · Flujos de Control del Núcleo, Concurrencia CAS, Migraciones y Causas Raíz de la Batería `15×4×3` (`B1`–`B9` + `#32` + `E15`)

#### `I15-2.1` · `Cancelar → Reanudar` Sin Carreras, Bloqueo Optimista Real en `Selector` y Fencing de Cola (`B1`, `B2`, `B8`)
- **Archivos:** `app/server.py`, `app/motor.py`, `app/cola.py`, `app/selector.py`, `app/estado.py`, `app/almacen/postgres.py`.
- **Acciones:**
  1. **`Cancelar → Reanudar` atómico (`B1`):** al cancelar una tarea con job `running`, marcar `cancel_requested=1` en el job y estado transitorio `cancelando` (o bloquear `POST /reanudar` con `HTTP 409` mientras exista un job `running` cuyo lease no haya terminado); en `motor.py`, antes de escribir `"Cancelada por el usuario"`, comprobar que el `job_id` del hilo sigue siendo el propietario vigente de la tarea.
  2. **Respetar CAS en `Selector` (`B2`, `selector.py:182-187`):** eliminar la sobreescritura ciega de `self.tarea` copiando `reciente["generation"]`; actualizar únicamente la columna `stage` si y solo si `status == 'ejecutando'` (o fusionar `gates_resueltos`/`status` desde BD y abortar con `ConflictoEstado` si la tarea dejó de pertenecer al worker).
  3. **Fencing de workers, reconciliación y spool (`B8`):** si `_renovar_lease` devuelve `0` filas actualizadas, activar bandera de aborto inmediato del worker por pérdida de lease; blindar el manejador `except` de `cola.py:471-487` para que nunca muera el hilo worker sin supervisor; en `estado.iniciar()`, no marcar `interrumpida` ninguna tarea que tenga un job en estado `queued` (además de `running` con `lease_until > now`); y proteger `postgres.drenar_spool()` con archivo `.lock` inter-proceso conservando en cuarentena eventos con `task_id` huérfano en vez de descartarlos en silencio.

#### `I15-2.2` · Gate HITL de Consenso Efectivo por Turno y Reintentos Durables Reales (`B3`, `B4`)
- **Archivos:** `app/motor.py`, `app/estado.py`, `app/selector.py`, `app/resiliencia.py`, `app/api/protocolos.py`, `app/index.html`, `app/ui.js`.
- **Acciones:**
  1. **Consenso HITL real (`B3`):** identificar cada gate con `f"consenso-t{turno}-r{ronda}"`; limpiar `gates_pendientes` y `gates_resueltos` en `estado.nuevo_turno()`; al reanudar tras resolución humana en `/gates/{gate_id}`, traducir `decision == "approved"` a veredicto efectivo `APROBADO` (completando el cierre del turno) y `decision == "rejected"` a `RECHAZADO` (entrando a `corregir()` o cierre rechazado), y exponer `usar_consenso` como selector opcional en petición/UI.
  2. **Propagación de causas transitorias para `retry_backoff` y `dead_letter` (`B4`):** añadir `codigos_causa: tuple[str, ...]` a `Fallo` cuando `Selector` lanza `Fallo("agotado", ...)` (`selector.py:341`), de forma que `resiliencia.es_error_transitorio_proveedor` reconozca fallos agregados de red/timeout/rate-limit y `cola.py` ejecute realmente los reintentos durables hasta `dead_letter`.

#### `I15-2.3` · Las 3 Correcciones Empíricas de la Batería `15×4×3` (`#32`), Veto Determinista Extendido y `G0/OCR` (`B5`, `B6`, `B7`, `#32.1..3`, `E15`)
- **Archivos:** `app/contratos.py`, `app/motor.py`, `app/verificacion.py`, `app/especiales.py`, `app/compuertas.py`, `app/turnos.py`, `evaluacion/ejecutar.py`, `evaluacion/gcp_oraculos.py`, `evaluacion/oraculos/C1.py`.
- **Acciones:**
  1. **Desbloqueo de `Cambios` (`C2–C5`) + Rechazo en `G1` de planes sin tests + Capturas post-validación (`#32.1`, `B7`):**
     - En `revisar_plan` (`G1`), exigir al menos una ruta de pruebas ejecutables cuando el plan crea o modifica código Python/JS/TS.
     - En `motor.corregir()`, permitir la creación controlada de rutas nuevas **únicamente si son archivos de pruebas** (`test*.py`, `pruebas*.py`, `*.test.{js,mjs,ts,tsx}`) cuando el proyecto heredado carecía de tests propios (eliminando los `7/11` abortos `(contrato) el corrector no admite rutas nuevas`).
     - En `selector.py:248-255`, ejecutar `validar(datos, schema)` y `comprobar(datos)` **antes** de `estado.guardar_captura(...)`, impidiendo persistir capturas corruptas.
  2. **Preservación acumulativa de `componentes` en informes multi-turno de `analisis` (`#32.2`):**
     - En la fusión incremental de `informe.json`, conservar las entradas previas de `componentes` cuyos archivos del proyecto sigan vigentes aunque el turno actual entregue un delta centrado en migración o concurrencia (resolviendo el fallo `3/3` de `A4` Turno 2).
  3. **Endurecimiento del veto determinista en Python, JS/TS, Web y Multimedia (`B5`):**
     - Pasar al diseñador de `or27_verificacion` las rutas/firmas planeadas del proyecto; validar por AST que toda suite independiente creada o reparada importe/referencie al menos un módulo del proyecto y contenga `>= 3` aserciones sustantivas (rechazando `assert True`, `assertTrue(True)` o funciones `test_*` vacías).
     - Extender `requerido_node` a `.js`, `.jsx` y `.tsx` y permitir que proyectos mixtos ejecuten **ambos** verificadores (`Python` + `Node`).
     - Consumir `estrategias.requiere_verificador_ejecutable` en entregas Web/3D exigiendo `G2-UI` / smoke HTTP exitoso antes de permitir `APROBADO`; y en `especiales.py` (`multimedia`), mapear `mmx:*` a `familia="minimax"` para exclusión real de juez e impedir `APROBADO` si solo se inspeccionó texto sin validar el binario real.
  4. **Blindaje `G0` + `OCR` en adjuntos (`B6`):**
     - Bloquear o degradar `P1 -> P0` cuando un adjunto contenga PII o inyección detectada; tratar PDFs sin texto extraíble (`0` caracteres con páginas `>= 1`) como `contiene_sensibles=True` preventivo antes de cualquier envío externo, pasar obligatoriamente el texto devuelto por `mistral_ocr` por `redactar_pii_y_secretos_l1` + `analizar_riesgo_prompt` antes de incorporarlo al turno, y registrar explícitamente errores de L2 en vez de `except Exception: pass` (`compuertas.py:259`).
  5. **Robustez del evaluador vivo y presupuesto Nivel 5 (`#32.3`, `E15`):**
     - En `evaluacion/ejecutar.py`, capturar `KeyboardInterrupt` y fallos de workers cancelando futuros pendientes y volcando siempre `resumen.json` / `resumen.md` parciales; descontar espera de cola de contenedores respecto del timeout del turno; subir el timeout de `evaluacion/gcp_oraculos.py` a `300 s`; y corregir `evaluacion/oraculos/C1.py:8` para no exigir `Decimal` donde el enunciado pide números estándar.

#### `I15-2.4` · Motor de Migraciones Transaccional Real (`B9`)
- **Archivos:** `app/almacen/migraciones.py`, `app/eventos.py`, `app/almacen/schema_postgres.sql`.
- **Acciones:**
  1. Saltar cualquier migración cuya `version` ya figure en `schema_migrations` (`if version in aplicadas_previas: continue`), ejecutando cada migración pendiente dentro de una transacción atómica con bloqueo (`BEGIN IMMEDIATE` en SQLite / `pg_advisory_xact_lock(270015)` en Postgres) para que dos procesos simultáneos jamás produzcan `IntegrityError`.
  2. Añadir la migración `0007_corridas_empresa_modo_degradado` sobre el nombre real de tabla `corridas_empresa` (sin tocar `app/empresas_*.py`), trasladar los `ALTER TABLE` residuales de `eventos.py:86-90` al motor versionado y alinear la definición de `captures.manifest` entre esquema inicial y migración.

---

### Bloque 3 · `P1` · Exactitud Contable FinOps, Guardas SQL *Fail-Closed* y Aislamiento Multi-Tenant (`C1`–`C5`)

#### `I15-3.1` · Cero Umbrales/Topes Fijos en Código y Metadatos por Entrada en el Catálogo (`C1`, `C2`)
- **Archivos:** `inventario/precios_modelos.json`, `inventario/comprobar.py`, `app/finops.py`, `app/verificar_finops.py`, `evaluacion/kaggle_benchmarks_bridge.py`, `app/gobierno_claves.py`, `app/api/gobierno.py`, `app/minimax_multimodal.py`, `app/finops_conciliacion.py`, `app/e2b_integracion.py`, `app/modal_integracion.py`, `app/openai_api.py`, `app/tavily_integracion.py`. *(Excluido `app/empresas_corporativo.py` por congelamiento de `#empresas`)*.
- **Acciones:**
  1. Trasladar al catálogo JSON todos los topes, presupuestos diarios por defecto (`max_daily_usd`), tolerancias de conciliación, umbrales porcentuales y fallbacks `.get(..., 1.0)` de esos módulos.
  2. Añadir `fecha_vigencia` y `fuente_oficial_url` obligatorias por proveedor/familia y para el tipo de cambio `MXN -> USD` (fallando cerrado si falta la tasa en vez de usar `1.0`), activando su verificación estricta por defecto en `inventario/comprobar.py`.
  3. Ampliar la auditoría AST de `app/verificar_finops.py` para inspeccionar también valores por defecto de argumentos de función, llamadas `.get(clave, numero)` y kwargs con semántica monetaria/cuota (`*_usd`, `*_quota*`, `*_limit*`, `*_tope*`, `*_creditos*`) en todo el código no congelado.

#### `I15-3.2` · Aritmética Exacta en Codex/E2B, Modelos Desconocidos y Ahorro Neto Honesto (`C3`)
- **Archivos:** `app/finops.py`, `app/e2b_integracion.py`.
- **Acciones:**
  1. En **Codex** (`finops.py:577-593`), no volver a sumar `reasoning_output_tokens` cuando `output_tokens` ya lo incluye.
  2. En **E2B**, contabilizar únicamente el consumo real contra la bolsa/tarifa de E2B sin maximizarlo contra Cloud Run y sin sumarlo en `gcp_bruto_usd` (evitando contaminar la conciliación BigQuery FOCUS).
  3. Marcar `token_source="estimated"` en `Cohere`, `Wolfram`, `Deepgram`, `Groq` y `Cerebras` cuando no devuelvan conteo exacto; ante un modelo no catalogado, registrar `familia="desconocida"` + evento `FINOPS_UNCATEGORIZED_MODEL` en vez de imputarlo silenciosamente a `gemini`; y separar en `/api/finops/resumen`: `api_lista_equivalente_usd`, `costo_suscripciones_mensual_declarado_usd` y `ahorro_neto_real_usd`.

#### `I15-3.3` · Guarda y Reserva Transaccional Única en SQL *Fail-Closed* para Conectores (`C4`)
- **Archivos:** `app/finops.py` y conectores `cerebras`, `cohere`, `e2b`, `fred`, `groq`, `nvidia_nim`, `tavily`, `tiingo`, `wolfram`, `upstash`, `mistral_ocr`.
- **Acciones:**
  1. Centralizar todas las guardas de cuota de terceros en una única función `finops.verificar_y_reservar_cuota_conector(...)` que ejecute `SELECT COALESCE(SUM(...), 0)` / `COUNT(*)` directo en SQL dentro de una transacción con bloqueo (`BEGIN IMMEDIATE` / advisory lock) sobre la base activa real (`db.DB`, corrigiendo la referencia estática a `datos/tareas.sqlite` en Upstash y Mistral OCR) e inserte la reserva antes de liberar el lock.
  2. Aplicar semántica **`fail-closed`** estricta: cualquier excepción de almacenamiento devuelve `permitido=False`.
- **Prueba adversaria:** `12` hilos simultáneos solicitan ejecución cuando resta `1` unidad de cuota → exactamente `1` hilo obtiene `permitido=True` y `11` reciben bloqueo limpio.

#### `I15-3.4` · Aislamiento Multi-Tenant Fuera de `/api/tareas` y Anti-Recursión HMAC (`C5`)
- **Archivos:** `app/api/salud_finops.py`, `app/api/gobierno.py`, `app/api/conectores.py`, `app/api/protocolos.py`, `app/gcp_preview.py`, `app/server.py`. *(Sin tocar `app/api/empresas.py`)*.
- **Acciones:**
  1. Con una Virtual API Key de `tenant-a`: filtrar/restringir automáticamente `GET /api/finops/resumen`, `/api/finops/showback` y `/api/memoria-episodica/*` exclusivamente a `tenant_id == "tenant-a"` (rechazando con `HTTP 403` si pide `?tenant_id=tenant-b`), aplicar `rpm_limit` y `max_daily_usd` de la Virtual Key también en endpoints de conectores, y exigir en `:8766/preview/{tid}/` un ticket HMAC efímero emitido al propietario del `tid` (bloqueando acceso cruzado entre tenants).
  2. Sustituir la cabecera anti-recursión voluntaria por un token HMAC firmado por el proceso padre e inyectado en el entorno de subagentes, verificado en el middleware para **todas** las mutaciones `/api/*`.

---

### Bloque 4 · `P1/P2` · Verdad de Evidencia en Evaluación (`A6`), Hermeticidad `55/55` (`E12`–`E14`) y Panel `#gobierno` (`E10`, `E11`)

#### `I15-4.1` · Hermeticidad Garantizada de Suites (`55/55`), Runner Estricto y Pruebas Atómicas (`E12`, `E13`, `E14`)
- **Archivos:** `app/ejecutar_pruebas.py`, `app/verificar_federacion_frontera.py`, `app/verificar_iteracion_14.py`, nueva prueba JS.
- **Acciones:**
  1. En `app/ejecutar_pruebas.py`, ejecutar los workers offline bajo un entorno higienizado determinista (`OR27_TEST_HERMETIC=1`, sin depender de credenciales personales del host) y fijar explícitamente `vibe_tiene_suscripcion` en `verificar_federacion_frontera::test_07` (probando ambas ramas: suscripción plana `mistral_vibe` y PAYG `mistral_api_key_payg`), llevando `app.ejecutar_pruebas` a **`55/55` herméticos** (más la nueva Suite #56 → **`56/56`**). Añadir subcomando informativo `python -X utf8 -B -m app.finops --auditar-suscripciones` para inspeccionar el estado real de `vibe` y demás CLIs en la máquina.
  2. Hacer que `ejecutar_pruebas.py` falle cerrado si una suite no imprime `"Ran N tests"` con `N >= 1`, si todos sus tests fueron `skipped` en perfil offline, o si excede el timeout global.
  3. Desglosar las macro-pruebas de `verificar_iteracion_14.py` en sub-tests enfocados sin aserciones frágiles sobre prosa de `.md`, y añadir una suite rápida con `node --test` que ejercite funciones puras de `app/ui.js` (deduplicación SSE, formateo de SLOs/gobierno y escapado HTML).

#### `I15-4.2` · Semillas E2E Reales, Oráculos `A1–A5` Anti-Placebo y Nomenclatura Honesta (`A6`)
- **Archivos:** `evaluacion/eval_gate.py`, `evaluacion/semillas_negativas.py`, `evaluacion/confiabilidad_mast.py`, `evaluacion/resumir.py`, `evaluacion/oraculos/comun.py`, `evaluacion/oraculos/A1.py`..`A5.py`.
- **Acciones:**
  1. Renombrar en salidas y reportes `eval_gate` y `confiabilidad_mast` a lo que realmente verifican (*Compuerta Offline de Contratos/Guardas* y *Simulación Determinista de Resiliencia de Arnés*), separándolos explícitamente de la evidencia empírica con modelos vivos (`20261227-095007-efd1c6`).
  2. Añadir en `semillas_negativas.py` **semillas negativas y positivas que atraviesen el flujo completo `dictaminar()`** con respuestas grabadas de modelos (calculando precisión, FPR/FNR e intervalo de confianza Clopper-Pearson al 95 %).
  3. Reescribir la verificación estructural en `evaluacion/oraculos/comun.py` y `A1.py..A5.py` para exigir **correspondencia hallazgo-por-defecto**: cada defecto sembrado del caso debe aparecer en un ítem distinto de `hallazgos` citando el archivo afectado, el mecanismo concreto del fallo y severidad/evidencia no negada (rechazando frases placebo como `"todo está perfecto"` / `"sin defectos"` aunque incluyan las palabras clave en `resumen`).
  4. En `evaluacion/resumir.py`, etiquetar por separado *corridas completas congeladas sin selección* frente a *consolidados históricos multi-corrida*.

#### `I15-4.3` · Reparación Real del Panel `#gobierno` y Unificación de Carriles/CSP en Frontend (`E10`, `E11`)
- **Archivos:** `app/ui.js`, `app/api/salud_finops.py`, `app/index.html`, `app/server.py`, `app/guia_datos.js`. *(Sin tocar `app/empresas_ui.js`)*.
- **Acciones:**
  1. Cambiar `api("mcp")` por `api("mcp/estado")` en `app/ui.js:2596`; calcular y devolver `slos: {disponibilidad_pct, burn_rate_1h, ventana_eventos}` reales desde `salud_finops.py`; y cuando cualquier petición del panel `#gobierno` falle, renderizar `"No disponible (error HTTP)"` en lugar de mostrar `"100 % · Saludable"` o `"Protegido IAM"`.
  2. Añadir botón/paginación para historiales de `>500` eventos en `ui.js`, servir `CARRILES_CANONICOS` desde `/api/salud` / `/api/capacidades` como única fuente de verdad para `index.html`, `ui.js` y `guia_datos.js`, e inyectar `Content-Security-Policy` propia para la aplicación principal en `:8765`.

---

### Bloque 5 · `P2` · Operación Fuera de OneDrive, Scripts `.ps1` Seguros, Dependencias con Lockfile y Desacoplamiento (`E1`–`E5`, `E16`–`E18`)

#### `I15-5.1` · Almacenamiento Operativo y Secretos Locales Fuera de OneDrive (`E1`)
- **Archivos:** `app/estado.py`, `app/memoria.py`, `iniciar_or27_cloud.ps1`, herramienta CLI de migración local.
- **Acciones:**
  1. Soportar `OR27_DATA_DIR` y, cuando el workspace resida bajo una ruta sincronizada por `OneDrive` en Windows, permitir migrar y operar `orquestador.sqlite`, `memoria.sqlite` y variables locales desde `%LOCALAPPDATA%\OR27\datos\` (con utilidad idempotente `python -X utf8 -B -m app.estado --migrar-fuera-onedrive` con backup verificado por SHA-256 y advertencia explícita en `/api/salud` si detecta bases WAL o `.env.local` activos dentro de OneDrive).

#### `I15-5.2` · Control de Errores en PowerShell, Transparencia de Costo en Reposo y Limpieza Cloud (`E2`, `E3`, `E4`)
- **Archivos:** `iniciar_or27_cloud.ps1`, `detener_or27_cloud.ps1`, `app/gcp_preview.py`.
- **Acciones:**
  1. En `iniciar_or27_cloud.ps1` y `detener_or27_cloud.ps1`, activar `$ErrorActionPreference = "Stop"`, comprobar `$LASTEXITCODE -ne 0` tras cada llamada a `gcp_provision` / `gcloud` y abortar con mensaje de error real sin arrancar Uvicorn si Cloud SQL falló ni imprimir `"detenida limpiamente"` si el parcheo falló.
  2. Documentar con exactitud en scripts y docs que `activationPolicy=NEVER` elimina el cargo por hora de vCPU/RAM de Cloud SQL dejando únicamente el almacenamiento SSD/backups (~`$1.70–$3/mes`, cubierto por créditos GCP cuando están vigentes) (`E3`).
  3. Añadir paginación completa y borrado efectivo de ramas efímeras Neon y prefijos temporales Upstash Redis en `gcp_preview.recolectar_previews_expirados()` (`E4`).

#### `I15-5.3` · Dependencias Completas + Lockfile + Postgres en CI + Consolidación de Conectores (`E5`, `E16`, `E17`, `E18`)
- **Archivos:** `requirements.txt`, `requirements-extra.txt`, `requirements.lock`, `pyproject.toml`, `.github/workflows/ci.yml`, `runner/polyglot/Dockerfile`, nuevo `app/conectores_comun.py`.
- **Acciones:**
  1. Declarar todas las dependencias importadas (`playwright`, `wasmtime`, `e2b`, `e2b-desktop`, `modal` en `requirements-extra.txt` / `[project.optional-dependencies]`), generar `requirements.lock`, actualizar `.github/workflows/ci.yml` para instalar desde `requirements.txt`, añadir un job con servicio `pgvector/pgvector:pg16` que ejercite `repositorio_pg.py` y `migraciones.py` sobre PostgreSQL real, y fijar `python:3.13-slim-bookworm` por digest verificable (`E5`).
  2. Crear `app/conectores_comun.py` extrayendo la custodia DPAPI, cliente HTTP con timeout/anti-SSRF y limitadores de ventana deslizante repetidos en los conectores `*_integracion.py` (`E17`, sin tocar `app/empresas_*.py`).
  3. Limpiar o aislar explícitamente el código sin llamador (`E18`): retirar funciones muertas internas no usadas o conectar `aplicar_parches_archivos` en `corregir()` con fallback seguro, marcar `anthropic_api.py` / `openai_api.py` como adaptadores batch opt-in documentados y encapsular los módulos históricos de Azure v4 bajo bandera explícita de legado.

---

### Bloque 6 · `P2/P3` · Coherencia Documental Verificable, `ADR-048`, Suite Adversaria #56 y CI Remoto (`E19`, `E20`)

#### `I15-6.1` · Sincronización Documental Exacta y Limpieza de Raíz (`E19`, `E20`)
- **Archivos:** `app/mcp_servidor.py`, `app/index.html`, `README.md`, `MEMORIA_DISENO_OR27.md`, `RECORDATORIO_SESION.md`, `evaluacion/README.md`, `docs/planes_historicos/`.
- **Acciones:**
  1. Sustituir las 4 cadenas fijas `"OR27 v6.0"` / `"6.1.0"` en `app/mcp_servidor.py` por `app.__version__` (`"7.1.0"`).
  2. Alinear en `README.md`, `MEMORIA_DISENO_OR27.md`, `app/index.html` y `evaluacion/README.md`: versiones exactas de modelos Claude (`5.5` vía Antigravity Ultra vs. `5.6` vía Claude CLI según catálogo real), conteo exacto de carriles y familias (documentando qué es `codebuddy`), topología real (*Plano de control local de nodo único en Windows + Cómputo/Persistencia GCP*), actualización de la apertura de `RECORDATORIO_SESION.md` y de `evaluacion/README.md` (`OraculosGCP`), y nota explícita de que **`#empresas` se mantiene congelado como módulo demostrativo/experimental `v7.0.0`**.
  3. Mover los planes históricos `PLAN_ITERACION_4.md` .. `PLAN_ITERACION_14.md` a `docs/planes_historicos/` (actualizando enlaces) para reducir el ruido de 30 `.md` en la raíz (`E20`).

#### `I15-6.2` · Suite #56 `app/verificar_iteracion_15_adversaria.py` y Compuerta Final
- **Verificación obligatoria al cierre:**
  - `git diff --name-only` confirma **`0` archivos modificados** en `app/empresas_*.py`, `app/empresas_ui.js` y `app/api/empresas.py`.
  - `node --check` en los 3 archivos `.js` + tests unitarios JS de `ui.js` en verde.
  - `python -X utf8 -B inventario/comprobar.py`, `evaluacion.eval_gate` y `evaluacion.confiabilidad_mast` en verde.
  - **`56/56` suites offline 100 % herméticas en verde (`0` fallos incluso en máquinas con credenciales reales)** + `--perfil integracion` en verde.
  - *(Bajo autorización expresa del usuario)* `git push origin main` para validar el workflow completo de GitHub Actions en Ubuntu (con Postgres 16) y Windows.

---

## 3. Orden de Ejecución y Commits Atómicos Propuestos

| Orden | Bloque | Alcance resumido | Commit local previsto |
|---:|---|---|---|
| **1** | **Bloque 1 (`P0`)** | `event_log` sin `v1` + DPAPI + ancla anti-truncamiento, auth/admin positiva sin bypass CSRF, `CLONE_NEWNET` en runner, `G2+` sin dotfiles/`--trust-workspace`, DLP/SAST | `fix(p0-seguridad): cadena event_log infalsificable, auth admin positiva, red runner y confinamiento G2+` |
| **2** | **Bloque 2 (`P0/P1`)** | `Cancelar -> Reanudar`, CAS en `Selector`, gate consenso HITL, reintentos durables, 3 fixes empíricos `#32` (`Cambios`, `A4 T2`, `N5` timeout), veto `B5`, `G0/OCR` y migraciones `B9` | `fix(nucleo-flujos): concurrencia CAS, consenso HITL, migraciones transaccionales y fixes bateria k=3` |
| **3** | **Bloque 3 (`P1`)** | `0` topes/umbrales fijos en código + AST ampliado, aritmética Codex/E2B/ahorro neto, guarda SQL única *fail-closed* y multi-tenant transversal | `fix(finops-multitenant): exactitud Codex/E2B, reserva SQL fail-closed y aislamiento tenant transversal` |
| **4** | **Bloque 4 (`P1/P2`)** | Hermeticidad `55/55` (`verificar_federacion_frontera`), runner estricto, semillas E2E, oráculos `A1–A5` anti-placebo y reparación de `#gobierno` UI | `fix(evaluacion-ui): suites 100% hermeticas, oraculos A1-A5 anti-placebo y salud real en #gobierno` |
| **5** | **Bloque 5 (`P2`)** | Soporte `OR27_DATA_DIR` fuera de OneDrive, control de errores en `.ps1`, GC Neon/Redis, lockfile + Postgres en CI y `conectores_comun.py` | `chore(operacion-ci): soporte datos fuera de OneDrive, scripts ps1 seguros, lockfile y Postgres CI` |
| **6** | **Bloque 6 (`P2/P3`)** | Sincronización documental, archivo de planes históricos, `ADR-048`, Suite #56 adversaria (`56/56`) y cierre `OR27 v7.1.0` | `docs(v7.1.0): coherencia documental verificada, ADR-048 y suite adversaria #56` |

---

## 4. Backlog Congelado de `#empresas` (NO TOCAR en Iteración 15)

Por instrucción explícita del usuario (*"las empresas por el momento no les muevas nada"*), los siguientes puntos de [MEJORAS_REVISION_PROFUNDA_2026-12-27.md](MEJORAS_REVISION_PROFUNDA_2026-12-27.md) quedan preservados sin modificación alguna hasta futura orden:

- **`A4`:** desajuste de literales `sintesis_armonica_local_48khz` / `motor_voces` y propagación de `modo_degradado` en `app/empresas_gemelas.py` y talleres.
- **`D1`–`D10`:** votos fallback por familia y llamada `buscar_obras_openalex` en `empresas_prospectiva.py` (`D1`, `D2`), métricas/rituales constantes en modo plantilla (`D3`), verificación real de citas bibliográficas (`D4`), guiones condicionados en talleres editoriales (`D5`), encuadre completo de bits `CAN-FD` en taller cockpit (`D6`), parametrización adicional de mallas Blender (`D7`), medición real de LUFS/SynthID/resolución en talleres (`D8`), partición de `ejecutar_flujo_corrida` (`D9`) y guarda de estado/rol en `/api/empresas/corridas/{id}/reanudar` (`D10`).
- **Subpuntos colaterales en archivos de `#empresas`:** umbral `20 %` en `app/empresas_corporativo.py:1231` (`C1`), filtro `tenant_id` en `app/api/empresas.py` (`C5`) y doble canal SSE + polling `900 ms` en `app/empresas_ui.js` (`E11`).
