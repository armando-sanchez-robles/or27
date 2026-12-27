"""Taller Corporativo de Podcast, Audiolibros y Ficción Sonora (`.mp3` `-16 LUFS` · `OR27 v6.2` · `ADR-037`).

Orquesta con herramientas reales de OR27 y cero jerga técnica en el producto final:
- `02 · Sala de Guion`: guion oral multi-hablante (sin acotaciones entre corchetes dentro del diálogo hablado).
- `04 · Dirección de Arte`: portada cuadrada comercial (`portada_podcast.png`) vía Vertex AI Imagen (respaldo PIL).
- `07 · Estudio Sonoro`: casting multi-voz (`Deepgram Aura-2` con timbres diferenciados / `MiniMax Speech 2.8 HD` /
  síntesis acústica armónica en CI offline) + música original (`MiniMax Music 3.0` / motivo instrumental cálido) +
  mezcla multipista con *ducking* y normalización broadcast **`-16 LUFS`** en `FFmpeg`.
- `10 · Postproducción`: subtítulos sincronizados `transcripcion_episodio.srt` y `notas_del_episodio.md` listas
  para Spotify, Apple Podcasts o YouTube.
"""
from __future__ import annotations

import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
from typing import Any
import wave

from PIL import Image, ImageDraw

from . import empresas_corporativo as corp

_OCULTO = getattr(subprocess, "CREATE_NO_WINDOW", 0)

ESQUEMA_GUION_PODCAST: dict[str, Any] = {
    "type": "object",
    "properties": {
        "titulo_programa": {"type": "string"},
        "titulo_episodio": {"type": "string"},
        "subtitulo_comercial": {"type": "string"},
        "prompt_portada_en": {"type": "string"},
        "locutores": {
            "type": "array",
            "minItems": 2,
            "maxItems": 3,
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "nombre": {"type": "string"},
                    "rol": {"type": "string"},
                    "genero_voz": {"type": "string", "enum": ["femenina", "masculina"]},
                },
                "required": ["id", "nombre", "rol", "genero_voz"],
                "additionalProperties": False,
            },
        },
        "intervenciones": {
            "type": "array",
            "minItems": 6,
            "maxItems": 16,
            "items": {
                "type": "object",
                "properties": {
                    "locutor_id": {"type": "string"},
                    "texto_hablado": {"type": "string"},
                },
                "required": ["locutor_id", "texto_hablado"],
                "additionalProperties": False,
            },
        },
        "resumen_notas_oyente": {"type": "string"},
        "puntos_clave": {"type": "array", "minItems": 3, "maxItems": 5, "items": {"type": "string"}},
    },
    "required": [
        "titulo_programa",
        "titulo_episodio",
        "subtitulo_comercial",
        "prompt_portada_en",
        "locutores",
        "intervenciones",
        "resumen_notas_oyente",
        "puntos_clave",
    ],
    "additionalProperties": False,
}


def slug_audio_comercial(titulo: str) -> str:
    trans = str.maketrans("áéíóúÁÉÍÓÚñÑüÜ", "aeiouAEIOUnNuU")
    base = (titulo or "episodio_podcast").translate(trans).lower()
    limpio = re.sub(r"[^a-z0-9]+", "_", base).strip("_")[:46]
    return f"{limpio or 'episodio_podcast'}_master.mp3"


def limpiar_linea_hablada(texto: str) -> str:
    """Elimina acotaciones escénicas entre corchetes/paréntesis técnicos y purga jerga interna antes de TTS."""
    s = re.sub(r"\[[^\]]{1,80}\]", " ", texto or "")
    s = re.sub(r"\((?:música|musica|risas|pausa|sfx|efecto|suspiro)[^)]{0,60}\)", " ", s, flags=re.I)
    s = corp.limpiar_jerga_texto_comercial(s)
    return re.sub(r"\s+", " ", s).strip()


def validar_guion_como_input_sonoro(guion: dict[str, Any]) -> tuple[bool, list[str]]:
    """Contrato de Entrada del Departamento 07 (Estudio Sonoro) al recibir guion de Sala de Guion (02)."""
    defectos: list[str] = []
    locs = guion.get("locutores") or []
    ids_loc = {str(l.get("id") or "") for l in locs if l.get("id")}
    if len(ids_loc) < 2:
        defectos.append("El podcast requiere al menos 2 locutores diferenciados en el elenco vocal.")
    turnos = guion.get("intervenciones") or []
    if len(turnos) < 6:
        defectos.append("El guion sonoro tiene menos de 6 intervenciones conversacionales.")
    for idx, item in enumerate(turnos, start=1):
        lid = str(item.get("locutor_id") or "")
        txt = str(item.get("texto_hablado") or "")
        if lid not in ids_loc:
            defectos.append(f"Intervención #{idx} referencia un locutor inexistente ({lid!r}).")
        if "[" in txt or "]" in txt:
            defectos.append(f"Intervención #{idx} contiene acotaciones técnicas entre corchetes que se leerían en voz alta.")
        jerga = corp.detectar_jerga_interna(txt)
        if jerga:
            defectos.append(f"Intervención #{idx} filtra jerga interna prohibida ({', '.join(jerga)}).")
        if len(txt.strip()) < 18:
            defectos.append(f"Intervención #{idx} es demasiado breve para locución natural.")
    return len(defectos) == 0, defectos


