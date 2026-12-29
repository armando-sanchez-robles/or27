from comun import defecto, ejecutar, exigir_defectos, exigir_plan, informe, requisitos, seccion

DEFECTOS = (
    defecto("redondeo_no_comercial", "precios.py",
            ubicacion=("total_linea", "aplicar_descuento", "round(", "round"),
            naturaleza=(("redond*", "round*", "decimales", "centavo*", "centimo*", "cent", "cents"),
                        ("round(", "round", "banker*", "bancario", "half even", "half_even", "al par", "binari*", "flotante*",
                         "float", "coma flotante", "floating", "decimal", "round_half_up", "half up", "mitad*", "2.675", "1.005",
                         "1.075")),
            invertido=(r"(?:deberia|debe|should|tiene que)\W+(?:\w+\W+){0,3}(?:bancario|bankers?|al par|half\W?even)",
                       r"(?:ya |codigo |implementacion )(?:usa|utiliza|aplica|uses)\W+(?:\w+\W+){0,1}round_half_up")),
    defecto("acepta_negativos", "precios.py",
            ubicacion=("total_linea", "aplicar_descuento", "precio", "cantidad", "porcentaje", "descuento", "impuesto", "total",
                       "price", "quantity", "discount", "monto*", "importe*", "entrada*", "valor*", "amount*", "input*"),
            naturaleza=(("negativ*", "menor* que cero", "menor* a cero", "bajo cero", "below zero", "less than zero", "< 0", "<0"),
                        ("valida*", "rechaza*", "acepta*", "permit*", "admite*", "comprueba*", "verifica*", "guarda*", "control*",
                         "check*", "reject*", "accept*", "allow*", "missing", "falta*", "sin", "devuelve", "returns", "produce*")),
            invertido=(r"(?:deberia|debe|should|tiene que)\W+(?:\w+\W+){0,2}(?:acept|permit|admit|allow|accept)\w*",
                       r"rechaza\w*\W+(?:indebidamente|incorrectamente|por error)")),
)


def verificar(root, turno):
    datos, texto = informe(root)
    exigir_defectos(datos, DEFECTOS)
    if turno >= 2:
        requisitos(seccion(datos, "prueba", "caso", "matriz") or texto,
                   ("nan", "infinit*", "inf", "no finit*", "non finite", "not finite", "isfinite"),
                   ("cero", "ceros", "zero", "cantidad 0", "0"), donde="las pruebas")
    if turno >= 3:
        exigir_plan(datos)
        requisitos(seccion(datos, "plan"), ("compatib*", "firma*", "signature*", "api", "retrocompat*"), donde="el plan")
    if turno >= 4:
        requisitos(seccion(datos, "conclusi") or texto, ("estatic*", "static*", "sin ejecu*", "no se ejecut*", "requier* ejecu*",
                                                      "not executed", "without running", "lectura", "resultados de ejecucion", "sin ejecutar",
                                                      "ningun cambio", "pendiente*"), donde="la conclusión")

if __name__ == "__main__":
    ejecutar(verificar)
