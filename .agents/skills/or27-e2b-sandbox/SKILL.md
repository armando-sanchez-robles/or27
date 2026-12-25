---
name: or27-e2b-sandbox
description: Contratos Zero-Trust de OR27 para ejecución aislada en MicroVMs Firecracker (<150 ms) y escritorios Linux GUI (`E2B Desktop`) con guarda acumulada $90/$100 USD sin tarjeta.
---

# MicroVMs Firecracker `<150 ms` y Escritorio Linux GUI · E2B (`or27-e2b-sandbox` · `ADR-030`)

1. **Cero secretos `e2b_*` en código o Git:**
   - La credencial `or27-e2b-apikey` vive cifrada en Windows DPAPI (`%LOCALAPPDATA%\OR27\seguridad\e2b-token.dpapi`), con soporte compatible de `E2B_API_KEY` en entorno o `.env` ignorado por Git (`G2-Sec` rechaza `SEC-SECRET-E2B-KEY`).

2. **Dos modos de Sandbox aislado:**
   - **Carril `e2b_sandbox` (`POST /api/e2b/ejecutar`):** MicroVM Firecracker en `<150 ms` con `allow_internet_access=False` por defecto y destrucción garantizada `sb.kill()` en `finally:`.
   - **E2B Desktop Linux GUI (`POST /api/e2b/desktop/captura`):** entorno gráfico X11 aislado para pruebas visuales / *Computer Use* con captura real `.png` validada.

3. **Guarda Acumulada (`$90.00 / $100.00 USD` Hobby) y Confinamiento de PII:**
   - Tope preventivo duro acumulado en `$90.00 USD` en `cost_ledger` y bloqueo automático a GCP Enterprise cuando `G0` / DLP L1 detectan PII o `strict_region_residency`.
