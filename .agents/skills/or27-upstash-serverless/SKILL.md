---
name: or27-upstash-serverless
description: Contratos de OR27 para caché Redis HTTPS, rate-limiting distribuido y colas/webhooks diferidos QStash ($0 sin tarjeta) en aplicaciones Full-Stack.
---

# Caché Redis HTTPS y Colas QStash Aisladas (`or27-upstash-serverless`)

1. **Variables inyectadas por OR27:** lee `UPSTASH_REDIS_REST_URL = os.getenv("UPSTASH_REDIS_REST_URL", "")`, `UPSTASH_REDIS_REST_TOKEN = os.getenv("UPSTASH_REDIS_REST_TOKEN", "")`, `UPSTASH_REDIS_NAMESPACE = os.getenv("UPSTASH_REDIS_NAMESPACE", "or27:app:default:")` y `QSTASH_TOKEN = os.getenv("QSTASH_TOKEN", "")`. Jamás escribas tokens fijos en el código (`G2-Sec`).
2. **Aislamiento de claves y TTL:** prefija todas las claves Redis con `UPSTASH_REDIS_NAMESPACE` y asigna siempre expiración `EX` (ej. `3600` s); nunca ejecutes `FLUSHALL` ni `FLUSHDB`.
3. **Transporte Serverless HTTPS:** usa `@upstash/redis` / `@upstash/ratelimit` / `@upstash/qstash` o peticiones HTTPS REST (`POST $UPSTASH_REDIS_REST_URL`), evitando conexiones TCP persistentes en contenedores *scale-to-zero*.
