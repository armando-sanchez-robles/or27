"""Router de dominio: Gemelos Organizacionales y Estudios Digitales Vivos (`#empresas` · U-7.1 · ADR-047)."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from .. import empresas_academia, empresas_gemelas
from .dependencias import exigir_rol_admin, verificar_acceso_router

router = APIRouter(prefix="/api/empresas", tags=["empresas-gemelas"], dependencies=[Depends(verificar_acceso_router)])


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


@router.get("")
def empresas_listar_endpoint():
    return {"empresas": empresas_gemelas.listar_empresas_gemelas()}


@router.post("")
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


@router.get("/corridas")
def empresas_corridas_listar_endpoint(empresa_id: str = "", limite: int = 25):
    return {"corridas": empresas_gemelas.listar_corridas_empresa(empresa_id=empresa_id, limite=limite)}


@router.post("/corridas")
def empresas_corridas_iniciar_endpoint(request: Request, body: IniciarCorridaEmpresaSolicitud):
    from .. import server as _srv

    vk = _srv._resolver_contexto_clave_virtual(request)
    _srv._aplicar_cuota_rpm_tpm(vk, body.objetivo)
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


@router.get("/corridas/{corrida_id}")
def empresas_corrida_detalle_endpoint(corrida_id: str):
    try:
        return empresas_gemelas.obtener_corrida_empresa(corrida_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/corridas/{corrida_id}/reanudar")
def empresas_reanudar_corrida_endpoint(corrida_id: str, sincrono: bool = False):
    try:
        return empresas_gemelas.reanudar_corrida_empresa(corrida_id, ejecutar_en_hilo=not bool(sincrono))
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except (ValueError, empresas_gemelas.ErrorEmpresaGemela) as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/corridas/{corrida_id}/ceo", dependencies=[Depends(exigir_rol_admin)])
def empresas_resolver_silla_ceo_endpoint(request: Request, corrida_id: str, body: DecisionSillaCeoSolicitud):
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


@router.post("/corridas/{corrida_id}/promover-hub")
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


@router.post("/corridas/{corrida_id}/siguiente-episodio")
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


@router.get("/{empresa_id}")
def empresas_detalle_endpoint(empresa_id: str):
    try:
        return empresas_gemelas.obtener_empresa_gemela(empresa_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/{empresa_id}/biblioteca")
def empresas_biblioteca_endpoint(empresa_id: str, departamento_id: str = ""):
    return {"obras": empresas_academia.listar_estanteria_empresa(empresa_id, departamento_id=departamento_id)}


@router.post("/{empresa_id}/departamentos/{departamento_id}/cosechar")
def empresas_cosechar_literatura_endpoint(
    empresa_id: str,
    departamento_id: str,
    body: CosecharLiteraturaDeptoSolicitud,
):
    try:
        emp = empresas_gemelas.obtener_empresa_gemela(empresa_id)
        dep = next((d for d in emp.get("departamentos", []) if d["id"] == departamento_id), None)
        if dep is None:
            raise HTTPException(404, "Departamento no encontrado en esta empresa gemela.")
        consulta = (body.consulta_especialidad or dep.get("consulta_academia") or emp["nombre"]).strip()
        return empresas_academia.cosechar_literatura_departamento(
            empresa_id=empresa_id,
            departamento_id=departamento_id,
            consulta_especialidad=consulta,
            max_papers=body.max_papers,
            max_libros=body.max_libros,
        )
    except empresas_academia.ErrorSeguridadAcademia as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/{empresa_id}/departamentos/{departamento_id}/subir-libro")
def empresas_subir_libro_usuario_endpoint(
    empresa_id: str,
    departamento_id: str,
    archivo: UploadFile = File(...),
    titulo: str = Form(""),
    autores: str = Form(""),
):
    from .. import server as _srv

    try:
        emp = empresas_gemelas.obtener_empresa_gemela(empresa_id)
        if not any(d["id"] == departamento_id for d in emp.get("departamentos", [])):
            raise HTTPException(404, "Departamento no encontrado.")
        datos = _srv._leer_upload_streaming(archivo, empresas_academia.MAX_BYTES_LIBRO_USUARIO)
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
