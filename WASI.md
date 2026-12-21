# Respaldo para ejecutar Python en OR27

[app/wasi.py](app/wasi.py) inicia un proceso de control con Wasmtime 51.0.0. El código generado se entrega a CPython 3.12.0 compilado para WebAssembly por VMware Wasm Labs. El intérprete del equipo solo ejecuta el módulo fijo de control. El programa invitado recibe el texto mediante los argumentos internos de WASI, sin shell, directorios preabiertos, archivos del proyecto, entrada interactiva, red habilitada ni variables de entorno heredadas.

Este perfil permite cálculos y programas autocontenidos que impriman sus resultados. Depende de la biblioteca incluida en la compilación WASI. Las dependencias nativas del equipo, los proyectos de varios archivos y la instalación de paquetes no están disponibles dentro del invitado.

| Recurso | Límite de esta versión |
|---|---:|
| Código fuente | 120 000 bytes UTF-8 |
| Memoria lineal de la máquina virtual | 128 MiB |
| Presupuesto de ejecución | 1 000 000 000 unidades de combustible de Wasmtime |
| Salida estándar y de errores combinadas | 32 KiB |
| Tiempo por proceso, incluida la compilación | 90 segundos |
| Procesos WASI simultáneos por instancia del servidor | 1 |

El límite de memoria lineal corresponde al invitado. La compilación y el propio motor consumen memoria adicional en Windows. El combustible contabiliza trabajo de la máquina virtual y no equivale a un número de líneas Python ni a un plazo cronológico.

## Instalación en Windows

Desde la raíz de OR27, instalar Wasmtime solo en la carpeta local del proyecto y descargar el [binario de CPython 3.12.0 para WASI](https://github.com/vmware-labs/webassembly-language-runtimes/releases/tag/python/3.12.0%2B20231211-040d5a6).

```powershell
New-Item -ItemType Directory -Force -Path datos
python -m pip install --only-binary=:all: --target datos/motor wasmtime==51.0.0
curl.exe -fL --retry 2 -o datos/python-3.12.0.wasm "https://github.com/vmware-labs/webassembly-language-runtimes/releases/download/python/3.12.0%2B20231211-040d5a6/python-3.12.0.wasm"
Get-FileHash -LiteralPath datos/python-3.12.0.wasm -Algorithm SHA256
```

El archivo debe pesar 26 267 204 bytes y coincidir con la [huella SHA-256 publicada para el binario](https://github.com/vmware-labs/webassembly-language-runtimes/releases/download/python/3.12.0%2B20231211-040d5a6/python-3.12.0.wasm.sha256sum).

```text
e5dc5a398b07b54ea8fdb503bf68fb583d533f10ec3f930963e02b9505f7a763
```

En esta laptop la descarga directa se interrumpió. Se extrajo el mismo binario de la [rueda de safeloadai-runtime 0.1.0 en PyPI](https://pypi.org/project/safeloadai-runtime/0.1.0/), sin instalar ese paquete. Se comprobaron la huella del paquete y la del binario. Si hay que repetir esta vía alternativa, ejecutar desde la raíz del proyecto.

```powershell
python -m pip download --only-binary=:all: --no-deps --dest datos safeloadai-runtime==0.1.0
@'
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

wheel = Path("datos/safeloadai_runtime-0.1.0-py3-none-any.whl").read_bytes()
if sha256(wheel).hexdigest() != "c3fab56da31d4ff4ff31a056c5482d201df3321cf52871b388ff326e64d29da3":
    raise ValueError("Paquete inesperado")
with ZipFile(BytesIO(wheel)) as z:
    data = z.read(next(n for n in z.namelist() if n.endswith("python-3.12.0.wasm")))
if sha256(data).hexdigest() != "e5dc5a398b07b54ea8fdb503bf68fb583d533f10ec3f930963e02b9505f7a763":
    raise ValueError("Binario inesperado")
Path("datos/python-3.12.0.wasm").write_bytes(data)
'@ | python -
```

## Verificación

```powershell
python -c "from app import wasi; print(wasi.disponible()); print(wasi.ejecutar('import math; print(math.factorial(5))'))"
```

La prueba local recuperó 120 y una lista de cuadrados. Se confirmó que el invitado veía cero variables de entorno, no podía escribir un archivo en el equipo, recibió `MemoryError` al intentar reservar 180 MiB y agotó el combustible en un bucle infinito. La prueba de exceso de salida devolvió 32 768 bytes y marcó la ejecución como fallida. Una primera llamada al proceso no pudo iniciar el motor durante una tanda de descargas. Las ejecuciones posteriores terminaron en unos 10 a 17 segundos cada una.

La función `disponible()` comprueba la presencia del paquete y la integridad del módulo. `ejecutar(codigo)` devuelve `ok`, `salida` y `error`. Si falta la infraestructura o no se puede iniciar el proceso se produce `ValueError`. El orquestador puede distinguir esas situaciones de un fallo del programa ejecutado.
