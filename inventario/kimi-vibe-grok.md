# Kimi Code, Mistral Vibe y Grok Build en OR27

Corte local del 13 de diciembre de 2026 · Windows · [Datos para el selector](kimi-vibe-grok.json)

Se consultaron las ayudas de los ejecutables y los metadatos de modelos de la configuración local. La [revisión previa](../Revision_CLI_y_modelos_IA_2026-12-13.md) aporta las respuestas a `HOLA`. La comprobación actual separa la presencia del programa, los modelos listados, el alcance de los permisos y la generación de una respuesta estructurada. Contexto indica tokens de ventana anunciados, que también consumen las instrucciones y el historial. Las modalidades indicadas proceden del catálogo. Falta comprobar el envío de archivos de medios por cada CLI.

## Kimi Code 2.10.0

La configuración selecciona `kimi-code/k3.1-pro` y tiene razonamiento global activo con esfuerzo `max`. Esta selección y el valor declarado por modelo son datos distintos. El límite configurado de intentos internos por paso es 3 y se reservan 50 000 tokens de contexto. No se encontró selector de esfuerzo, precio, turnos ni tiempo por llamada en `kimi --help`.

| Alias con prefijo `kimi-code/` | Nombre mostrado | Contexto | Esfuerzos | Predeterminado del modelo |
| --- | --- | ---: | --- | --- |
| `kimi-for-coding` | K2.8 Preview | 1 048 576 | low, high, max | max |
| `kimi-for-coding-highspeed` | K2.7 Code Highspeed | 262 144 | Sin lista | Sin dato |
| `k3` | K3 | 1 048 576 | low, high, max | max |
| `k3-256k` | K3-256k | 262 144 | low, high, max | max |
| `k3.1-pro` | K3.1 Pro | 1 048 576 | low, high, max | high |
| `k3.1-pro-highspeed` | K3.1 Pro Highspeed | 1 048 576 | low, high, max | high |

El catálogo avisa del retiro de las dos opciones K3 el 18 de diciembre y marca un consumo doble para K3.1 Pro Highspeed. Los seis modelos declaran razonamiento permanente, herramientas, imagen y vídeo de entrada. Todos excepto K2.7 Code Highspeed declaran carga dinámica de herramientas. No hay evidencia aquí de audio nativo ni de generación de archivos multimedia. Los alias genéricos apuntan a dos generaciones distintas, por lo que conviene registrar el nombre resuelto y la fecha.

