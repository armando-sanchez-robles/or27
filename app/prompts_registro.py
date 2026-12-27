"""Registro versionado de prompts del sistema: trazabilidad SHA-256 por rol y validación de presupuesto base de tokens."""
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re

from . import estado as db, finops

MAPA_ROL_A_PLANTILLA = {
    "plan": "planificador",
    "texto": "productor",
    "codigo": "productor",
    "complejo": "corrector",
    "revision": "revisor_independiente",
    "verificacion": "verificador_g2",
}


class ErrorRegistroPrompts(ValueError):
    pass


def ruta_registro_prompts() -> Path:
    custom = (os.getenv("OR27_PROMPTS_REGISTRO") or "").strip()
    if custom:
        return Path(custom)
    return db.ROOT / "inventario" / "prompts.json"


def validar_registro_prompts(datos: dict) -> dict:
    if not isinstance(datos, dict):
        raise ErrorRegistroPrompts("El registro de prompts debe ser un objeto JSON.")
    for req in ("version_registro", "fecha_vigencia", "plantillas"):
        if req not in datos:
            raise ErrorRegistroPrompts(f"Falta campo obligatorio {req!r} en prompts.json.")
    if not re.fullmatch(r"\d+\.\d+\.\d+", str(datos["version_registro"])):
        raise ErrorRegistroPrompts("version_registro debe seguir SemVer X.Y.Z.")
    if not isinstance(datos["plantillas"], dict) or not datos["plantillas"]:
        raise ErrorRegistroPrompts("plantillas no puede estar vacío.")

    for clave, item in datos["plantillas"].items():
        for campo in ("id", "version", "max_tokens_plantilla", "clausulas_obligatorias", "resumen_canonico"):
            if campo not in item:
                raise ErrorRegistroPrompts(f"Plantilla {clave!r} incompleta: falta {campo!r}.")
        if not re.fullmatch(r"\d+\.\d+\.\d+", str(item["version"])):
            raise ErrorRegistroPrompts(f"Plantilla {clave!r} tiene versión inválida: {item['version']!r}")
        resumen = str(item["resumen_canonico"])
        for clausula in item["clausulas_obligatorias"]:
            if str(clausula) not in resumen:
                raise ErrorRegistroPrompts(
                    f"Regresión de prompt detectada en {clave!r}: falta la cláusula contractual obligatoria {clausula!r}."
                )
        toks = finops.estimar_tokens_texto(resumen)
        if toks > int(item["max_tokens_plantilla"]):
            raise ErrorRegistroPrompts(
                f"Inflación de tokens en plantilla {clave!r}: {toks} > límite {item['max_tokens_plantilla']}."
            )
    return datos


@lru_cache(maxsize=8)
def _cargar_cacheado(ruta_str: str, mtime_ns: int) -> dict:
    raw = json.loads(Path(ruta_str).read_text(encoding="utf-8"))
    return validar_registro_prompts(raw)


def cargar_registro_prompts(ruta: Path | None = None) -> dict:
    p = Path(ruta) if ruta is not None else ruta_registro_prompts()
    st = p.stat()
    return _cargar_cacheado(str(p.resolve()), st.st_mtime_ns)


def texto_canonico_plantilla(clave_plantilla: str, *, ruta: Path | None = None) -> str:
    """Devuelve el texto contractual canónico activo de `inventario/prompts.json` para inyección viva en prompts (U-4.6)."""
    reg = cargar_registro_prompts(ruta)
    pl = reg["plantillas"].get(clave_plantilla)
    if not isinstance(pl, dict):
        raise ErrorRegistroPrompts(f"Plantilla desconocida en prompts.json: {clave_plantilla!r}")
    return str(pl["resumen_canonico"]).strip()


def metadatos_prompt_para_llamada(rol: str, prompt_renderizado: str, *, etapa: str = "") -> dict:
    """Devuelve prompt_id, prompt_version, template_sha256 y prompt_sha256 para auditoría en captures y OTel."""
    reg = cargar_registro_prompts()
    etapa_low = (etapa or "").casefold()
    if "verificación" in etapa_low or "verificacion" in etapa_low:
        clave_pl = "verificador_g2"
    else:
        clave_pl = MAPA_ROL_A_PLANTILLA.get((rol or "").casefold(), "productor")
    pl = reg["plantillas"].get(clave_pl) or next(iter(reg["plantillas"].values()))
    tpl_sha = hashlib.sha256(str(pl["resumen_canonico"]).encode("utf-8")).hexdigest()
    render_sha = hashlib.sha256((prompt_renderizado or "").encode("utf-8")).hexdigest()
    return {
        "prompt_id": pl["id"],
        "prompt_version": pl["version"],
        "registry_version": reg["version_registro"],
        "template_sha256": tpl_sha,
        "rendered_prompt_sha256": render_sha,
    }
