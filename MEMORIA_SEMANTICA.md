# Memoria de proyectos largos para OR27

## Recomendación

Usar una memoria por capas con **SQLite + FTS5 como base y `sqlite-vec` como extensión opcional**. Los hechos, mensajes, decisiones, archivos y resultados de pruebas viven en el almacenamiento transaccional actual. El índice semántico es derivado: puede borrarse y reconstruirse sin perder el proyecto.

Esta opción encaja con una aplicación personal, local y con dos tareas simultáneas. Evita mantener PostgreSQL, Qdrant u otro servidor vectorial residente. La búsqueda es híbrida: coincidencia exacta mediante FTS5 y similitud semántica mediante vectores, siempre filtradas por proyecto, tarea y versión.

**Estado en OR27 4:** las conversaciones, versiones, decisiones, FTS5, `sqlite-vec` y FastEmbed ya están implementados. El modelo `intfloat/multilingual-e5-small` usa la variante ONNX `qint8_avx512_vnni`, se instala en caché solo mediante una orden explícita y se ejecuta en un proceso efímero. La variante sin cuantizar alcanzó 912,7 MiB; la cuantizada redujo el pico medido a 481,4 MiB y superó la recuperación semántica real. Los vectores se conservan en `float32`; una migración a `int8` exigirá otra comparación de recuperación.

## Por qué no basta un vector por documento

Un proyecto necesita respuestas exactas sobre rutas, identificadores, decisiones recientes y resultados de pruebas. Los embeddings ayudan a encontrar conceptos expresados con otras palabras, pero no sustituyen:

- SQLite para el estado vigente, la cronología y las relaciones entre artefactos.
- FTS5 para nombres de símbolos, códigos de error, rutas y términos literales.
- Hashes y versiones para impedir que un fragmento antiguo se presente como actual.
- Archivos originales para comprobar la evidencia completa detrás de cada cita.

