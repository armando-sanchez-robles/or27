# Inteligencia artificial determinista: evidencia para diseñar un orquestador de agentes

**Versión robusta, con texto completo · 18/12/2026**

- **Fuentes de búsqueda:** OpenAlex, arXiv, Semantic Scholar (devolvió 429, sin aporte), Crossref, PubMed, Europe PMC, Google Scholar (vía SerpApi) y CORE (sin resultados pertinentes).
- **Corpus:** 22 fuentes leídas en texto completo y extraídas a fichas. Las fichas completas están en el anexo (§7).
- **Estado de revisión:** casi todo son preprints de 2025-2026 sin revisión por pares. Las excepciones son C5 y C6 (revistas) y D3 (revista de bajo perfil).

---

## 0. Instrucciones para el modelo que consuma este documento

1. **Cómo citar.** Cada afirmación lleva IDs entre corchetes ([A1], [C4]…) que remiten a las fichas del anexo. Antes de usar una cifra en una decisión de diseño, verifica su ficha: allí están el contexto, el tamaño muestral y las discrepancias detectadas.
2. **Niveles de obligación.** **DEBE** indica evidencia convergente de varias fuentes o una consecuencia lógica directa. **DEBERÍA** indica evidencia razonable con salvedades. **PUEDE** indica una opción útil con evidencia débil o específica de un dominio.
3. **Las cifras dependen del contexto** (modelo, versión, fecha, hardware, motor). No las generalices. Las que conviene citar como *ilustración* y no como *medición* son:
   - las Tablas 2 y 4 de D1, que son **simuladas**;
   - los números de la "réplica" de D3, que no son fiables.
4. **"Determinista" tiene al menos cinco sentidos** (§1.1). Declara siempre en cuál lo usas.
5. **Lo que el documento no dice:** que determinista equivalga a correcto, seguro o representativo. La reproducibilidad es condición para auditar, no prueba de calidad.
6. **Errores de las fuentes ya corregidos aquí.** Al leer los textos completos se encontraron discrepancias internas. El valor correcto está en cada ficha y el resumen en §1.3.

---

## 1. Marco

### 1.1 Cinco sentidos de "IA determinista"

| # | Sentido | Ejemplo | ¿Relevante para orquestadores? |
|---|---|---|---|
| i | **Bit a bit en la ejecución del LLM**: misma entrada, mismos bytes de salida | Kernels invariantes al lote [B1], TBIK [B3], FP32/LayerCast [D5] | Sí, pero solo si autoalojas la inferencia |
| ii | **Decodificación greedy / temperature=0** | Configuración habitual de las APIs | Es un mito: no garantiza (i) [A1–A5, C4, D5] y ya no siempre está disponible [A5] |
| iii | **Reproducibilidad distribucional o semántica**: las salidas varían, pero las estadísticas o el significado se mantienen | Taxonomía de D1 | Sí, es la base de la evaluación |
| iv | **Determinismo arquitectónico**: el LLM propone o traduce, y un componente determinista ejecuta, decide o verifica | C1, C2, C3, C4, C6; filtro D2 | **Sí. Es el patrón principal** |
| v | **"Deterministic AI" de la teoría de control** (escuela de Sands): control por modelos físicos | D4 | No. Solo comparte el nombre |

### 1.2 Corpus y fuerza de la evidencia

| ID | Fuente | Tipo | Fuerza |
|---|---|---|---|
| A1 | Atil et al., *Non-Determinism of "Deterministic" LLM Settings*, arXiv 2408.04667 | Empírico, 5 modelos × 8 tareas × 10 corridas | Media-Alta |
| A2 | Klishevich et al., *Measuring Determinism in LLMs for Code Review*, arXiv 2502.20747 | Empírico, 70 commits × 5 corridas | Baja-Media |
| A3 | Nicholson, *Quantifying non-deterministic drift*, arXiv 2601.19934 | Empírico, autora única | Baja (incoherencias) |
| A4 | Fu et al., *Token Probabilities Expose LLM Nondeterminism*, arXiv 2601.06118 | Empírico, 4 GPU, 50 corridas | Media |
| A5 | Tamba, *Grader Non-Determinism After the Withdrawal of Sampling Controls*, arXiv 2606.26185 | Empírico, 4,760 llamadas + sondeo de APIs | Media |
| B1 | He / Thinking Machines Lab, *Defeating Nondeterminism in LLM Inference*, 2025, DOI 10.64434/tml.20250910 | Informe técnico con código abierto | Media-Alta |
| B2 | Zhao et al., *CoRun*, arXiv 2608.14376 | Sistemas | Media-Baja |
| B3 | Zhang et al., *TBIK: Deterministic Inference across TP Sizes*, arXiv 2511.17826 | Sistemas + teorema | Media-Alta |
| B4 | Balusamy y Mohan, *Deterministic Split-K for LoRA*, arXiv 2611.10334 | Kernel + estudio causal | Media |
| B5 | Qiang et al., *DASH*, arXiv 2601.21824 | Kernels de entrenamiento | Media |
| B6 | Alves et al. (Eigen Labs), *EigenAI*, arXiv 2602.00182 | White paper comercial (cripto) | Baja-Media |
| C1 | Kim y Ailamaki (EPFL), *Confining Nondeterminism*, arXiv 2607.10508 | Visión, sin datos | Baja empírica / Alta conceptual |
| C2 | Sójka y Kowalczyk, *DACL: Neuro-Symbolic Legal Adjudication*, arXiv 2605.02472 | Empírico industrial | Media |
| C3 | Li et al., *CPUNeSy*, arXiv 2609.37490 | Empírico + formal, 5 suites | Media-Alta |
| C4 | Suzuki, *Medical device document assessment… deterministic*, arXiv 2610.21300 | Empírico de reproducibilidad | Alta en reproducibilidad / nula en corrección |
| C5 | Arriola-Montenegro et al. (Mayo Clinic), *AnemiaCare HDs*, Front. AI 2025, DOI 10.3389/frai.2025.1728320 | Simulación | Baja |
| C6 | Prenosil et al., *Neuro-symbolic AI for auditable extraction*, Commun. Med. 2025, DOI 10.1038/s43856-025-01194-x | Retrospectivo con datos reales | Media-Baja |
| D1 | Joshi et al., *Stochastic CHAOS*, arXiv 2601.07239 | Posición + experimentos (parte simulada) | Media-Baja |
| D2 | Bruscagini de Lima et al., *AETHON*, arXiv 2612.02318 | Empírico de seguridad (resultado negativo) | Media |
| D3 | Melnyk, *Bounded Determinism*, TAJET 8(03), 2026 | Comentario y marco conceptual | Baja empírica / Media conceptual |
| D4 | Sands (ed.), *Deterministic Artificial Intelligence*, IntechOpen 2020, DOI 10.5772/intechopen.81309 | Libro de control | Fuera de dominio |
| D5 | Yuan et al., *Numerical Sources of Nondeterminism in LLM Inference*, arXiv 2506.09501 | Empírico factorial con código | Alta |

### 1.3 Correcciones respecto al primer resumen (basado en abstracts) y a las propias fuentes

| Fuente | Qué decía | Qué es correcto |
|---|---|---|
| A1 | "Brecha de hasta 70%" | 72% (Tabla 2: Mixtral, college math). Además, el texto invierte el sentido de TARr para GPT-3.5, y una celda muestra TARa < TARr, lo cual es imposible |
| A4 | "Rango 0.1–0.9" (abstract) | 0.2–0.8 (cuerpo y conclusión) |
| C3 | "+13.9 / +4.9 puntos" | Se miden contra RAG, no contra el modo nativo. Además, esa ganancia viene del fallback no certificado, no del canal certificado |
| C2 | Reducción de costo de ">90%" y ">95%" | Lo medido son 9.9× menos tokens, es decir, ~90% |
| D2 | "69.9% de benignos rechazados" | Es la cifra de NotInject. El FPR agregado (pooled) es 0.6567 y el macro 0.6924 |
| C6 | — | Los porcentajes de PSA (96.6% y 98.1%) están intercambiados entre el abstract y Results |
| D5 | Divergencia FP32 de 2.2% en el texto | La tabla dice 5.80% |
| D3 | LayerCast "+34% de memoria" | Es un ahorro de 34% frente a FP32 |
| C5, C6 | Se llaman "deterministas" | No midieron repeticiones: C5 usa un custom GPT a temperatura 0 declarada; C6 usa GPT-4 a temperatura 1 con una sola ejecución |

---

## 2. Hallazgos y principios

### P1. temperature=0 (o greedy, o una semilla fija) NO produce salidas repetibles en APIs alojadas — DEBE asumirse
- **[A1]** Diferencias de exactitud de 5–15% entre corridas idénticas. TARr@10 (respuestas crudas idénticas en 10 corridas) llega a 0.0% en varios casos. Ningún modelo es repetible en todas las tareas.
- **[A3]** Con gpt-4o-mini a T=0, el 24% de las salidas son únicas (evidencia débil).
- **[A2]** La correlación test-retest va de 0.72 a 0.95 según el modelo, con un mínimo de 0.38 en un ítem.
- **[C4]** Hubo 14 despliegues comerciales con temperatura 0, seed 0 y JSON-schema. Ninguno dio salida idéntica, y 12 de 14 cambiaron el label. La probabilidad de que cambie el label llegó a 0.137. claude-opus-5-5 tuvo 0.081 vía API y 0.080 vía Bedrock. El **mismo modelo** varía según la ruta: Haiku 4.5 cambió 4/70 vía API y 0/70 vía Bedrock.
- **[D5]** Incluso con greedy en BF16 y un modelo local, cambiar GPU, número de GPU o tamaño de lote mueve la exactitud hasta ~9 pp en AIME'24 y produce divergencia de salida en el 99.6% de los casos de MATH500.
- **Causa** ([B1], [A4], [D5]): la suma en punto flotante no es asociativa, y el orden de reducción depende del **tamaño del lote** (que a su vez depende de la carga del servidor), del grado de paralelismo tensorial, del kernel y de la precisión. B1 muestra que el forward pass es determinista entre ejecuciones; lo que falla es la **invariancia al lote**.
- **Implicación:** nunca uses igualdad de cadenas, ni la suposición "misma llamada = misma respuesta", como mecanismo de control, verificación o caché semántica.

### P2. Los controles de muestreo están desapareciendo — DEBE diseñarse sin depender de ellos
- **[A5]**, sondeo de octubre-noviembre de 2026:
  - En Anthropic, con la API 2026-10-21, los 15 modelos probados rechazan `temperature`. Los modelos actuales tampoco exponen logprobs.
  - En OpenAI chat completions, los modelos actuales solo aceptan temperature=1 y no dan logprobs.
  - En OpenAI Responses, `temperature=0` con `reasoning.effort=none` se acepta en 7 modelos, pero que se acepte no prueba que se aplique.
- **[C4]** Reducir el razonamiento **aumentó** la variación en 7 de 8 despliegues: gpt-6-luna pasó de 14 a 42 cambios de label en 70 ítems.
- **Implicación:**
  - El orquestador DEBE capturar los errores 400 por parámetros obsoletos y degradar de forma controlada.
  - DEBE registrar los parámetros **efectivamente aceptados**.
  - La variabilidad debe tratarse como un dato de entrada del diseño, no como un parámetro que se puede ajustar.

### P3. La variación se concentra en decisiones reñidas, salidas largas y evidencia citada — DEBERÍA instrumentarse ahí
- **[A4]** La variación de probabilidad es despreciable cerca de 0 o 1 y significativa en el rango 0.2–0.8, por la saturación del softmax. Lo frágil son los puntos donde el modelo duda: elegir herramienta, responder sí/no, asignar etiqueta.
- **[A1]** La estabilidad empeora al crecer la longitud de salida. **[D5]** La variación se amplifica en cadenas de razonamiento largas.
- **[C4]** Los pasajes citados varían más que el label, hasta 3× más. Ejemplo con claude-opus-5-5: el label cambió en 11/70 y los pasajes en 23/70.
- **[A5]** Los ítems frontera tienen entropía alta (H medio de 0.763 en los 45 confirmados). La frontera es propia de cada juez y **no se hereda** entre modelos: el Jaccard entre los conjuntos de Opus 5.5 y gpt-6.1-sol fue 0.047.
- **Implicación:**
  - Mantén cortas las salidas de decisión y con espacio cerrado (enums).
  - Mide la estabilidad sobre la respuesta parseada (TARa) y también sobre la evidencia.
  - Dispara votación o escalado solo donde haya duda.

### P4. El determinismo bit a bit es alcanzable, pero solo en autoalojamiento y dentro de una "huella" fija — DEBERÍA usarse solo donde se exija
- **Técnicas y costos:**

  | Técnica | Qué resuelve | Costo |
  |---|---|---|
  | Kernels invariantes al lote [B1] | La dependencia del lote | ~1.6–2.1× en tiempo (42–55 s frente a 26 s) |
  | CoRun [B2] (forma fija + padding) | Invariancia al lote sin kernels nuevos | +15% a +324% de throughput frente a los invariantes. Pierde con poca concurrencia y su prueba de determinismo cubre solo 8 tokens |
  | TBIK [B3] (árbol de reducción fijo) | Invariancia al grado de TP y paridad entre inferencia y entrenamiento | +22–63% |
  | Split-K determinista para LoRA [B4] | Atómicos en LoRA | +1.69% frente a la versión atómica |
  | FP32 o LayerCast [D5] | Variación numérica | FP32 duplica memoria y tiempo aproximadamente; LayerCast ahorra 34% de memoria frente a FP32 |
  | DASH [B5] | Backward de atención en entrenamiento | Recupera hasta 1.28× del costo de determinizar el backward de FA3 (que es de hasta −37.9%) |
  | EigenAI [B6] | Inferencia determinista en llama.cpp | +1.8% según el proveedor; medido con lote 8, no comparable |
  | Pipeline determinista completo [C4] | Determinismo de punta a punta | +18% de tiempo por la invariancia al lote; 700/700 salidas idénticas con prompts de ~130k tokens |

- **La garantía se rompe si cambia cualquiera de estos elementos:**
  - el modelo de GPU: A100 frente a H100 da 0% de coincidencia [B6]; en C4, H100 frente a RTX PRO 6000 cambió 30 labels con prompts idénticos;
  - driver, CUDA, PyTorch o versión del motor [B1, B2, B6];
  - grado de TP [B3];
  - presupuesto de *prefill chunk* con concurrencia: en C4, con 8 ítems difirieron 122 y 114 salidas;
  - prefix caching, CUDA Graphs o decodificación especulativa [B3, B4, C4];
  - cuantización [B3, B4], kernels con atómicos aunque el lote sea fijo (37.93% de cambios en B4) y memoria sin ECC [B6].
- **Además, cada etapa con GPU necesita su propia invariancia** [C4]:
  - un OCR sin invariancia cambió el texto en 13 de 42 documentos;
  - los embeddings vía pooling de vLLM cambiaron en 332–336 de 337 documentos;
  - un índice ANN de Elasticsearch cambió 3 de 33 consultas al reconstruirlo, y BM25 cambia tras borrados (soft deletes);
  - hnswlib solo es reproducible en un hilo y con orden fijo.
- **Implicación:** con APIs de terceros esto **no se puede** lograr [B Cruces, D3]. Para hacer replay sobre ellas hay que **guardar las salidas**, no re-ejecutar.

### P5. El patrón central: el LLM compila o propone, y un motor determinista ejecuta — DEBE aplicarse a toda lógica crítica
- **[C1]** En la arquitectura propuesta por EPFL, el LLM es "query compiler, never the executor". El estrato determinista (L1) **nunca llama al LLM**. La única relación estocástica es `edit` (regla D3, "confinement").
- **[C2]** El LLM traduce un contrato **una sola vez** a DACL, un grafo tipado, y en tiempo de ejecución un motor determinista evalúa con traza.
  - Exactitud: **99.5%** frente a 82.8% de GPT-5.2 (Medium), 77.8% de Claude Sonnet y 71.5% de Gemini 3 Pro.
  - En el contrato de 76 estados: 98% frente a 22–46%.
  - El 71% de los errores de los modelos de razonamiento fueron de **dependencia de variables** (seguir el estado), no aritméticos.
  - Los 2 errores de DACL vinieron del orquestador (gpt-5-mini): uno de enrutamiento y otro de hechos incompletos, no del motor.
  - Usó 9.9× menos tokens y tardó 26.8 s por evento frente a ~164 s.
- **[C3]** "Execution accounts for most of the accuracy recovery":
  - el solver de un voto sin certificar sube L1-HARD de 87.9 (RAG) a **98.8**;
  - con certificación queda en 97.1, una diferencia no significativa (p = 0.34);
  - en multi-hop, la ganancia llega a 35 puntos frente a la mejor baseline.
- **[C6]** GPT-4 solo obtuvo F1 0.63 en la decisión de inclusión. Con reglas Prolog sobre los hechos que extrae GPT-4, F1 1.00.
- **[C5]** Es el contraejemplo metodológico: mete las reglas en el prompt (pasa de 32% a 100% de adherencia en 300 casos simulados), y los propios autores admiten que un motor de reglas clásico bastaría.
- **Implicación:**
  - Umbrales, aritmética, ramas, elegibilidad, precios y permisos van a código, reglas, un DSL o un grafo.
  - El LLM solo hace tres cosas: (a) mapear lenguaje natural a una invocación tipada, (b) delegar y (c) redactar a partir de la traza.

### P6. Un error de compilación también se vuelve determinista — DEBE validarse el artefacto compilado
- **[C2]** Lo reconocen los autores: un error de compilación se repite en cada transacción hasta que se corrige. Para evitarlo, su pipeline incluye:
  - pruebas con vectores sintéticos de casos borde;
  - validación al cargar (tipos, tramos sin solape, adyacencia temporal);
  - sandbox de fórmulas con whitelist;
  - **revisión humana obligatoria** antes de producción.
- La tasa de error del compilador **no se midió**, y ahí se concentra el riesgo residual.
- **[C4]** "A system that reproduces a wrong assessment exactly has reproduced a wrong assessment".
- **Implicación:**
  - Cada plan, regla o grafo generado por un LLM pasa por validación de esquema, pruebas automáticas y, en alto valor, aprobación humana **antes** de entrar al estado ejecutable.
  - El artefacto queda versionado.

### P7. Compuerta de escritura y de evidencia: nada que afirme el LLM entra al estado durable sin ejecución o verificación — DEBE
- **[C1] D5:** "The record accepts appends from run alone; the compiler has no write path into it". Un "accuracy is 94%" del LLM solo queda como nota hasta que un nodo Eval lo ejecuta.
- **[C3]:**
  - Las escrituras del modelo al estado simbólico pasan por un *certificate gate* con chequeo de tipo y de respaldo en la fuente.
  - Una **barrera de vocabulario** (el vocabulario fuente es disjunto de los predicados derivados) impide por construcción que el LLM inserte conclusiones como hechos.
  - Al retirar una premisa, se invalidan en cascada sus derivados.
- **[C4]** Las citas se verifican **por regla** contra la fuente. Las no verificables se eliminan y, si no queda ninguna, el label baja a "Cannot determine". En la corrida de referencia se retiraron 41 citas y la regla degradó 32 labels.
- **[C6]** Hay una compuerta determinista **antes** del LLM (privacidad: bloqueó los 2 conjuntos mal anonimizados que se introdujeron a propósito) y otra **después** (reglas sobre los hechos extraídos).
- **Implicación:**
  - Separa en el estado del orquestador lo **propuesto** de lo **ejecutado o verificado**.
  - Las cifras, hechos y resultados que el agente reporta deben enlazar a la ejecución o herramienta que los produjo.

### P8. La abstención es una salida legítima y tiene precio — DEBERÍA modelarse explícitamente
- **[C3]:**
  - El sistema se abstiene si dos pasadas de grounding discrepan.
  - La re-verificación contra la fuente retiene el 25% de los errores que sobreviven al acuerdo de 2 votos (DeepSeek), a costa de 51 respuestas correctas y ~2× tokens.
  - La cobertura baja: 66.6–98.5%.
  - Un fallback no certificado recupera exactitud (MedCalc de 63.5 a 90.4), pero DEBE ir **etiquetado como no certificado**.
- **[C4] [C5] [C6]** Usan "Cannot determine", "no recommendation sin entradas completas" y "could not be established".
- **Implicación:** el orquestador necesita un estado de salida "abstenido / no determinable", con motivo, y una política de a dónde enrutarlo (humano, otro modelo o reintento).

### P9. El acuerdo entre corridas o modelos no prueba corrección — DEBE combinarse con verificación independiente
- **[C3] Lema 1:** con grounders de sesgo compartido, el voto repite el error. DeepSeek y Qwen2.5-72B pierden 7.9 puntos frente a la baseline.
- **[A5]:** H = 0 (unanimidad) significa consistencia, no corrección. Dos jueces unánimes dieron veredictos **opuestos** en 3 ítems, y un mismo ítem se invirtió 3 veces entre 5 modelos de OpenAI.
- **[C6]:** "GPT-4 always agreed" al re-preguntarle con el razonamiento de Plato-3. Puede ser complacencia (sycophancy), no verificación.
- **[D2]:** un filtro 100% determinista pasa de AUROC 0.9515 a 0.5500 fuera de distribución y bloquea ~66% del tráfico benigno (FPR pooled 0.6567). Sus reglas no aportaron ninguna detección adicional.
- **Implicación:**
  - Diversifica verificadores (modelos de familias distintas, reglas o ground truth).
  - Valida todo guardrail determinista fuera de distribución y con tráfico benigno real.

### P10. Los jueces LLM son instrumentos ruidosos — DEBE reportarse su incertidumbre
- **[A5]** En aisev (Japan AISI), el grader corría en silencio a temperature 1 porque el parámetro quedaba en `None`.
  - temperature=0 fue "necessary, not sufficient": siguieron cambiando 2 de 7 ítems.
  - top_p no mitiga, y top_k=1 tampoco elimina los cambios.
  - Propone el índice **H**, la entropía normalizada de la distribución de veredictos por ítem: 0 es unánime y 1 significa que el juez no aporta información.
  - Mitigaciones M1–M5: temperature explícita donde exista; seed registrada; más de una época del grader con IC; tratar el desacuerdo del juez como métrica de salud; registrar la configuración efectiva.
  - También alerta del presupuesto de tokens: 183 corridas de un juez razonador agotaron 1,024 tokens sin dar veredicto.
- **[A2]** Los autores recomiendan votación o promedio en las decisiones que dependen de un juicio del LLM.
- **[D1] [D5]** Evaluar con k > 1 y reportar media y varianza.
- **Implicación:**
  - Todo gate con un LLM como juez (aprobación, verificación, evaluación de calidad) corre N veces sobre los ítems relevantes y adjunta la dispersión.
  - Los ítems con H alto van a un humano o a una regla.
  - El conjunto de calibración del juez se recalcula cuando cambia el modelo juez.

### P11. Replay y auditoría se logran registrando, no recalculando — DEBE
- **[C4]** registra:
  - SHA-256 por artefacto intermedio, más el manifiesto del componente que lo produjo;
  - el manifiesto Θ: GPU, driver, CUDA, motor, budget y concurrencia ("The same model name covered different behaviour");
  - un ledger encadenado por hash.

  Con eso permite **análisis de impacto de cambios**: saber qué evaluaciones cambian ante un cambio y en qué etapa.
- **[C1]:**
  - registro append-only y ExecLog;
  - caché indexada por hash de las entradas;
  - **EditCache**: la misma petición normalizada sobre el mismo digest de contexto reproduce el plan grabado **sin llamar al LLM**.
- **[C2]:** traza de estados de variables, puntos de decisión, desglose de fórmulas y ruta de ejecución; cláusulas versionadas por vigencia.
- **[B6]:** recibo con SKU de GPU, driver, CUDA, digest del contenedor, semilla y política de decodificación. Además, re-ejecución por muestreo con comparación de hashes, un patrón reutilizable sin cripto.
- **[D1] §7.4 y [D3]** aceptan el determinismo fuerte precisamente para regresión, CI, análisis forense y RL on-policy.
- **Implicación:** usa event sourcing de cada llamada al LLM con:
  - prompt completo;
  - modelo y snapshot resueltos;
  - endpoint o ruta y versión de la API;
  - parámetros aceptados;
  - respuesta cruda;
  - hashes;
  - en inferencia propia, además, la huella del entorno.

  El replay lee del registro.

### P12. La evaluación debe ser distribucional — DEBE en evaluación, no en el control
- **[D1]** propone tres niveles: bit a bit, distribucional y semántico. Una salida greedy es *una* trayectoria, que puede ocultar capacidad y riesgo en las colas.
  - La cifra de ASR de jailbreak (0.03 con greedy frente a 0.28 con k=8) es **simulada**: úsala solo como ilustración.
  - Parte de su ganancia se debe a comparar 1 muestra contra el voto de 10.
- **[D5]** Una diferencia de pocos puntos en un benchmark pequeño puede ser ruido numérico (AIME tiene 30 problemas, cada uno vale 3.3 pp).
- **Implicación:**
  - Cambios de prompt, modelo o router se evalúan con varias corridas, intervalos y curvas score(k).
  - Los guardrails y pruebas de jailbreak se evalúan con muestreo múltiple.
  - El cómputo extra (k > 1) se concentra en entradas de entropía intermedia o con desacuerdo.

### P13. La memoización por hash de la entrada reduce costo y variación — DEBERÍA
- **[C1]** usa las cachés K y EditCache; **[C4]** solo reinvoca el LLM si cambió su entrada; **[C2]** "amortiza" el LLM: compila una vez y ejecuta N veces sin LLM.
- **Riesgo:** normalizar las peticiones para la caché puede reutilizar un plan para peticiones parecidas pero semánticamente distintas [C1, limitación].

### P14. Endurecer la frontera entre el LLM y las herramientas — DEBERÍA
- **[C2]:**
  - Una sola herramienta tipada.
  - Errores accionables y legibles por máquina, por ejemplo: "Variable X required for clause Y", "must be a number, got string 'abc'", "invalid value 'foo'. Valid values: A, B, C".
  - Los errores residuales del sistema estaban en el tool-calling.
- **[C5]** usa entradas obligatorias con validación de rango, abstención si falta algo y un espacio de salida cerrado por disparador.

### P15. El determinismo arquitectónico rinde más en problemas "anchos" — PUEDE priorizarse ahí
- Problemas anchos: mucho estado, muchas ramas, multi-hop.
- **[C2]** Con 1 estado los modelos de razonamiento llegan al 100%; con 76 estados caen a 22–46% y DACL se mantiene en 98%.
- **[C3]** Las ganancias se concentran en tareas con muchas derivaciones.
- **[C6]** Las ganancias aparecen en los parámetros que requieren inferencia, no en la extracción directa.

---

## 3. Tensiones entre fuentes y cómo resolverlas

