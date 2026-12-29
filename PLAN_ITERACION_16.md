# PLAN ITERACIÓN 16 · Cierre por Rutas Completas, Auditoría Realmente Sellada, Verdad de Referencia de la Evaluación y Una Sola Base (`OR27 v7.2.0` · ADR de cierre: el siguiente libre)

**Fecha:** 28 de diciembre de 2026
**Estado (28-dic, noche):** en ejecución. **Bloques 1, 2, 3 y 4 completos** (`ADR-050`, `ADR-051`, `ADR-052`, `ADR-053`), con commit y push de los tres primeros. Runner reconstruido y verificado en vivo. Vectores de memoria regenerados a 768 dimensiones. Siguiente: Bloque 5.
**Origen:** Cobertura de [MEJORAS_REVISION_PROFUNDA_2026-12-28.md](MEJORAS_REVISION_PROFUNDA_2026-12-28.md) (bloques `S`, `N`, `F`, `P`, `V`, `O`, `D`). Costo incremental `$0.00` salvo el Bloque 7, que consume cuota de inferencia y requiere confirmación expresa.

---

## 1. Reglas rectoras

1. **Cierre por rutas, no por endpoint.** La Iteración 15 arregló un punto de entrada y dejó otro abierto tres veces (`reanudar` sí y `/mensajes` no; `OR27_REQUIRE_AUTH=1` sí y modo por defecto no; forja v1 rechazada y resellado al arrancar no). En esta iteración, cada ítem empieza con una **tabla de todas las rutas que alcanzan el mismo estado** (endpoints HTTP, MCP, CLI, arranque, reconciliación) y no se cierra hasta que cada fila tenga su prueba.
2. **La prueba de cierre es el ataque que hoy funciona.** Cada ítem cita la reproducción de la revalidación. El primer paso de cada ítem es convertir esa reproducción en una prueba que **falle en rojo sobre `0bd86f0`**; después se arregla. Una prueba que nace en verde no cuenta.
3. **Pruebas de comportamiento, no de texto.** Ningún criterio de cierre puede ser un `grep` de código fuente, de un Dockerfile o de un documento. Esas comprobaciones pasan a un linter aparte (`I16-6.4`).
4. **Ningún código de producción se bifurca por un flag de prueba.** El estado se inyecta desde la prueba.
5. **Invariantes de `AGENTS.md`:** `0` secretos y `0` PII; modo por defecto `simulacion_paralela` sin limitar Google AI Ultra 20x; `0` tarifas ni topes fuera de `inventario/precios_modelos.json`; compuertas en verde al cierre de cada bloque.
6. **`#empresas` sigue congelado.** `S5` se cierra desde `server.py` exigiendo rol `admin` (`I16-2.6`), sin editar archivos de `#empresas`.
7. **Un commit por bloque**, con las compuertas completas antes de cada uno. Push y CI remoto al final de los bloques 1, 3 y 8.

### Paso 0 · Rescatar las reproducciones (antes de cualquier bloque)

Los scripts de la revalidación viven en un directorio temporal de sesión (`...\scratchpad\r2\{sec,nucleo,finops,pruebas,bateria}`) que un reinicio puede borrar. Copiarlos a `evaluacion/adversarios_i16/` como material de partida de las pruebas, revisando antes que no contengan rutas personales ni datos reales. Si ya no existen, cada ítem trae la reproducción descrita en texto.

---

## 2. Bloques

### Bloque 1 · `P0` · Auditoría realmente sellada (`S1`, `S2`, `S3`, `S9`, `O4`)

#### `I16-1.1` · Eliminar el resellado automático (`S1`)
- **Archivos:** `app/eventos.py:103-141`, `app/cumplimiento.py`, `app/almacen/migraciones.py`.
- **Rutas a tabular:** arranque SQLite, arranque Postgres, `db.iniciar()` desde `mcp_servidor`, restauración desde GCS, migraciones.
- **Acciones:**
  - Quitar del arranque el bloque que re-firma filas con `entry_hash=''` u `orden_tarea=0`. El arranque nunca firma filas existentes ni desactiva triggers.
  - Una fila sin sello válido es **corrupción reportada**, no trabajo pendiente.
  - Migración de legado como comando explícito de un solo uso (`python -m app.cumplimiento sellar-legado`): exige confirmación, registra en `schema_migrations` un marcador `legado_sellado` con fecha, conteo y hash de punta, y se niega a ejecutarse si el marcador ya existe.
  - Las filas selladas por ese comando llevan versión `hmac-v3-legado`, de modo que el verificador reporte "íntegra desde el sellado, sin garantía anterior" en vez de "íntegra".
