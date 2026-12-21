# Google en OR27

Revisión local actualizada el 21 de diciembre de 2026 en Windows (suscripción Google AI Ultra 20x). [Catálogo para el selector](google.json) · [Inventario previo](../Revision_CLI_y_modelos_IA_2026-12-13.md).

La instalación de Antigravity sí pudo generar datos estructurados. La sesión personal de Gemini CLI devolvió un rechazo del proveedor antes de seleccionar modelo. Las dos herramientas requieren adaptadores y controles de disponibilidad separados.

## Antigravity CLI 1.5.31

El ejecutable de consola está en `%LOCALAPPDATA%\agy\bin\agy.exe`. El PATH persistente de usuario incluye su directorio, pero el proceso de esta sesión no lo heredó. Conviene resolver primero `agy` y después la ruta conocida. `antigravity-ide.cmd` corresponde al editor.

```powershell
& "$env:LOCALAPPDATA\agy\bin\agy.exe" --version
& "$env:LOCALAPPDATA\agy\bin\agy.exe" --help
& "$env:LOCALAPPDATA\agy\bin\agy.exe" models
```

### Catálogo real de la cuenta

El comando `models` devolvió 23 selecciones en `agy 1.5.31`. Las seis cabezas de serie (`gemini-4-neon-low`, `gemini-4-carbon-low`, `gemini-helium-low`, `gemini-4-hydrogen-low`, `claude-sonnet-5-5-low` y `claude-opus-5-5-low`) superaron la verificación de esquema JSON estricto por NDJSON con UTF-8 y tildes, denegación explícita de herramientas y aislamiento de `CLOUDSDK_CONFIG`/`AZURE_CONFIG_DIR`; sus niveles de esfuerzo superiores quedan habilitados en reserva seleccionable.

| Modelo o modo | Prefijo o identificador | Sufijos de esfuerzo | Uso inicial sugerido |
|---|---|---|---|
| Gemini 4 Hydrogen | `gemini-4-hydrogen-` | low, medium, high, xhigh | Redacción, cambios acotados, mantenimiento (`low` activo, resto en reserva). |
| Gemini Helium | `gemini-helium-` | low, medium, high, xhigh | Generación ágil de código y texto (`low` activo, resto en reserva). |
| Gemini 4 Neon | `gemini-4-neon-` | low, medium, high, xhigh | Planificación, código o revisión (`low` activo, resto en reserva). |
| Gemini 4 Carbon | `gemini-4-carbon-` | low, medium, high | Razonamiento profundo, corrección compleja y revisión (`low` activo, resto en reserva). |
| Claude Sonnet 5.5 | `claude-sonnet-5-5-` | low, medium, high | Planificar, programar o revisar (`familia: claude` preservada; `low` activo, resto en reserva). |
| Claude Opus 5.5 | `claude-opus-5-5-` | low, medium, high | Tareas complejas y revisión (`familia: claude` preservada; `low` activo, resto en reserva). |
| Orchestrator Neon | `gemini-pro-orchestrator-neon` | Integrado | Coordinación gestionada por Google. |
| Orchestrator Carbon | `gemini-pro-orchestrator` | Integrado | Coordinación gestionada por Google. |