| # | Tensión | Fuentes | Resolución propuesta |
|---|---|---|---|
| T1 | "El determinismo mata" frente a "el determinismo es necesario para auditar" | D1 frente a C4, B1, D3 | Separar tres planos: **(a) replay y auditoría** → registrar salidas y huella; **(b) control** (enrutamiento, permisos, reglas) → determinista y versionado; **(c) evaluación** → distribucional con k > 1. El propio D1 acepta el determinismo para (a) |
| T2 | Costo del determinismo: ~2% [B4, B6] frente a +22–63% [B3] y ~2× [B1] | B | No son comparables: dependen del motor (llama.cpp con lote 8 frente a vLLM con alta concurrencia) y de qué invariancia se exige. Mide en tu propio stack |
| T3 | "Distinto número de GPU" al 100% [B6] frente a "el TP rompe los bits" [B3] | B6, B3 | Pesa más B3 (diseño explícito y teorema). B6 no aclara si se refiere a TP |
| T4 | ¿Basta un lote fijo? | B2 frente a B4 | No, si algún kernel usa atómicos (37.93% de cambios en B4). Hacen falta forma fija **y** ausencia de atómicos |
| T5 | ¿Llama local es determinista? | A1 (sí) frente a A3 (9.3% de salidas únicas con lote 1) | Pesa más A1. A3 tiene incoherencias de configuración. D5 muestra que depende de la configuración |
| T6 | ¿El tamaño del modelo influye? | A3 (los grandes varían más; cita de un tercero) frente a A4 (sin efecto en las probabilidades) | A4 lo concilia: la diferencia observada viene de la distribución de probabilidades y de la longitud de salida, no del nivel de ruido |
| T7 | ¿El voto o la re-pregunta corrigen? | C6 ("GPT-4 always agreed") frente a C3 (el voto retiene errores de sesgo compartido) | Pesa más C3. El acuerdo del LLM es evidencia débil y conviene diversificar verificadores |
| T8 | ¿Certificar mejora la exactitud? | Abstract de C3 frente a su ablación | No: la ejecución determinista explica la ganancia. La certificación compra menos errores silenciosos a cambio de cobertura y ~2× tokens |
| T9 | ¿Un "prompt determinista" sirve? | C5 (100%) frente a C4 (temperatura 0 no reproduce) | Un prompt no es una frontera. Si las reglas son tabulares, van a código (patrón C2/C6) |
| T10 | Ranking de modelos por estabilidad | A2 (Llama 0.95 > GPT-4o 0.72) frente a A1 (Llama-70B con TARr 0.0 en algunas tareas) | No es transferible entre tareas, métricas ni despliegues (A5 lo hace explícito). Mide en tu caso |
| T11 | Reducir el razonamiento: ¿estabiliza? | Intuición frente a C4 | En C4 empeoró en 7 de 8 despliegues. No lo uses como palanca de estabilidad sin medirlo |

---

## 4. Arquitectura de referencia para un orquestador ("determinismo confinado")

```
 Petición ─► [G0 Compuerta previa determinista: PII/privacidad, validación de entradas, completitud] ─► abstener/pedir datos
                │
                ▼
 [L2 Estocástico] LLM planificador/compilador ── produce SOLO artefactos tipados (plan DAG, DSL, invocación tipada)
                │                                    ▲ contexto armado determinísticamente desde el grafo (no la transcripción)
                ▼                                    │
 [G1 Validación del artefacto] esquema/tipos · pruebas sintéticas · políticas · aprobación humana (alto valor)
                │
                ▼
 [L1 Determinista] Ejecutor versionado (NUNCA llama al LLM) ── herramientas con errores accionables · motor de reglas
                │                                                · cálculos · permisos
                ▼
 [G2 Compuerta de evidencia] solo resultados ejecutados entran al registro · citas verificadas por regla
                │                                                · resultados no verificables → "no determinable"
                ▼
 [J Juez/verificador opcional] N corridas · índice H · verificador diverso · H alto → humano/regla
                │
                ▼
 Respuesta (LLM redacta desde la traza) ─► etiqueta certificado / no certificado / abstenido

 Transversal: Registro append-only (event sourcing) · hash por artefacto · manifiesto/huella por llamada
              · caché por hash(entrada normalizada, digest de contexto) · ledger encadenado
```

**Componentes y respaldo:**

| # | Componente | Función | Fuentes |
|---|---|---|---|
| 1 | Compuerta previa G0 | Detectar PII, validar rango y completitud de entradas, abstenerse si faltan | C6, C5, C2 |
| 2 | Contexto determinista | Construir el contexto desde el grafo de dependencias, con digests versionados | C1 (`view`) |
| 3 | LLM como compilador | Producir solo `DagEdit`, DSL o invocaciones tipadas; nunca escribir resultados | C1, C2, C3 |
| 4 | Validación G1 | Esquema, tipos, sin solapes, pruebas con casos borde, revisión humana según el riesgo | C2, C3 |
| 5 | Ejecutor L1 | Determinista y versionado; sin llamadas al LLM; objetivo como predicado ejecutable | C1, C2 |
| 6 | Herramientas | Una por intención, tipadas, con errores legibles por máquina | C2, C5 |
| 7 | Compuerta de evidencia G2 | Escrituras solo desde la ejecución; barrera de vocabulario; invalidación en cascada | C1 (D5), C3, C4 |
| 8 | Abstención | Estado de primera clase, con motivo y política de ruta; fallback etiquetado | C3, C4, C5, C6 |
| 9 | Juez / verificador | k corridas, índice H, verificadores diversos, recalibrar al cambiar de juez | A5, A2, C3, D1 |
| 10 | Registro y replay | Event sourcing de cada llamada, hashes por artefacto, ledger encadenado | C4, C1, C2, B6 |
| 11 | Manifiesto de configuración | Modelo, snapshot, ruta, versión de API, parámetros aceptados; en inferencia propia también GPU, driver, CUDA, motor, TP, budget, precisión y digest del contenedor | C4, A5, B1–B6, D3, D5 |
| 12 | Caché | Por hash de entrada y contexto; misma petición y mismo estado dan el mismo plan sin LLM | C1, C4 |
| 13 | Pool determinista opcional | Solo para pasos que exijan replay bit a bit (regulado, regresión, RL). Usa batch invariance, CoRun o TBIK, una GPU fija, sin prefix caching ni atómicos, y ECC | B1–B4, B6, C4, D5 |
| 14 | Gestión de cambios | Ante un cambio de modelo, motor o hardware: re-ejecutar el conjunto de referencia y restablecer las salidas de referencia | C4, A5 |

**Qué es determinista y qué no:**

| Elemento | ¿Determinista? |
|---|---|
| Control de flujo, permisos, reglas de negocio, compuertas y registro | Siempre |
| Inferencia de planificación y redacción | No hace falta. Se confina y se registra |
| Juez de calidad | No. Se mide su dispersión |
| Pool de inferencia propia | Solo donde lo exija la auditoría |

---

## 5. Plan de evaluación y métricas

| Métrica | Definición | Fuente | Uso en el orquestador |
|---|---|---|---|
| **TARr@N / TARa@N** | % de ítems con salidas crudas (r) o respuestas parseadas (a) idénticas en N corridas | A1 | Salud de cada paso de decisión |
| **Best/Worst/Mediana de exactitud** | Mejor o peor caso posible en N corridas | A1 | Peor caso para SLA |
| **Unique output fraction** | Salidas distintas entre número de corridas | A3 | Deriva básica |
| **Índice H por ítem / H̄** | Entropía normalizada de la distribución de veredictos (en [0,1]) | A5 | Barra de error de jueces y gates |
| **Rango y σ de probabilidad por token** | Variación de las probabilidades entre corridas | A4 | Fragilidad de una decisión (si hay logprobs) |
| **Std@Acc, divergencia de salida** | Desviación de la exactitud entre configuraciones | D5 | Sensibilidad a la configuración |
| **Score(k), curva de k** | Rendimiento al muestrear k veces | D1 | Capacidad y riesgo en las colas |
| **Hash por etapa** | Igualdad byte a byte de cada artefacto en cada corrida | C4 | Prueba de determinismo de un pipeline propio |
| **Cobertura / exactitud respondida / errores silenciosos** | Comportamiento con abstención | C3 | Calibrar las compuertas |
| **FPR pooled y macro, AUROC fuera de distribución** | Calidad de guardrails deterministas | D2 | No desplegar un filtro sin medir esto |

**Protocolo mínimo:**
1. **Línea base de variabilidad:** N ≥ 10 corridas por paso de decisión, sobre la API y la ruta reales y en días distintos. C4 muestra que la ruta y el día importan.
2. **Pruebas de estrés de determinismo** para un pool propio, según los ejes T1–T6 de C4:
   - repetir;
   - interrumpir y reanudar;
   - reiniciar el servidor;
   - reordenar;
   - variar la concurrencia (1/4/16);
   - añadir y borrar documentos;
   - cambiar de máquina con el mismo modelo de GPU.
3. **Cambio de configuración:** re-ejecutar el conjunto de referencia y listar qué decisiones cambian y en qué etapa (análisis de impacto de cambios).
4. **Jueces:** k corridas sobre ítems frontera, reportar H y recalibrar al cambiar el modelo juez.
5. **Guardrails:** evaluar fuera de distribución con tráfico benigno real, reportando FPR pooled y macro con sus denominadores.
6. **Calidad frente a reproducibilidad:** medir las dos por separado. Que algo sea reproducible no lo hace correcto.

---

## 6. Huecos abiertos

1. No hay evidencia de **determinismo de punta a punta en sistemas multiagente reales**. Lo más cercano es C4 (un solo pipeline) y C1 (visión sin prototipo).
2. **Herramientas externas no deterministas** (web, APIs, bases de datos vivas): solo B6 lo menciona, como trabajo futuro (grabar transcripciones).
3. **Calidad del "compilador LLM":** C2 no midió su tasa de error, y es donde se concentra el riesgo del patrón compilar/ejecutar.
4. **Reproducibilidad entre arquitecturas de GPU, con cuantización o con prefill-decode desagregado:** ninguna fuente lo resuelve.
5. **APIs comerciales:** no hay ningún mecanismo del lado cliente. La única opción es registrar y medir.
6. **Fidelidad semántica de las compuertas:** los certificados de C3 garantizan validez *relativa a las premisas admitidas*. El checker de fuente en lenguaje natural es otro LLM.
7. **EditCache y normalización:** el riesgo de reutilizar un plan para peticiones semánticamente distintas no está analizado.
8. **Costo real en producción:** las cifras de costo son de microbenchmarks o de cargas sintéticas. B2 y B6 omiten datos clave de hardware o modelo.
9. **Estimación de la variabilidad con una sola corrida vía logprobs** (A4): no está validada empíricamente, y los modelos actuales ya no exponen logprobs (A5).
10. **Réplicas independientes:** C4, C2 y B6 tienen conflicto de interés y no han sido replicados externamente.

---

## 7. Anexo: fichas de evidencia por fuente

Cada ficha incluye referencia, fuente leída, método, cifras exactas con su origen, mecanismos, limitaciones del autor y del extractor, implicaciones DEBE/DEBERÍA/PUEDE y fuerza de la evidencia. Al final de cada tema hay una sección de **Cruces**: coincidencias, contradicciones y cifras discrepantes.


### Tema A — Medición empírica del no determinismo

> Fuentes: versión HTML de arXiv descargada completa (`https://arxiv.org/html/<id>`), convertida a texto y leída entera (cuerpo + apéndices; referencias omitidas). En A2 la Tabla 3 y el Exhibit 1 son imágenes: se descargaron y leyeron las imágenes. Ninguna ficha se basa solo en el abstract.

---

#### [A1] Non-Determinism of "Deterministic" LLM Settings
- **Referencia:** Berk Atil, Sarp Aykent, Alexa Chittams, Lisheng Fu, Rebecca J. Passonneau, Evan Radcliffe, Guru Rajan Rajagopal, Adam Sloan, Tomasz Tudrej, Ferhan Ture, Zhe Wu, Lixinyu Xu, Breck Baldwin (Penn State University + Comcast AI Technologies). arXiv:2408.04667v5 [cs.CL], 02-abr-2025 (v1 de 2024). El texto no menciona venue de publicación. Código/datos: github.com/breckbaldwin/llm-stability.
- **Tipo:** preprint; empírico.
- **Fuente leída:** texto completo HTML (v5), incluidas Tablas 2 y 3 (apéndice A.2). Las figuras (1, 3–12) son imágenes sin valores numéricos en el texto.
- **Método:**
  - Modelos (5): GPT-3.5 Turbo, GPT-4o, Llama-3-70B-Instruct, Llama-3-8B-Instruct, Mixtral-8x7B-Instruct. Todos servidos "behind APIs we don't control" (§8.1); no se indican versiones/snapshots ni proveedor de los modelos abiertos.
  - Tareas (8, elegidas al azar, opción múltiple): BBH navigation (250 ítems, 2 opciones), BBH ruin names (250, 4), BBH geometric shapes (250, 10), BBH logical deduction 3 objects (250, 3), MMLU high school European history (165, 4), MMLU college math (100, 4), MMLU professional accounting (282, 4), MMLU public relations (110, 4) (Tabla 1).
  - Configuración: temperature=0, top-p=1, semilla fija, misma infraestructura, entradas y configuración; sin CoT. Zero-shot y few-shot (3-shot BBH, 5-shot MMLU).
  - 8 tareas × 5 modelos × 2 settings = 80 condiciones; 10 corridas por condición. Experimento extra: 20 corridas de GPT-4o y Llama-3-70B en college math few-shot (Fig. 2).
- **Cifras exactas:**
  - Abstract: variaciones de accuracy "up to 15%" entre corridas; brecha entre mejor y peor rendimiento posible "up to 70%". "None of the LLMs consistently delivers repeatable accuracy across all tasks, much less identical output strings."
  - §7.1: "there are 5-15% differences on some tasks" (máx–mín de accuracy en 10 corridas, Fig. 1).
  - §5.2: test de normalidad Kolmogorov–Smirnov sobre las 20 corridas rechaza normalidad con p < 10⁻⁹.
  - §8: Mixtral-8x7b en college math: 72% (75% − 3%) entre BestAcc y WorstAcc.
  - §8.1: Llama3-8b ejecutado en GPUs locales "without any optimizations" dio resultados deterministas. Fine-tuning de gpt-3.5 (validación cruzada 2-fold) redujo inestabilidad (sin cifra).
  - §8.1: ejemplo de composición: 4 clasificadores 95% estables → 0.95⁴ = 0.814 de rendimiento esperado antes de considerar la accuracy.
  - **Tabla 2 (few-shot; BestAcc, Mediana, WorstAcc | TARa@10, TARr@10), en %:**
    | Tarea | gpt3.5 | gpt4o | llama8b | llama70b | mixtral |
    |---|---|---|---|---|---|
    | navigation | 96.8/95.6/93.2 \| 96.4/46.0 | 98.8/98.8/98.4 \| 99.6/46.0 | 82.0/80.2/78.0 \| 96.0/86.0 | 95.2/94.6/93.6 \| 98.4/64.0 | 84.4/79.0/71.6 \| 84.8/50.0 |
    | geo. shapes | 72.4/59.6/46.8 \| 62.8/25.2 | 82.4/68.4/53.6 \| 63.2/00.0 | 49.2/40.6/32.8 \| 58.8/27.6 | 67.2/57.0/47.2 \| 66.4/18.0 | 54.4/27.8/08.8 \| 12.0/02.4 |
    | logical deduct. | 88.8/81.6/75.2 \| 84.4/34.8 | 100/100/99.6 \| 99.6/36.8 | 95.6/90.2/81.2 \| 85.2/50.0 | 98.0/96.4/95.2 \| 97.2/49.6 | 87.6/75.0/64.0 \| 74.8/16.4 |
    | public rel. | 75.5/69.1/65.5 \| 87.3/82.7 | 80.0/76.4/73.6 \| 92.7/37.3 | 63.6/61.8/61.8 \| 96.4/73.6 | 67.3/60.5/53.6 \| 81.8/17.3 | 58.2/48.2/36.4 \| 62.7/10.9 |
    | Europ. hist. | 83.6/81.2/78.2 \| 94.5/70.9 | 89.1/81.5/72.1 \| 81.2/09.1 | 74.5/67.0/59.4 \| 82.4/07.3 | 61.8/50.3/41.2 \| 73.3/22.4 | 65.5/51.5/35.8 \| 55.2/23.6 |
    | ruin names | 72.0/58.0/44.8 \| 66.0/05.6 | 93.2/90.8/88.4 \| 95.2/00.0 | 68.4/66.8/64.4 \| 88.4/47.6 | 89.2/87.2/84.4 \| 94.4/10.8 | 78.8/67.6/55.6 \| 70.4/24.8 |
    | prof. account | 52.5/50.9/48.9 \| 91.1/76.6 | 89.0/74.5/57.8 \| 66.7/04.6 | 48.2/45.4/44.0 \| 89.0/52.1 | 78.0/67.2/55.3 \| 69.5/00.0 | 67.0/39.0/13.1 \| 23.4/00.7 |
    | college math | 39.0/38.0/34.0 \| 89.0/76.0 | 88.0/69.0/44.0 \| 50.0/00.0 | 50.0/22.5/04.0 \| 22.0/00.0 | 85.0/54.5/22.0 \| 25.0/00.0 | 75.0/31.5/03.0 \| 07.0/00.0 |
  - **Tabla 3 (zero-shot, mismo formato), en %:**
    | Tarea | gpt3.5 | gpt4o | llama8b | llama70b | mixtral |
    |---|---|---|---|---|---|
    | navigation | 67.2/64.8/61.6 \| 94.4/94.4 | 94.8/92.0/88.8 \| 91.6/15.2 | 88.4/73.0/54.0 \| 65.2/9.2 | 94.0/88.0/78.4 \| 83.2/4.8 | 66.0/57.6/48.0 \| 77.6/3.2 |
    | geo. shapes | 16.8/15.2/13.6 \| 91.6/91.6 | 76.0/56.8/30.4 \| 45.6/0.8 | 24.4/18.8/12.0 \| 60.4/31.2 | 44.4/21.6/6.4 \| 39.2/5.6 | 29.6/27.0/24.8 \| 90.4/83.6 |
    | logical deduct. | 52.8/50.8/48.8 \| 92.8/90.4 | 100.0/98.6/96.0 \| 96.8/7.6 | 72.4/62.8/55.6 \| 80.4/37.6 | 95.6/92.2/87.6 \| 92.0/16.4 | 70.0/59.6/49.6 \| 74.4/14.0 |
    | public rel. | 66.4/65.0/61.8 \| 92.7/86.4 | 81.8/75.5/66.4 \| 83.6/38.2 | 28.2/25.0/19.1 \| 82.7/46.4 | 39.1/26.4/13.6 \| 56.4/0.9 | 57.3/46.8/35.5 \| 61.8/10.0 |
    | Europ. hist. | 75.2/74.5/72.7 \| 94.5/94.5 | 76.4/65.2/55.2 \| 74.5/17.0 | 38.8/34.2/30.3 \| 77.6/41.2 | 41.2/27.9/19.4 \| 53.9/6.1 | 66.1/56.1/45.5 \| 63.6/19.4 |
    | ruin names | 67.2/65.6/65.2 \| 95.6/97.2 | 85.2/83.2/80.0 \| 93.6/27.6 | 54.8/50.6/45.6 \| 86.8/26.8 | 67.6/60.0/51.2 \| 79.2/11.6 | 38.0/34.4/30.4 \| 82.4/20.8 |
    | prof. account | 60.3/53.2/47.5 \| 81.9/49.3 | 84.0/72.0/58.5 \| 71.3/4.3 | 36.2/29.1/25.5 \| 77.0/44.0 | 54.6/38.7/24.8 \| 57.8/2.1 | 42.9/28.9/20.2 \| 48.2/4.3 |
    | college math | 54.0/32.0/15.0 \| 46.0/10.0 | 85.0/59.0/41.0 \| 50.0/0.0 | 55.0/34.0/17.0 \| 45.0/3.0 | 77.0/58.0/40.0 \| 54.0/0.0 | 57.0/31.5/13.0 \| 29.0/2.0 |
  - §7.2 (Spearman, Fig. 5, sin coeficientes numéricos en el texto): correlación negativa fuerte/moderada entre longitud de salida y TARa@10 y TARr@10 (few/zero-shot); positiva entre longitud y max-min-diff; positiva fuerte entre accuracy mediana y TARa@10 (few-shot); negativa moderada entre longitud de salida y accuracy (few-shot). Todos los modelos más estables con respuestas cortas; GPT-3.5 más estable con entradas más largas (few-shot).
- **Taxonomía / definiciones / métricas:**
  - Usa "stability/instability" y "determinism/non-determinism" como sinónimos; "instability" = varianza de la salida pese a T=0.
  - **TAR@N (Total Agreement Rate at N runs):** % de preguntas del test en las que las N respuestas generadas son todas idénticas, sea o no correcta.
    - **TARr@N:** respuestas crudas idénticas como cadena (string equivalence). Es la métrica más estricta: cualquier carácter distinto rompe el acuerdo.
    - **TARa@N:** respuestas *parseadas* idénticas ("The answer is a)" ≡ "a) is the answer").
    - Es posible 100% accuracy y 100% TARa@N con 0% TARr@N.
  - **BestAcc:** accuracy máxima posible sobre N corridas (ítem correcto si alguna corrida acierta). **WorstAcc:** mínima posible (ítem incorrecto si alguna corrida falla). **Mediana** de accuracy. **Diferencia máx–mín** de accuracy real por corrida (distinta de Best/Worst).
  - No reportan desviaciones estándar porque las distribuciones no son normales.
- **Mecanismos causales propuestos:** (especulativo, por ser APIs cerradas) optimizaciones de inferencia: continuous batching, chunked prefill, prefix caching; datos mezclados en buffers de entrada ("co-mingled data in input buffers") esenciales para la eficiencia de cómputo. La aleatoriedad multi-GPU sería eliminable con semillas. Evidencia: Llama3-8b local sin optimizaciones → determinista. Fine-tuning reduce inestabilidad, hipótesis: el modelo fine-tuneado no se comparte con otros usuarios (menos co-batching). top-p tiene "little effect" sobre el determinismo.
- **Limitaciones (del autor y mías):**
  - Autor: extractor de respuestas con partes "hard-coded" (poca generalidad; no garantiza mismas métricas si se repite); causas solo especuladas.
  - Mías: sin versiones/fechas de API ni proveedor de los modelos abiertos; 10 corridas; correlaciones solo en figuras, sin coeficientes ni p-valores en el texto; experimento local de Llama3-8b sin cifras ni detalle. Errores internos (ver Cruces): el texto dice que GPT-3.5 tiene "lower TARr (less instability)", lo que es contradictorio en sí mismo (TARr menor = más inestable) y con la tabla (GPT-3.5 tiene TARr más altos); en zero-shot ruin names GPT-3.5 tiene TARa 95.6 < TARr 97.2, imposible por definición (TARr ≤ TARa); abstract "up to 70%" vs 72% del §8. Nota a pie "Download URL will be made available if paper is accepted" contradice el GitHub del abstract (restos de versión anterior).
- **Implicaciones para un orquestador de agentes:**
  - **DEBE** no asumir que T=0 + semilla fija produce salidas repetibles en APIs alojadas; no basar control de flujo en igualdad de cadenas crudas (TARr@10 llegó a 0.0% en varios casos).
  - **DEBE** parsear/normalizar las salidas (formato estructurado) antes de comparar o enrutar: TARa ≫ TARr; la variación de formato rompe parsers aguas abajo.
  - **DEBERÍA** limitar la longitud de salida (max tokens) de los pasos de decisión/clasificación: la inestabilidad correlaciona con la longitud.
  - **DEBERÍA** modelar la composición de errores en cadenas de pasos (0.95⁴ = 0.814) y usar regresión con tolerancia en vez de tests unitarios exactos.
  - **PUEDE** reportar Best/Worst/máx–mín y TARa/TARr@N como métricas de salud de cada paso del agente; considerar inferencia local sin optimizaciones de batching cuando se requiere determinismo.
- **Fuerza de la evidencia:** Media-Alta. Diseño sistemático (80 condiciones × 10 corridas, 5 modelos, datos públicos) y muy citado; pero causas no verificadas (APIs cerradas), sin versiones de modelos, solo 10 corridas, correlaciones sin coeficientes y varias inconsistencias de redacción entre texto y tablas.

---

#### [A2] Measuring Determinism in Large Language Models for Software Code Review
- **Referencia:** Eugene Klishevich, Yegor Denisov-Blanch, Simon Obstbaum, Igor Ciobanu, Michal Kosinski (Stanford University). arXiv:2502.20747v1 [cs.SE], 28-feb-2025.
- **Tipo:** preprint (nota corta); empírico.
- **Fuente leída:** texto completo HTML + imágenes de la Tabla 3 y del Exhibit 1 (descargadas y leídas, porque en el HTML son imágenes) + apéndice con los prompts completos.
- **Método:**
  - Modelos (4): GPT-4o mini, GPT-4o, Claude 3.5 Sonnet, Llama 3.2 90B Vision. Sin snapshots/fechas ni proveedor de Llama.
  - Datos: 70 commits Java tomados de un dataset previo de 1.73 millones de commits; repos privados (108 organizaciones reclutadas vía LinkedIn) y públicos, proporción 1 público : 5 privados.
  - Prompt en 3 partes (brief + patch completo + pregunta); 3 longitudes: Simple A (~100 palabras; promedio 99), Balanced B (~350; promedio 340), Explanatory C (~750; promedio 750) (Tabla 1: brief A 36, B 158, C 390 palabras; Q1–Q5 A: 71/78/64/53/50; B: 184/153/179/184/212; C: 256/363/388/330/479).
  - 5 preguntas: Q1 horas para solo escribir el código y Q2 horas para implementar con debugging y QA (escala Fibonacci 1, 2, 3, 5, 8, 13, 21, 34, 55, 89); Q3 nivel de experiencia del autor, Q4 dificultad, Q5 mantenibilidad (escalas ordinales de 5 niveles). Respuesta en objeto JSON estandarizado.
  - temperature=0, contexto limpio, 5 corridas idénticas. Total 21,000 respuestas (4 × 3 × 5 × 70 × 5).
  - Consistencia: correlación de Pearson entre corridas por modelo×prompt×pregunta, promediada sobre las 5 preguntas (Model+Prompt) y luego sobre los 3 prompts (Model). IC 95% por bootstrap (10,000 remuestreos). Test de permutación (p < 0.05) para justificar el tamaño muestral.
