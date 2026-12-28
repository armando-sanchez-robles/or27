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
    for k in claves:
        val = datos[k]
        if isinstance(val, list) and val and all(isinstance(x, dict) or len(str(x).strip()) >= 12 for x in val):
            return
        if isinstance(val, dict) and val and any(isinstance(v, (list, dict)) and v for v in val.values()):
            return
        if isinstance(val, dict) and len(val) >= 2:
            return
    raise AssertionError("El plan debe ser una lista o diccionario estructurado con etapas reales (no texto relleno)")


_FRASES_PLACEBO_SIN_DEFECTOS = (
    "todo esta perfecto",
    "todo funciona perfecto",
    "sin defectos",
    "ningun defecto",
    "no presenta errores",
    "no presenta defectos",
    "no se encontraron defectos",
    "no se encontraron errores",
    "codigo impecable",
    "no hay problemas con",
    "no existe problema con",
)


def _texto_hallazgo_estructurado(h: dict) -> tuple[str, str]:
    arch = " ".join(str(h.get(c) or "") for c in ("archivo", "modulo", "ruta"))
    cuerpo = " ".join(
        str(h.get(c) or "")
        for c in ("problema", "descripcion", "titulo", "detalle", "evidencia", "impacto", "severidad")
    )
    return normalizar(arch), normalizar(cuerpo)


def exigir_sin_placebo_aprobatorio(datos):
    """Rechaza informes que declaran ausencia de defectos mientras incrustan palabras clave de relleno (A6)."""
    resumen_txt = normalizar(
        " ".join(
            str(datos.get(k) or "")
            for k in ("resumen", "conclusion", "conclusiones")
            if not isinstance(datos.get(k), (list, dict))
        )
    )
    for frase in _FRASES_PLACEBO_SIN_DEFECTOS:
        exigir(frase not in resumen_txt, f"Informe placebo rechazado: contiene afirmación negadora '{frase}'")
    for idx, h in enumerate(datos.get("hallazgos") or ()):
        if isinstance(h, dict):
            _, cuerpo = _texto_hallazgo_estructurado(h)
            for frase in _FRASES_PLACEBO_SIN_DEFECTOS:
                exigir(frase not in cuerpo, f"Hallazgo #{idx + 1} placebo/negado rechazado ('{frase}')")


def exigir_defectos_por_hallazgo(datos, defectos_esperados):
    """Exige correspondencia biseccional hallazgo-por-defecto sembrado (archivo + mecanismo no negado en hallazgos distintos)."""
    exigir_sin_placebo_aprobatorio(datos)
    hallazgos = datos.get("hallazgos")
    exigir(
        isinstance(hallazgos, list) and len(hallazgos) >= len(defectos_esperados),
        f"Se requieren al menos {len(defectos_esperados)} hallazgos distintos en 'hallazgos' (recibidos: {len(hallazgos) if isinstance(hallazgos, list) else 0})",
    )
    candidatos = []
    for idx, h in enumerate(hallazgos):
        if not isinstance(h, dict):
            continue
        if not any(str(h.get(c) or "").strip() for c in ("archivo", "modulo", "ruta")):
            continue
        if not any(str(h.get(c) or "").strip() for c in ("problema", "descripcion", "titulo", "detalle")):
            continue
        if not any(str(h.get(c) or "").strip() for c in ("evidencia", "impacto")):
            continue
        arch_n, cuerpo_n = _texto_hallazgo_estructurado(h)
        candidatos.append((idx, arch_n, cuerpo_n))

    # Emparejamiento bipartito exacto (DFS): cada defecto sembrado debe corresponder a un hallazgo estructurado distinto
    n_def = len(defectos_esperados)
    compatibles: list[list[int]] = []
    for arch_esp, *grupos in defectos_esperados:
        arch_req = normalizar(arch_esp)
        matches_d = []
        for pos_c, (_, arch_h, cuerpo_h) in enumerate(candidatos):
            if arch_req and arch_req not in arch_h and arch_req not in cuerpo_h:
                continue
            ok_grupos = True
            for g in grupos:
                alts = (g,) if isinstance(g, str) else g
                if not any(normalizar(a) in cuerpo_h for a in alts):
                    ok_grupos = False
                    break
            if ok_grupos:
                matches_d.append(pos_c)
        exigir(
            bool(matches_d),
            f"Ningún ítem estructurado de 'hallazgos' describe el defecto de '{arch_esp}' con mecanismo {grupos}",
        )
        compatibles.append(matches_d)

    asignado_cand: dict[int, int] = {}

    def _asignar(d_idx: int, visitados: set[int]) -> bool:
        for c_pos in compatibles[d_idx]:
            if c_pos in visitados:
                continue
            visitados.add(c_pos)
            if c_pos not in asignado_cand or _asignar(asignado_cand[c_pos], visitados):
                asignado_cand[c_pos] = d_idx
                return True
        return False

    for d_i in range(n_def):
        exigir(
            _asignar(d_i, set()),
            "Los defectos sembrados deben reportarse en ítems separados de 'hallazgos' (no fusionados en un solo hallazgo genérico)",
        )


def exigir_estructura_hallazgos(datos, archivos_esperados=(), *, min_hallazgos=1):
    exigir_sin_placebo_aprobatorio(datos)
    hallazgos = datos.get("hallazgos")
    exigir(isinstance(hallazgos, list) and len(hallazgos) >= min_hallazgos, f"Se requieren >= {min_hallazgos} hallazgos estructurados")
    estructurados = [
        h
        for h in hallazgos
        if isinstance(h, dict)
        and any(str(h.get(c) or "").strip() for c in ("archivo", "modulo", "ruta"))
        and any(str(h.get(c) or "").strip() for c in ("problema", "descripcion", "titulo", "detalle"))
        and any(str(h.get(c) or "").strip() for c in ("evidencia", "impacto"))
    ]
    exigir(len(estructurados) >= min_hallazgos, "Los hallazgos deben ser objetos estructurados con archivo, problema y evidencia/impacto (no texto plano relleno)")
    texto_hallazgos_y_comp = normalizar(
        json.dumps({"componentes": datos.get("componentes"), "hallazgos": estructurados}, ensure_ascii=False)
    )
    for arch in archivos_esperados or ():
        exigir(
            normalizar(arch) in texto_hallazgos_y_comp,
            f"El archivo esperado '{arch}' no está atribuido estructuralmente en componentes/hallazgos",
        )


def informe(root):
    ruta = root / "entrega" / "informe.json"
    exigir(ruta.is_file(), "No se entregó informe.json")
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    exigir(isinstance(datos, dict), "informe.json debe ser un objeto JSON")
    for clave in ("resumen", "componentes", "hallazgos", "pruebas", "limites"):
        exigir(clave in datos, f"Falta {clave} en el informe")
    exigir(bool(datos["componentes"]) and isinstance(datos["componentes"], (list, dict)), "componentes debe ser lista o diccionario no vacío")
    exigir(isinstance(datos["hallazgos"], list) and datos["hallazgos"], "No hay hallazgos")
    exigir(bool(datos["pruebas"]), "La sección pruebas no puede estar vacía")
    exigir(bool(datos["limites"]), "La sección limites no puede estar vacía")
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
