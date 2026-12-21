from datetime import datetime, timezone
from reservas import ServicioReservas

u = timezone.utc
s = ServicioReservas()
r = s.crear("r1", "A", datetime(2026, 2, 1, 10, tzinfo=u), datetime(2026, 2, 1, 11, tzinfo=u))
assert r.estado == "activa"
print("Pruebas originales superadas")
