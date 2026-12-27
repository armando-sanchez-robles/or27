# Mejoras propuestas · Revisión profunda de OR27 v6.9

**Fecha de la revisión:** 2026-12-26
**Estado:** propuesta, sin implementar. Ningún cambio de código se ha hecho todavía.
**Origen:** revisión integral de arquitectura, código, flujos, coherencia y metas (bitácora del 26-dic noche en [MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md)).

## Cómo leer este documento

- Las mejoras están agrupadas en 7 bloques, ordenados por prioridad (P0 a P3).
- Cada mejora indica el problema que resuelve, dónde está en el código y qué hacer.
- **Confirmado** significa que el problema se comprobó leyendo el código o ejecutando un snippet. **Reportado** significa que lo encontró un revisor y no se volvió a comprobar de forma independiente.
- Los números de línea corresponden al árbol de trabajo del 26-dic-2026 y pueden moverse.

## Resumen de prioridades

| Bloque | Prioridad | Qué protege | Mejoras |
|---|---|---|---|
| 1. Ejecución segura | P0 | Que código generado no corra en el host ni alcance la API | 1.1 – 1.7 |
| 2. Integridad del veredicto | P0 | Que el veto determinista sea real y los estados tengan salida | 2.1 – 2.8 |
| 3. Invariantes del proyecto | P1 | FinOps, cero precios en código, cero PII | 3.1 – 3.8 |
| 4. Verdad de la evidencia | P1 | Que "en verde" signifique algo y el CI valide el código actual | 4.1 – 4.8 |
| 5. Honestidad del portafolio | P2 | Que lo presentado como capacidad lo sea | 5.1 – 5.7 |
| 6. Evaluación real | P2 | Medir calidad de salidas y concurrencia de verdad | 6.1 – 6.6 |
| 7. Mantenibilidad y documentación | P3 | Coste de cambio y coherencia documental | 7.1 – 7.8 |

Los bloques 1 y 2 son los que hoy impiden afirmar la meta central ("ejecución autónoma verificada con veto determinista").

---

## Bloque 1 · P0 · Ejecución segura

### 1.1 Sacar del host las pruebas Node/TS generadas
- **Problema (confirmado):** `ejecutar_pruebas_node_aisladas` lanza `node --test` con `subprocess` en un directorio temporal, con red y con el disco del usuario, sea cual sea `OR27_MOTOR_PRUEBAS`.
- **Dónde:** `app/ejecucion.py:321-381`, disparado desde `app/motor.py:521-525`.
- **Mejora:** usar el `node_test` que ya existe en el runner (`runner/polyglot/supervisor.py:103`) o el mismo contenedor que Python (`--network=none`, solo lectura, UID 65534). Si no hay runner disponible, devolver `ok=None` en lugar de ejecutar.

### 1.2 Sustituir el "sandbox" de CodeAgent
- **Problema (confirmado):** la lista negra AST acepta `importlib`, `pathlib`, `shutil`, `builtins` y `asyncio`; el script corre con el Python del host y el perfil del usuario intacto.
- **Dónde:** `app/code_agent.py:26-38`, `:44-74`, `:109-124`; endpoint en `app/server.py:714-727`.
- **Mejora:** ejecutar solo en contenedor o E2B. El filtro AST puede quedar como defensa adicional, nunca como frontera. Quitar el fallback a host, también cuando hay PII.

### 1.3 Hacer real o retirar el carril `axion_arm64`
- **Problema (confirmado):** el carril escribe los archivos en un tempdir y ejecuta `sys.executable` local. La VM Spot es solo un diccionario. Además registra en `cost_ledger` vCPU-segundos de una VM que nunca existió.
- **Dónde:** `app/axion_physical_ai.py:787-831`; disponibilidad fija en `app/ejecucion.py:84-89`; enrutado en `app/gcp_ejecucion.py:115`.
- **Mejora:** enrutar a Cloud Run Job o crear la VM de verdad. Mientras tanto, marcar el carril como no disponible y dejar de escribir en el ledger costos de recursos inexistentes.

