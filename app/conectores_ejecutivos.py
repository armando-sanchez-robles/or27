"""Coordinador de Productividad Ejecutiva Conectada (`Perfil P2` *opt-in*) — Capacidad 7.4.1.

Gobierna los conectores personales `Gmail`, `Google Calendar`, `Google Drive` y `Claude Docs`:
1. Estrictamente *opt-in*: rechaza cualquier acceso si la tarea no habilitó explícitamente `perfil_mcp == "P2"`.
2. Defensa en lectura: aplica redacción PII/secretos L1 y escudo `<datos_no_confiables_or27 nonce="...">` sobre correos,
   eventos de calendario y documentos compartidos para neutralizar *prompt injection* indirecta.
3. Defensa en escritura: toda acción con efecto externo exige pausa HITL durable `esperando_aprobacion` aprobada por el humano.
"""
from . import cumplimiento, estado as db, perfiles_mcp, seguridad_llm

CONECTORES_P2_LECTURA = frozenset({"gmail_read", "calendar_read", "drive_read", "claude_docs_read"})
ACCIONES_P2_ESCRITURA_HITL = frozenset(
    {"gmail_send_or_draft", "calendar_create_or_update", "drive_write_or_share", "claude_docs_publish"}
)


class ErrorConectorEjecutivo(PermissionError):
    pass


def exigir_opt_in_p2(tarea: dict) -> None:
    perfil = str((tarea.get("flujo") or {}).get("perfil_mcp") or "P0").upper()
    if perfil != "P2":
        raise ErrorConectorEjecutivo(
            f"Conectores ejecutivos personales bloqueados: la tarea usa perfil {perfil!r} y requiere opt-in explícito 'P2'."
        )


def ingerir_contenido_conector_p2(tarea: dict, *, conector: str, contenido_crudo: str) -> dict:
    """Sanitiza entradas de Gmail/Calendar/Drive/Docs con redacción PII L1 y sobre anti-injection `nonce`."""
    exigir_opt_in_p2(tarea)
    if conector not in CONECTORES_P2_LECTURA:
        raise ErrorConectorEjecutivo(f"Conector de lectura P2 no reconocido: {conector!r}")
    red = seguridad_llm.redactar_pii_y_secretos_l1(contenido_crudo or "", redactar_emails=True)
    blindado = perfiles_mcp.blindar_respuesta_conector_externo(red["texto"], conector=conector)
    return {
        "conector": conector,
        "redacciones_pii_l1": red["total_redacciones"],
        "riesgo_inyeccion": blindado["riesgo_inyeccion"],
        "hallazgos_inyeccion": blindado["hallazgos_inyeccion"],
        "sobre_seguro": blindado["sobre_seguro"],
    }


def autorizar_escritura_ejecutiva_p2(
    task_id: str,
    *,
    accion: str,
    resumen_humano: str,
) -> dict:
    """Exige compuerta HITL durable aprobada antes de ejecutar cualquier escritura en Gmail/Calendar/Drive/Docs."""
    if accion not in ACCIONES_P2_ESCRITURA_HITL:
        raise ErrorConectorEjecutivo(f"Acción ejecutiva P2 desconocida o no permitida: {accion!r}")
    t = db.obtener(task_id)
    exigir_opt_in_p2(t)
    gate_id = f"p2-hitl-{accion}"
    resueltos = (t.get("flujo") or {}).get("gates_resueltos") or {}
    decision = (resueltos.get(gate_id) or {}).get("decision")
    if decision == "aprobar":
        return {"autorizado": True, "gate_id": gate_id, "status": "aprobado_por_humano"}
    if decision == "rechazar":
        raise ErrorConectorEjecutivo(f"Acción {accion!r} rechazada explícitamente por el usuario en gate {gate_id!r}.")

    pausa = cumplimiento.solicitar_aprobacion_humana_durable(
        task_id,
        gate_id,
        titulo=f"Confirmar acción ejecutiva P2 · {accion}",
        motivo=resumen_humano[:500],
        accion_alto_impacto=accion,
    )
    return {"autorizado": False, "gate_id": gate_id, "status": pausa["status"]}
