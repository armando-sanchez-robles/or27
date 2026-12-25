---
name: or27-neon-postgres
description: Contratos de OR27 para aplicaciones Full-Stack con PostgreSQL aislado en ramas Copy-on-Write (<500 ms) de Neon Serverless Postgres.
---

# PostgreSQL Serverless Aislado por Aplicación (`or27-neon-postgres`)

1. **Lectura exclusiva desde `DATABASE_URL`:** cuando el usuario pida PostgreSQL en una aplicación Web/API Full-Stack, lee siempre `DATABASE_URL = os.getenv("DATABASE_URL", "")` (con fallback opcional a SQLite `DB_PATH` para pruebas unitarias locales sin red). Jamás escribas credenciales, hosts `.neon.tech` ni contraseñas fijas en el código.
2. **Conexiones Serverless y TLS:** respeta `sslmode=require` presente en `DATABASE_URL` (PgBouncer `-pooler` incluido por OR27) y usa migraciones idempotentes (`CREATE TABLE IF NOT EXISTS`) al iniciar la app, ya que cada Sandbox recibe una rama efímera limpia (`init_source="schema-only"`, `expires_at` automático y `scale-to-zero` a 300 s).
3. **Consultas parametrizadas:** usa siempre marcadores parametrizados (`%s` en `psycopg` o `$1` en `asyncpg`/`pg`), nunca interpolación de cadenas (`G2-Sec`).
