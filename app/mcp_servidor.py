"""Servidor MCP Oficial de OR27 (`or27-mcp` · `ADR-033`) para que otras IAs consuman OR27 bajo Zero-Trust.

Transportes soportados:
1. `stdio` local (JSON-RPC 2.0 NDJSON y framing `Content-Length:` auto-detectado):
   `python -X utf8 -B -m app.mcp_servidor --stdio`
   Compatible con Antigravity, Claude Desktop, Claude Code, OpenAI Codex, Kimi Code, Qwen Code,
   Z.ai OpenCode, xAI Grok, Mistral Vibe, Cursor y VS Code.
2. Streamable HTTP JSON-RPC (`POST /api/mcp` en `app/server.py`):
   Autenticable con **Virtual API Keys (`or27_vk_*`)** vía `Authorization: Bearer or27_vk_...` o `X-OR27-Virtual-Key`,
   aplicando cuotas multi-tenant RPM/TPM, tope diario USD, listas blancas `allowed_models` y bitácora forense.

Invariantes de seguridad:
- **Escudo Anti-Recursión (`OR27_SUBAGENTE_INTERNO=1`):** ningún CLI subordinado invocado internamente por OR27 puede
  volver a llamar a `or27-mcp` (evita bucles infinitos de orquestadores).
- **HITL Inviolable:** las compuertas humanas `esperando_aprobacion` (Perfil `P2`) jamás se auto-aprueban por MCP;
  requieren confirmación humana explícita en la interfaz web de OR27.
- **Integridad SHA-256 y Cero Secretos:** toda lectura de entregables valida el hash SHA-256 revisado por `G2` y
  redacta cualquier patrón de credencial o `or27_vk_*` antes de responder al agente externo.
"""
from __future__ import annotations

import asyncio
from collections import OrderedDict
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
from typing import Any, Callable
import urllib.error
import urllib.parse
import urllib.request

_RAIZ_OR27 = str(Path(__file__).resolve().parent.parent)
if _RAIZ_OR27 not in sys.path:
    sys.path.insert(0, _RAIZ_OR27)

import app as _or27_pkg

NOMBRE_SERVIDOR_MCP = "or27-orchestrator"
VERSION_SERVIDOR_MCP = _or27_pkg.__version__
PROTOCOLO_MCP_DEFECTO = "2024-11-05"
URL_API_OR27_DEFECTO = "http://127.0.0.1:8765"
MAX_BYTES_ARTEFACTO_TEXTO = 512 * 1024
MAX_BYTES_ARTEFACTO_BASE64 = 2 * 1024 * 1024

_ESTADOS_TERMINALES = frozenset({"completada", "rechazada", "incierta", "error", "interrumpida", "bloqueada"})
_ESTADOS_PAUSA_O_FIN = _ESTADOS_TERMINALES | {"esperando_aprobacion"}
_REDACCION_VK_RE = re.compile(r"\bor27_vk_[A-Za-z0-9_-]{12,140}\b")
_DBS_INICIALIZADAS: set[str] = set()


class ErrorServidorMCPOR27(RuntimeError):
    pass


class ErrorRecursionOR27(PermissionError):
    pass


def _sanitizar_salida_mcp(texto: str) -> str:
    limpio = _REDACCION_VK_RE.sub("[REDACTED_OR27_VIRTUAL_KEY]", str(texto or ""))
    try:
        from app import seguridad_llm

        rep = seguridad_llm.redactar_pii_y_secretos_l1(limpio, redactar_emails=False)
        if rep.get("total_redacciones", 0) > 0:
            return str(rep.get("texto") or limpio)
    except Exception:
        pass
    return limpio


def verificar_no_recursion() -> None:
    if (os.getenv("OR27_SUBAGENTE_INTERNO") or "").strip() == "1" or (os.getenv("OR27_ANTI_RECURSION_TOKEN") or "").strip():
        raise ErrorRecursionOR27(
            "Bloqueo anti-recursión Zero-Trust de OR27: un subagente interno invocado por OR27 "
            "no tiene permitido re-invocar or27-mcp."
        )


def _cargar_guia_maestra_local() -> dict:
    """Extrae las 16 categorías y 128 tipos de tareas de `app/guia_datos.js` sin requerir Node.js."""
    ruta = Path(__file__).resolve().parent / "guia_datos.js"
    if not ruta.is_file():
        return {"version": _or27_pkg.VERSION_DISPLAY, "categorias": []}
    contenido = ruta.read_text(encoding="utf-8")
    categorias: list[dict] = []
    patron_cat = re.compile(
        r'id:\s*"(?P<id>cat-\d{2}-[^"]+)",\s*'
        r'numero:\s*"(?P<num>\d{2})",\s*'
        r'icono:\s*"[^"]+",\s*'
        r'titulo:\s*"(?P<tit>[^"]+)",\s*'
        r'resumen:\s*"(?P<res>[^"]+)",\s*'
        r'carrilIdeal:\s*"(?P<carril>[^"]+)",\s*'
        r'perfilIdeal:\s*"(?P<perfil>[^"]+)"',
        re.S,
    )
    bloques = contenido.split('id: "cat-')
    for idx, trozo in enumerate(bloques[1:], start=1):
        sub = 'id: "cat-' + trozo
        m_cat = patron_cat.search(sub)
        if not m_cat:
            continue
        patron_tarea = re.compile(
            r'codigo:\s*"(?P<cod>T-\d{2}\.\d)",\s*'
            r'titulo:\s*"(?P<tit>[^"]+)",\s*'
            r'subtipo:\s*"(?P<subt>[^"]+)",\s*'
            r'descripcion:\s*"(?P<desc>[^"]+)",\s*'
            r'flujo:\s*\[(?P<flujo>[^\]]+)\],\s*'
            r'modo:\s*"(?P<modo>[^"]+)",\s*'
            r'carril:\s*"(?P<carril>[^"]+)",\s*'
            r'perfil_mcp:\s*"(?P<perfil>[^"]+)",\s*'
            r'auditoria_profunda:\s*(?P<g2p>true|false).*?'
            r'entregables:\s*"(?P<ent>[^"]+)",\s*'
            r'prompt:\s*"(?P<prompt>[^"]+)"',
            re.S,
        )
        tareas_cat = []
        for mt in patron_tarea.finditer(sub):
            pasos = [p.strip().strip('"') for p in mt.group("flujo").split(",") if p.strip()]
            tareas_cat.append(
                {
                    "codigo": mt.group("cod"),
                    "titulo": mt.group("tit"),
                    "subtipo": mt.group("subt"),
                    "descripcion": mt.group("desc"),
                    "flujo": pasos,
                    "modo": mt.group("modo"),
                    "carril": mt.group("carril"),
                    "perfil_mcp": mt.group("perfil"),
                    "auditoria_profunda": mt.group("g2p") == "true",
                    "entregables": mt.group("ent"),
                    "prompt_ejemplo": mt.group("prompt"),
                }
            )
        categorias.append(
            {
                "id": m_cat.group("id"),
                "numero": m_cat.group("num"),
                "titulo": m_cat.group("tit"),
                "resumen": m_cat.group("res"),
                "carril_ideal": m_cat.group("carril"),
                "perfil_ideal": m_cat.group("perfil"),
                "tareas": tareas_cat,
            }
        )
    return {"version": _or27_pkg.VERSION_DISPLAY, "total_categorias": len(categorias), "categorias": categorias}


def _validar_url_api_local_o_autorizada(base_url: str) -> str:
    limpia = (base_url or URL_API_OR27_DEFECTO).strip().rstrip("/")
    partes = urllib.parse.urlsplit(limpia)
    if partes.scheme not in ("http", "https") or not partes.hostname:
        raise ValueError("OR27_MCP_API_URL inválida.")
    host = partes.hostname.casefold()
    permitidos_extra = {
        h.strip().casefold()
        for h in (os.getenv("OR27_MCP_ALLOWED_HOSTS") or "").split(",")
        if h.strip()
    }
    if host not in ({"127.0.0.1", "localhost"} | permitidos_extra):
        raise PermissionError(
            f"Host {host!r} no autorizado para puente HTTP de or27-mcp. "
            "Usa 127.0.0.1/localhost o declara OR27_MCP_ALLOWED_HOSTS explícitamente."
        )
    return limpia


def _asegurar_backend_directo() -> None:
    from app import cola, estado as db, eventos, finops, gobierno_claves, memoria

    clave = str(db.DB)
    if clave in _DBS_INICIALIZADAS and Path(db.DB).is_file():
        return
    # I16-2.2: abrir el almacén desde una llamada MCP no reconcilia: las tareas en curso son del servidor, no del cliente
    db.iniciar(reconciliar=False)
    memoria.iniciar()
    cola.asegurar_tabla_sqlite()
    eventos.asegurar_tabla_sqlite()
    finops.asegurar_tabla_finops()
    gobierno_claves.asegurar_tablas_gobierno()
    _DBS_INICIALIZADAS.add(clave)


def _despachador_en_marcha(app_fastapi) -> bool:
    desp = getattr(getattr(app_fastapi, "state", None), "despachador", None)
    if desp is None:
        return False
    stop_ev = getattr(desp, "_stop", None)
    hilos = getattr(desp, "_threads", None) or []
    return bool(hilos) and not (stop_ev is not None and stop_ev.is_set())


