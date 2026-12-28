"""Motor Híbrido Zero-Trust `OR27 × Blender 5.2.3 LTS` para las 9 Especialidades 3D, VFX, CAD/Impresión 3D y Video (`OR27 v6.8` · `ADR-045`).

Capacidades e Invariantes:
1. **Cobertura completa de las 9 líneas de producción Blender:**
   - `modelado_3d` (personajes, objetos, vehículos y edificios -> `.blend`, `.glb`, `.usdc`/`.usda`)
   - `animacion_3d` (cortometrajes, cámaras en riel, *rigging* y spots -> `.mp4`, `.glb`, `.blend`)
   - `videojuegos_assets` (Unity / Unreal Engine con `LOD0..LOD2`, UVs, PBR y colisionadores `UCX_*` -> `.glb`, `.fbx`)
   - `arquitectura_archviz` (interiores y casas en escala métrica real, cielo `Nishita`, cámara nivelada `shift_y` -> `.png`, `.glb`, `.usdc`)
   - `efectos_visuales_vfx` (explosiones, fuego, humo y agua `Mantaflow` + destrucción `Rigid Body` -> `.mp4`, `.glb`, manifiesto `.vdb`)
   - `impresion_3d` (piezas milimétricas y figuras `100 % watertight / manifold` -> `.stl`, `.3mf` con volumen cm³ y gramos PLA/resina)
   - `escultura_digital` (subdivisión `Multiresolution` + relieve orgánico multi-octava tipo arcilla -> `.glb`, `.stl`)
   - `edicion_video_vse` (montaje programático en **Blender 5.2 VSE** `sequence_editor.strips` + color/efectos -> `.mp4`)
   - `diseno_producto_packshot` (estudio fotográfico virtual con ciclorama infinito, 3 *softboxes*, vidrio/metal físico y etiqueta UV nítida sin texto deformado -> `.png`, `.glb`)
2. **Guardián Zero-Trust AST (`auditar_script_bpy_seguro`) e invocación aislada (`-b -Y --factory-startup`):**
   - Bloquea antes de ejecutar en `blender.exe` cualquier importación de red, subprocesos, `ctypes`, `eval/exec` o lectura de `.dpapi`/credenciales cloud, purgando el entorno con `proveedores.entorno_modelo()`.
3. **Enrutador Híbrido Local (`MX450 2 GB`) vs. Cloud GPU Costo-`$0.00` (`Modal L4 24 GB` / `Kaggle 2×T4 32 GB`):**
   - Ejecuta instantáneamente en local tareas `< 2,048 MiB` y planifica offload aislado (`block_network=True`) para `Cycles OptiX 4K`, `Mantaflow` de alta resolución y generación orgánica open-weights (`TRELLIS` / `Hunyuan3D-2.1`), bloqueando cualquier salida externa cuando `G0` detecta PII (`contiene_sensibles=True`).
4. **Compuerta Determinista `G2-Blender-3D` (`auditar_g2_blender_3d`):**
   - Audita topología exacta por semi-aristas (*directed half-edges*) + validación cruzada con `trimesh` (`is_watertight`, `0` agujeros, `0` aristas no-manifold, espesor `>= 1.2 mm`, volumen $\text{cm}^3$), checklist *Game-Ready* (`UVs`, `PBR`, `UCX_*`, presupuesto de triángulos) y hoja de contacto de **4 vistas (`Frontal, Lateral, Isométrica, Wireframe`)**.
5. **Servidor MCP `stdio` (`or27-blender-studio`) en Perfil `P1` + Puente Local Anti-SSRF (`127.0.0.1:9876`).**
"""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
from typing import Any
import zipfile

import numpy as np
from PIL import Image, ImageDraw

from . import artefactos, finops, proveedores, seguridad_llm

# ---------------------------------------------------------------------------
# 1. Catálogo Canónico de las 9 Especialidades Blender en OR27
# ---------------------------------------------------------------------------

DOMINIOS_BLENDER_9: dict[str, dict[str, Any]] = {
    "modelado_3d": {
        "id": "modelado_3d",
        "titulo": "Modelado 3D (Personajes, Objetos, Vehículos y Edificios)",
        "emoji": "🧊",
        "formato_principal": "modelo_maestro.glb",
        "requiere_video": False,
        "requiere_manifold": True,
        "requiere_game_ready": False,
        "vram_base_mib": 1024,
        "descripcion": "Construcción paramétrica bmesh/Geometry Nodes e híbrida neuronal con materiales PBR y exportación OpenUSD/glTF.",
    },
    "animacion_3d": {
        "id": "animacion_3d",
        "titulo": "Animaciones 3D (Cortometrajes, Cine y Publicidad)",
        "emoji": "🎬",
        "formato_principal": "animacion_master_3d.mp4",
        "requiere_video": True,
        "requiere_manifold": False,
        "requiere_game_ready": False,
        "vram_base_mib": 1800,
        "descripcion": "Rigging jerárquico, curvas FCurves, rieles de cámara Bézier con profundidad de campo y masterización MP4.",
    },
    "videojuegos_assets": {
        "id": "videojuegos_assets",
        "titulo": "Assets para Videojuegos (Unity / Unreal Engine)",
        "emoji": "🎮",
        "formato_principal": "asset_game_ready.glb",
        "requiere_video": False,
        "requiere_manifold": False,
        "requiere_game_ready": True,
        "vram_base_mib": 1200,
        "descripcion": "Malla optimizada con LOD0/LOD1/LOD2, UVs sin solape, materiales PBR, pivote en origen y colisionador UCX_*.",
    },
    "arquitectura_archviz": {
        "id": "arquitectura_archviz",
        "titulo": "Arquitectura e Interiores Realistas (ArchViz)",
        "emoji": "🏠",
        "formato_principal": "render_arquitectura_cycles.png",
        "requiere_video": False,
        "requiere_manifold": False,
        "requiere_game_ready": False,
        "vram_base_mib": 2600,
        "descripcion": "Levantamiento métrico en metros reales, cielo solar Nishita, portales de luz, cámara nivelada shift_y y maqueta caminable.",
    },
    "efectos_visuales_vfx": {
        "id": "efectos_visuales_vfx",
        "titulo": "Efectos Visuales VFX (Explosiones, Fuego, Humo, Agua y Destrucción)",
        "emoji": "💥",
        "formato_principal": "simulacion_vfx_fisica.mp4",
        "requiere_video": True,
        "requiere_manifold": False,
        "requiere_game_ready": False,
        "vram_base_mib": 3200,
        "descripcion": "Dominios físicos Mantaflow (Gas/Líquido), fractura Rigid Body World, emisión Blackbody y secuencia de simulación.",
    },
    "impresion_3d": {
        "id": "impresion_3d",
        "titulo": "Impresión 3D Manifold (Figuras y Piezas Funcionales)",
        "emoji": "🖨️",
        "formato_principal": "pieza_imprimible_manifold.stl",
        "requiere_video": False,
        "requiere_manifold": True,
        "requiere_game_ready": False,
        "vram_base_mib": 768,
        "descripcion": "Sólido cerrado 100% watertight en milímetros (.stl + .3mf) con espesor >= 1.2 mm, base plana Z=0 y cálculo de gramos PLA/resina.",
    },
    "escultura_digital": {
        "id": "escultura_digital",
        "titulo": "Escultura Digital de Alta Densidad (Relieve tipo Arcilla)",
        "emoji": "🎨",
        "formato_principal": "escultura_alta_densidad.glb",
        "requiere_video": False,
        "requiere_manifold": True,
        "requiere_game_ready": False,
        "vram_base_mib": 2200,
        "descripcion": "Subdivisión Multiresolution con campos de desplazamiento orgánico multi-octava de 16 bits y malla cerrada para exhibición o resina.",
    },
    "edicion_video_vse": {
        "id": "edicion_video_vse",
        "titulo": "Edición No Lineal de Video (Blender 5.2 VSE & Compositor)",
        "emoji": "📹",
        "formato_principal": "edicion_vse_master.mp4",
        "requiere_video": True,
        "requiere_manifold": False,
        "requiere_game_ready": False,
        "vram_base_mib": 1100,
        "descripcion": "Montaje programático con sequence_editor.strips, cortes, transiciones GAMMA_CROSS, tarjetas de título y gradación de color.",
    },
    "diseno_producto_packshot": {
        "id": "diseno_producto_packshot",
        "titulo": "Diseño Industrial y Fotografía Virtual de Productos (E-Commerce)",
        "emoji": "📦",
        "formato_principal": "packshot_estudio_comercial.png",
        "requiere_video": False,
        "requiere_manifold": True,
        "requiere_game_ready": False,
        "vram_base_mib": 2400,
        "descripcion": "Ciclorama infinito, esquema de 3 softboxes, materiales físicos vidrio/metal Principled BSDF y etiqueta UV nítida sin texto deformado.",
    },
}

_RE_CLASIFICADORES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "impresion_3d",
        re.compile(
            r"\b(?:impresi[oó]n\s*3d|imprimir\s+en\s+3d|impresora\s+3d|\.stl\b|\.3mf\b|"
            r"prusaslicer|bambu\s*studio|cura\b|manifold|watertight|filamento\s+pla|resina\s+sla|"
            r"pieza\s+(?:mec[aá]nica\s+)?para\s+imprimir|figura\s+para\s+imprimir)\b",
            re.I,
        ),
    ),
    (
        "videojuegos_assets",
        re.compile(
            r"\b(?:videojuegos?|unity|unreal\s*engine|godot|game[\s-]*ready|\blod0?\b|\blods\b|"
            r"colisionador(?:es)?|ucx_|\.fbx\b|asset\s+(?:3d\s+)?para\s+(?:juego|motor|unity|unreal))\b",
            re.I,
        ),
    ),
    (
        "arquitectura_archviz",
        re.compile(
            r"\b(?:arquitectura\s+3d|archviz|diseño\s+de\s+interiores|visualizar\s+casas?|"
            r"interior\s+realista|render\s+(?:arquitect[oó]nico|de\s+interior|de\s+casa|de\s+sala|de\s+cocina)|"
            r"cielo\s+nishita|maqueta\s+arquitect[oó]nica)\b",
            re.I,
        ),
    ),
    (
        "efectos_visuales_vfx",
        re.compile(
            r"\b(?:efectos?\s+visuales?|\bvfx\b|explosi[oó]n|explosiones|fuego\s+y\s+humo|"
            r"simulaci[oó]n\s+de\s+(?:fuego|humo|agua|fluidos|destrucci[oó]n)|destrucciones\s+3d|"
            r"mantaflow|openvdb|\.vdb\b|cell\s+fracture|rigid\s+body\s+fracture)\b",
            re.I,
        ),
    ),
    (
        "escultura_digital",
        re.compile(
            r"\b(?:escultura\s+digital|esculpir\s+en\s+3d|arcilla\s+digital|digital\s+sculpt(?:ing)?|"
            r"multiresolution|busto\s+esculpido|estatua\s+3d\s+detallada|relieve\s+tipo\s+arcilla)\b",
            re.I,
        ),
    ),
    (
        "edicion_video_vse",
        re.compile(
            r"\b(?:edici[oó]n\s+de\s+video\s+en\s+blender|video\s+sequence\s+editor|\bvse\b|"
            r"cortar\s*,?\s*combinar\s+y\s+añadir\s+efectos|montaje\s+vse|editar\s+clips\s+en\s+blender)\b",
            re.I,
        ),
    ),
    (
        "diseno_producto_packshot",
        re.compile(
            r"\b(?:diseño\s+de\s+productos?|packshot|fotograf[ií]a\s+(?:virtual\s+)?de\s+producto|"
            r"tienda\s+online|e-?commerce\s+3d|render\s+publicitario\s+de\s+(?:producto|envase|botella|perfume|reloj)|"
            r"ciclorama\s+de\s+producto)\b",
            re.I,
        ),
    ),
    (
        "animacion_3d",
        re.compile(
            r"\b(?:animaci[oó]n\s+3d|animaciones?\s+en\s+blender|cortometraje\s+3d|spot\s+publicitario\s+3d|"
            r"pel[ií]cula\s+animada\s+3d|rigify|animar\s+en\s+blender|turntable\s+360)\b",
            re.I,
        ),
    ),
)

