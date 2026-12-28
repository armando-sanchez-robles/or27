"""Integración Zero-Trust de Tavily AI Search, Extract & Remote MCP en OR27 (Fase 2.7a · ADR-025).

Garantías arquitectónicas y financieras:
1. Cumple el protocolo autónomo `tavily.com/agent-setup/SKILL.md`: canjea tickets efímeros (`POST /v1/setup-tickets/redeem`)
   cuando aplica, autentica `@tavily/cli` sin exponer llaves en `argv`/logs, registra `https://mcp.tavily.com/mcp/` en
   Antigravity preservando servidores existentes y sella la llave definitiva en Windows DPAPI
   (`%LOCALAPPDATA%\\OR27\\seguridad\\tavily-token.dpapi`).
2. Plan gratuito Researcher (**$0.00/mes sin tarjeta**, **1,000 créditos/mes**), protegido por una guarda mensual
   preventiva dura en **900 créditos/mes** contabilizada en `cost_ledger` (`provider="tavily-search"`).
3. Lista blanca estricta anti-SSRF hacia `https://api.tavily.com/...` y `https://mcp.tavily.com/mcp/` en puerto 443,
   más validación anti-SSRF sobre las URLs objetivo enviadas a `/extract` (bloqueando IPs privadas, loopback y metadata).
4. Confinamiento automático de PII: bloquea cualquier búsqueda o extracción externa si `contiene_sensibles=True` (`G0`/DLP L1)
   o `strict_region_residency`, y envuelve todo resultado web en `<datos_no_confiables_or27 nonce="...">`.
"""
from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import tempfile
import time
from typing import Callable
import urllib.error
import urllib.parse
import urllib.request

from . import compuertas, finops, perfiles_mcp, seguridad_llm
from .seguridad_azure import desproteger, proteger, restringir_acl

TAVILY_API_BASE = "https://api.tavily.com"
TAVILY_MCP_URL = "https://mcp.tavily.com/mcp/"
TAVILY_REDEEM_PATH = "/v1/setup-tickets/redeem"
TIMEOUT_TAVILY_S = 25.0

LIMITE_TAVILY_CREDITOS_MES = int(finops.valor_catalogo("cuotas_tavily", "creditos_mes_free"))
TOPE_PREVENTIVO_TAVILY_CREDITOS_MES = int(finops.valor_catalogo("cuotas_tavily", "creditos_mes_tope_preventivo"))
MAX_URLS_EXTRACT = 20

_PATRON_TAVILY_KEY = re.compile(r"^tvly-[A-Za-z0-9_-]{24,120}$")


class ErrorTavilyOR27(RuntimeError):
    """Error operativo sanitizado de Tavily (jamás expone tickets ni llaves `tvly-*`)."""


class ErrorSeguridadTavily(PermissionError):
    """Violación Zero-Trust: anti-SSRF, PII/secretos en G0/DLP L1 o strict_region_residency."""


class ErrorCuotaTavilyPreventiva(PermissionError):
    """Guarda mensual preventiva alcanzada (900 / 1,000 créditos/mes) en Tavily Researcher Free."""


