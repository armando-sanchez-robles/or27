"""Aprovisionamiento idempotente y de privilegio mínimo en Google Cloud (or27-lab-2026)."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from .seguridad_gcp import (
    PROYECTO_AUTORIZADO,
    REGION_AUTORIZADA,
    ErrorSeguridadGCP,
    cargar_config_gcp,
    cargar_secreto_gcp,
    guardar_config_gcp,
    guardar_secreto_gcp,
    ruta_secreto_gcp,
)

SQL_INSTANCE = "or27-pg-central"
DATABASE = "or27"
SA_CONTROL = "or27-control-broker"
SA_RUNNER = "or27-runner-exec"
AR_REPO = "or27-runners"
CLOUD_RUN_JOB = "or27-polyglot-runner"
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)

ROLES_PROYECTO_CONTROL = (
    "roles/cloudsql.client",
    "roles/cloudsql.instanceUser",
    "roles/aiplatform.user",
    "roles/run.admin",
    "roles/logging.viewer",
)


class ErrorAprovisionamientoGCP(Exception):
    pass


def _limpiar_error(texto: str) -> str:
    limpio = re.sub(
        r"(?i)(private_key|client_secret|password|token|authorization)[\"']?\s*[:=]\s*[\"']?[^\s&;,\"']+",
        r"\1=<oculto>",
        str(texto),
    )
    return limpio[-1400:]


def _gcloud(*args, json_out=True, timeout=900):
    exe = shutil.which("gcloud") or shutil.which("gcloud.cmd")
    if not exe and os.name == "nt" and os.getenv("LOCALAPPDATA"):
        candidato = Path(os.environ["LOCALAPPDATA"]) / "Google/Cloud SDK/google-cloud-sdk/bin/gcloud.cmd"
        if candidato.is_file():
            exe = str(candidato)
    if not exe:
        raise ErrorAprovisionamientoGCP("gcloud CLI no está instalado.")
    cmd = [exe, *args, "--quiet"]
    if json_out:
        cmd.append("--format=json")
    try:
        res = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout,
            creationflags=FLAGS,
            env=dict(os.environ, CLOUDSDK_CORE_DISABLE_PROMPTS="1", PYTHONUTF8="1"),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ErrorAprovisionamientoGCP("gcloud no terminó la operación dentro del plazo.") from exc
    if res.returncode:
        raise ErrorAprovisionamientoGCP(_limpiar_error(res.stderr.decode("utf-8", "replace")))
    texto = res.stdout.decode("utf-8-sig", "replace").strip()
    if not json_out:
        return texto
    return json.loads(texto) if texto else {}


def _asegurar_sa(nombre: str, descripcion: str) -> str:
    email = f"{nombre}@{PROYECTO_AUTORIZADO}.iam.gserviceaccount.com"
    existentes = _gcloud("iam", "service-accounts", "list", f"--project={PROYECTO_AUTORIZADO}")
    if not any(x.get("email") == email for x in existentes):
        _gcloud(
            "iam", "service-accounts", "create", nombre,
            f"--display-name={descripcion}",
            f"--project={PROYECTO_AUTORIZADO}",
        )
    return email


def _asegurar_bucket(project_number: str, control_email: str) -> str:
    bucket = f"or27-artefactos-{project_number}"
    uri = f"gs://{bucket}"
    existentes = _gcloud("storage", "buckets", "list", f"--project={PROYECTO_AUTORIZADO}")
    nombres = {
        (x.get("name") or x.get("id") or x.get("storage_url", "").removeprefix("gs://")).rstrip("/")
        for x in existentes
    }
    if bucket not in nombres:
        try:
            _gcloud(
                "storage", "buckets", "create", uri,
                f"--project={PROYECTO_AUTORIZADO}",
                f"--location={REGION_AUTORIZADA}",
                "--uniform-bucket-level-access",
                "--public-access-prevention",
            )
        except ErrorAprovisionamientoGCP as exc:
            if "already own it" not in str(exc) and "409" not in str(exc):
                raise
    regla_lifecycle = {
        "rule": [
            {
                "action": {"type": "Delete"},
                "condition": {"age": 7, "matchesPrefix": ["staging/", "tmp/"]},
            }
        ]
    }
    with tempfile.TemporaryDirectory(prefix="or27-gcs-") as tmp:
        ruta_lc = Path(tmp) / "lifecycle.json"
        ruta_lc.write_text(json.dumps(regla_lifecycle), encoding="utf-8")
        _gcloud("storage", "buckets", "update", uri, f"--lifecycle-file={ruta_lc}", f"--project={PROYECTO_AUTORIZADO}")
    _gcloud(
        "storage", "buckets", "add-iam-policy-binding", uri,
        f"--member=serviceAccount:{control_email}",
        "--role=roles/storage.objectAdmin",
        f"--project={PROYECTO_AUTORIZADO}",
    )
    return bucket


def _asegurar_credencial_dpapi(control_email: str) -> None:
    if ruta_secreto_gcp().is_file():
        existente = cargar_secreto_gcp()
        if existente.get("client_email") == control_email:
            return
    with tempfile.TemporaryDirectory(prefix="or27-sakey-") as tmp:
        ruta_llave = Path(tmp) / "sa.json"
        try:
            _gcloud(
                "iam", "service-accounts", "keys", "create", str(ruta_llave),
                f"--iam-account={control_email}",
                f"--project={PROYECTO_AUTORIZADO}",
                json_out=False,
            )
            datos = json.loads(ruta_llave.read_text(encoding="utf-8"))
            guardar_secreto_gcp(datos)
        finally:
            if ruta_llave.exists():
                ruta_llave.write_bytes(b"\x00" * max(1, ruta_llave.stat().st_size))
                ruta_llave.unlink(missing_ok=True)


def _asegurar_cloud_sql(iam_db_user: str, admin_email: str) -> None:
    instancias = _gcloud("sql", "instances", "list", f"--project={PROYECTO_AUTORIZADO}")
    existe = next((x for x in instancias if x.get("name") == SQL_INSTANCE), None)
    if not existe:
        _gcloud(
            "sql", "instances", "create", SQL_INSTANCE,
            f"--project={PROYECTO_AUTORIZADO}",
            "--database-version=POSTGRES_16",
            "--edition=ENTERPRISE",
            "--tier=db-f1-micro",
            f"--region={REGION_AUTORIZADA}",
            "--storage-type=SSD",
            "--storage-size=10GB",
            "--availability-type=ZONAL",
            "--backup-start-time=09:00",
            "--database-flags=cloudsql.iam_authentication=on",
            timeout=1200,
        )
    elif existe.get("settings", {}).get("activationPolicy") != "ALWAYS":
        _gcloud("sql", "instances", "patch", SQL_INSTANCE, "--activation-policy=ALWAYS", f"--project={PROYECTO_AUTORIZADO}")

    bases = _gcloud("sql", "databases", "list", f"--instance={SQL_INSTANCE}", f"--project={PROYECTO_AUTORIZADO}")
    if not any(b.get("name") == DATABASE for b in bases):
        _gcloud("sql", "databases", "create", DATABASE, f"--instance={SQL_INSTANCE}", f"--project={PROYECTO_AUTORIZADO}")

    usuarios = _gcloud("sql", "users", "list", f"--instance={SQL_INSTANCE}", f"--project={PROYECTO_AUTORIZADO}")
    nombres_usr = {u.get("name") for u in usuarios}
    if iam_db_user not in nombres_usr:
        _gcloud(
            "sql", "users", "create", iam_db_user,
            f"--instance={SQL_INSTANCE}",
            "--type=CLOUD_IAM_SERVICE_ACCOUNT",
            f"--project={PROYECTO_AUTORIZADO}",
        )
    if admin_email and admin_email not in nombres_usr:
        _gcloud(
            "sql", "users", "create", admin_email,
            f"--instance={SQL_INSTANCE}",
            "--type=CLOUD_IAM_USER",
            f"--project={PROYECTO_AUTORIZADO}",
        )


def aprovisionar(incluir_sql: bool = True) -> dict:
    proyecto = _gcloud("projects", "describe", PROYECTO_AUTORIZADO)
    if proyecto.get("lifecycleState") != "ACTIVE":
        raise ErrorAprovisionamientoGCP(f"El proyecto {PROYECTO_AUTORIZADO} no está activo.")
    project_number = str(proyecto["projectNumber"])
    cuenta_activa = _gcloud("config", "get-value", "account", json_out=False).strip()

    control_email = _asegurar_sa(SA_CONTROL, "OR27 Control Plane Broker")
    runner_email = _asegurar_sa(SA_RUNNER, "OR27 Isolated Container Runner")

    for rol in ROLES_PROYECTO_CONTROL:
        _gcloud(
            "projects", "add-iam-policy-binding", PROYECTO_AUTORIZADO,
            f"--member=serviceAccount:{control_email}",
            f"--role={rol}",
            "--condition=None",
        )
    _gcloud(
        "iam", "service-accounts", "add-iam-policy-binding", runner_email,
        f"--member=serviceAccount:{control_email}",
        "--role=roles/iam.serviceAccountUser",
        f"--project={PROYECTO_AUTORIZADO}",
    )

    bucket = _asegurar_bucket(project_number, control_email)
    _asegurar_credencial_dpapi(control_email)

    iam_db_user = control_email.removesuffix(".gserviceaccount.com")
    if incluir_sql:
        _asegurar_cloud_sql(iam_db_user, cuenta_activa)

    datos = {
        "project_id": PROYECTO_AUTORIZADO,
        "project_number": project_number,
        "region": REGION_AUTORIZADA,
        "bucket": bucket,
        "sql_instance": SQL_INSTANCE,
        "sql_connection_name": f"{PROYECTO_AUTORIZADO}:{REGION_AUTORIZADA}:{SQL_INSTANCE}",
        "database": DATABASE,
        "control_sa": control_email,
        "runner_sa": runner_email,
        "iam_db_user": iam_db_user,
    }
    guardar_config_gcp(datos)
    return datos


def aprovisionar_runner(forzar_build: bool = False) -> dict:
    cfg = cargar_config_gcp()
    repos = _gcloud(
        "artifacts", "repositories", "list",
        f"--location={cfg.region}",
        f"--project={cfg.project_id}",
    )
    if not any(r.get("name", "").endswith("/" + AR_REPO) for r in repos):
        _gcloud(
            "artifacts", "repositories", "create", AR_REPO,
            "--repository-format=docker",
            f"--location={cfg.region}",
            "--description=Runners aislados multi-runtime de OR27",
            f"--project={cfg.project_id}",
        )
    _gcloud(
        "artifacts", "repositories", "add-iam-policy-binding", AR_REPO,
        f"--location={cfg.region}",
        f"--member=serviceAccount:{cfg.control_sa}",
        "--role=roles/artifactregistry.reader",
        f"--project={cfg.project_id}",
    )

    tag_imagen = f"{cfg.region}-docker.pkg.dev/{cfg.project_id}/{AR_REPO}/polyglot:1"
    desc = None
    if not forzar_build:
        try:
            desc = _gcloud(
                "artifacts", "docker", "images", "describe", tag_imagen,
                f"--project={cfg.project_id}",
            )
        except ErrorAprovisionamientoGCP:
            desc = None

    if not desc:
        raiz = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory(prefix="or27-cb-ctx-") as tmp:
            ctx = Path(tmp)
            for rel in (
                "app/artefactos.py",
                "app/ejecucion_contratos.py",
                "runner/python/ejecutar.py",
                "runner/python/unittest_runner.py",
                "runner/polyglot/Dockerfile",
                "runner/polyglot/supervisor.py",
                "runner/polyglot/preview_server.py",
            ):
                destino = ctx / rel
                destino.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(raiz / rel, destino)
            shutil.copy2(raiz / "runner/polyglot/Dockerfile", ctx / "Dockerfile")
            _gcloud(
                "builds", "submit", str(ctx),
                f"--tag={tag_imagen}",
                f"--project={cfg.project_id}",
                json_out=False,
                timeout=1200,
            )
        desc = _gcloud(
            "artifacts", "docker", "images", "describe", tag_imagen,
            f"--project={cfg.project_id}",
        )
    digest = desc.get("image_summary", {}).get("digest", "")
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
        raise ErrorAprovisionamientoGCP(f"Artifact Registry no devolvió un digest válido: {digest!r}")
    imagen_inmutable = f"{cfg.region}-docker.pkg.dev/{cfg.project_id}/{AR_REPO}/polyglot@{digest}"

    jobs = _gcloud("run", "jobs", "list", f"--region={cfg.region}", f"--project={cfg.project_id}")
    existe_job = any(j.get("metadata", {}).get("name") == CLOUD_RUN_JOB for j in jobs)
    accion_job = "update" if existe_job else "create"
    _gcloud(
        "run", "jobs", accion_job, CLOUD_RUN_JOB,
        f"--image={imagen_inmutable}",
        f"--region={cfg.region}",
        f"--service-account={cfg.runner_sa}",
        "--max-retries=0",
        "--tasks=1",
        "--cpu=2",
        "--memory=2Gi",
        "--task-timeout=600s",
        f"--project={cfg.project_id}",
    )

    nuevos_datos = dict(vars(cfg))
    nuevos_datos["runner_image"] = imagen_inmutable
    nuevos_datos["cloud_run_job"] = CLOUD_RUN_JOB
    guardar_config_gcp(nuevos_datos)
    return nuevos_datos


def controlar_sql(encender: bool) -> dict:
    cfg = cargar_config_gcp()
    politica = "ALWAYS" if encender else "NEVER"
    _gcloud(
        "sql", "instances", "patch", cfg.sql_instance,
        f"--activation-policy={politica}",
        f"--project={cfg.project_id}",
    )
    inst = _gcloud("sql", "instances", "describe", cfg.sql_instance, f"--project={cfg.project_id}")
    return {"instance": cfg.sql_instance, "state": inst.get("state"), "activationPolicy": politica}


def estado_gcp() -> dict:
    cfg = cargar_config_gcp()
    inst = _gcloud("sql", "instances", "describe", cfg.sql_instance, f"--project={cfg.project_id}")
    return {
        "project_id": cfg.project_id,
        "region": cfg.region,
        "bucket": cfg.bucket,
        "sql_instance": cfg.sql_instance,
        "sql_state": inst.get("state"),
        "activation_policy": inst.get("settings", {}).get("activationPolicy"),
        "dpapi_presente": ruta_secreto_gcp().is_file(),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Aprovisionamiento Google Cloud para OR27.")
    parser.add_argument("operacion", choices=("aprovisionar", "aprovisionar-runner", "estado", "sql-start", "sql-stop"))
    parser.add_argument("--rebuild", action="store_true", help="Fuerza recompilar la imagen del runner en Cloud Build.")
    args = parser.parse_args(argv)
    try:
        if args.operacion == "aprovisionar":
            salida = aprovisionar(incluir_sql=True)
        elif args.operacion == "aprovisionar-runner":
            salida = aprovisionar_runner(forzar_build=args.rebuild)
        elif args.operacion == "estado":
            salida = estado_gcp()
        elif args.operacion == "sql-start":
            salida = controlar_sql(True)
        else:
            salida = controlar_sql(False)
    except (ErrorSeguridadGCP, ErrorAprovisionamientoGCP) as exc:
        raise SystemExit("Error GCP OR27: " + str(exc))
    print(json.dumps(salida, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
