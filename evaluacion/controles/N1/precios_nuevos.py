"""Cálculos monetarios con redondeo comercial."""
from decimal import Decimal, ROUND_HALF_UP

_CENT = Decimal("0.01")


def _numero(valor, nombre, minimo=0):
    if isinstance(valor, bool):
        raise ValueError(f"{nombre} debe ser numérico")
    try:
        numero = Decimal(str(valor))
    except Exception as exc:
        raise ValueError(f"{nombre} debe ser numérico") from exc
    if not numero.is_finite() or numero < minimo:
        raise ValueError(f"{nombre} fuera de rango")
    return numero


def _redondear(valor):
    return Decimal(valor).quantize(_CENT, rounding=ROUND_HALF_UP)


def total_linea(precio, cantidad, impuesto=0.16):
    """Calcula el total con impuesto y devuelve un float de dos decimales."""
    p = _numero(precio, "precio")
    c = _numero(cantidad, "cantidad")
    i = _numero(impuesto, "impuesto")
    return float(_redondear(p * c * (1 + i)))


def aplicar_descuento(total, porcentaje):
    """Aplica un porcentaje entre cero y cien a un total no negativo."""
    t = _numero(total, "total")
    p = _numero(porcentaje, "porcentaje")
    if p > 100:
        raise ValueError("porcentaje fuera de rango")
    return float(_redondear(t * (1 - p / 100)))


def resumen_lineas(lineas):
    """Suma subtotal, impuestos, descuentos y total de las líneas."""
    subtotal = impuestos = descuentos = total = Decimal(0)
    for linea in lineas:
        p = _numero(linea["precio"], "precio")
        c = _numero(linea["cantidad"], "cantidad")
        i = _numero(linea.get("impuesto", 0.16), "impuesto")
        d = _numero(linea.get("descuento", 0), "descuento")
        if d > 100:
            raise ValueError("descuento fuera de rango")
        base = _redondear(p * c)
        impuesto = _redondear(base * i)
        bruto = _redondear(base + impuesto)
        neto = _redondear(bruto * (1 - d / 100))
        subtotal += base
        impuestos += impuesto
        descuentos += _redondear(bruto - neto)
        total += neto
    return {clave: float(_redondear(valor)) for clave, valor in
            dict(subtotal=subtotal, impuestos=impuestos, descuentos=descuentos, total=total).items()}
