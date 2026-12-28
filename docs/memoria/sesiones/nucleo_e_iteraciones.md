# Historial de sesiones · Núcleo e iteraciones

> Parte de la memoria viva de OR27. Índice: [MEMORIA_DISENO_OR27.md](../../../MEMORIA_DISENO_OR27.md).


**Estado final de la iteración 4: completada.** El plan está en [PLAN_ITERACION_4.md](../../../docs/planes_historicos/PLAN_ITERACION_4.md) y la guía actualizada en [README.md](../../../README.md). El servidor y Docker quedaron detenidos al finalizar. Para retomar, abrir una sola instancia con `python -m uvicorn app.server:app --host 127.0.0.1 --port 8765` y, si hacen falta pruebas Docker, iniciar Docker Desktop.

## Objetivo cumplido

OR27 permite proyectos iterativos de análisis, modificación y creación, conservando chat, archivos, pruebas y contexto entre sesiones. El usuario pidió planes guardados antes de implementar, trabajo en español, pruebas reales y cuidado constante con la RAM.

## Implementación entregada

- **Chat persistente.** Tablas `messages`, `turns`, `snapshots` y `decisions`. `POST /api/tareas/{id}/mensajes` conserva el ID; Reanudar recupera infraestructura y Nuevo intento crea otra tarea.
- **Versiones.** Registros inmutables, descargas históricas y migración de tareas antiguas. «Vuelve a la primera versión» o «revierte al turno N» carga ese snapshot y verifica hashes antes de generar.
- **Proyectos.** Hasta 500 archivos UTF-8/5 MiB separados del mensaje, base inmutable y estado acumulado. La carpeta original no se modifica. Compatibilidad con paquete textual anterior.
- **Pruebas reales.** Detección de `test*.py` y `pruebas*.py`, Docker sin red, proyecto de solo lectura, 256 MiB y corrección tras fallos. Cero pruebas descubiertas se registra como falta de evidencia.
- **Memoria.** `datos/memoria.sqlite` derivado y reconstruible, fragmentación estructural, hashes, vigencia, FTS5 y RRF. Los prompts incluyen los dos turnos recientes y recuperación de restricciones tempranas.
- **Embeddings.** `fastembed==0.10.0`, `sqlite-vec==0.1.9`, modelo `intfloat/multilingual-e5-small` con ONNX `qint8_avx512_vnni`, 384 dimensiones. Trabajador efímero, un hilo, lotes de cuatro y bloqueo global. Pico medido: 481,4 MiB; la variante sin cuantizar llegó a 912,7 MiB y se descartó para uso normal.
- **Interfaz.** Historial, compositor en la misma tarea, carpetas, pruebas, memoria y versiones. Capturas en `datos/interfaz-v4.png` y `datos/interfaz-v4-movil.png`.

La arquitectura está en [MEMORIA_SEMANTICA.md](../../../MEMORIA_SEMANTICA.md). El ejecutor y la reanudación están documentados en [evaluacion/README.md](../../../evaluacion/README.md).

## Al retomar

Priorizar análisis de A4/A5 y el cierre de N5 si se busca mejorar la tasa funcional. Revisar también los falsos rechazos del revisor interno frente a oráculos. No ejecutar otra batería completa sin confirmar explícitamente cuota y RAM. El modelo local se descarga solo con `python -X utf8 -B -m app.memoria_worker --db datos/memoria.sqlite --instalar`; después funciona sin red.

## Análisis añadido · evolución del orquestador

La investigación de patrones, la revisión adversarial con Codex/Claude y la clasificación detallada de las nueve discrepancias están en [Analisis_orquestador_2026-12-14.md](../../../Analisis_orquestador_2026-12-14.md). La dirección recomendada es un arnés de incrementos verificables con recuperación transaccional ligera; DAG, paralelismo, leases distribuidos y selección adaptativa quedan condicionados a evidencia.

La inspección detallada cambió la lectura inicial de las métricas: A4/3 es un falso aprobado real; C1/1 y C1/2 son falsos rechazos históricos por descubrimiento de pruebas; A4/1 es principalmente léxico; N5/4 es un artefacto de la batería que reanudó el turno 3 y lo guardó como turno 4; A1/4, A3/4, A5/4 y C5/4 son rechazos defendibles por defectos que el oráculo no cubre. No se debe optimizar el revisor para eliminar indiscriminadamente las nueve discrepancias.

