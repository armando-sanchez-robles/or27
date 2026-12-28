"""Límites multi-tenant (RPM/TPM/concurrencia), Exponential Backoff con Full Jitter (Retry-After) y Circuit Breakers compartidos."""
from collections import deque
import math
import os
import random
import re
import threading
import time

CODIGOS_ERROR_TRANSITORIOS = frozenset({"cuota", "tiempo", "timeout", "red", "429", "502", "503", "504", "overloaded"})
PATRON_TRANSITORIO_RE = re.compile(
    r"(?i)\b(?:429|502|503|504|rate[\s_-]*limit|too many requests|resource[\s_-]*exhausted|overloaded|timed?\s*out|deadline exceeded)\b"
)


def es_error_transitorio_proveedor(codigo: str, mensaje: str = "", *, codigos_causa: tuple[str, ...] | list[str] = ()) -> bool:
    """Distingue fallos transitorios de infraestructura/cuota frente a errores deterministas de contrato o sintaxis (B4)."""
    cod = (codigo or "").strip().casefold()
    if cod in ("contrato", "formato", "presupuesto", "bloqueada"):
        return False
    if cod in CODIGOS_ERROR_TRANSITORIOS:
        return True
    if cod == "agotado" and codigos_causa:
        causas_norm = [str(c).strip().casefold() for c in codigos_causa if c]
        if causas_norm and any(c in CODIGOS_ERROR_TRANSITORIOS for c in causas_norm):
            return True
    return bool(PATRON_TRANSITORIO_RE.search(mensaje or ""))


def calcular_backoff_jitter(
    intento: int,
    *,
    base_s: float = 0.5,
    tope_s: float = 20.0,
    retry_after: str | float | int | None = None,
    rng=None,
) -> float:
    """Calcula espera Exponential Backoff + Full Jitter respetando cabecera estándar Retry-After si existe."""
    if retry_after not in (None, ""):
        try:
            explicito = float(str(retry_after).strip())
            if math.isfinite(explicito) and explicito > 0.0:
                return round(min(float(tope_s) * 3.0, max(0.05, explicito)), 4)
        except ValueError:
            pass
    generador = rng if rng is not None else random
    exponente = max(0, int(intento) - 1)
    techo = min(float(tope_s), max(0.05, float(base_s)) * (2 ** min(10, exponente)))
    return round(float(generador.uniform(0.0, techo)), 4)


