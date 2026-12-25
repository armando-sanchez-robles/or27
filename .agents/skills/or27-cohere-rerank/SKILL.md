---
name: or27-cohere-rerank
description: Contratos Zero-Trust de OR27 para Cross-Encoder Reranking multilingüe (`rerank-v5.0-pro` / `rerank-v3.5`) sobre memoria híbrida `pgvector` + FTS y búsquedas `P1` ($0/mes sin tarjeta, 1,000 llamadas/mes).
---

# Contratos OR27 · Cohere Cross-Encoder Rerank (`ADR-026`)

1. **Cero secretos en código o `.env`:**
   - La llave `or27-cohere-trial` vive exclusivamente sellada en Windows DPAPI (`%LOCALAPPDATA%\OR27\seguridad\cohere-token.dpapi`), jamás en archivos fuente o `.env` (`G2-Sec` rechaza con `SEC-SECRET-COHERE-KEY`).

2. **Etapa L3 sobre Memoria Híbrida (`pgvector` + FTS) y Búsqueda `P1`:**
   - Modelos Cross-Encoder activos: `rerank-v5.0-pro` (titular multilingüe), `rerank-v5.0-fast`, `rerank-v4.0-pro` y `rerank-v3.5`.
   - En `app/memoria.py` (`reordenar_fragmentos_con_cohere`) y `app/tavily_integracion.py` (`rerank_cohere=True`) o `POST /api/cohere/rerank`, reordena hasta 100 fragmentos candidatos por relevancia semántica cruzada real.

3. **Guarda Mensual (`900 / 1,000` llamadas/mes) y Confinamiento de PII:**
   - Plan Trial Free `$0.00/mes` sin tarjeta con tope preventivo duro local en `900` llamadas/mes y degradación/bloqueo automático al RRF local cuando `G0` o DLP L1 detectan PII/credenciales o `strict_region_residency`.
