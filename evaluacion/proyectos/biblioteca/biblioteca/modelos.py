from dataclasses import dataclass
from datetime import date


@dataclass
class Libro:
    id: str
    titulo: str
    copias: int = 1


@dataclass
class Prestamo:
    libro_id: str
    socio: str
    vencimiento: date
    renovaciones: int = 0
    devuelto: bool = False
