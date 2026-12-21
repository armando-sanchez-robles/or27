def porcentaje_reembolso(inicio, ahora):
    horas = (inicio - ahora).total_seconds() / 3600
    if horas > 24:
        return 100
    if horas > 2:
        return 50
    return 0
