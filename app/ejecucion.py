"""Ejecución de un único programa por stdin. Ningún directorio ni secreto del host se monta."""
from contextlib import contextmanager
from functools import lru_cache
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path

try:
    from . import wasi
except ImportError:
    wasi = None

from . import ejecucion_contratos as contratos

IMAGEN = "python:3.13-alpine"
IMAGEN_NODE = "node:22-alpine"
DOCKER = shutil.which("docker")
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LIMITE = 32768
TURNO = threading.Lock()
_CTX_TAREA = threading.local()


@contextmanager
def contexto_tarea(
    task_id: str,
    turno: int = 1,
    *,
    carril_preferido: str = "",
    contiene_sensibles: bool = False,
):
    previo = getattr(_CTX_TAREA, "actual", None)
    previo_meta = getattr(_CTX_TAREA, "meta", None)
    _CTX_TAREA.actual = (task_id, int(turno or 1))
    _CTX_TAREA.meta = {
        "carril_preferido": (carril_preferido or "").strip().casefold(),
        "contiene_sensibles": bool(contiene_sensibles),
    }
    try:
        yield
    finally:
        _CTX_TAREA.actual = previo
        _CTX_TAREA.meta = previo_meta


def obtener_contexto_tarea() -> tuple[str, int]:
    return getattr(_CTX_TAREA, "actual", None) or ("", 1)


def obtener_meta_contexto_tarea() -> dict:
    return dict(getattr(_CTX_TAREA, "meta", None) or {})


def _docker(*args):
    return [DOCKER, "--context", "desktop-linux", *args]


@lru_cache(maxsize=4)
def _imagen_por_tag(tag, minuto):
    if not DOCKER:
        return ""
    try:
        resultado = subprocess.run(_docker("image", "inspect", "--format", "{{.Id}}", tag),
                                   capture_output=True, timeout=6, creationflags=FLAGS)
        ident = resultado.stdout.decode("ascii", "ignore").strip()
        if resultado.returncode == 0 and re.fullmatch("sha256:[a-f0-9]{64}", ident):
            return ident
    except (OSError, subprocess.TimeoutExpired):
        pass
    return ""


def _imagen(minuto):
    return _imagen_por_tag(IMAGEN, minuto)


def _motor_resuelto():
    raw = (os.getenv("OR27_MOTOR_PRUEBAS") or "").strip().casefold()
    if raw in ("gcp", "azure", "local"):
        return raw
    if raw == "auto":
        from . import gcp_ejecucion
        return "gcp" if gcp_ejecucion.gcp_runner_disponible()[0] else "local"
    if raw:
        return raw
    if (os.getenv("OR27_DB_BACKEND") or "").strip().casefold() == "postgres":
        from . import gcp_ejecucion
        if gcp_ejecucion.gcp_runner_disponible()[0]:
            return "gcp"
    return "local"


def _carril_externo_listo(carril: str) -> dict | None:
    c = (carril or "").strip().casefold()
    if not c:
        return None
    from . import gcp_ejecucion

    if c in ("axion_arm64", "axion_spot", "gcp_axion"):
        from . import axion_physical_ai

        if axion_physical_ai.axion_runner_remoto_disponible():
            return {
                "disponible": True,
                "motor": "Google Axion Arm64 (c4a-highcpu-2 Spot · us-central1)",
                "detalle": "VM Spot efímera Armv9 en us-central1 (<= 15 min, 0 IAM) + auditoría multi-arch AAPCS64.",
            }
        return None
    if c in ("e2b_sandbox", "e2b_firecracker") and gcp_ejecucion.e2b_ejecucion_lista():
        return {"disponible": True, "motor": "E2B Firecracker MicroVM (<150ms)", "detalle": "MicroVM Firecracker aislada sin red."}
    if c in ("modal_gpu", "modal_sandbox") and gcp_ejecucion.modal_ejecucion_lista():
        return {"disponible": True, "motor": "Modal Serverless GPU (<2s)", "detalle": "Sandbox microVM gVisor sin red en Modal."}
    if c in ("kaggle_gpu", "kaggle_tpu") and gcp_ejecucion.kaggle_ejecucion_lista():
        return {"disponible": True, "motor": f"Kaggle Batch ({c})", "detalle": "Kernel privado sin red en Kaggle."}
    if c == "colab_mcp" and gcp_ejecucion.colab_configurado():
        return {"disponible": True, "motor": "Google Colab MCP GPU", "detalle": "Runtime GPU efímero en Google Colab."}
    return None


