"""Taller Corporativo de Webcómic, Novela Gráfica y Portales de Historias Ilustradas (`OR27 v6.2` · `ADR-037`).

Implementa el pipeline real de estudios de Webtoon / Cómic digital:
1. `02 · Sala de Guion Secuencial`: escribe múltiples historias/episodios con viñetas dinámicas cumpliendo
   la regla editorial **`<= 35 palabras por globo de diálogo`** y cero jerga interna.
2. `04 · Dirección de Arte`: bloquea `personajes/hoja_personaje_canonica.png`.
3. `05 · Arte Secuencial`: genera cada viñeta `vinetas/h{i}_v{j}.png` anclada en la hoja de personaje y
   **estrictamente sin letras ni bocadillos quemados en el PNG** (evitando tipografía deforme de modelos de imagen).
4. `09 · Ingeniería Interactiva Web`: programa un portal lector responsivo (`index.html`, `estilos_comic.css`,
   `lector_comic.js`, `server.py` `/healthz` y `test_webcomic.py`) con modo **Webtoon Vertical** y modo
   **Página de Cómic**, selector de historias, **globos de diálogo HTML/CSS nítidos** con contraste WCAG AA
   y compatibilidad inmediata con `/preview/{id}/`.
"""
from __future__ import annotations

import html
import io
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any

from PIL import Image, ImageDraw

from . import empresas_corporativo as corp

MAX_PALABRAS_GLOBO_COMIC = 35