class PuenteControlOR27:
    """Ejecuta operaciones de OR27 contra el servidor HTTP vivo (si responde) o directamente en proceso."""

    def __init__(
        self,
        *,
        modo_backend: str = "",
        base_url: str = "",
        virtual_key: str = "",
        contexto_vk_preautenticado: dict | None = None,
    ):
        self.modo_backend = (modo_backend or os.getenv("OR27_MCP_BACKEND") or "auto").strip().casefold()
        self.base_url = _validar_url_api_local_o_autorizada(base_url or os.getenv("OR27_MCP_API_URL") or URL_API_OR27_DEFECTO)
        self.virtual_key = (virtual_key or os.getenv("OR27_VIRTUAL_API_KEY") or "").strip()
        self.vk_ctx = contexto_vk_preautenticado
        self._csrf_cache = ""

    def _http_disponible(self) -> bool:
        if self.modo_backend == "direct":
            return False
        try:
            req = urllib.request.Request(f"{self.base_url}/api/sesion", method="GET")
            with urllib.request.urlopen(req, timeout=1.2) as resp:
                if int(getattr(resp, "status", 200)) == 200:
                    datos = json.loads(resp.read().decode("utf-8", errors="replace"))
                    self._csrf_cache = str(datos.get("csrf_token") or "")
                    return True
        except Exception:
            if self.modo_backend == "http":
                raise ErrorServidorMCPOR27(
                    f"El servidor HTTP de OR27 no responde en {self.base_url}. "
                    "Inícialo con `iniciar_or27_cloud.ps1` (aplica la base vigente de esta instalación) o usa OR27_MCP_BACKEND=auto."
                )
        return False

    def _llamar_http(self, metodo: str, ruta: str, payload: dict | None = None, *, raw_bytes: bool = False, timeout: float = 30.0) -> Any:
        url = f"{self.base_url}{ruta}"
        cuerpo = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(url, data=cuerpo, method=metodo)
        req.add_header("User-Agent", f"OR27-MCP-Bridge/{VERSION_SERVIDOR_MCP}")
        if cuerpo is not None:
            req.add_header("Content-Type", "application/json; charset=utf-8")
        if self.virtual_key:
            req.add_header("Authorization", f"Bearer {self.virtual_key}")
        elif self._csrf_cache and metodo in ("POST", "PUT", "DELETE", "PATCH"):
            req.add_header("X-OR27-Token", self._csrf_cache)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                if raw_bytes:
                    return raw
                return json.loads(raw.decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            detalle = exc.read()[:2000].decode("utf-8", errors="replace")
            try:
                detalle = str(json.loads(detalle).get("detail") or detalle)
            except Exception:
                pass
            raise ErrorServidorMCPOR27(f"HTTP {exc.code} en {ruta}: {_sanitizar_salida_mcp(detalle)}") from exc
        except urllib.error.URLError as exc:
            raise ErrorServidorMCPOR27(f"Error de red hacia OR27 ({ruta}): {exc.reason}") from exc

    def _resolver_vk_directa(self, preferencia_modelo: str = "", recurso: str = "mcp://direct") -> dict | None:
        from app import gobierno_claves

        if self.vk_ctx is not None:
            if preferencia_modelo and self.vk_ctx.get("allowed_models"):
                if not gobierno_claves.modelo_permitido_por_lista(preferencia_modelo, self.vk_ctx["allowed_models"]):
                    raise PermissionError(f"La Virtual API Key no autoriza el modelo {preferencia_modelo!r}.")
            return self.vk_ctx
        if not self.virtual_key:
            if (os.getenv("OR27_MCP_REQUIRE_VIRTUAL_KEY") or "").strip() == "1":
                raise PermissionError("OR27_MCP_REQUIRE_VIRTUAL_KEY=1 exige configurar una Virtual API Key (or27_vk_*).")
            return None

        _asegurar_backend_directo()
        return gobierno_claves.autenticar_clave_virtual(
            self.virtual_key,
            modelo_solicitado=preferencia_modelo,
            recurso=recurso,
            origen="mcp-stdio",
        )

    @staticmethod
    def _exigir_tenant_tarea(tarea_obj: dict, vk: dict | None) -> None:
        if vk is None or vk.get("rol") == "admin":
            return
        tenant_t = str((tarea_obj.get("flujo") or {}).get("tenant_id") or "")
        if tenant_t != str(vk.get("tenant_id") or ""):
            raise PermissionError("Acceso multi-tenant denegado a tarea de otro tenant (IDOR bloqueado).")

    def capacidades_y_salud(self) -> dict:
        if self._http_disponible():
            cap = self._llamar_http("GET", "/api/capacidades")
            sal = self._llamar_http("GET", "/api/salud")
            fin = self._llamar_http("GET", "/api/finops/resumen?limite_tareas=5")
        else:
            _asegurar_backend_directo()
            self._resolver_vk_directa(recurso="mcp://capabilities")
            from app import finops, server

            cap = server.capacidades()
            sal = server.salud()
            fin = finops.resumen_tablero_finops(limite_tareas=5)
        cap_limpio = {k: v for k, v in cap.items() if k != "csrf_token"}
        return {
            "servidor_mcp": {"nombre": NOMBRE_SERVIDOR_MCP, "version": VERSION_SERVIDOR_MCP},
            "cloud_y_familias": cap_limpio.get("cloud", {}),
            "motores": {
                "ejecutar": cap_limpio.get("ejecutar"),
                "imagen": cap_limpio.get("imagen"),
                "audio": cap_limpio.get("audio"),
            },
            "proveedores_integrados": {
                k: {
                    "disponible": bool((cap_limpio.get(k) or {}).get("disponible", (cap_limpio.get(k) or {}).get("configurado", False))),
                }
                for k in (
                    "kaggle",
                    "modal",
                    "neon",
                    "upstash",
                    "deepgram",
                    "wolfram",
                    "groq",
                    "cerebras",
                    "tavily",
                    "cohere",
                    "fred",
                    "tiingo",
                    "nvidia_nim",
                    "e2b",
                )
            },
            "salud_slos": sal.get("slos") or sal,
            "finops_hoy": (fin.get("kpis") or fin.get("totales") or {}),
        }

    def buscar_catalogo_tareas(
        self,
        *,
        consulta: str = "",
        modo: str = "",
        carril: str = "",
        perfil_mcp: str = "",
        limite: int = 12,
    ) -> dict:
        guia = _cargar_guia_maestra_local()
        q = (consulta or "").strip().casefold()
        modo_f = (modo or "").strip().casefold()
        carril_f = (carril or "").strip().casefold()
        perfil_f = (perfil_mcp or "").strip().upper()
        max_items = max(1, min(64, int(limite or 12)))

        resultados = []
        for cat in guia.get("categorias", []):
            texto_cat = f"{cat['numero']} {cat['titulo']} {cat['resumen']}".casefold()
            for t in cat.get("tareas", []):
                if modo_f and t["modo"].casefold() != modo_f:
                    continue
                if carril_f and t["carril"].casefold() != carril_f:
                    continue
                if perfil_f and t["perfil_mcp"].upper() != perfil_f:
                    continue
                if q:
                    bolsa = f"{texto_cat} {t['codigo']} {t['titulo']} {t['subtipo']} {t['descripcion']} {t['entregables']}".casefold()
                    if not all(tok in bolsa for tok in q.split()):
                        continue
                resultados.append({"categoria": f"{cat['numero']} · {cat['titulo']}", **t})
                if len(resultados) >= max_items:
                    break
            if len(resultados) >= max_items:
                break

        return {
            "version_guia": guia.get("version"),
            "total_categorias_disponibles": guia.get("total_categorias", 16),
            "coincidencias_devueltas": len(resultados),
            "plantillas": resultados,
        }

    def _resumir_detalle_tarea(self, t: dict) -> dict:
        flujo = t.get("flujo") or {}
        entregas = flujo.get("entregas") or {}
        return {
            "task_id": t.get("id"),
            "status": t.get("status"),
            "stage": t.get("stage"),
            "veredicto": t.get("veredicto") or flujo.get("veredicto") or "",
            "turno_actual": flujo.get("turno", 1),
            "modo": flujo.get("modo", "texto"),
            "carril_preferido": flujo.get("carril_preferido", "auto"),
            "perfil_mcp": flujo.get("perfil_mcp", "P0"),
            "gates_pendientes_hitl": flujo.get("gates_pendientes") or {},
            "nota_hitl": (
                "Tarea en pausa HITL (esperando_aprobacion): el operador humano debe autorizarla en la UI web de OR27."
                if t.get("status") == "esperando_aprobacion"
                else ""
            ),
            "error": t.get("error") or "",
            "output": (t.get("output") or "")[:12000],
            "review": (t.get("review") or "")[:12000],
            "plan": [
                {
                    "titulo": p.get("titulo"),
                    "tipo": p.get("tipo"),
                    "estado": p.get("estado"),
                    "modelo": p.get("modelo", ""),
                    "rutas": p.get("rutas", []),
                }
                for p in (t.get("plan") or [])[:30]
            ],
            "archivos_entregados": [
                {"ruta": ruta, "sha256": (meta or {}).get("sha256", ""), "modelo": (meta or {}).get("modelo", "")}
                for ruta, meta in sorted(entregas.items())
            ],
            "previsualizable_cloud_run": bool(t.get("previsualizable")),
            "finops": t.get("finops") or {},
        }

    def crear_tarea(
        self,
        *,
        mensaje: str,
        modo: str = "auto",
        carril: str = "auto",
        perfil_mcp: str = "P0",
        preferencia: str = "",
        auditoria_profunda: bool = False,
        modo_finops: str = "",
        archivos: list[dict] | None = None,
        wait_seconds: int = 0,
    ) -> dict:
        espera = max(0, min(300, int(wait_seconds or 0)))
        payload = {
            "mensaje": mensaje,
            "modo": modo or "auto",
            "carril": carril or "auto",
            "perfil_mcp": (perfil_mcp or "P0").upper(),
            "preferencia": preferencia or "",
            "auditoria_profunda": bool(auditoria_profunda),
            "modo_finops": modo_finops or "",
            "archivos": [{"ruta": str(a["ruta"]), "contenido": str(a["contenido"])} for a in (archivos or [])],
        }

        if self._http_disponible():
            creada = self._llamar_http("POST", "/api/tareas", payload)
            tid = str(creada["id"])
            if espera > 0:
                return self.obtener_estado_tarea(tid, wait_seconds=espera)
            return self.obtener_estado_tarea(tid, wait_seconds=0)

        _asegurar_backend_directo()
        vk = self._resolver_vk_directa(preferencia_modelo=payload["preferencia"], recurso="mcp://tasks/create")
        from app import cola, compuertas, estado as db, motor, perfiles_mcp, seguridad_llm, server

        server._aplicar_cuota_rpm_tpm(vk, payload["mensaje"])
        msg_limpio, legado = server.desempaquetar(payload["mensaje"])
        msg_limpio = server.validar_solicitud(msg_limpio, payload["preferencia"])
        items_arch = [server.ArchivoProyecto(**x) for x in payload["archivos"]]
        if items_arch and legado:
            raise ValueError("Envía los archivos del proyecto una sola vez.")
        archivos_validados = server.archivos_proyecto(items_arch or legado)
        modo_ef = server.detectar(msg_limpio) if payload["modo"] == "auto" else payload["modo"]
        if modo_ef == "audio":
            raise ValueError("El modo audio requiere adjuntar pista binaria en la UI/API multipart.")
        if archivos_validados and modo_ef != "texto":
            raise ValueError("Los proyectos con archivos de texto usan modo='texto' o 'auto'.")
        if payload["perfil_mcp"] not in perfiles_mcp.PERFILES_MCP_VALIDOS:
            raise ValueError("perfil_mcp inválido (usa P0, P1, P2 o P3).")
        if payload["perfil_mcp"] == "P1" and compuertas.evaluar_g0(msg_limpio)["contiene_sensibles"]:
            raise PermissionError("El perfil P1 se bloquea automáticamente cuando G0 detecta PII o datos sensibles.")
        if payload["carril"] in ("modal_gpu", "kaggle_gpu", "kaggle_tpu", "e2b_sandbox") and (
            compuertas.evaluar_g0(msg_limpio)["contiene_sensibles"]
            or seguridad_llm.redactar_pii_y_secretos_l1(msg_limpio)["total_redacciones"] > 0
        ):
            raise PermissionError("Los carriles externos Modal/Kaggle/E2B se bloquean automáticamente ante PII.")

        tid = db.crear(
            msg_limpio,
            modo=modo_ef,
            preferencia=payload["preferencia"] if modo_ef != "imagen" else "",
            archivos=archivos_validados,
        )
        if payload["carril"] != "auto":
            t_c = db.obtener(tid)
            t_c["flujo"]["carril_preferido"] = payload["carril"]
            db.actualizar(t_c)
        server._vincular_clave_virtual_a_tarea(
            tid,
            vk,
            modo_finops=payload["modo_finops"],
            perfil_mcp=payload["perfil_mcp"],
            auditoria_profunda=payload["auditoria_profunda"],
        )
        if _despachador_en_marcha(server.app):
            server.encolar(tid)
            return self.obtener_estado_tarea(tid, wait_seconds=espera)
        if espera > 0:
            motor.ejecutar(tid)
        else:
            t_act = db.obtener(tid)
            cola.encolar_trabajo(tid, turno=db.turno_actual(t_act), idempotency_key=f"{tid}:t1:g0", exclusivo=True)
        return self.obtener_estado_tarea(tid, wait_seconds=0)

    def obtener_estado_tarea(self, task_id: str, *, wait_seconds: int = 0) -> dict:
        espera = max(0, min(120, int(wait_seconds or 0)))
        deadline = time.monotonic() + espera
        usar_http = self._http_disponible()
        vk = None
        if not usar_http:
            _asegurar_backend_directo()
            vk = self._resolver_vk_directa(recurso=f"mcp://tasks/{task_id}")
        from app import server

        while True:
            t = self._llamar_http("GET", f"/api/tareas/{urllib.parse.quote(task_id)}") if usar_http else server.detalle(task_id)
            if not usar_http:
                self._exigir_tenant_tarea(t, vk)
            if t.get("status") in _ESTADOS_PAUSA_O_FIN or time.monotonic() >= deadline:
                return self._resumir_detalle_tarea(t)
            time.sleep(0.6)

    async def obtener_estado_tarea_async(self, task_id: str, *, wait_seconds: int = 0) -> dict:
        """Polling asíncrono no bloqueante de `wait_seconds` para Streamable HTTP (`/api/mcp` · U-7.8)."""
        espera = max(0, min(300, int(wait_seconds or 0)))
        deadline = time.monotonic() + espera
        while True:
            est = await asyncio.to_thread(self.obtener_estado_tarea, task_id, wait_seconds=0)
            if est.get("status") in _ESTADOS_PAUSA_O_FIN or time.monotonic() >= deadline:
                return est
            await asyncio.sleep(0.5)

    def continuar_tarea(
        self,
        *,
        task_id: str,
        mensaje: str,
        modo: str = "texto",
        carril: str = "auto",
        perfil_mcp: str = "P0",
        preferencia: str = "",
        wait_seconds: int = 0,
    ) -> dict:
        espera = max(0, min(300, int(wait_seconds or 0)))
        payload = {
            "mensaje": mensaje,
            "modo": modo or "texto",
            "carril": carril or "auto",
            "perfil_mcp": (perfil_mcp or "P0").upper(),
            "preferencia": preferencia or "",
        }
        if self._http_disponible():
            self._llamar_http("POST", f"/api/tareas/{urllib.parse.quote(task_id)}/mensajes", payload)
            return self.obtener_estado_tarea(task_id, wait_seconds=espera)

        _asegurar_backend_directo()
        vk = self._resolver_vk_directa(preferencia_modelo=payload["preferencia"], recurso=f"mcp://tasks/{task_id}/continue")
        from app import cola, compuertas, estado as db, motor, seguridad_llm, server

        server._aplicar_cuota_rpm_tpm(vk, payload["mensaje"])
        t = server.tarea(task_id)
        self._exigir_tenant_tarea(t, vk)
        if t["status"] in ("pendiente", "ejecutando", "esperando_aprobacion") or cola.tiene_trabajo_activo(task_id):
            raise ErrorServidorMCPOR27("La tarea aún tiene un turno en ejecución o una aprobación pendiente.")
        msg_limpio = server.validar_solicitud(payload["mensaje"], payload["preferencia"])
        g0_t = compuertas.evaluar_g0(msg_limpio)
        if payload["perfil_mcp"] == "P1" and g0_t["contiene_sensibles"]:
            raise PermissionError("Perfil P1 bloqueado ante PII.")
        if payload["carril"] in ("modal_gpu", "kaggle_gpu", "kaggle_tpu", "e2b_sandbox") and (
            g0_t["contiene_sensibles"] or seguridad_llm.redactar_pii_y_secretos_l1(msg_limpio)["total_redacciones"] > 0
        ):
            raise PermissionError("Carriles externos bloqueados ante PII.")
        if payload["perfil_mcp"] != "P0":
            t["flujo"]["perfil_mcp"] = payload["perfil_mcp"]
        elif t["flujo"].get("perfil_mcp") == "P1" and g0_t["contiene_sensibles"]:
            t["flujo"]["perfil_mcp"] = "P0"
        if payload["carril"] != "auto":
            t["flujo"]["carril_preferido"] = payload["carril"]
        db.nuevo_turno(t, msg_limpio)
        if _despachador_en_marcha(server.app):
            server.encolar(task_id)
            return self.obtener_estado_tarea(task_id, wait_seconds=espera)
        if espera > 0:
            motor.ejecutar(task_id)
        else:
            t_act = db.obtener(task_id)
            turno = db.turno_actual(t_act)
            gen = int(t_act.get("generation", 0) or 0)
            try:
                cola.encolar_trabajo(
                    task_id, turno=turno, idempotency_key=f"{task_id}:t{turno}:g{gen}", exclusivo=True
                )
            except cola.TrabajoYaActivo:
                raise ErrorServidorMCPOR27("La tarea ya tiene una ejecución en curso o en cola.") from None
        return self.obtener_estado_tarea(task_id, wait_seconds=0)

    def leer_artefacto(self, task_id: str, ruta: str, *, include_base64: bool = False) -> dict:
        if self._http_disponible():
            ruta_q = "/".join(urllib.parse.quote(seg) for seg in ruta.replace("\\", "/").lstrip("/").split("/"))
            raw = self._llamar_http("GET", f"/api/tareas/{urllib.parse.quote(task_id)}/archivo/{ruta_q}", raw_bytes=True)
        else:
            _asegurar_backend_directo()
            vk = self._resolver_vk_directa(recurso=f"mcp://tasks/{task_id}/artifact")
            from app import server

            self._exigir_tenant_tarea(server.tarea(task_id), vk)
            archivo = server.archivo_revisado(task_id, ruta)
            raw = archivo.read_bytes()

        sha = hashlib.sha256(raw).hexdigest()
        try:
            texto = raw.decode("utf-8")
            es_texto = "\0" not in texto
        except UnicodeDecodeError:
            texto = ""
            es_texto = False

        if es_texto:
            truncado = len(raw) > MAX_BYTES_ARTEFACTO_TEXTO
            return {
                "task_id": task_id,
                "ruta": ruta,
                "bytes": len(raw),
                "sha256": sha,
                "tipo": "texto_utf8",
                "truncado": truncado,
                "contenido": _sanitizar_salida_mcp(texto[:MAX_BYTES_ARTEFACTO_TEXTO]),
            }

        res_bin: dict[str, Any] = {
            "task_id": task_id,
            "ruta": ruta,
            "bytes": len(raw),
            "sha256": sha,
            "tipo": "binario_verificado",
        }
        if include_base64:
            if len(raw) > MAX_BYTES_ARTEFACTO_BASE64:
                res_bin["nota_base64"] = f"El binario supera {MAX_BYTES_ARTEFACTO_BASE64} B; descárgalo por /api/tareas/{task_id}/archivo/{ruta}."
            else:
                res_bin["contenido_base64"] = base64.b64encode(raw).decode("ascii")
        return res_bin

    def controlar_tarea(self, task_id: str, accion: str) -> dict:
        act = (accion or "").strip().casefold()
        if act not in ("cancel", "resume", "verify_audit_chain"):
            raise ValueError("accion debe ser 'cancel', 'resume' o 'verify_audit_chain'.")
        if self._http_disponible():
            if act == "cancel":
                return self._llamar_http("POST", f"/api/tareas/{urllib.parse.quote(task_id)}/cancelar", {})
            if act == "resume":
                return self._llamar_http("POST", f"/api/tareas/{urllib.parse.quote(task_id)}/reanudar", {})
            return self._llamar_http("GET", f"/api/tareas/{urllib.parse.quote(task_id)}/integridad-auditoria")

        _asegurar_backend_directo()
        vk = self._resolver_vk_directa(recurso=f"mcp://tasks/{task_id}/{act}")
        from app import cumplimiento, server

        self._exigir_tenant_tarea(server.tarea(task_id), vk)
        if act == "cancel":
            return server.cancelar(task_id)
        if act == "resume":
            return server.reanudar(task_id)
        return cumplimiento.verificar_integridad_event_log(task_id)

    def ejecutar_sandbox_directo(
        self,
        *,
        codigo: str,
        carril: str = "e2b_sandbox",
        lenguaje: str = "python",
        gpu: str = "T4",
        timeout_s: int = 120,
    ) -> dict:
        from app import compuertas, e2b_integracion, ejecucion, modal_integracion, seguridad_llm

        _asegurar_backend_directo()
        self._resolver_vk_directa(recurso="mcp://sandbox/execute")
        g0 = compuertas.evaluar_g0(codigo)
        tiene_pii = bool(g0["contiene_sensibles"] or seguridad_llm.redactar_pii_y_secretos_l1(codigo)["total_redacciones"] > 0)
        carril_sel = (carril or "e2b_sandbox").strip().casefold()

        if tiene_pii and carril_sel in ("e2b_sandbox", "modal_gpu", "kaggle_gpu", "kaggle_tpu"):
            raise PermissionError(
                "Ejecución bloqueada en carril externo: G0/DLP detectó PII o secretos en el código. "
                "Usa carril='cloud_run_job' o 'vertex_sandbox' para cargas sensibles."
            )

        if carril_sel == "e2b_sandbox":
            return e2b_integracion.ejecutar_sandbox_e2b(
                codigo,
                lenguaje=lenguaje,
                permitir_red=False,
                timeout_s=max(10, min(600, int(timeout_s))),
                task_id="mcp-e2b-direct",
                contiene_sensibles=tiene_pii,
            )
        if carril_sel == "modal_gpu":
            if lenguaje != "python":
                raise ValueError("El carril modal_gpu ejecuta scripts Python.")
            return modal_integracion.ejecutar_sandbox_modal(
                codigo,
                gpu=gpu or "T4",
                timeout_s=max(10, min(900, int(timeout_s))),
                task_id="mcp-modal-direct",
                contiene_sensibles=tiene_pii,
            )
        if lenguaje != "python":
            raise ValueError(f"El carril {carril_sel!r} directo soporta lenguaje='python'.")
        return ejecucion.ejecutar(
            codigo,
            task_id="mcp-sandbox-direct",
            runtime_spec={
                "runtime": "python",
                "carril": carril_sel,
                "contiene_sensibles": tiene_pii,
                "timeout_s": max(10, min(900, int(timeout_s))),
            },
        )

    def consultar_wolfram(self, expresion: str, valor_propuesto: str = "") -> dict:
        _asegurar_backend_directo()
        self._resolver_vk_directa(recurso="mcp://oracle/wolfram")
        from app import wolfram_integracion

        if (valor_propuesto or "").strip():
            return wolfram_integracion.verificar_afirmacion_matematica_g2(
                expresion,
                valor_propuesto,
                task_id="mcp-wolfram-g2",
            )
        return wolfram_integracion.consultar_oraculo_wolfram(expresion, task_id="mcp-wolfram-query")

    def optimizar_rutas_vrp(
        self,
        matriz_costos: list[list[float]],
        demandas: list[float] | None = None,
        capacidad_vehiculo: float | None = None,
    ) -> dict:
        _asegurar_backend_directo()
        self._resolver_vk_directa(recurso="mcp://oracle/vrp")
        from app import nvidia_nim_integracion

        return nvidia_nim_integracion.resolver_ruteo_vrp_nim(
            matriz_costos,
            demandas=demandas,
            capacidad_vehiculo=capacidad_vehiculo,
            task_id="mcp-nim-vrp",
        )

    def triaje_asic_o_prompt_guard(
        self,
        *,
        modo: str,
        texto: str,
        instruccion_sistema: str = "Responde con concisión y exactitud.",
        nivel: str = "27b",
        forzar_json: bool = False,
    ) -> dict:
        _asegurar_backend_directo()
        self._resolver_vk_directa(recurso="mcp://asic/triage")
        if modo == "prompt_guard":
            from app import groq_integracion

            return groq_integracion.clasificar_inyeccion_prompt_guard2(texto, task_id="mcp-prompt-guard")
        from app import cerebras_integracion

        return cerebras_integracion.ejecutar_subtarea_asic_dual(
            entrada_usuario=texto,
            instruccion_sistema=instruccion_sistema,
            nivel=nivel if nivel in ("120b", "27b", "ligero") else "27b",
            forzar_json=bool(forzar_json),
            task_id="mcp-asic-dual",
        )

    def finops_o_auditoria_sca(self, *, modo: str = "finops_summary", archivos_dependencias: list[dict] | None = None) -> dict:
        _asegurar_backend_directo()
        vk = self._resolver_vk_directa(recurso="mcp://governance/finops-sca")
        if modo == "osv_sca_audit":
            from app import osv_sca

            ares = [(str(x["ruta"]), str(x["contenido"])) for x in (archivos_dependencias or [])]
            if not ares:
                raise ValueError("Proporciona al menos un manifiesto en archivos_dependencias (ej. requirements.txt o package.json).")
            return osv_sca.auditar_dependencias_osv(ares)
        from app import finops

        tenant = vk["tenant_id"] if vk else ""
        return finops.resumen_tablero_finops(tenant_id=tenant, limite_tareas=15)

    def listar_tareas_recientes(self, limite: int = 20) -> list[dict]:
        lim = max(1, min(100, int(limite or 20)))
        if self._http_disponible():
            return self._llamar_http("GET", f"/api/tareas?limit={lim}")
        _asegurar_backend_directo()
        vk = self._resolver_vk_directa(recurso="mcp://tasks/list")
        from app import estado as db

        if vk is not None and vk.get("rol") != "admin":
            candidatas = db.listar_tareas(limit=min(500, lim * 10), offset=0)
            filtradas = []
            for item in candidatas:
                try:
                    t_full = db.obtener(item["id"])
                except KeyError:
                    continue
                if str((t_full.get("flujo") or {}).get("tenant_id") or "") == str(vk.get("tenant_id") or ""):
                    filtradas.append(item)
                    if len(filtradas) >= lim:
                        break
            return filtradas
        return db.listar_tareas(limit=lim, offset=0)


HERRAMIENTAS_MCP_OR27: list[dict[str, Any]] = [
    {
        "name": "or27_capabilities_and_health",
        "description": (
            f"Descubre las capacidades activas de {_or27_pkg.VERSION_DISPLAY} ({_or27_pkg.__version__}): las 10 familias de modelos frontera, los 8 carriles aislados "
            "(Cloud Run, Axion Arm64, Vertex, Modal GPU <3s, E2B Firecracker <150ms, Kaggle 2xT4/TPU v5e-8, Colab), los 17 conectores "
            "Zero-Trust, SLOs OpenTelemetry y resumen FinOps FOCUS 1.1."
        ),
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "or27_search_task_catalog",
        "description": (
            "Busca en la Guía Maestra de OR27 (16 categorías y 128 tipos de tareas verificadas T-01.1..T-16.8) para "
            "obtener el modo, carril aislado, perfil MCP (P0/P1/P2/P3) y prompt óptimo antes de lanzar una tarea."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Palabras clave (ej. 'Neon FastAPI', 'DCF SEC EDGAR', 'WebGL 3D', 'Excel', 'VRP', 'Video 2K')."},
                "modo": {"type": "string", "enum": ["", "texto", "ejecutar", "multimedia", "imagen", "audio"]},
                "carril": {
                    "type": "string",
                    "enum": ["", "auto", "cloud_run_job", "vertex_sandbox", "modal_gpu", "e2b_sandbox", "colab_mcp", "kaggle_gpu", "kaggle_tpu"],
                },
                "perfil_mcp": {"type": "string", "enum": ["", "P0", "P1", "P2", "P3"]},
                "limit": {"type": "integer", "default": 8, "minimum": 1, "maximum": 64},
            },
        },
    },
    {
        "name": "or27_create_task",
        "description": (
            "Delega una tarea completa a OR27 bajo verificación determinista G0 -> G1 -> Ejecución Aislada -> G2 "
            "(software multi-archivo con pruebas ciegas, Full-Stack con Preview Cloud Run, 3D Web, Excel .xlsx/PDF/Word/PPTX, "
            "Video 2K MiniMax-H3, Imagen Vertex AI o cálculo científico). Usa wait_seconds > 0 para esperar el resultado verificado."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mensaje": {"type": "string", "description": "Objetivo completo de la tarea (3 a 12,000 caracteres)."},
                "modo": {"type": "string", "enum": ["auto", "texto", "ejecutar", "multimedia", "imagen"], "default": "auto"},
                "carril": {
                    "type": "string",
                    "enum": ["auto", "cloud_run_job", "vertex_sandbox", "modal_gpu", "e2b_sandbox", "colab_mcp", "kaggle_gpu", "kaggle_tpu"],
                    "default": "auto",
                },
                "perfil_mcp": {
                    "type": "string",
                    "enum": ["P0", "P1", "P2", "P3"],
                    "default": "P0",
                    "description": "P0=0 MCPs (rápido/código), P1=Investigación verificada (SEC/FRED/Tiingo/Wolfram/NIM/Kaggle/Tavily/Ciencia), P2=Ejecutivo HITL, P3=GCP Read-Only.",
                },
                "preferencia": {"type": "string", "default": "", "description": "Opcional: cli:modelo preferido; vacío activa arbitraje de las 10 familias frontera."},
                "auditoria_profunda": {"type": "boolean", "default": False, "description": "Activa Compuerta G2+ (Cuádruple Revisión Claude + Codex + Qwen + Grok)."},
                "archivos": {
                    "type": "array",
                    "description": "Archivos de texto iniciales opcionales del proyecto [{ruta, contenido}].",
                    "items": {
                        "type": "object",
                        "properties": {"ruta": {"type": "string"}, "contenido": {"type": "string"}},
                        "required": ["ruta", "contenido"],
                    },
                },
                "wait_seconds": {"type": "integer", "default": 0, "minimum": 0, "maximum": 300},
            },
            "required": ["mensaje"],
        },
    },
    {
        "name": "or27_get_task_status",
        "description": "Consulta el estado, plan DAG, veredicto G2, revisión adversarial, salida de consola y lista de archivos SHA-256 de una tarea en OR27.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "ID de la tarea devuelto por or27_create_task."},
                "wait_seconds": {"type": "integer", "default": 0, "minimum": 0, "maximum": 120},
            },
            "required": ["task_id"],
        },
    },
    {
        "name": "or27_continue_task",
        "description": "Envía un nuevo turno iterativo sobre el mismo workspace de una tarea existente conservando snapshots inmutables y memoria semántica.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string"},
                "mensaje": {"type": "string", "description": "Instrucción de seguimiento, mejora o corrección para el siguiente turno."},
                "carril": {
                    "type": "string",
                    "enum": ["auto", "cloud_run_job", "vertex_sandbox", "modal_gpu", "e2b_sandbox", "colab_mcp", "kaggle_gpu", "kaggle_tpu"],
                    "default": "auto",
                },
                "perfil_mcp": {"type": "string", "enum": ["P0", "P1", "P2", "P3"], "default": "P0"},
                "wait_seconds": {"type": "integer", "default": 0, "minimum": 0, "maximum": 300},
            },
            "required": ["task_id", "mensaje"],
        },
    },
    {
        "name": "or27_read_artifact",
        "description": "Lee un archivo entregable verificado por G2 de una tarea de OR27 comprobando integridad criptográfica SHA-256 en disco.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string"},
                "ruta": {"type": "string", "description": "Ruta relativa listada en archivos_entregados."},
                "include_base64": {"type": "boolean", "default": False, "description": "Si es binario (.xlsx/.pdf/.png) y <= 2 MiB, incluye base64."},
            },
            "required": ["task_id", "ruta"],
        },
    },
    {
        "name": "or27_control_task",
        "description": "Controla el ciclo de vida o audita criptográficamente una tarea: 'cancel', 'resume' o 'verify_audit_chain' (cadena hash SHA-256 de event_log).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string"},
                "accion": {"type": "string", "enum": ["cancel", "resume", "verify_audit_chain"]},
            },
            "required": ["task_id", "accion"],
        },
    },
    {
        "name": "or27_execute_sandbox",
        "description": (
            "Ejecuta código directamente en un sandbox Zero-Trust sin red ni credenciales de OR27: "
            "E2B Firecracker (<150 ms, Python/Node/Bash), Modal Serverless GPU (<3 s, T4/L4/A100/H100), Vertex Sandbox o Cloud Run."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "codigo": {"type": "string"},
                "carril": {"type": "string", "enum": ["e2b_sandbox", "modal_gpu", "vertex_sandbox", "cloud_run_job"], "default": "e2b_sandbox"},
                "lenguaje": {"type": "string", "enum": ["python", "node", "bash"], "default": "python"},
                "gpu": {"type": "string", "default": "T4", "description": "Solo para carril='modal_gpu' (T4, L4, A10G, L40S, A100, H100, H200, B200)."},
                "timeout_s": {"type": "integer", "default": 120, "minimum": 10, "maximum": 600},
            },
            "required": ["codigo"],
        },
    },
    {
        "name": "or27_symbolic_math_oracle",
        "description": "Consulta el oráculo determinista Wolfram|Alpha LLM API y verificador G2-Math de OR27 para integrales, EDOs, física CODATA, química y actuaría.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expresion": {"type": "string", "description": "Consulta simbólica o científica (ej. 'integrate x^2 exp(-x) from 0 to infinity')."},
                "valor_propuesto": {"type": "string", "default": "", "description": "Opcional: candidato a contrastar con G2-Math."},
            },
            "required": ["expresion"],
        },
    },
    {
        "name": "or27_route_optimizer_vrp",
        "description": "Resuelve ruteo vehicular capacitado (CVRP) y Agente Viajero (TSP) exacto usando el solver NVIDIA cuOpt + Held-Karp / 2-opt de OR27.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matriz_costos": {
                    "type": "array",
                    "description": "Matriz cuadrada NxN de distancias o tiempos (nodo 0 = depósito).",
                    "items": {"type": "array", "items": {"type": "number"}},
                },
                "demandas": {"type": "array", "items": {"type": "number"}, "description": "Opcional: demanda de cada nodo (demanda[0]=0)."},
                "capacidad_vehiculo": {"type": "number", "description": "Opcional: capacidad máxima por vehículo."},
            },
            "required": ["matriz_costos"],
        },
    },
    {
        "name": "or27_fast_asic_triage",
        "description": (
            "Ejecuta subtareas síncronas ultrarrápidas (~2,100 tok/s) con arbitraje dual Cerebras CS-3 <-> Groq LPU "
            "(modo='asic_triage') o escanea texto contra prompt injection con Llama Prompt Guard 2 <35 ms (modo='prompt_guard')."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "modo": {"type": "string", "enum": ["asic_triage", "prompt_guard"], "default": "asic_triage"},
                "texto": {"type": "string"},
                "instruccion_sistema": {"type": "string", "default": "Responde con concisión y exactitud."},
                "nivel": {"type": "string", "enum": ["120b", "27b", "ligero"], "default": "27b"},
                "forzar_json": {"type": "boolean", "default": False},
            },
            "required": ["texto"],
        },
    },
    {
        "name": "or27_finops_and_sca_audit",
        "description": (
            "Consulta el tablero FinOps FOCUS 1.1 y ahorro de las 9 suscripciones planas (modo='finops_summary') "
            "o audita CVEs reales con CVSS v3.1 en manifiestos de dependencias contra Google OSV.dev (modo='osv_sca_audit')."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "modo": {"type": "string", "enum": ["finops_summary", "osv_sca_audit"], "default": "finops_summary"},
                "archivos_dependencias": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"ruta": {"type": "string"}, "contenido": {"type": "string"}},
                        "required": ["ruta", "contenido"],
                    },
                },
            },
        },
    },
]

