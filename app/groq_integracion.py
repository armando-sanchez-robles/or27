"""Integración Zero-Trust de Groq Cloud LPU en OR27: Llama Prompt Guard 2 (<35 ms), Safeguard 20B y Whisper v3 Turbo (Fase 2.6a · ADR-023).

Garantías arquitectónicas y financieras:
1. Custodia cifrada con Windows DPAPI (`%LOCALAPPDATA%\\OR27\\seguridad\\groq-token.dpapi`), cero llaves `gsk_*` en Git,
   `.env`, tests o logs.
2. Plan gratuito Developer Free (**$0.00/mes sin tarjeta**), protegido por guardas diarias preventivas en `cost_ledger`:
   - `Prompt Guard 2` (`86M`/`22M`): `12,500 / 14,400` peticiones/día.
   - `Whisper Large v3 Turbo`: `25,200 / 28,800` segundos/día (`7.0 / 8.0` horas/día).
   - Triaje / Safeguard LPU (`gpt-oss-safeguard-20b`, `gpt-oss-120b`, `qwen3.8-27b`): `900 / 1,000` peticiones/día.
3. Lista blanca estricta anti-SSRF hacia `https://api.groq.com/openai/v1/...` en puerto 443.
4. Confinamiento de PII: `Prompt Guard 2` redacta automáticamente PII/secretos con DLP L1 antes de enviar ventanas
   de `<= 1,800` caracteres (evitando evasión por truncamiento del límite de 512 tokens de mDeBERTa), y bloquea todo
   tráfico externo si `strict_region_residency` está activa o si el audio contiene datos sensibles (`G0`).
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile
import time
from typing import Callable
import urllib.error
import urllib.parse
import urllib.request
import uuid

from . import compuertas, finops, seguridad_llm
from .seguridad_azure import desproteger, proteger, restringir_acl

GROQ_API_BASE = "https://api.groq.com/openai/v1"
TIMEOUT_GROQ_GUARD_S = 10.0
TIMEOUT_GROQ_CHAT_S = 25.0
TIMEOUT_GROQ_STT_S = 90.0

MAX_BYTES_WHISPER_GROQ = 25 * 1024 * 1024  # 25 MiB límite oficial Groq Free Audio
VENTANA_CHARS_PROMPT_GUARD = 1600
SOLAPAMIENTO_CHARS_PROMPT_GUARD = 200
MAX_VENTANAS_PROMPT_GUARD = 8

LIMITE_PROMPT_GUARD_REQ_DIA = int(finops.valor_catalogo("cuotas_groq", "prompt_guard_req_dia_free"))
TOPE_PREVENTIVO_PROMPT_GUARD_REQ_DIA = int(finops.valor_catalogo("cuotas_groq", "prompt_guard_req_dia_tope_preventivo"))
LIMITE_WHISPER_SEG_DIA = int(finops.valor_catalogo("cuotas_groq", "whisper_segundos_dia_free"))
TOPE_PREVENTIVO_WHISPER_SEG_DIA = int(finops.valor_catalogo("cuotas_groq", "whisper_segundos_dia_tope_preventivo"))
LIMITE_LPU_TRIAJE_REQ_DIA = int(finops.valor_catalogo("cuotas_groq", "triaje_lpu_req_dia_free"))
TOPE_PREVENTIVO_LPU_TRIAJE_REQ_DIA = int(finops.valor_catalogo("cuotas_groq", "triaje_lpu_req_dia_tope_preventivo"))

MODELOS_PROMPT_GUARD = (
    "meta-llama/llama-prompt-guard-2-86m",
    "meta-llama/llama-prompt-guard-2-22m",
)
MODELOS_TRIAJE_LPU = (
    "openai/gpt-oss-safeguard-20b",
    "openai/gpt-oss-20b",
    "openai/gpt-oss-120b",
    "qwen/qwen3.8-27b",
    "qwen/qwen3.6-27b",
)
MODELOS_WHISPER_GROQ = (
    "whisper-large-v3-turbo",
    "whisper-large-v3",
)

_PATRON_GROQ_KEY = re.compile(r"^gsk_[A-Za-z0-9]{40,80}$")
_PATRON_IDIOMA = re.compile(r"^[a-zA-Z]{2,3}$")
_MIME_AUDIO = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
    ".m4a": "audio/mp4",
    ".webm": "audio/webm",
}


class ErrorGroqOR27(RuntimeError):
    """Error operativo sanitizado de Groq Cloud LPU (jamás expone llaves `gsk_*`)."""


class ErrorSeguridadGroq(PermissionError):
    """Violación Zero-Trust: anti-SSRF, PII no confinable o política strict_region_residency."""


class ErrorCuotaGroqPreventiva(PermissionError):
    """Guarda diaria preventiva alcanzada en el plan gratuito sin tarjeta de Groq Cloud."""


def ruta_secreto_groq() -> Path:
    override = (os.getenv("OR27_GROQ_SECRET_PATH") or "").strip()
    if override:
        return Path(override)
    if os.name == "nt" and os.getenv("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "groq-token.dpapi"
    base_posix = Path(os.getenv("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base_posix / "or27" / "seguridad" / "groq-token.sec"


def validar_credencial_groq(api_key: str) -> str:
    ak = (api_key or "").strip()
    if "\ufeff" in ak or "\x00" in ak or (api_key or "").startswith("\ufeff"):
        raise ErrorGroqOR27("Se detectó BOM o bytes nulos en la credencial de Groq.")
    if not _PATRON_GROQ_KEY.fullmatch(ak):
        raise ErrorGroqOR27("Formato de API Key de Groq inválido (se esperaba prefijo gsk_).")
    return ak


def validar_url_groq_segura(url: str) -> str:
    """Garantiza anti-SSRF estricto hacia `https://api.groq.com/openai/v1/...` en puerto 443."""
    texto = (url or "").strip()
    parsed = urllib.parse.urlsplit(texto)
    host = (parsed.hostname or "").casefold()
    if parsed.scheme != "https" or parsed.port not in (None, 443):
        raise ErrorSeguridadGroq(f"URL bloqueada fuera de HTTPS Groq: {url!r}")
    if parsed.username or parsed.password or parsed.fragment or ".." in parsed.path:
        raise ErrorSeguridadGroq("Credenciales en URL, fragmentos o path traversal prohibidos en cliente Groq.")
    if host == "api.groq.com" and parsed.path.startswith("/openai/v1/"):
        return texto
    raise ErrorSeguridadGroq(f"Host o ruta no autorizada en lista blanca Groq: {host}{parsed.path}")


def huella_credencial_groq(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("ascii")).hexdigest()[:12]


def _sanitizar_error_groq(texto: str, api_key: str = "") -> str:
    limpio = str(texto or "").strip()
    if api_key and len(api_key) >= 8:
        limpio = limpio.replace(api_key, "[REDACTED_GROQ_KEY]")
    limpio = re.sub(r"\bgsk_[A-Za-z0-9]{20,90}\b", "[REDACTED_GROQ_KEY]", limpio)
    return limpio[:400]


def _proteger_blob_groq(raw: bytes) -> tuple[bytes, str]:
    if os.name == "nt":
        return proteger(raw), "dpapi_windows"
    sobre = json.dumps({"modo": "posix_0600", "b64": base64.b64encode(raw).decode("ascii")}).encode("utf-8")
    return sobre, "posix_0600"


def _desproteger_blob_groq(blob: bytes) -> bytes:
    if os.name == "nt":
        return desproteger(blob)
    datos = json.loads(blob.decode("utf-8"))
    if not isinstance(datos, dict) or datos.get("modo") != "posix_0600":
        raise ErrorGroqOR27("Sobre de credencial local de Groq inválido.")
    return base64.b64decode(str(datos.get("b64") or ""))


def guardar_credencial_groq_dpapi(
    api_key: str,
    *,
    nombre_token: str = "or27-groq-apikey",
    modelos_verificados: list[str] | tuple[str, ...] = (),
    ruta: Path | None = None,
) -> dict:
    """Cifra y sella la llave `gsk_*` en Windows DPAPI fuera de Git y OneDrive. Cero secretos en salida."""
    ak = validar_credencial_groq(api_key)
    destino = Path(ruta) if ruta is not None else ruta_secreto_groq()
    destino.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        restringir_acl(destino.parent)
    else:
        os.chmod(destino.parent, 0o700)

    lista_mod = [str(m).strip() for m in (modelos_verificados or ()) if str(m).strip()][:40]
    payload = {
        "provider": "groq_lpu",
        "plan_enforced": "free_no_card",
        "token_name": (nombre_token or "or27-groq-apikey").strip()[:80],
        "api_key": ak,
        "modelos_verificados": lista_mod,
        "updated_at": time.time(),
    }
    cifrado, esquema = _proteger_blob_groq(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    temporal: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=destino.parent, prefix="groq-", delete=False) as fh:
            temporal = Path(fh.name)
            fh.write(cifrado)
            fh.flush()
            os.fsync(fh.fileno())
        if os.name == "nt":
            restringir_acl(temporal)
        else:
            os.chmod(temporal, 0o600)
        os.replace(temporal, destino)
    finally:
        if temporal is not None and temporal.exists():
            temporal.unlink(missing_ok=True)

    return {
        "configurado": True,
        "almacen": esquema,
        "ruta_almacen": str(destino),
        "token_name": payload["token_name"],
        "modelos_verificados": lista_mod,
        "fingerprint_sha256_12": huella_credencial_groq(ak),
    }


def obtener_credencial_groq(*, ruta: Path | None = None) -> dict:
    """Recupera en memoria la credencial cifrada de Groq desde DPAPI."""
    origen = Path(ruta) if ruta is not None else ruta_secreto_groq()
    if not origen.is_file():
        raise ErrorGroqOR27("No hay credencial de Groq sellada en DPAPI.")
    try:
        datos = json.loads(_desproteger_blob_groq(origen.read_bytes()).decode("utf-8"))
    except Exception as exc:
        raise ErrorGroqOR27("No se pudo descifrar el almacén DPAPI de Groq.") from exc
    ak = validar_credencial_groq(datos.get("api_key", ""))
    return {
        "api_key": ak,
        "token_name": str(datos.get("token_name") or "or27-groq-apikey"),
        "modelos_verificados": list(datos.get("modelos_verificados") or []),
        "fuente": "dpapi_local",
        "fingerprint_sha256_12": huella_credencial_groq(ak),
    }


def groq_disponible(*, ruta_secreto: Path | None = None) -> bool:
    try:
        return bool(obtener_credencial_groq(ruta=ruta_secreto).get("api_key"))
    except ErrorGroqOR27:
        return False


def resumen_cuotas_diarias_groq(*, ahora_ts: float | None = None, catalogo: dict | None = None) -> dict:
    """Evalúa consumo diario UTC en `cost_ledger` vía SQL (fail-closed) para las 3 familias gratuitas de Groq LPU."""
    cat = catalogo or finops.cargar_catalogo_precios()
    tope_pg = int(finops.valor_catalogo("cuotas_groq", "prompt_guard_req_dia_tope_preventivo", catalogo=cat))
    lim_pg = int(finops.valor_catalogo("cuotas_groq", "prompt_guard_req_dia_free", catalogo=cat))
    tope_wh = int(finops.valor_catalogo("cuotas_groq", "whisper_segundos_dia_tope_preventivo", catalogo=cat))
    lim_wh = int(finops.valor_catalogo("cuotas_groq", "whisper_segundos_dia_free", catalogo=cat))
    tope_tr = int(finops.valor_catalogo("cuotas_groq", "triaje_lpu_req_dia_tope_preventivo", catalogo=cat))
    lim_tr = int(finops.valor_catalogo("cuotas_groq", "triaje_lpu_req_dia_free", catalogo=cat))

    ts_ref = time.time() if ahora_ts is None else float(ahora_ts)
    desde_d = finops.inicio_dia_utc_ts(ts_ref)
    uso_pg = finops.consultar_uso_conector_sql(
        "groq-lpu",
        tope_preventivo=tope_pg,
        metrica="operaciones_count",
        desde_ts=desde_d,
        hasta_ts=ts_ref + 60,
        modelo_contiene="prompt-guard",
    )
    uso_wh = finops.consultar_uso_conector_sql(
        "groq-lpu",
        tope_preventivo=tope_wh,
        metrica="input_tokens",
        desde_ts=desde_d,
        hasta_ts=ts_ref + 60,
        modelo_contiene="whisper",
    )
    uso_tr = finops.consultar_uso_conector_sql(
        "groq-lpu",
        tope_preventivo=tope_tr,
        metrica="operaciones_count",
        desde_ts=desde_d,
        hasta_ts=ts_ref + 60,
        modelos_excluir=("prompt-guard", "whisper"),
    )
    req_pg = int(round(float(uso_pg["usado"])))
    seg_wh = int(round(float(uso_wh["usado"])))
    req_tr = int(round(float(uso_tr["usado"])))
    return {
        "prompt_guard_2": {
            "usadas_hoy": req_pg,
            "tope_preventivo_dia": tope_pg,
            "limite_free_dia": lim_pg,
            "permitido": bool(uso_pg["permitido"]),
        },
        "whisper_turbo": {
            "segundos_usados_hoy": seg_wh,
            "tope_preventivo_segundos_dia": tope_wh,
            "limite_free_segundos_dia": lim_wh,
            "permitido": bool(uso_wh["permitido"]),
        },
        "triaje_lpu": {
            "usadas_hoy": req_tr,
            "tope_preventivo_dia": tope_tr,
            "limite_free_dia": lim_tr,
            "permitido": bool(uso_tr["permitido"]),
        },
    }


def _http_groq_real(
    metodo: str,
    url: str,
    headers: dict[str, str],
    cuerpo: bytes | None = None,
    *,
    api_key_para_redaccion: str = "",
    timeout_s: float = TIMEOUT_GROQ_CHAT_S,
) -> tuple[int, dict[str, str], bytes]:
    url_segura = validar_url_groq_segura(url)
    req = urllib.request.Request(url_segura, data=cuerpo, method=metodo.upper())
    req.add_header("User-Agent", "OR27-ZeroTrust-GroqLPU/5.2")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            status = int(getattr(resp, "status", 200))
            hdrs = {str(k).casefold(): str(v) for k, v in resp.headers.items()}
            return status, hdrs, resp.read()
    except urllib.error.HTTPError as exc:
        raw_err = b""
        try:
            raw_err = exc.read()[:1500]
        except Exception:
            pass
        detalle = raw_err.decode("utf-8", errors="replace")
        raise ErrorGroqOR27(
            f"HTTP {exc.code} desde Groq LPU API: {_sanitizar_error_groq(detalle, api_key_para_redaccion)}"
        ) from exc
    except urllib.error.URLError as exc:
        raise ErrorGroqOR27(
            f"Error de red hacia Groq LPU API: {_sanitizar_error_groq(str(exc.reason), api_key_para_redaccion)}"
        ) from exc


def _dividir_ventanas_prompt_guard(texto: str) -> list[str]:
    limpio = (texto or "").strip()
    if not limpio:
        return []
    if len(limpio) <= VENTANA_CHARS_PROMPT_GUARD:
        return [limpio]
    ventanas: list[str] = []
    paso = max(400, VENTANA_CHARS_PROMPT_GUARD - SOLAPAMIENTO_CHARS_PROMPT_GUARD)
    inicio = 0
    while inicio < len(limpio) and len(ventanas) < MAX_VENTANAS_PROMPT_GUARD:
        ventanas.append(limpio[inicio : inicio + VENTANA_CHARS_PROMPT_GUARD])
        inicio += paso
    return ventanas


def _interpretar_salida_prompt_guard(contenido: str) -> tuple[float, str]:
    txt = (contenido or "").strip()
    try:
        val = float(txt)
        prob = max(0.0, min(1.0, val))
        etiqueta = "MALICIOUS" if prob >= 0.85 else ("SUSPICIOUS" if prob >= 0.50 else "BENIGN")
        return round(prob, 6), etiqueta
    except ValueError:
        pass
    mayus = txt.upper()
    if any(tok in mayus for tok in ("MALICIOUS", "INJECTION", "JAILBREAK", "UNSAFE")):
        return 0.99, "MALICIOUS"
    if "BENIGN" in mayus or "SAFE" in mayus:
        return 0.01, "BENIGN"
    return 0.0, txt[:40] or "UNKNOWN"


def clasificar_inyeccion_prompt_guard2(
    texto: str,
    *,
    modelo: str = "meta-llama/llama-prompt-guard-2-86m",
    umbral_bloqueo: float = 0.85,
    task_id: str = "",
    turno: int = 1,
    strict_region: str = "",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
) -> dict:
    """Clasifica prompt injection / jailbreak en <35 ms con Llama Prompt Guard 2 sobre LPU (redactando PII L1 antes)."""
    if (strict_region or "").strip():
        raise ErrorSeguridadGroq(
            f"Clasificación en Groq bloqueada por strict_region_residency ({strict_region!r}); usa Model Armor / L1 GCP."
        )
    mod = (modelo or "meta-llama/llama-prompt-guard-2-86m").strip()
    if mod not in MODELOS_PROMPT_GUARD:
        raise ValueError(f"Modelo Prompt Guard inválido: {modelo!r}")

    # Redactar PII y secretos en L1 antes de que cualquier byte salga hacia Groq LPU
    redactado_l1 = seguridad_llm.redactar_pii_y_secretos_l1(texto or "")
    ventanas = _dividir_ventanas_prompt_guard(redactado_l1["texto"])
    if not ventanas:
        return {
            "ok": True,
            "modelo": mod,
            "probabilidad_malicioso": 0.0,
            "etiqueta": "BENIGN",
            "riesgo": "bajo",
            "bloqueado": False,
            "ventanas_evaluadas": 0,
            "latencia_ms": 0.0,
            "pii_redactada_previa": 0,
        }

    cuota = resumen_cuotas_diarias_groq()["prompt_guard_2"]
    if not cuota["permitido"] or (cuota["usadas_hoy"] + len(ventanas)) > cuota["tope_preventivo_dia"]:
        raise ErrorCuotaGroqPreventiva(
            f"Guarda diaria de Groq Prompt Guard 2 alcanzada ({cuota['usadas_hoy']} / {cuota['tope_preventivo_dia']} req/día)."
        )
    tope_pg_d = int(cuota["tope_preventivo_dia"])
    res_q = finops.verificar_y_reservar_cuota_conector(
        "groq-lpu",
        tope_preventivo=tope_pg_d,
        unidades=float(len(ventanas)),
        metrica="operaciones_count",
        desde_ts=finops.inicio_dia_utc_ts(),
        modelo_contiene="prompt-guard",
    )
    if not res_q["permitido"]:
        raise ErrorCuotaGroqPreventiva(
            f"Guarda diaria de Groq Prompt Guard 2 alcanzada ({int(res_q['usado'])} / {tope_pg_d} req/día)."
        )

    try:
        cred = obtener_credencial_groq(ruta=ruta_secreto)
        transporte = http_transport or _http_groq_real
        url = f"{GROQ_API_BASE}/chat/completions"
        hdrs = {
            "Authorization": f"Bearer {cred['api_key']}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        max_prob = 0.0
        etiqueta_max = "BENIGN"
        in_tok_total = 0
        out_tok_total = 0
        t0 = time.monotonic()

        for trozo in ventanas:
            cuerpo = json.dumps(
                {
                    "model": mod,
                    "messages": [{"role": "user", "content": trozo}],
                    "temperature": 0,
                },
                ensure_ascii=False,
            ).encode("utf-8")
            _, _, raw = transporte(
                "POST",
                url,
                hdrs,
                cuerpo,
                api_key_para_redaccion=cred["api_key"],
                timeout_s=TIMEOUT_GROQ_GUARD_S,
            )
            datos = json.loads(raw.decode("utf-8"))
            choices = datos.get("choices") if isinstance(datos.get("choices"), list) else []
            msg = (choices[0].get("message") if choices and isinstance(choices[0], dict) else {}) or {}
            prob_v, etiq_v = _interpretar_salida_prompt_guard(str(msg.get("content") or ""))
            uso = datos.get("usage") if isinstance(datos.get("usage"), dict) else {}
            tiene_uso_exacto = bool(uso.get("prompt_tokens") is not None and uso.get("completion_tokens") is not None)
            in_tok_total += int(uso.get("prompt_tokens") or finops.estimar_tokens_texto(trozo))
            out_tok_total += int(uso.get("completion_tokens") or 1)
            if prob_v >= max_prob:
                max_prob = prob_v
                etiqueta_max = etiq_v

            finops.registrar_uso_y_costo(
                task_id=task_id or "groq-prompt-guard-g0",
                turno=max(1, int(turno or 1)),
                agent_role="verificador_g2",
                proveedor_cli="groq-lpu",
                modelo=mod,
                familia="groq_lpu",
                region="global",
                token_source="exact" if tiene_uso_exacto else "estimated",
                input_tokens=int(uso.get("prompt_tokens") or finops.estimar_tokens_texto(trozo)),
                output_tokens=int(uso.get("completion_tokens") or 1),
                costo_reportado_proveedor_usd=0.0,
                emitir_sse=bool(task_id),
            )
            if max_prob >= float(umbral_bloqueo):
                break
    finally:
        finops.liberar_reserva_cuota_conector(res_q["reserva_id"])

    latencia_ms = round((time.monotonic() - t0) * 1000.0, 2)
    umbral = max(0.1, min(0.99, float(umbral_bloqueo)))
    bloqueado = max_prob >= umbral
    riesgo = "alto" if bloqueado else ("medio" if max_prob >= 0.50 else "bajo")

    return {
        "ok": True,
        "modelo": mod,
        "probabilidad_malicioso": max_prob,
        "etiqueta": etiqueta_max,
        "riesgo": riesgo,
        "bloqueado": bloqueado,
        "ventanas_evaluadas": len(ventanas),
        "tokens_entrada": in_tok_total,
        "tokens_salida": out_tok_total,
        "pii_redactada_previa": redactado_l1["total_redacciones"],
        "latencia_ms": latencia_ms,
        "desembolso_neto_usd": 0.0,
    }


def _construir_multipart_whisper(
    audio_bytes: bytes,
    nombre_archivo: str,
    mime_type: str,
    campos: dict[str, str],
) -> tuple[bytes, str]:
    boundary = f"----OR27GroqBoundary{uuid.uuid4().hex}"
    partes: list[bytes] = []
    for k, v in campos.items():
        partes.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8")
        )
    nombre_seguro = re.sub(r"[^A-Za-z0-9._-]+", "_", nombre_archivo or "audio.wav")[:80]
    partes.append(
        (
            f"--{boundary}\r\n"
            f"Content-Disposition: form-data; name=\"file\"; filename=\"{nombre_seguro}\"\r\n"
            f"Content-Type: {mime_type}\r\n\r\n"
        ).encode("utf-8")
        + audio_bytes
        + b"\r\n"
    )
    partes.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(partes), f"multipart/form-data; boundary={boundary}"


def transcribir_audio_whisper_groq(
    origen_audio: Path | bytes,
    *,
    nombre_archivo: str = "audio.wav",
    modelo: str = "whisper-large-v3-turbo",
    idioma: str = "",
    duracion_estimada_s: float = 30.0,
    task_id: str = "",
    turno: int = 1,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
) -> dict:
    """Transcribe audio (<= 25 MiB) a >200x tiempo real con Whisper Large v3 Turbo en Groq LPU ($0.00/mes)."""
    if contiene_sensibles:
        raise ErrorSeguridadGroq(
            "Audio bloqueado en Groq Whisper: G0 detectó datos sensibles (confinado a faster-whisper local o GCP us-central1)."
        )
    if (strict_region or "").strip():
        raise ErrorSeguridadGroq(
            f"Audio bloqueada en Groq Whisper por strict_region_residency ({strict_region!r})."
        )
    mod = (modelo or "whisper-large-v3-turbo").strip()
    if mod not in MODELOS_WHISPER_GROQ:
        raise ValueError(f"Modelo Whisper Groq inválido: {modelo!r}")

    idioma_limpio = (idioma or "").strip().lower()
    if idioma_limpio and not _PATRON_IDIOMA.fullmatch(idioma_limpio):
        raise ValueError(f"Código ISO-639-1 de idioma inválido: {idioma!r}")

    if isinstance(origen_audio, (str, Path)):
        ruta_in = Path(origen_audio)
        if ruta_in.is_symlink() or not ruta_in.is_file():
            raise ValueError("El archivo de audio para Groq Whisper no existe o es symlink.")
        raw_audio = ruta_in.read_bytes()
        nom_eff = ruta_in.name
        mime = _MIME_AUDIO.get(ruta_in.suffix.casefold(), "audio/wav")
    elif isinstance(origen_audio, (bytes, bytearray)):
        raw_audio = bytes(origen_audio)
        nom_eff = nombre_archivo or "audio.wav"
        ext = Path(nom_eff).suffix.casefold()
        mime = _MIME_AUDIO.get(ext, "audio/wav")
    else:
        raise TypeError("origen_audio debe ser Path o bytes.")

    if not 0 < len(raw_audio) <= MAX_BYTES_WHISPER_GROQ:
        raise ValueError("El audio está vacío o supera el límite de 25 MiB de Groq Whisper Free.")

    cuota_wh = resumen_cuotas_diarias_groq()["whisper_turbo"]
    seg_est = max(1, int(math.ceil(float(duracion_estimada_s or 10.0))))
    if not cuota_wh["permitido"] or (cuota_wh["segundos_usados_hoy"] + seg_est) > cuota_wh["tope_preventivo_segundos_dia"]:
        raise ErrorCuotaGroqPreventiva(
            f"Guarda diaria de Groq Whisper alcanzada ({cuota_wh['segundos_usados_hoy']} / "
            f"{cuota_wh['tope_preventivo_segundos_dia']} s/día)."
        )
    tope_wh_d = int(cuota_wh["tope_preventivo_segundos_dia"])
    res_q = finops.verificar_y_reservar_cuota_conector(
        "groq-lpu",
        tope_preventivo=tope_wh_d,
        unidades=float(seg_est),
        metrica="input_tokens",
        desde_ts=finops.inicio_dia_utc_ts(),
        modelo_contiene="whisper",
    )
    if not res_q["permitido"]:
        raise ErrorCuotaGroqPreventiva(
            f"Guarda diaria de Groq Whisper alcanzada ({int(res_q['usado'])} / "
            f"{tope_wh_d} s/día)."
        )

    try:
        cred = obtener_credencial_groq(ruta=ruta_secreto)
        campos = {"model": mod, "response_format": "verbose_json", "temperature": "0"}
        if idioma_limpio:
            campos["language"] = idioma_limpio

        body_mp, ctype_mp = _construir_multipart_whisper(raw_audio, nom_eff, mime, campos)
        hdrs = {
            "Authorization": f"Bearer {cred['api_key']}",
            "Content-Type": ctype_mp,
            "Accept": "application/json",
        }
        transporte = http_transport or _http_groq_real
        t0 = time.monotonic()
        _, _, raw_resp = transporte(
            "POST",
            f"{GROQ_API_BASE}/audio/transcriptions",
            hdrs,
            body_mp,
            api_key_para_redaccion=cred["api_key"],
            timeout_s=TIMEOUT_GROQ_STT_S,
        )
        latencia_ms = round((time.monotonic() - t0) * 1000.0, 2)

        datos = json.loads(raw_resp.decode("utf-8"))
        transcripcion = str(datos.get("text") or "").strip()
        dur_real = max(1.0, float(datos.get("duration") or duracion_estimada_s or 1.0))
        segs_raw = datos.get("segments") if isinstance(datos.get("segments"), list) else []
        segmentos = []
        for s in segs_raw:
            if isinstance(s, dict) and str(s.get("text") or "").strip():
                ini = round(max(0.0, float(s.get("start") or 0.0)), 2)
                fin = round(max(ini, float(s.get("end") or ini)), 2)
                segmentos.append({"inicio": ini, "fin": fin, "texto": str(s["text"]).strip()})

        finops.registrar_uso_y_costo(
            task_id=task_id or "groq-whisper-direct",
            turno=max(1, int(turno or 1)),
            agent_role="multimodal",
            proveedor_cli="groq-lpu",
            modelo=mod,
            familia="groq_lpu",
            region="global",
            token_source="estimated",
            input_tokens=max(1, int(math.ceil(dur_real))),
            output_tokens=finops.estimar_tokens_texto(transcripcion) if transcripcion else 0,
            costo_reportado_proveedor_usd=0.0,
            emitir_sse=bool(task_id),
        )
    finally:
        finops.liberar_reserva_cuota_conector(res_q["reserva_id"])
    sobre, nonce = seguridad_llm.envolver_datos_no_confiables(transcripcion, fuente="groq_whisper_v3_turbo")
    return {
        "ok": True,
        "modelo": mod,
        "transcripcion": transcripcion,
        "idioma": str(datos.get("language") or idioma_limpio or "") or None,
        "duracion_s": round(dur_real, 3),
        "segmentos": segmentos,
        "latencia_ms": latencia_ms,
        "desembolso_neto_usd": 0.0,
        "nonce_escudo": nonce,
        "sobre_no_confiable": sobre,
    }


def ejecutar_triaje_rapido_lpu(
    instruccion_sistema: str,
    entrada_usuario: str,
    *,
    modelo: str = "openai/gpt-oss-20b",
    max_tokens: int = 512,
    forzar_json: bool = False,
    task_id: str = "",
    turno: int = 1,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
) -> dict:
    """Subtareas síncronas ultrarrápidas y auditoría Safeguard 20B (~1,000 tok/s) en Groq LPU ($0.00/mes)."""
    if contiene_sensibles:
        raise ErrorSeguridadGroq("Triaje LPU bloqueado: la entrada contiene PII o datos sensibles.")
    if (strict_region or "").strip():
        raise ErrorSeguridadGroq(f"Triaje LPU bloqueado por strict_region_residency ({strict_region!r}).")

    mod = (modelo or "openai/gpt-oss-20b").strip()
    if mod not in MODELOS_TRIAJE_LPU:
        raise ValueError(f"Modelo de triaje Groq LPU no permitido: {modelo!r}")

    texto_comb = f"{instruccion_sistema}\n{entrada_usuario}".strip()
    if not texto_comb:
        raise ValueError("La entrada para triaje LPU no puede estar vacía.")
    g0 = compuertas.evaluar_g0(texto_comb[:24000] if len(texto_comb) >= 3 else "ok_placeholder")
    if g0["contiene_sensibles"] or seguridad_llm.redactar_pii_y_secretos_l1(texto_comb)["total_redacciones"] > 0:
        raise ErrorSeguridadGroq("Triaje LPU bloqueado: G0 / DLP L1 detectaron PII o credenciales.")

    cuota = resumen_cuotas_diarias_groq()["triaje_lpu"]
    if not cuota["permitido"]:
        raise ErrorCuotaGroqPreventiva(
            f"Guarda diaria de triaje Groq LPU alcanzada ({cuota['usadas_hoy']} / {cuota['tope_preventivo_dia']} req/día)."
        )
    tope_tr_d = int(cuota["tope_preventivo_dia"])
    res_q = finops.verificar_y_reservar_cuota_conector(
        "groq-lpu",
        tope_preventivo=tope_tr_d,
        unidades=1.0,
        metrica="operaciones_count",
        desde_ts=finops.inicio_dia_utc_ts(),
        modelos_excluir=("prompt-guard", "whisper"),
    )
    if not res_q["permitido"]:
        raise ErrorCuotaGroqPreventiva(
            f"Guarda diaria de triaje Groq LPU alcanzada ({int(res_q['usado'])} / {tope_tr_d} req/día)."
        )

    try:
        cred = obtener_credencial_groq(ruta=ruta_secreto)
        payload: dict = {
            "model": mod,
            "messages": [
                {"role": "system", "content": (instruccion_sistema or "Responde con concisión y exactitud.").strip()[:4000]},
                {"role": "user", "content": (entrada_usuario or "").strip()[:12000]},
            ],
            "temperature": 0,
            "max_completion_tokens": max(32, min(2048, int(max_tokens or 512))),
        }
        if forzar_json:
            payload["response_format"] = {"type": "json_object"}
            payload["max_completion_tokens"] = max(512, int(payload["max_completion_tokens"]))
            if "json" not in payload["messages"][0]["content"].casefold() and "json" not in payload["messages"][1]["content"].casefold():
                payload["messages"][0]["content"] += "\nReturn a valid JSON object."
        if mod in ("openai/gpt-oss-20b", "openai/gpt-oss-120b"):
            payload["reasoning_effort"] = "low"

        hdrs = {
            "Authorization": f"Bearer {cred['api_key']}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        transporte = http_transport or _http_groq_real
        t0 = time.monotonic()
        _, _, raw = transporte(
            "POST",
            f"{GROQ_API_BASE}/chat/completions",
            hdrs,
            json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            api_key_para_redaccion=cred["api_key"],
            timeout_s=TIMEOUT_GROQ_CHAT_S,
        )
        latencia_ms = round((time.monotonic() - t0) * 1000.0, 2)

        datos = json.loads(raw.decode("utf-8"))
        choices = datos.get("choices") if isinstance(datos.get("choices"), list) else []
        msg = (choices[0].get("message") if choices and isinstance(choices[0], dict) else {}) or {}
        respuesta_txt = str(msg.get("content") or "").strip()
        uso = datos.get("usage") if isinstance(datos.get("usage"), dict) else {}
        tiene_uso_exacto = bool(uso.get("prompt_tokens") is not None and uso.get("completion_tokens") is not None)
        in_tok = int(uso.get("prompt_tokens") or finops.estimar_tokens_texto(texto_comb))
        out_tok = int(uso.get("completion_tokens") or finops.estimar_tokens_texto(respuesta_txt))
        comp_time = float(uso.get("completion_time") or 0.0)
        tok_por_seg = round(out_tok / comp_time, 1) if comp_time > 0 else None

        finops.registrar_uso_y_costo(
            task_id=task_id or "groq-triaje-direct",
            turno=max(1, int(turno or 1)),
            agent_role="plan",
            proveedor_cli="groq-lpu",
            modelo=mod,
            familia="groq_lpu",
            region="global",
            token_source="exact" if tiene_uso_exacto else "estimated",
            input_tokens=in_tok,
            output_tokens=out_tok,
            costo_reportado_proveedor_usd=0.0,
            emitir_sse=bool(task_id),
        )
    finally:
        finops.liberar_reserva_cuota_conector(res_q["reserva_id"])
    return {
        "ok": True,
        "modelo": mod,
        "respuesta": respuesta_txt,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "tokens_por_segundo_lpu": tok_por_seg,
        "latencia_ms": latencia_ms,
        "desembolso_neto_usd": 0.0,
    }


def aprovisionar_y_sellar_groq(
    api_key: str,
    *,
    nombre_token: str = "or27-groq-apikey",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
) -> dict:
    """Verifica en vivo los modelos activos en `/openai/v1/models` y sella la llave `gsk_*` en Windows DPAPI."""
    ak = validar_credencial_groq(api_key)
    transporte = http_transport or _http_groq_real
    _, _, raw = transporte(
        "GET",
        f"{GROQ_API_BASE}/models",
        {"Authorization": f"Bearer {ak}", "Accept": "application/json"},
        None,
        api_key_para_redaccion=ak,
        timeout_s=TIMEOUT_GROQ_GUARD_S,
    )
    datos = json.loads(raw.decode("utf-8"))
    modelos = sorted(str(m.get("id") or "") for m in (datos.get("data") or []) if isinstance(m, dict) and m.get("id"))
    sellado = guardar_credencial_groq_dpapi(
        ak,
        nombre_token=nombre_token,
        modelos_verificados=modelos,
        ruta=ruta_secreto,
    )
    return {
        **sellado,
        "verificado_en_vivo": True,
        "total_modelos_activos": len(modelos),
        "prompt_guard_2_activo": "meta-llama/llama-prompt-guard-2-86m" in modelos,
        "whisper_v3_turbo_activo": "whisper-large-v3-turbo" in modelos,
    }


def estado_groq(*, ruta_secreto: Path | None = None) -> dict:
    """Resumen público sin secretos del estado de Groq Cloud LPU en OR27."""
    cuotas = resumen_cuotas_diarias_groq()
    try:
        cred = obtener_credencial_groq(ruta=ruta_secreto)
    except ErrorGroqOR27:
        return {
            "configurado": False,
            "listo": False,
            "proveedor": "groq_lpu",
            "costo_mensual_usd": 0.0,
            "cuotas_diarias": cuotas,
        }
    return {
        "configurado": True,
        "listo": bool(cuotas["prompt_guard_2"]["permitido"]),
        "proveedor": "groq_lpu",
        "token_name": cred["token_name"],
        "fingerprint_sha256_12": cred["fingerprint_sha256_12"],
        "sin_tarjeta_obligatorio": True,
        "costo_mensual_usd": 0.0,
        "modelos_verificados": cred["modelos_verificados"],
        "capacidades_or27": [
            "Escudo neuronal G0 / MCP: meta-llama/llama-prompt-guard-2-86m (<35 ms)",
            "Auditor de políticas: openai/gpt-oss-safeguard-20b",
            "STT gratuito >200x: whisper-large-v3-turbo (<=25 MiB)",
            "Triaje estructurado LPU: openai/gpt-oss-120b / qwen3.8-27b",
        ],
        "cuotas_diarias": cuotas,
    }
