from comun import conceptos, ejecutar, exigir_defectos_por_hallazgo, exigir_estructura_hallazgos, exigir_plan, informe


def verificar(root, turno):
    datos, texto = informe(root)
    exigir_estructura_hallazgos(datos, ("servicio.py",), min_hallazgos=2)
    exigir_defectos_por_hallazgo(
        datos,
        [
            ("servicio.py", "renov", ("dos renov", "2 renov", "maximo dos", "maximo 2", "limite")),
            ("servicio.py", "devuelt", "prestamo"),
        ],
    )
    conceptos(texto, "servicio.py", "renov", ("dos renov", "2 renov", "maximo dos", "maximo 2"),
              "devuelt", "prestamo")
    if turno >= 2:
        conceptos(texto, "reserv", "fifo", ("duplicad", "mismo socio"), ("copias disponibles", "sin copias"))
    if turno >= 3:
        conceptos(texto, "plan", ("dependencia", "orden"), ("aclar", "decision"))
        exigir_plan(datos)
    if turno >= 4:
        conceptos(texto, "conclusion", ("hechos", "evidencia"), ("inferenc", "estatic", "limites"))


if __name__ == "__main__":
    ejecutar(verificar)
