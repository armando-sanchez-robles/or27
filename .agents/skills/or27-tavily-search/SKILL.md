---
name: or27-tavily-search
description: Contratos Zero-Trust de OR27 para búsqueda web agéntica, extracción limpia de URLs y MCP oficial con Tavily Researcher Free ($0/mes sin tarjeta, 1,000 créditos/mes).
---

# Contratos OR27 · Tavily AI Search & Extract (`ADR-025`)

1. **Cero secretos en código o `.env`:**
   - La API key definitiva (`tvly-*`) vive sellada en Windows DPAPI (`%LOCALAPPDATA%\OR27\seguridad\tavily-token.dpapi`), jamás en archivos fuente, `.env` versionados ni logs (`G2-Sec` rechaza con `SEC-SECRET-TAVILY-KEY`).

2. **Integración en Perfil `P1` (`https://mcp.tavily.com/mcp/`) y API REST:**
   - En Perfil `P1` (`web_general` / búsqueda agéntica citada), OR27 monta `tavily-mcp` (`https://mcp.tavily.com/mcp/`) de forma efímera solo cuando `contiene_sensibles=False`.
   - Endpoints internos: `POST /api/tavily/buscar` (`search_depth="basic"` 1 crédito o `"advanced"` 2 créditos) y `POST /api/tavily/extraer` (anti-SSRF sobre URLs públicas), ambos envueltos en `<datos_no_confiables_or27 nonce="...">`.

3. **Guarda Mensual (`900 / 1,000` créditos/mes):**
   - Plan Researcher Free `$0.00/mes` sin tarjeta con tope preventivo duro local en `900` créditos/mes y bloqueo automático ante `G0`/DLP L1 o `strict_region_residency`.