RECURSOS_MCP_OR27: list[dict[str, str]] = [
    {
        "uri": "or27://sistema/capacidades",
        "name": f"Capacidades vivas y salud de {_or27_pkg.VERSION_DISPLAY}",
        "description": "Estado en tiempo real de las 10 familias frontera, 8 carriles aislados, 17 conectores y SLOs.",
        "mimeType": "application/json",
    },
    {
        "uri": "or27://sistema/finops",
        "name": "Tablero FinOps FOCUS 1.1 y 9 Suscripciones",
        "description": "Consumo equivalente API, ahorro en suscripciones planas y guardas sobre $830 USD en bolsas gratuitas.",
        "mimeType": "application/json",
    },
    {
        "uri": "or27://guia/categorias",
        "name": "Guía Maestra: 16 Categorías y 128 Tipos de Tareas",
        "description": "Taxonomía completa de tareas ejecutables en OR27 con carriles, perfiles MCP y flujos recomendados.",
        "mimeType": "application/json",
    },
    {
        "uri": "or27://tareas/recientes",
        "name": "Historial reciente de tareas en OR27",
        "description": "Últimas 20 tareas registradas en el espacio de trabajo de OR27 con estado y veredicto.",
        "mimeType": "application/json",
    },
]

PROMPTS_MCP_OR27: list[dict[str, Any]] = [
    {
        "name": "delegar_proyecto_verificado_or27",
        "description": "Plantilla para que una IA externa delegue un proyecto completo a OR27 con pruebas ciegas G2.",
        "arguments": [
            {"name": "objetivo", "description": "Descripción clara del software, API, app 3D o reporte Office a construir.", "required": True},
            {"name": "perfil_mcp", "description": "P0 (código puro) o P1 (datos reales SEC/FRED/Tiingo/Wolfram/Ciencia).", "required": False},
        ],
    },
    {
        "name": "auditoria_critica_g2_plus_or27",
        "description": "Delega un componente crítico activando la Cuádruple Revisión Multi-Lab G2+ (Claude + Codex + Qwen + Grok).",
        "arguments": [
            {"name": "objetivo_seguridad", "description": "Módulo crítico o contrato OpenAPI a construir/auditar.", "required": True},
        ],
    },
    {
        "name": "calculo_cuantitativo_verificado_or27",
        "description": "Combina conectores oficiales P1 (Finanzas XBRL/FRED/Tiingo, Wolfram o NVIDIA cuOpt) con validación en Sandbox.",
        "arguments": [
            {"name": "hipotesis_o_modelo", "description": "Problema financiero, simbólico o logístico a resolver sin alucinaciones.", "required": True},
        ],
    },
]


