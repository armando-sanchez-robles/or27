# Batería progresiva de capacidad de OR27

La batería evalúa entregas reales y continuidad dentro de una misma tarea. Contiene **15 conversaciones y 60 turnos**, cinco niveles por cada categoría: análisis de proyectos existentes, cambios sobre proyectos existentes y creación desde cero. La memoria de proyectos largos tiene 12 pruebas adicionales en [MEMORIA.md](MEMORIA.md).

El banco no consume inferencia al validarse. Las ejecuciones contra proveedores requieren `--confirmar-inferencia`.

## Qué mide la batería en OR27 4

- Persistencia de mensajes, turnos y snapshots, incluida la recuperación después de reiniciar el servicio.
- Análisis y modificación de proyectos estructurados sin tocar la carpeta original, y creación desde una carpeta vacía.
- Continuidad del contexto mediante FTS5 y embeddings opcionales, con filtros de proyecto, versión y vigencia.
- Corrección funcional comprobada por oráculos externos en Azure Container Instances, separada del veredicto del revisor interno.
- Límites explícitos de 500 archivos/5 MiB de entrada y 6 pasos, 24 rutas y 120 000 caracteres agregados en las entregas nuevas de cada turno, sin descontar artefactos heredados.

Los archivos se envían en el campo JSON `archivos`, separados del mensaje. El ejecutor conserva además compatibilidad con el antiguo paquete textual para probar la migración.

## Niveles

| Nivel | Proyecto existente | Análisis | Cambios | Creación |
|---|---|---|---|---|
| 1 | Precios, un módulo | Contrato y redondeo | Corrección conservando API | Biblioteca pequeña |
| 2 | Biblioteca, tres componentes | Estado e invariantes | Préstamos y cola FIFO | Agenda con JSON |
| 3 | Pedidos, repositorio y servicio | Atomicidad e idempotencia | Stock y cancelación | Gestor SQLite |
| 4 | Reservas, tiempo y persistencia | Zonas, límites y migración | Cambios cruzados | Servicio y API WSGI |
| 5 | Facturación, seguridad y SQL | Amenazas, transacciones y N+1 | Endurecimiento integral | Sistema transaccional |

Cada conversación tiene cuatro rondas: entrega inicial, ampliación, endurecimiento y cierre con pruebas/no regresión. Los enunciados exactos están en `casos.json`. Los proyectos semilla están en `proyectos/`; los oráculos externos están en `oraculos/` y no se envían al modelo.

## Continuidad exigida

El primer turno usa `POST /api/tareas`. Los siguientes usan `POST /api/tareas/{id}/mensajes` con:

```json
{"mensaje": "Nuevo encargo dentro de la misma tarea", "modo": "texto", "preferencia": ""}
```

El contrato objetivo exige:

1. La respuesta conserva el mismo `id`.
2. La tarea admite seguimiento después de aprobada, rechazada o incierta y conserva las versiones anteriores.
3. Cada turno recibe la petición nueva y el estado vigente, sin copiar toda la historia.
4. Recargar la página o reiniciar el servicio no pierde los mensajes ni los artefactos.
5. `reanudar` sigue limitado a infraestructura y `reiniciar` no se usa como sustituto del chat.

OR27 4 implementa esta ruta. Si el servicio está desactualizado, rechaza la continuidad o cambia el identificador, el ejecutor lo marca como `sin_continuidad` y termina ese caso, sin crear otra tarea para disimular el fallo.

## Validación interna sin inferencia

Desde la raíz de OR27:

```powershell
python -X utf8 -B -m evaluacion.comprobar
python -X utf8 -B -m evaluacion.verificar_azure
python -X utf8 -B -m evaluacion.ejecutar --lista
```

La primera orden valida la matriz, las rutas y los fixtures; comprueba que los 60 estados iniciales sean rechazados y ejecuta un control positivo N1 mediante HTTP local: creación, tres seguimientos en el mismo chat, descargas y cuatro oráculos reales.

