"""Índice derivado, búsqueda híbrida y contexto acotado por proyecto."""
import array
import ast
import hashlib
import importlib.util
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

from . import estado as db
from .almacen import es_postgres

MAX_FRAGMENTO = 1600
MAX_CONTEXTO = 24000
MODELO = "intfloat/multilingual-e5-small"
DIMENSIONES = 384
TRABAJADOR = threading.Lock()


class ErrorEspacioVectorialIncompatible(RuntimeError):
    """Se lanza cuando se intenta mezclar vectores de un modelo de embeddings distinto al fijado en la memoria."""


def derivar_chunk_id_determinista(
    session_id: str,
    turn_uuid: str,
    block_idx: int,
    split_idx: int,
) -> str:
    """Identidad determinista estilo Funes libre de colisión de separadores (prohíbe ':' en session_id y turn_uuid)."""
    sid = str(session_id or "").strip()
    tid = str(turn_uuid or "").strip()
    if not sid or not tid:
        raise ValueError("session_id y turn_uuid no pueden estar vacíos.")
    if ":" in sid or ":" in tid:
        raise ValueError("Prohibido incluir ':' en session_id o turn_uuid (evita colisión 'a:b'+'c' == 'a'+'b:c').")
    semilla = f"{sid}:{tid}:{int(block_idx)}:{int(split_idx)}"
    return hashlib.sha256(semilla.encode("utf-8")).hexdigest()[:16]


def verificar_o_fijar_modelo_embeddings(
    modelo_candidato: str,
    *,
    clave_meta: str = "embedding_model_fijo",
) -> str:
    """Garantiza que una memoria vectorial solo contenga vectores de un único modelo de embeddings."""
    mod = str(modelo_candidato or "").strip()
    if not mod:
        raise ValueError("El identificador del modelo de embeddings no puede estar vacío.")
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            fila = conn.execute("SELECT valor FROM memoria.meta WHERE clave = %s", (clave_meta,)).fetchone()
            if fila and fila["valor"] and fila["valor"] != mod:
                raise ErrorEspacioVectorialIncompatible(
                    f"Espacio vectorial bloqueado: la memoria está fijada a {fila['valor']!r} y rechazó {mod!r}. "
                    "Reconstruye el índice desde las transcripciones fuente."
                )
            if not fila:
                conn.execute(
                    "INSERT INTO memoria.meta (clave, valor) VALUES (%s, %s) ON CONFLICT (clave) DO NOTHING",
                    (clave_meta, mod),
                )
        return mod

    with conexion() as conn:
        fila = conn.execute("SELECT valor FROM meta WHERE clave = ?", (clave_meta,)).fetchone()
        if fila and fila["valor"] and fila["valor"] != mod:
            raise ErrorEspacioVectorialIncompatible(
                f"Espacio vectorial bloqueado: la memoria está fijada a {fila['valor']!r} y rechazó {mod!r}. "
                "Reconstruye el índice desde las transcripciones fuente."
            )
        if not fila:
            conn.execute("INSERT OR REPLACE INTO meta (clave, valor) VALUES (?, ?)", (clave_meta, mod))
    return mod


