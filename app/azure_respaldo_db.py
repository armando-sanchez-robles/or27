"""Respaldo consistente de las bases SQLite de OR27 hacia local o Azure Blob Storage."""
import argparse
import gzip
import hashlib
import json
import shutil
import sqlite3
import tempfile
import time
from pathlib import Path

from . import estado, seguridad_azure

BASES = ("orquestador.sqlite", "memoria.sqlite")
CONTENEDOR_DEFECTO = "respaldos-db"


def _sha256_archivo(ruta: Path) -> str:
    digest = hashlib.sha256()
    with ruta.open("rb") as handle:
        while chunk := handle.read(65536):
            digest.update(chunk)
    return digest.hexdigest()


def respaldar_sqlite_gzip(origen: Path, destino_gz: Path) -> dict:
    """Genera una copia online consistente con sqlite3.backup y la comprime en gzip."""
    if not origen.is_file():
        return {"archivo": origen.name, "omitido": True, "motivo": "no_existe"}
    destino_gz.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="or27-backup-") as tmp:
        copia = Path(tmp) / origen.name
        src = sqlite3.connect(origen, timeout=30)
        dst = sqlite3.connect(copia)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        sha_sqlite = _sha256_archivo(copia)
        tam_sqlite = copia.stat().st_size
        tmp_gz = destino_gz.with_suffix(destino_gz.suffix + ".tmp")
        try:
            with copia.open("rb") as entrada, gzip.open(tmp_gz, "wb", compresslevel=6) as salida:
                shutil.copyfileobj(entrada, salida)
            tmp_gz.replace(destino_gz)
        finally:
            tmp_gz.unlink(missing_ok=True)
    return {
        "archivo": origen.name,
        "omitido": False,
        "sqlite_bytes": tam_sqlite,
        "sqlite_sha256": sha_sqlite,
        "gzip_archivo": destino_gz.name,
        "gzip_bytes": destino_gz.stat().st_size,
        "gzip_sha256": _sha256_archivo(destino_gz),
    }


def crear_respaldo_local(destino_dir: Path | None = None, bases=BASES) -> dict:
    marca = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    raiz_destino = (destino_dir or (estado.BASE / "respaldos" / "db")) / marca
    raiz_destino.mkdir(parents=True, exist_ok=True)
    entradas = []
    for nombre in bases:
        origen = estado.DB.parent / nombre
        destino_gz = raiz_destino / f"{nombre}.gz"
        entradas.append(respaldar_sqlite_gzip(origen, destino_gz))
    manifiesto = {
        "version": 1,
        "marca_utc": marca,
        "directorio": str(raiz_destino),
        "bases": entradas,
    }
    ruta_manifiesto = raiz_destino / "manifiesto.json"
    ruta_manifiesto.write_text(json.dumps(manifiesto, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifiesto


def _cargar_config_azure() -> dict:
    ruta = estado.BASE / "datos" / "azure-recursos.json"
    if not ruta.is_file():
        raise FileNotFoundError(f"No se encontró la configuración Azure: {ruta}")
    return json.loads(ruta.read_text(encoding="utf-8"))


def subir_a_azure(manifiesto: dict, contenedor: str = CONTENEDOR_DEFECTO) -> dict:
    """Sube los archivos comprimidos y el manifiesto a un contenedor privado en Azure Blob Storage."""
    from azure.core.exceptions import ResourceExistsError
    from azure.identity import ClientSecretCredential
    from azure.storage.blob import BlobServiceClient

    config = _cargar_config_azure()
    secreto = seguridad_azure.cargar_secreto()
    cred = ClientSecretCredential(
        tenant_id=secreto["tenantId"],
        client_id=secreto["clientId"],
        client_secret=secreto["clientSecret"],
    )
    url = f"https://{config['storage_account']}.blob.core.windows.net"
    cliente = BlobServiceClient(account_url=url, credential=cred)
    contenedor_cli = cliente.get_container_client(contenedor)
    try:
        contenedor_cli.create_container()
    except ResourceExistsError:
        pass
    raiz = Path(manifiesto["directorio"])
    prefijo = f"sqlite/{manifiesto['marca_utc']}/"
    subidos = []
    for item in manifiesto["bases"]:
        if item.get("omitido"):
            continue
        archivo = raiz / item["gzip_archivo"]
        blob_name = prefijo + archivo.name
        with archivo.open("rb") as handle:
            contenedor_cli.upload_blob(name=blob_name, data=handle, overwrite=True)
        subidos.append({"blob": blob_name, "sha256": item["gzip_sha256"], "bytes": item["gzip_bytes"]})
    manifiesto_blob = prefijo + "manifiesto.json"
    datos_manifiesto = (raiz / "manifiesto.json").read_bytes()
    contenedor_cli.upload_blob(name=manifiesto_blob, data=datos_manifiesto, overwrite=True)
    return {
        "storage_account": config["storage_account"],
        "contenedor": contenedor,
        "prefijo": prefijo,
        "manifiesto": manifiesto_blob,
        "subidos": subidos,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Respaldo consistente de SQLite de OR27.")
    parser.add_argument("--destino", type=Path, default=None, help="Directorio destino local.")
    parser.add_argument("--subir-azure", action="store_true", help="Subir respaldo a Azure Blob Storage.")
    parser.add_argument("--contenedor", default=CONTENEDOR_DEFECTO, help="Contenedor privado en Azure Blob.")
    args = parser.parse_args(argv)
    manifiesto = crear_respaldo_local(args.destino)
    resultado = {"local": manifiesto}
    if args.subir_azure:
        resultado["azure"] = subir_a_azure(manifiesto, contenedor=args.contenedor)
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