def ruta_secreto_tavily() -> Path:
    override = (os.getenv("OR27_TAVILY_SECRET_PATH") or "").strip()
    if override:
        return Path(override)
    if os.name == "nt" and os.getenv("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "tavily-token.dpapi"
    base_posix = Path(os.getenv("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base_posix / "or27" / "seguridad" / "tavily-token.sec"


def ruta_mcp_config_antigravity() -> Path:
    return Path.home() / ".gemini" / "config" / "mcp_config.json"


def validar_credencial_tavily(api_key: str) -> str:
    ak = (api_key or "").strip()
    if "\ufeff" in ak or "\x00" in ak or (api_key or "").startswith("\ufeff"):
        raise ErrorTavilyOR27("Se detectó BOM o bytes nulos en la credencial de Tavily.")
    if not _PATRON_TAVILY_KEY.fullmatch(ak):
        raise ErrorTavilyOR27("Formato de credencial de Tavily inválido (se esperaba prefijo tvly-).")
    return ak


def validar_url_tavily_segura(url: str) -> str:
    """Garantiza anti-SSRF estricto hacia `https://api.tavily.com/...` y `https://mcp.tavily.com/mcp/`."""
    texto = (url or "").strip()
    parsed = urllib.parse.urlsplit(texto)
    host = (parsed.hostname or "").casefold()
    if parsed.scheme != "https" or parsed.port not in (None, 443):
        raise ErrorSeguridadTavily(f"URL bloqueada fuera de HTTPS Tavily: {_sanitizar_error_tavily(url)}")
    if parsed.username or parsed.password or parsed.fragment or ".." in parsed.path:
        raise ErrorSeguridadTavily("Credenciales en URL, fragmentos o path traversal prohibidos en cliente Tavily.")
    if host == "api.tavily.com" and parsed.path in ("/search", "/extract", "/usage", TAVILY_REDEEM_PATH):
        return texto
    if host == "mcp.tavily.com" and parsed.path in ("/mcp", "/mcp/"):
        return texto
    raise ErrorSeguridadTavily(f"Host o ruta no autorizada en lista blanca Tavily: {host}{parsed.path}")


def validar_url_publica_extraccion(url_objetivo: str) -> str:
    """Evita usar Tavily Extract como proxy SSRF hacia hosts internos, loopback o metadata cloud."""
    texto = (url_objetivo or "").strip()
    parsed = urllib.parse.urlsplit(texto)
    host = (parsed.hostname or "").strip().casefold()
    if parsed.scheme not in ("https", "http") or not host or parsed.username or parsed.password:
        raise ErrorSeguridadTavily("URL de extracción inválida o con credenciales embebidas.")
    if host in ("localhost", "metadata.google.internal", "metadata") or host.endswith((".local", ".internal", ".localhost")):
        raise ErrorSeguridadTavily(f"Host interno/local bloqueado en Tavily Extract: {host!r}")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
            raise ErrorSeguridadTavily(f"IP privada o reservada bloqueada en Tavily Extract: {host!r}")
    except ValueError:
        pass
    return texto


def huella_credencial_tavily(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("ascii")).hexdigest()[:12]


def _sanitizar_error_tavily(texto: str, api_key: str = "") -> str:
    limpio = str(texto or "").strip()
    if api_key and len(api_key) >= 8:
        limpio = limpio.replace(api_key, "[REDACTED_TAVILY_KEY]")
    limpio = re.sub(r"\btvly-[A-Za-z0-9_-]{16,130}\b", "[REDACTED_TAVILY_KEY]", limpio)
    return limpio[:400]


def _proteger_blob_tavily(raw: bytes) -> tuple[bytes, str]:
    if os.name == "nt":
        return proteger(raw), "dpapi_windows"
    sobre = json.dumps({"modo": "posix_0600", "b64": base64.b64encode(raw).decode("ascii")}).encode("utf-8")
    return sobre, "posix_0600"


def _desproteger_blob_tavily(blob: bytes) -> bytes:
    if os.name == "nt":
        return desproteger(blob)
    datos = json.loads(blob.decode("utf-8"))
    if not isinstance(datos, dict) or datos.get("modo") != "posix_0600":
        raise ErrorTavilyOR27("Sobre de credencial local de Tavily inválido.")
    return base64.b64decode(str(datos.get("b64") or ""))


def guardar_credencial_tavily_dpapi(
    api_key: str,
    *,
    nombre_token: str = "or27-tavily-apikey",
    plan_nombre: str = "Researcher Free",
    plan_limite_creditos: int = LIMITE_TAVILY_CREDITOS_MES,
    ruta: Path | None = None,
) -> dict:
    """Cifra y sella la API key definitiva `tvly-*` en Windows DPAPI fuera de Git y OneDrive."""
    ak = validar_credencial_tavily(api_key)
    destino = Path(ruta) if ruta is not None else ruta_secreto_tavily()
    destino.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        restringir_acl(destino.parent)
    else:
        os.chmod(destino.parent, 0o700)

    payload = {
        "provider": "tavily",
        "plan_enforced": "free_no_card",
        "token_name": (nombre_token or "or27-tavily-apikey").strip()[:80],
        "plan_name": (plan_nombre or "Researcher Free").strip()[:60],
        "plan_limit_credits": int(plan_limite_creditos or LIMITE_TAVILY_CREDITOS_MES),
        "api_key": ak,
        "updated_at": time.time(),
    }
    cifrado, esquema = _proteger_blob_tavily(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    temporal: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=destino.parent, prefix="tavily-", delete=False) as fh:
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
        "plan_name": payload["plan_name"],
        "plan_limit_credits": payload["plan_limit_credits"],
        "fingerprint_sha256_12": huella_credencial_tavily(ak),
    }


def obtener_credencial_tavily(*, ruta: Path | None = None) -> dict:
    """Recupera en memoria la API key cifrada de Tavily desde DPAPI."""
    origen = Path(ruta) if ruta is not None else ruta_secreto_tavily()
    if not origen.is_file():
        raise ErrorTavilyOR27("No hay credencial de Tavily sellada en DPAPI.")
    try:
        datos = json.loads(_desproteger_blob_tavily(origen.read_bytes()).decode("utf-8"))
    except Exception as exc:
        raise ErrorTavilyOR27("No se pudo descifrar el almacén DPAPI de Tavily.") from exc
    ak = validar_credencial_tavily(datos.get("api_key", ""))
    return {
        "api_key": ak,
        "token_name": str(datos.get("token_name") or "or27-tavily-apikey"),
        "plan_name": str(datos.get("plan_name") or "Researcher Free"),
        "plan_limit_credits": int(datos.get("plan_limit_credits") or LIMITE_TAVILY_CREDITOS_MES),
        "fuente": "dpapi_local",
        "fingerprint_sha256_12": huella_credencial_tavily(ak),
    }


def tavily_disponible(*, ruta_secreto: Path | None = None) -> bool:
    try:
        return bool(obtener_credencial_tavily(ruta=ruta_secreto).get("api_key"))
    except ErrorTavilyOR27:
        return False


def _http_tavily_real(
    metodo: str,
    url: str,
    headers: dict[str, str],
    cuerpo: bytes | None = None,
    *,
    api_key_para_redaccion: str = "",
    timeout_s: float = TIMEOUT_TAVILY_S,
) -> tuple[int, dict[str, str], bytes]:
    url_segura = validar_url_tavily_segura(url)
    req = urllib.request.Request(url_segura, data=cuerpo, method=metodo.upper())
    req.add_header("User-Agent", "OR27-ZeroTrust-Tavily/5.4")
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
        raise ErrorTavilyOR27(
            f"HTTP {exc.code} desde Tavily API: {_sanitizar_error_tavily(detalle, api_key_para_redaccion)}"
        ) from exc
    except urllib.error.URLError as exc:
        raise ErrorTavilyOR27(
            f"Error de red hacia Tavily API: {_sanitizar_error_tavily(str(exc.reason), api_key_para_redaccion)}"
        ) from exc


def canjear_o_verificar_token_tavily(
    token_o_apikey: str,
    *,
    http_transport: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
) -> dict:
    """Ejecuta el contrato `setup-tickets/redeem` de `tavily.com/agent-setup/SKILL.md` o valida una API key directa."""
    candidato = validar_credencial_tavily(token_o_apikey)
    transporte = http_transport or _http_tavily_real

    api_key_final = candidato
    fue_setup_ticket = False
    try:
        _, _, raw_red = transporte(
            "POST",
            f"{TAVILY_API_BASE}{TAVILY_REDEEM_PATH}",
            {"Content-Type": "application/json", "Accept": "application/json"},
            json.dumps({"ticket": candidato}).encode("utf-8"),
            api_key_para_redaccion=candidato,
        )
        datos_red = json.loads(raw_red.decode("utf-8"))
        devuelta = str((datos_red or {}).get("api_key") or (datos_red or {}).get("apiKey") or "").strip()
        if devuelta:
            api_key_final = validar_credencial_tavily(devuelta)
            fue_setup_ticket = True
    except ErrorTavilyOR27:
        # Si no es un setup-ticket efímero (ej. ya es una API key permanente), verificarla directo contra /usage
        api_key_final = candidato

    plan_nombre = "Researcher Free"
    plan_limite = LIMITE_TAVILY_CREDITOS_MES
    plan_uso = 0
    try:
        _, _, raw_use = transporte(
            "GET",
            f"{TAVILY_API_BASE}/usage",
            {"Authorization": f"Bearer {api_key_final}", "Accept": "application/json"},
            None,
            api_key_para_redaccion=api_key_final,
        )
        datos_use = json.loads(raw_use.decode("utf-8"))
        acc = datos_use.get("account") if isinstance(datos_use.get("account"), dict) else {}
        key_info = datos_use.get("key") if isinstance(datos_use.get("key"), dict) else {}
        if acc.get("current_plan"):
            plan_nombre = str(acc["current_plan"])
        if acc.get("plan_limit") is not None:
            plan_limite = int(acc["plan_limit"])
        if acc.get("plan_usage") is not None:
            plan_uso = int(acc["plan_usage"])
        elif key_info.get("usage") is not None:
            plan_uso = int(key_info["usage"])
    except ErrorTavilyOR27:
        # Validar mediante búsqueda mínima de 1 crédito si /usage no está habilitado para ese alcance
        _, _, _ = transporte(
            "POST",
            f"{TAVILY_API_BASE}/search",
            {"Authorization": f"Bearer {api_key_final}", "Content-Type": "application/json", "Accept": "application/json"},
            json.dumps({"query": "Tavily Search API", "max_results": 1, "search_depth": "basic"}).encode("utf-8"),
            api_key_para_redaccion=api_key_final,
        )

    return {
        "api_key": api_key_final,
        "canjeado_desde_setup_ticket": fue_setup_ticket,
        "plan_nombre": plan_nombre,
        "plan_limite_creditos": plan_limite,
        "plan_uso_remoto": plan_uso,
    }


def configurar_cli_tavily_config_json(api_key: str, *, ruta_config: Path | None = None) -> Path:
    """Persiste `~/.tavily/config.json` con permisos exclusivos del propietario (contrato `tavily.com/agent-setup/SKILL.md`)."""
    ak = validar_credencial_tavily(api_key)
    destino = Path(ruta_config) if ruta_config is not None else (Path.home() / ".tavily" / "config.json")
    destino.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        import getpass
        import subprocess

        usuario = getpass.getuser()
        dominio = os.getenv("USERDOMAIN", "")
        principal = f"{dominio}\\{usuario}" if dominio else usuario
        subprocess.run(
            ["icacls", str(destino.parent), "/inheritance:r", "/grant:r", f"{principal}:(OI)(CI)(F)"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    else:
        os.chmod(destino.parent, 0o700)

    destino.write_text(json.dumps({"api_key": ak}, indent=2) + "\n", encoding="utf-8")
    if os.name == "nt":
        try:
            restringir_acl(destino)
        except Exception:
            pass
    else:
        os.chmod(destino, 0o600)
    return destino


def configurar_mcp_tavily_antigravity(api_key: str, *, ruta_mcp: Path | None = None) -> Path:
    """Fusiona `Tavily` (`https://mcp.tavily.com/mcp/`) en `mcp_config.json` conservando `Neon`, `Upstash` y demás."""
    ak = validar_credencial_tavily(api_key)
    destino = Path(ruta_mcp) if ruta_mcp is not None else ruta_mcp_config_antigravity()
    destino.parent.mkdir(parents=True, exist_ok=True)
    actual: dict = {}
    if destino.is_file():
        try:
            actual = json.loads(destino.read_text(encoding="utf-8"))
        except ValueError:
            actual = {}
    if not isinstance(actual, dict):
        actual = {}
    servers = actual.get("mcpServers")
    if not isinstance(servers, dict):
        servers = {}
        actual["mcpServers"] = servers
    servers["Tavily"] = {
        "serverUrl": TAVILY_MCP_URL,
        "headers": {"Authorization": f"Bearer {ak}"},
    }
    destino.write_text(json.dumps(actual, indent=2), encoding="utf-8")
    if os.name == "nt":
        try:
            restringir_acl(destino)
        except Exception:
            pass
    else:
        os.chmod(destino, 0o600)
    return destino


def aprovisionar_y_sellar_tavily(
    token_o_apikey: str,
    *,
    nombre_token: str = "or27-tavily-apikey",
    actualizar_mcp_antigravity: bool = True,
    ruta_mcp_config: Path | None = None,
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
) -> dict:
    """Canjea/verifica la credencial de Tavily, la sella en DPAPI y configura Tavily Remote MCP sin exponer secretos."""
    verif = canjear_o_verificar_token_tavily(token_o_apikey, http_transport=http_transport)
    ak = verif["api_key"]
    sellado = guardar_credencial_tavily_dpapi(
        ak,
        nombre_token=nombre_token,
        plan_nombre=verif["plan_nombre"],
        plan_limite_creditos=verif["plan_limite_creditos"],
        ruta=ruta_secreto,
    )
    ruta_mcp_escrita = ""
    if actualizar_mcp_antigravity:
        ruta_mcp_escrita = str(configurar_mcp_tavily_antigravity(ak, ruta_mcp=ruta_mcp_config))

    return {
        **sellado,
        "verificado_en_vivo": True,
        "canjeado_desde_setup_ticket": verif["canjeado_desde_setup_ticket"],
        "plan_uso_remoto_creditos": verif["plan_uso_remoto"],
        "mcp_antigravity_actualizado": bool(ruta_mcp_escrita),
    }


def estado_cuota_mensual_tavily(*, ahora_ts: float | None = None, catalogo: dict | None = None) -> dict:
    """Contabiliza créditos mensuales UTC consumidos en `cost_ledger` vía SQL (fail-closed) contra el tope preventivo (900 / 1,000)."""
    cat = catalogo or finops.cargar_catalogo_precios()
    lim_free = int(finops.valor_catalogo("cuotas_tavily", "creditos_mes_free", catalogo=cat))
    tope_prev = int(finops.valor_catalogo("cuotas_tavily", "creditos_mes_tope_preventivo", catalogo=cat))

    ts_ref = time.time() if ahora_ts is None else float(ahora_ts)
    uso = finops.consultar_uso_conector_sql(
        "tavily-search",
        tope_preventivo=tope_prev,
        metrica="input_tokens",
        desde_ts=finops.inicio_mes_utc_ts(ts_ref),
        hasta_ts=ts_ref + 60,
    )
    usados = int(round(float(uso["usado"])))
    return {
        "creditos_mes_free": lim_free,
        "tope_preventivo_creditos": tope_prev,
        "creditos_usados_mes": usados,
        "creditos_restantes_preventivo": max(0, tope_prev - usados),
        "permitido": bool(uso["permitido"]),
    }


def auditar_seguridad_consulta_tavily(
    texto: str,
    *,
    contiene_sensibles: bool = False,
    strict_region: str = "",
) -> str:
    if contiene_sensibles:
        raise ErrorSeguridadTavily(
            "Búsqueda Tavily bloqueada: la solicitud contiene PII o datos sensibles (P1 externo desactivado)."
        )
    if (strict_region or "").strip():
        raise ErrorSeguridadTavily(
            f"Búsqueda Tavily bloqueada por strict_region_residency ({strict_region!r})."
        )
    limpio = (texto or "").strip()
    if not limpio:
        raise ValueError("La consulta para Tavily no puede estar vacía.")
    if len(limpio) > 1000:
        raise ValueError("La consulta para Tavily supera el máximo de 1,000 caracteres.")
    muestra = limpio if len(limpio) >= 3 else f"q {limpio}"
    if compuertas.evaluar_g0(muestra)["contiene_sensibles"] or seguridad_llm.redactar_pii_y_secretos_l1(limpio)["total_redacciones"] > 0:
        raise ErrorSeguridadTavily("Búsqueda Tavily bloqueada: G0 / DLP L1 detectaron PII o credenciales en la consulta.")
    return limpio


def buscar_web_tavily(
    consulta: str,
    *,
    search_depth: str = "basic",
    topic: str = "general",
    max_results: int = 5,
    include_answer: bool = True,
    rerank_cohere: bool = False,
    modelo_rerank: str = "rerank-v5.0-pro",
    task_id: str = "",
    turno: int = 1,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    ruta_secreto: Path | None = None,
    ruta_secreto_cohere: Path | None = None,
    http_transport: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
    http_transport_cohere: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
) -> dict:
    """Ejecuta búsqueda web agéntica en Tavily ($0/mes, guarda 900/1,000 créditos) envuelta con escudo `nonce`."""
    limpia = auditar_seguridad_consulta_tavily(consulta, contiene_sensibles=contiene_sensibles, strict_region=strict_region)
    depth = (search_depth or "basic").strip().casefold()
    if depth not in ("basic", "advanced"):
        raise ValueError("search_depth debe ser 'basic' (1 crédito) o 'advanced' (2 créditos).")
    tema = (topic or "general").strip().casefold()
    if tema not in ("general", "news", "finance"):
        raise ValueError("topic debe ser 'general', 'news' o 'finance'.")

    cat_tv = finops.cargar_catalogo_precios()
    creditos_op = int(
        finops.valor_catalogo(
            "cuotas_tavily",
            "creditos_busqueda_advanced" if depth == "advanced" else "creditos_busqueda_basic",
            catalogo=cat_tv,
        )
    )
    cuota = estado_cuota_mensual_tavily(catalogo=cat_tv)
    if not cuota["permitido"] or (cuota["creditos_usados_mes"] + creditos_op) > cuota["tope_preventivo_creditos"]:
        raise ErrorCuotaTavilyPreventiva(
            f"Guarda mensual de Tavily alcanzada ({cuota['creditos_usados_mes']} + {creditos_op} > "
            f"{cuota['tope_preventivo_creditos']} de {cuota['creditos_mes_free']} créditos/mes)."
        )
    tope_tv = int(cuota["tope_preventivo_creditos"])
    lim_tv = int(cuota["creditos_mes_free"])
    res_q = finops.verificar_y_reservar_cuota_conector(
        "tavily-search",
        tope_preventivo=tope_tv,
        unidades=float(creditos_op),
        metrica="input_tokens",
        desde_ts=finops.inicio_mes_utc_ts(),
    )
    if not res_q["permitido"]:
        raise ErrorCuotaTavilyPreventiva(
            f"Guarda mensual de Tavily alcanzada ({int(res_q['usado'])} + {creditos_op} > "
            f"{tope_tv} de {lim_tv} créditos/mes)."
        )

    try:
        cred = obtener_credencial_tavily(ruta=ruta_secreto)
        payload = {
            "query": limpia,
            "search_depth": depth,
            "topic": tema,
            "max_results": max(1, min(15, int(max_results or 5))),
            "include_answer": bool(include_answer),
        }
        hdrs = {
            "Authorization": f"Bearer {cred['api_key']}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        transporte = http_transport or _http_tavily_real
        t0 = time.monotonic()
        _, _, raw = transporte(
            "POST",
            f"{TAVILY_API_BASE}/search",
            hdrs,
            json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            api_key_para_redaccion=cred["api_key"],
        )
        latencia_ms = round((time.monotonic() - t0) * 1000.0, 2)

        datos = json.loads(raw.decode("utf-8"))
        resultados_raw = datos.get("results") if isinstance(datos.get("results"), list) else []
        resultados = []
        for r in resultados_raw:
            if not isinstance(r, dict):
                continue
            resultados.append(
                {
                    "titulo": str(r.get("title") or "")[:300],
                    "url": str(r.get("url") or "")[:600],
                    "contenido": str(r.get("content") or "")[:3000],
                    "score": round(float(r.get("score") or 0.0), 4),
                }
            )
        respuesta_sintesis = str(datos.get("answer") or "").strip()

        rerank_aplicado = False
        if rerank_cohere and len(resultados) > 1:
            from . import cohere_integracion

            if http_transport_cohere is not None or cohere_integracion.cohere_disponible(ruta_secreto=ruta_secreto_cohere):
                try:
                    res_rk = cohere_integracion.reordenar_documentos_cohere(
                        limpia,
                        [f"{r['titulo']}\n{r['contenido']}" for r in resultados],
                        modelo=modelo_rerank,
                        top_n=len(resultados),
                        task_id=task_id,
                        turno=turno,
                        contiene_sensibles=contiene_sensibles,
                        strict_region=strict_region,
                        ruta_secreto=ruta_secreto_cohere,
                        http_transport=http_transport_cohere,
                    )
                    orden_nuevo = []
                    for item in res_rk.get("resultados") or []:
                        idx_rk = int(item.get("index_original", -1))
                        if 0 <= idx_rk < len(resultados):
                            copia_r = dict(resultados[idx_rk], rerank_score=item["relevance_score"])
                            orden_nuevo.append(copia_r)
                    if orden_nuevo:
                        resultados = orden_nuevo
                        rerank_aplicado = True
                except (
                    cohere_integracion.ErrorCohereOR27,
                    cohere_integracion.ErrorSeguridadCohere,
                    cohere_integracion.ErrorCuotaCoherePreventiva,
                    ValueError,
                ):
                    rerank_aplicado = False

        finops.registrar_uso_y_costo(
            task_id=task_id or "tavily-search-p1",
            turno=max(1, int(turno or 1)),
            agent_role="plan",
            proveedor_cli="tavily-search",
            modelo=f"tavily-search-{depth}",
            familia="tavily",
            region="global",
            token_source="compute",
            input_tokens=creditos_op,
            output_tokens=len(resultados),
            costo_reportado_proveedor_usd=0.0,
            emitir_sse=bool(task_id),
        )
    finally:
        finops.liberar_reserva_cuota_conector(res_q["reserva_id"])

    cuerpo_serializado = json.dumps({"respuesta": respuesta_sintesis, "resultados": resultados}, ensure_ascii=False)
    blindado = perfiles_mcp.blindar_respuesta_conector_externo(cuerpo_serializado, conector="tavily_ai_search")
    return {
        "ok": True,
        "proveedor": "tavily_ai_search",
        "consulta": limpia,
        "search_depth": depth,
        "topic": tema,
        "creditos_consumidos": creditos_op,
        "rerank_cohere_aplicado": rerank_aplicado,
        "respuesta": respuesta_sintesis,
        "resultados": resultados,
        "latencia_ms": latencia_ms,
        "desembolso_neto_usd": 0.0,
        "nonce": blindado["nonce"],
        "sobre_seguro": blindado["sobre_seguro"],
    }


def extraer_urls_tavily(
    urls: list[str],
    *,
    extract_depth: str = "basic",
    task_id: str = "",
    turno: int = 1,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
) -> dict:
    """Extrae Markdown limpio de URLs públicas verificadas contra anti-SSRF con Tavily Extract."""
    if contiene_sensibles:
        raise ErrorSeguridadTavily("Tavily Extract bloqueado: la tarea contiene PII o datos sensibles.")
    if (strict_region or "").strip():
        raise ErrorSeguridadTavily(f"Tavily Extract bloqueado por strict_region_residency ({strict_region!r}).")
    if not urls or len(urls) > MAX_URLS_EXTRACT:
        raise ValueError(f"Envía entre 1 y {MAX_URLS_EXTRACT} URLs públicas para Tavily Extract.")

    urls_limpias = [validar_url_publica_extraccion(u) for u in urls]
    depth = (extract_depth or "basic").strip().casefold()
    if depth not in ("basic", "advanced"):
        raise ValueError("extract_depth debe ser 'basic' o 'advanced'.")

    cat_tv = finops.cargar_catalogo_precios()
    urls_por_cred = max(1, int(finops.valor_catalogo("cuotas_tavily", "urls_por_credito_extract", catalogo=cat_tv)))
    mult_depth = int(
        finops.valor_catalogo(
            "cuotas_tavily",
            "creditos_busqueda_advanced" if depth == "advanced" else "creditos_busqueda_basic",
            catalogo=cat_tv,
        )
    )
    creditos_op = max(1, int(math.ceil(len(urls_limpias) / float(urls_por_cred)))) * mult_depth
    cuota = estado_cuota_mensual_tavily(catalogo=cat_tv)
    if not cuota["permitido"] or (cuota["creditos_usados_mes"] + creditos_op) > cuota["tope_preventivo_creditos"]:
        raise ErrorCuotaTavilyPreventiva(
            f"Guarda mensual de Tavily alcanzada ({cuota['creditos_usados_mes']} + {creditos_op} > "
            f"{cuota['tope_preventivo_creditos']} créditos/mes)."
        )
    tope_tv = int(cuota["tope_preventivo_creditos"])
    res_q = finops.verificar_y_reservar_cuota_conector(
        "tavily-search",
        tope_preventivo=tope_tv,
        unidades=float(creditos_op),
        metrica="input_tokens",
        desde_ts=finops.inicio_mes_utc_ts(),
    )
    if not res_q["permitido"]:
        raise ErrorCuotaTavilyPreventiva(
            f"Guarda mensual de Tavily alcanzada ({int(res_q['usado'])} + {creditos_op} > "
            f"{tope_tv} créditos/mes)."
        )

    try:
        cred = obtener_credencial_tavily(ruta=ruta_secreto)
        hdrs = {
            "Authorization": f"Bearer {cred['api_key']}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        transporte = http_transport or _http_tavily_real
        t0 = time.monotonic()
        _, _, raw = transporte(
            "POST",
            f"{TAVILY_API_BASE}/extract",
            hdrs,
            json.dumps({"urls": urls_limpias, "extract_depth": depth}, ensure_ascii=False).encode("utf-8"),
            api_key_para_redaccion=cred["api_key"],
        )
        latencia_ms = round((time.monotonic() - t0) * 1000.0, 2)

        datos = json.loads(raw.decode("utf-8"))
        extraidos = []
        for item in (datos.get("results") or []):
            if isinstance(item, dict):
                extraidos.append(
                    {
                        "url": str(item.get("url") or "")[:600],
                        "contenido_limpio": str(item.get("raw_content") or "")[:12000],
                    }
                )

        finops.registrar_uso_y_costo(
            task_id=task_id or "tavily-extract-p1",
            turno=max(1, int(turno or 1)),
            agent_role="plan",
            proveedor_cli="tavily-search",
            modelo=f"tavily-extract-{depth}",
            familia="tavily",
            region="global",
            token_source="compute",
            input_tokens=creditos_op,
            output_tokens=len(extraidos),
            costo_reportado_proveedor_usd=0.0,
            emitir_sse=bool(task_id),
        )
    finally:
        finops.liberar_reserva_cuota_conector(res_q["reserva_id"])
    blindado = perfiles_mcp.blindar_respuesta_conector_externo(
        json.dumps(extraidos, ensure_ascii=False), conector="tavily_extract"
    )
    return {
        "ok": True,
        "proveedor": "tavily_extract",
        "creditos_consumidos": creditos_op,
        "resultados": extraidos,
        "latencia_ms": latencia_ms,
        "desembolso_neto_usd": 0.0,
        "nonce": blindado["nonce"],
        "sobre_seguro": blindado["sobre_seguro"],
    }


def estado_tavily(*, ruta_secreto: Path | None = None) -> dict:
    """Resumen público sin secretos del estado de Tavily AI Search & MCP en OR27."""
    cuota = estado_cuota_mensual_tavily()
    try:
        cred = obtener_credencial_tavily(ruta=ruta_secreto)
    except ErrorTavilyOR27:
        return {
            "configurado": False,
            "listo": False,
            "proveedor": "tavily_ai_search",
            "costo_mensual_usd": 0.0,
            **cuota,
        }
    return {
        "configurado": True,
        "listo": bool(cuota["permitido"]),
        "proveedor": "tavily_ai_search",
        "token_name": cred["token_name"],
        "plan_name": cred["plan_name"],
        "fingerprint_sha256_12": cred["fingerprint_sha256_12"],
        "mcp_remoto": TAVILY_MCP_URL,
        "sin_tarjeta_obligatorio": True,
        "costo_mensual_usd": 0.0,
        **cuota,
    }