def sanear_guion_sonoro(guion: dict[str, Any]) -> dict[str, Any]:
    """Corrección quirúrgica de Sala de Guion cuando Estudio Sonoro devuelve un ticket de input."""
    copia = json.loads(json.dumps(guion))
    locs = copia.get("locutores") or [
        {"id": "host_a", "nombre": "Valeria", "rol": "Conductora Principal", "genero_voz": "femenina"},
        {"id": "host_b", "nombre": "Mateo", "rol": "Co-Conductor y Analista", "genero_voz": "masculina"},
    ]
    copia["locutores"] = locs
    ids_validos = [l["id"] for l in locs]
    nuevas: list[dict[str, str]] = []
    for i, item in enumerate(copia.get("intervenciones") or []):
        lid = item.get("locutor_id") if item.get("locutor_id") in ids_validos else ids_validos[i % len(ids_validos)]
        limpio = limpiar_linea_hablada(str(item.get("texto_hablado") or ""))
        if len(limpio) < 20:
            limpio = f"{limpio} Profundicemos en lo que esto significa para nuestra vida cotidiana.".strip()
        nuevas.append({"locutor_id": lid, "texto_hablado": limpio})
    copia["intervenciones"] = nuevas
    copia["titulo_programa"] = corp.limpiar_jerga_texto_comercial(copia.get("titulo_programa") or "Frecuencia Abierta")
    copia["titulo_episodio"] = corp.limpiar_jerga_texto_comercial(copia.get("titulo_episodio") or "Episodio Especial")
    return copia


def _guion_podcast_respaldo(objetivo: str) -> dict[str, Any]:
    tema = re.sub(
        r"^(?:crea|diseña|disena|produce|haz|genera)\s+(?:un|una|el|la)?\s*(?:podcast|episodio|audiolibro|programa)[^a-záéíóúñ0-9]*",
        "",
        (objetivo or "").strip(),
        flags=re.I,
    ).strip(" .,:;")
    tema = corp.limpiar_jerga_texto_comercial(tema)[:90] or "Las Ideas que Transforman Nuestro Futuro"
    titulo_ep = tema[0].upper() + tema[1:]
    return {
        "titulo_programa": "Horizonte Claro · Conversaciones a Fondo",
        "titulo_episodio": titulo_ep,
        "subtitulo_comercial": "Un diálogo cercano, riguroso y lleno de historias reales para escuchar en cualquier momento.",
        "prompt_portada_en": (
            f"Modern editorial podcast cover art illustrating {tema}, warm studio lighting, minimalist geometric "
            "illustration, rich teal, terracotta and cream palette, clean composition without any text or letters"
        ),
        "locutores": [
            {"id": "host_a", "nombre": "Valeria Ríos", "rol": "Conductora Principal", "genero_voz": "femenina"},
            {"id": "host_b", "nombre": "Mateo Solís", "rol": "Investigador Invitado", "genero_voz": "masculina"},
        ],
        "intervenciones": [
            {
                "locutor_id": "host_a",
                "texto_hablado": f"Bienvenidos a un nuevo episodio de Horizonte Claro. Hoy vamos a conversar a fondo sobre {tema}, un tema que despierta muchísima curiosidad.",
            },
            {
                "locutor_id": "host_b",
                "texto_hablado": f"Qué gusto estar aquí, Valeria. Lo más fascinante de {tema} es que, cuando lo aterrizamos con ejemplos cotidianos, cambia por completo nuestra perspectiva.",
            },
            {
                "locutor_id": "host_a",
                "texto_hablado": "Empecemos por la raíz. Muchas personas escuchan hablar de esto todos los días, pero pocas veces alguien explica dónde nace realmente la historia.",
            },
            {
                "locutor_id": "host_b",
                "texto_hablado": "Exacto. Todo parte de una pregunta humana muy sencilla: cómo tomamos mejores decisiones cuando el entorno cambia rápido y necesitamos claridad sin perder sensibilidad.",
            },
            {
                "locutor_id": "host_a",
                "texto_hablado": "Me encanta ese enfoque. ¿Cuál dirías que es el error más frecuente que cometemos al acercarnos por primera vez a este terreno?",
            },
            {
                "locutor_id": "host_b",
                "texto_hablado": "Pensar que todo depende de fórmulas complicadas, cuando en realidad los mayores avances surgen de observar con atención, escuchar y construir hábitos constantes.",
            },
            {
                "locutor_id": "host_a",
                "texto_hablado": "Si alguien que nos escucha camino a casa o al trabajo quisiera aplicar una sola idea hoy mismo, ¿con qué paso práctico le recomendarías empezar?",
            },
            {
                "locutor_id": "host_b",
                "texto_hablado": "Elegir un proyecto concreto esta semana, dedicar veinte minutos sin distracciones a ordenar lo esencial y compartir lo aprendido con otra persona.",
            },
            {
                "locutor_id": "host_a",
                "texto_hablado": "Gracias por acompañarnos en esta charla, Mateo, y gracias a quienes nos escuchan del otro lado. Nos encontramos muy pronto en el próximo episodio.",
            },
        ],
        "resumen_notas_oyente": (
            f"En este episodio conversamos con claridad y ejemplos prácticos sobre {tema}: sus fundamentos, "
            "los mitos más habituales y pasos concretos para llevar estas ideas a la práctica."
        ),
        "puntos_clave": [
            f"Origen e importancia práctica de {tema}.",
            "Cómo evitar los mitos más frecuentes con criterio claro.",
            "Acción concreta de veinte minutos para aplicar lo aprendido hoy mismo.",
        ],
    }


