"""Cumplimiento y gobernanza Enterprise: verificación de cadena hash en event_log, residencia regional, HITL durable y ciclo de vida de modelos."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import time

from . import cola, estado as db, eventos, proveedores
from .almacen import es_postgres
from .seguridad_gcp import REGION_AUTORIZADA

HASH_GENESIS = "0" * 64
PROVEEDORES_RESIDENCIA_REGIONAL_US_CENTRAL1 = frozenset({"vertex", "gcp"})


def calcular_hash_evento_auditoria(
    *,
    task_id: str,
    turno: int,
    event_type: str,
    actor: str,
    payload_canonico: str,
    prev_hash: str,
) -> str:
    """Calcula SHA-256 encadenado (Merkle chain) antes del INSERT sin requerir permisos UPDATE sobre event_log."""
    material = f"{task_id}|{int(turno)}|{event_type}|{actor}|{prev_hash}|{payload_canonico}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def payload_canonico_json(payload: dict | str | None) -> str:
    if isinstance(payload, str):
        try:
            obj = json.loads(payload)
        except ValueError:
            obj = {"_raw": payload}
    elif isinstance(payload, dict):
        obj = payload
    else:
        obj = {}
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def verificar_integridad_event_log(task_id: str) -> dict:
    """Verifica matemáticamente que ningún evento de decisión de agentes fue alterado, borrado ni reordenado."""
    eventos.asegurar_tabla_sqlite()
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            filas = [
                dict(r)
                for r in conn.execute(
                    """SELECT seq, task_id, turno, event_type, actor, payload, prev_hash, entry_hash
                       FROM orquestador.event_log WHERE task_id = %s ORDER BY seq ASC""",
                    (task_id,),
                ).fetchall()
            ]
    else:
        with db.conexion() as conn:
            filas = [
                dict(r)
                for r in conn.execute(
                    """SELECT seq, task_id, turno, event_type, actor, payload, prev_hash, entry_hash
                       FROM event_log WHERE task_id = ? ORDER BY seq ASC""",
                    (task_id,),
                ).fetchall()
            ]

    prev_esperado = HASH_GENESIS
    eventos_encadenados = 0
    eventos_legado_sin_hash = 0
    corrupciones: list[dict] = []

    for f in filas:
        e_hash = str(f.get("entry_hash") or "")
        p_hash = str(f.get("prev_hash") or "")
        if not e_hash:
            # Eventos históricos previos a activar hash-chain se contabilizan honestamente sin falsificar hashes
            eventos_legado_sin_hash += 1
            continue
        eventos_encadenados += 1
        canon = payload_canonico_json(f.get("payload"))
        recalculado = calcular_hash_evento_auditoria(
            task_id=str(f["task_id"]),
            turno=int(f.get("turno") or 1),
            event_type=str(f["event_type"]),
            actor=str(f.get("actor") or ""),
            payload_canonico=canon,
            prev_hash=prev_esperado,
        )
        if p_hash != prev_esperado or e_hash != recalculado:
            corrupciones.append(
                {
                    "seq": int(f["seq"]),
                    "event_type": f["event_type"],
                    "prev_hash_esperado": prev_esperado,
                    "prev_hash_encontrado": p_hash,
                    "entry_hash_esperado": recalculado,
                    "entry_hash_encontrado": e_hash,
                }
            )
            break
        prev_esperado = e_hash

    return {
        "task_id": task_id,
        "integro": len(corrupciones) == 0,
        "total_eventos": len(filas),
        "eventos_encadenados_sha256": eventos_encadenados,
        "eventos_legado_sin_hash": eventos_legado_sin_hash,
        "tip_hash": prev_esperado if eventos_encadenados > 0 else "",
        "corrupciones": corrupciones,
    }


def ruta_cumple_residencia_regional(ruta, strict_region: str = "") -> bool:
    """Valida si un perfil de modelo cumple residencia estricta de datos en una región (ej. us-central1)."""
    reg = (strict_region or "").strip().casefold()
    if not reg:
        return True
    if reg != REGION_AUTORIZADA:
        return False
    # Solo rutas regionales GA en Vertex AI us-central1 o perfiles explícitamente marcados regionales cumplen residencia estricta;
    # CLIs externos o endpoints 'global' se bloquean cuando una tarea exige strict_region_residency='us-central1'.
    cli_low = str(getattr(ruta, "cli", "") or "").casefold()
    modelo_low = str(getattr(ruta, "modelo", "") or "").casefold()
    if "preview" in modelo_low or "global" in modelo_low:
        return False
    return cli_low in PROVEEDORES_RESIDENCIA_REGIONAL_US_CENTRAL1 or getattr(ruta, "region", "") == REGION_AUTORIZADA


def solicitar_aprobacion_humana_durable(
    task_id: str,
    gate_id: str,
    *,
    titulo: str,
    motivo: str,
    accion_alto_impacto: str = "operacion_sensible",
) -> dict:
    """Suspende durablemente una tarea en estado esperando_aprobacion liberando el worker (0 consumo en espera)."""
    t = db.obtener(task_id)
    turno_act = db.turno_actual(t)
    pendientes = t["flujo"].setdefault("gates_pendientes", {})
    pendientes[gate_id] = {
        "gate_id": gate_id,
        "titulo": titulo,
        "motivo": motivo,
        "accion": accion_alto_impacto,
        "requested_at": time.time(),
    }
    db.actualizar(
        t,
        status="esperando_aprobacion",
        stage=f"Esperando aprobación humana · {titulo}",
    )
    ev = eventos.BUS.emitir(
        task_id,
        "GATE_REQUESTED",
        {
            "gate_id": gate_id,
            "titulo": titulo,
            "motivo": motivo,
            "accion": accion_alto_impacto,
            "durable_pause": True,
        },
        turno=turno_act,
        actor="hitl_controller",
    )
    return {"task_id": task_id, "gate_id": gate_id, "status": "esperando_aprobacion", "seq": ev["seq"]}


def purgar_retencion_local(*, dias_max: float = 90.0, dry_run: bool = True, ahora_ts: float | None = None) -> dict:
    """Aplica política de retención TTL sobre carpetas locales de tareas terminadas antiguas."""
    ahora = time.time() if ahora_ts is None else float(ahora_ts)
    corte = ahora - (max(1.0, float(dias_max)) * 86400.0)
    candidatas: list[str] = []
    eliminadas: list[str] = []

    if db.TASKS.is_dir():
        for carpeta in sorted(db.TASKS.iterdir()):
            if not carpeta.is_dir():
                continue
            try:
                mtime = carpeta.stat().st_mtime
            except OSError:
                continue
            if mtime < corte:
                candidatas.append(carpeta.name)
                if not dry_run:
                    shutil.rmtree(carpeta, ignore_errors=True)
                    eliminadas.append(carpeta.name)

    return {
        "dias_max": float(dias_max),
        "dry_run": bool(dry_run),
        "candidatas": candidatas,
        "eliminadas": eliminadas,
    }


def auditar_ciclo_vida_modelos(*, dias_alerta_preventiva: int = 60, ahora_ts: float | None = None) -> dict:
    """Inspecciona lifecycle_stage / deprecation_date / replacement_model en el catálogo de modelos."""
    ahora = datetime.fromtimestamp(time.time() if ahora_ts is None else float(ahora_ts), tz=timezone.utc)
    alertas = []
    total_con_ciclo = 0

    for cli in proveedores.CATALOGO.values():
        for m in cli.get("modelos", ()):
            ciclo = m.get("ciclo_vida")
            if not isinstance(ciclo, dict):
                continue
            total_con_ciclo += 1
            stage = str(ciclo.get("stage") or "ga")
            dep_str = str(ciclo.get("deprecation_date") or "")
            reemplazo = str(ciclo.get("replacement_model") or "")
            dias_restantes = None
            if dep_str:
                try:
                    dt_dep = datetime.strptime(dep_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                    dias_restantes = int((dt_dep - ahora).total_seconds() // 86400)
                except ValueError:
                    dias_restantes = None
            if stage == "deprecated" or (dias_restantes is not None and dias_restantes <= int(dias_alerta_preventiva)):
                alertas.append(
                    {
                        "cli": cli["id"],
                        "modelo": m["id"],
                        "stage": stage,
                        "deprecation_date": dep_str,
                        "dias_restantes": dias_restantes,
                        "replacement_model": reemplazo,
                    }
                )

    return {
        "modelos_con_metadatos_ciclo_vida": total_con_ciclo,
        "dias_alerta_preventiva": int(dias_alerta_preventiva),
        "alertas_deprecacion": alertas,
    }
