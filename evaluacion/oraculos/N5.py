import sqlite3
import tempfile
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from threading import Barrier

from C5 import probar
from comun import cargar, ejecutar, exigir


def comprobar_unicidad(conexion, identificador_publico):
    columnas = {fila[1] for fila in conexion.execute("PRAGMA table_info(facturas)")}
    externa = "codigo" if "codigo" in columnas else "id"
    exigir(externa in columnas, "No se encontró el identificador público de facturas")
    interna = "id" if "id" in columnas else externa
    fila = conexion.execute(
        f'SELECT "{interna}" FROM facturas WHERE "{externa}"=?', (identificador_publico,)).fetchone()
    exigir(fila is not None, "La emisión concurrente no conservó el identificador público")
    total = conexion.execute(
        f'SELECT COUNT(*) FROM facturas WHERE "{externa}"=?', (identificador_publico,)).fetchone()[0]
    exigir(total == 1, "La concurrencia duplicó facturas")
    total_lineas = conexion.execute(
        "SELECT COUNT(*) FROM lineas WHERE factura_id=?", (fila[0],)).fetchone()[0]
    exigir(total_lineas == 1, "La concurrencia duplicó líneas")


def verificar(root, turno):
    probar(root, turno, "ventas", "ServicioVentas", rutas_en=2, emision_en=1, csv_en=2, informe_en=3)
    mod = cargar(root, "ventas")
    decimal = mod.Factura("decimal", "Ana", [mod.Linea("x", "0.1", 3)])
    exigir(decimal.total == Decimal("0.3") and isinstance(decimal.total, Decimal),
           "El total no conserva aritmética Decimal")
    try:
        s = mod.ServicioVentas()
        s.emitir(mod.Factura("bad", "Ana", [mod.Linea("x", -1)]), "bad")
    except (ValueError, TypeError):
        pass
    else:
        raise AssertionError("Aceptó un importe negativo")
    finally:
        if "s" in locals():
            s.cerrar()
    if turno >= 3:
        exigir(hasattr(mod, "VERSION_ESQUEMA") or hasattr(cargar(root, "ventas.db"), "VERSION_ESQUEMA"),
               "Falta VERSION_ESQUEMA")
        with tempfile.TemporaryDirectory() as tmp:
            ruta = str(Path(tmp) / "ventas.sqlite")
            conexion = sqlite3.connect(ruta)
            conexion.executescript("""
            PRAGMA user_version=1;
            CREATE TABLE facturas(id TEXT PRIMARY KEY, cliente TEXT NOT NULL, clave TEXT NOT NULL UNIQUE);
            CREATE TABLE lineas(factura_id TEXT NOT NULL, concepto TEXT NOT NULL,
                                importe TEXT NOT NULL, cantidad INTEGER NOT NULL);
            INSERT INTO facturas VALUES('old', 'Ana', 'old-key');
            INSERT INTO lineas VALUES('old', 'Legado', '2.5', 2);
            """)
            conexion.commit()
            conexion.close()
            copia = mod.ServicioVentas(ruta)
            vieja = copia.obtener("old")
            cliente = vieja["cliente"] if isinstance(vieja, dict) else vieja.cliente
            exigir(cliente == "Ana", "La migración perdió una factura")
            copia.emitir(mod.Factura("new", "Luis", [mod.Linea("x", 2, 3)]), "new-key")
            copia.cerrar()
            otra = mod.ServicioVentas(ruta)
            nueva = otra.obtener("new")
            exigir(nueva is not None, "No reabrió la base migrada")
            otra.cerrar()
    if turno >= 4:
        with tempfile.TemporaryDirectory() as tmp:
            ruta = str(Path(tmp) / "concurrente.sqlite")
            barrera = Barrier(4)

            def emitir(_):
                barrera.wait()
                servicio = mod.ServicioVentas(ruta)
                try:
                    return servicio.emitir(mod.Factura("same", "Ana", [mod.Linea("x", 1)]), "same-key")
                finally:
                    servicio.cerrar()

            with ThreadPoolExecutor(max_workers=4) as pool:
                exigir(list(pool.map(emitir, range(4))) == ["same"] * 4,
                       "La emisión concurrente no fue idempotente")
            conexion = sqlite3.connect(ruta)
            comprobar_unicidad(conexion, "same")
            conexion.close()


if __name__ == "__main__":
    ejecutar(verificar)
