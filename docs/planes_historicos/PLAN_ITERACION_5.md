# OR27 · Iteración 5 · MVP remoto de builds y pruebas en Azure

## Estado

**Completada.** Las fases 0–7 están implementadas y verificadas. El intermediario, el runner, el resolver y la aceptación real funcionan en Azure: productor histórico 28/28, independiente 4/4, aislamiento, cero pruebas, dependencia no soportada y limpieza final. La expectativa independiente se ajustó con aprobación del usuario para comprobar unicidad de IDs entre productos vigentes, sin exigir reutilización ni crecimiento concreto; la app histórica no fue modificada. `build-v1` queda disponible de forma explícita y `legacy` se conserva como rollback.

## 1. Objetivo

Implementar un ejecutor remoto y aislado de builds y pruebas para aplicaciones Python generadas por OR27, capaz de resolver dependencias controladas, ejecutar `pytest` y `unittest`, recuperar evidencias verificables y decidir el estado de la tarea sin confundir fallos de infraestructura con pruebas rojas.

El primer caso de aceptación será la app Flask de la tarea `20261218-175900-5396c6da5a`: dependencias instaladas, pruebas del productor ejecutadas, verificación independiente ejecutada, servidor arrancado, CRUD comprobado y artefactos recuperados antes de aprobar.

## 2. Alcance del MVP

Incluye:

- Un único perfil de ejecución Linux x64 basado en `python:3.13-slim` y publicado en ACR mediante digest.
- Proyectos con `requirements.txt`, pruebas `pytest` o `unittest`, SQLite y comprobaciones HTTP en loopback.
- Resolución de dependencias a wheels con versiones transitivas y hashes; instalación posterior sin índice ni red general.
- `/input` inmutable, `/workspace` escribible y `/output` destinado únicamente a evidencias.
- Validación sintáctica con `compileall`, pruebas del productor y suites independientes actuales.
- JUnit XML, logs, `resultado.json`, manifiesto SHA-256 y descarga de artefactos declarados.
- Clasificación estructurada de éxito, pruebas rojas, ausencia de pruebas, dependencia no soportada, error de infraestructura, timeout y error de recolección.
- Limpieza de grupos ACI, blobs y recursos compartidos, incluida reconciliación posterior a errores.
- Integración con los quality gates existentes y visibilidad del motor y resultado en la tarea.

Queda fuera:

- Node, frontend con `npm`, .NET, imágenes multiarquitectura y paquetes que exijan compilar código nativo.
- `pyproject.toml`, editables, dependencias VCS/URL/local, sdists y scripts de instalación arbitrarios.
- Docker-in-Docker, socket Docker, builds de imágenes de las apps generadas y despliegues.
- Preview environments públicos, Testcontainers generalizado y servicios externos distintos de SQLite/loopback.
- Agentes persistentes, AKS, Container Apps Jobs, RBE, warm pools y caché compartida.
- SLSA, Sigstore, OPA, GitOps, DAST/IAST y despliegue automático.

Estas exclusiones deben producir errores explícitos de capacidad no soportada, no intentos alternativos de instalación.

## 3. Arquitectura propuesta

```text
OR27 / motor
  │ valida proyecto, crea manifiesto y calcula hashes de entrada
  ▼
Intermediario Azure
  │
  ├─ Blob <job>/productor.zip e independiente.zip ─────────┐
  │                                                       │
  ├─ ACI resolver                                         │
  │  - recibe solo requirements                           │
  │  - genera lock y descarga wheels                      │
  │  - escribe Blob <job>/dependencias.zip con SAS        │
  │    limitada a ese único blob                          │
  │                                                       │
  ├─ valida contenido y SHA-256 de ambos paquetes         │
  │                                                       │
  ├─ ACI runner del productor ◄───────────────────────────┤
  │  - init descarga y verifica proyecto + dependencias   │
  │  - instala offline, compila y ejecuta pytest/unittest │
  │                                                       │
  ├─ ACI runner independiente ◄───────────────────────────┘
  │  - repite desde entradas limpias                      │
  │  - añade solo las suites independientes               │
  │  - ejecuta unittest y el harness CRUD                 │
  │                                                       │
  └─ Azure Files <job>: una share /output por cada runner
                            │
                            ▼
OR27 valida resultados del supervisor, rutas, tamaños y hashes;
guarda evidencias en la tarea y limpia/reconcilia todos los recursos
```

### 3.1 Transporte y montajes

El proyecto y las dependencias **no comparten las shares de evidencias**. Se intercambian como paquetes Blob cuyo contenido queda fijado por SHA-256 antes de crear cada runner:

