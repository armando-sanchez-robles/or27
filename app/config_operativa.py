"""Configuración operativa local de OR27 (fuera del repositorio y de OneDrive).

Decide, entre otras cosas, qué base de datos usa la instalación de esta máquina. Vive en
`%LOCALAPPDATA%\\OR27\\config\\operacion.json` (o en la ruta de `OR27_CONFIG_OPERATIVA`) y solo la aplican los
**puntos de entrada** reales (arranque del servidor, servidor MCP por stdio, utilidades de operación). El código de
biblioteca y las pruebas no la leen: sin variable de entorno, `app.almacen.backend_activo()` sigue devolviendo
`sqlite`, de modo que ninguna prueba puede escribir por accidente en la base vigente.

Una variable de entorno ya definida siempre prevalece sobre el archivo.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

CLAVES_PERMITIDAS = {"db_backend": "OR27_DB_BACKEND", "motor_pruebas": "OR27_MOTOR_PRUEBAS", "ancla_remota": "OR27_AUDIT_ANCLA_REMOTA"}
VALORES_VALIDOS = {"db_backend": ("sqlite", "postgres"), "motor_pruebas": ("gcp", "local", "docker", "wasi"), "ancla_remota": ("gcs", "off")}


def ruta_config() -> Path:
    explicita = (os.getenv("OR27_CONFIG_OPERATIVA") or "").strip()
    if explicita:
        return Path(explicita)
    base = (os.getenv("LOCALAPPDATA") or "").strip()
    raiz = Path(base) if base else Path.home() / ".local" / "share"
    return raiz / "OR27" / "config" / "operacion.json"


def leer() -> dict:
    ruta = ruta_config()
    if not ruta.is_file():
        return {}
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    if not isinstance(datos, dict):
        raise ValueError(f"Configuración operativa inválida en {ruta}: se esperaba un objeto JSON.")
    for clave, validos in VALORES_VALIDOS.items():
        if clave in datos and str(datos[clave]).strip().casefold() not in validos:
            raise ValueError(f"Configuración operativa inválida en {ruta}: {clave}={datos[clave]!r} (válidos: {validos}).")
    return datos


def escribir(**cambios) -> Path:
    desconocidas = set(cambios) - set(CLAVES_PERMITIDAS)
    if desconocidas:
        raise ValueError(f"Claves no permitidas en la configuración operativa: {sorted(desconocidas)}")
    datos = leer()
    datos.update({k: str(v).strip().casefold() for k, v in cambios.items()})
    for clave, validos in VALORES_VALIDOS.items():
        if clave in datos and datos[clave] not in validos:
            raise ValueError(f"{clave}={datos[clave]!r} no es válido (válidos: {validos}).")
    ruta = ruta_config()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, ruta)
    return ruta


def aplicar_en_punto_de_entrada() -> dict:
    """Traslada la configuración a variables de entorno aún no definidas. Devuelve lo aplicado.

    Un archivo ilegible o inválido detiene el arranque: caer en silencio a SQLite dividiría los datos en dos bases.
    """
    aplicado: dict[str, str] = {}
    for clave, variable in CLAVES_PERMITIDAS.items():
        valor = leer().get(clave)
        if valor is None:
            continue
        if not (os.getenv(variable) or "").strip():
            os.environ[variable] = str(valor).strip().casefold()
            aplicado[variable] = os.environ[variable]
    return aplicado


class BaseVigenteNoAplicada(RuntimeError):
    """El proceso iba a usar SQLite aunque esta instalación declara otra base vigente."""


def estado_almacen() -> dict:
    """Qué base usa este proceso, de dónde sale la elección y si coincide con la declarada (para `/api/salud`)."""
    from .almacen import backend_activo

    explicita = (os.getenv(CLAVES_PERMITIDAS["db_backend"]) or "").strip().casefold()
    try:
        declarada = str(leer().get("db_backend") or "").strip().casefold()
        error_config = ""
    except (OSError, ValueError) as exc:
        declarada, error_config = "", f"{type(exc).__name__}: {exc}"
    activa = backend_activo()
    return {
        "backend": activa,
        "origen": "entorno" if explicita else "defecto",
        "declarado_en_config_operativa": declarada,
        "coherente": not declarada or declarada == activa,
        "ruta_config_operativa": str(ruta_config()),
        "error_config_operativa": error_config,
    }


def exigir_base_vigente() -> dict:
    """Impide que un servicio arranque en SQLite por descuido (I16-5.1).

    Si `OR27_DB_BACKEND` está definida, manda ella: es una elección explícita
    (así trabajan las pruebas y quien quiera SQLite a propósito). Si no lo
    está y la configuración operativa declara otra base, el arranque se
    detiene: seguir crearía una segunda base vacía y dividiría los datos.
    Un archivo de configuración ilegible también detiene el arranque.
    """
    variable = CLAVES_PERMITIDAS["db_backend"]
    if (os.getenv(variable) or "").strip():
        return estado_almacen()
    declarada = str(leer().get("db_backend") or "").strip().casefold()
    if declarada and declarada != "sqlite":
        raise BaseVigenteNoAplicada(
            f"Esta instalación declara db_backend={declarada!r} en {ruta_config()}, pero el proceso arrancó sin "
            f"{variable} y usaría SQLite. Arranca con iniciar_or27_cloud.ps1, o define {variable}={declarada} "
            f"(o {variable}=sqlite si de verdad quieres una base local aparte)."
        )
    return estado_almacen()


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Configuración operativa local de OR27.")
    parser.add_argument("operacion", choices=("mostrar", "fijar", "valor"))
    parser.add_argument("--db-backend", choices=VALORES_VALIDOS["db_backend"])
    parser.add_argument("--motor-pruebas", choices=VALORES_VALIDOS["motor_pruebas"])
    parser.add_argument("--ancla-remota", choices=VALORES_VALIDOS["ancla_remota"])
    parser.add_argument("--clave", choices=tuple(CLAVES_PERMITIDAS))
    args = parser.parse_args(argv)
    if args.operacion == "fijar":
        cambios = {k: v for k, v in (("db_backend", args.db_backend), ("motor_pruebas", args.motor_pruebas), ("ancla_remota", args.ancla_remota)) if v}
        if not cambios:
            parser.error("fijar requiere --db-backend, --motor-pruebas y/o --ancla-remota")
        escribir(**cambios)
    if args.operacion == "valor":
        print(str(leer().get(args.clave or "db_backend", "")))
        return 0
    print(json.dumps({"ruta": str(ruta_config()), "config": leer()}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
