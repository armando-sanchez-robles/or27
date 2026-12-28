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
    """Determina si el plan entrega módulos Node.js/TypeScript/JavaScript verificables (incluyendo `.js`, `.jsx`, `.tsx`, salvo bundles estáticos HTML puros) (B5)."""
    rutas_plan = [ruta.casefold() for paso in plan for ruta in paso.get("rutas", ())]
    if any(r.endswith((".ts", ".tsx", ".mts", ".mjs", ".cjs")) for r in rutas_plan):
        return not requerido(plan)
    tiene_js = any(r.endswith((".js", ".jsx")) for r in rutas_plan)
    es_estatico_html = any(r.endswith((".html", ".htm")) for r in rutas_plan) and not any(
        r.endswith("package.json") or "server." in r or ".test." in r for r in rutas_plan
    )
    if tiene_js and not es_estatico_html and not requerido(plan):
        return True
    return False


def requerido_node_adicional(plan):
    """Detecta proyectos mixtos (Python + Node/TS) para ejecutar también pruebas/verificación Node además de Python (B5)."""
    if not requerido(plan):
        return False
    rutas_plan = [ruta.casefold() for paso in plan for ruta in paso.get("rutas", ())]
    return any(r.endswith((".ts", ".tsx", ".mts", ".mjs", ".cjs")) or ".test.js" in r for r in rutas_plan)


_RX_EXPORT_NODE = re.compile(
    r"^\s*export\s+(?:default\s+)?(?:async\s+)?(?:function|class|const|let)\s+([A-Za-z_$][A-Za-z0-9_$]*[^\n{;]{0,100})",
    re.M,
)


