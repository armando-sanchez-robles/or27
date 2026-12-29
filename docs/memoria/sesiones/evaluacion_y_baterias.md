# Historial de sesiones · Evaluación y baterías vivas

> Parte de la memoria viva de OR27. Índice: [MEMORIA_DISENO_OR27.md](../../../MEMORIA_DISENO_OR27.md).

## Resultado real de la batería

**15 casos, 60 turnos: 15 chats completos, 12 casos funcionales y 55 turnos superados.** Costo conocido: **16,453962 USD**, con otros costos no informados. Resultados en [consolidado.md](../../../evaluacion/resultados/consolidado.md) y [consolidado.json](../../../evaluacion/resultados/consolidado.json).

| Nivel | Resultado |
|---|---|
| 1 · precios | A1, C1 y N1 funcionales; 12/12 turnos |
| 2 · biblioteca y agenda | A2, C2 y N2 funcionales; 12/12 turnos |
| 3 · pedidos y SQLite | A3, C3 y N3 funcionales; 12/12 turnos |
| 4 · reservas | C4 y N4 funcionales. A4 conservó chat pero omitió UTC/calendario en dos turnos |
| 5 · facturación | C5 funcional. A5 omitió CSV en un turno. N5 falló migración en el turno 3 y el cierre `pruebas.py` en el turno 4 |

Los fallos anteriores son resultados de calidad, no pruebas omitidas. El revisor interno aprobó 8 de 15 casos completos; los oráculos externos son la referencia funcional. La reevaluación de oráculos nunca repitió inferencia y conserva `historial_oraculos`.

## Validación final superada

- 45 pruebas de aplicación/memoria: `app.verificar`, `app.verificar_v3`, `app.verificar_v4`, `app.verificar_audio`, `app.verificar_memoria` y `app.verificar_embeddings`.
- 6 controles del banco, incluida reanudación HTTP.
- 3 controles Docker reales, incluidos proyecto de solo lectura, prueba roja y cero pruebas.
- Navegador escritorio/móvil con Playwright, versiones, carga de carpeta, compositor y ausencia de desbordamiento/errores JavaScript.
- Inventario, sintaxis web y análisis AST. No quedan trabajadores ONNX ni procesos de evaluación.

```powershell
python -X utf8 -m app.verificar
python -X utf8 -m app.verificar_v3
python -X utf8 -m app.verificar_v4
python -X utf8 -m app.verificar_memoria
python -X utf8 -m app.verificar_embeddings
python -X utf8 -m app.verificar_docker
python -X utf8 -m app.verificar_web
python -X utf8 -B -m evaluacion.comprobar
python -X utf8 -B -m evaluacion.resumir --resultados evaluacion/resultados
node --check app/ui.js
```

ONNX se detuvo cuando había menos de 2048 MiB libres y se ejecutó correctamente al liberar Docker, sin bajar el umbral. No hay procesos `memoria_worker` ni servidores de evaluación activos.

## Incidencias corregidas durante la batería

- Normalización de `""`, `Ninguno` y frases de tarea factible; rechazo de limitaciones sin capacidad concreta.
- Reintentos de escritura atómica en OneDrive y registro de errores de archivos.
- Cero pruebas como falta de evidencia, sin corrección forzada del informe.
- Contexto de los dos turnos recientes y restricciones tempranas; reversión usando snapshots reales.
- Oráculos alineados con los enunciados: `Decimal`, nombres de planes, IDs ausentes, etiquetas, filtros, CSV con BOM/columnas y estilos de pruebas ejecutables.
- Reanudación de una batería desde el turno fallido preservando `intentos/`.

## Oráculos externos Azure · batería completa en curso

Los oráculos externos ya no usan Docker local. `evaluacion/azure_oraculos.py` los ejecuta mediante el intermediario ACI; `evaluacion/ejecutar.py` y `reevaluar.py` eliminaron `comprobar_docker`, `docker run` y `--imagen`. Los modelos no reciben los oráculos. En esa etapa el cupo era 200 trabajos/día, con uno simultáneo coordinado entre procesos mediante `%LOCALAPPDATA%\OR27\seguridad\ejecuciones.lock`. La política vigente de gasto figura en la sección final «Control de gasto Azure de 50 USD».

Verificación: 24 regresiones Azure, 5 del adaptador y 6 del banco superadas; N1 cuatro turnos y rechazo inicial en ACI; C5 turno 4 con SQLite/migración superado en ACI. No se inició Docker ni se consumió inferencia durante estos controles. Detalles en la sección 12 del análisis añadido.

El usuario autorizó los planes de inferencia y respaldos por cuota. Estado actual:

- Servidor con `OR27_MOTOR_PRUEBAS=azure`: tarea `bash-q01viv2j`.
- Batería 15 casos/60 turnos: tarea `bash-njgecm3o`, comando `python -X utf8 -B -m evaluacion.ejecutar --confirmar-inferencia`.
- Resultados: `evaluacion/resultados/20261214-210345-b458b5`.
- Primer caso iniciado: A1. La batería está **en curso** al guardar esta nota.

Al terminar: revisar `resumen.json`/`resumen.md`, ejecutar `evaluacion.resumir`, comprobar limpieza con `python -X utf8 -B -m app.azure_recursos limpiar`, detener el servidor y añadir métricas finales a esta memoria. Si se interrumpe, reanudar por caso con `evaluacion.ejecutar --reanudar <carpeta-del-caso> --confirmar-inferencia`.


## Batería Azure · reanudación de A1 en curso

La primera pasada terminó con 5/15 casos funcionales, 40/57 turnos superados, 14/15 continuidades y 18,70574274 USD de coste conocido. A1 fue el único caso incompleto: Windows bloqueó la eliminación de una carpeta temporal al salir del revisor y `TemporaryDirectory` lanzó `PermissionError`; no fue falta de espacio (quedaban unos 12 GB).

Correcciones verificadas antes de reanudar:

- `ignore_cleanup_errors=True` en los temporales de `proveedores.py`, `cli_principales.py` e `imagen.py`, con regresión de aceptación.
- `db.actualizar(..., snapshot=True)` confirma tarea y snapshot en la misma transacción SQLite; se eliminó la ventana que mostraba `completada` con snapshot `error`. Nueva prueba `test_estado_y_snapshot_se_confirman_juntos`.
- `evaluacion.ejecutar --reanudar` vuelve a consolidar todos los `*/resultado.json`, no solo el caso reanudado. Nueva prueba en `evaluacion.comprobar`.

