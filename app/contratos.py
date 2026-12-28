"""Contratos comunes de los transportes y validación local de cada respuesta."""
import ast
import fnmatch
import json
import ntpath
import re
import unicodedata
from pathlib import PureWindowsPath

from .proveedores import Fallo


def objeto(**props):
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def lista(items):
    return {"type": "array", "items": items}


def opciones(*items):
    return {"type": "string", "enum": list(items)}


TEXTO = {"type": "string"}
ENTERO = {"type": "integer"}
PLAN_DAG = objeto(limite=TEXTO, criterios=lista(TEXTO), pasos=lista(objeto(
    titulo=TEXTO, instruccion=TEXTO, tipo=opciones("texto", "codigo", "complejo"),
    rutas=lista(TEXTO), depende_de=lista(ENTERO))))
PLAN = PLAN_DAG
ENTREGA = objeto(archivos=lista(objeto(ruta=TEXTO, contenido=TEXTO)))
EDICION_ITEM = objeto(target=TEXTO, replacement=TEXTO)
ENTREGA_PARCHES = objeto(parches=lista(objeto(ruta=TEXTO, ediciones=lista(EDICION_ITEM))))
REVISION = objeto(veredicto=opciones("APROBADO", "RECHAZADO", "INCIERTO"),
                  evidencia=TEXTO, cambios=TEXTO)
EVALUACION = objeto(id=TEXTO, requisito=TEXTO, estado=opciones("CUMPLE", "FALLA", "INCIERTO"), evidencia=TEXTO)
REVISION_REQUISITOS = objeto(veredicto=opciones("APROBADO", "RECHAZADO", "INCIERTO"),
                             evidencia=TEXTO, cambios=TEXTO, evaluaciones=lista(EVALUACION))
VERIFICACION = dict(ENTREGA, title="or27-independent-checks")
MAX_TEXTO = 120000


def exigir(ok, motivo):
    if not ok:
        raise Fallo("contrato", motivo)


def validar(obj, schema):
    # Vibe no impone el esquema de contenido. Se aplican las mismas comprobaciones a todos.
    if schema["type"] == "object":
        if "depende_de" in schema["properties"] and isinstance(obj, dict) and "depende_de" not in obj:
            obj["depende_de"] = []
        exigir(isinstance(obj, dict) and obj.keys() == schema["properties"].keys(), "Faltan campos o sobran campos en la respuesta.")
        for k, spec in schema["properties"].items():
            validar(obj[k], spec)
    elif schema["type"] == "array":
        exigir(isinstance(obj, list), "Se esperaba una lista.")
        for item in obj:
            validar(item, schema["items"])
    elif schema["type"] == "integer":
        exigir(isinstance(obj, int) and not isinstance(obj, bool), "Se esperaba un número entero.")
    else:
        exigir(isinstance(obj, str) and "\0" not in obj and not re.search(r"[\ud800-\udfff]", obj),
               "Se recibió texto inválido.")
        exigir("enum" not in schema or obj in schema["enum"], "Valor fuera de las opciones permitidas.")


def ruta_valida(name):
    parts = name.split("/")
    exigir(0 < len(name) <= 150 and not re.search(r'[\\:*?"<>|\x00-\x1f]', name)
           and all(p and p == p.strip() and not p.endswith(".") and not ntpath.isreserved(p)
                   for p in parts), "El nombre del archivo no es una ruta relativa válida de Windows.")
    exigir(PureWindowsPath(name).suffix.lower() not in {
        ".exe", ".dll", ".zip", ".lnk", ".jpg", ".jpeg", ".png", ".gif", ".webp", ".mp3", ".wav",
        ".mp4", ".mov", ".xlsx", ".docx", ".pptx", ".pdf", ".rar", ".msi", ".com", ".url"
    }, "Este perfil solo genera archivos de texto.")


def destino(base, name):
    ruta_valida(name)
    path = (base / name).resolve()
    exigir(not base.is_symlink() and path.is_relative_to(base.resolve()), "Ruta fuera del directorio de resultados.")
    return path


