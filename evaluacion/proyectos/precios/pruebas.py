from precios import aplicar_descuento, total_linea

assert total_linea(10, 2) == 23.2
assert total_linea(10, 2, 0) == 20
assert aplicar_descuento(100, 10) == 90
print("Pruebas originales superadas")
