"""Flujos con resultados que requieren un motor específico y comprobaciones locales."""
import hashlib
import re
import time
from types import SimpleNamespace

from . import audio, ejecucion, imagen, estado as db
from .contratos import ENTREGA, exigir, revisar_archivos
from .motor import (conservar, dictaminar, dictamenes_actuales, guardar_juicio,
                    instruccion, leer_version, solicitud, turno)
from .proveedores import Fallo

PLANES = {
    "imagen": [
        ("Crear una imagen PNG", "imagen", ["imagen.png"]),
        ("Comparar la imagen con el encargo", "revision", []),
    ],
    "audio": [
        ("Medir y transcribir el audio", "audio", ["transcripcion.txt", "metricas.json"]),
        ("Analizar los datos disponibles", "texto", ["analisis.txt"]),
        ("Contrastar el informe con la transcripción y las mediciones", "revision", []),
    ],
    "ejecutar": [
        ("Escribir un programa de Python", "codigo", ["programa.py"]),
        ("Ejecutar el programa en aislamiento", "ejecucion", ["salida.txt"]),
        ("Verificar el programa y su salida real", "revision", []),
    ],
}


def operacion(t, indice, clave, version, funcion):
    paso = t["plan"][indice]
    paso.update(estado="ejecutando", modelo=clave)
    db.actualizar(t, stage=paso["titulo"])
    inicio = time.monotonic()
    error = None
    try:
        resultado = funcion()
    except Fallo as exc:
        error = exc
    except ValueError as exc:
        error = Fallo("entrada" if paso["tipo"] == "audio" else "motor", str(exc))
    except OSError:
        error = Fallo("inicio", "No se pudo abrir el recurso de este paso.")
    if not error and paso["tipo"] == "ejecucion":
        clave = paso["modelo"] = resultado["motor"]
    evento = db.registrar(t["id"], paso["titulo"], paso["tipo"],
                          SimpleNamespace(clave=clave, version=version),
                          "Motor específico para esta operación.", time.monotonic() - inicio,
                          clave, None, error)
    if error:
        paso["estado"] = "error"
        raise error
    paso["estado"] = "completado"
    return resultado, evento


def archivo(nombre, texto):
    return {"ruta": nombre, "contenido": texto}


def _referencias_imagen(t, root):
    flow = t["flujo"]
    exts_img = {".png", ".jpg", ".jpeg", ".webp"}
    refs = []
    for rel in sorted(flow.get("adjuntos_input") or {}):
        cand = (root / "input" / rel).resolve()
        if cand.is_file() and not cand.is_symlink() and cand.suffix.lower() in exts_img:
            refs.append(cand)
    # En turnos posteriores (>= 2), incluir también la imagen previa generada para edición iterativa en chat
    prev_info = (flow.get("entregas") or {}).get("imagen.png")
    if prev_info and prev_info.get("turno") and prev_info.get("turno") < turno(t):
        prev_path = root / "registros" / f"turno-{prev_info['turno']}" / "version-1" / str(prev_info["evento"]) / "imagen.png"
        if prev_path.is_file() and not prev_path.is_symlink():
            refs.append(prev_path)
    return refs


