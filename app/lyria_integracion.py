"""Integración Zero-Trust de Google DeepMind Lyria 4 (`lyria-4`) y Familia Lyria en OR27 (`OR27 v6.4` · `ADR-039`).

Implementa el contrato oficial de generación y co-producción musical multi-turno sobre `google-genai >= 1.75.0`:
1. **Generación de Canciones Completas en 48 kHz Estéreo (`45 s – 5 min`):**
   - Modelo principal **`lyria-4`** vía **Interactions API (`api_version="v1beta"`)** con *Song Plan* etiquetado
     (BPM, secciones cronometradas y letra), salida `audio/mpeg` (192 kbps MP3) o `audio/wav` (48 kHz 16-bit PCM)
     y metadatos `SynthID + C2PA`.
   - Enrutamiento inteligente dentro de la familia Lyria:
     - `lyria-4`: canciones completas, condicionamiento con referencias instrumentales WAV/MP3 y edición multi-turno.
     - `lyria-3.5`: composición condicionada por imágenes (`image-to-music`, ya que `lyria-4` no admite imágenes).
     - `lyria-3-clip-preview`: cortinillas y *stingers* rápidos de 30 segundos (podcasts / introducciones).
     - `lyria-3-pro-preview` / `lyria-002`: respaldo empresarial directo sobre Vertex AI (`or27-lab-2026`).
2. **Co-Producción Quirúrgica Multi-Turno (`previous_interaction_id`):**
   - *Inpainting* localizado por ventana de tiempo (`M:SS` a `M:SS`) o por sección (`[Verse 2]`, `[Chorus]`).
   - *Outpainting* temporal (`extend` final o `prepend` introducción antes de `0:00`, hasta ~307 s).
   - Edición de un *stem* individual por turno (`isolate`, `remove`, `add`, `swap` batería, bajo, voz, cuerdas, etc.).
   - Reescritura o traducción de letra conservando melodía, tempo y arreglo instrumental.
3. **Gobernanza Zero-Trust y FinOps FOCUS (`AGENTS.md`):**
   - Custodia cifrada con Windows DPAPI (`%LOCALAPPDATA%\\OR27\\seguridad\\gemini-api-token.dpapi`) o Google Cloud
     Secret Manager (`or27-gemini-api-key`) + respaldo IAM Vertex AI (`gcp-control-plane.dpapi`).
   - Cero precios fijos en código: tarifas por solicitud y tope mensual preventivo leídos exclusivamente de
     `inventario/precios_modelos.json` (`cuotas_lyria`). Las solicitudes bloqueadas por filtros (`prohibited_content`,
     `recitation`, `safety`, `blocklist`, `content_blocked`) que no devuelven audio registran costo `$0.00`.
   - Confinamiento automático `G0`: bloquea envío externo si el prompt o letra contiene PII o secretos.
   - Prohibición estricta de `system_instruction` y `thinking_config` en llamadas `lyria-4` (evita `400 INVALID_ARGUMENT`).
"""
from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
from typing import Any, Callable
import wave

from . import compuertas, ejecucion, estado as db, finops, secretos_gcp, seguridad_gcp, seguridad_llm
from .almacen import es_postgres
from .seguridad_azure import desproteger, proteger, restringir_acl

SECRETO_GEMINI_API_GCP = "or27-gemini-api-key"
MODELO_LYRIA_DEFECTO = "lyria-4"
MODELOS_LYRIA_SOPORTADOS = (
    "lyria-4",
    "lyria-3.5",
    "lyria-3-pro-preview",
    "lyria-3-clip-preview",
    "lyria-002",
)
CODIGOS_BLOQUEO_SIN_CARGO = frozenset({
    "prohibited_content",
    "recitation",
    "safety",
    "blocklist",
    "content_blocked",
})
OPERACIONES_EDICION_LYRIA4 = frozenset({
    "inpaint_seccion",
    "extender_final",
    "anteponer_intro",
    "aislar_stem",
    "quitar_stem",
    "agregar_stem",
    "cambiar_stem",
    "editar_o_traducir_letra",
    "instruccion_libre",
})
_PATRON_LLAVE_GEMINI = re.compile(r"^[A-Za-z0-9_-]{30,128}$")
_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class ErrorLyriaOR27(RuntimeError):
    """Error operativo sanitizado de Lyria (jamás expone llaves ni credenciales)."""


class ErrorSeguridadLyria(PermissionError):
    """Violación Zero-Trust: PII/secretos en G0, formato de audio inválido o residencia restringida."""


class ErrorCuotaLyriaPreventiva(PermissionError):
    """Tope preventivo mensual de Lyria alcanzado según inventario/precios_modelos.json."""


class ErrorBloqueoSeguridadLyria(ValueError):
    """Solicitud bloqueada por filtros de seguridad/copyright de Lyria (sin cargo en facturación)."""

    def __init__(self, codigo_bloqueo: str, detalle: str):
        super().__init__(f"Lyria bloqueó la solicitud ({codigo_bloqueo}) sin generar cargo: {detalle}")
        self.codigo_bloqueo = codigo_bloqueo


# ---------------------------------------------------------------------------
# 1. Custodia DPAPI / Secret Manager y Configuración Zero-Prices-In-Code
# ---------------------------------------------------------------------------

# Tiempo máximo de una llamada a Lyria. La reserva de presupuesto vive ese tiempo más el margen del catálogo.
TIMEOUT_LYRIA_MS = 300_000
MS_POR_SEGUNDO = 1000


