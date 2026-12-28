"""Compuerta `G2+ Quadruple Code Review` (Capacidad 7.2.3): auditoría paralela multi-laboratorio.

Combina hasta 4 motores independientes sobre un workspace temporal con redacción previa L1 de secretos/PII:
1. Anthropic Claude (`claude ultrareview --json --no-post --trust-workspace`)
2. OpenAI Codex (`codex review --uncommitted`)
3. Alibaba Qwen (`qwen review run --json`)
4. xAI Grok (`grok --model grok-4.7` con rol `security-auditor` / `BUGBOT.md` y `GROK_CLAUDE_*=0`)

Cumple `ADR-015` Regla 5: se ejecuta únicamente bajo modalidad *opt-in* (`auditoria_profunda=True`) o en cierre
de proyectos críticos multi-archivo una vez superadas `G2-Test` y `G2-Sec`, jamás en bucle por cada ronda.
"""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

from . import cli_principales, proveedores, seguridad_llm

MOTORES_REVISION_CUADRUPLE = ("claude_ultrareview", "codex_review", "qwen_review", "grok_security_auditor")
_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_ESQUEMA_AUDITORIA_GROK = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "file": {"type": "string"},
                    "line": {"type": "integer"},
                    "severity": {"type": "string"},
                    "title": {"type": "string"},
                    "detail": {"type": "string"},
                },
                "required": ["file", "line", "severity", "title", "detail"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["findings"],
    "additionalProperties": False,
}


def _normalizar_severidad(valor: str) -> str:
    s = (valor or "").strip().upper()
    if s in ("CRITICAL", "P0", "BLOCKER"):
        return "CRITICAL"
    if s in ("HIGH", "ERROR", "P1", "SEVERE"):
        return "HIGH"
    if s in ("LOW", "INFO", "P3", "NIT"):
        return "LOW"
    return "MEDIUM"


def _huella_hallazgo(archivo: str, linea: int, titulo: str) -> str:
    clave_tema = "".join(ch for ch in (titulo or "").casefold() if ch.isalnum())[:36]
    bloque_linea = max(0, int(linea or 0)) // 5
    base = f"{(archivo or '').strip().casefold()}:{bloque_linea}:{clave_tema}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:16]


def parsear_salida_motor_revision(motor: str, salida_texto: str) -> list[dict]:
    """Normaliza los 4 formatos heterogéneos de salida (`claude`, `codex`, `qwen`, `grok`) a un esquema común."""
    texto = (salida_texto or "").strip()
    if not texto:
        return []
    hallazgos: list[dict] = []
    try:
        datos = json.loads(texto)
    except ValueError:
        lineas_json = []
        for ln in texto.splitlines():
            s = ln.strip()
            if s.startswith("{") and s.endswith("}"):
                try:
                    lineas_json.append(json.loads(s))
                except ValueError:
                    pass
        datos = lineas_json[-1] if lineas_json else {"raw_text": texto}

    candidatos_lista = []
    if isinstance(datos, list):
        candidatos_lista = datos
    elif isinstance(datos, dict):
        if isinstance(datos.get("structured_output"), dict):
            candidatos_lista = datos["structured_output"].get("findings") or []
        else:
            candidatos_lista = (
                datos.get("bugs")
                or datos.get("findings")
                or datos.get("issues")
                or datos.get("comments")
                or []
            )

    if isinstance(candidatos_lista, list):
        for item in candidatos_lista:
            if not isinstance(item, dict):
                continue
            arch = str(item.get("file") or item.get("path") or item.get("ruta") or "proyecto")
            lin = int(item.get("line") or item.get("start_line") or item.get("linea") or 1)
            sev = _normalizar_severidad(str(item.get("severity") or item.get("severidad") or item.get("priority") or "MEDIUM"))
            tit = str(item.get("title") or item.get("rule") or item.get("category") or item.get("summary") or "Hallazgo de revisión")
            det = str(item.get("detail") or item.get("description") or item.get("message") or tit)[:500]
            hallazgos.append(
                {
                    "motor": motor,
                    "archivo": arch,
                    "linea": max(1, lin),
                    "severidad": sev,
                    "titulo": tit[:140],
                    "detalle": det,
                    "fingerprint": _huella_hallazgo(arch, lin, tit),
                }
            )
    return hallazgos


_NOMBRES_CONFIG_AGENTE_BLOQUEADOS = frozenset({
    "claude.md",
    "agents.md",
    "gemini.md",
    "cursorrules",
    "opencode.json",
    "opencode.jsonc",
    "mcp.json",
    ".mcp.json",
})