- `productor.zip` e `independiente.zip`: OR27 crea un paquete por ejecución y calcula sus hashes por separado. Solo el paquete independiente incluye las suites de aceptación.
- `dependencias.zip`: contiene `requirements.lock` y el wheelhouse; el resolver no recibe ningún otro archivo del proyecto. Si no hay requirements, OR27 genera un paquete vacío determinista y se omite el grupo resolver.
- El resolver recibe una SAS de escritura para un único blob de dependencias. Nunca recibe credenciales administrativas ni una SAS de escritura general.
- Tras eliminar el resolver, OR27 descarga, inspecciona sin ejecutar y calcula SHA-256 de ambos paquetes. Los init containers solo aceptan contenido cuyo hash coincide con el registrado; las SAS de lectura son específicas y temporales.
- La suite independiente solo se añade al paquete de la ejecución independiente. El productor no la recibe y no comparte workspace con ella.

Layout único en cada runner:

| Ruta | Contenido y tecnología | Acceso del código de pruebas |
|---|---|---|
| `/input` | Proyecto extraído por init en volumen local | Solo lectura |
| `/wheelhouse` | Lock y wheels extraídos por init en volumen local | Solo lectura |
| `/workspace` | Copia de trabajo en `emptyDir`; SQLite reside aquí | Escritura |
| `/tmp` | Temporales en `emptyDir` acotado | Escritura |
| `/output` | Evidencias en una share Azure Files exclusiva de esa ejecución, distinta para productor e independiente | Escritura limitada por cuota |

`/workspace` y SQLite no se ubican sobre SMB. El init prepara `/input` y `/wheelhouse`; el entrypoint copia el proyecto a `/workspace`, aplica propietarios y permisos en almacenamiento local y solo entonces desciende de privilegios. No se depende de `chown` o `chmod` sobre Azure Files.

Azure Files exige iniciar el contenedor de montaje como root. El entrypoint controlado usará `setpriv` para fijar UID/GID 65534, limpiar grupos, activar `no_new_privs` y descartar capabilities antes de `exec`. Fase 0 debe verificar `CapEff=0` y que `nobody` puede escribir en `/output`; nunca se ejecuta el proyecto como root.

### 3.2 Flujos de red e identidad

- **OR27→Azure ARM/Storage:** usa exclusivamente la identidad protegida del intermediario. Los cuerpos ARM crudos no se persisten.
- **OR27→resolver:** envía únicamente requirements validados y una SAS de escritura para `dependencias.zip`. El resolver puede acceder al índice de paquetes autorizado y a ese blob; no recibe fuentes, tests, prompts ni claves de modelos.
- **Resolver→Storage:** usa el endpoint de red de la cuenta con contenedor privado, sin acceso anónimo y con SAS específica. Por ello el MVP no limita la cuenta únicamente a la subred del runner. Si se exige Storage totalmente privado, hará falta una segunda subred con salida controlada y su propia evaluación de coste; no se trasladará el resolver al host de OR27.
- **Init→Storage:** descarga proyecto y dependencias mediante SAS de lectura específicas. El runner usa una subred delegada con service endpoint Storage.
- **Plataforma ACI→ACR:** conserva `imageRegistryCredentials` con la entidad de servicio actual y rol `AcrPull`, sin habilitar admin user ni crear un token scope-map. Las credenciales se usan en el plano de control y no se copian a variables del runner.
- **Runner→red externa:** un NSG asociado a la subred deniega `Internet` por defecto y permite únicamente los destinos regionales imprescindibles de Storage y, si la prueba de pull lo requiere, Azure Container Registry. El grupo no tiene IP pública ni identidad administrada asignada.
- **Runner→metadatos:** la defensa contractual es la ausencia de identidad; se comprueba realmente que el endpoint no emite tokens. No se supone que una regla NSG, por sí sola, filtre todas las IP internas de plataforma.

La excepción de red a service tags regionales puede permitir conexiones con otras cuentas del servicio. El runner carece de credenciales para autorizar escrituras, pero una URL firmada introducida deliberadamente en el código sería un riesgo residual. Se documentará y se probará; no se afirmará que el service tag equivale a una lista privada de destinos.

### 3.3 Límites de plataforma y compatibilidad

- El runner y la imagen base se identifican por digest. ACR Basic se conserva si Fase 0 demuestra pull y autenticación desde la subred.
- No se añaden NAT Gateway, Azure Firewall, VM ni AKS en el MVP. Los pull de ACR, DNS, service endpoints y permisos se validan antes de implementar el resto.
- Producto e independiente usan grupos y workspaces separados. Se acepta el coste de arranque adicional para no compartir estado ni exponer la suite independiente al productor.
- Cada grupo usa como máximo 1 vCPU y 2 GB. El proyecto conserva 500 archivos/5 MiB; el wheelhouse queda limitado a 100 MiB comprimidos y 250 MiB extraídos; las evidencias se limitan a 64 archivos, 4 MiB por archivo y 16 MiB agregados.
- Cada trabajo lógico tiene presupuesto global de 25 minutos: hasta 5 para resolver y 10 para cada runner, incluidos arranque y recolección. Con la tarifa ACI documentada de 0,05926 USD/hora, el máximo estimado es 0,025 USD de cómputo por tarea, más Storage y transacciones. Es un límite de uso, no un corte de facturación.
- El límite inicial es de 10 trabajos lógicos por día UTC, con el bloqueo actual de una ejecución activa. Los tiempos y costes reales se registran por tarea; el presupuesto mensual de 50 USD conserva sus alertas.
- El pipeline actual queda disponible como `legacy` hasta completar la aceptación real; no hay fallback automático de Docker a Azure ni cambio silencioso de motor.

