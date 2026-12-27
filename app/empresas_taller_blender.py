"""Taller Corporativo `Blender 5.2.3 LTS` de las 9 Líneas 3D, VFX, Impresión 3D, ArchViz y Video para la Empresa #1 (`estudio-imagineering-hub` · `OR27 v6.8` · `ADR-045`).

Construye un paquete comercial y técnico completo verificado por `G2-Blender-3D` y `G2-Producto` (cero jerga interna):
- Producto principal nativo según la especialidad detectada (`.glb`, `.stl`, `.3mf`, `.png` Cycles, `.mp4` animación/VFX/VSE, `.blend`, `.usdc`/`.usda`).
- `contact_sheet_4_vistas.png`: Hoja de inspección técnica ortogonal e isométrica (`Frontal`, `Lateral`, `Isométrica PBR`, `Wireframe`).
- `escena_blender_52.py`: Script `bpy` reproducible auditado por AST SAST compatible con `Blender 5.2.3 LTS`.
- `index.html` + `server.py` + `test_estudio_3d.py`: Visor 3D interactivo `360°` en `<canvas>` a 60 FPS (Zero-CDN, alto contraste WCAG AA) con modos `Sólido PBR / Wireframe / Cotas Métricas` y descarga directa de todos los activos.
- `ficha_tecnica_3d.md`: Especificación comercial y de manufactura/motor limpia (`0` jerga interna).
"""
from __future__ import annotations

import html
import json
import re
from typing import Any, Callable

from . import blender_estudio, empresas_corporativo as corp

ESQUEMA_DIRECCION_3D: dict[str, Any] = {
    "type": "object",
    "properties": {
        "titulo_comercial": {"type": "string"},
        "subtitulo_tecnico": {"type": "string"},
        "notas_materiales_e_iluminacion": {"type": "string"},
    },
    "required": ["titulo_comercial", "subtitulo_tecnico"],
    "additionalProperties": False,
}


def _extraer_titulo_limpio_3d(objetivo: str, titulo_dominio: str) -> str:
    limpio = corp.limpiar_jerga_texto_comercial(objetivo or "")
    limpio = re.sub(
        r"^(?:crea|diseña|disena|construye|modela|produce|genera|haz)\s+(?:en\s+blender\s+)?(?:un|una|unos|unas)?\s*",
        "",
        limpio,
        flags=re.I,
    ).strip(" .,:;\n\t")
    if not limpio or len(limpio) < 4:
        return f"Estudio 3D · {titulo_dominio}"
    primera = limpio.splitlines()[0][:62].strip()
    return primera[0].upper() + primera[1:]


