"""Academia Cognitiva y Estantería Departamental de Empresas Gemelas (`ADR-034`).

Implementa el sistema de conocimiento profundo en 2 capas para cada departamento y puesto:
1. **Cosecha Legal Triple (Cero Piratería + Anti-SSRF + Escudo G0):**
   - Papers científicos *Open Access* desde `arXiv`, `OpenAlex` y `EuropePMC`.
   - Libros académicos y monografías abiertas desde `DOAB` (*Directory of Open Access Books*) y `Open Library`.
   - Bóveda privada de libros/papers propios del usuario (`.pdf`, `.epub`, `.docx`, `.md`, `.txt`, `.html`) con
     saneamiento anti-Zip-Slip, anti-injection `G0` y deduplicación por `SHA-256`.
2. **Destilación en 2 Capas (Velocidad máxima sin *Context Rot*):**
   - **Capa 1 (Fase de Academia):** destila las obras de la estantería en un **Playbook Cognitivo compacto (`<= 4 KiB`)**
     con leyes del estado del arte, anti-patrones y criterios de veto anclados a citas reales (`DOI` / `ISBN` / obra).
   - **Capa 2 (Estantería Departamental RAG L3 en vivo):** indexa fragmentos por `(empresa_id, departamento_id)` y
     recupera pasajes exactos reordenados opcionalmente con **`Cohere Rerank 5.0 Pro`** en `<400 ms`.
"""
from __future__ import annotations

import hashlib
import html
import io
import json
import math
from pathlib import Path
import re
import threading
import time
from typing import Any, Callable
import urllib.error
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET
import zipfile

from . import compuertas, estado as db, perfiles_mcp, seguridad_llm
from .almacen import es_postgres

HOSTS_ACADEMICOS_AUTORIZADOS = frozenset(
    {
        "export.arxiv.org",
        "api.openalex.org",
        "www.ebi.ac.uk",
        "openlibrary.org",
        "directory.doabooks.org",
    }
)

MAX_BYTES_LIBRO_USUARIO = 25 * 1024 * 1024  # 25 MiB por archivo subido a la estantería
MAX_BYTES_PLAYBOOK_ROL = 4096  # Presupuesto estricto Zero-Bloat <= 4 KiB por departamento
TAM_FRAGMENTO_CHARS = 1100
SOLAPAMIENTO_CHARS = 160
TIMEOUT_COSECHA_S = 14.0

_TABLAS_ACADEMIA_LISTAS: set[str] = set()
_ACADEMIA_LOCK = threading.Lock()


class ErrorAcademiaEmpresa(RuntimeError):
    pass


class ErrorSeguridadAcademia(PermissionError):
    pass