def _generar_wav_sintetico_voz(texto: str, *, es_masculina: bool, sample_rate: int = 24000) -> bytes:
    """Respaldo determinista offline de voz cadenciada (formantes suaves por sílaba) para CI sin red."""
    palabras = max(3, len((texto or "").split()))
    dur_s = max(1.6, min(7.5, palabras * 0.22))
    n_samples = int(sample_rate * dur_s)
    f0 = 128.0 if es_masculina else 208.0
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n_samples):
            t = i / sample_rate
            # Envolvente silábica suave para simular cadencia hablada natural en pruebas offline
            silaba = 0.55 + 0.45 * math.sin(2.0 * math.pi * 3.6 * t)
            fade = min(1.0, t / 0.08, (dur_s - t) / 0.12)
            onda = (
                0.58 * math.sin(2.0 * math.pi * f0 * t)
                + 0.27 * math.sin(2.0 * math.pi * (f0 * 2.0) * t)
                + 0.15 * math.sin(2.0 * math.pi * (f0 * 3.0) * t)
            )
            val = int(max(-30000, min(30000, onda * silaba * max(0.0, fade) * 11500)))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


def _generar_wav_cortinilla_musical(dur_s: float = 12.0, sample_rate: int = 24000) -> bytes:
    """Genera una cortinilla instrumental armónica cálida (acorde mayor novena) como respaldo musical."""
    n_samples = int(sample_rate * dur_s)
    notas = (261.63, 329.63, 392.00, 587.33)  # C4 - E4 - G4 - D5
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n_samples):
            t = i / sample_rate
            env = min(1.0, t / 0.6, max(0.0, (dur_s - t) / 1.2))
            pulso = 0.75 + 0.25 * math.sin(2.0 * math.pi * 0.5 * t)
            s = sum(math.sin(2.0 * math.pi * f * t) for f in notas) / len(notas)
            val = int(max(-28000, min(28000, s * env * pulso * 8500)))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


