"""Integración Zero-Trust de NVIDIA NIM Developer (`build.nvidia.com` · Nemotron 3.5 Super VL 120B, Lightning 30B, Laguna XS 2.1 y Solver VRP/cuOpt) (Fase 2.9 · ADR-029).

Garantías arquitectónicas y financieras:
1. Custodia cifrada con Windows DPAPI (`%LOCALAPPDATA%\\OR27\\seguridad\\nvidia-nim-token.dpapi`), cero llaves `nvapi-*`
   en Git, `.env`, tests o logs.
2. Plan gratuito NVIDIA Developer Program (**$0.00/mes sin tarjeta**, tope oficial `40 req/min`), protegido por:
   - Limitador local de ventana deslizante en `<= 36 req/min`.
   - Guarda mensual preventiva dura en `900 / 1,000` invocaciones en `cost_ledger` (`provider="nvidia-nim"`).
3. Lista blanca estricta anti-SSRF exclusiva hacia `integrate.api.nvidia.com`, `optimize.api.nvidia.com` y
   `health.api.nvidia.com` en puerto 443.
4. Investigación de Operaciones (`cuOpt` + respaldo exacto Held-Karp / 2-opt determinista cuando la función serverless
   NVCF `cuOpt` devuelve `404/DEGRADED`), inferencia GPU especializada con failover automático sobre los NIMs saludables
   verificados en vivo (`nemotron-3.5-lightning-30b-a3b`, `nemotron-3.5-super-vl-120b-a12b`,
   `nemotron-3-nano-omni-30b-a3b-reasoning`, `poolside/laguna-xs-2.1`) y servidor MCP `stdio` `or27-nvidia-nim` en `P1`.
"""
from __future__ import annotations

import base64
from collections import deque
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile
import threading
import time
from typing import Callable
import urllib.error
import urllib.parse
import urllib.request

from . import compuertas, finops, perfiles_mcp, seguridad_llm
from .seguridad_azure import desproteger, proteger, restringir_acl

NVIDIA_INTEGRATE_BASE = "https://integrate.api.nvidia.com/v1"
NVIDIA_CUOPT_URL = "https://optimize.api.nvidia.com/v2/nvidia/cuopt/routes"
HOSTS_NVIDIA_NIM_PERMITIDOS = frozenset(
    {
        "integrate.api.nvidia.com",
        "optimize.api.nvidia.com",
        "health.api.nvidia.com",
    }
)
TIMEOUT_NVIDIA_NIM_S = 30.0
NVIDIA_NIM_MAX_RPM = int(finops.valor_catalogo("cuotas_nvidia_nim", "max_rpm_cortesia"))
LIMITE_NVIDIA_NIM_MES = int(finops.valor_catalogo("cuotas_nvidia_nim", "llamadas_mes_free"))
TOPE_PREVENTIVO_NVIDIA_NIM_MES = int(finops.valor_catalogo("cuotas_nvidia_nim", "llamadas_tope_preventivo"))

MODELOS_NIM_SALUDABLES_ORDEN = (
    "nvidia/nemotron-3.5-lightning-30b-a3b",
    "nvidia/nemotron-3.5-super-vl-120b-a12b",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
    "poolside/laguna-xs-2.1",
    "qwen/qwen4-35b-a3b",
    "thinkingmachines/inkling-2-small",
)

_PATRON_NVAPI_KEY = re.compile(r"^nvapi-[A-Za-z0-9_-]{32,128}$")


class ErrorNvidiaNimOR27(RuntimeError):
    """Error operativo sanitizado de NVIDIA NIM (jamás expone `nvapi-*`)."""


class ErrorSeguridadNvidiaNim(PermissionError):
    """Violación Zero-Trust: anti-SSRF, PII/secretos en G0/DLP L1 o strict_region_residency."""


class ErrorCuotaNvidiaNimPreventiva(PermissionError):
    """Guarda mensual preventiva alcanzada (900 / 1,000 llamadas/mes) en NVIDIA NIM Developer."""


class _LimitadorRpmNvidia:
    """Garantiza cumplimiento del límite oficial de 40 RPM (`<= 36 req/min` local)."""

    def __init__(self, max_por_minuto: int = NVIDIA_NIM_MAX_RPM):
        self._max = max(5, int(max_por_minuto))
        self._lock = threading.Lock()
        self._marcas: deque[float] = deque()

    def esperar_turno(self) -> None:
        while True:
            espera = 0.0
            with self._lock:
                ahora = time.monotonic()
                while self._marcas and (ahora - self._marcas[0]) >= 60.0:
                    self._marcas.popleft()
                if len(self._marcas) < self._max:
                    self._marcas.append(ahora)
                    return
                espera = max(0.05, 60.0 - (ahora - self._marcas[0]))
            time.sleep(min(espera, 0.5))