- **Cierre:** adulterar un payload y poner `orden_tarea=0`, reiniciar → `integro=False`. Ejecutar `sellar-legado` dos veces → la segunda falla.

#### `I16-1.2` · Ancla que detecte borrado y retroceso (`S2`)
- **Archivos:** `app/cumplimiento.py:340-370`.
- **Acciones:**
  - Ancla ausente para una tarea con eventos = **fallo**, no íntegro.
  - Contador monótono global dentro del MAC; el verificador rechaza un ancla con contador menor al último visto. El "último visto" se guarda sellado con DPAPI junto a la llave, no en el JSON.
  - Registrar además la punta de cada cadena en un evento periódico de la propia cadena global (`AUDIT_CHECKPOINT`), para que borrar el archivo de anclas no baste.
  - Documentar el límite honesto: frente a quien controla la cuenta de Windows del usuario, esto es **evidencia de manipulación, no inmutabilidad**. Opción de ancla fuera de la máquina (objeto GCS con retención) como opt-in, sin costo en reposo.
- **Cierre:** las tres variantes de la revalidación (borrar últimas filas + ancla; restaurar ancla antigua; borrar cadena + ancla) → `integro=False`.

#### `I16-1.3` · Sin llave en claro como caída silenciosa (`S9`)
- **Archivos:** `app/cumplimiento.py:89-154`.
- **Acciones:** en Windows, un fallo de DPAPI aborta con error claro en lugar de escribir la llave en hex. En Linux/CI, la llave en archivo requiere `OR27_AUDIT_KEY_MODE=archivo` explícito y se reporta en `/api/salud` como `proteccion_llave: "archivo"`. En Cloud Run, sin `OR27_AUDIT_HMAC_KEY` el arranque falla.
- **Cierre:** simular excepción de DPAPI → no existe ningún archivo `audit-hmac.key`.

#### `I16-1.4` · Migrar y sellar la base real (`S3`, `N8`)
- **Depende de:** `I16-1.1`, `I16-3.4` y `I16-5.1` (una sola base).
- **Acciones:** copia de seguridad verificada → migraciones → `sellar-legado` → verificación completa → anotar en bitácora fecha, conteo de eventos y hash de punta. **Acción sobre datos reales: se ejecuta solo con confirmación del usuario en el momento.**
- **Cierre:** `schema_migrations` y triggers presentes; `audit-hmac.dpapi` y anclas existen; verificación `integro=True` en todas las tareas con marca de legado.

---

### Bloque 2 · `P0` · Autenticación en modo por defecto y fronteras (`S4`, `S6`, `S7`, `S8`, `S10`, `S11`, `S12`)

#### `I16-2.1` · Ninguna sesión administrativa sin credencial (`S4`, `S12`)
- **Archivos:** `app/api/salud_finops.py:66-70`, `app/server.py:100-200`, `app/api/gobierno.py`, `app/api/conectores.py`.
- **Rutas a tabular:** todo endpoint que entregue o acepte el token de sesión (`GET /`, `/api/sesion`, cookie, cabecera), y todo endpoint mutante por rol requerido.
- **Acciones:**
  - El token de sesión se entrega solo a peticiones de navegador de mismo origen: `Sec-Fetch-Site: same-origin` (o `none` en navegación directa), `Origin`/`Host` en la lista local, y nunca cuando la petición trae una Virtual Key.
  - Una Virtual Key no asciende: si la petición presentó VK alguna vez en la sesión, el rol es el de la VK.
  - Emitir Virtual Keys, cambiar el modo FinOps y resolver gates exigen `X-OR27-Admin-Token` **también en modo por defecto** cuando la petición no viene del navegador local. Decisión a confirmar: si prefieres `OR27_REQUIRE_AUTH=1` como nuevo valor por defecto, este ítem se simplifica.
  - Conectar `rotar_token_csrf_sesion` (rotación al arrancar y tras cada operación administrativa) e invalidar el anterior.
  - Rol `admin` explícito en `/api/evaluacion/gepa`, `/api/upstash/redis/comando`, `DELETE /api/neon/ramas/{id}`, `/api/code-agent/ejecutar`.
  - Prueba genérica: recorrer `app.routes`, y para cada ruta mutante afirmar que una petición anónima sin cabeceras de navegador y una VK de tenant reciben `401/403`. Lista de excepciones explícita y corta.
