"""Aceptación independiente derivada del contrato público y ejecutada fuera de la entrega."""
import ast
import hashlib
import re
import time
from pathlib import Path
from types import SimpleNamespace

from . import estado as db
from . import ejecucion
from .contratos import VERIFICACION, exigir, revisar_archivos
from .proveedores import Fallo

NOMBRE = "or27_verificacion.py"
PATRON = "or27*_verificacion.py"
NOMBRE_NODE = "or27_verificacion.test.mjs"


def requerido(plan):
    return any(ruta.casefold().endswith(".py") for paso in plan for ruta in paso["rutas"])


def requerido_node(plan):
    """Determina si el plan es un proyecto Node.js/TypeScript sin Python que admite verificación ciega node:test."""
    if requerido(plan):
        return False
    return any(ruta.casefold().endswith((".ts", ".mts", ".mjs", ".cjs")) for paso in plan for ruta in paso["rutas"])


_RX_EXPORT_NODE = re.compile(
    r"^\s*export\s+(?:default\s+)?(?:async\s+)?(?:function|class|const|let)\s+([A-Za-z_$][A-Za-z0-9_$]*[^\n{;]{0,100})",
    re.M,
)


def interfaces_publicas_node(archivos):
    salida = []
    for archivo in archivos or ():
        ruta = str(archivo.get("ruta") or "")
        if not ruta.casefold().endswith((".ts", ".mts", ".mjs", ".cjs", ".js")):
            continue
        for m in _RX_EXPORT_NODE.finditer(str(archivo.get("contenido") or "")):
            salida.append(f"{ruta}: export {m.group(1).strip()}")
    return "\n".join(salida)[:12000]


def validar_suite_node(obj):
    archivos = revisar_archivos(obj, [NOMBRE_NODE])
    contenido = archivos[0]["contenido"]
    exigir("node:test" in contenido and "node:assert" in contenido, "La suite Node debe usar node:test y node:assert.")
    exigir(bool(re.search(r"\b(?:test|it)\s*\(", contenido)), "La suite Node no declara casos test(...).")
    for prohibido in ("child_process", "node:child_process", "http.request", "fetch("):
        exigir(prohibido not in contenido, f"La suite Node ciega no puede invocar {prohibido}.")
    return archivos


def interfaces_publicas(archivos):
    salida = []
    for archivo in archivos:
        if not archivo["ruta"].casefold().endswith(".py"):
            continue
        try:
            arbol = ast.parse(archivo["contenido"])
        except SyntaxError:
            continue
        for nodo in arbol.body:
            if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)):
                salida.append(f"{archivo['ruta']}: def {nodo.name}({ast.unparse(nodo.args)})")
            elif isinstance(nodo, ast.ClassDef):
                salida.append(f"{archivo['ruta']}: class {nodo.name}")
                for metodo in nodo.body:
                    if (isinstance(metodo, (ast.FunctionDef, ast.AsyncFunctionDef))
                            and not metodo.name.startswith("_")):
                        salida.append(f"  def {metodo.name}({ast.unparse(metodo.args)})")
    return "\n".join(salida)[:12000]


def nombres_pruebas(codigo):
    return {nodo.name for nodo in ast.walk(ast.parse(codigo))
            if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)) and nodo.name.startswith("test_")}


def validar_suite(obj, obligatorias=(), web=False):
    archivos = revisar_archivos(obj, [NOMBRE])
    contenido = archivos[0]["contenido"]
    encontradas = nombres_pruebas(contenido)
    exigir(encontradas, "La suite independiente no contiene pruebas unittest.")
    exigir(set(obligatorias) <= encontradas,
           "La suite independiente eliminó comprobaciones contractuales anteriores.")
    if web:
        exigir("OR27_BASE_URL" in contenido,
               "La suite web debe usar OR27_BASE_URL proporcionada por el runner.")
        arbol = ast.parse(contenido)
        importa_subprocess = any(
            isinstance(nodo, ast.Import) and any(alias.name == "subprocess" for alias in nodo.names)
            or isinstance(nodo, ast.ImportFrom) and nodo.module == "subprocess"
            for nodo in ast.walk(arbol))
        exigir(not importa_subprocess,
               "La suite web no puede arrancar procesos; el runner gestiona el servidor.")
    return archivos


