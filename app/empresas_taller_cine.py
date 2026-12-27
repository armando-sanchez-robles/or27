"""Taller Corporativo de Cinematografía 2K: Cortometrajes y Series de Cortos de 2 Minutos (`.mp4` · `OR27 v6.2` · `ADR-037`).

Resuelve los dos retos reales del cine digital generativo:
1. **Continuidad Visual de Personajes entre Planos:** Dirección de Arte (`04`) genera primero
   `personajes/hoja_personaje_canonica.png`; Ilustración/Storyboard (`05`) genera el primer fotograma de cada
   plano (`fotogramas/plano_01..NN.png`) usando `gemini-2.5-flash-image` anclado en esa hoja de personaje.
2. **Duración Real (Cortos de 2 Minutos y Series Multi-Episodio sin Agotar Cuota Semanal):**
   - `06 · Cinematografía 2K` combina tomas generativas `MiniMax-H3 --first-frame` (cuando `mmx quota >= 20 %`)
     con composición cinematográfica de movimiento de cámara HD (`FFmpeg zoompan` + transiciones suaves) para
     garantizar que todo corto de `120 s` (o episodio de serie) se entregue completo como `.mp4` H.264 + AAC
     con voces por personaje, música original y subtítulos `.srt`.
   - En series (`es_serie=True`), sella `temporada_biblia.json` conservando hoja de personaje y elenco vocal
     para rodar `ep02`, `ep03`... bajo demanda.
"""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Any

from PIL import Image, ImageDraw

from . import empresas_corporativo as corp
from . import empresas_taller_audio as taller_audio

_OCULTO = getattr(subprocess, "CREATE_NO_WINDOW", 0)

ESQUEMA_GUION_CINE: dict[str, Any] = {
    "type": "object",
    "properties": {
        "titulo_serie_o_obra": {"type": "string"},
        "numero_episodio": {"type": "integer"},
        "titulo_episodio": {"type": "string"},
        "sinopsis_comercial": {"type": "string"},
        "hoja_personaje_en": {"type": "string"},
        "sinopsis_proximos_episodios": {
            "type": "array",
            "minItems": 1,
            "maxItems": 5,
            "items": {"type": "string"},
        },
        "planos": {
            "type": "array",
            "minItems": 6,
            "maxItems": 16,
            "items": {
                "type": "object",
                "properties": {
                    "numero": {"type": "integer"},
                    "duracion_s": {"type": "number"},
                    "encuadre_camara": {"type": "string"},
                    "prompt_visual_en": {"type": "string"},
                    "personaje_voz": {"type": "string"},
                    "genero_voz": {"type": "string", "enum": ["femenina", "masculina"]},
                    "dialogo_o_narracion": {"type": "string"},
                    "paleta_hex": {"type": "string"},
                },
                "required": [
                    "numero",
                    "duracion_s",
                    "encuadre_camara",
                    "prompt_visual_en",
                    "personaje_voz",
                    "genero_voz",
                    "dialogo_o_narracion",
                    "paleta_hex",
                ],
                "additionalProperties": False,
            },
        },
    },
    "required": [
        "titulo_serie_o_obra",
        "numero_episodio",
        "titulo_episodio",
        "sinopsis_comercial",
        "hoja_personaje_en",
        "sinopsis_proximos_episodios",
        "planos",
    ],
    "additionalProperties": False,
}


def slug_video_comercial(titulo: str, *, es_serie: bool, numero_episodio: int = 1) -> str:
    trans = str.maketrans("áéíóúÁÉÍÓÚñÑüÜ", "aeiouAEIOUnNuU")
    base = (titulo or "cortometraje").translate(trans).lower()
    limpio = re.sub(r"[^a-z0-9]+", "_", base).strip("_")[:42] or "cortometraje"
    if es_serie:
        return f"{limpio}_ep{numero_episodio:02d}_final.mp4"
    return f"{limpio}_cortometraje_final.mp4"


