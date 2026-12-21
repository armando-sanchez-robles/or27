# Inventario operativo de IA de OR27

Revisión de la laptop Windows del 13 de diciembre de 2026. Se buscaron comandos del inventario inicial y lanzadores adicionales, paquetes instalados, entradas de configuración y catálogos locales. El alcance es el equipo accesible en esta sesión. Las herramientas de una máquina virtual, un servidor remoto o una instalación fuera de las ubicaciones revisadas pueden no aparecer.

| Herramientas | Evidencia de uso | Archivos |
|---|---|---|
| Claude Code y Qwen Code | 10 combinaciones con respuesta conforme a esquema, 1 identificador ambiguo y 5 con autenticación fallida previa | [Ficha](claude-qwen.md) · [Datos](claude-qwen.json) |
| Antigravity y Gemini | Catálogo, niveles de esfuerzo, sesiones y pruebas sin interacción | [Ficha](google.md) · [Datos](google.json) |
| Kimi Code, Mistral Vibe y Grok Build | Perfiles, límites, formatos, herramientas y tiempos de respuesta | [Ficha](kimi-vibe-grok.md) · [Datos](kimi-vibe-grok.json) |
| Codex, MiniMax, OpenCode, Z.ai, Copilot, CodeBuddy, OpenClaw, Muse, Ollama y LangGraph | Inventario inicial de lanzadores, infraestructura y ausencias | [Ficha](adicionales.md) · [Datos](adicionales.json) |
| Codex, Kimi, Grok, Gemini, MiniMax y Ollama | Pruebas de texto de la versión 3, configuración y adaptadores | [Ficha](perfiles_principales.md) · [Datos](perfiles_principales.json) |
| OpenCode, CodeBuddy, Copilot, Muse, Z.ai y OpenClaw | Acceso real, restricciones y verificación de las entregas | [Ficha](perfiles_adicionales.md) · [Datos](perfiles_adicionales.json) |

## Estado de la versión 3

En el último arranque se detectaron 17 interfaces o componentes con 139 entradas de catálogo, incluidos alias. Nueve clientes ofrecen 16 perfiles de selección automática y 3 de reserva. El [inventario en vivo](http://127.0.0.1:8765/#inventario) refleja los ejecutables que coincidieron con las versiones al arrancar.

| Uso | Clientes y perfiles |
|---|---|
| Selección automática inicial | Claude Code, Qwen Code, Antigravity y Mistral Vibe |
| Perfiles automáticos añadidos | Codex Luna y Astra, Kimi K3.1 Pro, Grok 4.7 Build Fast y OpenCode GLM 5.3 Flash |
| Selección explícita | Claude Opus, Claude Fable y CodeBuddy default-model |
| Adaptadores pendientes de comprobar con acceso efectivo | Gemini CLI, MiniMax, Ollama, Copilot y Muse |
| Sin ruta directa habilitada | Z.ai no impone el límite de herramientas solicitado. OpenClaw requiere un agente configurado. LangGraph es infraestructura |

Las [actualizaciones de estado](estado_v3.json) y los dos catálogos de perfiles complementan los cuatro inventarios originales. Los perfiles en reserva pueden elegirse por tarea. La generación nativa de imágenes y su revisión en otra sesión de Codex, el análisis local por FFmpeg y Whisper, y la ejecución en Docker o WASI tienen sus propias [comprobaciones de disponibilidad](http://127.0.0.1:8765/api/capacidades). Los métodos y resultados están en la [guía de uso](../README.md).

## Cómo interpretar los datos

Cada archivo JSON contiene una lista por interfaz. La clave para comparar resultados incluye CLI, versión, modelo o alias y perfil. Una misma familia a través de dos CLI puede tener distintas herramientas, tarifas, niveles y condiciones de acceso. No sumar las filas como si fueran modelos independientes. No se trasladó ningún secreto de configuración.

- **Declarado** corresponde a la ayuda, los ajustes o el catálogo. Una modalidad declara como máximo una posibilidad de entrada o salida en esa configuración. Analizar imágenes, sintetizar imágenes y escribir código para dibujar son capacidades distintas.
- **Respuesta previa** corresponde a la [revisión inicial](../Revision_CLI_y_modelos_IA_2026-12-13.md). Una respuesta corta confirma que el servicio contestó en su momento.
- **Prueba estructurada** identifica la combinación exacta comprobada y su formato de transporte. JSON de la CLI puede contener texto libre, una lista de mensajes o datos validados por esquema. Los adaptadores deben comprobar el contenido final y el estado de salida.
- **Habilitación para OR27** requiere un adaptador que entienda la salida, un perfil acotado, evidencia de la ruta y una política para el rol. Encontrar un ejecutable o ver un nombre en caché no concede prioridad. Si la llamada falla por sesión, cuota, herramientas, tiempo, estructura o verificación hay que registrar el motivo y buscar una alternativa compatible.
- **Calidad** se mide sobre la entrega que realmente se leyó. No se registran como aprobaciones las sondas, los saludos ni una ejecución con juicio incierto. Las prioridades iniciales se apoyan en la [investigación anterior](../Investigacion_inicial_modelos_2026-12-13.md) y los fallos observados. Valores menores indican preferencia dentro del mismo rol. No son cifras de precio ni calificaciones de calidad.

## Antecedentes de la segunda versión

El índice del 13 de diciembre contiene 17 interfaces o componentes y 134 entradas de catálogo. Hay 11 perfiles habilitados automáticamente entre Claude Code, Qwen Code, Antigravity y Mistral Vibe. Dos perfiles adicionales de Claude están en reserva. El estado activo indica que se pudo configurar esa ruta en el arranque. Una cuota puede agotarse durante una tarea.

Para texto simple se prioriza Haiku y después Qwen Flash. Para código se da prioridad a DeepSeek Flash. Sonnet inicia la planificación y Qwen4 Max sirve de alternativa. El revisor debe ser distinto de los autores y se prefiere otra familia. Opus y Fable siguen disponibles como opciones explícitas. Se conservan separados los resultados de integraciones que todavía no pudieron demostrar un contrato completo. Sin dato de costo se registra un valor desconocido.

Cada actualización de binario, perfil o ruta exige revisar la fila afectada. Para repetir la comprobación, comparar la versión y la ayuda local con la ficha, ejecutar la sonda mínima en una carpeta vacía con el perfil indicado, comprobar que ruta y texto sobreviven con tildes y que no se escribieron archivos de trabajo, y solo entonces registrar el nuevo resultado. No convertir automáticamente un 401, una sesión ausente ni una opción retirada en ruta válida.

## Verificación de la integración

La prueba del orquestador con la solicitud original produjo un TXT de 16 344 bytes, con 12 patrones y una guía de selección. Sonnet planificó, Haiku escribió y Neon Low revisó. La descarga del navegador coincidió con el archivo publicado. Qwen 3.8 Flash y GLM 5.3 Flash de Vibe superaron además una prueba de dos archivos con sus adaptadores respectivos. Estas pruebas de integración comprueban el comportamiento de los cuatro transportes en esta fecha. No comparan su calidad general.

Ejecutar `python -X utf8 inventario/comprobar.py` desde la raíz para validar estructura, duplicados y prioridades sin consumir llamadas. El comando no sustituye las sondas por proveedor. La web combina las fichas al arrancar y permite buscarlas en [Inventario de IA](http://127.0.0.1:8765/#inventario).
