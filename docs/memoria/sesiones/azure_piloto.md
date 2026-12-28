# Historial de sesiones · Piloto Azure (retirado)

> Parte de la memoria viva de OR27. Índice: [MEMORIA_DISENO_OR27.md](../../../MEMORIA_DISENO_OR27.md).

## Intermediario Azure · piloto completado

Se creó y verificó una capa de ejecución remota para pruebas de proyectos, sin entregar claves de Azure a los modelos. La guía es [AZURE.md](../../../AZURE.md) y el análisis completo está en la sección 11 de [Analisis_orquestador_2026-12-14.md](../../../Analisis_orquestador_2026-12-14.md).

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
