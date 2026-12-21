import sqlite3
import tempfile
from pathlib import Path

from comun import archivos_finales, cargar, error, ejecutar, exigir


def verificar(root, turno):
    mod = cargar(root, "tareas")
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "tareas.sqlite"
        g = mod.GestorTareas(str(ruta))
        g.crear("a", "Primera", "alta", "2026-12-14", ["casa", "casa", "urgente"])
        g.crear("b", "Segunda", vencimiento="2026-12-15")
        g.crear("c", "Sin fecha", "baja")
        if turno >= 2:
            exigir(g.obtener("a")["etiquetas"] == ["casa", "urgente"], "Etiquetas no normalizadas")
        error(ValueError, g.crear, "x", "Mala", "urgentísima")
        error(ValueError, g.crear, "x", "Mala", "media", "14/12/2026")
        error((ValueError, sqlite3.IntegrityError), g.crear, "a", "Duplicada")
        g.completar("a")
        g.completar("a")
        exigir(g.obtener("a")["estado"] == "completada", "Completar no es idempotente")
        exigir(sorted(t["id"] for t in g.listar("pendiente")) == ["b", "c"], "Filtro de estado roto")
        if turno >= 2:
            g.actualizar("b", prioridad="alta", etiquetas=("trabajo", "urgente"))
            exigir(sorted(t["id"] for t in g.listar(etiqueta="urgente")) == ["a", "b"], "Filtro por etiqueta roto")
            exigir([t["id"] for t in g.listar("pendiente", "urgente")] == ["b"],
                   "El filtro combinado de estado y etiqueta está roto")
            antes = g.obtener("b").copy()
            error(ValueError, g.actualizar, "b", prioridad="imposible")
            exigir(g.obtener("b") == antes, "Actualización parcial tras error")
            g.eliminar("c")
            try:
                ausente = g.obtener("c")
            except (KeyError, ValueError):
                pass
            else:
                exigir(ausente is None, "obtener debe devolver None o lanzar KeyError para un ID ausente")
            g.crear("c", "Sin fecha", "baja")
        if turno >= 3:
            r = g.resumen("2026-12-14")
            exigir(r == {"vencidas": 0, "hoy": 0, "futuras": 1, "sin_fecha": 1, "completadas": 1},
                   f"Resumen incorrecto: {r}")
            g.actualizar("b", vencimiento="2026-12-13")
            exigir(g.resumen("2026-12-14")["vencidas"] == 1, "Resumen de vencidas roto")
            g.cerrar()
            with mod.GestorTareas(str(ruta)) as copia:
                exigir(copia.obtener("a")["estado"] == "completada", "No persistió el estado")
        else:
            g.cerrar()
    if turno >= 4:
        archivos_finales(root, "pruebas.py")


if __name__ == "__main__":
    ejecutar(verificar)
