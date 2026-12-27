import asyncio
from contextlib import asynccontextmanager
import contextvars
import copy
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import socket
import threading
from typing import Literal
import unicodedata
import urllib.parse
import uuid
import zipfile

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware
import uvicorn

from . import (
    artefactos,
    auditoria_cloud_codigo,
    audio,
    axion_physical_ai,
    blender_estudio,
    cerebras_integracion,
    code_agent,
    cohere_integracion,
    cola,
    compuertas,
    cumplimiento,
    deepgram_integracion,
    e2b_integracion,
    ejecucion,
    empresas_academia,
    empresas_gemelas,
    estado as db,
    estrategias,
    eventos,
    finanzas_publicas,
    finops,
    finops_conciliacion,
    fred_integracion,
    gcp_ejecucion,
    gcp_preview,
    gcp_storage,
    gobierno_claves,
    groq_integracion,
    imagen,
    kaggle_integracion,
    lyria_integracion,
    mcp_servidor,
    memoria,
    memoria_episodica,
    mistral_ocr,
    modal_integracion,
    neon_integracion,
    nvidia_nim_integracion,
    observabilidad,
    osv_sca,
    perfiles_mcp,
    proveedores,
    resiliencia,
    seguridad_llm,
    tavily_integracion,
    tiingo_integracion,
    turnos,
    upstash_integracion,
    verificacion_seguridad_codigo,
    verificacion_ui_preview,
    wolfram_integracion,
)
from .almacen import backend_activo
from .contratos import destino, ruta_valida
from .motor import ejecutar
from .proveedores import CATALOGO, RUTAS, Fallo

lock = threading.Lock()
CSRF_COOKIE = "or27_csrf"
CSRF_HEADER = "x-or27-token"
ADMIN_HEADER = "x-or27-admin-token"
_SESSION_CSRF = secrets.token_urlsafe(32)
_REQUEST_VK_CTX: contextvars.ContextVar[dict | None] = contextvars.ContextVar("_REQUEST_VK_CTX", default=None)


def token_csrf_actual() -> str:
    semilla = (os.getenv("OR27_CSRF_SHARED_SECRET") or "").strip()
    if semilla:
        return hmac.new(semilla.encode("utf-8"), b"or27-csrf-multi-replica-v1", hashlib.sha256).hexdigest()
    return _SESSION_CSRF


def _token_valido(recibido: str | None) -> bool:
    return bool(recibido) and hmac.compare_digest(str(recibido), token_csrf_actual())


def _token_admin_valido(request: Request) -> bool:
    esperado = (os.getenv("OR27_ADMIN_TOKEN") or "").strip()
    if not esperado:
        return False
    directo = (request.headers.get(ADMIN_HEADER) or "").strip()
    if directo and hmac.compare_digest(directo, esperado):
        return True
    auth = (request.headers.get("authorization") or "").strip()
    if auth.lower().startswith("bearer "):
        cand = auth[7:].strip()
        if cand and not cand.startswith(gobierno_claves.PREFIJO_VIRTUAL_KEY):
            return hmac.compare_digest(cand, esperado)
    return False


def _es_contexto_navegador(request: Request) -> bool:
    if getattr(request.state, "virtual_key", None) is not None or getattr(request.state, "admin_token_ok", False):
        return False
    if (os.getenv("OR27_REQUIRE_CSRF") or "") == "1":
        return True
    return any(h in request.headers for h in ("sec-fetch-site", "origin", "cookie")) or ("token" in request.query_params)


def _exigir_admin_local(request: Request | None = None) -> None:
    """Bloquea que una Virtual API Key de tenant acceda a operaciones administrativas o resuelva gates HITL/CEO (U-1.8)."""
    vk = getattr(request.state, "virtual_key", None) if request is not None else _REQUEST_VK_CTX.get()
    if vk is not None and vk.get("rol", "tenant") != "admin":
        raise HTTPException(
            403,
            "Operación reservada al operador administrador local: las Virtual API Keys de tenant no tienen rol admin.",
        )


def _exigir_acceso_tenant_objeto(flujo_o_meta: dict | None, vk: dict | None = None) -> None:
    vk_ef = vk if vk is not None else _REQUEST_VK_CTX.get()
    if vk_ef is None or vk_ef.get("rol") == "admin":
        return
    tenant_obj = str((flujo_o_meta or {}).get("tenant_id") or "")
    if tenant_obj != str(vk_ef.get("tenant_id") or ""):
        raise HTTPException(403, "Acceso multi-tenant denegado: el recurso pertenece a otro tenant (IDOR bloqueado).")


def _inicializar_almacenes_startup() -> None:
    db.iniciar()
    memoria.iniciar()
    eventos.asegurar_tabla_sqlite()
    finops.asegurar_tabla_finops()
    gobierno_claves.asegurar_tablas_gobierno()
    empresas_gemelas.asegurar_tablas_empresas()


preview_app = FastAPI(title="OR27 Preview Sandbox Origin", version="7.0")
preview_app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

_ORIGENES_PREVIEW_PERMITIDOS = frozenset({
    "null",
    "http://127.0.0.1:8765",
    "http://localhost:8765",
    "http://127.0.0.1:8766",
    "http://localhost:8766",
    "http://testserver",
})


@preview_app.middleware("http")
async def middleware_preview_aislado(request: Request, call_next):
    origin = (request.headers.get("origin") or "").strip().casefold()
    puerto_p = gcp_preview.puerto_preview_local()
    permitidos_din = _ORIGENES_PREVIEW_PERMITIDOS | {f"http://127.0.0.1:{puerto_p}", f"http://localhost:{puerto_p}"}
    if origin and origin not in permitidos_din:
        return JSONResponse({"detail": "Origen externo no autorizado para el sandbox preview local."}, status_code=403)
    sec_site = (request.headers.get("sec-fetch-site") or "").strip().casefold()
    if sec_site == "cross-site" and origin not in ("null", ""):
        return JSONResponse({"detail": "Petición cross-site externa bloqueada en origen de preview."}, status_code=403)
    if request.method == "OPTIONS":
        return Response(
            status_code=204,
            headers={
                "Access-Control-Allow-Origin": "null" if origin == "null" else (origin or "*"),
                "Access-Control-Allow-Methods": "GET, POST, PUT, PATCH, DELETE, OPTIONS, HEAD",
                "Access-Control-Allow-Headers": "Content-Type, Authorization, Accept, X-Requested-With",
                "Content-Security-Policy": gcp_preview.CSP_SANDBOX_PREVIEW,
            },
        )
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = gcp_preview.CSP_SANDBOX_PREVIEW
    response.headers["Cross-Origin-Resource-Policy"] = "cross-origin"
    if origin in permitidos_din:
        response.headers["Access-Control-Allow-Origin"] = origin
    return response


@preview_app.get("/preview/{tid}")
def preview_origin_redirigir_raiz(tid: str):
    try:
        db.obtener(tid)
    except KeyError:
        raise HTTPException(404, "No se encontró la tarea.")
    return RedirectResponse(
        url=f"/preview/{tid}/",
        status_code=307,
        headers={"Content-Security-Policy": gcp_preview.CSP_SANDBOX_PREVIEW},
    )


@preview_app.api_route("/preview/{tid}/", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"])
@preview_app.api_route("/preview/{tid}/{subpath:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"])
async def preview_origin_proxy_cloud_run(request: Request, tid: str, subpath: str = ""):
    try:
        t = db.obtener(tid)
    except KeyError:
        raise HTTPException(404, "No se encontró la tarea.")
    prev = ((t.get("flujo") or {}).get("preview")) or {}
    if prev.get("estado") != "activo" or not prev.get("service_uri"):
        raise HTTPException(
            409,
            "El sandbox interactivo de esta tarea no está activo. Despliégalo desde el panel de OR27.",
        )
    cuerpo = await request.body()
    if len(cuerpo) > 16 * 1024 * 1024:
        raise HTTPException(413, "El cuerpo de la petición al sandbox preview excede el límite de 16 MiB.")
    prev_refrescado = await asyncio.to_thread(gcp_preview.refrescar_urls_firmadas_preview_si_expiradas, tid, prev)
    if prev_refrescado.get("urls_firmadas_refrescadas"):
        with lock:
            try:
                t_up = db.obtener(tid)
                t_up["flujo"]["preview"] = prev_refrescado
                db.actualizar(t_up)
            except Exception:
                pass
        prev = prev_refrescado
    try:
        status, hdrs, resp_body = await asyncio.to_thread(
            gcp_preview.proxificar_peticion_preview,
            prev["service_uri"],
            request.method,
            subpath,
            request.url.query,
            dict(request.headers),
            cuerpo,
            tid,
        )
    except gcp_preview.ErrorPreviewGCP as exc:
        raise HTTPException(502, str(exc)) from exc
    multi_cookies_raw = hdrs.pop("X-OR27-Set-Cookie-Multi", "")
    if multi_cookies_raw:
        hdrs.pop("Set-Cookie", None)
    resp_out = Response(content=resp_body, status_code=status, headers=hdrs)
    if multi_cookies_raw:
        for ck in json.loads(multi_cookies_raw):
            resp_out.headers.append("set-cookie", ck)
    return resp_out


async def _iniciar_listener_preview_secundario() -> tuple[uvicorn.Server | None, asyncio.Task | None, socket.socket | None]:
    if (os.getenv("OR27_DISABLE_PREVIEW_LISTENER") or "").strip() == "1":
        return None, None, None
    puerto = gcp_preview.puerto_preview_local()
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", puerto))
        sock.setblocking(False)
    except OSError:
        try:
            sock.close()
        except OSError:
            pass
        return None, None, None
    cfg = uvicorn.Config(preview_app, host="127.0.0.1", port=puerto, log_level="error", access_log=False)
    srv = uvicorn.Server(cfg)
    srv.install_signal_handlers = lambda: None
    tarea_srv = asyncio.create_task(srv.serve(sockets=[sock]))
    return srv, tarea_srv, sock


@asynccontextmanager
async def lifespan(app):
    await asyncio.to_thread(_inicializar_almacenes_startup)
    num_workers = max(1, min(16, int(os.getenv("OR27_QUEUE_WORKERS") or "2")))
    despachador = cola.DespachadorDurable(ejecutar, workers=num_workers)
    despachador.iniciar()
    await asyncio.to_thread(empresas_gemelas.reconciliar_corridas_huerfanas)
    srv_prev, task_prev, sock_prev = await _iniciar_listener_preview_secundario()
    try:
        app.state.despachador = despachador
        app.state.csrf_token = token_csrf_actual()
        app.state.preview_port = gcp_preview.puerto_preview_local()
        yield
    finally:
        if srv_prev is not None:
            srv_prev.should_exit = True
        if task_prev is not None:
            try:
                await asyncio.wait_for(task_prev, timeout=2.0)
            except (asyncio.TimeoutError, Exception):
                task_prev.cancel()
        if sock_prev is not None:
            try:
                sock_prev.close()
            except OSError:
                pass
        despachador.detener()


