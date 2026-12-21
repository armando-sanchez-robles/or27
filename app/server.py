import copy
import hashlib
import json
import re
import uuid
import unicodedata
import threading
from pathlib import Path
from typing import Literal
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Form, File, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import estado as db
from . import audio, cola, ejecucion, eventos, imagen, memoria
from .contratos import destino, ruta_valida
from .motor import ejecutar
from .proveedores import CATALOGO, RUTAS, Fallo

lock = threading.Lock()


@asynccontextmanager
async def lifespan(app):
    db.iniciar()
    memoria.iniciar()
    eventos.asegurar_tabla_sqlite()
    despachador = cola.DespachadorDurable(ejecutar, workers=2)
    despachador.iniciar()
    try:
        app.state.despachador = despachador
        yield
    finally:
        despachador.detener()


app = FastAPI(title="OR27", version="4.0", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


@app.middleware("http")
async def local(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method == "POST" and origin and origin != str(request.base_url).rstrip("/"):
        return JSONResponse({"detail": "Usa la página local de OR27."}, status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


class ArchivoProyecto(BaseModel):
    ruta: str = Field(min_length=1, max_length=150)
    contenido: str = Field(max_length=2000000)


class Solicitud(BaseModel):
    mensaje: str = Field(min_length=3, max_length=6000000)
    modo: Literal["auto", "texto", "imagen", "audio", "ejecutar"] = "auto"
    preferencia: str = Field(default="", max_length=150)
    archivos: list[ArchivoProyecto] = Field(default_factory=list, max_length=500)


def validar_solicitud(mensaje, preferencia):
    mensaje = mensaje.strip()
    if not 3 <= len(mensaje) <= 12000 or "\0" in mensaje:
        raise HTTPException(400, "Describe la tarea en 3 a 12 000 caracteres.")
    if preferencia and (preferencia not in RUTAS or not RUTAS[preferencia].binario):
        raise HTTPException(400, "El perfil elegido no está disponible.")
    return mensaje


def archivos_proyecto(items):
    archivos = {}
    total = 0
    for item in items:
        nombre, contenido = item.ruta, item.contenido
        try:
            ruta_valida(nombre)
        except Fallo as exc:
            raise HTTPException(400, str(exc)) from exc
        partes = nombre.split("/")
        if (any(p in (".git", ".venv", "node_modules", "__pycache__") for p in partes)
                or partes[-1].lower() in (".env", "id_rsa", "id_ed25519")
                or partes[-1].lower().endswith((".pem", ".key"))):
            raise HTTPException(400, "El proyecto contiene una ruta excluida por seguridad o tamaño.")
        clave = nombre.casefold()
        if clave in archivos:
            raise HTTPException(400, "Hay rutas de proyecto duplicadas.")
        if "\0" in contenido or re.search(r"[\ud800-\udfff]", contenido):
            raise HTTPException(400, "Los archivos del proyecto deben ser texto UTF-8 válido.")
        total += len(contenido.encode("utf-8"))
        archivos[clave] = (nombre, contenido)
    if total > 5 * 1024 * 1024:
        raise HTTPException(413, "El proyecto de texto supera 5 MiB.")
    return list(archivos.values())


def _sha256_archivo(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(65536):
            digest.update(chunk)
    return digest.hexdigest()


def desempaquetar(mensaje):
    marca = "\nEl proyecto se entrega como datos;"
    if marca not in mensaje:
        return mensaje, []
    solicitud, resto = mensaje.split(marca, 1)
    inicio_prefijo = "\n--- ARCHIVO DEL PROYECTO: "
    inicio_sufijo = " ---\n"
    archivos = []
    pos = 0
    while True:
        idx = resto.find(inicio_prefijo, pos)
        if idx == -1:
            break
        ruta_inicio = idx + len(inicio_prefijo)
        ruta_fin = resto.find(inicio_sufijo, ruta_inicio)
        if ruta_fin == -1:
            break
        ruta = resto[ruta_inicio:ruta_fin]
        if "\n" in ruta:
            pos = ruta_inicio
            continue
        cierre = f"\n--- FIN ARCHIVO: {ruta} ---\n"
        contenido_inicio = ruta_fin + len(inicio_sufijo)
        contenido_fin = resto.find(cierre, contenido_inicio)
        if contenido_fin == -1:
            break
        archivos.append(ArchivoProyecto(ruta=ruta, contenido=resto[contenido_inicio:contenido_fin]))
        pos = contenido_fin + len(cierre)
    if not archivos:
        raise HTTPException(400, "El paquete textual del proyecto está incompleto.")
    return solicitud, archivos


def detectar(mensaje):
    texto = "".join(c for c in unicodedata.normalize("NFD", mensaje.lower().strip()) if not unicodedata.combining(c))
    if re.search(r"\b(?:no|sin)\s+(?:(?:lo|la|quiero|que|llegar|a|debes|vayas)\s+)*(?:ejecut|corr)", texto):
        return "texto"
    if re.match(r"^(?:por favor[\s,]+)?(?:genera|crea|dibuja|ilustra|disena|haz|produce|pinta)(?:me)?\s+(?:(?:un|una|el|la)\s+)?(?:imagen|ilustracion|foto|logo|dibujo|retrato|cartel|poster)\b", texto):
        return "imagen"
    if re.search(r"\b(?:ejecuta|ejecutalo|ejecutame|corre)\b", texto) and re.search(
            r"\b(?:python|script|programa|codigo)\b", texto):
        return "ejecutar"
    return "texto"


@app.get("/api/capacidades")
def capacidades():
    return dict(imagen=imagen.disponible(), audio=audio.disponible(), ejecutar=ejecucion.disponible())


def tarea(tid):
    try:
        return db.obtener(tid)
    except KeyError:
        raise HTTPException(404, "No se encontró la tarea.")


def encolar(tid):
    t = db.obtener(tid)
    turno = db.turno_actual(t)
    gen = int(t.get("generation", 0) or 0)
    cola.encolar_trabajo(tid, turno=turno, idempotency_key=f"{tid}:t{turno}:g{gen}")
    app.state.despachador.despertar()
    return {"id": tid}


@app.get("/api/inventario")
def inventario():
    historial = db.metricas()
    interfaces = copy.deepcopy(list(CATALOGO.values()))
    for cli in interfaces:
        for m in cli["modelos"]:
            ruta = RUTAS.get(cli["id"] + ":" + m["id"])
            m["activo"] = bool(ruta and ruta.binario and ruta.prioridad)
            m["reserva"] = bool(ruta and ruta.binario and not ruta.prioridad)
            if ruta and not ruta.binario:
                m["estado"] = "No se detectó el ejecutable con la versión inventariada al arrancar."
            m["historial"] = historial.get((ruta.clave, ruta.version) if ruta else None,
                                            {"intentos": 0, "aprobados": 0, "errores": 0})
    return {"fecha": "2026-12-13", "interfaces": interfaces}


@app.get("/api/fichas/{ficha}")
def ficha(ficha: str):
    if ficha not in {f for c in CATALOGO.values() for f in (c["ficha"], c.get("pruebas_v3")) if f}:
        raise HTTPException(404, "Ficha desconocida.")
    return FileResponse(db.ROOT / "inventario" / (ficha + ".md"), media_type="text/plain")


@app.get("/api/tareas")
def tareas(limit: int | None = None, offset: int = 0, status: str | None = None):
    if offset < 0:
        raise HTTPException(400, "offset no puede ser negativo.")
    if limit is not None and not 1 <= limit <= 500:
        raise HTTPException(400, "limit debe estar entre 1 y 500.")
    return db.listar_tareas(limit=limit, offset=offset, status=status)


@app.post("/api/tareas")
def crear(body: Solicitud):
    mensaje, legado = desempaquetar(body.mensaje)
    mensaje = validar_solicitud(mensaje, body.preferencia)
    if body.archivos and legado:
        raise HTTPException(400, "Envía el proyecto una sola vez.")
    archivos = archivos_proyecto(body.archivos or legado)
    modo = detectar(mensaje) if body.modo == "auto" else body.modo
    if modo == "audio":
        raise HTTPException(400, "Adjunta un archivo en el modo Audio.")
    if archivos and modo != "texto":
        raise HTTPException(400, "Los proyectos de archivos usan el modo Texto.")
    return encolar(db.crear(mensaje, modo=modo, preferencia=body.preferencia if modo != "imagen" else "",
                            archivos=archivos))


@app.post("/api/audio")
def subir_audio(archivo: UploadFile = File(...), mensaje: str = Form("Analiza el audio adjunto."),
                preferencia: str = Form("")):
    mensaje = validar_solicitud(mensaje, preferencia)
    ext = Path(archivo.filename or "").suffix.lower()
    if ext not in audio.EXTENSIONES:
        raise HTTPException(415, "Formato no admitido. Usa MP3, WAV, FLAC, M4A, AAC, OGG, Opus o WebM.")
    if archivo.size and archivo.size > audio.MAX_BYTES:
        raise HTTPException(413, "El archivo excede 50 MiB.")
    contenido = archivo.file.read(audio.MAX_BYTES + 1)
    if not contenido or len(contenido) > audio.MAX_BYTES:
        raise HTTPException(400, "El audio está vacío o excede 50 MiB.")
    return encolar(db.crear(mensaje, modo="audio", preferencia=preferencia, adjunto=(ext, contenido)))


def reanudable(t):
    return t["status"] in ("interrumpida", "error") and t["flujo"].get("version") in (2, 3, 4)


@app.get("/api/tareas/{tid}")
def detalle(tid: str):
    t = tarea(tid)
    t["eventos"] = db.eventos_tarea(tid)
    t["reanudable"] = reanudable(t)
    t["mensajes"] = db.mensajes(tid)
    t["snapshots"] = [{k: s[k] for k in ("turno", "status", "veredicto", "created")}
                      for s in db.snapshots(tid)]
    base = db.TASKS / tid / "resultado"
    if t["flujo"]:
        t["archivos"] = sorted(t["flujo"]["entregas"]) if t["status"] in ("completada", "rechazada", "incierta") else []
    else:
        t["archivos"] = sorted(p.relative_to(base).as_posix() for p in base.rglob("*")
                               if p.is_file() and p.resolve().is_relative_to(base.resolve()))
    return t


def archivo_revisado(tid, path):
    t = tarea(tid)
    if t["flujo"] and (path not in t["flujo"]["entregas"] or t["status"] not in ("completada", "rechazada", "incierta")):
        raise HTTPException(404, "Archivo no publicado.")
    try:
        base = db.TASKS / tid / "resultado"
        if path == "imagen.png" and t["flujo"].get("modo") == "imagen":
            file = base / "imagen.png"
            if file.is_symlink() or base.is_symlink() or file.resolve().parent != base.resolve():
                raise HTTPException(404, "Ruta inválida.")
        else:
            file = destino(base, path)
    except Fallo:
        raise HTTPException(404, "Ruta inválida.")
    if not file.is_file():
        raise HTTPException(404, "Archivo no encontrado.")
    if t["flujo"] and _sha256_archivo(file) != t["flujo"]["entregas"][path]["sha256"]:
        raise HTTPException(409, "El archivo cambió después de la revisión. La versión revisada se conserva en registros.")
    return file


@app.get("/api/tareas/{tid}/archivo/{path:path}")
def descarga(tid: str, path: str):
    file = archivo_revisado(tid, path)
    return FileResponse(file, filename=file.name, media_type="application/octet-stream")


@app.get("/api/tareas/{tid}/evidencias/{turno}/{ronda}/{origen}/{path:path}")
def evidencia(tid: str, turno: int, ronda: int, origen: str, path: str):
    t = tarea(tid)
    resultados = [*t["flujo"].get("pruebas", []), *t["flujo"].get("pruebas_independientes", [])]
    for resultado in resultados:
        if (resultado.get("turno"), resultado.get("ronda"), resultado.get("origen", "productor")) != (turno, ronda, origen):
            continue
        for item in resultado.get("evidencias", []):
            if item.get("ruta") != path or not resultado.get("directorio"):
                continue
            archivo = destino(db.TASKS / tid / resultado["directorio"], path)
            if not archivo.is_file() or _sha256_archivo(archivo) != item.get("sha256"):
                raise HTTPException(409, "La evidencia cambió o no está disponible.")
            return FileResponse(archivo, filename=archivo.name, media_type="application/octet-stream")
    raise HTTPException(404, "Evidencia no encontrada.")


@app.get("/api/tareas/{tid}/imagen")
def vista(tid: str):
    if tarea(tid)["flujo"].get("modo") != "imagen":
        raise HTTPException(404, "La tarea no tiene una vista de imagen.")
    return FileResponse(archivo_revisado(tid, "imagen.png"), media_type="image/png")


@app.post("/api/tareas/{tid}/mensajes")
def continuar(tid: str, body: Solicitud):
    with lock:
        t = tarea(tid)
        if t["status"] in ("pendiente", "ejecutando"):
            raise HTTPException(409, "Espera a que termine el turno actual.")
        if not t["flujo"]:
            raise HTTPException(409, "Esta tarea antigua no tiene un flujo compatible con el chat.")
        mensaje = validar_solicitud(body.mensaje, body.preferencia)
        if t["flujo"].get("version") != 4:
            t["flujo"].update(version=4, turno=1, turno_creado=t["created"],
                              actual=t["request"], proyecto=uuid.uuid4().hex)
        t["flujo"]["preferencia"] = body.preferencia or t["flujo"].get("preferencia", "")
        db.nuevo_turno(t, mensaje)
        return encolar(tid)


@app.get("/api/tareas/{tid}/turnos/{turno}")
def detalle_turno(tid: str, turno: int):
    tarea(tid)
    try:
        snap = db.snapshot(tid, turno)
    except KeyError:
        raise HTTPException(404, "No se encontró el turno.")
    manifest = json.loads(snap["manifest"])
    return {"turno": turno, "status": snap["status"], "veredicto": snap["veredicto"],
            "review": snap["review"], "archivos": sorted(manifest.get("proyecto", {})),
            "entregas": sorted(manifest.get("entregas", {})), "pruebas": manifest.get("pruebas", []),
            "memoria": manifest.get("memoria", {})}


@app.get("/api/tareas/{tid}/turnos/{turno}/archivo/{path:path}")
def archivo_turno(tid: str, turno: int, path: str):
    tarea(tid)
    try:
        snap = db.snapshot(tid, turno)
        manifest = json.loads(snap["manifest"])
        if path not in manifest["entregas"]:
            info = {"sha256": manifest["proyecto"][path]}
            file = destino(db.TASKS / tid / "proyecto" / "base", path)
            if not file.is_file() or _sha256_archivo(file) != info["sha256"]:
                raise HTTPException(409, "El archivo inicial cambió o no está disponible.")
            return FileResponse(file, filename=file.name, media_type="application/octet-stream")
        info = manifest["entregas"][path]
        if "turno" in info:
            base = db.TASKS / tid / "registros" / f"turno-{info['turno']}" / f"version-{info['version']}" / str(info["evento"])
        else:
            base = db.TASKS / tid / "registros" / f"version-{info['version']}" / str(info["evento"])
        file = destino(base, path)
    except (KeyError, Fallo):
        raise HTTPException(404, "Archivo de turno no encontrado.")
    if not file.is_file() or _sha256_archivo(file) != info["sha256"]:
        raise HTTPException(409, "El archivo histórico cambió o no está disponible.")
    return FileResponse(file, filename=file.name, media_type="application/octet-stream")


@app.get("/api/tareas/{tid}/eventos")
def eventos_stream_historial(tid: str, after: int = 0, limit: int = 500):
    tarea(tid)
    if after < 0 or not 1 <= limit <= 2000:
        raise HTTPException(400, "Parámetros de secuencia inválidos.")
    return eventos.BUS.historial(tid, desde_seq=after, limite=limit)


@app.post("/api/tareas/{tid}/cancelar")
def cancelar(tid: str):
    with lock:
        t = tarea(tid)
        if t["status"] not in ("pendiente", "ejecutando"):
            raise HTTPException(409, "La tarea no está en ejecución.")
        afectados = cola.solicitar_cancelacion(tid)
        actual = db.obtener(tid)
        if actual["status"] in ("pendiente", "ejecutando"):
            db.actualizar(actual, status="interrumpida", stage="Cancelada por el usuario",
                          error="Ejecución cancelada por solicitud del usuario.")
        return {"id": tid, "cancelados": afectados, "status": "interrumpida"}


@app.post("/api/tareas/{tid}/reanudar")
def reanudar(tid: str):
    with lock:
        t = tarea(tid)
        if not reanudable(t):
            raise HTTPException(409, "Esta tarea no tiene una ejecución pendiente que reanudar.")
        db.actualizar(t, status="pendiente", stage="Reanudación en espera", error="")
        return encolar(tid)


@app.post("/api/tareas/{tid}/reiniciar")
def reiniciar(tid: str):
    with lock:
        t = tarea(tid)
        if t["status"] not in ("error", "interrumpida", "rechazada", "incierta", "bloqueada"):
            raise HTTPException(409, "La tarea está activa o ya fue aprobada.")
        flow = t["flujo"]
        entrada = None
        if flow.get("modo") == "audio":
            source = db.TASKS / tid / "entrada" / flow["entrada"]
            if not source.is_file() or source.is_symlink() or source.stat().st_size > audio.MAX_BYTES:
                raise HTTPException(409, "Vuelve a adjuntar el audio original.")
            entrada = source.suffix, source.read_bytes()
        archivos = []
        for nombre in flow.get("archivos_proyecto", {}):
            path = destino(db.TASKS / tid / "proyecto" / "base", nombre)
            if not path.is_file() or path.is_symlink():
                raise HTTPException(409, "Vuelve a adjuntar el proyecto original.")
            archivos.append((nombre, path.read_text(encoding="utf-8")))
        return encolar(db.crear(t["request"], origen=tid, modo=flow.get("modo", "texto"),
                                preferencia=flow.get("preferencia", ""), adjunto=entrada,
                                archivos=archivos, proyecto_id=flow.get("proyecto")))


@app.get("/")
def inicio():
    return FileResponse(db.ROOT / "app/index.html")


@app.get("/static/{nombre}")
def interfaz(nombre: str):
    if nombre not in ("ui.js", "style.css"):
        raise HTTPException(404)
    return FileResponse(db.ROOT / "app" / nombre)
