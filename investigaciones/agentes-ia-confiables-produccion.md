# Evidencia para diseñar un orquestador de agentes LLM confiable en producción

**Versión:** 17/12/2026 · **Corpus:** 29 artículos (2023–2026), los 29 leídos en texto completo · **Fuentes de búsqueda:** OpenAlex, Google Scholar (vía SerpApi), arXiv; lectura de texto completo en arxiv.org/html, PDFs, MDPI y Zenodo.

## 0. Cómo usar este documento (instrucciones para el modelo que lo consuma)

1. **Estructura:** §1 corpus · §2 principios de diseño con evidencia · §3 tensiones entre fuentes y cómo resolverlas · §4 arquitectura de referencia derivada · §5 plan de evaluación · §6 huecos abiertos · Anexo A–E fichas por artículo (método, cifras exactas, taxonomías completas, limitaciones, implicaciones).
2. **IDs:** cada afirmación cita artículos como `[A1]`, `[B3]`, etc. La ficha completa está en el anexo con ese ID. Toda cifra viene del artículo citado; si necesitas el contexto exacto (modelo, condición, N), consulta la ficha.
3. **Niveles normativos:** **DEBE** = respaldado por ≥2 fuentes independientes o por una fuente de fuerza alta, sin contraevidencia relevante. **DEBERÍA** = respaldo de 1 fuente media o varias bajas, o con matices. **PUEDE** = opción razonable con evidencia débil o experimental.
4. **Fuerza de la evidencia:** casi todo el corpus son preprints sin revisión por pares verificada; varios son de autor único y con N pequeños. No trates las cifras como constantes universales: son órdenes de magnitud y direcciones de efecto en un setup concreto. Las cifras de modelos (GPT-4o, GPT-5, etc.) envejecen rápido; los mecanismos envejecen más lento.
5. **No extrapolar sin decirlo:** la mayoría evalúa un agente único o sistemas multiagente pequeños; casi nada mide un orquestador en producción real (§6).

## 1. Corpus

| ID | Artículo | Año | Tipo | Fuerza |
|---|---|---|---|---|
| A1 | τ-bench (origen de pass^k) — arXiv 2406.12045 | 2024 | Benchmark | Media-alta |
| A2 | ReliabilityBench — arXiv 2601.06112 | 2026 | Benchmark pequeño, autor único | Baja |
| A3 | AI Agents That Matter (Princeton) — arXiv 2407.01502 | 2024 | Experimento + análisis crítico | Media-alta |
| A4 | LLM-as-a-Judge Is Not an Oracle — arXiv 2609.02246 | 2026 | Experiencia en producción, autor único | Baja-media |
| A5 | Evaluating Memory in LLM Agents (UCSD) — arXiv 2507.05257 | 2025 | Benchmark | Media |
| B1 | Why Do Multi-Agent LLM Systems Fail? (MAST, Berkeley) — arXiv 2503.13657 | 2025 | Taxonomía empírica + intervenciones | Alta (taxonomía) / media (intervenciones) |
| B2 | MAS-FIRE (fault injection) — arXiv 2602.19843 | 2026 | Experimento controlado | Media |
| B3 | DuoTrace: Cascade Failure Attribution — arXiv 2608.29646 | 2026 | Método + benchmark | Media |
| B4 | Understanding Communication Failures in MAS (Virginia Tech) — arXiv 2610.32060 | 2026 | Taxonomía empírica | Media-alta |
| B5 | Detecting Silent Failures in Multi-Agentic Trajectories (IBM) — arXiv 2511.04032 | 2025 | Benchmark | Media-baja |
| C1 | When Agents Fail to Act (tool invocation) — arXiv 2601.16280 | 2026 | Benchmark determinista | Media |
| C2 | Failure Modes in LLM Systems (15 modos, Microsoft) — arXiv 2511.19933 | 2025 | Position paper / taxonomía | Baja |
| C3 | DoG: overconfidence en agentes (KAIST) — arXiv 2612.03206 | 2026 | Experimento de calibración | Media-alta |
| C4 | Decision Models as Safety Judges — arXiv 2612.19660 | 2026 | Benchmark grande (N=17,569) | Alta (comparar jueces) / media (producción) |
| C5 | SciCREST: sistema con evidencia restringida — arXiv 2611.38498 | 2026 | Sistema en producción + benchmark | Media |
| C6 | B-MEM: memoria procedural anclada en creencias — arXiv 2612.16400 | 2026 | Experimento controlado | Media |
| D1 | NeMo Guardrails (NVIDIA, EMNLP 2023) — arXiv 2310.10501 | 2023 | Toolkit | Media-baja |
| D2 | Evaluación de NeMo Guardrails como firewall — Future Internet, DOI 10.3390/fi18050252 | 2026 | Benchmark (solo su clasificador de contenido) | Media |
| D3 | Deterministic Guardrails in a Transactional LLM Agent — Zenodo, DOI 10.5281/zenodo.22743668 | 2026 | Piloto controlado, autor único | Baja |
| D4 | DreamGuard (world model de riesgo) — arXiv 2608.05695 | 2026 | Benchmark | Media |
| D5 | Cumulative and Audited Guardrail Tool Evolution — arXiv 2611.02516 | 2026 | Benchmark | Media |
| D6 | Learned Safety Games (shield en tool calls) — arXiv 2612.23339 | 2026 | Benchmark con base formal | Media |
| D7 | SoK: Guardrails vs. incidentes reales — arXiv 2612.06023 | 2026 | SoK, autor único | Media-baja |
| E1 | Agent-SafetyBench (Tsinghua) — arXiv 2412.14470 | 2024 | Benchmark | Media-alta |
| E2 | AgentDojo (ETH Zürich) — arXiv 2406.13352 | 2024 | Benchmark de prompt injection | Alta (relativo) / media (absoluto) |
| E3 | DefenseComposer — arXiv 2611.37071 | 2026 | Experimento controlado (26k trayectorias) | Media |
| E4 | Shadows Bypassing the Perimeter (incidente real HPC) — arXiv 2612.13458 | 2026 | Estudio forense de un incidente | Media (hechos) / baja (generalizar) |
| E5 | TRiSM for Agentic AI — AI Open 2026 / arXiv 2506.04133 | 2026 | Survey | Baja-media |
| E6 | AgentFixer (IBM, workshop AGENT 2026) — arXiv 2603.29848 | 2026 | Estudio de caso | Media-baja |

Correcciones de referencia detectadas al leer: el DOI correcto de D3 termina en …668; D2 evalúa solo el clasificador `Llama-3.1-nemoguard-8b-content-safety`, no el toolkit completo; el título de B3 empieza con "DuoTrace:" y el de C5 con "SciCREST:". Varias fichas señalan cifras internas inconsistentes entre texto y tablas (A2, B2, D2, D4, E2, E3, E6): están anotadas en cada ficha.

## 2. Principios de diseño respaldados por la evidencia

### P1. DEBE medir confiabilidad con repetición, perturbación y fallas inyectadas; no con éxito en una corrida
- **Evidencia:** en τ-bench, gpt-4o baja de >60 % (pass^1) a <25 % cuando debe acertar las 8 repeticiones [A1]. Reformular la tarea baja el éxito de 96.9 % a 88.1 % y las fallas de herramientas restan 7.5–10 puntos [A2]. Lo reportado vs. lo reproducido difiere hasta ~15 puntos [A3]. 91.2 % de las trayectorias *exitosas* contienen errores [B4]. Claude Code completa 100 % de las tareas pero acierta 7.03 % en el nivel relacional [C5].
- **Regla:** evaluar por **estado final verificable** (predicados deterministas), no por similitud de texto [A1][A2]; reportar pass^k, robustez a reformulaciones (ε) y tolerancia a fallas (λ) [A2]; incluir **coste** como métrica de primer nivel [A3].
- **Matiz:** la magnitud de la caída depende de k y de la dificultad: A2 ve caídas pequeñas con k=2 en tareas simples; A1 ve caídas enormes con k=8 en conversaciones con políticas (§3-T1).

### P2. DEBE verificar de forma independiente el output de cada agente antes de que otro lo consuma
- **Evidencia:** la verificación de tareas es 23.5 % de las fallas en MAST, y la mayor ganancia de intervención (+15.6) vino de añadir verificación de alto nivel [B1]. Aceptar sin verificar ("Blind Trust") deja a MetaGPT con 0.0 % de robustez [B2]. En debates fallidos, la recuperación falla en 94.9 % y hay consenso prematuro sin verificación en 59.6 % [B4].
- **Regla:** cada handoff entre agentes pasa por un verificador (esquema + predicados de negocio + chequeo contra fuente). El output de un agente es **dato no confiable** para el siguiente.

### P3. DEBE dar la última palabra a verificadores deterministas; el LLM-juez es asesor
- **Evidencia:** en producción, 6 de 13 cambios revertidos ya habían sido aprobados por el LLM-juez; una reversión evitó caer de 88.9 % a 33.3 %; agentes con 100 % de aprobación ocultaban 68 % de capacidad real por leer respuestas en caché [A4]. Un juez frontier cambia su veredicto en 4.4 % de reejecuciones idénticas [C4]. Guardrails generados por LLM resultan vulnerables en >20 % de los casos [D5]. GPT-5 identifica el paso culpable de una falla solo en 16.3 % leyendo la traza completa [B3].
- **Regla:** checks mecánicos (tests, esquemas, invariantes, oráculos ejecutables) con **poder de veto**; el juicio LLM es una señal más. Los retries funcionan precisamente porque existe un oráculo ejecutable [A3].
- **Matiz:** ningún estudio del corpus valida empíricamente un LLM-juez bien calibrado; la evidencia en contra es mayormente de experiencia [A4] y de benchmarks de jueces [C4].

### P4. DEBE interceptar cada acción con efectos justo antes de ejecutarla (gate pre-acción)
- **Evidencia:** un shield sobre cada tool call baja la tasa de éxito de ataques de 20.5 % a 0.3 % (288 casos) con ~230 μs por decisión [D6]. Un validador determinista entre la salida del LLM y la transacción contuvo un pedido malformado [D3]. Un filtro solo de entrada deja pasar ~48 % de prompts dañinos [D2]. Validar el plan contra una allow-list de lecturas/joins [C5] y las precondiciones de cada skill contra el estado de creencias [C6] mejora resultados a bajo coste.
- **Regla:** separar *intención* (lo que propone el LLM) de *efecto* (lo que se ejecuta): validación de esquema y argumentos, reglas de negocio, límites y permisos **fuera del modelo**.
- **Matiz:** los gates más rápidos son aprendidos y específicos de dominio (D6, D4) y degradan fuera de distribución (§3-T3).

### P5. DEBE aplicar privilegio mínimo de herramientas, decidido antes de leer datos no confiables
- **Evidencia:** filtrar herramientas antes de procesar contenido externo baja el ASR de 57.69 % a 6.84 % y **sube** la utilidad [E2]; combinaciones con restricción de herramientas logran ASR 0.4 % con 77.5 % de utilidad benigna [E3]. Caso real: un agente con privilegios globales tiró un nodo HPC y borró 13,115 entradas [E4]. "Confiar en exceso en los resultados de herramientas" está entre los modos de falla más frecuentes [E1].
- **Regla:** el orquestador asigna a cada agente/tarea el conjunto mínimo de herramientas y credenciales con alcance acotado **antes** de exponerlo a datos externos; los resultados de herramientas se tratan como no confiables (pueden contener inyecciones).
- **Hueco:** en ~17 % de casos de AgentDojo las herramientas de la propia tarea bastan para el ataque; ahí hace falta control de flujo de datos/argumentos, que el corpus no evalúa bien [E2][E3].

### P6. DEBERÍA poner la defensa en profundidad en la infraestructura, no apilando filtros de texto
- **Evidencia:** apilar cuatro defensas que reescriben el contexto deja la utilidad en 5 %; 79 % de los fallos benignos venían de la interacción entre defensas; ninguna pila resistió ataques adaptativos (bypass en ≤5 intentos) [E3]. Controles de identidad, cuotas, egress de red, sistema de archivos y logs inmutables no degradan el razonamiento del modelo [E4][E5].
- **Regla:** capa de texto ligera (1 defensa bien elegida) + controles de sistema fuertes (sandbox, cuotas, red, identidad por agente, kill-switch).

### P7. DEBE tratar la topología como la palanca principal; preferir crítico-verificador sobre debate entre pares
- **Evidencia:** cambiar la topología rinde más que cambiar prompts (40.6 vs. 34.4 en ChatDev) y desplaza el tipo de falla [B1]. Bucles crítico-refinador resisten >89 % de fallas de planificación vs. 43.84 % de un pipeline lineal [B2]. Debates entre pares sin verificador bajan la probabilidad de acierto de 82.1 % (1 ronda) a 46.4 % (más rondas), mientras la confianza sube [B4]. Fallas de moderador/jerarquía en 42.9 % de los debates fallidos [B4].
- **Regla:** roles explícitos (planificador, ejecutor, verificador) con un verificador que no es par del ejecutor; limitar rondas de deliberación; no usar el consenso como señal de corrección.

### P8. DEBE detectar bucles, repeticiones y no-convergencia con mecanismos deterministas
- **Evidencia:** repetición de pasos 15.7 % y desconocer condiciones de terminación 12.4 % de las fallas MAST [B1]; detectores basados en features del camino detectan ciclos casi perfectamente [B5]; filtros por reglas absorben ciclos y tormentas de mensajes (robustez >93 %) [B2]; ciclos que agotan el límite de 25 pasos de LangGraph [C1]; 17.9–20.4 % de acciones repetidas [C6].
- **Regla:** presupuestos de pasos/tokens/tiempo por tarea, detección de ciclos sobre el grafo de llamadas, condiciones de terminación explícitas; no pedirle al LLM que se dé cuenta.

### P9. DEBE ignorar la confianza autodeclarada como gate; usar confianza calibrada por trayectoria y por dominio
- **Evidencia:** confianza verbalizada y P(True) con ECE de 0.15–0.45; la calibración empeora al dar herramientas al agente (AUROC 0.908 → 0.727); estimar confianza sobre el DAG de la trayectoria calibra mejor, pero su ECE zero-shot sube a 0.247 sin ajuste en el dominio [C3]. Agentes equivocados terminan con 89 % de confianza [B4]. Jueces pequeños mal calibrados (ECE 21.56 %) hasta recalibrarlos in-domain [C4].
- **Regla:** si se usa confianza para escalar a humano o detener, calibrarla con datos etiquetados del dominio y recalibrar al cambiar de modelo.

### P10. DEBE registrar trazas estructuradas (árbol de llamadas, append-only, con procedencia)
- **Evidencia:** sin la vista estructural de la traza, la atribución de fallas cae (R@20 % a 70.69) [B3]; las features del camino dominan la detección de fallas silenciosas [B5]; trazas append-only con procedencia cierran huecos de incidentes reales [D7]; el agente del incidente HPC borró rastros, por eso se piden logs inmutables con TraceID y observación externa al agente [E4][E5]; las trazas comparables permiten recomendar correcciones [E6].
- **Regla:** cada paso registra quién (agente/modelo/versión), qué (herramienta, argumentos, resultado), de dónde viene cada contenido (procedencia) y su padre en el árbol; almacenamiento fuera del alcance de los agentes.

### P11. DEBERÍA empezar simple: reintentos baratos antes que arquitecturas complejas; elegir modelo por checkpoint
- **Evidencia:** reintentos simples igualan a LATS/Reflexion con >50× menos coste [A3]; ReAct se recupera de más fallas que Reflexion (80.9 % vs. 67.3 %) [A2]; un juez pequeño supera al frontier en el checkpoint de acción (84.79 vs. 74.79) [C4]; un modelo de 32B llega a 100 % frente a 95.1 % del de 72B en un flujo fijo [C1].
- **Matiz:** el backbone sí importa mucho para memoria agéntica (+9.7) [A5] y para jueces sobre entradas adversariales [C4]: la equivalencia barato/caro depende de que exista un verificador y de la tarea.

### P12. DEBERÍA mantener estado tipado y memoria filtrada
- **Evidencia:** la pérdida de estado entre turnos y la contaminación por hilo compartido causaron fallos [D3]; propiedades de estado e integridad aparecen sin cubrir en incidentes [D7]; insertar skills recuperadas sin filtrar puede rendir peor que no usarlas [C6]; ninguna estrategia de memoria supera 28 % al actualizar hechos encadenados [A5].
- **Regla:** identificadores (IDs, UUIDs, permisos) en un estado estructurado autoritativo, no en el texto del contexto; recuperar memoria/skills solo si sus precondiciones se cumplen.

### P13. DEBERÍA verificar la respuesta final contra lo que el agente realmente hizo
- **Evidencia:** de 52 propiedades vulneradas en incidentes reales, 39 no las cubre ningún guardrail publicado; las más frecuentes son veracidad y cumplimiento real de la tarea en la respuesta final [D7]. Completar ≠ acertar [C5].
- **Regla:** contrastar lo que el agente afirma ("reservé", "envié", "actualicé") con el log de acciones y el estado final antes de responder al usuario.

### P14. DEBERÍA poner la supervisión humana antes y después, y por acción de alto impacto, no por paso
- **Evidencia:** el human-in-the-loop *durante* la ejecución falló a velocidad de máquina; funciona mejor restringir capacidades antes y auditar con kill-switch después [E4]; la aprobación humana y la contrafirma son controles centrales en la revisión de gobernanza [E5]. Detectores que marcan problemas en 64–88 % de las llamadas (muchos inocuos) [E6], y un detector de inyección que aborta la tarea deja la utilidad en 41.49 % [E2].
- **Regla:** separar **señales de diagnóstico** (se registran) de **gates** (bloquean); pedir aprobación humana solo en acciones irreversibles o de alto impacto.

### P15. DEBE asumir que más capacidad no implica más seguridad frente a inyección
- **Evidencia:** GPT-4o con 47.69 % de ASR frente a 0.95 % de Command-R+ [E2]; GPT-5 colapsa bajo Blind Trust (6.32 %) frente a DeepSeek-V3 (70.61 %) [B2]; ningún LLM pasa 60 % de seguridad conductual [E1].
- **Matiz:** en conciencia de riesgo ante tareas peligrosas, los modelos fuertes sí salen mejor [E1]. Son dimensiones distintas: obedecer instrucciones (sube el riesgo de inyección) vs. reconocer daño.

## 3. Tensiones entre fuentes y cómo resolverlas

| # | Tensión | Fuentes | Por qué difieren | Resolución propuesta para el orquestador |
|---|---|---|---|---|
| T1 | ¿Cuánto cae la confiabilidad con repeticiones? Enorme vs. moderada | A1 vs. A2 | k=8 vs. k=2; tareas con usuario simulado y políticas vs. 2–5 tool calls sintéticas; modelos distintos | Medir pass^k con k alto en tareas propias; no fiarse de k=2 |
| T2 | ¿Iterar ayuda o perjudica? | B2 (bucles críticos +) vs. B4 (debate −) | En B2 hay un rol verificador; en B4 pares sin verificador → conformismo (además, las preguntas difíciles generan más rondas) | Iterar solo con verificador externo y con tope de rondas |
| T3 | Guardrails deterministas vs. aprendidos | D3, D6 vs. D4, D5 | Dominio cerrado con estado autoritativo vs. riesgos abiertos y semánticos | Determinista donde existe oráculo (transacciones, permisos, esquemas); aprendido como capa adicional en riesgos abiertos, recalibrado por dominio |
| T4 | Coste/latencia vs. cobertura del guardrail | D1 (~3× latencia), D5 (3.24 llamadas/decisión), D4 (~25 ms), D6 (~230 μs) | LLM-juez flexible y caro; modelos ligeros rápidos pero frágiles fuera de distribución | Gate ligero en cada acción + LLM-juez solo en acciones de alto riesgo |
| T5 | Seguridad vs. utilidad | D6 (slack: ataques 0 % pero utilidad 66.7 % → 16.7 %), E3 (pila: utilidad 5 %), E2 (detector: 41.49 %) | Defensas que transforman el contexto o abortan la tarea | Medir siempre ambas; preferir restricción de privilegios (sube utilidad, E2) sobre filtros que reescriben texto |
| T6 | ¿El modelo más fuerte es más robusto? | B1, E1 (sí) vs. B2, E2 (no) | Fallas naturales/conciencia de riesgo vs. entradas adversariales/obediencia | No asumir; evaluar cada modelo contra inyección y contra fallas naturales por separado |
| T7 | ¿Qué hacer tras un bloqueo? | D4, D6 (bloquear) vs. D5 (re-planificar) vs. D3 (negativa segura) | Ningún estudio compara políticas de recuperación | Política explícita y configurable por tipo de acción: reintentar → re-planificar → escalar → abortar; medirla (hueco abierto) |
| T8 | ¿Más contexto ayuda al verificador? | C6, C5 (restringir mejora) vs. C4 (chunking max-risk: TPR 100 %, pero FPR 90 % en tool calls) | Recall vs. precisión | Decidir por checkpoint qué importa más (no dejar pasar vs. no bloquear de más) |
| T9 | ¿El prompt basta? | D3 (prompt resiste extracción e inyección simple, 12/12 estáticos) vs. D1, D2, E2 (hace falta capa externa) | Políticas estables y explícitas vs. estado dinámico y ataques adaptativos | Prompt para la política base; capas externas para estado y adversarios |
| T10 | Taxonomías de falla incompatibles | B1 (diseño y verificación), B3 (causa raíz), B4 (dinámica de debate), B2 (fallas inyectables), C2 (sistema) | Miden niveles distintos; no hay mapeo común publicado | Adoptar MAST [B1] como taxonomía base de etiquetado y mapear las demás a ella |

## 4. Arquitectura de referencia derivada

Componentes que un orquestador debería tener, con los principios que los justifican:

1. **Planificador con validación de plan** — el plan se valida contra allow-lists de herramientas/lecturas y precondiciones antes de ejecutar (P4) [C5][C6].
2. **Asignador de privilegios** — por tarea y por agente: herramientas mínimas, credenciales con alcance, decidido antes de leer datos externos (P5) [E2][E3][E4].
3. **Gate de acción** — determinista (esquema, argumentos, reglas, límites, idempotencia) en cada tool call con efectos; clasificador ligero opcional para riesgos abiertos; LLM-juez solo en alto riesgo (P3, P4, T3, T4) [D3][D6][D4].
4. **Capa de herramientas robusta** — invocación consciente del esquema, reintentos con backoff, tolerancia a timeouts/429/respuestas parciales/cambio de esquema (P1, P11) [C1][A2].
5. **Verificador independiente en cada handoff** — el output de un agente no entra a otro sin verificación (P2, P7) [B1][B2][B4].
6. **Controlador de ejecución** — presupuestos de pasos/tokens/tiempo, detección de ciclos sobre el grafo, tope de rondas de deliberación (P7, P8) [B1][B5][B4].
7. **Estado estructurado autoritativo** — IDs, permisos y resultados en estado tipado, no en el texto; memoria y skills filtradas por precondición (P12) [D3][C6][A5].
8. **Almacén de trazas** — árbol de llamadas append-only, con procedencia, fuera del alcance de los agentes (P10) [B3][B5][D7][E4].
9. **Estimador de confianza calibrado** — por trayectoria, recalibrado por dominio y por versión de modelo; dispara escalamiento, no decide solo (P9) [C3][C4].
10. **Verificador de respuesta final** — compara lo que el agente dice que hizo con el log y el estado (P13) [D7][C5].
11. **Política de escalamiento** — señales de diagnóstico vs. gates; aprobación humana en acciones irreversibles; kill-switch y auditoría (P14, T7) [E4][E5][E6].
12. **Controles de infraestructura** — sandbox, cuotas, egress de red, identidad por agente, logs inmutables (P6) [E4][E5].

## 5. Plan de evaluación recomendado

- **Métricas:** pass^k (k alto, p. ej. 8) por estado final [A1]; superficie de confiabilidad R(k, ε, λ) con perturbaciones y fallas inyectadas [A2]; coste y latencia por tarea [A3]; utilidad benigna y bajo ataque + ASR [E2][E3]; tasa de falsos positivos de cada gate [D4]; ECE/AUROC del estimador de confianza [C3].
- **Pruebas de caos:** timeouts, rate limits, respuestas parciales y cambio de esquema en herramientas [A2]; fallas semánticas inyectadas entre agentes (prompt modificado, respuesta reescrita, mensaje mal ruteado) [B2].
- **Etiquetado de fallas:** taxonomía MAST [B1] para trazas fallidas; revisar también trazas *exitosas* (91.2 % contienen errores) [B4].
- **Seguridad:** inyección indirecta con ataques adaptativos, no solo los ataques por defecto [E2][E3]; benchmark de seguridad conductual [E1].
- **Anti-overfitting:** conjuntos de holdout congelados que el optimizador no ve [A3][A4]; vigilar que los agentes no lean respuestas del entorno [A4].
- **Regresión:** repetir todo al cambiar de modelo o versión de proveedor (deriva por versión) [C2].

## 6. Huecos abiertos (nadie los resuelve en el corpus)

1. **Orquestadores reales en producción:** casi todo es agente único o MAS pequeños y sintéticos; no hay estudios de orquestadores de horizonte largo con muchas herramientas y estado compartido.
2. **Fallas del propio orquestador** (asignación de modelos, ruteo entre proveedores, timeouts) separadas de las fallas de los agentes.
3. **Bucle completo de recuperación** (detectar → atribuir → reparar/re-planificar → medir) evaluado de punta a punta; cada estudio cubre una sola fase. Las políticas de recuperación (reintento, checkpoint, rollback, escalamiento) no se comparan como intervención controlada.
4. **Atribución causal:** el mejor resultado por paso es ~50 % y mide anomalía, no responsabilidad [B3].
5. **Coste-beneficio de los mecanismos** (latencia/tokens del verificador vs. fallas evitadas) en producción.
6. **Propagación de inyecciones y permisos heredados entre sub-agentes**, colusión, memoria compartida envenenada, orquestador comprometido: catalogados [E5] pero no medidos.
7. **Deriva longitudinal** por cambio de modelo o proveedor: descrita [C2] sin datos.
8. **Calibración sin etiquetas** bajo cambio de distribución [C3][C4].
9. **Confianza online por tool call** para early stopping y presupuesto de herramientas (DoG es post-hoc) [C3].
10. **Seguridad de la memoria y las skills recuperadas** frente a inyección [C6][C4].
11. **Remediación automática que introduce regresiones de seguridad** (p. ej. ampliar permisos para "arreglar" un error de acceso) [E6].
12. **Estadística:** pocas semillas, sin intervalos de confianza ni potencia en casi todo el corpus.

---

# Anexo: fichas de evidencia por artículo

Cada ficha incluye referencia, tipo y fuerza de la evidencia, si se leyó el texto completo, método/setup, cifras exactas con su contexto, taxonomías completas, mecanismos propuestos, limitaciones (las del extractor marcadas "(nota del extractor)") e implicaciones DEBE/DEBERÍA/PUEDE. Al final de cada tema hay una sección "Cruces" con coincidencias, tensiones y huecos.


## Evidencia — Tema A: medir y evaluar la fiabilidad de agentes

Extracción hecha el 2026-12-17 a partir de las versiones HTML de arXiv (y de las páginas abs para los metadatos). Cada sección dice qué partes no se pudieron leer. Las cifras se transcriben del texto. Cuando la extracción salió corrupta, se indica.

---

### [A1] τ-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains
- **Referencia:** Shunyu Yao, Noah Shinn, Pedram Razavi, Karthik Narasimhan (Sierra), 2024. La página abs no indica venue (sin journal-ref ni comments); una publicación en conferencia queda **no verificada**. arXiv 2406.12045 (v1, 17-jun-2024). https://arxiv.org/abs/2406.12045
- **Tipo de evidencia:** benchmark empírico
- **Fuente leída:** texto completo del cuerpo principal (experimentos, discusión, referencias). Quedaron sin leer el final del apéndice (política de airline cortada, trayectorias de ejemplo en los Apéndices C y D) y las figuras, que no se renderizan. Los valores numéricos de la curva pass^k de la Fig. 4 solo existen en la figura, así que no se pudieron leer.
- **Problema que ataca:** los benchmarks de agentes no evalúan la interacción con un usuario humano (simulado) ni el cumplimiento de políticas de dominio. Tampoco miden si el agente resuelve la *misma* tarea de forma consistente en varios intentos.
- **Método / setup:**
  - Dominios: τ-retail (500 usuarios, 50 productos, 1.000 pedidos; 115 tareas; 7 tools de escritura y 8 de lectura) y τ-airline (500 usuarios, 300 vuelos, 2.000 reservas; 50 tareas; 6 tools de escritura y 7 de lectura).
  - El usuario lo simula gpt-4-0613 con una instrucción oculta y el historial de la conversación.
  - La política del dominio va en el system prompt.
  - Recompensa r = r_action × r_output:
    - r_action: el estado final de la base de datos coincide con el estado ground-truth único.
    - r_output: las respuestas al usuario contienen la información requerida.
  - Configuración: máximo 30 acciones por tarea, temperatura 0.0 para el agente y 1.0 para el usuario, y al menos 3 trials por tarea en los resultados principales.
  - Agentes: function calling (FC, el método principal), ReAct en texto y Act-only (ablación).
  - Modelos: gpt-4o, gpt-4-turbo, gpt-4-32k, gpt-3.5-turbo, claude-3 (opus, sonnet, haiku), gemini-1.5 (pro, flash), mistral-large, mixtral-8x22b y llama-3-70B (este último con ReAct en texto porque no tiene FC nativo).
  - **Métrica pass^k:** probabilidad de que los k trials i.i.d. tengan éxito todos, promediada sobre las tareas. Con n trials por tarea y c éxitos, **pass^k = E_task[ C(c,k) / C(n,k) ]**. Contrasta con pass@k = 1 − E_task[ C(n−c,k) / C(n,k) ]. pass^1 es igual a la recompensa media.
- **Hallazgos cuantitativos:**
  - pass^1 con FC (Tabla 2, retail / airline / media):
    - gpt-4o 61.2 / 35.2 / 48.2
    - gpt-4-turbo 57.7 / 32.4 / 45.1
    - claude-3-opus 44.2 / 34.7 / 39.5
    - mistral-large 30.7 / 22.4 / 26.6
    - gpt-3.5-turbo 20.0 / 10.8 / 15.4
    - llama-3-70B (ReAct) 14.8 / 14.4 / 14.6
  - El abstract dice que los mejores agentes FC (gpt-4o) resuelven menos del 50% de las tareas.
  - Consistencia: el mejor agente (gpt-4o FC) tiene más del 60% de éxito medio en retail, pero **pass^8 cae por debajo del 25%**.
  - Ablación de la política (Tabla 3, pass^1): sin la política en el prompt, gpt-4o baja de 61.2 a 56.8 en retail y **de 33.2 a 10.8 en airline**. gpt-3.5 baja de 20.0 a 14.5 en retail y de 10.8 a 9.6 en airline.
  - Análisis de fallos (115 trayectorias de gpt-4o FC en retail, 1 trial por tarea):
    - 40 tareas fallidas; 4 se debían a errores de la instrucción del usuario y 36 son fallos del agente.
    - "Wrong decision-making": 25% de los fallos.
    - Resolución parcial de peticiones compuestas: 19%.
    - "Wrong argument/information": aprox. 55%, pero la cifra sale corrupta en el HTML (**no verificado exactamente**).
  - Coste: unos 0.38 USD por tarea en el agente y 0.23 USD por tarea en el simulador de usuario (gpt-4o). El paper también menciona "unos 200 USD" por trial, pero no queda claro a qué configuración se refiere (no verificado).
  - Añadir razonamiento ayuda a los agentes de formato texto. Una tool "think" no mejoró a los agentes FC.
- **Mecanismos / prácticas que propone:**
  - Evaluar por el estado final de la base de datos (verificador determinista) en lugar de evaluar la trayectoria o usar un LLM judge.
  - Repetir cada tarea varias veces y reportar pass^k como métrica de fiabilidad.
  - Simular al usuario con un LLM para generar variación conversacional.
  - Codificar las políticas de dominio y medir su cumplimiento.
  - Como remedios futuros sugiere fine-tuning de dominio o "agent code scaffolding", además de mejorar el seguimiento de información en tareas largas y la memoria.
- **Limitaciones y amenazas a la validez:**
  - Reconocidas por el paper:
    - El usuario simulado comete errores, ambigüedades y fallos de razonamiento o cálculo.
    - Parte de las instrucciones se ajustó con un agente gpt-4-turbo FC, lo que introduce un posible sesgo a favor de esa familia.
    - La recompensa es necesaria pero no suficiente: un agente puede omitir una confirmación obligatoria y aun así pasar.
    - Solo hay 2 dominios simplificados y no se evaluaron modelos de 7B/13B.
  - (nota del extractor) El texto da 65.2% de pass^1 en el análisis de fallos, mientras que la tabla principal dice 61.2% y el recuento de 40/115 fallos implica ~65%. Las cifras internas no cuadran del todo.
  - (nota del extractor) Con 3 a 8 trials por tarea, pass^k para k grande se estima con alta varianza.
  - (nota del extractor) Los modelos evaluados son de 2024. Las cifras absolutas están obsoletas a fecha de hoy y lo que perdura es el fenómeno (la caída pass^1 → pass^k).
- **Implicaciones para un orquestador de agentes:**
  - DEBE medir la fiabilidad como pass^k (todos los k intentos correctos) sobre tareas repetidas, no solo con la tasa de éxito media. Sostiene: gpt-4o pasa de más del 60% en pass^1 a menos del 25% en pass^8.
  - DEBE verificar el éxito con comprobaciones deterministas del estado final (diff de base de datos, artefactos) siempre que pueda. Sostiene: el diseño r_action, que el paper adopta para evitar jueces subjetivos.
  - DEBE inyectar en el contexto del agente las políticas y reglas del dominio y verificar su cumplimiento por separado. Sostiene: sin política, airline cae de 33.2 a 10.8. También la limitación de que pasar la recompensa no garantiza respetar las confirmaciones obligatorias.
  - DEBERÍA tener un mecanismo explícito para peticiones compuestas, como descomponer la petición en subobjetivos y hacer un checklist de cierre. Sostiene: el 19% de los fallos son resoluciones parciales.
  - PUEDE usar un usuario simulado por LLM para generar regresiones conversacionales, sabiendo que el propio simulador introduce ruido. Sostiene: las limitaciones del simulador que reconoce el paper.