Suites: app 11, v4 9, v3 13, audio 3, Azure 25 y banco 7, todas superadas. El servidor anterior se detuvo para cargar los cambios. Nuevo servidor: `bash-t8pb2ecd`. Reanudación A1: `bash-stj0qng5`, en curso, sobre `evaluacion/resultados/20261214-210345-b458b5/A1-r1`. La primera llamada de reanudación detectó que el turno 1 debe partir de `inicial/`, no de `turnos/00/proyecto`; se corrigió y quedó cubierto en el banco. Debe completar los 60 turnos y conservar el intento anterior en `intentos/`. Al terminar, consolidar, comprobar recursos y detener el servidor.


## Batería Azure · completada y cerrada

A1 terminó con cuatro turnos superados y continuidad en el mismo chat. El intento `error_entrega` anterior quedó en `intentos/`. El resumen global se regeneró correctamente con los 15 casos.

**Resultado final: 6/15 casos funcionales (A1, C1, C3, N3, C4, C5), 44/60 turnos superados, 15/15 continuidades, 8/15 aprobados por OR27 y 20,06187146 USD de coste conocido.** Los demás perfiles no siempre informan coste.

Resultados: `evaluacion/resultados/20261214-210345-b458b5/resumen.*` y `evaluacion/resultados/consolidado.*`. `evaluacion.resumir` confirmó 15 casos/60 turnos. Los casos no funcionales son resultados de calidad de las entregas, no indisponibilidad de Azure.

Cierre: `app.azure_recursos limpiar` devolvió 0 grupos/0 blobs; `az container list` devolvió `[]`. El servidor `bash-t8pb2ecd` se detuvo. Las correcciones de temporales Windows, publicación atómica estado–snapshot, resumen global y reanudación del turno 1 están verificadas en las suites y descritas en la sección 13 del análisis añadido.


## Corrección del arnés tras adjudicar los 16 turnos fallidos · 15 de diciembre de 2026

Se descartó la línea de trabajo sobre skills para priorizar el arnés. La adjudicación separó 11 fallos claros de producción/contexto/verificación, dos turnos C2 pendientes por ambigüedad y tres artefactos de evaluación (N4/3, N4/4 y N5/4). Seis aprobaciones internas fueron claramente indebidas: A5/3, N1/3, N2/3, N2/4, N5/1 y N5/3.

Cambios implementados:

- `evaluacion/oraculos/N4.py`: acepta `wsgi.py` en raíz o `reservas_api/wsgi.py`; los encargos nuevos fijan la segunda ruta.
- `evaluacion/oraculos/C5.py`: conexiones como atributo o método, incluidos `_conexion` y `_con`.
- `evaluacion/oraculos/N5.py`: concurrencia validada mediante identificador público y esquema real, sin exigir `id='same'`.
- `evaluacion/casos.json`: C2 declara `copias <= 0` y socios vacíos como `ValueError`; N4 fija la ruta del paquete.
- `evaluacion/azure_oraculos.py`: solo fuentes `.py`, sin `__pycache__` ni binarios en el paquete.
- `app/memoria.py`: proyecto original completo cuando cabe en el presupuesto, entrega actual separada, hasta dos fragmentos por ruta y registro de fuentes/selección efectiva. `fuentes_faltantes` impide aprobar sin fuentes obligatorias.
- `app/contratos.py`: validación de claves/campos del informe y rutas de hallazgos; `REVISION_REQUISITOS` con evaluaciones R/U y veredicto global coherente.
- `app/verificacion.py`: suite `or27_verificacion.py` diseñada desde petición, criterios y firmas públicas, sin cuerpos de implementación; se guarda fuera de la entrega y se ejecuta en ACI por ronda.
- `app/motor.py`: matriz de revisión, compuerta de fuentes y evidencia independiente; el revisor excluye también al diseñador de la suite. Imagen, Audio y Ejecutar conservan su contrato anterior.

Regresiones nuevas: `app.verificar_arne` con dieciocho pruebas para esquema/rutas, matriz, contexto, fuente ausente, evidencia ausente, suite independiente, exclusión del diseñador y de todos los autores, sintaxis Python, informes fragmentados y presupuesto al sustituir archivos, además de dos esquemas SQLite de N5. `evaluacion.verificar_azure` añade la exclusión de binarios y cachés.

Reevaluación temporal en Azure, sin tocar los resultados originales: N4 supera sus cuatro turnos. N5 conserva los fallos reales de los turnos 1–3 y supera el turno 4. `historial_oraculos` conserva cada fallo anterior.

Piloto real N1 iniciado sobre `evaluacion/resultados/20261215-162200-6b8159`. La primera ejecución detectó un desenvolvimiento incorrecto de la suite independiente, ya corregido. La reanudación reutilizó la respuesta capturada. Los turnos 1 y 2 superaron oráculo, revisión por requisitos y 26 comprobaciones independientes. Un límite de diez minutos del servidor interrumpió el turno 3, no la evidencia del arnés; se reinició sin ese límite y N1 terminó con **4/4 turnos superados, continuidad y aprobación interna**, incluida la composición que antes fallaba. Después se amplió el piloto a N2, N5, A4 y A5 para validar roundtrip, acumulación, contexto grande y rutas.


Durante el piloto ampliado, N2 detectó otro mecanismo de incertidumbre: la suite independiente falló por exigir campos que el contrato no exige (`telefono` ausente y claves adicionales), y el revisor descartó correctamente esas expectativas, pero después dudó de la sintaxis por un fragmento con un espacio inicial pese a que el paquete importaba y ejecutaba. Se añadió `ast.parse` a todas las entregas Python y se incluye esa validación en el contexto del revisor para resolver sintaxis por evidencia determinista. Quedó como novena regresión de `app.verificar_arne`.


El turno 4 de N2 demostró que las pruebas del productor también pueden ser inválidas: esperaban `ValueError` cuando el contrato admite `TypeError` y un `KeyError` que el encargo no exige. Se eliminó el rechazo automático basado solo en el código de salida. Ahora el fallo llega al revisor con `fallo_pruebas_propias`; este debe contrastar la expectativa y pedir corrección de la prueba cuando sea necesario. La regresión existente de pruebas rotas y corrección fue actualizada y vuelve a pasar.


En A4, el planificador inventó un requisito de indentación y el productor lo convirtió en hallazgo de prioridad alta. Se añadió `sintaxis_python()` antes de planificar y se incluye `sintaxis_fuentes` en el prompt: los defectos de sintaxis no pueden contradecir la validación AST. Esto complementa la validación al revisar y cubre el origen del falso requisito.


