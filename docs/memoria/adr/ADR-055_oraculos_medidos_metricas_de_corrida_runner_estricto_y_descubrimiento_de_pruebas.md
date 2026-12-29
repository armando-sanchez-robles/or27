# `ADR-055` · Oráculos medidos, métricas de corrida honestas, runner estricto y descubrimiento de pruebas en G1

> Parte de la memoria viva de OR27. Índice: [MEMORIA_DISENO_OR27.md](../../../MEMORIA_DISENO_OR27.md) · [Índice de ADRs](README.md).

**Fecha:** 29 de diciembre de 2026 · **Estado:** aceptada y aplicada (Iteración 16, Bloque 6) · **Origen:** hallazgos `P1` a `P7` y `V1` a `V10` de [MEJORAS_REVISION_PROFUNDA_2026-12-28.md](../../../MEJORAS_REVISION_PROFUNDA_2026-12-28.md) e `I16-6.1` a `I16-6.5` de [PLAN_ITERACION_16.md](../../../PLAN_ITERACION_16.md).

## Contexto

La batería viva del 27-dic publicó cifras que no se sostenían: el costo estaba duplicado, la "precisión del juez" igualaba la tasa base, los oráculos de análisis aprobaban relleno y rechazaban respuestas válidas con otra redacción, y la mayor causa de falsos rechazos (`Ran 0 tests` en `cambios`) no figuraba. El runner de pruebas daba verde con fallos impresos y con casi todo omitido.

## Decisión

### Oráculos `A1–A5`

1. **Rúbrica de defectos sembrados** (`evaluacion/oraculos/comun.py`: `defecto`, `evaluar_hallazgo`, `exigir_defectos`). Un hallazgo acredita un defecto si señala el archivo, lo localiza (símbolo o línea), describe su naturaleza y lo presenta como defecto en la dirección correcta. Se compara por palabra completa, con sinónimos en español e inglés y claves alternativas.
2. **Polaridad:** un hallazgo que afirma que el código está bien, declara impacto nulo o propone la corrección contraria no acredita nada. Una afirmación negada ("no valida correctamente") sí describe un defecto.
3. **Se quitan los requisitos que el enunciado no pide:** un hallazgo por defecto, un mínimo de hallazgos, una clave llamada `conclusion` y la lista negra de frases sobre el resumen.
4. **La tasa de error del oráculo se mide y se publica** (`evaluacion/corpus_oraculos.py`, `python -m evaluacion.medir_oraculos`), con intervalo de Wilson. La Suite #61 falla si aparece un error fuera de la clase declarada como límite.

### Métricas de corrida

5. **`python -m evaluacion.metricas <corrida>`** recalcula una corrida guardada sin inferencia y publica siempre dos veredictos por turno: el del día y el de los oráculos actuales.
6. **Costo por turno sin doble conteo** (cada evento cuenta en el turno de su etapa) y declarado como piso, con el porcentaje de llamadas sin precio.
7. **Denominador completo:** turnos previstos, no turnos evaluados.
8. **Cada turno lleva causa:** `superado`, `fallo_modelo`, `fallo_oraculo`, `fallo_infra`, `aborto`.
9. **El juez interno se mide con sensibilidad, especificidad y kappa.** La precisión sola no dice nada cuando casi todo es correcto.
10. **Intervalos por clúster de caso**, porque las repeticiones comparten el historial del selector.
11. Cada corrida nueva guarda el hash de los oráculos y de los casos, el orden y la semilla (`--orden-aleatorio`, `--semilla`).

### Runner y pruebas

12. El runner marca FALLO si la salida trae un resumen `FAILED` aunque el código sea 0, si una suite ejecuta menos pruebas que su mínimo o si hay omitidos no declarados. El entorno de las suites pasa por lista blanca.
13. La cola tiene reloj y política de reintento sustituibles (`cola.RELOJ`, `cola.RETARDO_REINTENTO`); las pruebas ya no esperan el backoff real.
14. `evaluacion.comprobar` entra en el runner y en el CI (Suite #61). El control de semillas del Eval Gate se llama `vetos_deterministas` e imprime su intervalo (0 de 13: tasa real hasta 24.7 %). Los pasos del CI dejan de llamarse "LLMOps" y "pass^k".

### Descubrimiento de pruebas en G1

15. G1 clasifica cada archivo de pruebas por análisis estático (`unittest`, `pytest`, script de aserciones) y, cuando hace falta, genera un adaptador `unittest` que se ejecuta dentro del sandbox. Nada del proyecto se ejecuta en el proceso del servidor.
16. **"0 pruebas" con archivos de prueba presentes es un error de descubrimiento con diagnóstico**, no evidencia no concluyente silenciosa. El veredicto sigue siendo `INCIERTO`, con la causa en la evidencia.

## Resultado medido

- Oráculos, sobre 239 evaluaciones del corpus: de 47 falsos aprobados y 55 falsos rechazos (día de la corrida) a 10 y 0. Las nueve entradas de la revalidación se clasifican bien.
- Corrida `20261227-095007-efd1c6`: 24/45 conversaciones completas con los oráculos del día y 31/45 con los actuales; 16 rechazos eran del oráculo. Juez interno: especificidad 0.25, kappa −0.01. Costo `$48.31`, piso. Detalle en [sesiones/evaluacion_y_baterias.md](../sesiones/evaluacion_y_baterias.md).

## Límites declarados

- **El corpus lo escribió quien escribió la rúbrica, y la rúbrica se ajustó mirando los 59 informes reales de la corrida.** Las tasas son un piso optimista.
- Una rúbrica por vocabulario aprueba las palabras correctas sin frase (los 10 falsos aprobados). Cerrarlo exige un juez con modelo o salida estructurada.
- La lista de defectos sembrados por caso no cambió: un informe con otros defectos reales pero sin los sembrados sigue rechazándose.
- `C1` y `N1` se recalcularon ejecutando en local código entregado por modelos; la opción (`--ejecutar-entregas`) está apagada por defecto.
- El descubrimiento de G1 se probó con un doble del sandbox: **falta una pasada viva en Cloud Run** (Bloque 7).
- **Ninguna cifra de esta corrida valida los arreglos de `v7.1.0` ni de la Iteración 16:** es anterior a todos.

## Lo que no se hizo

- Semillas con dictámenes grabados de corridas reales, 30 negativas y 30 positivas: necesita una corrida viva posterior a los arreglos. Backlog 53.
- Trocear las macro-pruebas y mover los `grep` de fuente a `herramientas/lint_coherencia.py` (`P3`). Backlog 54.
- Repeticiones independientes (historial del selector congelado): es un cambio en `app/selector.py`. Backlog 55.
- Etiquetado independiente del corpus y juez con modelo para los oráculos. Backlog 52.

## Verificación

Suite #61 `evaluacion.comprobar` (18 pruebas), Suite #60 `verificar_iteracion_16_runner` (21 pruebas con procesos reales; 14 fallan con el runner anterior), `DescubrimientoDePruebasG1` en la Suite #57 (16 pruebas; todas fallan con el código anterior), `PruebasTiempoCola` en `app.verificar`.