- **Cierre:** `curl` anónimo a `/api/sesion` + emisión de VK → `401/403`. VK de tenant-a → no puede emitir claves para tenant-b. La suite #56 deja de autenticarse por esta vía.

#### `I16-2.2` · `/api/mcp` no toca tareas ajenas (`S6`)
- **Archivos:** `app/mcp_servidor.py:173-185`, `app/estado.py`.
- **Acciones:** separar "abrir conexión" de "reconciliar al arrancar"; la reconciliación corre una sola vez en el proceso servidor, nunca desde una petición, y respeta `lease_until > now`.
- **Cierre:** tarea `pendiente` de tenant-b sigue `pendiente` tras la primera llamada MCP de tenant-a.

#### `I16-2.3` · Runner que falla cerrado (`S7`)
- **Archivos:** `runner/polyglot/supervisor.py:100-115,445`, `runner/polyglot/Dockerfile`, `app/gcp_provision.py:330-332`.
- **Acciones:**
  - `exigir=True` cuando la red debe estar deshabilitada: si `unshare` falla, no se ejecuta el código y se devuelve `INFRA_SIN_AISLAMIENTO`.
  - **Primero medir:** un job de diagnóstico en Cloud Run que reporte si `unshare(CLONE_NEWNET)` está permitido. Si no lo está, la frontera real pasa a ser el egress del servicio (`--vpc-egress=all-traffic` hacia una red sin salida), obligatorio y no condicionado a una variable.
  - Retirar de la imagen de ejecución `pip`, `uv` y `npm` (dependencias instaladas en la etapa de construcción).
- **Cierre:** prueba de comportamiento que ejecute en el runner un intento de conexión saliente y reciba fallo. El `grep` del Dockerfile se elimina.

#### `I16-2.4` · SAST y DLP con su alcance real (`S8`, `S11`)
- **Archivos:** `app/verificacion_seguridad_codigo.py`, `app/seguridad_llm.py:384`, `app/eventos.py:161-170`.
- **Acciones:**
  - SAST sobre AST con resolución de alias (`import os as o`, `from subprocess import run`), `ctypes`, `child_process`; dejar de omitir `test_*.py`, `.sh` y `Dockerfile`.
  - DLP: normalizar antes de buscar (quitar caracteres de ancho cero, unir saltos dentro de tokens), decodificar base64 candidato, patrones `"password": "…"`, `api_key=`, PEM cifrado; sanear claves de diccionario y `bytes`.
  - Convertir las 33 + 53 sondas de la revalidación en un corpus de regresión con tasa de detección publicada.
  - Documentar ambos como **defensa en profundidad**, no frontera: la frontera es el sandbox.
- **Cierre:** detección ≥ 90 % del corpus, con los fallos restantes listados por nombre.

#### `I16-2.5` · Filtro de entrega para `G2+` por lista blanca (`S10`)
- **Archivos:** `app/auditoria_cloud_codigo.py:216-266`.
- **Acciones:** pasar de lista negra de dotfiles a lista blanca de extensiones de código y datos; rechazar cualquier archivo de instrucciones de agente por nombre normalizado (NFKC, minúsculas, sin puntos ni espacios finales, sin flujos `::$DATA`); excluir `conftest.py`, `sitecustomize.py`, `package.json` con `scripts`. Corregir el doble flag de Grok (`:263-266`) y el docstring.
- **Cierre:** los 10 nombres de la revalidación no llegan al disco.

---

### Bloque 3 · `P0/P1` · Flujos de control por ruta completa (`N1`–`N10`)

#### `I16-3.1` · Admisión única de trabajo (`N1`, `N2`, `N3`)
- **Archivos:** `app/server.py:1279,1439-1447,1556`, `app/motor.py:1056,1086-1095`, `app/cola.py`.
- **Rutas a tabular:** `crear`, `/mensajes` (continuar), `reanudar`, `resolver_gate`, `cancelar`, reintento durable, reconciliación, `or27_continue_task` y `or27_control_task` por MCP.
- **Acciones:**
  - Una sola función `admitir_trabajo(tarea, motivo)` que, dentro de una transacción, comprueba que no hay lease activo ni job vivo y encola. Todos los endpoints anteriores pasan por ella.
  - `resolver_gate` valida que el `gate_id` esté **pendiente** y pertenezca al turno y ronda actuales; resuelve con CAS y fusión de `gates_resueltos` en vez de `db.actualizar(t)` completo.
  - El worker nunca retorna en silencio ante `ConflictoEstado`: reintenta la lectura o marca el job como fallido con causa.
  - El manejador de reintento durable relee el estado y no reprograma si la tarea está `interrumpida`.
