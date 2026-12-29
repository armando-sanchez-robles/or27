# OR27 · Estado Operativo Vigente (`v7.1.0` · `ADR-048` · 28 de diciembre de 2026)

- **Versión activa:** **`OR27 v7.1.0`** ([PLAN_ITERACION_15.md](PLAN_ITERACION_15.md), [README.md](README.md), [MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md)). Planes históricos `PLAN_ITERACION_1..14` archivados en [docs/planes_historicos/](docs/planes_historicos/).
- **Arranque y apagado verificados (`$LASTEXITCODE` estricto):**
  - Cloud SQL PostgreSQL 16 + `pgvector` + Cloud Run: `.\iniciar_or27_cloud.ps1`
  - SQLite local fuera de OneDrive (`%LOCALAPPDATA%\OR27\datos`) respaldada en Google Cloud Storage (`gs://or27-artefactos-14036266998/sqlite-sync/`): `.\iniciar_or27_cloud.ps1 -Backend sqlite -SqliteGcsSync`
  - Apagado y recolección paginada de previews (Cloud Run + Neon + Upstash): `.\detener_or27_cloud.ps1`
- **Compuertas de calidad (`56/56` suites offline 100 % herméticas + JS unit tests + Postgres 16 CI):**
  `node --check app/ui.js`, `node --test app/test_ui_helpers.mjs`, `python -X utf8 -B inventario/comprobar.py`, `python -X utf8 -B -m evaluacion.eval_gate`, `python -X utf8 -B -m evaluacion.confiabilidad_mast` y `python -X utf8 -B -m app.ejecutar_pruebas --workers 4`.
- **Base vigente: Cloud SQL `or27-pg-central`** ([ADR-049](docs/memoria/adr/ADR-049_cloud_sql_como_base_vigente_y_configuracion_operativa.md)). La elige `%LOCALAPPDATA%\OR27\config\operacion.json` (`python -m app.config_operativa mostrar`). Las copias SQLite están archivadas como `*.migrada-2026-12-28`. Con la instancia apagada OR27 no arranca: no cae a SQLite.
- **Iteración 16 en curso** ([PLAN_ITERACION_16.md](PLAN_ITERACION_16.md)): **Bloques 1 a 6 cerrados** ([ADR-050](docs/memoria/adr/ADR-050_auditoria_sellada_sin_resellado_y_ancla_remota_gcs.md), [ADR-051](docs/memoria/adr/ADR-051_sesion_administrativa_positiva_y_fronteras_fail_closed.md), [ADR-052](docs/memoria/adr/ADR-052_admision_unica_fencing_preventivo_y_veto_por_mutacion.md), [ADR-053](docs/memoria/adr/ADR-053_finops_tope_segun_modo_reserva_de_bolsas_y_sin_rama_de_prueba.md), [ADR-054](docs/memoria/adr/ADR-054_base_vigente_exigida_respaldo_de_auditoria_y_dependencias_con_hash.md)). [ADR-055](docs/memoria/adr/ADR-055_oraculos_medidos_metricas_de_corrida_runner_estricto_y_descubrimiento_de_pruebas.md). Siguiente: Bloque 7 (baterías vivas; **cada peldaño requiere autorización del usuario**). Un commit por bloque. Las baterías vivas requieren autorización del usuario peldaño a peldaño.
- **Flujos:** una tarea solo recibe trabajo por `server.admitir_trabajo` (409 si ya tiene un job vivo); un gate solo se resuelve si fue emitido y la tarea está en pausa; la suite independiente debe fallar contra el producto mutado. Batería: 59 suites, usar `--workers 3` en este equipo.
- **FinOps:** `max_daily_usd` de una clave avisa y no bloquea en `simulacion_paralela`; solo bloquea en `aplicacion_activa` y midiendo desembolso. Todo gasto contra una bolsa de dinero pasa por `finops.reservar_bolsa_creditos_api` (aparta el peor caso y se libera al terminar). Vibe se cobra según `suscripciones_planas[mistral_vibe].activa` del catálogo. `OR27_TEST_HERMETIC` ya no existe: el runner aísla cada suite con `OR27_DATA_DIR`.
- **Evaluación:** oráculos `A1–A5` con tasa de error medida (`python -m evaluacion.medir_oraculos`); una corrida se recalcula con `python -m evaluacion.metricas <corrida>`. La corrida del 27-dic recalculada: 31/45 conversaciones completas, juez interno con especificidad 0.25 y kappa −0.01, costo `$48.31` (piso). **Ningún arreglo de v7.1.0 ni de la Iteración 16 tiene corrida viva.** El runner falla con `FAILED` impreso, suites bajo su mínimo u omitidos no declarados; 61 suites.
- **Arranque:** el servidor se niega a arrancar en SQLite si la instalación declara Cloud SQL y no se definió `OR27_DB_BACKEND`; usar `iniciar_or27_cloud.ps1`. `/api/salud` muestra la base en uso (`almacen`).
- **Respaldo de la auditoría:** `python -m app.respaldo_auditoria exportar --salida <archivo>` (cifrado con contraseña; **aún no se ha generado ningún respaldo real**). Dependencias: `requirements.lock` y `requirements-postgres.lock` se regeneran con el comando de su cabecera.
- **Ancla de auditoría:** bucket dedicado con retención de 30 días **sin bloquear**, por decisión del usuario (28-dic).
- **Sesión administrativa:** fuera de la página local, lo administrativo (incluido todo `/api/empresas/*`) exige `X-OR27-Admin-Token` o Virtual Key `admin`. Las pruebas que actúan como la página envían `Sec-Fetch-Site: same-origin`.
- **Auditoría:** `python -m app.cumplimiento verificar` (incluye el veredicto del ancla remota). El sellado de legado ya se usó: es de un solo uso.
- **Alcance de `#empresas`:** congelado intacto como módulo demostrativo/experimental `v7.0.0` (`0` archivos modificados en Iteración 15).

