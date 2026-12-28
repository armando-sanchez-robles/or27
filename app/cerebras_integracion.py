"""Integración Zero-Trust de Cerebras Cloud Wafer-Scale CS-3 (~2,000+ tok/s, 1M tok/día) y Failover Dual ASIC CS-3 <-> Groq LPU (Fase 2.6b · ADR-024).

Garantías arquitectónicas y financieras:
1. Custodia cifrada con Windows DPAPI (`%LOCALAPPDATA%\\OR27\\seguridad\\cerebras-token.dpapi`), cero llaves `csk-*` en
   Git, `.env`, tests o logs.
2. Plan gratuito Developer Free (**$0.00/mes sin tarjeta**, **1,000,000 tokens/día**), protegido por guardas diarias
   preventivas en `cost_ledger` (`900,000 / 1,000,000` tokens/día y `12,500 / 14,400` peticiones/día).
3. Lista blanca estricta anti-SSRF hacia `https://api.cerebras.ai/v1/...` en puerto 443.
4. Disciplina de contexto Free (`<= 20,000` chars combinados, `max_completion_tokens <= 4,096`) reservando Cerebras CS-3
   para subtareas síncronas ultrarrápidas, clasificación y extracción JSON estructurada, mientras el código largo multi-archivo
   permanece en las 9 suscripciones frontera de `1M` tokens.
5. Arbitraje Dual ASIC (`ejecutar_subtarea_asic_dual`): enruta subtareas de `120B` / `27B` / `ligero` primero a
   **Cerebras Wafer-Scale CS-3** (`1M tok/día`) con conmutación instantánea a **Groq LPU** ante guarda o fallo de red.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time
from typing import Callable
import urllib.error
import urllib.parse
import urllib.request

from . import compuertas, finops, groq_integracion, seguridad_llm
from .seguridad_azure import desproteger, proteger, restringir_acl

CEREBRAS_API_BASE = "https://api.cerebras.ai/v1"
TIMEOUT_CEREBRAS_S = 25.0
MAX_CHARS_ENTRADA_CEREBRAS_FREE = 20000

LIMITE_CEREBRAS_TOKENS_DIA = int(finops.valor_catalogo("cuotas_cerebras", "tokens_dia_free"))
TOPE_PREVENTIVO_CEREBRAS_TOKENS_DIA = int(finops.valor_catalogo("cuotas_cerebras", "tokens_dia_tope_preventivo"))
LIMITE_CEREBRAS_REQ_DIA = int(finops.valor_catalogo("cuotas_cerebras", "req_dia_free"))
TOPE_PREVENTIVO_CEREBRAS_REQ_DIA = int(finops.valor_catalogo("cuotas_cerebras", "req_dia_tope_preventivo"))

MODELOS_CEREBRAS_CS3 = (
    "gpt-oss-120b",
    "qwen-3.8-27b",
    "inkling-2-small",
)

MAPA_PARES_ASIC_DUAL: dict[str, tuple[str, str]] = {
    "120b": ("gpt-oss-120b", "openai/gpt-oss-120b"),
    "27b": ("qwen-3.8-27b", "qwen/qwen3.8-27b"),
    "ligero": ("inkling-2-small", "openai/gpt-oss-20b"),
}

_PATRON_CEREBRAS_KEY = re.compile(r"^csk-[A-Za-z0-9]{36,80}$")


class ErrorCerebrasOR27(RuntimeError):
    """Error operativo sanitizado de Cerebras Cloud CS-3 (jamás expone llaves `csk-*`)."""


class ErrorSeguridadCerebras(PermissionError):
    """Violación Zero-Trust: anti-SSRF, PII/secretos en G0/DLP L1 o strict_region_residency."""


class ErrorCuotaCerebrasPreventiva(PermissionError):
    """Guarda diaria preventiva alcanzada (900,000 / 1,000,000 tokens/día) en Cerebras Free."""


def ruta_secreto_cerebras() -> Path:
    override = (os.getenv("OR27_CEREBRAS_SECRET_PATH") or "").strip()
    if override:
        return Path(override)
    if os.name == "nt" and os.getenv("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "cerebras-token.dpapi"
    base_posix = Path(os.getenv("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base_posix / "or27" / "seguridad" / "cerebras-token.sec"


def validar_credencial_cerebras(api_key: str) -> str:
    ak = (api_key or "").strip()
    if "\ufeff" in ak or "\x00" in ak or (api_key or "").startswith("\ufeff"):
        raise ErrorCerebrasOR27("Se detectó BOM o bytes nulos en la credencial de Cerebras.")
    if not _PATRON_CEREBRAS_KEY.fullmatch(ak):
        raise ErrorCerebrasOR27("Formato de API Key de Cerebras inválido (se esperaba prefijo csk-).")
    return ak


def validar_url_cerebras_segura(url: str) -> str:
    """Garantiza anti-SSRF estricto hacia `https://api.cerebras.ai/v1/...` en puerto 443."""
    texto = (url or "").strip()
    parsed = urllib.parse.urlsplit(texto)
    host = (parsed.hostname or "").casefold()
    if parsed.scheme != "https" or parsed.port not in (None, 443):
        raise ErrorSeguridadCerebras(f"URL bloqueada fuera de HTTPS Cerebras: {url!r}")
    if parsed.username or parsed.password or parsed.fragment or ".." in parsed.path:
        raise ErrorSeguridadCerebras("Credenciales en URL, fragmentos o path traversal prohibidos en cliente Cerebras.")
    if host == "api.cerebras.ai" and parsed.path.startswith("/v1/"):
        return texto
    raise ErrorSeguridadCerebras(f"Host o ruta no autorizada en lista blanca Cerebras: {host}{parsed.path}")


def huella_credencial_cerebras(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("ascii")).hexdigest()[:12]


def _sanitizar_error_cerebras(texto: str, api_key: str = "") -> str:
    limpio = str(texto or "").strip()
    if api_key and len(api_key) >= 8:
        limpio = limpio.replace(api_key, "[REDACTED_CEREBRAS_KEY]")
    limpio = re.sub(r"\bcsk-[A-Za-z0-9]{20,90}\b", "[REDACTED_CEREBRAS_KEY]", limpio)
    return limpio[:400]


def _proteger_blob_cerebras(raw: bytes) -> tuple[bytes, str]:
    if os.name == "nt":
        return proteger(raw), "dpapi_windows"
    sobre = json.dumps({"modo": "posix_0600", "b64": base64.b64encode(raw).decode("ascii")}).encode("utf-8")
    return sobre, "posix_0600"


def _desproteger_blob_cerebras(blob: bytes) -> bytes:
    if os.name == "nt":
        return desproteger(blob)
    datos = json.loads(blob.decode("utf-8"))
    if not isinstance(datos, dict) or datos.get("modo") != "posix_0600":
        raise ErrorCerebrasOR27("Sobre de credencial local de Cerebras inválido.")
    return base64.b64decode(str(datos.get("b64") or ""))


def guardar_credencial_cerebras_dpapi(
    api_key: str,
    *,
    nombre_token: str = "or27-cerebras-apikey",
    modelos_verificados: list[str] | tuple[str, ...] = (),
    ruta: Path | None = None,
) -> dict:
    """Cifra y sella la llave `csk-*` en Windows DPAPI fuera de Git y OneDrive. Cero secretos en salida."""
    ak = validar_credencial_cerebras(api_key)
    destino = Path(ruta) if ruta is not None else ruta_secreto_cerebras()
    destino.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        restringir_acl(destino.parent)
    else:
        os.chmod(destino.parent, 0o700)

    lista_mod = [str(m).strip() for m in (modelos_verificados or ()) if str(m).strip()][:30]
    payload = {
        "provider": "cerebras_cs3",
        "plan_enforced": "free_no_card_1m_tok_day",
        "token_name": (nombre_token or "or27-cerebras-apikey").strip()[:80],
        "api_key": ak,
        "modelos_verificados": lista_mod,
        "updated_at": time.time(),
    }
    cifrado, esquema = _proteger_blob_cerebras(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    temporal: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=destino.parent, prefix="cerebras-", delete=False) as fh:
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
        "fingerprint_sha256_12": huella_credencial_cerebras(ak),
    }


def obtener_credencial_cerebras(*, ruta: Path | None = None) -> dict:
    """Recupera en memoria la credencial cifrada de Cerebras desde DPAPI."""
    origen = Path(ruta) if ruta is not None else ruta_secreto_cerebras()
    if not origen.is_file():
        raise ErrorCerebrasOR27("No hay credencial de Cerebras sellada en DPAPI.")
    try:
        datos = json.loads(_desproteger_blob_cerebras(origen.read_bytes()).decode("utf-8"))
    except Exception as exc:
        raise ErrorCerebrasOR27("No se pudo descifrar el almacén DPAPI de Cerebras.") from exc
    ak = validar_credencial_cerebras(datos.get("api_key", ""))
    return {
        "api_key": ak,
        "token_name": str(datos.get("token_name") or "or27-cerebras-apikey"),
        "modelos_verificados": list(datos.get("modelos_verificados") or []),
        "fuente": "dpapi_local",
        "fingerprint_sha256_12": huella_credencial_cerebras(ak),
    }


def cerebras_disponible(*, ruta_secreto: Path | None = None) -> bool:
    try:
        return bool(obtener_credencial_cerebras(ruta=ruta_secreto).get("api_key"))
    except ErrorCerebrasOR27:
        return False


def resumen_cuota_diaria_cerebras(*, ahora_ts: float | None = None, catalogo: dict | None = None) -> dict:
    """Contabiliza tokens y peticiones diarias UTC de Cerebras CS-3 en SQL (fail-closed) contra el tope preventivo."""
    cat = catalogo or finops.cargar_catalogo_precios()
    lim_tok = int(finops.valor_catalogo("cuotas_cerebras", "tokens_dia_free", catalogo=cat))
    tope_tok = int(finops.valor_catalogo("cuotas_cerebras", "tokens_dia_tope_preventivo", catalogo=cat))
    lim_req = int(finops.valor_catalogo("cuotas_cerebras", "req_dia_free", catalogo=cat))
    tope_req = int(finops.valor_catalogo("cuotas_cerebras", "req_dia_tope_preventivo", catalogo=cat))

    ts_ref = time.time() if ahora_ts is None else float(ahora_ts)
    desde_d = finops.inicio_dia_utc_ts(ts_ref)
    uso_tok = finops.consultar_uso_conector_sql(
        "cerebras-cs3",
        tope_preventivo=tope_tok,
        metrica="total_tokens_activos",
        desde_ts=desde_d,
        hasta_ts=ts_ref + 60,
    )
    uso_req = finops.consultar_uso_conector_sql(
        "cerebras-cs3",
        tope_preventivo=tope_req,
        metrica="operaciones_count",
        desde_ts=desde_d,
        hasta_ts=ts_ref + 60,
    )
    toks_hoy = int(round(float(uso_tok["usado"])))
    reqs_hoy = int(round(float(uso_req["usado"])))
    permitido = bool(uso_tok["permitido"]) and bool(uso_req["permitido"])
    return {
        "tokens_usados_hoy": toks_hoy,
        "tope_preventivo_tokens_dia": tope_tok,
        "limite_free_tokens_dia": lim_tok,
        "restantes_preventivo_tokens": max(0, tope_tok - toks_hoy),
        "peticiones_usadas_hoy": reqs_hoy,
        "tope_preventivo_req_dia": tope_req,
        "limite_free_req_dia": lim_req,
        "permitido": permitido,
    }


def _http_cerebras_real(
    metodo: str,
    url: str,
    headers: dict[str, str],
    cuerpo: bytes | None = None,
    *,
    api_key_para_redaccion: str = "",
    timeout_s: float = TIMEOUT_CEREBRAS_S,
) -> tuple[int, dict[str, str], bytes]:
    url_segura = validar_url_cerebras_segura(url)
    req = urllib.request.Request(url_segura, data=cuerpo, method=metodo.upper())
    req.add_header("User-Agent", "OR27-ZeroTrust-CerebrasCS3/5.3")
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
        raise ErrorCerebrasOR27(
            f"HTTP {exc.code} desde Cerebras CS-3 API: {_sanitizar_error_cerebras(detalle, api_key_para_redaccion)}"
        ) from exc
    except urllib.error.URLError as exc:
        raise ErrorCerebrasOR27(
            f"Error de red hacia Cerebras CS-3 API: {_sanitizar_error_cerebras(str(exc.reason), api_key_para_redaccion)}"
        ) from exc


def ejecutar_inferencia_cerebras_cs3(
    instruccion_sistema: str,
    entrada_usuario: str,
    *,
    modelo: str = "qwen-3.8-27b",
    max_tokens: int = 512,
    forzar_json: bool = False,
    task_id: str = "",
    turno: int = 1,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
) -> dict:
    """Ejecuta inferencia ultrarrápida (~2,000+ tok/s) sobre Cerebras Wafer-Scale CS-3 ($0.00/mes, 1M tok/día)."""
    if contiene_sensibles:
        raise ErrorSeguridadCerebras(
            "Inferencia bloqueada en Cerebras CS-3: la tarea contiene PII o datos sensibles (confinada a GCP Enterprise)."
        )
    if (strict_region or "").strip():
        raise ErrorSeguridadCerebras(
            f"Inferencia bloqueada en Cerebras CS-3 por strict_region_residency ({strict_region!r})."
        )

    mod = (modelo or "qwen-3.8-27b").strip()
    if mod not in MODELOS_CEREBRAS_CS3:
        raise ValueError(f"Modelo Cerebras CS-3 no soportado: {modelo!r}. Válidos: {', '.join(MODELOS_CEREBRAS_CS3)}")

    sys_clean = (instruccion_sistema or "Responde con concisión y exactitud.").strip()
    usr_clean = (entrada_usuario or "").strip()
    if not usr_clean:
        raise ValueError("La entrada de usuario para Cerebras CS-3 no puede estar vacía.")

    combinado = f"{sys_clean}\n{usr_clean}"
    if len(combinado) > MAX_CHARS_ENTRADA_CEREBRAS_FREE:
        raise ValueError(
            f"La entrada supera la ventana acotada de Cerebras Free ({MAX_CHARS_ENTRADA_CEREBRAS_FREE} caracteres); "
            "usa los modelos frontera de 1M de contexto para código largo."
        )

    g0 = compuertas.evaluar_g0(combinado if len(combinado) >= 3 else f"ok {combinado}")
    if g0["contiene_sensibles"] or seguridad_llm.redactar_pii_y_secretos_l1(combinado)["total_redacciones"] > 0:
        raise ErrorSeguridadCerebras("Inferencia bloqueada en Cerebras CS-3: G0 / DLP L1 detectaron PII o credenciales.")

    max_out = max(32, min(4096, int(max_tokens or 512)))
    if forzar_json or mod in ("gpt-oss-120b", "qwen-3.8-27b"):
        max_out = max(512, max_out)
    if forzar_json:
        if "json" not in sys_clean.casefold() and "json" not in usr_clean.casefold():
            sys_clean += "\nReturn a valid JSON object."

    est_tokens_reserva = finops.estimar_tokens_texto(combinado) + max_out
    cuota = resumen_cuota_diaria_cerebras()
    if not cuota["permitido"] or (cuota["tokens_usados_hoy"] + est_tokens_reserva) > cuota["tope_preventivo_tokens_dia"]:
        raise ErrorCuotaCerebrasPreventiva(
            f"Guarda diaria de Cerebras CS-3 alcanzada ({cuota['tokens_usados_hoy']} + {est_tokens_reserva} > "
            f"{cuota['tope_preventivo_tokens_dia']} de {cuota['limite_free_tokens_dia']} tokens/día gratis)."
        )
    desde_hoy = finops.inicio_dia_utc_ts()
    tope_tok_cb = int(cuota["tope_preventivo_tokens_dia"])
    lim_tok_cb = int(cuota["limite_free_tokens_dia"])
    tope_req_cb = int(cuota["tope_preventivo_req_dia"])
    res_req = finops.verificar_y_reservar_cuota_conector(
        "cerebras-cs3",
        tope_preventivo=tope_req_cb,
        unidades=1.0,
        metrica="operaciones_count",
        desde_ts=desde_hoy,
    )
    if not res_req["permitido"]:
        raise ErrorCuotaCerebrasPreventiva(
            f"Guarda diaria de peticiones Cerebras CS-3 alcanzada ({int(res_req['usado'])} / {tope_req_cb} req/día)."
        )
    res_tok = finops.verificar_y_reservar_cuota_conector(
        "cerebras-cs3",
        tope_preventivo=tope_tok_cb,
        unidades=float(est_tokens_reserva),
        metrica="total_tokens_activos",
        desde_ts=desde_hoy,
    )
    if not res_tok["permitido"]:
        finops.liberar_reserva_cuota_conector(res_req["reserva_id"])
        raise ErrorCuotaCerebrasPreventiva(
            f"Guarda diaria de Cerebras CS-3 alcanzada ({int(res_tok['usado'])} + {est_tokens_reserva} > "
            f"{tope_tok_cb} de {lim_tok_cb} tokens/día gratis)."
        )

    try:
        cred = obtener_credencial_cerebras(ruta=ruta_secreto)
        payload: dict = {
            "model": mod,
            "messages": [
                {"role": "system", "content": sys_clean},
                {"role": "user", "content": usr_clean},
            ],
            "temperature": 0,
            "max_completion_tokens": max_out,
        }
        if forzar_json:
            payload["response_format"] = {"type": "json_object"}
        if mod == "gpt-oss-120b":
            payload["reasoning_effort"] = "low"

        hdrs = {
            "Authorization": f"Bearer {cred['api_key']}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        transporte = http_transport or _http_cerebras_real
        url = f"{CEREBRAS_API_BASE}/chat/completions"

        t0 = time.monotonic()
        try:
            _, resp_hdrs, raw = transporte(
                "POST",
                url,
                hdrs,
                json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                api_key_para_redaccion=cred["api_key"],
                timeout_s=TIMEOUT_CEREBRAS_S,
            )
        except ErrorCerebrasOR27 as exc_first:
            if "reasoning_effort" not in payload or "HTTP 400" not in str(exc_first) and "HTTP 422" not in str(exc_first):
                raise
            payload.pop("reasoning_effort", None)
            _, resp_hdrs, raw = transporte(
                "POST",
                url,
                hdrs,
                json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                api_key_para_redaccion=cred["api_key"],
                timeout_s=TIMEOUT_CEREBRAS_S,
            )
        latencia_ms = round((time.monotonic() - t0) * 1000.0, 2)

        datos = json.loads(raw.decode("utf-8"))
        choices = datos.get("choices") if isinstance(datos.get("choices"), list) else []
        msg = (choices[0].get("message") if choices and isinstance(choices[0], dict) else {}) or {}
        respuesta_txt = str(msg.get("content") or "").strip()
        uso = datos.get("usage") if isinstance(datos.get("usage"), dict) else {}
        tiene_uso_exacto = bool(uso.get("prompt_tokens") is not None and uso.get("completion_tokens") is not None)
        in_tok = int(uso.get("prompt_tokens") or finops.estimar_tokens_texto(combinado))
        out_tok = int(uso.get("completion_tokens") or finops.estimar_tokens_texto(respuesta_txt))
        tinfo = datos.get("time_info") if isinstance(datos.get("time_info"), dict) else {}
        comp_time = float(tinfo.get("completion_time") or tinfo.get("total_time") or 0.0)
        tok_por_seg = round(out_tok / comp_time, 1) if comp_time > 0 else None

        rem_tok_hdr = resp_hdrs.get("x-ratelimit-remaining-tokens-day", "")
        rem_tok_remoto = int(rem_tok_hdr) if str(rem_tok_hdr).isdigit() else None

        finops.registrar_uso_y_costo(
            task_id=task_id or "cerebras-cs3-direct",
            turno=max(1, int(turno or 1)),
            agent_role="plan",
            proveedor_cli="cerebras-cs3",
            modelo=mod,
            familia="cerebras_cs3",
            region="global",
            token_source="exact" if tiene_uso_exacto else "estimated",
            input_tokens=in_tok,
            output_tokens=out_tok,
            costo_reportado_proveedor_usd=0.0,
            emitir_sse=bool(task_id),
        )
    finally:
        finops.liberar_reserva_cuota_conector(res_tok["reserva_id"])
        finops.liberar_reserva_cuota_conector(res_req["reserva_id"])

    return {
        "ok": True,
        "hardware": "cerebras_wafer_scale_cs3",
        "modelo": mod,
        "respuesta": respuesta_txt,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "tokens_por_segundo_cs3": tok_por_seg,
        "latencia_ms": latencia_ms,
        "remaining_tokens_day_remoto": rem_tok_remoto,
        "desembolso_neto_usd": 0.0,
    }


def ejecutar_subtarea_asic_dual(
    instruccion_sistema: str,
    entrada_usuario: str,
    *,
    nivel: str = "27b",
    max_tokens: int = 512,
    forzar_json: bool = False,
    task_id: str = "",
    turno: int = 1,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    ruta_secreto_cerebras_override: Path | None = None,
    ruta_secreto_groq_override: Path | None = None,
) -> dict:
    """Arbitraje Dual ASIC ($0.00/mes): prioriza Cerebras CS-3 (1M tok/día) y conmuta en 0 ms a Groq LPU ante fallo/cuota."""
    par = MAPA_PARES_ASIC_DUAL.get((nivel or "27b").strip().casefold())
    if not par:
        raise ValueError(f"Nivel ASIC dual inválido: {nivel!r}. Opciones: {', '.join(MAPA_PARES_ASIC_DUAL)}")
    mod_cerebras, mod_groq = par

    errores_previos: list[str] = []
    if cerebras_disponible(ruta_secreto=ruta_secreto_cerebras_override):
        try:
            res_cs3 = ejecutar_inferencia_cerebras_cs3(
                instruccion_sistema,
                entrada_usuario,
                modelo=mod_cerebras,
                max_tokens=max_tokens,
                forzar_json=forzar_json,
                task_id=task_id,
                turno=turno,
                contiene_sensibles=contiene_sensibles,
                strict_region=strict_region,
                ruta_secreto=ruta_secreto_cerebras_override,
            )
            return {**res_cs3, "ruta_asic": "primaria_cerebras_cs3", "failover_aplicado": False}
        except ErrorSeguridadCerebras:
            raise
        except (ErrorCerebrasOR27, ErrorCuotaCerebrasPreventiva) as exc_cs3:
            errores_previos.append(f"cerebras:{exc_cs3}")

    if groq_integracion.groq_disponible(ruta_secreto=ruta_secreto_groq_override):
        res_gq = groq_integracion.ejecutar_triaje_rapido_lpu(
            instruccion_sistema,
            entrada_usuario,
            modelo=mod_groq,
            max_tokens=max_tokens,
            forzar_json=forzar_json,
            task_id=task_id,
            turno=turno,
            contiene_sensibles=contiene_sensibles,
            strict_region=strict_region,
            ruta_secreto=ruta_secreto_groq_override,
        )
        return {
            **res_gq,
            "hardware": "groq_lpu_failover",
            "ruta_asic": "respaldo_groq_lpu",
            "failover_aplicado": len(errores_previos) > 0,
        }

    detalle = "; ".join(errores_previos) if errores_previos else "Ni Cerebras CS-3 ni Groq LPU tienen credenciales activas."
    raise ErrorCerebrasOR27(f"No se pudo completar la subtarea en el par ASIC dual: {detalle}")


def aprovisionar_y_sellar_cerebras(
    api_key: str,
    *,
    nombre_token: str = "or27-cerebras-apikey",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
) -> dict:
    """Verifica en vivo los modelos de `/v1/models` y sella la llave `csk-*` en Windows DPAPI."""
    ak = validar_credencial_cerebras(api_key)
    transporte = http_transport or _http_cerebras_real
    _, _, raw = transporte(
        "GET",
        f"{CEREBRAS_API_BASE}/models",
        {"Authorization": f"Bearer {ak}", "Accept": "application/json"},
        None,
        api_key_para_redaccion=ak,
        timeout_s=TIMEOUT_CEREBRAS_S,
    )
    datos = json.loads(raw.decode("utf-8"))
    modelos = sorted(str(m.get("id") or "") for m in (datos.get("data") or []) if isinstance(m, dict) and m.get("id"))
    sellado = guardar_credencial_cerebras_dpapi(
        ak,
        nombre_token=nombre_token,
        modelos_verificados=modelos,
        ruta=ruta_secreto,
    )
    return {
        **sellado,
        "verificado_en_vivo": True,
        "total_modelos_activos": len(modelos),
    }


def estado_cerebras(*, ruta_secreto: Path | None = None) -> dict:
    """Resumen público sin secretos del estado de Cerebras Cloud Wafer-Scale CS-3 en OR27."""
    cuota = resumen_cuota_diaria_cerebras()
    try:
        cred = obtener_credencial_cerebras(ruta=ruta_secreto)
    except ErrorCerebrasOR27:
        return {
            "configurado": False,
            "listo": False,
            "proveedor": "cerebras_cs3",
            "costo_mensual_usd": 0.0,
            "cuota_diaria": cuota,
        }
    return {
        "configurado": True,
        "listo": bool(cuota["permitido"]),
        "proveedor": "cerebras_cs3",
        "token_name": cred["token_name"],
        "fingerprint_sha256_12": cred["fingerprint_sha256_12"],
        "sin_tarjeta_obligatorio": True,
        "costo_mensual_usd": 0.0,
        "modelos_verificados": cred["modelos_verificados"],
        "pares_asic_dual_groq": {k: {"cerebras_cs3": v[0], "groq_lpu": v[1]} for k, v in MAPA_PARES_ASIC_DUAL.items()},
        "cuota_diaria": cuota,
    }