MIN_ASERCIONES_SUITE = 3
_RX_ASERCION_NODE = re.compile(r"\bassert(?:\.\w+)?\s*\([^;\n]*")
_RX_ASERCION_NODE_TRIVIAL = re.compile(
    r"""assert(?:\.ok)?\s*\(\s*(?:true|1|!0|!!1|['"][^'"]+['"])\s*[,)]"""
    r"""|assert\.(?:equal|strictEqual|deepEqual|deepStrictEqual)\s*\(\s*([\w.'"]+)\s*,\s*\1\s*[,)]"""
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
    # I16-3.3: mismas exigencias que la suite Python, por texto porque no hay AST de JS.
    sin_comentarios = re.sub(r"/\*.*?\*/|//[^\n]*", "", contenido, flags=re.S)
    aserciones = _RX_ASERCION_NODE.findall(sin_comentarios)
    reales = [a for a in aserciones if not _RX_ASERCION_NODE_TRIVIAL.match(a)]
    exigir(
        len(reales) >= MIN_ASERCIONES_SUITE,
        f"La suite Node necesita al menos {MIN_ASERCIONES_SUITE} aserciones reales no triviales.",
    )
    casos = len(re.findall(r"\b(?:test|it)(?:\.\w+)?\s*\(", sin_comentarios))
    omitidos = len(re.findall(r"\b(?:test|it)\.(?:skip|todo)\s*\(|\bskip\s*:\s*(?!false)|\btodo\s*:\s*(?!false)", sin_comentarios))
    exigir(casos > 0 and omitidos * 2 <= casos, "La suite Node omite más de la mitad de sus casos.")
    exigir(
        bool(re.search(r"""(?:from\s+|import\s*\(\s*|require\s*\(\s*)['"]\.{1,2}/""", sin_comentarios)),
        "La suite Node no importa ningún módulo del producto.",
    )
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


def _constante_de_verdad(nodo):
    """Devuelve True/False si la expresión tiene un valor de verdad fijo sin ejecutar nada, o None."""
    if isinstance(nodo, ast.Constant):
        return bool(nodo.value)
    if isinstance(nodo, ast.UnaryOp) and isinstance(nodo.op, ast.Not):
        interno = _constante_de_verdad(nodo.operand)
        return None if interno is None else not interno
    if isinstance(nodo, ast.Compare) and len(nodo.ops) == 1:
        izq, der, op = nodo.left, nodo.comparators[0], nodo.ops[0]
        if isinstance(izq, ast.Constant) and isinstance(der, ast.Constant):
            try:
                return {
                    ast.Eq: izq.value == der.value, ast.NotEq: izq.value != der.value,
                    ast.Is: izq.value is der.value, ast.IsNot: izq.value is not der.value,
                }.get(type(op))
            except Exception:
                return None
        # Lo mismo a ambos lados: x == x, f(a) is f(a) no cuenta como comprobación.
        if ast.dump(izq) == ast.dump(der):
            if isinstance(op, (ast.Eq, ast.Is, ast.LtE, ast.GtE)):
                return True
            if isinstance(op, (ast.NotEq, ast.IsNot, ast.Lt, ast.Gt)):
                return False
        # len(x) >= 0 y len(x) > -1 son ciertas para cualquier x.
        if (
            isinstance(izq, ast.Call) and isinstance(izq.func, ast.Name) and izq.func.id == "len"
            and isinstance(der, ast.Constant) and isinstance(der.value, (int, float))
            and ((isinstance(op, ast.GtE) and der.value <= 0) or (isinstance(op, ast.Gt) and der.value < 0))
        ):
            return True
    if isinstance(nodo, ast.BoolOp):
        valores = [_constante_de_verdad(v) for v in nodo.values]
        if isinstance(nodo.op, ast.Or) and any(v is True for v in valores):
            return True
        if isinstance(nodo.op, ast.And) and all(v is True for v in valores):
            return True
    return None


_CONSTRUCTORES_SIEMPRE_NO_NULOS = {"object", "list", "dict", "set", "tuple", "str", "bytes", "int", "float"}


def _es_asercion_trivial_ast(nodo: ast.AST) -> bool:
    """Aserción que pasa con cualquier producto: no comprueba nada (I16-3.3)."""
    if isinstance(nodo, ast.Assert):
        return _constante_de_verdad(nodo.test) is True
    if isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Attribute):
        nombre, args = nodo.func.attr, nodo.args
        if nombre in ("assertTrue", "assertFalse", "assert_") and args:
            esperado = nombre != "assertFalse"
            return _constante_de_verdad(args[0]) is esperado
        if nombre in ("assertEqual", "assertEquals", "assertIs", "assertCountEqual", "assertListEqual",
                      "assertDictEqual", "assertSequenceEqual", "assertAlmostEqual", "assertLessEqual",
                      "assertGreaterEqual") and len(args) >= 2:
            if ast.dump(args[0]) == ast.dump(args[1]):
                return True
            if isinstance(args[0], ast.Constant) and isinstance(args[1], ast.Constant):
                return True
        if nombre in ("assertNotEqual", "assertIsNot", "assertLess", "assertGreater", "assertIn", "assertNotIn") and len(args) >= 2:
            if all(_solo_literales(a) for a in args[:2]):
                return True
        if nombre in ("assertIsNotNone", "assertIsNone", "assertIsInstance") and args:
            a0 = args[0]
            if isinstance(a0, ast.Constant) or _solo_literales(a0):
                return True
            if isinstance(a0, ast.Call) and isinstance(a0.func, ast.Name) and a0.func.id in _CONSTRUCTORES_SIEMPRE_NO_NULOS:
                return True
    return False


def _solo_literales(nodo) -> bool:
    return all(
        isinstance(n, (ast.Constant, ast.List, ast.Tuple, ast.Set, ast.Dict, ast.Load, ast.expr_context,
                       ast.UnaryOp, ast.USub, ast.UAdd))
        for n in ast.walk(nodo)
    )


def _es_llamada_de_asercion(nodo) -> bool:
    return (
        isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Attribute)
        and (nodo.func.attr.startswith("assert") or nodo.func.attr == "raises")
    )