def _construir_prompt_mcp(nombre: str, args: dict[str, Any]) -> dict[str, Any]:
    if nombre == "delegar_proyecto_verificado_or27":
        obj = str(args.get("objetivo") or "Construir proyecto verificado")
        perf = str(args.get("perfil_mcp") or "P0").upper()
        texto = (
            f"Usa la herramienta `or27_create_task` de OR27 con `perfil_mcp='{perf}'`, `carril='cloud_run_job'` y "
            f"`wait_seconds=180` para ejecutar y verificar con pruebas ciegas `G2` el siguiente objetivo:\n\n{obj}\n\n"
            "Al finalizar, inspecciona `archivos_entregados` y recupera los artefactos clave con `or27_read_artifact`."
        )
    elif nombre == "auditoria_critica_g2_plus_or27":
        obj = str(args.get("objetivo_seguridad") or "Auditar componente crítico")
        texto = (
            "Invoca `or27_create_task` con `auditoria_profunda=true` (Compuerta G2+ Cuádruple Revisión Multi-Lab: "
            "Claude + Codex + Qwen + Grok), `carril='cloud_run_job'` y `perfil_mcp='P0'` sobre:\n\n"
            f"{obj}\n\nVerifica después la cadena criptográfica con `or27_control_task(accion='verify_audit_chain')`."
        )
    elif nombre == "calculo_cuantitativo_verificado_or27":
        obj = str(args.get("hipotesis_o_modelo") or "Resolver modelo cuantitativo")
        texto = (
            "Consulta primero `or27_search_task_catalog` para elegir la plantilla cuantitativa ideal; luego lanza "
            "`or27_create_task` en `perfil_mcp='P1'` (o usa `or27_symbolic_math_oracle` / `or27_route_optimizer_vrp` "
            f"para verificación puntual) sobre:\n\n{obj}"
        )
    else:
        raise KeyError(f"Prompt MCP desconocido: {nombre}")

    return {
        "description": f"Flujo recomendado hacia OR27 ({nombre})",
        "messages": [{"role": "user", "content": {"type": "text", "text": texto}}],
    }


