"""Memoria Episódica Agéntica Estilo Funes sobre el Almacén Soberano de OR27 (`OR27 v6.9` · `ADR-046`).

Implementa las 6 mejoras destiladas de `huggingface/funes` (`Apache-2.0`) sin binarios externos ni subida a HF Hub:
1. **Bitácora Episódica *Append-Only* Cross-Task y Cross-Empresa (`ambito="episodico_sesion"`, 0 LLM en ingesta):**
   - Nunca sobrescribe ni marca `vigente=0`; preserva decisiones, razones y callejones sin salida (`is_dead_end=True`)
     con procedencia exacta (`session_id`, `turn_uuid`, contador denso `seq`, `ts` RFC 3339 UTC `Z`, `role`, `harness`, `model`, `repo`).
2. **Cuota Equitativa del Pool por `block_type` (`text | thinking | tool_use | tool_result`):**
   - Distribuye el pool profundo (`candidates=30`) en partes iguales entre los 4 tipos de bloque antes del corte o
     `Cohere Rerank 5.0 Pro`, impidiendo que salidas largas de herramientas eclipsen las decisiones en prosa.
3. **Recuperación *Pulled* en 2 Pasos (`recall --oneline` ~150 tokens + *Exchange Context* `↳` + `get / sessions / sketch / scan`) y MCP `or27-episodic-memory` en `P1`.**
4. **Higiene DLP Pre-Chunking + *Double-Scan Hold-Back* + Elisión `data:base64` (`seguridad_llm.higienizar_bloque_pre_chunking_fail_closed`).**
5. **Identidad Determinista sin Colisión (`:` prohibido en IDs) y Guardia de Espacio Vectorial Único.**
6. **Exportador Estándar `ATIF-v1.7` (*Harbor / Terminal-Bench*) enriquecido con métricas de `cost_ledger` y veredicto `G2` + Puente `.funes.jsonl` higienizado.**
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
import re
import sys
import time
from typing import Any

from . import estado as db, memoria, seguridad_llm
from .almacen import es_postgres

PROYECTO_EPISODICO = "episodico:global"
AMBITO_EPISODICO = "episodico_sesion"
TIPOS_BLOQUE_FUNES = ("text", "thinking", "tool_use", "tool_result")
ROLES_AGENTE_ATIF = frozenset({"user", "assistant", "tool", "system"})
CAMPOS_TURNO_FUNES_JSONL = frozenset({
    "format",
    "session_id",
    "turn_uuid",
    "seq",
    "ts",
    "role",
    "harness",
    "cwd",
    "parent_uuid",
    "model",
    "blocks",
})
CAMPOS_BLOQUE_FUNES_JSONL = frozenset({
    "block_type",
    "text",
    "tool_name",
    "tool_use_id",
    "is_error",
})
_RE_HARNESS = re.compile(r"^[a-z0-9_-]+$")
_RE_RFC3339_UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$")


class ErrorContratoFunesJSONL(ValueError):
    """Violación atómica del contrato `.funes.jsonl` v1."""


def ts_utc_iso(epoch_s: float | None = None) -> str:
    dt = datetime.fromtimestamp(time.time() if epoch_s is None else float(epoch_s), tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def sanitizar_id_sin_dos_puntos(valor: str) -> str:
    limpio = re.sub(r"[:\s]+", "-", str(valor or "").strip())
    return limpio or "anon"


def _renderizar_bloque_para_indice(bloque: dict[str, Any]) -> str:
    btype = str(bloque["block_type"])
    txt = str(bloque.get("text") or "")
    tname = bloque.get("tool_name")
    if btype == "tool_use":
        return f"[tool_use {tname if tname else 'None'}] {txt}".strip()
    if btype == "tool_result":
        return (f"[tool_result {tname}] {txt}" if tname else f"[tool_result] {txt}").strip()
    return txt


def _guardar_meta_kv(clave: str, valor: str) -> None:
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            conn.execute(
                """INSERT INTO memoria.meta (clave, valor) VALUES (%s, %s)
                   ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor""",
                (clave, valor),
            )
        return
    with memoria.conexion() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS meta (clave TEXT PRIMARY KEY, valor TEXT)")
        conn.execute("INSERT OR REPLACE INTO meta (clave, valor) VALUES (?, ?)", (clave, valor))


def _leer_meta_kv(clave: str) -> str | None:
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            fila = conn.execute("SELECT valor FROM memoria.meta WHERE clave = %s", (clave,)).fetchone()
            return str(fila["valor"]) if fila else None
    with memoria.conexion() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS meta (clave TEXT PRIMARY KEY, valor TEXT)")
        fila = conn.execute("SELECT valor FROM meta WHERE clave = ?", (clave,)).fetchone()
        return str(fila["valor"]) if fila else None


def _listar_meta_prefijo(prefijo: str) -> list[tuple[str, str]]:
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            filas = conn.execute(
                "SELECT clave, valor FROM memoria.meta WHERE clave LIKE %s ORDER BY clave ASC",
                (prefijo + "%",),
            ).fetchall()
            return [(str(f["clave"]), str(f["valor"])) for f in filas]
    with memoria.conexion() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS meta (clave TEXT PRIMARY KEY, valor TEXT)")
        filas = conn.execute(
            "SELECT clave, valor FROM meta WHERE clave LIKE ? ORDER BY clave ASC",
            (prefijo + "%",),
        ).fetchall()
        return [(str(f["clave"]), str(f["valor"])) for f in filas]


def siguiente_seq_sesion(session_id: str) -> int:
    sid = str(session_id or "").strip()
    if ":" in sid or not sid:
        raise ValueError("session_id inválido o contiene ':'.")
    raw = _leer_meta_kv(f"ep_next_seq|{sid}")
    return int(raw) if (raw and raw.isdigit()) else 0


# ---------------------------------------------------------------------------
# 1. Ingesta Episódica Determinista *Append-Only* (0 LLM, DLP Pre-Chunking + Hold-Back)
# ---------------------------------------------------------------------------

def registrar_turno_episodico(
    *,
    session_id: str,
    turn_uuid: str,
    role: str,
    harness: str,
    blocks: list[dict[str, Any]],
    seq: int | None = None,
    ts: str = "",
    model: str = "",
    repo: str = "or27/workspace",
    cwd: str = "",
    parent_uuid: str = "",
    is_dead_end: bool = False,
) -> dict[str, Any]:
    """Indexa un turno de forma estrictamente *append-only* y determinista sin invocar ningún LLM."""
    sid = str(session_id or "").strip()
    tid = str(turn_uuid or "").strip()
    if not sid or not tid or ":" in sid or ":" in tid:
        raise ValueError("session_id y turn_uuid son obligatorios y no pueden contener ':'.")
    har = str(harness or "or27").strip().lower()
    if not _RE_HARNESS.fullmatch(har):
        raise ValueError(f"harness inválido {har!r}: debe cumplir ^[a-z0-9_-]+$.")
    ts_val = (ts or ts_utc_iso()).strip()
    if not _RE_RFC3339_UTC.fullmatch(ts_val):
        raise ValueError(f"ts debe estar en RFC 3339 UTC con sufijo 'Z' (recibido: {ts_val!r}).")

    seq_actual = siguiente_seq_sesion(sid) if seq is None else int(seq)
    if seq_actual < 0:
        raise ValueError("seq no puede ser negativo.")

    chunks_insertados = 0
    chunks_deduplicados = 0
    bloques_retenidos = 0
    bloques_serializados: list[dict[str, Any]] = []

    for b_idx, blk in enumerate(blocks or ()):
        btype = str(blk.get("block_type") or "")
        if btype not in TIPOS_BLOQUE_FUNES:
            raise ValueError(f"block_type inválido: {btype!r}.")
        hig = seguridad_llm.higienizar_bloque_pre_chunking_fail_closed(
            str(blk.get("text") or ""),
            origen=f"episodico:{sid}:{tid}:b{b_idx}",
            redactar_emails=True,
        )
        if hig["retenido_fail_closed"]:
            bloques_retenidos += 1
            bloques_serializados.append(
                {
                    "block_type": btype,
                    "text": hig["texto_seguro"],
                    "tool_name": str(blk.get("tool_name") or ""),
                    "tool_use_id": str(blk.get("tool_use_id") or ""),
                    "is_error": bool(blk.get("is_error", False)),
                    "held_back": True,
                }
            )
            continue

        texto_bloque_limpio = str(hig["texto_seguro"])
        bloques_serializados.append(
            {
                "block_type": btype,
                "text": texto_bloque_limpio,
                "tool_name": str(blk.get("tool_name") or ""),
                "tool_use_id": str(blk.get("tool_use_id") or ""),
                "is_error": bool(blk.get("is_error", False)),
                "held_back": False,
            }
        )
        texto_limpio = _renderizar_bloque_para_indice(
            {
                "block_type": btype,
                "text": texto_bloque_limpio,
                "tool_name": blk.get("tool_name"),
            }
        ).strip()
        if not texto_limpio:
            continue

        partes = memoria.dividir(texto_limpio, inicio=1) or [(1, 1, texto_limpio)]
        for s_idx, (_, _, trozo) in enumerate(partes):
            chunk_id = memoria.derivar_chunk_id_determinista(sid, tid, b_idx, s_idx)
            ruta_meta = f"{har}/{role}/{btype}/{tid}#b{b_idx}:s{s_idx}"
            etiqueta_dead = "DEAD_END" if (is_dead_end or bool(blk.get("is_error", False))) else "OK"
            simbolo_meta = f"{chunk_id}|{ts_val}|{model or '-'}|{etiqueta_dead}"

            if es_postgres():
                from .almacen import postgres

                with postgres.conexion_pg() as conn:
                    ex = conn.execute(
                        """SELECT id FROM memoria.chunks
                           WHERE proyecto = %s AND ambito = %s AND sha256 = %s LIMIT 1""",
                        (PROYECTO_EPISODICO, AMBITO_EPISODICO, chunk_id),
                    ).fetchone()
                    if ex:
                        chunks_deduplicados += 1
                    else:
                        vec_ep = None
                        mod_ep = ""
                        if (os.getenv("OR27_EMBEDDINGS") or "1").strip() != "0":
                            try:
                                from . import embeddings_gcp

                                if embeddings_gcp.disponible_gcp()[0]:
                                    memoria.verificar_o_fijar_modelo_embeddings(
                                        embeddings_gcp.MODELO_GCP,
                                        clave_meta="episodic_embedding_model_fijo",
                                    )
                                    vecs = embeddings_gcp.generar_vectores([trozo], tarea="RETRIEVAL_DOCUMENT")
                                    if vecs:
                                        vec_ep = vecs[0]
                                        mod_ep = embeddings_gcp.MODELO_GCP
                            except Exception:
                                vec_ep = None
                                mod_ep = ""
                        if vec_ep is not None:
                            conn.execute(
                                """INSERT INTO memoria.chunks
                                   (proyecto, tarea, turno, ambito, ruta, simbolo, tipo,
                                    linea_inicio, linea_fin, sha256, snapshot, vigente, modelo, texto, embedding)
                                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE, %s, %s, %s::vector)""",
                                (
                                    PROYECTO_EPISODICO,
                                    sid,
                                    seq_actual,
                                    AMBITO_EPISODICO,
                                    ruta_meta,
                                    simbolo_meta,
                                    btype,
                                    b_idx,
                                    s_idx,
                                    chunk_id,
                                    repo,
                                    mod_ep,
                                    trozo,
                                    vec_ep,
                                ),
                            )
                        else:
                            conn.execute(
                                """INSERT INTO memoria.chunks
                                   (proyecto, tarea, turno, ambito, ruta, simbolo, tipo,
                                    linea_inicio, linea_fin, sha256, snapshot, vigente, modelo, texto)
                                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE, %s, %s)""",
                                (
                                    PROYECTO_EPISODICO,
                                    sid,
                                    seq_actual,
                                    AMBITO_EPISODICO,
                                    ruta_meta,
                                    simbolo_meta,
                                    btype,
                                    b_idx,
                                    s_idx,
                                    chunk_id,
                                    repo,
                                    "",
                                    trozo,
                                ),
                            )
                        chunks_insertados += 1
            else:
                with memoria.conexion() as conn:
                    ex = conn.execute(
                        "SELECT id FROM chunks WHERE proyecto=? AND ambito=? AND sha256=? LIMIT 1",
                        (PROYECTO_EPISODICO, AMBITO_EPISODICO, chunk_id),
                    ).fetchone()
                    if ex:
                        chunks_deduplicados += 1
                    else:
                        cur = conn.execute(
                            """INSERT INTO chunks
                               (proyecto, tarea, turno, ambito, ruta, simbolo, tipo,
                                linea_inicio, linea_fin, sha256, snapshot, vigente, modelo, texto)
                               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, '', ?)""",
                            (
                                PROYECTO_EPISODICO,
                                sid,
                                seq_actual,
                                AMBITO_EPISODICO,
                                ruta_meta,
                                simbolo_meta,
                                btype,
                                b_idx,
                                s_idx,
                                chunk_id,
                                repo,
                                trozo,
                            ),
                        )
                        cid = cur.lastrowid
                        conn.execute(
                            "INSERT INTO chunks_fts(rowid, ruta, simbolo, texto) VALUES (?, ?, ?, ?)",
                            (cid, ruta_meta, simbolo_meta, trozo),
                        )
                        chunks_insertados += 1

    # Persistir registro estructurado del turno (para re-ensamblaje exacto en `get`, `sketch`, `scan` y `ATIF-v1.7`)
    clave_turno = f"ep_turn|{sid}|{seq_actual:06d}"
    existente_turno = _leer_meta_kv(clave_turno)
    if existente_turno is None or chunks_insertados > 0:
        registro_turno = {
            "format": 1,
            "session_id": sid,
            "turn_uuid": tid,
            "seq": seq_actual,
            "ts": ts_val,
            "role": str(role),
            "harness": har,
            "model": str(model or ""),
            "repo": str(repo or "or27/workspace"),
            "cwd": str(cwd or ""),
            "parent_uuid": str(parent_uuid or ""),
            "is_dead_end": bool(is_dead_end),
            "blocks": bloques_serializados,
        }
        _guardar_meta_kv(clave_turno, json.dumps(registro_turno, ensure_ascii=False))
        prox = max(siguiente_seq_sesion(sid), seq_actual + 1)
        _guardar_meta_kv(f"ep_next_seq|{sid}", str(prox))

        # Actualizar índice ligero de cabecera de sesión
        clave_ses = f"ep_sess|{sid}"
        prev_ses = json.loads(_leer_meta_kv(clave_ses) or "{}")
        apertura = prev_ses.get("opening_text") or ""
        if not apertura and role == "user":
            for b in bloques_serializados:
                if b["block_type"] == "text" and not b.get("held_back") and b["text"].strip():
                    apertura = b["text"].strip()[:180]
                    break
        if not apertura:
            for b in bloques_serializados:
                if b["text"].strip():
                    apertura = b["text"].strip()[:180]
                    break
        modelos_ses = sorted(set((prev_ses.get("models") or []) + ([model] if model else [])))
        harnesses_ses = sorted(set((prev_ses.get("harnesses") or []) + [har]))
        _guardar_meta_kv(
            clave_ses,
            json.dumps(
                {
                    "session_id": sid,
                    "repo": str(repo or prev_ses.get("repo") or "or27/workspace"),
                    "started_ts": prev_ses.get("started_ts") or ts_val,
                    "updated_ts": ts_val,
                    "total_turns": prox,
                    "dead_ends": int(prev_ses.get("dead_ends") or 0) + (1 if is_dead_end else 0),
                    "harnesses": harnesses_ses,
                    "models": modelos_ses,
                    "opening_text": apertura,
                },
                ensure_ascii=False,
            ),
        )

    return {
        "session_id": sid,
        "turn_uuid": tid,
        "seq": seq_actual,
        "chunks_insertados": chunks_insertados,
        "chunks_deduplicados": chunks_deduplicados,
        "bloques_retenidos_fail_closed": bloques_retenidos,
    }


def _cargar_turnos_sesion(session_id: str) -> list[dict[str, Any]]:
    sid = sanitizar_id_sin_dos_puntos(session_id)
    pares = _listar_meta_prefijo(f"ep_turn|{sid}|")
    salida: list[dict[str, Any]] = []
    for _, val in pares:
        try:
            salida.append(json.loads(val))
        except ValueError:
            continue
    salida.sort(key=lambda x: int(x.get("seq", 0)))
    return salida


# ---------------------------------------------------------------------------
# 2. Recuperación *Pulled* (`recall` con `Equal-Share Pool`, `--oneline` y `↳` Exchange Context + `get/sessions/sketch/scan`)
# ---------------------------------------------------------------------------

def _parsear_metadatos_fila(fila: dict[str, Any]) -> dict[str, Any]:
    ruta = str(fila.get("ruta") or "")
    partes_r = ruta.split("/")
    harness = partes_r[0] if len(partes_r) > 0 else "or27"
    role = partes_r[1] if len(partes_r) > 1 else "assistant"
    btype = str(fila.get("tipo") or (partes_r[2] if len(partes_r) > 2 else "text"))
    rest = partes_r[3] if len(partes_r) > 3 else ""
    turn_uuid = rest.split("#")[0] if "#" in rest else rest

    simb = str(fila.get("simbolo") or "")
    p_s = simb.split("|")
    chunk_id = p_s[0] if len(p_s) > 0 else str(fila.get("sha256") or "")
    ts_val = p_s[1] if len(p_s) > 1 else ""
    modelo = p_s[2] if (len(p_s) > 2 and p_s[2] != "-") else ""
    is_dead_end = (p_s[3] == "DEAD_END") if len(p_s) > 3 else False

    return {
        "chunk_id": chunk_id,
        "session_id": str(fila.get("tarea") or ""),
        "seq": int(fila.get("turno") or 0),
        "turn_uuid": turn_uuid,
        "ts": ts_val,
        "harness": harness,
        "role": role,
        "model": modelo,
        "block_type": btype,
        "repo": str(fila.get("snapshot") or ""),
        "is_dead_end": is_dead_end,
        "passage": str(fila.get("texto") or ""),
    }


def _construir_exchange_context(session_id: str, seq_hit: int) -> list[dict[str, Any]]:
    """Reconstruye el intercambio `↳` de `funes/docs/recall.md`:
    1) el prompt de `user` que abrió el intercambio,
    2) la última respuesta `text` del `assistant` antes del siguiente prompt, y
    3) el siguiente prompt de `user` (la reacción sobre si funcionó o falló)."""
    turnos = _cargar_turnos_sesion(session_id)
    if not turnos:
        return []
    pos_users = [i for i, t in enumerate(turnos) if t.get("role") == "user"]
    idx_hit = next((i for i, t in enumerate(turnos) if int(t.get("seq", -1)) == seq_hit), None)
    if idx_hit is None:
        return []

    u_apertura_idx = None
    u_siguiente_idx = None
    for ui in pos_users:
        if ui <= idx_hit:
            u_apertura_idx = ui
        elif ui > idx_hit and u_siguiente_idx is None:
            u_siguiente_idx = ui
            break

    fin_rango = u_siguiente_idx if u_siguiente_idx is not None else len(turnos)
    ini_rango = u_apertura_idx if u_apertura_idx is not None else 0
    asistente_final_idx = None
    for k in range(ini_rango, fin_rango):
        if turnos[k].get("role") == "assistant" and any(b.get("block_type") == "text" for b in (turnos[k].get("blocks") or ())):
            asistente_final_idx = k

    seleccion: list[dict[str, Any]] = []
    vistos: set[int] = set()
    for idx_sel, etiqueta in (
        (u_apertura_idx, "opening_user_prompt"),
        (asistente_final_idx, "assistant_resolution"),
        (u_siguiente_idx, "next_user_reaction"),
    ):
        if idx_sel is not None and idx_sel not in vistos:
            vistos.add(idx_sel)
            t_obj = turnos[idx_sel]
            txt_t = "\n".join(
                str(b.get("text") or "")
                for b in (t_obj.get("blocks") or ())
                if b.get("block_type") == "text" and str(b.get("text") or "").strip()
            )[:600]
            if txt_t:
                seleccion.append(
                    {
                        "kind": etiqueta,
                        "seq": int(t_obj["seq"]),
                        "role": str(t_obj["role"]),
                        "text": txt_t,
                    }
                )
    return seleccion


def recall(
    consulta: str,
    *,
    k: int = 8,
    candidates: int = 30,
    oneline: bool = False,
    block_type: str = "",
    role: str = "",
    harness: str = "",
    repo: str = "",
    since: str = "",
    until: str = "",
    solo_dead_ends: bool = False,
    rerank_cohere: bool = False,
    contiene_sensibles: bool = False,
) -> dict[str, Any]:
    """Búsqueda episódica cross-session con cuota equitativa por `block_type`, Rerank opcional y modo `--oneline` / `↳`."""
    t0 = time.monotonic()
    k_lim = max(1, min(50, int(k)))
    pool_lim = max(k_lim, min(120, int(candidates)))
    palabras = re.findall(r"[\w./-]{2,}", str(consulta or ""), re.UNICODE)[:12]
    if not palabras:
        return {"hits": [], "agent_format": "no results", "total_hits": 0, "latencia_s": 0.0}

    tipos_consulta = (block_type,) if block_type else TIPOS_BLOQUE_FUNES
    filas_crudas: list[tuple[dict[str, Any], float]] = []
    if es_postgres():
        from .almacen import postgres

        ts_or = " | ".join(re.findall(r"[A-Za-z0-9_ÁÉÍÓÚÜÑáéíóúüñ]{2,}", consulta)[:12])
        if ts_or:
            with postgres.conexion_pg() as conn:
                for tp_q in tipos_consulta:
                    filas = conn.execute(
                        """WITH q AS (
                               SELECT to_tsquery('simple', %s) || plainto_tsquery('spanish', %s) AS query
                           )
                           SELECT c.id, c.proyecto, c.tarea, c.turno, c.ambito, c.ruta, c.simbolo, c.tipo,
                                  c.linea_inicio, c.linea_fin, c.sha256, c.snapshot, c.texto
                           FROM memoria.chunks c, q
                           WHERE c.proyecto = %s AND c.ambito = %s AND c.tipo = %s AND c.vigente = TRUE AND c.tsv @@ q.query
                           ORDER BY ts_rank_cd(c.tsv, q.query) DESC
                           LIMIT %s""",
                        (ts_or, consulta, PROYECTO_EPISODICO, AMBITO_EPISODICO, tp_q, pool_lim),
                    ).fetchall()
                    for rank_i, f in enumerate(filas, start=1):
                        filas_crudas.append((dict(f), 1.0 / (60.0 + rank_i)))
    else:
        q_fts = " OR ".join('"' + p.replace('"', '""') + '"' for p in palabras)
        with memoria.conexion() as conn:
            for tp_q in tipos_consulta:
                filas = conn.execute(
                    """SELECT c.* FROM chunks_fts f JOIN chunks c ON c.id = f.rowid
                       WHERE chunks_fts MATCH ? AND c.proyecto = ? AND c.ambito = ? AND c.tipo = ? AND c.vigente = 1
                       ORDER BY bm25(chunks_fts) LIMIT ?""",
                    (q_fts, PROYECTO_EPISODICO, AMBITO_EPISODICO, tp_q, pool_lim),
                ).fetchall()
                for rank_i, f in enumerate(filas, start=1):
                    filas_crudas.append((dict(f), 1.0 / (60.0 + rank_i)))

    # Filtrar facetas exactas
    candidatos_meta: list[dict[str, Any]] = []
    har_norm = harness.strip().lower()
    if har_norm == "claude_code":
        har_norm = "claude"
    for fila, sc_rrf in filas_crudas:
        meta = _parsear_metadatos_fila(fila)
        if block_type and meta["block_type"] != block_type:
            continue
        if role and meta["role"] != role:
            continue
        if har_norm and meta["harness"] not in (har_norm, "claude_code" if har_norm == "claude" else har_norm):
            continue
        if repo and meta["repo"] != repo:
            continue
        if since and meta["ts"] and meta["ts"][:10] < since[:10]:
            continue
        if until and meta["ts"] and meta["ts"][:10] > until[:10]:
            continue
        if solo_dead_ends and not meta["is_dead_end"]:
            continue
        meta["_score_fusion"] = sc_rrf
        candidatos_meta.append(meta)

    if not candidatos_meta:
        return {"hits": [], "agent_format": "no results", "total_hits": 0, "latencia_s": round(time.monotonic() - t0, 4)}

    # Reparto equitativo por block_type cuando no se restringió a un único --type
    if not block_type:
        pool = memoria.repartir_pool_equitativo_por_tipo(
            candidatos_meta,
            pool_lim,
            campo_tipo="block_type",
            tipos_base=TIPOS_BLOQUE_FUNES,
        )
    else:
        pool = candidatos_meta[:pool_lim]

    # Si el pool supera k y se solicita/dispone de Cross-Encoder Rerank sin PII, re-rankear antes del corte
    if len(pool) > k_lim and rerank_cohere and not contiene_sensibles:
        adaptados = [{"ruta": p["session_id"], "texto": p["passage"], "_meta": p} for p in pool]
        reord = memoria.reordenar_fragmentos_con_cohere(
            consulta,
            adaptados,
            limite=k_lim,
            contiene_sensibles=contiene_sensibles,
        )
        cortados = []
        for it in reord:
            m = dict(it["_meta"])
            if "rerank_score" in it:
                m["score"] = round(float(it["rerank_score"]), 4)
            else:
                m["score"] = round(float(m.get("_score_fusion", 0.0)), 4)
            m.pop("_score_fusion", None)
            cortados.append(m)
    else:
        cortados = []
        for p in pool[:k_lim]:
            m = dict(p)
            m["score"] = round(float(m.pop("_score_fusion", 0.0)), 4)
            cortados.append(m)

    # Construir formato estable para agentes (--oneline vs pasaje + intercambio ↳)
    lineas_fmt: list[str] = []
    intercambios_emitidos: set[tuple[str, int]] = set()
    for hit in cortados:
        sid = hit["session_id"]
        sq = hit["seq"]
        f_from = max(0, sq - 2)
        f_to = sq + 2
        hit["drill_down_get"] = f"get {sid} --from {f_from} --to {f_to}"
        etiqueta_de = " [DEAD_END]" if hit["is_dead_end"] else ""
        cabecera = (
            f"[{hit['ts']}] {sid}/{sq} ({hit['harness']}/{hit['role']}/{hit['block_type']}{etiqueta_de}) "
            f"score={hit['score']:.4f} -> {hit['drill_down_get']}"
        )
        if oneline:
            plano_120 = " ".join(hit["passage"].split())[:120]
            lineas_fmt.append(f"{cabecera} · {plano_120}")
        else:
            exch = _construir_exchange_context(sid, sq)
            clave_ex = (sid, exch[0]["seq"] if exch else sq)
            hit["exchange_context"] = exch if clave_ex not in intercambios_emitidos else []
            intercambios_emitidos.add(clave_ex)
            lineas_fmt.append(cabecera)
            lineas_fmt.append(hit["passage"])
            for ex_t in hit["exchange_context"]:
                lineas_fmt.append(f"  ↳ [{ex_t['role']} text seq {ex_t['seq']}] {ex_t['text']}")
            lineas_fmt.append("---")

    return {
        "hits": cortados,
        "total_hits": len(cortados),
        "pool_evaluado": len(pool),
        "oneline": bool(oneline),
        "agent_format": "\n".join(lineas_fmt),
        "latencia_s": round(time.monotonic() - t0, 4),
    }


def get_turns(
    session_id: str,
    *,
    seq_from: int = 0,
    seq_to: int | None = None,
    max_chars: int = 40_000,
) -> dict[str, Any]:
    """Re-ensambla bloques completos en el rango denso `[seq_from, seq_to]` sin partir nunca un turno a la mitad."""
    sid = sanitizar_id_sin_dos_puntos(session_id)
    todos = _cargar_turnos_sesion(sid)
    if not todos:
        raise KeyError(f"no session {sid!r} in episodic memory")
    ini = max(0, int(seq_from))
    fin = (ini + 19) if seq_to is None else int(seq_to)
    en_rango = [t for t in todos if ini <= int(t.get("seq", 0)) <= fin]
    if not en_rango:
        return {
            "session_id": sid,
            "turns": [],
            "total_session_turns": len(todos),
            "truncated": False,
            "next_seq": None,
            "agent_format": f"no turns in that range of session {sid}",
        }

    entregados: list[dict[str, Any]] = []
    bloques_txt: list[str] = []
    acum_chars = 0
    next_seq: int | None = None

    for idx_t, t in enumerate(en_rango):
        cuerpo_t = (
            f"[{t['ts']}] turn seq={t['seq']} uuid={t['turn_uuid']} role={t['role']} harness={t['harness']}"
            + (f" model={t['model']}" if t.get("model") else "")
            + (" [DEAD_END]" if t.get("is_dead_end") else "")
            + "\n"
            + "\n".join(f"  ({b['block_type']}) {b['text']}" for b in (t.get("blocks") or ()))
        )
        if entregados and (acum_chars + len(cuerpo_t) > max_chars):
            next_seq = int(t["seq"])
            restantes = len(en_rango) - idx_t
            bloques_txt.append(f"{restantes} more turn(s) in range not shown — read them with --from {next_seq}")
            break
        entregados.append(t)
        bloques_txt.append(cuerpo_t)
        acum_chars += len(cuerpo_t)

    if entregados:
        bloques_txt.append(f"--- turns {entregados[0]['seq']}-{entregados[-1]['seq']} of {len(todos)}")

    return {
        "session_id": sid,
        "turns": entregados,
        "total_session_turns": len(todos),
        "truncated": next_seq is not None,
        "next_seq": next_seq,
        "agent_format": "\n\n".join(bloques_txt),
    }


def listar_sesiones(
    *,
    repo: str = "",
    harness: str = "",
    since: str = "",
    until: str = "",
    limit: int = 20,
    offset: int = 0,
) -> list[dict[str, Any]]:
    pares = _listar_meta_prefijo("ep_sess|")
    sesiones: list[dict[str, Any]] = []
    for _, val in pares:
        try:
            s = json.loads(val)
        except ValueError:
            continue
        if repo and s.get("repo") != repo:
            continue
        if harness and harness.lower() not in [h.lower() for h in (s.get("harnesses") or ())]:
            continue
        st = str(s.get("started_ts") or "")
        if since and st and st[:10] < since[:10]:
            continue
        if until and st and st[:10] > until[:10]:
            continue
        sesiones.append(s)
    sesiones.sort(key=lambda x: str(x.get("updated_ts") or ""), reverse=True)
    return sesiones[max(0, int(offset)) : max(0, int(offset)) + max(1, min(100, int(limit)))]


def sketch_sesion(session_id: str) -> dict[str, Any]:
    """Radiografía compacta de una sesión (`funes sketch`): resumen de intercambio, herramientas y callejones sin salida."""
    sid = sanitizar_id_sin_dos_puntos(session_id)
    turnos = _cargar_turnos_sesion(sid)
    if not turnos:
        raise KeyError(f"no session {sid!r} in episodic memory")
    roles_cnt: dict[str, int] = {}
    tools_usadas: list[str] = []
    dead_ends: list[dict[str, Any]] = []
    hitos_dialogo: list[dict[str, Any]] = []

    for t in turnos:
        r = str(t.get("role") or "unknown")
        roles_cnt[r] = roles_cnt.get(r, 0) + 1
        for b in t.get("blocks") or ():
            if b.get("tool_name") and b["tool_name"] not in tools_usadas:
                tools_usadas.append(str(b["tool_name"]))
        if t.get("is_dead_end"):
            txt_de = " ".join(str(b.get("text") or "") for b in (t.get("blocks") or ()))[:160]
            dead_ends.append({"seq": t["seq"], "summary": txt_de})
        if r in ("user", "assistant") and len(hitos_dialogo) < 8:
            txt_h = " ".join(
                str(b.get("text") or "") for b in (t.get("blocks") or ()) if b.get("block_type") == "text"
            ).strip()[:140]
            if txt_h:
                hitos_dialogo.append({"seq": t["seq"], "role": r, "preview": txt_h})

    return {
        "session_id": sid,
        "total_turns": len(turnos),
        "started_ts": turnos[0]["ts"],
        "ended_ts": turnos[-1]["ts"],
        "roles_distribution": roles_cnt,
        "tools_used": tools_usadas,
        "dead_ends": dead_ends,
        "dialogue_outline": hitos_dialogo,
    }


def scan_sesion(session_id: str, literal: str) -> dict[str, Any]:
    """Búsqueda literal exacta dentro de una sesión (`funes scan`)."""
    sid = sanitizar_id_sin_dos_puntos(session_id)
    aguja = str(literal or "")
    if not aguja:
        raise ValueError("El término literal a escanear no puede estar vacío.")
    turnos = _cargar_turnos_sesion(sid)
    if not turnos:
        raise KeyError(f"no session {sid!r} in episodic memory")

    coincidencias: list[dict[str, Any]] = []
    aguja_low = aguja.casefold()
    for t in turnos:
        for b_idx, b in enumerate(t.get("blocks") or ()):
            txt = str(b.get("text") or "")
            pos = txt.casefold().find(aguja_low)
            if pos != -1:
                ini = max(0, pos - 60)
                fin = min(len(txt), pos + len(aguja) + 80)
                coincidencias.append(
                    {
                        "seq": int(t["seq"]),
                        "role": str(t["role"]),
                        "block_idx": b_idx,
                        "block_type": str(b["block_type"]),
                        "snippet": txt[ini:fin],
                    }
                )
    return {"session_id": sid, "literal": aguja, "total_matches": len(coincidencias), "matches": coincidencias}


# ---------------------------------------------------------------------------
# 3. Puente `.funes.jsonl` v1 Estricto + Exportador Estándar `ATIF-v1.7` (Harbor)
# ---------------------------------------------------------------------------

def validar_e_importar_funes_jsonl(contenido_jsonl: str) -> dict[str, Any]:
    """Valida atómicamente un archivo `.funes.jsonl` v1 completo (todo o nada) y lo indexa higienizado por DLP L1."""
    lineas = [ln for ln in (contenido_jsonl or "").splitlines() if ln.strip()]
    if not lineas:
        raise ErrorContratoFunesJSONL("El archivo .funes.jsonl no contiene turnos.")

    turnos_validados: list[dict[str, Any]] = []
    for num_linea, ln in enumerate(lineas, start=1):
        try:
            obj = json.loads(ln)
        except ValueError as exc:
            raise ErrorContratoFunesJSONL(f"Línea {num_linea}: JSON inválido ({exc}).") from exc
        if not isinstance(obj, dict):
            raise ErrorContratoFunesJSONL(f"Línea {num_linea}: cada turno debe ser un objeto JSON.")
        desconocidos = set(obj.keys()) - CAMPOS_TURNO_FUNES_JSONL
        if desconocidos:
            raise ErrorContratoFunesJSONL(f"Línea {num_linea}: campos desconocidos rechazados {sorted(desconocidos)}.")
        fmt = obj.get("format", 1)
        if fmt != 1:
            raise ErrorContratoFunesJSONL(f"Línea {num_linea}: versión 'format' no soportada ({fmt!r}).")
        for req in ("session_id", "turn_uuid", "seq", "ts", "role", "harness", "blocks"):
            if req not in obj:
                raise ErrorContratoFunesJSONL(f"Línea {num_linea}: falta campo obligatorio {req!r}.")
        if not isinstance(obj["session_id"], str) or not obj["session_id"] or ":" in obj["session_id"]:
            raise ErrorContratoFunesJSONL(f"Línea {num_linea}: 'session_id' inválido o contiene ':'.")
        if not isinstance(obj["turn_uuid"], str) or not obj["turn_uuid"] or ":" in obj["turn_uuid"]:
            raise ErrorContratoFunesJSONL(f"Línea {num_linea}: 'turn_uuid' inválido o contiene ':'.")
        if not isinstance(obj["seq"], int) or isinstance(obj["seq"], bool) or obj["seq"] < 0:
            raise ErrorContratoFunesJSONL(f"Línea {num_linea}: 'seq' debe ser un entero >= 0.")
        if not isinstance(obj["ts"], str) or not _RE_RFC3339_UTC.fullmatch(obj["ts"]):
            raise ErrorContratoFunesJSONL(f"Línea {num_linea}: 'ts' debe ser RFC 3339 UTC con sufijo 'Z'.")
        if not isinstance(obj["harness"], str) or not _RE_HARNESS.fullmatch(obj["harness"]):
            raise ErrorContratoFunesJSONL(f"Línea {num_linea}: 'harness' fuera de ^[a-z0-9_-]+$.")
        if "model" in obj and (not isinstance(obj["model"], str) or not obj["model"].strip()):
            raise ErrorContratoFunesJSONL(f"Línea {num_linea}: 'model' no puede ser vacío cuando se declara.")
        if not isinstance(obj["blocks"], list):
            raise ErrorContratoFunesJSONL(f"Línea {num_linea}: 'blocks' debe ser una lista.")

        for b_i, blk in enumerate(obj["blocks"]):
            if not isinstance(blk, dict):
                raise ErrorContratoFunesJSONL(f"Línea {num_linea} bloque {b_i}: debe ser objeto.")
            desc_b = set(blk.keys()) - CAMPOS_BLOQUE_FUNES_JSONL
            if desc_b:
                raise ErrorContratoFunesJSONL(f"Línea {num_linea} bloque {b_i}: campos desconocidos {sorted(desc_b)}.")
            if blk.get("block_type") not in TIPOS_BLOQUE_FUNES:
                raise ErrorContratoFunesJSONL(f"Línea {num_linea} bloque {b_i}: 'block_type' inválido.")
            if not isinstance(blk.get("text"), str):
                raise ErrorContratoFunesJSONL(f"Línea {num_linea} bloque {b_i}: 'text' debe ser string.")
        turnos_validados.append(obj)

    # Una vez validado el 100 % del archivo, indexar determinísticamente
    total_chunks = 0
    total_dedup = 0
    total_holdback = 0
    for t in turnos_validados:
        es_err = any(bool(b.get("is_error")) for b in t["blocks"])
        rep = registrar_turno_episodico(
            session_id=t["session_id"],
            turn_uuid=t["turn_uuid"],
            seq=t["seq"],
            ts=t["ts"],
            role=t["role"],
            harness=t["harness"],
            model=str(t.get("model") or ""),
            cwd=str(t.get("cwd") or ""),
            parent_uuid=str(t.get("parent_uuid") or ""),
            blocks=t["blocks"],
            is_dead_end=es_err,
        )
        total_chunks += rep["chunks_insertados"]
        total_dedup += rep["chunks_deduplicados"]
        total_holdback += rep["bloques_retenidos_fail_closed"]

    return {
        "turnos_procesados": len(turnos_validados),
        "chunks_insertados": total_chunks,
        "chunks_deduplicados": total_dedup,
        "bloques_retenidos_fail_closed": total_holdback,
    }


def exportar_sesion_funes_jsonl(session_id: str) -> str:
    """Exporta una sesión episódica (ya higienizada por DLP L1) al formato interoperable `.funes.jsonl` v1."""
    sid = sanitizar_id_sin_dos_puntos(session_id)
    turnos = _cargar_turnos_sesion(sid)
    if not turnos:
        raise KeyError(f"no session {sid!r} in episodic memory")
    lineas: list[str] = []
    for t in turnos:
        bloques_out = []
        for b in t.get("blocks") or ():
            if b.get("held_back"):
                continue
            item_b: dict[str, Any] = {"block_type": b["block_type"], "text": b["text"]}
            if b.get("tool_name"):
                item_b["tool_name"] = b["tool_name"]
            if b.get("tool_use_id"):
                item_b["tool_use_id"] = b["tool_use_id"]
            if "is_error" in b and b["block_type"] == "tool_result":
                item_b["is_error"] = bool(b["is_error"])
            bloques_out.append(item_b)
        item_t: dict[str, Any] = {
            "format": 1,
            "session_id": t["session_id"],
            "turn_uuid": t["turn_uuid"],
            "seq": int(t["seq"]),
            "ts": t["ts"],
            "role": t["role"],
            "harness": t["harness"],
            "blocks": bloques_out,
        }
        if t.get("model"):
            item_t["model"] = t["model"]
        if t.get("cwd"):
            item_t["cwd"] = t["cwd"]
        if t.get("parent_uuid"):
            item_t["parent_uuid"] = t["parent_uuid"]
        lineas.append(json.dumps(item_t, ensure_ascii=False, separators=(",", ":")))
    return "\n".join(lineas)


def exportar_trayectoria_atif_v17(id_sesion_o_tarea: str) -> dict[str, Any]:
    """Exporta una sesión episódica o una tarea nativa de OR27 al estándar abierto `ATIF-v1.7` (Harbor / Terminal-Bench),
    enriquecido con métricas de tokens/costos reales (`cost_ledger`) y veredicto `G2`, siempre redactado por DLP L1."""
    from . import finops

    sid_limpio = sanitizar_id_sin_dos_puntos(id_sesion_o_tarea)
    turnos_ep = _cargar_turnos_sesion(sid_limpio)

    steps: list[dict[str, Any]] = []
    step_id = 1
    g2_verdict = ""
    agente_nombre = "or27-orchestrator"

    if turnos_ep:
        for t in turnos_ep:
            rol = str(t.get("role") or "")
            if rol not in ROLES_AGENTE_ATIF:
                continue
            bloques_visibles = [b for b in (t.get("blocks") or ()) if not b.get("held_back")]
            if not bloques_visibles:
                continue
            source = "user" if rol == "user" else ("agent" if rol == "assistant" else "system")
            msg_parts = [b["text"] for b in bloques_visibles if b["block_type"] == "text"]
            think_parts = [b["text"] for b in bloques_visibles if b["block_type"] == "thinking"]
            t_calls = [
                {
                    "tool_call_id": b.get("tool_use_id") or f"call_{step_id}_{idx}",
                    "function_name": b.get("tool_name") or "tool",
                    "arguments": {"raw": b["text"]},
                }
                for idx, b in enumerate(bloques_visibles)
                if b["block_type"] == "tool_use"
            ]
            t_obs = [
                {
                    "source_call_id": b.get("tool_use_id") or f"call_{max(1, step_id - 1)}_{idx}",
                    "content": b["text"],
                    "is_error": bool(b.get("is_error", False)),
                }
                for idx, b in enumerate(bloques_visibles)
                if b["block_type"] == "tool_result"
            ]

            step_obj: dict[str, Any] = {
                "step_id": step_id,
                "timestamp": t["ts"],
                "source": source,
                "message": "\n".join(msg_parts) if msg_parts else ("Tool observation" if t_obs else ""),
            }
            if think_parts:
                step_obj["reasoning_content"] = "\n".join(think_parts)
            if t_calls:
                step_obj["tool_calls"] = t_calls
            if t_obs:
                step_obj["observation"] = {"results": t_obs}
            if t.get("model"):
                step_obj["model_name"] = t["model"]
            steps.append(step_obj)
            step_id += 1
            if t.get("harness"):
                agente_nombre = str(t["harness"])

    # Si corresponde además (o únicamente) a un task_id de OR27, enriquecer desde `db.obtener` + `cost_ledger`
    resumen_finops: dict[str, Any] = {}
    try:
        t_db = db.obtener(id_sesion_o_tarea)
        g2_verdict = str(t_db.get("veredicto") or "")
        resumen_finops = finops.resumen_costo_tarea(id_sesion_o_tarea)
        if not steps:
            hig_req = seguridad_llm.higienizar_bloque_pre_chunking_fail_closed(t_db.get("request", ""), origen="atif:request")
            steps.append(
                {
                    "step_id": step_id,
                    "timestamp": ts_utc_iso(t_db.get("created")),
                    "source": "user",
                    "message": hig_req["texto_seguro"],
                }
            )
            step_id += 1
            hig_rev = seguridad_llm.higienizar_bloque_pre_chunking_fail_closed(
                t_db.get("review") or t_db.get("stage") or "Ejecución completada",
                origen="atif:review",
            )
            step_ag: dict[str, Any] = {
                "step_id": step_id,
                "timestamp": ts_utc_iso(t_db.get("updated")),
                "source": "agent",
                "message": hig_rev["texto_seguro"],
            }
            if resumen_finops:
                step_ag["metrics"] = {
                    "prompt_tokens": int(resumen_finops.get("input_tokens") or 0),
                    "completion_tokens": int(resumen_finops.get("output_tokens") or 0),
                    "cached_tokens": int(resumen_finops.get("cache_read_tokens") or 0),
                    "cost": float(resumen_finops.get("desembolso_neto_usd") or 0.0),
                }
            steps.append(step_ag)
    except Exception:
        pass

    if not steps:
        raise KeyError(f"No se encontró sesión episódica ni tarea OR27 con id {id_sesion_o_tarea!r}.")

    doc_atif: dict[str, Any] = {
        "schema_version": "ATIF-v1.7",
        "session_id": sid_limpio,
        "agent": {
            "name": agente_nombre,
            "version": __import__("app").__version__,
        },
        "steps": steps,
    }
    if resumen_finops:
        doc_atif["final_metrics"] = {
            "total_prompt_tokens": int(resumen_finops.get("input_tokens") or 0),
            "total_completion_tokens": int(resumen_finops.get("output_tokens") or 0),
            "total_cached_tokens": int(resumen_finops.get("cache_read_tokens") or 0),
            "total_cost_usd": float(resumen_finops.get("desembolso_neto_usd") or 0.0),
            "api_equivalent_usd": float(resumen_finops.get("api_equivalente_usd") or 0.0),
        }
    if g2_verdict:
        doc_atif["extra"] = {"g2_verdict": g2_verdict}
    return doc_atif


def validar_esquema_atif_v17(doc: dict[str, Any]) -> dict[str, Any]:
    """Validador estructural estricto del contrato Harbor / Terminal-Bench `ATIF-v1.7` (U-5.10)."""
    errores: list[str] = []
    if not isinstance(doc, dict):
        return {"valido": False, "errores": ["El documento ATIF debe ser un objeto JSON."]}
    if doc.get("schema_version") != "ATIF-v1.7":
        errores.append(f"schema_version inválido: {doc.get('schema_version')!r} (se esperaba 'ATIF-v1.7').")
    sid = str(doc.get("session_id") or "")
    if not sid or ":" in sid:
        errores.append("session_id ausente o contiene ':' prohibido en ATIF.")
    ag = doc.get("agent")
    if not isinstance(ag, dict) or not str(ag.get("name") or "").strip() or not str(ag.get("version") or "").strip():
        errores.append("Campo agent.{name,version} obligatorio en ATIF-v1.7.")
    steps = doc.get("steps")
    if not isinstance(steps, list) or not steps:
        errores.append("steps debe ser una lista no vacía.")
    else:
        for idx, st in enumerate(steps, start=1):
            if not isinstance(st, dict):
                errores.append(f"step[{idx}] no es un objeto.")
                continue
            if st.get("step_id") != idx:
                errores.append(f"step[{idx}].step_id={st.get('step_id')!r} no es monotónico desde 1.")
            if st.get("source") not in ("user", "agent", "system"):
                errores.append(f"step[{idx}].source inválido: {st.get('source')!r}.")
            if not isinstance(st.get("timestamp"), str) or not st["timestamp"]:
                errores.append(f"step[{idx}].timestamp obligatorio.")
            if not isinstance(st.get("message"), str):
                errores.append(f"step[{idx}].message debe ser cadena.")
    return {"valido": len(errores) == 0, "errores": errores, "steps_validados": len(steps) if isinstance(steps, list) else 0}


# ---------------------------------------------------------------------------
# 4. Ganchos Automáticos No Intrusivos para `motor.py` y `empresas_gemelas.py`
# ---------------------------------------------------------------------------

def registrar_hito_tarea_or27(t: dict[str, Any], *, es_callejon_sin_salida: bool = False) -> None:
    """Registra automáticamente en la memoria episódica los turnos y rechazos `G2` (*dead ends*) de tareas OR27."""
    try:
        tid = sanitizar_id_sin_dos_puntos(str(t.get("id") or ""))
        if not tid:
            return
        flow = t.get("flujo") or {}
        turno_n = int(flow.get("turno") or 1)
        ronda_n = int(flow.get("ronda") or 1)
        ts_now = ts_utc_iso()

        if ronda_n == 1 and not es_callejon_sin_salida:
            req_txt = str(flow.get("actual") or t.get("request") or "").strip()
            if req_txt:
                registrar_turno_episodico(
                    session_id=tid,
                    turn_uuid=f"u-t{turno_n}",
                    role="user",
                    harness="or27-motor",
                    ts=ts_now,
                    blocks=[{"block_type": "text", "text": req_txt}],
                )

        rev_txt = str(t.get("review") or "").strip()
        vered = str(t.get("veredicto") or "")
        if rev_txt or vered:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            registrar_turno_episodico(
                session_id=tid,
                turn_uuid=f"a-t{turno_n}-r{ronda_n}@{stamp}",
                role="assistant",
                harness="or27-motor",
                ts=ts_now,
                blocks=[
                    {
                        "block_type": "thinking" if es_callejon_sin_salida else "text",
                        "text": f"[Veredicto {vered or 'RONDA'} · Ronda {ronda_n}] {rev_txt}",
                    }
                ],
                is_dead_end=es_callejon_sin_salida,
            )
    except Exception:
        # Jamás interrumpir el flujo transaccional principal de una tarea por telemetría episódica
        return


def registrar_corrida_empresa_or27(corrida: dict[str, Any]) -> None:
    """Registra decisiones departamentales y tickets de devolución `Turnover` (*dead ends*) de `#empresas`."""
    try:
        cid = sanitizar_id_sin_dos_puntos(str(corrida.get("id") or ""))
        if not cid:
            return
        emp_id = str(corrida.get("empresa_id") or "empresa")
        obj = str(corrida.get("objetivo") or "").strip()
        if obj:
            registrar_turno_episodico(
                session_id=cid,
                turn_uuid="brief-0",
                role="user",
                harness="or27-empresas",
                repo=f"or27/{emp_id}",
                blocks=[{"block_type": "text", "text": obj[:4000]}],
            )
        exp = corrida.get("expediente") or {}
        for idx_dev, dev in enumerate(exp.get("devoluciones_turnover") or (), start=1):
            registrar_turno_episodico(
                session_id=cid,
                turn_uuid=f"turnover-deadend-{idx_dev}",
                role="tool",
                harness="or27-empresas",
                repo=f"or27/{emp_id}",
                blocks=[
                    {
                        "block_type": "tool_result",
                        "tool_name": "turnover_input_gate",
                        "text": json.dumps(dev, ensure_ascii=False)[:2000],
                        "is_error": True,
                    }
                ],
                is_dead_end=True,
            )
        for idx_v, ver in enumerate(exp.get("versiones_usd") or (), start=1):
            det = str(ver.get("detalle") or "").strip()
            if det:
                registrar_turno_episodico(
                    session_id=cid,
                    turn_uuid=f"usd-v{idx_v}",
                    role="assistant",
                    harness=str(ver.get("familia_ia") or "or27-empresas").lower(),
                    repo=f"or27/{emp_id}",
                    blocks=[{"block_type": "text", "text": f"[{ver.get('departamento', '')}] {det}"}],
                )
    except Exception:
        return


def estado_memoria_episodica() -> dict[str, Any]:
    sesiones = listar_sesiones(limit=100)
    total_chunks = 0
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            f = conn.execute(
                "SELECT COUNT(*) AS n FROM memoria.chunks WHERE proyecto = %s AND ambito = %s",
                (PROYECTO_EPISODICO, AMBITO_EPISODICO),
            ).fetchone()
            total_chunks = int(f["n"]) if f else 0
    else:
        with memoria.conexion() as conn:
            f = conn.execute(
                "SELECT COUNT(*) AS n FROM chunks WHERE proyecto = ? AND ambito = ?",
                (PROYECTO_EPISODICO, AMBITO_EPISODICO),
            ).fetchone()
            total_chunks = int(f["n"]) if f else 0

    return {
        "motor": "OR27 Sovereign Episodic Memory (Funes Architecture · Append-Only · 0-LLM Ingest)",
        "backend": "cloud_sql_pgvector" if es_postgres() else "sqlite_fts5_vec",
        "total_sesiones": len(sesiones),
        "total_chunks_episodicos": total_chunks,
        "modelo_embeddings_fijo": _leer_meta_kv("embedding_model_fijo") or memoria.MODELO,
        "formatos_intercambio": ["ATIF-v1.7 (Harbor)", ".funes.jsonl v1 (DLP-redacted)"],
    }


# ---------------------------------------------------------------------------
# 5. Servidor MCP `stdio` Dedicado (`or27-episodic-memory`) para Perfil `P1`
# ---------------------------------------------------------------------------

HERRAMIENTAS_MCP_EPISODICA = (
    {
        "name": "episodic_recall",
        "description": "Recupera pasajes literales y callejones sin salida de sesiones previas (usa oneline=true para gastar ~150 tokens antes de abrir con episodic_get).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "k": {"type": "integer"},
                "candidates": {"type": "integer"},
                "oneline": {"type": "boolean"},
                "block_type": {"type": "string"},
                "harness": {"type": "string"},
                "repo": {"type": "string"},
                "solo_dead_ends": {"type": "boolean"},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "episodic_get",
        "description": "Lee un rango de turnos completos [seq_from, seq_to] de una sesión citada por episodic_recall.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string"},
                "seq_from": {"type": "integer"},
                "seq_to": {"type": "integer"},
            },
            "required": ["session_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "episodic_sessions_and_sketch",
        "description": "Lista sesiones recientes o devuelve la radiografía compacta (sketch) o búsqueda literal (scan) de una sesión.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string"},
                "scan_literal": {"type": "string"},
                "repo": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
)


def manejar_mensaje_mcp_episodica(msg: dict[str, Any]) -> dict[str, Any] | None:
    metodo = msg.get("method")
    msg_id = msg.get("id")
    if metodo == "notifications/initialized" or msg_id is None:
        return None
    if metodo == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "or27-episodic-memory", "version": __import__("app").__version__},
            },
        }
    if metodo == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": list(HERRAMIENTAS_MCP_EPISODICA)}}
    if metodo == "tools/call":
        params = msg.get("params") or {}
        nombre = params.get("name")
        args = params.get("arguments") or {}
        try:
            if nombre == "episodic_recall":
                res = recall(
                    str(args.get("query") or ""),
                    k=int(args.get("k") or 8),
                    candidates=int(args.get("candidates") or 30),
                    oneline=bool(args.get("oneline", False)),
                    block_type=str(args.get("block_type") or ""),
                    harness=str(args.get("harness") or ""),
                    repo=str(args.get("repo") or ""),
                    solo_dead_ends=bool(args.get("solo_dead_ends", False)),
                )
                texto_out = res["agent_format"]
            elif nombre == "episodic_get":
                res = get_turns(
                    str(args.get("session_id") or ""),
                    seq_from=int(args.get("seq_from") or 0),
                    seq_to=int(args["seq_to"]) if args.get("seq_to") is not None else None,
                )
                texto_out = res["agent_format"]
            elif nombre == "episodic_sessions_and_sketch":
                sid = str(args.get("session_id") or "").strip()
                lit = str(args.get("scan_literal") or "").strip()
                if sid and lit:
                    texto_out = json.dumps(scan_sesion(sid, lit), ensure_ascii=False, indent=2)
                elif sid:
                    texto_out = json.dumps(sketch_sesion(sid), ensure_ascii=False, indent=2)
                else:
                    texto_out = json.dumps(listar_sesiones(repo=str(args.get("repo") or "")), ensure_ascii=False, indent=2)
            else:
                return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Herramienta desconocida: {nombre}"}}

            nonce = hashlib.sha256(os.urandom(16)).hexdigest()[:16]
            sobre, _ = seguridad_llm.envolver_datos_no_confiables(
                texto_out,
                fuente=f"mcp:or27-episodic-memory:{nombre}",
                nonce=nonce,
            )
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"content": [{"type": "text", "text": sobre}], "isError": False}}
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"content": [{"type": "text", "text": f"Error: {exc}"}], "isError": True}}
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Método no soportado: {metodo}"}}


def ejecutar_mcp_stdio() -> int:
    memoria.iniciar()
    for linea in sys.stdin:
        s = linea.strip()
        if not s:
            continue
        try:
            msg = json.loads(s)
        except ValueError:
            continue
        resp = manejar_mensaje_mcp_episodica(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    if "--mcp-stdio" in sys.argv:
        raise SystemExit(ejecutar_mcp_stdio())
    memoria.iniciar()
    print(json.dumps(estado_memoria_episodica(), ensure_ascii=False, indent=2))