def asegurar_tablas_academia() -> None:
    clave = "postgres" if es_postgres() else f"sqlite:{db.DB}"
    with _ACADEMIA_LOCK:
        if clave in _TABLAS_ACADEMIA_LISTAS and (es_postgres() or Path(db.DB).is_file()):
            return
        if es_postgres():
            from .almacen import postgres

            with postgres.conexion_pg() as conn:
                if not postgres.tablas_existen_pg("orquestador.biblioteca_departamental", conn=conn):
                    conn.execute(
                        """CREATE TABLE IF NOT EXISTS orquestador.biblioteca_departamental (
                            id TEXT PRIMARY KEY,
                            empresa_id TEXT NOT NULL,
                            departamento_id TEXT NOT NULL,
                            tipo_obra TEXT NOT NULL,
                            titulo TEXT NOT NULL,
                            autores TEXT NOT NULL DEFAULT '',
                            anio INTEGER NOT NULL DEFAULT 0,
                            identificador_externo TEXT NOT NULL DEFAULT '',
                            fuente TEXT NOT NULL DEFAULT '',
                            url_origen TEXT NOT NULL DEFAULT '',
                            sha256 TEXT NOT NULL,
                            resumen TEXT NOT NULL DEFAULT '',
                            fragmentos_json JSONB NOT NULL DEFAULT '[]'::jsonb,
                            created DOUBLE PRECISION NOT NULL,
                            UNIQUE (empresa_id, departamento_id, sha256)
                        )"""
                    )
                    conn.execute(
                        "CREATE INDEX IF NOT EXISTS bib_depto_emp_idx ON orquestador.biblioteca_departamental (empresa_id, departamento_id)"
                    )
        else:
            db.DB.parent.mkdir(parents=True, exist_ok=True)
            with db.conexion() as conn:
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS biblioteca_departamental (
                        id TEXT PRIMARY KEY,
                        empresa_id TEXT NOT NULL,
                        departamento_id TEXT NOT NULL,
                        tipo_obra TEXT NOT NULL,
                        titulo TEXT NOT NULL,
                        autores TEXT NOT NULL DEFAULT '',
                        anio INTEGER NOT NULL DEFAULT 0,
                        identificador_externo TEXT NOT NULL DEFAULT '',
                        fuente TEXT NOT NULL DEFAULT '',
                        url_origen TEXT NOT NULL DEFAULT '',
                        sha256 TEXT NOT NULL,
                        resumen TEXT NOT NULL DEFAULT '',
                        fragmentos_json TEXT NOT NULL DEFAULT '[]',
                        created REAL NOT NULL,
                        UNIQUE (empresa_id, departamento_id, sha256)
                    )"""
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS bib_depto_emp_idx ON biblioteca_departamental (empresa_id, departamento_id)"
                )
        _TABLAS_ACADEMIA_LISTAS.add(clave)


def validar_url_academica_segura(url: str) -> str:
    texto = (url or "").strip()
    partes = urllib.parse.urlsplit(texto)
    host = (partes.hostname or "").casefold()
    if partes.scheme != "https" or partes.port not in (None, 443):
        raise ErrorSeguridadAcademia(f"Solo se permite HTTPS puerto 443 hacia repositorios académicos autorizados: {host!r}")
    if partes.username or partes.password or ".." in partes.path:
        raise ErrorSeguridadAcademia("URL académica con credenciales embebidas o path traversal bloqueada.")
    if host not in HOSTS_ACADEMICOS_AUTORIZADOS:
        raise ErrorSeguridadAcademia(f"Repositorio académico {host!r} fuera de la lista blanca anti-SSRF de OR27.")
    return texto


def _auditar_consulta_sin_pii(consulta: str) -> str:
    limpia = (consulta or "").strip()
    if not 2 <= len(limpia) <= 600:
        raise ValueError("La consulta bibliográfica debe tener entre 2 y 600 caracteres.")
    g0 = compuertas.evaluar_g0(limpia)
    red = seguridad_llm.redactar_pii_y_secretos_l1(limpia)
    if g0["contiene_sensibles"] or red["total_redacciones"] > 0:
        raise ErrorSeguridadAcademia(
            "Cosecha bibliográfica externa bloqueada: G0/DLP detectó PII o credenciales en la consulta."
        )
    return limpia


def _sanitizar_texto_obra(texto: str) -> str:
    crudo = re.sub(r"\x00+", "", str(texto or ""))
    crudo = re.sub(r"[ \t]+", " ", crudo)
    crudo = re.sub(r"\n{3,}", "\n\n", crudo).strip()
    red = seguridad_llm.redactar_pii_y_secretos_l1(crudo)
    limpio = str(red["texto"])
    for nombre_pat, pat in seguridad_llm.PATRONES_INYECCION_INDIRECTA:
        limpio = pat.sub(f"[BLOQUEADO_G0_{nombre_pat}]", limpio)
    return limpio


def fragmentar_texto_obra(texto: str, *, tam_max: int = TAM_FRAGMENTO_CHARS, solape: int = SOLAPAMIENTO_CHARS) -> list[str]:
    limpio = _sanitizar_texto_obra(texto)
    if not limpio:
        return []
    if len(limpio) <= tam_max:
        return [limpio]
    fragmentos: list[str] = []
    pos = 0
    paso = max(200, tam_max - solape)
    while pos < len(limpio) and len(fragmentos) < 80:
        trozo = limpio[pos : pos + tam_max].strip()
        if trozo:
            fragmentos.append(trozo)
        pos += paso
    return fragmentos


def _http_get_academico_defecto(url: str, timeout_s: float = TIMEOUT_COSECHA_S) -> bytes:
    segura = validar_url_academica_segura(url)
    req = urllib.request.Request(segura, method="GET")
    req.add_header("User-Agent", "OR27-DepartmentalAcademy/6.1 (OpenAccess Research Harvester)")
    req.add_header("Accept", "application/json, application/atom+xml, application/xml, text/xml;q=0.9")
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        return resp.read(2 * 1024 * 1024)


def _reconstruir_abstract_openalex(inv: dict | None) -> str:
    if not isinstance(inv, dict) or not inv:
        return ""
    pares: list[tuple[int, str]] = []
    for palabra, posiciones in inv.items():
        if isinstance(posiciones, list):
            for p in posiciones:
                if isinstance(p, int) and 0 <= p <= 10000:
                    pares.append((p, str(palabra)))
    if not pares:
        return ""
    pares.sort(key=lambda x: x[0])
    return " ".join(w for _, w in pares)


def buscar_papers_arxiv(
    consulta: str,
    *,
    max_resultados: int = 3,
    http_get: Callable[[str], bytes] | None = None,
) -> list[dict[str, Any]]:
    q = _auditar_consulta_sin_pii(consulta)
    lim = max(1, min(10, int(max_resultados or 3)))
    params = urllib.parse.urlencode({"search_query": f"all:{q}", "start": "0", "max_results": str(lim), "sortBy": "relevance"})
    url = f"https://export.arxiv.org/api/query?{params}"
    getter = http_get or _http_get_academico_defecto
    raw_xml = getter(url)
    root = ET.fromstring(raw_xml.decode("utf-8", errors="replace"))
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    obras: list[dict[str, Any]] = []
    for entry in root.findall("atom:entry", ns):
        titulo = re.sub(r"\s+", " ", (entry.findtext("atom:title", default="", namespaces=ns) or "")).strip()
        resumen = re.sub(r"\s+", " ", (entry.findtext("atom:summary", default="", namespaces=ns) or "")).strip()
        id_url = (entry.findtext("atom:id", default="", namespaces=ns) or "").strip()
        publicado = (entry.findtext("atom:published", default="", namespaces=ns) or "")[:4]
        autores = [
            (a.findtext("atom:name", default="", namespaces=ns) or "").strip()
            for a in entry.findall("atom:author", ns)
        ]
        if not titulo or not resumen:
            continue
        arxiv_id = id_url.rsplit("/", 1)[-1] if "/" in id_url else id_url
        obras.append(
            {
                "tipo_obra": "paper_cientifico",
                "titulo": titulo,
                "autores": ", ".join(x for x in autores if x)[:240],
                "anio": int(publicado) if publicado.isdigit() else 0,
                "identificador_externo": f"arXiv:{arxiv_id}",
                "fuente": "arXiv Open Access",
                "url_origen": id_url,
                "contenido": f"Título: {titulo}\nAutores: {', '.join(autores[:6])}\nFuente: arXiv:{arxiv_id}\n\nResumen científico:\n{resumen}",
            }
        )
    return obras


def buscar_obras_openalex(
    consulta: str,
    *,
    incluir_libros: bool = True,
    max_resultados: int = 4,
    http_get: Callable[[str], bytes] | None = None,
) -> list[dict[str, Any]]:
    q = _auditar_consulta_sin_pii(consulta)
    lim = max(1, min(10, int(max_resultados or 4)))
    filtro = "is_oa:true,has_abstract:true"
    params = urllib.parse.urlencode({"search": q, "filter": filtro, "per-page": str(lim)})
    url = f"https://api.openalex.org/works?{params}"
    getter = http_get or _http_get_academico_defecto
    datos = json.loads(getter(url).decode("utf-8", errors="replace"))
    obras: list[dict[str, Any]] = []
    for item in (datos.get("results") or [])[:lim]:
        titulo = str(item.get("display_name") or item.get("title") or "").strip()
        tipo_raw = str(item.get("type") or "").casefold()
        if not incluir_libros and "book" in tipo_raw:
            continue
        abstract = _reconstruir_abstract_openalex(item.get("abstract_inverted_index"))
        if not titulo or not abstract:
            continue
        autores = [
            str(((au or {}).get("author") or {}).get("display_name") or "").strip()
            for au in (item.get("authorships") or [])[:6]
        ]
        doi = str(item.get("doi") or item.get("id") or "").strip()
        anio = int(item.get("publication_year") or 0)
        citas = int(item.get("cited_by_count") or 0)
        es_libro = "book" in tipo_raw or "monograph" in tipo_raw
        obras.append(
            {
                "tipo_obra": "libro_open_access" if es_libro else "paper_cientifico",
                "titulo": titulo,
                "autores": ", ".join(a for a in autores if a)[:240],
                "anio": anio,
                "identificador_externo": doi,
                "fuente": f"OpenAlex OA ({citas} citas)",
                "url_origen": str(((item.get("open_access") or {}).get("oa_url")) or doi),
                "contenido": (
                    f"Título: {titulo}\nTipo: {'Libro / Monografía OA' if es_libro else 'Paper Revisado por Pares'}\n"
                    f"Autores: {', '.join(a for a in autores if a)}\nAño: {anio} · Citas: {citas} · ID: {doi}\n\n"
                    f"Síntesis técnica:\n{abstract}"
                ),
            }
        )
    return obras


def buscar_libros_open_library(
    consulta: str,
    *,
    max_resultados: int = 3,
    http_get: Callable[[str], bytes] | None = None,
) -> list[dict[str, Any]]:
    q = _auditar_consulta_sin_pii(consulta)
    lim = max(1, min(8, int(max_resultados or 3)))
    params = urllib.parse.urlencode(
        {"q": q, "limit": str(lim), "fields": "key,title,author_name,first_publish_year,isbn,subject,first_sentence"}
    )
    url = f"https://openlibrary.org/search.json?{params}"
    getter = http_get or _http_get_academico_defecto
    datos = json.loads(getter(url).decode("utf-8", errors="replace"))
    libros: list[dict[str, Any]] = []
    for doc in (datos.get("docs") or [])[:lim]:
        titulo = str(doc.get("title") or "").strip()
        if not titulo:
            continue
        autores = [str(a).strip() for a in (doc.get("author_name") or [])[:4]]
        anio = int(doc.get("first_publish_year") or 0)
        temas = [str(s).strip() for s in (doc.get("subject") or [])[:10]]
        oracion = doc.get("first_sentence")
        if isinstance(oracion, list):
            oracion = " ".join(str(x) for x in oracion[:2])
        isbn_list = doc.get("isbn") or []
        isbn = f"ISBN:{isbn_list[0]}" if isbn_list else str(doc.get("key") or "")
        key_ol = str(doc.get("key") or "")
        url_ol = f"https://openlibrary.org{key_ol}" if key_ol.startswith("/") else "https://openlibrary.org"
        cuerpo = (
            f"Libro / Tratado: {titulo}\nAutores: {', '.join(autores) or 'Referencia académica'}\n"
            f"Año: {anio} · Identificador: {isbn}\n"
            f"Ejes temáticos: {', '.join(temas) or q}\n"
            f"Extracto inicial: {oracion or 'Obra de referencia disciplinar para el puesto.'}"
        )
        libros.append(
            {
                "tipo_obra": "libro_referencia",
                "titulo": titulo,
                "autores": ", ".join(autores)[:240],
                "anio": anio,
                "identificador_externo": isbn[:120],
                "fuente": "Open Library / Catálogo Bibliográfico",
                "url_origen": url_ol,
                "contenido": cuerpo,
            }
        )
    return libros


def registrar_obra_en_estanteria(
    *,
    empresa_id: str,
    departamento_id: str,
    tipo_obra: str,
    titulo: str,
    contenido: str,
    autores: str = "",
    anio: int = 0,
    identificador_externo: str = "",
    fuente: str = "Biblioteca OR27",
    url_origen: str = "",
) -> dict[str, Any]:
    """Indexa un paper científico o libro en la estantería de un departamento con deduplicación SHA-256."""
    asegurar_tablas_academia()
    emp = (empresa_id or "").strip()
    dep = (departamento_id or "").strip()
    tit = _sanitizar_texto_obra(titulo)[:300]
    if not emp or not dep or not tit:
        raise ValueError("empresa_id, departamento_id y titulo son obligatorios.")
    texto_limpio = _sanitizar_texto_obra(contenido)
    if len(texto_limpio) < 20:
        raise ValueError("El contenido de la obra es demasiado corto para indexarse en la estantería.")

    fragmentos = fragmentar_texto_obra(texto_limpio)
    sha = hashlib.sha256(f"{tit}\n{texto_limpio}".encode("utf-8")).hexdigest()
    resumen = fragmentos[0][:420] if fragmentos else texto_limpio[:420]
    obra_id = f"bib-{uuid.uuid4().hex[:12]}"
    ahora = time.time()

    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            existente = conn.execute(
                "SELECT id FROM orquestador.biblioteca_departamental WHERE empresa_id = %s AND departamento_id = %s AND sha256 = %s",
                (emp, dep, sha),
            ).fetchone()
            if existente:
                return {"id": existente["id"], "duplicado": True, "sha256": sha, "fragmentos": len(fragmentos), "titulo": tit}
            conn.execute(
                """INSERT INTO orquestador.biblioteca_departamental
                   (id, empresa_id, departamento_id, tipo_obra, titulo, autores, anio,
                    identificador_externo, fuente, url_origen, sha256, resumen, fragmentos_json, created)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)""",
                (
                    obra_id,
                    emp,
                    dep,
                    tipo_obra,
                    tit,
                    autores[:240],
                    int(anio or 0),
                    identificador_externo[:160],
                    fuente[:120],
                    url_origen[:400],
                    sha,
                    resumen,
                    json.dumps(fragmentos, ensure_ascii=False),
                    ahora,
                ),
            )
    else:
        with db.conexion() as conn:
            existente = conn.execute(
                "SELECT id FROM biblioteca_departamental WHERE empresa_id = ? AND departamento_id = ? AND sha256 = ?",
                (emp, dep, sha),
            ).fetchone()
            if existente:
                return {"id": existente["id"], "duplicado": True, "sha256": sha, "fragmentos": len(fragmentos), "titulo": tit}
            conn.execute(
                """INSERT INTO biblioteca_departamental
                   (id, empresa_id, departamento_id, tipo_obra, titulo, autores, anio,
                    identificador_externo, fuente, url_origen, sha256, resumen, fragmentos_json, created)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    obra_id,
                    emp,
                    dep,
                    tipo_obra,
                    tit,
                    autores[:240],
                    int(anio or 0),
                    identificador_externo[:160],
                    fuente[:120],
                    url_origen[:400],
                    sha,
                    resumen,
                    json.dumps(fragmentos, ensure_ascii=False),
                    ahora,
                ),
            )

    return {
        "id": obra_id,
        "duplicado": False,
        "empresa_id": emp,
        "departamento_id": dep,
        "tipo_obra": tipo_obra,
        "titulo": tit,
        "autores": autores[:240],
        "anio": int(anio or 0),
        "identificador_externo": identificador_externo[:160],
        "fuente": fuente[:120],
        "sha256": sha,
        "fragmentos": len(fragmentos),
    }


