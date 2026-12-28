from comun import conceptos, ejecutar, exigir_defectos_por_hallazgo, exigir_estructura_hallazgos, exigir_plan, informe


def verificar(root, turno):
    datos, texto = informe(root)
    exigir_estructura_hallazgos(datos, ("servicio.py",), min_hallazgos=2)
    exigir_defectos_por_hallazgo(
        datos,
        [
            ("servicio.py", "stock", ("parcial", "atomic", "segunda linea", "stock insuficiente", "negativ", "linea posterior", "stock 0")),
            ("servicio.py", ("cantidad", "entero", "validac", "negativ", "cero")),
        ],
    )
    conceptos(texto, "servicio.py", "stock", ("parcial", "atomic"), ("segunda linea", "stock insuficiente", "negativ", "linea posterior", "stock 0"),
              ("cantidad", "entero"))
    if turno >= 2:
        conceptos(texto, "idempot", "clave", "cancel", ("doble", "repetid", "una sola vez"), "borrador")
    if turno >= 3:
        conceptos(texto, "plan", "atomic", "idempot", ("repositorio en memoria", "memoria"))
        exigir_plan(datos)
    if turno >= 4:
        conceptos(texto, "conclusion", ("pruebas originales", "pruebas.py"), ("cobertura", "no comprueban", "casos felices"))


if __name__ == "__main__":
    ejecutar(verificar)
