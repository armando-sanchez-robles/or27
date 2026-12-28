# `ADR-050` · Auditoría sellada sin resellado, legado de un solo uso y ancla remota en GCS

> Parte de la memoria viva de OR27. Índice: [MEMORIA_DISENO_OR27.md](../../../MEMORIA_DISENO_OR27.md) · [Índice de ADRs](README.md).

**Fecha:** 28 de diciembre de 2026 · **Estado:** aceptada y aplicada (Iteración 16, Bloque 1) · **Decisiones del usuario:** sellar el legado, ancla en GCS con retención de 30 días en ubicación dedicada.

## Contexto

La revalidación del 28-dic ([MEJORAS_REVISION_PROFUNDA_2026-12-28.md](../../../MEJORAS_REVISION_PROFUNDA_2026-12-28.md), `S1`, `S2`, `S3`, `S9`) demostró cuatro ataques que funcionaban sobre `v7.1.0`:

- adulterar una fila de `event_log` y marcar `orden_tarea = 0` hacía que el siguiente arranque la re-firmara;
- borrar el archivo de anclas, o restaurar una copia antigua, se aceptaba como íntegro;
- un fallo de DPAPI dejaba la llave HMAC en claro en disco sin avisar;
- la base real no tenía ninguna cadena verificable.

## Decisión

1. **El arranque no firma nada.** Se eliminó el resellado automático de `app/eventos.py`. Una fila sin sello válido es corrupción.
2. **Documento de anclas v2** (`app/cumplimiento.py`): raíz firmada sobre todo el documento, contador monótono `n`, marca de nivel máximo (`.hwm`) y candado entre procesos. Ausente con eventos, borrado, adulterado o retrocedido es **fallo**; un documento no confiable no se "repara" escribiendo encima.
3. **Legado sellado, de un solo uso por instalación** (`python -m app.cumplimiento sellar-legado [--confirmar]`): guarda fuera de la tabla un resumen firmado de las filas tal como están, sin reescribirlas. Tras el primer sellado se fija `legado_corte`; todo lo no sellado se rechaza como `LEGADO_CERRADO`. La garantía se declara por tarea: `desde_el_primer_evento`, `desde_el_sellado_de_legado` o `sin_garantia`.
4. **Sin llave en claro como caída silenciosa:** en Windows un fallo de DPAPI aborta; fuera de Windows la llave en archivo exige `OR27_AUDIT_KEY_MODE=archivo`. `/api/salud` expone `auditoria.proteccion_llave`.
5. **Ancla remota en GCS** (`app/ancla_remota.py`): puntos de control del documento firmado en `gs://or27-auditoria-<número de proyecto>/audit-anchors/<instalación>/<n>.json`, creados con `ifGenerationMatch=0`, en un **bucket dedicado con política de retención de 30 días**. Opt-in por configuración operativa (`ancla_remota: gcs`); publicación en segundo plano con intervalo mínimo; sin red el veredicto es `no_disponible`, nunca `verificada`. Plazo, prefijo e intervalo en `inventario/precios_modelos.json` (`ancla_auditoria_gcs`).

### Por qué bucket dedicado y no un prefijo del bucket de artefactos

El usuario pidió "prefijo dedicado". La política de retención de GCS es del bucket entero: aplicarla a `or27-artefactos-…` habría impedido limpiar artefactos y respaldos durante 30 días. Se creó un bucket dedicado, con el prefijo `audit-anchors/` dentro, que cumple la intención (ubicación propia con retención) sin ese efecto lateral. La cuenta de ejecución solo tiene `objectCreator` y `objectViewer` en él.

## Resultado verificado

- Sellado aplicado sobre Cloud SQL: 17 tareas, 240 eventos, 0 omitidas. Verificación posterior: 17 de 17 íntegras, garantía `desde_el_sellado_de_legado`.
- Primer punto remoto publicado y verificado. Un intento de borrado del objeto con la cuenta propietaria fue rechazado por GCS (retención hasta el 27-ene-2027).
- Suite #57 (`app/verificar_iteracion_16_rutas.py`): 12 ataques sobre la cadena local y 7 pruebas del ancla remota, incluida la restauración coherente de documento y marca tras truncar, que en local no se distingue y contra el punto remoto da `DIVERGENCIA`.

## Límites declarados

- **La política de retención no está bloqueada** (*Bucket Lock*): quien tenga `storage.buckets.update` en el proyecto puede quitarla. Bloquearla es irreversible y queda como decisión futura del usuario.
- Lo ocurrido entre el último punto publicado y el ataque no está cubierto por el ancla remota (intervalo mínimo de 5 minutos); `cambios_locales_sin_publicar` y `/api/salud` lo muestran.
- El sello de legado prueba que las filas no cambian **desde el sellado**, no que fueran correctas antes.
- Frente a quien controla la cuenta de Windows y además el proyecto de GCP, esto es evidencia de manipulación, no inmutabilidad.