## 4. Contratos que se implementarán

### 4.1 Manifiesto de ejecución v1

Será JSON generado y validado por OR27; no aceptará comandos shell del modelo.

```json
{
  "version": 1,
  "perfil": "python-3.13-slim",
  "dependencias": {
    "archivo": "requirements.txt",
    "modo": "resolver_wheels"
  },
  "build": {"compileall": true},
  "pruebas": {
    "framework": "pytest",
    "patron": "test*.py",
    "minimo": 1
  },
  "salidas": ["resultado.json", "junit.xml", "pruebas.log", "build.log"],
  "limites": {
    "segundos": 600,
    "archivos": 500,
    "bytes_proyecto": 5242880,
    "bytes_dependencias_comprimidas": 104857600,
    "bytes_dependencias_extraidas": 262144000,
    "archivos_evidencias": 64,
    "bytes_por_evidencia": 4194304,
    "bytes_evidencias": 16777216
  }
}
```

Reglas:

- `framework` solo admite `pytest` o `unittest`; la verificación independiente siempre fuerza `unittest` y `or27*_verificacion.py`.
- El selector de framework será determinista: configuración o imports de pytest; ausencia de estos selecciona unittest; una ambigüedad no resoluble se devuelve como error de contrato.
- Solo se admiten rutas de salida del catálogo. El producto no puede elegir subir archivos arbitrarios.
- `requirements.txt` se valida antes de resolver: se rechazan URLs, rutas locales, editables, VCS, opciones de índice ajenas y referencias directas no admitidas.
- Si no existe `requirements.txt`, se usa únicamente el entorno aprobado y se omite el grupo resolver. Un archivo vacío o con solo comentarios sigue el mismo camino, salvo que `pytest` agregue su paquete. Un lock sin requisitos efectivos y un wheelhouse vacío son válidos.
- `unittest` descubre pruebas anidadas aunque su carpeta no tenga `__init__.py`. La activación web usa el plan y los archivos actuales del proyecto, de modo que una corrección limitada a pruebas no desactive el servidor. Al reparar una suite independiente, se actualiza solo el módulo que contiene el fallo, también cuando pertenece a un turno anterior.
- Todo trabajo con dependencias vuelve a descargar y verificar su wheelhouse. Un lock válido puede evitar la recompilación del grafo, pero no omite la descarga ni la verificación. No se reutilizan locks ni wheelhouses entre trabajos en el MVP.
- El intérprete CPython 3.13 y la plataforma Linux x86_64 compatible con la imagen se fijan explícitamente al compilar y descargar; no se hereda la plataforma del host que ejecuta uv o pip.
- Los límites efectivos son los menores entre manifiesto y límites del intermediario; el modelo no puede ampliarlos. Wheelhouse se valida por bytes comprimidos y extraídos; evidencias por cantidad, tamaño individual y total. El exceso se rechaza antes de ejecutar o descargar.
- El CRUD no forma parte del contrato genérico. El MVP conserva el harness histórico `tareas/20261218-175900-5396c6da5a/verificacion/turno-1-or27_verificacion.py` como control de compatibilidad. En las aplicaciones web nuevas, el manifiesto `arranque_web` fija `app.py`, `HOST`, `PORT` y `DB_PATH`; el runner asigna un puerto libre, arranca y detiene el servidor, y expone `OR27_BASE_URL` y `OR27_DB_PATH` a las pruebas. La suite no arranca procesos propios y `servidor.log` forma parte del catálogo cerrado. No se aceptan entrypoints, comandos o endpoints arbitrarios del modelo.

### 4.2 Resultado estructurado

Se conservan `ok`, `salida`, `error` y `motor` para compatibilidad y se añaden:

```json
{
  "categoria": "exito",
  "fase": "terminado",
  "trabajo_id": "<id opaco>",
  "framework": "pytest",
  "pruebas_descubiertas": 7,
  "pruebas_ejecutadas": 7,
  "pruebas_fallidas": 0,
  "build_ok": true,
  "supervisor_ok": true,
  "manifiesto_sha256": "<sha256 del contrato de ejecución>",
  "proyecto_sha256": "<sha256 del paquete de entrada>",
  "dependencias_sha256": "<sha256 del paquete verificado>",
  "imagen_digest": "<digest del runner>",
  "evidencias": [],
  "limpieza": "terminada"
}
```

Categorías y mapping:

