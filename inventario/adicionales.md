# CLI y motores adicionales de IA

Revisión local del 13 de diciembre de 2026. [Datos de los diez registros](adicionales.json). Se consultaron los lanzadores de Windows, los paquetes instalados, la ayuda de los comandos, los campos de selección de modelo y los estados de sesión indicados. Esta revisión no hizo solicitudes de generación con estas herramientas. Las versiones de los clientes npm corresponden al paquete instalado. El binario efectivo de Codex además confirmó su versión.

La lista reúne 65 nombres de modelos y alias en seis clientes. Un mismo modelo puede estar en varios proveedores. Las entradas ocultas, los valores predeterminados y las opciones declaradas se conservan como referencia. Para activar una combinación en OR27 hace falta probar que la cuenta la admite, que se puede controlar el uso de herramientas y que la respuesta cumple el formato esperado.

| Herramienta | Versión | Evidencia observada | Uso potencial |
|---|---|---|---|
| Codex | 0.177.4 | Sesión activa, 9 entradas visibles y 4 ocultas en caché | Revisión de código y generación estructurada |
| MiniMax | 1.0.19 | Cliente presente, sin sesión autenticada | Texto, imagen, visión, voz, música, video |
| OpenCode | 1.19.3 | Dos modelos configurados | Código y archivos adjuntos |
| Z.ai de Guizmo | 0.3.5 | Un modelo configurado, ayuda sin respuesta a tiempo | Código y texto |
| GitHub Copilot | 1.0.5 | 18 opciones en la ayuda | Código, búsquedas y edición |
| Tencent CodeBuddy Code | 2.133.1 | 15 opciones, incluido un alias predeterminado | Texto estructurado y código |
| OpenClaw | 2026.1.30 | Paquete instalado, ayuda sin respuesta a tiempo | Pasarela de agentes |
| Muse | Sin verificar | Lanzador a WSL Ubuntu | Pendiente de identificación |
| LangGraph CLI | 0.5.1 | Entorno virtual, ayuda válida con UTF-8 | Ejecución de grafos |
| Ollama | Sin verificar | Directorio de usuario, sin motor detectado | Modelos locales si se habilita el motor |

## OpenAI Codex

La selección local es `gpt-6.3-astra` con esfuerzo `low`. La ayuda de `codex exec` y el catálogo guardado en `models_cache.json` describen las siguientes variantes. Las ventanas son valores nominales en tokens. El contexto efectivo disponible para la tarea también depende del sistema y de las herramientas.

| Modelo visible | Ventana | Entradas del modelo | Esfuerzo predeterminado del catálogo | Niveles |
|---|---:|---|---|---|
| `gpt-6.3-astra` | 272000 | texto, imagen, audio declarado por modelo | medium | low, medium, high, xhigh, max, ultra, persistent |
| `gpt-6.2-sol` | 500000 | texto, imagen | low | low, medium, high, xhigh, max, ultra |
| `gpt-6.2-astra` | 272000 | texto, imagen | low | low, medium, high, xhigh, max, ultra |
| `gpt-6.1-terra` | 500000 | texto, imagen | low | low, medium, high, xhigh, max, ultra |
| `gpt-6.1-sol` | 500000 | texto, imagen | low | low, medium, high, xhigh, max, ultra |
| `gpt-6-astra` | 272000 | texto, imagen | medium | low, medium, high, xhigh, max, ultra |
| `gpt-6-sol` | 272000 | texto, imagen | medium | low, medium, high, xhigh, max, ultra |
| `gpt-6-luna` | 272000 | texto, imagen | medium | low, medium, high, xhigh, max |
| `gpt-5.6-luna` | 272000 | texto, imagen | medium | low, medium, high, xhigh, max |

Las entradas `gpt-reserve`, `gpt-5.6-sol`, `gpt-5.6-terra` y `codex-auto-review` tienen visibilidad oculta. Se excluyen de las candidatas. El indicador de audio de Astra en caché no acredita una interfaz para adjuntar sonido en `exec`. La opción observada para adjuntos es `-i/--image`.