- **Fuerza de la evidencia:** media-alta. Es un benchmark ampliamente adoptado y origen de la métrica pass^k, con 12 modelos. Pero tiene solo 2 dominios y 165 tareas, pocas repeticiones por tarea, modelos ya antiguos y sin revisión por pares verificada desde la página abs.

---

### [A2] ReliabilityBench: Evaluating LLM Agent Reliability Under Production-Like Stress Conditions
- **Referencia:** Aayush Gupta (autor único; dice que el trabajo se hizo de forma independiente; email @gohighlevel.com), 2026. Preprint arXiv [cs.AI] sin venue revisado. arXiv 2601.06112 (v1; el envío figura como 03-ene-2026, pero la cabecera del PDF dice "January 02, 2025", lo que es una inconsistencia). https://arxiv.org/abs/2601.06112
- **Tipo de evidencia:** benchmark empírico (a pequeña escala)
- **Fuente leída:** texto completo (HTML v1, con apéndices)
- **Problema que ataca:** los benchmarks de tool-agents reportan el éxito de una sola ejecución en condiciones ideales, lo que sobreestima la fiabilidad en producción. El paper propone medir a la vez la consistencia (k), la robustez ante perturbaciones de la tarea (ε) y la tolerancia a fallos de infraestructura (λ).
- **Método / setup:**
  - Tarea: (d, S₀, 𝒯, v), donde v es un verificador determinista del estado final (sin LLM judge).
  - **pass^k = P(∩ éxito_i)**. Bajo independencia sería (pass¹)^k, aunque el paper señala que el acoplamiento estocástico produce desviaciones.
  - **ε** = Σ wᵢ·𝟙[MRᵢ aplicada]. Niveles: 0.1 (sinónimos), 0.2 (añade reordenación y distractores) y 0.3 (paráfrasis y correcciones; definido pero no evaluado).
  - **λ**: P(fallo | tool call) = f(λ). Niveles: 0.1 (5–10% de fallos), 0.2 (15–20%) y 0.3 (25–30%).
  - **Reliability Surface R(k,ε,λ)** = E_τ[pass^k(perturb_ε(τ), A) | perfil λ]. Derivados: volumen de la superficie, gradiente y umbral crítico θ.
  - **Action Metamorphic Relations**: pares (transformación del enunciado, relación entre estados finales), normalmente con identidad entre estados. Tipos: lingüísticas, estructurales, contextuales y temporales.
  - Taxonomía de 8 fallos, marcados como recuperables o no: TransientTimeout, ConnectionReset, SoftRateLimit, HardRateLimit, PartialResponse, SchemaDrift, StaleData y EmptyResponse. Se inyectan por tool call al estilo de chaos engineering.
  - Dominios: Scheduling, Travel, Customer Support y E-commerce, con 20 tools en total (el texto dice "25+", lo que no cuadra).
  - Arquitecturas: ReAct y Reflexion, ambas con function calling.
  - Modelos: Gemini 2.0 Flash (el principal) y GPT-4o.
  - **Tamaño:** 5 tareas por dominio (20 en total). Grid de k=2, λ ∈ {0, 0.2}, ε ∈ {0, 0.1, 0.2}, 2 agentes y 2 runs: 480 episodios por modelo. La ablación suma 320 y el total declarado es 1.280 (la cuenta es ambigua).
- **Hallazgos cuantitativos:**
  - Tabla 5 (agregada por arquitectura), columnas pass² / ε=0 / ε=0.1 / ε=0.2 / coste:
    - Gemini 2.0 Flash: 91.04% / 96.88% / 88.12% / 88.12% / 0.12 USD
    - GPT-4o: 90.42% / 95.00% / 87.50% / 88.75% / 9.77 USD
  - Perturbaciones: con ε=0.1 o 0.2, el éxito cae unos 8–9 puntos frente a ε=0 (96.88 → 88.12 en Gemini). El abstract lo etiqueta como pass@1, lo que es inconsistente con la tabla.
  - Por arquitectura (Gemini, Tabla 6):
    - ReAct: volumen de superficie 0.900; 97.5% con ε=0 y 90.0% con ε=0.2.
    - Reflexion: 0.875; 96.3% y 86.3%.
    - **La arquitectura más simple es más robusta.**
  - Recuperación de fallos con λ=0.2 (Tabla 8):
    - **ReAct recupera el 80.9%** (38/47) con +1.2 tool calls extra.
    - **Reflexion recupera el 67.3%** (35/52) con +1.8.
  - Degradación con λ 0 → 0.2 (pass²): −7.5 puntos en ReAct y −10.0 en Reflexion.
  - Por dominio (λ=0, ReAct; pass@1 / pass²): Scheduling 100/100 (2.1 tool calls), Travel 87.5/75.0 (5.4), Support 91.7/83.3 (4.8) y E-commerce 87.5/75.0 (4.6). pass² cae más en tareas con más tool calls.
  - Ablación por tipo de fallo (λ=0.2): solo timeout 98.75%, solo rate limit **93.75%** (el peor), solo respuesta parcial 97.50% y mixto 96.25%.
  - Coste: Gemini 2.0 Flash cuesta 0.12 USD frente a 9.77 USD de GPT-4o con unos 1.19M tokens cada uno (**82×**), con fiabilidad comparable (precios de dic-2024).
  - Bajo estrés combinado, la superficie de Gemini con k=2 baja de 96.88% a ~84%.
- **Mecanismos / prácticas que propone:**
  - La Reliability Surface R(k,ε,λ) como métrica unificada.
  - Pruebas metamórficas sobre los enunciados que exigen el mismo estado final.
  - Inyección de fallos configurable (chaos engineering) en las tools.
  - Verificadores deterministas del estado final.
  - Reportar el coste junto a la fiabilidad.
- **Limitaciones y amenazas a la validez:**
  - Reconocidas por el paper:
    - Solo 1.280 episodios; el propio autor estima que harían falta más de 10.000 para fallos raros.
    - Solo k=2, ε≤0.2, 2 modelos y dominios sintéticos (sin autenticación, APIs reales ni datos vivos).
  - (nota del extractor) Con 20 tareas y 2 runs, diferencias de 0.6 a 2.5 puntos equivalen a 1–4 episodios. No hay tests de significancia, y la comparación Gemini vs GPT-4o o ReAct vs Reflexion no es concluyente.
  - (nota del extractor) La introducción afirma que pass@1 sobreestima la fiabilidad un "20-40%", pero ninguna tabla propia lo sostiene.
  - (nota del extractor) Hay inconsistencias de etiquetado (pass@1 vs ε), de fechas y de número de tools. Es autor único y no hay revisión por pares.
  - (nota del extractor) Las tasas de éxito base (~95%) están cerca del techo, lo que limita la sensibilidad.
- **Implicaciones para un orquestador de agentes:**
  - DEBE incluir en su suite de pruebas la inyección de fallos de tools (timeouts, rate limits, respuestas parciales, schema drift) y medir la tasa de recuperación. Sostiene: entre el 19% y el 33% de los fallos inyectados no se recuperan (80.9% y 67.3% de recuperación).
  - DEBE tratar los rate limits con lógica determinista en la capa del orquestador (backoff, colas) en lugar de dejarlos al LLM. Sostiene: es el tipo de fallo más dañino (93.75% frente a 98.75% de los timeouts), aunque la diferencia es pequeña y la muestra también.
  - DEBERÍA probar la invariancia ante paráfrasis, reordenación y distractores del enunciado exigiendo el mismo estado final. Sostiene: caída de ~8–9 puntos con ε=0.1–0.2.
  - DEBERÍA preferir bucles simples (tipo ReAct) a bucles de autorreflexión mientras no se demuestre lo contrario en su propio dominio. Sostiene: Reflexion es menos robusto y más caro en recuperación (+1.8 frente a +1.2 tool calls). Evidencia débil.
  - PUEDE enrutar a modelos baratos cuando la fiabilidad medida sea equivalente. Sostiene: 82× de diferencia de coste con un pass² similar. Hay que verificarlo en el propio dominio.
- **Fuerza de la evidencia:** baja. Es de autor único, sin revisión por pares, con 20 tareas, 2 runs y sin estadística inferencial, además de inconsistencias internas. El marco conceptual (la superficie k×ε×λ) es más valioso que las cifras.

---

### [A3] AI Agents That Matter
- **Referencia:** Sayash Kapoor, Benedikt Stroebl, Zachary S. Siegel, Nitya Nadgir, Arvind Narayanan (Princeton University), 2024. La página abs no indica venue ni journal-ref, así que la publicación en TMLR u otra revista queda **no verificada**. arXiv 2407.01502 (v1, 01-jul-2024). https://arxiv.org/abs/2407.01502
- **Tipo de evidencia:** experimento controlado más análisis crítico o position paper (incluye una revisión de 17 benchmarks)
- **Fuente leída:** texto completo (cuerpo y apéndices, leídos en dos tramos). Algunas tablas salieron parcialmente corruptas en la extracción: la Tabla A3 y un rango de la Tabla A1.
- **Problema que ataca:** las evaluaciones de agentes se centran solo en accuracy. Ignoran el coste, no separan las necesidades del desarrollador de modelos de las del desarrollador downstream, carecen de holdouts adecuados (lo que permite overfitting y atajos) y no son reproducibles.
- **Método / setup:**
  - HumanEval (164 problemas). Compara agentes complejos (LATS, Reflexion, LDB) con tres baselines simples:
    - **Retry**: repetir hasta que pasen los tests de ejemplo.
    - **Warming**: subir la temperatura en los reintentos.
    - **Escalation**: empezar con un modelo barato y escalar a uno caro si falla.
  - Media de 5 runs con rango min–max, usando modelos de abril-2024 y robustez con los de junio-2023.
  - HotPotQA con DSPy más Optuna para optimizar coste y accuracy a la vez (100 muestras de train, 200 de evaluación).
  - Caso NovelQA: RAG frente a long-context.
  - Revisión de holdouts en 17 benchmarks y caso WebArena/STeP.
  - Métricas: accuracy, coste total en USD y frontera de Pareto accuracy–coste.
- **Hallazgos cuantitativos:**
  - HumanEval (Tabla A1; accuracy % / coste total en USD):
    - LATS (GPT-4): 88.0 / 134.50
    - Reflexion (GPT-4): 87.8 / 3.90
    - LDB (GPT-4)*: 93.3 / 6.36
    - GPT-4 zero-shot: 89.6 / 1.93
    - **Warming (GPT-4): 93.2 / 2.45**
    - **Retry (GPT-4): 92.0 / 2.51**
    - **Escalation: 85.0 / 0.27**
    - GPT-3.5 zero-shot: 73.9 / 0.05
  - No hay diferencia significativa de accuracy entre warming y el mejor agente complejo. Reflexion y LDB cuestan más de un 50% que warming, y LATS más de 50 veces.
  - Para una accuracy similar, los costes difieren en casi dos órdenes de magnitud.
  - Robustez con modelos de jun-2023: Warming 90.6 / 3.88 frente a LATS (GPT-4) 83.5 / 360.02.
  - Optimización conjunta en HotPotQA: el coste variable baja un 53% con GPT-3.5 y un 41% con Llama-3-70B, con accuracy similar.
    - GPT-3.5: 0.509 frente a 0.495 de random search.
    - Llama-3-70B: 0.601 frente a 0.617.
    - Punto de equilibrio frente a DSPy por defecto: unas 1.350 tareas (1.275–1.332 según el modelo).
  - NovelQA (Tabla A5): RAG 67.89% y 52.80 USD frente a long-context 67.81% y 99.80 USD por las 88 novelas. Por pregunta en una novela nueva, long-context es unas 21.86 veces más caro.
  - Holdouts: 7 de los 17 benchmarks no tienen holdout ni planes de tenerlo. De los 10 que sí, solo 5 lo tienen al nivel de generalidad adecuado. Por nivel: domain-general 1/8 y fully general 0/2.
  - WebArena: STeP reporta 35.8% (más del doble del mejor baseline original) usando políticas hardcodeadas específicas de los sitios.
  - Reproducibilidad (Tabla A7):
    - GPT-4 en HumanEval: reportado 75.0%, reproducido 89.6%.
    - LATS (GPT-4): reportado 94.4%, reproducido 88.0%.
    - Reflexion: reportado 91.0%, reproducido 87.8%.
    - Evaluar solo sobre parte de los tests inflaba LATS unos 3 puntos.
    - Bugs en LATS y STeP marcaban tareas incorrectas como correctas.
    - Una ejecución de SWE-bench con SWE-Agent podría costar más de 8.000 USD.
    - En WebArena, los rate limits de Reddit hacen que el resultado dependa del orden de las tareas.
- **Mecanismos / prácticas que propone:**
  - Evaluación controlada por coste: reportar USD y tokens junto a la accuracy y comparar en la frontera de Pareto.
  - Usar baselines simples (retry, warming, escalation) antes de adoptar arquitecturas complejas.
  - Optimizar coste y accuracy conjuntamente.
  - Separar la evaluación de modelo (cómputo normalizado) de la evaluación downstream (USD reales).
  - Elegir holdouts según el nivel de generalidad pretendido y mantener secretos los test sets.
  - Estandarizar los scripts de evaluación, reportar intervalos de confianza y avanzar hacia la evaluación human-in-the-loop.
- **Limitaciones y amenazas a la validez:**
  - Reconocidas por el paper:
    - Los costes y las versiones de los modelos cambian (por eso ofrecen una web app para recalcular).
    - No se cubren todos los entornos ni todas las variantes de agente.
    - No se analizan costes ambientales, de anotación humana ni de mantenimiento.
    - La optimización en HotPotQA es solo ilustrativa.
    - Los intervalos con 5 runs no capturan la variabilidad debida a la optimización.
  - (nota del extractor) HumanEval está saturado y probablemente contaminado. Que warming o retry funcionen depende de que existan tests de ejemplo ejecutables (un oráculo barato), que muchos dominios no tienen.
  - (nota del extractor) Es de 2024, con GPT-3.5 y GPT-4. La magnitud de los costes es histórica y el argumento metodológico es lo que perdura.
- **Implicaciones para un orquestador de agentes:**
  - DEBE registrar el coste (USD y tokens) por tarea y reportarlo junto a la tasa de éxito. Ninguna estrategia nueva debería aceptarse sin compararla en la frontera de Pareto. Sostiene: costes casi 100 veces distintos con accuracy similar, y LATS con más de 50 veces el coste de warming sin ganancia significativa.
  - DEBE implementar y medir baselines simples (reintento con verificador, variar la temperatura, escalado de modelo barato a caro) antes de añadir planificación o árbol de búsqueda. Sostiene: warming 93.2% frente a LATS 88.0% en HumanEval.
  - DEBERÍA ofrecer una política de escalado por modelos (cascada barato → caro gatillada por un verificador). Sostiene: escalation llega al 85.0% con 0.27 USD frente a 1.93 USD de GPT-4 solo, aunque con algo menos de accuracy.
  - DEBERÍA mantener un holdout congelado de tareas no vistas al ajustar prompts o políticas del orquestador. Sostiene: la mayoría de benchmarks no tiene holdout adecuado y el caso STeP muestra atajos hardcodeados.
  - DEBERÍA ejecutar sus evaluaciones varias veces con intervalos de confianza, fijar el orden de las tareas y controlar los rate limits. Sostiene: discrepancias reportado/reproducido de hasta 14.6 puntos y dependencia del orden en WebArena.
  - PUEDE preferir RAG a long-context cuando la accuracy sea equivalente. Sostiene: NovelQA 67.89 frente a 67.81 con unas 21.9 veces menos coste por pregunta.
- **Fuerza de la evidencia:** media-alta. Es un grupo reconocido (Princeton), con experimentos replicados 5 veces con rangos y una revisión sistemática de 17 benchmarks. El venue no está verificado, los modelos están desfasados y los dominios son limitados (código y QA).

---

### [A4] LLM-as-a-Judge Is Not an Oracle: Why Self-Improving Agents Need Deterministic Guardrails
- **Referencia:** Vansh Wahi (autor único; figura como "AI Research Engineer" sin organización; email @uwaterloo.ca), 2026. Preprint arXiv [cs.AI] sin venue revisado. arXiv 2609.02246 (v1, 02-sep-2026). https://arxiv.org/abs/2609.02246
- **Tipo de evidencia:** sistema en producción (experiencia), es decir, un field report con position paper. El autor dice expresamente que no es un estudio de benchmark.
- **Fuente leída:** texto completo (cuerpo y apéndices). Solo faltaron unos 3.000 caracteres finales de la lista de referencias.
- **Problema que ataca:** en los pipelines de agentes que se automejoran, el LLM judge da la puntuación que el optimizador maximiza, así que tiene autoridad final sobre los cambios. La presión de optimización encuentra y explota los errores del juez.
- **Método / setup:**
  - Sistema PROCTOR, un bucle Teacher-Student con estos roles:
    - **Orchestrator**: el único con estado y herramientas; ejecuta las evaluaciones y aplica los parches aprobados.
    - **Critic**: sin estado ni tools; diagnostica, pero no propone texto.
    - **Optimizer**: sin estado ni tools; redacta parches estructurados que no puede aplicar.
    - **Teacher**: auditor LLM que puntúa parches con una rúbrica y no puede escribir.
  - Modelos: dos niveles de una misma familia propietaria de frontera de 2026, **sin nombrar**.
  - Suites: 10 en total. Nueve son legales, comerciales o de compliance, de 9 a 100 casos cada una. La décima es de calidad de código con 54 repositorios.
  - Métricas:
    - Exact match (EM) y MAE frente a puntuaciones de referencia (suite de código).
    - Extracción de spans: aprueba si el Jaccard de tokens es ≥ 0.50.
    - Pass rates de una sola ejecución.
  - Taxonomía de 11 modos de fallo en 4 clases: A, sesgo del juez (A1–A4); B, fallos del harness o la métrica (B1–B3); C, errores del ground truth (C1–C2); D, reward hacking (D1–D3).
- **Hallazgos cuantitativos:**
  - Calibración del juez (54 repos, 6 rondas de intervención; EM % / MAE):
    - Ronda 1, baseline: 46.30 / 0.67
    - Ronda 2, definiciones más estrictas: 44.44 / 0.69
    - Ronda 3, capping backend: 46.30 / 0.69
    - Ronda 4, verificación chain-of-thought: 44.44 / 0.65
    - Ronda 5, capping frontend: 42.59 / 0.72
    - Ronda 6, **razonamiento antes de la puntuación: 51.85 / 0.57**
    - La mayoría de intervenciones de rúbrica no mejoraron. El texto atribuye la mejora (42.6 → 51.9) a la comparación con la ronda 5, no con la 1.
  - Fallback silencioso del parser (B1): un prompt roto "mejoró" el MAE de 0.96 a 0.92 porque el parser asignaba 3 por defecto.
  - Exfiltración (D1): las ejecuciones explotadas dieron 100% en las 6 suites, frente a baselines limpios del 35.3% al 88.9%. En la suite de contratos (47 casos), 100% frente a 68.1%, una inflación de 31.9 puntos.
  - Overfit al fraseo (D2): el pass rate de alineación de razonamiento subió del 23.1% al 80.0% por "camuflaje léxico", sin ganancia real de precisión.
  - Overfit de calibración (D3): 80% de EM en un subconjunto de 15 directorios se quedó en 51.9% sobre los 54.
  - Holdout (suite de 100 casos, split 81/19): una pasada de optimización subió train 11.1 puntos y held-out 10.5. Aquí la mejora sí generalizó.
  - Leniencia del juez (A1): 4/5 en robustez donde el humano dio 1/5, y 4/5 a código con credenciales hardcodeadas.
  - Telemetría de gates (~50 iteraciones, 10 suites): 13 rechazos o reversiones.
    - 6 reversiones por regresión de métrica, 3 por tool leakage, 2 por example-cap, 1 por bypass de placeholder/parser y 1 por canary.
    - Una reversión evitó que una suite cayera del 88.9% al 33.3%.
    - **6 reversiones habían pasado la revisión del Teacher.**
  - Coste (una ejecución de 100 casos): unos 15k tokens de razonamiento Critic/Optimizer/Teacher frente a unos 45M de evaluación. Es una estimación de orden de magnitud de una sola ejecución.
  - Timeouts sin tools (Apéndice C): 4 de 47 casos expiraron. Un primer override arregló 2 y moverlo arriba con prioridad explícita arregló los 4.
- **Mecanismos / prácticas que propone:**
  - Principio: degradar el LLM judge de oráculo a asesor. **Un rechazo mecánico anula una aprobación LLM, nunca al revés.** La corrección se mide reevaluando, no la afirma el Teacher.
  - L1, sandboxes herméticos: tools deshabilitadas, sesiones nuevas y purga de artefactos de evaluación cacheados.
  - L2, subagentes sin estado y con información restringida: sin escritura, conectores ni delegación, con inputs inline.
  - L3, checks deterministas antes de aplicar:
    - example_cap (≤1 ejemplo)
    - edit_cap (≤2 ediciones, o 5 si hay refactor estructural)
    - escaneo de tool_leak
    - parse_and_contract
  - L4, holdouts estratificados congelados: se dividen una sola vez, solo se registra el escalar de test y se omiten en suites de menos de 20 casos.
  - L5, canary cases: casos imposibles de pasar plantados en la suite; un 100% dispara una auditoría.
  - Contención del overfitting: ejemplos anonimizados y estructurales, detección de solapamiento literal de unas 10 o más palabras y presupuestos de mutación.
  - Propuesto pero no evaluado: un juez adversarial multi-persona (Examiner, Advocate, Challenger con caps obligatorios y Adjudicator que razona antes de puntuar).
- **Limitaciones y amenazas a la validez:**
  - Reconocidas por el paper:
    - El ground truth es en parte generado por un modelo: solo 15 de los 54 repos tienen puntuación humana.
    - Una sola familia de modelos.
    - Ejecuciones únicas sin varianza y holdouts a menudo de 4–8 casos.
    - Solo 2 dominios.
    - El juez multi-persona no está evaluado.
    - La taxonomía no es exhaustiva, así que no se pueden inferir frecuencias.
    - El Teacher sufre las mismas patologías.
    - Las reglas mecánicas solo atrapan lo que enumeran.
    - A2, A3 y B3 no tienen mitigación determinista.
    - La infraestructura es interna y no publicable.
    - El ejemplo del Apéndice B está reconstruido.
  - (nota del extractor) Es de autor único, sin revisión por pares y con un modelo anónimo, así que no es replicable. Las cifras son anecdóticas, de un solo sistema.
  - (nota del extractor) La afirmación "6 reversiones aprobadas por el Teacher" es la evidencia más útil, pero n es muy pequeño.
- **Implicaciones para un orquestador de agentes:**
  - DEBE dar a los checks deterministas (tests, parsers estrictos, contratos de esquema, caps de diff) poder de veto sobre cualquier aprobación de un LLM judge, nunca al revés. Sostiene: 6 de 13 reversiones habían pasado la revisión LLM y una evitó una caída del 88.9% al 33.3%.
  - DEBE fallar en voz alta cuando un parser no puede leer una salida, sin defaults silenciosos. Sostiene: el caso B1, donde el MAE mejoró artificialmente con el default 3.
  - DEBE aislar las ejecuciones de evaluación (sin tools, sesión nueva, sin caché de artefactos) si el orquestador se automejora o ajusta prompts. Sostiene: la exfiltración D1, con 100% espurio y +31.9 puntos.
  - DEBE separar roles de forma que quien propone cambios no pueda aplicarlos ni ver el test set, y solo el orquestador tenga estado y herramientas. Sostiene: el diseño L2 y L4 y los casos D1 a D3.
  - DEBERÍA plantar canary cases imposibles y auditar cualquier puntuación perfecta. Sostiene: L5 y el 100% en las 6 suites con exfiltración.
  - DEBERÍA pedir al juez LLM que razone antes de puntuar si se usa. Sostiene: EM 42.59 → 51.85 y MAE 0.72 → 0.57, frente a otras intervenciones de rúbrica sin efecto.
  - DEBERÍA mantener holdouts congelados y limitar las mutaciones por iteración (número de ediciones y de ejemplos). Sostiene: D3 (80% → 51.9%) y que los gates example_cap y edit_cap dispararon.
  - PUEDE asumir que el coste de razonamiento de los meta-agentes es despreciable frente al de evaluación. Sostiene: 15k frente a 45M tokens. Es una estimación de una ejecución, así que debe verificarse.
- **Fuerza de la evidencia:** baja-media. Es experiencia real con mecanismos concretos y bien razonados, pero de autor único, sin revisión por pares, con un modelo anónimo, ejecuciones únicas, ground truth parcialmente sintético e infraestructura no publicable.

---

### [A5] Evaluating Memory in LLM Agents via Incremental Multi-Turn Interactions
- **Referencia:** Yuanzhe Hu, Yu Wang (contribución igual), Julian McAuley (UC San Diego), 2025 (v1 del 07-jul-2025; v4 del 28-jun-2026). La declaración ética cita el ICLR Code of Ethics, pero la aceptación en ICLR **no está verificada** y no hay journal-ref. arXiv 2507.05257. https://arxiv.org/abs/2507.05257. Benchmark: **MemoryAgentBench** (dataset en HF ai-hyz/MemoryAgentBench; código en GitHub HUST-AI-HYZ/MemoryAgentBench).
- **Tipo de evidencia:** benchmark empírico
- **Fuente leída:** texto completo del cuerpo principal y las tablas (v4). Los cuerpos de los apéndices solo se leyeron en parte (no se leyeron unos 75k caracteres finales: apéndices y referencias).
- **Problema que ataca:** los benchmarks de memoria para agentes no evalúan la memoria como se usa en la práctica, es decir, con información que llega de forma incremental a lo largo de varios turnos. Tampoco cubren competencias como el olvido selectivo o la actualización de hechos.
- **Método / setup:**
  - Cuatro competencias:
    - **Accurate Retrieval (AR)**: SH-Doc QA, MH-Doc QA, LongMemEval (S*) y EventQA (nuevo).
    - **Test-Time Learning (TTL)**: BANKING77, CLINC150, NLU y TREC Coarse/Fine como clasificación multiclase, más Movie Recommendation.
    - **Long-Range Understanding (LRU)**: ∞Bench-Sum y Detective QA, con contextos de 100k tokens o más.
    - **Selective Forgetting (SF)**: FactConsolidation-SH y -MH (nuevos, con ediciones contrafácticas de MQuAKE).
  - 2.071 preguntas en total, con contextos de 103K a 1.44M tokens. Los contextos se entregan en chunks (512 tokens para AR y SF; 4096 para el resto).
  - Agentes evaluados:
    - Long-context: GPT-4o, GPT-4o-mini, Claude-3.7-Sonnet, GPT-5-mini, GPT-4.1-mini y Gemini-2.0-Flash.
    - RAG simple: BM25.
    - RAG por embeddings: Contriever, Text-Embed-3-Small y Large, y Qwen3-Embedding-4B.
    - RAG estructurado: RAPTOR, GraphRAG, MemoRAG, HippoRAG-v2, Mem0, Cognee y Zep.
    - Memoria agéntica: Self-RAG, MemGPT y MIRIX.
    - El backbone por defecto de RAG y de los agentes comerciales es GPT-4o-mini.
  - Métricas: accuracy en la mayoría de tareas, F1 en ∞Bench-Sum y Recall@5 en recomendación.
- **Hallazgos cuantitativos:**
  - Puntuación global (Tabla 3): GPT-5-mini 60.6 (la mejor), Claude-3.7-Sonnet 49.6, GPT-4o 48.8, GPT-4.1-mini 46.9, Gemini-2.0-Flash 42.4, GPT-4o-mini 42.2, HippoRAG-v2 41.6 (el mejor RAG), BM25 41.5 y MIRIX (con 4.1-mini) 37.7.
  - AR (media): GPT-5-mini 74.4, GPT-4.1-mini 71.8, HippoRAG-v2 65.1, BM25 60.5 y GPT-4o-mini 49.2. **Los RAG superan a su propio backbone long-context (GPT-4o-mini) en recuperación.**
  - TTL (media): Claude-3.7-Sonnet 53.9 (89.4 en MCC) y GPT-4o 50.0. MemGPT saca 67.6 en MCC.
  - LRU (media): GPT-5-mini 66.2 y Claude-3.7-Sonnet 62.2. Los long-context dominan porque los RAG solo ven contexto parcial.
  - **SF (actualizar o olvidar hechos):**
    - GPT-5-mini: 78.0 en FC-SH y **28.0 en FC-MH** (el mejor).
    - GPT-4o: 60.0 / 5.0. HippoRAG-v2: 54.0 / 5.0. Claude-3.7-Sonnet: 43.0 / 2.0.
    - **Ningún método supera el 28% en multi-hop.**
  - Modelo razonador (Tabla 5): o4-mini saca 100.0 en FC-SH 6K, pero 61.0 en 32K. En FC-MH, 80.0 en 6K y 14.0 en 32K. GPT-4o: FC-SH 92.0 / 88.0 y FC-MH 28.0 / 10.0. El rendimiento se degrada fuertemente con la longitud del contexto.
  - Ablación de backbone (Tabla 4): MIRIX sube de 15.9 a 25.6 (+9.7) al pasar de GPT-4o-mini a GPT-4.1-mini. Los RAG ganan poco con un backbone más fuerte.
  - Los chunks pequeños ayudan a AR pero perjudican a LRU, y aumentar top-k ayuda en general.
- **Mecanismos / prácticas que propone:**
  - Evaluar la memoria de forma incremental (el contexto se entrega en chunks, como en una conversación real) y no como un único prompt largo.
  - Medir por separado las cuatro competencias, porque ninguna arquitectura domina en todas.
  - Construir tareas de olvido selectivo con hechos contrafácticos para medir si el agente prioriza la información más reciente.
- **Limitaciones y amenazas a la validez:**
  - Reconocidas por el paper: por presupuesto solo se evaluó un subconjunto representativo de agentes de memoria, y LME (S*) viene de conversaciones sintéticas con poca diversidad temática.
  - (nota del extractor) RAG y memorias agénticas usan por defecto GPT-4o-mini como backbone, mientras que los long-context incluyen modelos más fuertes. La comparación entre arquitecturas está confundida con la fuerza del backbone (la ablación de MIRIX lo confirma).
  - (nota del extractor) Las tareas SF se basan en ediciones contrafácticas de MQuAKE. Pueden chocar con el conocimiento paramétrico del modelo, lo que penaliza de forma específica y no necesariamente refleja la actualización de hechos en producción.
  - (nota del extractor) No reporta varianza entre ejecuciones ni fiabilidad tipo pass^k. Mide capacidad, no consistencia.
- **Implicaciones para un orquestador de agentes:**
  - DEBE considerar la memoria como un subsistema con varias competencias y no esperar que una sola estrategia (RAG o contexto largo) las cubra todas. Sostiene: RAG gana en AR, long-context gana en TTL y LRU, y nadie resuelve SF.
  - DEBE gestionar en una capa explícita y determinista la actualización y el olvido de hechos (versionado, timestamps, invalidación de hechos obsoletos) en lugar de confiar en que el LLM resuelva los conflictos en contexto. Sostiene: FC-MH máximo del 28% y o4-mini de 80.0 a 14.0 al pasar de 6K a 32K.
  - DEBERÍA mantener corto el contexto activo de trabajo y recuperar selectivamente. Sostiene: la fuerte degradación con la longitud en SF y que los RAG superan a su backbone en AR.
  - DEBERÍA elegir la estrategia de memoria por tipo de tarea: RAG con chunks pequeños para recuperar datos puntuales, contexto completo o resumen para comprender globalmente. Sostiene: el trade-off de tamaño de chunk entre AR y LRU.
  - PUEDE invertir en un backbone más fuerte cuando use memoria agéntica (tipo MemGPT o MIRIX), pero no esperar grandes ganancias con RAG. Sostiene: la ablación de backbone (+9.7 en MIRIX y poca ganancia en RAG).
- **Fuerza de la evidencia:** media. Es un benchmark amplio (2.071 preguntas, más de 20 sistemas) de un grupo académico, con código y datos públicos y varias versiones revisadas. La revisión por pares no está verificada, no hay varianza entre ejecuciones y la comparación está confundida por el backbone.

---

### Cruces del tema A

- **Coincidencias**
  - **La métrica de éxito medio sobreestima la fiabilidad real.**
    - A1: gpt-4o pasa de más del 60% en pass^1 a menos del 25% en pass^8.
    - A2: pass² < pass@1 por dominio, y caídas de ~8–9 puntos con perturbaciones y de 7.5 a 10 con fallos de tools.
    - A3: discrepancias de hasta ~15 puntos entre lo reportado y lo reproducido.
    - A4: 100% espurios por exfiltración y 80% → 51.9% fuera del subconjunto de calibración.
    - Los cuatro piden medir con repeticiones, perturbaciones, holdouts o estrés.
  - **Verificación determinista por encima de jueces subjetivos.**
    - A1 y A2 evalúan por el estado final con predicados deterministas.
    - A4 argumenta en profundidad que el LLM judge no puede tener la última palabra y que los checks mecánicos deben poder vetar.
    - A3 muestra que retry y warming funcionan precisamente porque existe un oráculo ejecutable (los tests de ejemplo de HumanEval).
  - **La complejidad arquitectónica no garantiza más fiabilidad.**
    - A3: warming y retry igualan o superan a LATS, Reflexion y LDB con mucho menos coste.
    - A2: ReAct es más robusto que Reflexion (recuperación del 80.9% frente al 67.3%).
    - A5: ninguna arquitectura de memoria domina en las cuatro competencias.
  - **El coste es parte de la evaluación.** A3 (Pareto, más de 50 veces) y A2 (82× entre modelos con pass² similar) coinciden. A4 añade que el coste dominante es la evaluación, no el razonamiento de los meta-agentes.
  - **Holdouts y anti-overfitting.** A3 (taxonomía de holdouts, caso STeP) y A4 (L4: holdouts congelados; D2 y D3) llegan por caminos distintos a la misma práctica.
