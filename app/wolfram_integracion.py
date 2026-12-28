"""Integración Zero-Trust de Wolfram|Alpha LLM API como Oráculo Simbólico/Científico en P1 y G2 (Fase 2.5 · ADR-022).

Garantías arquitectónicas y financieras:
1. Custodia cifrada con Windows DPAPI (`%LOCALAPPDATA%\\OR27\\seguridad\\wolfram-token.dpapi`), cero AppIDs en Git,
   `.env`, URLs de logs o mensajes de error.
2. Plan gratuito Non-Commercial / Prototyping (**$0.00/mes**, **2,000 llamadas/mes** sin tarjeta), protegido por una
   guarda preventiva mensual dura en **1,850 llamadas/mes** contabilizada en `cost_ledger` (`wolfram-alpha`).
3. Lista blanca estricta anti-SSRF hacia `https://www.wolframalpha.com/api/v1/llm-api` y `https://api.wolframalpha.com/v1/...`
   en puerto 443, enviando `Authorization: Bearer <AppID>` (con fallback en memoria si el endpoint exige query param) y
   sanitizando cualquier traza HTTP.
4. Confinamiento automático de datos sensibles: bloquea el envío externo cuando `G0` o DLP L1 detectan PII/secretos o
   cuando `strict_region_residency` está activa, y envuelve toda salida con `<datos_no_confiables_or27 nonce="...">`.
5. Servidor MCP `stdio` JSON-RPC 2.0 (`python -X utf8 -B -m app.wolfram_integracion --mcp-stdio`) montado en `P1` para
   los CLIs de código (`wolfram_symbolic_oracle` y `wolfram_verify_calculation`).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from typing import Callable
import urllib.error
import urllib.parse
import urllib.request

from . import compuertas, finops, perfiles_mcp, seguridad_llm
from .seguridad_azure import desproteger, proteger, restringir_acl

WOLFRAM_LLM_API_URL = "https://www.wolframalpha.com/api/v1/llm-api"
TIMEOUT_WOLFRAM_S = 25.0
MAX_LONGITUD_CONSULTA = 1200
MAX_CHARS_DEFECTO = 4000

LIMITE_WOLFRAM_LLAMADAS_MES_FREE = int(finops.valor_catalogo("cuotas_wolfram", "llamadas_mes_free"))
TOPE_PREVENTIVO_WOLFRAM_LLAMADAS_MES = int(finops.valor_catalogo("cuotas_wolfram", "llamadas_tope_preventivo"))

# Acepta tanto AppIDs alfanuméricos compactos (ej. 10 chars) como AppIDs con guion (XXXXXX-XXXXXXXXXX)
_PATRON_APPID_WOLFRAM = re.compile(r"^[A-Z0-9]{6,16}(?:-[A-Z0-9]{6,16})?$")


class ErrorWolframOR27(RuntimeError):
    """Error operativo sanitizado de Wolfram|Alpha (jamás expone el AppID)."""


class ErrorSeguridadWolfram(PermissionError):
    """Violación Zero-Trust: anti-SSRF, PII/secretos en G0/DLP L1 o residencia regional estricta."""


class ErrorCuotaWolframPreventiva(PermissionError):
    """Bloqueo preventivo mensual al alcanzar 1,850 de las 2,000 llamadas gratuitas de Wolfram|Alpha."""


def ruta_secreto_wolfram() -> Path:
    override = (os.getenv("OR27_WOLFRAM_SECRET_PATH") or "").strip()
    if override:
        return Path(override)
    if os.name == "nt" and os.getenv("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "wolfram-token.dpapi"
    base_posix = Path(os.getenv("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base_posix / "or27" / "seguridad" / "wolfram-token.sec"


def validar_credencial_wolfram(app_id: str) -> str:
    limpio = (app_id or "").strip().upper()
    if "\ufeff" in limpio or "\x00" in limpio or (app_id or "").startswith("\ufeff"):
        raise ErrorWolframOR27("Se detectó BOM o bytes nulos en el AppID de Wolfram|Alpha.")
    if not _PATRON_APPID_WOLFRAM.fullmatch(limpio):
        raise ErrorWolframOR27("Formato de AppID de Wolfram|Alpha inválido.")
    return limpio


def validar_url_wolfram_segura(url: str) -> str:
    """Garantiza anti-SSRF estricto hacia endpoints HTTPS oficiales de Wolfram|Alpha en puerto 443."""
    texto = (url or "").strip()
    parsed = urllib.parse.urlsplit(texto)
    host = (parsed.hostname or "").casefold()
    if parsed.scheme != "https" or parsed.port not in (None, 443):
        raise ErrorSeguridadWolfram(f"URL bloqueada fuera de HTTPS Wolfram|Alpha: { _sanitizar_texto_wolfram(url) }")
    if parsed.username or parsed.password or parsed.fragment or ".." in parsed.path:
        raise ErrorSeguridadWolfram("Credenciales en URL, fragmentos o path traversal prohibidos en cliente Wolfram.")
    if host == "www.wolframalpha.com" and parsed.path == "/api/v1/llm-api":
        return texto
    if host == "api.wolframalpha.com" and parsed.path in ("/v1/llm-api", "/v1/result", "/v2/query"):
        return texto
    raise ErrorSeguridadWolfram(f"Host o ruta no autorizada en lista blanca Wolfram|Alpha: {host}{parsed.path}")


def huella_credencial_wolfram(app_id: str) -> str:
    return hashlib.sha256(app_id.upper().encode("ascii")).hexdigest()[:12]


def _sanitizar_texto_wolfram(texto: str, app_id: str = "") -> str:
    limpio = str(texto or "").strip()
    if app_id and len(app_id) >= 5:
        limpio = re.sub(re.escape(app_id), "[REDACTED_WOLFRAM_APPID]", limpio, flags=re.I)
    limpio = re.sub(r"(?i)([?&]appid=)[^&\s'\"]+", r"\1[REDACTED]", limpio)
    limpio = re.sub(r"(?i)\bBearer\s+[A-Z0-9-]{6,36}\b", "Bearer [REDACTED]", limpio)
    return limpio[:400]


def _proteger_blob_wolfram(raw: bytes) -> tuple[bytes, str]:
    if os.name == "nt":
        return proteger(raw), "dpapi_windows"
    sobre = json.dumps({"modo": "posix_0600", "b64": base64.b64encode(raw).decode("ascii")}).encode("utf-8")
    return sobre, "posix_0600"


def _desproteger_blob_wolfram(blob: bytes) -> bytes:
    if os.name == "nt":
        return desproteger(blob)
    datos = json.loads(blob.decode("utf-8"))
    if not isinstance(datos, dict) or datos.get("modo") != "posix_0600":
        raise ErrorWolframOR27("Sobre de credencial local de Wolfram|Alpha inválido.")
    return base64.b64decode(str(datos.get("b64") or ""))


def guardar_credencial_wolfram_dpapi(
    app_id: str,
    *,
    nombre_app: str = "or27-wolfram-llm",
    tipo_api: str = "LLM API",
    licencia: str = "non_commercial_free_2000_mes",
    ruta: Path | None = None,
) -> dict:
    """Cifra y sella el AppID de Wolfram|Alpha en Windows DPAPI fuera de Git y OneDrive. Cero secretos en salida."""
    aid = validar_credencial_wolfram(app_id)
    destino = Path(ruta) if ruta is not None else ruta_secreto_wolfram()
    destino.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        restringir_acl(destino.parent)
    else:
        os.chmod(destino.parent, 0o700)

    payload = {
        "provider": "wolfram_alpha",
        "app_name": (nombre_app or "or27-wolfram-llm").strip()[:80],
        "api_type": (tipo_api or "LLM API").strip()[:40],
        "license": (licencia or "non_commercial_free_2000_mes").strip()[:60],
        "app_id": aid,
        "updated_at": time.time(),
    }
    cifrado, esquema = _proteger_blob_wolfram(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    temporal: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=destino.parent, prefix="wolfram-", delete=False) as fh:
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
        "app_name": payload["app_name"],
        "api_type": payload["api_type"],
        "license": payload["license"],
        "fingerprint_sha256_12": huella_credencial_wolfram(aid),
    }


def obtener_credencial_wolfram(*, ruta: Path | None = None) -> dict:
    """Recupera en memoria el AppID cifrado de Wolfram|Alpha desde DPAPI."""
    origen = Path(ruta) if ruta is not None else ruta_secreto_wolfram()
    if not origen.is_file():
        raise ErrorWolframOR27("No hay AppID de Wolfram|Alpha sellado en DPAPI.")
    try:
        datos = json.loads(_desproteger_blob_wolfram(origen.read_bytes()).decode("utf-8"))
    except Exception as exc:
        raise ErrorWolframOR27("No se pudo descifrar el almacén DPAPI de Wolfram|Alpha.") from exc
    aid = validar_credencial_wolfram(datos.get("app_id", ""))
    return {
        "app_id": aid,
        "app_name": str(datos.get("app_name") or "or27-wolfram-llm"),
        "api_type": str(datos.get("api_type") or "LLM API"),
        "license": str(datos.get("license") or "non_commercial_free_2000_mes"),
        "fuente": "dpapi_local",
        "fingerprint_sha256_12": huella_credencial_wolfram(aid),
    }


def wolfram_disponible(*, ruta_secreto: Path | None = None) -> bool:
    try:
        return bool(obtener_credencial_wolfram(ruta=ruta_secreto).get("app_id"))
    except ErrorWolframOR27:
        return False


def auditar_seguridad_consulta_wolfram(
    consulta: str,
    *,
    contiene_sensibles: bool = False,
    strict_region: str = "",
) -> str:
    """Bloquea cualquier envío a Wolfram|Alpha si hay PII, secretos o política de residencia regional estricta."""
    if contiene_sensibles:
        raise ErrorSeguridadWolfram(
            "Consulta bloqueada en Wolfram|Alpha: la tarea contiene PII o datos sensibles (confinada a GCP Enterprise)."
        )
    if (strict_region or "").strip():
        raise ErrorSeguridadWolfram(
            f"Consulta bloqueada en Wolfram|Alpha por strict_region_residency ({strict_region!r})."
        )
    limpia = (consulta or "").strip()
    if not limpia:
        raise ValueError("La consulta para Wolfram|Alpha no puede estar vacía.")
    if len(limpia) > MAX_LONGITUD_CONSULTA:
        raise ValueError(f"La consulta supera el máximo de {MAX_LONGITUD_CONSULTA} caracteres para Wolfram|Alpha LLM API.")

    muestra_g0 = limpia if len(limpia) >= 3 else f"eq {limpia}"
    g0 = compuertas.evaluar_g0(muestra_g0)
    red = seguridad_llm.redactar_pii_y_secretos_l1(limpia)
    if g0["contiene_sensibles"] or red["total_redacciones"] > 0:
        raise ErrorSeguridadWolfram(
            "Consulta bloqueada en Wolfram|Alpha: G0 / DLP L1 detectaron PII o credenciales en la expresión."
        )
    return limpia


def estado_cuota_mensual_wolfram(*, ahora_ts: float | None = None, catalogo: dict | None = None) -> dict:
    """Calcula las llamadas consumidas en el mes UTC actual en SQL (fail-closed) contra el tope preventivo (1,850 / 2,000)."""
    cat = catalogo or finops.cargar_catalogo_precios()
    limite_free = int(finops.valor_catalogo("cuotas_wolfram", "llamadas_mes_free", catalogo=cat))
    tope_prev = int(finops.valor_catalogo("cuotas_wolfram", "llamadas_tope_preventivo", catalogo=cat))

    ts_ref = time.time() if ahora_ts is None else float(ahora_ts)
    uso = finops.consultar_uso_conector_sql(
        "wolfram-alpha",
        tope_preventivo=tope_prev,
        metrica="operaciones_count",
        desde_ts=finops.inicio_mes_utc_ts(ts_ref),
        hasta_ts=ts_ref + 60,
    )
    usadas = int(round(float(uso["usado"])))
    return {
        "llamadas_mes_free": limite_free,
        "tope_preventivo_llamadas": tope_prev,
        "usadas_mes": usadas,
        "restantes_preventivo": max(0, tope_prev - usadas),
        "permitido": bool(uso["permitido"]) and ((usadas + 1) <= tope_prev),
    }


def _http_wolfram_real(
    url: str,
    headers: dict[str, str],
    *,
    app_id_para_redaccion: str = "",
    timeout_s: float = TIMEOUT_WOLFRAM_S,
) -> tuple[int, str]:
    url_segura = validar_url_wolfram_segura(url)
    req = urllib.request.Request(url_segura, method="GET")
    req.add_header("User-Agent", "OR27-ZeroTrust-SymbolicOracle/5.1")
    req.add_header("Accept", "text/plain; charset=utf-8")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            status = int(getattr(resp, "status", 200))
            cuerpo = resp.read().decode("utf-8", errors="replace")
            return status, cuerpo
    except urllib.error.HTTPError as exc:
        raw_err = b""
        try:
            raw_err = exc.read()[:2000]
        except Exception:
            pass
        texto_err = raw_err.decode("utf-8", errors="replace")
        # Wolfram LLM API devuelve HTTP 501 con sugerencia útil cuando no logra interpretar la sintaxis de la consulta
        if exc.code == 501:
            return 501, _sanitizar_texto_wolfram(texto_err, app_id_para_redaccion)
        raise ErrorWolframOR27(
            f"HTTP {exc.code} desde Wolfram|Alpha LLM API: {_sanitizar_texto_wolfram(texto_err, app_id_para_redaccion)}"
        ) from exc
    except urllib.error.URLError as exc:
        raise ErrorWolframOR27(
            f"Error de red hacia Wolfram|Alpha LLM API: {_sanitizar_texto_wolfram(str(exc.reason), app_id_para_redaccion)}"
        ) from exc


def consultar_oraculo_wolfram(
    consulta: str,
    *,
    max_chars: int = MAX_CHARS_DEFECTO,
    unidades: str = "metric",
    task_id: str = "",
    turno: int = 1,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., tuple[int, str]] | None = None,
) -> dict:
    """Consulta el oráculo simbólico/científico Wolfram|Alpha LLM API ($0/mes, guarda 1,850/2,000 llamadas)."""
    limpia = auditar_seguridad_consulta_wolfram(
        consulta,
        contiene_sensibles=contiene_sensibles,
        strict_region=strict_region,
    )
    unidades_norm = (unidades or "metric").strip().casefold()
    if unidades_norm not in ("metric", "nonmetric"):
        raise ValueError("El parámetro 'unidades' debe ser 'metric' o 'nonmetric'.")
    limite_chars = max(300, min(6800, int(max_chars or MAX_CHARS_DEFECTO)))

    cuota = estado_cuota_mensual_wolfram()
    if not cuota["permitido"]:
        raise ErrorCuotaWolframPreventiva(
            f"Guarda mensual de Wolfram|Alpha alcanzada ({cuota['usadas_mes']} / {cuota['tope_preventivo_llamadas']} "
            f"llamadas preventivas sobre {cuota['llamadas_mes_free']} gratis)."
        )
    tope_w = int(cuota["tope_preventivo_llamadas"])
    lim_w = int(cuota["llamadas_mes_free"])
    res_q = finops.verificar_y_reservar_cuota_conector(
        "wolfram-alpha",
        tope_preventivo=tope_w,
        unidades=1.0,
        metrica="operaciones_count",
        desde_ts=finops.inicio_mes_utc_ts(),
    )
    if not res_q["permitido"]:
        raise ErrorCuotaWolframPreventiva(
            f"Guarda mensual de Wolfram|Alpha alcanzada ({int(res_q['usado'])} / {tope_w} "
            f"llamadas preventivas sobre {lim_w} gratis)."
        )

    try:
        cred = obtener_credencial_wolfram(ruta=ruta_secreto)
        aid = cred["app_id"]
        params_base = {
            "input": limpia,
            "maxchars": str(limite_chars),
            "units": unidades_norm,
        }
        url_bearer = f"{WOLFRAM_LLM_API_URL}?{urllib.parse.urlencode(params_base)}"
        transporte = http_transport or _http_wolfram_real

        t0 = time.monotonic()
        try:
            status, texto_resp = transporte(
                url_bearer,
                {"Authorization": f"Bearer {aid}"},
                app_id_para_redaccion=aid,
            )
        except ErrorWolframOR27 as exc_bearer:
            if "HTTP 403" not in str(exc_bearer) and "HTTP 400" not in str(exc_bearer):
                raise
            # Algunos AppIDs en Wolfram exigen parámetro `appid` en query string; reintentar en memoria sin registrar URL
            url_qs = f"{WOLFRAM_LLM_API_URL}?{urllib.parse.urlencode({**params_base, 'appid': aid})}"
            status, texto_resp = transporte(url_qs, {}, app_id_para_redaccion=aid)
        latencia_ms = round((time.monotonic() - t0) * 1000.0, 2)

        texto_limpio = _sanitizar_texto_wolfram_respuesta(texto_resp, aid)
        interpretable = status == 200

        finops.registrar_uso_y_costo(
            task_id=task_id or "wolfram-oracle-direct",
            turno=max(1, int(turno or 1)),
            agent_role="verificador_g2",
            proveedor_cli="wolfram-alpha",
            modelo="wolfram-llm-api",
            familia="wolfram",
            region="global",
            token_source="estimated",
            input_tokens=finops.estimar_tokens_texto(limpia),
            output_tokens=finops.estimar_tokens_texto(texto_limpio) if texto_limpio else 0,
            costo_reportado_proveedor_usd=0.0,
            emitir_sse=bool(task_id),
        )
    finally:
        finops.liberar_reserva_cuota_conector(res_q["reserva_id"])

    blindado = perfiles_mcp.blindar_respuesta_conector_externo(
        texto_limpio,
        conector="wolfram_alpha_llm_api",
    )
    return {
        "ok": interpretable,
        "interpretable": interpretable,
        "http_status": status,
        "proveedor": "wolfram_alpha_llm_api",
        "consulta": limpia,
        "resultado": texto_limpio,
        "unidades": unidades_norm,
        "latencia_ms": latencia_ms,
        "costo_usd": 0.0,
        "desembolso_neto_usd": 0.0,
        "llamadas_usadas_mes": cuota["usadas_mes"] + 1,
        "llamadas_restantes_preventivo": max(0, cuota["restantes_preventivo"] - 1),
        "nonce": blindado["nonce"],
        "sobre_seguro": blindado["sobre_seguro"],
    }


def _sanitizar_texto_wolfram_respuesta(texto: str, app_id: str) -> str:
    limpio = str(texto or "").strip()
    if app_id and len(app_id) >= 5:
        limpio = re.sub(re.escape(app_id), "[REDACTED_WOLFRAM_APPID]", limpio, flags=re.I)
    limpio = re.sub(r"(?i)([?&]appid=)[^&\s'\"]+", r"\1[REDACTED]", limpio)
    return limpio


def verificar_afirmacion_matematica_g2(
    expresion: str,
    valor_propuesto: str = "",
    *,
    task_id: str = "",
    turno: int = 1,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., tuple[int, str]] | None = None,
) -> dict:
    """Oráculo determinista `G2-Math`: evalúa una expresión simbólica/científica y contrasta un valor propuesto."""
    prop = (valor_propuesto or "").strip()
    if prop:
        auditar_seguridad_consulta_wolfram(prop, contiene_sensibles=contiene_sensibles, strict_region=strict_region)

    res = consultar_oraculo_wolfram(
        expresion,
        max_chars=3200,
        task_id=task_id,
        turno=turno,
        contiene_sensibles=contiene_sensibles,
        strict_region=strict_region,
        ruta_secreto=ruta_secreto,
        http_transport=http_transport,
    )
    coincide_textual: bool | None = None
    if prop and res["interpretable"]:
        norm_prop = re.sub(r"\s+", "", prop).casefold()
        norm_res = re.sub(r"\s+", "", res["resultado"]).casefold()
        coincide_textual = bool(norm_prop and norm_prop in norm_res)

    return {
        **res,
        "modo_compuerta": "G2-Math",
        "valor_propuesto": prop,
        "coincide_en_resultado_wolfram": coincide_textual,
    }


def aprovisionar_y_sellar_wolfram(
    app_id: str,
    *,
    nombre_app: str = "or27-wolfram-llm",
    verificar_en_vivo: bool = True,
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., tuple[int, str]] | None = None,
) -> dict:
    """Sella el AppID en Windows DPAPI y opcionalmente valida una consulta simbólica determinista en vivo."""
    sellado = guardar_credencial_wolfram_dpapi(
        app_id,
        nombre_app=nombre_app,
        tipo_api="LLM API",
        ruta=ruta_secreto,
    )
    if not verificar_en_vivo:
        return {**sellado, "verificado_en_vivo": False}

    prueba = consultar_oraculo_wolfram(
        "integrate x^2 * exp(-x) from 0 to infinity",
        max_chars=1200,
        ruta_secreto=ruta_secreto,
        http_transport=http_transport,
    )
    if not prueba["interpretable"]:
        raise ErrorWolframOR27("La sonda simbólica inicial a Wolfram|Alpha LLM API no devolvió HTTP 200.")
    return {
        **sellado,
        "verificado_en_vivo": True,
        "latencia_sonda_ms": prueba["latencia_ms"],
        "extracto_sonda": prueba["resultado"][:220],
    }


def estado_wolfram(*, ruta_secreto: Path | None = None) -> dict:
    """Resumen público sin secretos del estado del oráculo Wolfram|Alpha LLM API."""
    cuota = estado_cuota_mensual_wolfram()
    try:
        cred = obtener_credencial_wolfram(ruta=ruta_secreto)
    except ErrorWolframOR27:
        return {
            "configurado": False,
            "listo": False,
            "proveedor": "wolfram_alpha_llm_api",
            "costo_mensual_usd": 0.0,
            **cuota,
        }
    return {
        "configurado": True,
        "listo": bool(cuota["permitido"]),
        "proveedor": "wolfram_alpha_llm_api",
        "app_name": cred["app_name"],
        "api_type": cred["api_type"],
        "license": cred["license"],
        "fingerprint_sha256_12": cred["fingerprint_sha256_12"],
        "integracion_or27": "Perfil P1 (MCP stdio or27-wolfram-oracle) + Oráculo G2-Math + /api/wolfram/*",
        "costo_mensual_usd": 0.0,
        **cuota,
    }


# --- Servidor MCP `stdio` JSON-RPC 2.0 de solo lectura para los CLIs en Perfil P1 ---

_MCP_TOOLS_WOLFRAM = [
    {
        "name": "wolfram_symbolic_oracle",
        "description": (
            "Oráculo determinista Wolfram|Alpha LLM API para matemáticas simbólicas (integrales, derivadas, EDOs, "
            "series, álgebra lineal), física, química, astronomía, conversión dimensional y cálculo financiero/actuarial. "
            "Envía la consulta preferiblemente en notación matemática estándar o inglés conciso."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Expresión matemática o consulta científica (ej. 'integrate sin(x)^2 from 0 to pi', 'eigenvalues of {{2,1},{1,2}}', 'Planck constant in eV s').",
                },
                "max_chars": {"type": "integer", "default": 4000},
                "units": {"type": "string", "enum": ["metric", "nonmetric"], "default": "metric"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "wolfram_verify_calculation",
        "description": "Compuerta G2-Math: verifica el resultado exacto de una ecuación o fórmula contra un valor candidato propuesto.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expression": {"type": "string", "description": "Fórmula o expresión a evaluar exactamente."},
                "proposed_value": {"type": "string", "description": "Resultado candidato a contrastar."},
            },
            "required": ["expression"],
        },
    },
]


def manejar_mensaje_mcp_wolfram(
    mensaje: dict,
    *,
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., tuple[int, str]] | None = None,
) -> dict | None:
    """Procesa un mensaje JSON-RPC 2.0 MCP para `or27-wolfram-oracle`."""
    metodo = str(mensaje.get("method") or "")
    msg_id = mensaje.get("id")
    params = mensaje.get("params") if isinstance(mensaje.get("params"), dict) else {}

    if metodo.startswith("notifications/"):
        return None
    if metodo == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": str(params.get("protocolVersion") or "2024-11-05"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "or27-wolfram-oracle", "version": "5.1.0"},
            },
        }
    if metodo == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if metodo == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": _MCP_TOOLS_WOLFRAM}}
    if metodo == "tools/call":
        nombre_tool = str(params.get("name") or "")
        args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        try:
            if nombre_tool == "wolfram_symbolic_oracle":
                res = consultar_oraculo_wolfram(
                    str(args.get("query") or ""),
                    max_chars=int(args.get("max_chars") or MAX_CHARS_DEFECTO),
                    unidades=str(args.get("units") or "metric"),
                    ruta_secreto=ruta_secreto,
                    http_transport=http_transport,
                )
            elif nombre_tool == "wolfram_verify_calculation":
                res = verificar_afirmacion_matematica_g2(
                    str(args.get("expression") or ""),
                    str(args.get("proposed_value") or ""),
                    ruta_secreto=ruta_secreto,
                    http_transport=http_transport,
                )
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {"code": -32601, "message": f"Herramienta desconocida: {nombre_tool}"},
                }
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {"content": [{"type": "text", "text": res["sobre_seguro"]}], "isError": not res["interpretable"]},
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {"content": [{"type": "text", "text": f"Error oráculo Wolfram|Alpha: {exc}"}], "isError": True},
            }
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Método no soportado: {metodo}"}}


def servir_mcp_stdio() -> int:
    """Bucle MCP `stdio` (NDJSON JSON-RPC 2.0) para los CLIs de código en perfil `P1`."""
    for linea in sys.stdin:
        texto = linea.strip()
        if not texto:
            continue
        try:
            msg = json.loads(texto)
        except ValueError:
            continue
        resp = manejar_mensaje_mcp_wolfram(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    if "--mcp-stdio" in sys.argv:
        raise SystemExit(servir_mcp_stdio())
