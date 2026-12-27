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
import sys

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
URL_NEON_MCP = "https://mcp.neon.tech/mcp"
URL_UPSTASH_MCP = "https://mcp.upstash.com/mcp"
URL_TAVILY_MCP = "https://mcp.tavily.com/mcp/"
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
        r"\b(?:sec\s+edgar|edgar|10-k|10-q|8-k|20-f|xbrl|\bcik\b|estados?\s+financieros?(?:\s+auditados?)?|"
        r"balance\s+general|flujo\s+de\s+caja|estado\s+de\s+resultados|banco\s+mundial|world\s+bank|"
        r"tesoro\s+de\s+ee\.?\s*uu\.?|treasury\s+rates?|tipo\s+de\s+cambio\s+bce|indicador(?:es)?\s+macro|"
        r"\bfred\b|st\.?\s*louis\s+fed|reserva\s+federal|fedfunds|cpiaucsl|pcepilfe|\bdgs10\b|\bsofr\b|curva\s+de\s+rendimiento|"
        r"\btiingo\b|\bohlcv\b|adjclose|cotizacion(?:es)?\s+bursatil(?:es)?|precio(?:s)?\s+historico(?:s)?\s+de\s+accion(?:es)?|backtest(?:ing)?\s+bursatil|\biex\b|sharpe\s+ratio)\b",
        texto,
    ):
        return {
            "intencion": "finanzas_y_macro_auditada",
            "motor_titular": "or27_public_finance_mcp",
            "cli_recomendado": "claude",
            "conectores": ["or27-public-finance", "or27-fred-macro", "or27-tiingo-market", "markitdown-mcp"],
        }
    if re.search(
        r"\b(?:osv\.dev|auditoria\s+sca|vulnerabilidad(?:es)?\s+(?:de\s+)?dependencias|cve\s+en\s+(?:requirements|package\.json|lockfile))\b",
        texto,
    ):
        return {
            "intencion": "seguridad_dependencias_osv",
            "motor_titular": "or27_osv_sca_mcp",
            "cli_recomendado": "claude",
            "conectores": ["or27-osv-sca", "context7"],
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
    if re.search(
        r"\b(?:wolfram(?:\s*alpha)?|computo\s+simbolico|calculo\s+simbolico|integral(?:es)?\s+(?:simbolica|definida|indefinida|impropia)|"
        r"ecuacion(?:es)?\s+diferencial(?:es)?|\bedo\b|\bedp\b|transformada\s+de\s+(?:laplace|fourier)|"
        r"autovalores|eigenvalues|serie\s+de\s+taylor|constante(?:s)?\s+fisica(?:s)?|codata|calculo\s+actuarial|verificacion\s+simbolica)\b",
        texto,
    ):
        return {
            "intencion": "computo_simbolico_y_fisica",
            "motor_titular": "or27_wolfram_oracle_mcp",
            "cli_recomendado": "claude",
            "conectores": ["or27-wolfram-oracle", "context7"],
        }
    if re.search(
        r"\b(?:cuopt|nvidia\s+nim|nemotron|bionemo|ruteo\s+vehicular|\bvrp\b|\btsp\b|\bmilp\b|"
        r"investigacion\s+de\s+operaciones|optimizacion\s+logistica|laguna-xs)\b",
        texto,
    ):
        return {
            "intencion": "optimizacion_gpu_y_nim",
            "motor_titular": "or27_nvidia_nim_mcp",
            "cli_recomendado": "claude",
            "conectores": ["or27-nvidia-nim", "context7"],
        }
    if re.search(
        r"\b(?:blender|\bbpy\b|\bbmesh\b|geometry\s+nodes|mantaflow|archviz|impresi[oó]n\s*3d|"
        r"watertight|\.blend\b|\.stl\b|\.3mf\b|hunyuan3d|trellis\s+3d|packshot\s+3d)\b",
        texto,
    ):
        return {
            "intencion": "modelado_y_escenas_blender_3d",
            "motor_titular": "or27_blender_studio_mcp",
            "cli_recomendado": "kimi",
            "conectores": ["or27-blender-studio", "context7"],
        }
    if re.search(
        r"\b(?:memoria\s+epis[oó]dica|sesiones?\s+anteriores?|dead[\s-]*ends?|callej[oó]n(?:es)?\s+sin\s+salida|"
        r"qu[eé]\s+(?:probamos|intentamos|decidimos)\s+antes|\bfunes\b|trayectoria\s+atif|historial\s+epis[oó]dico)\b",
        texto,
    ):
        return {
            "intencion": "memoria_episodica_sesiones",
            "motor_titular": "or27_episodic_memory_mcp",
            "cli_recomendado": "claude",
            "conectores": ["or27-episodic-memory", "context7"],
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
        "conectores": ["tavily_mcp", "native_single_search", "markitdown-mcp"],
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
        tok_tavily = ""
        if "tavily_mcp" in conectores:
            try:
                from . import tavily_integracion

                tok_tavily = tavily_integracion.obtener_credencial_tavily()["api_key"]
            except Exception:
                tok_tavily = ""
            cfg_tv_http: dict = {"type": "http", "url": URL_TAVILY_MCP}
            if tok_tavily:
                cfg_tv_http["headers"] = {"Authorization": f"Bearer {tok_tavily}"}
            else:
                cfg_tv_http["headers"] = {"X-Tavily-Access-Mode": "keyless"}
            servidores_mcp["tavily"] = cfg_tv_http
        if "zread" in conectores:
            servidores_mcp["zread"] = {"type": "http", "url": URL_ZREAD_MCP}
        if "context7" in conectores:
            servidores_mcp["context7"] = {"command": "npx", "args": ["-y", "@upstash/context7-mcp"]}
        if "markitdown-mcp" in conectores:
            servidores_mcp["markitdown-mcp"] = {"command": "markitdown-mcp", "args": []}
        if "or27-public-finance" in conectores:
            servidores_mcp["or27-public-finance"] = {
                "command": sys.executable,
                "args": ["-X", "utf8", "-B", "-m", "app.finanzas_publicas", "--mcp-stdio"],
            }
        if "or27-fred-macro" in conectores:
            servidores_mcp["or27-fred-macro"] = {
                "command": sys.executable,
                "args": ["-X", "utf8", "-B", "-m", "app.fred_integracion", "--mcp-stdio"],
            }
        if "or27-tiingo-market" in conectores:
            servidores_mcp["or27-tiingo-market"] = {
                "command": sys.executable,
                "args": ["-X", "utf8", "-B", "-m", "app.tiingo_integracion", "--mcp-stdio"],
            }
        if "or27-osv-sca" in conectores:
            servidores_mcp["or27-osv-sca"] = {
                "command": sys.executable,
                "args": ["-X", "utf8", "-B", "-m", "app.osv_sca", "--mcp-stdio"],
            }
        if "or27-wolfram-oracle" in conectores:
            servidores_mcp["or27-wolfram-oracle"] = {
                "command": sys.executable,
                "args": ["-X", "utf8", "-B", "-m", "app.wolfram_integracion", "--mcp-stdio"],
            }
        if "or27-nvidia-nim" in conectores:
            servidores_mcp["or27-nvidia-nim"] = {
                "command": sys.executable,
                "args": ["-X", "utf8", "-B", "-m", "app.nvidia_nim_integracion", "--mcp-stdio"],
            }
        if "or27-blender-studio" in conectores:
            servidores_mcp["or27-blender-studio"] = {
                "command": sys.executable,
                "args": ["-X", "utf8", "-B", "-m", "app.blender_estudio", "--mcp-stdio"],
            }
        if "or27-episodic-memory" in conectores:
            servidores_mcp["or27-episodic-memory"] = {
                "command": sys.executable,
                "args": ["-X", "utf8", "-B", "-m", "app.memoria_episodica", "--mcp-stdio"],
            }
        # U-4.6: Montar efectivamente los 8 conectores científicos en servidores_mcp cuando la intención es ciencia_y_sdks
        urls_mcps_cientificos = {
            "openalex": "https://api.openalex.org",
            "arxiv": "https://export.arxiv.org/api/query",
            "semantic-scholar": "https://api.semanticscholar.org/graph/v1",
            "crossref": "https://api.crossref.org/works",
            "pubmed": "https://eutils.ncbi.nlm.nih.gov/entrez/eutils",
            "europepmc": "https://www.ebi.ac.uk/europepmc/webservices/rest",
            "google-scholar": "https://scholar.google.com",
            "core": "https://api.core.ac.uk/v3",
        }
        for srv_sci in MCPS_CIENTIFICOS_8:
            if srv_sci in conectores:
                servidores_mcp[srv_sci] = {
                    "command": sys.executable,
                    "args": ["-X", "utf8", "-B", "-m", "app.empresas_academia", "--mcp-stdio", "--fuente", srv_sci],
                    "env": {"OR27_SCI_SOURCE": srv_sci, "OR27_SCI_ENDPOINT": urls_mcps_cientificos[srv_sci]},
                }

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
            if "tavily" in servidores_mcp:
                lineas.append(f'\n[mcp_servers.tavily]\nurl = "{URL_TAVILY_MCP}"')
                if tok_tavily:
                    lineas.append('bearer_token_env_var = "TAVILY_API_KEY"')
                    env_codex["TAVILY_API_KEY"] = tok_tavily
            for srv_local, mod_py in (
                ("or27-public-finance", "app.finanzas_publicas"),
                ("or27-fred-macro", "app.fred_integracion"),
                ("or27-tiingo-market", "app.tiingo_integracion"),
                ("or27-osv-sca", "app.osv_sca"),
                ("or27-wolfram-oracle", "app.wolfram_integracion"),
                ("or27-nvidia-nim", "app.nvidia_nim_integracion"),
                ("or27-blender-studio", "app.blender_estudio"),
                ("or27-episodic-memory", "app.memoria_episodica"),
            ):
                if srv_local in servidores_mcp:
                    py_esc = sys.executable.replace("\\", "\\\\")
                    lineas.append(
                        f'\n[mcp_servers.{srv_local}]\ncommand = "{py_esc}"\nargs = ["-X", "utf8", "-B", "-m", "{mod_py}", "--mcp-stdio"]'
                    )
            for srv_sci in MCPS_CIENTIFICOS_8:
                if srv_sci in servidores_mcp:
                    py_esc = sys.executable.replace("\\", "\\\\")
                    lineas.append(
                        f'\n[mcp_servers.{srv_sci}]\ncommand = "{py_esc}"\nargs = ["-X", "utf8", "-B", "-m", "app.empresas_academia", "--mcp-stdio", "--fuente", "{srv_sci}"]'
                    )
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
            if "tavily" in servidores_mcp:
                cfg_oc_tv: dict = {"type": "remote", "url": URL_TAVILY_MCP}
                if tok_tavily:
                    cfg_oc_tv["headers"] = {"Authorization": f"Bearer {tok_tavily}"}
                else:
                    cfg_oc_tv["headers"] = {"X-Tavily-Access-Mode": "keyless"}
                mcp_oc["tavily"] = cfg_oc_tv
            for srv_local, mod_py in (
                ("or27-public-finance", "app.finanzas_publicas"),
                ("or27-fred-macro", "app.fred_integracion"),
                ("or27-tiingo-market", "app.tiingo_integracion"),
                ("or27-osv-sca", "app.osv_sca"),
                ("or27-wolfram-oracle", "app.wolfram_integracion"),
                ("or27-nvidia-nim", "app.nvidia_nim_integracion"),
                ("or27-blender-studio", "app.blender_estudio"),
                ("or27-episodic-memory", "app.memoria_episodica"),
            ):
                if srv_local in servidores_mcp:
                    mcp_oc[srv_local] = {
                        "type": "local",
                        "command": [sys.executable, "-X", "utf8", "-B", "-m", mod_py, "--mcp-stdio"],
                    }
            for srv_sci in MCPS_CIENTIFICOS_8:
                if srv_sci in servidores_mcp:
                    mcp_oc[srv_sci] = {
                        "type": "local",
                        "command": [sys.executable, "-X", "utf8", "-B", "-m", "app.empresas_academia", "--mcp-stdio", "--fuente", srv_sci],
                    }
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
            "or27-osv-sca": {
                "command": sys.executable,
                "args": ["-X", "utf8", "-B", "-m", "app.osv_sca", "--mcp-stdio"],
            },
        }
        try:
            from . import neon_integracion

            cred_n = neon_integracion.obtener_credencial_neon()
            servidores_p3["neon-mcp"] = {
                "type": "http",
                "url": URL_NEON_MCP,
                "headers": {"Authorization": f"Bearer {cred_n['api_key']}"},
            }
        except Exception:
            servidores_p3["neon-mcp"] = {"type": "http", "url": URL_NEON_MCP}
        try:
            from . import upstash_integracion

            cred_u = upstash_integracion.obtener_credencial_upstash()
            servidores_p3["upstash-mcp"] = {
                "type": "http",
                "url": URL_UPSTASH_MCP,
                "headers": {"Authorization": f"Bearer {cred_u['email']}:{cred_u['api_key']}"},
            }
        except Exception:
            servidores_p3["upstash-mcp"] = {"type": "http", "url": URL_UPSTASH_MCP}
        arch = base / "mcp_p3_gcp.json"
        arch.write_text(json.dumps({"mcpServers": servidores_p3}, indent=2), encoding="utf-8")
        if cli_norm == "claude":
            flags_p3 = ["--strict-mcp-config", "--mcp-config", str(arch)]
            env_p3: dict[str, str] = {}
        elif cli_norm == "qwen":
            flags_p3 = ["--mcp-config", str(arch), "--allowed-mcp-server-names", ",".join(sorted(servidores_p3))]
            env_p3 = {}
        elif cli_norm == "codex":
            arch_toml = base / "p3_gcp.config.toml"
            py_esc = sys.executable.replace("\\", "\\\\")
            lineas_p3 = [
                "mcp_lazy_stdio_startup = true",
                'sandbox_mode = "read-only"',
                f'\n[mcp_servers.google-developer-knowledge]\nurl = "{URL_GOOGLE_DEV_KNOWLEDGE_MCP}"',
                f'\n[mcp_servers.or27-osv-sca]\ncommand = "{py_esc}"\nargs = ["-X", "utf8", "-B", "-m", "app.osv_sca", "--mcp-stdio"]',
            ]
            arch_toml.write_text("\n".join(lineas_p3) + "\n", encoding="utf-8")
            flags_p3 = ["-c", f"config_file={arch_toml}"]
            env_p3 = {}
        elif cli_norm == "opencode":
            mcp_oc_p3 = {
                "google-developer-knowledge": {"type": "remote", "url": URL_GOOGLE_DEV_KNOWLEDGE_MCP},
                "or27-osv-sca": {
                    "type": "local",
                    "command": [sys.executable, "-X", "utf8", "-B", "-m", "app.osv_sca", "--mcp-stdio"],
                },
            }
            if "headers" in servidores_p3.get("neon-mcp", {}):
                mcp_oc_p3["neon-mcp"] = {"type": "remote", "url": URL_NEON_MCP, "headers": servidores_p3["neon-mcp"]["headers"]}
            if "headers" in servidores_p3.get("upstash-mcp", {}):
                mcp_oc_p3["upstash-mcp"] = {"type": "remote", "url": URL_UPSTASH_MCP, "headers": servidores_p3["upstash-mcp"]["headers"]}
            flags_p3 = []
            env_p3 = {
                "OPENCODE_CONFIG_CONTENT": json.dumps(
                    {"permission": {"*": "deny", "mcp": "allow"}, "mcp": mcp_oc_p3},
                    separators=(",", ":"),
                )
            }
        else:
            flags_p3 = []
            env_p3 = {}
        return {
            "cli": cli_norm,
            "perfil": "P3",
            "conectores_montados": list(servidores_p3),
            "archivos_generados": [str(arch)],
            "flags_extra": flags_p3,
            "env_extra": env_p3,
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
