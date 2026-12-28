"""ExecutionBackend 100 % Google Cloud: Vertex Sandbox (carril 1), Cloud Run Jobs CPU/L4 (carril 2) y Google Colab MCP (carril 3)."""
import hashlib
import io
import json
import logging
import os
from pathlib import Path, PurePosixPath
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
import zipfile

from . import artefactos, cola, ejecucion_contratos as contratos, eventos, finops, gcp_storage, seguridad_gcp

COLAB_MCP_URL = "https://colaboratory.googleapis.com/mcp"
_MAX_CONCURRENT = max(1, int(os.getenv("OR27_MAX_CONCURRENT_JOBS") or "4"))
_SEMAFORO_JOBS = threading.BoundedSemaphore(_MAX_CONCURRENT)


def ruta_secreto_colab() -> Path:
    if os.name != "nt" or not os.getenv("LOCALAPPDATA"):
        raise seguridad_gcp.ErrorSeguridadGCP("El almacén protegido de Colab requiere Windows y LOCALAPPDATA.")
    return Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "gcp-colab-oauth.dpapi"


def colab_configurado() -> bool:
    try:
        return ruta_secreto_colab().is_file()
    except seguridad_gcp.ErrorSeguridadGCP:
        return False


def kaggle_ejecucion_lista() -> bool:
    try:
        from . import kaggle_integracion

        cred = kaggle_integracion.obtener_credencial_kaggle()
        return bool(cred.get("token") and (cred.get("username") or os.getenv("OR27_KAGGLE_USERNAME")))
    except Exception:
        return False


def modal_ejecucion_lista() -> bool:
    try:
        from . import modal_integracion

        return bool(modal_integracion.estado_modal().get("listo"))
    except Exception:
        return False


def e2b_ejecucion_lista() -> bool:
    try:
        from . import e2b_integracion

        return bool(e2b_integracion.estado_e2b().get("listo"))
    except Exception:
        return False


def gcp_runner_disponible() -> tuple[bool, seguridad_gcp.ConfiguracionGCP | None, str]:
    try:
        cfg = seguridad_gcp.cargar_config_gcp()
        if not seguridad_gcp.ruta_secreto_gcp().is_file():
            return False, None, "Falta la credencial DPAPI del plano de control GCP."
        if not cfg.cloud_run_job or not cfg.runner_image:
            return False, cfg, "El runner políglota de Cloud Run aún no está aprovisionado."
        return True, cfg, f"GCP Cloud Run ({cfg.cloud_run_job}) + Vertex Sandbox en {cfg.region}."
    except seguridad_gcp.ErrorSeguridadGCP as exc:
        return False, None, str(exc)


def disponible() -> dict:
    ok, cfg, detalle = gcp_runner_disponible()
    if ok and cfg is not None:
        carriles = ["Cloud Run Jobs", "Vertex Sandbox"]
        if colab_configurado():
            carriles.append("Colab MCP GPU")
        if modal_ejecucion_lista():
            carriles.append("Modal Serverless GPU (<2s)")
        if kaggle_ejecucion_lista():
            carriles.append("Kaggle Batch GPU/TPU (30h/20h)")
        if e2b_ejecucion_lista():
            carriles.append("E2B Firecracker (<150ms) + Desktop GUI")
        return {
            "disponible": True,
            "motor": "GCP · " + " + ".join(carriles),
            "detalle": detalle,
            "project_id": cfg.project_id,
            "region": cfg.region,
            "cloud_run_job": cfg.cloud_run_job,
            "colab_mcp": colab_configurado(),
            "modal_gpu": modal_ejecucion_lista(),
            "kaggle_batch": kaggle_ejecucion_lista(),
            "e2b_sandbox": e2b_ejecucion_lista(),
        }
    return {"disponible": False, "motor": "GCP Cloud Run", "detalle": detalle}


