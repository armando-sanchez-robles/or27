# Revisión de herramientas y modelos de IA

Fecha de revisión: 13 de diciembre de 2026  
Equipo: laptop con Windows, usuario arman

Los resultados reflejan las pruebas realizadas durante esta revisión. Una respuesta correcta a una pregunta sencilla confirma que la opción respondió en ese momento; no garantiza disponibilidad futura, cuota suficiente ni el desempeño en tareas complejas.

## LangChain para Python

Se creó el entorno `C:\Users\arman\langchain-suite\.venv` con Python 3.13. Se instalaron LangChain, LangGraph, LangSmith, Deep Agents, LangGraph CLI y las integraciones de OpenAI, Anthropic, Google Gemini y Ollama. Las importaciones principales y la compatibilidad de las dependencias se verificaron correctamente.

Versiones principales instaladas: LangChain 1.6.0, LangGraph 1.3.3, LangSmith 0.16.12, Deep Agents 0.7.49 y LangGraph CLI 0.5.1. Estas bibliotecas necesitan las credenciales o servicios correspondientes para usar modelos; su instalación no validó acceso a cada proveedor.

Activación en PowerShell:

```powershell
& "$env:USERPROFILE\langchain-suite\.venv\Scripts\Activate.ps1"
```

## Antigravity CLI

Se instaló Antigravity CLI 1.5.30, que coincidía con la última versión disponible al comprobarla. Se enviaron consultas solicitando responder `HOLA` a las 20 opciones que mostró `agy models`. Todas respondieron correctamente.

| Modelo u opción | Niveles probados | Resultado |
|---|---|---|
| Gemini 4 Neon | Low, Medium, High, XHigh | Correcto |
| Gemini 4 Carbon | Low, Medium, High | Correcto |
| Gemini 4 Hydrogen | Low, Medium, High, XHigh | Correcto |
| Claude Opus 5.5 | Low, Medium, High | Correcto |
| Claude Sonnet 5.5 | Low, Medium, High | Correcto |
| Orchestrator | Neon, Carbon, Argon | Correcto |

La prueba sencilla de Orchestrator no confirma que se hayan utilizado tanto el planificador como el ejecutor.

Para consultar el catálogo de la cuenta:

```powershell
agy models
```

## Qwen Code CLI

La versión instalada 0.30.0 coincidía con la última publicada al revisarla. Se probaron los 12 identificadores distintos configurados. Siete respondieron `HOLA` correctamente:

- `qwen3.8-max`
- `qwen4-max`
- `qwen3.7-plus`
- `qwen3.8-flash`
- `deepseek-v4-pro-0813`
- `deepseek-v4.1-flash`
- `glm-5.3`

Los siguientes cinco devolvieron error 401, con el mensaje de token inválido o vencido:

- `qwen3.5-plus`
- `qwen3.6-plus`
- `glm-5`
- `kimi-k2.5`
- `MiniMax-M2.5`

La disponibilidad de estos cinco quedó sin confirmar. Es necesario revisar o renovar la credencial del proveedor configurado y repetir la prueba.

## Grok CLI

La instalación pasó de la versión 1.0.70 a la versión estable 1.0.112 mediante actualización automática; el comprobador del CLI confirmó que estaba al día. Después del inicio de sesión se probaron los cuatro modelos listados y todos respondieron `HOLA` correctamente:

- `grok-4.7`
- `grok-4.7-build-fast`
- `grok-4.6`
- `grok-4.5`

El CLI reportó un costo estimado conjunto de aproximadamente USD 0.07 para las cuatro consultas; esta cifra es el costo reportado por la herramienta y no necesariamente un cargo final.

## Kimi Code CLI

El actualizador confirmó que la versión instalada 2.10.0 era la más reciente. Los seis modelos configurados respondieron `HOLA` correctamente:

- `kimi-code/kimi-for-coding`
- `kimi-code/kimi-for-coding-highspeed`
- `kimi-code/k3`
- `kimi-code/k3-256k`
- `kimi-code/k3.1-pro`
- `kimi-code/k3.1-pro-highspeed`

## Mistral Vibe CLI

Se instaló Mistral Vibe CLI 3.2.3. Tras configurar el acceso, se probó el modelo predeterminado y cada uno de los cuatro modelos que el CLI indicó como disponibles. Todos respondieron `HOLA` correctamente:

- Mistral Large 4: `mistral-large-4-0`
- GLM 5.3: `zai-glm-5-3`
- GLM 5.3 Flash: `zai-glm-5-3-flash`
- DeepSeek V4.1 Flash: `deepseek-v4-1-flash-1017`

El catálogo guardado también contenía `mistral-medium-latest` y `zai-glm-5-3-flash-vibe-free`, pero el CLI los rechazó como modelos desconocidos y no se consideraron disponibles.

## Claude Code CLI

Revisión adicional: 13 de diciembre de 2026. Claude Code está instalado como comando de npm en `C:\Users\arman\AppData\Roaming\npm\claude.ps1`. La versión instalada es **2.1.332**; al consultar el registro de npm, la versión publicada era **2.1.346**. No se actualizó durante esta revisión.

El comando `claude auth status` indicó sesión iniciada con Claude.ai y suscripción Max. La disponibilidad depende de la sesión, sus límites y las condiciones de la cuenta.

Se realizaron consultas no interactivas independientes, sin herramientas integradas ni servidores MCP, pidiendo responder `HOLA`. Las cuatro respondieron correctamente:

| Selección | Modelo reportado en la respuesta | Resultado |
|---|---|---|
| Predeterminado | `claude-opus-5-5` | Correcto |
| `sonnet` | `claude-sonnet-5-5` | Correcto |
| `haiku` | `claude-haiku-5-5` | Correcto |
| `fable` | `claude-fable-5-2` | Correcto |

Estos son los modelos probados, no necesariamente el catálogo completo de la cuenta. Los alias pueden cambiar de versión. Las pruebas no validan programación, uso de herramientas ni evaluación de tareas complejas.

Características relevantes para el orquestador según `claude --help`:

- `-p` permite ejecución no interactiva; `--model` selecciona el modelo y `--effort` el nivel de esfuerzo.
- `--output-format json` o `stream-json` ofrece salida estructurada; `--json-schema` permite solicitar un esquema y `--max-budget-usd` establecer un límite para llamadas en modo `--print`.
- `--tools`, `--allowedTools`, `--disallowedTools` y `--permission-mode` permiten configurar herramientas y permisos. `--restricted` limita herramientas y acceso a archivos; su comportamiento concreto debe validarse antes de depender de él.
- `--resume` permite retomar una sesión; `--no-session-persistence` desactiva su guardado. El orquestador debe conservar su propio estado independientemente de estas sesiones.
- `--strict-mcp-config` limita los servidores MCP a los especificados explícitamente. El modo `--print` omite el diálogo de confianza del directorio, por lo que debe utilizarse en carpetas confiables.

Los resultados JSON reportaron costos estimados a tarifa de lista de USD 0.107424, 0.053424, 0.0050744 y 0.236576, respectivamente; no necesariamente representan cargos de la suscripción. Incluyeron tokens de contexto inicial y creación de caché, de modo que no deben extrapolarse como precio típico por tarea.

## Pendiente

Revisar la autenticación de los cinco modelos de Qwen Code que devolvieron error 401 y repetir sus consultas. La disponibilidad y las versiones de todos los servicios pueden cambiar con el tiempo.