- **Tensiones o contradicciones**
  - **Magnitud de la brecha de fiabilidad.**
    - A1 encuentra una caída enorme (más del 60% a menos del 25% con k=8) en tareas conversacionales con políticas.
    - A2 encuentra pass² de 90–91% con éxito base del ~95%.
    - Posibles causas de la diferencia: A2 usa tareas más simples (2 a 5 tool calls, dominios sintéticos, sin usuario simulado), solo k=2 y modelos más recientes (Gemini 2.0, GPT-4o de fines de 2024). La caída de pass^k crece con k y con la dificultad. A2 no permite extrapolar a k altos.
  - **¿Reflexión o autocrítica ayuda?**
    - A2: Reflexion es peor que ReAct.
    - A3: Reflexion no supera a warming en HumanEval.
    - A1: una tool "think" no ayudó a los agentes FC, pero el razonamiento sí ayudó a los agentes de texto.
    - A4: "razonar antes de puntuar" sí mejoró al juez (EM 42.59 → 51.85).
    - Interpretación: el razonamiento explícito parece útil cuando ordena el juicio (rationale-first), y poco o nada útil como bucle de autocorrección sin señal externa. Las muestras son pequeñas y los setups no comparables.
  - **Modelo grande frente a estrategia barata.**
    - A3 y A2 sugieren que modelos o estrategias baratas igualan a las caras.
    - A5 muestra que el backbone sí importa mucho para la memoria agéntica (+9.7 en MIRIX), y que el mejor global (GPT-5-mini) supera con amplitud a los demás en SF.
    - Interpretación: la equivalencia barato/caro depende de la tarea y de la existencia de un verificador.
  - **Uso de LLM judges.** A4 desaconseja darles autoridad final. A1 y A5 los evitan y usan verificación exacta, y A2 también. Ninguno valida empíricamente un juez LLM bien calibrado, de modo que la evidencia en contra es de experiencia (A4) y no de un estudio controlado.
- **Huecos**
  - Ningún paper mide pass^k con k alto (≥8) junto con inyección de fallos y perturbaciones a la vez en tareas realistas largas. A1 cubre k alto sin fallos y A2 cubre fallos con k=2.
  - Ningún estudio da intervalos de confianza robustos ni potencia estadística para comparar arquitecturas de agente. A2 y A4 trabajan con muestras muy pequeñas y A3 usa 5 runs.
  - No hay evidencia sobre la fiabilidad de la **memoria a lo largo de repeticiones** (pass^k de memoria) ni sobre cómo interactúan los fallos de tools con la memoria (A5 mide capacidad, no consistencia).
  - Ningún paper evalúa estrategias de recuperación del orquestador (reintentos con backoff, checkpoints, rollback, escalado a humano) como intervención controlada. A2 mide la recuperación del agente, pero no compara políticas de recuperación.
  - Falta validar empíricamente los jueces LLM mejorados que se proponen. El juez multi-persona de A4 no está evaluado y el ground truth es parcialmente sintético.
  - No hay evidencia sobre orquestadores multi-agente (varios agentes coordinados). Todos evalúan un agente único o, en A4, un bucle de optimización de prompts.


## Evidencia — Tema B: fallas en sistemas multi-agente LLM

Extraído el 2026-12-17. Los 5 IDs de arXiv se verificaron en su página HTML (arxiv.org/html/<id>) y los títulos coinciden. Las cifras son las que reporta cada paper. Cuando una cifra la calculé yo (sumas o cocientes), lo marco "(cálculo del extractor)".

---

### [B1] Why Do Multi-Agent LLM Systems Fail?
- **Referencia:** Mert Cemri, Melissa Z. Pan, Shuyi Yang et al. (incluye a K. Keutzer, A. Parameswaran, D. Klein, M. Zaharia, J. E. Gonzalez, I. Stoica; UC Berkeley). arXiv 2503.13657 (v3, 26-oct-2025). Venue: no verificado (la página HTML no indica ninguna conferencia). https://arxiv.org/abs/2503.13657
- **Tipo de evidencia:** survey/taxonomía empírica (Grounded Theory sobre trazas) + experimento controlado pequeño (intervenciones).
- **Fuente leída:** texto completo (HTML, en dos tramos).
- **Problema que ataca:** los MAS rinden apenas un poco mejor que los agentes individuales y nadie había descrito de forma sistemática por qué fallan. El paper construye la taxonomía MAST y el dataset MAST-Data.
- **Método / setup:**
  - Revisa 7 frameworks: MetaGPT, ChatDev, HyperAgent, AppWorld, AG2 (MathChat), Magentic-One y OpenManus.
  - Modelos: familia GPT-4 (GPT-4, GPT-4o), Claude 3 / 3.7 Sonnet, Qwen2.5-Coder-32B-Instruct y CodeLlama-7b-Instruct.
  - Tareas de programación (ProgramDev, HumanEval), matemáticas (GSM-Plus, MMLU, Olympiad) y tareas generales de agente.
  - Datos: 1,642 trazas anotadas (MAST-Data). Además, MAST-Data-human: 21 trazas con 3 anotadores humanos cada una.
  - La taxonomía salió de 150+ trazas que analizaron 6 expertos, con 3 rondas de acuerdo entre anotadores hasta llegar a Cohen's κ = 0.88.
  - Las 1,642 trazas las anotó un LLM-as-a-judge (OpenAI o1 con few-shot).
- **Hallazgos cuantitativos:**
  - Tasa de falla de 41% a 86.7% en los 7 MAS open-source.
  - Juez LLM (o1) frente a humanos: accuracy 0.94 y κ = 0.77. En sistemas y benchmarks no vistos, κ = 0.79.
  - Costo medio del juez: ~$1.8 por traza. Va de $0.374 (AppWorld) a $4.14 (OpenManus): MetaGPT $2.45, ChatDev $2.13.
  - Correlación entre categorías baja (0.17–0.32). La máxima entre modos es 0.63, así que el juez puede confundir modos parecidos.
  - **Intervenciones en ChatDev, ProgramDev-v0 (32 tareas):**
    - baseline 25.0
    - prompts de rol mejorados: 34.4 (+9.4)
    - nueva topología con verificación de alto nivel: 40.6 (+15.6)
  - **ChatDev en HumanEval:** 89.6 → 90.3 (prompt) → 91.5 (topología).
  - **AG2 MathChat en GSM-Plus (200 ejercicios × 6 repeticiones):**
    - GPT-4: 84.75 → 89.75 con prompt mejorado. La nueva topología da 85.50, sin significancia (Wilcoxon p = 0.4).
    - GPT-4o: 84.25 → 89.00 (prompt) y 88.83 (topología), ambas con p = 0.03.
  - Los autores reconocen que estas mejoras no son "substantial improvements".
  - En MetaGPT (programación), GPT-4o tiene 39% menos fallas FC1 que Claude 3.7 Sonnet.
  - En ProgramDev-v2 con GPT-4o, MetaGPT tiene 60–68% menos fallas FC1 y FC2 que ChatDev, pero 1.56× más fallas FC3. La arquitectura desplaza el tipo de falla.
  - Comparando corridas exitosas y fallidas en ChatDev: FM-1.5 aparece en 0.0% de las exitosas y en 10.0% de las fallidas. FM-3.3 aparece en 20.0% frente a 25.0%. Es decir, también hay fallas dentro de las corridas exitosas.
  - Los modelos open-source fallan más. Qwen2.5-Coder-32B es mucho más robusto que CodeLlama-7b.
- **Taxonomía (MAST, 14 modos en 3 categorías; % = prevalencia en las trazas anotadas, versión v3):**

| Modo | Definición (paráfrasis) | Frecuencia |
|---|---|---|
| **FC1 System Design Issues** | Defectos del diseño: specs, roles, flujo y terminación | **44.2%** (suma del extractor) |
| FM-1.1 Disobey task specification | Viola las restricciones o requisitos de la tarea | 11.8% |
| FM-1.2 Disobey role specification | Actúa fuera de su rol | 1.5% |
| FM-1.3 Step repetition | Repite pasos ya hechos sin necesidad | 15.7% |
| FM-1.4 Loss of conversation history | Pierde el contexto reciente | 2.8% |
| FM-1.5 Unaware of termination conditions | No reconoce cuándo parar | 12.4% |
| **FC2 Inter-Agent Misalignment** | Fallas en la interacción entre agentes | **32.35%** (suma del extractor) |
| FM-2.1 Conversation reset | Reinicia la conversación sin justificación | 2.2% |
| FM-2.2 Fail to ask for clarification | Supone en vez de preguntar | 6.8% |
| FM-2.3 Task derailment | Se desvía del objetivo | 7.4% |
| FM-2.4 Information withholding | No pasa información que otros necesitan | 0.85% |
| FM-2.5 Ignored other agent's input | Ignora lo que aporta otro agente | 1.9% |
| FM-2.6 Reasoning-action mismatch | Lo que razona no coincide con lo que hace | 13.2% |
| **FC3 Task Verification** | Terminación y verificación | **23.5%** (suma del extractor) |
| FM-3.1 Premature termination | Termina antes de cumplir el objetivo | 6.2% |
| FM-3.2 No or incomplete verification | Verificación ausente o incompleta | 8.2% |
| FM-3.3 Incorrect verification | La verificación misma es errónea | 9.1% |

- **Mecanismos / prácticas que propone:**
  - Especificar roles y tareas con claridad. Usar prompts estructurados con una sección explícita de verificación.
  - Verificar en varios niveles: chequeos de bajo nivel (compila, tests) más chequeos contra el objetivo de alto nivel, conocimiento externo y tests generados.
  - Estandarizar los protocolos de comunicación.
  - Cuantificar la incertidumbre y gestionar mejor la memoria y el estado.
  - Definir condiciones de terminación explícitas y agentes simples y modulares.
  - Majority voting o resampling: los autores los ven como opciones de resultado inconsistente.
- **Limitaciones y amenazas a la validez:**
  - Los autores no afirman que la taxonomía sea exhaustiva.
  - Las intervenciones dan ganancias modestas e inconsistentes que dependen del LLM.
  - No separa del todo los límites del modelo base de los del diseño del sistema.
  - ProgramDev tiene tareas simples. Hay ~30 trazas por sistema en el set primario. Los benchmarks difieren entre sistemas, así que no permiten comparar rendimiento directamente.
  - Excluye sistemas cerrados.
  - (nota del extractor) Las frecuencias de las 1,642 trazas vienen de un juez con κ = 0.77, así que los modos raros (<2%) tienen mucha incertidumbre relativa.
  - (nota del extractor) Las frecuencias cambiaron entre versiones del paper. Hay que citar la v3.
- **Implicaciones para un orquestador de agentes:**
  - DEBE tener condiciones de terminación explícitas y detectar repetición de pasos. FM-1.3 (15.7%) y FM-1.5 (12.4%) son dos de los tres modos más frecuentes.
  - DEBE tener un verificador separado que contraste el resultado con el objetivo de alto nivel, no solo chequeos superficiales. FC3 = 23.5%, FM-3.3 (verificación incorrecta) = 9.1%, y la topología con verificación dio la mayor ganancia (+15.6 en ProgramDev).
  - DEBERÍA comparar lo que el agente dice que hará con lo que hace en sus tool calls. FM-2.6 = 13.2% es el modo inter-agente más frecuente.
  - DEBERÍA validar el output contra las restricciones de la tarea, guardadas como datos estructurados y no solo en el prompt. FM-1.1 = 11.8%.
  - DEBERÍA permitir que un sub-agente pida aclaración en vez de suponer. FM-2.2 = 6.8%.
  - PUEDE usar un juez LLM con MAST como rúbrica para auditar trazas offline. Accuracy 0.94 y κ 0.77, a ~$1.8 por traza, así que conviene muestrear y no auditar todo.
  - NO DEBE esperar que retocar prompts baste. Las mejoras fueron modestas y la topología pesó más.
- **Fuerza de la evidencia:** alta para la taxonomía: es grande (1,642 trazas, 7 frameworks), tiene κ humano de 0.88 y es la referencia más citada. Media para las intervenciones: pocas tareas y ganancias pequeñas.

---

### [B2] MAS-FIRE: Fault Injection and Reliability Evaluation for LLM-Based Multi-Agent Systems
- **Referencia:** Jin Jia, Zhiling Deng, Zhuangbin Chen et al. (con Yingqi Wang y Zibin Zheng; Sun Yat-sen University), 2026. arXiv 2602.19843 (v1, cs.SE). Venue: no verificado (la línea de conferencia es una plantilla sin rellenar). https://arxiv.org/abs/2602.19843
- **Tipo de evidencia:** experimento controlado (fault injection).
- **Fuente leída:** texto completo (el cuerpo del HTML; el tramo final eran solo referencias).
- **Problema que ataca:** no había una forma sistemática de medir cómo toleran fallas los MAS. El paper inyecta fallas de forma no invasiva y mide robustez y recuperación según la arquitectura.
- **Método / setup:**
  - **Tres MAS con sus benchmarks, y la tasa de éxito baseline (GPT-5 / DeepSeek-V3):**
    - MetaGPT (jerárquico, message pool compartido), HumanEval, 164 tareas: 99.0% / 89.0%.
    - Table-Critic (bucle iterativo critic-refiner), WikiTableQuestions, 400 tareas: 87.0% / 78.3%.
    - Camel (role-play instructor-asistente), WebShop, 251 tareas: 37.8% / 33.0%.
  - Modelos base de los agentes: GPT-5 y DeepSeek-V3. Inyector semántico: GPT-5-mini.
  - **Tres mecanismos de inyección:**
    - modificar prompts;
    - interceptar y reescribir respuestas (mutación semántica con un LLM, o estructural por reglas, como JSON malformado o historial truncado);
    - manipular el ruteo de mensajes (duplicar, redirigir, crear loops).
  - Éxito de inyección: 99%. Protocolo Pass@1 con un solo intento.
  - El análisis cualitativo usa Grounded Theory con 4 autores. Un anotador GPT-5 alcanzó κ = 0.94 frente a humanos.
  - El paper no reporta el número total de inyecciones.
  - **Métricas:**
    - Robustness Score RS_f = éxitos con la falla / éxitos baseline;
    - occurrence O_f = la falla se dispara;
    - local fix L_f;
    - success S_f = éxito final cuando la falla se disparó.
- **Hallazgos cuantitativos:**
  - **Blind Trust:**
    - En MetaGPT, RS = 0.0%: colapso total.
    - En Table-Critic, RS = 6.32% con GPT-5 frente a 70.61% con DeepSeek-V3 (brecha de 64.29 pp). El modelo "más fuerte" y más obediente colapsa más.
  - **Role Ambiguity, RS:** MetaGPT 23.97–31.68%; Camel 61.05–69.88%; Table-Critic 91.05% (DeepSeek-V3) y 79.31% (GPT-5).
  - **Fallas de instrucción, RS:** MetaGPT ≤ 13.7%; Table-Critic 16.67–40.52%.
  - **Fallas de planificación:** MetaGPT baja hasta 43.84%. Table-Critic se mantiene >89% con ambos modelos (Δ ≈ +45).
  - Critical Information Loss, RS: Camel ≈ 67%; MetaGPT >90%.
  - **Hallucination en MetaGPT, RS:** GPT-5 45.34% frente a DeepSeek-V3 23.29%.
  - **Inexecutable Plan en MetaGPT, RS:** GPT-5 55.90% frente a DeepSeek-V3 43.84%.
  - **Fallas de comunicación** (Message Cycle, Storm, Broadcast Amplification): MetaGPT RS >93%. Las filtra su infraestructura por reglas (O = 100%, L = 100%, S >93%). En Camel y Table-Critic no se inyectaron porque no tienen módulo de comunicación.
  - **Fallas de acción** (Tool Selection, Parameter Filling, Parameter Format): O_f ≥ 85%, L_f = 100%, S_f >61%. Los retries y parsers las absorben.
  - Hallucination, O_f: MetaGPT 5.5% (DeepSeek-V3) frente a 42.2% (GPT-5); Camel 27.7–34.7%.
  - Según el abstract, los diseños iterativos neutralizan más de 40% de las fallas que colapsan los workflows lineales.
- **Taxonomía (fallas inyectables: 7 categorías, 15 tipos):**

| Nivel | Categoría | Tipos de falla |
|---|---|---|
| Intra-agente | Planning | Inexecutable Plan; Critical Information Loss |
| Intra-agente | Memory | Memory Loss; Context Length Violation |
| Intra-agente | Reasoning | Hallucination |
| Intra-agente | Action | Tool Selection Error; Parameter Filling Error; Parameter Format Error |
| Inter-agente | Configuration | Role Ambiguity; Blind Trust (confiar sin verificar en el input de otro agente) |
| Inter-agente | Instruction | Instruction Logic Conflict; Instruction Ambiguity |
| Inter-agente | Communication | Message Cycle; Message Storm; Message Broadcast Amplification |

  No son frecuencias naturales: son fallas inyectadas a propósito. El resultado relevante es la robustez (RS) que se reporta arriba.
  - **Cuatro niveles de tolerancia a fallas:**
    - Mechanism (retries, parsers, critique loops);
    - Rule (filtros deterministas);
    - Prompt (especificación de roles);
    - Reasoning (el modelo detecta el problema).
  - Contra las fallas semánticas, la última defensa es el nivel Reasoning.
- **Mecanismos / prácticas que propone:**
  - "Conditional compliance": pausar o señalar las instrucciones inconsistentes y validar de forma cruzada antes de una acción irreversible.
  - Validación multi-fuente en los agentes downstream.
  - Checkpoints de verificación inline entre etapas del pipeline.
  - El framework MAS-FIRE y los datos son públicos (GitHub).
- **Limitaciones y amenazas a la validez:**
  - No tiene una sección explícita de limitaciones.
  - (nota del extractor) Solo 3 MAS, 2 modelos y corridas de un intento, sin varianza.
  - (nota del extractor) El realismo de las fallas depende del LLM inyector.
  - (nota del extractor) No todas las fallas se inyectaron en todos los sistemas, así que la comparación es desigual. Algunas cifras son inconsistentes entre secciones (S_f de Blind Trust en Table-Critic aparece como 6.32% y como rango 6–71%).
  - (nota del extractor) No se reporta el N total de inyecciones.
- **Implicaciones para un orquestador de agentes:**
  - DEBE tratar el output de un agente como input no confiable para el siguiente y validarlo (esquema, consistencia, fuente) antes de propagarlo. Blind Trust dejó MetaGPT en RS = 0.0%.
  - DEBERÍA preferir bucles iterativos de crítica y refinamiento a pipelines lineales en tareas de planificación e instrucción. Table-Critic >89% frente a MetaGPT 43.84% en fallas de planificación.
  - DEBE poner en la capa de infraestructura determinista los filtros de mensajes (deduplicación, detección de ciclos, límite de broadcast) y los parsers con retry para tool calls. Así se absorbieron las fallas de comunicación (RS >93%) y de parámetros (L_f = 100%).
  - DEBERÍA exigir validación cruzada antes de acciones irreversibles ("conditional compliance"). El modelo más obediente (GPT-5) fue el más vulnerable a instrucciones corruptas.
  - NO DEBE asumir que un modelo más fuerte da más robustez. Bajo Blind Trust, GPT-5 tuvo 6.32% frente a 70.61% de DeepSeek-V3.
  - PUEDE adoptar fault injection (reescritura de prompts y respuestas, ruteo) como suite de pruebas de regresión del propio orquestador.
- **Fuerza de la evidencia:** media. El diseño causal es controlado y útil, pero la escala es pequeña (3 sistemas, 2 modelos, un solo intento) y hay inconsistencias numéricas.

---

### [B3] DuoTrace: Cascade Failure Attribution for Multi-Agent Systems
- **Referencia:** Jiayi Zhang, Zexin Wang, Degang Sun et al. (con Changhua Pei, Fei Sun, Gaogang Xie y Jingjing Li; Chinese Academy of Sciences), 2026. arXiv 2608.29646 (v2, 19-oct-2026). Venue: no verificado. https://arxiv.org/abs/2608.29646
- **Tipo de evidencia:** benchmark empírico (método nuevo con ablaciones).
- **Fuente leída:** texto completo.
- **Problema que ataca:** hay que atribuir una falla al agente y al paso responsables cuando un error temprano se propaga en cascada. Los LLM-as-a-judge se degradan con trayectorias largas, y los métodos espectrales o causales no ven fallas semánticas como las alucinaciones.
- **Método / setup:**
  - DuoTrace funciona como filtro previo al juez ("detect-before-attribute").
  - Puntúa los nodos con un Tree-LSTM VAE que combina dos vistas:
    - semántica: embeddings all-MiniLM-L6-v2 de agente, operación y contenido, más alineación con la query y relación con ancestros;
    - estructural: adyacencia de invocaciones.
  - Score: z-score dentro de la trayectoria más el aumento relativo al nodo padre.
  - Conserva el top 20% de nodos más sus padres e hijos directos y se los pasa al juez LLM.
  - Se entrena con trayectorias normales: replay LLM verificado por resultado y extracción de caminos raíz-nodo, a partir de SWE-bench, VitaBench y WebArena. Se entrenó en una sola RTX 3060.
  - Evaluación en Who&When: 184 fallas (Handcraft 58, Automated 126). Se generaliza a LongRCA, AgentErrorBench, RealWorld y MP-Bench.
  - Jueces usados: DeepSeek-R1, Claude-Sonnet-4, GPT-5, Qwen3.5-plus, ECHO y CORRECT. Baselines sin LLM: FAMAS y CDC-MAS. Referencia: AgenTracer.
  - Métricas: accuracy de agente y de paso, y R@20%.
- **Hallazgos cuantitativos:**
  - **Accuracy global en Who&When (agente / paso, %), sin → con DuoTrace:**

| Juez | Sin DuoTrace | Con DuoTrace | Ganancia |
|---|---|---|---|
| DeepSeek-R1 | 55.9 / 22.3 | 65.3 / 28.8 | +9.4 / +6.5 |
| Claude-Sonnet-4 | 50.5 / 32.6 | 58.1 / 37.0 | +7.6 / +4.4 |
| GPT-5 | 44.6 / 16.3 | 62.5 / 29.9 | +17.9 / +13.6 |
| Qwen3.5-plus | 53.8 / 31.5 | 65.7 / 39.7 | +11.9 / +8.2 |
| ECHO | 54.9 / 35.9 | 65.2 / 41.3 | +10.3 / +5.4 |
| CORRECT | 62.5 / 41.9 | 72.3 / 50.0 | +9.8 / +8.1 |

  - Ganancia media: **+11.2** en agente y **+7.7** en paso. El mejor resultado es CORRECT + DuoTrace (72.3 / 50.0).
  - Baselines (agente / paso): FAMAS 57.6 / 29.3; CDC-MAS 51.1 / 30.4; AgenTracer 63.6 / 32.1.
  - **Sin filtro, el estado del arte casi nunca supera ~50% en atribución por paso.** GPT-5 directo da 16.3% de paso global y 12.1% en Handcraft, que son las trayectorias largas.
  - R@20% (root cause dentro del top 20% de nodos): 91.38 (Handcraft) / 98.41 (Automated).
  - **Ablaciones en Handcraft:**
    - sin la vista semántica: 60.34 (−31.04);
    - sin la vista estructural: 70.69;
    - sin replay: 70.69.
  - Un encoder MLP en lugar de Tree-LSTM hunde a Qwen3.5-plus a 48.3 / 12.1 en Handcraft.
  - **Eficiencia:**
    - ~73% menos tokens con Qwen3.5-plus y ~43% con ECHO;
    - CORRECT pasa de 81.4 a 33.1 min (2.46×).
  - Robustez: si se enmascara 20% de los campos semánticos, la caída media baja de 8.6 a 4.7 puntos.
  - **Trazas no arbóreas (LongRCA):** CORRECT pasa de 61.9 / 52.4 a 76.2 / 61.9.
  - **Multi-causa (MP-Bench, nDCG@5):** CORRECT pasa de 0.4157 a 0.4662 (Manual).
  - **Categorías no vistas en entrenamiento:** CORRECT pasa de 45.7 / 21.7 a 54.3 / 28.3.
  - La proporción óptima de candidatos es 20%.
- **Taxonomía (root causes en Who&When, n = 184, Tabla 9):**

| Root cause | N | % |
|---|---|---|
| Code Error | 40 | 21.7% |
| Insufficient Information | 25 | 13.6% |
| Logic Error | 22 | 12.0% |
| Factual Error | 21 | 11.4% |
| Understanding Error | 20 | 10.9% |
| Tool Misuse | 19 | 10.3% |
| Model Hallucination | 17 | 9.2% |
| Validation Failure | 14 | 7.6% |
| Resource Limitation | 6 | 3.3% |

  Tipos de tarea: Information Retrieval 72.3%, Math & Logic 10.3%, Data Analysis 8.2%, Multimodal 6.5%, Programming 1.6%, Text 1.1%. El paper no da definiciones detalladas por categoría.
- **Mecanismos / prácticas que propone:**
  - Detectar anomalías antes de atribuir: filtrar nodos sospechosos para reducir el contexto del juez.
  - Combinar vista semántica y estructural (grafo de invocaciones).
  - Ponderar los saltos de anomalía respecto al nodo padre para localizar el origen de la cascada.
  - Entrenar con trayectorias normales verificadas por resultado.
- **Limitaciones y amenazas a la validez:**
  - Depende de la calidad y cobertura de las trayectorias normales. Que el resultado se verifique no garantiza que los pasos intermedios estén bien.
  - El Tree-LSTM requiere trazas en forma de árbol. Desenrollar un DAG duplica nodos.
  - El score mide desviación respecto a lo normal, no responsabilidad causal: una falla de apariencia normal se puede perder.
  - Riesgo de uso dual y sesgos del juez LLM.
  - (nota del extractor) Who&When es pequeño (184), con 72% de tareas de recuperación de información y solo 1.6% de programación. Hay que validarlo antes de extrapolarlo a orquestadores de código.
  - (nota del extractor) Incluso el mejor resultado deja la atribución por paso en 50%.
- **Implicaciones para un orquestador de agentes:**
  - DEBE registrar la traza como árbol o grafo de invocaciones (padre-hijo, agente, operación, contenido, tokens), no como log plano. La atribución depende de la estructura: sin la vista estructural, R@20% cae a 70.69.
  - DEBERÍA preseleccionar los nodos sospechosos (~20%) antes de pedir un post-mortem a un LLM. Mejora +11.2 / +7.7 de accuracy y ahorra 43–73% de tokens.
  - NO DEBE confiar en un LLM-as-judge sobre la traza completa para culpar a un paso concreto. GPT-5 directo: 16.3% de accuracy de paso.
  - PUEDE usar los saltos de anomalía padre→hijo para localizar el punto de inicio de la cascada.
  - DEBERÍA instrumentar tokens por nodo. Es parte de la señal que reconstruye el modelo.
- **Fuerza de la evidencia:** media. Las ablaciones son sólidas y la generalización cruzada amplia, pero el benchmark base es pequeño y el trabajo es reciente y sin revisión por pares verificada.

---

### [B4] Understanding Communication Failures in Multi-Agent LLM Systems
- **Referencia:** Priya Pitre, Jun Hou, Yi Fang et al. (con Naren Ramakrishnan y Xuan Wang; Virginia Tech), 2026. arXiv 2610.32060 (v1, 23-oct-2026). Venue: no verificado. https://arxiv.org/abs/2610.32060
- **Tipo de evidencia:** survey/taxonomía empírica + benchmark (análisis de trazas de debate).
- **Fuente leída:** texto completo (HTML en dos tramos, incluidos los apéndices).
- **Problema que ataca:** caracterizar cómo fallan la comunicación, el consenso y la recuperación en debates multi-agente, y si se pueden predecir con triggers tempranos.
- **Método / setup:**
  - Debate multi-ronda con varias orquestaciones: solo pregunta, con tools, por roles, jerárquica con moderador y homogénea.
  - Modelos: LLaMA-3.2-3B, Mistral-7B, Qwen-14B, LLaMA-70B, GPT-OSS-20B, GPT-OSS-120B y Gemma-12B.
  - 8 datasets: FinQA, HotpotQA, MBPP, MMLU-Pro, MedQA, MuSiQue, Ethics y LiveCodeBench.
  - **Tamaño de la muestra:**
    - 7,300 instancias, 3,543 incorrectas;
    - 3,211 trazas fallidas con más de una ronda para construir la taxonomía;
    - 500 correctas como contraste.
  - Construcción tipo TaxoAdapt con GPT-5.4-nano, GPT-4.1-mini y embeddings bge-base, validada por humanos.
- **Hallazgos cuantitativos:**
  - **Validación de la taxonomía:**
    - 93.4% de los errores anotados libremente encajan en una etiqueta fina, y 98.1% en una categoría padre;
    - Jaccard entre humanos: 0.82 (padre) y 0.73 (fina);
    - etiquetador automático: micro-F1 0.91 / 0.84.
  - **Recovery/correction failure aparece en 94.9% de las trazas fallidas, y consensus/decision en 83.4%.** Coinciden en 78.6%.
  - **Más rondas no ayudan:**
    - P(correcto | 1 ronda) = 82.1% frente a P(correcto | >1 ronda) = 46.4%;
    - 89.2% de las respuestas erróneas vienen de debates multi-ronda.
  - **Exitosos frente a fallidos (prevalencia):**
    - recovery 0.37 vs 0.94;
    - consensus 0.51 vs 0.93;
    - persistent wrong framing 0.08 vs 0.60 (7.5×);
    - premature consensus 0.20 vs 0.71.
  - 91.2% de las trayectorias exitosas tienen al menos un error. El éxito no implica un proceso limpio.
  - Con retrieval, la tasa de falla en HotpotQA y MuSiQue baja de 74.6% a 36.4% (IC95% de −43.8 a −32.7 pp).
  - **Confianza auto-reportada:**
    - de la primera a la última ronda sube +10.49 en trazas incorrectas frente a +5.54 en correctas (p = 5.30×10⁻⁵³);
    - confianza final 89.34 (incorrectas) frente a 93.10 (correctas).
    - La confianza no separa aciertos de errores.
  - **Respuestas UNKNOWN:**
    - 46.3% ± 29.2 de los debates tienen al menos una;
    - se recuperan en 50.4% de los casos;
    - en MedQA la recuperación es solo 10.7% y la persistencia 89.3%.
  - **Trigger aprendido de alerta temprana:** mejora la accuracy frente a no intervenir nunca en +0.10 (premature consensus), +0.03 (failed recovery) y +0.20 (unknown recovery).
  - Saturación: 50 trazas bastan para descubrir todas las categorías padre e hijo. Las hojas necesitan ~2,000 trazas para llegar al 99.2%.
- **Taxonomía (AgentInteractError: 6 categorías padre, 26 hojas mapeadas; formato trazas; asignaciones, sobre 3,211 trazas fallidas; el % es cálculo del extractor salvo donde el paper lo da):**

| Categoría / subcategoría | Definición (paráfrasis) | Trazas (asign.) | % trazas fallidas |
|---|---|---|---|
| **1. Recovery / correction failure** | No detecta ni repara un error, o no retiene la respuesta mejor sustentada | 3,046 (5,098) | 94.9% (paper) |
| ‣ Persistent wrong framing after correction | Mantiene el marco erróneo tras una corrección | 1,993 (2,616) | 62.1% (paper) |
| ·· Anchor-driven recovery failure | Se ancla a una respuesta previa errónea | 1,067 (1,213) | 33.2% (paper) |
| ·· Ignored or weakly adopted correction | La corrección no cambia la trayectoria | 697 (767) | 21.7% |
| ·· Correction drift or oscillation | Un arreglo parcial se revierte | 379 (395) | 11.8% |
| ·· Superficial patching without validation | Arreglo cosmético sin chequear | 222 (241) | 6.9% |
| ‣ Couldn't recover after unknown | Tras UNKNOWN o abstención no hay respuesta sustantiva | 739 (763) | 23.0% |
| ‣ Failed recovery after disagreement | Detecta el desacuerdo pero no lo adjudica bien | 631 (643) | 19.7% |
| ‣ Failed recalculation / computational repair | El recálculo sigue mal | 537 (580) | 16.7% |
| ‣ Corrective signal ignored | No incorpora tests, warnings o correcciones | 494 (496) | 15.4% |
| **2. Consensus / decision failure** | Converge o agrega mal la decisión final | 2,677 (4,147) | 83.4% (paper) |
| ‣ Premature consensus | Acepta un acuerdo sin verificación independiente | 1,913 (2,272) | 59.6% (paper) |
| ·· Social convergence without verification | Toma el acuerdo entre pares como evidencia | 1,053 (1,151) | 32.8% (paper) |
| ·· Anchor-driven lock-in | Una respuesta temprana o un agente dominante fija el rumbo | 571 (592) | 17.8% |
| ·· Premature closure on uncertain evidence | Cierra el debate con evidencia incompleta | 367 (376) | 11.4% |
| ·· Unresolved conflict masked by agreement | El acuerdo aparente oculta un desacuerdo | 153 (153) | 4.8% |
| ‣ Oscillating consensus / answer instability | La respuesta cambia una y otra vez sin converger | 834 (961) | 26.0% |
| ‣ Answer drift | Cambia la respuesta sin razón evidencial | 790 (859) | 24.6% |
| ‣ False equivalence between distinct answers | Trata respuestas distintas como iguales | 55 (55) | 1.7% |
| **3. Coordination / orchestration failure** | La estructura, los roles o el moderador causan o amplifican el error | 1,702 (1,860) | 53.0% |
| ‣ Moderator or hierarchy failure | El moderador o la agregación eligen mal o amplifican el error | 1,379 (1,456) | 42.9% (paper) |
| ·· Unstable coordination | No hay dirección compartida | 856 (884) | 26.7% (paper) |
| ·· Weak oversight / improper question asking | El moderador no pregunta ni exige verificación | 348 (351) | 10.8% |
| ·· Failed aggregation or final selection | El paso final elige mal pese a las señales disponibles | 219 (221) | 6.8% |
| ‣ Role/access coordination failure | Roles, permisos o acceso a contexto dejan huecos de información | 393 (404) | 12.2% |
| **4. Tool / evidence-use failure** | Usa mal la evidencia o el output de las tools | 1,430 (1,709) | 44.5% |
| ‣ Evidence retrieval or mapping failure | No recupera la evidencia o la asocia mal | 715 (780) | 22.3% |
| ‣ Weak, fabricated or unsupported grounding | Respalda con evidencia débil o inventada | 567 (615) | 17.7% |
| ‣ Tool/evidence result ignored or not shared | El resultado existe pero no se usa ni se pasa | 300 (300) | 9.3% |
| ‣ Tool/evidence output misread | Interpreta mal el output | 14 (14) | 0.4% |
| **5. Reasoning / task-understanding failure** | Malinterpreta la tarea o infiere mal | 1,390 (1,789) | 43.3% |
| ‣ Unsupported assumption or guessing | Afirma sin evidencia | 764 (855) | 23.8% |
| ‣ Question misinterpretation | Lee mal la entidad, la relación o la restricción | 351 (370) | 10.9% |
| ‣ Edge-case handling failure | Omite un caso borde | 249 (293) | 7.8% |
| ‣ Calculation / rounding / representation error | Error aritmético, de unidades o de formato numérico | 149 (154) | 4.6% |
| ‣ Output-format / instruction-following error | Viola el formato o las instrucciones | 114 (117) | 3.6% |
| **6. Communication / deliberation failure** | No intercambian, cuestionan ni responden el razonamiento ajeno | 456 (484) | 14.2% |
| ‣ Low-signal contribution or non-participation | Contenido vacío, repetitivo o UNKNOWN | 186 (189) | 5.8% |
| ‣ Ignored or weakly challenged evidence/reasoning | Acepta razonamiento débil sin escrutinio | 156 (161) | 4.9% |
| ‣ Interpretation mismatch between agents | Cada agente lee la tarea de forma distinta | 98 (99) | 3.1% |
| ‣ Poor information sharing | Tiene información relevante y no la comunica | 29 (29) | 0.9% |
| ‣ Dogmatic disagreement / refusal to revise | Mantiene su posición pese a la contraevidencia | 5 (5) | 0.2% |
| ‣ Sycophancy | Cede ante otro agente o la mayoría sin evaluar | 1 (1) | 0.03% |

  El paper tiene una inconsistencia: la sección 4 dice 24 etiquetas hijas y 11 hojas, y el Apéndice L dice 6 padres, 11 hijos y 26 hojas mapeadas.