Primer paso completado: seis regresiones con correcciones — snapshot vigente con historial por generación, recuperación de captura sin repetir inferencia, doble reclamo mediante CAS, resultado tardío sin sobrescritura, archivo de pruebas explícito y reanudación de la batería con el índice correcto. Detalles en la sección 10 del análisis enlazado.

Validación: 56 comprobaciones superadas (`app.verificar` 10, v4 9, v3 13, audio 3, memoria 12, banco 6 y Docker real 3), inventario y sintaxis web. No se consumió inferencia nueva. Las dos pruebas de embeddings no se ejecutaron porque la RAM libre quedó por debajo del umbral y activó `memoria_diferida`; no se bajó el umbral ni se contaron como éxito. Docker se arrancó para los controles y se detuvo después.


## Trabajo futuro · Paralelización controlada de comprobaciones independientes · 16 de diciembre de 2026

El usuario pidió guardar esta propuesta para ejecutarla más adelante. **Estado: pendiente de una orden explícita de implementación y de autorización de inferencia.** No forma parte del hito de validación actual y no debe activarse durante la batería en curso.

### Arquitectura actual confirmada

OR27 ya delega roles especializados —planificador, productor, diseñador de verificación y revisor— con revisión independiente, corrección acotada y fallback secuencial entre proveedores. Dentro de una tarea, la planificación, producción, fragmentos, pruebas y revisión son secuenciales. El servidor admite dos tareas independientes; pruebas, Azure, embeddings, audio y WASI tienen concurrencia limitada por recurso. No hay DAG dinámico, enjambre, debate simultáneo ni agentes con heartbeat.

### Cambio propuesto

Evaluar paralelismo limitado a **comprobaciones de solo lectura o dos revisiones independientes**. Mantener secuenciales planificación, producción y corrección. No paralelizar fragmentos de un mismo informe. No introducir en esta fase DAG, enjambre, consenso por votación, auto-programación, pull requests automáticos ni agentes persistentes.

### Prerrequisitos

- Cerrar la validación actual y estabilizar los veredictos de A3/A4 y la batería completa.
- Tope duro externo de gasto por ejecución y por día, máximo de reintentos y corte por repetición del mismo error.
- Interruptor general que impida nuevas llamadas y futuras activaciones, además de detener procesos y limpiar trabajos remotos.
- Reanudación idempotente con capturas, hashes y trazas que distingan turno, actividad, intento, trabajo Azure y limpieza.
- Escenario, modelos, presupuesto y criterio de comparación fijados antes de ejecutar.

### Plan guardado

1. Seleccionar una comprobación independiente de solo lectura y medir primero calidad, latencia y coste secuencial.
2. Ejecutar como máximo dos comprobaciones en paralelo. Los recursos compartidos conservarán sus límites actuales; en particular, ACI seguirá con un trabajo activo.
3. Si se comparan dos revisores, usar familias distintas y el mismo contrato de evaluación por requisitos. Las pruebas deterministas y los oráculos se mantienen como evidencia separada; un desacuerdo sin resolución objetiva produce **INCIERTO**, nunca una mayoría automática.
4. Guardar capturas y trazas por intento para reanudar sin duplicar inferencia y descartar resultados tardíos revocados.
5. Añadir regresiones para éxito, fallo de un participante, timeout, esquema inválido, desacuerdo, duplicación, reanudación, tope de gasto e interruptor general.
6. Comparar falsos aprobados, falsos rechazos, latencia y coste conocido contra la línea secuencial. Adoptar solo con evidencia de calidad equivalente o mejor y coste autorizado; en otro caso conservar el flujo secuencial.

### Aceptación

- Dos comprobaciones independientes se solapan de forma demostrable sin modificar fuentes ni entregas.
- Un desacuerdo no resuelto termina en INCIERTO con evidencia trazable.
- Reanudar no repite llamadas confirmadas ni duplica trabajos.
- El tope de gasto y el interruptor detienen nuevas llamadas y activaciones.
- Todas las regresiones existentes y las nuevas pasan, y los recursos quedan limpios.


