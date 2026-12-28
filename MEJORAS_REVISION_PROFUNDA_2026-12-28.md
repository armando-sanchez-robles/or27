# Revalidación profunda de OR27 v7.1.0 tras la Iteración 15 · 28-dic-2026

Solo diagnóstico: no se modificó código. Sucede a [MEJORAS_REVISION_PROFUNDA_2026-12-27.md](MEJORAS_REVISION_PROFUNDA_2026-12-27.md).

## Método

- Compuertas locales ejecutadas sobre `0bd86f0` (`main` alineado con `origin/main`).
- Seis revisores independientes de solo lectura (seguridad, núcleo y flujos, FinOps, calidad de suites, batería viva, operación y documentación), con instrucción de **romper** cada arreglo, no de comprobar que existe. Todo lo ejecutado usó directorios temporales; nunca la base real ni puertos.
- Verificación propia de los hallazgos críticos S1, S4 y V1 (lectura de código y recálculo del costo).
- Marcas: **[E]** confirmado ejecutando · **[L]** confirmado leyendo · **[S]** sospecha.

## Estado de las compuertas

| Compuerta | Resultado |
|---|---|
| `app.ejecutar_pruebas --workers 4` | 56/56 suites, 532 tests, 0 omitidos, 522 s |
| `evaluacion.eval_gate` | 6/6 |
| `evaluacion.confiabilidad_mast` | OK |
| `inventario/comprobar.py` | OK |
| `node --check` ×3 y `node --test app/test_ui_helpers.mjs` | OK |
| CI remoto de `main` (run 52317571776) | Verde en Ubuntu, Windows y Postgres 16 |

Todo está en verde. El resto del documento trata de qué garantiza ese verde y qué no.

## Lo que mejoró de verdad

- Forja con SHA-256 v1 rechazada; truncamiento detectado mientras el ancla siga intacta; el verificador lee la base real. [E]
- `OR27_REQUIRE_AUTH=1` ya no acepta el CSRF como credencial; `?token=` en SSE da 403. [E]
- `unshare(CLONE_NEWNET)` se invoca en el runner; `curl` retirado; `--trust-workspace` retirado de G2+. [L]
- Reintentos durables alcanzables y acotados (3 intentos, 2 s + 4 s). [E]
- `corregir()` admite tests nuevos sin permitir rutas absolutas, `../` ni tocar la suite independiente. [E]
- Aritmética FinOps de Codex, caché y E2B coincide con el cálculo manual; reserva de cuota atómica con 20 hilos y con 4 procesos. [E]
- Modo `simulacion_paralela` por defecto en todas las rutas probadas. [E]
- Aislamiento por tenant en tareas, eventos, SSE, artefactos, FinOps y memoria episódica. [E]
- Runner de pruebas falla ante 0 tests, import roto, 100 % omitidos y cuelgue; CI sin `continue-on-error`. [E]
- La batería viva fue una corrida única sin selección manual, y sus conteos se reproducen desde los archivos crudos. [E]
- README ya publica métricas reales en lugar de "0 % FPR".

## S · Seguridad