---

## Nota del 28-dic-2026 (tarde) · Revalidación de v7.1.0 (solo diagnóstico)

- Estado verificado: **56/56 suites** (532 tests), Eval Gate 6/6, MAST, JS y CI remoto en verde sobre `0bd86f0`.
- El verde no cubre varias garantías: cadena `event_log` re-firmable al arrancar, admin anónimo en modo por defecto, doble ejecución por `/mensajes`, veto de aserciones sin aplicar, oráculos `A1–A5` laxos. Detalle y orden de remediación: [MEJORAS_REVISION_PROFUNDA_2026-12-28.md](MEJORAS_REVISION_PROFUNDA_2026-12-28.md) y ítem #35 del [backlog de remediaciones](docs/memoria/backlog/nucleo_calidad_y_remediaciones.md).
- Correcciones a cifras publicadas en el historial: costo de la batería viva **$48.31** conocido (no $100.80); 18 perfiles LLM activos (no 29); los arreglos `#32` no tienen validación viva; los hashes de la Iteración 15 reales son `150dfb3`, `da94806`, `00bb88c`, `af05427`, `2d4cd07`.
- No se modificó código. Pendiente de decisión: qué bloques ejecutar y el alcance de `#empresas`.
- **Siguiente paso:** [PLAN_ITERACION_16.md](PLAN_ITERACION_16.md) guardado (8 bloques, `0` código aplicado). Espera autorización y las 7 decisiones de su Sección 4.
- **Decisiones tomadas el 28-dic (noche):** rol `admin` en `/api/empresas/*` sin descongelar `#empresas`; endurecer la autenticación por defecto; ancla de auditoría en GCS con retención; baterías vivas por etapas empezando por una sencilla; Vibe es suscripción de `$15/mes`; memoria viva partida en índice + `docs/memoria/`.

---

## Historial

El historial acumulado desde el 14 de diciembre de 2026 está en `docs/memoria/sesiones/`, por tema: [núcleo e iteraciones](docs/memoria/sesiones/nucleo_e_iteraciones.md) · [evaluación y baterías](docs/memoria/sesiones/evaluacion_y_baterias.md) · [proveedores e integraciones](docs/memoria/sesiones/proveedores_e_integraciones.md) · [#empresas](docs/memoria/sesiones/empresas.md) · [revisiones y diagnósticos](docs/memoria/sesiones/revisiones_y_diagnosticos.md) · [piloto Azure](docs/memoria/sesiones/azure_piloto.md). Este archivo solo conserva el estado vigente.
