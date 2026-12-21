# Biblioteca

Un préstamo dura 14 días. Se permiten como máximo dos renovaciones de siete días cada una y no se renueva un préstamo devuelto. Devolver dos veces el mismo préstamo es idempotente.

Cuando no hay copias, cada socio puede reservar una vez un libro. La cola es FIFO y no admite reservas duplicadas del mismo socio. Al prestar una devolución, el sistema debe ofrecer primero la copia al siguiente socio de la cola.

La API existente se conserva: `agregar_libro`, `prestar`, `renovar`, `devolver`, `reservar` y `siguiente_reserva`. No hay persistencia entre procesos en esta versión.