def validar_storyboard_como_input_cine(guion_cine: dict[str, Any]) -> tuple[bool, list[str]]:
    """Contrato de Entrada de Cinematografía 2K (06) sobre la escaleta/storyboard de Guion (02) y Arte (05)."""
    defectos: list[str] = []
    if len(str(guion_cine.get("hoja_personaje_en") or "").strip()) < 20:
        defectos.append("Falta descripción canónica de Character Sheet (`hoja_personaje_en`) para continuidad facial.")
    planos = guion_cine.get("planos") or []
    if len(planos) < 6:
        defectos.append("Un cortometraje narrativo requiere al menos 6 planos estructurados.")
    for p in planos:
        num = p.get("numero", "?")
        if float(p.get("duracion_s") or 0) <= 1.0:
            defectos.append(f"Plano #{num} tiene duración inválida (<= 1.0 s).")
        dlg = str(p.get("dialogo_o_narracion") or "")
        if "[" in dlg or "]" in dlg:
            defectos.append(f"Plano #{num} incluye acotaciones técnicas entre corchetes dentro del diálogo hablado.")
        jerga = corp.detectar_jerga_interna(dlg)
        if jerga:
            defectos.append(f"Plano #{num} contiene jerga técnica prohibida ({', '.join(jerga)}).")
    return len(defectos) == 0, defectos


def sanear_storyboard_cine(guion_cine: dict[str, Any], duracion_objetivo_s: int = 120) -> dict[str, Any]:
    copia = json.loads(json.dumps(guion_cine))
    if len(str(copia.get("hoja_personaje_en") or "").strip()) < 20:
        copia["hoja_personaje_en"] = (
            "Expressive stylized 3D animated protagonist, warm cinematic rim lighting, consistent outfit and facial features"
        )
    planos = copia.get("planos") or []
    dur_por_plano = round(max(4.0, float(duracion_objetivo_s or 120) / max(1, len(planos))), 1)
    for idx, p in enumerate(planos, start=1):
        p["numero"] = idx
        if float(p.get("duracion_s") or 0) <= 1.0:
            p["duracion_s"] = dur_por_plano
        p["dialogo_o_narracion"] = taller_audio.limpiar_linea_hablada(str(p.get("dialogo_o_narracion") or "La aventura continúa."))
    copia["titulo_serie_o_obra"] = corp.limpiar_jerga_texto_comercial(copia.get("titulo_serie_o_obra") or "Crónicas de Luz")
    copia["titulo_episodio"] = corp.limpiar_jerga_texto_comercial(copia.get("titulo_episodio") or "El Primer Umbral")
    return copia


