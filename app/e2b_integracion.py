"""Integración Zero-Trust de E2B Firecracker MicroVMs (<150 ms) y E2B Desktop Linux GUI en OR27 (Fase 2.10 · ADR-030).

Garantías arquitectónicas y financieras:
1. Custodia primaria cifrada con Windows DPAPI (`%LOCALAPPDATA%\\OR27\\seguridad\\e2b-token.dpapi`) fuera de Git y OneDrive,
   con compatibilidad transparente con `E2B_API_KEY` en entorno o archivo `.env` local ignorado por Git (cero secretos
   impresos, versionados o filtrados en logs).
2. Bolsa gratuita Hobby de **$100.00 USD de crédito inicial** (sin tarjeta), protegida por una guarda acumulada histórica
   (`desde_ventana=0.0` en `cost_ledger`, `provider="e2b-sandbox"`) con tope preventivo duro en **$90.00 USD**.
3. Ejecución aislada en MicroVMs Firecracker (`allow_internet_access=False` por defecto en tareas OR27 y destrucción
   inmediata `sb.kill()` en `finally:`), más modo oficial de verificación `python -X utf8 -B -m app.e2b_integracion --hello`
   que ejecuta `echo "Hello from E2B"` y permite expiración automática en el timeout predeterminado del Sandbox.
4. Soporte de **E2B Desktop (`e2b_desktop.Sandbox`)** para escritorio Linux GUI aislado con captura real `.png`
   (`sb.screenshot()`) verificada por cabecera mágica `\x89PNG` y bloqueo automático ante PII (`G0`/DLP L1) o `strict_region`.
"""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from typing import Any, Callable

from . import compuertas, estado as db, eventos, finops, seguridad_llm
from .seguridad_azure import desproteger, proteger, restringir_acl

CREDITO_E2B_HOBBY_USD = float(finops.valor_catalogo("cuotas_e2b", "creditos_iniciales_hobby_usd"))
TOPE_PREVENTIVO_E2B_USD = float(finops.valor_catalogo("cuotas_e2b", "tope_preventivo_usd"))
TARIFA_E2B_SANDBOX_SEGUNDO_USD = float(finops.valor_catalogo("cuotas_e2b", "firecracker_2vcpu_1gib_segundo_usd"))
TARIFA_E2B_DESKTOP_SEGUNDO_USD = float(finops.valor_catalogo("cuotas_e2b", "desktop_gui_2vcpu_4gib_segundo_usd"))
DEFAULT_E2B_TIMEOUT_S = int(finops.valor_catalogo("cuotas_e2b", "timeout_defecto_segundos"))

_PATRON_E2B_KEY = re.compile(r"^e2b_[0-9a-fA-F]{32,64}$")
_PATRONES_CODIGO_PROHIBIDO_E2B = (
    ("E2B_HOST_SECRETS", re.compile(r"\b(?:E2B_API_KEY|OR27_E2B_SECRET_PATH)\b")),
    ("GCP_CREDENTIALS_ACCESS", re.compile(r"\b(?:GOOGLE_APPLICATION_CREDENTIALS|gcloud\s+auth)\b")),
)


class ErrorE2BOR27(RuntimeError):
    """Error operativo sanitizado de E2B (jamás expone `e2b_*`)."""


class ErrorSeguridadE2B(PermissionError):
    """Violación Zero-Trust: PII/secretos en G0/DLP L1, strict_region_residency o acceso a credenciales."""


class ErrorCuotaE2BPreventiva(PermissionError):
    """Se alcanzó el tope preventivo acumulado ($90.00 / $100.00 USD) de E2B Hobby."""


