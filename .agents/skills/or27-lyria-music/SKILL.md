---
name: or27-lyria-music
description: Contratos Zero-Trust de OR27 para generación de canciones 48 kHz estéreo (45s–5m) y co-producción quirúrgica multi-turno por secciones y stems con Google DeepMind Lyria 4 (`lyria-4`) + arbitraje híbrido con MiniMax Music 3.0.
---

# `or27-lyria-music` · Google DeepMind Lyria 4 (Co-Producción 48 kHz & Stems)

## Cuándo activar este contrato
- Producción de canciones originales completas (`45 s` a `5 min`) en **48 kHz estéreo** (`.mp3` 192 kbps o `.wav` 16-bit PCM) con *Song Plan* etiquetado y letra multilingüe.
- Edición musical multi-turno sobre una pista previa usando `previous_interaction_id`:
  - **Inpainting localizado** por ventana `M:SS – M:SS` o sección (`[Verse 2]`, `[Chorus]`).
  - **Outpainting temporal** (`extend` final o `prepend` introducción antes de `0:00`).
  - **Edición quirúrgica de un *stem* por turno** (`isolate`, `remove`, `add`, `swap` batería, bajo, cuerdas, voz).
  - **Condicionamiento con referencia de audio puramente instrumental** (`.wav` o `.mp3`, `3 s` a `5 min`).

## Reglas obligatorias Zero-Trust y FinOps (`AGENTS.md`)
1. **API Version y Parámetros Prohibidos:**
   - Inicializar siempre `google-genai` con `api_version="v1beta"` (o `v1beta1` en Vertex AI `global`) y `timeout >= 300_000` ms.
   - **PROHIBIDO** enviar `system_instruction` o `thinking_config` a `lyria-4` (provocan `400 INVALID_ARGUMENT`).
   - Si la entrada incluye imágenes (`image-to-music`), enrutar automáticamente a `lyria-3.5`; para clips de `30 s`, usar `lyria-3-clip-preview`.
2. **Arbitraje Híbrido FinOps (`inventario/precios_modelos.json` -> `cuotas_lyria`):**
   - `MiniMax Music 3.0` (`$0.00` en suscripción plana M Plan Explore) se mantiene como motor predeterminado para cortinillas de costo cero.
   - `lyria-4` (tarifa plana oficial por solicitud y por turno de edición en `cuotas_lyria`, `$0.00` cuando un filtro bloquea sin devolver audio) se activa bajo demanda o para co-producción multi-turno, protegido por el tope preventivo mensual del catálogo.
3. **Escudo `G0` y Provenance:**
   - Bloquear envío externo si `G0` detecta PII o secretos en el prompt o en la letra.
   - Conservar intactos la marca de agua `SynthID` y los metadatos `C2PA`, validando cabeceras MP3/WAV reales en `G2-Media`.
