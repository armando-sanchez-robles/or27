# Facturación

La emisión recibe una clave externa idempotente. Una repetición devuelve el identificador original sin duplicar filas; una clave usada con otro contenido se rechaza. Cabecera y líneas se confirman en una sola transacción.

Las exportaciones solo pueden escribir dentro del directorio elegido. Se rechazan rutas absolutas, `..`, separadores que escapen y enlaces. En CSV, las celdas de texto que empiezan por `=`, `+`, `-`, `@`, tabulador o retorno se neutralizan con un apóstrofo.

`totales_por_cliente(limite, desplazamiento)` debe agrupar en SQL, ordenar por cliente y paginar antes de devolver. La versión de origen realiza una consulta por factura y no tiene índices útiles para claves ni líneas.
