---
name: or27-tiingo-market
description: Contratos Zero-Trust de OR27 para precios bursátiles OHLCV ajustados (`adjClose`), cotizaciones IEX y criptoactivos con Tiingo Starter ($0/mes sin tarjeta) en Perfil P1.
---

# Datos Bursátiles OHLCV, IEX y Cripto · Tiingo Starter (`or27-tiingo-market` · `ADR-028`)

1. **Cero secretos en código, query strings o `.env`:**
   - El token `or27-tiingo-starter` vive sellado en Windows DPAPI (`%LOCALAPPDATA%\OR27\seguridad\tiingo-token.dpapi`) y solo viaja por cabecera HTTPS `Authorization: Token ...` (`G2-Sec` rechaza `SEC-SECRET-TIINGO-TOKEN`).

2. **Herramientas MCP de solo lectura en Perfil `P1` (`or27-tiingo-market`):**
   - `tiingo_daily_prices`: series históricas OHLCV con `adjClose`, `divCash` y `splitFactor` para acciones y ETFs (`AAPL`, `MSFT`, `NVDA`, `SPY`, `QQQ`), ideal para combinar con `SEC EDGAR` (`10-K`/`10-Q`) y `FRED` (`DGS10`, `FEDFUNDS`) en modelos `.xlsx`.
   - `tiingo_iex_quote`: cotizaciones intradía / último precio IEX para hasta 10 tickers por llamada.
   - `tiingo_crypto_prices`: barras OHLCV agregadas de criptoactivos (`btcusd`, `ethusd`, `solusd`).

3. **Triple Guarda Starter Free:**
   - `45 / 50` llamadas/hora, `900 / 1,000` llamadas/día y `450 / 500` símbolos únicos/mes; bloqueado ante PII (`G0`/DLP L1).