def seleccionar_carril(
    runtime_spec: dict | None = None,
    archivos: list[dict] | None = None,
    *,
    codigo_inline: str = "",
) -> str:
    """Enrutador determinista entre los carriles de ejecución aislada de Google Cloud + Modal Serverless GPU + Kaggle Batch."""
    spec = runtime_spec or {}
    rt = (spec.get("runtime") or "").casefold()
    gpu = (spec.get("gpu") or "").casefold()
    bloqueado_kaggle = bool(spec.get("contiene_sensibles") or spec.get("strict_region"))

    if rt in ("axion_arm64", "axion_spot", "gcp_axion", "arm64_axion"):
        return "axion_arm64"

    if rt in ("e2b_sandbox", "e2b_firecracker"):
        if not bloqueado_kaggle and e2b_ejecucion_lista():
            return "e2b_sandbox"
        return "cloud_run_job"

    if rt in ("modal_gpu", "modal_sandbox") or gpu in (
        "h100",
        "h200",
        "b200",
        "l40s",
        "a10g",
        "a100-80gb",
        "a100_80gb",
        "modal_t4",
        "modal_l4",
        "modal_gpu",
    ):
        if not bloqueado_kaggle and modal_ejecucion_lista():
            return "modal_gpu"
        return "colab_mcp" if colab_configurado() else "cloud_run_job"

    if rt in ("kaggle_tpu",) or gpu in ("tpu_v5e", "tpuv5e8", "kaggle_tpu"):
        if not bloqueado_kaggle and kaggle_ejecucion_lista():
            return "kaggle_tpu"
        return "colab_mcp" if colab_configurado() else "cloud_run_job"

    if rt in ("kaggle_gpu", "kaggle_kernel") or gpu in ("t4x2", "kaggle_t4", "kaggle_gpu", "kaggle"):
        if not bloqueado_kaggle and kaggle_ejecucion_lista():
            return "kaggle_gpu"
        if not bloqueado_kaggle and modal_ejecucion_lista():
            return "modal_gpu"
        return "colab_mcp" if colab_configurado() else "cloud_run_job"

    if rt == "colab_gpu" or gpu in ("a100", "l4", "t4", "tpu", "colab"):
        if colab_configurado():
            return "colab_mcp"
        plazo_est = int(spec.get("timeout_s", 300) or 300)
        if rt != "colab_gpu" and gpu in ("a100", "l4", "t4") and plazo_est <= 900 and not bloqueado_kaggle and modal_ejecucion_lista():
            return "modal_gpu"
        if rt != "colab_gpu" and gpu in ("t4", "tpu") and not bloqueado_kaggle and kaggle_ejecucion_lista():
            return "kaggle_tpu" if gpu == "tpu" else "kaggle_gpu"
        return "cloud_run_job"

    usar_vertex = (os.getenv("OR27_ENABLE_VERTEX_SANDBOX") or "1") != "0"
    if rt == "vertex_sandbox" and usar_vertex and not archivos:
        return "vertex_sandbox"
    if codigo_inline and not archivos and not spec and usar_vertex and (os.getenv("OR27_PREFER_VERTEX_INLINE") == "1"):
        return "vertex_sandbox"
    return "cloud_run_job"


def _sesion_autorizada():
    from google.auth.transport.requests import AuthorizedSession

    creds = seguridad_gcp.credenciales_gcp()
    return AuthorizedSession(creds)


def _borrar_blobs_staging(cfg: seguridad_gcp.ConfiguracionGCP, blobs: list[str]) -> None:
    try:
        cliente, _ = gcp_storage._cliente_gcs()
        bucket = cliente.bucket(cfg.bucket)
        for nombre in blobs:
            try:
                bucket.blob(nombre).delete()
            except Exception:
                pass
    except Exception:
        pass


