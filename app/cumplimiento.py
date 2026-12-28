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

import tempfile

HASH_GENESIS = "0" * 64
PROVEEDORES_RESIDENCIA_REGIONAL_US_CENTRAL1 = frozenset({"vertex", "gcp"})
_AUDIT_KEY_LOCK = threading.Lock()
_AUDIT_KEY_CACHE: dict[str, bytes] = {}
_ANCHOR_LOCK = threading.Lock()


def _es_almacen_temporal_prueba(ruta_db: Path) -> bool:
    resuelta = ruta_db.resolve()
    dir_datos_repo = (db.ROOT / "datos").resolve()
    if resuelta.is_relative_to(dir_datos_repo):
        return False
    local_app = os.getenv("LOCALAPPDATA")
    if local_app:
        dir_datos_local = (Path(local_app) / "OR27" / "datos").resolve()
        if resuelta.is_relative_to(dir_datos_local):
            return False
    tmp_root = Path(tempfile.gettempdir()).resolve()
    return resuelta.is_relative_to(tmp_root) or "tmp" in resuelta.name.lower() or "temp" in str(resuelta.parent).lower()


def _obtener_clave_hmac_auditoria() -> bytes:
    """Obtiene o sella la llave HMAC-SHA256 de integridad forense para event_log (U-3.9 · I15-1.1).

    Jamás persiste llaves en texto claro dentro de `datos/` (OneDrive) ni deriva llaves deterministas de rutas públicas.
    """
    env_key = (os.getenv("OR27_AUDIT_HMAC_KEY") or "").strip()
    if env_key:
        return env_key.encode("utf-8")

    es_pg = es_postgres()
    ruta_db = db.DB.resolve()
    alcance = "postgres" if es_pg else str(ruta_db)
    with _AUDIT_KEY_LOCK:
        if alcance in _AUDIT_KEY_CACHE:
            return _AUDIT_KEY_CACHE[alcance]

        # Bases temporales de suites: llave aleatoria efímera en el tempdir aislado (para workers del mismo test) o RAM
        if not es_pg and _es_almacen_temporal_prueba(ruta_db):
            ruta_tmp_key = ruta_db.parent / ".or27_audit_hmac_tmp.key"
            try:
                if ruta_tmp_key.is_file():
                    raw = bytes.fromhex(ruta_tmp_key.read_text(encoding="ascii").strip())
                    if len(raw) >= 32:
                        _AUDIT_KEY_CACHE[alcance] = raw
                        return raw
                nueva = secrets.token_bytes(32)
                ruta_tmp_key.write_text(nueva.hex(), encoding="ascii")
                _AUDIT_KEY_CACHE[alcance] = nueva
                return nueva
            except OSError:
                efimera = secrets.token_bytes(32)
                _AUDIT_KEY_CACHE[alcance] = efimera
                return efimera

        # Migrar y eliminar cualquier llave legada en claro dentro de datos/ si existiera
        ruta_legada_claro = ruta_db.parent / ".or27_audit_hmac.key"
        semilla_migrada: bytes | None = None
        if not es_pg and ruta_legada_claro.is_file():
            try:
                cand = bytes.fromhex(ruta_legada_claro.read_text(encoding="ascii").strip())
                if len(cand) >= 16:
                    semilla_migrada = cand
            except (OSError, ValueError):
                semilla_migrada = None

        # Almacén principal: custodia obligatoria en Windows DPAPI (%LOCALAPPDATA%\OR27\seguridad\audit-hmac.dpapi)
        if os.name == "nt" and os.getenv("LOCALAPPDATA"):
            from .seguridad_azure import desproteger, proteger, restringir_acl

            ruta_dpapi = Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "audit-hmac.dpapi"
            try:
                if ruta_dpapi.is_file():
                    raw = desproteger(ruta_dpapi.read_bytes())
                    if len(raw) >= 16:
                        if ruta_legada_claro.is_file():
                            try:
                                ruta_legada_claro.unlink(missing_ok=True)
                            except OSError:
                                pass
                        _AUDIT_KEY_CACHE[alcance] = raw
                        return raw
                ruta_dpapi.parent.mkdir(parents=True, exist_ok=True)
                restringir_acl(ruta_dpapi.parent)
                nueva = semilla_migrada or secrets.token_bytes(32)
                ruta_dpapi.write_bytes(proteger(nueva))
                restringir_acl(ruta_dpapi)
                if ruta_legada_claro.is_file():
                    try:
                        ruta_legada_claro.unlink(missing_ok=True)
                    except OSError:
                        pass
                _AUDIT_KEY_CACHE[alcance] = nueva
                return nueva
            except Exception:
                pass

        # Entornos Linux/CI sin DPAPI ni OR27_AUDIT_HMAC_KEY: llave fuera del repo (~/.local/share/or27) o aleatoria en RAM
        xdg_base = Path(os.getenv("XDG_DATA_HOME") or (Path.home() / ".local" / "share")) / "or27" / "seguridad"
        ruta_xdg = xdg_base / "audit-hmac.key"
        try:
            xdg_base.mkdir(parents=True, mode=0o700, exist_ok=True)
            if ruta_xdg.is_file():
                raw = bytes.fromhex(ruta_xdg.read_text(encoding="ascii").strip())
                if len(raw) >= 32:
                    _AUDIT_KEY_CACHE[alcance] = raw
                    return raw
            nueva = semilla_migrada or secrets.token_bytes(32)
            ruta_xdg.write_text(nueva.hex(), encoding="ascii")
            try:
                os.chmod(ruta_xdg, 0o600)
            except OSError:
                pass
            if ruta_legada_claro.is_file():
                try:
                    ruta_legada_claro.unlink(missing_ok=True)
                except OSError:
                    pass
            _AUDIT_KEY_CACHE[alcance] = nueva
            return nueva
        except OSError:
            efimera = secrets.token_bytes(32)
            _AUDIT_KEY_CACHE[alcance] = efimera
            return efimera


