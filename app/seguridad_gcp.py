"""Almacén DPAPI en memoria y configuración pública para el plano de control Google Cloud de OR27."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import tempfile

from . import estado
from .seguridad_azure import ErrorSeguridadAzure, desproteger, proteger, restringir_acl

PROYECTO_AUTORIZADO = "or27-lab-2026"
REGION_AUTORIZADA = "us-central1"
CAMPOS_SA = ("type", "project_id", "private_key_id", "private_key", "client_email", "token_uri")
SCOPES_DEFECTO = ("https://www.googleapis.com/auth/cloud-platform",)


class ErrorSeguridadGCP(ErrorSeguridadAzure):
    pass


@dataclass(frozen=True)
class ConfiguracionGCP:
    project_id: str
    project_number: str
    region: str
    bucket: str
    sql_instance: str
    sql_connection_name: str
    database: str
    control_sa: str
    runner_sa: str
    iam_db_user: str
    runner_image: str = ""
    cloud_run_job: str = ""


def ruta_secreto_gcp() -> Path:
    if os.name != "nt" or not os.getenv("LOCALAPPDATA"):
        raise ErrorSeguridadGCP("El almacén protegido requiere Windows y LOCALAPPDATA.")
    return Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "gcp-control-plane.dpapi"


def ruta_config_gcp() -> Path:
    base = Path(os.getenv("OR27_WORKDIR") or estado.BASE)
    return base / "datos" / "gcp-recursos.json"


def validar_info_sa(datos: dict) -> None:
    if not isinstance(datos, dict) or not set(CAMPOS_SA) <= datos.keys():
        raise ErrorSeguridadGCP("La credencial de Service Account de GCP está incompleta.")
    if datos.get("type") != "service_account":
        raise ErrorSeguridadGCP("La credencial de GCP debe ser de tipo service_account.")
    if not all(isinstance(datos[k], str) and datos[k].strip() for k in CAMPOS_SA):
        raise ErrorSeguridadGCP("La credencial de GCP contiene campos vacíos o inválidos.")
    if datos["project_id"] != PROYECTO_AUTORIZADO:
        raise ErrorSeguridadGCP("La credencial de GCP no pertenece al proyecto autorizado.")


def guardar_secreto_gcp(datos: dict, ruta: Path | None = None) -> None:
    validar_info_sa(datos)
    destino = Path(ruta) if ruta else ruta_secreto_gcp()
    destino.parent.mkdir(parents=True, exist_ok=True)
    restringir_acl(destino.parent)
    cifrado = proteger(json.dumps(datos, separators=(",", ":")).encode("utf-8"))
    temporal = None
    try:
        with tempfile.NamedTemporaryFile(dir=destino.parent, prefix="gcp-", delete=False) as archivo:
            temporal = Path(archivo.name)
            archivo.write(cifrado)
            archivo.flush()
            os.fsync(archivo.fileno())
        restringir_acl(temporal)
        os.replace(temporal, destino)
    finally:
        if temporal and temporal.exists():
            temporal.unlink()


def cargar_secreto_gcp(ruta: Path | None = None) -> dict:
    origen = Path(ruta) if ruta else ruta_secreto_gcp()
    try:
        datos = json.loads(desproteger(origen.read_bytes()).decode("utf-8"))
    except FileNotFoundError as exc:
        raise ErrorSeguridadGCP("El plano de control GCP todavía no tiene credencial DPAPI.") from exc
    except (OSError, UnicodeError, ValueError) as exc:
        raise ErrorSeguridadGCP("No se pudo descifrar la credencial protegida de GCP.") from exc
    validar_info_sa(datos)
    return datos


def credenciales_gcp(scopes=SCOPES_DEFECTO, ruta: Path | None = None):
    from google.oauth2 import service_account

    info = cargar_secreto_gcp(ruta)
    return service_account.Credentials.from_service_account_info(info, scopes=list(scopes))


def token_iam_gcp(ruta: Path | None = None) -> str:
    from google.auth.transport.requests import Request

    creds = credenciales_gcp(
        scopes=("https://www.googleapis.com/auth/sqlservice.login", "https://www.googleapis.com/auth/cloud-platform"),
        ruta=ruta,
    )
    creds.refresh(Request())
    if not creds.token:
        raise ErrorSeguridadGCP("No se pudo obtener un token OAuth IAM para Cloud SQL.")
    return creds.token


def guardar_config_gcp(datos: dict, ruta: Path | None = None) -> ConfiguracionGCP:
    cfg = validar_config_gcp(datos)
    destino = Path(ruta) if ruta else ruta_config_gcp()
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporal = destino.with_suffix(".tmp")
    temporal.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporal, destino)
    return cfg


def validar_config_gcp(datos: dict) -> ConfiguracionGCP:
    requeridos = (
        "project_id", "project_number", "region", "bucket", "sql_instance",
        "sql_connection_name", "database", "control_sa", "runner_sa", "iam_db_user",
    )
    try:
        kwargs = {k: datos[k] for k in requeridos}
        kwargs["runner_image"] = datos.get("runner_image", "")
        kwargs["cloud_run_job"] = datos.get("cloud_run_job", "")
        cfg = ConfiguracionGCP(**kwargs)
    except (KeyError, TypeError) as exc:
        raise ErrorSeguridadGCP("La configuración pública de GCP está incompleta.") from exc
    if cfg.project_id != PROYECTO_AUTORIZADO or cfg.region != REGION_AUTORIZADA:
        raise ErrorSeguridadGCP("La configuración de GCP apunta fuera del proyecto o región autorizados.")
    if not re.fullmatch(r"[0-9]{8,20}", cfg.project_number):
        raise ErrorSeguridadGCP("El número de proyecto GCP es inválido.")
    if not re.fullmatch(r"or27-[a-z0-9-]{3,55}", cfg.bucket):
        raise ErrorSeguridadGCP("El nombre del bucket GCS no cumple el esquema de OR27.")
    esperado_conn = f"{cfg.project_id}:{cfg.region}:{cfg.sql_instance}"
    if cfg.sql_connection_name != esperado_conn:
        raise ErrorSeguridadGCP("El identificador de conexión de Cloud SQL es inconsistente.")
    if cfg.runner_image and "@sha256:" not in cfg.runner_image:
        raise ErrorSeguridadGCP("La imagen del runner en GCP debe fijarse por digest inmutable @sha256.")
    return cfg


def cargar_config_gcp(ruta: Path | None = None) -> ConfiguracionGCP:
    origen = Path(ruta) if ruta else ruta_config_gcp()
    try:
        datos = json.loads(origen.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ErrorSeguridadGCP("El proyecto GCP de OR27 todavía no está aprovisionado.") from exc
    except (OSError, ValueError) as exc:
        raise ErrorSeguridadGCP("La configuración pública de GCP es inválida.") from exc
    return validar_config_gcp(datos)