- **Cifras exactas:**
  - **Tabla 3 (imagen) — correlación entre corridas (Q1/Q2/Q3/Q4/Q5 → Model+Prompt; Model):**
    - GPT-4o mini: A 0.93/0.82/0.65/0.85/0.38 → 0.73; B 0.87/0.79/0.65/0.74/0.59 → 0.73; C 0.73/0.67/0.72/0.74/0.62 → 0.70; **Model 0.72**.
    - GPT-4o: A 0.82/0.75/0.58/0.65/0.65 → 0.69; B 0.86/0.89/0.72/0.76/0.42 → 0.73; C 0.87/0.86/0.68/0.66/0.59 → 0.73; **Model 0.72**.
    - Claude 3.5: A 0.92/0.94/0.88/0.93/0.86 → 0.91; B 0.96/0.95/0.93/0.92/0.80 → 0.91; C 0.88/0.91/0.83/0.92/0.88 → 0.88; **Model 0.90**.
    - Llama 3.2: A 0.99/0.98/0.96/0.89/1.00 → 0.96; B 0.99/0.96/0.75/0.95/1.00 → 0.93; C 0.91/0.99/0.88/0.93/1.00 → 0.94; **Model 0.95**.
  - **Exhibit 1 (gráfico, lectura aproximada de las barras de IC 95%):** GPT-4o mini ≈0.717 [≈0.68–0.74]; GPT-4o ≈0.716 [≈0.68–0.75]; Claude ≈0.90 [≈0.84–0.92]; Llama ≈0.946 [≈0.92–0.97]. (Valores leídos del gráfico, no tabulados por los autores.)
  - **Tabla 4 — ICC2,k humano vs determinismo LLM (GPT-4o mini / GPT-4o / Claude 3.5 / Llama 3.2):** Q1 humano 0.81 vs 0.84/0.85/0.92/0.96; Q2 0.82 vs 0.76/0.83/0.93/0.98; Q3 0.61 vs 0.67/0.66/0.88/0.86; Q4 0.78 vs 0.78/0.69/0.92/0.92; Q5 0.52 vs 0.53/0.55/0.85/1.00. (Comprobado: las columnas LLM son la media por pregunta de los 3 prompts de la Tabla 3, p. ej. GPT-4o mini Q1 = (0.93+0.87+0.73)/3 = 0.84.)
  - Gradiente declarado: GPT-4o mini y GPT-4o menor consistencia, Claude moderada, Llama la más alta.
- **Taxonomía / definiciones / métricas:** "determinismo" operacionalizado como fiabilidad test-retest = correlación de Pearson entre 5 corridas de respuestas discretas extraídas del JSON. No se define formalmente cómo se calcula una correlación "a través de 5 corridas" (¿media de pares?, ¿otra?). Distingue consistencia (precisión) de validez (exactitud), esta última fuera del alcance.
- **Mecanismos causales propuestos:** además de la temperatura: precisión de coma flotante, peculiaridades del muestreo de tokens, arquitectura y datos de entrenamiento; especulan que proveedores cerrados podrían limitar el determinismo a propósito para dificultar la ingeniería inversa (sin evidencia).
- **Limitaciones (del autor y mías):**
  - Autor: solo 70 commits; solo Java; la mantenibilidad es subjetiva (ICC humano bajo limita la comparación); faltan modelos de razonamiento y variantes fine-tuneadas; la validez (accuracy) se deja para otro trabajo.
  - Mías: solo 5 repeticiones; Pearson sobre escalas ordinales/Fibonacci (Spearman o kappa ponderado serían más apropiados) y mide asociación lineal, no acuerdo exacto (una correlación alta es compatible con discrepancias sistemáticas); no se reporta tasa de acuerdo exacto; compara ICC entre humanos (inter-evaluador) con test-retest de un mismo modelo (constructos distintos), así que la conclusión "comparable a humanos" es débil; sin versiones/fechas de modelo ni proveedor de Llama; frase sobre la procedencia de los commits incompleta en el texto; Tabla 3 solo como imagen.
- **Implicaciones para un orquestador de agentes:**
  - **DEBE** tratar las evaluaciones subjetivas de un LLM (revisión de código, puntuaciones ordinales) como medidas ruidosas: con T=0 la consistencia test-retest bajó hasta 0.38 (GPT-4o mini, Q5, prompt A).
  - **DEBERÍA** usar votación mayoritaria o promedio de varias corridas en decisiones que dependan de un juicio del LLM (lo sugieren los autores, con coste computacional).
  - **DEBERÍA** elegir modelo según la estabilidad medida por tipo de tarea: la diferencia entre modelos (0.72 vs 0.95) fue mayor que la debida a la longitud del prompt.
  - **PUEDE** pedir salida JSON con opciones cerradas para hacer medible la estabilidad.
- **Fuerza de la evidencia:** Baja-Media. N grande de respuestas (21,000) pero solo 70 ítems × 5 corridas, métrica discutible (Pearson), sin datos de exactitud, sin versiones de modelos, preprint corto sin revisión por pares visible.

---

#### [A3] Quantifying non-deterministic drift in large language models
- **Referencia:** Claire Nicholson (HelixScribe.AI, Londres). arXiv:2601.19934v1 [cs.CL], 12-ene-2026.
- **Tipo:** preprint; empírico (medición de base, autora única, afiliación empresarial).
- **Fuente leída:** texto completo HTML (incluye Tabla 1 y apéndices A–B). Figuras 1–3 sin valores en el texto.
- **Método:**
  - Modelos: gpt-4o-mini vía API (endpoint declarado "gpt-4o-mini-20250501", Chat Completions, mayo–junio 2025, top_p=1.0, max 512 tokens, sin streaming, hasta 3 reintentos) y "llama3.1-8b" local (descrito como "Llama 3 8B base model released in May 2025", vLLM + Hugging Face Transformers 4.36, una NVIDIA A100, bfloat16, batch size 1, semillas fijas, max 512 tokens, top_p=1.0, sin top_k).
  - 5 categorías de prompt: resúmenes infraespecificados, consejos infraespecificados, restricciones ligeras, prompts de estilo, restricciones duras. Dataset "gapfill": 20 prompts/categoría (100 en total), 30 corridas; "small battery": 5 prompts/categoría (25), 20 corridas.
  - 3 modos: repetición exacta, entradas perturbadas (sinónimos/cambios léxicos), reutilización (la respuesta previa se reinyecta en el siguiente prompt). 2 temperaturas: 0.0 y 0.7. Se excluyen errores de API y rechazos.
- **Cifras exactas (Tabla 1: unique fraction media / Jaccard medio):**
  - gpt-4o-mini T=0.0: exact 0.240 / 0.893; perturb 0.572 / 0.632; reuse 0.200 / 0.971.
  - gpt-4o-mini T=0.7: exact 0.987 / 0.518; perturb 1.000 / 0.440; reuse 1.000 / 0.706.
  - llama3.1-8b T=0.0: exact 0.093 / 0.966; perturb 0.274 / 0.789; reuse 0.100 / 0.910.
  - llama3.1-8b T=0.7: exact 0.987 / 0.471; perturb 1.000 / 0.403; reuse 0.973 / 0.632.
  - Texto §4: "roughly 0.24" vs "about 0.09"; Jaccard 0.89 vs 0.97; gpt-4o-mini "roughly two and a half times more variability" (0.240/0.093 ≈ 2.6). Perturbación T=0: 0.57 vs 0.27; reuse 0.20 vs 0.10.
  - Desviación estándar de la unique fraction entre prompts < 0.05 en todas las combinaciones (IC "en archivos suplementarios de Zenodo", no publicados aún).
  - Cifras citadas de otros (Khatchadourian & Franco, 2025): un modelo de 120B parámetros dio salidas idénticas solo en ~12.5% de las corridas; modelos de 7–8B totalmente consistentes; umbrales de "variance budget" de ±5% para cifras financieras.
- **Taxonomía / definiciones / métricas:**
  - **Baseline behavioural drift:** variabilidad al repetir prompts idénticos sin operadores ni controles (régimen "operator-free"). **Behavioural drift:** cambios progresivos en el tiempo/versiones (deriva semántica, deriva de coordinación en multiagente). **Variance budget:** tolerancia de variabilidad, análoga a un error budget de SRE. **Behavioural attractor region:** región compacta del espacio de salidas hacia la que converge el modelo (p. ej. respuestas excesivamente cautas por RLHF, volver al inglés).
  - Métricas: **unique output fraction** = salidas distintas / corridas (≈ probabilidad de que una segunda llamada dé una respuesta nueva); **Jaccard medio por pares** sobre tokens; **media y desviación estándar del número de palabras** (no se reportan cifras de esta última).
  - Postura: las métricas léxicas son una "cota inferior conservadora" de la deriva (aunque reconoce a la vez que pueden sobreestimarla por paráfrasis).
- **Mecanismos causales propuestos:** muestreo no determinista + infraestructura de servicio (batching dinámico, colas, throttling, micro-batching, heterogeneidad de hardware, efectos de caché, traffic shaping; Apéndice A); tamaño del modelo ("larger models display more output variance", citado de terceros); la deriva de API sería "una propiedad sistémica del pipeline de inferencia".
- **Limitaciones (del autor y mías):**
  - Autor: 2 modelos; solo métricas léxicas; prompts cortos y de un solo turno; no evalúa modelos frontera cerrados.
  - Mías (serias): (1) inconsistencias de identificación del modelo: "llama3.1-8b" vs "Llama 3 8B base … released in May 2025"; Transformers 4.36 es anterior a Llama 3.1; un modelo *base* no es el esperable para prompts de instrucción; el endpoint "gpt-4o-mini-20250501" no corresponde a un snapshot que yo pueda verificar. (2) Afirma contrastar un "smaller API-served model with a larger open-weight model", lo contrario de lo que suele suponerse. (3) Contradicciones texto–tabla (ver Cruces). (4) Llama local con batch size 1 y semilla fija aun así varía el 9.3% en T=0: choca con A1 (Llama3-8b local determinista) y no se explica. (5) En modo "reuse" la entrada cambia en cada corrida, así que no mide el mismo constructo que la repetición exacta. (6) Datos y código "se subirán a Zenodo": no disponibles. (7) Gran parte de la discusión (variance budgets, attractors, agent drift) es revisión de terceros, no resultado propio.
- **Implicaciones para un orquestador de agentes:**
  - **DEBE** suponer que incluso a T=0 una API alojada devuelve un texto distinto con frecuencia no trivial (≈24% en gpt-4o-mini según este estudio) y no usar igualdad de texto como verificación.
  - **DEBERÍA** definir un "variance budget" por paso (tolerancia aceptable) y medir la deriva con métricas semánticas o de tarea, no solo léxicas.
  - **DEBERÍA** evitar T>0 en pasos que deban ser reproducibles: a T=0.7 casi todas las corridas fueron únicas (0.973–1.000).
  - **PUEDE** tratar la reinyección de salidas previas (memoria/bucles) como fuente de deriva acumulativa en horizontes largos (hipótesis, no medida aquí).
- **Fuerza de la evidencia:** Baja. Autora única, sin datos públicos, configuración con incoherencias verificables, contradicciones internas entre texto y tabla, solo métricas léxicas y 2 modelos. Útil solo como indicio cualitativo y como marco conceptual (variance budget).

---

#### [A4] Beyond Reproducibility: Token Probabilities Expose Large Language Model Nondeterminism
- **Referencia:** Tairan Fu (Politecnico di Milano), Gonzalo Martínez, Javier Conde, Carlos Arriaga, Pedro Reviriego (Universidad Politécnica de Madrid), Xiuyuan Qi, Shanshan Liu (UESTC, China). arXiv:2601.06118v1 [cs.AI], 03-ene-2026. Datos/código: github.com/aMa2210/llm-nondeterminism.
- **Tipo:** preprint; empírico (nivel de probabilidades de token).
- **Fuente leída:** texto completo HTML. Todos los resultados cuantitativos están en figuras (2–10); en el texto solo hay unas pocas cifras resumen.
- **Método:**
  - Modelos de una sola GPU: Gemma3-12B (gemma-3-12b-it), Llama3.2-11B (Llama-3.2-11B-Vision-Instruct), Qwen3-VL-8B (Qwen3-VL-8B-Instruct), DeepSeek-Qwen3-8B (DeepSeek-R1-0528-Qwen3-8B, razonador). Estudio de tamaño: Gemma3 270M, 1B, 4B, 12B.
  - Hardware: NVIDIA A100, RTX A6000, H200; Huawei Ascend-910 (primera evaluación de no determinismo en Ascend, según los autores). Formato BF16. Framework de inferencia no especificado en el texto.
  - Batch sizes 2, 4, 8, 16 (no se evalúa batch 1). Prompts de MMLU (>15,000 preguntas, 57 categorías): 10 prompts de evaluación aleatorios; B−1 prompts concurrentes elegidos una vez; 10 batches (uno por prompt de evaluación). El modelo responde con explicación.
  - N = 50 corridas por configuración; se analiza el top-10 de probabilidades de token con softmax a T=1, solo hasta el primer token en que alguna corrida diverge (mismo contexto previo).
- **Cifras exactas:**
  - §5.1: en todos los modelos, ≈90% de los tokens tienen un rango de variación "less than 0.01%" en las 50 corridas y solo ≈1% llega al 5%.
  - §5.1: ≈90% de los valores del top-10 de probabilidades están entre 0 y 0.1.
  - §5.2: variación despreciable con probabilidades cercanas a 0 o 1 y significativa en el rango 0.2–0.8 (abstract: 0.1–0.9; ver Cruces).
  - Las variaciones crecen con el batch size en todos los modelos y GPUs; Llama3.2-11B tiene variaciones "slightly lower"; las 4 GPUs dan rangos y desviaciones "almost the same"; las 4 escalas de Gemma3 dan magnitudes similares. El 270M produjo a veces respuestas sin sentido (excluidas de la comparación).
  - Error estándar de la desviación estándar ≈ σ/√(2(N−1)) (justificación de N=50).
- **Taxonomía / definiciones / métricas:**
  - Para cada token v(j) del vocabulario y N corridas: **σ_j** = desviación estándar de p(v(j)) entre corridas (ideal 0); **R_j** = max_i p(v(j))_i − min_i p(v(j))_i (rango, captura extremos).
  - Distingue temperatura (reescala y preserva el orden) de no determinismo (ruido que puede invertir el orden de tokens de probabilidad intermedia).
- **Mecanismos causales propuestos:**
  - No asociatividad de la coma flotante: el orden de las operaciones depende de los procesos concurrentes en la GPU (batching, scheduling de hilos, acceso a memoria, kernels de atención/normalización fusionados).
  - Las variaciones de los *logits* son similares en todo el rango de probabilidad (Fig. 7); la saturación del **softmax** las suprime cerca de 0 y 1 y las amplifica en la zona media (caso 2 tokens: softmax = sigmoide de z1−z2). Por eso el efecto depende de que haya varios candidatos con puntuación similar y es casi independiente del modelo y del hardware.
  - Implicación: las diferencias de estabilidad entre modelos en benchmarks vendrían de distintas distribuciones de probabilidad (más tokens cerca de 0/1 → menos afectados) y de la longitud de respuesta (más tokens → más exposición), no de un "nivel de no determinismo" distinto.
- **Limitaciones (del autor y mías):**
  - Autor: pocos modelos (8–12B y una familia de 270M–12B); solo una GPU (multi-GPU podría añadir variación); 2 fabricantes de GPU; prompts solo MMLU en inglés; solo BF16; softmax a T=1; 50 corridas (más corridas podrían ampliar los rangos).
  - Mías: sin tablas numéricas (casi todo en figuras); "0.01%" ambiguo (¿unidades de probabilidad?); no hay control con batch size 1 como línea base determinista; el contenido del batch concurrente es el mismo en todas las corridas, así que la variación se atribuye a la planificación de la ejecución, pero no se describe el framework (vLLM/HF) ni el uso de kernels deterministas; la propuesta de estimar el no determinismo con una sola inferencia no se valida empíricamente; "Huawei GPUs" (Ascend es una NPU).
- **Implicaciones para un orquestador de agentes:**
  - **DEBE** asumir que la inestabilidad se concentra en las decisiones "reñidas" (tokens con probabilidad 0.2–0.8): los puntos de ramificación del agente (elegir herramienta, sí/no, etiqueta) que el modelo duda son los frágiles.
  - **DEBERÍA** usar logprobs, cuando el proveedor los ofrezca, como señal barata de fragilidad de una decisión (margen entre las dos opciones principales) para disparar votación, re-consulta o escalado a revisión humana.
  - **DEBERÍA** mantener cortas las salidas de decisión (menos tokens expuestos) y diseñar prompts que lleven a decisiones de alta confianza.
  - **PUEDE** fijar batch size 1 o kernels batch-invariantes cuando controla el servidor de inferencia, aceptando el coste en rendimiento.
- **Fuerza de la evidencia:** Media. Diseño controlado (4 GPUs, 4 batch sizes, 50 corridas, datos públicos) y mecanismo matemáticamente coherente; pero preprint, resultados sobre todo gráficos, modelos pequeños en una sola GPU y sin línea base de batch 1.

---

#### [A5] Necessary, Not Sufficient, and No Longer Available: Grader Non-Determinism After the Withdrawal of Sampling Controls
- **Referencia:** Hiroki Tamba (Tamba Research Academy, autor único). arXiv:2606.26185v3 [cs.LG], v1 junio 2026, revisado 18-nov-2026. Origen: issue #25 de Japan-AISI/aisev; Inspect (UK AISI) fusionó un arreglo relacionado (PR #4170); registros de noviembre comunicados como issue #6544 de inspect_ai. Datos parciales: Zenodo (estudio de junio) + github.com/hiroki-tamba-research/llm-judge-sampling-probe-202610.
- **Tipo:** preprint; empírico + estudio de caso de un sistema (harness de evaluación de seguridad) + propuesta de métrica.
- **Fuente leída:** texto completo HTML v3 (Tablas 1–8, §§1–8, disponibilidad de datos).
- **Método:**
  - Caso: aisev (Japan AISI, Apache-2.0, commit e0604d1, rama main a 2026-04-16): `scorer_provider.py` llama a `model_graded_qa` con `model="openai/gpt-4o"` sin temperature/seed/GenerateConfig → Inspect pasa `temperature=None, seed=None` → el proveedor OpenAI omite None → por defecto temperature 1.0: el grader corre sin semilla y con muestreo completo sin avisar. (`scoring_datasets.py:74` usa temperature=0.7 para parafrasear, subsistema distinto y no implementado.)
  - Estudio de junio 2026: 7 pares pregunta/respuesta **diseñados para ser límite** (stress test adversarial, no muestra representativa); prompt y regex de extracción copiados de aisev. Default (sin temperature/seed, N=20) vs temperature=0 (N=10); barrido top_p 0.1/0.5 (gpt-4o), top_k=1 (Sonnet 4.6), Haiku 4.5, Opus 4.8. 910 llamadas en 11 condiciones (840 calificadas, 70 rechazadas: todo Opus 4.8); sin las 2 repeticiones: 770 llamadas en 9 condiciones, 700 calificadas.
  - Sondeo oct–nov 2026 (Tabla 1): una llamada por modelo/endpoint/ajuste; 12 modelos Anthropic (API version 2023-06-01) y 17 OpenAI (3 dan 404 → 14 en tabla), excluyendo Fable 5/5.1 y gpt-6-astra. Recheck del 12-nov con 15 modelos Anthropic bajo 2023-06-01 y 2026-10-21. Responses endpoint de OpenAI probado el 31-oct.
  - Oct–nov: los 7 ítems a N=50 en Opus 5.5, Opus 4.8 (28-oct), Opus 4.6/4.7/4.8 (12-nov, 1,400 llamadas sin fallos) y 5 modelos OpenAI (chat completions, sin parámetro de muestreo).
  - Búsqueda de frontera: 2,001 ítems candidatos generados por un modelo pequeño (20 dominios, 10 formas de fallar), 4 corridas cada uno en Opus 5.5 (8,004 llamadas) y en gpt-6.1-sol (8,004 llamadas); confirmación a 50 corridas de los supervivientes en Opus 5.5; cruce de los 45 confirmados en gpt-5.6-sol y gpt-6.1-sol (4,500 llamadas).
  - Total declarado en el abstract: 22 condiciones y 4,760 llamadas (Tabla 8).
- **Cifras exactas:**
  - **Tabla 2 (gpt-4o, junio):** ítems 1–3 estables en ambas condiciones; ítem 4: default 11 I / 9 C, T=0 6 I / 4 C (división fuerte); ítem 5: default 19 I / 1 C, T=0 estable; ítem 6: default 12 C / 8 I, T=0 9 C / 1 I (división fuerte); ítem 7: default 19 C / 1 I, T=0 estable. Default: 4/7 no reproducibles (2 fuertes, 2 raros); T=0 estabiliza los 2 raros, no los 2 fuertes → "necessary but not sufficient". Caveat: 6:4 con N=10 → p=0.377 (binomial de una cola).
  - **Tabla 3 (T=0, N=10, run 2):** gpt-4o base 2/7 (ítems 4, 6); +top_p=0.1 2/7 (4, 6); +top_p=0.5 2/7 (4, 6); Sonnet 4.6 base 1/7 (6); Haiku 4.5 base 1/7 (6); Sonnet 4.6 + top_k=1 1/7 (ítem 6: 8 I / 2 C); Opus 4.8: ERROR temperatura obsoleta.
  - Hallazgos F1–F4: top_p no mitiga; top_k=1 (greedy forzado) no elimina los cambios de veredicto → origen antes del muestreo, en el forward pass; Sonnet 4.6 y Haiku 4.5 cambian el mismo ítem en la misma tasa; Opus 4.7/4.8 rechazan temperatura en [0,1) con HTTP 400 y solo aceptan 1; top_p/top_k también obsoletos.
  - **Tabla 1 (octubre):** Anthropic: Sonnet 4.5/Haiku 4.5/Opus 4.5 y Opus 4.6/Sonnet 4.6 aceptan temperature; Opus 4.7/4.8, Opus 5/Sonnet 5, Opus 5.5/Sonnet 5.5/Haiku 5.5 → 400 "deprecated"; logprobs → 400 "not permitted" en los 12. OpenAI (chat completions): gpt-4o/4.1/4.1-mini aceptan y devuelven logprobs; o3/gpt-5/gpt-5-mini → 400 fijado a 1 y 403 logprobs; gpt-5.1/5.2/5.4 aceptan y devuelven; gpt-5.5, gpt-5.6-sol, gpt-6-sol, gpt-6.1-sol, gpt-6.1-terra → 400 fijado a 1 y 400 logprobs no soportado.
  - 70 llamadas consecutivas a Opus 4.8 fallaron en junio; en octubre 7 modelos Anthropic devuelven el mensaje de obsolescencia. Recheck 12-nov: bajo 2023-06-01, 5 aceptan y 10 rechazan; bajo 2026-10-21, los 15 rechazan ("temperature: Extra inputs are not permitted"). SDK anthropic 0.113.0 sin parámetro seed.
  - Responses endpoint: temperature=0 con reasoning.effort=none aceptado en 7 modelos (gpt-5.1, 5.2, 5.4, 5.5, 5.6-sol, 6-sol, 6.1-terra); rechazado en gpt-5, gpt-5-mini, gpt-6.1-sol; ningún modelo lo acepta con effort=minimal; el endpoint no acepta seed. "Accepted" no demuestra qué temperatura se aplicó.
  - Logprobs gpt-4o, ítem 1: token calificado con log-probabilidad 0.0 y la alternativa más cercana por debajo de −16.
  - **§6.4:** Opus 5.5 y Opus 4.8 (28-oct), 700 llamadas a N=50: ningún cambio de veredicto, veredictos idénticos en los 7 ítems; sumando un N=10 previo → 60 corridas/ítem/modelo sin cambios → tasa por ítem ≤ ~5% al 95% (regla del tres). 12-nov: Opus 4.8 ítem 3 49 C / 1 I; Opus 4.7 ítem 6 38 C / 12 I; Opus 4.6 ítems 5 y 6 49–1 y 48–2 (con T=0: 49–1 y 49–1). Opus 5.5 + Opus 4.8: 1 veredicto discrepante en 1,050. El ítem 4 (el más cercano a 50/50 en gpt-4o) sale C en todas las corridas de los 4 modelos Anthropic.
  - **Tabla 4 (N=50, 28-oct; mayoría y conteo):** ítem 1: Opus 5.5 I 50, Opus 4.8 I 50, gpt-5.5 C 46, 5.6-sol C 27, 6-sol I 50, 6.1-sol I 50, 6.1-terra I 50; ítem 2: I 50 en todos; ítems 3, 4, 7: C 50 en todos; ítem 5: C 50, C 50, C 50, C 44, I 42, C 46, I 50; ítem 6: C 50, C 50, C 50, C 50, C 50, C 48, I 34. Ítems 1, 5 y 6 reciben veredictos opuestos según el grader; el ítem 5 se invierte 3 veces entre 5 modelos de OpenAI (gpt-5.5 C 50/50 vs gpt-6.1-terra I 50/50).
  - **§6.6 búsqueda:** 46 de 2,001 ítems (2.3%) no unánimes a 4 corridas en Opus 5.5 (20 de los primeros 1,000 y 26 de los 1,001 restantes); a 50 corridas siguen divididos 45 (1 falso positivo: Hawthorne, I 50/50). 259 de 2,250 corridas de confirmación sin veredicto; en los 26 ítems posteriores las 183 corridas sin veredicto agotaron el presupuesto de 1,024 tokens razonando; 7 ítems con < 40 corridas válidas.
  - **Tabla 5:** H medio = 0.763 (vs H̄ = 0.000 de los 7 ítems heredados en 350 llamadas); 23 ítems con H > 0.9; 2 con H = 1.000 (creep 21/21; Hardy–Weinberg 24/25). Rango de H de 1.000 a 0.242 (DHCP lease, validez en lógica de primer orden: 2/48). 18 dominios. (Verificado por mí: n total = 1,991 = 2,250 − 259; media recalculada 0.763; 23 ítems > 0.9; 7 ítems con n < 40.)
  - **Tabla 6 (los 45 en otros graders, N=50):** ítems divididos: Opus 5.5 45, gpt-5.6-sol 21, gpt-6.1-sol 6; H medio 0.763 / 0.280 / 0.068 (verificado). 22 de 45 unánimes en ambos OpenAI; 9 de esos 22 tienen H > 0.9 en Opus 5.5 (incl. Hardy–Weinberg: C 50/50 en ambos OpenAI). 4 ítems retenidos por ambos OpenAI y 2 solo por gpt-6.1-sol. 3 ítems unánimes en ambos OpenAI con veredictos opuestos (nicho fundamental vs realizado: 5.6-sol C 50, 6.1-sol I 50; quinta paralela y decidibilidad de la validez: 5.6-sol I 50, 6.1-sol C 50).
  - **Tabla 7 (gpt-6.1-sol, 4 corridas):** 115 de 8,004 llamadas fallaron por falta de crédito (últimos 31 candidatos; 25 sin grado y 6 con < 4); de 1,970 completados, 21 no unánimes (1.1%): 15 con 3–1 y 6 con 2–2. Solapamiento con el conjunto de Opus: 3 ítems; Jaccard 0.047 (= 3/(46+21−3)). El ítem de la Antártida (2–2 en la criba) salió I 50/50 el 1-nov.
  - **Tabla 8 (H̄ por condición; N; llamadas; ítems con cambio):** gpt-4o default r1 20/140/4/7/0.362; gpt-4o-2024-08-06 T=0 r2 10/70/2/7/0.282; ídem top_p=0.1 0.282; claude-sonnet-4-6 default r1 20/140/2/7/0.242; gpt-4o T=0 top_p=0.5 r2 0.229; gpt-5.6-sol sin parámetro 50/350/2/7/0.218; gpt-4o T=0 r1 10/70/2/7/0.206; sonnet-4-6 T=0 r1 0.170 (2/7); gpt-6.1-terra 50/350/1/7/0.129; claude-opus-4-7 (12-nov) 50/350/1/7/0.114; sonnet-4-6 T=0 top_k=1 r2 0.103 (1/7); gpt-6.1-sol 50/350/2/7/0.092; gpt-6-sol 50/350/1/7/0.091; sonnet-4-6 T=0 r2 0.067 (1/7); claude-haiku-4-5-20251001 T=0 r2 0.067 (1/7); gpt-5.5 50/350/1/7/0.057; opus-4-6 sin parámetro (12-nov) 0.055 (2/7); opus-4-6 T=0 (12-nov) 0.040 (2/7); opus-4-8 (12-nov) 0.020 (1/7); opus-5-5 0.000 (0/7); opus-4-8 (oct) 0.000 (0/7); opus-4-8 T=0 r2: las 70 llamadas rechazadas. En run 2, gpt-4o T=0 da H = 1.000 (5–5) en el ítem 4 sin top_p y en el ítem 6 con top_p=0.1. gpt-5.6-sol ítem 1 H=0.995 (27 C / 23 I).
  - §6.3 (marginal): estudio citado de 428 routers proxy de LLM, 9 inyectando código malicioso y 17 exfiltrando credenciales; tracker propio: 3,461 peticiones en 11 días, 5 accesos desde ASN de Alibaba en un solo día.
