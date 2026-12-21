"""Política de capacidades por tarea y trazabilidad OpenTelemetry GenAI exportable a Cloud Trace / BigQuery con panel de salud."""
from dataclasses import dataclass
import hashlib
import os
import secrets
import time
from urllib.parse import urlparse

from . import estado as db, eventos, finops, gcp_ejecucion, resiliencia
from .almacen import backend_activo
from .proveedores import RUTAS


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
            {"key": "service.version", "value": {"stringValue": "4.3.0"}},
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
        "version": "4.2.0",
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
            "presupuesto_creditos_mxn": 1800,
            "proteccion_tarjeta_neta_mxn": 20,
        },
        "resiliencia": {
            "circuit_breakers": resiliencia.CIRCUITOS.estado_todos(),
            "rate_limiting": resiliencia.LIMITADOR_CUOTAS.resumen(),
        },
    }
