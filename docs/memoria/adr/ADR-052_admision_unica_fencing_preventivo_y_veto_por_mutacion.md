# `ADR-052` · Admisión única de trabajo, fencing que previene y veto determinista por mutación

> Parte de la memoria viva de OR27. Índice: [MEMORIA_DISENO_OR27.md](../../../MEMORIA_DISENO_OR27.md) · [Índice de ADRs](README.md).

**Fecha:** 28 de diciembre de 2026 · **Estado:** aceptada y aplicada (Iteración 16, Bloque 3) · **Origen:** hallazgos `N1` a `N10` de [MEJORAS_REVISION_PROFUNDA_2026-12-28.md](../../../MEJORAS_REVISION_PROFUNDA_2026-12-28.md) y `I16-3.1` a `I16-3.5` de [PLAN_ITERACION_16.md](../../../PLAN_ITERACION_16.md).

## Contexto

La revalidación reprodujo, por HTTP y con el despachador real:

- Tras cancelar, `POST /mensajes` lanzaba un segundo worker mientras el primero seguía produciendo (`N1`).
- Resolver cualquier `gate_id` con la tarea en vuelo la dejaba en `ejecutando` para siempre: el worker chocaba con `ConflictoEstado` y retornaba en silencio (`N2`).
- Cancelar durante un fallo transitorio dejaba la tarea `pendiente` sin job (`N3`).
- Con el lease vencido y el worker vivo, dos workers producían a la vez; el fencing lo detectaba después, no antes (`N4`).
- El veto "tres aserciones" no se aplicaba; pasaban `assert x == x`, aserciones en `if False`, suites omitidas (`N5`).
- Rechazar un desempate humano dejaba `bloqueada` con `INCIERTO`; aprobar no actualizaba `revision.md`; un gate aprobado por adelantado forzaba `APROBADO` (`N6`, `N7`).
- Migraciones registradas sin tabla y bloqueos entre arranques simultáneos; componentes que chocaban por nombre base; spool sin candado entre procesos (`N8` a `N10`).

## Decisión

### Admisión de trabajo

1. **Una sola puerta: `server.admitir_trabajo`** (`encolar` es su alias). La comprobación "esta tarea no tiene otro job vivo" y la inserción del job son **una operación atómica en la base** (`cola.encolar_trabajo(exclusivo=True)`): una sentencia condicional en SQLite, bloqueo consultivo por tarea en PostgreSQL. Si hay job vivo se responde 409.
2. **"Job vivo"** (`cola.tiene_trabajo_activo`): encolado sin cancelar, con lease vigente (aunque tenga cancelación pedida, porque su worker sigue dentro) o con lease vencido que aún puede reclamarse.
3. `/mensajes`, `reanudar`, `resolver_gate` y el puente MCP comprueban esa condición **antes** de modificar la tarea. `/mensajes` además rechaza una tarea en `esperando_aprobacion`.
4. **Ningún job se cierra dejando su tarea activa sin trabajo.** El despachador reconcilia tras cada cierre (`cola.reconciliar_tarea_sin_trabajo`); el barrido de leases vencidos cierra también los que tienen cancelación pedida, que antes quedaban `leased` indefinidamente.
5. **El worker nunca termina en silencio ante `ConflictoEstado`:** si ya no es dueño del job, descarta; si lo es y la tarea quedó activa, la marca `interrumpida` con causa, para que pueda reanudarse.
6. **La cancelación gana al reintento:** ante un fallo, el motor consulta primero si hay cancelación pedida y no reprograma.
7. El candado de los endpoints y el de la reconciliación son el mismo (`cola.CANDADO_ADMISION`), para que "cambiar estado y encolar" no se intercale con la reconciliación.

### Fencing

