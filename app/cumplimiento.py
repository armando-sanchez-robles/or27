"""Cumplimiento y gobernanza Enterprise: verificación de cadena hash en event_log, residencia regional, HITL durable y ciclo de vida de modelos."""
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import shutil
import threading
import time

from . import cola, estado as db, eventos, proveedores
from .almacen import es_postgres
from .seguridad_gcp import REGION_AUTORIZADA

HASH_GENESIS = "0" * 64
PROVEEDORES_RESIDENCIA_REGIONAL_US_CENTRAL1 = frozenset({"vertex", "gcp"})
_AUDIT_KEY_LOCK = threading.Lock()
_AUDIT_KEY_CACHE: dict[str, bytes] = {}


def _obtener_clave_hmac_auditoria() -> bytes:
    """Obtiene o sella la llave HMAC-SHA256 de integridad forense para event_log (U-3.9)."""
    env_key = (os.getenv("OR27_AUDIT_HMAC_KEY") or "").strip()
    if env_key:
        return env_key.encode("utf-8")

    alcance = "postgres" if es_postgres() else str(db.DB.resolve())
    with _AUDIT_KEY_LOCK:
        if alcance in _AUDIT_KEY_CACHE:
            return _AUDIT_KEY_CACHE[alcance]

        # Para bases temporales aisladas o cuando %LOCALAPPDATA% está fuera del sandbox, persistir llave local por almacén
        ruta_local_db = db.DB.resolve().parent / ".or27_audit_hmac.key"
        db_defecto = (db.ROOT / "datos" / "tareas.sqlite").resolve()
        if not es_postgres() and db.DB.resolve() != db_defecto:
            try:
                ruta_local_db.parent.mkdir(parents=True, exist_ok=True)
                if ruta_local_db.is_file():
                    raw = bytes.fromhex(ruta_local_db.read_text(encoding="ascii").strip())
                    if len(raw) >= 16:
                        _AUDIT_KEY_CACHE[alcance] = raw
                        return raw
                nueva = secrets.token_bytes(32)
                ruta_local_db.write_text(nueva.hex(), encoding="ascii")
                _AUDIT_KEY_CACHE[alcance] = nueva
                return nueva
            except OSError:
                pass

        # Almacén principal: intentar custodia DPAPI en %LOCALAPPDATA%\OR27\seguridad\audit-hmac.dpapi
        if os.name == "nt" and os.getenv("LOCALAPPDATA"):
            from .seguridad_azure import desproteger, proteger, restringir_acl

            ruta_dpapi = Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "audit-hmac.dpapi"
            try:
                if ruta_dpapi.is_file():
                    raw = desproteger(ruta_dpapi.read_bytes())
                    if len(raw) >= 16:
                        _AUDIT_KEY_CACHE[alcance] = raw
                        return raw
                ruta_dpapi.parent.mkdir(parents=True, exist_ok=True)
                restringir_acl(ruta_dpapi.parent)
                nueva = secrets.token_bytes(32)
                ruta_dpapi.write_bytes(proteger(nueva))
                restringir_acl(ruta_dpapi)
                _AUDIT_KEY_CACHE[alcance] = nueva
                return nueva
            except Exception:
                pass

        try:
            ruta_local_db.parent.mkdir(parents=True, exist_ok=True)
            if ruta_local_db.is_file():
                raw = bytes.fromhex(ruta_local_db.read_text(encoding="ascii").strip())
                if len(raw) >= 16:
                    _AUDIT_KEY_CACHE[alcance] = raw
                    return raw
            nueva = secrets.token_bytes(32)
            ruta_local_db.write_text(nueva.hex(), encoding="ascii")
            _AUDIT_KEY_CACHE[alcance] = nueva
            return nueva
        except OSError:
            fallback = hashlib.sha256(f"or27-audit-hmac::{alcance}".encode("utf-8")).digest()
            _AUDIT_KEY_CACHE[alcance] = fallback
            return fallback


