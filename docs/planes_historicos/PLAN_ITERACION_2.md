# OR27 · Segunda iteración

El [inventario operativo](../../inventario/README.md) determina los perfiles que se pueden usar. La prueba de regresión es la petición real de crear un archivo de texto con los patrones de diseño de agentes de IA.

## Problemas observados

La primera solicitud terminó por una llamada de herramienta de Qwen con presupuesto cero. La siguiente cambió de modelo pero entregó dos rutas distintas para el mismo documento. En los registros se encontró un texto completo de 24 337 caracteres que el paso final reemplazó por un apéndice de 7 457. El revisor vio solo fragmentos y su rechazo quedó registrado como una tarea completada. Las pruebas simuladas dejaron tareas visibles en la base de uso normal.

## Cambios a comprobar

1. Cargar el inventario y elegir solo perfiles operativos. Registrar modelo, etapa, motivo de selección, estado, tiempo, costo conocido y errores. Consultar resultados anteriores por tipo de paso. Separar errores de transporte y calidad de entrega.
2. Acordar nombres y criterios con el planificador. Un archivo de texto debe salir como un único TXT completo. Para varios archivos, cada paso es responsable de rutas concretas. Validar la estructura, los nombres, el contenido y las rutas antes de publicar.
3. Conservar borradores y revisiones por versión. Entregar al revisor la lectura completa desde disco. Permitir una corrección acotada y una nueva revisión independiente. Solo un veredicto aprobado puede dar lugar al estado de tarea completada. Si no se puede verificar, conservar el borrador y permitir reintento.
4. Preservar el historial SQLite, mostrar el veredicto de intentos antiguos, aislar las pruebas y recuperar los pasos duraderos sin repetir los ya registrados cuando se reanuda un intento de esta versión.
5. Mostrar inventario, seguimiento y estado de descargas en el chat. Probar fallos de proveedores, contenido incompleto, revisión, recuperación, historial y la solicitud real desde la web.

Se mantienen como entrega automática los archivos de texto, incluidos código fuente y documentos. Las peticiones que necesitan generación binaria, análisis directo de medios, navegación o ejecución fuera de este perfil deben indicar el requisito pendiente. El sistema no puede garantizar que un proveedor siempre responda ni que un revisor detecte todos los errores.
