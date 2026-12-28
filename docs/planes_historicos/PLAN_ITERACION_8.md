# Plan de Iteración 8 · Las 10 Mejoras de Valor Real en OR27 (v6.1 · Costo Incremental \$0.00)

**Fecha:** 2026-12-25  
**Estado:** Aprobado por el usuario — En ejecución  
**Versión objetivo:** **OR27 v6.1** (`ADR-035`)  
**Invariantes obligatorios (`AGENTS.md`):**
1. **Cero secretos y cero PII** en código, pruebas, artefactos y logs.
2. **No limitar Google AI Ultra 20x en operación diaria:** `modo_predeterminado` en `inventario/precios_modelos.json` permanece intacto en `simulacion_paralela`.
3. **Cero precios fijos en código:** todas las tarifas y guardas FinOps viven únicamente en `inventario/precios_modelos.json`.
4. **Compatibilidad total y CI en verde:** preservar el 100 % de las 43 suites existentes y sumar la **Suite #44 (`app/verificar_iteracion_8.py`)** manteniendo en verde `node --check app/ui.js`, `node --check app/empresas_ui.js`, `python -X utf8 -B -m evaluacion.eval_gate` y `python -X utf8 -B -m app.ejecutar_pruebas`.

---

## Mapa de las 10 Mejoras y Arquitectura de Implementación

### Etapa 1 · Infraestructura y Arranque Instantáneo Cloud SQL
- **Mejora #3 · Arranque en `<2 s` y auto-verificación de esquema PostgreSQL (`app/almacen/postgres.py`, `app/gcp_provision.py`, `iniciar_or27_cloud.ps1`):**
  - `postgres.tablas_requeridas_esquema()` extrae dinámicamente todas las tablas calificadas (`orquestador.*`, `memoria.*`) de `app/almacen/schema_postgres.sql`.
  - `gcp_provision.controlar_sql(True)` consulta primero `sql instances describe`: si la instancia ya está en `state == "RUNNABLE"` y `activationPolicy == "ALWAYS"`, omite `gcloud sql instances patch` (reduciendo ~12–15 s a `<2 s`).
  - Nueva operación `python -X utf8 -B -m app.gcp_provision sql-ready` invocada por `iniciar_or27_cloud.ps1`: asegura que Cloud SQL esté encendida y comprueba `postgres.tablas_existen_pg(*tablas_requeridas_esquema())`; únicamente si falta alguna tabla nueva dispara `postgres.aplicar_esquema_admin_gcp()` de forma automática antes de levantar Uvicorn.

### Etapa 2 · Núcleo de Orquestación: Paralelismo DAG, Parches Quirúrgicos, Steering/SOPs y Streaming Real
- **Mejora #2 · Ejecución paralela de olas del DAG en `producir()` y parches quirúrgicos `SEARCH/REPLACE` en `corregir()` (`app/compuertas.py`, `app/contratos.py`, `app/motor.py`):**
  - `compuertas.niveles_topologicos_dag(pasos)` agrupa pasos acíclicos en olas topológicas y subdivide cualquier par que comparta rutas de salida para garantizar escrituras disjuntas libres de condiciones de carrera.
  - `motor.producir()` ejecuta en paralelo (`ThreadPoolExecutor`) las llamadas de inferencia de pasos independientes dentro de una misma ola y persiste `conservar()` + `db.actualizar()` en orden determinista en el hilo coordinador.
  - `contratos.expandir_bloques_search_replace(contenido_base, contenido_propuesto)` permite que `motor.corregir()` acepte tanto archivos completos como bloques quirúrgicos exactos `<<<<<<< SEARCH ... ======= ... >>>>>>> REPLACE`, validando coincidencia exacta y sintaxis AST Python antes de guardar (sin romper el JSON Schema `ENTREGA` de los 9 CLIs).
- **Mejora #8 · Interceptores *Just-in-Time Steering* (`verbo guide`) y Auditor `Agent SOPs` RFC 2119 (`app/compuertas.py`, `app/motor.py`, `app/empresas_gemelas.py`):**
  - `compuertas.evaluar_intervencion_compuerta(...)` formaliza decisiones tipadas (`proceed`, `deny`, `guide`, `confirm`, `transform`).
  - `compuertas.generar_steering_just_in_time(...)` inyecta micro-guías correctivas (`<= 600 B`, *Zero Context Bloat*) solo en rondas de corrección (`ronda >= 2`) cuando detecta patrones específicos (`/healthz`, herencia CSS/SVG, errores de fórmula Excel `#REF!/#DIV/0!`, hallazgos `G2-Sec` o ausencia de pruebas).
  - `compuertas.auditar_clausulas_sop_rfc2119(reglas_sop, archivos)` valida cláusulas normativas `MUST` / `MUST NOT` / `SHOULD` sobre los entregables.
- **Mejora #6 · Streaming incremental de razonamiento y avance en vivo (`MODEL_CALL_CHUNK` SSE en `app/eventos.py`, `app/proveedores.py`, `app/ui.js`):**
  - Alta de `MODEL_CALL_CHUNK` en `eventos.TIPOS_EVENTO`.
  - Lectura incremental por hilo en `proveedores.ejecutar_proceso_cli()` para emitir fragmentos sanitizados por DLP L1 (con *throttling* `>= 350 ms` para no saturar `event_log`) mientras los CLIs generan salida, reflejándolos al instante en la consola y estado en vivo de `app/ui.js`.

