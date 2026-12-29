"""Respaldo portable de lo que hace verificable la cadena de auditoría (I16-5.3).

La llave HMAC de `event_log` se custodia con Windows DPAPI: solo la puede abrir
la misma cuenta en el mismo equipo. Si el equipo se pierde, la base en Cloud SQL
sigue ahí pero su cadena ya no se puede verificar. Este módulo exporta la llave,
el documento de anclas, su marca y el spool pendiente en un único archivo cifrado
con una contraseña que elige el titular, y los restaura en otro equipo.

Cifrado: clave derivada de la contraseña con scrypt y cifrado autenticado
(Fernet: AES-128-CBC con HMAC-SHA256). Sin la contraseña el archivo no revela
nada, y cualquier alteración hace fallar el descifrado.

Uso:
    python -m app.respaldo_auditoria exportar --salida D:\\respaldo\\or27-auditoria.bak
    python -m app.respaldo_auditoria comprobar --archivo D:\\respaldo\\or27-auditoria.bak
    python -m app.respaldo_auditoria importar --archivo D:\\respaldo\\or27-auditoria.bak

La contraseña se pide por teclado (o se lee de `OR27_RESPALDO_CONTRASENA`).
La llave nunca se imprime ni se escribe en claro.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import time

FORMATO = "or27-respaldo-auditoria"
VERSION = 1
LONGITUD_MINIMA_CONTRASENA = 12
# Parámetros de scrypt: costo de memoria ~32 MiB por intento, para encarecer la fuerza bruta.
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**15, 8, 1


class ErrorRespaldo(RuntimeError):
    pass


def _fernet(contrasena: str, sal: bytes):
    try:
        from cryptography.fernet import Fernet
    except ImportError as exc:  # pragma: no cover - depende del entorno
        raise ErrorRespaldo("Falta el paquete 'cryptography' para cifrar el respaldo.") from exc
    derivada = hashlib.scrypt(
        contrasena.encode("utf-8"), salt=sal, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32, maxmem=128 * 1024 * 1024
    )
    return Fernet(base64.urlsafe_b64encode(derivada))


def _huella(llave: bytes) -> str:
    """Identifica una llave sin revelarla: sirve para saber si dos equipos tienen la misma."""
    return hmac.new(llave, b"or27-huella-llave-auditoria", hashlib.sha256).hexdigest()[:16]


def _leer_texto(ruta: Path) -> str | None:
    try:
        return ruta.read_text(encoding="utf-8") if ruta.is_file() else None
    except OSError:
        return None


def _spool_pendiente() -> dict[str, str]:
    """Eventos que aún no llegaron a PostgreSQL; perderlos dejaría huecos en la cadena."""
    from .almacen import postgres

    try:
        ruta = postgres.ruta_spool()
    except Exception:
        return {}
    salida: dict[str, str] = {}
    # El archivo vivo, los lotes a medio drenar y los apartados por error.
    candidatos = [ruta, *sorted(ruta.parent.glob("drenando-*")), *sorted(ruta.parent.glob("aparte-*"))]
    for archivo in candidatos:
        if archivo.is_file() and archivo.suffix != ".lock":
            texto = _leer_texto(archivo)
            if texto:
                salida[archivo.name] = texto
    return salida


def exportar(destino: Path, contrasena: str) -> dict:
    """Escribe el respaldo cifrado en `destino`. Devuelve un resumen sin material secreto."""
    from . import cumplimiento

    if len(contrasena or "") < LONGITUD_MINIMA_CONTRASENA:
        raise ErrorRespaldo(f"La contraseña debe tener al menos {LONGITUD_MINIMA_CONTRASENA} caracteres.")
    llave = cumplimiento._obtener_clave_hmac_auditoria()
    contenido = {
        "llave_hex": llave.hex(),
        "anclas": _leer_texto(cumplimiento._ruta_anclas_auditoria()),
        "marca_anclas": _leer_texto(cumplimiento._ruta_marca_anclas()),
        "spool": _spool_pendiente(),
    }
    sal = secrets.token_bytes(16)
    sobre = {
        "formato": FORMATO,
        "version": VERSION,
        "creado_ts": time.time(),
        "kdf": {"nombre": "scrypt", "n": SCRYPT_N, "r": SCRYPT_R, "p": SCRYPT_P, "sal_hex": sal.hex()},
        "huella_llave": _huella(llave),
        "cifrado": _fernet(contrasena, sal).encrypt(json.dumps(contenido, ensure_ascii=False).encode("utf-8")).decode("ascii"),
    }
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_name(destino.name + ".tmp")
    tmp.write_text(json.dumps(sobre, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, destino)
    return {
        "archivo": str(destino),
        "huella_llave": sobre["huella_llave"],
        "incluye_anclas": contenido["anclas"] is not None,
        "incluye_marca": contenido["marca_anclas"] is not None,
        "archivos_spool": len(contenido["spool"]),
    }


def _abrir(origen: Path, contrasena: str) -> tuple[dict, dict]:
    try:
        sobre = json.loads(Path(origen).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ErrorRespaldo(f"No se pudo leer el respaldo: {type(exc).__name__}.") from exc
    if not isinstance(sobre, dict) or sobre.get("formato") != FORMATO or int(sobre.get("version") or 0) != VERSION:
        raise ErrorRespaldo("El archivo no es un respaldo de auditoría de OR27 de una versión conocida.")
    try:
        from cryptography.fernet import InvalidToken

        sal = bytes.fromhex(str(sobre["kdf"]["sal_hex"]))
        claro = _fernet(contrasena, sal).decrypt(str(sobre["cifrado"]).encode("ascii"))
    except InvalidToken as exc:
        raise ErrorRespaldo("Contraseña incorrecta o respaldo alterado.") from exc
    except (KeyError, ValueError, TypeError) as exc:
        raise ErrorRespaldo("El respaldo está incompleto o dañado.") from exc
    return sobre, json.loads(claro.decode("utf-8"))


def comprobar(origen: Path, contrasena: str) -> dict:
    """Descifra el respaldo y lo compara con la llave de este equipo, sin cambiar nada."""
    from . import cumplimiento

    sobre, contenido = _abrir(origen, contrasena)
    llave = bytes.fromhex(contenido["llave_hex"])
    try:
        local = _huella(cumplimiento._obtener_clave_hmac_auditoria())
    except RuntimeError:
        local = ""
    return {
        "legible": True,
        "creado_ts": sobre.get("creado_ts"),
        "huella_llave_respaldo": _huella(llave),
        "huella_llave_local": local,
        "misma_llave_que_este_equipo": bool(local) and hmac.compare_digest(local, _huella(llave)),
        "incluye_anclas": contenido.get("anclas") is not None,
        "archivos_spool": len(contenido.get("spool") or {}),
    }


def importar(origen: Path, contrasena: str, *, forzar: bool = False) -> dict:
    """Restaura llave, anclas y marca en este equipo.

    No pisa nada por defecto: si este equipo ya tiene otra llave u otras anclas,
    se detiene. Con `forzar=True` guarda antes una copia `*.previo-<fecha>` de
    cada archivo que reemplaza. El spool no se restaura solo: se deja junto al
    respaldo en `<archivo>.spool/` para drenarlo a mano.
    """
    from . import cumplimiento

    _sobre, contenido = _abrir(origen, contrasena)
    llave = bytes.fromhex(contenido["llave_hex"])
    resultado = {"llave": "sin_cambios", "anclas": "sin_cambios", "marca": "sin_cambios", "spool_extraido": 0}

    ruta_llave = cumplimiento.ruta_llave_auditoria_persistida()
    if ruta_llave is None:
        raise ErrorRespaldo(
            "Este proceso no custodia la llave en archivo (usa OR27_AUDIT_HMAC_KEY o una base temporal): no hay dónde restaurarla."
        )
    sello = time.strftime("%Y%m%d-%H%M%S")
    if ruta_llave.is_file():
        actual = cumplimiento._obtener_clave_hmac_auditoria()
        if not hmac.compare_digest(actual, llave):
            if not forzar:
                raise ErrorRespaldo(
                    "Este equipo ya tiene otra llave de auditoría. Importar la del respaldo dejaría inverificable lo firmado "
                    "con la actual. Repite con --forzar solo si de verdad quieres reemplazarla (se guarda una copia)."
                )
            os.replace(ruta_llave, ruta_llave.with_name(f"{ruta_llave.name}.previo-{sello}"))
            cumplimiento.instalar_llave_auditoria(llave)
            resultado["llave"] = "reemplazada"
    else:
        cumplimiento.instalar_llave_auditoria(llave)
        resultado["llave"] = "instalada"

    for clave, ruta, nombre in (
        ("anclas", cumplimiento._ruta_anclas_auditoria(), "anclas"),
        ("marca_anclas", cumplimiento._ruta_marca_anclas(), "marca"),
    ):
        texto = contenido.get(clave)
        if texto is None:
            continue
        if ruta.is_file():
            if _leer_texto(ruta) == texto:
                continue
            if not forzar:
                raise ErrorRespaldo(
                    f"Este equipo ya tiene un archivo de {nombre} distinto del respaldo. Repite con --forzar para reemplazarlo."
                )
            os.replace(ruta, ruta.with_name(f"{ruta.name}.previo-{sello}"))
            resultado[nombre] = "reemplazadas" if nombre == "anclas" else "reemplazada"
        else:
            resultado[nombre] = "instaladas" if nombre == "anclas" else "instalada"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(texto, encoding="utf-8")

    spool = contenido.get("spool") or {}
    if spool:
        carpeta = Path(str(origen) + ".spool")
        carpeta.mkdir(parents=True, exist_ok=True)
        for nombre_archivo, texto in spool.items():
            (carpeta / Path(nombre_archivo).name).write_text(texto, encoding="utf-8")
        resultado["spool_extraido"] = len(spool)
        resultado["carpeta_spool"] = str(carpeta)
    return resultado


def _pedir_contrasena(confirmar: bool) -> str:
    de_entorno = os.getenv("OR27_RESPALDO_CONTRASENA")
    if de_entorno:
        return de_entorno
    import getpass

    primera = getpass.getpass("Contraseña del respaldo: ")
    if confirmar and getpass.getpass("Repite la contraseña: ") != primera:
        raise ErrorRespaldo("Las contraseñas no coinciden.")
    return primera


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Respaldo cifrado de la llave y las anclas de auditoría de OR27.")
    parser.add_argument("operacion", choices=("exportar", "comprobar", "importar"))
    parser.add_argument("--salida", help="Con exportar: archivo de destino (fuera del repositorio y de OneDrive).")
    parser.add_argument("--archivo", help="Con comprobar e importar: archivo de respaldo.")
    parser.add_argument("--forzar", action="store_true", help="Con importar: reemplaza llave y anclas distintas (guarda copia).")
    args = parser.parse_args(argv)
    from . import config_operativa

    config_operativa.aplicar_en_punto_de_entrada()
    try:
        if args.operacion == "exportar":
            if not args.salida:
                parser.error("exportar requiere --salida")
            salida = exportar(Path(args.salida), _pedir_contrasena(confirmar=True))
        else:
            if not args.archivo:
                parser.error(f"{args.operacion} requiere --archivo")
            contrasena = _pedir_contrasena(confirmar=False)
            salida = comprobar(Path(args.archivo), contrasena) if args.operacion == "comprobar" else importar(
                Path(args.archivo), contrasena, forzar=args.forzar
            )
    except ErrorRespaldo as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps(salida, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
