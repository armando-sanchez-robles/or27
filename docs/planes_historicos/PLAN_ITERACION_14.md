# PLAN ITERACIÓN 14 · Saneamiento Integral Zero-Trust, Integridad Determinista del Veredicto, Coherencia FinOps/BD y Evolución Agéntica Real (`OR27 v7.0` · `ADR-047`)

**Fecha:** 27 de diciembre de 2026  
**Estado:** Aprobado por el usuario para ejecución bloque por bloque (empezando por Higiene PII/Git/CI + `P0` Bloques 1 y 2).  
**Origen:** Fusión verificada en código fuente (~74,000 LOC) de la Auditoría Técnica Profunda de esta sesión (`42` hallazgos) + [MEJORAS_REVISION_PROFUNDA_2026-12-26.md](../../MEJORAS_REVISION_PROFUNDA_2026-12-26.md) (`52` mejoras), consolidando **66 mejoras únicas 100 % verificadas** a **costo incremental `$0.00`**.

---

## 1. Las 7 Decisiones Arquitectónicas Aprobadas por el Usuario (`A1`–`A7`)

1. **`A1` · Estrategia y orden de ejecución:** Guardar primero este `PLAN_ITERACION_14.md` y ejecutar bloque por bloque comenzando por Higiene PII/Git/CI + **`P0` completo (Bloques 1 y 2)**, continuando secuencialmente hacia `P1`, `P2` y `P3`.
2. **`A2` · Política PII y Git (`U-3.7`, `U-4.7`):** Limpiar el correo personal en el árbol de trabajo actual (`MEMORIA_DISENO_OR27.md`, `PLAN_MAESTRO_OR27.md`, `app/verificar_azure.py`), blindar `.gitignore` (`debug.log`, `*.log`, `*.sqlite`, `investigaciones/*.pdf`) y resguardar los archivos pendientes de Iteraciones 8–13 en commits atómicos locales por ADR (sin reescribir historial Git pasado ni `force-push`).
3. **`A3` · Carril `axion_arm64` y simulación CAN (`U-1.3`, `U-1.4`, `U-5.7`):** Desactivar `axion_arm64` como carril de ejecución local engañosa (0 ejecución en host y 0 cargos ficticios en `cost_ledger` hasta tener runner Arm64 remoto real), aislar `ecu_controller.py` fuera del host en contenedor e implementar `CRC-17` / `CRC-21` con *stuff-count* real de `CAN-FD` (ISO 11898-1:2015) junto a `CAN 2.0B (CRC-15)`.
4. **`A4` · Código sin llamador en runtime (`U-4.6`):** Conectar al flujo real todo lo que ya cuenta con motor operativo (`PLAN_DAG` en `motor.planificar`, `inventario/prompts.json` como fuente real de prompts en `motor.py`/`verificacion.py`, `requerido_node` + veto en Node/TS, `MCPS_CIENTIFICOS_8` en `perfiles_mcp.py`, RBAC `exigir_permiso_agente`, defensas `alineacion_defensas.py` y cascada documental PDF/Office sobre `adjuntos_input`), y ocultar `P2` de los selectores UI hasta conectar OAuth real de Google Workspace.
5. **`A5` · Previews Cloud Run, Neon/Upstash y Red del Runner (`U-1.7`, `U-4.5`, `U-7.7`):** Servir `/preview/{tid}/` en un puerto/origen aislado (`127.0.0.1:8766`) + `Content-Security-Policy: sandbox allow-scripts allow-forms` (sin `allow-same-origin` y sin exponer CSRF a sub-orígenes), respetar `DATABASE_URL` de la rama efímera Neon en `preview_server.py` **sin** entregar el token maestro de Upstash/QStash directo al código generado por el LLM, y cerrar la red de salida por defecto en `or27-polyglot-runner`.
6. **`A6` · Evolución de `#empresas` y política de `modo_degradado` (`U-5.1`–`U-5.8`):** Enrutar `#empresas` a través de `Selector` (con `cost_ledger`, `Circuit Breakers` y bloqueo PII), reparar los 4 bugs online de Empresa #1, reemplazar plantillas/mallas fijas y DOIs sintéticos por generación LLM real + citas verificadas (conservando plantillas solo para `OR27_EMPRESAS_MODO_OFFLINE=1`), y marcar `modo_degradado=True` con veredicto `INCIERTO` (jamás `APROBADO` sobre plantillas preescritas o WAV senoidal).
7. **`A7` · Entregas Python sin tests propios, revisión multimodal y batería de 60 turnos (`U-2.8`, `U-2.10`, `U-6.7`):** Exigir ruta de tests propios desde `planificar()` en entregas de código Python, imponer juez revisor de familia matemática distinta en `modo="imagen"` y `modo="multimedia"`, y dejar la repetición de la batería real (`15 casos × 4 turnos × k=3`) como paso final *opt-in* bajo autorización expresa de cuota.