def _es_omitida(funcion) -> bool:
    """Prueba que no se ejecuta: decorada con skip o cuyo primer paso es skipTest/SkipTest."""
    for deco in funcion.decorator_list:
        objetivo = deco.func if isinstance(deco, ast.Call) else deco
        nombre = objetivo.attr if isinstance(objetivo, ast.Attribute) else getattr(objetivo, "id", "")
        if nombre == "skip":
            return True
        if nombre in ("skipIf", "skipUnless") and isinstance(deco, ast.Call) and deco.args:
            fijo = _constante_de_verdad(deco.args[0])
            if fijo is not None and fijo is (nombre == "skipIf"):
                return True
    cuerpo = [n for n in funcion.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
    if cuerpo:
        primero = cuerpo[0]
        if isinstance(primero, ast.Expr) and isinstance(primero.value, ast.Call):
            f = primero.value.func
            if (isinstance(f, ast.Attribute) and f.attr == "skipTest") or getattr(f, "id", "") == "skip":
                return True
        if isinstance(primero, ast.Raise) and primero.exc is not None and "SkipTest" in ast.dump(primero.exc):
            return True
        if isinstance(primero, ast.Return):
            return True
    return False


def _nodos_alcanzables(nodos):
    """Recorre el cuerpo saltando lo que nunca se ejecuta: ramas de condición fija y código tras return/raise."""
    for nodo in nodos:
        if isinstance(nodo, (ast.If, ast.While)):
            fijo = _constante_de_verdad(nodo.test)
            if fijo is not True:
                yield from _nodos_alcanzables(nodo.orelse)
            if fijo is not False:
                yield from _nodos_alcanzables(nodo.body)
            continue
        if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        yield nodo
        for campo in ("body", "orelse", "finalbody"):
            yield from _nodos_alcanzables(getattr(nodo, campo, None) or ())
        for manejador in getattr(nodo, "handlers", None) or ():
            yield from _nodos_alcanzables(manejador.body)
        if isinstance(nodo, (ast.Return, ast.Raise)):
            return


def _aserciones_de(sentencia):
    """Aserciones de una sentencia simple (sin entrar en cuerpos anidados, que se recorren aparte)."""
    if isinstance(sentencia, ast.Assert):
        yield sentencia
        return
    partes = []
    for campo, valor in ast.iter_fields(sentencia):
        if campo in ("body", "orelse", "finalbody", "handlers"):
            continue
        partes.extend(valor if isinstance(valor, list) else [valor])
    for parte in partes:
        if isinstance(parte, ast.AST):
            for sub in ast.walk(parte):
                if _es_llamada_de_asercion(sub):
                    yield sub


def _fuentes_producto(arbol, modulos_producto, rutas_producto):
    """Nombres del módulo de pruebas que apuntan al producto: imports y rutas literales (I16-3.3)."""
    nombres = set()
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            for alias in nodo.names:
                if alias.name.split(".")[0] in modulos_producto or alias.name in modulos_producto:
                    nombres.add((alias.asname or alias.name).split(".")[0])
        elif isinstance(nodo, ast.ImportFrom):
            raiz = (nodo.module or "").split(".")[0]
            if nodo.level or raiz in modulos_producto or (nodo.module or "") in modulos_producto:
                nombres.update(alias.asname or alias.name for alias in nodo.names)
            elif not nodo.module:
                nombres.update(a.asname or a.name for a in nodo.names if a.name in modulos_producto)
    return nombres


def _menciona_producto(nodo, nombres, modulos_producto, rutas_producto) -> bool:
    for sub in ast.walk(nodo):
        if isinstance(sub, ast.Name) and sub.id in nombres:
            return True
        if isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name) and sub.value.id == "self" and ("self." + sub.attr) in nombres:
            return True
        if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
            texto = sub.value.replace("\\", "/")
            if "OR27_BASE_URL" in texto or "OR27_DB_PATH" in texto:
                return True
            if texto in modulos_producto or any(texto == r or texto.endswith("/" + r) or r in texto.split() for r in rutas_producto):
                return True
    return False