El piloto ampliado se detuvo al inicio de N5 para reiniciar el servidor con las correcciones descubiertas durante la propia ejecución. N2 terminó con 4/4 oráculos superados y una incertidumbre de revisión documental en el turno 3. A4 y A5 mostraron defectos reales de contenido y pruebas que el arnés detectó y corrigió o rechazó según correspondía. N5 se inició de nuevo con todas las mejoras activas.


N5 mostró que una primera revisión INCIERTA por fallos independientes dejaba pasar el defecto hasta turnos posteriores. Se añadió corrección acotada también para INCIERTO cuando `independiente.ok is False`, sin activarla por mera falta de contexto o de ejecución. Nueva regresión `test_incierto_con_fallo_independiente_tambien_corrige` en `app.verificar_v4` (ahora 10 casos). N5 terminó con turnos 3–4 superados, pero los turnos 1–2 conservaron el ID entero; se probará el primer turno de nuevo con esta corrección.


La primera repetición de N5 con IDs flexibles pasó el oráculo tras una corrección. Antes, la suite independiente pasó a exigir variantes textuales y enteras cuando el contrato no fija el tipo. Se corrigió también `conexion_de` en C5: `sqlite3.Connection` es callable en este entorno y debe aceptarse como instancia antes de invocar cualquier método. La reevaluación temporal del turno 1 terminó `superado` y conservó el fallo anterior en `historial_oraculos`. Se continúa la misma conversación hasta el turno 4.


En el turno 3 de A5, Claude, Codex y Qwen agotaron cada uno 360 segundos al generar un informe grande y el motor devolvió `error_entrega` sin evidencia de contenido inválido. Se elevó el plazo predeterminado del rol complejo a 900 segundos, manteniendo `OR27_TIMEOUT_<CLI>` configurable entre 1 y 3600. La regresión de plazos fue actualizada y se reanuda el turno 3 con ese límite.


A5 se divide ahora en tres fragmentos internos para un único `informe.json` complejo. Los eventos reales 1109 (Codex), 1110 y 1111 (Claude) guardaron los tres fragmentos y sus hashes en `tareas/20261215-203212-4c92723c34/registros/turno-3/version-1/`. Se corrigió la ruta interna explícita, la conservación del informe anterior, el presupuesto que descontaba dos veces el archivo sustituido y la exclusión de todos los autores al revisar/corregir. El primer borrador combinado tenía 125 686 caracteres con indentación y 114 678 como JSON compacto, conservando 15 hallazgos, nueve amenazas, diez pruebas anteriores y ocho nuevas.

Qwen rechazó ese borrador en la revisión 1113 por dos duplicaciones reales: ocho entradas para cuatro índices y dos planes numerados incompatibles. La fusión ahora integra por `id`, sustituye elementos repetidos por `nombre`/`ruta` y toma la última secuencia completa cuando se repite `numero`. Aplicada a los fragmentos reales, produce cuatro índices, doce pasos y 109 639 caracteres sin perder secciones. Hay 18 regresiones del arnés verdes, incluidos informe nuevo, reanudación tras el segundo fragmento, corrección fragmentada de segunda ronda, compactación y sustitución de 70 000 caracteres. El banco tiene otras 11 pruebas, entre ellas la recuperación de un turno interrumpido ya creado y de una entrega terminada sin duplicar el mensaje. El turno 3 de A5 quedó **APROBADO y con oráculo superado en Azure** tras eliminar las duplicaciones; el cuarto se reanudó con la fusión corregida. El planificador etiquetó el informe como `codigo`/`texto` y evitó la fragmentación en un primer intento; la activación ahora depende de la ruta única `informe.json` y siempre usa el rol `complejo`. La recuperación real consultó el turno vigente y usó `/reanudar` sin duplicar el mensaje. Los fragmentos reales 1123–1125 del cierre produjeron 133 638 caracteres compactos. Se añadió una compactación de respaldo que exige las mismas secciones y secuencias de identificadores; su regresión también rechaza pérdida de IDs y conserva capturas para no repetir inferencia al reanudar. Un resumen local desalineado hizo que el evaluador enviara el cierre como turno 5 después de aprobar el turno 4. Ese trabajo adicional se detuvo; el snapshot 4 aprobado permanece intacto. `evaluacion.ejecutar` ahora reconstruye los turnos completados desde snapshots y mensajes antes de elegir el índice, descarga artefactos históricos, conserva los intentos y evita POST cuando ya no falta inferencia. **Resultado final de A5: 4/4 turnos superados, continuidad completa y aprobación interna.** El snapshot del turno 4 quedó aprobado por Qwen y el informe final tiene 117 586 caracteres, 15 hallazgos, nueve amenazas y 18 pruebas. La recuperación descargó los snapshots 3 y 4 y repitió únicamente sus oráculos en ACI, sin llamadas POST ni inferencia adicional. Resultados: `evaluacion/resultados/20261215-201226-230062/A5-r1`; el resumen de esa ejecución quedó con A4 y A5 funcionales, 8/8 turnos superados. El turno 5 creado por la desalineación anterior quedó interrumpido y se conserva como evidencia; la evaluación válida utiliza los snapshots 1–4.

Validación final: 109 comprobaciones superadas —app 11, v4 10, v3 13, audio 3, memoria 12, arnés 18, Azure 25, adaptador de oráculos 6 y banco 11—, inventario de 17 interfaces/139 entradas, sintaxis JavaScript y navegador escritorio/móvil. No se ejecutó `app.verificar_embeddings` en esta tarea. Las pruebas y oráculos reales usaron Azure ACI; no se inició Docker Desktop. Limpieza: un grupo y un blob eliminados, `az container list` devolvió `[]`, servidor detenido y sin tareas en segundo plano. No se repitió la batería completa de 15 casos ni se modificó el consolidado histórico; A3, C2 y los demás escenarios no verificados en los pilotos siguen pendientes de una nueva pasada.


## Preparación del hito de validación · 16 de diciembre de 2026

**Estado: casos parciales cerrados; batería completa autorizada en dos carriles en ejecución.** El objetivo es reconciliar N5 y los casos parciales, ejecutar después la batería completa con autorización explícita de inferencia y costes, y actualizar al final el consolidado y la documentación. La preparación no lanzó inferencia ni trabajos Azure; no había tareas en segundo plano.

Comprobaciones locales superadas: 70 pruebas —11 de `evaluacion.comprobar`, 18 de `app.verificar_arne`, 25 de `app.verificar_azure`, 6 de `evaluacion.verificar_azure` y 10 de `app.verificar_v4`—, inventario de 17 interfaces/139 entradas y `node --check app/ui.js`.

Secuencia preparada:

