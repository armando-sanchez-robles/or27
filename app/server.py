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
import time
from typing import Literal
import unicodedata
import urllib.parse
import uuid
import zipfile

from fastapi import APIRouter, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware
import uvicorn

from . import (
    CARRILES_CANONICOS,
    __version__,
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
    config_operativa,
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
from .api.dependencias import exigir_rol_admin, verificar_acceso_router
from .contratos import destino, ruta_valida
from .motor import ejecutar
from .proveedores import CATALOGO, RUTAS, Fallo

# Mismo candado que usa el despachador al reconciliar: cambiar el estado de una
# tarea y encolar su job ocurre sin que la reconciliación se cuele en medio (I16-3.1).
lock = cola.CANDADO_ADMISION
CSRF_COOKIE = "or27_csrf"
CSRF_HEADER = "x-or27-token"
ADMIN_HEADER = "x-or27-admin-token"
_SESSION_CSRF = secrets.token_urlsafe(32)
_CSRF_PREVIO = ""
_CSRF_LOCK = threading.Lock()
_REQUEST_VK_CTX: contextvars.ContextVar[dict | None] = contextvars.ContextVar("_REQUEST_VK_CTX", default=None)


def token_csrf_actual() -> str:
    semilla = (os.getenv("OR27_CSRF_SHARED_SECRET") or "").strip()
    if semilla:
        return hmac.new(semilla.encode("utf-8"), b"or27-csrf-multi-replica-v1", hashlib.sha256).hexdigest()
    with _CSRF_LOCK:
        return _SESSION_CSRF


def rotar_token_csrf_sesion() -> str:
    """Rota el token anti-CSRF de sesión local (I15-1.2)."""
    global _SESSION_CSRF, _CSRF_PREVIO
    with _CSRF_LOCK:
        _CSRF_PREVIO = _SESSION_CSRF
        _SESSION_CSRF = secrets.token_urlsafe(32)
        return _SESSION_CSRF


def _token_valido(recibido: str | None) -> bool:
    if not recibido:
        return False
    rec = str(recibido)
    if hmac.compare_digest(rec, token_csrf_actual()):
        return True
    with _CSRF_LOCK:
        return bool(_CSRF_PREVIO) and hmac.compare_digest(rec, _CSRF_PREVIO)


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


def _es_navegador_mismo_origen(request: Request) -> bool:
    """La petición viene de la página local de OR27 y no trae ninguna credencial de API (I16-2.1).

    Solo este contexto puede recibir y usar la sesión local como autorización administrativa. Una Virtual API Key
    presente en la petición lo descarta siempre: una VK no asciende a sesión.
    Límite declarado: `Sec-Fetch-Site` lo fija el navegador y un proceso local puede falsificarlo; esto cierra el
    ascenso de una VK, las llamadas crudas y el origen cruzado, no a un proceso hostil con la cuenta del usuario.
    """
    if getattr(request.state, "virtual_key", None) is not None:
        return False
    if gobierno_claves.extraer_clave_virtual_headers(request.headers) or (request.headers.get("authorization") or "").strip():
        return False
    sec_site = (request.headers.get("sec-fetch-site") or "").strip().casefold()
    if sec_site == "none":
        # Navegación directa escrita por el usuario: solo lecturas de documento
        return request.method == "GET" and (request.headers.get("sec-fetch-mode") or "navigate").strip().casefold() == "navigate"
    if sec_site != "same-origin":
        return False
    origin = (request.headers.get("origin") or "").strip()
    return not origin or origin.rstrip("/") == str(request.base_url).rstrip("/")


def _exigir_admin_local(request: Request | None = None) -> None:
    """Exige credencial administrativa positiva para `/api/gobierno/*`, `/api/finops/modo` y gates HITL/CEO (U-1.8 · I15-1.2).

    - Rechaza siempre Virtual API Keys de tenant (`rol != 'admin'`).
    - Rechaza siempre re-entradas desde subagentes en vuelo.
    - Si `OR27_REQUIRE_AUTH=1` o `OR27_ADMIN_TOKEN` está definido: exige `X-OR27-Admin-Token` o Virtual Key `rol == 'admin'` (CSRF nunca otorga admin).
    - En modo escritorio local sin `OR27_ADMIN_TOKEN`: exige que la petición venga de la página local (`_es_navegador_mismo_origen`)
      con sesión válida (`X-OR27-Token` en mutaciones, o cookie/cabecera en lecturas). Fuera del navegador local hace falta
      `X-OR27-Admin-Token` o una Virtual Key con rol admin (I16-2.1).
    """
    vk = getattr(request.state, "virtual_key", None) if request is not None else _REQUEST_VK_CTX.get()
    if vk is not None:
        if vk.get("rol", "tenant") == "admin":
            return
        raise HTTPException(
            403,
            "Operación reservada al rol administrador: las Virtual API Keys de tenant no tienen rol admin.",
        )

    if (
        (request is not None and (request.headers.get("x-or27-subagent-internal") or "").strip() == "1")
        or (os.getenv("OR27_SUBAGENTE_INTERNO") or "").strip() == "1"
    ):
        raise HTTPException(403, "Los subagentes internos no tienen autorización para operaciones de administrador ni HITL.")

    if request is not None and (
        bool(getattr(request.state, "admin_token_ok", False)) or _token_admin_valido(request)
    ):
        return

    exige_credencial_fuerte = (
        (os.getenv("OR27_REQUIRE_AUTH") or "").strip() == "1"
        or bool((os.getenv("OR27_ADMIN_TOKEN") or "").strip())
    )
    if exige_credencial_fuerte:
        raise HTTPException(
            403 if request is not None and _token_valido(request.headers.get(CSRF_HEADER) or request.cookies.get(CSRF_COOKIE)) else 401,
            "Se requiere credencial administrativa positiva (X-OR27-Admin-Token o Virtual API Key con rol admin).",
        )

    if request is not None:
        if not _es_navegador_mismo_origen(request):
            raise HTTPException(
                401,
                "Operación administrativa: fuera de la página local de OR27 se requiere X-OR27-Admin-Token "
                "o una Virtual API Key con rol admin.",
            )
        es_mutacion = request.method in ("POST", "PUT", "DELETE", "PATCH")
        tok_sesion = (
            request.headers.get(CSRF_HEADER)
            if es_mutacion
            else (request.headers.get(CSRF_HEADER) or request.cookies.get(CSRF_COOKIE))
        )
        if not _token_valido(tok_sesion):
            raise HTTPException(
                403,
                "Operación administrativa local requiere sesión activa verificada (X-OR27-Token).",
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


preview_app = FastAPI(title="OR27 Preview Sandbox Origin", version=__version__)
preview_app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

_ORIGENES_PREVIEW_PERMITIDOS = frozenset({
    "null",
    "http://127.0.0.1:8765",
    "http://localhost:8765",
    "http://127.0.0.1:8766",
    "http://localhost:8766",
    "http://testserver",
})

CSP_INTERFAZ_PRINCIPAL = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "media-src 'self' data: blob:; "
    "connect-src 'self'; "
    "frame-src 'self' http://127.0.0.1:* http://localhost:*; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'"
)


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


def _exigir_ticket_preview_si_aplica(request: Request, tid: str, t: dict) -> str:
    """Exige ticket HMAC efímero en `:8766/preview/{tid}/` cuando la tarea pertenece a un tenant o `OR27_REQUIRE_AUTH=1` (C5)."""
    tenant_t = str((t.get("flujo") or {}).get("tenant_id") or "personal").strip() or "personal"
    requiere_ticket = (tenant_t != "personal") or ((os.getenv("OR27_REQUIRE_AUTH") or "").strip() == "1")
    cookie_name = f"or27_pv_{tid[:24]}"
    ticket_q = (request.query_params.get("pv_ticket") or "").strip()
    ticket_h = (request.headers.get("x-or27-preview-ticket") or "").strip()
    ticket_c = (request.cookies.get(cookie_name) or "").strip()
    candidato = ticket_q or ticket_h or ticket_c
    if requiere_ticket and not gcp_preview.verificar_ticket_preview_hmac(tid, tenant_t, candidato):
        raise HTTPException(
            403,
            "Acceso al preview bloqueado por aislamiento multi-tenant: ticket HMAC ausente, expirado o perteneciente a otro tenant.",
        )
    return ticket_q if (ticket_q and gcp_preview.verificar_ticket_preview_hmac(tid, tenant_t, ticket_q)) else ""


def _enriquecer_urls_preview_con_ticket(tid: str, flujo: dict) -> None:
    if not isinstance(flujo, dict):
        return
    prev = flujo.get("preview")
    if not isinstance(prev, dict) or prev.get("estado") != "activo":
        return
    tenant_t = str(flujo.get("tenant_id") or "personal").strip() or "personal"
    if tenant_t == "personal" and (os.getenv("OR27_REQUIRE_AUTH") or "").strip() != "1":
        return
    tk = gcp_preview.generar_ticket_preview_hmac(tid, tenant_t)
    prev["pv_ticket"] = tk
    prev["local_url"] = gcp_preview.url_preview_local(tid, "", pv_ticket=tk)
    prev["console_url"] = gcp_preview.url_preview_local(tid, "console", pv_ticket=tk)
    prev["docs_url"] = gcp_preview.url_preview_local(tid, "docs", pv_ticket=tk)


@preview_app.get("/preview/{tid}")
def preview_origin_redirigir_raiz(request: Request, tid: str):
    try:
        t = db.obtener(tid)
    except KeyError:
        raise HTTPException(404, "No se encontró la tarea.")
    tk_q = _exigir_ticket_preview_si_aplica(request, tid, t)
    dest = f"/preview/{tid}/" + (f"?pv_ticket={tk_q}" if tk_q else "")
    return RedirectResponse(
        url=dest,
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
    tk_q = _exigir_ticket_preview_si_aplica(request, tid, t)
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
    query_limpia = "&".join(
        p for p in (request.url.query or "").split("&") if p and not p.startswith("pv_ticket=")
    )
    try:
        status, hdrs, resp_body = await asyncio.to_thread(
            gcp_preview.proxificar_peticion_preview,
            prev["service_uri"],
            request.method,
            subpath,
            query_limpia,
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
    if tk_q:
        resp_out.headers.append(
            "set-cookie",
            f"or27_pv_{tid[:24]}={tk_q}; Path=/preview/{tid}/; HttpOnly; SameSite=Lax",
        )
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
    config_operativa.exigir_base_vigente()  # I16-5.1: nunca SQLite por descuido si la instalación declara otra base
    sync_gcs_sqlite = (
        (os.getenv("OR27_SQLITE_GCS_SYNC") or "").strip() == "1"
        and not db.es_postgres()
    )
    if sync_gcs_sqlite:
        from .almacen import sqlite_gcs_sync

        await asyncio.to_thread(sqlite_gcs_sync.ejecutar_registrando, "pull", sqlite_gcs_sync.sincronizar_todos_desde_gcs, db.DB.parent)
    await asyncio.to_thread(_inicializar_almacenes_startup)
    num_workers = max(1, min(16, int(os.getenv("OR27_QUEUE_WORKERS") or "2")))
    despachador = cola.DespachadorDurable(ejecutar, workers=num_workers)
    despachador.iniciar()
    fin_gates = cumplimiento.iniciar_vigilante_gates()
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
        fin_gates.set()
        despachador.detener()
        if sync_gcs_sqlite:
            from .almacen import sqlite_gcs_sync

            await asyncio.to_thread(sqlite_gcs_sync.ejecutar_registrando, "push", sqlite_gcs_sync.respaldar_todos_a_gcs, db.DB.parent)


app = FastAPI(title="OR27", version=__version__, lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
router_tareas = APIRouter(tags=["tareas"], dependencies=[Depends(verificar_acceso_router)])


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
        if request.state.virtual_key is None and not request.state.admin_token_ok:
            return JSONResponse(
                {"detail": "Autenticación positiva requerida por OR27_REQUIRE_AUTH=1 (Virtual API Key o Admin Token)."},
                status_code=401,
            )

    es_mutacion = request.method in ("POST", "PUT", "DELETE", "PATCH")
    es_stream = ruta_req.endswith("/stream")
    if es_mutacion and ruta_req.startswith("/api/"):
        from . import seguridad_azure

        hdr_ar_hmac = (request.headers.get("x-or27-anti-recursion-hmac") or "").strip()
        hdr_sub = (request.headers.get("x-or27-subagente-interno") or request.headers.get("x-or27-subagent-internal") or "").strip()
        env_ar_hmac = (os.getenv("OR27_ANTI_RECURSION_HMAC") or "").strip()
        env_sub = (os.getenv("OR27_SUBAGENTE_INTERNO") or "").strip()
        if (
            hdr_sub == "1"
            or env_sub == "1"
            or bool(hdr_ar_hmac)
            or (env_ar_hmac and seguridad_azure.verificar_token_anti_recursion_hmac(env_ar_hmac))
        ):
            msg_ar = "Bloqueo anti-recursión HMAC Zero-Trust de OR27: los subagentes internos no pueden ejecutar mutaciones en /api/*."
            cuerpo_ar = (
                {"jsonrpc": "2.0", "id": None, "error": {"code": -32001, "message": msg_ar}, "detail": msg_ar}
                if ruta_req in ("/api/mcp", "/api/acp")
                else {"detail": msg_ar}
            )
            return JSONResponse(cuerpo_ar, status_code=403)
        if (
            proveedores.subagentes_en_vuelo() > 0
            and request.state.virtual_key is None
            and not request.state.admin_token_ok
            and not (_es_contexto_navegador(request) and _token_valido(request.headers.get(CSRF_HEADER)))
        ):
            msg_ar2 = "Bloqueo anti-recursión Zero-Trust de OR27: mutación loopback sin sesión ni credencial externa rechazada mientras hay un subagente CLI en ejecución."
            cuerpo_ar2 = (
                {"jsonrpc": "2.0", "id": None, "error": {"code": -32001, "message": msg_ar2}, "detail": msg_ar2}
                if ruta_req in ("/api/mcp", "/api/acp")
                else {"detail": msg_ar2}
            )
            return JSONResponse(cuerpo_ar2, status_code=403)
    if es_stream and "token" in request.query_params:
        return JSONResponse(
            {"detail": "El parámetro ?token= en URL está deshabilitado por seguridad; usa cookie HttpOnly o cabecera X-OR27-Token."},
            status_code=403,
        )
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
        tok = request.headers.get(CSRF_HEADER) or request.cookies.get(CSRF_COOKIE)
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
    else:
        response.headers.setdefault("Content-Security-Policy", CSP_INTERFAZ_PRINCIPAL)
        response.headers.setdefault("Referrer-Policy", "same-origin")
    # I16-2.1: la cookie de sesión solo viaja a la página local; también se renueva si el navegador trae una ya rotada
    cookie_vieja = request.cookies.get(CSRF_COOKIE)
    renovar_cookie = bool(cookie_vieja) and cookie_vieja != token_csrf_actual() and _token_valido(cookie_vieja)
    if (
        (ruta_req in ("/", "/api/sesion") or renovar_cookie)
        and (_es_navegador_mismo_origen(request) or request.state.admin_token_ok)
        and ((os.getenv("OR27_REQUIRE_AUTH") or "").strip() != "1" or request.state.admin_token_ok)
    ):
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
    presupuesto_max_usd: float | None = Field(default=None, gt=0, le=float(finops.valor_catalogo("presupuestos_defecto", "tarea_max_api_usd_limite")))
    perfil_mcp: Literal["P0", "P1", "P2", "P3"] = "P0"
    auditoria_profunda: bool = False
    usar_consenso: bool = False


class ResolucionGate(BaseModel):
    decision: Literal["aprobar", "rechazar"]
    comentario: str = Field(default="", max_length=1000)


class SolicitudDrive(BaseModel):
    ruta: str = Field(default="", max_length=180)
    carpeta_id: str = Field(default="", max_length=128)
    convertir_workspace: bool = False


def validar_solicitud(mensaje, preferencia):
    mensaje = (mensaje or "").strip()
    if not 3 <= len(mensaje) <= 24000 or "\0" in mensaje:
        raise HTTPException(400, "Describe la tarea en 3 a 24 000 caracteres.")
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


@router_tareas.get("/api/tareas/{tid}/otel")
def traza_otel(tid: str):
    tarea(tid)
    return observabilidad.exportar_otlp_json(tid)


@router_tareas.post("/api/tareas/{tid}/otel/exportar-gcp")
def exportar_otel_gcp(tid: str):
    tarea(tid)
    return observabilidad.exportar_a_cloud_trace_y_monitoring(tid)


@router_tareas.get("/api/tareas/{tid}/integridad-auditoria")
def integridad_auditoria(tid: str):
    tarea(tid)
    return cumplimiento.verificar_integridad_event_log(tid)


@router_tareas.post("/api/tareas/{tid}/auditoria-profunda")
def ejecutar_g2_plus_tarea(tid: str):
    t = tarea(tid)
    archivos_act = turnos.proyecto_actual(t)
    rep_sec = verificacion_seguridad_codigo.escanear_seguridad_entregables(archivos_act)
    rep_quad = auditoria_cloud_codigo.ejecutar_auditoria_cuadruple(archivos_act)
    t["flujo"]["g2_sec"] = rep_sec
    t["flujo"]["g2_plus_quadruple"] = rep_quad
    db.actualizar(t)
    return {"task_id": tid, "g2_sec": rep_sec, "g2_plus_quadruple": rep_quad}


@router_tareas.post("/api/tareas/{tid}/verificar-ui")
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
        expected_task_id=tid,
    )
    t["flujo"]["g2_ui"] = rep_ui
    db.actualizar(t)
    return rep_ui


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
    tok_est = finops.estimar_tokens_texto((mensaje or "")[:24000]) + 512
    if vk:
        scope = f"vk:{vk['id']}"
        rpm_lim = int(vk["rpm_limit"])
        tpm_lim = int(vk["tpm_limit"])
    else:
        scope = "tenant:personal"
        rpm_lim = int(os.getenv("OR27_LOCAL_RPM_LIMIT") or finops.valor_catalogo("gobierno_claves_defecto", "local_rpm_limit"))
        tpm_lim = int(os.getenv("OR27_LOCAL_TPM_LIMIT") or finops.valor_catalogo("gobierno_claves_defecto", "local_tpm_limit"))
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
    usar_consenso: bool = False,
) -> None:
    if (
        not vk
        and not modo_finops
        and presupuesto_max_usd is None
        and perfil_mcp == "P0"
        and not auditoria_profunda
        and not usar_consenso
    ):
        return
    t_creada = db.obtener(tid)
    if perfil_mcp and perfil_mcp in perfiles_mcp.PERFILES_MCP_VALIDOS:
        t_creada["flujo"]["perfil_mcp"] = perfil_mcp
    if auditoria_profunda:
        t_creada["flujo"]["auditoria_profunda"] = True
    if usar_consenso:
        t_creada["flujo"]["consenso_frontera"] = True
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


@router_tareas.get("/api/tareas/{tid}/exportar-atif")
def tarea_exportar_atif_endpoint(tid: str):
    tarea(tid)
    try:
        return memoria_episodica.exportar_trayectoria_atif_v17(tid)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


def tarea(tid):
    try:
        t = db.obtener(tid)
    except KeyError:
        raise HTTPException(404, "No se encontró la tarea.")
    _exigir_acceso_tenant_objeto(t.get("flujo"))
    return t


_MSG_TRABAJO_ACTIVO = (
    "La tarea todavía tiene una ejecución en curso o en cola; espera a que termine antes de pedir otra."
)


def exigir_sin_trabajo_activo(tid: str) -> None:
    """Primera mitad de la admisión: se llama antes de modificar la tarea (I16-3.1)."""
    if cola.tiene_trabajo_activo(tid):
        raise HTTPException(409, _MSG_TRABAJO_ACTIVO)


def admitir_trabajo(tid: str, motivo: str = "") -> dict:
    """Única puerta por la que una tarea recibe un job (I16-3.1): comprobación e inserción atómicas en la base."""
    t = db.obtener(tid)
    turno = db.turno_actual(t)
    gen = int(t.get("generation", 0) or 0)
    try:
        cola.encolar_trabajo(tid, turno=turno, idempotency_key=f"{tid}:t{turno}:g{gen}", exclusivo=True)
    except cola.TrabajoYaActivo:
        raise HTTPException(409, _MSG_TRABAJO_ACTIVO) from None
    despachador = getattr(app.state, "despachador", None)
    if despachador is not None:
        despachador.despertar()
    return {"id": tid}


def encolar(tid):
    return admitir_trabajo(tid)


@router_tareas.get("/api/tareas")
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


@router_tareas.post("/api/tareas")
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
        usar_consenso=body.usar_consenso,
    )
    return encolar(tid)


@router_tareas.post("/api/audio")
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


@router_tareas.post("/api/tareas/universal")
def crear_universal(
    request: Request,
    mensaje: str = Form(...),
    preferencia: str = Form(""),
    modo: str = Form("auto"),
    carril: str = Form("auto"),
    modo_finops: str = Form(""),
    perfil_mcp: str = Form("P0"),
    auditoria_profunda: str = Form("0"),
    usar_consenso: str = Form("0"),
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
    if carril not in CARRILES_CANONICOS:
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
        usar_consenso=usar_consenso.strip() in ("1", "true", "True"),
    )
    return encolar(tid)


def reanudable(t):
    return t["status"] in ("interrumpida", "error") and t["flujo"].get("version") in (2, 3, 4)


@router_tareas.get("/api/tareas/{tid}")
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
    _enriquecer_urls_preview_con_ticket(tid, t["flujo"])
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


@router_tareas.get("/api/tareas/{tid}/archivo/{path:path}")
def descarga(tid: str, path: str):
    file = archivo_revisado(tid, path)
    return FileResponse(file, filename=file.name, media_type="application/octet-stream")


@router_tareas.get("/api/tareas/{tid}/evidencias/{turno}/{ronda}/{origen}/{path:path}")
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


@router_tareas.get("/api/tareas/{tid}/imagen")
def vista(tid: str):
    if tarea(tid)["flujo"].get("modo") != "imagen":
        raise HTTPException(404, "La tarea no tiene una vista de imagen.")
    return FileResponse(archivo_revisado(tid, "imagen.png"), media_type="image/png")


@router_tareas.post("/api/tareas/{tid}/mensajes")
def continuar(request: Request, tid: str, body: Solicitud):
    vk = _resolver_contexto_clave_virtual(request, preferencia_modelo=body.preferencia)
    _aplicar_cuota_rpm_tpm(vk, body.mensaje)
    with lock:
        t = tarea(tid)
        if t["status"] in ("pendiente", "ejecutando"):
            raise HTTPException(409, "Espera a que termine el turno actual.")
        if t["status"] == "esperando_aprobacion":
            raise HTTPException(409, "La tarea espera una aprobación humana; resuélvela antes de enviar otro mensaje.")
        exigir_sin_trabajo_activo(tid)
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
        if body.usar_consenso:
            t_nt = db.obtener(tid)
            t_nt["flujo"]["consenso_frontera"] = True
            db.actualizar(t_nt)
        return encolar(tid)


@router_tareas.get("/api/tareas/{tid}/turnos/{turno}")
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


@router_tareas.get("/api/tareas/{tid}/turnos/{turno}/archivo/{path:path}")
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


@router_tareas.get("/api/tareas/{tid}/eventos")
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


@router_tareas.get("/api/tareas/{tid}/stream")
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


@router_tareas.post("/api/tareas/{tid}/gates/{gate_id}", dependencies=[Depends(exigir_rol_admin)])
def resolver_gate(request: Request, tid: str, gate_id: str, body: ResolucionGate):
    _exigir_admin_local(request)
    tarea(tid)
    cumplimiento.esperar_cierre_de_pausa(tid)
    with lock:
        try:
            res = cumplimiento.resolver_gate_humano(tid, gate_id, body.decision, body.comentario)
        except cumplimiento.GateNoResoluble as exc:
            raise HTTPException(409, str(exc)) from None
        if res.pop("reanudar"):
            encolar(tid)
        return res


@router_tareas.post("/api/tareas/{tid}/archivar-drive")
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


@router_tareas.post("/api/tareas/{tid}/cancelar")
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


@router_tareas.post("/api/tareas/{tid}/reanudar")
def reanudar(tid: str):
    t_pre = tarea(tid)
    if t_pre["status"] == "error" and cola.tiene_trabajo_activo(tid):
        # El handler ya persistió status='error'; dar margen breve para que DespachadorDurable cierre el registro en jobs
        fin_espera = time.monotonic() + 0.5
        while time.monotonic() < fin_espera and cola.tiene_trabajo_activo(tid):
            time.sleep(0.01)
    with lock:
        t = tarea(tid)
        if not reanudable(t):
            raise HTTPException(409, "Esta tarea no tiene una ejecución pendiente que reanudar.")
        if cola.tiene_trabajo_activo(tid):
            raise HTTPException(
                409,
                "El worker anterior aún está liberando su ejecución tras cancelar; espera a que finalice antes de reanudar.",
            )
        db.actualizar(t, status="pendiente", stage="Reanudación en espera", error="")
        return encolar(tid)


@router_tareas.post("/api/tareas/{tid}/reiniciar")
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


@router_tareas.get("/api/tareas/{tid}/preview")
def obtener_estado_preview(tid: str):
    t = detalle(tid)
    return {
        "id": tid,
        "previsualizable": t["previsualizable"],
        "tipo": t["tipo_preview"],
        "preview": (t.get("flujo") or {}).get("preview"),
    }


@router_tareas.post("/api/tareas/{tid}/preview")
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
        _enriquecer_urls_preview_con_ticket(tid, t_act["flujo"])
        return dict(t_act["flujo"]["preview"])


@router_tareas.delete("/api/tareas/{tid}/preview")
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


# Montaje modular de todos los APIRouter por dominio con Depends(verificar_acceso_router) obligatorio (U-7.1 · ADR-047)
from .api import (
    conectores as _api_conectores,
    empresas as _api_empresas,
    gobierno as _api_gobierno,
    protocolos as _api_protocolos,
    salud_finops as _api_salud_finops,
)

ROUTERS_DOMINIO = (
    router_tareas,
    _api_salud_finops.router,
    _api_gobierno.router,
    _api_gobierno.router_evaluacion,
    _api_conectores.router,
    _api_empresas.router,
    _api_protocolos.router,
)

# I16-2.6: `#empresas` no aísla por tenant, así que todo `/api/empresas/*` es exclusivo del rol admin.
# Se aplica aquí, al montar el router, sin editar el módulo congelado.
ROUTERS_SOLO_ADMIN = (_api_empresas.router,)

for _r_dom in ROUTERS_DOMINIO:
    app.include_router(_r_dom, dependencies=[Depends(exigir_rol_admin)] if _r_dom in ROUTERS_SOLO_ADMIN else None)

# Re-exportar manejadores para retrocompatibilidad con suites que invocan `server.<handler>` directamente
sesion = _api_salud_finops.sesion
salud = _api_salud_finops.salud
capacidades = _api_salud_finops.capacidades
inventario = _api_salud_finops.inventario
ficha = _api_salud_finops.ficha
finops_conciliar = _api_salud_finops.finops_conciliar
finops_resumen = _api_salud_finops.finops_resumen
finops_actualizar_modo = _api_salud_finops.finops_actualizar_modo
finops_showback = _api_salud_finops.finops_showback
obtener_estado_code_agent = _api_salud_finops.obtener_estado_code_agent
ejecutar_code_agent_endpoint = _api_salud_finops.ejecutar_code_agent_endpoint
gobierno_listar_claves = _api_gobierno.gobierno_listar_claves
gobierno_emitir_clave = _api_gobierno.gobierno_emitir_clave
gobierno_rotar_clave = _api_gobierno.gobierno_rotar_clave
gobierno_revocar_clave = _api_gobierno.gobierno_revocar_clave
gobierno_auditar_gcp_keys = _api_gobierno.gobierno_auditar_gcp_keys
gobierno_auditoria_forense = _api_gobierno.gobierno_auditoria_forense
gepa_estado_rapido_endpoint = _api_gobierno.gepa_estado_rapido_endpoint
gepa_evolucionar_endpoint = _api_gobierno.gepa_evolucionar_endpoint
mcp_or27_estado_endpoint = _api_protocolos.mcp_or27_estado_endpoint
mcp_or27_clientes_endpoint = _api_protocolos.mcp_or27_clientes_endpoint
mcp_or27_descubrimiento_get = _api_protocolos.mcp_or27_descubrimiento_get
mcp_or27_streamable_http_endpoint = _api_protocolos.mcp_or27_streamable_http_endpoint
acp_or27_descubrimiento_get = _api_protocolos.acp_or27_descubrimiento_get
acp_or27_http_endpoint = _api_protocolos.acp_or27_http_endpoint
