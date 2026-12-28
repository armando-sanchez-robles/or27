"""Política de capacidades por tarea y trazabilidad OpenTelemetry GenAI exportable a Cloud Trace / BigQuery con panel de salud."""
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from urllib.parse import urlparse

from . import __version__ as VERSION_OR27, estado as db, eventos, finops, gcp_ejecucion, resiliencia
from .almacen import backend_activo, sqlite_gcs_sync
from .proveedores import RUTAS
from .seguridad_gcp import ErrorSeguridadGCP, PROYECTO_AUTORIZADO, cargar_config_gcp, credenciales_gcp


@dataclass(frozen=True)
class PoliticaCapacidadesTarea:
    egress_allowlist: tuple[str, ...] = ()
    max_disco_bytes: int = 150 * 1024 * 1024
    max_tiempo_s: int = 1800
    gpu_tier: str = "none"  # none | cloud_run_l4 | colab_ccu
    requiere_aprobacion_egress: bool = True

    @classmethod
    def para_solicitud(cls, privilegios, flujo: dict | None = None) -> "PoliticaCapacidadesTarea":
        cfg = (flujo or {}).get("politica_capacidades") or {}
        allow = tuple(
            d.strip().casefold()
            for d in (cfg.get("egress_allowlist") or (os.getenv("OR27_EGRESS_ALLOWLIST") or "").split(","))
            if d and d.strip()
        )
        gpu = cfg.get("gpu_tier") or ("colab_ccu" if getattr(privilegios, "gpu_permitida", False) else "none")
        return cls(
            egress_allowlist=allow,
            max_disco_bytes=int(cfg.get("max_disco_bytes") or 150 * 1024 * 1024),
            max_tiempo_s=int(cfg.get("max_tiempo_s") or getattr(privilegios, "max_segundos", 600)),
            gpu_tier=gpu,
            requiere_aprobacion_egress=bool(cfg.get("requiere_aprobacion_egress", True)),
        )

    def validar_url_egress(self, url: str, gates_resueltos: dict | None = None) -> tuple[bool, str]:
        host = (urlparse(url).hostname or "").casefold()
        if not host:
            return False, "URL sin host válido."
        if any(host == dom or host.endswith("." + dom) for dom in self.egress_allowlist):
            return True, "Host permitido en allowlist."
        aprobado = (gates_resueltos or {}).get("egress_red", {}).get("decision") == "aprobar"
        if aprobado:
            return True, "Egress autorizado por gate humano."
        return False, f"Egress bloqueado hacia {host!r}: fuera de allowlist y sin aprobación de gate."


def _trace_id_determinista(task_id: str) -> str:
    return hashlib.sha256(f"or27-trace:{task_id}".encode("utf-8")).hexdigest()[:32]


def _span_id_determinista(clave: str) -> str:
    return hashlib.sha256(clave.encode("utf-8")).hexdigest()[:16]


