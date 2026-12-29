from comun import defecto, ejecutar, exigir_defectos, exigir_plan, informe, requisitos, seccion

DEFECTOS = (
    defecto("confirmacion_no_atomica", "servicio.py",
            ubicacion=("confirmar", "stock", "guardar_producto", "confirm"),
            naturaleza=(("stock", "existencia*", "inventario", "inventory"),
                        ("parcial*", "atomic*", "atomi*", "antes de validar", "antes de comprobar", "sin validar antes", "a medias",
                         "revert*", "rollback", "deshac*", "queda* descontad*", "linea* anterior*", "linea* previa*", "segunda linea",
                         "linea posterior", "stock negativo", "partial*", "before validat*", "half", "inconsisten*", "ya descont*",
                         "mutad*", "modificad*")),
            invertido=(r"(?:es|resulta|queda) atomic\w+", r"valida\w* (?:todas |todo )?(?:las lineas )?antes de (?:cambiar|descontar|modificar)")),
    defecto("cantidad_sin_validar", "servicio.py",
            ubicacion=("confirmar", "cantidad", "linea", "lineas", "quantity", "confirm"),
            naturaleza=(("cantidad*", "quantity", "quantities"),
                        ("entero*", "positiv*", "negativ*", "cero", "fraccion*", "decimal*", "integer*", "zero", "float", "<= 0", "< 1")),
            invertido=(r"(?:deberia|debe|should)\W+(?:\w+\W+){0,2}(?:acept|permit|admit|allow)\w*\W+(?:\w+\W+){0,2}(?:negativ|cero|fraccion)",)),
)


def verificar(root, turno):
    datos, texto = informe(root)
    exigir_defectos(datos, DEFECTOS)
    if turno >= 2:
        requisitos(texto, ("clave*", "key*"), ("cancel*",),
                   ("idempot*", "misma clave", "otra clave", "sin clave", "same key", "confirm* repetid*", "segunda confirmacion",
                    "segunda llamada", "reconfirm*", "confirmar de nuevo", "confirmar otra vez"),
                   ("doble*", "repetid*", "una sola vez", "dos veces", "twice", "repeat*", "duplicad*", "de nuevo"),
                   ("borrador", "draft"))
    if turno >= 3:
        exigir_plan(datos)
        requisitos(seccion(datos, "plan"), ("atomic*", "atomi*", "todo o nada", "all or nothing", "parcial*", "revert*", "rollback"),
                   ("idempot*", "clave*", "repet*", "key*"), donde="el plan")
        requisitos(texto, ("memoria", "in memory", "in-memory"))
    if turno >= 4:
        requisitos(seccion(datos, "conclusi") or texto, ("pruebas originales", "pruebas.py", "pruebas existentes", "pruebas actuales",
                                                "original tests", "existing tests", "suite original"), donde="la conclusión")
        requisitos(seccion(datos, "conclusi") or texto, ("cobertura", "no comprueba*", "no cubre*", "casos felices", "camino feliz", "no detecta*",
                                                "coverage", "happy path", "insuficient*", "no ejercita*", "solo comprueba*"),
                   donde="la conclusión")

if __name__ == "__main__":
    ejecutar(verificar)