def _ejecutar_herramienta_mcp(nombre: str, args: dict[str, Any], puente: PuenteControlOR27) -> Any:
    verificar_no_recursion()
    if nombre == "or27_capabilities_and_health":
        return puente.capacidades_y_salud()
    if nombre == "or27_search_task_catalog":
        return puente.buscar_catalogo_tareas(
            consulta=str(args.get("query") or ""),
            modo=str(args.get("modo") or ""),
            carril=str(args.get("carril") or ""),
            perfil_mcp=str(args.get("perfil_mcp") or ""),
            limite=int(args.get("limit") or 8),
        )
    if nombre == "or27_create_task":
        return puente.crear_tarea(
            mensaje=str(args.get("mensaje") or ""),
            modo=str(args.get("modo") or "auto"),
            carril=str(args.get("carril") or "auto"),
            perfil_mcp=str(args.get("perfil_mcp") or "P0"),
            preferencia=str(args.get("preferencia") or ""),
            auditoria_profunda=bool(args.get("auditoria_profunda", False)),
            archivos=args.get("archivos") if isinstance(args.get("archivos"), list) else [],
            wait_seconds=int(args.get("wait_seconds") or 0),
        )
    if nombre == "or27_get_task_status":
        return puente.obtener_estado_tarea(
            str(args.get("task_id") or ""),
            wait_seconds=int(args.get("wait_seconds") or 0),
        )
    if nombre == "or27_continue_task":
        return puente.continuar_tarea(
            task_id=str(args.get("task_id") or ""),
            mensaje=str(args.get("mensaje") or ""),
            carril=str(args.get("carril") or "auto"),
            perfil_mcp=str(args.get("perfil_mcp") or "P0"),
            wait_seconds=int(args.get("wait_seconds") or 0),
        )
    if nombre == "or27_read_artifact":
        return puente.leer_artefacto(
            str(args.get("task_id") or ""),
            str(args.get("ruta") or ""),
            include_base64=bool(args.get("include_base64", False)),
        )
    if nombre == "or27_control_task":
        return puente.controlar_tarea(
            str(args.get("task_id") or ""),
            str(args.get("accion") or ""),
        )
    if nombre == "or27_execute_sandbox":
        return puente.ejecutar_sandbox_directo(
            codigo=str(args.get("codigo") or ""),
            carril=str(args.get("carril") or "e2b_sandbox"),
            lenguaje=str(args.get("lenguaje") or "python"),
            gpu=str(args.get("gpu") or "T4"),
            timeout_s=int(args.get("timeout_s") or 120),
        )
    if nombre == "or27_symbolic_math_oracle":
        return puente.consultar_wolfram(
            str(args.get("expresion") or ""),
            str(args.get("valor_propuesto") or ""),
        )
    if nombre == "or27_route_optimizer_vrp":
        return puente.optimizar_rutas_vrp(
            args.get("matriz_costos") if isinstance(args.get("matriz_costos"), list) else [],
            demandas=args.get("demandas") if isinstance(args.get("demandas"), list) else None,
            capacidad_vehiculo=float(args["capacidad_vehiculo"]) if args.get("capacidad_vehiculo") is not None else None,
        )
    if nombre == "or27_fast_asic_triage":
        return puente.triaje_asic_o_prompt_guard(
            modo=str(args.get("modo") or "asic_triage"),
            texto=str(args.get("texto") or ""),
            instruccion_sistema=str(args.get("instruccion_sistema") or "Responde con concisión y exactitud."),
            nivel=str(args.get("nivel") or "27b"),
            forzar_json=bool(args.get("forzar_json", False)),
        )
    if nombre == "or27_finops_and_sca_audit":
        return puente.finops_o_auditoria_sca(
            modo=str(args.get("modo") or "finops_summary"),
            archivos_dependencias=args.get("archivos_dependencias") if isinstance(args.get("archivos_dependencias"), list) else [],
        )
    raise KeyError(f"Herramienta MCP desconocida: {nombre}")


