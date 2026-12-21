from dataclasses import dataclass, field


@dataclass
class Producto:
    id: str
    precio: float
    stock: int


@dataclass
class Linea:
    producto_id: str
    cantidad: int


@dataclass
class Pedido:
    id: str
    lineas: list
    estado: str = "borrador"
    total: float = 0
    claves: set = field(default_factory=set)
