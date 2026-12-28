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
    es_corrida_unica = len(ejecuciones) == 1
    tipo_consolidacion = (
        "corrida_unica_congelada_sin_seleccion"
        if es_corrida_unica
        else "consolidado_historico_multicorrida_con_seleccion_reciente"
    )
    resumen = {
        "tipo_consolidacion": tipo_consolidacion,
        "apto_como_benchmark_sin_seleccion": es_corrida_unica,
        "total_ejecuciones_combinadas": len(ejecuciones),
        "casos": len(ordenados),
        "casos_funcionales": sum(c["exito_funcional"] for c in ordenados),
        "continuidad_completa": sum(c["continuidad"] for c in ordenados),
        "aprobados_por_or27": sum(c["aprobacion_orquestador"] for c in ordenados),
        "turnos": len(turnos),
        "turnos_superados": sum(t.get("oraculo", {}).get("estado") == "superado" for t in turnos),
        "costo_conocido": round(sum(t.get("costo_conocido", 0) for t in turnos), 6),
        "costo_desconocido": any(t.get("costo_desconocido") for t in turnos),
    }
    return {"tipo_consolidacion": tipo_consolidacion, "ejecuciones": ejecuciones, "resumen": resumen, "casos": ordenados}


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
    titulo_md = (
        "# Resultado de Corrida Única Congelada (Sin Selección) · OR27"
        if r["apto_como_benchmark_sin_seleccion"]
        else "# Consolidado Histórico Multi-Corrida (Última Ejecución por Caso · NO citar como pass@k sin selección)"
    )
    aviso_md = (
        f"> Tipo de evidencia: `corrida_unica_congelada_sin_seleccion` ({datos['ejecuciones'][0] if datos['ejecuciones'] else 'sin_corrida'})."
        if r["apto_como_benchmark_sin_seleccion"]
        else f"> ADVERTENCIA METODOLÓGICA (A6): Este archivo combina {len(datos['ejecuciones'])} corridas distintas tomando la última aparición de cada caso. Para métricas científicas sin cherry-picking consulta el `resumen.md` individual de una corrida completa congelada."
    )
    lineas = [titulo_md, "", aviso_md, "", f"- Casos funcionales: {r['casos_funcionales']}/{r['casos']}",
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
