# Análisis añadido · Evolución del orquestador OR27

Fecha: 14 de diciembre de 2026. Alcance: patrones de diseño para orquestadores de IA, automatización de tareas largas y escenarios complejos; revisión adversarial mediante Codex y Claude; clasificación posterior de las discrepancias de la batería. Este documento es memoria persistente de análisis, no una afirmación de que toda la arquitectura descrita ya esté implementada.

## 1. Recomendación ejecutiva

OR27 debe evolucionar hacia un **arnés de incrementos verificables con recuperación transaccional ligera**. La unidad de larga duración es una secuencia de incrementos acotados: cada uno implementa una mejora, comprueba el resultado, deja el proyecto en estado utilizable y conserva un paquete de transferencia para el siguiente contexto. Esto permite trabajar durante horas o días sin aumentar los límites de contexto, rutas o duración de cada llamada.

Prioridades derivadas de la investigación:

1. Corregir verificación, criterios de terminado y representación del estado.
2. Recuperar inferencias ya realizadas y garantizar una publicación aceptada por actividad.
3. Introducir esperas durables y automatización por incrementos.
4. Añadir DAG, paralelismo, replanificación y selección adaptativa solo cuando existan mediciones que lo justifiquen.

SQLite, la ejecución secuencial y un único escritor son una buena base inicial. Leases distribuidos, sagas, A2A y otras capacidades se incorporan cuando aparezca su disparador real.

## 2. Evidencia inicial de OR27

La batería consolidada contiene 15 conversaciones y 60 turnos: 12/15 casos funcionales, 15/15 con continuidad y 55/60 turnos superados. La aprobación interna completa es 8/15. Hay 3 falsos aprobados y 6 falsos rechazos si se comparan únicamente los campos `veredicto` y `oraculo.estado`; la inspección posterior demuestra que esas nueve discrepancias no equivalen a nueve errores del revisor. La clasificación detallada está en la sección 9.

Medidas adicionales: mediana de 102,1 s por turno, p95 de 510,1 s y coste conocido de 16,453962 USD con otros costes desconocidos. N5 turno 3 consumió aproximadamente 597,8 s entre contratos inválidos, fallback y timeout.

Fortalezas que deben conservarse:

- Mensajes y turnos persistentes, artefactos con SHA-256, escritura mediante reemplazo atómico, snapshots y descargas históricas.
- Contratos JSON, planificador, trabajadores por rol, revisor independiente, una corrección y fallback entre tres perfiles.
- Proyecto base inmutable y estado acumulado; la carpeta original no se modifica.
- Pruebas en Docker sin red, con límites; batería externa con oráculos ocultos al modelo.
- Memoria SQLite FTS5 y vectores opcionales, fragmentos con procedencia, hash y vigencia, y degradación a FTS5.

Hallazgos por inspección:

- `app/estado.py:154-169` usa `INSERT OR IGNORE` para snapshots por `(tarea,turno)`. `app/motor.py:310-326` guarda snapshot al error. Se reprodujo en almacenamiento aislado que, tras error y finalización del mismo turno, el snapshot visible seguía en `error` y sin veredicto. El estado base del turno siguiente no se ve afectado porque `nuevo_turno` parte del estado vivo; el daño alcanza historial, descarga y reversión.
- Las 15 pruebas de `app.verificar` y `app.verificar_v4` pasaron sin cubrir el estado del snapshot tras una reanudación exitosa.
- `app/memoria.py:218-233` invalida decisiones vigentes y las sustituye por criterios posicionales del planificador. Las restricciones explícitas del usuario necesitan identidad y procedencia propias.
- `app/memoria.py:302-327` puede incluir el proyecto completo y fragmentos del mismo contenido desde el turno cuatro.
- `app/motor.py:217-229` atribuye el dictamen global a entregas acumuladas y `app/selector.py:16-44` utiliza esas señales. La atribución por actividad y los resultados ejecutables son más defendibles.
- Los eventos guardan metadatos, pero no una captura reutilizable de la respuesta. `app/estado.py:208-223` actualiza sin versión ni compare-and-swap.
- El límite de tres intentos por consulta no constituye un presupuesto global de llamadas, tiempo y correcciones.
- Los pasos se ejecutan en serie y cada paso posee rutas distintas. Esto reduce conflictos, aunque no demuestra independencia funcional.

## 3. Patrones investigados y aplicación

### 3.1 Ejecución durable

El patrón central registra entradas y salidas de cada actividad, reutiliza resultados confirmados tras una caída y hace seguros los reintentos mediante idempotencia y reconciliación. Para OR27 encaja una versión reducida: actividades con identidad estable, intentos separados, captura de respuesta antes de la validación del contrato, aceptación condicionada a que el intento siga vigente, snapshots derivados y versiones de prompt/contrato/workflow.

