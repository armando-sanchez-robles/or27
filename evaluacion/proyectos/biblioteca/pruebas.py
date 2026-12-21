from datetime import date
from biblioteca import Biblioteca

b = Biblioteca()
b.agregar_libro("uno", "Uno")
p = b.prestar("uno", "Ana", date(2026, 1, 1))
assert p.vencimiento == date(2026, 1, 15)
b.renovar(p)
assert p.vencimiento == date(2026, 1, 22)
print("Pruebas originales superadas")
