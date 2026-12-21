import ast
import hashlib
import json
import re
import xml.etree.ElementTree as ET

VERSION = 1
PERFIL = "python-3.13-slim"
FRAMEWORKS = {"pytest", "unittest"}
SALIDAS = {"resultado.json", "junit.xml", "pruebas.log", "build.log", "servidor.log"}
CONTRATO_ARRANQUE_WEB = (
    "Contrato de arranque web build-v1: app.py debe aceptar HOST, PORT y DB_PATH desde el entorno. "
    "OR27 asigna HOST=127.0.0.1, un PORT libre y una ruta SQLite temporal. El runner arranca el servidor "
    "y comprueba su disponibilidad antes de ejecutar las pruebas; estas reciben OR27_BASE_URL y OR27_DB_PATH. "
    "Las pruebas no deben arrancar ni detener el servidor por su cuenta."
)
OK_CATEGORIA = {
    "exito": True,
    "pruebas_fallidas": False,
    "build_fallido": False,
    "sin_pruebas": None,
    "contrato_invalido": None,
    "dependencia_no_soportada": None,
    "infraestructura": None,
    "timeout": None,
    "error_recoleccion": None,
    "evidencia_invalida": None,
}
LIMITES = {
    "segundos": 600,
    "archivos": 500,
    "bytes_proyecto": 5 * 1024 * 1024,
    "bytes_dependencias_comprimidas": 100 * 1024 * 1024,
    "bytes_dependencias_extraidas": 250 * 1024 * 1024,
    "archivos_evidencias": 64,
    "bytes_por_evidencia": 4 * 1024 * 1024,
    "bytes_evidencias": 16 * 1024 * 1024,
}
REQUISITO = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._-]*(?:\[[A-Za-z0-9._,-]+\])?"
    r"(?:\s*(?:===|==|>=|<=|~=|!=|>|<)\s*[A-Za-z0-9*+!_.-]+"
    r"(?:\s*,\s*(?:===|==|>=|<=|~=|!=|>|<)\s*[A-Za-z0-9*+!_.-]+)*)?$"
)
PATRON_PRUEBAS = re.compile(r"[A-Za-z0-9_*?.-]{1,40}$")


class ErrorEjecucion(ValueError):
    def __init__(self, categoria, mensaje):
        if categoria not in OK_CATEGORIA:
            raise ValueError("Categoría de ejecución desconocida")
        super().__init__(mensaje)
        self.categoria = categoria


def resultado(categoria, mensaje="", **campos):
    if categoria not in OK_CATEGORIA:
        raise ValueError("Categoría de ejecución desconocida")
    salida = {
        "ok": OK_CATEGORIA[categoria],
        "salida": "",
        "error": mensaje if OK_CATEGORIA[categoria] is not True else "",
        "motor": "Azure ACI · Python 3.13",
        "categoria": categoria,
    }
    salida.update(campos)
    salida["ok"] = OK_CATEGORIA[categoria]
    salida["categoria"] = categoria
    return salida


def normalizar_resultado(actual):
    if not isinstance(actual, dict) or "ok" not in actual:
        raise ValueError("Resultado de ejecución inválido")
    categoria = actual.get("categoria")
    if not categoria:
        if actual.get("pruebas_descubiertas") == 0:
            categoria = "sin_pruebas"
        elif actual["ok"] is True:
            categoria = "exito"
        elif actual["ok"] is False:
            categoria = "pruebas_fallidas"
        elif "No se descubrieron" in actual.get("error", ""):
            categoria = "sin_pruebas"
        else:
            categoria = "infraestructura"
    if categoria not in OK_CATEGORIA:
        raise ValueError("Categoría de ejecución desconocida")
    if actual.get("limpieza") not in (None, "terminada") and actual.get("estado") == "terminado_con_limpieza_pendiente":
        categoria = "infraestructura"
    salida = dict(actual)
    salida["categoria"] = categoria
    salida["ok"] = OK_CATEGORIA[categoria]
    salida.setdefault("motor", "Azure ACI · Python 3.13")
    salida.setdefault("salida", "")
    salida.setdefault("error", "")
    return salida


