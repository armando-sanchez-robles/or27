"""Modo `CodeAgent` analítico compuesto de 1 solo turno (Mejora #7 · inspirado en Smolagents & Pydantic Monty).

Pre-monta insumos tabulares/JSON sanitizados en memoria de solo lectura (`INSUMOS_OR27`), valida el AST del
programa analítico como defensa secundaria en profundidad, confina automáticamente ante PII (`G0` / DLP L1)
fuera de microVMs de terceros (`E2B` / `Modal`) y ejecuta **exclusivamente en contenedor/sandbox aislado**
(jamás sobre `sys.executable` del host), verificando la salida estructurada con `G2`.
"""
from __future__ import annotations

import ast
import hashlib
import json
import time
from typing import Any

from . import artefactos, compuertas, ejecucion, seguridad_llm

MARCADOR_RESULTADO = "__OR27_CODE_AGENT_JSON__:"
MAX_BYTES_INSUMOS_CODE_AGENT = 2 * 1024 * 1024
MODULOS_BLOQUEADOS_CODE_AGENT = frozenset({
    "os",
    "nt",
    "posix",
    "sys",
    "io",
    "builtins",
    "importlib",
    "pathlib",
    "shutil",
    "tempfile",
    "glob",
    "fnmatch",
    "pickle",
    "marshal",
    "shelve",
    "inspect",
    "gc",
    "traceback",
    "types",
    "code",
    "codeop",
    "runpy",
    "pkgutil",
    "zipimport",
    "subprocess",
    "socket",
    "ssl",
    "urllib",
    "http",
    "ftplib",
    "smtplib",
    "telnetlib",
    "ctypes",
    "multiprocessing",
    "threading",
    "concurrent",
    "asyncio",
    "webbrowser",
    "winreg",
    "msvcrt",
    "pty",
    "fcntl",
    "signal",
    "mmap",
})
LLAMADAS_BLOQUEADAS_CODE_AGENT = frozenset({
    "eval",
    "exec",
    "compile",
    "__import__",
    "open",
    "getattr",
    "setattr",
    "delattr",
    "vars",
    "globals",
    "locals",
    "breakpoint",
    "input",
    "memoryview",
    "type",
})
NOMBRES_BLOQUEADOS_CODE_AGENT = frozenset({
    "__builtins__",
    "__import__",
    "__loader__",
    "__spec__",
    "__subclasses__",
    "__globals__",
    "__code__",
})
ATRIBUTOS_BLOQUEADOS_CODE_AGENT = frozenset({
    "system",
    "popen",
    "spawn",
    "spawnl",
    "spawnv",
    "startfile",
    "read_bytes",
    "read_text",
    "write_bytes",
    "write_text",
    "unlink",
    "rmdir",
    "import_module",
})


class ErrorSeguridadCodeAgent(PermissionError):
    pass