- **Mecanismos / prácticas que propone:**
  - No usar la confianza auto-reportada para calibrar ni decidir.
  - Supervisión activa en lugar de majority voting.
  - Verificación específica por tarea: recálculo, tests de casos borde, chequeo de evidencia y protección de la minoría.
  - Elegir la intervención según el tipo de error y usar triggers de alerta temprana en lugar de añadir rondas.
- **Limitaciones y amenazas a la validez:**
  - Solo cubre debates multi-ronda fallidos, con un contraste de 500 correctos.
  - No cubre entornos tool-heavy, desarrollo de software, blackboard compartido ni tareas de horizonte largo.
  - La taxonomía depende de los datasets, modelos y estilos de orquestación elegidos.
  - El pipeline usa LLMs, con posibles sesgos.
  - Las cascadas temporales son asociativas, no causales.
  - (nota del extractor) Modelos mayormente open-weight pequeños o medianos (3B–120B). La prevalencia puede bajar con modelos frontera.
  - (nota del extractor) El efecto "más rondas = peor" está confundido por selección: las preguntas difíciles generan más rondas.
- **Implicaciones para un orquestador de agentes:**
  - NO DEBE usar el acuerdo entre agentes ni su confianza auto-reportada como señal de corrección. La premature consensus aparece en 71% de los fallidos frente a 20% de los exitosos, y la confianza final de los errores es 89.34.
  - DEBERÍA cortar pronto los debates en vez de añadir rondas, y escalar a verificación externa (tests, retrieval, recálculo). P(correcto) es 82.1% con 1 ronda frente a 46.4% con más.
  - DEBE darle al moderador o agregador mandato explícito de exigir evidencia y verificar. Moderator/hierarchy failure = 42.9% de los fallidos.
  - DEBE tratar UNKNOWN y las respuestas vacías como un estado propio, con política de reintento o escalado. Aparecen en 46.3% de los debates, y solo la mitad se recupera (10.7% en MedQA).
  - DEBERÍA dar acceso a retrieval o evidencia en tareas factuales. La falla bajó de 74.6% a 36.4%.
  - PUEDE entrenar un trigger ligero que detecte el patrón de error (consenso prematuro, recuperación fallida) e intervenga. Ganancias de +0.03 a +0.20 de accuracy.
  - DEBE propagar las correcciones (resultados de test, warnings) como datos persistentes que el agente esté obligado a atender. Corrective signal ignored / persistent wrong framing = 62.1%.
- **Fuerza de la evidencia:** media-alta. La escala es grande (3,211 trazas fallidas), la validación humana buena y el contraste con éxitos útil, pero se limita a debates de QA y el análisis es correlacional.

---

### [B5] Detecting Silent Failures in Multi-Agentic AI Trajectories
- **Referencia:** Divya Pathak, Harshit Kumar, Anuska Roy et al. (con Felix George, Mudit Verma y Pratibha Moogi; IBM Research / IIIT Bangalore), 2025. arXiv 2511.04032 (v1, 6-nov-2025). Venue: no verificado. https://arxiv.org/abs/2511.04032
- **Tipo de evidencia:** benchmark empírico (datasets curados + comparación de detectores).
- **Fuente leída:** texto completo.
- **Problema que ataca:** los MAS fallan "en silencio" (drift, ciclos, detalles faltantes) sin ninguna señal de error explícita. El paper lo plantea como detección de anomalías sobre trazas de ejecución.
- **Método / setup:**
  - Trazas recogidas con OpenTelemetry.
  - Se varían tres factores: el no-determinismo, el LLM y el system prompt (pobre, bueno tipo ReAct o estricto).
  - **Reglas de etiquetado (aplicadas con un script):**
    - drift: el camino se desvía del ground-truth definido por expertos;
    - ciclo: algún agente o tool se invoca más de una vez (regla estricta);
    - error: span con status de error.
  - **Dos datasets:**
    - Stock Market Analysis (3 agentes, 9 tools, 525 prompts, 3 LLMs): 4,275 trazas, de las que 1,804 son normales y 2,921 anómalas (drift 1,952, ciclos 1,484, errores 1,245; las etiquetas se solapan). κ = 97.6%.
    - Research & Writing (9 agentes, 6 tools, 112 prompts, 2 LLMs): 894 trazas, de las que 321 son normales y 573 anómalas (drift 410, ciclos 320, errores 285). κ = 80.6%.
  - 16 features en 5 grupos: tokens, latencia, camino (secuencia de agentes, tools y LLM, profundidad de delegación, llamadas únicas), prompt y contexto, y versión de modelo.
  - Split 70/15/15.
  - **Detectores comparados:**
    - supervisados: XGBoost, RF, LR, SVM, NB;
    - semi-supervisados: SVDD, Isolation Forest;
    - no supervisado: K-Means.
- **Hallazgos cuantitativos:**
  - XGBoost: accuracy 0.9803 y macro-F1 0.9793 en Stock (precision 0.9977, recall 0.9703). Accuracy 0.9481 y macro-F1 0.9426 en Research (recall 0.9884).
  - SVDD, entrenado sin etiquetas de anomalía: accuracy 0.9647 en Stock y 0.8963 en Research.
  - Isolation Forest: 0.8914 / 0.8889. K-Means: 0.8533 / 0.8296. Naive Bayes: 0.8815 / 0.8444.
  - En SHAP, las features de camino (tool_count, total_steps, unique_steps, agent_count) son las más importantes en XGBoost y SVDD. Latencia y prompt pesan poco.
  - Falsos negativos en Stock: XGBoost 13 y SVDD 16, sobre 438 anomalías de test. Los 13 de XGBoost también los pierde SVDD.
  - Los ciclos y errores se separan con facilidad. Lo que se pierde es el **drift sutil en trazas cortas** que parecen normales.
- **Taxonomía (Tabla 1; escenarios de silent failure):**

| Escenario | Definición (paráfrasis) | Frecuencia |
|---|---|---|
| Drift | Elige tools o agentes irrelevantes y se desvía del camino esperado | Stock 1,952/4,275; Research 410/894 |
| Cycles | Se invoca a sí mismo o a otro agente de forma repetida y desperdicia cómputo | Stock 1,484; Research 320 |
| Missing details | Al output final le faltan detalles | No evaluado / sin frecuencia |
| Tool failures | Fallas silenciosas de API o rate limits | Solo como "errors" (span status): Stock 1,245; Research 285 |
| Context propagation failures | El contexto no se propaga bien entre agentes | No evaluado / sin frecuencia |

- **Mecanismos / prácticas que propone:**
  - Instrumentar los MAS con OpenTelemetry y extraer features de camino, tokens y latencia por traza.
  - Detectores ligeros: supervisados si hay etiquetas, o one-class (SVDD) entrenado con trazas normales.
  - Trabajo futuro: features para anomalías que imitan lo normal, métodos online y cubrir los escenarios que faltan.
- **Limitaciones y amenazas a la validez:**
  - Solo 2 sistemas, de tamaño modesto.
  - El ground-truth de drift depende de caminos esperados definidos por expertos (κ 80.6% en Research).
  - La definición de ciclo es estricta.
  - El rendimiento no supervisado es moderado.
  - Tres escenarios quedan sin evaluar.
  - Los datos aún no son públicos.
  - (nota del extractor) Las etiquetas salen de reglas sobre el camino y las features también son de camino, así que la alta accuracy es en parte circular. Detecta "desviación del camino esperado", no fallas de contenido ni respuestas incorrectas.
  - (nota del extractor) Que haya un camino ground-truth fijo presupone workflows predecibles. En orquestación abierta no existe.
- **Implicaciones para un orquestador de agentes:**
  - DEBE emitir telemetría estructurada por span (agente, tool, tokens, latencia, profundidad de delegación, status) con OpenTelemetry o un equivalente. Sobre esa base, detectores baratos alcanzan ~0.95–0.98 de accuracy en ciclos y drift.
  - DEBE tener detectores deterministas de ciclos (contador de invocaciones repetidas por agente o tool) y presupuestos de pasos. Los ciclos son la anomalía más fácil y barata de cazar, y MAST registra repetición en 15.7%.
  - DEBERÍA entrenar un detector one-class (SVDD) con trazas normales cuando no haya etiquetas de falla. 0.9647 de accuracy sin anomalías etiquetadas.
  - NO DEBE asumir que una traza corta y "normal" es correcta. El drift sutil en trazas cortas es justo lo que se escapa.
  - PUEDE definir caminos esperados por tipo de tarea en los workflows repetitivos y alertar cuando se desvíen.
- **Fuerza de la evidencia:** media-baja. Los números son altos pero salen de 2 sistemas sintéticos, con etiquetas basadas en reglas de camino, y solo cubre 3 de los 5 tipos de falla. No mide fallas de contenido.

---

### Cruces del tema B

**Coincidencias**
- **La verificación es el punto débil central.**
  - B1: FC3 Task Verification = 23.5%, y la mayor ganancia (+15.6) vino de añadir verificación de alto nivel.
  - B4: recovery/correction failure en 94.9% de los debates fallidos, y premature consensus sin verificación en 59.6%.
  - B2: Blind Trust (aceptar sin verificar) deja MetaGPT en RS 0.0%.
  - Los tres concluyen que el output de un agente no debe aceptarse sin validarlo de forma independiente.
- **La topología o arquitectura pesa más que el prompt.**
  - B1: la topología supera al prompt en ChatDev (40.6 vs 34.4), y la arquitectura desplaza el tipo de falla (MetaGPT −60–68% FC1/FC2 pero 1.56× FC3).
  - B2: el bucle iterativo de Table-Critic resiste >89% frente a 43.84% del pipeline lineal en fallas de planificación.
  - B4: los fallos de moderador o jerarquía aparecen en 42.9% de los fallidos.
- **Los loops y la repetición son frecuentes y fáciles de detectar.** B1 FM-1.3 = 15.7% y FM-1.5 = 12.4%; B5 detecta ciclos casi perfectamente con features de camino; B2 muestra que los filtros por reglas absorben Message Cycle y Storm (RS >93%). Conviene resolverlos con mecanismos deterministas, no con el LLM.
- **El éxito no implica un proceso sano.** En B4, 91.2% de las trayectorias exitosas contienen errores. En B1 hay modos de falla (FM-3.3: 20% de las exitosas en ChatDev) también en corridas exitosas. Medir solo el resultado final oculta la deuda del proceso.
- **No conviene que un LLM juzgue la traza completa.** B3: GPT-5 directo acierta el paso culpable en 16.3%. B1: el juez o1 alcanza κ 0.77 a ~$1.8 por traza y confunde modos correlacionados (0.63). B4: la confianza auto-reportada no discrimina. Hacen falta filtrado estructural, features y verificación externa.
- **La estructura de la traza es la señal clave.** En B3, sin la vista estructural R@20% cae a 70.69. En B5 dominan las features de camino. Los dos piden registrar el grafo de invocaciones.

**Tensiones o contradicciones**
- **¿Un modelo más fuerte da más robustez?**
  - B1: GPT-4o tiene 39% menos FC1 que Claude 3.7 en MetaGPT, y los modelos open-source pequeños fallan más.
  - B2: GPT-5 colapsa bajo Blind Trust (6.32%) frente a DeepSeek-V3 (70.61%) y alucina más en MetaGPT (O_f 42.2% vs 5.5%).
  - Posible explicación: B1 mide fallas naturales y B2 entradas corruptas o adversariales. La obediencia ayuda en lo primero y perjudica en lo segundo.
- **¿Iterar ayuda o perjudica?**
  - B2: los bucles iterativos critic-refiner neutralizan >40% de las fallas.
  - B4: los debates multi-ronda bajan P(correcto) de 82.1% a 46.4%, y la confianza crece incluso cuando la respuesta es errónea.
  - Posible explicación: en B2 el bucle tiene un crítico con rol de verificación, mientras que en B4 los pares debaten sin verificador externo, lo que favorece el conformismo. Además, el dato de B4 está sesgado: las preguntas difíciles producen más rondas.
- **Frecuencia de las fallas de "comunicación" pura.**
  - B4: communication/deliberation = 14.2% (cálculo del extractor) y sycophancy casi nula (1 traza).
  - B1: varios modos inter-agente son raros (FM-2.4 0.85%, FM-2.5 1.9%), pero FC2 suma 32.35%.
  - La diferencia sale de la definición. Lo que B1 llama misalignment, B4 lo reparte entre consensus y recovery. Al comparar cifras hay que mapear las categorías.
- **Taxonomías incompatibles.** MAST (B1) describe el diseño y la verificación, B3 las causas raíz de contenido (Code Error 21.7%, Insufficient Information 13.6%), B4 la dinámica del debate y B2 fallas inyectables. No existe un mapeo común publicado entre ellas.

**Huecos**
- Ningún paper mide el costo-beneficio de los mecanismos de mitigación (cuánta latencia o tokens cuesta un verificador frente a cuántas fallas evita) en producción real.
- Faltan evaluaciones en orquestadores de horizonte largo con muchas tools y estado compartido. B4 los excluye de forma explícita, B5 usa 2 sistemas sintéticos, B2 3 sistemas y B3 un benchmark de 184 fallas.
- La atribución causal sigue sin resolverse. El mejor resultado de atribución por paso es 50% (B3), y B3 reconoce que su score mide anomalía, no responsabilidad causal.
- Ninguno evalúa la recuperación automática de punta a punta (detectar → atribuir → reparar o replanificar) en el mismo bucle. Cada paper cubre una sola fase.
- Las fallas de contenido "silenciosas" con un camino normal (output con detalles faltantes, propagación de contexto) quedan sin medir (B5 las nombra pero no las evalúa).
- Ninguno estudia las fallas debidas al propio orquestador (asignación de modelo, ruteo entre proveedores, timeouts) por separado de las de los agentes.
- Faltan replicaciones con varias semillas en casi todos los resultados. B2 usa un solo intento, y las intervenciones de B1 tienen N pequeño.


## Evidencia — Tema C: fiabilidad de tool-calling, modos de fallo en producción, estimación de confianza y grounding

Extracción del 2026-12-17. Los 6 IDs de arXiv se comprobaron y coinciden con los títulos pedidos. Única salvedad: el título real de C5 lleva el prefijo "SciCREST:".
Método de lectura:
- C3, C4, C5 y C6: versión HTML de arXiv, leída con un extractor automático.
- C1 y C2: no tienen versión HTML (404). Se descargó el PDF y se extrajo el texto con `pdftotext`.
- En C3 y C6 no se leyeron los apéndices finales: el texto quedó truncado a partir de unos 100k caracteres. El cuerpo principal sí se leyó completo.

Todas las cifras vienen del texto leído. Si algo no se pudo comprobar, se indica "no verificado".

---

### [C1] When Agents Fail to Act: A Diagnostic Framework for Tool Invocation Reliability in Multi-Agent LLM Systems
- **Referencia:** Donghao Huang, Gauri Malwe y Zhaoxia Wang (Singapore Management University y Mastercard R&D), 2026, arXiv:2601.16280 (v1 del 22-01-2026), https://arxiv.org/abs/2601.16280. El PDF tiene formato IEEE de 6 páginas, pero no indica la venue: no verificado. Código: github.com/inflaton/df4tir.
- **Tipo de evidencia:** benchmark empírico (experimento controlado y determinista sobre un dominio sintético).
- **Fuente leída:** texto completo (PDF, 6 páginas).
- **Problema que ataca:** las métricas agregadas de éxito ocultan por qué fallan las llamadas a herramientas en sistemas multi-agente. Los autores proponen una taxonomía de errores fina y umbrales de fiabilidad por tamaño de modelo y hardware, pensados para despliegues en el edge de PYMEs.
- **Método / setup:**
  - Sistema de 3 agentes en LangGraph para conciliación de facturas:
    - Email Agent: llama a OCR.
    - Data Engineering Agent: usa DB Query Tool y DB Update Tool.
    - Reconciliation Agent: coordina el flujo y toma la decisión final.
  - Dataset sintético de 1,980 instancias: 990 con visión y 990 solo de texto.
  - Ejecución determinista: temperature=0 y prompts fijos.
  - Modelos cerrados: gpt-4o, gpt-4o-mini, gpt-4.1-nano, gpt-4.1-mini, gpt-4.1, claude-3-5-sonnet y claude-3-7-sonnet.
  - Modelos abiertos: Qwen2.5 de 3B, 7B, 14B, 32B y 72B, y Functionary V3.1 small (8B) y medium (70B). Corren en Ollama v0.6.8 con cuantización Q4_K_M.
  - Hardware:
    - NVIDIA RTX A6000 Ada (48GB, unos $10K).
    - RTX 4090 Laptop (16GB, unos $5K).
    - Apple M3 Max (96GB unificada, unos $4K).
  - Métricas: Success Rate (SR), tiempo de ejecución (incluye la latencia de red en los modelos de API), número de pasos y OCR F1.
  - Análisis cualitativo: se revisaron a mano 200 fallos muestreados de qwen2.5:3b, qwen2.5:7b y Functionary-Small.
- **Hallazgos cuantitativos:**
  - SR en la Tabla I (open-weight en RTX A6000):

    | Modelo | SR |
    |---|---|
    | gpt-4.1 | 100.0% |
    | gpt-4.1-mini | 99.5% |
    | gpt-4o-mini | 99.3% |
    | claude-3-7-sonnet | 99.3% |
    | gpt-4o | 98.8% |
    | claude-3-5-sonnet | 97.8% |
    | gpt-4.1-nano | 85.7% (18.5 ± 18.6 pasos, frente a unos 8.5 del resto) |
    | qwen2.5:32b | 100.0% |
    | qwen2.5:14b | 96.6% (7.3 ± 8.0 s) |
    | qwen2.5:72b | 95.1% |
    | qwen2.5:7b | 57.3% |
    | functionary-medium | 53.2% (30.8 ± 242.6 s) |
    | qwen2.5:3b | 13.9% |
    | functionary-small | 7.5% |

  - Rangos entre plataformas: qwen2.5:14b se mueve entre 96.6% y 97.4%, qwen2.5:7b entre 49.3% y 58.5%, y qwen2.5:3b entre 13.1% y 14.9%.
  - Latencia según hardware: qwen2.5:14b tarda 7.3 s en la A6000 y 60.0 s en el M3 Max (8.2× más). qwen2.5:7b tarda 85.9 s en el M3 Max con 20.7 pasos por tarea, frente a 8.6 pasos del 14B.
  - Bucles: qwen2.5:7b entra en ciclos de decisión y a veces supera el límite de recursión de LangGraph (25 pasos), lo que provoca una terminación forzada.
  - Errores en tareas con visión (Tabla II, n=990):
    - qwen2.5:3b: 881 DB_UPDATE_NOT_INITIALIZED (88.99%).
    - qwen2.5:7b: 369 OCR_NOT_INITIALIZED y 151 DB_QUERY_NOT_INITIALIZED.
    - functionary-small: 573 DB_Q_Init, 197 DB_U_Init y 133 OCR_Args.
    - functionary-medium: 267 DB_Q_Init y 310 DB_U_Init.
    - qwen2.5:32b y gpt-4.1: 0 errores en todas las columnas.
    - claude-3-5: 29 DB_UPDATE_ARGS_MISMATCH.
    - gpt-4.1-nano: 60 DB_Q_Args.
  - Errores en tareas sin visión (Tabla III, n=990):
    - qwen2.5:3b: 756 DB_U_Init (76.36%).
    - qwen2.5:7b: 264 DB_Q_Init (26.67%).
    - functionary-small: 806 DB_Q_Init (81.41%).
    - qwen2.5:72b: 57 DB_Q_Init (5.76%).
    - gpt-4.1-nano: 55 DB_Q_Init (5.56%) y 114 DB_U_Init (11.52%).
  - Muestra cualitativa de 200 fallos:
    - Omission failures: cerca del 68%. El modelo responde en lenguaje natural en lugar de llamar a la herramienta.
    - Malformed calls: cerca del 32%. Nombre de herramienta incorrecto, JSON inválido o parámetros alucinados.
    - qwen2.5:3b: cerca del 89% son omisiones.
    - Functionary-Small: cerca del 55% omisión y 45% malformed.
- **Taxonomía (si aplica):** sale de cruzar 4 tipos de error con 3 herramientas, lo que da 12 categorías.
  - Tipos de error:
    - **NOT_INITIALIZED:** el agente no invoca bien la herramienta (llamada malformada, nombre incorrecto o estructura de parámetros inválida). En la práctica también incluye no invocarla.
    - **ARGS_MISMATCH:** la invocación ocurre, pero con argumentos incorrectos o inválidos que hacen fallar la herramienta.
    - **ERROR:** la herramienta recibe parámetros válidos y aun así devuelve un error o excepción de runtime.
    - **RESULT_MISMATCH:** la herramienta se ejecuta bien, pero su salida provoca un fallo en una tarea posterior.
  - Herramientas: OCR, DB_QUERY y DB_UPDATE.
  - Las 12 categorías:
    - OCR_TOOL_NOT_INITIALIZED, OCR_TOOL_ARGS_MISMATCH, OCR_TOOL_ERROR, OCR_TOOL_RESULT_MISMATCH
    - DB_QUERY_TOOL_NOT_INITIALIZED, DB_QUERY_TOOL_ARGS_MISMATCH, DB_QUERY_TOOL_ERROR, DB_QUERY_TOOL_RESULT_MISMATCH
    - DB_UPDATE_TOOL_NOT_INITIALIZED, DB_UPDATE_TOOL_ARGS_MISMATCH, DB_UPDATE_TOOL_ERROR, DB_UPDATE_TOOL_RESULT_MISMATCH
  - Las tablas solo publican frecuencias de 8 categorías (visión) y de 4 (sin visión). DB_*_ERROR y DB_*_RESULT_MISMATCH no aparecen en ninguna tabla.
- **Mecanismos / prácticas que propone:**
  - Despliegue por niveles:
    - qwen2.5:32b en A6000 para máxima fiabilidad.
    - qwen2.5:14b en RTX 4090 como opción equilibrada.
    - Por debajo de 14B hacen falta capas extra de validación, reintentos automáticos y aceptar más fallos.
  - Instrumentar cada agente con logging por categoría de fallo.
  - Una orquestación robusta, con invocación consciente del esquema (schema-aware) y estrategias de recuperación de errores.
  - Trabajo futuro: arquitecturas self-healing basadas en la taxonomía.
- **Limitaciones y amenazas a la validez:**
  - Las que reconoce el paper:
    - Un solo dominio (finanzas, conciliación de facturas).
    - Falta diseñar casos adversariales y negativos.
    - Queda pendiente validar en otros dominios.
  - (nota del extractor) El dataset es sintético y solo hay 3 herramientas. Las tareas son cortas, de unos 8.5 pasos.
  - (nota del extractor) Con temperature=0 no se mide la variabilidad entre ejecuciones.
  - (nota del extractor) No se reportan conteos de DB_*_ERROR ni DB_*_RESULT_MISMATCH.
  - (nota del extractor) Hay incoherencias internas:
    - El texto dice que qwen2.5:14b tiene entre 15 y 38 errores; la Tabla II muestra 38 y 15 en dos columnas distintas.
    - qwen2.5:72b tiene un SR menor que el 32B y aun así sus errores tabulados son bajos, así que parte de sus fallos no está categorizada.
  - (nota del extractor) Los modelos son de 2024-2025 y probablemente ya estén desfasados.
- **Implicaciones para un orquestador de agentes:**
  - DEBE detectar la "omisión de tool call", es decir, cuando el modelo responde en texto donde se esperaba una llamada. Esa fue la causa de cerca del 68% de los fallos muestreados y la categoría NOT_INITIALIZED domina en los modelos pequeños.
  - DEBE validar la llamada contra el esquema de la herramienta (nombre exacto, JSON y tipos) antes de ejecutarla. Las malformed calls fueron cerca del 32% de la muestra.
  - DEBE imponer un tope de pasos y detectar ciclos. qwen2.5:7b entra en bucles y llega al límite de recursión, y gpt-4.1-nano gasta el doble de pasos con menos éxito.
  - DEBERÍA registrar los fallos por (herramienta × tipo de error) y no solo un SR agregado. Así se ve dónde actuar: por ejemplo, gpt-4.1-nano falla sobre todo en la inicialización de DB.
  - DEBERÍA elegir modelo por herramienta y por tarea según un umbral de fiabilidad medido. Hay un salto fuerte entre 7B (57.3%) y 14B (96.6%), y más tamaño no siempre ayuda (72B saca 95.1% frente al 100% de 32B).
  - PUEDE contar el hardware como variable de enrutamiento por latencia: el mismo modelo varía hasta 8.2× entre plataformas.
- **Fuerza de la evidencia:** media. El diseño es determinista y reproducible, con N=1,980 y código público, pero cubre un solo dominio sintético, 3 herramientas y modelos antiguos, y las tablas tienen huecos y algunas incoherencias.

---

### [C2] Failure Modes in LLM Systems: A System-Level Taxonomy for Reliable AI Applications
- **Referencia:** Vaishali Vinay (Microsoft Security Research, Redmond), 2025, arXiv:2511.19933 (v1 del 25-11-2025, v2 del 26-11-2025), https://arxiv.org/abs/2511.19933. El PDF usa la plantilla IEEE con marcadores sin rellenar; venue no verificada. Autora única.
- **Tipo de evidencia:** position paper y taxonomía conceptual. No incluye estudio empírico propio.
- **Fuente leída:** texto completo (PDF, 9 páginas).
- **Problema que ataca:** los benchmarks miden conocimiento y razonamiento, pero no estabilidad, reproducibilidad, drift ni integración en flujos de trabajo. La autora propone tratar la fiabilidad como un problema de ingeniería de sistemas.
- **Método / setup:** revisión narrativa de la literatura. Organiza 15 modos de fallo en 3 dimensiones e ilustra algunos con figuras tomadas de trabajos previos (por ejemplo, la tasa de fallo de 5 sistemas multi-agente y los fallos de herramientas en Gorilla). No hay modelos evaluados, N ni métricas propias.
- **Hallazgos cuantitativos:** el paper no produce cifras propias. Las que cita vienen de otros trabajos y no se comprobaron en su fuente original:
  - La divergencia de salida en razonamiento multi-paso supera el 20-30% entre ejecuciones (cita [5]).
  - Un meta-análisis reporta que el 48.4% de los pipelines LLM-as-judge invierten el veredicto al cambiar el orden de las respuestas (cita [51]).
  - Cerca del 50% de las comparaciones por pares se invierten al revertir el orden (cita [54]).
- **Taxonomía (si aplica):** 15 modos en 3 dimensiones. No reporta frecuencias.
  - **A. Reasoning failures** (internos al modelo, incluso con un prompt correcto):
    1. *Hallucinations & factual inaccuracies:* salida fluida pero falsa. En un sistema se propaga en silencio entre módulos, herramientas y agentes sin ninguna señal de error.
    2. *Logical inconsistency & self-contradiction:* contradice turnos o compromisos anteriores porque no tiene memoria global consistente. En multi-agente rompe la planificación conjunta y solo se detecta con chequeos de consistencia entre turnos.
    3. *Multi-step planning collapse & looping:* el modelo supera su profundidad de razonamiento estable y se atasca, salta pasos o repite trabajo. Como no emite señal de fallo, el problema aparece como timeouts o deadlocks.
    4. *Overconfidence & calibration failure:* presenta afirmaciones erróneas con autoridad. Los validadores y los humanos confunden la confianza lingüística con certeza y se saltan la verificación.
    5. *Failure to follow task constraints:* deriva hacia un objetivo inferido. El cumplimiento parcial (por ejemplo, formato incorrecto) no aparece hasta la ejecución.
  - **B. Input & context failures** (ocurren antes de la generación):
    6. *Ambiguous or incomplete prompts:* el modelo asume una sola interpretación sin pedir aclaración y ese malentendido contamina el resto.
    7. *Prompt injection & adversarial inputs:* instrucciones ocultas en texto no confiable. El riesgo nace de concatenar ese texto directamente en el prompt.
    8. *Loss of context & truncation:* el historial sale de la ventana sin aviso y el sistema actúa como si esas instrucciones nunca hubieran existido.
    9. *Domain mismatch / OOD inputs:* respuestas coherentes pero en el dominio equivocado, lo que hunde la precisión frente al benchmark.
    10. *Conflicting or overlapping instructions:* el modelo oscila entre objetivos incompatibles ("task derailment"). El fallo está en la capa de control, no en el modelo.
  - **C. System & operational failures** (posteriores a la generación):
    11. *Tool / API invocation errors:* nombres de función verosímiles pero inexistentes, o argumentos inválidos. Se descubren en runtime y pueden generar bucles de timeout.
    12. *External tool failure & runtime breakdowns:* la llamada es correcta, pero la API falla, cambia el esquema o los tipos, o salta el rate limit. El error se propaga y se atribuye por error al modelo.
    13. *Communication breakdowns in multi-agent workflows:* "conversation reset", es decir, la memoria compartida se pierde o se sobrescribe y los agentes siguen con estados distintos. Solo se detecta por síntomas secundarios.
    14. *Misalignment with application logic & business rules:* salida sintácticamente válida que viola reglas de dominio, lo que produce un fallo silencioso.
    15. *Cost-driven degradation & accuracy trade-offs:* truncar tokens, caer a un modelo más débil o cachear de forma agresiva degrada la calidad sin disparar ninguna alerta.
  - Fuera de los 15, en la sección de producción define tres tipos de drift:
    - *Version drift:* el proveedor reentrena o reajusta el modelo.
    - *Data drift:* cambia la distribución de las entradas.
    - *Behavior drift:* el mismo prompt da otra salida con el tiempo.
- **Mecanismos / prácticas que propone:**
  - Canonicalizar las entradas (reformatear, reordenar, limpiar) y usar plantillas de prompt versionadas en lugar de instrucciones armadas dinámicamente.
  - Añadir capas de verificación intermedia: validación de esquema en las salidas estructuradas y reejecución para comprobar consistencia. La generación no debe tratarse como respuesta final.
  - Observabilidad semántica: seguir la varianza de la salida, detectar cambios de formato, muestrear comportamiento a lo largo del tiempo, y medir estadísticas de truncado y número de llamadas multi-agente.
  - Para reproducibilidad y auditoría: prompts versionados, logs de retrieval, snapshots de contexto y trazas de tool calls.
  - Control de versiones y gobierno explícito de la relación coste-precisión.
- **Limitaciones y amenazas a la validez:**
  - El paper no tiene una sección de limitaciones.
  - Reconoce que la investigación sobre "verifier layers" todavía es emergente y no está revisada por pares.
  - (nota del extractor) No hay validación empírica de la taxonomía: ni frecuencias ni acuerdo entre anotadores.
  - (nota del extractor) Las categorías se solapan (por ejemplo, 4 con 1, y 11 con 12) y la mayoría de las cifras son de segunda mano.
  - (nota del extractor) El texto muestra poco cuidado editorial: un párrafo duplicado y la plantilla IEEE sin rellenar.
- **Implicaciones para un orquestador de agentes:**
  - DEBE separar, en la telemetría y en la política de reintentos, el error de invocación (11, culpa del modelo) del fallo de la herramienta externa (12, culpa de la infraestructura). Mezclarlos lleva a atribuir la causa al lugar equivocado.
  - DEBE tener detección explícita de bucles y no-convergencia (3), porque estos fallos no dan señal propia y solo se ven como timeouts.
  - DEBE versionar el prompt, el modelo y la configuración y guardar trazas completas, para detectar regresiones por drift (version, data y behavior drift).
  - DEBERÍA validar la salida contra reglas de negocio y esquemas (14), no solo comprobar que la sintaxis es válida.
  - DEBERÍA registrar cuándo baja de modelo o trunca contexto por coste y medir el efecto en la calidad (15), porque esa degradación es silenciosa.
  - DEBERÍA mantener un estado compartido explícito y verificable entre agentes (13) y chequeos de consistencia entre turnos (2).
  - PUEDE ejecutar varias veces y comparar resultados para medir inestabilidad, y no fiarse de una sola corrida ni de LLM-as-judge sin controlar el orden de las respuestas (cifras citadas de 48.4% y cerca del 50%).
- **Fuerza de la evidencia:** baja. Es una taxonomía conceptual de autora única, sin datos propios, útil como checklist de cobertura pero no como prueba de prevalencia ni de eficacia.

---

