"""Mide los oráculos A1–A5 contra el corpus etiquetado y, opcionalmente, contra los informes de una corrida (I16-6.1).

    python -X utf8 -B -m evaluacion.medir_oraculos                       # corpus: falsos aprobados y falsos rechazos
    python -X utf8 -B -m evaluacion.medir_oraculos --oraculos <carpeta>  # la misma medición con otra versión de los oráculos
    python -X utf8 -B -m evaluacion.medir_oraculos --corrida evaluacion/resultados/<id>

Solo lee `informe.json`: no ejecuta código entregado por modelos.
"""
import argparse
import importlib
import json
import math
import sys
import tempfile
from pathlib import Path

from . import corpus_oraculos

RAIZ = Path(__file__).resolve().parent
CASOS = ("A1", "A2", "A3", "A4", "A5")
# Clases del corpus que la rúbrica por vocabulario no puede clasificar bien, declaradas de antemano.
LIMITES_CONOCIDOS = frozenset({"i_vocabulario_sin_frase"})


def wilson(aciertos, total, z=1.959964):
    """Intervalo de Wilson al 95 % para una proporción."""
    if not total:
        return (0.0, 1.0)
    p = aciertos / total
    centro = (p + z * z / (2 * total)) / (1 + z * z / total)
    margen = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return (max(0.0, centro - margen), min(1.0, centro + margen))


def cargar_oraculos(carpeta=None):
    """Importa los módulos A1–A5 de una carpeta de oráculos (por defecto, la del repositorio)."""
    carpeta = Path(carpeta or RAIZ / "oraculos").resolve()
    for nombre in ("comun", *CASOS):
        sys.modules.pop(nombre, None)
    sys.path.insert(0, str(carpeta))
    try:
        return {caso: importlib.import_module(caso) for caso in CASOS}
    finally:
        sys.path.remove(str(carpeta))
        for nombre in ("comun", *CASOS):
            sys.modules.pop(nombre, None)


def veredicto(modulo, carpeta, turno):
    try:
        modulo.verificar(Path(carpeta), turno)
        return True, ""
    except Exception as exc:  # un oráculo que revienta rechaza, igual que al ejecutarse como proceso
        return False, f"{type(exc).__name__}: {exc}"[:300]


def medir_corpus(oraculos=None):
    modulos = cargar_oraculos(oraculos)
    filas = []
    with tempfile.TemporaryDirectory(prefix="or27-oraculos-") as tmp:
        for entrada in corpus_oraculos.todo():
            carpeta = Path(tmp) / entrada["id"]
            (carpeta / "entrega").mkdir(parents=True)
            (carpeta / "entrega" / "informe.json").write_text(json.dumps(entrada["informe"], ensure_ascii=False), encoding="utf-8")
            for turno in entrada["turnos"]:
                aprobado, motivo = veredicto(modulos[entrada["id"][:2]], carpeta, turno)
                filas.append({"id": entrada["id"], "caso": entrada["id"][:2], "clase": entrada["clase"], "turno": turno,
                              "valido": entrada["valido"], "aprobado": aprobado, "motivo": motivo})
    return resumir(filas)


def resumir(filas):
    def tasas(subconjunto):
        invalidos = [f for f in subconjunto if not f["valido"]]
        validos = [f for f in subconjunto if f["valido"]]
        fa = sum(f["aprobado"] for f in invalidos)
        fr = sum(not f["aprobado"] for f in validos)
        return {"evaluaciones": len(subconjunto),
                "falsos_aprobados": fa, "invalidos": len(invalidos), "ic95_falsos_aprobados": [round(x, 3) for x in wilson(fa, len(invalidos))],
                "falsos_rechazos": fr, "validos": len(validos), "ic95_falsos_rechazos": [round(x, 3) for x in wilson(fr, len(validos))]}

    errores = [f for f in filas if f["aprobado"] != f["valido"]]
    return {"total": tasas(filas), "por_caso": {c: tasas([f for f in filas if f["caso"] == c]) for c in CASOS},
            "sin_limites_conocidos": tasas([f for f in filas if f["clase"] not in LIMITES_CONOCIDOS]),
            "errores": [{k: f[k] for k in ("id", "turno", "valido", "aprobado", "motivo")} for f in errores],
            "errores_fuera_de_limites_conocidos": [f["id"] for f in errores if f["clase"] not in LIMITES_CONOCIDOS]}


def medir_corrida(corrida, oraculos=None):
    """Veredicto de los oráculos dados sobre cada `informe.json` de los casos A de una corrida guardada."""
    modulos = cargar_oraculos(oraculos)
    salida = {}
    for carpeta in sorted(Path(corrida).glob("A[1-5]-r*/turnos/*")):
        if not (carpeta / "entrega" / "informe.json").is_file():
            continue
        caso = carpeta.parents[1].name[:2]
        aprobado, motivo = veredicto(modulos[caso], carpeta, int(carpeta.name))
        salida[f"{carpeta.parents[1].name}/t{int(carpeta.name)}"] = {"aprobado": aprobado, "motivo": motivo}
    return salida


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--oraculos", type=Path, help="carpeta con otra versión de A1–A5 y comun.py")
    parser.add_argument("--corrida", type=Path, help="carpeta de una corrida guardada")
    args = parser.parse_args()
    if args.corrida:
        veredictos = medir_corrida(args.corrida, args.oraculos)
        print(json.dumps({"informes": len(veredictos), "aprobados": sum(v["aprobado"] for v in veredictos.values()),
                          "rechazados": {k: v["motivo"] for k, v in veredictos.items() if not v["aprobado"]}}, ensure_ascii=False, indent=2))
        return
    print(json.dumps(medir_corpus(args.oraculos), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
