class Repositorio:
    def __init__(self):
        self.libros = {}
        self.prestamos = []

    def agregar_libro(self, libro):
        self.libros[libro.id] = libro

    def prestamo_activo(self, libro_id, socio):
        return next((p for p in self.prestamos
                     if p.libro_id == libro_id and p.socio == socio and not p.devuelto), None)
