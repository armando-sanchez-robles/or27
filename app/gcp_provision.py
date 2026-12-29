"""Aprovisionamiento idempotente y de privilegio mínimo en Google Cloud (or27-lab-2026)."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request

from .seguridad_gcp import (
    MATRIZ_COMPONENTES_IAM,
    PROYECTO_AUTORIZADO,
    REGION_AUTORIZADA,
    ErrorSeguridadGCP,
    cargar_config_gcp,
    cargar_secreto_gcp,
    credenciales_componente_gcp,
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
BQ_DATASET_FINOPS = "or27_finops"
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)

ROLES_PROYECTO_CONTROL = (
    "roles/cloudsql.client",
    "roles/cloudsql.instanceUser",
    "roles/aiplatform.user",
    "roles/run.admin",
    "roles/logging.viewer",
    "roles/bigquery.jobUser",
    "roles/bigquery.dataViewer",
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
                "condition": {"age": 1, "matchesPrefix": ["staging/", "tmp/"]},
            },
            {
                "action": {"type": "Delete"},
                "condition": {"age": 7, "matchesPrefix": ["previews/"]},
            },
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
    args_red_aislada: list[str] = ["--set-env-vars=OR27_NETWORK_DISABLED=1"]
    vpc_runner = (os.getenv("OR27_RUNNER_VPC_NETWORK") or getattr(cfg, "vpc_network", "") or "").strip()
    if vpc_runner:
        args_red_aislada.extend([f"--network={vpc_runner}", "--vpc-egress=private-ranges-only"])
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
        *args_red_aislada,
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
    inst_prev = _gcloud("sql", "instances", "describe", cfg.sql_instance, f"--project={cfg.project_id}")
    estado_actual = inst_prev.get("state")
    pol_actual = inst_prev.get("settings", {}).get("activationPolicy")
    if (encender and estado_actual == "RUNNABLE" and pol_actual == "ALWAYS") or (
        not encender and pol_actual == "NEVER"
    ):
        return {
            "instance": cfg.sql_instance,
            "state": estado_actual,
            "activationPolicy": pol_actual,
            "omitido_patch": True,
        }
    _gcloud(
        "sql", "instances", "patch", cfg.sql_instance,
        f"--activation-policy={politica}",
        f"--project={cfg.project_id}",
    )
    # Se informa lo observado, no lo pedido: que `patch` termine con código 0 no prueba que la política cambió.
    inst = _gcloud("sql", "instances", "describe", cfg.sql_instance, f"--project={cfg.project_id}")
    pol_observada = inst.get("settings", {}).get("activationPolicy")
    if pol_observada != politica:
        raise ErrorAprovisionamientoGCP(
            f"Cloud SQL {cfg.sql_instance}: se pidió activationPolicy={politica} pero la relectura muestra "
            f"activationPolicy={pol_observada!r} (state={inst.get('state')!r}); el cambio NO quedó aplicado."
        )
    return {
        "instance": cfg.sql_instance,
        "state": inst.get("state"),
        "activationPolicy": pol_observada,
        "omitido_patch": False,
    }


def preparar_sql_arranque(*, auto_migrar: bool = True) -> dict:
    """Enciende Cloud SQL por vía rápida (sin patch redundante) y auto-aplica schema_postgres.sql si faltan tablas."""
    from .almacen import postgres

    estado_sql = controlar_sql(True)
    esquema_info = postgres.asegurar_esquema_postgres_completo(auto_migrar=auto_migrar)
    return {**estado_sql, "esquema": esquema_info}


def _bq_api(url: str, token: str, *, metodo: str = "GET", payload: dict | None = None) -> tuple[int, dict]:
    cuerpo = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=cuerpo,
        method=metodo,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(raw)
        except ValueError:
            return exc.code, {"error": {"message": _limpiar_error(raw)}}


def aprovisionar_finops_bq() -> dict:
    """Crea de forma idempotente el dataset BigQuery or27_finops (us-central1) y la vista FOCUS 1.1 (Always Free $0/mes)."""
    cfg = cargar_config_gcp()
    _gcloud("services", "enable", "bigquery.googleapis.com", f"--project={cfg.project_id}", json_out=False)
    for rol_bq in ("roles/bigquery.jobUser", "roles/bigquery.dataViewer"):
        _gcloud(
            "projects",
            "add-iam-policy-binding",
            cfg.project_id,
            f"--member=serviceAccount:{cfg.control_sa}",
            f"--role={rol_bq}",
            "--condition=None",
        )

    token = _gcloud("auth", "print-access-token", json_out=False).strip()
    base = f"https://bigquery.googleapis.com/bigquery/v2/projects/{cfg.project_id}"

    cod_ds, _ = _bq_api(f"{base}/datasets/{BQ_DATASET_FINOPS}", token)
    if cod_ds == 404:
        cod_mk, res_mk = _bq_api(
            f"{base}/datasets",
            token,
            metodo="POST",
            payload={
                "datasetReference": {"projectId": cfg.project_id, "datasetId": BQ_DATASET_FINOPS},
                "location": cfg.region,
                "description": "OR27 FinOps FOCUS 1.1 y conciliación contra Google Cloud Billing Export",
                "defaultPartitionExpirationMs": "31536000000",
            },
        )
        if cod_mk not in (200, 201, 409):
            raise ErrorAprovisionamientoGCP(f"No se pudo crear dataset {BQ_DATASET_FINOPS}: {res_mk}")

    # Tabla particionada base compatible con el esquema estándar de Cloud Billing Usage Export
    tabla_staging = "billing_export_staging"
    cod_tb, _ = _bq_api(f"{base}/datasets/{BQ_DATASET_FINOPS}/tables/{tabla_staging}", token)
    if cod_tb == 404:
        esquema_billing = [
            {"name": "usage_start_time", "type": "TIMESTAMP", "mode": "REQUIRED"},
            {"name": "usage_end_time", "type": "TIMESTAMP", "mode": "NULLABLE"},
            {
                "name": "service",
                "type": "RECORD",
                "mode": "NULLABLE",
                "fields": [
                    {"name": "id", "type": "STRING"},
                    {"name": "description", "type": "STRING"},
                ],
            },
            {
                "name": "sku",
                "type": "RECORD",
                "mode": "NULLABLE",
                "fields": [
                    {"name": "id", "type": "STRING"},
                    {"name": "description", "type": "STRING"},
                ],
            },
            {
                "name": "project",
                "type": "RECORD",
                "mode": "NULLABLE",
                "fields": [{"name": "id", "type": "STRING"}],
            },
            {"name": "cost", "type": "FLOAT64", "mode": "NULLABLE"},
            {"name": "currency", "type": "STRING", "mode": "NULLABLE"},
            {
                "name": "usage",
                "type": "RECORD",
                "mode": "NULLABLE",
                "fields": [
                    {"name": "amount", "type": "FLOAT64"},
                    {"name": "unit", "type": "STRING"},
                ],
            },
            {
                "name": "credits",
                "type": "RECORD",
                "mode": "REPEATED",
                "fields": [
                    {"name": "name", "type": "STRING"},
                    {"name": "amount", "type": "FLOAT64"},
                    {"name": "type", "type": "STRING"},
                ],
            },
            {"name": "cost_type", "type": "STRING", "mode": "NULLABLE"},
        ]
        cod_mkt, res_mkt = _bq_api(
            f"{base}/datasets/{BQ_DATASET_FINOPS}/tables",
            token,
            metodo="POST",
            payload={
                "tableReference": {
                    "projectId": cfg.project_id,
                    "datasetId": BQ_DATASET_FINOPS,
                    "tableId": tabla_staging,
                },
                "schema": {"fields": esquema_billing},
                "timePartitioning": {"type": "DAY", "field": "usage_start_time"},
                "description": "Tabla particionada compatible con Cloud Billing Standard Export para conciliación FOCUS 1.1",
            },
        )
        if cod_mkt not in (200, 201, 409):
            raise ErrorAprovisionamientoGCP(f"No se pudo crear tabla {tabla_staging}: {res_mkt}")

    # Vista normalizada a FinOps FOCUS 1.1
    vista_focus = "v_focus_1_1"
    sql_vista = (
        "SELECT "
        "usage_start_time AS ChargePeriodStart, "
        "usage_end_time AS ChargePeriodEnd, "
        "COALESCE(service.description, 'Google Cloud') AS ServiceName, "
        "COALESCE(sku.description, '') AS SkuDescription, "
        f"COALESCE(project.id, '{cfg.project_id}') AS SubAccountId, "
        "COALESCE(currency, 'USD') AS BillingCurrency, "
        "COALESCE(cost, 0.0) AS BilledCost, "
        "COALESCE((SELECT SUM(c.amount) FROM UNNEST(credits) AS c), 0.0) AS CreditAmount, "
        "COALESCE(cost, 0.0) + COALESCE((SELECT SUM(c.amount) FROM UNNEST(credits) AS c), 0.0) AS EffectiveCost, "
        "COALESCE(usage.amount, 0.0) AS ConsumedQuantity, "
        "COALESCE(usage.unit, '') AS ConsumedUnit, "
        "COALESCE(cost_type, 'Usage') AS ChargeCategory "
        f"FROM `{cfg.project_id}.{BQ_DATASET_FINOPS}.{tabla_staging}`"
    )
    payload_vista = {
        "tableReference": {"projectId": cfg.project_id, "datasetId": BQ_DATASET_FINOPS, "tableId": vista_focus},
        "view": {"query": sql_vista, "useLegacySql": False},
        "description": "Vista normalizada FinOps FOCUS 1.1 sobre exportación de facturación GCP",
    }
    cod_vw, _ = _bq_api(f"{base}/datasets/{BQ_DATASET_FINOPS}/tables/{vista_focus}", token)
    if cod_vw == 404:
        cod_v, res_v = _bq_api(f"{base}/datasets/{BQ_DATASET_FINOPS}/tables", token, metodo="POST", payload=payload_vista)
    else:
        cod_v, res_v = _bq_api(
            f"{base}/datasets/{BQ_DATASET_FINOPS}/tables/{vista_focus}",
            token,
            metodo="PATCH",
            payload=payload_vista,
        )
    if cod_v not in (200, 201):
        raise ErrorAprovisionamientoGCP(f"No se pudo configurar vista FOCUS {vista_focus}: {res_v}")

    return {
        "project_id": cfg.project_id,
        "region": cfg.region,
        "dataset": BQ_DATASET_FINOPS,
        "staging_table": f"{cfg.project_id}.{BQ_DATASET_FINOPS}.{tabla_staging}",
        "focus_view": f"{cfg.project_id}.{BQ_DATASET_FINOPS}.{vista_focus}",
    }


def aprovisionar_secretos_gcp() -> dict:
    """Habilita Secret Manager + API Keys API y crea or27-vk-hmac-pepper con privilegio por recurso (Always Free $0/mes)."""
    from .secretos_gcp import SECRETO_PEPPER_VIRTUAL_KEYS, GestorSecretosGCP, TransporteSecretManagerREST

    cfg = cargar_config_gcp()
    for srv in ("secretmanager.googleapis.com", "apikeys.googleapis.com"):
        _gcloud("services", "enable", srv, f"--project={cfg.project_id}", json_out=False)

    token_fn = lambda: _gcloud("auth", "print-access-token", json_out=False).strip()
    transporte = TransporteSecretManagerREST(project_id=cfg.project_id, token_provider=token_fn)
    transporte.asegurar_secreto(SECRETO_PEPPER_VIRTUAL_KEYS)

    versiones = transporte.listar_versiones(SECRETO_PEPPER_VIRTUAL_KEYS)
    activas = [v["version"] for v in versiones if v["state"] == "ENABLED"]
    creada_nueva = False
    if not activas:
        gestor = GestorSecretosGCP(transporte=transporte)
        res_rot = gestor.rotar_secreto(
            SECRETO_PEPPER_VIRTUAL_KEYS,
            secrets.token_urlsafe(48).encode("ascii"),
            max_versiones_activas=2,
        )
        activas = res_rot["versiones_activas"]
        creada_nueva = True

    # Privilegio mínimo: acceso concedido sobre el secreto individual, no sobre todo el proyecto
    _gcloud(
        "secrets",
        "add-iam-policy-binding",
        SECRETO_PEPPER_VIRTUAL_KEYS,
        f"--member=serviceAccount:{cfg.control_sa}",
        "--role=roles/secretmanager.secretAccessor",
        f"--project={cfg.project_id}",
    )

    return {
        "project_id": cfg.project_id,
        "secret_id": SECRETO_PEPPER_VIRTUAL_KEYS,
        "active_versions": activas,
        "initial_version_created": creada_nueva,
        "accessor_sa": cfg.control_sa,
    }


def aprovisionar_identidades_componentes() -> dict:
    """Separa Service Accounts por componente con privilegio mínimo e impersonation efímera (0 llaves JSON nuevas)."""
    from google.auth.transport.requests import Request
    from .secretos_gcp import SECRETO_PEPPER_VIRTUAL_KEYS

    cfg = cargar_config_gcp()
    _gcloud("services", "enable", "iamcredentials.googleapis.com", f"--project={cfg.project_id}", json_out=False)

    emails: dict[str, str] = {}
    for comp in ("orchestrator", "ai_caller", "sandbox_admin"):
        spec = MATRIZ_COMPONENTES_IAM[comp]
        email_sa = _asegurar_sa(spec["sa_short"], spec["display_name"])
        emails[comp] = email_sa
        for rol_p in spec["project_roles"]:
            _gcloud(
                "projects",
                "add-iam-policy-binding",
                cfg.project_id,
                f"--member=serviceAccount:{email_sa}",
                f"--role={rol_p}",
                "--condition=None",
            )
        # Permitir a control_sa emitir tokens efímeros (TTL <= 3600s) mediante iamcredentials.googleapis.com
        _gcloud(
            "iam",
            "service-accounts",
            "add-iam-policy-binding",
            email_sa,
            f"--member=serviceAccount:{cfg.control_sa}",
            "--role=roles/iam.serviceAccountTokenCreator",
            f"--project={cfg.project_id}",
        )

    # Permisos granulares por recurso individual (no a nivel de proyecto completo)
    _gcloud(
        "secrets",
        "add-iam-policy-binding",
        SECRETO_PEPPER_VIRTUAL_KEYS,
        f"--member=serviceAccount:{emails['orchestrator']}",
        "--role=roles/secretmanager.secretAccessor",
        f"--project={cfg.project_id}",
    )
    _gcloud(
        "artifacts",
        "repositories",
        "add-iam-policy-binding",
        AR_REPO,
        f"--location={cfg.region}",
        f"--member=serviceAccount:{emails['sandbox_admin']}",
        "--role=roles/artifactregistry.reader",
        f"--project={cfg.project_id}",
    )
    _gcloud(
        "storage",
        "buckets",
        "add-iam-policy-binding",
        f"gs://{cfg.bucket}",
        f"--member=serviceAccount:{emails['sandbox_admin']}",
        "--role=roles/storage.objectAdmin",
        f"--project={cfg.project_id}",
    )
    _gcloud(
        "iam",
        "service-accounts",
        "add-iam-policy-binding",
        cfg.runner_sa,
        f"--member=serviceAccount:{emails['sandbox_admin']}",
        "--role=roles/iam.serviceAccountUser",
        f"--project={cfg.project_id}",
    )

    nuevos = dict(vars(cfg))
    nuevos["orchestrator_sa"] = emails["orchestrator"]
    nuevos["ai_caller_sa"] = emails["ai_caller"]
    nuevos["sandbox_admin_sa"] = emails["sandbox_admin"]
    cfg_act = guardar_config_gcp(nuevos)

    # Verificación en vivo de emisión de token efímero OAuth2 para ai_caller (sin llave JSON estática)
    token_efimero_ok = False
    try:
        creds_ai = credenciales_componente_gcp("ai_caller", ttl_segundos=900, cfg=cfg_act)
        creds_ai.refresh(Request())
        token_efimero_ok = bool(creds_ai.token)
    except Exception:
        token_efimero_ok = False

    return {
        "project_id": cfg_act.project_id,
        "orchestrator_sa": cfg_act.orchestrator_sa,
        "ai_caller_sa": cfg_act.ai_caller_sa,
        "sandbox_admin_sa": cfg_act.sandbox_admin_sa,
        "runner_sa_zero_iam": cfg_act.runner_sa,
        "ephemeral_impersonation_verified": token_efimero_ok,
    }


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
    parser.add_argument(
        "operacion",
        choices=(
            "aprovisionar",
            "aprovisionar-runner",
            "aprovisionar-finops-bq",
            "aprovisionar-secretos",
            "aprovisionar-identidades",
            "estado",
            "sql-start",
            "sql-ready",
            "sql-stop",
            "sql-schema",
            "gc-previews",
        ),
    )
    parser.add_argument("--rebuild", action="store_true", help="Fuerza recompilar la imagen del runner en Cloud Build.")
    parser.add_argument("--max-edad-s", type=int, default=7200, help="Edad máxima en segundos para recolectar previews or27-prev-* inactivos.")
    args = parser.parse_args(argv)
    try:
        if args.operacion == "aprovisionar":
            salida = aprovisionar(incluir_sql=True)
        elif args.operacion == "aprovisionar-runner":
            salida = aprovisionar_runner(forzar_build=args.rebuild)
        elif args.operacion == "aprovisionar-finops-bq":
            salida = aprovisionar_finops_bq()
        elif args.operacion == "aprovisionar-secretos":
            salida = aprovisionar_secretos_gcp()
        elif args.operacion == "aprovisionar-identidades":
            salida = aprovisionar_identidades_componentes()
        elif args.operacion == "estado":
            salida = estado_gcp()
        elif args.operacion == "sql-start":
            salida = controlar_sql(True)
        elif args.operacion == "sql-ready":
            salida = preparar_sql_arranque(auto_migrar=True)
        elif args.operacion == "sql-schema":
            from .almacen import postgres

            salida = postgres.aplicar_esquema_admin_gcp()
        elif args.operacion == "gc-previews":
            from . import gcp_preview

            salida = gcp_preview.recolectar_previews_expirados(max_edad_segundos=max(60, int(args.max_edad_s)))
        else:
            salida = controlar_sql(False)
    except (ErrorSeguridadGCP, ErrorAprovisionamientoGCP) as exc:
        raise SystemExit("Error GCP OR27: " + str(exc))
    print(json.dumps(salida, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
