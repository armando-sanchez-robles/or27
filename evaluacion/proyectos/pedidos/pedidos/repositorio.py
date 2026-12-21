class Repositorio:
    def __init__(self):
        self.productos = {}
        self.pedidos = {}
        self.escrituras = []

    def agregar_producto(self, producto):
        self.productos[producto.id] = producto

    def agregar_pedido(self, pedido):
        self.pedidos[pedido.id] = pedido

    def guardar_producto(self, producto):
        self.escrituras.append(producto.id)

    def guardar_pedido(self, pedido):
        self.escrituras.append(pedido.id)
