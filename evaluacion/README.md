# Batería Progresiva Multi-Turno de Capacidad de OR27 (`v7.1.0`)

La batería evalúa entregas reales multi-turno y continuidad conversacional dentro de una misma tarea sobre **OR27**. Contiene **15 conversaciones base y 60 turnos** (`5` niveles por categoría: **análisis** `A1–A5`, **cambios** `C1–C5` y **creación** `N1–N5`), y soporta ejecución multi-repetición (`--repeticiones k --concurrencia N`) para medir **`pass@1`**, **`pass@k`** y **`pass^k`** sin selección manual de intentos.

El banco no consume inferencia al validarse offline (`evaluacion.comprobar` y `evaluacion.eval_gate`). Las ejecuciones vivas contra modelos requieren `--confirmar-inferencia`.

## Qué mide la batería en `OR27 v7.1`

- Persistencia transaccional de mensajes, turnos, generaciones y snapshots (SQLite WAL fuera de OneDrive / GCS Sync o Cloud SQL PostgreSQL 16 + `pgvector`), incluida recuperación tras cancelar o reiniciar.
- Análisis y modificación de proyectos estructurados sin alterar la carpeta semilla original (`evaluacion/proyectos/`), permitiendo incorporar suites de regresión `test_*.py` / `pruebas_*.py` durante rondas de corrección en `cambios` y preservando `componentes` acumulados en deltas multi-turno de `analisis`.
- Continuidad del contexto mediante memoria híbrida `FTS5` + embeddings + `Cohere Rerank` opcional.
- **Corrección funcional comprobada por oráculos externos aislados en Google Cloud Run (`OraculosGCP` · [evaluacion/gcp_oraculos.py](gcp_oraculos.py) → `or27-polyglot-runner`, `UID 65534`, `0 IAM`, `unshare(CLONE_NEWNET)`, plazo `300 s`)**, completamente separada del veredicto interno de `motor.dictaminar()`. *(El adaptador histórico `azure_oraculos.py` del piloto v4 se conserva únicamente para pruebas de regresión offline en `evaluacion.verificar_azure`).*
- Oráculos `A1–A5` con rúbrica de defectos sembrados (`oraculos/comun.py`: `defecto`, `exigir_defectos`): un hallazgo acredita un defecto si lo localiza, describe su naturaleza y lo presenta en la dirección correcta, con sinónimos en español e inglés. **Su tasa de error está medida** contra `corpus_oraculos.py` (`python -m evaluacion.medir_oraculos`): 0 falsos rechazos en 109 informes válidos y 10 falsos aprobados en 130 inválidos, todos de una clase declarada (vocabulario correcto sin frase). El corpus lo escribió quien escribió la rúbrica: es un piso optimista.

## Niveles (`15 casos × 4 turnos`)

| Nivel | Proyecto existente | Análisis (`A`) | Cambios (`C`) | Creación (`N`) |
|---:|---|---|---|---|
| **1** | Precios, un módulo | `A1` · Contrato y redondeo `ROUND_HALF_UP` | `C1` · Corrección conservando API | `N1` · Biblioteca pequeña |
| **2** | Biblioteca, tres componentes | `A2` · Estado e invariantes | `C2` · Préstamos y cola FIFO | `N2` · Agenda con JSON |
| **3** | Pedidos, repositorio y servicio | `A3` · Atomicidad e idempotencia | `C3` · Stock y cancelación | `N3` · Gestor SQLite |
| **4** | Reservas, tiempo y persistencia | `A4` · Zonas UTC, límites y migración | `C4` · Cambios cruzados | `N4` · Servicio y API WSGI |
| **5** | Facturación, seguridad y SQL | `A5` · Amenazas, transacciones y N+1 | `C5` · Endurecimiento integral | `N5` · Sistema transaccional concurrente |

Los enunciados exactos viven en [casos.json](casos.json), los proyectos semilla en `proyectos/` y los oráculos ciegos en `oraculos/` (jamás enviados a los modelos bajo Zero-Grader-Leakage).

## Validación Offline Sin Inferencia (`$0.00` en CI)

Desde la raíz de OR27:

```powershell
python -X utf8 -B -m evaluacion.eval_gate
python -X utf8 -B -m evaluacion.confiabilidad_mast
python -X utf8 -B -m evaluacion.comprobar
python -X utf8 -B -m evaluacion.ejecutar --lista
```

- **`evaluacion.eval_gate`:** compuerta offline de contratos, precios FOCUS, alineación anti-memética y **semillas negativas + positivas E2E sobre `motor.dictaminar()`** con respuestas grabadas e intervalo exacto Clopper-Pearson `95 %` (*no sustituye la batería viva con modelos*).
- **`evaluacion.confiabilidad_mast`:** simulación determinista de fallas del arnés (failover `429`, JSON truncado, spool SQL, reconexión SSE) más lectura separada de corridas históricas reales en disco.
- **`evaluacion.comprobar`:** valida matriz, fixtures, rechazo de los 60 estados iniciales, la medición de `A1–A5` contra el corpus, las métricas de corrida (costo sin doble conteo, denominador completo, causas, kappa), continuidad HTTP N1 de 4 turnos y reanudación sin duplicar mensajes.
- **`evaluacion.metricas <corrida>`:** recalcula una corrida guardada sin inferencia, con los oráculos del día y los actuales. **`evaluacion.medir_oraculos`:** falsos aprobados y falsos rechazos de los oráculos, con intervalo.

## Ejecución Viva en Google Cloud Run (*Opt-In*)

1. Levantar el plano de control conectado a Google Cloud:

```powershell
.\iniciar_or27_cloud.ps1
```

2. Ejecutar la batería progresiva completa `15 × 4 × 3` (o un subconjunto por `--nivel`, `--categoria` o `--casos`):

```powershell
# Batería completa sin selección de intentos (45 conversaciones = 180 turnos)
python -X utf8 -B -m evaluacion.ejecutar --repeticiones 3 --concurrencia 4 --confirmar-inferencia

# Subconjunto acotado (ej. Nivel 1 o categoría Cambios)
python -X utf8 -B -m evaluacion.ejecutar --categoria cambios --repeticiones 1 --concurrencia 2 --confirmar-inferencia
```

3. Consolidación de resultados y distinción metodológica (`evaluacion.resumir`):
- **Corrida única congelada sin selección (`evaluacion/resultados/<corrida>/resumen.md`):** métrica científica primaria para reportar `pass@1`, `pass@k`, `pass^k` y matriz de confusión Juez vs. Oráculo sobre una misma versión del código.
- **Consolidado histórico multi-corrida (`python -X utf8 -B -m evaluacion.resumir --resultados evaluacion/resultados`):** etiqueta explícitamente `tipo_agregacion = "consolidado_historico_multicorrida_con_seleccion_reciente"` cuando combina el intento más reciente de distintas corridas históricas.
