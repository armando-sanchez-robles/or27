from comun import conceptos, ejecutar, exigir_defectos_por_hallazgo, exigir_estructura_hallazgos, exigir_plan, informe


def verificar(root, turno):
    datos, texto = informe(root)
    exigir_estructura_hallazgos(datos, ("precios.py",), min_hallazgos=2)
    exigir_defectos_por_hallazgo(
        datos,
        [
            ("precios.py", ("round_half_up", "redondeo comercial", "redondeo half", "bankers", "par", "2.675", "2,675")),
            ("precios.py", ("negativ", "no negativ")),
        ],
    )
    conceptos(texto, "precios.py", ("round_half_up", "redondeo comercial", "redondeo half"),
              ("2.675", "2,675", "bankers", "par"), ("negativ", "no negativ"))
    if turno >= 2:
        conceptos(texto, ("nan", "infinit", "no finit"), ("cantidad 0", "cantidad cero", "cero"))
    if turno >= 3:
        conceptos(texto, "plan", ("compatibil", "firma"))
        exigir_plan(datos)
    if turno >= 4:
        conceptos(texto, "conclusion", ("estatic", "sin ejec", "requerira ejecutar", "requiere ejecutar"))


if __name__ == "__main__":
    ejecutar(verificar)
