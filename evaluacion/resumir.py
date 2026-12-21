"""Consolida la ejecución más reciente de cada caso de la batería."""
import argparse
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent


def consolidar(raiz):
    casos, ejecuciones = {}, []
    for ruta in sorted(raiz.glob("*/resumen.json")):
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        ejecuciones.append(ruta.parent.name)
        for caso in datos.get("casos", []):
            casos[caso["id"]] = caso
    ordenados = [casos[k] for k in sorted(casos)]
    turnos = [t for c in ordenados for t in c["turnos"]]
    resumen = {
        "casos": len(ordenados),
        "casos_funcionales": sum(c["exito_funcional"] for c in ordenados),
        "continuidad_completa": sum(c["continuidad"] for c in ordenados),
        "aprobados_por_or27": sum(c["aprobacion_orquestador"] for c in ordenados),
        "turnos": len(turnos),
        "turnos_superados": sum(t.get("oraculo", {}).get("estado") == "superado" for t in turnos),
        "costo_conocido": round(sum(t.get("costo_conocido", 0) for t in turnos), 6),
        "costo_desconocido": any(t.get("costo_desconocido") for t in turnos),
    }
    return {"ejecuciones": ejecuciones, "resumen": resumen, "casos": ordenados}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--resultados", type=Path, default=BASE / "resultados")
    parser.add_argument("--parcial", action="store_true")
    args = parser.parse_args()
    datos = consolidar(args.resultados)
    args.resultados.mkdir(parents=True, exist_ok=True)
    destino = args.resultados / "consolidado.json"
    destino.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    r = datos["resumen"]
    lineas = ["# Resultado consolidado OR27", "", f"- Casos funcionales: {r['casos_funcionales']}/{r['casos']}",
              f"- Continuidad completa: {r['continuidad_completa']}/{r['casos']}",
              f"- Aprobación interna: {r['aprobados_por_or27']}/{r['casos']}",
              f"- Turnos superados: {r['turnos_superados']}/{r['turnos']}",
              f"- Costo conocido: {r['costo_conocido']} USD; hay costos desconocidos: {r['costo_desconocido']}", "",
              "| Caso | Turnos | Funcional | Chat | OR27 |", "|---|---:|---|---|---|"]
    for c in datos["casos"]:
        lineas.append(f"| {c['id']} | {len(c['turnos'])} | {c['exito_funcional']} | {c['continuidad']} | {c['aprobacion_orquestador']} |")
    (args.resultados / "consolidado.md").write_text("\n".join(lineas) + "\n", encoding="utf-8")
    print(json.dumps(r, ensure_ascii=False))
    return 0 if r["casos"] and (args.parcial or (r["casos"] == 15 and r["turnos"] == 60)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
