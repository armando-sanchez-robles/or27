---
name: or27-nvidia-nim
description: Contratos Zero-Trust de OR27 para microservicios GPU especializados NVIDIA NIM (`Nemotron 3.5 Super VL 120B`, `Lightning 30B`, `Poolside Laguna XS 2.1`) y optimización logística VRP/TSP (`cuOpt` + Held-Karp exacto) ($0/mes, <=36 rpm).
---

# Microservicios GPU Especializados y Optimización VRP · NVIDIA NIM (`or27-nvidia-nim` · `ADR-029`)

1. **Cero secretos `nvapi-*` en código o `.env`:**
   - La credencial `or27-nvidia-nim` vive sellada en Windows DPAPI (`%LOCALAPPDATA%\OR27\seguridad\nvidia-nim-token.dpapi`), jamás en código o `.env` (`G2-Sec` rechaza `SEC-SECRET-NVIDIA-NIM-KEY`).

2. **Herramientas MCP en Perfil `P1` (`or27-nvidia-nim`) y Endpoints REST:**
   - `nvidia_cuopt_vrp_solver` (`POST /api/nvidia-nim/optimizar-rutas`): resuelve ruteo vehicular capacitado (VRP) y TSP con costo total matemáticamente verificado (`cuOpt` GPU con respaldo determinista exacto Held-Karp / 2-opt).
   - `nvidia_nim_specialized_gpu` (`POST /api/nvidia-nim/inferencia`): invoca `nvidia/nemotron-3.5-lightning-30b-a3b`, `nvidia/nemotron-3.5-super-vl-120b-a12b`, `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` y `poolside/laguna-xs-2.1` con failover automático.

3. **Límite de Tasa y Guarda Mensual:**
   - Limitador local `<= 36 req/min` (frente al tope oficial `40 RPM`), guarda preventiva en `900 / 1,000` llamadas/mes y bloqueo automático ante PII (`G0`/DLP L1).