1. **Reevaluación acotada implementada.** `evaluacion.reevaluar` ya admite `--casos` y `--max-turnos`, valida la selección antes de contactar con Azure, conserva los demás casos en el resumen y actualiza el objetivo de turnos en `configuracion.json`. Las 13 pruebas de `evaluacion.comprobar` pasan, incluidas las dos nuevas regresiones. N5 contiene cuatro turnos, pero su configuración conserva `max_turnos=1`; su reevaluación usará `--max-turnos 4` para corregirlo.
2. **N5 y N4 reconciliados sin nueva inferencia.** Con autorización expresa se ejecutaron tres oráculos ACI: N5 turno 1 y N4 turnos 3–4. N5 quedó con 4/4 turnos, continuidad y aprobación interna, y su configuración quedó corregida a cuatro turnos en `evaluacion/resultados/20261215-190317-c08e5b`. N4 quedó igualmente con 4/4, continuidad y aprobación interna en `evaluacion/resultados/20261214-210345-b458b5`; el resumen de esa pasada histórica quedó en 7/15 casos funcionales y 46/60 turnos. Los fallos originales se conservaron en `historial_oraculos`. Limpieza final: cero grupos y cero blobs.
3. **Veredictos y casos parciales en ejecución.** La primera pasada de cinco casos quedó en `evaluacion/resultados/20261216-104817-b8a851`: tras reanudar A2 y reevaluar el cierre de A4, terminó con **5/5 casos funcionales, 20/20 turnos y 5/5 continuidades**, pero solo C2 y N2 aprobados internamente. Coste conocido de esa pasada: **25,86638676 USD**, con costes desconocidos adicionales. N2 y C2 quedaron resueltos. A2, A3 y A4 mostraron duplicación incremental de listas, trazas y referencias. Se corrigieron el planificador para no exigir ejecución no solicitada, la fusión por `modulo`/`archivo` en componentes, la sustitución de secuencias `orden` y de listas de texto actualizadas, la jerarquización de hallazgos por prioridad y la exigencia indebida de la palabra `conclusion` en el oráculo A4. Pasan 22 pruebas del arnés, 10 de v4 y 13 del banco; el oráculo A4 corregido acepta la entrega real. La segunda pasada, en `evaluacion/resultados/20261216-141537-5fed48`, terminó con 3/3 casos funcionales y A2 aprobado en los cuatro turnos. A3 y A4 conservaron rechazos por identidades de sección y duplicados heredados; se añadió una depuración recursiva verificada contra sus fragmentos reales. La validación de A3/A4 en `evaluacion/resultados/20261216-161702-3e52c0` terminó con 2/2 casos funcionales y 8/8 turnos, pero sin aprobación interna; coste conocido **14,11332313 USD**. La adjudicación local produjo nuevas reglas para sustituir hallazgos heredados por versiones completas con IDs, unir casos por hallazgo/categoría y reasignar la priorización, verificadas sobre los fragmentos reales. No quedaron objeciones ambiguas que justificaran otra revisión con inferencia. El primer piloto paralelo A3/A4 terminó en **3.009,982 segundos**, frente a **5.882,204 segundos** de la referencia secuencial —aproximadamente 49 % menos tiempo de espera—. Tras reevaluar los oráculos, ambos quedaron funcionales, aunque el veredicto interno siguió rojo por legado y duplicados. A3 terminó completamente verde en `evaluacion/resultados/20261216-185912-1a985f`: 4/4 turnos, continuidad y aprobación interna. A4 quedó funcional pero conservó rechazos por nuevas formas de duplicación; se añadieron identidades por `caso` y contenido, y la simulación con sus fragmentos produjo 11 pendientes, 4 políticas y 13 casos de no regresión únicos. La ejecución `evaluacion/resultados/20261216-194445-2926b0` terminó con 4/4 oráculos y continuidad, pero sin aprobación interna; coste conocido **6,97679857 USD**, con costes desconocidos. El revisor demostró que `pruebas.casos_propuestos` conservaba 57 objetos heredados sin ID además de los 28 casos canónicos. La fusión filtraba prosa, pero no esos objetos. Se corrigió para descartar también las entradas anteriores y nuevas sin ID cuando existe un catálogo identificado, con regresión en `app.verificar_arne`. La reconstrucción local desde los tres fragmentos reales de la última ronda produce 28 casos con IDs y nombres únicos, todos pendientes de ejecución, y supera el oráculo A4/4. La compuerta completa quedó verde: **115 pruebas** —app 11, v3 13, v4 10, audio 3, memoria 12, arnés 22, Azure 25, adaptador 6 y banco 13—, inventario de 17 interfaces/139 entradas y sintaxis JavaScript. Limpieza posterior: 0 grupos y 0 blobs. La validación definitiva de A4 terminó completamente verde en `evaluacion/resultados/20261216-204710-080ca6`: **4/4 oráculos, continuidad y aprobación interna en los cuatro turnos**. Coste conocido **4,207642 USD**, con costes desconocidos; duración de `bash-srl2qbqm`: **1.129,833 segundos**. El informe final contiene 18 casos diseñados T1–T18 con títulos e IDs únicos y 14 pruebas de no regresión NR1–NR14 con IDs únicos. Las ejecuciones aprobadas de A3 y A4 suman **8,95489008 USD conocidos** y 2.561,257 segundos, con costes adicionales desconocidos. La reducción aproximada del 49 % corresponde al piloto operativo paralelo —3.009,982 frente a 5.882,204 segundos—, cuyas entregas necesitaron correcciones posteriores; las ejecuciones verdes definitivas se realizaron por separado, por lo que no constituyen una medida limpia de velocidad en paralelo. Cierre: limpieza Azure ejecutada, servidor `bash-0o1uvl8i` detenido y sin inferencia en curso. Después de este cierre y de la consulta de gasto Azure, el usuario autorizó la batería completa en dos carriles; su ejecución figura en el paso 6.
4. **Casos parciales cerrados.** N4 y N5 quedaron reconciliados; C2, N2, A2, A3 y A4 tienen cuatro turnos superados, continuidad y aprobación interna en sus ejecuciones o reevaluaciones registradas. Los intentos y rechazos anteriores se conservan para trazabilidad. Los resultados válidos se encuentran en carpetas separadas; el consolidado histórico no representa una nueva batería completa.
5. **Compuerta previa a la batería completa.** Exigir regresiones locales verdes, resultados parciales adjudicados, inventario válido, servicio único con `OR27_MOTOR_PRUEBAS=azure`, disponibilidad de Azure y autorización explícita inmediata para consumir inferencia y recursos cloud. Comprobar RAM y ausencia de otras ejecuciones. Si algo falla, resolverlo antes de iniciar los 60 turnos.
6. **Batería completa autorizada y en ejecución.** Tras consultar el gasto Azure real, el usuario autorizó expresamente los 15 casos/60 turnos en dos carriles. Prerrequisitos verificados: Azure disponible, cero tareas previas, 2,55 GiB de RAM libres y 59/200 trabajos ACI registrados en el día UTC. Servidor `bash-464jw3r4` con `OR27_MOTOR_PRUEBAS=azure` y dos trabajadores. Carril 1 `bash-v2p3fstl`: `A1,C1,N1,A2,C2,N2,A3,C3`. Carril 2 `bash-uvs11pua`: `N3,A4,C4,N4,A5,C5,N5`. Resultados confirmados: carril 1 `evaluacion/resultados/20261217-105612-01d690`; carril 2 `evaluacion/resultados/20261217-105612-1d9dd9`. Ambos iniciaron correctamente A1 y N3, respectivamente, con cuatro turnos por caso y oráculos Azure activados. Ambos usan `evaluacion.ejecutar --max-turnos 4 --repeticiones 1 --confirmar-inferencia --timeout 7200`, con carpetas de resultados independientes y ACI limitado a un trabajo activo. Código, modelos y criterios congelados durante la pasada. Reanudar por caso sin repetir entregas ni inferencia confirmada si se interrumpe.
7. **Consolidar y cerrar.** Ejecutar `python -X utf8 -B -m evaluacion.resumir --resultados evaluacion/resultados`, exigir 15 casos/60 turnos y revisar funcionalidad, continuidad, aprobación interna, falsos veredictos, coste conocido y costes desconocidos. Actualizar `README.md`, `PLAN_ITERACION_4.md` y este recordatorio distinguiendo la pasada vigente de los resultados históricos y pilotos. Terminar con limpieza de ACI/blobs, servidor detenido y cero tareas activas.


