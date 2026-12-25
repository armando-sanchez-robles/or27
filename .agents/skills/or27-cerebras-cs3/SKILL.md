---
name: or27-cerebras-cs3
description: Contratos Zero-Trust de OR27 para inferencia síncrona Wafer-Scale CS-3 (~2,000+ tok/s, 1,000,000 tokens/día gratis sin tarjeta) y arbitraje dual ASIC Cerebras CS-3 <-> Groq LPU.
---

# Contratos OR27 · Cerebras Cloud Wafer-Scale `CS-3` (`ADR-024`)

1. **Cero secretos en código o `.env`:**
   - La llave `or27-cerebras-apikey` (`csk-*`) vive exclusivamente sellada en Windows DPAPI (`%LOCALAPPDATA%\OR27\seguridad\cerebras-token.dpapi`).
   - Jamás escribas llaves `csk-*` en archivos fuente, tests o logs (`G2-Sec` bloquea con `SEC-SECRET-CEREBRAS-KEY`).

2. **Disciplina de Ventana y Arbitraje Dual ASIC (`CS-3` $\leftrightarrow$ `Groq LPU`):**
   - Modelos activos en `CS-3`: `gpt-oss-120b`, `qwen-3.8-27b` e `inkling-2-small` (`~2,000–3,000 tok/s`).
   - Úsalos para subtareas síncronas ultrarrápidas, clasificación y extracción JSON tipada (`<= 20,000` caracteres de entrada); reserva proyectos largos multi-archivo a los modelos frontera de `1M` de contexto.
   - `POST /api/cerebras/asic-dual` (`cerebras_integracion.ejecutar_subtarea_asic_dual`) prioriza la bolsa de `1,000,000 tok/día` de Cerebras CS-3 y conmuta automáticamente en `0 ms` a Groq LPU si se alcanza la guarda o falla la red.

3. **Guarda Financiera y Confinamiento de PII:**
   - Plan gratuito `$0.00/mes` sin tarjeta con tope preventivo duro local en `900,000 / 1,000,000` tokens/día y bloqueo automático ante `contiene_sensibles=True` (`G0`/DLP L1) o `strict_region_residency`.
