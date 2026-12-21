from facturacion import Factura, Linea, ServicioFacturas

s = ServicioFacturas()
f = Factura("f1", "Ana", [Linea("Servicio", 12, 2)])
assert s.emitir(f, "externa-1") == "f1"
assert s.totales_por_cliente() == [("Ana", 24)]
print("Pruebas originales superadas")