def solo_txt(req):
    return bool(re.search(r"\b(?:un|1)\s+(?:solo\s+)?(?:archivo|documento|fichero)\s+(?:de\s+)?(?:texto|\.?txt)\b", req, re.I))


def pruebas_requeridas(req):
    ruta = r"(?P<ruta>(?:[\w-]+/)*(?:test[\w.-]*|pruebas[\w.-]*)\.py)"
    patrones = (
        rf"\b(?:añade|agrega|crea|crear|entrega|incluye|incluir|incluido|incluida)\s+{ruta}\b",
        rf"\b(?:finaliza|termina|cierra)\b[^.;\n]{{0,100}}?\bcon\s+{ruta}\s+(?=de\b|para\b|usando\b|unittest\b)",
    )
    salida = set()
    for patron in patrones:
        for match in re.finditer(patron, req, re.I):
            previo = req[max(0, match.start() - 40):match.start()]
            if re.search(r"(?:^|[.;\n])\s*(?:no|sin)\b[^.;\n]{0,40}$", previo, re.I):
                continue
            salida.add(match.group("ruta").casefold())
    return salida


def revisar_plan(plan, req, *, exigir_suite_python: bool = False, rutas_existentes=()):
    limite = plan["limite"].strip().casefold()
    if (limite in ('""', "''", "ninguno", "ninguna", "no aplica", "n/a", "none", "null")
            or ("factible" in limite and "no es factible" not in limite)
            or ("se puede cumplir" in limite and "no se puede cumplir" not in limite)):
        plan["limite"] = ""
    if plan["limite"].strip():
        limite = plan["limite"].strip().casefold()
        exigir(not plan["pasos"] and not plan["criterios"],
               "El límite contradice los pasos y criterios de una entrega factible.")
        capacidades = ("audio", "imagen", "binari", "instal", "naveg", "ejecut", "docker", "motor",
                       "archivo", "dependenc", "permiso", "acceso", "red", "video", "pdf", "excel",
                       "word", "carpeta", "memoria", "adjunt", "documento")
        exigir(" " in limite and any(c in limite for c in capacidades),
               "Explica la capacidad concreta que falta con una frase.")
        return plan
    pasos = plan["pasos"]
    exigir(1 <= len(pasos) <= 16 and 1 <= len(plan["criterios"]) <= 12 and
           all(x.strip() for x in plan["criterios"]), "Se necesita un plan acotado con criterios de entrega.")
    usa_dag = any(step.get("depende_de") for step in pasos)
    orden = list(range(len(pasos)))
    if usa_dag:
        from . import compuertas
        aciclico, orden = compuertas._orden_topologico_dag(pasos)
        exigir(aciclico, "El grafo DAG del plan contiene ciclos o dependencias inválidas.")
    rutas = set()
    ultimos_escritores = {}
    for idx in orden:
        step = pasos[idx]
        exigir(step["titulo"].strip() and step["instruccion"].strip() and 1 <= len(step["rutas"]) <= 16,
               "Cada paso necesita instrucciones y archivos.")
        deps = set(step.get("depende_de") or [])
        for nombre in step["rutas"]:
            ruta_valida(nombre)
            ruta = nombre.casefold()
            exigir(not any(a.startswith(ruta + "/") or ruta.startswith(a + "/") for a in rutas if a != ruta),
                   "Dos pasos intentan crear rutas jerárquicamente solapadas.")
            if ruta in ultimos_escritores and not (usa_dag and ultimos_escritores[ruta] in deps):
                exigir(False, "Dos pasos intentan crear o sobrescribir la misma ruta.")
            ultimos_escritores[ruta] = idx
            rutas.add(ruta)
    exigir(len(rutas) <= 64, "Se excedió el máximo de archivos.")
    faltantes = pruebas_requeridas(req) - rutas
    exigir(not faltantes, "El plan omite archivos de pruebas exigidos: " + ", ".join(sorted(faltantes)))
    if exigir_suite_python and any(
        r.endswith(".py") for r in rutas
    ):
        pide_sin_pruebas = bool(
            re.search(
                r"\b(?:sin\s+(?:pruebas|tests)|no\s+(?:incluyas|agregues|añadas|crees)\s+(?:pruebas|tests)|"
                r"lim[ií]tate\s+a\s+este\s+cambio|un\s+solo\s+archivo\s+[\w./-]+\.py|[uú]nicamente\s+(?:el\s+archivo\s+)?[\w./-]+\.py)\b",
                req,
                re.I,
            )
        )
        todas_rutas = rutas | {str(r).casefold() for r in (rutas_existentes or ())}
        tiene_suite_py = any(
            fnmatch.fnmatch(r.rsplit("/", 1)[-1], "test*.py") or fnmatch.fnmatch(r.rsplit("/", 1)[-1], "pruebas*.py")
            for r in todas_rutas
        )
        exigir(
            tiene_suite_py or pide_sin_pruebas,
            "Las entregas ejecutables de código Python requieren incluir en el plan al menos un archivo de pruebas unitarias (test_*.py o pruebas_*.py).",
        )
    if exigir_suite_python and any(
        r.endswith((".ts", ".mts", ".mjs", ".cjs")) for r in rutas
    ) and not any(r.endswith((".html", ".htm")) for r in rutas):
        pide_sin_pruebas_js = bool(
            re.search(r"\b(?:sin\s+(?:pruebas|tests)|no\s+(?:incluyas|agregues|añadas|crees)\s+(?:pruebas|tests))\b", req, re.I)
        )
        todas_rutas_js = rutas | {str(r).casefold() for r in (rutas_existentes or ())}
        tiene_suite_js = any(
            re.search(r"(?:^|/)(?:test[_.-].*\.(?:js|mjs|cjs|ts|mts)|.*\.test\.(?:js|mjs|cjs|ts|mts|tsx|jsx))$", r)
            for r in todas_rutas_js
        )
        exigir(
            tiene_suite_js or pide_sin_pruebas_js,
            "Las entregas ejecutables de código Node.js/TypeScript requieren incluir al menos un archivo de pruebas (*.test.mjs / *.test.ts).",
        )
    if solo_txt(req):
        exigir(len(rutas) == 1 and next(iter(rutas)).endswith(".txt"), "Se solicitó un único archivo TXT.")
    m_json_unico = re.search(r"\bEntrega\s+(?P<archivo>[\w.-]+\.json)\b", req, re.I)
    if m_json_unico and not re.search(r"\b(?:adem[aá]s|junto\s+con|y\s+el\s+archivo)\b", req, re.I):
        objetivo_json = m_json_unico.group("archivo").casefold()
        exigir(
            len(pasos) == 1 and {r.casefold() for r in pasos[0]["rutas"]} == {objetivo_json},
            f"El archivo {m_json_unico.group('archivo')} debe producirse en un solo paso y archivo, sin anexos.",
        )
    return plan