def manejar_mensaje_mcp_or27(
    mensaje: dict,
    *,
    puente: PuenteControlOR27 | None = None,
) -> dict | None:
    """Procesa un mensaje JSON-RPC 2.0 MCP (compatible con transporte `stdio` y Streamable HTTP `/api/mcp`)."""
    if not isinstance(mensaje, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Mensaje JSON-RPC inválido."}}

    metodo = str(mensaje.get("method") or "")
    msg_id = mensaje.get("id")
    es_notificacion = "id" not in mensaje or metodo.startswith("notifications/")
    params = mensaje.get("params") if isinstance(mensaje.get("params"), dict) else {}
    ctrl = puente or PuenteControlOR27()

    if es_notificacion and metodo.startswith("notifications/"):
        return None

    if metodo == "initialize":
        proto_cliente = str(params.get("protocolVersion") or PROTOCOLO_MCP_DEFECTO)
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": proto_cliente,
                "capabilities": {
                    "tools": {"listChanged": False},
                    "resources": {"subscribe": False, "listChanged": False},
                    "prompts": {"listChanged": False},
                },
                "serverInfo": {
                    "name": NOMBRE_SERVIDOR_MCP,
                    "version": VERSION_SERVIDOR_MCP,
                },
                "instructions": (
                    f"{_or27_pkg.VERSION_DISPLAY} es una plataforma autónoma Zero-Trust con 10 familias de modelos frontera, 8 carriles "
                    "aislados de cómputo/GPU/TPU/Preview y compuertas deterministas G0->G1->G2. Usa "
                    "or27_search_task_catalog para descubrir las 128 plantillas verificadas u or27_create_task para delegar."
                ),
            },
        }

    if metodo == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

    if metodo == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": HERRAMIENTAS_MCP_OR27}}

    if metodo == "resources/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"resources": RECURSOS_MCP_OR27}}

    if metodo == "resources/read":
        uri = str(params.get("uri") or "")
        try:
            verificar_no_recursion()
            if uri == "or27://sistema/capacidades":
                datos = ctrl.capacidades_y_salud()
            elif uri == "or27://sistema/finops":
                datos = ctrl.finops_o_auditoria_sca(modo="finops_summary")
            elif uri == "or27://guia/categorias":
                guia = _cargar_guia_maestra_local()
                datos = {
                    "version": guia["version"],
                    "categorias": [
                        {
                            "id": c["id"],
                            "numero": c["numero"],
                            "titulo": c["titulo"],
                            "resumen": c["resumen"],
                            "carril_ideal": c["carril_ideal"],
                            "perfil_ideal": c["perfil_ideal"],
                            "codigos_tareas": [f"{t['codigo']} · {t['titulo']}" for t in c["tareas"]],
                        }
                        for c in guia["categorias"]
                    ],
                }
            elif uri == "or27://tareas/recientes":
                datos = {"tareas": ctrl.listar_tareas_recientes(limite=20)}
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {"code": -32602, "message": f"URI de recurso desconocida: {uri}"},
                }
            texto_json = _sanitizar_salida_mcp(json.dumps(datos, ensure_ascii=False, indent=2))
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {"contents": [{"uri": uri, "mimeType": "application/json", "text": texto_json}]},
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32603, "message": _sanitizar_salida_mcp(str(exc))},
            }

    if metodo == "prompts/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"prompts": PROMPTS_MCP_OR27}}

    if metodo == "prompts/get":
        nombre_p = str(params.get("name") or "")
        args_p = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        try:
            return {"jsonrpc": "2.0", "id": msg_id, "result": _construir_prompt_mcp(nombre_p, args_p)}
        except KeyError as exc:
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32602, "message": str(exc)}}

    if metodo == "tools/call":
        nombre_tool = str(params.get("name") or "")
        args_tool = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        if nombre_tool not in {t["name"] for t in HERRAMIENTAS_MCP_OR27}:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32601, "message": f"Herramienta desconocida en or27-mcp: {nombre_tool}"},
            }
        try:
            salida = _ejecutar_herramienta_mcp(nombre_tool, args_tool, ctrl)
            texto_seguro = _sanitizar_salida_mcp(json.dumps(salida, ensure_ascii=False, indent=2))
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": texto_seguro}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": _sanitizar_salida_mcp(f"Error en {nombre_tool}: {exc}")}],
                    "isError": True,
                },
            }

    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Método MCP no soportado: {metodo}"},
    }


def manejar_lote_o_mensaje_mcp(payload: dict | list, *, puente: PuenteControlOR27 | None = None) -> dict | list | None:
    """Soporta mensajes individuales y lotes JSON-RPC 2.0 en Streamable HTTP `/api/mcp`."""
    if isinstance(payload, list):
        if not payload:
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Lote JSON-RPC vacío."}}
        respuestas = [r for item in payload if (r := manejar_mensaje_mcp_or27(item, puente=puente)) is not None]
        return respuestas if respuestas else None
    return manejar_mensaje_mcp_or27(payload, puente=puente)