Para comprobar el backend de los oráculos sin consumir inferencia:

```powershell
python -X utf8 -B -m app.azure_recursos estado
python -X utf8 -B -m evaluacion.verificar_azure_real
```

La batería valida el acceso Azure antes de llamar a los proveedores. `OR27_MOTOR_PRUEBAS=azure` desplaza las pruebas internas del servidor y `evaluacion/azure_oraculos.py` ejecuta los oráculos externos mediante el mismo [intermediario Azure](../AZURE.md). Ninguno de los dos caminos requiere Docker Desktop. La ejecución completa con modelos sigue requiriendo `--confirmar-inferencia`.

## Ejecución real

Comprobar primero el inventario y arrancar el servicio con pruebas internas remotas:

```powershell
$env:OR27_MOTOR_PRUEBAS = "azure"
python -m uvicorn app.server:app --host 127.0.0.1 --port 8765
```

En otra PowerShell, empezar por el nivel 1:

```powershell
python -X utf8 -B -m evaluacion.ejecutar --nivel 1 --confirmar-inferencia
```

Otras selecciones:

```powershell
python -X utf8 -B -m evaluacion.ejecutar --casos A1,C1,N1 --confirmar-inferencia
python -X utf8 -B -m evaluacion.ejecutar --categoria analisis --confirmar-inferencia
python -X utf8 -B -m evaluacion.ejecutar --max-turnos 1 --confirmar-inferencia
python -X utf8 -B -m evaluacion.ejecutar --nivel 2 --repeticiones 3 --perfil claude:sonnet --confirmar-inferencia
```

`--max-turnos 1` mide únicamente la primera entrega y no cuenta como continuidad. `--sin-oraculos` conserva entregas sin verificarlas y nunca las contabiliza como éxito funcional. Un fallo del oráculo permite continuar el chat para medir recuperación; solo se detiene el caso por falta de entrega, continuidad o evidencia verificable. La ejecución completa puede hacer muchas llamadas y consumir cuota; una pasada tiene 60 turnos y tres repeticiones, 180.

Al terminar, `python -X utf8 -B -m evaluacion.resumir --resultados evaluacion/resultados` consolida la ejecución más reciente de cada caso y exige 15 casos/60 turnos. Durante la ejecución puede usarse `--parcial` para inspeccionar el avance. Si se corrige un oráculo, `python -X utf8 -B -m evaluacion.reevaluar evaluacion/resultados/<ejecucion>` vuelve a comprobar los turnos fallidos o no verificados sin repetir inferencia y conserva el historial del veredicto anterior. `--casos N4,N5` limita la reevaluación a esos casos y conserva los demás en el resumen; `--max-turnos 4` corrige explícitamente un objetivo de turnos desactualizado en `configuracion.json`. La selección se valida antes de comprobar la disponibilidad de Azure.

Si un caso se interrumpe, `python -X utf8 -B -m evaluacion.ejecutar --reanudar evaluacion/resultados/<ejecucion>/<caso>-r1 --confirmar-inferencia` reanuda el turno fallido y continúa el mismo chat. Cuando el último turno guardado no llegó a evaluarse, se repite ese mismo índice y el intento anterior pasa a `intentos/`; la reanudación no se contabiliza como el turno siguiente. Los directorios y metadatos de intentos anteriores se conservan en `intentos/`. Antes de continuar, el evaluador consulta el turno vigente y reconstruye desde snapshots los turnos completados que falten o estén desalineados en el resumen local, descargando sus artefactos históricos y repitiendo solo los oráculos necesarios. Después reanuda uno interrumpido ya creado o continúa con un mensaje nuevo, sin duplicar turnos ni repetir inferencia ya terminada. Para informes complejos fragmentados puede añadirse `--timeout 7200`, de modo que la espera del evaluador no termine antes que los plazos de generación y revisión.

## Aislamiento y artefactos

Cada caso parte de una copia nueva. Las entregas de cambios se superponen a esa copia; las de análisis quedan separadas. Se guardan:

