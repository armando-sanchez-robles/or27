# Claude Code y Qwen Code en OR27

Corte local del 13 de diciembre de 2026, Windows. Se inspeccionaron los lanzadores, la ayuda, los campos de modelo y capacidades de los perfiles activos y el estado de la sesión cuando el CLI lo permite. Se usaron carpetas temporales vacías y una solicitud sin datos del proyecto para devolver dos campos, ruta y contenido, incluyendo la palabra «Diseño». No se habilitaron herramientas de trabajo. El esquema temporal fue el único archivo visible en los directorios de las pruebas satisfactorias. [Datos por modelo y perfiles de selección](claude-qwen.json).

## Claude Code 2.1.332

Instalación de npm. En Windows su lanzador llama a `@anthropic-ai/claude-code/bin/claude.exe`. La sesión de Claude.ai devolvió autenticación de primera parte y Max 5x. La configuración activa elige Opus por defecto. Los perfiles alternativos de disco y complementos instalados no implican acceso efectivo. El modo mínimo `--bare` omite OAuth de Claude.ai según la ayuda, por eso se utilizó `--safe-mode`.

| Alias probado | Identificador observado | Esquema y acento | USD de lista de esta consulta |
|---|---|---|---:|
| haiku | claude-haiku-5-5 | Correctos | 0.0007674 |
| sonnet | claude-sonnet-5-5 | Correctos | 0.012052 |
| opus | claude-opus-5-5 | Correctos | 0.024664 |
| fable | claude-fable-5-2 | Correctos | 0.071056 |

Los cuatro informaron contexto de 1 000 000 y máximo de salida de 128 000 tokens. Cada validación usó dos turnos. El precio incluye efectos de la caché y contexto inicial. No mide el cargo de la suscripción ni permite saber la cuota restante. Usar `modelUsage` para distinguir el alias del modelo real. La ayuda ofrece `--effort low|medium|high|xhigh|max` y `--fallback-model`. No se han validado todas las parejas de modelo y esfuerzo. Las pruebas usaron el esfuerzo predeterminado. Fable y Opus quedan en reserva para selección explícita.

- La entrada llega por stdin UTF-8 con `-p`. La salida admite texto, JSON final o eventos `stream-json`. Con `--json-schema` como argumento JSON y `--output-format json`, se encontró un objeto con `type=result`, `subtype=success`, `is_error=false` y `structured_output`. El campo `result` también contenía JSON serializado. Se midió `total_cost_usd` y se puede consultar `usage`.
- El perfil probado usa `--safe-mode --tools "" --strict-mcp-config --permission-prompts none --no-session-persistence`. El argumento vacío debe llegar como tal. La herramienta interna de salida estructurada sí funciona. Las políticas administradas pueden seguir aplicando. El modo de impresión omite el diálogo de confianza del proyecto.
- Para otros usos existen listas de herramientas, modos de permisos, `--restricted`, `--add-dir`, agentes, sesiones, reanudación, trabajo en segundo plano, complementos y MCP. La CLI ofrece `--max-budget-usd` en modo impresión. No se ensayó el cobro ni se dio acceso a escritura, terminal o navegador. Las opciones de archivos o integración con Chrome no demuestran procesamiento directo de audio o creación de imágenes.

[Referencia del CLI](https://code.claude.com/docs/en/cli-reference) y [configuración de modelos](https://code.claude.com/docs/en/model-config).

## Qwen Code 0.30.0

Lanzador de npm con Node y `@qwen-code/qwen-code/cli-entry.js`. El perfil seleccionado utiliza el protocolo compatible con OpenAI y modelo predeterminado `qwen3.8-max`. Se encontraron dos grupos de rutas con 13 entradas y 12 identificadores. El registro general de modelos en caché contiene muchas entradas adicionales y por sí solo no confirma su contratación.

| Perfil local | Contexto declarado | Entradas adicionales declaradas | Pensamiento configurado |
|---|---:|---|---|
| qwen3.8-max y qwen3.8-flash | 1 000 000 | imagen y video | low, medium, xhigh (predeterminado) |
| qwen4-max | 1 000 000 | imagen y video | low, high (predeterminado), xhigh |
| qwen3.7-plus, ruta 1 | 1 000 000 | imagen y video | activado, conmutador |
| deepseek-v4-pro-0813 | 1 000 000 | sin declarar | low, high (predeterminado), max |
| deepseek-v4.1-flash | 1 000 000 | imagen | low, high (predeterminado), max |
| glm-5.3 | 1 000 000 | sin declarar | activado |
| qwen3.5-plus y qwen3.6-plus | 1 000 000 | imagen y video | activado, conmutador |
| qwen3.7-plus, ruta 2 | 1 000 000 | sin declarar | activado, conmutador |
| glm-5 | 202 752 | sin declarar | activado |
| kimi-k2.5 | 262 144 | imagen y video | activado, conmutador |
| MiniMax-M2.5 | 196 608 | sin declarar | activado |

Las modalidades son metadatos locales de entrada. La prueba fue textual. El nombre duplicado de 3.7 no permite atribuir una respuesta a ambas configuraciones. Las cinco rutas con HTTP 401 del [inventario previo](../Revision_CLI_y_modelos_IA_2026-12-13.md) siguen excluidas. No se copiaron secretos ni se alteró la autenticación.

- stdin se acepta en modo no interactivo. `-p` aparece como obsoleto en la ayuda local. Las entradas admiten texto y eventos, las salidas texto, JSON o eventos. `--json-schema @archivo` registra la herramienta sintética `structured_output`, exenta de `--max-tool-calls 0`. Hay que leer el último evento de tipo resultado del arreglo JSON y su `structured_result`. Los mensajes intermedios y el aviso de modo seguro en stderr no son el entregable.
- Perfil probado con `--safe-mode --approval-mode default --chat-recording=false --max-tool-calls 0 --max-session-turns 2 --max-wall-time 80 --output-format json`, esquema y una instrucción de sistema que solo pide datos. El límite de tiempo puede ampliarse para documentos. El presupuesto cero aborta si intenta herramientas ordinarias. En la versión anterior, `plan` y la instrucción de crear archivos suscitaron llamadas que excedían ese límite. No es necesario autorizar la terminal para generar el contenido de un documento.
- En otros perfiles existen `--bare`, modos plan, default, auto-edit, auto y yolo, aislamiento configurable, listas de herramientas, MCP, extensiones, sesiones, reanudación, límite de profundidad y un mecanismo de alternativas para saturación. No se ensayó el aislamiento del sistema operativo ni se habilitaron aprobaciones automáticas. El costo monetario de las pruebas no fue informado.

[Contrato de salida estructurada](https://github.com/QwenLM/qwen-code/blob/main/docs/users/features/structured-output.md) y [configuración de proveedores](https://github.com/QwenLM/qwen-code/blob/main/docs/users/configuration/model-providers.md). El catálogo JSON contiguo registra las pruebas por modelo. Una prueba breve de transporte no acredita la calidad de documentos extensos.
