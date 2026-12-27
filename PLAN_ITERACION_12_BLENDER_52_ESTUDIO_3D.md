# PLAN ITERACIÓN 12 · Integración Integral `OR27 × Blender 5.2.3 LTS` Híbrida Local-Cloud (`OR27 v6.8` · `ADR-045`)

**Fecha:** 26 de diciembre de 2026  
**Objetivo:** Dotar a OR27 (tanto en `#nueva` / API REST / MCP `P1` como en la **Empresa #1 `estudio-imagineering-hub`**) de capacidad verificada de extremo a extremo para construir, renderizar, auditar y empaquetar proyectos profesionales en **Blender 5.2.3 LTS** a **costo neto `$0.00`**, cubriendo las **9 especialidades**:
1. 🧊 **Modelado 3D** (`modelado_3d`: personajes, objetos, vehículos y edificios en `.blend` / `.glb` / `.usdc`).
2. 🎬 **Animaciones** (`animacion_3d`: cortometrajes, rieles de cámara, *rigging* / `FCurves` y spots `.mp4` + audio).
3. 🎮 **Videojuegos** (`videojuegos_assets`: assets *Game-Ready* con `LOD0..LOD2`, UVs, PBR y colisionadores `UCX_*` en `.glb` / `.fbx` para Unity / Unreal Engine).
4. 🏠 **Arquitectura** (`arquitectura_archviz`: interiores y casas a escala métrica real con cielo físico `Nishita`, cámara nivelada `shift_y`, renders `Cycles` y recorrido `.glb`).
5. 💥 **Efectos visuales** (`efectos_visuales_vfx`: fuego, humo, explosiones y fluidos `Mantaflow` + destrucción `Rigid Body` + `.mp4` / especificación `.vdb`).
6. 🖨️ **Impresión 3D** (`impresion_3d`: piezas paramétricas en milímetros y figuras `100 % watertight / manifold` en `.stl` y `.3mf` con cálculo de volumen $\text{cm}^3$ y gramos PLA/resina).
7. 🎨 **Escultura digital** (`escultura_digital`: relieve de alta densidad por subdivisión `Multiresolution` + mapas de desplazamiento de 16 bits + `.glb` / `.stl`).
8. 📹 **Edición de video** (`edicion_video_vse`: montaje programático en el **Video Sequence Editor de Blender 5.2** `sequence_editor.strips` + corrección de color y exportación `.mp4`).
9. 📦 **Diseño de productos** (`diseno_producto_packshot`: estudio fotográfico virtual con ciclorama infinito, 3 *softboxes*, materiales físicos vidrio/metal `Principled BSDF v5.2` y etiqueta UV nítida sin texto deformado).

---

## 1. Diagnóstico Empírico del Entorno y Hallazgos de API `Blender 5.2.3 LTS`

1. **Binario local verificado:** `C:\Program Files\Blender Foundation\Blender 5.2\blender.exe` (`Blender 5.2.3 LTS`, build `e13b728c6880`).
2. **Cambio de API verificado en Blender 5.x:**
   - El editor de secuencias de video migró `sequence_editor.sequences` $\to$ **`sequence_editor.strips`** (`new_movie`, `new_image`, `new_sound`, `new_effect`, `new_scene`).
   - Los exportadores nativos C++ rápidos son `bpy.ops.wm.stl_export`, `bpy.ops.wm.usd_export`, `bpy.ops.wm.obj_export`, `bpy.ops.export_scene.gltf` y `bpy.ops.export_scene.fbx`.
   - En ejecución headless no interactiva sobre Windows, **`CYCLES` (`device='CPU'`, `samples=8..32`)** renderiza en **`~2.5 s`** sin depender de contexto de ventana OpenGL/Vulkan (`12×` más rápido en arranque en frío que `BLENDER_EEVEE`).
3. **Arbitraje Hardware Local vs. Cloud GPU Costo-`$0.00`:**
   - GPU local: `NVIDIA GeForce MX450` (`2,048 MiB VRAM`) $\to$ ideal para construcción geométrica `bpy`/`bmesh`/`Geometry Nodes`, exportación `.blend/.glb/.stl/.3mf/.usdc`, `VSE` y renders ligeros `Cycles` (`<3 s`).
   - Cargas `> 2 GB VRAM` (`Cycles OptiX 4K`, *bake* pesado `Mantaflow` `.vdb` y generación neuronal *Image-to-3D* open-weights `TRELLIS` / `Hunyuan3D-2.1`) $\to$ planificador de offload automático hacia **`Modal Starter` (`$30/mes` gratis en `L4 / A10G 24 GB VRAM`, guarda `$28/mes`)** o **`Kaggle Batch` (`2× T4 = 32 GB VRAM`)**, con bloqueo automático a ejecución local/GCP si `G0` detecta PII (`contiene_sensibles=True`).
4. **Compatibilidad CI Linux (`ubuntu-latest` en GitHub Actions):**
   - `app/blender_estudio.py` usa `Blender 5.2.3 LTS` real cuando el binario está instalado y dispone de un generador/inspector geométrico determinista en Python puro (`numpy` + `Pillow` + `FFmpeg`) para que tanto `trimesh` como `blender` sean aprovechados al 100 % en estación de trabajo sin romper jamás el runner limpio `ubuntu-latest` de GitHub Actions CI.

---

## 2. Fases de Implementación

### Fase 1 · Canal Binario 3D en `app/artefactos.py`
- Habilitar extensiones seguras `.blend`, `.glb`, `.gltf`, `.fbx`, `.stl`, `.3mf`, `.obj`, `.usd`, `.usda`, `.usdc`, `.usdz`, `.vdb`.
- Implementar `_inspeccionar_artefacto_3d()` validando cabeceras mágicas IEEE `glTF` v2, `BLENDER`, `.stl` binario/ASCII, `.3mf` OPC XML y Pixar `PXR-USDC`.

### Fase 2 · Motor `app/blender_estudio.py`, Offload GPU y Compuerta `G2-Blender-3D`
- Descubrimiento seguro de `Blender 5.2.3 LTS`, sandbox AST `auditar_script_bpy_seguro()` (bloqueando red, subprocesos, acceso a secretos `.dpapi` y variables cloud) e invocación headless con `-b -Y --factory-startup --python-exit-code 1` y `proveedores.entorno_modelo()`.
- Planificador `planificar_computo_blender_local_o_cloud()` + generador de trabajo aislado para `Modal GPU` (`TRELLIS / Hunyuan3D-2.1` orgánico y `Cycles OptiX 4K`).
- Constructores parametrizados reales para los **9 dominios Blender** + hoja de contacto automática de **4 vistas (`Frontal, Lateral, Isométrica, Alambre`)**.
- Compuerta determinista **`auditar_g2_blender_3d()`**: verificación topológica exacta de aristas dirigidas (*half-edge*) + cruce con `trimesh` (`is_watertight`, volumen $\text{cm}^3$, peso PLA/resina, espesor `>= 1.2 mm`, presupuesto `LOD0`, UVs, colisionadores `UCX_*` y varianza visual en las 4 cámaras).
- Servidor MCP `stdio` (`python -X utf8 -B -m app.blender_estudio --mcp-stdio`) con puente local opcional anti-SSRF (`127.0.0.1`) hacia sesiones vivas de Blender.

### Fase 3 · Taller Corporativo `app/empresas_taller_blender.py` en Empresa #1 y Endpoints `/api/blender/*`
- Nueva línea `estudio_blender_3d` y *Pod* dedicado en `app/empresas_corporativo.py` + cableado en `app/empresas_gemelas.py`.
- Entrega de archivos nativos (`.blend`, `.glb`, `.stl`, `.3mf`, `.usdc`/`.usda`, `.png`, `.mp4`), visor Web 3D interactivo `360°` Zero-CDN (`index.html` + `server.py` + `test_visor_3d.py`) y `ficha_tecnica_3d.md` libre de jerga interna.
- Endpoints REST `GET /api/blender/estado`, `POST /api/blender/construir` y `POST /api/blender/auditar-malla` en `app/server.py`.

### Fase 4 · Perfil `P1` (`or27-blender-studio`), Skill Cross-Agent y Presets UI `#empresas`
- Montaje de `or27-blender-studio` en `app/perfiles_mcp.py` cuando la intención en `P1` sea `modelado_y_escenas_blender_3d` (con bloqueo estricto ante PII y aislamiento `P0` intacto en revisores).
- Creación de `.agents/skills/or27-blender-studio/SKILL.md` y presets de 1 clic en `app/empresas_ui.js`.

### Fase 5 · Suite #53 (`app/verificar_blender_estudio.py`), CI `53/53`, `ADR-045` y Recarga Cloud SQL
- Nueva suite offline **#53** verificando los 9 dominios, el sandbox AST anti-fuga de scripts `bpy`, la compuerta `G2-Blender-3D` (aceptando mallas *watertight* y rechazando mallas con agujeros / *non-manifold*), la ejecución real con `Blender 5.2.3 LTS` local, la corrida E2E en Empresa #1, los endpoints REST y el servidor MCP `stdio`.
- Ejecución completa de `node --check`, `evaluacion.eval_gate` y `python -X utf8 -B -m app.ejecutar_pruebas` (`53/53` suites en verde), registro de `ADR-045` en `MEMORIA_DISENO_OR27.md` y recarga del servidor vivo en `http://127.0.0.1:8765`.
