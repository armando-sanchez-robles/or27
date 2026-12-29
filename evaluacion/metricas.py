"""Métricas de una corrida guardada de la batería, sin repetir inferencia (I16-6.2 · I16-6.3).

    python -X utf8 -B -m evaluacion.metricas evaluacion/resultados/<corrida>
    python -X utf8 -B -m evaluacion.metricas <corrida> --ejecutar-entregas C1,N1

Corrige lo que el resumen original medía mal:

- **Costo sin doble conteo.** Cada turno guardaba la suma de todos los eventos acumulados de la tarea. Aquí cada evento
  cuenta una vez, en el turno que indica su etapa, y se publica qué parte de las llamadas a modelo no tiene precio.
- **Denominador completo.** Todo se calcula sobre los turnos previstos (casos × repeticiones × turnos), no solo sobre
  los que llegaron a evaluarse.
- **Cada turno lleva una causa:** `superado`, `fallo_modelo`, `fallo_oraculo`, `fallo_infra` o `aborto`.
- **El juez interno se mide contra el oráculo** con sensibilidad, especificidad y kappa, no solo con la precisión.
- **Intervalos por clúster de caso:** las repeticiones de un mismo caso no son independientes.

Publica siempre dos veredictos por turno: el guardado (oráculos del día de la corrida) y el de los oráculos actuales.
Los casos `A*` se recalculan leyendo `informe.json`. Los demás conservan el veredicto guardado salvo que se pidan con
`--ejecutar-entregas`, porque recalcularlos ejecuta en esta máquina código escrito por los modelos.
"""
import argparse
import hashlib
import json
import random
import statistics
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

from . import medir_oraculos

BASE = Path(__file__).resolve().parent
CAUSAS = ("superado", "fallo_modelo", "fallo_oraculo", "fallo_infra", "aborto")
_NO_SON_MODELO = ("memoria",)


def huellas():
    """Hash de cada oráculo y del banco de casos, para congelarlos junto a la corrida."""
    archivos = [BASE / "casos.json", *sorted((BASE / "oraculos").glob("*.py"))]
    return {a.relative_to(BASE).as_posix(): hashlib.sha256(a.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for a in archivos}


def es_llamada_a_modelo(evento):
    modelo = str(evento.get("model") or "")
    return ":" in modelo and modelo.split(":", 1)[0] not in _NO_SON_MODELO


def turno_de(evento):
    etapa = str(evento.get("stage") or "")
    if etapa.startswith("Turno "):
        numero = etapa[6:].split(" ", 1)[0]
        if numero.isdigit():
            return int(numero)
    return None


def eventos_del_turno(detalle, turno):
    """Eventos que pertenecen a un turno. Los que no declaran turno se atribuyen al primero."""
    return [e for e in detalle.get("eventos", []) if (turno_de(e) or 1) == turno]


def _kappa(vp, fp, fn, vn):
    total = vp + fp + fn + vn
    if not total:
        return None
    acuerdo = (vp + vn) / total
    azar = ((vp + fp) * (vp + fn) + (fn + vn) * (fp + vn)) / (total * total)
    return None if azar == 1 else round((acuerdo - azar) / (1 - azar), 3)


def concordancia_juez(pares):
    """`pares`: (el juez interno aprobó, el oráculo aprobó). El positivo es "la entrega es correcta"."""
    vp = sum(j and o for j, o in pares)
    fp = sum(j and not o for j, o in pares)
    fn = sum(not j and o for j, o in pares)
    vn = sum(not j and not o for j, o in pares)
    total = len(pares)
    return {"turnos": total, "vp": vp, "fp": fp, "fn": fn, "vn": vn,
            "precision_global": round((vp + vn) / total, 3) if total else None,
            "tasa_base_correctas": round((vp + fn) / total, 3) if total else None,
            "sensibilidad": round(vp / (vp + fn), 3) if vp + fn else None,
            "especificidad": round(vn / (vn + fp), 3) if vn + fp else None,
            "kappa": _kappa(vp, fp, fn, vn)}


def intervalo_por_cluster(valores_por_caso, remuestras=4000, semilla=27):
    """IC 95 % de una media remuestreando casos enteros (las repeticiones de un caso van juntas)."""
    casos = sorted(valores_por_caso)
    if not casos:
        return None
    azar = random.Random(semilla)
    medias = []
    for _ in range(remuestras):
        valores = [v for c in (azar.choice(casos) for _ in casos) for v in valores_por_caso[c]]
        medias.append(sum(valores) / len(valores))
    medias.sort()
    return [round(medias[int(0.025 * remuestras)], 3), round(medias[int(0.975 * remuestras) - 1], 3)]


def _causa_sin_evaluar(turno):
    error = str(turno.get("error") or "").casefold()
    if turno.get("estado") == "error_espera" or "sin perfiles compatibles" in error or "timeout" in error:
        return "fallo_infra"
    return "fallo_modelo"  # ningún modelo dio una respuesta que cumpliera el contrato de la etapa


def ejecutar_oraculo_local(caso_oraculo, carpeta, turno, segundos=120):
    """Ejecuta un oráculo de `evaluacion/oraculos` en un proceso aparte. Corre código de la entrega: úsese a sabiendas.

    Devuelve `(aprobado, salida)`. Un oráculo que aprueba termina con código 0 e imprime `OK`; uno que rechaza termina
    con `AssertionError`. Cualquier otra cosa (no arrancó, se agotó el tiempo) es un fallo de esta máquina y se lanza.
    """
    with tempfile.TemporaryDirectory(prefix="or27-recalculo-") as tmp:
        r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(BASE / "oraculos" / caso_oraculo), str(carpeta), str(turno)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=segundos, cwd=tmp)
    salida = (r.stdout + r.stderr).strip()
    if r.returncode == 0 and "OK" in r.stdout:
        return True, salida[-300:]
    if "Error" in r.stderr or "Exception" in r.stderr:
        return False, salida[-300:]
    raise RuntimeError(f"El oráculo {caso_oraculo} no llegó a dar veredicto (código {r.returncode}): {salida[-300:]}")