La ayuda de `--effort` también admite `none` y `max` en general. La cuenta no mostró esos niveles como selecciones independientes. Usar cada identificador completo tal como lo devuelve `agy models` evita mezclar niveles. Las variantes Orchestrator gestionan por separado el esfuerzo del planificador y del ejecutor desde `/model`. La respuesta a un saludo no comprueba delegación, trazabilidad ni coste por paso. Véase [selección de modelos y Orchestrator](https://antigravity.google/docs/models/?app=antigravity).

### Entrada, respuesta y fallos comprobados

1. Una consulta literal `-p` con Hydrogen Low y `--output-format json` terminó con código 0, estado `SUCCESS` y una cadena JSON válida en `response`. Al combinar otro texto de `-p` con la petición por stdin, el contenido devuelto dejó de cumplir lo esperado. Para documentos largos se probó el protocolo NDJSON con una solicitud breve.
2. Se abrió un directorio temporal vacío para cada prueba de esquema. Solo se creó el archivo de configuración temporal. Se enviaron las opciones siguientes en un vector de argumentos, pasando el esquema serializado como un argumento individual. En Windows esto evita que las comillas de JSON dependan del intérprete de comandos.

```python
settings = {
    "permissions": {"deny": [
        "read_file(*)", "write_file(*)", "read_url(*)", "execute_url(*)",
        "command(*)", "mcp(*)"
    ]},
    "toolPermission": "strict"
}
schema = {"type": "object", "properties": {"ok": {"type": "boolean"}},
          "required": ["ok"], "additionalProperties": False}
args = [agy_exe, "--model", "gemini-4-hydrogen-low", "--mode", "plan",
        "--settings", ruta_settings_json, "--disable-slash-commands",
        "--print-timeout", "35s", "--input-format", "stream-json",
        "--output-format", "stream-json", "--json-schema", json.dumps(schema)]
stdin = json.dumps({"event": "user", "message": {"content": prompt}}) + "\n"
```

3. Enviar una sola línea y cerrar la entrada. En este modo se omite `-p`. La [documentación de ejecución por lotes](https://antigravity.google/docs/cli/headless/) describe el formato de texto y el ciclo de vida del flujo. La secuencia observada fue `init`, varios `step_update` y un `result`. Se exige un resultado terminal, código cero, `result.status == "SUCCESS"` y validación propia del objeto `result.structured_output`. Tanto en Neon Low como en Hydrogen Low se recibió el objeto esperado `{"ok": true}`. **El campo `result.response` contenía dos copias consecutivas del JSON** y fallaba al interpretarlo como un solo objeto.
4. Los estados documentados `ERROR`, `CANCELED`, `INTERRUPTED`, `INVALID`, `WAITING` y `RUNNING` impiden declarar éxito. La herramienta puede denegar una acción pendiente de autorización y aun así salir con código 0. Verificar el contenido contra la solicitud. Sin `--print-timeout` el valor predeterminado de 0 deja la ejecución sin límite interno.
5. El resultado incluye `duration_seconds`, `num_turns` y `usage` con tokens de entrada, salida, razonamiento, caché y total. En dos consultas con esquema y herramientas restringidas se declararon 18 110 tokens totales en Hydrogen Low y 17 586 en Neon Low, incluidos 13 813 y 12 932 tokens de lectura de caché. El contexto de arranque pesa incluso en una consulta mínima. Falta una medida monetaria fiable por tarea. `agy usage` permite consultar la cuota por separado.

### Límites y configuraciones

- La ayuda distingue los modos `plan`, `accept-edits` y `auto`. Para generar contenido se probó `plan` junto con las seis denegaciones explícitas. Al incluir además `unsandboxed(*)`, la versión instalada advirtió que la regla se ignoraba y recomendó `command(*)`. Se retiró esa regla de la configuración temporal y se repitió la prueba sin advertencias. Las restricciones de herramientas no garantizan por sí solas aislamiento del equipo. [Permisos](https://antigravity.google/docs/permissions/?app=antigravity) y [configuración](https://antigravity.google/docs/settings/?tab=cli).
- `--settings` se aplica a la sesión. La configuración persistente correspondería a `~/.gemini/antigravity-cli/settings.json`, ausente al inspeccionar. Hay controles independientes para MCP, plugins y hooks. `--disable-slash-commands` limita la expansión de comandos y habilidades al imprimir. El modificador de sandbox está anunciado, sin prueba de aislamiento por sistema operativo.
- Para conservar conversaciones existen `--conversation`, `--resume` y `--continue`. La última opción depende del historial y puede mezclar tareas. Otras capacidades declaradas incluyen proyectos con `--project` o `--new-project`, directorios adicionales, elección de agente, ACP por stdio, MCP, plugins, agentes remotos y registros. No se probaron sus efectos ni se requiere su activación para generación de texto.
- La [ficha de Gemini 4 Neon](https://deepmind.google/models/model-cards/gemini-4-neon/) describe imágenes, audio, video y texto, con contexto unificado de hasta un millón de tokens. El canal NDJSON del CLI admite bloques de texto. No se comprobó envío de adjuntos, generación de imágenes o análisis de audio a través de este adaptador. `mic-serve` sirve el micrófono a otro host. No acredita que una tarea pueda analizar un audio adjunto.
- `texto_previo` identifica un saludo registrado y presencia actual en el catálogo. `json_verificado` indica una respuesta local con esquema mínimo. Las prioridades para Hydrogen Low y Neon Low son decisiones iniciales de OR27. Incluir un modelo en el catálogo no implica haber validado todos los tamaños de JSON, idiomas, cargas o modalidades.

## Gemini CLI 0.66.0

Se verificaron `gemini --version`, `gemini --help` y el paquete npm `@google/gemini-cli`. La configuración local selecciona OAuth personal. Una consulta sintética en modo `plan`, con política temporal de denegación para cualquier herramienta y salida JSON, terminó con **código 1**, sin JSON. Se repitió el resultado. El servicio indicó `IneligibleTierError` y `UNSUPPORTED_CLIENT` al autenticar, y remitió a Antigravity para Gemini Code Assist individual. Se debe excluir este perfil como ruta automática. No se verificaron otras opciones de [autenticación](https://geminicli.com/docs/get-started/authentication/) ni se ajustaron credenciales.

El comando instalado declara lo siguiente.

| Aspecto | Configuración declarada |
|---|---|
| Entrada | `-p` activa la ejecución no interactiva y agrega la instrucción a stdin. `-i` mantiene una sesión interactiva. |
| Salida | `-o text`, `json` o `stream-json`. Se documentan `response`, `stats` y `error` opcional en JSON. No figura una opción de JSON Schema en la ayuda instalada. |
| Errores | 0 para éxito, 1 para fallo general o del servicio, 42 para entrada inválida y 53 para límite de turnos. [Modo no interactivo](https://geminicli.com/docs/cli/headless/). |
| Modelos | `-m` selecciona modelo. La [referencia](https://geminicli.com/docs/cli/model/) describe selección automática y manual. `gemini gemma` administra enrutamiento local. No se confirmó que Gemma esté disponible. |
| Permisos | `--approval-mode` permite `default`, `auto_edit`, `yolo` y `plan`. También se anuncian sandbox, `--policy` y `--admin-policy`. Se marca obsoleto `--allowed-tools`. La prueba usó una [regla TOML](https://geminicli.com/docs/reference/policy-engine/) para todos los nombres de herramienta, decisión `deny` y prioridad 999. |
| Sesiones y extensiones | `--resume`, `--session-file`, `--session-id`, listado y borrado de sesiones, worktrees, directorios adicionales, MCP, ACP, extensiones, habilidades y hooks. |

El JSON enumera la selección predeterminada y 15 cadenas de modelo identificadas en los archivos JavaScript del paquete instalado, incluidas variantes Pro, Flash y Flash-Lite. Pueden ser referencias históricas, alias o entradas auxiliares. El rechazo se produjo antes de acceder al catálogo y ninguna de esas referencias quedó acreditada como modelo invocable mediante este perfil.
