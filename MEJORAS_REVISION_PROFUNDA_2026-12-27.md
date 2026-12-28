# Hallazgos y mejoras · Revisión profunda de OR27 v7.0.0

**Fecha de la revisión:** 2026-12-27
**Estado:** solo diagnóstico. No se modificó código de producción ni de pruebas.
**Antecedente:** [MEJORAS_REVISION_PROFUNDA_2026-12-26.md](MEJORAS_REVISION_PROFUNDA_2026-12-26.md) (v6.9) y la Iteración 14 que la remedió ([PLAN_ITERACION_14.md](docs/planes_historicos/PLAN_ITERACION_14.md), `ADR-047`).

## Cómo se hizo

- Seis revisiones independientes en paralelo sobre el árbol de trabajo actual: núcleo de orquestación, plano de control y seguridad, FinOps y conectores, persistencia y nube, capas `#empresas` y estudios, y pruebas, evaluación, frontend y documentación.
- Cada revisión contrastó contra el código las afirmaciones de `ADR-047` y buscó defectos nuevos.
- Se ejecutaron las compuertas locales. No se consumió inferencia de OR27 ni recursos cloud.
- **Confirmado** significa comprobado leyendo el código o ejecutando un snippet aislado. **Reportado** significa que lo encontró un revisor leyendo el código y no se reprodujo. **Sospecha** significa que falta una comprobación en vivo.
- Los números de línea son los del árbol del 27-dic-2026.

## Estado real de las compuertas en esta máquina

| Compuerta | Resultado |
|---|---|
| `node --check` de los 3 módulos JS | OK |
| `inventario/comprobar.py` | OK |
| `evaluacion.eval_gate` | 6/6 |
| `evaluacion.confiabilidad_mast` | OK |
| `app.ejecutar_pruebas --workers 4` | **54/55** |

La suite que falla es `app.verificar_federacion_frontera::test_07`, y falla también ejecutada sola. Espera `modalidad_cobertura == "mistral_vibe"` y obtiene `mistral_api_key_payg`. La prueba no fija `vibe_tiene_suscripcion`, así que `finops.calcular_costo_operacion` consulta la autenticación real de `vibe` en la máquina (`app/finops.py:361-372`). Hay dos lecturas y ambas importan:

1. La prueba no es hermética (mismo patrón que `verificar_kaggle::test_07` de ayer).
2. En esta máquina `vibe` está autenticado sin suscripción de pago detectada, así que el tráfico de Mistral se contabiliza como pago por uso y no como suscripción plana. Conviene confirmar el estado real de esa suscripción.

Además, `main` está 12 commits por delante de `origin/main`. Toda la Iteración 14 está sin subir y el CI remoto nunca ha validado v7.0.0.

## Balance de la Iteración 14

De unas 60 afirmaciones de `ADR-047` contrastadas, aproximadamente un tercio se sostiene completa, la mitad está a medias y el resto no se cumple.

**Se sostienen (no tocar):**
- El revisor ya no puede reparar su propia suite roja: se excluye toda su familia (`app/verificacion.py:295-307`, `app/selector.py:50`).
- `simulacion_paralela` nunca bloquea ni degrada; el paro por costo solo actúa en `aplicacion_activa` (`app/finops.py:1272-1276`, `app/autonomia.py:136-138`).
- Código generado de Python, Node, `code_agent` y ECU ya no corre en el host; sin motor se devuelve `ok=None` (`app/ejecucion.py:262-263`, `:414-425`).
- Las Virtual Keys se autentican antes de eximir CSRF (`app/server.py:354-368`).
- Preview en origen aparte con `CSP: sandbox` sin `allow-same-origin`.
- Todos los routers llevan la dependencia de acceso; no hay rutas duplicadas tras la partición.
- IDOR bloqueado en `/api/tareas/*`.
- Pool de Cloud SQL sin fugas; memoria episódica con DLP antes del troceado.
- Pepper HMAC sin valor débil por defecto y con comparación en tiempo constante.
- `DetectorConvergencia` no re-registra rondas; `probe_in_flight` se libera.

**No se cumplen o quedaron a medias:** se detallan abajo, marcadas con `[It14]`.

---

## Bloque A · Crítico · Afirmaciones centrales que hoy no son ciertas

