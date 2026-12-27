"""Router de dominio: Protocolos Agénticos Externos MCP Streamable HTTP (`2025-03-26`) y ACP v1 (U-7.1 · U-7.8 · ADR-047)."""
from __future__ import annotations

import asyncio
import json
import os

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from .. import mcp_servidor, proveedores
from .dependencias import verificar_acceso_router

router = APIRouter(tags=["protocolos-mcp-acp"], dependencies=[Depends(verificar_acceso_router)])


def _verificar_anti_recursion_http_mcp_acp(request: Request, vk: dict | None) -> JSONResponse | None:
    if (request.headers.get("x-or27-subagente-interno") or "").strip() == "1" or (
        os.getenv("OR27_SUBAGENTE_INTERNO") or ""
    ).strip() == "1" or (os.getenv("OR27_ANTI_RECURSION_TOKEN") or "").strip():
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


@router.get("/api/mcp/estado")
def mcp_or27_estado_endpoint():
    return mcp_servidor.estado_servidor_mcp()


@router.get("/api/mcp/clientes")
def mcp_or27_clientes_endpoint(request: Request):
    base = str(request.base_url).rstrip("/")
    try:
        return mcp_servidor.generar_configuraciones_clientes_mcp(api_url=base)
    except PermissionError:
        return mcp_servidor.generar_configuraciones_clientes_mcp()


@router.get("/api/mcp")
async def mcp_or27_descubrimiento_get(request: Request, keepalive: int = 0):
    """MCP Streamable HTTP (`2025-03-26` · U-7.8): abre canal SSE si `Accept: text/event-stream` o devuelve `405` (discovery en `/api/mcp/estado`)."""
    from .. import server as _srv

    vk = _srv._resolver_contexto_clave_virtual(request)
    bloqueo_rec = _verificar_anti_recursion_http_mcp_acp(request, vk)
    if bloqueo_rec is not None:
        return bloqueo_rec
    if vk is None and (os.getenv("OR27_MCP_REQUIRE_VIRTUAL_KEY") or "").strip() == "1":
        raise HTTPException(
            401,
            "Este endpoint MCP exige una Virtual API Key válida (Authorization: Bearer or27_vk_...).",
        )
    accept = (request.headers.get("accept") or "").casefold()
    if "text/event-stream" not in accept:
        return JSONResponse(
            {
                "detail": (
                    "MCP Streamable HTTP (2025-03-26): usa POST /api/mcp para mensajes JSON-RPC 2.0, "
                    "GET /api/mcp con Accept: text/event-stream para notificaciones SSE, "
                    "o GET /api/mcp/estado para metadatos de descubrimiento."
                ),
                "discovery_endpoint": "/api/mcp/estado",
            },
            status_code=405,
            headers={"Allow": "POST, GET"},
        )

    es_testclient = (request.headers.get("user-agent") or "").casefold().startswith("testclient")

    async def _sse_mcp():
        yield ": or27-mcp streamable-http 2025-03-26 connected\n\n"
        if not keepalive or es_testclient:
            return
        while not await request.is_disconnected():
            await asyncio.sleep(15.0)
            yield ": heartbeat\n\n"

    return StreamingResponse(
        _sse_mcp(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


@router.post("/api/mcp")
async def mcp_or27_streamable_http_endpoint(request: Request):
    """Transporte MCP Streamable HTTP JSON-RPC 2.0 con polling `wait_seconds` asíncrono no bloqueante (`U-7.8`)."""
    from .. import server as _srv

    vk = _srv._resolver_contexto_clave_virtual(request)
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

    _srv._aplicar_cuota_rpm_tpm(vk, cuerpo_raw[:4000].decode("utf-8", errors="ignore"))
    puente = mcp_servidor.PuenteControlOR27(modo_backend="direct", contexto_vk_preautenticado=vk)
    respuesta = await mcp_servidor.manejar_lote_o_mensaje_mcp_async(payload, puente=puente)
    if respuesta is None:
        return Response(status_code=202)
    return JSONResponse(respuesta)


@router.get("/api/acp")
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


@router.post("/api/acp")
async def acp_or27_http_endpoint(request: Request):
    """Transporte HTTP JSON-RPC 2.0 para Agent Client Protocol (ACP) autenticable con Virtual API Keys (`or27_vk_*`)."""
    from .. import server as _srv

    vk = _srv._resolver_contexto_clave_virtual(request)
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

    _srv._aplicar_cuota_rpm_tpm(vk, cuerpo_raw[:4000].decode("utf-8", errors="ignore"))
    puente = mcp_servidor.PuenteControlOR27(modo_backend="direct", contexto_vk_preautenticado=vk)
    respuesta = await asyncio.to_thread(mcp_servidor.manejar_lote_o_mensaje_acp, payload, puente=puente)
    if respuesta is None:
        return Response(status_code=202)
    return JSONResponse(respuesta)