### Etapa 3 · Verificación Políglota/Visual `G2` y Modo Analítico `CodeAgent`
- **Mejora #4 · `G2-UI` visual real con navegador headless, auditoría de contraste CSS/SVG y captura `.png` (`app/verificacion_ui_preview.py`, `app/server.py`):**
  - `auditar_contraste_y_svg_legible(html)` detecta estáticamente herencia peligrosa de `stroke` oscuro sobre `<text>` SVG y choques severos de contraste texto/fondo.
  - `ejecutar_navegador_headless_g2_ui(url_segura, ...)` integra Playwright Chromium headless (cuando está disponible en el entorno, con degradación limpia al inspector HTTP/DOM) bloqueando por intercepción `page.route` cualquier petición fuera de `http://127.0.0.1:8765/preview/{id}/` (anti-SSRF dentro del navegador), capturando `console.error`, `pageerror`, estado de `<canvas>` WebGL y guardando captura verificada `g2_ui_preview.png` en la tarea.
- **Mejora #5 · Pruebas `G2-Test` políglotas para `Node.js / TypeScript` (`app/verificacion.py`, `app/motor.py`):**
  - Descubrimiento y ejecución aislada sin red (`NODE_OPTIONS` limpio, directorio temporal aislado, timeout estricto) de suites `*.test.js`, `*.test.mjs`, `*.test.ts` usando `node --test` (y `--import tsx` o `--experimental-strip-types` nativo de Node 22+), además de extracción de firmas públicas JS/TS y generación de suite ciega `or27_verificacion.test.mjs` para proyectos puramente Node/TS.
- **Mejora #7 · Modo `CodeAgent` analítico compuesto de 1 turno sobre `E2B` / `Modal` / Sandbox (`app/code_agent.py`, `app/server.py`):**
  - Empaqueta conjuntos de datos sanitizados en `/input` (con confinamiento automático a runner local/GCP si `contiene_sensibles=True`), sintetiza un único programa analítico autocontenido, lo ejecuta en una sola corrida aislada (`e2b_sandbox` `<150 ms` → `modal_gpu` → runner local/GCP) y valida sus salidas tabulares/gráficas con `G2` (`POST /api/code-agent/ejecutar`).

### Etapa 4 · Evolución de `#empresas`: Cola Durable, Paralelismo Real y Síntesis de Dominio
- **Mejora #1 · Producción enriquecida por LLM, olas paralelas y cola durable en `#empresas` (`app/cola.py`, `app/empresas_gemelas.py`, `app/server.py`):**
  - `cola.DespachadorDurable` soporta `kind="ejecutar_corrida_empresa"` para que las corridas asíncronas y reanudaciones de la Silla del CEO sobrevivan reinicios/reloads de Uvicorn sobre `orquestador.jobs`.
  - `ejecutar_flujo_corrida()` agrupa departamentos consecutivos con el mismo `paralelo_grupo` (ej. `5A` Kimi + `5B` DeepSeek, o `3A` Arte + `3B` Sonido) y los ejecuta concurrentemente con `ThreadPoolExecutor`, protegiendo la escritura de eventos y base de datos con candado por corrida.
  - Cuando operan LLMs frontera en vivo (fuera de `OR27_EMPRESAS_MODO_OFFLINE=1`), los departamentos producen propuestas de producto, diferenciadores, estructuras de precios, escenas interactivas y criterios SOP adaptados al dominio real del encargo, inyectándolos directamente en las maquetas HTML, el Showroom, el Colorscript SVG, el `storyboard_2k.json` y las hojas Excel `.xlsx`.

### Etapa 5 · Auto-Optimización `DSPy GEPA`, Vista `#gobierno` y Protocolo `ACP`
- **Mejora #9 · Optimizador reflexivo de prompts estilo `DSPy GEPA` con `Kaggle Benchmarks` (`evaluacion/optimizar_prompts_gepa.py`, `app/server.py`):**
  - Motor de evolución reflexiva de instrucciones con selección en frontera de Pareto (`tasa_exito` vs. `tokens` vs. `seguridad_eval_gate`), validación obligatoria contra `evaluacion.eval_gate` antes de aceptar cualquier candidato y compilación directa a tareas `@kbench.task` bajo la guarda gratuita `\$9.50/día · \$95/mes` de `Kaggle AI Models` (`GET /api/evaluacion/gepa`).
- **Mejora #10 · Vista visual `#gobierno` en el Frontend + Adaptador `ACP` (`Agent Client Protocol`) (`app/mcp_servidor.py`, `app/server.py`, `app/index.html`, `app/style.css`, `app/ui.js`):**
  - Transporte dual `ACP` (`--acp` por `stdio` y `POST /api/acp` autenticable con `or27_vk_*`), soportando `initialize`, `session/new`, `session/prompt`, `session/load` y `session/cancel` bajo el escudo anti-recursión `OR27_SUBAGENTE_INTERNO=1` y respeto estricto de HITL `P2`.
  - Nueva vista `#gobierno` en la interfaz web para gestionar Virtual API Keys (`emitir`, `rotar` con ventana de gracia, `revocar`), auditar matemáticamente la cadena hash Merkle SHA-256 de cualquier tarea en 1 clic, inspeccionar `credential_audit_log` y visualizar SLOs, Circuit Breakers y estado `MCP + ACP`.
