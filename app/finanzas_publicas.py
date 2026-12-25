"""Conectores financieros, macroeconómicos y cambiarios institucionales costo-$0 y cero-cuenta (Nivel A2).

Fuentes oficiales públicas sin llave API ni registro:
1. **U.S. SEC EDGAR XBRL API (`data.sec.gov` / `www.sec.gov`):** estados financieros auditados (`10-K`, `10-Q`, `20-F`)
   y presentaciones recientes (`8-K`, `10-K`, `10-Q`) bajo cabecera `User-Agent` institucional y limitador `<= 8 req/s`.
2. **World Bank Open Data API (`api.worldbank.org/v2`):** series macroeconómicas oficiales (PIB, inflación CPI,
   desempleo, deuda soberana, población) para cualquier país ISO-2/ISO-3.
3. **U.S. Treasury Fiscal Data API (`api.fiscaldata.treasury.gov`):** tasas promedio oficiales de valores del Tesoro
   de EE. UU. (Bills, Notes, Bonds, TIPS) y deuda pública al centavo.
4. **European Central Bank (ECB) Reference FX (`api.frankfurter.dev/v1`):** tipos de cambio oficiales diarios e
   históricos publicados por el Banco Central Europeo (`USD`, `MXN`, `EUR`, `GBP`, `JPY`, `BRL`, etc.).

Invariantes Zero-Trust:
- Lista blanca estricta anti-SSRF exclusiva a los 5 dominios HTTPS institucionales anteriores.
- Bloqueo automático ante PII o secretos detectados por `G0` / DLP L1 en parámetros de consulta.
- Todas las salidas destinadas a agentes se envuelven en `<datos_no_confiables_or27 nonce="...">` (`ADR-011`).
- Incluye servidor MCP `stdio` (`python -X utf8 -B -m app.finanzas_publicas --mcp-stdio`) para `P1`.
"""
from __future__ import annotations

from collections import deque
from functools import lru_cache
import json
import os
import re
import sys
import threading
import time
from typing import Callable
import urllib.error
import urllib.parse
import urllib.request

from . import compuertas, seguridad_llm

HOSTS_FINANZAS_PERMITIDOS = frozenset(
    {
        "data.sec.gov",
        "www.sec.gov",
        "api.worldbank.org",
        "api.fiscaldata.treasury.gov",
        "api.frankfurter.dev",
    }
)
DEFAULT_SEC_USER_AGENT = "OR27-Enterprise-Research/4.6 (research-compliance@or27-cloud.org)"
TIMEOUT_FINANZAS_S = 10.0
SEC_MAX_RPS = 8

_TICKER_RE = re.compile(r"^[A-Z0-9][A-Z0-9.-]{0,11}$")
_PAIS_RE = re.compile(r"^[A-Z]{2,3}$")
_INDICADOR_WB_RE = re.compile(r"^[A-Z0-9][A-Z0-9._]{2,40}$")
_MONEDA_RE = re.compile(r"^[A-Z]{3}$")
_FECHA_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Mapa rápido en memoria de emisores principales para evitar roundtrip extra a company_tickers.json
_CIK_RAPIDO: dict[str, tuple[str, str]] = {
    "AAPL": ("0000320193", "Apple Inc."),
    "MSFT": ("0000789019", "MICROSOFT CORP"),
    "GOOGL": ("0001652044", "Alphabet Inc."),
    "GOOG": ("0001652044", "Alphabet Inc."),
    "AMZN": ("0001018724", "AMAZON COM INC"),
    "NVDA": ("0001045810", "NVIDIA CORP"),
    "META": ("0001326801", "Meta Platforms, Inc."),
    "TSLA": ("0001318605", "Tesla, Inc."),
    "BRK-B": ("0001067983", "BERKSHIRE HATHAWAY INC"),
    "BRK.B": ("0001067983", "BERKSHIRE HATHAWAY INC"),
    "AVGO": ("0001730168", "Broadcom Inc."),
    "LLY": ("0000059478", "ELI LILLY & Co"),
    "WMT": ("0000104169", "Walmart Inc."),
    "JPM": ("0000019617", "JPMORGAN CHASE & CO"),
    "V": ("0001403161", "VISA INC."),
    "MA": ("0001141391", "Mastercard Inc"),
    "XOM": ("0000034088", "EXXON MOBIL CORP"),
    "ORCL": ("0001341439", "ORACLE CORP"),
    "COST": ("0000909832", "COSTCO WHOLESALE CORP /NEW"),
    "NFLX": ("0001065280", "NETFLIX INC"),
    "AMD": ("0000002488", "ADVANCED MICRO DEVICES INC"),
    "CRM": ("0001108524", "Salesforce, Inc."),
    "BAC": ("0000070858", "BANK OF AMERICA CORP /DE/"),
    "KO": ("0000021344", "COCA COLA CO"),
    "IBM": ("0000051143", "INTERNATIONAL BUSINESS MACHINES CORP"),
    "INTC": ("0000050863", "INTEL CORP"),
    "UBER": ("0001543151", "Uber Technologies, Inc"),
    "PLTR": ("0001321655", "Palantir Technologies Inc."),
    "SNOW": ("0001640147", "Snowflake Inc."),
    "MELI": ("0001099590", "MERCADOLIBRE INC"),
    "NU": ("0001868275", "Nu Holdings Ltd."),
    "AMX": ("0001129137", "AMERICA MOVIL SAB DE CV"),
}