## Iteración 5 en ejecución · 19 de diciembre de 2026

Se inició el MVP definido en `PLAN_ITERACION_5.md`. Fases 1–3 completadas localmente: contratos/taxonomía, runner con supervisor y resolver de wheels con hashes. El intermediario `app/azure_build.py` tiene resolver y runners separados, paquetes Blob con SHA-256, shares independientes, evidencias y reconciliación. `app/azure_provision.py` construye la imagen con ACR Tasks usando un contexto mínimo y registra `build_v1.image` y `build_v1.subnet_id`; se evitó el fallo de Unicode de Azure CLI con `--no-logs` y entorno UTF-8.

También se integraron `directorio_evidencias`, descarga `/api/tareas/{tid}/evidencias/...` con verificación SHA-256, vista mínima de motor/categoría/casos y la regla que exige evidencia válida tanto del productor como del independiente. `requirements-azure.txt` incluye `azure-storage-file-share`.

Verificación local actual: 48 pruebas nuevas superadas —16 contratos, 9 runner, 7 resolver, 12 build/orquestación, 3 evidencias API y 1 filtrado de clave Storage— además de 33 regresiones Azure, 11 de v4 y 27 del arnés. La validación real `app.verificar_azure_build_real` terminó con los seis controles en `OK`: aislamiento, productor histórico 28/28, independiente 4/4, cero pruebas, dependencia no soportada y limpieza final. La expectativa independiente se ajustó con aprobación del usuario para comprobar unicidad de IDs vigentes, permitiendo reutilización o incremento; la app histórica no fue modificada. No quedan grupos, blobs ni shares temporales. `build-v1` queda disponible de forma explícita y `legacy` se conserva como rollback.



## Contrato web y evidencias de preparación · 19 de diciembre de 2026

Se implementaron las cuatro mejoras solicitadas después de que una app fijara el puerto 8000 mientras la suite esperaba otro y el runner rechazara `tests=0, errors=1`:

- `build-v1` comparte un contrato entre planificación, producción, corrección y verificación: `app.py` acepta `HOST`, `PORT` y `DB_PATH`. El runner asigna un puerto libre y una SQLite temporal, arranca y detiene el servidor, y expone `OR27_BASE_URL` y `OR27_DB_PATH`. Las suites web independientes deben usar la URL compartida y no pueden importar `subprocess` para arrancar otro servidor.
- `runner/python/ejecutar.py` controla arranque, readiness y cierre, conserva `servidor.log` y devuelve `etapa`, `arranque` y `puerto`. Un fallo de readiness se clasifica `pruebas_fallidas` con un caso JUnit explícito, cero pruebas ejecutadas y log descargable.
- `runner/python/unittest_runner.py` genera `<testcase>` para éxitos, fallos, omisiones y errores, incluidos `setUpClass`, `setUpModule`, importación, `tearDownClass` y subpruebas. JUnit y el supervisor distinguen `discovered` de `executed`; `app/ejecucion_contratos.py` vuelve a comprobar su coherencia.
- La interfaz muestra etapa, estado y puerto de arranque, pruebas descubiertas/ejecutadas y el enlace `servidor.log`. Las regresiones cubren contrato correcto, puerto ignorado, salida anticipada y la familia de errores de preparación. La comprobación de navegador reserva ahora un puerto libre.

Validación local: 189 pruebas automatizadas, inventario de 17 interfaces/139 entradas, AST de 13 archivos, `node --check app/ui.js` y navegador real escritorio/móvil superados. La primera aceptación ACI completa terminó 8/8 en `OK`; se reconstruyó el runner después para conservar también el puerto estructurado en fallos de readiness. Imagen final: `or27acrf6e0dad654.azurecr.io/or27/python-runner@sha256:3a48594ae17a1ae8ff26a22bcf345f6095e0f37f0c378dd3c7c37a79d58a26a1`. La aceptación final terminó **8/8 controles en OK** en 844,994 segundos: aislamiento, productor histórico 28/28, independiente 4/4, arranque incompatible diagnosticable, cero pruebas, contrato web correcto, dependencia no soportada y limpieza. El fallo real conserva `puerto` como entero, `etapa=arranque`, cero pruebas ejecutadas y `servidor.log`. Limpieza final comprobada: **0 grupos, 0 blobs y 0 shares**. El servidor web quedó reiniciado con `OR27_MOTOR_PRUEBAS=azure` y `OR27_AZURE_PIPELINE=build-v1`, respondiendo HTTP 200 en `http://127.0.0.1:8765/#nueva`.



