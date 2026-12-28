"""Integración Zero-Trust de Tiingo Starter Market Data (`api.tiingo.com` · OHLCV EOD ajustado, IEX y Cripto) en Perfil P1 (Fase 2.8b · ADR-028).

Garantías arquitectónicas y financieras:
1. Custodia cifrada con Windows DPAPI (`%LOCALAPPDATA%\\OR27\\seguridad\\tiingo-token.dpapi`), autenticación exclusiva
   por cabecera HTTP `Authorization: Token <token>` (cero tokens en query strings, Git, `.env`, tests o logs).
2. Plan gratuito Tiingo Starter (**$0.00/mes sin tarjeta**), protegido por triple guarda preventiva local en `cost_ledger`
   (`provider="tiingo-market"`):
   - **Hora móvil:** `45 / 50` solicitudes por hora.
   - **Día UTC:** `900 / 1,000` solicitudes por día.
   - **Símbolos únicos por mes UTC:** `450 / 500` tickers únicos al mes.
3. Lista blanca estricta anti-SSRF exclusiva hacia `https://api.tiingo.com/...` en puerto 443.
4. Servidor MCP `stdio` JSON-RPC 2.0 de solo lectura (`python -X utf8 -B -m app.tiingo_integracion --mcp-stdio`,
   `or27-tiingo-market`) montado en Perfil `P1` (`finanzas_y_macro_auditada`) con sobre `<datos_no_confiables_or27 nonce="...">`
   y bloqueo automático ante PII (`G0`/DLP L1) o `strict_region_residency`.
"""
from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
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

TIINGO_API_BASE = "https://api.tiingo.com"
TIMEOUT_TIINGO_S = 15.0

LIMITE_TIINGO_REQ_HORA = int(finops.valor_catalogo("cuotas_tiingo", "req_hora_free"))
TOPE_PREVENTIVO_TIINGO_REQ_HORA = int(finops.valor_catalogo("cuotas_tiingo", "req_hora_tope_preventivo"))
LIMITE_TIINGO_REQ_DIA = int(finops.valor_catalogo("cuotas_tiingo", "req_dia_free"))
TOPE_PREVENTIVO_TIINGO_REQ_DIA = int(finops.valor_catalogo("cuotas_tiingo", "req_dia_tope_preventivo"))
LIMITE_TIINGO_SIMBOLOS_MES = int(finops.valor_catalogo("cuotas_tiingo", "simbolos_mes_free"))
TOPE_PREVENTIVO_TIINGO_SIMBOLOS_MES = int(finops.valor_catalogo("cuotas_tiingo", "simbolos_mes_tope_preventivo"))

_PATRON_TIINGO_TOKEN = re.compile(r"^[a-f0-9]{40}$")
_PATRON_TICKER = re.compile(r"^[A-Z0-9][A-Z0-9.-]{0,14}$")
_PATRON_PAR_CRIPTO = re.compile(r"^[a-z0-9]{4,16}$")
_FECHA_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
FRECUENCIAS_EOD_VALIDAS = frozenset({"daily", "weekly", "monthly", "annually"})
FRECUENCIAS_CRIPTO_VALIDAS = frozenset({"1day", "4hour", "1hour", "15min", "5min"})


class ErrorTiingoOR27(RuntimeError):
    """Error operativo sanitizado de Tiingo API (jamás expone el token)."""


class ErrorSeguridadTiingo(PermissionError):
    """Violación Zero-Trust: anti-SSRF, PII/secretos en G0/DLP L1 o strict_region_residency."""


class ErrorCuotaTiingoPreventiva(PermissionError):
    """Triple guarda preventiva alcanzada (45/50 req/h, 900/1,000 req/día o 450/500 símbolos/mes) en Tiingo Starter."""


