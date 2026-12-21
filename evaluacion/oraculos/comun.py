import importlib
import json
import sys
import unicodedata
from pathlib import Path


def normalizar(valor):
    texto = str(valor).lower()
    return "".join(c for c in unicodedata.normalize("NFD", texto) if not unicodedata.combining(c))


def exigir(condicion, mensaje):
    if not condicion:
        raise AssertionError(mensaje)


def conceptos(texto, *requisitos):
    for requisito in requisitos:
        alternativas = (requisito,) if isinstance(requisito, str) else requisito
        exigir(any(normalizar(a) in texto for a in alternativas),
               "Falta el concepto: " + " / ".join(alternativas))


def exigir_plan(datos):
    claves = [k for k in datos if k == "plan" or k.startswith("plan_")]
    exigir(claves and any(datos[k] for k in claves), "Falta un plan ordenado con contenido")


def informe(root):
    ruta = root / "entrega" / "informe.json"
    exigir(ruta.is_file(), "No se entregó informe.json")
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    for clave in ("resumen", "componentes", "hallazgos", "pruebas", "limites"):
        exigir(clave in datos, f"Falta {clave} en el informe")
    exigir(isinstance(datos["hallazgos"], list) and datos["hallazgos"], "No hay hallazgos")
    return datos, normalizar(json.dumps(datos, ensure_ascii=False))


def cargar(root, nombre):
    proyecto = root / "proyecto"
    sys.path.insert(0, str(proyecto if proyecto.is_dir() else root))
    try:
        return importlib.import_module(nombre)
    finally:
        sys.path.pop(0)


def error(esperado, funcion, *args, **kwargs):
    try:
        funcion(*args, **kwargs)
    except esperado:
        return
    if isinstance(esperado, tuple):
        nombres = "/".join(e.__name__ for e in esperado)
    else:
        nombres = esperado.__name__
    raise AssertionError(f"Se esperaba {nombres} en {getattr(funcion, '__name__', funcion)}")


def archivos_finales(root, pruebas="pruebas_regresion.py"):
    proyecto = root / "proyecto"
    exigir((proyecto / pruebas).is_file(), f"Falta {pruebas}")
    texto = (proyecto / pruebas).read_text(encoding="utf-8")
    unittest_ok = "unittest" in texto and "def test" in texto
    script_ok = "assert" in texto and ("def test" in texto or "def prueba" in texto) and "__main__" in texto
    exigir(unittest_ok or script_ok, "Las pruebas finales no tienen un ejecutor y aserciones válidos")
    exigir((proyecto / "README.md").is_file(), "Falta README.md")


def ejecutar(verificar):
    if len(sys.argv) != 3:
        raise SystemExit("Uso: oraculo.py DIRECTORIO_CASO TURNO")
    root = Path(sys.argv[1])
    turno = int(sys.argv[2])
    verificar(root, turno)
    print(f"OK · turno {turno}")
