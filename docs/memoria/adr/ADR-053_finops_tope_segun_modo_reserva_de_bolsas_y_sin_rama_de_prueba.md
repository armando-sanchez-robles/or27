# `ADR-053` · Tope diario según el modo, reserva atómica de las bolsas de dinero y producción sin rama de prueba

> Parte de la memoria viva de OR27. Índice: [MEMORIA_DISENO_OR27.md](../../../MEMORIA_DISENO_OR27.md) · [Índice de ADRs](README.md).

**Fecha:** 28 de diciembre de 2026 · **Estado:** aceptada y aplicada (Iteración 16, Bloque 4) · **Origen:** hallazgos `F1` a `F7` de [MEJORAS_REVISION_PROFUNDA_2026-12-28.md](../../../MEJORAS_REVISION_PROFUNDA_2026-12-28.md) y `I16-4.1` a `I16-4.4` de [PLAN_ITERACION_16.md](../../../PLAN_ITERACION_16.md).

## Contexto

- El gobierno de conectores devolvía 429 en 33 endpoints cuando el tenant superaba `max_daily_usd` medido en `api_equivalente_usd`, que incluye el uso cubierto por Ultra con desembolso de $0, sin mirar el modo FinOps. Rozaba el invariante "no limitar Ultra" (`F1`).
- Las bolsas de dinero (Anthropic, OpenAI, Modal, Deepgram, Lyria) leían el saldo y después gastaban: dos llamadas simultáneas veían el mismo saldo (`F2`).
- La reserva de E2B vivía 180 s y la operación hasta 630 s; solo apartaba el costo mínimo; una MicroVM que fallaba después de crearse no dejaba costo asentado (`F4`).
- Quedaban topes escritos en código con formas que la prueba de literales no veía (`F3`).
- El ahorro neto restaba la suscripción mensual completa, y completa a cada tenant; un proveedor que el catálogo no conoce generaba "ahorro" (`F5`).
- `OR27_TEST_HERMETIC=1` cambiaba el comportamiento de producción en tres sitios (`F6`).
- El validador aceptaba `modo_predeterminado = "aplicacion_activa"` y tres secciones con importes no tenían vigencia ni fuente (`F7`).

## Decisión

### Tope diario de la clave (`finops.evaluar_tope_diario_clave`)

1. **En `simulacion_paralela` el tope en dinero avisa y no bloquea.** Mide `api_equivalente_usd`, registra un aviso (una vez por clave y día) y responde con la cabecera `X-OR27-FinOps-Aviso`.
2. **Solo `aplicacion_activa` bloquea, y mide `desembolso_neto_usd`:** el dinero que sale de verdad. Uso de Ultra con desembolso $0 no bloquea en ningún modo.
3. El modo sale de la clave (`modo_finops`) y, si no lo declara, de la política global.
4. **El 429 por RPM/TPM es independiente del modo:** protege de abuso, no es un tope de dinero.

### Reserva de las bolsas de dinero

5. **`finops.reservar_bolsa_creditos_api`** comprueba el tope y aparta el peor caso en una sola transacción (lo asentado más lo apartado por operaciones en vuelo). Quien llama asienta el costo real y libera, también si la operación falla. `verificar_tope_bolsa_creditos_api` queda para tableros: solo lee.
6. **El peor caso es el tope real de la operación:** `max_tokens` acotado en Anthropic, el plazo completo en Modal (antes una fracción), la vida máxima de la MicroVM en E2B (antes el mínimo).
7. **La reserva vive el timeout máximo de la operación más un margen** (`finops.ttl_reserva_segundos`; plazo por defecto y margen en `reservas_cuota` del catálogo).
8. **E2B asienta el costo de toda MicroVM que llegó a crearse**, termine bien o mal.
9. **Lyria** aparta cada solicitud contra su tope mensual. Su presupuesto se mide por modelo (`lyria-*`) y no por proveedor, porque las filas se asientan como `vertex` o como `gemini-api`; por eso las reservas admiten ahora alcance por prefijo de modelo y cualquier proveedor.

### Catálogo