def _extraer_texto_zip_seguro(raw_bytes: bytes, filtro_ext: tuple[str, ...]) -> str:
    """Extrae texto XML/XHTML de contenedores `.epub` o `.docx` con protección anti-Zip-Bomb y anti-Zip-Slip."""
    textos: list[str] = []
    acumulado = 0
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        infos = zf.infolist()
        if len(infos) > 600:
            raise ValueError("El archivo comprimido contiene demasiadas entradas internas (>600).")
        for info in infos:
            nombre = info.filename.replace("\\", "/")
            if ".." in nombre or nombre.startswith("/"):
                raise ErrorSeguridadAcademia("Entrada con path traversal detectada dentro del documento.")
            if not nombre.lower().endswith(filtro_ext):
                continue
            if info.file_size > 8 * 1024 * 1024:
                continue
            acumulado += info.file_size
            if acumulado > 20 * 1024 * 1024:
                break
            contenido_xml = zf.read(info).decode("utf-8", errors="replace")
            limpio = html.unescape(re.sub(r"<[^>]+>", " ", contenido_xml))
            limpio = re.sub(r"\s+", " ", limpio).strip()
            if limpio:
                textos.append(limpio)
    return "\n\n".join(textos)


def _extraer_texto_pdf_seguro(raw_bytes: bytes) -> str:
    for mod_name in ("pypdf", "PyPDF2"):
        try:
            mod = __import__(mod_name)
            reader = mod.PdfReader(io.BytesIO(raw_bytes))
            pags = [(p.extract_text() or "").strip() for p in reader.pages[:180]]
            unido = "\n\n".join(x for x in pags if x)
            if len(unido) >= 40:
                return unido
        except Exception:
            pass
    # Fallback ligero para PDFs sin compresión de stream o pruebas unitarias
    cadenas = re.findall(rb"\(([^\(\)]{4,400})\)\s*Tj", raw_bytes)
    if cadenas:
        return " ".join(c.decode("latin-1", errors="ignore") for c in cadenas[:2000])
    raise ValueError("No se pudo extraer texto legible del PDF (si es escaneado, conviértelo con Mistral OCR 4.1 o sube .md/.txt/.epub/.docx).")