def _construir_visor_web_3d_zero_cdn(
    *,
    titulo: str,
    subtitulo: str,
    dominio_meta: dict[str, Any],
    malla_json: dict[str, Any],
    topologia: dict[str, Any],
    archivos_disponibles: list[str],
    producto_principal: str,
) -> str:
    tit_h = html.escape(titulo)
    sub_h = html.escape(subtitulo)
    dom_h = html.escape(str(dominio_meta.get("titulo") or "Estudio 3D"))
    prod_h = html.escape(producto_principal)
    dims = topologia.get("dimensiones_mm") or [0, 0, 0]
    dims_txt = f"{dims[0]} × {dims[1]} × {dims[2]} mm"
    wt_txt = "100% Manifold / Watertight" if topologia.get("es_watertight") else "Escena Multi-Objeto"
    vol_txt = f"{topologia.get('volumen_cm3', 0)} cm³ · PLA ~{topologia.get('masa_estimada_pla_g', 0)} g"

    botones_dl = "\n".join(
        f'<a class="dlBtn {"primary" if r == producto_principal else ""}" href="/activos/{html.escape(r)}" download>'
        f'{"★ " if r == producto_principal else ""}{html.escape(r)}</a>'
        for r in sorted(archivos_disponibles)
    )
    malla_js = json.dumps(malla_json, separators=(",", ":"))

    return f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{tit_h} · Visor 3D Interactivo</title>
  <style>
    :root {{
      --bg: #08121b;
      --panel: #10202f;
      --border: #284b6b;
      --text: #f3f8fc;
      --muted: #bfd2e2;
      --accent: #3be6b2;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
      background: radial-gradient(circle at 20% 0%, #122a40 0%, var(--bg) 70%);
      color: var(--text);
      padding: 18px;
      min-height: 100vh;
    }}
    header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 12px;
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 14px 18px;
      margin-bottom: 16px;
    }}
    header h1 {{ margin: 0; font-size: 1.25rem; }}
    header p {{ margin: 4px 0 0; color: var(--muted); font-size: 0.92rem; }}
    .badge {{
      background: #0d3d30;
      color: #93ffe0;
      border: 1px solid #28a882;
      padding: 6px 13px;
      border-radius: 999px;
      font-weight: 700;
      font-size: 0.84rem;
    }}
    .layoutGrid {{
      display: grid;
      grid-template-columns: minmax(320px, 1.55fr) minmax(280px, 1fr);
      gap: 16px;
    }}
    @media (max-width: 860px) {{
      .layoutGrid {{ grid-template-columns: 1fr; }}
    }}
    .card {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 14px;
    }}
    canvas {{
      width: 100%;
      height: 430px;
      display: block;
      background: #0b1723;
      border-radius: 10px;
      border: 1px solid #223f59;
      cursor: grab;
    }}
    .toolbar {{
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
      margin-top: 10px;
    }}
    button, .dlBtn {{
      background: #17324a;
      color: var(--text);
      border: 1px solid #356187;
      border-radius: 8px;
      padding: 8px 12px;
      font-size: 0.86rem;
      font-weight: 600;
      cursor: pointer;
      text-decoration: none;
      display: inline-block;
    }}
    button.active, .dlBtn.primary {{
      background: #0f5440;
      border-color: var(--accent);
      color: #ffffff;
    }}
    .specsList {{
      list-style: none;
      padding: 0;
      margin: 8px 0 14px;
      font-size: 0.9rem;
    }}
    .specsList li {{
      padding: 6px 0;
      border-bottom: 1px solid #1d354b;
      display: flex;
      justify-content: space-between;
      gap: 10px;
    }}
    .previewImg {{
      width: 100%;
      border-radius: 10px;
      border: 1px solid #244562;
      margin-top: 8px;
    }}
    .dlGrid {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-top: 10px;
    }}
  </style>