def sintaxis_python(archivos):
    salida = {}
    for archivo in archivos:
        if not archivo["ruta"].casefold().endswith(".py"):
            continue
        try:
            ast.parse(archivo["contenido"])
            salida[archivo["ruta"]] = "valido"
        except SyntaxError as exc:
            salida[archivo["ruta"]] = f"linea {exc.lineno}: {exc.msg}"
    return salida


def normalizar(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto.casefold()) if not unicodedata.combining(c))


def ruta_citada(texto, rutas):
    texto = normalizar(texto).replace("\\", "/")
    for ruta in rutas:
        candidata = normalizar(ruta).replace("\\", "/")
        base = candidata.rsplit("/", 1)[-1]
        if candidata in texto or re.search(r"(?<![\w.-])" + re.escape(base) + r"(?![\w.-])", texto):
            return True
    return False


def revisar_informe(datos, solicitud, fuentes):
    req = normalizar(solicitud)
    claves = ("resumen", "componentes", "hallazgos", "pruebas", "limites")
    exigir(all(clave in req for clave in claves) is False or all(clave in datos for clave in claves),
           "El informe no conserva las claves obligatorias: " + ", ".join(claves))
    campos = ("archivo", "problema", "impacto", "evidencia", "prioridad")
    if not all(campo in req for campo in campos):
        return
    hallazgos = datos.get("hallazgos", [])
    exigir(isinstance(hallazgos, list) and hallazgos, "El informe no contiene hallazgos.")
    for hallazgo in hallazgos:
        exigir(isinstance(hallazgo, dict) and all(campo in hallazgo for campo in campos),
               "Un hallazgo no conserva archivo, problema, impacto, evidencia y prioridad.")
        if fuentes:
            archivo = hallazgo.get("archivo", "")
            exigir(isinstance(archivo, str) and ruta_citada(archivo, fuentes),
                   "Un hallazgo cita una ruta ausente del proyecto: " + str(archivo))