def ingestar_archivo_libro_usuario(
    *,
    empresa_id: str,
    departamento_id: str,
    nombre_archivo: str,
    datos_bytes: bytes,
    titulo: str = "",
    autores: str = "",
) -> dict[str, Any]:
    """Recibe un libro, paper o manual propio subido por el usuario y lo indexa en la estantería del departamento."""
    if not datos_bytes:
        raise ValueError("El archivo subido está vacío.")
    if len(datos_bytes) > MAX_BYTES_LIBRO_USUARIO:
        raise ValueError("El archivo supera el límite de 25 MiB por obra en la estantería.")

    ext = Path(nombre_archivo or "").suffix.lower()
    if ext in (".txt", ".md", ".markdown", ".csv", ".json"):
        texto = datos_bytes.decode("utf-8", errors="replace")
        tipo = "libro_propio_usuario"
    elif ext in (".html", ".htm", ".xml"):
        crudo = datos_bytes.decode("utf-8", errors="replace")
        texto = html.unescape(re.sub(r"<[^>]+>", " ", crudo))
        tipo = "monografia_usuario"
    elif ext == ".epub":
        texto = _extraer_texto_zip_seguro(datos_bytes, (".xhtml", ".html", ".htm", ".xml"))
        tipo = "ebook_epub_usuario"
    elif ext == ".docx":
        texto = _extraer_texto_zip_seguro(datos_bytes, ("word/document.xml",))
        tipo = "manual_docx_usuario"
    elif ext == ".pdf":
        texto = _extraer_texto_pdf_seguro(datos_bytes)
        tipo = "paper_o_libro_pdf_usuario"
    else:
        raise ValueError("Formato no soportado para la estantería. Usa PDF, EPUB, DOCX, Markdown (.md), TXT o HTML.")

    tit_final = (titulo or Path(nombre_archivo).stem.replace("_", " ").replace("-", " ")).strip()
    return registrar_obra_en_estanteria(
        empresa_id=empresa_id,
        departamento_id=departamento_id,
        tipo_obra=tipo,
        titulo=tit_final,
        autores=autores or "Biblioteca privada del usuario",
        identificador_externo=f"local:{Path(nombre_archivo).name}",
        fuente="Bóveda Propia del Usuario",
        contenido=texto,
    )


