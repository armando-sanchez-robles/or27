"""Doble canal de artefactos: parches verificados de texto/código e inspectores deterministas de binarios/documentos."""
import csv
import hashlib
import io
import json
import ntpath
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import sqlite3
import struct
import tempfile
import xml.etree.ElementTree as ET
import zipfile

EXTENSIONES_EJECUTABLES_PROHIBIDAS = frozenset({
    ".exe", ".dll", ".msi", ".lnk", ".com", ".url", ".scr", ".bat", ".cmd", ".vbs", ".ps1", ".hta", ".reg",
})

EXTENSIONES_ARTEFACTO = frozenset({
    ".pdf", ".epub", ".xlsx", ".xls", ".csv", ".tsv", ".parquet", ".docx", ".pptx", ".zip",
    ".png", ".jpg", ".jpeg", ".webp", ".svg",
    ".mp3", ".wav", ".flac", ".m4a", ".ogg", ".opus", ".webm", ".mp4",
    ".blend", ".glb", ".gltf", ".fbx", ".stl", ".3mf", ".obj", ".usd", ".usda", ".usdc", ".usdz", ".vdb",
    ".sqlite", ".sqlite3", ".db",
    ".html", ".xhtml", ".opf", ".ncx", ".css", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".py", ".sql", ".sh",
    ".json", ".jsonl", ".yaml", ".yml", ".toml", ".xml", ".txt", ".md", ".ini", ".cfg", ".lock",
    ".srt", ".vtt",
})

ERRORES_FORMULA_EXCEL = frozenset({"#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!", "#NULL!", "#GETTING_DATA"})
PATRON_PLACEHOLDERS = re.compile(r"\b(?:TODO:\s*implementar|FIXME:\s*pendiente|Lorem ipsum dolor sit amet|PLACEHOLDER_[A-Z0-9_]+)\b", re.I)

CUOTAS_ARTEFACTOS = {
    "max_archivos_input": 500,
    "max_bytes_input": 100 * 1024 * 1024,
    "max_archivos_output": 128,
    "max_bytes_por_artefacto": 50 * 1024 * 1024,
    "max_bytes_output_total": 150 * 1024 * 1024,
    "max_zip_ratio": 40,
}


class ErrorArtefacto(ValueError):
    def __init__(self, codigo: str, mensaje: str, detalle: dict | None = None):
        super().__init__(mensaje)
        self.codigo = codigo
        self.detalle = detalle or {}


def ruta_artefacto_valida(nombre: str) -> str:
    if not isinstance(nombre, str) or not (0 < len(nombre) <= 180):
        raise ErrorArtefacto("INVALID_PATH_LENGTH", "La ruta del artefacto debe tener entre 1 y 180 caracteres.")
    if re.search(r'[\\:*?"<>|\x00-\x1f]', nombre):
        raise ErrorArtefacto("INVALID_PATH_CHARS", f"Caracteres no permitidos en ruta de artefacto: {nombre!r}")
    partes = nombre.split("/")
    if any(not p or p != p.strip() or p in (".", "..") or p.endswith(".") or ntpath.isreserved(p) for p in partes):
        raise ErrorArtefacto("INVALID_PATH_SEGMENTS", f"Segmentos relativos inválidos en ruta: {nombre!r}")
    ext = PureWindowsPath(nombre).suffix.lower()
    if ext in EXTENSIONES_EJECUTABLES_PROHIBIDAS:
        raise ErrorArtefacto("FORBIDDEN_EXECUTABLE_EXT", f"Extensión ejecutable prohibida por seguridad: {ext}")
    if ext and ext not in EXTENSIONES_ARTEFACTO:
        raise ErrorArtefacto(
            "UNSUPPORTED_ARTIFACT_EXT",
            f"Extensión de artefacto no admitida: {ext}",
            {"received": ext, "valid_values": sorted(EXTENSIONES_ARTEFACTO)},
        )
    return nombre