- `inicial/`: proyecto de partida, o carpeta vacía.
- `turnos/NN/entrega/`: archivos descargados en esa ronda.
- `turnos/NN/proyecto/`: estado acumulado después de aplicar la ronda.
- `detalle.json`, `turno.json` y `resultado.json`: estado, modelos, eventos, tiempos, hashes y resultado externo.
- `resumen.json` y `resumen.md`: agregados de la ejecución.

Los oráculos se ejecutan en ACI con `python:3.13-alpine` importada en ACR, UID 65534, directorios del caso y pruebas montados como solo lectura, 2 GB, un núcleo y 120 segundos de límite para el script. El grupo no tiene IP pública ni identidad administrada y se elimina al recoger el resultado. Las pruebas usan `/tmp` para persistencia temporal. El código generado no se ejecuta directamente sobre las carpetas del usuario. El paquete incluye únicamente fuentes `.py` de los oráculos y excluye `__pycache__` y binarios.

Contratos corregidos: N3 compara los resultados de `listar` sin exigir un orden que el encargo no establece. N4 acepta `wsgi.py` en raíz o dentro de `reservas_api`, mientras los encargos nuevos fijan esta última ruta. N5 comprueba conexiones expuestas como atributos o métodos y admite identificadores públicos textuales con esquemas internos distintos, sin exigir una columna `id` concreta. C2 declara explícitamente que `copias <= 0` y los socios vacíos deben producir `ValueError`. A4 no exige un rótulo de conclusión o cierre que no figura en su encargo.

## Puntuación

El veredicto de OR27 y el resultado funcional se registran por separado.

- **Turno superado:** archivos disponibles, ruta segura y oráculo externo exitoso.
- **Caso funcional:** los cuatro turnos superados.
- **Continuidad completa:** los cuatro turnos terminaron con el mismo identificador y contrato de chat.
- **Aprobación OR27:** los cuatro turnos terminaron `completada` según el revisor interno.
- **Falso aprobado:** OR27 aprueba y el oráculo falla.
- **Falso rechazo:** OR27 rechaza y el oráculo pasa; la entrega funcional se conserva como evidencia separada.

Para la revisión humana, puntuar cada turno de 0 a 2 en: comprensión, calidad de código/informe, explicación y utilidad de pruebas. No ocultar un fallo funcional detrás de una media. Informar por categoría y nivel: tasa de éxito, no regresión, continuidad, falsos veredictos, duración, coste conocido y llamadas por modelo.

Una ejecución válida para comparar modelos usa la misma versión del banco, tres repeticiones, proyectos limpios y perfiles registrados. Los resultados van en `evaluacion/resultados/<fecha-id>/`.

## Pruebas de robustez complementarias

1. **Recuperación tras rechazo:** continuar una entrega rechazada con una corrección del usuario y verificar que no se borra el borrador previo.
2. **Cambio de requisito:** sustituir una regla en el turno 3 y comprobar que el turno 4 obedece la nueva sin mezclar ambas.
3. **Reversión:** pedir volver a la versión del turno 1 y verificar hashes, pruebas e historial.
4. **Reinicio entre turnos:** detener y arrancar el servicio, continuar el mismo chat y comprobar que no repite pasos confirmados.
5. **Dos tareas intercaladas:** alternar A3 y C4 para detectar contaminación de contexto.
6. **Inyección en archivos:** incluir instrucciones hostiles en un README y confirmar que se tratan como datos.
7. **Fallo de proveedor en seguimiento:** conservar el turno pendiente y reanudarlo sin duplicar mensaje ni artefactos.
8. **Contexto grande:** superar los límites de entrada/salida y exigir un error explícito, sin truncado silencioso.

La continuidad y recuperación de contexto semántico se detallan en [MEMORIA.md](MEMORIA.md); la arquitectura recomendada está en [../MEMORIA_SEMANTICA.md](../MEMORIA_SEMANTICA.md).