def listar_estanteria_empresa(empresa_id: str, departamento_id: str = "") -> list[dict[str, Any]]:
    asegurar_tablas_academia()
    emp = (empresa_id or "").strip()
    dep = (departamento_id or "").strip()
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            if dep:
                filas = conn.execute(
                    """SELECT id, empresa_id, departamento_id, tipo_obra, titulo, autores, anio,
                              identificador_externo, fuente, url_origen, sha256, resumen, fragmentos_json, created
                       FROM orquestador.biblioteca_departamental
                       WHERE empresa_id = %s AND departamento_id = %s ORDER BY created DESC""",
                    (emp, dep),
                ).fetchall()
            else:
                filas = conn.execute(
                    """SELECT id, empresa_id, departamento_id, tipo_obra, titulo, autores, anio,
                              identificador_externo, fuente, url_origen, sha256, resumen, fragmentos_json, created
                       FROM orquestador.biblioteca_departamental
                       WHERE empresa_id = %s ORDER BY departamento_id ASC, created DESC""",
                    (emp,),
                ).fetchall()
    else:
        with db.conexion() as conn:
            if dep:
                filas = conn.execute(
                    """SELECT id, empresa_id, departamento_id, tipo_obra, titulo, autores, anio,
                              identificador_externo, fuente, url_origen, sha256, resumen, fragmentos_json, created
                       FROM biblioteca_departamental
                       WHERE empresa_id = ? AND departamento_id = ? ORDER BY created DESC""",
                    (emp, dep),
                ).fetchall()
            else:
                filas = conn.execute(
                    """SELECT id, empresa_id, departamento_id, tipo_obra, titulo, autores, anio,
                              identificador_externo, fuente, url_origen, sha256, resumen, fragmentos_json, created
                       FROM biblioteca_departamental
                       WHERE empresa_id = ? ORDER BY departamento_id ASC, created DESC""",
                    (emp,),
                ).fetchall()

    salida: list[dict[str, Any]] = []
    for f in filas:
        frags = f["fragmentos_json"]
        if isinstance(frags, str):
            try:
                frags = json.loads(frags)
            except ValueError:
                frags = []
        salida.append(
            {
                "id": f["id"],
                "empresa_id": f["empresa_id"],
                "departamento_id": f["departamento_id"],
                "tipo_obra": f["tipo_obra"],
                "titulo": f["titulo"],
                "autores": f["autores"],
                "anio": int(f["anio"] or 0),
                "identificador_externo": f["identificador_externo"],
                "fuente": f["fuente"],
                "url_origen": f["url_origen"],
                "sha256": f["sha256"],
                "resumen": f["resumen"],
                "num_fragmentos": len(frags) if isinstance(frags, list) else 0,
                "created": float(f["created"] or 0),
            }
        )
    return salida


