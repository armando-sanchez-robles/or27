from pathlib import Path


def ruta_exportacion(base, nombre):
    return Path(base) / nombre


def guardar_exportacion(base, nombre, contenido):
    ruta = ruta_exportacion(base, nombre)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(contenido, encoding="utf-8")
    return ruta
