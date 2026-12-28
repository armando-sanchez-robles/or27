"""Fusión, depuración, jerarquización, fragmentación y compactación de informes JSON."""
import hashlib
import json
import re

from . import estado as db
from . import turnos
from .contratos import ENTREGA, destino, exigir, revisar_archivos


def informe_partes(step):
    return step["rutas"] == ["informe.json"]


def _clave_modulo_componente(item) -> str:
    """Identidad de un componente: su ruta relativa completa normalizada (I16-3.5).

    `pkg/util.py` y `otro/util.py` son componentes distintos; `.\\Pkg\\util.py` y `pkg/util.py` son el mismo.
    """
    if not isinstance(item, dict):
        return ""
    for campo in ("modulo", "archivo", "ruta", "nombre"):
        val = item.get(campo)
        if isinstance(val, str) and val.strip():
            partes = [p for p in val.strip().replace("\\", "/").split("/") if p and p != "."]
            return "/".join(partes).casefold()
    return ""


def _componente_eliminado(item) -> bool:
    """Marca explícita de retirada: `{"modulo": "viejo.py", "estado": "eliminado"}` (I16-3.5)."""
    return isinstance(item, dict) and str(item.get("estado") or "").strip().casefold() == "eliminado"


def fusionar_valor(anterior, nuevo, seccion=""):
    if anterior is None:
        return nuevo
    # #32.2 (A4 T2): Preservar cobertura acumulativa de `componentes` incluso si un turno cambia entre dict y list
    if seccion == "componentes" and isinstance(anterior, (dict, list)) and isinstance(nuevo, (dict, list)) and type(anterior) is not type(nuevo):
        if isinstance(anterior, dict) and isinstance(nuevo, list):
            conv = [{"modulo": str(k), **(v if isinstance(v, dict) else {"descripcion": v})} for k, v in anterior.items()]
            return fusionar_valor(conv, nuevo, "componentes")
        if isinstance(anterior, list) and isinstance(nuevo, dict):
            conv_n = [{"modulo": str(k), **(v if isinstance(v, dict) else {"descripcion": v})} for k, v in nuevo.items()]
            return fusionar_valor(anterior, conv_n, "componentes")
    if isinstance(anterior, dict) and isinstance(nuevo, dict):
        salida = dict(anterior)
        for clave, valor in nuevo.items():
            if seccion == "componentes" and _componente_eliminado(valor):
                salida.pop(clave, None)
                continue
            salida[clave] = fusionar_valor(salida.get(clave), valor, clave)
        return salida
    if isinstance(anterior, list) and isinstance(nuevo, list):
        if seccion == "pruebas_no_regresion":
            salida = []
            for item in nuevo or anterior:
                if not isinstance(item, dict):
                    if not any(item == actual for actual in salida):
                        salida.append(item)
                    continue
                posicion = next((i for i, actual in enumerate(salida)
                                 if isinstance(actual, dict) and item.get("entrada") is not None
                                 and item.get("resultado_esperado") is not None
                                 and item.get("entrada") == actual.get("entrada")
                                 and item.get("resultado_esperado") == actual.get("resultado_esperado")), None)
                if posicion is None:
                    salida.append(item)
                else:
                    identificador = salida[posicion].get("id")
                    salida[posicion] = fusionar_valor(salida[posicion], item, seccion)
                    if identificador is not None:
                        salida[posicion]["id"] = identificador
            return salida
        if seccion == "casos_pendientes" and any(isinstance(item, dict) for item in anterior + nuevo):
            anterior = [item for item in anterior if isinstance(item, dict)]
            nuevo = [item for item in nuevo if isinstance(item, dict)]
        if seccion == "casos_disenados" and any(
                isinstance(item, dict) and "entrada" in item and "esperado" in item
                for item in anterior + nuevo):
            anterior = [item for item in anterior
                        if isinstance(item, dict) and "entrada" in item and "esperado" in item]
            nuevo = [item for item in nuevo
                     if isinstance(item, dict) and "entrada" in item and "esperado" in item]
        if seccion == "orden" and any(isinstance(item, dict) and item.get("hallazgo") is not None
                                      for item in anterior + nuevo):
            salida = []
            for item in anterior + nuevo:
                posicion = next((i for i, actual in enumerate(salida)
                                 if isinstance(item, dict) and isinstance(actual, dict)
                                 and item.get("hallazgo") is not None
                                 and item.get("hallazgo") == actual.get("hallazgo")), None)
                if posicion is not None:
                    salida[posicion] = item
                elif not any(item == actual for actual in salida):
                    salida.append(item)
            return salida
        if seccion in ("tabla_clasificacion_fallos", "clasificacion_fallos"):
            identidad = "hallazgo" if seccion == "tabla_clasificacion_fallos" else "categoria"
            salida = []
            for item in anterior + nuevo:
                if not isinstance(item, dict):
                    if not any(item == actual for actual in salida):
                        salida.append(item)
                    continue
                posicion = next((i for i, actual in enumerate(salida)
                                 if isinstance(actual, dict) and item.get(identidad) is not None
                                 and item.get(identidad) == actual.get(identidad)), None)
                if posicion is None:
                    salida.append(item)
                    continue
                previo = salida[posicion]
                combinado = dict(previo)
                for clave, valor in item.items():
                    if clave in ("casos", "hallazgos") and isinstance(previo.get(clave), list) and isinstance(valor, list):
                        combinado[clave] = previo[clave] + [x for x in valor if x not in previo[clave]]
                    else:
                        combinado[clave] = fusionar_valor(previo.get(clave), valor, clave)
                salida[posicion] = combinado
            return salida
        if seccion == "hallazgos" and nuevo and all(
                isinstance(item, dict) and isinstance(item.get("id"), (str, int)) for item in nuevo):
            anterior = [item for item in anterior
                        if isinstance(item, dict) and isinstance(item.get("id"), (str, int))]
        if seccion in ("contraste_readme", "casos_atomicidad", "casos_idempotencia", "casos_disenados",
                       "casos_pendientes", "politica_datos_persistidos"):
            identidad = "regla" if seccion == "contraste_readme" else "caso"
            salida = []
            for item in nuevo or anterior:
                posicion = next((i for i, actual in enumerate(salida)
                                 if isinstance(item, dict) and isinstance(actual, dict)
                                 and item.get(identidad) is not None
                                 and item.get(identidad) == actual.get(identidad)), None)
                if posicion is not None:
                    salida[posicion] = item
                elif not any(item == actual for actual in salida):
                    salida.append(item)
            return salida
        if seccion == "casos_propuestos" and any(
                isinstance(item, dict) and isinstance(item.get("id"), (str, int)) for item in nuevo):
            anterior = [item for item in anterior
                        if isinstance(item, dict) and isinstance(item.get("id"), (str, int))]
            nuevo = [item for item in nuevo
                     if isinstance(item, dict) and isinstance(item.get("id"), (str, int))]
        if seccion != "componentes":
            numeros = {item[campo] for item in anterior if isinstance(item, dict)
                       for campo in ("numero", "orden") if isinstance(item.get(campo), (str, int))}
            if any(isinstance(item, dict) and any(item.get(campo) in numeros for campo in ("numero", "orden"))
                   for item in nuevo):
                return nuevo
        if all(not isinstance(item, dict) for item in anterior + nuevo):
            return nuevo or anterior
        salida = list(anterior)
        if seccion == "componentes":
            # #32.2: En `componentes`, identificar siempre por módulo/archivo primero para no perder módulos previos (ej. persistencia.py en A4 T2)
            # I16-3.5: la identidad es la ruta relativa completa, y `estado: "eliminado"` retira el componente.
            salida = [c for c in salida if not _componente_eliminado(c)]
            por_modulo = {}
            for i_c, act_c in enumerate(salida):
                km = _clave_modulo_componente(act_c)
                if km:
                    por_modulo[km] = i_c
            for item in nuevo:
                km_n = _clave_modulo_componente(item)
                if _componente_eliminado(item):
                    i_baja = por_modulo.pop(km_n, None) if km_n else None
                    if i_baja is None and isinstance(item.get("id"), (str, int)):
                        i_baja = next((i for i, act in enumerate(salida)
                                       if isinstance(act, dict) and act.get("id") == item["id"]), None)
                    if i_baja is not None:
                        km_baja = _clave_modulo_componente(salida[i_baja])
                        if por_modulo.get(km_baja) == i_baja:
                            por_modulo.pop(km_baja, None)
                        salida[i_baja] = None
                    continue
                if km_n and km_n in por_modulo:
                    i_dest = por_modulo[km_n]
                    prev_c = salida[i_dest]
                    mismo_id = (
                        isinstance(prev_c, dict)
                        and isinstance(item, dict)
                        and isinstance(item.get("id"), (str, int))
                        and item.get("id") == prev_c.get("id")
                    )
                    salida[i_dest] = fusionar_valor(prev_c, item, seccion) if mismo_id else item
                elif not any(item == actual for actual in salida):
                    if km_n:
                        por_modulo[km_n] = len(salida)
                    salida.append(item)
            return [c for c in salida if c is not None]
        identificadores = {item["id"]: i for i, item in enumerate(salida)
                           if isinstance(item, dict) and isinstance(item.get("id"), (str, int))}
        identidades = {"componentes": ("nombre", "ruta", "modulo", "archivo")}
        campos = identidades.get(seccion, ("nombre", "ruta"))
        for item in nuevo:
            if (isinstance(item, dict) and isinstance(item.get("id"), (str, int))
                    and item["id"] in identificadores):
                i = identificadores[item["id"]]
                salida[i] = fusionar_valor(salida[i], item, seccion)
                continue
            posicion = next((i for i, actual in enumerate(salida)
                             if isinstance(item, dict) and isinstance(actual, dict)
                             and not (isinstance(item.get("id"), (str, int))
                                      or isinstance(actual.get("id"), (str, int)))
                             and any(isinstance(item.get(campo), (str, int))
                                     and item.get(campo) == actual.get(campo)
                                     for campo in campos)), None)
            if posicion is not None:
                salida[posicion] = item
            elif not any(item == actual for actual in salida):
                if isinstance(item, dict) and isinstance(item.get("id"), (str, int)):
                    identificadores[item["id"]] = len(salida)
                salida.append(item)
        return salida
    return nuevo


