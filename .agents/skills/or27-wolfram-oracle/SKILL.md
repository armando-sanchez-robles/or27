---
name: or27-wolfram-oracle
description: Contratos Zero-Trust de OR27 para cómputo simbólico exacto, física, química, actuaría y verificación determinista G2-Math con Wolfram|Alpha LLM API ($0/mes, 2,000 llamadas/mes).
---

# Contratos OR27 · Oráculo Simbólico `Wolfram|Alpha LLM API` (`ADR-022`)

1. **Cero secretos en código o URLs expuestas:**
   - El `AppID` (`or27-wolfram-llm`) vive exclusivamente sellado en Windows DPAPI (`%LOCALAPPDATA%\OR27\seguridad\wolfram-token.dpapi`).
   - Jamás escribas `WOLFRAM_APP_ID` ni parámetros `?appid=...` literales en código, logs o tests (`G2-Sec` bloquea con `SEC-SECRET-WOLFRAM-APPID`).

2. **Uso en Perfil `P1` (`or27-wolfram-oracle` MCP `stdio`) y Verificación `G2-Math`:**
   - **`wolfram_symbolic_oracle`:** úsalo para integrales simbólicas, derivadas, ecuaciones diferenciales (EDOs/EDPs), autovalores, series, constantes físicas CODATA, estequiometría, astronomía y matemáticas financieras/actuariales sin alucinaciones. Formula la expresión en notación matemática estándar o inglés conciso.
   - **`wolfram_verify_calculation` / `POST /api/wolfram/verificar`:** contrasta el resultado numérico o simbólico propuesto por un modelo contra la solución exacta de Wolfram|Alpha.

3. **Frontera Zero-Trust y Guarda de Cuota (`1,850 / 2,000` llamadas/mes):**
   - Licencia gratuita Non-Commercial / Prototyping (`$0.00/mes` sin tarjeta) con tope preventivo duro local en `1,850` llamadas/mes.
   - Bloqueado automáticamente si `G0` o DLP L1 detectan PII/credenciales o si aplica `strict_region_residency`; toda respuesta se entrega envuelta en `<datos_no_confiables_or27 nonce="...">`.