10. **`modo_predeterminado` solo puede ser `simulacion_paralela`.** El validador rechaza cualquier otro valor: el invariante deja de depender de que nadie edite el JSON.
11. `infraestructura`, `suscripciones_planas` y `presupuestos_defecto` exigen vigencia y fuente en `metadatos_secciones`. Las que salen de una tarifa pública citan su URL; las que son una declaración o una decisión propia citan `fuente_interna`.
12. **Vigencia y fuente de las tarifas se exigen por familia**, no por modelo (un proveedor publica todos sus modelos en la misma página). Un modelo puede declarar las suyas y prevalecen. Cada costo calculado informa `origen_vigencia`.
13. Pasan al catálogo: límites locales de RPM/TPM, mínimos y máximos admitidos al emitir una clave, máximos de presupuesto que acepta la API y plazos de reserva. La prueba de literales reconoce ahora el respaldo numérico de una variable de entorno, el literal de `min`/`max` junto a un importe, `Field(le=…)`, las expresiones aritméticas de literales y el plazo de las reservas; primero comprueba que el detector ve cada forma en un fragmento sembrado.

### Ahorro

14. **La suscripción se prorratea por la parte del mes transcurrida.**
15. **En la vista de un tenant solo se carga su parte**, proporcional a su uso de las suscripciones en el mes. La suma de las partes es el total prorrateado; un tenant sin uso carga $0.
16. **Un proveedor sin precio de catálogo no aporta ahorro** (`sin_precio: true`, `ahorro_ultra_usd: 0`) y el tablero lo lista en `proveedores_sin_precio`.

### Sin rama de prueba en producción

17. **Ningún código de producción lee `OR27_TEST_HERMETIC`.** La variable desaparece también del runner y del CI.
18. **Mistral Vibe se decide por catálogo:** `suscripciones_planas[mistral_vibe].activa` (hoy `true`, suscripción de $15/mes confirmada por el usuario) prevalece sobre la detección local de la credencial, que solo se usa si el catálogo no declara nada (`finops.estado_suscripcion_vibe`).
19. **El runner da a cada suite su propio directorio de datos** con `OR27_DATA_DIR`, una variable operativa que ya existía. Las suites dejan de escribir en la carpeta de datos del repositorio.
20. La sincronización con GCS solo depende de `OR27_SQLITE_GCS_SYNC`, que el runner ya purgaba.

## Consecuencias

- Un tenant en modo por defecto puede superar `max_daily_usd` sin ser frenado: es lo que pide el invariante. Quien necesite un tope duro debe emitir la clave en `aplicacion_activa`, y ese tope mide desembolso, no equivalente API.
- Las reservas apartan más que antes (peor caso), así que una bolsa casi agotada rechaza operaciones que antes pasaban y que habrían cabido si costaban poco. Se prefiere rechazar a pagar con tarjeta.
- Mientras una operación está en vuelo y ya asentó su costo, reserva y asiento cuentan a la vez durante un instante: el error es hacia el lado conservador.
- `ahorro_neto_real_usd` cambia de valor respecto a versiones anteriores: sube a principios de mes (prorrateo) y deja de ser negativo para tenants sin uso.
- Si el titular cancela Vibe debe poner `activa: false` en el catálogo; la detección local ya no corrige una declaración equivocada.

## Límites conocidos (backlog 44 a 48)

- **Axion** conserva su guarda de solo lectura. Su suma usa `gcp_bruto_usd` sobre modelos `axion:*` y hoy ningún código asienta filas con ese modelo, así que la guarda no ve gasto alguno.
- **Modal** no asienta costo cuando el contenedor falla; **Anthropic y OpenAI** no asientan nada si se llaman sin `task_id`.
- **Cotas que no son duras:** OpenAI no envía `max_output_tokens`, así que su reserva es una estimación; Deepgram STT reserva por duración estimada.
- Los **timeouts de los conectores** son constantes de módulo compartidas por la llamada y por la reserva; no están en el catálogo. `cuotas_modal.reserva_minima_segundos` y `reserva_timeout_ratio` quedaron sin lector.
- El camino PostgreSQL de las reservas de bolsa no se ha ejercido contra Cloud SQL real; las pruebas corren en SQLite.
- Los límites de RPM/TPM de la prueba de literales solo se vigilan en `Field(...)`, no en `min`/`max`.
- `#empresas` sigue excluido de la prueba de literales (módulo congelado).

## Verificación

Suite #57 (`FinOpsSegunModo`, 9 pruebas por HTTP y sobre el tablero), Suite #59 `verificar_iteracion_16_finops` (13 pruebas: 20 hilos contra saldo para 3, reserva de 600 s, liberación al fallar, MicroVM fallida asentada, plazo completo en Modal, Lyria) y `test_01b` de `verificar_finops`. Diez de las once pruebas de conectores fallan con el código anterior.