### 1.4 Aislar `ecu_controller.py` y los scripts `bpy`
- **Problema (reportado):** el `ecu_controller.py` generado se ejecuta en el host dentro de la compuerta de gemelo de hardware, y `/api/physical-ai/simular-twin` lo acepta sin SAST. El SAST de scripts `bpy` deja pasar `from os import system`, `getattr(os, …)` y `bpy.ops.script.python_file_run`.
- **Dónde:** `app/axion_physical_ai.py:693-730`, `app/server.py:1467`, `app/blender_estudio.py:369-492`.
- **Mejora:** mismo tratamiento que 1.1. Para Blender, ejecutar solo scripts propios (plantillas) mientras no haya aislamiento, y no ofrecer `blender_audit_bpy_script` como garantía.

### 1.5 `entorno_modelo` por lista blanca
- **Problema (confirmado):** es una lista negra de prefijos. Sobreviven `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GITHUB_TOKEN`/`GH_TOKEN`, `META_API_KEY`, `HF_TOKEN`, `OR27_CSRF_SHARED_SECRET` y varias `GOOGLE_*`.
- **Dónde:** `app/seguridad_azure.py:112-136`.
- **Mejora:** dos funciones distintas. Para código generado, lista blanca mínima (`PATH`, `SYSTEMROOT`, `TEMP`, etc.). Para cada CLI de suscripción, lista blanca con solo las variables que ese CLI necesita.

### 1.6 Separar el origen del preview
- **Problema (confirmado):** la app generada se sirve en `127.0.0.1:8765/preview/{id}/`, mismo origen que la API, con iframe `allow-scripts allow-same-origin`. La barrera es el `Referer`, que el JS puede omitir con `referrerPolicy: "no-referrer"`. Desde ahí se puede leer el token CSRF en `GET /api/sesion`.
- **Dónde:** `app/server.py:141-149`, `:649`, `:2947-2971`; `app/index.html:294`; `app/ui.js:815`.
- **Mejora:** servir el preview en otro puerto u origen, o con `Content-Security-Policy: sandbox allow-scripts` sin `allow-same-origin`. No exponer el token CSRF por GET.

### 1.7 Autenticación obligatoria y CSRF sin atajos
- **Problema (confirmado):** la mera presencia de una cabecera de Virtual Key hace que `_es_contexto_navegador` devuelva `False` sin validar la clave. Sin cabecera, todo corre como `tenant:personal` con acceso a unos 60 endpoints mutadores, incluida la emisión y revocación de claves.
- **Dónde:** `app/server.py:93-98`, `:772-775`, `:845-881`.
- **Mejora:** saltar CSRF solo después de autenticar la clave. Añadir `OR27_REQUIRE_AUTH` global y rol admin para `/api/gobierno/*` y `/api/finops/modo`. Cubrir el escudo anti-recursión también por HTTP con un token por tarea (`app/mcp_servidor.py:74-79`).

---

## Bloque 2 · P0 · Integridad del veredicto

### 2.1 Que el revisor no pueda reparar su propia suite roja
- **Problema (confirmado):** `verificacion.reparar` excluye `juicio.get("revisor")`, pero `dictaminar` le pasa el juicio antes de que ese campo exista (se añade en `guardar_juicio`). Se excluye la cadena vacía. El modelo que aprobó con la suite en rojo puede reescribirla hasta dejarla en verde.
- **Dónde:** `app/verificacion.py:241`, `app/motor.py:421-426`, `app/motor.py:483`.
- **Mejora:** pasar el revisor de forma explícita y excluir su familia completa. Exigir además que la reparación no reduzca el número de aserciones, o un segundo voto de otra familia.