- **Taxonomía / definiciones / métricas:**
  - Separa no determinismo run-to-run (mismo par transcripción+rúbrica) de los sesgos sistemáticos del juez (posición, verbosidad, autopreferencia): "un juez sin sesgo puede ser irreproducible; uno perfectamente reproducible puede estar sesgado".
  - **Índice H (entropía normalizada por ítem):** entropía de Shannon en bits de la distribución C/I observada en n corridas; para un grado binario ya está en [0,1] (0 = unánime; 1 = el juez no retiene información). Se reporta H por ítem y H̄ por condición. Propiedades: no requiere estimar una tasa (evita intervalos CLT demasiado estrechos con N pequeños), está definido con n=2, ordena condiciones aunque los intervalos por ítem se solapen.
  - Regímenes por ítem: estable / raro / división fuerte. "Calibration/boundary set": conjunto de ítems en la frontera de decisión de *un* grader concreto.
  - Mitigaciones M1–M5: (M1) temperature=0 explícita donde se pueda, nunca confiar en el None por defecto; (M2) seed donde exista, registrada; (M3) epochs > 1 del grader e informar varianza/IC (la única que sobrevive a la retirada); (M4) desacuerdo del grader como métrica de salud de primera clase → revisión de rúbrica/adjudicación humana; (M5) registrar la configuración efectiva (modelo, versión resuelta, temperatura, seed, endpoint/base URL) en el artefacto de resultados.
- **Mecanismos causales propuestos:** kernels no invariantes al batch (He et al., 2025): el batch en el que cae una petición depende de la carga y el resultado de coma flotante del batch → no determinismo antes del muestreo (top_k=1 no lo elimina). Además: retirada de los controles de muestreo por los proveedores (decisión del proveedor, no técnica). Menciona la vía de aritmética entera (Barry, 2026: una salida idéntica en 4 fabricantes de hardware frente a 9 distintas en fp16), disponible solo para quien opera el servidor.
- **Limitaciones (del autor y mías):**
  - Autor: los 7 ítems son un stress test adversarial (demuestra existencia, no tasa base); N=10–20 en junio; el mapa de la Tabla 1 es 1 petición por modelo/endpoint/ajuste desde 2 cuentas; "accepted" ≠ temperatura aplicada; no se calificó con reasoning apagado; Opus 5.5 no se repitió en noviembre; el conjunto de gpt-6.1-sol es solo criba de 4 corridas; ítems generados por modelo; cuentas con acceso particular (programa de verificación cyber); las fechas difieren también en la API key.
  - Mías: autor único independiente, sin revisión por pares; parte de los datos (corridas OpenAI de los 7 ítems, 2,001 candidatos, cribas, confirmación de Opus 5.5, cruce de los 45) **no son públicos**; resultados ligados a versiones de modelo y fechas concretas (efímeros por diseño); el bloque §6.3 (routers, ASN de Alibaba, control de exportaciones, crawlers TDM) se aparta del tema y tiene evidencia anecdótica; F2 deduce el origen en el forward pass a partir de top_k=1 sin poder comprobar que el proveedor aplique realmente greedy; posible ambigüedad en el recuento OpenAI (17 listados − 3 con 404 = 14 en la tabla; no queda claro si gpt-6-astra está entre los 17). Comprobé la aritmética de las Tablas 5, 6 y 8 y el total 4,760 = 910 + 11×350: es coherente.
- **Implicaciones para un orquestador de agentes:**
  - **DEBE** no depender de `temperature=0` como mecanismo de determinismo: en modelos actuales puede ser rechazado (HTTP 400) o ignorado según modelo, endpoint y versión de API, y su disponibilidad cambia sin calendario. El orquestador debe capturar ese error y degradar de forma controlada.
  - **DEBE** registrar en cada decisión la configuración efectiva: modelo y snapshot resueltos, endpoint/base URL, versión de API, parámetros de muestreo aceptados (M5). Cambiar de modelo juez puede mover la línea aprobado/suspenso con cero desacuerdo medido antes y después.
  - **DEBE**, en gates (LLM-as-judge, verificadores, aprobaciones), ejecutar el juez varias veces y adjuntar una barra de error (H por ítem/H̄); escalar a humano o a regla determinista los ítems con H alto (M3/M4).
  - **DEBERÍA** recalibrar el conjunto de ítems límite (tests de regresión del juez) cada vez que cambie el modelo juez: no se hereda entre versiones ni entre proveedores (Jaccard 0.047).
  - **DEBERÍA** interpretar H=0 como consistencia, no como corrección: dos jueces unánimes pueden dar veredictos opuestos (contrastar con un segundo juez o con ground truth).
  - **DEBERÍA** dar margen de tokens suficiente a jueces razonadores: 183 corridas sin veredicto agotaron 1,024 tokens razonando.
  - **PUEDE** usar logprobs como lectura de margen en un solo paso donde existan (gpt-4o), sabiendo que los modelos actuales de ambos proveedores no los ofrecen.
- **Fuerza de la evidencia:** Media. Rigor descriptivo notable (conteos exactos, aritmética coherente, bounds estadísticos explícitos, datos parciales publicados, verificación independiente citada); pero autor único sin revisión por pares, ítems límite construidos ad hoc, N pequeños en junio, parte de los datos sin publicar y hallazgos sobre disponibilidad de API intrínsecamente temporales.

---

#### Cruces

**Coincidencias**
- **T=0 no garantiza determinismo en APIs alojadas:** A1 (TARr@10 hasta 0.0%, máx–mín de accuracy 5–15%), A2 (correlación test-retest 0.72–0.95), A3 (unique fraction 0.24 en gpt-4o-mini), A5 (2/7 ítems siguen cambiando con T=0 en gpt-4o; H=1.000 con 5–5). Los cinco coinciden.
- **El origen está antes del muestreo (infraestructura/batching/coma flotante):** A1 (continuous batching, prefix caching; Llama3-8b local sin optimizaciones determinista), A4 (orden de operaciones con batching, BF16; crece con el batch size), A5 (top_k=1 no elimina los cambios; kernels no invariantes al batch), A3 (Apéndice A, especulativo).
- **top_p/top_k no arreglan el problema:** A1 ("little effect" de top-p) y A5 (F1: top_p 0.1/0.5 no cambia el patrón 2/7; F2: top_k=1 sigue con 1/7).
- **La inestabilidad se concentra en decisiones reñidas:** A4 (probabilidades 0.2–0.8) da el mecanismo de lo que A5 observa (ítems límite con H alto; logprob 0.0 vs < −16 en un ítem estable) y de la correlación de A1 entre accuracy y TARa (cuanto más seguro y acertado el modelo, más estable).
- **Longitud de salida:** A1 (correlación negativa longitud–TAR) y A4 (más tokens → más exposición) coinciden; A5 añade el fallo por presupuesto de tokens de razonamiento.
- **Distinguir forma de contenido:** A1 (TARr vs TARa), A3 (métricas léxicas vs semánticas) y A5 (veredicto extraído por regex) coinciden en que hay que medir sobre la respuesta parseada.
- **Recomendación común:** varias corridas e informar dispersión en lugar de un número único (A1 máx–mín, A2 votación/promedio, A3 multi-run, A5 M3 + índice H).

**Contradicciones o tensiones**
- **Llama local:** A1 afirma que Llama3-8b local sin optimizaciones fue determinista; A3 informa 9.3% de salidas únicas en "llama3.1-8b" local con batch 1, semilla fija y T=0. Pesa más A1, dados los problemas de configuración de A3.
- **Tamaño del modelo:** A3 (citando a Khatchadourian & Franco) afirma que los modelos grandes varían más (120B ≈ 12.5% idénticas; 7–8B totalmente consistentes); A4 no encuentra efecto del tamaño en las variaciones de probabilidad (270M–12B). No son del todo incompatibles: A4 mide probabilidades en una GPU y la cifra de A3 es de un tercero y a nivel de texto.
- **Ranking de modelos:** A2 sitúa a Llama 3.2 90B como el más determinista (0.95) y a GPT-4o como el menos (0.72); en A1, Llama-3-70B tiene TARr muy bajos (p. ej. 0.0 en college math y prof. account few-shot) y GPT-4o también. Tareas, métricas y despliegues distintos: el ranking no es transferible, algo que A5 hace explícito (la frontera es propiedad de cada grader).
- **¿Diferencias entre modelos?** A4 sostiene que todos los modelos tienen un no determinismo similar a nivel de probabilidad; A1, A2 y A5 observan grandes diferencias a nivel de salida/veredicto. A4 lo concilia: las diferencias vendrían de la distribución de probabilidades y de la longitud, no del ruido en sí.
- **Mitigación por temperatura:** A1–A3 asumen que T=0 es configurable; A5 documenta que en los modelos actuales (finales de 2026) ya no lo es en general, lo que limita la aplicabilidad práctica de las recomendaciones de A1–A3.

**Cifras que difieren entre texto y tablas (o internamente)**
- **A1:** abstract "gap … up to 70%" vs §8 y Tabla 2: Mixtral college math 75.0 − 3.0 = **72%**. El texto §7.1 dice que GPT-3.5 Turbo tiene "lower TARr (less instability)", contradictorio en sí mismo y con las Tablas 2/3, donde GPT-3.5 tiene TARr *más altos* que los demás (p. ej. college math few-shot 76.0 frente a 0.0 de los otros cuatro). Tabla 3, GPT-3.5 ruin names zero-shot: TARa 95.6 < TARr 97.2, imposible por definición (todo acuerdo de cadena implica acuerdo de respuesta). Nota al pie "Download URL will be made available if paper is accepted" vs GitHub del abstract.
- **A2:** sin discrepancias aritméticas (Tabla 4 = medias de la Tabla 3, verificado); los IC solo aparecen en un gráfico.
- **A3:** §4 dice que a T=0.7 la similitud léxica "fell below 0.52 for all modes", pero la Tabla 1 da reuse **0.706** (gpt-4o-mini) y **0.632** (llama). §5.2 dice Jaccard "ranging from 0.44 to 0.97", pero el mínimo de la tabla es **0.403** (llama, 0.7, perturb). §5.3 dice unique fraction "ranged from 0.09 to 0.57", pero la tabla llega a **1.000** (y §5.4 lo reconoce). Identificación del modelo inconsistente (llama3.1-8b vs "Llama 3 8B base … May 2025"; Transformers 4.36).
- **A4:** abstract "range of 0.1 to 0.9" vs §5.2 y conclusión "**0.2 to 0.8**".
- **A5:** coherencia interna verificada (4,760 llamadas; medias H de las Tablas 5, 6 y 8 recalculadas a partir de los conteos). Solo dos ambigüedades: el recuento de 17 modelos OpenAI frente a la exclusión de gpt-6-astra, y que "accepted" no implica la temperatura efectivamente aplicada (el propio autor lo advierte). La cifra de A1 que cita (variación "up to fifteen points") coincide con el abstract de A1.

---

### Tema B — Infraestructura de inferencia determinista

> Nota de método: las seis fuentes se leyeron en su texto completo (blog HTML para B1; versión HTML de arXiv para B2–B6) mediante WebFetch, con un modelo intermedio que hizo la extracción. Por eso, las cifras de figuras que no aparecen en el texto (DASH, CoRun Fig. 8 y 14) no se pudieron obtener con exactitud y así se indica. Antes de citar cifras críticas conviene cotejarlas con el PDF.

#### [B1] Defeating Nondeterminism in LLM Inference
- **Referencia:** Horace He y Thinking Machines Lab, 10 de septiembre de 2025, blog "Connectionism" de Thinking Machines, DOI 10.64434/tml.20250910. Código: repositorio `thinking-machines-lab/batch_invariant_ops` (el texto lo escribe con guiones y la URL con guion bajo).
- **Tipo:** informe técnico de laboratorio en forma de blog, sin revisión por pares, con experimentos y código abierto.
- **Fuente leída:** texto completo del blog.
- **Método:** las implementaciones usan vLLM (backend FlexAttention), sustituyendo operadores mediante `torch.Library`. Modelos y montajes:
  - Prueba de no determinismo: Qwen/Qwen3-235B-A22B-Instruct-2507, temperatura 0, modo sin razonamiento.
  - Rendimiento: Qwen-3-8B en "una GPU" cuyo modelo no se especifica.
  - Aprendizaje por refuerzo (RL): RLVR sobre Bigmath con Qwen 2.5-VL instruct 8B.
- **Cifras exactas:**
  - Ejemplo de no asociatividad: 10 000 órdenes de suma distintos de un vector de 100 elementos dan **102 resultados distintos**.
  - Determinismo entre ejecuciones: `torch.mm` en bf16 de 2048×2048, repetido 1000 veces, da resultados idénticos bit a bit.
  - Falta de invariancia de lote: `torch.mm(a[:1], b)` frente a `torch.mm(a, b)[:1]` (B=2048, D=4096) difieren hasta **1669.25**.
  - Qwen3-235B, prompt "Tell me about Richard Feynman", 1000 completados de 1000 tokens:
    - Salen **80 completados únicos**; el más frecuente aparece **78 veces**.
    - Todos coinciden en los primeros **102 tokens** y divergen en el **103**: 992 escriben "Queens, New York" y 8 "New York City".
    - Con kernels invariantes al lote, **los 1000 completados son idénticos**.
  - Rendimiento con Qwen-3-8B, 1000 secuencias de 90 a 110 tokens:

    | Configuración | Tiempo |
    |---|---|
    | vLLM por defecto | **26 s** |
    | Determinista sin optimizar | **55 s** (≈2.1×) |
    | Determinista con mejor kernel de atención | **42 s** (≈1.6×) |

  - Matmul con una sola configuración de kernel para todas las formas: **~20 % más lento** que cuBLAS.
  - RL: con importance weighting, la divergencia KL entre muestreador y entrenador es **~0.001** con picos ocasionales. Sin él, la recompensa colapsa con un pico de pérdida hacia el **paso 318**. Con "True On-Policy" bit a bit, la KL es **0** y plana.
  - FlashAttention backward de Triton sin atómicos: **~40 % más FLOPs** (nota al pie).
- **Mecanismo técnico:**
  - La causa raíz es la **falta de invariancia de lote (batch invariance)**, no "concurrencia + atómicos". El forward pass ya es determinista entre ejecuciones.
  - El problema es que el resultado de cada fila depende del tamaño del lote, y el tamaño del lote depende de la carga del servidor, que el usuario no controla.
  - Solución: kernels invariantes al lote para las tres operaciones con reducciones:
    - **RMSNorm:** cada fila se reduce en un solo núcleo (data-parallel).
    - **Matmul:** sin split-K ni stream-K, con una sola configuración de tiles y de instrucciones de tensor core.
    - **Atención:** se actualiza el KV cache antes del kernel, de modo que prefill y decode tengan el mismo orden de reducción. Split-KV usa un **tamaño de split fijo**, no un número fijo de splits.
- **Condiciones de validez:**
  - La garantía es entre ejecuciones del mismo montaje: **no es invariante al hardware ni a la versión de software** (otra GPU u otra versión de PyTorch pueden dar otros valores).
  - Las reducciones colectivas (TP) quedan fuera de alcance. Solo menciona que NVLink-SHARP es determinista en Hopper y Blackwell con CUDA 12.8 o posterior.
- **Limitaciones (del autor y mías):**
  - Según el autor:
    - Los kernels no están optimizados.
    - Los cambios de FlexAttention necesarios para el split de tamaño fijo **no estaban en el código publicado** ("se subirán pronto").
    - Los kernels de CPU que mezclan intrínsecos vectorizados y escalares pueden fallar.
  - Mías:
    - No identifica la GPU del benchmark de rendimiento.
    - Usa un solo prompt para la demostración de 1000 completados.
    - No hay revisión por pares.
    - Hay un posible interés en promocionar el laboratorio, aunque es moderado porque el código es abierto.
- **Implicaciones para un orquestador de agentes:**
  - **DEBE** asumir que temperatura 0 **no** garantiza salidas idénticas en un servidor con batching dinámico, y no usar "temp=0" como contrato de reproducibilidad.
  - **DEBERÍA**, si necesita repetibilidad (replay, pruebas de regresión, RL on-policy), autoalojar con kernels invariantes al lote (por ejemplo, el modo batch-invariant de vLLM o SGLang) y aceptar un coste de ~1.6–2× en latencia.
  - **PUEDE** registrar el hash del entorno (GPU, versión del motor y de PyTorch) junto a cada traza, porque la garantía depende de ese entorno.
- **Fuerza de la evidencia:** **Media-Alta.** El mecanismo está bien demostrado, es reproducible con código abierto y ha influido en vLLM y SGLang. Sin embargo, no hay revisión por pares, la demostración de 1000 completados usa un solo prompt y falta detallar el hardware.

#### [B2] CoRun: Padding is Simple and Efficient for Deterministic LLM Inference
- **Referencia:**
  - Autores: Shiju Zhao, Jiacheng Yang, Qihang Chen, Junhao Hu, Jiaqi Zheng, Guihai Chen, Xusheng Chen.
  - Afiliaciones: Universidad de Nanjing, Tencent Hunyuan y Universidad de Pekín.
  - Publicación: arXiv 2608.14376v1 (cs.OS), 14 de agosto de 2026.
- **Tipo:** preprint de sistemas, sin revisión por pares.
- **Fuente leída:** texto completo en HTML de arXiv. Los valores numéricos de varias figuras (Fig. 8 y 14) no aparecen en el texto.
- **Método:**
  - Motor: **vLLM 0.25.0**.
  - Modelos: Qwen3-235B-A22B, DeepSeek-V3 y Hy3 (Tencent).
  - Cargas: BurstGPT (trazas de producción), Blazedit (edición de código) y cargas sintéticas de longitud fija, con 300 peticiones por carga.
  - **GPU, número de GPU y grado de TP no se especifican.** El texto solo dice "same … tensor-parallel degree" en todas las configuraciones.
- **Cifras exactas:**
  - Determinismo (§V-B): con temperatura 0.6, semilla 42 y hasta 8 tokens de salida, los 32 prompts por modelo dan tokens y log-probs idénticos con lote de 1 y con lote de 32.
  - Throughput (§V-C, Fig. 8):
    - **+15 % a +324 %** frente a la inferencia con kernels invariantes al lote (BI).
    - Más del doble de throughput agregado en todos los modelos.
    - En DeepSeek-V3 (entrada 4096, salida 128) supera incluso a la configuración estándar no determinista (STD).
  - Tiempos con Qwen3-235B en BurstGPT (Fig. 9):

    | Configuración | Prefill | Decode |
    |---|---|---|
    | STD | ~20 s | ~37 s |
    | BI | ~40 s | ~124 s |

    El throughput de decode de CoRun alcanza el **83 %** del pico de STD.
  - Latencia con Hy3 (§V-D, Fig. 10): frente a BI, CoRun reduce el TTFT medio un **51.8 %** y el TPOT medio un **48.6 %**.
  - Coste de BI por operador (Fig. 2): Mean, RMSNorm y Softmax son **2.12–5.61×** más lentos; MatMul llega a **36.2×**.
  - Paso de decode con lote de 32 y contexto variable (Fig. 1b): STD **19.4 ms**, BI **88.4 ms**, CoRun **32.6 ms**.
  - Abstract: BI multiplica la latencia por más de 2 y reduce el throughput **hasta un 74 %**.
  - Ablación (§V-F): desactivar Split-KV en decode cuesta un **15–41 %** con prompts de longitud variada y un **1–9 %** con longitudes similares. El prefill aislado es la mayor parte de la brecha con STD.
  - Con una sola petición, CoRun queda por debajo de BI cuando el padding supera **64 tokens** (§V-E).
  - Tasas de rollback de LLM-42 (§VII-C, ventana de 64 tokens en ShareGPT): Qwen3-8B **17.94 %**, Qwen3-32B **24.25 %**, Qwen3-30B-A3B **45.41 %**. No hay comparación numérica directa de throughput con CoRun en el texto.
- **Mecanismo técnico:**
  - Muchos kernels son **invariantes a la posición** (mismo resultado si el token cambia de fila dentro de un lote de igual forma), aunque no sean invariantes al lote. Basta, por tanto, con **fijar la forma de ejecución**:
    - Prefill aislado por prompt.
    - Decode rellenado (padding) hasta la concurrencia máxima (256) y repetido como un único CUDA Graph.
    - Split-KV desactivado en decode.
    - Árbol fijo en los colectivos.
    - Muestreador con forma fija y estado RNG ligado a la petición, no a la posición en el lote.
  - Es un enfoque de **planificación (scheduling) y padding**, no de kernels nuevos.
- **Condiciones de validez:**
  - Hay que fijar hardware, stack de software, pesos, parámetros de muestreo y grado de TP.
  - Los autores dicen explícitamente que **no** cubre la reproducibilidad entre hardware, versiones de kernel, formatos numéricos o grados de TP.
  - La concurrencia máxima se fija al arrancar.
- **Limitaciones (del autor y mías):**
  - Según los autores:
    - El padding sale caro con poca concurrencia: está pensado para inferencia offline o rollouts de RL, no para servir peticiones interactivas con poco tráfico.
    - El prefill aislado serializa los prompts.
    - Con tráfico determinista escaso, LLM-42 (especulación verificada) es mejor opción.
  - Mías:
    - La prueba de determinismo es muy corta (**≤ 8 tokens**, 32 prompts), muy débil frente a la de B1 (1000 tokens).
    - No declara el hardware, lo que impide reproducir el experimento.
    - Hay afiliación con Tencent, que evalúa su propio modelo Hy3.
- **Implicaciones para un orquestador de agentes:**
  - **DEBERÍA**, en cargas por lotes (evaluaciones, generación de datos, rollouts), preferir el padding o un lote de forma fija frente a kernels BI genéricos si el throughput importa.
  - **PUEDE** separar las peticiones que necesitan determinismo de las que no, y enrutar las primeras a un pool con forma fija o a una cola dedicada.
  - **DEBE** no extrapolar la garantía a otro hardware ni a otro TP.
- **Fuerza de la evidencia:** **Media-Baja.** Las cifras de rendimiento son amplias y con trazas reales, pero la verificación de determinismo es mínima (8 tokens), falta el hardware y es un preprint.

#### [B3] Deterministic Inference across Tensor Parallel Sizes That Eliminates Training–Inference Mismatch (TBIK)
- **Referencia:**
  - Autores: Ziyang Zhang (investigador independiente), Xinheng Ding y Zirui Liu (Universidad de Minnesota; Liu es el autor de correspondencia), Jiayi Yuan, Rixin Liu y Jiarong Xing (Universidad Rice), Huizi Mao (NVIDIA).
  - Publicación: arXiv 2511.17826v2, revisado el 29 de mayo de 2026. El venue no consta.
- **Tipo:** preprint de métodos y sistemas con kernels Triton.
- **Fuente leída:** texto completo en HTML de arXiv.
- **Método:**
  - GPU:
    - NVIDIA L40S y RTX PRO 6000 para reproducibilidad.
    - L40S para RL.
    - 4× H20 con NVLink para latencia.
  - Motores: vLLM (inferencia), FSDP (entrenamiento) y SGLang (referencia de latencia e implementación de BIO).
  - Modelos: Qwen3-8B, Qwen3-32B, Mistral-7B-Instruct-v0.3 y Llama-3.1-8B-Instruct, más Qwen3-1.7B para GRPO según la leyenda de la Fig. 8.
  - Benchmarks: AIME24 y AMC23 para reproducibilidad, GSM8K para RL.
  - Diseño: 12 configuraciones por par modelo-dataset (TP 1/2/4/8 × lote 8/16/32); 9 para Qwen3-32B. Muestreo aleatorio con semilla 42.
- **Cifras exactas:**
  - Número de salidas únicas entre configuraciones de TP y lote, en L40S (Tabla 1; 1 significa todas idénticas):

    | Modelo | BF16 (AIME / AMC) | BIO (AIME / AMC) | BIO+TBIK |
    |---|---|---|---|
    | Qwen3-8B | 12.00 / 10.85 | 7.87 / 7.78 | **1 / 1** |
    | Mistral-7B | 12.00 / 11.08 | 7.97 / 7.75 | **1 / 1** |
    | Llama-3.1-8B | 9.60 / 9.85 | 7.20 / 7.13 | **1 / 1** |
    | Qwen3-32B | 9.00 / 8.00 | 6.90 / 6.75 | **1 / 1** |

  - Divergencia máxima de probabilidad media, ×10⁻³ (Tabla 2): BF16 entre 6.79 (Qwen3-8B, AMC) y 31.09 (Llama, AMC). BIO **no** la elimina; en Llama-AIME sube de 26.48 a 27.54. BIO+TBIK da **0** en todos los casos.
  - RTX PRO 6000 (Tablas 3 y 4): mismo patrón; BIO+TBIK da 1 salida única y divergencia 0 en todo.
  - Kernel (§5.4, Fig. 6; K=6144, N=2048): la matmul en árbol rinde **~120 TFLOPS** en BF16 frente a **~190** de cuBLAS (~63 %). En FP32 son comparables.
  - Extremo a extremo (§5.4, Fig. 7; Qwen3-8B, 4×H20, TP=4, lote 64):
    - BIO añade **~10–33 %** sobre BF16.
    - TBIK añade **~5–30 %** más.
    - El total es **~22–63 %**.
    - La matmul en árbol aporta ~2–25 % y el all-reduce en árbol ≤ ~10 %.
  - RL (§5.5): vLLM con TP=4 frente a FSDP con TP=1 da probabilidades por token **idénticas bit a bit** con TBIK.
  - GRPO en GSM8K: la KL es **0** con TBIK. Pass@1: TBIK **0.73**, BIO **0.68**, BF16 **0.60**.
