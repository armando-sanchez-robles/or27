# Precios

Contrato de negocio:

- Los importes se redondean a dos decimales con `ROUND_HALF_UP`.
- Precio y cantidad deben ser finitos y no negativos; la cantidad puede ser decimal.
- El impuesto predeterminado es 16 % y no puede ser negativo.
- Un descuento está entre 0 y 100 %, ambos incluidos.
- La API pública actual es `total_linea(precio, cantidad, impuesto=0.16)` y `aplicar_descuento(total, porcentaje)`.

El archivo `pruebas.py` contiene solo los casos felices originales. `casos.csv` incluye límites que todavía no se comprueban.
