# Arquitectura y operación

`ServicioFacturas` coordina la emisión. `BaseDatos` usa SQLite y hoy confirma cada inserción por separado. Una terminación entre la cabecera y las líneas deja una factura parcial. La clave externa no tiene restricción única y dos procesos pueden emitir simultáneamente el mismo documento.

`almacen` resuelve nombres proporcionados por el usuario sin comprobar el destino final. `csv_io` entrega valores sin escape de fórmulas. Ambos límites son relevantes cuando el archivo se comparte.

El informe de totales consulta todos los identificadores y después ejecuta otra consulta por cada factura. El corte se aplica en Python después de leerlo todo. La revisión debe distinguir corrección, seguridad, concurrencia y rendimiento, y proponer pruebas que demuestren cada riesgo.

## Operación

Las copias de seguridad se hacen con la base detenida. No existe una migración versionada. Los clientes repiten peticiones tras un tiempo de espera, por lo que la idempotencia es parte del contrato. Los nombres de cliente y concepto son texto no confiable. El límite predeterminado del informe es 50 y el desplazamiento no puede ser negativo.