async def _manejar_mensaje_mcp_async(mensaje: dict, *, puente: PuenteControlOR27 | None = None) -> dict | None:
    """Despacha `tools/call` con `wait_seconds > 0` usando `asyncio.sleep` sin bloquear workers del threadpool (U-7.8)."""
    if isinstance(mensaje, dict) and mensaje.get("method") == "tools/call":
        params = mensaje.get("params") if isinstance(mensaje.get("params"), dict) else {}
        nombre_tool = str(params.get("name") or "")
        args_tool = dict(params.get("arguments")) if isinstance(params.get("arguments"), dict) else {}
        wait_s = int(args_tool.get("wait_seconds") or 0)
        if wait_s > 0 and nombre_tool in ("or27_create_task", "or27_get_task_status", "or27_continue_task"):
            ctrl = puente or PuenteControlOR27()
            msg_sin_wait = {
                **mensaje,
                "params": {**params, "arguments": {**args_tool, "wait_seconds": 0}},
            }
            resp_inicial = await asyncio.to_thread(manejar_mensaje_mcp_or27, msg_sin_wait, puente=ctrl)
            if not isinstance(resp_inicial, dict):
                return resp_inicial
            res_obj = resp_inicial.get("result") or {}
            if res_obj.get("isError"):
                return resp_inicial
            try:
                primero = json.loads(((res_obj.get("content") or [{}])[0]).get("text") or "{}")
                tid = str(primero.get("task_id") or args_tool.get("task_id") or "")
                if tid and primero.get("status") not in _ESTADOS_PAUSA_O_FIN:
                    final_est = await ctrl.obtener_estado_tarea_async(tid, wait_seconds=wait_s)
                    texto_seguro = _sanitizar_salida_mcp(json.dumps(final_est, ensure_ascii=False, indent=2))
                    return {
                        "jsonrpc": "2.0",
                        "id": mensaje.get("id"),
                        "result": {"content": [{"type": "text", "text": texto_seguro}], "isError": False},
                    }
            except Exception:
                return resp_inicial
            return resp_inicial
    return await asyncio.to_thread(manejar_mensaje_mcp_or27, mensaje, puente=puente)


async def manejar_lote_o_mensaje_mcp_async(
    payload: dict | list,
    *,
    puente: PuenteControlOR27 | None = None,
) -> dict | list | None:
    if isinstance(payload, list):
        if not payload:
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Lote JSON-RPC vacío."}}
        respuestas = []
        for item in payload:
            r = await _manejar_mensaje_mcp_async(item, puente=puente)
            if r is not None:
                respuestas.append(r)
        return respuestas if respuestas else None
    return await _manejar_mensaje_mcp_async(payload, puente=puente)


def generar_configuraciones_clientes_mcp(
    *,
    raiz_proyecto: Path | None = None,
    python_exe: str | None = None,
    api_url: str = URL_API_OR27_DEFECTO,
) -> dict[str, Any]:
    """Genera plantillas listas para copiar (0 secretos) para conectar cualquier IA externa a OR27."""
    raiz = (Path(raiz_proyecto) if raiz_proyecto else Path(__file__).resolve().parent.parent).resolve()
    py = str(python_exe or sys.executable)
    url = _validar_url_api_local_o_autorizada(api_url)
    script_abs = str(raiz / "app" / "mcp_servidor.py")
    args_stdio = ["-X", "utf8", "-B", script_abs, "--stdio"]

    json_mcp_servers = {
        "mcpServers": {
            "or27": {
                "command": py,
                "args": args_stdio,
                "env": {
                    "PYTHONPATH": str(raiz),
                    "OR27_MCP_API_URL": url,
                    "OR27_MCP_BACKEND": "auto",
                },
            }
        }
    }

    py_toml = py.replace("\\", "/")
    raiz_toml = str(raiz).replace("\\", "/")
    script_toml = script_abs.replace("\\", "/")
    toml_codex = (
        '[mcp_servers.or27]\n'
        f'command = "{py_toml}"\n'
        f'args = ["-X", "utf8", "-B", "{script_toml}", "--stdio"]\n'
        f'cwd = "{raiz_toml}"\n'
        f'env = {{ PYTHONPATH = "{raiz_toml}", OR27_MCP_API_URL = "{url}", OR27_MCP_BACKEND = "auto" }}\n'
    )

    http_streamable = {
        "mcpServers": {
            "or27-http": {
                "url": f"{url}/api/mcp",
                "headers": {
                    "Authorization": "Bearer <TU_CLAVE_VIRTUAL_OR27_VK_OPCIONAL>",
                },
            }
        }
    }

    cli_claude_add = f'claude mcp add -s user or27 -- "{py}" -X utf8 -B "{script_abs}" --stdio'

    return {
        "servidor": NOMBRE_SERVIDOR_MCP,
        "version": VERSION_SERVIDOR_MCP,
        "herramientas_expuestas": len(HERRAMIENTAS_MCP_OR27),
        "recursos_expuestos": len(RECURSOS_MCP_OR27),
        "prompts_expuestos": len(PROMPTS_MCP_OR27),
        "transporte_stdio": {
            "compatible_con": [
                "Google Antigravity (mcp_config.json)",
                "Claude Desktop & Claude Code",
                "Cursor & Windsurf",
                "Moonshot Kimi Code (~/.kimi-code/mcp.json)",
                "Qwen Code & Z.ai OpenCode",
                "VS Code GitHub Copilot",
            ],
            "config_json": json_mcp_servers,
            "comando_claude_code": cli_claude_add,
        },
        "transporte_codex_toml": {
            "compatible_con": ["OpenAI Codex CLI (~/.codex/config.toml)"],
            "config_toml": toml_codex,
        },
        "transporte_streamable_http": {
            "endpoint": f"{url}/api/mcp",
            "autenticacion_multitenant": "Virtual API Keys (POST /api/gobierno/claves -> or27_vk_*)",
            "config_json": http_streamable,
        },
    }


def estado_servidor_mcp() -> dict[str, Any]:
    return {
        "disponible": True,
        "nombre": NOMBRE_SERVIDOR_MCP,
        "version": VERSION_SERVIDOR_MCP,
        "protocolos": ["2024-11-05", "2025-03-26"],
        "acp_disponible": True,
        "acp_protocol_version": 1,
        "transportes": ["stdio_ndjson", "stdio_content_length", "streamable_http_post_/api/mcp"],
        "transportes_acp": ["stdio_--acp", "http_post_/api/acp"],
        "herramientas": [t["name"] for t in HERRAMIENTAS_MCP_OR27],
        "total_herramientas": len(HERRAMIENTAS_MCP_OR27),
        "recursos": [r["uri"] for r in RECURSOS_MCP_OR27],
        "prompts": [p["name"] for p in PROMPTS_MCP_OR27],
        "seguridad": {
            "anti_recursion_subagentes": True,
            "autenticacion_virtual_api_keys": True,
            "hitl_p2_inviolable": True,
            "integridad_artefactos_sha256": True,
        },
    }


_SESIONES_ACP_LOCK = __import__("threading").Lock()
_SESIONES_ACP: OrderedDict[str, dict[str, Any]] = OrderedDict()
MAX_SESIONES_ACP = 256
TTL_SESION_ACP_S = 3600.0


def _purgar_y_acotar_sesiones_acp_locked(ahora: float | None = None) -> None:
    ts = time.time() if ahora is None else float(ahora)
    expiradas = [
        k for k, v in _SESIONES_ACP.items() if (ts - float(v.get("updated") or v.get("created") or ts)) > TTL_SESION_ACP_S
    ]
    for k in expiradas:
        _SESIONES_ACP.pop(k, None)
    while len(_SESIONES_ACP) > MAX_SESIONES_ACP:
        _SESIONES_ACP.popitem(last=False)


def _tenant_actual_puente(ctrl: PuenteControlOR27) -> str:
    if ctrl.vk_ctx is not None:
        return str(ctrl.vk_ctx.get("tenant_id") or "")
    if ctrl.virtual_key:
        vk = ctrl._resolver_vk_directa(recurso="acp://session")
        return str((vk or {}).get("tenant_id") or "")
    return ""


def _extraer_texto_prompt_acp(params: dict[str, Any]) -> str:
    bloques = params.get("prompt")
    if isinstance(bloques, str):
        return bloques.strip()
    if isinstance(bloques, list):
        partes = []
        for b in bloques:
            if isinstance(b, dict) and b.get("type") in (None, "text") and b.get("text"):
                partes.append(str(b["text"]))
            elif isinstance(b, str):
                partes.append(b)
        return "\n".join(partes).strip()
    if isinstance(params.get("mensaje"), str):
        return params["mensaje"].strip()
    return ""