### A1 · La cadena de auditoría de `event_log` se puede falsificar sin la llave `[It14]`
- **Problema (confirmado):** el verificador acepta en cualquier fila el hash antiguo SHA-256 sin llave "por compatibilidad" (`app/cumplimiento.py:197-200`). Un revisor insertó un evento falso con ese formato y `verificar_integridad_event_log` devolvió `integro=True`.
- **Agravantes (confirmados):**
  - No se detecta el borrado de los últimos N eventos: no hay ancla externa del último hash ni del conteo.
  - La llave se guarda en claro en `datos/.or27_audit_hmac.key`, junto a la base y dentro de OneDrive. La rama DPAPI es inalcanzable en SQLite porque compara contra `datos/tareas.sqlite` y la base real es `datos/orquestador.sqlite` (`app/cumplimiento.py:35-37`).
  - Si no se puede escribir el archivo, la llave se deriva de la ruta de la base, que es pública (`:85`).
  - La base real `datos/orquestador.sqlite` no tiene tabla `schema_migrations` ni triggers en `event_log`, y tiene filas con hash vacío.
  - `seq` no entra en el hash.
- **Mejora:** eliminar la aceptación v1 (o limitarla a filas anteriores a un `seq` de corte fijado); guardar la llave en DPAPI o Secret Manager; anclar periódicamente el último hash y el conteo fuera de la base (GCS con retención o Cloud Logging); migrar la base real y comprobarlo en el arranque.

### A2 · El modo "autenticación obligatoria" se elude y, por defecto, cualquier proceso local es administrador `[It14]`
- **Problema (confirmado con cliente de pruebas en memoria):**
  - Con `OR27_REQUIRE_AUTH=1`, `GET /` entrega la cookie CSRF sin pedir nada; ese valor enviado como `X-OR27-Token` cuenta como autenticación y, al no haber Virtual Key, como rol admin. Resultado: emisión de una Virtual Key con 200 (`app/server.py:370-372`, `:413-420`; `app/api/dependencias.py:36-44`).
  - Sin la variable, una petición sin ninguna cabecera emite claves y cambia el modo FinOps a `aplicacion_activa`. `_exigir_admin_local` solo rechaza Virtual Keys de tenant (`app/server.py:129-136`). Ocurre aunque `OR27_ADMIN_TOKEN` esté configurado.
  - Los gates HITL y la Silla del CEO usan la misma guarda: quien tiene una Virtual Key limitada puede omitirla y aprobar como humano.
- **Alcance real:** frente a una web maliciosa el servidor aguanta (cross-site, `Origin` ajeno, `Host` ajeno y `text/plain` se rechazan). El hueco es frente a procesos locales y frente a los propios agentes.
- **Mejora:** el token CSRF nunca debe valer como credencial; admin debe exigir una credencial positiva (admin token o Virtual Key con rol admin); rotar el token CSRF por sesión.

### A3 · El aislamiento de red del runner en Cloud Run no es una frontera `[It14]`
- **Problema (confirmado):** `runner/polyglot/supervisor.py` define `aislar_red_kernel` y `CLONE_NEWNET` (`:26`, `:61-69`, `:301-310`), pero ningún llamador pasa `True`: es código muerto. Las guardas activas son `sitecustomize` y `--require` dentro del propio proceso, evadibles con `curl` (instalado en `runner/polyglot/Dockerfile:10`), `subprocess`, `_socket` o `python -S`. `--vpc-egress=private-ranges-only` solo se aplica si existe `OR27_RUNNER_VPC_NETWORK`, que nada define (`app/gcp_provision.py:330-332`), y aun así deja salir el tráfico público.
- **Mejora:** separar descarga y ejecución (un paso con red que trae los insumos y otro sin red que ejecuta), o `--vpc-egress=all-traffic` con una VPC sin salida; quitar `curl` de la imagen; activar `CLONE_NEWNET` donde el kernel lo permita.

### A4 · `modo_degradado` no detecta los fallbacks que debía marcar `[It14]`
- **Problema (confirmado):** `app/empresas_gemelas.py:2926` compara `motor_musical` con `"sintesis_armonica_local_48khz"`, pero Lyria emite `"sintesis_armonica_48khz_local"` (`app/lyria_integracion.py:924`). La línea `:2929` lee `mezcla_audio["motor_voces"]`, y el taller de audio emite `motores_voz` con el valor `"sintesis_acustica_local"` (`app/empresas_taller_audio.py:338`, `:609`). Una canción o un podcast 100 % senoidal sale `APROBADO` en modo online si un solo departamento respondió.
- **Otros fallbacks que no propagan la marca (reportado):** un departamento individual a plantilla; ilustraciones PIL; cockpit; office y software; cine y webcómic; PDF por PyMuPDF; juez de turnover caído; guion de plantilla que pierde su marca al aprobarse en un punto de control (`app/empresas_editorial_universal.py:1435`).
- **En modo offline** (el de las suites) el veredicto es siempre `APROBADO` (`:2932`).
- **Mejora:** que cada taller devuelva `degradado` y `motivos` explícitos en vez de que el orquestador adivine literales; prueba que fuerce cada fallback y exija `INCIERTO`.