- **Cierre:** las tres secuencias de la revalidación con **dos workers reales en hilos** y por HTTP (sin `patch` de `encolar`): un solo productor activo; ninguna tarea queda en `ejecutando` o `pendiente` sin job.

#### `I16-3.2` · Fencing que previene (`N4`)
- **Archivos:** `app/motor.py:1085-1102`, `app/cola.py:349,536,585-591`.
- **Acciones:** comprobar `lease_perdido` antes de cada efecto externo (llamada a modelo, escritura de entrega, sandbox). Lease con reloj monótono para el latido local y margen ante suspensión: si el latido detecta un salto mayor que el TTL, el worker se detiene antes de continuar.
- **Cierre:** forzar el lease al pasado con el worker vivo → como mucho una llamada a modelo en vuelo, ninguna posterior.

#### `I16-3.3` · Veto determinista aplicado de verdad (`N5`, `N7`, `N6`)
- **Archivos:** `app/verificacion.py:37-42,98-138,300`, `app/motor.py:566-625,939-958`.
- **Acciones:**
  - `generar()` llama a `validar_suite` con mínimo 3 y comprobación de imports del producto.
  - Aserción "no trivial": descartar comparaciones de un nombre consigo mismo, constantes, `len(x) >= 0`, y aserciones bajo ramas constantes; exigir que al menos una aserción dependa de un valor devuelto por el módulo bajo prueba. Rechazar suites con más del 50 % de tests omitidos.
  - Conectar `requerido_node_adicional` en proyectos mixtos.
  - Mejor que afinar heurísticas: **prueba por mutación mínima** — ejecutar la suite independiente contra el producto con una mutación trivial (un retorno constante) y exigir que falle. Si pasa, la suite no discrimina.
  - Los vetos deterministas se evalúan **después** del consenso y de cualquier aprobación humana. Una aprobación humana desempata revisores; no anula una suite en rojo.
  - Un gate solo puede resolverse si fue emitido; pre-aprobar un `gate_id` futuro se rechaza.
  - Rechazar un gate produce `RECHAZADO` y estado terminal reanudable; `revision.md` registra la decisión humana; timeout de gate configurable en el catálogo.
- **Cierre:** los seis casos de suite trivial se rechazan; aprobar un gate con suite independiente en rojo no cierra `completada`.

#### `I16-3.4` · Migraciones (`N8`)
- **Archivos:** `app/almacen/migraciones.py:27,66,82,119-152`.
- **Acciones:** `BEGIN IMMEDIATE` con reintento; una migración cuya tabla no existe no se marca como aplicada (se difiere o crea la tabla); corregir la numeración documentada (`0001..0008`).
- **Cierre:** 4 procesos × 12 arranques sobre esquema antiguo → 0 fallos; base nueva tiene `virtual_api_keys.rol`.

#### `I16-3.5` · Componentes y spool (`N9`, `N10`)
- **Archivos:** `app/informe.py:15-22,141-164`, `app/almacen/postgres.py:344-484`.
- **Acciones:** clave de componente por ruta relativa completa; eliminación explícita por `estado: "eliminado"`; el append al spool toma el lock entre procesos; drenado idempotente por identificador de evento.
- **Cierre:** `pkg/util.py` y `otro/util.py` coexisten; append durante drenado no se pierde ni duplica.

---

### Bloque 4 · `P1` · FinOps sin tocar el invariante de Ultra (`F1`–`F7`)

#### `I16-4.1` · El gobierno de conectores respeta el modo (`F1`)
- **Archivos:** `app/api/conectores.py:42-61`, `app/gobierno_claves.py`.
- **Acciones:** en `simulacion_paralela` el tope diario **registra y avisa, no bloquea**. En `aplicacion_activa` bloquea midiendo `desembolso_neto_usd`. El `429` por RPM/TPM (protección de abuso) se mantiene separado del tope monetario.
- **Cierre:** tenant al 1000 % de `max_daily_usd` en equivalente API con desembolso `$0` → `200` en `/api/lyria/generar` y recall de memoria en modo por defecto.

