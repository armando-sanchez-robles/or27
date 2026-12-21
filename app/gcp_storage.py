"""Almacenamiento verificado por SHA-256 en Google Cloud Storage (gs://) y bóveda opcional en Google Drive (30 TB)."""
from datetime import timedelta
import hashlib
from pathlib import Path
import tempfile

from . import seguridad_gcp


def sha256_streaming(ruta: Path) -> str:
    digest = hashlib.sha256()
    with Path(ruta).open("rb") as handle:
        while bloque := handle.read(65536):
            digest.update(bloque)
    return digest.hexdigest()


def _cliente_gcs():
    from google.cloud import storage

    cfg = seguridad_gcp.cargar_config_gcp()
    creds = seguridad_gcp.credenciales_gcp()
    return storage.Client(project=cfg.project_id, credentials=creds), cfg


def subir_artefacto(origen: Path, blob_name: str, content_type: str = "application/octet-stream") -> dict:
    ruta = Path(origen)
    if not ruta.is_file():
        raise FileNotFoundError(f"No existe el archivo a subir: {ruta}")
    esperado = sha256_streaming(ruta)
    tam = ruta.stat().st_size
    cliente, cfg = _cliente_gcs()
    bucket = cliente.bucket(cfg.bucket)
    blob = bucket.blob(blob_name)
    blob.metadata = {"sha256": esperado}
    blob.upload_from_filename(str(ruta), content_type=content_type)
    return {
        "bucket": cfg.bucket,
        "blob": blob_name,
        "gs_uri": f"gs://{cfg.bucket}/{blob_name}",
        "bytes": tam,
        "sha256": esperado,
    }


def descargar_artefacto(blob_name: str, destino: Path, sha256_esperado: str = "") -> dict:
    cliente, cfg = _cliente_gcs()
    bucket = cliente.bucket(cfg.bucket)
    blob = bucket.blob(blob_name)
    blob.reload()
    esperado = sha256_esperado or (blob.metadata or {}).get("sha256", "")
    ruta_destino = Path(destino)
    ruta_destino.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=ruta_destino.parent, prefix="gcs-", delete=False) as tmp:
        ruta_tmp = Path(tmp.name)
    try:
        blob.download_to_filename(str(ruta_tmp))
        real = sha256_streaming(ruta_tmp)
        if esperado and real != esperado:
            raise ValueError(f"Integridad SHA-256 fallida al descargar {blob_name}: {real} != {esperado}")
        ruta_tmp.replace(ruta_destino)
    finally:
        ruta_tmp.unlink(missing_ok=True)
    return {"bucket": cfg.bucket, "blob": blob_name, "bytes": ruta_destino.stat().st_size, "sha256": real}


def url_firmada_v4(blob_name: str, metodo: str = "GET", minutos: int = 15, content_type: str | None = None) -> str:
    if metodo not in ("GET", "PUT"):
        raise ValueError("El método de URL firmada debe ser GET o PUT.")
    if not 1 <= minutos <= 60:
        raise ValueError("La vigencia de la URL firmada debe estar entre 1 y 60 minutos.")
    cliente, cfg = _cliente_gcs()
    blob = cliente.bucket(cfg.bucket).blob(blob_name)
    kwargs = {"version": "v4", "expiration": timedelta(minutes=minutos), "method": metodo}
    if content_type:
        kwargs["content_type"] = content_type
    return blob.generate_signed_url(**kwargs)


def archivar_en_drive_30tb(origen: Path, nombre_remoto: str, credenciales_oauth, carpeta_id: str = "") -> dict:
    """Archiva un respaldo o entregable histórico en Google Drive (bóveda 30 TB de Google AI Ultra)."""
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    ruta = Path(origen)
    sha = sha256_streaming(ruta)
    servicio = build("drive", "v3", credentials=credenciales_oauth, cache_discovery=False)
    meta = {"name": nombre_remoto, "appProperties": {"or27_sha256": sha}}
    if carpeta_id:
        meta["parents"] = [carpeta_id]
    media = MediaFileUpload(str(ruta), resumable=True)
    creado = servicio.files().create(body=meta, media_body=media, fields="id,name,size,webViewLink").execute()
    return {"drive_id": creado["id"], "name": creado["name"], "sha256": sha, "webViewLink": creado.get("webViewLink", "")}