def manejar_mensaje_acp_or27(
    mensaje: dict,
    *,
    puente: PuenteControlOR27 | None = None,
) -> dict | None:
    """Adaptador oficial `ACP` (Agent Client Protocol JSON-RPC 2.0) sobre el plano de control Zero-Trust de OR27."""
    import uuid

    if not isinstance(mensaje, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Mensaje ACP JSON-RPC inválido."}}

    metodo = str(mensaje.get("method") or "")
    msg_id = mensaje.get("id")
    es_notif = "id" not in mensaje
    params = mensaje.get("params") if isinstance(mensaje.get("params"), dict) else {}
    ctrl = puente or PuenteControlOR27()

    if es_notif and metodo.startswith("notifications/"):
        return None

    try:
        verificar_no_recursion()
    except ErrorRecursionOR27 as exc:
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32001, "message": str(exc)}}

    if metodo in ("initialize", "acp/initialize"):
        ver_req = params.get("protocolVersion", 1)
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": ver_req if isinstance(ver_req, (int, str)) else 1,
                "agentInfo": {"name": NOMBRE_SERVIDOR_MCP, "version": VERSION_SERVIDOR_MCP},
                "agentCapabilities": {
                    "loadSession": True,
                    "promptCapabilities": {"embeddedContext": True, "image": True, "audio": True},
                    "mcpCapabilities": {"http": True, "stdio": True},
                },
            },
        }

    if metodo == "session/new":
        try:
            tenant_acp = _tenant_actual_puente(ctrl)
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32002, "message": _sanitizar_salida_mcp(str(exc))}}
        sid = "acp-" + uuid.uuid4().hex[:14]
        ahora_s = time.time()
        with _SESIONES_ACP_LOCK:
            _purgar_y_acotar_sesiones_acp_locked(ahora_s)
            _SESIONES_ACP[sid] = {
                "session_id": sid,
                "task_id": "",
                "tenant_id": tenant_acp,
                "modo": str(params.get("modo") or "auto"),
                "carril": str(params.get("carril") or "auto"),
                "perfil_mcp": str(params.get("perfil_mcp") or "P0"),
                "created": ahora_s,
                "updated": ahora_s,
            }
            _purgar_y_acotar_sesiones_acp_locked(ahora_s)
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"sessionId": sid}}

    if metodo in ("session/load", "session/status"):
        try:
            tenant_acp = _tenant_actual_puente(ctrl)
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32002, "message": _sanitizar_salida_mcp(str(exc))}}
        sid = str(params.get("sessionId") or "")
        tid_param = str(params.get("taskId") or "")
        with _SESIONES_ACP_LOCK:
            _purgar_y_acotar_sesiones_acp_locked()
            ses = dict(_SESIONES_ACP.get(sid) or {})
            if sid in _SESIONES_ACP:
                _SESIONES_ACP[sid]["updated"] = time.time()
                _SESIONES_ACP.move_to_end(sid)
        if ses and tenant_acp and str(ses.get("tenant_id") or "") != tenant_acp:
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32003, "message": "Acceso multi-tenant denegado a sesión ACP."}}
        tid = tid_param or str(ses.get("task_id") or "")
        if not tid:
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"sessionId": sid, "taskId": "", "status": "idle"}}
        try:
            estado_t = ctrl.obtener_estado_tarea(tid, wait_seconds=int(params.get("waitSeconds") or 0))
            limpio = json.loads(_sanitizar_salida_mcp(json.dumps(estado_t, ensure_ascii=False)))
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"sessionId": sid or f"acp-{tid}", "taskId": tid, "task": limpio}}
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32603, "message": _sanitizar_salida_mcp(str(exc))}}

    if metodo == "session/prompt":
        try:
            tenant_acp = _tenant_actual_puente(ctrl)
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32002, "message": _sanitizar_salida_mcp(str(exc))}}
        sid = str(params.get("sessionId") or "")
        texto = _extraer_texto_prompt_acp(params)
        if len(texto) < 3:
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32602, "message": "El prompt ACP requiere al menos 3 caracteres."}}
        wait_s = max(0, min(120, int(params.get("waitSeconds") or 0)))
        ahora_s = time.time()
        with _SESIONES_ACP_LOCK:
            _purgar_y_acotar_sesiones_acp_locked(ahora_s)
            clave_sid = sid or ("acp-" + uuid.uuid4().hex[:14])
            if clave_sid in _SESIONES_ACP:
                ses_orig = _SESIONES_ACP[clave_sid]
                if tenant_acp and str(ses_orig.get("tenant_id") or "") != tenant_acp:
                    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32003, "message": "Acceso multi-tenant denegado a sesión ACP."}}
                ses_orig["updated"] = ahora_s
                _SESIONES_ACP.move_to_end(clave_sid)
                ses = dict(ses_orig)
            else:
                ses_nueva = {
                    "session_id": clave_sid,
                    "task_id": "",
                    "tenant_id": tenant_acp,
                    "modo": "auto",
                    "carril": "auto",
                    "perfil_mcp": "P0",
                    "created": ahora_s,
                    "updated": ahora_s,
                }
                _SESIONES_ACP[clave_sid] = ses_nueva
                _purgar_y_acotar_sesiones_acp_locked(ahora_s)
                ses = dict(ses_nueva)
            sid = ses["session_id"] or clave_sid
            tid_existente = str(ses.get("task_id") or "")
        try:
            if tid_existente:
                res_t = ctrl.continuar_tarea(
                    task_id=tid_existente,
                    mensaje=texto,
                    carril=str(params.get("carril") or ses.get("carril") or "auto"),
                    perfil_mcp=str(params.get("perfil_mcp") or ses.get("perfil_mcp") or "P0"),
                    wait_seconds=wait_s,
                )
            else:
                res_t = ctrl.crear_tarea(
                    mensaje=texto,
                    modo=str(params.get("modo") or ses.get("modo") or "auto"),
                    carril=str(params.get("carril") or ses.get("carril") or "auto"),
                    perfil_mcp=str(params.get("perfil_mcp") or ses.get("perfil_mcp") or "P0"),
                    wait_seconds=wait_s,
                )
                nuevo_tid = str(res_t.get("task_id") or res_t.get("id") or "")
                with _SESIONES_ACP_LOCK:
                    if sid in _SESIONES_ACP and nuevo_tid:
                        _SESIONES_ACP[sid]["task_id"] = nuevo_tid

            tid_final = str(res_t.get("task_id") or res_t.get("id") or tid_existente)
            st = str(res_t.get("status") or "pendiente")
            stop_reason = (
                "hitl_approval_required"
                if st == "esperando_aprobacion"
                else ("end_turn" if st in _ESTADOS_TERMINALES else "in_progress")
            )
            resumen_txt = _sanitizar_salida_mcp(
                str(res_t.get("review") or res_t.get("stage") or f"Tarea {tid_final} en estado {st}")
            )
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "sessionId": sid,
                    "taskId": tid_final,
                    "status": st,
                    "veredicto": res_t.get("veredicto", ""),
                    "stopReason": stop_reason,
                    "content": [{"type": "text", "text": resumen_txt}],
                },
            }
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32603, "message": _sanitizar_salida_mcp(str(exc))}}

    if metodo == "session/cancel":
        try:
            tenant_acp = _tenant_actual_puente(ctrl)
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32002, "message": _sanitizar_salida_mcp(str(exc))}}
        sid = str(params.get("sessionId") or "")
        tid = str(params.get("taskId") or "")
        if sid:
            with _SESIONES_ACP_LOCK:
                ses_c = _SESIONES_ACP.get(sid)
                if ses_c and tenant_acp and str(ses_c.get("tenant_id") or "") != tenant_acp:
                    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32003, "message": "Acceso multi-tenant denegado a sesión ACP."}}
                if not tid and ses_c:
                    tid = str(ses_c.get("task_id") or "")
        if not tid:
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32602, "message": "No hay tarea activa asociada a la sesión ACP."}}
        try:
            res_c = ctrl.controlar_tarea(tid, "cancel")
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"sessionId": sid, "taskId": tid, "cancelled": True, "detail": res_c}}
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32603, "message": _sanitizar_salida_mcp(str(exc))}}

    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Método ACP desconocido: {metodo}"}}


def manejar_lote_o_mensaje_acp(payload: Any, *, puente: PuenteControlOR27 | None = None) -> Any:
    ctrl = puente or PuenteControlOR27()
    if isinstance(payload, list):
        if not payload:
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Lote JSON-RPC vacío."}}
        salidas = [r for m in payload if (r := manejar_mensaje_acp_or27(m, puente=ctrl)) is not None]
        return salidas or None
    return manejar_mensaje_acp_or27(payload, puente=ctrl)


def servir_mcp_stdio(
    entrada=None,
    salida=None,
    *,
    puente: PuenteControlOR27 | None = None,
    modo_acp: bool = False,
) -> int:
    """Servidor JSON-RPC 2.0 `stdio` (MCP o ACP) compatible con NDJSON y encabezados `Content-Length:`."""
    stream_in = entrada if entrada is not None else sys.stdin.buffer
    stream_out = salida if salida is not None else sys.stdout.buffer
    ctrl = puente or PuenteControlOR27()
    despachador_fn = manejar_lote_o_mensaje_acp if modo_acp else manejar_lote_o_mensaje_mcp

    while True:
        linea_raw = stream_in.readline()
        if not linea_raw:
            break
        linea_strip = linea_raw.strip()
        if not linea_strip:
            continue

        usar_content_length = linea_strip.lower().startswith(b"content-length:")
        if usar_content_length:
            try:
                longitud = int(linea_strip.split(b":", 1)[1].strip())
            except ValueError:
                continue
            # Consumir cabeceras adicionales hasta línea vacía
            while True:
                hdr = stream_in.readline()
                if not hdr or not hdr.strip():
                    break
            cuerpo_bytes = stream_in.read(longitud)
            if not cuerpo_bytes:
                break
        else:
            cuerpo_bytes = linea_strip

        try:
            payload = json.loads(cuerpo_bytes.decode("utf-8", errors="replace"))
        except ValueError:
            err_parse = json.dumps(
                {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON malformado."}},
                ensure_ascii=False,
            ).encode("utf-8")
            stream_out.write(err_parse + b"\n")
            stream_out.flush()
            continue

        respuesta = despachador_fn(payload, puente=ctrl)
        if respuesta is None:
            continue
        resp_bytes = json.dumps(respuesta, ensure_ascii=False).encode("utf-8")
        if usar_content_length:
            encabezado = f"Content-Length: {len(resp_bytes)}\r\n\r\n".encode("ascii")
            stream_out.write(encabezado + resp_bytes)
        else:
            stream_out.write(resp_bytes + b"\n")
        stream_out.flush()

    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--imprimir-config" in args or "--print-config" in args:
        cfg = generar_configuraciones_clientes_mcp()
        sys.stdout.write(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
        return 0
    if "--estado" in args:
        sys.stdout.write(json.dumps(estado_servidor_mcp(), ensure_ascii=False, indent=2) + "\n")
        return 0
    # Punto de entrada real: aplica la configuración operativa local (p. ej. base vigente en Cloud SQL).
    from app import config_operativa

    config_operativa.aplicar_en_punto_de_entrada()
    if "--acp" in args:
        return servir_mcp_stdio(modo_acp=True)
    # Modo predeterminado: servidor MCP stdio
    return servir_mcp_stdio()


if __name__ == "__main__":
    raise SystemExit(main())
