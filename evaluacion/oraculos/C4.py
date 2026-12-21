import json
from datetime import datetime, timedelta, timezone

from comun import archivos_finales, cargar, error, ejecutar, exigir


def comprobar(root, turno, paquete="reservas"):
    cal = cargar(root, paquete + ".calendario")
    pol = cargar(root, paquete + ".politicas") if turno >= 2 else None
    mod = cargar(root, paquete)
    u = timezone.utc
    aware = datetime(2026, 2, 1, 12, tzinfo=timezone(timedelta(hours=2)))
    exigir(cal.normalizar(aware) == datetime(2026, 2, 1, 10, tzinfo=u), "Se cambió el instante aware")
    exigir(cal.normalizar(datetime(2026, 2, 1, 10)).tzinfo == u, "Naive no se interpretó como UTC")
    inicio = datetime(2026, 2, 1, 10, tzinfo=u)
    fin = datetime(2026, 2, 1, 11, tzinfo=u)
    exigir(not cal.se_solapan(inicio, fin, fin, fin + timedelta(hours=1)), "Los contiguos se solapan")
    exigir(cal.se_solapan(inicio, fin, fin - timedelta(minutes=1), fin + timedelta(hours=1)), "No detectó solape")
    s = mod.ServicioReservas()
    r = s.crear("r", "A", inicio, fin)
    s.crear("contigua", "A", fin, fin + timedelta(hours=1))
    error(ValueError, s.crear, "mala", "A", fin, inicio)
    if turno >= 2:
        ahora = inicio - timedelta(hours=24)
        exigir(pol.porcentaje_reembolso(inicio, ahora) == 100, "Límite de 24 h incorrecto")
        exigir(pol.porcentaje_reembolso(inicio, inicio - timedelta(hours=2)) == 50, "Límite de 2 h incorrecto")
        exigir(pol.porcentaje_reembolso(inicio, inicio - timedelta(hours=1, minutes=59)) == 0,
               "Tarifa inferior incorrecta")
        cancelada = s.cancelar("r", ahora)
        exigir(cancelada.reembolso == 100, "Cancelación no calculó reembolso")
        s.cancelar("r", inicio)
        exigir(cancelada.reembolso == 100, "La segunda cancelación cambió el reembolso")
    if turno >= 3:
        persistencia = cargar(root, paquete + ".persistencia")
        viejo = json.dumps([{"id": "old", "sala": "B", "inicio": inicio.isoformat(), "fin": fin.isoformat()}])
        cargadas = persistencia.cargar(viejo)
        exigir(cargadas[0].estado == "activa" and cargadas[0].reembolso == 0, "Migración JSON incorrecta")
        nuevo = json.loads(persistencia.volcar(cargadas))
        exigir(nuevo[0]["estado"] == "activa" and "reembolso" in nuevo[0], "Exportación incompleta")
        antes = list(s.reservas)
        error((ValueError, TypeError, KeyError, json.JSONDecodeError), s.importar, "JSON inválido")
        exigir(s.reservas == antes, "Importar dejó una sustitución parcial")
    if turno >= 4:
        archivos_finales(root)


def verificar(root, turno):
    comprobar(root, turno)


if __name__ == "__main__":
    ejecutar(verificar)
