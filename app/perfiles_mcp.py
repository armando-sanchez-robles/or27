"""Perfiles MCP Confinados *Zero Context Bloat* en los 7 CLIs de código (`P0`, `P1`, `P2`, `P3`) — Etapa 7.3.

Cumple `ADR-015` Regla 4:
- `P0`: cero servidores MCP y cero herramientas de escritura/shell (predeterminado diario).
- `P1` (`investigacion_verificada`): bloqueado automáticamente si `contiene_sensibles=True`; monta únicamente
  1 buscador especialista según intención (`live_x_social` -> Grok 4.7, `prensa_agencias` -> Mistral AFP/AP,
  `github_repo_remoto` -> Z.ai `zread` sin clonar, `ciencia_y_sdks` -> 8 MCPs científicos + `context7` + `markitdown-mcp`),
  envolviendo toda respuesta externa con `<datos_no_confiables_or27 nonce="...">`.
- `P3` (`gcp_arquitectura_diagnostico`): monta Google Developer Knowledge MCP, `googleapis/mcp-toolbox` de solo lectura
  (`infra/mcp_toolbox_or27_readonly.yaml`), Cloud Observability MCP, `terraform` y `github` en solo lectura.
"""
import json
from pathlib import Path
import re

from . import estado as db, seguridad_llm

PERFILES_MCP_VALIDOS = frozenset({"P0", "P1", "P2", "P3"})
MCPS_CIENTIFICOS_8 = (
    "openalex",
    "arxiv",
    "semantic-scholar",
    "crossref",
    "pubmed",
    "europepmc",
    "google-scholar",
    "core",
)
URL_ZREAD_MCP = "https://api.z.ai/api/mcp/zread/mcp"
URL_KAGGLE_MCP = "https://www.kaggle.com/mcp"
URL_GOOGLE_DEV_KNOWLEDGE_MCP = "https://developerknowledge.googleapis.com/mcp"
_SQL_MUTACION_PROHIBIDA_RE = re.compile(
    r"\b(?:INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|GRANT|REVOKE|CREATE|COPY|CALL|EXECUTE)\b",
    re.I,
)
_SECRETO_FIJO_YAML_RE = re.compile(
    r"(?:password\s*:\s*['\"]?[A-Za-z0-9_!@#$%^&*-]{4,}|sk-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{30,}|ghp_[A-Za-z0-9]{25,}|KGAT_[0-9a-fA-F]{24,64})",
    re.I,
)


class ErrorPerfilMCP(PermissionError):
    pass


def seleccionar_buscador_especialista_p1(solicitud: str) -> dict:
    """Elige 1 único motor especialista de investigación para evitar estampidas de 5 buscadores simultáneos."""
    texto = (solicitud or "").casefold()
    if re.search(r"\b(?:github\.com/[a-z0-9_.-]+/[a-z0-9_.-]+|repo(?:sitorio)?\s+(?:de\s+)?github|zread)\b", texto):
        return {
            "intencion": "github_repo_remoto",
            "motor_titular": "zread_mcp",
            "cli_recomendado": "opencode",
            "conectores": ["zread", "context7"],
        }
    if re.search(r"\b(?:x\.com|twitter|outage|caida\s+en\s+vivo|cve-\d{4}-\d+|breaking|ultimo\s+minuto|tendencia\s+en\s+x)\b", texto):
        return {
            "intencion": "live_x_social",
            "motor_titular": "grok_live_x_search",
            "cli_recomendado": "grok",
            "conectores": ["grok_web_and_x_search"],
        }
    if re.search(r"\b(?:afp|reuters|agencia\s+ap|cable\s+periodistico|prensa\s+europea|regulacion\s+ue|ai\s+act)\b", texto):
        return {
            "intencion": "prensa_agencias",
            "motor_titular": "mistral_afp_ap_web_search",
            "cli_recomendado": "vibe",
            "conectores": ["vibe_web_search_afp_ap"],
        }
    if re.search(
        r"\b(?:kaggle|kagglehub|dataset(?:s)?\s+(?:real(?:es)?|publico(?:s)?|tabular(?:es)?|de\s+kaggle)|"
        r"conjunto(?:s)?\s+de\s+datos|leaderboard\s+(?:de\s+)?(?:ml|kaggle)|competencia(?:s)?\s+(?:de\s+)?(?:ml|kaggle))\b",
        texto,
    ):
        return {
            "intencion": "ciencia_datos_y_datasets",
            "motor_titular": "kaggle_official_mcp",
            "cli_recomendado": "claude",
            "conectores": ["kaggle_mcp", "markitdown-mcp"],
        }
    if re.search(r"\b(?:doi|paper|arxiv|pubmed|openalex|literatura\s+cientifica|meta-?analisis|ensayo\s+clinico|sdk|documentacion\s+oficial)\b", texto):
        return {
            "intencion": "ciencia_y_sdks",
            "motor_titular": "suite_cientifica_y_context7",
            "cli_recomendado": "claude",
            "conectores": [*MCPS_CIENTIFICOS_8, "context7", "markitdown-mcp"],
        }
    return {
        "intencion": "web_general",
        "motor_titular": "buscador_nativo_cli_activo",
        "cli_recomendado": "auto",
        "conectores": ["native_single_search", "markitdown-mcp"],
    }