- `codex exec -` admite la instrucción por stdin. La combinación `--json` y `-o <archivo>` separa el registro de eventos JSONL del mensaje final. `--output-schema <archivo>` configura el esquema de la respuesta final. La ayuda lo excluye del subcomando de revisión.
- `-C` establece el directorio de la tarea. `--skip-git-repo-check` permite directorios sin repositorio como las carpetas creadas por OR27. `--ephemeral` evita persistir la sesión. `--ignore-user-config` omite el archivo principal del usuario y conserva el mecanismo de autenticación. La opción `--trust` persiste incluso en ejecución efímera.
- `-s read-only` limita escrituras de comandos y permite lecturas. `workspace-write` amplía los permisos al área de trabajo. Para un contrato que requiera cero herramientas habría que confirmar controles adicionales. El CLI admite MCP, búsqueda, perfiles con `-p`, agentes y sesiones mediante `resume` o `fork`. La opción `-p` selecciona un perfil, a diferencia del modo de impresión de otros clientes.
- `--oss --local-provider` admite los identificadores `lmstudio` y `ollama`. Ninguno de los dos motores quedó acreditado como disponible. La ayuda de `exec` no mostró un límite monetario o de duración. OR27 tendría que limitar el tiempo de ejecución y validar el evento final.
- Evidencia local obtenida con `codex --version`, `codex --help`, `codex exec --help` y el estado resumido de `codex login status`. Se omitieron identificadores de cuenta y datos de acceso.

## MiniMax, cliente mmx

`mmx auth status --output json --non-interactive` terminó con código 0 y devolvió `authenticated=false`. El cliente está configurado para la región global. Las funciones siguientes proceden de la ayuda local. Quedan sin confirmar las cuotas, los planes necesarios y la generación efectiva.

| Recurso | Modelos u opciones y contrato de entrada/salida |
|---|---|
| `text chat` | `MiniMax-M3` predeterminado. Admite `--messages-file -` para una lista JSON por stdin, `--model`, `--system` y `--stream`. |
| `image generate` | `image-01` e `image-01-live`. Entrada `--prompt`, referencia `--subject-ref`, semilla y número de imágenes. `--out` sirve para una imagen y `--out-dir` para varias. La respuesta admite URL o base64. Las dimensiones personalizadas de `image-01` deben estar entre 512 y 2048 y ser múltiplos de ocho. |
| `vision describe` | Acepta una ruta local o URL con `--image`, un identificador de archivo con `--file-id` y una pregunta con `--prompt`. La ayuda denomina al modelo MiniMax VLM y omite su identificador preciso. |
| `speech synthesize` | `speech-2.8-hd` predeterminado. Lee `--text-file -`, selecciona `--voice` y admite MP3, PCM, FLAC, WAV, PCMU y Opus. La salida predeterminada es MP3 mono a 32 kHz y 128 kbps. |
| `music generate` | `music-3.0`, `music-2.6`, `music-2.6-free`, `music-2.5+`, `music-2.5`. Puede leer letras por stdin, seleccionar instrumental o generar letras. Formatos MP3, WAV y PCM. Las URL caducan en 24 horas según la ayuda. |
| `video generate` | `MiniMax-H3` admite referencias multimedia, con audio asociado a imagen o video, y una duración de 4 a 15 segundos. También declara `MiniMax-Hailuo-2.3`, `MiniMax-Hailuo-2.3-Fast`, `Hailuo-02` y `S2V-01`. La ayuda de las dos últimas muestra nombres abreviados. `--async` o `--no-wait` devuelve un identificador que se debe conservar hasta consultar estado y descarga. |

Las opciones comunes incluyen `--non-interactive`, `--output json`, `--quiet`, `--no-color`, `--dry-run` y `--timeout` en segundos con valor predeterminado de 300. También aparecen `search query`, `quota show` y `file`. La voz generada y el audio de referencia para video no acreditan reconocimiento o transcripción de voz. Una futura integración deberá validar el tipo de archivo real, su tamaño y la descarga en la carpeta de la tarea.

## OpenCode

`opencode run --help` respondió correctamente. Se observaron `zai-coding-plan/glm-5.2` en `model` y `zai-coding-plan/glm-4.7` en `small_model`. El comando `opencode models [provider]` permite consultar un catálogo por proveedor. Los permisos y la disponibilidad de los modelos configurados siguen sin probarse.

- `run` acepta un mensaje, `-m proveedor/modelo`, `--variant` según el proveedor, `--agent`, adjuntos `-f` y directorio `--dir`. `--format json` emite eventos y requiere detectar el fin de la respuesta.
- `--pure` omite plugins externos. La política para herramientas integradas debe comprobarse por separado. `--auto` aprueba permisos que no estén denegados explícitamente.
- `--session`, `--continue` y `--fork` permiten usar el historial. `--attach` conecta a un servidor existente. Conviene separar la identificación de la tarea de la sesión del proveedor.

## GitHub Copilot

La ayuda instalada de `copilot --help --no-auto-update` presentó estas opciones de modelo. El acceso puede variar según la cuenta.

`claude-sonnet-4.6`, `claude-sonnet-4.5`, `claude-haiku-4.5`, `claude-opus-4.6`, `claude-opus-4.6-fast`, `claude-opus-4.5`, `claude-sonnet-4`, `gemini-3-pro-preview`, `gpt-5.4`, `gpt-5.3-codex`, `gpt-5.2-codex`, `gpt-5.2`, `gpt-5.1-codex-max`, `gpt-5.1-codex`, `gpt-5.1`, `gpt-5.1-codex-mini`, `gpt-5-mini`, `gpt-4.1`.

