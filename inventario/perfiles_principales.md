# Perfiles de texto de OR27, versión 3

Comprobación local en Windows, 13 de diciembre de 2026. El [catálogo de rutas](perfiles_principales.json) amplía el inventario con los perfiles que devolvieron una respuesta estructurada y con la situación de los dos clientes instalados sin acceso vigente. El [adaptador](../app/cli_principales.py) concentra la preparación de argumentos y la interpretación del resultado.

| CLI | Modelo o perfil | Prueba local | Límite predeterminado |
|---|---|---|---|
| Codex 0.177.4 | `gpt-6-luna` y `gpt-6.3-astra` | Respuestas correctas con esquema, esfuerzo bajo y directorio de solo lectura para las acciones del modelo | 180 s |
| Kimi 2.10.0 | `kimi-code/k3.1-pro` | JSON válido en el mensaje final del asistente con un agente temporal sin herramientas | 210 s |
| Grok 1.0.112 | `grok-4.7-build-fast` | Un turno con esfuerzo bajo, finalización normal, JSON conforme al esquema e identificador de modelo confirmado | 150 s |
| Gemini CLI 0.66.0 | `auto` | La sesión individual provocó `UNSUPPORTED_CLIENT` antes de la inferencia. Antigravity tiene su propia integración probada | 150 s |
| MiniMax CLI 1.0.19 | `MiniMax-M3` | `mmx auth status` terminó con código 0 y devolvió `authenticated=false`. Pendiente de autenticar y ensayar | 180 s |
| Ollama | Sin modelo local declarado | No se encontró ejecutable. El adaptador exige que `ollama show` confirme el modelo antes de usar `ollama run` | 210 s |

Los tiempos de espera se pueden ajustar entre 1 y 3 600 segundos mediante `OR27_TIMEOUT_CODEX`, `OR27_TIMEOUT_KIMI`, `OR27_TIMEOUT_GROK`, `OR27_TIMEOUT_GEMINI`, `OR27_TIMEOUT_MMX` y `OR27_TIMEOUT_OLLAMA`. El código de salida, la respuesta y los datos solicitados se revisan por separado. El costo desconocido se conserva como tal. Las preferencias numéricas iniciales de cada rol son configurables y no expresan una medición comparativa de calidad.

## Cómo trabaja cada adaptador

- Codex usa el ejecutable nativo del paquete npm, `exec`, stdin, una sesión efímera, `--ignore-user-config`, `--skip-git-repo-check`, `-s read-only`, `--output-schema` y un archivo temporal para la respuesta final. Desactiva los perfiles de shell, ejecución unificada, aplicaciones, agentes múltiples, generación y visualización de imágenes y búsqueda web. Comprueba el evento `turn.completed` y descarta llamadas de herramientas en el flujo. En la salida observada el nombre de modelo es el solicitado. La sesión no volvió a identificarlo.
- Kimi combina `--agent-file` con metadatos `tools: []`, `subagents: []` y un directorio de habilidades vacío. La opción `-p` de la versión instalada requiere un argumento. El texto puede aparecer en la línea del proceso local y el cliente puede mantener su historial. Como protección ante solicitudes extensas, si la línea supera 32 000 unidades UTF-16 se pide otra ruta. Si se detecta un archivo global `mcp.json` se exige revalidar antes de utilizar el perfil. Se emplea el nombre de modelo solicitado. El mensaje de reanudación es metadato y se excluye.
- Grok usa un archivo de instrucciones temporal, `--json-schema`, memoria y búsqueda web desactivadas y un turno sin subagentes. La lista permitida contiene únicamente `read_file` y se retira esa misma herramienta en la lista de exclusión. Se retiran además las herramientas de acceso MCP reconocidas y se deniegan lecturas y llamadas MCP. La prueba exigió `stopReason=end_turn`, éxito y `structured_output`. La primera sonda con perfil definitivo informó de USD 0.0146676 estimados, sin inferir el importe de otras consultas.
- Gemini envía texto por stdin con modo de planificación y política temporal que deniega herramientas. MiniMax envía una lista de mensajes JSON por stdin sin registrar herramientas. Ambas rutas necesitan comprobar una respuesta efectiva con la cuenta para poder activarse. Ollama requiere un motor y un modelo local y, por tanto, no tiene una fila de modelo en el catálogo.

Cada solicitud usa una carpeta temporal independiente. Los perfiles reducen permisos de herramientas y no sustituyen el aislamiento de la ejecución de código. Las pruebas de acceso se limitaron a objetos de texto en español con acentos. El resultado de una sonda breve no acredita todas las ventanas de contexto, herramientas o modalidades del modelo.

## Regresión con el contrato de OR27

Tras confirmar la sonda básica se usó el propio adaptador con el esquema `ENTREGA` y la validación de rutas de OR27. `gpt-6-luna`, `kimi-code/k3.1-pro` y `grok-4.7-build-fast` devolvieron exactamente el arreglo de un archivo llamado `prueba.txt`, con el contenido solicitado `Diseño`. Grok informó de USD 0.01743928 estimados en esta segunda prueba. Las sondas se ejecutaron sin crear registros en la base de tareas del usuario.
