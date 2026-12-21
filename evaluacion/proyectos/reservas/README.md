# Reservas

Los intervalos son semiabiertos `[inicio, fin)`: una reserva puede empezar exactamente cuando termina otra. Los valores sin zona horaria se interpretan como UTC; los valores con zona se convierten a UTC conservando el instante.

Política de cancelación: 100 % con 24 horas o más, 50 % con 2 horas o más y menos de 24, y 0 % con menos de 2 horas. Los límites exactos pertenecen a la mejor tarifa. Cancelar es idempotente y conserva el primer reembolso calculado.

El formato JSON debe seguir leyendo registros antiguos sin `estado` ni `reembolso`. La exportación incluye ambos campos y conserva la zona horaria.