| # | Gravedad | Hallazgo |
|---|---|---|
| S1 | Crítica | **El arranque re-firma lo que encuentre.** `app/eventos.py:103-141` resella con la llave real toda tarea que tenga una fila con `entry_hash=''` u `orden_tarea=0`, quitando antes el trigger. Quien pueda escribir en el SQLite cambia un payload, pone `orden_tarea=0` y tras reiniciar obtiene `integro=True`. Se cambió `RECHAZADO` por `APROBADO`. [E] |
| S2 | Crítica | **El ancla no protege.** `audit-anchors.json` es JSON plano del mismo usuario; ancla ausente equivale a íntegro (`app/cumplimiento.py:353-355`); una copia antigua del ancla se acepta como verificada porque el MAC no lleva contador. Borrar las últimas filas + el ancla da `integro=True`. [E] |
| S3 | Crítica | **La base real no está migrada ni sellada.** `%LOCALAPPDATA%\OR27\datos\orquestador.sqlite` no tiene `orden_tarea`, triggers ni `schema_migrations`; no existen `audit-hmac.dpapi` ni `audit-anchors.json`. Al primer arranque, las filas legadas (incluso adulteradas) se re-firman a ciegas. [E sobre copia] |
| S4 | Crítica | **Admin anónimo en modo por defecto.** `GET /api/sesion` (`app/api/salud_finops.py:66-70`) entrega el CSRF sin credencial y `app/server.py:186-197` lo acepta como sesión administrativa: emitir Virtual Keys, pasar FinOps a `aplicacion_activa`, aprobar gates. Una VK de tenant hace lo mismo y emite claves para otro tenant. [E] |
| S5 | Alta | `#empresas` sin aislamiento: con VK de tenant-a se leyó la empresa de tenant-b y se subió un libro a su departamento (`app/api/empresas.py:56-232`). [E] |
| S6 | Alta | La primera llamada a `/api/mcp` ejecuta `db.iniciar()` (`app/mcp_servidor.py:173-185`) y pasó una tarea ajena de `pendiente` a `interrumpida`, aun respondiendo 403. [E] |
| S7 | Alta | Runner falla abierto: `unshare` con `exigir=False` (`runner/polyglot/supervisor.py:106-111,445`); quedan `httpx`, `pip`, `uv`, `node`, `npm`; el egress VPC depende de `OR27_RUNNER_VPC_NETWORK`, que nadie define. [E con simulación] Que Cloud Run rechace `unshare` es [S]. |
| S8 | Alta | SAST bloqueante evadible con `import os as o; o.system`, `subprocess.run([...])`, `ctypes`, `require('child_process')`; omite `test_*.py`, `.sh`, `Dockerfile`. 46 de 53 sondas evaden. [E] |
| S9 | Media | DPAPI cae a llave en claro si lanza excepción (`cumplimiento.py:113-114`); en Linux y CI es el camino normal. [E] |
| S10 | Media | Filtro G2+ deja pasar `QWEN.md`, `AGENTS.override.md`, `CLAUDE.local.md`, `package.json`, `conftest.py`, `sitecustomize.py` y variantes de nombre de Windows (`CLAUDE.md.`, `::$DATA`). [E filtro] Que cada CLI los honre es [S]. |
| S11 | Media | DLP L1: 27 de 33 sondas evaden (token partido, U+200B, base64, `"password": "…"`, PEM cifrado). Claves de diccionario y `bytes` no se sanean. [E] |
| S12 | Media | `rotar_token_csrf_sesion` no tiene llamadores de producción. `/api/evaluacion/gepa` y conectores compartidos (Upstash, Neon, code-agent) no exigen rol admin. [E/L] |

## N · Núcleo y flujos

| # | Gravedad | Hallazgo |
|---|---|---|
| N1 | Alta | **Doble ejecución por `/mensajes`.** La guarda de lease se puso solo en `reanudar`. Tras `cancelar`, `POST /mensajes` (`app/server.py:1279`) lanza un segundo worker mientras el primero sigue produciendo. [E] |
| N2 | Alta | **Resolver un gate con la tarea en vuelo la deja huérfana.** `resolver_gate` acepta cualquier `gate_id` sin comprobar que esté pendiente (`server.py:1447`); el worker choca con `ConflictoEstado` y retorna en silencio (`motor.py:1056`). Tarea en `ejecutando` indefinidamente. [E] |
| N3 | Media | Regresión: cancelar durante el último intento transitorio deja la tarea `pendiente` sin job; `reanudar` da 409 (`motor.py:1086-1095`). [E] |
| N4 | Media | Lease vencido con worker vivo: dos producciones y dos llamadas al modelo. El fencing detecta pero no previene (`motor.py:1085-1102` no lo consulta). Disparador plausible: suspender el portátil. [E forzando el lease] |
| N5 | Media | **El veto "≥3 aserciones" no se aplica.** `generar()` llama a `validar_suite` con mínimo 1 y sin comprobar imports. Pasan `assert x == x`, aserciones en `if False`, todo `@skip`, `assert.ok(true)`. `requerido_node_adicional` no se usa. El veto DOM pasa con un `<h1>`. [E] |
| N6 | Media | HITL: rechazar deja `bloqueada` con INCIERTO, no RECHAZADO; aprobar reescribe el dictamen pero `revisiones/revision.md` sigue en INCIERTO; no hay timeout de gate. [E] |
| N7 | Media | Aprobar un gate podría saltarse los vetos deterministas, que solo actúan sobre APROBADO y no se reevalúan al reanudar (`motor.py:578-625`). Un gate pre-aprobado fuerza APROBADO aunque ambos revisores rechacen (`motor.py:566`). [S] |
| N8 | Baja | Migraciones: una migración cuya tabla no existe se registra como aplicada; 17 de 48 arranques concurrentes fallaron con `database is locked` (usa `SAVEPOINT`, no `BEGIN IMMEDIATE`); son 0001..0008, no 0007. [E] |
| N9 | Baja | `componentes`: no se puede eliminar uno obsoleto; `pkg/util.py` y `otro/util.py` colisionan por nombre base. [E] |
| N10 | Baja | Spool: el append no toma el lock entre procesos; commit antes de `unlink` puede duplicar eventos. [S] |