### A5 · La compuerta G2+ ejecuta agentes en el host sobre archivos no confiables
- **Problema (ruta de código confirmada; ejecución real sin probar):** `app/auditoria_cloud_codigo.py:123-141`, `:176-246` materializa el proyecto en un directorio, incluidos `.claude/settings.json`, `.mcp.json`, `CLAUDE.md` o `.codex/` si vienen en la entrega, y lanza sobre él `claude ultrareview --trust-workspace`, `codex review` y `qwen review run` sin las restricciones de herramientas del carril normal. Si el CLI honra la configuración del proyecto, hay ejecución de comandos en Windows. Contradice el "cero ejecución en el host".
- **Relacionado (confirmado):** `app/minimax_multimodal.py:117`, `:297`, `:347` pasan `os.environ` completo al CLI `mmx`; Blender usa el perfil amplio de entorno (`app/blender_estudio.py:1511`); G2-UI ejecuta el JS generado en el Chromium del host (`app/verificacion_ui_preview.py:239`).
- **Mejora:** filtrar dotfiles de configuración de agentes al materializar; quitar `--trust-workspace`; aplicar las mismas `--disallowedTools` del carril normal; lista blanca de entorno para `mmx` y Blender.

### A6 · La evidencia de calidad no mide lo que su nombre sugiere
- **Eval Gate 6/6 (confirmado):** ningún control ve una salida de modelo. Son validaciones de configuración y fixtures (`evaluacion/eval_gate.py:38-128`).
- **"10/10 semillas negativas, 0 % FPR" (confirmado):** son 10 llamadas directas a 10 funciones distintas, sin pasar por `motor.ejecutar` ni por el revisor (`evaluacion/semillas_negativas.py:86-182`). Con n=10 la cota superior al 95 % sería ≈26 %. No hay semillas positivas.
- **MAST `pass^3` (confirmado):** tres corridas con el proveedor sustituido por un doble que siempre devuelve plan válido y `APROBADO`; vale 1.0 por construcción.
- **"60/60" (confirmado):** `evaluacion/resumir.py:10-16` toma el último intento de cada caso entre 38 ejecuciones. Hubo 103 intentos-caso, 70 funcionales.
- **Oráculos A1–A5 (confirmado ejecutándolo):** siguen siendo búsqueda de subcadenas (`evaluacion/oraculos/comun.py:18-22`). Un informe con un único hallazgo "todo está perfecto" y las palabras clave en el resumen pasa `A1.py` en los cuatro turnos.
- **Único dato vivo disponible (versiones anteriores a v7):** de 34 turnos donde el oráculo falló, OR27 dictó `APROBADO` en 17. Y sobre los 60 turnos correctos del consolidado, OR27 no aprobó el 42 %.
- **Mejora:** renombrar a lo que son (pruebas de cableado y de compuertas); semillas negativas y positivas que pasen por el flujo completo con respuestas de modelo grabadas; oráculos de análisis que casen cada hallazgo con el defecto sembrado; publicar el resultado completo de la batería viva 15×3 en curso, sin seleccionar intentos.

---

## Bloque B · Alto · Lógica y flujos del núcleo

### B1 · Cancelar → Reanudar puede ejecutar la tarea dos veces `[It14]`
- **Problema (reportado, leído en detalle):** `cancelar` marca la tarea `interrumpida` al instante aunque el worker siga en un tramo sin punto de cancelación. `reanudar` encola otro job y un segundo worker ejecuta en paralelo. Cuando el primero llega a su punto de cancelación pisa el estado con "Cancelada por el usuario"; el segundo choca con `ConflictoEstado` y se descarta en silencio (`app/server.py:1335-1354`, `app/motor.py:968-978`).
- **Mejora:** rechazar `reanudar` mientras haya un job en curso con cancelación pendiente; que el manejador compruebe que el job activo es el dueño.

### B2 · El selector anula el bloqueo optimista
- **Problema (reportado):** ante `ConflictoEstado` copia la `generation` reciente y reescribe la tarea con su copia en memoria (`app/selector.py:182-187`). Un worker duplicado o con lease expirado pisa `flujo`, `plan` y `status` del legítimo, y borra `gates_resueltos` escrito durante la ejecución.
- **Mejora:** ante conflicto, releer y fusionar solo los campos propios, o abortar.

