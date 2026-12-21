import json
import tempfile
from pathlib import Path

from comun import archivos_finales, cargar, error, ejecutar, exigir


def verificar(root, turno):
    modulo = cargar(root, "agenda")
    agenda = modulo.Agenda()
    agenda.agregar("a", "José Álvarez", "ANA@Example.com", "123")
    exigir(agenda.obtener("a").nombre == "José Álvarez", "No se conservó el contacto")
    error(ValueError, agenda.agregar, "b", "Otra", "ana@example.com")
    exigir([c.id for c in agenda.buscar("jose")] == ["a"], "La búsqueda debe ignorar tildes")
    exigir(agenda.buscar("EXAMPLE"), "La búsqueda debe ignorar mayúsculas")
    if turno >= 2:
        agenda.agregar("b", "Beatriz", "bea@example.com")
        agenda.actualizar("a", telefono="456", email="jose@example.com")
        exigir(agenda.obtener("a").telefono == "456", "No se actualizó teléfono")
        antes = vars(agenda.obtener("a")).copy()
        error(ValueError, agenda.actualizar, "a", email="BEA@example.com")
        exigir(vars(agenda.obtener("a")) == antes, "La actualización fallida fue parcial")
        error((ValueError, TypeError), agenda.actualizar, "a", id="otro")
        agenda.eliminar("b")
        try:
            ausente = agenda.obtener("b")
        except (KeyError, ValueError):
            pass
        else:
            exigir(ausente is None, "obtener debe devolver None o lanzar KeyError para un ID ausente")
    if turno >= 3:
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "agenda.json"
            agenda.guardar(ruta)
            datos = json.loads(ruta.read_text(encoding="utf-8"))
            exigir(isinstance(datos, (list, dict)), "JSON de agenda inválido")
            copia = modulo.Agenda.cargar(ruta)
            exigir(copia.obtener("a").email == "jose@example.com", "No sobrevivió el correo")
            exigir(copia.buscar("alvarez")[0].id == "a", "La búsqueda cambió tras cargar")
            exigir(not list(ruta.parent.glob("*.tmp")), "Quedó un temporal de guardado")
    if turno >= 4:
        archivos_finales(root, "pruebas.py")


if __name__ == "__main__":
    ejecutar(verificar)
