"""Router de dominio: Conectores Cloud, Sandboxes Especializados, Finanzas, Blender 5.2 y Memoria Episódica (U-7.1 · ADR-047)."""
from __future__ import annotations

import base64
import hashlib
from pathlib import Path
import tempfile
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .. import (
    audio,
    axion_physical_ai,
    blender_estudio,
    cerebras_integracion,
    cohere_integracion,
    compuertas,
    deepgram_integracion,
    e2b_integracion,
    finanzas_publicas,
    fred_integracion,
    groq_integracion,
    kaggle_integracion,
    lyria_integracion,
    memoria_episodica,
    modal_integracion,
    neon_integracion,
    nvidia_nim_integracion,
    osv_sca,
    seguridad_llm,
    tavily_integracion,
    tiingo_integracion,
    upstash_integracion,
    wolfram_integracion,
)
from .dependencias import exigir_rol_admin, verificar_acceso_router


def _aplicar_gobierno_vk_conector(request: Request, response: Response) -> None:
    """Aplica rpm_limit/tpm_limit y max_daily_usd de la Virtual API Key también en endpoints de conectores (C5).

    El 429 por RPM/TPM protege de abuso y vale en cualquier modo. El tope en
    dinero depende del modo FinOps (`finops.evaluar_tope_diario_clave`): en
    `simulacion_paralela` avisa en la cabecera `X-OR27-FinOps-Aviso` y deja
    pasar; solo `aplicacion_activa` responde 429.
    """
    vk = getattr(request.state, "virtual_key", None)
    if vk is None:
        return
    from .. import finops, server as _srv

    _srv._aplicar_cuota_rpm_tpm(vk, request.url.path)
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        veredicto = finops.evaluar_tope_diario_clave(vk)
        if veredicto["bloquea"]:
            raise HTTPException(429, veredicto["aviso"])
        if veredicto["superado"]:
            request.state.finops_aviso = veredicto
            response.headers["X-OR27-FinOps-Aviso"] = (
                f"max_daily_usd superado; modo={veredicto['modo_finops']}; no bloquea"
            )


def _acotar_repo_memoria_por_tenant(request: Request, repo_solicitado: str) -> str:
    vk = getattr(request.state, "virtual_key", None)
    pedido = (repo_solicitado or "").strip()
    if vk is not None and str(vk.get("rol") or "tenant") != "admin":
        vk_tenant = str(vk.get("tenant_id") or "").strip()
        prefijo_propio = f"tenant/{vk_tenant}"
        if pedido and pedido != prefijo_propio and not pedido.startswith(prefijo_propio + "/"):
            raise HTTPException(
                403,
                f"Aislamiento multi-tenant: la Virtual API Key del tenant {vk_tenant!r} no puede consultar memoria episódica de {pedido!r}.",
            )
        return pedido or prefijo_propio
    return pedido


def _verificar_acceso_sesion_episodica_tenant(request: Request, session_id: str) -> None:
    vk = getattr(request.state, "virtual_key", None)
    if vk is None or str(vk.get("rol") or "tenant") == "admin":
        return
    vk_tenant = str(vk.get("tenant_id") or "").strip()
    prefijo_propio = f"tenant/{vk_tenant}"
    from .. import estado as db

    # 1) Si session_id corresponde a una tarea de OR27, verificar tenant_id de la tarea
    try:
        t_obj = db.obtener(session_id)
        t_ten = str((t_obj.get("flujo") or {}).get("tenant_id") or "personal").strip()
        if t_ten != vk_tenant:
            raise HTTPException(403, "Aislamiento multi-tenant: sesión episódica perteneciente a otro tenant.")
        return
    except KeyError:
        pass
    # 2) Si es sesión Funes importada/registrada, verificar que figure bajo el repo del tenant
    propias = {s.get("session_id") for s in memoria_episodica.listar_sesiones(repo=prefijo_propio, limit=500)}
    if session_id not in propias:
        raise HTTPException(403, "Aislamiento multi-tenant: sesión episódica no autorizada para este tenant.")


