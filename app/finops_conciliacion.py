"""Conciliación FinOps (especificación FOCUS 1.1) entre cost_ledger en tiempo real y BigQuery Cloud Billing Export."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from . import estado as db, finops
from .almacen import es_postgres
from .seguridad_gcp import ErrorSeguridadGCP, PROYECTO_AUTORIZADO, REGION_AUTORIZADA, cargar_config_gcp, credenciales_gcp

DATASET_FINOPS_DEFECTO = "or27_finops"
VISTA_FOCUS_DEFECTO = "v_focus_1_1"


def _max_bytes_facturables_consulta() -> str:
    return str(int(finops.valor_catalogo("conciliacion_focus", "max_bytes_facturables_consulta")))


def _fecha_utc_iso(ts: float) -> str:
    return datetime.fromtimestamp(float(ts), tz=timezone.utc).strftime("%Y-%m-%d")


def _servicio_desde_fila_ledger(provider: str, model: str) -> str:
    prov = (provider or "").strip().casefold()
    mod = (model or "").strip().casefold()
    if prov == "cloud-run" or "cloud-run" in mod:
        return "Cloud Run"
    if prov in ("vertex", "gcp"):
        return "Vertex AI"
    if prov == "agy":
        return "Google AI Ultra 20x (Shadow API)"
    return f"CLI Externo ({prov or 'otro'})"


def agregar_ledger_por_dia_y_servicio(*, dias: int = 30, ahora_ts: float | None = None) -> dict:
    """Resume cost_ledger agrupado por fecha UTC y servicio para cruzarlo contra BigQuery FOCUS."""
    finops.asegurar_tabla_finops()
    ventana_dias = max(1, min(365, int(dias)))
    fin_ts = time.time() if ahora_ts is None else float(ahora_ts)
    inicio_dt = datetime.fromtimestamp(fin_ts, tz=timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    ) - timedelta(days=ventana_dias - 1)
    desde_ts = inicio_dt.timestamp()

    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            filas = conn.execute(
                """SELECT provider, model, input_tokens, output_tokens, cache_read_tokens,
                          cache_write_tokens, reasoning_tokens, api_equivalente_usd,
                          gcp_bruto_usd, desembolso_neto_usd, ahorro_ultra_usd, created
                   FROM orquestador.cost_ledger
                   WHERE created >= %s AND created <= %s
                   ORDER BY created ASC""",
                (desde_ts, fin_ts + 60),
            ).fetchall()
            registros = [dict(r) for r in filas]
    else:
        with db.conexion() as conn:
            filas = conn.execute(
                """SELECT provider, model, input_tokens, output_tokens, cache_read_tokens,
                          cache_write_tokens, reasoning_tokens, api_equivalente_usd,
                          gcp_bruto_usd, desembolso_neto_usd, ahorro_ultra_usd, created
                   FROM cost_ledger
                   WHERE created >= ? AND created <= ?
                   ORDER BY created ASC""",
                (desde_ts, fin_ts + 60),
            ).fetchall()
            registros = [dict(r) for r in filas]

    por_dia: dict[str, dict] = defaultdict(
        lambda: {
            "operaciones": 0,
            "tokens": 0,
            "api_equivalente_usd": 0.0,
            "gcp_bruto_usd": 0.0,
            "desembolso_neto_usd": 0.0,
            "ahorro_ultra_usd": 0.0,
        }
    )
    por_servicio: dict[str, dict] = defaultdict(
        lambda: {
            "operaciones": 0,
            "tokens": 0,
            "api_equivalente_usd": 0.0,
            "gcp_bruto_usd": 0.0,
            "desembolso_neto_usd": 0.0,
        }
    )

    for reg in registros:
        dia = _fecha_utc_iso(float(reg["created"]))
        servicio = _servicio_desde_fila_ledger(reg["provider"], reg["model"])
        toks = (
            int(reg["input_tokens"] or 0)
            + int(reg["output_tokens"] or 0)
            + int(reg["cache_read_tokens"] or 0)
            + int(reg["cache_write_tokens"] or 0)
            + int(reg["reasoning_tokens"] or 0)
        )
        for destino in (por_dia[dia], por_servicio[servicio]):
            destino["operaciones"] += 1
            destino["tokens"] += toks
            destino["api_equivalente_usd"] = round(destino["api_equivalente_usd"] + float(reg["api_equivalente_usd"] or 0.0), 8)
            destino["gcp_bruto_usd"] = round(destino["gcp_bruto_usd"] + float(reg["gcp_bruto_usd"] or 0.0), 8)
            destino["desembolso_neto_usd"] = round(destino["desembolso_neto_usd"] + float(reg["desembolso_neto_usd"] or 0.0), 8)
        por_dia[dia]["ahorro_ultra_usd"] = round(por_dia[dia]["ahorro_ultra_usd"] + float(reg["ahorro_ultra_usd"] or 0.0), 8)

    return {
        "desde_iso": inicio_dt.strftime("%Y-%m-%dT00:00:00Z"),
        "hasta_iso": (datetime.fromtimestamp(fin_ts, tz=timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%dT00:00:00Z"),
        "operaciones": len(registros),
        "por_dia": dict(sorted(por_dia.items())),
        "por_servicio": dict(sorted(por_servicio.items())),
        "totales": {
            "api_equivalente_usd": round(sum(v["api_equivalente_usd"] for v in por_dia.values()), 8),
            "gcp_bruto_usd": round(sum(v["gcp_bruto_usd"] for v in por_dia.values()), 8),
            "desembolso_neto_usd": round(sum(v["desembolso_neto_usd"] for v in por_dia.values()), 8),
            "ahorro_ultra_usd": round(sum(v["ahorro_ultra_usd"] for v in por_dia.values()), 8),
        },
    }


def construir_sql_conciliacion_focus(project_id: str, dataset_id: str, objeto_origen: str, *, es_tabla_export_nativa: bool = False) -> str:
    """Construye consulta SQL BigQuery parametrizada con filtro obligatorio de partición temporal."""
    for ident in (project_id, dataset_id, objeto_origen):
        if not re.fullmatch(r"[A-Za-z0-9_-]{2,120}", ident):
            raise ValueError(f"Identificador BigQuery inválido: {ident!r}")
    fqtn = f"`{project_id}.{dataset_id}.{objeto_origen}`"
    if es_tabla_export_nativa:
        return (
            "SELECT "
            "FORMAT_TIMESTAMP('%Y-%m-%d', usage_start_time, 'UTC') AS fecha_utc, "
            "COALESCE(service.description, 'GCP') AS service_name, "
            "COALESCE(currency, 'USD') AS currency, "
            "ROUND(SUM(cost), 8) AS billed_cost, "
            "ROUND(SUM(COALESCE((SELECT SUM(c.amount) FROM UNNEST(credits) AS c), 0.0)), 8) AS credit_amount, "
            "ROUND(SUM(cost + COALESCE((SELECT SUM(c.amount) FROM UNNEST(credits) AS c), 0.0)), 8) AS effective_cost "
            f"FROM {fqtn} "
            "WHERE usage_start_time >= TIMESTAMP(@desde_iso) "
            "AND usage_start_time < TIMESTAMP(@hasta_iso) "
            "GROUP BY fecha_utc, service_name, currency "
            "ORDER BY fecha_utc ASC, service_name ASC"
        )
    return (
        "SELECT "
        "FORMAT_TIMESTAMP('%Y-%m-%d', ChargePeriodStart, 'UTC') AS fecha_utc, "
        "ServiceName AS service_name, "
        "BillingCurrency AS currency, "
        "ROUND(SUM(BilledCost), 8) AS billed_cost, "
        "ROUND(SUM(CreditAmount), 8) AS credit_amount, "
        "ROUND(SUM(EffectiveCost), 8) AS effective_cost "
        f"FROM {fqtn} "
        "WHERE ChargePeriodStart >= TIMESTAMP(@desde_iso) "
        "AND ChargePeriodStart < TIMESTAMP(@hasta_iso) "
        "GROUP BY fecha_utc, service_name, currency "
        "ORDER BY fecha_utc ASC, service_name ASC"
    )


def _peticion_bq_json(url: str, token: str, *, metodo: str = "GET", payload: dict | None = None) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=metodo,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        texto = resp.read().decode("utf-8")
        return json.loads(texto) if texto else {}


def consultar_bigquery_focus_en_vivo(*, desde_iso: str, hasta_iso: str, dataset_id: str = DATASET_FINOPS_DEFECTO) -> dict:
    """Ejecuta la consulta FOCUS sobre BigQuery REST v2 con tope maximumBytesBilled=50 MiB."""
    from google.auth.transport.requests import Request

    cfg = cargar_config_gcp()
    creds = credenciales_gcp(scopes=("https://www.googleapis.com/auth/bigquery.readonly", "https://www.googleapis.com/auth/cloud-platform"))
    creds.refresh(Request())
    token = creds.token
    if not token:
        raise ErrorSeguridadGCP("No se obtuvo token OAuth para BigQuery.")

    base_url = f"https://bigquery.googleapis.com/bigquery/v2/projects/{urllib.parse.quote(cfg.project_id)}"
    tablas_resp = _peticion_bq_json(f"{base_url}/datasets/{urllib.parse.quote(dataset_id)}/tables?maxResults=50", token)
    tablas = [t.get("tableReference", {}).get("tableId", "") for t in (tablas_resp.get("tables") or [])]

    tabla_export = next((t for t in sorted(tablas) if t.startswith("gcp_billing_export_")), "")
    if tabla_export:
        objeto = tabla_export
        es_nativa = True
    elif VISTA_FOCUS_DEFECTO in tablas:
        objeto = VISTA_FOCUS_DEFECTO
        es_nativa = False
    else:
        return {
            "disponible": False,
            "dataset": dataset_id,
            "tabla_origen": "",
            "tabla_export_detectada": False,
            "filas": [],
            "bytes_procesados": 0,
            "motivo": f"El dataset {dataset_id} existe pero aún no tiene la vista {VISTA_FOCUS_DEFECTO} ni tablas gcp_billing_export_*.",
        }

    sql = construir_sql_conciliacion_focus(cfg.project_id, dataset_id, objeto, es_tabla_export_nativa=es_nativa)
    cuerpo = {
        "query": sql,
        "useLegacySql": False,
        "location": REGION_AUTORIZADA,
        "maximumBytesBilled": _max_bytes_facturables_consulta(),
        "parameterMode": "NAMED",
        "queryParameters": [
            {"name": "desde_iso", "parameterType": {"type": "STRING"}, "parameterValue": {"value": desde_iso}},
            {"name": "hasta_iso", "parameterType": {"type": "STRING"}, "parameterValue": {"value": hasta_iso}},
        ],
    }
    res_q = _peticion_bq_json(f"{base_url}/queries", token, metodo="POST", payload=cuerpo)
    campos = [f["name"] for f in (res_q.get("schema", {}).get("fields") or [])]
    filas_limpias = []
    for row in res_q.get("rows") or []:
        celdas = [c.get("v") for c in (row.get("f") or [])]
        item = dict(zip(campos, celdas))
        filas_limpias.append(
            {
                "fecha_utc": str(item.get("fecha_utc") or ""),
                "service_name": str(item.get("service_name") or "GCP"),
                "currency": str(item.get("currency") or "USD"),
                "billed_cost": float(item.get("billed_cost") or 0.0),
                "credit_amount": float(item.get("credit_amount") or 0.0),
                "effective_cost": float(item.get("effective_cost") or 0.0),
            }
        )
    return {
        "disponible": True,
        "dataset": dataset_id,
        "tabla_origen": objeto,
        "tabla_export_detectada": bool(tabla_export),
        "sql_parametrizado": sql,
        "bytes_procesados": int(res_q.get("totalBytesProcessed") or 0),
        "filas": filas_limpias,
    }


def conciliar_costos(
    *,
    dias: int = 30,
    dataset_id: str | None = None,
    bq_fetcher=None,
    ahora_ts: float | None = None,
) -> dict:
    """Concilia el libro mayor en tiempo real de OR27 (cost_ledger) contra BigQuery FOCUS 1.1."""
    ds = (dataset_id or os.getenv("OR27_BQ_FINOPS_DATASET") or DATASET_FINOPS_DEFECTO).strip()
    ledger = agregar_ledger_por_dia_y_servicio(dias=dias, ahora_ts=ahora_ts)

    fetcher = bq_fetcher or consultar_bigquery_focus_en_vivo
    error_bq = ""
    try:
        bq = fetcher(desde_iso=ledger["desde_iso"], hasta_iso=ledger["hasta_iso"], dataset_id=ds)
    except (ErrorSeguridadGCP, urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        error_bq = str(exc)[:300]
        bq = {
            "disponible": False,
            "dataset": ds,
            "tabla_origen": "",
            "tabla_export_detectada": False,
            "filas": [],
            "bytes_procesados": 0,
        }

    filas_bq_raw = bq.get("filas") or []
    cat_finops = finops.cargar_catalogo_precios()
    fx_meta = cat_finops.get("tipo_cambio_referencial") if isinstance(cat_finops.get("tipo_cambio_referencial"), dict) else {}
    tc_raw = fx_meta.get("mxn_por_usd") if fx_meta.get("mxn_por_usd") is not None else cat_finops.get("tipo_cambio_referencial_mxn")
    try:
        tc_mxn = float(tc_raw)
    except (TypeError, ValueError) as exc:
        raise finops.ErrorCatalogoFinOps("tipo_cambio_referencial.mxn_por_usd ausente o inválido en catálogo FinOps.") from exc
    if not (tc_mxn > 0.0):
        raise finops.ErrorCatalogoFinOps("tipo_cambio_referencial.mxn_por_usd debe ser estrictamente positivo.")
    tolerancia_drift_pct = float(finops.valor_catalogo("conciliacion_focus", "tolerancia_desviacion_pct", catalogo=cat_finops))
    filas_bq = []
    monedas_detectadas: set[str] = set()
    for f in filas_bq_raw:
        mon = str(f.get("currency") or "USD").strip().upper() or "USD"
        monedas_detectadas.add(mon)
        factor = (1.0 / tc_mxn) if mon == "MXN" else 1.0
        filas_bq.append(
            {
                **f,
                "currency_original": mon,
                "currency": "USD",
                "fx_factor_to_usd": round(factor, 8),
                "billed_cost": round(float(f.get("billed_cost") or 0.0) * factor, 8),
                "credit_amount": round(float(f.get("credit_amount") or 0.0) * factor, 8),
                "effective_cost": round(float(f.get("effective_cost") or 0.0) * factor, 8),
            }
        )
    facturado_bruto = round(sum(float(f["billed_cost"]) for f in filas_bq), 8)
    creditos_bq = round(sum(float(f["credit_amount"]) for f in filas_bq), 8)
    efectivo_neto = round(sum(float(f["effective_cost"]) for f in filas_bq), 8)

    estimado_gcp = ledger["totales"]["gcp_bruto_usd"]
    desviacion_usd = round(facturado_bruto - estimado_gcp, 8)
    base_drift = max(facturado_bruto, estimado_gcp)
    drift_pct = round((abs(desviacion_usd) / base_drift) * 100.0, 2) if base_drift > 0.0 and filas_bq else 0.0

    if not bq.get("disponible"):
        estado = "modo_offline_local"
        nota = (
            "Conciliación ejecutada sobre cost_ledger local/Cloud SQL; BigQuery no estuvo accesible en esta sesión"
            + (f" ({error_bq})." if error_bq else ".")
        )
    elif not filas_bq:
        estado = "export_pendiente_sin_filas"
        nota = (
            f"Dataset BigQuery {PROYECTO_AUTORIZADO}.{ds} ({bq.get('tabla_origen')}) verificado en us-central1 con 0 filas en la ventana. "
            "Nota transparente: la vinculación inicial de Cloud Billing Export en la consola de facturación tarda hasta 24 h en escribir las primeras particiones."
        )
    elif drift_pct <= tolerancia_drift_pct:
        estado = "conciliado"
        nota = f"Conciliación FOCUS dentro de tolerancia (desviación {drift_pct}%)."
    else:
        estado = "desviacion_detectada"
        nota = (
            f"Desviación de {drift_pct}% entre cost_ledger en tiempo real y Cloud Billing Export "
            "(habitual cuando incluyen cargos fijos de instancia Cloud SQL db-f1-micro cubiertos por créditos)."
        )

    bq_por_dia: dict[str, dict] = defaultdict(lambda: {"billed_cost": 0.0, "credit_amount": 0.0, "effective_cost": 0.0})
    for f in filas_bq:
        d = bq_por_dia[f["fecha_utc"]]
        d["billed_cost"] = round(d["billed_cost"] + float(f["billed_cost"]), 8)
        d["credit_amount"] = round(d["credit_amount"] + float(f["credit_amount"]), 8)
        d["effective_cost"] = round(d["effective_cost"] + float(f["effective_cost"]), 8)

    dias_unidos = sorted(set(ledger["por_dia"]) | set(bq_por_dia))
    comparativa_diaria = [
        {
            "fecha_utc": d,
            "or27_api_equivalente_usd": ledger["por_dia"].get(d, {}).get("api_equivalente_usd", 0.0),
            "or27_gcp_bruto_usd": ledger["por_dia"].get(d, {}).get("gcp_bruto_usd", 0.0),
            "bq_billed_cost_usd": bq_por_dia.get(d, {}).get("billed_cost", 0.0),
            "bq_credit_amount_usd": bq_por_dia.get(d, {}).get("credit_amount", 0.0),
            "bq_effective_cost_usd": bq_por_dia.get(d, {}).get("effective_cost", 0.0),
        }
        for d in dias_unidos
    ]

    return {
        "estado_conciliacion": estado,
        "ventana_dias": max(1, min(365, int(dias))),
        "desde_iso": ledger["desde_iso"],
        "hasta_iso": ledger["hasta_iso"],
        "project_id": PROYECTO_AUTORIZADO,
        "region": REGION_AUTORIZADA,
        "dataset": ds,
        "tabla_bigquery": bq.get("tabla_origen") or "",
        "tabla_export_nativa_detectada": bool(bq.get("tabla_export_detectada")),
        "bytes_bigquery_procesados": int(bq.get("bytes_procesados") or 0),
        "or27_ledger": ledger["totales"],
        "or27_por_servicio": ledger["por_servicio"],
        "bigquery_focus": {
            "filas_agregadas": len(filas_bq),
            "monedas_origen": sorted(monedas_detectadas),
            "tipo_cambio_referencial_mxn": tc_mxn,
            "billed_cost_usd": facturado_bruto,
            "credit_amount_usd": creditos_bq,
            "effective_cost_usd": efectivo_neto,
        },
        "desviacion_gcp_bruto_usd": desviacion_usd,
        "drift_pct": drift_pct,
        "comparativa_diaria": comparativa_diaria,
        "nota_arquitectura": nota,
    }