- `kimi provider list` consulta proveedores. `kimi doctor` revisa configuración. `kimi acp` ofrece JSON-RPC por entrada y salida estándar. `kimi session list`, `-S ID`, `-c`, `fork` y `export` gestionan sesiones. Un proceso nuevo conserva su propia sesión. En OR27 cada llamada debe ser independiente.
- `-p` recibe el texto como argumento obligatorio. Considerar el límite de longitud de la línea de comandos de Windows al enviar entregas extensas. `--output-format text` puede añadir viñetas. Con `stream-json`, interpretar cada línea completa, buscar el último mensaje de `role=assistant` con contenido y sin `tool_calls`, y separar `session.resume_hint`. Validar el texto final si se requiere JSON. Las salidas documentadas son 0 para éxito, 1 para error y 4 para sesión ocupada. [Modo de impresión y sesiones](https://moonshotai.github.io/kimi-code/en/reference/kimi-command)
- `-p` admite acciones automáticas e impide combinarlo con `--plan`, `--auto` o `--yolo`. Admite perfil de agente Markdown mediante `--agent-file` en sesiones nuevas y selección de habilidades mediante `--skills-dir`. Se pueden controlar lectura, búsqueda, edición, shell, red y delegación desde el perfil. [Perfiles de agentes](https://moonshotai.github.io/kimi-code/en/customization/agents.html) y [herramientas](https://moonshotai.github.io/kimi-code/en/reference/tools.html).
- Para limitar la llamada a texto, el perfil temporal usado en la prueba incluye los siguientes metadatos. En la configuración global `tools.enabled = []` tiene semántica distinta y deja las herramientas sin restringir. [Configuración global](https://moonshotai.github.io/kimi-code/en/configuration/config-files)

```markdown
---
name: or27-check
description: Format requested text
tools: []
subagents: []
---
Return precisely the requested text. No tools.
```

```powershell
kimi -m kimi-code/k3.1-pro --agent-file agente.md --skills-dir . --output-format stream-json -p 'Respond with only valid JSON object containing key ok set to true. No tools or explanation.'
```

En perfil temporal sin herramientas, kimi-code/k3.1-pro superó 55 s en el primer intento. El segundo terminó en 61.89 s con código 0 y contenido JSON válido en el mensaje del asistente. -p requiere argumento y -p - trató el guion como texto literal. El flujo incluyó versión, respuesta con `{"ok":true}` y sugerencia de reanudación. El perfil y la carpeta de trabajo fueron temporales. La cuota de la cuenta y el precio efectivo no se determinaron.

Se intentó enviar el texto por entrada estándar. Sin argumento, `-p` devolvió código 1. Con `-p -` el asistente devolvió el guion. La vía ACP comunica JSON-RPC por entrada y salida estándar y requiere un cliente propio. El archivo de configuración MCP del usuario se comparte entre proyectos y se combina con el del proyecto de confianza. Este último puede reemplazar campos de un servidor del mismo nombre. La inspección no detectó `mcp.json` en el directorio de configuración de Kimi ni en la carpeta de proyecto de OR27. El perfil acota las herramientas que recibe el modelo. La inicialización de servidores que puedan configurarse después es independiente de esa lista. [Reglas de MCP](https://moonshotai.github.io/kimi-code/en/customization/mcp)

## Mistral Vibe 3.2.3

El archivo local de preferencias solo define el tema. Los datos técnicos provienen del catálogo cacheado. Todos los registros declaran chat, llamadas a funciones y temperatura 1.0. Los cuatro primeros indican compactación automática a los 400 000 tokens. Los dos últimos fueron rechazados como desconocidos en el [inventario previo](../Revision_CLI_y_modelos_IA_2026-12-13.md).

| ID exacto | Alias registrados | Contexto | Valores de razonamiento | Visión declarada |
| --- | --- | ---: | --- | --- |
| `mistral-large-4-0` | mistral-large-4 | 1 048 576 | low, medium, high | Sí |
| `zai-glm-5-3` | glm-5-3, zai-glm-5, zai-glm-latest | 1 048 576 | low, high, max | No |
| `zai-glm-5-3-flash` | Ninguno adicional | 1 048 576 | low, high, max | Sí |
| `deepseek-v4-1-flash-1017` | Ninguno adicional | 1 048 576 | none, low, high, max | Sí |
| `mistral-medium-latest` | mistral-medium, mistral-medium-3.5, mistral-vibe-cli-latest | 262 144 | none, high | Sí |
| `zai-glm-5-3-flash-vibe-free` | zai-glm-5-3-flash | 262 144 | low, high, max | Sí |

La colisión entre el alias de la última fila y el ID de la tercera impide deducir el precio del nombre. El catálogo marca Mistral Large 4 como recomendado. Para inferencia nueva se pueden indicar `--model` y `--thinking`. Los valores aceptados por el analizador de argumentos pueden superar los admitidos por el modelo concreto.

- `-p` admite texto o entrada estándar y `--prompt-file` admite un archivo. El modo `--output text` devuelve la respuesta. `--output json` devuelve una lista de mensajes y `streaming` emite un mensaje JSON por línea. Extraer el último contenido de asistente válido y validar el contenido solicitado. `--output-dir` exporta un diario y el archivo `export.json` con configuración efectiva, resultado, motivo de parada, uso y coste. Extraer métricas puntuales antes de exponerlas al usuario.
- `--max-turns`, `--max-tokens`, `--max-price` y `--time-limit` acotan la ejecución. Los precios ausentes pueden contarse como cero. El proceso termina con 0 si acabó, 1 ante un fallo inicial, 2 por API o ejecución y 3 si se detuvo antes de terminar. [Modo programático y límites](https://docs.mistral.ai/vibe/code/cli/work-with-cli)
- `--approval-policy ask` deniega las peticiones que requerirían respuesta humana en modo desatendido. `--enabled-tools` restringe la lista y `--disabled-tools` aplica exclusiones posteriores con nombres, patrones o expresiones regulares. Los perfiles admiten MCP, conectores y herramientas de archivos o terminal. Usar un directorio vacío, sin `--trust` ni contexto adicional. `--workdir`, `--session-id`, `--resume` y `--continue` determinan ámbito e historial. `vibe config schema` describe el archivo TOML. [Permisos](https://docs.mistral.ai/vibe/code/safety-approvals-permissions) y [referencia de configuración](https://docs.mistral.ai/vibe/code/cli/configuration-reference).

```powershell
'Respond with only valid JSON object containing key ok set to true. No tools or explanation.' | vibe -p --model zai-glm-5-3-flash --thinking low --disabled-tools '*' --approval-policy ask --max-turns 1 --time-limit 120 --output json
```

zai-glm-5-3-flash sin herramientas terminó con código 3 con límite de 40 s. Con esfuerzo low y límite de 120 s terminó en 91.08 s con código 0 y una lista JSON de dos mensajes. Otra prueba low de 45.02 s devolvió la ruta y el contenido exactos con tildes dentro de content, una lista de bloques text. Sin imposición nativa de esquema. Las tres sondas usaron entrada estándar y directorio temporal. El primer intento dejó el razonamiento en el valor predeterminado. No se puede atribuir la duración solo al modelo.

La última comprobación pidió un objeto con `ruta` igual a `prueba.txt` y `contenido` igual a `Diseño ágil`. Se verificó el texto devuelto. El primer lector de prueba intentó decodificar `content` como cadena y falló porque Vibe entregó una lista de bloques. La salida tenía tres elementos, uno sin `role`. Para usar esta ruta como alternativa de texto, localizar en orden inverso el último asistente, concatenar sus bloques de tipo `text` y validar el JSON y los campos después. La forma observada se procesa así.

```python
mensajes = json.loads(stdout)
ultimo = next(m for m in reversed(mensajes) if m.get("role") == "assistant")
texto = "".join(b["text"] for b in ultimo["content"] if b.get("type") == "text")
datos = json.loads(texto)
assert datos == {"ruta": "prueba.txt", "contenido": "Diseño ágil"}
```

OR27 registra `zai-glm-5-3-flash` en esfuerzo `low` como alternativa de la familia GLM. El identificador `json_validado` exige al orquestador comprobar cada resultado. La prueba mostró que puede producir el objeto pedido y la ayuda local no ofreció garantía de esquema nativo. Si no hay mensaje de asistente válido o el contenido incumple el contrato, el intento debe registrarse como fallido.

## Grok Build 1.0.112 estable

`grok models` confirmó sesión iniciada y devolvió los cuatro identificadores. El catálogo local indica 256 000 tokens por defecto y una opción de 500 000 para los cuatro. La compactación automática figura al 80 %. La ayuda de esta versión no anuncia un selector para esa segunda ventana. No se encontró cantidad máxima de salida confirmada. Todos declaran búsqueda en el servicio.

| Modelo | Esfuerzos en el catálogo | Predeterminado |
| --- | --- | --- |
| `grok-4.7` | low, medium, high, xhigh | high, modelo por defecto |
| `grok-4.7-build-fast` | low, medium, high, xhigh | high |
| `grok-4.6` | low, medium, high, xhigh | high |
| `grok-4.5` | low, medium, high | high |

- `-p` o `--single` envía una petición. `--prompt-file` lee un archivo y `--prompt-json` admite bloques. La disponibilidad de imagen, vídeo o audio no se comprobó por esta vía. `--model` selecciona el ID y `--reasoning-effort` o `--effort` determina esfuerzo. `--max-turns` limita los turnos. Aplicar tiempo máximo desde el proceso que lo invoca. La ayuda no enumera un límite monetario.
- `--output-format` admite `plain`, `json`, `streaming-json`, `streaming-messages-json` y `stream-json`. En JSON el protocolo documenta `text`, `stopReason`, `usage`, `modelUsage` y `total_cost_usd` cuando están disponibles. Comprobar motivo de parada y uso incompleto. `--json-schema` controla la respuesta estructurada. En la variante de mensajes el evento final ofrece `structured_output` cuando hay esquema. Los códigos de salida descritos son 0, 1, 130 y 143 para finalización, error, interrupción y terminación respectivamente. [Ejecución y protocolo de Grok](https://github.com/xai-org/grok-build/blob/main/crates/codegen/xai-grok-pager/docs/user-guide/14-headless-mode.md)
- `--cwd`, `--session-id`, `--resume`, `--fork-session`, `--no-memory` y `--worktree` controlan carpeta, sesión y memoria. `grok agent` expone transportes stdio o WebSocket. `--permission-mode`, `--allow`, `--deny`, `--tools`, `--disallowed-tools`, `--sandbox`, `--disable-web-search` y `--no-subagents` cubren permisos y herramientas. Las reglas autorizan o deniegan llamadas. Los filtros cambian las herramientas expuestas. El catálogo de herramientas tras filtrar conserva metaherramientas MCP según la [guía del fabricante](https://github.com/xai-org/grok-build/blob/main/crates/codegen/xai-grok-pager/docs/user-guide/14-headless-mode.md#tool-filtering).
- `grok usage --json` terminó con código 1. La ayuda indica que la consulta de cuota requiere el servicio en segundo plano. La cuota vigente queda desconocida. `grok usage ID` permite consultar una sesión determinada. El antecedente de unos USD 0.07 para cuatro saludos era una estimación conjunta. No se repitió la inferencia porque la ayuda y los filtros documentados no establecen ausencia total de herramientas para este perfil.