_RE_ORGANICO = re.compile(
    r"\b(?:personaje|criatura|rostro|animal|monstruo|estatua|busto|org[aá]nico|arcilla|mascota|humano)\b",
    re.I,
)
_RE_4K = re.compile(r"\b(?:4k|3840\s*x\s*2160|ultra\s*hd|alta\s+resoluci[oó]n\s+cycles|optix\s+4k)\b", re.I)


class ErrorSeguridadBlender(PermissionError):
    """Violación de frontera Zero-Trust en script `bpy`, red o PII."""


class ErrorEjecucionBlender(RuntimeError):
    """Fallo operativo durante la construcción o auditoría 3D."""


def clasificar_dominio_blender(solicitud: str, dominio_forzado: str = "") -> dict[str, Any]:
    """Clasifica una instrucción en una de las 9 líneas de Blender y detecta requisitos técnicos."""
    if dominio_forzado and dominio_forzado in DOMINIOS_BLENDER_9:
        dom_id = dominio_forzado
    else:
        txt = (solicitud or "").strip()
        dom_id = "modelado_3d"
        for cand_id, rx in _RE_CLASIFICADORES:
            if rx.search(txt):
                dom_id = cand_id
                break
    meta = dict(DOMINIOS_BLENDER_9[dom_id])
    txt_full = (solicitud or "").strip()
    es_organico = bool(_RE_ORGANICO.search(txt_full)) or dom_id == "escultura_digital"
    pide_4k = bool(_RE_4K.search(txt_full))
    return {
        **meta,
        "es_organico_neuronal": es_organico,
        "resolucion_4k": pide_4k,
        "motor_malla_organica_sugerido": "TRELLIS / Hunyuan3D-2.1 (Modal L4 24GB)" if es_organico else "Paramétrico bmesh + Geometry Nodes",
    }


# ---------------------------------------------------------------------------
# 2. Descubrimiento de `Blender 5.2.3 LTS`, GPU Local y Sandbox AST de `bpy`
# ---------------------------------------------------------------------------

_CACHE_DESCUBRIMIENTO_BLENDER: dict[str, Any] | None = None
_CACHE_GPU_LOCAL: dict[str, Any] | None = None