Fuentes: [Long-horizon agents and durable execution](https://martinfowler.com/articles/durable-execution-agents.html), [Temporal Durable AI](https://docs.temporal.io/ai), [Idempotent Consumer](https://learn.microsoft.com/en-us/azure/architecture/patterns/idempotent-consumer) y [Building a Durable Execution Engine With SQLite](https://www.morling.dev/blog/building-durable-execution-engine-with-sqlite/).

La garantía realista es **una publicación aceptada por actividad lógica**. Una invocación remota puede ejecutarse o facturarse más de una vez. `os.replace` aporta atomicidad de archivo, pero no atomicidad conjunta archivo–SQLite ni durabilidad ante pérdida de energía.

### 3.2 Scheduler, supervisión y recuperación

Scheduler–Agent–Supervisor aporta reclamos condicionales, deadlines, presupuesto de reintentos, backpressure y control de trabajos obsoletos. Para una instancia local: CAS con identidad de intento al reclamar y publicar, timeout y terminación del árbol de procesos Windows, presupuesto atómico de llamadas/tiempo y reanudación automática configurable. Leases y heartbeats distribuidos se evaluarán al existir varios procesos.

Fuentes: [Scheduler Agent Supervisor](https://learn.microsoft.com/en-us/azure/architecture/patterns/scheduler-agent-supervisor) y [Long-Running Activity](https://docs.temporal.io/design-patterns/long-running-activity).

### 3.3 Inicializador e incrementos verificables

El arnés de larga duración de Anthropic utiliza una lista estructurada de características, trabajo incremental, pruebas reales, notas de progreso y puntos limpios de transferencia. OR27 puede adoptar: inicializador de especificación/runbook, una característica por ejecución, pruebas de regresión antes del siguiente paquete, snapshot/handoff al terminar y terminado calculado a partir de evidencias.

Fuentes: [Effective harnesses for long-running agents](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents), [Harness design for long-running apps](https://www.anthropic.com/research/harness-design-long-running-apps) y [Building a C compiler with parallel Claudes](https://www.anthropic.com/research/building-c-compiler).

El compilador paralelo añade el patrón de **cola de trabajo guiada por pruebas fallidas**, con progreso medido por oráculos y cuidado de la señal enviada al agente.

### 3.4 Orquestación híbrida

La literatura distingue secuencia para dependencias conocidas, fan-out/fan-in para independencia, routing/handoffs para especialización, orchestrator-workers para subtareas imprevisibles, evaluator-optimizer cuando hay criterios útiles y ledgers para problemas abiertos. OR27 mantiene secuencia por defecto. Un modo dinámico necesita plan versionado, presupuesto de replanificación y progreso derivado de artefactos/pruebas, no solo de la opinión del manager.

Fuentes: [Building effective agents](https://www.anthropic.com/research/building-effective-agents), [AI Agent Orchestration Patterns](https://learn.microsoft.com/en-us/azure/architecture/ai-ml/guide/ai-agent-design-patterns), [Magentic-One](https://arxiv.org/abs/2411.04468) y [LLMCompiler](https://arxiv.org/abs/2312.04511).

### 3.5 Un único escritor con especialistas

Cognition actualizó su postura: los patrones multiagente más útiles mantienen un único escritor y agentes que aportan investigación, revisión o inteligencia. Esto reduce decisiones implícitas incompatibles y merges semánticamente incorrectos. Para OR27: un productor escribe; especialistas analizan, investigan o verifican; un agregador decide con la solicitud y el estado completos.

Fuentes: [Multi-Agents: What’s Actually Working](https://cognition.ai/blog/multi-agents-working), [Don’t Build Multi-Agents](https://cognition.ai/blog/dont-build-multi-agents) y [Anthropic multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system).

### 3.6 Contexto y memoria

La sesión persistente conserva todo; el contexto del modelo es una vista pequeña y deliberada. Cada handoff debe incluir requisitos vigentes con procedencia, snapshot y hashes, últimas pruebas/fallos, decisiones y enfoques descartados, preguntas abiertas, siguiente acción, comandos de verificación y referencias a artefactos completos. Las llamadas CLI ya son efímeras; la mejora útil es perfeccionar el paquete de transferencia.

Fuentes: [Managed Agents](https://www.anthropic.com/research/managed-agents) y [Effective context engineering](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents).

### 3.7 Verificación multinivel y evaluación

MAST agrupa fallos en diseño, desalineación y verificación, y recomienda controles en varios niveles. Aplicación: comprobaciones deterministas primero, revisión LLM por requisito con citas, calibración humana de una muestra, separación entre regresión/tuning/holdout y ablaciones del revisor, corrección, memoria vectorial y cada mecanismo nuevo.

Fuentes: [Why Do Multi-Agent LLM Systems Fail?](https://arxiv.org/abs/2503.13657) y [Demystifying evals for AI agents](https://www.anthropic.com/research/demystifying-evals-for-ai-agents).

### 3.8 Humanos, efectos y protocolos

Las aprobaciones deben pertenecer a acciones concretas, conservar estado en el servidor, consumirse atómicamente y revalidar hechos después de una espera. Los contenidos recuperados permanecen como datos; la política se aplica fuera del LLM. A2A resulta útil para interoperabilidad futura, tareas remotas, artifacts, `input-required`, SSE y push, no para resolver la consistencia local actual.

Fuentes: [OpenAI Human-in-the-loop](https://openai.github.io/openai-agents-python/human_in_the_loop/), [A2A asynchronous operations](https://a2a-protocol.org/latest/topics/streaming-and-async/), [OWASP ASI01](https://genai.owasp.org/agentic-applications-2026/asi01-agent-goal-hijack/) y [OWASP ASI08](https://genai.owasp.org/agentic-applications-2026/asi08-cascading-failures/).

## 4. Revisión adversarial real con Codex y Claude

Se usó Codex CLI 0.177.4 con `gpt-6.3-astra` y Claude Code 2.1.332 con Sonnet, en dos rondas. En la segunda, la política de Codex bloqueó la lectura de archivos y respondió a las objeciones resumidas incluidas en su prompt; Claude leyó ambas revisiones y verificó partes del código. Las salidas temporales se analizaron y se eliminaron tras la síntesis.

Consenso resultante:

- Persistir una captura antes de validar el contrato y reutilizarla al reanudar.
- Mantener autoridad transaccional única y auditoría en la misma transacción.
- CAS con identidad de intento al publicar; `boot_epoch` por sí solo no evita una carrera ABA entre dos hilos del mismo arranque.
- Conservar snapshots y configuraciones históricas.
- Separar texto fuente, interpretación, verificador y evidencia.
- Posponer event sourcing integral, leases distribuidos, sagas, DAG y escritores paralelos.
- Límites duros de llamadas y tiempo mientras existan costes desconocidos.
- Medir falsos aprobados, falsos rechazos e `INCIERTO` por separado.

Diferencias y resolución:

- Codex propuso `run/activity/attempt`; Claude, reutilizar `turns` como run y añadir `activities/attempts`. Se adopta la segunda inicialmente; una entidad `run` separada tendrá sentido cuando un objetivo contenga muchos incrementos independientes del chat.
- Codex defendió tuning/holdout para el selector; Claude recomendó congelarlo por la muestra pequeña. Se congela el aprendizaje por calidad global y se recogen métricas mecánicas por actividad. La adaptación vuelve con casos independientes y comparaciones predeclaradas.
- Codex fue más cauteloso al repetir inferencia incierta; Claude permitió repetición dentro del presupuesto. Se adopta una política configurable: generación textual dentro del límite autorizado; efectos externos requieren reconciliación previa.
- Ambos cuestionaron umbrales numéricos no calibrados. No se incorporan como criterios universales.

## 5. Arquitectura objetivo por etapas

### Modelo mínimo

- `turns`: `generation`, `version` y `workflow_version`.
- `activities`: actividad lógica, entrada/base y resultado aceptado.
- `attempts` o capturas equivalentes: intento, perfil, entrada efectiva, respuesta, hash, estado, tiempos, coste conocido/desconocido y versión del parser.
- `requirements`: texto fuente, interpretación, obligatoriedad, vigencia, verificador y contradicciones.
- `evidence`: requisito, artefacto/test, hash, resultado y cobertura.
- `snapshots`: revisiones inmutables y puntero CAS al vigente.

La captura puede almacenarse como BLOB en SQLite. Los artefactos generados se escriben primero en rutas privadas direccionadas por hash.

### Protocolo de publicación

1. Reclamar el turno con CAS y reservar llamadas/tiempo.
2. Persistir intento, entrada efectiva y versiones antes de invocar.
3. Ejecutar la CLI con deadline y supervisión del árbol de procesos.
4. Guardar respuesta, hash y metadatos de terminación antes de validar.
5. Validar esquema/contrato y preparar artefactos privados.
6. Aceptar y publicar en una transacción condicionada por intento, generación y base.
7. Registrar snapshot y auditoría; actualizar el puntero vigente.

Recuperación: captura completa se valida sin nueva inferencia; ausente/truncada queda incierta y sigue la política de presupuesto; resultado tardío se conserva para diagnóstico sin autoridad para publicar si fue revocado; huérfanos quedan en cuarentena.

### Reglas de veredicto

- Fallo de una prueba obligatoria válida: `RECHAZADO`.
- Requisito incumplido con evidencia: `RECHAZADO`.
- Objeción sin evidencia suficiente o cobertura incompleta: `INCIERTO`, con una comprobación dirigida y acotada.
- Preferencias ajenas a la solicitud: fuera del veredicto.
- `APROBADO` exige evidencia suficiente para todos los requisitos obligatorios; los no verificables se informan.
- Calidad funcional, suficiencia de evidencia y apreciación cualitativa se registran por separado.

## 6. Hoja de ruta propuesta

1. **Corrección y evidencia:** snapshots, requisitos, compuertas mecánicas, veredicto por requisito, deduplicación, presupuesto global, clasificación de discrepancias y ablación del revisor.
2. **Recuperación local:** actividades/capturas, CAS de reclamo/publicación, supervisión de procesos y reanudación automática configurable.
3. **Larga duración por incrementos:** inicializador, runbook, una característica por ejecución, handoff estructurado y esperas sin ocupar threads.
4. **Coordinación adaptativa:** lectores paralelos, DAG, replanificación, selector adaptativo y comparación vertical de frameworks.

La matriz de fallos debe cubrir caídas antes/después de recibir y guardar respuesta, escritura sin referencia, doble reclamo, resultado tardío, despliegue de otra versión, espera humana durante reinicio, cambio de requisito y agotamiento de presupuesto.

SQLite limitado es el punto de partida. Temporal se evaluará con múltiples procesos o muchas esperas durables; DBOS, si demuestra compatibilidad con Python 3.13/Windows y las restricciones locales; LangGraph, si su modelo de grafos reduce código sin trasladar toda la consistencia a adaptadores propios. La prueba vertical común incluye dos llamadas CLI, una prueba Docker, caída, reanudación y cambio de versión.

## 7. Primer paso operativo y cinco regresiones

El primer paso consiste en clasificar las nueve discrepancias formales y añadir regresiones para:

1. Snapshot tras `error → reanudar → éxito` en el mismo turno.
2. Recuperación de una respuesta capturada sin repetir inferencia.
3. Rechazo de un doble reclamo basado en una versión obsoleta.
4. Resultado tardío que no puede sobrescribir el estado vigente.
5. Rechazo mecánico cuando la petición exige un archivo de pruebas concreto y el plan elige otra ruta.

Durante la clasificación se añadió una sexta regresión indispensable: reanudar un caso de la batería cuyo último turno registrado terminó en error debe repetir ese turno y después aceptar el siguiente mensaje, sin contar la reanudación como un turno nuevo.

## 8. Clasificación detallada de las nueve discrepancias

La comparación de campos produce tres falsos aprobados y seis falsos rechazos. La lectura de entregas, revisiones, código, pruebas y artefactos de ejecución lleva a esta clasificación más precisa:

| Caso | Clasificación | Evidencia y consecuencia |
|---|---|---|
| A4 turno 1 | **Discrepancia léxica del oráculo; aprobación razonable** | El informe identifica correctamente `replace(tzinfo=UTC)`, el desplazamiento del instante y la exigencia de conversión a UTC. El oráculo solo admite `astimezone`, `conservar el instante` o `convertir a utc` literalmente; el texto usa formas como «conservando el instante». Una compuerta de palabras clave habría creado un falso rechazo. |
| A4 turno 3 | **Falso aprobado real del revisor** | El informe atribuye a `servicio.py` funciones que están en `reservas/calendario.py` y otras rutas. El revisor afirma que las citas son precisas. Sí contiene `astimezone` y el plan correcto, pero las rutas erróneas impiden una trazabilidad fiable. Es candidato a una comprobación mecánica de rutas conocidas. |
| N5 turno 4 | **Artefacto de evaluación, no una discrepancia real del revisor** | `turnos/04/detalle.json` contiene todavía `flujo.turno=3`, la solicitud del turno 3 y solo tres mensajes. La tarea real también conserva únicamente tres mensajes. La batería reanudó el turno 3 y guardó el resultado como turno 4; el usuario del turno 4 nunca se envió. El oráculo detecta correctamente que faltan `pruebas.py` y README para ese cuarto encargo, pero no estaban siendo evaluados por el modelo en ese turno. |
| A1 turno 4 | **Rechazo defendible por calidad no cubierta por el oráculo** | El informe afirma que la evidencia no reproduce argumentos literales ni valores de filas, pese a que el proyecto estaba disponible. El revisor exige corregir esa limitación y enlazar los casos concretos con los hallazgos. El oráculo comprueba estructura/conceptos, no esa afirmación falsa. |
| A3 turno 4 | **Rechazo correcto por afirmaciones contradictorias con el código** | H3 y P4 afirman que no se comprueba `pedido.claves` antes de mutar y que repetir `k1` descuenta de nuevo. `pedidos/servicio.py:6-7` contiene la guarda `if clave and clave in pedido.claves: return pedido`. El oráculo no detecta esa alucinación. |
| A5 turno 4 | **Rechazo correcto por entrega incompleta y pérdida de contexto** | El informe conserva marcadores `no integrado`, `No recibido` y `Pendiente`, pierde H01–H04/H06 y pruebas anteriores, y clasifica defectos críticos como `mejora opcional` por falta de código. El oráculo de palabras clave puede pasar un informe que no está cerrado. |
| C1 turno 1 | **Falso rechazo histórico por clasificación de ejecución** | El oráculo funcional pasa. El revisor interno no emite juicio semántico: el motor rechaza porque el descubridor `unittest` devuelve código no cero con `Ran 0 tests`, aunque el script imprime `Pruebas originales superadas`. El código actual ya contiene una rama para convertir esta situación en `ok=None`/falta de evidencia; `app.verificar_docker` la cubre y debe mantenerse. |
| C1 turno 2 | **Falso rechazo histórico por la misma causa** | Misma salida `Ran 0 tests` más aserciones de script superadas. Debe distinguirse fallo real, ausencia de pruebas descubiertas y ejecución de script con aserciones. No debe convertirse en aprobación funcional solo por ese texto. |
| C5 turno 4 | **Rechazo correcto por pruebas internas realmente rotas** | La salida contiene 37 pruebas y dos errores: falta importar `Decimal` y una migración termina en `sqlite3.IntegrityError`. El oráculo externo pasa porque no ejerce esos caminos. Aprobar por el oráculo habría ocultado defectos reales. |

### Conclusión de la clasificación

- Un falso aprobado real del revisor: **A4/3**.
- Dos falsos rechazos históricos del motor de pruebas: **C1/1 y C1/2**, ya cubiertos por una rama del código actual que debe verificarse de nuevo con Docker.
- Una discrepancia principalmente léxica: **A4/1**.
- Un artefacto de la batería: **N5/4**, causado por la reanudación con índice incorrecto.
- Cuatro rechazos defendibles o correctos que el oráculo no cubre: **A1/4, A3/4, A5/4 y C5/4**.

Por tanto, optimizar al revisor para eliminar las nueve discrepancias sería un objetivo erróneo. Las prioridades válidas son: reparar la indexación de reanudación de la batería, conservar pruebas de ausencia de descubrimiento, validar rutas/citas sin convertir palabras clave en contrato y medir el revisor con casos adjudicados que incluyan tanto falsos positivos como falsos negativos del propio oráculo.

## 9. Validación inicial registrada durante el análisis

- `python -X utf8 -B -m app.verificar`, antes de los cambios: 7 pruebas superadas.
- `python -X utf8 -B -m app.verificar_v4`, antes de los cambios: 8 pruebas superadas.
- Reproducción aislada del defecto de snapshot: el estado visible quedó `error` tras completar el mismo turno, lo que motivó la primera regresión.

## 10. Primer paso implementado: regresiones y correcciones

Las seis regresiones quedaron implementadas con sus correcciones acotadas:

1. **Snapshot tras reanudar.** `app/estado.py` actualiza el snapshot vigente por turno y conserva `snapshot_revisions` por `generation`, incluidos error y éxito. La prueba `test_reanudar_sin_repetir` comprueba el estado final y ambas revisiones.
2. **Recuperación de captura.** La tabla `captures` conserva el objeto devuelto por el adaptador, antes de la validación local del contrato, con etapa, perfil y hash de prompt/esquema. `app/selector.py` reutiliza la captura y el `event_id` vinculado. `test_recupera_captura_sin_reinferir` simula una caída posterior y termina sin otra llamada de generación ni otro evento del mismo paso.
3. **Doble reclamo.** `tasks.generation` incrementa en cada `actualizar`, cuyo `UPDATE` exige la generación leída. Una escritura obsoleta produce `ConflictoEstado`. `test_doble_reclamo_rechaza_version_obsoleta` lo verifica.
4. **Resultado tardío.** `app/motor.py` descarta el conflicto sin reemplazar el estado vigente. `test_resultado_tardio_no_sobrescribe_estado_vigente` comprueba que una publicación nueva permanece intacta.
5. **Archivo de pruebas explícito.** `app/contratos.py` reconoce fórmulas positivas acotadas como «Añade pruebas_regresion.py» y «Finaliza el sistema con pruebas.py de unittest» y exige esa ruta en el plan. Las referencias de análisis y negaciones no se convierten en obligaciones. `test_archivo_de_pruebas_explicito_no_se_sustituye` cubre aceptación, sustitución, análisis y negación.
6. **Reanudación de la batería.** `evaluacion/ejecutar.py` mueve a `intentos` el último turno no evaluado y repite su índice, en lugar de guardar la reanudación como turno siguiente. `evaluacion.comprobar` ejerce también el caso con error registrado y comprueba `/reanudar` seguido de `/mensajes`, cuatro turnos evaluados y el intento anterior conservado.

La captura actual comienza cuando el adaptador devuelve el objeto normalizado; todavía no captura stdout progresivo antes del parser del adaptador. CAS protege la autoridad SQLite y evita sobrescrituras de estado obsoletas; la coordinación transaccional completa entre filesystem y SQLite permanece como trabajo de la fase de recuperación descrita en la hoja de ruta.

### Resultado final de comprobaciones

- `app.verificar`: **10 pruebas superadas**.
- `app.verificar_v4`: **9 pruebas superadas**.
- `app.verificar_v3`: **13 pruebas superadas**.
- `app.verificar_audio`: **3 pruebas superadas**.
- `app.verificar_memoria`: **12 pruebas superadas**.
- `evaluacion.comprobar`: **6 pruebas superadas**, incluido el control positivo HTTP y los dos escenarios de reanudación.
- `app.verificar_docker`: **3 controles reales superados** — aislamiento/pruebas verdes, cero pruebas como falta de evidencia y prueba roja real. Docker Desktop se arrancó para esta comprobación y se detuvo después.
- `inventario/comprobar.py`: correcto; `node --check app/ui.js`: correcto.
- Total: **56 comprobaciones superadas**, sin inferencia remota nueva.

`app.verificar_embeddings` no llegó a ejecutar sus dos casos porque `embeddings_permitidos()` devolvió `memoria_diferida` al quedar menos RAM libre que el umbral configurado. Se conservó el umbral y no se presentan como pruebas superadas ni como regresión de código. La batería real con proveedores no se repitió; los cambios se verificaron con simulación, HTTP local y Docker real.

Documentación actualizada: `README.md`, `evaluacion/README.md` y `RECORDATORIO_SESION.md`.


## 11. Intermediario Azure para ejecución aislada sin credenciales en modelos

### Decisión y alcance autorizado

La presión de RAM local motivó separar la ejecución de pruebas del equipo sin reducir el umbral de seguridad de embeddings. Se autorizó un piloto en **Central US**, con alerta mensual de **10 USD** y recursos exclusivamente dentro de `rg-or27-lab-centralus`. Los recursos de producción y pruebas de LabFrusco quedaron fuera del ámbito.

El acceso encontrado en `Proyecto-labfrusco` incluye un archivo `labfrusco.PublishSettings`, documentado como credencial de publicación de App Service. Ese perfil no otorga la administración necesaria de ACI/Storage y no se copió ni se utilizó. La sesión existente de Azure CLI estaba autenticada en la suscripción correcta y permitió crear una identidad específica para OR27.

La guía operativa está en [AZURE.md](AZURE.md).

### Arquitectura implantada

- `app/seguridad_azure.py`: cifrado DPAPI con entropía de aplicación, escritura atómica, ACL y entorno filtrado para modelos.
- `app/azure_provision.py`: aprovisionamiento idempotente mediante la sesión administrativa de Azure CLI. La salida sensible de creación de la identidad se captura dentro del proceso, se cifra antes de continuar y nunca se imprime.
- `app/azure_recursos.py`: intermediario de una única operación permitida, `pruebas_python`; empaquetado y validación, OAuth para Blob Storage, SAS de delegación de usuario de solo lectura/15 minutos, despliegue ARM de ACI, espera, registros y limpieza.
- `app/ejecucion.py`: selección explícita `OR27_MOTOR_PRUEBAS=azure` o `local`.
- `app/proveedores.py`, `app/cli_principales.py`, `app/cli_adicionales.py` e `app/imagen.py`: eliminación de variables Azure y redirección de `AZURE_CONFIG_DIR` a una carpeta temporal vacía en las llamadas de modelos.
- `requirements-azure.txt`: dependencias explícitas `azure-identity` y `azure-storage-blob`; ARM se consume por REST sin añadir otro SDK.

El modelo produce datos. OR27 decide cuándo necesita pruebas y las solicita mediante `solicitar()`/`esperar()`. El modelo no elige comandos, imagen, región, grupo, identidad, CPU ni memoria. Recibe un identificador opaco y resultados. La superficie no admite administración arbitraria de Azure.

### Credencial y fronteras

La credencial de la identidad `or27-recursos-broker` se conserva en `%LOCALAPPDATA%\OR27\seguridad\azure-control-plane.dpapi`, fuera del proyecto y de OneDrive. DPAPI la vincula al usuario actual de Windows; la ACL comprobada concede acceso al usuario, administradores y SYSTEM. No aparece en prompts, variables, argumentos de procesos, configuración pública ni registros de trabajos.

Ámbitos RBAC verificados:

1. `Contributor` sobre `rg-or27-lab-centralus`.
2. `Storage Blob Data Contributor` sobre el mismo grupo.
3. `AcrPull` únicamente sobre `or27acrf6e0dad654`.

El flujo separa credenciales de control y ejecución. El blob se sube con OAuth. El contenedor `preparar` recibe la SAS temporal como `secureValue`, descarga y extrae el proyecto en un volumen. El contenedor `pruebas` no recibe SAS, variables Azure, identidad administrada ni IP pública. Las credenciales ACR existen solo en `imageRegistryCredentials` para la descarga de la imagen y no en los contenedores. La sanitización cubre tokens Bearer, SAS y campos `password`/`secureValue`, incluso si Azure reproduce parte de una solicitud en un error.

La frontera actual de los modelos es su perfil CLI sin herramientas. Un proceso arbitrario con el mismo usuario de Windows comparte los permisos de esa cuenta; una evolución que habilite herramientas arbitrarias requiere otra cuenta, AppContainer o VM antes de tratarse como aislamiento del sistema operativo.

### Recursos y consumo

Recursos persistentes: grupo dedicado, StorageV2 Standard LRS con contenedor privado `trabajos`, ACR Basic con administrador deshabilitado e imagen `library/python:3.13-alpine`, identidad y presupuesto. Cada prueba crea un ACI efímero de 1 vCPU/2 GB con `restartPolicy=Never` y lo elimina tras recoger la salida.

Precio público ACI consultado en Central US: 0,0486 USD/vCPU-hora y 0,00533 USD/GB-hora, total estimado **0,05926 USD/hora** para el tamaño elegido, más ACR, Storage y operaciones. Límites mecánicos: una ejecución activa, diez solicitudes por día UTC, quince minutos por trabajo, 500 archivos/5 MiB y 32 KiB de salida.

El presupuesto `or27-lab-10` tiene notificaciones habilitadas al 50 %, 80 % y 100 % con destinatario comprobado. Es una alerta, no un corte automático de gasto. ACR Basic añade un cargo fijo al piloto.

### Incidentes reales y correcciones

1. Azure CLI 2.80.0 exigió `--assignee-object-id` al declarar `--assignee-principal-type ServicePrincipal`. Se corrigió RBAC y se añadió una regresión. La reanudación reutilizó la credencial ya cifrada.
2. Una comprobación interna trató la configuración tipada como diccionario; se corrigió y quedó cubierta.
3. ACI Standard en Central US rechazó `runAsUser`, `readOnlyRootFilesystem` y `capabilities` con el mensaje `SecurityContextNotSupported`. Se retiraron esas propiedades y el arranque pasó a `/bin/su nobody ...`; la prueba real exige UID 65534. El volumen del proyecto permanece de solo lectura.
4. Docker Hub devolvió `RegistryErrorResponse`. Se creó ACR Basic y se importó la imagen con `az acr import`, sin Docker Desktop. ACI la obtiene mediante la identidad protegida.
5. Una repetición del PUT del presupuesto produjo un 500 transitorio. La lectura confirmó que el presupuesto original y sus tres alertas seguían vigentes. El aprovisionamiento ahora valida el recurso existente antes de marcarlo pendiente.

### Verificación final

- `app.verificar`: 10; `app.verificar_v4`: 9; `app.verificar_v3`: 13; audio: 3; memoria: 12; banco de evaluación: 6. Total base: **53 pruebas superadas**.
- `app.verificar_azure`: **20 regresiones superadas**, incluidos DPAPI, filtrado de adaptadores, contratos ACI/ACR, secreto solo en pull, errores sanitizados, cuotas, limpieza y configuración tipada.
- `app.azure_recursos demo`: **1 control real superado** en ACI; UID 65534, proyecto de solo lectura y ausencia de credenciales comprobados dentro del contenedor.
- `app.verificar_azure_real`: **3 controles reales superados** mediante `ejecucion.ejecutar_proyecto` y `OR27_MOTOR_PRUEBAS=azure`: verde/aislamiento, prueba roja y cero pruebas como falta de evidencia. Duración conjunta medida: 168,926 segundos.
- `app.azure_provision comprobar`: lectura ARM correcta con la identidad protegida. `app.azure_recursos estado`: disponible.
- Limpieza posterior: **0 grupos y 0 blobs**; `az container list` devolvió `[]`.
- Inventario: 17 interfaces/componentes y 139 entradas; `node --check app/ui.js`: correcto.

En conjunto: **77 comprobaciones superadas**, incluidas cuatro ejecuciones reales en Azure. No se inició Docker Desktop ni se consumió inferencia de modelos. Los registros locales no contienen SAS, Bearer ni campos de secretos. No se repitieron la batería de proveedores, las pruebas de embeddings ni la batería web.

`app.azure_recursos limpiar` proporciona recuperación manual de grupos etiquetados y blobs tras una interrupción, limitada al piloto y bloqueada cuando el proceso tiene un trabajo activo. La recuperación automática distribuida y la reanudación filesystem–SQLite siguen perteneciendo a fases posteriores; este paso entrega el intermediario seguro y la ejecución remota verificada.


## 12. Oráculos externos migrados a Azure y batería autorizada

El usuario autorizó expresamente el consumo de los planes de inferencia de los CLI y el uso de respaldos cuando un proveedor agote cuota. El selector ya incorpora reintentos en perfiles distintos, preferencia por otro CLI tras error y retirada del proveedor con autenticación/cuota fallida durante la tarea; la regresión `test_respaldo_y_correccion` volvió a pasar.

### Cambios implantados

- `evaluacion/azure_oraculos.py` empaqueta únicamente `proyecto/`, `entrega/` y los scripts de `oraculos/`; excluye `detalle.json`, prompts e historial. Incluye todas las dependencias (`comun.py`, `C1.py`, `C5.py`) sin enviarlas a los modelos.
- `app/azure_recursos.py` admite dos operaciones cerradas: `pruebas` y `oraculo`. El nombre del oráculo debe coincidir con `[ACN][1-5].py` y el turno con 1–4. No se aceptan comandos del solicitante.
- El oráculo usa `timeout 120`, un plazo total de 180 segundos y conserva el código de salida. El adaptador mantiene `superado`, `fallo` y `no_verificado`; códigos 124–127 significan infraestructura/plazo, no fallo funcional.
- `evaluacion/ejecutar.py` y `evaluacion/reevaluar.py` usan `OraculosAzure`. Se eliminaron `comprobar_docker`, las llamadas `docker run` y la opción `--imagen`. El backend se valida antes de la primera inferencia.
- `evaluacion/comprobar.py` conserva pruebas unitarias directas de los scripts, mientras los controles opt-in `evaluacion/verificar_azure_real.py` ejercen ACI real.
- El cupo se elevó a 200 trabajos/día UTC para la batería, con un trabajo simultáneo y presupuesto de alerta sin cambios.
- Un bloqueo Windows en `%LOCALAPPDATA%\OR27\seguridad\ejecuciones.lock` serializa servidor y ejecutor externo. Otro proceso espera hasta 30 minutos; la limpieza también exige el turno y el cierre del proceso libera el bloqueo.
- Los registros ACI que devuelven transitoriamente `ContainerGroupDeploymentNotReady` se reintentan hasta ocho veces antes de declarar falta de evidencia.

### Verificación sin inferencia previa a la batería

- `app.verificar_azure`: **24 pruebas** — catálogo cerrado, códigos, limpieza de ambos tipos, bloqueo real entre procesos y reintento de registros incluidos.
- `evaluacion.verificar_azure`: **5 pruebas** — paquete/dependencias, exclusión de detalles, estados, disponibilidad y wrapper sin Docker.
- `evaluacion.comprobar`: **6 pruebas**; aplicación base 32, audio 3 y memoria 12. Inventario y sintaxis web correctos.
- `evaluacion.verificar_azure_real`: rechazo inicial y **cuatro turnos N1 superados en ACI**, 228,069 s en la pasada final.
- C5 turno 4 de `evaluacion/resultados/20261214-133028-741188/C5-r1`: **superado en ACI**, código 0, SQLite/migración, 39,795 s.
- Los controles reales no iniciaron Docker Desktop ni consumieron inferencia.

### Batería en ejecución

Se arrancó `uvicorn app.server:app --host 127.0.0.1 --port 8765` con `OR27_MOTOR_PRUEBAS=azure` (tarea `bash-q01viv2j`). Después se lanzó `python -X utf8 -B -m evaluacion.ejecutar --confirmar-inferencia` (tarea `bash-njgecm3o`) para **15 casos/60 turnos**, una repetición, con respaldo de proveedores y oráculos externos Azure.

Resultados previstos: `evaluacion/resultados/20261214-210345-b458b5`. El primer caso iniciado fue A1. La batería queda **en curso** al guardar esta nota; sus métricas finales y la limpieza posterior deben añadirse al terminar. El servidor debe detenerse después de la ejecución y la consolidación.


## 13. Primera batería Azure y recuperación de A1

### Resultado de la primera pasada

La batería `20261214-210345-b458b5` ejecutó los 15 casos con oráculos externos ACI y terminó con código 1 por resultados funcionales, no por indisponibilidad general del backend:

- **5/15 casos funcionales:** C1, C3, N3, C4 y C5.
- **40/57 turnos superados**.
- **14/15 continuidades completas** y 8/15 aprobados por OR27.
- **18,70574274 USD** de coste conocido, con otros costes desconocidos.

A1 solo registró un turno con `error_entrega`; los demás casos completaron cuatro. Los fallos funcionales de N1, A2, C2, N2, A3, A4, N4, A5 y N5 son resultados de evaluación y no se corrigen automáticamente como si fueran defectos del orquestador.

### Incidencias técnicas confirmadas y corregidas

1. **Temporal de Windows.** En A1, `TemporaryDirectory.__exit__` lanzó `PermissionError` porque Windows bloqueó la carpeta temporal del revisor. La respuesta se perdió al salir del adaptador. Había unos 12 GB libres; no fue falta de disco. Se adoptó `ignore_cleanup_errors=True` en `proveedores.py`, `cli_principales.py` e `imagen.py`, ya utilizado en `cli_adicionales.py`, con una regresión que comprueba ambos transportes principales.
2. **Lectura estado–snapshot.** Una repetición de `test_reanudar_sin_repetir` observó tarea `completada` con snapshot `error`: el motor confirmaba esos datos en transacciones separadas. Se añadió `db.actualizar(..., snapshot=True)`, que actualiza tarea, turno, snapshot vigente y revisión en una sola transacción. Los archivos se escriben después; la API ya no observa el nuevo estado con el snapshot anterior. Nueva prueba `test_estado_y_snapshot_se_confirman_juntos`.
3. **Resumen al reanudar.** La rama `--reanudar` agregaba solo el caso actualizado y podía reemplazar el resumen de los 15. `cargar_resultados()` vuelve a leer todos los `*/resultado.json`; el banco comprueba que el resumen conserva los demás casos.
4. **Reanudación en turno 1.** El ejecutor buscaba `turnos/00/proyecto`. Ahora parte de `inicial/` cuando el fallo ocurrió en el primer turno. El control HTTP cubre `/reanudar` seguido de tres `/mensajes`, cuatro turnos y conservación del intento.

Verificación posterior: app 11, v4 9, v3 13, audio 3, memoria 12, Azure 25, adaptador de oráculos 5 y banco 7, todos superados. La limpieza Azure tras la primera pasada devolvió 0 grupos y 0 blobs.

### Reanudación en curso

El servidor original se detuvo para cargar las correcciones y se sustituyó por `bash-t8pb2ecd`, con `OR27_MOTOR_PRUEBAS=azure`. La primera orden de reanudación (`bash-otuyc6o3`) detectó el defecto de `inicial/` sin llamar al servidor. La ejecución vigente es `bash-stj0qng5` sobre `evaluacion/resultados/20261214-210345-b458b5/A1-r1`. Al guardar esta nota sigue en curso; el resultado consolidado de 60 turnos y la limpieza final deben añadirse al terminar.


### Desenlace de la batería y de A1

La reanudación `bash-stj0qng5` terminó correctamente. A1 conservó el mismo chat, superó los cuatro oráculos externos ACI y mantuvo el intento `error_entrega` anterior dentro de `intentos`. El resumen volvió a generarse con los 15 casos y `evaluacion.resumir` confirmó el conjunto completo:

- **15/15 continuidades completas**.
- **6/15 casos funcionales:** A1, C1, C3, N3, C4 y C5.
- **44/60 turnos superados**.
- **8/15 aprobados por OR27**.
- **20,06187146 USD** de coste conocido; hay costes desconocidos.

Artefactos: `evaluacion/resultados/20261214-210345-b458b5/resumen.json`, `resumen.md` y `evaluacion/resultados/consolidado.*`. Los nueve casos no funcionales permanecen como resultados de calidad de las entregas; no se presentan como errores del backend Azure.

La limpieza final devolvió **0 grupos y 0 blobs**, `az container list` devolvió `[]`, y el servidor `bash-t8pb2ecd` se detuvo tras consolidar. No quedan tareas de batería activas. Las correcciones de temporales, snapshot atómico, resumen global y reanudación desde `inicial/` quedaron incorporadas al código y a `README.md`.