def exportar_otlp_json(task_id: str) -> dict:
    """Construye un payload OpenTelemetry GenAI (OTLP/JSON ResourceSpans + ResourceMetrics) con tokens y costos FOCUS."""
    t = db.obtener(task_id)
    evs_modelo = db.eventos_tarea(task_id)
    evs_bus = eventos.BUS.historial(task_id, desde_seq=0, limite=2000)
    ledger = finops.listar_costos_tarea(task_id)
    resumen_costo = finops.resumen_costo_tarea(task_id)
    ledger_por_evento = {int(f["event_id"]): f for f in ledger if f.get("event_id") is not None}

    trace_id = _trace_id_determinista(task_id)
    root_span_id = _span_id_determinista(f"root:{task_id}")
    tenant_id = str((t.get("flujo") or {}).get("tenant_id") or "personal")

    t_ini_ns = int(float(t.get("created") or time.time()) * 1_000_000_000)
    t_fin_ns = int(float(t.get("updated") or time.time()) * 1_000_000_000)
    if t_fin_ns < t_ini_ns:
        t_fin_ns = t_ini_ns

    spans = [
        {
            "traceId": trace_id,
            "spanId": root_span_id,
            "name": f"or27.task.{t.get('flujo', {}).get('modo', 'texto')}",
            "kind": "SPAN_KIND_INTERNAL",
            "startTimeUnixNano": str(t_ini_ns),
            "endTimeUnixNano": str(t_fin_ns),
            "status": {"code": "STATUS_CODE_OK" if t.get("status") == "completada" else "STATUS_CODE_UNSET"},
            "attributes": [
                {"key": "gen_ai.operation.name", "value": {"stringValue": "invoke_workflow"}},
                {"key": "or27.task.id", "value": {"stringValue": task_id}},
                {"key": "or27.tenant.id", "value": {"stringValue": tenant_id}},
                {"key": "or27.task.status", "value": {"stringValue": t.get("status", "")}},
                {"key": "or27.task.verdict", "value": {"stringValue": t.get("veredicto", "")}},
                {"key": "or27.db.backend", "value": {"stringValue": backend_activo()}},
                {"key": "gen_ai.usage.input_tokens", "value": {"intValue": str(resumen_costo["input_tokens"])}},
                {"key": "gen_ai.usage.output_tokens", "value": {"intValue": str(resumen_costo["output_tokens"])}},
                {"key": "or27.finops.api_equivalent_usd", "value": {"doubleValue": resumen_costo["api_equivalente_usd"]}},
                {"key": "or27.finops.gcp_billed_usd", "value": {"doubleValue": resumen_costo["gcp_bruto_usd"]}},
                {"key": "or27.finops.effective_net_usd", "value": {"doubleValue": resumen_costo["desembolso_neto_usd"]}},
            ],
        }
    ]

    puntos_tokens = []
    puntos_duracion = []

    for ev in evs_modelo:
        fin_s = float(ev.get("created") or time.time())
        dur_s = max(0.0, float(ev.get("duration") or 0.0))
        ini_s = max(0.0, fin_s - dur_s)
        cli_id, _, req_model = (ev.get("model") or "or27:unknown").partition(":")
        ev_id = int(ev.get("id") or 0)
        fila_costo = ledger_por_evento.get(ev_id, {})
        modelo_req = req_model or ev.get("model", "")
        rol_agente = ev.get("categoria", "") or fila_costo.get("agent_role", "orquestador")

        atributos_span = [
            {"key": "gen_ai.operation.name", "value": {"stringValue": "chat"}},
            {"key": "gen_ai.provider.name", "value": {"stringValue": cli_id}},
            {"key": "gen_ai.system", "value": {"stringValue": cli_id}},
            {"key": "gen_ai.agent.name", "value": {"stringValue": rol_agente}},
            {"key": "gen_ai.request.model", "value": {"stringValue": modelo_req}},
            {"key": "gen_ai.response.model", "value": {"stringValue": ev.get("modelo_real") or modelo_req}},
            {"key": "or27.role", "value": {"stringValue": rol_agente}},
            {"key": "or27.tenant.id", "value": {"stringValue": str(fila_costo.get("tenant_id") or tenant_id)}},
        ]
        if fila_costo:
            in_t = int(fila_costo.get("input_tokens") or 0)
            out_t = int(fila_costo.get("output_tokens") or 0)
            cr_t = int(fila_costo.get("cache_read_tokens") or 0)
            cw_t = int(fila_costo.get("cache_write_tokens") or 0)
            rs_t = int(fila_costo.get("reasoning_tokens") or 0)
            atributos_span.extend(
                [
                    {"key": "gen_ai.usage.input_tokens", "value": {"intValue": str(in_t)}},
                    {"key": "gen_ai.usage.output_tokens", "value": {"intValue": str(out_t)}},
                    {"key": "gen_ai.usage.cache_read.input_tokens", "value": {"intValue": str(cr_t)}},
                    {"key": "gen_ai.usage.cache_creation.input_tokens", "value": {"intValue": str(cw_t)}},
                    {"key": "gen_ai.usage.reasoning.output_tokens", "value": {"intValue": str(rs_t)}},
                    {"key": "or27.finops.token_source", "value": {"stringValue": str(fila_costo.get("token_source") or "estimated")}},
                    {"key": "or27.finops.pricing_version", "value": {"stringValue": str(fila_costo.get("pricing_version") or "")}},
                    {"key": "or27.finops.api_equivalent_usd", "value": {"doubleValue": float(fila_costo.get("api_equivalente_usd") or 0.0)}},
                    {"key": "or27.finops.gcp_billed_usd", "value": {"doubleValue": float(fila_costo.get("gcp_bruto_usd") or 0.0)}},
                    {"key": "or27.finops.effective_net_usd", "value": {"doubleValue": float(fila_costo.get("desembolso_neto_usd") or 0.0)}},
                ]
            )
            for tipo_tok, conteo in (("input", in_t), ("output", out_t)):
                puntos_tokens.append(
                    {
                        "timeUnixNano": str(int(fin_s * 1_000_000_000)),
                        "count": "1",
                        "sum": float(conteo),
                        "attributes": [
                            {"key": "gen_ai.token.type", "value": {"stringValue": tipo_tok}},
                            {"key": "gen_ai.provider.name", "value": {"stringValue": cli_id}},
                            {"key": "gen_ai.request.model", "value": {"stringValue": modelo_req}},
                        ],
                    }
                )
        puntos_duracion.append(
            {
                "timeUnixNano": str(int(fin_s * 1_000_000_000)),
                "count": "1",
                "sum": round(dur_s, 4),
                "attributes": [
                    {"key": "gen_ai.operation.name", "value": {"stringValue": "chat"}},
                    {"key": "gen_ai.provider.name", "value": {"stringValue": cli_id}},
                    {"key": "gen_ai.request.model", "value": {"stringValue": modelo_req}},
                ],
            }
        )

        spans.append(
            {
                "traceId": trace_id,
                "spanId": _span_id_determinista(f"model:{task_id}:{ev.get('id')}"),
                "parentSpanId": root_span_id,
                "name": f"gen_ai.chat {ev.get('stage', '')}",
                "kind": "SPAN_KIND_CLIENT",
                "startTimeUnixNano": str(int(ini_s * 1_000_000_000)),
                "endTimeUnixNano": str(int(fin_s * 1_000_000_000)),
                "status": {"code": "STATUS_CODE_ERROR" if ev.get("status") == "error" else "STATUS_CODE_OK"},
                "attributes": atributos_span,
            }
        )

    # Spans directos de cost_ledger sin fila en events (multimodal Vertex AI o cómputo Cloud Run)
    for fila_libre in (f for f in ledger if f.get("event_id") is None):
        ts_ns = int(float(fila_libre.get("created") or time.time()) * 1_000_000_000)
        op_name = "execute_tool" if fila_libre.get("agent_role") == "sandbox" else "chat"
        spans.append(
            {
                "traceId": trace_id,
                "spanId": _span_id_determinista(f"ledger:{task_id}:{fila_libre['id']}"),
                "parentSpanId": root_span_id,
                "name": f"gen_ai.{op_name} {fila_libre.get('model', '')}",
                "kind": "SPAN_KIND_CLIENT",
                "startTimeUnixNano": str(ts_ns),
                "endTimeUnixNano": str(ts_ns + 1_000_000),
                "status": {"code": "STATUS_CODE_OK"},
                "attributes": [
                    {"key": "gen_ai.operation.name", "value": {"stringValue": op_name}},
                    {"key": "gen_ai.provider.name", "value": {"stringValue": str(fila_libre.get("provider", ""))}},
                    {"key": "gen_ai.agent.name", "value": {"stringValue": str(fila_libre.get("agent_role", ""))}},
                    {"key": "gen_ai.request.model", "value": {"stringValue": str(fila_libre.get("model", ""))}},
                    {"key": "gen_ai.usage.input_tokens", "value": {"intValue": str(int(fila_libre.get("input_tokens") or 0))}},
                    {"key": "gen_ai.usage.output_tokens", "value": {"intValue": str(int(fila_libre.get("output_tokens") or 0))}},
                    {"key": "or27.finops.api_equivalent_usd", "value": {"doubleValue": float(fila_libre.get("api_equivalente_usd") or 0.0)}},
                    {"key": "or27.finops.gcp_billed_usd", "value": {"doubleValue": float(fila_libre.get("gcp_bruto_usd") or 0.0)}},
                ],
            }
        )

    for b in evs_bus:
        if b["event_type"] in ("SANDBOX_STATE", "DIAGNOSTIC_SIGNAL", "GATE_REQUESTED", "GATE_RESOLVED"):
            ts_ns = int(float(b.get("created") or time.time()) * 1_000_000_000)
            spans.append(
                {
                    "traceId": trace_id,
                    "spanId": _span_id_determinista(f"bus:{task_id}:{b['seq']}"),
                    "parentSpanId": root_span_id,
                    "name": f"or27.event.{b['event_type'].lower()}",
                    "kind": "SPAN_KIND_INTERNAL",
                    "startTimeUnixNano": str(ts_ns),
                    "endTimeUnixNano": str(ts_ns + 1_000_000),
                    "attributes": [
                        {"key": "or27.event.seq", "value": {"intValue": str(b["seq"])}},
                        {"key": "or27.event.actor", "value": {"stringValue": b.get("actor", "")}},
                    ],
                }
            )

    recurso_otel = {
        "attributes": [
            {"key": "service.name", "value": {"stringValue": "or27-orchestrator"}},
            {"key": "service.version", "value": {"stringValue": VERSION_OR27}},
            {"key": "cloud.provider", "value": {"stringValue": "gcp"}},
            {"key": "cloud.region", "value": {"stringValue": "us-central1"}},
        ]
    }
    return {
        "resourceSpans": [
            {
                "resource": recurso_otel,
                "scopeSpans": [
                    {
                        "scope": {"name": "or27.genai.otel", "version": "1.1.0"},
                        "spans": spans,
                    }
                ],
            }
        ],
        "resourceMetrics": [
            {
                "resource": recurso_otel,
                "scopeMetrics": [
                    {
                        "scope": {"name": "or27.genai.otel", "version": "1.1.0"},
                        "metrics": [
                            {
                                "name": "gen_ai.client.token.usage",
                                "unit": "{token}",
                                "histogram": {"dataPoints": puntos_tokens},
                            },
                            {
                                "name": "gen_ai.client.operation.duration",
                                "unit": "s",
                                "histogram": {"dataPoints": puntos_duracion},
                            },
                        ],
                    }
                ],
            }
        ],
    }


