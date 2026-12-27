import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import venv
import xml.etree.ElementTree as ET

try:
    from ejecucion_contratos import ErrorEjecucion, analizar_junit, normalizar_resultado, resultado
except ImportError:
    from app.ejecucion_contratos import ErrorEjecucion, analizar_junit, normalizar_resultado, resultado


def comando(args, plazo, log=None, cwd=None, env=None):
    inicio = time.monotonic()
    proc = subprocess.Popen(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        salida, _ = proc.communicate(timeout=plazo)
    except subprocess.TimeoutExpired as exc:
        try:
            if hasattr(os, "killpg"):
                os.killpg(proc.pid, signal.SIGKILL)
            else:
                proc.kill()
        except (ProcessLookupError, PermissionError, OSError, AttributeError):
            proc.kill()
        try:
            proc.communicate(timeout=3)
        except (subprocess.TimeoutExpired, OSError):
            proc.kill()
            proc.wait()
        raise ErrorEjecucion("timeout", f"El comando superó {plazo:.1f} segundos.") from exc
    texto = salida.decode("utf-8", "replace")
    if log is not None:
        log.write(texto)
        log.flush()
    return proc.returncode, texto


def copiar_workspace(entrada, workspace):
    entrada, workspace = Path(entrada), Path(workspace)
    if workspace.exists():
        for ruta in workspace.iterdir():
            if ruta.is_dir():
                shutil.rmtree(ruta)
            else:
                ruta.unlink()
    else:
        workspace.mkdir(parents=True)
    shutil.copytree(entrada, workspace, dirs_exist_ok=True)
    if os.name != "nt":
        for ruta in [workspace, *workspace.rglob("*")]:
            try:
                os.chown(ruta, 65534, 65534)
            except PermissionError:
                pass
            ruta.chmod(ruta.stat().st_mode | 0o200)


def crear_venv(workspace, *, con_pip=False):
    destino = Path(tempfile.mkdtemp(prefix="or27-venv-"))
    venv.EnvBuilder(with_pip=bool(con_pip), clear=True).create(destino)
    return destino


def python_venv(base):
    return base / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def escribir_salida(directorio, nombre, contenido):
    destino = Path(directorio) / nombre
    destino.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(contenido, bytes):
        destino.write_bytes(contenido)
    else:
        destino.write_text(contenido, encoding="utf-8")


READINESS_SEGUNDOS = 8


def puerto_libre():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def detener_servidor(proceso):
    if proceso is None or proceso.poll() is not None:
        return
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill.exe", "/PID", str(proceso.pid), "/T", "/F"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=5,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
    try:
        if os.name == "nt":
            proceso.terminate()
        else:
            os.killpg(proceso.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError, OSError):
        proceso.terminate()
    try:
        proceso.wait(timeout=3)
    except subprocess.TimeoutExpired:
        try:
            if os.name == "nt":
                proceso.kill()
            else:
                os.killpg(proceso.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            proceso.kill()
        proceso.wait()


def iniciar_servidor(workspace, python, salida, puerto=None):
    entrada = Path(workspace) / "app.py"
    if not entrada.is_file():
        raise ErrorEjecucion("contrato_invalido", "El arranque web exige app.py en la raíz del proyecto.")
    if puerto is None:
        puerto = puerto_libre()
    temporal = tempfile.TemporaryDirectory(prefix="or27-web-")
    base_datos = Path(temporal.name) / "catalogo.sqlite3"
    base_url = f"http://127.0.0.1:{puerto}"
    entorno = os.environ.copy()
    for clave in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        entorno.pop(clave, None)
    entorno.update({"HOST": "127.0.0.1", "PORT": str(puerto), "DB_PATH": str(base_datos),
                    "OR27_BASE_URL": base_url, "OR27_DB_PATH": str(base_datos),
                    "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost",
                    "PYTHONUNBUFFERED": "1", "PYTHONDONTWRITEBYTECODE": "1"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    proceso = None
    try:
        with (Path(salida) / "servidor.log").open("w", encoding="utf-8") as log:
            proceso = subprocess.Popen([str(python), "-B", str(entrada)], cwd=workspace, env=entorno,
                                       stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                       start_new_session=True)
        fin = time.monotonic() + READINESS_SEGUNDOS
        while True:
            codigo = proceso.poll()
            if codigo is not None:
                raise ErrorEjecucion(
                    "pruebas_fallidas",
                    f"El servidor terminó con código {codigo} antes de aceptar conexiones en {base_url}. "
                    "Consulta servidor.log.")
            try:
                with opener.open(base_url + "/", timeout=0.3):
                    pass
            except urllib.error.HTTPError:
                pass
            except (urllib.error.URLError, TimeoutError, OSError):
                if time.monotonic() >= fin:
                    raise ErrorEjecucion(
                        "pruebas_fallidas",
                        f"La API no respondió en {base_url} durante {READINESS_SEGUNDOS} segundos; "
                        "app.py debe respetar HOST y PORT. Consulta servidor.log.")
                time.sleep(0.05)
                continue
            break
    except Exception:
        detener_servidor(proceso)
        temporal.cleanup()
        raise
    return proceso, temporal, entorno, puerto


def escribir_error_arranque(salida, mensaje):
    raiz = ET.Element("testsuite", {"name": "OR27.arranque", "tests": "1", "discovered": "0",
                                    "executed": "0", "failures": "0", "errors": "1", "skipped": "0"})
    caso = ET.SubElement(raiz, "testcase", {"classname": "OR27.arranque", "name": "readiness"})
    ET.SubElement(caso, "error", {"message": mensaje}).text = mensaje
    ET.ElementTree(raiz).write(Path(salida) / "junit.xml", encoding="utf-8", xml_declaration=True)


def preparar_build(workspace, base_venv, wheelhouse, salida, plazo):
    python = python_venv(base_venv)
    wheelhouse = Path(wheelhouse)
    lock = wheelhouse / "requirements.lock"
    if lock.exists():
        args = [str(python), "-m", "pip", "install", "--no-index",
                f"--find-links={wheelhouse / 'wheelhouse'}", "--require-hashes", "--no-deps", "-r", str(lock)]
        codigo, _ = comando(args, plazo, salida, cwd=workspace)
        if codigo:
            raise ErrorEjecucion("dependencia_no_soportada", "La instalación offline de dependencias falló.")
        codigo, _ = comando([str(python), "-m", "pip", "check"], plazo, salida, cwd=workspace)
        if codigo:
            raise ErrorEjecucion("dependencia_no_soportada", "pip check detectó dependencias incompatibles.")
    archivos = [str(p) for p in workspace.rglob("*.py")]
    if archivos:
        codigo, _ = comando([str(python), "-m", "compileall", "-q", *archivos], plazo, salida, cwd=workspace)
        if codigo:
            raise ErrorEjecucion("build_fallido", "compileall rechazó el proyecto.")


def ejecutar(entrada, salida, wheelhouse, framework, patron, minimo, hashes, segundos=600, arranque_web=False):
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    workspace = salida.parent / "workspace"
    fin = time.monotonic() + segundos
    base_venv = None
    servidor = None
    temporal_web = None
    entorno_pruebas = None
    categoria = None
    codigo = None
    etapa = "preparacion"
    arranque = "pendiente" if arranque_web else "no_aplica"
    puerto = None
    conteos = {"pruebas_descubiertas": 0, "pruebas_ejecutadas": 0,
               "pruebas_fallidas": 0, "errores": 0, "omitidas": 0}
    error = ""
    escribir_salida(salida, "servidor.log", "")
    with (salida / "build.log").open("w", encoding="utf-8") as build_log:
        try:
            copiar_workspace(entrada, workspace)
            tiene_lock = (Path(wheelhouse) / "requirements.lock").exists()
            base_venv = crear_venv(workspace, con_pip=tiene_lock)
            preparar_build(workspace, base_venv, wheelhouse, build_log, max(1, fin - time.monotonic()))
            candidatas = sorted(p for p in workspace.rglob(patron) if p.is_file())
            if not candidatas:
                categoria = "sin_pruebas"
            else:
                if arranque_web:
                    etapa = "arranque"
                    puerto = puerto_libre()
                    servidor, temporal_web, entorno_pruebas, puerto = iniciar_servidor(
                        workspace, python_venv(base_venv), salida, puerto)
                    arranque = "correcto"
                etapa = "pruebas"
                if framework == "pytest":
                    args = [str(python_venv(base_venv)), "-m", "pytest", "-q", "-p", "no:cacheprovider",
                            f"--junitxml={salida / 'junit.xml'}", *map(str, candidatas)]
                elif framework == "unittest":
                    args = [str(python_venv(base_venv)), str(Path(__file__).with_name("unittest_runner.py")),
                            str(workspace), patron, str(salida / "junit.xml")]
                else:
                    raise ErrorEjecucion("contrato_invalido", "Framework no admitido.")
                with (salida / "pruebas.log").open("w", encoding="utf-8") as log:
                    codigo, _ = comando(args, max(1, fin - time.monotonic()), log, cwd=workspace,
                                        env=entorno_pruebas)
                conteos = analizar_junit((salida / "junit.xml").read_bytes())
                if conteos["pruebas_fallidas"] or conteos["errores"]:
                    categoria = "pruebas_fallidas"
                elif conteos["pruebas_descubiertas"] < minimo:
                    categoria = "sin_pruebas"
                elif codigo:
                    categoria = "evidencia_invalida"
                    error = "El proceso falló sin fallos registrados en JUnit."
                else:
                    categoria = "exito"
        except ErrorEjecucion as exc:
            categoria = exc.categoria
            error = str(exc)
            if etapa == "arranque":
                arranque = "fallido"
            if etapa == "arranque" and categoria == "pruebas_fallidas":
                escribir_error_arranque(salida, error)
                conteos = analizar_junit((salida / "junit.xml").read_bytes())
                codigo = 1
        except (OSError, ValueError) as exc:
            categoria = "infraestructura"
            error = str(exc)
        finally:
            detener_servidor(servidor)
            if temporal_web is not None:
                temporal_web.cleanup()
            if base_venv is not None:
                shutil.rmtree(base_venv, ignore_errors=True)
    if categoria is None:
        categoria = "infraestructura"
        error = "El supervisor no obtuvo una categoría terminal."
    if arranque == "pendiente":
        arranque = "no_ejecutado"
    for nombre in ("junit.xml", "pruebas.log", "servidor.log"):
        if not (salida / nombre).exists():
            escribir_salida(salida, nombre, b"<testsuite tests='0' failures='0' errors='0' skipped='0'/>" if nombre == "junit.xml" else "")
    fase = "terminado" if categoria in ("exito", "pruebas_fallidas", "build_fallido", "sin_pruebas") else "error"
    actual = resultado(categoria, error, fase=fase, framework=framework, etapa=etapa,
                       arranque=arranque, puerto=puerto,
                       pruebas_descubiertas=conteos["pruebas_descubiertas"],
                       pruebas_ejecutadas=conteos["pruebas_ejecutadas"],
                       pruebas_fallidas=conteos["pruebas_fallidas"], errores=conteos["errores"], omitidas=conteos["omitidas"],
                       build_ok=categoria not in ("build_fallido", "dependencia_no_soportada"),
                       supervisor_ok=fase == "terminado", exit_code=codigo, **hashes)
    escribir_salida(salida, "resultado.json", json.dumps(actual, ensure_ascii=False, indent=2))
    return actual


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--entrada", default="/input")
    parser.add_argument("--salida", default="/output")
    parser.add_argument("--wheelhouse", default="/wheelhouse")
    parser.add_argument("--framework", choices=("pytest", "unittest"), required=True)
    parser.add_argument("--patron", default="test*.py")
    parser.add_argument("--minimo", type=int, default=1)
    parser.add_argument("--segundos", type=int, default=600)
    parser.add_argument("--arranque-web", action="store_true")
    parser.add_argument("--manifiesto-sha256", required=True)
    parser.add_argument("--proyecto-sha256", required=True)
    parser.add_argument("--dependencias-sha256", required=True)
    parser.add_argument("--imagen-digest", required=True)
    args = parser.parse_args()
    hashes = {"manifiesto_sha256": args.manifiesto_sha256,
              "proyecto_sha256": args.proyecto_sha256,
              "dependencias_sha256": args.dependencias_sha256,
              "imagen_digest": args.imagen_digest}
    actual = ejecutar(args.entrada, args.salida, args.wheelhouse, args.framework, args.patron,
                      args.minimo, hashes, args.segundos, arranque_web=args.arranque_web)
    actual = normalizar_resultado(actual)
    print(json.dumps(actual, ensure_ascii=False))
    return 0 if actual["categoria"] == "exito" else 1 if actual["categoria"] in ("pruebas_fallidas", "build_fallido") else 2


if __name__ == "__main__":
    raise SystemExit(main())
