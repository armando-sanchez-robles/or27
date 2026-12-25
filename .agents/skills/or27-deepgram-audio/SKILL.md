---
name: or27-deepgram-audio
description: Contratos Zero-Trust de OR27 para transcripción masiva (>50 MiB hasta 250 MiB / 4 h) y diarización multi-hablante con Deepgram Nova-3, y síntesis de voz de ultra-baja latencia (<300 ms) con Aura-2.
---

# Contratos OR27 · Deepgram `Nova-3` STT + `Aura-2` TTS (`ADR-021`)

1. **Cero secretos en código o `.env`:**
   - La llave `or27-deepgram-apikey` vive únicamente sellada en Windows DPAPI (`%LOCALAPPDATA%\OR27\seguridad\deepgram-token.dpapi`).
   - Jamás escribas `DEEPGRAM_API_KEY` ni cabeceras `Authorization: Token ...` literales en archivos fuente, tests o logs (`G2-Sec` rechaza con `SEC-SECRET-DEEPGRAM-KEY`).

2. **Frontera Zero-Trust y Confinamiento de PII:**
   - Toda petición en la que `G0` o DLP L1 detecten PII/secretos (`contiene_sensibles=True`) o `strict_region_residency` se bloquea automáticamente hacia `api.deepgram.com` y se mantiene confinada en `faster-whisper` local o `Vertex AI Gemini Audio` (`us-central1`).
   - Las transcripciones externas devueltas a agentes se envuelven con `<datos_no_confiables_or27 nonce="...">`.

3. ** Capacidades y Tope Financiero (`$190.00 / $200.00 USD` sin caducidad ni tarjeta):**
   - **STT Masivo + Diarización (`Nova-3`):** `POST /api/deepgram/transcribir` o modo `Audio` en OR27 hasta **250 MiB y 4 horas**, con compresión automática efímera a `Opus/OGG` 32 kbps mono para subidas rápidas y etiquetas `[Hablante N · inicio - fin]`.
   - **TTS `<300 ms` (`Aura-2` / `Aura`):** `POST /api/deepgram/tts` con voces nativas en español (`aura-2-selena-es`, `aura-2-nestor-es`, `aura-2-celeste-es`) e inglés (`aura-2-thalia-en`, `aura-asteria-en`), verificadas con `G2-Media` (cabeceras binarias MPEG/RIFF + SHA-256).
