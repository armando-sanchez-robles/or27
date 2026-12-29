"""Integración Zero-Trust de Deepgram Nova-3 (STT Masivo + Diarización) y Aura-2/Aura (TTS <300 ms) en OR27 (Fase 2.4 · ADR-021).

Garantías arquitectónicas y financieras:
1. Custodia cifrada con Windows DPAPI (`%LOCALAPPDATA%\\OR27\\seguridad\\deepgram-token.dpapi`), cero llaves en Git,
   archivos `.env`, tests o logs.
2. Bolsa promocional gratuita de **$200.00 USD sin caducidad y sin tarjeta**, protegida por un tope preventivo duro
   local acumulado (histórico total) en **$190.00 USD** leído desde `inventario/precios_modelos.json`.
3. Lista blanca estricta anti-SSRF hacia `https://api.deepgram.com/v1/...` (puerto 443, sin credenciales en URL).
4. Confinamiento automático de datos sensibles: si `G0` o DLP L1 detectan PII/secretos (`contiene_sensibles=True`) o
   si la tarea exige `strict_region_residency`, bloquea el envío a Deepgram para mantener el audio/texto confinado en
   cómputo local (`faster-whisper`) o GCP Enterprise (`us-central1`).
5. Audio masivo (`> 50 MiB`, hasta `250 MiB` y `4 horas`): transcodificación local efímera a `Opus/OGG` 32 kbps mono
   16 kHz cuando el adjunto sin comprimir supera `25 MiB`, diarización multi-hablante (`Nova-3`) y escudo anti-injection
   `<datos_no_confiables_or27 nonce="...">`.
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from typing import Callable
import urllib.error
import urllib.parse
import urllib.request

from . import compuertas, finops, seguridad_llm
from .seguridad_azure import desproteger, proteger, restringir_acl

DEEPGRAM_API_BASE = "https://api.deepgram.com/v1"
TIMEOUT_DEEPGRAM_META_S = 20.0
TIMEOUT_DEEPGRAM_STT_S = 240.0
TIMEOUT_DEEPGRAM_TTS_S = 45.0
TIMEOUT_COMPRESION_OPUS_S = 180

MAX_BYTES_DEEPGRAM = 250 * 1024 * 1024  # 250 MiB
MAX_SEGUNDOS_DEEPGRAM = 4 * 3600  # 4 horas (14,400 s)
UMBRAL_COMPRESION_OPUS_BYTES = 25 * 1024 * 1024  # >25 MiB comprime localmente a Opus 32k mono
MAX_CARACTERES_TTS = 2000

VOCES_AURA_PERMITIDAS = (
    "aura-2-selena-es",
    "aura-2-nestor-es",
    "aura-2-celeste-es",
    "aura-2-estrella-es",
    "aura-2-javier-es",
    "aura-2-thalia-en",
    "aura-2-andromeda-en",
    "aura-2-apollo-en",
    "aura-asteria-en",
    "aura-luna-en",
    "aura-orion-en",
    "aura-helios-en",
)

_MIME_POR_EXT = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
    ".aac": "audio/aac",
    ".m4a": "audio/mp4",
    ".webm": "audio/webm",
}
_PATRON_API_KEY_DEEPGRAM = re.compile(r"^(?:[0-9a-fA-F]{40}|(?:dg_)?[A-Za-z0-9_-]{32,128})$")
_PATRON_IDIOMA_BCP47 = re.compile(r"^[a-zA-Z]{2,3}(?:-[a-zA-Z0-9]{2,8})?$")
_OCULTO = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class ErrorDeepgramOR27(RuntimeError):
    """Error operativo sanitizado de Deepgram (jamás expone la llave API ni tokens)."""


class ErrorSeguridadDeepgram(PermissionError):
    """Violación Zero-Trust: anti-SSRF, PII/secretos en G0/DLP L1 o residencia regional estricta."""


class ErrorCuotaDeepgramPreventiva(PermissionError):
    """Bloqueo preventivo local al alcanzar el tope de $190.00 USD sobre la bolsa gratuita de $200.00 USD."""


def ruta_secreto_deepgram() -> Path:
    override = (os.getenv("OR27_DEEPGRAM_SECRET_PATH") or "").strip()
    if override:
        return Path(override)
    if os.name == "nt" and os.getenv("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "deepgram-token.dpapi"
    base_posix = Path(os.getenv("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base_posix / "or27" / "seguridad" / "deepgram-token.sec"


def validar_credencial_deepgram(api_key: str) -> str:
    ak = (api_key or "").strip()
    if "\ufeff" in ak or "\x00" in ak:
        raise ErrorDeepgramOR27("Se detectó BOM o bytes nulos en la credencial de Deepgram.")
    if not _PATRON_API_KEY_DEEPGRAM.fullmatch(ak):
        raise ErrorDeepgramOR27("Formato de API Key de Deepgram inválido.")
    return ak


def validar_url_deepgram_segura(url: str) -> str:
    """Garantiza anti-SSRF estricto hacia `https://api.deepgram.com/v1/...` en puerto 443."""
    texto = (url or "").strip()
    parsed = urllib.parse.urlsplit(texto)
    host = (parsed.hostname or "").casefold()
    if parsed.scheme != "https" or parsed.port not in (None, 443):
        raise ErrorSeguridadDeepgram(f"URL bloqueada fuera de HTTPS Deepgram: {url!r}")
    if parsed.username or parsed.password or parsed.fragment or ".." in parsed.path:
        raise ErrorSeguridadDeepgram("Credenciales en URL, fragmentos o path traversal prohibidos en cliente Deepgram.")
    if host == "api.deepgram.com" and (parsed.path == "/v1" or parsed.path.startswith("/v1/")):
        return texto
    raise ErrorSeguridadDeepgram(f"Host o ruta no autorizada en lista blanca Deepgram: {host}{parsed.path}")


def huella_credencial_deepgram(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("ascii")).hexdigest()[:12]


def _sanitizar_mensaje_error(mensaje: str, api_key: str = "") -> str:
    limpio = str(mensaje or "").strip()
    if api_key and len(api_key) >= 8:
        limpio = limpio.replace(api_key, "[REDACTED_DEEPGRAM_KEY]")
    limpio = re.sub(r"(?i)\bToken\s+[0-9a-fA-F]{24,128}\b", "Token [REDACTED]", limpio)
    return limpio[:400]


def _proteger_blob_deepgram(raw: bytes) -> tuple[bytes, str]:
    if os.name == "nt":
        return proteger(raw), "dpapi_windows"
    sobre = json.dumps({"modo": "posix_0600", "b64": base64.b64encode(raw).decode("ascii")}).encode("utf-8")
    return sobre, "posix_0600"


def _desproteger_blob_deepgram(blob: bytes) -> bytes:
    if os.name == "nt":
        return desproteger(blob)
    datos = json.loads(blob.decode("utf-8"))
    if not isinstance(datos, dict) or datos.get("modo") != "posix_0600":
        raise ErrorDeepgramOR27("Sobre de credencial local de Deepgram inválido.")
    return base64.b64decode(str(datos.get("b64") or ""))


def guardar_credencial_deepgram_dpapi(
    api_key: str,
    *,
    nombre_token: str = "or27-deepgram-apikey",
    project_id: str = "",
    project_name: str = "",
    balance_verificado_usd: float | None = None,
    unidad_balance: str = "usd",
    ruta: Path | None = None,
) -> dict:
    """Cifra y sella la credencial de Deepgram en Windows DPAPI fuera de Git y OneDrive. Cero secretos en salida."""
    ak = validar_credencial_deepgram(api_key)
    destino = Path(ruta) if ruta is not None else ruta_secreto_deepgram()
    destino.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        restringir_acl(destino.parent)
    else:
        os.chmod(destino.parent, 0o700)

    payload = {
        "provider": "deepgram",
        "sin_tarjeta_obligatorio": True,
        "token_name": (nombre_token or "or27-deepgram-apikey").strip()[:80],
        "api_key": ak,
        "project_id": (project_id or "").strip()[:80],
        "project_name": (project_name or "").strip()[:120],
        "balance_verificado_usd": round(float(balance_verificado_usd), 4) if balance_verificado_usd is not None else None,
        "unidad_balance": (unidad_balance or "usd").strip()[:20],
        "updated_at": time.time(),
    }
    cifrado, esquema = _proteger_blob_deepgram(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    temporal: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=destino.parent, prefix="deepgram-", delete=False) as fh:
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
        "project_id": payload["project_id"],
        "project_name": payload["project_name"],
        "balance_verificado_usd": payload["balance_verificado_usd"],
        "fingerprint_sha256_12": huella_credencial_deepgram(ak),
    }


def obtener_credencial_deepgram(*, ruta: Path | None = None) -> dict:
    """Recupera en memoria el paquete cifrado de Deepgram desde DPAPI."""
    origen = Path(ruta) if ruta is not None else ruta_secreto_deepgram()
    if not origen.is_file():
        raise ErrorDeepgramOR27("No hay credencial de Deepgram sellada en DPAPI.")
    try:
        datos = json.loads(_desproteger_blob_deepgram(origen.read_bytes()).decode("utf-8"))
    except Exception as exc:
        raise ErrorDeepgramOR27("No se pudo descifrar el almacén DPAPI de Deepgram.") from exc
    ak = validar_credencial_deepgram(datos.get("api_key", ""))
    return {
        "api_key": ak,
        "token_name": str(datos.get("token_name") or "or27-deepgram-apikey"),
        "project_id": str(datos.get("project_id") or ""),
        "project_name": str(datos.get("project_name") or ""),
        "balance_verificado_usd": datos.get("balance_verificado_usd"),
        "unidad_balance": str(datos.get("unidad_balance") or "usd"),
        "fuente": "dpapi_local",
        "fingerprint_sha256_12": huella_credencial_deepgram(ak),
    }


def deepgram_disponible(*, ruta_secreto: Path | None = None) -> bool:
    try:
        cred = obtener_credencial_deepgram(ruta=ruta_secreto)
        return bool(cred.get("api_key"))
    except ErrorDeepgramOR27:
        return False


def auditar_seguridad_carga_deepgram(
    *,
    texto_opcional: str = "",
    contiene_sensibles: bool = False,
    strict_region: str = "",
) -> None:
    """Confinamiento Zero-Trust: impide enviar audio/texto sensible o con residencia regional estricta fuera de GCP/host."""
    if contiene_sensibles:
        raise ErrorSeguridadDeepgram(
            "Carga bloqueada en Deepgram: G0 detectó PII o datos sensibles (audio/voz confinados a cómputo local o GCP us-central1)."
        )
    if (strict_region or "").strip():
        raise ErrorSeguridadDeepgram(
            f"Carga bloqueada en Deepgram por política strict_region_residency ({strict_region!r}); usa Vertex AI us-central1."
        )
    muestra = (texto_opcional or "").strip()
    if muestra:
        g0 = compuertas.evaluar_g0(muestra[:24000] if len(muestra) >= 3 else "ok_placeholder")
        red = seguridad_llm.redactar_pii_y_secretos_l1(muestra)
        if g0["contiene_sensibles"] or red["total_redacciones"] > 0:
            raise ErrorSeguridadDeepgram(
                "Texto bloqueado en Deepgram Aura TTS: G0 / DLP L1 detectaron PII o secretos."
            )


def calcular_costo_stt_deepgram(
    duracion_segundos: float,
    *,
    multilingue: bool = True,
    diarizar: bool = True,
    catalogo: dict | None = None,
) -> float:
    """Calcula el costo exacto de Nova-3 STT leyendo tarifas exclusivamente desde `inventario/precios_modelos.json`."""
    cat = catalogo or finops.cargar_catalogo_precios()
    tarifas = cat.get("cuotas_deepgram") if isinstance(cat.get("cuotas_deepgram"), dict) else {}
    minutos = max(0.0, float(duracion_segundos)) / 60.0
    tasa_base = float(
        tarifas.get("nova_3_multilingue_minuto_usd" if multilingue else "nova_3_monolingue_minuto_usd", 0.0)
    )
    tasa_diar = float(tarifas.get("diarizacion_addon_minuto_usd", 0.0)) if diarizar else 0.0
    return round(minutos * (tasa_base + tasa_diar), 8)


def calcular_costo_tts_deepgram(
    num_caracteres: int,
    *,
    modelo: str = "aura-2-selena-es",
    catalogo: dict | None = None,
) -> float:
    """Calcula el costo exacto de Aura-2 / Aura-1 TTS leyendo tarifas desde `inventario/precios_modelos.json`."""
    cat = catalogo or finops.cargar_catalogo_precios()
    tarifas = cat.get("cuotas_deepgram") if isinstance(cat.get("cuotas_deepgram"), dict) else {}
    chars = max(0, int(num_caracteres))
    es_aura2 = (modelo or "").strip().casefold().startswith("aura-2-")
    tasa_1k = float(tarifas.get("aura_2_tts_por_1k_chars_usd" if es_aura2 else "aura_1_tts_por_1k_chars_usd", 0.0))
    return round((chars / 1000.0) * tasa_1k, 8)


def _http_deepgram_real(
    metodo: str,
    url: str,
    headers: dict[str, str],
    cuerpo: bytes | None = None,
    *,
    timeout_s: float = TIMEOUT_DEEPGRAM_META_S,
) -> tuple[int, dict[str, str], bytes]:
    url_segura = validar_url_deepgram_segura(url)
    req = urllib.request.Request(url_segura, data=cuerpo, method=metodo.upper())
    req.add_header("User-Agent", "OR27-ZeroTrust-Audio/5.0")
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
        raise ErrorDeepgramOR27(f"HTTP {exc.code} desde Deepgram API: {_sanitizar_mensaje_error(detalle)}") from exc
    except urllib.error.URLError as exc:
        raise ErrorDeepgramOR27(f"Error de red hacia Deepgram API: {_sanitizar_mensaje_error(str(exc.reason))}") from exc


def consultar_proyectos_y_saldo_deepgram(
    api_key: str,
    *,
    http_transport: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
) -> dict:
    """Consulta proyectos y saldo real de créditos en `api.deepgram.com/v1/projects` sin exponer la llave."""
    ak = validar_credencial_deepgram(api_key)
    transporte = http_transport or _http_deepgram_real
    hdrs = {"Authorization": f"Token {ak}", "Accept": "application/json"}
    _, _, raw_proj = transporte("GET", f"{DEEPGRAM_API_BASE}/projects", hdrs, None, timeout_s=TIMEOUT_DEEPGRAM_META_S)
    datos_proj = json.loads(raw_proj.decode("utf-8"))
    proyectos = datos_proj.get("projects") if isinstance(datos_proj, dict) else []
    if not isinstance(proyectos, list) or not proyectos:
        return {"project_id": "", "project_name": "", "balance_total_usd": None, "unidad": "usd", "balances": 0}

    p0 = proyectos[0] if isinstance(proyectos[0], dict) else {}
    pid = str(p0.get("project_id") or "").strip()
    pname = str(p0.get("name") or "").strip()
    balance_total: float | None = None
    unidad = "usd"
    num_balances = 0
    if pid and re.fullmatch(r"[0-9a-fA-F-]{16,64}", pid):
        try:
            _, _, raw_bal = transporte(
                "GET",
                f"{DEEPGRAM_API_BASE}/projects/{pid}/balances",
                hdrs,
                None,
                timeout_s=TIMEOUT_DEEPGRAM_META_S,
            )
            datos_bal = json.loads(raw_bal.decode("utf-8"))
            lista_bal = datos_bal.get("balances") if isinstance(datos_bal, dict) else []
            if isinstance(lista_bal, list) and lista_bal:
                num_balances = len(lista_bal)
                acum = 0.0
                for b in lista_bal:
                    if isinstance(b, dict) and b.get("amount") is not None:
                        acum += float(b["amount"])
                        if b.get("units"):
                            unidad = str(b["units"]).strip().casefold()
                balance_total = round(acum, 4)
        except Exception:
            balance_total = None

    return {
        "project_id": pid,
        "project_name": pname,
        "balance_total_usd": balance_total,
        "unidad": unidad,
        "balances": num_balances,
    }


def aprovisionar_y_sellar_deepgram(
    api_key: str,
    *,
    nombre_token: str = "or27-deepgram-apikey",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
) -> dict:
    """Verifica en vivo la llave Deepgram contra `/v1/projects` + `/balances` y la sella en Windows DPAPI."""
    ak = validar_credencial_deepgram(api_key)
    remoto = consultar_proyectos_y_saldo_deepgram(ak, http_transport=http_transport)
    sellado = guardar_credencial_deepgram_dpapi(
        ak,
        nombre_token=nombre_token,
        project_id=remoto["project_id"],
        project_name=remoto["project_name"],
        balance_verificado_usd=remoto["balance_total_usd"],
        unidad_balance=remoto["unidad"],
        ruta=ruta_secreto,
    )
    return {
        **sellado,
        "verificado_en_vivo": True,
        "balances_detectados": remoto["balances"],
    }


def _comprimir_audio_masivo_opus(entrada: Path, carpeta_trabajo: Path) -> tuple[bytes, str]:
    """Transcodifica adjuntos grandes (>25 MiB) a Opus/OGG 32 kbps mono 16 kHz antes de subirlos a Nova-3."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return entrada.read_bytes(), _MIME_POR_EXT.get(entrada.suffix.casefold(), "application/octet-stream")
    carpeta_trabajo.mkdir(parents=True, exist_ok=True)
    destino_ogg = carpeta_trabajo / "or27_upload_compacto.ogg"
    cmd = [
        ffmpeg_bin,
        "-nostdin",
        "-y",
        "-v",
        "error",
        "-threads",
        "2",
        "-protocol_whitelist",
        "file",
        "-i",
        str(entrada),
        "-map",
        "0:a:0",
        "-vn",
        "-sn",
        "-dn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "libopus",
        "-b:a",
        "32k",
        str(destino_ogg),
    ]
    try:
        res = subprocess.run(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=TIMEOUT_COMPRESION_OPUS_S,
            creationflags=_OCULTO,
        )
        if res.returncode == 0 and destino_ogg.is_file() and destino_ogg.stat().st_size > 0:
            datos = destino_ogg.read_bytes()
            destino_ogg.unlink(missing_ok=True)
            return datos, "audio/ogg"
    except (OSError, subprocess.TimeoutExpired):
        pass
    finally:
        destino_ogg.unlink(missing_ok=True)
    return entrada.read_bytes(), _MIME_POR_EXT.get(entrada.suffix.casefold(), "application/octet-stream")