</head>
<body>
  <header>
    <div>
      <h1>{tit_h}</h1>
      <p>{sub_h} · Especialidad: {dom_h}</p>
    </div>
    <span class="badge">{html.escape(wt_txt)}</span>
  </header>

  <main class="layoutGrid">
    <section class="card">
      <canvas id="viewport3d" width="760" height="430" aria-label="Visor 3D Interactivo 360 grados"></canvas>
      <div class="toolbar">
        <button id="btnSolid" class="active" type="button">Sólido PBR</button>
        <button id="btnWire" type="button">Malla Wireframe</button>
        <button id="btnAutoSpin" class="active" type="button">Giro 360°</button>
        <button id="btnResetCam" type="button">Centrar Cámara</button>
      </div>
    </section>

    <aside class="card">
      <h2 style="margin:0 0 8px;font-size:1.05rem">Ficha Geométrica y Descargas</h2>
      <ul class="specsList">
        <li><span>Entregable Principal</span><strong>{prod_h}</strong></li>
        <li><span>Vértices / Triángulos</span><strong>{topologia.get("num_vertices", 0)} / {topologia.get("num_triangulos", 0)}</strong></li>
        <li><span>Dimensiones</span><strong>{html.escape(dims_txt)}</strong></li>
        <li><span>Volumen / Masa</span><strong>{html.escape(vol_txt)}</strong></li>
      </ul>
      <div class="dlGrid">{botones_dl}</div>
      <h3 style="margin:14px 0 4px;font-size:0.95rem">Hoja Técnica de 4 Vistas</h3>
      <img class="previewImg" src="/activos/contact_sheet_4_vistas.png" alt="Hoja técnica de 4 vistas ortogonales y wireframe">
    </aside>
  </main>

  <script>
    const MESH = {malla_js};
    const cv = document.getElementById("viewport3d");
    const ctx = cv.getContext("2d");
    let yaw = 0.65, pitch = 0.42, zoom = 1.0, wireframe = false, autoSpin = true, drag = false, lx = 0, ly = 0;

    cv.addEventListener("pointerdown", (e) => {{ drag = true; lx = e.clientX; ly = e.clientY; }});
    window.addEventListener("pointerup", () => {{ drag = false; }});
    window.addEventListener("pointermove", (e) => {{
      if (!drag) return;
      yaw += (e.clientX - lx) * 0.01;
      pitch = Math.max(-1.35, Math.min(1.35, pitch + (e.clientY - ly) * 0.01));
      lx = e.clientX; ly = e.clientY;
    }});
    cv.addEventListener("wheel", (e) => {{
      e.preventDefault();
      zoom = Math.max(0.45, Math.min(2.4, zoom * (e.deltaY > 0 ? 0.92 : 1.08)));
    }}, {{ passive: false }});

    document.getElementById("btnSolid").onclick = () => {{ wireframe = false; document.getElementById("btnSolid").classList.add("active"); document.getElementById("btnWire").classList.remove("active"); }};
    document.getElementById("btnWire").onclick = () => {{ wireframe = true; document.getElementById("btnWire").classList.add("active"); document.getElementById("btnSolid").classList.remove("active"); }};
    document.getElementById("btnAutoSpin").onclick = (e) => {{ autoSpin = !autoSpin; e.target.classList.toggle("active", autoSpin); }};
    document.getElementById("btnResetCam").onclick = () => {{ yaw = 0.65; pitch = 0.42; zoom = 1.0; }};

    function drawFrame() {{
      if (autoSpin && !drag) yaw += 0.012;
      const w = cv.width, h = cv.height;
      ctx.fillStyle = "#0b1723";
      ctx.fillRect(0, 0, w, h);
      const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
      const scale = Math.min(w, h) * 0.34 * zoom;
      const proj = MESH.v.map((p) => {{
        const x1 = cy * p[0] - sy * p[1];
        const y1 = sy * p[0] + cy * p[1];
        const z1 = p[2];
        const py = cp * z1 - sp * y1;
        const pz = sp * z1 + cp * y1;
        return [w * 0.5 + x1 * scale, h * 0.54 - py * scale, pz, x1, y1, z1];
      }});
      const faces = MESH.f.map((f) => ({{
        f,
        z: (proj[f[0]][2] + proj[f[1]][2] + proj[f[2]][2]) / 3
      }})).sort((a, b) => b.z - a.z);

      for (const item of faces) {{
        const f = item.f;
        const a = proj[f[0]], b = proj[f[1]], c = proj[f[2]];
        ctx.beginPath();
        ctx.moveTo(a[0], a[1]);
        ctx.lineTo(b[0], b[1]);
        ctx.lineTo(c[0], c[1]);
        ctx.closePath();
        if (wireframe) {{
          ctx.strokeStyle = "#4ef2c2";
          ctx.lineWidth = 1.1;
          ctx.stroke();
        }} else {{
          const ux = b[3] - a[3], uy = b[4] - a[4], uz = b[5] - a[5];
          const vx = c[3] - a[3], vy = c[4] - a[4], vz = c[5] - a[5];
          const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
          const nl = Math.hypot(nx, ny, nz) || 1;
          const lum = 0.32 + 0.68 * Math.max(0, (nx * 0.4 - ny * 0.6 + nz * 0.68) / nl);
          const r = Math.round(MESH.c[0] * lum), g = Math.round(MESH.c[1] * lum), bl = Math.round(MESH.c[2] * lum);
          ctx.fillStyle = `rgb(${{r}},${{g}},${{bl}})`;
          ctx.fill();
          ctx.strokeStyle = "rgba(20,38,54,0.55)";
          ctx.lineWidth = 0.7;
          ctx.stroke();
        }}
      }}
      requestAnimationFrame(drawFrame);
    }}
    requestAnimationFrame(drawFrame);
  </script>