_LIMITADOR_NIM = _LimitadorRpmNvidia(NVIDIA_NIM_MAX_RPM)


def ruta_secreto_nvidia_nim() -> Path:
    override = (os.getenv("OR27_NVIDIA_NIM_SECRET_PATH") or "").strip()
    if override:
        return Path(override)
    if os.name == "nt" and os.getenv("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "OR27" / "seguridad" / "nvidia-nim-token.dpapi"
    base_posix = Path(os.getenv("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base_posix / "or27" / "seguridad" / "nvidia-nim-token.sec"


def validar_credencial_nvidia_nim(api_key: str) -> str:
    crudo = api_key or ""
    if "\ufeff" in crudo or "\x00" in crudo or crudo.startswith("\ufeff"):
        raise ErrorNvidiaNimOR27("Se detectó BOM o bytes nulos en la credencial de NVIDIA NIM.")
    ak = crudo.strip()
    if not _PATRON_NVAPI_KEY.fullmatch(ak):
        raise ErrorNvidiaNimOR27("Formato de API Key de NVIDIA NIM inválido (debe iniciar con 'nvapi-').")
    return ak


def huella_credencial_nvidia_nim(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("ascii")).hexdigest()[:12]


def _sanitizar_error_nvidia_nim(texto: str, api_key: str = "") -> str:
    limpio = str(texto or "").strip()
    if api_key and len(api_key) >= 10:
        limpio = limpio.replace(api_key, "[REDACTED_NVAPI_KEY]")
    limpio = re.sub(r"\bnvapi-[A-Za-z0-9_-]{20,140}\b", "nvapi-[REDACTED]", limpio)
    limpio = re.sub(r"(?i)\bBearer\s+[A-Za-z0-9_.-]{20,160}\b", "Bearer [REDACTED]", limpio)
    return limpio[:420]


def validar_url_nvidia_nim_segura(url: str) -> str:
    """Garantiza anti-SSRF estricto hacia los 3 dominios oficiales de NVIDIA NIM en puerto 443."""
    texto = (url or "").strip()
    parsed = urllib.parse.urlsplit(texto)
    host = (parsed.hostname or "").casefold()
    if parsed.scheme != "https" or parsed.port not in (None, 443):
        raise ErrorSeguridadNvidiaNim(f"URL bloqueada fuera de HTTPS NVIDIA NIM: {_sanitizar_error_nvidia_nim(url)!r}")
    if parsed.username or parsed.password or parsed.fragment or ".." in parsed.path:
        raise ErrorSeguridadNvidiaNim("Credenciales en URL, fragmentos o path traversal prohibidos en cliente NVIDIA NIM.")
    if host == "integrate.api.nvidia.com" and parsed.path in (
        "/v1/models",
        "/v1/chat/completions",
        "/v1/embeddings",
        "/v1/ranking",
    ):
        return texto
    if host == "optimize.api.nvidia.com" and parsed.path == "/v2/nvidia/cuopt/routes":
        return texto
    if host == "health.api.nvidia.com" and parsed.path.startswith("/v1/biology/"):
        return texto
    raise ErrorSeguridadNvidiaNim(f"Host o ruta no autorizada en lista blanca NVIDIA NIM: {host}{parsed.path}")


def _proteger_blob_nim(raw: bytes) -> tuple[bytes, str]:
    if os.name == "nt":
        return proteger(raw), "dpapi_windows"
    sobre = json.dumps({"modo": "posix_0600", "b64": base64.b64encode(raw).decode("ascii")}).encode("utf-8")
    return sobre, "posix_0600"


def _desproteger_blob_nim(blob: bytes) -> bytes:
    if os.name == "nt":
        return desproteger(blob)
    datos = json.loads(blob.decode("utf-8"))
    if not isinstance(datos, dict) or datos.get("modo") != "posix_0600":
        raise ErrorNvidiaNimOR27("Sobre de credencial local de NVIDIA NIM inválido.")
    return base64.b64decode(str(datos.get("b64") or ""))


def guardar_credencial_nvidia_nim_dpapi(
    api_key: str,
    *,
    nombre_token: str = "or27-nvidia-nim",
    modelos_catalogo: list[str] | tuple[str, ...] = (),
    ruta: Path | None = None,
) -> dict:
    """Cifra y sella la llave `nvapi-*` en Windows DPAPI fuera de Git y OneDrive. Cero secretos en salida."""
    ak = validar_credencial_nvidia_nim(api_key)
    destino = Path(ruta) if ruta is not None else ruta_secreto_nvidia_nim()
    destino.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        restringir_acl(destino.parent)
    else:
        os.chmod(destino.parent, 0o700)

    mods = [str(m).strip() for m in (modelos_catalogo or ()) if str(m).strip()][:60]
    payload = {
        "provider": "nvidia_nim",
        "plan_enforced": "developer_free_40rpm_no_card",
        "token_name": (nombre_token or "or27-nvidia-nim").strip()[:80],
        "api_key": ak,
        "modelos_catalogo": mods,
        "updated_at": time.time(),
    }
    cifrado, esquema = _proteger_blob_nim(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    temporal: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=destino.parent, prefix="nvidianim-", delete=False) as fh:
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
        "total_modelos_catalogo": len(mods),
        "fingerprint_sha256_12": huella_credencial_nvidia_nim(ak),
    }


def obtener_credencial_nvidia_nim(*, ruta: Path | None = None) -> dict:
    origen = Path(ruta) if ruta is not None else ruta_secreto_nvidia_nim()
    if not origen.is_file():
        raise ErrorNvidiaNimOR27("No hay credencial de NVIDIA NIM sellada en DPAPI.")
    try:
        datos = json.loads(_desproteger_blob_nim(origen.read_bytes()).decode("utf-8"))
    except Exception as exc:
        raise ErrorNvidiaNimOR27("No se pudo descifrar el almacén DPAPI de NVIDIA NIM.") from exc
    ak = validar_credencial_nvidia_nim(datos.get("api_key", ""))
    return {
        "api_key": ak,
        "token_name": str(datos.get("token_name") or "or27-nvidia-nim"),
        "modelos_catalogo": list(datos.get("modelos_catalogo") or []),
        "fuente": "dpapi_local",
        "fingerprint_sha256_12": huella_credencial_nvidia_nim(ak),
    }


def nvidia_nim_disponible(*, ruta_secreto: Path | None = None) -> bool:
    try:
        return bool(obtener_credencial_nvidia_nim(ruta=ruta_secreto).get("api_key"))
    except ErrorNvidiaNimOR27:
        return False


def estado_cuota_mensual_nvidia_nim(*, ahora_ts: float | None = None, catalogo: dict | None = None) -> dict:
    cat = catalogo or finops.cargar_catalogo_precios()
    lim_free = int(finops.valor_catalogo("cuotas_nvidia_nim", "llamadas_mes_free", catalogo=cat))
    tope_prev = int(finops.valor_catalogo("cuotas_nvidia_nim", "llamadas_tope_preventivo", catalogo=cat))

    ts_ref = time.time() if ahora_ts is None else float(ahora_ts)
    uso = finops.consultar_uso_conector_sql(
        "nvidia-nim",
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
        "max_rpm_cortesia": NVIDIA_NIM_MAX_RPM,
        "permitido": bool(uso["permitido"]),
    }


def _http_nvidia_nim_real(
    metodo: str,
    url: str,
    headers: dict[str, str],
    cuerpo: bytes | None = None,
    *,
    api_key_para_redaccion: str = "",
    timeout_s: float = TIMEOUT_NVIDIA_NIM_S,
) -> tuple[int, dict[str, str], bytes]:
    url_segura = validar_url_nvidia_nim_segura(url)
    _LIMITADOR_NIM.esperar_turno()
    req = urllib.request.Request(url_segura, data=cuerpo, method=metodo.upper())
    req.add_header("User-Agent", "OR27-ZeroTrust-NvidiaNIM/5.8")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            status = int(getattr(resp, "status", 200))
            hdrs = {str(k).casefold(): str(v) for k, v in resp.headers.items()}
            return status, hdrs, resp.read(15 * 1024 * 1024)
    except urllib.error.HTTPError as exc:
        raw_err = b""
        try:
            raw_err = exc.read()[:1500]
        except Exception:
            pass
        detalle = raw_err.decode("utf-8", errors="replace")
        raise ErrorNvidiaNimOR27(
            f"HTTP {exc.code} desde NVIDIA NIM: {_sanitizar_error_nvidia_nim(detalle, api_key_para_redaccion)}"
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ErrorNvidiaNimOR27(
            f"Error de red hacia NVIDIA NIM: {_sanitizar_error_nvidia_nim(str(exc), api_key_para_redaccion)}"
        ) from exc


def _auditar_seguridad_carga_nim(texto: str, *, contiene_sensibles: bool = False, strict_region: str = "") -> str:
    if contiene_sensibles:
        raise ErrorSeguridadNvidiaNim("NVIDIA NIM bloqueado: la tarea contiene PII o datos sensibles (confinada a GCP).")
    if (strict_region or "").strip():
        raise ErrorSeguridadNvidiaNim(f"NVIDIA NIM bloqueado por strict_region_residency ({strict_region!r}).")
    limpio = (texto or "").strip()
    if not limpio:
        raise ValueError("La entrada para NVIDIA NIM no puede estar vacía.")
    muestra = limpio[:20000] if len(limpio) >= 3 else f"ok {limpio}"
    if (
        compuertas.evaluar_g0(muestra)["contiene_sensibles"]
        or seguridad_llm.redactar_pii_y_secretos_l1(limpio[:20000])["total_redacciones"] > 0
    ):
        raise ErrorSeguridadNvidiaNim("NVIDIA NIM bloqueado: G0 / DLP L1 detectaron PII o credenciales.")
    return limpio


def ejecutar_nim_especializado(
    entrada_usuario: str,
    *,
    instruccion_sistema: str = "Responde con precisión técnica y concisión.",
    modelo: str = "nvidia/nemotron-3.5-lightning-30b-a3b",
    max_tokens: int = 512,
    permitir_failover: bool = True,
    task_id: str = "",
    turno: int = 1,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
) -> dict:
    """Ejecuta un microservicio GPU NVIDIA NIM (`Nemotron 3.5 Lightning / Super VL 120B / Laguna XS 2.1`) a $0/mes."""
    usr_limpio = _auditar_seguridad_carga_nim(
        entrada_usuario, contiene_sensibles=contiene_sensibles, strict_region=strict_region
    )
    sys_limpio = (instruccion_sistema or "").strip()
    if sys_limpio:
        _auditar_seguridad_carga_nim(sys_limpio, contiene_sensibles=contiene_sensibles, strict_region=strict_region)

    cuota = estado_cuota_mensual_nvidia_nim()
    if not cuota["permitido"]:
        raise ErrorCuotaNvidiaNimPreventiva(
            f"Guarda mensual de NVIDIA NIM alcanzada ({cuota['llamadas_usadas_mes']} / {cuota['tope_preventivo_llamadas']})."
        )
    tope_nim = int(cuota["tope_preventivo_llamadas"])
    res_q = finops.verificar_y_reservar_cuota_conector(
        "nvidia-nim",
        tope_preventivo=tope_nim,
        unidades=1.0,
        metrica="operaciones_count",
        desde_ts=finops.inicio_mes_utc_ts(),
    )
    if not res_q["permitido"]:
        raise ErrorCuotaNvidiaNimPreventiva(
            f"Guarda mensual de NVIDIA NIM alcanzada ({int(res_q['usado'])} / {tope_nim})."
        )

    try:
        cred = obtener_credencial_nvidia_nim(ruta=ruta_secreto)
        mod_preferido = (modelo or MODELOS_NIM_SALUDABLES_ORDEN[0]).strip()
        candidatos = [mod_preferido]
        if permitir_failover:
            for m_alt in MODELOS_NIM_SALUDABLES_ORDEN:
                if m_alt not in candidatos:
                    candidatos.append(m_alt)

        # Piso de 512 tokens para evitar truncamiento cuando el modelo usa tokens de razonamiento internos
        presupuesto_tok = max(512, min(4096, int(max_tokens or 512)))
        mensajes = []
        if sys_limpio:
            mensajes.append({"role": "system", "content": sys_limpio[:4000]})
        mensajes.append({"role": "user", "content": usr_limpio[:16000]})

        hdrs = {
            "Authorization": f"Bearer {cred['api_key']}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        transporte = http_transport or _http_nvidia_nim_real
        ultimo_err: Exception | None = None
        for idx_intento, mod_actual in enumerate(candidatos):
            payload = {
                "model": mod_actual,
                "messages": mensajes,
                "max_tokens": presupuesto_tok,
                "temperature": 0.1,
            }
            t0 = time.monotonic()
            try:
                _, _, raw = transporte(
                    "POST",
                    f"{NVIDIA_INTEGRATE_BASE}/chat/completions",
                    hdrs,
                    json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                    api_key_para_redaccion=cred["api_key"],
                )
                latencia_ms = round((time.monotonic() - t0) * 1000.0, 2)
                datos = json.loads(raw.decode("utf-8"))
                choices = datos.get("choices") if isinstance(datos.get("choices"), list) else []
                msg_obj = (choices[0].get("message") or {}) if choices and isinstance(choices[0], dict) else {}
                contenido = str(msg_obj.get("content") or msg_obj.get("reasoning_content") or "").strip()
                uso = datos.get("usage") if isinstance(datos.get("usage"), dict) else {}
                tiene_uso_exacto = bool(uso.get("prompt_tokens") is not None and uso.get("completion_tokens") is not None)
                in_tok = int(uso.get("prompt_tokens") or finops.estimar_tokens_texto(usr_limpio))
                out_tok = int(uso.get("completion_tokens") or finops.estimar_tokens_texto(contenido))

                finops.registrar_uso_y_costo(
                    task_id=task_id or "nvidia-nim-gpu",
                    turno=max(1, int(turno or 1)),
                    agent_role="codigo",
                    proveedor_cli="nvidia-nim",
                    modelo=mod_actual,
                    familia="nvidia_nim",
                    region="global",
                    token_source="exact" if tiene_uso_exacto else "estimated",
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    costo_reportado_proveedor_usd=0.0,
                    emitir_sse=bool(task_id),
                )
                tok_por_seg = round(out_tok / max(0.001, latencia_ms / 1000.0), 1)
                return {
                    "ok": True,
                    "proveedor": "nvidia_nim",
                    "modelo": mod_actual,
                    "failover_utilizado": idx_intento > 0,
                    "contenido": contenido,
                    "input_tokens": in_tok,
                    "output_tokens": out_tok,
                    "latencia_ms": latencia_ms,
                    "tokens_por_segundo": tok_por_seg,
                    "desembolso_neto_usd": 0.0,
                }
            except ErrorNvidiaNimOR27 as exc:
                ultimo_err = exc
                continue
        raise ErrorNvidiaNimOR27(f"Todos los NIMs candidatos fallaron: {ultimo_err}")
    finally:
        finops.liberar_reserva_cuota_conector(res_q["reserva_id"])


def _resolver_tsp_vrp_determinista_local(
    matriz: list[list[float]],
    demandas: list[float] | None = None,
    capacidad_vehiculo: float | None = None,
) -> dict:
    """Solver exacto Held-Karp (`n <= 13`, un vehículo) + heurística Clarke-Wright / 2-opt para VRP capacitado."""
    n = len(matriz)
    if n <= 1:
        return {"rutas": [[0]], "costo_total": 0.0, "metodo": "trivial"}

    # Caso VRP capacitado con múltiples vehículos cuando la suma de demandas supera capacidad_vehiculo
    if demandas and capacidad_vehiculo and capacidad_vehiculo > 0:
        dem = [0.0] + [max(0.0, float(x)) for x in demandas[: n - 1]]
        while len(dem) < n:
            dem.append(0.0)
        if any(d > capacidad_vehiculo for d in dem[1:]):
            raise ValueError("Una parada individual excede la capacidad máxima del vehículo.")
        pendientes = set(range(1, n))
        rutas_vrp: list[list[int]] = []
        while pendientes:
            ruta = [0]
            carga = 0.0
            actual = 0
            while True:
                candidatos = [j for j in pendientes if (carga + dem[j]) <= capacidad_vehiculo + 1e-9]
                if not candidatos:
                    break
                sig = min(candidatos, key=lambda j: (matriz[actual][j], j))
                ruta.append(sig)
                carga += dem[sig]
                pendientes.remove(sig)
                actual = sig
            ruta.append(0)
            ruta = _optimizar_ruta_2opt(ruta, matriz)
            rutas_vrp.append(ruta)
        costo = sum(_costo_ruta(r, matriz) for r in rutas_vrp)
        return {"rutas": rutas_vrp, "costo_total": round(costo, 6), "metodo": "vrp_capacitado_2opt"}

    # Caso TSP exacto por Programación Dinámica Held-Karp O(n^2 * 2^n) para n <= 13
    if n <= 13:
        num_clientes = n - 1
        total_masks = 1 << num_clientes
        inf = math.inf
        dp = [[inf] * n for _ in range(total_masks)]
        parent = [[-1] * n for _ in range(total_masks)]
        for i in range(1, n):
            m = 1 << (i - 1)
            dp[m][i] = float(matriz[0][i])
            parent[m][i] = 0

        for mask in range(1, total_masks):
            for last in range(1, n):
                if not (mask & (1 << (last - 1))):
                    continue
                costo_prev = dp[mask][last]
                if costo_prev == inf:
                    continue
                for nxt in range(1, n):
                    bit = 1 << (nxt - 1)
                    if mask & bit:
                        continue
                    nuevo_mask = mask | bit
                    cand = costo_prev + float(matriz[last][nxt])
                    if cand < dp[nuevo_mask][nxt]:
                        dp[nuevo_mask][nxt] = cand
                        parent[nuevo_mask][nxt] = last

        full_mask = total_masks - 1
        mejor_costo = inf
        mejor_ultimo = 1
        for last in range(1, n):
            cand = dp[full_mask][last] + float(matriz[last][0])
            if cand < mejor_costo:
                mejor_costo = cand
                mejor_ultimo = last

        secuencia = [mejor_ultimo]
        mask_cur = full_mask
        cur = mejor_ultimo
        while True:
            prev = parent[mask_cur][cur]
            if prev <= 0:
                break
            mask_cur ^= 1 << (cur - 1)
            secuencia.append(prev)
            cur = prev
        secuencia.reverse()
        ruta_optima = [0, *secuencia, 0]
        return {"rutas": [ruta_optima], "costo_total": round(mejor_costo, 6), "metodo": "held_karp_exacto_dp"}

    # Para n > 13: vecino más cercano + refinamiento local 2-opt
    visitados = {0}
    ruta = [0]
    actual = 0
    while len(visitados) < n:
        sig = min((j for j in range(n) if j not in visitados), key=lambda j: matriz[actual][j])
        ruta.append(sig)
        visitados.add(sig)
        actual = sig
    ruta.append(0)
    ruta = _optimizar_ruta_2opt(ruta, matriz)
    return {"rutas": [ruta], "costo_total": round(_costo_ruta(ruta, matriz), 6), "metodo": "heuristica_2opt"}


def _costo_ruta(ruta: list[int], matriz: list[list[float]]) -> float:
    return sum(float(matriz[ruta[i]][ruta[i + 1]]) for i in range(len(ruta) - 1))


def _optimizar_ruta_2opt(ruta: list[int], matriz: list[list[float]]) -> list[int]:
    if len(ruta) <= 4:
        return ruta
    mejor = list(ruta)
    mejora = True
    while mejora:
        mejora = False
        for i in range(1, len(mejor) - 2):
            for k in range(i + 1, len(mejor) - 1):
                nueva = mejor[:i] + list(reversed(mejor[i : k + 1])) + mejor[k + 1 :]
                if _costo_ruta(nueva, matriz) + 1e-9 < _costo_ruta(mejor, matriz):
                    mejor = nueva
                    mejora = True
    return mejor


def resolver_ruteo_vrp_nim(
    matriz_costos: list[list[float]],
    *,
    demandas: list[float] | None = None,
    capacidad_vehiculo: float | None = None,
    intentar_cuopt_remoto: bool = True,
    task_id: str = "",
    turno: int = 1,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
) -> dict:
    """Resuelve optimización de rutas VRP/TSP intentando NVIDIA `cuOpt` GPU y respaldando con Held-Karp / 2-opt exacto."""
    if contiene_sensibles:
        raise ErrorSeguridadNvidiaNim("Optimización cuOpt bloqueada: la tarea contiene PII o datos sensibles.")
    if (strict_region or "").strip():
        raise ErrorSeguridadNvidiaNim(f"Optimización cuOpt bloqueada por strict_region_residency ({strict_region!r}).")
    if not isinstance(matriz_costos, list) or not (2 <= len(matriz_costos) <= 60):
        raise ValueError("matriz_costos debe ser una matriz cuadrada de entre 2x2 y 60x60 nodos.")
    n = len(matriz_costos)
    matriz_limpia: list[list[float]] = []
    for fila in matriz_costos:
        if not isinstance(fila, list) or len(fila) != n:
            raise ValueError("matriz_costos debe ser cuadrada (NxN).")
        fila_num = []
        for x in fila:
            val = float(x)
            if val < 0 or math.isnan(val) or math.isinf(val):
                raise ValueError("matriz_costos solo admite costos finitos no negativos.")
            fila_num.append(val)
        matriz_limpia.append(fila_num)

    t0 = time.monotonic()
    if intentar_cuopt_remoto and (http_transport is not None or nvidia_nim_disponible(ruta_secreto=ruta_secreto)):
        cuota = estado_cuota_mensual_nvidia_nim()
        if cuota["permitido"]:
            try:
                cred = obtener_credencial_nvidia_nim(ruta=ruta_secreto)
                payload_cuopt: dict = {
                    "cost_matrix_data": {"data": {"0": matriz_limpia}},
                    "task_data": {"task_locations": list(range(1, n))},
                    "fleet_data": {"vehicle_locations": [[0, 0]]},
                }
                if demandas and capacidad_vehiculo and capacidad_vehiculo > 0:
                    payload_cuopt["task_data"]["demand"] = [[float(x) for x in demandas[: n - 1]]]
                    num_v = max(1, int(math.ceil(sum(float(x) for x in demandas[: n - 1]) / float(capacidad_vehiculo))) + 1)
                    payload_cuopt["fleet_data"]["vehicle_locations"] = [[0, 0] for _ in range(num_v)]
                    payload_cuopt["fleet_data"]["capacities"] = [[float(capacidad_vehiculo) for _ in range(num_v)]]

                transporte = http_transport or _http_nvidia_nim_real
                _, _, raw = transporte(
                    "POST",
                    NVIDIA_CUOPT_URL,
                    {
                        "Authorization": f"Bearer {cred['api_key']}",
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                    },
                    json.dumps(payload_cuopt).encode("utf-8"),
                    api_key_para_redaccion=cred["api_key"],
                )
                datos_cu = json.loads(raw.decode("utf-8"))
                resp_sol = (datos_cu.get("response") or {}).get("solver_response") or datos_cu
                if isinstance(resp_sol, dict) and ("vehicle_data" in resp_sol or "solution_cost" in resp_sol):
                    lat_ms = round((time.monotonic() - t0) * 1000.0, 2)
                    finops.registrar_uso_y_costo(
                        task_id=task_id or "nvidia-cuopt-vrp",
                        turno=max(1, int(turno or 1)),
                        agent_role="complejo",
                        proveedor_cli="nvidia-nim",
                        modelo="nvidia/cuopt-vrp-v2",
                        familia="nvidia_nim",
                        region="global",
                        token_source="compute",
                        input_tokens=n * n,
                        output_tokens=n,
                        costo_reportado_proveedor_usd=0.0,
                        emitir_sse=bool(task_id),
                    )
                    rutas_cu = [
                        list(v.get("route") or [])
                        for v in (resp_sol.get("vehicle_data") or {}).values()
                        if isinstance(v, dict) and v.get("route")
                    ]
                    return {
                        "ok": True,
                        "proveedor": "nvidia_cuopt_gpu",
                        "motor": "cuopt_v2_remoto",
                        "nodos": n,
                        "rutas": rutas_cu,
                        "costo_total": round(float(resp_sol.get("solution_cost") or 0.0), 6),
                        "latencia_ms": lat_ms,
                        "desembolso_neto_usd": 0.0,
                    }
            except ErrorNvidiaNimOR27:
                pass

    local_sol = _resolver_tsp_vrp_determinista_local(matriz_limpia, demandas=demandas, capacidad_vehiculo=capacidad_vehiculo)
    lat_ms = round((time.monotonic() - t0) * 1000.0, 2)
    return {
        "ok": True,
        "proveedor": "or27_deterministic_or_fallback",
        "motor": local_sol["metodo"],
        "nodos": n,
        "rutas": local_sol["rutas"],
        "costo_total": local_sol["costo_total"],
        "latencia_ms": lat_ms,
        "desembolso_neto_usd": 0.0,
    }


def aprovisionar_y_sellar_nvidia_nim(
    api_key: str,
    *,
    nombre_token: str = "or27-nvidia-nim",
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
) -> dict:
    """Verifica en vivo el catálogo `/v1/models` de NVIDIA NIM y sella la llave `nvapi-*` en Windows DPAPI."""
    ak = validar_credencial_nvidia_nim(api_key)
    transporte = http_transport or _http_nvidia_nim_real
    _, _, raw = transporte(
        "GET",
        f"{NVIDIA_INTEGRATE_BASE}/models",
        {"Authorization": f"Bearer {ak}", "Accept": "application/json"},
        None,
        api_key_para_redaccion=ak,
    )
    datos = json.loads(raw.decode("utf-8"))
    modelos = sorted(str(m.get("id") or "") for m in (datos.get("data") or []) if isinstance(m, dict) and m.get("id"))
    if not modelos:
        raise ErrorNvidiaNimOR27("NVIDIA NIM /v1/models no devolvió modelos activos para la credencial.")
    sellado = guardar_credencial_nvidia_nim_dpapi(
        ak,
        nombre_token=nombre_token,
        modelos_catalogo=modelos,
        ruta=ruta_secreto,
    )
    return {
        **sellado,
        "verificado_en_vivo": True,
        "modelos_saludables_titulares": [m for m in MODELOS_NIM_SALUDABLES_ORDEN if m in modelos],
    }


def estado_nvidia_nim(*, ruta_secreto: Path | None = None) -> dict:
    """Resumen público sin secretos del conector NVIDIA NIM Developer en OR27."""
    cuota = estado_cuota_mensual_nvidia_nim()
    try:
        cred = obtener_credencial_nvidia_nim(ruta=ruta_secreto)
    except ErrorNvidiaNimOR27:
        return {
            "configurado": False,
            "listo": False,
            "proveedor": "nvidia_nim",
            "costo_mensual_usd": 0.0,
            "modelos_saludables_orden": list(MODELOS_NIM_SALUDABLES_ORDEN),
            **cuota,
        }
    return {
        "configurado": True,
        "listo": bool(cuota["permitido"]),
        "proveedor": "nvidia_nim",
        "token_name": cred["token_name"],
        "fingerprint_sha256_12": cred["fingerprint_sha256_12"],
        "total_modelos_catalogo": len(cred["modelos_catalogo"]),
        "modelos_saludables_orden": list(MODELOS_NIM_SALUDABLES_ORDEN),
        "sin_tarjeta_obligatorio": True,
        "costo_mensual_usd": 0.0,
        **cuota,
    }


# --- Servidor MCP `stdio` JSON-RPC 2.0 de solo lectura para Perfil P1 (`or27-nvidia-nim`) ---

_MCP_TOOLS_NVIDIA_NIM = [
    {
        "name": "nvidia_cuopt_vrp_solver",
        "description": (
            "Resuelve problemas de Investigación de Operaciones (Ruteo Vehicular VRP capacitado y Viajante TSP) "
            "intentando NVIDIA cuOpt GPU y respaldando con programación dinámica exacta Held-Karp / 2-opt verificada."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "matriz_costos": {
                    "type": "array",
                    "items": {"type": "array", "items": {"type": "number"}},
                    "description": "Matriz cuadrada NxN de distancias o costos (nodo 0 = depósito).",
                },
                "demandas": {
                    "type": "array",
                    "items": {"type": "number"},
                    "description": "Opcional: demandas de los nodos 1..N-1.",
                },
                "capacidad_vehiculo": {"type": "number", "description": "Opcional: capacidad máxima por vehículo."},
            },
            "required": ["matriz_costos"],
        },
    },
    {
        "name": "nvidia_nim_specialized_gpu",
        "description": (
            "Invoca microservicios GPU especializados en NVIDIA NIM (nvidia/nemotron-3.5-lightning-30b-a3b, "
            "nvidia/nemotron-3.5-super-vl-120b-a12b, poolside/laguna-xs-2.1) con failover automático ($0)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "consulta": {"type": "string"},
                "modelo": {"type": "string", "default": "nvidia/nemotron-3.5-lightning-30b-a3b"},
            },
            "required": ["consulta"],
        },
    },
]


def manejar_mensaje_mcp_nvidia_nim(
    mensaje: dict,
    *,
    ruta_secreto: Path | None = None,
    http_transport: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
) -> dict | None:
    """Procesa un mensaje JSON-RPC 2.0 MCP para `or27-nvidia-nim`."""
    metodo = str(mensaje.get("method") or "")
    msg_id = mensaje.get("id")
    params = mensaje.get("params") if isinstance(mensaje.get("params"), dict) else {}

    if metodo.startswith("notifications/"):
        return None
    if metodo == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": str(params.get("protocolVersion") or "2024-11-05"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "or27-nvidia-nim", "version": "5.8.0"},
            },
        }
    if metodo == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if metodo == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": _MCP_TOOLS_NVIDIA_NIM}}
    if metodo == "tools/call":
        nombre_tool = str(params.get("name") or "")
        args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        try:
            if nombre_tool == "nvidia_cuopt_vrp_solver":
                res = resolver_ruteo_vrp_nim(
                    list(args.get("matriz_costos") or []),
                    demandas=list(args["demandas"]) if isinstance(args.get("demandas"), list) else None,
                    capacidad_vehiculo=float(args["capacidad_vehiculo"]) if args.get("capacidad_vehiculo") is not None else None,
                    ruta_secreto=ruta_secreto,
                    http_transport=http_transport,
                )
            elif nombre_tool == "nvidia_nim_specialized_gpu":
                res = ejecutar_nim_especializado(
                    str(args.get("consulta") or ""),
                    modelo=str(args.get("modelo") or MODELOS_NIM_SALUDABLES_ORDEN[0]),
                    ruta_secreto=ruta_secreto,
                    http_transport=http_transport,
                )
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {"code": -32601, "message": f"Herramienta MCP desconocida: {nombre_tool!r}"},
                }
            blindado = perfiles_mcp.blindar_respuesta_conector_externo(
                json.dumps(res, ensure_ascii=False),
                conector="nvidia_nim_gpu",
            )
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": blindado["sobre_seguro"]}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error NVIDIA NIM MCP: {_sanitizar_error_nvidia_nim(str(exc))}"}],
                    "isError": True,
                },
            }
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Método JSON-RPC no soportado: {metodo!r}"},
    }


def _servir_mcp_stdio() -> int:
    for linea in sys.stdin:
        cruda = linea.strip()
        if not cruda:
            continue
        try:
            msg = json.loads(cruda)
        except ValueError:
            continue
        resp = manejar_mensaje_mcp_nvidia_nim(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    if "--mcp-stdio" in sys.argv:
        raise SystemExit(_servir_mcp_stdio())
    print(json.dumps(estado_nvidia_nim(), indent=2, ensure_ascii=False))