#### `I16-4.2` · Reserva también para bolsas de dinero (`F2`, `F4`)
- **Archivos:** `app/finops.py:1001,1947`, conectores de Anthropic, OpenAI, Modal, Deepgram, Lyria, Axion, `app/e2b_integracion.py:429-465`.
- **Acciones:** extender `connector_quota_reservations` a las bolsas de crédito; reservar el **peor caso** y asentar el real al terminar; TTL de reserva = timeout máximo de la operación + margen, leído del catálogo; asentar en el ledger las ejecuciones E2B fallidas que el proveedor cobra.
- **Cierre:** 20 hilos contra una bolsa con saldo para 3 → 3; operación de 600 s no pierde su reserva.

#### `I16-4.3` · Catálogo y literales (`F3`, `F7`)
- **Archivos:** `app/verificar_finops.py:59-126`, `app/server.py:846-847`, `app/gobierno_claves.py:249-251`, `inventario/precios_modelos.json`.
- **Acciones:** mover al catálogo los valores listados en `F3`; ampliar la prueba AST a `os.getenv(...) or "<número>"`, argumentos posicionales de `min`/`max`, `Field(le=, gt=)` y expresiones aritméticas; el validador rechaza `modo_predeterminado != "simulacion_paralela"`; `fecha` y `fuente` exigidas por familia de forma explícita y documentada (o por modelo, a decidir), más metadatos en `infraestructura`, `suscripciones_planas` y `presupuestos_defecto`.
- **Nota:** `empresas_corporativo.py:1231,1233` queda en el backlog congelado.

#### `I16-4.4` · Ahorro honesto y sin rama hermética (`F5`, `F6`)
- **Archivos:** `app/finops.py:493-498,1893-1897,1931`, `app/server.py:407`, `app/almacen/sqlite_gcs_sync.py:188`.
- **Acciones:** prorratear la suscripción por días transcurridos y repartirla una sola vez (no completa por tenant); un proveedor no catalogado aporta `0` al ahorro y se lista como "sin precio"; **eliminar** la rama `OR27_TEST_HERMETIC` de `finops.py` e inyectar el estado de Vibe desde la prueba; las otras dos ramas pasan a parámetros de arranque con nombres operativos (`OR27_GCS_SYNC=0`, `OR27_DATA_DIR`).
- **Dato a confirmar por el usuario:** el catálogo declara Vibe a `$15/mes` y esta máquina lo detecta como API key sin suscripción.
- **Cierre:** `grep OR27_TEST_HERMETIC app/` solo en archivos `verificar*`.

---

### Bloque 5 · `P1` · Una sola base y respaldo observable (`O1`–`O6`)

#### `I16-5.1` · Una sola base (`O1`)
- **Archivos:** `app/almacen/sqlite_gcs_sync.py:162-205`, `app/estado.py:17`.
- **Acciones:** comparar por `PRAGMA data_version`, conteos y fecha qué copia es la vigente (**decisión con el usuario delante: son datos reales**); renombrar la otra a `*.migrada-<fecha>` y dejar un marcador; la resolución de ruta ya no recae en `<repo>/datos` ni traga excepciones: sin directorio válido, el arranque falla con mensaje claro; `/api/salud` muestra la ruta activa.
- **Cierre:** proceso sin `LOCALAPPDATA` → error explícito, no base vacía.

#### `I16-5.2` · Pull y push con generación (`O2`, `O3`)
- **Archivos:** `app/almacen/sqlite_gcs_sync.py:255-358`, `app/server.py:407-448`.
- **Acciones:** manifiesto local con generación y SHA del último sync; `if_generation_match` siempre; el pull se rechaza si la base local cambió desde el último push (salvo `--forzar`, con copia previa); un solo pull por arranque; push periódico (cada N minutos, valor en el catálogo) además del de apagado; errores registrados y visibles en `/api/salud` (`ultimo_push_ok`, edad).
- **Cierre:** instantánea remota vieja no pisa base local más nueva; fallo de subida aparece en `/api/salud`.

#### `I16-5.3` · Respaldo de la auditoría y cifrado (`O4`)
- **Acciones:** incluir anclas y spool en el respaldo; documentar que la llave DPAPI no es portable y ofrecer exportación cifrada con contraseña para recuperación; cifrado de cliente de las instantáneas antes de subir (llave en DPAPI). Verificar con el usuario el versionado del bucket (requiere `gcloud`, no se comprobó).