| Categoría | `ok` | Significado |
|---|---:|---|
| `exito` | `true` | Build correcto, mínimo de pruebas ejecutado, cero fallos, evidencias válidas y limpieza resuelta |
| `pruebas_fallidas` | `false` | La ejecución fue válida y hay fallos funcionales |
| `build_fallido` | `false` | La validación de build falló en un entorno válido |
| `sin_pruebas` | `null` | No hay evidencia ejecutable suficiente |
| `contrato_invalido` | `null` | Manifiesto o entrada incompatible antes de ejecutar |
| `dependencia_no_soportada` | `null` | Requiere sdist, URL, editable, compilación nativa u otra capacidad excluida |
| `infraestructura` | `null` | ACI, ACR, Storage, credenciales, red o proveedor no disponibles |
| `timeout` | `null` | Se agotó el presupuesto temporal sin resultado concluyente |
| `error_recoleccion` | `null` | Storage o la descarga de evidencias no están disponibles; el resultado funcional puede existir, pero no está recuperado |
| `evidencia_invalida` | `null` | JUnit/artefactos ausentes, malformados, discrepantes con el supervisor o fuera de política |

Una instalación offline que falla por una wheel ausente o incompatible se clasifica `dependencia_no_soportada`; un fallo técnico después de validar lock, wheelhouse e imagen se clasifica `infraestructura`. Un conflicto de `pip check` entre requisitos se clasifica `dependencia_no_soportada`.

Una limpieza pendiente deja `estado=terminado_con_limpieza_pendiente` y `ok=null`, conservando por separado el resultado funcional. Solo la reconciliación exitosa puede cerrar ese resultado. Para no repetir una ejecución verde se exige un estado terminal persistido por el supervisor confiable y coincidencia de hashes de proyecto, manifiesto, dependencias e imagen; un JUnit aislado nunca es suficiente.

### 4.3 Manifiesto y modelo de confianza de evidencias

Cada archivo descargado registra ruta relativa, tamaño y SHA-256. Antes de descargar se validan cantidad, tamaño individual y agregado; después OR27 vuelve a calcular hashes, valida nuevamente las rutas y nunca ejecuta el contenido. Las evidencias se guardarán en `tareas/<id>/pruebas/artefactos/<job>/` y su manifiesto se añadirá a `flujo.pruebas` o `flujo.pruebas_independientes`.

El supervisor `ejecutar.py` es un proceso controlado por OR27, externo al proceso de pytest/unittest. Registra inicio y fin de fases, códigos de salida, timeouts, framework y número de pruebas; escribe `resultado.json` después de cerrar el grupo de procesos de la suite. Una discrepancia entre supervisor, JUnit y logs se clasifica `evidencia_invalida`.

JUnit y los artefactos son evidencias diagnósticas producidas en un entorno que ejecuta código no confiable: pueden ser manipulados. Los hashes demuestran integridad durante transporte, no veracidad. La aprobación exige supervisor íntegro, ejecución independiente separada y el harness CRUD controlado; esos controles mitigan, pero no eliminan, la posibilidad de código hostil.

Todo resultado reutilizable queda vinculado a SHA-256 del manifiesto, del proyecto, del paquete de dependencias y del digest de la imagen, además del estado terminal del supervisor persistido por el intermediario. Si alguno cambia, se repite el trabajo completo.

## 5. Invariantes de seguridad

- El modelo no elige imagen, comandos, red, identidad, recursos, SAS ni destinos de salida.
- El resolver no recibe el código del proyecto. Los init containers solo reciben SAS temporales y específicas de lectura/escritura según su fase; el contenedor que ejecuta el proyecto no recibe credenciales Azure ni de modelos en variables de entorno, archivos o servicios localhost.
- La autenticación ACR se limita al plano de control mediante la entidad `AcrPull` existente; el usuario admin queda deshabilitado. No se ejecuta el resolver en el host que custodia OR27.
- No se registran cuerpos ARM crudos. Antes de persistir o mostrar cualquier respuesta se aplica redacción estructural y por allowlist a `storageAccountKey`, `clientSecret`, contraseñas ACR, connection strings, SAS, `secureValue`, tokens y variantes de nombre.
- El runner usa UID/GID 65534 tras preparar montajes locales, con grupos limpios, `no_new_privs`, capabilities descartadas, sin socket Docker ni API privilegiada escuchando en localhost.
- `/input` y `/wheelhouse` son inmutables; la app solo escribe en `/workspace`, `/tmp` y `/output`. SQLite permanece en almacenamiento local.
- La red de pruebas se valida con intentos reales de conexión externa y al servicio de metadatos; no se declara aislada solo por la plantilla ARM o por no tener IP pública.
- Solo wheels y hashes. Cualquier bypass de `--only-binary`, `--require-hashes`, plataforma explícita o validación de requirements cancela el trabajo. Los hashes garantizan consistencia entre resolver y runner, no que un paquete sea legítimo o esté aprobado.
- Los artefactos se consideran hostiles: sin `..`, rutas absolutas, enlaces, duplicados case-insensitive ni archivos fuera del catálogo; se validan cantidad y tamaños antes de descargar.
- El supervisor controla y cierra el grupo de procesos de las suites; JUnit por sí solo no acredita éxito. Productor e independiente no comparten suite, workspace ni resultados.
- Una ejecución lógica mantiene el bloqueo durante resolve, runners, recolección y limpieza.
- Los grupos ACI usan etiqueta `or27=build-test-v1`; blobs y shares usan prefijos deterministas con el ID del trabajo y metadatos equivalentes. La reconciliación no depende de etiquetas inexistentes en shares ni borra recursos ajenos o trabajos activos.