def generar_config_perfil_cli(
    cli: str,
    perfil: str,
    carpeta_temporal: Path,
    *,
    solicitud: str = "",
    contiene_sensibles: bool = False,
) -> dict:
    """Genera en `carpeta_temporal` la configuración efímera exacta del perfil `P0/P1/P3` para cualquiera de los 7 CLIs."""
    p = (perfil or "P0").strip().upper()
    if p not in PERFILES_MCP_VALIDOS:
        raise ValueError(f"Perfil MCP inválido: {perfil!r}")
    if p == "P1" and contiene_sensibles:
        raise ErrorPerfilMCP("El perfil P1 (búsqueda externa/investigación) está bloqueado cuando G0 detecta PII o datos sensibles.")

    cli_norm = (cli or "").strip().casefold()
    base = Path(carpeta_temporal)
    base.mkdir(parents=True, exist_ok=True)

    if p == "P0":
        return {"cli": cli_norm, "perfil": "P0", "conectores_montados": [], "archivos_generados": [], "flags_extra": [], "env_extra": {}}

    if p == "P1":
        ruta_esp = seleccionar_buscador_especialista_p1(solicitud)
        conectores = list(ruta_esp["conectores"])
        servidores_mcp: dict[str, dict] = {}
        tok_kaggle = ""
        if "kaggle_mcp" in conectores:
            try:
                from . import kaggle_integracion

                tok_kaggle = kaggle_integracion.obtener_credencial_kaggle()["token"]
            except Exception:
                tok_kaggle = ""
            cfg_kg_http: dict = {"type": "http", "url": URL_KAGGLE_MCP}
            if tok_kaggle:
                cfg_kg_http["headers"] = {"Authorization": f"Bearer {tok_kaggle}"}
            servidores_mcp["kaggle"] = cfg_kg_http
        if "zread" in conectores:
            servidores_mcp["zread"] = {"type": "http", "url": URL_ZREAD_MCP}
        if "context7" in conectores:
            servidores_mcp["context7"] = {"command": "npx", "args": ["-y", "@upstash/context7-mcp"]}
        if "markitdown-mcp" in conectores:
            servidores_mcp["markitdown-mcp"] = {"command": "markitdown-mcp", "args": []}

        if cli_norm in ("claude", "qwen"):
            arch = base / "mcp_p1.json"
            arch.write_text(json.dumps({"mcpServers": servidores_mcp}, indent=2), encoding="utf-8")
            flags = ["--strict-mcp-config", "--mcp-config", str(arch)] if cli_norm == "claude" else ["--mcp-config", str(arch)]
            if cli_norm == "qwen" and servidores_mcp:
                flags += ["--allowed-mcp-server-names", ",".join(sorted(servidores_mcp))]
            return {"cli": cli_norm, "perfil": "P1", "intencion": ruta_esp["intencion"], "conectores_montados": conectores, "archivos_generados": [str(arch)], "flags_extra": flags, "env_extra": {}}

        if cli_norm == "codex":
            arch = base / "p1_investigacion.config.toml"
            lineas = ["mcp_lazy_stdio_startup = true", 'sandbox_mode = "read-only"']
            env_codex: dict[str, str] = {}
            if "zread" in servidores_mcp:
                lineas.append(f'\n[mcp_servers.zread]\nurl = "{URL_ZREAD_MCP}"')
            if "kaggle" in servidores_mcp:
                lineas.append(f'\n[mcp_servers.kaggle]\nurl = "{URL_KAGGLE_MCP}"')
                if tok_kaggle:
                    lineas.append('bearer_token_env_var = "KAGGLE_API_TOKEN"')
                    env_codex["KAGGLE_API_TOKEN"] = tok_kaggle
            arch.write_text("\n".join(lineas) + "\n", encoding="utf-8")
            return {"cli": cli_norm, "perfil": "P1", "intencion": ruta_esp["intencion"], "conectores_montados": conectores, "archivos_generados": [str(arch)], "flags_extra": ["-c", f"config_file={arch}"], "env_extra": env_codex}

        if cli_norm == "kimi":
            arch = base / "kimi_p1_science.md"
            arch.write_text(
                "---\nname: or27-p1-research\ndescription: Read-only verified research\ntools: [moonshot_search, moonshot_fetch]\nsubagents: []\n---\nVerify all citations and never execute shell commands.\n",
                encoding="utf-8",
            )
            return {"cli": cli_norm, "perfil": "P1", "intencion": ruta_esp["intencion"], "conectores_montados": ["moonshot_search", "moonshot_fetch"], "archivos_generados": [str(arch)], "flags_extra": ["--agent-file", str(arch)], "env_extra": {}}

        if cli_norm == "opencode":
            mcp_oc: dict[str, dict] = {}
            if "zread" in servidores_mcp:
                mcp_oc["zread"] = {"type": "remote", "url": URL_ZREAD_MCP}
            if "kaggle" in servidores_mcp:
                cfg_oc_kg: dict = {"type": "remote", "url": URL_KAGGLE_MCP}
                if tok_kaggle:
                    cfg_oc_kg["headers"] = {"Authorization": f"Bearer {tok_kaggle}"}
                mcp_oc["kaggle"] = cfg_oc_kg
            cfg_oc = {
                "permission": {"*": "deny", "webfetch": "allow", "mcp": "allow"},
                "mcp": mcp_oc,
            }
            return {
                "cli": cli_norm,
                "perfil": "P1",
                "intencion": ruta_esp["intencion"],
                "conectores_montados": conectores,
                "archivos_generados": [],
                "flags_extra": [],
                "env_extra": {"OPENCODE_CONFIG_CONTENT": json.dumps(cfg_oc, separators=(",", ":"))},
            }

        if cli_norm == "grok":
            arch = base / "grok_p1.toml"
            arch.write_text(
                "[compat.claude]\nmcps = false\nhooks = false\n[sandbox]\nenabled = true\nallow_network_search = true\n",
                encoding="utf-8",
            )
            return {
                "cli": cli_norm,
                "perfil": "P1",
                "intencion": ruta_esp["intencion"],
                "conectores_montados": ["grok_web_and_x_search"],
                "archivos_generados": [str(arch)],
                "flags_extra": ["--sandbox", "enabled"],  # En P1 se omite --disable-web-search
                "omitir_disable_web_search": True,
                "env_extra": {"GROK_CONFIG": str(arch), "GROK_SANDBOX": "enabled", "GROK_CLAUDE_MCPS_ENABLED": "0"},
            }

        if cli_norm == "vibe":
            vibe_home = base / "vibe_p1_home"
            vibe_home.mkdir(parents=True, exist_ok=True)
            cfg_v = vibe_home / "config.toml"
            cfg_v.write_text('enabled_tools = ["web_search"]\nauto_approve = true\n', encoding="utf-8")
            return {
                "cli": cli_norm,
                "perfil": "P1",
                "intencion": ruta_esp["intencion"],
                "conectores_montados": ["vibe_web_search_afp_ap"],
                "archivos_generados": [str(cfg_v)],
                "flags_extra": ["--enabled-tools", "web_search"],
                "env_extra": {"VIBE_HOME": str(vibe_home)},
            }

    if p == "P3":
        ruta_yaml = db.ROOT / "infra" / "mcp_toolbox_or27_readonly.yaml"
        servidores_p3 = {
            "google-developer-knowledge": {"type": "http", "url": URL_GOOGLE_DEV_KNOWLEDGE_MCP},
            "or27-gcp-mcp-toolbox": {"command": "toolbox", "args": ["--tools-file", str(ruta_yaml), "--stdio"]},
            "terraform-registry": {"command": "npx", "args": ["-y", "@hashicorp/terraform-mcp-server"]},
            "github-readonly": {"command": "github-mcp-server", "args": ["stdio", "--read-only"]},
        }
        arch = base / "mcp_p3_gcp.json"
        arch.write_text(json.dumps({"mcpServers": servidores_p3}, indent=2), encoding="utf-8")
        return {
            "cli": cli_norm,
            "perfil": "P3",
            "conectores_montados": list(servidores_p3),
            "archivos_generados": [str(arch)],
            "flags_extra": ["--strict-mcp-config", "--mcp-config", str(arch)] if cli_norm == "claude" else ["--mcp-config", str(arch)],
            "env_extra": {},
        }

    return {"cli": cli_norm, "perfil": p, "conectores_montados": [], "archivos_generados": [], "flags_extra": [], "env_extra": {}}