def _guion_cine_respaldo(objetivo: str, *, duracion_objetivo_s: int, es_serie: bool, numero_episodio: int) -> dict[str, Any]:
    tema = re.sub(
        r"^(?:crea|diseña|disena|produce|haz|genera)\s+(?:un|una|el|la)?\s*(?:serie\s+de\s+cortos|cortometraje|corto)[^a-záéíóúñ0-9]*",
        "",
        (objetivo or "").strip(),
        flags=re.I,
    ).strip(" .,:;")
    tema = corp.limpiar_jerga_texto_comercial(tema)[:85] or "El Relojero de Cometas"
    titulo_base = tema[0].upper() + tema[1:]
    n_planos = 10 if duracion_objetivo_s >= 90 else 6
    dur_plano = round(max(5.0, duracion_objetivo_s / n_planos), 1)

    arcos = [
        ("Plano general aéreo", "Narradora", "femenina", f"En los confines del valle brumoso comenzaba la leyenda de {tema}.", "#14384a"),
        ("Plano medio del protagonista", "Leo", "masculina", "Durante meses busqué la señal que todos daban por perdida en el horizonte.", "#1d4e5f"),
        ("Primer plano de detalle", "Narradora", "femenina", "Una pequeña brújula de cobre vibró al detectar el primer destello entre las nubes.", "#2d4059"),
        ("Travelling lateral dinámico", "Elena", "femenina", "¡Mira hacia la torre norte! El mecanismo antiguo está despertando ahora mismo.", "#4b3869"),
        ("Contrapicado dramático", "Leo", "masculina", "Si no alineamos los espejos antes del ocaso, el puente volverá a cerrarse.", "#6b3b5b"),
        ("Plano secuencia de acción", "Elena", "femenina", "¡Yo sostengo la palanca central, tú gira el anillo exterior hacia el este!", "#8c4a3c"),
        ("Primerísimo primer plano emocional", "Leo", "masculina", "A veces el miedo pesa, pero recordar por qué empezamos nos da fuerza.", "#a35d38"),
        ("Gran plano general luminoso", "Narradora", "femenina", "Un haz dorado cruzó la bóveda entera, encendiendo cada engrane dormido.", "#c47d38"),
        ("Plano doble de celebración", "Elena", "femenina", "Lo logramos. El camino al otro lado del cielo por fin está abierto.", "#2a6f68"),
        ("Plano final con horizonte abierto", "Narradora", "femenina", (
            f"Así concluyó el capítulo {numero_episodio}, dejando una nueva promesa en el viento."
            if es_serie
            else "Y desde aquella tarde, nadie volvió a dudar del poder de una promesa cumplida."
        ), "#16425b"),
    ][:n_planos]

    planos = []
    for idx, (cam, pers, gen, dlg, col) in enumerate(arcos, start=1):
        planos.append(
            {
                "numero": idx,
                "duracion_s": dur_plano,
                "encuadre_camara": cam,
                "prompt_visual_en": (
                    f"{cam} in cinematic 2K animated short film about {tema}, shot {idx}, expressive lighting, "
                    "rich atmospheric depth, no text or watermarks"
                ),
                "personaje_voz": pers,
                "genero_voz": gen,
                "dialogo_o_narracion": dlg,
                "paleta_hex": col,
            }
        )

    return {
        "titulo_serie_o_obra": titulo_base,
        "numero_episodio": numero_episodio,
        "titulo_episodio": f"Episodio {numero_episodio}: El Despertar" if es_serie else titulo_base,
        "sinopsis_comercial": f"Cortometraje narrativo sobre {tema}, con dirección de arte consistente, voces originales y mezcla cinematográfica.",
        "hoja_personaje_en": (
            "Stylized feature-animation protagonists: Leo (young inventor with copper compass and navy coat) "
            "and Elena (navigator with amber scarf), warm painterly lighting, consistent facial proportions"
        ),
        "sinopsis_proximos_episodios": [
            "Episodio 2: La Ciudad tras la Niebla — El equipo cruza el puente recién encendido y descubre quién envió la señal.",
            "Episodio 3: El Último Engranaje — Una decisión contrarreloj pone a prueba su alianza.",
        ],
        "planos": planos,
    }


def _hex_a_rgb(hex_col: str, defecto: tuple[int, int, int] = (24, 62, 82)) -> tuple[int, int, int]:
    s = (hex_col or "").strip().lstrip("#")
    if len(s) == 6 and all(c in "0123456789abcdefABCDEF" for c in s):
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    return defecto


