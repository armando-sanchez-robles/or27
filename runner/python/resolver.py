import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile
import urllib.request
import zipfile

try:
    from ejecucion_contratos import ErrorEjecucion, validar_requirements
    from ejecutar import comando
except ImportError:
    from app.ejecucion_contratos import ErrorEjecucion, validar_requirements
    from runner.python.ejecutar import comando

PLATAFORMA_UV = "x86_64-manylinux_2_28"
VERSION_PYTEST = "8.3.3"
MAX_COMPRIMIDOS = 100 * 1024 * 1024
MAX_EXTRAIDOS = 250 * 1024 * 1024


def requirements_con_framework(texto, framework):
    validar_requirements(texto)
    if framework == "pytest" and not re.search(r"(?im)^\s*pytest(?:\s|$|[<>=!~])", texto):
        texto = texto.rstrip() + f"\npytest=={VERSION_PYTEST}\n"
    return texto


def normalizar_nombre(nombre):
    return re.sub(r"[-_.]+", "-", nombre).casefold()


def hashes_lock(texto):
    lineas = texto.replace("\\\n", " ").splitlines()
    salida = {}
    for linea in lineas:
        coincidencia = re.match(r"^\s*([A-Za-z0-9._-]+)(?:\[[^]]+\])?\s*==\s*([^\s]+)", linea)
        if not coincidencia:
            continue
        nombre, version = coincidencia.groups()
        hashes = set(re.findall(r"--hash=sha256:([a-f0-9]{64})", linea))
        if not hashes:
            raise ErrorEjecucion("dependencia_no_soportada", f"Falta hash para {nombre}.")
        salida[normalizar_nombre(nombre)] = (version, salida.get(normalizar_nombre(nombre), (version, set()))[1] | hashes)
    return salida


def metadatos_wheel(datos, nombre):
    with zipfile.ZipFile(io.BytesIO(datos)) as paquete:
        candidatos = [x for x in paquete.namelist() if x.endswith(".dist-info/METADATA")]
        if len(candidatos) != 1:
            raise ErrorEjecucion("dependencia_no_soportada", f"Wheel sin metadata única: {nombre}")
        campos = {}
        for linea in paquete.read(candidatos[0]).decode("utf-8", "replace").splitlines():
            if linea.startswith(("Name:", "Version:")):
                clave, valor = linea.split(":", 1)
                campos[clave] = valor.strip()
    if "Name" not in campos or "Version" not in campos:
        raise ErrorEjecucion("dependencia_no_soportada", f"Metadata incompleta: {nombre}")
    return campos["Name"], campos["Version"]


def empaquetar_validado(directorio, destino):
    directorio, destino = Path(directorio), Path(destino)
    lock = directorio / "requirements.lock"
    wheelhouse = directorio / "wheelhouse"
    if not lock.is_file() or not wheelhouse.is_dir():
        raise ErrorEjecucion("dependencia_no_soportada", "Faltan requirements.lock o wheelhouse.")
    hashes = hashes_lock(lock.read_text(encoding="utf-8"))
    wheels = sorted(p for p in wheelhouse.iterdir() if p.is_file() and p.suffix == ".whl")
    if not wheels and hashes:
        raise ErrorEjecucion("dependencia_no_soportada", "No se descargó ninguna wheel.")
    total = 0
    for ruta in wheels:
        datos = ruta.read_bytes()
        total += len(datos)
        if total > MAX_EXTRAIDOS:
            raise ErrorEjecucion("dependencia_no_soportada", "El wheelhouse supera el máximo extraído.")
        nombre, version = metadatos_wheel(datos, ruta.name)
        esperado = hashes.get(normalizar_nombre(nombre))
        if not esperado or esperado[0] != version or hashlib.sha256(datos).hexdigest() not in esperado[1]:
            raise ErrorEjecucion("dependencia_no_soportada", f"Hash o versión incorrecta para {ruta.name}.")
    destino.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as paquete:
        for ruta in [lock, *wheels]:
            info = zipfile.ZipInfo(ruta.relative_to(directorio).as_posix(), (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100444 << 16
            paquete.writestr(info, ruta.read_bytes())
    if destino.stat().st_size > MAX_COMPRIMIDOS:
        destino.unlink(missing_ok=True)
        raise ErrorEjecucion("dependencia_no_soportada", "El paquete de dependencias supera el máximo comprimido.")
    return {"sha256": hashlib.sha256(destino.read_bytes()).hexdigest(), "wheels": len(wheels), "bytes": destino.stat().st_size}


def resolver(requirements, destino, framework, segundos=300):
    requirements, destino = Path(requirements), Path(destino)
    trabajo = Path(tempfile.mkdtemp(prefix="or27-resolve-"))
    try:
        texto = requirements_con_framework(requirements.read_text(encoding="utf-8"), framework)
        (trabajo / "requirements.in").write_text(texto, encoding="utf-8")
        lock = trabajo / "requirements.lock"
        codigo, _ = comando(["uv", "pip", "compile", str(trabajo / "requirements.in"),
                 "--python-version", "3.13", "--python-platform", PLATAFORMA_UV,
                 "--only-binary=:all:", "--generate-hashes", "--output-file", str(lock)], segundos, cwd=trabajo)
        if codigo:
            raise ErrorEjecucion("dependencia_no_soportada", "uv no pudo resolver el lock con wheels y hashes.")
        codigo, _ = comando(["python", "-m", "pip", "download",
                 "--platform", "manylinux_2_28_x86_64", "--platform", "manylinux2014_x86_64", "--platform", "any",
                 "--python-version", "3.13", "--implementation", "cp", "--only-binary=:all:",
                 "--require-hashes", "-r", str(lock), "-d", str(trabajo / "wheelhouse")], segundos, cwd=trabajo)
        if codigo:
            raise ErrorEjecucion("dependencia_no_soportada", "No se pudo descargar el wheelhouse completo.")
        return empaquetar_validado(trabajo, destino)
    finally:
        shutil.rmtree(trabajo, ignore_errors=True)


def subir(url, datos):
    solicitud = urllib.request.Request(url, data=datos, method="PUT", headers={"x-ms-blob-type": "BlockBlob"})
    try:
        with urllib.request.urlopen(solicitud, timeout=60) as respuesta:
            if respuesta.status not in (200, 201, 202):
                raise ErrorEjecucion("infraestructura", "Blob rechazó el paquete de dependencias.")
    except Exception as exc:
        if isinstance(exc, ErrorEjecucion):
            raise
        raise ErrorEjecucion("infraestructura", "No se pudo publicar el paquete de dependencias.") from exc


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--requirements", default="/input/requirements.txt")
    parser.add_argument("--salida", default="/output/dependencias.zip")
    parser.add_argument("--framework", choices=("pytest", "unittest"), required=True)
    parser.add_argument("--segundos", type=int, default=300)
    args = parser.parse_args()
    try:
        actual = resolver(args.requirements, args.salida, args.framework, args.segundos)
        url = os.environ.get("OR27_DEPENDENCIAS_URL")
        if url:
            os.environ.pop("OR27_DEPENDENCIAS_URL")
            subir(url, Path(args.salida).read_bytes())
        print(json.dumps(actual, ensure_ascii=False))
        return 0
    except ErrorEjecucion as exc:
        print(json.dumps({"categoria": exc.categoria, "error": str(exc)}, ensure_ascii=False))
        return 2
    except (OSError, ValueError) as exc:
        print(json.dumps({"categoria": "infraestructura", "error": str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
