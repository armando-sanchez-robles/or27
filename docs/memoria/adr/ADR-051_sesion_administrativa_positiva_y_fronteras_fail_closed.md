# `ADR-051` · Sesión administrativa solo para la página local, `#empresas` solo admin y fronteras que fallan cerrado

> Parte de la memoria viva de OR27. Índice: [MEMORIA_DISENO_OR27.md](../../../MEMORIA_DISENO_OR27.md) · [Índice de ADRs](README.md).

**Fecha:** 28 de diciembre de 2026 · **Estado:** aceptada y aplicada (Iteración 16, Bloque 2) · **Decisiones del usuario:** endurecer el modo por defecto sin hacer obligatorio `OR27_REQUIRE_AUTH`; exigir rol `admin` en todo `/api/empresas/*` sin descongelar `#empresas`.

## Contexto

La revalidación del 28-dic ([MEJORAS_REVISION_PROFUNDA_2026-12-28.md](../../../MEJORAS_REVISION_PROFUNDA_2026-12-28.md), `S4` a `S8`, `S10` a `S12`) demostró, ejecutándolo:

- `GET /api/sesion` entregaba el token de sesión a cualquiera, y ese token valía como autorización administrativa: emitir Virtual Keys, activar FinOps restrictivo, aprobar gates. Una Virtual Key de tenant hacía lo mismo.
- `#empresas` no aísla por tenant.
- La primera llamada a `/api/mcp` marcaba como interrumpidas tareas ajenas.
- El runner seguía ejecutando si el kernel no concedía el aislamiento de red.
- El análisis estático y el DLP se evadían con alias de importación, tokens partidos y codificaciones triviales.
- El filtro de entrega a revisores `G2+` era una lista negra evadible con variantes de nombre de Windows.

## Decisión

1. **La sesión local solo existe para la página local** (`server._es_navegador_mismo_origen`): `/api/sesion` devuelve el token, y el servidor fija la cookie, únicamente si la petición viene del mismo origen y no trae ninguna credencial de API. Una llamada cruda recibe `csrf_token` vacío (el endpoint sigue sirviendo como sonda de disponibilidad).
2. **Una Virtual Key no asciende.** Su presencia descarta la sesión: el rol es el de la clave.
3. **Fuera de la página local, lo administrativo exige credencial positiva** (`X-OR27-Admin-Token` o Virtual Key con rol `admin`), también en modo por defecto.
4. **El token rota tras cada operación sensible hecha con la sesión** (emitir, rotar o revocar claves; cambiar la política FinOps). La respuesta entrega el nuevo y la cookie se renueva sola.
5. **Rol `admin` explícito** en `/api/empresas/*` (aplicado al montar el router en `server.py`, sin editar el módulo congelado), `/api/evaluacion/gepa*`, `/api/upstash/redis/comando`, `DELETE /api/neon/ramas/{id}` y `/api/code-agent/ejecutar`.
6. **Abrir el almacén no es reconciliar** (`estado.iniciar(reconciliar=False)` desde MCP): solo el arranque del servidor marca tareas como interrumpidas.
7. **El runner falla cerrado:** con la red deshabilitada, si el kernel no concede un namespace de red vacío el código no se ejecuta y el resultado es `infraestructura` (`INFRA_SIN_AISLAMIENTO`). El resultado declara `aislamiento_red`: `kernel`, `guarda_proceso` o `red_permitida`.
8. **SAST y DLP declaran su alcance:** son defensa en profundidad, no frontera. Se añadió resolución de alias, `ctypes`/`pty`, `getattr` sobre módulos de ejecución, `child_process`, reglas mínimas para `.sh`, `.ps1` y `Dockerfile`, y se dejaron de omitir los archivos de prueba. El DLP normaliza caracteres de ancho cero, une literales partidos, decodifica base64 candidato y reconoce formas JSON y PEM cifrado.
9. **Filtro `G2+` por lista blanca** de extensiones, con rechazo de cualquier nombre que Windows pueda resolver a un archivo de instrucciones de agente.

## Medición que sostiene el punto 7

Job de diagnóstico temporal en Cloud Run gen2 con la imagen del runner (creado, ejecutado y borrado el 28-dic): como root, `unshare(CLONE_NEWNET)` devuelve 0; antes de aislar, el contenedor conecta a internet; después, no. Es decir, el aislamiento de kernel está disponible y exigirlo no rompe la ejecución.

## Límites declarados

- **`Sec-Fetch-Site` lo fija el navegador; un proceso local puede falsificarlo.** Esto cierra el ascenso de una Virtual Key, las llamadas crudas y el origen cruzado. No detiene a un proceso hostil que corra con la cuenta de Windows del usuario; para eso hace falta `OR27_REQUIRE_AUTH=1` o un arranque con credencial de un solo uso (registrado en el backlog).
- **Con `arranque_web`, el aislamiento es solo la guarda dentro del proceso** (`aislamiento_red: guarda_proceso`): servidor y pruebas necesitan compartir loopback y hoy se lanzan por separado.
- La imagen del runner conserva `pip`, `uv` y `npm`; sin red no pueden instalar nada, pero retirarlos queda pendiente de una reconstrucción verificada.
- `subprocess` con lista de argumentos y sin `shell=True` se permite a propósito.