### B3 · Aprobar el gate HITL de consenso no cambia nada y se filtra al turno siguiente `[It14]`
- **Problema (reportado):** tras `aprobar` no se vuelve a dictaminar; el veredicto sigue `INCIERTO` y la tarea cierra `incierta` (`app/motor.py:861`, `:490`). `nuevo_turno` no limpia `gates_resueltos` (`app/estado.py:332-349`) y el id `consenso-r1` se repite, así que una aprobación vieja puede dejar pasar un desacuerdo `APROBADO`/`RECHAZADO` del turno siguiente con el veredicto del primer revisor.
- **Además:** `consenso_frontera` solo se activa por variable de entorno; ni la API ni la UI lo fijan.
- **Mejora:** id de gate por turno y ronda; que la decisión humana produzca el veredicto final; limpiar en `nuevo_turno`.

### B4 · Reintentos durables y dead-letter inalcanzables `[It14]`
- **Problema (confirmado):** el selector envuelve todo fallo de proveedor en `Fallo("agotado", …)` (`app/selector.py:341`), y `es_error_transitorio_proveedor("agotado", msg)` devuelve `False` salvo que el texto case por casualidad con el patrón (`app/resiliencia.py:16-23`, `app/motor.py:991`). El job termina `succeeded` con la tarea en `error`.
- **Mejora:** propagar los códigos originales en el `Fallo` agregado.

### B5 · El veto determinista es más estrecho de lo declarado `[It14]`
- **Suite independiente posiblemente vacía (reportado):** al generarla solo se exige un `def test_*`, sin aserciones ni importar el producto (`app/verificacion.py:99-121`); el mínimo de aserciones solo aplica al reparar, y solo cuenta (cambiar `assertEqual(x, 5)` por `assertTrue(True)` pasa). El diseñador de la suite no recibe las rutas del plan en un proyecto nuevo.
- **Node (reportado):** `requerido_node` ignora `.js`, `.jsx` y `.tsx`; los proyectos mixtos solo verifican Python.
- **Web (reportado):** `estrategias.requiere_verificador_ejecutable` no se consume; apps HTML/JS/Three.js llegan a `APROBADO` solo con juez LLM y G2-Sec.
- **Multimedia (reportado):** el juez es un modelo de texto que ve `storyboard.json` y metadatos, nunca el medio; `mmx:MiniMax-H3` no es clave de `RUTAS`, así que la familia `minimax` no queda excluida como juez (`app/especiales.py:410-431`).
- **Mejora:** exigir N aserciones que referencien símbolos del producto; pasar el plan al diseñador; cubrir `.js/.tsx`; juez multimodal real o veredicto `INCIERTO` para multimedia.

### B6 · G0 y PII en adjuntos `[It14]`
- **Problema (reportado):** la PII en adjuntos solo marca `contiene_sensibles`, no bloquea. La inyección en adjuntos emite un evento que nadie consume. Un PDF escaneado sin capa de texto da `contiene_sensibles=False`, se envía a OCR remoto de Mistral (`app/turnos.py:129`) y el texto resultante no pasa por los patrones de PII ni de secretos antes de ir a los CLIs. El escaneo L2 va envuelto en `except Exception: pass` (`app/compuertas.py:259`).
- **Mejora:** tratar un documento sin texto extraíble como sensible hasta demostrar lo contrario; pasar el resultado del OCR por DLP.

### B7 · Callejones sin salida
- **Problema (reportado):** `revisar_plan` acepta un plan sin pruebas (`app/contratos.py:151-158`) y `dictaminar` devuelve entonces `INCIERTO` siempre (`app/motor.py:291-297`), sin que `corregir` pueda añadir rutas. Se quema un ciclo completo.
- **Capturas (reportado):** `guardar_captura` ocurre antes de validar (`app/selector.py:248-252`); al reanudar se reproducen las mismas salidas inválidas sin llamar al modelo.
- **Mejora:** G1 debe rechazar el plan sin pruebas; guardar captura solo tras validar.

### B8 · Réplicas y cola
- Arrancar una segunda réplica marca como `interrumpida` una tarea con job `queued` (confirmado; `app/estado.py:138-150`).
- El latido ignora la pérdida del lease: un worker que lo perdió sigue ejecutando (`app/cola.py:492-498`).
- El worker puede morir sin supervisor si falla la escritura dentro de un `except` (`app/cola.py:471-487`).
- El spool local de eventos tiene lock solo intra-proceso y descarta en silencio eventos con `task_id` sintético (`app/almacen/postgres.py:337-406`).
- Sin `OR27_AUDIT_HMAC_KEY` cada máquina genera su propia llave y lo firmado por una réplica aparece corrupto en otra.
- **Mejora:** documentar "nodo único" como la verdad actual, o añadir fencing por `generation` del job.

