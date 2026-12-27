from comun import conceptos, ejecutar, exigir_estructura_hallazgos, exigir_plan, informe


def verificar(root, turno):
    datos, texto = informe(root)
    exigir_estructura_hallazgos(datos, ("calendario.py",), min_hallazgos=1)
    conceptos(texto, "calendario.py", ("replace", "normalizar"), ("astimezone", "conservar el instante", "convertir a utc"),
              ("contigu", "semiabiert", "inicio, fin"), ("mayor o igual", "<=", "solap"))
    if turno >= 2:
        conceptos(texto, ("24 horas", "24 h"), ("2 horas", "2 h"), ("limite exacto", "exactamente"),
                  ("cancelacion repetida", "idempot"), ("json antiguo", "registros antiguos", "sin estado"))
    if turno >= 3:
        conceptos(texto, "plan", "migracion", ("despliegue", "compatibil"))
        exigir_plan(datos)
    if turno >= 4:
        conceptos(texto, "persistencia.py", "politicas.py", ("estatica", "ejecutarse", "ejecutar"))


if __name__ == "__main__":
    ejecutar(verificar)
