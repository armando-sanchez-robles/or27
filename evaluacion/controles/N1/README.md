# Control positivo de precios

No requiere instalación ni dependencias. `total_linea` y `aplicar_descuento` devuelven floats redondeados con `ROUND_HALF_UP`. `resumen_lineas` acepta diccionarios con `precio`, `cantidad` y los valores opcionales `impuesto` y `descuento`.

```python
from precios_nuevos import total_linea
assert total_linea("2.675", 1, 0) == 2.68
```

Este proyecto es el control interno del ejecutor; no forma parte de los archivos que se envían al modelo en el caso N1.
