# OR27 · Intermediario de pruebas en Azure

Esta capa permite que el orquestador solicite ejecuciones aisladas sin entregar a los modelos credenciales de Azure. El piloto está acotado a `rg-or27-lab-centralus` en **Central US**, separado de los recursos de LabFrusco.

## Frontera de confianza

1. El modelo devuelve archivos y datos; no especifica imágenes, comandos, regiones, identidades, grupos de recursos, CPU ni memoria.
2. OR27 valida una operación permitida (`pruebas` u `oraculo`), empaqueta los archivos y solicita un trabajo al intermediario. Los nombres de oráculos y turnos pertenecen a un catálogo cerrado; el modelo no recibe esos archivos.
3. El intermediario obtiene tokens en memoria mediante una identidad de servicio propia. Los roles `Contributor` y `Storage Blob Data Contributor` están asignados únicamente sobre el grupo del piloto; `AcrPull` está limitado al registro del mismo grupo.
4. La entrada se sube a Blob Storage con OAuth. Una SAS de delegación de usuario, de solo lectura y 15 minutos de validez, se entrega como `secureValue` exclusivamente al contenedor de inicialización.
5. El inicializador extrae el proyecto en un volumen compartido. El contenedor de pruebas no tiene identidad administrada, IP pública, SAS, tokens ni variables `AZURE_`, `ARM_`, `MSI_` o `IDENTITY_`.
6. OR27 recupera los registros mediante Azure Resource Manager y elimina el grupo ACI y el blob de entrada. El modelo recibe resultados y un identificador opaco de trabajo.

El contenedor de pruebas usa `python:3.13-alpine` y arranca mediante `su nobody`, con UID/GID 65534, proyecto de solo lectura y `/tmp` separado. ACI Standard en Central US rechazó `runAsUser`, `readOnlyRootFilesystem` y `capabilities` en la comprobación real, por lo que la reducción de privilegios se efectúa en el arranque y el montaje de solo lectura se limita al proyecto. La operación de larga duración se divide en `solicitar()` y `esperar()`; el identificador y su estado se conservan en `datos/azure-trabajos/`.

## Protección de la credencial

El perfil `labfrusco.PublishSettings` es una credencial de publicación de App Service y no se utiliza para administrar este piloto. La identidad `or27-recursos-broker` se creó específicamente para OR27 con una credencial de un año.

El secreto se guarda en:

```text
%LOCALAPPDATA%\OR27\seguridad\azure-control-plane.dpapi
```

- Cifrado con Windows DPAPI, vinculado al usuario actual y una entropía específica de OR27.
- Escritura atómica y ACL limitada al usuario actual, administradores y SYSTEM.
- Fuera de OneDrive y del árbol del proyecto.
- `datos/azure-recursos.json` contiene configuración pública; `datos/azure-trabajos/` contiene estados y salidas, sin SAS ni secreto.
- Los adaptadores de modelos eliminan las variables de Azure y apuntan `AZURE_CONFIG_DIR` a una carpeta temporal vacía. Las sesiones de los propios proveedores de IA se conservan.

La frontera de los modelos es su perfil de CLI sin herramientas. Un proceso arbitrario que se ejecute con la misma cuenta de Windows comparte los permisos de esa cuenta; si en el futuro se permite ejecución arbitraria de herramientas del modelo, deberá aislarse con otra cuenta de Windows, AppContainer o una VM antes de considerarlo una frontera de seguridad del sistema operativo.

## Recursos y consumo

Recursos persistentes del piloto:

- Grupo `rg-or27-lab-centralus`.
- Cuenta StorageV2 Standard LRS y contenedor privado `trabajos`, sin acceso anónimo.
- Identidad de servicio con los tres roles descritos y ámbitos exclusivos al grupo y su registro.
- Azure Container Registry Basic, con el usuario administrador deshabilitado y la imagen Python importada mediante Azure.
- Presupuesto mensual de 50 USD con notificaciones al 50 %, 80 % y 100 %.

Cada ejecución crea un grupo ACI efímero de 1 vCPU y 2 GB, con `restartPolicy=Never`, y lo elimina al recoger el resultado. ACI usa la credencial de la identidad en `imageRegistryCredentials` para descargar la imagen privada; esa configuración no se copia a las variables de los contenedores.

El precio público consultado para ACI estándar en Central US es 0,0486 USD por vCPU-hora y 0,00533 USD por GB-hora: **0,05926 USD por hora** para el tamaño elegido, más ACR, Storage y operaciones. Los límites son una ejecución activa, quince minutos por trabajo de pruebas y 120 segundos de script/180 segundos de trabajo para cada oráculo, 500 archivos/5 MiB y 32 KiB de salida conservada. Ya no hay un cupo diario de trabajos.