class LimitadorCuotasTenant:
    """Sliding-window thread-safe por tenant_id / virtual_key para RPM, TPM y tareas concurrentes."""

    def __init__(self, *, ventana_s: float = 60.0, clock=time.monotonic):
        self._ventana_s = max(1.0, float(ventana_s))
        self._clock = clock
        self._lock = threading.Lock()
        self._peticiones: dict[str, deque[float]] = {}
        self._tokens: dict[str, deque[tuple[float, int]]] = {}
        self._activas: dict[str, int] = {}
        self._rechazos_429 = 0

    def _purgar(self, scope: str, ahora: float) -> None:
        corte = ahora - self._ventana_s
        q_req = self._peticiones.get(scope)
        if q_req:
            while q_req and q_req[0] <= corte:
                q_req.popleft()
        q_tok = self._tokens.get(scope)
        if q_tok:
            while q_tok and q_tok[0][0] <= corte:
                q_tok.popleft()

    def verificar_y_consumir(
        self,
        scope_key: str,
        *,
        rpm_limit: int = 120,
        tpm_limit: int = 500_000,
        tokens_estimados: int = 500,
        max_concurrentes: int | None = None,
    ) -> dict:
        scope = (scope_key or "tenant:personal").strip()
        rpm_max = max(1, int(rpm_limit))
        tpm_max = max(100, int(tpm_limit))
        tok_req = max(1, int(tokens_estimados))

        if (os.getenv("OR27_DISTRIBUTED_RATELIMIT") or "").strip().casefold() == "upstash":
            dist = self._verificar_upstash_distribuido(scope, rpm_max=rpm_max, tpm_max=tpm_max, tok_req=tok_req)
            if dist is not None:
                return dist

        ahora = float(self._clock())

        with self._lock:
            self._purgar(scope, ahora)
            q_req = self._peticiones.setdefault(scope, deque())
            q_tok = self._tokens.setdefault(scope, deque())
            usadas_req = len(q_req)
            usados_tok = sum(t for _, t in q_tok)
            activas = self._activas.get(scope, 0)

            motivo = ""
            retry_s = 0
            if max_concurrentes is not None and activas >= max(1, int(max_concurrentes)):
                motivo = f"Cuota de concurrencia alcanzada para {scope} ({activas}/{max_concurrentes} tareas activas)."
                retry_s = 5
            elif usadas_req >= rpm_max:
                mas_antigua = q_req[0] if q_req else ahora
                retry_s = max(1, int(math.ceil(self._ventana_s - max(0.0, ahora - mas_antigua))))
                motivo = f"Rate limit RPM excedido para {scope} ({usadas_req}/{rpm_max} req/min)."
            elif (usados_tok + tok_req) > tpm_max:
                mas_antiguo_t = q_tok[0][0] if q_tok else ahora
                retry_s = max(1, int(math.ceil(self._ventana_s - max(0.0, ahora - mas_antiguo_t))))
                motivo = f"Cuota TPM excedida para {scope} ({usados_tok + tok_req}/{tpm_max} tokens/min)."

            if motivo:
                self._rechazos_429 += 1
                rem_req = max(0, rpm_max - usadas_req)
                rem_tok = max(0, tpm_max - usados_tok)
                headers = {
                    "Retry-After": str(retry_s),
                    "X-RateLimit-Limit-Requests": str(rpm_max),
                    "X-RateLimit-Remaining-Requests": str(rem_req),
                    "X-RateLimit-Limit-Tokens": str(tpm_max),
                    "X-RateLimit-Remaining-Tokens": str(rem_tok),
                }
                return {
                    "permitido": False,
                    "scope": scope,
                    "retry_after_s": retry_s,
                    "motivo": motivo,
                    "headers": headers,
                }

            q_req.append(ahora)
            q_tok.append((ahora, tok_req))
            rem_req = max(0, rpm_max - len(q_req))
            rem_tok = max(0, tpm_max - (usados_tok + tok_req))
            headers = {
                "X-RateLimit-Limit-Requests": str(rpm_max),
                "X-RateLimit-Remaining-Requests": str(rem_req),
                "X-RateLimit-Limit-Tokens": str(tpm_max),
                "X-RateLimit-Remaining-Tokens": str(rem_tok),
            }
            return {
                "permitido": True,
                "scope": scope,
                "retry_after_s": 0,
                "motivo": "ok",
                "headers": headers,
            }

    def _verificar_upstash_distribuido(self, scope: str, *, rpm_max: int, tpm_max: int, tok_req: int) -> dict | None:
        """Ventana distribuida multi-réplica vía Upstash Redis HTTPS (degrada limpio a memoria local si no está disponible)."""
        try:
            from . import upstash_integracion

            if not upstash_integracion.upstash_disponible():
                return None
            minuto = int(time.time() // max(1, int(self._ventana_s)))
            ttl = str(max(2, int(self._ventana_s) + 5))
            scope_limpio = re.sub(r"[^A-Za-z0-9_:-]", "_", scope)[:64]
            k_req = f"or27:rl:req:{scope_limpio}:{minuto}"
            k_tok = f"or27:rl:tok:{scope_limpio}:{minuto}"
            usadas_req = int(upstash_integracion.ejecutar_comando_redis(["INCR", k_req]).get("result") or 0)
            if usadas_req == 1:
                upstash_integracion.ejecutar_comando_redis(["EXPIRE", k_req, ttl])
            usados_tok = int(upstash_integracion.ejecutar_comando_redis(["INCRBY", k_tok, str(tok_req)]).get("result") or 0)
            if usados_tok <= tok_req:
                upstash_integracion.ejecutar_comando_redis(["EXPIRE", k_tok, ttl])
            retry_s = max(1, int(self._ventana_s - (time.time() % self._ventana_s)))
            rem_req = max(0, rpm_max - usadas_req)
            rem_tok = max(0, tpm_max - usados_tok)
            headers = {
                "X-RateLimit-Limit-Requests": str(rpm_max),
                "X-RateLimit-Remaining-Requests": str(rem_req),
                "X-RateLimit-Limit-Tokens": str(tpm_max),
                "X-RateLimit-Remaining-Tokens": str(rem_tok),
            }
            if usadas_req > rpm_max or usados_tok > tpm_max:
                with self._lock:
                    self._rechazos_429 += 1
                headers["Retry-After"] = str(retry_s)
                motivo = (
                    f"Rate limit distribuido RPM excedido para {scope} ({usadas_req}/{rpm_max} req/min)."
                    if usadas_req > rpm_max
                    else f"Cuota distribuida TPM excedida para {scope} ({usados_tok}/{tpm_max} tokens/min)."
                )
                return {"permitido": False, "scope": scope, "retry_after_s": retry_s, "motivo": motivo, "headers": headers}
            return {"permitido": True, "scope": scope, "retry_after_s": 0, "motivo": "ok_upstash", "headers": headers}
        except Exception:
            return None

    def adquirir_concurrencia(self, scope_key: str) -> int:
        scope = (scope_key or "tenant:personal").strip()
        with self._lock:
            nuevo = self._activas.get(scope, 0) + 1
            self._activas[scope] = nuevo
            return nuevo

    def liberar_concurrencia(self, scope_key: str) -> int:
        scope = (scope_key or "tenant:personal").strip()
        with self._lock:
            nuevo = max(0, self._activas.get(scope, 0) - 1)
            if nuevo == 0:
                self._activas.pop(scope, None)
            else:
                self._activas[scope] = nuevo
            return nuevo

    def reiniciar(self) -> None:
        with self._lock:
            self._peticiones.clear()
            self._tokens.clear()
            self._activas.clear()
            self._rechazos_429 = 0

    def resumen(self) -> dict:
        with self._lock:
            return {
                "scopes_activos": len(self._peticiones),
                "tareas_concurrentes_por_scope": dict(self._activas),
                "rechazos_429_acumulados": self._rechazos_429,
                "ventana_s": self._ventana_s,
            }


class GestorCircuitBreakers:
    """Máquina de estados compartida CLOSED -> OPEN -> HALF_OPEN -> CLOSED por proveedor/modelo."""

    def __init__(
        self,
        *,
        failure_threshold: int = 3,
        window_s: float = 60.0,
        cooldown_s: float = 30.0,
        probe_timeout_s: float = 120.0,
        clock=time.monotonic,
    ):
        self.failure_threshold = max(1, int(failure_threshold))
        self.window_s = max(1.0, float(window_s))
        self.cooldown_s = max(1.0, float(cooldown_s))
        self.probe_timeout_s = max(1.0, float(probe_timeout_s))
        self._clock = clock
        self._lock = threading.Lock()
        self._circuitos: dict[str, dict] = {}

    def _entrada(self, clave: str) -> dict:
        item = self._circuitos.get(clave)
        if item is None:
            item = {
                "state": "CLOSED",
                "failures": deque(),
                "opened_at": 0.0,
                "probe_in_flight": False,
                "probe_started_at": 0.0,
                "total_opens": 0,
            }
            self._circuitos[clave] = item
        return item

    def permite_ejecucion(self, clave: str) -> tuple[bool, str]:
        """Evalúa si el circuito permite tráfico; en HALF_OPEN autoriza exactamente 1 llamada sonda concurrente con TTL anti-bloqueo."""
        ahora = float(self._clock())
        with self._lock:
            c = self._entrada(clave)
            st = c["state"]
            if st == "CLOSED":
                return True, "CLOSED"
            if st == "OPEN":
                if (ahora - c["opened_at"]) >= self.cooldown_s:
                    c["state"] = "HALF_OPEN"
                    c["probe_in_flight"] = True
                    c["probe_started_at"] = ahora
                    return True, "HALF_OPEN"
                return False, "OPEN"
            # st == HALF_OPEN
            if c["probe_in_flight"] and (ahora - float(c.get("probe_started_at") or 0.0)) >= self.probe_timeout_s:
                c["probe_in_flight"] = False
            if not c["probe_in_flight"]:
                c["probe_in_flight"] = True
                c["probe_started_at"] = ahora
                return True, "HALF_OPEN"
            return False, "HALF_OPEN_BUSY"

    def liberar_sonda(self, clave: str) -> None:
        """Garantiza liberación del candado `probe_in_flight` ante cancelación o error no transitorio en `finally` (U-2.6)."""
        with self._lock:
            c = self._circuitos.get(clave)
            if c is not None and c["probe_in_flight"]:
                c["probe_in_flight"] = False
                c["probe_started_at"] = 0.0

    def estado_actual(self, clave: str) -> str:
        ahora = float(self._clock())
        with self._lock:
            c = self._circuitos.get(clave)
            if not c:
                return "CLOSED"
            if c["state"] == "OPEN" and (ahora - c["opened_at"]) >= self.cooldown_s:
                return "HALF_OPEN_READY"
            return c["state"]

    def registrar_exito(self, clave: str) -> str:
        with self._lock:
            c = self._entrada(clave)
            c["failures"].clear()
            c["state"] = "CLOSED"
            c["probe_in_flight"] = False
            c["probe_started_at"] = 0.0
            return "CLOSED"

    def registrar_fallo(self, clave: str, *, es_transitorio: bool = True) -> str:
        ahora = float(self._clock())
        with self._lock:
            c = self._entrada(clave)
            c["probe_in_flight"] = False
            c["probe_started_at"] = 0.0
            if not es_transitorio:
                if c["state"] == "OPEN" and (ahora - c["opened_at"]) >= self.cooldown_s:
                    return "HALF_OPEN_READY"
                return c["state"]
            if c["state"] == "HALF_OPEN":
                c["state"] = "OPEN"
                c["opened_at"] = ahora
                c["total_opens"] += 1
                return "OPEN"

            corte = ahora - self.window_s
            q = c["failures"]
            while q and q[0] <= corte:
                q.popleft()
            q.append(ahora)
            if len(q) >= self.failure_threshold:
                c["state"] = "OPEN"
                c["opened_at"] = ahora
                c["total_opens"] += 1
            return c["state"]

    def reiniciar(self) -> None:
        with self._lock:
            self._circuitos.clear()

    def estado_todos(self) -> dict:
        ahora = float(self._clock())
        with self._lock:
            detalle = {}
            abiertos = 0
            for k, c in sorted(self._circuitos.items()):
                st = c["state"]
                restante = max(0.0, round(self.cooldown_s - (ahora - c["opened_at"]), 2)) if st == "OPEN" else 0.0
                if st == "OPEN" and restante > 0.0:
                    abiertos += 1
                detalle[k] = {
                    "state": st,
                    "recent_failures": len(c["failures"]),
                    "cooldown_remaining_s": restante,
                    "total_opens": c["total_opens"],
                }
            return {
                "circuitos_registrados": len(detalle),
                "circuitos_abiertos": abiertos,
                "failure_threshold": self.failure_threshold,
                "cooldown_s": self.cooldown_s,
                "detalle": detalle,
            }


LIMITADOR_CUOTAS = LimitadorCuotasTenant()
CIRCUITOS = GestorCircuitBreakers()