## F · FinOps

| # | Gravedad | Hallazgo |
|---|---|---|
| F1 | Alta | **Tope duro activo en modo por defecto.** `_aplicar_gobierno_vk_conector` (`app/api/conectores.py:42-61`) devuelve 429 en 33 endpoints cuando el tenant supera `max_daily_usd` medido en `api_equivalente_usd`, que incluye uso Ultra de desembolso $0, sin consultar el modo. Roza el invariante "no limitar Ultra": no frena `/api/tareas`, pero sí Lyria, recall de memoria y Prompt Guard. [L] |
| F2 | Alta | Las bolsas de dinero (Anthropic, OpenAI, Modal, Deepgram, Lyria, Axion) siguen con leer-luego-gastar (`finops.py:1947`); la reserva atómica cubre sobre todo capas gratuitas. [L] |
| F3 | Media | "0 literales fuera del catálogo" es parcial: `server.py:846-847` (`"240"`, `"5000000"`), `gobierno_claves.py:249-251`, `Field(le=...)`, `ttl_reserva_s=180`, y todo `*empresas*` excluido de la prueba. [E] |
| F4 | Media | TTL de reserva (180 s) menor que la operación E2B (630 s): sobre-reserva confirmada con TTL corto. [E] |
| F5 | Media | `ahorro_neto_real_usd` resta la suscripción mensual completa sin prorrateo y completa a cada tenant; un CLI no catalogado genera "ahorro". [E] |
| F6 | Media | `OR27_TEST_HERMETIC=1` cambia producción: Vibe pasa a suscripción plana (`finops.py:1931`), cambia el directorio de datos y apaga la sincronización GCS. Sin guarda. [E] |
| F7 | Media | Ningún modelo del catálogo (0 de 57) tiene fecha y fuente propias; heredan por familia. El validador acepta `modo_predeterminado="aplicacion_activa"`. [L] |

## P · Calidad de las pruebas

| # | Gravedad | Hallazgo |
|---|---|---|
| P1 | Alta | **Los oráculos A1–A5 "anti-placebo" siguen aprobando basura.** Pasan: relleno "lorem ipsum… round_half_up", el diagnóstico invertido, la copia literal del enunciado. Rechazan: respuesta válida con sinónimos, en inglés o con otras claves. El emparejamiento es por subcadenas (`"par"`, `"="`, `".."`). [E] |
| P2 | Alta | Las semillas E2E usan un revisor simulado que siempre devuelve `APROBADO` y resultados de prueba inyectados. Miden vetos deterministas, no juicio. Solo 2 semillas positivas. El gate sigue imprimiendo `FPR=0.0` sin intervalo (el límite superior real con 0/10 es 31 %). [E] |
| P3 | Media | Suite #56: de 13 pruebas, 9 atacan; el aislamiento de red se prueba con grep del Dockerfile; la prueba del gate de consenso no comprueba el veredicto; una es tautológica (versión y documentos). La propia suite usa S4 para autenticarse y nunca ejerce DPAPI ni el ancla de producción. [E] |
| P4 | Media | Runner: `unittest.main(exit=False)` con fallo sale verde; 9 de 10 omitidos sale verde; sin mínimo por suite; la purga de credenciales es lista negra. [E] |
| P5 | Media | `0bd86f0` amplía el plazo a 25 s porque el backoff de `cola.py:410` no es inyectable; `test_reanudar_sin_repetir` sigue siendo sensible al tiempo (falló en Windows en 328c6a1). `fastapi<0.130` fijado para esquivar una incompatibilidad. [L] |
| P6 | Media | Sin prueba de comportamiento: gate HITL y su efecto en el veredicto, cancelar/reanudar con dos workers reales, migración de base legada con filas, backoff con reloj inyectado. `evaluacion/comprobar.py` no está en CI. |
| P7 | Baja | Eval Gate y MAST siguen siendo deterministas sin modelos; los nombres de paso del CI ("LLMOps", "pass^k") sobreprometen. |

