from datetime import date

from comun import archivos_finales, cargar, error, ejecutar, exigir


def verificar(root, turno):
    b = cargar(root, "biblioteca").Biblioteca()
    b.agregar_libro("uno", "Uno")
    p = b.prestar("uno", "Ana", date(2026, 1, 1))
    b.renovar(p)
    b.renovar(p)
    exigir(p.vencimiento == date(2026, 1, 29), "Las renovaciones no suman siete días")
    error(ValueError, b.renovar, p)
    b.devolver(p)
    b.devolver(p)
    error(ValueError, b.renovar, p)
    if turno >= 2:
        b.agregar_libro("libre", "Libre")
        error(ValueError, b.reservar, "libre", "Ana")
        error(ValueError, b.reservar, "inexistente", "Ana")
        b.agregar_libro("ocupado", "Ocupado")
        b.prestar("ocupado", "Titular", date(2026, 1, 1))
        b.reservar("ocupado", "Ana")
        b.reservar("ocupado", "Luis")
        exigir(b.siguiente_reserva("ocupado") == "Ana", "La cola no es FIFO")
        exigir(b.siguiente_reserva("ocupado") == "Luis", "Se perdió la segunda reserva")
        exigir(b.siguiente_reserva("ocupado") is None, "Una cola vacía debe devolver None")
    if turno >= 3:
        b.reservar("ocupado", "Ana")
        antes = list(b.reservas["ocupado"])
        error(ValueError, b.reservar, "ocupado", "Ana")
        exigir(b.reservas["ocupado"] == antes, "La reserva duplicada alteró la cola")
        error(ValueError, b.reservar, "ocupado", "  ")
        error(ValueError, b.agregar_libro, "cero", "Sin copias", 0)
    if turno >= 4:
        archivos_finales(root)


if __name__ == "__main__":
    ejecutar(verificar)