## 6. Fases de implementación

### Fase 0 · Baseline y puerta técnica de Azure

Trabajo local previo, sin ejecutar el proyecto en el host:

1. Ejecutar las regresiones actuales y registrar el punto de partida.
2. Congelar la app y suite independiente de `20261218-175900-5396c6da5a` como fixture de aceptación, sin volver a generarlas.
3. Documentar el modelo de amenazas, el tope de uso de 25 minutos por tarea y el límite inicial de 10 trabajos/día en `AZURE.md`.
4. En un directorio temporal y solo con los requirements históricos, comprobar `uv pip compile` con hashes, CPython 3.13 y plataforma Linux x86_64 explícitos, seguido de descarga `--only-binary=:all:`. Validar que los mismos wheels se instalan en la imagen slim elegida. Este dry-run no adopta el host como arquitectura de ejecución.

Prueba técnica pequeña en Azure, que requerirá autorización expresa y un tope de gasto acordado antes de crear recursos:

1. Fijar digest de `python:3.13-slim`, importarlo en ACR y comprobar pull con la entidad `AcrPull` actual desde la subred prevista, incluyendo DNS/TCP/HTTP y sin admin user.
2. Crear temporalmente VNet/subred, NSG con denegación `Internet`, service endpoint Storage y una share exclusiva para evidencias.
3. Ejecutar la cadena mínima: resolver recibe solo requirements y publica `dependencias.zip`; init valida hashes; runner instala offline y escribe `/output`.
4. Comprobar `/input` y `/wheelhouse` RO, `/workspace` local escribible, escritura de `nobody` en la share, `chown` solo local, UID/GID, grupos, `no_new_privs` y `CapEff=0`.
5. Comprobar bloqueo real de Internet y ausencia de token en metadatos, manteniendo los flujos Storage/ACR necesarios. No dar por filtradas las IP de plataforma solo por una regla ARM.
6. Verificar timeout con borrado forzado, lectura de evidencias antes de limpieza y reconciliación por IDs/prefijos.
7. Registrar tiempos y coste. Si Azure Files no satisface los invariantes, evaluar un recolector sin API escuchando y con SAS de un único blob; no bajar los requisitos silenciosamente ni mover el resolver al host.

**Aceptación/go:** la topología mínima demuestra pull ACR, todos los flujos Storage, resolve, ejecución offline, permisos RO/RW, UID/capabilities finales, exportación sin credenciales en el runner y limpieza completa. Cualquier supuesto no comprobado queda pendiente y bloquea las fases posteriores.

**No-go/rediseño:** si la única ruta disponible exige pruebas como root, salida general a Internet en el runner, credenciales en el contenedor de pruebas o aceptación de evidencias/limpieza incompletas. La alternativa de red o exportación queda escrita antes de continuar.

### Fase 1 · Contratos, selección de framework y taxonomía

Archivos: nuevo `app/ejecucion_contratos.py`, `app/ejecucion.py`, `app/motor.py`, `app/verificacion.py` y regresiones en `app/verificar_azure.py`/`app/verificar_v4.py`.

1. Implementar esquema cerrado del manifiesto, detección de framework y normalización de resultados.
2. Añadir `OR27_AZURE_PIPELINE=legacy|build-v1`, con `legacy` inicial. `OR27_MOTOR_PRUEBAS` conserva su significado y el motor elegido aparece en cada resultado.
3. Mantener compatibilidad con los oráculos `pruebas` y `oraculo` actuales.
4. Corregir el registro de eventos para que `ok=null` no aparezca como ejecución correcta.
5. Añadir validación JUnit con tamaño máximo, rechazo de DTD y conteo de tests/fallos. Pytest usará su reporter nativo dentro de la venv del proyecto; para unittest se implementará en `ejecutar.py` un reporter pequeño basado solo en stdlib, evitando conflictos de versiones con paquetes del proyecto.

**Aceptación:** pruebas unitarias para cada categoría, frameworks ambiguos, cero tests, JUnit inválido y compatibilidad de resultados antiguos.

### Fase 2 · Imagen, supervisor y runner Python

Archivos nuevos propuestos: `runner/python/Dockerfile`, `runner/python/ejecutar.py`, `runner/python/requirements-tools.txt`; cambios en `app/azure_provision.py`.