### 2.2 Dar a G0 el contenido real de los adjuntos
- **Problema (confirmado):** los adjuntos se evalúan con `contenido=b""`. El escaneo de secretos, la inyección indirecta y la cuota de bytes operan sobre cero bytes. PII dentro de archivos no activa `contiene_sensibles` ni la degradación P1→P0.
- **Dónde:** `app/motor.py:606-612`, `app/compuertas.py:171-193`.
- **Mejora:** leer el contenido (con tope de tamaño) antes de `evaluar_g0`. Revisar también que el anti-injection no falle abierto (`app/compuertas.py:212`, `except Exception: pass`).

### 2.3 Cancelar y reanudar
- **Problema (confirmado):** `cancelacion_solicitada` busca cualquier job histórico de la tarea con `cancel_requested`, no el vigente. Tras cancelar, cada reanudación termina en `TrabajoCancelado`.
- **Dónde:** `app/cola.py:249-269`, `app/selector.py:130`.
- **Mejora:** consultar por el `job_id` actual, o limpiar la bandera al reencolar. Añadir prueba de regresión cancelar → reanudar.

### 2.4 Reanudar tras fallo en corrección
- **Problema (reportado, con snippet):** el detector de convergencia se siembra con el historial y la ronda ya registrada se vuelve a registrar con el mismo hash. La tarea termina `rechazada` por `NO_CONVERGENCIA_ESTADO_REPETIDO` sin intentar corregir.
- **Dónde:** `app/motor.py:674-678`, `app/autonomia.py:89`.
- **Mejora:** no volver a registrar una ronda que ya está en el historial.

### 2.5 Circuit breaker que no se atasca
- **Problema (reportado):** si la sonda `HALF_OPEN` termina en error no transitorio o en excepción, nadie limpia `probe_in_flight`. Queda `HALF_OPEN_BUSY` hasta reiniciar.
- **Dónde:** `app/selector.py:295-299`.
- **Mejora:** liberar la sonda en un `finally`.

### 2.6 Consenso multi-familia que falle cerrado
- **Problema (reportado):** si el segundo revisor falla queda un solo voto; "escalar a humano" solo emite un evento y nunca pasa a `esperando_aprobacion`.
- **Dónde:** `app/motor.py:383`, `:394-420`.
- **Mejora:** sin segundo voto, el resultado es INCIERTO. El escalado debe pausar de verdad la tarea.

### 2.7 Revisor de imagen de familia distinta
- **Problema (reportado):** `vertex:gemini-vision` revisa a `vertex:gemini-2.5-flash-image` y `codex:` revisa a `codex:image_generation`, contra ADR-002. Multimedia se autoaprueba con `G2-Media` sin revisión semántica.
- **Dónde:** `app/especiales.py:138`, `:154`, `:393`.
- **Mejora:** aplicar el mismo veto de familia que ya usa el selector para los roles juez.

### 2.8 Otros estados sin salida
- **Python sin tests del productor:** el dictamen es INCIERTO fijo sin llegar al revisor (`app/motor.py:247-253`). Mejora: exigir tests en el plan o permitir rutas nuevas en la corrección.
- **`nuevo_turno` limpia claves que nadie escribe** y deja `incertidumbre`, `historial_convergencia` y `verificacion_cierre` del turno anterior (`app/estado.py:322-332`).
- **Reintentos de la cola inertes:** `motor.ejecutar` traga toda excepción, así que backoff y dead-letter nunca aplican.

---

## Bloque 3 · P1 · Invariantes del proyecto

### 3.1 Tope de costo solo en `aplicacion_activa`
- **Problema (confirmado):** `max_costo_usd = 2.50` detiene la corrección con `PRESUPUESTO_COSTO_AGOTADO` en cualquier modo FinOps, usando el costo estimado que reportan los CLIs de suscripción plana.
- **Dónde:** `app/autonomia.py:18`, `:26`, `:109`; `app/motor.py:700`.
- **Mejora:** aplicar ese paro solo en `aplicacion_activa` y leer el tope de `inventario/precios_modelos.json`.

