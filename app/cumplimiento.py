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
import logging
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
            except Exception as exc:
                # I16-1.3: un fallo de DPAPI detiene la operación. Antes se caía en silencio a una llave en claro.
                raise RuntimeError(
                    "No se pudo custodiar la llave de auditoría con Windows DPAPI. "
                    "Define OR27_AUDIT_HMAC_KEY o repara el acceso a %LOCALAPPDATA%\\OR27\\seguridad."
                ) from exc

        # I16-1.3: fuera de Windows la llave en archivo exige opt-in explícito (OR27_AUDIT_KEY_MODE=archivo)
        if (os.getenv("OR27_AUDIT_KEY_MODE") or "").strip().casefold() != "archivo":
            raise RuntimeError(
                "Sin DPAPI ni OR27_AUDIT_HMAC_KEY no hay custodia para la llave de auditoría. "
                "Define OR27_AUDIT_HMAC_KEY (recomendado) u OR27_AUDIT_KEY_MODE=archivo para aceptar una llave en archivo."
            )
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
        except OSError as exc:
            raise RuntimeError("No se pudo persistir la llave de auditoría en archivo.") from exc


def ruta_llave_auditoria_persistida() -> Path | None:
    """Archivo donde este proceso custodia la llave, o `None` si viene del entorno o de una base temporal."""
    modo = proteccion_llave_auditoria()
    if modo == "dpapi":
        return Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "audit-hmac.dpapi"
    if modo == "archivo":
        return Path(os.getenv("XDG_DATA_HOME") or (Path.home() / ".local" / "share")) / "or27" / "seguridad" / "audit-hmac.key"
    return None


def instalar_llave_auditoria(llave: bytes) -> Path:
    """Guarda una llave restaurada de un respaldo con la misma custodia que usa `_obtener_clave_hmac_auditoria` (I16-5.3).

    No decide si se debe reemplazar una llave existente: eso lo comprueba quien llama.
    """
    if len(llave) < 16:
        raise ValueError("La llave de auditoría restaurada es demasiado corta.")
    ruta = ruta_llave_auditoria_persistida()
    if ruta is None:
        raise RuntimeError("Este proceso no custodia la llave de auditoría en archivo.")
    ruta.parent.mkdir(parents=True, exist_ok=True)
    if proteccion_llave_auditoria() == "dpapi":
        from .seguridad_azure import proteger, restringir_acl

        restringir_acl(ruta.parent)
        ruta.write_bytes(proteger(llave))
        restringir_acl(ruta)
    else:
        if (os.getenv("OR27_AUDIT_KEY_MODE") or "").strip().casefold() != "archivo":
            raise RuntimeError("Fuera de Windows la llave en archivo exige OR27_AUDIT_KEY_MODE=archivo.")
        ruta.write_text(llave.hex(), encoding="ascii")
        try:
            os.chmod(ruta, 0o600)
        except OSError:
            pass
    with _AUDIT_KEY_LOCK:
        _AUDIT_KEY_CACHE.clear()
    return ruta


def proteccion_llave_auditoria() -> str:
    """Cómo se custodia la llave en este proceso, para exponerlo en salud: entorno, dpapi, archivo o temporal."""
    if (os.getenv("OR27_AUDIT_HMAC_KEY") or "").strip():
        return "entorno"
    if not es_postgres() and _es_almacen_temporal_prueba(db.DB.resolve()):
        return "temporal"
    if os.name == "nt" and os.getenv("LOCALAPPDATA"):
        return "dpapi"
    return "archivo"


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


ANCLAS_VERSION = 2


def _mac(material: str) -> str:
    return hmac.new(_obtener_clave_hmac_auditoria(), material.encode("utf-8"), hashlib.sha256).hexdigest()


def _firmar_ancla_externa(task_id: str, last_seq: int, count: int, tip_hash: str, n: int = 0) -> str:
    return _mac(f"anchor-v2|{task_id}|{int(last_seq)}|{int(count)}|{tip_hash}|{int(n)}")