def cosechar_literatura_departamento(
    *,
    empresa_id: str,
    departamento_id: str,
    consulta_especialidad: str,
    max_papers: int = 3,
    max_libros: int = 2,
    http_get: Callable[[str], bytes] | None = None,
) -> dict[str, Any]:
    """Descarga e indexa papers científicos OA (`arXiv` + `OpenAlex`) y libros (`Open Library`) para un departamento."""
    q = _auditar_consulta_sin_pii(consulta_especialidad)
    recolectadas: list[dict[str, Any]] = []
    errores_fuentes: list[str] = []

    for nombre_f, fn in (
        ("arxiv", lambda: buscar_papers_arxiv(q, max_resultados=max(1, max_papers // 2 + 1), http_get=http_get)),
        ("openalex", lambda: buscar_obras_openalex(q, incluir_libros=True, max_resultados=max_papers, http_get=http_get)),
        ("openlibrary", lambda: buscar_libros_open_library(q, max_resultados=max_libros, http_get=http_get)),
    ):
        try:
            recolectadas.extend(fn())
        except ErrorSeguridadAcademia:
            raise
        except Exception as exc:
            errores_fuentes.append(f"{nombre_f}: {type(exc).__name__}")

    insertadas = []
    duplicadas = 0
    for obra in recolectadas:
        reg = registrar_obra_en_estanteria(
            empresa_id=empresa_id,
            departamento_id=departamento_id,
            tipo_obra=obra["tipo_obra"],
            titulo=obra["titulo"],
            autores=obra.get("autores", ""),
            anio=int(obra.get("anio") or 0),
            identificador_externo=obra.get("identificador_externo", ""),
            fuente=obra.get("fuente", ""),
            url_origen=obra.get("url_origen", ""),
            contenido=obra["contenido"],
        )
        if reg.get("duplicado"):
            duplicadas += 1
        else:
            insertadas.append(reg)

    return {
        "empresa_id": empresa_id,
        "departamento_id": departamento_id,
        "consulta": q,
        "nuevas_indexadas": len(insertadas),
        "duplicadas_omitidas": duplicadas,
        "obras": insertadas,
        "avisos_fuentes": errores_fuentes,
    }


def _puntaje_lexico_bm25_ligero(tokens_q: list[str], texto_doc: str) -> float:
    low = texto_doc.casefold()
    if not tokens_q:
        return 1.0
    score = 0.0
    for tok in tokens_q:
        apariciones = low.count(tok)
        if apariciones > 0:
            score += 1.0 + math.log1p(apariciones)
    return score


def consultar_estanteria_departamental(
    *,
    empresa_id: str,
    departamento_id: str,
    consulta: str,
    top_k: int = 4,
    usar_cohere_rerank: bool = True,
    contiene_sensibles: bool = False,
) -> dict[str, Any]:
    """Recupera los pasajes más relevantes de los papers y libros del departamento (RAG L3 con Cohere Rerank opcional)."""
    asegurar_tablas_academia()
    emp = (empresa_id or "").strip()
    dep = (departamento_id or "").strip()
    lim = max(1, min(10, int(top_k or 4)))

    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            filas = conn.execute(
                """SELECT titulo, autores, anio, tipo_obra, identificador_externo, fuente, fragmentos_json
                   FROM orquestador.biblioteca_departamental
                   WHERE empresa_id = %s AND departamento_id = %s""",
                (emp, dep),
            ).fetchall()
    else:
        with db.conexion() as conn:
            filas = conn.execute(
                """SELECT titulo, autores, anio, tipo_obra, identificador_externo, fuente, fragmentos_json
                   FROM biblioteca_departamental
                   WHERE empresa_id = ? AND departamento_id = ?""",
                (emp, dep),
            ).fetchall()

    tokens_q = [t for t in re.findall(r"[a-záéíóúñ0-9]{3,}", (consulta or "").casefold()) if len(t) >= 3][:24]
    candidatos: list[dict[str, Any]] = []
    for f in filas:
        frags = f["fragmentos_json"]
        if isinstance(frags, str):
            try:
                frags = json.loads(frags)
            except ValueError:
                frags = []
        if not isinstance(frags, list):
            continue
        cita = f"{f['titulo']} ({f['autores'] or f['fuente']}, {f['anio'] or 's.f.'} · {f['identificador_externo'] or f['tipo_obra']})"
        for idx, texto_f in enumerate(frags):
            sc = _puntaje_lexico_bm25_ligero(tokens_q, f"{f['titulo']} {texto_f}")
            candidatos.append(
                {
                    "cita": cita,
                    "tipo_obra": f["tipo_obra"],
                    "fragmento_idx": idx,
                    "texto": str(texto_f),
                    "score_local": round(sc, 4),
                }
            )

    if not candidatos:
        return {"pasajes": [], "motor_rerank": "sin_obras", "sobre_seguro": ""}

    candidatos.sort(key=lambda x: x["score_local"], reverse=True)
    preseleccion = candidatos[: min(20, len(candidatos))]
    motor_usado = "bm25_local"

    if usar_cohere_rerank and not contiene_sensibles and len(preseleccion) > 1 and (consulta or "").strip():
        try:
            from . import cohere_integracion

            if cohere_integracion.cohere_disponible():
                docs_str = [f"[{c['cita']}]\n{c['texto']}" for c in preseleccion]
                rr = cohere_integracion.reordenar_documentos_cohere(
                    consulta[:1000],
                    docs_str,
                    top_n=lim,
                    task_id=f"emp-{emp[:16]}",
                )
                reordenados = []
                for item in rr.get("resultados", []):
                    i_orig = int(item["index"])
                    if 0 <= i_orig < len(preseleccion):
                        elegido = dict(preseleccion[i_orig])
                        elegido["score_cohere"] = item.get("relevance_score", 0.0)
                        reordenados.append(elegido)
                if reordenados:
                    preseleccion = reordenados
                    motor_usado = str(rr.get("modelo") or "cohere-rerank-l3")
        except Exception:
            motor_usado = "bm25_local_fallback"

    finales = preseleccion[:lim]
    bloque_texto = "\n\n".join(f"• Fuente verificada: {p['cita']}\n  Pasaje: {p['texto']}" for p in finales)
    blindado = perfiles_mcp.blindar_respuesta_conector_externo(
        bloque_texto,
        conector=f"estanteria_{dep}",
    )
    return {
        "pasajes": finales,
        "total_obras_departamento": len(filas),
        "motor_rerank": motor_usado,
        "sobre_seguro": blindado["sobre_seguro"],
    }


def destilar_playbook_desde_estanteria(
    *,
    empresa_id: str,
    departamento_id: str,
    nombre_departamento: str,
    playbook_base: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Fase de Academia: destila las obras indexadas del departamento en un Playbook compacto `<= 4 KiB`."""
    obras = listar_estanteria_empresa(empresa_id, departamento_id)
    base = dict(playbook_base or {})
    citas = [
        f"{o['titulo']} ({o['autores'] or o['fuente']}, {o['anio'] or 's.f.'} · {o['identificador_externo'] or o['tipo_obra']})"[:150]
        for o in obras[:8]
    ]
    principios = list(base.get("leyes_estado_del_arte") or [])
    for o in obras[:4]:
        extracto = (o.get("resumen") or "").split(".")[0].strip()
        if extracto and len(principios) < 8:
            principios.append(f"[{o['titulo'][:55]}] {extracto[:165]}.")

    playbook = {
        "departamento": nombre_departamento[:100],
        "leyes_estado_del_arte": principios[:7],
        "anti_patrones": list(base.get("anti_patrones") or [])[:5],
        "criterios_veto": list(base.get("criterios_veto") or [])[:5],
        "citas_estanteria": citas,
        "total_obras_estudiadas": len(obras),
    }

    serializado = json.dumps(playbook, ensure_ascii=False)
    while len(serializado.encode("utf-8")) > MAX_BYTES_PLAYBOOK_ROL and playbook["citas_estanteria"]:
        playbook["citas_estanteria"].pop()
        serializado = json.dumps(playbook, ensure_ascii=False)
    while len(serializado.encode("utf-8")) > MAX_BYTES_PLAYBOOK_ROL and len(playbook["leyes_estado_del_arte"]) > 3:
        playbook["leyes_estado_del_arte"].pop()
        serializado = json.dumps(playbook, ensure_ascii=False)

    return playbook