def hash_manifiesto(datos):
    return hashlib.sha256(json.dumps(datos, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def detectar_framework(archivos, independiente=False):
    if independiente:
        return "unittest"
    for archivo in archivos:
        nombre = archivo["ruta"].rsplit("/", 1)[-1].casefold()
        contenido = archivo["contenido"]
        if nombre == "requirements.txt" and re.search(r"(?im)^\s*pytest(?:\s|$|[<>=!~])", contenido):
            return "pytest"
        if nombre in ("pytest.ini", "tox.ini") and "[pytest]" in contenido:
            return "pytest"
        if nombre == "pyproject.toml" and "[tool.pytest.ini_options]" in contenido:
            return "pytest"
        if nombre.endswith(".py"):
            try:
                arbol = ast.parse(contenido)
            except SyntaxError:
                continue
            for nodo in ast.walk(arbol):
                if isinstance(nodo, ast.Import) and any(x.name.split(".")[0] == "pytest" for x in nodo.names):
                    return "pytest"
                if isinstance(nodo, ast.ImportFrom) and nodo.module and nodo.module.split(".")[0] == "pytest":
                    return "pytest"
    return "unittest"


def es_app_web(plan, archivos=None):
    rutas = {ruta.casefold() for paso in plan for ruta in paso.get("rutas", [])}
    rutas.update(archivo["ruta"].casefold() for archivo in archivos or [])
    if "app.py" not in rutas:
        return False
    if any(ruta.endswith(".html") for ruta in rutas):
        return True
    texto = " ".join((paso.get("titulo", "") + " " + paso.get("instruccion", "")).casefold() for paso in plan)
    return bool(re.search(r"\b(?:flask|fastapi|uvicorn|http\.server|servidor web|api rest|api json|endpoints?)\b", texto))


def hay_requisitos(texto):
    for original in texto.splitlines():
        linea = original.split(" #", 1)[0].strip()
        if linea and not linea.startswith("#"):
            return True
    return False


def manifiesto_para(archivos, independiente=False, arranque_web=False):
    requisitos = next((a for a in archivos if a["ruta"].casefold() == "requirements.txt"), None)
    framework = detectar_framework(archivos, independiente)
    resolver = bool(requisitos and (hay_requisitos(requisitos["contenido"]) or framework == "pytest"))
    datos = {
        "version": VERSION,
        "perfil": PERFIL,
        "dependencias": {"archivo": "requirements.txt" if resolver else "",
                         "modo": "resolver_wheels" if resolver else "sin_dependencias"},
        "build": {"compileall": True},
        "arranque": {"tipo": "web_python", "entrada": "app.py"} if arranque_web else {"tipo": "ninguno"},
        "pruebas": {
            "framework": framework,
            "patron": "or27*_verificacion.py" if independiente else "test*.py",
            "minimo": 1,
        },
        "salidas": sorted(SALIDAS),
        "limites": dict(LIMITES),
    }
    return validar_manifiesto(datos)


def validar_manifiesto(datos):
    if not isinstance(datos, dict) or set(datos) != {"version", "perfil", "dependencias", "build", "arranque", "pruebas", "salidas", "limites"}:
        raise ErrorEjecucion("contrato_invalido", "El manifiesto no tiene los campos obligatorios.")
    if type(datos["version"]) is not int or datos["version"] != VERSION or datos["perfil"] != PERFIL:
        raise ErrorEjecucion("contrato_invalido", "La versión o el perfil del manifiesto no está admitido.")
    dependencias = datos["dependencias"]
    if not isinstance(dependencias, dict) or set(dependencias) != {"archivo", "modo"}:
        raise ErrorEjecucion("contrato_invalido", "La sección de dependencias es inválida.")
    if dependencias["modo"] not in ("resolver_wheels", "sin_dependencias"):
        raise ErrorEjecucion("contrato_invalido", "El modo de dependencias no está admitido.")
    if dependencias["archivo"] != ("requirements.txt" if dependencias["modo"] == "resolver_wheels" else ""):
        raise ErrorEjecucion("contrato_invalido", "El archivo de dependencias no coincide con el modo.")
    if not isinstance(datos["build"], dict) or set(datos["build"]) != {"compileall"} or type(datos["build"]["compileall"]) is not bool:
        raise ErrorEjecucion("contrato_invalido", "La sección build es inválida.")
    arranque = datos["arranque"]
    if not isinstance(arranque, dict) or set(arranque) not in ({"tipo"}, {"tipo", "entrada"}):
        raise ErrorEjecucion("contrato_invalido", "La sección de arranque es inválida.")
    if arranque["tipo"] == "web_python":
        if arranque != {"tipo": "web_python", "entrada": "app.py"}:
            raise ErrorEjecucion("contrato_invalido", "El arranque web solo admite app.py.")
    elif arranque != {"tipo": "ninguno"}:
        raise ErrorEjecucion("contrato_invalido", "El tipo de arranque no está admitido.")
    pruebas = datos["pruebas"]
    if not isinstance(pruebas, dict) or set(pruebas) != {"framework", "patron", "minimo"}:
        raise ErrorEjecucion("contrato_invalido", "La sección de pruebas es inválida.")
    if pruebas["framework"] not in FRAMEWORKS:
        raise ErrorEjecucion("contrato_invalido", "El framework de pruebas no está admitido.")
    if not isinstance(pruebas["patron"], str) or not PATRON_PRUEBAS.fullmatch(pruebas["patron"]) or not pruebas["patron"].endswith(".py"):
        raise ErrorEjecucion("contrato_invalido", "El patrón de pruebas es inválido.")
    if type(pruebas["minimo"]) is not int or not 1 <= pruebas["minimo"] <= 100000:
        raise ErrorEjecucion("contrato_invalido", "El mínimo de pruebas es inválido.")
    salidas = datos["salidas"]
    if not isinstance(salidas, list) or len(salidas) != len(set(salidas)) or set(salidas) != SALIDAS:
        raise ErrorEjecucion("contrato_invalido", "Las salidas deben pertenecer al catálogo cerrado.")
    limites = datos["limites"]
    if not isinstance(limites, dict) or set(limites) != set(LIMITES):
        raise ErrorEjecucion("contrato_invalido", "Los límites no tienen el esquema esperado.")
    for clave, maximo in LIMITES.items():
        if type(limites[clave]) is not int or not 1 <= limites[clave] <= maximo:
            raise ErrorEjecucion("contrato_invalido", f"El límite {clave} está fuera del máximo permitido.")
    return datos


def validar_requirements(texto):
    if not isinstance(texto, str) or "\0" in texto:
        raise ErrorEjecucion("contrato_invalido", "requirements.txt debe ser texto UTF-8 válido.")
    for numero, original in enumerate(texto.splitlines(), 1):
        linea = original.split(" #", 1)[0].strip()
        if not linea or linea.startswith("#"):
            continue
        if linea.endswith("\\"):
            raise ErrorEjecucion("contrato_invalido", f"requirements.txt:{numero}: continuaciones no admitidas en el MVP.")
        if not REQUISITO.fullmatch(linea):
            raise ErrorEjecucion("dependencia_no_soportada", f"requirements.txt:{numero}: dependencia u opción no admitida.")
    return True


def analizar_junit(datos):
    if not isinstance(datos, bytes) or not datos or len(datos) > LIMITES["bytes_por_evidencia"]:
        raise ErrorEjecucion("evidencia_invalida", "JUnit vacío o demasiado grande.")
    if re.search(rb"<!\s*(?:DOCTYPE|ENTITY)", datos, re.I):
        raise ErrorEjecucion("evidencia_invalida", "JUnit con declaraciones DTD no admitidas.")
    try:
        raiz = ET.fromstring(datos)
    except (ET.ParseError, UnicodeError, ValueError) as exc:
        raise ErrorEjecucion("evidencia_invalida", "JUnit XML inválido.") from exc
    if raiz.tag == "testsuite":
        suites = [raiz]
    elif raiz.tag == "testsuites":
        suites = list(raiz.findall("testsuite"))
    else:
        raise ErrorEjecucion("evidencia_invalida", "La raíz JUnit no es testsuite ni testsuites.")
    if not suites:
        raise ErrorEjecucion("evidencia_invalida", "JUnit sin suites.")
    totales = {"pruebas_descubiertas": 0, "pruebas_ejecutadas": 0,
               "pruebas_fallidas": 0, "errores": 0, "omitidas": 0}
    for suite in suites:
        try:
            pruebas = int(suite.attrib.get("tests", len(suite.findall("testcase"))))
            descubiertas = int(suite.attrib.get("discovered", pruebas))
            ejecutadas = int(suite.attrib.get("executed", max(0, pruebas - int(suite.attrib.get("skipped", 0)))))
            fallos = int(suite.attrib.get("failures", 0))
            errores = int(suite.attrib.get("errors", 0))
            omitidas = int(suite.attrib.get("skipped", 0))
        except ValueError as exc:
            raise ErrorEjecucion("evidencia_invalida", "Contadores JUnit inválidos.") from exc
        if (min(pruebas, descubiertas, ejecutadas, fallos, errores, omitidas) < 0
                or fallos + errores + omitidas > pruebas or ejecutadas > descubiertas):
            raise ErrorEjecucion("evidencia_invalida", "Contadores JUnit incoherentes.")
        totales["pruebas_descubiertas"] += descubiertas
        totales["pruebas_ejecutadas"] += ejecutadas
        totales["pruebas_fallidas"] += fallos
        totales["errores"] += errores
        totales["omitidas"] += omitidas
    return totales
