---
name: or27-groq-lpu
description: Contratos Zero-Trust de OR27 para detección neuronal de prompt injection (<35 ms) con Llama Prompt Guard 2, auditoría Safeguard 20B y transcripción gratuita Whisper v3 Turbo sobre Groq LPU ($0/mes sin tarjeta).
---

# Contratos OR27 · Groq Cloud LPU (`Prompt Guard 2` + `Whisper v3 Turbo` · `ADR-023`)

1. **Cero secretos en código o `.env`:**
   - La llave `or27-groq-apikey` (`gsk_*`) vive exclusivamente sellada en Windows DPAPI (`%LOCALAPPDATA%\OR27\seguridad\groq-token.dpapi`).
   - Jamás escribas llaves `gsk_*` en archivos fuente, tests o logs (`G2-Sec` rechaza con `SEC-SECRET-GROQ-KEY`).

2. **Escudo Neuronal Anti-Prompt-Injection `<35 ms` (`Prompt Guard 2`):**
   - `POST /api/groq/prompt-guard` / `seguridad_llm.escanear_inyeccion_con_prompt_guard_l2`: redacta PII/secretos en L1 *antes* de salir del host, fragmenta documentos largos en ventanas deslizantes (evitando evasión del límite de 512 tokens de `mDeBERTa`) y evalúa `meta-llama/llama-prompt-guard-2-86m` sobre chips LPU.

3. **STT Gratuito `>200x` (`Whisper Large v3 Turbo`) y Triaje LPU (`$0.00/mes` sin tarjeta):**
   - `POST /api/groq/transcribir` (`whisper-large-v3-turbo` hasta `25 MiB`, guarda `7.0 / 8.0` h/día) y `POST /api/groq/triaje` (`openai/gpt-oss-safeguard-20b`, `openai/gpt-oss-120b`, `qwen/qwen3.8-27b`, guarda `900 / 1,000` req/día), bloqueados automáticamente ante `contiene_sensibles=True` o `strict_region_residency`.
