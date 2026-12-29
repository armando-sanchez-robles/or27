"""Router de dominio: Salud, Sesión, FinOps FOCUS 1.1, CodeAgent, Capacidades e Inventario (U-7.1 · ADR-047)."""
from __future__ import annotations

import copy
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from .. import (
    CARRILES_CANONICOS,
    ETIQUETAS_CARRILES_UI,
    audio,
    blender_estudio,
    cerebras_integracion,
    code_agent,
    config_operativa,
    cohere_integracion,
    deepgram_integracion,
    e2b_integracion,
    ejecucion,
    estado as db,
    estrategias,
    finanzas_publicas,
    finops,
    finops_conciliacion,
    fred_integracion,
    gcp_preview,
    groq_integracion,
    imagen,
    kaggle_integracion,
    mcp_servidor,
    memoria_episodica,
    modal_integracion,
    neon_integracion,
    nvidia_nim_integracion,
    observabilidad,
    tavily_integracion,
    tiingo_integracion,
    upstash_integracion,
    wolfram_integracion,
)
from ..proveedores import CATALOGO, RUTAS
from .dependencias import exigir_rol_admin, verificar_acceso_router

router = APIRouter(tags=["salud-finops"], dependencies=[Depends(verificar_acceso_router)])


def _limite_presupuesto(campo: str) -> float:
    """Máximo que la API acepta para un presupuesto; vive en el catálogo, no aquí."""
    return float(finops.valor_catalogo("presupuestos_defecto", campo))


class PoliticaFinOpsSolicitud(BaseModel):
    modo_finops: Literal["simulacion_paralela", "aplicacion_activa"] | None = None
    tarea_max_api_usd: float | None = Field(default=None, gt=0, le=_limite_presupuesto("tarea_max_api_usd_limite"))
    diario_proyecto_max_api_usd: float | None = Field(default=None, gt=0, le=_limite_presupuesto("diario_proyecto_max_api_usd_limite"))
    mensual_global_max_api_usd: float | None = Field(default=None, gt=0, le=_limite_presupuesto("mensual_global_max_api_usd_limite"))
    restablecer: bool = False


class CodeAgentEjecucionSolicitud(BaseModel):
    objetivo: str = Field(min_length=3, max_length=8000)
    insumos: dict = Field(default_factory=dict)
    codigo_python: str = Field(min_length=3, max_length=120000)
    carril_preferido: str = Field(default="auto", max_length=32)
    timeout_s: float = Field(default=25.0, ge=2.0, le=120.0)
    task_id: str = Field(default="", max_length=80)


@router.get("/api/sesion")
def sesion(request: Request = None):
    """Entrega la sesión local solo a la página de OR27 (o a quien presenta el token de administrador). I16-2.1.

    Una llamada cruda, o cualquier petición con Virtual API Key, recibe `csrf_token` vacío: el endpoint sigue sirviendo
    como sonda de disponibilidad, pero ya no es una vía para obtener sesión administrativa sin credencial.
    """
    from .. import server as _srv

    autorizado = request is not None and (
        _srv._es_navegador_mismo_origen(request) or bool(getattr(request.state, "admin_token_ok", False))
    )
    return {
        "csrf_token": _srv.token_csrf_actual() if autorizado else "",
        "telemetria": _srv._resumen_cloud_y_telemetria(),
    }


def _salud_auditoria() -> dict:
    """Custodia de la llave y retraso del ancla externa (I16-1.2/1.3). Sin red ni lecturas de la cadena."""
    from .. import ancla_remota, cumplimiento

    try:
        return {"proteccion_llave": cumplimiento.proteccion_llave_auditoria(), "ancla_remota": ancla_remota.estado_salud()}
    except Exception as exc:
        return {"error": type(exc).__name__}


@router.get("/api/salud")
def salud():
    return {
        **observabilidad.panel_salud(),
        "auditoria": _salud_auditoria(),
        "almacen": {**config_operativa.estado_almacen(), "directorio_sqlite": "" if db.es_postgres() else str(db.DB.parent)},
        "estrategias": estrategias.REGISTRO.listar(),
        "carriles_canonicos": list(CARRILES_CANONICOS),
        "etiquetas_carriles_ui": dict(ETIQUETAS_CARRILES_UI),
    }


