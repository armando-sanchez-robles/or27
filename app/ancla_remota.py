"""Ancla de auditoría fuera de la máquina (I16-1.2 ampliado, ADR-050).

El documento local de anclas detecta borrado, adulteración y retroceso, pero quien controla la cuenta de Windows puede
restaurar a la vez el documento y su marca a una copia antigua coherente. Este módulo publica puntos de control del
documento firmado en un bucket de GCS **con política de retención**: durante el plazo, ni la propia cuenta de servicio
puede borrar o reescribir el objeto. El verificador compara la punta local contra el último punto remoto.

Reglas:
- Opt-in: solo actúa con `OR27_AUDIT_ANCLA_REMOTA=gcs` (lo fija la configuración operativa; las pruebas no la leen).
- No bloqueante: publicar corre en un hilo aparte y con intervalo mínimo; sin red la tarea continúa y el retraso queda
  visible en `/api/salud`.
- Sin red, el veredicto es `no_disponible`, nunca `verificada`.
- Plazo, prefijo e intervalo viven en `inventario/precios_modelos.json` (`ancla_auditoria_gcs`).
"""
from __future__ import annotations

import hmac
import json
import os
import threading
import time
from pathlib import Path

from . import cumplimiento

_LOCK = threading.Lock()
_ultimo_intento = 0.0
_hilo: threading.Thread | None = None


def activa() -> bool:
    return (os.getenv("OR27_AUDIT_ANCLA_REMOTA") or "").strip().casefold() == "gcs"


def parametros() -> dict:
    from . import finops

    cat = finops.cargar_catalogo_precios()
    cfg = cat.get("ancla_auditoria_gcs")
    if not isinstance(cfg, dict):
        raise RuntimeError("Falta ancla_auditoria_gcs en inventario/precios_modelos.json.")
    return cfg


def _instalacion() -> str:
    """Identificador estable de la instalación derivado de la llave (no la revela)."""
    return cumplimiento._mac("anchors-remote-installation-v1")[:16]


def _prefijo_objetos() -> str:
    return f"{str(parametros()['prefijo']).strip('/')}/{_instalacion()}/"


def _ruta_estado() -> Path:
    return cumplimiento._ruta_anclas_auditoria().with_suffix(".remoto")


class AlmacenGCS:
    """Acceso mínimo a GCS: crear sin sobrescribir, listar y leer."""

    def __init__(self):
        from google.cloud import storage

        from . import seguridad_gcp

        cfg = seguridad_gcp.cargar_config_gcp()
        self.nombre_bucket = f"{parametros()['bucket_prefijo']}-{cfg.project_number}"
        self._bucket = storage.Client(project=cfg.project_id, credentials=seguridad_gcp.credenciales_gcp()).bucket(self.nombre_bucket)

    def crear(self, nombre: str, datos: bytes) -> bool:
        from google.api_core import exceptions as gexc

        try:
            self._bucket.blob(nombre).upload_from_string(datos, content_type="application/json", if_generation_match=0, timeout=30)
            return True
        except gexc.PreconditionFailed:
            return False

    def listar(self, prefijo: str) -> list[str]:
        return [b.name for b in self._bucket.list_blobs(prefix=prefijo, timeout=30)]

    def leer(self, nombre: str) -> bytes:
        return self._bucket.blob(nombre).download_as_bytes(timeout=30)


