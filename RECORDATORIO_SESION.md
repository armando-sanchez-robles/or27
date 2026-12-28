# OR27 · Estado Operativo Vigente (`v7.1.0` · `ADR-048` · 28 de diciembre de 2026)

- **Versión activa:** **`OR27 v7.1.0`** ([PLAN_ITERACION_15.md](PLAN_ITERACION_15.md), [README.md](README.md), [MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md)). Planes históricos `PLAN_ITERACION_1..14` archivados en [docs/planes_historicos/](docs/planes_historicos/).
- **Arranque y apagado verificados (`$LASTEXITCODE` estricto):**
  - Cloud SQL PostgreSQL 16 + `pgvector` + Cloud Run: `.\iniciar_or27_cloud.ps1`
  - SQLite local fuera de OneDrive (`%LOCALAPPDATA%\OR27\datos`) respaldada en Google Cloud Storage (`gs://or27-artefactos-14036266998/sqlite-sync/`): `.\iniciar_or27_cloud.ps1 -Backend sqlite -SqliteGcsSync`
  - Apagado y recolección paginada de previews (Cloud Run + Neon + Upstash): `.\detener_or27_cloud.ps1`
- **Compuertas de calidad (`56/56` suites offline 100 % herméticas + JS unit tests + Postgres 16 CI):**
  `node --check app/ui.js`, `node --test app/test_ui_helpers.mjs`, `python -X utf8 -B inventario/comprobar.py`, `python -X utf8 -B -m evaluacion.eval_gate`, `python -X utf8 -B -m evaluacion.confiabilidad_mast` y `python -X utf8 -B -m app.ejecutar_pruebas --workers 4`.
- **Alcance de `#empresas`:** congelado intacto como módulo demostrativo/experimental `v7.0.0` (`0` archivos modificados en Iteración 15).

---

# Bitácora Histórica Acumulada · Desde el 14 de diciembre de 2026

**Estado final de la iteración 4: completada.** El plan está en [PLAN_ITERACION_4.md](docs/planes_historicos/PLAN_ITERACION_4.md) y la guía actualizada en [README.md](README.md). El servidor y Docker quedaron detenidos al finalizar. Para retomar, abrir una sola instancia con `python -m uvicorn app.server:app --host 127.0.0.1 --port 8765` y, si hacen falta pruebas Docker, iniciar Docker Desktop.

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

La arquitectura está en [MEMORIA_SEMANTICA.md](MEMORIA_SEMANTICA.md). El ejecutor y la reanudación están documentados en [evaluacion/README.md](evaluacion/README.md).

## Resultado real de la batería

**15 casos, 60 turnos: 15 chats completos, 12 casos funcionales y 55 turnos superados.** Costo conocido: **16,453962 USD**, con otros costos no informados. Resultados en [consolidado.md](evaluacion/resultados/consolidado.md) y [consolidado.json](evaluacion/resultados/consolidado.json).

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

## Al retomar

Priorizar análisis de A4/A5 y el cierre de N5 si se busca mejorar la tasa funcional. Revisar también los falsos rechazos del revisor interno frente a oráculos. No ejecutar otra batería completa sin confirmar explícitamente cuota y RAM. El modelo local se descarga solo con `python -X utf8 -B -m app.memoria_worker --db datos/memoria.sqlite --instalar`; después funciona sin red.

## Análisis añadido · evolución del orquestador

La investigación de patrones, la revisión adversarial con Codex/Claude y la clasificación detallada de las nueve discrepancias están en [Analisis_orquestador_2026-12-14.md](Analisis_orquestador_2026-12-14.md). La dirección recomendada es un arnés de incrementos verificables con recuperación transaccional ligera; DAG, paralelismo, leases distribuidos y selección adaptativa quedan condicionados a evidencia.

La inspección detallada cambió la lectura inicial de las métricas: A4/3 es un falso aprobado real; C1/1 y C1/2 son falsos rechazos históricos por descubrimiento de pruebas; A4/1 es principalmente léxico; N5/4 es un artefacto de la batería que reanudó el turno 3 y lo guardó como turno 4; A1/4, A3/4, A5/4 y C5/4 son rechazos defendibles por defectos que el oráculo no cubre. No se debe optimizar el revisor para eliminar indiscriminadamente las nueve discrepancias.

Primer paso completado: seis regresiones con correcciones — snapshot vigente con historial por generación, recuperación de captura sin repetir inferencia, doble reclamo mediante CAS, resultado tardío sin sobrescritura, archivo de pruebas explícito y reanudación de la batería con el índice correcto. Detalles en la sección 10 del análisis enlazado.

Validación: 56 comprobaciones superadas (`app.verificar` 10, v4 9, v3 13, audio 3, memoria 12, banco 6 y Docker real 3), inventario y sintaxis web. No se consumió inferencia nueva. Las dos pruebas de embeddings no se ejecutaron porque la RAM libre quedó por debajo del umbral y activó `memoria_diferida`; no se bajó el umbral ni se contaron como éxito. Docker se arrancó para los controles y se detuvo después.


## Intermediario Azure · piloto completado

Se creó y verificó una capa de ejecución remota para pruebas de proyectos, sin entregar claves de Azure a los modelos. La guía es [AZURE.md](AZURE.md) y el análisis completo está en la sección 11 de [Analisis_orquestador_2026-12-14.md](Analisis_orquestador_2026-12-14.md).

Recursos exclusivos: `rg-or27-lab-centralus`, Storage privado, ACR Basic `or27acrf6e0dad654`, identidad `or27-recursos-broker` y presupuesto mensual de 10 USD con alertas al 50/80/100 %. RBAC: Contributor y Storage Blob Data Contributor solo en ese grupo; AcrPull solo en el registro. No se modificaron recursos de LabFrusco.

La credencial anual se cifró con DPAPI en `%LOCALAPPDATA%\OR27\seguridad\azure-control-plane.dpapi`, fuera de OneDrive. El perfil PublishSettings del otro proyecto no se copió: solo sirve para publicar App Service. Los adaptadores de modelos eliminan variables Azure y usan un `AZURE_CONFIG_DIR` temporal vacío. ACI recibe la entrada mediante un inicializador; el contenedor de pruebas no tiene SAS, identidad administrada ni variables Azure y arranca como UID 65534.

Para usarlo en una nueva PowerShell:

```powershell
$env:OR27_MOTOR_PRUEBAS = "azure"
python -m uvicorn app.server:app --host 127.0.0.1 --port 8765
```

`local` selecciona Docker. El modo Ejecutar de un solo programa sigue usando motores locales. Límites remotos: una ejecución activa, diez solicitudes/día UTC, 15 minutos, 1 vCPU/2 GB, 500 archivos/5 MiB y 32 KiB de salida. El presupuesto alerta, pero no corta gasto; ACR Basic tiene cargo fijo.

Comprobaciones:

```powershell
python -X utf8 -B -m app.azure_provision comprobar
python -X utf8 -B -m app.azure_recursos estado
python -X utf8 -B -m app.verificar_azure
python -X utf8 -B -m app.verificar_azure_real  # consume ACI, sin inferencia
python -X utf8 -B -m app.azure_recursos limpiar
```

Resultado: 77 comprobaciones superadas —53 base, 20 regresiones Azure, demo ACI y 3 controles reales mediante el motor—, inventario y sintaxis web correctos. No se inició Docker ni se consumió inferencia. Limpieza final: 0 grupos, 0 blobs y lista ACI vacía. La recuperación manual está disponible; la recuperación automática distribuida queda para una fase posterior.


## Embeddings locales · pendiente por RAM cerrado

Tras comprobar el intermediario Azure se ejecutó `python -X utf8 -B -m app.verificar_embeddings` con el umbral de RAM sin cambios. Las dos pruebas reales pasaron en 8,915 s: `test_pico_de_memoria_del_trabajador` y `test_recuperacion_semantica_real`. El bloqueo inmediato de embeddings por memoria queda resuelto; no se inició Docker Desktop ni se consumió inferencia remota.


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


## Preferencia para futuras apps web · AWS Amplify Basic · 16 de diciembre de 2026

El usuario pidió conservar **AWS Amplify Gen 3 Basic** como opción para futuras aplicaciones web y reducir gastos de nube. Al planificar un prototipo, proyecto personal o MVP con tráfico moderado y pausas tolerables, evaluar primero esta alternativa frente a contratar hosting, PostgreSQL y autenticación por separado. Comprobar las cuotas, regiones y funciones vigentes antes de desplegar.

Arquitectura inicial sugerida cuando encaje: Next.js o React/Vite con TypeScript, Node.js para rutas de servidor si hacen falta, PostgreSQL mediante migraciones SQL con seguridad por fila (RLS), autenticación administrada, desarrollo local con Docker y despliegue primero en `preview`, pruebas reales y después en `production`. El comando de despliegue es `aws amplifygen3 deploy`.

Cuotas Basic verificadas en las fuentes enlazadas: **0 USD/mes sin caducidad**, hasta 25 apps y 2 backends, 1 GB de base de datos por backend, 100 GB de transferencia y 1 millón de solicitudes CDN al mes, 5 vCPU-horas y 400 GB-horas compartidos entre compilaciones y renderizado en servidor, y 100 BCU-horas mensuales por backend. Incluye AWS Shield Standard y reglas administradas de AWS WAF. El millón de solicitudes corresponde al CDN; base de datos, autenticación y Data API consumen BCU por separado.

Límites que deben condicionar la elección:

- A la capacidad mínima de 0,5 BCU, la cuota equivale aproximadamente a 200 horas activas por backend al mes. El backend se duerme tras 5 minutos sin tráfico y despierta en segundos.
- Tras 7 días sin uso, Basic pausa el backend y conserva los datos; se reactiva con `aws amplifygen3 backend resume`.
- Al agotar una cuota, Basic pausa el recurso correspondiente sin generar cargos adicionales de Amplify. Un backend pausado necesita reanudación; si se alcanza el límite de almacenamiento, hay que liberar datos o cambiar de plan.
- Basic carece de recuperación PostgreSQL a un punto anterior en el tiempo. Gen 3 no incluye tareas programadas, funciones independientes, WebSockets ni suscripciones en tiempo real.
- S3, Bedrock, dominio/DNS y otros servicios conectados tienen su propia facturación. Revisar esos costes antes de añadir integraciones.