### B9 · Motor de migraciones `[It14]`
- **Problema (confirmado):** ejecuta todas las migraciones en cada arranque y la tabla de versiones no decide nada; dos procesos a la vez producen `IntegrityError` (`app/almacen/migraciones.py:110-118`). La migración `0006` apunta a `empresas_corridas`, que no existe (la tabla real es `corridas_empresa`), y se registra como aplicada. Quedan `ALTER` fuera del motor (`app/eventos.py:86-90`). `captures.manifest` es `JSONB` en el esquema y `TEXT` en la migración.
- **Mejora:** consultar la versión antes de aplicar, una transacción por migración con lock, corregir `0006`.

---

## Bloque C · Alto · FinOps e invariantes

### C1 · "Cero precios fijos en código" se cumple para tarifas por token, no para topes y umbrales `[It14]`
- **Literales encontrados (reportado, con líneas):**
  - `evaluacion/kaggle_benchmarks_bridge.py:58-61` (`10.0 / 9.5 / 100.0 / 95.0`).
  - `app/gobierno_claves.py:71,114,177,215,344` y `app/api/gobierno.py:31` (`max_daily_usd=15.0` y `3.0`, también en el DDL).
  - `app/minimax_multimodal.py:105` y `app/empresas_corporativo.py:1231,1233` (umbral 20 %, duplicado del catálogo).
  - `app/finops_conciliacion.py:321` (tolerancia 10.0).
  - `app/e2b_integracion.py:338,449,553`, `app/modal_integracion.py:428`, `app/openai_api.py:21`, `app/tavily_integracion.py:500,646`.
  - Unos 17 `.get(..., 1.0)` en `app/finops.py:1783-1894`.
  - Importes dentro de etiquetas y mensajes (`gcp_creditos_100usd`, `"$200.00"`).
- **La prueba AST no los ve (confirmado leyendo `app/verificar_finops.py:34-85`):** solo detecta constantes con ciertos prefijos y diccionarios con ciertas claves. Se le escapan valores por defecto de `.get()` y de parámetros, kwargs, operaciones, nombres en minúscula, strings y DDL.
- **Mejora:** mover esos valores al catálogo y ampliar la prueba a defaults y kwargs con nombre de dinero o cuota.

### C2 · Catálogo sin fecha ni fuente por entrada `[It14]`
- **Problema (reportado):** los 57 modelos y 22 familias heredan una `fecha_vigencia` global y una única URL (la de Vertex, también para precios de Claude, OpenAI o Kimi). La validación de metadatos es opcional (`app/finops.py:143-144`). El tipo de cambio MXN→USD es estático, sin fecha ni fuente; si falta, se usa `1.0` en silencio.

### C3 · Cifras de costo y ahorro infladas
- **Codex (lógica confirmada con caso numérico):** `reasoning_output_tokens` se suma aparte aunque `output_tokens` de Codex ya lo incluye: +30 % de salida en el ejemplo (`app/finops.py:577-593`).
- **E2B (confirmado):** se tarifica además a precio de Cloud Run y se toma el máximo (+36 % en 300 s); ese cómputo se escribe en `gcp_bruto_usd` y contamina la conciliación con BigQuery.
- **Ahorro (confirmado):** no resta el precio mensual de las suscripciones, incluye capas gratuitas y un "equivalente" de Kaggle.
- **`token_source="exact"` con tokens estimados (reportado):** Cohere, Wolfram, Deepgram, Groq y Cerebras.
- **Modelo desconocido:** cae a la primera familia (`gemini`) sin evento (`app/finops.py:251-255`).
- **Mejora:** presentar la cifra como "costo equivalente a precio de lista frente a desembolso" y añadir el costo de las suscripciones para un ahorro neto.

### C4 · Guardas de cuota de terceros `[It14]`
- **Problema (reportado):** nueve conectores (Cerebras, Cohere, E2B, FRED, Groq, NVIDIA NIM, Tavily, Tiingo, Wolfram) cargan todas las filas de la ventana, filtran en Python y, ante cualquier excepción, continúan con uso 0 y `permitido=True`. E2B es bolsa de dinero. Hay además lectura-y-luego-gasto sin reserva: N hilos pasan todos la guarda.
- **Accidente latente (confirmado):** Upstash y Mistral OCR persisten su contador solo porque una constante apunta a `datos/tareas.sqlite` y nunca coincide con la base real.
- **Mejora:** una única función de guarda con `SUM/COUNT` en SQL y fallo cerrado, reutilizada por todos.

