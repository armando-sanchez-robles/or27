"""Sincronización atómica de SQLite en Google Cloud Storage (`gs://`) y aislamiento fuera de OneDrive (`E1` · `ADR-048`).

Garantías operativas y de integridad:
1. Aislamiento automático fuera de OneDrive: cuando el workspace reside bajo una carpeta sincronizada por OneDrive
   (y no hay `OR27_DATA_DIR` ni `OR27_WORKDIR` temporal), el directorio activo de trabajo SQLite WAL
   se ubica en `%LOCALAPPDATA%\\OR27\\datos` (o `OR27_DATA_DIR`), migrando en caliente `orquestador.sqlite` y
   `memoria.sqlite` mediante la API nativa `sqlite3.Connection.backup()`.
2. Persistencia de SQLite en Google Cloud Storage (`gs://<bucket>/sqlite-sync/<db>.sqlite`):
   - `respaldar_sqlite_a_gcs`: genera primero una instantánea consistente de archivo único (`journal_mode=DELETE`,
     sin sidecars `-wal`/`-shm`) mediante `sqlite3.Connection.backup()`, valida `PRAGMA quick_check`, calcula
     `SHA-256` en streaming y sube con bloqueo optimista CAS (`if_generation_match`) para impedir sobrescrituras ciegas.
   - `sincronizar_sqlite_desde_gcs`: descarga a un archivo temporal, verifica `SHA-256` contra metadatos del objeto y
     ejecuta `PRAGMA quick_check` *fail-closed* antes de restaurar sobre la base local sin corromper sesiones activas.
3. Auditoría de riesgos OneDrive (`inspeccionar_riesgos_onedrive`): alerta si existen archivos `.env`/`.env.local` o
   sidecars `.sqlite-wal`/`.sqlite-shm` expuestos a sincronización con conflicto de archivos en la nube personal.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import socket
import sqlite3
import sys
import tempfile
import time
from typing import Any

_LOG = logging.getLogger("or27.almacen")

BASES_SQLITE_CANONICAS: tuple[str, ...] = ("orquestador.sqlite", "memoria.sqlite")
PREFIJO_GCS_DEFECTO = "sqlite-sync"


class ErrorSQLiteGCSSync(RuntimeError):
    """Error operativo durante el respaldo o restauración de SQLite contra Google Cloud Storage."""


class ErrorIntegridadSQLiteGCS(ErrorSQLiteGCSSync):
    """Fallo *fail-closed* de `SHA-256` o `PRAGMA quick_check` al inspeccionar una imagen SQLite."""


class ConflictoSincronizacionGCS(ErrorSQLiteGCSSync):
    """Conflicto CAS (`HTTP 412 Precondition Failed` / `if_generation_match`) al subir a Google Cloud Storage."""


def sha256_archivo(ruta: Path) -> str:
    h = hashlib.sha256()
    with Path(ruta).open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


def es_ruta_onedrive(ruta: Path) -> bool:
    """Detecta si una ruta se encuentra dentro de una jerarquía sincronizada por Microsoft OneDrive."""
    try:
        resuelta = Path(ruta).resolve()
    except OSError:
        resuelta = Path(ruta)
    partes_norm = {p.casefold() for p in resuelta.parts}
    if any(p == "onedrive" or p.startswith("onedrive -") or p.startswith("onedrive_") for p in partes_norm):
        return True
    for var_env in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        raiz_od = (os.getenv(var_env) or "").strip()
        if raiz_od:
            try:
                resuelta.relative_to(Path(raiz_od).resolve())
                return True
            except (ValueError, OSError):
                continue
    return False


def _directorio_escribible(carpeta: Path) -> bool:
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        sonda = carpeta / f".or27-probe-{os.getpid()}.tmp"
        sonda.write_bytes(b"ok")
        sonda.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def verificar_integridad_sqlite(ruta_sqlite: Path) -> tuple[bool, str]:
    """Ejecuta `PRAGMA quick_check` de solo lectura sobre un archivo SQLite."""
    p = Path(ruta_sqlite)
    if not p.is_file() or p.stat().st_size < 100:
        return False, "Archivo SQLite inexistente o truncado (<100 bytes)."
    try:
        with p.open("rb") as fh:
            cabecera = fh.read(16)
        if cabecera != b"SQLite format 3\x00":
            return False, "Cabecera mágica SQLite format 3 inválida."
        conn = sqlite3.connect(str(p), timeout=10)
        try:
            filas = conn.execute("PRAGMA quick_check").fetchall()
        finally:
            conn.close()
        mensajes = [str(r[0]) for r in filas if r]
        if mensajes == ["ok"]:
            return True, "ok"
        return False, "; ".join(mensajes[:5]) or "PRAGMA quick_check vacío"
    except (sqlite3.Error, OSError) as exc:
        return False, str(exc)


def copiar_sqlite_consistente(origen: Path, destino: Path, *, journal_delete: bool = True) -> dict[str, Any]:
    """Crea una copia consistente en caliente usando `sqlite3.Connection.backup()` (segura con WAL activo)."""
    src_path = Path(origen)
    dst_path = Path(destino)
    if not src_path.is_file():
        raise FileNotFoundError(f"No existe la base SQLite de origen: {src_path}")
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=dst_path.parent,
        prefix=f".{dst_path.stem}-bkp-",
        suffix=".sqlite",
        delete=False,
    ) as tmp:
        tmp_path = Path(tmp.name)
    try:
        src_conn = sqlite3.connect(str(src_path), timeout=15)
        dst_conn = sqlite3.connect(str(tmp_path), timeout=15)
        try:
            src_conn.backup(dst_conn)
            if journal_delete:
                dst_conn.execute("PRAGMA journal_mode=DELETE")
            dst_conn.commit()
        finally:
            dst_conn.close()
            src_conn.close()
        ok_int, detalle_int = verificar_integridad_sqlite(tmp_path)
        if not ok_int:
            raise ErrorIntegridadSQLiteGCS(f"Instantánea SQLite inválida tras backup(): {detalle_int}")
        digest = sha256_archivo(tmp_path)
        tam = tmp_path.stat().st_size
        os.replace(tmp_path, dst_path)
    finally:
        tmp_path.unlink(missing_ok=True)
        Path(str(tmp_path) + "-wal").unlink(missing_ok=True)
        Path(str(tmp_path) + "-shm").unlink(missing_ok=True)
    return {
        "origen": str(src_path),
        "destino": str(dst_path),
        "bytes": tam,
        "sha256": digest,
    }


def migrar_bases_fuera_de_onedrive(origen_datos_dir: Path, destino_datos_dir: Path) -> dict[str, Any]:
    """Migra de forma idempotente `orquestador.sqlite` y `memoria.sqlite` hacia `destino_datos_dir`."""
    orig = Path(origen_datos_dir)
    dest = Path(destino_datos_dir)
    dest.mkdir(parents=True, exist_ok=True)
    migradas: list[dict[str, Any]] = []
    omitidas: list[str] = []
    for nombre in BASES_SQLITE_CANONICAS:
        f_orig = orig / nombre
        f_dest = dest / nombre
        if f_dest.is_file() and f_dest.stat().st_size >= 100:
            omitidas.append(nombre)
            continue
        if f_orig.is_file() and f_orig.stat().st_size >= 100:
            migradas.append(copiar_sqlite_consistente(f_orig, f_dest, journal_delete=False))
    return {
        "origen_dir": str(orig),
        "destino_dir": str(dest),
        "migradas": migradas,
        "omitidas_ya_existentes": omitidas,
    }


class DirectorioDatosNoDisponible(RuntimeError):
    """No hay dónde poner la base SQLite sin caer dentro de OneDrive."""


# Resultado del último pull y del último push de esta ejecución, para `/api/salud`.
ULTIMO_SYNC: dict[str, dict] = {}


def ejecutar_registrando(operacion: str, funcion, *args) -> bool:
    """Ejecuta un pull o un push y deja constancia del resultado en vez de tragarse el error (I16-5.2)."""
    try:
        funcion(*args)
    except Exception as exc:
        ULTIMO_SYNC[operacion] = {"ok": False, "ts": time.time(), "error": f"{type(exc).__name__}: {exc}"[:300]}
        _LOG.error("Sincronización SQLite con GCS (%s) falló: %s: %s", operacion, type(exc).__name__, exc)
        return False
    ULTIMO_SYNC[operacion] = {"ok": True, "ts": time.time(), "error": ""}
    return True


def resolver_directorio_datos_sqlite(
    base_workdir: Path,
    *,
    permitir_migracion_auto: bool = True,
) -> Path:
    """Resuelve la carpeta local activa de SQLite, sacándola de OneDrive hacia `%LOCALAPPDATA%\\OR27\\datos`."""
    override = (os.getenv("OR27_DATA_DIR") or "").strip()
    if override:
        ruta_ov = Path(override).expanduser().resolve()
        ruta_ov.mkdir(parents=True, exist_ok=True)
        return ruta_ov

    base = Path(base_workdir).resolve()

    workdir_env = (os.getenv("OR27_WORKDIR") or "").strip()
    if workdir_env and not es_ruta_onedrive(Path(workdir_env)):
        return base / "datos"

    if es_ruta_onedrive(base) and os.name == "nt" and os.getenv("LOCALAPPDATA"):
        candidato = (Path(os.environ["LOCALAPPDATA"]) / "OR27" / "datos").resolve()
        if _directorio_escribible(candidato):
            if permitir_migracion_auto:
                try:
                    migrar_bases_fuera_de_onedrive(base / "datos", candidato)
                except Exception as exc:
                    # La migración es una ayuda; si falla se sigue con el destino, pero queda dicho.
                    _LOG.warning("No se pudo migrar SQLite de %s a %s: %s: %s", base / "datos", candidato, type(exc).__name__, exc)
            return candidato

    if es_ruta_onedrive(base) and os.name == "nt":
        # I16-5.1: antes se caía en silencio a `<repo>\datos`, dentro de OneDrive, y nacía una segunda base vacía.
        raise DirectorioDatosNoDisponible(
            "El workspace está dentro de OneDrive y no hay un directorio de datos utilizable fuera de él "
            "(%LOCALAPPDATA%\\OR27\\datos no existe o no se puede escribir). Define OR27_DATA_DIR con una ruta "
            "local fuera de OneDrive."
        )
    return base / "datos"


def _resolver_cliente_y_bucket_gcs(cliente_gcs=None, bucket_name: str = ""):
    if cliente_gcs is not None:
        b_name = (bucket_name or os.getenv("OR27_SQLITE_GCS_BUCKET") or "or27-sqlite-sync").strip()
        return cliente_gcs, b_name
    from .. import gcp_storage

    cli, cfg = gcp_storage._cliente_gcs()
    b_name = (bucket_name or os.getenv("OR27_SQLITE_GCS_BUCKET") or cfg.bucket).strip()
    if not b_name:
        raise ErrorSQLiteGCSSync("No hay bucket de Google Cloud Storage configurado para sqlite-sync.")
    return cli, b_name


def respaldar_sqlite_a_gcs(
    ruta_sqlite: Path,
    *,
    blob_prefix: str = PREFIJO_GCS_DEFECTO,
    expected_generation: int | None = None,
    cliente_gcs=None,
    bucket_name: str = "",
) -> dict[str, Any]:
    """Toma un hot-snapshot consistente de `ruta_sqlite` y lo sube a `gs://<bucket>/<blob_prefix>/<nombre>` con CAS."""
    origen = Path(ruta_sqlite)
    if not origen.is_file():
        raise FileNotFoundError(f"No existe el archivo SQLite a respaldar en GCS: {origen}")

    cli, b_name = _resolver_cliente_y_bucket_gcs(cliente_gcs=cliente_gcs, bucket_name=bucket_name)
    pref = (blob_prefix or os.getenv("OR27_SQLITE_GCS_PREFIX") or PREFIJO_GCS_DEFECTO).strip("/")
    blob_name = f"{pref}/{origen.name}"

    with tempfile.TemporaryDirectory(prefix="or27-sqlite-gcs-up-") as tmp_dir:
        snap_path = Path(tmp_dir) / origen.name
        info_snap = copiar_sqlite_consistente(origen, snap_path, journal_delete=True)
        bucket = cli.bucket(b_name)
        blob = bucket.blob(blob_name)
        ahora_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        blob.metadata = {
            "sha256": info_snap["sha256"],
            "bytes": str(info_snap["bytes"]),
            "updated_at": ahora_iso,
            "hostname": socket.gethostname()[:64],
            "or27_format": "sqlite3-hot-backup-v1",
        }
        upload_kwargs: dict[str, Any] = {"content_type": "application/vnd.sqlite3"}
        if expected_generation is not None:
            upload_kwargs["if_generation_match"] = int(expected_generation)
        try:
            blob.upload_from_filename(str(snap_path), **upload_kwargs)
        except Exception as exc:
            codigo_http = getattr(exc, "code", None)
            msg_exc = str(exc)
            if codigo_http == 412 or "412" in msg_exc or "Precondition" in msg_exc:
                raise ConflictoSincronizacionGCS(
                    f"Conflicto CAS (if_generation_match={expected_generation}) al subir {blob_name} a gs://{b_name}."
                ) from exc
            raise ErrorSQLiteGCSSync(f"Fallo subiendo {blob_name} a gs://{b_name}: {msg_exc[:240]}") from exc

    return {
        "ok": True,
        "bucket": b_name,
        "blob": blob_name,
        "gs_uri": f"gs://{b_name}/{blob_name}",
        "sha256": info_snap["sha256"],
        "bytes": info_snap["bytes"],
        "generation": getattr(blob, "generation", None),
        "updated_at": ahora_iso,
    }


def sincronizar_sqlite_desde_gcs(
    destino_sqlite: Path,
    *,
    blob_prefix: str = PREFIJO_GCS_DEFECTO,
    si_no_existe_remoto_ok: bool = True,
    cliente_gcs=None,
    bucket_name: str = "",
) -> dict[str, Any]:
    """Descarga `gs://<bucket>/<blob_prefix>/<nombre>`, verifica SHA-256 + `PRAGMA quick_check` y restaura en caliente."""
    destino = Path(destino_sqlite)
    cli, b_name = _resolver_cliente_y_bucket_gcs(cliente_gcs=cliente_gcs, bucket_name=bucket_name)
    pref = (blob_prefix or os.getenv("OR27_SQLITE_GCS_PREFIX") or PREFIJO_GCS_DEFECTO).strip("/")
    blob_name = f"{pref}/{destino.name}"

    bucket = cli.bucket(b_name)
    blob = bucket.blob(blob_name)
    if hasattr(blob, "exists") and not blob.exists():
        if si_no_existe_remoto_ok:
            return {
                "ok": True,
                "descargado": False,
                "motivo": "objeto_remoto_inexistente",
                "gs_uri": f"gs://{b_name}/{blob_name}",
            }
        raise FileNotFoundError(f"No existe respaldo remoto en gs://{b_name}/{blob_name}")

    if hasattr(blob, "reload"):
        blob.reload()
    esperado_sha = str((getattr(blob, "metadata", None) or {}).get("sha256") or "").strip().casefold()

    destino.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="or27-sqlite-gcs-down-") as tmp_dir:
        descargado_tmp = Path(tmp_dir) / destino.name
        blob.download_to_filename(str(descargado_tmp))
        real_sha = sha256_archivo(descargado_tmp).casefold()
        if esperado_sha and real_sha != esperado_sha:
            raise ErrorIntegridadSQLiteGCS(
                f"Integridad SHA-256 rechazada (fail-closed) al descargar gs://{b_name}/{blob_name}: "
                f"real={real_sha} != esperado={esperado_sha}"
            )
        ok_int, detalle_int = verificar_integridad_sqlite(descargado_tmp)
        if not ok_int:
            raise ErrorIntegridadSQLiteGCS(
                f"Imagen SQLite descargada de gs://{b_name}/{blob_name} falló PRAGMA quick_check: {detalle_int}"
            )
        # Restauración consistente mediante backup API sobre la base destino (segura aunque exista WAL local)
        src_conn = sqlite3.connect(str(descargado_tmp), timeout=15)
        dst_conn = sqlite3.connect(str(destino), timeout=15)
        try:
            src_conn.backup(dst_conn)
            dst_conn.commit()
        finally:
            dst_conn.close()
            src_conn.close()

    return {
        "ok": True,
        "descargado": True,
        "bucket": b_name,
        "blob": blob_name,
        "gs_uri": f"gs://{b_name}/{blob_name}",
        "sha256": real_sha,
        "bytes": destino.stat().st_size,
        "generation": getattr(blob, "generation", None),
    }


def respaldar_todos_a_gcs(
    directorio_datos: Path,
    *,
    blob_prefix: str = PREFIJO_GCS_DEFECTO,
    cliente_gcs=None,
    bucket_name: str = "",
) -> dict[str, Any]:
    """Respalda todas las bases SQLite canónicas presentes en `directorio_datos` hacia Google Cloud Storage."""
    base_dir = Path(directorio_datos)
    resultados: list[dict[str, Any]] = []
    for nombre in BASES_SQLITE_CANONICAS:
        f_db = base_dir / nombre
        if f_db.is_file() and f_db.stat().st_size >= 100:
            resultados.append(
                respaldar_sqlite_a_gcs(
                    f_db,
                    blob_prefix=blob_prefix,
                    cliente_gcs=cliente_gcs,
                    bucket_name=bucket_name,
                )
            )
    return {"ok": True, "respaldadas": len(resultados), "archivos": resultados}


def sincronizar_todos_desde_gcs(
    directorio_datos: Path,
    *,
    blob_prefix: str = PREFIJO_GCS_DEFECTO,
    cliente_gcs=None,
    bucket_name: str = "",
) -> dict[str, Any]:
    """Restaura desde Google Cloud Storage las bases SQLite canónicas hacia `directorio_datos`."""
    base_dir = Path(directorio_datos)
    base_dir.mkdir(parents=True, exist_ok=True)
    resultados: list[dict[str, Any]] = []
    for nombre in BASES_SQLITE_CANONICAS:
        resultados.append(
            sincronizar_sqlite_desde_gcs(
                base_dir / nombre,
                blob_prefix=blob_prefix,
                si_no_existe_remoto_ok=True,
                cliente_gcs=cliente_gcs,
                bucket_name=bucket_name,
            )
        )
    return {
        "ok": True,
        "descargadas": sum(1 for r in resultados if r.get("descargado")),
        "archivos": resultados,
    }


def inspeccionar_riesgos_onedrive(raiz_workspace: Path, ruta_db_activa: Path) -> dict[str, Any]:
    """Detecta archivos `.env*` o sidecars `.sqlite-wal`/`.sqlite-shm` expuestos a sincronización OneDrive."""
    ws = Path(raiz_workspace).resolve()
    db_act = Path(ruta_db_activa).resolve()
    ws_en_od = es_ruta_onedrive(ws)
    db_en_od = es_ruta_onedrive(db_act)

    secretos_en_onedrive: list[str] = []
    wal_en_onedrive: list[str] = []
    advertencias: list[str] = []

    if ws_en_od:
        for candidato_env in (".env", ".env.local", ".env.production", ".env.development"):
            p_env = ws / candidato_env
            if p_env.is_file():
                secretos_en_onedrive.append(candidato_env)
        datos_ws = ws / "datos"
        if datos_ws.is_dir():
            for p_wal in sorted(datos_ws.glob("*.sqlite-*")):
                if p_wal.name.endswith(("-wal", "-shm")):
                    wal_en_onedrive.append(f"datos/{p_wal.name}")

    if db_en_od:
        advertencias.append(
            "La base SQLite activa reside dentro de OneDrive; configura OR27_DATA_DIR fuera de OneDrive "
            "o usa %LOCALAPPDATA%\\OR27\\datos + OR27_SQLITE_GCS_SYNC=1 para evitar corrupción de WAL."
        )
    if wal_en_onedrive and not db_en_od:
        advertencias.append(
            f"Existen archivos residuales {', '.join(wal_en_onedrive)} en el árbol OneDrive del workspace; "
            "la base activa ya opera fuera de OneDrive."
        )
    if secretos_en_onedrive:
        advertencias.append(
            f"Se detectaron archivos {', '.join(secretos_en_onedrive)} dentro de OneDrive; "
            "muévelos a Secret Manager o almacén DPAPI local (%LOCALAPPDATA%\\OR27\\seguridad)."
        )

    return {
        "workspace_en_onedrive": ws_en_od,
        "sqlite_activo_en_onedrive": db_en_od,
        "directorio_sqlite_activo": str(db_act.parent),
        "archivos_secretos_en_onedrive": secretos_en_onedrive,
        "archivos_wal_residuales_en_onedrive": wal_en_onedrive,
        "advertencias": advertencias,
        "seguro": (not db_en_od) and (len(secretos_en_onedrive) == 0),
    }


def estado_sqlite_gcs_sync(raiz_workspace: Path, ruta_db_activa: Path) -> dict[str, Any]:
    """Resumen diagnóstico sin red para `/api/salud` y CLI `status`."""
    riesgos = inspeccionar_riesgos_onedrive(raiz_workspace, ruta_db_activa)
    sync_activo = (os.getenv("OR27_SQLITE_GCS_SYNC") or "").strip() == "1"
    pref = (os.getenv("OR27_SQLITE_GCS_PREFIX") or PREFIJO_GCS_DEFECTO).strip("/")
    bucket_cfg = (os.getenv("OR27_SQLITE_GCS_BUCKET") or "").strip()
    if not bucket_cfg:
        try:
            from .. import seguridad_gcp

            bucket_cfg = seguridad_gcp.cargar_config_gcp().bucket
        except Exception:
            bucket_cfg = ""
    return {
        **riesgos,
        "gcs_sync_habilitado": sync_activo,
        "gcs_bucket": bucket_cfg,
        "gcs_prefix": pref,
        "gs_uri_base": f"gs://{bucket_cfg}/{pref}/" if bucket_cfg else "",
        "ultimo_pull": dict(ULTIMO_SYNC.get("pull") or {}),
        "ultimo_push": dict(ULTIMO_SYNC.get("push") or {}),
    }


def main(argv: list[str] | None = None) -> int:
    from .. import estado as db

    parser = argparse.ArgumentParser(
        description="Sincronización atómica de SQLite de OR27 con Google Cloud Storage y migración fuera de OneDrive."
    )
    parser.add_argument(
        "accion",
        choices=("status", "push", "pull", "migrar-fuera-onedrive"),
        help="Operación a ejecutar.",
    )
    parser.add_argument("--bucket", default="", help="Bucket GCS opcional (por defecto usa gcp-recursos.json).")
    parser.add_argument("--prefix", default=PREFIJO_GCS_DEFECTO, help="Prefijo GCS (por defecto sqlite-sync).")
    parser.add_argument("--destino-local", default="", help="Directorio destino para migrar-fuera-onedrive.")
    args = parser.parse_args(argv)

    if args.accion == "status":
        print(json.dumps(estado_sqlite_gcs_sync(db.ROOT, db.DB), ensure_ascii=False, indent=2))
        return 0
    if args.accion == "migrar-fuera-onedrive":
        dest = (
            Path(args.destino_local).expanduser().resolve()
            if args.destino_local
            else (
                (Path(os.environ["LOCALAPPDATA"]) / "OR27" / "datos").resolve()
                if os.name == "nt" and os.getenv("LOCALAPPDATA")
                else (Path.home() / ".local" / "share" / "or27" / "datos").resolve()
            )
        )
        rep = migrar_bases_fuera_de_onedrive(db.ROOT / "datos", dest)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0
    if args.accion == "push":
        rep = respaldar_todos_a_gcs(db.DB.parent, blob_prefix=args.prefix, bucket_name=args.bucket)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0
    if args.accion == "pull":
        rep = sincronizar_todos_desde_gcs(db.DB.parent, blob_prefix=args.prefix, bucket_name=args.bucket)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