def ruta_secreto_e2b() -> Path:
    override = (os.getenv("OR27_E2B_SECRET_PATH") or "").strip()
    if override:
        return Path(override)
    if os.name == "nt" and os.getenv("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "e2b-token.dpapi"
    base_posix = Path(os.getenv("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base_posix / "or27" / "seguridad" / "e2b-token.sec"


def validar_credencial_e2b(api_key: str) -> str:
    crudo = api_key or ""
    if "\ufeff" in crudo or "\x00" in crudo or crudo.startswith("\ufeff"):
        raise ErrorE2BOR27("Se detectó BOM o bytes nulos en la credencial de E2B.")
    ak = crudo.strip()
    if not _PATRON_E2B_KEY.fullmatch(ak):
        raise ErrorE2BOR27("Formato de API Key de E2B inválido (debe iniciar con 'e2b_' seguido de 32-64 hex; el Key ID no sirve).")
    return ak


def huella_credencial_e2b(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("ascii")).hexdigest()[:12]


def _sanitizar_error_e2b(texto: str, api_key: str = "") -> str:
    limpio = str(texto or "").strip()
    if api_key and len(api_key) >= 10:
        limpio = limpio.replace(api_key, "[REDACTED_E2B_KEY]")
    limpio = re.sub(r"\be2b_[0-9a-fA-F]{20,70}\b", "e2b_[REDACTED]", limpio)
    return limpio[:420]


def _proteger_blob_e2b(raw: bytes) -> tuple[bytes, str]:
    if os.name == "nt":
        return proteger(raw), "dpapi_windows"
    sobre = json.dumps({"modo": "posix_0600", "b64": base64.b64encode(raw).decode("ascii")}).encode("utf-8")
    return sobre, "posix_0600"


def _desproteger_blob_e2b(blob: bytes) -> bytes:
    if os.name == "nt":
        return desproteger(blob)
    datos = json.loads(blob.decode("utf-8"))
    if not isinstance(datos, dict) or datos.get("modo") != "posix_0600":
        raise ErrorE2BOR27("Sobre de credencial local de E2B inválido.")
    return base64.b64decode(str(datos.get("b64") or ""))


def guardar_credencial_e2b_dpapi(
    api_key: str,
    *,
    nombre_token: str = "or27-e2b-apikey",
    ruta: Path | None = None,
) -> dict:
    """Cifra y sella la llave `e2b_*` en Windows DPAPI fuera de Git y OneDrive. Cero secretos en salida."""
    ak = validar_credencial_e2b(api_key)
    destino = Path(ruta) if ruta is not None else ruta_secreto_e2b()
    destino.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        restringir_acl(destino.parent)
    else:
        os.chmod(destino.parent, 0o700)

    payload = {
        "provider": "e2b",
        "plan_enforced": "hobby_100usd_initial_no_card",
        "token_name": (nombre_token or "or27-e2b-apikey").strip()[:80],
        "api_key": ak,
        "updated_at": time.time(),
    }
    cifrado, esquema = _proteger_blob_e2b(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    temporal: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=destino.parent, prefix="e2b-", delete=False) as fh:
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
        "fingerprint_sha256_12": huella_credencial_e2b(ak),
    }


def _leer_e2b_desde_dotenv(ruta_dotenv: Path | None = None) -> str:
    """Soporta carga opcional desde `.env` local (ignorado por Git) si el usuario define `E2B_API_KEY` ahí."""
    candidato = Path(ruta_dotenv) if ruta_dotenv is not None else (db.ROOT / ".env")
    if not candidato.is_file():
        return ""
    for linea in candidato.read_text(encoding="utf-8", errors="ignore").splitlines():
        limpia = linea.strip()
        if not limpia or limpia.startswith("#") or "=" not in limpia:
            continue
        k, v = limpia.split("=", 1)
        if k.strip() == "E2B_API_KEY":
            return v.strip().strip("'\"")
    return ""


def obtener_credencial_e2b(*, ruta: Path | None = None, ruta_dotenv: Path | None = None) -> dict:
    """Resuelve `E2B_API_KEY` desde entorno explícito, almacén cifrado Windows DPAPI o `.env` local gitignored."""
    if ruta is None:
        env_val = (os.getenv("E2B_API_KEY") or "").strip()
        if env_val:
            ak_env = validar_credencial_e2b(env_val)
            return {
                "api_key": ak_env,
                "token_name": "env:E2B_API_KEY",
                "fuente": "entorno",
                "fingerprint_sha256_12": huella_credencial_e2b(ak_env),
            }

    origen = Path(ruta) if ruta is not None else ruta_secreto_e2b()
    if origen.is_file():
        try:
            datos = json.loads(_desproteger_blob_e2b(origen.read_bytes()).decode("utf-8"))
        except Exception as exc:
            raise ErrorE2BOR27("No se pudo descifrar el almacén DPAPI de E2B.") from exc
        ak_dp = validar_credencial_e2b(datos.get("api_key", ""))
        return {
            "api_key": ak_dp,
            "token_name": str(datos.get("token_name") or "or27-e2b-apikey"),
            "fuente": "dpapi_local",
            "fingerprint_sha256_12": huella_credencial_e2b(ak_dp),
        }

    dotenv_val = _leer_e2b_desde_dotenv(ruta_dotenv)
    if dotenv_val:
        ak_file = validar_credencial_e2b(dotenv_val)
        return {
            "api_key": ak_file,
            "token_name": "dotenv:E2B_API_KEY",
            "fuente": "dotenv_gitignored",
            "fingerprint_sha256_12": huella_credencial_e2b(ak_file),
        }

    raise ErrorE2BOR27(
        "Falta E2B_API_KEY: sella tu llave `e2b_...` en DPAPI (`guardar_credencial_e2b_dpapi`) "
        "o defínela en `E2B_API_KEY` / `.env` ignorado por Git (recuerda que empieza con `e2b_` y el Key ID no funciona)."
    )


def sdk_e2b_instalado() -> dict:
    return {
        "e2b_core": importlib.util.find_spec("e2b") is not None,
        "e2b_desktop": importlib.util.find_spec("e2b_desktop") is not None,
    }


def e2b_disponible(*, ruta_secreto: Path | None = None) -> bool:
    try:
        cred = obtener_credencial_e2b(ruta=ruta_secreto)
        return bool(cred.get("api_key")) and sdk_e2b_instalado()["e2b_core"]
    except ErrorE2BOR27:
        return False


def estado_cuota_acumulada_e2b(*, ahora_ts: float | None = None, catalogo: dict | None = None) -> dict:
    """Evalúa el consumo histórico acumulado (`desde_ventana=0.0`) contra el tope preventivo de $90 / $100 USD."""
    cat = catalogo or finops.cargar_catalogo_precios()
    bolsas = cat.get("bolsas_creditos_api") if isinstance(cat.get("bolsas_creditos_api"), dict) else {}
    credito_total = float(finops.valor_catalogo("bolsas_creditos_api", "e2b_hobby_creditos_unicos_usd", catalogo=cat))
    tope_prev = float(finops.valor_catalogo("bolsas_creditos_api", "e2b_hobby_tope_preventivo_usd", catalogo=cat))

    ts_ref = time.time() if ahora_ts is None else float(ahora_ts)
    uso_usd = finops.consultar_uso_conector_sql(
        "e2b-sandbox",
        tope_preventivo=tope_prev,
        metrica="api_equivalente_usd",
        desde_ts=0.0,
        hasta_ts=ts_ref + 60,
    )
    consumido_r = round(float(uso_usd["usado"]), 6)
    if "error_fail_closed" in uso_usd:
        operaciones = 0
    else:
        try:
            operaciones = finops.conteo_ledger_proveedor_periodo(
                proveedor="e2b-sandbox",
                desde_ts=0.0,
                hasta_ts=ts_ref + 60,
            )
        except Exception:
            operaciones = 0
            uso_usd = dict(uso_usd, permitido=False)
    return {
        "credito_inicial_usd": credito_total,
        "tope_preventivo_usd": tope_prev,
        "consumido_acumulado_usd": consumido_r,
        "restante_preventivo_usd": round(max(0.0, tope_prev - consumido_r), 6),
        "operaciones_acumuladas": operaciones,
        "permitido": bool(uso_usd["permitido"]),
    }


def _auditar_codigo_e2b(codigo: str, *, contiene_sensibles: bool = False, strict_region: str = "") -> str:
    if contiene_sensibles:
        raise ErrorSeguridadE2B("E2B Sandbox bloqueado: la tarea contiene PII o datos sensibles (confinada a GCP Enterprise).")
    if (strict_region or "").strip():
        raise ErrorSeguridadE2B(f"E2B Sandbox bloqueado por strict_region_residency ({strict_region!r}).")
    limpio = (codigo or "").strip()
    if not limpio:
        raise ValueError("El código o comando a ejecutar en E2B no puede estar vacío.")
    for regla, rx in _PATRONES_CODIGO_PROHIBIDO_E2B:
        if rx.search(limpio):
            raise ErrorSeguridadE2B(f"Código bloqueado en E2B por política Zero-Trust ({regla}).")
    muestra = limpio[:24000] if len(limpio) >= 3 else f"ok {limpio}"
    if (
        compuertas.evaluar_g0(muestra)["contiene_sensibles"]
        or seguridad_llm.redactar_pii_y_secretos_l1(limpio[:24000])["total_redacciones"] > 0
    ):
        raise ErrorSeguridadE2B("E2B Sandbox bloqueado: G0 / DLP L1 detectaron PII o secretos en la carga.")
    return limpio


def _costo_segundos_e2b(segundos: float, *, campo_tarifa: str, minimo_usd: float) -> float:
    """Costo de `segundos` de MicroVM a la tarifa por segundo del catálogo, con el mínimo por operación como piso."""
    tarifa_seg = float(finops.valor_catalogo("cuotas_e2b", campo_tarifa))
    return round(max(float(minimo_usd), max(0.0, float(segundos)) * tarifa_seg), 6)


def _asentar_costo_e2b(
    *,
    task_id: str,
    turno: int,
    agent_role: str,
    modelo: str,
    segundos: float,
    campo_tarifa: str,
    minimo_usd: float,
    emitir_sse: bool,
) -> float:
    """Asienta en `cost_ledger` el consumo de una MicroVM que llegó a crearse, haya terminado bien o no.

    E2B cobra por segundo desde que la MicroVM existe: una ejecución que falla después de crearla
    también gasta crédito y debe contar para el tope.
    """
    costo_credito = _costo_segundos_e2b(segundos, campo_tarifa=campo_tarifa, minimo_usd=minimo_usd)
    finops.registrar_uso_y_costo(
        task_id=task_id,
        turno=max(1, int(turno or 1)),
        agent_role=agent_role,
        proveedor_cli="e2b-sandbox",
        modelo=modelo,
        familia="e2b",
        region="global",
        token_source="compute",
        costo_reportado_proveedor_usd=costo_credito,
        emitir_sse=emitir_sse,
    )
    return costo_credito


def _crear_sandbox_core_real(*, api_key: str, timeout_s: int, permitir_red: bool) -> Any:
    import e2b

    kwargs: dict[str, Any] = {"api_key": api_key, "timeout": timeout_s, "allow_internet_access": bool(permitir_red)}
    return e2b.Sandbox.create(**kwargs)


def _crear_sandbox_desktop_real(*, api_key: str, timeout_s: int, resolucion: tuple[int, int], permitir_red: bool) -> Any:
    import e2b_desktop

    return e2b_desktop.Sandbox.create(
        api_key=api_key,
        resolution=resolucion,
        timeout=timeout_s,
        allow_internet_access=bool(permitir_red),
    )


def ejecutar_ejemplo_oficial_e2b(
    *,
    comando: str = 'echo "Hello from E2B"',
    dejar_expirar_por_timeout: bool = True,
    ruta_secreto: Path | None = None,
    sandbox_factory: Callable[..., Any] | None = None,
) -> dict:
    """Ejecuta el ejemplo oficial `echo "Hello from E2B"` mostrando `sandbox_id` y dejando expirar el Sandbox en su timeout por defecto."""
    limpio = _auditar_codigo_e2b(comando)
    cuota = estado_cuota_acumulada_e2b()
    if not cuota["permitido"]:
        raise ErrorCuotaE2BPreventiva(
            f"Tope preventivo acumulado de E2B alcanzado (${cuota['consumido_acumulado_usd']:.4f} / ${cuota['tope_preventivo_usd']:.2f} USD)."
        )
    tope_prev_h = float(cuota["tope_preventivo_usd"])
    min_hello_usd = float(finops.valor_catalogo("cuotas_e2b", "costo_minimo_hello_usd"))
    # Peor caso: la MicroVM vive su timeout completo. La reserva dura ese plazo más el margen del catálogo.
    res_q = finops.verificar_y_reservar_cuota_conector(
        "e2b-sandbox",
        tope_preventivo=tope_prev_h,
        unidades=_costo_segundos_e2b(
            DEFAULT_E2B_TIMEOUT_S,
            campo_tarifa="firecracker_2vcpu_1gib_segundo_usd",
            minimo_usd=min_hello_usd,
        ),
        metrica="api_equivalente_usd",
        desde_ts=0.0,
        ttl_reserva_s=finops.ttl_reserva_segundos(DEFAULT_E2B_TIMEOUT_S),
    )
    if not res_q["permitido"]:
        raise ErrorCuotaE2BPreventiva(
            f"Tope preventivo acumulado de E2B alcanzado (${res_q['usado']:.4f} / ${res_q['tope_preventivo']:.2f} USD)."
        )

    try:
        cred = obtener_credencial_e2b(ruta=ruta_secreto)
        fabrica = sandbox_factory or (
            lambda api_key: _crear_sandbox_core_real(api_key=api_key, timeout_s=DEFAULT_E2B_TIMEOUT_S, permitir_red=True)
        )
        t0 = time.monotonic()
        sb = None
        try:
            sb = fabrica(cred["api_key"])
            sandbox_id = str(getattr(sb, "sandbox_id", "") or "e2b-unknown")
            res = sb.commands.run(limpio)
            stdout = str(getattr(res, "stdout", "") or "").strip()
            stderr = str(getattr(res, "stderr", "") or "").strip()
            exit_code = int(getattr(res, "exit_code", 0) or 0)
            latencia_ms = round((time.monotonic() - t0) * 1000.0, 2)
            return {
                "ok": exit_code == 0,
                "sandbox_id": sandbox_id,
                "comando": limpio,
                "stdout": stdout,
                "stderr": stderr,
                "exit_code": exit_code,
                "latencia_ms": latencia_ms,
                "expiracion": "default_timeout_auto" if dejar_expirar_por_timeout else "killed_immediately",
                "fuente_credencial": cred["fuente"],
            }
        except Exception as exc:
            if sb is not None and not dejar_expirar_por_timeout:
                try:
                    sb.kill()
                except Exception:
                    pass
            raise ErrorE2BOR27(f"Fallo en E2B Sandbox: {_sanitizar_error_e2b(str(exc), cred['api_key'])}") from exc
        finally:
            segundos_medidos = max(1.0, time.monotonic() - t0)
            if sb is not None and not dejar_expirar_por_timeout:
                try:
                    sb.kill()
                except Exception:
                    pass
            if sb is not None:
                # Único asiento, con éxito o con fallo: si la MicroVM se creó, E2B la cobra.
                # Sin kill inmediato sigue viva (y cobrando) hasta agotar su timeout por defecto.
                _asentar_costo_e2b(
                    task_id="e2b-hello-onboarding",
                    turno=1,
                    agent_role="ejecutor_sandbox",
                    modelo="e2b-firecracker-base",
                    segundos=float(DEFAULT_E2B_TIMEOUT_S) if dejar_expirar_por_timeout else segundos_medidos,
                    campo_tarifa="firecracker_2vcpu_1gib_segundo_usd",
                    minimo_usd=min_hello_usd,
                    emitir_sse=False,
                )
    finally:
        finops.liberar_reserva_cuota_conector(res_q["reserva_id"])


def ejecutar_sandbox_e2b(
    codigo: str,
    *,
    lenguaje: str = "python",
    permitir_red: bool = False,
    timeout_s: int = 120,
    task_id: str = "",
    turno: int = 1,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    ruta_secreto: Path | None = None,
    sandbox_factory: Callable[..., Any] | None = None,
) -> dict:
    """Ejecuta código Python o Bash en una MicroVM Firecracker (<150 ms) sin red y destruye la VM en `finally:`."""
    limpio = _auditar_codigo_e2b(codigo, contiene_sensibles=contiene_sensibles, strict_region=strict_region)
    lang = (lenguaje or "python").strip().casefold()
    if lang not in ("python", "bash", "node"):
        raise ValueError("lenguaje en E2B debe ser 'python', 'node' o 'bash'.")

    cuota = estado_cuota_acumulada_e2b()
    if not cuota["permitido"]:
        raise ErrorCuotaE2BPreventiva(
            f"Tope preventivo acumulado de E2B alcanzado (${cuota['consumido_acumulado_usd']:.4f} / ${cuota['tope_preventivo_usd']:.2f} USD)."
        )
    tope_prev_s = float(cuota["tope_preventivo_usd"])
    min_sb_usd = float(finops.valor_catalogo("cuotas_e2b", "costo_minimo_sandbox_usd"))
    plazo = max(10, min(600, int(timeout_s or 120)))
    # La MicroVM se crea con este timeout: es su vida máxima y, por tanto, el peor caso a apartar.
    vida_max_s = plazo + 30
    res_q = finops.verificar_y_reservar_cuota_conector(
        "e2b-sandbox",
        tope_preventivo=tope_prev_s,
        unidades=_costo_segundos_e2b(
            vida_max_s,
            campo_tarifa="firecracker_2vcpu_1gib_segundo_usd",
            minimo_usd=min_sb_usd,
        ),
        metrica="api_equivalente_usd",
        desde_ts=0.0,
        ttl_reserva_s=finops.ttl_reserva_segundos(vida_max_s),
    )
    if not res_q["permitido"]:
        raise ErrorCuotaE2BPreventiva(
            f"Tope preventivo acumulado de E2B alcanzado (${res_q['usado']:.4f} / ${res_q['tope_preventivo']:.2f} USD)."
        )

    try:
        cred = obtener_credencial_e2b(ruta=ruta_secreto)
        fabrica = sandbox_factory or (
            lambda api_key: _crear_sandbox_core_real(api_key=api_key, timeout_s=vida_max_s, permitir_red=permitir_red)
        )

        if task_id:
            eventos.BUS.emitir(
                task_id,
                "SANDBOX_STATE",
                {"state": "iniciando_firecracker_e2b", "lane": "e2b_sandbox", "allow_internet": bool(permitir_red)},
                turno=turno,
                actor="e2b-firecracker",
            )

        t0 = time.monotonic()
        sb = None
        sandbox_id = ""
        duracion_s = 0.0
        costo_credito = 0.0
        try:
            sb = fabrica(cred["api_key"])
            sandbox_id = str(getattr(sb, "sandbox_id", "") or "e2b-vm")
            if lang == "python":
                sb.files.write("/tmp/or27_entry.py", limpio)
                cmd_exec = "python3 -X utf8 -B /tmp/or27_entry.py"
            elif lang == "node":
                sb.files.write("/tmp/or27_entry.mjs", limpio)
                cmd_exec = "node /tmp/or27_entry.mjs"
            else:
                sb.files.write("/tmp/or27_entry.sh", limpio)
                cmd_exec = "bash /tmp/or27_entry.sh"

            res = sb.commands.run(cmd_exec, timeout=plazo)
            stdout = str(getattr(res, "stdout", "") or "").strip()
            stderr = str(getattr(res, "stderr", "") or "").strip()
            exit_code = int(getattr(res, "exit_code", 0) or 0)
        except Exception as exc:
            err_msg = _sanitizar_error_e2b(str(exc), cred["api_key"])
            raise ErrorE2BOR27(f"Error ejecutando en MicroVM Firecracker E2B: {err_msg}") from exc
        finally:
            if sb is not None:
                try:
                    sb.kill()
                except Exception:
                    pass
            if task_id:
                eventos.BUS.emitir(
                    task_id,
                    "SANDBOX_STATE",
                    {"state": "limpio", "lane": "e2b_sandbox", "sandbox_id": sandbox_id},
                    turno=turno,
                    actor="e2b-firecracker",
                )
            if sb is not None:
                # Único asiento, con éxito o con fallo: si la MicroVM se creó, E2B cobra el tiempo que vivió.
                duracion_s = max(0.2, time.monotonic() - t0)
                costo_credito = _asentar_costo_e2b(
                    task_id=task_id or "e2b-firecracker-direct",
                    turno=turno,
                    agent_role="ejecutor_sandbox",
                    modelo="e2b-firecracker-microvm",
                    segundos=duracion_s,
                    campo_tarifa="firecracker_2vcpu_1gib_segundo_usd",
                    minimo_usd=min_sb_usd,
                    emitir_sse=bool(task_id),
                )
    finally:
        finops.liberar_reserva_cuota_conector(res_q["reserva_id"])

    exito = exit_code == 0
    if task_id and (stdout or stderr):
        eventos.BUS.emitir_consola(task_id, stdout if exito else (stderr or stdout), canal="stdout" if exito else "stderr", turno=turno, actor="e2b-firecracker")

    return {
        "ok": exito,
        "categoria": "exito" if exito else "pruebas_fallidas",
        "sandbox_id": sandbox_id,
        "salida": stdout,
        "error": stderr if not exito else "",
        "exit_code": exit_code,
        "latencia_ms": round(duracion_s * 1000.0, 2),
        "credito_consumido_usd": costo_credito,
        "desembolso_neto_usd": 0.0,
        "motor": "E2B Firecracker MicroVM (<150 ms · sin red)",
    }


def ejecutar_desktop_gui_e2b(
    comando_gui: str = "",
    *,
    resolucion: tuple[int, int] = (1280, 720),
    espera_ms: int = 800,
    permitir_red: bool = False,
    timeout_s: int = 90,
    task_id: str = "",
    turno: int = 1,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    ruta_secreto: Path | None = None,
    desktop_factory: Callable[..., Any] | None = None,
) -> dict:
    """Inicia un escritorio Linux X11 aislado (`E2B Desktop`), ejecuta un comando opcional, captura pantalla PNG y destruye la VM."""
    if comando_gui:
        _auditar_codigo_e2b(comando_gui, contiene_sensibles=contiene_sensibles, strict_region=strict_region)
    elif contiene_sensibles or (strict_region or "").strip():
        raise ErrorSeguridadE2B("E2B Desktop bloqueado por PII o strict_region_residency.")

    cuota = estado_cuota_acumulada_e2b()
    if not cuota["permitido"]:
        raise ErrorCuotaE2BPreventiva(
            f"Tope preventivo acumulado de E2B alcanzado (${cuota['consumido_acumulado_usd']:.4f} / ${cuota['tope_preventivo_usd']:.2f} USD)."
        )
    tope_prev_d = float(cuota["tope_preventivo_usd"])
    min_dk_usd = float(finops.valor_catalogo("cuotas_e2b", "costo_minimo_desktop_usd"))
    plazo = max(15, min(300, int(timeout_s or 90)))
    # La MicroVM se crea con este timeout: es su vida máxima y, por tanto, el peor caso a apartar.
    vida_max_s = plazo + 30
    res_q = finops.verificar_y_reservar_cuota_conector(
        "e2b-sandbox",
        tope_preventivo=tope_prev_d,
        unidades=_costo_segundos_e2b(
            vida_max_s,
            campo_tarifa="desktop_gui_2vcpu_4gib_segundo_usd",
            minimo_usd=min_dk_usd,
        ),
        metrica="api_equivalente_usd",
        desde_ts=0.0,
        ttl_reserva_s=finops.ttl_reserva_segundos(vida_max_s),
    )
    if not res_q["permitido"]:
        raise ErrorCuotaE2BPreventiva(
            f"Tope preventivo acumulado de E2B alcanzado (${res_q['usado']:.4f} / ${res_q['tope_preventivo']:.2f} USD)."
        )

    try:
        cred = obtener_credencial_e2b(ruta=ruta_secreto)
        ancho = max(640, min(1920, int(resolucion[0])))
        alto = max(480, min(1080, int(resolucion[1])))
        fabrica = desktop_factory or (
            lambda api_key: _crear_sandbox_desktop_real(
                api_key=api_key,
                timeout_s=vida_max_s,
                resolucion=(ancho, alto),
                permitir_red=permitir_red,
            )
        )

        t0 = time.monotonic()
        sb = None
        sandbox_id = ""
        stdout_cmd = ""
        duracion_s = 0.0
        costo_credito = 0.0
        try:
            sb = fabrica(cred["api_key"])
            sandbox_id = str(getattr(sb, "sandbox_id", "") or "e2b-desktop-vm")
            if comando_gui.strip():
                res_cmd = sb.commands.run(comando_gui.strip(), timeout=min(30, plazo))
                stdout_cmd = str(getattr(res_cmd, "stdout", "") or "").strip()
            if espera_ms > 0 and hasattr(sb, "wait"):
                sb.wait(min(5000, int(espera_ms)))
            raw_png = bytes(sb.screenshot())
            if not raw_png.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ErrorE2BOR27("E2B Desktop no devolvió una captura PNG válida.")
        except ErrorE2BOR27:
            raise
        except Exception as exc:
            raise ErrorE2BOR27(f"Error en E2B Desktop GUI: {_sanitizar_error_e2b(str(exc), cred['api_key'])}") from exc
        finally:
            if sb is not None:
                try:
                    sb.kill()
                except Exception:
                    pass
                # Único asiento, con éxito o con fallo: si la MicroVM se creó, E2B cobra el tiempo que vivió.
                duracion_s = max(0.5, time.monotonic() - t0)
                costo_credito = _asentar_costo_e2b(
                    task_id=task_id or "e2b-desktop-gui",
                    turno=turno,
                    agent_role="verificador_g2",
                    modelo="e2b-desktop-linux-gui",
                    segundos=duracion_s,
                    campo_tarifa="desktop_gui_2vcpu_4gib_segundo_usd",
                    minimo_usd=min_dk_usd,
                    emitir_sse=bool(task_id),
                )
    finally:
        finops.liberar_reserva_cuota_conector(res_q["reserva_id"])

    return {
        "ok": True,
        "proveedor": "e2b_desktop_gui",
        "sandbox_id": sandbox_id,
        "resolucion": [ancho, alto],
        "stdout_comando": stdout_cmd,
        "png_bytes": len(raw_png),
        "png_sha256": hashlib.sha256(raw_png).hexdigest(),
        "png_base64": base64.b64encode(raw_png).decode("ascii"),
        "latencia_ms": round(duracion_s * 1000.0, 2),
        "credito_consumido_usd": costo_credito,
        "desembolso_neto_usd": 0.0,
    }


def estado_e2b(*, ruta_secreto: Path | None = None) -> dict:
    """Resumen público sin secretos del estado de E2B Sandbox + Desktop en OR27."""
    cuota = estado_cuota_acumulada_e2b()
    sdks = sdk_e2b_instalado()
    try:
        cred = obtener_credencial_e2b(ruta=ruta_secreto)
    except ErrorE2BOR27:
        return {
            "configurado": False,
            "listo": False,
            "proveedor": "e2b_firecracker",
            "sdks": sdks,
            **cuota,
        }
    return {
        "configurado": True,
        "listo": bool(cuota["permitido"] and sdks["e2b_core"]),
        "proveedor": "e2b_firecracker",
        "token_name": cred["token_name"],
        "fuente_credencial": cred["fuente"],
        "fingerprint_sha256_12": cred["fingerprint_sha256_12"],
        "sdks": sdks,
        "sin_tarjeta_obligatorio": True,
        **cuota,
    }


def _cli_main() -> int:
    if "--hello" in sys.argv:
        res = ejecutar_ejemplo_oficial_e2b(dejar_expirar_por_timeout=True)
        print(f"Sandbox ID: {res['sandbox_id']}")
        print(f"Output: {res['stdout']}")
        print(f"Latency: {res['latencia_ms']} ms (auto-expires at default timeout)")
        return 0 if res["ok"] else 1
    print(json.dumps(estado_e2b(), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli_main())
