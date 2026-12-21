"""Python WASI sin directorios preabiertos. El texto solo se entrega a CPython/Wasm."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

RAIZ = Path(__file__).resolve().parent.parent
MOTOR = RAIZ / "datos/motor"
PYTHON = RAIZ / "datos/python-3.12.0.wasm"
SHA256 = "e5dc5a398b07b54ea8fdb503bf68fb583d533f10ec3f930963e02b9505f7a763"
TAMANO = 26_267_204
MEMORIA = 128 * 1024 * 1024
SALIDA = 32 * 1024
FUENTE = 120_000
COMBUSTIBLE = 1_000_000_000
PLAZO = 90
_TURNO = threading.BoundedSemaphore(1)


def disponible():
    try:
        if not (MOTOR / "wasmtime-51.0.0.dist-info/METADATA").is_file():
            return False
        if not (MOTOR / "wasmtime/__init__.py").is_file() or PYTHON.stat().st_size != TAMANO:
            return False
        with PYTHON.open("rb") as archivo:
            return hashlib.file_digest(archivo, "sha256").hexdigest() == SHA256
    except OSError:
        return False


def ejecutar(codigo: str):
    if not disponible():
        raise ValueError("Falta el motor WASI o el módulo de Python no tiene la huella esperada.")
    if not isinstance(codigo, str) or not codigo.strip() or "\0" in codigo:
        raise ValueError("Envía un programa de Python válido y sin caracteres nulos.")
    fuente = codigo.encode("utf-8")
    if len(fuente) > FUENTE:
        raise ValueError("El programa supera el límite de 120 000 bytes UTF-8 de WASI.")
    # El proceso de control solo recibe el entorno indispensable para sus bibliotecas.
    # Ninguna de estas variables se hereda en el invitado.
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR") if k in os.environ}
    env["RAYON_NUM_THREADS"] = "2"
    with _TURNO:
        try:
            proceso = subprocess.run(
                [sys.executable, "-I", "-S", "-X", "utf8", str(Path(__file__).resolve()), "--wasi"],
                input=fuente, capture_output=True, timeout=PLAZO, env=env, cwd=MOTOR,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            return dict(ok=False, salida="", error=f"Se superó el límite de {PLAZO} segundos en WASI.")
        except OSError as exc:
            raise ValueError("No se pudo iniciar el proceso de control WASI.") from exc
    if proceso.returncode:
        raise ValueError("No se pudo iniciar Python dentro de WASI.")
    try:
        return json.loads(proceso.stdout)
    except (ValueError, UnicodeError) as exc:
        raise ValueError("El motor WASI no devolvió un resultado legible.") from exc


def _invitado(codigo):
    sys.path.insert(0, str(MOTOR))
    import wasmtime as wt

    # Compilar solo los bytes del módulo verificado, nunca un binario aportado por la tarea.
    modulo = PYTHON.read_bytes()
    if len(modulo) != TAMANO or hashlib.sha256(modulo).hexdigest() != SHA256:
        raise ValueError("La huella del módulo cambió.")
    config = wt.Config()
    config.consume_fuel = True
    config.cranelift_opt_level = "none"
    normales, errores = bytearray(), bytearray()
    excedido = False

    def capturar(buffer, datos):
        nonlocal excedido
        espacio = SALIDA - len(normales) - len(errores)
        buffer.extend(datos[:espacio])
        if len(datos) > espacio:
            excedido = True
            return -29  # WASI EIO
        return len(datos)

    fallo = ""
    with wt.Engine(config) as engine, wt.Store(engine) as store, wt.Linker(engine) as linker:
        linker.define_wasi()
        store.set_limits(memory_size=MEMORIA, instances=1, memories=1, tables=1)
        store.set_fuel(COMBUSTIBLE)
        wasi = wt.WasiConfig()
        wasi.argv = ["python", "-I", "-B", "-c", codigo]
        wasi.stdout_custom = lambda datos: capturar(normales, datos)
        wasi.stderr_custom = lambda datos: capturar(errores, datos)
        store.set_wasi(wasi)
        with wt.Module(engine, modulo) as programa:
            instancia = linker.instantiate(store, programa)
            try:
                instancia.exports(store)["_start"](store)
            except wt.ExitTrap as exc:
                if exc.code:
                    fallo = f"Python terminó con código {exc.code}."
            except wt.Trap as exc:
                if exc.trap_code == wt.TrapCode.OUT_OF_FUEL:
                    fallo = "Se agotó el presupuesto de instrucciones de WASI."
                else:
                    fallo = "El programa superó un límite o se detuvo en WASI."
    if excedido:
        fallo = "La salida combinada del programa superó 32 KiB."
    salida = normales.decode("utf-8", "replace")
    diagnostico = errores.decode("utf-8", "replace").strip()
    if fallo:
        return dict(ok=False, salida=salida, error=fallo + ("\n" + diagnostico if diagnostico else ""))
    return dict(ok=True, salida=salida + (("\n" if salida else "") + diagnostico if diagnostico else ""), error="")


if __name__ == "__main__" and sys.argv[1:] == ["--wasi"]:
    fuente = sys.stdin.buffer.read(FUENTE + 1)
    if len(fuente) > FUENTE:
        raise ValueError("Programa demasiado grande.")
    print(json.dumps(_invitado(fuente.decode("utf-8"))))
