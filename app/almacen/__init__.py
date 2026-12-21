"""Selección de backend de almacenamiento para OR27 (sqlite o postgres)."""
import os

BACKENDS_VALIDOS = ("sqlite", "postgres")


def backend_activo() -> str:
    valor = os.getenv("OR27_DB_BACKEND", "sqlite").strip().casefold()
    if valor not in BACKENDS_VALIDOS:
        raise ValueError(f"OR27_DB_BACKEND inválido: {valor!r}. Usa 'sqlite' o 'postgres'.")
    return valor