def revisar_archivos(obj, esperadas, restantes=MAX_TEXTO, solicitud="", fuentes=()):
    archivos = obj["archivos"]
    exigir(len(archivos) == len(esperadas) and {a["ruta"] for a in archivos} == set(esperadas),
           "Los nombres de archivo no coinciden con el plan o hay archivos repetidos.")
    for a in archivos:
        ruta_valida(a["ruta"])
        contenido = a["contenido"]
        exigir(contenido.strip(), "Se recibió un archivo vacío.")
        restantes -= len(contenido)
        exigir(restantes >= 0, "El conjunto supera 120 000 caracteres. No se revisarán fragmentos.")
        if a["ruta"].lower().endswith(".py"):
            try:
                ast.parse(contenido)
            except SyntaxError as exc:
                raise Fallo("contrato", f"Python inválido en {a['ruta']}: línea {exc.lineno}: {exc.msg}") from exc
        if a["ruta"].lower().endswith(".json"):
            try:
                datos = json.loads(contenido, parse_constant=lambda s: int(s))
            except (ValueError, RecursionError) as exc:
                raise Fallo("contrato", "Archivo JSON de entrega inválido.") from exc
            es_informe_estructurado = a["ruta"].rsplit("/", 1)[-1].casefold() == "informe.json" or (
                isinstance(datos, dict)
                and all(k in normalizar(solicitud) for k in ("resumen", "componentes", "hallazgos", "pruebas", "limites"))
            )
            if es_informe_estructurado:
                exigir(isinstance(datos, dict), "El informe debe ser un objeto JSON.")
                revisar_informe(datos, solicitud, fuentes)
    return archivos


_RX_BLOQUE_SR = re.compile(
    r"<<<<<<<[ \t]*SEARCH[ \t]*\r?\n(.*?)\r?\n=======[ \t]*\r?\n(.*?)\r?\n>>>>>>>[ \t]*REPLACE",
    re.S,
)


def contiene_bloques_search_replace(texto: str) -> bool:
    return isinstance(texto, str) and "<<<<<<< SEARCH" in texto and ">>>>>>> REPLACE" in texto


def expandir_bloques_search_replace(contenido_base: str, contenido_propuesto: str, *, ruta: str = "") -> str:
    """Expande bloques quirúrgicos `<<<<<<< SEARCH ... ======= ... >>>>>>> REPLACE` sobre `contenido_base`."""
    if not contiene_bloques_search_replace(contenido_propuesto):
        return contenido_propuesto
    coincidencias = list(_RX_BLOQUE_SR.finditer(contenido_propuesto))
    exigir(bool(coincidencias), f"Formato de bloque SEARCH/REPLACE mal cerrado en {ruta or 'archivo'}.")
    usa_crlf = "\r\n" in contenido_base and "\n" in contenido_base
    resultado = contenido_base.replace("\r\n", "\n")
    for idx, m in enumerate(coincidencias, 1):
        buscar = m.group(1).replace("\r\n", "\n")
        reemplazar = m.group(2).replace("\r\n", "\n")
        exigir(bool(buscar), f"Bloque SEARCH #{idx} vacío en {ruta or 'archivo'}.")
        ocurrencias = resultado.count(buscar)
        exigir(ocurrencias > 0, f"Bloque SEARCH #{idx} no coincide con el contenido vigente de {ruta or 'archivo'}.")
        exigir(
            ocurrencias == 1,
            f"Bloque SEARCH #{idx} es ambiguo ({ocurrencias} coincidencias) en {ruta or 'archivo'}; incluye más contexto.",
        )
        resultado = resultado.replace(buscar, reemplazar, 1)
    return resultado.replace("\n", "\r\n") if usa_crlf else resultado


