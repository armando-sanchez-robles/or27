---
name: or27-media-studio
description: Diseño de guiones estructurados storyboard.json para producción audiovisual determinista con MiniMax-H3 (Video 2K con audio), Speech 2.8 HD y Music 3.0 ensamblados con FFmpeg.
---

# Estudio Audiovisual Determinista (`MiniMax-H3` + `Speech 2.8 HD` + `Music 3.0`)

1. **Esquema `storyboard.json`:**
   - `videos`: lista de escenas (`ruta` `.mp4`, `modelo`: `"MiniMax-H3"`, `prompt` cinematográfico con encuadre, movimiento de cámara, iluminación y ambiente sonoro estéreo).
   - `locuciones`: lista de pistas (`ruta` `.mp3`, `modelo`: `"speech-2.8-hd"`, `texto` limpio con puntuación natural sin etiquetas Markdown).
   - `musica`: lista opcional de pistas (`ruta` `.mp3`, `modelo`: `"music-3.0"`, `prompt` de estilo/tempo/instrumentación).
2. **Verificación `G2-Media`:** todo artefacto debe superar validación binaria (`ftyp` / `ID3`), `ffprobe` (`duracion_s > 0`) y hash SHA-256.