### 3.2 Cero precios y topes en código
- **Problema (reportado):** hay tarifas, créditos y topes como constantes en unos 15 módulos. Neon y Upstash nunca leen sus cuotas del JSON, así que editarlo no cambia nada.
- **Dónde:** `app/e2b_integracion.py:32-35`, `app/azure_provision.py:164`, `app/azure_recursos.py:32`, `app/observabilidad.py:520-521`, `app/gobierno_claves.py:215`, `app/server.py:234`, `app/blender_estudio.py:1786`, y los `*_integracion.py` de groq, tavily, cerebras, cohere, fred, tiingo, nvidia y wolfram.
- **Mejora:** mover todo al catálogo y ampliar la prueba AST de `verificar_finops.py` a todo `app/` y `evaluacion/`.

### 3.3 Catálogo verificable
- **Problema (reportado):** solo hay una `fecha_vigencia` global y una única `fuente_oficial_url` (Vertex) para todas las familias. El validador no cubre `cuotas_*`, bolsas ni guardas.
- **Dónde:** `inventario/precios_modelos.json`, `app/finops.py` (`validar_catalogo_precios`).
- **Mejora:** fecha y fuente por entrada, y validación de todas las secciones.

### 3.4 Retirar PII de archivos versionados
- **Problema (confirmado):** hay un correo personal en `MEMORIA_DISENO_OR27.md`, `PLAN_MAESTRO_OR27.md` y `app/verificar_azure.py`.
- **Mejora:** sustituirlo por un marcador. Considerar si hace falta limpiar el historial de git. Añadir `debug.log`, `*.log` y `*.sqlite` a `.gitignore`.

### 3.5 Guardas de cuota que fallen cerrado
- **Problema (reportado):** las guardas suman en Python sobre un máximo de 5000 filas del ledger, así que los topes mayores nunca se disparan. Varias tienen `except Exception: pass` que deja el consumo en 0. Los contadores de Upstash y Mistral OCR viven en memoria y se reinician con el proceso.
- **Dónde:** `app/finops.py:1160-1183`, `app/upstash_integracion.py:60-61`, `app/mistral_ocr.py:104`.
- **Mejora:** `SUM/COUNT ... WHERE provider = ?` en SQL (como ya hace `app/lyria_integracion.py:225`), persistir los contadores y fallar cerrado.

### 3.6 No registrar gasto real como cero
- **Problema (reportado):** Mistral OCR se registra con el proveedor de suscripción plana; Vertex, GCP y las API de Anthropic/OpenAI quedan siempre en desembolso 0 aunque se agoten los créditos.
- **Dónde:** `app/mistral_ocr.py:164`, `app/finops.py:248`, `:309`.
- **Mejora:** guarda sobre cada bolsa de créditos y desembolso real cuando se supere.

### 3.7 Aritmética de tokens y conciliación
- **Doble conteo:** `extraer_tokens_dict_uso` no resta caché del input ni razonamiento del output (`app/finops.py:428-480`); infla `api_equivalente_usd` y el ahorro.
- **Modelos sin precio:** caen en silencio a la tarifa de familia (`app/finops.py:190`, `:198`). Mejora: guardar `tarifa_resuelta` en el ledger y avisar.
- **Moneda:** la conciliación con BigQuery suma `billed_cost` sin convertir de MXN a USD (`app/finops_conciliacion.py:279-286`).

### 3.8 Append-only y cadena hash reales
- **Problema (reportado):** la cadena se serializa con un lock de hilo; con dos procesos se bifurca. Las filas sin hash se aceptan como "legado" y el verificador reporta `integro: True`. El append-only es un `GRANT` que se omite en silencio si el rol no existe.
- **Dónde:** `app/eventos.py:110-149`, `app/cumplimiento.py:27`, `:78-81`, `app/almacen/postgres.py:283-318`, `app/almacen/schema_postgres.sql:341-369`.
- **Mejora:** `pg_advisory_xact_lock` por `task_id`, calcular el hash al drenar el spool, HMAC con pepper, incluir `seq` y `created` en el hash, y un trigger que impida `UPDATE`/`DELETE`.