def depurar_informe(valor, seccion=""):
    if isinstance(valor, dict):
        salida = {clave: depurar_informe(item, clave) for clave, item in valor.items()}
        if seccion == "pruebas" and salida.get("especificaciones"):
            criterio = str(salida.get("criterio_orden", "")).casefold()
            if "retir" in criterio:
                salida.pop("casos_propuestos", None)
                salida.pop("especificaciones_nuevas", None)
        return salida
    if isinstance(valor, list):
        return fusionar_valor([], valor, seccion)
    return valor


def jerarquizar_informe(informe, peticion):
    if not re.search(r"(?:jerarquiz|prioriz|orden\w*)", peticion, re.I) or not re.search(r"(?:impacto|prioridad)", peticion, re.I):
        return
    prioridades = ("alta", "media", "baja", "informativa")

    def peso(item):
        texto = str(item.get("prioridad", "")).casefold()
        return next((i for i, nombre in enumerate(prioridades) if nombre in texto), len(prioridades))

    for clave in ("hallazgos", "pruebas"):
        elementos = informe.get(clave)
        if isinstance(elementos, list) and all(isinstance(item, dict) for item in elementos):
            informe[clave] = sorted(elementos, key=peso)
    pruebas = informe.get("pruebas")
    if isinstance(pruebas, dict) and isinstance(pruebas.get("especificaciones_pruebas"), list):
        orden = {item.get("id"): i for i, item in enumerate(informe.get("hallazgos", []))}

        def peso_caso(item):
            if "prioridad" in item:
                return peso(item)
            referencias = item.get("hallazgos", [])
            if not isinstance(referencias, list):
                referencias = [referencias]
            return min((orden.get(ref, len(orden)) for ref in referencias), default=len(orden))

        pruebas["especificaciones_pruebas"] = sorted(pruebas["especificaciones_pruebas"], key=peso_caso)
    resumen = informe.get("resumen")
    priorizacion = resumen.get("priorizacion_por_impacto") if isinstance(resumen, dict) else None
    orden_prioridad = priorizacion.get("orden") if isinstance(priorizacion, dict) else None
    if isinstance(orden_prioridad, list):
        orden = {item.get("id"): i for i, item in enumerate(informe.get("hallazgos", []))}
        orden_prioridad.sort(key=lambda item: orden.get(item.get("hallazgo"), len(orden))
                             if isinstance(item, dict) else len(orden))
        for indice, item in enumerate(orden_prioridad, 1):
            if isinstance(item, dict) and "posicion" in item:
                item["posicion"] = indice