---

## 2. Bloques de Ejecución y Criterios de Aceptación (`66` Mejoras)

### Paso Previo · Higiene PII, Hermeticidad Local, CI/CD y Resguardo Git de Iteraciones 8–13 (`U-3.7`, `U-4.1`, `U-4.2`, `U-4.7`, `U-7.4`)
- Sustituir el correo personal en `MEMORIA_DISENO_OR27.md`, `PLAN_MAESTRO_OR27.md` y `app/verificar_azure.py` por marcador sintético (`cuenta-gcp-lab@ejemplo.invalid`), verificando `0` ocurrencias reales con prueba automática.
- Añadir `debug.log`, `*.log`, `*.sqlite` e `investigaciones/*.pdf` a `.gitignore`.
- Parchear `modal_ejecucion_lista` y `e2b_ejecucion_lista` en `app/verificar_kaggle.py::test_07` para garantizar hermeticidad `54/54` en máquinas con DPAPI configurado.
- Actualizar `requirements.txt`, `.github/workflows/ci.yml` (`pymupdf`, `trimesh`, validación `node --check` sobre `ui.js`, `empresas_ui.js` y `guia_datos.js`, timeout adecuado y matriz multi-OS) y `app/ejecutar_pruebas.py` (ejecución paralela opcional por workers aislados + conteo explícito de tests ejecutados y `skipped`).
- Crear commits locales atómicos ordenados por ADR para resguardar las Iteraciones 8–13 antes de aplicar los cambios runtime de Iteración 14.

---

