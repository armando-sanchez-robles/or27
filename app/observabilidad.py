"""Política de capacidades por tarea y trazabilidad OpenTelemetry GenAI exportable a Cloud Trace / BigQuery con panel de salud."""
from dataclasses import dataclass
import hashlib
import os
import secrets
import time
from urllib.parse import urlparse

from . import estado as db, eventos, gcp_ejecucion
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
    """Construye un payload OpenTelemetry GenAI (OTLP/JSON ResourceSpans) a partir de event_log y events."""
    t = db.obtener(task_id)
    evs_modelo = db.eventos_tarea(task_id)
    evs_bus = eventos.BUS.historial(task_id, desde_seq=0, limite=2000)
    trace_id = _trace_id_determinista(task_id)
    root_span_id = _span_id_determinista(f"root:{task_id}")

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
                {"key": "or27.task.id", "value": {"stringValue": task_id}},
                {"key": "or27.task.status", "value": {"stringValue": t.get("status", "")}},
                {"key": "or27.task.verdict", "value": {"stringValue": t.get("veredicto", "")}},
                {"key": "or27.db.backend", "value": {"stringValue": backend_activo()}},
            ],
        }
    ]

    for ev in evs_modelo:
        fin_s = float(ev.get("created") or time.time())
        dur_s = max(0.0, float(ev.get("duration") or 0.0))
        ini_s = max(0.0, fin_s - dur_s)
        cli_id, _, req_model = (ev.get("model") or "or27:unknown").partition(":")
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
                "attributes": [
                    {"key": "gen_ai.operation.name", "value": {"stringValue": "chat"}},
                    {"key": "gen_ai.system", "value": {"stringValue": cli_id}},
                    {"key": "gen_ai.request.model", "value": {"stringValue": req_model or ev.get("model", "")}},
                    {"key": "gen_ai.response.model", "value": {"stringValue": ev.get("modelo_real") or req_model}},
                    {"key": "or27.role", "value": {"stringValue": ev.get("categoria", "")}},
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

    return {
        "resourceSpans": [
            {
                "resource": {
                    "attributes": [
                        {"key": "service.name", "value": {"stringValue": "or27-orchestrator"}},
                        {"key": "service.version", "value": {"stringValue": "4.2.0"}},
                        {"key": "cloud.provider", "value": {"stringValue": "gcp"}},
                        {"key": "cloud.region", "value": {"stringValue": "us-central1"}},
                    ]
                },
                "scopeSpans": [
                    {
                        "scope": {"name": "or27.genai.otel", "version": "1.0.0"},
                        "spans": spans,
                    }
                ],
            }
        ]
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
    }