app = FastAPI(title="OR27", version="7.0.0", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


@app.middleware("http")
async def local(request: Request, call_next):
    request.state.virtual_key = None
    request.state.admin_token_ok = _token_admin_valido(request)

    sec_site = (request.headers.get("sec-fetch-site") or "").strip().casefold()
    if sec_site and sec_site not in ("same-origin", "none"):
        return JSONResponse({"detail": "Petición cross-site bloqueada por seguridad local de OR27."}, status_code=403)

    ruta_req = request.url.path
    es_preview = ruta_req == "/preview" or ruta_req.startswith("/preview/")
    origin = (request.headers.get("origin") or "").strip()
    sec_dest = (request.headers.get("sec-fetch-dest") or "").strip().casefold()

    if ruta_req.startswith("/api/"):
        if origin.casefold() == "null" or (origin and origin.rstrip("/") != str(request.base_url).rstrip("/")):
            return JSONResponse(
                {"detail": "Origen no autorizado para invocar la API de control de OR27."},
                status_code=403,
            )
        if sec_dest in ("iframe", "frame", "embed", "object"):
            return JSONResponse(
                {"detail": "Los iframes no tienen permitido consumir endpoints de la API de OR27."},
                status_code=403,
            )
        referer = request.headers.get("referer") or ""
        if referer:
            parsed_ref = urllib.parse.urlsplit(referer)
            ruta_ref = parsed_ref.path or ""
            if ruta_ref == "/preview" or ruta_ref.startswith("/preview/") or parsed_ref.port == gcp_preview.puerto_preview_local():
                return JSONResponse(
                    {"detail": "Las aplicaciones del sandbox no pueden invocar la API interna de OR27."},
                    status_code=403,
                )

    # U-1.8: Autenticar criptográficamente cualquier Virtual API Key ANTES de eximir CSRF o entrar al endpoint
    raw_vk = gobierno_claves.extraer_clave_virtual_headers(request.headers)
    auth_hdr = (request.headers.get("authorization") or "").strip()
    if raw_vk:
        origen_ip = request.client.host if request.client else "api"
        try:
            request.state.virtual_key = gobierno_claves.autenticar_clave_virtual(
                raw_vk,
                recurso=ruta_req,
                origen=origen_ip,
            )
        except gobierno_claves.ErrorGobiernoClave as exc:
            return JSONResponse({"detail": str(exc)}, status_code=exc.codigo_http)
    elif auth_hdr and not request.state.admin_token_ok and ruta_req.startswith("/api/"):
        return JSONResponse({"detail": "Credencial Authorization inválida o no reconocida."}, status_code=401)

    if (os.getenv("OR27_REQUIRE_AUTH") or "").strip() == "1" and ruta_req.startswith("/api/"):
        tiene_csrf = _token_valido(request.headers.get(CSRF_HEADER) or request.cookies.get(CSRF_COOKIE))
        if request.state.virtual_key is None and not request.state.admin_token_ok and not tiene_csrf:
            return JSONResponse(
                {"detail": "Autenticación requerida por OR27_REQUIRE_AUTH=1 (Virtual API Key, Admin Token o sesión CSRF)."},
                status_code=401,
            )

    es_mutacion = request.method in ("POST", "PUT", "DELETE", "PATCH")
    es_stream = ruta_req.endswith("/stream")
    if es_mutacion and origin and origin != str(request.base_url).rstrip("/"):
        return JSONResponse({"detail": "Usa la página local de OR27."}, status_code=403)

    if es_mutacion and _es_contexto_navegador(request):
        if es_preview:
            tok_prev = request.headers.get(CSRF_HEADER) or request.cookies.get(CSRF_COOKIE)
            if not _token_valido(tok_prev):
                return JSONResponse({"detail": "Sesión local requerida para interactuar con el sandbox."}, status_code=403)
        else:
            tok_hdr = request.headers.get(CSRF_HEADER)
            if not _token_valido(tok_hdr):
                return JSONResponse({"detail": "Falta o es inválido el token anti-CSRF X-OR27-Token."}, status_code=403)

    if es_stream and _es_contexto_navegador(request):
        tok = (
            request.headers.get(CSRF_HEADER)
            or request.cookies.get(CSRF_COOKIE)
            or request.query_params.get("token")
        )
        if not _token_valido(tok):
            return JSONResponse({"detail": "Stream SSE requiere sesión local autenticada (CSRF)."}, status_code=403)

    tok_ctx = _REQUEST_VK_CTX.set(request.state.virtual_key)
    try:
        response = await call_next(request)
    finally:
        _REQUEST_VK_CTX.reset(tok_ctx)

    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    if es_preview:
        response.headers["Content-Security-Policy"] = gcp_preview.CSP_SANDBOX_PREVIEW
        response.headers["Referrer-Policy"] = "no-referrer"
    if ruta_req in ("/", "/api/sesion") and request.state.virtual_key is None:
        response.set_cookie(
            CSRF_COOKIE,
            token_csrf_actual(),
            httponly=True,
            samesite="strict",
            path="/",
        )
    return response


class ArchivoProyecto(BaseModel):
    ruta: str = Field(min_length=1, max_length=180)
    contenido: str = Field(max_length=2000000)


class Solicitud(BaseModel):
    mensaje: str = Field(min_length=3, max_length=6000000)
    modo: Literal["auto", "texto", "imagen", "audio", "ejecutar", "multimedia"] = "auto"
    carril: Literal[
        "auto",
        "cloud_run_job",
        "axion_arm64",
        "vertex_sandbox",
        "colab_mcp",
        "modal_gpu",
        "kaggle_gpu",
        "kaggle_tpu",
        "e2b_sandbox",
    ] = "auto"
    preferencia: str = Field(default="", max_length=150)
    archivos: list[ArchivoProyecto] = Field(default_factory=list, max_length=500)
    modo_finops: Literal["", "simulacion_paralela", "aplicacion_activa"] = ""
    presupuesto_max_usd: float | None = Field(default=None, gt=0, le=500)
    perfil_mcp: Literal["P0", "P1", "P2", "P3"] = "P0"
    auditoria_profunda: bool = False


class PoliticaFinOpsSolicitud(BaseModel):
    modo_finops: Literal["simulacion_paralela", "aplicacion_activa"] | None = None
    tarea_max_api_usd: float | None = Field(default=None, gt=0, le=500)
    diario_proyecto_max_api_usd: float | None = Field(default=None, gt=0, le=5000)
    mensual_global_max_api_usd: float | None = Field(default=None, gt=0, le=50000)
    restablecer: bool = False


class EmisionClaveVirtualSolicitud(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    tenant_id: str = Field(min_length=2, max_length=80)
    allowed_models: list[str] = Field(default_factory=list, max_length=50)
    rpm_limit: int = Field(default=60, ge=1, le=10000)
    tpm_limit: int = Field(default=250000, ge=1000, le=50000000)
    max_daily_usd: float = Field(default=15.0, gt=0, le=50000)
    modo_finops: Literal["simulacion_paralela", "aplicacion_activa"] = "simulacion_paralela"
    ttl_dias: float | None = Field(default=90.0, gt=0, le=3650)


class RotacionClaveVirtualSolicitud(BaseModel):
    ventana_gracia_s: float = Field(default=3600.0, ge=0, le=604800)
    ttl_dias: float | None = Field(default=90.0, gt=0, le=3650)


class ResolucionGate(BaseModel):
    decision: Literal["aprobar", "rechazar"]
    comentario: str = Field(default="", max_length=1000)


class SolicitudDrive(BaseModel):
    ruta: str = Field(default="", max_length=180)
    carpeta_id: str = Field(default="", max_length=128)
    convertir_workspace: bool = False


class KaggleStagingDatasetSolicitud(BaseModel):
    dataset_ref: str = Field(min_length=3, max_length=220)
    task_id: str = Field(default="", max_length=80)
    subir_a_gcs: bool = True


class AuditoriaScaOsvSolicitud(BaseModel):
    archivos: list[ArchivoProyecto] = Field(min_length=1, max_length=200)


class AuditoriaArm64AxionSolicitud(BaseModel):
    archivos: list[ArchivoProyecto] = Field(min_length=1, max_length=200)


class SimularHardwareTwinSolicitud(BaseModel):
    archivos: list[ArchivoProyecto] = Field(default_factory=list, max_length=200)
    ejecutar_caos_estandar: bool = True
    machine_type_axion: str = Field(default="c4a-highcpu-2", max_length=48)


class ModalSandboxSolicitud(BaseModel):
    codigo: str = Field(min_length=3, max_length=500000)
    gpu: str = Field(default="T4", max_length=24)
    paquetes_pip: list[str] = Field(default_factory=list, max_length=30)
    timeout_s: int = Field(default=300, ge=10, le=1800)
    task_id: str = Field(default="", max_length=80)


class NeonRamaEfimeraSolicitud(BaseModel):
    task_id: str = Field(min_length=2, max_length=80)
    ttl_horas: int = Field(default=24, ge=1, le=168)
    schema_only: bool = True


class UpstashRedisComandoSolicitud(BaseModel):
    comando: list[str] = Field(min_length=1, max_length=32)
    solo_lectura: bool = False


class UpstashQStashPublicarSolicitud(BaseModel):
    destino_url: str = Field(min_length=10, max_length=512)
    payload: dict | list | str
    delay_segundos: int = Field(default=0, ge=0, le=604800)
    reintentos: int = Field(default=3, ge=0, le=3)


class DeepgramTtsSolicitud(BaseModel):
    texto: str = Field(min_length=1, max_length=2000)
    modelo: str = Field(default="aura-2-selena-es", max_length=48)
    formato: Literal["mp3", "wav"] = "mp3"
    sample_rate: int = Field(default=24000, ge=8000, le=48000)
    task_id: str = Field(default="", max_length=80)
    descargar_binario: bool = False


class LyriaCredencialSolicitud(BaseModel):
    api_key: str = Field(min_length=30, max_length=128)
    cubierto_por_creditos_gcp: bool = True


class LyriaGenerarSolicitud(BaseModel):
    prompt: str = Field(min_length=5, max_length=8000)
    modelo: Literal["lyria-4", "lyria-3.5", "lyria-3-pro-preview", "lyria-3-clip-preview", "lyria-002"] = "lyria-4"
    formato: Literal["mp3", "wav"] = "mp3"
    referencia_instrumental_b64: str = Field(default="", max_length=70_000_000)
    nombre_referencia: str = Field(default="referencia.wav", max_length=120)
    task_id: str = Field(default="", max_length=80)
    incluir_audio_b64: bool = True


class LyriaEditarSolicitud(BaseModel):
    previous_interaction_id: str = Field(min_length=3, max_length=240)
    operacion: Literal[
        "inpaint_seccion",
        "extender_final",
        "anteponer_intro",
        "aislar_stem",
        "quitar_stem",
        "agregar_stem",
        "cambiar_stem",
        "editar_o_traducir_letra",
        "instruccion_libre",
    ] = "instruccion_libre"
    detalle: str = Field(default="", max_length=4000)
    ventana_inicio: str = Field(default="", max_length=16)
    ventana_fin: str = Field(default="", max_length=16)
    seccion: str = Field(default="", max_length=80)
    stem: str = Field(default="", max_length=80)
    idioma_destino: str = Field(default="", max_length=40)
    formato: Literal["mp3", "wav"] = "mp3"
    task_id: str = Field(default="", max_length=80)
    incluir_audio_b64: bool = True


class WolframConsultaSolicitud(BaseModel):
    consulta: str = Field(min_length=1, max_length=1200)
    max_chars: int = Field(default=4000, ge=300, le=6800)
    unidades: Literal["metric", "nonmetric"] = "metric"
    task_id: str = Field(default="", max_length=80)


class WolframVerificacionG2Solicitud(BaseModel):
    expresion: str = Field(min_length=1, max_length=1200)
    valor_propuesto: str = Field(default="", max_length=400)
    task_id: str = Field(default="", max_length=80)


class GroqPromptGuardSolicitud(BaseModel):
    texto: str = Field(min_length=1, max_length=24000)
    modelo: Literal["meta-llama/llama-prompt-guard-2-86m", "meta-llama/llama-prompt-guard-2-22m"] = (
        "meta-llama/llama-prompt-guard-2-86m"
    )
    umbral_bloqueo: float = Field(default=0.85, ge=0.1, le=0.99)
    task_id: str = Field(default="", max_length=80)


class GroqTriajeSolicitud(BaseModel):
    instruccion_sistema: str = Field(default="Clasifica o responde con concisión y exactitud.", max_length=4000)
    entrada_usuario: str = Field(min_length=1, max_length=12000)
    modelo: Literal[
        "openai/gpt-oss-safeguard-20b",
        "openai/gpt-oss-20b",
        "openai/gpt-oss-120b",
        "qwen/qwen3.8-27b",
        "qwen/qwen3.6-27b",
    ] = "openai/gpt-oss-20b"
    max_tokens: int = Field(default=512, ge=32, le=2048)
    forzar_json: bool = False
    task_id: str = Field(default="", max_length=80)


class CerebrasInferenciaSolicitud(BaseModel):
    instruccion_sistema: str = Field(default="Responde con concisión y exactitud.", max_length=4000)
    entrada_usuario: str = Field(min_length=1, max_length=16000)
    modelo: Literal["gpt-oss-120b", "qwen-3.8-27b", "inkling-2-small"] = "qwen-3.8-27b"
    max_tokens: int = Field(default=512, ge=32, le=4096)
    forzar_json: bool = False
    task_id: str = Field(default="", max_length=80)


class AsicDualSubtareaSolicitud(BaseModel):
    instruccion_sistema: str = Field(default="Responde con concisión y exactitud.", max_length=4000)
    entrada_usuario: str = Field(min_length=1, max_length=12000)
    nivel: Literal["120b", "27b", "ligero"] = "27b"
    max_tokens: int = Field(default=512, ge=32, le=2048)
    forzar_json: bool = False
    task_id: str = Field(default="", max_length=80)


class TavilyBusquedaSolicitud(BaseModel):
    consulta: str = Field(min_length=1, max_length=1000)
    search_depth: Literal["basic", "advanced"] = "basic"
    topic: Literal["general", "news", "finance"] = "general"
    max_results: int = Field(default=5, ge=1, le=15)
    include_answer: bool = True
    rerank_cohere: bool = False
    task_id: str = Field(default="", max_length=80)


class TavilyExtraccionSolicitud(BaseModel):
    urls: list[str] = Field(min_length=1, max_length=20)
    extract_depth: Literal["basic", "advanced"] = "basic"
    task_id: str = Field(default="", max_length=80)


class CohereRerankSolicitud(BaseModel):
    consulta: str = Field(min_length=1, max_length=2000)
    documentos: list[str] = Field(min_length=1, max_length=100)
    modelo: Literal[
        "rerank-v5.0-pro",
        "rerank-v5.0-fast",
        "rerank-v4.0-pro",
        "rerank-v4.0-fast",
        "rerank-v3.5",
        "rerank-multilingual-v3.0",
        "rerank-english-v3.0",
    ] = "rerank-v5.0-pro"
    top_n: int | None = Field(default=None, ge=1, le=100)
    task_id: str = Field(default="", max_length=80)


class NvidiaNimInferenciaSolicitud(BaseModel):
    entrada_usuario: str = Field(min_length=1, max_length=16000)
    instruccion_sistema: str = Field(default="Responde con precisión técnica y concisión.", max_length=4000)
    modelo: str = Field(default="nvidia/nemotron-3.5-lightning-30b-a3b", max_length=120)
    max_tokens: int = Field(default=512, ge=32, le=4096)
    permitir_failover: bool = True
    task_id: str = Field(default="", max_length=80)


class NvidiaNimVrpSolicitud(BaseModel):
    matriz_costos: list[list[float]] = Field(min_length=2, max_length=60)
    demandas: list[float] | None = None
    capacidad_vehiculo: float | None = None
    intentar_cuopt_remoto: bool = True
    task_id: str = Field(default="", max_length=80)


class E2bEjecucionSolicitud(BaseModel):
    codigo: str = Field(min_length=1, max_length=40000)
    lenguaje: Literal["python", "node", "bash"] = "python"
    timeout_s: int = Field(default=120, ge=10, le=600)
    task_id: str = Field(default="", max_length=80)


class E2bDesktopCapturaSolicitud(BaseModel):
    comando_gui: str = Field(default="", max_length=4000)
    ancho: int = Field(default=1280, ge=640, le=1920)
    alto: int = Field(default=720, ge=480, le=1080)
    espera_ms: int = Field(default=800, ge=0, le=5000)
    task_id: str = Field(default="", max_length=80)


class CrearEmpresaGemelaSolicitud(BaseModel):
    nombre: str = Field(min_length=3, max_length=120)
    referente_o_giro: str = Field(min_length=5, max_length=400)
    arquetipo: str = Field(default="estudio_personalizado", max_length=60)
    cosechar_literatura_online: bool = False


class IniciarCorridaEmpresaSolicitud(BaseModel):
    empresa_id: str = Field(min_length=3, max_length=80)
    objetivo: str = Field(min_length=5, max_length=65536)
    escala: Literal["agil", "estudio", "corporativo"] = "estudio"
    modo_ceo: bool = False
    sincrono: bool = False


class DecisionSillaCeoSolicitud(BaseModel):
    decision: Literal["aprobar", "rechazar"]
    propuesta_seleccionada: int = Field(default=1, ge=1, le=5)
    directriz_ceo: str = Field(default="", max_length=800)
    sincrono: bool = False


class PromoverMaquetaHubSolicitud(BaseModel):
    propuesta_idx: int = Field(default=1, ge=1, le=5)
    escala_hub: Literal["agil", "estudio", "corporativo"] = "corporativo"
    modo_ceo: bool = False
    notas_adicionales: str = Field(default="", max_length=800)
    sincrono: bool = False


class SiguienteEpisodioSerieSolicitud(BaseModel):
    notas_episodio: str = Field(default="", max_length=800)
    sincrono: bool = False


class CosecharLiteraturaDeptoSolicitud(BaseModel):
    consulta_especialidad: str = Field(default="", max_length=400)
    max_papers: int = Field(default=3, ge=1, le=8)
    max_libros: int = Field(default=2, ge=1, le=6)


class CodeAgentEjecucionSolicitud(BaseModel):
    objetivo: str = Field(min_length=3, max_length=8000)
    insumos: dict = Field(default_factory=dict)
    codigo_python: str = Field(min_length=3, max_length=120000)
    carril_preferido: str = Field(default="auto", max_length=32)
    timeout_s: float = Field(default=25.0, ge=2.0, le=120.0)
    task_id: str = Field(default="", max_length=80)


class GepaEvolucionSolicitud(BaseModel):
    plantilla_clave: str = Field(default="productor", max_length=48)
    trazas_fallo: list[dict] | None = None
    generar_script_kaggle: bool = True


def validar_solicitud(mensaje, preferencia):
    mensaje = (mensaje or "").strip()
    if not 3 <= len(mensaje) <= 12000 or "\0" in mensaje:
        raise HTTPException(400, "Describe la tarea en 3 a 12 000 caracteres.")
    if preferencia and (preferencia not in RUTAS or not RUTAS[preferencia].binario):
        raise HTTPException(400, "El perfil elegido no está disponible.")
    return mensaje


def _ruta_excluida_seguridad(nombre: str) -> bool:
    partes = nombre.split("/")
    base_low = partes[-1].lower()
    return (
        any(p in (".git", ".venv", "node_modules", "__pycache__") for p in partes)
        or base_low in (".env", ".neon", "id_rsa", "id_ed25519")
        or base_low.startswith(".env.")
        or base_low.endswith((".pem", ".key", ".dpapi"))
    )


def archivos_proyecto(items):
    archivos = {}
    total = 0
    for item in items:
        nombre, contenido = item.ruta, item.contenido
        try:
            ruta_valida(nombre)
        except Fallo as exc:
            raise HTTPException(400, str(exc)) from exc
        if _ruta_excluida_seguridad(nombre):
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


def detectar(mensaje, rutas_adjuntas: list[str] | None = None):
    texto = "".join(c for c in unicodedata.normalize("NFD", mensaje.lower().strip()) if not unicodedata.combining(c))
    if re.search(r"\b(?:no|sin)\s+(?:(?:lo|la|quiero|que|llegar|a|debes|vayas)\s+)*(?:ejecut|corr)", texto):
        return "texto"
    rutas_low = [r.casefold() for r in (rutas_adjuntas or [])]
    if estrategias._es_multimedia_h3(mensaje, rutas_low):
        return "multimedia"
    if estrategias._es_imagen(mensaje, rutas_low):
        return "imagen"
    if not rutas_adjuntas and re.search(r"\b(?:ejecuta|ejecutalo|ejecutame|corre)\b", texto) and re.search(
        r"\b(?:python|script|programa|codigo)\b", texto
    ):
        return "ejecutar"
    return "texto"


def _resumen_cloud_y_telemetria() -> dict:
    gcp_disp = gcp_ejecucion.disponible()
    perfiles_activos = [r for r in RUTAS.values() if r.binario and r.prioridad]
    familias = sorted({r.familia for r in perfiles_activos})
    drive_oauth = False
    try:
        if os.name == "nt" and os.getenv("LOCALAPPDATA"):
            drive_oauth = (Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "gcp-drive-oauth.dpapi").is_file()
    except OSError:
        drive_oauth = False
    return {
        "db_backend": backend_activo(),
        "gcp": gcp_disp,
        "colab_mcp": gcp_ejecucion.colab_configurado(),
        "drive_30tb": {
            "disponible": bool(drive_oauth or os.getenv("OR27_DRIVE_FOLDER_ID") or gcp_disp.get("disponible")),
            "oauth_vinculado": drive_oauth,
            "carpeta_configurada": bool(os.getenv("OR27_DRIVE_FOLDER_ID")),
        },
        "perfiles_activos": len(perfiles_activos),
        "familias_activas": familias,
        "ultra_20x_activo": any(r.cli == "agy" for r in perfiles_activos),
        "presupuesto_gcp": "Protección activa (1,800 MXN créditos / 20 MXN tarjeta neta)",
    }


@app.get("/api/sesion")
def sesion():
    return {"csrf_token": token_csrf_actual(), "telemetria": _resumen_cloud_y_telemetria()}


@app.get("/api/salud")
def salud():
    return {
        **observabilidad.panel_salud(),
        "estrategias": estrategias.REGISTRO.listar(),
    }


@app.get("/api/tareas/{tid}/otel")
def traza_otel(tid: str):
    tarea(tid)
    return observabilidad.exportar_otlp_json(tid)


@app.post("/api/tareas/{tid}/otel/exportar-gcp")
def exportar_otel_gcp(tid: str):
    tarea(tid)
    return observabilidad.exportar_a_cloud_trace_y_monitoring(tid)


@app.get("/api/tareas/{tid}/integridad-auditoria")
def integridad_auditoria(tid: str):
    tarea(tid)
    return cumplimiento.verificar_integridad_event_log(tid)


@app.post("/api/tareas/{tid}/auditoria-profunda")
def ejecutar_g2_plus_tarea(tid: str):
    t = tarea(tid)
    archivos_act = turnos.proyecto_actual(t)
    rep_sec = verificacion_seguridad_codigo.escanear_seguridad_entregables(archivos_act)
    rep_quad = auditoria_cloud_codigo.ejecutar_auditoria_cuadruple(archivos_act)
    t["flujo"]["g2_sec"] = rep_sec
    t["flujo"]["g2_plus_quadruple"] = rep_quad
    db.actualizar(t)
    return {"task_id": tid, "g2_sec": rep_sec, "g2_plus_quadruple": rep_quad}


@app.post("/api/tareas/{tid}/verificar-ui")
def verificar_g2_ui_tarea(tid: str):
    t = tarea(tid)
    es_3d = t.get("flujo", {}).get("estrategia") == "web_3d_interactiva"
    url_local = gcp_preview.url_preview_local(tid, "")
    ruta_png = db.TASKS / tid / "pruebas" / "g2_ui_preview.png"
    rep_ui = verificacion_ui_preview.verificar_preview_ui(
        url_local,
        exigir_webgl_3d=es_3d,
        usar_navegador_headless=True,
        guardar_captura_en=ruta_png,
    )
    t["flujo"]["g2_ui"] = rep_ui
    db.actualizar(t)
    return rep_ui


@app.get("/api/code-agent/estado")
def obtener_estado_code_agent():
    return code_agent.estado_code_agent()


@app.post("/api/code-agent/ejecutar")
def ejecutar_code_agent_endpoint(req: Request, body: CodeAgentEjecucionSolicitud):
    exigir_csrf_o_vk = _es_contexto_navegador(req)
    if exigir_csrf_o_vk and not _token_valido(req.headers.get(CSRF_HEADER)):
        raise HTTPException(403, "Token anti-CSRF inválido o ausente.")
    try:
        return code_agent.ejecutar_turno_code_agent(
            objetivo=body.objetivo,
            insumos=body.insumos,
            codigo_python=body.codigo_python,
            carril_preferido=body.carril_preferido,
            timeout_s=body.timeout_s,
            task_id=body.task_id,
        )
    except code_agent.ErrorSeguridadCodeAgent as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/finops/conciliacion")
def finops_conciliar(dias: int = 30):
    return finops_conciliacion.conciliar_costos(dias=max(1, min(365, int(dias))))


@app.get("/api/finops/resumen")
def finops_resumen(tenant_id: str = "", limite_tareas: int = 25):
    return finops.resumen_tablero_finops(tenant_id=tenant_id, limite_tareas=max(1, min(200, int(limite_tareas))))


@app.post("/api/finops/modo")
def finops_actualizar_modo(request: Request, body: PoliticaFinOpsSolicitud):
    _exigir_admin_local(request)
    if body.restablecer:
        return finops.restablecer_politica_finops()
    return finops.configurar_politica_finops(
        modo_finops=body.modo_finops,
        tarea_max_api_usd=body.tarea_max_api_usd,
        diario_proyecto_max_api_usd=body.diario_proyecto_max_api_usd,
        mensual_global_max_api_usd=body.mensual_global_max_api_usd,
    )


@app.get("/api/finops/showback")
def finops_showback(formato: Literal["json", "csv"] = "json", dias: int = 30, tenant_id: str = ""):
    salida = finops.generar_showback_focus(
        dias=max(1, min(365, int(dias))),
        tenant_id=tenant_id,
        formato=formato,
    )
    if formato == "csv":
        return Response(
            content=str(salida),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="or27-finops-showback-focus.csv"'},
        )
    return salida


def _resolver_contexto_clave_virtual(request: Request, *, preferencia_modelo: str = "") -> dict | None:
    pre = getattr(request.state, "virtual_key", None)
    if pre is not None:
        if preferencia_modelo and not gobierno_claves.modelo_permitido_por_lista(preferencia_modelo, pre.get("allowed_models") or ()):
            raise HTTPException(
                403,
                f"El modelo {preferencia_modelo!r} no está autorizado por la lista blanca allowed_models de esta Virtual API Key.",
            )
        return pre
    raw_vk = gobierno_claves.extraer_clave_virtual_headers(request.headers)
    if not raw_vk:
        return None
    origen = request.client.host if request.client else "api"
    try:
        return gobierno_claves.autenticar_clave_virtual(
            raw_vk,
            modelo_solicitado=preferencia_modelo,
            recurso=request.url.path,
            origen=origen,
        )
    except gobierno_claves.ErrorGobiernoClave as exc:
        raise HTTPException(exc.codigo_http, str(exc)) from exc


def _aplicar_cuota_rpm_tpm(vk: dict | None, mensaje: str) -> dict:
    tok_est = finops.estimar_tokens_texto((mensaje or "")[:12000]) + 512
    if vk:
        scope = f"vk:{vk['id']}"
        rpm_lim = int(vk["rpm_limit"])
        tpm_lim = int(vk["tpm_limit"])
    else:
        scope = "tenant:personal"
        rpm_lim = int(os.getenv("OR27_LOCAL_RPM_LIMIT") or "240")
        tpm_lim = int(os.getenv("OR27_LOCAL_TPM_LIMIT") or "5000000")
    ver = resiliencia.LIMITADOR_CUOTAS.verificar_y_consumir(
        scope,
        rpm_limit=rpm_lim,
        tpm_limit=tpm_lim,
        tokens_estimados=tok_est,
    )
    if not ver["permitido"]:
        raise HTTPException(status_code=429, detail=ver["motivo"], headers=ver["headers"])
    return ver


def _vincular_clave_virtual_a_tarea(
    tid: str,
    vk: dict | None,
    *,
    modo_finops: str = "",
    presupuesto_max_usd: float | None = None,
    perfil_mcp: str = "P0",
    auditoria_profunda: bool = False,
) -> None:
    if not vk and not modo_finops and presupuesto_max_usd is None and perfil_mcp == "P0" and not auditoria_profunda:
        return
    t_creada = db.obtener(tid)
    if perfil_mcp and perfil_mcp in perfiles_mcp.PERFILES_MCP_VALIDOS:
        t_creada["flujo"]["perfil_mcp"] = perfil_mcp
    if auditoria_profunda:
        t_creada["flujo"]["auditoria_profunda"] = True
    if vk:
        t_creada["flujo"]["tenant_id"] = vk["tenant_id"]
        t_creada["flujo"]["virtual_key_id"] = vk["id"]
        t_creada["flujo"]["virtual_key_prefix"] = vk["key_prefix"]
        if vk["allowed_models"]:
            t_creada["flujo"]["allowed_models"] = list(vk["allowed_models"])
        t_creada["flujo"]["modo_finops"] = modo_finops or vk["modo_finops"]
        t_creada["flujo"].setdefault("presupuesto", {})["diario_proyecto_max_api_usd"] = float(vk["max_daily_usd"])
    elif modo_finops:
        t_creada["flujo"]["modo_finops"] = modo_finops
    if presupuesto_max_usd is not None:
        t_creada["flujo"].setdefault("presupuesto", {})["tarea_max_api_usd"] = float(presupuesto_max_usd)
    db.actualizar(t_creada)


@app.get("/api/gobierno/claves")
def gobierno_listar_claves(request: Request, tenant_id: str = ""):
    _exigir_admin_local(request)
    return {"claves": gobierno_claves.listar_claves_virtuales(tenant_id=tenant_id)}


@app.post("/api/gobierno/claves")
def gobierno_emitir_clave(request: Request, body: EmisionClaveVirtualSolicitud):
    _exigir_admin_local(request)
    try:
        return gobierno_claves.emitir_clave_virtual(
            nombre=body.nombre,
            tenant_id=body.tenant_id,
            allowed_models=body.allowed_models,
            rpm_limit=body.rpm_limit,
            tpm_limit=body.tpm_limit,
            max_daily_usd=body.max_daily_usd,
            modo_finops=body.modo_finops,
            ttl_dias=body.ttl_dias,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/gobierno/claves/{key_id}/rotar")
def gobierno_rotar_clave(request: Request, key_id: str, body: RotacionClaveVirtualSolicitud):
    _exigir_admin_local(request)
    try:
        return gobierno_claves.rotar_clave_virtual(
            key_id,
            ventana_gracia_s=body.ventana_gracia_s,
            ttl_dias=body.ttl_dias,
        )
    except KeyError as exc:
        raise HTTPException(404, "Virtual API Key no encontrada.") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.delete("/api/gobierno/claves/{key_id}")
def gobierno_revocar_clave(request: Request, key_id: str):
    _exigir_admin_local(request)
    try:
        return gobierno_claves.revocar_clave_virtual(key_id)
    except KeyError as exc:
        raise HTTPException(404, "Virtual API Key no encontrada.") from exc


@app.get("/api/gobierno/gcp-api-keys")
def gobierno_auditar_gcp_keys(request: Request):
    _exigir_admin_local(request)
    return gobierno_claves.auditar_gcp_api_keys()


@app.get("/api/gobierno/auditoria")
def gobierno_auditoria_forense(
    request: Request,
    tenant_id: str = "",
    outcome: Literal["", "allow", "deny"] = "",
    limite: int = 50,
    cloud_logs: bool = False,
):
    _exigir_admin_local(request)
    return gobierno_claves.auditoria_forense_credenciales(
        tenant_id=tenant_id,
        outcome=outcome,
        limite=max(1, min(200, int(limite))),
        incluir_cloud_audit_logs=bool(cloud_logs),
    )


@app.get("/api/kaggle/estado")
def kaggle_estado_endpoint():
    return kaggle_integracion.estado_kaggle()


@app.get("/api/modal/estado")
def modal_estado_endpoint():
    return modal_integracion.estado_modal()


@app.get("/api/neon/estado")
def neon_estado_endpoint(remoto: bool = False):
    return neon_integracion.estado_neon(consultar_remoto=bool(remoto))


@app.post("/api/neon/ramas")
def neon_crear_rama_endpoint(body: NeonRamaEfimeraSolicitud):
    if compuertas.evaluar_g0(body.task_id)["contiene_sensibles"]:
        raise HTTPException(400, "Identificador bloqueado por G0 (contiene PII o secreto).")
    try:
        creada = neon_integracion.aprovisionar_rama_efimera_app(
            body.task_id,
            ttl_horas=body.ttl_horas,
            schema_only=body.schema_only,
        )
        # Jamás devolver connection_uri_interna con contraseña por HTTP
        return {k: v for k, v in creada.items() if k != "connection_uri_interna"}
    except neon_integracion.ErrorSeguridadNeon as exc:
        raise HTTPException(403, str(exc)) from exc
    except neon_integracion.ErrorNeonOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.delete("/api/neon/ramas/{branch_id}")
def neon_eliminar_rama_endpoint(branch_id: str):
    try:
        return neon_integracion.eliminar_rama_efimera_app(branch_id)
    except neon_integracion.ErrorSeguridadNeon as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except neon_integracion.ErrorNeonOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/api/upstash/estado")
def upstash_estado_endpoint():
    return upstash_integracion.estado_upstash()


@app.post("/api/upstash/redis/comando")
def upstash_redis_comando_endpoint(body: UpstashRedisComandoSolicitud):
    muestra = " ".join(body.comando)[:4000]
    if len(muestra) >= 3 and compuertas.evaluar_g0(muestra)["contiene_sensibles"]:
        raise HTTPException(400, "Comando bloqueado por G0 (contiene PII o secreto).")
    try:
        return upstash_integracion.ejecutar_comando_redis(body.comando, solo_lectura=body.solo_lectura)
    except upstash_integracion.ErrorSeguridadUpstash as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except upstash_integracion.ErrorUpstashOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/upstash/qstash/publicar")
def upstash_qstash_publicar_endpoint(body: UpstashQStashPublicarSolicitud):
    try:
        return upstash_integracion.publicar_mensaje_qstash(
            body.destino_url,
            body.payload,
            delay_segundos=body.delay_segundos,
            reintentos=body.reintentos,
        )
    except upstash_integracion.ErrorSeguridadUpstash as exc:
        raise HTTPException(403, str(exc)) from exc
    except upstash_integracion.ErrorUpstashOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/api/deepgram/estado")
def deepgram_estado_endpoint(remoto: bool = False):
    return deepgram_integracion.estado_deepgram(consultar_remoto=bool(remoto))


@app.post("/api/deepgram/transcribir")
def deepgram_transcribir_endpoint(
    archivo: UploadFile = File(...),
    idioma: str = Form(""),
    diarizar: bool = Form(True),
    task_id: str = Form(""),
):
    ext = Path(archivo.filename or "").suffix.lower()
    if ext not in audio.EXTENSIONES:
        raise HTTPException(415, "Formato no admitido. Usa MP3, WAV, FLAC, M4A, AAC, OGG, Opus o WebM.")
    datos = _leer_upload_streaming(archivo, deepgram_integracion.MAX_BYTES_DEEPGRAM)
    if not datos:
        raise HTTPException(400, "El archivo de audio está vacío.")
    mime = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".flac": "audio/flac", ".ogg": "audio/ogg", ".opus": "audio/ogg", ".aac": "audio/aac", ".m4a": "audio/mp4", ".webm": "audio/webm"}.get(ext, "audio/wav")
    try:
        import tempfile

        with tempfile.TemporaryDirectory(prefix="or27-dg-http-") as tmp_dir:
            ruta_tmp = Path(tmp_dir) / f"entrada{ext}"
            ruta_tmp.write_bytes(datos)
            return deepgram_integracion.transcribir_audio_nova3(
                ruta_tmp,
                mime_type=mime,
                idioma=idioma,
                diarizar=bool(diarizar),
                task_id=task_id,
                carpeta_trabajo=Path(tmp_dir),
            )
    except (deepgram_integracion.ErrorSeguridadDeepgram, deepgram_integracion.ErrorCuotaDeepgramPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except deepgram_integracion.ErrorDeepgramOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/deepgram/tts")
def deepgram_tts_endpoint(body: DeepgramTtsSolicitud):
    try:
        res = deepgram_integracion.sintetizar_voz_aura(
            body.texto,
            modelo=body.modelo,
            formato=body.formato,
            sample_rate=body.sample_rate,
            task_id=body.task_id,
        )
    except (deepgram_integracion.ErrorSeguridadDeepgram, deepgram_integracion.ErrorCuotaDeepgramPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except deepgram_integracion.ErrorDeepgramOR27 as exc:
        raise HTTPException(502, str(exc)) from exc

    raw = res.pop("audio_bytes")
    if body.descargar_binario:
        return Response(
            content=raw,
            media_type=res["mime_type"],
            headers={"X-OR27-Audio-SHA256": res["sha256"]},
        )
    import base64

    return {**res, "audio_base64": base64.b64encode(raw).decode("ascii")}


@app.get("/api/wolfram/estado")
def wolfram_estado_endpoint():
    return wolfram_integracion.estado_wolfram()


@app.post("/api/wolfram/consultar")
def wolfram_consultar_endpoint(body: WolframConsultaSolicitud):
    try:
        return wolfram_integracion.consultar_oraculo_wolfram(
            body.consulta,
            max_chars=body.max_chars,
            unidades=body.unidades,
            task_id=body.task_id,
        )
    except (wolfram_integracion.ErrorSeguridadWolfram, wolfram_integracion.ErrorCuotaWolframPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except wolfram_integracion.ErrorWolframOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/wolfram/verificar")
def wolfram_verificar_g2_endpoint(body: WolframVerificacionG2Solicitud):
    try:
        return wolfram_integracion.verificar_afirmacion_matematica_g2(
            body.expresion,
            body.valor_propuesto,
            task_id=body.task_id,
        )
    except (wolfram_integracion.ErrorSeguridadWolfram, wolfram_integracion.ErrorCuotaWolframPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except wolfram_integracion.ErrorWolframOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/api/groq/estado")
def groq_estado_endpoint():
    return groq_integracion.estado_groq()


@app.post("/api/groq/prompt-guard")
def groq_prompt_guard_endpoint(body: GroqPromptGuardSolicitud):
    try:
        return groq_integracion.clasificar_inyeccion_prompt_guard2(
            body.texto,
            modelo=body.modelo,
            umbral_bloqueo=body.umbral_bloqueo,
            task_id=body.task_id,
        )
    except (groq_integracion.ErrorSeguridadGroq, groq_integracion.ErrorCuotaGroqPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except groq_integracion.ErrorGroqOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/groq/transcribir")
def groq_whisper_transcribir_endpoint(
    archivo: UploadFile = File(...),
    idioma: str = Form(""),
    modelo: str = Form("whisper-large-v3-turbo"),
    task_id: str = Form(""),
):
    ext = Path(archivo.filename or "").suffix.lower()
    if ext not in audio.EXTENSIONES:
        raise HTTPException(415, "Formato no admitido. Usa MP3, WAV, FLAC, M4A, OGG, Opus o WebM.")
    datos = _leer_upload_streaming(archivo, groq_integracion.MAX_BYTES_WHISPER_GROQ)
    if not datos:
        raise HTTPException(400, "El archivo de audio está vacío.")
    try:
        return groq_integracion.transcribir_audio_whisper_groq(
            datos,
            nombre_archivo=archivo.filename or f"audio{ext}",
            modelo=modelo,
            idioma=idioma,
            task_id=task_id,
        )
    except (groq_integracion.ErrorSeguridadGroq, groq_integracion.ErrorCuotaGroqPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except groq_integracion.ErrorGroqOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/groq/triaje")
def groq_triaje_endpoint(body: GroqTriajeSolicitud):
    try:
        return groq_integracion.ejecutar_triaje_rapido_lpu(
            body.instruccion_sistema,
            body.entrada_usuario,
            modelo=body.modelo,
            max_tokens=body.max_tokens,
            forzar_json=body.forzar_json,
            task_id=body.task_id,
        )
    except (groq_integracion.ErrorSeguridadGroq, groq_integracion.ErrorCuotaGroqPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except groq_integracion.ErrorGroqOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/api/cerebras/estado")
def cerebras_estado_endpoint():
    return cerebras_integracion.estado_cerebras()


@app.post("/api/cerebras/inferencia")
def cerebras_inferencia_endpoint(body: CerebrasInferenciaSolicitud):
    try:
        return cerebras_integracion.ejecutar_inferencia_cerebras_cs3(
            body.instruccion_sistema,
            body.entrada_usuario,
            modelo=body.modelo,
            max_tokens=body.max_tokens,
            forzar_json=body.forzar_json,
            task_id=body.task_id,
        )
    except (cerebras_integracion.ErrorSeguridadCerebras, cerebras_integracion.ErrorCuotaCerebrasPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except cerebras_integracion.ErrorCerebrasOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/cerebras/asic-dual")
def cerebras_asic_dual_endpoint(body: AsicDualSubtareaSolicitud):
    try:
        return cerebras_integracion.ejecutar_subtarea_asic_dual(
            body.instruccion_sistema,
            body.entrada_usuario,
            nivel=body.nivel,
            max_tokens=body.max_tokens,
            forzar_json=body.forzar_json,
            task_id=body.task_id,
        )
    except (
        cerebras_integracion.ErrorSeguridadCerebras,
        cerebras_integracion.ErrorCuotaCerebrasPreventiva,
        groq_integracion.ErrorSeguridadGroq,
        groq_integracion.ErrorCuotaGroqPreventiva,
    ) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except (cerebras_integracion.ErrorCerebrasOR27, groq_integracion.ErrorGroqOR27) as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/api/tavily/estado")
def tavily_estado_endpoint():
    return tavily_integracion.estado_tavily()


@app.post("/api/tavily/buscar")
def tavily_buscar_endpoint(body: TavilyBusquedaSolicitud):
    try:
        return tavily_integracion.buscar_web_tavily(
            body.consulta,
            search_depth=body.search_depth,
            topic=body.topic,
            max_results=body.max_results,
            include_answer=body.include_answer,
            rerank_cohere=body.rerank_cohere,
            task_id=body.task_id,
        )
    except (tavily_integracion.ErrorSeguridadTavily, tavily_integracion.ErrorCuotaTavilyPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except tavily_integracion.ErrorTavilyOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/tavily/extraer")
def tavily_extraer_endpoint(body: TavilyExtraccionSolicitud):
    try:
        return tavily_integracion.extraer_urls_tavily(
            body.urls,
            extract_depth=body.extract_depth,
            task_id=body.task_id,
        )
    except (tavily_integracion.ErrorSeguridadTavily, tavily_integracion.ErrorCuotaTavilyPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except tavily_integracion.ErrorTavilyOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/api/cohere/estado")
def cohere_estado_endpoint():
    return cohere_integracion.estado_cohere()


@app.post("/api/cohere/rerank")
def cohere_rerank_endpoint(body: CohereRerankSolicitud):
    try:
        return cohere_integracion.reordenar_documentos_cohere(
            body.consulta,
            body.documentos,
            modelo=body.modelo,
            top_n=body.top_n,
            task_id=body.task_id,
        )
    except (cohere_integracion.ErrorSeguridadCohere, cohere_integracion.ErrorCuotaCoherePreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except cohere_integracion.ErrorCohereOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/modal/ejecutar")
def modal_ejecutar_sandbox_endpoint(body: ModalSandboxSolicitud):
    try:
        return modal_integracion.ejecutar_sandbox_modal(
            body.codigo,
            gpu=body.gpu,
            paquetes_pip=body.paquetes_pip,
            timeout_s=body.timeout_s,
            task_id=body.task_id,
        )
    except (modal_integracion.ErrorSeguridadModal, modal_integracion.ErrorCuotaModalPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except modal_integracion.ErrorModalOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/kaggle/datasets/staging")
def kaggle_staging_dataset_endpoint(body: KaggleStagingDatasetSolicitud):
    if compuertas.evaluar_g0(body.dataset_ref)["contiene_sensibles"] or seguridad_llm.redactar_pii_y_secretos_l1(body.dataset_ref)["total_redacciones"] > 0:
        raise HTTPException(400, "Referencia bloqueada por compuerta G0 / DLP L1 (PII o secreto detectado).")
    try:
        return kaggle_integracion.ingestar_dataset_a_gcs_staging(
            body.dataset_ref,
            task_id=body.task_id,
            subir_a_gcs=body.subir_a_gcs,
        )
    except kaggle_integracion.ErrorSeguridadKaggle as exc:
        raise HTTPException(403, str(exc)) from exc
    except kaggle_integracion.ErrorKaggleOR27 as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/seguridad/sca")
def seguridad_sca_osv_endpoint(body: AuditoriaScaOsvSolicitud):
    archivos_raw = [{"ruta": a.ruta, "contenido": a.contenido} for a in body.archivos]
    try:
        return osv_sca.auditar_dependencias_osv(archivos_raw, permitir_degradacion_offline=False)
    except osv_sca.ErrorSeguridadOSV as exc:
        raise HTTPException(403, str(exc)) from exc
    except osv_sca.ErrorOSV as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/api/finanzas/estado")
def finanzas_publicas_estado_endpoint():
    return finanzas_publicas.estado_proveedores_cero_cuenta()


@app.get("/api/finanzas/sec/{ticker_o_cik}")
def finanzas_sec_estados_endpoint(ticker_o_cik: str, periodos: int = 8):
    try:
        return finanzas_publicas.obtener_estados_financieros_sec(
            ticker_o_cik,
            periodos=max(1, min(40, int(periodos))),
        )
    except finanzas_publicas.ErrorSeguridadFinanzasPublicas as exc:
        raise HTTPException(403, str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except finanzas_publicas.ErrorFinanzasPublicas as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/api/finanzas/sec/{ticker_o_cik}/reportes")
def finanzas_sec_reportes_endpoint(ticker_o_cik: str, limite: int = 10):
    try:
        return finanzas_publicas.obtener_reportes_recientes_sec(
            ticker_o_cik,
            limite=max(1, min(50, int(limite))),
        )
    except finanzas_publicas.ErrorSeguridadFinanzasPublicas as exc:
        raise HTTPException(403, str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except finanzas_publicas.ErrorFinanzasPublicas as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/api/finanzas/macro")
def finanzas_macro_banco_mundial_endpoint(pais: str = "MEX", indicador: str = "gdp_usd", anios: int = 10):
    try:
        return finanzas_publicas.obtener_indicador_banco_mundial(
            pais=pais,
            indicador=indicador,
            anios=max(1, min(60, int(anios))),
        )
    except finanzas_publicas.ErrorSeguridadFinanzasPublicas as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except finanzas_publicas.ErrorFinanzasPublicas as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/api/finanzas/tesoro")
def finanzas_tesoro_eeuu_endpoint(limite: int = 12):
    try:
        return finanzas_publicas.obtener_tasas_tesoro_eeuu(limite=max(1, min(100, int(limite))))
    except finanzas_publicas.ErrorSeguridadFinanzasPublicas as exc:
        raise HTTPException(403, str(exc)) from exc
    except finanzas_publicas.ErrorFinanzasPublicas as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/api/finanzas/fx")
def finanzas_fx_bce_endpoint(base: str = "USD", simbolos: str = "MXN,EUR,GBP,JPY,BRL", fecha: str = ""):
    lista_sim = [s.strip() for s in (simbolos or "").split(",") if s.strip()]
    try:
        return finanzas_publicas.obtener_tipo_cambio_bce(base=base, simbolos=lista_sim, fecha=fecha)
    except finanzas_publicas.ErrorSeguridadFinanzasPublicas as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except finanzas_publicas.ErrorFinanzasPublicas as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/api/fred/estado")
def fred_estado_endpoint():
    return fred_integracion.estado_fred()


@app.get("/api/fred/serie/{series_id}")
def fred_serie_endpoint(
    series_id: str,
    limite: int = 24,
    unidades: str = "lin",
    frecuencia: str = "",
    fecha_inicio: str = "",
    fecha_fin: str = "",
):
    try:
        return fred_integracion.obtener_serie_fred(
            series_id,
            limite=max(1, min(500, int(limite))),
            unidades=unidades,
            frecuencia=frecuencia,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
        )
    except (fred_integracion.ErrorSeguridadFred, fred_integracion.ErrorCuotaFredPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except fred_integracion.ErrorFredOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/api/fred/buscar")
def fred_buscar_endpoint(q: str, limite: int = 10):
    try:
        return fred_integracion.buscar_series_fred(q, limite=max(1, min(50, int(limite))))
    except (fred_integracion.ErrorSeguridadFred, fred_integracion.ErrorCuotaFredPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except fred_integracion.ErrorFredOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/api/tiingo/estado")
def tiingo_estado_endpoint():
    return tiingo_integracion.estado_tiingo()


@app.get("/api/lyria/estado")
def lyria_estado_endpoint():
    return lyria_integracion.estado_lyria()


@app.get("/api/physical-ai/estado")
def physical_ai_estado_endpoint():
    return axion_physical_ai.estado_physical_ai_or27()


@app.get("/api/physical-ai/playbook-gcp-axion")
def physical_ai_playbook_axion_endpoint():
    return axion_physical_ai.playbook_arquitectura_gcp_axion()


@app.post("/api/physical-ai/auditar-arm64")
def physical_ai_auditar_arm64_endpoint(body: AuditoriaArm64AxionSolicitud):
    archivos = [{"ruta": a.ruta, "contenido": a.contenido} for a in body.archivos]
    return axion_physical_ai.auditar_portabilidad_arm64_axion(archivos)


@app.post("/api/physical-ai/simular-twin")
def physical_ai_simular_twin_endpoint(body: SimularHardwareTwinSolicitud):
    try:
        axion_physical_ai.validar_maquina_axion_permitida(body.machine_type_axion)
    except axion_physical_ai.ErrorPoliticaAxionFinOps as exc:
        raise HTTPException(403, str(exc)) from exc
    archivos = [{"ruta": a.ruta, "contenido": a.contenido} for a in body.archivos]
    return axion_physical_ai.ejecutar_verificacion_g2_hardware_twin(
        archivos,
        ejecutar_caos_estandar=body.ejecutar_caos_estandar,
    )


@app.post("/api/lyria/credencial")
def lyria_guardar_credencial_endpoint(request: Request, body: LyriaCredencialSolicitud):
    _exigir_admin_local(request)
    try:
        return lyria_integracion.guardar_credencial_gemini_api_dpapi(
            body.api_key,
            cubierto_por_creditos_gcp=body.cubierto_por_creditos_gcp,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/lyria/generar")
def lyria_generar_endpoint(body: LyriaGenerarSolicitud):
    import base64 as _b64

    ref_bytes = None
    if body.referencia_instrumental_b64.strip():
        try:
            ref_bytes = _b64.b64decode(body.referencia_instrumental_b64.strip())
        except Exception as exc:
            raise HTTPException(400, "referencia_instrumental_b64 no es base64 válido.") from exc
    try:
        res = lyria_integracion.generar_musica_lyria(
            body.prompt,
            modelo=body.modelo,
            formato_salida=body.formato,
            referencia_instrumental_bytes=ref_bytes,
            nombre_referencia_instrumental=body.nombre_referencia,
            task_id=body.task_id,
        )
        salida = {k: v for k, v in res.items() if k != "audio_bytes"}
        if body.incluir_audio_b64:
            salida["audio_b64"] = _b64.b64encode(res["audio_bytes"]).decode("ascii")
        return salida
    except (lyria_integracion.ErrorSeguridadLyria, lyria_integracion.ErrorCuotaLyriaPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except (ValueError, lyria_integracion.ErrorBloqueoSeguridadLyria) as exc:
        raise HTTPException(400, str(exc)) from exc
    except lyria_integracion.ErrorLyriaOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/lyria/editar")
def lyria_editar_endpoint(body: LyriaEditarSolicitud):
    import base64 as _b64

    try:
        res = lyria_integracion.editar_cancion_lyria(
            previous_interaction_id=body.previous_interaction_id,
            operacion=body.operacion,
            detalle=body.detalle,
            ventana_inicio=body.ventana_inicio,
            ventana_fin=body.ventana_fin,
            seccion=body.seccion,
            stem=body.stem,
            idioma_destino=body.idioma_destino,
            formato_salida=body.formato,
            task_id=body.task_id,
        )
        salida = {k: v for k, v in res.items() if k != "audio_bytes"}
        if body.incluir_audio_b64:
            salida["audio_b64"] = _b64.b64encode(res["audio_bytes"]).decode("ascii")
        return salida
    except (lyria_integracion.ErrorSeguridadLyria, lyria_integracion.ErrorCuotaLyriaPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except (ValueError, lyria_integracion.ErrorBloqueoSeguridadLyria) as exc:
        raise HTTPException(400, str(exc)) from exc
    except lyria_integracion.ErrorLyriaOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/api/tiingo/precios/{ticker}")
def tiingo_precios_endpoint(
    ticker: str,
    fecha_inicio: str = "",
    fecha_fin: str = "",
    frecuencia: str = "daily",
    limite: int = 30,
):
    try:
        return tiingo_integracion.obtener_precios_diarios_tiingo(
            ticker,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            frecuencia=frecuencia,
            limite=max(1, min(365, int(limite))),
        )
    except (tiingo_integracion.ErrorSeguridadTiingo, tiingo_integracion.ErrorCuotaTiingoPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except tiingo_integracion.ErrorTiingoOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/api/tiingo/cotizacion/{tickers}")
def tiingo_cotizacion_iex_endpoint(tickers: str):
    try:
        return tiingo_integracion.obtener_cotizacion_iex_tiingo(tickers)
    except (tiingo_integracion.ErrorSeguridadTiingo, tiingo_integracion.ErrorCuotaTiingoPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except tiingo_integracion.ErrorTiingoOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/api/tiingo/cripto/{par_cripto}")
def tiingo_cripto_endpoint(par_cripto: str, frecuencia: str = "1day", limite: int = 30):
    try:
        return tiingo_integracion.obtener_precios_cripto_tiingo(
            par_cripto,
            frecuencia=frecuencia,
            limite=max(1, min(120, int(limite))),
        )
    except (tiingo_integracion.ErrorSeguridadTiingo, tiingo_integracion.ErrorCuotaTiingoPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except tiingo_integracion.ErrorTiingoOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/api/nvidia-nim/estado")
def nvidia_nim_estado_endpoint():
    return nvidia_nim_integracion.estado_nvidia_nim()


@app.post("/api/nvidia-nim/inferencia")
def nvidia_nim_inferencia_endpoint(body: NvidiaNimInferenciaSolicitud):
    try:
        return nvidia_nim_integracion.ejecutar_nim_especializado(
            body.entrada_usuario,
            instruccion_sistema=body.instruccion_sistema,
            modelo=body.modelo,
            max_tokens=body.max_tokens,
            permitir_failover=body.permitir_failover,
            task_id=body.task_id,
        )
    except (nvidia_nim_integracion.ErrorSeguridadNvidiaNim, nvidia_nim_integracion.ErrorCuotaNvidiaNimPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except nvidia_nim_integracion.ErrorNvidiaNimOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/nvidia-nim/optimizar-rutas")
def nvidia_nim_vrp_endpoint(body: NvidiaNimVrpSolicitud):
    try:
        return nvidia_nim_integracion.resolver_ruteo_vrp_nim(
            body.matriz_costos,
            demandas=body.demandas,
            capacidad_vehiculo=body.capacidad_vehiculo,
            intentar_cuopt_remoto=body.intentar_cuopt_remoto,
            task_id=body.task_id,
        )
    except (nvidia_nim_integracion.ErrorSeguridadNvidiaNim, nvidia_nim_integracion.ErrorCuotaNvidiaNimPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except nvidia_nim_integracion.ErrorNvidiaNimOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/api/e2b/estado")
def e2b_estado_endpoint():
    return e2b_integracion.estado_e2b()


@app.post("/api/e2b/ejecutar")
def e2b_ejecutar_sandbox_endpoint(body: E2bEjecucionSolicitud):
    try:
        return e2b_integracion.ejecutar_sandbox_e2b(
            body.codigo,
            lenguaje=body.lenguaje,
            permitir_red=False,
            timeout_s=body.timeout_s,
            task_id=body.task_id,
        )
    except (e2b_integracion.ErrorSeguridadE2B, e2b_integracion.ErrorCuotaE2BPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except e2b_integracion.ErrorE2BOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/e2b/desktop/captura")
def e2b_desktop_captura_endpoint(body: E2bDesktopCapturaSolicitud):
    try:
        return e2b_integracion.ejecutar_desktop_gui_e2b(
            body.comando_gui,
            resolucion=(body.ancho, body.alto),
            espera_ms=body.espera_ms,
            permitir_red=False,
            task_id=body.task_id,
        )
    except (e2b_integracion.ErrorSeguridadE2B, e2b_integracion.ErrorCuotaE2BPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except e2b_integracion.ErrorE2BOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/api/mcp/estado")
def mcp_or27_estado_endpoint():
    return mcp_servidor.estado_servidor_mcp()


# =========================================================================
# Gemelos Organizacionales y Estudios Digitales Vivos (#empresas · ADR-034)
# =========================================================================

@app.get("/api/empresas")
def empresas_listar_endpoint():
    return {"empresas": empresas_gemelas.listar_empresas_gemelas()}


@app.post("/api/empresas")
def empresas_crear_endpoint(body: CrearEmpresaGemelaSolicitud):
    try:
        return empresas_gemelas.investigar_y_crear_empresa_gemela(
            nombre=body.nombre,
            referente_o_giro=body.referente_o_giro,
            arquetipo=body.arquetipo,
            cosechar_literatura_online=bool(body.cosechar_literatura_online),
        )
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    except (ValueError, empresas_gemelas.ErrorEmpresaGemela) as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/empresas/corridas")
def empresas_corridas_listar_endpoint(empresa_id: str = "", limite: int = 25):
    return {"corridas": empresas_gemelas.listar_corridas_empresa(empresa_id=empresa_id, limite=limite)}


@app.post("/api/empresas/corridas")
def empresas_corridas_iniciar_endpoint(request: Request, body: IniciarCorridaEmpresaSolicitud):
    vk = _resolver_contexto_clave_virtual(request)
    _aplicar_cuota_rpm_tpm(vk, body.objetivo)
    try:
        return empresas_gemelas.iniciar_corrida_empresa(
            empresa_id=body.empresa_id,
            objetivo=body.objetivo,
            escala=body.escala,
            modo_ceo=bool(body.modo_ceo),
            ejecutar_en_hilo=not bool(body.sincrono),
        )
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except (ValueError, empresas_gemelas.ErrorEmpresaGemela) as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/empresas/corridas/{corrida_id}")
def empresas_corrida_detalle_endpoint(corrida_id: str):
    try:
        return empresas_gemelas.obtener_corrida_empresa(corrida_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/api/empresas/corridas/{corrida_id}/reanudar")
def empresas_reanudar_corrida_endpoint(corrida_id: str, sincrono: bool = False):
    try:
        return empresas_gemelas.reanudar_corrida_empresa(corrida_id, ejecutar_en_hilo=not bool(sincrono))
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except (ValueError, empresas_gemelas.ErrorEmpresaGemela) as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/empresas/corridas/{corrida_id}/ceo")
def empresas_resolver_silla_ceo_endpoint(request: Request, corrida_id: str, body: DecisionSillaCeoSolicitud):
    _exigir_admin_local(request)
    try:
        return empresas_gemelas.resolver_silla_ceo(
            corrida_id,
            decision=body.decision,
            propuesta_seleccionada=body.propuesta_seleccionada,
            directriz_ceo=body.directriz_ceo,
            ejecutar_en_hilo=not bool(body.sincrono),
        )
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except (ValueError, empresas_gemelas.ErrorEmpresaGemela) as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/empresas/corridas/{corrida_id}/promover-hub")
def empresas_promover_maqueta_hub_endpoint(corrida_id: str, body: PromoverMaquetaHubSolicitud):
    try:
        return empresas_gemelas.promover_maqueta_al_hub_evolucion(
            corrida_id,
            propuesta_idx=body.propuesta_idx,
            escala_hub=body.escala_hub,
            modo_ceo=bool(body.modo_ceo),
            notas_adicionales=body.notas_adicionales,
            ejecutar_en_hilo=not bool(body.sincrono),
        )
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except (ValueError, empresas_gemelas.ErrorEmpresaGemela) as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/empresas/corridas/{corrida_id}/siguiente-episodio")
def empresas_siguiente_episodio_endpoint(corrida_id: str, body: SiguienteEpisodioSerieSolicitud):
    try:
        return empresas_gemelas.producir_siguiente_episodio_serie(
            corrida_id,
            notas_episodio=body.notas_episodio,
            ejecutar_en_hilo=not bool(body.sincrono),
        )
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except (ValueError, empresas_gemelas.ErrorEmpresaGemela) as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get("/api/empresas/{empresa_id}")
def empresas_detalle_endpoint(empresa_id: str):
    try:
        return empresas_gemelas.obtener_empresa_gemela(empresa_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/empresas/{empresa_id}/biblioteca")
def empresas_biblioteca_endpoint(empresa_id: str, departamento_id: str = ""):
    return {"obras": empresas_academia.listar_estanteria_empresa(empresa_id, departamento_id=departamento_id)}


@app.post("/api/empresas/{empresa_id}/departamentos/{departamento_id}/cosechar")
def empresas_cosechar_literatura_endpoint(empresa_id: str, departamento_id: str, body: CosecharLiteraturaDeptoSolicitud):
    try:
        emp = empresas_gemelas.obtener_empresa_gemela(empresa_id)
        dep = next((d for d in emp.get("departamentos", []) if d["id"] == departamento_id), None)
        if dep is None:
            raise HTTPException(404, "Departamento no encontrado en esta empresa gemela.")
        consulta = (body.consulta_especialidad or dep.get("consulta_academia") or emp["nombre"]).strip()
        res = empresas_academia.cosechar_literatura_departamento(
            empresa_id=empresa_id,
            departamento_id=departamento_id,
            consulta_especialidad=consulta,
            max_papers=body.max_papers,
            max_libros=body.max_libros,
        )
        return res
    except empresas_academia.ErrorSeguridadAcademia as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/empresas/{empresa_id}/departamentos/{departamento_id}/subir-libro")
def empresas_subir_libro_usuario_endpoint(
    empresa_id: str,
    departamento_id: str,
    archivo: UploadFile = File(...),
    titulo: str = Form(""),
    autores: str = Form(""),
):
    try:
        emp = empresas_gemelas.obtener_empresa_gemela(empresa_id)
        if not any(d["id"] == departamento_id for d in emp.get("departamentos", [])):
            raise HTTPException(404, "Departamento no encontrado.")
        datos = _leer_upload_streaming(archivo, empresas_academia.MAX_BYTES_LIBRO_USUARIO)
        return empresas_academia.ingestar_archivo_libro_usuario(
            empresa_id=empresa_id,
            departamento_id=departamento_id,
            nombre_archivo=archivo.filename or "obra.txt",
            datos_bytes=datos,
            titulo=titulo,
            autores=autores,
        )
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except empresas_academia.ErrorSeguridadAcademia as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/mcp/clientes")
def mcp_or27_clientes_endpoint(request: Request):
    base = str(request.base_url).rstrip("/")
    try:
        return mcp_servidor.generar_configuraciones_clientes_mcp(api_url=base)
    except PermissionError:
        return mcp_servidor.generar_configuraciones_clientes_mcp()


@app.get("/api/mcp")
def mcp_or27_descubrimiento_get():
    return mcp_servidor.estado_servidor_mcp()


def _verificar_anti_recursion_http_mcp_acp(request: Request, vk: dict | None) -> JSONResponse | None:
    if (request.headers.get("x-or27-subagente-interno") or "").strip() == "1" or (
        os.getenv("OR27_SUBAGENTE_INTERNO") or ""
    ).strip() == "1":
        msg = "Bloqueo anti-recursión Zero-Trust de OR27: subagente interno no autorizado para invocar /api/mcp ni /api/acp."
        return JSONResponse(
            {"jsonrpc": "2.0", "id": None, "error": {"code": -32001, "message": msg}, "detail": msg},
            status_code=403,
        )
    if proveedores.subagentes_en_vuelo() > 0 and vk is None and not getattr(request.state, "admin_token_ok", False):
        msg = "Bloqueo anti-recursión Zero-Trust de OR27: llamadas HTTP loopback sin Virtual API Key externa rechazadas mientras hay un subagente CLI en ejecución."
        return JSONResponse(
            {"jsonrpc": "2.0", "id": None, "error": {"code": -32001, "message": msg}, "detail": msg},
            status_code=403,
        )
    return None


@app.post("/api/mcp")
async def mcp_or27_streamable_http_endpoint(request: Request):
    """Transporte MCP Streamable HTTP JSON-RPC 2.0 autenticable con Virtual API Keys (`or27_vk_*`)."""
    vk = _resolver_contexto_clave_virtual(request)
    bloqueo_rec = _verificar_anti_recursion_http_mcp_acp(request, vk)
    if bloqueo_rec is not None:
        return bloqueo_rec
    if vk is None and (os.getenv("OR27_MCP_REQUIRE_VIRTUAL_KEY") or "").strip() == "1":
        raise HTTPException(
            401,
            "Este endpoint MCP exige una Virtual API Key válida (Authorization: Bearer or27_vk_...).",
        )
    cuerpo_raw = await request.body()
    if len(cuerpo_raw) > 8 * 1024 * 1024:
        raise HTTPException(413, "Payload JSON-RPC MCP excede 8 MiB.")
    try:
        payload = json.loads(cuerpo_raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return JSONResponse(
            {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON-RPC malformado."}},
            status_code=400,
        )

    _aplicar_cuota_rpm_tpm(vk, cuerpo_raw[:4000].decode("utf-8", errors="ignore"))
    puente = mcp_servidor.PuenteControlOR27(modo_backend="direct", contexto_vk_preautenticado=vk)
    respuesta = await asyncio.to_thread(mcp_servidor.manejar_lote_o_mensaje_mcp, payload, puente=puente)
    if respuesta is None:
        return Response(status_code=202)
    return JSONResponse(respuesta)


@app.get("/api/acp")
def acp_or27_descubrimiento_get():
    est = mcp_servidor.estado_servidor_mcp()
    return {
        "disponible": True,
        "protocol": "ACP",
        "protocolVersion": est.get("acp_protocol_version", 1),
        "agent": est["nombre"],
        "version": est["version"],
        "transportes": est.get("transportes_acp", ["stdio_--acp", "http_post_/api/acp"]),
        "seguridad": est["seguridad"],
    }


@app.post("/api/acp")
async def acp_or27_http_endpoint(request: Request):
    """Transporte HTTP JSON-RPC 2.0 para Agent Client Protocol (ACP) autenticable con Virtual API Keys (`or27_vk_*`)."""
    vk = _resolver_contexto_clave_virtual(request)
    bloqueo_rec = _verificar_anti_recursion_http_mcp_acp(request, vk)
    if bloqueo_rec is not None:
        return bloqueo_rec
    if vk is None and (os.getenv("OR27_MCP_REQUIRE_VIRTUAL_KEY") or "").strip() == "1":
        raise HTTPException(
            401,
            "Este endpoint ACP exige una Virtual API Key válida (Authorization: Bearer or27_vk_...).",
        )
    cuerpo_raw = await request.body()
    if len(cuerpo_raw) > 8 * 1024 * 1024:
        raise HTTPException(413, "Payload JSON-RPC ACP excede 8 MiB.")
    try:
        payload = json.loads(cuerpo_raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return JSONResponse(
            {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON-RPC ACP malformado."}},
            status_code=400,
        )

    _aplicar_cuota_rpm_tpm(vk, cuerpo_raw[:4000].decode("utf-8", errors="ignore"))
    puente = mcp_servidor.PuenteControlOR27(modo_backend="direct", contexto_vk_preautenticado=vk)
    respuesta = await asyncio.to_thread(mcp_servidor.manejar_lote_o_mensaje_acp, payload, puente=puente)
    if respuesta is None:
        return Response(status_code=202)
    return JSONResponse(respuesta)


@app.get("/api/evaluacion/gepa")
def gepa_estado_rapido_endpoint(plantilla_clave: str = "productor"):
    from evaluacion import optimizar_prompts_gepa

    try:
        return optimizar_prompts_gepa.ejecutar_ciclo_gepa(
            plantilla_clave=plantilla_clave,
            generar_script_kaggle=True,
        )
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/api/evaluacion/gepa/evolucionar")
def gepa_evolucionar_endpoint(body: GepaEvolucionSolicitud):
    from evaluacion import optimizar_prompts_gepa

    try:
        return optimizar_prompts_gepa.ejecutar_ciclo_gepa(
            plantilla_clave=body.plantilla_clave,
            trazas_fallo=body.trazas_fallo,
            generar_script_kaggle=body.generar_script_kaggle,
        )
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


class BlenderConstruirSolicitud(BaseModel):
    solicitud: str = Field(..., min_length=4, max_length=16000)
    dominio: str = Field(default="", max_length=64)
    ejecutar_blender_real: bool | None = None


class BlenderAuditarScriptSolicitud(BaseModel):
    codigo_bpy: str = Field(..., min_length=1, max_length=250000)


@app.get("/api/blender/estado")
def blender_estado_endpoint():
    return blender_estudio.estado_blender_estudio()


@app.post("/api/blender/planificar")
def blender_planificar_endpoint(body: BlenderConstruirSolicitud):
    g0_rep = compuertas.evaluar_g0(body.solicitud)
    tiene_pii = bool(g0_rep["contiene_sensibles"]) or seguridad_llm.redactar_pii_y_secretos_l1(body.solicitud)["total_redacciones"] > 0
    return blender_estudio.planificar_computo_blender_local_o_cloud(
        body.solicitud,
        dominio_id=body.dominio,
        contiene_sensibles=tiene_pii,
    )


@app.post("/api/blender/auditar-script")
def blender_auditar_script_endpoint(body: BlenderAuditarScriptSolicitud):
    return blender_estudio.auditar_script_bpy_seguro(body.codigo_bpy)


@app.post("/api/blender/construir")
def blender_construir_endpoint(body: BlenderConstruirSolicitud):
    g0_rep = compuertas.evaluar_g0(body.solicitud)
    tiene_pii = bool(g0_rep["contiene_sensibles"]) or seguridad_llm.redactar_pii_y_secretos_l1(body.solicitud)["total_redacciones"] > 0
    try:
        res = blender_estudio.construir_proyecto_blender(
            body.solicitud,
            dominio_forzado=body.dominio,
            contiene_sensibles=tiene_pii,
            ejecutar_blender_real=body.ejecutar_blender_real,
        )
    except blender_estudio.ErrorSeguridadBlender as exc:
        raise HTTPException(403, str(exc)) from exc
    except blender_estudio.ErrorEjecucionBlender as exc:
        raise HTTPException(422, str(exc)) from exc

    resumen_archivos = []
    for ruta, cont in sorted(res["archivos"].items()):
        raw = cont.encode("utf-8") if isinstance(cont, str) else bytes(cont)
        resumen_archivos.append(
            {
                "ruta": ruta,
                "bytes": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
            }
        )
    return {
        "dominio": res["dominio"],
        "clasificacion": res["clasificacion"],
        "plan_computo": res["plan_computo"],
        "blender_runtime": res["blender_runtime"],
        "producto_principal": res["producto_principal"],
        "g2_blender_3d": res["g2_blender_3d"],
        "artefactos": resumen_archivos,
    }


class MemoriaEpisodicaRecallSolicitud(BaseModel):
    query: str = Field(..., min_length=2, max_length=4000)
    k: int = Field(default=8, ge=1, le=50)
    candidates: int = Field(default=30, ge=1, le=120)
    oneline: bool = False
    block_type: str = Field(default="", max_length=32)
    role: str = Field(default="", max_length=32)
    harness: str = Field(default="", max_length=64)
    repo: str = Field(default="", max_length=160)
    since: str = Field(default="", max_length=32)
    until: str = Field(default="", max_length=32)
    solo_dead_ends: bool = False
    rerank_cohere: bool = False


class MemoriaEpisodicaImportarSolicitud(BaseModel):
    contenido_jsonl: str = Field(..., min_length=10, max_length=2_000_000)


@app.get("/api/memoria-episodica/estado")
def memoria_episodica_estado_endpoint():
    return memoria_episodica.estado_memoria_episodica()


@app.post("/api/memoria-episodica/recall")
def memoria_episodica_recall_endpoint(body: MemoriaEpisodicaRecallSolicitud):
    g0_rep = compuertas.evaluar_g0(body.query)
    tiene_pii = bool(g0_rep["contiene_sensibles"]) or seguridad_llm.redactar_pii_y_secretos_l1(body.query)["total_redacciones"] > 0
    return memoria_episodica.recall(
        body.query,
        k=body.k,
        candidates=body.candidates,
        oneline=body.oneline,
        block_type=body.block_type,
        role=body.role,
        harness=body.harness,
        repo=body.repo,
        since=body.since,
        until=body.until,
        solo_dead_ends=body.solo_dead_ends,
        rerank_cohere=body.rerank_cohere,
        contiene_sensibles=tiene_pii,
    )


@app.get("/api/memoria-episodica/sesiones")
def memoria_episodica_sesiones_endpoint(
    repo: str = "",
    harness: str = "",
    since: str = "",
    until: str = "",
    limit: int = 20,
    offset: int = 0,
):
    return {"sesiones": memoria_episodica.listar_sesiones(repo=repo, harness=harness, since=since, until=until, limit=limit, offset=offset)}


@app.get("/api/memoria-episodica/sesiones/{session_id}")
def memoria_episodica_detalle_sesion_endpoint(
    session_id: str,
    modo: str = "get",
    seq_from: int = 0,
    seq_to: int | None = None,
    literal: str = "",
):
    try:
        if modo == "sketch":
            return memoria_episodica.sketch_sesion(session_id)
        if modo == "scan":
            return memoria_episodica.scan_sesion(session_id, literal)
        if modo == "funes_jsonl":
            return Response(content=memoria_episodica.exportar_sesion_funes_jsonl(session_id), media_type="application/x-ndjson")
        return memoria_episodica.get_turns(session_id, seq_from=seq_from, seq_to=seq_to)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/memoria-episodica/importar-jsonl")
def memoria_episodica_importar_jsonl_endpoint(body: MemoriaEpisodicaImportarSolicitud):
    try:
        return memoria_episodica.validar_e_importar_funes_jsonl(body.contenido_jsonl)
    except memoria_episodica.ErrorContratoFunesJSONL as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/memoria-episodica/sesiones/{session_id}/atif")
def memoria_episodica_exportar_atif_sesion_endpoint(session_id: str):
    try:
        return memoria_episodica.exportar_trayectoria_atif_v17(session_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/tareas/{tid}/exportar-atif")
def tarea_exportar_atif_endpoint(tid: str):
    tarea(tid)
    try:
        return memoria_episodica.exportar_trayectoria_atif_v17(tid)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/capacidades")
def capacidades():
    return dict(
        imagen=imagen.disponible(),
        audio=audio.disponible(),
        ejecutar=ejecucion.disponible(),
        kaggle=kaggle_integracion.estado_kaggle(),
        modal=modal_integracion.estado_modal(),
        neon=neon_integracion.estado_neon(),
        upstash=upstash_integracion.estado_upstash(),
        deepgram=deepgram_integracion.estado_deepgram(),
        wolfram=wolfram_integracion.estado_wolfram(),
        groq=groq_integracion.estado_groq(),
        cerebras=cerebras_integracion.estado_cerebras(),
        tavily=tavily_integracion.estado_tavily(),
        cohere=cohere_integracion.estado_cohere(),
        fred=fred_integracion.estado_fred(),
        tiingo=tiingo_integracion.estado_tiingo(),
        nvidia_nim=nvidia_nim_integracion.estado_nvidia_nim(),
        e2b=e2b_integracion.estado_e2b(),
        blender_estudio=blender_estudio.estado_blender_estudio(),
        memoria_episodica=memoria_episodica.estado_memoria_episodica(),
        mcp_or27=mcp_servidor.estado_servidor_mcp(),
        conectores_cero_cuenta=finanzas_publicas.estado_proveedores_cero_cuenta(),
        preview_origin=f"http://127.0.0.1:{gcp_preview.puerto_preview_local()}",
        cloud=_resumen_cloud_y_telemetria(),
    )


def tarea(tid):
    try:
        t = db.obtener(tid)
    except KeyError:
        raise HTTPException(404, "No se encontró la tarea.")
    _exigir_acceso_tenant_objeto(t.get("flujo"))
    return t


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
            m["historial"] = historial.get(
                (ruta.clave, ruta.version) if ruta else None,
                {"intentos": 0, "aprobados": 0, "errores": 0},
            )
    return {"fecha": "2026-12-21", "interfaces": interfaces}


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
    vk_ctx = _REQUEST_VK_CTX.get()
    if vk_ctx is not None and vk_ctx.get("rol") != "admin":
        todas = db.listar_tareas(limit=500, offset=0, status=status)
        tenant_req = str(vk_ctx.get("tenant_id") or "")
        propias = []
        for fila in todas:
            try:
                t_obj = db.obtener(fila["id"])
            except KeyError:
                continue
            if str((t_obj.get("flujo") or {}).get("tenant_id") or "") == tenant_req:
                propias.append(fila)
        recorte = propias[offset:]
        return recorte[:limit] if limit is not None else recorte
    return db.listar_tareas(limit=limit, offset=offset, status=status)


@app.post("/api/tareas")
def crear(request: Request, body: Solicitud):
    vk = _resolver_contexto_clave_virtual(request, preferencia_modelo=body.preferencia)
    _aplicar_cuota_rpm_tpm(vk, body.mensaje)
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
    adjuntos_g0 = [{"ruta": r, "contenido": c} for r, c in archivos]
    g0_creacion = compuertas.evaluar_g0(mensaje, adjuntos_g0)
    if body.perfil_mcp == "P1" and g0_creacion["contiene_sensibles"]:
        raise HTTPException(400, "El perfil P1 (búsqueda externa) se bloquea automáticamente cuando la solicitud o sus archivos contienen PII o datos sensibles.")
    if body.carril in ("modal_gpu", "kaggle_gpu", "kaggle_tpu", "e2b_sandbox") and (
        g0_creacion["contiene_sensibles"]
        or seguridad_llm.redactar_pii_y_secretos_l1(mensaje)["total_redacciones"] > 0
    ):
        raise HTTPException(
            400,
            "Los carriles externos Modal/Kaggle/E2B están bloqueados cuando G0 o DLP L1 detectan PII o datos sensibles (ejecución confinada a GCP Enterprise).",
        )
    tid = db.crear(
        mensaje,
        modo=modo,
        preferencia=body.preferencia if modo != "imagen" else "",
        archivos=archivos,
    )
    if body.carril != "auto":
        t_creada = db.obtener(tid)
        t_creada["flujo"]["carril_preferido"] = body.carril
        db.actualizar(t_creada)
    _vincular_clave_virtual_a_tarea(
        tid,
        vk,
        modo_finops=body.modo_finops,
        presupuesto_max_usd=body.presupuesto_max_usd,
        perfil_mcp=body.perfil_mcp,
        auditoria_profunda=body.auditoria_profunda,
    )
    return encolar(tid)


@app.post("/api/audio")
def subir_audio(
    archivo: UploadFile = File(...),
    mensaje: str = Form("Analiza el audio adjunto."),
    preferencia: str = Form(""),
):
    mensaje = validar_solicitud(mensaje, preferencia)
    ext = Path(archivo.filename or "").suffix.lower()
    if ext not in audio.EXTENSIONES:
        raise HTTPException(415, "Formato no admitido. Usa MP3, WAV, FLAC, M4A, AAC, OGG, Opus o WebM.")
    lim_audio = audio.limite_bytes_audio()
    lim_mib = lim_audio // (1024 * 1024)
    if archivo.size and archivo.size > lim_audio:
        raise HTTPException(413, f"El archivo excede {lim_mib} MiB.")
    contenido = archivo.file.read(lim_audio + 1)
    if not contenido or len(contenido) > lim_audio:
        raise HTTPException(400, f"El audio está vacío o excede {lim_mib} MiB.")
    return encolar(db.crear(mensaje, modo="audio", preferencia=preferencia, adjunto=(ext, contenido)))


def _leer_upload_streaming(upload: UploadFile, max_bytes: int) -> bytes:
    trozos: list[bytes] = []
    total = 0
    while True:
        chunk = upload.file.read(65536)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(413, f"El adjunto {upload.filename!r} excede el límite permitido.")
        trozos.append(chunk)
    return b"".join(trozos)


@app.post("/api/tareas/universal")
def crear_universal(
    request: Request,
    mensaje: str = Form(...),
    preferencia: str = Form(""),
    modo: str = Form("auto"),
    carril: str = Form("auto"),
    modo_finops: str = Form(""),
    perfil_mcp: str = Form("P0"),
    auditoria_profunda: str = Form("0"),
    rutas_relativas: str = Form("[]"),
    archivos: list[UploadFile] = File(default=[]),
):
    """Componedor universal en streaming multipart/form-data (código, documentos, tablas, ZIP, imágenes, audio/video)."""
    vk = _resolver_contexto_clave_virtual(request, preferencia_modelo=preferencia)
    _aplicar_cuota_rpm_tpm(vk, mensaje)
    mensaje = validar_solicitud(mensaje, preferencia)
    if modo not in ("auto", "texto", "imagen", "audio", "ejecutar", "multimedia"):
        raise HTTPException(400, "Modo de ejecución inválido.")
    if perfil_mcp not in perfiles_mcp.PERFILES_MCP_VALIDOS:
        raise HTTPException(400, "Perfil MCP inválido.")
    if perfil_mcp == "P1" and compuertas.evaluar_g0(mensaje)["contiene_sensibles"]:
        raise HTTPException(400, "El perfil P1 está bloqueado cuando la solicitud contiene PII o datos sensibles.")
    if carril not in (
        "auto",
        "cloud_run_job",
        "axion_arm64",
        "vertex_sandbox",
        "colab_mcp",
        "modal_gpu",
        "kaggle_gpu",
        "kaggle_tpu",
        "e2b_sandbox",
    ):
        raise HTTPException(400, "Carril Cloud inválido.")
    if carril in ("modal_gpu", "kaggle_gpu", "kaggle_tpu", "e2b_sandbox") and (
        compuertas.evaluar_g0(mensaje)["contiene_sensibles"]
        or seguridad_llm.redactar_pii_y_secretos_l1(mensaje)["total_redacciones"] > 0
    ):
        raise HTTPException(
            400,
            "Los carriles externos Modal/Kaggle/E2B están bloqueados cuando G0 o DLP L1 detectan PII o datos sensibles (ejecución confinada a GCP Enterprise).",
        )
    if modo_finops and modo_finops not in finops.MODOS_FINOPS_VALIDOS:
        raise HTTPException(400, "Modo FinOps inválido.")
    try:
        mapa_rutas = json.loads(rutas_relativas or "[]")
        if not isinstance(mapa_rutas, list):
            raise ValueError
    except ValueError as exc:
        raise HTTPException(400, "rutas_relativas debe ser una lista JSON válida.") from exc

    if len(archivos) > artefactos.CUOTAS_ARTEFACTOS["max_archivos_input"]:
        raise HTTPException(413, "Se superó el número máximo de archivos adjuntos (500).")

    # Si hay un único archivo de audio y modo es auto o audio, usar tubería DSP + transcripción
    if len(archivos) == 1:
        ext_unico = Path(archivos[0].filename or "").suffix.lower()
        if ext_unico in audio.EXTENSIONES and modo in ("auto", "audio"):
            datos_audio = _leer_upload_streaming(archivos[0], audio.limite_bytes_audio())
            if not datos_audio:
                raise HTTPException(400, "El archivo de audio adjunto está vacío.")
            return encolar(db.crear(mensaje, modo="audio", preferencia=preferencia, adjunto=(ext_unico, datos_audio)))

    archivos_texto: list[tuple[str, str]] = []
    adjuntos_binarios: list[tuple[str, bytes]] = []
    vistos: set[str] = set()
    total_bytes = 0

    for idx, up in enumerate(archivos):
        rel = (mapa_rutas[idx] if idx < len(mapa_rutas) and isinstance(mapa_rutas[idx], str) else (up.filename or "")).replace("\\", "/").lstrip("/")
        if _ruta_excluida_seguridad(rel):
            continue
        try:
            artefactos.ruta_artefacto_valida(rel)
        except artefactos.ErrorArtefacto as exc:
            raise HTTPException(400, str(exc)) from exc
        clave = rel.casefold()
        if clave in vistos:
            raise HTTPException(400, f"Ruta adjunta duplicada: {rel}")
        vistos.add(clave)
        raw = _leer_upload_streaming(up, artefactos.CUOTAS_ARTEFACTOS["max_bytes_por_artefacto"])
        total_bytes += len(raw)
        if total_bytes > artefactos.CUOTAS_ARTEFACTOS["max_bytes_input"]:
            raise HTTPException(413, "El conjunto de adjuntos supera 100 MiB.")

        es_texto_puro = False
        try:
            ruta_valida(rel)
            texto_dec = raw.decode("utf-8")
            if "\0" not in texto_dec and len(raw) <= 2 * 1024 * 1024:
                es_texto_puro = True
                archivos_texto.append((rel, texto_dec))
        except (Fallo, UnicodeDecodeError):
            es_texto_puro = False

        if not es_texto_puro:
            adjuntos_binarios.append((rel, raw))

    adjuntos_g0_univ = (
        [{"ruta": r, "contenido": c} for r, c in archivos_texto]
        + [{"ruta": r, "contenido": b[:524288]} for r, b in adjuntos_binarios]
    )
    g0_univ = compuertas.evaluar_g0(mensaje, adjuntos_g0_univ)
    if not g0_univ["permitido"] and any(e.get("code") == "RAW_SECRET_IN_ATTACHMENT" for e in g0_univ["errores"]):
        raise HTTPException(400, "Un archivo adjunto contiene llaves privadas o tokens de API en claro (bloqueado por G0).")
    if perfil_mcp == "P1" and g0_univ["contiene_sensibles"]:
        raise HTTPException(400, "El perfil P1 está bloqueado cuando la solicitud o sus adjuntos contienen PII o datos sensibles.")
    if carril in ("modal_gpu", "kaggle_gpu", "kaggle_tpu", "e2b_sandbox") and g0_univ["contiene_sensibles"]:
        raise HTTPException(
            400,
            "Los carriles externos Modal/Kaggle/E2B están bloqueados cuando G0 detecta PII o adjuntos sensibles/opacos.",
        )

    modo_efectivo = modo
    if modo_efectivo == "auto":
        todas_rutas = [r for r, _ in archivos_texto] + [r for r, _ in adjuntos_binarios]
        solo_imagenes = bool(adjuntos_binarios) and not archivos_texto and all(
            Path(r).suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"} for r, _ in adjuntos_binarios
        )
        if solo_imagenes and detectar(mensaje, todas_rutas) == "multimedia":
            modo_efectivo = "multimedia"
        elif solo_imagenes and detectar(mensaje, todas_rutas) == "imagen":
            modo_efectivo = "imagen"
        elif archivos_texto or adjuntos_binarios:
            modo_efectivo = "texto"
        else:
            modo_efectivo = detectar(mensaje)

    if modo_efectivo == "audio":
        raise HTTPException(400, "Adjunta una pista de audio compatible (WAV, MP3, M4A, FLAC, OGG, Opus o WebM).")

    tid = db.crear(
        mensaje,
        modo=modo_efectivo,
        preferencia=preferencia if modo_efectivo != "imagen" else "",
        archivos=archivos_texto,
        adjuntos_binarios=adjuntos_binarios,
    )
    if carril != "auto" or adjuntos_binarios:
        t_creada = db.obtener(tid)
        if carril != "auto":
            t_creada["flujo"]["carril_preferido"] = carril
        db.actualizar(t_creada)
    _vincular_clave_virtual_a_tarea(
        tid,
        vk,
        modo_finops=modo_finops,
        perfil_mcp=perfil_mcp,
        auditoria_profunda=auditoria_profunda.strip() in ("1", "true", "True"),
    )
    return encolar(tid)


def reanudable(t):
    return t["status"] in ("interrumpida", "error") and t["flujo"].get("version") in (2, 3, 4)


@app.get("/api/tareas/{tid}")
def detalle(tid: str):
    t = tarea(tid)
    t["eventos"] = db.eventos_tarea(tid)
    t["reanudable"] = reanudable(t)
    t["mensajes"] = db.mensajes(tid)
    t["snapshots"] = [
        {k: s[k] for k in ("turno", "status", "veredicto", "created")}
        for s in db.snapshots(tid)
    ]
    base = db.TASKS / tid / "resultado"
    if t["flujo"]:
        t["archivos"] = sorted(t["flujo"]["entregas"]) if t["status"] in ("completada", "rechazada", "incierta") else []
    else:
        t["archivos"] = sorted(
            p.relative_to(base).as_posix()
            for p in base.rglob("*")
            if p.is_file() and p.resolve().is_relative_to(base.resolve())
        )
    t["previsualizable"] = gcp_preview.es_proyecto_previsualizable(t["archivos"])
    t["tipo_preview"] = gcp_preview.clasificar_tipo_preview(t["archivos"])
    t["finops"] = finops.resumen_costo_tarea(tid)
    return t


def _destino_entrega_seguro(base: Path, path: str, es_entrega_registrada: bool) -> Path:
    if es_entrega_registrada:
        try:
            artefactos.ruta_artefacto_valida(path)
        except artefactos.ErrorArtefacto as exc:
            raise HTTPException(404, "Ruta inválida.") from exc
        resuelto = (base / path).resolve()
        if base.is_symlink() or resuelto.is_symlink() or not resuelto.is_relative_to(base.resolve()):
            raise HTTPException(404, "Ruta fuera del directorio de resultados.")
        return resuelto
    return destino(base, path)


def archivo_revisado(tid, path):
    t = tarea(tid)
    registrada = bool(t["flujo"] and path in t["flujo"]["entregas"])
    if t["flujo"] and (not registrada or t["status"] not in ("completada", "rechazada", "incierta")):
        raise HTTPException(404, "Archivo no publicado.")
    try:
        base = db.TASKS / tid / "resultado"
        if path == "imagen.png" and t["flujo"].get("modo") == "imagen":
            file = base / "imagen.png"
            if file.is_symlink() or base.is_symlink() or file.resolve().parent != base.resolve():
                raise HTTPException(404, "Ruta inválida.")
        else:
            file = _destino_entrega_seguro(base, path, registrada)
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
def continuar(request: Request, tid: str, body: Solicitud):
    vk = _resolver_contexto_clave_virtual(request, preferencia_modelo=body.preferencia)
    _aplicar_cuota_rpm_tpm(vk, body.mensaje)
    with lock:
        t = tarea(tid)
        if t["status"] in ("pendiente", "ejecutando"):
            raise HTTPException(409, "Espera a que termine el turno actual.")
        if not t["flujo"]:
            raise HTTPException(409, "Esta tarea antigua no tiene un flujo compatible con el chat.")
        mensaje = validar_solicitud(body.mensaje, body.preferencia)
        g0_turno = compuertas.evaluar_g0(mensaje)
        if body.perfil_mcp == "P1" and g0_turno["contiene_sensibles"]:
            raise HTTPException(400, "El perfil P1 está bloqueado cuando el mensaje contiene PII o datos sensibles.")
        if body.carril in ("modal_gpu", "kaggle_gpu", "kaggle_tpu", "e2b_sandbox") and (
            g0_turno["contiene_sensibles"]
            or seguridad_llm.redactar_pii_y_secretos_l1(mensaje)["total_redacciones"] > 0
        ):
            raise HTTPException(400, "Los carriles externos Modal/Kaggle/E2B están bloqueados ante PII o datos sensibles.")
        if t["flujo"].get("version") != 4:
            t["flujo"].update(
                version=4,
                turno=1,
                turno_creado=t["created"],
                actual=t["request"],
                proyecto=uuid.uuid4().hex,
            )
        t["flujo"]["preferencia"] = body.preferencia or t["flujo"].get("preferencia", "")
        if body.perfil_mcp != "P0":
            t["flujo"]["perfil_mcp"] = body.perfil_mcp
        elif t["flujo"].get("perfil_mcp") == "P1" and g0_turno["contiene_sensibles"]:
            t["flujo"]["perfil_mcp"] = "P0"
        if body.carril != "auto":
            t["flujo"]["carril_preferido"] = body.carril
        if body.modo_finops:
            t["flujo"]["modo_finops"] = body.modo_finops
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
    return {
        "turno": turno,
        "status": snap["status"],
        "veredicto": snap["veredicto"],
        "review": snap["review"],
        "archivos": sorted(manifest.get("proyecto", {})),
        "entregas": sorted(manifest.get("entregas", {})),
        "pruebas": manifest.get("pruebas", []),
        "memoria": manifest.get("memoria", {}),
    }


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
        file = _destino_entrega_seguro(base, path, True)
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


def _formatear_sse(ev: dict) -> str:
    seq = ev.get("seq", 0)
    tipo = ev.get("event_type", "OR27_EVENT")
    datos = json.dumps(ev, ensure_ascii=False)
    return f"id: {seq}\nevent: {tipo}\ndata: {datos}\n\n"


@app.get("/api/tareas/{tid}/stream")
async def stream_eventos_sse(request: Request, tid: str, after: int = 0, once: int = 0):
    """Stream SSE tipado estilo AG-UI con subscribe-before-replay y reconexión Last-Event-ID."""
    t_inicial = tarea(tid)
    last_id_hdr = (request.headers.get("last-event-id") or "").strip()
    desde_seq = after
    if last_id_hdr.lstrip("-").isdigit():
        desde_seq = max(desde_seq, int(last_id_hdr))

    async def _generador():
        yield f": connected task={tid} after={desde_seq}\n\n"
        if once:
            for ev in eventos.BUS.historial(tid, desde_seq=desde_seq, limite=1000):
                yield _formatear_sse(ev)
            return

        iterador = eventos.BUS.suscribir_con_replay(tid, desde_seq=desde_seq).__aiter__()
        # Si la tarea ya estaba en estado terminal antes de suscribirse, emitir replay completo y cerrar limpio
        ya_terminal = t_inicial["status"] not in ("pendiente", "ejecutando")
        while True:
            if await request.is_disconnected():
                break
            try:
                timeout_s = 0.15 if ya_terminal else 15.0
                ev = await asyncio.wait_for(iterador.__anext__(), timeout=timeout_s)
                yield _formatear_sse(ev)
                if ev.get("event_type") in ("RUN_FINISHED", "RUN_ERROR", "RUN_CANCELLED"):
                    break
                if ev.get("event_type") == "STATE_DELTA":
                    st = (ev.get("payload") or {}).get("status", "")
                    if st and st not in ("pendiente", "ejecutando"):
                        ya_terminal = True
            except asyncio.TimeoutError:
                if ya_terminal:
                    break
                yield ": heartbeat\n\n"
            except StopAsyncIteration:
                break

    return StreamingResponse(
        _generador(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/tareas/{tid}/gates/{gate_id}")
def resolver_gate(request: Request, tid: str, gate_id: str, body: ResolucionGate):
    _exigir_admin_local(request)
    with lock:
        t = tarea(tid)
        gates = t["flujo"].setdefault("gates_resueltos", {})
        gates[gate_id] = {"decision": body.decision, "comentario": body.comentario}
        (t["flujo"].get("gates_pendientes") or {}).pop(gate_id, None)
        estaba_pausada = t["status"] == "esperando_aprobacion"
        if estaba_pausada:
            if body.decision == "aprobar":
                db.actualizar(t, status="pendiente", stage="Aprobación humana concedida · Reanudando", error="")
            else:
                db.actualizar(
                    t,
                    status="bloqueada",
                    stage="Acción detenida por control humano (HITL)",
                    error=body.comentario or f"Gate {gate_id} rechazado por el operador humano.",
                )
        else:
            db.actualizar(t)
        ev = eventos.BUS.emitir(
            tid,
            "GATE_RESOLVED",
            {"gate_id": gate_id, "decision": body.decision, "comentario": body.comentario},
            turno=db.turno_actual(t),
            actor="usuario",
        )
        if estaba_pausada and body.decision == "aprobar":
            encolar(tid)
        return {"id": tid, "gate_id": gate_id, "decision": body.decision, "seq": ev["seq"]}


@app.post("/api/tareas/{tid}/archivar-drive")
def archivar_drive(tid: str, body: SolicitudDrive):
    """Exporta un archivo aprobado (o el paquete ZIP completo de la tarea) a Google Drive 30 TB / GCS."""
    t = tarea(tid)
    if t["status"] not in ("completada", "rechazada", "incierta") or not t["flujo"].get("entregas"):
        raise HTTPException(409, "La tarea aún no tiene archivos publicados para archivar.")

    import tempfile
    from . import seguridad_gcp

    carpeta_id = body.carpeta_id.strip() or (os.getenv("OR27_DRIVE_FOLDER_ID") or "").strip()
    with tempfile.TemporaryDirectory(prefix="or27-drive-exp-") as tmp:
        tmp_dir = Path(tmp)
        if body.ruta:
            origen = archivo_revisado(tid, body.ruta)
            nombre_remoto = f"OR27-{tid}-{Path(body.ruta).name}"
        else:
            origen = tmp_dir / f"OR27-{tid}-entrega.zip"
            with zipfile.ZipFile(origen, "w", zipfile.ZIP_DEFLATED) as zf:
                for rel in sorted(t["flujo"]["entregas"]):
                    f_rev = archivo_revisado(tid, rel)
                    zf.write(f_rev, arcname=rel)
            nombre_remoto = origen.name

        # Intentar credencial OAuth de usuario para Drive 30 TB personal; si no, archivar en bóveda GCS + Drive SA si hay carpeta compartida
        ruta_oauth = (
            Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "gcp-drive-oauth.dpapi"
            if os.name == "nt" and os.getenv("LOCALAPPDATA")
            else None
        )
        resultado = {}
        if ruta_oauth and ruta_oauth.is_file():
            from google.auth.transport.requests import Request as AuthReq
            from google.oauth2.credentials import Credentials

            info_oauth = json.loads(seguridad_gcp.desproteger(ruta_oauth.read_bytes()).decode("utf-8"))
            creds = Credentials.from_authorized_user_info(info_oauth)
            if not creds.valid and creds.refresh_token:
                creds.refresh(AuthReq())
            res_drive = gcp_storage.archivar_en_drive_30tb(origen, nombre_remoto, creds, carpeta_id=carpeta_id)
            resultado = {"destino": "google_drive_30tb", **res_drive}
        elif carpeta_id:
            creds_sa = seguridad_gcp.credenciales_gcp(scopes=("https://www.googleapis.com/auth/drive",))
            res_drive = gcp_storage.archivar_en_drive_30tb(origen, nombre_remoto, creds_sa, carpeta_id=carpeta_id)
            resultado = {"destino": "google_drive_compartido", **res_drive}
        else:
            blob_boveda = f"boveda/{tid}/{nombre_remoto}"
            subido = gcp_storage.subir_artefacto(origen, blob_boveda)
            url_descarga = gcp_storage.url_firmada_v4(blob_boveda, metodo="GET", minutos=60)
            resultado = {
                "destino": "gcs_boveda",
                "gs_uri": subido["gs_uri"],
                "sha256": subido["sha256"],
                "signed_url": url_descarga,
                "nota": "Archivado en bóveda GCS verificada por SHA-256. Configura gcp-drive-oauth.dpapi u OR27_DRIVE_FOLDER_ID para sincronizar directo a una carpeta de Google Drive 30 TB.",
            }

        eventos.BUS.emitir(
            tid,
            "DIAGNOSTIC_SIGNAL",
            {"signal": "ARCHIVADO_CLOUD", "destino": resultado["destino"], "archivo": nombre_remoto},
            turno=db.turno_actual(t),
        )
        return resultado


@app.post("/api/tareas/{tid}/cancelar")
def cancelar(tid: str):
    with lock:
        t = tarea(tid)
        if t["status"] not in ("pendiente", "ejecutando"):
            raise HTTPException(409, "La tarea no está en ejecución.")
        afectados = cola.solicitar_cancelacion(tid)
        actual = db.obtener(tid)
        if actual["status"] in ("pendiente", "ejecutando"):
            db.actualizar(
                actual,
                status="interrumpida",
                stage="Cancelada por el usuario",
                error="Ejecución cancelada por solicitud del usuario.",
            )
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
            if not source.is_file() or source.is_symlink() or source.stat().st_size > audio.limite_bytes_audio():
                raise HTTPException(409, "Vuelve a adjuntar el audio original.")
            entrada = source.suffix, source.read_bytes()
        archivos = []
        for nombre in flow.get("archivos_proyecto", {}):
            path = destino(db.TASKS / tid / "proyecto" / "base", nombre)
            if not path.is_file() or path.is_symlink():
                raise HTTPException(409, "Vuelve a adjuntar el proyecto original.")
            archivos.append((nombre, path.read_text(encoding="utf-8")))
        adjuntos_bin = []
        for nombre_bin in flow.get("adjuntos_input", {}):
            ruta_bin = _destino_entrega_seguro(db.TASKS / tid / "input", nombre_bin, True)
            if ruta_bin.is_file() and not ruta_bin.is_symlink():
                adjuntos_bin.append((nombre_bin, ruta_bin.read_bytes()))
        modo_reinicio = flow.get("modo", "texto")
        if modo_reinicio == "texto" and not archivos and adjuntos_bin and all(
            Path(n).suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"} for n, _ in adjuntos_bin
        ):
            if detectar(t["request"], [n for n, _ in adjuntos_bin]) == "imagen":
                modo_reinicio = "imagen"
        return encolar(
            db.crear(
                t["request"],
                origen=tid,
                modo=modo_reinicio,
                preferencia=flow.get("preferencia", "") if modo_reinicio != "imagen" else "",
                adjunto=entrada,
                archivos=archivos,
                proyecto_id=flow.get("proyecto"),
                adjuntos_binarios=adjuntos_bin or None,
            )
        )


def _archivos_para_preview(tid: str, t: dict) -> list[dict]:
    if t["status"] in ("pendiente", "ejecutando"):
        raise HTTPException(409, "Espera a que termine el turno actual antes de desplegar el sandbox.")
    if t["status"] not in ("completada", "rechazada", "incierta") or not t.get("flujo"):
        raise HTTPException(409, "La tarea aún no cuenta con entregables publicados para previsualizar.")
    mapa: dict[str, str | bytes] = {}
    try:
        for item in turnos.proyecto_actual(t):
            mapa[item["ruta"]] = item["contenido"]
    except (Fallo, OSError, KeyError):
        pass
    for rel in sorted((t["flujo"].get("entregas") or {}).keys()):
        if rel not in mapa:
            f_rev = archivo_revisado(tid, rel)
            mapa[rel] = f_rev.read_bytes()
    for rel_in in sorted((t["flujo"].get("adjuntos_input") or {}).keys()):
        if rel_in not in mapa:
            ruta_in = _destino_entrega_seguro(db.TASKS / tid / "input", rel_in, True)
            if ruta_in.is_file() and not ruta_in.is_symlink():
                mapa[rel_in] = ruta_in.read_bytes()
    return [{"ruta": k, "contenido": v} for k, v in sorted(mapa.items())]


@app.get("/api/tareas/{tid}/preview")
def obtener_estado_preview(tid: str):
    t = detalle(tid)
    return {
        "id": tid,
        "previsualizable": t["previsualizable"],
        "tipo": t["tipo_preview"],
        "preview": (t.get("flujo") or {}).get("preview"),
    }


@app.post("/api/tareas/{tid}/preview")
def desplegar_preview_endpoint(tid: str):
    t = tarea(tid)
    archivos = _archivos_para_preview(tid, t)
    if not gcp_preview.es_proyecto_previsualizable(archivos):
        raise HTTPException(400, "Esta tarea no contiene archivos de aplicación web ni API previsualizables.")
    try:
        g0_t = ((t.get("flujo") or {}).get("g0")) or {}
        meta = gcp_preview.desplegar_preview(
            tid,
            archivos,
            turno=db.turno_actual(t),
            contiene_sensibles=bool(g0_t.get("contiene_sensibles")),
            strict_region=str((t.get("flujo") or {}).get("strict_region_residency") or ""),
        )
    except gcp_preview.ErrorPreviewGCP as exc:
        raise HTTPException(502, str(exc)) from exc
    with lock:
        t_act = tarea(tid)
        t_act["flujo"]["preview"] = meta
        db.actualizar(t_act)
    return meta


@app.delete("/api/tareas/{tid}/preview")
def destruir_preview_endpoint(tid: str):
    t = tarea(tid)
    prev_meta = ((t.get("flujo") or {}).get("preview")) or {}
    neon_bid = str((prev_meta.get("neon_branch") or {}).get("branch_id") or "")
    tiene_upstash = bool(prev_meta.get("upstash_redis"))
    try:
        res = gcp_preview.destruir_preview(
            tid,
            turno=db.turno_actual(t),
            neon_branch_id=neon_bid,
            limpiar_upstash_redis=tiene_upstash,
        )
    except gcp_preview.ErrorPreviewGCP as exc:
        raise HTTPException(502, str(exc)) from exc
    with lock:
        t_act = tarea(tid)
        prev_actual = dict((t_act["flujo"].get("preview") or {}))
        prev_actual.update(res)
        t_act["flujo"]["preview"] = prev_actual
        db.actualizar(t_act)
    return res


@app.get("/preview/{tid}")
def redirigir_raiz_preview(tid: str):
    t = tarea(tid)
    prev = ((t.get("flujo") or {}).get("preview")) or {}
    if prev.get("estado") != "activo" or not prev.get("service_uri"):
        raise HTTPException(
            409,
            "El sandbox interactivo de esta tarea no está activo. Despliégalo desde el panel de OR27.",
        )
    return RedirectResponse(
        url=gcp_preview.url_preview_local(tid, ""),
        status_code=307,
        headers={"Content-Security-Policy": gcp_preview.CSP_SANDBOX_PREVIEW},
    )


@app.api_route("/preview/{tid}/", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"])
@app.api_route("/preview/{tid}/{subpath:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"])
async def proxy_preview_cloud_run(request: Request, tid: str, subpath: str = ""):
    """En el puerto de control (:8765) jamás se sirve HTML/JS no confiable inline; redirige al origen aislado (:8766) o bloquea mutaciones directas (U-1.7)."""
    t = tarea(tid)
    prev = ((t.get("flujo") or {}).get("preview")) or {}
    if prev.get("estado") != "activo" or not prev.get("service_uri"):
        raise HTTPException(
            409,
            "El sandbox interactivo de esta tarea no está activo. Despliégalo desde el panel de OR27.",
        )
    if request.method not in ("GET", "HEAD"):
        return JSONResponse(
            {
                "detail": "Las mutaciones del sandbox deben dirigirse al origen aislado de preview (:8766).",
                "preview_origin_url": gcp_preview.url_preview_local(tid, subpath),
            },
            status_code=403,
            headers={"Content-Security-Policy": gcp_preview.CSP_SANDBOX_PREVIEW},
        )
    destino_url = gcp_preview.url_preview_local(tid, subpath)
    if request.url.query:
        destino_url += "?" + request.url.query
    return RedirectResponse(
        url=destino_url,
        status_code=307,
        headers={"Content-Security-Policy": gcp_preview.CSP_SANDBOX_PREVIEW},
    )


@app.get("/")
def inicio():
    return FileResponse(db.ROOT / "app/index.html", headers={"Cache-Control": "no-cache"})


@app.get("/static/{nombre}")
def interfaz(nombre: str):
    if nombre not in ("ui.js", "style.css", "guia_datos.js", "empresas_ui.js"):
        raise HTTPException(404)
    return FileResponse(db.ROOT / "app" / nombre, headers={"Cache-Control": "no-cache"})