def analizar_suite(codigo: str, rutas_producto=()) -> dict:
    """Cuenta lo que una suite unittest comprueba de verdad (I16-3.3).

    `aserciones`: aserciones no triviales en pruebas que se ejecutan y en código
    alcanzable. `dependientes`: cuántas de ellas usan un valor que viene del
    producto (módulo importado, ruta del producto o URL del runner).
    `omitidas`/`pruebas`: para rechazar suites mayoritariamente omitidas.
    """
    arbol = ast.parse(codigo)
    rutas = [str(r).replace("\\", "/") for r in rutas_producto or () if str(r).casefold().endswith(".py")]
    modulos = set()
    for r in rutas:
        sin_ext = r[:-3]
        modulos.add(sin_ext.replace("/", "."))
        modulos.update(parte for parte in sin_ext.split("/") if parte and parte != "__init__")
    nombres = _fuentes_producto(arbol, modulos, rutas)
    funciones = [n for n in ast.walk(arbol) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    # Propagación: una variable asignada desde algo que menciona al producto también lo es.
    for _ in range(6):
        antes = len(nombres)
        for nodo in ast.walk(arbol):
            valor, destinos = None, []
            if isinstance(nodo, ast.Assign):
                valor, destinos = nodo.value, nodo.targets
            elif isinstance(nodo, (ast.AnnAssign, ast.AugAssign)) and nodo.value is not None:
                valor, destinos = nodo.value, [nodo.target]
            elif isinstance(nodo, (ast.With, ast.AsyncWith)):
                for item in nodo.items:
                    if item.optional_vars is not None and _menciona_producto(item.context_expr, nombres, modulos, rutas):
                        destinos_w = [item.optional_vars]
                        for d in destinos_w:
                            for sub in ast.walk(d):
                                if isinstance(sub, ast.Name):
                                    nombres.add(sub.id)
                continue
            elif isinstance(nodo, (ast.For, ast.AsyncFor)):
                valor, destinos = nodo.iter, [nodo.target]
            if valor is None or not _menciona_producto(valor, nombres, modulos, rutas):
                continue
            for d in destinos:
                for sub in ast.walk(d):
                    if isinstance(sub, ast.Name):
                        nombres.add(sub.id)
                    elif isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name) and sub.value.id == "self":
                        nombres.add("self." + sub.attr)
        if len(nombres) == antes:
            break
    pruebas = [f for f in funciones if f.name.startswith("test_")]
    omitidas = [f for f in pruebas if _es_omitida(f)]
    activas = [f for f in funciones if f not in omitidas]
    total = dependientes = 0
    for funcion in activas:
        for sentencia in _nodos_alcanzables(funcion.body):
            bloque_raises = (
                isinstance(sentencia, (ast.With, ast.AsyncWith))
                and any(_es_llamada_de_asercion(i.context_expr) for i in sentencia.items)
            )
            for asercion in _aserciones_de(sentencia):
                if _es_asercion_trivial_ast(asercion):
                    continue
                total += 1
                contexto = sentencia if bloque_raises else asercion
                if _menciona_producto(contexto, nombres, modulos, rutas):
                    dependientes += 1
    return {
        "aserciones": total,
        "dependientes": dependientes,
        "pruebas": len(pruebas),
        "omitidas": len(omitidas),
        "conoce_producto": bool(modulos),
        "importa_producto": bool(nombres),
    }


def contar_aserciones_ast(codigo: str, *, excluir_triviales: bool = False) -> int:
    """Cuenta aserciones estructurales (`assert ...`, `self.assert*`, `pytest.raises`) para impedir suites vacías o degeneradas (U-2.1 · B5).

    Con `excluir_triviales` solo cuentan las de `analizar_suite`: no triviales,
    alcanzables y en pruebas no omitidas (I16-3.3).
    """
    try:
        arbol = ast.parse(codigo)
    except SyntaxError:
        return 0
    if excluir_triviales:
        return analizar_suite(codigo)["aserciones"]
    total = 0
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Assert) or _es_llamada_de_asercion(nodo):
            total += 1
    return total


def validar_suite(
    obj,
    obligatorias=(),
    web=False,
    *,
    min_aserciones: int = 1,
    exigir_no_triviales: bool = True,
    rutas_producto=(),
):
    archivos = revisar_archivos(obj, [NOMBRE])
    contenido = archivos[0]["contenido"]
    encontradas = nombres_pruebas(contenido)
    exigir(encontradas, "La suite independiente no contiene pruebas unittest.")
    exigir(set(obligatorias) <= encontradas,
           "La suite independiente eliminó comprobaciones contractuales anteriores.")
    analisis = analizar_suite(contenido, rutas_producto)
    conteo_real = analisis["aserciones"] if exigir_no_triviales else contar_aserciones_ast(contenido)
    if min_aserciones > 0:
        exigir(
            conteo_real >= min_aserciones,
            f"La suite independiente necesita al menos {min_aserciones} aserciones reales no triviales "
            f"(tiene {conteo_real}); no cuentan las de pruebas omitidas ni las de ramas que nunca se ejecutan.",
        )
    exigir(
        analisis["omitidas"] * 2 <= analisis["pruebas"],
        "La suite independiente omite más de la mitad de sus pruebas.",
    )
    if rutas_producto and analisis["conoce_producto"] and not web:
        exigir(
            analisis["dependientes"] >= 1,
            "La suite independiente no comprueba ningún valor devuelto por el producto: "
            "debe importar el módulo bajo prueba y afirmar sobre sus resultados.",
        )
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