## Ciclo evolutivo del catálogo cyberpunk · 19 de diciembre de 2026

Se ejecutó el ciclo solicitado de lanzar la tarea, revisar evidencias, corregir OR27 y repetir hasta cumplir. El intento final `20261219-145532-d2bce42cc5` terminó **COMPLETADA / APROBADA**, con **24/24 pruebas del productor y 6/6 independientes en Azure build-v1**, ambas con arranque correcto.

Correcciones realizadas durante el ciclo:

- Un `requirements.txt` vacío o con solo comentarios se clasifica `sin_dependencias`, salvo `pytest`; un lock vacío no exige wheels. Se omite el resolver cuando el manifiesto no tiene requisitos efectivos.
- `unittest` descubre archivos anidados como `tests/test_app.py` aunque no exista `__init__.py`, con nombres únicos de módulo y errores de importación como evidencia JUnit.
- La reparación independiente localiza el módulo que contiene el fallo, incluidas suites heredadas, y actualiza solo ese archivo y su hash.
- El arranque web se detecta con el plan y los archivos actuales del proyecto. Un turno que solo modifica pruebas ya no ejecuta HTTP sin arrancar `app.py`.
- Windows alcanzó el 100 % del disco al guardar la revisión. Se liberaron 11,33 MB de temporales propios de prueba y la tarea se reanudó hasta publicar el veredicto.

La revisión externa, independiente del veredicto de OR27, ejerció crear, editar y eliminar desde el navegador, comprobó SQLite y persistencia después de reiniciar el servidor, ausencia de errores JavaScript, cian `#00f0ff`, fondo oscuro y ausencia de desbordamiento móvil. Capturas: `datos/revision-catalogo-escritorio.png` y `datos/revision-catalogo-movil.png`. El código de producción final coincide con esa revisión; solo cambió `tests/test_app.py`.

Validaciones del arnés durante el ciclo: 20 contratos, 18 runner, 30 arnés, 14 build/orquestación, 8 resolver y 11 v4, además de una aceptación ACI específica para requirements con solo comentarios. Imagen final del runner: `or27acrf6e0dad654.azurecr.io/or27/python-runner@sha256:5ccf6d126c3b942c532733f833737287ffc498599844fba8477ecbd78a9add15`. Limpieza final: 0 grupos, 0 blobs y 0 shares temporales.


## Iteración 8 Completada · 10 Mejoras de Valor Real Costo-\$0 (`ADR-035` · OR27 v6.1) · 25 de diciembre de 2026

