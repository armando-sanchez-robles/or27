"""Integración Zero-Trust de FRED (`Federal Reserve Economic Data` · Reserva Federal de St. Louis) en Perfil P1 (Fase 2.8a · ADR-027).

Garantías arquitectónicas y financieras:
1. Custodia cifrada con Windows DPAPI (`%LOCALAPPDATA%\\OR27\\seguridad\\fred-token.dpapi`), cero llaves en Git,
   `.env`, URLs públicas devueltas, tests o logs.
2. Acceso oficial gratuito (**$0.00/mes sin tarjeta**, +800,000 series macroeconómicas de la Reserva Federal, BLS,
   BEA, Tesoro, OCDE y FMI), con limitador local de cortesía (`<= 90 req/min` frente al tope oficial de `120 req/min`)
   y guarda mensual preventiva en `cost_ledger` (`45,000 / 50,000` llamadas/mes).
3. Lista blanca estricta anti-SSRF exclusiva hacia `https://api.stlouisfed.org/fred/...` en puerto 443, con redacción
   automática de `?api_key=` en cualquier traza o error HTTP.
4. Servidor MCP `stdio` JSON-RPC 2.0 de solo lectura (`python -X utf8 -B -m app.fred_integracion --mcp-stdio`,
   `or27-fred-macro`) montado en Perfil `P1` (`finanzas_y_macro_auditada`) con sobre `<datos_no_confiables_or27 nonce="...">`
   y bloqueo automático ante PII (`G0`/DLP L1) o `strict_region_residency`.
"""
from __future__ import annotations

import base64
from collections import deque
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import threading
import time
from typing import Callable
import urllib.error
import urllib.parse
import urllib.request

from . import compuertas, finops, perfiles_mcp, seguridad_llm
from .seguridad_azure import desproteger, proteger, restringir_acl

FRED_API_BASE = "https://api.stlouisfed.org"
RUTAS_FRED_PERMITIDAS = frozenset(
    {
        "/fred/series",
        "/fred/series/observations",
        "/fred/series/search",
        "/fred/releases",
        "/fred/category",
        "/fred/category/series",
    }
)
TIMEOUT_FRED_S = 15.0
FRED_MAX_RPM_CORTESIA = int(finops.valor_catalogo("cuotas_fred", "max_rpm_cortesia"))
LIMITE_FRED_LLAMADAS_MES = int(finops.valor_catalogo("cuotas_fred", "llamadas_mes_free"))
TOPE_PREVENTIVO_FRED_LLAMADAS_MES = int(finops.valor_catalogo("cuotas_fred", "llamadas_tope_preventivo"))

_PATRON_FRED_KEY = re.compile(r"^[a-z0-9]{32}$")
_PATRON_SERIES_ID = re.compile(r"^[A-Z0-9][A-Z0-9_]{0,39}$")
_FECHA_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
UNIDADES_FRED_VALIDAS = frozenset({"lin", "chg", "ch1", "pch", "pc1", "pca", "cch", "cca", "log"})
FRECUENCIAS_FRED_VALIDAS = frozenset({"", "d", "w", "bw", "m", "q", "sa", "a"})

