"""Ejecución de un único programa por stdin. Ningún directorio ni secreto del host se monta."""
from contextlib import contextmanager
from functools import lru_cache
import ast
import fnmatch
import json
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
IMAGEN_NODE = "node:22-alpine"
DOCKER = shutil.which("docker")
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LIMITE = 32768
TURNO = threading.Lock()
_CTX_TAREA = threading.local()


@contextmanager
def contexto_tarea(
    task_id: str,
    turno: int = 1,
    *,
    carril_preferido: str = "",
    contiene_sensibles: bool = False,
):
    previo = getattr(_CTX_TAREA, "actual", None)
    previo_meta = getattr(_CTX_TAREA, "meta", None)
    _CTX_TAREA.actual = (task_id, int(turno or 1))
    _CTX_TAREA.meta = {
        "carril_preferido": (carril_preferido or "").strip().casefold(),
        "contiene_sensibles": bool(contiene_sensibles),
    }
    try:
        yield
    finally:
        _CTX_TAREA.actual = previo
        _CTX_TAREA.meta = previo_meta


def obtener_contexto_tarea() -> tuple[str, int]:
    return getattr(_CTX_TAREA, "actual", None) or ("", 1)


def obtener_meta_contexto_tarea() -> dict:
    return dict(getattr(_CTX_TAREA, "meta", None) or {})


def _docker(*args):
    return [DOCKER, "--context", "desktop-linux", *args]


@lru_cache(maxsize=4)
def _imagen_por_tag(tag, minuto):
    if not DOCKER:
        return ""
    try:
        resultado = subprocess.run(_docker("image", "inspect", "--format", "{{.Id}}", tag),
                                   capture_output=True, timeout=6, creationflags=FLAGS)
        ident = resultado.stdout.decode("ascii", "ignore").strip()
        if resultado.returncode == 0 and re.fullmatch("sha256:[a-f0-9]{64}", ident):
            return ident
    except (OSError, subprocess.TimeoutExpired):
        pass
    return ""


def _imagen(minuto):
    return _imagen_por_tag(IMAGEN, minuto)


def _motor_resuelto():
    raw = (os.getenv("OR27_MOTOR_PRUEBAS") or "").strip().casefold()
    if raw in ("gcp", "azure", "local"):
        return raw
    if raw == "auto":
        from . import gcp_ejecucion
        return "gcp" if gcp_ejecucion.gcp_runner_disponible()[0] else "local"
    if raw:
        return raw
    if (os.getenv("OR27_DB_BACKEND") or "").strip().casefold() == "postgres":
        from . import gcp_ejecucion
        if gcp_ejecucion.gcp_runner_disponible()[0]:
            return "gcp"
    return "local"


def _carril_externo_listo(carril: str) -> dict | None:
    c = (carril or "").strip().casefold()
    if not c:
        return None
    from . import gcp_ejecucion

    if c in ("axion_arm64", "axion_spot", "gcp_axion"):
        from . import axion_physical_ai

        if axion_physical_ai.axion_runner_remoto_disponible():
            return {
                "disponible": True,
                "motor": "Google Axion Arm64 (c4a-highcpu-2 Spot · us-central1)",
                "detalle": "VM Spot efímera Armv9 en us-central1 (<= 15 min, 0 IAM) + auditoría multi-arch AAPCS64.",
            }
        return None
    if c in ("e2b_sandbox", "e2b_firecracker") and gcp_ejecucion.e2b_ejecucion_lista():
        return {"disponible": True, "motor": "E2B Firecracker MicroVM (<150ms)", "detalle": "MicroVM Firecracker aislada sin red."}
    if c in ("modal_gpu", "modal_sandbox") and gcp_ejecucion.modal_ejecucion_lista():
        return {"disponible": True, "motor": "Modal Serverless GPU (<2s)", "detalle": "Sandbox microVM gVisor sin red en Modal."}
    if c in ("kaggle_gpu", "kaggle_tpu") and gcp_ejecucion.kaggle_ejecucion_lista():
        return {"disponible": True, "motor": f"Kaggle Batch ({c})", "detalle": "Kernel privado sin red en Kaggle."}
    if c == "colab_mcp" and gcp_ejecucion.colab_configurado():
        return {"disponible": True, "motor": "Google Colab MCP GPU", "detalle": "Runtime GPU efímero en Google Colab."}
    return None