def resolver_archivos_con_parches_quirurgicos(obj: dict, archivos_base: list[dict]) -> dict:
    """Convierte en memoria cualquier entrega con bloques SEARCH/REPLACE al archivo completo resultante."""
    if not isinstance(obj, dict) or not isinstance(obj.get("archivos"), list):
        return obj
    mapa_base = {a["ruta"]: a["contenido"] for a in (archivos_base or []) if isinstance(a, dict) and "ruta" in a}
    resueltos = []
    for item in obj["archivos"]:
        if not isinstance(item, dict):
            resueltos.append(item)
            continue
        ruta = item.get("ruta", "")
        cont = item.get("contenido", "")
        if isinstance(cont, str) and contiene_bloques_search_replace(cont):
            exigir(ruta in mapa_base, f"No existe base previa para aplicar SEARCH/REPLACE en {ruta!r}.")
            cont = expandir_bloques_search_replace(mapa_base[ruta], cont, ruta=ruta)
        resueltos.append({"ruta": ruta, "contenido": cont})
    return {**obj, "archivos": resueltos}


def aplicar_parches_archivos(archivos_base, parches, *, solicitud="", fuentes=()):
    """Aplica parches verificados no solapados sobre archivos existentes y valida AST/JSON resultante."""
    from . import artefactos

    mapa = {a["ruta"]: a["contenido"] for a in archivos_base}
    actualizados = []
    vistos = set()
    for entrada in parches:
        ruta = entrada.get("ruta", "")
        exigir(ruta in mapa and ruta not in vistos, f"Ruta de parche inexistente o duplicada: {ruta!r}")
        vistos.add(ruta)
        try:
            nuevo = artefactos.aplicar_ediciones(mapa[ruta], entrada.get("ediciones", []))
        except artefactos.ErrorArtefacto as exc:
            raise Fallo("contrato", f"Parche inválido en {ruta}: {exc}") from exc
        actualizados.append({"ruta": ruta, "contenido": nuevo})
    return revisar_archivos({"archivos": actualizados}, [a["ruta"] for a in actualizados], solicitud=solicitud, fuentes=fuentes)


def revisar_dictamen(obj):
    exigir(obj["evidencia"].strip(), "La revisión no incluye evidencia.")
    if obj["veredicto"] != "APROBADO":
        exigir(obj["cambios"].strip(), "Falta explicar qué corregir o comprobar.")
    return obj


def revisar_dictamen_requisitos(obj, criterios):
    revisar_dictamen(obj)
    evaluaciones = obj["evaluaciones"]
    exigir(isinstance(evaluaciones, list) and evaluaciones, "La revisión no evalúa requisitos.")
    ids = []
    for evaluacion in evaluaciones:
        exigir(evaluacion["id"].strip() and evaluacion["requisito"].strip() and evaluacion["evidencia"].strip(),
               "Cada requisito necesita id, texto y evidencia.")
        exigir(evaluacion["estado"] in ("CUMPLE", "FALLA", "INCIERTO"), "Estado de requisito inválido.")
        ids.append(evaluacion["id"])
    exigir(len(ids) == len(set(ids)), "Hay requisitos duplicados en la revisión.")
    esperados = {f"R{i}" for i in range(1, len(criterios) + 1)}
    exigir(esperados <= set(ids), "La revisión omite criterios: " + ", ".join(sorted(esperados - set(ids))))
    estados = {e["estado"] for e in evaluaciones}
    calculado = "RECHAZADO" if "FALLA" in estados else "INCIERTO" if "INCIERTO" in estados else "APROBADO"
    exigir(obj["veredicto"] == calculado, "El veredicto global no coincide con la matriz de requisitos.")
    return obj