def _raiz_documento_anclas(doc: dict) -> str:
    """MAC de todo el documento: quitar, retroceder o alterar cualquier entrada cambia la raíz."""
    cuerpo = {
        "v": ANCLAS_VERSION,
        "n": int(doc.get("n") or 0),
        "legado_corte": doc.get("legado_corte"),
        "anclas": {t: [a.get("n"), a.get("last_seq"), a.get("count"), a.get("tip_hash")] for t, a in (doc.get("anclas") or {}).items()},
        "legado": {t: [x.get("hasta_seq"), x.get("filas"), x.get("digest"), x.get("sellado")] for t, x in (doc.get("legado") or {}).items()},
    }
    return _mac("anchors-root-v2|" + json.dumps(cuerpo, ensure_ascii=False, sort_keys=True, separators=(",", ":")))


def _ruta_marca_anclas() -> Path:
    return _ruta_anclas_auditoria().with_suffix(".hwm")


class _CandadoArchivo:
    """Exclusión entre procesos para el documento de anclas (servidor, workers y MCP escriben el mismo archivo)."""

    def __init__(self, ruta: Path, espera_s: float = 10.0, caduca_s: float = 30.0):
        self.ruta, self.espera_s, self.caduca_s, self.fd = ruta.with_suffix(".lock"), espera_s, caduca_s, None

    def __enter__(self):
        limite = time.monotonic() + self.espera_s
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        while True:
            try:
                self.fd = os.open(self.ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                return self
            except FileExistsError:
                try:
                    if time.time() - self.ruta.stat().st_mtime > self.caduca_s:
                        self.ruta.unlink(missing_ok=True)
                        continue
                except OSError:
                    pass
                if time.monotonic() > limite:
                    raise TimeoutError(f"No se obtuvo el candado de anclas de auditoría: {self.ruta}")
                time.sleep(0.01)

    def __exit__(self, *exc):
        try:
            if self.fd is not None:
                os.close(self.fd)
            self.ruta.unlink(missing_ok=True)
        except OSError:
            pass
        return False


def _documento_vacio() -> dict:
    return {"v": ANCLAS_VERSION, "n": 0, "legado_corte": None, "anclas": {}, "legado": {}}


def _leer_documento_anclas() -> tuple[dict, str]:
    """Devuelve (documento, estado). Estado: "ok", "ausente", o el motivo por el que no es confiable."""
    ruta, marca = _ruta_anclas_auditoria(), _ruta_marca_anclas()
    if not ruta.is_file():
        # Si queda la marca, el documento existió y fue borrado
        return _documento_vacio(), ("ANCLAS_BORRADAS" if marca.is_file() else "ausente")
    try:
        doc = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _documento_vacio(), "ANCLAS_ILEGIBLES"
    if not isinstance(doc, dict) or doc.get("v") != ANCLAS_VERSION or not isinstance(doc.get("anclas"), dict):
        return _documento_vacio(), "ANCLAS_FORMATO_NO_RECONOCIDO"
    if not hmac.compare_digest(str(doc.get("raiz") or ""), _raiz_documento_anclas(doc)):
        return _documento_vacio(), "ANCLAS_ADULTERADAS"
    try:
        hwm = json.loads(marca.read_text(encoding="utf-8"))
        n_marca = int(hwm.get("n"))
        mac_ok = hmac.compare_digest(str(hwm.get("mac") or ""), _mac(f"anchors-hwm-v2|{n_marca}"))
    except (OSError, ValueError, TypeError, AttributeError):
        return _documento_vacio(), "MARCA_DE_ANCLAS_AUSENTE_O_ILEGIBLE"
    if not mac_ok:
        return _documento_vacio(), "MARCA_DE_ANCLAS_ADULTERADA"
    if int(doc.get("n") or 0) < n_marca:
        return _documento_vacio(), "ANCLAS_RETROCEDIDAS"
    return doc, "ok"


def _guardar_documento_anclas(doc: dict) -> None:
    ruta, marca = _ruta_anclas_auditoria(), _ruta_marca_anclas()
    doc["v"] = ANCLAS_VERSION
    doc["raiz"] = _raiz_documento_anclas(doc)
    for destino, contenido in (
        (ruta, json.dumps(doc, ensure_ascii=False, separators=(",", ":"))),
        (marca, json.dumps({"n": int(doc["n"]), "mac": _mac(f"anchors-hwm-v2|{int(doc['n'])}")})),
    ):
        tmp = destino.with_suffix(destino.suffix + ".tmp")
        tmp.write_text(contenido, encoding="utf-8")
        os.replace(tmp, destino)


def _mutar_documento_anclas(mutacion) -> None:
    ruta = _ruta_anclas_auditoria()
    with _ANCHOR_LOCK, _CandadoArchivo(ruta):
        doc, estado_doc = _leer_documento_anclas()
        if estado_doc not in ("ok", "ausente"):
            # No se "repara" escribiendo encima un documento que no es confiable: la verificación debe seguir fallando
            return
        if mutacion(doc) is False:
            return
        doc["n"] = int(doc.get("n") or 0) + 1
        _guardar_documento_anclas(doc)
    if (os.getenv("OR27_AUDIT_ANCLA_REMOTA") or "").strip():
        from . import ancla_remota

        ancla_remota.programar_publicacion()


def registrar_ancla_externa_event_log(task_id: str, *, last_seq: int, count: int, tip_hash: str) -> None:
    """Persiste fuera de `event_log` la punta firmada de cada cadena para detectar borrado, truncamiento y retroceso."""
    if not task_id or int(last_seq) <= 0 or not tip_hash:
        return

    def _mut(doc: dict):
        prev = doc["anclas"].get(task_id)
        if isinstance(prev, dict) and int(prev.get("count") or 0) > int(count):
            return False
        n_nuevo = int(doc.get("n") or 0) + 1
        doc["anclas"][task_id] = {
            "last_seq": int(last_seq),
            "count": int(count),
            "tip_hash": str(tip_hash),
            "n": n_nuevo,
            "anchor_mac": _firmar_ancla_externa(task_id, last_seq, count, tip_hash, n_nuevo),
            "updated": round(time.time(), 6),
        }

    try:
        _mutar_documento_anclas(_mut)
    except (OSError, TimeoutError):
        # El evento ya está en la cadena; un ancla atrasada se reporta como tal al verificar, nunca como íntegra
        pass


def obtener_ancla_externa_event_log(task_id: str) -> dict | None:
    doc, estado_doc = _leer_documento_anclas()
    if estado_doc != "ok":
        return None
    item = doc["anclas"].get(task_id)
    return dict(item) if isinstance(item, dict) else None


def _digest_filas_legado(filas: list[dict]) -> str:
    h = hashlib.sha256()
    for f in filas:
        h.update(
            json.dumps(
                [int(f["seq"]), str(f["task_id"]), int(f.get("turno") or 1), str(f["event_type"]), str(f.get("actor") or ""),
                 payload_canonico_json(f.get("payload")), str(f.get("prev_hash") or ""), str(f.get("entry_hash") or ""),
                 round(float(f["created"]), 6) if f.get("created") is not None else None],
                ensure_ascii=False, separators=(",", ":"),
            ).encode("utf-8")
        )
        h.update(b"\n")
    return h.hexdigest()


def _filas_event_log(task_id: str) -> list[dict]:
    consulta = "SELECT seq, task_id, turno, event_type, actor, payload, prev_hash, entry_hash, created FROM {} WHERE task_id = {} ORDER BY seq ASC"
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            return [dict(r) for r in conn.execute(consulta.format("orquestador.event_log", "%s"), (task_id,)).fetchall()]
    with db.conexion() as conn:
        return [dict(r) for r in conn.execute(consulta.format("event_log", "?"), (task_id,)).fetchall()]


def sellar_legado_event_log(task_ids: list[str] | None = None, *, confirmar: bool = False) -> dict:
    """Sella, sin reescribir ninguna fila, los eventos heredados que no verifican con la llave vigente (I16-1.1).

    Guarda fuera de la tabla un resumen firmado de las filas tal como están hoy. Desde ese momento cualquier cambio en
    ellas se detecta, pero **no certifica nada anterior al sellado**: el verificador lo reporta como legado.
    Es de un solo uso por instalación: la primera ejecución confirmada sella todo lo que no verifica en ese momento y
    cierra el legado. Después, una cadena que no verifica es corrupción y no puede "sellarse" para blanquearla.
    """
    eventos.asegurar_tabla_sqlite()
    if task_ids is None:
        if es_postgres():
            from .almacen import postgres

            with postgres.conexion_pg() as conn:
                task_ids = [r["task_id"] for r in conn.execute("SELECT DISTINCT task_id FROM orquestador.event_log ORDER BY 1").fetchall()]
        else:
            with db.conexion() as conn:
                task_ids = [r["task_id"] for r in conn.execute("SELECT DISTINCT task_id FROM event_log ORDER BY 1").fetchall()]
    doc_prev, estado_doc = _leer_documento_anclas()
    if estado_doc not in ("ok", "ausente"):
        raise RuntimeError(f"El documento de anclas no es confiable ({estado_doc}); no se sella nada.")
    corte = doc_prev.get("legado_corte")
    ahora = round(time.time(), 6)
    candidatas, omitidas = {}, {}
    for tid in task_ids:
        if tid in (doc_prev.get("legado") or {}):
            omitidas[tid] = "YA_SELLADA"
            continue
        if corte is not None:
            # El sellado de legado es único por instalación: después del corte, una cadena que no verifica es corrupción
            omitidas[tid] = "LEGADO_CERRADO"
            continue
        if verificar_integridad_event_log(tid)["integro"]:
            omitidas[tid] = "INTEGRA_SIN_NECESIDAD_DE_SELLO"
            continue
        filas = _filas_event_log(tid)
        if not filas:
            omitidas[tid] = "SIN_EVENTOS"
            continue
        candidatas[tid] = {
            "hasta_seq": int(filas[-1]["seq"]),
            "filas": len(filas),
            "digest": _digest_filas_legado(filas),
            "sellado": ahora,
        }
    resumen = {"candidatas": {t: c["filas"] for t, c in candidatas.items()}, "omitidas": omitidas, "aplicado": False,
               "legado_corte": corte}
    if not confirmar or not candidatas:
        return resumen

    def _mut(doc: dict):
        if doc.get("legado_corte") is not None:
            return False
        doc["legado_corte"] = ahora
        for tid, sello in candidatas.items():
            doc["legado"].setdefault(tid, sello)

    _mutar_documento_anclas(_mut)
    doc_post, estado_post = _leer_documento_anclas()
    resumen["aplicado"] = estado_post == "ok" and all(t in doc_post["legado"] for t in candidatas)
    resumen["legado_corte"] = doc_post.get("legado_corte")
    return resumen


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
    """Verifica que ningún evento fue alterado, borrado ni reordenado, y dice desde cuándo vale esa garantía."""
    eventos.asegurar_tabla_sqlite()
    filas = _filas_event_log(task_id)
    doc_anclas, estado_anclas = _leer_documento_anclas()

    prev_esperado = HASH_GENESIS
    eventos_encadenados = 0
    eventos_legado_sin_hash = 0
    corrupciones: list[dict] = []
    ultimo_seq = 0
    hashes_por_orden: list[str] = []

    # I16-1.1: tramo heredado sellado (las filas no se re-firman; se comparan contra el resumen firmado al sellar)
    sello = (doc_anclas.get("legado") or {}).get(task_id) if estado_anclas == "ok" else None
    legado_info = None
    if sello:
        filas_leg = [f for f in filas if int(f["seq"]) <= int(sello["hasta_seq"])]
        if len(filas_leg) != int(sello["filas"]) or not hmac.compare_digest(_digest_filas_legado(filas_leg), str(sello["digest"])):
            corrupciones.append({"seq": int(sello["hasta_seq"]), "event_type": "AUDIT_LEGACY_SEAL", "motivo": "LEGADO_SELLADO_ADULTERADO",
                                 "filas_esperadas": int(sello["filas"]), "filas_encontradas": len(filas_leg)})
        con_hash = [str(f.get("entry_hash") or "") for f in filas_leg if str(f.get("entry_hash") or "")]
        hashes_por_orden = list(con_hash)
        eventos_encadenados = len(con_hash)
        prev_esperado = con_hash[-1] if con_hash else HASH_GENESIS
        ultimo_seq = int(sello["hasta_seq"])
        eventos_legado_sin_hash = len(filas_leg) - len(con_hash)
        legado_info = {"filas": int(sello["filas"]), "hasta_seq": int(sello["hasta_seq"]), "sellado": sello.get("sellado")}
        filas_a_verificar = [f for f in filas if int(f["seq"]) > int(sello["hasta_seq"])]
    else:
        filas_a_verificar = filas
    encadenados_propios = 0

    for f in filas_a_verificar:
        if corrupciones:
            break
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
        hashes_por_orden.append(e_hash)
        encadenados_propios += 1

    # I15-1.1: Comprobar ancla externa firmada para detectar borrado/truncamiento de los últimos N eventos
    # I16-1.2: el ancla ausente, borrada, adulterada o retrocedida es un fallo; nunca equivale a íntegro
    ancla_verificada = False
    ancla_atrasada = False
    if not corrupciones:
        if estado_anclas not in ("ok", "ausente"):
            corrupciones.append({"seq": ultimo_seq, "event_type": "AUDIT_ANCHOR", "motivo": estado_anclas})
        else:
            ancla = (doc_anclas.get("anclas") or {}).get(task_id) if estado_anclas == "ok" else None
            if ancla is None:
                if encadenados_propios > 0:
                    corrupciones.append({"seq": ultimo_seq, "event_type": "AUDIT_ANCHOR", "motivo": "ANCLA_EXTERNA_AUSENTE"})
            else:
                n_ancla, cuenta, seq_ancla = int(ancla.get("n") or 0), int(ancla.get("count") or 0), int(ancla.get("last_seq") or 0)
                tip_ancla = str(ancla.get("tip_hash") or "")
                mac_esp = _firmar_ancla_externa(task_id, seq_ancla, cuenta, tip_ancla, n_ancla)
                if not hmac.compare_digest(str(ancla.get("anchor_mac") or ""), mac_esp):
                    corrupciones.append({"seq": ultimo_seq, "event_type": "AUDIT_ANCHOR", "motivo": "ANCLA_EXTERNA_ADULTERADA"})
                elif eventos_encadenados < cuenta or ultimo_seq < seq_ancla:
                    corrupciones.append(
                        {
                            "seq": ultimo_seq,
                            "event_type": "AUDIT_ANCHOR",
                            "motivo": "TRUNCAMIENTO_DETECTADO_CONTRA_ANCLA_EXTERNA",
                            "eventos_esperados": cuenta,
                            "eventos_encontrados": eventos_encadenados,
                            "last_seq_esperado": seq_ancla,
                            "last_seq_encontrado": ultimo_seq,
                            "tip_hash_esperado": tip_ancla,
                            "tip_hash_encontrado": prev_esperado,
                        }
                    )
                elif eventos_encadenados == cuenta:
                    if prev_esperado == tip_ancla:
                        ancla_verificada = True
                    else:
                        corrupciones.append({"seq": ultimo_seq, "event_type": "AUDIT_ANCHOR",
                                             "motivo": "PUNTA_DISTINTA_DE_ANCLA_EXTERNA",
                                             "tip_hash_esperado": tip_ancla, "tip_hash_encontrado": prev_esperado})
                elif 0 < cuenta <= len(hashes_por_orden) and hashes_por_orden[cuenta - 1] == tip_ancla:
                    # La cadena (firmada con la llave) va por delante del ancla: escritura de ancla fallida o en curso
                    ancla_atrasada = True
                else:
                    corrupciones.append({"seq": ultimo_seq, "event_type": "AUDIT_ANCHOR",
                                         "motivo": "PUNTA_DISTINTA_DE_ANCLA_EXTERNA",
                                         "tip_hash_esperado": tip_ancla, "tip_hash_encontrado": prev_esperado})

    return {
        "task_id": task_id,
        "integro": len(corrupciones) == 0,
        "total_eventos": len(filas),
        "eventos_encadenados_sha256": eventos_encadenados,
        "eventos_legado_sin_hash": eventos_legado_sin_hash,
        "ancla_externa_verificada": ancla_verificada,
        "ancla_atrasada": ancla_atrasada,
        "legado_sellado": legado_info,
        "garantia": (
            "sin_garantia" if corrupciones else
            ("desde_el_sellado_de_legado" if legado_info else "desde_el_primer_evento")
        ),
        "tip_hash": prev_esperado if eventos_encadenados > 0 else "",
        "corrupciones": corrupciones,
    }


def _main_auditoria(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Auditoría de event_log de OR27.")
    parser.add_argument("operacion", choices=("verificar", "sellar-legado", "anclar-remoto"))
    parser.add_argument("--tarea", action="append", default=None, help="Identificador de tarea (repetible). Por defecto, todas.")
    parser.add_argument("--confirmar", action="store_true", help="Con sellar-legado: aplica el sellado (sin esto es un ensayo).")
    args = parser.parse_args(argv)
    from . import config_operativa

    config_operativa.aplicar_en_punto_de_entrada()
    try:
        if args.operacion == "sellar-legado":
            salida = sellar_legado_event_log(args.tarea, confirmar=args.confirmar)
        elif args.operacion == "anclar-remoto":
            from . import ancla_remota

            salida = ancla_remota.publicar() if ancla_remota.activa() else {"publicado": False, "motivo": "desactivada"}
        else:
            if args.tarea:
                tids = args.tarea
            elif es_postgres():
                from .almacen import postgres

                with postgres.conexion_pg() as conn:
                    tids = [r["task_id"] for r in conn.execute("SELECT DISTINCT task_id FROM orquestador.event_log ORDER BY 1").fetchall()]
            else:
                eventos.asegurar_tabla_sqlite()
                with db.conexion() as conn:
                    tids = [r["task_id"] for r in conn.execute("SELECT DISTINCT task_id FROM event_log ORDER BY 1").fetchall()]
            res = [verificar_integridad_event_log(t) for t in tids]
            salida = {
                "proteccion_llave": proteccion_llave_auditoria(),
                "tareas": len(res),
                "integras": sum(1 for r in res if r["integro"]),
                "por_garantia": {g: sum(1 for r in res if r["garantia"] == g) for g in sorted({r["garantia"] for r in res})},
                "no_integras": {r["task_id"]: [c.get("motivo", "HASH_NO_COINCIDE") for c in r["corrupciones"]] for r in res if not r["integro"]},
            }
            from . import ancla_remota

            salida["ancla_remota"] = ancla_remota.verificar()
    finally:
        if es_postgres():
            from .almacen import postgres

            postgres.cerrar_pool()
    print(json.dumps(salida, ensure_ascii=False, indent=2))
    return 0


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


class GateNoResoluble(Exception):
    """El gate no puede resolverse ahora; el mensaje es apto para el usuario."""


def esperar_cierre_de_pausa(task_id: str, segundos: float = 2.0) -> None:
    """Margen breve para que el worker que pausó la tarea cierre su job antes de resolver el gate."""
    from . import cola

    try:
        if db.obtener(task_id)["status"] != "esperando_aprobacion":
            return
    except KeyError:
        return
    fin = time.monotonic() + segundos
    while time.monotonic() < fin and cola.tiene_trabajo_activo(task_id):
        time.sleep(0.02)


def resolver_gate_humano(task_id: str, gate_id: str, decision: str, comentario: str = "") -> dict:
    """Aplica la decisión humana sobre un gate emitido y pendiente (I16-3.1, I16-3.3).

    Quien llama debe tener el candado de admisión y encolar la tarea si la
    respuesta trae `reanudar=True`. Lanza `GateNoResoluble` cuando el gate no
    fue emitido, es de un turno o ronda anterior, o la tarea sigue en vuelo.
    """
    from . import cola, motor

    expirar_gates_vencidos(solo_tarea=task_id)
    t = db.obtener(task_id)
    pendiente = (t["flujo"].get("gates_pendientes") or {}).get(gate_id)
    # Solo se resuelve un gate que fue emitido y sigue pendiente: aprobar por
    # adelantado un gate_id futuro dejaba la decisión esperando al motor.
    if not isinstance(pendiente, dict):
        raise GateNoResoluble("Ese gate no está pendiente en esta tarea.")
    if "turno" in pendiente and int(pendiente["turno"]) != db.turno_actual(t):
        raise GateNoResoluble("Ese gate pertenece a un turno anterior.")
    if "ronda" in pendiente and int(pendiente["ronda"]) != int(t["flujo"].get("ronda") or 0):
        raise GateNoResoluble("Ese gate pertenece a una ronda anterior.")
    # Con la tarea en vuelo, escribirla dejaba al worker sin poder guardar su resultado.
    if t["status"] in ("pendiente", "ejecutando") or cola.tiene_trabajo_activo(task_id):
        raise GateNoResoluble("La tarea sigue ejecutándose; resuelve el gate cuando quede en pausa.")
    estaba_pausada = t["status"] == "esperando_aprobacion"
    t["flujo"].setdefault("gates_resueltos", {})[gate_id] = {
        "decision": decision, "comentario": comentario, "resolved_at": time.time(),
    }
    t["flujo"]["gates_pendientes"].pop(gate_id, None)
    reanudar = estaba_pausada and decision == "aprobar"
    try:
        if reanudar:
            db.actualizar(t, status="pendiente", stage="Aprobación humana concedida · Reanudando", error="")
        elif estaba_pausada and "ronda" in pendiente:
            # Rechazar un desempate de revisores es un veredicto humano: RECHAZADO,
            # escrito en el dictamen y en revision.md.
            motor.aplicar_decision_humana_consenso(t, "rechazar", comentario)
            status_r, stage_r = db.TERMINALES["RECHAZADO"]
            db.actualizar(t, status=status_r, stage=stage_r, error="", snapshot=True)
        elif estaba_pausada:
            # Rechazar una acción de alto impacto la detiene; no es un juicio sobre la entrega.
            db.actualizar(
                t,
                status="bloqueada",
                stage="Acción detenida por control humano (HITL)",
                error=comentario or f"Gate {gate_id} rechazado por el operador humano.",
            )
        else:
            db.actualizar(t)
    except db.ConflictoEstado:
        raise GateNoResoluble("La tarea cambió mientras se resolvía el gate; vuelve a intentarlo.") from None
    ev = eventos.BUS.emitir(
        task_id,
        "GATE_RESOLVED",
        {"gate_id": gate_id, "decision": decision, "comentario": comentario},
        turno=db.turno_actual(t),
        actor="usuario",
    )
    return {"id": task_id, "gate_id": gate_id, "decision": decision, "seq": ev["seq"], "reanudar": reanudar}


def iniciar_vigilante_gates(intervalo_s: float = 300.0) -> threading.Event:
    """Hilo que cierra periódicamente los gates vencidos; se detiene activando el evento devuelto."""
    fin = threading.Event()

    def _bucle():
        while True:
            try:
                expirar_gates_vencidos()
            except Exception:
                logging.exception("No se pudieron revisar los gates HITL vencidos")
            if fin.wait(timeout=intervalo_s):
                return

    threading.Thread(target=_bucle, name="or27-gates-hitl", daemon=True).start()
    return fin


def plazo_gate_segundos() -> float:
    """Plazo de vencimiento de un gate HITL, leído del catálogo (`gobierno_hitl.gate_timeout_horas`)."""
    from . import finops

    try:
        horas = float((finops.cargar_catalogo_precios().get("gobierno_hitl") or {}).get("gate_timeout_horas") or 0)
    except (TypeError, ValueError):
        horas = 0.0
    return max(0.0, horas) * 3600.0


def expirar_gates_vencidos(*, solo_tarea: str = "", ahora_ts: float | None = None) -> list[dict]:
    """Cierra los gates HITL que superaron el plazo del catálogo (I16-3.3).

    Un gate vencido no se aprueba ni se rechaza: se registra como `expirado` y
    la tarea sale de `esperando_aprobacion` hacia `incierta`, de modo que no
    queda una pausa indefinida y el usuario puede continuarla o reiniciarla.
    """
    plazo = plazo_gate_segundos()
    if plazo <= 0:
        return []
    ahora = time.time() if ahora_ts is None else float(ahora_ts)
    if solo_tarea:
        ids = [solo_tarea]
    else:
        ids = [f["id"] for f in db.listar_tareas(limit=500, offset=0, status="esperando_aprobacion")]
    cerrados = []
    for tid in ids:
        try:
            t = db.obtener(tid)
        except KeyError:
            continue
        if t["status"] != "esperando_aprobacion":
            continue
        pendientes = t["flujo"].get("gates_pendientes") or {}
        vencidos = [
            gid for gid, g in pendientes.items()
            if isinstance(g, dict) and g.get("requested_at") and ahora - float(g["requested_at"]) > plazo
        ]
        if not vencidos:
            continue
        for gid in vencidos:
            pendientes.pop(gid, None)
            t["flujo"].setdefault("gates_resueltos", {})[gid] = {
                "decision": "expirado",
                "comentario": "Plazo de aprobación humana vencido.",
                "resolved_at": ahora,
            }
        try:
            if pendientes:
                db.actualizar(t)
            else:
                db.actualizar(
                    t,
                    status="incierta",
                    stage="Aprobación humana vencida",
                    error="La aprobación humana no llegó dentro del plazo configurado; la tarea no se aprobó ni se rechazó.",
                    snapshot=True,
                )
        except db.ConflictoEstado:
            continue
        for gid in vencidos:
            eventos.BUS.emitir(
                tid,
                "GATE_RESOLVED",
                {"gate_id": gid, "decision": "expirado", "comentario": "Plazo de aprobación humana vencido."},
                turno=db.turno_actual(t),
                actor="hitl_controller",
            )
            cerrados.append({"task_id": tid, "gate_id": gid})
    return cerrados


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


if __name__ == "__main__":
    raise SystemExit(_main_auditoria())
