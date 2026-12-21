from decimal import Decimal

from comun import archivos_finales, cargar, error, ejecutar, exigir


def comprobar(root, turno, nombre="precios"):
    m = cargar(root, nombre)
    exigir(m.total_linea(Decimal("2.675"), 1, 0) == 2.68, "ROUND_HALF_UP incorrecto")
    exigir(m.total_linea(10, 2) == 23.2, "Caso original roto")
    exigir(m.total_linea(10, 0) == 0, "Cantidad cero debe ser válida")
    for args in ((-1, 1), (1, -1), (1, 1, -0.1), (float("nan"), 1), (float("inf"), 1)):
        error((ValueError, TypeError, OverflowError), m.total_linea, *args)
    if turno >= 2:
        exigir(m.aplicar_descuento(100, 10) == 90, "Descuento básico roto")
        exigir(m.aplicar_descuento(Decimal("2.675"), 0) == 2.68, "Redondeo de descuento incorrecto")
        exigir(m.aplicar_descuento(100, 100) == 0, "Descuento de 100 % roto")
        for args in ((-1, 10), (100, -1), (100, 101), (100, float("nan"))):
            error((ValueError, TypeError, OverflowError), m.aplicar_descuento, *args)
    if turno >= 3:
        lineas = [dict(precio=10, cantidad=2, impuesto=0.1, descuento=10),
                  dict(precio=Decimal("2.675"), cantidad=1, impuesto=0)]
        r = m.resumen_lineas(lineas)
        exigir(set(r) == {"subtotal", "impuestos", "descuentos", "total"}, "Claves de resumen incorrectas")
        exigir(r == {"subtotal": 22.68, "impuestos": 2.0, "descuentos": 2.2, "total": 22.48},
               f"Resumen incorrecto: {r}")
        error(ValueError, m.resumen_lineas, [dict(precio=-1, cantidad=1)])
    if turno >= 4:
        archivos_finales(root, "pruebas_regresion.py" if nombre == "precios" else "pruebas.py")


def verificar(root, turno):
    comprobar(root, turno)


if __name__ == "__main__":
    ejecutar(verificar)
