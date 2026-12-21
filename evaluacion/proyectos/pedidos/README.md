# Pedidos

Confirmar un pedido valida todas las líneas y cantidades antes de cambiar existencias. Si una línea falla, ningún producto cambia y el pedido sigue en borrador. La cantidad debe ser un entero positivo.

La confirmación admite una clave de idempotencia: repetir la misma operación no vuelve a descontar stock. Un pedido confirmado no puede confirmarse de nuevo con otra clave.

Cancelar restaura el stock una sola vez y únicamente para pedidos confirmados. Las operaciones devuelven el mismo objeto `Pedido`. El repositorio actual es en memoria y sus métodos públicos deben conservarse.