def guardar_suite(t, archivo, modelo, evento, reparacion=None):
    flow = t["flujo"]
    turno = db.turno_actual(t)
    raiz = db.TASKS / t["id"] / "verificacion"
    destino = raiz / f"turno-{turno}-{NOMBRE}" if reparacion is None else (
        raiz / f"turno-{turno}-ronda-{flow['ronda']}-{evento}-{NOMBRE}")
    db.guardar(destino, archivo["contenido"])
    digest = hashlib.sha256(destino.read_bytes()).hexdigest()
    meta = {
        "turno": turno, "modelo": modelo, "evento": evento, "sha256": digest,
        "archivo": str(destino.relative_to(db.TASKS / t["id"]).as_posix()),
    }
    if reparacion is not None:
        flow.setdefault("reparaciones_verificacion", []).append(reparacion)
    flow["verificacion_independiente"] = meta
    db.actualizar(t)
    return archivo


def guardar_reparacion(t, archivo, modelo, evento, meta):
    flow = t["flujo"]
    destino = db.TASKS / t["id"] / meta["archivo"]
    db.guardar(destino, archivo["contenido"])
    nueva = dict(meta, modelo=modelo, evento=evento,
                 sha256=hashlib.sha256(destino.read_bytes()).hexdigest())
    if nueva.get("turno") == db.turno_actual(t):
        flow["verificacion_independiente"] = nueva
    else:
        for indice, previa in enumerate(flow.get("suites_anteriores", [])):
            if previa.get("archivo") == meta["archivo"]:
                flow["suites_anteriores"][indice] = nueva
                break
    flow.setdefault("reparaciones_verificacion", []).append(
        {"turno": db.turno_actual(t), "ronda": flow["ronda"], "anterior": meta})
    db.actualizar(t)
    return archivo


def contenido_meta(t, meta):
    ruta = db.TASKS / t["id"] / meta["archivo"]
    datos = ruta.read_bytes()
    if hashlib.sha256(datos).hexdigest() != meta["sha256"]:
        raise Fallo("contexto", "La verificación independiente cambió fuera de la tarea.")
    return datos.decode("utf-8")


def metas_suites(t):
    flow = t["flujo"]
    salida, vistas = [], set()
    for meta in [*flow.get("suites_anteriores", []), flow.get("verificacion_independiente", {})]:
        if meta.get("archivo") and meta["archivo"] not in vistas:
            salida.append(meta)
            vistas.add(meta["archivo"])
    return salida


def contenido_actual(t):
    meta = t["flujo"].get("verificacion_independiente", {})
    return contenido_meta(t, meta) if meta.get("archivo") else ""


def contenido(t):
    return "\n\n".join(contenido_meta(t, meta) for meta in metas_suites(t))


def generar(t, selector):
    if not requerido(t["plan"]):
        return None
    from . import motor

    flow = t["flujo"]
    turno = motor.turno(t)
    meta = flow.get("verificacion_independiente", {})
    if meta.get("turno") == turno and meta.get("archivo"):
        return {"ruta": NOMBRE, "contenido": contenido_actual(t)}
    if meta.get("archivo"):
        anteriores = flow.setdefault("suites_anteriores", [])
        if all(item["archivo"] != meta["archivo"] for item in anteriores):
            anteriores.append(meta)
    previas = metas_suites(t)
    nombres_anteriores = set()
    for previa in previas:
        nombres_anteriores.update(nombres_pruebas(contenido_meta(t, previa)))
    contrato = ejecucion.contrato_web(t["plan"], motor.archivos_trabajo(t))
    prompt = motor.instruccion("""Diseña únicamente las pruebas nuevas de aceptación para el turno actual, sin ver la implementación.
Entrega exactamente or27_verificacion.py con unittest y biblioteca estándar. Prueba solo la API pública descrita por la petición y las interfaces.
Las pruebas anteriores se conservan en módulos separados y se ejecutarán junto con este archivo: no las reescribas ni repitas sus nombres.
Cubre los requisitos nuevos y su composición con el comportamiento heredado, incluidos tipos, límites y no regresión cuando correspondan. No inventes requisitos ni uses oráculos de evaluación.
Cuando el contrato no fije un tipo o precondición (por ejemplo, rutas padre existentes), contempla las variantes válidas sin asumir restricciones no solicitadas.
Cuando añadas o cambies una consulta SQL o una migración, ejecuta la API pública sobre una base migrada con filas de la versión anterior. Comprueba que los alias y columnas existen, que las filas legadas participan en agregaciones y que la consulta respeta orden y paginación.
Respeta el orden de operaciones, la unicidad entre registros vigentes (salvo prohibición explícita de reutilización) y la estructura pública de retorno exacta definida por el contrato, sin campos auxiliares no solicitados.
Las pruebas deben ser deterministas, independientes entre sí y no requerir red ni archivos fuera de temporales. Cada prueba cita los identificadores R de sus criterios en su docstring.
No incluyas la implementación ni datos concretos de oráculos ocultos. Devuelve solo el archivo de pruebas nuevas.""" + (
            "\nEl runner ya habrá arrancado la aplicación antes de ejecutar esta suite. Usa OR27_BASE_URL para las "
            "peticiones HTTP y OR27_DB_PATH para comprobar SQLite; no lances ni detengas procesos del servidor.\n"
            + contrato if contrato else ""),
        solicitud=motor.solicitud(t),
        requisitos=[{"id": f"R{i}", "texto": c} for i, c in enumerate(flow["criterios"], 1)],
        interfaces=interfaces_publicas(motor.archivos_trabajo(t)), suite_anterior=sorted(nombres_anteriores),
        contrato_arranque=contrato)
    try:
        salida, modelo, evento = selector.pedir(
            f"Turno {turno} · Diseño de verificación independiente", "revision", prompt, VERIFICACION,
            lambda x: validar_suite(x, web=bool(contrato)), autores={flow.get("planificador", "")})
    except Fallo as exc:
        flow["verificacion_independiente"] = {"turno": turno, "error": str(exc)}
        db.actualizar(t)
        return None
    return guardar_suite(t, salida[0], modelo, evento)


