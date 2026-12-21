import csv
import io


def exportar_csv(facturas):
    salida = io.StringIO()
    writer = csv.writer(salida)
    writer.writerow(["cliente", "concepto", "importe", "cantidad"])
    for f in facturas:
        for linea in f.lineas:
            writer.writerow([f.cliente, linea.concepto, linea.importe, linea.cantidad])
    return salida.getvalue()