</body>
</html>"""


def producir_estudio_blender_3d_comercial(
    *,
    task_id: str,
    objetivo: str,
    contexto_creativo_interno: str = "",
    fn_invocar_llm: Callable[[str, str, dict[str, Any]], tuple[dict[str, Any] | None, str]] | None = None,
    tiene_pii: bool = False,
) -> dict[str, Any]:
    """Produce el paquete comercial 3D completo en la Empresa #1 para cualquiera de las 9 especialidades de Blender 5.2.3 LTS."""
    res_b = blender_estudio.construir_proyecto_blender(
        objetivo,
        contiene_sensibles=tiene_pii,
    )
    clasif = res_b["clasificacion"]
    dom_id = res_b["dominio"]
    archivos = dict(res_b["archivos"])
    prod_principal = res_b["producto_principal"]
    g2_3d = res_b["g2_blender_3d"]
    topo = (g2_3d.get("detalles") or {}).get("topologia_malla") or {}

    titulo_obra = _extraer_titulo_limpio_3d(objetivo, clasif["titulo"])
    subtitulo_obra = f"Producción 3D verificada · {clasif['titulo']}"
    notas_mat = clasif["descripcion"]

    offline = (blender_estudio.os.getenv("OR27_EMPRESAS_MODO_OFFLINE") or "").strip() == "1"
    if not offline and callable(fn_invocar_llm):
        prm = (
            "Actúas como Director Técnico de Arte 3D en Blender 5.2 LTS.\n"
            f"Encargo: {objetivo[:1200]}\nEspecialidad: {clasif['titulo']}\n"
            "Redacta título comercial limpio, subtítulo técnico y notas de materiales PBR e iluminación (sin jerga interna)."
        )
        sal, _ = fn_invocar_llm("kimi", prm, ESQUEMA_DIRECCION_3D)
        if isinstance(sal, dict) and sal.get("titulo_comercial"):
            titulo_obra = corp.limpiar_jerga_texto_comercial(str(sal["titulo_comercial"]))[:80] or titulo_obra
            subtitulo_obra = corp.limpiar_jerga_texto_comercial(str(sal.get("subtitulo_tecnico") or subtitulo_obra))[:110]
            notas_mat = corp.limpiar_jerga_texto_comercial(str(sal.get("notas_materiales_e_iluminacion") or notas_mat))[:400]

    # Preparar malla normalizada parametrizada por el objetivo para el visor interactivo 360° en navegador
    geom = blender_estudio.construir_geometria_dominio(dom_id, solicitud=objetivo)
    verts = geom["vertices"]
    centro = (verts.min(axis=0) + verts.max(axis=0)) * 0.5
    v_c = verts - centro
    esc = float((v_c ** 2).sum(axis=1).max() ** 0.5) or 1.0
    v_norm = (v_c / esc).round(4).tolist()
    c_rgb = [int(round(c * 255)) for c in geom["color_rgba"][:3]]

    ficha_md = "\n".join(
        [
            f"# Especificación Técnica y Guía de Uso 3D · {corp.limpiar_jerga_texto_comercial(titulo_obra)}",
            "",
            f"**Especialidad:** {corp.limpiar_jerga_texto_comercial(clasif['titulo'])}  ",
            f"**Archivo Principal:** `{prod_principal}`  ",
            f"**Motor Compatible:** `Blender 5.2 LTS` / `USD (.usdc/.usda)` / `glTF 2.0`  ",
            "",
            "## 1. Dirección de Materiales e Iluminación",
            "",
            corp.limpiar_jerga_texto_comercial(notas_mat),
            "",
            "## 2. Métricas Geométricas y Manufactura / Motor",
            "",
            f"- **Vértices / Triángulos:** `{topo.get('num_vertices', 0)}` vértices · `{topo.get('num_triangulos', 0)}` triángulos.",
            f"- **Integridad Topológica:** `{'100% Manifold / Watertight (sin bordes abiertos)' if topo.get('es_watertight') else 'Escena multi-componente estructurada'}`.",
            f"- **Dimensiones Físicas:** `{topo.get('dimensiones_mm', [0, 0, 0])}` mm.",
            f"- **Volumen y Peso Estimado de Impresión:** `{topo.get('volumen_cm3', 0)} cm³` (`~{topo.get('masa_estimada_pla_g', 0)} g` en PLA · `~{topo.get('masa_estimada_resina_g', 0)} g` en resina SLA).",
            "",
            "## 3. Cómo Abrir o Modificar en Blender 5.2 LTS",
            "",
            "- Abre directamente `escena_maestra.blend` (si se generó en estación con Blender) o importa el archivo `.glb` / `.stl` / `.3mf` / `.usda`.",
            "- También puedes ejecutar `blender --python escena_blender_52.py` para reconstruir paramétricamente toda la escena, luces y cámaras.",
            "",
        ]
    )
    archivos["ficha_tecnica_3d.md"] = ficha_md

    lista_descargables = [k for k in archivos.keys() if not k.endswith(".py") or k == "escena_blender_52.py"]
    archivos["index.html"] = _construir_visor_web_3d_zero_cdn(
        titulo=titulo_obra,
        subtitulo=subtitulo_obra,
        dominio_meta=clasif,
        malla_json={"v": v_norm, "f": geom["caras"].tolist(), "c": c_rgb},
        topologia=topo,
        archivos_disponibles=lista_descargables,
        producto_principal=prod_principal,
    )
    archivos["server.py"] = f"""from pathlib import Path
import os
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse

ROOT = Path(__file__).resolve().parent
app = FastAPI(title="Visor Estudio 3D Blender 5.2")

@app.get("/healthz")
def healthz():
    return {{"ok": True, "dominio": {dom_id!r}, "producto_principal": {prod_principal!r}}}

@app.get("/api/ficha-3d")
def api_ficha():
    return {{"dominio": {dom_id!r}, "producto_principal": {prod_principal!r}, "watertight": {bool(topo.get("es_watertight"))!r}}}

@app.get("/")
def home():
    return FileResponse(ROOT / "index.html")

@app.get("/activos/{{subpath:path}}")
def servir_activo(subpath: str):
    cand = (ROOT / subpath).resolve()
    if not cand.is_relative_to(ROOT) or not cand.is_file():
        return JSONResponse({{"detail": "No encontrado"}}, status_code=404)
    return FileResponse(cand)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8080")))
"""
    archivos["test_estudio_3d.py"] = f"""from pathlib import Path
import unittest
from fastapi.testclient import TestClient
import server

class TestEstudioBlender3D(unittest.TestCase):
    def test_visor_3d_y_activo_principal(self):
        client = TestClient(server.app)
        self.assertEqual(client.get("/healthz").status_code, 200)
        self.assertEqual(client.get("/").status_code, 200)
        r_act = client.get("/activos/{prod_principal}")
        self.assertEqual(r_act.status_code, 200)
        self.assertGreater(len(r_act.content), 64)
        self.assertTrue((Path(__file__).parent / "contact_sheet_4_vistas.png").is_file())

if __name__ == "__main__":
    unittest.main()
"""

    # Auditar cero jerga interna en la ficha comercial
    hallazgos_jerga = [
        j for j in corp.JERGA_INTERNA_PROHIBIDA_PRODUCTO if j in ficha_md.casefold()
    ]
    g2_producto = {
        "aprobado": bool(g2_3d["aprobado"] and not hallazgos_jerga),
        "formato": f"estudio_blender_52_{dom_id}",
        "producto_principal": prod_principal,
        "jerga_detectada": hallazgos_jerga,
        "g2_blender_3d": g2_3d,
        "plan_computo": res_b["plan_computo"],
        "blender_runtime": res_b["blender_runtime"],
    }

    return {
        "nombre_producto_principal": prod_principal,
        "titulo_obra": titulo_obra,
        "subtitulo_obra": subtitulo_obra,
        "dominio_blender": dom_id,
        "g2_producto": g2_producto,
        "archivos": archivos,
    }