def ruta_secreto_tiingo() -> Path:
    override = (os.getenv("OR27_TIINGO_SECRET_PATH") or "").strip()
    if override:
        return Path(override)
    if os.name == "nt" and os.getenv("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "tiingo-token.dpapi"
    base_posix = Path(os.getenv("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base_posix / "or27" / "seguridad" / "tiingo-token.sec"


def validar_credencial_tiingo(token: str) -> str:
    crudo = token or ""
    if "\ufeff" in crudo or "\x00" in crudo or crudo.startswith("\ufeff"):
        raise ErrorTiingoOR27("Se detectó BOM o bytes nulos en la credencial de Tiingo.")
    tk = crudo.strip().lower()
    if not _PATRON_TIINGO_TOKEN.fullmatch(tk):
        raise ErrorTiingoOR27("Formato de API Token de Tiingo inválido (se esperan 40 caracteres hexadecimales).")
    return tk


def huella_credencial_tiingo(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()[:12]


def _sanitizar_texto_tiingo(texto: str, token: str = "") -> str:
    limpio = str(texto or "").strip()
    if token and len(token) >= 8:
        limpio = limpio.replace(token, "[REDACTED_TIINGO_TOKEN]")
        limpio = limpio.replace(token.upper(), "[REDACTED_TIINGO_TOKEN]")
    limpio = re.sub(r"(?i)\bToken\s+[0-9a-fA-F]{24,64}\b", "Token [REDACTED]", limpio)
    limpio = re.sub(r"(?i)([?&]token=)[0-9a-zA-Z_-]{12,64}", r"\1[REDACTED]", limpio)
    return limpio[:400]


def validar_url_tiingo_segura(url: str) -> str:
    """Garantiza anti-SSRF estricto hacia rutas autorizadas de `https://api.tiingo.com` en puerto 443."""
    texto = (url or "").strip()
    parsed = urllib.parse.urlsplit(texto)
    host = (parsed.hostname or "").casefold()
    if parsed.scheme != "https" or parsed.port not in (None, 443):
        raise ErrorSeguridadTiingo(f"URL bloqueada fuera de HTTPS Tiingo: {_sanitizar_texto_tiingo(url)!r}")
    if parsed.username or parsed.password or parsed.fragment or ".." in parsed.path:
        raise ErrorSeguridadTiingo("Credenciales en URL, fragmentos o path traversal prohibidos en cliente Tiingo.")
    if "token=" in (parsed.query or "").casefold():
        raise ErrorSeguridadTiingo("Prohibido enviar el token de Tiingo en query string; usa cabecera Authorization.")
    if host == "api.tiingo.com" and (
        parsed.path == "/api/test"
        or parsed.path.startswith("/tiingo/daily/")
        or parsed.path.startswith("/iex/")
        or parsed.path == "/tiingo/crypto/prices"
        or parsed.path.startswith("/tiingo/fx/")
    ):
        return texto
    raise ErrorSeguridadTiingo(f"Host o ruta no autorizada en lista blanca Tiingo: {host}{parsed.path}")


def _proteger_blob_tiingo(raw: bytes) -> tuple[bytes, str]:
    if os.name == "nt":
        return proteger(raw), "dpapi_windows"
    sobre = json.dumps({"modo": "posix_0600", "b64": base64.b64encode(raw).decode("ascii")}).encode("utf-8")
    return sobre, "posix_0600"


def _desproteger_blob_tiingo(blob: bytes) -> bytes:
    if os.name == "nt":
        return desproteger(blob)
    datos = json.loads(blob.decode("utf-8"))
    if not isinstance(datos, dict) or datos.get("modo") != "posix_0600":
        raise ErrorTiingoOR27("Sobre de credencial local de Tiingo inválido.")
    return base64.b64decode(str(datos.get("b64") or ""))


def guardar_credencial_tiingo_dpapi(
    token: str,
    *,
    nombre_token: str = "or27-tiingo-starter",
    ruta: Path | None = None,
) -> dict:
    """Cifra y sella el token de Tiingo en Windows DPAPI fuera de Git y OneDrive. Cero secretos en salida."""
    tk = validar_credencial_tiingo(token)
    destino = Path(ruta) if ruta is not None else ruta_secreto_tiingo()
    destino.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        restringir_acl(destino.parent)
    else:
        os.chmod(destino.parent, 0o700)

    payload = {
        "provider": "tiingo_market",
        "plan_enforced": "starter_free_no_card",
        "token_name": (nombre_token or "or27-tiingo-starter").strip()[:80],
        "token": tk,
        "updated_at": time.time(),
    }
    cifrado, esquema = _proteger_blob_tiingo(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    temporal: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=destino.parent, prefix="tiingo-", delete=False) as fh:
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
        "fingerprint_sha256_12": huella_credencial_tiingo(tk),
    }


def obtener_credencial_tiingo(*, ruta: Path | None = None) -> dict:
    origen = Path(ruta) if ruta is not None else ruta_secreto_tiingo()
    if not origen.is_file():
        raise ErrorTiingoOR27("No hay credencial de Tiingo sellada en DPAPI.")
    try:
        datos = json.loads(_desproteger_blob_tiingo(origen.read_bytes()).decode("utf-8"))
    except Exception as exc:
        raise ErrorTiingoOR27("No se pudo descifrar el almacén DPAPI de Tiingo.") from exc
    tk = validar_credencial_tiingo(datos.get("token", ""))
    return {
        "token": tk,
        "token_name": str(datos.get("token_name") or "or27-tiingo-starter"),
        "fuente": "dpapi_local",
        "fingerprint_sha256_12": huella_credencial_tiingo(tk),
    }


def tiingo_disponible(*, ruta_secreto: Path | None = None) -> bool:
    try:
        return bool(obtener_credencial_tiingo(ruta=ruta_secreto).get("token"))
    except ErrorTiingoOR27:
        return False


def estado_cuota_tiingo(*, ahora_ts: float | None = None, catalogo: dict | None = None) -> dict:
    """Evalúa la triple guarda de Tiingo Starter Free en SQL (fail-closed): 45/50 req/h, 900/1,000 req/día, 450/500 símbolos/mes."""
    cat = catalogo or finops.cargar_catalogo_precios()
    lim_h = int(finops.valor_catalogo("cuotas_tiingo", "req_hora_free", catalogo=cat))
    tope_h = int(finops.valor_catalogo("cuotas_tiingo", "req_hora_tope_preventivo", catalogo=cat))
    lim_d = int(finops.valor_catalogo("cuotas_tiingo", "req_dia_free", catalogo=cat))
    tope_d = int(finops.valor_catalogo("cuotas_tiingo", "req_dia_tope_preventivo", catalogo=cat))
    lim_s = int(finops.valor_catalogo("cuotas_tiingo", "simbolos_mes_free", catalogo=cat))
    tope_s = int(finops.valor_catalogo("cuotas_tiingo", "simbolos_mes_tope_preventivo", catalogo=cat))

    ts_ref = time.time() if ahora_ts is None else float(ahora_ts)
    inicio_dia = finops.inicio_dia_utc_ts(ts_ref)
    inicio_mes = finops.inicio_mes_utc_ts(ts_ref)
    corte_1h = ts_ref - 3600.0
    uso_1h = finops.consultar_uso_conector_sql(
        "tiingo-market",
        tope_preventivo=tope_h,
        metrica="operaciones_count",
        desde_ts=corte_1h,
        hasta_ts=ts_ref + 60,
    )
    uso_hoy = finops.consultar_uso_conector_sql(
        "tiingo-market",
        tope_preventivo=tope_d,
        metrica="operaciones_count",
        desde_ts=inicio_dia,
        hasta_ts=ts_ref + 60,
    )
    req_1h = int(round(float(uso_1h["usado"])))
    req_hoy = int(round(float(uso_hoy["usado"])))
    simbolos_mes: set[str] = set()
    fallo_sql = ("error_fail_closed" in uso_1h) or ("error_fail_closed" in uso_hoy)
    if not fallo_sql:
        try:
            from .almacen import es_postgres
            from . import estado as db

            if es_postgres():
                from .almacen import postgres

                with postgres.conexion_pg() as conn:
                    filas_m = conn.execute(
                        "SELECT DISTINCT model FROM orquestador.cost_ledger WHERE LOWER(provider) = 'tiingo-market' AND created >= %s AND created <= %s",
                        (inicio_mes, ts_ref + 60),
                    ).fetchall()
            else:
                with db.conexion() as conn:
                    filas_m = conn.execute(
                        "SELECT DISTINCT model FROM cost_ledger WHERE LOWER(provider) = 'tiingo-market' AND created >= ? AND created <= ?",
                        (inicio_mes, ts_ref + 60),
                    ).fetchall()
            for fm in filas_m:
                mod = str(fm["model"] or "")
                if mod.startswith("tiingo:"):
                    for tk_part in mod[7:].split(","):
                        tk_clean = tk_part.strip().upper()
                        if tk_clean:
                            simbolos_mes.add(tk_clean)
        except Exception:
            fallo_sql = True

    permitido = (not fallo_sql) and bool(uso_1h["permitido"]) and bool(uso_hoy["permitido"]) and (len(simbolos_mes) < tope_s)
    return {
        "req_hora_free": lim_h,
        "tope_preventivo_req_hora": tope_h,
        "req_usadas_1h": req_1h,
        "req_dia_free": lim_d,
        "tope_preventivo_req_dia": tope_d,
        "req_usadas_hoy": req_hoy,
        "simbolos_mes_free": lim_s,
        "tope_preventivo_simbolos_mes": tope_s,
        "simbolos_unicos_mes": tope_s if fallo_sql else len(simbolos_mes),
        "lista_simbolos_mes": sorted(simbolos_mes),
        "permitido": permitido,
    }


def _reservar_guarda_tiingo(nuevos_simbolos: list[str]) -> tuple[dict, str]:
    cuota = estado_cuota_tiingo()
    if cuota["req_usadas_1h"] >= cuota["tope_preventivo_req_hora"]:
        raise ErrorCuotaTiingoPreventiva(
            f"Guarda horaria de Tiingo Starter alcanzada ({cuota['req_usadas_1h']} / {cuota['tope_preventivo_req_hora']} req/h)."
        )
    if cuota["req_usadas_hoy"] >= cuota["tope_preventivo_req_dia"]:
        raise ErrorCuotaTiingoPreventiva(
            f"Guarda diaria de Tiingo Starter alcanzada ({cuota['req_usadas_hoy']} / {cuota['tope_preventivo_req_dia']} req/día)."
        )
    conocidos = set(cuota.get("lista_simbolos_mes") or ())
    proyectados = conocidos | {s.strip().upper() for s in nuevos_simbolos if s.strip()}
    if len(proyectados) > cuota["tope_preventivo_simbolos_mes"] and not ({s.strip().upper() for s in nuevos_simbolos} <= conocidos):
        raise ErrorCuotaTiingoPreventiva(
            f"Guarda mensual de símbolos únicos en Tiingo Starter alcanzada ({len(proyectados)} > {cuota['tope_preventivo_simbolos_mes']} de {cuota['simbolos_mes_free']})."
        )
    ahora = time.time()
    res_h = finops.verificar_y_reservar_cuota_conector(
        "tiingo-market",
        tope_preventivo=cuota["tope_preventivo_req_hora"],
        unidades=1.0,
        metrica="operaciones_count",
        desde_ts=ahora - 3600.0,
    )
    if not res_h["permitido"]:
        raise ErrorCuotaTiingoPreventiva(
            f"Guarda horaria de Tiingo Starter alcanzada ({int(res_h['usado'])} / {cuota['tope_preventivo_req_hora']} req/h)."
        )
    uso_d = finops.consultar_uso_conector_sql(
        "tiingo-market",
        tope_preventivo=cuota["tope_preventivo_req_dia"],
        metrica="operaciones_count",
        desde_ts=finops.inicio_dia_utc_ts(ahora),
    )
    if int(round(float(uso_d["usado"]))) > cuota["tope_preventivo_req_dia"] or "error_fail_closed" in uso_d:
        finops.liberar_reserva_cuota_conector(res_h["reserva_id"])
        raise ErrorCuotaTiingoPreventiva(
            f"Guarda diaria de Tiingo Starter alcanzada ({int(uso_d['usado'])} / {cuota['tope_preventivo_req_dia']} req/día)."
        )
    return cuota, res_h["reserva_id"]


def _http_tiingo_real(
    url: str,
    token: str,
    *,
    timeout_s: float = TIMEOUT_TIINGO_S,
) -> dict | list:
    url_segura = validar_url_tiingo_segura(url)
    req = urllib.request.Request(
        url_segura,
        headers={
            "Authorization": f"Token {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "OR27-ZeroTrust-TiingoMarket/5.7",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = resp.read(15 * 1024 * 1024)
        return json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw_err = b""
        try:
            raw_err = exc.read()[:1500]
        except Exception:
            pass
        detalle = raw_err.decode("utf-8", errors="replace")
        raise ErrorTiingoOR27(
            f"HTTP {exc.code} desde Tiingo API: {_sanitizar_texto_tiingo(detalle, token)}"
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise ErrorTiingoOR27(
            f"Error consultando Tiingo API: {_sanitizar_texto_tiingo(str(exc), token)}"
        ) from exc


def _auditar_parametro_tiingo(texto: str, *, contiene_sensibles: bool = False, strict_region: str = "") -> str:
    if contiene_sensibles:
        raise ErrorSeguridadTiingo("Consulta Tiingo bloqueada: la tarea contiene PII o datos sensibles.")
    if (strict_region or "").strip():
        raise ErrorSeguridadTiingo(f"Consulta Tiingo bloqueada por strict_region_residency ({strict_region!r}).")
    limpio = (texto or "").strip()
    if not limpio:
        raise ValueError("El símbolo o parámetro de Tiingo no puede estar vacío.")
    muestra = limpio if len(limpio) >= 3 else f"tk {limpio}"
    if (
        compuertas.evaluar_g0(muestra)["contiene_sensibles"]
        or seguridad_llm.redactar_pii_y_secretos_l1(limpio)["total_redacciones"] > 0
    ):
        raise ErrorSeguridadTiingo("Consulta Tiingo bloqueada: G0 / DLP L1 detectaron PII o credenciales.")
    return limpio


def obtener_precios_diarios_tiingo(
    ticker: str,
    *,
    fecha_inicio: str = "",
    fecha_fin: str = "",
    frecuencia: str = "daily",
    limite: int = 30,
    incluir_metadatos: bool = True,
    task_id: str = "",
    turno: int = 1,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., dict | list] | None = None,
) -> dict:
    """Obtiene precios históricos OHLCV ajustados por dividendos y splits (`adjClose`) en Tiingo Starter ($0/mes)."""
    limpio = _auditar_parametro_tiingo(ticker, contiene_sensibles=contiene_sensibles, strict_region=strict_region)
    tk = limpio.upper()
    if not _PATRON_TICKER.fullmatch(tk):
        raise ValueError(f"Formato de ticker inválido para Tiingo: {ticker!r}")
    freq = (frecuencia or "daily").strip().casefold()
    if freq not in FRECUENCIAS_EOD_VALIDAS:
        raise ValueError(f"Frecuencia EOD inválida: {frecuencia!r}. Válidas: {', '.join(sorted(FRECUENCIAS_EOD_VALIDAS))}")
    for et, vf in (("fecha_inicio", fecha_inicio), ("fecha_fin", fecha_fin)):
        if vf and not _FECHA_ISO_RE.fullmatch(vf.strip()):
            raise ValueError(f"{et} debe tener formato YYYY-MM-DD.")

    _, res_id_eod = _reservar_guarda_tiingo([tk])
    try:
        cred = obtener_credencial_tiingo(ruta=ruta_secreto)
        tope = max(1, min(365, int(limite or 30)))

        if not fecha_inicio:
            dias_ventana = max(60, tope * (35 if freq == "monthly" else 10 if freq == "weekly" else 370 if freq == "annually" else 2))
            inicio_dt = datetime.now(tz=timezone.utc) - timedelta(days=min(3650, dias_ventana))
            f_ini = inicio_dt.strftime("%Y-%m-%d")
        else:
            f_ini = fecha_inicio.strip()

        params: dict[str, str] = {"startDate": f_ini, "resampleFreq": freq}
        if fecha_fin:
            params["endDate"] = fecha_fin.strip()

        transporte = http_transport or _http_tiingo_real
        t0 = time.monotonic()
        url_precios = f"{TIINGO_API_BASE}/tiingo/daily/{tk}/prices?{urllib.parse.urlencode(params)}"
        datos_raw = transporte(url_precios, cred["token"])
        finops.registrar_uso_y_costo(
            task_id=task_id or "tiingo-eod-p1",
            turno=max(1, int(turno or 1)),
            agent_role="plan",
            proveedor_cli="tiingo-market",
            modelo=f"tiingo:{tk}",
            familia="tiingo",
            region="global",
            token_source="compute",
            input_tokens=1,
            output_tokens=len(datos_raw) if isinstance(datos_raw, list) else 1,
            costo_reportado_proveedor_usd=0.0,
            emitir_sse=bool(task_id),
        )
    finally:
        finops.liberar_reserva_cuota_conector(res_id_eod)

    meta_emisor: dict = {"nombre": tk, "bolsa": "", "moneda": "USD"}
    if incluir_metadatos:
        res_id_meta = ""
        try:
            _, res_id_meta = _reservar_guarda_tiingo([tk])
            url_meta = f"{TIINGO_API_BASE}/tiingo/daily/{tk}"
            datos_meta = transporte(url_meta, cred["token"])
            if isinstance(datos_meta, dict):
                meta_emisor = {
                    "nombre": str(datos_meta.get("name") or tk),
                    "bolsa": str(datos_meta.get("exchangeCode") or ""),
                    "moneda": "USD",
                    "inicio_historico": str(datos_meta.get("startDate") or ""),
                    "fin_historico": str(datos_meta.get("endDate") or ""),
                }
            finops.registrar_uso_y_costo(
                task_id=task_id or "tiingo-meta-p1",
                turno=max(1, int(turno or 1)),
                agent_role="plan",
                proveedor_cli="tiingo-market",
                modelo=f"tiingo:{tk}",
                familia="tiingo",
                region="global",
                token_source="compute",
                input_tokens=1,
                output_tokens=1,
                costo_reportado_proveedor_usd=0.0,
                emitir_sse=False,
            )
        except (ErrorTiingoOR27, ErrorCuotaTiingoPreventiva):
            pass
        finally:
            finops.liberar_reserva_cuota_conector(res_id_meta)
    latencia_ms = round((time.monotonic() - t0) * 1000.0, 2)

    barras_lista = datos_raw if isinstance(datos_raw, list) else []
    barras: list[dict] = []
    for b in reversed(barras_lista[-tope:]):
        if not isinstance(b, dict):
            continue
        barras.append(
            {
                "fecha": str(b.get("date") or "")[:10],
                "open": b.get("open"),
                "high": b.get("high"),
                "low": b.get("low"),
                "close": b.get("close"),
                "volume": b.get("volume"),
                "adjClose": b.get("adjClose"),
                "divCash": b.get("divCash", 0.0),
                "splitFactor": b.get("splitFactor", 1.0),
            }
        )

    resumen = {
        "ok": True,
        "proveedor": "tiingo_starter",
        "costo_usd": 0.0,
        "ticker": tk,
        **meta_emisor,
        "frecuencia": freq,
        "total_barras": len(barras),
        "precios": barras,
        "latencia_ms": latencia_ms,
    }
    blindado = perfiles_mcp.blindar_respuesta_conector_externo(
        json.dumps(resumen, ensure_ascii=False),
        conector="tiingo_market",
    )
    resumen["nonce"] = blindado["nonce"]
    resumen["sobre_seguro"] = blindado["sobre_seguro"]
    return resumen


def obtener_cotizacion_iex_tiingo(
    tickers: str | list[str],
    *,
    task_id: str = "",
    turno: int = 1,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., dict | list] | None = None,
) -> dict:
    """Obtiene cotizaciones intradía / último cierre desde Tiingo IEX para 1 a 10 acciones/ETFs ($0/mes)."""
    cadena = ",".join(tickers) if isinstance(tickers, list) else str(tickers or "")
    limpio = _auditar_parametro_tiingo(cadena, contiene_sensibles=contiene_sensibles, strict_region=strict_region)
    lista_tks = []
    for parte in limpio.split(","):
        tk = parte.strip().upper()
        if not tk:
            continue
        if not _PATRON_TICKER.fullmatch(tk):
            raise ValueError(f"Ticker inválido en consulta IEX: {parte!r}")
        if tk not in lista_tks:
            lista_tks.append(tk)
    if not lista_tks or len(lista_tks) > 10:
        raise ValueError("Especifica entre 1 y 10 tickers bursátiles para Tiingo IEX.")

    _, res_id_iex = _reservar_guarda_tiingo(lista_tks)
    try:
        cred = obtener_credencial_tiingo(ruta=ruta_secreto)
        transporte = http_transport or _http_tiingo_real
        t0 = time.monotonic()
        datos = transporte(f"{TIINGO_API_BASE}/iex/{','.join(lista_tks)}", cred["token"])
        latencia_ms = round((time.monotonic() - t0) * 1000.0, 2)

        filas = datos if isinstance(datos, list) else ([datos] if isinstance(datos, dict) else [])
        cotizaciones = []
        for c in filas:
            if not isinstance(c, dict):
                continue
            cotizaciones.append(
                {
                    "ticker": str(c.get("ticker") or "").upper(),
                    "timestamp": str(c.get("timestamp") or ""),
                    "ultimo": c.get("tngoLast") if c.get("tngoLast") is not None else c.get("last"),
                    "cierre_previo": c.get("prevClose"),
                    "open": c.get("open"),
                    "high": c.get("high"),
                    "low": c.get("low"),
                    "volume": c.get("volume"),
                }
            )

        finops.registrar_uso_y_costo(
            task_id=task_id or "tiingo-iex-p1",
            turno=max(1, int(turno or 1)),
            agent_role="plan",
            proveedor_cli="tiingo-market",
            modelo=f"tiingo:{','.join(lista_tks)}",
            familia="tiingo",
            region="global",
            token_source="compute",
            input_tokens=1,
            output_tokens=len(cotizaciones),
            costo_reportado_proveedor_usd=0.0,
            emitir_sse=bool(task_id),
        )
    finally:
        finops.liberar_reserva_cuota_conector(res_id_iex)

    resumen = {
        "ok": True,
        "proveedor": "tiingo_iex",
        "costo_usd": 0.0,
        "tickers": lista_tks,
        "cotizaciones": cotizaciones,
        "latencia_ms": latencia_ms,
    }
    blindado = perfiles_mcp.blindar_respuesta_conector_externo(
        json.dumps(resumen, ensure_ascii=False),
        conector="tiingo_iex",
    )
    resumen["nonce"] = blindado["nonce"]
    resumen["sobre_seguro"] = blindado["sobre_seguro"]
    return resumen


def obtener_precios_cripto_tiingo(
    par_cripto: str = "btcusd",
    *,
    frecuencia: str = "1day",
    limite: int = 30,
    task_id: str = "",
    turno: int = 1,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., dict | list] | None = None,
) -> dict:
    """Obtiene barras OHLCV agregadas de criptoactivos en Tiingo (`btcusd`, `ethusd`, `solusd`, $0/mes)."""
    limpio = _auditar_parametro_tiingo(par_cripto, contiene_sensibles=contiene_sensibles, strict_region=strict_region)
    par = limpio.lower().replace("/", "").replace("-", "")
    if not _PATRON_PAR_CRIPTO.fullmatch(par):
        raise ValueError(f"Par cripto inválido para Tiingo: {par_cripto!r} (ej. 'btcusd', 'ethusd').")
    freq = (frecuencia or "1day").strip().casefold()
    if freq not in FRECUENCIAS_CRIPTO_VALIDAS:
        raise ValueError(f"Frecuencia cripto inválida: {frecuencia!r}")

    _, res_id_cr = _reservar_guarda_tiingo([par.upper()])
    try:
        cred = obtener_credencial_tiingo(ruta=ruta_secreto)
        tope = max(1, min(120, int(limite or 30)))
        inicio_dt = datetime.now(tz=timezone.utc) - timedelta(days=max(7, tope + 5))
        params = {
            "tickers": par,
            "startDate": inicio_dt.strftime("%Y-%m-%d"),
            "resampleFreq": freq,
        }
        transporte = http_transport or _http_tiingo_real
        t0 = time.monotonic()
        datos = transporte(f"{TIINGO_API_BASE}/tiingo/crypto/prices?{urllib.parse.urlencode(params)}", cred["token"])
        latencia_ms = round((time.monotonic() - t0) * 1000.0, 2)

        nodo = datos[0] if isinstance(datos, list) and datos and isinstance(datos[0], dict) else {}
        price_data = nodo.get("priceData") if isinstance(nodo.get("priceData"), list) else []
        barras = [
            {
                "fecha": str(p.get("date") or ""),
                "open": p.get("open"),
                "high": p.get("high"),
                "low": p.get("low"),
                "close": p.get("close"),
                "volume": p.get("volume"),
            }
            for p in reversed(price_data[-tope:])
            if isinstance(p, dict)
        ]

        finops.registrar_uso_y_costo(
            task_id=task_id or "tiingo-crypto-p1",
            turno=max(1, int(turno or 1)),
            agent_role="plan",
            proveedor_cli="tiingo-market",
            modelo=f"tiingo:{par.upper()}",
            familia="tiingo",
            region="global",
            token_source="compute",
            input_tokens=1,
            output_tokens=len(barras),
            costo_reportado_proveedor_usd=0.0,
            emitir_sse=bool(task_id),
        )
    finally:
        finops.liberar_reserva_cuota_conector(res_id_cr)

    resumen = {
        "ok": True,
        "proveedor": "tiingo_crypto",
        "costo_usd": 0.0,
        "ticker": par.upper(),
        "frecuencia": freq,
        "total_barras": len(barras),
        "precios": barras,
        "latencia_ms": latencia_ms,
    }
    blindado = perfiles_mcp.blindar_respuesta_conector_externo(
        json.dumps(resumen, ensure_ascii=False),
        conector="tiingo_crypto",
    )
    resumen["nonce"] = blindado["nonce"]
    resumen["sobre_seguro"] = blindado["sobre_seguro"]
    return resumen


def aprovisionar_y_sellar_tiingo(
    token: str,
    *,
    nombre_token: str = "or27-tiingo-starter",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., dict | list] | None = None,
) -> dict:
    """Verifica el token en vivo contra `GET /api/test` y lo sella en Windows DPAPI."""
    tk = validar_credencial_tiingo(token)
    transporte = http_transport or _http_tiingo_real
    datos = transporte(f"{TIINGO_API_BASE}/api/test", tk)
    mensaje = str(datos.get("message") or "") if isinstance(datos, dict) else ""
    if "successfully" not in mensaje.casefold():
        raise ErrorTiingoOR27("Tiingo /api/test no confirmó autenticación exitosa.")
    sellado = guardar_credencial_tiingo_dpapi(tk, nombre_token=nombre_token, ruta=ruta_secreto)
    return {
        **sellado,
        "verificado_en_vivo": True,
        "mensaje_api_test": mensaje,
    }


def estado_tiingo(*, ruta_secreto: Path | None = None) -> dict:
    """Resumen público sin secretos del conector oficial Tiingo Starter en OR27."""
    cuota = estado_cuota_tiingo()
    cuota_publica = {k: v for k, v in cuota.items() if k != "lista_simbolos_mes"}
    try:
        cred = obtener_credencial_tiingo(ruta=ruta_secreto)
    except ErrorTiingoOR27:
        return {
            "configurado": False,
            "listo": False,
            "proveedor": "tiingo_starter",
            "costo_mensual_usd": 0.0,
            **cuota_publica,
        }
    return {
        "configurado": True,
        "listo": bool(cuota["permitido"]),
        "proveedor": "tiingo_starter",
        "token_name": cred["token_name"],
        "fingerprint_sha256_12": cred["fingerprint_sha256_12"],
        "sin_tarjeta_obligatorio": True,
        "costo_mensual_usd": 0.0,
        **cuota_publica,
    }


# --- Servidor MCP `stdio` JSON-RPC 2.0 de solo lectura para Perfil P1 (`or27-tiingo-market`) ---

_MCP_TOOLS_TIINGO = [
    {
        "name": "tiingo_daily_prices",
        "description": (
            "Obtiene precios históricos OHLCV ajustados por dividendos y splits (adjClose, divCash, splitFactor) "
            "para acciones y ETFs (AAPL, MSFT, NVDA, SPY, QQQ, etc.) desde Tiingo Starter ($0)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string", "description": "Ticker bursátil (ej. AAPL, NVDA, SPY)."},
                "fecha_inicio": {"type": "string", "default": "", "description": "YYYY-MM-DD opcional."},
                "fecha_fin": {"type": "string", "default": "", "description": "YYYY-MM-DD opcional."},
                "frecuencia": {"type": "string", "default": "daily", "description": "daily, weekly, monthly o annually."},
                "limite": {"type": "integer", "default": 30},
            },
            "required": ["ticker"],
        },
    },
    {
        "name": "tiingo_iex_quote",
        "description": "Obtiene cotizaciones intradía / último precio IEX para 1 a 10 acciones o ETFs de EE. UU. (ej. 'AAPL,MSFT,NVDA').",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tickers": {"type": "string", "description": "Uno o hasta 10 tickers separados por coma."},
            },
            "required": ["tickers"],
        },
    },
    {
        "name": "tiingo_crypto_prices",
        "description": "Obtiene precios OHLCV agregados de criptoactivos en Tiingo (ej. btcusd, ethusd, solusd).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "par_cripto": {"type": "string", "default": "btcusd"},
                "frecuencia": {"type": "string", "default": "1day", "description": "1day, 4hour, 1hour, 15min."},
                "limite": {"type": "integer", "default": 30},
            },
        },
    },
]


