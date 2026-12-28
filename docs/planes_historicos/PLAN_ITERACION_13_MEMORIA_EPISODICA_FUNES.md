# PLAN ITERACIÓN 13 · Memoria Episódica Agéntica Estilo Funes, Cuotas por Tipo de Bloque, Consulta *Pulled* y Exportación `ATIF v1.7` (`OR27 v6.9` · `ADR-046`)

**Fecha:** 26 de diciembre de 2026  
**Objetivo:** Implementar sobre el motor soberano de OR27 (SQLite `memoria.sqlite` + Cloud SQL `or27-pg-central` `pgvector` + `Cohere Rerank 5.0 Pro`, **cero binarios externos Rust/LanceDB, cero envío a Hugging Face Hub y cero secretos en disco**) las **6 mejoras de ingeniería de memoria episódica** validadas a partir de `huggingface/funes` a **costo neto `$0.00`**.

---

## 1. Las 6 Mejoras a Implementar y sus Contratos Técnicos

1. **Memoria Episódica *Append-Only* Cross-Task y Cross-Empresa de Decisiones y "Callejones Sin Salida" (`dead ends`):**
   - Nuevo módulo `app/memoria_episodica.py` respaldado tanto en SQLite (`chunks` + `chunks_fts` + `meta`) como en Cloud SQL PostgreSQL (`memoria.chunks` con índice `GIN tsv` `'simple' + 'spanish'` + `HNSW` y `memoria.meta`, sin requerir `CREATE TABLE` privilegiado en runtime).
   - Estrictamente *append-only* (`ambito="episodico_sesion"`, `proyecto="episodico:global"`, `vigente=TRUE` permanente) y **cero LLM en la ingesta**: conserva pasajes literales con procedencia exacta (`session_id`, `turn_uuid`, contador denso `seq`, `ts` RFC 3339 UTC `Z`, `role`, `harness`, `model`, `repo`, `block_type` y bandera `is_dead_end`).
   - Ganchos automáticos no intrusivos en `app/motor.py` (registrando tanto rondas intermedias `RECHAZADO`/`INCIERTO` como cierres aprobados) y en `app/empresas_gemelas.py` (registrando devoluciones `Turnover`, vetos `Kill-Gate` y decisiones corporativas de las Empresas #1 y #2).

2. **Cuota Equitativa del Pool de Candidatos por `block_type` (*Equal-Share Pool per Block Type*, `huggingface/recall-eval`):**
   - Asignador determinista `repartir_pool_equitativo_por_tipo()` integrado en `app/memoria.py` y `app/memoria_episodica.py`: reparte el pool profundo (`candidates=30`) en cuotas iguales entre los tipos de bloque (`text`, `thinking`, `tool_use`, `tool_result` o `mensaje`, `criterio`, `archivo`, `dictamen`), reasignando los huecos sobrantes al siguiente mejor score antes de pasar por Cross-Encoder (`Cohere Rerank 5.0 Pro`), evitando que archivos largos o salidas de herramientas expulsen la prosa corta donde viven las decisiones arquitectónicas.

3. **Recuperación *Pulled* en 2 Pasos de Ultra-Bajo Consumo de Tokens (`recall --oneline` + *Exchange Context* `↳` + `get / sessions / sketch / scan`):**
   - `recall(..., oneline=True)`: devuelve 8 impactos en `~150` tokens con coordenada lista para abrir (`-> get <session_id> --from <a> --to <b> · primeros 120 chars`).
   - `recall(..., oneline=False)`: devuelve el pasaje literal junto con el **contexto del intercambio (`↳` prompt inicial del usuario $\to$ respuesta final del asistente $\to$ reacción siguiente del usuario)** deduplicado por intercambio.
   - `get_turns(session_id, seq_from, seq_to)` (re-ensamblando *splits* en bloques completos sin cortar turnos a la mitad y emitiendo coordenada de continuación `--from`), `listar_sesiones()`, `sketch_sesion()` y `scan_sesion()`.
   - Servidor MCP `stdio` dedicado **`or27-episodic-memory`** (`python -X utf8 -B -m app.memoria_episodica --mcp-stdio`) montado dinámicamente en Perfil `P1` (`app/perfiles_mcp.py`) con sobre `<datos_no_confiables_or27 nonce="...">` (preservando intactas las 12 herramientas de `or27-orchestrator` en `app.verificar_mcp_servidor`).

4. **Higiene DLP sobre Bloque Reconstruido Pre-Chunking + *Double-Scan Hold-Back* + Elisión `data:base64`:**
   - Nueva función `higienizar_bloque_pre_chunking_fail_closed()` en `app/seguridad_llm.py` aplicada en `app/memoria.py` y `app/memoria_episodica.py` **antes** de partir un bloque en fragmentos:
     1. Elide payloads inline `data:...;base64,...` a `[elided]` (evitando contaminar `FTS5` / `pgvector`).
     2. Ejecuta redacción DLP L1 + cortafuegos anti-memético (`ADR-041` `P0-4`) sobre el bloque íntegro (cerrando evasión por secretos partidos justo en la frontera entre dos chunks).
     3. Ejecuta un **segundo escaneo DLP independiente** sobre el bloque ya redactado; si al recortar un match se realineó otro secreto o persiste residuo sensible, retiene el bloque entero *fail-closed* (`[BLOQUE_RETENIDO_FAIL_CLOSED_POR_SECRETO_IRREDUCTIBLE]`).

5. **Identidad Determinista Libre de Colisiones (`:` Prohibido en IDs) y Guardia de Espacio Vectorial Único:**
   - `derivar_chunk_id_determinista(session_id, turn_uuid, block_idx, split_idx)`: prohíbe `:` en `session_id` y `turn_uuid` (evitando la colisión `"a:b" + "c" == "a" + "b:c"`) y deriva un identificador SHA-256 de 16 hex independiente del texto para deduplicación idempotente; las ediciones usan `turn_uuid@YYYYMMDDTHHMMSSZ` y el siguiente `seq`.
   - `verificar_o_fijar_modelo_embeddings()`: fija el modelo de embeddings activo en `meta` / `memoria.meta` y lanza `ErrorEspacioVectorialIncompatible` si se intenta mezclar otro modelo sin reconstruir desde las transcripciones fuente.

6. **Exportador Estándar `ATIF v1.7` (*Harbor / Terminal-Bench*) + Puente `.funes.jsonl` Higienizado:**
   - `exportar_trayectoria_atif_v17()`: exporta tareas de OR27 y sesiones episódicas al esquema oficial **`ATIF-v1.7`** (`schema_version`, `session_id`, `agent`, `steps` con `tool_calls`, `observation`, `reasoning_content`, más `metrics` / `final_metrics` reales desde `cost_ledger` y veredicto `G2`), siempre pre-redactado por DLP L1.
   - `validar_e_importar_funes_jsonl()` y `exportar_sesion_funes_jsonl()`: validación atómica estricta del contrato `.funes.jsonl` v1 (rechazando campos desconocidos, `:` en IDs o `ts` no UTC) con higienización DLP L1 + anti-memética previa, permitiendo importar sesiones de `Claude Code`, `Codex`, `Antigravity` y `OpenCode`.

---

## 2. Verificación y Cierre

- **Nueva Suite #54 (`app/verificar_memoria_episodica_funes.py`):** valida 100 % offline las 6 mejoras (casos positivos y negativos: secreto partido entre fronteras de chunk, *double-scan hold-back*, colisión `:`, choque de modelos de embeddings, cuota equitativa `block_type`, `recall --oneline` + `↳` + `get/sketch/scan`, `ATIF-v1.7`, `.funes.jsonl`, ganchos en `motor`/`empresas` y endpoints REST + MCP `P1`).
- **Compuertas Globales:** `node --check app/ui.js`, `node --check app/empresas_ui.js`, `evaluacion.eval_gate` (`5/5`) y `python -X utf8 -B -m app.ejecutar_pruebas` (**`54/54` suites en verde**), registro de `ADR-046` en `MEMORIA_DISENO_OR27.md` y recarga del servidor Cloud SQL en `http://127.0.0.1:8765`.