def _leer_estado() -> dict:
    try:
        d = json.loads(_ruta_estado().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def publicar(almacen=None) -> dict:
    """Publica el documento local de anclas como punto de control inmutable. Idempotente por contador `n`."""
    doc, estado_doc = cumplimiento._leer_documento_anclas()
    if estado_doc != "ok":
        return {"publicado": False, "motivo": f"documento_local:{estado_doc}"}
    n = int(doc.get("n") or 0)
    if n <= 0:
        return {"publicado": False, "motivo": "sin_anclas"}
    almacen = almacen or AlmacenGCS()
    nombre = f"{_prefijo_objetos()}{n:012d}.json"
    cuerpo = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    creado = almacen.crear(nombre, cuerpo)
    if not creado and almacen.leer(nombre) != cuerpo:
        # Ya existe un punto con este contador y otro contenido: la historia local se bifurcó respecto de la remota
        return {"publicado": False, "motivo": "PUNTO_REMOTO_DISTINTO_CON_EL_MISMO_CONTADOR", "n": n, "objeto": nombre}
    ruta = _ruta_estado()
    tmp = ruta.with_suffix(".remoto.tmp")
    tmp.write_text(json.dumps({"n": n, "ts": round(time.time(), 3)}), encoding="utf-8")
    os.replace(tmp, ruta)
    return {"publicado": True, "nuevo": creado, "n": n, "objeto": nombre}


def programar_publicacion() -> bool:
    """Llamado tras cada cambio del documento local. Lanza como mucho una publicación por intervalo, en segundo plano."""
    global _ultimo_intento, _hilo
    if not activa():
        return False
    ahora = time.monotonic()
    with _LOCK:
        if _hilo is not None and _hilo.is_alive():
            return False
        try:
            intervalo = float(parametros()["intervalo_minimo_s"])
        except Exception:
            return False
        if _ultimo_intento and ahora - _ultimo_intento < intervalo:
            return False
        _ultimo_intento = ahora

        def _run():
            try:
                publicar()
            except Exception:
                # Sin red o sin permiso: el retraso queda visible en estado_salud(); la tarea no se detiene
                pass

        _hilo = threading.Thread(target=_run, name="or27-ancla-remota", daemon=True)
        _hilo.start()
    return True


def estado_salud() -> dict:
    """Sin red: cuánto lleva de retraso la publicación respecto del documento local."""
    if not activa():
        return {"activa": False}
    doc, estado_doc = cumplimiento._leer_documento_anclas()
    est = _leer_estado()
    n_local, n_pub = int(doc.get("n") or 0), int(est.get("n") or 0)
    return {
        "activa": True,
        "documento_local": estado_doc,
        "n_local": n_local,
        "n_publicado": n_pub,
        "retraso_cambios": max(0, n_local - n_pub),
        "segundos_desde_publicacion": round(time.time() - float(est["ts"]), 1) if est.get("ts") else None,
    }


def verificar(almacen=None) -> dict:
    """Compara el estado local (documento de anclas y cadenas) contra el último punto de control remoto."""
    if not activa() and almacen is None:
        return {"ancla_remota": "desactivada"}
    try:
        almacen = almacen or AlmacenGCS()
        nombres = sorted(n for n in almacen.listar(_prefijo_objetos()) if n.endswith(".json"))
        if not nombres:
            return {"ancla_remota": "sin_punto_remoto"}
        remoto = json.loads(almacen.leer(nombres[-1]).decode("utf-8"))
    except Exception as exc:
        return {"ancla_remota": "no_disponible", "detalle": type(exc).__name__}
    if not isinstance(remoto, dict) or not hmac.compare_digest(str(remoto.get("raiz") or ""), cumplimiento._raiz_documento_anclas(remoto)):
        return {"ancla_remota": "PUNTO_REMOTO_CON_FIRMA_INVALIDA", "objeto": nombres[-1]}
    local, estado_doc = cumplimiento._leer_documento_anclas()
    n_remoto, n_local = int(remoto.get("n") or 0), int(local.get("n") or 0)
    hallazgos: list[dict] = []
    if estado_doc != "ok":
        hallazgos.append({"motivo": f"DOCUMENTO_LOCAL_{estado_doc}".upper()})
    if n_local < n_remoto:
        hallazgos.append({"motivo": "ANCLAS_LOCALES_RETROCEDIDAS_RESPECTO_DE_LA_REMOTA", "n_local": n_local, "n_remoto": n_remoto})
    if remoto.get("legado_corte") is not None and local.get("legado_corte") != remoto.get("legado_corte"):
        hallazgos.append({"motivo": "CORTE_DE_LEGADO_DISTINTO_DEL_REMOTO"})
    for tid, sello in (remoto.get("legado") or {}).items():
        mio = (local.get("legado") or {}).get(tid) or {}
        if mio.get("digest") != sello.get("digest") or mio.get("hasta_seq") != sello.get("hasta_seq"):
            hallazgos.append({"motivo": "SELLO_DE_LEGADO_DISTINTO_DEL_REMOTO", "task_id": tid})
    for tid, ancla in (remoto.get("anclas") or {}).items():
        mia = (local.get("anclas") or {}).get(tid)
        if not isinstance(mia, dict) or int(mia.get("count") or 0) < int(ancla.get("count") or 0):
            hallazgos.append({"motivo": "CADENA_MAS_CORTA_QUE_EL_PUNTO_REMOTO", "task_id": tid})
            continue
        # La fila que era punta cuando se publicó el punto debe seguir ahí con el mismo sello
        fila = next((f for f in cumplimiento._filas_event_log(tid) if int(f["seq"]) == int(ancla["last_seq"])), None)
        if fila is None or str(fila.get("entry_hash") or "") != str(ancla.get("tip_hash") or ""):
            hallazgos.append({"motivo": "PUNTA_REMOTA_NO_COINCIDE_CON_LA_CADENA", "task_id": tid, "seq": ancla.get("last_seq")})
    return {
        "ancla_remota": "verificada" if not hallazgos else "DIVERGENCIA",
        "objeto": nombres[-1],
        "puntos_remotos": len(nombres),
        "n_remoto": n_remoto,
        "n_local": n_local,
        "tareas_cubiertas": len(remoto.get("anclas") or {}),
        "cambios_locales_sin_publicar": max(0, n_local - n_remoto),
        "hallazgos": hallazgos,
    }