#### `I16-5.4` · Scripts y dependencias (`O5`, `O6`, `O7`)
- **Archivos:** `detener_or27_cloud.ps1`, `iniciar_or27_cloud.ps1`, `app/gcp_provision.py:375`, `requirements*.txt`, `.github/workflows/*.yml`.
- **Acciones:** `sql-stop` primero o en `try/finally`; releer `activationPolicy` tras el cambio; corregir `` `$0 `` y el código muerto tras `Write-Error`; lock generado con hashes e instalado en CI con `--require-hashes`; unificar rangos (`trimesh`, `pgvector`); acciones fijadas por SHA; rebase de los 10 PR de Dependabot y resolver la compatibilidad con FastAPI nuevo en lugar de fijar `<0.130`.

---

### Bloque 6 · `P1` · Verdad de referencia de la evaluación y calidad de las pruebas (`P1`–`P7`, `V1`, `V3`–`V10`)

#### `I16-6.1` · Oráculos `A1–A5` medidos (`P1`, `V3`, `V5`)
- **Archivos:** `evaluacion/oraculos/A1..A5.py`, `evaluacion/oraculos/comun.py:40-126`.
- **Acciones:**
  - Sustituir la coincidencia de subcadenas por rúbrica de **defectos sembrados**: cada caso define los defectos esperados (archivo, función, naturaleza, dirección de la corrección) y el oráculo comprueba localización + polaridad, aceptando sinónimos y otro idioma.
  - Corpus etiquetado por caso (≥ 20 informes: buenos, malos, invertidos, relleno, copias del enunciado, válidos con otra redacción). Publicar falsos positivos y falsos negativos **del oráculo** con intervalo.
  - Control de coherencia enunciado ↔ oráculo: cada oráculo debe aprobar una solución de referencia que solo use lo que el enunciado pide, y rechazar mutantes. Esto habría detectado el `Decimal` de `C1` y la exportación de `N5`.
  - Añadir `evaluacion/comprobar.py` al runner y al CI.
- **Cierre:** las 9 entradas de la revalidación clasificadas correctamente; tasa de error del oráculo publicada.

#### `I16-6.2` · Métricas de la batería (`V1`, `V4`, `V7`–`V10`)
- **Archivos:** `evaluacion/ejecutar.py:181-186`, `evaluacion/resumir.py`.
- **Acciones:** costo por delta de eventos por turno, con porcentaje de llamadas sin precio; todo sobre el denominador total (180 turnos); cada turno etiquetado `fallo_modelo | fallo_infra | fallo_oraculo | aborto`; sensibilidad, especificidad y kappa junto a la precisión; intervalos por clúster de caso; perfiles realmente activos y reintentos internos declarados; oráculos y casos congelados por hash en `configuracion.json`; opción de aislar repeticiones (historial del selector congelado, orden aleatorio).

#### `I16-6.3` · Recalcular la corrida guardada (`V2`, `V3`)
- **Acciones:** reejecutar los oráculos nuevos sobre los artefactos de `20261227-095007-efd1c6` y publicar **ambas** cifras (oráculos originales y actuales). Corregir en README, MEMORIA y RECORDATORIO: costo `$48.31` (piso), 18 perfiles, causa raíz 2, retirar "el doble que v4" y añadir la causa "`Ran 0 tests` → `INCIERTO`" (`V6`).

#### `I16-6.4` · Semillas, runner y suites (`P2`–`P7`)
- **Archivos:** `evaluacion/semillas_negativas.py:194,397-440`, `evaluacion/eval_gate.py:132-136`, `app/ejecutar_pruebas.py`, `app/cola.py:410`, `app/verificar_iteracion_15_adversaria.py`.
- **Acciones:**
  - Semillas con dictámenes de revisor **grabados de corridas reales** y pruebas ejecutadas de verdad; ≥ 30 negativas y ≥ 30 positivas; intervalo por estrato impreso en el gate; renombrar el control (sin "cero").
  - Runner: detectar `FAILED`/`errors=` aunque el código de salida sea 0; mínimo de tests por suite y máximo de omitidos; purga de credenciales por lista blanca.
  - Backoff y reloj inyectables en `cola`; devolver el plazo de `app.verificar` a un valor corto con reloj falso.
  - Trocear las macro-pruebas; mover los `grep` de fuente y documentos a `herramientas/lint_coherencia.py`; quitar el `hasattr` condicional de `verificar_iteracion_14.py:1171`; `fetch-depth: 0` o eliminar el invariante atado a un hash.
  - Renombrar los pasos de CI que sobreprometen (Eval Gate → "contratos offline"; MAST → "confiabilidad del motor determinista").
  - Suite #57 `app/verificar_iteracion_16_rutas.py`: una prueba por fila de cada tabla de rutas.

#### `I16-6.5` · Causa `Ran 0 tests` en `cambios` (`V6`)
- **Archivos:** `app/motor.py` (G1), `app/verificacion.py`.
- **Acciones:** G1 descubre las pruebas según el formato real del proyecto (script con aserciones, `pytest`, `unittest`) en vez de asumir `unittest`; "0 tests" con archivo de pruebas presente se trata como error de descubrimiento con diagnóstico, no como evidencia no concluyente.
- **Cierre:** los proyectos iniciales de `C1–C5` dan un conteo de pruebas mayor que cero en G1.

---

### Bloque 7 · `P1` · Escalera de baterías vivas

Ver la tabla "Bloque 7 reescrito" en la Sección 4. Condición de entrada: Bloques 3 y 6 cerrados y oráculos congelados por hash.

---

### Bloque 8 · `P2` · Coherencia documental y cierre (`D`)

- Corregir los cinco hashes citados; reparar los 16 enlaces; pasar `guia_datos.js` e `index.html` a la versión vigente; reiniciar los procesos MCP.
- Rebajar en README, `pyproject.toml`, `mcp_servidor.py` e `index.html` los términos a lo demostrado tras esta iteración: "evidencia de manipulación con HMAC y ancla" en lugar de "infalsificable"; "aislamiento por tenant en el núcleo" en lugar de "multi-tenant transversal" mientras `#empresas` siga fuera; "Zero-Trust" solo donde haya frontera probada.
- Memoria viva: ya partida el 28-dic (decisión 6). Aquí solo se añade el lint que la mantiene coherente.
- `herramientas/lint_coherencia.py` en CI: hashes existentes en `main`, enlaces, versión única, número de suites.
- ADR de cierre (siguiente libre; `ADR-052` se usó para el Bloque 3 y `ADR-053` para el Bloque 4), versión `7.2.0`, compuertas completas, push y CI remoto.