- `-p/--prompt` permite una petición sin interacción. `--output-format json` emite JSONL. `--silent` elimina las estadísticas y `--stream` controla la transmisión.
- `--reasoning-effort` admite `low`, `medium`, `high` y `xhigh` en el cliente. Falta determinar qué niveles admite cada modelo.
- `--available-tools` y `--excluded-tools` controlan la visibilidad. `--allow-tool` y `--deny-tool` controlan permisos. `--no-ask-user`, `--no-custom-instructions` y `--no-auto-update` reducen la interacción y la personalización. Se observó soporte para GitHub MCP, agente personalizado, reanudación y límite de continuaciones en modo autopilot.

## Tencent CodeBuddy Code

Los lanzadores `codebuddy`, `codebuddy-code` y `cbc` comparten el mismo paquete. La ayuda instalada muestra estas selecciones.

`default-model`, `gemini-3.1-pro`, `gemini-3.0-flash`, `gemini-3.5-flash`, `gemini-2.5-pro`, `gemini-2.5-flash`, `gemini-3.1-flash-lite`, `gpt-5.5`, `gpt-5.4`, `gpt-5.3-codex`, `gpt-5.1-codex`, `gpt-5.1-codex-mini`, `deepseek-v3-2-volc`, `glm-5.0`, `kimi-k2.5`.

- `-p/--print` termina tras responder. `--output-format json` emite un resultado único y `stream-json` emite eventos. La entrada puede ser texto o `stream-json`. Existe `--json-schema` para salida estructurada y `--acp` para sesiones por protocolo.
- `--tools ""` desactiva herramientas integradas según la ayuda. `--strict-mcp-config` limita los servidores MCP a los configurados para la llamada. En Windows se debe comprobar que el lanzador preserve el argumento vacío.
- Se ofrecen modos de permisos `default`, `plan`, `dontAsk`, `acceptEdits`, `auto` y `bypassPermissions`. `--max-turns` limita turnos. `--no-session-persistence` evita guardar la sesión. `--fallback-model` cubre sobrecarga del modelo inicial. Para medir calidad por modelo sería necesario registrar cuál respondió.
- Los selectores `--text-to-image-model` y `--image-to-image-model` declaran generación y edición de imágenes. La ayuda revisada no identifica los modelos de imagen ni verifica su acceso.

## Z.ai de Guizmo

El paquete comunitario `@guizmo-ai/zai-cli` tiene seleccionado `glm-4.6`. Su README instalado enumera también `glm-4.5` y `glm-4.5-air`, con contexto anunciado de 200 000 para GLM 4.6 y 128 000 para GLM 4.5. Describen `-p/--prompt`, `-m/--model`, `--no-color` y `--max-tool-rounds` con 400 rondas por defecto. La consulta de ayuda no concluyó dentro del límite de la prueba. Quedan sin validar el formato, los permisos y si admite cero rondas.

## OpenClaw, Muse y motores locales

- OpenClaw incluye una pasarela de agentes. La documentación del paquete en `docs/cli/agent.md` y `docs/cli/models.md` detalla `agent --message`, modo integrado con `--local`, sesiones y selección de agente. `models status --json` informa de selección y alternativas. `--probe` realiza llamadas reales. Las consultas de ayuda de `agent` y `models` superaron el tiempo permitido y sus procesos secundarios siguieron activos hasta cerrarlos. Conviene aplicar límites al árbol de procesos completo. No se observó `openclaw.json` en la ubicación estándar.
- `muse.cmd` reenvía a Ubuntu en WSL. La ayuda excedió el tiempo disponible. El lanzador no confirma si el programa de destino funciona ni si ofrece un modelo de IA.
- Ollama no se encontró en PATH ni en los directorios estándar revisados. Existe una carpeta de usuario sin manifiestos de modelos en la ruta local habitual. Tampoco apareció el comando `lms` para LM Studio. No se consultaron servidores remotos ni se inició un motor.
- En el entorno virtual `langchain-suite` se confirmaron LangGraph CLI 0.5.1, LangGraph 1.3.3, LangChain 1.6.0, Deep Agents 0.7.49, langchain-ollama 1.2.0 y MCP 2.3.0. `langgraph --help` falló con la codificación cp1252 y funcionó con `PYTHONUTF8=1`. Incluye `validate`, `dev`, `up`, `dockerfile`, `build` y `deploy`. Corresponde a infraestructura de ejecución. Cada proveedor requiere su propio acceso.

