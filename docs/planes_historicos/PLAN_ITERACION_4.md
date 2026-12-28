# OR27 · Versión 4

## Objetivo

Convertir OR27 en un orquestador de proyectos iterativos: una tarea conserva su chat, sus versiones y su contexto entre sesiones; puede analizar y modificar proyectos existentes o crear otros nuevos; las entregas se comprueban mediante ejecución aislada y la recuperación de contexto no exige cargar toda la historia.

## Arquitectura acordada

- `datos/orquestador.sqlite` sigue siendo la autoridad para tareas, mensajes, estado, artefactos, snapshots y eventos.
- Cada mensaje abre un turno nuevo dentro del mismo identificador. Los turnos anteriores y sus entregas permanecen inmutables.
- `datos/memoria.sqlite` es un índice derivado y reconstruible. FTS5 es la búsqueda base; embeddings y `sqlite-vec` son una mejora opcional con respaldo automático a FTS5.
- Los modelos reciben la petición actual, el estado vigente y fragmentos recuperados con ruta, líneas, turno y hash. El contenido recuperado se trata como datos.
- El código generado solo se ejecuta en un contenedor aislado, sin red ni acceso a carpetas ajenas al caso.

## Tareas

### 1. Continuidad transaccional

1. Migrar el estado a versión 4 con tablas de mensajes, turnos y snapshots, conservando las tareas 2/3.
2. Añadir `POST /api/tareas/{id}/mensajes`, disponible después de estados terminales, con bloqueo frente a envíos duplicados o concurrentes.
3. Mantener `reanudar` para infraestructura y `reiniciar` para una tarea nueva; no usarlos como sustitutos del chat.
4. Incorporar contexto acumulado y una versión de plan, entrega y revisión por turno.
5. Permitir seguimiento en Texto, Imagen, Audio y Ejecutar, conservando adjuntos y artefactos previos.

**Aceptación:** cuatro mensajes consecutivos conservan el mismo ID, historial y versiones tras recargar y reiniciar; una interrupción no duplica mensajes ni pasos confirmados.

### 2. Proyectos existentes y creación

1. Admitir archivos de proyecto como datos separados del mensaje, con rutas seguras, UTF-8, límites de cantidad/tamaño y manifiesto SHA-256. Mantener compatibilidad con el paquete textual de la batería.
2. Materializar una copia inicial y un estado actual por tarea; aplicar cada entrega sobre una versión nueva y conservar los cambios por ruta.
3. Incorporar el contenido pertinente del proyecto a planificación, producción y revisión sin superar el presupuesto de contexto.
4. Publicar resultados y snapshots descargables, sin modificar la carpeta original del usuario.

**Aceptación:** análisis sin cambios, correcciones parciales y creación desde cero producen estados acumulados coherentes; una ruta maliciosa se rechaza.

### 3. Pruebas aisladas de proyectos

1. Ampliar el motor Docker para proyectos de varios archivos y `unittest`, con sistema de archivos de solo lectura, `/tmp` acotado, red desactivada y límites de CPU, memoria, procesos, salida y tiempo.
2. Ejecutar las pruebas detectadas en la entrega y adjuntar su salida real a la revisión.
3. Corregir una vez ante fallos y conservar resultados de ambas rondas. Si no hay motor o pruebas, registrar explícitamente la falta de evidencia.

**Aceptación:** una prueba verde pasa, una roja provoca corrección o rechazo y ningún proyecto accede a red, secretos o archivos del host.

### 4. Memoria estructurada y búsqueda híbrida

1. Crear fragmentos por módulo, clase, función, sección y turno, con proyecto, ruta, símbolo, líneas, hash, snapshot y vigencia.
2. Implementar indexación incremental y búsqueda FTS5 con filtros obligatorios por proyecto y versión.
3. Guardar decisiones y criterios vigentes, registrar candidatos recuperados y limitar tokens por consulta.
4. Integrar `sqlite-vec` y FastEmbed como componentes opcionales con modelo multilingüe pequeño, fusión RRF y reindexación solo de contenido cambiado.
5. Ejecutar el trabajador de embeddings con un hilo, lotes pequeños, caché local y liberación del modelo; diferirlo bajo presión de RAM.
6. Añadir reconstrucción del índice, aislamiento entre proyectos, tratamiento de instrucciones embebidas y marcado de datos obsoletos.