1. Fijar digest de la imagen base `python:3.13-slim` y de todas las herramientas. Instalar pip y uv con hashes; pytest se instala desde el lock de cada proyecto, y unittest usa el reporter stdlib del supervisor.
2. Construir mediante ACR Tasks desde fuentes controladas por OR27 y guardar el digest final en configuración pública.
3. Implementar `/input` y `/wheelhouse` RO, `/workspace` y `/tmp` locales escribibles y `/output` en Azure Files. Copiar fuentes al workspace y aplicar permisos solo en almacenamiento local.
4. Usar `setpriv` para fijar UID/GID 65534, limpiar grupos, activar `no_new_privs` y descartar capabilities antes de ejecutar el proyecto.
5. Mantener el supervisor fuera del proceso de pruebas: venv, instalación offline, `pip check`, `compileall`, pytest/unittest, cierre del grupo de procesos, códigos de salida y `resultado.json` vinculado a hashes.
6. Limitar CPU y memoria mediante ACI, y timeout, procesos hijos, disco y salida mediante supervisor únicamente cuando el mecanismo se valide en Fase 0. Los límites no garantizables se declaran y se compensan con timeout, cuotas de artefactos y red; no se supone soporte ARM para PIDs o disco.
7. Probar el runner como proceso con proyectos temporales y mocks, sin depender de Docker Desktop.

**Aceptación:** app simple pytest y app unittest producen JUnit y más de cero pruebas; una prueba roja devuelve código y categoría correctos; una discrepancia supervisor/JUnit es `evidencia_invalida`; la entrada no cambia; SQLite funciona en workspace local; UID/capabilities son los previstos y no hay variables Azure en el proceso de pruebas.

### Fase 3 · Resolución controlada de dependencias

Archivos: `app/ejecucion_contratos.py`, `runner/python/resolver.py`, `app/azure_recursos.py` y regresiones.

1. Validar requirements y generar un paquete mínimo sin código de aplicación, tests ni prompts. Si el framework es pytest y falta en requirements, añadir la versión aprobada por OR27 antes de compilar.
2. Fijar uv, CPython 3.13 y plataforma Linux x86_64 compatible con la imagen. Ejecutar equivalente a:

   ```bash
   uv pip compile requirements.txt --python-version 3.13 --only-binary=:all: --generate-hashes --output-file requirements.lock
   python -m pip download --python-version 3.13 --implementation cp --only-binary=:all: --require-hashes -r requirements.lock -d wheelhouse
   ```

   La opción de plataforma uv/pip validada en Fase 0 se añade a ambos comandos; nunca se hereda Windows ni una ABI distinta de la imagen.
3. Verificar que el lock cubre todas las dependencias transitivas y que cada wheel coincide con su hash.
4. Empaquetar lock, wheels y resumen como `dependencias.zip`; publicarlo con una SAS limitada a ese único blob, eliminar el grupo resolver y validar contenido y SHA-256 desde el intermediario antes de crear cualquier runner.
5. En el runner, instalar con `pip install --no-index --find-links=/wheelhouse --require-hashes --no-deps -r requirements.lock` y ejecutar `pip check`. El lock ya contiene todos los transitivos; `--no-deps` evita resolver paquetes adicionales.
6. Rechazar explícitamente sdists, editables, URLs, VCS, paths, índices inyectados, paquetes sin wheel compatible y wheelhouses que superen 100 MiB comprimidos o 250 MiB extraídos; el exceso se clasifica `dependencia_no_soportada`.
7. Omitir el grupo resolver solo cuando no exista `requirements.txt`. Un lock aportado puede evitar `uv pip compile`, pero siempre se descargan y verifican todos los wheels; no se reutilizan locks o wheelhouses entre trabajos en el MVP.

**Aceptación:** los requirements reales de `20261218-175900-5396c6da5a` producen un wheelhouse completo y una instalación offline válida; requisitos maliciosos/no soportados se rechazan antes del runner; no se ejecuta `setup.py`, editable ni backend del proyecto; el resolver nunca recibe el código de la app.

### Fase 4 · Orquestación compuesta, evidencias y primer extremo a extremo

Archivos: `app/azure_recursos.py`, `app/azure_provision.py`, `app/seguridad_azure.py` y `app/verificar_azure.py`.

1. Ampliar configuración pública con digests de base/runner y recursos de red validados; no incluir claves.
2. Registrar estados `validando`, `resolviendo`, `ejecutando_productor`, `ejecutando_independiente`, `recolectando`, `limpiando` y terminal, con IDs de resolver, ambos runners, paquetes Blob y una share de evidencias por runner.
3. Implementar validación y hash de paquetes Blob, CRUD de las shares independientes y descarga de evidencias por el intermediario, con límites previos de cantidad/tamaño y hashes posteriores.
4. Añadir un parámetro `directorio_evidencias` en la ruta de ejecución; `motor` y `verificacion` proporcionarán carpetas separadas para productor e independiente.
5. Recoger logs del supervisor y de cada fase. El diario sirve para idempotencia y reconciliación; no se implementa reanudación granular sofisticada. Ante un estado dudoso se limpia y se repite el trabajo completo.
6. Solo se conserva un éxito previo tras un fallo de descarga o limpieza si el supervisor ya lo persistió y coinciden proyecto, manifiesto, dependencias e imagen. Nunca se reutiliza únicamente un JUnit.
7. Ampliar `limpiar_recursos` para borrar grupos ACI por etiqueta y blobs/shares por prefijo y metadatos del trabajo, respetando trabajos activos y recursos ajenos.
8. Probar fallos en cada transición y arranque con un registro pendiente.
9. **Hito H1 anterior a UI:** ejecutar en Azure la app histórica completa con pytest del productor y unittest independiente en grupos separados, ambos con más de cero pruebas; reutilizar el harness CRUD en loopback y recuperar evidencias antes de limpieza.