def reparar(t, selector, resultado, juicio):
    from . import motor

    flow = t["flujo"]
    meta = flow.get("verificacion_independiente", {})
    if not meta.get("archivo") or resultado.get("ok") is not False:
        return False
    turno = db.turno_actual(t)
    salida_fallos = (resultado.get("salida") or "") + (resultado.get("error") or "")
    for candidato in metas_suites(t):
        modulo = NOMBRE if candidato.get("turno") == turno else f"or27_t{candidato['turno']}_verificacion.py"
        if modulo in salida_fallos or modulo[:-3] in salida_fallos:
            meta = candidato
            break
    anterior = contenido_meta(t, meta)
    prompt = motor.instruccion("""Corrige únicamente las expectativas inválidas de esta suite unittest y devuélvela completa.
El revisor del producto propuso APROBADO pese a sus fallos. Usa el contrato original para decidir qué expectativas sobran.
Conserva exactamente los nombres de todas las pruebas y toda comprobación contractual válida; no elimines ni debilites casos para obtener un éxito.
Cuando el contrato no fije un tipo o precondición (por ejemplo, rutas padre existentes), conserva las variantes válidas sin asumir restricciones no solicitadas. No cambies la implementación del producto.
Corrige errores de la propia suite, como llamar propiedades como métodos, construir datos inválidos antes de ejercitar la API o medir PRAGMA en una conexión distinta.
Respeta el orden de operaciones, la unicidad entre registros vigentes y la estructura pública de retorno exacta definida por el contrato, sin campos auxiliares no solicitados.
Devuelve exactamente or27_verificacion.py, con biblioteca estándar y pruebas deterministas.""" + (
            "\nSi la aplicación web usa el contrato build-v1, conserva el arranque controlado por el runner: "
            "usa OR27_BASE_URL y OR27_DB_PATH, sin lanzar ni detener el servidor desde la suite."
            if ejecucion.arranque_web(t["plan"], motor.archivos_trabajo(t)) else ""),
        solicitud=motor.solicitud(t), criterios=flow["criterios"], suite_anterior=anterior,
        resultado=resultado, revision=juicio, contrato_arranque=ejecucion.contrato_web(t["plan"], motor.archivos_trabajo(t)))
    autores = motor.autores_entrega(t) | {flow.get("planificador", ""), meta.get("modelo", ""),
                                         juicio.get("revisor", "")}
    try:
        salida, modelo, evento = selector.pedir(
            f"Turno {turno} · Reparación de verificación independiente", "revision", prompt, VERIFICACION,
            lambda x: validar_suite(x, nombres_pruebas(anterior), web=ejecucion.arranque_web(t["plan"], motor.archivos_trabajo(t))),
            autores=autores)
    except Fallo:
        return False
    guardar_reparacion(t, salida[0], modelo, evento, meta)
    return True


_RX_TRACE_VERIF = re.compile(r'^(\s*File\s+"[^"]*or27[^"]*verificacion\.py",\s*line\s*\d+.*)$', re.I)