def validar_ast_code_agent(codigo: str) -> dict:
    """Defensa secundaria AST: exige Python puro de cómputo sobre `INSUMOS_OR27` sin E/S, reflexión ni red."""
    fuente = (codigo or "").strip()
    if not fuente or len(fuente) > 120_000:
        raise ErrorSeguridadCodeAgent("El código de CodeAgent debe tener entre 1 y 120,000 caracteres.")
    try:
        arbol = ast.parse(fuente)
    except SyntaxError as exc:
        raise ErrorSeguridadCodeAgent(f"Error de sintaxis Python en CodeAgent (línea {exc.lineno}): {exc.msg}") from exc

    violaciones: list[str] = []
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            for alias in nodo.names:
                raiz = alias.name.split(".", 1)[0]
                if raiz in MODULOS_BLOQUEADOS_CODE_AGENT:
                    violaciones.append(f"Importación bloqueada en CodeAgent: `{alias.name}`")
        elif isinstance(nodo, ast.ImportFrom):
            raiz = (nodo.module or "").split(".", 1)[0]
            if nodo.level > 0 or raiz in MODULOS_BLOQUEADOS_CODE_AGENT:
                violaciones.append(f"Importación bloqueada en CodeAgent: `from {nodo.module or '.'}`")
        elif isinstance(nodo, ast.Name):
            if nodo.id in NOMBRES_BLOQUEADOS_CODE_AGENT or (nodo.id.startswith("__") and nodo.id.endswith("__")):
                violaciones.append(f"Identificador interno bloqueado en CodeAgent: `{nodo.id}`")
        elif isinstance(nodo, ast.Attribute):
            if nodo.attr.startswith("__") or nodo.attr in ATRIBUTOS_BLOQUEADOS_CODE_AGENT:
                violaciones.append(f"Atributo bloqueado en CodeAgent: `.{nodo.attr}`")
        elif isinstance(nodo, ast.Call):
            if isinstance(nodo.func, ast.Name) and nodo.func.id in LLAMADAS_BLOQUEADAS_CODE_AGENT:
                violaciones.append(f"Llamada bloqueada en CodeAgent: `{nodo.func.id}(...)`")
            elif isinstance(nodo.func, ast.Attribute) and (
                nodo.func.attr in ATRIBUTOS_BLOQUEADOS_CODE_AGENT or nodo.func.attr.startswith("__")
            ):
                violaciones.append(f"Atributo de ejecución bloqueado: `.{nodo.func.attr}`")

    if violaciones:
        raise ErrorSeguridadCodeAgent("; ".join(dict.fromkeys(violaciones)))
    return {"valido": True, "nodos_ast": sum(1 for _ in ast.walk(arbol))}


def estado_code_agent() -> dict:
    from . import gcp_ejecucion

    e2b_ok = gcp_ejecucion.e2b_ejecucion_lista()
    modal_ok = gcp_ejecucion.modal_ejecucion_lista()
    cont_disp = ejecucion.disponible()
    carril_rapido = (
        "e2b_sandbox"
        if e2b_ok
        else ("modal_gpu" if modal_ok else ("contenedor_aislado" if cont_disp.get("disponible") else "sin_sandbox_aislado"))
    )
    return {
        "disponible": bool(e2b_ok or modal_ok or cont_disp.get("disponible")),
        "ejecucion_host_deshabilitada": True,
        "carril_predeterminado": carril_rapido,
        "e2b_firecracker_listo": e2b_ok,
        "modal_serverless_listo": modal_ok,
        "contenedor_aislado_listo": bool(cont_disp.get("disponible")),
        "max_bytes_insumos": MAX_BYTES_INSUMOS_CODE_AGENT,
        "modulos_bloqueados": sorted(MODULOS_BLOQUEADOS_CODE_AGENT),
    }


def _armar_arnés_python(insumos_limpios: dict[str, Any], codigo_usuario: str) -> str:
    payload_json = json.dumps(insumos_limpios, ensure_ascii=False, separators=(",", ":"))
    return (
        "import json as _or27_json, math, statistics, decimal, datetime, collections, itertools, re\n"
        f"INSUMOS_OR27 = _or27_json.loads({payload_json!r})\n"
        "RESULTADO_OR27 = {}\n"
        "def publicar_resultado(datos):\n"
        "    global RESULTADO_OR27\n"
        "    if not isinstance(datos, dict):\n"
        "        datos = {'valor': datos}\n"
        "    RESULTADO_OR27 = datos\n\n"
        f"{codigo_usuario}\n\n"
        f"print({MARCADOR_RESULTADO!r} + _or27_json.dumps(RESULTADO_OR27, ensure_ascii=False, default=str))\n"
    )


