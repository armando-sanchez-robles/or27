"""Integración Integral Costo-$0 de Kaggle en OR27 (ADR-016):
1. Custodia Zero-Trust de credencial `KGAT_*` en DPAPI local (`%LOCALAPPDATA%\\OR27\\seguridad\\kaggle-token.dpapi`,
   0 versiones consumidas en GCP Secret Manager Always Free, proyección efímera UTF-8 sin BOM y 0 fugas en logs/argv).
2. Frontera dura `NO-LINK` GCP/GitHub (`is_private=True` obligatorio, `enable_internet=False` por defecto en Kernels,
   bloqueo ante `contiene_sensibles=True` en G0 o `strict_region_residency`, y prohibición de OAuth vinculado).
3. Cliente Remoto Oficial `Kaggle MCP` (`https://www.kaggle.com/mcp`) en modo solo lectura con escudo `nonce` para `P1`.
4. Cliente REST v1 (`https://www.kaggle.com/api/v1`) para Ingesta Gobernada de Datasets Reales -> GCS `staging/` + Signed URLs V4,
   Models Hub / `429.5 GB` Privados (`214.75 GB` Datasets + `214.75 GB` Models), Competencias (solo lectura) y
   Carril Batch Headless GPU (`2x NVIDIA T4 = 32 GB VRAM`, 30 h/sem) y TPU (`TPU v5e-8`, 20 h/sem).
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile

from . import artefactos, cola, ejecucion_contratos as contratos, estado as db, eventos, finops, seguridad_llm
from .seguridad_azure import ErrorSeguridadAzure, desproteger, proteger, restringir_acl

KAGGLE_MCP_URL = "https://www.kaggle.com/mcp"
KAGGLE_API_BASE = "https://www.kaggle.com/api/v1"
SECRETO_KAGGLE_OPCIONAL_GCP = "or27-kaggle-api-token"
SECRETO_AGRUPADO_AUX_GCP = "or27-external-provider-tokens"

_PATRON_TOKEN_KAGGLE = re.compile(r"^KGAT_[0-9a-fA-F]{24,64}$")
_PATRON_SLUG_RECURSO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}/[A-Za-z0-9][A-Za-z0-9._-]{0,119}$")
_PATRON_SLUG_SIMPLE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,119}$")
_EXTENSIONES_PROHIBIDAS_ZIP = frozenset({
    ".exe", ".dll", ".bat", ".cmd", ".ps1", ".vbs", ".msi", ".scr", ".com", ".pif", ".lnk",
})
_PATRONES_VIOLACION_NOLINK = (
    ("KAGGLE_LINKED_SECRETS", re.compile(r"\b(?:kaggle_secrets|UserSecretsClient)\b")),
    (
        "GCP_LINKED_OAUTH",
        re.compile(
            r"\b(?:google\.colab(?:\.auth|\s+import\s+auth)|authenticate_user\s*\(|gcloud\s+auth|GOOGLE_APPLICATION_CREDENTIALS)\b"
        ),
    ),
    ("GITHUB_PRIVATE_PAT", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{25,}\b")),
)
HERRAMIENTAS_MCP_SOLO_LECTURA_PREFIJOS = (
    "search_",
    "list_",
    "get_",
    "view_",
    "describe_",
    "fetch_",
    "read_",
    "datasets_list",
    "datasets_view",
    "models_list",
    "models_get",
    "competitions_list",
    "competitions_leaderboard",
    "kernels_list",
    "kernels_status",
    "benchmarks_list",
    "get_benchmark",
)
HERRAMIENTAS_MCP_MUTADORAS_BLOQUEADAS = (
    "delete",
    "remove",
    "destroy",
    "publish",
    "make_public",
    "create",
    "update",
    "push",
    "submit",
    "upload",
)

_LOCK_METRICAS = threading.Lock()


class ErrorKaggleOR27(RuntimeError):
    """Error operativo sanitizado de Kaggle (jamás incluye el valor del token `KGAT_*`)."""


class ErrorSeguridadKaggle(PermissionError):
    """Violación de frontera Zero-Trust, regla NO-LINK, visibilidad privada o residencia regional."""


def ruta_secreto_kaggle() -> Path:
    override = (os.getenv("OR27_KAGGLE_SECRET_PATH") or "").strip()
    if override:
        return Path(override)
    if os.name == "nt" and os.getenv("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "kaggle-token.dpapi"
    base_posix = Path(os.getenv("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base_posix / "or27" / "seguridad" / "kaggle-token.sec"


def _ruta_telemetria_kaggle() -> Path:
    base = Path(os.getenv("OR27_WORKDIR") or db.BASE)
    return base / "datos" / "kaggle-telemetria.json"


def validar_formato_token_kaggle(token_crudo: str | bytes) -> str:
    """Valida prefijo `KGAT_*` y detecta corrupción típica de Windows PowerShell (`echo >` UTF-16LE BOM)."""
    if isinstance(token_crudo, bytes):
        if token_crudo.startswith((b"\xff\xfe", b"\xfe\xff", b"\xef\xbb\xbf")):
            raise ErrorKaggleOR27(
                "El token contiene marca BOM (ej. UTF-16LE de PowerShell `echo >`). Guárdalo en UTF-8 puro sin BOM."
            )
        try:
            texto = token_crudo.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ErrorKaggleOR27("El token de Kaggle no es UTF-8/ASCII válido.") from exc
    else:
        texto = str(token_crudo or "")

    if texto.startswith("\ufeff") or "\x00" in texto:
        raise ErrorKaggleOR27(
            "Se detectó BOM o bytes nulos UTF-16 en el token de Kaggle. Usa UTF-8 sin BOM."
        )
    limpio = texto.strip()
    if not _PATRON_TOKEN_KAGGLE.fullmatch(limpio):
        raise ErrorKaggleOR27(
            "Formato inválido de token Kaggle: se esperaba `KGAT_` seguido de 24 a 64 caracteres hexadecimales."
        )
    return limpio


def huella_token(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()[:12]


def _proteger_payload_credencial(raw: bytes) -> tuple[bytes, str]:
    if os.name == "nt":
        return proteger(raw), "dpapi_windows"
    # En Linux (ej. pruebas offline CI ubuntu-latest) se envuelve en sobre local con permisos 0600
    sobre = json.dumps({"modo": "posix_0600", "b64": base64.b64encode(raw).decode("ascii")}).encode("utf-8")
    return sobre, "posix_0600"


def _desproteger_payload_credencial(blob: bytes) -> bytes:
    if os.name == "nt":
        return desproteger(blob)
    datos = json.loads(blob.decode("utf-8"))
    if not isinstance(datos, dict) or datos.get("modo") != "posix_0600":
        raise ErrorKaggleOR27("Sobre de credencial local inválido.")
    return base64.b64decode(str(datos.get("b64") or ""))


def guardar_token_kaggle_dpapi(
    token: str | bytes,
    *,
    username: str = "",
    nombre_token: str = "or27-kaggle-token",
    ruta: Path | None = None,
) -> dict:
    """Cifra y persiste el token `KGAT_*` fuera de Git y OneDrive. Jamás devuelve ni registra el secreto."""
    limpio = validar_formato_token_kaggle(token)
    user_limpio = (username or "").strip()
    if user_limpio and not _PATRON_SLUG_SIMPLE.fullmatch(user_limpio):
        raise ErrorKaggleOR27("Nombre de usuario Kaggle inválido.")

    destino = Path(ruta) if ruta is not None else ruta_secreto_kaggle()
    destino.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        restringir_acl(destino.parent)
    else:
        os.chmod(destino.parent, 0o700)

    payload = {
        "provider": "kaggle",
        "token_name": (nombre_token or "or27-kaggle-token").strip()[:80],
        "username": user_limpio,
        "token": limpio,
        "updated_at": time.time(),
    }
    cifrado, esquema = _proteger_payload_credencial(
        json.dumps(payload, separators=(",", ":")).encode("utf-8")
    )
    temporal: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=destino.parent, prefix="kaggle-", delete=False) as fh:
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
        "username_configurado": bool(user_limpio),
        "fingerprint_sha256": huella_token(limpio),
    }


def obtener_credencial_kaggle(*, ruta: Path | None = None, gestor_secretos=None) -> dict:
    """Recupera `{token, username, fuente}` desde DPAPI local o fallback agrupado en Secret Manager."""
    origen = Path(ruta) if ruta is not None else ruta_secreto_kaggle()
    if origen.is_file():
        try:
            bruto = _desproteger_payload_credencial(origen.read_bytes())
            datos = json.loads(bruto.decode("utf-8"))
            tok = validar_formato_token_kaggle(str(datos.get("token") or ""))
            return {
                "token": tok,
                "username": str(datos.get("username") or "").strip(),
                "token_name": str(datos.get("token_name") or "or27-kaggle-token"),
                "fuente": "dpapi_local" if os.name == "nt" else "almacen_local_0600",
            }
        except (OSError, ValueError, KeyError, ErrorSeguridadAzure) as exc:
            raise ErrorKaggleOR27("No se pudo descifrar la credencial protegida de Kaggle.") from None

    # Fallback opcional a Secret Manager (agrupado o dedicado) si el usuario decide usar nube en otro host
    try:
        from . import secretos_gcp

        g = gestor_secretos or secretos_gcp.GESTOR_SECRETOS
        try:
            agrupado_txt = g.obtener_texto(SECRETO_AGRUPADO_AUX_GCP)
            agrupado = json.loads(agrupado_txt)
            if isinstance(agrupado, dict) and agrupado.get("kaggle_api_token"):
                tok = validar_formato_token_kaggle(str(agrupado["kaggle_api_token"]))
                return {
                    "token": tok,
                    "username": str(agrupado.get("kaggle_username") or "").strip(),
                    "token_name": "or27-external-provider-tokens",
                    "fuente": "gcp_secret_manager_agrupado",
                }
        except Exception:
            pass
        dedicado = g.obtener_texto(SECRETO_KAGGLE_OPCIONAL_GCP)
        tok = validar_formato_token_kaggle(dedicado)
        return {
            "token": tok,
            "username": "",
            "token_name": SECRETO_KAGGLE_OPCIONAL_GCP,
            "fuente": "gcp_secret_manager",
        }
    except Exception:
        pass

    raise ErrorKaggleOR27(
        "Credencial Kaggle no configurada. Regístrala con `Get-Content token.txt | python -m app.kaggle_integracion guardar-token-stdin`."
    )


def kaggle_configurado(*, ruta: Path | None = None) -> bool:
    try:
        obtener_credencial_kaggle(ruta=ruta)
        return True
    except ErrorKaggleOR27:
        return False


def proyectar_config_efimera_kaggle(
    carpeta_temporal: Path,
    *,
    ruta_secreto: Path | None = None,
    token_override: str = "",
) -> dict:
    """Escribe `access_token` en UTF-8 puro sin BOM ni CRLF dentro de un `KAGGLE_CONFIG_DIR` efímero."""
    tok = validar_formato_token_kaggle(token_override) if token_override else obtener_credencial_kaggle(ruta=ruta_secreto)["token"]
    dir_cfg = Path(carpeta_temporal) / "kaggle_cfg_efimero"
    dir_cfg.mkdir(parents=True, exist_ok=True)
    ruta_tok = dir_cfg / "access_token"
    ruta_tok.write_bytes(tok.encode("ascii"))
    if os.name != "nt":
        os.chmod(dir_cfg, 0o700)
        os.chmod(ruta_tok, 0o600)
    return {
        "config_dir": str(dir_cfg),
        "access_token_path": str(ruta_tok),
        "env_extra": {
            "KAGGLE_CONFIG_DIR": str(dir_cfg),
            "KAGGLE_API_TOKEN": tok,
        },
    }


def verificar_politica_zero_trust_kaggle(
    codigo_o_solicitud: str = "",
    *,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    is_private: bool = True,
    permitir_red_kernel: bool = False,
    enable_internet: bool = False,
) -> dict:
    """Impone las 4 invariantes Zero-Trust de ADR-016 antes de cualquier operación con Kaggle."""
    if not is_private:
        raise ErrorSeguridadKaggle(
            "Política Zero-Trust OR27 (ADR-016): todo Kernel, Dataset o Modelo en Kaggle debe ser privado "
            "(`is_private=True`) para excluirlo del corpus público de entrenamiento."
        )
    if strict_region and strict_region.strip():
        raise ErrorSeguridadKaggle(
            f"Política de Residencia Regional: la tarea exige `{strict_region.strip()}` y no puede salir a Kaggle Community."
        )
    if contiene_sensibles:
        raise ErrorSeguridadKaggle(
            "Política Zero-Trust OR27: G0 detectó PII o datos sensibles; ejecución bloqueada en Kaggle y confinada a GCP Enterprise (`or27-lab-2026`)."
        )
    if enable_internet and not permitir_red_kernel:
        raise ErrorSeguridadKaggle(
            "Política Zero-Trust OR27: `enable_internet=True` está deshabilitado por defecto en Kernels de Kaggle salvo autorización explícita."
        )

    cuerpo = str(codigo_o_solicitud or "")
    if cuerpo:
        red = seguridad_llm.redactar_pii_y_secretos_l1(cuerpo, redactar_emails=False)
        if red["total_redacciones"] > 0:
            raise ErrorSeguridadKaggle(
                f"Se detectaron secretos o PII estructurada ({red['tipos_detectados']}) en el payload destinado a Kaggle."
            )
        for codigo_regla, patron in _PATRONES_VIOLACION_NOLINK:
            if patron.search(cuerpo):
                raise ErrorSeguridadKaggle(
                    f"Violación de regla NO-LINK ({codigo_regla}): prohibido usar cuentas OAuth vinculadas de GCP o GitHub dentro de Kaggle."
                )

    return {
        "aprobado": True,
        "politica_no_link_gcp_github": True,
        "is_private": True,
        "enable_internet": bool(enable_internet),
    }


def _cargar_cuotas_catalogo_kaggle() -> dict:
    cat = finops.cargar_catalogo_precios()
    cuotas = cat.get("cuotas_kaggle") if isinstance(cat.get("cuotas_kaggle"), dict) else {}
    bolsas = cat.get("bolsas_creditos_api") if isinstance(cat.get("bolsas_creditos_api"), dict) else {}
    return {
        "gpu_t4x2_horas_semana": float(cuotas.get("gpu_t4x2_horas_semana", 30.0)),
        "gpu_t4x2_tope_preventivo_horas": float(cuotas.get("gpu_t4x2_tope_preventivo_horas", 28.0)),
        "tpu_v5e8_horas_semana": float(cuotas.get("tpu_v5e8_horas_semana", 20.0)),
        "tpu_v5e8_tope_preventivo_horas": float(cuotas.get("tpu_v5e8_tope_preventivo_horas", 18.0)),
        "private_datasets_gb": float(cuotas.get("private_datasets_gb", 214.75)),
        "private_models_gb": float(cuotas.get("private_models_gb", 214.75)),
        "dataset_staging_max_mib": int(cuotas.get("dataset_staging_max_mib", 200)),
        "gpu_equivalente_hora_usd": float(cuotas.get("gpu_equivalente_hora_usd", 0.70)),
        "tpu_equivalente_hora_usd": float(cuotas.get("tpu_equivalente_hora_usd", 1.20)),
        "ai_models_diario_usd": float(bolsas.get("kaggle_ai_models_diario_usd", 10.0)),
        "ai_models_diario_tope_usd": float(bolsas.get("kaggle_ai_models_diario_tope_preventivo_usd", 9.5)),
        "ai_models_mensual_usd": float(bolsas.get("kaggle_ai_models_mensual_usd", 100.0)),
        "ai_models_mensual_tope_usd": float(bolsas.get("kaggle_ai_models_mensual_tope_preventivo_usd", 95.0)),
    }


def _leer_telemetria_local() -> dict:
    ruta = _ruta_telemetria_kaggle()
    if not ruta.is_file():
        return {"ejecuciones": [], "datasets_ingestados": 0}
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        if isinstance(datos, dict):
            return datos
    except (OSError, ValueError):
        pass
    return {"ejecuciones": [], "datasets_ingestados": 0}


def _guardar_telemetria_local(datos: dict) -> None:
    ruta = _ruta_telemetria_kaggle()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, ruta)


def registrar_ejecucion_computo_kaggle(
    *,
    acelerador: str,
    segundos: float,
    task_id: str = "",
    turno: int = 1,
    ahora_ts: float | None = None,
) -> dict:
    ts = time.time() if ahora_ts is None else float(ahora_ts)
    horas = max(0.0, float(segundos)) / 3600.0
    cuotas = _cargar_cuotas_catalogo_kaggle()
    tasa_eq = cuotas["tpu_equivalente_hora_usd"] if acelerador == "tpu" else cuotas["gpu_equivalente_hora_usd"]
    ahorro_eq_usd = round(horas * tasa_eq, 6)

    with _LOCK_METRICAS:
        tele = _leer_telemetria_local()
        corte = ts - (35 * 86400)
        hist = [e for e in (tele.get("ejecuciones") or []) if isinstance(e, dict) and float(e.get("ts") or 0) >= corte]
        hist.append(
            {
                "ts": ts,
                "acelerador": acelerador,
                "horas": round(horas, 6),
                "ahorro_eq_usd": ahorro_eq_usd,
                "task_id": task_id,
            }
        )
        tele["ejecuciones"] = hist
        _guardar_telemetria_local(tele)

    if ahorro_eq_usd > 0:
        finops.registrar_uso_y_costo(
            task_id=task_id,
            turno=turno,
            agent_role="kaggle_batch_compute",
            proveedor_cli="kaggle-compute",
            modelo="kaggle-tpu-v5e-8" if acelerador == "tpu" else "kaggle-gpu-t4x2",
            familia="gemini",
            region="global",
            token_source="exact",
            input_tokens=0,
            output_tokens=0,
            costo_reportado_proveedor_usd=ahorro_eq_usd,
        )
    return {"acelerador": acelerador, "horas": round(horas, 6), "ahorro_equivalente_usd": ahorro_eq_usd}


def resumen_cuotas_computo_kaggle(*, ahora_ts: float | None = None) -> dict:
    ts = time.time() if ahora_ts is None else float(ahora_ts)
    corte_7d = ts - (7 * 86400)
    cuotas = _cargar_cuotas_catalogo_kaggle()
    tele = _leer_telemetria_local()
    ejecuciones = [e for e in (tele.get("ejecuciones") or []) if isinstance(e, dict) and float(e.get("ts") or 0) >= corte_7d]
    horas_gpu = round(sum(float(e.get("horas") or 0.0) for e in ejecuciones if e.get("acelerador") == "gpu"), 4)
    horas_tpu = round(sum(float(e.get("horas") or 0.0) for e in ejecuciones if e.get("acelerador") == "tpu"), 4)
    return {
        "gpu_t4x2": {
            "usadas_7d_horas": horas_gpu,
            "tope_preventivo_horas": cuotas["gpu_t4x2_tope_preventivo_horas"],
            "cuota_semanal_horas": cuotas["gpu_t4x2_horas_semana"],
            "restantes_horas": round(max(0.0, cuotas["gpu_t4x2_horas_semana"] - horas_gpu), 4),
            "en_guarda_preventiva": horas_gpu >= cuotas["gpu_t4x2_tope_preventivo_horas"],
        },
        "tpu_v5e8": {
            "usadas_7d_horas": horas_tpu,
            "tope_preventivo_horas": cuotas["tpu_v5e8_tope_preventivo_horas"],
            "cuota_semanal_horas": cuotas["tpu_v5e8_horas_semana"],
            "restantes_horas": round(max(0.0, cuotas["tpu_v5e8_horas_semana"] - horas_tpu), 4),
            "en_guarda_preventiva": horas_tpu >= cuotas["tpu_v5e8_tope_preventivo_horas"],
        },
        "almacenamiento_privado": {
            "private_datasets_gb": cuotas["private_datasets_gb"],
            "private_models_gb": cuotas["private_models_gb"],
            "total_privado_gb": round(cuotas["private_datasets_gb"] + cuotas["private_models_gb"], 2),
        },
        "datasets_ingestados_total": int(tele.get("datasets_ingestados") or 0),
    }


def estado_kaggle(*, ruta_secreto: Path | None = None) -> dict:
    """Resumen público y sanitizado de la integración Kaggle para `/api/kaggle/estado` y `/api/capacidades`."""
    cuotas = _cargar_cuotas_catalogo_kaggle()
    computo = resumen_cuotas_computo_kaggle()
    info_cred = {"configurado": False, "fuente": "no_configurado", "username_configurado": False, "fingerprint_sha256": ""}
    try:
        cred = obtener_credencial_kaggle(ruta=ruta_secreto)
        info_cred = {
            "configurado": True,
            "fuente": cred["fuente"],
            "token_name": cred.get("token_name") or "or27-kaggle-token",
            "username_configurado": bool(cred.get("username")),
            "fingerprint_sha256": huella_token(cred["token"]),
        }
    except ErrorKaggleOR27:
        pass

    return {
        "disponible": info_cred["configurado"],
        "credencial": info_cred,
        "mcp_oficial_url": KAGGLE_MCP_URL,
        "politica_zero_trust": {
            "no_link_gcp_github": True,
            "is_private_obligatorio": True,
            "enable_internet_kernels_defecto": False,
            "bloqueo_pii_y_residencia_regional": True,
        },
        "cuotas": {
            **computo,
            "ai_models_proxy": {
                "diario_usd": cuotas["ai_models_diario_usd"],
                "diario_tope_preventivo_usd": cuotas["ai_models_diario_tope_usd"],
                "mensual_usd": cuotas["ai_models_mensual_usd"],
                "mensual_tope_preventivo_usd": cuotas["ai_models_mensual_tope_usd"],
                "uso_permitido": "exclusivo_evaluacion_kaggle_benchmarks",
            },
        },
    }


def _validar_ref_compuesta(ref: str) -> tuple[str, str]:
    limpio = (ref or "").strip().strip("/")
    if not _PATRON_SLUG_RECURSO.fullmatch(limpio) or ".." in limpio:
        raise ErrorKaggleOR27(f"Identificador Kaggle inválido (se esperaba `owner/slug`): {ref!r}")
    owner, slug = limpio.split("/", 1)
    return owner, slug


def _es_herramienta_mcp_solo_lectura(nombre: str) -> bool:
    n = (nombre or "").strip().casefold()
    if not n:
        return False
    if any(verbo in n for verbo in HERRAMIENTAS_MCP_MUTADORAS_BLOQUEADAS):
        return False
    return n.startswith(HERRAMIENTAS_MCP_SOLO_LECTURA_PREFIJOS) or "search" in n or "list" in n or "get" in n


class ClienteKaggleMCP:
    """Cliente JSON-RPC 2.0 hacia el servidor remoto oficial `https://www.kaggle.com/mcp`."""

    def __init__(
        self,
        *,
        token: str = "",
        mcp_url: str = KAGGLE_MCP_URL,
        solo_lectura: bool = True,
        opener=None,
    ):
        self.mcp_url = mcp_url
        self._token = validar_formato_token_kaggle(token) if token else ""
        self.solo_lectura = bool(solo_lectura)
        self._opener = opener
        self._session_id = ""
        self._id = 0

    @classmethod
    def desde_almacen(cls, *, solo_lectura: bool = True, ruta_secreto: Path | None = None, opener=None) -> "ClienteKaggleMCP":
        cred = obtener_credencial_kaggle(ruta=ruta_secreto)
        return cls(token=cred["token"], solo_lectura=solo_lectura, opener=opener)

    def _rpc(self, method: str, params: dict | None = None, *, timeout: int = 30) -> dict:
        self._id += 1
        cuerpo_req = json.dumps(
            {"jsonrpc": "2.0", "id": self._id, "method": method, "params": params or {}},
            ensure_ascii=False,
        ).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": "OR27-Orchestrator/4.5",
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id

        req = urllib.request.Request(self.mcp_url, data=cuerpo_req, headers=headers, method="POST")
        abrir = self._opener or urllib.request.urlopen
        try:
            with abrir(req, timeout=timeout) as resp:
                sid = resp.headers.get("Mcp-Session-Id") if hasattr(resp, "headers") and resp.headers else ""
                if sid:
                    self._session_id = sid
                texto = resp.read().decode("utf-8", errors="replace").strip()
        except urllib.error.HTTPError as exc:
            raise ErrorKaggleOR27(f"Kaggle MCP devolvió HTTP {exc.code} en `{method}`.") from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ErrorKaggleOR27(f"Error de red contactando Kaggle MCP ({type(exc).__name__}).") from None

        for ln in texto.splitlines():
            if ln.startswith("data:"):
                texto = ln[5:].strip()
                break
        datos = json.loads(texto) if texto else {}
        if "error" in datos:
            raise ErrorKaggleOR27(f"Error JSON-RPC de Kaggle MCP en `{method}`: {datos['error']}")
        return datos.get("result") if isinstance(datos.get("result"), dict) else {"value": datos.get("result")}

    def inicializar(self) -> dict:
        return self._rpc(
            "initialize",
            {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "or27-kaggle-mcp-client", "version": "4.5.0"},
            },
        )

    def listar_herramientas(self) -> list[dict]:
        res = self._rpc("tools/list", {})
        tools = res.get("tools") if isinstance(res.get("tools"), list) else []
        if self.solo_lectura:
            return [t for t in tools if isinstance(t, dict) and _es_herramienta_mcp_solo_lectura(str(t.get("name") or ""))]
        return [t for t in tools if isinstance(t, dict)]

    def llamar_herramienta_blindada(self, nombre: str, argumentos: dict | None = None, *, timeout: int = 45) -> dict:
        if self.solo_lectura and not _es_herramienta_mcp_solo_lectura(nombre):
            raise ErrorSeguridadKaggle(
                f"Kaggle MCP en modo solo lectura (`P1`) bloqueó la herramienta mutadora {nombre!r}."
            )
        bruto = self._rpc("tools/call", {"name": nombre, "arguments": argumentos or {}}, timeout=timeout)
        from . import perfiles_mcp

        texto_serializado = json.dumps(bruto, ensure_ascii=False)
        blindado = perfiles_mcp.blindar_respuesta_conector_externo(texto_serializado, conector="kaggle_mcp")
        return {
            "herramienta": nombre,
            "resultado_blindado": blindado["sobre_seguro"],
            "nonce": blindado["nonce"],
            "riesgo_inyeccion": blindado["riesgo_inyeccion"],
        }


def inspeccionar_y_extraer_zip_seguro(
    zip_bytes: bytes,
    *,
    max_archivos: int = 250,
    max_bytes_descomprimidos: int = 400 * 1024 * 1024,
) -> list[dict]:
    """Valida un paquete ZIP descargado de Kaggle bloqueando path traversal, symlinks, ejecutables y zip-bombs."""
    if not zip_bytes:
        raise ErrorKaggleOR27("El paquete ZIP recibido de Kaggle está vacío.")
    extraidos: list[dict] = []
    total_uncompressed = 0
    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            infos = [i for i in zf.infolist() if not i.is_dir()]
            if len(infos) > max_archivos:
                raise ErrorKaggleOR27(f"El paquete supera el máximo permitido de archivos ({len(infos)} > {max_archivos}).")
            for info in infos:
                nombre_norm = (info.filename or "").replace("\\", "/").lstrip("/")
                partes = PurePosixPath(nombre_norm).parts
                if not nombre_norm or ".." in partes or nombre_norm.startswith("/"):
                    raise ErrorSeguridadKaggle(f"Ruta insegura bloqueada dentro de ZIP Kaggle: {info.filename!r}")
                modo_unix = (info.external_attr >> 16) & 0o170000
                if modo_unix == 0o120000:
                    raise ErrorSeguridadKaggle(f"Symlink bloqueado dentro de ZIP Kaggle: {info.filename!r}")
                ext = PurePosixPath(nombre_norm).suffix.casefold()
                if ext in _EXTENSIONES_PROHIBIDAS_ZIP:
                    raise ErrorSeguridadKaggle(f"Ejecutable prohibido bloqueado en ZIP Kaggle: {nombre_norm!r}")

                total_uncompressed += int(info.file_size or 0)
                if total_uncompressed > max_bytes_descomprimidos:
                    raise ErrorKaggleOR27("El paquete descomprimido excede la cuota de protección anti-zip-bomb.")
                contenido = zf.read(info)
                if len(contenido) > max_bytes_descomprimidos:
                    raise ErrorKaggleOR27("Tamaño real descomprimido excede la cuota permitida.")
                extraidos.append(
                    {
                        "ruta": nombre_norm,
                        "tamano_bytes": len(contenido),
                        "sha256": hashlib.sha256(contenido).hexdigest(),
                        "contenido": contenido,
                    }
                )
    except zipfile.BadZipFile as exc:
        raise ErrorKaggleOR27("El archivo descargado de Kaggle no es un ZIP íntegro.") from exc
    return extraidos


def construir_manifiesto_dataset_privado(owner: str, slug: str, titulo: str, *, licencia: str = "CC0-1.0") -> dict:
    """Construye `dataset-metadata.json` forzando `isPrivate=True` para aprovechar los 214.75 GB privados."""
    owner_v, slug_v = _validar_ref_compuesta(f"{owner}/{slug}")
    verificar_politica_zero_trust_kaggle(titulo, is_private=True)
    return {
        "title": (titulo or slug_v).strip()[:120],
        "id": f"{owner_v}/{slug_v}",
        "licenses": [{"name": licencia}],
        "isPrivate": True,
    }


def construir_manifiesto_modelo_privado(owner: str, slug: str, titulo: str) -> dict:
    """Construye `model-metadata.json` forzando `isPrivate=True` para aprovechar los 214.75 GB de Private Models."""
    owner_v, slug_v = _validar_ref_compuesta(f"{owner}/{slug}")
    verificar_politica_zero_trust_kaggle(titulo, is_private=True)
    return {
        "ownerSlug": owner_v,
        "title": (titulo or slug_v).strip()[:120],
        "slug": slug_v,
        "isPrivate": True,
    }


def construir_payload_kernel_push(
    *,
    owner: str,
    kernel_slug: str,
    codigo: str,
    titulo: str = "",
    acelerador: str = "gpu",
    dataset_sources: list[str] | None = None,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    permitir_red_kernel: bool = False,
    enable_internet: bool = False,
) -> dict:
    """Genera el payload validado `KernelPushRequest` con `isPrivate=True`, `0` secretos y frontera `NO-LINK`."""
    owner_v, slug_v = _validar_ref_compuesta(f"{owner}/{kernel_slug}")
    verificar_politica_zero_trust_kaggle(
        codigo,
        contiene_sensibles=contiene_sensibles,
        strict_region=strict_region,
        is_private=True,
        permitir_red_kernel=permitir_red_kernel,
        enable_internet=enable_internet,
    )
    acel = (acelerador or "gpu").strip().casefold()
    if acel not in ("gpu", "tpu", "cpu"):
        raise ValueError(f"Acelerador Kaggle inválido: {acelerador!r}")

    fuentes_limpias: list[str] = []
    for ds in dataset_sources or ():
        o_ds, s_ds = _validar_ref_compuesta(ds)
        fuentes_limpias.append(f"{o_ds}/{s_ds}")

    payload = {
        "id": f"{owner_v}/{slug_v}",
        "slug": slug_v,
        "newTitle": (titulo or f"OR27 Batch {slug_v}").strip()[:120],
        "text": codigo,
        "language": "python",
        "kernelType": "script",
        "isPrivate": True,
        "enableGpu": acel == "gpu",
        "enableTpu": acel == "tpu",
        "enableInternet": bool(enable_internet),
        "datasetSources": fuentes_limpias,
        "competitionSources": [],
        "kernelSources": [],
    }
    if acel == "tpu":
        payload["machineShape"] = "TpuV5E8"
    return payload


class ClienteKaggleREST:
    """Cliente REST v1 determinista hacia `https://www.kaggle.com/api/v1` sin dependencias externas."""

    def __init__(self, *, token: str, username: str = "", api_base: str = KAGGLE_API_BASE, opener=None):
        self._token = validar_formato_token_kaggle(token)
        self.username = (username or "").strip()
        self.api_base = api_base.rstrip("/")
        self._opener = opener

    @classmethod
    def desde_almacen(cls, *, ruta_secreto: Path | None = None, opener=None) -> "ClienteKaggleREST":
        cred = obtener_credencial_kaggle(ruta=ruta_secreto)
        return cls(token=cred["token"], username=cred.get("username") or "", opener=opener)

    def _peticion(
        self,
        ruta: str,
        *,
        metodo: str = "GET",
        payload: dict | None = None,
        max_bytes: int = 25 * 1024 * 1024,
        timeout: int = 45,
    ) -> bytes:
        url = f"{self.api_base}/{ruta.lstrip('/')}"
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/json",
            "User-Agent": "OR27-Orchestrator/4.5",
        }
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=metodo)
        abrir = self._opener or urllib.request.urlopen
        try:
            with abrir(req, timeout=timeout) as resp:
                trozos: list[bytes] = []
                total = 0
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_bytes:
                        raise ErrorKaggleOR27(f"La respuesta de Kaggle excedió la cuota de descarga ({max_bytes} bytes).")
                    trozos.append(chunk)
                return b"".join(trozos)
        except urllib.error.HTTPError as exc:
            raise ErrorKaggleOR27(f"Kaggle API devolvió HTTP {exc.code} en `{metodo} /{ruta.lstrip('/')}`.") from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ErrorKaggleOR27(f"Error de red contactando Kaggle API ({type(exc).__name__}).") from None

    def _peticion_json(self, ruta: str, *, metodo: str = "GET", payload: dict | None = None, timeout: int = 30) -> dict | list:
        raw = self._peticion(ruta, metodo=metodo, payload=payload, timeout=timeout)
        return json.loads(raw.decode("utf-8")) if raw else {}

    def buscar_datasets(self, consulta: str, *, max_size_bytes: int | None = None) -> list[dict]:
        params = {"search": (consulta or "").strip()[:150]}
        if max_size_bytes is not None:
            params["maxSize"] = str(max(1024, int(max_size_bytes)))
        qs = urllib.parse.urlencode(params)
        datos = self._peticion_json(f"datasets/list?{qs}")
        return datos if isinstance(datos, list) else []

    def obtener_metadata_dataset(self, ref: str) -> dict:
        owner, slug = _validar_ref_compuesta(ref)
        datos = self._peticion_json(f"datasets/view/{owner}/{slug}")
        return datos if isinstance(datos, dict) else {}

    def descargar_dataset_zip(self, ref: str, *, max_bytes: int | None = None) -> bytes:
        owner, slug = _validar_ref_compuesta(ref)
        cuotas = _cargar_cuotas_catalogo_kaggle()
        tope = int(max_bytes) if max_bytes is not None else (cuotas["dataset_staging_max_mib"] * 1024 * 1024)
        return self._peticion(f"datasets/download/{owner}/{slug}", metodo="GET", max_bytes=tope, timeout=120)

    def buscar_modelos(self, consulta: str) -> list[dict]:
        qs = urllib.parse.urlencode({"search": (consulta or "").strip()[:150]})
        datos = self._peticion_json(f"models/list?{qs}")
        if isinstance(datos, dict) and isinstance(datos.get("models"), list):
            return datos["models"]
        return datos if isinstance(datos, list) else []

    def descargar_variacion_modelo(
        self,
        owner: str,
        model_slug: str,
        framework: str,
        variation: str,
        version: int = 1,
        *,
        max_bytes: int = 200 * 1024 * 1024,
    ) -> bytes:
        o_v, m_v = _validar_ref_compuesta(f"{owner}/{model_slug}")
        for seg in (framework, variation):
            if not _PATRON_SLUG_SIMPLE.fullmatch(seg or ""):
                raise ErrorKaggleOR27(f"Segmento de variación de modelo inválido: {seg!r}")
        ver_num = max(1, int(version))
        ruta = f"models/{o_v}/{m_v}/{framework}/{variation}/{ver_num}/download"
        return self._peticion(ruta, metodo="GET", max_bytes=max_bytes, timeout=180)

    def listar_competencias(self, consulta: str = "") -> dict:
        qs = urllib.parse.urlencode({"search": (consulta or "").strip()[:120]})
        datos = self._peticion_json(f"competitions/list?{qs}")
        from . import perfiles_mcp

        blindado = perfiles_mcp.blindar_respuesta_conector_externo(
            json.dumps(datos, ensure_ascii=False), conector="kaggle_competitions"
        )
        return {"competencias_count": len(datos) if isinstance(datos, list) else 0, **blindado}

    def obtener_leaderboard_competencia(self, competition_slug: str) -> dict:
        if not _PATRON_SLUG_SIMPLE.fullmatch(competition_slug or ""):
            raise ErrorKaggleOR27(f"Identificador de competencia inválido: {competition_slug!r}")
        datos = self._peticion_json(f"competitions/{competition_slug}/leaderboard/view")
        from . import perfiles_mcp

        return perfiles_mcp.blindar_respuesta_conector_externo(
            json.dumps(datos, ensure_ascii=False), conector="kaggle_leaderboard"
        )

    def push_kernel(self, payload_kernel: dict) -> dict:
        if not payload_kernel.get("isPrivate"):
            raise ErrorSeguridadKaggle("Rechazado: `push_kernel` exige `isPrivate=True`.")
        datos = self._peticion_json("kernels/push", metodo="POST", payload=payload_kernel, timeout=60)
        return datos if isinstance(datos, dict) else {}

    def estado_kernel(self, owner: str, kernel_slug: str) -> dict:
        o_v, k_v = _validar_ref_compuesta(f"{owner}/{kernel_slug}")
        qs = urllib.parse.urlencode({"userName": o_v, "kernelSlug": k_v})
        datos = self._peticion_json(f"kernels/status?{qs}", metodo="GET", timeout=30)
        return datos if isinstance(datos, dict) else {}

    def salida_kernel(self, owner: str, kernel_slug: str) -> dict:
        o_v, k_v = _validar_ref_compuesta(f"{owner}/{kernel_slug}")
        qs = urllib.parse.urlencode({"userName": o_v, "kernelSlug": k_v})
        datos = self._peticion_json(f"kernels/output?{qs}", metodo="GET", timeout=60)
        return datos if isinstance(datos, dict) else {}


def ingestar_dataset_a_gcs_staging(
    dataset_ref: str,
    *,
    task_id: str = "",
    turno: int = 1,
    subir_a_gcs: bool = True,
    max_bytes: int | None = None,
    cliente: ClienteKaggleREST | None = None,
    storage_backend=None,
) -> dict:
    """Descarga un dataset real de Kaggle, valida seguridad ZIP/SHA-256 y lo publica en GCS `staging/` con Signed URL V4."""
    owner, slug = _validar_ref_compuesta(dataset_ref)
    cli = cliente or ClienteKaggleREST.desde_almacen()
    zip_bytes = cli.descargar_dataset_zip(f"{owner}/{slug}", max_bytes=max_bytes)
    archivos_validos = inspeccionar_y_extraer_zip_seguro(zip_bytes)
    sha_zip = hashlib.sha256(zip_bytes).hexdigest()

    run_tag = task_id or ("ds-" + uuid.uuid4().hex[:12])
    blob_name = f"staging/kaggle/{run_tag}/{owner}__{slug}.zip"
    signed_url_get = ""
    subido_gcs = False

    if subir_a_gcs:
        stg = storage_backend
        if stg is None:
            from . import gcp_storage as stg
        with tempfile.TemporaryDirectory(prefix="or27-kg-ds-") as tmp:
            ruta_zip = Path(tmp) / f"{slug}.zip"
            ruta_zip.write_bytes(zip_bytes)
            stg.subir_artefacto(ruta_zip, blob_name, content_type="application/zip")
            signed_url_get = stg.firmar_url_v4(blob_name, metodo="GET", minutos=60)
            subido_gcs = True

    with _LOCK_METRICAS:
        tele = _leer_telemetria_local()
        tele["datasets_ingestados"] = int(tele.get("datasets_ingestados") or 0) + 1
        _guardar_telemetria_local(tele)

    if task_id:
        eventos.BUS.emitir(
            task_id,
            "DIAGNOSTIC_SIGNAL",
            {
                "signal": "KAGGLE_DATASET_STAGED",
                "dataset": f"{owner}/{slug}",
                "sha256": sha_zip,
                "archivos": len(archivos_validos),
                "subido_gcs": subido_gcs,
            },
            turno=turno,
            actor="kaggle-broker",
        )

    return {
        "dataset": f"{owner}/{slug}",
        "sha256_zip": sha_zip,
        "tamano_zip_bytes": len(zip_bytes),
        "archivos": [{"ruta": a["ruta"], "tamano_bytes": a["tamano_bytes"], "sha256": a["sha256"]} for a in archivos_validos],
        "blob_gcs": blob_name if subido_gcs else "",
        "signed_url_lectura_v4": signed_url_get,
        "subido_gcs": subido_gcs,
    }


def ejecutar_kernel_headless(
    codigo: str,
    *,
    acelerador: str = "gpu",
    owner: str = "",
    dataset_sources: list[str] | None = None,
    task_id: str = "",
    turno: int = 1,
    timeout_s: int = 900,
    poll_interval_s: float = 5.0,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    cliente: ClienteKaggleREST | None = None,
    clock=time.monotonic,
    sleeper=time.sleep,
) -> dict:
    """Carril Batch Headless GPU (`2x NVIDIA T4`, 30 h/sem) o TPU (`TPU v5e-8`, 20 h/sem) privado y sin IAM."""
    acel = "tpu" if (acelerador or "").strip().casefold() in ("tpu", "tpu_v5e", "tpuv5e8") else "gpu"
    resumen = resumen_cuotas_computo_kaggle()
    estado_cuota = resumen["tpu_v5e8"] if acel == "tpu" else resumen["gpu_t4x2"]
    if estado_cuota["en_guarda_preventiva"]:
        return contratos.resultado(
            "infraestructura",
            f"Guarda preventiva semanal de Kaggle {acel.upper()} activa "
            f"({estado_cuota['usadas_7d_horas']}h / {estado_cuota['cuota_semanal_horas']}h).",
            motor=f"Kaggle Batch · {acel.upper()}",
        )

    cli = cliente or ClienteKaggleREST.desde_almacen()
    propietario = (owner or cli.username or os.getenv("OR27_KAGGLE_USERNAME") or "").strip()
    if not propietario:
        raise ErrorKaggleOR27(
            "Falta `username` de Kaggle para `kernels/push`. Configúralo con `--username <tu_usuario>` en `guardar-token-stdin`."
        )

    slug = f"or27-batch-{uuid.uuid4().hex[:12]}"
    payload = construir_payload_kernel_push(
        owner=propietario,
        kernel_slug=slug,
        codigo=codigo,
        acelerador=acel,
        dataset_sources=dataset_sources,
        contiene_sensibles=contiene_sensibles,
        strict_region=strict_region,
        enable_internet=False,
    )

    etiqueta_motor = "Kaggle Batch · TPU v5e-8 (Privado, 0 IAM)" if acel == "tpu" else "Kaggle Batch · 2x NVIDIA T4 32GB (Privado, 0 IAM)"
    inicio = float(clock())
    if task_id:
        eventos.BUS.emitir(
            task_id,
            "SANDBOX_STATE",
            {"state": "ejecutando_kaggle_headless", "lane": f"kaggle_{acel}", "kernel": f"{propietario}/{slug}"},
            turno=turno,
            actor="kaggle-runner",
        )

    resp_push = cli.push_kernel(payload)
    if resp_push.get("error"):
        return contratos.resultado("infraestructura", str(resp_push["error"]), motor=etiqueta_motor)

    plazo = max(10.0, min(43200.0, float(timeout_s)))
    estado_final = "running"
    mensaje_fallo = ""
    while (float(clock()) - inicio) < plazo:
        if task_id and cola.cancelacion_solicitada(task_id):
            return contratos.resultado("cancelado", "Ejecución en Kaggle cancelada cooperativamente.", motor=etiqueta_motor)
        st = cli.estado_kernel(propietario, slug)
        raw_st = str(st.get("status") or "").strip().casefold()
        if "complete" in raw_st:
            estado_final = "complete"
            break
        if "error" in raw_st or "cancel" in raw_st or "fail" in raw_st:
            estado_final = "error"
            mensaje_fallo = str(st.get("failureMessage") or st.get("status") or "Fallo en Kernel de Kaggle.")
            break
        sleeper(max(0.01, float(poll_interval_s)))

    duracion_s = max(0.1, float(clock()) - inicio)
    registrar_ejecucion_computo_kaggle(acelerador=acel, segundos=duracion_s, task_id=task_id, turno=turno)

    if estado_final == "running":
        if task_id:
            eventos.BUS.emitir(task_id, "SANDBOX_STATE", {"state": "timeout", "lane": f"kaggle_{acel}"}, turno=turno, actor="kaggle-runner")
        return contratos.resultado("plazo_agotado", f"El Kernel Kaggle superó el plazo de {int(plazo)} s.", motor=etiqueta_motor)

    out = cli.salida_kernel(propietario, slug)
    logs_raw = out.get("log") or ""
    if isinstance(logs_raw, list):
        texto_log = "\n".join(str(item.get("data") if isinstance(item, dict) else item) for item in logs_raw)
    elif isinstance(logs_raw, str):
        try:
            parsed_log = json.loads(logs_raw)
            if isinstance(parsed_log, list):
                texto_log = "".join(str(x.get("data") or "") for x in parsed_log if isinstance(x, dict))
            else:
                texto_log = logs_raw
        except ValueError:
            texto_log = logs_raw
    else:
        texto_log = ""

    texto_log_seguro = seguridad_llm.redactar_pii_y_secretos_l1(texto_log, redactar_emails=False)["texto"].strip()
    archivos_remotos = [str(f.get("fileName") or f.get("url") or "") for f in (out.get("files") or []) if isinstance(f, dict)]

    if task_id and texto_log_seguro:
        eventos.BUS.emitir_consola(
            task_id,
            texto_log_seguro[:32768],
            canal="stdout" if estado_final == "complete" else "stderr",
            turno=turno,
            actor="kaggle-runner",
        )
    if task_id:
        eventos.BUS.emitir(
            task_id,
            "SANDBOX_STATE",
            {"state": "limpio", "lane": f"kaggle_{acel}", "ok": estado_final == "complete"},
            turno=turno,
            actor="kaggle-runner",
        )

    ok = estado_final == "complete"
    return {
        "ok": ok,
        "categoria": "exito" if ok else "pruebas_fallidas",
        "salida": texto_log_seguro[:32768] if ok else "",
        "error": "" if ok else (mensaje_fallo or texto_log_seguro[:32768] or "Fallo de ejecución en Kaggle."),
        "motor": etiqueta_motor,
        "kernel_id": f"{propietario}/{slug}",
        "archivos_salida": archivos_remotos,
    }


def _main_cli(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Administración Zero-Trust de Kaggle en OR27 (cero secretos en argv/logs).")
    sub = parser.add_subparsers(dest="comando", required=True)
    sub.add_parser("estado", help="Muestra estado sanitizado de credencial, cuotas y política NO-LINK.")

    p_save = sub.add_parser("guardar-token-stdin", help="Lee el token KGAT_* desde stdin y lo cifra con DPAPI.")
    p_save.add_argument("--username", default="", help="Slug de usuario en Kaggle (opcional, requerido para kernels/push).")
    p_save.add_argument("--nombre", default="or27-kaggle-token", help="Etiqueta descriptiva del token.")

    p_probe = sub.add_parser("sondar", help="Verifica autenticación viva contra Kaggle REST API sin imprimir secretos.")
    p_probe.add_argument("--consulta", default="iris", help="Término de prueba de solo lectura.")

    args = parser.parse_args(argv)
    if args.comando == "estado":
        print(json.dumps(estado_kaggle(), ensure_ascii=False, indent=2))
        return 0
    if args.comando == "guardar-token-stdin":
        recibido = sys.stdin.buffer.read()
        res = guardar_token_kaggle_dpapi(recibido, username=args.username, nombre_token=args.nombre)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.comando == "sondar":
        cli = ClienteKaggleREST.desde_almacen()
        ds = cli.buscar_datasets(args.consulta)
        print(
            json.dumps(
                {
                    "ok": True,
                    "consulta": args.consulta,
                    "datasets_encontrados": len(ds),
                    "primer_ref": str(ds[0].get("ref") or "") if ds and isinstance(ds[0], dict) else "",
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(_main_cli())
