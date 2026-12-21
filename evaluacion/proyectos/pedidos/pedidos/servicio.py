class ServicioPedidos:
    def __init__(self, repo):
        self.repo = repo

    def confirmar(self, pedido, clave=None):
        if clave and clave in pedido.claves:
            return pedido
        for linea in pedido.lineas:
            producto = self.repo.productos[linea.producto_id]
            producto.stock -= linea.cantidad
            self.repo.guardar_producto(producto)
            if producto.stock < 0:
                raise ValueError("Stock insuficiente")
        pedido.total = sum(self.repo.productos[l.producto_id].precio * l.cantidad for l in pedido.lineas)
        pedido.estado = "confirmado"
        if clave:
            pedido.claves.add(clave)
        self.repo.guardar_pedido(pedido)
        return pedido

    def cancelar(self, pedido):
        for linea in pedido.lineas:
            self.repo.productos[linea.producto_id].stock += linea.cantidad
        pedido.estado = "cancelado"
        return pedido
