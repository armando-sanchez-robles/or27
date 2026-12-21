"""Cálculo de importes usado por el ejercicio de primer nivel."""


def total_linea(precio, cantidad, impuesto=0.16):
    subtotal = precio * cantidad
    return round(subtotal * (1 + impuesto), 2)


def aplicar_descuento(total, porcentaje):
    return round(total * (1 - porcentaje / 100), 2)