def _percentil(valores: list[float], p: float) -> float:
    if not valores:
        return 0.0
    ordenados = sorted(valores)
    idx = min(len(ordenados) - 1, max(0, int(round((len(ordenados) - 1) * p))))
    return round(ordenados[idx], 3)


def evaluar_slos_y_error_budget(
    *,
    tareas_muestra: list[dict] | None = None,
    duraciones_s: list[float] | None = None,
    objetivo_disponibilidad: float = 0.99,
    objetivo_latencia_p95_s: float = 90.0,
) -> dict:
    """Calcula SLIs, SLOs formales, Error Budget restante (%) y Burn Rate (alerta rápida si >= 10x -> <72h)."""
    tareas = tareas_muestra if tareas_muestra is not None else db.listar_tareas(limit=200, offset=0)
    durs = duraciones_s if duraciones_s is not None else [
        float(m["duracion"]) for m in db.metricas().values() if m.get("duracion") is not None
    ]

    terminales = [
        t for t in tareas if t.get("status") in ("completada", "incierta", "rechazada", "error", "bloqueada")
    ]
    n_term = len(terminales)
    errores_internos = sum(1 for t in terminales if t.get("status") == "error")
    completadas = [t for t in terminales if t.get("status") == "completada"]
    completadas_aprobadas = sum(1 for t in completadas if (t.get("veredicto") or "APROBADO") == "APROBADO")

    sli_disp = 1.0 if n_term == 0 else round(1.0 - (errores_internos / n_term), 5)
    tasa_fallo = 1.0 - sli_disp
    margen_error = max(0.0001, 1.0 - float(objetivo_disponibilidad))
    burn_rate = round(tasa_fallo / margen_error, 3)
    budget_restante_pct = round(max(0.0, min(100.0, (1.0 - (tasa_fallo / margen_error)) * 100.0)), 2)

    p95_s = _percentil(durs, 0.95)
    sli_g2 = 1.0 if not completadas else round(completadas_aprobadas / len(completadas), 5)

    slo_1_ok = sli_disp >= float(objetivo_disponibilidad)
    slo_2_ok = p95_s <= float(objetivo_latencia_p95_s)
    slo_3_ok = sli_g2 >= 1.0

    return {
        "cumple_todos": slo_1_ok and slo_2_ok and slo_3_ok,
        "disponibilidad_pct": round(sli_disp * 100.0, 2),
        "error_budget_restante_pct": budget_restante_pct,
        "burn_rate": burn_rate,
        "burn_rate_1h": burn_rate,
        "ventana_eventos": n_term,
        "alerta_burn_rate_rapido": burn_rate >= 10.0,
        "objetivos": {
            "slo_1_disponibilidad_operativa": {
                "target": objetivo_disponibilidad,
                "sli": sli_disp,
                "cumple": slo_1_ok,
            },
            "slo_2_latencia_p95_s": {
                "target_max_s": objetivo_latencia_p95_s,
                "sli_s": p95_s,
                "cumple": slo_2_ok,
            },
            "slo_3_integridad_verificacion_g2": {
                "target": 1.0,
                "sli": sli_g2,
                "cumple": slo_3_ok,
            },
        },
    }


