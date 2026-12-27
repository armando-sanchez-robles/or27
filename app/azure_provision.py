import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from . import finops
from .azure_recursos import ControlAzure, ErrorAzure, PRESUPUESTO_USD, cargar_configuracion, control_coste_activo, ruta_configuracion
from .seguridad_azure import cargar_secreto, guardar_secreto, ruta_secreto

GRUPO = "rg-or27-lab-centralus"
REGION = "centralus"
NOMBRE_IDENTIDAD = "or27-recursos-broker"
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class ErrorAprovisionamiento(Exception):
    pass


def _mensaje(texto):
    texto = re.sub(r"(?i)(sig|client_secret|clientsecret|password|authorization)[\"']?\s*[:=]\s*[\"']?[^\s&;,\"']+",
                   r"\1=<oculto>", str(texto))
    return texto[-1200:]


def _az(*args, sensible=False):
    ejecutable = shutil.which("az")
    if not ejecutable:
        raise ErrorAprovisionamiento("Azure CLI no está instalado.")
    try:
        resultado = subprocess.run([ejecutable, *args, "--only-show-errors", "--output", "json"],
                                   stdin=subprocess.DEVNULL, capture_output=True, timeout=600, creationflags=FLAGS,
                                   env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1", NO_COLOR="1", CI="1"))
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ErrorAprovisionamiento("Azure CLI no terminó la operación solicitada.") from exc
    if resultado.returncode:
        if sensible:
            raise ErrorAprovisionamiento("Azure no pudo crear la identidad; no se mostró ninguna credencial.")
        raise ErrorAprovisionamiento(_mensaje(resultado.stderr.decode("utf-8", "replace")))
    if sensible:
        return resultado.stdout
    try:
        return json.loads(resultado.stdout.decode("utf-8-sig")) if resultado.stdout.strip() else {}
    except (UnicodeError, ValueError) as exc:
        raise ErrorAprovisionamiento("Azure CLI devolvió una respuesta inválida.") from exc


def _guardar_config(config):
    destino = ruta_configuracion()
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporal = destino.with_suffix(".tmp")
    temporal.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporal, destino)


def _rol(cliente, scope, rol):
    principal = _az("ad", "sp", "show", "--id", cliente, "--query", "id")
    existentes = _az("role", "assignment", "list", "--assignee", principal, "--scope", scope,
                     "--role", rol, "--query", "[].id")
    if not existentes:
        _az("role", "assignment", "create", "--assignee-object-id", principal,
            "--assignee-principal-type", "ServicePrincipal", "--role", rol, "--scope", scope)


def _presupuesto_valido(objeto):
    propiedades = objeto.get("properties", {})
    notificaciones = propiedades.get("notifications", {})
    try:
        importe = float(propiedades.get("amount"))
    except (TypeError, ValueError):
        return False
    return (importe == PRESUPUESTO_USD and propiedades.get("timeGrain") == "Monthly"
            and all(notificaciones.get(f"actual_GreaterThan_{umbral}_Percent", {}).get("enabled")
                    and notificaciones[f"actual_GreaterThan_{umbral}_Percent"].get("contactEmails")
                    and notificaciones[f"actual_GreaterThan_{umbral}_Percent"].get("threshold") == umbral
                    for umbral in (50, 80, 100)))


