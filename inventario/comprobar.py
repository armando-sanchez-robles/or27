"""Lee únicamente el inventario saneado. No invoca proveedores ni consume cuota."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FICHAS = ("claude-qwen", "google", "kimi-vibe-grok", "adicionales")
PERFILES = ("perfiles_principales", "perfiles_adicionales")


def catalogo():
    interfaces = {}
    for ficha in FICHAS:
        data = json.loads((ROOT / (ficha + ".json")).read_text(encoding="utf-8-sig"))
        for cli in data:
            key = cli["id"]
            if key in interfaces or not isinstance(cli["modelos"], list):
                raise ValueError(f"Revisar interfaz {key} en {ficha}")
            rutas = set()
            for m in cli["modelos"]:
                ruta = m["id"], m.get("perfil")
                if ruta in rutas or not m["estado"]:
                    raise ValueError(f"Revisar identificador y perfil de {key} {ruta}")
                rutas.add(ruta)
                if m.get("prioridad"):
                    if not (m.get("esquema") or m.get("formato") == "json_validado"):
                        raise ValueError(f"Falta evidencia de formato para {key} {ruta}")
                    if not m.get("familia") or not all(
                        rol in {"texto", "codigo", "complejo", "plan", "revision"}
                        and type(n) is int and n > 0 for rol, n in m["prioridad"].items()
                    ):
                        raise ValueError(f"Perfil incompleto de {key} {ruta}")
            interfaces[key] = dict(cli, ficha=ficha)
    # Los resultados de las sondas nuevas complementan las fichas originales.
    for ficha in PERFILES:
        path = ROOT / (ficha + ".json")
        if not path.is_file():
            continue
        for perfil in json.loads(path.read_text(encoding="utf-8-sig")):
            cli = interfaces[perfil["cli"]]
            cli["pruebas_v3"] = ficha
            model = next((m for m in cli["modelos"] if m["id"] == perfil["modelo"]), None)
            if model is None:
                model = {"id": perfil["modelo"]}
                cli["modelos"].append(model)
            model.update(estado=perfil["estado"], familia=perfil["familia"])
            if perfil["verificado"] is True:
                preferencias = perfil["prioridad"]
                if not all(k in {"plan","revision","texto","codigo","complejo"} and type(v) is int
                           and v > 0 for k, v in preferencias.items()):
                    raise ValueError(f"Prioridades inválidas en {ficha}")
                model.update(formato="json_validado", prioridad=preferencias)
    cambios = json.loads((ROOT / "estado_v3.json").read_text(encoding="utf-8-sig"))
    for key, campos in cambios.items():
        interfaces[key].update(campos)
    interfaces["codex"]["capacidades"] += ["generación de imágenes PNG", "revisión visual"]
    return interfaces


if __name__ == "__main__":
    data = catalogo()
    for cli in data.values():
        print(cli["id"], cli["version"] or "sin versión", len(cli["modelos"]), "entradas")
    print(len(data), "interfaces o componentes,",
          sum(len(c["modelos"]) for c in data.values()), "entradas con perfiles y alias.")