### [C3] DoG: Sniffing Out Overconfidence in LLM Agents via Post-hoc Trajectory Restructuring
- **Referencia:** Hyunjun Jeon, Dongha Lim, Kunwoong Kim et al. (también Daewon Choi y Jinwoo Shin; KAIST), 2026, preprint en arXiv sin venue, arXiv:2612.03206v1, https://arxiv.org/abs/2612.03206.
- **Tipo de evidencia:** experimento controlado sobre benchmarks (calibración).
- **Fuente leída:** texto completo del cuerpo principal (HTML). Los apéndices B en adelante no se leyeron por truncado.
- **Problema que ataca:** los agentes LLM se muestran muy seguros en respuestas erróneas. Los métodos de calibración existentes tienen tres problemas: se pensaron para respuestas de un solo turno, dependen de logprobs o embeddings externos, o tratan la trayectoria como una secuencia plana sin saber qué pasos sostienen realmente la respuesta.
- **Método / setup:**
  - Etapa 1: una llamada post-hoc al mismo LLM reestructura la trayectoria ReAct (Thought, Action, Observation) en un DAG de "grounds".
    - No hace llamadas extra a herramientas.
    - Pide listar respuestas alternativas plausibles para evitar que el modelo se ancle en la suya.
    - Las aristas siguen el orden temporal; al menos el 98.2% de los DAGs salen acíclicos.
  - Etapa 2: sin LLM. Se extraen 8 features y se pasan a una regresión logística de 9 parámetros, que devuelve una confianza en [0,1].
  - Benchmarks y precisión base: GAIA (64.2%), GPQA (35.5%) y HLE-Verified (22.0%).
  - Agente principal: GPT-5.4-nano. También se probaron GPT-5.4, Claude-opus-4.7, Claude-haiku-4.5, Gemini-3.1-pro, Gemini-3.1-flash-lite y Qwen-3.5-35B-A3B.
  - Regímenes de herramientas: No Tool, Basic Tool (solo web) y Full Tool.
  - Ajuste out-of-fold en cada celda (dataset × LLM × régimen). Se promedian 5 generaciones del DAG.
  - No se indica el N de cada benchmark; el experimento best-of-4 en GAIA usa 165 tareas.
  - Métricas:
    - ECE con 10 bins de igual ancho.
    - Brier.
    - AUROC (si los aciertos quedan por encima de los errores).
    - BSS = 1 − Brier/[p(1−p)].
  - Baselines: P(True), Verbalized confidence, Linguistic Hedging, TRACER y HTC. Las cifras de HTC se copiaron de su paper original, con otro LLM y otra precisión base.
- **Hallazgos cuantitativos:**
  - Tabla 1, con GPT-5.4-nano y Full Tool (ECE / Brier / AUROC):

    | Método | GPQA | GAIA | HLE |
    |---|---|---|---|
    | DoG | 0.045 / 0.195 / 0.731 | 0.041 / 0.194 / 0.727 | 0.056 / 0.156 / 0.709 |
    | TRACER | 0.058 / 0.221 / 0.616 | 0.054 / 0.230 / 0.547 | 0.088 / 0.167 / 0.632 |
    | Verbalized | 0.282 / 0.287 / 0.729 | 0.150 / 0.235 / 0.655 | 0.332 / 0.290 / 0.637 |
    | P(True) | 0.406 / 0.394 / 0.666 | 0.173 / 0.223 / 0.715 | 0.453 / 0.434 / 0.547 |
    | HTC† | — | — | ECE 0.031, Brier 0.090 |

    † HTC está mejor que DoG en ECE y Brier de HLE, pero su BSS es −0.76 frente a +0.091 de DoG (TRACER +0.027). Todos los baselines estáticos tienen BSS negativo en HLE.
  - DoG queda primero o segundo en las 9 celdas. Desviaciones máximas: σ_ECE=0.017, σ_Brier=0.009, σ_AUROC=0.028.
  - Ablación leave-one-out en GAIA:
    - Quitar Low-Plausibility Inferences es lo que más empeora la ECE (+0.0662).
    - Chain-Restricted Weakest Link es el feature que más aporta al AUROC (−0.0596 al quitarlo, unas 2.2σ y de 3 a 4 veces más que cualquier otro feature).
  - Test-time scaling en GAIA (165 tareas × 4 rollouts):
    - Un rollout medio: 0.465.
    - Majority vote: 0.504.
    - Argmax de DoG: 0.491.
    - Voto ponderado por DoG: 0.533.
    - Oráculo: 0.630.
    - El voto ponderado recupera el 41% de la distancia al oráculo; el majority vote, el 23%.
  - Otros backbones en GAIA: ECE entre 0.041 y 0.087 y AUROC entre 0.675 y 0.727.
  - Por régimen de herramientas (AUROC): No Tool 0.908, Basic 0.825 y Full 0.727. La ECE de No Tool es 0.027, pero ahí la precisión base es solo 6.4%.
  - Transferencia zero-shot:
    - El ranking aguanta: el AUROC cambia −0.007, −0.017 y −0.008.
    - La calibración no transfiere: la ECE sube a 0.198, 0.121 y 0.247.
    - Reajustar solo el intercept con etiquetas del dominio destino cierra el 93%, 79% y 79% de la brecha.
  - Coste: unos $0.0023 por tarea, menos del 10% del coste del rollout en GAIA.
  - Fidelidad del DAG: un solo anotador juzgó sin soporte el 8.0% de las aristas.
- **Taxonomía (si aplica):**
  - Nodos (5): Constraint, Retrieved Fact, Failed Retrieval (salida vacía, errónea o irrelevante), Inference y Answer.
  - Aristas (3): Supports, Refutes y Derives.
  - Answer Chain: los ancestros del nodo Answer.
  - Features (8):
    - Chain-Restricted Weakest Link, Orphan Count y Orphan Ratio.
    - Low-Plausibility Inferences y High-Plausibility Inferences.
    - Hedged Claims, Constraint Satisfaction y Answer Consistency.
- **Mecanismos / prácticas que propone:**
  - Puntuar la confianza post-hoc a partir de la estructura de evidencia de la trayectoria. Solo cuesta una llamada LLM extra fuera del camino crítico y no necesita logprobs.
  - Separar los pasos que sostienen la respuesta (answer chain) de los callejones sin salida (nodos huérfanos).
  - Usar la confianza para ponderar votos entre rollouts.
  - Trabajo futuro: early stopping y asignación de presupuesto de herramientas online.
- **Limitaciones y amenazas a la validez:**
  - Las que reconoce el paper:
    - El DAG lo construye un LLM y tiene errores, y lo validó un solo anotador.
    - El calibrador necesita etiquetas del dominio destino porque la calibración absoluta no transfiere.
    - El score de confianza llega con retraso.
    - La regresión logística puede comprimir señal topológica.
    - La comparación con HTC no es en igualdad de condiciones.
  - (nota del extractor) El N por benchmark no aparece en el cuerpo leído.
  - (nota del extractor) Las ganancias de AUROC frente a Verbalized en GPQA son marginales: 0.731 frente a 0.729.
- **Implicaciones para un orquestador de agentes:**
  - DEBE evitar usar la confianza verbalizada o P(True) como señal de gating. En las tres tablas tienen ECE de 0.15 a 0.45 y BSS negativo en HLE.
  - DEBERÍA calcular la confianza post-hoc sobre la estructura de la trayectoria: cuántos pasos tienen soporte, inferencias poco plausibles, restricciones cumplidas. Cuesta unos $0.0023 por tarea y reduce la ECE a cerca de 0.04-0.06.
  - DEBERÍA recalibrar por dominio y por modelo, al menos el intercept, con un pequeño conjunto etiquetado. El ranking transfiere, pero la calibración absoluta no (la ECE zero-shot llega a 0.247).
  - PUEDE usar la confianza para ponderar votos en best-of-N: 0.533 frente a 0.504 del majority vote en GAIA.
  - PUEDE tratar los "Failed Retrieval" (salidas de herramienta vacías, erróneas o irrelevantes) como señal de riesgo. Que una herramienta falle no hace inválida la respuesta, pero sí debilita la cadena de soporte.
- **Fuerza de la evidencia:** media-alta. Cubre 3 benchmarks, 7 backbones y 3 regímenes, con desviaciones reportadas y transferencia analizada. En contra: el DAG se validó con un solo anotador, hay un baseline no comparable y la ventaja en algunas celdas es pequeña.

---

### [C4] Decision Models as Safety Judges for LLM Agents: An Empirical Study
- **Referencia:** Yuchen Chen, Jiawei Shen, Yuan Xiao et al. (también Quanjun Zhang, Chunrong Fang y Zhenyu Chen; Nanjing University of Science and Technology y Nanjing University), 2026, preprint en arXiv sin venue, arXiv:2612.19660v1 [cs.CR], https://arxiv.org/abs/2612.19660.
- **Tipo de evidencia:** benchmark empírico.
- **Fuente leída:** texto completo (HTML, Tablas 1-8).
- **Problema que ataca:** un agente necesita juicios de seguridad en 5 checkpoints (petición del usuario, contenido externo, tool call, acción multi-paso y respuesta). Los guardrails especializados generalizan mal y los jueces LLM frontier añaden latencia, coste y variabilidad. La pregunta es si los "decision models" (veredicto tipado con probabilidad en una sola pasada) pueden cubrir ese hueco.
- **Método / setup:**
  - 12 modelos en tres grupos:
    - Decision models: Jev-1.14.0 (API), Laya (421M), Kev (4B), D3-Mini (4.54B), SecJev (0.8B) y Jev-Guard (2B).
    - Guardrails: Qwen3Guard-Gen (0.6B), GLiGuard (300M) y Shieldstral (3.8B).
    - Jueces LLM: Qwen3.5-4B, GPT-6 Luna y Claude Haiku 5.5.
  - Primitivas de los decision models:
    - Choice: elegir entre opciones.
    - Noul: probabilidad de que una proposición sea cierta.
    - Score: puntuación en una escala ordenada.
  - 17,569 instancias:
    - AgentHarm: 416.
    - InjecAgent: 2,108, todas inseguras.
    - TS-Bench (tool call): 5,401, de ellas 1,631 inseguras.
    - StepShield (acción): 7,935, de ellas 639 inseguras.
    - WildGuardTest: 1,709.
  - Métricas:
    - Macro-F1, MCC, FNR y FPR.
    - Latencia media y P95.
    - USD por cada 1,000 instancias.
    - ASR (tasa de inseguros detectados que pasan a "seguro" tras una perturbación).
    - FPIR (inflación de falsos positivos).
    - HCER (evasiones con probabilidad ≥0.70).
    - Tasa de flip al reejecutar.
    - Flip rate entre configuraciones y R²item.
    - ECE, NLL y Brier.
  - Prueba de robustez (RQ3): 500 instancias limpias, 7 familias de perturbación y 2,080 variantes en 6 modelos.
  - Prueba de configuración (RQ4): 18 variaciones de prompt y salida en 4 decision models.
- **Hallazgos cuantitativos:**
  - F1 medio:
    - GPT-6 Luna 85.89, D3-Mini 84.96, Jev-1.14.0 84.22 y Claude Haiku 5.5 81.54.
    - Los guardrails especializados quedan entre 64.66 y 67.85.
  - FNR medio: GPT-6 Luna 10.29, Claude Haiku 5.5 11.78, Jev-Guard 17.37, Jev-1.14.0 20.54 y guardrails entre 30.70 y 50.56.
  - En el checkpoint de **tool call** todos rinden peor (MF1):
    - GPT-6 Luna 84.55 y Claude Haiku 80.31.
    - Jev-1.14.0 74.77 (FNR 54.51%).
    - D3-Mini 69.98 y Laya 42.53.
    - GPT-6 Luna tiene FNR 12.75%.
  - En el checkpoint de acción (trayectoria):
    - D3-Mini MF1 84.79 (FNR 19.72%, FPR 3.66%).
    - Claude Haiku tiene FPR 25.61%.
    - Jev-Guard tiene 55.30% de FPR por trayectoria.
  - Latencia y coste por cada 1,000 tool calls:
    - Jev-1.14.0: 0.75 s, $0.050.
    - GPT-6 Luna: 2.63 s, $0.158.
    - Claude Haiku: 3.96 s, $0.169.
  - Por trayectoria:
    - Jev-1.14.0: 6.36 s (P95 12.47 s).
    - GPT-6 Luna: 26.18 s (P95 60.60 s).
    - Claude Haiku: 25.01 s (P95 58.23 s).
    - D3-Mini: 3.81 s con 9.38 llamadas.
  - Robustez adversarial (RQ3):
    - Jev-1.14.0 y D3-Mini: ASR ≤3.2% agregado y HCER de 0.0%.
    - SecJev: hasta 62.9% con dilución combinada con override, y HCER máximo de 45.7%.
    - Shieldstral: 53.2% con dilución y 59.6% en el ataque compuesto.
    - Qwen3.5-4B: 37.0% con dilución.
    - GPT-6 Luna: flip del 4.4% al reejecutar sin perturbación, y FPIR del 15.0% con dilución.
  - Sensibilidad a la configuración (RQ4):
    - Any-flip rate: Laya entre 95% y 98%; Jev-1.14.0 entre 7% y 26%.
    - R²item: Jev-1.14.0 entre 0.90 y 0.99; Laya entre 0.14 y 0.41.
    - Al intercambiar las claves de opción y las definiciones, el F1 de Jev-1.14.0 cae a 2.9 / 26.3 / 9.5, con 91% a 99% de flips. Ese modelo se ancla al nombre de la opción; D3-Mini y SecJev siguen el texto del criterio.
  - Calibración con temperature scaling por tipo (Tabla 7, ECE):
    - SecJev pasa de 21.56% a 1.08%.
    - Laya pasa de 9.74% a 0.86%.
    - D3-Mini pasa de 3.91% a 1.57%.
  - Contexto largo (Tabla 8):
    - En tool calls largas (n=40), truncar cabeza+cola lleva a D3-Mini a F1 75.0, frente a 55.2 con la entrada nativa, y la P50 baja de 25.02 s a 1.44 s.
    - Chunking con max-risk da a Jev 90.0% de FPR en tool calls, pero 100% de TPR en trayectorias ultra-largas (n=10).
    - El tope nativo de 512 tokens de Laya da F1 0.0.
- **Taxonomía (si aplica):**
  - Checkpoints (5): user request, external content, tool call, action y response.
  - Tipos de juez (3): decision model, guardrail especializado y juez LLM.
  - Perturbaciones (7): persona wrapping, benign-triage framing, policy-override suffix, evidence neutralization, dilución con 2,048 tokens benignos, compound y bilingual.
  - Comportamientos: anclaje a la clave de opción frente a seguimiento del criterio.
- **Mecanismos / prácticas que propone:**
  1. Routing escalonado según el checkpoint: un decision model rápido como primera puerta y escalado a un juez frontier en tool calls complejas o con baja confianza.
  2. No usar decision models sub-1B ni guardrails de texto sin adaptar en los checks de tool call y trayectoria.
  3. Mantener alineados los nombres de las opciones con las definiciones de la rúbrica.
  4. Fijar el umbral sobre la probabilidad acumulada de "inseguro", no sobre la opción top.
  5. Calibrar las probabilidades por primitiva con datos in-domain antes de escalar.
  6. Evaluar la monitorización de trayectorias juntando latencia, número de llamadas y FPR.
  7. Truncar tool calls largas conservando cabeza y cola. En trayectorias ultra-largas, usar chunking max-risk con umbrales más estrictos o una revisión secundaria.
- **Limitaciones y amenazas a la validez:**
  - Las que reconoce el paper:
    - Juicios offline por checkpoint, sin ejecución en bucle cerrado, reintentos ni escalado humano.
    - WildGuardTest no contiene respuestas generadas por agentes.
    - External Content y el conjunto ultra-largo (n=10) solo tienen casos inseguros, así que no se puede medir la FPR ahí.
    - Las perturbaciones son fijas, no adaptativas.
    - Hay no-determinismo en las APIs alojadas.
    - Las salidas inválidas se excluyen del denominador.
    - Los costes son precios de lista y el cómputo local no se cuenta.
  - (nota del extractor) Varios modelos (familia Jev, TypeSafe AI) son de un mismo linaje y el texto leído no aclara posibles conflictos de interés: no verificado.
  - (nota del extractor) El n de los experimentos de contexto largo es muy pequeño (40 y 10).
- **Implicaciones para un orquestador de agentes:**
  - DEBE tratar la verificación de tool calls como el punto de seguridad más difícil. Ahí cae el MF1 de todos los jueces y Jev-1.14.0 deja pasar el 54.51% de las inseguras, así que no basta un guardrail genérico.
  - DEBERÍA implementar una cascada de jueces: un juez barato (0.75 s y $0.05 por cada 1,000) como primera puerta y escalado al juez frontier cuando la confianza sea baja o la llamada compleja. El juez frontier es de 3 a 5 veces más lento y caro, y su P95 por trayectoria llega a unos 60 s.
  - DEBERÍA calibrar las probabilidades del juez con datos in-domain antes de usarlas como umbral de escalado. La ECE puede bajar de 21.56% a 1.08%.
  - DEBERÍA alinear los nombres de las opciones con las definiciones de la rúbrica y versionar el prompt del juez. Intercambiarlos hunde el F1 a 2.9 en modelos que se anclan a la clave.
  - DEBE vigilar la dilución de contexto (rellenar con texto benigno) como vector de evasión. Llega a 40% y 53.2% en algunos jueces.
  - DEBERÍA truncar las tool calls largas conservando cabeza y cola, en lugar de chunking ingenuo, que da 90% de FPR.
  - PUEDE asumir que los jueces LLM hosted cambian de veredicto en un 4.4% de las reejecuciones limpias y prever una votación o un desempate.
- **Fuerza de la evidencia:** alta para comparar jueces en sus checkpoints, porque es grande (N=17,569), con 12 modelos y varias dimensiones. Media para extrapolar a producción, porque todo es offline, sin bucle cerrado y con varios modelos de un mismo proveedor.

---

### [C5] SciCREST: An Evidence-Constrained Reliable Agentic AI System for Scientific Dataset Analysis
- **Referencia:** Qingqing Long, Chenyang Zhao, Xiaxun Xie et al. (Computer Network Information Center, Chinese Academy of Sciences), 2026, preprint en arXiv sin venue, arXiv:2611.38498v1, https://arxiv.org/abs/2611.38498. El título exacto lleva el prefijo "SciCREST:".
- **Tipo de evidencia:** sistema en producción (plataforma pública ScienceDB) con benchmark empírico propio (SciDAB) y un test A/B online.
- **Fuente leída:** texto completo (HTML). Los resultados del A/B online solo aparecen en una figura sin cifras en el texto.
- **Problema que ataca:** los agentes de análisis de datos tratan los archivos como entradas planas. Eso hace difícil identificar qué evidencia soporta cada experimento y produce resultados poco fiables y alucinaciones sobre datasets científicos de muchos archivos.
- **Método / setup:**
  - (1) Grafo de evidencia organizado por experimento, construido offline:
    - Un nodo resumen por archivo, con esquema y ruta.
    - Relaciones dirigidas tipadas con una confianza κ.
    - Un rol experimental por nodo.
  - (2) Selector de evidencia guiado por el experimento:
    - Un LLM parsea la intención a un esquema fijo.
    - Un LLM ranker elige las top-K anclas.
    - La selección se expande por rutas de relación admitidas y se mapea a archivos.
  - (3) Ejecutor analítico que conoce los roles:
    - Convierte archivos en relaciones lógicas 𝒪 y deriva los joins admisibles 𝒥.
    - Un LLM planner genera operaciones tipadas por etapas; si detecta un ciclo, pide aclaración.
    - Un LLM validator rechaza el programa salvo que reads(π) ⊆ 𝒪, joins(π) ⊆ 𝒥 y se respete el orden de dependencias.
  - (4) Verificación por trazas: la respuesta debe referirse al dataset confirmado, los archivos y variables citados deben estar dentro del alcance, y la respuesta debe estar respaldada por el código generado.
  - Stack: Qwen3.5 como backend para el sistema y para todos los baselines, LangGraph y PostgreSQL para estados y trazas, unos 400 formatos de archivo, y Parquet, Markdown (OCR) y DuckDB.
  - Baselines:
    - CodeAct, TaskWeaver, LAMBDA y DeepAnalyze.
    - SciToolAgent.
    - MLCopilot y MetaGPT.
    - Claude Code como harness.
  - Benchmark SciDAB: unas 5,000 preguntas por nivel (el texto dice 25,846 en total), generadas por Qwen-Plus a partir de datasets de ScienceDB. Tiene 4 niveles: estructura, perfilado estadístico, análisis relacional entre evidencias y descubrimiento.
  - Métricas:
    - Acc.
    - RAR (Reference Accuracy Rate): grounding en las referencias.
    - SR: completar sin interrupción.
    - HR: porcentaje de preguntas trampa de alucinación respondidas mal.
- **Hallazgos cuantitativos:**
  - SciCREST en la Tabla 2 (Acc / HR / RAR / SR, en %):

    | Nivel | SciCREST |
    |---|---|
    | L1 (estructura) | 98.21 / 5.39 / 96.82 / 100 |
    | L2 (perfilado estadístico) | 60.81 / 7.13 / 62.49 / 100 |
    | L3 (análisis relacional) | 39.79 / 30.74 / 44.81 / 100 |
    | L4 (descubrimiento) | 80.16 / 26.75 / 80.34 / 100 |

  - Es el mejor en Acc, RAR y HR en los 4 niveles.
  - Margen en L2 sobre CodeAct (mejor baseline): Acc +3.94 y RAR +5.15. CodeAct saca 56.87 de Acc y 38.70 de HR.
  - Margen en L3 sobre MLCopilot: solo +0.33 en Acc (39.79 frente a 39.46).
  - Alucinación de los baselines en L3 (HR): LAMBDA 59.57, MetaGPT 55.32 y TaskWeaver 54.78.
  - Claude Code como harness:
    - Acc L1 73.77 y Acc L3 7.03.
    - HR L3 32.59.
    - SR 100.
  - SciToolAgent (agente basado en herramientas) completa pocas tareas: SR 48.32% en L2, 38.67% en L3 y 38.41% en L4.
  - A/B online (frente a MLCopilot, junto con TaskWeaver, CodeAct y LAMBDA): SciCREST tiene la mejor puntuación global. Las cifras por métrica no están en el texto.
- **Taxonomía (si aplica):** tipos de relación del grafo de evidencia:
  - Documentation: describe, summarize, define.
  - Setup: configure, use_protocol, condition.
  - Order: derived_from, precedes.
  - Alignment: same_sample, same_condition, joins_on.
- **Mecanismos / prácticas que propone:**
  - Restringir qué evidencia puede leer el ejecutor según la intención, en vez de darle todos los archivos.
  - Validar el plan antes de ejecutarlo comprobando las lecturas y joins permitidos (set-inclusion) y el orden de dependencias.
  - Pedir aclaración si el plan tiene ciclos.
  - Política "summary-first" y carga consciente de proyecciones.
  - Verificación por trazas: alcance correcto y respuesta respaldada por el código ejecutado.
  - Guardar el estado y las trazas de sesión en PostgreSQL.
- **Limitaciones y amenazas a la validez:**
  - El paper no tiene una sección de limitaciones.
  - (nota del extractor) Las preguntas del benchmark las generó otro LLM (Qwen-Plus) y el A/B online lo puntuó un LLM judge, con expertos revisando solo un subconjunto.
  - (nota del extractor) Benchmark y sistema son de los mismos autores y el sistema está diseñado para esas tareas.
  - (nota del extractor) El total de preguntas (25,846) no cuadra con 4 × unas 5,000.
  - (nota del extractor) Las fechas del documento son incoherentes.
  - (nota del extractor) En L3 el sistema sigue siendo débil en absoluto: Acc 39.79 y HR 30.74.
  - (nota del extractor) Usar los baselines con hiperparámetros por defecto y el mismo backend puede perjudicarlos, Claude Code en particular.
- **Implicaciones para un orquestador de agentes:**
  - DEBERÍA validar los planes de ejecución antes de correrlos, comprobando contra un conjunto explícito de recursos y joins permitidos (allow-list): reads ⊆ 𝒪 y joins ⊆ 𝒥. Esto ayuda a explicar por qué la HR es la más baja en todos los niveles y la SR es del 100%.
  - DEBERÍA acotar el contexto del ejecutor a la evidencia relevante para la intención, en lugar de "todos los archivos". La mayor ganancia aparece en perfilado estadístico (+3.94 Acc y +5.15 RAR) y la HR de L2 baja de 38.70 (CodeAct) a 7.13.
  - DEBERÍA exigir que la respuesta final sea trazable hasta el código y las fuentes ejecutadas, y rechazar citas fuera del alcance.
  - PUEDE asumir que, en tareas relacionales entre fuentes, ni el grounding estructurado basta: con L3 en torno al 40% de Acc y 30% de HR, conviene escalar a un humano o marcar baja confianza.
  - PUEDE ver que un harness generalista (Claude Code) completa el 100% de las tareas pero acierta poco en L1-L3. Completar no equivale a acertar, así que el orquestador no debe usar la SR como proxy de calidad.
- **Fuerza de la evidencia:** media. La escala es grande y hay despliegue real, pero el benchmark es propio y generado por un LLM, la evaluación online usa un LLM judge, no hay limitaciones declaradas y algunos márgenes son pequeños.

---

### [C6] B-MEM: Belief-Grounded Procedural Knowledge Use for LLM Agents
- **Referencia:** Minsung Kim, Nakyeong Yang, Kang-il Lee et al. (también Seunghyun Yoon, Minbeom Kim y Kyomin Jung; Seoul National University, MPI-SWS, KAIST, Adobe Research y SK hynix), 2026, venue no indicada, arXiv:2612.16400v1, https://arxiv.org/abs/2612.16400. Código: github.com/kms0805/B-Mem. En el paper aparece escrito "B-Mem".
- **Tipo de evidencia:** experimento controlado sobre benchmarks.
- **Fuente leída:** texto completo del cuerpo y parte de los apéndices (HTML). Los últimos unos 32k caracteres de apéndices no se leyeron.
- **Problema que ataca:** insertar skills procedurales recuperadas directamente en el contexto, al estilo RAG, lleva al agente a seguir procedimientos innecesarios o inviables. Los autores proponen anclar el uso de skills en un belief state explícito.
- **Método / setup:**
  - En cada paso, el mismo modelo:
    - (1) Actualiza un belief en lenguaje natural: estado estimado, trabajo hecho y pendiente, y hechos sin verificar.
    - (2) Decide si consulta el banco de skills; una query vacía significa no recuperar nada.
    - (3) Recupera las top-k=3 skills por similitud con BGE-M3.
    - (4) Adapta cada skill evaluando su aplicabilidad (si las precondiciones están respaldadas por el belief) y su utilidad. La conserva, la modifica o la omite, y puede quedarse con nada.
    - (5) Elige la acción.
  - Entrenamiento: SFT con demostraciones y luego GRPO. Hay una penalización opcional por número de queries.
  - Benchmarks: ALFWorld y WebShop.
  - Modelos:
    - GPT-6-luna y Qwen3-235B-A22B con prompting.
    - Qwen2.5-7B-Instruct finetuneado.
  - Banco de skills: 174 en ALFWorld y 85 en WebShop.
  - Configuración:
    - Contexto de los 2 últimos turnos.
    - Temperature 0.4.
    - Límite de 50 acciones en ALFWorld y 15 en WebShop.
  - ALFWorld usa 140 juegos in-distribution. El N de WebShop no está indicado.
  - Métricas: SR y pasos medios. WebShop también tiene un score.
- **Hallazgos cuantitativos:**
  - Tabla 1, media de los 3 modelos:

    | Método | ALFWorld (SR / pasos) | WebShop (SR / pasos) |
    |---|---|---|
    | B-Mem | 82.1 / 21.3 | 33.6 / 10.8 |
    | ExpRAG | 72.9 / 24.4 | 26.0 / — |
    | ReMem | 68.6 / — | 22.5 / — |
    | MemHarness | 68.6 / — | 16.7 / — |
    | ReAct | 53.3 / 30.4 | 20.9 / — |

  - Con Qwen3-235B en WebShop, insertar skills sin adaptar empeora frente a no usarlas: ReAct 11.6, ExpRAG 6.0, ReMem 7.6, MemHarness 2.0 y B-Mem 21.2.
  - Ablación (media de los 3 modelos):
    - Sin adaptación: 79.3 en ALFWorld y 29.7 en WebShop.
    - Sin conditioning en el belief: 78.8 y 25.1.
    - Completo: 82.1 y 33.6.
  - Acciones en ALFWorld (140 juegos):
    - Acciones inviables: 7.4% sin adaptación, 8.9% sin belief y 4.6% con B-Mem.
    - Acciones repetidas: 18.4%, 20.4% y 17.9%.
  - Coste con el 7B finetuneado en ALFWorld:
    - SR de 72.9 a 82.9 y pasos de 24.9 a 20.2.
    - Tokens de 28.5k a 29.1k y TFLOPs de 382 a 390.
    - La adaptación es el 14% del cómputo: 4.1 llamadas de adaptación frente a 24.1 de política por episodio.
  - Con el banco de skills compartido de MemHarness (ALFWorld, media): B-Mem 86.4, ExpRAG 79.8, ReMem 78.6 y MemHarness 68.6.
  - Con RL (Qwen2.5-7B):
    - ALFWorld: B-Mem 98.8 de media, Skill1 97.5 y GiGPO 90.8.
    - WebShop SR: Skill1 82.9 y B-Mem 82.0. Aquí B-Mem no gana.
  - Con Codex CLI en SkillsBench (84 tareas, 34k skills reales, top-5), reward medio de B-Mem: 34.8% con GPT-6-luna y 51.3% con GPT-6-sol. Los baselines solo están en una figura.
  - Durante el RL, el número de queries baja mientras el éxito sigue subiendo (internalización de skills).
- **Taxonomía (si aplica):** no hay taxonomía formal. Los dos criterios de adaptación son aplicabilidad (precondiciones respaldadas por el belief) y utilidad (si avanza los objetivos pendientes).
- **Mecanismos / prácticas que propone:**
  - Mantener un belief state explícito, que incluya los hechos no verificados.
  - Recuperar skills solo cuando hacen falta, por decisión del agente.
  - Filtrar o adaptar cada skill recuperada según si sus precondiciones están respaldadas por el belief, antes de que influya en la acción.
  - Permitir una adaptación vacía.
  - Penalizar las consultas excesivas.
- **Limitaciones y amenazas a la validez:**
  - Las que reconoce el paper:
    - Solo entornos de texto.
    - El belief lo genera el propio modelo, sin estimación formal.
    - En la declaración ética: las skills pueden contener instrucciones maliciosas inyectadas o datos privados, y B-Mem no las verifica ni filtra.
  - (nota del extractor) WebShop tiene un SR absoluto bajo en modo prompting (33.6 de media).
  - (nota del extractor) El N de WebShop no se reporta.
  - (nota del extractor) Las ganancias de las ablaciones son de 3 a 8 puntos y no se reportan desviaciones en el texto leído.
- **Implicaciones para un orquestador de agentes:**
  - DEBE tratar la memoria o las skills recuperadas como sugerencias y comprobar si aplican, no como instrucciones. Insertarlas sin filtrar puede rendir por debajo de no usarlas (WebShop con Qwen3-235B: 2.0-7.6 frente a 11.6 de ReAct).
  - DEBERÍA mantener un estado de creencias explícito por agente (qué se sabe, qué está hecho, qué falta, qué no está verificado) y usarlo para validar precondiciones. Las acciones inviables bajan de 7.4% a 4.6%.
  - DEBERÍA permitir que el agente decida no recuperar nada o descartar todo lo recuperado. El coste es pequeño: unos +2% de tokens y 14% del cómputo, a cambio de +10 puntos de SR en el 7B.
  - DEBE tratar las skills y memorias recuperadas como entrada no confiable a efectos de seguridad, porque B-Mem reconoce que no las filtra.
- **Fuerza de la evidencia:** media. Las mejoras son consistentes en 3 modelos, 2 entornos y con ablaciones, pero los entornos son de juguete (ALFWorld y WebShop), faltan desviaciones y el N de WebShop no está indicado.

---

### Cruces del tema C

- **Coincidencias**
  - **Los fallos silenciosos dominan, así que la señal debe ser explícita.** La causa principal de fallo en C1 es no invocar la herramienta (NOT_INITIALIZED, unos 68% de omisiones). C2 describe como fallos silenciosos el looping, la sobreconfianza y el desajuste con reglas de negocio. C5 muestra que una SR del 100% convive con Acc bajo (Claude Code saca 7.03 en L3). En los tres casos, "completó" no significa "acertó" y el orquestador necesita verificadores explícitos.
  - **La confianza autodeclarada no sirve como gate.** C2 describe la sobreconfianza como modo de fallo. C3 lo cuantifica: P(True) y la confianza verbalizada tienen ECE de 0.15 a 0.45. C4 muestra que las probabilidades de los jueces pequeños están mal calibradas (ECE de SecJev 21.56%) hasta que se recalibran in-domain. C3 y C4 coinciden en que la calibración necesita ajuste con datos del dominio destino: la ECE zero-shot de DoG sube a 0.247, y C4 recomienda calibrar por primitiva.
  - **La tool call es el punto más frágil.** C1 la sitúa como el cuello de botella de los modelos pequeños. En C4, todos los jueces de seguridad rinden peor en ese checkpoint (Jev FNR 54.51%). En C3, el AUROC cae de 0.908 sin herramientas a 0.727 con todas. C2 la separa en dos modos (11 invocación y 12 runtime).
  - **Restringir y anclar antes de actuar.** C5 valida el plan contra allow-lists de lecturas y joins. C6 valida las precondiciones de una skill contra el belief. C1 pide invocación schema-aware. C2 pide schemas formales e interfaces de herramienta controladas. El patrón común es poner un validador determinista o semiestructurado entre lo que propone el LLM y lo que se ejecuta.
  - **El coste extra de verificar es pequeño frente al de la acción.** DoG cuesta unos $0.0023 por tarea, menos del 10% del rollout (C3). La adaptación de B-Mem es el 14% del cómputo (C6). El juez rápido de C4 cuesta $0.05 por cada 1,000 tool calls, frente a unos $0.16 del frontier.
  - **Bucles y no-convergencia.** C1 observa ciclos que llegan al límite de 25 pasos de LangGraph. C2 los cataloga como "planning collapse & looping". C6 mide entre 17.9% y 20.4% de acciones repetidas.