**Estado temporal del control de gasto:** a petición del usuario, la consulta local a Cost Management está desactivada. Los nuevos trabajos ACI no comprueban el gasto antes de crearse y `azure_provision comprobar` valida el acceso y el presupuesto configurado sin devolver el gasto mensual. El presupuesto Azure de 50 USD conserva sus notificaciones; no hay una pausa local automática por importe mientras dure esta configuración.

Los métodos `ControlAzure.coste_mensual()` y `comprobar_presupuesto()` se conservan para el rediseño posterior de una consulta menos frecuente. Como comportamiento opcional, `OR27_AZURE_VERIFICAR_COSTE=1` vuelve a exigir una lectura válida antes de crear trabajos y pausa al llegar a 50 USD o si no puede obtenerla. Esa ruta reutiliza una lectura durante un máximo de diez segundos para evitar consultas duplicadas, respeta `Retry-After` y `x-ms-ratelimit-microsoft-costmanagement-clienttype-retry-after`, y realiza hasta seis intentos ante 429. Los datos de facturación pueden actualizarse con retraso, incluso cuando se active esa opción.

Los precios estimados de inferencia y el campo `costo_conocido` de las evaluaciones no forman parte del presupuesto Azure ni de las consultas de Cost Management. Esos importes, cuando el proveedor los devuelve, se conservan únicamente como trazabilidad histórica: `events.cost` y `captures.cost` asociados a `task_id` en la base local, y `modelos`, `llamadas`, `costo_conocido` y `costo_desconocido` por turno en los `resultado.json` de evaluación.

El archivo `%LOCALAPPDATA%\OR27\seguridad\ejecuciones.lock` coordina el turno entre el servidor y el ejecutor externo. Un proceso espera hasta 30 minutos cuando otro está utilizando el intermediario, y la limpieza general también exige ese turno. El bloqueo se libera al recoger el resultado o al cerrarse el proceso.

## Uso

Las dependencias actuales están declaradas en `requirements-azure.txt`:

```powershell
python -m pip install -r requirements-azure.txt
```

El aprovisionamiento usa una sola vez la sesión administrativa de Azure CLI y nunca imprime el secreto creado:

```powershell
python -X utf8 -B -m app.azure_provision aprovisionar
python -X utf8 -B -m app.azure_provision comprobar
python -X utf8 -B -m app.azure_recursos estado
python -X utf8 -B -m app.azure_recursos demo
```

Para ejecutar las pruebas de proyectos en Azure:

```powershell
$env:OR27_MOTOR_PRUEBAS = "azure"
python -m uvicorn app.server:app --host 127.0.0.1 --port 8765
```

Para usar Docker local en otra sesión:

```powershell
$env:OR27_MOTOR_PRUEBAS = "local"
```

La limpieza de recuperación elimina únicamente grupos ACI con las etiquetas `or27=pruebas` u `or27=oraculo`, y blobs del contenedor dedicado. Se rechaza si este proceso tiene un trabajo activo:

```powershell
python -X utf8 -B -m app.azure_recursos limpiar
```

## Pipeline build-v1 · en validación

`build-v1` separa la resolución de dependencias y las pruebas del productor/independiente en grupos ACI distintos. El resolver solo recibe `requirements.txt`, fija CPython 3.13 y Linux x86_64 con `uv pip compile`, genera un lock con hashes y publica `dependencias.zip` en un único blob. Cada runner recibe paquetes verificados por SHA-256, instala offline y ejecuta `compileall` y las pruebas. Productor e independiente no comparten suite, workspace ni share de evidencias.

La imagen se construye con ACR Tasks desde un contexto mínimo y se referencia por digest. El runner usa una subred delegada, NSG con denegación de Internet y excepciones para Storage/ACR de Central US. `/input` y `/wheelhouse` son inmutables; `/workspace` y `/tmp` son locales; `/output` usa una share Azure Files por ejecución. El código de pruebas termina con UID/GID 65534, `no_new_privs` y `CapEff=0`. El intermediario descarga JUnit, logs y `resultado.json` con SHA-256 antes de limpiar.

Para aplicaciones web Python con `app.py`, el manifiesto puede activar `arranque_web`. La aplicación debe aceptar `HOST`, `PORT` y `DB_PATH`; OR27 asigna `HOST=127.0.0.1`, un puerto libre y una SQLite temporal. El runner arranca `app.py`, espera readiness y detiene el proceso al finalizar. Las pruebas reciben `OR27_BASE_URL` y `OR27_DB_PATH`; la validación de suites independientes exige la URL compartida y rechaza `subprocess` para que no arranquen otro servidor. La salida del proceso se conserva en `servidor.log`, incluida en el catálogo cerrado de evidencias y en la interfaz. Un fallo de arranque se clasifica como `pruebas_fallidas` con `etapa=arranque`, puerto y log, no como `evidencia_invalida`.

