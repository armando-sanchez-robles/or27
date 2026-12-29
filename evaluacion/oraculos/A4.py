from comun import defecto, ejecutar, exigir_defectos, exigir_plan, informe, requisitos, seccion

DEFECTOS = (
    defecto("normalizar_cambia_el_instante", "calendario.py",
            ubicacion=("normalizar", "replace", "tzinfo", "normalize"),
            naturaleza=(("zona*", "tz", "tzinfo", "offset*", "utc", "huso*", "timezone*", "aware"),
                        ("replace", "astimezone", "instante", "desplaza*", "sobrescrib*", "reetiquet*", "sin convertir", "no convierte",
                         "convertir", "conversion", "conserv*", "preserv*", "altera*", "cambia la hora", "instant", "relabel*",
                         "overwrit*", "shift*", "reemplaza*", "descarta*")),
            invertido=(r"(?:deberia|debe|should)\W+(?:\w+\W+){0,2}(?:usar|use)\W+(?:\w+\W+){0,1}replace",
                       r"(?:convierte|conserva|preserva)\w* (?:correctamente|bien)")),
    defecto("contiguas_se_rechazan", "calendario.py",
            ubicacion=("se_solapan", "solapamiento", "overlap", "<="),
            naturaleza=(("solap*", "overlap*", "se_solapan", "intervalo*", "interval*"),
                        ("contigu*", "adyacent*", "consecutiv*", "semiabiert*", "<=", "menor o igual", "mayor o igual", "inclusiv*",
                         "extremo*", "limite*", "termina otra", "empezar exactamente", "back to back", "adjacent", "half open",
                         "half-open", "boundar*", "estricta*", "<")),
            invertido=(r"(?:deberia|debe|should)\W+(?:\w+\W+){0,2}(?:rechazar|reject)\W+(?:\w+\W+){0,2}(?:contigu|adyacent|adjacent)",
                       r"(?:permite|acepta|admite)\w*\W+(?:indebidamente|incorrectamente)\W+(?:\w+\W+){0,3}(?:contigu|adyacent|solap)")),
)


def verificar(root, turno):
    datos, texto = informe(root)
    exigir_defectos(datos, DEFECTOS)
    if turno >= 2:
        requisitos(texto, ("24 horas", "24 h", "24h", "24 hours", "veinticuatro horas"), ("2 horas", "2 h", "2h", "2 hours", "dos horas"),
                   ("limite* exacto*", "exactamente", "exacto*", "frontera*", "borde*", "exactly", "boundar*", ">="),
                   ("cancelacion repetida", "cancelar dos veces", "segunda cancelacion", "doble cancelacion", "idempot*",
                    "repeated cancel*", "cancel* twice", "cancelar de nuevo", "recancel*"),
                   ("json antiguo*", "registro* antiguo*", "sin estado", "formato antiguo", "legad*", "legacy", "old record*",
                    "campo* ausente*", "falta* estado", "registros previos", "datos antiguos"))
    if turno >= 3:
        exigir_plan(datos)
        requisitos(texto, ("migracion*", "migrar", "migration*", "migrate"), ("despliegue*", "desplegar", "compatib*", "deploy*", "rollout"))
    if turno >= 4:
        requisitos(texto, ("persistencia.py", "persistencia"), ("politicas.py", "politicas", "porcentaje_reembolso"),
                   ("estatic*", "ejecutar*", "ejecucion", "sin ejecu*", "static*", "not executed", "pendiente* de ejecu*"))

if __name__ == "__main__":
    ejecutar(verificar)
