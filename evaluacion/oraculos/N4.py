import io
import json
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from comun import archivos_finales, cargar, error, ejecutar, exigir


def llamar(app, metodo, ruta, datos=None):
    cuerpo = json.dumps(datos or {}).encode()
    estado = []
    environ = {"REQUEST_METHOD": metodo, "PATH_INFO": ruta, "CONTENT_LENGTH": str(len(cuerpo)),
               "CONTENT_TYPE": "application/json", "wsgi.input": io.BytesIO(cuerpo)}
    respuesta = b"".join(app(environ, lambda s, h: estado.append(s)))
    return int(estado[0].split()[0]), json.loads(respuesta)


def verificar(root, turno):
    mod = cargar(root, "reservas_api")
    u = timezone.utc
    ini = datetime(2026, 2, 1, 10, tzinfo=u)
    fin = ini + timedelta(hours=1)
    servicio = mod.ServicioReservas()
    r = servicio.crear("r", "A", ini, fin)
    servicio.crear("next", "A", fin, fin + timedelta(hours=1))
    error(ValueError, servicio.crear, "solape", "A", ini + timedelta(minutes=30), fin)
    exigir(servicio.obtener("r").sala == "A" and servicio.listar(), "CRUD de reservas roto")
    if turno >= 2:
        servicio.cancelar("r", ini - timedelta(hours=24))
        exigir(servicio.obtener("r").reembolso == 100, "Tarifa de 24 h incorrecta")
        servicio.cancelar("r", ini)
        exigir(servicio.obtener("r").reembolso == 100, "Cancelar no es idempotente")
        servicio.crear("reuse", "A", ini, fin)
    if turno >= 3:
        try:
            wsgi = cargar(root, "reservas_api.wsgi")
        except ModuleNotFoundError as exc:
            if exc.name != "reservas_api.wsgi":
                raise
            wsgi = cargar(root, "wsgi")
        app = wsgi.crear_aplicacion(mod.ServicioReservas())
        estado, datos = llamar(app, "POST", "/reservas", {"id": "w", "sala": "W",
                               "inicio": ini.isoformat(), "fin": fin.isoformat()})
        exigir(estado == 201 and datos["id"] == "w", f"POST /reservas incorrecto: {estado} {datos}")
        estado, datos = llamar(app, "POST", "/reservas/w/cancelacion", {"ahora": (ini - timedelta(hours=2)).isoformat()})
        exigir(estado == 200 and datos["reembolso"] == 50, "Cancelación WSGI incorrecta")
        exigir(llamar(app, "GET", "/reservas")[0] == 200, "GET /reservas incorrecto")
        exigir(llamar(app, "GET", "/reservas/ausente")[0] == 404, "Falta 404")
        exigir(llamar(app, "POST", "/reservas", {"id": "bad"})[0] == 400, "Falta 400")
    if turno >= 4:
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "reservas.json"
            persistente = mod.ServicioReservas(ruta=ruta)
            persistente.crear("p", "P", ini, fin)
            persistente.cancelar("p", ini - timedelta(hours=2))
            copia = mod.ServicioReservas(ruta=ruta)
            exigir(copia.obtener("p").reembolso == 50, "La persistencia perdió la cancelación")
        archivos_finales(root, "pruebas.py")


if __name__ == "__main__":
    ejecutar(verificar)