def leer_partes(t):
    raiz = db.TASKS / t["id"]
    salida = []
    for parte in t["flujo"].get("partes_informe", []):
        if parte["turno"] != turnos.turno(t) or parte.get("ronda", 1) != t["flujo"]["ronda"]:
            continue
        ruta = raiz / parte["archivo"]
        datos = ruta.read_bytes()
        exigir(hashlib.sha256(datos).hexdigest() == parte["sha256"], "Un fragmento del informe cambió fuera de la tarea.")
        salida.append(json.loads(datos.decode("utf-8")))
    return salida


def identidades_informe(valor, camino=""):
    salida = {}
    if isinstance(valor, dict):
        for clave, item in valor.items():
            salida.update(identidades_informe(item, f"{camino}.{clave}"))
    elif isinstance(valor, list):
        identidades = []
        for item in valor:
            if isinstance(item, dict):
                identidad = next(((campo, item[campo]) for campo in ("id", "nombre", "ruta", "numero")
                                  if isinstance(item.get(campo), (str, int))), None)
                if identidad:
                    identidades.append(identidad)
        if identidades:
            salida[camino] = identidades
        for item in valor:
            salida.update(identidades_informe(item, camino + "[]"))
    return salida


def compactar_informe(t, selector, step, informe, espacio):
    flow = t["flujo"]
    claves = set(informe)
    identidades = identidades_informe(informe)
    prompt = turnos.instruccion(f"""Reduce el informe completo a un máximo de {espacio} caracteres sin perder contenido exigido.
Conserva exactamente las claves de primer nivel y la secuencia de identificadores id, nombre, ruta y numero de todas las listas.
Elimina redundancias y formula el texto con precisión concisa. No suprimas hallazgos, amenazas, pruebas, planes, evidencias,
criterios de aceptación ni límites. No inventes ejecuciones ni cambies el alcance de la petición o la revisión.
Devuelve únicamente informe.json como un único objeto JSON válido, sin cercos Markdown.""",
        solicitud=turnos.solicitud(t), criterios=flow["criterios"], revision=t["review"], informe=informe)
    juicios = turnos.dictamenes_actuales(t)
    salida, modelo, evento = selector.pedir(
        f"Turno {turnos.turno(t)} · Compactación del informe", "complejo", prompt, ENTREGA,
        lambda x: revisar_archivos(x, ["informe.json"], espacio, solicitud=turnos.solicitud(t),
                                 fuentes={a["ruta"] for a in turnos.archivos_trabajo(t)}),
        autores={juicios[-1]["revisor"]} if flow["ronda"] > 1 and juicios else (),
        evitar=turnos.autores_entrega(t) if flow["ronda"] > 1 else (), step=step)
    compactado = json.loads(salida[0]["contenido"])
    exigir(set(compactado) == claves, "La compactación cambió las secciones del informe.")
    exigir(identidades_informe(compactado) == identidades,
           "La compactación perdió o cambió identificadores del informe.")
    return salida, modelo, evento


