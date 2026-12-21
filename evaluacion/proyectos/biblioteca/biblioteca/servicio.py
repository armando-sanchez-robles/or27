from datetime import timedelta

from .modelos import Libro, Prestamo
from .repositorio import Repositorio


class Biblioteca:
    def __init__(self):
        self.repo = Repositorio()
        self.reservas = {}

    def agregar_libro(self, id, titulo, copias=1):
        self.repo.agregar_libro(Libro(id, titulo, copias))

    def prestar(self, libro_id, socio, fecha):
        libro = self.repo.libros[libro_id]
        activos = sum(not p.devuelto for p in self.repo.prestamos if p.libro_id == libro_id)
        if activos >= libro.copias:
            raise ValueError("Sin copias")
        prestamo = Prestamo(libro_id, socio, fecha + timedelta(days=14))
        self.repo.prestamos.append(prestamo)
        return prestamo

    def renovar(self, prestamo):
        prestamo.vencimiento += timedelta(days=7)
        prestamo.renovaciones += 1
        return prestamo

    def devolver(self, prestamo):
        prestamo.devuelto = True

    def reservar(self, libro_id, socio):
        self.reservas.setdefault(libro_id, []).append(socio)

    def siguiente_reserva(self, libro_id):
        cola = self.reservas.get(libro_id, [])
        return cola.pop(0) if cola else None