### C5 · Aislamiento multi-tenant solo en `/api/tareas`
- **Problema (confirmado con una Virtual Key de `tenant-a`):** `GET /api/finops/resumen?tenant_id=tenant-b`, `/api/finops/showback`, `/api/empresas`, `/api/empresas/corridas` y `/api/memoria-episodica/sesiones` devuelven 200. El preview en `:8766` sirve cualquier `tid` sin credencial. Los conectores de pago no aplican `rpm_limit` ni `max_daily_usd` de la clave (sospecha).
- **Escudo anti-recursión (confirmado):** no hay HMAC; es una variable de entorno y una cabecera voluntaria, y solo cubre `/api/mcp` y `/api/acp`.

---

## Bloque D · Medio · Honestidad funcional de `#empresas`

Estas capas son ~27.500 líneas, un tercio de `app/`.

- **D1 · Votos atribuidos a familias que no votaron (confirmado por el revisor):** `app/empresas_prospectiva.py:1263-1265` publica 0.74/0.71/0.77 como votos de "gemini/claude/grok" aunque ningún modelo respondiera. `app/verificar_iteracion_14.py:709-730` consagra el caso exigiendo `APROBADO`.
- **D2 · Función inexistente (confirmado):** `app/empresas_prospectiva.py:1041` llama a `empresas_academia.buscar_papers_openalex`; la función real es `buscar_obras_openalex`. Un `except Exception: pass` lo oculta y OpenAlex nunca aporta evidencia.
- **D3 · Resultados constantes presentados como análisis (reportado) `[It14]`:** dailies que siempre aprueban (`app/empresas_corporativo.py:1431-1432`); traspaso que siempre acepta; notas, márgenes, LTV/CAC y parámetros Bass literales (`app/empresas_prospectiva.py:1431-1508`); Kill-Gates que leen banderas que nadie activa; señales con `fuerza_evidencia` fija; herramienta primaria "invocada" con `lambda: True` (`app/empresas_gemelas.py:2100-2105`).
- **D4 · Citas "verificadas" sin verificación (reportado) `[It14]`:** no hay regex, checksum ni consulta; "Fuente verificada" es un prefijo fijo (`app/empresas_academia.py:779`). Quedan entradas con pinta de inventadas (certeza alta, sin consulta de red): `app/empresas_ai_engineering.py:69-72`, `app/empresas_stanford_pm.py:50-53`, `app/empresas_corporativo.py:401-404`, `app/empresas_prospectiva.py:532-535`.
- **D5 · Contenido preescrito condicionado, no retirado `[It14]`:** el guion de 224 líneas de `_guion_fiel_1_corintios_13` (`app/empresas_editorial_universal.py:195`) y el cuento del "abuelo Mateo", que además se entrega ante cualquier brief con "muerte" o "duelo" (`app/empresas_libro_editorial.py:222`).
- **D6 · CAN-FD (reportado) `[It14]`:** polinomios, bit inicial, Gray y paridad correctos, pero el CRC se calcula sobre un encuadre propio (`id + 0xFD + len + datos`) sin SOF, IDE, FDF, BRS, ESI ni DLC, sin bits de relleno fijos y sin el stuff-count dentro del CRC. Latencia del gemelo literal (`app/axion_physical_ai.py:576`). Sin contenedor, el controlador queda `ok: None` y la compuerta aprueba (`:773-780`).
- **D7 · Blender (reportado) `[It14]`:** 7 mallas fijas elegidas por regex; el prompt solo parametriza el engrane. Con Blender real el STL auditado sería un cilindro mientras el visor muestra el engrane (no verificado).
- **D8 · Verificaciones afirmadas sin hacerse:** `estado_verificacion: "aprobada_sin_texto_ni_artefactos"` comprobando solo el tamaño (`app/empresas_editorial_universal.py:689`); `synthid_watermark: True` literal (`app/lyria_integracion.py:723-724`); `lufs_objetivo` nunca medido; vídeo 1280×720 anunciado como "2K".
- **D9 · `ejecutar_flujo_corrida` sigue midiendo 959 líneas `[It14]`** (`app/empresas_gemelas.py:2003`); `empresas_taller_comun.py` son 85 líneas.
- **D10 · Reanudación doble (ruta confirmada):** `reanudar` no rechaza el estado `ejecutando` y no exige rol admin; dos ejecuciones escriben sobre el mismo `resultado/`.

---

## Bloque E · Medio y bajo · Operación, frontend y mantenibilidad