def _es_ruta_config_agente_peligrosa(ruta_norm: str) -> bool:
    partes = [p for p in ruta_norm.split("/") if p]
    if not partes:
        return True
    if any(seg.startswith(".") for seg in partes):
        return True
    return partes[-1].casefold() in _NOMBRES_CONFIG_AGENTE_BLOQUEADOS


def preparar_worktree_redactado(archivos: list[dict], destino: Path) -> dict:
    """Materializa los archivos en un directorio temporal aislado filtrando dotfiles/hooks de agentes y aplicando redacción DLP L1 (I15-1.4)."""
    destino.mkdir(parents=True, exist_ok=True)
    preparados = 0
    filtrados_seguridad = 0
    redactados = 0
    total_reemplazos = 0
    for item in archivos or ():
        ruta = str(item.get("ruta") or "").replace("\\", "/").lstrip("/")
        if not ruta or ".." in ruta.split("/"):
            continue
        if _es_ruta_config_agente_peligrosa(ruta):
            filtrados_seguridad += 1
            continue
        raw = item.get("contenido", "")
        texto = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw or "")
        red = seguridad_llm.redactar_pii_y_secretos_l1(texto, redactar_emails=True)
        if red["total_redacciones"] > 0:
            redactados += 1
            total_reemplazos += int(red["total_redacciones"])
        archivo_dest = (destino / ruta).resolve()
        if archivo_dest.is_relative_to(destino.resolve()):
            archivo_dest.parent.mkdir(parents=True, exist_ok=True)
            archivo_dest.write_text(red["texto"], encoding="utf-8")
            preparados += 1
    return {
        "archivos_preparados": preparados,
        "archivos_filtrados_seguridad": filtrados_seguridad,
        "archivos_redactados": redactados,
        "redacciones_l1": total_reemplazos,
    }


def fusionar_hallazgos_multilaboratorio(resultados_por_motor: dict[str, list[dict]]) -> list[dict]:
    """Deduplica hallazgos equivalentes y eleva confianza cuando >= 2 laboratorios coinciden."""
    agrupados: dict[str, list[dict]] = defaultdict(list)
    orden_sev = {"CRITICAL": 3, "HIGH": 2, "MEDIUM": 1, "LOW": 0}
    for motor, lista in resultados_por_motor.items():
        for h in lista:
            agrupados[h["fingerprint"]].append(h)

    consolidados: list[dict] = []
    for fp, grupo in agrupados.items():
        motores = sorted({g["motor"] for g in grupo})
        mejor = max(grupo, key=lambda g: orden_sev.get(g["severidad"], 0))
        consolidados.append(
            {
                "fingerprint": fp,
                "archivo": mejor["archivo"],
                "linea": mejor["linea"],
                "severidad": mejor["severidad"],
                "titulo": mejor["titulo"],
                "detalle": mejor["detalle"],
                "motores": motores,
                "coincidencias_multilab": len(motores),
                "confianza": "confirmado_multilab" if len(motores) >= 2 else "un_laboratorio",
            }
        )
    return sorted(
        consolidados,
        key=lambda x: (-x["coincidencias_multilab"], -orden_sev.get(x["severidad"], 0), x["archivo"], x["linea"]),
    )