def repartir_pool_equitativo_por_tipo(
    candidatos_ordenados: list[dict],
    limite_pool: int,
    *,
    campo_tipo: str = "tipo",
    tipos_base: tuple[str, ...] = (),
) -> list[dict]:
    """Reparto equitativo del pool por tipo de bloque (validado en `huggingface/recall-eval`):
    asigna cuota base `N // K` a cada tipo presente y redistribuye huecos sobrantes por mejor score global."""
    n_max = max(1, int(limite_pool))
    if len(candidatos_ordenados) <= n_max:
        return list(candidatos_ordenados)

    grupos: dict[str, list[dict]] = {}
    orden_tipos: list[str] = []
    for t_b in tipos_base:
        grupos[t_b] = []
        orden_tipos.append(t_b)
    for item in candidatos_ordenados:
        tp = str(item.get(campo_tipo) or item.get("ambito") or "general")
        if tp not in grupos:
            grupos[tp] = []
            orden_tipos.append(tp)
        grupos[tp].append(item)

    tipos_activos = [tp for tp in orden_tipos if grupos.get(tp)]
    if len(tipos_activos) <= 1:
        return list(candidatos_ordenados[:n_max])

    cuota_base = max(1, n_max // len(tipos_activos))
    cursores: dict[str, int] = {tp: 0 for tp in tipos_activos}
    seleccionados: list[dict] = []

    # Asignar en rondas intercaladas (round-robin por rango interno de cada tipo) hasta cubrir cuota_base
    for r_onda in range(cuota_base):
        for tp in tipos_activos:
            if r_onda < len(grupos[tp]) and len(seleccionados) < n_max:
                seleccionados.append(grupos[tp][r_onda])
                cursores[tp] = r_onda + 1

    # Redistribuir huecos restantes al siguiente mejor candidato entre todos los tipos
    while len(seleccionados) < n_max:
        mejor_tp = ""
        mejor_score = -1e18
        for tp in tipos_activos:
            idx_c = cursores[tp]
            if idx_c < len(grupos[tp]):
                sc = float(grupos[tp][idx_c].get("_score_fusion", 0.0))
                if sc > mejor_score:
                    mejor_score = sc
                    mejor_tp = tp
        if not mejor_tp:
            break
        seleccionados.append(grupos[mejor_tp][cursores[mejor_tp]])
        cursores[mejor_tp] += 1

    return seleccionados[:n_max]


def ruta_db():
    return db.DB.with_name("memoria.sqlite")


@contextmanager
def conexion():
    ruta_db().parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(ruta_db(), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA cache_size=-2000")
    conn.execute("PRAGMA mmap_size=0")
    try:
        if not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='chunks'"
        ).fetchone():
            with conn:
                _asegurar_esquema_conn(conn)
        with conn:
            yield conn
    finally:
        conn.close()


def cargar_vec(conn):
    try:
        import sqlite_vec
        conn.enable_load_extension(True)
        sqlite_vec.load(conn)
        conn.enable_load_extension(False)
        return True
    except (ImportError, OSError, sqlite3.Error):
        return False


def _asegurar_esquema_conn(conn):
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("""CREATE TABLE IF NOT EXISTS chunks (
        id INTEGER PRIMARY KEY, proyecto TEXT NOT NULL, tarea TEXT NOT NULL, turno INTEGER NOT NULL,
        ambito TEXT NOT NULL, ruta TEXT NOT NULL, simbolo TEXT NOT NULL, tipo TEXT NOT NULL,
        linea_inicio INTEGER NOT NULL, linea_fin INTEGER NOT NULL, sha256 TEXT NOT NULL,
        snapshot TEXT NOT NULL, vigente INTEGER NOT NULL DEFAULT 1, modelo TEXT NOT NULL DEFAULT '',
        texto TEXT NOT NULL)""")
    conn.execute("""CREATE UNIQUE INDEX IF NOT EXISTS fragmento_estable
                    ON chunks(proyecto,ambito,ruta,linea_inicio,sha256)""")
    conn.execute("CREATE INDEX IF NOT EXISTS fragmentos_vigentes ON chunks(proyecto,ambito,vigente)")
    conn.execute("""CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                    ruta, simbolo, texto, tokenize='unicode61 remove_diacritics 2')""")
    conn.execute("""CREATE TABLE IF NOT EXISTS consultas (
        sha256 TEXT PRIMARY KEY, modelo TEXT NOT NULL, vector BLOB NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS meta (clave TEXT PRIMARY KEY, valor TEXT NOT NULL)""")
    if cargar_vec(conn):
        conn.execute(f"""CREATE VIRTUAL TABLE IF NOT EXISTS vec_chunks USING vec0(
                        embedding float[{DIMENSIONES}] distance_metric=cosine,
                        proyecto TEXT partition key)""")


def iniciar():
    if es_postgres():
        return
    with conexion() as conn:
        _asegurar_esquema_conn(conn)


def dividir(texto, inicio=1):
    lineas = texto.splitlines()
    if not lineas:
        return []
    partes, actual, primera = [], [], inicio
    for n, linea in enumerate(lineas, inicio):
        if actual and sum(len(x) + 1 for x in actual) + len(linea) > MAX_FRAGMENTO:
            partes.append((primera, n - 1, "\n".join(actual)))
            actual = actual[-2:] if len(actual) > 2 else []
            primera = n - len(actual)
        actual.append(linea)
    if actual:
        partes.append((primera, inicio + len(lineas) - 1, "\n".join(actual)))
    return partes


def fragmentos(ruta, texto, tipo="archivo"):
    if tipo != "archivo":
        return [(1, max(1, texto.count("\n") + 1), tipo, texto)] if texto.strip() else []
    if ruta.endswith(".py"):
        try:
            arbol = ast.parse(texto)
            lineas = texto.splitlines()
            salida = []
            for nodo in ast.walk(arbol):
                if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and hasattr(nodo, "end_lineno"):
                    fuente = "\n".join(lineas[nodo.lineno - 1:nodo.end_lineno])
                    for a, b, parte in dividir(fuente, nodo.lineno):
                        salida.append((a, b, type(nodo).__name__ + ":" + nodo.name, parte))
            if salida:
                cabecera = []
                for nodo in arbol.body:
                    if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        cabecera = lineas[:nodo.lineno - 1]
                        break
                if any(x.strip() for x in cabecera):
                    salida.append((1, len(cabecera), "modulo", "\n".join(cabecera)))
                return salida
        except (SyntaxError, ValueError):
            pass
    if ruta.lower().endswith((".md", ".markdown")):
        secciones, actual, titulo, primera = [], [], "seccion", 1
        for n, linea in enumerate(texto.splitlines(), 1):
            if linea.startswith("#") and actual:
                secciones.append((primera, n - 1, titulo, "\n".join(actual)))
                primera, titulo, actual = n, linea.lstrip("# ") or "seccion", []
            actual.append(linea)
        if actual:
            secciones.append((primera, texto.count("\n") + 1, titulo, "\n".join(actual)))
        return [(a, b, simbolo, parte) for a, b, simbolo, texto in secciones
                for a, b, parte in dividir(texto, a)]
    return [(a, b, "texto", parte) for a, b, parte in dividir(texto)]


def indexar(proyecto, tarea, turno, entradas, ambito="archivo", snapshot=""):
    from . import seguridad_llm

    entradas_higienizadas = []
    redactar_correos = ambito not in ("archivo",)
    for ent in entradas or ():
        cont_raw = ent.get("contenido", "")
        if isinstance(cont_raw, str):
            hig = seguridad_llm.higienizar_bloque_pre_chunking_fail_closed(
                cont_raw,
                origen=str(ent.get("ruta") or ambito),
                redactar_emails=redactar_correos,
            )
            ent = {**ent, "contenido": hig["texto_seguro"]}
        entradas_higienizadas.append(ent)
    entradas = entradas_higienizadas
    if es_postgres():
        from .almacen import repositorio_pg

        return repositorio_pg.indexar_fragmentos_pg(proyecto, tarea, turno, entradas, fragmentos, ambito=ambito, snapshot=snapshot)
    nuevos = []
    with conexion() as conn:
        if ambito in ("archivo", "criterio"):
            conn.execute("UPDATE chunks SET vigente=0 WHERE proyecto=? AND ambito=?", (proyecto, ambito))
        for entrada in entradas:
            ruta, contenido = entrada["ruta"], entrada["contenido"]
            for inicio, fin, simbolo, texto in fragmentos(ruta, contenido, ambito):
                digest = hashlib.sha256(texto.encode("utf-8")).hexdigest()
                existente = conn.execute("""SELECT id,modelo FROM chunks WHERE proyecto=? AND ambito=?
                                            AND ruta=? AND linea_inicio=? AND sha256=?""",
                                         (proyecto, ambito, ruta, inicio, digest)).fetchone()
                if existente:
                    cid = existente["id"]
                    conn.execute("""UPDATE chunks SET tarea=?,turno=?,simbolo=?,tipo=?,linea_fin=?,snapshot=?,
                                    vigente=1,texto=? WHERE id=?""",
                                 (tarea, turno, simbolo, entrada.get("tipo", ambito), fin, snapshot, texto, cid))
                else:
                    cursor = conn.execute("""INSERT INTO chunks(proyecto,tarea,turno,ambito,ruta,simbolo,tipo,
                        linea_inicio,linea_fin,sha256,snapshot,vigente,texto) VALUES(?,?,?,?,?,?,?,?,?,?,?,1,?)""",
                        (proyecto, tarea, turno, ambito, ruta, simbolo, entrada.get("tipo", ambito),
                         inicio, fin, digest, snapshot, texto))
                    cid = cursor.lastrowid
                    nuevos.append(cid)
                conn.execute("DELETE FROM chunks_fts WHERE rowid=?", (cid,))
                conn.execute("INSERT INTO chunks_fts(rowid,ruta,simbolo,texto) VALUES(?,?,?,?)",
                             (cid, ruta, simbolo, texto))
    return nuevos


def memoria_libre_mib():
    if os.name == "nt":
        import ctypes
        class Estado(ctypes.Structure):
            _fields_ = [("longitud", ctypes.c_ulong), ("carga", ctypes.c_ulong),
                        ("total", ctypes.c_ulonglong), ("disponible", ctypes.c_ulonglong),
                        ("resto", ctypes.c_ulonglong * 5)]
        estado = Estado()
        estado.longitud = ctypes.sizeof(Estado)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(estado)):
            return estado.disponible // (1024 * 1024)
    try:
        return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") // (1024 * 1024)
    except (AttributeError, OSError, ValueError):
        return 0


