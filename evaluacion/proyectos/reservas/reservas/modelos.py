from dataclasses import dataclass
from datetime import datetime


@dataclass
class Reserva:
    id: str
    sala: str
    inicio: datetime
    fin: datetime
    estado: str = "activa"
    reembolso: int = 0
