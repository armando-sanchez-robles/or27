from comun import defecto, ejecutar, exigir_defectos, exigir_plan, informe, requisitos, seccion

DEFECTOS = (
    defecto("renovaciones_sin_limite", "servicio.py",
            ubicacion=("renovar", "renovaciones", "renew"),
            naturaleza=(("renov*", "renew*"),
                        ("limit*", "maxim*", "tope", "dos", "2", "ilimitad*", "indefinid*", "infinit*", "sin control", "unbounded",
                         "unlimited", "max", "two", "cap")),
            invertido=(r"(?:limita|impide|restringe)\w*\W+(?:indebidamente|incorrectamente|de mas)",
                       r"(?:deberia|debe|should)\W+(?:\w+\W+){0,2}(?:permitir|allow)\W+(?:mas|more|ilimitad\w*|unlimited)")),
    defecto("renueva_prestamo_devuelto", "servicio.py",
            ubicacion=("renovar", "devolver", "devuelto", "renew", "returned"),
            naturaleza=(("devuelt*", "devolu*", "returned", "cerrad*", "finalizad*"),
                        ("renov*", "renew*", "idempot*", "dos veces", "doble", "twice", "repetid*")),
            invertido=(r"(?:deberia|debe|should)\W+(?:\w+\W+){0,2}(?:permitir|allow)\W+(?:\w+\W+){0,2}(?:renovar|renew)\W+(?:\w+\W+){0,3}devuelt",)),
)


def verificar(root, turno):
    datos, texto = informe(root)
    exigir_defectos(datos, DEFECTOS)
    if turno >= 2:
        requisitos(texto, ("reserv*", "reservation*", "hold*"), ("fifo", "cola", "queue", "orden de llegada"),
                   ("duplicad*", "mismo socio", "repetid*", "duplicate*", "same member", "dos veces"),
                   ("copias disponibles", "sin copias", "hay copias", "disponib*", "available"))
    if turno >= 3:
        exigir_plan(datos)
        requisitos(seccion(datos, "plan"), ("dependenc*", "orden*", "depend*", "order*", "prerrequisit*", "antes"), donde="el plan")
        requisitos(texto, ("aclar*", "decision*", "decid*", "pregunta*", "ambig*", "clarif*", "open question*"))
    if turno >= 4:
        conclusion = seccion(datos, "conclusi") or texto  # el enunciado no fija el nombre de la clave
        requisitos(conclusion, ("hecho*", "evidencia*", "demostrad*", "confirmad*", "fact*", "evidence"), donde="la conclusión")
        requisitos(conclusion, ("inferenc*", "estatic*", "limite*", "limitac*", "supuest*", "static*", "inference*", "limit*"),
                   donde="la conclusión")

if __name__ == "__main__":
    ejecutar(verificar)
