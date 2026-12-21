"""Aceptación independiente derivada del contrato público y ejecutada fuera de la entrega."""
import ast
import hashlib
import time
from pathlib import Path
from types import SimpleNamespace

from . import estado as db
from . import ejecucion
from .contratos import VERIFICACION, exigir, revisar_archivos
from .proveedores import Fallo

NOMBRE = "or27_verificacion.py"
PATRON = "or27*_verificacion.py"


def requerido(plan):
    return any(ruta.casefold().endswith(".py") for paso in plan for ruta in paso["rutas"])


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
Cuando el contrato no fije el tipo de un identificador, incluye variantes textuales y enteras en vez de asumir una restricción que no fue solicitada.
Si deben crearse subcarpetas, prueba también una base y padres que todavía no existen; no crees previamente la base en setUp ni exijas esa precondición.
Cuando añadas o cambies una consulta SQL o una migración, ejecuta la API pública sobre una base migrada con filas de la versión anterior. Comprueba que los alias y columnas existen, que las filas legadas participan en agregaciones y que la consulta respeta orden y paginación.
En composiciones monetarias, respeta el orden de las funciones públicas: obtén primero el total con impuestos y aplica después el descuento a ese total, sin sustituirlo por una fórmula con otro orden.
Si hay crear y eliminar sin prohibición de reutilización, prueba eliminar y volver a crear el mismo ID; la unicidad se exige entre registros vigentes, no como restricción histórica permanente.
En totales_por_cliente comprueba que cada elemento sea un par (cliente, total), sin campos auxiliares, además de la agregación, orden y paginación.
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
Cuando el identificador no tenga tipo fijado, conserva variantes textuales y enteras. No confundas «no se exige un tipo» con «se prohíben otros tipos».
Si se crean subcarpetas, conserva o añade el caso con base y padres inexistentes. No cambies la implementación del producto.
Corrige errores de la propia suite, como llamar propiedades como métodos, construir datos inválidos antes de ejercitar la API o medir PRAGMA en una conexión distinta.
En composiciones monetarias, conserva el orden total con impuestos y después descuento. No impongas una fórmula distinta ni restricciones históricas de IDs eliminados que el contrato no fija.
En totales_por_cliente exige pares (cliente, total), sin campos auxiliares en la estructura de retorno.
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