---

## Bloque 4 · P1 · Verdad de la evidencia

### 4.1 Volver a 54/54 con pruebas herméticas
- **Problema (confirmado):** `app.verificar_kaggle::test_07` falla en esta máquina. Espera `kaggle_gpu` y obtiene `modal_gpu` porque no aísla `modal_ejecucion_lista()`.
- **Dónde:** `app/verificar_kaggle.py:280`, `app/gcp_ejecucion.py:123-137`.
- **Mejora:** parchear `modal_ejecucion_lista` y `e2b_ejecucion_lista` en la prueba. Revisar el resto de suites en busca de la misma dependencia del estado de la máquina.

### 4.2 Commitear las iteraciones 8–13
- **Problema (confirmado):** 56 archivos nuevos y 40 modificados (ADR-034 a ADR-046) están sin commit. El CI remoto nunca los ha validado y un fallo de disco o de OneDrive los pierde.
- **Mejora:** commits separados por ADR, después de resolver 3.4.

### 4.3 CI que valide de verdad
- **Problema (confirmado en el workflow):** `timeout-minutes: 15` frente a una batería de unos 20 minutos en local; el job se llama `verify-windows-and-linux` y solo corre en Ubuntu; falta PyMuPDF (`import fitz` en `app/verificar_empresa1_universal_editorial.py:36`); solo se comprueba la sintaxis de `ui.js`.
- **Dónde:** `.github/workflows/ci.yml`.
- **Mejora:** subir el timeout o paralelizar suites, añadir matriz Windows, instalar dependencias desde un archivo de requisitos, y añadir `node --check` de `empresas_ui.js` y `guia_datos.js`.

### 4.4 Arreglar los dos bugs del servidor MCP
- **Redacción de salida muerta (confirmado):** `_sanitizar_salida_mcp` lee `hallazgos` y `texto_redactado`; el redactor devuelve `tipos` y `texto` (`app/mcp_servidor.py:60-71`).
- **Funciones inexistentes (confirmado):** se llama a `ejecutar_codigo_e2b` y `ejecutar_sandbox_gpu_modal`; las reales son `ejecutar_sandbox_e2b` y `ejecutar_sandbox_modal` (`app/mcp_servidor.py:656`, `:666`).

### 4.5 Conectar o eliminar el código sin llamador
- **Problema (confirmado para RBAC, reportado para el resto):** solo se invocan desde pruebas: `exigir_permiso_agente` / `verificar_permiso_agente`, 7 de las 12 defensas de alineación, `PLAN_DAG` y `paralelizar_pasos`, `evaluar_g2`, `ENTREGA_PARCHES` / `aplicar_parches_archivos`, y la rama G1 de `runtime_spec`.
- **Dónde:** `app/seguridad_llm.py:563-600`, `app/alineacion_defensas.py`, `app/contratos.py:28`, `app/motor.py:156`, `app/compuertas.py:392-446`.
- **Mejora:** decidir caso por caso. Lo que se conserve debe tener un llamador en el flujo y una prueba que pase por él.

### 4.6 Redacción PII y anti-injection con menos huecos
- **Problema (reportado):** no se detectan teléfonos, CURP/RFC en minúsculas, `Authorization: Bearer`, `github_pat_`, `hf_`, `xoxb-`, `sk_live_`, `ya29.` ni IBAN. La consola SSE redacta con `redactar_emails=False`. Los patrones de inyección son literales.
- **Dónde:** `app/seguridad_llm.py:13-101`, `app/eventos.py:253`.
- **Mejora:** ampliar patrones, añadir casos negativos a la suite y aplicar el sobre `nonce` también a los adjuntos del usuario.