**Operación y nube**
- **E1 · Datos y secretos dentro de OneDrive (confirmado):** `datos/` (SQLite WAL de 60 y 128 MB), `tareas/`, la llave HMAC y `.env.local` (DSN de Neon, llaves S3 y un secreto de Neon Realtime) viven en una carpeta sincronizada. Están ignorados por Git, no por OneDrive. Riesgo de bloqueos de `-wal`/`-shm`, copias en conflicto y subida a la nube personal.
- **E2 · Scripts sin control de errores (confirmado):** `detener_or27_cloud.ps1:17-19` imprime "detenida limpiamente" aunque el apagado falle; `iniciar_or27_cloud.ps1:13-19` arranca el servidor aunque Cloud SQL no esté lista.
- **E3 · "$0 en reposo" es inexacto (sospecha en importes):** con `activationPolicy=NEVER` se siguen cobrando disco y copias.
- **E4 · Recolector de previews:** solo se invoca por CLI, no pagina y no borra ramas Neon ni Redis pese a su docstring. Ejecuciones de Cloud Run quedan huérfanas ante un error de red en el sondeo (`app/gcp_ejecucion.py:447`).
- **E5 · Dependencias:** se importan sin declarar `playwright`, `wasmtime`, `e2b`, `e2b_desktop` y `modal`; sin lock ni hashes; el CI instala una lista suelta en vez de `requirements.txt`; la imagen base del runner no está fijada por digest; las rutas PostgreSQL no se ejercitan en CI.
- **E6 · Coste por evento:** cada evento ejecuta 5 DDL, abre conexión y hace `COUNT(*)` bajo un lock global (`app/eventos.py:141-247`).

**Seguridad menor**
- **E7 · Huecos de DLP L1 (confirmado, 0 redacciones):** `github_pat_`, `hf_`, `xoxb-`, `sk_live_`, `ya29.`, IBAN, `glpat-`, `npm_`, `aws_secret_access_key=`, `password=` y teléfonos sin `+`.
- **E8 · SAST evadible (confirmado):** `Function('…')()`, `window['ev'+'al']`, `eval(input())`, `from os import system`, `__import__('os')`; un `SyntaxError` anula el análisis del archivo. Es defensa en profundidad, no frontera, y así debe describirse.
- **E9 · Otros:** el SSE aún acepta `?token=` (`app/server.py:397`); el proxy de preview reenvía `x-or27-admin-token` y `x-or27-virtual-key` al contenedor (`app/gcp_preview.py:617-630`); G2-UI acepta cualquier `/preview/<id>/`, no el `tid` verificado.

**Frontend**
- **E10 · Panel de gobierno con datos falsos (confirmado):** `app/ui.js:2596` llama a `api("mcp")`, que devuelve 405; `:2600-2604` lee `disponibilidad_pct` y `burn_rate_1h`, que el backend no devuelve. Muestra siempre "100 % · Saludable" y "Protegido IAM" cuando la petición falla.
- **E11 · Otros:** historial truncado a 500 eventos; `empresas_ui.js` usa SSE y sondeo de 900 ms a la vez; lista de carriles en cinco sitios y ya divergente; `ui.js` con 2.652 líneas y ~46 globales; sin CSP en la página principal.

**Pruebas**
- **E12 · Hermeticidad:** las suites heredan `os.environ` completo, con credenciales reales. Es la causa del 54/55 de hoy.
- **E13 · Runner:** cuenta 1 test si no encuentra "Ran N tests"; una suite con todo omitido sale verde; sin límite global.
- **E14 · Macro-pruebas:** las de `verificar_iteracion_14.py` tienen 100–200 líneas, así que el primer fallo oculta el resto; dos mezclan aserciones sobre texto de documentación. Ningún JS se ejecuta en pruebas.
- **E15 · Evaluador vivo (diff sin commit de `evaluacion/ejecutar.py`):** una excepción en un hilo no cancela los pendientes y se pierde el informe final; Ctrl+C no cancela y sigue consumiendo inferencia. `evaluacion/gcp_oraculos.py` usa el mismo runner que el sistema evaluado y un timeout de 120 s con oráculos de hasta 116 s. El oráculo `C1.py:8` exige aceptar `Decimal`, que el enunciado no pide.