## Pausa de la batería por cupo ACI · 17 de diciembre de 2026

La batería autorizada en dos carriles alcanzó el límite de **200 trabajos ACI en el día UTC** aproximadamente a las 20:58 UTC. Se detuvo el servidor `bash-464jw3r4` para evitar más inferencia sin oráculos. Los evaluadores conservaron los estados, no hay trabajos activos y `app.azure_recursos limpiar` devolvió 0 grupos y 0 blobs. No se modificaron código, modelos ni criterios.

Balance provisional, **sin sustituir todavía el consolidado global**: 57 registros de turno, 49 oráculos superados, 9/15 casos funcionales, 14/15 continuidades, 2/15 aprobaciones internas y **42,70007413 USD conocidos**, con costes adicionales desconocidos. Carril 1 `bash-v2p3fstl`: 7/8 funcionales, 31/32 turnos y 21,49897053 USD conocidos. Carril 2 `bash-uvs11pua`: 2/7 funcionales, 18/25 turnos y 21,2011036 USD conocidos.

Recuperación autorizada dentro de la misma batería, después de las 00:00 UTC del 18 de diciembre:

1. Iniciar de nuevo `OR27_MOTOR_PRUEBAS=azure python -X utf8 -B -m uvicorn app.server:app --host 127.0.0.1 --port 8765`.
2. C3/4 quedó `no_verificado` exclusivamente por el cupo. Ejecutar `python -X utf8 -B -m evaluacion.reevaluar evaluacion/resultados/20261217-105612-01d690 --casos C3 --max-turnos 4`; no requiere inferencia. Sus turnos 1–3 están aprobados.
3. Reanudar N4 con `python -X utf8 -B -m evaluacion.ejecutar --casos N4 --reanudar evaluacion/resultados/20261217-105612-1d9dd9/N4-r1 --confirmar-inferencia --timeout 7200`. Su turno 4 terminó con tres respuestas de contrato inválidas en el paso de suite unificada; conservar capturas y no repetir entregas confirmadas.
4. Reanudar C5 con el mismo comando, cambiando `--casos C5` y la ruta a `C5-r1`. La pausa local produjo `error_espera` en el turno 4; al arrancar el servidor, la tarea `20261217-140530-b6adb2567d` quedará recuperable.
5. N5 no llegó a crear tarea (`id_tarea=null`, `error_envio`) ni consumió inferencia. Ejecutarlo como caso nuevo con `python -X utf8 -B -m evaluacion.ejecutar --casos N5 --max-turnos 4 --confirmar-inferencia --timeout 7200`. El consolidado tomará esta nueva ejecución como la vigente para N5 y conservará el intento anterior como evidencia.
6. Mantener como máximo dos carriles de inferencia. Al terminar, comprobar 15 casos/60 registros, ejecutar `evaluacion.resumir`, revisar veredictos y fallos, actualizar documentación, limpiar Azure y detener el servidor.

Incidencias que no deben ocultarse ni repetir ciegamente:

- **A4/4:** el planificador devolvió un `limite` afirmando a la vez que el informe se puede cumplir sin capacidades adicionales y que los fuentes no se modifican; `motor.planificar` convierte cualquier límite no vacío en `bloqueada`. Queda `error_entrega`/`no_ejecutado` y no se recuperará cambiando criterios a mitad de la pasada. Requiere adjudicación posterior y, si se corrige, una nueva ejecución autorizada.
- **N3/2–4:** el oráculo falla de forma reproducida en `Filtro por etiqueta roto`; OR27 aprobó esos turnos. Es un desacuerdo funcional pendiente de adjudicación, no un fallo transitorio de Azure.
- A1, C1, N1, C2, N2, A3, C4 y A5 tienen oráculos verdes pero rechazo o incertidumbre interna que deberá revisarse al consolidar; no se repetirá inferencia solo para cambiar esos veredictos.

Recuperación programada mediante cron de una sola ejecución: **01MA2X61BBX0SBRNF4D39Z0A0C**, a las **18:07 locales del 17 de diciembre** (00:07 UTC del 18 de diciembre). El disparador necesita que esta sesión siga viva y esté inactiva; si la sesión se cierra, retomar manualmente los pasos anteriores sin lanzar una batería nueva completa.


## Batería completa y cierre · 17 de diciembre de 2026

**Resultado consolidado vigente: 15 casos/60 turnos, 11/15 funcionales, 15/15 continuidades, 3/15 aprobaciones internas completas y 51/60 turnos superados.** Los otros nueve turnos son siete fallos de oráculo y dos entregas sin oráculo por errores de producción. No queda ningún `no_verificado`. Coste histórico de inferencia conocido: **46,26636744 USD** —el consolidado muestra 46,266367—, con costes adicionales desconocidos. Estas métricas de modelos se conservan solo como histórico por tarea/proceso y no se mezclan con la facturación Azure.