def aprovisionar():
    cuenta = _az("account", "show")
    if cuenta.get("state") != "Enabled" or not cuenta.get("id"):
        raise ErrorAprovisionamiento("La sesión de Azure CLI no tiene una suscripción activa.")
    suscripcion = cuenta["id"]
    scope = f"/subscriptions/{suscripcion}/resourceGroups/{GRUPO}"
    proveedor = _az("provider", "show", "--namespace", "Microsoft.ContainerInstance")
    if proveedor.get("registrationState") != "Registered":
        _az("provider", "register", "--namespace", "Microsoft.ContainerInstance", "--wait")
    _az("group", "create", "--name", GRUPO, "--location", REGION,
        "--tags", "proyecto=OR27", "entorno=laboratorio", "administrado=intermediario")
    cuenta_storage = "or27lab" + hashlib.sha256(suscripcion.encode("ascii")).hexdigest()[:10]
    _az("storage", "account", "create", "--name", cuenta_storage, "--resource-group", GRUPO,
        "--location", REGION, "--sku", "Standard_LRS", "--kind", "StorageV2",
        "--https-only", "true", "--min-tls-version", "TLS1_2", "--allow-blob-public-access", "false",
        "--tags", "proyecto=OR27", "entorno=laboratorio")
    recurso_contenedor = (f"https://management.azure.com{scope}/providers/Microsoft.Storage/storageAccounts/"
                          f"{cuenta_storage}/blobServices/default/containers/trabajos?api-version=2025-01-01")
    _az("rest", "--method", "put", "--url", recurso_contenedor,
        "--body", json.dumps({"properties": {"publicAccess": "None"}}))

    if ruta_secreto().is_file():
        secreto = cargar_secreto()
        if secreto["subscriptionId"] != suscripcion:
            raise ErrorAprovisionamiento("La credencial protegida existente pertenece a otra suscripción.")
    else:
        salida = _az("ad", "sp", "create-for-rbac", "--name", NOMBRE_IDENTIDAD,
                     "--role", "Contributor", "--scopes", scope, "--years", "1", "--json-auth", "true", sensible=True)
        try:
            secreto = json.loads(salida.decode("utf-8-sig"))
        except (UnicodeError, ValueError) as exc:
            raise ErrorAprovisionamiento("Azure no devolvió una credencial válida; no se mostró su contenido.") from exc
        secreto["subscriptionId"] = suscripcion
        guardar_secreto(secreto)
    _rol(secreto["clientId"], scope, "Contributor")
    _rol(secreto["clientId"], scope, "Storage Blob Data Contributor")
    registro = "or27acr" + hashlib.sha256(suscripcion.encode("ascii")).hexdigest()[:10]
    _az("acr", "create", "--name", registro, "--resource-group", GRUPO, "--location", REGION,
        "--sku", "Basic", "--admin-enabled", "false", "--tags", "proyecto=OR27", "entorno=laboratorio")
    scope_registro = scope + "/providers/Microsoft.ContainerRegistry/registries/" + registro
    _rol(secreto["clientId"], scope_registro, "AcrPull")
    _az("acr", "import", "--name", registro, "--source", "docker.io/library/python:3.13-alpine",
        "--image", "library/python:3.13-alpine", "--force")

    ahora = datetime.now(timezone.utc)
    inicio = ahora.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    fin = inicio.replace(year=inicio.year + 5)
    presupuesto = {
        "properties": {
            "category": "Cost",
            "amount": PRESUPUESTO_USD,
            "timeGrain": "Monthly",
            "timePeriod": {"startDate": inicio.strftime("%Y-%m-%dT00:00:00Z"),
                           "endDate": fin.strftime("%Y-%m-%dT00:00:00Z")},
            "filter": {"dimensions": {"name": "ResourceGroupName", "operator": "In", "values": [GRUPO]}},
            "notifications": {
                f"actual_GreaterThan_{umbral}_Percent": {
                    "enabled": True, "operator": "GreaterThan", "threshold": umbral,
                    "thresholdType": "Actual", "contactEmails": [cuenta["user"]["name"]]
                } for umbral in (50, 80, 100)
            }
        }
    }
    id_presupuesto = f"{scope}/providers/Microsoft.Consumption/budgets/or27-lab-50"
    try:
        _az("rest", "--method", "put", "--url",
            f"https://management.azure.com{id_presupuesto}?api-version=2024-08-01", "--body", json.dumps(presupuesto))
        estado_presupuesto = "configurado_50_80_100"
    except ErrorAprovisionamiento as exc:
        try:
            existente = _az("rest", "--method", "get", "--url",
                            f"https://management.azure.com{id_presupuesto}?api-version=2024-08-01")
            estado_presupuesto = "configurado_50_80_100" if _presupuesto_valido(existente) else "pendiente: " + str(exc)
        except ErrorAprovisionamiento:
            estado_presupuesto = "pendiente: " + str(exc)

    config = {"subscription_id": suscripcion, "resource_group": GRUPO, "location": REGION,
              "storage_account": cuenta_storage, "container": "trabajos", "budget_usd": PRESUPUESTO_USD, "registry": registro,
              "budget_id": id_presupuesto, "budget_status": estado_presupuesto,
              "identity_name": NOMBRE_IDENTIDAD, "identity_client_id": secreto["clientId"],
              "aci_price_usd_hour_1cpu_2gb": float(finops.valor_catalogo("infraestructura", "azure_aci_1cpu_2gb_hora_usd")), "created_utc": ahora.isoformat()}
    _guardar_config(config)
    return config