def producir_informe_partes(t, selector, step, previos, espacio):
    flow = t["flujo"]
    raiz = db.TASKS / t["id"]
    actual = turnos.archivos_trabajo(t)
    informe = {}
    anterior = next((a for a in actual if a["ruta"] == "informe.json"), None)
    if anterior:
        informe = json.loads(anterior["contenido"])
        exigir(isinstance(informe, dict), "El informe anterior no es un objeto JSON.")
    grupos = [flow["criterios"][i::3] for i in range(3)]
    for indice, criterios in enumerate(grupos, 1):
        actuales = [p for p in flow.get("partes_informe", [])
                    if p["turno"] == turnos.turno(t) and p.get("ronda", 1) == flow["ronda"] and p["indice"] == indice]
        if actuales:
            continue
        nombre = f"parte-{indice}.json"
        prompt = turnos.instruccion(f"""Produce el fragmento {indice}/3 del informe como un objeto JSON válido.
Devuelve exactamente la ruta {nombre} en archivos; es un nombre interno, no una entrega adicional.
Este fragmento debe contener únicamente las secciones nuevas o modificadas correspondientes a los criterios indicados.
No repitas secciones de otros fragmentos. No incluyas cercos Markdown.
El informe anterior se conserva como base y los fragmentos se combinarán por claves e identificadores id.
En componentes usa modulo como identidad estable, con su ruta relativa completa (pkg/util.py y otro/util.py son componentes distintos). Para retirar un componente obsoleto envíalo con su modulo y "estado": "eliminado". Al actualizar una secuencia con orden, devuélvela completa y depurada.
Si incluyes una lista de texto existente, devuélvela completa con sus elementos vigentes y nuevos, sin duplicados ni referencias obsoletas; no envíes solo el incremento. Si sustituyes o renumeras casos, actualiza todas las referencias cruzadas y elimina las listas que declares retiradas.
No añadas variantes parafraseadas del mismo caso o límite, identificadores de trabajos o eventos internos, ni metadatos de fragmentación.
Conserva coherencia con las partes anteriores y no omitas los campos exigidos por tu parte.
La primera parte incluye también los campos resumen, componentes, hallazgos, pruebas y limites que deban crearse o actualizarse.""",
            solicitud=turnos.solicitud(t), tarea=step["instruccion"], criterios=criterios,
            anteriores=previos, entrega_actual=actual, fragmento=indice,
            partes_anteriores=leer_partes(t))
        anteriores = turnos.dictamenes_actuales(t)
        salida, modelo, evento = selector.pedir(
            f"Turno {turnos.turno(t)} · {step['titulo']} · Fragmento {indice}/3", "complejo", prompt, ENTREGA,
            lambda x: revisar_archivos(x, [nombre], min(espacio, 60000)),
            autores={anteriores[-1]["revisor"]} if flow["ronda"] > 1 and anteriores else (),
            evitar=turnos.autores_entrega(t) if flow["ronda"] > 1 else (), step=step)
        contenido = json.loads(salida[0]["contenido"])
        exigir(isinstance(contenido, dict), "El fragmento del informe no es un objeto JSON.")
        base = raiz / "registros" / f"turno-{turnos.turno(t)}" / f"version-{flow['ronda']}" / str(evento)
        ruta = destino(base, nombre)
        db.guardar(ruta, salida[0]["contenido"])
        digest = hashlib.sha256(ruta.read_bytes()).hexdigest()
        flow.setdefault("partes_informe", []).append({
            "turno": turnos.turno(t), "ronda": flow["ronda"], "indice": indice, "modelo": modelo, "evento": evento,
            "archivo": str(ruta.resolve().relative_to(raiz.resolve()).as_posix()), "sha256": digest,
        })
        step["modelo"] = modelo
        db.actualizar(t)
    actuales = sorted((p for p in flow.get("partes_informe", [])
                       if p["turno"] == turnos.turno(t) and p.get("ronda", 1) == flow["ronda"]),
                      key=lambda p: p["indice"])
    partes = leer_partes(t)
    exigir([p["indice"] for p in actuales] == [1, 2, 3], "Faltan fragmentos del informe por completar.")
    for parte in partes:
        informe = fusionar_valor(informe, parte)
    informe = depurar_informe(informe)
    informe.pop("fragmento", None)
    jerarquizar_informe(informe, turnos.solicitud(t))
    contenido = json.dumps(informe, ensure_ascii=False, indent=2)
    if len(contenido) > espacio:
        contenido = json.dumps(informe, ensure_ascii=False, separators=(",", ":"))
    if len(contenido) > espacio:
        return compactar_informe(t, selector, step, informe, espacio)
    salida = [{"ruta": "informe.json", "contenido": contenido}]
    revisar_archivos({"archivos": salida}, ["informe.json"], espacio,
                     solicitud=turnos.solicitud(t), fuentes={a["ruta"] for a in actual})
    ultimo = actuales[-1]
    return salida, ultimo["modelo"], ultimo["evento"]
