import time
from pathlib import Path

from app import azure_provision, azure_recursos as recursos
from app.seguridad_azure import ErrorSeguridadAzure

ORACULOS = Path(__file__).resolve().parent / "oraculos"


class OraculosAzure:
    def _archivos(self, caso, directorio, turno):
        recursos.validar_operacion({"tipo": "oraculo", "nombre": caso["oraculo"], "turno": turno})
        archivos = []
        for origen, prefijo in ((directorio / "proyecto", "caso/proyecto"),
                                (directorio / "entrega", "caso/entrega"), (ORACULOS, "oraculos")):
            if not origen.is_dir() or origen.is_symlink():
                raise recursos.ErrorAzure(f"Falta el directorio de evaluación: {origen.name}")
            for ruta in sorted(origen.rglob("*")):
                if ruta.is_symlink():
                    raise recursos.ErrorAzure("La evaluación contiene un enlace no admitido.")
                if ruta.is_file():
                    if origen == ORACULOS and (ruta.suffix.casefold() != ".py" or "__pycache__" in ruta.parts):
                        continue
                    archivos.append({"ruta": f"{prefijo}/{ruta.relative_to(origen).as_posix()}",
                                     "contenido": ruta.read_text(encoding="utf-8")})
        return archivos

    def ejecutar(self, caso, directorio, turno):
        inicio = time.monotonic()
        try:
            archivos = self._archivos(caso, directorio, turno)
            with recursos.IntermediarioAzure() as intermediario:
                resultado = intermediario.ejecutar_oraculo(archivos, caso["oraculo"], turno)
        except (recursos.ErrorAzure, ErrorSeguridadAzure, OSError, UnicodeError) as exc:
            return {"estado": "no_verificado", "codigo": None, "salida": str(exc),
                    "duracion": round(time.monotonic() - inicio, 3), "motor": "Azure ACI"}
        codigo = resultado.get("codigo")
        if resultado.get("ok") is None or codigo in (124, 125, 126, 127):
            estado = "no_verificado"
        else:
            estado = "superado" if resultado.get("ok") else "fallo"
        salida = (resultado.get("salida") or resultado.get("error", ""))[-12000:]
        respuesta = {"estado": estado, "codigo": codigo, "salida": salida,
                     "duracion": round(time.monotonic() - inicio, 3),
                     "motor": resultado.get("motor", "Azure ACI"), "trabajo_id": resultado.get("trabajo_id"),
                     "estado_recursos": resultado.get("estado", "no_iniciado")}
        if resultado.get("limpieza"):
            respuesta["limpieza"] = resultado["limpieza"]
        return respuesta


def comprobar_oraculos():
    estado = recursos.disponible()
    if not estado["disponible"]:
        raise RuntimeError("El intermediario Azure no está disponible: " + estado["detalle"])
    try:
        azure_provision.comprobar()
    except (recursos.ErrorAzure, ErrorSeguridadAzure) as exc:
        raise RuntimeError("No se pudo validar el acceso de los oráculos Azure: " + str(exc)) from exc
    return OraculosAzure()