Resultados: `evaluacion/resultados/consolidado.json` y `consolidado.md`; carril 1 `20261217-105612-01d690`, carril 2 `20261217-105612-1d9dd9`, nueva ejecución de N5 `20261217-153723-9356de`. Se comprobó que cada caso vigente pertenece a esta batería y que N5 procede de su nueva ejecución, sin mezclar pilotos.

Casos funcionales: A1, A2, A3, A5, C1, C2, C3, C4, C5, N1 y N2. Incidencias adjudicadas:

- N3: expectativa de orden no contractual del oráculo; el filtro funciona y la aprobación no constituye un falso positivo demostrado.
- N4: entrega sin oráculo en el turno 4 por respuestas de más de 120 000 caracteres o plazo agotado.
- A4: entrega sin oráculo en el turno 4 por el límite contradictorio emitido por el planificador.
- N5: fallos reales por restringir IDs a enteros y exigir que el directorio base de exportación ya exista. El último oráculo, trabajo `d186eb3a7a334da0833eb2afbd2ac419`, confirmó el fallo de base y eliminó el estado pendiente; los 429 anteriores se conservan en `historial_oraculos`.
- N2: el fallo del comando de descubrimiento documentado se confirmó localmente con `ImportError: Start directory is not importable`. La aprobación completa se calcula por los cuatro turnos, no solo por el estado final.

Cambios de infraestructura aplicados durante la recuperación: control de gasto Azure separado de modelos, corrección de `independiente` al reanudar un dictamen previo y reintentos 429 con encabezados estándar y específico de Cost Management. Se añadió una caché de diez segundos para evitar consultas duplicadas. Finalmente, **el usuario pidió ignorar temporalmente Cost Management porque el gasto está lejos del presupuesto y diseñar después una consulta menos frecuente**. La consulta local quedó desactivada por defecto (`OR27_AZURE_VERIFICAR_COSTE=0`); el presupuesto `or27-lab-50` conserva sus alertas, pero no hay pausa local automática. `OR27_AZURE_VERIFICAR_COSTE=1` conserva como opción el comportamiento anterior. La documentación vigente en `README.md`, `AZURE.md` y `PLAN_ITERACION_4.md` refleja esta decisión.

Verificación final: **121 pruebas locales superadas**, inventario de 17 interfaces/139 entradas y sintaxis JavaScript. La última reevaluación de N5 se ejecutó sin inferencia y sin consultar Cost Management. Limpieza: 0 grupos, 0 blobs, `az container list` devolvió `[]`, servidores detenidos, **0 tareas activas y 0 tareas programadas**. No queda ninguna ejecución autorizada pendiente.


## Pilotos acotados y nueva batería autorizados · 17 de diciembre de 2026

El usuario autorizó ejecutar los pilotos A4/N4/N5 y, después, una batería limpia de los 15 casos. Antes de la inferencia se aplicaron correcciones acotadas:

- N3 compara los IDs de `listar` sin imponer orden. Su reevaluación en Azure, sin inferencia, terminó **4/4 turnos, continuidad y aprobación interna**; los fallos anteriores se conservan en `historial_oraculos`.
- Los planes que declaran factibilidad mediante «se puede cumplir» ya no bloquean; un `limite` acompañado de pasos o criterios se rechaza como contradicción contractual, mientras una limitación con plan vacío conserva el bloqueo legítimo.
- El presupuesto de 120 000 caracteres se calcula sobre las entregas nuevas de cada turno y la versión vigente de cada ruta, sin descontar artefactos heredados. En N4 se confirmó que 117 549 caracteres acumulados dejaban solo 2 451 antes de generar `pruebas.py`; las capturas completas de esa suite medían entre 12 209 y 44 931 caracteres.
- Las suites independientes conservan nombres y cobertura contractual entre turnos, incluyen base y padres inexistentes para creación de subcarpetas y mantienen IDs textuales/enteros cuando el tipo no está fijado. Una propuesta de aprobación con suite roja permite reparar expectativas inválidas sin eliminar pruebas y exige otra ejecución; cualquier fallo contractual vigente bloquea `APROBADO`.

Compuerta previa: **125 pruebas locales superadas**, inventario de 17 interfaces/139 entradas y `node --check app/ui.js` correcto. Azure disponible, sin tareas programadas previas y con unos 2,4 GiB de RAM libres.

Servidor con `OR27_MOTOR_PRUEBAS=azure`: `bash-li5rv3o1`. Pilotos nuevos A4/N4/N5: `bash-wuzk8rk6`, con cuatro turnos por caso, oráculos Azure y espera de 7 200 segundos por turno. La batería limpia se lanzará únicamente después de adjudicar estos pilotos. El servidor se detendrá y se limpiarán los recursos al cerrar.


### Primera pasada de pilotos y ajuste incremental de verificación

Resultados en `evaluacion/resultados/20261217-175505-113955`: **11/12 turnos y 3/3 continuidades**. A4 terminó 4/4 con aprobación interna; N4 terminó 4/4 funcional; N5 quedó 3/4 porque su turno 3 usó `l.cliente`, una columna inexistente. El turno 4 corrigió esa consulta y superó el oráculo.

N5/3 también reveló que reescribir toda la suite acumulada podía agotar el plazo o eliminar pruebas anteriores. La verificación se separó entonces en módulos por turno: cada generación produce solo pruebas nuevas y `or27*_verificacion.py` las ejecuta todas. Las nuevas comprobaciones SQL deben ejercitar la API pública sobre una base migrada con filas legadas, validando alias/columnas, agregación, orden y paginación. La compuerta completa volvió a pasar con **125 pruebas**, inventario y sintaxis JavaScript. El servidor anterior se detuvo antes de cargar este ajuste; N5 se repetirá desde cero antes de lanzar la batería completa.


### Reanudación de N5/4

La repetición `evaluacion/resultados/20261217-202737-21e844` dejó N5 con **3/4 turnos superados**: los turnos 1–3 pasaron, incluida la consulta de totales y la migración. El turno 4 no produjo entrega porque dos planes tenían 11 criterios y otro usó `tests/pruebas.py`. La planificación ahora declara expresamente un total de 1–10 criterios y agrupa los heredados relacionados. Pasan las 26 pruebas del arnés, las 11 de v4 y las 13 del banco, además de la sintaxis JavaScript. Servidor `bash-gpp2s5fg`; reanudación del mismo caso conservando las entregas verificadas: `bash-pwrgzubs`.


## Batería limpia de 15 casos en ejecución