def _ruta_anclas_auditoria() -> Path:
    if not es_postgres():
        ruta_db = db.DB.resolve()
        if _es_almacen_temporal_prueba(ruta_db):
            return ruta_db.parent / ".or27_audit_anchors_tmp.json"
    if os.name == "nt" and os.getenv("LOCALAPPDATA"):
        base = Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad"
    else:
        base = Path(os.getenv("XDG_DATA_HOME") or (Path.home() / ".local" / "share")) / "or27" / "seguridad"
    return base / "audit-anchors.json"


def _firmar_ancla_externa(task_id: str, last_seq: int, count: int, tip_hash: str) -> str:
    material = f"anchor-v1|{task_id}|{int(last_seq)}|{int(count)}|{tip_hash}"
    return hmac.new(_obtener_clave_hmac_auditoria(), material.encode("utf-8"), hashlib.sha256).hexdigest()


def registrar_ancla_externa_event_log(task_id: str, *, last_seq: int, count: int, tip_hash: str) -> None:
    """Persiste fuera de la tabla `event_log` el último hash, seq y conteo firmados para detectar borrado/truncamiento final (I15-1.1)."""
    if not task_id or int(last_seq) <= 0 or not tip_hash:
        return
    mac = _firmar_ancla_externa(task_id, last_seq, count, tip_hash)
    ruta = _ruta_anclas_auditoria()
    with _ANCHOR_LOCK:
        try:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            actual = json.loads(ruta.read_text(encoding="utf-8")) if ruta.is_file() else {}
            if not isinstance(actual, dict):
                actual = {}
        except (OSError, ValueError):
            actual = {}
        prev = actual.get(task_id)
        if isinstance(prev, dict) and int(prev.get("count") or 0) > int(count):
            return
        actual[task_id] = {
            "last_seq": int(last_seq),
            "count": int(count),
            "tip_hash": str(tip_hash),
            "anchor_mac": mac,
            "updated": round(time.time(), 6),
        }
        tmp = ruta.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(actual, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            os.replace(tmp, ruta)
        except OSError:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


def obtener_ancla_externa_event_log(task_id: str) -> dict | None:
    ruta = _ruta_anclas_auditoria()
    with _ANCHOR_LOCK:
        if not ruta.is_file():
            return None
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
    item = datos.get(task_id) if isinstance(datos, dict) else None
    return dict(item) if isinstance(item, dict) else None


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
    seq: int | None = None,
) -> str:
    """Calcula HMAC-SHA256 encadenado (incluyendo `seq`, `orden_tarea` y `created`) antes del INSERT sobre event_log (I15-1.1)."""
    ts_txt = f"{float(created):.6f}" if created is not None else ""
    ord_txt = str(int(orden_tarea)) if orden_tarea is not None else ""
    if seq is not None:
        material = f"hmac-v3|{task_id}|{int(seq)}|{ord_txt}|{ts_txt}|{int(turno)}|{event_type}|{actor}|{prev_hash}|{payload_canonico}"
    else:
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
            # I15-1.1 Fail-closed total: ninguna fila sin firma HMAC es aceptada en event_log
            motivo_vacio = (
                "EVENTO_SIN_HASH_POSTERIOR_A_CADENA_ACTIVA"
                if eventos_encadenados > 0
                else "EVENTO_SIN_FIRMA_HMAC"
            )
            corrupciones.append(
                {
                    "seq": seq_actual,
                    "event_type": f["event_type"],
                    "motivo": motivo_vacio,
                    "prev_hash_esperado": prev_esperado,
                    "prev_hash_encontrado": p_hash,
                    "entry_hash_esperado": "<hmac_no_vacio>",
                    "entry_hash_encontrado": "",
                }
            )
            break
        eventos_encadenados += 1
        canon = payload_canonico_json(f.get("payload"))
        created_val = float(f["created"]) if f.get("created") is not None else None
        recalculado_v3 = calcular_hash_evento_auditoria(
            task_id=str(f["task_id"]),
            turno=int(f.get("turno") or 1),
            event_type=str(f["event_type"]),
            actor=str(f.get("actor") or ""),
            payload_canonico=canon,
            prev_hash=prev_esperado,
            created=created_val,
            orden_tarea=eventos_encadenados,
            seq=seq_actual,
        )
        recalculado_v2 = calcular_hash_evento_auditoria(
            task_id=str(f["task_id"]),
            turno=int(f.get("turno") or 1),
            event_type=str(f["event_type"]),
            actor=str(f.get("actor") or ""),
            payload_canonico=canon,
            prev_hash=prev_esperado,
            created=created_val,
            orden_tarea=eventos_encadenados,
            seq=None,
        )
        # I15-1.1: Prohibido aceptar SHA-256 v1 sin llave; solo HMAC-SHA256 autenticado con la llave secreta es válido
        hash_coincide = hmac.compare_digest(e_hash, recalculado_v3) or hmac.compare_digest(e_hash, recalculado_v2)
        if p_hash != prev_esperado or not hash_coincide:
            corrupciones.append(
                {
                    "seq": seq_actual,
                    "event_type": f["event_type"],
                    "prev_hash_esperado": prev_esperado,
                    "prev_hash_encontrado": p_hash,
                    "entry_hash_esperado": recalculado_v3,
                    "entry_hash_encontrado": e_hash,
                }
            )
            break
        prev_esperado = e_hash

    # I15-1.1: Comprobar ancla externa firmada para detectar borrado/truncamiento de los últimos N eventos
    ancla = obtener_ancla_externa_event_log(task_id)
    ancla_verificada = False
    if ancla is not None and not corrupciones:
        mac_esp = _firmar_ancla_externa(
            task_id,
            int(ancla.get("last_seq") or 0),
            int(ancla.get("count") or 0),
            str(ancla.get("tip_hash") or ""),
        )
        if not hmac.compare_digest(str(ancla.get("anchor_mac") or ""), mac_esp):
            corrupciones.append(
                {
                    "seq": ultimo_seq,
                    "event_type": "AUDIT_ANCHOR",
                    "motivo": "ANCLA_EXTERNA_ADULTERADA",
                }
            )
        elif (
            eventos_encadenados < int(ancla.get("count") or 0)
            or ultimo_seq < int(ancla.get("last_seq") or 0)
            or prev_esperado != str(ancla.get("tip_hash") or "")
        ):
            corrupciones.append(
                {
                    "seq": ultimo_seq,
                    "event_type": "AUDIT_ANCHOR",
                    "motivo": "TRUNCAMIENTO_DETECTADO_CONTRA_ANCLA_EXTERNA",
                    "eventos_esperados": int(ancla.get("count") or 0),
                    "eventos_encontrados": eventos_encadenados,
                    "last_seq_esperado": int(ancla.get("last_seq") or 0),
                    "last_seq_encontrado": ultimo_seq,
                    "tip_hash_esperado": str(ancla.get("tip_hash") or ""),
                    "tip_hash_encontrado": prev_esperado,
                }
            )
        else:
            ancla_verificada = True

    return {
        "task_id": task_id,
        "integro": len(corrupciones) == 0,
        "total_eventos": len(filas),
        "eventos_encadenados_sha256": eventos_encadenados,
        "eventos_legado_sin_hash": eventos_legado_sin_hash,
        "ancla_externa_verificada": ancla_verificada,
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