### 4.7 Suites reales dentro del circuito
- **Problema (confirmado):** `verificar_web` (Playwright), `verificar_docker`, `verificar_embeddings`, `verificar_azure_real` y `evaluacion.comprobar` están fuera del runner.
- **Mejora:** un segundo perfil de ejecución ("integración") que las incluya, lanzado a mano o de forma programada.

### 4.8 Contador honesto
- **Problema (reportado):** el runner cuenta por proceso y un `skipTest` cuenta como verde (por ejemplo, Blender real se salta en CI).
- **Mejora:** reportar pruebas ejecutadas, saltadas y fallidas por suite.

---

## Bloque 5 · P2 · Honestidad del portafolio

### 5.1 Marcar el modo degradado
- **Problema (reportado):** si el modelo falla o se está offline, `#empresas` cae en silencio a plantilla y entrega con veredicto APROBADO. Lyria/MiniMax caídos producen un WAV senoidal presentado como canción.
- **Dónde:** `app/empresas_gemelas.py:677`, `:691`; `app/lyria_integracion.py:843-845`, `:899-908`.
- **Mejora:** campo `modo_degradado` en el veredicto y en la UI; nunca APROBADO sin motor real.

### 5.2 Reetiquetar o dar señal real a lo de resultado fijo
- **Problema (reportado):** dailies que siempre aprueban, turnover que siempre acepta, Kill-Gate que lee banderas que nadie escribe, scores de prospectiva literales, y un gemelo de hardware con latencia constante que nunca puede fallar.
- **Dónde:** `app/empresas_corporativo.py:1428`, `:1561`; `app/empresas_ai_engineering.py:431`; `app/empresas_prospectiva.py:1417-1498`; `app/axion_physical_ai.py:468`, `:596-641`.
- **Mejora:** o se alimentan de datos reales de la corrida, o se etiquetan como demostración en código, UI y documentación.

### 5.3 Productos que dependan del encargo
- **Problema (reportado):** en Blender cualquier solicitud recibe una de 7 mallas fijas, y la compuerta watertight audita la malla propia, no la salida de Blender. Hay un libro completo preescrito para un brief concreto.
- **Dónde:** `app/blender_estudio.py:702-779`, `:1628`; `app/empresas_editorial_universal.py:195-420`.
- **Mejora:** auditar el archivo que Blender realmente produce; retirar el contenido preescrito o marcarlo como ejemplo.

### 5.4 Biblioteca científica sin citas sintéticas
- **Problema (reportado):** al menos 5 referencias tienen DOI o arXiv de formato inventado, y varias reales llevan el año alterado.
- **Dónde:** `app/empresas_corporativo.py:341`, `:401`, `:778`; `app/empresas_prospectiva.py:319`, `:532`; `app/empresas_ai_engineering.py:39-69`.
- **Mejora:** eliminar las sintéticas, corregir metadatos y verificar cada identificador contra Crossref/arXiv antes de volver a afirmar "obras verificadas".

### 5.5 Coherencia técnica CAN
- **Problema (reportado):** el CRC-15 está bien implementado, pero se aplica a un encuadre propio y se llama "CAN-FD". CAN-FD real usa CRC-17/21 con stuff-count.
- **Dónde:** `app/axion_physical_ai.py:359`.
- **Mejora:** renombrar a CAN clásico o implementar el CRC de CAN-FD.

### 5.6 Verificaciones que se afirman sin hacerse
- Ilustraciones registradas como "aprobada sin texto ni artefactos" comprobando solo el tamaño (`app/empresas_editorial_universal.py:670-698`).
- `provenance` SynthID/C2PA como literal y `token_source="exact"` con tokens estimados (`app/lyria_integracion.py:685-707`).
- Compuerta de vídeo que solo busca `ftyp` (`app/blender_estudio.py:1578`).
- **Mejora:** registrar solo lo que se comprobó.