**Aceptación:** las 12 pruebas de `evaluacion/MEMORIA.md` tienen implementación y resultado; borrar el índice no afecta a las tareas; sin embeddings el sistema sigue funcionando con FTS5.

### 5. Interfaz de conversación

1. Mostrar mensajes por turno, estado actual y acceso a entregas anteriores.
2. Mantener visible el compositor dentro de una tarea terminal y enviar los seguimientos al mismo ID.
3. Permitir adjuntar los archivos textuales de un proyecto en la primera tarea y conservar los adjuntos de audio.
4. Mostrar pruebas ejecutadas, procedencia del contexto y degradación de memoria de forma comprensible.

**Aceptación:** escritorio y móvil permiten completar cuatro turnos sin abandonar la tarea ni perder foco, historial o archivos.

### 6. Pruebas y regresión

1. Actualizar las pruebas simuladas existentes y añadir cobertura para mensajes, concurrencia, migración, proyectos, ejecución y memoria.
2. Validar el banco de 15 conversaciones/60 turnos y sus controles positivos y negativos.
3. Implementar las pruebas M1–M12 con mediciones de recuperación, tokens, RAM, latencia, aislamiento y vigencia.
4. Ejecutar inventario, regresiones, sintaxis web, controles Docker y comprobaciones de archivos generados.

**Aceptación:** todos los comandos de `README.md` pasan y no quedan artefactos temporales innecesarios.

### 7. Evaluación real y documentación

1. Actualizar README, recordatorio y guías afectadas con los contratos y límites reales de v4.
2. Ejecutar la batería real completa de 60 turnos con autorización de la solicitud actual, usando `--confirmar-inferencia` y guardando modelos, tiempos, costes y errores.
3. Ejecutar las pruebas de memoria con el modelo local elegido y registrar cualquier perfil o recurso no disponible.
4. Revisar resultados, falsos aprobados/rechazos y continuidad; corregir defectos encontrados y repetir las comprobaciones afectadas.

**Aceptación:** los resultados completos quedan en `evaluacion/resultados/` y distinguen éxito funcional, continuidad y juicio interno. Un proveedor agotado o no disponible queda registrado y no se presenta como una prueba superada.

## Límites de recursos

- Una indexación de embeddings a la vez y fuera del proceso web.
- Un hilo ONNX, lotes de 4, arena de CPU desactivada y carga diferida bajo un mínimo configurable de RAM libre.
- Contenedores de pruebas de 256 MiB y una ejecución simultánea; los dos trabajadores existentes de OR27 no se amplían.
- Índice vectorial reconstruible, caché SQLite acotada y embeddings `int8` solo después de comparar recuperación con `float32`.

## Criterio de cierre

La iteración se considera completa cuando el chat conserva cuatro turnos y reinicios, los tres tipos de proyecto superan sus oráculos, la memoria demuestra recuperación vigente y aislada dentro del presupuesto, toda la regresión está verde y la batería real tiene resultados completos y revisados. Cualquier bloqueo externo se documentará con evidencia sin marcar la tarea afectada como superada.

## Estado de ejecución: completada y batería superada tras recuperación

- Tareas 1–7 implementadas y verificadas. La batería vigente tiene **15 casos y 60 turnos registrados**, ejecutada en dos carriles con recuperaciones acotadas.
- Resultado: **15/15 continuidades, 15/15 casos funcionales, 3/15 aprobaciones internas completas y 60/60 turnos superados**. La primera pasada quedó en 50/57 registros; N1, N3, C4 y N5 se recuperaron hasta completar todos los oráculos como `superado`, sin `no_verificado` ni entregas pendientes.
- Se superaron **126 pruebas locales**, el inventario de 17 interfaces/139 entradas y la sintaxis JavaScript.
- Coste histórico de inferencia conocido de las ejecuciones seleccionadas: **47,931976 USD**, con costes adicionales desconocidos. Se conserva por tarea y ejecución y no forma parte del gasto Azure. Resultados en `evaluacion/resultados/consolidado.json` y `consolidado.md`.
- Limpieza final: 0 grupos, 0 blobs y ninguna instancia ACI; servidores detenidos y sin trabajos activos ni programados.
- La consulta local de Cost Management quedó desactivada temporalmente a petición del usuario. El presupuesto Azure de 50 USD conserva alertas; se diseñará posteriormente una consulta de menor frecuencia.