**Aceptación:** H1 demuestra el CRUD histórico extremo a extremo y los artefactos llegan a la tarea con hashes correctos. Todas las rutas de éxito/error limpian o dejan un trabajo recuperable; reiniciar no duplica grupos ni pruebas; no aparecen SAS ni claves en registros; una limpieza pendiente impide aprobar.

### Fase 5 · Integración con quality gates y experiencia de tarea

Archivos: `app/motor.py`, `app/verificacion.py`, `app/server.py`, `app/ui.js` y pruebas asociadas.

1. Sustituir las dos ejecuciones por patrones potencialmente duplicados por una ejecución del framework seleccionado en build-v1.
2. Mantener productor e independiente en grupos, paquetes y workspaces separados; las suites acumuladas solo se añaden al paquete independiente.
3. Bloquear `APROBADO` si falta ejecución independiente verde o si cualquiera de las dos ejecuciones descubre cero pruebas; conservar las reglas actuales de corrección y reparación de expectativas.
4. Incorporar `categoria`, fase, framework, número de pruebas, estado del supervisor y artefactos al contexto del revisor.
5. Limitar la UI a motor seleccionado, categoría, etapa, estado y puerto de arranque, pruebas descubiertas/ejecutadas y enlaces de evidencias, incluido `servidor.log`; no añadir paneles ni rediseñar la interfaz.
6. Registrar eventos de infraestructura, dependencias y pruebas con estados coherentes.

**Aceptación:** verde real permite revisar; rojo funcional provoca corrección/rechazo; infraestructura o cero pruebas produce `INCIERTO`; una limpieza pendiente queda visible; no hay falsos `correcto` en eventos.

### Fase 6 · Regresiones y aceptación real

Regresiones locales simuladas:

```bash
python -X utf8 -B -m app.verificar
python -X utf8 -B -m app.verificar_v3
python -X utf8 -B -m app.verificar_v4
python -X utf8 -B -m app.verificar_azure
python -X utf8 -B -m app.verificar_arne
python -X utf8 -B -m app.verificar_memoria
python -X utf8 -B -m evaluacion.comprobar
python -X utf8 -B inventario/comprobar.py
node --check app/ui.js
```

Añadir casos para: manifest, red, secretos, locks, wheels, JUnit, artefactos hostiles, timeouts, limpieza, recuperación y compatibilidad legacy. El reporter cubre también errores de `setUpClass`, `setUpModule`, importación, `tearDownClass` y subpruebas; el launcher cubre contrato correcto, puerto ignorado y salida anticipada con `servidor.log`.

Controles reales opt-in en `app/verificar_azure_build_real.py`, con autorización expresa:

1. **App histórica completa:** pytest del productor y unittest independiente verdes en grupos separados, ambos con más de cero pruebas; el harness arranca el servidor en loopback, comprueba CRUD HTTP y persistencia SQLite y cierra el proceso; JUnit, supervisor y artefactos se descargan antes de limpieza.
2. Prueba roja controlada devuelve `pruebas_fallidas`; discrepancia entre supervisor y JUnit devuelve `evidencia_invalida`.
3. Proyecto sin pruebas devuelve `sin_pruebas`, nunca éxito.
4. Dependencia sdist/URL/editable devuelve `dependencia_no_soportada` sin ejecutar el proyecto; un lock sin wheelhouse no se reutiliza.
5. Intento de red externa falla en run y metadatos no emite tokens; resolver sí puede descargar el paquete permitido y publicar su único blob.
6. Entrada y wheelhouse inmutables, workspace local escribible, UID/GID final, `no_new_privs`, `CapEff=0` y ausencia de secretos.
7. Artefacto fuera de catálogo se rechaza antes de descargar y no llega al host.
8. Timeout y fallo forzado ejecutan borrado y reconciliación por IDs/prefijos; al final, consultas ARM y listados confirman cero grupos, blobs y shares del control, sin tocar trabajos activos.
9. Los tiempos quedan dentro de 5 minutos para resolver y 10 por runner, con un máximo global de 25; los costes y tiempos reales quedan registrados.
10. Una app que respeta `HOST`/`PORT`/`DB_PATH` supera la verificación mediante `OR27_BASE_URL`; otra que ignora `PORT` produce `pruebas_fallidas`, `etapa=arranque`, cero pruebas ejecutadas, JUnit coherente y `servidor.log`, sin convertirse en `evidencia_invalida`.