8. **`cola.exigir_lease_vigente`** se ejecuta antes de cada efecto externo: lee la fila del job y exige mismo worker y mismo intento. Va dentro de `cancelacion_solicitada`, que ya se consultaba antes de cada llamada a modelo, durante la espera de cada CLI y en el sandbox; además se llama antes de publicar entregas.
9. **Reloj monótono local:** si pasa más de un TTL desde el último latido confirmado (equipo suspendido), el worker se considera sin lease sin consultar la base.

### Veto determinista

10. **Suite independiente Python:** mínimo 3 aserciones no triviales, en pruebas que se ejecutan y en código alcanzable; al menos una debe depender de un valor que viene del producto; se rechaza la suite con más de la mitad de pruebas omitidas (`verificacion.analizar_suite`). Criterios equivalentes, por texto, para la suite Node.
11. **Prueba por mutación mínima** (`verificacion._exigir_suite_que_discrimina`): cuando la suite independiente pasa, se ejecuta una vez más contra una copia del producto en la que todas las funciones devuelven `None`. Si también pasa, el verde se degrada a no concluyente y no permite aprobar. Se hace una vez por versión de las suites.
12. **Los vetos se aplican después del consenso y después de cualquier aprobación humana** (`motor.aplicar_vetos_deterministas`). Al reanudar tras aprobar un desempate se vuelve a ejecutar la evidencia y se reevalúan.
13. **La decisión humana solo desempata.** Sin desacuerdo entre revisores, una resolución guardada no se aplica.
14. **Un gate solo se resuelve si fue emitido, sigue pendiente, es del turno y ronda actuales y la tarea está en pausa** (`cumplimiento.resolver_gate_humano`).
15. **Rechazar un desempate** produce `RECHAZADO` y estado `rechazada`, con la decisión escrita en el dictamen y en `revision.md`. Rechazar un gate de acción de alto impacto sigue dejando `bloqueada`: detiene una acción, no juzga una entrega.
16. **Vencimiento de gates** en el catálogo (`gobierno_hitl.gate_timeout_horas`, 168 h): el gate vencido se registra como `expirado` y la tarea pasa a `incierta`. Nunca se aprueba ni se rechaza sola.
17. En proyectos mixtos Python + Node, las pruebas Node del productor en rojo vetan la aprobación.

### Almacén

18. **Migraciones SQLite** en una transacción `BEGIN IMMEDIATE` con reintento; una migración cuya tabla no existe se difiere en vez de registrarse.
19. **Componentes** identificados por ruta relativa completa; eliminación explícita con `estado: "eliminado"`.
20. **Spool de eventos:** el append toma el candado entre procesos y el drenado es idempotente.

## Costes aceptados

- **Una ejecución adicional de sandbox** por versión de suite independiente que pase (la mutación). Los proyectos web quedan excluidos porque su suite habla por HTTP con un servidor que el producto mutado no arranca.
- **Reanudar tras aprobar un desempate vuelve a ejecutar pruebas**, para que los vetos usen evidencia reciente.
- **409 más frecuentes** justo después de cancelar: hasta que el worker sale de la llamada en curso no se admite otro trabajo.

## Límites declarados

- El análisis de aserciones es estático: una suite puede superarlo y no comprobar nada; por eso existe la mutación. La mutación a su vez solo detecta suites que pasan con un producto vacío, no las que comprueban poco.
- La mutación no cubre la suite Node ni los proyectos web.
- El candado de admisión es de proceso. Entre procesos distintos (servidor y MCP en modo directo) la garantía es la inserción atómica del job, no la secuencia completa "cambiar estado y encolar".
- El veto de estructura HTML que pasa con un único `<h1>` (parte de `N5`) no se tocó.
- La identidad de un evento en el spool es tarea, tipo, marca de tiempo y contenido; un identificador propio exigiría cambio de esquema en Cloud SQL. El drenado idempotente está probado contra un PostgreSQL simulado.
- Un worker que perdió el lease puede terminar la llamada a modelo que ya tenía en vuelo; lo que no puede es iniciar otra ni publicar.