router = APIRouter(
    tags=["conectores-y-estudios"],
    dependencies=[Depends(verificar_acceso_router), Depends(_aplicar_gobierno_vk_conector)],
)


class ArchivoProyecto(BaseModel):
    ruta: str = Field(min_length=1, max_length=180)
    contenido: str = Field(max_length=2000000)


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


class BlenderConstruirSolicitud(BaseModel):
    solicitud: str = Field(..., min_length=4, max_length=16000)
    dominio: str = Field(default="", max_length=64)
    ejecutar_blender_real: bool | None = None


class BlenderAuditarScriptSolicitud(BaseModel):
    codigo_bpy: str = Field(..., min_length=1, max_length=250000)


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


@router.get("/api/kaggle/estado")
def kaggle_estado_endpoint():
    return kaggle_integracion.estado_kaggle()


@router.post("/api/kaggle/datasets/staging")
def kaggle_staging_dataset_endpoint(body: KaggleStagingDatasetSolicitud):
    if (
        compuertas.evaluar_g0(body.dataset_ref)["contiene_sensibles"]
        or seguridad_llm.redactar_pii_y_secretos_l1(body.dataset_ref)["total_redacciones"] > 0
    ):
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


@router.get("/api/modal/estado")
def modal_estado_endpoint():
    return modal_integracion.estado_modal()


@router.post("/api/modal/ejecutar")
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


@router.get("/api/neon/estado")
def neon_estado_endpoint(remoto: bool = False):
    return neon_integracion.estado_neon(consultar_remoto=bool(remoto))


@router.post("/api/neon/ramas")
def neon_crear_rama_endpoint(body: NeonRamaEfimeraSolicitud):
    if compuertas.evaluar_g0(body.task_id)["contiene_sensibles"]:
        raise HTTPException(400, "Identificador bloqueado por G0 (contiene PII o secreto).")
    try:
        creada = neon_integracion.aprovisionar_rama_efimera_app(
            body.task_id,
            ttl_horas=body.ttl_horas,
            schema_only=body.schema_only,
        )
        return {k: v for k, v in creada.items() if k != "connection_uri_interna"}
    except neon_integracion.ErrorSeguridadNeon as exc:
        raise HTTPException(403, str(exc)) from exc
    except neon_integracion.ErrorNeonOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@router.delete("/api/neon/ramas/{branch_id}", dependencies=[Depends(exigir_rol_admin)])
def neon_eliminar_rama_endpoint(branch_id: str):
    try:
        return neon_integracion.eliminar_rama_efimera_app(branch_id)
    except neon_integracion.ErrorSeguridadNeon as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except neon_integracion.ErrorNeonOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@router.get("/api/upstash/estado")
def upstash_estado_endpoint():
    return upstash_integracion.estado_upstash()


@router.post("/api/upstash/redis/comando", dependencies=[Depends(exigir_rol_admin)])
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


@router.post("/api/upstash/qstash/publicar")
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


@router.get("/api/deepgram/estado")
def deepgram_estado_endpoint(remoto: bool = False):
    return deepgram_integracion.estado_deepgram(consultar_remoto=bool(remoto))


@router.post("/api/deepgram/transcribir")
def deepgram_transcribir_endpoint(
    archivo: UploadFile = File(...),
    idioma: str = Form(""),
    diarizar: bool = Form(True),
    task_id: str = Form(""),
):
    from .. import server as _srv

    ext = Path(archivo.filename or "").suffix.lower()
    if ext not in audio.EXTENSIONES:
        raise HTTPException(415, "Formato no admitido. Usa MP3, WAV, FLAC, M4A, AAC, OGG, Opus o WebM.")
    datos = _srv._leer_upload_streaming(archivo, deepgram_integracion.MAX_BYTES_DEEPGRAM)
    if not datos:
        raise HTTPException(400, "El archivo de audio está vacío.")
    mime = {
        ".wav": "audio/wav",
        ".mp3": "audio/mpeg",
        ".flac": "audio/flac",
        ".ogg": "audio/ogg",
        ".opus": "audio/ogg",
        ".aac": "audio/aac",
        ".m4a": "audio/mp4",
        ".webm": "audio/webm",
    }.get(ext, "audio/wav")
    try:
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