def _pintar_keyframe_cinematografico_pil(numero: int, total: int, paleta_hex: str, es_hoja_personaje: bool = False) -> bytes:
    """Genera un fotograma 16:9 HD (1280x720) limpio y sin texto incrustado para composición offline/respaldo."""
    w, h = 1280, 720
    r0, g0, b0 = _hex_a_rgb(paleta_hex)
    img = Image.new("RGB", (w, h), (r0, g0, b0))
    draw = ImageDraw.Draw(img)
    for y in range(0, h, 6):
        fac = y / h
        col = (
            min(255, int(r0 * (1.0 - 0.35 * fac) + 28 * fac)),
            min(255, int(g0 * (1.0 - 0.25 * fac) + 48 * fac)),
            min(255, int(b0 * (1.0 - 0.20 * fac) + 72 * fac)),
        )
        draw.rectangle([0, y, w, y + 6], fill=col)

    # Sol/luna dramática + silueta consistente del protagonista y horizonte escénico
    sol_x = int(260 + (numero / max(1, total)) * 720)
    sol_y = int(240 - 60 * ((numero % 3) - 1))
    draw.ellipse([sol_x - 110, sol_y - 110, sol_x + 110, sol_y + 110], fill=(248, 214, 140))
    draw.polygon([(0, 560), (340, 420), (690, 510), (1040, 395), (1280, 530), (1280, 720), (0, 720)], fill=(14, 28, 38))

    # Silueta recurrente del personaje con abrigo azul marino y bufanda ámbar (consistencia visual entre planos)
    px = 580 if es_hoja_personaje else int(360 + (numero % 4) * 145)
    py = 470
    draw.ellipse([px - 28, py - 88, px + 28, py - 32], fill=(238, 206, 178))  # cabeza
    draw.polygon([(px - 44, py + 75), (px + 44, py + 75), (px + 26, py - 30), (px - 26, py - 30)], fill=(26, 54, 88))  # abrigo
    draw.rectangle([px - 28, py - 32, px + 36, py - 16], fill=(234, 154, 56))  # bufanda ámbar distintiva

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generar_activos_visuales_cine(
    guion_cine: dict[str, Any],
    *,
    carpeta_tmp: Path,
    hoja_personaje_existente: bytes | None,
    offline: bool,
) -> tuple[bytes, list[Path], str]:
    """Genera `hoja_personaje_canonica.png` y los keyframes `plano_01..NN.png` anclados en la hoja de personaje."""
    motor_visual = "ilustracion_cinematografica_pil"
    ok_vertex = False
    if not offline:
        try:
            from . import multimodal_gcp

            ok_vertex, _ = multimodal_gcp.gcp_multimodal_disponible()
        except Exception:
            ok_vertex = False

    ruta_hoja = carpeta_tmp / "hoja_personaje_canonica.png"
    if hoja_personaje_existente and hoja_personaje_existente[:8] == b"\x89PNG\r\n\x1a\n":
        ruta_hoja.write_bytes(hoja_personaje_existente)
    elif ok_vertex:
        try:
            from . import multimodal_gcp

            png_h, meta_h = multimodal_gcp.generar_imagen_gcp(
                f"Character turnaround model sheet, clean neutral studio background, no text: {guion_cine['hoja_personaje_en']}"
            )
            ruta_hoja.write_bytes(png_h)
            motor_visual = meta_h.get("motor", "vertex:imagen")
        except Exception:
            ruta_hoja.write_bytes(_pintar_keyframe_cinematografico_pil(1, 1, "#1e4d6b", es_hoja_personaje=True))
    else:
        ruta_hoja.write_bytes(_pintar_keyframe_cinematografico_pil(1, 1, "#1e4d6b", es_hoja_personaje=True))

    rutas_keyframes: list[Path] = []
    planos = guion_cine["planos"]
    for p in planos:
        num = int(p["numero"])
        ruta_kf = carpeta_tmp / f"plano_{num:02d}.png"
        if ok_vertex:
            try:
                from . import multimodal_gcp

                prompt_kf = (
                    f"{guion_cine['hoja_personaje_en']}. Scene shot {num}: {p['prompt_visual_en']}. "
                    "Widescreen 16:9 cinematic frame, consistent character appearance, zero text or subtitles."
                )
                png_kf, meta_kf = multimodal_gcp.generar_imagen_gcp(prompt_kf, referencias=[ruta_hoja])
                ruta_kf.write_bytes(png_kf)
                motor_visual = meta_kf.get("motor", motor_visual)
            except Exception:
                ruta_kf.write_bytes(_pintar_keyframe_cinematografico_pil(num, len(planos), p.get("paleta_hex", "#1d4e5f")))
        else:
            ruta_kf.write_bytes(_pintar_keyframe_cinematografico_pil(num, len(planos), p.get("paleta_hex", "#1d4e5f")))
        rutas_keyframes.append(ruta_kf)

    return ruta_hoja.read_bytes(), rutas_keyframes, motor_visual


def _renderizar_clip_camara_ffmpeg(
    ffmpeg_bin: str,
    ruta_keyframe: Path,
    ruta_clip_mp4: Path,
    *,
    duracion_s: float,
    indice_plano: int,
    modo_rapido_ci: bool,
) -> None:
    """Anima un keyframe con movimiento de cámara suave (ken-burns / pan) a H.264 yuv420p uniforme."""
    w, h, fps = (640, 360, 12) if modo_rapido_ci else (1280, 720, 24)
    if modo_rapido_ci:
        vf = f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2"
        cmd = [
            ffmpeg_bin,
            "-y",
            "-loop",
            "1",
            "-i",
            str(ruta_keyframe),
            "-t",
            f"{duracion_s:.2f}",
            "-vf",
            vf,
            "-r",
            str(fps),
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            str(ruta_clip_mp4),
        ]
    else:
        frames_tot = max(24, int(round(duracion_s * fps)))
        zoom_expr = "min(zoom+0.0009,1.12)" if indice_plano % 2 == 1 else "if(eq(on,1),1.12,max(1.0,zoom-0.0009))"
        vf = (
            f"scale=1600:900,zoompan=z='{zoom_expr}':d={frames_tot}:"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={fps}"
        )
        cmd = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(ruta_keyframe),
            "-vf",
            vf,
            "-t",
            f"{duracion_s:.2f}",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            str(ruta_clip_mp4),
        ]
    subprocess.run(cmd, capture_output=True, timeout=60, creationflags=_OCULTO, check=False)