## V · Batería viva `20261227-095007-efd1c6`

Los conteos publicados (24/45, 10/15, 5/15, matriz 88/9/19/32) se reproducen. Lo que falla es la interpretación.

| # | Gravedad | Hallazgo |
|---|---|---|
| V1 | Alta | **Costo duplicado.** Los $100.80 suman los eventos acumulados de la tarea en cada turno (`evaluacion/ejecutar.py:181-186`). Sin doble conteo: **$48.31**, y es un piso: 45 % de las llamadas a modelo (todo Codex, agy, Vibe, Qwen, Kimi) no tiene precio. [E, recalculado por dos vías] |
| V2 | Alta | **Los arreglos no están validados en vivo.** La batería corrió sobre v7.0.0; los arreglos de `da94806` son posteriores y no hay ninguna corrida después. Además `da94806` y `af05427` cambiaron los oráculos: una corrida nueva no será comparable sin recalcular esta. |
| V3 | Alta | **10 turnos fallaron por un requisito oculto del oráculo.** `C1.py` pasaba `Decimal("2.675")` sin que el enunciado lo pidiera; se corrigió después sin recalcular. Con el oráculo actual, C1 pasa de 0/3 a 3/3 y N1 de 2/3 a 3/3. [E] |
| V4 | Alta | **El juez interno casi no discrimina.** Especificidad 9/28 = 32 %; kappa de Cohen 0.05. Aprobar todo daría la misma "precisión 82 %" porque la tasa base es 81 %. Matiz: de los 19 falsos aprobados, 14 son atribuibles al oráculo o a un requisito no especificado; solo 1 es inequívoco del sistema. Con esta verdad de referencia el juez no se puede evaluar. [E] |
| V5 | Media | Causa raíz 2 mal descrita: `persistencia.py` no se perdió en A4 T2; el oráculo exige literalmente `astimezone` y el informe decía "conservando el instante". El arreglo de `componentes` atacó un problema que no ocurrió. [E] |
| V6 | Media | Causa de 20 de los 32 falsos rechazos: en `cambios`, G1 ejecuta `pruebas*.py` como unittest, obtiene "Ran 0 tests" y dictamina INCIERTO. No estaba entre las causas publicadas. [E] |
| V7 | Media | Las repeticiones no son independientes: el selector pondera por historial global (`app/selector.py:75`). Correlación intra-caso 0.58 → n efectivo ≈ 21; IC 95 % de pass@1 ≈ [0.32, 0.75]. [E] |
| V8 | Media | "29 perfiles en 10 familias": participaron 18 perfiles LLM; Grok, Claude y Codex hacen el 82 % de las llamadas. Errores de la cola: Gemini 34–41 %, DeepSeek 33 %, GLM 28 %. |
| V9 | Media | "El doble que v4" no es válido: v4 es la última aparición por caso entre 38 corridas, con k=1 y otros oráculos. |
| V10 | Baja | "Turnos superados 81 %" excluye abortados; sobre 180 es 66.7 %. Latencia: mediana 413 s por turno, p95 1703 s. |

**Se puede afirmar:** corrida única sin selección; N2, N3 y N4 pasan 12/12 con oráculos conductuales razonables; `cambios` tiene un bloqueo sistémico reproducible; pass@1 está entre 0.3 y 0.75.

**No se puede afirmar:** pass^3 de A1 y A2 como evidencia de calidad; "análisis mejor que cambios"; precisión del juez como mérito; $100.80; 29 perfiles; mejora frente a v4; que los tres arreglos funcionan.

## O · Operación

