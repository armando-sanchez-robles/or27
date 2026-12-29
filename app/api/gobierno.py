"""Router de dominio: Gobierno de Virtual API Keys (`or27_vk_*`), Auditoría Forense y Pre-Filtro GEPA (U-7.1 · ADR-047)."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .. import gobierno_claves
from .dependencias import exigir_rol_admin, verificar_acceso_router

router = APIRouter(
    prefix="/api/gobierno",
    tags=["gobierno"],
    dependencies=[Depends(verificar_acceso_router), Depends(exigir_rol_admin)],
)

router_evaluacion = APIRouter(
    prefix="/api/evaluacion",
    tags=["evaluacion"],
    dependencies=[Depends(verificar_acceso_router), Depends(exigir_rol_admin)],
)


# Los límites admitidos al emitir una clave viven en el catálogo (gobierno_claves_defecto).
_LIMITES_CLAVE = gobierno_claves.limites_clave()


class EmisionClaveVirtualSolicitud(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    tenant_id: str = Field(min_length=2, max_length=80)
    allowed_models: list[str] = Field(default_factory=list, max_length=50)
    rpm_limit: int | None = Field(default=None, ge=_LIMITES_CLAVE["rpm_limit_min"], le=_LIMITES_CLAVE["rpm_limit_max"])
    tpm_limit: int | None = Field(default=None, ge=_LIMITES_CLAVE["tpm_limit_min"], le=_LIMITES_CLAVE["tpm_limit_max"])
    max_daily_usd: float | None = Field(default=None, gt=0, le=_LIMITES_CLAVE["max_daily_usd_max"])
    modo_finops: Literal["simulacion_paralela", "aplicacion_activa"] = "simulacion_paralela"
    ttl_dias: float | None = Field(default=90.0, gt=0, le=3650)


class RotacionClaveVirtualSolicitud(BaseModel):
    ventana_gracia_s: float = Field(default=3600.0, ge=0, le=604800)
    ttl_dias: float | None = Field(default=90.0, gt=0, le=3650)


class GepaEvolucionSolicitud(BaseModel):
    plantilla_clave: str = Field(default="productor", max_length=48)
    trazas_fallo: list[dict] | None = None
    generar_script_kaggle: bool = True


def _rotada(request: Request, respuesta):
    from .salud_finops import _con_sesion_rotada

    return _con_sesion_rotada(request, respuesta)


@router.get("/claves")
def gobierno_listar_claves(request: Request, tenant_id: str = ""):
    return {"claves": gobierno_claves.listar_claves_virtuales(tenant_id=tenant_id)}


@router.post("/claves")
def gobierno_emitir_clave(request: Request, body: EmisionClaveVirtualSolicitud):
    try:
        return _rotada(request, gobierno_claves.emitir_clave_virtual(
            nombre=body.nombre,
            tenant_id=body.tenant_id,
            allowed_models=body.allowed_models,
            rpm_limit=body.rpm_limit,
            tpm_limit=body.tpm_limit,
            max_daily_usd=body.max_daily_usd,
            modo_finops=body.modo_finops,
            ttl_dias=body.ttl_dias,
        ))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/claves/{key_id}/rotar")
def gobierno_rotar_clave(request: Request, key_id: str, body: RotacionClaveVirtualSolicitud):
    try:
        return _rotada(request, gobierno_claves.rotar_clave_virtual(
            key_id,
            ventana_gracia_s=body.ventana_gracia_s,
            ttl_dias=body.ttl_dias,
        ))
    except KeyError as exc:
        raise HTTPException(404, "Virtual API Key no encontrada.") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.delete("/claves/{key_id}")
def gobierno_revocar_clave(request: Request, key_id: str):
    try:
        return _rotada(request, gobierno_claves.revocar_clave_virtual(key_id))
    except KeyError as exc:
        raise HTTPException(404, "Virtual API Key no encontrada.") from exc


@router.get("/gcp-api-keys")
def gobierno_auditar_gcp_keys(request: Request):
    return gobierno_claves.auditar_gcp_api_keys()


@router.get("/auditoria")
def gobierno_auditoria_forense(
    request: Request,
    tenant_id: str = "",
    outcome: Literal["", "allow", "deny"] = "",
    limite: int = 50,
    cloud_logs: bool = False,
):
    return gobierno_claves.auditoria_forense_credenciales(
        tenant_id=tenant_id,
        outcome=outcome,
        limite=max(1, min(200, int(limite))),
        incluir_cloud_audit_logs=bool(cloud_logs),
    )


@router_evaluacion.get("/gepa")
def gepa_estado_rapido_endpoint(plantilla_clave: str = "productor"):
    from evaluacion import optimizar_prompts_gepa

    try:
        return optimizar_prompts_gepa.ejecutar_ciclo_gepa(
            plantilla_clave=plantilla_clave,
            generar_script_kaggle=True,
        )
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@router_evaluacion.post("/gepa/evolucionar")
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