ESQUEMA_WEBCOMIC: dict[str, Any] = {
    "type": "object",
    "properties": {
        "titulo_portal": {"type": "string"},
        "lema_editorial": {"type": "string"},
        "hoja_personaje_en": {"type": "string"},
        "historias": {
            "type": "array",
            "minItems": 2,
            "maxItems": 3,
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "titulo": {"type": "string"},
                    "genero": {"type": "string"},
                    "sinopsis": {"type": "string"},
                    "vinetas": {
                        "type": "array",
                        "minItems": 4,
                        "maxItems": 6,
                        "items": {
                            "type": "object",
                            "properties": {
                                "numero": {"type": "integer"},
                                "cartela_narrador": {"type": "string"},
                                "personaje": {"type": "string"},
                                "dialogo_globo": {"type": "string"},
                                "onomatopeya": {"type": "string"},
                                "prompt_panel_sin_texto_en": {"type": "string"},
                                "color_atmosfera_hex": {"type": "string"},
                            },
                            "required": [
                                "numero",
                                "cartela_narrador",
                                "personaje",
                                "dialogo_globo",
                                "onomatopeya",
                                "prompt_panel_sin_texto_en",
                                "color_atmosfera_hex",
                            ],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["id", "titulo", "genero", "sinopsis", "vinetas"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["titulo_portal", "lema_editorial", "hoja_personaje_en", "historias"],
    "additionalProperties": False,
}


def validar_guion_como_input_webcomic(obra: dict[str, Any]) -> tuple[bool, list[str]]:
    """Contrato de Entrada de Arte Secuencial (05) y Lettering Web (09) sobre Guion de Cómic (02)."""
    defectos: list[str] = []
    historias = obra.get("historias") or []
    if len(historias) < 1:
        defectos.append("El portal de webcómic requiere al menos 1 historia completa.")
    for h in historias:
        vinetas = h.get("vinetas") or []
        if len(vinetas) < 4:
            defectos.append(f"La historia '{h.get('titulo', '?')}' tiene menos de 4 viñetas.")
        for v in vinetas:
            dlg = str(v.get("dialogo_globo") or "").strip()
            n_pal = len(dlg.split())
            if n_pal > MAX_PALABRAS_GLOBO_COMIC:
                defectos.append(
                    f"Viñeta #{v.get('numero', '?')} en '{h.get('titulo', '?')}' excede {MAX_PALABRAS_GLOBO_COMIC} "
                    f"palabras ({n_pal} palabras); taparía la ilustración."
                )
            jerga = corp.detectar_jerga_interna(f"{dlg} {v.get('cartela_narrador', '')}")
            if jerga:
                defectos.append(f"Viñeta #{v.get('numero', '?')} contiene jerga interna ({', '.join(jerga)}).")
    return len(defectos) == 0, defectos


def sanear_guion_webcomic(obra: dict[str, Any]) -> dict[str, Any]:
    copia = json.loads(json.dumps(obra))
    copia["titulo_portal"] = corp.limpiar_jerga_texto_comercial(copia.get("titulo_portal") or "Atlas de Viñetas")
    copia["lema_editorial"] = corp.limpiar_jerga_texto_comercial(
        copia.get("lema_editorial") or "Historias ilustradas originales para leer viñeta a viñeta"
    )
    for h in copia.get("historias") or []:
        h["titulo"] = corp.limpiar_jerga_texto_comercial(h.get("titulo") or "Crónica Ilustrada")
        h["sinopsis"] = corp.limpiar_jerga_texto_comercial(h.get("sinopsis") or "")
        for idx, v in enumerate(h.get("vinetas") or [], start=1):
            v["numero"] = idx
            v["cartela_narrador"] = corp.limpiar_jerga_texto_comercial(v.get("cartela_narrador") or "")
            palabras = corp.limpiar_jerga_texto_comercial(v.get("dialogo_globo") or "").split()
            if len(palabras) > MAX_PALABRAS_GLOBO_COMIC:
                v["dialogo_globo"] = " ".join(palabras[:MAX_PALABRAS_GLOBO_COMIC]).rstrip(",;:") + "."
            else:
                v["dialogo_globo"] = " ".join(palabras)
    return copia


def _guion_webcomic_respaldo(objetivo: str) -> dict[str, Any]:
    tema = re.sub(
        r"^(?:crea|diseña|disena|haz|programa)\s+(?:una|un|el|la)?\s*(?:p[aá]gina\s+web\s+tipo\s+c[oó]mic|webc[oó]mic|webtoon|web)[^a-záéíóúñ0-9]*",
        "",
        (objetivo or "").strip(),
        flags=re.I,
    ).strip(" .,:;")
    tema = corp.limpiar_jerga_texto_comercial(tema)[:80] or "Guardianes de la Ciudad Flotante"
    titulo_p = tema[0].upper() + tema[1:]
    return {
        "titulo_portal": f"Códice Gráfico · {titulo_p}",
        "lema_editorial": "Historias gráficas originales en formato Webtoon vertical y pase de página clásico.",
        "hoja_personaje_en": (
            "Vibrant Korean webtoon & Franco-Belgian comic ink-and-color style protagonists: Aria (courier with "
            "emerald jacket and brass goggles) and Kael (clockwork botanist), expressive clean linework, no text"
        ),
        "historias": [
            {
                "id": "historia_1",
                "titulo": "Historia I · El Correo de las Nubes Altas",
                "genero": "Aventura & Fantasía Luminosa",
                "sinopsis": f"Una entrega urgente en los puentes colgantes revela el secreto mejor guardado sobre {tema}.",
                "vinetas": [
                    {
                        "numero": 1,
                        "cartela_narrador": "Amanece sobre los muelles aéreos del Distrito Siete.",
                        "personaje": "Aria",
                        "dialogo_globo": "Este sello lacrado lleva cuarenta años sin usarse. Quien envió esta carta sabía dónde encontrarme.",
                        "onomatopeya": "¡FUUUSH!",
                        "prompt_panel_sin_texto_en": f"Wide comic panel of sky docks at dawn inspired by {tema}, pure illustration without text",
                        "color_atmosfera_hex": "#1b4965",
                    },
                    {
                        "numero": 2,
                        "cartela_narrador": "En el invernadero mecánico, los cristales empiezan a resonar.",
                        "personaje": "Kael",
                        "dialogo_globo": "¡Espera, Aria! Esa cápsula no guarda papel: guarda una semilla luminosa de los antiguos faros.",
                        "onomatopeya": "¡CLINK!",
                        "prompt_panel_sin_texto_en": "Medium comic panel inside botanical clockwork greenhouse, glowing seed capsule, no speech bubbles",
                        "color_atmosfera_hex": "#2a6f68",
                    },
                    {
                        "numero": 3,
                        "cartela_narrador": "Una sombra cruza el ventanal superior a toda velocidad.",
                        "personaje": "Aria",
                        "dialogo_globo": "Los recolectores grises nos siguieron el rastro. ¡Sube al deslizador por la terraza norte!",
                        "onomatopeya": "¡ZAAAS!",
                        "prompt_panel_sin_texto_en": "Dynamic diagonal comic action panel leaping across rooftop terrace, dramatic rim light, zero text",
                        "color_atmosfera_hex": "#5f376e",
                    },
                    {
                        "numero": 4,
                        "cartela_narrador": "Más allá de la tormenta, el primer faro despierta entre las nubes.",
                        "personaje": "Kael",
                        "dialogo_globo": "Mira la brújula: hay cinco faros más esperando en el archipiélago. Nuestra travesía apenas empieza.",
                        "onomatopeya": "¡BRUUM!",
                        "prompt_panel_sin_texto_en": "Epic final comic panel overlooking glowing sky lighthouse above golden clouds, no text",
                        "color_atmosfera_hex": "#b5653b",
                    },
                ],
            },
            {
                "id": "historia_2",
                "titulo": "Historia II · El Archivo Sumergido de Cristal",
                "genero": "Misterio & Descubrimiento",
                "sinopsis": "Bajo la laguna espejada aguarda el mapa original que conecta los cinco barrios.",
                "vinetas": [
                    {
                        "numero": 1,
                        "cartela_narrador": "Tres leguas al sur, las aguas reflejan constelaciones en pleno día.",
                        "personaje": "Kael",
                        "dialogo_globo": "Según las crónicas de mi abuela, la escalera de basalto solo aparece cuando baja la marea.",
                        "onomatopeya": "¡SPLASH!",
                        "prompt_panel_sin_texto_en": "Comic panel of crystal lagoon revealing spiral basalt staircase, vibrant lineart, no text",
                        "color_atmosfera_hex": "#184e77",
                    },
                    {
                        "numero": 2,
                        "cartela_narrador": "Las lámparas de ámbar se encienden al paso de los viajeros.",
                        "personaje": "Aria",
                        "dialogo_globo": "Todas estas paredes son murales tallados. No eran fortalezas: eran bibliotecas abiertas para todos.",
                        "onomatopeya": "¡SHIIIING!",
                        "prompt_panel_sin_texto_en": "Underwater glass dome library with warm amber lanterns in comic art style, no letters",
                        "color_atmosfera_hex": "#1e6091",
                    },
                    {
                        "numero": 3,
                        "cartela_narrador": "En el pedestal central descansa un astrolabio intacto.",
                        "personaje": "Kael",
                        "dialogo_globo": "Encaja milimétricamente con nuestra cápsula. Si giramos los tres anillos, proyectará la ruta completa.",
                        "onomatopeya": "¡CLACK!",
                        "prompt_panel_sin_texto_en": "Close-up comic panel of hands aligning brass astrolabe rings emitting teal starlight, no text",
                        "color_atmosfera_hex": "#3a5a40",
                    },
                    {
                        "numero": 4,
                        "cartela_narrador": "Un mapa tridimensional de luz ilumina la bóveda entera.",
                        "personaje": "Aria",
                        "dialogo_globo": "Ya sabemos adónde ir mañana al alba. Nadie volverá a apagar la memoria de esta ciudad.",
                        "onomatopeya": "¡WOOOSH!",
                        "prompt_panel_sin_texto_en": "Heroic comic panel of two protagonists bathed in holographic starlight map, clean art, no text",
                        "color_atmosfera_hex": "#9c6644",
                    },
                ],
            },
        ],
    }


def _pintar_vineta_comic_pil(idx_h: int, idx_v: int, hex_col: str) -> bytes:
    """Ilustra una viñeta limpia estilo cómic entintado (900x620) sin letras deformes para fallback/CI."""
    w, h = 900, 620
    s = (hex_col or "#1b4965").lstrip("#")
    r0, g0, b0 = (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)) if len(s) == 6 else (27, 73, 101)
    img = Image.new("RGB", (w, h), (r0, g0, b0))
    draw = ImageDraw.Draw(img)

    # Cielo degradado y líneas de acción radiales estilo manga/cómic
    for y in range(0, h, 5):
        f = y / h
        draw.rectangle(
            [0, y, w, y + 5],
            fill=(min(255, int(r0 + 55 * f)), min(255, int(g0 + 48 * f)), min(255, int(b0 + 35 * f))),
        )
    cx, cy = 660 - (idx_v % 3) * 180, 220
    draw.ellipse([cx - 95, cy - 95, cx + 95, cy + 95], fill=(255, 228, 156), outline=(18, 22, 30), width=5)

    # Arquitectura estilizada con trazo negro grueso de entintado (inking)
    edificios = [
        (40, 320, 210, 620),
        (230, 260, 410, 620),
        (670, 290, 860, 620),
    ]
    for x1, y1, x2, y2 in edificios:
        draw.rectangle([x1, y1, x2, y2], fill=(22, 34, 48), outline=(10, 14, 20), width=5)

    # Protagonista consistente (chaqueta esmeralda + gafas bronce) con margen superior libre para globos HTML
    px = 450 + ((idx_v + idx_h) % 2) * 70 - 35
    py = 445
    draw.ellipse([px - 34, py - 108, px + 34, py - 40], fill=(242, 210, 182), outline=(12, 16, 22), width=5)
    draw.rectangle([px - 30, py - 88, px + 30, py - 72], fill=(214, 152, 58), outline=(12, 16, 22), width=3)
    draw.polygon(
        [(px - 56, py + 135), (px + 56, py + 135), (px + 36, py - 38), (px - 36, py - 38)],
        fill=(24, 134, 108),
        outline=(12, 16, 22),
        width=5,
    )
    # Marco exterior entintado de viñeta
    draw.rectangle([4, 4, w - 5, h - 5], outline=(12, 16, 22), width=8)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _construir_frontend_lector_webcomic(obra: dict[str, Any], mapa_rutas_vinetas: dict[str, str]) -> dict[str, str]:
    """Construye el sitio web responsivo del Webcómic con globos de diálogo HTML/CSS reales y backend /healthz."""
    datos_cliente = json.loads(json.dumps(obra))
    for h_idx, h in enumerate(datos_cliente["historias"], start=1):
        for v in h["vinetas"]:
            clave = f"{h_idx}_{v['numero']}"
            v["imagen_src"] = mapa_rutas_vinetas[clave]

    primer_src = next(iter(mapa_rutas_vinetas.values()), "vinetas/h1_v1.png")
    titulo_esc = html.escape(datos_cliente["titulo_portal"])
    lema_esc = html.escape(datos_cliente["lema_editorial"])

    # Pre-renderizar también las `<img src="...">` de la primera historia en el DOM inicial para SEO, accesibilidad y G2-Producto
    vinetas_iniciales_html = []
    for v in datos_cliente["historias"][0]["vinetas"]:
        vinetas_iniciales_html.append(
            f"""      <article class="comic-panel">
        <div class="narrator-caption">{html.escape(v['cartela_narrador'])}</div>
        <div class="panel-art-wrap">
          <img src="{html.escape(v['imagen_src'])}" alt="{html.escape(v['cartela_narrador'])}" loading="lazy">
          <span class="sfx-badge">{html.escape(v['onomatopeya'])}</span>
          <div class="speech-bubble">
            <strong class="speaker-tag">{html.escape(v['personaje'])}</strong>
            <p>{html.escape(v['dialogo_globo'])}</p>
          </div>
        </div>
      </article>"""
        )
    ssr_panels = "\n".join(vinetas_iniciales_html)

    css = """*{box-sizing:border-box}
body{margin:0;background:#10151c;color:#f5f7fa;font-family:'Segoe UI',system-ui,-apple-system,sans-serif;line-height:1.5}
.comic-header{background:#17202b;border-bottom:2px solid #2b3b4e;padding:22px 24px;position:sticky;top:0;z-index:20}
.header-inner{max-width:980px;margin:0 auto;display:flex;flex-wrap:wrap;gap:16px;align-items:center;justify-content:space-between}
.brand h1{margin:0;font-size:1.45rem;color:#ffffff;letter-spacing:.01em}
.brand p{margin:4px 0 0;font-size:.92rem;color:#c7d5e5}
.toolbar{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
.tab-btn,.mode-btn{background:#223042;color:#eef4fb;border:1.5px solid #3c5470;border-radius:999px;padding:8px 15px;font-weight:650;cursor:pointer;font-size:.88rem}
.tab-btn.active,.mode-btn.active{background:#f4b942;color:#11161d;border-color:#ffd166}
main{max-width:920px;margin:0 auto;padding:26px 18px 64px}
.story-intro{background:#18222f;border:1px solid #2d4057;border-radius:16px;padding:18px 22px;margin-bottom:24px}
.story-genre{display:inline-block;background:#264653;color:#a8f0e2;padding:3px 11px;border-radius:999px;font-size:.78rem;font-weight:700;text-transform:uppercase}
.story-intro h2{margin:8px 0 6px;font-size:1.35rem;color:#ffffff}
.story-intro p{margin:0;color:#d6e1ee}
.panels-container.webtoon-mode{display:flex;flex-direction:column;gap:28px;max-width:760px;margin:0 auto}
.panels-container.grid-mode{display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:22px}
.comic-panel{background:#ffffff;color:#12161f;border:4px solid #0d1117;border-radius:10px;overflow:hidden;box-shadow:0 14px 32px rgba(0,0,0,.42)}
.narrator-caption{background:#fff3b0;color:#18181b;border-bottom:3px solid #12161f;padding:9px 14px;font-weight:700;font-size:.92rem;letter-spacing:.01em}
.panel-art-wrap{position:relative;background:#1b2636}
.panel-art-wrap img{display:block;width:100%;height:auto}
.sfx-badge{position:absolute;top:14px;right:14px;background:#e63946;color:#ffffff;border:3px solid #11161d;padding:4px 12px;font-weight:900;font-size:.9rem;transform:rotate(5deg);box-shadow:3px 3px 0 #11161d}
.speech-bubble{position:relative;background:#ffffff;color:#11161d;border-top:3px solid #11161d;padding:14px 18px}
.speaker-tag{display:inline-block;background:#11161d;color:#ffffff;padding:2px 10px;border-radius:999px;font-size:.78rem;margin-bottom:6px;text-transform:uppercase;letter-spacing:.04em}
.speech-bubble p{margin:0;font-size:1rem;font-weight:600;color:#11161d}
.story-footer-nav{display:flex;justify-content:space-between;align-items:center;margin-top:30px;padding-top:18px;border-top:1px solid #2b3b4e}
"""

    js = f"""const CATALOGO_COMIC = {json.dumps(datos_cliente, ensure_ascii=False)};
let historiaIdx = 0;
let modoLectura = "webtoon";

function crearNodo(tag, clase, texto) {{
  const el = document.createElement(tag);
  if (clase) el.className = clase;
  if (texto != null) el.textContent = texto;
  return el;
}}

function renderizarPestanas() {{
  const nav = document.getElementById("storyTabs");
  nav.replaceChildren();
  CATALOGO_COMIC.historias.forEach((h, idx) => {{
    const b = crearNodo("button", "tab-btn" + (idx === historiaIdx ? " active" : ""), h.titulo);
    b.type = "button";
    b.onclick = () => {{ historiaIdx = idx; actualizarVista(); window.scrollTo({{top: 0, behavior: "smooth"}}); }};
    nav.appendChild(b);
  }});
}}

function renderizarHistoria() {{
  const h = CATALOGO_COMIC.historias[historiaIdx];
  document.getElementById("storyGenre").textContent = h.genero;
  document.getElementById("storyHeading").textContent = h.titulo;
  document.getElementById("storySynopsis").textContent = h.sinopsis;

  const cont = document.getElementById("panelsStage");
  cont.className = "panels-container " + (modoLectura === "webtoon" ? "webtoon-mode" : "grid-mode");
  cont.replaceChildren();

  for (const v of h.vinetas) {{
    const art = crearNodo("article", "comic-panel");
    art.appendChild(crearNodo("div", "narrator-caption", v.cartela_narrador));

    const wrap = crearNodo("div", "panel-art-wrap");
    const img = document.createElement("img");
    img.src = v.imagen_src;
    img.alt = v.cartela_narrador;
    wrap.appendChild(img);
    if (v.onomatopeya) {{
      wrap.appendChild(crearNodo("span", "sfx-badge", v.onomatopeya));
    }}

    const bubble = crearNodo("div", "speech-bubble");
    bubble.appendChild(crearNodo("strong", "speaker-tag", v.personaje));
    bubble.appendChild(crearNodo("p", "", v.dialogo_globo));
    wrap.appendChild(bubble);

    art.appendChild(wrap);
    cont.appendChild(art);
  }}
  document.getElementById("pageCounter").textContent =
    `Historia ${{historiaIdx + 1}} de ${{CATALOGO_COMIC.historias.length}} · ${{h.vinetas.length}} viñetas ilustradas`;
}}

function actualizarVista() {{
  renderizarPestanas();
  renderizarHistoria();
  document.getElementById("btnWebtoon").classList.toggle("active", modoLectura === "webtoon");
  document.getElementById("btnPaginas").classList.toggle("active", modoLectura === "paginas");
}}

document.addEventListener("DOMContentLoaded", () => {{
  document.getElementById("btnWebtoon").onclick = () => {{ modoLectura = "webtoon"; actualizarVista(); }};
  document.getElementById("btnPaginas").onclick = () => {{ modoLectura = "paginas"; actualizarVista(); }};
  document.getElementById("prevStoryBtn").onclick = () => {{
    historiaIdx = (historiaIdx - 1 + CATALOGO_COMIC.historias.length) % CATALOGO_COMIC.historias.length;
    actualizarVista();
  }};
  document.getElementById("nextStoryBtn").onclick = () => {{
    historiaIdx = (historiaIdx + 1) % CATALOGO_COMIC.historias.length;
    actualizarVista();
  }};
  actualizarVista();
}});
"""

    h0 = datos_cliente["historias"][0]
    index_html = f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{titulo_esc}</title>
  <link rel="stylesheet" href="estilos_comic.css">
</head>
<body>
  <header class="comic-header">
    <div class="header-inner">
      <div class="brand">
        <h1>{titulo_esc}</h1>
        <p>{lema_esc}</p>
      </div>
      <div class="toolbar">
        <div id="storyTabs" role="tablist" aria-label="Historias disponibles"></div>
        <button type="button" id="btnWebtoon" class="mode-btn active">Modo Webtoon Vertical</button>
        <button type="button" id="btnPaginas" class="mode-btn">Modo Página de Cómic</button>
      </div>
    </div>
  </header>

  <main>
    <section class="story-intro" aria-live="polite">
      <span id="storyGenre" class="story-genre">{html.escape(h0['genero'])}</span>
      <h2 id="storyHeading">{html.escape(h0['titulo'])}</h2>
      <p id="storySynopsis">{html.escape(h0['sinopsis'])}</p>
    </section>

    <section id="panelsStage" class="panels-container webtoon-mode" aria-label="Viñetas de la historia">
{ssr_panels}
    </section>

    <nav class="story-footer-nav" aria-label="Navegación entre historias">
      <button type="button" id="prevStoryBtn" class="tab-btn">← Historia anterior</button>
      <span id="pageCounter">{len(h0['vinetas'])} viñetas ilustradas</span>
      <button type="button" id="nextStoryBtn" class="tab-btn">Siguiente historia →</button>
    </nav>
  </main>

  <script src="lector_comic.js"></script>
</body>
</html>
"""

    server_py = f'''"""Servidor web autocontenido para el Portal de Webcómic e Historias Ilustradas."""
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

BASE = Path(__file__).resolve().parent
app = FastAPI(title={datos_cliente["titulo_portal"]!r})


@app.get("/healthz")
def healthz():
    return {{"status": "ok", "historias": {len(datos_cliente["historias"])}}}


@app.get("/")
def home():
    return HTMLResponse((BASE / "index.html").read_text(encoding="utf-8"))


@app.get("/estilos_comic.css")
def styles():
    return FileResponse(BASE / "estilos_comic.css", media_type="text/css")


@app.get("/lector_comic.js")
def reader_js():
    return FileResponse(BASE / "lector_comic.js", media_type="application/javascript")


@app.get("/vinetas/{{nombre}}")
def panel_image(nombre: str):
    limpio = Path(nombre).name
    archivo = BASE / "vinetas" / limpio
    if not archivo.is_file():
        raise HTTPException(404, "Viñeta no encontrada.")
    return FileResponse(archivo, media_type="image/png")
'''

    test_py = f'''import unittest
from pathlib import Path
from fastapi.testclient import TestClient
import server


class TestPortalWebcomic(unittest.TestCase):
    def test_healthz_portal_y_vinetas(self):
        with TestClient(server.app) as client:
            r_h = client.get("/healthz")
            self.assertEqual(r_h.status_code, 200)
            self.assertEqual(r_h.json()["status"], "ok")

            r_idx = client.get("/")
            self.assertEqual(r_idx.status_code, 200)
            self.assertIn("speech-bubble", r_idx.text)

            r_img = client.get("/{primer_src}")
            self.assertEqual(r_img.status_code, 200)
            self.assertTrue(r_img.content.startswith(b"\\x89PNG"))


if __name__ == "__main__":
    unittest.main()
'''
    return {
        "index.html": index_html,
        "estilos_comic.css": css,
        "lector_comic.js": js,
        "server.py": server_py,
        "test_webcomic.py": test_py,
    }


def producir_webcomic_comercial(
    *,
    task_id: str,
    objetivo: str,
    contexto_creativo_interno: str = "",
    fn_invocar_llm: Any | None = None,
) -> dict[str, Any]:
    """Ejecuta el pipeline completo de Página Web tipo Cómic / Webtoon con historias y viñetas reales."""
    offline = (os.getenv("OR27_EMPRESAS_MODO_OFFLINE") or "").strip() == "1"
    obra = None
    modelo_autor = "plantilla-webcomic-determinista"

    if not offline and callable(fn_invocar_llm):
        prompt_wc = (
            "Eres el Director Editorial y Guionista Jefe de un estudio de Webtoon y novela gráfica digital.\n"
            "Crea un portal con múltiples historias originales, cada una dividida en viñetas visuales impactantes.\n"
            "REGLAS ESTRICTAS:\n"
            f"- Cada `dialogo_globo` debe tener MÁXIMO {MAX_PALABRAS_GLOBO_COMIC} palabras.\n"
            "- `prompt_panel_sin_texto_en` debe pedir ilustración pura SIN texto ni globos pintados dentro de la imagen.\n"
            "- PROHIBIDO mencionar sistemas internos, IA, prompts o jerga de software.\n"
            f"Contexto creativo interno: {contexto_creativo_interno[:1400]}\n"
            f"Encargo del cliente: {objetivo[:1400]}"
        )
        salida, mod = fn_invocar_llm("claude", prompt_wc, ESQUEMA_WEBCOMIC)
        if isinstance(salida, dict) and salida.get("historias"):
            obra = salida
            modelo_autor = mod

    if obra is None:
        obra = _guion_webcomic_respaldo(objetivo)

    ok_in, _ = validar_guion_como_input_webcomic(obra)
    if not ok_in:
        obra = sanear_guion_webcomic(obra)

    ok_vertex = False
    if not offline:
        try:
            from . import multimodal_gcp

            ok_vertex, _ = multimodal_gcp.gcp_multimodal_disponible()
        except Exception:
            ok_vertex = False

    archivos: dict[str, str | bytes] = {}
    mapa_rutas: dict[str, str] = {}
    textos_visibles = [obra["titulo_portal"], obra["lema_editorial"]]

    with tempfile.TemporaryDirectory(prefix="or27-webcomic-") as tmp_str:
        tmp = Path(tmp_str)
        ruta_hoja = tmp / "hoja_personaje_canonica.png"
        if ok_vertex:
            try:
                from . import multimodal_gcp

                png_h, _ = multimodal_gcp.generar_imagen_gcp(
                    f"Comic character model sheet, clean lines, expressive faces, zero text: {obra['hoja_personaje_en']}"
                )
                ruta_hoja.write_bytes(png_h)
            except Exception:
                ruta_hoja.write_bytes(_pintar_vineta_comic_pil(0, 0, "#1b4965"))
        else:
            ruta_hoja.write_bytes(_pintar_vineta_comic_pil(0, 0, "#1b4965"))

        archivos["personajes/hoja_personaje_canonica.png"] = ruta_hoja.read_bytes()

        for h_idx, h in enumerate(obra["historias"], start=1):
            textos_visibles.extend([h["titulo"], h["sinopsis"]])
            for v in h["vinetas"]:
                v_num = int(v["numero"])
                rel_img = f"vinetas/h{h_idx}_v{v_num}.png"
                mapa_rutas[f"{h_idx}_{v_num}"] = rel_img
                textos_visibles.extend([v["cartela_narrador"], v["dialogo_globo"]])

                png_panel = None
                if ok_vertex:
                    try:
                        from . import multimodal_gcp

                        p_en = (
                            f"{obra['hoja_personaje_en']}. Sequential comic panel: {v['prompt_panel_sin_texto_en']}. "
                            "Pure illustration ONLY, strictly NO speech bubbles, NO text, NO letters inside artwork."
                        )
                        png_panel, _ = multimodal_gcp.generar_imagen_gcp(p_en, referencias=[ruta_hoja])
                    except Exception:
                        png_panel = None
                if not png_panel:
                    png_panel = _pintar_vineta_comic_pil(h_idx, v_num, v.get("color_atmosfera_hex", "#1b4965"))
                archivos[rel_img] = png_panel

        sitio = _construir_frontend_lector_webcomic(obra, mapa_rutas)
        archivos.update(sitio)

        # Escribir temporalmente para correr la auditoría física G2-Producto verificando que cada <img> exista
        for rel, cont in archivos.items():
            dest = tmp / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(cont, bytes):
                dest.write_bytes(cont)
            else:
                dest.write_text(cont, encoding="utf-8")

        g2_prod = corp.auditar_producto_comercial_universal(
            linea_producto="webcomic_historias_web",
            ruta_producto_principal=tmp / "index.html",
            textos_audibles_o_visibles=textos_visibles,
            carpeta_resultado=tmp,
        )

    return {
        "nombre_producto_principal": "index.html",
        "titulo_obra": obra["titulo_portal"],
        "subtitulo_obra": obra["lema_editorial"],
        "modelo_autor": modelo_autor,
        "total_historias": len(obra["historias"]),
        "total_vinetas": len(mapa_rutas),
        "g2_producto": g2_prod,
        "archivos": archivos,
    }