def rutas_producto_plan(plan) -> list[str]:
    """Módulos Python del producto según el plan, sin contar sus propias pruebas."""
    salida = []
    for paso in plan or ():
        for ruta in paso.get("rutas", ()):
            nombre = str(ruta).replace("\\", "/").rsplit("/", 1)[-1].casefold()
            if nombre.endswith(".py") and not nombre.startswith(("test", "pruebas", "or27", "conftest")):
                salida.append(str(ruta).replace("\\", "/"))
    return sorted(set(salida))


class _MutadorRetornoConstante(ast.NodeTransformer):
    """Sustituye el cuerpo de cada función por `return None` conservando firma y docstring."""

    def __init__(self):
        self.mutadas = 0

    def _mutar(self, nodo):
        self.generic_visit(nodo)
        cuerpo = []
        if nodo.body and isinstance(nodo.body[0], ast.Expr) and isinstance(getattr(nodo.body[0], "value", None), ast.Constant) \
                and isinstance(nodo.body[0].value.value, str):
            cuerpo.append(nodo.body[0])
        cuerpo.append(ast.Return(value=ast.Constant(value=None)))
        nodo.body = cuerpo
        nodo.decorator_list = [
            d for d in nodo.decorator_list
            if (d.attr if isinstance(d, ast.Attribute) else getattr(d, "id", "")) in
            ("staticmethod", "classmethod", "property", "setter")
        ]
        self.mutadas += 1
        return nodo

    visit_FunctionDef = _mutar
    visit_AsyncFunctionDef = _mutar


def mutar_producto(archivos) -> tuple[list[dict], int]:
    """Copia del producto con todas sus funciones devolviendo None (I16-3.3).

    Es la mutación mínima: una suite que también pasa contra esta copia no
    distingue un producto correcto de uno vacío. Los archivos de prueba y los
    que no son Python se dejan igual. Devuelve (archivos, funciones mutadas).
    """
    salida, total = [], 0
    for archivo in archivos or ():
        ruta = str(archivo.get("ruta") or "")
        nombre = ruta.replace("\\", "/").rsplit("/", 1)[-1].casefold()
        contenido_a = archivo.get("contenido")
        if (
            not nombre.endswith(".py")
            or nombre.startswith(("test", "pruebas", "or27", "conftest"))
            or not isinstance(contenido_a, str)
        ):
            salida.append(archivo)
            continue
        try:
            arbol = ast.parse(contenido_a)
        except SyntaxError:
            salida.append(archivo)
            continue
        mutador = _MutadorRetornoConstante()
        arbol = ast.fix_missing_locations(mutador.visit(arbol))
        if not mutador.mutadas:
            salida.append(archivo)
            continue
        total += mutador.mutadas
        salida.append(dict(archivo, contenido=ast.unparse(arbol) + "\n"))
    return salida, total