def cache_modelo():
    configurada = os.getenv("OR27_FASTEMBED_CACHE", "")
    return Path(configurada) if configurada else ruta_db().parent / "modelos" / "fastembed"


def embeddings_permitidos():
    valor = os.getenv("OR27_EMBEDDINGS", "auto").lower()
    if valor in ("0", "false", "no", "off"):
        return False, "desactivados"
    minimo = int(os.getenv("OR27_MEMORIA_MIN_LIBRE_MIB", "2048"))
    if memoria_libre_mib() < minimo:
        return False, "memoria_diferida"
    if not importlib.util.find_spec("fastembed") or not importlib.util.find_spec("sqlite_vec"):
        return False, "dependencias_ausentes"
    if not cache_modelo().is_dir():
        return False, "modelo_ausente"
    return True, "disponible"


def llamar_trabajador(datos, timeout=300):
    with TRABAJADOR:
        permitido, motivo = embeddings_permitidos()
        if not permitido:
            return {"ok": False, "motivo": motivo}
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        try:
            res = subprocess.run([sys.executable, "-B", "-X", "utf8", "-m", "app.memoria_worker",
                                  "--db", str(ruta_db())], input=json.dumps(datos, ensure_ascii=False).encode("utf-8"),
                                 capture_output=True, timeout=timeout, env=env,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            salida = res.stdout.decode("utf-8", "replace").strip().splitlines()
            if res.returncode or not salida:
                return {"ok": False, "motivo": "trabajador", "detalle": res.stderr.decode("utf-8", "replace")[-1500:]}
            return json.loads(salida[-1])
        except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
            return {"ok": False, "motivo": "trabajador", "detalle": str(exc)}


def sincronizar(t, archivos, embeddings=True):
    flow = t["flujo"]
    proyecto, turno = flow.get("proyecto", t["id"]), db.turno_actual(t)
    snapshot = hashlib.sha256(db.serializar(flow.get("snapshot_actual", {})).encode()).hexdigest()
    nuevos = indexar(proyecto, t["id"], turno, archivos, "archivo", snapshot)
    actual = flow.get("actual", t["request"])
    nuevos += indexar(proyecto, t["id"], turno, [{"ruta": f"chat/turno-{turno}.md", "contenido": actual,
                                                "tipo": "mensaje"}], "mensaje", snapshot)
    criterios = flow.get("criterios", [])
    nuevos += indexar(proyecto, t["id"], turno, [{"ruta": f"criterios/{i}.md", "contenido": c,
                                                "tipo": "criterio"} for i, c in enumerate(criterios)], "criterio", snapshot)
    db.actualizar_decisiones(proyecto, turno, criterios, t["id"])
    resultado = {"fragmentos_nuevos": len(nuevos), "embeddings": "desactivados"}
    forzado = os.getenv("OR27_EMBEDDINGS", "auto").lower() in ("1", "true", "on", "si")
    conviene = forzado or turno > 3 or sum(len(a["contenido"]) for a in archivos) > MAX_CONTEXTO
    if embeddings and (nuevos or es_postgres()) and conviene:
        if es_postgres():
            from .almacen import repositorio_pg

            ok, motivo = repositorio_pg.indexar_embeddings_pg(proyecto, nuevos)
            resultado["embeddings"] = "correcto" if ok else motivo
        elif nuevos:
            respuesta = llamar_trabajador({"accion": "indexar", "ids": nuevos})
            resultado["embeddings"] = "correcto" if respuesta.get("ok") else respuesta.get("motivo", "error")
    flow["memoria"] = resultado
    return resultado


def vector_consulta(consulta):
    digest = hashlib.sha256((MODELO + consulta).encode()).hexdigest()
    with conexion() as conn:
        row = conn.execute("SELECT vector FROM consultas WHERE sha256=?", (digest,)).fetchone()
    if row:
        return row["vector"]
    respuesta = llamar_trabajador({"accion": "consulta", "texto": consulta}, timeout=120)
    if not respuesta.get("ok"):
        return None
    valores = respuesta["vector"]
    if len(valores) != DIMENSIONES:
        return None
    datos = array.array("f", valores).tobytes()
    with conexion() as conn:
        conn.execute("INSERT OR REPLACE INTO consultas VALUES(?,?,?)", (digest, MODELO, datos))
    return datos


def reordenar_fragmentos_con_cohere(
    consulta: str,
    fragmentos: list[dict],
    *,
    limite: int = 8,
    modelo: str = "rerank-v5.0-pro",
    contiene_sensibles: bool = False,
    strict_region: str = "",
    task_id: str = "",
    turno: int = 1,
    http_transport=None,
    ruta_secreto=None,
) -> list[dict]:
    """Etapa L3 Cross-Encoder Rerank (`rerank-v5.0-pro` / `rerank-v3.5`) sobre candidatos FTS + pgvector.

    Degrada silenciosamente al orden RRF original si Cohere no está configurado, si hay PII /
    strict_region_residency o si se alcanza la guarda mensual (900 / 1,000 llamadas).
    """
    if not fragmentos or len(fragmentos) <= 1 or contiene_sensibles or (strict_region or "").strip():
        return list(fragmentos[:limite])
    from . import cohere_integracion

    if http_transport is None and not cohere_integracion.cohere_disponible(ruta_secreto=ruta_secreto):
        return list(fragmentos[:limite])
    textos = [f"{f.get('ruta', '')}\n{f.get('texto') or f.get('contenido') or ''}"[:4000] for f in fragmentos]
    try:
        res = cohere_integracion.reordenar_documentos_cohere(
            consulta,
            textos,
            modelo=modelo,
            top_n=min(len(fragmentos), max(1, int(limite))),
            task_id=task_id,
            turno=turno,
            contiene_sensibles=contiene_sensibles,
            strict_region=strict_region,
            ruta_secreto=ruta_secreto,
            http_transport=http_transport,
        )
    except (
        cohere_integracion.ErrorCohereOR27,
        cohere_integracion.ErrorSeguridadCohere,
        cohere_integracion.ErrorCuotaCoherePreventiva,
        ValueError,
    ):
        return list(fragmentos[:limite])

    reordenados: list[dict] = []
    vistos: set[int] = set()
    for item in res.get("resultados") or []:
        idx = int(item.get("index_original", -1))
        if 0 <= idx < len(fragmentos) and idx not in vistos:
            vistos.add(idx)
            orig = dict(fragmentos[idx])
            origen_prev = str(orig.get("origen") or "hibrido")
            if "cohere_rerank" not in origen_prev:
                orig["origen"] = f"{origen_prev}+cohere_rerank"
            orig["rerank_score"] = item.get("relevance_score", 0.0)
            reordenados.append(orig)
    return (reordenados or list(fragmentos))[:limite]


def recuperar(
    proyecto,
    consulta,
    limite=8,
    *,
    rerank_cohere: bool = False,
    cuota_equitativa_por_tipo: bool = False,
    contiene_sensibles: bool = False,
    strict_region: str = "",
    task_id: str = "",
    turno: int = 1,
    http_transport_cohere=None,
    ruta_secreto_cohere=None,
):
    limite_candidatos = max(limite, min(30, limite * 3)) if (rerank_cohere or cuota_equitativa_por_tipo) else limite
    if es_postgres():
        from .almacen import repositorio_pg

        frag_pg, dt_pg = repositorio_pg.recuperar_pg(proyecto, consulta, limite=limite_candidatos)
        if rerank_cohere:
            frag_pg = reordenar_fragmentos_con_cohere(
                consulta,
                frag_pg,
                limite=limite,
                contiene_sensibles=contiene_sensibles,
                strict_region=strict_region,
                task_id=task_id,
                turno=turno,
                http_transport=http_transport_cohere,
                ruta_secreto=ruta_secreto_cohere,
            )
        return frag_pg[:limite], dt_pg
    inicio = time.monotonic()
    candidatos = {}
    palabras = re.findall(r"[\w./-]{2,}", consulta, re.UNICODE)[:10]
    if palabras:
        consulta_fts = " OR ".join('"' + p.replace('"', '""') + '"' for p in palabras)
        with conexion() as conn:
            filas = conn.execute("""SELECT c.* FROM chunks_fts f JOIN chunks c ON c.id=f.rowid
                WHERE chunks_fts MATCH ? AND c.proyecto=? AND c.vigente=1
                ORDER BY bm25(chunks_fts) LIMIT 20""", (consulta_fts, proyecto)).fetchall()
        for rango, fila in enumerate(filas, 1):
            candidatos[fila["id"]] = [dict(fila), 1 / (60 + rango), "fts5"]
    with conexion() as conn:
        hay_vectores = conn.execute("SELECT 1 FROM chunks WHERE proyecto=? AND vigente=1 AND modelo!='' LIMIT 1",
                                    (proyecto,)).fetchone()
    vector = vector_consulta(consulta) if hay_vectores and embeddings_permitidos()[0] else None
    if vector:
        with conexion() as conn:
            if cargar_vec(conn):
                filas = conn.execute("""SELECT c.*,v.distance FROM vec_chunks v JOIN chunks c ON c.id=v.rowid
                    WHERE v.embedding MATCH ? AND k=20 AND v.proyecto=? AND c.vigente=1
                    ORDER BY v.distance""", (vector, proyecto)).fetchall()
                for rango, fila in enumerate(filas, 1):
                    if fila["id"] in candidatos:
                        candidatos[fila["id"]][1] += 1 / (60 + rango)
                        candidatos[fila["id"]][2] = "hibrido"
                    else:
                        candidatos[fila["id"]] = [dict(fila), 1 / (60 + rango), "vector"]
    ordenados = sorted(candidatos.values(), key=lambda x: (-x[1], -x[0]["turno"], x[0]["ruta"]))
    if cuota_equitativa_por_tipo and len(ordenados) > 1:
        enriquecidos = [dict(fila, origen=origen, _score_fusion=sc) for fila, sc, origen in ordenados]
        equitativos = repartir_pool_equitativo_por_tipo(
            enriquecidos,
            limite_candidatos,
            campo_tipo="ambito",
            tipos_base=("mensaje", "criterio", "archivo", "dictamen"),
        )
        salida = [{k: v for k, v in it.items() if k != "_score_fusion"} for it in equitativos]
    else:
        salida, por_ruta = [], {}
        max_por_ruta = 4 if rerank_cohere else 2
        for fila, _, origen in ordenados:
            if por_ruta.get(fila["ruta"], 0) >= max_por_ruta:
                continue
            por_ruta[fila["ruta"]] = por_ruta.get(fila["ruta"], 0) + 1
            salida.append(dict(fila, origen=origen))
            if len(salida) >= limite_candidatos:
                break
    if rerank_cohere:
        salida = reordenar_fragmentos_con_cohere(
            consulta,
            salida,
            limite=limite,
            contiene_sensibles=contiene_sensibles,
            strict_region=strict_region,
            task_id=task_id,
            turno=turno,
            http_transport=http_transport_cohere,
            ruta_secreto=ruta_secreto_cohere,
        )
    return salida[:limite], round(time.monotonic() - inicio, 4)


def contexto(t, archivos, consulta, generados=()):
    flow = t["flujo"]
    rutas_fuente = set(flow.get("archivos_proyecto", {}))
    rutas_entrega = {a["ruta"] for a in generados}
    fuentes = [a for a in archivos if a["ruta"] in rutas_fuente]
    completas = sum(len(a["contenido"]) for a in fuentes) <= MAX_CONTEXTO
    salida = [dict(a, origen="fuente_completa") for a in fuentes] if completas else []
    incluidas = {a["ruta"] for a in salida}
    usados = sum(len(a["contenido"]) for a in salida)
    disponibles = [a for a in archivos if a["ruta"] not in rutas_entrega]
    if not rutas_fuente and db.turno_actual(t) <= 3:
        for a in disponibles if sum(len(x["contenido"]) for x in disponibles) <= MAX_CONTEXTO else []:
            salida.append(dict(a, origen="completo"))
            incluidas.add(a["ruta"])
            usados += len(a["contenido"])
    if db.turno_actual(t) <= 3 and all(a["ruta"] in incluidas for a in disponibles):
        return salida
    usar_rerank = bool(flow.get("rerank_cohere")) or os.getenv("OR27_COHERE_RERANK_AUTO", "0").lower() in ("1", "true", "si", "on")
    g0_flow = flow.get("g0") if isinstance(flow.get("g0"), dict) else {}
    fragmentos, segundos = recuperar(
        flow.get("proyecto", t["id"]),
        consulta,
        rerank_cohere=usar_rerank,
        contiene_sensibles=bool(g0_flow.get("contiene_sensibles")),
        strict_region=str(flow.get("strict_region_residency") or ""),
        task_id=t["id"],
        turno=db.turno_actual(t),
    )
    por_ruta = {}
    for f in fragmentos:
        if f["ruta"] in incluidas or f["ruta"] in rutas_entrega or por_ruta.get(f["ruta"], 0) >= 2:
            continue
        if f["ambito"] == "mensaje" and (f["turno"] <= 1 or f["turno"] >= db.turno_actual(t) - 1):
            continue
        if usados >= MAX_CONTEXTO:
            break
        if usados + len(f["texto"]) > MAX_CONTEXTO:
            continue
        contenido = f["texto"]
        salida.append({"ruta": f["ruta"], "contenido": contenido, "origen": f["origen"],
                       "cita": f"{f['ruta']}:{f['linea_inicio']}-{f['linea_fin']}", "sha256": f["sha256"],
                       "turno": f["turno"]})
        incluidas.add(f["ruta"])
        por_ruta[f["ruta"]] = por_ruta.get(f["ruta"], 0) + 1
        usados += len(contenido)
    db.registrar(t["id"], f"Turno {db.turno_actual(t)} · Memoria", "memoria",
                 SimpleNamespace(clave="memoria:hibrida", version="2"),
                 db.serializar({"fuentes_completas": sorted(rutas_fuente & incluidas) if completas else [],
                                "entregas_separadas": sorted(rutas_entrega),
                                "seleccion": [{k: f[k] for k in ("ruta", "linea_inicio", "linea_fin", "sha256", "origen")}
                                              for f in fragmentos if f["ruta"] in incluidas]}),
                 segundos, "memoria", None, None)
    return salida


def fuentes_faltantes(t, archivos, recuperados):
    originales = [a for a in archivos if a["ruta"] in t["flujo"].get("archivos_proyecto", {})]
    if not originales or sum(len(a["contenido"]) for a in originales) > MAX_CONTEXTO:
        return []
    disponibles = {(a["ruta"], a["contenido"]) for a in recuperados}
    return [a["ruta"] for a in originales if (a["ruta"], a["contenido"]) not in disponibles]


def reconstruir(t, archivos):
    if es_postgres():
        from .almacen import repositorio_pg

        repositorio_pg.reconstruir_pg(t["flujo"]["proyecto"])
        return sincronizar(t, archivos)
    with conexion() as conn:
        if cargar_vec(conn):
            conn.execute("DELETE FROM vec_chunks WHERE proyecto=?", (t["flujo"]["proyecto"],))
        conn.execute("DELETE FROM chunks WHERE proyecto=?", (t["flujo"]["proyecto"],))
        conn.execute("""DELETE FROM chunks_fts WHERE rowid NOT IN (SELECT id FROM chunks)""")
        conn.execute("DELETE FROM consultas")
        conn.execute("DELETE FROM meta WHERE clave='embedding_model_fijo'")
    return sincronizar(t, archivos)
