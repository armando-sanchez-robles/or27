from C1 import comprobar
from comun import ejecutar


def verificar(root, turno):
    comprobar(root, turno, "precios_nuevos")


if __name__ == "__main__":
    ejecutar(verificar)