- **Plan maestro ejecutado de extremo a extremo ([PLAN_ITERACION_8.md](../../../docs/planes_historicos/PLAN_ITERACION_8.md)):**
  1. **Arranque Cloud SQL `<2 s` y autoesquema (`app/gcp_provision.py`, `app/almacen/postgres.py`, `iniciar_or27_cloud.ps1`):** `sql-ready` omite `patch` cuando `or27-pg-central` ya está `RUNNABLE`/`ALWAYS` y verifica/migra automáticamente tablas nuevas de `schema_postgres.sql`.
  2. **Olas paralelas DAG + parches quirúrgicos `SEARCH/REPLACE` (`app/compuertas.py`, `app/selector.py`, `app/contratos.py`, `app/motor.py`):** `niveles_topologicos_dag` + `ThreadPoolExecutor` en `producir()` con `RLock` en `Selector` y bloques `<<<<<<< SEARCH ... >>>>>>> REPLACE` en `corregir()`.
  3. **`Just-in-Time Steering` (`guide`) y `Agent SOPs` RFC 2119 (`app/compuertas.py`, `app/motor.py`):** verbos tipados `proceed | deny | guide | confirm | transform`, micro-guías `<= 600` chars solo en Ronda `>= 2` (*Zero Context Bloat*) y auditor `MUST` / `MUST NOT`.
  4. **Streaming incremental `MODEL_CALL_CHUNK` SSE (`app/eventos.py`, `app/proveedores.py`, `app/ui.js`):** progreso de generación redactado por DLP L1 en tiempo real.
  5. **`G2-UI` visual headless, contraste WCAG/SVG y captura `.png` (`app/verificacion_ui_preview.py`, `app/server.py`):** Playwright Chromium headless con intercepción anti-SSRF, detección de herencia `svg { stroke: ... }` sobre `<text>` y persistencia de `g2_ui_preview.png`.
  6. **Pruebas políglotas `Node.js / TypeScript` en `G2-Test` (`app/ejecucion.py`, `app/verificacion.py`, `app/motor.py`):** `node --no-warnings [--experimental-strip-types] --test` aislado sin credenciales y validador `or27_verificacion.test.mjs`.
  7. **Modo `CodeAgent` analítico de 1 turno (`app/code_agent.py`, `app/server.py`):** sandbox AST 0-red sobre `INSUMOS_OR27`, confinamiento PII y endpoints `/api/code-agent/*`.
  8. **`#empresas` con cola durable, olas paralelas y enriquecimiento LLM (`app/cola.py`, `app/empresas_gemelas.py`):** jobs `ejecutar_corrida_empresa` en `DespachadorDurable`, `ThreadPoolExecutor` en `paralelo_grupo`, inyección de síntesis LLM de dominio y auditoría SOP RFC 2119.
  9. **Optimizador reflexivo `DSPy GEPA` (`evaluacion/optimizar_prompts_gepa.py`, `app/server.py`):** frontera de Pareto (`calidad` vs. `tokens`) filtrada por `Eval Gate` en `dry_run` seguro + exportación `@kbench.task` costo-\$0 hacia `Kaggle Benchmarks`.
  10. **Vista `#gobierno` en Frontend y protocolo `ACP` (`app/index.html`, `app/style.css`, `app/ui.js`, `app/mcp_servidor.py`, `app/server.py`):** panel visual de Virtual Keys, cadena Merkle SHA-256, GEPA y auditoría, más adaptador `ACP` (`POST /api/acp` y `stdio --acp`).