---

## 3. Orden y commits

| # | Bloque | Commit propuesto | Riesgo |
|---|---|---|---|
| 0 | Rescate de reproducciones | `test(i16): reproducciones adversarias en rojo` | Nulo |
| 1 | Auditoría | `fix(i16-auditoria): sin resellado, ancla monotona, sin llave en claro` | Medio; `I16-1.4` toca datos reales |
| 2 | Auth y fronteras | `fix(i16-auth): sesion admin positiva en modo por defecto y runner fail-closed` | Alto para la UI local: probar el flujo del navegador |
| 3 | Flujos | `fix(i16-flujos): admision unica, fencing preventivo y veto por mutacion` | Alto; núcleo |
| 4 | FinOps | `fix(i16-finops): gobierno segun modo, reserva de bolsas, sin rama hermetica` | Medio |
| 5 | Operación | `chore(i16-operacion): base unica, sync con generacion, lock con hashes` | Medio; datos reales |
| 6 | Evaluación y pruebas | `fix(i16-evaluacion): oraculos medidos, metricas honestas y suite #57` | Bajo |
| 7 | Batería viva | `docs(i16-bateria): resultado comparativo` | Costo de cuota |
| 8 | Documentación y cierre | `docs(v7.2.0): coherencia verificada por lint y ADR de cierre` | Bajo |

Los bloques 4, 5 y 6 son independientes entre sí y pueden ir en paralelo en worktrees separados una vez cerrado el 3. El 1 y el 2 tocan `server.py` y `eventos.py` y van en serie.

## 4. Decisiones del usuario (28-dic-2026, noche)