def _tail_cloud_logging(
    sesion,
    project_id: str,
    execution_short_id: str,
    vistos: set[str],
    task_id: str,
    turno: int,
) -> list[str]:
    if not execution_short_id:
        return []
    url = "https://logging.googleapis.com/v2/entries:list"
    cuerpo = {
        "resourceNames": [f"projects/{project_id}"],
        "filter": (
            'resource.type="cloud_run_job" '
            f'AND labels."run.googleapis.com/execution_name"="{execution_short_id}" '
            f'AND (logName="projects/{project_id}/logs/run.googleapis.com%2Fstdout" '
            f'OR logName="projects/{project_id}/logs/run.googleapis.com%2Fstderr")'
        ),
        "orderBy": "timestamp asc",
        "pageSize": 200,
    }
    nuevos: list[str] = []
    try:
        resp = sesion.post(url, json=cuerpo, timeout=10)
        if resp.status_code != 200:
            return []
        for entry in resp.json().get("entries", []):
            iid = entry.get("insertId") or ""
            if iid and iid in vistos:
                continue
            if iid:
                vistos.add(iid)
            texto = entry.get("textPayload")
            if not texto and isinstance(entry.get("jsonPayload"), dict):
                texto = entry["jsonPayload"].get("message", "")
            if texto:
                linea = texto if texto.endswith("\n") else texto + "\n"
                nuevos.append(linea)
                if task_id:
                    es_err = "stderr" in (entry.get("logName") or "")
                    eventos.BUS.emitir_consola(task_id, linea, canal="stderr" if es_err else "stdout", turno=turno, actor="cloud-run")
    except Exception:
        pass
    return nuevos


def _ejecucion_terminada(datos_exec: dict) -> tuple[bool, str]:
    if datos_exec.get("completionTime"):
        if int(datos_exec.get("cancelledCount") or 0) > 0:
            return True, "cancelled"
        if int(datos_exec.get("failedCount") or 0) > 0:
            return True, "failed"
        return True, "succeeded"
    for cond in datos_exec.get("conditions", []):
        if cond.get("type") == "Completed":
            estado = cond.get("state", "")
            if estado == "CONDITION_SUCCEEDED":
                return True, "succeeded"
            if estado == "CONDITION_FAILED":
                return True, "failed"
    return False, "running"


def ejecutar_vertex_sandbox(
    codigo: str,
    *,
    task_id: str = "",
    turno: int = 1,
    timeout_s: int = 60,
) -> dict:
    """Carril 1: Ejecución rápida de Python aislado en Vertex AI Code Execution Sandbox."""
    from google import genai
    from google.genai import types

    cfg = seguridad_gcp.cargar_config_gcp()
    creds = seguridad_gcp.credenciales_gcp()
    if task_id:
        eventos.BUS.emitir(
            task_id,
            "SANDBOX_STATE",
            {"state": "ejecutando", "lane": "vertex_sandbox"},
            turno=turno,
            actor="vertex-sandbox",
        )
    modelo_vtx = os.getenv("OR27_VERTEX_SANDBOX_MODEL") or "gemini-3-flash-preview"
    loc_vtx = "global" if modelo_vtx.startswith("gemini-3") else cfg.region
    cliente = genai.Client(vertexai=True, project=cfg.project_id, location=loc_vtx, credentials=creds)
    instruccion_exacta = (
        "Execute the following Python 3 code verbatim using the code_execution tool once. "
        "Do not alter any line, variable, or constant. Return the execution output.\n```python\n"
        + codigo
        + "\n```"
    )
    resp = cliente.models.generate_content(
        model=modelo_vtx,
        contents=instruccion_exacta,
        config=types.GenerateContentConfig(
            temperature=0.0,
            tools=[types.Tool(code_execution=types.ToolCodeExecution())],
        ),
    )
    partes = []
    for cand in getattr(resp, "candidates", None) or []:
        content = getattr(cand, "content", None)
        partes.extend(getattr(content, "parts", None) or [])

    codigos_ejecutados = [
        p.executable_code.code for p in partes if getattr(p, "executable_code", None) and getattr(p.executable_code, "code", None)
    ]
    resultados = [
        p.code_execution_result for p in partes if getattr(p, "code_execution_result", None) is not None
    ]
    if not resultados or not codigos_ejecutados or codigos_ejecutados[0].strip() != codigo.strip():
        raise RuntimeError("Vertex Sandbox no ejecutó el código literal sin modificaciones; redirigiendo a Cloud Run.")

    res_exec = resultados[-1]
    outcome = str(getattr(res_exec, "outcome", ""))
    output = getattr(res_exec, "output", "") or ""
    ok = "OUTCOME_OK" in outcome.upper()
    toks_vtx = finops.extraer_tokens_vertex_response(resp)
    finops.registrar_uso_y_costo(
        task_id=task_id,
        turno=turno,
        agent_role="vertex_sandbox",
        proveedor_cli="vertex",
        modelo=modelo_vtx,
        familia="gemini",
        region=loc_vtx,
        token_source="exact" if toks_vtx["exacto"] else "estimated",
        input_tokens=toks_vtx["input"] or finops.estimar_tokens_texto(instruccion_exacta),
        output_tokens=toks_vtx["output"] or finops.estimar_tokens_texto(output),
        cache_read_tokens=toks_vtx["cache_read"],
        reasoning_tokens=toks_vtx["reasoning"],
    )
    if task_id and output:
        eventos.BUS.emitir_consola(task_id, output, canal="stdout" if ok else "stderr", turno=turno, actor="vertex-sandbox")
    if task_id:
        eventos.BUS.emitir(
            task_id,
            "SANDBOX_STATE",
            {"state": "limpio", "lane": "vertex_sandbox", "ok": ok},
            turno=turno,
            actor="vertex-sandbox",
        )
    return {
        "ok": ok,
        "categoria": "exito" if ok else "pruebas_fallidas",
        "salida": output[:32768] if ok else "",
        "error": "" if ok else (output[:32768] or f"Fallo en Vertex Sandbox ({outcome})."),
        "motor": "GCP Vertex AI Sandbox · Python",
    }