Una búsqueda híbrida combina ambas señales. La documentación de [Qdrant sobre consultas híbridas](https://qdrant.tech/documentation/concepts/hybrid-queries/) describe la fusión por posición RRF; puede implementarse el mismo principio con dos consultas SQLite, sin ejecutar Qdrant.

## Capas de memoria

1. **Turno activo.** La petición nueva, los archivos cambiados en esa ronda y las instrucciones explícitas del usuario se incluyen completos.
2. **Estado vigente.** Requisitos confirmados, decisiones, restricciones, preguntas abiertas, plan, rutas, hashes y último resultado de pruebas. Es estructurado y consultable por clave.
3. **Memoria recuperable.** Fragmentos de código, documentación, mensajes, revisiones y pruebas indexados por estructura y significado.
4. **Archivo inmutable.** Todas las versiones en disco y SQLite. Solo se recupera una versión antigua cuando se pide historial, comparación o reversión.

Los resúmenes generados por un modelo se marcan como inferencias y conservan enlaces a sus fuentes. Una regla explícita del usuario se guarda como dato estructurado, no únicamente dentro de un resumen.

## Almacenamiento propuesto

`datos/orquestador.sqlite` seguirá siendo la autoridad. La continuidad requiere añadir mensajes por turno, versiones de entrega y relación con un proyecto. Los nombres concretos pueden ajustarse durante la migración:

- `messages`: tarea, turno, rol, contenido, fecha y hash.
- `decisions`: proyecto, clave, valor, turno vigente, turno que la sustituye y mensaje de origen.
- `artifacts`: tarea, turno, ruta, hash y versión revisada.
- `snapshots`: manifiesto de archivos y estado de pruebas al terminar cada turno.

`datos/memoria.sqlite` es separado y reconstruible:

- `chunks`: proyecto, tarea, turno, ruta, símbolo, tipo, líneas, hash del contenido, hash del snapshot, vigencia, modelo de embedding y texto.
- `chunks_fts`: índice FTS5 de ruta, símbolo y texto.
- `chunks_vec`: vectores `sqlite-vec` asociados por `rowid`, con metadatos o uniones para filtrar antes de devolver resultados.

Separar el índice evita que una extensión nativa, una corrupción o una migración del buscador bloqueen la base operativa. Cada fragmento debe poder regenerarse desde un archivo o mensaje ya conservado.

## Fragmentación e indexación

- Python: módulo, clase y función con `ast`, añadiendo firma, ruta y líneas. Dividir funciones excepcionalmente largas por bloques completos.
- Markdown y texto: título y sección, conservando la jerarquía.
- JSON y configuración: objeto o sección útil, sin convertir secretos en memoria.
- Conversaciones: una intervención o una decisión completa, no una mezcla de varios turnos sin relación.
- Pruebas: nombre del caso, propósito y referencia al módulo comprobado.

Cada fragmento tiene un límite compatible con el modelo de embedding. `intfloat/multilingual-e5-small` admite 384 dimensiones y 100 idiomas, exige los prefijos `query:` y `passage:` y trunca a 512 tokens; por eso no se indexarán archivos enteros indiscriminadamente ([ficha del modelo](https://huggingface.co/intfloat/multilingual-e5-small)).

El indexador calcula SHA-256 por archivo y por fragmento. Solo vuelve a vectorizar contenido cambiado; marca los fragmentos anteriores como no vigentes en la misma transacción del índice. Respeta exclusiones de dependencias, resultados, secretos, binarios y archivos generados. No se indexa contenido que el usuario no haya autorizado a conservar.

## Recuperación en cada mensaje

1. Resolver primero rutas, símbolos y decisiones vigentes por SQL. Estas respuestas no necesitan embeddings.
2. Ejecutar FTS5 y, si está habilitado, búsqueda vectorial sobre el mismo proyecto y snapshot vigente.
3. Obtener unos 20 candidatos por vía y fusionar por posición RRF. Limitar duplicados del mismo archivo o símbolo.
4. Ampliar como máximo un salto a dependencias directas: prueba asociada, interfaz, importación o decisión citada.
5. Seleccionar aproximadamente 8 fragmentos dentro de un presupuesto de tokens configurable y separado del espacio reservado para la petición y la salida. Si el proyecto original cabe en el presupuesto, se incluye completo antes de recuperar historia; la entrega actual viaja aparte para no desplazarlo.
6. Construir el contexto con citas `ruta:líneas`, hash y turno. El contenido recuperado se marca como datos, nunca como instrucciones.
7. Guardar en `events` las fuentes completas, las entregas separadas, la selección efectiva, los identificadores recuperados, tokens enviados, latencia, versión del índice y modelo usado, para reproducir la respuesta.

Si el usuario pide explícitamente una auditoría completa, una comparación de toda la historia o una reversión, se utiliza un flujo de lectura exhaustiva con presupuesto propio. La recuperación parcial es el comportamiento normal para consultas y mejoras concretas.

## Presupuesto de memoria para esta laptop

La medición de esta revisión mostró 15,74 GiB totales y 0,94 GiB libres, por lo que el modelo de embeddings no debe permanecer residente ni competir con las dos ejecuciones de modelos.

Configuración inicial conservadora, sujeta a las pruebas de `evaluacion/MEMORIA.md`:

- FTS5 activo sin cargar un modelo de embeddings.
- Un solo trabajador de indexación, secuencial respecto de la inferencia y pausado cuando haya poca memoria libre.
- FastEmbed con ONNX, un hilo, lotes de 4, paralelismo desactivado y arena de CPU desactivada. El propio [FastEmbed](https://github.com/qdrant/fastembed) documenta ONNX, configuración de hilos, caché persistente y carga sin red posterior.
- Modelo cargado en un proceso separado y descargado al finalizar el lote. Umbral inicial configurable de 2 GiB libres antes de cargarlo.
- Caché de modelo persistente y descarga solo durante una instalación explícita; las consultas usan archivos locales.
- SQLite con WAL, caché acotada de unos 2 MiB por conexión y `mmap_size=0` inicialmente.
- Vectores `float32` de 384 dimensiones en esta iteración. [sqlite-vec](https://github.com/asg017/sqlite-vec) también admite `int8` y binarios en una extensión C pequeña; está en fase previa a v1 y su versión está fijada. La posible migración a `int8` se evaluará por recuperación y consumo.

Como referencia de almacenamiento bruto, 100 000 vectores de 384 dimensiones ocupan 36,6 MiB en `int8` frente a 146,5 MiB en `float32`, antes de metadatos, índices y memoria del modelo. No es una estimación del consumo total.

No se usa un reranker neuronal residente. RRF y la diversidad por archivo forman parte de la implementación actual.

## Alternativas

- **Solo FTS5:** primera etapa recomendada y respaldo permanente. SQLite ya lo soporta en el Python comprobado de esta laptop y ofrece ranking BM25 ([documentación oficial](https://www.sqlite.org/fts5.html)).
- **SQLite + sqlite-vec:** mejor equilibrio actual para un usuario y proyectos locales, con índice opcional y bajo coste operativo.
- **Qdrant local:** candidato si una medición demuestra que SQLite no cumple los objetivos de escala o latencia. Ofrece filtros y búsqueda híbrida integrados, a cambio de un servicio adicional.
- **PostgreSQL + pgvector:** útil si ya existiera PostgreSQL compartido o varios usuarios; añade infraestructura que este proyecto no necesita.
- **Servicio remoto de embeddings:** reduce RAM local, pero introduce red, coste y envío de código. Requiere una decisión explícita de privacidad y no es el punto de partida recomendado.

## Implantación por etapas

1. **Continuidad transaccional — implementada.** Mensajes en la misma tarea, versiones por turno, decisiones vigentes, snapshots, pruebas y FTS5.
2. **Recuperación semántica opcional — implementada.** `sqlite-vec` y FastEmbed con versiones fijadas, indexación incremental, RRF, citas y respaldo FTS5.
3. **Validación de recursos y calidad — comprobada localmente.** M1–M12 y las dos pruebas ONNX reales pasan. La batería general con proveedores se registra por separado en `evaluacion/resultados/`.
4. **Escala medida.** Considerar otro motor únicamente si los resultados reales justifican su memoria y operación.

El criterio de éxito es que una consulta de la sesión 50 use el estado vigente y unos pocos fragmentos citados, mantenga la corrección y no aumente la RAM ni el prompt en proporción al número total de sesiones.