def generar_imagen(t, root):
    from . import multimodal_gcp

    flow = t["flujo"]
    nombre = "imagen.png"
    refs = _referencias_imagen(t, root)
    usa_gcp = multimodal_gcp.gcp_multimodal_disponible()[0]
    clave_gen = ("vertex:gemini-2.5-flash-image" if refs else "vertex:imagen") if usa_gcp else "codex:image_generation"
    if nombre not in flow["entregas"] or flow["entregas"][nombre].get("turno", 1) != turno(t):
        invocar_gen = (lambda: imagen.generar(solicitud(t), referencias=refs)) if refs else (lambda: imagen.generar(solicitud(t)))
        (datos, meta), evento = operacion(t, 0, clave_gen, imagen.VERSION, invocar_gen)
        ruta = root / "registros" / f"turno-{turno(t)}" / "version-1" / str(evento) / nombre
        db.guardar(ruta, datos)
        flow["imagen"] = meta
        flow["entregas"][nombre] = dict(modelo=meta.get("motor") or t["plan"][0]["modelo"], evento=evento, turno=turno(t),
                                        version=1, sha256=hashlib.sha256(datos).hexdigest())
        db.actualizar(t)
    info = flow["entregas"][nombre]
    ruta = root / "registros" / f"turno-{info.get('turno', 1)}" / "version-1" / str(info["evento"]) / nombre
    imagen.verificar(ruta)
    datos = ruta.read_bytes()
    exigir(hashlib.sha256(datos).hexdigest() == info["sha256"], "La imagen cambió desde su generación.")
    if not dictamenes_actuales(t):
        revisor = "vertex:gemini-vision" if usa_gcp else ("codex:" + imagen.VISOR)
        try:
            invocar_rev = (lambda: imagen.revisar(solicitud(t), ruta, referencias=refs)) if refs else (lambda: imagen.revisar(solicitud(t), ruta))
            juicio, _ = operacion(t, 1, revisor, imagen.VERSION, invocar_rev)
        except Fallo as exc:
            juicio = dict(veredicto="INCIERTO", evidencia="No se pudo completar la revisión visual. " + str(exc),
                          cambios="Comprueba la imagen manualmente antes de usarla.")
            revisor = "OR27"
        guardar_juicio(t, juicio, revisor)
        if usa_gcp and t["veredicto"] == "RECHAZADO" and flow.get("ronda", 1) == 1 and juicio.get("cambios"):
            flow["ronda"] = 2
            prompt_corr = f"{solicitud(t)}\n\nCorrección visual solicitada por el revisor: {juicio['cambios']}"
            refs_r2 = [*refs, ruta] if ruta not in refs else list(refs)
            (datos, meta), evento2 = operacion(
                t, 0, "vertex:gemini-2.5-flash-image", imagen.VERSION,
                lambda: imagen.generar(prompt_corr, referencias=refs_r2),
            )
            ruta = root / "registros" / f"turno-{turno(t)}" / "version-2" / str(evento2) / nombre
            db.guardar(ruta, datos)
            imagen.verificar(ruta)
            flow["imagen"] = meta
            flow["entregas"][nombre] = dict(modelo=meta.get("motor") or "vertex:gemini-2.5-flash-image", evento=evento2,
                                            turno=turno(t), version=2, sha256=hashlib.sha256(datos).hexdigest())
            db.actualizar(t)
            try:
                juicio2, _ = operacion(t, 1, revisor, imagen.VERSION, lambda: imagen.revisar(solicitud(t), ruta, referencias=refs))
            except Fallo as exc:
                juicio2 = dict(veredicto="INCIERTO", evidencia="No se pudo completar la segunda revisión visual. " + str(exc),
                               cambios="Comprueba la imagen manualmente antes de usarla.")
                revisor = "OR27"
            guardar_juicio(t, juicio2, revisor)
    db.guardar(root / "resultado" / nombre, datos)


def extraer(t, root):
    flow = t["flujo"]
    if "audio" in flow:
        return
    perfil = audio.disponible()
    if not perfil["disponible"]:
        raise Fallo("bloqueada", perfil["detalle"])
    datos, evento = operacion(t, 0, "local:audio", perfil["motor"], lambda: audio.analizar(
        root / "entrada" / flow["entrada"], root / "registros" / "audio"))
    flow["audio"] = datos
    texto = datos["transcripcion"] or "Sin transcripción. Estado de la pista: " + datos["estado_transcripcion"]
    metricas = {k: v for k, v in datos.items() if k != "transcripcion"}
    conservar(t, [archivo("transcripcion.txt", texto), archivo("metricas.json", db.serializar(metricas))],
              "local:audio", evento)
    db.actualizar(t)


def redactar(t, selector, indice):
    flow = t["flujo"]
    paso = t["plan"][indice]
    if paso["estado"] == "completado":
        return
    if paso["tipo"] == "codigo":
        encargo = """Entrega solo programa.py, un programa completo y autocontenido en Python 3.12.
Usa exclusivamente la biblioteca estándar. No uses red, archivos externos, procesos, entrada interactiva,
instalaciones ni servicios del equipo. El programa debe calcular el resultado pedido e imprimirlo en stdout.
Ajusta la salida a 32 KiB y el cálculo a unos segundos. OR27 lo ejecutará en un entorno aislado.
Si la solicitud requiere algo incompatible, explica el límite en la salida del programa, sin simular éxito."""
    else:
        encargo = """Entrega solo analisis.txt en texto plano. Responde al encargo a partir de las mediciones
y los segmentos proporcionados. Cita marcas de tiempo cuando existan y distingue los datos de las inferencias.
No afirmes haber escuchado la grabación. La transcripción automática puede contener errores de nombres o cifras.
Si falta voz o transcripción, explica lo que se pudo verificar técnicamente sin inventar el diálogo."""
    revision = flow.get("correccion")
    prompt = instruccion(encargo + "\nEn caso de corrección, resuelve los problemas señalados y entrega el archivo íntegro.",
                         solicitud=solicitud(t), datos=flow.get("audio"), correccion=revision,
                         archivos_actuales=leer_version(t))
    archivos, modelo, evento = selector.pedir(paso["titulo"], paso["tipo"], prompt, ENTREGA,
        lambda obj: revisar_archivos(obj, paso["rutas"], 32000), step=paso,
        autores={revision["revisor"]} if revision else ())
    conservar(t, archivos, modelo, evento)
    paso["estado"] = "completado"
    db.actualizar(t)