### 5.7 Integraciones nunca probadas contra el servicio real
- **Problema (reportado):** Lyria 4 y el exportador ATIF-v1.7 solo se han probado con dobles propios.
- **Mejora:** una prueba en vivo de cada una, o declarar el estado "no verificado contra el servicio" en la documentación.

---

## Bloque 6 · P2 · Evaluación real

### 6.1 Repetir la batería sobre el código actual
- **Problema (reportado):** el 60/60 es del 18-dic, de una sola repetición, y anterior a las iteraciones 6–13.
- **Mejora:** batería de 15 casos con al menos 3 repeticiones. Requiere autorización explícita de inferencia y costo.

### 6.2 Casos negativos
- **Problema (reportado):** el conjunto final no tiene entregas incorrectas, así que la tasa de falsos aprobados del revisor interno es desconocida. El revisor discrepa del oráculo en 25 de 60 turnos.
- **Mejora:** añadir entregas defectuosas sembradas y medir precisión y exhaustividad del revisor.

### 6.3 Quitar el sobreajuste al benchmark
- **Problema (reportado):** quedan reglas específicas de los casos en los prompts del arnés y en los contratos.
- **Dónde:** `app/verificacion.py:192-193`, `app/contratos.py:148-150`, `:183-186`.
- **Mejora:** generalizar o retirar esas reglas y validar con casos nuevos que el arnés nunca haya visto.

### 6.4 Oráculos de análisis con contenido
- **Problema (reportado):** los oráculos A1–A5 son búsqueda de subcadenas; pasa cualquier informe que contenga las palabras esperadas. Afecta a 20 de los 60 turnos.
- **Dónde:** `evaluacion/oraculos/A1.py` a `A5.py`, `evaluacion/oraculos/comun.py:17-21`.
- **Mejora:** oráculos que verifiquen hallazgos concretos contra el proyecto analizado.

### 6.5 Eval Gate, MAST y GEPA que midan el sistema
- **Problema (reportado):** el Eval Gate no evalúa ninguna salida de modelo; `pass^k` se calcula sobre literales; GEPA es una tabla de palabras clave con puntuación por fórmula.
- **Dónde:** `evaluacion/eval_gate.py`, `evaluacion/confiabilidad_mast.py:187-192`, `evaluacion/optimizar_prompts_gepa.py:22-46`, `:154`.
- **Mejora:** alimentar `pass^k` con corridas reales, añadir fixtures grabadas al gate, y renombrar GEPA a lo que es mientras no optimice con evaluación real.

### 6.6 Pruebas de contrato y de concurrencia
- **Conectores:** no hay fixtures grabadas; los dobles los escribió el mismo autor. Mejora: grabar una respuesta real por conector.
- **Cola:** un solo test secuencial dependiente del reloj. Mejora: reclamo concurrente con varios hilos y, en el perfil de integración, `SKIP LOCKED` contra Postgres real.
- **Cadena hash:** prueba con dos escritores simultáneos.
- **Path traversal y auth:** pruebas sobre `GET …/archivo/{path}` y sobre los endpoints sin cabeceras de navegador.

---

## Bloque 7 · P3 · Mantenibilidad y documentación

### 7.1 Partir `server.py`
- **Problema (confirmado):** 2983 líneas con middleware, unos 25 integradores y lógica de negocio.
- **Mejora:** `APIRouter` por dominio con `Depends(auth)`, de modo que un endpoint sin autenticación sea difícil de escribir por descuido.

### 7.2 Reducir funciones y archivos gigantes
- `ejecutar_flujo_corrida` mide unas 960 líneas (`app/empresas_gemelas.py:1953-2911`); `dictaminar` unas 230, `ejecutar` unas 190 y `Selector.pedir` unas 220.
- Hay 16 helpers duplicados entre los `empresas_taller_*.py`.
- `ui.js` tiene 2600 líneas y 43 globales; la lista de carriles está duplicada en `server.py`, `index.html` y `ui.js`.