CONCEPTOS_XBRL_CANONICOS: dict[str, tuple[str, ...]] = {
    "ingresos": (
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "SalesRevenueNet",
        "RevenuesNetOfInterestExpense",
        "Revenue",
    ),
    "utilidad_neta": (
        "NetIncomeLoss",
        "ProfitLoss",
        "NetIncomeLossAvailableToCommonStockholdersBasic",
    ),
    "activos_totales": ("Assets",),
    "pasivos_totales": ("Liabilities",),
    "capital_contable": (
        "StockholdersEquity",
        "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
        "Equity",
    ),
    "flujo_operativo": (
        "NetCashProvidedByUsedInOperatingActivities",
        "CashFlowsFromUsedInOperatingActivities",
    ),
    "efectivo_equivalentes": (
        "CashAndCashEquivalentsAtCarryingValue",
        "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
    ),
    "eps_diluido": ("EarningsPerShareDiluted",),
}

INDICADORES_BANCO_MUNDIAL_ALIAS: dict[str, tuple[str, str]] = {
    "gdp_usd": ("NY.GDP.MKTP.CD", "PIB nominal (USD actuales)"),
    "gdp_growth_pct": ("NY.GDP.MKTP.KD.ZG", "Crecimiento anual del PIB real (%)"),
    "inflation_cpi_pct": ("FP.CPI.TOTL.ZG", "Inflación anual al consumidor CPI (%)"),
    "unemployment_pct": ("SL.UEM.TOTL.ZS", "Tasa de desempleo total (% fuerza laboral)"),
    "debt_pct_gdp": ("GC.DOD.TOTL.GD.ZS", "Deuda del gobierno central (% del PIB)"),
    "population": ("SP.POP.TOTL", "Población total"),
    "gdp_per_capita_usd": ("NY.GDP.PCAP.CD", "PIB per cápita (USD actuales)"),
}


class ErrorFinanzasPublicas(RuntimeError):
    pass


class ErrorSeguridadFinanzasPublicas(PermissionError):
    pass


class _LimitadorVentanaDeslizante:
    """Garantiza cumplimiento estricto del tope de tasa de SEC EDGAR (`<= 8 req/s`)."""

    def __init__(self, max_por_segundo: int = SEC_MAX_RPS):
        self._max = max(1, int(max_por_segundo))
        self._lock = threading.Lock()
        self._marcas: deque[float] = deque()

    def esperar_turno(self) -> None:
        while True:
            espera = 0.0
            with self._lock:
                ahora = time.monotonic()
                while self._marcas and (ahora - self._marcas[0]) >= 1.0:
                    self._marcas.popleft()
                if len(self._marcas) < self._max:
                    self._marcas.append(ahora)
                    return
                espera = max(0.02, 1.0 - (ahora - self._marcas[0]))
            time.sleep(min(espera, 0.25))


_LIMITADOR_SEC = _LimitadorVentanaDeslizante(SEC_MAX_RPS)


def obtener_sec_user_agent() -> str:
    """Devuelve un `User-Agent` conforme a la política Fair Access de `sec.gov`."""
    ua = (os.getenv("OR27_SEC_USER_AGENT") or DEFAULT_SEC_USER_AGENT).strip()
    if len(ua) < 12 or "@" not in ua or ua.lower().startswith("mozilla/5.0"):
        raise ErrorSeguridadFinanzasPublicas(
            "SEC EDGAR exige un User-Agent institucional con contacto (ej. 'NombreApp/1.0 (contacto@dominio.org)')."
        )
    return ua


