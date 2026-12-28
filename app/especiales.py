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
    "multimedia": [
        ("Diseñar guion estructurado storyboard.json", "texto", ["storyboard.json"]),
        ("Producir medios MiniMax-H3 Video 2K / Speech 2.8 HD / Lyria 4 & Music 3.0", "multimedia", []),
        ("Verificar artefactos binarios G2-Media (ffprobe + SHA-256)", "revision", []),
    ],
}

ESQUEMA_STORYBOARD = {
    "type": "object",
    "properties": {
        "videos": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "ruta": {"type": "string"},
                    "modelo": {"type": "string"},
                    "prompt": {"type": "string"},
                },
                "required": ["ruta", "modelo", "prompt"],
                "additionalProperties": False,
            },
        },
        "locuciones": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "ruta": {"type": "string"},
                    "modelo": {"type": "string"},
                    "texto": {"type": "string"},
                },
                "required": ["ruta", "modelo", "texto"],
                "additionalProperties": False,
            },
        },
        "musica": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "ruta": {"type": "string"},
                    "modelo": {"type": "string"},
                    "prompt": {"type": "string"},
                },
                "required": ["ruta", "modelo", "prompt"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["videos", "locuciones", "musica"],
    "additionalProperties": False,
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
        familia_gen = "gemini" if usa_gcp else "openai"
        revisor_inicial = ("codex:" + imagen.VISOR) if (usa_gcp and imagen.BIN) else ("vertex:gemini-vision" if usa_gcp else ("codex:" + imagen.VISOR))
        try:
            juicio, _ = operacion(
                t,
                1,
                revisor_inicial,
                imagen.VERSION,
                lambda: imagen.revisar(
                    solicitud(t),
                    ruta,
                    referencias=refs or None,
                    familia_generadora=familia_gen,
                ),
            )
            revisor = imagen.ultimo_revisor_imagen(revisor_inicial)
            t["plan"][1]["modelo"] = revisor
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
                juicio2, _ = operacion(
                    t,
                    1,
                    revisor_inicial,
                    imagen.VERSION,
                    lambda: imagen.revisar(
                        solicitud(t),
                        ruta,
                        referencias=refs or None,
                        familia_generadora="gemini",
                    ),
                )
                revisor2 = imagen.ultimo_revisor_imagen(revisor_inicial)
                revisor = revisor2
                t["plan"][1]["modelo"] = revisor2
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
    g0_meta = flow.get("g0") or {}
    datos, evento = operacion(
        t,
        0,
        "local:audio",
        perfil["motor"],
        lambda: audio.analizar(
            root / "entrada" / flow["entrada"],
            root / "registros" / "audio",
            permitir_masivo_deepgram=True,
            contiene_sensibles=bool(g0_meta.get("contiene_sensibles")),
            strict_region=str(flow.get("strict_region_residency") or ""),
            task_id=t["id"],
            turno=turno(t),
        ),
    )
    flow["audio"] = datos
    cuerpo_transcripcion = (
        datos.get("transcripcion_diarizada")
        if int(datos.get("hablantes_detectados") or 0) > 1 and datos.get("transcripcion_diarizada")
        else datos["transcripcion"]
    )
    texto = cuerpo_transcripcion or "Sin transcripción. Estado de la pista: " + datos["estado_transcripcion"]
    metricas = {k: v for k, v in datos.items() if k not in ("transcripcion", "transcripcion_diarizada")}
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
    carril_pref = str(flow.get("carril_preferido") or "").strip()
    if carril_pref == "auto":
        carril_pref = ""
    contiene_sens = bool((flow.get("g0") or {}).get("contiene_sensibles"))
    strict_reg = str(flow.get("strict_region_residency") or "").strip()
    if carril_pref in ("e2b_sandbox", "modal_gpu", "kaggle_gpu", "kaggle_tpu") and (contiene_sens or strict_reg):
        flow["carril_degradado_por_pii"] = carril_pref
        carril_efectivo = ""
    else:
        carril_efectivo = carril_pref
    perfil = ejecucion.disponible(carril_efectivo) if carril_efectivo else ejecucion.disponible()
    if not perfil["disponible"]:
        raise Fallo("bloqueada", perfil["detalle"])
    codigo = next(a["contenido"] for a in leer_version(t) if a["ruta"] == "programa.py")
    spec_correr = (
        {"runtime": carril_efectivo, "contiene_sensibles": contiene_sens, "strict_region": strict_reg}
        if carril_efectivo
        else None
    )
    datos, evento = operacion(
        t,
        1,
        perfil["motor"],
        "3",
        (lambda: ejecucion.ejecutar(codigo, task_id=t["id"], turno=turno(t), runtime_spec=spec_correr))
        if spec_correr
        else (lambda: ejecucion.ejecutar(codigo)),
    )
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


def generar_multimedia(t, selector, root):
    import json as _json
    from . import minimax_multimodal

    flow = t["flujo"]
    refs = _referencias_imagen(t, root)
    paso_guion = t["plan"][0]
    if paso_guion["estado"] != "completado":
        prompt_sb = instruccion(
            "Diseña un storyboard.json válido para producción audiovisual determinista con MiniMax-H3 (Video 2K con audio), "
            "speech-2.8-hd (locución) y música (usa modelo 'lyria-4' si el usuario pide Lyria 4, 48 kHz, stems o canción con letra estructurada; "
            "de lo contrario usa 'music-3.0'). Incluye solo las listas solicitadas por el usuario (al menos un elemento en total).",
            solicitud=solicitud(t),
            imagen_referencia=refs[0].name if refs else "",
        )
        sb, modelo_sb, ev_sb = selector.pedir(
            paso_guion["titulo"],
            "texto",
            prompt_sb,
            ESQUEMA_STORYBOARD,
            lambda d: d if (d.get("videos") or d.get("locuciones") or d.get("musica")) else (_ for _ in ()).throw(Fallo("contrato", "El storyboard debe incluir al menos un activo multimedia.")),
            step=paso_guion,
        )
        if refs and sb.get("videos"):
            sb["videos"][0]["first_frame"] = str(refs[0])
        sb_txt = _json.dumps(sb, ensure_ascii=False, indent=2)
        conservar(t, [archivo("storyboard.json", sb_txt)], modelo_sb, ev_sb)
        flow["storyboard"] = sb
        paso_guion["estado"] = "completado"
        db.actualizar(t)
    sb = flow.get("storyboard") or _json.loads(next(a["contenido"] for a in leer_version(t) if a["ruta"] == "storyboard.json"))
    carpeta_media = root / "registros" / f"turno-{turno(t)}" / "multimedia"
    try:
        res_mm, ev_mm = operacion(
            t,
            1,
            "mmx:MiniMax-H3",
            "1.0.19",
            lambda: minimax_multimodal.ejecutar_storyboard_multimedia(sb, carpeta_media),
        )
    except minimax_multimodal.ErrorMiniMaxMultimodal as exc:
        raise Fallo("bloqueada", str(exc)) from exc
    for art in res_mm["artefactos"]:
        nombre_art = art["ruta"]
        datos_bin = (carpeta_media / nombre_art).read_bytes()
        ruta_reg = root / "registros" / f"turno-{turno(t)}" / "version-1" / str(ev_mm) / nombre_art
        db.guardar(ruta_reg, datos_bin)
        db.guardar(root / "resultado" / nombre_art, datos_bin)
        pref_prov = "google" if str(art.get("modelo") or "").startswith("lyria") else "mmx"
        flow["entregas"][nombre_art] = {
            "modelo": f"{pref_prov}:{art['modelo']}",
            "evento": ev_mm,
            "turno": turno(t),
            "version": 1,
            "sha256": art["sha256"],
        }
    leer_version(t, publicar=True)
    resumen_g2 = ", ".join(f"{a['ruta']} ({a['bytes']} B, sha256={a['sha256'][:12]})" for a in res_mm["artefactos"])
    modo_deg = bool(res_mm.get("modo_degradado")) or any(
        bool(a.get("modo_degradado") or a.get("sintetico")) for a in res_mm["artefactos"]
    )
    ffprobe_verificado = all(bool(a.get("ffprobe_ejecutado")) for a in res_mm["artefactos"]) and bool(res_mm["artefactos"])
    if modo_deg:
        flow["modo_degradado"] = True
    # B5: Registrar familia minimax explícitamente en entregas para que dictaminar() excluya a todo modelo de familia minimax como juez
    flow.setdefault("familias_autoras_extra", [])
    if "minimax" not in flow["familias_autoras_extra"]:
        flow["familias_autoras_extra"].append("minimax")
    t["plan"][2]["estado"] = "ejecutando"
    try:
        dictaminar(
            t,
            selector,
            leer_version(t, incluir_binarios=True),
            contexto={
                "g2_media_artefactos": res_mm["artefactos"],
                "resumen_g2": resumen_g2,
                "modo_degradado": modo_deg,
                "ffprobe_verificado": ffprobe_verificado,
            },
        )
        revisor_mm = dictamenes_actuales(t)[-1]["revisor"]
    except Fallo as exc:
        revisor_mm = "G2-Media"
        guardar_juicio(
            t,
            {
                "veredicto": "INCIERTO",
                "evidencia": f"Artefactos G2-Media verificados ({resumen_g2}), pero faltó juez semántico de familia independiente: {exc}",
                "cambios": "Ejecuta revisión semántica cross-family antes de aprobar producción multimedia.",
            },
            revisor_mm,
        )
    if (modo_deg or not ffprobe_verificado) and t["veredicto"] == "APROBADO":
        motivo_inc = (
            f"Producción multimedia en modo_degradado ({resumen_g2}); política Zero-Trust prohíbe APROBADO sobre síntesis degradada."
            if modo_deg
            else f"El revisor evaluó storyboard/metadatos sin inspección ffprobe de streams reales ({resumen_g2}); se degrada a INCIERTO (B5)."
        )
        guardar_juicio(
            t,
            {
                "veredicto": "INCIERTO",
                "evidencia": motivo_inc,
                "cambios": "Verifica streams multimedia reales con ffprobe/visor multimodal en vivo para obtener APROBADO.",
            },
            revisor_mm,
        )
    t["plan"][2].update(estado="completado", modelo=revisor_mm)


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
    elif modo == "multimedia":
        generar_multimedia(t, selector, root)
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