def _extraer_resultado_nova3(respuesta: dict) -> dict:
    meta = respuesta.get("metadata") if isinstance(respuesta.get("metadata"), dict) else {}
    results = respuesta.get("results") if isinstance(respuesta.get("results"), dict) else {}
    canales = results.get("channels") if isinstance(results.get("channels"), list) else []
    c0 = canales[0] if canales and isinstance(canales[0], dict) else {}
    alts = c0.get("alternatives") if isinstance(c0.get("alternatives"), list) else []
    alt0 = alts[0] if alts and isinstance(alts[0], dict) else {}

    transcripcion_plana = str(alt0.get("transcript") or "").strip()
    idioma = str(c0.get("detected_language") or alt0.get("languages", [""])[0] if isinstance(alt0.get("languages"), list) and alt0.get("languages") else c0.get("detected_language") or "").strip() or None
    conf_idioma_raw = c0.get("language_confidence")
    prob_idioma = round(float(conf_idioma_raw), 3) if isinstance(conf_idioma_raw, (int, float)) else None
    duracion_meta = max(0.0, float(meta.get("duration") or 0.0))

    utterances = results.get("utterances") if isinstance(results.get("utterances"), list) else []
    segmentos: list[dict] = []
    hablantes: set[int] = set()
    lineas_diarizadas: list[str] = []

    if utterances:
        for utt in utterances:
            if not isinstance(utt, dict):
                continue
            txt = str(utt.get("transcript") or "").strip()
            if not txt:
                continue
            ini = round(max(0.0, float(utt.get("start") or 0.0)), 2)
            fin = round(max(ini, float(utt.get("end") or ini)), 2)
            spk_raw = utt.get("speaker")
            spk = int(spk_raw) if isinstance(spk_raw, int) and spk_raw >= 0 else 0
            hablantes.add(spk)
            conf = round(float(utt.get("confidence") or 0.0), 3)
            segmentos.append(
                {
                    "inicio": ini,
                    "fin": fin,
                    "texto": txt,
                    "hablante": spk,
                    "confianza": conf,
                }
            )
            lineas_diarizadas.append(f"[Hablante {spk} · {ini:06.2f}s - {fin:06.2f}s] {txt}")
    else:
        palabras = alt0.get("words") if isinstance(alt0.get("words"), list) else []
        if palabras:
            actual_spk: int | None = None
            actual_ini = 0.0
            actual_fin = 0.0
            actual_tokens: list[str] = []
            for w in palabras:
                if not isinstance(w, dict):
                    continue
                palabra = str(w.get("punctuated_word") or w.get("word") or "").strip()
                if not palabra:
                    continue
                spk_w = int(w["speaker"]) if isinstance(w.get("speaker"), int) and w["speaker"] >= 0 else 0
                hablantes.add(spk_w)
                w_ini = max(0.0, float(w.get("start") or 0.0))
                w_fin = max(w_ini, float(w.get("end") or w_ini))
                if actual_spk is None:
                    actual_spk = spk_w
                    actual_ini = w_ini
                    actual_fin = w_fin
                    actual_tokens = [palabra]
                elif spk_w == actual_spk and (w_ini - actual_fin) <= 1.5 and len(actual_tokens) < 45:
                    actual_fin = w_fin
                    actual_tokens.append(palabra)
                else:
                    txt_seg = " ".join(actual_tokens)
                    ini_r, fin_r = round(actual_ini, 2), round(actual_fin, 2)
                    segmentos.append({"inicio": ini_r, "fin": fin_r, "texto": txt_seg, "hablante": actual_spk})
                    lineas_diarizadas.append(f"[Hablante {actual_spk} · {ini_r:06.2f}s - {fin_r:06.2f}s] {txt_seg}")
                    actual_spk = spk_w
                    actual_ini = w_ini
                    actual_fin = w_fin
                    actual_tokens = [palabra]
            if actual_tokens and actual_spk is not None:
                txt_seg = " ".join(actual_tokens)
                ini_r, fin_r = round(actual_ini, 2), round(actual_fin, 2)
                segmentos.append({"inicio": ini_r, "fin": fin_r, "texto": txt_seg, "hablante": actual_spk})
                lineas_diarizadas.append(f"[Hablante {actual_spk} · {ini_r:06.2f}s - {fin_r:06.2f}s] {txt_seg}")

    if not transcripcion_plana and segmentos:
        transcripcion_plana = " ".join(s["texto"] for s in segmentos)

    return {
        "request_id": str(meta.get("request_id") or ""),
        "duracion_facturada_s": round(duracion_meta, 4),
        "transcripcion": transcripcion_plana,
        "transcripcion_diarizada": "\n".join(lineas_diarizadas) if lineas_diarizadas else transcripcion_plana,
        "segmentos": segmentos,
        "hablantes_detectados": len(hablantes) if segmentos else 0,
        "idioma": idioma if transcripcion_plana else None,
        "probabilidad_idioma": prob_idioma if transcripcion_plana else None,
    }