**Estructura y documentación**
- **E16 · Acoplamiento:** 110 módulos de producción (~67.000 líneas) y 59 de pruebas (~19.400). Sin ciclos de imports a nivel superior, pero con los 181 imports perezosos hay un ciclo de 67 módulos. `server.py` importa 60 módulos. 48 funciones superan las 150 líneas. Hay 82 `except Exception` seguidos de `pass`.
- **E17 · Duplicación:** helpers DPAPI, HTTP y de saneado copiados en 11–15 archivos `*_integracion.py`; tres limitadores RPM casi idénticos.
- **E18 · Código sin llamador:** `compuertas.evaluar_g2`, `evaluar_intervencion_compuerta`, `ENTREGA_PARCHES`, `aplicar_parches_archivos`, `paralelizar_pasos`, `plazo_verificador_asimetrico`; `anthropic_api` y `openai_api` sin llamadores fuera de pruebas; ~1.800 líneas de Azure aún cableadas.
- **E19 · Contradicciones documentales:**
  - Claude "5.6 / Fable 5.2" (`README.md:12`) frente a "5.5" (`MEMORIA_DISENO_OR27.md:15`, `:29`; `app/index.html:429`).
  - "3 carriles" (`MEMORIA_DISENO_OR27.md:31`) frente a 8.
  - `app/mcp_servidor.py:151,811,1023` devuelve "OR27 v6.0" y `:1574` "6.1.0".
  - El diagrama de la sección 2 muestra 2 familias; la cabecera dice 10.
  - `RECORDATORIO_SESION.md` abre con el estado del 14-dic.
  - `evaluacion/README.md` habla de "OR27 4" y oráculos en Azure.
  - README y ADR-001 dicen "100 % Google Cloud"; el defecto real es nodo único local con SQLite.
  - Hay 11 valores de `familia` ruteables (incluye `codebuddy`) frente a 10 declarados.
- **E20 · Documentación difícil de mantener:** `MEMORIA_DISENO_OR27.md` pesa 346 KB con líneas de hasta 2.796 caracteres; 30 `.md` en la raíz, 14 de ellos planes de iteración.

---

## ¿Puede cumplir sus metas?

**Meta 1 · Plataforma personal de ejecución autónoma verificada.**
- **Sí, en el carril Python:** plan con G1, producción, pruebas en contenedor sin red, suite de otra familia, juez de otra familia y veto mecánico; ante la duda cae a `INCIERTO`. Es la parte más sólida del proyecto.
- **Parcialmente fuera de él:** JS/TS, web y multimedia no tienen veto ejecutable equivalente.
- **Frágil en las operaciones de control:** cancelar, reanudar, aprobar un gate y reintentar (B1–B4).
- **Sin medir con modelos reales en v7:** el único dato vivo es de versiones anteriores y apunta a un revisor poco fiable en ambos sentidos. La batería 15×3 en curso es la primera medida real.

**Meta 2 · Evidencia de portafolio "AI Solutions Architect".**
- **Defendible hoy:** separación de modos FinOps, catálogo externo de tarifas, veto de familia, sandbox de contenedor, defensa de navegador (CSRF, rebinding), preview en origen aislado, Virtual Keys con HMAC y rotación.
- **No defendible tal como está escrito:** "auditoría criptográfica inmutable" (A1), "Zero-Trust" y "multi-tenant" (A2, C5), "egress bloqueado" (A3), "cero precios en código auditado por AST" (C1), "Eval Gate" y "0 % FPR" (A6), y el ahorro como cifra neta (C3).
- **Las capas `#empresas` restan más de lo que suman para esta meta:** un entrevistador que abra `empresas_prospectiva.py` encontrará constantes presentadas como análisis.

**Causa de fondo.** La Iteración 14 corrigió lo que sus propias pruebas miran. Varias correcciones existen como código pero no están conectadas (`CLONE_NEWNET`), comparan contra cadenas que nadie emite (`modo_degradado`) o conservan una puerta de compatibilidad que las anula (hash v1). Las pruebas que las acompañan verifican la presencia del mecanismo, no el intento de romperlo.

## Orden sugerido

1. **Hoy, sin tocar arquitectura:** A4 (dos literales), D2 (nombre de función), B4 (código de error), E12 (fijar `vibe_tiene_suscripcion` en la prueba) y confirmar el estado real de la suscripción de Mistral Vibe.
2. **Antes de enseñar el proyecto:** A1, A2, A3 y A5. Cada uno con una prueba que intente romper la garantía.
3. **Subir y validar:** `git push` de los 12 commits y comprobar el CI remoto en Ubuntu y Windows.
4. **Flujos de control:** B1, B2, B3, B7 y B9.
5. **FinOps:** C1, C3 y C4; después C2 y C5.
6. **Evidencia:** A6 y B5, con el resultado completo de la batería viva.
7. **Decisión de alcance sobre `#empresas`:** conservar editorial, audio y software; congelar o podar cockpit, prospectiva y catálogos literales; reescribir la documentación de esas capas como demostración (D1–D10).
8. **De forma continua:** bloque E, empezando por sacar `datos/` y `.env.local` de OneDrive (E1).