def disponible(carril_preferido: str = ""):
    modo = (os.getenv("OR27_MOTOR_PRUEBAS") or "auto").strip().casefold()
    if modo in ("gcp", "auto") and carril_preferido:
        ext = _carril_externo_listo(carril_preferido)
        if ext is not None:
            return ext
    if modo in ("gcp", "auto"):
        from . import gcp_ejecucion
        estado_gcp = gcp_ejecucion.disponible()
        if estado_gcp["disponible"]:
            return estado_gcp
    if _imagen(int(time.monotonic() // 60)):
        return dict(disponible=True, motor="Docker · Python 3.13",
                    detalle="Un programa sin red ni acceso a tus carpetas. Biblioteca estándar y hasta 32 KiB de salida.")
    if wasi and wasi.disponible():
        return dict(disponible=True, motor="Python WASI",
                    detalle="Python aislado, sin red ni carpetas del equipo. Hasta 32 KiB de salida.")
    return dict(disponible=False, motor="GCP Cloud Run",
                detalle="Aprovisiona el runner políglota en GCP (`python -m app.gcp_provision aprovisionar-runner`).")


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
    motor = _motor_resuelto()
    if motor == "gcp":
        return True
    return (motor == "azure"
            and (os.getenv("OR27_AZURE_PIPELINE") or "legacy").casefold() == "build-v1")


def arranque_web(plan, archivos=None):
    return build_v1_activo() and contratos.es_app_web(plan, archivos)


def contrato_web(plan, archivos=None):
    return contratos.CONTRATO_ARRANQUE_WEB if arranque_web(plan, archivos) else ""


# ── Descubrimiento de pruebas según el formato real del proyecto (I16-6.5 · V6) ──
# El análisis es estático (AST): el código del proyecto nunca se ejecuta en este
# proceso. Lo que no es `unittest` se ejecuta en el mismo sandbox de siempre a
# través de un adaptador `unittest` generado, de modo que todos los motores
# (Docker local, Cloud Run, Azure) lo descubren sin cambios en el runner.
FORMATOS_PRUEBA = ("unittest", "pytest", "script", "vacio", "ilegible")
SUFIJO_ADAPTADOR = "_or27_g1_descubrimiento.py"
_BASES_UNITTEST = ("TestCase", "IsolatedAsyncioTestCase", "FunctionTestCase")


def _es_guarda_main(nodo):
    return (isinstance(nodo, ast.If) and isinstance(nodo.test, ast.Compare)
            and isinstance(nodo.test.left, ast.Name) and nodo.test.left.id == "__name__")


def _nombre_base(base):
    return base.attr if isinstance(base, ast.Attribute) else getattr(base, "id", "")


def _metodos_test(clase):
    return [n.name for n in clase.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test")]


def analizar_pruebas(contenido):
    """Clasifica un archivo de pruebas sin ejecutarlo.

    Devuelve formato (`unittest`, `pytest`, `script`, `vacio`, `ilegible`) y lo
    que el adaptador necesita: si hay casos `unittest`, y las funciones y métodos
    de estilo pytest que se pueden invocar sin el paquete pytest.
    """
    try:
        arbol = ast.parse(contenido)
    except (SyntaxError, ValueError):
        return {"formato": "ilegible", "unittest": False, "funciones": [], "metodos": [], "guarda_main": False}
    hay_unittest = False
    funciones, metodos = [], []
    guarda_main = False
    ejecutable = False
    derivadas = set(_BASES_UNITTEST)  # incluye las clases del archivo que heredan de una base unittest
    for nodo in arbol.body:
        if isinstance(nodo, ast.ClassDef):
            bases = {_nombre_base(b) for b in nodo.bases}
            pruebas = _metodos_test(nodo)
            if bases & derivadas or any(b.endswith("TestCase") for b in bases):
                derivadas.add(nodo.name)
                hay_unittest = hay_unittest or bool(pruebas)
            elif nodo.name.startswith("Test") and not nodo.bases:
                metodos.extend([nodo.name, m] for m in pruebas)
        elif isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if nodo.name == "load_tests":
                hay_unittest = True
            elif nodo.name.startswith("test"):
                funciones.append(nodo.name)
        elif isinstance(nodo, (ast.Import, ast.ImportFrom)):
            continue
        else:
            guarda_main = guarda_main or _es_guarda_main(nodo)
            ejecutable = ejecutable or any(
                isinstance(x, (ast.Assert, ast.Raise, ast.Call)) for x in ast.walk(nodo))
    if guarda_main and ejecutable and not hay_unittest:
        formato = "script"  # el autor definió cómo se ejecuta: `python archivo.py`
    elif hay_unittest:
        formato = "unittest"
    elif funciones or metodos:
        formato = "pytest"
    elif ejecutable:
        formato = "script"
    else:
        formato = "vacio"
    return {"formato": formato, "unittest": hay_unittest, "funciones": funciones, "metodos": metodos,
            "guarda_main": guarda_main}


_PLANTILLA_ADAPTADOR = r"""# Adaptador de descubrimiento G1 de OR27. Generado: no forma parte de la entrega.
import asyncio
import hashlib
import importlib
import importlib.util
import inspect
import json
import os
import re
import runpy
import sys
import unittest

RAIZ = os.path.dirname(os.path.abspath(__file__))
PLAN = json.loads(__PLAN__)
_MODULOS = {}


def _ruta(item):
    return os.path.join(RAIZ, *item["ruta"].split("/"))


def _cargar(item):
    if item["ruta"] in _MODULOS:
        return _MODULOS[item["ruta"]]
    if RAIZ not in sys.path:
        sys.path.insert(0, RAIZ)
    if item["modulo"]:
        modulo = importlib.import_module(item["modulo"])
    else:
        nombre = "_or27_" + hashlib.sha256(item["ruta"].encode("utf-8")).hexdigest()[:20]
        spec = importlib.util.spec_from_file_location(nombre, _ruta(item))
        modulo = importlib.util.module_from_spec(spec)
        sys.modules[nombre] = modulo
        try:
            spec.loader.exec_module(modulo)
        except BaseException:
            sys.modules.pop(nombre, None)
            raise
    _MODULOS[item["ruta"]] = modulo
    return modulo


def _script(item):
    def prueba(self):
        ruta = _ruta(item)
        ruta_previa, argv_previo = list(sys.path), list(sys.argv)
        sys.path.insert(0, os.path.dirname(ruta))
        sys.argv = [ruta]
        try:
            runpy.run_path(ruta, run_name="__main__")
        except SystemExit as salida:
            if salida.code not in (None, 0):
                self.fail("%s terminó con código de salida %r" % (item["ruta"], salida.code))
        finally:
            sys.path[:] = ruta_previa
            sys.argv = argv_previo
    prueba.__doc__ = "script de aserciones " + item["ruta"]
    return prueba


def _funcion(item, clase, nombre):
    def prueba(self):
        modulo = _cargar(item)
        dueno = getattr(modulo, clase)() if clase else modulo
        funcion = getattr(dueno, nombre)
        faltan = [p.name for p in inspect.signature(funcion).parameters.values()
                  if p.default is p.empty and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)]
        if faltan:
            self.fail("%s::%s requiere fixtures de pytest (%s) y el proyecto no declara pytest"
                      % (item["ruta"], nombre, ", ".join(faltan)))
        resultado = funcion()
        if inspect.iscoroutine(resultado):
            asyncio.run(resultado)
    prueba.__doc__ = "función de prueba %s::%s%s" % (item["ruta"], clase + "." if clase else "", nombre)
    return prueba


def _relanzar(exc):
    def prueba():
        raise exc
    return prueba


class DescubrimientoG1(unittest.TestCase):
    pass


def _registrar():
    for indice, item in enumerate(PLAN):
        base = "%02d_%s" % (indice, re.sub(r"\W", "_", item["ruta"]))
        if item["formato"] in ("script", "ilegible"):
            setattr(DescubrimientoG1, "test_script_" + base, _script(item))
            continue
        for nombre in item["funciones"]:
            setattr(DescubrimientoG1, "test_funcion_%s__%s" % (base, nombre), _funcion(item, "", nombre))
        for clase, nombre in item["metodos"]:
            setattr(DescubrimientoG1, "test_funcion_%s__%s__%s" % (base, clase, nombre), _funcion(item, clase, nombre))


_registrar()


def load_tests(loader, tests, pattern):
    suite = unittest.TestSuite()
    suite.addTests(tests)
    for item in PLAN:
        if not item["unittest"]:
            continue
        try:
            modulo = _cargar(item)
        except Exception as exc:
            suite.addTest(unittest.FunctionTestCase(_relanzar(exc), description="importación de " + item["ruta"]))
        else:
            suite.addTests(loader.loadTestsFromModule(modulo))
    return suite
"""


def _modulo_importable(ruta, rutas):
    """Nombre con puntos si el archivo es importable desde la raíz (igual criterio que `unittest discover`)."""
    partes = ruta.split("/")
    if not all(p.isidentifier() for p in [*partes[:-1], partes[-1][:-3]]):
        return ""
    if any("/".join(partes[:i]) + "/__init__.py" not in rutas for i in range(1, len(partes))):
        return ""
    return ".".join([*partes[:-1], partes[-1][:-3]])


def preparar_descubrimiento(archivos, patron):
    """Decide cómo se descubren las pruebas de `patron` según su formato real.

    Devuelve `archivos` y `patron` listos para `ejecutar_proyecto`, más
    `formatos` (ruta → formato) y `adaptador` (ruta generada o ""). Solo se
    genera adaptador cuando hay archivos que `unittest discover` no sabría
    contar: scripts de aserciones y funciones `test_*` sin pytest declarado.
    """
    rutas = {a["ruta"] for a in archivos}
    coincidentes = [a for a in archivos
                    if a["ruta"].endswith(".py") and fnmatch.fnmatch(a["ruta"].rsplit("/", 1)[-1], patron)]
    analisis = {a["ruta"]: analizar_pruebas(a["contenido"]) for a in coincidentes}
    formatos = {ruta: dato["formato"] for ruta, dato in analisis.items()}
    plano = dict(archivos=list(archivos), patron=patron, patron_original=patron, formatos=formatos,
                 adaptador="", framework="unittest")
    if not coincidentes:
        return plano
    plano["framework"] = framework = contratos.detectar_framework(archivos)
    if framework == "pytest":
        # pytest recoge por sí mismo `unittest` y `test_*`; solo los scripts necesitan adaptador.
        elegidos = [r for r, f in formatos.items() if f == "script"]
    elif all(f in ("unittest", "vacio") for f in formatos.values()):
        elegidos = []
    else:
        # Con patrón exacto el adaptador es el único punto de entrada: carga todos los archivos
        # (también los que el análisis estático da por vacíos, por si definen casos de forma dinámica).
        elegidos = list(formatos)
    nombre = re.split(r"[*?\[]", patron, maxsplit=1)[0].rstrip("_.-") + SUFIJO_ADAPTADOR
    if not elegidos or nombre in rutas or not fnmatch.fnmatch(nombre, patron):
        return plano
    plan = [{"ruta": r, "formato": formatos[r], "modulo": _modulo_importable(r, rutas),
             "unittest": formatos[r] not in ("script", "ilegible"),
             "funciones": analisis[r]["funciones"] if formatos[r] == "pytest" else [],
             "metodos": analisis[r]["metodos"] if formatos[r] == "pytest" else []} for r in sorted(elegidos)]
    codigo = _PLANTILLA_ADAPTADOR.replace("__PLAN__", repr(json.dumps(plan, ensure_ascii=True)))
    plano["archivos"] = [*archivos, {"ruta": nombre, "contenido": codigo}]
    plano["adaptador"] = nombre
    if framework != "pytest":
        # Patrón exacto: el adaptador carga los demás archivos una sola vez; con el
        # patrón original, el descubrimiento importaría (y ejecutaría) los scripts otra vez.
        plano["patron"] = nombre
    return plano


def _sin_pruebas(resultado):
    texto = f"{resultado.get('error') or ''}\n{resultado.get('salida') or ''}"
    return resultado.get("ok") is None and (
        resultado.get("categoria") == "sin_pruebas"
        or "No se descubrieron" in texto
        or ("Ran 0 tests" in texto and "NO TESTS RAN" in texto))


def diagnostico_descubrimiento(resultado, plano):
    """Texto explícito si el motor ejecutó 0 pruebas habiendo archivos de pruebas; "" en otro caso."""
    formatos = plano.get("formatos") or {}
    if not formatos or not _sin_pruebas(resultado):
        return ""
    detalle = ", ".join(f"{ruta} ({formato})" for ruta, formato in sorted(formatos.items()))
    if all(f == "vacio" for f in formatos.values()):
        causa = ("ningún archivo contiene casos unittest, funciones test_* ni aserciones ejecutables; "
                 "el archivo de pruebas debe comprobar algo")
    else:
        causa = ("el motor no llegó a ejecutar ningún caso pese a que el análisis estático encontró pruebas; "
                 "revisa la estructura de paquetes y el nombre de los archivos")
    return (f"Error de descubrimiento de pruebas: No se descubrieron pruebas ejecutables con el patrón "
            f"{plano.get('patron_original') or plano.get('patron')}. Archivos de pruebas presentes: {detalle}. "
            f"Causa: {causa}.")


def interpretar_unittest(texto, codigo_salida, motor="Docker · Python 3.13"):
    """Convierte la salida de `python -m unittest discover -v` en el resultado del contrato."""
    hallado = re.search(r"(?m)^Ran (\d+) tests? in ", texto)
    if "Ran 0 tests" in texto and "NO TESTS RAN" in texto:
        return dict(ok=None, salida=texto[-LIMITE:], error="No se descubrieron pruebas unittest.",
                    motor=motor, pruebas_ejecutadas=0)
    return dict(ok=codigo_salida == 0, salida=texto[-LIMITE:],
                error="" if codigo_salida == 0 else texto[-4000:], motor=motor,
                pruebas_ejecutadas=int(hallado.group(1)) if hallado else None)


def comando_unittest(directorio, patron):
    return ["python", "-B", "-X", "utf8", "-m", "unittest", "discover",
            "-s", directorio, "-t", directorio, "-p", patron, "-v"]


def ejecutar_proyecto(
    archivos,
    patron="test*.py",
    directorio_evidencias=None,
    arranque_web=False,
    *,
    task_id="",
    turno=1,
    runtime_spec=None,
    carril_preferido="",
):
    if not task_id:
        task_id, turno = obtener_contexto_tarea()
    meta_ctx = obtener_meta_contexto_tarea()
    carril_eff = (carril_preferido or str((runtime_spec or {}).get("runtime") or "") or meta_ctx.get("carril_preferido") or "").strip().casefold()
    pii_eff = bool((runtime_spec or {}).get("contiene_sensibles") or meta_ctx.get("contiene_sensibles"))
    if runtime_spec is None and carril_eff and carril_eff not in ("auto", "cloud_run_job"):
        runtime_spec = {"runtime": carril_eff, "contiene_sensibles": pii_eff}
    modo_env = (os.getenv("OR27_MOTOR_PRUEBAS") or "auto").strip().casefold()
    if modo_env in ("gcp", "auto") and carril_eff and carril_eff not in ("auto", "cloud_run_job"):
        es_axion_gcp = carril_eff in ("axion_arm64", "axion_spot", "gcp_axion")
        if (es_axion_gcp or not pii_eff) and _carril_externo_listo(carril_eff) is not None:
            from . import gcp_ejecucion
            return gcp_ejecucion.ejecutar_proyecto(
                archivos, patron, directorio_evidencias, arranque_web,
                task_id=task_id, turno=turno, runtime_spec=runtime_spec,
            )
    motor = _motor_resuelto()
    if motor == "gcp":
        from . import gcp_ejecucion
        return gcp_ejecucion.ejecutar_proyecto(
            archivos, patron, directorio_evidencias, arranque_web,
            task_id=task_id, turno=turno, runtime_spec=runtime_spec,
        )
    if motor == "azure":
        pipeline = (os.getenv("OR27_AZURE_PIPELINE") or "legacy").casefold()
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
        return dict(ok=None, salida="", error="OR27_MOTOR_PRUEBAS debe ser gcp, auto, local o azure.", motor=motor)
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
                           *comando_unittest("/trabajo", patron))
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
            return interpretar_unittest(texto, proc.returncode)


def ejecutar(codigo, *, task_id="", turno=1, runtime_spec=None):
    if not task_id:
        task_id, turno = obtener_contexto_tarea()
    meta_ctx = obtener_meta_contexto_tarea()
    if runtime_spec is None and meta_ctx.get("carril_preferido") and meta_ctx["carril_preferido"] not in ("auto", "cloud_run_job"):
        runtime_spec = {
            "runtime": meta_ctx["carril_preferido"],
            "contiene_sensibles": bool(meta_ctx.get("contiene_sensibles")),
        }
    modo = (os.getenv("OR27_MOTOR_PRUEBAS") or "auto").strip().casefold()
    if modo in ("gcp", "auto"):
        from . import gcp_ejecucion

        rt_solicitado = str((runtime_spec or {}).get("runtime") or "").strip().casefold()
        es_axion_gcp = rt_solicitado in ("axion_arm64", "axion_spot", "gcp_axion")
        bloqueado_ext = bool((runtime_spec or {}).get("contiene_sensibles") or (runtime_spec or {}).get("strict_region"))
        if rt_solicitado and (es_axion_gcp or not bloqueado_ext) and _carril_externo_listo(rt_solicitado) is not None:
            return gcp_ejecucion.ejecutar_programa(codigo, task_id=task_id, turno=turno, runtime_spec=runtime_spec)
        if gcp_ejecucion.gcp_runner_disponible()[0]:
            return gcp_ejecucion.ejecutar_programa(codigo, task_id=task_id, turno=turno, runtime_spec=runtime_spec)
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


_PATRON_TEST_NODE_RE = re.compile(
    r"(?:^|/)(?:test[_.-][^/]+|[^/]+\.(?:test|spec))\.(?:m?js|cjs|m?ts)$",
    re.I,
)


def detectar_pruebas_node(archivos: list[dict]) -> list[str]:
    """Descubre rutas de pruebas Node.js / TypeScript (`*.test.ts`, `*.test.mjs`, `*.test.js`, `test_*.ts`)."""
    rutas = []
    for item in archivos or ():
        r = str(item.get("ruta") or "").strip()
        if r and _PATRON_TEST_NODE_RE.search(r):
            rutas.append(r)
    return sorted(dict.fromkeys(rutas))


def ejecutar_pruebas_node_aisladas(
    archivos: list[dict],
    *,
    timeout_s: float = 25.0,
    task_id: str = "",
    turno: int = 1,
) -> dict:
    """Ejecuta suites `node:test` de JS/TS exclusivamente en contenedor aislado (Cloud Run Polyglot Runner o Docker `node:22-alpine`), jamás directo en host (U-1.1)."""
    if not task_id:
        task_id, turno = obtener_contexto_tarea()

    archivos_test = detectar_pruebas_node(archivos)
    if not archivos_test:
        return {"ok": None, "salida": "", "error": "No se descubrieron archivos *.test.{js,mjs,ts}.", "motor": "Node.js --test (contenedor)"}

    tiene_ts = any(
        r.casefold().endswith((".ts", ".mts")) or str(a.get("ruta") or "").casefold().endswith((".ts", ".mts"))
        for r in archivos_test
        for a in (archivos or ())
    )

    if _motor_resuelto() == "gcp":
        from . import gcp_ejecucion

        res_gcp = gcp_ejecucion.ejecutar_proyecto(
            archivos,
            patron="*.test.*",
            task_id=task_id,
            turno=turno,
            runtime_spec={
                "runtime": "node",
                "comando_id": "node_test",
                "timeout_s": int(max(10, min(300, float(timeout_s)))),
                "archivos_test": archivos_test,
            },
        )
        return {**res_gcp, "archivos_ejecutados": archivos_test}

    ident_node = _imagen_por_tag(IMAGEN_NODE, int(time.monotonic() // 60))
    if not ident_node:
        return {
            "ok": None,
            "salida": "",
            "error": (
                "Ejecución directa de node.exe en host deshabilitada por política Zero-Trust (U-1.1): "
                "aprovisiona Cloud Run Polyglot Runner o la imagen Docker local `node:22-alpine`."
            ),
            "motor": "Contenedor Node.js no disponible",
            "archivos_ejecutados": archivos_test,
        }

    with TURNO:
        with tempfile.TemporaryDirectory(prefix="or27-node-test-", ignore_cleanup_errors=True) as tmp:
            base = Path(tmp).resolve()
            for archivo in archivos or ():
                ruta = (base / archivo["ruta"]).resolve()
                if not ruta.is_relative_to(base):
                    raise ValueError("Ruta de proyecto inválida en pruebas Node.")
                ruta.parent.mkdir(parents=True, exist_ok=True)
                ruta.write_text(archivo["contenido"], encoding="utf-8")

            nombre = "or27-node-" + uuid.uuid4().hex
            cmd_node = ["node", "--no-warnings"]
            if tiene_ts:
                cmd_node.append("--experimental-strip-types")
            cmd_node.extend(["--test", *archivos_test])

            args = _docker(
                "run",
                "--rm",
                "--network=none",
                "--read-only",
                "--pull=never",
                "--user=65534:65534",
                "--cap-drop=ALL",
                "--security-opt=no-new-privileges",
                "--memory=256m",
                "--memory-swap=256m",
                "--cpus=0.75",
                "--pids-limit=32",
                "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=32m",
                "--workdir=/trabajo",
                "--log-driver=none",
                "--name",
                nombre,
                "-v",
                base.as_posix() + ":/trabajo:ro",
                ident_node,
                *cmd_node,
            )
            try:
                res = subprocess.run(
                    args,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    timeout=timeout_s,
                    creationflags=FLAGS,
                )
            except subprocess.TimeoutExpired:
                subprocess.run(_docker("rm", "-f", nombre), capture_output=True, timeout=12, creationflags=FLAGS)
                return {
                    "ok": False,
                    "salida": "",
                    "error": f"Las pruebas Node/TypeScript en contenedor superaron el plazo de {timeout_s}s.",
                    "motor": "Docker · Node.js 22 (--network=none)",
                    "archivos_ejecutados": archivos_test,
                }
            except OSError as exc:
                return {"ok": None, "salida": "", "error": str(exc), "motor": "Docker · Node.js 22"}

            texto = ((res.stdout or b"") + (res.stderr or b"")).decode("utf-8", "replace")
            if res.returncode in (125, 126, 127):
                return {"ok": None, "salida": "", "error": texto[-4000:], "motor": "Docker · Node.js 22"}
            return {
                "ok": res.returncode == 0,
                "salida": texto[-LIMITE:],
                "error": "" if res.returncode == 0 else texto[-4000:],
                "motor": "Docker · Node.js 22 (--network=none)",
                "archivos_ejecutados": archivos_test,
            }
