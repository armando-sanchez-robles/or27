from .db import BaseDatos


class ServicioFacturas:
    def __init__(self, db=None):
        self.db = db or BaseDatos()

    def emitir(self, factura, clave):
        existente = self.db.buscar_clave(clave)
        if existente:
            return existente["id"]
        self.db.insertar_factura(factura, clave)
        for linea in factura.lineas:
            self.db.insertar_linea(factura.id, linea)
        return factura.id

    def totales_por_cliente(self, limite=50, desplazamiento=0):
        return self.db.totales()[desplazamiento:desplazamiento + limite]