def validar_url_finanzas_segura(url: str) -> str:
    """Garantiza anti-SSRF estricto hacia los 5 hosts HTTPS institucionales permitidos."""
    texto = (url or "").strip()
    parsed = urllib.parse.urlsplit(texto)
    if parsed.scheme != "https" or parsed.hostname not in HOSTS_FINANZAS_PERMITIDOS or parsed.port not in (None, 443):
        raise ErrorSeguridadFinanzasPublicas(f"URL bloqueada fuera de la lista blanca financiera: {url!r}")
    if parsed.username or parsed.password or parsed.fragment or ".." in parsed.path:
        raise ErrorSeguridadFinanzasPublicas(f"Parámetros o ruta no permitidos en URL financiera: {url!r}")
    return texto


def _verificar_sin_pii_en_parametro(valor: str) -> None:
    muestra = (valor or "").strip()
    if not muestra:
        return
    if compuertas.evaluar_g0(muestra)["contiene_sensibles"] or seguridad_llm.redactar_pii_y_secretos_l1(muestra)["total_redacciones"] > 0:
        raise ErrorSeguridadFinanzasPublicas("Consulta bloqueada por G0/DLP L1: contiene PII o credenciales.")


def _http_get_json_real(url: str, *, es_sec: bool = False, timeout_s: float = TIMEOUT_FINANZAS_S) -> dict | list:
    url_segura = validar_url_finanzas_segura(url)
    cabeceras = {"Accept": "application/json"}
    if es_sec:
        cabeceras["User-Agent"] = obtener_sec_user_agent()
        _LIMITADOR_SEC.esperar_turno()
    else:
        cabeceras["User-Agent"] = "OR27-Enterprise-Research/4.6"
    req = urllib.request.Request(url_segura, headers=cabeceras, method="GET")
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        raw = resp.read(20 * 1024 * 1024)
    return json.loads(raw.decode("utf-8"))


@lru_cache(maxsize=1)
def _indice_sec_remoto() -> dict[str, tuple[str, str]]:
    datos = _http_get_json_real("https://www.sec.gov/files/company_tickers.json", es_sec=True)
    mapa: dict[str, tuple[str, str]] = {}
    if isinstance(datos, dict):
        for entry in datos.values():
            if isinstance(entry, dict) and entry.get("ticker") and entry.get("cik_str") is not None:
                tk = str(entry["ticker"]).strip().upper()
                cik10 = f"{int(entry['cik_str']):010d}"
                titulo = str(entry.get("title") or tk).strip()
                mapa[tk] = (cik10, titulo)
    return mapa


def resolver_cik_sec(
    ticker_o_cik: str,
    *,
    http_transport: Callable[[str], dict | list] | None = None,
) -> dict:
    """Normaliza un ticker (`AAPL`, `MSFT`, `NVDA`) o CIK (`320193`, `CIK0000320193`) a CIK de 10 dígitos."""
    _verificar_sin_pii_en_parametro(ticker_o_cik)
    crudo = (ticker_o_cik or "").strip().upper()
    if not crudo:
        raise ValueError("Especifica un ticker bursátil o CIK válido.")
    sin_prefijo = crudo[3:].strip() if crudo.startswith("CIK") else crudo
    if sin_prefijo.isdigit() and 1 <= len(sin_prefijo) <= 10:
        cik10 = f"{int(sin_prefijo):010d}"
        return {"cik": cik10, "ticker": "", "entidad": f"CIK{cik10}"}

    if not _TICKER_RE.fullmatch(crudo):
        raise ValueError(f"Formato de ticker o CIK inválido: {ticker_o_cik!r}")
    if crudo in _CIK_RAPIDO:
        cik10, nombre = _CIK_RAPIDO[crudo]
        return {"cik": cik10, "ticker": crudo, "entidad": nombre}

    url_tickers = "https://www.sec.gov/files/company_tickers.json"
    if http_transport is not None:
        raw_map = http_transport(validar_url_finanzas_segura(url_tickers))
        if isinstance(raw_map, dict):
            for entry in raw_map.values():
                if isinstance(entry, dict) and str(entry.get("ticker") or "").strip().upper() == crudo:
                    return {
                        "cik": f"{int(entry['cik_str']):010d}",
                        "ticker": crudo,
                        "entidad": str(entry.get("title") or crudo),
                    }
    else:
        remoto = _indice_sec_remoto()
        for candidato in (crudo, crudo.replace(".", "-")):
            if candidato in remoto:
                cik10, nombre = remoto[candidato]
                return {"cik": cik10, "ticker": candidato, "entidad": nombre}

    raise KeyError(f"No se encontró el emisor {ticker_o_cik!r} en el padrón oficial de SEC EDGAR.")