SERIES_FRED_CANONICAS: dict[str, tuple[str, str]] = {
    "fedfunds": ("FEDFUNDS", "Federal Funds Effective Rate (%)"),
    "sofr": ("SOFR", "Secured Overnight Financing Rate (%)"),
    "cpi": ("CPIAUCSL", "Consumer Price Index for All Urban Consumers (CPI-U)"),
    "cpi_us": ("CPIAUCSL", "Consumer Price Index for All Urban Consumers (CPI-U)"),
    "core_cpi": ("CPILFESL", "Core CPI Less Food and Energy"),
    "pce": ("PCEPI", "Personal Consumption Expenditures Price Index"),
    "core_pce": ("PCEPILFE", "Core PCE Excluding Food and Energy"),
    "gdp_real": ("GDPC1", "Real Gross Domestic Product (Chained 2017 Dollars)"),
    "gdp_nominal": ("GDP", "Gross Domestic Product (Billions of Dollars)"),
    "unrate": ("UNRATE", "U.S. Civilian Unemployment Rate (%)"),
    "unemployment_us": ("UNRATE", "U.S. Civilian Unemployment Rate (%)"),
    "payrolls": ("PAYEMS", "All Employees, Total Nonfarm Payrolls"),
    "dgs10": ("DGS10", "Market Yield on U.S. Treasury Securities at 10-Year Constant Maturity (%)"),
    "ust10y": ("DGS10", "Market Yield on U.S. Treasury Securities at 10-Year Constant Maturity (%)"),
    "dgs2": ("DGS2", "Market Yield on U.S. Treasury Securities at 2-Year Constant Maturity (%)"),
    "ust2y": ("DGS2", "Market Yield on U.S. Treasury Securities at 2-Year Constant Maturity (%)"),
    "t10y2y": ("T10Y2Y", "10-Year Treasury Constant Maturity Minus 2-Year Treasury Spread (%)"),
    "yield_curve": ("T10Y2Y", "10-Year Treasury Constant Maturity Minus 2-Year Treasury Spread (%)"),
    "hy_spread": ("BAMLH0A0HYM2", "ICE BofA US High Yield Index Option-Adjusted Spread (%)"),
    "vix": ("VIXCLS", "CBOE Volatility Index (VIX)"),
    "m2": ("M2SL", "M2 Money Stock (Billions of Dollars)"),
    "usd_mxn": ("DEXMXUS", "Mexican Pesos to One U.S. Dollar Spot Exchange Rate"),
    "dexmxus": ("DEXMXUS", "Mexican Pesos to One U.S. Dollar Spot Exchange Rate"),
}


class ErrorFredOR27(RuntimeError):
    """Error operativo sanitizado de FRED API (jamás expone `api_key`)."""


class ErrorSeguridadFred(PermissionError):
    """Violación Zero-Trust: anti-SSRF, PII/secretos en G0/DLP L1 o strict_region_residency."""


class ErrorCuotaFredPreventiva(PermissionError):
    """Guarda mensual preventiva alcanzada (45,000 / 50,000 llamadas/mes) en FRED API."""


class _LimitadorRpmFred:
    """Garantiza cumplimiento holgado del límite de tasa de FRED (`<= 90 req/min` frente a `120 req/min`)."""

    def __init__(self, max_por_minuto: int = FRED_MAX_RPM_CORTESIA):
        self._max = max(5, int(max_por_minuto))
        self._lock = threading.Lock()
        self._marcas: deque[float] = deque()

    def esperar_turno(self) -> None:
        while True:
            espera = 0.0
            with self._lock:
                ahora = time.monotonic()
                while self._marcas and (ahora - self._marcas[0]) >= 60.0:
                    self._marcas.popleft()
                if len(self._marcas) < self._max:
                    self._marcas.append(ahora)
                    return
                espera = max(0.05, 60.0 - (ahora - self._marcas[0]))
            time.sleep(min(espera, 0.5))


_LIMITADOR_FRED = _LimitadorRpmFred(FRED_MAX_RPM_CORTESIA)