def ejecutar_cloud_run_job(
    archivos: list[dict],
    runtime_spec: dict,
    *,
    directorio_evidencias: str | Path | None = None,
    task_id: str = "",
    turno: int = 1,
) -> dict:
    """Carril 2: Ejecución aislada en Cloud Run Jobs (UID 65534, sin IAM, V4 Signed URLs y tail de Cloud Logging)."""
    ok_cfg, cfg, detalle = gcp_runner_disponible()
    if not ok_cfg or cfg is None:
        return contratos.resultado("infraestructura", detalle, motor="GCP Cloud Run")

    job_run_id = "run-" + uuid.uuid4().hex[:16]
    blob_in = f"staging/{job_run_id}/input.zip"
    blob_out = f"staging/{job_run_id}/output.zip"
    plazo_s = max(15, min(1800, int(runtime_spec.get("timeout_s", 300))))

    try:
        zip_bytes, sha_in = artefactos.empaquetar_zip_determinista(archivos)
    except artefactos.ErrorArtefacto as exc:
        return contratos.resultado("contrato_invalido", str(exc), motor="GCP Cloud Run")

    with _SEMAFORO_JOBS:
        if task_id:
            eventos.BUS.emitir(
                task_id,
                "SANDBOX_STATE",
                {"state": "encolado", "lane": "cloud_run_job", "job_run_id": job_run_id, "runtime": runtime_spec.get("runtime", "python")},
                turno=turno,
                actor="cloud-run",
            )
        sesion = _sesion_autorizada()
        try:
            with tempfile.TemporaryDirectory(prefix="or27-cr-stage-") as tmp:
                ruta_in = Path(tmp) / "input.zip"
                ruta_in.write_bytes(zip_bytes)
                gcp_storage.subir_artefacto(ruta_in, blob_in, content_type="application/zip")

                url_get = gcp_storage.url_firmada_v4(blob_in, metodo="GET", minutos=25)
                url_put = gcp_storage.url_firmada_v4(blob_out, metodo="PUT", minutos=25, content_type="application/zip")

                job_name = cfg.cloud_run_job
                url_run = f"https://run.googleapis.com/v2/projects/{cfg.project_id}/locations/{cfg.region}/jobs/{job_name}:run"
                cuerpo_run = {
                    "overrides": {
                        "containerOverrides": [
                            {
                                "env": [
                                    {"name": "OR27_INPUT_URL", "value": url_get},
                                    {"name": "OR27_INPUT_SHA256", "value": sha_in},
                                    {"name": "OR27_OUTPUT_PUT_URL", "value": url_put},
                                    {"name": "OR27_RUNTIME_SPEC", "value": json.dumps(runtime_spec, ensure_ascii=False)},
                                ]
                            }
                        ],
                        "timeout": f"{min(1800, plazo_s + 60)}s",
                    }
                }
                resp_run = sesion.post(url_run, json=cuerpo_run, timeout=30)
                if resp_run.status_code >= 400:
                    return contratos.resultado(
                        "infraestructura",
                        f"Cloud Run Jobs rechazó la ejecución ({resp_run.status_code}).",
                        motor="GCP Cloud Run",
                    )
                op = resp_run.json()
                exec_name = (
                    op.get("metadata", {}).get("name")
                    or op.get("response", {}).get("name")
                    or ""
                )
                if not exec_name.startswith("projects/"):
                    return contratos.resultado("infraestructura", "Cloud Run no devolvió un identificador de ejecución válido.", motor="GCP Cloud Run")
                exec_short = exec_name.rsplit("/", 1)[-1]

                if task_id:
                    eventos.BUS.emitir(
                        task_id,
                        "SANDBOX_STATE",
                        {"state": "ejecutando", "lane": "cloud_run_job", "execution": exec_short},
                        turno=turno,
                        actor="cloud-run",
                    )

                vistos_logs: set[str] = set()
                limite_espera = time.monotonic() + plazo_s + 120
                estado_exec = "running"
                terminado_remoto = False
                try:
                    while time.monotonic() < limite_espera:
                        if task_id and cola.cancelacion_solicitada(task_id):
                            try:
                                sesion.post(f"https://run.googleapis.com/v2/{exec_name}:cancel", json={}, timeout=15)
                            except Exception:
                                pass
                            terminado_remoto = True
                            eventos.BUS.emitir(
                                task_id,
                                "SANDBOX_STATE",
                                {"state": "cancelado", "lane": "cloud_run_job", "execution": exec_short},
                                turno=turno,
                                actor="cloud-run",
                            )
                            raise cola.TrabajoCancelado("Ejecución en Cloud Run cancelada por el usuario.")

                        _tail_cloud_logging(sesion, cfg.project_id, exec_short, vistos_logs, task_id, turno)
                        resp_ex = sesion.get(f"https://run.googleapis.com/v2/{exec_name}", timeout=20)
                        if resp_ex.status_code == 200:
                            terminado, estado_exec = _ejecucion_terminada(resp_ex.json())
                            if terminado:
                                terminado_remoto = True
                                break
                        time.sleep(2.0)
                    else:
                        try:
                            sesion.post(f"https://run.googleapis.com/v2/{exec_name}:cancel", json={}, timeout=15)
                        except Exception:
                            pass
                        terminado_remoto = True
                        return contratos.resultado("timeout", "La ejecución en Cloud Run superó el tiempo máximo.", motor="GCP Cloud Run")
                finally:
                    # I15-1.3 / E4: Si el sondeo aborta por excepción inesperada de red/cliente, cancelar la ejecución remota para no dejarla huérfana
                    if not terminado_remoto:
                        try:
                            sesion.post(f"https://run.googleapis.com/v2/{exec_name}:cancel", json={}, timeout=10)
                        except Exception:
                            pass

                _tail_cloud_logging(sesion, cfg.project_id, exec_short, vistos_logs, task_id, turno)
                if task_id:
                    eventos.BUS.emitir(
                        task_id,
                        "SANDBOX_STATE",
                        {"state": "recogiendo_evidencias", "lane": "cloud_run_job", "execution": exec_short, "status": estado_exec},
                        turno=turno,
                        actor="cloud-run",
                    )

                ruta_out = Path(tmp) / "output.zip"
                try:
                    gcp_storage.descargar_artefacto(blob_out, ruta_out)
                except Exception as exc:
                    return contratos.resultado(
                        "error_recoleccion",
                        f"El contenedor terminó ({estado_exec}) pero no entregó output.zip en GCS: {exc}",
                        motor="GCP Cloud Run",
                    )

                resumen = {}
                artefactos_gcs = []
                dir_ev = Path(directorio_evidencias) if directorio_evidencias else None
                if dir_ev is not None:
                    dir_ev.mkdir(parents=True, exist_ok=True)

                with zipfile.ZipFile(ruta_out) as zf:
                    if "resultado.json" not in zf.namelist():
                        return contratos.resultado("evidencia_invalida", "output.zip carece de resultado.json.", motor="GCP Cloud Run")
                    resumen = json.loads(zf.read("resultado.json").decode("utf-8"))

                    for info in zf.infolist():
                        p = PurePosixPath(info.filename)
                        if p.is_absolute() or ".." in p.parts or info.is_dir():
                            continue
                        raw = zf.read(info)
                        if dir_ev is not None:
                            destino_local = dir_ev.joinpath(*p.parts)
                            destino_local.parent.mkdir(parents=True, exist_ok=True)
                            destino_local.write_bytes(raw)
                        if len(p.parts) >= 2 and p.parts[0] == "output" and task_id:
                            rel_art = "/".join(p.parts[1:])
                            ruta_art_tmp = Path(tmp) / "art" / rel_art
                            ruta_art_tmp.parent.mkdir(parents=True, exist_ok=True)
                            ruta_art_tmp.write_bytes(raw)
                            blob_final = f"artefactos/{task_id}/turno-{turno}/{rel_art}"
                            subido = gcp_storage.subir_artefacto(ruta_art_tmp, blob_final)
                            artefactos_gcs.append({"ruta": rel_art, **subido})

                if artefactos_gcs:
                    resumen["artefactos_gcs"] = artefactos_gcs
                dur_cr = max(0.1, float(resumen.get("duracion_s") or 1.0))
                finops.registrar_uso_y_costo(
                    task_id=task_id,
                    turno=turno,
                    agent_role="sandbox",
                    proveedor_cli="cloud-run",
                    modelo=cfg.cloud_run_job,
                    familia="gemini",
                    region=cfg.region,
                    token_source="compute",
                    vcpu_segundos=dur_cr * 2.0,
                    gib_segundos=dur_cr * 2.0,
                )
                return contratos.normalizar_resultado(resumen)
        finally:
            _borrar_blobs_staging(cfg, [blob_in, blob_out])
            if task_id:
                eventos.BUS.emitir(
                    task_id,
                    "SANDBOX_STATE",
                    {"state": "limpio", "lane": "cloud_run_job", "job_run_id": job_run_id},
                    turno=turno,
                    actor="cloud-run",
                )