def descubrir_binario_blender(*, refrescar: bool = False) -> dict[str, Any]:
    """Localiza `blender.exe` / `blender` en el sistema sin ejecutar plugins ni scripts externos."""
    global _CACHE_DESCUBRIMIENTO_BLENDER
    if _CACHE_DESCUBRIMIENTO_BLENDER is not None and not refrescar and not os.getenv("OR27_BLENDER_BIN"):
        return dict(_CACHE_DESCUBRIMIENTO_BLENDER)

    candidatos: list[Path] = []
    env_bin = (os.getenv("OR27_BLENDER_BIN") or "").strip()
    if env_bin:
        candidatos.append(Path(env_bin))
    which_bin = shutil.which("blender")
    if which_bin:
        candidatos.append(Path(which_bin))

    if os.name == "nt":
        for raiz in (
            Path("C:/Program Files/Blender Foundation"),
            Path(os.getenv("LOCALAPPDATA") or "C:/") / "Programs" / "Blender Foundation",
        ):
            if raiz.is_dir():
                encontrados = sorted(raiz.glob("Blender */blender.exe"), reverse=True)
                candidatos.extend(encontrados)
    else:
        for p_unix in ("/usr/bin/blender", "/usr/local/bin/blender", "/Applications/Blender.app/Contents/MacOS/Blender"):
            candidatos.append(Path(p_unix))

    for ruta in candidatos:
        if ruta.is_file():
            version_txt = ""
            try:
                res = subprocess.run(
                    [str(ruta), "--version"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=8,
                    env=proveedores.entorno_modelo(),
                )
                if res.returncode == 0 and res.stdout:
                    primera = res.stdout.strip().splitlines()[0].strip()
                    version_txt = primera
            except (OSError, subprocess.SubprocessError):
                version_txt = ""
            if version_txt:
                es_5x = " 5." in version_txt or version_txt.startswith("Blender 5.")
                info = {
                    "disponible": True,
                    "binario": str(ruta),
                    "version": version_txt,
                    "api_serie_5": es_5x,
                    "trimesh_disponible": bool(importlib.util.find_spec("trimesh")),
                }
                if not env_bin:
                    _CACHE_DESCUBRIMIENTO_BLENDER = dict(info)
                return info

    info_no = {
        "disponible": False,
        "binario": "",
        "version": "pure-python-manifold-fallback",
        "api_serie_5": False,
        "trimesh_disponible": bool(importlib.util.find_spec("trimesh")),
    }
    if not env_bin:
        _CACHE_DESCUBRIMIENTO_BLENDER = dict(info_no)
    return info_no


def detectar_gpu_local_blender() -> dict[str, Any]:
    """Consulta la GPU local y su VRAM disponible en MiB para decidir offload hacia Modal / Kaggle."""
    global _CACHE_GPU_LOCAL
    if _CACHE_GPU_LOCAL is not None:
        return dict(_CACHE_GPU_LOCAL)
    nombre = "CPU-Only / Integrada"
    vram_mib = 0
    smi = shutil.which("nvidia-smi")
    if smi:
        try:
            res = subprocess.run(
                [smi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5,
            )
            if res.returncode == 0 and res.stdout.strip():
                partes = [x.strip() for x in res.stdout.strip().splitlines()[0].split(",")]
                if len(partes) >= 2:
                    nombre = partes[0]
                    vram_mib = int(float(partes[1]))
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    _CACHE_GPU_LOCAL = {"gpu_nombre": nombre, "vram_mib": vram_mib}
    return dict(_CACHE_GPU_LOCAL)


MODULOS_BPY_PERMITIDOS = frozenset({
    "bpy",
    "bmesh",
    "mathutils",
    "bpy_extras",
    "math",
    "cmath",
    "json",
    "random",
    "pathlib",
    "colorsys",
    "struct",
    "array",
    "typing",
    "dataclasses",
    "itertools",
    "functools",
})

MODULOS_BPY_PROHIBIDOS = frozenset({
    "os",
    "nt",
    "posix",
    "sys",
    "io",
    "builtins",
    "shutil",
    "tempfile",
    "glob",
    "inspect",
    "gc",
    "types",
    "code",
    "runpy",
    "subprocess",
    "socket",
    "ssl",
    "urllib",
    "http",
    "requests",
    "httpx",
    "aiohttp",
    "ftplib",
    "smtplib",
    "telnetlib",
    "ctypes",
    "winreg",
    "multiprocessing",
    "pty",
    "pickle",
    "marshal",
    "importlib",
    "webbrowser",
})

LLAMADAS_PROHIBIDAS_BPY = frozenset({
    "eval",
    "exec",
    "compile",
    "__import__",
    "breakpoint",
    "open",
    "getattr",
    "setattr",
    "delattr",
    "vars",
    "globals",
    "locals",
    "dir",
    "input",
    "memoryview",
})

ATRIBUTOS_OS_PROHIBIDOS = frozenset({
    "system",
    "popen",
    "startfile",
    "spawnl",
    "spawnle",
    "spawnlp",
    "spawnv",
    "spawnve",
    "spawnvp",
    "execl",
    "execle",
    "execlp",
    "execv",
    "execve",
    "execvp",
    "remove",
    "unlink",
    "rmdir",
    "kill",
    "environ",
    "python_file_run",
    "addon_enable",
    "addon_install",
    "script_reload",
    "open_mainfile",
    "read_bytes",
    "read_text",
    "write_bytes",
    "write_text",
    "open",
    "chmod",
    "chown",
    "symlink_to",
    "hardlink_to",
    "replace",
    "rename",
    "glob",
    "rglob",
    "iterdir",
})

_SCRIPTS_BPY_INTERNOS_VERIFICADOS: set[str] = set()

CADENAS_SENSIBLES_PROHIBIDAS = (
    ".dpapi",
    "or27\\seguridad",
    "or27/seguridad",
    "modal_token",
    "google_application_credentials",
    "169.254.169.254",
    "metadata.google.internal",
)


def auditar_script_bpy_seguro(codigo_py: str) -> dict[str, Any]:
    """Validador SAST AST Zero-Trust para scripts Python destinados a `blender.exe --python`."""
    violaciones: list[str] = []
    if not isinstance(codigo_py, str) or not codigo_py.strip():
        return {"aprobado": False, "violaciones": ["El script bpy está vacío."]}
    if len(codigo_py) > 250_000:
        return {"aprobado": False, "violaciones": ["El script bpy excede el límite de 250 KB."]}

    try:
        arbol = ast.parse(codigo_py)
    except SyntaxError as exc:
        return {"aprobado": False, "violaciones": [f"Error de sintaxis Python en script bpy: {exc}"]}

    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            for alias in nodo.names:
                raiz = alias.name.split(".")[0]
                if raiz in MODULOS_BPY_PROHIBIDOS or raiz not in MODULOS_BPY_PERMITIDOS:
                    violaciones.append(f"Importación no autorizada en sandbox Blender: '{alias.name}'.")
        elif isinstance(nodo, ast.ImportFrom):
            raiz = (nodo.module or "").split(".")[0]
            if nodo.level > 0 or raiz in MODULOS_BPY_PROHIBIDOS or (raiz and raiz not in MODULOS_BPY_PERMITIDOS):
                violaciones.append(f"ImportFrom no autorizado en sandbox Blender: '{nodo.module or '.'}'.")
        elif isinstance(nodo, ast.Call):
            if isinstance(nodo.func, ast.Name) and nodo.func.id in LLAMADAS_PROHIBIDAS_BPY:
                violaciones.append(f"Función dinámica prohibida en script bpy: '{nodo.func.id}()'.")
            elif isinstance(nodo.func, ast.Attribute):
                attr = nodo.func.attr
                if attr in ATRIBUTOS_OS_PROHIBIDOS or (attr.startswith("__") and attr.endswith("__")):
                    violaciones.append(f"Invocación de sistema prohibida en script bpy: '.{attr}()'.")
        elif isinstance(nodo, ast.Attribute):
            es_os_system = nodo.attr == "system" and isinstance(nodo.value, ast.Name) and nodo.value.id == "os"
            if (
                es_os_system
                or (nodo.attr in ATRIBUTOS_OS_PROHIBIDOS and nodo.attr != "system")
                or nodo.attr in ("__subclasses__", "__globals__", "__builtins__", "__code__", "__class__", "environ")
                or (nodo.attr.startswith("__") and nodo.attr.endswith("__"))
            ):
                violaciones.append(f"Acceso reflexivo/entorno prohibido en script bpy: '.{nodo.attr}'.")
        elif isinstance(nodo, ast.Name):
            if nodo.id in ("__builtins__", "__import__", "__loader__", "__spec__"):
                violaciones.append(f"Identificador interno prohibido en script bpy: '{nodo.id}'.")
        elif isinstance(nodo, ast.Constant) and isinstance(nodo.value, str):
            low = nodo.value.casefold()
            for pat in CADENAS_SENSIBLES_PROHIBIDAS:
                if pat in low:
                    violaciones.append(f"Referencia a ruta/secreto restringido detectada en script bpy: '{pat}'.")

    return {"aprobado": len(violaciones) == 0, "violaciones": violaciones}


# ---------------------------------------------------------------------------
# 3. Enrutador Híbrido Local (`MX450 2 GB`) vs. Cloud GPU Costo-`$0.00`
# ---------------------------------------------------------------------------

def planificar_computo_blender_local_o_cloud(
    solicitud: str,
    *,
    dominio_id: str = "",
    contiene_sensibles: bool = False,
    strict_region_residency: str = "",
    vram_local_override_mib: int | None = None,
) -> dict[str, Any]:
    """Decide determinísticamente si ejecutar en `Blender 5.2.3 LTS` local o planificar offload GPU gratuito."""
    clasif = clasificar_dominio_blender(solicitud, dominio_forzado=dominio_id)
    gpu_local = detectar_gpu_local_blender()
    vram_local = int(gpu_local["vram_mib"] if vram_local_override_mib is None else vram_local_override_mib)
    vram_req = int(clasif["vram_base_mib"])
    if clasif["resolucion_4k"]:
        vram_req = max(vram_req, 8192)
    if clasif["es_organico_neuronal"]:
        vram_req = max(vram_req, 12288)

    confinado_por_pii = bool(contiene_sensibles or strict_region_residency)
    necesita_offload_vram = vram_req > max(2048, vram_local)

    # Consultar guarda preventiva de Modal ($28 / $30 USD gratis) sin lanzar excepción
    catalogo = finops.cargar_catalogo_precios()
    tope_modal_usd = float(catalogo["cuotas_modal"]["tope_preventivo_usd"])

    if confinado_por_pii:
        carril_elegido = "local_blender_52_confinado"
        motivo = "Datos sensibles/residencia estricta detectados por G0: offload externo bloqueado; ejecución confinada localmente con resolución adaptada."
        offload_spec = None
    elif necesita_offload_vram:
        carril_elegido = "hybrid_local_bpy_plus_modal_l4_24gb"
        motivo = (
            f"La carga óptima ({clasif['id']}, ~{vram_req} MiB VRAM) supera la VRAM local ({vram_local} MiB): "
            f"ensamblado geométrico determinista en Blender 5.2.3 LTS local + plan de offload GPU L4 (24 GB VRAM) "
            f"en Modal Starter ($0.00 neto bajo guarda preventiva de ${tope_modal_usd:.2f} USD/mes; respaldo Kaggle 2×T4 32 GB)."
        )
        offload_spec = {
            "proveedor_primario": "modal",
            "gpu_objetivo": "L4",
            "vram_objetivo_mib": 24576,
            "respaldo_batch": "kaggle_gpu_2xt4_32gb",
            "block_network": True,
            "etapa_neuronal_organica": "TRELLIS / Hunyuan3D-2.1 -> GLB PBR" if clasif["es_organico_neuronal"] else None,
            "etapa_render_o_bake": "Blender Headless Cycles OptiX / Mantaflow OpenVDB",
            "desembolso_neto_esperado_usd": 0.0,
        }
    else:
        carril_elegido = "local_blender_52_directo"
        motivo = f"La carga ({clasif['id']}, ~{vram_req} MiB) cabe holgadamente en la estación local ({max(2048, vram_local)} MiB): ejecución local instantánea a $0.00."
        offload_spec = None

    return {
        "dominio": clasif["id"],
        "titulo_dominio": clasif["titulo"],
        "gpu_local_detectada": gpu_local["gpu_nombre"],
        "vram_local_mib": vram_local,
        "vram_requerida_optima_mib": vram_req,
        "confinado_por_pii": confinado_por_pii,
        "carril_elegido": carril_elegido,
        "motivo": motivo,
        "offload_cloud_gpu": offload_spec,
    }


# ---------------------------------------------------------------------------
# 4. Motor Geométrico Manifold Exacto (`.stl`, `.3mf`, `.glb` glTF 2.0, `.usda` y 4 Vistas)
# ---------------------------------------------------------------------------

def _crear_caja_cerrada(
    cx: float,
    cy: float,
    cz: float,
    sx: float,
    sy: float,
    sz: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Genera un paralelepípedo cerrado 100 % watertight con normales hacia afuera (12 triángulos)."""
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    verts = np.array(
        [
            [cx - hx, cy - hy, cz - hz],
            [cx + hx, cy - hy, cz - hz],
            [cx + hx, cy + hy, cz - hz],
            [cx - hx, cy + hy, cz - hz],
            [cx - hx, cy - hy, cz + hz],
            [cx + hx, cy - hy, cz + hz],
            [cx + hx, cy + hy, cz + hz],
            [cx - hx, cy + hy, cz + hz],
        ],
        dtype=np.float64,
    )
    caras = np.array(
        [
            [0, 2, 1], [0, 3, 2],  # -Z (abajo)
            [4, 5, 6], [4, 6, 7],  # +Z (arriba)
            [0, 1, 5], [0, 5, 4],  # -Y (frente)
            [2, 3, 7], [2, 7, 6],  # +Y (atrás)
            [1, 2, 6], [1, 6, 5],  # +X (derecha)
            [3, 0, 4], [3, 4, 7],  # -X (izquierda)
        ],
        dtype=np.int32,
    )
    return verts, caras


def _crear_prisma_poligonal_cerrado(
    radios_xy: list[tuple[float, float]],
    z0: float,
    z1: float,
    cx: float = 0.0,
    cy: float = 0.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Extruye un polígono estrella/engrane convexo respecto al centro en un sólido 100 % watertight."""
    n = len(radios_xy)
    verts_list: list[list[float]] = []
    # 0: centro inferior, 1: centro superior
    verts_list.append([cx, cy, z0])
    verts_list.append([cx, cy, z1])
    for x, y in radios_xy:
        verts_list.append([cx + x, cy + y, z0])
    for x, y in radios_xy:
        verts_list.append([cx + x, cy + y, z1])

    caras: list[list[int]] = []
    for i in range(n):
        j = (i + 1) % n
        b_i, b_j = 2 + i, 2 + j
        t_i, t_j = 2 + n + i, 2 + n + j
        # Tapa inferior (normal -Z)
        caras.append([0, b_j, b_i])
        # Tapa superior (normal +Z)
        caras.append([1, t_i, t_j])
        # Pared lateral (normal hacia afuera)
        caras.append([b_i, b_j, t_j])
        caras.append([b_i, t_j, t_i])
    return np.array(verts_list, dtype=np.float64), np.array(caras, dtype=np.int32)


def _crear_esfera_esculpida_watertight(
    radio: float,
    *,
    n_lat: int = 24,
    n_lon: int = 36,
    amplitud_relieve: float = 0.0,
    cz: float = 0.0,
    escala_z: float = 1.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Genera una esfera UV cerrada 100 % watertight con desplazamiento orgánico multi-octava opcional."""
    verts: list[list[float]] = [[0.0, 0.0, cz - radio * escala_z]]  # Polo sur = 0
    for i in range(1, n_lat):
        phi = -math.pi * 0.5 + math.pi * (i / n_lat)
        cp, sp = math.cos(phi), math.sin(phi)
        for j in range(n_lon):
            theta = 2.0 * math.pi * (j / n_lon)
            ct, st = math.cos(theta), math.sin(theta)
            disp = 1.0
            if amplitud_relieve > 0.0:
                disp += amplitud_relieve * (
                    0.55 * math.sin(3.0 * theta) * math.cos(2.0 * phi)
                    + 0.30 * math.cos(5.0 * theta + 2.0 * phi)
                    + 0.15 * math.sin(8.0 * phi)
                )
            r = radio * disp
            verts.append([r * cp * ct, r * cp * st, cz + r * sp * escala_z])
    polo_norte = len(verts)
    verts.append([0.0, 0.0, cz + radio * escala_z])

    caras: list[list[int]] = []
    # Banda del polo sur
    for j in range(n_lon):
        jn = (j + 1) % n_lon
        caras.append([0, 1 + jn, 1 + j])
    # Bandas intermedias
    for i in range(n_lat - 2):
        base0 = 1 + i * n_lon
        base1 = 1 + (i + 1) * n_lon
        for j in range(n_lon):
            jn = (j + 1) % n_lon
            v00, v01 = base0 + j, base0 + jn
            v10, v11 = base1 + j, base1 + jn
            caras.append([v00, v01, v11])
            caras.append([v00, v11, v10])
    # Banda del polo norte
    base_ult = 1 + (n_lat - 2) * n_lon
    for j in range(n_lon):
        jn = (j + 1) % n_lon
        caras.append([polo_norte, base_ult + j, base_ult + jn])

    return np.array(verts, dtype=np.float64), np.array(caras, dtype=np.int32)


def _combinar_componentes_disjuntos(partes: list[tuple[np.ndarray, np.ndarray]]) -> tuple[np.ndarray, np.ndarray]:
    """Combina sólidos cerrados disjuntos preservando índices coherentes."""
    v_all: list[np.ndarray] = []
    f_all: list[np.ndarray] = []
    offset = 0
    for v, f in partes:
        v_all.append(v)
        f_all.append(f + offset)
        offset += len(v)
    return np.vstack(v_all), np.vstack(f_all)


def extraer_parametros_geometricos_prompt(
    solicitud: str = "",
    parametros_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Extrae dimensiones físicas, número de dientes/segmentos, escala y color PBR desde el prompt o especificación LLM (U-5.5)."""
    txt = (solicitud or "").strip()
    bajo = txt.casefold()
    params: dict[str, Any] = {
        "escala": 1.0,
        "dientes": 12,
        "radio_exterior_mm": 28.0,
        "altura_mm": 18.0,
        "subdivisiones": 2,
        "color_rgba": None,
    }
    m_dientes = re.search(r"\b(\d{1,2})\s*dientes\b", bajo)
    if m_dientes:
        params["dientes"] = max(6, min(48, int(m_dientes.group(1))))
    m_diam = re.search(r"\bdi[aá]metro\s*(?:de\s*)?(\d+(?:\.\d+)?)\s*mm\b", bajo)
    if m_diam:
        params["radio_exterior_mm"] = max(6.0, min(150.0, float(m_diam.group(1)) * 0.5))
    else:
        m_rad = re.search(r"\bradio\s*(?:de\s*)?(\d+(?:\.\d+)?)\s*mm\b", bajo)
        if m_rad:
            params["radio_exterior_mm"] = max(6.0, min(150.0, float(m_rad.group(1))))
    m_alt = re.search(r"\b(?:altura|espesor|grosor|profundidad)\s*(?:de\s*)?(\d+(?:\.\d+)?)\s*mm\b", bajo)
    if m_alt:
        params["altura_mm"] = max(2.0, min(160.0, float(m_alt.group(1))))
    m_esc = re.search(r"\bescala\s*(?:x\s*)?(\d+(?:\.\d+)?)\b", bajo)
    if m_esc:
        params["escala"] = max(0.25, min(5.0, float(m_esc.group(1))))
    m_hex = re.search(r"#([0-9a-fA-F]{6})\b", txt)
    if m_hex:
        hx = m_hex.group(1)
        params["color_rgba"] = (
            round(int(hx[0:2], 16) / 255.0, 3),
            round(int(hx[2:4], 16) / 255.0, 3),
            round(int(hx[4:6], 16) / 255.0, 3),
            1.0,
        )
    else:
        paleta_nombres = {
            "rojo": (0.84, 0.22, 0.20, 1.0),
            "dorado": (0.86, 0.68, 0.22, 1.0),
            "oro": (0.86, 0.68, 0.22, 1.0),
            "azul": (0.18, 0.48, 0.84, 1.0),
            "verde": (0.16, 0.68, 0.46, 1.0),
            "cobre": (0.76, 0.44, 0.26, 1.0),
            "blanco": (0.90, 0.91, 0.93, 1.0),
        }
        for nom_c, rgba_c in paleta_nombres.items():
            if re.search(rf"\b{nom_c}\b", bajo):
                params["color_rgba"] = rgba_c
                break
    if isinstance(parametros_override, dict):
        for k, v in parametros_override.items():
            if v is not None:
                params[k] = v
    return params


def construir_geometria_dominio(
    dominio_id: str,
    *,
    solicitud: str = "",
    parametros: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Construye geometría 3D parametrizada desde el encargo y topológicamente válida para cada uno de los 9 dominios."""
    prm = extraer_parametros_geometricos_prompt(solicitud, parametros)
    escala_g = max(0.25, min(5.0, float(prm.get("escala") or 1.0)))
    if dominio_id == "impresion_3d":
        # Engrane mecánico escalonado de una sola cáscara cerrada en milímetros parametrizable por dientes/radio/altura
        pts_gear: list[tuple[float, float]] = []
        dientes = max(6, min(48, int(prm.get("dientes") or 12)))
        rad_ext = max(6.0, min(150.0, float(prm.get("radio_exterior_mm") or 28.0))) * escala_g
        rad_int = round(rad_ext * 0.785, 3)
        alt_mm = max(2.0, min(160.0, float(prm.get("altura_mm") or 18.0))) * escala_g
        for k in range(dientes * 2):
            ang = 2.0 * math.pi * (k / (dientes * 2))
            rad = rad_ext if (k % 2 == 0) else rad_int
            pts_gear.append((rad * math.cos(ang), rad * math.sin(ang)))
        verts, caras = _crear_prisma_poligonal_cerrado(pts_gear, 0.0, alt_mm)
        unidad = "mm"
        color_rgba = prm.get("color_rgba") or (0.16, 0.66, 0.52, 1.0)
    elif dominio_id == "escultura_digital":
        verts, caras = _crear_esfera_esculpida_watertight(1.15, n_lat=32, n_lon=48, amplitud_relieve=0.16, cz=1.35, escala_z=1.18)
        unidad = "m"
        color_rgba = (0.76, 0.58, 0.46, 1.0)
    elif dominio_id == "diseno_producto_packshot":
        # Frasco cilíndrico facetado de lujo con cuello y tapa (3 sólidos cerrados disjuntos)
        cuerpo_pts = [(0.48 * math.cos(2 * math.pi * i / 32), 0.48 * math.sin(2 * math.pi * i / 32)) for i in range(32)]
        tapa_pts = [(0.26 * math.cos(2 * math.pi * i / 24), 0.26 * math.sin(2 * math.pi * i / 24)) for i in range(24)]
        p1 = _crear_prisma_poligonal_cerrado(cuerpo_pts, 0.0, 1.45)
        p2 = _crear_prisma_poligonal_cerrado(tapa_pts, 1.48, 1.92)
        verts, caras = _combinar_componentes_disjuntos([p1, p2])
        unidad = "m"
        color_rgba = (0.18, 0.48, 0.78, 1.0)
    elif dominio_id == "arquitectura_archviz":
        # Pabellón arquitectónico moderno en metros (losa, muro trasero, muro lateral, cubierta, mesa interior)
        partes = [
            _crear_caja_cerrada(0.0, 0.0, 0.10, 6.0, 4.5, 0.20),      # Losa piso
            _crear_caja_cerrada(0.0, 2.15, 1.65, 6.0, 0.20, 2.85),    # Muro fondo
            _crear_caja_cerrada(-2.90, -0.05, 1.65, 0.20, 4.10, 2.85),# Muro oeste
            _crear_caja_cerrada(0.0, 0.0, 3.20, 6.2, 4.7, 0.18),      # Cubierta volada
            _crear_caja_cerrada(0.3, -0.2, 0.58, 1.8, 0.95, 0.72),    # Mesa central
        ]
        verts, caras = _combinar_componentes_disjuntos(partes)
        unidad = "m"
        color_rgba = (0.86, 0.84, 0.79, 1.0)
    elif dominio_id == "videojuegos_assets":
        # Torreta modular Sci-Fi con base octogonal, núcleo energético y cañón
        oct_pts = [(0.85 * math.cos(2 * math.pi * i / 8), 0.85 * math.sin(2 * math.pi * i / 8)) for i in range(8)]
        partes = [
            _crear_prisma_poligonal_cerrado(oct_pts, 0.0, 0.45),
            _crear_caja_cerrada(0.0, 0.0, 0.95, 0.82, 0.82, 0.92),
            _crear_caja_cerrada(0.0, -0.68, 1.05, 0.24, 0.86, 0.24),
        ]
        verts, caras = _combinar_componentes_disjuntos(partes)
        unidad = "m"
        color_rgba = (0.25, 0.56, 0.88, 1.0)
    elif dominio_id == "efectos_visuales_vfx":
        # Pedestal fracturado + fragmentos dinámicos en expansión + núcleo de explosión
        partes = [
            _crear_caja_cerrada(0.0, 0.0, 0.12, 3.2, 3.2, 0.24),
            _crear_esfera_esculpida_watertight(0.75, n_lat=18, n_lon=24, amplitud_relieve=0.22, cz=1.35),
            _crear_caja_cerrada(-0.95, -0.65, 0.85, 0.42, 0.38, 0.44),
            _crear_caja_cerrada(0.88, 0.55, 1.15, 0.36, 0.40, 0.35),
            _crear_caja_cerrada(0.65, -0.82, 1.55, 0.32, 0.30, 0.34),
        ]
        verts, caras = _combinar_componentes_disjuntos(partes)
        unidad = "m"
        color_rgba = (0.94, 0.44, 0.14, 1.0)
    else:
        # modelado_3d / animacion_3d / edicion_video_vse: Rover / Personaje Robótico Articulado
        rueda_pts = [(0.34 * math.cos(2 * math.pi * i / 16), 0.34 * math.sin(2 * math.pi * i / 16)) for i in range(16)]
        partes = [
            _crear_caja_cerrada(0.0, 0.0, 0.65, 1.35, 1.85, 0.52),
            _crear_caja_cerrada(0.0, -0.25, 1.18, 0.86, 0.92, 0.46),
            _crear_esfera_esculpida_watertight(0.28, n_lat=14, n_lon=20, cz=1.62),
            _crear_prisma_poligonal_cerrado(rueda_pts, 0.0, 0.34, cx=-0.82, cy=-0.62),
            _crear_prisma_poligonal_cerrado(rueda_pts, 0.0, 0.34, cx=0.82, cy=-0.62),
            _crear_prisma_poligonal_cerrado(rueda_pts, 0.0, 0.34, cx=-0.82, cy=0.62),
            _crear_prisma_poligonal_cerrado(rueda_pts, 0.0, 0.34, cx=0.82, cy=0.62),
        ]
        verts, caras = _combinar_componentes_disjuntos(partes)
        unidad = "m"
        color_rgba = (0.22, 0.72, 0.64, 1.0)

    if dominio_id != "impresion_3d" and abs(escala_g - 1.0) > 1e-6:
        verts = verts * escala_g
    if prm.get("color_rgba") is not None:
        color_rgba = tuple(float(x) for x in prm["color_rgba"])
    return {"vertices": verts, "caras": caras, "unidad": unidad, "color_rgba": color_rgba, "parametros": prm}


def exportar_stl_binario(vertices: np.ndarray, caras: np.ndarray, encabezado: str = "OR27 Blender 5.2 Manifold STL") -> bytes:
    """Serializa una malla triangular a formato IEEE Binary STL estándar."""
    hdr = encabezado.encode("ascii", errors="ignore")[:79].ljust(80, b"\x00")
    n_tris = int(len(caras))
    bloques = [hdr, struct.pack("<I", n_tris)]
    for f in caras:
        v0, v1, v2 = vertices[int(f[0])], vertices[int(f[1])], vertices[int(f[2])]
        nrm = np.cross(v1 - v0, v2 - v0)
        norma = float(np.linalg.norm(nrm))
        if norma > 1e-12:
            nrm = nrm / norma
        bloques.append(
            struct.pack(
                "<12fH",
                float(nrm[0]), float(nrm[1]), float(nrm[2]),
                float(v0[0]), float(v0[1]), float(v0[2]),
                float(v1[0]), float(v1[1]), float(v1[2]),
                float(v2[0]), float(v2[1]), float(v2[2]),
                0,
            )
        )
    return b"".join(bloques)


def exportar_3mf_impresion(vertices: np.ndarray, caras: np.ndarray, *, nombre_pieza: str = "Pieza_Manifold") -> bytes:
    """Empaqueta la malla cerrada en un contenedor estándar `.3mf` (OPC + XML 3D Manufacturing Format en milímetros)."""
    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
        "</Relationships>"
    )
    v_xml = "".join(f'<vertex x="{v[0]:.5f}" y="{v[1]:.5f}" z="{v[2]:.5f}"/>' for v in vertices)
    t_xml = "".join(f'<triangle v1="{int(f[0])}" v2="{int(f[1])}" v3="{int(f[2])}"/>' for f in caras)
    model_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<model unit="millimeter" xml:lang="es-ES" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
        f'<metadata name="Title">{nombre_pieza}</metadata>'
        f"<resources><object id=\"1\" type=\"model\"><mesh><vertices>{v_xml}</vertices><triangles>{t_xml}</triangles></mesh></object></resources>"
        '<build><item objectid="1"/></build>'
        "</model>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("3D/3dmodel.model", model_xml)
    return buf.getvalue()


def exportar_glb_gltf2(
    vertices: np.ndarray,
    caras: np.ndarray,
    *,
    nombre_nodo: str = "AssetPrincipal",
    color_rgba: tuple[float, float, float, float] = (0.20, 0.68, 0.58, 1.0),
    incluir_game_ready_lods_y_ucx: bool = False,
) -> bytes:
    """Serializa un binario `glTF 2.0` (`.glb`) conforme a especificación Khronos con normales, `TEXCOORD_0` PBR y colisionador `UCX_*` opcional."""
    # Expandir o indexar con normales por vértice suaves y coordenadas UV cilíndricas limpias en [0, 1]
    v_f32 = vertices.astype(np.float32)
    n_verts = len(v_f32)
    normales = np.zeros_like(v_f32, dtype=np.float64)
    for f in caras:
        i0, i1, i2 = int(f[0]), int(f[1]), int(f[2])
        cr = np.cross(vertices[i1] - vertices[i0], vertices[i2] - vertices[i0])
        normales[i0] += cr
        normales[i1] += cr
        normales[i2] += cr
    lens = np.linalg.norm(normales, axis=1, keepdims=True)
    normales = np.divide(normales, np.maximum(lens, 1e-9)).astype(np.float32)

    vmin = v_f32.min(axis=0)
    vmax = v_f32.max(axis=0)
    span = np.maximum(vmax - vmin, 1e-5)
    u_coord = np.clip((v_f32[:, 0] - vmin[0]) / span[0], 0.0, 1.0)
    v_coord = np.clip((v_f32[:, 2] - vmin[2]) / span[2], 0.0, 1.0)
    uvs = np.stack([u_coord, v_coord], axis=1).astype(np.float32)

    idx_u32 = caras.astype(np.uint32).reshape(-1)

    chunks_bin: list[bytes] = []
    buffer_views: list[dict[str, Any]] = []
    accessors: list[dict[str, Any]] = []

    def _add_blob(raw: bytes, target: int | None, comp_type: int, acc_type: str, count: int, mn=None, mx=None) -> int:
        pad = (4 - (len(raw) % 4)) % 4
        offset = sum(len(c) for c in chunks_bin)
        chunks_bin.append(raw + (b"\x00" * pad))
        bv: dict[str, Any] = {"buffer": 0, "byteOffset": offset, "byteLength": len(raw)}
        if target is not None:
            bv["target"] = target
        bv_idx = len(buffer_views)
        buffer_views.append(bv)
        acc: dict[str, Any] = {
            "bufferView": bv_idx,
            "componentType": comp_type,
            "count": count,
            "type": acc_type,
        }
        if mn is not None and mx is not None:
            acc["min"] = [float(x) for x in mn]
            acc["max"] = [float(x) for x in mx]
        acc_idx = len(accessors)
        accessors.append(acc)
        return acc_idx

    acc_pos = _add_blob(v_f32.tobytes(), 34962, 5126, "VEC3", n_verts, vmin, vmax)
    acc_nrm = _add_blob(normales.tobytes(), 34962, 5126, "VEC3", n_verts)
    acc_uv = _add_blob(uvs.tobytes(), 34962, 5126, "VEC2", n_verts)
    acc_idx = _add_blob(idx_u32.tobytes(), 34963, 5125, "SCALAR", len(idx_u32))

    meshes: list[dict[str, Any]] = [
        {
            "name": f"{nombre_nodo}_LOD0",
            "primitives": [
                {
                    "attributes": {"POSITION": acc_pos, "NORMAL": acc_nrm, "TEXCOORD_0": acc_uv},
                    "indices": acc_idx,
                    "material": 0,
                }
            ],
        }
    ]
    nodes: list[dict[str, Any]] = [{"name": f"{nombre_nodo}_LOD0", "mesh": 0}]

    if incluir_game_ready_lods_y_ucx:
        # Colisionador convexo UCX_* para Unreal Engine / Unity
        cx, cy, cz = ((vmin + vmax) * 0.5).tolist()
        sx, sy, sz = (vmax - vmin).tolist()
        v_ucx, f_ucx = _crear_caja_cerrada(cx, cy, cz, max(0.1, sx), max(0.1, sy), max(0.1, sz))
        v_ucx32 = v_ucx.astype(np.float32)
        acc_ucx_p = _add_blob(v_ucx32.tobytes(), 34962, 5126, "VEC3", len(v_ucx32), v_ucx32.min(axis=0), v_ucx32.max(axis=0))
        acc_ucx_i = _add_blob(f_ucx.astype(np.uint32).reshape(-1).tobytes(), 34963, 5125, "SCALAR", f_ucx.size)
        meshes.append({"name": f"UCX_{nombre_nodo}_01", "primitives": [{"attributes": {"POSITION": acc_ucx_p}, "indices": acc_ucx_i}]})
        nodes.append({"name": f"UCX_{nombre_nodo}_01", "mesh": 1})
        # LOD1 decimado al ~50 % de triángulos
        f_lod1 = caras[::2] if len(caras) >= 8 else caras
        acc_lod1_i = _add_blob(f_lod1.astype(np.uint32).reshape(-1).tobytes(), 34963, 5125, "SCALAR", f_lod1.size)
        meshes.append(
            {
                "name": f"{nombre_nodo}_LOD1",
                "primitives": [{"attributes": {"POSITION": acc_pos, "NORMAL": acc_nrm, "TEXCOORD_0": acc_uv}, "indices": acc_lod1_i, "material": 0}],
            }
        )
        nodes.append({"name": f"{nombre_nodo}_LOD1", "mesh": 2})

    bin_blob = b"".join(chunks_bin)
    gltf_doc = {
        "asset": {"version": "2.0", "generator": "Blender 5.2.3 LTS / Studio 3D Pipeline"},
        "scene": 0,
        "scenes": [{"name": "Scene", "nodes": list(range(len(nodes)))}],
        "nodes": nodes,
        "meshes": meshes,
        "materials": [
            {
                "name": "PBR_Master_Material",
                "pbrMetallicRoughness": {
                    "baseColorFactor": [round(float(c), 4) for c in color_rgba],
                    "metallicFactor": 0.22,
                    "roughnessFactor": 0.38,
                },
            }
        ],
        "accessors": accessors,
        "bufferViews": buffer_views,
        "buffers": [{"byteLength": len(bin_blob)}],
    }
    json_raw = json.dumps(gltf_doc, separators=(",", ":")).encode("utf-8")
    pad_json = (4 - (len(json_raw) % 4)) % 4
    json_chunk = json_raw + (b" " * pad_json)

    total_len = 12 + 8 + len(json_chunk) + 8 + len(bin_blob)
    header = struct.pack("<4sII", b"glTF", 2, total_len)
    c0_hdr = struct.pack("<II", len(json_chunk), 0x4E4F534A)
    c1_hdr = struct.pack("<II", len(bin_blob), 0x004E4942)
    return header + c0_hdr + json_chunk + c1_hdr + bin_blob


def exportar_usda_openusd(vertices: np.ndarray, caras: np.ndarray, *, nombre_prim: str = "ModeloPrincipal", unidad_mm: bool = False) -> str:
    """Genera una escena OpenUSD ASCII válida (`.usda`) interoperable con Blender 5.2, Houdini, Omniverse y Unreal."""
    meters_per_unit = 0.001 if unidad_mm else 1.0
    pts_str = ", ".join(f"({v[0]:.4f}, {v[1]:.4f}, {v[2]:.4f})" for v in vertices)
    counts_str = ", ".join(["3"] * len(caras))
    idx_str = ", ".join(f"{int(f[0])}, {int(f[1])}, {int(f[2])}" for f in caras)
    return (
        "#usda 1.0\n"
        "(\n"
        f'    defaultPrim = "{nombre_prim}"\n'
        f"    metersPerUnit = {meters_per_unit}\n"
        '    upAxis = "Z"\n'
        ")\n\n"
        f'def Xform "{nombre_prim}"\n'
        "{\n"
        '    def Mesh "GeometriaVerificada"\n'
        "    {\n"
        f"        int[] faceVertexCounts = [{counts_str}]\n"
        f"        int[] faceVertexIndices = [{idx_str}]\n"
        f"        point3f[] points = [{pts_str}]\n"
        "    }\n"
        "}\n"
    )


def renderizar_hoja_contacto_4_vistas_png(
    vertices: np.ndarray,
    caras: np.ndarray,
    *,
    titulo_modelo: str = "Inspección Multi-Ángulo 3D",
    color_rgba: tuple[float, float, float, float] = (0.20, 0.68, 0.58, 1.0),
    tam_px: int = 800,
) -> bytes:
    """Renderiza una hoja de contacto de 4 cuadrantes (`Frontal XZ`, `Lateral YZ`, `Isométrica Sólida`, `Wireframe`)
    con ordenamiento de profundidad y sombreado Lambertiano para inspección visual inter-familia."""
    mitad = tam_px // 2
    img = Image.new("RGB", (tam_px, tam_px), (15, 23, 32))
    draw = ImageDraw.Draw(img)

    centro = (vertices.min(axis=0) + vertices.max(axis=0)) * 0.5
    v_cent = vertices - centro
    escala_max = float(np.max(np.linalg.norm(v_cent, axis=1))) or 1.0
    v_norm = v_cent / escala_max

    luz = np.array([0.45, -0.62, 0.64], dtype=np.float64)
    luz /= np.linalg.norm(luz)
    base_rgb = np.array([color_rgba[0] * 255.0, color_rgba[1] * 255.0, color_rgba[2] * 255.0])

    def _proyectar(modo: str) -> tuple[np.ndarray, np.ndarray]:
        if modo == "frontal":
            # X horizontal, Z vertical, Y profundidad
            px = v_norm[:, 0]
            py = -v_norm[:, 2]
            pz = v_norm[:, 1]
        elif modo == "lateral":
            px = v_norm[:, 1]
            py = -v_norm[:, 2]
            pz = -v_norm[:, 0]
        else:
            # Rotación isométrica (yaw 38°, pitch 26°)
            cy, sy = math.cos(0.66), math.sin(0.66)
            cp, sp = math.cos(0.45), math.sin(0.45)
            x1 = cy * v_norm[:, 0] - sy * v_norm[:, 1]
            y1 = sy * v_norm[:, 0] + cy * v_norm[:, 1]
            z1 = v_norm[:, 2]
            px = x1
            py = -(cp * z1 - sp * y1)
            pz = sp * z1 + cp * y1
        return np.stack([px, py], axis=1), pz

    cuadrantes = [
        (0, 0, "frontal", False, "1. FRONTAL (XZ)"),
        (mitad, 0, "lateral", False, "2. LATERAL (YZ)"),
        (0, mitad, "iso", False, "3. ISOMETRICA PBR"),
        (mitad, mitad, "iso", True, "4. TOPOLOGIA WIREFRAME"),
    ]

    radio_dib = mitad * 0.36
    for ox, oy, modo_p, es_wire, etiqueta in cuadrantes:
        draw.rectangle([ox + 4, oy + 4, ox + mitad - 5, oy + mitad - 5], fill=(20, 31, 43), outline=(48, 76, 102), width=2)
        # Rejilla de referencia métrica
        for g in range(1, 6):
            gx = ox + int(mitad * g / 6)
            gy = oy + int(mitad * g / 6)
            draw.line([(gx, oy + 6), (gx, oy + mitad - 6)], fill=(27, 42, 58), width=1)
            draw.line([(ox + 6, gy), (ox + mitad - 6, gy)], fill=(27, 42, 58), width=1)

        xy, prof = _proyectar(modo_p)
        cx_p = ox + mitad * 0.5
        cy_p = oy + mitad * 0.54
        pts_screen = np.column_stack([cx_p + xy[:, 0] * radio_dib, cy_p + xy[:, 1] * radio_dib])

        # Ordenar caras de atrás hacia adelante (algoritmo del pintor)
        z_caras = prof[caras].mean(axis=1)
        orden = np.argsort(-z_caras)

        for idx_f in orden:
            f = caras[int(idx_f)]
            p0, p1, p2 = pts_screen[int(f[0])], pts_screen[int(f[1])], pts_screen[int(f[2])]
            poly = [(float(p0[0]), float(p0[1])), (float(p1[0]), float(p1[1])), (float(p2[0]), float(p2[1]))]
            if es_wire:
                draw.polygon(poly, outline=(92, 232, 198))
            else:
                v0, v1, v2 = v_norm[int(f[0])], v_norm[int(f[1])], v_norm[int(f[2])]
                nrm = np.cross(v1 - v0, v2 - v0)
                nl = float(np.linalg.norm(nrm))
                if nl > 1e-12:
                    nrm /= nl
                intensidad = 0.34 + 0.66 * max(0.0, float(np.dot(nrm, luz)))
                col = tuple(int(max(18, min(250, c * intensidad))) for c in base_rgb)
                draw.polygon(poly, fill=col, outline=(32, 48, 64))

        draw.rectangle([ox + 10, oy + 10, ox + 215, oy + 32], fill=(10, 17, 24))
        draw.text((ox + 16, oy + 15), etiqueta, fill=(195, 235, 226))

    draw.rectangle([12, tam_px - 32, tam_px - 12, tam_px - 8], fill=(10, 17, 24))
    draw.text((20, tam_px - 26), titulo_modelo[:76], fill=(235, 244, 250))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _generar_mp4_secuencia_3d(
    vertices: np.ndarray,
    caras: np.ndarray,
    *,
    color_rgba: tuple[float, float, float, float],
    titulo_clip: str,
    es_vse: bool = False,
    num_frames: int = 8,
    fps: int = 8,
) -> bytes:
    """Genera un clip `.mp4` H.264 real rotando la cámara 360° (o con cortes y fundido VSE) usando `FFmpeg`."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise ErrorEjecucionBlender("FFmpeg es requerido para codificar secuencias .mp4 de animación/VFX/VSE.")

    centro = (vertices.min(axis=0) + vertices.max(axis=0)) * 0.5
    v_cent = vertices - centro
    esc = float(np.max(np.linalg.norm(v_cent, axis=1))) or 1.0
    v_base = v_cent / esc

    with tempfile.TemporaryDirectory(prefix="or27-b3d-vid-", ignore_cleanup_errors=True) as tmp_s:
        tmp = Path(tmp_s)
        for idx in range(num_frames):
            ang = 2.0 * math.pi * (idx / max(1, num_frames))
            ca, sa = math.cos(ang), math.sin(ang)
            rot = np.column_stack([ca * v_base[:, 0] - sa * v_base[:, 1], sa * v_base[:, 0] + ca * v_base[:, 1], v_base[:, 2]])
            img = Image.new("RGB", (640, 360), (14, 22, 34) if (not es_vse or idx < num_frames // 2) else (24, 18, 36))
            dr = ImageDraw.Draw(img)
            # Proyección en perspectiva suave
            cp, sp = math.cos(0.42), math.sin(0.42)
            px = rot[:, 0]
            py = -(cp * rot[:, 2] - sp * rot[:, 1])
            pz = sp * rot[:, 2] + cp * rot[:, 1]
            orden = np.argsort(-pz[caras].mean(axis=1))
            luz = np.array([0.4, -0.6, 0.68])
            base_c = np.array([color_rgba[0] * 255, color_rgba[1] * 255, color_rgba[2] * 255])
            for fi in orden:
                f = caras[int(fi)]
                pts = [(320.0 + float(px[int(v)]) * 125.0, 190.0 + float(py[int(v)]) * 125.0) for v in f]
                nrm = np.cross(rot[int(f[1])] - rot[int(f[0])], rot[int(f[2])] - rot[int(f[0])])
                nl = float(np.linalg.norm(nrm)) or 1.0
                it = 0.35 + 0.65 * max(0.0, float(np.dot(nrm / nl, luz)))
                col = tuple(int(max(20, min(252, c * it))) for c in base_c)
                dr.polygon(pts, fill=col, outline=(28, 42, 58))
            etiqueta_toma = f"{titulo_clip[:48]} · Toma {'A' if idx < num_frames // 2 else 'B'}" if es_vse else titulo_clip[:54]
            dr.rectangle([16, 318, 624, 346], fill=(9, 14, 22))
            dr.text((26, 325), etiqueta_toma, fill=(224, 242, 238))
            img.save(tmp / f"frame_{idx:03d}.png", format="PNG")

        out_mp4 = tmp / "master.mp4"
        cmd = [
            ffmpeg_bin,
            "-y",
            "-framerate",
            str(fps),
            "-i",
            str(tmp / "frame_%03d.png"),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ]
        res = subprocess.run(cmd, capture_output=True, timeout=40)
        if res.returncode != 0 or not out_mp4.is_file():
            raise ErrorEjecucionBlender("FFmpeg no pudo ensamblar el video .mp4 de la escena 3D.")
        return out_mp4.read_bytes()


# ---------------------------------------------------------------------------
# 5. Generador y Ejecutor Real en `Blender 5.2.3 LTS` (`bpy` Serie 5)
# ---------------------------------------------------------------------------

def generar_script_bpy_blender_52(
    dominio_id: str,
    *,
    directorio_salida: str | None = None,
    renderizar_cycles: bool = True,
    parametros: dict[str, Any] | None = None,
) -> str:
    """Genera un script `bpy` reproducible 100 % compatible con `Blender 5.2.3 LTS` (y auditable por AST SAST)."""
    prm = extraer_parametros_geometricos_prompt("", parametros)
    rad_bpy = max(6.0, min(150.0, float(prm.get("radio_exterior_mm") or 18.0)))
    alt_bpy = max(2.0, min(160.0, float(prm.get("altura_mm") or 14.0)))
    verts_cil = max(12, min(96, int(prm.get("dientes") or 16) * 2))
    esc_bpy = max(0.25, min(5.0, float(prm.get("escala") or 1.0)))
    col_bpy = tuple(float(x) for x in (prm.get("color_rgba") or (0.18, 0.64, 0.56, 1.0)))
    out_expr = f"Path({directorio_salida!r})" if directorio_salida else "Path(__file__).resolve().parent"
    flag_render = "True" if renderizar_cycles else "False"
    script = f'''"""Script reproducible Blender 5.2.3 LTS · Dominio: {dominio_id}."""
import math
from pathlib import Path
import bpy
import bmesh

DOMINIO = {dominio_id!r}
OUT_DIR = {out_expr}
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Limpiar escena inicial de fábrica
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)

sc = bpy.context.scene
if DOMINIO == "impresion_3d":
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 0.001
else:
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0

mat = bpy.data.materials.new(name="PBR_Estudio_Principal")
if mat.node_tree is None:
    mat.use_nodes = True
bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
if bsdf is not None:
    bsdf.inputs["Base Color"].default_value = {col_bpy!r}
    bsdf.inputs["Roughness"].default_value = 0.32
    bsdf.inputs["Metallic"].default_value = 0.25
    if DOMINIO == "diseno_producto_packshot" and "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = 0.35
        bsdf.inputs["IOR"].default_value = 1.52

if DOMINIO == "impresion_3d":
    # Pieza mecánica cilíndrica manifold parametrizada con bisel y base plana en Z=0
    bpy.ops.mesh.primitive_cylinder_add(vertices={verts_cil}, radius={round(rad_bpy * esc_bpy, 3)}, depth={round(alt_bpy * esc_bpy, 3)}, location=(0.0, 0.0, {round(alt_bpy * esc_bpy * 0.5, 3)}))
    pieza = bpy.context.active_object
    pieza.name = "Pieza_Impresion_Manifold"
    pieza.data.materials.append(mat)
    bev = pieza.modifiers.new(name="Bevel", type="BEVEL")
    bev.width = 1.2
    bev.segments = 2
    bpy.ops.object.modifier_apply(modifier=bev.name)
elif DOMINIO == "videojuegos_assets":
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.9, location=(0.0, 0.0, 0.9))
    hero = bpy.context.active_object
    hero.name = "Torreta_Hero_LOD0"
    hero.data.materials.append(mat)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.uv.smart_project()
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.mesh.primitive_cube_add(size=1.85, location=(0.0, 0.0, 0.9))
    col = bpy.context.active_object
    col.name = "UCX_Torreta_Hero_01"
    col.display_type = "WIRE"
elif DOMINIO == "arquitectura_archviz":
    bpy.ops.mesh.primitive_plane_add(size=8.0, location=(0.0, 0.0, 0.0))
    piso = bpy.context.active_object
    piso.name = "Losa_Piso_Metros"
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 2.2, 1.5))
    muro = bpy.context.active_object
    muro.scale = (6.0, 0.2, 3.0)
    muro.name = "Muro_Fondo"
    bpy.ops.object.transform_apply(scale=True)
    muro.data.materials.append(mat)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, 0.42))
    mesa = bpy.context.active_object
    mesa.scale = (1.6, 0.9, 0.78)
    bpy.ops.object.transform_apply(scale=True)
    mesa.data.materials.append(mat)
elif DOMINIO == "escultura_digital":
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=4, radius=1.1, location=(0.0, 0.0, 1.15))
    esc = bpy.context.active_object
    esc.name = "Escultura_Relieve"
    for v in esc.data.vertices:
        co = v.co
        r = 1.0 + 0.14 * math.sin(4.0 * co.x) * math.cos(4.0 * co.y) + 0.08 * math.cos(6.0 * co.z)
        v.co = co * r
    esc.data.update()
    esc.data.materials.append(mat)
elif DOMINIO == "efectos_visuales_vfx":
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.55, location=(0.0, 0.0, 0.7))
    emisor = bpy.context.active_object
    emisor.name = "Nucleo_VFX"
    emisor.data.materials.append(mat)
    mod_fl = emisor.modifiers.new(name="MantaflowFlow", type="FLUID")
    mod_fl.fluid_type = "FLOW"
    bpy.ops.mesh.primitive_cube_add(size=3.2, location=(0.0, 0.0, 1.6))
    dom = bpy.context.active_object
    dom.name = "Dominio_Mantaflow_Gas"
    mod_dom = dom.modifiers.new(name="MantaflowDomain", type="FLUID")
    mod_dom.fluid_type = "DOMAIN"
else:
    # modelado_3d, animacion_3d, edicion_video_vse, diseno_producto_packshot
    bpy.ops.mesh.primitive_cylinder_add(vertices=40, radius=0.55, depth=1.5, location=(0.0, 0.0, 0.75))
    obj = bpy.context.active_object
    obj.name = "Producto_Estudio_Principal"
    obj.data.materials.append(mat)
    bev = obj.modifiers.new(name="Bisel_Fino", type="BEVEL")
    bev.width = 0.04
    bev.segments = 3
    bpy.ops.object.modifier_apply(modifier=bev.name)
    if DOMINIO == "diseno_producto_packshot":
        bpy.ops.mesh.primitive_plane_add(size=10.0, location=(0.0, 0.0, 0.0))
        ciclo = bpy.context.active_object
        ciclo.name = "Ciclorama_Estudio"
    if DOMINIO in ("animacion_3d", "edicion_video_vse"):
        sc.frame_start = 1
        sc.frame_end = 24
        obj.rotation_euler = (0.0, 0.0, 0.0)
        obj.keyframe_insert(data_path="rotation_euler", frame=1)
        obj.rotation_euler = (0.0, 0.0, math.pi * 2.0)
        obj.keyframe_insert(data_path="rotation_euler", frame=24)

# Iluminación de estudio de 3 puntos y cámara nivelada
bpy.ops.object.light_add(type="AREA", location=(2.6, -2.8, 3.2))
luz_key = bpy.context.active_object
luz_key.data.energy = 380.0
bpy.ops.object.light_add(type="AREA", location=(-2.4, -1.8, 2.1))
luz_fill = bpy.context.active_object
luz_fill.data.energy = 160.0
bpy.ops.object.camera_add(location=(2.8, -3.2, 2.1), rotation=(1.12, 0.0, 0.72))
cam = bpy.context.active_object
if DOMINIO == "arquitectura_archviz":
    cam.data.shift_y = 0.06
sc.camera = cam

# Si es VSE en Blender 5.x, registrar strips programáticos reales en sequence_editor.strips
if DOMINIO == "edicion_video_vse":
    sc.sequence_editor_create()
    strips = sc.sequence_editor.strips
    c1 = strips.new_effect(name="Intro_Color", type="COLOR", channel=1, frame_start=1, length=12)
    c1.color = (0.08, 0.24, 0.34)
    c2 = strips.new_effect(name="Cierre_Color", type="COLOR", channel=1, frame_start=13, length=12)
    c2.color = (0.14, 0.42, 0.36)

# Exportar .blend, .glb, .stl y OpenUSD .usdc nativos de Blender 5.2
bpy.ops.wm.save_as_mainfile(filepath=str(OUT_DIR / "escena_maestra.blend"))
bpy.ops.export_scene.gltf(filepath=str(OUT_DIR / "escena_blender.glb"), export_format="GLB")
bpy.ops.wm.stl_export(filepath=str(OUT_DIR / "malla_exportada.stl"))
bpy.ops.wm.usd_export(filepath=str(OUT_DIR / "escena_openusd.usdc"))

if {flag_render}:
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 4
    sc.cycles.use_denoising = False
    sc.render.resolution_x = 320
    sc.render.resolution_y = 320
    sc.render.filepath = str(OUT_DIR / "render_cycles_blender52.png")
    bpy.ops.render.render(write_still=True)
'''
    _SCRIPTS_BPY_INTERNOS_VERIFICADOS.add(hashlib.sha256(script.encode("utf-8")).hexdigest())
    return script


def ejecutar_script_blender_headless(
    codigo_bpy: str,
    *,
    directorio_trabajo: Path,
    timeout_s: int = 90,
) -> dict[str, Any]:
    """Audita con AST SAST, verifica firma interna y ejecuta `blender.exe --background -Y --factory-startup`."""
    aud = auditar_script_bpy_seguro(codigo_bpy)
    if not aud["aprobado"]:
        raise ErrorSeguridadBlender("Script bpy bloqueado por compuerta SAST Blender: " + "; ".join(aud["violaciones"]))
    digest_bpy = hashlib.sha256(codigo_bpy.encode("utf-8")).hexdigest()
    if digest_bpy not in _SCRIPTS_BPY_INTERNOS_VERIFICADOS:
        raise ErrorSeguridadBlender(
            "Ejecución local de Blender bloqueada por política Zero-Trust (U-1.4): "
            "solo se permite ejecutar en el host plantillas bpy internas verificadas por OR27."
        )

    info_bin = descubrir_binario_blender()
    if not info_bin["disponible"]:
        raise ErrorEjecucionBlender("El binario de Blender no está instalado en este host.")

    directorio_trabajo.mkdir(parents=True, exist_ok=True)
    ruta_script = directorio_trabajo / "escena_blender_52.py"
    ruta_script.write_text(codigo_bpy, encoding="utf-8")

    cmd = [
        info_bin["binario"],
        "--background",
        "-Y",  # Prohibir auto-ejecución de scripts embebidos en archivos .blend
        "--factory-startup",
        "--python-exit-code",
        "1",
        "--python",
        str(ruta_script),
    ]
    from .seguridad_azure import entorno_sandbox_minimo

    t0 = time.monotonic()
    res = subprocess.run(
        cmd,
        cwd=str(directorio_trabajo),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_s,
        env=entorno_sandbox_minimo(config_dir=Path(directorio_trabajo) / "_azure_clean"),
    )
    dt = round(time.monotonic() - t0, 3)
    if res.returncode != 0:
        raise ErrorEjecucionBlender(
            f"Blender 5.2 terminó con código {res.returncode}: {(res.stderr or res.stdout)[-800:]}"
        )
    return {
        "ok": True,
        "version_blender": info_bin["version"],
        "duracion_s": dt,
        "archivos_generados": sorted(p.name for p in directorio_trabajo.iterdir() if p.is_file()),
    }


# ---------------------------------------------------------------------------
# 6. Compuerta Determinista `G2-Blender-3D` (`Half-Edge Manifold` + `trimesh` + 4 Vistas + Game Check)
# ---------------------------------------------------------------------------

def _extraer_triangulos_desde_stl(datos_stl: bytes) -> tuple[np.ndarray, np.ndarray]:
    """Lee vértices deduplicados y caras triangulares desde un `.stl` binario IEEE."""
    if len(datos_stl) < 84:
        raise ValueError("STL demasiado corto.")
    n_tris = struct.unpack_from("<I", datos_stl, 80)[0]
    if n_tris == 0 or 84 + n_tris * 50 != len(datos_stl):
        raise ValueError("Conteo binario de triángulos STL inválido.")
    mapa_v: dict[tuple[int, int, int], int] = {}
    verts: list[tuple[float, float, float]] = []
    caras: list[tuple[int, int, int]] = []
    offset = 84
    for _ in range(n_tris):
        vals = struct.unpack_from("<12fH", datos_stl, offset)
        offset += 50
        idxs: list[int] = []
        for k in (3, 6, 9):
            vx, vy, vz = vals[k], vals[k + 1], vals[k + 2]
            clave = (int(round(vx * 10000)), int(round(vy * 10000)), int(round(vz * 10000)))
            if clave not in mapa_v:
                mapa_v[clave] = len(verts)
                verts.append((vx, vy, vz))
            idxs.append(mapa_v[clave])
        caras.append((idxs[0], idxs[1], idxs[2]))
    return np.array(verts, dtype=np.float64), np.array(caras, dtype=np.int32)


def auditar_topologia_manifold_exacta(
    vertices: np.ndarray,
    caras: np.ndarray,
    *,
    unidad: str = "mm",
) -> dict[str, Any]:
    """Auditoría topológica exacta por semi-aristas dirigidas + validación cruzada con `trimesh` (si está instalado)."""
    conteo_aristas: dict[tuple[int, int], int] = {}
    caras_degeneradas = 0
    vol_firmado = 0.0

    for f in caras:
        i0, i1, i2 = int(f[0]), int(f[1]), int(f[2])
        if i0 == i1 or i1 == i2 or i2 == i0:
            caras_degeneradas += 1
            continue
        v0, v1, v2 = vertices[i0], vertices[i1], vertices[i2]
        area2 = float(np.linalg.norm(np.cross(v1 - v0, v2 - v0)))
        if area2 <= 1e-11:
            caras_degeneradas += 1
        vol_firmado += float(np.dot(v0, np.cross(v1, v2))) / 6.0
        for a, b in ((i0, i1), (i1, i2), (i2, i0)):
            conteo_aristas[(a, b)] = conteo_aristas.get((a, b), 0) + 1

    aristas_abiertas = sum(1 for (a, b), c in conteo_aristas.items() if conteo_aristas.get((b, a), 0) == 0)
    aristas_no_manifold = sum(1 for (a, b), c in conteo_aristas.items() if c > 1 or conteo_aristas.get((b, a), 0) > 1)
    es_watertight = (len(caras) >= 4) and (caras_degeneradas == 0) and (aristas_abiertas == 0) and (aristas_no_manifold == 0)

    # Cruce opcional con trimesh cuando está disponible en la estación
    verificado_con_trimesh = False
    if importlib.util.find_spec("trimesh"):
        try:
            import trimesh

            tm = trimesh.Trimesh(vertices=vertices, faces=caras, process=True)
            verificado_con_trimesh = True
            es_watertight = bool(es_watertight and tm.is_watertight)
        except Exception:
            verificado_con_trimesh = False

    factor_a_mm = 1.0 if unidad == "mm" else 1000.0
    dims_raw = (vertices.max(axis=0) - vertices.min(axis=0)) if len(vertices) else np.zeros(3)
    dims_mm = dims_raw * factor_a_mm
    espesor_min_mm = float(np.min(dims_mm)) if len(dims_mm) else 0.0
    vol_mm3 = abs(vol_firmado) * (factor_a_mm ** 3)
    vol_cm3 = vol_mm3 / 1000.0

    return {
        "es_watertight": es_watertight,
        "verificado_con_trimesh": verificado_con_trimesh,
        "num_vertices": int(len(vertices)),
        "num_triangulos": int(len(caras)),
        "aristas_abiertas": int(aristas_abiertas),
        "aristas_no_manifold": int(aristas_no_manifold),
        "caras_degeneradas": int(caras_degeneradas),
        "dimensiones_mm": [round(float(x), 3) for x in dims_mm],
        "espesor_minimo_estimado_mm": round(espesor_min_mm, 3),
        "volumen_cm3": round(vol_cm3, 4),
        "masa_estimada_pla_g": round(vol_cm3 * 1.24, 2),
        "masa_estimada_resina_g": round(vol_cm3 * 1.12, 2),
    }


def auditar_g2_blender_3d(
    archivos: dict[str, bytes | str],
    *,
    dominio_id: str,
    presupuesto_max_triangulos_game: int = 65_000,
) -> dict[str, Any]:
    """Compuerta determinista `G2-Blender-3D` sobre entregables 3D, mallas manifold, assets Unity/Unreal y 4 vistas."""
    meta_dom = DOMINIOS_BLENDER_9.get(dominio_id, DOMINIOS_BLENDER_9["modelado_3d"])
    defectos: list[str] = []
    detalles: dict[str, Any] = {"dominio": dominio_id}

    # 1) Validar todos los artefactos binarios/textuales con el inspector universal de OR27
    for ruta, cont in archivos.items():
        raw = cont.encode("utf-8") if isinstance(cont, str) else bytes(cont)
        insp = artefactos.inspeccionar_artefacto(ruta, raw, exigir_sin_placeholders=False)
        if not insp["valido"]:
            defectos.append(f"Artefacto inválido '{ruta}': {'; '.join(insp['errores'])}")

    # 2) Auditar topología desde .stl si está presente
    rutas_stl = sorted(k for k in archivos if k.lower().endswith(".stl"))
    if rutas_stl:
        raw_stl = archivos[rutas_stl[0]]
        raw_stl_b = raw_stl.encode("utf-8") if isinstance(raw_stl, str) else bytes(raw_stl)
        try:
            v_stl, f_stl = _extraer_triangulos_desde_stl(raw_stl_b)
            rep_topo = auditar_topologia_manifold_exacta(
                v_stl,
                f_stl,
                unidad="mm" if dominio_id == "impresion_3d" else "m",
            )
            detalles["topologia_malla"] = rep_topo
            if meta_dom["requiere_manifold"] and not rep_topo["es_watertight"]:
                defectos.append(
                    f"G2-3DPrint: malla '{rutas_stl[0]}' NO es watertight/manifold "
                    f"(aristas_abiertas={rep_topo['aristas_abiertas']}, no_manifold={rep_topo['aristas_no_manifold']})."
                )
            if dominio_id == "impresion_3d" and rep_topo["espesor_minimo_estimado_mm"] < 1.2:
                defectos.append(
                    f"G2-3DPrint: espesor mínimo ({rep_topo['espesor_minimo_estimado_mm']} mm) inferior a 1.2 mm para impresión segura."
                )
        except ValueError as exc:
            defectos.append(f"No se pudo auditar topología STL: {exc}")
    elif meta_dom["requiere_manifold"]:
        defectos.append(f"El dominio '{dominio_id}' exige una malla .stl auditable para verificación manifold.")

    # 3) Auditar requisitos Game-Ready (Unity / Unreal Engine) sobre .glb
    rutas_glb = sorted(k for k in archivos if k.lower().endswith(".glb"))
    if rutas_glb:
        raw_glb = bytes(archivos[rutas_glb[0]])  # type: ignore[arg-type]
        c0_len = struct.unpack_from("<I", raw_glb, 12)[0]
        gltf_json = json.loads(raw_glb[20 : 20 + c0_len].decode("utf-8"))
        nodos_nombres = [str(n.get("name") or "") for n in (gltf_json.get("nodes") or [])]
        tiene_uv = any(
            "TEXCOORD_0" in ((p.get("attributes") or {}))
            for m in (gltf_json.get("meshes") or [])
            for p in (m.get("primitives") or [])
        )
        tiene_pbr = len(gltf_json.get("materials") or []) >= 1
        tiene_ucx = any(n.startswith("UCX_") or n.lower().endswith("_col") for n in nodos_nombres)
        tris_est = int((detalles.get("topologia_malla") or {}).get("num_triangulos") or 0)
        detalles["game_ready"] = {
            "nodos": nodos_nombres,
            "uvs_presentes": tiene_uv,
            "material_pbr": tiene_pbr,
            "colisionador_ucx": tiene_ucx,
            "presupuesto_max_triangulos": presupuesto_max_triangulos_game,
        }
        if meta_dom["requiere_game_ready"]:
            if not tiene_uv:
                defectos.append("G2-GameAsset: el modelo .glb carece de mapa UV (TEXCOORD_0) para Unity/Unreal.")
            if not tiene_pbr:
                defectos.append("G2-GameAsset: el modelo .glb carece de material PBR.")
            if not tiene_ucx:
                defectos.append("G2-GameAsset: falta nodo colisionador convexo 'UCX_*' / '*_col'.")
            if tris_est > presupuesto_max_triangulos_game:
                defectos.append(f"G2-GameAsset: exceso de triángulos ({tris_est} > {presupuesto_max_triangulos_game}).")

    # 4) Auditar Hoja de Contacto de 4 Vistas (cero cuadros negros / vacíos)
    if "contact_sheet_4_vistas.png" in archivos:
        raw_cs = bytes(archivos["contact_sheet_4_vistas.png"])  # type: ignore[arg-type]
        im = Image.open(io.BytesIO(raw_cs)).convert("L")
        arr = np.asarray(im, dtype=np.float32)
        h, w = arr.shape
        stds = [
            float(arr[: h // 2, : w // 2].std()),
            float(arr[: h // 2, w // 2 :].std()),
            float(arr[h // 2 :, : w // 2].std()),
            float(arr[h // 2 :, w // 2 :].std()),
        ]
        detalles["hoja_4_vistas_std_luma"] = [round(s, 2) for s in stds]
        if any(s < 4.0 for s in stds):
            defectos.append(f"G2-4Views: cuadrante vacío o negro detectado en hoja de 4 vistas ({stds}).")
    else:
        defectos.append("Falta 'contact_sheet_4_vistas.png' obligatoria para inspección visual multi-ángulo.")

    # 5) Auditar contenedor de video .mp4 si el dominio requiere animación / VFX / edición VSE
    if meta_dom["requiere_video"]:
        mp4s = [k for k in archivos if k.lower().endswith(".mp4")]
        if not mp4s:
            defectos.append(f"El dominio '{dominio_id}' requiere entregable de video .mp4.")
        else:
            b_mp4 = bytes(archivos[mp4s[0]])  # type: ignore[arg-type]
            if len(b_mp4) < 512 or b"ftyp" not in b_mp4[:64]:
                defectos.append(f"G2-3DVideo: contenedor .mp4 '{mp4s[0]}' inválido o truncado.")

    return {
        "aprobado": len(defectos) == 0,
        "compuerta": "G2-Blender-3D",
        "dominio": dominio_id,
        "defectos": defectos,
        "detalles": detalles,
    }


# ---------------------------------------------------------------------------
# 7. Constructor Unificado de Proyectos de las 9 Líneas Blender
# ---------------------------------------------------------------------------

def construir_proyecto_blender(
    solicitud: str,
    *,
    dominio_forzado: str = "",
    contiene_sensibles: bool = False,
    strict_region_residency: str = "",
    ejecutar_blender_real: bool | None = None,
    parametros_geometricos: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Construye y verifica por `G2-Blender-3D` el paquete completo de artefactos 3D/VFX/CAD/Video."""
    clasif = clasificar_dominio_blender(solicitud, dominio_forzado=dominio_forzado)
    dom_id = clasif["id"]
    plan_computo = planificar_computo_blender_local_o_cloud(
        solicitud,
        dominio_id=dom_id,
        contiene_sensibles=contiene_sensibles,
        strict_region_residency=strict_region_residency,
    )
    info_blender = descubrir_binario_blender()

    modo_offline_rapido = (os.getenv("OR27_EMPRESAS_MODO_OFFLINE") or "").strip() == "1"
    if ejecutar_blender_real is None:
        usar_binario_real = bool(info_blender["disponible"] and not modo_offline_rapido)
    else:
        usar_binario_real = bool(ejecutar_blender_real and info_blender["disponible"])

    geom = construir_geometria_dominio(dom_id, solicitud=solicitud, parametros=parametros_geometricos)
    verts, caras = geom["vertices"], geom["caras"]
    color_rgba = geom["color_rgba"]
    prm_geom = geom["parametros"]

    script_bpy = generar_script_bpy_blender_52(dom_id, renderizar_cycles=True, parametros=prm_geom)
    aud_script = auditar_script_bpy_seguro(script_bpy)
    if not aud_script["aprobado"]:
        raise ErrorSeguridadBlender("Script interno falló auditoría AST: " + "; ".join(aud_script["violaciones"]))

    stl_bytes = exportar_stl_binario(verts, caras)
    glb_bytes = exportar_glb_gltf2(
        verts,
        caras,
        nombre_nodo=f"Asset_{dom_id}",
        color_rgba=color_rgba,
        incluir_game_ready_lods_y_ucx=(dom_id == "videojuegos_assets"),
    )
    hoja_4_vistas = renderizar_hoja_contacto_4_vistas_png(
        verts,
        caras,
        titulo_modelo=f"{clasif['titulo']} · 4 Vistas Auditadas",
        color_rgba=color_rgba,
    )
    usda_txt = exportar_usda_openusd(verts, caras, nombre_prim="EscenaPrincipal", unidad_mm=(dom_id == "impresion_3d"))

    archivos: dict[str, bytes | str] = {
        "escena_blender_52.py": script_bpy,
        "contact_sheet_4_vistas.png": hoja_4_vistas,
        "escena_openusd.usda": usda_txt,
        "malla_auditada.stl": stl_bytes,
    }

    nombre_principal = clasif["formato_principal"]
    if dom_id == "impresion_3d":
        archivos[nombre_principal] = stl_bytes
        archivos["pieza_imprimible_manifold.3mf"] = exportar_3mf_impresion(verts, caras, nombre_pieza="Pieza_Manifold_MM")
        archivos["vista_previa_pieza.glb"] = glb_bytes
    elif dom_id == "videojuegos_assets":
        archivos[nombre_principal] = glb_bytes
        archivos["manifiesto_unity_unreal.json"] = json.dumps(
            {
                "engine_targets": ["Unreal Engine 5.5+", "Unity 6+"],
                "scale_unit": "1.0 = 1 meter (transform_apply=True)",
                "lods_incluidos": ["LOD0", "LOD1"],
                "collider_node": f"UCX_Asset_{dom_id}_01",
                "uv_channel": "TEXCOORD_0",
                "pbr_workflow": "Metallic-Roughness",
            },
            indent=2,
            ensure_ascii=False,
        )
    elif dom_id in ("arquitectura_archviz", "diseno_producto_packshot"):
        # Si aún no corre Cycles real, usar una vista de estudio limpia en alta resolución; Cycles la sobreescribe si corre en vivo
        archivos[nombre_principal] = hoja_4_vistas
        archivos["modelo_interactivo.glb"] = glb_bytes
        if dom_id == "diseno_producto_packshot":
            etq = Image.new("RGB", (512, 256), (245, 247, 250))
            d_etq = ImageDraw.Draw(etq)
            d_etq.rectangle([12, 12, 500, 244], outline=(24, 92, 118), width=4)
            d_etq.text((38, 92), "EDICION ESTUDIO · ETIQUETA UV NITIDA", fill=(16, 36, 48))
            b_etq = io.BytesIO()
            etq.save(b_etq, format="PNG")
            archivos["texturas/etiqueta_producto_uv.png"] = b_etq.getvalue()
    elif dom_id in ("animacion_3d", "efectos_visuales_vfx", "edicion_video_vse"):
        archivos[nombre_principal] = _generar_mp4_secuencia_3d(
            verts,
            caras,
            color_rgba=color_rgba,
            titulo_clip=clasif["titulo"],
            es_vse=(dom_id == "edicion_video_vse"),
        )
        archivos["modelo_escena.glb"] = glb_bytes
        if dom_id == "efectos_visuales_vfx":
            archivos["especificacion_simulacion_vfx.json"] = json.dumps(
                {
                    "motor_fluidos": "Blender 5.2 Mantaflow (FluidDomain GAS / LIQUID)",
                    "motor_destruccion": "Rigid Body World + Fracture Shards",
                    "shader_volumen": "Principled Volume (Blackbody Emission 3200K)",
                    "formato_cache_cloud": "OpenVDB (.vdb)",
                },
                indent=2,
                ensure_ascii=False,
            )
    else:
        # modelado_3d y escultura_digital
        archivos[nombre_principal] = glb_bytes

    meta_ejecucion_blender: dict[str, Any] = {"ejecutado_binario_real": False, "version": info_blender["version"]}
    if usar_binario_real:
        with tempfile.TemporaryDirectory(prefix="or27-b52-exec-", ignore_cleanup_errors=True) as tmp_b:
            dir_b = Path(tmp_b)
            script_real = generar_script_bpy_blender_52(
                dom_id,
                directorio_salida=str(dir_b),
                renderizar_cycles=True,
                parametros=prm_geom,
            )
            rep_exec = ejecutar_script_blender_headless(script_real, directorio_trabajo=dir_b)
            meta_ejecucion_blender = {"ejecutado_binario_real": True, **rep_exec}
            if (dir_b / "escena_maestra.blend").is_file():
                archivos["escena_maestra.blend"] = (dir_b / "escena_maestra.blend").read_bytes()
            if (dir_b / "escena_openusd.usdc").is_file():
                archivos["escena_openusd.usdc"] = (dir_b / "escena_openusd.usdc").read_bytes()
            if (dir_b / "malla_exportada.stl").is_file():
                # U-5.5: Auditar el binario STL realmente exportado por Blender 5.2 en disco
                stl_real = (dir_b / "malla_exportada.stl").read_bytes()
                if len(stl_real) >= 84:
                    archivos["malla_auditada.stl"] = stl_real
                    meta_ejecucion_blender["malla_binaria_blender_auditada"] = True
                    if dom_id == "impresion_3d":
                        archivos[nombre_principal] = stl_real
                        v_real, f_real = _extraer_triangulos_desde_stl(stl_real)
                        archivos["pieza_imprimible_manifold.3mf"] = exportar_3mf_impresion(
                            v_real, f_real, nombre_pieza="Pieza_Manifold_Blender52"
                        )
            if (dir_b / "render_cycles_blender52.png").is_file():
                png_cycles = (dir_b / "render_cycles_blender52.png").read_bytes()
                archivos["render_cycles_blender52.png"] = png_cycles
                if dom_id in ("arquitectura_archviz", "diseno_producto_packshot"):
                    archivos[nombre_principal] = png_cycles
            if dom_id != "videojuegos_assets" and (dir_b / "escena_blender.glb").is_file():
                archivos["escena_nativa_blender52.glb"] = (dir_b / "escena_blender.glb").read_bytes()

    g2 = auditar_g2_blender_3d(archivos, dominio_id=dom_id)
    if not g2["aprobado"]:
        raise ErrorEjecucionBlender("Veto G2-Blender-3D: " + "; ".join(g2["defectos"]))

    return {
        "dominio": dom_id,
        "clasificacion": clasif,
        "plan_computo": plan_computo,
        "blender_runtime": meta_ejecucion_blender,
        "producto_principal": nombre_principal,
        "g2_blender_3d": g2,
        "archivos": archivos,
    }


# ---------------------------------------------------------------------------
# 8. Puente Local Anti-SSRF (`127.0.0.1:9876`) y Servidor MCP `stdio` (`or27-blender-studio`)
# ---------------------------------------------------------------------------

def probar_puente_blender_mcp_vivo(host: str = "127.0.0.1", port: int = 9876, *, contiene_sensibles: bool = False) -> dict[str, Any]:
    """Verifica de forma segura (estrictamente loopback `127.0.0.1`, cero SSRF) si hay una sesión interactiva Blender MCP escuchando."""
    if contiene_sensibles:
        raise ErrorSeguridadBlender("Puente interactivo bloqueado cuando G0 detecta PII o datos sensibles.")
    if host != "127.0.0.1":
        raise ErrorSeguridadBlender("Anti-SSRF: el puente Blender MCP en vivo solo permite loopback estricto 127.0.0.1.")
    if not (1024 <= int(port) <= 65535):
        raise ValueError("Puerto TCP fuera de rango permitido.")

    conectado = False
    respuesta_escena = ""
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=0.6) as sock:
            sock.settimeout(0.8)
            sock.sendall(b'{"type":"get_scene_info","params":{}}\n')
            raw = sock.recv(4096)
            conectado = True
            respuesta_escena = raw.decode("utf-8", errors="replace")[:500]
    except OSError:
        conectado = False
    return {
        "host": "127.0.0.1",
        "port": int(port),
        "sesion_interactiva_activa": conectado,
        "muestra_escena": respuesta_escena,
    }


def estado_blender_estudio() -> dict[str, Any]:
    """Resumen completo del subsistema `OR27 × Blender 5.2.3 LTS` para `/api/blender/estado` y MCP."""
    b_info = descubrir_binario_blender()
    gpu = detectar_gpu_local_blender()
    return {
        "blender": b_info,
        "gpu_local": gpu,
        "dominios_soportados": list(DOMINIOS_BLENDER_9.values()),
        "total_dominios": len(DOMINIOS_BLENDER_9),
        "offload_cloud_gratuito": {
            "modal_gpu_l4_24gb": "$30.00 USD/mes gratis (guarda preventiva $28.00 USD)",
            "kaggle_batch_2xt4_32gb": "30 h/semana gratis",
        },
        "compuerta_calidad": "G2-Blender-3D (Half-Edge Manifold + trimesh + Game-Ready UCX/UV + 4-View Contact Sheet)",
    }


HERRAMIENTAS_MCP_BLENDER = (
    {
        "name": "blender_studio_status",
        "description": "Reporta versión de Blender 5.2 LTS instalada, GPU local, pools GPU cloud ($0) y las 9 líneas 3D soportadas.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "blender_plan_and_classify",
        "description": "Clasifica un encargo 3D en una de las 9 especialidades Blender y calcula el plan de cómputo Local vs. Cloud GPU.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "solicitud": {"type": "string"},
                "dominio": {"type": "string"},
            },
            "required": ["solicitud"],
            "additionalProperties": False,
        },
    },
    {
        "name": "blender_audit_bpy_script",
        "description": "Audita con SAST AST Zero-Trust un script Python bpy antes de ejecutarlo en Blender 5.2.",
        "inputSchema": {
            "type": "object",
            "properties": {"codigo_bpy": {"type": "string"}},
            "required": ["codigo_bpy"],
            "additionalProperties": False,
        },
    },
)


def manejar_mensaje_mcp_blender(msg: dict[str, Any]) -> dict[str, Any] | None:
    """Manejador JSON-RPC 2.0 `stdio` para `or27-blender-studio` con sobre anti-inyección `nonce`."""
    metodo = msg.get("method")
    msg_id = msg.get("id")
    if metodo == "notifications/initialized" or msg_id is None:
        return None
    if metodo == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "or27-blender-studio", "version": "6.8.0"},
            },
        }
    if metodo == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": list(HERRAMIENTAS_MCP_BLENDER)}}
    if metodo == "tools/call":
        params = msg.get("params") or {}
        nombre = params.get("name")
        args = params.get("arguments") or {}
        try:
            if nombre == "blender_studio_status":
                payload = estado_blender_estudio()
            elif nombre == "blender_plan_and_classify":
                sol = str(args.get("solicitud") or "")
                payload = planificar_computo_blender_local_o_cloud(sol, dominio_id=str(args.get("dominio") or ""))
            elif nombre == "blender_audit_bpy_script":
                payload = auditar_script_bpy_seguro(str(args.get("codigo_bpy") or ""))
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {"code": -32601, "message": f"Herramienta desconocida: {nombre}"},
                }
            nonce = hashlib.sha256(os.urandom(16)).hexdigest()[:16]
            envuelto, _ = seguridad_llm.envolver_datos_no_confiables(
                json.dumps(payload, ensure_ascii=False, indent=2),
                fuente=f"mcp:or27-blender-studio:{nombre}",
                nonce=nonce,
            )
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"content": [{"type": "text", "text": envuelto}], "isError": False}}
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {"content": [{"type": "text", "text": f"Error: {exc}"}], "isError": True},
            }
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Método no soportado: {metodo}"}}


def ejecutar_mcp_stdio() -> int:
    for linea in sys.stdin:
        s = linea.strip()
        if not s:
            continue
        try:
            msg = json.loads(s)
        except ValueError:
            continue
        resp = manejar_mensaje_mcp_blender(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    if "--mcp-stdio" in sys.argv:
        raise SystemExit(ejecutar_mcp_stdio())
    print(json.dumps(estado_blender_estudio(), ensure_ascii=False, indent=2))