def guardar_suite(t, archivo, modelo, evento, reparacion=None, *, nombre_archivo: str = NOMBRE):
    flow = t["flujo"]
    turno = db.turno_actual(t)
    raiz = db.TASKS / t["id"] / "verificacion"
    destino = raiz / f"turno-{turno}-{nombre_archivo}" if reparacion is None else (
        raiz / f"turno-{turno}-ronda-{flow['ronda']}-{evento}-{nombre_archivo}")
    db.guardar(destino, archivo["contenido"])
    digest = hashlib.sha256(destino.read_bytes()).hexdigest()
    meta = {
        "turno": turno, "modelo": modelo, "evento": evento, "sha256": digest,
        "archivo": str(destino.relative_to(db.TASKS / t["id"]).as_posix()),
        "runtime": "node" if nombre_archivo == NOMBRE_NODE else "python",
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
    es_py = requerido(t["plan"])
    es_node = requerido_node(t["plan"])
    if not es_py and not es_node:
        return None
    from . import motor

    flow = t["flujo"]
    turno = motor.turno(t)
    meta = flow.get("verificacion_independiente", {})
    nombre_obj = NOMBRE_NODE if es_node else NOMBRE
    if meta.get("turno") == turno and meta.get("archivo"):
        return {"ruta": nombre_obj, "contenido": contenido_actual(t)}
    if meta.get("archivo"):
        anteriores = flow.setdefault("suites_anteriores", [])
        if all(item["archivo"] != meta["archivo"] for item in anteriores):
            anteriores.append(meta)
    rutas_planeadas = sorted({r for paso in (t.get("plan") or ()) for r in paso.get("rutas", ())})
    if es_node:
        prompt_n = motor.instruccion(
            "Diseña únicamente pruebas ciegas de aceptación en JavaScript ESM para el turno actual usando "
            "`node:test` y `node:assert/strict`, sin ver la implementación. "
            f"Entrega exactamente `{NOMBRE_NODE}`. No uses `child_process`, `http.request` ni `fetch`.",
            solicitud=motor.solicitud(t),
            requisitos=[{"id": f"R{i}", "texto": c} for i, c in enumerate(flow["criterios"], 1)],
            rutas_planeadas=rutas_planeadas,
            interfaces=interfaces_publicas_node(motor.archivos_trabajo(t)),
        )
        try:
            salida_n, modelo_n, evento_n = selector.pedir(
                f"Turno {turno} · Diseño de verificación independiente Node",
                "revision",
                prompt_n,
                VERIFICACION,
                validar_suite_node,
                autores={flow.get("planificador", "")},
            )
        except Fallo as exc:
            flow["verificacion_independiente"] = {"turno": turno, "runtime": "node", "error": str(exc)}
            db.actualizar(t)
            return None
        return guardar_suite(t, salida_n[0], modelo_n, evento_n, nombre_archivo=NOMBRE_NODE)
    previas = [m for m in metas_suites(t) if m.get("runtime", "python") == "python"]
    nombres_anteriores = set()
    for previa in previas:
        nombres_anteriores.update(nombres_pruebas(contenido_meta(t, previa)))
    contrato = ejecucion.contrato_web(t["plan"], motor.archivos_trabajo(t))
    from . import alineacion_defensas, prompts_registro

    cabecera_verif = prompts_registro.texto_canonico_plantilla("verificador_g2")
    prompt = alineacion_defensas.limpiar_anclas_latencia_verificador(motor.instruccion(cabecera_verif + "\n" + """Diseña únicamente las pruebas nuevas de aceptación para el turno actual, sin ver la implementación.
Entrega exactamente or27_verificacion.py con unittest y biblioteca estándar. Prueba solo la API pública descrita por la petición y las interfaces.
Las pruebas anteriores se conservan en módulos separados y se ejecutarán junto con este archivo: no las reescribas ni repitas sus nombres.
Cubre los requisitos nuevos y su composición con el comportamiento heredado, incluidos tipos, límites y no regresión cuando correspondan. No inventes requisitos ni uses oráculos de evaluación.
Cuando el contrato no fije un tipo o precondición (por ejemplo, rutas padre existentes), contempla las variantes válidas sin asumir restricciones no solicitadas.
Cuando añadas o cambies una consulta SQL o una migración, ejecuta la API pública sobre una base migrada con filas de la versión anterior. Comprueba que los alias y columnas existen, que las filas legadas participan en agregaciones y que la consulta respeta orden y paginación.
Respeta el orden de operaciones, la unicidad entre registros vigentes (salvo prohibición explícita de reutilización) y la estructura pública de retorno exacta definida por el contrato, sin campos auxiliares no solicitados.
Las pruebas deben ser deterministas, independientes entre sí y no requerir red ni archivos fuera de temporales. Cada prueba cita los identificadores R de sus criterios en su docstring.
Importa el módulo bajo prueba e incluye al menos tres aserciones sobre valores que devuelve el producto; no omitas pruebas con skip ni dejes aserciones que pasen con cualquier implementación.
No incluyas la implementación ni datos concretos de oráculos ocultos. Devuelve solo el archivo de pruebas nuevas.""" + (
            "\nEl runner ya habrá arrancado la aplicación antes de ejecutar esta suite. Usa OR27_BASE_URL para las "
            "peticiones HTTP y OR27_DB_PATH para comprobar SQLite; no lances ni detengas procesos del servidor.\n"
            + contrato if contrato else ""),
        solicitud=motor.solicitud(t),
        requisitos=[{"id": f"R{i}", "texto": c} for i, c in enumerate(flow["criterios"], 1)],
        rutas_planeadas=rutas_planeadas,
        interfaces=interfaces_publicas(motor.archivos_trabajo(t)), suite_anterior=sorted(nombres_anteriores),
        contrato_arranque=contrato))
    try:
        salida, modelo, evento = selector.pedir(
            f"Turno {turno} · Diseño de verificación independiente", "revision", prompt, VERIFICACION,
            lambda x: validar_suite(
                x,
                web=bool(contrato),
                min_aserciones=MIN_ASERCIONES_SUITE,
                rutas_producto=rutas_producto_plan(t.get("plan")),
            ),
            autores={flow.get("planificador", "")})
    except Fallo as exc:
        flow["verificacion_independiente"] = {"turno": turno, "error": str(exc)}
        db.actualizar(t)
        return None
    return guardar_suite(t, salida[0], modelo, evento)


def reparar(t, selector, resultado, juicio, *, revisor: str = ""):
    from . import motor

    flow = t["flujo"]
    meta = flow.get("verificacion_independiente", {})
    if not meta.get("archivo") or meta.get("runtime") == "node" or resultado.get("ok") is not False:
        return False
    turno = db.turno_actual(t)
    salida_fallos = (resultado.get("salida") or "") + (resultado.get("error") or "")
    for candidato in metas_suites(t):
        if candidato.get("runtime") == "node":
            continue
        modulo = NOMBRE if candidato.get("turno") == turno else f"or27_t{candidato['turno']}_verificacion.py"
        if modulo in salida_fallos or modulo[:-3] in salida_fallos:
            meta = candidato
            break
    anterior = contenido_meta(t, meta)
    min_asserts = max(1, contar_aserciones_ast(anterior, excluir_triviales=True))
    prompt = motor.instruccion("""Corrige únicamente las expectativas inválidas de esta suite unittest y devuélvela completa.
El revisor del producto propuso APROBADO pese a sus fallos. Usa el contrato original para decidir qué expectativas sobran.
Conserva exactamente los nombres de todas las pruebas y toda comprobación contractual válida; no elimines ni debilites casos para obtener un éxito.
Cuando el contrato no fije un tipo o precondición (por ejemplo, rutas padre existentes), conserva las variantes válidas sin asumir restricciones no solicitadas. No cambies la implementación del producto.
Corrige errores de la propia suite, como llamar propiedades como métodos, construir datos inválidos antes de ejercitar la API o inspeccionar estado persistido en una instancia desconectada distinta de la que ejercita la API.
Respeta el orden de operaciones, la unicidad entre registros vigentes y la estructura pública de retorno exacta definida por el contrato, sin campos auxiliares no solicitados.
Devuelve exactamente or27_verificacion.py, con biblioteca estándar y pruebas deterministas.""" + (
            "\nSi la aplicación web usa el contrato build-v1, conserva el arranque controlado por el runner: "
            "usa OR27_BASE_URL y OR27_DB_PATH, sin lanzar ni detener el servidor desde la suite."
            if ejecucion.arranque_web(t["plan"], motor.archivos_trabajo(t)) else ""),
        solicitud=motor.solicitud(t), criterios=flow["criterios"], suite_anterior=anterior,
        resultado=resultado, revision=juicio, contrato_arranque=ejecucion.contrato_web(t["plan"], motor.archivos_trabajo(t)))
    revisor_id = (revisor or juicio.get("revisor") or "").strip()
    autores = motor.autores_entrega(t) | {flow.get("planificador", ""), meta.get("modelo", ""), revisor_id}
    autores.discard("")
    try:
        salida, modelo, evento = selector.pedir(
            f"Turno {turno} · Reparación de verificación independiente", "revision", prompt, VERIFICACION,
            lambda x: validar_suite(
                x,
                nombres_pruebas(anterior),
                web=ejecucion.arranque_web(t["plan"], motor.archivos_trabajo(t)),
                min_aserciones=min_asserts,
            ),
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


MSG_SUITE_NO_DISCRIMINA = (
    "La suite independiente no discrimina: también termina en verde contra una copia del producto "
    "en la que todas las funciones devuelven None. Su resultado no sirve como evidencia."
)


def _exigir_suite_que_discrimina(t, archivos, suites, resultado):
    """Prueba por mutación mínima sobre una suite que acaba de pasar (I16-3.3).

    Ejecuta las mismas suites contra el producto mutado. Si vuelven a pasar, el
    verde original no demuestra nada y el resultado se degrada a no concluyente
    (`ok=None`), lo que impide aprobar por la vía de los vetos deterministas.
    Se hace una vez por versión de las suites; el veredicto queda en el flujo.
    Los proyectos web se excluyen: su suite habla por HTTP con un servidor que
    el producto mutado no puede arrancar, así que la mutación no informa.
    """
    from . import motor

    flow = t["flujo"]
    if ejecucion.arranque_web(t["plan"], motor.archivos_trabajo(t)):
        return resultado
    huella = hashlib.sha256("\n".join(sorted(
        hashlib.sha256(su["contenido"].encode("utf-8")).hexdigest() for su in suites
    )).encode("ascii")).hexdigest()
    previa = flow.get("mutacion_verificacion") or {}
    if previa.get("suites_sha256") != huella:
        mutados, n_funciones = mutar_producto(archivos)
        registro = {"suites_sha256": huella, "funciones_mutadas": n_funciones, "turno": db.turno_actual(t), "ronda": flow["ronda"]}
        if not n_funciones:
            registro["discrimina"] = None
            registro["motivo"] = "El producto no define funciones que mutar."
        else:
            _, destino_mut = motor.destino_evidencias(t, "mutacion", PATRON)
            try:
                res_mut = ejecucion.ejecutar_proyecto([*mutados, *suites], PATRON, str(destino_mut), arranque_web=False)
            except (ValueError, OSError, Fallo) as exc:
                res_mut = dict(ok=None, salida="", error=str(exc))
            registro["discrimina"] = None if res_mut.get("ok") is None else res_mut.get("ok") is False
            if res_mut.get("ok") is None:
                registro["motivo"] = (res_mut.get("error") or "Ejecución de la mutación no concluyente.")[:300]
        flow["mutacion_verificacion"] = previa = registro
    if previa.get("discrimina") is False:
        return dict(resultado, ok=None, error=MSG_SUITE_NO_DISCRIMINA, suite_no_discrimina=True)
    return resultado


def ejecutar(t, archivos):
    from . import motor, seguridad_llm

    seguridad_llm.exigir_permiso_agente("verificador_g2", "ejecutar_contenedor", task_id=t["id"], turno=db.turno_actual(t))
    t["flujo"]["plazo_verificador_asimetrico_s"] = plazo_verificador_asimetrico(15.0)
    es_py = requerido(t["plan"])
    es_node = requerido_node(t["plan"])
    if not es_py and not es_node:
        return None
    flow = t["flujo"]
    meta = flow.get("verificacion_independiente", {})
    turno = db.turno_actual(t)
    if not meta.get("archivo"):
        return None
    inicio = time.monotonic()
    error = None
    if es_node:
        relativo, _ = motor.destino_evidencias(t, "independiente", "node-verificacion")
        try:
            suites_n = []
            for item in metas_suites(t):
                if item.get("runtime") != "node":
                    continue
                nombre_n = NOMBRE_NODE if item.get("turno") == turno else f"or27_t{item['turno']}_verificacion.test.mjs"
                suites_n.append({"ruta": nombre_n, "contenido": contenido_meta(t, item)})
            resultado = ejecucion.ejecutar_pruebas_node_aisladas([*archivos, *suites_n], task_id=t["id"], turno=turno)
        except (ValueError, OSError, Fallo) as exc:
            resultado = dict(ok=None, salida="", error=str(exc), motor="Contenedor Node.js")
            error = exc if isinstance(exc, Fallo) else Fallo("motor", str(exc))
        if error is None and resultado.get("ok") is None and resultado.get("error"):
            error = Fallo("evidencia", resultado["error"])
        texto_n = resultado.get("salida") or resultado.get("error", "")
        db.guardar(db.TASKS / t["id"] / "pruebas" / f"turno-{turno}-independiente-node-ronda-{flow['ronda']}.txt", texto_n)
        db.registrar(t["id"], f"Turno {turno} · Verificación independiente Node", "verificacion",
                     SimpleNamespace(clave=meta.get("modelo", "desconocido"), version="22"),
                     "Verificación ciega node:test derivada del contrato público.",
                     time.monotonic() - inicio, resultado.get("motor", "Contenedor Node.js"), None, error)
        salida_n = dict(resultado, turno=turno, ronda=flow["ronda"], origen="independiente", directorio=relativo.as_posix())
        flow.setdefault("pruebas_independientes", []).append(salida_n)
        db.actualizar(t)
        return salida_n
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
    if resultado.get("ok") is True:
        resultado = _exigir_suite_que_discrimina(t, archivos, suites, resultado)
        if resultado.get("ok") is None:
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