def _ejecutar_motor_live(motor: str, worktree: Path, timeout_s: float) -> tuple[bool, str]:
    from .seguridad_azure import entorno_cli_suscripcion

    if motor == "claude_ultrareview":
        cmd_base = proveedores.comando("claude", "2.1.332")
        if not cmd_base:
            return False, "claude_no_disponible"
        env = entorno_cli_suscripcion("claude", config_dir=worktree / "azure-clean")
        args = [
            *cmd_base,
            "ultrareview",
            "--json",
            "--no-post",
            "--disallowedTools",
            "Bash,Edit,Write,NotebookEdit,WebFetch,WebSearch,Task,TodoWrite",
        ]
    elif motor == "codex_review":
        cmd_base = cli_principales.comando("codex", "0.177.4")
        if not cmd_base:
            return False, "codex_no_disponible"
        env = entorno_cli_suscripcion("codex", config_dir=worktree / "azure-clean")
        args = [*cmd_base, "review", "--uncommitted", "--ignore-user-config", "--sandbox", "read-only", "-c", 'web_search="disabled"']
    elif motor == "qwen_review":
        cmd_base = proveedores.comando("qwen", "0.30.0")
        if not cmd_base:
            return False, "qwen_no_disponible"
        env = entorno_cli_suscripcion("qwen", config_dir=worktree / "azure-clean")
        args = [*cmd_base, "review", "run", "--json", "--approval-mode", "plan"]
    elif motor == "grok_security_auditor":
        cmd_base = cli_principales.comando("grok", "1.0.112")
        if not cmd_base:
            return False, "grok_no_disponible"
        env = cli_principales.entorno_aislado_grok(
            entorno_cli_suscripcion("grok", config_dir=worktree / "azure-clean"), worktree
        )
        prompt_f = worktree / "_or27_grok_audit_prompt.txt"
        archivos_txt = []
        for p in sorted(worktree.rglob("*")):
            if p.is_file() and not p.name.startswith("_or27_") and p.suffix in (".py", ".js", ".ts", ".html", ".sql", ".json"):
                rel = p.relative_to(worktree).as_posix()
                archivos_txt.append(f"--- {rel} ---\n{p.read_text(encoding='utf-8', errors='replace')[:12000]}")
        prompt_f.write_text(
            "Audit these files as a strict security & concurrency reviewer (BUGBOT invariants). Return JSON findings:\n\n"
            + "\n\n".join(archivos_txt[:20]),
            encoding="utf-8",
        )
        args = [
            *cmd_base,
            "--model",
            "grok-4.7",
            "--effort",
            "medium",
            "--no-memory",
            "--disable-web-search",
            "--no-subagents",
            "--tools",
            "read_file",
            "--disallowed-tools",
            "read_file,CallMcpTool,FetchMcpResource,ListMcpResources",
            "--permission-mode",
            "dontAsk",
            "--max-turns",
            "1",
            "--json-schema",
            json.dumps(_ESQUEMA_AUDITORIA_GROK, separators=(",", ":")),
            "--output-format",
            "json",
            "--prompt-file",
            str(prompt_f),
        ]
    else:
        return False, "motor_desconocido"

    try:
        res = subprocess.run(
            args,
            cwd=worktree,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            env=env,
            timeout=timeout_s,
            creationflags=_FLAGS,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False, "timeout_o_error_inicio"
    if res.returncode != 0:
        return False, f"rc_{res.returncode}"
    return True, res.stdout.decode("utf-8", "replace")


def ejecutar_auditoria_cuadruple(
    archivos: list[dict],
    *,
    runners: dict | None = None,
    timeout_por_motor_s: float = 90.0,
    quorum_minimo: int = 2,
) -> dict:
    """Ejecuta en paralelo los 4 revisores independientes con redacción previa L1 y tolerancia a fallos parciales."""
    with tempfile.TemporaryDirectory(prefix="or27-g2plus-", ignore_cleanup_errors=True) as tmp:
        worktree = Path(tmp) / "workspace"
        higiene = preparar_worktree_redactado(archivos, worktree)

        resultados_motor: dict[str, list[dict]] = {}
        estado_motores: dict[str, str] = {}

        def _correr_uno(nombre_motor: str) -> tuple[str, bool, str]:
            if runners and nombre_motor in runners:
                ok, out = runners[nombre_motor](worktree)
                return nombre_motor, bool(ok), str(out or "")
            ok, out = _ejecutar_motor_live(nombre_motor, worktree, timeout_por_motor_s)
            return nombre_motor, ok, out

        with ThreadPoolExecutor(max_workers=4) as pool:
            futuros = {pool.submit(_correr_uno, m): m for m in MOTORES_REVISION_CUADRUPLE}
            for fut in as_completed(futuros):
                m_nom = futuros[fut]
                try:
                    _, ok, salida = fut.result()
                except Exception as exc:
                    ok, salida = False, f"excepcion:{type(exc).__name__}"
                if ok:
                    estado_motores[m_nom] = "ok"
                    resultados_motor[m_nom] = parsear_salida_motor_revision(m_nom, salida)
                else:
                    estado_motores[m_nom] = salida or "error"

    fusionados = fusionar_hallazgos_multilaboratorio(resultados_motor)
    bloqueantes = [h for h in fusionados if h["severidad"] in ("CRITICAL", "HIGH")]
    exitosos = sum(1 for st in estado_motores.values() if st == "ok")
    return {
        "quorum_alcanzado": exitosos >= int(quorum_minimo),
        "motores_exitosos": exitosos,
        "total_motores": len(MOTORES_REVISION_CUADRUPLE),
        "estado_motores": estado_motores,
        "higiene_worktree": higiene,
        "hallazgos": fusionados,
        "bloqueantes": bloqueantes,
        "aprobado": len(bloqueantes) == 0,
    }