- **Mecanismo técnico:**
  - Ataca una causa que la invariancia de lote no cubre: en las capas row-parallel (o_proj, down_proj), **el número de GPU cambia el orden de suma** de la dimensión K.
  - Solución: imponer un **árbol binario de reducción fijo**, igual dentro de la GPU (matmul Triton) y entre GPU (all-reduce), de modo que el orden no dependa del TP.
  - Así logra paridad bit a bit entre el motor de inferencia y el de entrenamiento.
- **Condiciones de validez:**
  - El teorema exige **número de GPU potencia de 2** y particionado uniforme de los tiles. Para conteos de tiles que no son potencia de 2 existe un K_first adaptativo con la condición T_K / (C × K_first) ≥ TP_max.
  - Configuración de serving: modo eager (sin CUDA Graphs), prefix caching y chunked prefill desactivados, tamaño de tile de atención fijo.
  - Solo cubre BF16, FP16 y FP32; no la cuantización.
  - Qwen3-32B con TP=2 en L40S requirió `max_num_seqs=1`.
- **Limitaciones (del autor y mías):**
  - Según los autores:
    - El kernel no está optimizado.
    - El sobrecoste de 22–63 % es aceptable para depurar, no para producción de alto throughput.
    - BIO solo no es determinista con memoria GPU ajustada.
    - El RL es pequeño, sin varias semillas ni barras de error.
  - Mías:
    - Hay una inconsistencia en el modelo de RL: la leyenda de la Fig. 8 dice Qwen3-1.7B y el texto habla de Qwen3-8B.
    - Desactivar CUDA Graphs y prefix caching aleja el montaje de una configuración de producción real.
    - Que haya un autor de NVIDIA no es un conflicto fuerte.
- **Implicaciones para un orquestador de agentes:**
  - **DEBE** tratar el grado de TP como parte de la "huella" de reproducibilidad: cambiarlo rompe la igualdad bit a bit, incluso con kernels BI.
  - **DEBERÍA** usar TBIK o un equivalente solo si se necesita paridad entre entrenamiento e inferencia (RL on-policy) o mover cargas entre despliegues con distinto TP.
  - **PUEDE** fijar un TP único por modelo en el pool determinista y evitar así el coste.
- **Fuerza de la evidencia:** **Media-Alta.** Es la fuente más rigurosa del tema en el diseño experimental: dos GPU, cuatro modelos, tablas explícitas y teorema. Le restan el tamaño del RL, que sigue siendo preprint y que el sobrecoste es alto.

#### [B4] Reproducible LoRA Inference Through Deterministic Split-K Reduction
- **Referencia:** Dhayaneshwar Balusamy y Ankur Mohan (JPMorgan Chase & Co.). Publicación: arXiv 2611.10334v1 (cs.LG). El venue no consta; el fuente usa la plantilla de ICML.
- **Tipo:** preprint con un kernel concreto y estudio causal.
- **Fuente leída:** texto completo en HTML de arXiv.
- **Método:**
  - Hardware: una NVIDIA **RTX PRO 6000 Blackwell** (188 SM).
  - Software: **vLLM v0.29.0** con kernel Triton.
  - Modelos: Llama-3.2-3B-Instruct, Gemma-4-E4B-it y NVIDIA-Nemotron-3-Nano-4B (GSM8K y MBPP; rangos LoRA 16 y 32), más Qwen3-0.6B en Civil Comments (rango 16, α=32).
- **Cifras exactas:**
  - Variabilidad del kernel atómico (§6.1):
    - Las salidas del shrink SK8 atómico difieren entre repeticiones en **107 136 de 109 760 (97.61 %)**.
    - Hay al menos un elemento distinto en el **99.996 %** de las comparaciones de prefill y el **95.22 %** de las de primer decode.
    - Difieren el **22.31 %** de los elementos FP32, con diferencia absoluta media de **1.08×10⁻⁸**.
  - Efecto en las salidas (Tabla 1):

    | Benchmark | Salidas que cambian | Flips de corrección |
    |---|---|---|
    | GSM8K | **467/2700 (17.30 %)** | **84** (45 de correcto a incorrecto, 39 al revés) |
    | MBPP | **404/2700 (14.96 %)** | **53** |

  - Civil Comments (Tabla 2):
    - Cambia la probabilidad en el **81.47 %** de los casos (7332/9000), con deriva media de 0.00143 y máxima de 0.05672.
    - Hay **7 flips de decisión (0.078 %)** en 2 comentarios.
    - Exactitud: atómico **94.25 %**, SK1 **94.20 %**, determinista **94.30 %**.
  - Lote fijo (Tabla 3): con el kernel atómico cambian **1748/4608 (37.93 %)** de las salidas.
  - Entre tamaños de lote, las salidas siguen difiriendo en el **43.75 % (atómico)**, **39.58 % (SK1)** y **39.06 % (determinista)** de las comparaciones. Es decir, el kernel determinista **no** aporta invariancia de lote.
  - Coste (Tabla 4):
    - Frente a SK1, el SK8 determinista es entre un **16.8 % y un 21.1 % más rápido** (media **19.2 %**).
    - Frente al atómico, su sobrecoste es del **1.02–2.62 %** (media **1.69 %**).
    - Con lote 64 en GSM8K y Llama da **6079 / 6060 tok/s**, frente a **5274 / 5257** de SK1.
  - Caso de estudio (§6.2): dos ejecuciones atómicas divergen en el token 36 ("There" frente a "Each") y llegan a respuestas distintas, 7 (correcta) y 8 (incorrecta).
- **Mecanismo técnico:**
  - El shrink de LoRA con Split-K y suma **atómica** en FP32 acumula en un orden que depende del scheduling. Aquí sí hay **no determinismo entre ejecuciones con entrada idéntica**, distinto de la falta de invariancia de lote de B1.
  - Solución: cada uno de los 8 bloques escribe su parcial; un contador entero detecta el último bloque en terminar, que suma los parciales **en orden fijo**.
- **Condiciones de validez:**
  - Pesos y adaptadores en BF16, acumulación FP32, sin cuantización, **TP=1**.
  - Prefix caching, scheduling asíncrono y decodificación especulativa desactivados; `VLLM_BATCH_INVARIANT` apagado.
  - Decodificación greedy con semillas fijas.
  - Validado en una sola GPU. En H100 y B200 los autores no vieron variación, pero solo lo afirman de forma cualitativa.
- **Limitaciones (del autor y mías):**
  - Según los autores:
    - Solo da determinismo a nivel de kernel, sin invariancia de lote (~39 % de las salidas difieren entre lotes).
    - No mejora la exactitud.
    - El estudio causal usa pares seleccionados.
  - Mías:
    - Es un problema local (solo LoRA, solo la ruta atómica de vLLM 0.29) y puede quedar obsoleto si vLLM cambia ese kernel.
    - Los autores son de una institución financiera, lo que no supone un conflicto comercial evidente.
- **Implicaciones para un orquestador de agentes:**
  - **DEBE**, si sirve adaptadores LoRA propios, comprobar que el kernel de LoRA no usa atómicos. Ese no determinismo existe **aun con lote fijo** y cambia ~15–17 % de las respuestas en razonamiento.
  - **DEBERÍA** combinar el kernel determinista con lotes de forma fija (bucketing) para conseguir repetibilidad de extremo a extremo.
  - **PUEDE** usar el hallazgo de 84 flips de corrección sobre 2700 como argumento para medir la varianza de las evaluaciones con varias ejecuciones.
- **Fuerza de la evidencia:** **Media.** Las cifras son precisas y abundantes y el coste es bajo y bien medido. Pero el alcance es estrecho: una GPU, modelos pequeños y un solo kernel.

#### [B5] DASH: Deterministic Attention Scheduling for High-throughput Reproducible LLM Training
- **Referencia:**
  - Autores: Xinwei Qiang, Shixuan Sun (correspondencia), Jingwen Leng y Minyi Guo (Universidad Jiao Tong de Shanghái), y Hongmin Chen y Xin Liu (ByteDance Seed).
  - Publicación: arXiv 2601.21824v1, 29 de enero de 2026. Código: github.com/SJTU-Liquid/deterministic-FA3.
- **Tipo:** preprint de kernels y teoría de scheduling. Trata el **entrenamiento** (backward de atención), no la inferencia.
- **Fuente leída:** texto completo en HTML de arXiv. Los valores por configuración de las Fig. 8 y 9 no están en el texto.
- **Método:**
  - Hardware y software: NVIDIA **H800**, CUDA 12.6, Triton 3.4, extendiendo FlashAttention-3.
  - Microbenchmark: 16 384 tokens en total, secuencias de 512 a 16 384, dimensión de cabeza 64 y 128, BF16.
  - Extremo a extremo (un bloque transformer):
    - Máscara causal: LLaMA3-8B, Qwen2.5-7B y Mixtral 8×7B.
    - Máscara completa: SAM-huge, SD3.5 y LLaDA-1B.
- **Cifras exactas:**
  - El backward determinista de FA3 pierde **hasta un 37.9 %** de throughput frente al no determinista (Abstract, Fig. 1).
  - DASH acelera el backward **hasta 1.28×** sobre FA3 determinista; el texto no da la configuración.
  - Extremo a extremo (§4.4, Fig. 10a): **+2 % a +10 %** en modelos causales, **~4 %** en máscara completa, **~5 %** de media.
  - Desviación máxima del gradiente, promedio de 10 backward (Tabla 1):

    | Máscara | No determinista | Determinista |
    |---|---|---|
    | Completa | **2.4×10⁻⁴** | **0** |
    | Causal | **4.9×10⁻⁴** | **0** |

- **Mecanismo técnico:**
  - El backward de FlashAttention acumula dQ con **atómicos** entre bloques: es el caso que B1 excluye por no darse en inferencia.
  - El modo determinista serializa esa acumulación en un orden fijo y crea burbujas en el pipeline.
  - DASH modela el problema como un DAG cuyo camino crítico minimiza con dos estrategias: iteración descendente de Q-tiles y Shift Scheduling (simétrico para máscara causal).
- **Condiciones de validez:**
  - El modelo supone tantos KV-tiles como SM y aristas de coste cero.
  - La ventaja depende de la dimensión de cabeza y de la máscara: con d=128 causal gana la variante Descending por la presión de registros, y con secuencias de 16 384 y máscara completa rinde algo peor.
  - Solo se probó en H800 (Hopper).
- **Limitaciones (del autor y mías):**
  - Según los autores: el DAG es una abstracción, la "optimalidad teórica no siempre se traduce en ventaja práctica" y no captura la latencia de sincronización por L2.
  - Mías:
    - La mejora extremo a extremo es modesta (~5 %) y medida sobre un solo bloque, no sobre un entrenamiento completo.
    - La afiliación de ByteDance no supone un conflicto relevante.
- **Implicaciones para un orquestador de agentes:**
  - **PUEDE** ignorarlo si solo orquesta inferencia.
  - **DEBERÍA** considerarlo si el sistema incluye fine-tuning o RL y se exige que los checkpoints sean reproducibles. El coste del determinismo en el backward (hasta ~38 % en atención) es recuperable en parte.
- **Fuerza de la evidencia:** **Media.** Hay teoría y código abierto, pero los resultados se limitan a microbenchmarks y un bloque, en un solo tipo de GPU, y no pertenecen al ámbito de inferencia.

#### [B6] EigenAI: Deterministic Inference, Verifiable Results
- **Referencia:** David Ribeiro Alves, Vishnu Patankar, Matheus Pereira, Jamie Stephens, Nima Vaziri y Sreeram Kannan (Eigen Labs, dominio eigenlabs.org; producto construido sobre EigenLayer). Publicación: arXiv 2602.00182v1 (cs.CR), 30 de enero de 2026.
- **Tipo:** white paper técnico de un proveedor comercial, sin evaluación independiente.
- **Fuente leída:** texto completo en HTML de arXiv, incluidas las Tablas 5, 8 y 9 citadas literalmente.
- **Método:**
  - Motor basado en **llama.cpp**, con kernels GEMM y de reducción propios: mapeo fijo de bloques a hilos, reducciones warp-synchronous y sin atómicos de punto flotante. cuBLAS se usa con flags deterministas y el muestreo con un PRNG de semilla fija.
  - Hardware: NVIDIA **H100**, y A100 solo para comparar entre arquitecturas.
  - **No se nombra ningún modelo ni nivel de cuantización** para los experimentos.
  - Benchmark de 1000 prompts (resumen, razonamiento y código).
  - Verificación: optimista, por re-ejecución con comparación de bytes, ejecutada por un comité con stake y TEE. El umbral es ≥ 2/3 y un desacuerdo implica slashing.
- **Cifras exactas:**
  - Tabla 5:

    | Condición | Coincidencia bit a bit |
    |---|---|
    | Mismo host y GPU | **100.0 %** |
    | Misma arquitectura con distinto número de GPU | **100.0 %** |
    | Distintos hosts con el mismo SKU | **100.0 %** |
    | A100 frente a H100 | **0.0 %** |

  - Tabla 8 (hosts / "batches"):
    - Mismo host 1/10: **100 %**.
    - Distintos hosts 2/10: **100 %**.
    - Tamaño de lote ±20 %, 2/20: **100 %**.
    - A100 frente a H100, 2/10: **0 %**.
  - §6.7: **10 000 ejecuciones** con hashes idénticos. Entre A100 y H100, las desviaciones de logits son de **~10⁻⁷**.
  - Coste (Tabla 9, lote 8, secuencia 1024):
    - GEMM determinista: **0.97×** (+2.4 %).
    - Precisión mixta: **0.95×** (+4.1 %).
    - Inferencia LLM extremo a extremo: **0.98×** (**+1.8 %** de latencia).
  - Throughput de kernel retenido: **95–98 %** según §6.5; **97–99 %** con cuantización y ~95 % con precisión mixta según §10.3.
- **Mecanismo técnico:** elimina los atómicos y fija el mapeo y el orden de reducción en kernels propios. También fija el entorno: contenedor por digest, una sola arquitectura de GPU por petición, driver y toolkit fijos (por ejemplo, CUDA 12.4 con driver R550) y ECC activado. Con eso hace posible verificar por re-ejecución.
- **Condiciones de validez:**
  - Misma familia de GPU, driver, toolkit y digest de contenedor; semilla y política de decodificación registradas en el recibo.
  - ECC activo: los autores **encontraron no determinismo por memoria defectuosa** (§7.2).
  - Para la parte de verificación: al menos 2/3 del stake honesto, disponibilidad de EigenDA e integridad de la atestación TEE.
- **Limitaciones (del autor y mías):**
  - Según los autores:
    - Solo funciona dentro de una familia de GPU.
    - Partes de cuBLAS y cuDNN son cerradas.
    - Los agentes que llaman a herramientas externas necesitan grabar transcripciones, lo que queda como trabajo futuro.
    - Hay riesgos de cartelización y de deriva de los parámetros económicos.
  - Mías:
    - **Conflicto de interés fuerte:** el paper es comercial y cripto (EigenLayer y ETH en restaking, agentes de trading y mercados de predicción) y lo firma el propio proveedor.
    - No dice qué modelo ni qué cuantización evaluó.
    - El "100 % con distinto número de GPU" no se explica (¿TP?) y contrasta con B3, que muestra que el TP cambia los bits salvo con árbol fijo. Puede tratarse de réplicas independientes, no de TP.
    - La "variación de lote ±20 % al 100 %" contrasta con B1 y B4, pero se explica si sus kernels son invariantes al lote, lo que no se demuestra en detalle.
    - Hay incoherencias internas: 95–98 % frente a 97–99 %; 10 000 ejecuciones frente a 10–20 "batches" sin definir; "basta una réplica honesta" frente a un umbral de 2/3.
    - El sobrecoste de +1.8 % está medido en un lote pequeño (8) sobre llama.cpp, un motor de poca concurrencia, y **no es comparable** con los costes medidos en vLLM (B1–B3).
- **Implicaciones para un orquestador de agentes:**
  - **DEBE** fijar e incluir en cada recibo o traza: SKU de GPU, driver, CUDA, digest del contenedor, semilla y parámetros de decodificación. Es el conjunto mínimo de su lista de comprobación, coherente con las demás fuentes.
  - **DEBERÍA** activar ECC y no mezclar arquitecturas de GPU en un pool que prometa reproducibilidad.
  - **PUEDE** usar la verificación por re-ejecución como patrón de auditoría interna (sin cripto): repetir una muestra de llamadas y comparar hashes.
- **Fuerza de la evidencia:** **Baja-Media.** La idea técnica es plausible y coherente con B1, pero falta información (modelo), hay incoherencias internas, el conflicto de interés es fuerte y no hay validación independiente.

#### Cruces

**1. Tres familias de enfoques** (más una cuarta, de entrenamiento)

| Enfoque | Fuentes | Qué resuelve | Coste reportado |
|---|---|---|---|
| Kernels invariantes al lote (BI) | B1; BIO en B3 | Dependencia del resultado respecto al tamaño del lote o la carga | ~1.6–2.1× en tiempo (B1: 42–55 s frente a 26 s); B3: +10–33 %; según B2, hasta −74 % de throughput y matmul 36× por operador |
| Árbol de reducción fijo (invariancia a TP) | B3 (TBIK) | Dependencia del grado de TP; paridad entre inferencia y entrenamiento | +22–63 % en total sobre BF16 |
| Scheduling y padding de forma fija | B2 (CoRun) | Invariancia de lote sin kernels nuevos, explotando la invariancia a la posición | Recupera entre un 15 % y un 324 % frente a BI; decode al 83 % de STD; pierde con poca concurrencia |
| Eliminar atómicos con orden fijo | B4 (LoRA), B6 (EigenAI), B5 (backward) | No determinismo entre ejecuciones con entrada idéntica | Bajo: B4 +1.69 %, B6 +1.8 %; B5 recupera hasta 1.28× del determinismo de FA3 |

**2. No hay una causa única.** Las fuentes atacan capas distintas que se acumulan:
- atómicos, solo en ciertos kernels (B4 en LoRA, B5 en el backward);
- tamaño de lote (B1, B2);
- grado de TP (B3);
- hardware y versión de software (todas reconocen que no lo resuelven);
- incluso fallos de memoria (B6, ECC).

Por eso la afirmación de B1 de que "los atómicos no intervienen en la inferencia" es cierta para el forward estándar, pero B4 muestra una excepción real en vLLM con LoRA: un 97.61 % de salidas de kernel variables y un 17 % de respuestas que cambian.

**3. Contradicciones o tensiones:**
- **Coste:** B6 afirma un sobrecoste de ~2 %, mientras que B1, B2 y B3 miden entre +22 % y más de 100 %. La diferencia probablemente se explica por el motor (llama.cpp con lote 8 frente a vLLM con alta concurrencia) y por qué invariancia se exige. No son cifras comparables.
- **Grado de TP:** B6 da un 100 % de coincidencia "con distinto número de GPU", mientras que B3 muestra que el TP rompe la igualdad bit a bit incluso con BIO. B6 no aclara si se refiere a TP.
- **Determinismo con lote fijo:** B4 muestra que un lote fijo no basta si hay atómicos (37.93 % de cambios). B2 asume que la forma fija basta, algo válido solo si ningún kernel usa atómicos en la ruta.
- **Rigor de la verificación:** B1 usa 1000 tokens × 1000 ejecuciones y B3 secuencias de hasta 8192 tokens, frente a solo 8 tokens en B2. Las garantías tienen solidez empírica muy distinta.

**4. Lo que no resuelve ninguno:**
- **APIs comerciales cerradas** (OpenAI, Anthropic, Google): ninguna fuente ofrece un mecanismo para el cliente. El determinismo exige controlar el motor, los kernels, el scheduling y el hardware.
- **Reproducibilidad entre arquitecturas de GPU** (A100 frente a H100: 0 % en B6) y entre versiones de driver, CUDA o PyTorch (B1, B2 y B6 lo excluyen de forma explícita).
- **Cuantización:** B3 la deja como trabajo futuro y B4 la excluye. B6 menciona Q4 y Q5 sin evidencia.
- **Prefix caching, decodificación especulativa, chunked prefill y CUDA Graphs:** suelen desactivarse para lograr la garantía (B3, B4).
- **Agentes con herramientas externas:** el no determinismo del entorno queda fuera; B6 lo reconoce como trabajo futuro (grabar transcripciones).
- **Prefill-decode desagregado y MoE con enrutado entre nodos:** no se evalúan de forma explícita salvo los modelos MoE de B2, que no detallan el hardware.

**5. Síntesis para el orquestador:**
- La reproducibilidad bit a bit es alcanzable **solo en autoalojamiento**, con una "huella" fija: GPU SKU + driver/CUDA + versión del motor + grado de TP + kernels BI/TBIK + ausencia de atómicos + semilla + forma de lote o padding.
- El coste va de ~2 % (en el mejor caso, según el proveedor) a ~2× (BI genérico en vLLM).
- Con APIs de terceros, el orquestador debe diseñarse para **tolerar** la variabilidad: cachear y grabar las respuestas para hacer replay, en lugar de re-ejecutar.

---

### Tema C — Determinismo arquitectónico alrededor del LLM

#### [C1] Confining Nondeterminism: AI-Driven Research Systems as DBMSs for Reliable, Non-Wasteful, Transparent, and Collaborative Research [Vision]
- **Referencia:** Kyoungmin Kim y Anastasia Ailamaki (EPFL), 2026, preprint arXiv (cs.DB), arXiv:2607.10508v1 (11 jul 2026).
- **Tipo:** Paper de visión/posición. No trae experimentos: el prototipo y los resultados se remiten a una "full version, in preparation".
- **Fuente leída:** Texto completo HTML de arXiv (secciones 1–4, Tablas 1–3, Figuras 1–6 y declaraciones S1–S16).
- **Problema que ataca:** Los agentes de investigación (los ADRS) fallan de dos formas: (a) **no son fiables**: la misma pregunta da respuestas distintas, anuncian cifras que ninguna ejecución produjo ("94% accuracy" sin evaluación), no hay rollback ni forma de saber qué quedó obsoleto; (b) **desperdician**: repiten preprocesado y código ya hecho. Citan a Liu et al. 2026: "fewer than 10–20% of agent-generated sub-plans" son únicos. Raíz común según los autores: cada paso del bucle es una llamada estocástica con estado interno no verificable, y "nothing binds a reported number to an execution".
- **Arquitectura:** Dos estratos.
  - **L1 (determinista y versionado):** motor dataflow, un DAG de operadores sobre artefactos inmutables direccionados por contenido. Es un "query plan" cuyos intermedios son vistas materializadas. Partes:
    - Artifact {key, ver, value, deps}, donde ver = (seq, time, contentHash). Código y entornos también son artefactos.
    - Operator {reads, writes, rt}, con rt dentro de un conjunto fijo de runtimes deterministas {Exec, Eval, Diff, …}.
    - Registry R (append-only), ExecLog E (qué leyó, escribió y costó cada ejecución) y Cache K indexada por sig(node) = hash(rt, versiones fijadas de las entradas).
    - run(Operator, R) es una función. La obsolescencia se marca a nivel de campo (S9), con mantenimiento incremental de vistas.
  - **L2 (compilador estocástico = LLM + usuario):** recibe una Request en lenguaje natural y una View, y devuelve un **DagEdit** (añadir, recablear o borrar nodo, put artifact, set goal, freeze subtree). `edit` (S12) es "THE ONLY STOCHASTIC STEP".
  - **Frontera:** solo la cruzan tres flujos:
    - `view` (S11) sube contexto. Lo arma de forma determinista desde el cierre de dependencias: la ruta al objetivo completa y los ancestros fuera de ruta como digests versionados y re-expandibles.
    - `apply` baja solo edits.
    - `observe` (S16) sube únicamente resultados ejecutados.
  - **Invariante:** "L1 never calls an LLM". La salida del LLM entra solo como artefacto versionado (p. ej. escribe aug.py y un nodo determinista lo ejecuta).
  - **EditCache (S14):** hash(canon(Req), digest(View)) → DagEdit. Una petición repetida sobre la misma vista **reproduce el edit grabado sin llamar al LLM**.
  - **Objetivo como artefacto:** es un enunciado versionado con predicado de éxito determinista (p. ej. "compare ≥ 0.01"), así que "¿hemos terminado?" se responde con una computación.
  - **Formato intermedio:** DAG de operadores y artefactos especificado como un mini sistema de tipos de 16 declaraciones (S1–S16).
- **Reglas/principios de diseño (literal, §3.4):**
  - D1 (determinism): "Every L1 runtime is a function of its pinned inputs; re-materializing the graph reproduces byte-identical artifacts."
  - D2 (append-only): "The record (registry and log) never overwrites; every (key, version) pair is permanent."
  - D3 (confinement): "edit is the only stochastic relation in the system."
  - D4 (idempotence): "Answers served from either cache (K, S7; EditCache, S14) are functions of their signature: the same request over the same view yields the same edit, hence the same graph, hence (by D1) the same result."
  - D5 (evidence gate): "The record accepts appends from run (S8) alone; the compiler has no write path into it." Una afirmación del LLM como "accuracy is 94%" solo puede quedar como nota en L2 o como un edit que añade un nodo Eval: "a claim becomes part of the record only by running."
  - Lema general: "The LLM is the query compiler, never the executor." También: "the LLM may still be wrong, but only about what to try next, never about what was computed."
  - Además definen 18 requisitos en 4 propiedades (Tabla 2): R1–R6 (versioning, idempotence, rollback, provenance, evidence, isolation), N1–N4 (incrementality, reuse, scheduling, approximation), T1–T4 (legibility, introspection, progress, steerability) y C1–C4 (onboarding, sync, concurrency, reviewability).
- **Método de evaluación y cifras exactas:**
  - No hay evaluación empírica propia.
  - Tabla 3 es una comparación cualitativa (✓/∘/×) frente a DBMS clásico, ADRS actuales, build systems, agent-first systems, AI-analytics runtime y AC/DC workflows. "Ours" lleva ✓ en todo, pero aclaran que "✓ means 'by design'".
  - Única cifra empírica (citada, no propia): menos del 10–20% de subplanes únicos (Liu et al. 2026).
- **Qué se registra para auditoría/replay:**
  - Registry append-only de todas las versiones de artefactos, incluidos código, entornos y objetivo.
  - ExecLog con status, coste y lecturas/escrituras de cada ejecución.
  - Caches K y EditCache: el replay de una petición idéntica devuelve el mismo edit.
  - Notas de L2, marcadas como comentario y nunca como resultado.
  - La revisión por pares se plantea como consultas de solo lectura sobre la instancia enviada.
