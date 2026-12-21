"""Reevalúa entregas guardadas tras corregir un oráculo, sin repetir inferencia."""
import argparse
import json
from pathlib import Path

from .ejecutar import cargar_casos, comprobar_oraculos, escribir_json, ejecutar_oraculo, informe


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("ejecucion", type=Path)
    parser.add_argument("--casos", help="IDs separados por comas; por defecto, todos")
    parser.add_argument("--max-turnos", type=int, choices=range(1, 5),
                        help="Corrige el objetivo de turnos guardado en la ejecución")
    args = parser.parse_args()
    raiz = args.ejecucion.resolve()
    configuracion = json.loads((raiz / "configuracion.json").read_text(encoding="utf-8"))
    casos = {c["id"]: c for c in cargar_casos()["casos"]}
    seleccionados = set(args.casos.split(",")) if args.casos else None
    desconocidos = (seleccionados or set()) - casos.keys()
    if desconocidos:
        raise ValueError(f"Hay identificadores de caso desconocidos: {sorted(desconocidos)}")
    guardados = [(ruta, json.loads(ruta.read_text(encoding="utf-8")))
                 for ruta in sorted(raiz.glob("*/resultado.json"))]
    ausentes = (seleccionados or set()) - {resultado["id"] for _, resultado in guardados}
    if ausentes:
        raise ValueError(f"Los casos no pertenecen a esta ejecución: {sorted(ausentes)}")
    if args.max_turnos is not None:
        configuracion["max_turnos"] = args.max_turnos
        escribir_json(raiz / "configuracion.json", configuracion)
    esperados = configuracion.get("max_turnos", 4)
    backend = comprobar_oraculos()
    resultados = []
    for ruta, resultado in guardados:
        if seleccionados is not None and resultado["id"] not in seleccionados:
            resultados.append(resultado)
            continue
        caso = casos[resultado["id"]]
        for turno in resultado["turnos"]:
            if (turno.get("estado") != "evaluado"
                    or turno.get("oraculo", {}).get("estado") not in ("fallo", "no_verificado")):
                continue
            carpeta = ruta.parent / "turnos" / f"{turno['turno']:02d}"
            anterior = turno["oraculo"].copy()
            turno.setdefault("historial_oraculos", []).append(anterior)
            turno["oraculo"] = ejecutar_oraculo(backend, caso, carpeta, turno["turno"])
            escribir_json(carpeta / "turno.json", turno)
        turnos = resultado["turnos"]
        resultado["exito_funcional"] = len(turnos) == esperados and all(
            t.get("oraculo", {}).get("estado") == "superado" for t in turnos)
        resultado["continuidad"] = esperados > 1 and len(turnos) == esperados and all(
            t.get("continuidad") in ("inicio", "mismo_chat") for t in turnos)
        resultado["aprobacion_orquestador"] = len(turnos) == esperados and all(
            t.get("estado_orquestador") == "completada" for t in turnos)
        escribir_json(ruta, resultado)
        resultados.append(resultado)
    informe(raiz, resultados)
    print(json.dumps({"casos": len(resultados), "funcionales": sum(c["exito_funcional"] for c in resultados)}))


if __name__ == "__main__":
    main()