def calcular_hash_evento_auditoria(
    *,
    task_id: str,
    turno: int,
    event_type: str,
    actor: str,
    payload_canonico: str,
    prev_hash: str,
    created: float | None = None,
    orden_tarea: int | None = None,
) -> str:
    """Calcula HMAC-SHA256 encadenado (incluyendo orden monotónico y created) antes del INSERT sobre event_log (U-3.9)."""
    ts_txt = f"{float(created):.6f}" if created is not None else ""
    ord_txt = str(int(orden_tarea)) if orden_tarea is not None else ""
    material = f"hmac-v2|{task_id}|{ord_txt}|{ts_txt}|{int(turno)}|{event_type}|{actor}|{prev_hash}|{payload_canonico}"
    return hmac.new(_obtener_clave_hmac_auditoria(), material.encode("utf-8"), hashlib.sha256).hexdigest()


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
                    """SELECT seq, task_id, turno, event_type, actor, payload, prev_hash, entry_hash, created
                       FROM orquestador.event_log WHERE task_id = %s ORDER BY seq ASC""",
                    (task_id,),
                ).fetchall()
            ]
    else:
        with db.conexion() as conn:
            filas = [
                dict(r)
                for r in conn.execute(
                    """SELECT seq, task_id, turno, event_type, actor, payload, prev_hash, entry_hash, created
                       FROM event_log WHERE task_id = ? ORDER BY seq ASC""",
                    (task_id,),
                ).fetchall()
            ]

    prev_esperado = HASH_GENESIS
    eventos_encadenados = 0
    eventos_legado_sin_hash = 0
    corrupciones: list[dict] = []
    ultimo_seq = 0

    for f in filas:
        seq_actual = int(f["seq"])
        if seq_actual <= ultimo_seq:
            corrupciones.append(
                {
                    "seq": seq_actual,
                    "event_type": f["event_type"],
                    "motivo": "SECUENCIA_NO_MONOTONICA",
                }
            )
            break
        ultimo_seq = seq_actual

        e_hash = str(f.get("entry_hash") or "")
        p_hash = str(f.get("prev_hash") or "")
        if not e_hash:
            # U-3.9 Fail-closed: filas sin hash solo son admisibles como prefijo histórico ANTES de iniciar la cadena
            if eventos_encadenados > 0:
                corrupciones.append(
                    {
                        "seq": seq_actual,
                        "event_type": f["event_type"],
                        "motivo": "EVENTO_SIN_HASH_POSTERIOR_A_CADENA_ACTIVA",
                        "prev_hash_esperado": prev_esperado,
                        "prev_hash_encontrado": p_hash,
                        "entry_hash_esperado": "<hmac_no_vacio>",
                        "entry_hash_encontrado": "",
                    }
                )
                break
            eventos_legado_sin_hash += 1
            continue
        eventos_encadenados += 1
        canon = payload_canonico_json(f.get("payload"))
        recalculado_v2 = calcular_hash_evento_auditoria(
            task_id=str(f["task_id"]),
            turno=int(f.get("turno") or 1),
            event_type=str(f["event_type"]),
            actor=str(f.get("actor") or ""),
            payload_canonico=canon,
            prev_hash=prev_esperado,
            created=float(f["created"]) if f.get("created") is not None else None,
            orden_tarea=eventos_encadenados,
        )
        # Compatibilidad con filas SHA-256 v1 históricas previas a U-3.9 si existieran en disco
        material_v1 = f"{f['task_id']}|{int(f.get('turno') or 1)}|{f['event_type']}|{f.get('actor') or ''}|{prev_esperado}|{canon}"
        recalculado_v1 = hashlib.sha256(material_v1.encode("utf-8")).hexdigest()
        hash_coincide = hmac.compare_digest(e_hash, recalculado_v2) or hmac.compare_digest(e_hash, recalculado_v1)
        if p_hash != prev_esperado or not hash_coincide:
            corrupciones.append(
                {
                    "seq": seq_actual,
                    "event_type": f["event_type"],
                    "prev_hash_esperado": prev_esperado,
                    "prev_hash_encontrado": p_hash,
                    "entry_hash_esperado": recalculado_v2,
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
