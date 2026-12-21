from datetime import timezone


def normalizar(valor):
    return valor.replace(tzinfo=timezone.utc)


def se_solapan(a_inicio, a_fin, b_inicio, b_fin):
    return a_inicio <= b_fin and b_inicio <= a_fin


def validar_intervalo(inicio, fin):
    return inicio < fin
