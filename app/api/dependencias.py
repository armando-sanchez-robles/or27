"""Dependencias transversales `Depends(...)` de autenticación, CSRF, aislamiento multi-tenant y rol `admin` para `APIRouter` (U-7.1 · ADR-047).

Garantiza por construcción que ningún endpoint añadido a un router de dominio pueda omitir la verificación de credenciales,
el escudo anti-CSRF de navegador ni la vinculación de contexto `Virtual API Key` (`tenant_id`).
"""
from __future__ import annotations

import os
from fastapi import HTTPException, Request

from .. import gobierno_claves


def verificar_acceso_router(request: Request) -> dict | None:
    """Dependencia obligatoria en todos los `APIRouter` de `/api/*` (defensa en profundidad junto al middleware HTTP)."""
    from .. import server as _srv

    vk = getattr(request.state, "virtual_key", None)
    admin_ok = bool(getattr(request.state, "admin_token_ok", False)) or _srv._token_admin_valido(request)
    request.state.admin_token_ok = admin_ok

    if vk is None:
        raw_vk = gobierno_claves.extraer_clave_virtual_headers(request.headers)
        if raw_vk:
            origen_ip = request.client.host if request.client else "api"
            try:
                vk = gobierno_claves.autenticar_clave_virtual(
                    raw_vk,
                    recurso=request.url.path,
                    origen=origen_ip,
                )
                request.state.virtual_key = vk
            except gobierno_claves.ErrorGobiernoClave as exc:
                raise HTTPException(exc.codigo_http, str(exc)) from exc

    if (os.getenv("OR27_REQUIRE_AUTH") or "").strip() == "1":
        tiene_csrf = _srv._token_valido(
            request.headers.get(_srv.CSRF_HEADER) or request.cookies.get(_srv.CSRF_COOKIE)
        )
        if vk is None and not admin_ok and not tiene_csrf:
            raise HTTPException(
                401,
                "Autenticación requerida por OR27_REQUIRE_AUTH=1 (Virtual API Key, Admin Token o sesión CSRF).",
            )

    if request.method in ("POST", "PUT", "DELETE", "PATCH") and _srv._es_contexto_navegador(request):
        if not _srv._token_valido(request.headers.get(_srv.CSRF_HEADER)):
            raise HTTPException(403, "Falta o es inválido el token anti-CSRF X-OR27-Token.")

    return vk


def exigir_rol_admin(request: Request) -> None:
    """Dependencia obligatoria para routers y rutas administrativas (`/api/gobierno/*`, `/api/finops/modo`, gates HITL/CEO)."""
    from .. import server as _srv

    _srv._exigir_admin_local(request)