@router.get("/api/code-agent/estado")
def obtener_estado_code_agent():
    return code_agent.estado_code_agent()


@router.post("/api/code-agent/ejecutar", dependencies=[Depends(exigir_rol_admin)])
def ejecutar_code_agent_endpoint(req: Request, body: CodeAgentEjecucionSolicitud):
    from .. import server as _srv

    if _srv._es_contexto_navegador(req) and not _srv._token_valido(req.headers.get(_srv.CSRF_HEADER)):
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


def _resolver_tenant_efectivo_finops(request: Request, tenant_id_solicitado: str) -> str:
    """Con una Virtual API Key de tenant (rol != 'admin'), restringe lecturas FinOps exclusivamente a su propio tenant (C5)."""
    vk = getattr(request.state, "virtual_key", None)
    pedido = (tenant_id_solicitado or "").strip()
    if vk is not None and str(vk.get("rol") or "tenant") != "admin":
        vk_tenant = str(vk.get("tenant_id") or "").strip()
        if pedido and pedido != vk_tenant:
            raise HTTPException(
                403,
                f"Aislamiento multi-tenant: la Virtual API Key del tenant {vk_tenant!r} no puede consultar datos de {pedido!r}.",
            )
        return vk_tenant
    return pedido


@router.get("/api/finops/conciliacion", dependencies=[Depends(exigir_rol_admin)])
def finops_conciliar(request: Request, dias: int = 30):
    return finops_conciliacion.conciliar_costos(dias=max(1, min(365, int(dias))))


@router.get("/api/finops/resumen")
def finops_resumen(request: Request, tenant_id: str = "", limite_tareas: int = 25):
    tenant_eff = _resolver_tenant_efectivo_finops(request, tenant_id)
    return finops.resumen_tablero_finops(tenant_id=tenant_eff, limite_tareas=max(1, min(200, int(limite_tareas))))


@router.post("/api/finops/modo", dependencies=[Depends(exigir_rol_admin)])
def finops_actualizar_modo(request: Request, body: PoliticaFinOpsSolicitud):
    if body.restablecer:
        return _con_sesion_rotada(request, finops.restablecer_politica_finops())
    return _con_sesion_rotada(request, finops.configurar_politica_finops(
        modo_finops=body.modo_finops,
        tarea_max_api_usd=body.tarea_max_api_usd,
        diario_proyecto_max_api_usd=body.diario_proyecto_max_api_usd,
        mensual_global_max_api_usd=body.mensual_global_max_api_usd,
    ))


def _con_sesion_rotada(request: Request, respuesta):
    """Tras una operación administrativa sensible hecha con la sesión local, rota el token y entrega el nuevo (S12)."""
    from .. import server as _srv

    if isinstance(respuesta, dict) and _srv._es_navegador_mismo_origen(request):
        respuesta = {**respuesta, "csrf_token": _srv.rotar_token_csrf_sesion()}
    return respuesta


@router.get("/api/finops/showback")
def finops_showback(request: Request, formato: Literal["json", "csv"] = "json", dias: int = 30, tenant_id: str = ""):
    tenant_eff = _resolver_tenant_efectivo_finops(request, tenant_id)
    salida = finops.generar_showback_focus(
        dias=max(1, min(365, int(dias))),
        tenant_id=tenant_eff,
        formato=formato,
    )
    if formato == "csv":
        return Response(
            content=str(salida),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="or27-finops-showback-focus.csv"'},
        )
    return salida


@router.get("/api/capacidades")
def capacidades():
    from .. import server as _srv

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
        carriles_canonicos=list(CARRILES_CANONICOS),
        etiquetas_carriles_ui=dict(ETIQUETAS_CARRILES_UI),
        preview_origin=f"http://127.0.0.1:{gcp_preview.puerto_preview_local()}",
        cloud=_srv._resumen_cloud_y_telemetria(),
    )


@router.get("/api/inventario")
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
    return {"fecha": "2026-12-27", "interfaces": interfaces}


@router.get("/api/fichas/{ficha}")
def ficha(ficha: str):
    if ficha not in {f for c in CATALOGO.values() for f in (c["ficha"], c.get("pruebas_v3")) if f}:
        raise HTTPException(404, "Ficha desconocida.")
    return FileResponse(db.ROOT / "inventario" / (ficha + ".md"), media_type="text/plain")
