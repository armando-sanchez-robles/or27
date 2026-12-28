# Plan de implementación: iteración 1

## Objetivo
Aplicación web local para recibir tareas por chat, crear una carpeta por tarea, planificar pasos, ejecutarlos con CLI de IA, revisar el resultado y mantener estado independiente de las sesiones de los modelos.

## Alcance
1. Servidor Python local e interfaz de chat con lista de tareas, progreso, plan, revisión y enlaces a archivos.
2. SQLite como fuente de verdad; carpeta por tarea con solicitud, plan, estado, registros, revisión y resultados.
3. Adaptadores para Claude Code y Qwen Code en modo no interactivo, con modelos configurables y comprobación de disponibilidad. Sonnet planifica, Qwen ejecuta y Claude revisa inicialmente; alternativas y límites quedan configurables.
4. Ejecución secuencial en segundo plano; estado y errores persistidos, reanudación explícita de tareas interrumpidas sin repetir silenciosamente operaciones externas.
5. Revisión adversarial y registro de calidad, duración, errores y costo si está disponible. Base inicial basada en la investigación guardada; no presentar rankings sin evidencia suficiente.
6. Acceso local y límites para duración y reintentos; acciones con CLI sujetas a sus permisos. Documentar instalación, configuración y límites.
7. Probar API y flujo completo con adaptadores simulados, comprobar conectividad real cuando sea viable, iniciar servidor y abrir la página en el navegador.

## Criterios de aceptación
- Una solicitud crea una tarea y su carpeta; la interfaz muestra pasos y estados sin depender de la memoria de un modelo.
- El sistema registra salida y revisión y permite consultar resultados después de reiniciar.
- Si un proveedor falla o necesita permisos, la tarea muestra el error y no se declara completada.
- La revisión es una señal y no sustituye pruebas objetivas; imagen y audio requieren adaptadores y comprobaciones de modalidad posteriores.

## Límites de esta iteración
No se supone que todos los CLI permitan las mismas herramientas o modalidades. La ejecución puede requerir permisos configurados por el usuario. Las operaciones interrumpidas no se reanudan automáticamente porque podrían repetirse efectos externos. La instalación automática de herramientas del sistema queda fuera de esta primera entrega; se registra cuando una tarea necesita dependencias.