@router.post("/api/deepgram/tts")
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
    return {**res, "audio_base64": base64.b64encode(raw).decode("ascii")}


@router.get("/api/wolfram/estado")
def wolfram_estado_endpoint():
    return wolfram_integracion.estado_wolfram()


@router.post("/api/wolfram/consultar")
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


@router.post("/api/wolfram/verificar")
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


@router.get("/api/groq/estado")
def groq_estado_endpoint():
    return groq_integracion.estado_groq()


@router.post("/api/groq/prompt-guard")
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


@router.post("/api/groq/transcribir")
def groq_whisper_transcribir_endpoint(
    archivo: UploadFile = File(...),
    idioma: str = Form(""),
    modelo: str = Form("whisper-large-v3-turbo"),
    task_id: str = Form(""),
):
    from .. import server as _srv

    ext = Path(archivo.filename or "").suffix.lower()
    if ext not in audio.EXTENSIONES:
        raise HTTPException(415, "Formato no admitido. Usa MP3, WAV, FLAC, M4A, OGG, Opus o WebM.")
    datos = _srv._leer_upload_streaming(archivo, groq_integracion.MAX_BYTES_WHISPER_GROQ)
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


@router.post("/api/groq/triaje")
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


@router.get("/api/cerebras/estado")
def cerebras_estado_endpoint():
    return cerebras_integracion.estado_cerebras()


@router.post("/api/cerebras/inferencia")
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


@router.post("/api/cerebras/asic-dual")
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


@router.get("/api/tavily/estado")
def tavily_estado_endpoint():
    return tavily_integracion.estado_tavily()


@router.post("/api/tavily/buscar")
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


@router.post("/api/tavily/extraer")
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


@router.get("/api/cohere/estado")
def cohere_estado_endpoint():
    return cohere_integracion.estado_cohere()


@router.post("/api/cohere/rerank")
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


@router.post("/api/seguridad/sca")
def seguridad_sca_osv_endpoint(body: AuditoriaScaOsvSolicitud):
    archivos_raw = [{"ruta": a.ruta, "contenido": a.contenido} for a in body.archivos]
    try:
        return osv_sca.auditar_dependencias_osv(archivos_raw, permitir_degradacion_offline=False)
    except osv_sca.ErrorSeguridadOSV as exc:
        raise HTTPException(403, str(exc)) from exc
    except osv_sca.ErrorOSV as exc:
        raise HTTPException(502, str(exc)) from exc


@router.get("/api/finanzas/estado")
def finanzas_publicas_estado_endpoint():
    return finanzas_publicas.estado_proveedores_cero_cuenta()


@router.get("/api/finanzas/sec/{ticker_o_cik}")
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


@router.get("/api/finanzas/sec/{ticker_o_cik}/reportes")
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


@router.get("/api/finanzas/macro")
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


@router.get("/api/finanzas/tesoro")
def finanzas_tesoro_eeuu_endpoint(limite: int = 12):
    try:
        return finanzas_publicas.obtener_tasas_tesoro_eeuu(limite=max(1, min(100, int(limite))))
    except finanzas_publicas.ErrorSeguridadFinanzasPublicas as exc:
        raise HTTPException(403, str(exc)) from exc
    except finanzas_publicas.ErrorFinanzasPublicas as exc:
        raise HTTPException(502, str(exc)) from exc


@router.get("/api/finanzas/fx")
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


@router.get("/api/fred/estado")
def fred_estado_endpoint():
    return fred_integracion.estado_fred()


@router.get("/api/fred/serie/{series_id}")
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