N5 terminó **4/4 turnos, continuidad completa y caso funcional** en `evaluacion/resultados/20261217-202737-21e844`; N3, A4 y N4 también quedaron funcionales en sus pilotos. Se limpiaron los recursos Azure previos (0 grupos y 0 blobs) y se reinició el servidor. Docker está detenido; la RAM libre quedó en torno a 1,3 GiB, por lo que ONNX puede quedar diferido y la recuperación continúa con FTS5 según el umbral vigente.

Servidor de la batería: `bash-vf6808cp`. Código y criterios congelados durante la pasada. Dos carriles nuevos, cada uno con cuatro turnos por caso, una repetición, oráculos Azure y espera de 7 200 segundos:

- `bash-gjth5mmw`: A1,C1,N1,A2,C2,N2,A3,C3.
- `bash-71jeg2ho`: N3,A4,C4,N4,A5,C5,N5.

Al terminar ambos: comprobar que las carpetas nuevas contienen exactamente los 15 casos y 60 turnos, ejecutar `evaluacion.resumir`, revisar fallos y veredictos, actualizar documentación, limpiar Azure y detener el servidor. No mezclar los pilotos con la selección de la batería limpia.


## Resultado de la primera batería limpia y recuperación · 18 de diciembre de 2026

La primera pasada completa quedó en **50/57 turnos registrados**, 11/15 casos funcionales, 13/15 continuidades y 3/15 aprobaciones internas. Carril 1 `20261217-221325-d51932`: 30/32; carril 2 `20261217-221325-f63839`: 20/25. Faltaban C4/4 y N5/3–4; N1 falló composición monetaria en dos turnos y N3 falló en tres por prohibir reutilizar IDs eliminados.

Correcciones antes de recuperar:

- El corrector acepta archivos completos solo en las rutas modificadas y conserva las demás, en lugar de exigir todo el historial de entregas.
- La planificación, revisión y verificación exigen el orden total con impuestos y después descuento.
- Las pruebas incluyen eliminar y volver a crear el mismo ID salvo prohibición explícita; la unicidad se limita a registros vigentes.

Compuerta: **126 pruebas locales**, inventario y sintaxis JavaScript superados. Servidor `bash-ekk4s12j`. Recuperación limpia N1/N3: `bash-jfr9sosa`. Reanudación C4 y después N5: `bash-0t070vs7`. El consolidado final debe distinguir la primera pasada de los resultados recuperados y seleccionar únicamente las carpetas vigentes de esta batería y sus recuperaciones.


### Recuperación N1/N3/C4 y repetición final N5

N1 y N3 terminaron **8/8 turnos** en `evaluacion/resultados/20261218-034517-6e7583`; C4 quedó **4/4 funcional** tras reanudar. N5 superó los turnos 1 y 2, pero el turno 3 devolvía `TotalCliente(cliente,total,facturas)` con tres campos y el oráculo exige pares `(cliente,total)`. El turno 4 produjo archivos pero no obtuvo la segunda revisión. Se añadió la comprobación explícita de pares a planificación, revisión, corrección y verificación; pasan las 27 pruebas del arnés, 11 de v4 y 13 del banco, además de JavaScript. Como el artefacto del turno 3 también falló, N5 se repite desde cero con el servidor `bash-rn0mq3vo` y la ejecución `bash-794psz4u`.


## Batería y recuperación completadas · 60/60

**Resultado vigente: 15/15 casos funcionales, 15/15 continuidades, 60/60 turnos superados y 3/15 aprobaciones internas completas.** Todos los oráculos vigentes figuran como `superado`; no queda `no_verificado` ni entregas pendientes. La primera pasada había quedado en 50/57 registros y se recuperó con las correcciones ya documentadas.

Selección comprobada: carriles `20261217-221325-d51932` y `20261217-221325-f63839`, recuperación N1/N3 `20261218-034517-6e7583` y N5 final `20261218-051504-987c44`. N5 terminó 4/4 tras reanudar el turno 3 y cerrar el 4. No se mezclaron los pilotos anteriores con la selección.

Coste histórico de inferencia conocido de las ejecuciones seleccionadas: **47,931976 USD**, con costes adicionales desconocidos. Se conserva separado del gasto Azure. Compuerta final: **126 pruebas locales**, inventario de 17 interfaces/139 entradas y sintaxis JavaScript. Cierre: 0 grupos, 0 blobs, `az container list` devolvió `[]` y el servidor quedó detenido. Los resultados están en `evaluacion/resultados/consolidado.json` y `consolidado.md`.


## Resultado Empírico Batería Viva `15 × 4 × 3` sin Selección (`U-6.7` · `20261227-095007-efd1c6`) · 28 de diciembre de 2026

> **Cifras corregidas el 29-dic-2026 (Iteración 16, Bloque 6, `ADR-055`).** Varias cifras de esta sección están superadas; se conservan como registro de lo que se publicó. Las vigentes están en la sección siguiente, "Recálculo de la corrida `20261227-095007-efd1c6`". En concreto: el costo es `$48.31` y no `$100.80`; participaron `18` perfiles en `8` familias y no `29` en `10`; "el doble que v4" no es una comparación válida (v4 era la última aparición por caso entre 38 corridas, con `k=1` y otros oráculos); la "precisión de aprobación `82.24 %`" no mide al juez, porque la tasa base de entregas correctas era `81 %`; la causa raíz 2 estaba mal descrita (`persistencia.py` no se perdió: el oráculo exigía la palabra `astimezone`); y faltaba una causa, la mayor: `Ran 0 tests` en `cambios`.

- **Ejecución completa en GCP Cloud Run (`evaluacion/gcp_oraculos.py` + `evaluacion/ejecutar.py --concurrencia 4`):** **45 conversaciones independientes** (`15 casos × 4 turnos × k=3`, `0` reintentos manuales ni selección de intentos), `29` perfiles CLI activos en las **10 familias matemáticas**, pruebas y oráculos externos aislados en `or27-polyglot-runner` (`UID 65534`, `0 IAM`), duración **`8 h 12 m 16 s`**, costo equivalente API conocido **`\$100.8001 USD`** (`\$0.00` desembolso neto en suscripciones planas). Artefactos en [resumen.md](../../../evaluacion/resultados/20261227-095007-efd1c6/resumen.md) y [resumen.json](../../../evaluacion/resultados/20261227-095007-efd1c6/resumen.json).
- **Métricas globales (`15` casos únicos, `45` conversaciones):**
  - **`pass@1 = 0.5333`** (`24/45` conversaciones completas de 4 turnos superaron el 100 % de los oráculos externos).
  - **`pass@3 = 0.6667`** (`10/15` casos superaron los 4 turnos en `>= 1` repetición: `A1, A2, A3, A5, C2, C3, N1, N2, N3, N4`).
  - **`pass^3 = 0.3333`** (`5/15` casos superaron `12/12` turnos en las 3 repeticiones: `A1, A2, N2, N3, N4`).
  - **Continuidad de chat (4 turnos):** `35/45` (`77.78 %`) · **Aprobación interna OR27 (4/4 turnos):** `18/45` (`40.00 %`, el doble del `20.00 %` [`3/15`] de v4) · **Turnos superados:** `120/148` evaluados (`81.08 %`; `120/159` iniciados = `75.47 %`).