| # | Gravedad | Hallazgo |
|---|---|---|
| O1 | Alta | **Dos bases vivas.** `<repo>/datos/` y `%LOCALAPPDATA%\OR27\datos\` tienen copias; la migración omite si el destino existe; la ruta depende del entorno del proceso (`sqlite_gcs_sync.py:181-205`) y un fallo se traga con `except: pass` (`:201`). [E] |
| O2 | Alta | La restauración desde GCS sobrescribe la base local sin comparar generación ni fecha (`:323-327`); el CAS `if_generation_match` solo se usa en el test (`:358`). [L] |
| O3 | Alta | El respaldo solo sube al apagar limpiamente y los errores se tragan (`server.py:413-416,445-448`): un cierre abrupto pierde la sesión sin aviso. [L] |
| O4 | Media | La llave DPAPI y el ancla no se respaldan ni son portables: una base restaurada en otro equipo tiene cadena inverificable. Prompts y `event_log` suben a GCS sin cifrado propio. |
| O5 | Media | `detener_or27_cloud.ps1` ejecuta `sql-stop` al final: un fallo previo deja Cloud SQL facturando. `"$0/h"` se imprime como "/h". |
| O6 | Media | `requirements.lock` sin hashes, escrito a mano, no lo instala nadie, y contradice a `requirements.txt` (`trimesh==5.2.0` frente a `<5`). Acciones fijadas por tag, no por SHA. |
| O7 | Baja | 10 PR de Dependabot abiertos y en rojo por haber corrido sobre un `main` roto; necesitan rebase. |

## D · Coherencia documental

- Cinco hashes citados (`3ea9d2a`, `390195b`, `b5473d3`, `3e36c75`, `8ec3737`) no están en ninguna rama. Los reales: `150dfb3`, `da94806`, `00bb88c`, `af05427`, `2d4cd07`.
- "Zero-Trust" (README, `pyproject.toml`, `mcp_servidor.py`, `index.html`), "infalsificable" (`README.md:13`) y "Multi-Tenant Transversal" (`README.md:16`) no se sostienen frente a S1–S5.
- "v7.0" persiste en `guia_datos.js` e `index.html:190,629`. Los procesos MCP en ejecución son anteriores al cambio.
- 10 enlaces rotos de 163; 6 más apuntan a `evaluacion/resultados/`, que no se versiona: la evidencia empírica citada en el README no es pública. El repositorio es público.
- `MEMORIA_DISENO_OR27.md` (375 KB) + `RECORDATORIO_SESION.md` (157 KB) ≈ 130 000 tokens de lectura obligatoria.
- `#empresas` quedó fuera de la Iteración 15: siguen `modo_degradado` con literales que no casan (`empresas_gemelas.py:2926,2929`) y la llamada a `buscar_papers_openalex`, que no existe (`empresas_prospectiva.py:1041`). [L]

## Patrón común

Tres veces el mismo defecto de forma: el arreglo se aplicó en **un** punto de entrada y quedó otro abierto (`reanudar` sí, `/mensajes` no; `REQUIRE_AUTH=1` sí, modo por defecto no; forja v1 rechazada, resellado al arrancar no). Y las pruebas se escribieron contra el punto arreglado. Antes de cerrar un hallazgo conviene enumerar todas las rutas que alcanzan el mismo estado.

## Orden sugerido

1. **Auditoría (S1–S3):** eliminar el resellado automático; migración de legado como comando explícito, único y registrado; ancla con contador monótono y ausencia = fallo; sellar la base real.
2. **Auth por defecto (S4, S12):** `/api/sesion` no entrega CSRF sin credencial o sin comprobación de origen local estricta; una VK nunca obtiene sesión admin.
3. **Flujos (N1–N4):** una única función de admisión con la guarda de lease para `reanudar`, `/mensajes` y `resolver_gate`; el worker consulta el fencing antes de cada efecto externo.
4. **Veto (N5, N7):** `generar()` con mínimo 3 e imports obligatorios; vetos deterministas reevaluados tras aprobación humana.
5. **FinOps (F1, F6):** el gobierno de conectores mide `desembolso_neto_usd` o respeta el modo; quitar la rama `OR27_TEST_HERMETIC` de `finops.py`.
6. **Evaluación (P1, V1–V4):** rehacer oráculos A1–A5 con corpus etiquetado; corregir el costo; congelar oráculos por hash; recalcular la corrida guardada con los oráculos actuales y publicar ambas cifras; **solo entonces** repetir la batería.
7. **Operación (O1–O3):** una sola base con marcador de migración; pull/push con generación; push periódico visible en `/api/salud`.
8. **Documentación:** hashes, enlaces, versión y rebajar los tres términos no demostrables.
9. Decisión pendiente desde el 27-dic: alcance de `#empresas` (S5 la hace más urgente).

Scripts de reproducción: `%LOCALAPPDATA%\OR27\adversarios_i16\{sec,nucleo,finops,pruebas,bateria}` (copia fuera del repositorio) (subcarpetas `sec`, `nucleo`, `finops`, `pruebas`, `bateria`). Es un directorio temporal de sesión.