def aprovisionar_build_v1():
    config = cargar_configuracion()
    registro = config.registry
    if not registro:
        raise ErrorAprovisionamiento("El piloto no tiene un registro ACR configurado.")
    dir_datos = ruta_configuracion().parent
    dir_datos.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="or27-build-context-", dir=dir_datos) as temporal:
        contexto = Path(temporal)
        destino_runner = contexto / "runner" / "python"
        destino_runner.mkdir(parents=True)
        for nombre in ("Dockerfile", "requirements-tools.txt", "ejecutar.py", "unittest_runner.py", "resolver.py", "entrada.sh"):
            shutil.copy2(Path("runner/python") / nombre, destino_runner / nombre)
        (contexto / "app").mkdir()
        shutil.copy2("app/ejecucion_contratos.py", contexto / "app" / "ejecucion_contratos.py")
        _az("acr", "build", "--registry", registro, "--image", "or27/python-runner:1",
            "--file", "runner/python/Dockerfile", "--no-logs", str(contexto))
    imagen = _az("acr", "repository", "show", "--name", registro, "--image", "or27/python-runner:1")
    digest = imagen.get("digest", "")
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
        raise ErrorAprovisionamiento("ACR no devolvió el digest esperado del runner.")
    vnet = "or27-build-vnet"
    nsg = "or27-build-nsg"
    _az("network", "nsg", "create", "--resource-group", GRUPO, "--name", nsg, "--location", REGION)
    _az("network", "nsg", "rule", "create", "--resource-group", GRUPO, "--nsg-name", nsg,
        "--name", "AllowStorageCentralUS", "--priority", "100", "--access", "Allow", "--direction", "Outbound",
        "--protocol", "Tcp", "--source-address-prefixes", "*", "--source-port-ranges", "*",
        "--destination-address-prefixes", "Storage.CentralUS", "--destination-port-ranges", "443", "445")
    _az("network", "nsg", "rule", "create", "--resource-group", GRUPO, "--nsg-name", nsg,
        "--name", "AllowACRCentralUS", "--priority", "110", "--access", "Allow", "--direction", "Outbound",
        "--protocol", "Tcp", "--source-address-prefixes", "*", "--source-port-ranges", "*",
        "--destination-address-prefixes", "AzureContainerRegistry.CentralUS", "--destination-port-ranges", "443")
    _az("network", "nsg", "rule", "create", "--resource-group", GRUPO, "--nsg-name", nsg,
        "--name", "DenyInternet", "--priority", "4000", "--access", "Deny", "--direction", "Outbound",
        "--protocol", "*", "--source-address-prefixes", "*", "--source-port-ranges", "*",
        "--destination-address-prefixes", "Internet", "--destination-port-ranges", "*")
    try:
        _az("network", "vnet", "show", "--resource-group", GRUPO, "--name", vnet)
    except ErrorAprovisionamiento as exc:
        if "notfound" not in str(exc).replace(" ", "").casefold():
            raise
        _az("network", "vnet", "create", "--resource-group", GRUPO, "--name", vnet, "--location", REGION,
            "--address-prefix", "10.28.0.0/16", "--subnet-name", "runner", "--subnet-prefix", "10.28.0.0/24",
            "--tags", "proyecto=OR27", "entorno=laboratorio")
    actual = _az("network", "vnet", "subnet", "show", "--resource-group", GRUPO, "--vnet-name", vnet,
                 "--name", "runner")
    delegada = any(x.get("serviceName") == "Microsoft.ContainerInstance/containerGroups" for x in actual.get("delegations", []))
    nsg_correcto = actual.get("networkSecurityGroup", {}).get("id", "").endswith("/" + nsg)
    storage_correcto = any(x.get("service") == "Microsoft.Storage" for x in actual.get("serviceEndpoints", []))
    if delegada and nsg_correcto and storage_correcto:
        subred = actual.get("id", "")
    else:
        subred = _az("network", "vnet", "subnet", "update", "--resource-group", GRUPO, "--vnet-name", vnet,
                     "--name", "runner", "--address-prefix", "10.28.0.0/24", "--network-security-group", nsg,
                     "--service-endpoints", "Microsoft.Storage", "--delegations", "Microsoft.ContainerInstance/containerGroups",
                     "--query", "id")
    if not isinstance(subred, str) or not subred.startswith(config.scope):
        raise ErrorAprovisionamiento("Azure no devolvió la subred esperada del runner.")
    datos = dict(vars(config))
    datos["build_v1"] = {"image": f"{registro}.azurecr.io/or27/python-runner@{digest}", "subnet_id": subred}
    _guardar_config(datos)
    return datos


def comprobar():
    config = cargar_configuracion()
    with ControlAzure(config) as control:
        grupo = control._arm("GET", config.scope, api="2021-04-01")
        gasto = control.comprobar_presupuesto() if control_coste_activo() else None
    salida = {"subscription_id": config.subscription_id, "resource_group": GRUPO,
              "location": config.location, "estado": grupo.get("properties", {}).get("provisioningState"),
              "presupuesto_usd": config.budget_usd}
    if gasto is not None:
        salida["gasto_mensual_usd"] = gasto
    return salida


def main():
    parser = argparse.ArgumentParser(description="Aprovisionamiento acotado del piloto Azure de OR27")
    parser.add_argument("operacion", choices=("aprovisionar", "comprobar", "aprovisionar-build"))
    args = parser.parse_args()
    try:
        resultado = aprovisionar_build_v1() if args.operacion == "aprovisionar-build" else aprovisionar() if args.operacion == "aprovisionar" else comprobar()
    except (ErrorAzure, ErrorAprovisionamiento) as exc:
        raise SystemExit("Error del piloto Azure: " + str(exc))
    print(json.dumps(resultado, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