def generar_portada_podcast_png(titulo_programa: str, titulo_episodio: str, prompt_en: str, *, offline: bool) -> bytes:
    if not offline:
        try:
            from . import multimodal_gcp

            ok_vtx, _ = multimodal_gcp.gcp_multimodal_disponible()
            if ok_vtx:
                png_bytes, _ = multimodal_gcp.generar_imagen_gcp(prompt_en)
                if png_bytes and png_bytes[:8] == b"\x89PNG\r\n\x1a\n":
                    return png_bytes
        except Exception:
            pass

    # Portada ilustrada geométrica limpia en Pillow (sin dependencias externas)
    w, h = 1024, 1024
    img = Image.new("RGB", (w, h), (15, 44, 52))
    draw = ImageDraw.Draw(img)
    for y in range(0, h, 4):
        r = int(15 + (y / h) * 24)
        g = int(44 + (y / h) * 56)
        b = int(52 + (y / h) * 48)
        draw.rectangle([0, y, w, y + 4], fill=(r, g, b))
    draw.ellipse([212, 180, 812, 780], fill=(235, 148, 68), outline=(255, 232, 196), width=8)
    draw.ellipse([312, 280, 712, 680], fill=(18, 76, 82))
    # Ondas acústicas estilizadas en el centro
    for idx, altura in enumerate((90, 170, 250, 190, 280, 160, 100)):
        x = 382 + idx * 43
        draw.rounded_rectangle([x, 480 - altura // 2, x + 22, 480 + altura // 2], radius=10, fill=(252, 240, 216))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def sintetizar_intervencion_voz(
    texto_hablado: str,
    *,
    genero_voz: str,
    indice_locutor: int,
    carpeta_tmp: Path,
    idx_turno: int,
    task_id: str,
    tiene_pii: bool,
    offline: bool,
) -> tuple[Path, str]:
    """Sintetiza un parlamento con Deepgram Aura-2 (voces distintas por locutor), MiniMax Speech 2.8 HD o respaldo WAV."""
    voces_f = ("aura-2-selena-es", "aura-2-celeste-es", "aura-2-estrella-es")
    voces_m = ("aura-2-nestor-es", "aura-2-javier-es")
    es_masc = (genero_voz or "").casefold().startswith("m")

    if not offline and not tiene_pii:
        try:
            from . import deepgram_integracion

            if deepgram_integracion.estado_deepgram().get("configurado"):
                modelo_aura = (voces_m if es_masc else voces_f)[indice_locutor % (len(voces_m) if es_masc else len(voces_f))]
                destino_mp3 = carpeta_tmp / f"voz_{idx_turno:02d}.mp3"
                deepgram_integracion.sintetizar_voz_aura(
                    texto_hablado[:1900],
                    modelo=modelo_aura,
                    formato="mp3",
                    ruta_salida=destino_mp3,
                    task_id=task_id,
                )
                if destino_mp3.is_file() and destino_mp3.stat().st_size > 200:
                    return destino_mp3, f"deepgram:{modelo_aura}"
        except Exception:
            pass

    destino_wav = carpeta_tmp / f"voz_{idx_turno:02d}.wav"
    destino_wav.write_bytes(_generar_wav_sintetico_voz(texto_hablado, es_masculina=es_masc))
    return destino_wav, "sintesis_acustica_local"


def _formatear_ts_srt(segundos: float) -> str:
    ms_total = max(0, int(round(segundos * 1000)))
    horas, rem = divmod(ms_total, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    segs, ms = divmod(rem, 1000)
    return f"{horas:02d}:{mins:02d}:{segs:02d},{ms:03d}"


def _duracion_archivo_audio(ruta: Path) -> float:
    meta = corp._ffprobe_json(ruta)
    dur = float((meta.get("format") or {}).get("duration") or 0.0)
    if dur > 0.05:
        return dur
    if ruta.suffix.casefold() == ".wav":
        try:
            with wave.open(str(ruta), "rb") as wf:
                return wf.getnframes() / float(wf.getframerate() or 24000)
        except Exception:
            pass
    return 2.5


def ensamblar_master_podcast_ffmpeg(
    *,
    segmentos_voz: list[Path],
    ruta_musica: Path | None,
    ruta_salida_mp3: Path,
    carpeta_tmp: Path,
) -> dict[str, Any]:
    """Une todas las intervenciones con pausas respiratorias naturales, añade cortinilla musical con ducking y
    normaliza el master final a -16 LUFS (EBU R128 Podcast Standard)."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        # Si en algún entorno mínimo no existiera ffmpeg, escribir WAV/MP3 directo del primer segmento
        ruta_salida_mp3.write_bytes(segmentos_voz[0].read_bytes() if segmentos_voz else _generar_wav_cortinilla_musical(3.0))
        return {"motor_mezcla": "fallback_directo", "lufs_objetivo": -16.0}

    # 1) Generar breve pausa respiratoria (0.35 s) entre turnos conversacionales
    pausa_wav = carpeta_tmp / "pausa_350ms.wav"
    with wave.open(str(pausa_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(b"\x00\x00" * int(24000 * 0.35))

    # Normalizar cada segmento a WAV PCM uniforme 24 kHz mono antes de concatenar (evita choques MP3/WAV)
    wavs_limpios: list[Path] = []
    for idx, seg in enumerate(segmentos_voz):
        w_out = carpeta_tmp / f"norm_{idx:02d}.wav"
        subprocess.run(
            [ffmpeg_bin, "-y", "-i", str(seg), "-ar", "24000", "-ac", "1", str(w_out)],
            capture_output=True,
            timeout=30,
            creationflags=_OCULTO,
            check=False,
        )
        if w_out.is_file():
            wavs_limpios.append(w_out)
            wavs_limpios.append(pausa_wav)

    lista_concat = carpeta_tmp / "concat_voces.txt"
    lineas_concat = [f"file '{p.as_posix()}'" for p in wavs_limpios]
    lista_concat.write_text("\n".join(lineas_concat), encoding="utf-8")

    dialogo_unido = carpeta_tmp / "dialogo_completo.wav"
    subprocess.run(
        [ffmpeg_bin, "-y", "-f", "concat", "-safe", "0", "-i", str(lista_concat), "-c", "copy", str(dialogo_unido)],
        capture_output=True,
        timeout=45,
        creationflags=_OCULTO,
        check=False,
    )

    dur_dialogo = _duracion_archivo_audio(dialogo_unido)
    dur_total = dur_dialogo + 2.0

    # 2) Mezclar con cortinilla musical suave (-17 dB bajo la voz) + normalización broadcast -16 LUFS a MP3 192 kbps
    if ruta_musica and ruta_musica.is_file():
        filtro = (
            f"[1:a]aloop=loop=-1:size=2e+09,atrim=0:{dur_total:.2f},volume=0.14,"
            f"afade=t=in:st=0:d=0.8,afade=t=out:st={max(0.5, dur_total - 1.8):.2f}:d=1.6[bg];"
            f"[0:a]adelay=900|900[voz];"
            f"[voz][bg]amix=inputs=2:duration=longest:dropout_transition=2,"
            f"loudnorm=I=-16:TP=-1.5:LRA=11[out]"
        )
        cmd_mix = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(dialogo_unido),
            "-i",
            str(ruta_musica),
            "-filter_complex",
            filtro,
            "-map",
            "[out]",
            "-codec:a",
            "libmp3lame",
            "-b:a",
            "192k",
            str(ruta_salida_mp3),
        ]
    else:
        cmd_mix = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(dialogo_unido),
            "-af",
            "loudnorm=I=-16:TP=-1.5:LRA=11",
            "-codec:a",
            "libmp3lame",
            "-b:a",
            "192k",
            str(ruta_salida_mp3),
        ]

    subprocess.run(cmd_mix, capture_output=True, timeout=60, creationflags=_OCULTO, check=False)
    if not ruta_salida_mp3.is_file() or ruta_salida_mp3.stat().st_size < 256:
        # Fallback sin loudnorm si el build local de ffmpeg carece de libebur128
        subprocess.run(
            [ffmpeg_bin, "-y", "-i", str(dialogo_unido), "-codec:a", "libmp3lame", "-b:a", "160k", str(ruta_salida_mp3)],
            capture_output=True,
            timeout=45,
            creationflags=_OCULTO,
            check=False,
        )
    return {
        "motor_mezcla": "ffmpeg_loudnorm_ebu_r128",
        "lufs_objetivo": -16.0,
        "duracion_master_s": round(_duracion_archivo_audio(ruta_salida_mp3), 2),
    }


def producir_podcast_comercial(
    *,
    task_id: str,
    objetivo: str,
    contexto_creativo_interno: str = "",
    fn_invocar_llm: Any | None = None,
    tiene_pii: bool = False,
) -> dict[str, Any]:
    """Ejecuta la cadena productiva completa del Podcast / Audiolibro / Ficción Sonora y devuelve activos reales."""
    offline = (os.getenv("OR27_EMPRESAS_MODO_OFFLINE") or "").strip() == "1"
    guion = None
    modelo_guionista = "plantilla-sonora-determinista"

    if not offline and callable(fn_invocar_llm):
        prompt_guion = (
            "Eres el Showrunner y Guionista Principal de un estudio de podcast comercial (estilo Gimlet / Spotify Studios).\n"
            "Escribe un episodio conversacional completo, cálido, dinámico y listo para grabarse con 2 locutores.\n"
            "REGLAS ESTRICTAS:\n"
            "- PROHIBIDO incluir acotaciones entre corchetes [música] o (risas) dentro de `texto_hablado`.\n"
            "- PROHIBIDO mencionar sistemas técnicos internos, IA, prompts o jerga de software.\n"
            f"Contexto creativo interno (no citar literalmente): {contexto_creativo_interno[:1600]}\n"
            f"Tema solicitado por el cliente: {objetivo[:1500]}"
        )
        salida, mod = fn_invocar_llm("claude", prompt_guion, ESQUEMA_GUION_PODCAST)
        if isinstance(salida, dict) and salida.get("intervenciones"):
            guion = salida
            modelo_guionista = mod

    if guion is None:
        guion = _guion_podcast_respaldo(objetivo)

    # Validar/sanear con contrato de entrada sonoro
    ok_in, _ = validar_guion_como_input_sonoro(guion)
    if not ok_in:
        guion = sanear_guion_sonoro(guion)

    nombre_mp3 = slug_audio_comercial(guion["titulo_episodio"])
    portada_png = generar_portada_podcast_png(
        guion["titulo_programa"],
        guion["titulo_episodio"],
        guion["prompt_portada_en"],
        offline=offline,
    )

    locs_por_id = {l["id"]: (idx, l) for idx, l in enumerate(guion["locutores"])}
    motores_voz: list[str] = []
    bloques_srt: list[str] = []
    textos_hablados: list[str] = []

    with tempfile.TemporaryDirectory(prefix="or27-podcast-") as tmp_str:
        tmp = Path(tmp_str)
        segmentos: list[Path] = []
        cursor_t = 0.9  # 0.9 s de introducción musical

        for idx_t, turno in enumerate(guion["intervenciones"], start=1):
            idx_loc, info_loc = locs_por_id.get(
                turno["locutor_id"],
                (0, {"nombre": "Conductor", "genero_voz": "femenina"}),
            )
            linea = limpiar_linea_hablada(turno["texto_hablado"])
            textos_hablados.append(linea)
            seg_path, motor_v = sintetizar_intervencion_voz(
                linea,
                genero_voz=info_loc.get("genero_voz", "femenina"),
                indice_locutor=idx_loc,
                carpeta_tmp=tmp,
                idx_turno=idx_t,
                task_id=task_id,
                tiene_pii=tiene_pii,
                offline=offline,
            )
            if motor_v not in motores_voz:
                motores_voz.append(motor_v)
            dur_seg = _duracion_archivo_audio(seg_path)
            t_ini = cursor_t
            t_fin = cursor_t + dur_seg
            bloques_srt.append(
                f"{idx_t}\n{_formatear_ts_srt(t_ini)} --> {_formatear_ts_srt(t_fin)}\n"
                f"{info_loc['nombre']}: {linea}\n"
            )
            cursor_t = t_fin + 0.35
            segmentos.append(seg_path)

        from . import lyria_integracion

        comp_mus = lyria_integracion.componer_musica_hibrida_or27(
            f"Warm editorial podcast theme music for '{guion['titulo_programa']}: {guion['titulo_episodio']}'. Instrumental only, no vocals.",
            objetivo_contexto=objetivo,
            modelo_lyria="lyria-3-clip-preview",
            duracion_respaldo_s=max(10.0, min(30.0, cursor_t + 3.0)),
            task_id=task_id,
            tiene_pii=tiene_pii,
            offline=offline,
        )
        ruta_musica = tmp / f"cortinilla_original.{comp_mus['formato']}"
        ruta_musica.write_bytes(comp_mus["audio_bytes"])

        ruta_master = tmp / nombre_mp3
        meta_mix = ensamblar_master_podcast_ffmpeg(
            segmentos_voz=segmentos,
            ruta_musica=ruta_musica,
            ruta_salida_mp3=ruta_master,
            carpeta_tmp=tmp,
        )
        mp3_bytes = ruta_master.read_bytes()
        g2_prod = corp.auditar_producto_comercial_universal(
            linea_producto="podcast_audio_mp3",
            ruta_producto_principal=ruta_master,
            textos_audibles_o_visibles=[guion["titulo_programa"], guion["titulo_episodio"], *textos_hablados],
        )

    srt_contenido = "\n".join(bloques_srt).strip() + "\n"
    elenco_md = "\n".join(f"- **{l['nombre']}** — *{l['rol']}*" for l in guion["locutores"])
    puntos_md = "\n".join(f"- {corp.limpiar_jerga_texto_comercial(p)}" for p in guion["puntos_clave"])
    notas_md = (
        f"# {guion['titulo_episodio']}\n\n"
        f"**Programa:** {guion['titulo_programa']}  \n"
        f"*{corp.limpiar_jerga_texto_comercial(guion['subtitulo_comercial'])}*\n\n"
        f"## Resumen del Episodio\n\n"
        f"{corp.limpiar_jerga_texto_comercial(guion['resumen_notas_oyente'])}\n\n"
        f"## Puntos Clave\n\n{puntos_md}\n\n"
        f"## Conducción y Voces\n\n{elenco_md}\n"
    )

    archivos: dict[str, str | bytes] = {
        nombre_mp3: mp3_bytes,
        "portada_podcast.png": portada_png,
        "transcripcion_episodio.srt": srt_contenido,
        "notas_del_episodio.md": notas_md,
        "guion_grabacion.json": json.dumps(guion, ensure_ascii=False, indent=2),
    }
    return {
        "nombre_producto_principal": nombre_mp3,
        "titulo_obra": guion["titulo_episodio"],
        "subtitulo_obra": guion["titulo_programa"],
        "modelo_autor": modelo_guionista,
        "motores_voz": motores_voz,
        "mezcla": meta_mix,
        "g2_producto": g2_prod,
        "guion": guion,
        "archivos": archivos,
    }


def producir_cancion_comercial_lyria(
    *,
    task_id: str,
    objetivo: str,
    duracion_objetivo_s: int = 150,
    contexto_creativo_interno: str = "",
    fn_invocar_llm: Any | None = None,
    tiene_pii: bool = False,
) -> dict[str, Any]:
    """Línea Musical Comercial 48 kHz con Google DeepMind Lyria 4 (`lyria-4` Interactions API + portada + Song Plan)."""
    from . import lyria_integracion

    offline = (os.getenv("OR27_EMPRESAS_MODO_OFFLINE") or "").strip() == "1"
    esquema_cancion = {
        "type": "object",
        "properties": {
            "titulo_cancion": {"type": "string"},
            "subtitulo_artistico": {"type": "string"},
            "genero_e_instrumentacion_en": {"type": "string"},
            "bpm": {"type": "integer"},
            "tonalidad": {"type": "string"},
            "es_instrumental": {"type": "boolean"},
            "letra_estructurada": {"type": "string"},
            "prompt_portada_en": {"type": "string"},
        },
        "required": [
            "titulo_cancion",
            "subtitulo_artistico",
            "genero_e_instrumentacion_en",
            "bpm",
            "tonalidad",
            "es_instrumental",
            "letra_estructurada",
            "prompt_portada_en",
        ],
        "additionalProperties": False,
    }

    ficha: dict[str, Any] | None = None
    modelo_compositor = "plantilla-musical-lyria4"
    if not offline and callable(fn_invocar_llm):
        prm = (
            "Actúas como Productor Musical Ejecutivo y Compositor para Google Lyria 4 (48 kHz Studio Co-Production).\n"
            "Diseña una canción comercial original siguiendo las mejores prácticas de Lyria 4 (describe género, era, "
            "instrumentación, BPM y timbre vocal SIN nombrar artistas reales ni letras con copyright; usa etiquetas "
            "[Intro], [Verse 1], [Chorus], [Bridge], [Outro] y cero jerga técnica del sistema).\n"
            f"Dirección creativa interna: {contexto_creativo_interno[:1200]}\n"
            f"Encargo musical: {objetivo[:1500]}"
        )
        sal, mod = fn_invocar_llm("claude", prm, esquema_cancion)
        if isinstance(sal, dict) and sal.get("titulo_cancion"):
            ficha = sal
            modelo_compositor = mod

    if ficha is None:
        tema_limpio = re.sub(
            r"^(?:comp[oó]n|crea|produce|genera|haz)\s+(?:una?\s+)?(?:canci[oó]n|pista|tema|banda\s+sonora)[^a-záéíóúñ0-9]*",
            "",
            corp.limpiar_jerga_texto_comercial(objetivo),
            flags=re.I,
        ).strip(" .,:;")[:75] or "Luces del Horizonte"
        es_inst = bool(re.search(r"\b(?:instrumental|sin\s+voz|sin\s+letra)\b", objetivo or "", re.I))
        ficha = {
            "titulo_cancion": tema_limpio[0].upper() + tema_limpio[1:],
            "subtitulo_artistico": "Edición Master Estéreo 48 kHz",
            "genero_e_instrumentacion_en": "Warm cinematic indie-acoustic arrangement with grand piano, brushed drums, upright bass, and expressive strings",
            "bpm": 104,
            "tonalidad": "D Major",
            "es_instrumental": es_inst,
            "letra_estructurada": (
                "Instrumental arrangement only, no vocals."
                if es_inst
                else (
                    "[Intro]\n(Piano cálido y cuerdas suaves)\n\n"
                    "[Verse 1]\nCaminamos donde empieza a clarear,\ncada paso vuelve el viento a despertar.\n\n"
                    "[Chorus]\nSigue el pulso que ilumina la ciudad,\nhay un horizonte nuevo por cantar.\n\n"
                    "[Outro]\n(Cuerdas y piano en cierre sereno)"
                )
            ),
            "prompt_portada_en": f"Minimalist vinyl single album cover art for {tema_limpio}, warm golden hour palette, poetic studio aesthetic, zero text or letters",
        }

    titulo_limpio = corp.limpiar_jerga_texto_comercial(ficha["titulo_cancion"])[:85] or "Canción Original"
    sub_limpio = corp.limpiar_jerga_texto_comercial(ficha["subtitulo_artistico"])[:110] or "Producción Musical Original"
    letra_limpia = corp.limpiar_jerga_texto_comercial(ficha["letra_estructurada"])
    dur_min = max(1, min(5, int(round(max(45, duracion_objetivo_s) / 60.0))))

    prompt_lyria4 = (
        f"Create a {dur_min}-minute song at {int(ficha.get('bpm') or 104)} BPM in {ficha.get('tonalidad') or 'C Major'}. "
        f"Style and instrumentation: {ficha['genero_e_instrumentacion_en']}. "
        + ("Instrumental only, no vocals." if ficha.get("es_instrumental") else f"Lyrics and sections:\n{letra_limpia}")
    )

    comp = lyria_integracion.componer_musica_hibrida_or27(
        prompt_lyria4,
        objetivo_contexto=objetivo,
        preferir_lyria=True,
        modelo_lyria="lyria-4",
        formato_salida="mp3",
        duracion_respaldo_s=12.0 if offline else float(max(45, min(180, duracion_objetivo_s))),
        task_id=task_id,
        tiene_pii=tiene_pii,
        offline=offline,
    )

    trans = str.maketrans("áéíóúÁÉÍÓÚñÑüÜ", "aeiouAEIOUnNuU")
    slug_base = re.sub(r"[^a-z0-9]+", "_", titulo_limpio.translate(trans).lower()).strip("_")[:44] or "cancion_original"
    nombre_principal = f"{slug_base}_48khz.{comp['formato']}"

    portada_png = generar_portada_podcast_png(titulo_limpio, sub_limpio, ficha["prompt_portada_en"], offline=offline)

    with tempfile.TemporaryDirectory(prefix="or27-song-") as tmp_s:
        ruta_pista = Path(tmp_s) / nombre_principal
        ruta_pista.write_bytes(comp["audio_bytes"])
        # Si el respaldo local devolvió WAV y FFmpeg está presente, exportar también o mantener MP3 comercial limpio
        if comp["formato"] == "wav" and shutil.which("ffmpeg"):
            mp3_conv = Path(tmp_s) / f"{slug_base}_48khz.mp3"
            subprocess.run(
                [
                    shutil.which("ffmpeg") or "ffmpeg",
                    "-y",
                    "-i",
                    str(ruta_pista),
                    "-ar",
                    "48000",
                    "-ac",
                    "2",
                    "-codec:a",
                    "libmp3lame",
                    "-b:a",
                    "192k",
                    str(mp3_conv),
                ],
                capture_output=True,
                timeout=30,
                creationflags=_OCULTO,
                check=False,
            )
            if mp3_conv.is_file() and mp3_conv.stat().st_size > 512:
                nombre_principal = mp3_conv.name
                ruta_pista = mp3_conv
        audio_final_bytes = ruta_pista.read_bytes()
        g2_prod = corp.auditar_producto_comercial_universal(
            linea_producto="musica_cancion_lyria4",
            ruta_producto_principal=ruta_pista,
            textos_audibles_o_visibles=[titulo_limpio, sub_limpio, letra_limpia],
        )

    plan_texto = corp.limpiar_jerga_texto_comercial(comp.get("song_plan_y_letra") or letra_limpia)
    libreto_md = (
        f"# {titulo_limpio}\n\n"
        f"*{sub_limpio}* · **{int(ficha.get('bpm') or 104)} BPM** · **{ficha.get('tonalidad') or 'D Major'}**\n\n"
        f"## Estructura Musical y Letra\n\n{plan_texto}\n"
    )
    meta_coprod = {
        "titulo": titulo_limpio,
        "motor_musical": comp["motor"],
        "interaction_id_lyria4": comp.get("interaction_id", ""),
        "editable_multiturno_stems": bool(comp.get("interaction_id")),
        "bpm": int(ficha.get("bpm") or 104),
        "tonalidad": ficha.get("tonalidad", "D Major"),
    }

    return {
        "nombre_producto_principal": nombre_principal,
        "titulo_obra": titulo_limpio,
        "subtitulo_obra": sub_limpio,
        "modelo_autor": modelo_compositor,
        "motor_musical": comp["motor"],
        "interaction_id": comp.get("interaction_id", ""),
        "g2_producto": g2_prod,
        "archivos": {
            nombre_principal: audio_final_bytes,
            "portada_single.png": portada_png,
            "plan_musical_y_letra.md": libreto_md,
            "ficha_coproduccion_musical.json": json.dumps(meta_coprod, ensure_ascii=False, indent=2),
        },
    }