Fuentes consultadas: [anuncio oficial de AWS Amplify](https://www.aboutamazon.com/news/aws/what-is-aws-amplify), [precios oficiales](https://aws.amazon.com/amplify/pricing/), [guía AWS de costos en Basic](https://builder.aws.com/content/3NWs14DntL0Y5tZNnGydL8fPR0t/how-much-does-it-cost-to-host-a-nextjs-app-on-aws), [tutorial oficial de despliegue](https://builder.aws.com/content/3NAOwCCvWFVv6OBDblSEhXcaFDk/how-to-build-and-deploy-a-full-stack-app-with-aws-amplify) y [prueba técnica con límites de Gen 3](https://builder.aws.com/content/3MvaWd5QFhnBQnb0g1LGW2Pb0uv/aws-amplify-gen-in-practice-postgres-sign-in-and-bedrock-ai-in-one-app-and-what-changed-from-gen).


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


## Gasto Azure atribuible a OR27 · consulta del 17 de diciembre de 2026

Antes de autorizar la batería completa, el usuario pidió el gasto Azure real del proyecto. Se consultó el grupo dedicado `rg-or27-lab-centralus` mediante Azure Cost Management Query Usage, API `2023-11-01`, con `timeframe=MonthToDate`, alcance de grupo de recursos y agregación `PreTaxCost`. Consulta: **2026-12-17T15:53:57Z**.

**Acumulado reportado desde el 1 hasta el 17 de diciembre: 0,547504224111385 USD antes de impuestos**, redondeable a **0,55 USD**. El grupo se aprovisionó el 15 de diciembre. Coinciden los totales por servicio y por día:

- Container Registry: **0,380190363 USD**.
- Container Instances: **0,164846461111386 USD**.
- Storage: **0,0024674 USD**.
- Bandwidth: **0 USD**.
- Uso diario: 15 de diciembre **0,224704070717734 USD**; 16 de diciembre **0,237414256109293 USD**; 17 de diciembre **0,0853858972843584 USD**, día aún abierto.

El presupuesto `or27-lab-10` mostraba por separado `currentSpend=0,357877370566468 USD`. Para el dato comunicado se usó la consulta detallada de Cost Management, cuyos subtotales por servicio y por día suman el mismo total; las cifras están sujetas a actualizaciones de facturación hasta el cierre del período.

Los `costo_conocido` de `evaluacion/resultados` son métricas de las ejecuciones y los modelos, **no una consulta a la facturación Azure**, y no deben mezclarse con este importe. En el momento de esta consulta todavía no se había autorizado la batería ni se lanzó nueva inferencia. Después de conocer este desglose, el usuario autorizó expresamente la batería en dos carriles, registrada en el paso 6 anterior. Referencia: https://learn.microsoft.com/en-us/rest/api/cost-management/query/usage?view=rest-cost-management-2026-06-01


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


## Control de gasto Azure de 50 USD · 17 de diciembre de 2026

A petición del usuario se eliminó el límite de 200 trabajos ACI por fecha UTC. `MAX_DIARIAS` ya no existe y los registros de `datos/azure-trabajos` se conservan para trazabilidad, no para limitar por cantidad.

La política vigente usa `PRESUPUESTO_USD=50` en `app/azure_recursos.py` y `datos/azure-recursos.json`. Antes de crear cada trabajo ACI, después de adquirir el turno compartido, `ControlAzure.comprobar_presupuesto()` consulta `Microsoft.CostManagement/query`, API `2023-11-01`, con `MonthToDate` y `PreTaxCost`, limitado a `rg-or27-lab-centralus` y en USD. Al llegar a 50 USD, o si el importe no puede verificarse, se pausa el nuevo trabajo, se libera el turno y no se crea grupo ni blob. `azure_provision.comprobar` también devuelve gasto mensual y presupuesto, y bloquea los oráculos si se alcanza el umbral. Los modelos externos no forman parte de este importe. La pausa afecta a trabajos nuevos; la facturación puede retrasarse y no hay un corte exacto en tiempo real.

Se creó el presupuesto Azure `or27-lab-50` de **50 USD mensuales**, con alertas al 50/80/100 %, y se eliminó `or27-lab-10`. La identidad existente pudo consultar Cost Management con sus permisos actuales; no se concedieron roles adicionales. Comprobación real: **0,596096279511386 USD** este mes, por debajo del umbral.

Verificación: compuerta completa de **117 pruebas** —app 11, v3 13, v4 10, audio 3, memoria 12, arnés 22, Azure 27, adaptador 6 y banco 13—, inventario 17 interfaces/139 entradas y sintaxis JavaScript. Las 27 pruebas Azure y 6 del adaptador se repitieron tras situar la lectura de gasto después del turno compartido; cubren más de 200 registros sin bloqueo, pausa exacta en 50 USD, ámbito/moneda de la consulta y liberación del turno sin crear trabajos. `README.md` y `AZURE.md` reflejan la política vigente.

El cambio se limita a la protección de gasto autorizada; modelos y criterios de evaluación se mantienen congelados. La recuperación programada `01MA2X61BBX0SBRNF4D39Z0A0C` quedó cancelada para evitar duplicaciones. Nuevo servidor `bash-w3ughj3r`. C3 se reevaluó con el trabajo ACI 201 y quedó **4/4 turnos, continuidad y caso funcional**, sin inferencia nueva; el carril 1 quedó con 8/8 casos funcionales. Recuperación en curso: `bash-ngdmhidk` para N4 y después C5; `bash-yo1hh2nu` para N5 como caso nuevo. A4 conserva su bloqueo de planificación y N3 su fallo funcional para la adjudicación final.


### Separación entre gasto Azure e inferencia · aclaración del usuario

El umbral de **50 USD** debe excluir los precios estimados de inferencia de todos los modelos. La implementación ya cumple esa frontera: `comprobar_presupuesto()` solo consulta `PreTaxCost` de Azure Cost Management para el grupo OR27; no lee métricas de modelos ni `costo_conocido`.

Los importes de inferencia quedan únicamente como histórico y trazabilidad:

- Por tarea, `events.cost` y `captures.cost` están asociados a `task_id` en la base local (`app/estado.py`). La API de detalle devuelve los eventos de esa tarea.
- Por ejecución de evaluación, cada turno guarda `modelos`, `llamadas`, `costo_conocido` y `costo_desconocido` en su `resultado.json` (`evaluacion/ejecutar.py:135`). Los perfiles que no devuelven importe quedan como coste desconocido.

Estos datos no intervienen en el umbral ni en la pausa de ACI. Se actualizó `AZURE.md` para fijar esta distinción; no fue necesario cambiar código ni repetir pruebas.


### Recuperación de C5, error final de N4 y adjudicación de N3

- **C5:** recuperación completada con 4/4 oráculos, continuidad y aprobación interna. Su carril terminó después con código de salida 1 solo porque N4 no quedó funcional.
- **N4:** segundo intento de recuperación también `error_entrega` en el turno 4. Los eventos 2153, 2159, 2164, 2342 y 2344 muestran respuestas que superan el máximo de 120 000 caracteres; el evento 2340 agotó el plazo. No hay captura válida reutilizable para ese paso y no se justifica otro intento ciego. Se conserva `no_ejecutado` como resultado de esta pasada, sin cambiar prompts ni criterios.
- **N3:** adjudicación local sin inferencia. El oráculo `N3.py:27` exige IDs `['a','b']`, pero `evaluacion/casos.json:124` no impone un orden a `listar`. La entrega ordena pendientes antes que completadas y devuelve `['b','a']`; el filtro combinado devuelve correctamente `['b']` y las etiquetas están normalizadas. La ejecución directa sobre el artefacto real confirmó esos valores. El desacuerdo es una expectativa de orden no contractual del oráculo, no un fallo funcional demostrado del filtro. Se conserva la métrica original y esta adjudicación separada; cualquier corrección del oráculo requerirá una pasada posterior.


### N5 · reanudación tras una limitación temporal de Cost Management

La primera ejecución nueva de N5 (`evaluacion/resultados/20261217-153723-9356de`) conservó dos turnos: el turno 1 falló porque la entrega restringía `Factura.id` a entero o `None`, mientras el contrato admite texto; el turno 2 quedó con revisión incierta y oráculo `no_verificado` por una respuesta **429 Too Many Requests** de Cost Management. No fue una pausa por alcanzar los 50 USD. Se programó una espera de 60 segundos, una nueva comprobación de gasto y la reanudación del mismo caso como `bash-yir6meda`, reutilizando capturas y sin repetir inferencia confirmada. El servidor sigue siendo `bash-w3ughj3r`. La consolidación debe esperar a que N5 tenga cuatro registros de turno.


### N5 · bloqueo temporal de escritura en el turno 3

La reanudación tras el 429 avanzó hasta el turno 3 y falló al publicar el estado: `PermissionError [WinError 5]` en `os.replace(..., plan.json)` (`app/estado.py`, función `guardar`). No fue falta de espacio: quedaban unos 15,5 GB libres. Una escritura y reemplazo de comprobación en la misma carpeta funcionó después, y se eliminó ese archivo temporal de comprobación. Se inició `bash-tyhutxq1` para reanudar N5 con las capturas existentes y los mismos criterios; todavía se espera el cuarto registro de turno antes de consolidar.


### Corrección del arnés al reanudar un dictamen previo

La siguiente reanudación de N5 reveló `UnboundLocalError: independiente` en `motor.ejecutar`: cuando ya existe el dictamen de la ronda se omite una nueva verificación y la variable no estaba inicializada. Se inicializa a `None` antes de esa rama, manteniendo la ejecución de verificación cuando falta dictamen. Nueva regresión `test_reanudar_incierto_ya_revisado_no_requiere_otra_verificacion`, que comprueba una reanudación incierta sin repetir la verificación independiente.

Compuerta completa: **118 pruebas superadas** —app 11, v3 13, v4 11, audio 3, memoria 12, arnés 22, Azure 27, adaptador 6 y banco 13—, inventario 17 interfaces/139 entradas y sintaxis JavaScript. El cambio corrige solo la recuperación del arnés; no altera modelos ni criterios. Servidor anterior detenido. Nuevo servidor `bash-m5d3kha2`; reanudación de N5 `bash-mvpwcnim`.


### Cost Management · reintentos 429 resilientes

Otra reanudación de N5 terminó antes de inferencia por un nuevo 429 de Cost Management. El control de gasto conserva la pausa preventiva, pero ahora `_arm` respeta `Retry-After` y `coste_mensual` realiza hasta seis intentos en lugar de tres. Nueva regresión para una recuperación tras 17 segundos y para el agotamiento de seis intentos; pasan 28 pruebas Azure y 6 del adaptador. La consulta real posterior devolvió 0,596096279511386 USD con presupuesto 50 USD. Servidor actual `bash-ubslc3cc`; nueva reanudación de N5 `bash-g2ds7rd9`. Total de regresiones locales acumuladas: **119**.


### Revisión de veredictos antes del consolidado

La selección vigente de los 15 casos fue comprobada antes de escribir el consolidado: corresponde a las dos ejecuciones de la batería y a la nueva de N5, sin mezclar pilotos anteriores. Balance provisional: **11/15 funcionales, 15/15 continuidades, 3/15 aprobaciones completas y 51/60 turnos superados**, con 46,26636744 USD conocidos de inferencia registrada como histórico, nunca como gasto Azure.

La aprobación interna exige que los cuatro turnos estén aprobados, no solo el último. C1, C2, C4 y N1 terminan con estado final aprobado aunque su métrica completa queda negativa por objeciones anteriores. A3 conserva duplicación documental y N2 un comando de descubrimiento de pruebas cuyo fallo se confirmó localmente con `ImportError: Start directory is not importable`; C3 conserva falta de evidencia independiente. Estos desacuerdos no se clasifican indiscriminadamente como falsos rechazos.

N3 es un artefacto de orden del oráculo ya adjudicado. N5 presenta dos defectos reales: restricción de IDs a enteros en el turno 1 y exigencia de que el directorio base de exportación ya exista en los turnos 3–4, pese al requisito de crear subcarpetas internas. A4 sigue sin oráculo en su cierre por el límite contradictorio del planificador; N4 por respuestas que exceden 120 000 caracteres o agotan el plazo. N5/2 quedó pendiente solo por el 429 de Cost Management y se está reevaluando sin inferencia como `bash-zb7vo6aq` tras una pausa de cinco minutos. El servidor está detenido porque ya no hace falta generación.


### Cost Management · encabezado específico de espera

El 429 persistente devolvía `x-ms-ratelimit-microsoft-costmanagement-clienttype-retry-after: 29` y `x-ms-ratelimit-remaining-microsoft-costmanagement-clienttype-requests: DefaultQuota:0`; el encabezado estándar `Retry-After` no estaba presente. Se añadió compatibilidad con ese encabezado real y una regresión. Las 28 pruebas Azure y 6 del adaptador pasan. Una consulta directa posterior devolvió HTTP 200, y se lanzó `bash-0ksiazs9` para reevaluar N5 sin inferencia. No se relajó el umbral de 50 USD ni se usó una lectura de presupuesto obsoleta como sustituto.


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


## Conversación guardada · arquitectura OR27 y agentes paralelos en Azure · 18 de diciembre de 2026

El usuario pidió conservar esta interacción para retomarla después. **Estado: conversación y propuesta arquitectónica; no se implementó ni aprovisionó infraestructura nueva, no se consumió inferencia y no se generaron cargos de Azure.**

### Entregable creado en esta sesión

Se creó `arquitectura_or27.html`, un documento autocontenido con la arquitectura completa de OR27 v4: panorama, flujos, modos, selector de modelos, memoria híbrida, ejecución Docker/WASI/Azure, persistencia, seguridad, API, módulos, evaluación y despliegue. Incluye navegación, filtro de módulos, desplegables, diseño móvil e impresión a PDF. Se validó la estructura HTML, las referencias internas y JavaScript, y se comprobó el renderizado real en Edge a 1440 × 1100 y 390 × 844, incluidas las interacciones y la ausencia de desbordamiento horizontal. Las capturas temporales de validación se eliminaron.

Para abrir la aplicación OR27, el puerto 8765 estaba ocupado por `python -m http.server 8765 --bind 127.0.0.1` (PID observado 24284), que se dejó intacto. OR27 se inició en `http://127.0.0.1:8766/#nueva` como tarea `bash-9tzd8f4m` (PID observado 27176). Al retomar, comprobar los procesos y puertos actuales en lugar de asumir que esos identificadores siguen vigentes.

### Tema para retomar: grupo de diez agentes de IA ejecutando tareas en paralelo

Ejemplo planteado: recibir un texto, resumirlo dentro de un agente en contenedor y devolver el resultado, con diez agentes idénticos listos para procesar tareas simultáneamente.

**Recomendación inicial:** Azure Container Apps + Azure Service Bus + API HTTPS/FastAPI + endpoint administrado de inferencia + Blob Storage para documentos + Cosmos DB o Azure SQL para estados y resultados + Application Insights/OpenTelemetry. Considerar AKS cuando se necesite control avanzado de Kubernetes, GPU, planificación personalizada, afinidad de nodos o políticas de red específicas.

El agente es una aplicación empaquetada en una imagen de contenedor. En Kubernetes se despliega como un `Deployment` con diez `Pods` idénticos; en Container Apps se utiliza una aplicación de larga duración con diez réplicas. Cada trabajador consume la misma cola mediante el patrón de consumidores competidores, sin asignar tareas manualmente a Pods concretos.

Flujo propuesto:

1. El cliente envía `POST /api/v1/resumenes`.
2. La API valida, crea `taskId`, guarda el estado `queued` y publica el trabajo en Service Bus. Los documentos grandes van a Blob Storage; el mensaje transporta su referencia, no todo el contenido.
3. La API responde inmediatamente `202 Accepted` con `taskId` y `statusUrl`.
4. Un agente disponible recibe el mensaje, marca `running`, obtiene el texto, llama al modelo, valida el resumen, guarda el resultado y marca `completed`.
5. El mensaje se confirma en Service Bus únicamente después de persistir el resultado.
6. El cliente consulta `GET /api/v1/resumenes/{taskId}`. Como extensiones, Azure SignalR/WebSocket o webhook pueden avisar cuando termine.

Comunicación recomendada por responsabilidad:

- HTTPS REST para crear solicitudes, consultar estado y recuperar resultados.
- Service Bus para distribución, espera, reintentos y desacoplamiento entre API y agentes.
- SignalR/WebSocket o webhook para notificaciones de finalización.
- Event Grid para eventos de integración y Event Hubs para telemetría de alto volumen; no sustituyen la cola de trabajo propuesta.

Para respuestas de pocos segundos también es viable llamar directamente por HTTP a un Service/Ingress que reparta solicitudes entre los diez Pods. Para documentos grandes, tiempos variables o ráfagas, la cola ofrece mejor contrapresión y recuperación.

### Escalado y alternativas evaluadas

- Capacidad fija: mínimo 10 y máximo 10 réplicas.
- Capacidad elástica: mínimo 10 y máximo N, con KEDA escalando por mensajes pendientes en Service Bus.
- Para aproximar diez tareas simultáneas: una tarea activa por Pod, `prefetch` limitado y estado fuera del Pod.
- Diez réplicas permanentes reducen la latencia de arranque, pero mantienen costo durante inactividad; se puede reducir el mínimo si el arranque es aceptable.
- Container Apps: recomendación inicial por menor operación; admite mínimos/máximos y escalado KEDA por Service Bus.
- AKS: misma arquitectura con dos `Deployments` —API y trabajadores— y KEDA; mayor control y mayor carga operativa.
- Azure Functions: alternativa para procesamiento ligero activado por Service Bus, con menor control sobre el ciclo de vida del trabajador.
- Azure Container Instances: útil para ejecuciones aisladas/ocasionales; requiere más coordinación para diez consumidores permanentes.
- Azure Batch: apropiado para grandes lotes sin interacción inmediata.

### Controles que debe incluir una implementación posterior

- Idempotencia por `taskId`: Service Bus entrega al menos una vez y una tarea puede repetirse.
- Renovación del bloqueo PeekLock durante el trabajo y confirmación solo tras guardar el resultado.
- Reintentos acotados y cola de mensajes fallidos.
- Managed Identity para Service Bus, almacenamiento e inferencia; Microsoft Entra ID/API Management para clientes.
- Trazabilidad con `taskId`/`correlationId`, límites de tiempo, cancelación y cuotas por cliente.
- Escalado y límites del endpoint de inferencia: diez Pods no producen diez resúmenes paralelos si la cuota del modelo es menor.
- Para documentos extensos, evaluar fragmentación, resúmenes parciales en paralelo y consolidación final.

### Decisiones pendientes al retomar

1. Si el modelo se ejecutará dentro de cada Pod o detrás de un endpoint administrado independiente.
2. Latencia máxima aceptable y si se permitirá escalar a cero o se mantendrán diez réplicas calientes.
3. Tamaño medio/máximo de los documentos y volumen de tareas por minuto.
4. Capacidad fija de diez o elasticidad por profundidad de cola.
5. Consulta por sondeo inicial o notificación push desde la primera versión.
6. Tras esas decisiones, preparar el diseño detallado, estimación de costos, contratos API/mensajes y, solo si el usuario lo solicita, IaC e implementación.

Fuentes oficiales consultadas durante la conversación:

- Escalado en Azure Container Apps: https://learn.microsoft.com/en-us/azure/container-apps/scale-app
- KEDA en AKS: https://learn.microsoft.com/en-us/azure/aks/keda-about
- Patrón de consumidores competidores: https://learn.microsoft.com/en-us/azure/architecture/patterns/competing-consumers

Para continuar, basta con pedir: **«Retoma la arquitectura de diez agentes paralelos en Azure guardada en RECORDATORIO_SESION.md»**.


## Investigación conservada · builds, pruebas y artefactos en Azure · 18 de diciembre de 2026

El usuario pidió guardar la investigación sobre cómo la industria compila, prueba y entrega aplicaciones en contenedores, su aplicación a OR27 y las opiniones independientes de Codex y Claude. La fuente completa está en `datos/investigacion-build-test-azure-2026-12-18.md`; incluye el estado comprobado del intermediario actual, conceptos y estándares, comparación de opiniones, roadmap propuesto y fuentes oficiales.

La investigación quedó indexada en `datos/memoria.sqlite` bajo el proyecto `or27-investigacion`, tarea `20261218-build-test-azure`, con 18 fragmentos vigentes y snapshot SHA-256 `624ffd33072d8bcedb7fe834cecbd4733111927de1dda117c481a4a1cde17cb3`. Se verificó la recuperación FTS5 con consultas sobre builds herméticos, artefactos OCI, Agent Sandbox, opiniones y el MVP Flask/pytest. Los embeddings quedaron diferidos por memoria RAM disponible. Las recomendaciones quedan registradas como propuesta; no se implementó la arquitectura nueva.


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


## Migración 100 % Google Cloud + Google AI Ultra 20x, Sandbox Full-Stack e Iteración 6 Enterprise GenAI · 21 de diciembre de 2026

> **Memoria viva principal de diseño y decisiones:** a partir de esta sesión, todas las decisiones arquitectónicas (`ADR-001` a `ADR-014`), diagramas, *trade-offs*, límites de capacidades, ideas futuras y bitácora de conversaciones se mantienen consolidadas en **[MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md)**.

### Resumen ejecutivo de lo entregado y verificado el 21 de diciembre de 2026

1. **Pivote completo a Google Cloud (`or27-lab-2026`, `us-central1`) + Google AI Ultra 20x + 30 TB (`eba616e` → `acb9fe7`):**
   - Persistencia 100 % Cloud SQL PostgreSQL 16 + `pgvector` (768d `gemini-embedding-001`) vía Cloud SQL Python Connector con IAM Auth, artefactos en GCS (`gs://or27-artefactos-14036266998`) y exportación a Google Drive 30 TB.
   - Ejecución aislada en 3 carriles sin Docker local: Vertex AI Code Execution Sandbox, Cloud Run Jobs políglota (`or27-polyglot-runner`, `UID 65534`, 0 IAM, Signed URLs V4) y Google Colab MCP (GPUs NVIDIA `T4`/`L4`/`A100`/TPU), con 23 perfiles activos en dos familias independientes (**Gemini 4** y **Claude 5.5**).
   - UI moderna con componedor universal *drag & drop* en streaming, bus tipado `OR27Event` + SSE `Last-Event-ID`, token anti-CSRF, bucle autónomo acotado por presupuesto, consenso por entropía `H` y trazas OpenTelemetry GenAI.
2. **Edición multimodal de fotos de referencia (`2f27f4e`):**
   - Enrutamiento visual inteligente hacia `gemini-2.5-flash-image` en Vertex AI cuando el usuario adjunta imágenes con intención creativa/edición, validado por `gemini-3.1-pro-preview` comparando foto original y resultado.
3. **Sandbox Interactivo Privado Web, Full-Stack y API REST en Cloud Run Services (`a690ff3`):**
   - Despliegue a 1 clic en `or27-prev-*` (`--no-allow-unauthenticated`, `scale-to-zero`, `UID 65534`), proxy local OIDC `/preview/{id}/` con `X-Serverless-Authorization` (preservando JWT/cookies propios de la app), Consola Interactiva `/_or27_console`, Swagger `/docs` y persistencia automática de SQLite en GCS al recibir `SIGTERM`.
4. **Iteración 6 · Capacidades Enterprise GenAI para AI Solutions Architect (`9dae065` → `14a362f`):**
   - **Paso 0:** reparación multiplataforma Windows/Linux del workflow de GitHub Actions CI.
   - **Pasos 1 y 2:** entrega y aprobación de [INVESTIGACION_ENTERPRISE_GENAI.md](INVESTIGACION_ENTERPRISE_GENAI.md) y [PLAN_ITERACION_6.md](docs/planes_historicos/PLAN_ITERACION_6.md).
   - **Paso 3 (12 capacidades + aprovisionamiento vivo en capa gratuita ~\$0/mes):**
     - **FinOps for AI (FOCUS 1.1):** catálogo externo [precios_modelos.json](inventario/precios_modelos.json) (0 tarifas fijas en código), telemetría exacta de tokens en tiempo real, `cost_ledger` *append-only*, evento SSE `COST_UPDATED`, modo predeterminado **`simulacion_paralela`** (jamás frena ni degrada cuotas Google AI Ultra 20x) + modo *opt-in* **`aplicacion_activa`** (degrada al 80 % conservando familia independiente del revisor y corta al 100 %), dataset vivo `or27-lab-2026.or27_finops` (`v_focus_1_1`) en BigQuery y vista `#finops` en la UI con exportación Showback CSV/JSON FOCUS.
     - **Gobierno de Credenciales y API Keys a escala:** secreto `or27-vk-hmac-pepper` en Google Cloud Secret Manager (caché TTL 15 min + rotación), broker multi-tenant de Virtual API Keys (`or27_vk_*`, solo `HMAC-SHA256`, rotación dual sin caída, `allowed_models`, cuotas RPM/TPM), inspector `apikeys.googleapis.com`, 4 Service Accounts segregadas (`or27-sa-orchestrator`, `or27-sa-ai-caller`, `or27-sa-sandbox-admin`, `or27-runner-exec` 0 IAM) con *impersonation* efímera verificada en vivo y correlación con Cloud Audit Logs.
     - **Resiliencia, Seguridad LLM y SRE/Compliance:** rate limiting RPM/TPM (`HTTP 429` + `Retry-After`), *Exponential Backoff + Full Jitter*, *Circuit Breakers* compartidos (`CLOSED → OPEN → HALF_OPEN`), escudo `nonce` anti-*prompt injection* indirecta (+ adaptador Model Armor), redacción PII bidireccional L1 (Luhn, CURP, RFC, SSN, JWT, API keys) + Cloud DLP L2 con tope mensual de bytes, matriz RBAC por agente, exportación Cloud Trace/Monitoring, SLOs + *Burn Rate*, registro SemVer [prompts.json](inventario/prompts.json) + `evaluacion.eval_gate` en CI, cadena criptográfica SHA-256 en `event_log`, residencia regional `us-central1`, ciclo de vida GCS (`staging/` 1d, `previews/` 7d), pausa HITL durable `esperando_aprobacion` y referencia declarativa VPC-SC ([vpc_sc_referencia.yaml](infra/vpc_sc_referencia.yaml)).
   - **Estado de validación al cierre:** **24/24 suites offline + Eval Gate LLMOps + Caos MAST + UI** superadas localmente y en **GitHub Actions CI (`run 50911178596` 100 % en verde)**.

Para retomar en cualquier sesión futura basta con consultar **[MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md)** y ejecutar `.\iniciar_or27_cloud.ps1`.

### Discovery de Suscripción Claude Max (`max_5x` · Claude Code `2.1.354`) y Propuesta de Integración · 21 de diciembre de 2026 (Noche)

- Se inventariaron en vivo todos los recursos accesibles desde **Claude Code `2.1.354`** bajo la suscripción **Claude Max (`planTier: "max_5x"`)**: modelos `claude-opus-5-6`, `claude-sonnet-5-6`, `claude-fable-5-2` (exclusivo Max/Ultra) y `claude-haiku-5-5` (todos con `1M` contexto, `128k` salida y caché efímera de `1 h`), auditoría cloud `claude ultrareview --json`, sesiones `--cloud`/`--bg`/`--worktree`, los 4 conectores remotos `claude.ai` conectados (`Claude Docs`, `Google Calendar`, `Google Drive`, `Gmail`), plugins oficiales (`context7`, `superpowers`, `figma`, `frontend-design`), la suite local de 8 MCPs científicos y los **\$100 USD/mes en créditos de Claude Developer Platform (API)**.
- El inventario completo y la propuesta arquitectónica de aprovechamiento dual (**Google AI Ultra 20x + Claude Max 5x**) quedaron guardados en **[MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md)** (Secciones 2, 5 y 6), a la espera de aprobación del usuario antes de modificar `app/proveedores.py` o `inventario/`.


## Iteración 7 Completada · Federación de 10 Familias Frontera sobre 9 Suscripciones (OR27 v4.4) · 22 de diciembre de 2026

- **Inventario y auditoría anti-colisión (`ADR-015`):** tras inventariar en vivo las 9 suscripciones activas (**Google AI Ultra 20x**, **Claude Max `max_5x`**, **ChatGPT Pro \$200**, **Kimi Allegro \$99**, **QwenCloud AI Token Plan**, **Z.ai GLM Coding Plan**, **MiniMax M Plan `Explore` \$55**, **xAI Grok Build** y **Mistral Vibe**) más **\$400 USD/mes en créditos cloud/API**, se blindaron en **[PLAN_ITERACION_7.md](docs/planes_historicos/PLAN_ITERACION_7.md)** y **[MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md)** las reglas de precedencia, enfriamiento por `suscripcion_id` y no-colisión antes de escribir código.
- **Implementación completa de las 12 capacidades (`5cd7466` → `07de4dd`):**
  1. **Etapa `7.1` (`5cd7466`, `3940e63`):** SemVer `>=` en los 9 CLIs (`agy`, `claude`, `codex`, `kimi`, `qwen`, `opencode`, `mmx`, `grok`, `vibe`), protocolo `kimi acp` JSON-RPC por `stdin`, corrección `rc=55` en Qwen `4 Max` (`structured_output`), aislamiento `GROK_CLAUDE_*_ENABLED=0` (`1.34 s` API), listas blancas planas en OpenCode, telemetría `export.json` en Mistral Vibe, repositorio unificado `.agents/skills/`, carriles `estudio_multimedia_h3` (`MiniMax-H3` + FFmpeg + `G2-Media`) y `web_3d_interactiva` (`Kimi K3.1`), triple redundancia `Asia/Global ↔ EE. UU. ↔ Europa` y catálogo FinOps `v2026.12.2` (`desembolso_neto_usd = 0.0` en las 9 suscripciones planas + `mmx quota show`).
  2. **Etapa `7.2` (`ad85f85`):** compuertas deterministas `G2-Sec` (SAST Python AST + JS/HTML XSS + OpenAPI 42Crunch + `semgrep` opcional), `G2-UI` (anti-SSRF `127.0.0.1:8765/preview/{id}/` + DOM + `<canvas>`/WebGL 3D) y `G2+ Quadruple Code Review` (`Claude + Codex + Qwen + Grok` con redacción PII L1 y `quorum >= 2/4`).
  3. **Etapa `7.3` (`b2d9a01`):** perfiles MCP efímeros Zero-Bloat (`P0/P1/P3`) en los 7 CLIs de código, cascada documental `markitdown → Mistral OCR 4.1 (tope 1,000 págs/mes) → Anthropic Citations`, manifiesto `infra/mcp_toolbox_or27_readonly.yaml` (`SELECT`-only IAM, `<= 50 MiB` BQ) y UI actualizada (`#nueva` y `#finops`) para las 10 familias y 9 suscripciones.
  4. **Etapa `7.4` (`07de4dd`):** perfil ejecutivo *opt-in* `P2` con pausa HITL durable `esperando_aprobacion`, emisión de llave virtual `or27_vk_*` de privilegio mínimo para `Kimi Claw` (0 credenciales GCP), puentes HTTPS `Anthropic Citations` (`\$95/mes` cap) y `OpenAI Responses` (`\$190/mes` cap + borrado `DELETE /v1/files/{id}` en `finally:` + bloqueo `Vector Stores > 1 GiB`) y motor nocturno Batch al `-50 %` (`evaluacion/batch_federacion.py`).
- **Estado actual del sistema (v4.4):** **25/25 suites offline en verde** (`python -X utf8 -B -m app.ejecutar_pruebas`), `evaluacion.eval_gate`, `evaluacion.confiabilidad_mast` y `node --check app/ui.js` en verde; modo FinOps predeterminado `simulacion_paralela`; **0 secretos y 0 PII** en el repositorio. Para iniciar OR27: `.\iniciar_or27_cloud.ps1`.


## Integración Integral Costo-\$0 de Kaggle Zero-Trust (`ADR-016` · OR27 v4.5) · 23 de diciembre de 2026

- **Gobierno Zero-Trust y frontera `NO-LINK` (`app/kaggle_integracion.py`, `app/seguridad_llm.py`, `app/compuertas.py`, `app/seguridad_azure.py`):** custodia local cifrada con DPAPI (`%LOCALAPPDATA%\OR27\seguridad\kaggle-token.dpapi`, proyección efímera UTF-8 sin BOM, 0 versiones consumidas en GCP Secret Manager), redacción automática de `KGAT_*` en DLP L1/`G0`, purga de `KAGGLE_*` en `entorno_modelo()`, prohibición `NO-LINK` de cuentas OAuth vinculadas de Google Cloud / GitHub privado en Notebooks, `is_private=True` obligatorio y bloqueo automático hacia GCP Enterprise (`or27-lab-2026`) cuando `G0`/DLP L1 detectan PII o `strict_region_residency`.
- **4 capacidades gratuitas activadas en OR27 v4.5 (elevando la bolsa de créditos mensuales a \$500 USD/mes):**
  1. **Kaggle Official Remote MCP (`https://www.kaggle.com/mcp`)** como 5ta intención especialista (`ciencia_datos_y_datasets`) en Perfil `P1` (`app/perfiles_mcp.py`, solo lectura + escudo `nonce`).
  2. **Carriles Batch Headless `kaggle_gpu` (`2× NVIDIA T4 = 32 GB VRAM`, `30 h/sem`) y `kaggle_tpu` (`TPU v5e-8`, `20 h/sem`) + `429.5 GB` Privados (`214.75 GB` Datasets + `214.75 GB` Models)** en `app/gcp_ejecucion.py` y `#nueva`.
  3. **Ingesta Gobernada de Datasets Reales → GCS `staging/` (`POST /api/kaggle/datasets/staging`)** con validación anti-*zip-bomb*, SHA-256 y entrega de **Signed URLs V4 de solo lectura** a `or27-polyglot-runner`.
  4. **Puente `Kaggle Benchmarks` (`evaluacion/kaggle_benchmarks_bridge.py` + `.agents/skills/or27-kaggle-benchmarks/SKILL.md`)** para aprovechar los **\$100/mes (\$10/día)** de `Kaggle AI Models` (`MODEL_PROXY`) exclusivamente bajo *Fair Use* en evaluación (`@kbench.task`, guardas `\$9.50/día` y `\$95/mes` en `inventario/precios_modelos.json` `v2026.12.3`).
- **Estado actual del sistema (v4.5):** **26/26 suites offline en verde** (incluida `app.verificar_kaggle`), `evaluacion.eval_gate`, `evaluacion.confiabilidad_mast` y `node --check app/ui.js` en verde; **0 secretos y 0 PII** en todo el repositorio.


## Fase 1 Completada · Proveedores Costo-\$0 y Cero-Cuenta (`ADR-017` · OR27 v4.6) · 23 de diciembre de 2026

- **Acuerdo de hoja de ruta en 3 Fases con el usuario:** (1) **Fase 1 (completada):** integrar todo lo `\$0` que no requiere crear cuenta; (2) **Fase 2 (siguiente, uno a uno):** proveedores `\$0` con cuenta gratuita creada por el usuario (`Modal`, `Neon`, `Upstash` sin tarjeta, `Deepgram`, `Wolfram|Alpha`, `FRED + Tiingo/Alpaca`, `Groq/Cerebras`, `Tavily + Cohere`, `NVIDIA NIM`, `E2B`); (3) **Fase 3 (posterior, uno a uno):** micro-suscripciones pagadas `\$4–\$20/mes` recomendadas en `INVESTIGACION_PROVEEDORES_ECOSISTEMA_OR27.md`.
- **Integraciones activadas en OR27 v4.6 (`$0.00/mes`, 0 llaves):**
  1. **Auditoría SCA Multi-Ecosistema Google `OSV.dev` (`app/osv_sca.py`):** integrada en la compuerta `G2-Sec` (`app/verificacion_seguridad_codigo.py`), endpoint `POST /api/seguridad/sca` y servidor MCP `stdio` `or27-osv-sca` (`P1`/`P3`), auditando CVEs reales con cálculo oficial CVSS v3.1 sobre `PyPI`, `npm`, `Go` y `crates.io` (con degradación limpia offline).
  2. **Suite Financiera, Macro y Cambiaria Institucional (`app/finanzas_publicas.py` + `.agents/skills/or27-public-finance/SKILL.md`):** conectada al perfil `P1` vía MCP `stdio` `or27-public-finance` y endpoints `/api/finanzas/*` para **U.S. SEC EDGAR** (XBRL `10-K`/`10-Q`/`20-F` y `submissions` con `User-Agent` institucional y `<= 8 req/s`), **World Bank Open Data v2**, **U.S. Treasury Fiscal Data** y **BCE Reference FX** (`api.frankfurter.dev`), bajo lista blanca anti-SSRF y escudo `nonce`.
- **Estado actual del sistema (v4.6):** **27/27 suites offline en verde** (incluida `app.verificar_fase1_cero_cuenta`), catálogo FinOps `v2026.12.4`, `evaluacion.eval_gate`, `evaluacion.confiabilidad_mast` y `node --check app/ui.js` en verde; **0 secretos y 0 PII**.


## Fase `2.1` Completada · Modal Serverless GPU `<3 s` (`ADR-018` · OR27 v4.7) · 23 de diciembre de 2026

- **Custodia DPAPI y blindaje Zero-Trust (`app/modal_integracion.py`, `app/seguridad_llm.py`, `app/compuertas.py`, `app/verificacion_seguridad_codigo.py`, `app/seguridad_azure.py`):** credencial `or27-modal-token` sellada en `%LOCALAPPDATA%\OR27\seguridad\modal-token.dpapi` (huella `704f2a4eccfc`, 0 archivos en claro, 0 secretos y 0 PII en Git/logs), redacción de `ak-*`/`as-*` en DLP L1/`G0`/`G2-Sec`, purga de `MODAL_*` en `entorno_modelo()` y ejecución microVM aislada con `block_network=True`, `MODAL_IMAGE_BUILDER_VERSION=2025.06` y destrucción `sb.terminate()` garantizada.
- **Carril `modal_gpu` y FinOps `v2026.12.5` (\$530 USD/mes en créditos gratuitos):** soporte al segundo para `T4`, `L4`, `A10G`, `L40S`, `A100-40GB/80GB`, `H100`, `H200` y `B200` con guarda dura preventiva local en **\$28.00 / \$30.00 USD/mes** (`desembolso_neto_usd = 0.0`), bloqueo de recargos por fijado regional y verificación real en vivo sobre **`NVIDIA Tesla T4`** (`3.09 s`, `\$0.0006` crédito, `\$0.00` neto).
- **Estado actual del sistema (v4.7):** **28/28 suites offline en verde** (incluida `app.verificar_modal`), `evaluacion.eval_gate`, `evaluacion.confiabilidad_mast` y `node --check app/ui.js` en verde. Siguiente paso de Fase 2: **`2.2` Neon Serverless Postgres**.


## Fase `2.2` Completada · Neon Serverless PostgreSQL 18 (`ADR-019` · OR27 v4.8) · 24 de diciembre de 2026

- **Onboarding oficial y custodia DPAPI (`app/neon_integracion.py`):** `neon@9.23.0` autenticado por OAuth en navegador (`--agent antigravity`), servidor MCP `https://mcp.neon.tech/mcp` activo, 8 skills oficiales de Neon instalados en `~/.agents/skills/` y credencial sellada en `%LOCALAPPDATA%\OR27\seguridad\neon-token.dpapi` (huella `4faa1e5e3e4b`, 5 servicios activos: `postgres`, `neon_auth`, `neon_functions`, `object_storage_s3`, `neon_realtime`; 0 llaves o DSNs en Git/logs).
- **PostgreSQL 18 aislado por aplicación Full-Stack (`app/gcp_preview.py`, `app/server.py`, `.agents/skills/or27-neon-postgres/SKILL.md`):** creación automática en **`339.5 ms`** (verificada en vivo) de ramas Copy-on-Write (`init_source="schema-only"`, `expires_at` 24 h, *scale-to-zero* nativo, guardas `85/100 CU-h` y `8/10` ramas) inyectadas como `DATABASE_URL` en el Sandbox privado de Cloud Run y eliminadas al apagar el preview.
- **Estado actual del sistema (v4.8):** **29/29 suites offline en verde** (incluida `app.verificar_neon`), catálogo FinOps `v2026.12.6`, `evaluacion.eval_gate`, `evaluacion.confiabilidad_mast` y `node --check app/ui.js` en verde. Siguiente paso de Fase 2: **`2.3` Upstash Redis + QStash** *(recordatorio crítico: SIN registrar tarjeta)*.


## Fase `2.3` Completada · Upstash Serverless Redis HTTPS + QStash + MCP (`ADR-020` · OR27 v4.9) · 24 de diciembre de 2026

- **Onboarding oficial y custodia DPAPI (`app/upstash_integracion.py`):** 15 skills oficiales de `upstash/skills` instalados en `~/.agents/skills/`, servidor remoto `https://mcp.upstash.com/mcp` configurado en Antigravity (conservando `Neon` y verificado en vivo con `redis_list_databases`), base Redis Free `or27-redis` (`plan="free"`, TLS, sin tarjeta) + `QStash` aprovisionados por API v2 y sellados en `%LOCALAPPDATA%\OR27\seguridad\upstash-token.dpapi` (0 secretos y 0 PII en Git/logs).
- **Integración Full-Stack en Cloud Run Preview (`app/gcp_preview.py`, `app/server.py`, `.agents/skills/or27-upstash-serverless/SKILL.md`):** inyección automática de `UPSTASH_REDIS_REST_URL`, `UPSTASH_REDIS_REST_TOKEN`, `UPSTASH_REDIS_NAMESPACE=or27:app:{slug}:` y `QSTASH_TOKEN` con limpieza `SCAN + DEL` al apagar el Sandbox, guardas `450k/500k` comandos/mes y `900/1,000` mensajes/día y bloqueo anti-SSRF en webhooks QStash.
- **Estado actual del sistema (v4.9):** **30/30 suites offline en verde** (incluida `app.verificar_upstash`), catálogo FinOps `v2026.12.7`, `evaluacion.eval_gate`, `evaluacion.confiabilidad_mast` y `node --check app/ui.js` en verde. Siguiente paso de Fase 2: **`2.4` Deepgram (\$200 USD gratis sin caducidad ni tarjeta)**.


## Fase `2.4` Completada · Deepgram `Nova-3` STT Masivo + `Aura-2` TTS (`ADR-021` · OR27 v5.0) · 24 de diciembre de 2026

- **Custodia DPAPI y bolsa gratuita de \$200 USD sin caducidad (`app/deepgram_integracion.py`, `app/finops.py`):** llave `or27-deepgram-apikey` verificada en vivo contra `api.deepgram.com/v1/projects/{id}/balances` (**`200.0 USD`** disponibles) y sellada en `%LOCALAPPDATA%\OR27\seguridad\deepgram-token.dpapi` (huella `255e3afb13a2`, 0 secretos en Git/logs), protegida por un tope preventivo duro acumulado histórico en **\$190.00 / \$200.00 USD** (`desembolso_neto_usd = 0.0`, sin tarjeta) en `inventario/precios_modelos.json` `v2026.12.8`.
- **Audio masivo (`hasta 250 MiB / 4 h`), diarización multi-hablante y síntesis `<300 ms` (`app/audio.py`, `app/especiales.py`, `app/server.py`, `.agents/skills/or27-deepgram-audio/SKILL.md`):** medición DSP por streaming (`<2 MiB` RAM), transcodificación efímera `Opus/OGG` 32 kbps mono para subidas rápidas `>25 MiB`, transcripción diarizada `Nova-3` con escudo `nonce`, síntesis de voz `Aura-2` en español/inglés validada por `G2-Media` (`/api/deepgram/estado`, `/api/deepgram/transcribir`, `/api/deepgram/tts`) y confinamiento automático a cómputo local o GCP `us-central1` cuando `G0`/DLP L1 detectan PII.
- **Estado actual del sistema (v5.0):** **31/31 suites offline en verde** (incluida `app.verificar_deepgram`), catálogo FinOps `v2026.12.8`, `evaluacion.eval_gate`, `evaluacion.confiabilidad_mast` y `node --check app/ui.js` en verde. Siguiente paso de Fase 2: **`2.5` Wolfram|Alpha LLM API (`2,000` llamadas/mes gratis para cómputo simbólico exacto)**.


## Fase `2.5` Completada · Wolfram|Alpha LLM API en `P1` y `G2-Math` (`ADR-022` · OR27 v5.1) · 24 de diciembre de 2026

- **Custodia DPAPI y guarda mensual `1,850 / 2,000` (`app/wolfram_integracion.py`, `app/finops.py`):** `AppID` `or27-wolfram-llm` sellado en `%LOCALAPPDATA%\OR27\seguridad\wolfram-token.dpapi` (huella `621685f825de`, 0 secretos en Git, `.env` o logs), contabilizado en `cost_ledger` a `\$0.00/mes` bajo tope preventivo mensual de `1,850` llamadas sobre las `2,000` gratuitas (`inventario/precios_modelos.json` `v2026.12.9`).
- **Oráculo simbólico en Perfil `P1` y verificador `G2-Math` (`app/perfiles_mcp.py`, `app/server.py`, `.agents/skills/or27-wolfram-oracle/SKILL.md`):** servidor MCP `stdio` JSON-RPC 2.0 `or27-wolfram-oracle` (`wolfram_symbolic_oracle` y `wolfram_verify_calculation`) montado en `claude`, `qwen`, `codex` y `opencode` con escudo `nonce` y bloqueo ante PII, más endpoints `/api/wolfram/estado`, `/api/wolfram/consultar` y `/api/wolfram/verificar` verificados en vivo contra `www.wolframalpha.com/api/v1/llm-api`.
- **Estado actual del sistema (v5.1):** **32/32 suites offline en verde** (incluida `app.verificar_wolfram`), catálogo FinOps `v2026.12.9`, `evaluacion.eval_gate`, `evaluacion.confiabilidad_mast` y `node --check app/ui.js` en verde. Siguiente paso de Fase 2: **`2.6` Groq Cloud + Cerebras Cloud (`Prompt Guard 2` `<35 ms` en `G0` + `1,000,000 tok/día` a `~2,000 tok/s`)**.


## Fase `2.6a` Completada · Groq Cloud LPU (`Prompt Guard 2` + `Whisper v3 Turbo`) (`ADR-023` · OR27 v5.2) · 24 de diciembre de 2026

- **Custodia DPAPI y 12 modelos LPU activos (`app/groq_integracion.py`, `app/finops.py`):** credencial `or27-groq-apikey` sellada en `%LOCALAPPDATA%\OR27\seguridad\groq-token.dpapi` (huella `2dd44db1e762`, 0 secretos `gsk_*` en Git/logs), operando en plan gratuito **\$0.00/mes sin tarjeta** con guardas diarias preventivas en `cost_ledger` (`12,500/14,400` req/día en `Prompt Guard 2`, `7/8` h/día en `Whisper` y `900/1,000` req/día en triaje LPU) en `inventario/precios_modelos.json` `v2026.12.91`.
- **Escudo neuronal anti-injection `<35 ms` y respaldo STT LPU (`app/seguridad_llm.py`, `app/audio.py`, `app/server.py`, `.agents/skills/or27-groq-lpu/SKILL.md`):** `escanear_inyeccion_con_prompt_guard_l2` combina regex L1 + `meta-llama/llama-prompt-guard-2-86m` por ventanas deslizantes con redacción previa de PII, `whisper-large-v3-turbo` respalda transcripciones `<= 25 MiB` a costo \$0, y endpoints `/api/groq/estado`, `/api/groq/prompt-guard`, `/api/groq/transcribir` y `/api/groq/triaje` quedan verificados en vivo.
- **Estado actual del sistema (v5.2):** **33/33 suites offline en verde** (incluida `app.verificar_groq`), catálogo FinOps `v2026.12.91`, `evaluacion.eval_gate`, `evaluacion.confiabilidad_mast` y `node --check app/ui.js` en verde. Siguiente paso de Fase 2: **`2.6b` Cerebras Cloud (`1,000,000` tokens/día gratis a `~2,000 tok/s`)**.


## Fase `2.6b` Completada · Cerebras Cloud Wafer-Scale `CS-3` y Par ASIC Dual (`ADR-024` · OR27 v5.3) · 24 de diciembre de 2026

- **Custodia DPAPI y bolsa gratuita Wafer-Scale (`app/cerebras_integracion.py`, `app/finops.py`):** llave `or27-cerebras-apikey` sellada en `%LOCALAPPDATA%\OR27\seguridad\cerebras-token.dpapi` (huella `c527279cd78f`, 0 secretos `csk-*` en Git/logs), 3 modelos CS-3 verificados en vivo (`gpt-oss-120b` a **`2,141.5 tok/s`**, `qwen-3.8-27b` a **`2,167.0 tok/s`**, `inkling-2-small`) a **\$0.00/mes sin tarjeta** con guarda preventiva diaria local en `900,000` tokens/día en `inventario/precios_modelos.json` `v2026.12.92`.
- **Arbitraje Dual ASIC (`Cerebras CS-3` $\leftrightarrow$ `Groq LPU`) y Endpoints REST (`app/server.py`, `.agents/skills/or27-cerebras-cs3/SKILL.md`):** `ejecutar_subtarea_asic_dual` prioriza Cerebras CS-3 (`~2,000+ tok/s`) y conmuta automáticamente en `0 ms` a Groq LPU ante fallo o cuota, con disciplina de contexto Free (`<= 20,000` chars), bloqueo ante PII y endpoints `/api/cerebras/estado`, `/api/cerebras/inferencia` y `/api/cerebras/asic-dual` verificados en vivo.
- **Estado actual del sistema (v5.3):** **34/34 suites offline en verde** (incluida `app.verificar_cerebras`), catálogo FinOps `v2026.12.92`, `evaluacion.eval_gate`, `evaluacion.confiabilidad_mast` y `node --check app/ui.js` en verde. Siguiente paso de Fase 2: **`2.7` Tavily Search + Cohere `Rerank 3.5` (`1,000` búsquedas/mes + `1,000` reranks multilingües/mes sin tarjeta)**.


## Fase `2.7a` Completada · Tavily AI Search, Extract & Remote MCP (`ADR-025` · OR27 v5.4) · 24 de diciembre de 2026

- **Onboarding `tavily.com/agent-setup/SKILL.md` y custodia DPAPI (`app/tavily_integracion.py`):** `@tavily/cli 1.0.2` autenticado (`authenticated: true` con ACL NTFS exclusiva), 6 skills oficiales instaladas globalmente y activas en `~/.agents/skills/`, servidor remoto `https://mcp.tavily.com/mcp/` registrado en Antigravity (conservando `Neon` y `Upstash`) y llave definitiva sellada en `%LOCALAPPDATA%\OR27\seguridad\tavily-token.dpapi` (huella `2bb91091765b`, 0 secretos `tvly-*` en Git/logs).
- **Búsqueda web agéntica en `P1` y guarda `900 / 1,000` créditos/mes (`app/perfiles_mcp.py`, `app/server.py`, `.agents/skills/or27-tavily-search/SKILL.md`):** montaje efímero en `P1` (`web_general`), doble anti-SSRF (endpoints Tavily + URLs objetivo en `/extract`), bloqueo automático ante PII (`G0`/DLP L1), sobre `<datos_no_confiables_or27 nonce="...">` y endpoints `/api/tavily/estado`, `/api/tavily/buscar` y `/api/tavily/extraer` verificados en vivo (`inventario/precios_modelos.json` `v2026.12.93`).
- **Estado actual del sistema (v5.4):** **35/35 suites offline en verde** (incluida `app.verificar_tavily`), catálogo FinOps `v2026.12.93`, `evaluacion.eval_gate`, `evaluacion.confiabilidad_mast` y `node --check app/ui.js` en verde. Siguiente paso de Fase 2: **`2.7b` Cohere `Rerank 3.5` (`1,000` reranks multilingües/mes sin tarjeta sobre `pgvector` + FTS)**.


## Fase `2.7b` Completada · Cohere Cross-Encoder Rerank (`rerank-v5.0-pro` / `rerank-v3.5`) (`ADR-026` · OR27 v5.5) · 24 de diciembre de 2026

- **Custodia DPAPI y 7 modelos Cross-Encoder verificados (`app/cohere_integracion.py`, `app/finops.py`):** llave `or27-cohere-trial` sellada en `%LOCALAPPDATA%\OR27\seguridad\cohere-token.dpapi` (huella `7053ac923aba`, 0 secretos en Git/logs, redacción contextual segura ante SHA-1 de Git), 7 modelos Rerank verificados en vivo (`rerank-v5.0-pro`, `rerank-v5.0-fast`, `rerank-v4.0-pro`, `rerank-v4.0-fast`, `rerank-v3.5`, `rerank-multilingual-v3.0`, `rerank-english-v3.0`) a **\$0.00/mes sin tarjeta** con guarda preventiva mensual en `900 / 1,000` llamadas (`inventario/precios_modelos.json` `v2026.12.94`).
- **Etapa L3 sobre Memoria Híbrida y Tavily `P1` (`app/memoria.py`, `app/tavily_integracion.py`, `app/server.py`, `.agents/skills/or27-cohere-rerank/SKILL.md`):** `reordenar_fragmentos_con_cohere` reordena candidatos `pgvector` + FTS (con degradación silenciosa al orden RRF local ante PII o cuota), `buscar_web_tavily(..., rerank_cohere=True)` reordena fragmentos web antes del sobre `nonce`, y los endpoints `/api/cohere/estado` y `/api/cohere/rerank` quedan verificados en vivo (`rerank-v5.0-pro` en `352.02 ms`).
- **Estado actual del sistema (v5.5):** **36/36 suites offline en verde** (incluida `app.verificar_cohere`), catálogo FinOps `v2026.12.94`, `evaluacion.eval_gate`, `evaluacion.confiabilidad_mast` y `node --check app/ui.js` en verde. Siguiente paso de Fase 2: **`2.8` Datos Macro y de Mercado Gratuitos (`FRED` Reserva Federal de St. Louis + `Tiingo Starter` / `Alpaca Market Data Free`)**.


## Fase `2.8a` Completada · FRED (`Federal Reserve Economic Data` · St. Louis Fed) (`ADR-027` · OR27 v5.6) · 24 de diciembre de 2026

- **Custodia DPAPI y seguridad sin falsos positivos MD5 (`app/fred_integracion.py`, `app/finops.py`):** llave `or27-fred-apikey` verificada en vivo contra `api.stlouisfed.org` y sellada en `%LOCALAPPDATA%\OR27\seguridad\fred-token.dpapi` (huella `5fceac7ef315`, 0 secretos en Git, URLs devueltas o logs), con limitador local `<= 90 req/min` y guarda mensual preventiva en `45,000 / 50,000` llamadas a **\$0.00/mes sin tarjeta** (`inventario/precios_modelos.json` `v2026.12.95`).
- **+800,000 series macroeconómicas en Perfil `P1` (`app/perfiles_mcp.py`, `app/server.py`, `.agents/skills/or27-fred-macro/SKILL.md`):** servidor MCP `stdio` JSON-RPC 2.0 `or27-fred-macro` (`fred_series_observations` y `fred_search_series`) montado en `finanzas_y_macro_auditada` para `claude`, `qwen`, `codex` y `opencode` con escudo `nonce` y bloqueo ante PII, más endpoints `/api/fred/estado`, `/api/fred/serie/{series_id}` y `/api/fred/buscar` verificados en vivo (`FEDFUNDS = 3.88 %` en `511.31 ms` y `DEXMXUS = 20.064 MXN/USD` en `507.51 ms`).
- **Estado actual del sistema (v5.6):** **37/37 suites offline en verde** (incluida `app.verificar_fred`), catálogo FinOps `v2026.12.95`, `evaluacion.eval_gate`, `evaluacion.confiabilidad_mast` y `node --check app/ui.js` en verde. Siguiente paso de Fase 2: **`2.8b` Tiingo Starter Free (`api.tiingo.com` · precios diarios OHLCV de acciones, ETFs, cripto y FX a \$0/mes sin tarjeta)**.


## Fase `2.8b` Completada · Tiingo Starter Market Data (`OHLCV adjClose` + `IEX` + `Cripto`) (`ADR-028` · OR27 v5.7) · 24 de diciembre de 2026

- **Custodia DPAPI y triple guarda Starter Free (`app/tiingo_integracion.py`, `app/finops.py`):** token `or27-tiingo-starter` verificado en vivo contra `api.tiingo.com/api/test` y sellado en `%LOCALAPPDATA%\OR27\seguridad\tiingo-token.dpapi` (huella `1d85cbe5b680`, 0 secretos en Git/logs, cabecera `Authorization: Token` obligatoria y cero falsos positivos sobre SHA-1 de Git), operando a **\$0.00/mes sin tarjeta** con triple guarda preventiva en `cost_ledger`: `45/50 req/h`, `900/1,000 req/día` y `450/500 símbolos únicos/mes` (`inventario/precios_modelos.json` `v2026.12.96`).
- **Tríada financiera completa en Perfil `P1` (`SEC EDGAR` + `FRED` + `Tiingo` en `app/perfiles_mcp.py`, `app/server.py`, `.agents/skills/or27-tiingo-market/SKILL.md`):** servidor MCP `stdio` JSON-RPC 2.0 `or27-tiingo-market` (`tiingo_daily_prices`, `tiingo_iex_quote`, `tiingo_crypto_prices`) montado en `finanzas_y_macro_auditada` con sobre `nonce` y bloqueo ante PII, más endpoints `/api/tiingo/estado`, `/api/tiingo/precios/{ticker}`, `/api/tiingo/cotizacion/{tickers}` y `/api/tiingo/cripto/{par_cripto}` verificados en vivo (`NVDA`, `MSFT`, `AAPL`, `SPY` y `BTCUSD`).
- **Estado actual del sistema (v5.7):** **38/38 suites offline en verde** (incluida `app.verificar_tiingo`), catálogo FinOps `v2026.12.96`, `evaluacion.eval_gate`, `evaluacion.confiabilidad_mast` y `node --check app/ui.js` en verde. Siguiente paso de Fase 2: **`2.9` NVIDIA NIM Developer (`build.nvidia.com` · `cuOpt` optimización MILP/VRP en GPU + `BioNeMo` plegado biomolecular a \$0/mes)**.


## Fase `2.9` Completada · NVIDIA NIM Developer GPU + Solver VRP (`ADR-029` · OR27 v5.8) · 24 de diciembre de 2026

- **Custodia DPAPI y 33 microservicios NIM descubiertos (`app/nvidia_nim_integracion.py`, `app/finops.py`):** llave `or27-nvidia-nim` sellada en `%LOCALAPPDATA%\OR27\seguridad\nvidia-nim-token.dpapi` (huella `d7a77da8dba6`, 0 secretos `nvapi-*` en Git/logs), 6 NIMs saludables inmediatos verificados en vivo (`nvidia/nemotron-3.5-super-vl-120b-a12b` a `78.7 tok/s`, `nvidia/nemotron-3.5-lightning-30b-a3b`, `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning`, `poolside/laguna-xs-2.1`, `qwen/qwen4-35b-a3b`, `thinkingmachines/inkling-2-small`) a **\$0.00/mes sin tarjeta** bajo limitador `<= 36 RPM` y guarda `900 / 1,000` llamadas/mes (`inventario/precios_modelos.json` `v2026.12.97`).
- **Investigación de Operaciones (`cuOpt` + Held-Karp exacto) y MCP `P1` (`app/perfiles_mcp.py`, `app/server.py`, `.agents/skills/or27-nvidia-nim/SKILL.md`):** servidor MCP `stdio` JSON-RPC 2.0 `or27-nvidia-nim` (`nvidia_cuopt_vrp_solver` y `nvidia_nim_specialized_gpu`) montado en `optimizacion_gpu_y_nim`, más endpoints `/api/nvidia-nim/estado`, `/api/nvidia-nim/inferencia` y `/api/nvidia-nim/optimizar-rutas` verificados en vivo.
- **Estado actual del sistema (v5.8):** **39/39 suites offline en verde** (incluida `app.verificar_nvidia_nim`), catálogo FinOps `v2026.12.97`, `evaluacion.eval_gate`, `evaluacion.confiabilidad_mast` y `node --check app/ui.js` en verde. Último paso para cerrar toda la Fase 2 gratuita: **`2.10` E2B (`e2b.dev` · \$100 USD crédito inicial Hobby en MicroVMs Firecracker `<150 ms` + `E2B Desktop` Linux GUI aislado)**.


## Fase `2.10` Completada (CIERRE 100 % FASE 2 GRATUITA) · E2B Firecracker `<150 ms` + `E2B Desktop` Linux GUI (`ADR-030` · OR27 v5.9) · 24 de diciembre de 2026

- **Custodia DPAPI y bolsa Hobby de \$100 USD sin tarjeta (`app/e2b_integracion.py`, `app/finops.py`):** llave `or27-e2b-apikey` sellada en `%LOCALAPPDATA%\OR27\seguridad\e2b-token.dpapi` (huella `7efbeb7f45fb`, compatible también con `E2B_API_KEY` / `.env` ignorado por Git, 0 secretos `e2b_*` en repositorio o logs), protegida por guarda acumulada histórica en **\$90.00 / \$100.00 USD** (`inventario/precios_modelos.json` `v2026.12.98`, elevando las bolsas gratuitas de OR27 a **\$830 USD**).
- **3 modos verificados en vivo (`e2b` + `e2b-desktop`):** (1) `python -X utf8 -B -m app.e2b_integracion --hello` (`sandbox_id: iqzlhi6ahbl7e2yvkjdr1`, `stdout: "Hello from E2B"`, auto-expirable en su timeout por defecto); (2) carril `e2b_sandbox` en `app/gcp_ejecucion.py` (`allow_internet_access=False` + `sb.kill()` en `finally:`, `sandbox_id: itnqguy52337aznq1l4b9` en `1.58 s`); y (3) `E2B Desktop` Linux GUI `1280x720` (`sandbox_id: i53es4xqjoxf1vr7qvbwy`, captura PNG real de `12,303 B`), más endpoints `/api/e2b/estado`, `/api/e2b/ejecutar` y `/api/e2b/desktop/captura`.
- **Estado actual del sistema (v5.9 · Fases 1 y 2 completadas al 100 %):** **40/40 suites offline registradas** (incluida `app.verificar_e2b`), catálogo FinOps `v2026.12.98`, `evaluacion.eval_gate`, `evaluacion.confiabilidad_mast` y `node --check app/ui.js` en verde. Siguiente etapa del plan maestro: **Fase 3 (micro-suscripciones pagadas `\$4–\$20 USD/mes` uno a uno, empezando por `3.1 GitHub Pro \$4/mes` o el orden que elija el usuario)**.


## Auditoría Integral Pre-Fase-3 · Coherencia E2E, Ejecutabilidad y Escalabilidad (`ADR-031` · OR27 v6.0) · 24 de diciembre de 2026

- **Brechas cerradas en código runtime y runner:**
  1. **Cableado E2E de `perfil_mcp` (`P1`/`P3`) en los 7 CLIs de código (`app/selector.py`, `app/proveedores.py`, `app/cli_principales.py`, `app/cli_adicionales.py`, `app/perfiles_mcp.py`):** montaje efímero real en runtime de los MCPs de Fase 1 y Fase 2 (`SEC EDGAR`, `FRED`, `Tiingo`, `Wolfram|Alpha`, `NVIDIA NIM`, `Kaggle MCP`, `Tavily MCP`, `OSV.dev`, `Neon MCP`, `Upstash MCP`, `zread`), manteniendo `rol="revision"` estrictamente en `P0` y degradando `P1 → P0` ante PII (incluso en turnos posteriores).
  2. **Cableado E2E de `carril_preferido` (`app/especiales.py`, `app/ejecucion.py`, `app/compuertas.py`, `app/server.py`):** conexión completa hacia `e2b_sandbox`, `modal_gpu`, `kaggle_gpu` y `kaggle_tpu` con autorización `G1` y confinamiento automático a GCP/local ante PII.
  3. **Optimización `runner/python/ejecutar.py` y suites OneDrive:** `venv` sin `ensurepip` cuando no hay `requirements.lock` (eliminando el timeout de `240 s` en `app.verificar_runner` en Windows), exclusión de `tareas/` y `resultados/` en escaneos estáticos y auditoría de los **18** `.agents/skills/*/SKILL.md`.
  4. **Escalabilidad multi-réplica (`app/server.py`, `app/almacen/postgres.py`, `app/resiliencia.py`, `app/estado.py`):** CSRF HMAC sin estado (`OR27_CSRF_SHARED_SECRET`), `OR27_QUEUE_WORKERS`, semáforo `OR27_PG_MAX_ACTIVE` en `PoolCloudSQL`, limpieza de flags efímeros en `nuevo_turno()` y rate-limiting distribuido opcional vía **Upstash Redis HTTPS** (`OR27_DISTRIBUTED_RATELIMIT=upstash`).
- **Estado actual del sistema (OR27 v6.0 · Listo para Fase 3):** **41/41 suites offline en verde** (`574.24 s`, incluida `app.verificar_coherencia_flujo`), `evaluacion.eval_gate`, `evaluacion.confiabilidad_mast` y `node --check app/ui.js` en verde; **0 secretos y 0 PII**. Por decisión del usuario el 24-dic-2026, se sube `OR27 v6.0` a `origin/main` y las micro-suscripciones pagadas de la **Fase 3 (`\$4–\$20 USD/mes`)** quedan diferidas para retomarse en una sesión futura.


## Guía Maestra Interactiva e Inventario Exhaustivo en Frontend (`#guia` · `ADR-032` · OR27 v6.0) · 24 de diciembre de 2026

- **Nueva vista `#guia` integrada en la UI (`app/guia_datos.js`, `app/index.html`, `app/style.css`, `app/ui.js`, `app/server.py`):** accesible desde el menú lateral (**«Guía · 128 Tareas y Flujos»**) y desde la portada `#nueva`, sin dependencias externas ni CDNs.
- **Contenido estructurado y accionable en 1 clic:** **5 diagramas SVG interactivos** de arquitectura y enrutamiento, **8 patrones de flujo operativo** paso a paso y **16 categorías con 128 tipos de tareas ejecutables** (`T-01.1` a `T-16.8`) cubriendo el 100 % de capacidades de `OR27 v6.0`, con buscador en vivo, filtros por modo/carril/perfil MCP y botón **«Cargar en Componedor»** que preconfigura automáticamente el prompt, carril aislado, perfil MCP y auditoría `G2+`. Verificado en `app.verificar_fase4` (`test_05` paridad DOM + `test_06` integridad del catálogo).


## Servidor MCP Oficial de OR27 para Otras IAs (`or27-orchestrator` · `ADR-033`) · 25 de diciembre de 2026

- **Transporte Dual `stdio` + Streamable HTTP (`app/mcp_servidor.py`, `app/server.py`):** comando `python -X utf8 -B -m app.mcp_servidor --stdio` (compatible con Antigravity, Claude Desktop/Code, OpenAI Codex, Kimi Code, Qwen, OpenCode, Cursor y VS Code en NDJSON y `Content-Length:`) y endpoint `POST /api/mcp` autenticable con **Virtual API Keys (`or27_vk_*`)**, más generador de configuraciones `GET /api/mcp/clientes` / `--imprimir-config` integrado visualmente en `#guia`.
- **Seguridad Zero-Trust y Verificación (`42/42` suites):** expone **12 herramientas**, **4 recursos** y **3 prompts**, con escudo anti-recursión (`OR27_SUBAGENTE_INTERNO=1` en `entorno_modelo()`), compuerta HITL `P2` inviolable, verificación SHA-256 al leer artefactos, skill #19 `.agents/skills/or27-mcp-server/SKILL.md`, suite #42 `app/verificar_mcp_servidor.py` (`10/10` pruebas en verde) y registro local activo en los **8 clientes IA** (Antigravity, Claude Code, Claude Desktop, Codex CLI, Kimi Code, Qwen Code, Gemini CLI y OpenCode).


## Gemelos Organizacionales y Estudios Digitales Vivos (`#empresas` · `ADR-034`) · 25 de diciembre de 2026

- **Academia Científica y Estantería Departamental en 2 Capas (`app/empresas_academia.py`):** tabla `biblioteca_departamental` (SQLite + Cloud SQL), cosecha legal Open-Access anti-SSRF en `arXiv`, `OpenAlex` y `Open Library` con bloqueo PII `G0`/DLP, bóveda de libros propios del usuario (`.pdf`, `.epub`, `.docx`, `.md`, `.txt`, `.html`), Playbooks destilados `<= 4 KiB` por departamento y consulta RAG L3 en vivo (`Cohere Rerank 5.0 Pro` + BM25 local dentro de `<datos_no_confiables_or27 nonce="...">`).
- **2 Empresas Insignia en Circuito Cerrado + Clonador Etnográfico (`app/empresas_gemelas.py`, `app/server.py`):**
  1. **Empresa #2 (`agencia-radar-maquetas-saas`):** investiga tendencias SaaS, ejecuta pre-mortem en Socio Escéptico Red-Team (familia matemática distinta Anti-MAST) y fabrica en paralelo **3 maquetas web interactivas clicables** + Showroom `server.py` `/healthz` + `portafolio_viabilidad.xlsx` verificado por `G2`.
  2. **Empresa #1 (`estudio-imagineering-hub`):** estudio creativo estilo Disney Imagineering + Pixar y Hub Complejo de Evolución Total (8 departamentos con Mesa Braintrust, `colorscript_emocional.svg`, experiencia `<canvas>` + WebAudio, `storyboard_2k.json` y `hoja_ruta_evolucion.xlsx`), conectado en **1 clic** con la maqueta ganadora de la Empresa #2 (`POST /api/empresas/corridas/{id}/promover-hub`).
- **Campus Visual Dual en `#empresas` y Verificación (`43/43` suites):** vista `#empresas` (`app/empresas_ui.js`, `app/index.html`, `app/style.css`, `app/ui.js`) con **Plano Arquitectónico 2.5D (SVG vivo)** y **Maqueta Espacial 3D interactiva (`<canvas>` 60 FPS)**, 3 escalas (`agil`, `estudio`, `corporativo`), Piloto Automático + **Silla del CEO (`HITL`)** opcional, línea evolutiva OpenUSD (`v0.1 → v1.0`) y suite #43 `app/verificar_empresas_gemelas.py` en verde.


## Iteración 8 Completada · 10 Mejoras de Valor Real Costo-\$0 (`ADR-035` · OR27 v6.1) · 25 de diciembre de 2026

- **Plan maestro ejecutado de extremo a extremo ([PLAN_ITERACION_8.md](docs/planes_historicos/PLAN_ITERACION_8.md)):**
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


## Iteración 9 Completada · Empresa Gemela Digital Corporativa y Hub Creativo Multidisciplinario (`ADR-036` + `ADR-037` · OR27 v6.2) · 26 de diciembre de 2026

- **Estabilidad Durable en `#empresas` y Álbum Ilustrado Comercial PDF (`ADR-036`, `app/empresas_libro_editorial.py`, `iniciar_or27_cloud.ps1`):** retiro de `--reload` por defecto para impedir que `WatchFiles` interrumpa corridas largas al escribir `server.py`, reconciliador automático `reconciliar_corridas_huerfanas()` al arranque, motor editorial comercial cuadrado `8.5 × 8.5 in` de 12 páginas con láminas de Vertex AI Imagen, auditoría PyMuPDF `G2-Producto` cero-jerga y tarjeta destacada **«★ Producto Final Terminado»** en UI.
- **Organigrama Corporativo Real de 12 Unidades, Bucles `Gerente ↔ Especialista` (*Dailies*), Compuerta Bilateral de *Input* (`Turnover`) y Talleres Reales por Medio (`ADR-037`, [PLAN_ITERACION_9_EMPRESA_CORPORATIVA.md](docs/planes_historicos/PLAN_ITERACION_9_EMPRESA_CORPORATIVA.md)):**
  1. **`app/empresas_corporativo.py`:** 12 unidades permanentes (`00` Dirección General & Line Producer .. `11` Dirección Técnica QA `G2-Producto`), activación dinámica de *Pods* por producto (dejando áreas no convocadas `en_guardia`), cajas de herramientas de mínimo privilegio (`CAJA_HERRAMIENTAS_POR_DEPTO`), *Dailies* internas (`2–3` rondas) y compuerta bilateral `Turnover Input Gate` con tickets de devolución `Receptor ↺ Emisor` (inspector Anti-MAST de familia distinta y cota `max_devoluciones=2` con arbitraje del Director General).
  2. **Talleres Multimodales Reales:** `app/empresas_taller_audio.py` (Podcast/Audiolibro `.mp3` `-16 LUFS` multi-voz + portada + `.srt`), `app/empresas_taller_cine.py` (Cortometraje y Series de 2 min `.mp4` con `hoja_personaje_canonica.png` + `POST /api/empresas/corridas/{id}/siguiente-episodio`), `app/empresas_taller_webcomic.py` (Portal Webcómic con viñetas `.png` sin texto quemado y globos HTML `<=35` palabras) y `app/empresas_taller_abierto.py` (Suite Office `.pptx`/`.docx`/`.xlsx` y Software/Juegos a medida).
  3. **Campus Vivo Corporativo y Verificación (`45/45` suites):** actualización de `app/empresas_ui.js`, `app/index.html` y `app/style.css` con visualización de *Pods*, flechas de devolución, Inspector Jerárquico de 3 niveles y Suite #45 `app/verificar_empresa_corporativa.py` (`10/10` pruebas en verde).


## Iteración 10 Completada · Instituto de Prospectiva Cuantitativa, Evolución Científica de Productos & Venture Studio en Empresa #2 (`ADR-038` · OR27 v6.3) · 26 de diciembre de 2026

- **Organigrama Corporativo de 12 Unidades y 20 Obras Científicas Verificadas (`app/empresas_prospectiva.py`, `app/empresas_gemelas.py`):** evolución de `agencia-radar-maquetas-saas` (preservando sus 8 IDs legados y añadiendo `direccion_general_venture`, `inteligencia_cientifica_patentes`, `superforecasting_y_escenarios` y `evolucion_sistematica_productos`) con *Scoped Toolboxes* (`CAJA_HERRAMIENTAS_FORESIGHT_POR_DEPTO`), activación dinámica de *Pods* (`foresight_y_prototipos_h1_h2_h3` vs. `prospectiva_pura_sin_maquetas`), auto-migración transparente en SQLite/Cloud SQL y 20 libros/papers de frontera sembrados (`Amy Webb CIPHER`, `Tetlock & Schoenegger 2024 Silicon Crowd`, `ForecastBench ICLR 2025`, `TRIZ`, `Wardley`, `Kano`, `Frank Bass 1969`, `Wharton Tournaments 2026`, `Helmer 7 Powers`, `Gary Klein`, `Stanford Parallel Prototyping`, `Teresa Torres`, `Keeney & Raiffa`).
- **Motores Matemáticos, Compuertas Bilaterales y 3 Entregables Ejecutivos/Técnicos (`app/empresas_taller_prospectiva.py`, Suite #46 `app/verificar_empresa_foresight.py`):**
  1. Escaneo empírico `CIPHER` + `TRL 1–9` (`arXiv` + `Tavily` cuando online y sin PII), agregación bayesiana multi-familia *Silicon Crowd* en log-odds extremizados (`12m`, `36m`, `60m` con tasas base, IC 80 % y *signposts* confirmatorios/refutatorios), evolución `TRIZ / Wardley / Kano` y solver diferencial exacto de curvas S de **Frank Bass** ($p, q, M, t^*$).
  2. **`informe_prospectiva_y_predicciones.pdf`** (6 páginas ejecutivas auditadas con `0` jerga interna por `G2-Producto`), **`portafolio_viabilidad.xlsx` de 4 pestañas con fórmulas dinámicas** (`Matriz Viabilidad`, `Predicciones Bayesianas`, `Curva S Difusion Bass`, `Experimentos Smoke Test`) y **3 prototipos interactivos diferenciados por horizonte (`H1 0–12m`, `H2 12–36m`, `H3 36–60m`)** + Showroom comparador `/healthz` conectado en 1 clic a la Empresa #1 (`46/46` suites offline registradas).


## Integración Completa · Google DeepMind `Lyria 4` (`lyria-4`) y Co-Producción Musical 48 kHz (`ADR-039` · OR27 v6.4) · 26 de diciembre de 2026

- **Motor Zero-Trust Interactions API `v1beta` (`app/lyria_integracion.py`, `inventario/precios_modelos.json` `v2026.12.99`):** soporte completo sobre `google-genai 1.75.0` para canciones estéreo a **48 kHz** (`45 s – 5 min`, `.mp3` 192 kbps y `.wav` 16-bit PCM) con *Song Plan* etiquetado, referencias instrumentales, desvío automático de imágenes a `lyria-3.5` y edición multi-turno por secciones y *stems* (`previous_interaction_id`), con custodia DPAPI (`gemini-api-token.dpapi`), respaldo IAM Vertex AI (`or27-lab-2026`), escudo `G0` anti-PII y tarifas/guardas leídas de `cuotas_lyria` (`\$0.00` en solicitudes bloqueadas por filtros).
- **Integración Híbrida en `#nueva`, `#empresas` y API REST (`47/47` suites):** arbitraje híbrido `MiniMax Music 3.0` (`\$0` suscripción plana) + `Lyria 4` en `#nueva` (`estudio_multimedia_h3`), podcasts y cortos `.mp4`, nueva línea comercial `musica_cancion_lyria4` en la Empresa #1 (`portada_single.png` + `plan_musical_y_letra.md` cero-jerga), endpoints `/api/lyria/estado`, `/api/lyria/credencial`, `/api/lyria/generar`, `/api/lyria/editar`, skill `.agents/skills/or27-lyria-music/SKILL.md` y Suite #47 `app/verificar_lyria.py` (`10/10` pruebas en verde).


## Implementación Completa · Los 5 Pilares Costo-\$0 de *Shift-Left Physical AI* y `Google Axion Arm64` (`ADR-040` · OR27 v6.5) · 26 de diciembre de 2026

- **Carril `axion_arm64` Spot + Compuerta `G2-HardwareTwin` (`app/axion_physical_ai.py`, `inventario/precios_modelos.json` `v2026.12.991`, `.agents/skills/or27-physical-ai-twin/SKILL.md`):** VMs efímeras Spot `c4a-highcpu-2` / `n4a-standard-2` en `us-central1` (`TTL <= 900 s`, `0 IAM`, bloqueo duro FinOps contra `c4a-highmem-96-metal`), auditor estático `AAPCS64` (`char unsigned`, SIMD `__aarch64__`, inline `asm`, Docker multi-arch) y simulador integrado `SimuladorSoCVirtualOR27` (`VSI` con 3 clústeres Arm `Cortex-A/R/M`, arbitraje `CAN-FD`, polinomio real `CRC-15 0x4599`, respuesta `ASIL-D <= 10 ms` y Watchdog).
- **Physical AI en `#empresas` y Playbook GCP Architect (`app/empresas_taller_cockpit.py`, `app/empresas_prospectiva.py`, `app/guia_datos.js`, Suite #48 `app/verificar_physical_ai_axion.py`):** 22 obras sembradas y tesis `CIPHER`/Wardley *Physical AI & Virtual SoCs* en Empresa #2, nueva línea comercial `cockpit_automotriz_physical_ai` (`Cluster + IVI + Radar 60 FPS + Bus CAN-FD + Android Automotive VHAL`) en Empresa #1, endpoints `/api/physical-ai/*`, matriz GCP Architect `Axion N4A / C4A / C4A metal` y **`48/48` suites offline en verde**.


## Iteración 11 Completada · 12 Defensas Zero-Trust de Alineación Entrópica + 7 Módulos Stanford PM en Empresa #2 + Arquitectura Universal Multi-Formato y Puntos de Control `1..K` en Empresa #1 (`ADR-041` + `ADR-042` + `ADR-043` · OR27 v6.6) · 26 de diciembre de 2026

- **Bloque 1 · 12 Defensas Zero-Trust de Alineación Entrópica (`ADR-041`, `app/alineacion_defensas.py`, Suite #49 `app/verificar_alineacion_entropica.py` `12/12` OK):** calibración de esfuerzo `claude` en revisión/verificación (`medium/high`, nunca `low` ni `max`), vacuna contrafactual `"No existe etiqueta de referencia externa..."` en `inventario/prompts.json` (`v1.1.0`), veto determinista en 2 etapas (`Tells -> Veto Python`), veto duro inter-familia en `app/selector.py` + anonimización de autoría, vista `Artifact & Diff Only`, cortafuegos L1 anti-contagio memético en `app/seguridad_llm.py` y `app/memoria.py` + invariante anti-censura en compactación (*anti-Caso Bob*), recibos criptográficos `ARTIFACT_READ_RECEIPT` en `event_log`, *Threshold Blinding*, estado recompensado `ABSTENCION_INSUMO_FALTANTE` (`esperando_aprobacion`), `pinned_integrity_ledger` + detector anti-*"burying the lede"*, *Zero-Grader-Leakage*, timeout `>= 10x` *fail-closed*, señal `REASONING_ANOMALY_SIGNAL`, cuarentena `DSPy GEPA` y calibración A/B de jueces en `evaluacion/eval_gate.py` (`5/5` controles en verde).
- **Bloque 2 · 7 Módulos Stanford Product Management en Empresa #2 (`ADR-042`, `app/empresas_stanford_pm.py`, Suite #50 `app/verificar_stanford_pm_empresa2.py` `6/6` OK):** biblioteca científica ampliada a `26+` obras verificadas (Bernstein `UIST 2023 Generative Agents`, Bernstein `PNAS 2021 ESR`, Levav `Channel Factors`, Stanford HAI `Sharp vs. Rough Edges`), diagnóstico *Sharp/Rough Edges* + Evaluación Continua, doble *Kill-Gate* de supervivencia IA (*Habit Pull* + *Tailwind vs. Steamroll*), *Ethics and Society Review* temprano, estándar *Stranger-Ready*, panel de `4` *Generative User Agents* multi-familia, iteración viva `v1 -> v2` (*"Make the Now Changes"*), `PRD_Ejecutivo_Stanford.md` y `roadmap_y_embudo_plg_stanford.xlsx` (preservando intactas las 4 pestañas de `portafolio_viabilidad.xlsx`).
- **Bloque 3 · Arquitectura Universal de Productos Digitales Creativos y Puntos de Control `1..K` en Empresa #1 (`ADR-043`, `app/empresas_contrato_universal.py`, `app/empresas_kit_redes.py`, `app/empresas_editorial_universal.py`, Suite #51 `app/verificar_empresa1_universal_editorial.py` `4/4` OK):** soporte íntegro de briefs de hasta `65,536` caracteres sin truncamiento, generación nativa de **`EPUB 3`** validado (OCF/OPF 3.0), **`PDF` en proporción exacta (`2:3`, `1:1`, `16:9`)**, **`PNG` individual por página**, **Kit de Redes Sociales** (`12–16` verticales `1080×1920` en Zona Segura TikTok/Reels + `8` carruseles `1080×1350` + contraste `WCAG AA >= 4.5:1`), anexos contractuales (`cuaderno_de_fidelidad.md`, `biblia_de_estilo.md`, `registro_prompts_imagen.json`, `informe_final_1_pagina.md`), pausas secuenciales `Checkpoints 1..K HITL` desde el brief, compuerta `G2-Contrato-Producto` y eliminación del fallback Potemkin de pelotitas en encargos no-juego.
- **Estado actual del sistema (`OR27 v6.6`):** **`51/51` suites offline en verde**, `evaluacion.eval_gate` (`5/5`), `node --check app/ui.js` y `node --check app/empresas_ui.js` en verde, modo FinOps `simulacion_paralela` intacto y costo neto incremental **`\$0.00`**.


## Integración Completa · Ingeniería de Sistemas de IA en Producción (LIDR) en Empresa #2 (`ADR-044` · OR27 v6.7) · 26 de diciembre de 2026

- **Las 5 Adiciones de AI Engineering en Producción (`app/empresas_ai_engineering.py`, `app/empresas_prospectiva.py`, `app/empresas_stanford_pm.py`, `app/empresas_taller_prospectiva.py`, `app/empresas_gemelas.py`, Suite #52 `app/verificar_lidr_ai_engineer_empresa2.py` `5/5` OK):**
  1. **Calculadora Bottom-Up de `Unit Economics por Request` y `Presupuesto de Latencia p50 / p95` (`Unidad 06` + 3ra hoja Excel `"Unit Economics por Request IA"`):** lectura dinámica de tarifas reales desde `inventario/precios_modelos.json` (`0` precios fijos en código), contraste `Coste Ingenuo` vs. `Coste Optimizado` con las **4 palancas LIDR** (reparto fuera del LLM, schemas tipados mínimos, modelo por fase y *Prompt Caching* `-90 %`), verificación de margen bruto en usuarios intensivos `p90` (`2.5x` uso medio `>= 50 %`) y cumplimiento de SLA `p95` en milisegundos.
  2. **Arquitectura de `5 Capas` y `5 Decisiones Agénticas` + Filtro Anti-*Agent Washing* (`Unidad 04` y `08/09`):** especificación explícita por horizonte (`CAG + Prompt Caching` en H1 vs. `RAG Híbrido FTS + pgvector HNSW + Rerank top-20` en H2/H3), reparto porcentual exacto **`Código Determinista (0 ms, \$0)` + `Modelo de Decisión ML/SLM (<25 ms)` + `LLM` = `100 %`**, umbral calibrado $\tau$ de retorno humano y detección anti-*Agent Washing* (Gartner `>40 %` cancelación 2027).
  3. **Compuerta *Kill-Gate* de Supervivencia en Producción (`Unidad 07`):** veto formal de pilotos estáticos que no cierren el *Learning Gap* en el flujo del cliente (*MIT NANDA GenAI Divide `95 %` P&L Failure*), estado atrapado en la conversación (*Demo vs. Sistema*), *Agent Washing*, margen `p90 < 50 %` o violación de latencia `p95`.
  4. **Nuevo Entregable `Blueprint_Arquitectura_AI_Engineer.md` + Cuadro de Mando Semanal de `7 KPIs` (`Unidad 10` y `11`) + Handoff Automático a Empresa #1:** especificación cero-jerga con las 5 capas, 5 decisiones, 4 palancas y los 7 KPIs semanales (`Coste/request`, `Latencia p50/p95`, `RAGAS Faithfulness/Relevancy`, `Context Precision/Recall`, `Tasa escalado humano`, `Confianza modelo decisión`, `Evals en CI`), adjuntada automáticamente junto a `PRD_Ejecutivo_Stanford.md` en `promover_maqueta_al_hub_evolucion()`, y 3ra pestaña dinámica `"Unit Economics por Request IA"` en `roadmap_y_embudo_plg_stanford.xlsx` (preservando intactas las 4 pestañas canónicas de `portafolio_viabilidad.xlsx`).
  5. **Ampliación de la Biblioteca Científica (`+3` obras primarias verificadas, `29` base offline / `35` en Cloud SQL):** *MIT NANDA (`The GenAI Divide`)*, *Moya & Pérez (`LIDR 5-Layers & Decision Models`)* y *Es et al. (`RAGAS EACL 2024 arXiv:2309.15217`) + LangChain 2026*, más 5 nuevas herramientas en `CAJA_HERRAMIENTAS_FORESIGHT_POR_DEPTO`.
- **Estado actual del sistema (`OR27 v6.7`):** **`52/52` suites offline en verde (`590.79 s`)**, `evaluacion.eval_gate` (`5/5`), `node --check app/ui.js` y `node --check app/empresas_ui.js` en verde, modo FinOps `simulacion_paralela` intacto y costo neto incremental **`\$0.00`**.


## Iteración 12 Completada · Integración Integral `OR27 × Blender 5.2.3 LTS` Híbrida Local-Cloud para las 9 Líneas 3D, VFX, Impresión 3D, ArchViz y Video (`ADR-045` · OR27 v6.8) · 26 de diciembre de 2026

- **Motor Zero-Trust `Blender 5.2.3 LTS`, Offload GPU Costo-\$0 y Compuerta `G2-Blender-3D` (`app/blender_estudio.py`, `app/artefactos.py`, [PLAN_ITERACION_12_BLENDER_52_ESTUDIO_3D.md](docs/planes_historicos/PLAN_ITERACION_12_BLENDER_52_ESTUDIO_3D.md)):**
  1. **Canal Binario 3D en `app/artefactos.py`:** validación determinista de `.blend`, `.glb` (`glTF 2.0` IEEE), `.stl` (binario/ASCII), `.3mf` (`OPC XML` `unit="millimeter"`), `.usdc` (`PXR-USDC`), `.usda`, `.fbx`, `.gltf`, `.obj`, `.usdz` y `.vdb` (`OpenVDB`).
  2. **Las 9 Especialidades en `app/blender_estudio.py`:** `modelado_3d`, `animacion_3d`, `videojuegos_assets` (`LOD0/LOD1`, `TEXCOORD_0`, `PBR`, `UCX_*`), `arquitectura_archviz` (escala métrica, `shift_y`), `efectos_visuales_vfx` (`Mantaflow` + `Rigid Body`), `impresion_3d` (`100 % watertight` `.stl` + `.3mf`), `escultura_digital` (relieve multi-octava), `edicion_video_vse` (`sequence_editor.strips` API Serie 5) y `diseno_producto_packshot` (ciclorama, `IOR 1.52`, etiqueta UV nítida sin texto deformado).
  3. **Sandbox AST SAST (`auditar_script_bpy_seguro`) + Arbitraje Hardware (`MX450 2 GB` vs. `Modal L4 24 GB` / `Kaggle 2×T4 32 GB`) + `G2-Blender-3D`:** invocación aislada `--background -Y --factory-startup --python-exit-code 1` bajo `proveedores.entorno_modelo()`, confinamiento estricto ante PII (`G0`), auditoría topológica *half-edge* cruzada con `trimesh` (`es_watertight`, volumen $\text{cm}^3$, masa PLA/resina, espesor `>= 1.2 mm`) y hoja de contacto de 4 vistas (`Frontal, Lateral, Isométrica, Wireframe`).
- **Taller Corporativo en Empresa #1, MCP `P1`, API REST y Verificación (`app/empresas_taller_blender.py`, `app/empresas_corporativo.py`, `app/empresas_gemelas.py`, `app/perfiles_mcp.py`, `app/server.py`, `.agents/skills/or27-blender-studio/SKILL.md`, Suite #53 `app/verificar_blender_estudio.py` `5/5` OK):** nueva línea `estudio_blender_3d` con visor web 3D interactivo `360°` Zero-CDN (`index.html` + `server.py`), servidor MCP `stdio` `or27-blender-studio` en `P1` con sobre `nonce` y puente local anti-SSRF `127.0.0.1:9876`, endpoints `/api/blender/*`, 3 presets de 1 clic en `#empresas` y **`53/53` suites offline en verde (`908.88 s`)** a costo neto **`\$0.00`**.


## Iteración 13 Completada · Memoria Episódica Soberana Estilo Funes y Trayectorias `ATIF-v1.7` (`ADR-046` · OR27 v6.9) · 26 de diciembre de 2026

- **Las 6 Mejoras Destiladas de `huggingface/funes` (`Apache-2.0`) sobre el Motor Soberano de OR27 (`app/seguridad_llm.py`, `app/memoria.py`, `app/memoria_episodica.py`, `app/motor.py`, `app/empresas_gemelas.py`, `app/perfiles_mcp.py`, `app/server.py`, `.agents/skills/or27-episodic-memory/SKILL.md`, [PLAN_ITERACION_13_MEMORIA_EPISODICA_FUNES.md](docs/planes_historicos/PLAN_ITERACION_13_MEMORIA_EPISODICA_FUNES.md)):**
  1. **Memoria Episódica *Append-Only* Cross-Task y Cross-Company (`ambito="episodico_sesion"`, 0 LLM en ingesta):** preserva pasajes literales, turnos re-editados (`turn_uuid@YYYYMMDDTHHMMSSZ` con nuevo `seq` denso) y callejones sin salida (`is_dead_end=True` en fallos `G2` / `Turnover` / `Kill-Gate`) tanto en `SQLite` como en `Cloud SQL PostgreSQL` (`memoria.chunks` + `memoria.meta`, `0` DDL nuevo), conectada con hooks automáticos en `motor.py` y `empresas_gemelas.py` sin romper el aislamiento por `proyecto` de `memoria.py`.
  2. **Cuota Equitativa por `block_type` (*Equal-Share Pool*, validada en `huggingface/recall-eval`):** búsqueda RRF estratificada por tipo (`text`, `thinking`, `tool_use`, `tool_result`) + `repartir_pool_equitativo_por_tipo()` en oleadas *round-robin* antes de cortar o aplicar `Cohere Rerank 5.0 Pro`, evitando que bloques ruidosos de `tool_result` desplacen decisiones arquitectónicas breves en prosa.
  3. **Consulta *Pulled* en 2 Pasos (`recall --oneline` + `↳` *Exchange Context* + `get/sessions/sketch/scan`) y MCP `or27-episodic-memory` en `P1`:** `recall(oneline=True)` (~150 tokens para 8 impactos con puntero `-> get <session> --from <a> --to <b>`), pasajes completos con **`↳` Exchange Context** (`opening_user_prompt` $\to$ `assistant_resolution` $\to$ `next_user_reaction`), `get_turns()` sin truncar a mitad de turno y servidor MCP `stdio` `or27-episodic-memory` montado en `P1` (`memoria_episodica_sesiones`).
  4. **Higiene DLP Pre-Chunking *Fail-Closed* + Elisión `data:base64`:** `higienizar_bloque_pre_chunking_fail_closed()` elide `data:...;base64,...` a `[elided]`, aplica `ADR-041` anti-memético + redacción DLP L1 sobre el bloque completo antes de partir en chunks (cerrando secretos partidos en fronteras de chunk) y retiene *fail-closed* cualquier bloque que no pase limpio un segundo escaneo independiente o sonda Base64.
  5. **Identidad Determinista Sin Colisiones (`:` prohibido en `session_id`/`turn_uuid`) y Guardia de Espacio Vectorial Único:** `derivar_chunk_id_determinista()` y `verificar_o_fijar_modelo_embeddings()` (`ErrorEspacioVectorialIncompatible` ante cambio de modelo sin `reconstruir()`).
  6. **Exportador Estándar `ATIF-v1.7` (*Harbor / Terminal-Bench*) + Puente `.funes.jsonl` v1 Higienizado:** `exportar_trayectoria_atif_v17()` enriquecido con tokens/costos reales de `cost_ledger` y veredictos `G2`, importador/exportador atómico `.funes.jsonl` v1 y endpoints `/api/memoria-episodica/*` + `/api/tareas/{tid}/exportar-atif`.
- **Estado actual del sistema (`OR27 v6.9`):** **Suite #54** `app/verificar_memoria_episodica_funes.py` (`6/6` OK), **`54/54` suites offline en verde (`1162.10 s`)**, `evaluacion.eval_gate` (`5/5`), `node --check app/ui.js` y `node --check app/empresas_ui.js` en verde, modo FinOps `simulacion_paralela` intacto y costo neto incremental **`\$0.00`**.


## Revisión profunda integral · 26 de diciembre de 2026 (noche)

Diagnóstico sin cambios de código. Estado real de la batería en esta máquina: **53/54 suites** (falla `app.verificar_kaggle::test_07`, prueba no hermética que depende de si Modal está configurado). Se confirmaron cuatro problemas críticos (veto de suite anulable por el mismo revisor, ejecución de código generado en el host por cuatro caminos, preview en el mismo origen que la API con CSRF evitable, G0 sin contenido de adjuntos) y varios altos. Detalle en la bitácora del 26-dic (noche) de [MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md) y plan de remediación priorizado en su Sección 6.


## Iteración 14 Completada · Saneamiento Integral Zero-Trust (`66` Mejoras `U-1.1..U-7.9`), `APIRouter` Modulares, `schema_migrations` y Cierre `OR27 v7.0.0` (`ADR-047`) · 27 de diciembre de 2026

- **Fusión y ejecución completa de los 7 bloques ([PLAN_ITERACION_14.md](docs/planes_historicos/PLAN_ITERACION_14.md), decisiones `A1`–`A7`, commits atómicos locales por bloque, costo neto incremental `\$0.00`):**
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

## Nota del 27-dic-2026 (tarde) · Revisión profunda de v7.0.0 (solo diagnóstico)

- Estado verificado hoy en esta máquina: **54/55 suites** (falla `app.verificar_federacion_frontera::test_07` por depender de la autenticación real de `vibe`), Eval Gate 6/6, MAST OK, 3 módulos JS OK. `main` va 12 commits por delante de `origin/main`.
- Hallazgos, juicio sobre las metas y orden de remediación: [MEJORAS_REVISION_PROFUNDA_2026-12-27.md](MEJORAS_REVISION_PROFUNDA_2026-12-27.md). Resumen en la bitácora y en la Sección 6 (#31) de [MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md).
- No se modificó código. Pendiente de decisión del usuario: qué bloques ejecutar y el alcance de `#empresas`.


## Resultado Empírico Batería Viva `15 × 4 × 3` sin Selección (`U-6.7` · `20261227-095007-efd1c6`) · 28 de diciembre de 2026

- **Ejecución completa en GCP Cloud Run (`evaluacion/gcp_oraculos.py` + `evaluacion/ejecutar.py --concurrencia 4`):** **45 conversaciones independientes** (`15 casos × 4 turnos × k=3`, `0` reintentos manuales ni selección de intentos), `29` perfiles CLI activos en las **10 familias matemáticas**, pruebas y oráculos externos aislados en `or27-polyglot-runner` (`UID 65534`, `0 IAM`), duración **`8 h 12 m 16 s`**, costo equivalente API conocido **`\$100.8001 USD`** (`\$0.00` desembolso neto en suscripciones planas). Artefactos en [resumen.md](evaluacion/resultados/20261227-095007-efd1c6/resumen.md) y [resumen.json](evaluacion/resultados/20261227-095007-efd1c6/resumen.json).
- **Métricas globales (`15` casos únicos, `45` conversaciones):**
  - **`pass@1 = 0.5333`** (`24/45` conversaciones completas de 4 turnos superaron el 100 % de los oráculos externos).
  - **`pass@3 = 0.6667`** (`10/15` casos superaron los 4 turnos en `>= 1` repetición: `A1, A2, A3, A5, C2, C3, N1, N2, N3, N4`).
  - **`pass^3 = 0.3333`** (`5/15` casos superaron `12/12` turnos en las 3 repeticiones: `A1, A2, N2, N3, N4`).
  - **Continuidad de chat (4 turnos):** `35/45` (`77.78 %`) · **Aprobación interna OR27 (4/4 turnos):** `18/45` (`40.00 %`, el doble del `20.00 %` [`3/15`] de v4) · **Turnos superados:** `120/148` evaluados (`81.08 %`; `120/159` iniciados = `75.47 %`).
- **Por categoría (`k=3`):** **Creación (`N1–N5`)** `pass@1 = 0.7333`, `pass@3 = 0.8000`, `pass^3 = 0.6000` · **Análisis (`A1–A5`)** `pass@1 = 0.6667`, `pass@3 = 0.8000`, `pass^3 = 0.4000` · **Cambios (`C1–C5`)** `pass@1 = 0.2000`, `pass@3 = 0.4000`, `pass^3 = 0.0000`.
- **Matriz de confusión Juez Interno vs. Oráculo Externo (`148` turnos evaluados):** `TP = 88`, `TN = 9`, `FP = 19`, `FN = 32` (`20` `INCIERTO` + `12` `RECHAZADO`) → **precisión de aprobación `82.24 %` (`88/107`)** y concordancia `65.54 %` (`97/148`).
- **3 causas raíz empíricas registradas en `MEMORIA_DISENO_OR27.md` (`#32`):** (1) bloqueo `(contrato) el corrector no admite rutas nuevas` en proyectos `cambios` sin archivo inicial de tests cuando `corregir()` intenta crear `test_*.py` (`7/11` turnos abortados); (2) pérdida de `persistencia.py` en `componentes` durante el delta incremental de `A4` Turno 2 (`3/3` repeticiones, pese a pasar `T1`, `T3` y `T4`); y (3) agotamiento del timeout cliente de `2,400 s` / desalineación de firmas en `N5` bajo 4 carriles concurrentes de Cloud Run.


## Iteración 15 Completada · Endurecimiento Adversario Integral, SQLite en Google Cloud Storage fuera de OneDrive y Cierre `OR27 v7.1.0` (`ADR-048`) · 28 de diciembre de 2026

- **Ejecución completa en 6 commits atómicos ([PLAN_ITERACION_15.md](PLAN_ITERACION_15.md), `0` modificaciones sobre `#empresas`):**
  1. **Bloque 1 (`P0` · `3ea9d2a`):** retiro total de aceptación `SHA-256 v1` sin llave en `event_log`, llave HMAC sellada en Windows DPAPI (`audit-hmac.dpapi`), inclusión de `seq` + `orden_tarea` en `hmac-v3` + ancla externa anti-truncamiento (`audit-anchors.json`); autenticación positiva obligatoria bajo `OR27_REQUIRE_AUTH=1` (sin bypass por CSRF), rotación CSRF, rechazo `?token=` en SSE, poda de cabeceras admin/VK en `:8766`, `expected_task_id` en `G2-UI`, `unshare(CLONE_NEWNET)` + retiro de `curl` en `or27-polyglot-runner`, `:cancel` en `finally` de Cloud Run Jobs, filtrado de dotfiles y retiro de `--trust-workspace` en `G2+`, entorno aislado en `mmx`/Blender y ampliación DLP L1 + SAST.
  2. **Bloque 2 (`P0/P1` · `390195b`):** cierre atómico de carrera `Cancelar -> Reanudar` (`409` con lease activo) + actualización de etapa sin pisar `flujo`/`generation` en `Selector` + fencing `lease_perdido` + preservación de `queued` al reconciliar + `spool.lock`; gate HITL de consenso por turno/ronda (`consenso-t{turno}-r{ronda}`) con desempate humano efectivo y check en UI; propagación de `codigos_causa` para reintentos durables; las **3 correcciones empíricas `#32`** (`corregir()` aceptando `fuentes` y nuevos `test_*.py`/`*.test.mjs`, preservación acumulativa de `componentes` en `informe.fusionar_valor`, y cancelación limpia de pool + timeout `300 s` de oráculo); veto `>= 3` aserciones AST no triviales + `.js/.jsx/.tsx` + DOM/WCAG + `ffprobe`; `contiene_sensibles=True` preventivo en PDFs escaneados + DLP L1 sobre OCR; y `schema_migrations` transaccional real (`0001..0007`).
  3. **Bloque 3 (`P1` · `b5473d3`):** `0` topes/umbrales/monedas fuera de `inventario/precios_modelos.json` con prueba AST ampliada a defaults, `.get(k, literal)` y kwargs; corrección de doble conteo `reasoning_output_tokens` en Codex, `gcp_bruto_usd = 0.0` en E2B, `ahorro_neto_real_usd` descontando suscripciones declaradas, reserva SQL transaccional única *fail-closed* (`connector_quota_reservations`) en los 11 conectores y aislamiento `tenant_id` transversal (FinOps, Memoria Episódica, conectores, ticket HMAC en `:8766` y anti-recursión HMAC en mutaciones `/api/*`).
  4. **Bloque 4 (`P1/P2` · `3e36c75`):** hermeticidad `100 %` (`OR27_TEST_HERMETIC=1`, `verificar_federacion_frontera::test_07` determinista), runner *fail-closed* ante `0` tests o `100 %` `skip`, oráculos `A1–A5` anti-placebo con matching bipartito por defecto, semillas E2E sobre `motor.dictaminar()` con intervalo Clopper-Pearson `95 %` (que detectaron y corrigieron además el contrato `aprobado` en `inspeccionar_html_dom_y_webgl`), `CSP` estricta en `:8765`, reparación de `#gobierno` (`/api/mcp/estado`, SLOs reales sin enmascarar errores HTTP), paginación de historial SSE y `node --test app/test_ui_helpers.mjs`.
  5. **Bloque 5 (`P2` · `8ec3737`):** `app/almacen/sqlite_gcs_sync.py` (instantáneas calientes `sqlite3.Connection.backup()` hacia `gs://or27-artefactos-14036266998/sqlite-sync/` con `SHA-256`, `PRAGMA quick_check` y bloqueo CAS `if_generation_match`, caché local activa fuera de OneDrive en `%LOCALAPPDATA%\OR27\datos` / `OR27_DATA_DIR` y detector de `.env.local` en OneDrive), verificación estricta de `$LASTEXITCODE` en `.ps1`, GC paginado Cloud Run + Neon + Upstash, `requirements.lock` + `requirements-extra.txt`, `app/conectores_comun.py` y job vivo `PostgreSQL 16 + pgvector` en GitHub Actions CI.
  6. **Bloque 6 (`P2/P3`):** sincronización `OR27 v7.1.0`, archivo de `PLAN_ITERACION_1..14` en `docs/planes_historicos/`, `ADR-048`, **Suite #56** `app/verificar_iteracion_15_adversaria.py` (`13/13` ataques adversarios), **`56/56` suites offline en verde** y push + validación de GitHub Actions CI en Ubuntu (con Postgres 16) y Windows.