def ejecutar_turno_code_agent(
    *,
    objetivo: str,
    insumos: dict[str, Any] | None = None,
    codigo_python: str,
    carril_preferido: str = "auto",
    timeout_s: float = 25.0,
    task_id: str = "",
) -> dict:
    """Ejecuta en 1 turno un pipeline analítico sobre `INSUMOS_OR27` exclusivamente en sandbox/contenedor aislado."""
    inicio = time.monotonic()
    g0 = compuertas.evaluar_g0(objetivo)
    if not g0["permitido"] and g0["estado"] != "ABSTENIDO":
        raise ErrorSeguridadCodeAgent("Compuerta G0 rechazó el objetivo de CodeAgent por secretos o longitud inválida.")

    insumos_dict = dict(insumos or {})
    raw_insumos = json.dumps(insumos_dict, ensure_ascii=False)
    if len(raw_insumos.encode("utf-8")) > MAX_BYTES_INSUMOS_CODE_AGENT:
        raise ValueError(f"Los insumos de CodeAgent superan {MAX_BYTES_INSUMOS_CODE_AGENT} bytes.")

    esc_dlp = seguridad_llm.redactar_pii_y_secretos_l1(raw_insumos)
    contiene_sensibles = bool(g0["contiene_sensibles"] or esc_dlp["total_redacciones"] > 0)
    insumos_sha256 = hashlib.sha256(raw_insumos.encode("utf-8")).hexdigest()

    ast_info = validar_ast_code_agent(codigo_python)
    script_final = _armar_arnés_python(insumos_dict, codigo_python)

    carril = (carril_preferido or "auto").strip().casefold()
    confinado_por_pii = False
    if contiene_sensibles and carril in ("e2b_sandbox", "e2b_firecracker", "modal_gpu", "modal_sandbox", "kaggle_gpu", "kaggle_tpu"):
        carril = "contenedor_aislado"
        confinado_por_pii = True

    from . import gcp_ejecucion

    rt = ""
    if not contiene_sensibles:
        if carril in ("e2b_sandbox", "e2b_firecracker") or (carril == "auto" and gcp_ejecucion.e2b_ejecucion_lista()):
            rt = "e2b_sandbox"
        elif carril in ("modal_gpu", "modal_sandbox") or (carril == "auto" and gcp_ejecucion.modal_ejecucion_lista()):
            rt = "modal_gpu"

    runtime_spec = {
        "runtime": rt or "python",
        "contiene_sensibles": contiene_sensibles,
        "timeout_s": int(max(5, min(120, float(timeout_s)))),
    }
    try:
        res_exec = ejecucion.ejecutar(
            script_final,
            task_id=task_id,
            runtime_spec=runtime_spec,
        )
    except ValueError as exc:
        res_exec = {
            "ok": False,
            "sin_sandbox_aislado": True,
            "salida": "",
            "error": (
                "Ejecución en host deshabilitada por política Zero-Trust (U-1.2): "
                f"no hay contenedor/sandbox aislado disponible ({exc})."
            ),
            "motor": "sin_sandbox_aislado",
        }

    resultado_estructurado: dict[str, Any] = {}
    lineas_limpias: list[str] = []
    for ln in (res_exec.get("salida") or "").splitlines():
        if MARCADOR_RESULTADO in ln:
            _, json_part = ln.split(MARCADOR_RESULTADO, 1)
            try:
                resultado_estructurado = json.loads(json_part.strip())
            except ValueError:
                pass
        else:
            lineas_limpias.append(ln)

    json_bytes = json.dumps(resultado_estructurado, ensure_ascii=False).encode("utf-8")
    insp_g2 = artefactos.inspeccionar_artefacto("resumen_code_agent.json", json_bytes)

    return {
        "ok": bool(res_exec.get("ok")) and insp_g2["valido"],
        "sin_sandbox_aislado": bool(res_exec.get("sin_sandbox_aislado")),
        "motor": res_exec.get("motor", "contenedor_aislado"),
        "duracion_ms": round((time.monotonic() - inicio) * 1000.0, 2),
        "contiene_sensibles": contiene_sensibles,
        "confinado_por_pii": confinado_por_pii,
        "insumos_sha256": insumos_sha256,
        "ast": ast_info,
        "resultado": resultado_estructurado,
        "stdout": "\n".join(lineas_limpias).strip(),
        "error": res_exec.get("error", ""),
        "g2_artefacto": insp_g2,
    }