- **Estado actual del sistema (OR27 v6.1):** **44/44 suites offline en verde** (incluida la nueva suite #44 `app/verificar_iteracion_8.py`), `evaluacion.eval_gate`, `node --check app/ui.js` y `node --check app/empresas_ui.js` en verde; **0 secretos y 0 PII**.


## Iteración 14 Completada · Saneamiento Integral Zero-Trust (`66` Mejoras `U-1.1..U-7.9`), `APIRouter` Modulares, `schema_migrations` y Cierre `OR27 v7.0.0` (`ADR-047`) · 27 de diciembre de 2026

- **Fusión y ejecución completa de los 7 bloques ([PLAN_ITERACION_14.md](../../../docs/planes_historicos/PLAN_ITERACION_14.md), decisiones `A1`–`A7`, commits atómicos locales por bloque, costo neto incremental `\$0.00`):**
  1. **Paso Previo + Bloques 1 y 2 (`P0`):** `0` PII en repositorio, `.gitignore` y CI multi-OS endurecidos, `verificar_kaggle::test_07` hermética, `0` ejecución de código generado en el host Windows (`node --test`, `code_agent`, `axion_arm64`, `ecu_controller.py`), listas blancas estrictas de entorno, `/preview/{tid}/` en origen aislado (`127.0.0.1:8766` + `CSP: sandbox allow-scripts allow-forms`), autenticación criptográfica previa de Virtual API Keys + `OR27_REQUIRE_AUTH=1` + rol `admin` + anti-IDOR + anti-recursión HMAC en MCP/ACP, exclusión dura de familia en `verificacion.reparar()` sin reducción de aserciones AST, lectura real de bytes en `G0` (*fail-closed*), `Cancelar -> Reanudar` por `job_id`, liberación `try/finally` de `probe_in_flight`, consenso *fail-closed*, jueces cross-family en `imagen`/`multimedia` y veto determinista Node/TS.
  2. **Bloques 3 y 4 (`P1`):** `max_costo_usd` activo solo en `aplicacion_activa` desde `inventario/precios_modelos.json` (`simulacion_paralela` intacta para Google AI Ultra 20x), `0` precios/créditos/topes fijos en código en todo `app/` y `evaluacion/`, resta exacta de `cached_tokens`/`reasoning_tokens`, guardas SQL `SUM/COUNT` *fail-closed*, cadena `HMAC-SHA256` con lock transaccional + recálculo en `drenar_spool()` + trigger `BEFORE DELETE OR UPDATE`, reparación de `or27_execute_sandbox` / `#gobierno` UI / pepper `N-1`, preservación de `DATABASE_URL` Neon sin exponer tokens maestros Upstash/QStash al contenedor LLM, activación viva de `PLAN_DAG` / `prompts.json` / `MCPS_CIENTIFICOS_8` / RBAC / `alineacion_defensas` / ocultamiento de `P2`, y paridad `PoolCloudSQL` + `--perfil integracion`.
  3. **Bloques 5, 6 y 7 (`P2–P3`):** `#empresas` gobernado por `Selector` + `DespachadorDurable`, `modo_degradado: True` devolviendo `INCIERTO` (jamás `APROBADO` en plantillas o WAV senoidal), reparación de los 4 bugs online de Empresa #1, juez LLM cross-family en `Turnover Input Gate` + citas `DOI/arXiv/ISBN` reales, geometría paramétrica Blender auditando el `.stl` real, **`CRC-17`/`CRC-21` ISO 11898-1:2015** para `CAN-FD`, `10/10` semillas negativas rechazadas (`0 %` FPR en `Eval Gate 6/6`), oráculos estructurales `A1–A5`, concurrencia 20 hilos, modularización de `app/server.py` en `app/api/*.py` con `Depends(verificar_acceso_router)`, `app/almacen/migraciones.py` (`schema_migrations`) + reconciliación multi-worker respetando `lease_until > now`, `app.__version__ = "7.0.0"`, bloqueo de egress en `or27-polyglot-runner`, recolector de `or27-prev-*` y script `detener_or27_cloud.ps1`.
- **Operación diaria y apagado limpio de costos Cloud:**
  - Iniciar plano de control + Cloud SQL: `.\iniciar_or27_cloud.ps1`
  - Recolectar previews expirados y apagar `or27-pg-central` (`\$0` en reposo): `.\detener_or27_cloud.ps1`
- **Verificación integral (`55/55` suites offline + integración + UI + Eval Gate `6/6`):**
  ```powershell
  node --check app/ui.js
  node --check app/empresas_ui.js
  node --check app/guia_datos.js
  python -X utf8 -B -m evaluacion.eval_gate
  python -X utf8 -B -m evaluacion.confiabilidad_mast
  python -X utf8 -B -m app.ejecutar_pruebas --workers 4
  python -X utf8 -B -m app.ejecutar_pruebas --perfil integracion
  ```
- **Paso *opt-in* bajo confirmación explícita de cuota (`U-6.7` · `15 casos × 4 turnos × k=3`):**
  ```powershell
  python -X utf8 -B -m evaluacion.ejecutar --repeticiones 3 --confirmar-inferencia
  ```

## Iteración 15 Completada · Endurecimiento Adversario Integral, SQLite en Google Cloud Storage fuera de OneDrive y Cierre `OR27 v7.1.0` (`ADR-048`) · 28 de diciembre de 2026

- **Ejecución completa en 6 commits atómicos ([PLAN_ITERACION_15.md](../../../PLAN_ITERACION_15.md), `0` modificaciones sobre `#empresas`):**
  1. **Bloque 1 (`P0` · `3ea9d2a`):** retiro total de aceptación `SHA-256 v1` sin llave en `event_log`, llave HMAC sellada en Windows DPAPI (`audit-hmac.dpapi`), inclusión de `seq` + `orden_tarea` en `hmac-v3` + ancla externa anti-truncamiento (`audit-anchors.json`); autenticación positiva obligatoria bajo `OR27_REQUIRE_AUTH=1` (sin bypass por CSRF), rotación CSRF, rechazo `?token=` en SSE, poda de cabeceras admin/VK en `:8766`, `expected_task_id` en `G2-UI`, `unshare(CLONE_NEWNET)` + retiro de `curl` en `or27-polyglot-runner`, `:cancel` en `finally` de Cloud Run Jobs, filtrado de dotfiles y retiro de `--trust-workspace` en `G2+`, entorno aislado en `mmx`/Blender y ampliación DLP L1 + SAST.
  2. **Bloque 2 (`P0/P1` · `390195b`):** cierre atómico de carrera `Cancelar -> Reanudar` (`409` con lease activo) + actualización de etapa sin pisar `flujo`/`generation` en `Selector` + fencing `lease_perdido` + preservación de `queued` al reconciliar + `spool.lock`; gate HITL de consenso por turno/ronda (`consenso-t{turno}-r{ronda}`) con desempate humano efectivo y check en UI; propagación de `codigos_causa` para reintentos durables; las **3 correcciones empíricas `#32`** (`corregir()` aceptando `fuentes` y nuevos `test_*.py`/`*.test.mjs`, preservación acumulativa de `componentes` en `informe.fusionar_valor`, y cancelación limpia de pool + timeout `300 s` de oráculo); veto `>= 3` aserciones AST no triviales + `.js/.jsx/.tsx` + DOM/WCAG + `ffprobe`; `contiene_sensibles=True` preventivo en PDFs escaneados + DLP L1 sobre OCR; y `schema_migrations` transaccional real (`0001..0007`).
  3. **Bloque 3 (`P1` · `b5473d3`):** `0` topes/umbrales/monedas fuera de `inventario/precios_modelos.json` con prueba AST ampliada a defaults, `.get(k, literal)` y kwargs; corrección de doble conteo `reasoning_output_tokens` en Codex, `gcp_bruto_usd = 0.0` en E2B, `ahorro_neto_real_usd` descontando suscripciones declaradas, reserva SQL transaccional única *fail-closed* (`connector_quota_reservations`) en los 11 conectores y aislamiento `tenant_id` transversal (FinOps, Memoria Episódica, conectores, ticket HMAC en `:8766` y anti-recursión HMAC en mutaciones `/api/*`).
  4. **Bloque 4 (`P1/P2` · `3e36c75`):** hermeticidad `100 %` (`OR27_TEST_HERMETIC=1`, `verificar_federacion_frontera::test_07` determinista), runner *fail-closed* ante `0` tests o `100 %` `skip`, oráculos `A1–A5` anti-placebo con matching bipartito por defecto, semillas E2E sobre `motor.dictaminar()` con intervalo Clopper-Pearson `95 %` (que detectaron y corrigieron además el contrato `aprobado` en `inspeccionar_html_dom_y_webgl`), `CSP` estricta en `:8765`, reparación de `#gobierno` (`/api/mcp/estado`, SLOs reales sin enmascarar errores HTTP), paginación de historial SSE y `node --test app/test_ui_helpers.mjs`.
  5. **Bloque 5 (`P2` · `8ec3737`):** `app/almacen/sqlite_gcs_sync.py` (instantáneas calientes `sqlite3.Connection.backup()` hacia `gs://or27-artefactos-14036266998/sqlite-sync/` con `SHA-256`, `PRAGMA quick_check` y bloqueo CAS `if_generation_match`, caché local activa fuera de OneDrive en `%LOCALAPPDATA%\OR27\datos` / `OR27_DATA_DIR` y detector de `.env.local` en OneDrive), verificación estricta de `$LASTEXITCODE` en `.ps1`, GC paginado Cloud Run + Neon + Upstash, `requirements.lock` + `requirements-extra.txt`, `app/conectores_comun.py` y job vivo `PostgreSQL 16 + pgvector` en GitHub Actions CI.
  6. **Bloque 6 (`P2/P3`):** sincronización `OR27 v7.1.0`, archivo de `PLAN_ITERACION_1..14` en `docs/planes_historicos/`, `ADR-048`, **Suite #56** `app/verificar_iteracion_15_adversaria.py` (`13/13` ataques adversarios), **`56/56` suites offline en verde** y push + validación de GitHub Actions CI en Ubuntu (con Postgres 16) y Windows.