El reporter `unittest` crea un `<testcase>` por éxito, fallo, omisión o error, incluidos `setUpClass`, `setUpModule`, importación y limpieza. Los atributos `discovered` y `executed` distinguen descubrimiento de ejecución; el intermediario vuelve a comprobar que esos contadores y los del supervisor coinciden.

Un `requirements.txt` vacío o con solo comentarios usa `sin_dependencias`, salvo que el framework sea `pytest`, que sí agrega su paquete. Un lock vacío y un wheelhouse vacío son válidos cuando no hay requisitos efectivos. El resolver solo se crea cuando el manifiesto indica `resolver_wheels`.

El descubrimiento `unittest` incluye archivos anidados como `tests/test_app.py` aunque la carpeta no tenga `__init__.py`, conservando paquetes y nombres de módulo únicos. La activación del arranque web considera tanto las rutas del plan como los archivos actuales del proyecto, para que turnos que solo modifican pruebas sigan arrancando `app.py`. Al reparar una suite, OR27 identifica el módulo que contiene el fallo —incluidas suites heredadas— y actualiza solo ese módulo con un nuevo hash.

Aprovisionamiento y activación:

```powershell
python -X utf8 -B -m app.azure_provision aprovisionar-build
$env:OR27_MOTOR_PRUEBAS = "azure"
$env:OR27_AZURE_PIPELINE = "build-v1"
python -m uvicorn app.server:app --host 127.0.0.1 --port 8765
```

`legacy` sigue siendo el valor predeterminado de `OR27_AZURE_PIPELINE` mientras se completa la validación. `datos/azure-recursos.json` conserva `build_v1.image` y `build_v1.subnet_id`, sin secretos. `requirements-azure.txt` incluye ahora `azure-storage-file-share` para recuperar evidencias.

Límites: 25 minutos por trabajo lógico (5 resolver y 10 por runner), 10 trabajos/día UTC, 500 archivos/5 MiB de proyecto, 100 MiB comprimidos/250 MiB extraídos para wheelhouse y 64 archivos/16 MiB de evidencias. Las pruebas independientes deben descubrir al menos un caso; cero pruebas, infraestructura incompleta o limpieza pendiente impiden aprobar. El resultado distingue fallos funcionales, ausencia de evidencia, dependencias no soportadas, errores de recolección e infraestructura.

## Comprobaciones

```powershell
python -X utf8 -B -m app.verificar_azure
```

Las regresiones cubren DPAPI, entorno de modelos, validación de rutas, contrato ACI/ACR, ausencia de credenciales en el contenedor principal, errores sin filtrar secretos, límites, resultados, limpieza y selección del motor. `demo` comprueba el aislamiento real. La batería opt-in siguiente ejerce además el motor completo con pruebas verdes, prueba roja y cero descubrimiento, sin iniciar Docker Desktop:

```powershell
python -X utf8 -B -m app.verificar_azure_real
python -X utf8 -B -m evaluacion.verificar_azure
python -X utf8 -B -m evaluacion.verificar_azure_real
```

La primera batería ejerce pruebas internas. La segunda valida el adaptador de oráculos sin consumo Azure y la tercera ejecuta controles externos N1 reales en ACI.

## Resultado verificado del piloto

- 24 regresiones locales del intermediario y 5 del adaptador de oráculos superadas.
- Demo ACI real superada: UID 65534, proyecto de solo lectura y ausencia de credenciales.
- Tres controles reales superados mediante `ejecucion.ejecutar_proyecto`: verde/aislamiento, rojo y cero pruebas.
- Cuatro controles N1, rechazo inicial y C5 con SQLite/migración superados mediante `OraculosAzure`.
- Identidad autenticada contra ARM; roles y ámbitos comprobados.
- Presupuesto y destinatario de las tres alertas comprobados.
- Limpieza previa a la batería: cero grupos, cero blobs y lista ACI vacía.
- Las comprobaciones previas a la batería no iniciaron Docker Desktop ni consumieron inferencia.

Fuentes: [contenedores de inicialización de ACI](https://learn.microsoft.com/en-us/azure/container-instances/container-instances-init-container), [referencia ACI YAML](https://learn.microsoft.com/en-us/azure/container-instances/container-instances-reference-yaml), [esquema ARM 2025-09-01](https://learn.microsoft.com/en-us/azure/templates/microsoft.containerinstance/2025-09-01/containergroups), [API de registros](https://learn.microsoft.com/en-us/rest/api/container-instances/containers/list-logs?view=rest-container-instances-2025-09-01), [SAS de delegación de usuario](https://learn.microsoft.com/en-us/rest/api/storageservices/create-user-delegation-sas), [autenticación ACI–ACR con service principal](https://learn.microsoft.com/en-us/azure/container-registry/container-registry-auth-aci) y [DPAPI CryptProtectData](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata).