def analizar(corrida, *, ejecutar_entregas=()):
    corrida = Path(corrida).resolve()
    configuracion = json.loads((corrida / "configuracion.json").read_text(encoding="utf-8"))
    banco = {c["id"]: c for c in json.loads((BASE / "casos.json").read_text(encoding="utf-8"))["casos"]}
    max_turnos = int(configuracion.get("max_turnos", 4))
    actuales_a = medir_oraculos.medir_corrida(corrida)
    filas, eventos_totales, latencias = [], [], []
    for ruta in sorted(corrida.glob("*/resultado.json")):
        resultado = json.loads(ruta.read_text(encoding="utf-8"))
        nombre, caso = ruta.parent.name, resultado["id"]
        detalles = sorted((ruta.parent / "turnos").glob("*/detalle.json"))
        detalle_final = json.loads(detalles[-1].read_text(encoding="utf-8")) if detalles else {"eventos": []}
        eventos_totales.extend(detalle_final.get("eventos", []))
        guardados = {t["turno"]: t for t in resultado.get("turnos", [])}
        for numero in range(1, max_turnos + 1):
            turno = guardados.get(numero)
            eventos = eventos_del_turno(detalle_final, numero)
            llamadas = [e for e in eventos if es_llamada_a_modelo(e)]
            fila = {"caso": caso, "corrida_caso": nombre, "turno": numero,
                    "costo_conocido": round(sum(e["cost"] for e in eventos if isinstance(e.get("cost"), (int, float))), 8),
                    "llamadas_modelo": len(llamadas), "llamadas_sin_precio": sum(e.get("cost") is None for e in llamadas)}
            if turno is None:
                fila.update(causa="aborto", oraculo_original=None, oraculo_actual=None, juez=None)
            elif turno.get("estado") != "evaluado":
                fila.update(causa=_causa_sin_evaluar(turno), oraculo_original=None, oraculo_actual=None, juez=None)
                latencias.append(turno.get("duracion") or 0)
            else:
                original = turno.get("oraculo", {}).get("estado") == "superado"
                clave = f"{nombre}/t{numero}"
                if clave in actuales_a:
                    actual = actuales_a[clave]["aprobado"]
                elif caso in ejecutar_entregas:
                    actual, salida_local = ejecutar_oraculo_local(banco[caso]["oraculo"], ruta.parent / "turnos" / f"{numero:02d}", numero)
                    fila["salida_oraculo_local"] = salida_local
                else:
                    actual = original
                # La causa explica el resultado del día de la corrida: un rechazo que los oráculos actuales
                # aprueban fue culpa del oráculo, no de la entrega.
                causa = "superado" if original else ("fallo_oraculo" if actual else "fallo_modelo")
                if turno.get("oraculo", {}).get("estado") == "no_verificado":
                    causa = "fallo_infra"
                fila.update(causa=causa, oraculo_original=original, oraculo_actual=actual,
                            corregido_por_oraculo=bool(actual and not original),
                            juez=turno.get("estado_orquestador") == "completada")
                latencias.append(turno.get("duracion") or 0)
            filas.append(fila)

    previstos = len(filas)
    evaluados = [f for f in filas if f["oraculo_original"] is not None]
    causas = Counter(f["causa"] for f in filas)
    por_caso_turnos, por_caso_exito, exito_original = {}, {}, {}
    for nombre in sorted({f["corrida_caso"] for f in filas}):
        del_caso = [f for f in filas if f["corrida_caso"] == nombre]
        caso = del_caso[0]["caso"]
        por_caso_turnos.setdefault(caso, []).extend(float(bool(f["oraculo_actual"])) for f in del_caso)
        por_caso_exito.setdefault(caso, []).append(float(all(f["oraculo_actual"] for f in del_caso)))
        exito_original.setdefault(caso, []).append(float(all(f["oraculo_original"] for f in del_caso)))
    llamadas = [e for e in eventos_totales if es_llamada_a_modelo(e)]
    perfiles = Counter(e["model"] for e in llamadas)
    familias = Counter(e["model"].split(":", 1)[0] for e in llamadas)
    errores_familia = Counter(e["model"].split(":", 1)[0] for e in llamadas if e.get("status") != "correcto")
    sin_precio = sum(e.get("cost") is None for e in llamadas)
    latencias.sort()

    def tasa(valores_por_caso):
        valores = [v for vs in valores_por_caso.values() for v in vs]
        return {"valor": round(sum(valores) / len(valores), 4) if valores else None, "n": len(valores),
                "ic95_por_cluster_de_caso": intervalo_por_cluster(valores_por_caso)}

    return {
        "corrida": corrida.name,
        "huellas_actuales": huellas(),
        "huellas_congeladas_en_la_corrida": configuracion.get("huellas"),
        "turnos": {"previstos": previstos, "evaluados": len(evaluados), "por_causa": {c: causas.get(c, 0) for c in CAUSAS},
                   "superados_oraculos_originales": sum(bool(f["oraculo_original"]) for f in filas),
                   "superados_oraculos_actuales": sum(bool(f["oraculo_actual"]) for f in filas),
                   "rechazos_originales_atribuibles_al_oraculo": sum(bool(f.get("corregido_por_oraculo")) for f in filas),
                   "aprobados_originales_que_el_oraculo_actual_rechaza": sum(
                       bool(f["oraculo_original"]) and not f["oraculo_actual"] for f in evaluados)},
        "tasa_turnos_superados_sobre_previstos": tasa(por_caso_turnos),
        "casos_completos_oraculos_actuales": tasa(por_caso_exito),
        "casos_completos_oraculos_originales": tasa(exito_original),
        "juez_interno_vs_oraculo_original": concordancia_juez([(f["juez"], f["oraculo_original"]) for f in evaluados]),
        "juez_interno_vs_oraculo_actual": concordancia_juez([(f["juez"], f["oraculo_actual"]) for f in evaluados]),
        "costo": {"usd_conocido_sin_doble_conteo": round(sum(f["costo_conocido"] for f in filas), 4),
                  "es_un_piso": bool(sin_precio), "llamadas_a_modelo": len(llamadas), "llamadas_sin_precio": sin_precio,
                  "porcentaje_sin_precio": round(100 * sin_precio / len(llamadas), 1) if llamadas else 0.0},
        "latencia_turno_s": {"mediana": round(statistics.median(latencias), 1) if latencias else None,
                             "p95": round(latencias[int(0.95 * (len(latencias) - 1))], 1) if latencias else None},
        "perfiles": {"activos": len(perfiles), "familias": len(familias),
                     "llamadas_por_familia": dict(familias.most_common()),
                     "porcentaje_error_por_familia": {f: round(100 * errores_familia[f] / n, 1) for f, n in familias.most_common()},
                     "reintentos_internos_declarados": sum(errores_familia.values())},
        "repeticiones_independientes": False,
        "nota_repeticiones": "El selector pondera por historial global: las repeticiones de un caso comparten estado. "
                             "Los intervalos remuestrean casos enteros por ese motivo.",
        "recalculo_con_ejecucion_local": sorted(ejecutar_entregas),
        "filas": filas,
    }