def blindar_respuesta_conector_externo(contenido: str, *, conector: str) -> dict:
    """Aplica redacción L1, escaneo de prompt injection indirecta y sobre criptográfico `nonce` a salidas MCP."""
    esc = seguridad_llm.escanear_inyeccion_indirecta(contenido or "", origen=conector)
    red = seguridad_llm.redactar_pii_y_secretos_l1(esc["texto_neutralizado"], redactar_emails=False)
    sobre, nonce = seguridad_llm.envolver_datos_no_confiables(red["texto"], fuente=conector)
    return {
        "conector": conector,
        "nonce": nonce,
        "riesgo_inyeccion": esc["riesgo"],
        "hallazgos_inyeccion": esc["hallazgos"],
        "sobre_seguro": sobre,
    }


def validar_manifiesto_mcp_toolbox(ruta_yaml: Path | None = None) -> dict:
    """Verifica estáticamente que `infra/mcp_toolbox_or27_readonly.yaml` sea 100 % SELECT, <= 50 MiB BQ y 0 secretos."""
    ruta = Path(ruta_yaml) if ruta_yaml is not None else (db.ROOT / "infra" / "mcp_toolbox_or27_readonly.yaml")
    errores: list[str] = []
    if not ruta.is_file():
        return {"valido": False, "errores": [f"No existe el manifiesto: {ruta}"]}

    texto = ruta.read_text(encoding="utf-8")
    if _SECRETO_FIJO_YAML_RE.search(texto):
        errores.append("Se detectó una credencial o contraseña fija en el manifiesto MCP Toolbox.")

    m_bytes = re.search(r"maximumBytesBilled\s*:\s*(\d+)", texto)
    if not m_bytes:
        errores.append("Falta maximumBytesBilled obligatorio en la fuente BigQuery.")
    elif int(m_bytes.group(1)) > 52_428_800:
        errores.append(f"maximumBytesBilled ({m_bytes.group(1)}) supera el tope duro de 50 MiB (52428800).")

    if "useIAMAuth: true" not in texto:
        errores.append("Cloud SQL debe exigir useIAMAuth: true.")

    # Extraer bloques statement y verificar que sean exclusivamente SELECT sin verbos mutadores
    statements = re.findall(r"statement\s*:\s*>-\s*\n((?:[ \t]+.+\n?)+)", texto)
    if not statements:
        errores.append("No se encontraron consultas SQL declaradas en tools.")
    for idx, st in enumerate(statements, 1):
        limpio = " ".join(ln.strip() for ln in st.splitlines())
        if not limpio.upper().startswith("SELECT "):
            errores.append(f"statement #{idx} no inicia con SELECT.")
        if _SQL_MUTACION_PROHIBIDA_RE.search(limpio):
            errores.append(f"statement #{idx} contiene un verbo SQL mutador prohibido.")
        if ";" in limpio:
            errores.append(f"statement #{idx} contiene ';' (prohibido encadenar multi-sentencias).")

    return {"valido": len(errores) == 0, "ruta": str(ruta), "consultas_validadas": len(statements), "errores": errores}
