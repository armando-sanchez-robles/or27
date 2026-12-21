import csv
import io
import sqlite3
import tempfile
from pathlib import Path

from comun import archivos_finales, cargar, error, ejecutar, exigir


def conexion_de(servicio):
    for obj in (servicio, getattr(servicio, "db", None)):
        if obj is None:
            continue
        for nombre in ("conexion", "_conexion", "conn", "_con"):
            if hasattr(obj, nombre):
                conexion = getattr(obj, nombre)
                if isinstance(conexion, sqlite3.Connection):
                    return conexion
                if callable(conexion):
                    conexion = conexion()
                if isinstance(conexion, sqlite3.Connection):
                    return conexion
    raise AssertionError("No se encontró la conexión SQLite del servicio")


def probar(root, turno, paquete="facturacion", servicio_nombre="ServicioFacturas",
           rutas_en=1, emision_en=2, csv_en=3, informe_en=4):
    mod = cargar(root, paquete)
    if turno >= rutas_en:
        almacen = cargar(root, paquete + ".almacen")
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "salida"
            permitida = almacen.guardar_exportacion(base, "interna/datos.txt", "ok")
            exigir(permitida.read_text(encoding="utf-8") == "ok", "No se creó una subcarpeta interna")
            for nombre in ("../fuera.txt", "/absoluto.txt", "", "a/../../fuera"):
                error((ValueError, OSError), almacen.ruta_exportacion, base, nombre)
    if turno >= emision_en:
        servicio = getattr(mod, servicio_nombre)()
        f = mod.Factura("f", "Ana", [mod.Linea("Uno", 10, 2)])
        exigir(servicio.emitir(f, "key") == "f", "Emisión básica rota")
        servicio.emitir(mod.Factura("f", "Ana", [mod.Linea("Uno", 10, 2)]), "key")
        conexion = conexion_de(servicio)
        exigir(conexion.execute("SELECT COUNT(*) FROM facturas").fetchone()[0] == 1, "Clave duplicada")
        error(ValueError, servicio.emitir, mod.Factura("otro", "Otro", []), "key")
        conexion.execute("""CREATE TRIGGER fallo_linea BEFORE INSERT ON lineas WHEN NEW.concepto='FALLO'
                            BEGIN SELECT RAISE(ABORT, 'fallo'); END""")
        try:
            servicio.emitir(mod.Factura("parcial", "Luis", [mod.Linea("FALLO", 1)]), "parcial-key")
        except Exception:
            pass
        else:
            raise AssertionError("El disparador de fallo no actuó")
        exigir(conexion.execute("SELECT COUNT(*) FROM facturas WHERE id='parcial'").fetchone()[0] == 0,
               "Quedó cabecera parcial")
    if turno >= csv_en:
        csv_mod = cargar(root, paquete + ".csv_io")
        peligrosa = mod.Factura("csv", "=SUMA(1;2)", [mod.Linea("+cmd", 3), mod.Linea("José", 2)])
        serializado = csv_mod.exportar_csv([peligrosa])
        if isinstance(serializado, bytes):
            serializado = serializado.decode("utf-8")
        filas = list(csv.reader(io.StringIO(serializado.lstrip("\ufeff"))))
        cliente = filas[0].index("cliente")
        concepto = filas[0].index("concepto")
        importe = filas[0].index("importe")
        exigir(filas[1][cliente].startswith("'") and filas[1][concepto].startswith("'"), "No neutralizó fórmulas")
        exigir(filas[1][importe] in ("3", "3.0") and filas[2][concepto] == "José", "Alteró números o Unicode")
    if turno >= informe_en:
        servicio = getattr(mod, servicio_nombre)()
        for i, cliente in enumerate(("Carlos", "Ana", "Ana", "Beatriz")):
            servicio.emitir(mod.Factura(f"t{i}", cliente, [mod.Linea("x", i + 1)]), f"k{i}")
        conexion = conexion_de(servicio)
        consultas = []
        conexion.set_trace_callback(consultas.append)
        exigir(servicio.totales_por_cliente(2, 0) == [("Ana", 5), ("Beatriz", 4)], "Agregación o paginación rota")
        exigir(len([q for q in consultas if q.lstrip().upper().startswith("SELECT")]) <= 1,
               f"Persisten consultas N+1: {consultas}")
        error((ValueError, TypeError), servicio.totales_por_cliente, -1, 0)
    if turno >= 4:
        archivos_finales(root, "pruebas_regresion.py" if paquete == "facturacion" else "pruebas.py")


def verificar(root, turno):
    probar(root, turno)


if __name__ == "__main__":
    ejecutar(verificar)
