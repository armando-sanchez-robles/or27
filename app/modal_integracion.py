"""Integración Serverless GPU Instantánea (<2 s) con Modal.com en OR27 (Fase 2.1 · ADR-018).

Capacidades e Invariantes Zero-Trust:
1. Custodia cifrada con Windows DPAPI (`%LOCALAPPDATA%\\OR27\\seguridad\\modal-token.dpapi`), sin escribir
   jamás tokens `ak-*` / `as-*` ni perfiles personales en archivos de texto plano ni en Git/logs.
2. Ejecución aislada en microVMs `gVisor` vía `modal.Sandbox.create(..., block_network=True)` (0 acceso a Internet
   por defecto, `sb.terminate()` garantizado en `finally:` para cero segundos huérfanos).
3. Prohibición de fijado regional (`region=` / `cloud=`) por defecto para evitar multiplicadores `1.25x-2.0x`.
4. Confinamiento Enterprise: bloquea tareas con `contiene_sensibles=True` (`G0` / DLP L1) o `strict_region`
   (reservándolas exclusivamente a `or27-lab-2026` bajo términos GCP Enterprise).
5. Tope preventivo duro local en `$28.00 USD/mes` (`inventario/precios_modelos.json`) sobre los `$30.00 USD/mes`
   gratuitos recurrentes del plan Modal Starter, garantizando desembolso neto `$0.00`.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import time
from typing import Callable

from . import compuertas, estado as db, eventos, finops, seguridad_llm
from .seguridad_azure import desproteger, proteger, restringir_acl

MODAL_APP_SANDBOX = "or27-serverless-gpu-runner"
GPUS_MODAL_SOPORTADAS = (
    "T4",
    "L4",
    "A10G",
    "L40S",
    "A100-40GB",
    "A100-80GB",
    "H100",
    "H200",
    "B200",
    "CPU",
)
_ALIAS_GPU_MODAL = {
    "t4": "T4",
    "modal_t4": "T4",
    "modal_gpu": "T4",
    "gpu": "T4",
    "l4": "L4",
    "modal_l4": "L4",
    "a10": "A10G",
    "a10g": "A10G",
    "l40s": "L40S",
    "a100": "A100-40GB",
    "a100-40gb": "A100-40GB",
    "a100_40gb": "A100-40GB",
    "a100-80gb": "A100-80GB",
    "a100_80gb": "A100-80GB",
    "h100": "H100",
    "h200": "H200",
    "b200": "B200",
    "cpu": "CPU",
}
_CAMPO_TARIFA_POR_GPU = {
    "T4": "t4_segundo_usd",
    "L4": "l4_segundo_usd",
    "A10G": "a10g_segundo_usd",
    "L40S": "l40s_segundo_usd",
    "A100-40GB": "a100_40gb_segundo_usd",
    "A100-80GB": "a100_80gb_segundo_usd",
    "H100": "h100_segundo_usd",
    "H200": "h200_segundo_usd",
    "B200": "b200_segundo_usd",
    "CPU": "",
}

_PATRON_TOKEN_ID = re.compile(r"^ak-[A-Za-z0-9]{20,32}$")
_PATRON_TOKEN_SECRET = re.compile(r"^as-[A-Za-z0-9]{20,32}$")
_PATRON_PERFIL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
_PATRONES_CODIGO_PROHIBIDO_MODAL = (
    ("MODAL_HOST_SECRETS", re.compile(r"\b(?:modal\.Secret|MODAL_TOKEN_SECRET|MODAL_TOKEN_ID)\b")),
    ("GCP_CREDENTIALS_ACCESS", re.compile(r"\b(?:GOOGLE_APPLICATION_CREDENTIALS|gcloud\s+auth)\b")),
)
_LOCK_TELEMETRIA_MODAL = threading.Lock()


class ErrorModalOR27(RuntimeError):
    """Error operativo sanitizado de Modal (jamás incluye `ak-*` ni `as-*`)."""


class ErrorSeguridadModal(PermissionError):
    """Violación de frontera Zero-Trust, PII/residencia regional o multiplicador de región no autorizado."""


class ErrorCuotaModalPreventiva(PermissionError):
    """Se alcanzó el tope preventivo mensual ($28.00 / $30.00 USD) de Modal Starter."""


def ruta_secreto_modal() -> Path:
    override = (os.getenv("OR27_MODAL_SECRET_PATH") or "").strip()
    if override:
        return Path(override)
    if os.name == "nt" and os.getenv("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "modal-token.dpapi"
    base_posix = Path(os.getenv("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base_posix / "or27" / "seguridad" / "modal-token.sec"


def validar_formato_credencial_modal(token_id: str | bytes, token_secret: str | bytes) -> tuple[str, str]:
    """Valida `ak-*` y `as-*` rechazando corrupción BOM/UTF-16 sin exponer jamás los secretos en errores."""
    limpios: list[str] = []
    for etiqueta, crudo, patron in (
        ("token_id (ak-*)", token_id, _PATRON_TOKEN_ID),
        ("token_secret (as-*)", token_secret, _PATRON_TOKEN_SECRET),
    ):
        if isinstance(crudo, bytes):
            if crudo.startswith((b"\xff\xfe", b"\xfe\xff", b"\xef\xbb\xbf")):
                raise ErrorModalOR27(f"El {etiqueta} de Modal contiene marca BOM; usa UTF-8 puro sin BOM.")
            try:
                txt = crudo.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ErrorModalOR27(f"El {etiqueta} de Modal no es UTF-8 válido.") from exc
        else:
            txt = str(crudo or "")
        if txt.startswith("\ufeff") or "\x00" in txt:
            raise ErrorModalOR27(f"Se detectó BOM o bytes nulos en {etiqueta} de Modal.")
        val = txt.strip()
        if not patron.fullmatch(val):
            raise ErrorModalOR27(f"Formato inválido para {etiqueta} de Modal.")
        limpios.append(val)
    return limpios[0], limpios[1]


def huella_credencial_modal(token_id: str, token_secret: str) -> str:
    return hashlib.sha256(f"{token_id}:{token_secret}".encode("ascii")).hexdigest()[:12]


def _proteger_blob_modal(raw: bytes) -> tuple[bytes, str]:
    if os.name == "nt":
        return proteger(raw), "dpapi_windows"
    sobre = json.dumps({"modo": "posix_0600", "b64": base64.b64encode(raw).decode("ascii")}).encode("utf-8")
    return sobre, "posix_0600"


def _desproteger_blob_modal(blob: bytes) -> bytes:
    if os.name == "nt":
        return desproteger(blob)
    datos = json.loads(blob.decode("utf-8"))
    if not isinstance(datos, dict) or datos.get("modo") != "posix_0600":
        raise ErrorModalOR27("Sobre de credencial local de Modal inválido.")
    return base64.b64decode(str(datos.get("b64") or ""))


def guardar_credencial_modal_dpapi(
    token_id: str | bytes,
    token_secret: str | bytes,
    *,
    profile: str = "",
    nombre_token: str = "or27-modal-token",
    ruta: Path | None = None,
) -> dict:
    """Cifra y sella `token_id` + `token_secret` en DPAPI fuera de Git y OneDrive. Cero secretos en retorno."""
    tid, tsec = validar_formato_credencial_modal(token_id, token_secret)
    perf_limpio = (profile or "").strip()
    if perf_limpio and not _PATRON_PERFIL.fullmatch(perf_limpio):
        raise ErrorModalOR27("Nombre de perfil Modal inválido.")

    destino = Path(ruta) if ruta is not None else ruta_secreto_modal()
    destino.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        restringir_acl(destino.parent)
    else:
        os.chmod(destino.parent, 0o700)

    payload = {
        "provider": "modal",
        "token_name": (nombre_token or "or27-modal-token").strip()[:80],
        "profile": perf_limpio,
        "token_id": tid,
        "token_secret": tsec,
        "updated_at": time.time(),
    }
    cifrado, esquema = _proteger_blob_modal(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    temporal: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=destino.parent, prefix="modal-", delete=False) as fh:
            temporal = Path(fh.name)
            fh.write(cifrado)
            fh.flush()
            os.fsync(fh.fileno())
        if os.name == "nt":
            restringir_acl(temporal)
        else:
            os.chmod(temporal, 0o600)
        os.replace(temporal, destino)
    finally:
        if temporal is not None and temporal.exists():
            temporal.unlink(missing_ok=True)

    return {
        "configurado": True,
        "almacen": esquema,
        "ruta_almacen": str(destino),
        "token_name": payload["token_name"],
        "profile_configurado": bool(perf_limpio),
        "fingerprint_sha256_12": huella_credencial_modal(tid, tsec),
    }


def obtener_credencial_modal(*, ruta: Path | None = None) -> dict:
    """Recupera en memoria la credencial cifrada de Modal desde DPAPI (o variables efímeras de prueba)."""
    env_id = (os.getenv("OR27_MODAL_TOKEN_ID") or "").strip()
    env_sec = (os.getenv("OR27_MODAL_TOKEN_SECRET") or "").strip()
    if env_id and env_sec and ruta is None:
        tid, tsec = validar_formato_credencial_modal(env_id, env_sec)
        return {
            "token_id": tid,
            "token_secret": tsec,
            "token_name": "env-override",
            "fuente": "env_or27",
            "fingerprint_sha256_12": huella_credencial_modal(tid, tsec),
        }

    origen = Path(ruta) if ruta is not None else ruta_secreto_modal()
    if not origen.is_file():
        raise ErrorModalOR27("No hay credencial de Modal sellada en DPAPI.")
    try:
        raw = _desproteger_blob_modal(origen.read_bytes())
        datos = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise ErrorModalOR27("No se pudo descifrar el almacén DPAPI de Modal.") from exc
    tid, tsec = validar_formato_credencial_modal(datos.get("token_id", ""), datos.get("token_secret", ""))
    return {
        "token_id": tid,
        "token_secret": tsec,
        "token_name": str(datos.get("token_name") or "or27-modal-token"),
        "fuente": "dpapi_local",
        "fingerprint_sha256_12": huella_credencial_modal(tid, tsec),
    }


def sdk_modal_instalado() -> bool:
    try:
        import importlib.util

        return importlib.util.find_spec("modal") is not None
    except Exception:
        return False


def normalizar_gpu_modal(gpu: str | None) -> str:
    clave = (gpu or "T4").strip()
    if not clave:
        return "T4"
    resuelta = _ALIAS_GPU_MODAL.get(clave.casefold())
    if resuelta:
        return resuelta
    mayus = clave.upper()
    if mayus in GPUS_MODAL_SOPORTADAS:
        return mayus
    raise ValueError(f"GPU Modal no soportada: {gpu!r}. Opciones válidas: {', '.join(GPUS_MODAL_SOPORTADAS)}")


def calcular_costo_segundos_modal(
    duracion_segundos: float,
    *,
    gpu: str = "T4",
    cpu_cores: float = 2.0,
    memoria_gib: float = 4.0,
    catalogo: dict | None = None,
) -> float:
    """Calcula el costo exacto al segundo de Modal leyendo tarifas únicamente de `inventario/precios_modelos.json`."""
    cat = catalogo or finops.cargar_catalogo_precios()
    tarifas = cat.get("cuotas_modal") if isinstance(cat.get("cuotas_modal"), dict) else {}
    gpu_norm = normalizar_gpu_modal(gpu)
    seg = max(0.0, float(duracion_segundos))
    campo_gpu = _CAMPO_TARIFA_POR_GPU.get(gpu_norm, "")
    tasa_gpu = float(tarifas.get(campo_gpu, 0.0)) if campo_gpu else 0.0
    tasa_cpu = float(tarifas.get("vcpu_segundo_usd", 0.0))
    tasa_mem = float(tarifas.get("gib_segundo_usd", 0.0))
    total = seg * (tasa_gpu + (max(0.125, float(cpu_cores)) * tasa_cpu) + (max(0.25, float(memoria_gib)) * tasa_mem))
    return round(total, 8)


def auditar_seguridad_carga_modal(
    codigo: str,
    *,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    region_fijada: str = "",
    permitir_multiplicador_region: bool = False,
    block_network: bool = True,
    permitir_egress_explicito: bool = False,
) -> None:
    """Aplica la frontera Zero-Trust antes de enviar código Python/CUDA a Modal."""
    if contiene_sensibles:
        raise ErrorSeguridadModal(
            "Carga bloqueada en Modal: G0 detectó PII o datos sensibles (ejecución confinada a GCP Enterprise)."
        )
    if (strict_region or "").strip():
        raise ErrorSeguridadModal(
            f"Carga bloqueada en Modal por política strict_region_residency ({strict_region!r}); usa GCP us-central1."
        )
    if (region_fijada or "").strip() and not permitir_multiplicador_region:
        raise ErrorSeguridadModal(
            "Fijar región/nube en Modal aplica multiplicador 1.25x-2.0x; prohibido por política FinOps de OR27."
        )
    if not block_network and not permitir_egress_explicito:
        raise ErrorSeguridadModal(
            "Los sandboxes de Modal en OR27 exigen block_network=True (0 acceso a Internet por defecto)."
        )
    g0 = compuertas.evaluar_g0(codigo[:24000] if len(codigo) >= 3 else "ok_placeholder")
    if g0["contiene_sensibles"] or seguridad_llm.redactar_pii_y_secretos_l1(codigo)["total_redacciones"] > 0:
        raise ErrorSeguridadModal("El código contiene PII o credenciales detectadas por G0 / DLP L1.")
    for cod_regla, patron in _PATRONES_CODIGO_PROHIBIDO_MODAL:
        if patron.search(codigo or ""):
            raise ErrorSeguridadModal(f"Patrón prohibido en sandbox Modal ({cod_regla}).")


def _ejecutar_en_sdk_modal_real(
    *,
    token_id: str,
    token_secret: str,
    codigo: str,
    gpu_norm: str,
    paquetes_pip: tuple[str, ...],
    timeout_s: int,
    block_network: bool,
    cpu_cores: float,
    memoria_mib: int,
) -> dict:
    os.environ.setdefault("MODAL_IMAGE_BUILDER_VERSION", "2025.06")
    import modal

    try:
        from modal import config as modal_cfg

        if hasattr(modal_cfg, "config") and isinstance(modal_cfg.config, dict):
            if not modal_cfg.config.get("image_builder_version"):
                modal_cfg.config["image_builder_version"] = "2025.06"
    except Exception:
        pass

    client = modal.Client.from_credentials(token_id, token_secret)
    app = modal.App.lookup(MODAL_APP_SANDBOX, create_if_missing=True, client=client)
    imagen = modal.Image.debian_slim(python_version="3.12")
    if paquetes_pip:
        imagen = imagen.pip_install(*paquetes_pip)

    kwargs_sb: dict = {
        "app": app,
        "image": imagen,
        "timeout": max(10, min(3600, int(timeout_s))),
        "block_network": bool(block_network),
        "cpu": float(cpu_cores),
        "memory": int(memoria_mib),
        "client": client,
    }
    if gpu_norm != "CPU":
        kwargs_sb["gpu"] = gpu_norm

    t0 = time.monotonic()
    sb = modal.Sandbox.create(**kwargs_sb)
    try:
        codigo_b64 = base64.b64encode(codigo.encode("utf-8")).decode("ascii")
        bootstrap = (
            "import base64, pathlib, subprocess, sys\n"
            "pathlib.Path('/workspace').mkdir(parents=True, exist_ok=True)\n"
            "pathlib.Path('/output').mkdir(parents=True, exist_ok=True)\n"
            f"pathlib.Path('/workspace/programa.py').write_bytes(base64.b64decode('{codigo_b64}'))\n"
            "p = subprocess.run([sys.executable, '-X', 'utf8', '-B', '/workspace/programa.py'], cwd='/workspace')\n"
            "raise SystemExit(p.returncode)\n"
        )
        proc = sb.exec("python3", "-c", bootstrap, timeout=max(5, min(3600, int(timeout_s))))
        stdout_txt = proc.stdout.read()
        stderr_txt = proc.stderr.read()
        proc.wait()
        rc = int(proc.returncode if proc.returncode is not None else 1)
    finally:
        try:
            sb.terminate()
        except Exception:
            pass
    duracion = max(0.05, time.monotonic() - t0)
    return {
        "returncode": rc,
        "stdout": str(stdout_txt or ""),
        "stderr": str(stderr_txt or ""),
        "duracion_s": duracion,
    }


def ejecutar_sandbox_modal(
    codigo: str,
    *,
    gpu: str = "T4",
    paquetes_pip: list[str] | tuple[str, ...] = (),
    task_id: str = "",
    turno: int = 1,
    timeout_s: int = 300,
    cpu_cores: float = 2.0,
    memoria_mib: int = 4096,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    region_fijada: str = "",
    permitir_multiplicador_region: bool = False,
    block_network: bool = True,
    permitir_egress_explicito: bool = False,
    ruta_secreto: Path | None = None,
    sandbox_runner: Callable[..., dict] | None = None,
) -> dict:
    """Ejecuta Python/CUDA en un Sandbox aislado de Modal (`block_network=True`) respetando el tope de $28/mes."""
    if not (codigo or "").strip():
        raise ValueError("El código a ejecutar en Modal no puede estar vacío.")

    gpu_norm = normalizar_gpu_modal(gpu)
    auditar_seguridad_carga_modal(
        codigo,
        contiene_sensibles=contiene_sensibles,
        strict_region=strict_region,
        region_fijada=region_fijada,
        permitir_multiplicador_region=permitir_multiplicador_region,
        block_network=block_network,
        permitir_egress_explicito=permitir_egress_explicito,
    )

    plazo_s = max(10, min(1800, int(timeout_s)))
    mem_gib = max(0.25, float(memoria_mib) / 1024.0)
    # Peor caso: el contenedor corre el plazo completo. Se aparta ese costo en la bolsa con una
    # reserva atómica antes de arrancar; dos ejecuciones simultáneas no pueden gastar el mismo saldo.
    costo_reserva_usd = calcular_costo_segundos_modal(
        float(plazo_s),
        gpu=gpu_norm,
        cpu_cores=cpu_cores,
        memoria_gib=mem_gib,
    )
    guarda = finops.reservar_bolsa_creditos_api(
        "modal-compute",
        costo_peor_caso_usd=costo_reserva_usd,
        timeout_operacion_s=plazo_s,
    )
    if not guarda["permitido"]:
        raise ErrorCuotaModalPreventiva(
            f"Tope preventivo mensual de Modal alcanzado (${guarda['consumido_mes_usd']:.2f} + "
            f"${costo_reserva_usd:.2f} > ${guarda['tope_preventivo_usd']:.2f} USD de $30.00 gratis)."
        )

    try:
        cred = obtener_credencial_modal(ruta=ruta_secreto)
        pkgs_limpios = tuple(
            p.strip()
            for p in (paquetes_pip or ())
            if isinstance(p, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._\[\]<>=!,-]{0,80}", p.strip())
        )

        if task_id:
            eventos.BUS.emitir(
                task_id,
                "SANDBOX_STATE",
                {"state": "asignando_gpu_modal", "lane": "modal_gpu", "gpu": gpu_norm, "block_network": bool(block_network)},
                turno=turno,
                actor="modal-gpu",
            )

        runner = sandbox_runner or _ejecutar_en_sdk_modal_real
        try:
            res_raw = runner(
                token_id=cred["token_id"],
                token_secret=cred["token_secret"],
                codigo=codigo,
                gpu_norm=gpu_norm,
                paquetes_pip=pkgs_limpios,
                timeout_s=plazo_s,
                block_network=block_network,
                cpu_cores=float(cpu_cores),
                memoria_mib=int(memoria_mib),
            )
        except (ErrorModalOR27, ErrorSeguridadModal, ErrorCuotaModalPreventiva):
            raise
        except Exception as exc:
            # Sanitizar cualquier posible eco accidental del secreto antes de propagar
            msg = seguridad_llm.redactar_pii_y_secretos_l1(str(exc))["texto"]
            raise ErrorModalOR27(f"Fallo ejecutando sandbox en Modal ({gpu_norm}): {msg[:350]}") from exc
        finally:
            if task_id:
                eventos.BUS.emitir(
                    task_id,
                    "SANDBOX_STATE",
                    {"state": "limpio", "lane": "modal_gpu"},
                    turno=turno,
                    actor="modal-gpu",
                )

        rc = int(res_raw.get("returncode", 1))
        duracion_s = max(0.01, float(res_raw.get("duracion_s") or 0.1))
        stdout_clean = seguridad_llm.redactar_pii_y_secretos_l1(str(res_raw.get("stdout") or ""), redactar_emails=False)["texto"]
        stderr_clean = seguridad_llm.redactar_pii_y_secretos_l1(str(res_raw.get("stderr") or ""), redactar_emails=False)["texto"]
        costo_real_usd = calcular_costo_segundos_modal(
            duracion_s,
            gpu=gpu_norm,
            cpu_cores=cpu_cores,
            memoria_gib=mem_gib,
        )

        reg_finops = finops.registrar_uso_y_costo(
            task_id=task_id or "modal-directo",
            turno=turno,
            agent_role="ejecutor_sandbox",
            proveedor_cli="modal-compute",
            modelo=f"modal-sandbox-{gpu_norm.lower()}",
            familia="infra",
            region="global",
            token_source="compute",
            costo_reportado_proveedor_usd=costo_real_usd,
            emitir_sse=bool(task_id),
        )
    finally:
        # El costo real ya quedó en cost_ledger (o la ejecución falló): se suelta lo apartado.
        finops.liberar_reserva_cuota_conector(guarda["reserva_id"])

    if task_id and (stdout_clean or stderr_clean):
        eventos.BUS.emitir_consola(
            task_id,
            stdout_clean if rc == 0 else (stderr_clean or stdout_clean),
            canal="stdout" if rc == 0 else "stderr",
            turno=turno,
            actor="modal-gpu",
        )

    ok = rc == 0
    combinado_err = (stderr_clean + ("\n" + stdout_clean if stdout_clean else "")).strip()
    return {
        "ok": ok,
        "categoria": "exito" if ok else "pruebas_fallidas",
        "returncode": rc,
        "salida": stdout_clean[:32768] if ok else "",
        "error": "" if ok else (combinado_err[:32768] or f"El proceso en Modal terminó con código {rc}."),
        "duracion_s": round(duracion_s, 3),
        "gpu": gpu_norm,
        "block_network": bool(block_network),
        "costo_credito_modal_usd": costo_real_usd,
        "desembolso_neto_usd": reg_finops["desembolso_neto_usd"],
        "motor": f"Modal Serverless Sandbox · {gpu_norm} (block_network=True)",
    }


def estado_modal(*, ruta_secreto: Path | None = None) -> dict:
    """Devuelve estado operativo, disponibilidad SDK/DPAPI y consumo mensual frente al tope de $28/$30 USD."""
    cred_ok = False
    fuente = "no_configurado"
    huella = ""
    try:
        cred = obtener_credencial_modal(ruta=ruta_secreto)
        cred_ok = True
        fuente = cred["fuente"]
        huella = cred["fingerprint_sha256_12"]
    except ErrorModalOR27:
        pass

    sdk_ok = sdk_modal_instalado()
    cuota = finops.verificar_tope_bolsa_creditos_api("modal-compute")

    return {
        "proveedor": "modal",
        "plan": "Starter ($30.00 USD/mes créditos recurrentes gratuitos)",
        "credencial_configurada": cred_ok,
        "fuente_credencial": fuente,
        "fingerprint_sha256_12": huella,
        "sdk_instalado": sdk_ok,
        "listo": bool(cred_ok and sdk_ok and cuota["permitido"]),
        "gpus_soportadas": list(GPUS_MODAL_SOPORTADAS),
        "politica_zero_trust": {
            "block_network_default": True,
            "region_pinning_bloqueado": True,
            "pii_y_strict_region_bloqueados": True,
        },
        "cuota_mensual": cuota,
    }
