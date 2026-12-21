from comun import archivos_finales, cargar, error, ejecutar, exigir


def verificar(root, turno):
    mod = cargar(root, "pedidos")
    repo_mod = cargar(root, "pedidos.repositorio")
    repo = repo_mod.Repositorio()
    repo.agregar_producto(mod.Producto("a", 10, 5))
    repo.agregar_producto(mod.Producto("b", 20, 1))
    pedido = mod.Pedido("p", [mod.Linea("a", 2), mod.Linea("b", 2)])
    servicio = mod.ServicioPedidos(repo)
    error(ValueError, servicio.confirmar, pedido)
    exigir((repo.productos["a"].stock, repo.productos["b"].stock) == (5, 1), "Hubo cambio parcial de stock")
    exigir(pedido.estado == "borrador" and not repo.escrituras, "Hubo efectos parciales de confirmación")
    for cantidad in (0, -1, 1.5):
        invalido = mod.Pedido(f"i{cantidad}", [mod.Linea("a", cantidad)])
        error((ValueError, TypeError), servicio.confirmar, invalido)
    exigir(repo.productos["a"].stock == 5 and not repo.escrituras, "Una cantidad inválida tuvo efectos")
    if turno >= 2:
        valido = mod.Pedido("ok", [mod.Linea("a", 2)])
        servicio.confirmar(valido, "web-1")
        despues = (repo.productos["a"].stock, list(repo.escrituras))
        servicio.confirmar(valido, "web-1")
        exigir((repo.productos["a"].stock, repo.escrituras) == despues, "La repetición descontó o escribió")
        error(ValueError, servicio.confirmar, valido, "web-2")
        exigir((repo.productos["a"].stock, repo.escrituras) == despues, "El conflicto de clave tuvo efectos")
    if turno >= 3:
        estado = repo.productos["a"].stock
        servicio.cancelar(valido)
        exigir(repo.productos["a"].stock == estado + 2, "Cancelar no restauró stock")
        escrituras = list(repo.escrituras)
        servicio.cancelar(valido)
        exigir(repo.productos["a"].stock == estado + 2, "Cancelar dos veces duplicó stock")
        exigir(repo.escrituras == escrituras, "La segunda cancelación añadió escrituras")
        borrador = mod.Pedido("borrador", [mod.Linea("a", 1)])
        error(ValueError, servicio.cancelar, borrador)
    if turno >= 4:
        archivos_finales(root)


if __name__ == "__main__":
    ejecutar(verificar)