def transcribir_audio_nova3(
    origen_audio: Path | bytes,
    *,
    mime_type: str = "audio/wav",
    duracion_estimada_s: float = 60.0,
    idioma: str = "",
    diarizar: bool = True,
    task_id: str = "",
    turno: int = 1,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    carpeta_trabajo: Path | None = None,
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
) -> dict:
    """Transcribe audio (hasta 250 MiB / 4 h) con Deepgram Nova-3 + diarización bajo tope duro de $190 USD."""
    auditar_seguridad_carga_deepgram(contiene_sensibles=contiene_sensibles, strict_region=strict_region)

    idioma_limpio = (idioma or "").strip()
    if idioma_limpio and idioma_limpio.casefold() != "auto":
        if not _PATRON_IDIOMA_BCP47.fullmatch(idioma_limpio):
            raise ValueError(f"Código de idioma inválido para Deepgram Nova-3: {idioma!r}")
        multilingue = False
    else:
        idioma_limpio = ""
        multilingue = True

    if isinstance(origen_audio, (str, Path)):
        ruta_in = Path(origen_audio)
        if ruta_in.is_symlink() or not ruta_in.is_file():
            raise ValueError("El archivo de audio para Deepgram no existe o es un enlace simbólico.")
        tam = ruta_in.stat().st_size
        if not 0 < tam <= MAX_BYTES_DEEPGRAM:
            raise ValueError("El archivo de audio está vacío o supera el límite de 250 MiB de Deepgram Nova-3.")
        # Estimación conservadora de segundos si no se midió antes (~16 KiB/s piso mínimo o duracion_estimada_s)
        dur_reserva = max(float(duracion_estimada_s or 0.0), min(float(MAX_SEGUNDOS_DEEPGRAM), tam / (32 * 1024)))
    elif isinstance(origen_audio, (bytes, bytearray)):
        tam = len(origen_audio)
        if not 0 < tam <= MAX_BYTES_DEEPGRAM:
            raise ValueError("El payload de audio está vacío o supera el límite de 250 MiB.")
        dur_reserva = max(float(duracion_estimada_s or 10.0), 1.0)
    else:
        raise TypeError("origen_audio debe ser Path o bytes.")

    if dur_reserva > MAX_SEGUNDOS_DEEPGRAM + 1:
        raise ValueError("El audio supera las 4 horas máximas permitidas en OR27.")

    costo_reserva_usd = calcular_costo_stt_deepgram(dur_reserva, multilingue=multilingue, diarizar=bool(diarizar))
    # Reserva atómica en la bolsa: cubre la compresión local (si aplica) más el timeout HTTP de la transcripción.
    plazo_reserva_s = TIMEOUT_DEEPGRAM_STT_S
    if isinstance(origen_audio, (str, Path)) and tam > UMBRAL_COMPRESION_OPUS_BYTES:
        plazo_reserva_s += TIMEOUT_COMPRESION_OPUS_S
    guarda = finops.reservar_bolsa_creditos_api(
        "deepgram-api",
        costo_peor_caso_usd=costo_reserva_usd,
        timeout_operacion_s=plazo_reserva_s,
    )
    if not guarda["permitido"]:
        raise ErrorCuotaDeepgramPreventiva(
            f"Tope preventivo acumulado de Deepgram alcanzado (${guarda['consumido_mes_usd']:.4f} + "
            f"${costo_reserva_usd:.4f} > ${guarda['tope_preventivo_usd']:.2f} USD de $200.00 gratis)."
        )

    try:
        cred = obtener_credencial_deepgram(ruta=ruta_secreto)
        if isinstance(origen_audio, (str, Path)):
            ruta_in = Path(origen_audio)
            if ruta_in.stat().st_size > UMBRAL_COMPRESION_OPUS_BYTES:
                with tempfile.TemporaryDirectory(prefix="or27-dg-opus-", dir=carpeta_trabajo) as tmp_op:
                    payload_bytes, content_type = _comprimir_audio_masivo_opus(ruta_in, Path(tmp_op))
            else:
                payload_bytes = ruta_in.read_bytes()
                content_type = _MIME_POR_EXT.get(ruta_in.suffix.casefold(), mime_type or "audio/wav")
        else:
            payload_bytes = bytes(origen_audio)
            content_type = mime_type or "audio/wav"

        params: dict[str, str] = {
            "model": "nova-3",
            "smart_format": "true",
            "punctuate": "true",
            "utterances": "true",
            "diarize": "true" if diarizar else "false",
        }
        if idioma_limpio:
            params["language"] = idioma_limpio
        else:
            params["detect_language"] = "true"

        url = f"{DEEPGRAM_API_BASE}/listen?{urllib.parse.urlencode(params)}"
        hdrs = {
            "Authorization": f"Token {cred['api_key']}",
            "Content-Type": content_type,
            "Accept": "application/json",
        }
        transporte = http_transport or _http_deepgram_real
        t0 = time.monotonic()
        _, _, raw_resp = transporte("POST", url, hdrs, payload_bytes, timeout_s=TIMEOUT_DEEPGRAM_STT_S)
        latencia_ms = round((time.monotonic() - t0) * 1000.0, 2)

        try:
            parsed_json = json.loads(raw_resp.decode("utf-8"))
        except ValueError as exc:
            raise ErrorDeepgramOR27("Respuesta JSON inválida recibida desde Deepgram Nova-3.") from exc

        extraido = _extraer_resultado_nova3(parsed_json)
        dur_facturada = extraido["duracion_facturada_s"] or max(0.1, float(duracion_estimada_s or 0.0))
        costo_real_usd = calcular_costo_stt_deepgram(dur_facturada, multilingue=multilingue, diarizar=bool(diarizar))

        finops.registrar_uso_y_costo(
            task_id=task_id or "deepgram-stt-direct",
            turno=max(1, int(turno or 1)),
            agent_role="multimodal",
            proveedor_cli="deepgram-api",
            modelo="nova-3-diarize" if diarizar else "nova-3",
            familia="deepgram",
            region="global",
            token_source="estimated",
            input_tokens=max(1, int(math.ceil(dur_facturada))),
            output_tokens=finops.estimar_tokens_texto(extraido["transcripcion"]) if extraido["transcripcion"] else 0,
            costo_reportado_proveedor_usd=costo_real_usd,
            emitir_sse=bool(task_id),
        )
    finally:
        # El costo real ya quedó en cost_ledger (o la llamada falló): se suelta lo apartado.
        finops.liberar_reserva_cuota_conector(guarda["reserva_id"])

    sobre_seguro, nonce = seguridad_llm.envolver_datos_no_confiables(
        extraido["transcripcion_diarizada"] or extraido["transcripcion"],
        fuente="deepgram_nova3_stt",
    )
    return {
        **extraido,
        "modelo": "nova-3",
        "diarizacion_activa": bool(diarizar),
        "bytes_enviados": len(payload_bytes),
        "content_type_enviado": content_type,
        "latencia_ms": latencia_ms,
        "costo_credito_usd": costo_real_usd,
        "desembolso_neto_usd": 0.0,
        "nonce_escudo": nonce,
        "sobre_no_confiable": sobre_seguro,
    }