def _extraer_serie_concepto_xbrl(facts_obj: dict, tags_candidatos: tuple[str, ...], formularios: set[str], periodos: int) -> dict | None:
    taxonomias = facts_obj.get("facts") if isinstance(facts_obj.get("facts"), dict) else {}
    for tax_name in ("us-gaap", "ifrs-full", "dei"):
        tax = taxonomias.get(tax_name)
        if not isinstance(tax, dict):
            continue
        for tag in tags_candidatos:
            nodo = tax.get(tag)
            if not isinstance(nodo, dict):
                continue
            units = nodo.get("units")
            if not isinstance(units, dict) or not units:
                continue
            # Priorizar USD o USD/shares
            unidad_elegida = next((u for u in ("USD", "USD/shares", "shares") if u in units), next(iter(units)))
            registros = units.get(unidad_elegida)
            if not isinstance(registros, list):
                continue

            por_periodo: dict[tuple[str, str, str], dict] = {}
            for reg in registros:
                if not isinstance(reg, dict):
                    continue
                form = str(reg.get("form") or "").upper()
                if form not in formularios:
                    continue
                end = str(reg.get("end") or "")
                fp = str(reg.get("fp") or "")
                val = reg.get("val")
                if not end or not isinstance(val, (int, float)):
                    continue
                # Para reportes anuales 10-K/20-F con start/end, descartar sub-trimestres incrustados (<300 días) si hay start
                start = str(reg.get("start") or "")
                if form in ("10-K", "20-F", "40-F") and start and len(start) == 10 and len(end) == 10:
                    try:
                        anio_s, mes_s = int(start[:4]), int(start[5:7])
                        anio_e, mes_e = int(end[:4]), int(end[5:7])
                        meses_aprox = (anio_e - anio_s) * 12 + (mes_e - mes_s)
                        if meses_aprox < 10:
                            continue
                    except ValueError:
                        pass
                clave = (end, form, fp)
                previo = por_periodo.get(clave)
                if previo is None or str(reg.get("filed") or "") >= str(previo.get("filed") or ""):
                    por_periodo[clave] = {
                        "fin_periodo": end,
                        "inicio_periodo": start,
                        "formulario": form,
                        "periodo_fiscal": fp,
                        "ejercicio": reg.get("fy"),
                        "valor": val,
                        "unidad": unidad_elegida,
                        "fecha_presentacion": str(reg.get("filed") or ""),
                        "accn": str(reg.get("accn") or ""),
                    }
            if por_periodo:
                ordenados = sorted(por_periodo.values(), key=lambda x: (x["fin_periodo"], x["fecha_presentacion"]), reverse=True)
                return {
                    "taxonomia": tax_name,
                    "tag_xbrl": tag,
                    "unidad": unidad_elegida,
                    "valores": ordenados[: max(1, min(40, int(periodos)))],
                }
    return None


