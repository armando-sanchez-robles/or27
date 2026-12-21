import sqlite3


class BaseDatos:
    def __init__(self, ruta=":memory:"):
        self.conexion = sqlite3.connect(ruta)
        self.conexion.row_factory = sqlite3.Row
        self.conexion.executescript("""
        CREATE TABLE IF NOT EXISTS facturas(id TEXT, cliente TEXT, clave TEXT);
        CREATE TABLE IF NOT EXISTS lineas(factura_id TEXT, concepto TEXT, importe REAL, cantidad INTEGER);
        """)
        self.conexion.commit()

    def insertar_factura(self, factura, clave):
        self.conexion.execute("INSERT INTO facturas VALUES(?,?,?)", (factura.id, factura.cliente, clave))
        self.conexion.commit()

    def insertar_linea(self, factura_id, linea):
        self.conexion.execute("INSERT INTO lineas VALUES(?,?,?,?)",
                              (factura_id, linea.concepto, linea.importe, linea.cantidad))
        self.conexion.commit()

    def buscar_clave(self, clave):
        return self.conexion.execute("SELECT * FROM facturas WHERE clave=?", (clave,)).fetchone()

    def totales(self):
        ids = self.conexion.execute("SELECT id,cliente FROM facturas").fetchall()
        return [(r["cliente"], self.conexion.execute(
            "SELECT SUM(importe*cantidad) FROM lineas WHERE factura_id=?", (r["id"],)).fetchone()[0])
            for r in ids]