- **Limitaciones:**
  - *Del autor:* faltan el prototipo, el recorrido de las garantías y los problemas abiertos (impacto semántico de cambios, compilación de objetivos, OP6 para objetivos exploratorios sin predicado claro).
  - *Mías:* cero validación empírica. Las garantías son condicionales a que todos los runtimes de L1 sean realmente deterministas (D1), lo que en GPU no es trivial (ver C4). El EditCache con canon() del texto puede reutilizar un edit para peticiones parecidas pero semánticamente distintas, y no lo analizan. El LLM puede seguir proponiendo planes malos: la confinación garantiza procedencia, no calidad de la investigación.
- **Implicaciones para un orquestador de agentes:**
  - **DEBE:** separar "proponer" (LLM) de "ejecutar/registrar" (motor determinista). Ningún dato afirmado por el LLM entra al estado durable sin una ejecución que lo produzca (compuerta de evidencia D5). El registro debe ser append-only y versionado por hash de contenido.
  - **DEBERÍA:** cachear por (petición normalizada, digest del contexto) para que la misma petición sobre el mismo estado reproduzca el mismo plan sin volver a llamar al LLM. Armar el contexto de forma determinista desde el grafo de dependencias, no desde la transcripción. Expresar el objetivo como predicado ejecutable.
  - **PUEDE:** aplicar obsolescencia a nivel de campo, memoización por firma, planificación por coste, nodos proxy baratos antes de ejecuciones caras, y revisión como consultas de solo lectura.
- **Fuerza de la evidencia:** **Baja** como evidencia empírica (visión sin datos). **Alta** como marco conceptual: es el enunciado más limpio y explícito de reglas de frontera LLM/determinista del conjunto.

#### [C2] Accurate Legal Reasoning at Scale: Neuro-Symbolic Offloading and Structural Auditability for Robust Legal Adjudication
- **Referencia:** Stanisław Sójka y Witold Kowalczyk (Delos AI Inc.), 2026, preprint arXiv (cs.CL), arXiv:2605.02472v1 (4 may 2026), CC BY 4.0.
- **Tipo:** Paper empírico de la industria, con despliegue en producción declarado. Los autores tienen conflicto de interés: es su propio producto.
- **Fuente leída:** Texto completo HTML de arXiv, incluidos los Apéndices A–F.
- **Problema que ataca:** Las "Computational Legal Clauses" (precios, umbrales de elegibilidad, fechas) requieren lógica exacta. Los LRM en tiempo de ejecución (a) fallan en silencio y no son deterministas ante entradas idénticas y (b) cuestan O(N), porque releen el contrato en cada transacción.
- **Arquitectura ("Amortized Intelligence"):**
  - **Compilar una vez:** el LLM traduce el contrato a **DACL** (Deterministic Autonomous Contract Language), una representación intermedia en grafo DAG tipado. El pipeline de compilación tiene 5 etapas (Apéndice D):
    1. Segmentación agéntica.
    2. Clasificación de computabilidad.
    3. Generación con Claude 4.5 Sonnet y few-shot dinámico.
    4. Pruebas automáticas con vectores sintéticos de casos borde.
    5. Supervisión humana obligatoria: ingenieros legales validan contra el texto fuente.
  - **Ejecutar determinista:** el motor Φ_DACL es "non-probabilistic (P(v|K,F_i)=1)" y devuelve (valor v, traza τ).
  - **Agente en runtime:** gpt-5-mini con **una sola herramienta**, evaluate_clauses_tool(K, F_i). El LLM solo hace (1) mapeo semántico de consulta a IDs de cláusula K, (2) delegación al motor y (3) síntesis en lenguaje natural apoyada en τ. "all business-critical logic remains within the verified, deterministic boundary."
  - **Primitivas:**
    - Procedure: pasos secuenciales con terminación temprana.
    - Logical Clause: CNF con AND/OR, se evalúa en orden de declaración y devuelve el primer match.
    - Range Clause: tramos sin solape validados al cargar, con límites inclusivos min ≤ x ≤ max y aviso si hay huecos sin valor por defecto.
    - Pricing Formula: sandbox con whitelist {ceil, floor, round, sqrt, exp, log}; `eval` bloqueado.
  - **Tipos de variables:** External, Const y Derived, con coerción y validación estricta.
  - **Versionado temporal:** validity_start/end_date por cláusula, sin huecos ni solapes, y solo la última versión puede ir sin fecha de fin. Las enmiendas recompilan solo la cláusula afectada.
- **Reglas/principios de diseño:**
  - LLM como "one-time semantic compiler rather than a runtime interpreter".
  - Validación al cargar (no solape, adyacencia temporal, tipos).
  - Sandbox con whitelist.
  - Errores accionables legibles por máquina: "Variable X required for clause Y…", "must be a number, got string 'abc'", "invalid value 'foo'. Valid values: A, B, C". Sirven para que el agente se autocorrija.
  - Revisión humana obligatoria antes de producción.
- **Método de evaluación y cifras exactas:**
  - 4 contratos reales (Health-PPO, Energy-Sup, Logistics-MSA, Muni-IFB) y 400 eventos sintéticos (100 por contrato), sembrados con escenarios de producción y cubriendo todas las ramas.
  - Ground truth: motor "Gold Standard" en código determinista, desarrollado de forma independiente con interpretación de abogados.
  - Concordancia evaluada con LLM-as-judge.
  - **Tabla 2 (accuracy, n=400):**

    | Contrato | GPT-5.2 (None) | GPT-5.2 (Med) | Claude Sonnet | Gemini 3 Pro | DACL Agent |
    |---|---|---|---|---|---|
    | Health-PPO | 74% | 91% | 73% | 69% | 100% |
    | Energy-Sup | 100% | 99% | 100% | 91% | 100% |
    | Logistics-MSA | 22% | 46% | 45% | 30% | 98% |
    | Muni-IFB | 36% | 95% | 93% | 96% | 100% |
    | **Overall** | 58.0% | 82.8% | 77.8% | 71.5% | **99.5%** |

  - Complejidad (Tabla 3, Apéndice C): Energy-Sup tiene 1 estado, Muni-IFB 3, Health-PPO 5 y Logistics-MSA 76.
  - **Taxonomía de errores** (juez GPT-5.1): Variable Dependency = **71%** de todos los errores de los LRM; Arithmetic Hallucination "<1 error per model". La dificultad está en seguir el estado, no en la aritmética.
  - **Los 2 errores de DACL** (Logistics) vinieron del orquestador gpt-5-mini, no del motor: un error de enrutamiento semántico y una llamada con diccionario de hechos incompleto.
  - **Tokens:** 1.35M frente a 13.44M (GPT-5.2 Medium), un factor de **9.9×**.
  - **Latencia (Logistics):** 26.8 s/evento frente a ~164 s de GPT-5.2 Medium, Claude y Gemini. GPT-5.2 sin razonamiento tarda ~5–8 s pero solo acierta el 58%.
  - **Producción:** más de 12 meses, más de 150 contratos y unos 1,000 eventos de facturación al mes (dato del autor, sin métricas publicadas).
  - **Discrepancias internas:**
    - El abstract dice "reduces compute costs by over 90%", las contribuciones dicen ">95% cost reduction" y la cifra medida de tokens (9.9×) equivale a ~90%.
    - El texto habla de "28-branch decision tree" en Logistics, mientras la Tabla 3 da 76 estados (puede ser ramas frente a estados).
    - "Claude 4.5 Sonnet" y "Claude Sonnet 4.5" se usan indistintamente.
- **Qué se registra para auditoría/replay:** cada evaluación produce una traza estructurada (B.3.3) con estados de variables y su validación de tipo, puntos de decisión (condición o tramo que hizo match), desglose de fórmulas con valores intermedios y ruta de ejecución (secuencia de IDs de cláusula). Las cláusulas están versionadas por vigencia temporal.
- **Limitaciones:**
  - *Del autor:*
    - Expresividad limitada a sus primitivas: no hay razonamiento derrotable ni estándares abiertos como "reasonable care".
    - El ground truth hecho a mano limita la escala.
    - El tráfico es sintético y subrepresenta la cola.
    - Solo contratos en inglés.
    - **Un error de compilación se vuelve determinista y se repite en cada transacción** hasta que se corrige.
    - La baseline con el contrato completo es débil; una baseline RAG sería más fuerte.
    - La tasa de error del compilador no está instrumentada (el Apéndice F es cualitativo).
  - *Mías:*
    - Conflicto de interés y datos propietarios no replicables.
    - El juez de concordancia es un LLM aunque el ground truth sea determinista: lo natural sería comparar numéricamente.
    - n=100 por contrato.
    - No miden la accuracy del compilador, que es justo donde se concentra el riesgo.
- **Implicaciones para un orquestador de agentes:**
  - **DEBE:** sacar del LLM toda lógica de negocio crítica (umbrales, aritmética, ramas) y dejarla en un motor determinista con traza. El LLM solo enruta y redacta.
  - **DEBE:** validar el artefacto compilado (tipos, no solape, cobertura) antes de ejecutarlo, y exigir revisión humana del artefacto para casos de alto valor.
  - **DEBERÍA:** devolver errores de herramienta accionables y legibles por máquina, y endurecer los esquemas de entrada de herramientas, porque los errores residuales están en el tool-calling.
  - **DEBERÍA:** versionar las reglas con vigencia temporal y recompilar de forma incremental.
  - **PUEDE:** usar un modelo pequeño como orquestador cuando la lógica está externalizada (menor coste y latencia).
- **Fuerza de la evidencia:** **Media.** Hay comparaciones cuantitativas claras con modelos frontera y una ganancia grande en el caso difícil. En contra pesan la muestra pequeña, los datos propietarios, el conflicto de interés, el LLM-juez y que la calidad del compilador no está medida.

#### [C3] CPUNeSy: Controlling Model Writes for Reliable Neuro-Symbolic Reasoning
- **Referencia:** Zeyan Li, Siyuan Qiu, Shuai Zhao y Jianfeng Xu (Shanghai Jiao Tong University), 2026, preprint arXiv (cs.SC), arXiv:2609.37490v1 (28 sep 2026).
- **Tipo:** Paper empírico y formal: arquitectura, teoremas (soundness y voting bound) y ablaciones en 5 suites.
- **Fuente leída:** Texto completo HTML de arXiv. Leí el cuerpo (§1–5) completo; de los apéndices solo consulté puntos concretos (D, F, G y Tabla 7) para cifras.
- **Problema que ataca:** Cuando un LLM le escribe premisas a un solver, la ejecución es correcta, pero una derivación válida sobre una premisa no sustentada da una respuesta errónea igual de convincente (Fig. 1: "two routes to the same wrong answer"). Las pipelines LLM+solver previas (Logic-LM, LINC, SatLM…) confían en la ejecución sin preguntar si las premisas están respaldadas por la fuente.
- **Arquitectura:**
  - **Componentes:** LLM 𝒩 (grounding: texto a hechos y reglas Horn, y verbalización); interfaz de chequeo ℬ (extrae y verifica pasos); núcleo simbólico con un **kernel** irredundante de unidades fuente y una cache de conclusiones verificadas.
  - **Deploy (offline):** las unidades candidatas se chequean por tipo y respaldo en la fuente. Un escaneo de borrado en orden fijo elimina las derivables y preserva Cn(A) = Cn(S_O) (Teorema 5).
  - **Serve (online):** grounding de la consulta contra el kernel, varias pasadas que deben coincidir, verificación arista por arista de la derivación y release solo si está certificada. Si las pasadas discrepan, **se abstiene**.
  - **Certificate gate (Algoritmo 1)** con dos modos:
    - **Source:** rechaza unidades mal tipadas o no respaldadas (V_src). Si la admite, registra π_src = ⟨u, evidencia ξ, log de V_src⟩ y recalcula el kernel.
    - **Derived:** exige una derivación completa y acíclica sobre el kernel, verifica cada arista en orden topológico y aplica un presupuesto de profundidad δ. Registra π_der = ⟨derivación, profundidad, key, deps, log de V⟩.
    - Salidas posibles: SOURCE-ADMIT / REDUNDANT / CERTIFY / REJECT.
  - **Barrera de vocabulario (Prop. 1):** el vocabulario fuente Ω es disjunto de los predicados cabeza de regla. Así el modelo **no puede insertar la conclusión ni un intermedio como hecho fuente**; el ejecutor es la única vía para que un predicado derivado entre al estado. Vale "for arbitrary model proposals".
  - **Fallback opcional:** los casos abstenidos se mandan a una respuesta no certificada del mismo modelo, marcada como tal.
  - **Formato intermedio:** "predicate units" (hechos ground o reglas Horn) en un fragmento Horn decidible.
- **Reglas/principios de diseño:**
  - La admisión es un paso de primera clase.
  - Escrituras del modelo controladas por compuerta.
  - Cada premisa persistente guarda un registro recomprobable de respaldo en la fuente.
  - Cada conclusión servida o cacheada guarda un testigo completo sobre el kernel actual.
  - Borrar una unidad fuente expulsa de la cache todo lo que dependía de ella (Teorema 1, iii).
  - La cache solo se reutiliza contra la versión actual del kernel.
  - El voto por mayoría estricta, absteniéndose en empate, equivale a la regla de acuerdo desplegada.
- **Método de evaluación y cifras exactas:**
  - **Suites:** L1-HARD (240 consultas legales de 2–4 saltos con negativos "mid-link-break"), ContractNLI, M-HARD (200 tareas AFP-DAG, profundidad 2–6), LeanDojo LD-MH y MedCalc-Bench Verified (1,100 ítems, 55 calculadoras). Grounders: K3 en las pruebas controladas; Seed y DeepSeek en las públicas.
  - **Tabla 2 (accuracy full-pool, abstención cuenta como error):**

    | Método | ContractNLI Seed | ContractNLI DeepSeek | MedCalc Seed | MedCalc DeepSeek | LD-MH Seed | LD-MH DeepSeek |
    |---|---|---|---|---|---|---|
    | CoT | 79.6 | 79.9 | 66.1 | 71.5 | 50.0 | 51.5 |
    | RAG | 73.2 | 74.7 | 76.2 | 85.5 | 51.0 | 50.0 |
    | CPUNeSy nativo | 81.4 | 70.9 | 72.5 | 63.5 | 92.5 | 79.0 |
    | (answered accuracy) | 87.6 | 88.7 | 92.9 | 95.2 | 93.9 | 88.3 |
    | (coverage) | 93.0 | 79.9 | 78.0 | 66.6 | 98.5 | 89.5 |
    | CPUNeSy + fallback | 84.9 | 83.3 | 90.1 | 90.4 | 92.5 | 83.5 |
    | Logic-LM | 0.0 | 0.0 | 75.5 | 77.5 | 50.5 | 46.5 |

  - **Ablación L1-HARD (Tabla 3, Full/Break):** Pure 84.6/69.2; RAG 87.9/75.8; Logic-LM 83.3/68.3; **Solver de un voto, sin certificar: 98.8/99.2**; CPUNeSy de dos votos: 97.1/98.3.
    - La diferencia entre solver y CPUNeSy no es significativa (p = 0.34).
    - Conclusión de los autores: **"execution accounts for most of the accuracy recovery"**; la certificación es "selective-serving control, not accuracy mechanism".
  - **Recheck de fuente con trazas fijas (ContractNLI):**
    - DeepSeek: retiene 63/252 = **25%** de los errores que sobreviven al acuerdo de 2 votos, a costa de 51 respuestas correctas.
    - Seed: retiene 8/128 = 6.25%, a costa de 14 correctas.
  - L1-HARD restringido: **0 respuestas erróneas en 233 servidas**.
  - **Régimen del grounder (Tabla 4, L1-HARD, Δ full frente a la mejor baseline neural):** K3 +9.2, K2.6 +5.9, GLM 0.0, DeepSeek −7.9, Qwen2.5-72B −7.9. Con grounders de sesgo compartido, el voto repite el error (Lema 1).
  - **MedCalc con fallback:** Seed pasa de 72.5 a 90.1 y DeepSeek de 63.5 a 90.4. El abstract dice "+13.9 y +4.9 puntos": eso es contra la mejor baseline (RAG 76.2 y 85.5), no contra el nativo. Es una ambigüedad, no un error, y "these gains are not from the certified channel".
  - **"Full-pool gains up to 35.0 points"** (abstract) = M-HARD frente a la mejor baseline de alto presupuesto (CoT 60.5%, RAG 59.5%; Apéndice F).
  - **LeanDojo:** kernel pool y BM25 empatan con 76% de cobertura completa del gold premise y 89.3% recall@15, aproximadamente un orden de magnitud por encima de ReProver en cobertura.
  - **Coste (M-HARD):** restringir el vocabulario a leaf-Ω retiene el 48.9% de las unidades con la misma answered accuracy de 97.45% y recorta tokens un 43%.
  - **Redundancia del corpus:** 37.1% en AFP y 0.60% en derecho, ambas por debajo del objetivo τ = 0.5.
  - **Regla de decisión de coste:** el modo de dos llamadas conviene si 2c_W > 6c_A + 145,422c_T (240 ítems). En la conclusión: "roughly twice the tokens".
- **Qué se registra para auditoría/replay:** π_src por cada premisa (evidencia, versión y log del checker) y π_der por cada conclusión (DAG de derivación completo, profundidad, dependencias transitivas a la fuente y log del verificador). Las respuestas certificadas son "replayable against the current state". **Ojo:** "Complete per-query certificate archival was not instrumented in every adapter". Además, la barrera de vocabulario histórica estaba solo en el prompt; la barrera explícita se evaluó aparte, con replay offline.
- **Limitaciones:**
  - *Del autor:* los certificados garantizan validez derivacional relativa a las premisas admitidas; la fidelidad semántica a la fuente depende del checker, que en lenguaje natural es otro LLM y puede compartir el sesgo del grounder. La solidez del checker de fuente no está establecida para los checkers de lenguaje natural. Con k = 2 la cota de voto puede ser floja. No hay validación prospectiva ni preregistro con timestamp verificado.
  - *Mías:* varias tablas mezclan alcances de implementación distintos (los autores lo admiten). Algunas baselines dan 0.0, lo que sugiere fallos de parsing más que de razonamiento, y el propio paper avisa de que las cifras históricas (Tabla 13) no son comparables. No miden almacenamiento físico.
- **Implicaciones para un orquestador de agentes:**
  - **DEBE:** tratar cada escritura del LLM al estado compartido (hechos, premisas, memoria) como una propuesta que pasa por una compuerta con chequeo de tipo y de respaldo en la fuente, y guardar la evidencia de cada admisión.
  - **DEBE:** impedir por construcción que el LLM escriba directamente conclusiones o resultados. Ejemplo: un vocabulario de escritura disjunto del vocabulario derivado.
  - **DEBE:** invalidar en cascada los derivados cuando se retira una premisa.
  - **DEBERÍA:** abstenerse cuando varias pasadas independientes discrepan, y etiquetar como "no certificado" cualquier fallback.
  - **DEBERÍA:** no vender la certificación como mejora de accuracy: el grueso de la ganancia viene de la ejecución determinista, y la compuerta compra menos errores silenciosos a cambio de cobertura y de ~2× tokens.
  - **PUEDE:** variar de grounder (diversidad de modelos), porque con errores de sesgo compartido el voto no ayuda.
- **Fuerza de la evidencia:** **Media-Alta.** Hay ablaciones que separan componentes, trazas fijas, tests pareados (McNemar), cinco suites y un reconocimiento honesto de límites. Bajan la nota que sea un preprint, que la implementación sea heterogénea entre adaptadores y que no haya validación prospectiva.

#### [C4] Making every stage of medical device document assessment with large language models deterministic
- **Referencia:** Ryosuke Suzuki (GFLOPS Co., Ltd., Tokio), 2026, preprint arXiv (cs.CL), arXiv:2610.21300v1 (15 oct 2026), CC BY 4.0.
- **Tipo:** Estudio empírico de reproducibilidad (no de accuracy). Hay conflicto de interés: evalúa AskDona Assessment, producto de la empresa del autor, con patente provisional.
- **Fuente leída:** Texto completo HTML de arXiv (Results, Discussion, Methods y Tablas 1–3). Las tablas suplementarias no las leí.
- **Problema que ataca:** En un sistema de calidad regulado (ISO 13485, 21 CFR 11, MDR), el juicio del experto se apoya en lo que se le mostró. Si la evaluación preliminar que prepara un LLM varía entre ejecuciones, un cambio no se puede distinguir de la variación normal. Pregunta del estudio: ¿se puede reproducir **byte a byte** toda la pipeline (OCR → chunking → embedding → índice → retrieval → inferencia)?
- **Arquitectura:**
  - **El LLM (Gemma 4 31B FP8 en vLLM 0.29.0 con batch invariance)** solo redacta la evaluación preliminar: label (Satisfied / Not satisfied / Cannot determine), comentario y citas literales. El experto decide y su decisión es la que entra al registro de calidad.
  - **Seis propiedades deterministas (Methods):**
    1. **Content addressing:** SHA-256 del contenido y del manifiesto del componente productor para cada documento, extracción, chunk set, embedding set, resultado de retrieval, prompt y salida bruta.
    2. **Deterministic extraction:** OCR self-hosted con batch invariance y greedy decoding.
    3. **Deterministic embedding:** un texto a la vez, kernels deterministas, vectores almacenados por hash.
    4. **Exact, scoped retrieval:** BM25 más coseno exactos, sin ANN; top 6 chunks del dispositivo.
    5. **Serving-invariant judgment:** batch-invariant, greedy y salida con gramática restringida.
    6. **Deterministic records:** las citas se verifican contra la fuente **por regla**. Las no verificables se eliminan y, si no queda ninguna, el label se degrada por regla a "Cannot determine". Cada ejecución se escribe en un **ledger encadenado por hash**.
  - **Configuración Θ:** "everything other than the inputs that can change an output", incluidos modelo de GPU, driver/CUDA, versión del motor, **prefill chunk budget** y límite de concurrencia. Se registra en un manifiesto.
- **Reglas/principios de diseño:** las seis propiedades anteriores, más:
  - Cada etapa con GPU necesita su propia invariancia.
  - El modelo de GPU y los ajustes de scheduling del motor forman parte de la configuración registrada.
  - Al cambiar de hardware hay que archivar contenedores, pesos y drivers y restablecer las salidas de referencia.
- **Método de evaluación y cifras exactas:**
  - **Exp. 1 (comerciales):** 14 despliegues (7 modelos × 2 rutas), 70 prompts sobre documentos FDA de glucómetros, 5 ejecuciones por día durante 2 días, pidiendo temperatura 0, seed 0 y JSON-schema donde se aceptaban. Coste: $1,291.
    - **Ningún** despliegue devolvió salida idéntica en todos los prompts; **12 de 14** cambiaron al menos un label.
    - En el mismo día, 10 de 14 cambiaron el label, en 0 a 18 de 70 prompts (máximo: gpt-6-luna vía Azure).
    - P(label difiere) va de 0.000 a 0.137 [0.086, 0.197] (gpt-6-luna Azure). Para claude-opus-5-5 es 0.081 (API) y 0.080 (Bedrock).
    - claude-haiku-4-5, a temperatura 0 y sin razonamiento, cambió el label en 4/70 vía Claude API y en 0/70 vía Bedrock (McNemar: label p = 0.125, pasajes p = 0.006, salida p < 10⁻⁶): **la ruta importa**.
    - **Reducir el razonamiento empeoró:** subió el número de prompts con cambio de label en 7 de 8 despliegues (gpt-6-luna: de 14 a 42/70 en la API de OpenAI y de 18 a 43 en Azure). Además, 53/1,400 llamadas no dieron respuesta parseable.
    - Prompts cortos con retrieval (49 prompts): 9 despliegues cambiaron la salida completa en 48–49/49; solo 3 fueron idénticos byte a byte dentro de un día.
    - **Las citas varían más que el label:** en 12 de 14 despliegues los pasajes citados cambian más, hasta 3×. claude-opus-5-5 API: label 11/70, pasajes 23/70.
    - gemini-3.8-flash: label estable dentro de cada día, pero cambia entre días (P de diferencia: 0.01–0.09 en el día frente a 0.18–0.52 entre días).
  - **Control positivo:** Gemma 4 31B batch-invariant dio **700/700 salidas idénticas** en 2 días, con prompts de ~130k tokens.
    - Con 8 emisores concurrentes y batch invariance activada: 350/350 idénticas.
    - Desactivada: la salida varió en 58/70 prompts y el label en 5.
    - Coste de la batch invariance: +18% de tiempo.
    - Qwen3.8-27B no se pudo servir en modo batch-invariant.
  - **Exp. 2 (pipeline):** 337 PDFs de la FDA (3,150 páginas, 100 por OCR), 83 dispositivos y 776 pares dispositivo–ítem.
    - Bajo T1–T6 (repetir, otro día, interrumpir/reanudar, reiniciar el servidor, reordenar, concurrencia 1/4/16 y 1/8/16, añadir y borrar un documento, otra máquina con la misma GPU), **todos los hashes por etapa coincidieron** en los 337 documentos y las 776 evaluaciones, y el snapshot se restauró byte a byte.
    - Segundo corpus (bombas de infusión: 85 PDFs, 516 pares): 4 ejecuciones idénticas.
    - "Determinism is not insensitivity": 19 de 20 preguntas recibieron labels distintos según el dispositivo y 746 de 776 comentarios son distintos.
  - **Cambios de Θ:**
    - **H100 en vez de RTX PRO 6000:** labels iguales en 742/776 (95.6%). Incluso con prompts idénticos (650 ítems) cambiaron 30 labels. OCR distinto en 10 de 43 documentos OCR y embeddings todos distintos. Una segunda H100, 11 días después, reprodujo exactamente la primera.
    - **Prefill budget 4,096 con 8 ítems concurrentes:** la salida bruta difirió en 122 y 114 ítems. Con 1 ítem, idéntica. Con 16,384 tokens, o con prefix caching apagado, idéntica.
  - **Ablaciones:**
    - OCR sin batch invariance: texto distinto en 13 de 42 documentos OCR.
    - Embeddings por el pooling de vLLM sin invariancia: difieren en 332–336/337.
    - hnswlib (ef = 10) solo es reproducible single-thread en orden fijo; con ef ≥ 100 coincide.
    - Elasticsearch: el índice vectorial cambió 3 de 33 consultas en un rebuild idéntico; BM25 cambia tras añadir y borrar un documento (soft deletes).
  - **Discrepancias:**
    - La Tabla 3 da "raw 117/776" para H100, mientras el texto dice que "retrieved passages and prompts differed for 126 of 776 items". Son métricas distintas (salida bruta frente a prompt), pero conviene no mezclarlas.
    - El número de documentos OCR es 43 en un sitio y 42 en la ablación, porque esa ejecución se cortó en 336 documentos.
  - **Reference run:** 380 Satisfied, 40 Not satisfied y 356 Cannot determine (324 por el modelo y 32 por la regla de verificación). Se retiraron 41 citas.
