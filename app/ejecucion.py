"""Ejecución de un único programa por stdin. Ningún directorio ni secreto del host se monta."""
from functools import lru_cache
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path

try:
    from . import wasi
except ImportError:
    wasi = None

from . import ejecucion_contratos as contratos

IMAGEN = "python:3.13-alpine"
DOCKER = shutil.which("docker")
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LIMITE = 32768
TURNO = threading.Lock()


def _docker(*args):
    return [DOCKER, "--context", "desktop-linux", *args]


@lru_cache(maxsize=2)
def _imagen(minuto):
    if not DOCKER:
        return ""
    try:
        resultado = subprocess.run(_docker("image", "inspect", "--format", "{{.Id}}", IMAGEN),
                                   capture_output=True, timeout=6, creationflags=FLAGS)
        ident = resultado.stdout.decode("ascii", "ignore").strip()
        if resultado.returncode == 0 and re.fullmatch("sha256:[a-f0-9]{64}", ident):
            return ident
    except (OSError, subprocess.TimeoutExpired):
        pass
    return ""


def disponible():
    if _imagen(int(time.monotonic() // 60)):
        return dict(disponible=True, motor="Docker · Python 3.13",
                    detalle="Un programa sin red ni acceso a tus carpetas. Biblioteca estándar y hasta 32 KiB de salida.")
    if wasi and wasi.disponible():
        return dict(disponible=True, motor="Python WASI",
                    detalle="Python aislado, sin red ni carpetas del equipo. Hasta 32 KiB de salida.")
    return dict(disponible=False, motor="Python",
                detalle=f"Inicia Docker Desktop y comprueba la imagen {IMAGEN}, o instala el motor WASI.")


def _contenedor(codigo, ident):
    nombre = "or27-" + uuid.uuid4().hex
    args = _docker("run", "--rm", "-i", "--pull=never", "--network=none", "--read-only",
                   "--user=65534:65534", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                   "--memory=128m", "--memory-swap=128m", "--cpus=0.75", "--pids-limit=16",
                   "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=8m", "--workdir=/tmp",
                   "--ulimit=cpu=8:9", "--log-driver=none", "--name", nombre,
                   ident, "python", "-I", "-B", "-X", "utf8", "-")
    proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, creationflags=FLAGS)
    salida = bytearray()
    exceso = threading.Event()

    def recibir():
        with proc.stdout as canal:
            while bloque := canal.read1(4096):
                if len(salida) + len(bloque) > LIMITE:
                    exceso.set()
                    return
                salida.extend(bloque)

    def enviar():
        try:
            with proc.stdin as canal:
                canal.write(codigo.encode("utf-8"))
        except (BrokenPipeError, OSError):
            pass

    lector = threading.Thread(target=recibir, daemon=True)
    lector.start()
    threading.Thread(target=enviar, daemon=True).start()
    fin = time.monotonic() + 25
    while proc.poll() is None and not exceso.wait(.08) and time.monotonic() < fin:
        pass
    agotado = proc.poll() is None
    if agotado:
        proc.kill()
        proc.wait(timeout=5)
        subprocess.run(_docker("rm", "-f", nombre), capture_output=True, timeout=12, creationflags=FLAGS)
    lector.join(timeout=3)
    if exceso.is_set() or agotado:
        return dict(ok=False, salida="", error="Se superó el límite de salida o el plazo de ejecución.")
    texto = salida.decode("utf-8", "replace").replace("\0", "�")
    if proc.returncode in (125, 126, 127) and texto.lower().startswith("docker"):
        raise ValueError("El motor de Docker no pudo iniciar el contenedor.")
    if proc.returncode:
        return dict(ok=False, salida="", error=texto or f"El programa terminó con código {proc.returncode}.")
    return dict(ok=True, salida=texto, error="")


def build_v1_activo():
    return (os.getenv("OR27_MOTOR_PRUEBAS", "local").casefold() == "azure"
            and os.getenv("OR27_AZURE_PIPELINE", "legacy").casefold() == "build-v1")


def arranque_web(plan, archivos=None):
    return build_v1_activo() and contratos.es_app_web(plan, archivos)


def contrato_web(plan, archivos=None):
    return contratos.CONTRATO_ARRANQUE_WEB if arranque_web(plan, archivos) else ""


def ejecutar_proyecto(archivos, patron="test*.py", directorio_evidencias=None, arranque_web=False):
    motor = os.getenv("OR27_MOTOR_PRUEBAS", "local").casefold()
    if motor == "azure":
        pipeline = os.getenv("OR27_AZURE_PIPELINE", "legacy").casefold()
        if pipeline == "build-v1":
            from . import azure_build
            remoto = azure_build.ejecutar_proyecto(archivos, patron, directorio_evidencias, arranque_web)
        elif pipeline == "legacy":
            from . import azure_recursos
            remoto = azure_recursos.ejecutar_proyecto(archivos, patron)
        else:
            return contratos.resultado("contrato_invalido", "OR27_AZURE_PIPELINE debe ser legacy o build-v1.", motor="azure")
        return contratos.normalizar_resultado(remoto)
    if motor != "local":
        return dict(ok=None, salida="", error="OR27_MOTOR_PRUEBAS debe ser local o azure.", motor=motor)
    with TURNO:
        ident = _imagen(int(time.monotonic() // 60))
        if not ident:
            return dict(ok=None, salida="", error="Docker no está disponible para ejecutar el proyecto.", motor="Docker")
        with tempfile.TemporaryDirectory(prefix="or27-proyecto-") as tmp:
            base = Path(tmp)
            for archivo in archivos:
                ruta = (base / archivo["ruta"]).resolve()
                if not ruta.is_relative_to(base.resolve()):
                    raise ValueError("Ruta de proyecto inválida")
                ruta.parent.mkdir(parents=True, exist_ok=True)
                ruta.write_text(archivo["contenido"], encoding="utf-8")
            nombre = "or27-pruebas-" + uuid.uuid4().hex
            args = _docker("run", "--rm", "--network=none", "--read-only", "--pull=never",
                           "--user=65534:65534", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                           "--memory=256m", "--memory-swap=256m", "--cpus=0.75", "--pids-limit=32",
                           "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=32m", "--workdir=/trabajo",
                           "--ulimit=cpu=35:36", "--log-driver=none", "--name", nombre,
                           "-v", base.as_posix() + ":/trabajo:ro", ident,
                           "python", "-B", "-X", "utf8", "-m", "unittest", "discover",
                           "-s", "/trabajo", "-t", "/trabajo", "-p", patron, "-v")
            try:
                proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, creationflags=FLAGS)
            except OSError as exc:
                raise ValueError("No se pudo iniciar el contenedor de pruebas.") from exc
            salida = bytearray()
            exceso = threading.Event()

            def recibir():
                with proc.stdout as canal:
                    while bloque := canal.read1(4096):
                        if len(salida) + len(bloque) > LIMITE:
                            exceso.set()
                            return
                        salida.extend(bloque)

            lector = threading.Thread(target=recibir, daemon=True)
            lector.start()
            fin = time.monotonic() + 40
            try:
                while proc.poll() is None and not exceso.wait(.08) and time.monotonic() < fin:
                    pass
                agotado = proc.poll() is None
                if agotado:
                    proc.kill()
                proc.wait(timeout=5)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    subprocess.run(_docker("rm", "-f", nombre), capture_output=True, timeout=12,
                                   creationflags=FLAGS)
            lector.join(timeout=3)
            texto = salida.decode("utf-8", "replace").replace("\0", "�")
            if exceso.is_set() or agotado:
                return dict(ok=False, salida="", error="Las pruebas superaron el tiempo o la salida permitida.",
                            motor="Docker · Python 3.13")
            if proc.returncode in (125, 126, 127):
                return dict(ok=None, salida="", error=texto or "Docker no pudo iniciar las pruebas.",
                            motor="Docker · Python 3.13")
            if "Ran 0 tests" in texto and "NO TESTS RAN" in texto:
                return dict(ok=None, salida=texto[-LIMITE:], error="No se descubrieron pruebas unittest.",
                            motor="Docker · Python 3.13")
            return dict(ok=proc.returncode == 0, salida=texto[-LIMITE:],
                        error="" if proc.returncode == 0 else texto[-4000:], motor="Docker · Python 3.13")


def ejecutar(codigo):
    with TURNO:
        ident = _imagen(int(time.monotonic() // 60))
        if ident:
            try:
                return dict(_contenedor(codigo, ident), motor="Docker · Python 3.13")
            except (OSError, ValueError, subprocess.TimeoutExpired):
                if not (wasi and wasi.disponible()):
                    raise ValueError("No se pudo ejecutar el contenedor de Python.")
        if wasi and wasi.disponible():
            return dict(wasi.ejecutar(codigo), motor="Python WASI")
        raise ValueError(disponible()["detalle"])