def a_markdown(m):
    t, c, j0, j1 = m["turnos"], m["costo"], m["juez_interno_vs_oraculo_original"], m["juez_interno_vs_oraculo_actual"]
    tasa, ok1, ok0 = m["tasa_turnos_superados_sobre_previstos"], m["casos_completos_oraculos_actuales"], m["casos_completos_oraculos_originales"]
    lineas = [
        f"# Métricas recalculadas · corrida `{m['corrida']}`", "",
        "Generado por `python -m evaluacion.metricas`, sin repetir inferencia. Dos veredictos por turno: el guardado el día "
        "de la corrida (oráculos originales) y el de los oráculos actuales.", "",
        "| Medida | Oráculos originales | Oráculos actuales |", "|---|---:|---:|",
        f"| Turnos superados sobre {t['previstos']} previstos | {t['superados_oraculos_originales']} | {t['superados_oraculos_actuales']} |",
        f"| Casos completos (los {m['filas'][-1]['turno']} turnos) | {ok0['valor']} | {ok1['valor']} |",
        f"| IC 95 % de casos completos, por clúster de caso | {ok0['ic95_por_cluster_de_caso']} | {ok1['ic95_por_cluster_de_caso']} |",
        f"| Juez interno · sensibilidad | {j0['sensibilidad']} | {j1['sensibilidad']} |",
        f"| Juez interno · especificidad | {j0['especificidad']} | {j1['especificidad']} |",
        f"| Juez interno · kappa de Cohen | {j0['kappa']} | {j1['kappa']} |",
        f"| Juez interno · precisión global (tasa base) | {j0['precision_global']} ({j0['tasa_base_correctas']}) | {j1['precision_global']} ({j1['tasa_base_correctas']}) |",
        "", "## Turnos por causa", "",
        "La causa explica el resultado del día de la corrida. `fallo_oraculo`: el oráculo de entonces rechazó una entrega que "
        "los actuales aprueban. `aborto`: el turno no llegó a ejecutarse porque el caso se detuvo antes.", "",
        "| Causa | Turnos |", "|---|---:|", *[f"| `{k}` | {v} |" for k, v in t["por_causa"].items()], "",
        f"- Tasa de turnos superados sobre los previstos: {tasa['valor']} (IC 95 % por clúster: {tasa['ic95_por_cluster_de_caso']}).",
        f"- Rechazos del día de la corrida que eran del oráculo y no de la entrega: {t['rechazos_originales_atribuibles_al_oraculo']}.",
        f"- Aprobados del día de la corrida que los oráculos actuales rechazan: {t['aprobados_originales_que_el_oraculo_actual_rechaza']}.",
        "", "## Costo, latencia y perfiles", "",
        f"- Costo conocido sin doble conteo: **{c['usd_conocido_sin_doble_conteo']} USD**"
        + (f" (es un piso: {c['porcentaje_sin_precio']} % de las {c['llamadas_a_modelo']} llamadas a modelo no tiene precio)." if c["es_un_piso"] else "."),
        f"- Latencia por turno: mediana {m['latencia_turno_s']['mediana']} s, p95 {m['latencia_turno_s']['p95']} s.",
        f"- Perfiles que participaron: {m['perfiles']['activos']} en {m['perfiles']['familias']} familias. "
        f"Llamadas por familia: {m['perfiles']['llamadas_por_familia']}.",
        f"- Porcentaje de llamadas con error por familia: {m['perfiles']['porcentaje_error_por_familia']}.",
        f"- {m['nota_repeticiones']}",
    ]
    if m["recalculo_con_ejecucion_local"]:
        lineas.append(f"- Casos recalculados ejecutando la entrega en local: {', '.join(m['recalculo_con_ejecucion_local'])}.")
    else:
        lineas.append("- Los casos que no son de análisis conservan el veredicto guardado (no se ejecutó código de las entregas).")
    return "\n".join(lineas) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Métricas de una corrida guardada, con oráculos originales y actuales.")
    parser.add_argument("corrida", type=Path)
    parser.add_argument("--ejecutar-entregas", default="",
                        help="IDs de casos no analíticos a recalcular; EJECUTA en esta máquina el código que entregaron los modelos")
    parser.add_argument("--sin-escribir", action="store_true", help="solo imprime; no crea metricas.json ni metricas.md")
    args = parser.parse_args()
    metricas = analizar(args.corrida, ejecutar_entregas=tuple(x for x in args.ejecutar_entregas.split(",") if x))
    if not args.sin_escribir:
        (args.corrida / "metricas.json").write_text(json.dumps(metricas, ensure_ascii=False, indent=2), encoding="utf-8")
        (args.corrida / "metricas.md").write_text(a_markdown(metricas), encoding="utf-8")
    print(a_markdown(metricas))


if __name__ == "__main__":
    main()