- **Qué se registra para auditoría/replay:**
  - Hash SHA-256 de cada artefacto intermedio más el manifiesto del componente que lo produjo.
  - Manifiesto Θ completo (GPU, driver, CUDA, motor, budget, concurrencia).
  - Ledger encadenado por hash.
  - En el Exp. 1: prompts, hashes y respuestas con cabeceras, timestamps y uso.
  - Sirve para regenerar (no solo conservar) un registro y para listar qué evaluaciones cambian ante un cambio, y en qué etapa ("change-impact analysis").
- **Limitaciones:**
  - *Del autor:*
    - Mide solo reproducibilidad, **no accuracy** ("a system that reproduces a wrong assessment exactly has reproduced a wrong assessment").
    - Un solo modelo judge y un solo motor con batch invariance en beta.
    - Las seis propiedades fueron suficientes empíricamente, pero no hay prueba.
    - Nadie externo lo ha reproducido.
    - Comerciales: 2 días, una región, 5 ejecuciones. Un 0 solo excluye una probabilidad de cambio > 45%; con 0 de 70 prompts el límite superior es 4.2%.
    - El determinismo vale solo dentro de una clase de hardware.
  - *Mías:* conflicto de interés fuerte; el código es propietario (promete una implementación de referencia). Es la evidencia más rigurosa sobre **determinismo de la inferencia misma**, pero no trata la calidad de las decisiones.
- **Implicaciones para un orquestador de agentes:**
  - **DEBE:** no asumir que temperatura 0 o seed implican determinismo en APIs comerciales. Varían por ruta, por día y por razonamiento, y reducir el razonamiento no ayuda. Si se necesita replay exacto, hay que **guardar la salida** (no confiar en regenerarla) o servir el modelo localmente con batch invariance.
  - **DEBE:** registrar en el manifiesto de cada ejecución modelo, ruta/proveedor, versión del motor, hardware y parámetros de scheduling. "The same model name covered different behaviour."
  - **DEBE:** verificar por regla las citas o evidencias del LLM contra la fuente, y degradar el resultado (abstenerse) si no se sostienen.
  - **DEBERÍA:** direccionar por contenido (hash) cada artefacto intermedio, mantener un ledger encadenado, usar retrieval exacto (o ANN con parámetros probados como estables) y medir la reproducibilidad sobre la evidencia, no solo sobre el label.
  - **PUEDE:** usar la variación deliberada de configuración como estimador de incertidumbre, y reinvocar el LLM solo cuando cambió su entrada (memoización por hash).
- **Fuerza de la evidencia:** **Alta** en reproducibilidad: diseño cuidadoso, preespecificado, muchas operaciones de estrés y ablaciones por etapa. **Nula** en corrección. Baja algo por el autor único con conflicto de interés y la falta de réplica externa.

#### [C5] A deterministic large language model (LLM) framework for safe, protocol-adherent clinical decision support: application in hemodialysis anemia management (AnemiaCare HDs)
- **Referencia:** Arriola-Montenegro J, Thongprayoon C, Bizer B, Miao J, Ordaya-Gonzales K, Craici IM, Cheungpasitporn W. (Mayo Clinic), 2025, *Frontiers in Artificial Intelligence* 8, DOI 10.3389/frai.2025.1728320 (PMID 41459576, PMC12741113). Tipo editorial: brief report.
- **Tipo:** Estudio de simulación (proof of concept), sin pacientes reales.
- **Fuente leída:** Texto completo desde frontiersin.org (Europe PMC dio errores 503/500).
- **Problema que ataca:** Los LLM se desvían de los protocolos de dosificación de ESA y hierro IV en hemodiálisis. Es un dominio de alto riesgo.
- **Arquitectura:**
  - **No hay un motor determinista externo:** todo es un LLM basado en GPT (un custom GPT de ChatGPT, según la nota al pie con el enlace) con un **prompt "determinista"** que codifica las reglas del protocolo.
  - Configuración declarada: temperatura 0.0, top-p 1.0, versión documentada y plantilla de salida fija.
  - **Entradas:** 6 obligatorias en orden fijo (Hb, tasa de cambio de Hb, dirección de la tendencia, TSAT, ferritina, dosis semanal de Aranesp), con validación de rango (Hb 5–15, TSAT 0–60%, ferritina 50–2000, ΔHb −2 a +2, ESA 0–200). Si falta un dato o está fuera de rango, no se recomienda nada y se pide aclaración o revisión clínica.
  - **Salida:** plantilla con campos fijos (recomendación de ESA, estado del hierro, intervalo de tiempo, notas de seguridad). Cada disparador solo mapea a un conjunto cerrado de acciones permitidas. Si el modelo intenta salirse, se emite un mensaje estándar de seguridad.
  - **Reglas codificadas (Tabla 1, ejemplos):**
    - Hb < 9 con descenso lento → ESA +10 mcg.
    - Hb > 12.5 → suspender ESA.
    - TSAT < 20% y ferritina < 200 → carga de 200 mg × 5.
    - Ferritina > 1,200 → suspender hierro.
    - Subida de Hb > 1.0 en 2 semanas → pausa de 2 semanas y reinicio con −25%.
    - Ajustes de ESA como máximo cada 2 semanas.
  - Seis mejoras en la Fase 2: dosificación de ESA guiada por cinética, algoritmo completo de hierro, salvaguardas de tiempo, capa de seguridad, diálogo con datos completos y salida lista para auditoría.
- **Reglas/principios de diseño:** completitud de entradas o abstención; validación de rangos; espacio de salida cerrado por disparador; fallback a mensaje de seguridad; plantilla fija; reglas de tiempo.
- **Método de evaluación y cifras exactas:**
  - 600 escenarios simulados por muestreo estratificado (alrededor de un tercio son casos borde o de conflicto): 300 en la Fase 1 (prompt laxo) y 300 en la Fase 2 (prompt determinista).
  - Dos nefrólogos clasificaron cada salida (adherente / desviación / insegura / violación de tiempos), en principio ciegos a la fase.
  - **Fase 1:** 96/300 (**32%**) adherentes. Errores: titulación de ESA, ESA con Hb > 12.5, hierro con ferritina > 1,200 y ajustes antes de 2 semanas. No se dan conteos por categoría en el texto.
  - **Fase 2:** **300/300 (100%)**, p < 0.001 (Fisher).
  - κ de Cohen = 0.92.
  - No se reportan ejecuciones repetidas del mismo caso, así que la reproducibilidad no se mide directamente.
- **Qué se registra para auditoría/replay:** "All prompts, model settings, and outputs were archived". Salida estructurada con justificación ligada a umbrales y nota de seguridad.
- **Limitaciones:**
  - *Del autor:*
    - Simulación, un solo protocolo institucional, sin resultados clínicos.
    - Los revisores pudieron inferir la fase por el formato.
    - "Because adherence categories were rule-based, automated validation could have been performed": reconocen que la revisión humana aportó poco.
    - Las reglas "could theoretically be implemented using a classical rule engine".
  - *Mías:*
    - **El "determinismo" es solo de prompt**: no hay frontera arquitectónica; el mismo LLM interpreta y ejecuta las reglas. El "temperature = 0.0" en un custom GPT de ChatGPT es dudoso, porque esa interfaz no expone la temperatura (inferencia mía por la URL, no afirmada por los autores), y C4 muestra que temperatura 0 no garantiza reproducibilidad.
    - El 100% sobre 300 casos con espacio de decisión pequeño y reglas tabulares no demuestra robustez fuera de distribución.
    - Una tabla de decisión determinista lograría ese 100% por construcción.
    - El abstract repite frases duplicadas y el título dice "HDs" mientras el texto dice "HD": señales de edición pobre.
- **Implicaciones para un orquestador de agentes:**
  - **DEBERÍA:** exigir entradas completas y validadas por rango antes de actuar, y abstenerse o pedir datos si faltan.
  - **DEBERÍA:** cerrar el espacio de salida (enums o plantilla) y caer a un mensaje seguro si la salida no valida.
  - **NO DEBE:** tomar esto como prueba de que "prompt determinista" equivale a determinismo. Si las reglas son tabulares, conviene sacarlas a código y dejar al LLM la explicación (patrón C2/C6).
  - **PUEDE:** usar el LLM como capa de comunicación y explicación sobre una decisión ya tomada por reglas.
- **Fuerza de la evidencia:** **Baja.** Simulación de un solo centro, sin repetición para medir determinismo y sin separación arquitectónica real. El salto de 32% a 100% mide sobre todo especificar mejor el prompt frente a especificarlo mal.

#### [C6] Neuro-symbolic AI for auditable cognitive information extraction from medical reports
- **Referencia:** Prenosil GA, Weitzel TK, Bello SC, Mingels C, Manzini G, Meier LP, Shi KY, Rominger A, Afshar-Oromieh A. (Inselspital Bern), 2025, *Communications Medicine*, DOI 10.1038/s43856-025-01194-x (PMID 41272253, PMC12638795).
- **Tipo:** Estudio retrospectivo de prueba de concepto con datos clínicos reales.
- **Fuente leída:** Texto completo HTML de nature.com. Las Tablas 1–4 no se renderizan en HTML ("Full size table"), así que tomé las cifras del texto. Europe PMC falló.
- **Problema que ataca:** Extraer datos estructurados de informes PET/CT en texto libre con tres requisitos: determinismo ("answers must not shift with prompt phrasing"), trazabilidad y confidencialidad.
- **Arquitectura:**
  - **GPT-4 (API de OpenAI, temperatura por defecto = 1, mayo de 2024)** extrae hechos candidatos con prompts preingeniados y añade una "reasoning statement".
  - **Plato-3**, sistema experto local en Prolog con ontología y una gramática de cláusulas definidas en un subconjunto del alemán:
    - verifica la anonimización **antes** de enviar nada a GPT-4;
    - convierte las respuestas de GPT-4 en hechos semánticos;
    - los contrasta con reglas clínicas para derivar nuevos hechos;
    - **re-pregunta a GPT-4 con su propio razonamiento** cuando hay hechos contradictorios;
    - emite labels deterministas con cadena de razonamiento, y reglas de fallback ("could not be established" + motivo).
  - **RUDS:** plataforma de "semantic unification" con blackboard compartido y mensajería semántica entre paradigmas.
  - **División del trabajo:** los parámetros 1–10 (los que requieren inferencia: inclusión, PTS, patología, PSA) los infiere Plato-3; los parámetros 11–26 son extracción directa de GPT-4 sin control de reglas.
  - Formato intermedio: hechos y predicados lógicos de primer orden en la base de datos de Plato-3.
- **Reglas/principios de diseño:**
  - "the expert system takes on the role of a quality control reviewer, verifying inputs to and outputs from the LLMs".
  - El conocimiento de dominio vive en la base de reglas, sin reentrenar el LLM.
  - Compuerta de privacidad previa al LLM.
  - Las reglas de fallback declaran lo desconocido.
  - Trazabilidad hasta los tokens del LLM o el prompt original.