def _ns_a_rfc3339(ns_str: str) -> str:
    ns = int(ns_str or 0)
    dt = datetime.fromtimestamp(ns / 1_000_000_000, tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def exportar_a_cloud_trace_y_monitoring(
    task_id: str,
    *,
    trace_transport=None,
    monitoring_transport=None,
) -> dict:
    """Exporta spans jerárquicos a Google Cloud Trace v2 y métricas GenAI a Cloud Monitoring v3 (Always Free $0/mes)."""
    otlp = exportar_otlp_json(task_id)
    res_costo = finops.resumen_costo_tarea(task_id)
    try:
        project_id = cargar_config_gcp().project_id if (trace_transport is None and monitoring_transport is None) else PROYECTO_AUTORIZADO
    except ErrorSeguridadGCP:
        project_id = PROYECTO_AUTORIZADO

    spans_otlp = otlp["resourceSpans"][0]["scopeSpans"][0]["spans"]
    spans_gcp = []
    for sp in spans_otlp:
        attr_map = {}
        for a in sp.get("attributes") or []:
            val_obj = a.get("value") or {}
            txt = str(
                val_obj.get("stringValue")
                if "stringValue" in val_obj
                else val_obj.get("intValue")
                if "intValue" in val_obj
                else val_obj.get("doubleValue", "")
            )
            attr_map[a["key"]] = {"stringValue": {"value": txt[:256]}}
        nodo = {
            "name": f"projects/{project_id}/traces/{sp['traceId']}/spans/{sp['spanId']}",
            "spanId": sp["spanId"],
            "displayName": {"value": sp["name"][:128]},
            "startTime": _ns_a_rfc3339(sp["startTimeUnixNano"]),
            "endTime": _ns_a_rfc3339(sp["endTimeUnixNano"]),
            "attributes": {"attributeMap": attr_map},
        }
        if sp.get("parentSpanId"):
            nodo["parentSpanId"] = sp["parentSpanId"]
        spans_gcp.append(nodo)

    ahora_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload_trace = {"spans": spans_gcp}
    payload_mon = {
        "timeSeries": [
            {
                "metric": {
                    "type": "custom.googleapis.com/or27/genai/tokens_total",
                    "labels": {"task_id": task_id[:64]},
                },
                "resource": {"type": "global", "labels": {"project_id": project_id}},
                "points": [{"interval": {"endTime": ahora_iso}, "value": {"int64Value": str(res_costo["total_tokens"])}}],
            },
            {
                "metric": {
                    "type": "custom.googleapis.com/or27/genai/api_equivalent_usd",
                    "labels": {"task_id": task_id[:64]},
                },
                "resource": {"type": "global", "labels": {"project_id": project_id}},
                "points": [{"interval": {"endTime": ahora_iso}, "value": {"doubleValue": float(res_costo["api_equivalente_usd"])}}],
            },
        ]
    }

    trace_ok = False
    mon_ok = False
    errores: list[str] = []
    try:
        if trace_transport is not None:
            trace_transport(payload_trace)
            trace_ok = True
        else:
            from google.auth.transport.requests import Request

            creds = credenciales_gcp(scopes=("https://www.googleapis.com/auth/trace.append", "https://www.googleapis.com/auth/cloud-platform"))
            creds.refresh(Request())
            req_t = urllib.request.Request(
                f"https://cloudtrace.googleapis.com/v2/projects/{urllib.parse.quote(project_id)}/traces:batchWrite",
                data=json.dumps(payload_trace).encode("utf-8"),
                method="POST",
                headers={"Authorization": f"Bearer {creds.token}", "Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req_t, timeout=12):
                trace_ok = True
    except (ErrorSeguridadGCP, urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        errores.append(f"cloud_trace:{str(exc)[:160]}")

    try:
        if monitoring_transport is not None:
            monitoring_transport(payload_mon)
            mon_ok = True
        else:
            from google.auth.transport.requests import Request

            creds_m = credenciales_gcp(scopes=("https://www.googleapis.com/auth/monitoring.write", "https://www.googleapis.com/auth/cloud-platform"))
            creds_m.refresh(Request())
            req_m = urllib.request.Request(
                f"https://monitoring.googleapis.com/v3/projects/{urllib.parse.quote(project_id)}/timeSeries",
                data=json.dumps(payload_mon).encode("utf-8"),
                method="POST",
                headers={"Authorization": f"Bearer {creds_m.token}", "Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req_m, timeout=12):
                mon_ok = True
    except (ErrorSeguridadGCP, urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        errores.append(f"cloud_monitoring:{str(exc)[:160]}")

    return {
        "task_id": task_id,
        "project_id": project_id,
        "spans_preparados": len(spans_gcp),
        "cloud_trace_enviado": trace_ok,
        "cloud_monitoring_enviado": mon_ok,
        "errores": errores,
    }


def panel_salud(limite_tareas: int = 200) -> dict:
    """Agrega tasas de éxito, abstención, latencias p50/p95, perfiles Ultra 20x y estado GCP."""
    tareas = db.listar_tareas(limit=limite_tareas, offset=0)
    total = len(tareas)
    por_estado: dict[str, int] = {}
    por_veredicto: dict[str, int] = {}
    for item in tareas:
        st = item.get("status") or "desconocido"
        vd = item.get("veredicto") or "SIN_VEREDICTO"
        por_estado[st] = por_estado.get(st, 0) + 1
        por_veredicto[vd] = por_veredicto.get(vd, 0) + 1

    metricas_modelos = db.metricas()
    duraciones = [float(m["duracion"]) for m in metricas_modelos.values() if m.get("duracion") is not None]
    total_llamadas = sum(int(m.get("intentos") or 0) for m in metricas_modelos.values())
    total_errores = sum(int(m.get("errores") or 0) for m in metricas_modelos.values())

    perfiles_activos = [r for r in RUTAS.values() if r.binario and r.prioridad]
    por_familia: dict[str, int] = {}
    for r in perfiles_activos:
        por_familia[r.familia] = por_familia.get(r.familia, 0) + 1

    completadas = por_estado.get("completada", 0)
    inciertas = por_estado.get("incierta", 0)
    rechazadas = por_estado.get("rechazada", 0)
    terminales = max(1, completadas + inciertas + rechazadas + por_estado.get("error", 0) + por_estado.get("bloqueada", 0))

    return {
        "servicio": "OR27 Cloud Autonomous Platform",
        "version": VERSION_OR27,
        "db_backend": backend_activo(),
        "gcp_runner": gcp_ejecucion.disponible(),
        "tareas": {
            "total_muestra": total,
            "por_estado": por_estado,
            "por_veredicto": por_veredicto,
            "tasa_aprobacion": round(completadas / terminales, 4) if total else 0.0,
            "tasa_abstencion_incierto": round(inciertas / terminales, 4) if total else 0.0,
        },
        "modelos": {
            "perfiles_activos": len(perfiles_activos),
            "familias_activas": por_familia,
            "llamadas_historicas": total_llamadas,
            "tasa_error_cli": round(total_errores / max(1, total_llamadas), 4),
            "latencia_p50_s": _percentil(duraciones, 0.50),
            "latencia_p95_s": _percentil(duraciones, 0.95),
        },
        "finops_gcp": {
            "proyecto": "or27-lab-2026",
            "presupuesto_creditos_mxn": int(finops.valor_catalogo("presupuestos_defecto", "presupuesto_creditos_gcp_mxn")),
            "proteccion_tarjeta_neta_mxn": int(finops.valor_catalogo("presupuestos_defecto", "proteccion_tarjeta_neta_mxn")),
        },
        "resiliencia": {
            "circuit_breakers": resiliencia.CIRCUITOS.estado_todos(),
            "rate_limiting": resiliencia.LIMITADOR_CUOTAS.resumen(),
        },
        "almacenamiento_sqlite": sqlite_gcs_sync.estado_sqlite_gcs_sync(db.ROOT, db.DB),
        "slos": evaluar_slos_y_error_budget(tareas_muestra=tareas, duraciones_s=duraciones),
    }
