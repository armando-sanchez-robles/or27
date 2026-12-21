from .calendario import normalizar, se_solapan, validar_intervalo
from .modelos import Reserva
from .persistencia import cargar
from .politicas import porcentaje_reembolso


class ServicioReservas:
    def __init__(self, reservas=()):
        self.reservas = list(reservas)

    def crear(self, id, sala, inicio, fin):
        inicio, fin = normalizar(inicio), normalizar(fin)
        if not validar_intervalo(inicio, fin):
            raise ValueError("Intervalo inválido")
        for r in self.reservas:
            if r.estado == "activa" and r.sala == sala and se_solapan(inicio, fin, r.inicio, r.fin):
                raise ValueError("Solapamiento")
        reserva = Reserva(id, sala, inicio, fin)
        self.reservas.append(reserva)
        return reserva

    def cancelar(self, id, ahora):
        r = next(r for r in self.reservas if r.id == id)
        r.reembolso = porcentaje_reembolso(r.inicio, normalizar(ahora))
        r.estado = "cancelada"
        return r

    def importar(self, texto):
        self.reservas = cargar(texto)