class ClienteColabMCP:
    """Carril 3: Cliente JSON-RPC 2.0 para https://colaboratory.googleapis.com/mcp (GPUs NVIDIA T4/L4/A100 y TPU)."""

    def __init__(self, bearer_token: str, endpoint: str = COLAB_MCP_URL):
        self.bearer_token = bearer_token
        self.endpoint = endpoint
        self._id = 0
        self._session_id = ""

    @classmethod
    def desde_dpapi(cls) -> "ClienteColabMCP":
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials

        datos = json.loads(seguridad_gcp.desproteger(ruta_secreto_colab().read_bytes()).decode("utf-8"))
        creds = Credentials.from_authorized_user_info(datos)
        if not creds.valid and creds.refresh_token:
            creds.refresh(Request())
        if not creds.token:
            raise seguridad_gcp.ErrorSeguridadGCP("No se pudo refrescar el token OAuth de Google Colab MCP.")
        return cls(creds.token)

    def _rpc(self, method: str, params: dict | None = None, timeout: int = 120) -> dict:
        self._id += 1
        payload = {"jsonrpc": "2.0", "id": self._id, "method": method, "params": params or {}}
        headers = {
            "Authorization": f"Bearer {self.bearer_token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id
        req = urllib.request.Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers=headers,
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=timeout) as resp:
            sid = resp.headers.get("Mcp-Session-Id")
            if sid:
                self._session_id = sid
            cuerpo = resp.read().decode("utf-8", "replace")
        for linea in cuerpo.splitlines():
            if linea.startswith("data:"):
                cuerpo = linea[5:].strip()
                break
        respuesta = json.loads(cuerpo)
        if "error" in respuesta:
            raise RuntimeError(f"Error Colab MCP ({method}): {respuesta['error']}")
        return respuesta.get("result", {})

    def inicializar(self) -> dict:
        return self._rpc(
            "initialize",
            {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "or27-orchestrator", "version": "4.1.0"},
            },
        )

    def llamar_herramienta(self, nombre: str, argumentos: dict | None = None, timeout: int = 600) -> dict:
        return self._rpc("tools/call", {"name": nombre, "arguments": argumentos or {}}, timeout=timeout)