def disponible(carril_preferido: str = ""):
    modo = (os.getenv("OR27_MOTOR_PRUEBAS") or "auto").strip().casefold()
    if modo in ("gcp", "auto") and carril_preferido:
        ext = _carril_externo_listo(carril_preferido)
        if ext is not None:
            return ext
    if modo in ("gcp", "auto"):
        from . import gcp_ejecucion
        estado_gcp = gcp_ejecucion.disponible()
        if estado_gcp["disponible"]:
            return estado_gcp
    if _imagen(int(time.monotonic() // 60)):
        return dict(disponible=True, motor="Docker · Python 3.13",
                    detalle="Un programa sin red ni acceso a tus carpetas. Biblioteca estándar y hasta 32 KiB de salida.")
    if wasi and wasi.disponible():
        return dict(disponible=True, motor="Python WASI",
                    detalle="Python aislado, sin red ni carpetas del equipo. Hasta 32 KiB de salida.")
    return dict(disponible=False, motor="GCP Cloud Run",
                detalle="Aprovisiona el runner políglota en GCP (`python -m app.gcp_provision aprovisionar-runner`).")


def _contenedor(codigo, ident):
    nombre = "or27-" + uuid.uuid4().hex
    args = _docker("run", "--rm", "-i", "--pull=never", "--network=none", "--read-only",
                   "--user=65534:65534", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                   "--memory=128m", "--memory-swap=128m", "--cpus=0.75", "--pids-limit=16",
                   "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=8m", "--workdir=/tmp",
                   "--ulimit=cpu=8:9", "--log-driver=none", "--name", nombre,
                   ident, "python", "-I", "-B", "-X", "utf8", "-")
    proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, creationflags=FLAGS)
    salida = bytearray()
    exceso = threading.Event()

    def recibir():
        with proc.stdout as canal:
            while bloque := canal.read1(4096):
                if len(salida) + len(bloque) > LIMITE:
                    exceso.set()
                    return
                salida.extend(bloque)

    def enviar():
        try:
            with proc.stdin as canal:
                canal.write(codigo.encode("utf-8"))
        except (BrokenPipeError, OSError):
            pass

    lector = threading.Thread(target=recibir, daemon=True)
    lector.start()
    threading.Thread(target=enviar, daemon=True).start()
    fin = time.monotonic() + 25
    while proc.poll() is None and not exceso.wait(.08) and time.monotonic() < fin:
        pass
    agotado = proc.poll() is None
    if agotado:
        proc.kill()
        proc.wait(timeout=5)
        subprocess.run(_docker("rm", "-f", nombre), capture_output=True, timeout=12, creationflags=FLAGS)
    lector.join(timeout=3)
    if exceso.is_set() or agotado:
        return dict(ok=False, salida="", error="Se superó el límite de salida o el plazo de ejecución.")
    texto = salida.decode("utf-8", "replace").replace("\0", "�")
    if proc.returncode in (125, 126, 127) and texto.lower().startswith("docker"):
        raise ValueError("El motor de Docker no pudo iniciar el contenedor.")
    if proc.returncode:
        return dict(ok=False, salida="", error=texto or f"El programa terminó con código {proc.returncode}.")
    return dict(ok=True, salida=texto, error="")


def build_v1_activo():
    motor = _motor_resuelto()
    if motor == "gcp":
        return True
    return (motor == "azure"
            and (os.getenv("OR27_AZURE_PIPELINE") or "legacy").casefold() == "build-v1")


def arranque_web(plan, archivos=None):
    return build_v1_activo() and contratos.es_app_web(plan, archivos)


def contrato_web(plan, archivos=None):
    return contratos.CONTRATO_ARRANQUE_WEB if arranque_web(plan, archivos) else ""


def ejecutar_proyecto(
    archivos,
    patron="test*.py",
    directorio_evidencias=None,
    arranque_web=False,
    *,
    task_id="",
    turno=1,
    runtime_spec=None,
    carril_preferido="",
):
    if not task_id:
        task_id, turno = obtener_contexto_tarea()
    meta_ctx = obtener_meta_contexto_tarea()
    carril_eff = (carril_preferido or str((runtime_spec or {}).get("runtime") or "") or meta_ctx.get("carril_preferido") or "").strip().casefold()
    pii_eff = bool((runtime_spec or {}).get("contiene_sensibles") or meta_ctx.get("contiene_sensibles"))
    if runtime_spec is None and carril_eff and carril_eff not in ("auto", "cloud_run_job"):
        runtime_spec = {"runtime": carril_eff, "contiene_sensibles": pii_eff}
    modo_env = (os.getenv("OR27_MOTOR_PRUEBAS") or "auto").strip().casefold()
    if modo_env in ("gcp", "auto") and carril_eff and carril_eff not in ("auto", "cloud_run_job"):
        es_axion_gcp = carril_eff in ("axion_arm64", "axion_spot", "gcp_axion")
        if (es_axion_gcp or not pii_eff) and _carril_externo_listo(carril_eff) is not None:
            from . import gcp_ejecucion
            return gcp_ejecucion.ejecutar_proyecto(
                archivos, patron, directorio_evidencias, arranque_web,
                task_id=task_id, turno=turno, runtime_spec=runtime_spec,
            )
    motor = _motor_resuelto()
    if motor == "gcp":
        from . import gcp_ejecucion
        return gcp_ejecucion.ejecutar_proyecto(
            archivos, patron, directorio_evidencias, arranque_web,
            task_id=task_id, turno=turno, runtime_spec=runtime_spec,
        )
    if motor == "azure":
        pipeline = (os.getenv("OR27_AZURE_PIPELINE") or "legacy").casefold()
        if pipeline == "build-v1":
            from . import azure_build
            remoto = azure_build.ejecutar_proyecto(archivos, patron, directorio_evidencias, arranque_web)
        elif pipeline == "legacy":
            from . import azure_recursos
            remoto = azure_recursos.ejecutar_proyecto(archivos, patron)
        else:
            return contratos.resultado("contrato_invalido", "OR27_AZURE_PIPELINE debe ser legacy o build-v1.", motor="azure")
        return contratos.normalizar_resultado(remoto)
    if motor != "local":
        return dict(ok=None, salida="", error="OR27_MOTOR_PRUEBAS debe ser gcp, auto, local o azure.", motor=motor)
    with TURNO:
        ident = _imagen(int(time.monotonic() // 60))
        if not ident:
            return dict(ok=None, salida="", error="Docker no está disponible para ejecutar el proyecto.", motor="Docker")
        with tempfile.TemporaryDirectory(prefix="or27-proyecto-") as tmp:
            base = Path(tmp)
            for archivo in archivos:
                ruta = (base / archivo["ruta"]).resolve()
                if not ruta.is_relative_to(base.resolve()):
                    raise ValueError("Ruta de proyecto inválida")
                ruta.parent.mkdir(parents=True, exist_ok=True)
                ruta.write_text(archivo["contenido"], encoding="utf-8")
            nombre = "or27-pruebas-" + uuid.uuid4().hex
            args = _docker("run", "--rm", "--network=none", "--read-only", "--pull=never",
                           "--user=65534:65534", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                           "--memory=256m", "--memory-swap=256m", "--cpus=0.75", "--pids-limit=32",
                           "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=32m", "--workdir=/trabajo",
                           "--ulimit=cpu=35:36", "--log-driver=none", "--name", nombre,
                           "-v", base.as_posix() + ":/trabajo:ro", ident,
                           "python", "-B", "-X", "utf8", "-m", "unittest", "discover",
                           "-s", "/trabajo", "-t", "/trabajo", "-p", patron, "-v")
            try:
                proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, creationflags=FLAGS)
            except OSError as exc:
                raise ValueError("No se pudo iniciar el contenedor de pruebas.") from exc
            salida = bytearray()
            exceso = threading.Event()

            def recibir():
                with proc.stdout as canal:
                    while bloque := canal.read1(4096):
                        if len(salida) + len(bloque) > LIMITE:
                            exceso.set()
                            return
                        salida.extend(bloque)

            lector = threading.Thread(target=recibir, daemon=True)
            lector.start()
            fin = time.monotonic() + 40
            try:
                while proc.poll() is None and not exceso.wait(.08) and time.monotonic() < fin:
                    pass
                agotado = proc.poll() is None
                if agotado:
                    proc.kill()
                proc.wait(timeout=5)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    subprocess.run(_docker("rm", "-f", nombre), capture_output=True, timeout=12,
                                   creationflags=FLAGS)
            lector.join(timeout=3)
            texto = salida.decode("utf-8", "replace").replace("\0", "�")
            if exceso.is_set() or agotado:
                return dict(ok=False, salida="", error="Las pruebas superaron el tiempo o la salida permitida.",
                            motor="Docker · Python 3.13")
            if proc.returncode in (125, 126, 127):
                return dict(ok=None, salida="", error=texto or "Docker no pudo iniciar las pruebas.",
                            motor="Docker · Python 3.13")
            if "Ran 0 tests" in texto and "NO TESTS RAN" in texto:
                return dict(ok=None, salida=texto[-LIMITE:], error="No se descubrieron pruebas unittest.",
                            motor="Docker · Python 3.13")
            return dict(ok=proc.returncode == 0, salida=texto[-LIMITE:],
                        error="" if proc.returncode == 0 else texto[-4000:], motor="Docker · Python 3.13")


def ejecutar(codigo, *, task_id="", turno=1, runtime_spec=None):
    if not task_id:
        task_id, turno = obtener_contexto_tarea()
    meta_ctx = obtener_meta_contexto_tarea()
    if runtime_spec is None and meta_ctx.get("carril_preferido") and meta_ctx["carril_preferido"] not in ("auto", "cloud_run_job"):
        runtime_spec = {
            "runtime": meta_ctx["carril_preferido"],
            "contiene_sensibles": bool(meta_ctx.get("contiene_sensibles")),
        }
    modo = (os.getenv("OR27_MOTOR_PRUEBAS") or "auto").strip().casefold()
    if modo in ("gcp", "auto"):
        from . import gcp_ejecucion

        rt_solicitado = str((runtime_spec or {}).get("runtime") or "").strip().casefold()
        es_axion_gcp = rt_solicitado in ("axion_arm64", "axion_spot", "gcp_axion")
        bloqueado_ext = bool((runtime_spec or {}).get("contiene_sensibles") or (runtime_spec or {}).get("strict_region"))
        if rt_solicitado and (es_axion_gcp or not bloqueado_ext) and _carril_externo_listo(rt_solicitado) is not None:
            return gcp_ejecucion.ejecutar_programa(codigo, task_id=task_id, turno=turno, runtime_spec=runtime_spec)
        if gcp_ejecucion.gcp_runner_disponible()[0]:
            return gcp_ejecucion.ejecutar_programa(codigo, task_id=task_id, turno=turno, runtime_spec=runtime_spec)
    with TURNO:
        ident = _imagen(int(time.monotonic() // 60))
        if ident:
            try:
                return dict(_contenedor(codigo, ident), motor="Docker · Python 3.13")
            except (OSError, ValueError, subprocess.TimeoutExpired):
                if not (wasi and wasi.disponible()):
                    raise ValueError("No se pudo ejecutar el contenedor de Python.")
        if wasi and wasi.disponible():
            return dict(wasi.ejecutar(codigo), motor="Python WASI")
        raise ValueError(disponible()["detalle"])


_PATRON_TEST_NODE_RE = re.compile(
    r"(?:^|/)(?:test[_.-][^/]+|[^/]+\.(?:test|spec))\.(?:m?js|cjs|m?ts)$",
    re.I,
)


def detectar_pruebas_node(archivos: list[dict]) -> list[str]:
    """Descubre rutas de pruebas Node.js / TypeScript (`*.test.ts`, `*.test.mjs`, `*.test.js`, `test_*.ts`)."""
    rutas = []
    for item in archivos or ():
        r = str(item.get("ruta") or "").strip()
        if r and _PATRON_TEST_NODE_RE.search(r):
            rutas.append(r)
    return sorted(dict.fromkeys(rutas))


def ejecutar_pruebas_node_aisladas(
    archivos: list[dict],
    *,
    timeout_s: float = 25.0,
    task_id: str = "",
    turno: int = 1,
) -> dict:
    """Ejecuta suites `node:test` de JS/TS exclusivamente en contenedor aislado (Cloud Run Polyglot Runner o Docker `node:22-alpine`), jamás directo en host (U-1.1)."""
    if not task_id:
        task_id, turno = obtener_contexto_tarea()

    archivos_test = detectar_pruebas_node(archivos)
    if not archivos_test:
        return {"ok": None, "salida": "", "error": "No se descubrieron archivos *.test.{js,mjs,ts}.", "motor": "Node.js --test (contenedor)"}

    tiene_ts = any(
        r.casefold().endswith((".ts", ".mts")) or str(a.get("ruta") or "").casefold().endswith((".ts", ".mts"))
        for r in archivos_test
        for a in (archivos or ())
    )

    if _motor_resuelto() == "gcp":
        from . import gcp_ejecucion

        res_gcp = gcp_ejecucion.ejecutar_proyecto(
            archivos,
            patron="*.test.*",
            task_id=task_id,
            turno=turno,
            runtime_spec={
                "runtime": "node",
                "comando_id": "node_test",
                "timeout_s": int(max(10, min(300, float(timeout_s)))),
                "archivos_test": archivos_test,
            },
        )
        return {**res_gcp, "archivos_ejecutados": archivos_test}

    ident_node = _imagen_por_tag(IMAGEN_NODE, int(time.monotonic() // 60))
    if not ident_node:
        return {
            "ok": None,
            "salida": "",
            "error": (
                "Ejecución directa de node.exe en host deshabilitada por política Zero-Trust (U-1.1): "
                "aprovisiona Cloud Run Polyglot Runner o la imagen Docker local `node:22-alpine`."
            ),
            "motor": "Contenedor Node.js no disponible",
            "archivos_ejecutados": archivos_test,
        }

    with TURNO:
        with tempfile.TemporaryDirectory(prefix="or27-node-test-", ignore_cleanup_errors=True) as tmp:
            base = Path(tmp).resolve()
            for archivo in archivos or ():
                ruta = (base / archivo["ruta"]).resolve()
                if not ruta.is_relative_to(base):
                    raise ValueError("Ruta de proyecto inválida en pruebas Node.")
                ruta.parent.mkdir(parents=True, exist_ok=True)
                ruta.write_text(archivo["contenido"], encoding="utf-8")

            nombre = "or27-node-" + uuid.uuid4().hex
            cmd_node = ["node", "--no-warnings"]
            if tiene_ts:
                cmd_node.append("--experimental-strip-types")
            cmd_node.extend(["--test", *archivos_test])

            args = _docker(
                "run",
                "--rm",
                "--network=none",
                "--read-only",
                "--pull=never",
                "--user=65534:65534",
                "--cap-drop=ALL",
                "--security-opt=no-new-privileges",
                "--memory=256m",
                "--memory-swap=256m",
                "--cpus=0.75",
                "--pids-limit=32",
                "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=32m",
                "--workdir=/trabajo",
                "--log-driver=none",
                "--name",
                nombre,
                "-v",
                base.as_posix() + ":/trabajo:ro",
                ident_node,
                *cmd_node,
            )
            try:
                res = subprocess.run(
                    args,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    timeout=timeout_s,
                    creationflags=FLAGS,
                )
            except subprocess.TimeoutExpired:
                subprocess.run(_docker("rm", "-f", nombre), capture_output=True, timeout=12, creationflags=FLAGS)
                return {
                    "ok": False,
                    "salida": "",
                    "error": f"Las pruebas Node/TypeScript en contenedor superaron el plazo de {timeout_s}s.",
                    "motor": "Docker · Node.js 22 (--network=none)",
                    "archivos_ejecutados": archivos_test,
                }
            except OSError as exc:
                return {"ok": None, "salida": "", "error": str(exc), "motor": "Docker · Node.js 22"}

            texto = ((res.stdout or b"") + (res.stderr or b"")).decode("utf-8", "replace")
            if res.returncode in (125, 126, 127):
                return {"ok": None, "salida": "", "error": texto[-4000:], "motor": "Docker · Node.js 22"}
            return {
                "ok": res.returncode == 0,
                "salida": texto[-LIMITE:],
                "error": "" if res.returncode == 0 else texto[-4000:],
                "motor": "Docker · Node.js 22 (--network=none)",
                "archivos_ejecutados": archivos_test,
            }
