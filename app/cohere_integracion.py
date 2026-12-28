"""Integración Zero-Trust de Cohere Cross-Encoder Rerank (`rerank-v5.0-pro` / `rerank-v3.5`) sobre Memoria Híbrida y P1 (Fase 2.7b · ADR-026).

Garantías arquitectónicas y financieras:
1. Custodia cifrada con Windows DPAPI (`%LOCALAPPDATA%\\OR27\\seguridad\\cohere-token.dpapi`), cero llaves en Git,
   `.env`, tests o logs.
2. Plan gratuito Trial Key (**$0.00/mes sin tarjeta**, **1,000 llamadas/mes**), protegido por una guarda preventiva
   mensual dura en **900 llamadas/mes** contabilizada en `cost_ledger` (`provider="cohere-rerank"`).
3. Lista blanca estricta anti-SSRF hacia `https://api.cohere.com/v2/rerank` y `/v1/models` en puerto 443.
4. Confinamiento automático de datos sensibles: bloquea el envío externo si `contiene_sensibles=True` (`G0`/DLP L1)
   o `strict_region_residency` está activa; cuando opera como etapa L3 sobre `app/memoria.py`, degrada en silencio al
   orden RRF local si algún fragmento contiene PII o si se alcanza la guarda mensual.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time
from typing import Callable
import urllib.error
import urllib.parse
import urllib.request

from . import compuertas, finops, seguridad_llm
from .seguridad_azure import desproteger, proteger, restringir_acl

COHERE_API_V2_RERANK = "https://api.cohere.com/v2/rerank"
COHERE_API_V1_MODELS = "https://api.cohere.com/v1/models?endpoint=rerank"
TIMEOUT_COHERE_S = 20.0

LIMITE_COHERE_LLAMADAS_MES = int(finops.valor_catalogo("cuotas_cohere", "llamadas_mes_free"))
TOPE_PREVENTIVO_COHERE_LLAMADAS_MES = int(finops.valor_catalogo("cuotas_cohere", "llamadas_tope_preventivo"))
MAX_DOCS_RERANK = 100
MAX_CHARS_POR_DOC = 4000

MODELOS_RERANK_COHERE = (
    "rerank-v5.0-pro",
    "rerank-v5.0-fast",
    "rerank-v4.0-pro",
    "rerank-v4.0-fast",
    "rerank-v3.5",
    "rerank-multilingual-v3.0",
    "rerank-english-v3.0",
)

_PATRON_COHERE_KEY = re.compile(r"^[A-Za-z0-9_-]{32,128}$")


class ErrorCohereOR27(RuntimeError):
    """Error operativo sanitizado de Cohere Rerank (jamás expone la llave API)."""


class ErrorSeguridadCohere(PermissionError):
    """Violación Zero-Trust: anti-SSRF, PII/secretos en G0/DLP L1 o strict_region_residency."""


class ErrorCuotaCoherePreventiva(PermissionError):
    """Guarda mensual preventiva alcanzada (900 / 1,000 llamadas/mes) en Cohere Trial Free."""


def ruta_secreto_cohere() -> Path:
    override = (os.getenv("OR27_COHERE_SECRET_PATH") or "").strip()
    if override:
        return Path(override)
    if os.name == "nt" and os.getenv("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "cohere-token.dpapi"
    base_posix = Path(os.getenv("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base_posix / "or27" / "seguridad" / "cohere-token.sec"


def validar_credencial_cohere(api_key: str) -> str:
    ak = (api_key or "").strip()
    if "\ufeff" in ak or "\x00" in ak or (api_key or "").startswith("\ufeff"):
        raise ErrorCohereOR27("Se detectó BOM o bytes nulos en la credencial de Cohere.")
    if not _PATRON_COHERE_KEY.fullmatch(ak):
        raise ErrorCohereOR27("Formato de API Key de Cohere inválido.")
    return ak


def validar_url_cohere_segura(url: str) -> str:
    """Garantiza anti-SSRF estricto hacia `https://api.cohere.com/...` en puerto 443."""
    texto = (url or "").strip()
    parsed = urllib.parse.urlsplit(texto)
    host = (parsed.hostname or "").casefold()
    if parsed.scheme != "https" or parsed.port not in (None, 443):
        raise ErrorSeguridadCohere(f"URL bloqueada fuera de HTTPS Cohere: {url!r}")
    if parsed.username or parsed.password or parsed.fragment or ".." in parsed.path:
        raise ErrorSeguridadCohere("Credenciales en URL, fragmentos o path traversal prohibidos en cliente Cohere.")
    if host in ("api.cohere.com", "api.cohere.ai") and parsed.path in ("/v2/rerank", "/v1/rerank", "/v1/models", "/v1/check-api-key"):
        return texto
    raise ErrorSeguridadCohere(f"Host o ruta no autorizada en lista blanca Cohere: {host}{parsed.path}")


def huella_credencial_cohere(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("ascii")).hexdigest()[:12]


def _sanitizar_error_cohere(texto: str, api_key: str = "") -> str:
    limpio = str(texto or "").strip()
    if api_key and len(api_key) >= 8:
        limpio = limpio.replace(api_key, "[REDACTED_COHERE_KEY]")
    limpio = re.sub(r"(?i)\bBearer\s+[A-Za-z0-9_-]{20,130}\b", "Bearer [REDACTED]", limpio)
    return limpio[:400]


def _proteger_blob_cohere(raw: bytes) -> tuple[bytes, str]:
    if os.name == "nt":
        return proteger(raw), "dpapi_windows"
    sobre = json.dumps({"modo": "posix_0600", "b64": base64.b64encode(raw).decode("ascii")}).encode("utf-8")
    return sobre, "posix_0600"


def _desproteger_blob_cohere(blob: bytes) -> bytes:
    if os.name == "nt":
        return desproteger(blob)
    datos = json.loads(blob.decode("utf-8"))
    if not isinstance(datos, dict) or datos.get("modo") != "posix_0600":
        raise ErrorCohereOR27("Sobre de credencial local de Cohere inválido.")
    return base64.b64decode(str(datos.get("b64") or ""))


def guardar_credencial_cohere_dpapi(
    api_key: str,
    *,
    nombre_token: str = "or27-cohere-trial",
    modelos_verificados: list[str] | tuple[str, ...] = (),
    ruta: Path | None = None,
) -> dict:
    """Cifra y sella la llave de Cohere en Windows DPAPI fuera de Git y OneDrive. Cero secretos en salida."""
    ak = validar_credencial_cohere(api_key)
    destino = Path(ruta) if ruta is not None else ruta_secreto_cohere()
    destino.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        restringir_acl(destino.parent)
    else:
        os.chmod(destino.parent, 0o700)

    lista_mod = [str(m).strip() for m in (modelos_verificados or ()) if str(m).strip()][:20]
    payload = {
        "provider": "cohere",
        "plan_enforced": "trial_free_no_card_1000_mes",
        "token_name": (nombre_token or "or27-cohere-trial").strip()[:80],
        "api_key": ak,
        "modelos_verificados": lista_mod,
        "updated_at": time.time(),
    }
    cifrado, esquema = _proteger_blob_cohere(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    temporal: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=destino.parent, prefix="cohere-", delete=False) as fh:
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
        "modelos_verificados": lista_mod,
        "fingerprint_sha256_12": huella_credencial_cohere(ak),
    }


def obtener_credencial_cohere(*, ruta: Path | None = None) -> dict:
    """Recupera en memoria la credencial cifrada de Cohere desde DPAPI."""
    origen = Path(ruta) if ruta is not None else ruta_secreto_cohere()
    if not origen.is_file():
        raise ErrorCohereOR27("No hay credencial de Cohere sellada en DPAPI.")
    try:
        datos = json.loads(_desproteger_blob_cohere(origen.read_bytes()).decode("utf-8"))
    except Exception as exc:
        raise ErrorCohereOR27("No se pudo descifrar el almacén DPAPI de Cohere.") from exc
    ak = validar_credencial_cohere(datos.get("api_key", ""))
    return {
        "api_key": ak,
        "token_name": str(datos.get("token_name") or "or27-cohere-trial"),
        "modelos_verificados": list(datos.get("modelos_verificados") or []),
        "fuente": "dpapi_local",
        "fingerprint_sha256_12": huella_credencial_cohere(ak),
    }


def cohere_disponible(*, ruta_secreto: Path | None = None) -> bool:
    try:
        return bool(obtener_credencial_cohere(ruta=ruta_secreto).get("api_key"))
    except ErrorCohereOR27:
        return False


def estado_cuota_mensual_cohere(*, ahora_ts: float | None = None, catalogo: dict | None = None) -> dict:
    """Contabiliza llamadas mensuales UTC de Cohere Rerank en SQL (fail-closed) contra el tope preventivo (900 / 1,000)."""
    cat = catalogo or finops.cargar_catalogo_precios()
    lim_free = int(finops.valor_catalogo("cuotas_cohere", "llamadas_mes_free", catalogo=cat))
    tope_prev = int(finops.valor_catalogo("cuotas_cohere", "llamadas_tope_preventivo", catalogo=cat))

    ts_ref = time.time() if ahora_ts is None else float(ahora_ts)
    uso = finops.consultar_uso_conector_sql(
        "cohere-rerank",
        tope_preventivo=tope_prev,
        metrica="operaciones_count",
        desde_ts=finops.inicio_mes_utc_ts(ts_ref),
        hasta_ts=ts_ref + 60,
    )
    usadas = int(round(float(uso["usado"])))
    return {
        "llamadas_mes_free": lim_free,
        "tope_preventivo_llamadas": tope_prev,
        "llamadas_usadas_mes": usadas,
        "llamadas_restantes_preventivo": max(0, tope_prev - usadas),
        "permitido": bool(uso["permitido"]),
    }


def _http_cohere_real(
    metodo: str,
    url: str,
    headers: dict[str, str],
    cuerpo: bytes | None = None,
    *,
    api_key_para_redaccion: str = "",
    timeout_s: float = TIMEOUT_COHERE_S,
) -> tuple[int, dict[str, str], bytes]:
    url_segura = validar_url_cohere_segura(url)
    req = urllib.request.Request(url_segura, data=cuerpo, method=metodo.upper())
    req.add_header("User-Agent", "OR27-ZeroTrust-CohereRerank/5.5")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            status = int(getattr(resp, "status", 200))
            hdrs = {str(k).casefold(): str(v) for k, v in resp.headers.items()}
            return status, hdrs, resp.read()
    except urllib.error.HTTPError as exc:
        raw_err = b""
        try:
            raw_err = exc.read()[:1500]
        except Exception:
            pass
        detalle = raw_err.decode("utf-8", errors="replace")
        raise ErrorCohereOR27(
            f"HTTP {exc.code} desde Cohere API: {_sanitizar_error_cohere(detalle, api_key_para_redaccion)}"
        ) from exc
    except urllib.error.URLError as exc:
        raise ErrorCohereOR27(
            f"Error de red hacia Cohere API: {_sanitizar_error_cohere(str(exc.reason), api_key_para_redaccion)}"
        ) from exc


def reordenar_documentos_cohere(
    consulta: str,
    documentos: list[str],
    *,
    modelo: str = "rerank-v5.0-pro",
    top_n: int | None = None,
    task_id: str = "",
    turno: int = 1,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
) -> dict:
    """Reordena documentos con Cross-Encoder multilingüe Cohere Rerank ($0/mes Trial, guarda 900/1,000 llamadas)."""
    if contiene_sensibles:
        raise ErrorSeguridadCohere(
            "Cohere Rerank bloqueado: la tarea contiene PII o datos sensibles (confinada a pgvector/RRF en GCP)."
        )
    if (strict_region or "").strip():
        raise ErrorSeguridadCohere(
            f"Cohere Rerank bloqueado por strict_region_residency ({strict_region!r})."
        )

    mod = (modelo or "rerank-v5.0-pro").strip()
    if mod not in MODELOS_RERANK_COHERE:
        raise ValueError(f"Modelo Cohere Rerank no soportado: {modelo!r}. Válidos: {', '.join(MODELOS_RERANK_COHERE)}")

    q_limpia = (consulta or "").strip()
    if not q_limpia:
        raise ValueError("La consulta para Cohere Rerank no puede estar vacía.")
    if not documentos or len(documentos) > MAX_DOCS_RERANK:
        raise ValueError(f"Envía entre 1 y {MAX_DOCS_RERANK} documentos para Cohere Rerank.")

    docs_limpios = [str(d or "").strip()[:MAX_CHARS_POR_DOC] or "(vacío)" for d in documentos]
    muestra_combinada = q_limpia + "\n" + "\n".join(docs_limpios)
    muestra_g0 = muestra_combinada[:24000] if len(muestra_combinada) >= 3 else f"ok {muestra_combinada}"
    if (
        compuertas.evaluar_g0(muestra_g0)["contiene_sensibles"]
        or seguridad_llm.redactar_pii_y_secretos_l1(muestra_combinada)["total_redacciones"] > 0
    ):
        raise ErrorSeguridadCohere(
            "Cohere Rerank bloqueado: G0 / DLP L1 detectaron PII o credenciales en consulta o documentos."
        )

    cuota = estado_cuota_mensual_cohere()
    if not cuota["permitido"]:
        raise ErrorCuotaCoherePreventiva(
            f"Guarda mensual de Cohere Rerank alcanzada ({cuota['llamadas_usadas_mes']} / "
            f"{cuota['tope_preventivo_llamadas']} de {cuota['llamadas_mes_free']} llamadas/mes)."
        )
    tope_co = int(cuota["tope_preventivo_llamadas"])
    lim_co = int(cuota["llamadas_mes_free"])
    res_q = finops.verificar_y_reservar_cuota_conector(
        "cohere-rerank",
        tope_preventivo=tope_co,
        unidades=1.0,
        metrica="operaciones_count",
        desde_ts=finops.inicio_mes_utc_ts(),
    )
    if not res_q["permitido"]:
        raise ErrorCuotaCoherePreventiva(
            f"Guarda mensual de Cohere Rerank alcanzada ({int(res_q['usado'])} / "
            f"{tope_co} de {lim_co} llamadas/mes)."
        )

    try:
        cred = obtener_credencial_cohere(ruta=ruta_secreto)
        limite_n = max(1, min(len(docs_limpios), int(top_n or len(docs_limpios))))
        payload = {
            "model": mod,
            "query": q_limpia[:2000],
            "documents": docs_limpios,
            "top_n": limite_n,
        }
        hdrs = {
            "Authorization": f"Bearer {cred['api_key']}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        transporte = http_transport or _http_cohere_real
        t0 = time.monotonic()
        _, _, raw = transporte(
            "POST",
            COHERE_API_V2_RERANK,
            hdrs,
            json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            api_key_para_redaccion=cred["api_key"],
        )
        latencia_ms = round((time.monotonic() - t0) * 1000.0, 2)

        datos = json.loads(raw.decode("utf-8"))
        resultados_raw = datos.get("results") if isinstance(datos.get("results"), list) else []
        ranking = []
        for item in resultados_raw:
            if not isinstance(item, dict):
                continue
            idx = int(item.get("index", 0))
            if 0 <= idx < len(docs_limpios):
                ranking.append(
                    {
                        "index_original": idx,
                        "relevance_score": round(float(item.get("relevance_score") or 0.0), 6),
                        "documento": docs_limpios[idx],
                    }
                )

        finops.registrar_uso_y_costo(
            task_id=task_id or "cohere-rerank-direct",
            turno=max(1, int(turno or 1)),
            agent_role="plan",
            proveedor_cli="cohere-rerank",
            modelo=mod,
            familia="cohere",
            region="global",
            token_source="estimated",
            input_tokens=finops.estimar_tokens_texto(muestra_combinada[:24000]),
            output_tokens=len(ranking),
            costo_reportado_proveedor_usd=0.0,
            emitir_sse=bool(task_id),
        )
    finally:
        finops.liberar_reserva_cuota_conector(res_q["reserva_id"])

    return {
        "ok": True,
        "proveedor": "cohere_rerank",
        "modelo": mod,
        "consulta": q_limpia,
        "total_candidatos": len(docs_limpios),
        "top_n": limite_n,
        "resultados": ranking,
        "latencia_ms": latencia_ms,
        "desembolso_neto_usd": 0.0,
    }


def aprovisionar_y_sellar_cohere(
    api_key: str,
    *,
    nombre_token: str = "or27-cohere-trial",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
) -> dict:
    """Verifica en vivo los modelos Rerank activos en Cohere y sella la llave en Windows DPAPI."""
    ak = validar_credencial_cohere(api_key)
    transporte = http_transport or _http_cohere_real
    _, _, raw = transporte(
        "GET",
        COHERE_API_V1_MODELS,
        {"Authorization": f"Bearer {ak}", "Accept": "application/json"},
        None,
        api_key_para_redaccion=ak,
    )
    datos = json.loads(raw.decode("utf-8"))
    modelos = sorted(str(m.get("name") or "") for m in (datos.get("models") or []) if isinstance(m, dict) and m.get("name"))
    sellado = guardar_credencial_cohere_dpapi(
        ak,
        nombre_token=nombre_token,
        modelos_verificados=modelos,
        ruta=ruta_secreto,
    )
    return {
        **sellado,
        "verificado_en_vivo": True,
        "total_modelos_rerank": len(modelos),
    }


def estado_cohere(*, ruta_secreto: Path | None = None) -> dict:
    """Resumen público sin secretos del estado de Cohere Cross-Encoder Rerank en OR27."""
    cuota = estado_cuota_mensual_cohere()
    try:
        cred = obtener_credencial_cohere(ruta=ruta_secreto)
    except ErrorCohereOR27:
        return {
            "configurado": False,
            "listo": False,
            "proveedor": "cohere_rerank",
            "costo_mensual_usd": 0.0,
            **cuota,
        }
    return {
        "configurado": True,
        "listo": bool(cuota["permitido"]),
        "proveedor": "cohere_rerank",
        "token_name": cred["token_name"],
        "fingerprint_sha256_12": cred["fingerprint_sha256_12"],
        "modelos_verificados": cred["modelos_verificados"],
        "modelo_titular": "rerank-v5.0-pro" if "rerank-v5.0-pro" in cred["modelos_verificados"] else "rerank-v3.5",
        "sin_tarjeta_obligatorio": True,
        "costo_mensual_usd": 0.0,
        **cuota,
    }