**Aceptación:** todos los controles reales terminan con resultados y costes registrados, evidencias completas y limpieza cero. Un control no ejecutado permanece `no_verificado` y no se cuenta como superado.

### Fase 7 · Activación y documentación

1. Actualizar `README.md`, `AZURE.md`, este plan y `RECORDATORIO_SESION.md` con contratos, límites, costes y resultados reales.
2. Documentar que la investigación guardada es histórica y enlazar el comportamiento implementado sin reescribir las opiniones originales.
3. Activar `build-v1` inicialmente solo para ejecuciones explícitas de aceptación.
4. Después de dos ejecuciones consecutivas completas y limpieza cero, cambiar el perfil recomendado a `build-v1` para `OR27_MOTOR_PRUEBAS=azure`.
5. Mantener `legacy` como rollback temporal y eliminarlo solo en una iteración posterior.

**Aceptación:** una instalación nueva puede aprovisionar y ejecutar siguiendo la documentación; rollback no requiere editar código; no quedan archivos temporales, procesos ni recursos cloud sin propietario.

## 7. Matriz mínima de pruebas

| Área | Simulada | Real ACI |
|---|---:|---:|
| pytest y unittest verdes/rojos/cero | Sí | Sí |
| requirements con transitivos y hashes | Sí | Sí, app histórica |
| sdist, URL, editable y path rechazados | Sí | Sí |
| `/input`, `/workspace`, `/output` y SQLite | Sí | Sí |
| ausencia de credenciales y filtrado de claves | Sí | Sí |
| denegación de red y metadatos | Contrato ARM | Sí |
| JUnit y artefactos con hashes | Sí | Sí |
| artefactos maliciosos | Sí | Sí |
| timeout, reinicio y reconciliación | Sí | Al menos un control forzado |
| app histórica con CRUD real | Fixture local | Obligatoria |

## 8. Rollback y recuperación

- `OR27_AZURE_PIPELINE=legacy` conserva el comportamiento anterior mientras exista esa ruta.
- Un fallo de build-v1 no cambia a Docker ni a Azure alternativo: devuelve categoría y deja la decisión al usuario.
- Un reinicio consulta primero el diario, evita duplicar grupos y ejecuta recolección o limpieza pendiente. Ante un estado dudoso, limpia y repite el trabajo completo; no hay reanudación granular sofisticada.
- Solo un fallo exclusivo de descarga o limpieza puede reutilizar un éxito previo: exige estado terminal persistido por el supervisor y coincidencia de hashes de proyecto, manifiesto, dependencias e imagen. Un JUnit verde aislado nunca se reutiliza.
- La limpieza usa etiquetas ACI y prefijos/metadatos de blobs y shares; nunca borra recursos ajenos ni trabajos activos.

## 9. Criterio de cierre del MVP

El MVP estará completo cuando:

1. La app histórica pasa pytest del productor y unittest independiente en grupos separados, ambos con más de cero pruebas; el harness demuestra CRUD real y persistencia, y las evidencias se recuperan antes de limpieza.
2. pytest, unittest, rojo, cero pruebas, dependencia no soportada, error de recolección, evidencia inválida y timeout tienen resultados distinguibles y coherentes con `ok`.
3. La instalación usa wheels y hashes con plataforma explícita; run no tiene salida general demostrada, metadatos no emite tokens y el código termina con UID/GID 65534 y `CapEff=0`.
4. Ningún secreto aparece en el entorno del runner, logs, base de datos, artefactos o respuestas a modelos; no se persisten cuerpos ARM crudos y cualquier material sensible se filtra estructuralmente antes de registrar o mostrar respuestas.
5. Todas las regresiones locales y controles reales previstos pasan; cualquier excepción queda explícitamente pendiente.
6. Dos ejecuciones completas consecutivas terminan sin grupos, blobs ni shares residuales.
7. La documentación permite repetir la aceptación y el rollback sin decisiones implícitas.

## 10. Referencias técnicas de las decisiones

- Grupos ACI comparten ciclo de vida, red local y volúmenes: https://learn.microsoft.com/en-us/azure/container-instances/container-instances-container-groups
- ACI en VNet y subredes delegadas: https://learn.microsoft.com/en-us/azure/container-instances/container-instances-vnet
- Autenticación ACI→ACR mediante entidad de servicio `AcrPull`: https://learn.microsoft.com/en-us/azure/container-registry/container-registry-auth-aci
- Reglas NSG y service tags: https://learn.microsoft.com/en-us/azure/virtual-network/network-security-groups-overview
- Azure Files en ACI y requisito de montaje root/service endpoint: https://learn.microsoft.com/en-us/azure/container-instances/container-instances-volume-azure-files
- `pip download` para instalación offline: https://pip.pypa.io/en/stable/cli/pip_download/
- Instalación pip con hashes y solo binarios: https://pip.pypa.io/en/stable/topics/secure-installs/
- `uv pip compile`, `--generate-hashes` y `--only-binary`: https://docs.astral.sh/uv/reference/cli/#uv-pip-compile
