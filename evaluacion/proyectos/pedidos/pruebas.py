from pedidos import Linea, Pedido, Producto, ServicioPedidos
from pedidos.repositorio import Repositorio

repo = Repositorio()
repo.agregar_producto(Producto("a", 10, 3))
p = Pedido("p1", [Linea("a", 2)])
ServicioPedidos(repo).confirmar(p)
assert p.estado == "confirmado" and repo.productos["a"].stock == 1
print("Pruebas originales superadas")