### Bloque 1 · `P0` · Ejecución Segura, Sandboxes y Frontera HTTP/Auth (`U-1.1` a `U-1.10`)
- **`U-1.1` (`app/ejecucion.py`):** retirar la ejecución de `node.exe --test` directo en el host Windows; enrutar a contenedor aislado (`or27-polyglot-runner` `node_test` o Docker `--network=none --read-only --user=65534:65534`) y devolver `ok=None` si no hay contenedor disponible.
- **`U-1.2` (`app/code_agent.py`):** eliminar `_ejecutar_python_aislado_local` sobre `sys.executable` del host (incluyendo cuando hay PII); ejecutar solo en contenedor aislado o `e2b_sandbox` (sin PII) y endurecer el AST (`nt`, `importlib`, `pathlib`, `shutil`, `builtins`, `getattr`, atributos `__*__`) como defensa secundaria en profundidad.
- **`U-1.3` y `U-1.4` (`app/axion_physical_ai.py`, `app/ejecucion.py`, `app/gcp_ejecucion.py`, `app/compuertas.py`, `app/blender_estudio.py`):** marcar `axion_arm64` como no disponible mientras no exista runner Arm64 remoto real (0 `sys.executable` en host y 0 cargos ficticios en `cost_ledger`), incluir `"axion_arm64"` en `RUNTIMES_VALIDOS`, aislar `ecu_controller.py` en contenedor (nunca host) y endurecer `auditar_script_bpy_seguro` (`os.startfile`, `from os import ...`, `getattr`, `open`, `bpy.ops.script.python_file_run`, restringiendo ejecución local de Blender exclusivamente a plantillas internas verificadas).
- **`U-1.5` (`app/proveedores.py`):** en `claude` `P1/P3`, bloquear `Bash,Edit,Write,NotebookEdit,Read,Glob,Grep,LS,WebFetch,WebSearch,Task,TodoWrite` en `--disallowedTools` para impedir la *Lethal Trifecta* sobre el disco local.
- **`U-1.6` (`app/seguridad_azure.py`):** sustituir la lista negra de `entorno_modelo()` por dos listas blancas estrictas: `entorno_sandbox_minimo()` para código y `entorno_cli_suscripcion(cli)` por proveedor, garantizando `0` fuga de `OR27_CSRF_SHARED_SECRET`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GITHUB_TOKEN`, `HF_TOKEN`, `XAI_API_KEY`, `MISTRAL_API_KEY`, etc.
- **`U-1.7` (`app/server.py`, `app/gcp_preview.py`, `app/index.html`, `app/ui.js`):** aislar `/preview/{tid}/` en origen separado (`127.0.0.1:8766` con servidor dedicado de preview local + bloqueo en `:8765` o redirección segura) **y** emitir `Content-Security-Policy: sandbox allow-scripts allow-forms;` (sin `allow-same-origin`) + `<iframe sandbox="allow-scripts allow-forms">`, evitando exponer el secreto CSRF a iframes de preview.
- **`U-1.8` y `U-1.9` (`app/server.py`, `app/gobierno_claves.py`, `app/mcp_servidor.py`):** autenticar criptográficamente toda Virtual API Key en el middleware **antes** de eximir CSRF; añadir `OR27_REQUIRE_AUTH`, rol `admin` obligatorio para `/api/gobierno/*`, `/api/finops/modo`, `/api/lyria/credencial` y resolución de gates HITL/CEO; imponer `_exigir_acceso_tenant(tarea, vk)` contra IDOR en `/api/tareas/*`, MCP y ACP (acotando `_SESIONES_ACP` con LRU + TTL); y añadir token HMAC anti-recursión por tarea para bloquear re-entradas HTTP a `/api/mcp` y `/api/acp`.
- **`U-1.10` (`app/verificacion_ui_preview.py`):** bloquear redirecciones HTTP `301/302/307/308` fuera de `/preview/{id}/`, aplicar `unquote` iterativo rechazando `%` residuales o `\`, y pasar `--host-resolver-rules` en Chromium headless.

---

### Bloque 2 · `P0` · Integridad del Veredicto, Flujos Principales y Reanudación (`U-2.1` a `U-2.11`)
- **`U-2.1` (`app/motor.py`, `app/verificacion.py`):** pasar `revisor` explícito a `verificacion.reparar()`, excluir toda su `familia` y exigir que la suite reparada conserve o aumente el número de aserciones AST.
- **`U-2.2` (`app/motor.py`, `app/server.py`, `app/compuertas.py`, `app/seguridad_llm.py`, `app/turnos.py`, `app/mistral_ocr.py`):** alimentar `evaluar_g0` con el contenido real de archivos y adjuntos (con tope de bytes), detectar PII completa (Luhn, CURP, RFC, SSN, email, teléfonos) en texto y adjuntos con semántica *fail-closed*, alinear las llaves `bloqueado` / `probabilidad_l2` de `Groq Prompt Guard 2` en `G0`, e integrar extracción documental automática de `adjuntos_input` (`.pdf`, `.xlsx`, `.docx`, `.csv`, `.zip`) hacia el contexto del planificador/productor.
- **`U-2.3` (`app/turnos.py`, `app/especiales.py`):** soportar artefactos binarios en `leer_version(t, publicar=True)` validando ruta con `artefactos.ruta_artefacto_valida` y copiando bytes verificados por SHA-256 sin `.decode("utf-8")`.
- **`U-2.4` (`app/cola.py`, `app/proveedores.py`, `app/selector.py`):** vincular `job_id` activo en contexto de hilo y consultar `cancel_requested` únicamente sobre ese `job_id` (reparando `Cancelar → Reanudar`).
- **`U-2.5` (`app/motor.py`, `app/autonomia.py`):** no volver a registrar en `DetectorConvergencia` una `ronda` ya presente en `historial_convergencia` al reanudar tras un fallo en `corregir()`.
- **`U-2.6` (`app/resiliencia.py`, `app/selector.py`):** liberar siempre `probe_in_flight` en `registrar_fallo` (sea o no transitorio), en `try/finally` de `Selector.pedir()` y mediante TTL automático `probe_started_at`.
- **`U-2.7` (`app/motor.py`, `app/server.py`):** en `usar_consenso`, fallar cerrado a `INCIERTO` si no se obtiene el 2do voto independiente; en `escalar_a_humano`, pausar realmente en `status="esperando_aprobacion"` reanudable por `/gates/{gate_id}`; y si `G2+ Quadruple Review` rechaza en Ronda 1, entrar al bucle `corregir()`.
- **`U-2.8` (`app/especiales.py`, `app/imagen.py`):** exigir juez visual/semántico de familia matemática distinta al generador en `modo="imagen"` y añadir revisión semántica cross-family del storyboard/entregables en `modo="multimedia"`.
- **`U-2.9` (`app/verificacion.py`, `app/motor.py`):** activar `requerido_node` para generar/ejecutar en contenedor `or27_verificacion.test.mjs` y aplicar veto determinista en `dictaminar()` para proyectos Node/TS.
- **`U-2.10` (`app/motor.py`, `app/contratos.py`, `app/estado.py`, `app/cola.py`):** exigir archivo de pruebas en `revisar_plan` cuando el plan entrega módulos Python ejecutables, limpiar `incertidumbre`, `historial_convergencia` y `verificacion_cierre` en `nuevo_turno()`, y propagar errores transitorios de infraestructura al backoff durable de `cola.py`.
- **`U-2.11` (`app/proveedores.py`, `app/eventos.py`, `app/selector.py`):** limpiar `_ULTIMA_LLAMADA` al inicio de cada intento, persistir `"usage"` dentro de `captures.manifest` y proteger el acceso concurrente a `self.tarea` / `generation` en olas DAG paralelas.

---

### Bloque 3 · `P1` · Invariantes de `AGENTS.md`: FinOps, Cero Precios en Código, Cero PII y Cadena Hash (`U-3.1` a `U-3.9`)
- **`U-3.1` y `U-3.2`:** aplicar paro por costo en `DetectorConvergencia` solo en `aplicacion_activa` leyendo el umbral de `inventario/precios_modelos.json`; migrar todas las constantes de precios, créditos y topes de ~15 módulos Python a `precios_modelos.json` (con `fecha_vigencia` y `fuente_oficial_url` por entrada y validación completa de secciones) y extender la prueba AST de `verificar_finops.py` a todo `app/` y `evaluacion/`.
- **`U-3.3`, `U-3.4`, `U-3.5` y `U-3.6`:** restar `cached_tokens` y `reasoning_tokens` en `extraer_tokens_dict_uso` (soportando `reasoning_output_tokens` y `cacheCreationEphemeral1hInputTokens`); dar de alta los 10 modelos faltantes de `RUTAS` en `precios_modelos.json`; reemplazar `LIMIT 5000` y contadores en RAM (`upstash`, `mistral_ocr`) por `SUM/COUNT` SQL directos *fail-closed* conectados a `Selector`; verificar `has_paid_vibe_entitlement` y agotamiento de bolsas antes de marcar `desembolso_neto_usd = 0.0`; y normalizar `MXN → USD` en `finops_conciliacion.py`.
- **`U-3.8` y `U-3.9`:** ampliar DLP L1 (`seguridad_llm.py`) y neutralización de `ROLE_HIJACK` / `FAKE_VERDICT` / cierres con `nonce` simétrico + `redactar_emails=True` en `event_log`; firmar `event_log` con `HMAC-SHA256` incluyendo `seq` y `created` bajo lock transaccional (`pg_advisory_xact_lock` / `BEGIN IMMEDIATE`), recalcular hashes en `drenar_spool()`, fallar cerrado ante `entry_hash == ''` posterior al inicio de cadena y añadir trigger `BEFORE UPDATE OR DELETE`.

---

### Bloque 4 · `P1` · Conectores, Previews, UI `#gobierno`, Activación de Capacidades y Paridad BD (`U-4.3` a `U-4.10`)
- **`U-4.3`:** reparar `_sanitizar_salida_mcp` (`tipos`/`texto`), las 3 ramas de `or27_execute_sandbox` (`mcp_servidor.py`) y `stg.url_firmada_v4` (`kaggle_integracion.py`).
- **`U-4.4`:** corregir las 4 llaves JSON de `#gobierno` en `app/ui.js` (`res.new_key?.api_key`, `gk.claves_con_riesgo`, `virtual_keys_audit?.eventos`, `rotating_grace`) y probar versión `N-1` del pepper HMAC al rotar (`secretos_gcp.py` *stale-on-error* sin pepper efímero volátil).
- **`U-4.5`:** en `runner/polyglot/preview_server.py`, preservar `os.environ.get("DATABASE_URL")` de Neon, **no** inyectar `UPSTASH_REDIS_REST_TOKEN` / `QSTASH_TOKEN` de cuenta completa al código generado por el LLM (`gcp_preview.py`), acotar `Content-Length <= 16 MiB`, preservar múltiples `Set-Cookie` y refrescar Signed URLs V4 al despertar.
- **`U-4.6`:** cambiar `motor.planificar` a `PLAN_DAG`, cargar los prompts reales de `motor.py`/`verificacion.py` desde `inventario/prompts.json`, montar realmente `MCPS_CIENTIFICOS_8` en `perfiles_mcp.py`, conectar `exigir_permiso_agente` y las defensas de `alineacion_defensas.py` al flujo vivo, y ocultar `P2` del selector UI hasta contar con OAuth real.
- **`U-4.8`, `U-4.9` y `U-4.10`:** añadir `--perfil integracion` en `ejecutar_pruebas.py`, corregir `PoolCloudSQL` (`TimeoutError` limpio, `commit()` tras `register_vector`, `connect_timeout`/`statement_timeout`), evitar FKs rotas por `task_id` vacío/sintético, añadir vectores reales + `verificar_o_fijar_modelo_embeddings` en `memoria_episodica.py` + `cuota_equitativa_por_tipo` en Postgres, y endurecer `G2-Sec` SAST + primera petición TPM.

---

### Bloque 5 · `P2` · Honestidad Funcional y `#empresas` Gobernado por IA Real (`U-5.1` a `U-5.10`)
- Enrutar todos los departamentos y talleres de `#empresas` por `Selector(tarea).pedir(...)` y ejecutar `resolver_silla_ceo` en background vía `DespachadorDurable`.
- Exponer `modo_degradado: True` en estado y UI devolviendo veredicto `INCIERTO` (jamás `APROBADO`) cuando falle el motor generativo real o caiga a plantilla / síntesis WAV local.
- Reparar los 4 bugs online de Empresa #1 (`generar_clip_video_mmx` real en `minimax_multimodal.py`, `semanal_restante_pct` en `empresas_corporativo.py`, desempaquetado `(datos_llm, _)` en `empresas_taller_cockpit.py`, y retiro de `#1Corintios13` / `objetivo[:1600]` / cuento fijo en talleres editoriales).
- Conectar herramientas reales, juez LLM de `familia_inspectora_input` en `Turnover Input Gate` y parametrización LLM real del dominio en Empresa #2 (Prospectiva, Stanford PM, AI Engineering + citas reales `arXiv`/`Tavily` impresas en PDF/Excel) y geometría paramétrica Blender guiada por el encargo (auditando el binario realmente exportado por Blender).
- Reemplazar todos los DOIs/arXiv sintéticos por referencias verificadas reales, implementar `CRC-17`/`CRC-21` real para `CAN-FD` (distinguiéndolo de `CAN 2.0B CRC-15`), reportar solo verificaciones ejecutadas (`token_source="estimated"` en Lyria, `ffprobe` real) y propagar `carril_preferido` en `modo="texto"`.

---

### Bloque 6 · `P2` · Evaluación Real, Cobertura Online y Pruebas de Concurrencia (`U-6.1` a `U-6.7`)
- Añadir pruebas con `OR27_EMPRESAS_MODO_OFFLINE=0` (mockeando solo subproceso/HTTP externo) en las suites de `#empresas`.
- Retirar sobreajuste al benchmark en prompts/contratos, sembrar entregas defectuosas negativas para medir tasa de falsos aprobados del revisor, endurecer oráculos `A1–A5` estructurales, alimentar `pass^k` y `Eval Gate` con fixtures reales, renombrar honestamente el pre-filtro heurístico `GEPA` y añadir pruebas multi-hilo de `cola.py`, `event_log` y autenticación HTTP.
- Dejar lista la batería `15 casos × 4 turnos × k=3` como comando *opt-in* bajo confirmación expresa del usuario.

---

### Bloque 7 · `P3` · Modularidad, Esquema Versionado, Costo Cloud y Documentación Unificada (`U-7.1` a `U-7.9`)
- Partir `app/server.py` en `APIRouter` por dominio con `Depends(autenticar_peticion)`, extraer helpers duplicados de talleres y reducir funciones monolíticas.
- Implementar `schema_migrations` versionadas para columnas nuevas en SQLite y PostgreSQL.
- Centralizar `__version__ = "7.0.0"` y la lista canónica de suites/carriles, actualizar `README.md`, `RECORDATORIO_SESION.md`, cabecera de `MEMORIA_DISENO_OR27.md` y `guia_datos.js` documentando con exactitud la topología Windows + GCP.
- Cerrar egress de red por defecto en `or27-polyglot-runner`, añadir recolector de `or27-prev-*` + script `detener_or27_cloud.ps1` para apagar `or27-pg-central`, alinear `GET /api/mcp` (`2025-03-26`), ampliar `validar_solicitud` a `24,000` chars y deduplicar `seq` + reconexión SSE en el frontend.