def aplicar_ediciones(contenido_base: str, ediciones: list[dict]) -> str:
    """Aplica parches exactos no solapados sobre contenido_base (evita reemitir archivos grandes completos)."""
    if not isinstance(ediciones, list) or not ediciones:
        raise ErrorArtefacto("EMPTY_EDITS", "La lista de ediciones no puede estar vacía.")
    rangos: list[tuple[int, int, str]] = []
    for idx, item in enumerate(ediciones):
        if not isinstance(item, dict) or "target" not in item or "replacement" not in item:
            raise ErrorArtefacto("INVALID_EDIT_SCHEMA", f"Edición #{idx} requiere 'target' y 'replacement'.")
        target, repl = item["target"], item["replacement"]
        if not isinstance(target, str) or not target or not isinstance(repl, str):
            raise ErrorArtefacto("INVALID_EDIT_TYPES", f"Edición #{idx} contiene tipos inválidos o target vacío.")
        pos = contenido_base.find(target)
        if pos == -1:
            raise ErrorArtefacto("EDIT_TARGET_NOT_FOUND", f"No se encontró el bloque exacto de la edición #{idx}.")
        if contenido_base.find(target, pos + 1) != -1:
            raise ErrorArtefacto("AMBIGUOUS_EDIT_TARGET", f"El bloque de la edición #{idx} aparece múltiples veces; incluye más contexto.")
        rangos.append((pos, pos + len(target), repl))

    rangos.sort(key=lambda r: r[0])
    for i in range(1, len(rangos)):
        if rangos[i][0] < rangos[i - 1][1]:
            raise ErrorArtefacto("OVERLAPPING_EDITS", "Dos ediciones se solapan sobre el mismo rango del archivo.")

    partes: list[str] = []
    cursor = 0
    for ini, fin, repl in rangos:
        partes.append(contenido_base[cursor:ini])
        partes.append(repl)
        cursor = fin
    partes.append(contenido_base[cursor:])
    return "".join(partes)