def _validar_binario_audio_g2(audio_bytes: bytes, formato: str) -> None:
    if not audio_bytes or len(audio_bytes) < 32:
        raise ErrorDeepgramOR27("G2-Media rechazó la síntesis Aura TTS: payload binario vacío o truncado.")
    fmt = formato.casefold()
    if fmt == "wav":
        if not (audio_bytes[:4] == b"RIFF" and audio_bytes[8:12] == b"WAVE"):
            raise ErrorDeepgramOR27("G2-Media rechazó la síntesis Aura TTS: cabecera RIFF/WAVE inválida.")
    elif fmt == "mp3":
        tiene_id3 = audio_bytes[:3] == b"ID3"
        tiene_sync_mpeg = audio_bytes[0] == 0xFF and (audio_bytes[1] & 0xE0) == 0xE0
        if not (tiene_id3 or tiene_sync_mpeg):
            raise ErrorDeepgramOR27("G2-Media rechazó la síntesis Aura TTS: cabecera MP3/MPEG inválida.")


def sintetizar_voz_aura(
    texto: str,
    *,
    modelo: str = "aura-2-selena-es",
    formato: str = "mp3",
    sample_rate: int = 24000,
    ruta_salida: Path | None = None,
    task_id: str = "",
    turno: int = 1,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
) -> dict:
    """Sintetiza voz de ultra-baja latencia (<300 ms) con Deepgram Aura-2 / Aura validada con G2-Media."""
    limpio = (texto or "").strip()
    if not limpio:
        raise ValueError("El texto a sintetizar con Deepgram Aura no puede estar vacío.")
    if len(limpio) > MAX_CARACTERES_TTS:
        raise ValueError(f"El texto supera el máximo por bloque de {MAX_CARACTERES_TTS} caracteres para Aura TTS.")

    auditar_seguridad_carga_deepgram(
        texto_opcional=limpio,
        contiene_sensibles=contiene_sensibles,
        strict_region=strict_region,
    )

    voz = (modelo or "aura-2-selena-es").strip().casefold()
    if voz not in VOCES_AURA_PERMITIDAS:
        raise ValueError(f"Voz Aura no soportada: {modelo!r}. Opciones permitidas: {', '.join(VOCES_AURA_PERMITIDAS)}")

    fmt = (formato or "mp3").strip().casefold()
    if fmt not in ("mp3", "wav"):
        raise ValueError("Formato de salida Aura TTS inválido (usa 'mp3' o 'wav').")

    costo_est_usd = calcular_costo_tts_deepgram(len(limpio), modelo=voz)
    # Reserva atómica en la bolsa: el costo por carácter enviado es el peor caso de la síntesis.
    guarda = finops.reservar_bolsa_creditos_api(
        "deepgram-api",
        costo_peor_caso_usd=costo_est_usd,
        timeout_operacion_s=TIMEOUT_DEEPGRAM_TTS_S,
    )
    if not guarda["permitido"]:
        raise ErrorCuotaDeepgramPreventiva(
            f"Tope preventivo acumulado de Deepgram alcanzado (${guarda['consumido_mes_usd']:.4f} + "
            f"${costo_est_usd:.4f} > ${guarda['tope_preventivo_usd']:.2f} USD de $200.00 gratis)."
        )

    try:
        cred = obtener_credencial_deepgram(ruta=ruta_secreto)
        params: dict[str, str] = {"model": voz}
        if fmt == "mp3":
            params["encoding"] = "mp3"
        else:
            params["encoding"] = "linear16"
            params["container"] = "wav"
            params["sample_rate"] = str(max(8000, min(48000, int(sample_rate))))

        url = f"{DEEPGRAM_API_BASE}/speak?{urllib.parse.urlencode(params)}"
        hdrs = {
            "Authorization": f"Token {cred['api_key']}",
            "Content-Type": "application/json",
            "Accept": "audio/mpeg" if fmt == "mp3" else "audio/wav",
        }
        cuerpo = json.dumps({"text": limpio}, ensure_ascii=False).encode("utf-8")
        transporte = http_transport or _http_deepgram_real

        t0 = time.monotonic()
        _, resp_hdrs, audio_bytes = transporte("POST", url, hdrs, cuerpo, timeout_s=TIMEOUT_DEEPGRAM_TTS_S)
        latencia_ms = round((time.monotonic() - t0) * 1000.0, 2)

        _validar_binario_audio_g2(audio_bytes, fmt)
        chars_cobrados_hdr = resp_hdrs.get("dg-char-count", "")
        chars_reales = int(chars_cobrados_hdr) if str(chars_cobrados_hdr).isdigit() else len(limpio)
        costo_real_usd = calcular_costo_tts_deepgram(chars_reales, modelo=voz)
        sha256_hex = hashlib.sha256(audio_bytes).hexdigest()

        if ruta_salida is not None:
            dest = Path(ruta_salida)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(audio_bytes)

        finops.registrar_uso_y_costo(
            task_id=task_id or "deepgram-tts-direct",
            turno=max(1, int(turno or 1)),
            agent_role="multimodal",
            proveedor_cli="deepgram-api",
            modelo=voz,
            familia="deepgram",
            region="global",
            token_source="estimated",
            input_tokens=chars_reales,
            output_tokens=0,
            costo_reportado_proveedor_usd=costo_real_usd,
            emitir_sse=bool(task_id),
        )
    finally:
        # El costo real ya quedó en cost_ledger (o la llamada falló): se suelta lo apartado.
        finops.liberar_reserva_cuota_conector(guarda["reserva_id"])

    return {
        "ok": True,
        "modelo": voz,
        "formato": fmt,
        "mime_type": "audio/mpeg" if fmt == "mp3" else "audio/wav",
        "caracteres": chars_reales,
        "bytes": len(audio_bytes),
        "sha256": sha256_hex,
        "request_id": str(resp_hdrs.get("dg-request-id") or ""),
        "latencia_ms": latencia_ms,
        "costo_credito_usd": costo_real_usd,
        "desembolso_neto_usd": 0.0,
        "ruta_salida": str(ruta_salida) if ruta_salida is not None else "",
        "audio_bytes": audio_bytes,
    }