def ejecutar_colab_gpu(
    codigo: str,
    *,
    acelerador: str = "L4",
    task_id: str = "",
    turno: int = 1,
    timeout_s: int = 900,
) -> dict:
    """Ejecuta código Python con GPU NVIDIA (T4/L4/A100) en Google Colab MCP liberando siempre el runtime al terminar."""
    if not colab_configurado():
        return ejecutar_cloud_run_job(
            [{"ruta": "programa.py", "contenido": codigo}],
            {"runtime": "python", "comando_id": "python_script", "entrypoint": "programa.py", "timeout_s": timeout_s},
            task_id=task_id,
            turno=turno,
        )
    cliente = ClienteColabMCP.desde_dpapi()
    cliente.inicializar()
    runtime_id = ""
    try:
        if task_id:
            eventos.BUS.emitir(
                task_id,
                "SANDBOX_STATE",
                {"state": "asignando_gpu_colab", "lane": "colab_mcp", "accelerator": acelerador},
                turno=turno,
                actor="colab-mcp",
            )
        creado = cliente.llamar_herramienta("create_runtime", {"accelerator": acelerador.upper()})
        runtime_id = str(creado.get("runtime_id") or creado.get("id") or "")
        sesion = cliente.llamar_herramienta("create_session", {"runtime_id": runtime_id})
        session_id = str(sesion.get("session_id") or sesion.get("id") or "")
        res = cliente.llamar_herramienta(
            "execute_code",
            {"runtime_id": runtime_id, "session_id": session_id, "code": codigo},
            timeout=timeout_s,
        )
        textos = [c.get("text", "") for c in res.get("content", []) if isinstance(c, dict) and c.get("type") == "text"]
        salida = "\n".join(textos).strip()
        es_error = bool(res.get("isError"))
        if task_id and salida:
            eventos.BUS.emitir_consola(task_id, salida, canal="stderr" if es_error else "stdout", turno=turno, actor="colab-mcp")
        return {
            "ok": not es_error,
            "categoria": "pruebas_fallidas" if es_error else "exito",
            "salida": "" if es_error else salida,
            "error": salida if es_error else "",
            "motor": f"Google Colab MCP · NVIDIA {acelerador.upper()}",
        }
    finally:
        if runtime_id:
            try:
                cliente.llamar_herramienta("delete_runtime", {"runtime_id": runtime_id}, timeout=30)
            except Exception as exc:
                logging.warning("No se pudo liberar runtime Colab %s: %s", runtime_id, exc)
        if task_id:
            eventos.BUS.emitir(
                task_id,
                "SANDBOX_STATE",
                {"state": "limpio", "lane": "colab_mcp"},
                turno=turno,
                actor="colab-mcp",
            )