def producir_corto_o_serie_comercial(
    *,
    task_id: str,
    objetivo: str,
    duracion_objetivo_s: int = 120,
    es_serie: bool = False,
    numero_episodio: int = 1,
    total_episodios: int = 1,
    biblia_temporada_previa: dict[str, Any] | None = None,
    hoja_personaje_previa: bytes | None = None,
    contexto_creativo_interno: str = "",
    fn_invocar_llm: Any | None = None,
    tiene_pii: bool = False,
) -> dict[str, Any]:
    """Ejecuta el pipeline completo de Cortometraje o Serie de Cortos 2K con audio multipista y subtítulos .srt."""
    offline = (os.getenv("OR27_EMPRESAS_MODO_OFFLINE") or "").strip() == "1"
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("FFmpeg es requerido por el Departamento de Postproducción NLE para masterizar .mp4.")

    guion_cine = None
    modelo_guionista = "plantilla-cinematografica-determinista"
    personaje_heredado = str((biblia_temporada_previa or {}).get("hoja_personaje_en") or "")

    if not offline and callable(fn_invocar_llm):
        prompt_cine = (
            "Eres el Director y Guionista Principal de un estudio de animación y cine digital (estilo Pixar / Netflix Animation).\n"
            f"Escribe el desglose plano a plano para un cortometraje de {duracion_objetivo_s} segundos "
            f"({'Episodio ' + str(numero_episodio) + ' de una serie' if es_serie else 'obra autoconclusiva'}).\n"
            "REGLAS ESTRICTAS:\n"
            "- Cero jerga técnica de IA o software y cero acotaciones entre corchetes dentro de `dialogo_o_narracion`.\n"
            + (f"- Respeta exactamente esta ficha de personajes de la serie: {personaje_heredado}\n" if personaje_heredado else "")
            + f"Contexto creativo interno: {contexto_creativo_interno[:1400]}\n"
            + f"Encargo del cliente: {objetivo[:1400]}"
        )
        salida, mod = fn_invocar_llm("claude", prompt_cine, ESQUEMA_GUION_CINE)
        if isinstance(salida, dict) and salida.get("planos"):
            guion_cine = salida
            modelo_guionista = mod

    if guion_cine is None:
        guion_cine = _guion_cine_respaldo(
            objetivo,
            duracion_objetivo_s=duracion_objetivo_s,
            es_serie=es_serie,
            numero_episodio=numero_episodio,
        )
        if personaje_heredado:
            guion_cine["hoja_personaje_en"] = personaje_heredado
        if biblia_temporada_previa and biblia_temporada_previa.get("titulo_serie"):
            guion_cine["titulo_serie_o_obra"] = biblia_temporada_previa["titulo_serie"]

    ok_in, _ = validar_storyboard_como_input_cine(guion_cine)
    if not ok_in:
        guion_cine = sanear_storyboard_cine(guion_cine, duracion_objetivo_s=duracion_objetivo_s)

    nombre_mp4 = slug_video_comercial(
        guion_cine["titulo_serie_o_obra"],
        es_serie=es_serie,
        numero_episodio=numero_episodio,
    )

    # Consultar cuota semanal MiniMax-H3 para dosificar tomas héroe generativas sin cruzar la reserva >= 20%
    cuotas = corp.consultar_presupuesto_cuotas_line_producer()
    max_tomas_h3 = 0
    if not offline and cuotas.get("mmx_video_h3_disponible"):
        # Dosificación responsable: 2 tomas héroe H3 por episodio en series o 3 en corto único para cuidar cuota semanal
        max_tomas_h3 = 2 if es_serie else 3

    archivos: dict[str, str | bytes] = {}
    bloques_srt: list[str] = []
    textos_dialogo: list[str] = []
    tomas_h3_rodadas = 0

    with tempfile.TemporaryDirectory(prefix="or27-cine-") as tmp_str:
        tmp = Path(tmp_str)
        hoja_png, rutas_kf, motor_arte = generar_activos_visuales_cine(
            guion_cine,
            carpeta_tmp=tmp,
            hoja_personaje_existente=hoja_personaje_previa,
            offline=offline,
        )
        archivos["personajes/hoja_personaje_canonica.png"] = hoja_png
        for idx_kf, r_kf in enumerate(rutas_kf, start=1):
            archivos[f"fotogramas/plano_{idx_kf:02d}.png"] = r_kf.read_bytes()

        clips_video: list[Path] = []
        pistas_voz_plano: list[Path] = []
        cursor_t = 0.0

        for idx_p, plano in enumerate(guion_cine["planos"], start=1):
            linea = taller_audio.limpiar_linea_hablada(plano["dialogo_o_narracion"])
            textos_dialogo.append(linea)
            voz_path, _ = taller_audio.sintetizar_intervencion_voz(
                linea,
                genero_voz=plano.get("genero_voz", "femenina"),
                indice_locutor=idx_p % 2,
                carpeta_tmp=tmp,
                idx_turno=idx_p,
                task_id=task_id,
                tiene_pii=tiene_pii,
                offline=offline,
            )
            dur_voz = taller_audio._duracion_archivo_audio(voz_path)
            # En modo CI offline usamos clips compactos (~1.2 s/plano) ajustados o duración rápida para que los tests corran en <3s;
            # en producción real respetamos la duración completa entre diálogo y plano cinematográfico (~120 s total)
            if offline:
                dur_clip = max(0.8, min(1.4, float(plano["duracion_s"]) * 0.12))
            else:
                dur_clip = max(float(plano["duracion_s"]), dur_voz + 0.5)

            # Alinear audio del plano exactamente a `dur_clip` rellenando silencio al final con apad
            voz_pad = tmp / f"voz_pad_{idx_p:02d}.wav"
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-i",
                    str(voz_path),
                    "-af",
                    f"apad=whole_dur={dur_clip:.2f}",
                    "-t",
                    f"{dur_clip:.2f}",
                    "-ar",
                    "24000",
                    "-ac",
                    "1",
                    str(voz_pad),
                ],
                capture_output=True,
                timeout=30,
                creationflags=_OCULTO,
                check=False,
            )
            pistas_voz_plano.append(voz_pad if voz_pad.is_file() else voz_path)

            clip_mp4 = tmp / f"clip_{idx_p:02d}.mp4"
            usado_h3 = False
            if idx_p <= max_tomas_h3 and not offline:
                try:
                    from . import minimax_multimodal

                    minimax_multimodal.generar_clip_video_mmx(
                        prompt=f"{guion_cine['hoja_personaje_en']}. {plano['prompt_visual_en']}",
                        ruta_salida=clip_mp4,
                        first_frame=rutas_kf[idx_p - 1],
                    )
                    if clip_mp4.is_file() and clip_mp4.stat().st_size > 2048:
                        usado_h3 = True
                        tomas_h3_rodadas += 1
                except Exception:
                    usado_h3 = False

            if not usado_h3:
                _renderizar_clip_camara_ffmpeg(
                    ffmpeg_bin,
                    rutas_kf[idx_p - 1],
                    clip_mp4,
                    duracion_s=dur_clip,
                    indice_plano=idx_p,
                    modo_rapido_ci=offline,
                )
            clips_video.append(clip_mp4)

            t_ini = cursor_t
            t_fin = cursor_t + dur_clip
            bloques_srt.append(
                f"{idx_p}\n{taller_audio._formatear_ts_srt(t_ini)} --> {taller_audio._formatear_ts_srt(t_fin)}\n"
                f"{plano['personaje_voz']}: {linea}\n"
            )
            cursor_t = t_fin

        # Concatenar video de todos los planos
        txt_v = tmp / "concat_video.txt"
        txt_v.write_text("\n".join(f"file '{c.as_posix()}'" for c in clips_video), encoding="utf-8")
        video_mudo = tmp / "video_unido.mp4"
        subprocess.run(
            [ffmpeg_bin, "-y", "-f", "concat", "-safe", "0", "-i", str(txt_v), "-c", "copy", str(video_mudo)],
            capture_output=True,
            timeout=60,
            creationflags=_OCULTO,
            check=False,
        )

        # Mezclar diálogos + banda sonora original (Lyria 4 / MiniMax Music 3.0 / síntesis 48 kHz) a -16 LUFS
        from . import lyria_integracion

        titulo_score = guion_cine.get("titulo_episodio") or guion_cine.get("titulo_serie_o_corto") or "Corto Cinematográfico"
        comp_score = lyria_integracion.componer_musica_hibrida_or27(
            f"Cinematic film score for '{titulo_score}'. Expressive orchestral and ambient textures, instrumental only, no vocals.",
            objetivo_contexto=objetivo,
            modelo_lyria="lyria-4",
            duracion_respaldo_s=max(4.0, cursor_t + 1.0),
            task_id=task_id,
            tiene_pii=tiene_pii,
            offline=offline,
        )
        musica_wav = tmp / f"score_cine.{comp_score['formato']}"
        musica_wav.write_bytes(comp_score["audio_bytes"])
        audio_master = tmp / "banda_sonora_master.mp3"
        taller_audio.ensamblar_master_podcast_ffmpeg(
            segmentos_voz=pistas_voz_plano,
            ruta_musica=musica_wav,
            ruta_salida_mp3=audio_master,
            carpeta_tmp=tmp,
        )

        # Montaje final NLE: Video H.264 + Audio AAC sincronizado + faststart web
        ruta_final_mp4 = tmp / nombre_mp4
        subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-i",
                str(video_mudo),
                "-i",
                str(audio_master),
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "160k",
                "-shortest",
                "-movflags",
                "+faststart",
                str(ruta_final_mp4),
            ],
            capture_output=True,
            timeout=60,
            creationflags=_OCULTO,
            check=False,
        )

        mp4_bytes = ruta_final_mp4.read_bytes()
        g2_prod = corp.auditar_producto_comercial_universal(
            linea_producto="cine_corto_serie_mp4",
            ruta_producto_principal=ruta_final_mp4,
            textos_audibles_o_visibles=[guion_cine["titulo_serie_o_obra"], guion_cine["titulo_episodio"], *textos_dialogo],
        )

    srt_nombre = nombre_mp4.replace(".mp4", ".srt")
    archivos[nombre_mp4] = mp4_bytes
    archivos[srt_nombre] = "\n".join(bloques_srt).strip() + "\n"
    archivos["storyboard_2k.json"] = json.dumps(guion_cine, ensure_ascii=False, indent=2)

    biblia_temporada: dict[str, Any] | None = None
    if es_serie:
        prev_eps = list((biblia_temporada_previa or {}).get("episodios_producidos") or [])
        nuevo_reg = {
            "numero": numero_episodio,
            "titulo": guion_cine["titulo_episodio"],
            "archivo_mp4": nombre_mp4,
            "archivo_srt": srt_nombre,
        }
        prev_eps = [e for e in prev_eps if e.get("numero") != numero_episodio] + [nuevo_reg]
        biblia_temporada = {
            "es_serie": True,
            "titulo_serie": guion_cine["titulo_serie_o_obra"],
            "duracion_objetivo_episodio_s": duracion_objetivo_s,
            "total_episodios_planificados": max(total_episodios, numero_episodio + 1),
            "ultimo_episodio_producido": numero_episodio,
            "hoja_personaje_en": guion_cine["hoja_personaje_en"],
            "ruta_hoja_personaje": "personajes/hoja_personaje_canonica.png",
            "episodios_producidos": sorted(prev_eps, key=lambda x: x["numero"]),
            "sinopsis_proximos_episodios": guion_cine["sinopsis_proximos_episodios"],
        }
        archivos["temporada_biblia.json"] = json.dumps(biblia_temporada, ensure_ascii=False, indent=2)

    return {
        "nombre_producto_principal": nombre_mp4,
        "titulo_obra": guion_cine["titulo_episodio"] if es_serie else guion_cine["titulo_serie_o_obra"],
        "subtitulo_obra": guion_cine["titulo_serie_o_obra"],
        "modelo_autor": modelo_guionista,
        "motor_arte": motor_arte,
        "tomas_minimax_h3": tomas_h3_rodadas,
        "biblia_temporada": biblia_temporada,
        "g2_producto": g2_prod,
        "archivos": archivos,
    }
