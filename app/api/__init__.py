"""Routers modulares por dominio del plano de control FastAPI de OR27 con autenticación `Depends` por construcción (U-7.1 · ADR-047)."""
from __future__ import annotations

from . import conectores, empresas, gobierno, protocolos, salud_finops

__all__ = [
    "conectores",
    "empresas",
    "gobierno",
    "protocolos",
    "salud_finops",
]