def obtener_estados_financieros_sec(
    ticker_o_cik: str,
    *,
    formularios: tuple[str, ...] = ("10-K", "10-Q", "20-F"),
    periodos: int = 8,
    http_transport: Callable[[str], dict | list] | None = None,
) -> dict:
    """Extrae métricas fundamentales XBRL auditadas desde `data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json`."""
    from . import perfiles_mcp

    ident = resolver_cik_sec(ticker_o_cik, http_transport=http_transport)
    cik = ident["cik"]
    url = validar_url_finanzas_segura(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json")
    try:
        datos = http_transport(url) if http_transport is not None else _http_get_json_real(url, es_sec=True)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise ErrorFinanzasPublicas(f"Error consultando SEC EDGAR XBRL para CIK{cik}: {exc}") from exc

    if not isinstance(datos, dict):
        raise ErrorFinanzasPublicas("Respuesta XBRL de SEC EDGAR con formato inesperado.")

    forms_set = {str(f).strip().upper() for f in (formularios or ("10-K", "10-Q", "20-F")) if str(f).strip()}
    metricas: dict[str, dict] = {}
    for concepto, candidatos in CONCEPTOS_XBRL_CANONICOS.items():
        serie = _extraer_serie_concepto_xbrl(datos, candidatos, forms_set, periodos)
        if serie is not None:
            metricas[concepto] = serie

    entidad = str(datos.get("entityName") or ident["entidad"])
    resumen = {
        "proveedor": "sec_edgar_xbrl",
        "costo_usd": 0.0,
        "cik": cik,
        "ticker": ident["ticker"],
        "entidad": entidad,
        "fuente_url": url,
        "formularios_incluidos": sorted(forms_set),
        "metricas": metricas,
    }
    blindado = perfiles_mcp.blindar_respuesta_conector_externo(
        json.dumps(resumen, ensure_ascii=False), conector="sec_edgar_xbrl"
    )
    resumen["nonce"] = blindado["nonce"]
    resumen["sobre_seguro"] = blindado["sobre_seguro"]
    return resumen


def obtener_reportes_recientes_sec(
    ticker_o_cik: str,
    *,
    formularios: tuple[str, ...] = ("10-K", "10-Q", "8-K", "20-F"),
    limite: int = 10,
    http_transport: Callable[[str], dict | list] | None = None,
) -> dict:
    """Lista las presentaciones regulatorias recientes (`submissions/CIK{cik}.json`) con URLs oficiales."""
    from . import perfiles_mcp

    ident = resolver_cik_sec(ticker_o_cik, http_transport=http_transport)
    cik = ident["cik"]
    url = validar_url_finanzas_segura(f"https://data.sec.gov/submissions/CIK{cik}.json")
    try:
        datos = http_transport(url) if http_transport is not None else _http_get_json_real(url, es_sec=True)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise ErrorFinanzasPublicas(f"Error consultando entregas SEC EDGAR para CIK{cik}: {exc}") from exc

    if not isinstance(datos, dict):
        raise ErrorFinanzasPublicas("Respuesta de submissions SEC EDGAR inválida.")

    recent = ((datos.get("filings") or {}).get("recent")) if isinstance(datos.get("filings"), dict) else {}
    if not isinstance(recent, dict):
        recent = {}
    forms = recent.get("form") or []
    fechas = recent.get("filingDate") or []
    rep_dates = recent.get("reportDate") or []
    accns = recent.get("accessionNumber") or []
    docs = recent.get("primaryDocument") or []

    permitidos = {str(f).strip().upper() for f in formularios if str(f).strip()}
    tope = max(1, min(50, int(limite)))
    cik_int = int(cik)
    reportes: list[dict] = []
    for idx, f_raw in enumerate(forms):
        f_up = str(f_raw or "").upper()
        if permitidos and f_up not in permitidos:
            continue
        accn = str(accns[idx] if idx < len(accns) else "")
        doc = str(docs[idx] if idx < len(docs) else "")
        accn_clean = accn.replace("-", "")
        doc_url = (
            f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{accn_clean}/{doc}"
            if accn_clean and doc
            else ""
        )
        reportes.append(
            {
                "formulario": f_up,
                "fecha_presentacion": str(fechas[idx] if idx < len(fechas) else ""),
                "fecha_periodo": str(rep_dates[idx] if idx < len(rep_dates) else ""),
                "accession_number": accn,
                "documento_primario": doc,
                "url_archivo_sec": doc_url,
            }
        )
        if len(reportes) >= tope:
            break

    resumen = {
        "proveedor": "sec_edgar_submissions",
        "costo_usd": 0.0,
        "cik": cik,
        "ticker": ident["ticker"] or ",".join(datos.get("tickers") or ()),
        "entidad": str(datos.get("name") or ident["entidad"]),
        "sic": str(datos.get("sic") or ""),
        "sic_descripcion": str(datos.get("sicDescription") or ""),
        "reportes": reportes,
    }
    blindado = perfiles_mcp.blindar_respuesta_conector_externo(
        json.dumps(resumen, ensure_ascii=False), conector="sec_edgar_submissions"
    )
    resumen["nonce"] = blindado["nonce"]
    resumen["sobre_seguro"] = blindado["sobre_seguro"]
    return resumen


def obtener_indicador_banco_mundial(
    pais: str = "MEX",
    indicador: str = "gdp_usd",
    *,
    anios: int = 10,
    http_transport: Callable[[str], dict | list] | None = None,
) -> dict:
    """Consulta series macroeconómicas anuales del Banco Mundial (`api.worldbank.org/v2`, $0 sin cuenta)."""
    from . import perfiles_mcp

    _verificar_sin_pii_en_parametro(f"{pais} {indicador}")
    iso = (pais or "").strip().upper()
    if not _PAIS_RE.fullmatch(iso):
        raise ValueError(f"Código de país ISO-2/ISO-3 inválido: {pais!r}")

    clave_alias = (indicador or "").strip().lower()
    if clave_alias in INDICADORES_BANCO_MUNDIAL_ALIAS:
        cod_wb, desc_alias = INDICADORES_BANCO_MUNDIAL_ALIAS[clave_alias]
    else:
        cod_wb = (indicador or "").strip().upper()
        desc_alias = cod_wb
    if not _INDICADOR_WB_RE.fullmatch(cod_wb):
        raise ValueError(f"Código de indicador del Banco Mundial inválido: {indicador!r}")

    tope = max(1, min(60, int(anios)))
    url = validar_url_finanzas_segura(
        f"https://api.worldbank.org/v2/country/{iso}/indicator/{cod_wb}?format=json&per_page={tope}"
    )
    try:
        datos = http_transport(url) if http_transport is not None else _http_get_json_real(url, es_sec=False)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise ErrorFinanzasPublicas(f"Error consultando World Bank Open Data: {exc}") from exc

    filas = datos[1] if isinstance(datos, list) and len(datos) >= 2 and isinstance(datos[1], list) else []
    serie: list[dict] = []
    nombre_pais = iso
    nombre_ind = desc_alias
    for item in filas:
        if not isinstance(item, dict):
            continue
        if isinstance(item.get("country"), dict) and item["country"].get("value"):
            nombre_pais = str(item["country"]["value"])
        if isinstance(item.get("indicator"), dict) and item["indicator"].get("value"):
            nombre_ind = str(item["indicator"]["value"])
        if item.get("value") is not None:
            serie.append({"anio": str(item.get("date") or ""), "valor": item["value"]})

    resumen = {
        "proveedor": "world_bank_open_data",
        "costo_usd": 0.0,
        "pais_iso": iso,
        "pais": nombre_pais,
        "indicador_codigo": cod_wb,
        "indicador": nombre_ind,
        "serie": serie,
    }
    blindado = perfiles_mcp.blindar_respuesta_conector_externo(
        json.dumps(resumen, ensure_ascii=False), conector="world_bank_open_data"
    )
    resumen["nonce"] = blindado["nonce"]
    resumen["sobre_seguro"] = blindado["sobre_seguro"]
    return resumen


def obtener_tasas_tesoro_eeuu(
    *,
    limite: int = 12,
    http_transport: Callable[[str], dict | list] | None = None,
) -> dict:
    """Consulta tasas promedio oficiales de valores del Tesoro de EE. UU. (`api.fiscaldata.treasury.gov`, $0 sin cuenta)."""
    from . import perfiles_mcp

    tope = max(1, min(100, int(limite)))
    url = validar_url_finanzas_segura(
        "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/"
        f"v2/accounting/od/avg_interest_rates?sort=-record_date&page[size]={tope}"
    )
    try:
        datos = http_transport(url) if http_transport is not None else _http_get_json_real(url, es_sec=False)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise ErrorFinanzasPublicas(f"Error consultando U.S. Treasury Fiscal Data: {exc}") from exc

    registros_raw = datos.get("data") if isinstance(datos, dict) and isinstance(datos.get("data"), list) else []
    tasas: list[dict] = []
    for r in registros_raw:
        if not isinstance(r, dict):
            continue
        tasa_str = str(r.get("avg_interest_rate_amt") or "").strip()
        try:
            tasa_val: float | str = float(tasa_str)
        except ValueError:
            tasa_val = tasa_str
        tasas.append(
            {
                "fecha": str(r.get("record_date") or ""),
                "instrumento": str(r.get("security_desc") or ""),
                "tipo": str(r.get("security_type_desc") or ""),
                "tasa_promedio_pct": tasa_val,
            }
        )

    resumen = {
        "proveedor": "us_treasury_fiscal_data",
        "costo_usd": 0.0,
        "total_registros": len(tasas),
        "tasas": tasas,
    }
    blindado = perfiles_mcp.blindar_respuesta_conector_externo(
        json.dumps(resumen, ensure_ascii=False), conector="us_treasury_fiscal_data"
    )
    resumen["nonce"] = blindado["nonce"]
    resumen["sobre_seguro"] = blindado["sobre_seguro"]
    return resumen


def obtener_tipo_cambio_bce(
    base: str = "USD",
    simbolos: tuple[str, ...] | list[str] = ("MXN", "EUR", "GBP", "JPY", "BRL"),
    *,
    fecha: str = "",
    http_transport: Callable[[str], dict | list] | None = None,
) -> dict:
    """Consulta tipos de cambio oficiales del Banco Central Europeo vía `api.frankfurter.dev/v1` ($0 sin cuenta)."""
    from . import perfiles_mcp

    mon_base = (base or "USD").strip().upper()
    if not _MONEDA_RE.fullmatch(mon_base):
        raise ValueError(f"Moneda base ISO-4217 inválida: {base!r}")

    lista_sim = []
    for s in simbolos or ():
        m = str(s or "").strip().upper()
        if not _MONEDA_RE.fullmatch(m):
            raise ValueError(f"Moneda destino ISO-4217 inválida: {s!r}")
        if m != mon_base and m not in lista_sim:
            lista_sim.append(m)

    tramo = "latest"
    if fecha:
        f_limpia = fecha.strip()
        if not _FECHA_ISO_RE.fullmatch(f_limpia):
            raise ValueError("La fecha de tipo de cambio debe tener formato YYYY-MM-DD.")
        tramo = f_limpia

    qs = f"?base={mon_base}" + (f"&symbols={','.join(lista_sim)}" if lista_sim else "")
    url = validar_url_finanzas_segura(f"https://api.frankfurter.dev/v1/{tramo}{qs}")
    try:
        datos = http_transport(url) if http_transport is not None else _http_get_json_real(url, es_sec=False)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise ErrorFinanzasPublicas(f"Error consultando tipos de cambio BCE: {exc}") from exc

    if not isinstance(datos, dict):
        raise ErrorFinanzasPublicas("Respuesta de tipos de cambio BCE inválida.")

    resumen = {
        "proveedor": "ecb_frankfurter_fx",
        "costo_usd": 0.0,
        "base": str(datos.get("base") or mon_base),
        "fecha": str(datos.get("date") or tramo),
        "tasas": datos.get("rates") if isinstance(datos.get("rates"), dict) else {},
    }
    blindado = perfiles_mcp.blindar_respuesta_conector_externo(
        json.dumps(resumen, ensure_ascii=False), conector="ecb_frankfurter_fx"
    )
    resumen["nonce"] = blindado["nonce"]
    resumen["sobre_seguro"] = blindado["sobre_seguro"]
    return resumen


def estado_proveedores_cero_cuenta() -> dict:
    """Resumen operativo de todos los conectores Fase 1 ($0.00/mes y cero registro de cuenta)."""
    return {
        "fase": "fase_1_cero_costo_cero_cuenta",
        "desembolso_mensual_usd": 0.0,
        "requiere_registro_usuario": False,
        "proveedores": [
            {
                "id": "google_osv_dev",
                "nombre": "Google OSV.dev SCA Vulnerability API",
                "endpoint": "https://api.osv.dev/v1/querybatch",
                "integracion_or27": "Compuerta G2-Sec + MCP stdio (P1/P3) + POST /api/seguridad/sca",
                "ecosistemas": ["PyPI", "npm", "Go", "crates.io"],
                "activo": True,
            },
            {
                "id": "sec_edgar_xbrl",
                "nombre": "U.S. SEC EDGAR Official XBRL & Submissions API",
                "endpoint": "https://data.sec.gov/api/xbrl/companyfacts/",
                "integracion_or27": "Perfil P1 (MCP stdio) + GET /api/finanzas/sec/{ticker_o_cik}",
                "limite_tasa": f"<= {SEC_MAX_RPS} req/s con User-Agent institucional",
                "activo": True,
            },
            {
                "id": "world_bank_open_data",
                "nombre": "World Bank Open Data Indicators v2",
                "endpoint": "https://api.worldbank.org/v2/",
                "integracion_or27": "Perfil P1 (MCP stdio) + GET /api/finanzas/macro",
                "indicadores_alias": list(INDICADORES_BANCO_MUNDIAL_ALIAS),
                "activo": True,
            },
            {
                "id": "us_treasury_fiscal_data",
                "nombre": "U.S. Treasury Fiscal Data Official API",
                "endpoint": "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/",
                "integracion_or27": "Perfil P1 (MCP stdio) + GET /api/finanzas/tesoro",
                "activo": True,
            },
            {
                "id": "ecb_frankfurter_fx",
                "nombre": "European Central Bank (ECB) Reference FX API",
                "endpoint": "https://api.frankfurter.dev/v1/",
                "integracion_or27": "Perfil P1 (MCP stdio) + GET /api/finanzas/fx",
                "activo": True,
            },
        ],
    }


# --- Servidor MCP `stdio` JSON-RPC 2.0 de solo lectura para los 7 CLIs en P1 ---

_MCP_TOOLS_FINANZAS = [
    {
        "name": "sec_company_facts",
        "description": "Extrae estados financieros auditados XBRL (10-K, 10-Q, 20-F: ingresos, utilidad neta, activos, pasivos, flujo operativo, EPS) desde U.S. SEC EDGAR ($0, oficial).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ticker_o_cik": {"type": "string", "description": "Ticker bursátil (ej. AAPL, MSFT, NVDA) o CIK."},
                "periodos": {"type": "integer", "default": 8},
            },
            "required": ["ticker_o_cik"],
        },
    },
    {
        "name": "sec_recent_filings",
        "description": "Lista reportes regulatorios recientes (10-K, 10-Q, 8-K, 20-F) en U.S. SEC EDGAR con fechas y enlaces oficiales.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ticker_o_cik": {"type": "string"},
                "limite": {"type": "integer", "default": 10},
            },
            "required": ["ticker_o_cik"],
        },
    },
    {
        "name": "worldbank_macro_indicator",
        "description": "Consulta indicadores macroeconómicos oficiales del Banco Mundial (gdp_usd, gdp_growth_pct, inflation_cpi_pct, unemployment_pct, debt_pct_gdp, population o código WB).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pais": {"type": "string", "default": "MEX"},
                "indicador": {"type": "string", "default": "gdp_usd"},
                "anios": {"type": "integer", "default": 10},
            },
        },
    },
    {
        "name": "us_treasury_interest_rates",
        "description": "Obtiene las tasas promedio oficiales de valores del Tesoro de EE. UU. (Bills, Notes, Bonds, TIPS) desde Fiscal Data.",
        "inputSchema": {
            "type": "object",
            "properties": {"limite": {"type": "integer", "default": 12}},
        },
    },
    {
        "name": "ecb_fx_rates",
        "description": "Obtiene tipos de cambio oficiales diarios o históricos del Banco Central Europeo (USD, MXN, EUR, GBP, JPY, BRL...).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base": {"type": "string", "default": "USD"},
                "simbolos": {"type": "array", "items": {"type": "string"}},
                "fecha": {"type": "string", "description": "YYYY-MM-DD opcional (vacío = más reciente)."},
            },
        },
    },
]