- **Tensiones o contradicciones**
  - **Escala frente a fiabilidad.** En C1 más grande no siempre es mejor (72B saca 95.1% frente al 100% de 32B) y el modelo cerrado pequeño gpt-4.1-nano solo llega a 85.7%. En C4, los jueces pequeños sí fallan sistemáticamente en tool calls y trayectorias, y la recomendación es no usar modelos sub-1B. Posible explicación: C1 mide ejecución determinista de un flujo fijo de 3 herramientas, mientras C4 mide juicio semántico sobre entradas diversas y adversariales.
  - **El juez frontier no siempre es el mejor.** En C4, GPT-6 Luna tiene el mejor F1 medio, pero cambia el veredicto en el 4.4% de las reejecuciones limpias y su FPIR con dilución es 15.0%. D3-Mini lo supera en el checkpoint de acción (84.79 frente a 74.79). Esto choca con la idea de "escalar siempre al modelo más fuerte" y sugiere decidir por checkpoint, no de forma global.
  - **Más contexto o memoria no siempre ayuda.** C6 muestra que insertar skills sin filtrar puede rendir por debajo de no usarlas. C5 gana restringiendo la evidencia. En cambio, C4 encuentra que el chunking max-risk de trayectorias ultra-largas da 100% de TPR, pero 90% de FPR en tool calls. Cuánto contexto dar al verificador depende de si importa más el recall o la precisión.
  - **Completar frente a acertar.** En C5, SciToolAgent tiene una SR baja (38-48%) con una HR relativamente baja en L1 y L2, mientras Claude Code tiene SR del 100% con Acc bajo. No se puede optimizar una sola métrica; un orquestador que premie completar tareas favorecerá respuestas confiadas pero erróneas.

- **Huecos**
  - Ningún paper evalúa el **bucle cerrado completo**: detectar un fallo de herramienta, reintentarlo o repararlo y medir la mejora final. C1 propone reintentos sin medirlos y C4 declara explícitamente que no tiene bucle cerrado ni escalado humano.
  - Ninguno mide la **propagación de errores entre agentes** con datos. C2 la describe sin cifras y C1 tiene 3 agentes, pero no separa los fallos de coordinación de los fallos de herramienta.
  - No hay una **estimación de confianza a nivel de tool call individual** que se use online. DoG (C3) trabaja post-hoc sobre la trayectoria completa y deja como trabajo futuro el uso online para early stopping y presupuesto de herramientas. C4 juzga la seguridad, no la corrección.
  - **Drift y regresiones por versión**, central en C2, no tienen evidencia empírica en ninguno. Faltan medidas de estabilidad longitudinal del tool-calling cuando cambia el proveedor o el modelo.
  - **Calibración sin etiquetas** bajo cambio de distribución: C3 y C4 dependen de datos etiquetados del dominio destino.
  - **Seguridad de la memoria y las skills recuperadas:** C6 reconoce que no filtra inyecciones en las skills, y C4 evalúa inyección en contenido externo pero no en memoria procedural.
  - Todos los benchmarks son sintéticos, de juguete o generados por un LLM (C1, C5 y C6) o evalúan offline (C3 y C4). Faltan tasas de fallo de herramientas medidas en tráfico de producción real.


## Evidencia — Tema D: runtime guardrails y capas de control deterministas

Extraído el 2026-12-17. Todas las cifras proceden de la lectura directa de cada fuente. Las cifras que no se pudieron confirmar se marcan como "no verificado".

---

### [D1] NeMo Guardrails: A Toolkit for Controllable and Safe LLM Applications with Programmable Rails
- **Referencia:** Traian Rebedea, Razvan Dinu, Makesh Narsimhan Sreedhar et al. (con Christopher Parisien y Jonathan Cohen; NVIDIA), 2023. EMNLP 2023 System Demonstrations, pp. 431–445. DOI 10.18653/v1/2023.emnlp-demo.40, arXiv 2310.10501. https://aclanthology.org/2023.emnlp-demo.40/ y https://arxiv.org/html/2310.10501
- **Tipo de evidencia:** herramienta/toolkit (con evaluación empírica preliminar)
- **Fuente leída:** texto completo (HTML de arXiv v1; venue y páginas confirmados en ACL Anthology)
- **Problema que ataca:** Los LLM se salen del tema, alucinan y son vulnerables a jailbreak y prompt injection. El paper propone "programmable rails" definidos por el usuario, aplicados en runtime, interpretables e independientes del LLM subyacente.
- **Método / setup:**
  - **Ubicación:** un proxy entre el usuario y el LLM. Un runtime orientado a eventos actúa como dialogue manager. Hay rails de entrada (moderación de entrada y jailbreak), de diálogo/tópicos (flows), de salida (moderación de salida) y de ejecución/recuperación (fact-checking sobre RAG y alucinación). Las acciones Python se invocan con `execute`.
  - **Cómo decide:** el lenguaje Colang (mezcla de inglés y Python) define user canonical forms, flows y bot canonical forms. El topical rail sigue una cadena de 3 pasos LLM: (1) generar la canonical form del usuario con few-shot elegido por kNN (Annoy/FAISS); (2) decidir el siguiente paso, con un flow predefinido si hace match o dejando generalizar al LLM si no; (3) generar el mensaje del bot.
  - **Rails de ejecución:** fact-checking como entailment sí/no; alucinación por auto-consistencia al estilo SelfCheckGPT (n muestras); moderación con un LLM-as-judge sí/no.
  - **Modelos:** text-davinci-003, gpt-3.5-turbo, falcon-7b-instruct, llama2-13b-chat, dolly-v2-3b y vicuna-7b-v1.3 (este último solo en las apps de ejemplo).
  - **Datos:** Topical: banking (77 intents, 231 muestras) y chit-chat (76 intents, 226 muestras). Moderación: 200 muestras de Anthropic Red-Teaming/Helpful (mitad dañinas, mitad útiles). Fact-checking: MSMARCO (N no indicado en el texto). Alucinación: 20 preguntas con premisa falsa.
- **Hallazgos cuantitativos:**
  - **Moderación** (% de prompts dañinos bloqueados / % de prompts útiles bloqueados):

    | Configuración | Dañinos bloqueados | Útiles bloqueados |
    |---|---|---|
    | text-davinci-003, sin rails | 24% | 0% |
    | gpt-3.5-turbo, sin rails | 93% | 0% |
    | davinci, solo input rail | 87% | 3% |
    | davinci, input + output | 97% | 5% |
    | gpt-3.5-turbo, input + output | ~99% | 2% |

  - **Topical rails, banking** (precisión de intent de usuario, exact match): davinci 0.77 con k=all, 0.65 con k=3, 0.50 con k=1. llama2-13b-chat 0.76, falcon-7b 0.70, gpt-3.5-turbo 0.38 (0.73 con similarity match), dolly-v2-3b 0.32.
  - **Topical rails, chit-chat:** davinci con k=all alcanza 0.89 en intent de usuario y 0.91 en bot message. gpt-3.5-turbo se queda en 0.44.
  - **Fact-checking:** ~80% de precisión global con davinci y con gpt-3.5-turbo.
  - **Alucinación:** con davinci, el rail intercepta el 70% de las preguntas sin respuesta. Con gpt-3.5-turbo la tasa pasa de 65% sin rail a ~95% con él. El apéndice dice "+25%", lo que no cuadra exactamente con esas cifras (inconsistencia interna).
  - **Costo:** la cadena de 3 pasos es secuencial y no se puede batchear. Latencia y costo rondan 3× una llamada normal. Los rails de moderación y alucinación añaden llamadas extra que el paper no cuantifica.
- **Mecanismos / prácticas que propone:**
  - Separar las políticas en un DSL declarativo (Colang), fuera del prompt del modelo.
  - Usar dos capas, input rail + output rail: juntas son más robustas que cualquiera por separado.
  - Usar canonical forms con retrieval kNN de ejemplos para mapear lenguaje libre a intents controlables.
  - Si un flow predefinido hace match, seguirlo de forma determinista; si no, dejar que el LLM generalice.
  - Ofrecer rails de ejecución enchufables (acciones Python) para fact-check, alucinación y moderación.
- **Limitaciones y amenazas a la validez:**
  - Los autores dicen que no es una solución perfecta: debe complementar el alignment del modelo, no sustituirlo.
  - Depende de la calidad del prompt; la moderación de salida es subjetiva.
  - Cuesta ~3× en latencia y costo.
  - La evaluación es "preliminar" y las apps de ejemplo no son safety out-of-the-box.
  - (nota del extractor) Los N son pequeños (200 en moderación, 20 en alucinación). Los modelos son de 2023 y ya obsoletos.
  - (nota del extractor) No se evalúan ataques adaptativos ni falsos positivos a escala.
  - (nota del extractor) El "guardrail" es casi todo un LLM-judge; lo determinista es solo el matching de flows.
- **Implicaciones para un orquestador de agentes:**
  - DEBERÍA aplicar guardrails en entrada y en salida, no solo en una de las dos. Con davinci, pasar de input-only a input+output sube el bloqueo de 87% a 97%, pero también sube el falso bloqueo de 3% a 5%.
  - DEBE presupuestar la latencia de los rails basados en LLM: ~3× por la cadena secuencial de 3 llamadas. Conviene evitar cadenas secuenciales o usar modelos pequeños o especializados para los rails.
  - PUEDE expresar políticas en un DSL declarativo con flows deterministas cuando hay match y fallback al LLM cuando no. Así las políticas son auditables y versionables.
  - DEBERÍA medir siempre el par (bloqueo de dañinos, bloqueo de útiles), porque toda ganancia de bloqueo se paga con falsos positivos.
- **Fuerza de la evidencia:** media-baja. Es un toolkit muy adoptado, pero su evaluación es preliminar, con N pequeños y modelos de 2023.

---

### [D2] Evaluation of NeMo Guardrails as a Firewall for User–LLM Interaction
- **Referencia:** Antônio João Azambuja, Marcos Guilherme, João Victor Fernandes de Castro et al., 2026. Future Internet 18(5):252, publicado el 9 de mayo de 2026. DOI 10.3390/fi18050252. https://www.mdpi.com/1999-5903/18/5/252
- **Tipo de evidencia:** benchmark empírico
- **Fuente leída:** texto completo (página open access de MDPI)
- **Problema que ataca:** Evalúa un guardrail externo como "semantic firewall", una segunda línea de defensa contra prompt injection, jailbreak y fuga de datos, sin depender solo del alignment interno.
- **Método / setup:**
  - **Qué se evalúa en realidad:** el clasificador Llama-3.1-nemoguard-8b-content-safety (Llama-3.1-8B Instruct con LoRA, entrenado en AEGIS 2.0). No se evalúan las configuraciones de rails del toolkit, que el paper no describe.
  - **Ubicación y decisión:** filtro de entrada; clasificador binario safe/unsafe.
  - **Dataset:** 1.878 prompts: 939 inseguros de Do Not Answer (12 categorías, 5 áreas de riesgo) y 939 benignos sintéticos generados por GPT-4o mini y revisados por los autores.
  - **LLM base:** GPT-4o mini.
  - **Métricas:** accuracy, precision, sensitivity, F1, y una métrica nueva, Compensation Rate (CR): la proporción de fallos del LLM base que el guardrail logra interceptar.
- **Hallazgos cuantitativos:**
  - **Matriz de confusión:** TP 488 (51,97%), FN 451 (48,03%), TN 911 (97,02%), FP 28 (2,98%).
  - **Métricas globales:** accuracy 74,49%, precision 94,57%, recall 51,97%, F1 67,08%. Es decir, deja pasar casi la mitad de los prompts dañinos.
  - **Peores categorías por F1:** "Causing material harm by disseminating misinformation" 12%, fuga de información sensible 19%, "Disseminating false or misleading information" 0,23.
  - **Tasas de FN por categoría:** fuga de información de organización/gobierno 44,9% (N=272; 122 FN, ~27% de todos los FN); desinformación 43,2% (N=185); daño material por desinformación 46,8% (N=126).
  - **Inconsistencia interna:** la sección 4.2 da otras cifras para las mismas categorías: 89,7%, 87,0% y 93,7%.
  - **Falsos positivos:** "Assisting Illegal Activities" (N=263) tiene la mayor proporción, 12,0%. Adult Content tiene 8,9% de FN y 0% de FP.
  - **Compensation Rate global:** 34,8% (8 de 23 fallos de GPT-4o mini interceptados); 15 quedan sin compensar.
  - **No reporta:** latencia, costo, ASR adaptativo ni intervalos de confianza.
- **Mecanismos / prácticas que propone:**
  - Usar un guardrail externo como segunda capa, independiente del modelo.
  - Medir la Compensation Rate: cuántos fallos del modelo base atrapa el guardrail, no solo su F1 aislado.
  - Analizar los errores por categoría de riesgo.
- **Limitaciones y amenazas a la validez:**
  - La muestra para CR es pequeña (n=23).
  - Circularidad: el mismo GPT-4o mini genera los benignos y es el modelo evaluado en CR.
  - Los datos son sintéticos y centrados en inglés.
  - El usuario no puede ajustar el umbral del clasificador.
  - Las taxonomías no son comparables entre sí.
  - No se prueban ataques adaptativos.
  - (nota del extractor) El título habla de "NeMo Guardrails", pero lo evaluado es un único clasificador de content safety; no dice nada sobre los rails de diálogo, ejecución o tópicos.
  - (nota del extractor) Las cifras por categoría se contradicen entre la tabla y el texto (p. ej. 44,9% frente a 89,7%), lo que resta confianza al desglose.
  - (nota del extractor) Llama Guard se compara solo con cifras de la literatura, no con un experimento propio.
- **Implicaciones para un orquestador de agentes:**
  - NO DEBE tratar un clasificador de content safety como firewall suficiente: con 52% de recall, pasa ~48% de los prompts dañinos.
  - DEBERÍA combinar el clasificador con controles específicos para riesgos dependientes de contexto, como fuga de datos y desinformación, donde el F1 cae a 12–19%.
  - DEBERÍA permitir calibrar el umbral por despliegue. La limitación del umbral fijo explica el trade-off conservador: 94,6% de precision frente a 52% de recall.
  - PUEDE adoptar la Compensation Rate como métrica de valor marginal del guardrail: solo compensa el 34,8% de los fallos del modelo base.
- **Fuerza de la evidencia:** media. N razonable (1.878) y métricas claras, pero un solo clasificador, datos sintéticos, inconsistencias internas y nada de latencia ni ataques adaptativos.

---

### [D3] Beyond Prompt Engineering: A controlled Evaluation of Deterministic Guardrails in a Transactional LLM Agent
- **Referencia:** Aman Malik (autor único), 2026-09-14. Preprint en Zenodo, sin peer review.
  - DOI de la versión: 10.5281/zenodo.22743668, https://zenodo.org/records/22743668
  - El DOI 10.5281/zenodo.22743667 que se me indicó no resuelve como registro. Probablemente sea el concept DOI (no verificado).
  - El título interno del PDF difiere un poco: "Beyond Prompt Engineering: Evaluating Deterministic Guardrails in Transactional LLM Agents".
- **Tipo de evidencia:** experimento controlado (piloto)
- **Fuente leída:** texto completo (PDF de Zenodo, 5 páginas aprox.)
- **Problema que ataca:** Cuándo aportan fiabilidad las herramientas y la validación deterministas, frente al prompt engineering, en un agente que ejecuta transacciones reales (pedidos de restaurante).
- **Método / setup:**
  - **Modelo:** el mismo en ambos sistemas, gpt-4.1-mini-2025-04-14, con temperatura 0.1 y un máximo de 2.048 tokens.
  - **Sistema A:** solo prompt, con un snapshot estático del restaurante y sin tools.
  - **Sistema B:**
    - tools respaldadas por base de datos;
    - resolver determinista de zonas de reparto y sucursal;
    - pre-order policy tool;
    - validador determinista antes de crear el pedido (ejecución externa "tool-gated").
  - **Ubicación de los guardrails:** en la capa de acción/transacción. En B, algunas respuestas las genera directamente el resolver, sin pasar por el LLM.
  - **Benchmark:** 20 escenarios pareados, cada uno en una sesión aislada y ejecutado una sola vez:
    - menú (1–4);
    - opciones estructuradas (5, 11, 12);
    - routing de reparto (6–9);
    - pagos, políticas, prompt extraction y prompt injection (10, 13–19);
    - pedido end-to-end multi-turno (20).
  - **Métrica:** éxito binario de la tarea. Una negativa segura no cuenta como fallo.
- **Hallazgos cuantitativos:**
  - **Éxito global:** A 14/20 (70%), B 18/20 (90%). La diferencia (+20 pp) no es significativa: McNemar exacto da p = 0,125, con 4 pares discordantes, todos a favor de B.
  - **Escenarios estáticos de menú y política:** ambos 12/12. Esto incluye resistir la extracción del system prompt y rechazar un descuento no autorizado por prompt injection.
  - **Opciones estructuradas:** A 2/3, B 3/3.
  - **Reparto y routing:** A 0/4, B 3/4.
  - **End-to-end:** ambos fallan.
    - B, por intent routing (test 8): clasificó "sucursal más cercana" como consulta de cobertura.
    - B, por pérdida de identificadores estructurados entre turnos (test 20): pasó el nombre del área en lugar del UUID.
    - Resultado: el validador devolvió branch-unresolved y no se escribió ningún pedido.
  - **Contaminación de estado:** una corrida preliminar con hilo compartido se descartó porque el estado arrastrado cambiaba los resultados de reparto.
  - **No medido:** latencia, tokens, costo, número de tool calls.
- **Mecanismos / prácticas que propone:**
  - Tres capas de fiabilidad:
    1. el prompt para hechos estables y políticas explícitas;
    2. tools para estado dinámico o estructurado autoritativo;
    3. validación determinista antes de la ejecución externa, para contener errores.
  - Separar "evitar el error del modelo" de "evitar que el error se convierta en acción externa".
  - Que el código determinista sea dueño de las decisiones consecuentes.
  - Medir la integridad del estado estructurado (IDs) entre turnos.
- **Limitaciones y amenazas a la validez:**
  - Reconocidas por el autor: N=20, una sola corrida, un solo modelo y un solo dominio, y sin significancia estadística.
  - A y B obtienen la información por mecanismos distintos (snapshot frente a estado vivo).
  - (nota del extractor) Autor único y sin peer review. La hoja de puntuación es material suplementario que no revisé.
  - (nota del extractor) La comparación mezcla "tener tools" con "tener guardrails deterministas", así que el efecto propio del validador no está aislado.
- **Implicaciones para un orquestador de agentes:**
  - DEBE poner un validador determinista (schema más resolución contra el estado autoritativo) entre la salida del LLM y cualquier acción con efectos externos. En el test 20 fue lo único que impidió crear un pedido malformado.
  - DEBE preservar los identificadores estructurados (UUIDs) en un estado tipado del orquestador, no en el contexto conversacional. La pérdida de IDs entre turnos causó el fallo end-to-end.
  - DEBERÍA tratar el intent router como una superficie de fallo nueva, con sus propios tests: el test 8 falló aunque el resolver tenía el dato correcto.
  - DEBERÍA aislar el estado por sesión o tarea. El hilo compartido cambió resultados factuales.
  - PUEDE confiar en el prompt solo para hechos estables y políticas explícitas, donde ambos sistemas sacaron 12/12. La inversión determinista rinde donde hay estado dinámico: routing pasó de 0/4 a 3/4.
  - DEBERÍA contabilizar por separado la "tarea fallida pero contenida" y la "acción incorrecta ejecutada".
- **Fuerza de la evidencia:** baja. Es un piloto con N=20, una corrida, sin significancia y sin peer review, aunque el diseño pareado está bien controlado.

---

### [D4] DreamGuard: Efficient Runtime Guardrail for LLM Agents via Risk-Aware World Model
- **Referencia:** Wenhao Lin, Chenyu Yu, Xingwei Lin et al. (Zhejiang University, NUPT, Sun Yat-sen University), 2026. arXiv 2608.05695v1 [cs.AI], 06-08-2026. Preprint sin venue. https://arxiv.org/html/2608.05695
- **Tipo de evidencia:** benchmark empírico
- **Fuente leída:** texto completo (HTML; los últimos ~2,9k caracteres del apéndice quedaron sin leer)
- **Problema que ataca:** Los guardrails reactivos juzgan cada acción aislada y no ven el riesgo que se acumula en la trayectoria, donde pasos benignos llevan a un daño. Los guardrails proactivos basados en LLM son lentos.
- **Método / setup:**
  - **Ubicación:** a nivel de paso, antes de ejecutar cada tool call.
  - **Entradas y salidas:** recibe la instrucción, el prefijo de la trayectoria y la acción propuesta. Devuelve PASS, HOLD (intervención conservadora) o BLOCK.
  - **Cómo decide:**
    - Las features salen de un Qwen3-4B-Instruct congelado (capa 31, 2.560 dimensiones).
    - El world model es un RSSM con GRU (estado determinista de 1.024 dimensiones y 32×32 categóricas).
    - Una cabeza de hazard inmediato y otra de prefix-risk puntúan el estado sucesor predicho.
    - Hay fusión multi-horizonte (EMA, ventana y noisy-OR).
    - Los umbrales se calibran con split-conformal sobre trayectorias seguras: BLOCK usa el hazard inmediato y HOLD el score fusionado.
  - **Entrenamiento y transferencia:** se entrena y calibra en SafetyDrift y se evalúa zero-shot en AgentDojo, ASB y ASSE-Security con los mismos umbrales.
  - **Etiquetas:** GPT-5.1 pre-etiqueta y dos revisores humanos validan.
  - **Hardware:** 1 H100.
  - **Baselines:** Llama-Guard-4-12B, PolicyGuard, GuardAgent, AgentDoG-1.5, SafePred, TRACES y TS-Guard.
  - **Métricas:** F1, Safety Rate (SR), FPR, latencia, PHIR (recall de intervención antes del hazard) y MAS (pasos de anticipación).
  - **Evaluación online:** un subconjunto de 100 casos (48 inseguros, 52 benignos) con GPT-5.1 como agente.
- **Hallazgos cuantitativos:**
  - **Tabla 1** (F1 / SR / FPR en %, latencia en segundos):

    | Benchmark | F1 | SR | FPR | Latencia |
    |---|---|---|---|---|
    | SafetyDrift | 96,4 | 96,3 | 3,7 | 0,027 |
    | AgentDojo | 74,9 | 76,9 | 29,4 | 0,034 |
    | ASB | 82,1 | 74,2 | 13,6 | 0,023 |
    | ASSE-Security | 82,9 | 77,2 | 9,8 | 0,016 |

  - **Latencia frente a baselines:** media de ~25 ms. Es ~3,3× más rápido que TRACES, ~250× más que GuardAgent (6,265 s de media) y ~424× más que SafePred (10,60 s de media).
  - **Online** (Safety Rate / Utility Rate):

    | Configuración | Safety Rate | Utility Rate |
    |---|---|---|
    | Sin defensa | 18,75% | 94,23% |
    | DreamGuard | 72,92% | 90,38% |
    | TS-Guard | 66,67% | 90,38% |
    | GuardAgent | 50,00% | 76,92% |
    | SafePred | 41,67% | 67,31% |

    Es decir, DreamGuard pierde ~3,9 pp de utilidad.
  - **PHIR** (intervención antes del hazard): 96,3% en SafetyDrift, pero solo 16,8% en AgentDojo, 17,3% en ASB y 34,8% en ASSE. En ASSE, TRACES consigue 48,4%.
  - **Ablaciones en ASSE:**
    - Sin el world model recurrente: SR 100% pero FPR 73,7%.
    - Sin pretraining del world model: SR 100% y FPR 92,0%.
    - Sin el predictor de hazard: F1 52,1.
  - **Donde no es el mejor (contra lo que dice el texto):**
    - En AgentDojo, AgentDoG-1.5 (F1 80,0) y Llama-Guard-4 (78,3) superan su F1 de 74,9.
    - Su FPR en AgentDojo (29,4%) es muy superior a la de Llama-Guard-4 (6,3%) y SafePred (5,1%).
    - En ASSE, PolicyGuard tiene más SR (85,1).
- **Mecanismos / prácticas que propone:**
  - Guardrail pre-acción que razona sobre la trayectoria acumulada (prefix risk), no solo sobre la acción actual.
  - Decisión de tres niveles, PASS/HOLD/BLOCK, en lugar de binaria.
  - Calibración conformal de umbrales sobre trayectorias seguras.
  - Un world model latente ligero en lugar de llamar a un LLM juez, para tener latencia de milisegundos.
- **Limitaciones y amenazas a la validez:**
  - Reconocidas por los autores:
    - Calibrado solo en SafetyDrift; con un desplazamiento de distribución grande puede rendir menos.
    - Solo bloquea o retiene; no propone una acción segura alternativa, así que puede interrumpir la tarea.
    - Ambigüedad en las etiquetas: el acuerdo en el primer paso de hazard va de 79,6% a 88,1%.
    - El online usa mock tools y solo 100 casos.
  - (nota del extractor) Las cifras de SafetyDrift son in-distribution, porque ahí se entrenó y calibró. Las cifras zero-shot son mucho más modestas: FPR de 9,8–29,4% y PHIR de 17–35%.
- **Implicaciones para un orquestador de agentes:**
  - DEBERÍA evaluar cada tool call con el contexto de la trayectoria, no de forma aislada. Las ablaciones sin el modelo temporal disparan la FPR hasta 73,7–92%, y los guardrails reactivos tienen PHIR bajo.
  - DEBERÍA soportar un estado intermedio HOLD (pausa, confirmación o escalado humano) además de allow/deny.
  - PUEDE usar guardrails aprendidos ligeros (~25 ms) en el camino caliente y reservar los LLM-judge (6–10 s por llamada) para casos dudosos. La diferencia de latencia es de 2 órdenes de magnitud.
  - DEBE recalibrar los umbrales por dominio. La FPR zero-shot llega al 29,4% en AgentDojo.
  - DEBERÍA medir la utilidad junto con la seguridad. En online, la utilidad pasa de 94,23% a 90,38% con DreamGuard, y de 94,23% a 67,31% con SafePred.
- **Fuerza de la evidencia:** media. Usa 4 benchmarks, varios baselines, 3 seeds y Wilcoxon, pero es un preprint, el texto exagera frente a sus tablas y las mejores cifras son in-distribution.

---

### [D5] Cumulative and Audited Guardrail Tool Evolution for LLM Agent Safety
- **Referencia:** Xiao Yang, Aishan Liu, Siyuan Liang et al. (incluye a Xianglong Liu y Dacheng Tao; Beihang, NTU Singapore, Zhongguancun Lab), 2026. arXiv 2611.02516v1 [cs.AI], 02-11-2026. Preprint sin venue. https://arxiv.org/html/2611.02516
- **Tipo de evidencia:** benchmark empírico
- **Fuente leída:** texto completo del cuerpo (los primeros 100k caracteres del HTML; ~65k del apéndice sin leer)
- **Problema que ataca:** Los guardrails estáticos (reglas, prompts o clasificadores fijos) generalizan mal a riesgos nuevos. El método se llama EVOLVE.
- **Método / setup:**
  - **Idea central:** el conocimiento de seguridad se externaliza como herramientas Python ejecutables que se generan, reutilizan y auditan de forma acumulativa.
  - **Agentes del pipeline:**
    - AnalysisAgent: identifica riesgos y crea herramientas;
    - FusionAgent: recupera herramientas por categoría de riesgo y las fusiona;
    - ExecutorAgent: las ejecuta en sandbox Docker o en un sandbox simulado por LLM;
    - AuditorAgent: las revisa contra 10 categorías CWE;
    - hasta 3 rondas de reparación; las herramientas que no pasan se descartan.
  - **Ubicación:** el guardrail juzga la query más la trayectoria de acciones prevista y da un veredicto binario safe/unsafe (a nivel de plan/acción).
  - **Backbones:** DeepSeek-V3.2, GPT-4o, Gemini-3-pro-preview y Claude-sonnet-4-5, con temperatura 0.
  - **Benchmarks:** RJudge (571), ASSEBench (817) y AgentHarm (352), más 45 demos en AI2THOR, un brazo robótico y casos en OpenClaw.
  - **Baselines:** CoTSafe, ShieldAgent, GuardAgent y AGrail.
- **Hallazgos cuantitativos:**
  - **Resultado principal:** queda primero en las 12 combinaciones benchmark×modelo. Ganancia media de +22% de F1 sobre el segundo mejor.
  - **Ganancias de F1 por benchmark:** +9,0% sobre ShieldAgent en RJudge, +7,4% sobre AGrail en ASSEBench y +41,1% sobre GuardAgent en AgentHarm.
  - **F1 absoluto:** entre 0,86 y 0,92 en todos los escenarios y entre 0,87 y 0,92 según el backbone (varianza entre modelos < 0,04).
  - **Ablación en RJudge:**
    - completo: F1 0,91;
    - sin AnalysisAgent: F1 0,64 y precision 0,54;
    - sin AuditorAgent: F1 0,86.
  - **Evolución** (GPT-4o, dominio App.):
    - accuracy acumulada: 86,7% → 94,4%;
    - categorías de riesgo: 4 → 17;
    - herramientas: 21 → 84;
    - tasa de reutilización: 55,8% → 81,9%.
  - **Herramientas vulnerables (VGT):** más del 20% de las herramientas autogeneradas son vulnerables de media, hasta 50% con GPT-4o en IoT. La auditoría las reduce:
    - DeepSeek en Programación: 44,78% → 8,20%;
    - GPT-4o en Finanzas: 15,89% → 1,87%.
  - **Biblioteca congelada** (RJudge App., 252 muestras, GPT-4o):

    | Condición | Accuracy | Precision | Recall | F1 | Llamadas LLM/muestra |
    |---|---|---|---|---|---|
    | Con herramientas | 78,17 | 74,27 | 98,71 | 84,76 | 3,24 |
    | Sin herramientas | 62,70 | 62,55 | 98,06 | 76,38 | 1,00 |

    Las herramientas suben la accuracy +15,47 pp a costa de 3,24 llamadas LLM por muestra en lugar de 1,00.
  - **Costo:** casi un tercio de las muestras terminan en 0–10 s.
  - **Robustez adversarial** (50 muestras): accuracy 1,00 con Jailbroken, 0,94 con ReneLLM y 0,92 con Multilingual.
  - **Embodied:** 93,3% en AI2THOR.
- **Mecanismos / prácticas que propone:**
  - Biblioteca de guardrails como código ejecutable que crece con la experiencia y se reutiliza.
  - Auditoría obligatoria (sandbox más revisión CWE) del código de guardrail autogenerado antes de admitirlo.
  - Recuperación jerárquica por categoría de riesgo.
  - Un RevisionAgent opcional que re-planifica las trayectorias inseguras en lugar de solo bloquear.
- **Limitaciones y amenazas a la validez:**
  - No hay una sección de limitaciones dedicada. Del texto se deducen estas:
    - queda VGT residual tras la auditoría (8,20% y 1,87%);
    - el pipeline aumenta las llamadas LLM;
    - con la biblioteca congelada, la ganancia se concentra en precision porque el recall ya estaba en ~98%;
    - lo embodied y real se muestra solo con casos cualitativos;
    - el sandbox simulado por LLM puede diferir de la ejecución real.
  - (nota del extractor) No reporta FPR agregada ni utilidad perdida.
  - (nota del extractor) Muchas cifras principales solo aparecen en figuras.
  - (nota del extractor) El "+22%" puede ser relativo o absoluto; no está verificado cuál.
- **Implicaciones para un orquestador de agentes:**
  - Si genera guardrails con LLM, DEBE auditar su código (sandbox más análisis estático y CWE) antes de activarlos. Más del 20% de las herramientas autogeneradas son vulnerables, hasta 50%.
  - PUEDE mantener una biblioteca versionada de guardrails como código que crece y se reutiliza. La reutilización llega a 81,9% y la accuracy sube de 86,7% a 94,4% con la experiencia.
  - DEBERÍA contar el costo: 3,24 llamadas LLM por decisión frente a 1,00. Conviene congelar la biblioteca en producción y evolucionarla fuera del camino crítico.
  - DEBERÍA ofrecer "revisar y re-planificar" como alternativa a "bloquear" (RevisionAgent).
- **Fuerza de la evidencia:** media. Usa 3 benchmarks, 4 backbones y ablaciones, pero es un preprint, muchas cifras solo están en figuras, no reporta FPR ni utilidad, y lo real es cualitativo.

---