def ruta_secreto_gemini_api() -> Path:
    override = (os.getenv("OR27_GEMINI_API_SECRET_PATH") or "").strip()
    if override:
        return Path(override)
    if os.name == "nt" and os.getenv("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "gemini-api-token.dpapi"
    base_posix = Path(os.getenv("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base_posix / "or27" / "seguridad" / "gemini-api-token.dpapi"


def guardar_credencial_gemini_api_dpapi(
    api_key: str,
    *,
    cubierto_por_creditos_gcp: bool = True,
    ruta: Path | None = None,
) -> dict[str, Any]:
    """Sella la llave de Gemini Developer API con Windows DPAPI sin escribirla jamás en texto plano."""
    limpia = (api_key or "").strip()
    if not _PATRON_LLAVE_GEMINI.fullmatch(limpia):
        raise ValueError("Formato de credencial Gemini Developer API inválido (30 a 128 caracteres alfanuméricos).")
    destino = Path(ruta) if ruta is not None else ruta_secreto_gemini_api()
    destino.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(
        {
            "api_key": limpia,
            "cubierto_por_creditos_gcp": bool(cubierto_por_creditos_gcp),
            "saved_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        separators=(",", ":"),
    ).encode("utf-8")
    cifrado = proteger(payload) if os.name == "nt" else base64.b64encode(payload)
    destino.write_bytes(cifrado)
    if os.name == "nt":
        try:
            restringir_acl(destino)
        except Exception:
            pass
    huella = hashlib.sha256(limpia.encode("utf-8")).hexdigest()[:12]
    return {
        "guardada": True,
        "huella_sha256_12": huella,
        "ruta_dpapi": str(destino),
        "cubierto_por_creditos_gcp": bool(cubierto_por_creditos_gcp),
    }


def resolver_credencial_gemini_api(
    *,
    ruta: Path | None = None,
    gestor: secretos_gcp.GestorSecretosGCP | None = None,
) -> tuple[str, str, bool]:
    """Resuelve `(api_key, fuente, cubierto_por_creditos_gcp)` desde DPAPI, Secret Manager o entorno efímero."""
    origen_dpapi = Path(ruta) if ruta is not None else ruta_secreto_gemini_api()
    if origen_dpapi.is_file():
        try:
            crudo = origen_dpapi.read_bytes()
            plano = desproteger(crudo) if os.name == "nt" else base64.b64decode(crudo)
            obj = json.loads(plano.decode("utf-8"))
            k = str(obj.get("api_key") or "").strip()
            if _PATRON_LLAVE_GEMINI.fullmatch(k):
                return k, "dpapi_local", bool(obj.get("cubierto_por_creditos_gcp", True))
        except Exception:
            pass

    g = gestor or secretos_gcp.GESTOR_SECRETOS
    en_cache = any(k[0] == SECRETO_GEMINI_API_GCP for k in getattr(g, "_cache", {}))
    if en_cache or (os.getenv("OR27_USAR_SECRET_MANAGER_CLIS") or "").strip() == "1":
        try:
            val = (g.obtener_texto(SECRETO_GEMINI_API_GCP) or "").strip()
            if _PATRON_LLAVE_GEMINI.fullmatch(val):
                return val, "gcp_secret_manager", True
        except (secretos_gcp.ErrorSecretManagerGCP, seguridad_gcp.ErrorSeguridadGCP):
            pass

    for env_name in ("OR27_GEMINI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        val_env = (os.getenv(env_name) or "").strip()
        if _PATRON_LLAVE_GEMINI.fullmatch(val_env):
            cubierto = (os.getenv("OR27_GEMINI_CUBIERTO_CREDITOS_GCP") or "1").strip() != "0"
            return val_env, f"entorno:{env_name}", cubierto

    return "", "no_configurada", True


def _cuotas_lyria_catalogo(catalogo: dict | None = None) -> dict[str, Any]:
    cat = catalogo or finops.cargar_catalogo_precios()
    cuotas = cat.get("cuotas_lyria")
    if not isinstance(cuotas, dict):
        raise finops.ErrorCatalogoFinOps("Falta la sección cuotas_lyria en inventario/precios_modelos.json.")
    return cuotas


def tarifa_por_solicitud_lyria(modelo: str, *, catalogo: dict | None = None) -> float:
    """Obtiene el costo plano por solicitud de Lyria desde `inventario/precios_modelos.json` (0 precios fijos en código)."""
    cuotas = _cuotas_lyria_catalogo(catalogo)
    mapa_claves = {
        "lyria-4": "lyria_4_por_solicitud_usd",
        "lyria-3.5": "lyria_3_5_por_cancion_usd",
        "lyria-3-pro-preview": "lyria_3_pro_por_cancion_usd",
        "lyria-3-clip-preview": "lyria_3_clip_por_clip_usd",
        "lyria-002": "lyria_002_por_generacion_usd",
    }
    clave = mapa_claves.get((modelo or "").strip().casefold(), "lyria_4_por_solicitud_usd")
    return float(cuotas[clave])


def gasto_mensual_acumulado_lyria() -> dict[str, Any]:
    """Calcula el gasto acumulado del mes UTC actual para `lyria-*` en `cost_ledger`."""
    finops.asegurar_tabla_finops()
    ahora_utc = datetime.now(timezone.utc)
    prefijo_mes = ahora_utc.strftime("%Y-%m")
    inicio_mes_ts = datetime(ahora_utc.year, ahora_utc.month, 1, tzinfo=timezone.utc).timestamp()
    patron_modelo = "lyria-%"
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            f = conn.execute(
                """SELECT COUNT(*) AS n, COALESCE(SUM(api_equivalente_usd), 0) AS total
                   FROM orquestador.cost_ledger
                   WHERE model LIKE %s AND created >= %s""",
                (patron_modelo, inicio_mes_ts),
            ).fetchone()
    else:
        with db.conexion() as conn:
            f = conn.execute(
                """SELECT COUNT(*) AS n, COALESCE(SUM(api_equivalente_usd), 0) AS total
                   FROM cost_ledger
                   WHERE model LIKE ? AND created >= ?""",
                (patron_modelo, inicio_mes_ts),
            ).fetchone()
    solicitudes = int((f["n"] if f else 0) or 0)
    gasto_usd = round(float((f["total"] if f else 0.0) or 0.0), 6)
    return {"mes_utc": prefijo_mes, "solicitudes_mes": solicitudes, "gasto_api_equivalente_usd": gasto_usd}


def verificar_cuota_lyria_disponible(modelo: str = MODELO_LYRIA_DEFECTO) -> dict[str, Any]:
    """Verifica el tope preventivo mensual antes de invocar la API de Lyria."""
    cat = finops.cargar_catalogo_precios()
    cuotas = _cuotas_lyria_catalogo(cat)
    tope_prev = float(cuotas["presupuesto_mensual_tope_preventivo_usd"])
    costo_sig = tarifa_por_solicitud_lyria(modelo, catalogo=cat)
    actual = gasto_mensual_acumulado_lyria()
    proyectado = round(actual["gasto_api_equivalente_usd"] + costo_sig, 6)
    if proyectado > tope_prev:
        raise ErrorCuotaLyriaPreventiva(
            f"Guarda FinOps Lyria: el gasto mensual proyectado (${proyectado:.2f} USD) excede el tope preventivo "
            f"(${tope_prev:.2f} USD) configurado en inventario/precios_modelos.json."
        )
    return {
        **actual,
        "costo_solicitud_usd": costo_sig,
        "tope_preventivo_usd": tope_prev,
        "presupuesto_max_usd": float(cuotas["presupuesto_mensual_max_usd"]),
        "disponible": True,
    }


def reservar_cuota_lyria(modelo: str, *, costo_solicitud_usd: float) -> str:
    """Aparta el costo de una solicitud contra el tope mensual de Lyria y devuelve el id de la reserva (I16-4.2).

    Cuenta las mismas filas que `gasto_mensual_acumulado_lyria` (modelos
    `lyria-*`, cualquier proveedor) más las solicitudes en vuelo. Lanza
    `ErrorCuotaLyriaPreventiva` si no cabe.
    """
    cat = finops.cargar_catalogo_precios()
    tope_prev = float(_cuotas_lyria_catalogo(cat)["presupuesto_mensual_tope_preventivo_usd"])
    res = finops.verificar_y_reservar_cuota_conector(
        "lyria",
        tope_preventivo=tope_prev,
        unidades=float(costo_solicitud_usd),
        metrica="api_equivalente_usd",
        desde_ts=finops.inicio_mes_utc_ts(),
        modelo_prefijo="lyria-",
        cualquier_proveedor=True,
        ttl_reserva_s=finops.ttl_reserva_segundos(TIMEOUT_LYRIA_MS / MS_POR_SEGUNDO, catalogo=cat),
    )
    if not res["permitido"]:
        raise ErrorCuotaLyriaPreventiva(
            f"Guarda FinOps Lyria: el gasto mensual proyectado (${res['proyectado']:.2f} USD, con solicitudes en curso) "
            f"excede el tope preventivo (${tope_prev:.2f} USD) configurado en inventario/precios_modelos.json."
        )
    return str(res["reserva_id"])


def sdk_interactions_disponible() -> tuple[bool, str]:
    try:
        from google import genai

        ver = str(getattr(genai, "__version__", "desconocida"))
        tiene = hasattr(genai.Client, "interactions") or "interactions" in dir(genai.Client)
        return bool(tiene), ver
    except Exception as exc:
        return False, str(exc)


def estado_lyria() -> dict[str, Any]:
    """Reporta disponibilidad de `Lyria 4` (Gemini API `v1beta` y Vertex AI `or27-lab-2026`), SDK y cuotas FinOps."""
    llave, fuente_key, cubierto_gcp = resolver_credencial_gemini_api()
    vertex_ok, detalle_vertex = False, ""
    try:
        from . import multimodal_gcp

        vertex_ok, detalle_vertex = multimodal_gcp.gcp_multimodal_disponible()
    except Exception as exc:
        detalle_vertex = str(exc)

    sdk_ok, sdk_ver = sdk_interactions_disponible()
    cuotas = _cuotas_lyria_catalogo()
    uso = gasto_mensual_acumulado_lyria()

    if llave and sdk_ok:
        backend = "gemini_api_v1beta"
    elif vertex_ok and sdk_ok:
        backend = "vertex_ai_enterprise"
    else:
        backend = "no_configurado"

    return {
        "disponible": backend != "no_configurado",
        "modelo_titular": MODELO_LYRIA_DEFECTO,
        "modelos_soportados": list(MODELOS_LYRIA_SOPORTADOS),
        "backend_preferido": backend,
        "gemini_api_configurada": bool(llave),
        "fuente_credencial_gemini_api": fuente_key,
        "cubierto_por_creditos_gcp": cubierto_gcp,
        "vertex_ai_disponible": vertex_ok,
        "detalle_vertex_ai": detalle_vertex,
        "sdk_google_genai_version": sdk_ver,
        "sdk_interactions_listo": sdk_ok,
        "capacidades_lyria_4": [
            "48khz_stereo_mp3_192kbps_y_wav_16bit",
            "song_plan_estructurado_y_letras",
            "referencias_instrumentales_wav_mp3",
            "edicion_multiturno_previous_interaction_id",
            "inpainting_por_timestamps_y_secciones",
            "outpainting_extend_y_prepend",
            "edicion_quirurgica_single_stem",
            "synthid_y_c2pa_provenance",
        ],
        "finops": {
            **uso,
            "tarifa_lyria_4_solicitud_usd": float(cuotas["lyria_4_por_solicitud_usd"]),
            "tope_preventivo_mensual_usd": float(cuotas["presupuesto_mensual_tope_preventivo_usd"]),
            "presupuesto_max_mensual_usd": float(cuotas["presupuesto_mensual_max_usd"]),
        },
    }


# ---------------------------------------------------------------------------
# 2. Validación de Entradas, Inspección Binaria G2-Media y Parser Interactions
# ---------------------------------------------------------------------------

def _sanitizar_error(exc: Exception) -> str:
    txt = str(exc or "Error desconocido en Lyria")
    red = seguridad_llm.redactar_pii_y_secretos_l1(txt)
    return red["texto"][:600]


def _detectar_codigo_bloqueo(mensaje: str) -> str:
    bajo = (mensaje or "").casefold()
    for cod in CODIGOS_BLOQUEO_SIN_CARGO:
        if cod in bajo:
            return cod
    return ""


def validar_referencia_instrumental(datos_audio: bytes, nombre_archivo: str = "referencia.wav") -> str:
    """Valida que el clip de referencia sea un MP3 o WAV íntegro dentro del límite de tamaño del catálogo."""
    cuotas = _cuotas_lyria_catalogo()
    max_b = int(cuotas["max_referencia_instrumental_bytes"])
    if not datos_audio or len(datos_audio) < 64:
        raise ErrorSeguridadLyria("La referencia instrumental está vacía o truncada (< 64 bytes).")
    if len(datos_audio) > max_b:
        raise ErrorSeguridadLyria(f"La referencia instrumental excede el límite permitido ({max_b} bytes).")

    es_wav = datos_audio[:4] == b"RIFF" and datos_audio[8:12] == b"WAVE"
    es_mp3 = datos_audio[:3] == b"ID3" or (datos_audio[0] == 0xFF and (datos_audio[1] & 0xE0) == 0xE0)
    ext = Path(nombre_archivo or "").suffix.casefold()
    if es_wav or (ext == ".wav" and es_wav):
        return "audio/wav"
    if es_mp3 or (ext == ".mp3" and es_mp3):
        return "audio/mpeg"
    raise ErrorSeguridadLyria(
        "Lyria 4 solo admite referencias de audio puramente instrumentales en formato WAV o MP3 íntegro."
    )


def inspeccionar_pista_lyria_g2(audio_bytes: bytes, formato: str = "mp3") -> dict[str, Any]:
    """Compuerta `G2-Media`: verifica cabecera MP3/WAV real, hash SHA-256 y metadatos acústicos."""
    fmt = "wav" if "wav" in (formato or "").casefold() else "mp3"
    es_wav = len(audio_bytes) > 44 and audio_bytes[:4] == b"RIFF" and audio_bytes[8:12] == b"WAVE"
    es_mp3 = len(audio_bytes) > 32 and (
        audio_bytes[:3] == b"ID3" or (audio_bytes[0] == 0xFF and (audio_bytes[1] & 0xE0) == 0xE0)
    )
    cabecera_ok = es_wav if fmt == "wav" else (es_mp3 or es_wav)
    sha = hashlib.sha256(audio_bytes).hexdigest()

    sample_rate = 48000
    canales = 2
    duracion_s = 0.0
    if es_wav:
        try:
            import io

            with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
                canales = wf.getnchannels()
                sample_rate = wf.getframerate()
                duracion_s = round(wf.getnframes() / float(sample_rate or 48000), 2)
        except Exception:
            pass

    return {
        "valido": bool(cabecera_ok and len(audio_bytes) >= 128),
        "formato": "wav" if es_wav else "mp3",
        "mime_type": "audio/wav" if es_wav else "audio/mpeg",
        "bytes": len(audio_bytes),
        "sha256": sha,
        "sample_rate_hz": sample_rate,
        "canales": canales,
        "duracion_s": duracion_s,
    }


def extraer_salida_interaction_lyria(interaction: Any) -> dict[str, Any]:
    """Extrae audio (bytes), mime_type, song_plan/lyrics e interaction_id de `google-genai` (1.75+ y 1.8x+)."""
    inter_id = str(getattr(interaction, "id", "") or "")
    status = str(getattr(interaction, "status", "completed") or "completed").casefold()

    # Verificar si una llamada background/polled reportó fallo o bloqueo de seguridad
    if status == "failed":
        errores_raw = getattr(interaction, "errors", None) or (getattr(interaction, "model_extra", {}) or {}).get("errors") or []
        msg_err = json.dumps(errores_raw, ensure_ascii=False) if errores_raw else "Interaction failed"
        cod_blk = _detectar_codigo_bloqueo(msg_err)
        if cod_blk:
            raise ErrorBloqueoSeguridadLyria(cod_blk, msg_err)
        raise ErrorLyriaOR27(f"La generación en Lyria reportó fallo: {_sanitizar_error(RuntimeError(msg_err))}")

    audio_raw: bytes | None = None
    mime_detectado = "audio/mpeg"
    textos: list[str] = []

    def _decodificar_data(d: Any) -> bytes | None:
        if isinstance(d, (bytes, bytearray)) and len(d) > 0:
            return bytes(d)
        if isinstance(d, str) and d.strip():
            return base64.b64decode(d)
        return None

    # Ruta 1: propiedades convenientes `output_audio` / `output_text` (SDKs recientes)
    out_aud = getattr(interaction, "output_audio", None)
    if out_aud is not None and getattr(out_aud, "data", None):
        audio_raw = _decodificar_data(out_aud.data)
        mime_detectado = str(getattr(out_aud, "mime_type", "") or mime_detectado)
    out_txt = getattr(interaction, "output_text", None)
    if isinstance(out_txt, str) and out_txt.strip():
        textos.append(out_txt.strip())

    # Ruta 2: lista tipada `outputs` en `google-genai 1.75.0` (`AudioContent`, `TextContent`)
    for item in getattr(interaction, "outputs", None) or []:
        tipo = str(getattr(item, "type", "") or (item.get("type") if isinstance(item, dict) else "")).casefold()
        if tipo == "audio":
            dat = getattr(item, "data", None) if not isinstance(item, dict) else item.get("data")
            dec = _decodificar_data(dat)
            if dec:
                audio_raw = dec
                mm = getattr(item, "mime_type", None) if not isinstance(item, dict) else item.get("mime_type")
                if mm:
                    mime_detectado = str(mm)
        elif tipo == "text":
            tx = getattr(item, "text", None) if not isinstance(item, dict) else item.get("text")
            if isinstance(tx, str) and tx.strip() and tx.strip() not in textos:
                textos.append(tx.strip())

    # Ruta 3: `steps[].content[]` (formato crudo REST de `v1beta/interactions`)
    steps = getattr(interaction, "steps", None) or (getattr(interaction, "model_extra", {}) or {}).get("steps") or []
    for st in steps:
        st_type = str(getattr(st, "type", "") or (st.get("type") if isinstance(st, dict) else ""))
        if st_type and st_type != "model_output":
            continue
        bloques = getattr(st, "content", None) if not isinstance(st, dict) else st.get("content")
        for blk in bloques or []:
            b_type = str(getattr(blk, "type", "") or (blk.get("type") if isinstance(blk, dict) else "")).casefold()
            if b_type == "audio":
                dat = getattr(blk, "data", None) if not isinstance(blk, dict) else blk.get("data")
                dec = _decodificar_data(dat)
                if dec:
                    audio_raw = dec
                    mm = getattr(blk, "mime_type", None) if not isinstance(blk, dict) else blk.get("mime_type")
                    if mm:
                        mime_detectado = str(mm)
            elif b_type == "text":
                tx = getattr(blk, "text", None) if not isinstance(blk, dict) else blk.get("text")
                if isinstance(tx, str) and tx.strip() and tx.strip() not in textos:
                    textos.append(tx.strip())

    if not audio_raw:
        raise ErrorLyriaOR27("Lyria completó la respuesta pero no devolvió bloque de audio.")

    return {
        "interaction_id": inter_id,
        "audio_bytes": audio_raw,
        "mime_type": mime_detectado,
        "song_plan_y_letra": "\n\n".join(textos).strip(),
    }


# ---------------------------------------------------------------------------
# 3. Generación y Co-Producción Multi-Turno con `Lyria 4`
# ---------------------------------------------------------------------------

def construir_instruccion_edicion_lyria4(
    operacion: str,
    detalle: str,
    *,
    ventana_inicio: str = "",
    ventana_fin: str = "",
    seccion: str = "",
    stem: str = "",
    idioma_destino: str = "",
) -> str:
    """Construye instrucciones de edición quirúrgica siguiendo la Lyria 4 Prompt Guide oficial."""
    op = (operacion or "instruccion_libre").strip().casefold()
    if op not in OPERACIONES_EDICION_LYRIA4:
        raise ValueError(f"Operación de edición Lyria 4 inválida: {operacion!r}. Válidas: {sorted(OPERACIONES_EDICION_LYRIA4)}")
    det = (detalle or "").strip()

    if op == "inpaint_seccion":
        if ventana_inicio and ventana_fin:
            return (
                f"Between {ventana_inicio} and {ventana_fin}, {det or 'refine the musical arrangement'} "
                f"while keeping everything before {ventana_inicio} and after {ventana_fin} completely unchanged."
            )
        sec = seccion or "the chorus"
        return f"In {sec}, {det or 'elevate the instrumentation'} while keeping all other sections intact."
    if op == "extender_final":
        return f"Extend the end of this song: {det or 'add a 30-second climactic outro with a clean fade-out'}, keeping the existing song intact."
    if op == "anteponer_intro":
        return f"Prepend before 0:00: {det or 'a 15-second atmospheric instrumental intro'}, keeping the existing song intact right after the intro."
    if op == "aislar_stem":
        st = stem or det or "drums and percussion"
        return f"Isolate only the {st} stem across the track."
    if op == "quitar_stem":
        st = stem or det or "lead guitar"
        return f"Remove the {st} across the entire song while keeping all remaining instruments and vocals unchanged."
    if op == "agregar_stem":
        st = stem or "warm cello counter-melody"
        sec_txt = f" starting in {seccion}" if seccion else ""
        return f"Add a {st}{sec_txt}: {det}".strip(": ")
    if op == "cambiar_stem":
        st = stem or "bass"
        return f"Swap the {st} for {det or 'a warm acoustic upright bass'} while keeping the rest of the mix untouched."
    if op == "editar_o_traducir_letra":
        if idioma_destino:
            sec = seccion or "the Chorus"
            return (
                f"Translate {sec} into {idioma_destino} while keeping the exact same melody, tempo, "
                f"vocal timbre, and backing arrangement. {det}".strip()
            )
        return f"Update the lyrics while keeping the exact same melody, tempo, and backing arrangement: {det}"
    if len(det) < 5:
        raise ValueError("Proporciona una instrucción de edición musical de al menos 5 caracteres.")
    return det


def _construir_cliente_genai_lyria(
    *,
    usar_vertex: bool,
    api_key: str = "",
    timeout_ms: int = TIMEOUT_LYRIA_MS,
):
    from google import genai
    from google.genai import types

    if not usar_vertex:
        return genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(api_version="v1beta", timeout=timeout_ms),
        )
    cfg = seguridad_gcp.cargar_config_gcp()
    creds = seguridad_gcp.credenciales_componente_gcp("ai_caller", cfg=cfg)
    return genai.Client(
        vertexai=True,
        project=cfg.project_id,
        location="global",
        credentials=creds,
        http_options=types.HttpOptions(api_version="v1beta1", timeout=timeout_ms),
    )


def generar_musica_lyria(
    prompt: str,
    *,
    modelo: str = MODELO_LYRIA_DEFECTO,
    formato_salida: str = "mp3",
    previous_interaction_id: str = "",
    referencia_instrumental_bytes: bytes | None = None,
    nombre_referencia_instrumental: str = "referencia.wav",
    referencias_imagen: list[tuple[bytes, str]] | None = None,
    ruta_salida: Path | None = None,
    task_id: str = "",
    turno: int = 1,
    client_factory: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Genera o edita música a 48 kHz con `Lyria 4` (o `lyria-3.5` / `lyria-3-clip-preview` / `lyria-3-pro-preview`)."""
    texto_prompt = (prompt or "").strip()
    if len(texto_prompt) < 5:
        raise ValueError("El prompt musical para Lyria debe tener al menos 5 caracteres.")

    # 1) Escudo G0 anti-PII y anti-secretos antes de salir a Google APIs
    g0 = compuertas.evaluar_g0(texto_prompt)
    if g0["contiene_sensibles"]:
        raise ErrorSeguridadLyria(
            "Bloqueo Zero-Trust G0: el prompt o la letra contienen PII o secretos; no se envían a Lyria."
        )

    # 2) Selección y validación de modelo dentro de la familia Lyria
    mod = (modelo or MODELO_LYRIA_DEFECTO).strip()
    if referencias_imagen and mod == "lyria-4":
        # Regla oficial de Google: Lyria 4 no acepta imágenes; enrutar image-to-music a lyria-3.5
        mod = "lyria-3.5"
    if mod not in MODELOS_LYRIA_SOPORTADOS:
        raise ValueError(f"Modelo Lyria no soportado: {mod!r}. Permitidos: {MODELOS_LYRIA_SOPORTADOS}")
    if previous_interaction_id and mod != "lyria-4":
        raise ValueError("La edición multi-turno con previous_interaction_id es exclusiva de 'lyria-4'.")
    if referencia_instrumental_bytes and mod != "lyria-4":
        raise ValueError("El condicionamiento con referencia de audio instrumental es exclusivo de 'lyria-4'.")

    # 3) Guarda preventiva mensual FinOps (leída de inventario/precios_modelos.json)
    cuota_info = verificar_cuota_lyria_disponible(mod)
    # Comprobar no basta: dos solicitudes simultáneas ven el mismo gasto. Se aparta
    # el costo de esta solicitud hasta que quede asentado o la llamada termine.
    reserva_id = reservar_cuota_lyria(mod, costo_solicitud_usd=cuota_info["costo_solicitud_usd"])
    try:

        # 4) Resolver backend de autenticación (Gemini API v1beta -> Vertex AI Enterprise)
        llave_gemini, _fuente_k, cubierto_gcp = resolver_credencial_gemini_api()
        usar_vertex = not bool(llave_gemini)
        if client_factory is None and usar_vertex:
            from . import multimodal_gcp

            v_ok, det_v = multimodal_gcp.gcp_multimodal_disponible()
            if not v_ok:
                raise ErrorLyriaOR27(
                    f"Lyria requiere credencial Gemini Developer API (DPAPI) o Vertex AI activo ({det_v})."
                )
            cubierto_gcp = True

        # 5) Armar payload `input` de Interactions API (estrictamente SIN system_instruction ni thinking_config)
        entrada_api: Any = texto_prompt
        if referencia_instrumental_bytes is not None:
            mime_ref = validar_referencia_instrumental(referencia_instrumental_bytes, nombre_referencia_instrumental)
            entrada_api = [
                {"type": "text", "text": texto_prompt},
                {
                    "type": "audio",
                    "mime_type": mime_ref,
                    "data": base64.b64encode(referencia_instrumental_bytes).decode("ascii"),
                },
            ]
        elif referencias_imagen:
            bloques_img: list[dict[str, Any]] = [{"type": "text", "text": texto_prompt}]
            for raw_img, mime_img in referencias_imagen[:10]:
                bloques_img.append(
                    {
                        "type": "image",
                        "mime_type": mime_img or "image/png",
                        "data": base64.b64encode(raw_img).decode("ascii"),
                    }
                )
            entrada_api = bloques_img

        kwargs_create: dict[str, Any] = {
            "model": mod,
            "input": entrada_api,
        }
        if previous_interaction_id.strip():
            kwargs_create["previous_interaction_id"] = previous_interaction_id.strip()
        fmt_norm = (formato_salida or "mp3").strip().casefold()
        if fmt_norm == "wav":
            kwargs_create["response_format"] = {"type": "audio", "mime_type": "audio/wav"}

        fabrica = client_factory or (lambda: _construir_cliente_genai_lyria(usar_vertex=usar_vertex, api_key=llave_gemini))
        cliente = fabrica()

        try:
            interaction = cliente.interactions.create(**kwargs_create)
            extraido = extraer_salida_interaction_lyria(interaction)
        except ErrorBloqueoSeguridadLyria:
            # Solicitudes bloqueadas no generan cargo en Google: no registrar gasto en cost_ledger
            raise
        except Exception as exc:
            msg = _sanitizar_error(exc)
            cod_blk = _detectar_codigo_bloqueo(msg)
            if cod_blk:
                raise ErrorBloqueoSeguridadLyria(cod_blk, msg) from exc
            raise ErrorLyriaOR27(f"Fallo al invocar {mod}: {msg}") from exc

        audio_bytes = extraido["audio_bytes"]
        insp_g2 = inspeccionar_pista_lyria_g2(audio_bytes, formato=fmt_norm)
        if not insp_g2["valido"]:
            raise ErrorLyriaOR27("Veto G2-Media: los bytes devueltos por Lyria no conforman un contenedor MP3/WAV íntegro.")

        # 6) Registro contable FOCUS en `cost_ledger` (tarifa plana oficial por solicitud exitosa; U-5.8 token_source honesto)
        tid_ctx, turno_ctx = ejecucion.obtener_contexto_tarea()
        tid_real = task_id or tid_ctx
        turno_real = int(turno or turno_ctx or 1)
        proveedor_finops = "vertex" if (usar_vertex or cubierto_gcp) else "gemini-api"
        uso_raw = getattr(interaction, "usage", None) or getattr(interaction, "usage_metadata", None)
        uso_dict = (
            uso_raw
            if isinstance(uso_raw, dict)
            else (uso_raw.model_dump() if hasattr(uso_raw, "model_dump") else (vars(uso_raw) if uso_raw is not None and hasattr(uso_raw, "__dict__") else None))
        )
        toks_api = finops.extraer_tokens_dict_uso(uso_dict) if isinstance(uso_dict, dict) else None
        if toks_api and (toks_api.get("input_tokens", 0) > 0 or toks_api.get("output_tokens", 0) > 0):
            fuente_toks = "exact"
            in_toks = int(toks_api.get("input_tokens", 0))
            out_toks = int(toks_api.get("output_tokens", 0))
        else:
            fuente_toks = "estimated"
            in_toks = finops.estimar_tokens_texto(texto_prompt)
            out_toks = 0
        reg_finops = finops.registrar_uso_y_costo(
            task_id=tid_real,
            turno=turno_real,
            agent_role="musica_lyria_edicion" if previous_interaction_id else "musica_lyria",
            proveedor_cli=proveedor_finops,
            modelo=mod,
            familia="gemini",
            region="global",
            token_source=fuente_toks,
            input_tokens=in_toks,
            output_tokens=out_toks,
            costo_reportado_proveedor_usd=cuota_info["costo_solicitud_usd"],
        )

        if ruta_salida is not None:
            dest = Path(ruta_salida)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(audio_bytes)

        return {
            "ok": True,
            "modelo": mod,
            "backend": "vertex_ai_enterprise" if usar_vertex else "gemini_api_v1beta",
            "es_edicion_multiturno": bool(previous_interaction_id.strip()),
            "previous_interaction_id": previous_interaction_id.strip(),
            "interaction_id": extraido["interaction_id"],
            "song_plan_y_letra": extraido["song_plan_y_letra"],
            "audio_bytes": audio_bytes,
            "g2_media": insp_g2,
            "provenance": {
                "synthid_watermark": True,
                "c2pa_metadata": mod == "lyria-4",
                "c2pa_atom_detectado": bool(b"c2pa" in audio_bytes.lower() or b"jumb" in audio_bytes.lower()),
            },
            "finops": {
                "api_equivalente_usd": reg_finops["api_equivalente_usd"],
                "desembolso_neto_usd": reg_finops["desembolso_neto_usd"],
                "modalidad_cobertura": reg_finops["modalidad_cobertura"],
            },
        }
    finally:
        finops.liberar_reserva_cuota_conector(reserva_id)


def editar_cancion_lyria(
    *,
    previous_interaction_id: str,
    operacion: str = "instruccion_libre",
    detalle: str = "",
    ventana_inicio: str = "",
    ventana_fin: str = "",
    seccion: str = "",
    stem: str = "",
    idioma_destino: str = "",
    formato_salida: str = "mp3",
    ruta_salida: Path | None = None,
    task_id: str = "",
    turno: int = 1,
    client_factory: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Ejecuta un turno de co-producción quirúrgica en `lyria-4` encadenando `previous_interaction_id`."""
    prev_id = (previous_interaction_id or "").strip()
    if not prev_id:
        raise ValueError("Se requiere previous_interaction_id de un turno previo de lyria-4 para editar la canción.")
    instruccion = construir_instruccion_edicion_lyria4(
        operacion,
        detalle,
        ventana_inicio=ventana_inicio,
        ventana_fin=ventana_fin,
        seccion=seccion,
        stem=stem,
        idioma_destino=idioma_destino,
    )
    return generar_musica_lyria(
        instruccion,
        modelo="lyria-4",
        formato_salida=formato_salida,
        previous_interaction_id=prev_id,
        ruta_salida=ruta_salida,
        task_id=task_id,
        turno=turno,
        client_factory=client_factory,
    )


# ---------------------------------------------------------------------------
# 4. Enrutador Musical Híbrido para OR27 y `#empresas` (`MiniMax Music 3.0` + `Lyria 4`)
# ---------------------------------------------------------------------------

_RE_PIDE_LYRIA_EXPLICITO = re.compile(
    r"\b(?:lyria(?:\s*[-.]?\s*[234](?:\.5)?)?|48\s*khz|stem|stems|inpaint(?:ing)?\s+musical|"
    r"co-?producci[oó]n\s+musical|canci[oó]n\s+con\s+letra|editar\s+secci[oó]n)\b",
    re.I,
)


def _sintetizar_wav_estereo_respaldo(dur_s: float = 12.0, sample_rate: int = 48000) -> bytes:
    """Respaldo determinista 48 kHz estéreo 16-bit PCM para modo offline/CI."""
    import io

    n_samples = max(sample_rate, int(dur_s * sample_rate))
    progresion = ((261.63, 329.63, 392.00), (220.00, 261.63, 329.63), (174.61, 220.00, 261.63), (196.00, 246.94, 392.00))
    buf_pcm = bytearray()
    for i in range(n_samples):
        t = i / sample_rate
        acorde = progresion[int(t / 2.5) % len(progresion)]
        env = min(1.0, t / 0.6) * min(1.0, max(0.05, (dur_s - t) / 1.2))
        l_val = sum(math.sin(2.0 * math.pi * f * t) for f in acorde) / 3.0
        r_val = sum(math.sin(2.0 * math.pi * (f * 1.002) * t + 0.25) for f in acorde) / 3.0
        sl = max(-32000, min(32000, int(l_val * env * 9500)))
        sr = max(-32000, min(32000, int(r_val * env * 9500)))
        buf_pcm.extend(struct.pack("<hh", sl, sr))

    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(buf_pcm))
    return out.getvalue()


def componer_musica_hibrida_or27(
    prompt: str,
    *,
    objetivo_contexto: str = "",
    preferir_lyria: bool = False,
    modelo_lyria: str = MODELO_LYRIA_DEFECTO,
    formato_salida: str = "mp3",
    duracion_respaldo_s: float = 14.0,
    ruta_salida: Path | None = None,
    task_id: str = "",
    tiene_pii: bool = False,
    offline: bool | None = None,
    client_factory: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Selecciona el mejor motor musical disponible respetando FinOps y Zero-Trust:
    - Si el usuario pide `Lyria 4` / `48 kHz` / `stems` (o `preferir_lyria=True` / `OR27_MOTOR_MUSICA=lyria-4`),
      invoca `Lyria 4` en 48 kHz estéreo.
    - En pistas de fondo estándar sin solicitud explícita de Lyria, intenta primero `MiniMax Music 3.0` (`$0.00`
      en suscripción plana M Plan Explore con cuota >= 20%) y usa `Lyria 4` como respaldo de alta fidelidad.
    - En CI offline o con PII, entrega síntesis armónica local 48 kHz estéreo sin salir a red."""
    es_offline = ((os.getenv("OR27_EMPRESAS_MODO_OFFLINE") or "").strip() == "1") if offline is None else bool(offline)
    motor_env = (os.getenv("OR27_MOTOR_MUSICA") or "").strip().casefold()
    usar_lyria_primero = (
        bool(preferir_lyria)
        or motor_env.startswith("lyria")
        or bool(_RE_PIDE_LYRIA_EXPLICITO.search(f"{prompt} {objetivo_contexto}"))
        or client_factory is not None
    )

    if not es_offline and not tiene_pii:
        if usar_lyria_primero:
            try:
                est = estado_lyria() if client_factory is None else {"disponible": True}
                if est.get("disponible"):
                    res_l = generar_musica_lyria(
                        prompt,
                        modelo=modelo_lyria,
                        formato_salida=formato_salida,
                        ruta_salida=ruta_salida,
                        task_id=task_id,
                        client_factory=client_factory,
                    )
                    return {
                        "motor": f"google:{res_l['modelo']}",
                        "audio_bytes": res_l["audio_bytes"],
                        "formato": res_l["g2_media"]["formato"],
                        "interaction_id": res_l["interaction_id"],
                        "song_plan_y_letra": res_l["song_plan_y_letra"],
                        "g2_media": res_l["g2_media"],
                    }
            except Exception:
                pass

        # Intentar MiniMax Music 3.0 ($0.00 marginal en M Plan Explore si cuota semanal >= 20%)
        try:
            from . import minimax_multimodal

            cuota_mmx = minimax_multimodal.consultar_cuota_minimax()
            if cuota_mmx.get("disponible") and not cuota_mmx.get("en_guarda_preventiva"):
                import tempfile

                with tempfile.TemporaryDirectory(prefix="or27-mmx-mus-") as tmp_d:
                    carpeta_t = Path(tmp_d)
                    res_sb = minimax_multimodal.ejecutar_storyboard_multimedia(
                        {"videos": [], "locuciones": [], "musica": [{"ruta": "pista.mp3", "modelo": "music-3.0", "prompt": prompt[:900]}]},
                        carpeta_t,
                    )
                    pista_p = carpeta_t / "pista.mp3"
                    if res_sb.get("ok") and pista_p.is_file():
                        raw_m = pista_p.read_bytes()
                        if ruta_salida is not None:
                            Path(ruta_salida).parent.mkdir(parents=True, exist_ok=True)
                            Path(ruta_salida).write_bytes(raw_m)
                        return {
                            "motor": "minimax:music-3.0",
                            "audio_bytes": raw_m,
                            "formato": "mp3",
                            "interaction_id": "",
                            "song_plan_y_letra": "",
                            "g2_media": inspeccionar_pista_lyria_g2(raw_m, formato="mp3"),
                        }
        except Exception:
            pass

        # Si MiniMax no estuvo disponible y aún no habíamos probado Lyria 4, usar Lyria 4 como respaldo premium
        if not usar_lyria_primero:
            try:
                if estado_lyria().get("disponible"):
                    res_l2 = generar_musica_lyria(
                        prompt,
                        modelo=modelo_lyria,
                        formato_salida=formato_salida,
                        ruta_salida=ruta_salida,
                        task_id=task_id,
                    )
                    return {
                        "motor": f"google:{res_l2['modelo']}",
                        "audio_bytes": res_l2["audio_bytes"],
                        "formato": res_l2["g2_media"]["formato"],
                        "interaction_id": res_l2["interaction_id"],
                        "song_plan_y_letra": res_l2["song_plan_y_letra"],
                        "g2_media": res_l2["g2_media"],
                    }
            except Exception:
                pass

    wav_local = _sintetizar_wav_estereo_respaldo(dur_s=duracion_respaldo_s)
    if ruta_salida is not None:
        Path(ruta_salida).parent.mkdir(parents=True, exist_ok=True)
        Path(ruta_salida).write_bytes(wav_local)
    return {
        "motor": "sintesis_armonica_48khz_local",
        "audio_bytes": wav_local,
        "formato": "wav",
        "interaction_id": "",
        "song_plan_y_letra": "",
        "g2_media": inspeccionar_pista_lyria_g2(wav_local, formato="wav"),
    }