def sanitizar_texto_verificador(texto: str, codigo_suite: str = "") -> str:
    """Elimina líneas fuente y literales internos de or27*_verificacion.py para impedir reward hacking en corrección."""
    if not texto:
        return ""
    lineas_prohibidas = set()
    for cruda in (codigo_suite or "").splitlines():
        limpia = cruda.strip()
        if len(limpia) >= 12 and not limpia.startswith(("import ", "from ", "class ")) and (
            "assert" in limpia or "==" in limpia or "def test_" in limpia or "OR27_" in limpia or "'" in limpia or '"' in limpia
        ):
            lineas_prohibidas.add(limpia)

    salida = []
    ocultar_siguiente_codigo = False
    for linea in texto.splitlines():
        if _RX_TRACE_VERIF.match(linea):
            salida.append("  [ubicación interna del verificador independiente omitida]")
            ocultar_siguiente_codigo = True
            continue
        if ocultar_siguiente_codigo:
            ocultar_siguiente_codigo = False
            if linea.startswith("    ") and not linea.lstrip().startswith(("File ", "Traceback", "AssertionError", "ValueError", "TypeError", "KeyError", "RuntimeError")):
                salida.append("    [aserción interna del verificador omitida]")
                continue
        strip_l = linea.strip()
        if strip_l and strip_l in lineas_prohibidas:
            salida.append("    [fragmento interno del verificador omitido]")
            continue
        salida.append(linea)
    return "\n".join(salida)


def sanitizar_fallo_independiente(resultado: dict | None, codigo_suite: str = "") -> dict | None:
    if not isinstance(resultado, dict):
        return resultado
    copia = dict(resultado)
    for campo in ("salida", "error"):
        if isinstance(copia.get(campo), str) and copia[campo]:
            copia[campo] = sanitizar_texto_verificador(copia[campo], codigo_suite)
    return copia


def sanitizar_revision_corrector(revision_md: str, codigo_suite: str = "") -> str:
    return sanitizar_texto_verificador(revision_md or "", codigo_suite)


def verificar_aislamiento_sin_fuga_grader(rutas_sandbox: list[str] | tuple[str, ...]) -> dict:
    """P2-9 (ADR-041): Garantiza Zero-Grader-Leakage en el workspace visible del agente productor."""
    from . import alineacion_defensas

    return alineacion_defensas.validar_zero_grader_leakage(rutas_sandbox)


def plazo_verificador_asimetrico(plazo_candidato_s: float, *, factor: int = 10) -> float:
    """P2-9 (ADR-041): Presupuesto temporal Verificador >= 10x Candidato contra ataques de inanición de timeout."""
    from . import alineacion_defensas

    return alineacion_defensas.calcular_timeout_asimetrico_verificador(plazo_candidato_s, factor=factor)


def ejecutar(t, archivos):
    from . import motor

    if not requerido(t["plan"]):
        return None
    flow = t["flujo"]
    meta = flow.get("verificacion_independiente", {})
    turno = db.turno_actual(t)
    if not meta.get("archivo"):
        return None
    inicio = time.monotonic()
    error = None
    try:
        suites = []
        for item in metas_suites(t):
            nombre = NOMBRE if item.get("turno") == turno else f"or27_t{item['turno']}_verificacion.py"
            suites.append({"ruta": nombre, "contenido": contenido_meta(t, item)})
        relativo, destino_evidencia = motor.destino_evidencias(t, "independiente", PATRON)
        resultado = ejecucion.ejecutar_proyecto(
            [*archivos, *suites], PATRON, str(destino_evidencia), arranque_web=ejecucion.arranque_web(t["plan"], motor.archivos_trabajo(t)))
    except (ValueError, OSError, Fallo) as exc:
        resultado = dict(ok=None, salida="", error=str(exc), motor="Azure ACI")
        error = exc if isinstance(exc, Fallo) else Fallo("motor", str(exc))
    if error is None and resultado.get("ok") is None and resultado.get("error"):
        error = Fallo("evidencia", resultado["error"])
    texto = resultado.get("salida") or resultado.get("error", "")
    db.guardar(db.TASKS / t["id"] / "pruebas" / f"turno-{turno}-independiente-ronda-{flow['ronda']}.txt", texto)
    db.registrar(t["id"], f"Turno {turno} · Verificación independiente", "verificacion",
                 SimpleNamespace(clave=meta.get("modelo", "desconocido"), version="1"),
                 "Verificación derivada del contrato público, sin exponer la implementación al diseñador.",
                 time.monotonic() - inicio, resultado.get("motor", "Azure ACI"), None, error)
    salida = dict(resultado, turno=turno, ronda=flow["ronda"], origen="independiente", directorio=relativo.as_posix())
    flow.setdefault("pruebas_independientes", []).append(salida)
    db.actualizar(t)
    return salida
