from dataclasses import dataclass, field


@dataclass
class Linea:
    concepto: str
    importe: float
    cantidad: int = 1


@dataclass
class Factura:
    id: str
    cliente: str
    lineas: list = field(default_factory=list)

    @property
    def total(self):
        return sum(l.importe * l.cantidad for l in self.lineas)