def _inspeccionar_xlsx(datos: bytes, exigir_sin_placeholders: bool) -> tuple[dict, list[str]]:
    errores: list[str] = []
    metricas = {"hojas": 0, "celdas_no_vacias": 0, "errores_formula": []}
    try:
        with zipfile.ZipFile(io.BytesIO(datos)) as zf:
            nombres = set(zf.namelist())
            if "xl/workbook.xml" not in nombres:
                return metricas, ["El archivo .xlsx carece de xl/workbook.xml."]
            shared: list[str] = []
            if "xl/sharedStrings.xml" in nombres:
                raiz_ss = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                for si in raiz_ss.iter():
                    if si.tag.endswith("}t") and si.text:
                        shared.append(si.text)
            hojas = sorted(n for n in nombres if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
            metricas["hojas"] = len(hojas)
            if not hojas:
                errores.append("El libro .xlsx no contiene hojas de cálculo.")
            errores_f = set()
            textos_muestra: list[str] = list(shared[:200])
            for hoja in hojas:
                raiz_h = ET.fromstring(zf.read(hoja))
                for celda in raiz_h.iter():
                    if not celda.tag.endswith("}c"):
                        continue
                    tipo_c = celda.attrib.get("t", "")
                    valor_txt = ""
                    for hijo in celda:
                        if hijo.tag.endswith("}v") and hijo.text is not None:
                            valor_txt = hijo.text
                        elif hijo.tag.endswith("}is"):
                            valor_txt = "".join(n.text or "" for n in hijo.iter() if n.tag.endswith("}t"))
                    if valor_txt != "":
                        metricas["celdas_no_vacias"] += 1
                    resuelto = shared[int(valor_txt)] if (tipo_c == "s" and valor_txt.isdigit() and int(valor_txt) < len(shared)) else valor_txt
                    if tipo_c == "e" or resuelto in ERRORES_FORMULA_EXCEL:
                        errores_f.add(f"{hoja}:{celda.attrib.get('r', '?')}={resuelto or 'ERROR'}")
                    elif resuelto:
                        textos_muestra.append(resuelto)
            if metricas["celdas_no_vacias"] == 0:
                errores.append("El archivo .xlsx no contiene celdas con datos.")
            if errores_f:
                metricas["errores_formula"] = sorted(errores_f)
                errores.append("Errores de fórmula detectados en .xlsx: " + ", ".join(sorted(errores_f)[:10]))
            if exigir_sin_placeholders and PATRON_PLACEHOLDERS.search("\n".join(textos_muestra)):
                errores.append("El archivo .xlsx contiene placeholders sin completar.")
    except (zipfile.BadZipFile, ET.ParseError, ValueError) as exc:
        errores.append(f"Estructura OOXML .xlsx corrupta: {exc}")
    return metricas, errores


def _inspeccionar_ooxml_doc(datos: bytes, ext: str, exigir_sin_placeholders: bool) -> tuple[dict, list[str]]:
    errores: list[str] = []
    metricas: dict = {}
    try:
        with zipfile.ZipFile(io.BytesIO(datos)) as zf:
            nombres = set(zf.namelist())
            if ext == ".docx":
                if "word/document.xml" not in nombres:
                    return metricas, ["El archivo .docx carece de word/document.xml."]
                raiz = ET.fromstring(zf.read("word/document.xml"))
                texto = " ".join(n.text.strip() for n in raiz.iter() if n.tag.endswith("}t") and n.text and n.text.strip())
                metricas["caracteres_texto"] = len(texto)
                if not texto:
                    errores.append("El documento .docx no contiene texto visible.")
                elif exigir_sin_placeholders and PATRON_PLACEHOLDERS.search(texto):
                    errores.append("El documento .docx contiene placeholders sin completar.")
            elif ext == ".pptx":
                slides = sorted(n for n in nombres if n.startswith("ppt/slides/slide") and n.endswith(".xml"))
                metricas["diapositivas"] = len(slides)
                if not slides:
                    errores.append("La presentación .pptx no contiene diapositivas.")
    except (zipfile.BadZipFile, ET.ParseError) as exc:
        errores.append(f"Estructura OOXML {ext} corrupta: {exc}")
    return metricas, errores


def _inspeccionar_pdf(datos: bytes) -> tuple[dict, list[str]]:
    errores: list[str] = []
    if not datos.startswith(b"%PDF-"):
        return {"paginas": 0}, ["Cabecera %PDF- ausente."]
    if b"%%EOF" not in datos[-2048:]:
        errores.append("Marcador %%EOF ausente al final del PDF.")
    paginas = len(re.findall(rb"/Type\s*/Page\b(?!s)", datos))
    if paginas < 1:
        errores.append("El PDF no contiene páginas válidas (/Type /Page).")
    return {"paginas": paginas}, errores


def _inspeccionar_csv(datos: bytes, delimitador: str, exigir_sin_placeholders: bool) -> tuple[dict, list[str]]:
    errores: list[str] = []
    try:
        texto = datos.decode("utf-8-sig")
    except UnicodeDecodeError:
        return {}, ["El archivo tabular no es UTF-8 válido."]
    filas = [f for f in csv.reader(io.StringIO(texto), delimiter=delimitador) if any(c.strip() for c in f)]
    if len(filas) < 2:
        return {"filas": len(filas), "columnas": len(filas[0]) if filas else 0}, ["Se requiere cabecera y al menos 1 fila de datos."]
    cols = len(filas[0])
    if cols < 1 or any(not c.strip() for c in filas[0]):
        errores.append("La cabecera contiene columnas vacías.")
    desiguales = [i + 1 for i, f in enumerate(filas) if len(f) != cols]
    if desiguales:
        errores.append(f"Filas con número inconsistente de columnas: {desiguales[:5]}")
    if exigir_sin_placeholders and PATRON_PLACEHOLDERS.search(texto):
        errores.append("El archivo tabular contiene placeholders sin completar.")
    return {"filas_datos": len(filas) - 1, "columnas": cols}, errores


def _inspeccionar_imagen(datos: bytes) -> tuple[dict, list[str]]:
    try:
        from PIL import Image

        with Image.open(io.BytesIO(datos)) as im:
            formato = (im.format or "").upper()
            w, h = im.size
            if w < 1 or h < 1 or w * h > 36_000_000:
                return {"ancho": w, "alto": h}, ["Dimensiones de imagen fuera de rango seguro."]
            im.verify()
        return {"ancho": w, "alto": h, "formato": formato}, []
    except Exception as exc:
        return {}, [f"Imagen inválida o corrupta: {exc}"]


def _inspeccionar_zip(datos: bytes) -> tuple[dict, list[str]]:
    errores: list[str] = []
    try:
        with zipfile.ZipFile(io.BytesIO(datos)) as zf:
            corrupto = zf.testzip()
            if corrupto is not None:
                errores.append(f"Entrada con CRC corrupto en ZIP: {corrupto}")
            total_uncompressed = 0
            archivos = 0
            for info in zf.infolist():
                p = PurePosixPath(info.filename)
                if p.is_absolute() or ".." in p.parts or ((info.external_attr >> 16) & 0o170000) == 0o120000:
                    errores.append(f"Entrada insegura (zip-slip o symlink) en ZIP: {info.filename}")
                if not info.is_dir():
                    archivos += 1
                    total_uncompressed += info.file_size
            if len(datos) > 0 and (total_uncompressed / max(1, len(datos))) > CUOTAS_ARTEFACTOS["max_zip_ratio"]:
                errores.append("Proporción de compresión excesiva (posible zip-bomb).")
            return {"archivos": archivos, "bytes_extraidos": total_uncompressed}, errores
    except zipfile.BadZipFile as exc:
        return {}, [f"Archivo ZIP inválido: {exc}"]


def _inspeccionar_epub3(datos: bytes) -> tuple[dict, list[str]]:
    """Validador estructural determinista de paquetes EPUB 3 (OCF 3.3 + Package Document OPF 3.0 + Navigation)."""
    errores: list[str] = []
    metricas: dict = {"archivos": 0, "capitulos_xhtml": 0, "version_opf": ""}
    try:
        with zipfile.ZipFile(io.BytesIO(datos)) as zf:
            infos = zf.infolist()
            nombres = [i.filename for i in infos]
            metricas["archivos"] = len(nombres)
            if not infos or infos[0].filename != "mimetype":
                errores.append("EPUB 3 inválido: 'mimetype' debe ser exactamente la primera entrada del archivo ZIP.")
            else:
                if infos[0].compress_type != zipfile.ZIP_STORED:
                    errores.append("EPUB 3 inválido: 'mimetype' debe almacenarse sin compresión (ZIP_STORED).")
                if zf.read("mimetype") != b"application/epub+zip":
                    errores.append("EPUB 3 inválido: contenido de 'mimetype' distinto de 'application/epub+zip'.")
            if "META-INF/container.xml" not in nombres:
                errores.append("EPUB 3 inválido: falta 'META-INF/container.xml'.")
                return metricas, errores
            raiz_cont = ET.fromstring(zf.read("META-INF/container.xml"))
            opf_path = ""
            for el in raiz_cont.iter():
                if el.tag.endswith("rootfile") and el.attrib.get("full-path"):
                    opf_path = el.attrib["full-path"]
                    break
            if not opf_path or opf_path not in nombres:
                errores.append(f"EPUB 3 inválido: rootfile OPF {opf_path!r} no existe en el contenedor.")
                return metricas, errores
            raiz_opf = ET.fromstring(zf.read(opf_path))
            metricas["version_opf"] = str(raiz_opf.attrib.get("version") or "")
            if not metricas["version_opf"].startswith("3"):
                errores.append(f"EPUB debe declarar OPF version 3.x (recibido: {metricas['version_opf']!r}).")
            base_opf = PurePosixPath(opf_path).parent
            tiene_nav = False
            xhtmls = 0
            for item in raiz_opf.iter():
                if item.tag.endswith("item") and item.attrib.get("href"):
                    href = item.attrib["href"].split("#")[0]
                    ruta_int = str((base_opf / href).as_posix()) if str(base_opf) != "." else href
                    if ruta_int not in nombres:
                        errores.append(f"Recurso declarado en OPF inexistente en ZIP: {ruta_int}")
                    props = str(item.attrib.get("properties") or "")
                    if "nav" in props.split():
                        tiene_nav = True
                    if href.endswith((".xhtml", ".html")):
                        xhtmls += 1
                        ET.fromstring(zf.read(ruta_int))
            metricas["capitulos_xhtml"] = xhtmls
            if not tiene_nav:
                errores.append("EPUB 3 inválido: falta documento de navegación con properties='nav'.")
            if xhtmls < 1:
                errores.append("EPUB 3 inválido: no contiene documentos XHTML de lectura.")
    except (zipfile.BadZipFile, ET.ParseError, KeyError) as exc:
        errores.append(f"Contenedor EPUB 3 corrupto o XML mal formado: {exc}")
    return metricas, errores


def _inspeccionar_artefacto_3d(datos: bytes, ext: str) -> tuple[dict, list[str]]:
    """Validador binario y estructural determinista de formatos 3D/CAD/VFX de Blender 5.2 LTS."""
    errores: list[str] = []
    metricas: dict = {"formato_3d": ext.lstrip(".")}
    tam = len(datos)
    if ext == ".glb":
        if tam < 20:
            return metricas, ["Archivo .glb truncado (< 20 bytes)."]
        magic, version, total_len = struct.unpack_from("<4sII", datos, 0)
        if magic != b"glTF":
            errores.append("Cabecera mágica .glb inválida (se esperaba 'glTF').")
        if version != 2:
            errores.append(f"Versión glTF binaria no soportada: {version} (se esperaba 2).")
        if total_len != tam:
            errores.append(f"Longitud declarada en cabecera .glb ({total_len}) no coincide con tamaño real ({tam}).")
        if not errores:
            c0_len, c0_type = struct.unpack_from("<II", datos, 12)
            if c0_type != 0x4E4F534A or 20 + c0_len > tam:
                errores.append("Chunk 0 JSON de .glb ausente o corrupto.")
            else:
                try:
                    gltf = json.loads(datos[20 : 20 + c0_len].decode("utf-8"))
                    ver_str = str((gltf.get("asset") or {}).get("version") or "")
                    meshes = gltf.get("meshes") or []
                    nodes = gltf.get("nodes") or []
                    mats = gltf.get("materials") or []
                    metricas.update({"gltf_version": ver_str, "meshes": len(meshes), "nodes": len(nodes), "materials": len(mats)})
                    if not ver_str.startswith("2."):
                        errores.append(f"asset.version en .glb debe ser 2.x (recibido: {ver_str!r}).")
                    if len(meshes) < 1:
                        errores.append("El archivo .glb no contiene mallas (meshes vacío).")
                except (UnicodeDecodeError, ValueError) as exc:
                    errores.append(f"JSON interno de .glb malformado: {exc}")
    elif ext == ".blend":
        if tam < 64 or not (datos.startswith(b"BLENDER") or datos.startswith(b"\x28\xb5\x2f\xfd") or datos.startswith(b"\x1f\x8b")):
            errores.append("Cabecera .blend inválida (se esperaba 'BLENDER' o bloque comprimido Zstd/Gzip).")
        else:
            metricas["compresion"] = "none" if datos.startswith(b"BLENDER") else ("zstd" if datos.startswith(b"\x28\xb5") else "gzip")
    elif ext == ".stl":
        es_binario_valido = False
        if tam >= 84:
            n_tris = struct.unpack_from("<I", datos, 80)[0]
            if n_tris > 0 and 84 + (n_tris * 50) == tam:
                es_binario_valido = True
                metricas.update({"subformato": "binary_stl", "triangulos": int(n_tris)})
        if not es_binario_valido:
            try:
                txt = datos.decode("utf-8")
                n_facets = txt.count("facet normal")
                if "solid" in txt[:128].casefold() and n_facets > 0:
                    metricas.update({"subformato": "ascii_stl", "triangulos": n_facets})
                else:
                    errores.append("Archivo .stl inválido (no cumple estructura binaria IEEE ni ASCII 'facet normal').")
            except UnicodeDecodeError:
                errores.append("Archivo .stl binario con conteo de triángulos inconsistente.")
    elif ext == ".3mf":
        try:
            with zipfile.ZipFile(io.BytesIO(datos)) as zf:
                nombres = zf.namelist()
                if "[Content_Types].xml" not in nombres:
                    errores.append("Paquete .3mf inválido: falta '[Content_Types].xml'.")
                modelos = [n for n in nombres if n.lower().endswith(".model")]
                if not modelos:
                    errores.append("Paquete .3mf inválido: falta documento 3D/*.model.")
                else:
                    raiz_m = ET.fromstring(zf.read(modelos[0]))
                    n_v = sum(1 for el in raiz_m.iter() if el.tag.endswith("vertex"))
                    n_t = sum(1 for el in raiz_m.iter() if el.tag.endswith("triangle"))
                    metricas.update({"unidad": raiz_m.attrib.get("unit", "millimeter"), "vertices": n_v, "triangulos": n_t})
                    if n_v < 4 or n_t < 4:
                        errores.append(f"Malla .3mf incompleta (vertices={n_v}, triangulos={n_t}).")
        except (zipfile.BadZipFile, ET.ParseError) as exc:
            errores.append(f"Contenedor .3mf corrupto: {exc}")
    elif ext in (".usdc", ".usd"):
        if datos.startswith(b"PXR-USDC"):
            metricas["subformato"] = "crate_binary"
        elif datos.lstrip().startswith(b"#usda"):
            metricas["subformato"] = "usda_ascii"
        else:
            errores.append(f"Cabecera OpenUSD ({ext}) inválida: se esperaba 'PXR-USDC' o '#usda'.")
    elif ext == ".usda":
        if not datos.lstrip().startswith(b"#usda"):
            errores.append("Archivo .usda debe iniciar con '#usda 1.0'.")
    elif ext == ".fbx":
        if not (datos.startswith(b"Kaydara FBX Binary") or b"FBXHeaderExtension" in datos[:512]):
            errores.append("Cabecera .fbx inválida.")
    elif ext == ".gltf":
        try:
            gltf = json.loads(datos.decode("utf-8"))
            if not str((gltf.get("asset") or {}).get("version") or "").startswith("2."):
                errores.append("Archivo .gltf requiere asset.version 2.x.")
        except (UnicodeDecodeError, ValueError) as exc:
            errores.append(f"JSON .gltf inválido: {exc}")
    elif ext == ".obj":
        try:
            txt = datos.decode("utf-8")
            if "v " not in txt or "f " not in txt:
                errores.append("Archivo .obj sin vértices ('v ') o caras ('f ').")
        except UnicodeDecodeError:
            errores.append("Archivo .obj no es UTF-8 válido.")
    elif ext == ".usdz":
        try:
            with zipfile.ZipFile(io.BytesIO(datos)) as zf:
                if not any(n.lower().endswith((".usd", ".usdc", ".usda")) for n in zf.namelist()):
                    errores.append("Contenedor .usdz sin escena USD interna.")
        except zipfile.BadZipFile as exc:
            errores.append(f"Contenedor .usdz corrupto: {exc}")
    elif ext == ".vdb":
        if tam < 32 or not datos.startswith(b" BDV"):
            errores.append("Cabecera OpenVDB (.vdb) inválida (se esperaba firma ' BDV').")
    return metricas, errores


def _inspeccionar_sqlite(datos: bytes) -> tuple[dict, list[str]]:
    if not datos.startswith(b"SQLite format 3\x00"):
        return {}, ["Cabecera SQLite3 inválida."]
    with tempfile.NamedTemporaryFile(prefix="or27-chk-", suffix=".sqlite", delete=False) as tmp:
        ruta_tmp = Path(tmp.name)
        tmp.write(datos)
    try:
        conn = sqlite3.connect(f"file:{ruta_tmp.as_posix()}?mode=ro", uri=True)
        try:
            estado = conn.execute("PRAGMA integrity_check").fetchone()[0]
            tablas = conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
        finally:
            conn.close()
        if estado != "ok":
            return {"tablas": tablas}, [f"PRAGMA integrity_check falló: {estado}"]
        return {"tablas": tablas}, []
    except sqlite3.Error as exc:
        return {}, [f"Base SQLite corrupta: {exc}"]
    finally:
        ruta_tmp.unlink(missing_ok=True)


def inspeccionar_artefacto(
    nombre_ruta: str,
    datos: bytes,
    *,
    exigir_sin_placeholders: bool = True,
    max_bytes: int = CUOTAS_ARTEFACTOS["max_bytes_por_artefacto"],
) -> dict:
    """Inspector determinista universal (compuerta G2) para artefactos binarios, documentales y textuales."""
    errores: list[str] = []
    try:
        ruta_artefacto_valida(nombre_ruta)
    except ErrorArtefacto as exc:
        errores.append(str(exc))

    tam = len(datos)
    sha256 = hashlib.sha256(datos).hexdigest()
    if tam == 0:
        errores.append("El artefacto está vacío (0 bytes).")
    if tam > max_bytes:
        errores.append(f"El artefacto supera la cuota máxima ({tam} > {max_bytes} bytes).")

    ext = PureWindowsPath(nombre_ruta).suffix.lower()
    metricas: dict = {}
    if tam > 0 and not errores:
        if ext == ".xlsx":
            metricas, err = _inspeccionar_xlsx(datos, exigir_sin_placeholders)
            errores.extend(err)
        elif ext in (".docx", ".pptx"):
            metricas, err = _inspeccionar_ooxml_doc(datos, ext, exigir_sin_placeholders)
            errores.extend(err)
        elif ext == ".pdf":
            metricas, err = _inspeccionar_pdf(datos)
            errores.extend(err)
        elif ext in (".csv", ".tsv"):
            metricas, err = _inspeccionar_csv(datos, "\t" if ext == ".tsv" else ",", exigir_sin_placeholders)
            errores.extend(err)
        elif ext == ".json":
            try:
                texto = datos.decode("utf-8-sig")
                obj = json.loads(texto, parse_constant=lambda c: (_ for _ in ()).throw(ValueError(f"Constante JSON inválida: {c}")))
                metricas["tipo_raiz"] = type(obj).__name__
                if obj in ({}, [], "", None):
                    errores.append("El objeto JSON raíz está vacío.")
                if exigir_sin_placeholders and PATRON_PLACEHOLDERS.search(texto):
                    errores.append("El archivo JSON contiene placeholders sin completar.")
            except (UnicodeDecodeError, ValueError) as exc:
                errores.append(f"JSON inválido: {exc}")
        elif ext in (".png", ".jpg", ".jpeg", ".webp"):
            metricas, err = _inspeccionar_imagen(datos)
            errores.extend(err)
        elif ext == ".zip":
            metricas, err = _inspeccionar_zip(datos)
            errores.extend(err)
        elif ext == ".epub":
            metricas, err = _inspeccionar_epub3(datos)
            errores.extend(err)
        elif ext in (".blend", ".glb", ".gltf", ".fbx", ".stl", ".3mf", ".obj", ".usd", ".usda", ".usdc", ".usdz", ".vdb"):
            metricas, err = _inspeccionar_artefacto_3d(datos, ext)
            errores.extend(err)
        elif ext in (".sqlite", ".sqlite3", ".db"):
            metricas, err = _inspeccionar_sqlite(datos)
            errores.extend(err)
        elif ext in (".txt", ".md", ".py", ".js", ".ts", ".tsx", ".html", ".css", ".sql", ".sh", ".yaml", ".yml", ".toml"):
            try:
                texto = datos.decode("utf-8")
                if not texto.strip():
                    errores.append("El archivo de texto solo contiene espacios en blanco.")
                elif exigir_sin_placeholders and PATRON_PLACEHOLDERS.search(texto):
                    errores.append("El archivo contiene placeholders sin completar.")
                metricas["lineas"] = texto.count("\n") + 1
            except UnicodeDecodeError:
                errores.append("El archivo de texto no es UTF-8 válido.")

    return {
        "valido": len(errores) == 0,
        "ruta": nombre_ruta,
        "extension": ext,
        "bytes": tam,
        "sha256": sha256,
        "metricas": metricas,
        "errores": errores,
    }


def empaquetar_zip_determinista(entradas: list[dict]) -> tuple[bytes, str]:
    """Empaqueta [{'ruta': str, 'contenido': str|bytes}] en un ZIP determinista con permisos de solo lectura."""
    if len(entradas) > CUOTAS_ARTEFACTOS["max_archivos_input"]:
        raise ErrorArtefacto("INPUT_FILE_QUOTA_EXCEEDED", "Se superó el número máximo de archivos de entrada.")
    buf = io.BytesIO()
    total = 0
    vistos: set[str] = set()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as paquete:
        for item in sorted(entradas, key=lambda x: x["ruta"]):
            ruta = ruta_artefacto_valida(item["ruta"])
            clave = ruta.casefold()
            if clave in vistos:
                raise ErrorArtefacto("DUPLICATE_ARTIFACT_PATH", f"Ruta duplicada en paquete: {ruta}")
            vistos.add(clave)
            datos = item["contenido"].encode("utf-8") if isinstance(item["contenido"], str) else bytes(item["contenido"])
            total += len(datos)
            if total > CUOTAS_ARTEFACTOS["max_bytes_input"]:
                raise ErrorArtefacto("INPUT_BYTES_QUOTA_EXCEEDED", "El paquete de entrada supera 100 MiB.")
            zinfo = zipfile.ZipInfo(ruta, (1980, 1, 1, 0, 0, 0))
            zinfo.compress_type = zipfile.ZIP_DEFLATED
            zinfo.external_attr = 0o100444 << 16
            paquete.writestr(zinfo, datos)
    raw = buf.getvalue()
    return raw, hashlib.sha256(raw).hexdigest()