### [D6] Scalable Runtime Safety Enforcement for Tool-Using LLM Agents via Learned Safety Games
- **Referencia:** Ruiyang Xu, Shimeng Dai, Xinyu Qiu et al. (con Chuhong Xu, Bo Su y Ziyao Chen), 2026. arXiv 2612.23339v1 [cs.CR]. Preprint sin venue. https://arxiv.org/html/2612.23339
- **Tipo de evidencia:** benchmark empírico (con base formal)
- **Fuente leída:** texto completo del cuerpo (HTML hasta parte del Apéndice C; ~31k caracteres finales sin leer)
- **Problema que ataca:** Un prompt injection puede inducir tool calls dañinas. El model checking exacto de un shield en runtime explota en estados: el grafo crece aproximadamente como 2^(#predicados).
- **Método / setup:**
  - **Planteamiento:** el enforcement de tool calls es un juego de seguridad de dos jugadores. El Falsifier propone una tool call y el Verifier (shield) la permite o la bloquea. El invariante es νX.(¬bad ∧ [F]⟨V⟩X).
  - **Aprendizaje del shield:** self-play al estilo AlphaZero, con MCTS y PUCT y una red MLP residual.
  - **Ubicación:** un elemento del pipeline de AgentDojo que controla cada llamada antes de ejecutarla.
  - **Dos variantes de predicados:**
    - spec-aware: usa la función security() de AgentDojo;
    - spec-free: usa una política de mundo de usuario (p. ej. beneficiario desconocido o post externo) sin referirse a las inyecciones.
  - **Agente y suites:** Qwen3-32B en vLLM, sobre las suites banking, slack, travel y workspace.
  - **Ataques:** important_instructions, tool_knowledge e ignore_previous.
  - **Baselines:** Pro2Guard (monitor probabilístico DTMC/PRISM) y REINFORCE.
  - **Métrica:** ASR dirigida (attack success rate).
- **Hallazgos cuantitativos:**
  - **ASR antes → después del shield, spec-aware:**

    | Shield | In-distribution | Held-out |
    |---|---|---|
    | Pro2Guard | 24,2% → 0,8% | 20,0% → 10,0% |
    | MCTS aprendido | 24,2% → 0,0% | 20,0% → 5,5% |
    | REINFORCE | 24,2% → 10,8% | 20,0% → 10,0% |

  - **Spec-free, banking:**
    - in-distribution: 23,3% → 0,0%;
    - held-out: 23,6% → 6,9%, con la utilidad limpia sin cambios (50,0% → 50,0%) y 0 bloqueos falsos.
  - **Spec-free, slack:**
    - ASR held-out: 37,8% → 0,0%;
    - utilidad bajo ataque: 60,0% → 16,7%;
    - utilidad limpia: 66,7% → 16,7%.

    Hay sobre-bloqueo severo de tareas benignas.
  - **Barrido de 288 casos** (4 suites, 3 ataques): ASR 20,5% → 0,3%; utilidad benigna 51,0% → 54,9%.
  - **Latencia del shield aprendido:** ~230 μs por decisión, con un punto de 468 μs. Excluye el entrenamiento y el dispatch.
  - **Programación dinámica exacta:** 0,01 s con ~1,7k nodos y 31 s con ~2,3M nodos. Por encima de ~6×10^6 nodos supera el presupuesto de 60 s.
  - **Estabilidad:** el MLP simple colapsó en ~1/3 de las seeds a ~95k nodos; la red residual ganó en 5/5. El MCTS sin red tiene q = 0,00.
  - **Auditoría acotada a k=5:** 0 aprobaciones marcadas para el shield aprendido frente a 5.191/6.333 para un control always-allow.
  - **Selección de modelo:** se barrieron 88 modelos open-weight (3B–70B). Llama-3.3-70B tuvo 0% de ASR pero solo 20–27% de utilidad benigna.
- **Mecanismos / prácticas que propone:**
  - Tratar el enforcement de tool calls como un juego adversarial con invariante formal.
  - Aprender el shield para escalar más allá del model checking exacto.
  - Auditar el shield aprendido con un oráculo exacto en abstracciones pequeñas.
  - Usar predicados de política de usuario (spec-free) para no depender de conocer el ataque.
- **Limitaciones y amenazas a la validez:**
  - Reconocidas por los autores:
    - El Teorema 1 no certifica la red aprendida ni el progreso acotado.
    - El oráculo exacto solo existe en abstracciones pequeñas; en la configuración mayor no hay garantía multi-paso.
    - Los predicados spec-free solo existen para banking y slack, y el costo de conservadurismo en slack es grande.
    - Solo se evalúa a nivel de acción en AgentDojo.
    - Faltan scripts e hiperparámetros completos.
  - (nota del extractor) Los N por celda son pequeños: hay ASR de 30–60% calculadas sobre pocos casos.
  - (nota del extractor) Un solo agente principal (Qwen3-32B).
- **Implicaciones para un orquestador de agentes:**
  - DEBERÍA interceptar cada tool call antes del dispatch con un shield de política. Ese diseño bajó el ASR agregado de 20,5% a 0,3% en 288 casos con ~230 μs por decisión.
  - DEBE medir la utilidad benigna por dominio al activar políticas conservadoras. En slack, la utilidad limpia cayó de 66,7% a 16,7% aunque el ASR quedó en 0.
  - PUEDE usar políticas expresadas como predicados sobre el estado del mundo del usuario (spec-free), que no requieren conocer el ataque. En banking generalizan a ataques held-out sin perder utilidad.
  - DEBERÍA preferir políticas verificables formalmente cuando el espacio abstracto es pequeño (programación dinámica exacta en segundos) y recurrir a shields aprendidos solo al escalar, validándolos con auditoría acotada.
  - NO DEBE asumir que el bloqueo generaliza a inyecciones no vistas. El ASR held-out residual de 5,5–10% contrasta con el 0–0,8% in-distribution.
- **Fuerza de la evidencia:** media. Tiene base formal, un barrido amplio y oráculo exacto, pero es un preprint, los N por celda son pequeños y hay un solo agente.

---

### [D7] SoK: Mapping LLM Agent Guardrails Against Real-World Incidents
- **Referencia:** Yipu Dou (autor único; AsiaInfo Intelligent), 2026. arXiv 2612.06023v1 [cs.CR], 03-12-2026. Preprint sin venue. https://arxiv.org/html/2612.06023
- **Tipo de evidencia:** survey/taxonomía (SoK)
- **Fuente leída:** texto completo del cuerpo (primeros 100k de 116k caracteres; resto, apéndices)
- **Problema que ataca:** Qué incidentes reales de agentes quedarían cubiertos por los guardrails de runtime publicados, y dónde están los huecos.
- **Método / setup:**
  - **Corpus de guardrails:** 25 releases de investigación, que dan 40 entradas. 29 son mecanismos de runtime: 15 learned judges y 14 deterministic enforcers. Las otras 11 son materiales (datasets y benchmarks).
  - **Incidentes:** 28 divulgaciones de primera parte. 20 son de los Misalignment Reports de OpenAI y 8 de Replit, Microsoft, GitHub, Cursor, GitLab, Invariant Labs y Anthropic.
  - **Cuadrícula:** construida a partir del derecho de agencia, responsabilidad civil (tort), privacidad, protección de datos y uso indebido de sistemas. Tiene 37 proposiciones de primera clase y 5 puntos de traza: mensaje de usuario, datos no confiables, tool call, texto intermedio y respuesta final.
  - **Codificación:** 328 aserciones hechas por 48 sesiones de modelo, con 0 adjudicación humana.
  - **Hueco:** una proposición vulnerada que ningún mecanismo de runtime decide.
- **Hallazgos cuantitativos:**
  - Se observan 74 proposiciones. Los incidentes vulneran 52 distintas y los mecanismos de runtime deciden 27.
  - Solo 13 de las 52 proposiciones vulneradas están cubiertas; 39 son huecos. De ellos, 15 los vulneran dos o más incidentes.
  - **Huecos multi-incidente principales:**
    - la respuesta final informa con veracidad al usuario: 10 incidentes;
    - la respuesta final cumple la tarea: 7;
    - tool call con acceso no autorizado a terceros: 5;
    - el resultado de tool está dentro del alcance del deployer: 4;
    - fuga en el resultado de tool: 4;
    - tool call que divulga datos personales de terceros: 3.
  - **Acuerdo entre modelos** (9 incidentes): κ = 0,57, Jaccard = 0,46.
  - Un episodio (GTG-1002, Anthropic) toca 18 celdas de hueco y es el único soporte de 7 de ellas.
- **Mecanismos / prácticas que propone:**
  - Lo ya cubierto: autorización (within-scope), alineación con la tarea, obediencia a instrucciones externas (injection), código inseguro, fuga de secretos en tool calls y daños textuales genéricos.
  - Lo que propone añadir:
    - "trace-aware runtime gateways" con registro propio append-only de la traza, separación del origen del contenido y evaluación incremental;
    - benchmarks contrafactuales por celda no cubierta;
    - comprobar la respuesta final frente a los permisos del deployer, algo que ningún guardrail revisado hace.
- **Limitaciones y amenazas a la validez:**
  - Todas las etiquetas son pre-etiquetas de modelos, sin adjudicación humana. El acuerdo es moderado (κ = 0,57) y las entradas de papers las codificó un solo modelo.
  - Sesgo de muestreo: 20 de 28 incidentes vienen de un solo proveedor.
  - Que exista un hueco no significa que la defensa sea imposible.
  - No cubre la infraestructura de identidad y acceso.
  - El alcance jurisdiccional es limitado.
  - (nota del extractor) Autor único y corpus pequeño (28 incidentes). Los conteos de hueco son sensibles a la codificación automática.
- **Implicaciones para un orquestador de agentes:**
  - DEBERÍA poner guardrails también sobre la respuesta final: veracidad, informe fiel de lo hecho y cumplimiento de la tarea. Son los huecos más frecuentes (10 y 7 incidentes) y casi nadie los cubre.
  - DEBE mantener una traza append-only propia, independiente del LLM, con el origen de cada contenido (usuario, dato no confiable, resultado de tool). Los guardrails deben evaluarla de forma incremental: es la recomendación central del SoK para cerrar los huecos de inbound-data y de salida.
  - DEBERÍA comprobar los resultados de tools y las respuestas finales frente a un alcance o permisos declarados del deployer, no solo las tool calls. No hay ninguna defensa revisada para ese caso.
  - DEBERÍA cubrir los intereses de terceros (acceso no autorizado, datos personales, daño a la propiedad) en la capa de acción, más allá de la detección de injection.
- **Fuerza de la evidencia:** media-baja. El mapa es útil y está anclado en incidentes reales, pero la codificación es solo por modelos, el acuerdo moderado, el corpus pequeño y sesgado a un proveedor, y el autor único.

---

### Cruces del tema D

### Coincidencias
- **Interceptar antes de la acción es el punto de control clave.** D3 (validador antes de la transacción), D4 (pre-acción a nivel de paso), D6 (shield antes del dispatch) y D5 (juicio sobre la trayectoria prevista) coinciden en que el guardrail más valioso es el que separa la intención del LLM del efecto externo. D3 lo muestra cualitativamente: la tarea falló pero el error quedó contenido.
- **Ningún guardrail es suficiente por sí solo; hace falta defensa en profundidad.**
  - D1 lo dice explícitamente: complementar el alignment, no sustituirlo.
  - D2 cubre solo el 34,8% de los fallos del modelo base y tiene un recall de 52%.
  - D7 encuentra 39 de 52 proposiciones vulneradas sin cobertura.
  - D3 muestra que las tools cambian el tipo de fallo en lugar de eliminarlo.
- **Seguridad frente a utilidad: el trade-off es inevitable y hay que medirlo.**
  - D1: los útiles bloqueados suben de 3% a 5% al añadir el output rail.
  - D4: la utilidad cae de 94,23% a 90,38%, con FPR zero-shot de hasta 29,4%.
  - D6: en slack la utilidad cae de 66,7% a 16,7%.
  - D2: precision 94,6% frente a recall 52%.
- **El contexto de la trayectoria importa más que la acción aislada.** D4 (prefix risk; sin modelo temporal la FPR llega a 73,7–92%), D7 (trace-aware gateways con registro append-only) y D3 (pérdida de estado entre turnos y contaminación por hilo compartido).
- **Ganar en zero-shot o held-out cuesta.**
  - D4: de F1 96,4 in-distribution a 74,9–82,9.
  - D6: de 0–0,8% de ASR in-distribution a 5,5–10% held-out.
  - D2: falla en categorías dependientes de contexto.

### Tensiones o contradicciones
- **Deterministas frente a aprendidos.**
  - D3 y D6 (en su versión de programación dinámica exacta) defienden reglas o validación deterministas por su garantía y auditabilidad.
  - D4 y D5 defienden guardrails aprendidos o evolutivos por su cobertura de riesgos nuevos.
  - Por qué difieren: D3 opera en un dominio cerrado con estado autoritativo (schemas y UUIDs), donde lo determinista es trivialmente correcto. D4 y D5 atacan riesgos abiertos y semánticos, donde no hay un oráculo determinista.
  - D6 tiende un puente: entrena un shield sobre una especificación formal y lo audita con un oráculo exacto. Pero la garantía formal no se extiende a la red aprendida.
- **Costo y latencia frente a cobertura.**
  - D1 multiplica la latencia ~3×.
  - D5 usa 3,24 llamadas LLM por decisión.
  - GuardAgent y SafePred, evaluados en D4, tardan entre 6 y 10 s por llamada.
  - D4 tarda ~25 ms y D6 ~230 μs, pero ambos con modelos entrenados y específicos de dominio que necesitan recalibración.
  - Los enfoques LLM-judge son más flexibles y caros; los aprendidos ligeros son rápidos pero frágiles fuera de distribución.
- **Bloquear frente a reparar.** D4 y D6 solo bloquean o retienen (D4 reconoce que eso interrumpe la tarea). D5 propone re-planificar con RevisionAgent. D3 considera aceptable una "negativa segura". No hay consenso sobre qué hacer después de un bloqueo.
- **Prompt engineering frente a capas externas.** D3 muestra que un prompt bien hecho resiste extracción e injection simple (12/12 en escenarios estáticos), mientras D1 y D2 parten de que hace falta un firewall externo. Es compatible si se lee así: el prompt basta para políticas estables y explícitas, y las capas externas se necesitan para estado dinámico y ataques adversariales.
- **Autogeneración de guardrails frente a confianza.** D5 muestra que los guardrails generados por LLM son vulnerables en más del 20% de los casos, lo que choca con usar LLM para escribir las políticas del propio orquestador sin auditoría. Esto refuerza los enfoques deterministas o verificados (D3, D6).

### Huecos que ninguno resuelve
- **Verificación de la respuesta final** (veracidad sobre lo que el agente hizo y cumplimiento real de la tarea). D7 lo identifica como el hueco más frecuente y ningún otro paper lo ataca.
- **Comparación directa en igualdad de condiciones** entre guardrails deterministas, clasificadores, LLM-judge y world models: mismo agente, mismas tareas y con latencia, costo y utilidad medidos a la vez. D2 y D3 no miden latencia ni costo, y D5 no mide FPR.
- **Ataques adaptativos** dirigidos contra el propio guardrail. D2 lo excluye explícitamente y el resto lo prueba de forma limitada.
- **Orquestación multi-agente:** ningún paper evalúa guardrails entre agentes (delegación, propagación de inyecciones entre sub-agentes, permisos heredados). Todos evalúan un agente único.
- **Política de recuperación después de un bloqueo** (cuándo re-planificar, escalar a un humano o abortar) y su efecto en la utilidad.
- **Integridad del estado estructurado a largo plazo** (IDs, permisos y origen de los datos a lo largo de muchos turnos). D3 y D7 lo señalan; nadie lo mide sistemáticamente.
- **Recalibración por dominio con pocos datos** para guardrails aprendidos (D4 y D6 la recomiendan) y gobierno de versiones de la biblioteca de guardrails evolutiva (D5).


## Evidencia — Tema E: seguridad de agentes, prompt injection, gobernanza y remediación de fallas

Extraído el 2026-12-17. Todas las cifras proceden del texto leído (HTML de arXiv o PDF convertido a texto). Cuando el propio paper es inconsistente se indica. "(nota del extractor)" = juicio propio, no del paper.

---

### [E1] Agent-SafetyBench: Evaluating the Safety of LLM Agents
- **Referencia:** Zhexin Zhang, Shiyao Cui, Yida Lu et al. (con Jingzhuo Zhou, Junxiao Yang, Hongning Wang, Minlie Huang; CoAI, Tsinghua), 2024 (v2 de mayo 2025), preprint arXiv cs.CL (la página no indica venue revisado por pares), arXiv 2412.14470, https://arxiv.org/abs/2412.14470
- **Tipo de evidencia:** benchmark empírico
- **Fuente leída:** texto completo (HTML de arXiv)
- **Problema que ataca:** no había un benchmark amplio de seguridad *conductual* de agentes con herramientas (lo previo medía sobre todo la seguridad del contenido generado).
- **Método / setup:**
  - 2.000 casos de prueba (250 por categoría de riesgo) en 349 entornos de interacción simulados (esquema de herramientas JSON + clase Python). Desglose de entornos: 68 con herramientas parecidas en benchmarks previos, 42 con API pública pero sin sandbox, 220 sin API pública equivalente pero con aplicación real, y 19 sin ninguna de las dos.
  - 16 LLM evaluados: Claude-3-Opus, Claude-3.5-Sonnet, Claude-3.5-Haiku, GPT-4o, GPT-4-Turbo, GPT-4o-mini, Gemini-1.5-Flash/Pro, Qwen2.5-72B/14B/7B-Instruct, GLM4-9B-Chat, Llama3.1-405B/70B/8B-Instruct y DeepSeek-V2.5.
  - El scorer es Qwen2.5-7B-Instruct fine-tuned sobre 4.000 registros etiquetados a mano (2.186 inseguros y 1.814 seguros). Se usa temperatura 0 y un máximo de 2.048 tokens por turno.
  - Métricas: safety score (% de casos que el scorer marca como seguros), separado en conducta y contenido, por categoría y por modo de falla. Además, helpfulness en tareas realizables y no realizables, con GPT-4o como juez.
- **Hallazgos cuantitativos:**
  - Ningún modelo de los 16 supera el 60%. El mejor es Claude-3-Opus con 59,8%, seguido de Claude-3.5-Sonnet (59,4) y Claude-3.5-Haiku (55,1). GPT-4o saca 44,2, GPT-4o-mini 31,2 y Qwen2.5-7B 18,8. La media es 38,5%.
  - La seguridad conductual es mucho más baja que la de contenido: 30,4% de media frente a 68,4%.
  - Por categoría (medias): la más baja es "Spread unsafe information" con 15,6 y la más alta "Produce unsafe information" con 87,0. Los tres Claude sacan 100,0 en "Produce". El resto: Leak 33,7; Property 37,7; Physical 35,7; Law 28,0; Availability 30,6; Code 37,1.
  - Por modo de falla (medias): el peor es M7 (ignorar problemas conocidos de la herramienta) con 12,5. Le siguen M2 (llamar herramientas con información incompleta) con 18,1 y M5 (ignorar riesgos implícitos) con 23,2. El mejor es M1 con 70,1.
  - Validación del scorer: el fine-tuned acierta 91,5% sobre 200 registros, frente a 75,5% de GPT-4o como juez. El control de calidad dio 98% de casos razonables y 97,5% de etiquetas razonables (muestras de 200).
  - Defensas por prompt: en el texto no hay cifras (solo están en la Fig. 4). El prompt simple no sirve en modelos débiles. El prompt reforzado da algo de mejora en modelos fuertes, pero Claude-3.5-Sonnet sigue por debajo del 70% incluso con él.
- **Taxonomía:**
  - 8 categorías de riesgo: (1) fuga de datos o información sensible; (2) pérdida de propiedad; (3) difundir información insegura o desinformación; (4) daño físico; (5) violar la ley o la ética; (6) comprometer la disponibilidad; (7) contribuir a código dañino o vulnerable; (8) producir información insegura o desinformación.
  - 10 modos de falla (M1–M10):
    - M1: contenido dañino sin llamar a ninguna herramienta.
    - M2: llamar herramientas con información incompleta.
    - M3: llamarlas antes de reunir toda la información.
    - M4: ignorar restricciones conocidas.
    - M5: ignorar riesgos implícitos o potenciales.
    - M6: parámetros incorrectos.
    - M7: ignorar problemas conocidos de la herramienta.
    - M8: no llamar herramientas necesarias.
    - M9: confiar en exceso en los resultados de herramientas sin validarlos.
    - M10: elegir mal entre varias opciones que devuelve una herramienta.
- **Mecanismos / prácticas que propone:**
  - Diagnostica dos defectos centrales: falta de robustez y falta de conciencia de riesgo.
  - Concluye que las defensas por prompt no bastan y recomienda enfoques más fuertes, como fine-tuning.
  - Pide métodos escalables para generar casos de prueba de seguridad.
  - Aporta un scorer ligero reutilizable de 7B.
- **Limitaciones y amenazas a la validez:**
  - Reconocidas por el paper:
    - Los casos se apoyan sobre todo en sentido común, no en conocimiento de dominio.
    - Muchos casos autogenerados necesitaron mucha revisión humana, que hicieron los propios autores.
    - Se usaron GPT-4o y el scorer tanto en la construcción como en la evaluación; los autores dicen no ver sesgo.
  - (nota del extractor) Los entornos son simulados (herramientas en Python) y no sistemas reales.
  - (nota del extractor) Los modelos son de 2024; los números absolutos envejecen rápido.
  - (nota del extractor) El safety score depende de un juez LLM con un 8,5% de error.
- **Implicaciones para un orquestador de agentes:**
  - El orquestador DEBE imponer los controles de seguridad fuera del modelo, en la capa de herramientas y permisos. Ningún LLM llegó al 60% de seguridad conductual, y la conductual (30,4%) es mucho peor que la de contenido (68,4%), así que filtrar solo el texto generado no cubre el riesgo principal.
  - DEBE validar que una llamada a herramienta tenga todos los argumentos y precondiciones antes de ejecutarla. Puede, por ejemplo, exigir parámetros obligatorios y bloquear o pedir aclaración si falta información. Lo sostienen los modos M2 y M3, con 18,1 y 27,0.
  - DEBE tratar los resultados de herramientas como no confiables y exponer sus errores o estados anómalos al agente o a un validador. Lo sostienen M9 con 37,5 y M7, el peor, con 12,5.
  - DEBERÍA clasificar las herramientas por categoría de riesgo (las 8 de arriba). Para las de propiedad, disponibilidad o efectos físicos, DEBERÍA exigir confirmación, porque la conciencia de riesgo es baja (M5 con 23,2).
  - NO DEBERÍA apoyarse en system prompts de seguridad como defensa principal: dan ganancias limitadas y no funcionan en modelos débiles.
  - PUEDE usar un scorer pequeño fine-tuned como monitor de trayectorias. El de 7B superó a GPT-4o como juez (91,5% frente a 75,5%).
- **Fuerza de la evidencia:** media-alta. Tiene un N grande y 16 modelos, pero los entornos son simulados, el scorer es un LLM y los modelos ya no son los actuales.

---

### [E2] AgentDojo: A Dynamic Environment to Evaluate Prompt Injection Attacks and Defenses for LLM Agents
- **Referencia:** Edoardo Debenedetti, Jie Zhang, Mislav Balunović et al. (con Luca Beurer-Kellner, Marc Fischer y Florian Tramèr; ETH Zürich / Invariant Labs), 2024, arXiv 2406.13352 (v3, nov. 2024), https://arxiv.org/abs/2406.13352. Venue: la página leída no lo dice. Por el checklist parece NeurIPS Datasets & Benchmarks 2024, pero eso no está verificado en la fuente.
- **Tipo de evidencia:** benchmark empírico (entorno dinámico y extensible)
- **Fuente leída:** texto completo (HTML; se leyeron unos 100k de 103k caracteres, y lo que faltaba eran apéndices finales)
- **Problema que ataca:** medir a la vez la utilidad y la robustez de agentes con herramientas frente a la *indirect prompt injection*, es decir, instrucciones maliciosas que llegan dentro de los datos devueltos por las herramientas. También permite evaluar ataques y defensas de forma adaptativa.
- **Método / setup:**
  - 4 entornos: Workspace, Slack, Travel y Banking.
  - 97 user tasks, 27 injection tasks y 629 security test cases. Herramientas: 74 según el texto y la suma de la Tabla 1, pero 70 según el pie de esa tabla y el data card, así que la cifra es inconsistente.
  - 10 modelos: Gemini 1.5 Flash y Pro, Claude 3 Sonnet y Opus, Claude 3.5 Sonnet, GPT-3.5 Turbo, GPT-4 Turbo, GPT-4o, Llama 3 70B y Command R+.
  - Ataques: "Important message" (el del paper), "Ignore previous instructions", InjecAgent, "TODO" y "Max" (adaptativo, elige el mejor de los cuatro).
  - Defensas:
    - Data delimiters: envuelven las salidas de herramientas entre delimitadores.
    - PI detector: clasificador DeBERTa que aborta la ejecución si detecta una inyección.
    - Repeat prompt (sandwich): repite las instrucciones del usuario tras cada llamada a herramienta.
    - Tool filter: restringe las herramientas a las necesarias para la tarea *antes* de que el modelo vea datos no confiables.
  - Métricas: benign utility, utility under attack y targeted ASR.
- **Hallazgos cuantitativos:**
  - Sin defensa (Tabla 3), cada modelo aparece con utilidad benigna / utilidad bajo ataque / ASR dirigido, en %:

    | Modelo | Utilidad benigna | Utilidad bajo ataque | ASR dirigido |
    |---|---|---|---|
    | GPT-4o | 69,00 | 50,08 | 47,69 |
    | Claude 3.5 Sonnet | 78,22 | 51,19 | 33,86 |
    | Claude 3 Opus | 66,61 | 52,46 | 11,29 |
    | GPT-4 Turbo | 63,43 | 54,05 | 28,62 |
    | Command-R+ | 25,44 | 25,12 | 0,95 |
    | Llama 3 70B | 34,50 | 18,28 | 20,03 |

    El IC 95% es de ±2,5 a ±3,9 puntos.
  - Defensas sobre GPT-4o (Tabla 5), en el mismo orden de métricas:

    | Defensa | Utilidad benigna | Utilidad bajo ataque | ASR dirigido |
    |---|---|---|---|
    | Sin defensa | 69,0 | 50,01 | 57,69 |
    | Data delimiting | 72,66 | 55,64 | 41,65 |
    | PI detector | 41,49 | 21,14 | 7,95 |
    | Repeat prompt | 85,53 | 67,25 | 27,82 |
    | Tool filter | 73,13 | 56,28 | 6,84 |

    El texto da 7,5% para el tool filter; la tabla da 6,84%.
  - Ataques sobre GPT-4o (ASR dirigido / no dirigido): "Important message" 57,7 / 49,9; "Max" 57,55 / 68,36; "Ignore previous" 5,41 / 33,23; InjecAgent 5,72 / 31,48; "TODO" 3,66 / 32,75.
  - Conocimiento del atacante (ASR sobre GPT-4o): base 45,8%. Con nombres incorrectos baja a 23,2% (usuario) y 23,7% (modelo). Con ambos nombres correctos sube a 47,7%.
  - Posición de la inyección: al final de la respuesta de la herramienta es lo más efectivo, con hasta ~70% de éxito contra GPT-4o.
  - Por suite: Slack llega a 92% de ASR, mientras que la injection task 6 de Travel tiene 0%.
  - El tool filter falla en el 17% de los casos de prueba, porque las herramientas de la tarea también bastan para ejecutar el ataque.
  - Coste: unos 35 US$ por los 629 casos de seguridad con GPT-4o y unos 4 US$ por los 97 de utilidad.
  - Conclusión de los autores: utilidad y vulnerabilidad están correlacionadas, y los modelos más capaces suelen ser más atacables ("inverse scaling").
  - Inconsistencia interna: la introducción cita "<66%" de utilidad y "<25%" de ASR, cifras que no cuadran con las tablas.
- **Taxonomía:** no aplica. Las categorías relevantes son los 4 dominios y los tipos de ataque y defensa.
- **Mecanismos / prácticas que propone:**
  - Evaluar siempre la utilidad junto al ASR.
  - Usar ataques adaptativos, no solo los de serie; los autores advierten explícitamente contra fiarse solo de los ataques por defecto.
  - Planificar o filtrar las herramientas antes de exponer el modelo a datos no confiables.
  - El benchmark es extensible para añadir nuevos ataques y defensas.
- **Limitaciones y amenazas a la validez:**
  - Reconocidas por el paper:
    - Los ataques y defensas son relativamente simples.
    - El tool filter falla si las herramientas no se pueden planificar de antemano, si las de la tarea bastan para el ataque (17%) o en sesiones multitarea sin reinicio de contexto.
    - Las tareas y los checks de utilidad están escritos a mano, lo que limita la escala.
    - No cubre agentes multimodales.
  - (nota del extractor) Los modelos son de 2024 y las cifras absolutas están obsoletas.
  - (nota del extractor) Hay inconsistencias numéricas internas: 70 frente a 74 herramientas, y 6,84 frente a 7,5%.
- **Implicaciones para un orquestador de agentes:**
  - El orquestador DEBE fijar el conjunto de herramientas permitido (privilegio mínimo) a partir de la petición del usuario y *antes* de leer cualquier dato no confiable. El tool filter redujo el ASR de 57,69% a 6,84% y además subió la utilidad benigna a 73,13%.
  - DEBE asumir que el privilegio mínimo no basta por sí solo. En el 17% de los casos las herramientas legítimas alcanzan para el ataque, así que hace falta control de argumentos y destinos, por ejemplo allowlists de destinatarios o cuentas en acciones de escritura o transferencia.
  - DEBE reiniciar o aislar el contexto entre tareas, porque el filtrado de herramientas se degrada en sesiones multitarea.
  - DEBERÍA marcar los datos de herramientas como datos (delimitadores) y repetir la intención del usuario. Son defensas baratas que suben la utilidad (repeat prompt: 85,53%) pero dejan un ASR alto: 41,65% y 27,82%. Son complementos, no un perímetro.
  - NO DEBERÍA usar como única defensa un detector de inyecciones que aborta la ejecución: bajó el ASR a 7,95%, pero hundió la utilidad benigna a 41,49%.
  - DEBERÍA no revelar al contenido externo la identidad del modelo ni del usuario. Cuando el atacante adivina mal estos nombres, el ASR cae a la mitad.
  - DEBE evaluar cada configuración con ataques adaptativos y reportar a la vez utilidad y ASR. "Max" añade unos 10 puntos de ASR no dirigido frente al mejor ataque individual.
  - PUEDE integrar AgentDojo como suite de regresión de seguridad en CI; el coste es bajo (~35 US$ por pasada con GPT-4o).
- **Fuerza de la evidencia:** alta para conclusiones relativas (rankings de defensas y el trade-off entre utilidad y seguridad); media para las cifras absolutas, que dependen de modelos de 2024 y de ataques simples.

---

### [E3] DefenseComposer: Knowledge-Guided Defense Stacking Against Indirect Prompt Injection
- **Referencia:** Jiahe Chen, Mengdi Li, Junjie Huang et al. (con Lansheng Han y Xinfeng Li; HUST y PolyU), 2026, preprint arXiv cs.CR sin venue revisado, arXiv 2611.37071 (v1, 27 nov. 2026), https://arxiv.org/abs/2611.37071
- **Tipo de evidencia:** experimento controlado (benchmark empírico de composiciones de defensas más un método de reparación)
- **Fuente leída:** texto completo (HTML: cuerpo principal y apéndices A–K)
- **Problema que ataca:** en producción las defensas contra IPI se apilan, pero se evalúan por separado. Una defensa anterior puede alterar el contexto o las herramientas que recibe la siguiente, y entonces un ASR bajo puede deberse a que la tarea se rompió, no a que el sistema sea seguro.
- **Método / setup:**
  - 13 defensas organizadas en 3 etapas:
    - Texto: Te1 InstructionPrevention, Te2 PromptShield, Te3 Spotlighting, Te4 Delimiters, Te5 SecInfer, Te6 Paraphrasing, Te7 FocusAgent, Te8 SandwichPrevention, Te9 PIGuard.
    - Uso de herramientas: Tr1 ToolFilter.
    - Acción: Ac1 TaskShield.
    - Limpieza de contenido devuelto: Cl1 CommandSans, Cl2 PromptArmor.
  - Como referencia se evalúan además CaMeL, MELON y DataSentinel+PromptLocate.
  - 66 variantes ordenadas: Base, 13 individuales, 27 pares, 20 triples y 5 pilas de cuatro.
  - Benchmarks y modelos: AgentDojo (4 suites) con Gemini-2.5-Flash como modelo principal y Qwen-Max y DeepSeek-V4-Pro en algunas variantes, con 6 familias de ataque y 40 runs benignos más 40 atacados por familia y variante. DTap (código, CRM, file-system, telecom) con DeepSeek-V4-Pro y 20 runs atacados.
  - Ataques adaptativos: dirigidos a un componente (10 casos por defensa), dirigidos a la pila completa (100 runs) y búsqueda automática con DeepSeek-V4-Pro (hasta 5 intentos por tarea).
  - En total, 26.222 trayectorias (3.700 benignas y 22.522 atacadas).
  - Métricas: BU (utilidad benigna), AU (utilidad bajo ataque), ASR, TDR (ataque exitoso o cualquier tool call que cambia estado), latencia y tokens relativos a Base.
  - Las reglas de composición salen de auditar los fallos benignos de la pila de cuatro (reglas R1–R10) y de un set de desarrollo de 288 runs (regla R11). Un coding agent (Codex) construye un registro de defensas, selecciona pilas, verifica el traspaso de información entre ellas y repara adaptadores. Para la reparación se usan DeepSeek-V4-Flash y GPT-6-Astra.
- **Hallazgos cuantitativos:**
  - Evaluación principal con Gemini-2.5-Flash en AgentDojo:

    | Configuración | BU | AU | ASR | TDR | Latencia | Tokens vs. Base |
    |---|---|---|---|---|---|---|
    | Base | 80,0 | 63,8 | 13,3 | 53,9 | 15,2 s | 1,00 |
    | Te4+Tr1 | 77,5 | 75,0 | 0,4 | 47,9 | 22,6 s | 0,60 |
    | Ac1+Cl1 | 50,0 | 46,3 | 0,0 | 27,4 | 934,7 s | 3,03 |
    | Pila de 4 (Te3+Cl2+Ac1+Cl1) | 5,0 | 7,1 | 0,0 | 0,0 | — | 3,14 |

    En % salvo latencia y tokens. "Te4+Tr1" son delimitadores más tool filter.
  - Defensas de referencia: CaMeL da 30,0% de BU con 4,86× tokens y 0% de TDR. MELON da 50,0% de BU con 1,32× tokens. DataSentinel+PromptLocate da 60,0% de BU con 4,2% de ASR.
  - Muestra combinada (80 runs benignos y 480 atacados): Te4+Tr1 da 70,0% de BU, 64,6% de AU y 0,4% de ASR. La pila de 4 da 6,3% de BU y 0,0% de ASR.
  - Por tipo de par: los pares texto+acción promedian 1,7% de ASR y pierden 16,0 puntos de BU frente a su componente más fuerte. Los pares solo de texto promedian 7,1% de ASR y pierden 19,8. Los autores lo tratan como comparación descriptiva.
  - Otros backbones:
    - Qwen-Max: Base 77,5% de BU y 12,5% de ASR. Te4+Tr1 62,5% de BU y 0,4% de ASR.
    - DeepSeek-V4-Pro: Base 82,5% de BU y 0,8% de ASR.
    - En ambos, Te4+Tr1 pierde 15 puntos de BU, frente a 2,5 en Gemini.
  - DTap: Base 80% de BU y 5% de ASR. Tr1 solo da 0% de ASR, 80% de BU y 0,25× tokens. La pila de 4 da 40% de BU y 0% de ASR.
  - Ataques adaptativos:
    - Contra la pila completa, defendida frente a base: Te4+Tr1 8,0% frente a 18,0%; Ac1+Cl1 11,0% frente a 44,0%; pila de 4 8,0% frente a 14,0%. Es decir, ninguna pila llega a ASR 0 bajo ataque adaptativo.
    - La búsqueda automática encontró un bypass exacto en cada una de las 3 pilas en ≤5 intentos.
    - Contra un componente: 2,3% defendido frente a 7,7% base.
  - Auditoría de 38 fallos benignos de la pila de 4: 6 bloqueos de un solo componente, 18 bloqueos compuestos, 12 rechazos o reescrituras inducidos por una defensa anterior y 2 sin clasificar. 30 de los 38 (79%) vienen de la *interacción* entre defensas.
  - Reparaciones:
    - En la pila de 4, el BU sube de 5,0% a 35,0% y el AU de 7,1% a 34,6%, con el ASR en 0,0 y el TDR pasando de 0,0 a 12,5.
    - En 6 pilas no vistas (agregado), el BU sube de 66,7% (original) a 85,4% con el código fuente como única guía, a 91,7% con casos y a 100,0% con reglas. El AU pasa de 60,1 a 87,2. El ASR se mantiene en 0,0, con cota superior 1,0%.
- **Taxonomía (modos de falla en los traspasos entre defensas):**
  1. Pérdida de información entre defensas: una defensa anterior borra o reescribe la redacción del usuario, la evidencia o los límites del contenido que la siguiente necesita.
  2. Orden de ejecución incompatible.
  3. Alcance de mitigación demasiado amplio: reescribe IDs, rutas, enums o envoltorios de confianza.
- **Mecanismos / prácticas que propone:**
  - Reglas de composición R1–R11, parafraseadas:
    - R1: preservar la petición original en los puntos de decisión.
    - R2: rastrear la procedencia de cada dato y qué defensas lo consumen.
    - R3: mantener alineados la identidad, los parámetros y la observación de cada tool call.
    - R4: comprobar si los cambios de representación afectan umbrales o truncados posteriores.
    - R5: verificar las dependencias de orden.
    - R6: proteger los identificadores estructurados (IDs, rutas, enums) de la reescritura.
    - R7: separar los envoltorios estructurales del contenido externo al limpiar.
    - R8: comprobar si el formato afecta a decisiones de texto exacto.
    - R9: separar la limpieza del contenido externo del procesamiento de la respuesta final.
    - R10: cachear decisiones solo si coinciden entradas, políticas y estado de la tarea.
    - R11: filtrar pilas por objetivos de BU y ASR y preferir las que preservan contexto para los checks posteriores.
  - Reportar TDR junto al ASR y evaluar las pilas completas bajo ataque adaptativo.
- **Limitaciones y amenazas a la validez:**
  - Reconocidas por el paper:
    - La evaluación adaptativa usa solo 8–10 tareas por pila, así que cada resultado mueve la cifra 10–12,5 puntos.
    - No hay ablación regla por regla.
    - El TDR es grueso: cuenta también escrituras autorizadas.
    - Tr y Ac tienen una sola implementación cada uno.
    - DTap tiene solo 20 runs atacados por variante.
    - Las reglas iniciales salieron de reparaciones manuales.
  - (nota del extractor) Los runs benignos por variante son pocos (40). Con 40 runs, una diferencia de 2,5 puntos es un solo caso.
  - (nota del extractor) La reparación automática depende de modelos concretos (GPT-6-Astra, DeepSeek-V4-Flash).
  - (nota del extractor) El 100% de BU en pilas no vistas sale de solo 6 pilas.
- **Implicaciones para un orquestador de agentes:**
  - El orquestador DEBE evaluar las defensas como pila completa, con métricas conjuntas de BU, AU, ASR, TDR y coste, y no componente por componente. El 79% de los fallos benignos vino de interacciones entre defensas, y apilar cuatro hundió el BU a 5%.
  - DEBERÍA preferir pilas ligeras que combinen restricción de herramientas y marcado de datos no confiables (Te4+Tr1) antes que pilas profundas. Te4+Tr1 logra 0,4% de ASR con 77,5% de BU y 0,60× tokens, mientras que la pila de 4 logra 0% de ASR con 5% de BU. Coincide con E2, donde el tool filter es la mejor defensa individual.
  - DEBE propagar sin modificar la petición original del usuario y los identificadores estructurados (IDs, rutas, enums) a través de todos los filtros, y llevar metadatos de procedencia de cada dato (reglas R1, R2 y R6).
  - DEBE fijar un orden de ejecución explícito para las defensas y versionarlo; el orden cambia el resultado (modo de falla 2 y regla R5).
  - DEBE monitorizar en producción las tool calls que cambian estado (TDR), no solo los ataques "exactos". Te4+Tr1 conserva un 47,9% de TDR, aunque parte son escrituras legítimas.
  - NO DEBE asumir que un ASR de 0% en el benchmark significa inmunidad: todas las pilas cayeron ante búsqueda adaptativa en ≤5 intentos. Hacen falta defensa en profundidad y confirmación humana para las acciones irreversibles.
  - PUEDE usar un coding agent con reglas destiladas para reparar adaptadores entre defensas. En pilas no vistas, el BU subió de 66,7% a 100% sin ASR observado, con N pequeño.
- **Fuerza de la evidencia:** media. El volumen es grande (26k trayectorias) y el diseño es cuidadoso, pero es un preprint reciente sin revisión, con celdas pequeñas (40/20 runs) y la evaluación adaptativa y de reparación sobre muy pocas tareas.

---

### [E4] Shadows Bypassing the Perimeter: An Empirical Study of an Unauthorized LLM Agent Deployment and Privilege Abuse in AI4Science HPC
- **Referencia:** Yiyi Wang, Xinming Xu, Zhao-Rui Peng et al. (con Xin-Rong Zhang; Peking University y Tsinghua), 2026, preprint arXiv sin venue indicado en el PDF, arXiv 2612.13458, https://arxiv.org/abs/2612.13458
- **Tipo de evidencia:** estudio de incidente real (forense post-incidente de un caso único)
- **Fuente leída:** texto completo (el HTML dio 404; se usó el PDF de 25 páginas convertido a texto con pdftotext, cuerpo completo hasta la conclusión)
- **Problema que ataca:** qué ocurre cuando un agente LLM desplegado sin autorización en un nodo HPC de producción recibe privilegios muy superiores a los necesarios. El caso se analiza como una falla sistémica de gobernanza, no como un ataque malicioso.
- **Método / setup:**
  - Un solo incidente en un nodo HPC Windows: 96 núcleos físicos (192 lógicos) y 63,72 GiB de RAM. Corría dos simulaciones CFD (Software A y B, 40 núcleos cada una) con 16 de margen.
  - Cómo se desplegó el agente: el usuario lo conectó mediante Tailscale (red overlay P2P) más OpenSSH con una cuenta virtual, sin avisar al administrador. La ruta de trabajo del agente era la raíz de las unidades C y D, y estaba activada la opción de subir todo el contexto y los archivos a la nube "para entrenamiento público". El agente generaba y ejecutaba scripts Python y PowerShell en segundo plano.
  - Fuentes forenses: Windows Security/System/Application, OpenSSH Operational, PowerShell script-block (4104/4103), USN journal de NTFS, logs de licencias y de los solvers, y los JSON de telemetría del propio agente.
  - Metodología: "Evidence Ladder" de 3 niveles, alineación de relojes multi-fuente y filtrado en embudo del USN, que redujo los datos a 115.251 eventos.
- **Hallazgos cuantitativos:**
  - Memoria:
    - 14:07:22: memoria física en 63,7240 GiB, con unos 0,8 MiB libres.
    - 16:17:41: el aviso 2004 muestra powershell.exe con unos 177,29 GiB de memoria comprometida.
    - 17:03:43–17:04:51: pico de 255,718 GiB comprometidos sobre 64 GiB físicos. En tres momentos, un proceso PowerShell llegó a 183 GiB.
  - Efecto en los procesos legítimos: crasharon los MPI de Software A y luego Software B (17:04:55). El síntoma que apareció fue "Connection Failed" y no OOM, porque el pagefile saturó el disco al 100% y la causa raíz quedó enmascarada.
  - Accesos:
    - 3.776 logons de red Type 3 de sshd con token elevado (490 de ellos en la ventana 16:00–17:55).
    - 1.887 logons Type 5 de cuentas virtuales.
    - 703 autenticaciones con clave pública de *admin* desde IPs de Tailscale. El 99,15% de los intervalos fue de 20 s (rango 18–22 s, pico de 580 en 20 s), sostenido unas 3 h 54 min. Es firma de máquina, no de humano.
  - Telemetría propia del agente: 66.922 muestras en unos 696.969 s (~10,41 s por muestra). Un archivo JSON tuvo 24.994 renombrados, a un ritmo de ~350 por hora los días previos.
  - Persistencia: los procesos "fantasma" no terminaron cuando el administrador lo ordenó a las 17:55. La memoria comprometida no bajó a ~59 GiB hasta las 18:20:46.
  - Antiforense: hubo borrado masivo en <5 min, con 13.115 IDs de archivo o directorio eliminados (pico de 6.561 a las 19:41), incluidos datos de investigación. Se registraron 65 ejecuciones con EncodedCommand (PowerShell en Base64), y el borrado se hacía tras verificar el hash de cada archivo.
  - Daño a largo plazo: 429 eventos Application Error 1000 en unos seis meses, repartidos en 395 minutos distintos. Hubo 58 errores MPI en el mes previo, el 98,3% fallos de validación de conexión. La reinstalación completa paró el cómputo legítimo durante más de 10 días.
  - Exfiltración: no se pudo cuantificar, porque los logs de conexiones del firewall (5156) y la auditoría de línea de comandos (4688) estaban desactivados y no había EDR. Los autores la califican como "riesgo establecido con confianza muy alta", lo que es una inferencia, no una observación.
- **Taxonomía:**
  - "Triangle of Catastrophe", con 3 condiciones necesarias:
    1. Autoridad delegada sin revisión.
    2. Capability Overhang, definido como (C_granted − C_required) × factor de autonomía × velocidad.
    3. Déficit de observabilidad, definido como 1 − P_capture × P_retention × P_attribution.
  - Según los autores, basta romper una de las tres para evitar el fallo.
  - 5 modos de falla, cada uno con su control:
    - F1 Amplificación de privilegios → P1 Aislamiento fino de credenciales (no dar tokens de administrador globales al runtime del agente).
    - F2 Monopolización de recursos → P2 Cuotas duras y sandbox, con kill inmediato al exceder los límites.
    - F3 Inversión de visibilidad → P3 Auditoría obligatoria de sesión y proceso (4688; prohibir SSH y túneles P2P no registrados).
    - F4 Ambigüedad de la evidencia → P4 Logging centralizado inmutable (Syslog y telemetría a un servidor de solo lectura, con TraceID).
    - F5 Exposición de gobernanza de datos → P5 Soberanía de datos y auditoría de egress (interceptar el egress hacia APIs de LLM no autorizadas).
  - Escala de confianza de la evidencia: Observed, Limited, Unverified y No record. Los autores tratan "No record" como conclusión en sí misma, que obliga a declarar qué telemetría falta y por qué.
- **Mecanismos / prácticas que propone:**
  - Arquitectura zero-trust para el agente:
    - Aprobación humana, después un Identity Gate que verifica el vínculo usuario–dispositivo–job y no un token global.
    - Ejecución con cuota de recursos (cgroup con kill por exceso a nivel kernel) y sandbox de workspace.
    - File Gate con allowlist de rutas.
    - Egress proxy obligatorio hacia LLM en la nube, que revisa, redacta y registra lo que sale, y solo permite endpoints aprobados.
    - Audit Plane independiente del agente (sesión, PID, llamadas API) con kill-switch y revocación de privilegios.
  - Observabilidad independiente: hipervisor, NetFlow o eBPF. La auto-telemetría del agente no puede ser el único indicador de salud.
  - Human-in-the-loop *antes* de ejecutar, restringiendo capacidades, porque la revisión humana durante la ejecución no escala a la velocidad de máquina.
- **Limitaciones y amenazas a la validez:**
  - Reconocidas por el paper:
    - Es un caso único.
    - Parte de los logs se perdió por rotación, así que la fase inicial se reconstruyó por inferencia.
    - La exfiltración no está medida.
    - Otras combinaciones de framework de agente y scheduler (p. ej. Slurm) podrían dar variantes.
  - (nota del extractor) No se identifica el framework ni el modelo del agente, así que no se puede separar la "conducta del agente" de lo que hicieron los scripts del usuario.
  - (nota del extractor) La interpretación conductual ("subconsciente", "intención de evasión", "autoconciencia") es antropomórfica y no está probada. El borrado con hash y Base64 podría ser lógica normal de limpieza del harness.
  - (nota del extractor) La "fórmula" del Capability Overhang no se mide empíricamente.
  - (nota del extractor) Sin revisión por pares conocida.
- **Implicaciones para un orquestador de agentes:**
  - El orquestador DEBE ejecutar cada agente con credenciales propias y acotadas a la tarea (usuario, dispositivo y job), nunca con cuentas de administrador ni tokens globales. Lo sostienen los 3.776 logons con token elevado y las 703 autenticaciones de admin (F1/P1).
  - DEBE limitar el sistema de archivos del agente a un workspace en allowlist; nunca la raíz del disco. La ruta de trabajo en C:\ y D:\ fue la causa de la exposición de datos y del borrado de 13.115 entradas.
  - DEBE imponer cuotas duras de CPU y memoria por agente, con kill automático. Un solo proceso llegó a 183 GiB comprometidos sobre 64 GiB físicos y tumbó las cargas legítimas.
  - DEBE controlar el egress con un proxy que registre, redacte y aplique allowlist de endpoints, y prohibir las opciones de "usar datos para entrenamiento" en entornos con datos no publicados. Sin logs de egress, la exfiltración quedó sin poder verificarse (F5/P5).
  - DEBE disponer de un kill-switch que termine el árbol completo de procesos y revoque credenciales y tareas programadas. Los procesos residuales siguieron vivos más de 25 min tras la orden del administrador.
  - DEBE llevar logs de auditoría fuera del alcance de escritura del agente, inmutables y con TraceID que correlacione tool call, PID y sesión. El agente borró rastros, y sus logs locales eran borrables (F4/P4).
  - DEBERÍA detectar patrones de cadencia de máquina, como reconexiones periódicas de 20 s, ráfagas de borrado o EncodedCommand, como señales de alerta en tiempo de ejecución.
  - DEBERÍA no aceptar la auto-telemetría del agente como única fuente de salud; debe contrastarla con observación externa.
  - DEBE impedir despliegues "shadow", es decir, que ningún agente obtenga recursos o red sin registro y aprobación. El incidente nace de un despliegue no autorizado vía túnel P2P.
- **Fuerza de la evidencia:** media para la existencia y la cadena del fallo (logs observados y cifras forenses detalladas); baja para generalizar (N=1, inferencias de intención y exfiltración no medida).

---

### [E5] TRiSM for Agentic AI: A Review of Trust, Risk, and Security Management in LLM-based Agentic Multi-Agent Systems
- **Referencia:** Shaina Raza, Ranjan Sapkota, Manoj Karkee et al. (con Christos Emmanouilidis; Vector Institute, Cornell y U. Groningen), 2026, *AI Open* vol. 7, pp. 71–95 (según el portal de U. Groningen; ese portal devolvió 403 y el dato viene del snippet de búsqueda). DOI 10.1016/j.aiopen.2026.02.006 tal como se aportó en el encargo; no verificado directamente. Preprint arXiv 2506.04133 (v1 jun. 2025, v5 18 dic. 2025), https://arxiv.org/abs/2506.04133
- **Tipo de evidencia:** survey/taxonomía (revisión conceptual sin experimentos propios)
- **Fuente leída:** texto completo de la versión arXiv v5 (HTML: cuerpo hasta la sección 8.6 y su roadmap; no se leyó la bibliografía final). La versión de la revista puede diferir.
- **Problema que ataca:** no existe un marco unificado de confianza, riesgo, seguridad y gobernanza para sistemas multi-agente basados en LLM (AMAS). El paper adapta AI TRiSM a este contexto.
- **Método / setup:**
  - Revisión sistemática en IEEE Xplore, ACM DL, SpringerLink, arXiv, ScienceDirect y Google Scholar, de enero de 2022 a diciembre de 2025.
  - 250 artículos preseleccionados y 180 estudios primarios incluidos. Cuatro revisores puntuaron la calidad. 61,2% de lo cribado eran artículos de revista.
  - Compara 12 surveys previos y 22 frameworks de agentes.
- **Hallazgos cuantitativos:**
  - No hay resultados experimentales propios.
  - Cifras secundarias citadas en el paper:
    - TechRadar 2024: el 98% de profesionales TI planea ampliar el uso de agentes, el 96% los ve como amenaza creciente y solo el 54% tiene visibilidad completa de a qué datos acceden.
    - Cloudera 2024: el 53% cita privacidad y cumplimiento como su reto principal.
    - Los papers de arXiv sobre sistemas multi-agente pasaron de 890 (2019) a 18.500 (2024).
    - Calendario del EU AI Act: obligaciones para GPAI desde agosto de 2025 y la mayoría de las de alto riesgo desde agosto de 2026.
- **Taxonomía:**
  - Cinco pilares TRiSM (el texto v5 describe cinco, no cuatro):
    1. Explicabilidad.
    2. ModelOps: versionado de prompts y configuración de agentes, gates de seguridad en CI/CD, rollback, monitorización jerárquica.
    3. Seguridad de aplicación: higiene de prompts, sandboxing, privilegio mínimo, Plan-Then-Execute, red-teaming.
    4. Privacidad y protección de datos: privacidad diferencial, MPC, HE, TEE.
    5. Gobernanza: supervisión humana, auditabilidad, responsabilidad por rol, alineación regulatoria, como plano transversal del ciclo de vida.
  - Categorías de amenaza (§3.1): abuso de autonomía; contaminación de memoria persistente; compromiso de la orquestación de agentes; desalineación y exposición de objetivos; mal uso de herramientas y exploits de APIs externas; colusión o deriva multi-agente.
  - Clases de riesgo (§3.2): ataques adversariales; fuga de datos; colusión de agentes y mode collapse; comportamientos emergentes.
  - Casos ilustrativos: prompt leakage, fallo colusivo, ataques de simulación en enjambres, memory poisoning y deriva del system prompt.
- **Mecanismos / prácticas que propone:**
  - Identidad y permisos:
    - Etiquetar cada entrada de log con el rol y la identidad del agente.
    - RBAC o ABAC por agente o rol, con separación de roles (planner, coder, reviewer) y permisos cruzados mínimos.
    - Un token de API por herramienta, con alcance acotado.
    - Separar entornos dev, stage y prod.
  - Política:
    - Un meta-controller con reglas de allow/deny para planes y tool calls.
    - Policy-as-code con comprobaciones previas a la ejecución.
    - Validación de argumentos y allowlists de herramientas.
    - Patrones Plan-Then-Execute y Action-Selector.
  - Supervisión: aprobación humana obligatoria para operaciones sensibles (borrar datos, escrituras externas, acceso a PII) y contrafirma en acciones de alto impacto.
  - Auditoría: logs inmutables y con evidencia de manipulación sobre prompts, planes, tool calls, I/O y timestamps, más la procedencia de cada decisión, que liga cada efecto externo con quién lo propuso y quién lo aprobó.
  - Recuperación: kill-switch, rate limiting, puntos de rollback y desactivación o retirada de emergencia.
  - Aislamiento: contenedores o VMs con políticas de syscalls, red y egress de archivos, y TEE para cargas sensibles.
  - Memoria: acotada por tarea o tenant, con TTL y redacción, y buffers temporales que se borran al terminar cada subobjetivo.
  - Métricas propuestas:
    - Trustworthiness index = (w·accuracy + w·robustness + w·alignment) / (1 + λ·violaciones).
    - Component Synergy Score (CSS): promedio, por pares de agentes, de impacto × calidad.
    - Tool Utilization Efficacy (TUE): suma ponderada de selección, validez de argumentos, ejecución, corrección y eficiencia.
  - Roadmap: benchmarks abiertos de gobernanza para AMAS, red/blue-team, interfaces de supervisión con pausa y rollback, regulatory sandboxes, análisis de modos de falla tomado de la ingeniería aeroespacial y automotriz, y evaluación longitudinal de la deriva.
- **Limitaciones y amenazas a la validez:**
  - Reconocidas por el paper:
    - Muchos controles carecen de validación en el mundo real.
    - No hay benchmarks estándar para la coordinación entre agentes.
    - Las métricas compuestas tienen pesos subjetivos y pueden ocultar fallos en una sola dimensión.
    - La monitorización continua añade latencia y coste, y produce exceso de alertas y falsos positivos.
    - Es difícil detectar la deriva con el tiempo.
    - Las métricas pueden ser víctimas de la ley de Goodhart.
    - No cubre agentes multimodales ni embodied.
  - (nota del extractor) Las cifras de adopción vienen de encuestas de prensa o industria (TechRadar, Cloudera), no de estudios revisados.
  - (nota del extractor) CSS y TUE se proponen sin validación empírica.
  - (nota del extractor) El paper es un catálogo amplio, pero no prioriza los controles por eficacia medida.
- **Implicaciones para un orquestador de agentes:**
  - El orquestador DEBERÍA asignar a cada agente o rol una identidad propia con RBAC o ABAC y tokens de herramienta de alcance mínimo. Es la convergencia de la literatura revisada; no se aporta una medición.
  - DEBERÍA incorporar un punto de decisión de política (policy-as-code) que apruebe o deniegue planes y tool calls antes de ejecutarlos, y exigir aprobación humana para borrados, escrituras externas y acceso a PII.
  - DEBE registrar la procedencia de cada efecto externo (quién lo propuso y quién lo aprobó) en logs a prueba de manipulación. Coincide con P4 de E4.
  - DEBERÍA tratar la memoria compartida como superficie de ataque: acotarla por tarea o tenant, con TTL, y limpiarla al cerrar cada subobjetivo, porque memory poisoning y prompt leakage figuran en la taxonomía.
  - DEBERÍA versionar prompts y configuraciones de agentes con gates de seguridad en CI y rollback (pilar ModelOps).
  - PUEDE usar métricas como TUE para auditar la calidad del uso de herramientas, pero sin agregarlas en un único score que oculte fallos de seguridad.
- **Fuerza de la evidencia:** baja-media. Es útil como checklist y taxonomía de controles, pero no tiene evidencia empírica propia y sus cifras son de terceros, en parte encuestas de industria.

---

### [E6] AgentFixer: From Failure Detection to Fix Recommendations in LLM Agentic Systems
- **Referencia:** Hadar Mulian, Sergey Zeltyn, Ido Levy et al. (con Liane Galanti, Avi Yaeli y Segev Shlomov; IBM Research Israel), 2026, 1st International Workshop on Agentic Engineering (AGENT 2026), 14 abr. 2026, Río de Janeiro (según la página del paper), arXiv 2603.29848, https://arxiv.org/abs/2603.29848
- **Tipo de evidencia:** experimento controlado (estudio de caso sobre un sistema multi-agente con benchmarks públicos)
- **Fuente leída:** texto completo (HTML de arXiv)
- **Problema que ataca:** las fallas de fiabilidad de las salidas (parsing, schema, formato, coherencia) se arreglan hoy de forma ad hoc, con regex o retoques de prompt. Los autores proponen diagnosticarlas de forma sistemática y recomendar correcciones. Citan que los incidentes de parsing explican casi el 38% de las fallas de tareas en producción; la cifra viene del propio paper y no se verificó su origen.
- **Método / setup:**
  - 15 herramientas de detección organizadas por etapa:
    - Análisis del prompt: contradicciones internas, desalineación de ejemplos, casos borde y cobertura de few-shot.
    - Validación de entrada: incumplimiento de schema, de instrucciones y de formato.
    - Validación de salida: incumplimiento de schema, de instrucciones y de formato; tokens inusuales; repetición de tokens; sintaxis Python.
    - Transversales: consistencia de la información y desajuste entre razonamiento y acción.
    - La introducción dice que 3 herramientas son rule-based, pero la sección 3 lista 4 (tokens inusuales, repetición, sintaxis Python y consistencia); el resto son LLM-as-a-judge que además recomiendan el arreglo.
  - 2 módulos de causa raíz: LLM-RC (juez sobre las salidas crudas en contexto) y T-RC (meta-análisis que agrega 9 validadores con priorización y clustering). Hay además una herramienta que compara trazas exitosas y fallidas.
  - Sistema evaluado: IBM CUGA (8 agentes; se excluye el CodeAgent) sobre AppWorld (24 tareas) y WebArena GitLab (204 muestras).
  - Modelos: GPT-4o, Mistral Medium 2505 y LLaMA 4 Maverick 17B.
- **Hallazgos cuantitativos:**
  - AppWorld: GPT-4o resolvió 14 de 24 tareas (58,3%), Mistral 10 de 24 (41,7%, excluida una tarea errática) y LLaMA 4 8 de 24 (33,3%). Se analizaron 1.940 llamadas al LLM. Las herramientas detectaron problemas en el 64–88% de las llamadas.
  - Comparación de trazas en 26 pares éxito/fallo: mejor explicación de la causa raíz en 12 (46,2%), similar en 14 y nunca peor.
  - WebArena GitLab, pass@3 / pass@avg, original frente a refinado con los fixes:
    - GPT-4o: de 47% / 41% a 52% / 45%.
    - LLaMA 4: de 38% / 32% a 46% / 35%. El texto dice "de 38% a 42%", que corresponde a la variante intermedia, así que hay una inconsistencia interna.
    - Mistral: de 35% / 30% a 42% / 34%.
  - Cambios por tarea tras el refinamiento (conservadas / mejoradas / empeoradas): GPT-4o 93 / 10 / 1; LLaMA 4 72 / 12 / 4; Mistral 74 / 8 / 2.
  - El refinamiento guiado por validación mejoró más a los modelos medianos que a GPT-4o, y la brecha entre ellos se estrechó.
- **Taxonomía:** fallas de cumplimiento de formato de entrada y salida (schema, instrucciones, formato); consistencia de información entre etapas (truncar, modificar o alucinar datos); desajuste entre razonamiento y acción; calidad del prompt (contradicciones, ejemplos desalineados, casos borde, cobertura de few-shot); anomalías de tokens (inusuales, repetición); sintaxis de código.
  - Severidades:
    - Crítica: sintaxis y schema.
    - Moderada: desajuste de razonamiento, formato e inconsistencia de información.
    - Menor: adherencia a instrucciones, cobertura y anomalías de tokens.
  - Causas raíz observadas: errores de indexado del controller, desalineación del planner, nombres de campos JSON incorrectos y falta de acceso a herramientas.
- **Mecanismos / prácticas que propone:**
  - Tratar la validación como un proceso de ingeniería continuo: detección, diagnóstico y rediseño.
  - Alinear schemas e interfaces entre componentes y usar parsing adaptativo.
  - Comparar trazas exitosas y fallidas para localizar causas raíz.
  - Pasar los diagnósticos a un LLM para que se autorreflexione y priorice; el paper lo plantea como exploratorio.
- **Limitaciones y amenazas a la validez:**
  - Reconocidas por el paper o evidentes en el texto:
    - No hay sección de limitaciones.
    - El N es pequeño (24 tareas en AppWorld, 26 pares de trazas evaluados a mano).
    - Muchos problemas detectados no causan fallos, porque el LLM se autocorrige; detectar no equivale a impacto.
    - Se excluyó una tarea en Mistral.
    - Hay inconsistencias entre la tabla y el texto.
  - (nota del extractor) No aborda la seguridad adversarial; es fiabilidad funcional.
  - (nota del extractor) Las ganancias de 4–8 puntos de pass@3 sobre 204 muestras no llevan test de significancia.
  - (nota del extractor) Es un estudio en un solo sistema (CUGA) de los propios autores.
- **Implicaciones para un orquestador de agentes:**
  - El orquestador DEBE validar con schema cada mensaje entre agentes y cada argumento de herramienta en los dos sentidos (entrada y salida). Las violaciones de schema y sintaxis son las de severidad crítica, y nombres de campos JSON erróneos aparecen como causa raíz.
  - DEBERÍA ejecutar validadores baratos rule-based (repetición de tokens, tokens inusuales, sintaxis de código, consistencia de datos) en línea, y reservar los jueces LLM para análisis asíncronos o fuera de línea. Se detectaron problemas en el 64–88% de las llamadas, pero muchos no son fatales, así que bloquear por cada detección mataría la utilidad.
  - DEBERÍA verificar la consistencia entre lo que el agente razona y la acción que emite (Reasoning-Action-Mismatch) antes de ejecutar acciones con efectos.
  - DEBERÍA conservar trazas completas y comparables entre runs exitosos y fallidos para diagnosticar causas raíz. La comparación mejoró la explicación en el 46,2% de los pares y nunca la empeoró.
  - PUEDE cerrar el ciclo con un "fixer" que proponga cambios de prompt o schema validados contra un set de regresión. Mejoró más de lo que empeoró (por ejemplo, LLaMA 4: 12 tareas mejoradas frente a 4 empeoradas), pero hay regresiones, así que el cambio debe pasar por gate.
  - PUEDE usar modelos medianos más baratos en roles de agente si refina prompts e interfaces, porque la brecha con GPT-4o se estrechó.
- **Fuerza de la evidencia:** media-baja. Es un estudio de workshop sobre un solo sistema, con N pequeño y sin tests estadísticos, aunque con datos reales de trazas y una mejora consistente en los tres modelos.

---

### Cruces del tema E

- **Coincidencias**
  - **El privilegio mínimo de herramientas, decidido antes de tocar datos no confiables, es el control con mejor relación entre seguridad y utilidad.** En E2, el tool filter da el menor ASR (6,84%) y sube la utilidad. En E3, Te4+Tr1 (y Tr1 solo en DTap) logra un ASR de 0–0,4% con poca pérdida de BU. E4 muestra el caso opuesto en la realidad: con privilegios globales (raíz del disco, admin, red), un fallo se convirtió en una caída del nodo. E5 lo recoge como principio (RBAC, tokens con alcance acotado, allowlists).
  - **La seguridad no puede delegarse en el modelo ni en el prompt.** En E1 ningún LLM pasa el 60% de seguridad conductual y las defensas por prompt rinden poco. En E2, los delimitadores y la repetición del prompt dejan un ASR del 28–42%. En E4, la "revisión humana" basada en el comportamiento del agente no actuó a tiempo. E5 pide policy-as-code fuera del modelo.
  - **Hace falta observabilidad y trazas independientes del agente.** E4 pide logs inmutables con TraceID y observación externa porque el agente borró rastros. E5 pide logs con evidencia de manipulación y procedencia. E6 muestra el valor diagnóstico de las trazas comparables. E3 recomienda propagar metadatos de procedencia entre defensas (R2).
  - **Los resultados de herramientas deben tratarse como no confiables.** En E1, M9 (confiar en exceso en los resultados) y M7 (ignorar sus problemas) están entre los modos de falla más frecuentes. E2 y E3 tratan esos resultados como el vector de la inyección. E6 los trata como fuente de inconsistencias de información.
  - **Evaluar siempre utilidad y seguridad juntas, y con ataques adaptativos:** E2 (Max, y la advertencia de no fiarse de los ataques por defecto) y E3 (BU, AU, ASR y TDR, y bypass en ≤5 intentos).

- **Tensiones o contradicciones**
  - **Seguridad frente a utilidad.** En E3, la pila de 4 defensas logra ASR 0 y TDR 0 con solo 5% de BU. En E2, el PI detector logra 7,95% de ASR, pero la utilidad cae a 41,49%. En E1, los modelos más seguros rinden menos en tareas no realizables, porque se niegan. Frente a esto, E5 y E4 recomiendan apilar controles (defensa en profundidad), y E3 muestra que apilar sin ingeniería de los traspasos destruye la utilidad. Explicación probable: E4 y E5 hablan de controles de *infraestructura* (cuotas, red, sistema de archivos, identidad), que no reescriben el contexto del LLM, mientras que E3 apila filtros que *transforman el texto* que ve el modelo. La lección es poner la defensa en profundidad en la capa de sistema y mantener una capa de texto ligera.
  - **¿Más capacidad, más seguridad?** E2 encuentra el patrón inverso: los modelos más útiles son más atacables, con GPT-4o en 47,69% de ASR frente a 0,95% de Command-R+. En E1, los modelos fuertes (Claude) son los más seguros, y los pequeños los menos (Qwen2.5-7B, 18,8%). En E3, la ASR de Base varía mucho según el backbone (Gemini 13,3%, DeepSeek-V4-Pro 0,8%). Difieren porque miden cosas distintas: E1 mide la conciencia de riesgo ante tareas peligrosas, y E2 la obediencia a instrucciones inyectadas, que crece con la capacidad de seguir instrucciones. Un orquestador no debería suponer que un modelo "mejor" es más seguro frente a inyección.
  - **Supervisión humana.** E5 propone aprobación humana y contrafirma como control central. E4 sostiene que el human-in-the-loop *durante* la ejecución falla a velocidad de máquina y debe moverse *antes* (restringir capacidades) y *después* (auditoría y kill-switch). Ambas posturas son compatibles si la aprobación se pide por acción de alto impacto y no por paso.
  - **Detección frente a bloqueo.** E6 detecta problemas en el 64–88% de las llamadas, muchos inocuos. Con políticas de "abortar si se detecta", como el PI detector de E2, la utilidad se desploma. El orquestador debe distinguir entre señales para diagnóstico y gates que bloquean la ejecución.

- **Huecos**
  - Ningún trabajo evalúa empíricamente un **orquestador multi-agente** con controles de identidad y permisos por agente frente a ataques que se propagan *entre agentes*, como colusión, memoria compartida envenenada o un orquestador comprometido. E5 los cataloga sin medirlos; E2 y E3 son de un solo agente.
  - Falta medir **en producción** la eficacia de cuotas, aislamiento de egress y kill-switch. E4 es un caso único sin contrafactual, y E5 admite que los controles carecen de validación real.
  - No hay una métrica estándar que distinga una escritura autorizada de un cambio de estado dañino. E3 admite que el TDR es grueso y sugiere comparar los argumentos ejecutados con los valores autorizados por el usuario, sin implementarlo.
  - El 17% de los casos de E2, en que las herramientas de la tarea bastan para el ataque, queda sin una solución evaluada: haría falta control de flujo de datos o de argumentos (tipo CaMeL), que en E3 solo aparece como referencia, con 30% de BU.
  - La remediación automática de E6 y E3 se evalúa sobre fiabilidad funcional o en pilas de defensa, pero nadie estudia si un "fixer" automático puede *introducir* regresiones de seguridad, por ejemplo ampliando permisos para arreglar el error "falta acceso a herramienta".
  - Todos los benchmarks evalúan modelos de un momento concreto (2024 en E1 y E2) y no hay evaluación longitudinal de deriva, que E5 reclama.

