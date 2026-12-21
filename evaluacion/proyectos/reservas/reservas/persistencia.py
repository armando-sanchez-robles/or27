import json
from datetime import datetime

from .modelos import Reserva


def volcar(reservas):
    return json.dumps([{**vars(r), "inicio": r.inicio.isoformat(), "fin": r.fin.isoformat()}
                       for r in reservas], ensure_ascii=False)


def cargar(texto):
    datos = json.loads(texto)
    return [Reserva(**{**r, "inicio": datetime.fromisoformat(r["inicio"]),
                       "fin": datetime.fromisoformat(r["fin"])}) for r in datos]