| # | Tema | Decisión | Efecto en el plan |
|---|---|---|---|
| 1 | Fuga entre tenants en `#empresas` (`S5`) | Exigir rol `admin` en todo `/api/empresas/*` desde `server.py`, sin descongelar `#empresas` | Nuevo ítem `I16-2.6` |
| 2 | Autenticación por defecto | Endurecer el modo actual; `OR27_REQUIRE_AUTH` sigue opt-in | `I16-2.1` tal como está |
| 3 | Ancla de auditoría | Además de la local, ancla en GCS con retención | `I16-1.2` ampliado (ver abajo) |
| 4 | Base vigente | **Ninguna de las dos: Cloud SQL.** Hecho el 28-dic (`ADR-049`): fusión verificada, configuración operativa y copias SQLite archivadas | `I16-1.4` se ejecuta sobre Cloud SQL; `I16-5.1/5.2` se reducen a impedir SQLite accidental en operación; el `ADR` de cierre pasa a ser `ADR-052` (`ADR-050` documenta el Bloque 1 y `ADR-051` el Bloque 2) |
| 5 | Batería viva | Empezar con una sencilla y endurecer por etapas | Bloque 7 reescrito como escalera |
| 6 | Memoria viva | Índice + archivos temáticos | **Hecho** el 28-dic: `MEMORIA_DISENO_OR27.md` (índice), `docs/memoria/`, `AGENTS.md §1` |
| 7 | Mistral Vibe | Suscripción de `$15/mes` confirmada | `I16-4.4`: el catálogo es correcto; se corrige la detección local |

### Ampliaciones derivadas

- **`I16-1.2` (ancla en GCS):** objeto por tarea y por punto de control en `gs://<bucket>/audit-anchors/`, con política de retención del bucket (o `retainUntilTime` por objeto) para que ni la propia cuenta pueda borrarlo o reescribirlo antes del plazo. Escritura asíncrona y no bloqueante: sin red, la tarea continúa y el ancla queda en cola local; `/api/salud` muestra el retraso. El verificador compara punta local contra punta remota cuando hay red, y reporta `ancla_remota: no_disponible` en caso contrario (nunca "verificada"). Plazo de retención y prefijo en `inventario/precios_modelos.json`. **Activar la retención en el bucket es una acción en GCP difícil de revertir: se ejecuta con tu confirmación en el momento**, y preferiblemente en un prefijo o bucket dedicado para no bloquear la limpieza de artefactos y respaldos.
- **`I16-2.6` (`#empresas` solo admin):** dependencia de rol `admin` aplicada al incluir el router de empresas en `server.py`, sin editar `app/api/empresas.py`. Cierre: una Virtual Key de tenant recibe `403` en todas las rutas `/api/empresas/*` (prueba genérica sobre `app.routes`). La UI local sigue funcionando con la sesión administrativa del navegador.
- **`I16-4.4` (Vibe):** `inspeccionar_modo_autenticacion_vibe()` distingue hoy "API key" de "suscripción" por la forma de la credencial; se añade una declaración explícita en el catálogo (`suscripciones_planas.mistral_vibe.activa: true`) que prevalece sobre la heurística, y la prueba inyecta ambos estados.

### Bloque 7 reescrito · Escalera de baterías

Cada peldaño se lanza solo si el anterior cumple su criterio, y cada uno pide tu confirmación de cuota.

| Peldaño | Contenido | Duración aprox. | Criterio para subir |
|---|---|---|---|
| 7.0 Recalculo | Oráculos nuevos sobre los artefactos ya guardados de `20261227-095007-efd1c6`. Sin inferencia. | minutos | Cifras publicadas con ambos oráculos |
| 7.1 Humo | 4 casos, 1 turno, `k=1`: uno por categoría más `C1`. Concurrencia 1. | ~30 min | 0 abortos de infraestructura; G1 cuenta pruebas > 0 en `cambios` |
| 7.2 Regresión dirigida | Los 5 casos con 0/3 (`A4`, `C1`, `C4`, `C5`, `N5`), 4 turnos, `k=1` | ~2 h | Cada arreglo de `#32` y `V6` mejora su caso, o se documenta que no |
| 7.3 Amplitud | 15 casos, 4 turnos, `k=1` | ~3 h | Sin regresiones frente al recálculo de 7.0 |
| 7.4 Consistencia | 15 casos, 4 turnos, `k=3`, repeticiones aisladas | ~8 h | Publicación con intervalos por clúster |
| 7.5 Endurecimiento | Casos retenidos escritos aparte, defectos sembrados más sutiles, proyectos mixtos Python+TS | por definir | — |

## 5. Backlog congelado de `#empresas` (sin cambios en esta iteración)

Siguen pendientes `A4` y `D1–D10` del 27-dic: `modo_degradado` con literales que no casan (`empresas_gemelas.py:2926,2929`), `buscar_papers_openalex` inexistente (`empresas_prospectiva.py:1041`), `20.0` duplicado del catálogo (`empresas_corporativo.py:1231,1233`) y las ~25 bifurcaciones por `OR27_EMPRESAS_MODO_OFFLINE`.