def ejecutar_programa(codigo: str, *, task_id: str = "", turno: int = 1, runtime_spec: dict | None = None) -> dict:
    """Ejecuta un único programa Python usando el carril óptimo (Vertex Sandbox, Cloud Run, Colab, Modal GPU, Kaggle Batch o E2B Firecracker)."""
    carril = seleccionar_carril(runtime_spec, None, codigo_inline=codigo)
    if carril == "e2b_sandbox":
        from . import e2b_integracion

        spec_e = runtime_spec or {}
        return e2b_integracion.ejecutar_sandbox_e2b(
            codigo,
            lenguaje="python",
            permitir_red=False,
            timeout_s=int(spec_e.get("timeout_s", 120)),
            task_id=task_id,
            turno=turno,
            contiene_sensibles=bool(spec_e.get("contiene_sensibles")),
            strict_region=str(spec_e.get("strict_region") or ""),
        )
    if carril == "modal_gpu":
        from . import modal_integracion

        spec_m = runtime_spec or {}
        return modal_integracion.ejecutar_sandbox_modal(
            codigo,
            gpu=str(spec_m.get("gpu") or "T4"),
            paquetes_pip=spec_m.get("paquetes_pip") or (),
            task_id=task_id,
            turno=turno,
            timeout_s=int(spec_m.get("timeout_s", 300)),
            contiene_sensibles=bool(spec_m.get("contiene_sensibles")),
            strict_region=str(spec_m.get("strict_region") or ""),
        )
    if carril in ("kaggle_gpu", "kaggle_tpu"):
        from . import kaggle_integracion

        spec_k = runtime_spec or {}
        return kaggle_integracion.ejecutar_kernel_headless(
            codigo,
            acelerador="tpu" if carril == "kaggle_tpu" else "gpu",
            dataset_sources=spec_k.get("dataset_sources"),
            task_id=task_id,
            turno=turno,
            timeout_s=int(spec_k.get("timeout_s", 900)),
            contiene_sensibles=bool(spec_k.get("contiene_sensibles")),
            strict_region=str(spec_k.get("strict_region") or ""),
        )
    if carril == "axion_arm64":
        from . import axion_physical_ai

        spec_ax = runtime_spec or {}
        return axion_physical_ai.ejecutar_en_axion_arm64_efimero(
            codigo,
            machine_type=str(spec_ax.get("machine_type") or axion_physical_ai.MAQUINA_AXION_DEFECTO),
            timeout_s=int(spec_ax.get("timeout_s", 300)),
            task_id=task_id,
            turno=turno,
        )
    if carril == "colab_mcp":
        return ejecutar_colab_gpu(codigo, acelerador=(runtime_spec or {}).get("gpu", "L4"), task_id=task_id, turno=turno)
    if carril == "vertex_sandbox":
        try:
            return ejecutar_vertex_sandbox(codigo, task_id=task_id, turno=turno)
        except Exception as exc:
            logging.info("Fallback automático de Vertex Sandbox a Cloud Run Job: %s", exc)
    spec = dict(runtime_spec or {})
    spec.setdefault("runtime", "python")
    spec.setdefault("comando_id", "python_script")
    spec.setdefault("entrypoint", "programa.py")
    spec.setdefault("timeout_s", 120)
    return ejecutar_cloud_run_job(
        [{"ruta": "programa.py", "contenido": codigo}],
        spec,
        task_id=task_id,
        turno=turno,
    )


def ejecutar_proyecto(
    archivos: list[dict],
    patron: str = "test*.py",
    directorio_evidencias: str | Path | None = None,
    arranque_web: bool = False,
    *,
    task_id: str = "",
    turno: int = 1,
    runtime_spec: dict | None = None,
) -> dict:
    """Ejecuta un proyecto completo (pruebas Python/Node, SQL, Shell o generación de artefactos /output) en Cloud Run."""
    if runtime_spec is None:
        independiente = "or27" in patron and "verificacion" in patron
        framework = contratos.detectar_framework(archivos, independiente=independiente)
        cmd_id = "python_pytest" if framework == "pytest" else "python_unittest"
        spec = {
            "runtime": "python",
            "comando_id": cmd_id,
            "patron_pruebas": patron,
            "arranque_web": bool(arranque_web),
            "timeout_s": 300,
        }
    else:
        spec = dict(runtime_spec)
        spec.setdefault("patron_pruebas", patron)
        spec.setdefault("arranque_web", bool(arranque_web))
    return ejecutar_cloud_run_job(
        archivos,
        spec,
        directorio_evidencias=directorio_evidencias,
        task_id=task_id,
        turno=turno,
    )
