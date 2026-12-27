"""Utilidades compartidas para los talleres multimodales y editoriales de `#empresas` (U-7.2 · ADR-047).

Centraliza conversión de color hexadecimal, generación de slugs comerciales seguros, limpieza de jerga interna,
extracción de títulos limpios desde encargos y formateo de marcas de tiempo SRT para eliminar duplicación entre
`empresas_taller_*.py`.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

from . import empresas_corporativo as corp


def hex_a_rgb(hex_col: str, defecto: tuple[int, int, int] = (24, 62, 82)) -> tuple[int, int, int]:
    """Convierte `#RRGGBB` o `RRGGBB` a una tupla `(R, G, B)` segura con fallback determinista."""
    s = str(hex_col or "").strip().lstrip("#")
    if len(s) == 3 and all(c in "0123456789abcdefABCDEF" for c in s):
        s = "".join(c * 2 for c in s)
    if len(s) == 6:
        try:
            return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
        except ValueError:
            return defecto
    return defecto


def slug_comercial(
    titulo: str,
    sufijo: str = "",
    *,
    max_len: int = 44,
    fallback: str = "entrega_comercial",
) -> str:
    """Normaliza un título a un nombre de archivo ASCII seguro (`snake_case`) con sufijo opcional."""
    limpio = corp.limpiar_jerga_texto_comercial(str(titulo or ""))
    plano = "".join(
        c for c in unicodedata.normalize("NFD", limpio.lower()) if not unicodedata.combining(c)
    )
    base = re.sub(r"[^a-z0-9]+", "_", plano).strip("_")[: max(8, int(max_len))] or fallback
    if not sufijo:
        return base
    suf = sufijo if sufijo.startswith((".", "_")) else f"_{sufijo}"
    return f"{base}{suf}"


def limpiar_texto_comercial(texto: Any, max_chars: int = 1200) -> str:
    """Elimina jerga interna de orquestación y recorta en frontera limpia sin cortar palabras a la mitad."""
    limpio = corp.limpiar_jerga_texto_comercial(str(texto or ""))
    limpio = re.sub(r"\s+", " ", limpio).strip()
    if max_chars > 0 and len(limpio) > max_chars:
        corte = limpio[:max_chars].rsplit(" ", 1)[0].strip()
        return (corte or limpio[:max_chars]).rstrip(" ,;:") + "…"
    return limpio


def formatear_timestamp_srt(segundos: float) -> str:
    """Formatea segundos flotantes como marca SubRip oficial `HH:MM:SS,mmm`."""
    ms_totales = max(0, int(round(float(segundos or 0.0) * 1000)))
    horas, rem = divmod(ms_totales, 3_600_000)
    minutos, rem = divmod(rem, 60_000)
    segs, milis = divmod(rem, 1000)
    return f"{horas:02d}:{minutos:02d}:{segs:02d},{milis:03d}"


def extraer_titulo_encargo(
    objetivo: str,
    respaldo: str = "Proyecto Corporativo",
    *,
    max_len: int = 58,
) -> str:
    """Extrae un título comercial presentable a partir del objetivo del cliente sin verbos imperativos."""
    limpio = limpiar_texto_comercial(objetivo or "", max_chars=max_len * 3)
    limpio = re.sub(
        r"^(?:crea|diseña|disena|construye|produce|desarrolla|genera|modela|haz)\s+"
        r"(?:un|una|el|la|los|las)?\s*",
        "",
        limpio,
        flags=re.I,
    ).strip(" .,:;-")
    if len(limpio) < 4:
        return respaldo
    recorte = limpio[:max_len].strip()
    return recorte[0].upper() + recorte[1:]
