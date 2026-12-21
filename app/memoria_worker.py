"""Proceso efímero de embeddings. No mantiene ONNX en el servidor web."""
import argparse
import array
import json
import os
import sqlite3
import sys
from pathlib import Path

MODELO = "intfloat/multilingual-e5-small"
DIMENSIONES = 384


def cargar_modelo(cache, local):
    from fastembed import TextEmbedding
    from fastembed.common.model_description import ModelSource, PoolingType

    TextEmbedding.add_custom_model(model=MODELO, pooling=PoolingType.MEAN, normalization=True,
        sources=ModelSource(hf=MODELO), dim=DIMENSIONES, model_file="onnx/model_qint8_avx512_vnni.onnx")
    return TextEmbedding(model_name=MODELO, cache_dir=str(cache), threads=1,
                         enable_cpu_mem_arena=False, local_files_only=local)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--instalar", action="store_true")
    args = parser.parse_args()
    cache = Path(os.getenv("OR27_FASTEMBED_CACHE", "")) if os.getenv("OR27_FASTEMBED_CACHE") else args.db.parent / "modelos" / "fastembed"
    cache.mkdir(parents=True, exist_ok=True)
    try:
        modelo = cargar_modelo(cache, not args.instalar)
        if args.instalar:
            print(json.dumps({"ok": True, "modelo": MODELO, "cache": str(cache)}))
            return 0
        datos = json.loads(sys.stdin.read())
        if datos.get("accion") == "consulta":
            vector = next(iter(modelo.embed(["query: " + datos["texto"]], batch_size=1, parallel=None)))
            print(json.dumps({"ok": True, "vector": [float(x) for x in vector]}))
            return 0
        ids = datos.get("ids", [])
        import sqlite_vec
        conn = sqlite3.connect(args.db, timeout=30)
        conn.enable_load_extension(True)
        sqlite_vec.load(conn)
        conn.enable_load_extension(False)
        conn.row_factory = sqlite3.Row
        total = 0
        for inicio in range(0, len(ids), 32):
            grupo = ids[inicio:inicio + 32]
            marcas = ",".join("?" for _ in grupo)
            filas = conn.execute(f"SELECT id,proyecto,ruta,simbolo,texto FROM chunks WHERE id IN ({marcas})",
                                 grupo).fetchall()
            textos = ["passage: " + f["ruta"] + "\n" + f["simbolo"] + "\n" + f["texto"] for f in filas]
            with conn:
                for fila, vector in zip(filas, modelo.embed(textos, batch_size=4, parallel=None)):
                    crudo = array.array("f", (float(x) for x in vector)).tobytes()
                    conn.execute("DELETE FROM vec_chunks WHERE rowid=?", (fila["id"],))
                    conn.execute("INSERT INTO vec_chunks(rowid,embedding,proyecto) VALUES(?,?,?)",
                                 (fila["id"], crudo, fila["proyecto"]))
                    conn.execute("UPDATE chunks SET modelo=? WHERE id=?", (MODELO, fila["id"]))
                    total += 1
        conn.close()
        print(json.dumps({"ok": True, "indexados": total}))
        return 0
    except (ImportError, ValueError, OSError, sqlite3.Error, KeyError, TypeError) as exc:
        print(json.dumps({"ok": False, "motivo": "modelo_ausente" if args.instalar else "no_disponible",
                          "detalle": str(exc)[:500]}))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