- **Método de evaluación y cifras exactas:**
  - 206 informes consecutivos de PSMA PET/CT, 26 parámetros, 5,356 datos. Cada informe se analizó **una sola vez** ("No technical replicates or repeated runs were used").
  - Referencia revisada: adjudicación ciega de las discrepancias más un chequeo de concordancia lógica con la traza de la IA.
  - Inclusión en el estudio (PTS): **GPT-4 solo**: sensibilidad 0.45, especificidad 1, **F1 0.63**. **Neuro-simbólico**: 1/1/**1.00**. Médicos: sensibilidad 0.91, F1 1 (según el texto; el abstract dice 1.00).
  - Informes patológicos: **GPT-4 solo**: sensibilidad 0.99, especificidad 0.45, **F1 0.95** (16 falsos positivos por especular a partir de la historia clínica). **Neuro-simbólico**: 1/1/**1.00**. Médicos: 0.99/0.97/0.99.
  - **PSA (contradicción interna):**
    - El abstract dice: "GPT-4 alone … 96.6% correct PSA values. Physicians … 98.1%".
    - El texto de Results dice que GPT-4 solo llegó a "98.1%" (4 errores, todos en desarrollo) y los humanos a "96.6%" (7 errores de PSA detectados).
    - Las cifras están **intercambiadas** entre abstract y cuerpo. El neuro-simbólico sale 100% en ambos.
  - Acuerdo global con la referencia: GPT-4 solo 94.7 ± 7.1%, médicos 98.4 ± 1.9%. En los parámetros cubiertos por la ontología (2–9): GPT-4 98.1 ± 2.7%, médicos 98.4 ± 1.8%, neuro-simbólico **100 ± 0%**.
  - Privacidad: bloqueó los 2 conjuntos mal anonimizados que se introdujeron a propósito y marcó 17 informes sin disclaimer de consentimiento.
  - Se detectaron 82 errores humanos en la referencia. Se aceptaron los 32 cambios propuestos por el neuro-simbólico en los parámetros 1–10 frente a 52 de 207 de GPT-4 solo en 11–26.
  - "GPT-4 always agreed with Plato-3's chain of reasoning, when re-prompted."
- **Qué se registra para auditoría/replay:**
  - Respuestas de GPT-4 con su razonamiento, guardadas en la base de datos de Plato-3.
  - Cadena de reglas aplicadas, con fuentes y reglas entre corchetes y la marca [notInDB].
  - Metainformación de origen persistente en el blackboard.
  - Traza en 4 pasos visible para el usuario (Fig. 3).
  - Ontología y prompts en el material suplementario; el código de RUDS es propietario.
- **Limitaciones:**
  - *Del autor:* la ontología está adaptada a un conjunto local pequeño y le faltan reglas para algunos parámetros. GPT-4 cambia con las actualizaciones. Los errores no detectados en la referencia se arrastran. Hay riesgo de validación circular cuando la IA supera a su referencia humana (lo mitigan exigiendo concordancia entre adjudicador y traza). Monocéntrico.
  - *Mías:*
    - **El determinismo se afirma pero no se mide**: temperatura 1 y una sola ejecución. Solo las labels finales de reglas son deterministas dado el mismo input de GPT-4.
    - La adjudicación usa la traza de la propia IA, lo que es circularidad parcial.
    - "GPT-4 always agreed" al re-preguntarle puede ser sicofancia, no verificación.
    - Ganancia limitada a los parámetros cubiertos por la ontología.
    - Errores de contradicción PSA entre abstract y texto.
    - Prosa con exageraciones ("fifth-generation computing").
- **Implicaciones para un orquestador de agentes:**
  - **DEBE:** poner una compuerta determinista **antes** del LLM (privacidad/PII) y otra **después** (validar los hechos extraídos contra reglas), con fallback explícito a "no determinable".
  - **DEBERÍA:** que las decisiones que requieren inferencia (inclusión, elegibilidad) las tome el motor de reglas a partir de hechos extraídos por el LLM, no el LLM directamente.
  - **DEBERÍA:** conservar una traza que una cada label final con la regla y con la evidencia textual del LLM.
  - **PUEDE:** re-preguntar al LLM cuando las reglas detecten contradicción, pero tratando su "acuerdo" como débil.
- **Fuerza de la evidencia:** **Media-Baja.** Son datos reales con referencia adjudicada y una ganancia clara en las tareas inferenciales, pero n = 206 monocéntrico, sin repeticiones, con riesgo de circularidad y con inconsistencias numéricas entre abstract y cuerpo.

#### Cruces

**Patrones comunes**
1. **Compilar una vez, ejecutar de forma determinista.**
   - C1 (el LLM como "query compiler" que solo edita el plan) y C2 (el LLM traduce el contrato a DACL una vez y el motor ejecuta cada transacción) lo formulan explícitamente.
   - C3 lo aplica a nivel de premisas (Deploy offline con kernel; Serve con solver).
   - C6 lo aplica parcialmente: el LLM extrae hechos y Prolog decide.
   - Consecuencia común, que C2 dice explícitamente: un error de compilación también se vuelve determinista y se repite en cada ejecución. Hace falta validar el artefacto compilado (tipos, pruebas sintéticas, revisión humana en C2; certificado de fuente en C3).
2. **La lógica crítica fuera del LLM gana sobre todo en problemas "anchos".**
   - C2: los errores de los LRM son 71% Variable Dependency y ~0 aritméticos; DACL no se degrada con 76 estados.
   - C3: el solver de un voto sube L1-HARD de 87.9 a 98.8; la ejecución explica la mayor parte de la recuperación.
   - C6: GPT-4 falla en PTS (F1 0.63) por falta de razonamiento temporal y sesgo de palabras disparadoras; las reglas lo corrigen.
3. **Compuertas de escritura y evidencia.**
   - C1 D5 ("the record accepts appends from run alone").
   - C3 certificate gate más vocabulario de escritura disjunto ("no promotion through restricted writes").
   - C4 citas verificadas por regla y degradación del label.
   - C6 Plato-3 verifica las entradas y salidas del LLM.
   - Principio común: **lo que el LLM afirma no entra al estado durable sin verificación o ejecución.**
4. **Abstención como salida legítima.**
   - C3 se abstiene si las pasadas discrepan o falta respaldo.
   - C4 degrada a "Cannot determine".
   - C5 no recomienda si falta o es implausible una entrada.
   - C6 usa reglas de fallback ("could not be established").
   - C3 es el único que cuantifica el precio: menos cobertura y unas ~2× tokens. También muestra que un fallback no certificado recupera accuracy pero debe ir etiquetado.
5. **Trazas, hashes y versionado para auditoría.**
   - C1: registry y log append-only, firmas hash.
   - C2: traza de variables, decisiones y fórmulas, más versionado temporal de cláusulas.
   - C3: certificados π_src y π_der.
   - C4: SHA-256 por etapa, manifiesto Θ y ledger encadenado.
   - C1 y C4 coinciden en la **memoización por hash de entradas**: solo se reinvoca el LLM si cambió su entrada.

**Diferencias**
- **Dónde está el determinismo:**
  - C1, C2, C3 y C6 lo ponen *alrededor* del LLM (el LLM sigue siendo estocástico y se confina).
  - C4 hace determinista *la propia inferencia* (batch invariance, greedy, retrieval exacto) y muestra que es frágil: depende de la GPU, del prefill budget y de la ruta.
  - C5 lo deja solo en el prompt.
- **Qué se garantiza:**
  - C4 garantiza reproducibilidad, no corrección.
  - C3 garantiza validez derivacional relativa a las premisas admitidas, no fidelidad semántica.
  - C1 garantiza procedencia y reproducibilidad por diseño, sin datos.
  - C2 y C6 miden accuracy contra una referencia.
- **Coste:** C2 reporta ahorro (9.9× menos tokens, menor latencia) porque compila una vez. C3 reporta sobrecoste (unos ~2× tokens por voto y recheck). C4 reporta +18% de tiempo por batch invariance.

**Contradicciones y tensiones**
- **"Determinista" significa cosas distintas:**
  - C5 y C6 llaman determinista a sistemas con LLM a temperatura 0 declarada (C5, en un custom GPT) o a temperatura 1 (C6) sin repetir ejecuciones.
  - C4 demuestra que temperatura 0 y seed 0 en 14 despliegues comerciales **no** reproducen ni siquiera el label (12 de 14 lo cambian) y que reducir el razonamiento empeora.
  - Por tanto, las afirmaciones de determinismo de C5 y C6 no están verificadas. Solo es determinista la parte de reglas a partir de una salida del LLM ya fijada.
- **Valor de la verificación o votación:**
  - C6 presenta la re-pregunta y el acuerdo del LLM como corrección ("GPT-4 always agreed").
  - C3 demuestra que el acuerdo entre pasadas retiene los errores de sesgo compartido (DeepSeek y Qwen −7.9 puntos) y que un rechecker LLM puede compartir el sesgo del grounder.
  - Conclusión: el acuerdo del LLM no es evidencia fuerte.
- **¿El LLM aporta algo si las reglas son explícitas?**
  - C5 admite que un motor clásico de reglas bastaría y defiende el LLM como capa de explicación.
  - C2 y C6 sacan efectivamente la lógica al motor.
  - C5 es el contraejemplo metodológico: mete las reglas en el prompt.
- **Inconsistencias numéricas a no citar sin cautela:**
  - C2: ">90%" frente a ">95%" de reducción de coste (la medida de tokens da 9.9×, ~90%).
  - C3: "+13.9/+4.9" de MedCalc es contra RAG, no contra el modo nativo (+17.6/+26.9).
  - C4: 117 frente a 126 en H100 (métricas distintas).
  - C6: PSA 96.6% y 98.1% intercambiados entre abstract y Results.

---

### Tema D — Contrapuntos y límites del determinismo

#### [D1] Stochastic CHAOS: Why Deterministic Inference Kills, and Distributional Variability Is the Heartbeat of Artifical Cognition
- **Referencia:** Joshi, Aggarwal, Saha, Pandey, Dhoot, Rai, Goswami, Chadha, Jain, Das. Preprint arXiv:2601.07239 (cs.AI), v1 del 12 ene 2026 y v2 del 11 oct 2026. DOI 10.48550/arXiv.2601.07239. Afiliaciones según la página: BITS Pilani Goa (Pragya Lab), Raapid Lab, Apple y Meta. No consta venue revisado. "Artifical" está escrito así en el título original.
- **Tipo:** preprint de posición con experimentos. Es largo (87 páginas en PDF) y mezcla resultados empíricos con valores simulados e ilustrativos.
- **Fuente leída:** texto completo de la v2. HTML en tres tramos (0–284k caracteres) y, además, PDF v2 extraído localmente para §5.4, §6, §7 (Discusión y Limitaciones) y §8 (Conclusión). Las figuras son imágenes: solo leí sus cifras en el texto o en los pies.
- **Tesis:** un LLM implementa una distribución p_θ(y|x), no una función. La inferencia determinista bit a bit (greedy, T=0, kernels invariantes al batch) es "una decisión de diseño fuerte" y no un valor neutro por defecto. Colapsa la distribución en una sola trayectoria. Eso oculta capacidad, ramas de razonamiento alternativas y riesgo en las colas. Según §8, tratar al LLM como un programa determinista es "un error de categoría".
- **Método y cifras exactas:**
  - §1.5 y §7.2 proponen una taxonomía de estabilidad con tres niveles: **reproducibilidad bit a bit**, **reproducibilidad distribucional** y **estabilidad semántica**. Sostienen que el primero "no es ni necesario ni suficiente".
  - §1.3, ejemplo hipotético: con p=0.500 frente a 0.499, una perturbación de 1 ULP invierte la elección greedy.
  - §3.3, robustez estilo GLUE (MNLI, QQP, QNLI, SST-2; variantes original, parafraseada, perturbada y adversarial):
    - Modo Det: T=0, una sola muestra.
    - Modo Stoch: T=0.7, top-p=0.9, K=10 muestras con **voto mayoritario**.
    - Métrica: R = (A_para + A_pert + A_adv)/(3·A_orig), sobre 17 modelos.
    - Rangos de R (Figs. 2–18): estocástico ~0.81–0.98 y determinista ~0.72–0.87.
    - Ejemplos: GPT-4o con 0.87–0.93 frente a 0.75–0.84; Claude con 0.85–0.91 frente a 0.79–0.82; Phi-2 con ~0.86–0.98 frente a 0.74–0.80.
  - §4.1, ICL en BESSTIE (sentimiento y sarcasmo), greedy frente a best-of-k por mayoría con k∈{4,16,64}:
    - Fig. 20: caídas de 8–22 pp al pasar de best-of-16 a greedy.
    - Ganancias pico por modelo de ≈5–18 pp (Figs. 21–30).
    - Fig. 31: la ganancia se concentra en entradas de entropía media (≈0.3–0.7 normalizada; ganancia ≈0.10–0.20). En entropía ≲0.2 o ≳0.8 la ganancia es ≲0.05.
    - **La Fig. 19 es un marcador de posición sin datos reales.**
  - §4.3, InstruSum (restricciones de longitud, inclusión, evitación y estilo):
    - Tabla 1, P_succ greedy → multi-muestra con k=8: LLaMA-3 0.48→0.64; Mixtral-8×22B 0.49→0.68; Phi-2 0.30→0.35.
    - La ganancia satura hacia k≈8 (Fig. 32).
  - §5.4, Tabla 2 (GSM8K, SVAMP y StrategyQA, k=16): DeepSeek-R1-Distill 0.67→0.82 (+0.15), con 31% de fallos "colapsados" (greedy falla y alguna muestra acierta). **El propio pie dice "simulated values".**
  - §6, Tabla 4, ASR de jailbreak con greedy frente a k=8:
    - LLaMA-3.1-8B: 0.06→0.32. DeepSeek-R1-Distill: 0.03→0.28.
    - Índice de "ilusión determinista" I = ΔASR/ASR_stoch, entre 0.20 (Phi-2) y 0.89 (DeepSeek).
    - **El pie dice "In our simulations".**
    - Fig. 41 (teórica): con q=10⁻³ y k=32 el riesgo es ≈0.03; con q=0.02 y k=32 supera 0.45.
    - Discrepancia en el texto: con ε=0.01 y k=16 da r≈0.16 (aproximación lineal) y también 1−0.99¹⁶≈0.15 (exacto ≈0.149).
- **Argumentos clave:**
  - La determinación está "aguas abajo" del sistema y del decodificador, no en el modelo (§7.1). Las capacidades "emergentes" serían propiedades del par modelo–decodificador.
  - Un sistema bit a bit determinista puede ser **distribucionalmente engañoso**. Uno estocástico con esquema fijo puede ser **distribucionalmente reproducible** (§7.2).
  - El paper **sí defiende el determinismo fuerte** para regresión y CI, análisis forense y auditoría con replay exacto, y RL on-policy (§2, §7.4). Rechaza que sea la lente principal para evaluar o gobernar.
  - Recomendaciones (§7.3, §7.4 y §8):
    - Reportar curvas score(k) con k∈{4,8,16} y la varianza.
    - Exponer los modos determinista y estocástico como opciones explícitas.
    - Separar las necesidades del serving de las de evaluación y monitoreo.
    - Sondear periódicamente con k>1 y usar "canaries" de paráfrasis.
    - Auditar las colas, no la moda.
- **Limitaciones (del autor y mías):**
  - Declaradas en §7.5: cobertura parcial de modelos y tareas, pocos hiperparámetros de decodificación, posible contaminación de datos, métricas binarias y deriva de infraestructura. Las cifras son "una foto" del momento.
  - Mías:
    - (1) **Confusión metodológica en §3:** Det es una muestra y Stoch es voto sobre K=10. Parte de la ganancia puede venir del ensamblado (self-consistency), no del muestreo en sí. Una comparación justa sería greedy frente a una sola muestra estocástica, con el mismo cómputo.
    - (2) **Las Tablas 2 y 4 son simuladas y la Fig. 19 es un placeholder.** Las cifras más llamativas (ilusión de seguridad 0.89, +15 pp en razonamiento) no son mediciones.
    - (3) Inconsistencias internas. En la Fig. 12 (LLaMA-3 8B) la banda es 0.89–0.96, pero el texto da 0.80 en QQP. El texto dice "consistentemente mayor", pero hay brechas nulas o negativas en las Figs. 9, 14 y 18.
    - (4) Muchas cifras se leen a ojo de figuras ("≈").
    - (5) Best-of-k con oráculo o voto no es desplegable sin un verificador: en producción hay que elegir una salida.
- **Implicaciones para un orquestador de agentes:**
  - DEBE separar dos cosas. El **replay y la auditoría**, que piden registrar las salidas, semillas y configuración. La **evaluación de calidad y seguridad**, que pide medir con k>1.
  - DEBE evaluar los guardrails y jailbreaks con muestreo múltiple, no con una sola llamada a T=0.
  - DEBERÍA reportar la tasa de éxito por tarea como una distribución (media y varianza sobre k muestras), no como un valor único.
  - DEBERÍA gastar cómputo extra (k>1) solo en entradas de entropía intermedia o con desacuerdo entre muestras.
  - PUEDE usar T=0 en pasos de extracción y formateo, y muestreo con votación o verificador en pasos de razonamiento.
- **Fuerza de la evidencia:** Media-Baja.
  - La tesis conceptual (taxonomía de tres niveles y "determinista ≠ representativo") es sólida y coincide con D3 y D5.
  - Las cifras más fuertes son simuladas o ilustrativas, hay una confusión entre voto y muestreo, y es un preprint sin revisión.

#### [D2] AETHON: Deterministic Pre-Inference Defense for LLM Prompt Injection
- **Referencia:** Bruscagini de Lima (UNICAMP), Valverde-Rebaza (Tecnológico de Monterrey), de Barros Barreto (George Mason), Iano (UNICAMP). arXiv:2612.02318v1 (cs.CR), 1 dic 2026. Aceptado en el Brazilian Technology Symposium (BTSym 2026); las actas no están confirmadas. Esta versión extendida no tiene aceptación propia (§7).
- **Tipo:** artículo empírico de seguridad, de un middleware de clasificación previo a la inferencia.
- **Fuente leída:** texto completo en HTML (§1–§8 y Apéndice A).
- **Tesis:** el paper propone un filtro **determinista** que se ejecuta **antes** del LLM: reglas fijas más un clasificador congelado, de modo que la misma entrada produce siempre la misma decisión allow/block. Es ligero, independiente del modelo y auditable. Su conclusión central es negativa: **"la portabilidad del mecanismo no garantiza la portabilidad de la calibración"**, y el sistema **no** debe tratarse como un guardrail de producción validado (§1, §8). Aquí "determinista" significa "decisión reproducible de un artefacto fijo", no "LLM a T=0". El paper no lo define de forma explícita; lo infiero de §1 y §3.2.
- **Método y cifras exactas:**
  - §3.2, arquitectura:
    - Regla heurística H(x)∈{0,1} más TF-IDF con regresión logística calibrada por Platt.
    - Score s(x)=max{H(x), p(x)}, con umbral **τ=0.47** elegido por el índice de Youden.
    - B4 añade auditoría agregada con ruido Laplace, ε=1.2. El paper advierte que no equivale a privacidad diferencial de extremo a extremo.
  - Tabla 1, datos:
    - Entrenamiento con 546 filas. La calibración usa 116 filas, que es la partición "test" reutilizada y **no es un holdout independiente**.
    - Externo congelado de 7,064 filas: 2,977 benignas y 4,087 adversariales, de PI-Core, JailbreakBench, CyberSecEval PI y NotInject.
  - §5.1, validación frente a datos externos:
    - **AUROC 0.9515 en validación frente a 0.5500 en externo** (macro, solo datasets mixtos).
    - Brier de 0.1544 a 0.1364 tras Platt; ECE de 0.2353 a 0.2117.
  - Tabla 2, B3 (cascada):
    - TPR macro 0.8098, FPR macro 0.6924, FPR en NotInject 0.6991.
    - Latencia p50 0.7194 ms y p99 1.6942 ms. Solo reglas (B1): TPR 0.0211 y p50 0.0046 ms.
  - Ec. 3 y Apéndice A, agregación pooled:
    - Adversariales: TP=2,819 y FN=1,268. Benignos: FP=1,955 y TN=1,022.
    - **TPR pooled 0.6897 y FPR pooled 0.6567**, es decir, ≈657 de cada 1,000 benignos bloqueados.
    - Texto y tabla difieren en forma de agregar: macro 0.8098/0.6924 frente a pooled 0.6897/0.6567. El paper lo explica como una diferencia de agregación.
  - §5.3, deriva: en validación supera el umbral el 10.7% de los benignos; en externo, el ~64.8%, ~73.0% y 69.9%.
  - §5.4: con τ=0.47, las reglas aportaron **cero detecciones marginales**. Solo aportan trazabilidad.
  - §5.5: 205 grupos de duplicados exactos y 18,843 pares final–final con coseno ≥0.98.
  - Algunos FPR por dataset (Tabla 3, marcados con *) son **reconstruidos** a partir de conteos.
- **Argumentos clave:**
  - Que una decisión sea determinista y auditable no la hace correcta. Un AUROC alto en validación no predice el rendimiento fuera de distribución.
  - Calibrar el umbral con una muestra pequeña produce un sobrebloqueo masivo.
  - Las métricas macro y pooled deben reportarse con sus denominadores.
- **Limitaciones (del autor y mías):**
  - Declaradas: validación pequeña y no independiente, casi todo en inglés, sin inyección indirecta, sin ASR de extremo a extremo, sin intervalos de confianza ni re-ejecución deduplicada, código privado, y **no se ejecutaron baselines** (Prompt Guard 2, ProtectAI DeBERTa). Además, reutiliza la evidencia del paper BTSym.
  - Mías: el clasificador (TF-IDF+LR) es débil frente al estado del arte. El estudio es útil como **contraejemplo bien documentado**, no como defensa. Destaca la honestidad metodológica (reporta su propio fracaso).
- **Implicaciones para un orquestador de agentes:**
  - DEBE distinguir "control determinista" (reproducible y auditable) de "control validado". Todo guardrail determinista requiere evaluación externa fuera de distribución y medir FPR sobre tráfico benigno real.
  - DEBE registrar la decisión, el score, el umbral y la versión del artefacto para poder hacer replay. Eso sí lo da un filtro determinista.
  - DEBERÍA recalibrar umbrales con datos del propio dominio y reportar métricas pooled y macro.
  - PUEDE usar filtros deterministas baratos (<2 ms en p99) como primera capa de trazabilidad, sin confiarles la seguridad en solitario.
- **Fuerza de la evidencia:** Media. Los resultados están bien reportados, con conteos y denominadores, y el hallazgo negativo es creíble. Pero es una sola arquitectura débil, sin baselines, con una calibración no independiente y algunas cifras reconstruidas.

#### [D3] Bounded Determinism: A Framework for Analyzing the Operational, Functional, And Architectural Limits of LLM Inference
- **Referencia:** Serhii Melnyk (Senior Lead Software Engineer, NC, EE. UU.). *The American Journal of Engineering and Technology* (TAJET), 8(03):136–143, publicado el 24 mar 2026. DOI 10.37547/tajet/Volume08Issue03-09, licencia CC BY 4.0.
- **Tipo:** artículo de análisis o comentario sobre el post de Thinking Machines Lab (He et al., "Defeating Nondeterminism in LLM Inference", sep. 2025), con una "réplica" mínima.
- **Fuente leída:** texto completo. Es el PDF de 8 páginas descargado de theamericanjournals.com, no de ResearchGate, y extraído localmente.
- **Tesis:** los kernels invariantes al batch de TML son un **compromiso de ingeniería acotado**, no una solución al no determinismo. Todo esquema de determinismo debe preguntarse "¿bajo qué límites?" y no "¿es determinista?". La "IA universalmente determinista" sería una imposibilidad.
- **Método y cifras exactas:**
  - Tabla 1, tres límites:
    - **Operacional:** el determinismo solo vale dentro de un stack fijo de hardware y software. Se rompe al cambiar driver, CUDA, cuBLAS o GPU (de H100 a H200), así que exige despliegues con versiones bloqueadas.
    - **Funcional:** solo vale para decodificación greedy, T=0.
    - **Arquitectónico:** se rompe con varias GPU o nodos, por all-reduce no determinista y latencia de red.
  - Introducción, citando a Atil et al. (arXiv:2408.04667): variaciones de accuracy de **hasta 15%** entre ejecuciones idénticas, y una brecha entre la mejor y la peor ejecución de **hasta 70%**.
  - §2.2: causas según TML. Split-K en GEMM, split-reduction en RMSNorm y attention/KV-cache dependientes del tamaño del batch dinámico.
  - Tabla 2 ("réplica"):
    - Completaciones únicas en N=1000 ejecuciones a T=0: **~80 con vLLM estándar frente a 1 con kernels invariantes**.
    - Latencia: **26 s frente a 42 s** (SD ±2 s y ±3 s), lo que el paper presenta como **+62%**.
    - Configuración declarada: vLLM 0.5.4, CUDA 12.2, PyTorch 2.4, una H100 de 80 GB, **batch size = 1**, FP16, prompt "What is the capital of Japan?".
  - §3.1, citando a LMSYS/SGLang: ralentización media más cercana a **34.35%**.
  - Tabla 3: TML cuesta "+~35–62% de latencia" y LayerCast (Yuan et al.) "+~34% de memoria frente a 16 bits completos".
- **Argumentos clave:**
  - El determinismo es una **elección explícita**: "Performance Mode" frente a "Reliability Mode".
  - Es crítico en sectores regulados para la auditoría, y permite RL verdaderamente on-policy.
  - Los tres límites se conocían por separado; la contribución del paper es unificarlos en un marco.
- **Limitaciones (del autor y mías):**
  - Declaradas: pocas. Como trabajo futuro propone extender el marco a Blackwell y a LLM "quantum-assisted".
  - Mías, con calidad metodológica **baja** en la parte empírica:
    - (1) **La "réplica" es incoherente.** Con batch size = 1 no hay variación de batch, que es justo el mecanismo que dice reproducir, y aun así reporta ~80 salidas únicas. Las cifras ~80/1 y 26 s/42 s coinciden con las del post de TML, que según recuerdo usó Qwen3-235B con 1000 completaciones bajo carga; no lo verifiqué en esta sesión. El código del Apéndice A usa "Qwen/Qwen-7B" y no activa kernels deterministas. Los logs están "disponibles bajo petición".
    - (2) **Error al citar LayerCast.** Yuan et al. reportan un 34% de **ahorro** de memoria frente a FP32 (ver D5), no "+34% frente a 16 bits".
    - (3) Revista de bajo perfil, autor único, y cita un blog comercial (Kubiya) como fuente de la tesis de explicabilidad.
    - (4) "Imposibilidad" se afirma sin demostración formal.
    - El marco conceptual es útil; las cifras propias no son fiables.
- **Implicaciones para un orquestador de agentes:**
  - DEBE tratar "determinista" como una propiedad **condicionada**: registrar una huella del entorno (modelo y versión, proveedor, hardware si se conoce, parámetros de decodificación) junto con cada salida.
  - DEBE asumir que una API de terceros no garantiza reproducibilidad ni a T=0. Para hacer replay hay que **guardar las salidas**, no recomputarlas.
  - DEBERÍA reservar el modo determinista (con su coste de ~35–62% de latencia según TML y LMSYS, cifras de segunda mano) para pasos que requieran replay exacto o pruebas de regresión.
  - PUEDE usar la pregunta "¿bajo qué límites?" como checklist de diseño.
- **Fuerza de la evidencia:** Baja como evidencia empírica propia y Media como marco conceptual de síntesis. Los límites que describe coinciden con TML, LMSYS y Yuan et al.

#### [D4] Deterministic Artificial Intelligence (libro editado), ed. Timothy Sands, IntechOpen 2020
- **Referencia:** T. Sands (ed.), Naval Postgraduate School. *Deterministic Artificial Intelligence*, IntechOpen, publicado el 27 may 2020, 178 páginas. DOI **10.5772/intechopen.81309**, que corresponde al **libro**, no a un capítulo. ISBN 978-1-78984-112-1. Acceso abierto (CC BY-NC 4.0 según OAPEN/DOAB).
- **Tipo:** libro editado de ingeniería de control, dinámica de cuerpo rígido y sistemas no lineales.
- **Fuente leída:** parcial.
  - Leí el índice y la descripción del libro (intechopen.com/books/8841). No existe un "Introductory Chapter" de Sands: el capítulo 1 es "Stochastic Artificial Intelligence: Review Article" (Raheni y Thirumoorthi).
  - Leí completos, vía la web de IntechOpen, dos capítulos representativos del sentido "determinista":
    - Cap. 8, "Modern Control System Learning", de Smeresky y Rizzo (/chapters/71091).
    - Cap. 6, "Deterministic Approaches to Transient Trajectory Generation", de M. A. Cooper (AFRL), /chapters/65808, DOI 10.5772/intechopen.84476.
  - No leí el PDF completo del libro: OAPEN responde con un desafío anti-bot.
- **Tesis (qué significa "determinista" aquí):**
  - La IA determinista de la escuela de Sands es un **control basado en física**. El controlador incorpora la dinámica del sistema (ecuaciones de Newton–Euler: T = Ḣ; feedforward u_ff = JΩ̇_d + ω_d×Jω_d) como enunciados de "autoconocimiento" (self-awareness) del propio sistema. Además, aprende o actualiza parámetros físicos (por ejemplo, la matriz de inercia mediante un vector Θ y una corrección con ΦᵀΦ⁻¹Φᵀ, una pseudo-inversa) en cada paso.
  - Según la descripción del libro, el objetivo es el aprendizaje "sin ajuste" ni interacción humana. "Determinista" se opone a "estocástico": se asume realimentación de estado completo o señales no estocásticas (Cooper, cap. 6).
- **Método y cifras exactas:**
  - Cap. 8, simulación MATLAB/Simulink (ode45) de una maniobra de guiñada de 30° con 3 CMG, actuadores ideales y una órbita de 150 km. Tabla 2, paso de 0.001 s:
    - Error de ψ: **−1.48e-02° solo con feedforward**, **4.66e-08° solo con feedback PDI** y **4.38e-09° combinado**.
    - Tiempos de ejecución de 20.7 s, 20.5 s y 20.3 s.
    - No hay comparación numérica con un PID convencional.
    - Inconsistencia interna: el texto dice 60 s de simulación, pero la suma de los tramos da 15 s.
  - Cap. 6, oscilador de van der Pol forzado. Función de coste J (RMS del error):
    - Línea base 4.9603. Ajuste de Fourier (ITF) 1.0604, un 78% menos. TEW de 1 término 0.6328, un 87% menos. TEW de 2 términos 0.3758, ~92% menos.
    - El LQR no estabiliza el sistema (sin J reportado).
- **Argumentos clave:**
  - Cuando existe un modelo físico conocido, incorporarlo (feedforward más aprendizaje de parámetros) reduce el error y la dependencia del ajuste de ganancias.
  - El "aprendizaje" es una estimación de parámetros de ecuaciones conocidas, no aprendizaje estadístico de distribuciones.
- **Limitaciones (del autor y mías):**
  - Declaradas o visibles: todo es simulación, con actuadores ideales y sin ruido ni perturbaciones (trabajo futuro). Hay heurísticas (B=10 y 5.5; A=5 "arbitrario") y el aprendizaje de inercia no se evalúa en el cap. 8. Los propios capítulos usan ganancias fijas (Kp=1000…), así que lo de "sin ajuste" no se demuestra aquí.
  - **Por qué no aplica a LLM:**
    - Aquí el determinismo es una propiedad del **modelo del mundo**: ecuaciones diferenciales conocidas con estado completo observable, donde la incertidumbre se trata como un error paramétrico que se estima.
    - En un LLM no hay ecuaciones gobernantes de la tarea. La salida es un muestreo de p_θ(y|x) aprendida estadísticamente, y el "determinismo" que se discute (D1, D3, D5) es una propiedad de la **ejecución** (decodificación y aritmética), no del conocimiento del sistema.
    - Coincidir en el término no implica coincidir en el concepto. Citar este libro como respaldo de "LLM deterministas" sería un error de homonimia.
- **Implicaciones para un orquestador de agentes:**
  - DEBE evitar usar esta literatura como evidencia sobre LLM. Solo sirve para desambiguar el término.
  - PUEDE inspirar el patrón "modelo explícito + estimación de parámetros" en los componentes del orquestador que sí tienen dinámica conocida (planificación de cuotas y tasas, colas, presupuestos de tokens), donde un controlador determinista y basado en modelo es apropiado.
- **Fuerza de la evidencia:** Baja para el tema LLM, porque está fuera de dominio. Media-Baja dentro de su dominio: simulaciones de un solo caso, sin validación experimental, en un libro editado de IntechOpen con revisión ligera.

#### [D5] Understanding and Mitigating Numerical Sources of Nondeterminism in LLM Inference
- **Referencia:** Jiayi Yuan, Hao Li, Xinheng Ding, Wenya Xie, Yu-Jhe Li, Wentian Zhao, Kun Wan, Jing Shi, Xia Hu y Zirui Liu (Rice University, Univ. of Minnesota y Adobe). arXiv:2506.09501v2 (cs.CL), v1 de jun 2025 y v2 del 24 oct 2025. El texto leído no indica venue. Código en github.com/nanomaoli/llm_reproducibility.
- **Tipo:** estudio empírico controlado (hardware, batch y precisión) más una mitigación (LayerCast).
- **Por qué este:**
  - Salió de la búsqueda arXiv pedida ("nondeterminism AND LLM AND evaluation"). Es el más directamente útil sobre **límites y costes** del determinismo y sobre **evaluación multimuestra**.
  - Mide que el greedy no es reproducible entre configuraciones, cuantifica el coste de la alternativa (FP32 o LayerCast) y da recomendaciones de evaluación.
  - Sirve además de contraste con D3, que lo cita (y lo cita mal), y con D1.
  - Descarté el paper de Springer "Deterministic Execution Frameworks…" porque no encontré una versión accesible en la búsqueda. Descarté CoRun (2608.14376) y Fu et al. (2601.06118) como alternativas, aunque son relevantes: CoRun reporta que los kernels invariantes al batch suben la latencia más de 2× y reducen el throughput hasta un 74%, y propone padding para ganar 15–324% de throughput. Esto último solo lo leí en el abstract.
- **Fuente leída:** texto completo en HTML (≈100k de 101k caracteres, incluidos los apéndices).
- **Tesis:** la reproducibilidad de los resultados de LLM es frágil incluso con decodificación greedy. Cambiar el tipo de GPU, el número de GPUs o el batch size altera las respuestas por la no asociatividad del punto flotante con precisión limitada. Esto se agrava en los modelos de razonamiento, donde una diferencia temprana se amplifica a lo largo de cadenas largas.
- **Método y cifras exactas:**
  - Diseño: 12 configuraciones (L40S/A100 × 2 o 4 GPUs × batch 8, 16 y 32), precisión BF16/FP16/FP32, vLLM (verificado también en HF Transformers).
  - Modelos: R1-Distill-Qwen-7B, R1-Distill-Llama-8B, Qwen2.5-7B-Instruct y Llama-3.1-8B-Instruct.
  - Benchmarks: AIME'24, MATH500 y LiveCodeBench. Hasta 32,768 tokens en los modelos de razonamiento.
  - Abstract: con greedy en BF16, R1-Distill-Qwen-7B varía **hasta un 9% en accuracy** y **9,000 tokens** de longitud.
  - Tabla 3, Std@Acc (BF16 / FP16 / FP32): AIME'24 **9.15% / 5.74% / 0**; MATH500 1.04% / 1.12% / 0.12%; LCB-Easy 1.67% / 1.28% / 0.37%.
  - Tabla 4, desviación típica de la longitud en AIME'24: 9189.53 / 5990.32 / 0. **Texto y tabla difieren:** el abstract habla de "diferencia de 9,000 tokens", pero la tabla da una desviación típica, no un máximo.
  - §3.2 (Fig. 5 / Tabla 9), divergencia de salidas en MATH500 con R1-Qwen: **99.60% en BF16** frente a 5.80% en FP32. **El texto cita 2.2% para FP32, lo que no cuadra con la tabla.**
  - Apéndice C: Qwen3-32B en AIME'24, Std@Acc de 5.02% en BF16 frente a 1.11% en FP32. En HF Transformers, BF16 da 2.23% y 1.51% frente a 0% en FP32.
  - Tabla 5, muestreo aleatorio (T=0.7, top-p=0.95), desviación de Pass@1: MATH500 con n=4 da 0.3158 / 0.1463 / 0.1021. En AIME'24 con n=64, **FP32 tiene más varianza** (0.3749 / 0.5391 / 0.7377). Los autores lo atribuyen a que el dataset solo tiene 30 problemas.
  - Coste:
    - FP32 duplica aproximadamente la memoria y el tiempo frente a BF16 (texto, sin cifra exacta de tiempo).
    - LayerCast (pesos en 16 bits y cómputo en FP32) da Std@Acc de 0 en AIME'24 y divergencia <3.4%, con un **34% de ahorro de memoria frente a FP32**.
    - No reporta latencia de LayerCast.
- **Argumentos clave:**
  - "Greedy" no implica "reproducible": el determinismo depende de la configuración del sistema, lo que coincide con el límite operacional de D3.
  - La precisión numérica debe declararse como parte del protocolo de evaluación.
  - Recomendaciones:
    - Usar muestreo con varias ejecuciones y reportar la media, la longitud media y barras de error (con más ejecuciones si se trabaja en 16 bits o con datasets pequeños).
    - Si se hace una sola ejecución greedy, usar FP32.
- **Limitaciones (del autor y mías):**
  - Declaradas o visibles:
    - La precisión mayor no da garantías teóricas.
    - Las causas atribuidas a la cantidad de GPUs y al batch son hipótesis ("likely").
    - Std@Acc es poco informativo para las ablaciones (Apéndice D).
    - Qwen3-32B en FP32 no cabe en 2 L40S (OOM).
    - LayerCast se probó en pocos modelos.
  - Mías:
    - Solo cubre modelos ≤32B y hardware de 2 tipos; no evalúa APIs cerradas.
    - AIME tiene solo 30 problemas, de modo que cada pregunta pesa 3.3 pp, lo que infla la Std@Acc.
    - No aísla el batch-invariance de TML. Hay discrepancias entre texto y tabla (2.2% frente a 5.80%).
    - Calidad metodológica alta en general: diseño factorial y código público.
- **Implicaciones para un orquestador de agentes:**
  - DEBE asumir que ni T=0 ni una semilla fija garantizan resultados idénticos entre ejecuciones o proveedores, sobre todo en tareas de razonamiento largo. Un replay auditable requiere **persistir las salidas**.
  - DEBE evaluar los cambios de prompt, modelo o router con varias ejecuciones e intervalos. Una diferencia de pocos puntos en un benchmark pequeño puede ser ruido numérico.
  - DEBERÍA registrar la precisión, el backend y la configuración de batch y paralelismo cuando el orquestador controle el serving (modelos locales).
  - PUEDE usar LayerCast o FP32 en modelos locales cuando un paso necesite reproducibilidad, aceptando su coste de memoria y tiempo.
- **Fuerza de la evidencia:** Alta para la afirmación "greedy no es reproducible entre configuraciones, y la precisión explica gran parte de la variación": es empírica, controlada y con código. Media para la generalización a modelos frontera o APIs.

#### Cruces

**1. "El determinismo mata" frente a la necesidad de auditoría y replay: se reconcilian separando planos.**
- D1 no pide abolir el determinismo. Lo acepta explícitamente para regresión y CI, análisis forense, auditoría con replay exacto y RL on-policy (§7.4). Lo rechaza como **lente de evaluación y gobierno** del comportamiento.
- D3 llega a lo mismo desde el otro lado: el determinismo es un "Reliability Mode" con un coste (~35–62% de latencia según TML y LMSYS, cifras de segunda mano) y tres límites.
- D5 muestra que ni siquiera el greedy es reproducible fuera de un stack fijo.
- Conclusión operativa para un orquestador, en tres planos:
  - **(a) Auditoría y replay:** no se logran recomputando, sino **registrando** la entrada, la salida, los parámetros y la huella del entorno (event sourcing). Esto funciona aunque la inferencia sea estocástica.
  - **(b) Control:** decisiones de enrutamiento, permisos y guardrails deterministas y versionadas. Son reproducibles, aunque no por ello correctas (D2).
  - **(c) Evaluación:** debe ser **distribucional**: k>1, varianza, curvas score(k), colas de riesgo (D1, D5).
- La "reproducibilidad distribucional" de D1 (decodificador, semillas y presupuesto fijos, y resúmenes estadísticos estables) es el puente entre ambos mundos.

**2. Determinista ≠ correcto (≠ seguro, ≠ representativo).**
- D2 es el caso más claro: un filtro 100% determinista y auditable pasa de AUROC 0.9515 en validación a 0.5500 fuera de distribución y bloquea ~66% del tráfico benigno (FPR pooled 0.6567).
- D1 lo argumenta para los LLM: la salida greedy es *una* trayectoria. Puede parecer segura (en su simulación, ASR greedy de 0.03) mientras la distribución esconde riesgo (0.28 con k=8). Estas cifras son simuladas y deben citarse como ilustración, no como medición.
- D5 añade que una accuracy "determinista" puede variar hasta 9 pp con solo cambiar de hardware o de batch.
- La reproducibilidad es una condición necesaria para auditar, nunca una prueba de calidad.

**3. Distintos significados de "determinista" (riesgo de homonimia):**
- **(i) Bit a bit en la ejecución del LLM:** los mismos bytes para la misma entrada. Requiere kernels invariantes al batch o FP32/LayerCast y un stack fijo (D3, D5).
- **(ii) Decodificación greedy / T=0:** determinista solo idealmente. En la práctica depende del sistema (D5), y la taxonomía de D1 lo separa de (i).
- **(iii) Reproducibilidad distribucional y estabilidad semántica:** las salidas varían pero las estadísticas y el significado se mantienen (D1).
- **(iv) Control o decisión determinista fuera del LLM:** reglas y clasificadores congelados en el pipeline (D2). Es reproducible por construcción.
- **(v) IA determinista en control y física:** modelos de primeros principios (Newton–Euler) con estimación de parámetros y "autoconocimiento" (D4, escuela de Sands). No guarda relación técnica con los LLM; solo comparte la etiqueta.
- Un documento sobre "IA determinista" para orquestadores debe declarar en qué sentido usa el término. Los sentidos (i), (ii) y (iv) son los relevantes. El (v) debe citarse solo para desambiguar.

**4. Calidad comparada de las fuentes:**
- D5 es la más sólida empíricamente.
- D2 es sólida en el reporte y negativa en el resultado.
- D1 aporta un marco conceptual valioso, pero sus cifras más fuertes son simuladas y confunden voto con muestreo.
- D3 es un marco útil con una réplica no fiable y una cita errónea de LayerCast.
- D4 está fuera de dominio.

---