def ruta_secreto_fred() -> Path:
    override = (os.getenv("OR27_FRED_SECRET_PATH") or "").strip()
    if override:
        return Path(override)
    if os.name == "nt" and os.getenv("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "fred-token.dpapi"
    base_posix = Path(os.getenv("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base_posix / "or27" / "seguridad" / "fred-token.sec"


def validar_credencial_fred(api_key: str) -> str:
    crudo = api_key or ""
    if "\ufeff" in crudo or "\x00" in crudo or crudo.startswith("\ufeff"):
        raise ErrorFredOR27("Se detectó BOM o bytes nulos en la credencial de FRED.")
    ak = crudo.strip().lower()
    if not _PATRON_FRED_KEY.fullmatch(ak):
        raise ErrorFredOR27("Formato de API Key de FRED inválido (se esperan 32 caracteres alfanuméricos en minúsculas).")
    return ak


def huella_credencial_fred(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("ascii")).hexdigest()[:12]


def _sanitizar_texto_fred(texto: str, api_key: str = "") -> str:
    limpio = str(texto or "").strip()
    if api_key and len(api_key) >= 8:
        limpio = limpio.replace(api_key, "[REDACTED_FRED_KEY]")
        limpio = limpio.replace(api_key.upper(), "[REDACTED_FRED_KEY]")
    limpio = re.sub(r"(?i)([?&]api_key=)[0-9a-zA-Z_-]{8,64}", r"\1[REDACTED]", limpio)
    return limpio[:400]


def validar_url_fred_segura(url: str) -> str:
    """Garantiza anti-SSRF estricto hacia `https://api.stlouisfed.org/fred/...` en puerto 443."""
    texto = (url or "").strip()
    parsed = urllib.parse.urlsplit(texto)
    host = (parsed.hostname or "").casefold()
    if parsed.scheme != "https" or parsed.port not in (None, 443):
        raise ErrorSeguridadFred(f"URL bloqueada fuera de HTTPS FRED: {_sanitizar_texto_fred(url)!r}")
    if parsed.username or parsed.password or parsed.fragment or ".." in parsed.path:
        raise ErrorSeguridadFred("Credenciales en URL, fragmentos o path traversal prohibidos en cliente FRED.")
    if host == "api.stlouisfed.org" and parsed.path in RUTAS_FRED_PERMITIDAS:
        return texto
    raise ErrorSeguridadFred(f"Host o ruta no autorizada en lista blanca FRED: {host}{parsed.path}")


def _proteger_blob_fred(raw: bytes) -> tuple[bytes, str]:
    if os.name == "nt":
        return proteger(raw), "dpapi_windows"
    sobre = json.dumps({"modo": "posix_0600", "b64": base64.b64encode(raw).decode("ascii")}).encode("utf-8")
    return sobre, "posix_0600"


def _desproteger_blob_fred(blob: bytes) -> bytes:
    if os.name == "nt":
        return desproteger(blob)
    datos = json.loads(blob.decode("utf-8"))
    if not isinstance(datos, dict) or datos.get("modo") != "posix_0600":
        raise ErrorFredOR27("Sobre de credencial local de FRED inválido.")
    return base64.b64decode(str(datos.get("b64") or ""))


def guardar_credencial_fred_dpapi(
    api_key: str,
    *,
    nombre_token: str = "or27-fred-apikey",
    ruta: Path | None = None,
) -> dict:
    """Cifra y sella la API key de FRED en Windows DPAPI fuera de Git y OneDrive. Cero secretos en salida."""
    ak = validar_credencial_fred(api_key)
    destino = Path(ruta) if ruta is not None else ruta_secreto_fred()
    destino.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        restringir_acl(destino.parent)
    else:
        os.chmod(destino.parent, 0o700)

    payload = {
        "provider": "fred_stlouisfed",
        "plan_enforced": "free_official_no_card",
        "token_name": (nombre_token or "or27-fred-apikey").strip()[:80],
        "api_key": ak,
        "updated_at": time.time(),
    }
    cifrado, esquema = _proteger_blob_fred(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    temporal: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=destino.parent, prefix="fred-", delete=False) as fh:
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
        "fingerprint_sha256_12": huella_credencial_fred(ak),
    }


def obtener_credencial_fred(*, ruta: Path | None = None) -> dict:
    origen = Path(ruta) if ruta is not None else ruta_secreto_fred()
    if not origen.is_file():
        raise ErrorFredOR27("No hay credencial de FRED sellada en DPAPI.")
    try:
        datos = json.loads(_desproteger_blob_fred(origen.read_bytes()).decode("utf-8"))
    except Exception as exc:
        raise ErrorFredOR27("No se pudo descifrar el almacén DPAPI de FRED.") from exc
    ak = validar_credencial_fred(datos.get("api_key", ""))
    return {
        "api_key": ak,
        "token_name": str(datos.get("token_name") or "or27-fred-apikey"),
        "fuente": "dpapi_local",
        "fingerprint_sha256_12": huella_credencial_fred(ak),
    }


def fred_disponible(*, ruta_secreto: Path | None = None) -> bool:
    try:
        return bool(obtener_credencial_fred(ruta=ruta_secreto).get("api_key"))
    except ErrorFredOR27:
        return False


def estado_cuota_mensual_fred(*, ahora_ts: float | None = None, catalogo: dict | None = None) -> dict:
    cat = catalogo or finops.cargar_catalogo_precios()
    lim_free = int(finops.valor_catalogo("cuotas_fred", "llamadas_mes_free", catalogo=cat))
    tope_prev = int(finops.valor_catalogo("cuotas_fred", "llamadas_tope_preventivo", catalogo=cat))

    ts_ref = time.time() if ahora_ts is None else float(ahora_ts)
    uso = finops.consultar_uso_conector_sql(
        "fred-macro",
        tope_preventivo=tope_prev,
        metrica="operaciones_count",
        desde_ts=finops.inicio_mes_utc_ts(ts_ref),
        hasta_ts=ts_ref + 60,
    )
    usadas = int(round(float(uso["usado"])))
    return {
        "llamadas_mes_free": lim_free,
        "tope_preventivo_llamadas": tope_prev,
        "llamadas_usadas_mes": usadas,
        "llamadas_restantes_preventivo": max(0, tope_prev - usadas),
        "permitido": bool(uso["permitido"]),
    }


def _http_fred_real(
    url: str,
    *,
    api_key_para_redaccion: str = "",
    timeout_s: float = TIMEOUT_FRED_S,
) -> dict:
    url_segura = validar_url_fred_segura(url)
    _LIMITADOR_FRED.esperar_turno()
    req = urllib.request.Request(
        url_segura,
        headers={
            "Accept": "application/json",
            "User-Agent": "OR27-ZeroTrust-FREDMacro/5.6",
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
        raise ErrorFredOR27(
            f"HTTP {exc.code} desde FRED API: {_sanitizar_texto_fred(detalle, api_key_para_redaccion)}"
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise ErrorFredOR27(
            f"Error consultando FRED API: {_sanitizar_texto_fred(str(exc), api_key_para_redaccion)}"
        ) from exc


def _auditar_parametro_fred(texto: str, *, contiene_sensibles: bool = False, strict_region: str = "") -> str:
    if contiene_sensibles:
        raise ErrorSeguridadFred("Consulta FRED bloqueada: la tarea contiene PII o datos sensibles.")
    if (strict_region or "").strip():
        raise ErrorSeguridadFred(f"Consulta FRED bloqueada por strict_region_residency ({strict_region!r}).")
    limpio = (texto or "").strip()
    if not limpio:
        raise ValueError("El parámetro de consulta FRED no puede estar vacío.")
    muestra = limpio if len(limpio) >= 3 else f"ok {limpio}"
    if (
        compuertas.evaluar_g0(muestra)["contiene_sensibles"]
        or seguridad_llm.redactar_pii_y_secretos_l1(limpio)["total_redacciones"] > 0
    ):
        raise ErrorSeguridadFred("Consulta FRED bloqueada: G0 / DLP L1 detectaron PII o credenciales.")
    return limpio


def resolver_series_id_fred(series_id_o_alias: str) -> tuple[str, str]:
    clave = (series_id_o_alias or "").strip()
    alias_low = clave.casefold()
    if alias_low in SERIES_FRED_CANONICAS:
        return SERIES_FRED_CANONICAS[alias_low]
    cod = clave.upper()
    if not _PATRON_SERIES_ID.fullmatch(cod):
        raise ValueError(f"Identificador de serie FRED inválido: {series_id_o_alias!r}")
    return cod, cod


def obtener_serie_fred(
    series_id_o_alias: str,
    *,
    limite: int = 24,
    unidades: str = "lin",
    frecuencia: str = "",
    fecha_inicio: str = "",
    fecha_fin: str = "",
    orden: str = "desc",
    incluir_metadatos: bool = True,
    task_id: str = "",
    turno: int = 1,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., dict] | None = None,
) -> dict:
    """Obtiene observaciones oficiales y metadatos de una serie macroeconómica en FRED ($0/mes, escudo `nonce`)."""
    limpio = _auditar_parametro_fred(series_id_o_alias, contiene_sensibles=contiene_sensibles, strict_region=strict_region)
    cod_serie, desc_defecto = resolver_series_id_fred(limpio)

    uni = (unidades or "lin").strip().casefold()
    if uni not in UNIDADES_FRED_VALIDAS:
        raise ValueError(f"Unidades FRED inválidas: {unidades!r}. Válidas: {', '.join(sorted(UNIDADES_FRED_VALIDAS))}")
    freq = (frecuencia or "").strip().casefold()
    if freq not in FRECUENCIAS_FRED_VALIDAS:
        raise ValueError(f"Frecuencia FRED inválida: {frecuencia!r}")
    ord_norm = (orden or "desc").strip().casefold()
    if ord_norm not in ("asc", "desc"):
        raise ValueError("orden debe ser 'asc' o 'desc'.")
    for etiqueta_f, val_f in (("fecha_inicio", fecha_inicio), ("fecha_fin", fecha_fin)):
        if val_f and not _FECHA_ISO_RE.fullmatch(val_f.strip()):
            raise ValueError(f"{etiqueta_f} debe tener formato YYYY-MM-DD.")

    cuota = estado_cuota_mensual_fred()
    if not cuota["permitido"]:
        raise ErrorCuotaFredPreventiva(
            f"Guarda mensual de FRED alcanzada ({cuota['llamadas_usadas_mes']} / {cuota['tope_preventivo_llamadas']})."
        )
    tope_fr = int(cuota["tope_preventivo_llamadas"])
    res_q = finops.verificar_y_reservar_cuota_conector(
        "fred-macro",
        tope_preventivo=tope_fr,
        unidades=1.0,
        metrica="operaciones_count",
        desde_ts=finops.inicio_mes_utc_ts(),
    )
    if not res_q["permitido"]:
        raise ErrorCuotaFredPreventiva(
            f"Guarda mensual de FRED alcanzada ({int(res_q['usado'])} / {tope_fr})."
        )

    try:
        cred = obtener_credencial_fred(ruta=ruta_secreto)
        tope = max(1, min(500, int(limite or 24)))
        params_obs: dict[str, str | int] = {
            "series_id": cod_serie,
            "api_key": cred["api_key"],
            "file_type": "json",
            "sort_order": ord_norm,
            "limit": tope,
            "units": uni,
        }
        if freq:
            params_obs["frequency"] = freq
        if fecha_inicio:
            params_obs["observation_start"] = fecha_inicio.strip()
        if fecha_fin:
            params_obs["observation_end"] = fecha_fin.strip()

        transporte = http_transport or _http_fred_real
        t0 = time.monotonic()
        url_obs = f"{FRED_API_BASE}/fred/series/observations?{urllib.parse.urlencode(params_obs)}"
        datos_obs = transporte(url_obs, api_key_para_redaccion=cred["api_key"])

        meta_serie: dict = {"titulo": desc_defecto, "unidades_originales": "", "frecuencia": "", "ajuste_estacional": "", "ultima_actualizacion": ""}
        llamadas_consumidas = 1
        if incluir_metadatos:
            params_meta = {"series_id": cod_serie, "api_key": cred["api_key"], "file_type": "json"}
            url_meta = f"{FRED_API_BASE}/fred/series?{urllib.parse.urlencode(params_meta)}"
            try:
                datos_meta = transporte(url_meta, api_key_para_redaccion=cred["api_key"])
                llamadas_consumidas += 1
                s_list = datos_meta.get("seriess") if isinstance(datos_meta, dict) and isinstance(datos_meta.get("seriess"), list) else []
                if s_list and isinstance(s_list[0], dict):
                    s0 = s_list[0]
                    meta_serie = {
                        "titulo": str(s0.get("title") or desc_defecto),
                        "unidades_originales": str(s0.get("units") or ""),
                        "frecuencia": str(s0.get("frequency_short") or s0.get("frequency") or ""),
                        "ajuste_estacional": str(s0.get("seasonal_adjustment_short") or ""),
                        "ultima_actualizacion": str(s0.get("last_updated") or ""),
                    }
            except ErrorFredOR27:
                pass
        latencia_ms = round((time.monotonic() - t0) * 1000.0, 2)

        obs_raw = datos_obs.get("observations") if isinstance(datos_obs, dict) and isinstance(datos_obs.get("observations"), list) else []
        observaciones: list[dict] = []
        for item in obs_raw:
            if not isinstance(item, dict):
                continue
            val_txt = str(item.get("value") or "").strip()
            if not val_txt or val_txt == ".":
                continue
            try:
                val_num: float | str = float(val_txt)
            except ValueError:
                val_num = val_txt
            observaciones.append({"fecha": str(item.get("date") or ""), "valor": val_num})

        finops.registrar_uso_y_costo(
            task_id=task_id or "fred-macro-p1",
            turno=max(1, int(turno or 1)),
            agent_role="plan",
            proveedor_cli="fred-macro",
            modelo="fred-api-v1",
            familia="fred",
            region="global",
            token_source="compute",
            input_tokens=llamadas_consumidas,
            output_tokens=len(observaciones),
            costo_reportado_proveedor_usd=0.0,
            emitir_sse=bool(task_id),
        )
    finally:
        finops.liberar_reserva_cuota_conector(res_q["reserva_id"])

    resumen = {
        "ok": True,
        "proveedor": "fred_stlouisfed",
        "costo_usd": 0.0,
        "series_id": cod_serie,
        **meta_serie,
        "unidades_transformacion": uni,
        "fuente_publica_url": f"https://fred.stlouisfed.org/series/{cod_serie}",
        "total_observaciones": len(observaciones),
        "observaciones": observaciones,
        "latencia_ms": latencia_ms,
    }
    blindado = perfiles_mcp.blindar_respuesta_conector_externo(
        json.dumps(resumen, ensure_ascii=False),
        conector="fred_stlouisfed",
    )
    resumen["nonce"] = blindado["nonce"]
    resumen["sobre_seguro"] = blindado["sobre_seguro"]
    return resumen


def buscar_series_fred(
    consulta: str,
    *,
    limite: int = 10,
    task_id: str = "",
    turno: int = 1,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., dict] | None = None,
) -> dict:
    """Busca series macroeconómicas oficiales entre las +800,000 series de FRED ordenadas por popularidad."""
    limpia = _auditar_parametro_fred(consulta, contiene_sensibles=contiene_sensibles, strict_region=strict_region)
    if len(limpia) > 300:
        raise ValueError("La consulta de búsqueda en FRED no puede exceder 300 caracteres.")

    cuota = estado_cuota_mensual_fred()
    if not cuota["permitido"]:
        raise ErrorCuotaFredPreventiva(
            f"Guarda mensual de FRED alcanzada ({cuota['llamadas_usadas_mes']} / {cuota['tope_preventivo_llamadas']})."
        )
    tope_fr_s = int(cuota["tope_preventivo_llamadas"])
    res_q = finops.verificar_y_reservar_cuota_conector(
        "fred-macro",
        tope_preventivo=tope_fr_s,
        unidades=1.0,
        metrica="operaciones_count",
        desde_ts=finops.inicio_mes_utc_ts(),
    )
    if not res_q["permitido"]:
        raise ErrorCuotaFredPreventiva(
            f"Guarda mensual de FRED alcanzada ({int(res_q['usado'])} / {tope_fr_s})."
        )

    try:
        cred = obtener_credencial_fred(ruta=ruta_secreto)
        tope = max(1, min(50, int(limite or 10)))
        params = {
            "search_text": limpia,
            "api_key": cred["api_key"],
            "file_type": "json",
            "order_by": "popularity",
            "sort_order": "desc",
            "limit": tope,
        }
        transporte = http_transport or _http_fred_real
        t0 = time.monotonic()
        datos = transporte(
            f"{FRED_API_BASE}/fred/series/search?{urllib.parse.urlencode(params)}",
            api_key_para_redaccion=cred["api_key"],
        )
        latencia_ms = round((time.monotonic() - t0) * 1000.0, 2)

        lista_raw = datos.get("seriess") if isinstance(datos, dict) and isinstance(datos.get("seriess"), list) else []
        series: list[dict] = []
        for s in lista_raw:
            if not isinstance(s, dict) or not s.get("id"):
                continue
            series.append(
                {
                    "series_id": str(s["id"]),
                    "titulo": str(s.get("title") or "")[:240],
                    "frecuencia": str(s.get("frequency_short") or ""),
                    "unidades": str(s.get("units_short") or s.get("units") or ""),
                    "ajuste_estacional": str(s.get("seasonal_adjustment_short") or ""),
                    "inicio": str(s.get("observation_start") or ""),
                    "fin": str(s.get("observation_end") or ""),
                    "popularidad": int(s.get("popularity") or 0),
                    "url": f"https://fred.stlouisfed.org/series/{s['id']}",
                }
            )

        finops.registrar_uso_y_costo(
            task_id=task_id or "fred-search-p1",
            turno=max(1, int(turno or 1)),
            agent_role="plan",
            proveedor_cli="fred-macro",
            modelo="fred-search-v1",
            familia="fred",
            region="global",
            token_source="compute",
            input_tokens=1,
            output_tokens=len(series),
            costo_reportado_proveedor_usd=0.0,
            emitir_sse=bool(task_id),
        )
    finally:
        finops.liberar_reserva_cuota_conector(res_q["reserva_id"])

    resumen = {
        "ok": True,
        "proveedor": "fred_stlouisfed",
        "costo_usd": 0.0,
        "consulta": limpia,
        "total_resultados": len(series),
        "series": series,
        "latencia_ms": latencia_ms,
    }
    blindado = perfiles_mcp.blindar_respuesta_conector_externo(
        json.dumps(resumen, ensure_ascii=False),
        conector="fred_stlouisfed",
    )
    resumen["nonce"] = blindado["nonce"]
    resumen["sobre_seguro"] = blindado["sobre_seguro"]
    return resumen


def aprovisionar_y_sellar_fred(
    api_key: str,
    *,
    nombre_token: str = "or27-fred-apikey",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., dict] | None = None,
) -> dict:
    """Verifica en vivo la llave contra `/fred/series?series_id=FEDFUNDS` y la sella en Windows DPAPI."""
    ak = validar_credencial_fred(api_key)
    transporte = http_transport or _http_fred_real
    url_verif = f"{FRED_API_BASE}/fred/series?{urllib.parse.urlencode({'series_id': 'FEDFUNDS', 'api_key': ak, 'file_type': 'json'})}"
    datos = transporte(url_verif, api_key_para_redaccion=ak)
    s_list = datos.get("seriess") if isinstance(datos, dict) and isinstance(datos.get("seriess"), list) else []
    if not s_list:
        raise ErrorFredOR27("FRED API no devolvió metadatos válidos para la serie canónica FEDFUNDS.")
    sellado = guardar_credencial_fred_dpapi(ak, nombre_token=nombre_token, ruta=ruta_secreto)
    return {
        **sellado,
        "verificado_en_vivo": True,
        "serie_verificada": str(s_list[0].get("id") or "FEDFUNDS"),
        "ultima_actualizacion_fedfunds": str(s_list[0].get("last_updated") or ""),
    }


def estado_fred(*, ruta_secreto: Path | None = None) -> dict:
    """Resumen público sin secretos del conector oficial FRED en OR27."""
    cuota = estado_cuota_mensual_fred()
    try:
        cred = obtener_credencial_fred(ruta=ruta_secreto)
    except ErrorFredOR27:
        return {
            "configurado": False,
            "listo": False,
            "proveedor": "fred_stlouisfed",
            "costo_mensual_usd": 0.0,
            "series_alias": sorted(SERIES_FRED_CANONICAS),
            **cuota,
        }
    return {
        "configurado": True,
        "listo": bool(cuota["permitido"]),
        "proveedor": "fred_stlouisfed",
        "token_name": cred["token_name"],
        "fingerprint_sha256_12": cred["fingerprint_sha256_12"],
        "sin_tarjeta_obligatorio": True,
        "costo_mensual_usd": 0.0,
        "series_alias": sorted(SERIES_FRED_CANONICAS),
        **cuota,
    }


# --- Servidor MCP `stdio` JSON-RPC 2.0 de solo lectura para Perfil P1 (`or27-fred-macro`) ---

_MCP_TOOLS_FRED = [
    {
        "name": "fred_series_observations",
        "description": (
            "Consulta observaciones históricas y recientes de series macroeconómicas oficiales de la Reserva Federal "
            "de St. Louis (FRED: +800,000 series como FEDFUNDS, SOFR, CPIAUCSL, PCEPILFE, GDPC1, UNRATE, DGS10, DGS2, "
            "T10Y2Y, VIXCLS, M2SL, DEXMXUS o alias canónicos fedfunds, cpi, core_pce, gdp_real, ust10y, usd_mxn)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "series_id": {"type": "string", "description": "Código FRED (ej. FEDFUNDS, CPIAUCSL, DGS10, DEXMXUS) o alias."},
                "limite": {"type": "integer", "default": 24},
                "unidades": {
                    "type": "string",
                    "default": "lin",
                    "description": "lin (nivel), pch (% cambio), pc1 (% cambio anual YoY), chg, log.",
                },
                "frecuencia": {"type": "string", "default": "", "description": "Opcional: d, w, m, q, a."},
                "fecha_inicio": {"type": "string", "default": "", "description": "YYYY-MM-DD opcional."},
                "fecha_fin": {"type": "string", "default": "", "description": "YYYY-MM-DD opcional."},
            },
            "required": ["series_id"],
        },
    },
    {
        "name": "fred_search_series",
        "description": "Busca códigos oficiales de series macroeconómicas en FRED (Reserva Federal de St. Louis) ordenadas por popularidad.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "consulta": {"type": "string", "description": "Términos en inglés (ej. 'core inflation', 'mexico exchange rate', 'high yield spread')."},
                "limite": {"type": "integer", "default": 10},
            },
            "required": ["consulta"],
        },
    },
]


