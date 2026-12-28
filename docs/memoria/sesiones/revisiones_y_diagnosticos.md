# Historial de sesiones · Revisiones y diagnósticos

> Parte de la memoria viva de OR27. Índice: [MEMORIA_DISENO_OR27.md](../../../MEMORIA_DISENO_OR27.md).

## Auditoría Integral Pre-Fase-3 · Coherencia E2E, Ejecutabilidad y Escalabilidad (`ADR-031` · OR27 v6.0) · 24 de diciembre de 2026

- **Brechas cerradas en código runtime y runner:**
  1. **Cableado E2E de `perfil_mcp` (`P1`/`P3`) en los 7 CLIs de código (`app/selector.py`, `app/proveedores.py`, `app/cli_principales.py`, `app/cli_adicionales.py`, `app/perfiles_mcp.py`):** montaje efímero real en runtime de los MCPs de Fase 1 y Fase 2 (`SEC EDGAR`, `FRED`, `Tiingo`, `Wolfram|Alpha`, `NVIDIA NIM`, `Kaggle MCP`, `Tavily MCP`, `OSV.dev`, `Neon MCP`, `Upstash MCP`, `zread`), manteniendo `rol="revision"` estrictamente en `P0` y degradando `P1 → P0` ante PII (incluso en turnos posteriores).
  2. **Cableado E2E de `carril_preferido` (`app/especiales.py`, `app/ejecucion.py`, `app/compuertas.py`, `app/server.py`):** conexión completa hacia `e2b_sandbox`, `modal_gpu`, `kaggle_gpu` y `kaggle_tpu` con autorización `G1` y confinamiento automático a GCP/local ante PII.
  3. **Optimización `runner/python/ejecutar.py` y suites OneDrive:** `venv` sin `ensurepip` cuando no hay `requirements.lock` (eliminando el timeout de `240 s` en `app.verificar_runner` en Windows), exclusión de `tareas/` y `resultados/` en escaneos estáticos y auditoría de los **18** `.agents/skills/*/SKILL.md`.
  4. **Escalabilidad multi-réplica (`app/server.py`, `app/almacen/postgres.py`, `app/resiliencia.py`, `app/estado.py`):** CSRF HMAC sin estado (`OR27_CSRF_SHARED_SECRET`), `OR27_QUEUE_WORKERS`, semáforo `OR27_PG_MAX_ACTIVE` en `PoolCloudSQL`, limpieza de flags efímeros en `nuevo_turno()` y rate-limiting distribuido opcional vía **Upstash Redis HTTPS** (`OR27_DISTRIBUTED_RATELIMIT=upstash`).
- **Estado actual del sistema (OR27 v6.0 · Listo para Fase 3):** **41/41 suites offline en verde** (`574.24 s`, incluida `app.verificar_coherencia_flujo`), `evaluacion.eval_gate`, `evaluacion.confiabilidad_mast` y `node --check app/ui.js` en verde; **0 secretos y 0 PII**. Por decisión del usuario el 24-dic-2026, se sube `OR27 v6.0` a `origin/main` y las micro-suscripciones pagadas de la **Fase 3 (`\$4–\$20 USD/mes`)** quedan diferidas para retomarse en una sesión futura.


## Revisión profunda integral · 26 de diciembre de 2026 (noche)

Diagnóstico sin cambios de código. Estado real de la batería en esta máquina: **53/54 suites** (falla `app.verificar_kaggle::test_07`, prueba no hermética que depende de si Modal está configurado). Se confirmaron cuatro problemas críticos (veto de suite anulable por el mismo revisor, ejecución de código generado en el host por cuatro caminos, preview en el mismo origen que la API con CSRF evitable, G0 sin contenido de adjuntos) y varios altos. Detalle en la bitácora del 26-dic (noche) de [MEMORIA_DISENO_OR27.md](../../../MEMORIA_DISENO_OR27.md) y plan de remediación priorizado en su Sección 6.


## Nota del 27-dic-2026 (tarde) · Revisión profunda de v7.0.0 (solo diagnóstico)

- Estado verificado hoy en esta máquina: **54/55 suites** (falla `app.verificar_federacion_frontera::test_07` por depender de la autenticación real de `vibe`), Eval Gate 6/6, MAST OK, 3 módulos JS OK. `main` va 12 commits por delante de `origin/main`.
- Hallazgos, juicio sobre las metas y orden de remediación: [MEJORAS_REVISION_PROFUNDA_2026-12-27.md](../../../MEJORAS_REVISION_PROFUNDA_2026-12-27.md). Resumen en la bitácora y en la Sección 6 (#31) de [MEMORIA_DISENO_OR27.md](../../../MEMORIA_DISENO_OR27.md).
- No se modificó código. Pendiente de decisión del usuario: qué bloques ejecutar y el alcance de `#empresas`.