def estado_deepgram(
    *,
    consultar_remoto: bool = False,
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
) -> dict:
    """Resumen público libre de secretos del estado de Deepgram Nova-3 + Aura-2 y su bolsa de $200 USD."""
    cat = finops.cargar_catalogo_precios()
    guarda = finops.verificar_tope_bolsa_creditos_api("deepgram-api", catalogo=cat)

    try:
        cred = obtener_credencial_deepgram(ruta=ruta_secreto)
    except ErrorDeepgramOR27:
        return {
            "configurado": False,
            "listo": False,
            "proveedor": "deepgram",
            "modelos_activos": [],
            "max_audio_mib": 50,
            "bolsa_creditos_usd": guarda["creditos_mensuales_usd"],
            "tope_preventivo_usd": guarda["tope_preventivo_usd"],
            "consumido_acumulado_usd": guarda["consumido_mes_usd"],
        }

    balance_remoto = cred.get("balance_verificado_usd")
    if consultar_remoto:
        try:
            rem = consultar_proyectos_y_saldo_deepgram(cred["api_key"], http_transport=http_transport)
            if rem.get("balance_total_usd") is not None:
                balance_remoto = rem["balance_total_usd"]
        except ErrorDeepgramOR27:
            pass

    return {
        "configurado": True,
        "listo": bool(guarda["permitido"]),
        "proveedor": "deepgram",
        "token_name": cred["token_name"],
        "project_id": cred["project_id"],
        "project_name": cred["project_name"],
        "fingerprint_sha256_12": cred["fingerprint_sha256_12"],
        "sin_tarjeta_obligatorio": True,
        "sin_caducidad": True,
        "modelos_activos": ["nova-3 (STT + diarización)", "aura-2-selena-es (TTS <300 ms)", "aura-2-thalia-en"],
        "voces_aura_disponibles": list(VOCES_AURA_PERMITIDAS),
        "max_audio_mib": MAX_BYTES_DEEPGRAM // (1024 * 1024),
        "max_audio_horas": MAX_SEGUNDOS_DEEPGRAM // 3600,
        "bolsa_creditos_usd": guarda["creditos_mensuales_usd"],
        "tope_preventivo_usd": guarda["tope_preventivo_usd"],
        "consumido_acumulado_usd": guarda["consumido_mes_usd"],
        "restante_preventivo_usd": guarda["restante_preventivo_usd"],
        "balance_remoto_verificado_usd": balance_remoto,
    }