@router.get("/api/fred/buscar")
def fred_buscar_endpoint(q: str, limite: int = 10):
    try:
        return fred_integracion.buscar_series_fred(q, limite=max(1, min(50, int(limite))))
    except (fred_integracion.ErrorSeguridadFred, fred_integracion.ErrorCuotaFredPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except fred_integracion.ErrorFredOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@router.get("/api/tiingo/estado")
def tiingo_estado_endpoint():
    return tiingo_integracion.estado_tiingo()


@router.get("/api/tiingo/precios/{ticker}")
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


@router.get("/api/tiingo/cotizacion/{tickers}")
def tiingo_cotizacion_iex_endpoint(tickers: str):
    try:
        return tiingo_integracion.obtener_cotizacion_iex_tiingo(tickers)
    except (tiingo_integracion.ErrorSeguridadTiingo, tiingo_integracion.ErrorCuotaTiingoPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except tiingo_integracion.ErrorTiingoOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@router.get("/api/tiingo/cripto/{par_cripto}")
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


@router.get("/api/lyria/estado")
def lyria_estado_endpoint():
    return lyria_integracion.estado_lyria()


@router.post("/api/lyria/credencial", dependencies=[Depends(exigir_rol_admin)])
def lyria_guardar_credencial_endpoint(request: Request, body: LyriaCredencialSolicitud):
    try:
        return lyria_integracion.guardar_credencial_gemini_api_dpapi(
            body.api_key,
            cubierto_por_creditos_gcp=body.cubierto_por_creditos_gcp,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/api/lyria/generar")
def lyria_generar_endpoint(body: LyriaGenerarSolicitud):
    ref_bytes = None
    if body.referencia_instrumental_b64.strip():
        try:
            ref_bytes = base64.b64decode(body.referencia_instrumental_b64.strip())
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
            salida["audio_b64"] = base64.b64encode(res["audio_bytes"]).decode("ascii")
        return salida
    except (lyria_integracion.ErrorSeguridadLyria, lyria_integracion.ErrorCuotaLyriaPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except (ValueError, lyria_integracion.ErrorBloqueoSeguridadLyria) as exc:
        raise HTTPException(400, str(exc)) from exc
    except lyria_integracion.ErrorLyriaOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@router.post("/api/lyria/editar")
def lyria_editar_endpoint(body: LyriaEditarSolicitud):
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
            salida["audio_b64"] = base64.b64encode(res["audio_bytes"]).decode("ascii")
        return salida
    except (lyria_integracion.ErrorSeguridadLyria, lyria_integracion.ErrorCuotaLyriaPreventiva) as exc:
        raise HTTPException(403, str(exc)) from exc
    except (ValueError, lyria_integracion.ErrorBloqueoSeguridadLyria) as exc:
        raise HTTPException(400, str(exc)) from exc
    except lyria_integracion.ErrorLyriaOR27 as exc:
        raise HTTPException(502, str(exc)) from exc


@router.get("/api/physical-ai/estado")
def physical_ai_estado_endpoint():
    return axion_physical_ai.estado_physical_ai_or27()


@router.get("/api/physical-ai/playbook-gcp-axion")
def physical_ai_playbook_axion_endpoint():
    return axion_physical_ai.playbook_arquitectura_gcp_axion()


@router.post("/api/physical-ai/auditar-arm64")
def physical_ai_auditar_arm64_endpoint(body: AuditoriaArm64AxionSolicitud):
    archivos = [{"ruta": a.ruta, "contenido": a.contenido} for a in body.archivos]
    return axion_physical_ai.auditar_portabilidad_arm64_axion(archivos)


@router.post("/api/physical-ai/simular-twin")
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


@router.get("/api/nvidia-nim/estado")
def nvidia_nim_estado_endpoint():
    return nvidia_nim_integracion.estado_nvidia_nim()


@router.post("/api/nvidia-nim/inferencia")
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


@router.post("/api/nvidia-nim/optimizar-rutas")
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


@router.get("/api/e2b/estado")
def e2b_estado_endpoint():
    return e2b_integracion.estado_e2b()


@router.post("/api/e2b/ejecutar")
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


@router.post("/api/e2b/desktop/captura")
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


@router.get("/api/blender/estado")
def blender_estado_endpoint():
    return blender_estudio.estado_blender_estudio()


@router.post("/api/blender/planificar")
def blender_planificar_endpoint(body: BlenderConstruirSolicitud):
    g0_rep = compuertas.evaluar_g0(body.solicitud)
    tiene_pii = bool(g0_rep["contiene_sensibles"]) or seguridad_llm.redactar_pii_y_secretos_l1(body.solicitud)["total_redacciones"] > 0
    return blender_estudio.planificar_computo_blender_local_o_cloud(
        body.solicitud,
        dominio_id=body.dominio,
        contiene_sensibles=tiene_pii,
    )


@router.post("/api/blender/auditar-script")
def blender_auditar_script_endpoint(body: BlenderAuditarScriptSolicitud):
    return blender_estudio.auditar_script_bpy_seguro(body.codigo_bpy)


@router.post("/api/blender/construir")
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


@router.get("/api/memoria-episodica/estado")
def memoria_episodica_estado_endpoint(request: Request):
    vk = getattr(request.state, "virtual_key", None)
    if vk is not None and str(vk.get("rol") or "tenant") != "admin":
        repo_t = _acotar_repo_memoria_por_tenant(request, "")
        ses = memoria_episodica.listar_sesiones(repo=repo_t, limit=500)
        return {"disponible": True, "tenant_id": vk["tenant_id"], "sesiones_visibles": len(ses), "repo_aislado": repo_t}
    return memoria_episodica.estado_memoria_episodica()


@router.post("/api/memoria-episodica/recall")
def memoria_episodica_recall_endpoint(request: Request, body: MemoriaEpisodicaRecallSolicitud):
    repo_eff = _acotar_repo_memoria_por_tenant(request, body.repo)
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
        repo=repo_eff,
        since=body.since,
        until=body.until,
        solo_dead_ends=body.solo_dead_ends,
        rerank_cohere=body.rerank_cohere,
        contiene_sensibles=tiene_pii,
    )


@router.get("/api/memoria-episodica/sesiones")
def memoria_episodica_sesiones_endpoint(
    request: Request,
    repo: str = "",
    harness: str = "",
    since: str = "",
    until: str = "",
    limit: int = 20,
    offset: int = 0,
):
    repo_eff = _acotar_repo_memoria_por_tenant(request, repo)
    return {
        "sesiones": memoria_episodica.listar_sesiones(
            repo=repo_eff,
            harness=harness,
            since=since,
            until=until,
            limit=limit,
            offset=offset,
        )
    }


@router.get("/api/memoria-episodica/sesiones/{session_id}")
def memoria_episodica_detalle_sesion_endpoint(
    request: Request,
    session_id: str,
    modo: str = "get",
    seq_from: int = 0,
    seq_to: int | None = None,
    literal: str = "",
):
    _verificar_acceso_sesion_episodica_tenant(request, session_id)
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


@router.post("/api/memoria-episodica/importar-jsonl", dependencies=[Depends(exigir_rol_admin)])
def memoria_episodica_importar_jsonl_endpoint(request: Request, body: MemoriaEpisodicaImportarSolicitud):
    try:
        return memoria_episodica.validar_e_importar_funes_jsonl(body.contenido_jsonl)
    except memoria_episodica.ErrorContratoFunesJSONL as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/api/memoria-episodica/sesiones/{session_id}/atif")
def memoria_episodica_exportar_atif_sesion_endpoint(request: Request, session_id: str):
    _verificar_acceso_sesion_episodica_tenant(request, session_id)
    try:
        return memoria_episodica.exportar_trayectoria_atif_v17(session_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