### 7.3 Migraciones de esquema versionadas
- **Problema (reportado):** `asegurar_esquema_postgres_completo` solo detecta tablas faltantes; una columna nueva en una tabla existente no se aplica nunca. SQLite crea tablas de forma perezosa con `ALTER` ad hoc.
- **Dónde:** `app/almacen/postgres.py:245-272`.

### 7.4 Dependencias declaradas y fijadas
- **Problema (reportado):** rangos sin lock. Se usan sin declarar openpyxl, pypdf, reportlab, python-docx, python-pptx, pymupdf, playwright, trimesh, wasmtime, e2b y modal.
- **Mejora:** un archivo de requisitos completo con lock, usado también por el CI.

### 7.5 Unificar versión y conteos
- **Problema (confirmado):** README dice v4.5 con 26 suites; `pyproject.toml` 4.2.0 con 24; FastAPI 4.1; el servidor MCP y `index.html` v6.0; la cabecera de la memoria v6.1 con 44; la bitácora v6.9 con 54.
- **Mejora:** una sola fuente de versión leída por todos, y que la lista de suites de `pyproject.toml` se genere desde `app/ejecutar_pruebas.py` o desaparezca.

### 7.6 Decir la verdad sobre el despliegue
- **Problema (reportado):** el almacén por defecto es SQLite dentro de OneDrive; Postgres solo se activa con `OR27_DB_BACKEND=postgres`. Arrancar una segunda réplica marca como interrumpidas las tareas de la primera (`app/estado.py:73-80`). Los CLIs y DPAPI atan el sistema a una sesión Windows.
- **Mejora:** documentar "nodo único con estado remoto opcional" en lugar de "100 % cloud multi-réplica", o resolver primero 3.8 y el arranque.

### 7.7 Previews y costo en nube
- Las Signed URLs de 60 minutos quedan fijas en el entorno del servicio y el arranque en frío posterior falla (`app/gcp_preview.py:200-202`).
- No hay recolector de previews; `iniciar_or27_cloud.ps1` enciende Cloud SQL y nada lo apaga.
- El contenedor con código generado recibe tokens de Upstash/QStash de la cuenta (`app/gcp_preview.py:246-256`).
- El Job de Cloud Run se crea sin restricción de red de salida (`app/gcp_provision.py:329-340`).

### 7.8 Frontend
- El token CSRF viaja en la query del SSE aunque ya existe la cookie (`app/ui.js:658-660`).
- `ingestOR27Event` no deduplica por `seq` (`app/ui.js:546-556`).
- El SSE de empresas no reconecta y cae a polling de 900 ms (`app/empresas_ui.js:1415-1419`).
- Unas 70 de las 134 rutas del backend no tienen consumidor en la UI.

---

## Lo que no hay que tocar (funciona bien)

- CAS por `generation` y capturas idempotentes: la reanudación y el doble reclamo se sostienen.
- Veto de misma familia para roles juez en el selector, con fallo cerrado si no hay candidato.
- Sandbox Docker de Python: sin red, solo lectura, UID no root, límites de recursos.
- Descarga de artefactos sin path traversal y con verificación SHA-256.
- Comparación de secretos en tiempo constante, bind en `127.0.0.1`, sin CORS abierto, `TrustedHostMiddleware`.
- UI construida con `textContent`, sin XSS; guía con 16 categorías y 128 tareas reales.
- Aislamiento de estado en las suites (parchean `db.DB` y `db.TASKS` a un temporal).

## Orden sugerido de ejecución

1. Bloque 1 completo y mejoras 2.1 y 2.2 (cierran los cuatro críticos).
2. Resto del bloque 2 y mejoras 4.1, 4.4 (bugs pequeños y confirmados).
3. Mejoras 3.4 y 4.2 (retirar PII y commitear), después 4.3.
4. Bloque 3 restante.
5. Bloques 5 y 6, que necesitan decisiones de alcance y, en el caso de 6.1, autorización de inferencia.
6. Bloque 7 de forma continua.