def manejar_mensaje_mcp_tiingo(
    mensaje: dict,
    *,
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., dict | list] | None = None,
) -> dict | None:
    """Procesa un mensaje JSON-RPC 2.0 MCP para `or27-tiingo-market`."""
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
                "serverInfo": {"name": "or27-tiingo-market", "version": "5.7.0"},
            },
        }
    if metodo == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if metodo == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": _MCP_TOOLS_TIINGO}}
    if metodo == "tools/call":
        nombre_tool = str(params.get("name") or "")
        args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        try:
            if nombre_tool == "tiingo_daily_prices":
                res = obtener_precios_diarios_tiingo(
                    str(args.get("ticker") or ""),
                    fecha_inicio=str(args.get("fecha_inicio") or ""),
                    fecha_fin=str(args.get("fecha_fin") or ""),
                    frecuencia=str(args.get("frecuencia") or "daily"),
                    limite=int(args.get("limite") or 30),
                    ruta_secreto=ruta_secreto,
                    http_transport=http_transport,
                )
            elif nombre_tool == "tiingo_iex_quote":
                res = obtener_cotizacion_iex_tiingo(
                    str(args.get("tickers") or ""),
                    ruta_secreto=ruta_secreto,
                    http_transport=http_transport,
                )
            elif nombre_tool == "tiingo_crypto_prices":
                res = obtener_precios_cripto_tiingo(
                    str(args.get("par_cripto") or "btcusd"),
                    frecuencia=str(args.get("frecuencia") or "1day"),
                    limite=int(args.get("limite") or 30),
                    ruta_secreto=ruta_secreto,
                    http_transport=http_transport,
                )
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {"code": -32601, "message": f"Herramienta MCP desconocida: {nombre_tool!r}"},
                }
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": res["sobre_seguro"]}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error Tiingo MCP: {_sanitizar_texto_tiingo(str(exc))}"}],
                    "isError": True,
                },
            }
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Método JSON-RPC no soportado: {metodo!r}"},
    }


def _servir_mcp_stdio() -> int:
    for linea in sys.stdin:
        cruda = linea.strip()
        if not cruda:
            continue
        try:
            msg = json.loads(cruda)
        except ValueError:
            continue
        resp = manejar_mensaje_mcp_tiingo(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    if "--mcp-stdio" in sys.argv:
        raise SystemExit(_servir_mcp_stdio())
    print(json.dumps(estado_tiingo(), indent=2, ensure_ascii=False))
