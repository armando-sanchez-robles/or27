---
name: or27-blender-studio
description: Contratos Zero-Trust de OR27 para modelado 3D, animación, assets Unity/Unreal, ArchViz, VFX Mantaflow, impresión 3D manifold (.stl/.3mf), escultura digital, edición VSE y packshots en Blender 5.2 LTS + Modal GPU.
---

# `or27-blender-studio` · Estudio Híbrido `Blender 5.2.3 LTS` & Compuerta `G2-Blender-3D`

## Cuándo activar este contrato
- Encargos 3D ejecutados sobre **Blender 5.2 LTS** (`bpy`, `bmesh`, `Geometry Nodes`, `Cycles`, `Mantaflow`, `VSE`): modelado 3D, animaciones, assets para Unity/Unreal, arquitectura ArchViz, VFX, impresión 3D (`.stl` / `.3mf`), escultura digital, edición de video VSE o fotografía virtual de productos.

## Reglas obligatorias de Ingeniería Blender 5.2 LTS y `G2-Blender-3D`
1. **Compatibilidad estricta con API Serie 5 (`Blender 5.2 LTS`) y Sandbox AST:**
   - Usa `scene.sequence_editor.strips.new_*` (en Blender 5.x `sequences` migró a `strips`), `bpy.ops.wm.stl_export`, `bpy.ops.wm.usd_export`, `bpy.ops.export_scene.gltf` y sockets de `Principled BSDF` (`Transmission Weight`, `Coat Weight`, `Specular IOR Level`).
   - Ejecuta siempre `blender --background -Y --factory-startup --python-exit-code 1` (prohibiendo auto-ejecución de drivers/scripts embebidos) y jamás importes `subprocess`, `socket`, `urllib`, `requests`, `ctypes` ni accedas a rutas `.dpapi` o variables de entorno cloud.
2. **Separación Paramétrico vs. Orgánico y Arbitraje GPU Costo-`$0.00`:**
   - Usa `bpy`/`bmesh`/`Geometry Nodes` para geometría paramétrica, arquitectura, piezas milimétricas e iluminación; para personajes/escultura orgánica combina vistas ortogonales con mallas base open-weights (`TRELLIS` / `Hunyuan3D-2.1`) en `Modal GPU L4 (24 GB)` cuando `contiene_sensibles=False`.
3. **Verificación Determinista `G2-Blender-3D`:**
   - **Impresión 3D (`.stl` / `.3mf`):** exige `es_watertight == True` (`0` bordes abiertos, `0` aristas no-manifold) y espesor `>= 1.2 mm`.
   - **Videojuegos (`.glb` / `.fbx`):** exige `TEXCOORD_0` (UVs), material PBR, escala `1.0` aplicada y nodo colisionador `UCX_*`.
   - **Inspección Visual:** genera siempre `contact_sheet_4_vistas.png` (`Frontal, Lateral, Isométrica, Wireframe`) sin cuadrantes vacíos.