def manejar_mensaje_mcp_fred(
    mensaje: dict,
    *,
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., dict] | None = None,
) -> dict | None:
    """Procesa un mensaje JSON-RPC 2.0 MCP para `or27-fred-macro`."""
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
                "serverInfo": {"name": "or27-fred-macro", "version": "5.6.0"},
            },
        }
    if metodo == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if metodo == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": _MCP_TOOLS_FRED}}
    if metodo == "tools/call":
        nombre_tool = str(params.get("name") or "")
        args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        try:
            if nombre_tool == "fred_series_observations":
                res = obtener_serie_fred(
                    str(args.get("series_id") or ""),
                    limite=int(args.get("limite") or 24),
                    unidades=str(args.get("unidades") or "lin"),
                    frecuencia=str(args.get("frecuencia") or ""),
                    fecha_inicio=str(args.get("fecha_inicio") or ""),
                    fecha_fin=str(args.get("fecha_fin") or ""),
                    ruta_secreto=ruta_secreto,
                    http_transport=http_transport,
                )
            elif nombre_tool == "fred_search_series":
                res = buscar_series_fred(
                    str(args.get("consulta") or ""),
                    limite=int(args.get("limite") or 10),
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
                    "content": [{"type": "text", "text": f"Error FRED MCP: {_sanitizar_texto_fred(str(exc))}"}],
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
        resp = manejar_mensaje_mcp_fred(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    if "--mcp-stdio" in sys.argv:
        raise SystemExit(_servir_mcp_stdio())
    print(json.dumps(estado_fred(), indent=2, ensure_ascii=False))