def manejar_mensaje_mcp_finanzas(
    mensaje: dict,
    *,
    http_transport: Callable[[str], dict | list] | None = None,
) -> dict | None:
    """Procesa un mensaje JSON-RPC 2.0 MCP para `or27-public-finance`."""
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
                "serverInfo": {"name": "or27-public-finance", "version": "4.6.0"},
            },
        }
    if metodo == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if metodo == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": _MCP_TOOLS_FINANZAS}}
    if metodo == "tools/call":
        nombre_tool = str(params.get("name") or "")
        args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        try:
            if nombre_tool == "sec_company_facts":
                res = obtener_estados_financieros_sec(
                    str(args.get("ticker_o_cik") or ""),
                    periodos=int(args.get("periodos") or 8),
                    http_transport=http_transport,
                )
            elif nombre_tool == "sec_recent_filings":
                res = obtener_reportes_recientes_sec(
                    str(args.get("ticker_o_cik") or ""),
                    limite=int(args.get("limite") or 10),
                    http_transport=http_transport,
                )
            elif nombre_tool == "worldbank_macro_indicator":
                res = obtener_indicador_banco_mundial(
                    str(args.get("pais") or "MEX"),
                    str(args.get("indicador") or "gdp_usd"),
                    anios=int(args.get("anios") or 10),
                    http_transport=http_transport,
                )
            elif nombre_tool == "us_treasury_interest_rates":
                res = obtener_tasas_tesoro_eeuu(
                    limite=int(args.get("limite") or 12),
                    http_transport=http_transport,
                )
            elif nombre_tool == "ecb_fx_rates":
                sims = args.get("simbolos") if isinstance(args.get("simbolos"), list) else ("MXN", "EUR", "GBP", "JPY", "BRL")
                res = obtener_tipo_cambio_bce(
                    str(args.get("base") or "USD"),
                    [str(x) for x in sims],
                    fecha=str(args.get("fecha") or ""),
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
                "result": {"content": [{"type": "text", "text": res["sobre_seguro"]}], "isError": False},
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {"content": [{"type": "text", "text": f"Error conector financiero: {exc}"}], "isError": True},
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
        resp = manejar_mensaje_mcp_finanzas(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    if "--mcp-stdio" in sys.argv:
        raise SystemExit(servir_mcp_stdio())