- **Por categoría (`k=3`):** **Creación (`N1–N5`)** `pass@1 = 0.7333`, `pass@3 = 0.8000`, `pass^3 = 0.6000` · **Análisis (`A1–A5`)** `pass@1 = 0.6667`, `pass@3 = 0.8000`, `pass^3 = 0.4000` · **Cambios (`C1–C5`)** `pass@1 = 0.2000`, `pass@3 = 0.4000`, `pass^3 = 0.0000`.
- **Matriz de confusión Juez Interno vs. Oráculo Externo (`148` turnos evaluados):** `TP = 88`, `TN = 9`, `FP = 19`, `FN = 32` (`20` `INCIERTO` + `12` `RECHAZADO`) → **precisión de aprobación `82.24 %` (`88/107`)** y concordancia `65.54 %` (`97/148`).
- **3 causas raíz empíricas registradas en `MEMORIA_DISENO_OR27.md` (`#32`):** (1) bloqueo `(contrato) el corrector no admite rutas nuevas` en proyectos `cambios` sin archivo inicial de tests cuando `corregir()` intenta crear `test_*.py` (`7/11` turnos abortados); (2) pérdida de `persistencia.py` en `componentes` durante el delta incremental de `A4` Turno 2 (`3/3` repeticiones, pese a pasar `T1`, `T3` y `T4`); y (3) agotamiento del timeout cliente de `2,400 s` / desalineación de firmas en `N5` bajo 4 carriles concurrentes de Cloud Run.

## Recálculo de la corrida `20261227-095007-efd1c6` y medición de los oráculos (`I16-6.1` a `I16-6.3`) · 29 de diciembre de 2026

Sin repetir inferencia. Se reproduce con `python -X utf8 -B -m evaluacion.metricas evaluacion/resultados/20261227-095007-efd1c6 --ejecutar-entregas C1,N1` (escribe `metricas.json` y `metricas.md` junto a la corrida; `evaluacion/resultados/` no se versiona) y `python -X utf8 -B -m evaluacion.medir_oraculos`.

### Oráculos `A1–A5`: tasa de error medida

Corpus etiquetado en `evaluacion/corpus_oraculos.py`: 24 informes por caso (válidos con cinco redacciones, inglés, claves alternativas, fusionados; inválidos por relleno, diagnóstico contrario, copia del enunciado, defecto ausente, archivo equivocado…) más las nueve entradas de la revalidación. 239 evaluaciones.

| Versión de los oráculos | Falsos aprobados (de 130 inválidos) | Falsos rechazos (de 109 válidos) | Entradas de la revalidación mal clasificadas |
|---|---:|---:|---:|
| Día de la corrida (`ac50bb4`) | 47 · IC 95 % `[0.28, 0.45]` | 55 · IC `[0.41, 0.60]` | 8 de 9 |
| `v7.1.0` (`af05427`, "anti-placebo") | 29 · IC `[0.16, 0.30]` | 78 · IC `[0.63, 0.79]` | 9 de 9 |
| **Actuales (rúbrica de defectos sembrados)** | **10 · IC `[0.04, 0.14]`** | **0 · IC `[0.00, 0.03]`** | **0 de 9** |

- Los 10 falsos aprobados actuales son una sola clase, declarada de antemano: las palabras correctas sin formar una frase. Una rúbrica por vocabulario no puede distinguirla; hace falta un juez con modelo o una rúbrica estructurada.
- **Límite de la medición:** el corpus lo escribió quien escribió la rúbrica, y la rúbrica se ajustó mirando los 59 informes reales de esta corrida. Las tasas son un piso optimista, no una estimación independiente. Backlog 52.
- Cambios de criterio respecto a `v7.1.0`: ya no se exige un hallazgo por defecto ni una clave llamada `conclusion`, porque el enunciado no lo pide (eran requisitos ocultos, como el `Decimal` de `C1`).

### La corrida, con ambos juegos de oráculos

| Medida | Oráculos del día | Oráculos actuales |
|---|---:|---:|
| Turnos superados sobre 180 previstos | 120 | 136 |
| Conversaciones completas (4 turnos) | 24/45 = 0.53 · IC por clúster `[0.31, 0.73]` | 31/45 = 0.69 · IC `[0.49, 0.87]` |
| Por categoría, conversaciones completas | — | análisis 13/15 · cambios 6/15 · creación 12/15 |
| Juez interno · sensibilidad | 0.73 | 0.72 |
| Juez interno · especificidad | 0.32 (9/28) | 0.25 (3/12) |
| Juez interno · kappa de Cohen | 0.05 | −0.01 |

- **Turnos por causa (180):** superados 120 · `fallo_oraculo` 16 (`C1` 6, `N1` 4, `A3` 3, `A4` 3) · `fallo_modelo` 19 · `fallo_infra` 4 · `aborto` 21 (turnos que no llegaron a ejecutarse).
- **El juez interno no se puede dar por bueno.** Rechazó 38 entregas correctas (25 en `cambios`, 13 en análisis) y aprobó 9 de las 12 incorrectas. Con solo 12 entregas incorrectas la especificidad tiene un intervalo muy ancho; hace falta una corrida con más negativos.
- **Costo:** `$48.31` conocido sin doble conteo; es un piso, porque 618 de 1316 llamadas a modelo (47 %) no tienen precio (Codex, agy, Vibe, Qwen, Kimi).
- **Perfiles:** 18 en 8 familias. Claude, Grok y Codex hacen el 84 % de las llamadas. Llamadas con error: agy 34 %, opencode 31 %, qwen 25 %, vibe 10 %; Claude, Grok y Codex por debajo del 4 %.
- **Latencia por turno:** mediana 413 s, p95 1703 s.
- **Las repeticiones no son independientes** (el selector pondera por historial global), por eso los intervalos remuestrean casos enteros.
- `C1` y `N1` se recalcularon ejecutando en local las entregas guardadas; el resto de casos no analíticos conserva el veredicto guardado porque sus oráculos no cambiaron.
- **Esta corrida es de `v7.0.0`.** Ni los arreglos de `v7.1.0` ni los de la Iteración 16 tienen todavía una corrida viva que los valide.