def correr(t):
    flow = t["flujo"]
    if flow.get("ejecucion", {}).get("turno") == turno(t):
        return
    perfil = ejecucion.disponible()
    if not perfil["disponible"]:
        raise Fallo("bloqueada", perfil["detalle"])
    codigo = next(a["contenido"] for a in leer_version(t) if a["ruta"] == "programa.py")
    datos, evento = operacion(t, 1, perfil["motor"], "3", lambda: ejecucion.ejecutar(codigo))
    flow["ejecucion"] = dict(ok=datos["ok"], motor=datos["motor"], error=datos["error"], turno=turno(t))
    flow["salida"] = datos["salida"] if datos["ok"] else datos["error"]
    conservar(t, [archivo("salida.txt", flow["salida"])], datos["motor"], evento)
    if not datos["ok"]:
        t["plan"][1]["estado"] = "error"
    db.actualizar(t)


def revisar(t, selector, datos):
    flow = t["flujo"]
    paso = t["plan"][-1]
    actuales = dictamenes_actuales(t)
    if len(actuales) >= flow["ronda"]:
        paso.update(estado="completado", modelo=actuales[-1]["revisor"])
        return
    ejec = flow.get("ejecucion")
    if ejec and not ejec["ok"]:
        paso.update(estado="completado", modelo=ejec["motor"])
        guardar_juicio(t, dict(veredicto="RECHAZADO", evidencia=ejec["error"][:1500],
                               cambios="Corrige el programa a partir del fallo de ejecución."), ejec["motor"])
        return
    paso["estado"] = "ejecutando"
    if (flow.get("audio", {}).get("estado_transcripcion") in {"error", "no_disponible", "sin_senal", "sin_voz_detectada"}
            and re.search(r"\b(?:transcri\w*|resum\w*|diálogo|conversación|acuerdos?|hablantes?|quién|dijeron|dijo)\b",
                          solicitud(t), re.I)):
        paso.update(estado="completado", modelo="OR27")
        guardar_juicio(t, dict(veredicto="INCIERTO",
            evidencia="Hay mediciones técnicas, pero falta la transcripción para verificar lo solicitado.",
            cambios="Comprueba la pista de voz y la instalación de Whisper antes de volver a intentar."), "OR27")
        return
    contexto = ejec or {"fuente": "Los segmentos y las mediciones son automáticos y no fueron revisados de oído."}
    dictaminar(t, selector, datos, contexto)
    paso.update(estado="completado", modelo=dictamenes_actuales(t)[-1]["revisor"])


def preparar_correccion(t, indice, datos):
    flow = t["flujo"]
    objetivo = t["plan"][indice]["rutas"][0]
    anterior = next(a["contenido"] for a in datos if a["ruta"] == objetivo)
    flow["correccion"] = dict(anterior=anterior, revision=t["review"], revisor=dictamenes_actuales(t)[-1]["revisor"])
    flow["ronda"] = 2
    for paso in t["plan"][indice:]:
        paso.update(estado="pendiente", modelo="")
        for nombre in paso["rutas"]:
            flow["entregas"].pop(nombre, None)
    for clave in ("ejecucion", "salida"):
        flow.pop(clave, None)
    db.actualizar(t, review="", veredicto="")


def procesar(t, selector):
    flow = t["flujo"]
    modo = flow["modo"]
    root = db.TASKS / t["id"]
    if not t["plan"]:
        pasos = [dict(titulo=titulo, instruccion=titulo, tipo=tipo, rutas=rutas, estado="pendiente", modelo="")
                 for titulo, tipo, rutas in PLANES[modo]]
        flow.update(criterios=[pasos[-1]["titulo"]], planificador="OR27")
        db.actualizar(t, plan=pasos)
    if modo == "imagen":
        generar_imagen(t, root)
    else:
        indice = 1 if modo == "audio" else 0
        if modo == "audio":
            extraer(t, root)
        elif "ejecucion" not in flow:
            perfil = ejecucion.disponible()
            if not perfil["disponible"]:
                raise Fallo("bloqueada", perfil["detalle"])
        while True:
            redactar(t, selector, indice)
            if modo == "ejecutar":
                correr(t)
            datos = leer_version(t)
            revisar(t, selector, datos)
            if flow["ronda"] == 1 and t["veredicto"] == "RECHAZADO":
                preparar_correccion(t, indice, datos)
                continue
            leer_version(t, publicar=True)
            break
    status, stage = db.TERMINALES[t["veredicto"]]
    db.actualizar(t, status=status, stage=stage, snapshot=True)
