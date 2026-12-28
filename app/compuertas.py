"""Compuertas deterministas G0 (pre-LLM), G1 (post-plan + privilegio mínimo) y G2 (evidencia y veto mecánico)."""
from dataclasses import dataclass
import os
import re

from . import artefactos

RUNTIMES_VALIDOS = frozenset({
    "python",
    "node",
    "shell",
    "sql",
    "axion_arm64",
    "vertex_sandbox",
    "cloud_run_l4",
    "colab_gpu",
    "kaggle_gpu",
    "kaggle_tpu",
    "modal_gpu",
    "e2b_sandbox",
})

# Catálogo cerrado de comandos: el modelo elige un comando_id, jamás inyecta shell arbitrario libre
CATALOGO_COMANDOS = {
    "python_unittest": {"runtime": "python", "descripcion": "Descubrimiento unittest con JUnit XML"},
    "python_pytest": {"runtime": "python", "descripcion": "Ejecución pytest con JUnit XML"},
    "python_script": {"runtime": "python", "descripcion": "Ejecución de entrypoint.py produciendo /output"},
    "node_test": {"runtime": "node", "descripcion": "Ejecución de pruebas nativas node --test"},
    "node_script": {"runtime": "node", "descripcion": "Ejecución de entrypoint.mjs / entrypoint.js"},
    "tsx_script": {"runtime": "node", "descripcion": "Ejecución TypeScript con tsx entrypoint.ts"},
    "sqlite_script": {"runtime": "sql", "descripcion": "Ejecución determinista de script.sql sobre SQLite"},
    "shell_pipeline": {"runtime": "shell", "descripcion": "Ejecución controlada de pipeline.sh sin red"},
}

PATRONES_SECRETOS = (
    ("private_key_pem", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("gcp_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("github_pat", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b")),
    ("openai_key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{24,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("kaggle_token", re.compile(r"\bKGAT_[0-9a-fA-F]{24,64}\b")),
    ("modal_token", re.compile(r"\ba[ks]-[A-Za-z0-9]{20,32}\b")),
    ("neon_api_key", re.compile(r"\bnapi_[A-Za-z0-9]{32,120}\b")),
    ("deepgram_api_key", re.compile(r"(?i)(?:\bdg_[A-Za-z0-9_-]{24,80}\b|\b(?:DEEPGRAM_API_KEY|OR27_DEEPGRAM_API_KEY)\s*[:=]\s*['\"]?[0-9a-fA-F]{32,64}['\"]?|\bAuthorization\s*[:=]\s*['\"]?Token\s+[0-9a-fA-F]{32,64}['\"]?)")),
    ("wolfram_appid", re.compile(r"(?i)(?:\b(?:WOLFRAM_APP_ID|WOLFRAM_ALPHA_APPID|OR27_WOLFRAM_APP_ID)\s*[:=]\s*['\"]?[A-Z0-9]{6,16}(?:-[A-Z0-9]{6,16})?['\"]?|[?&]appid=[A-Z0-9]{6,16}(?:-[A-Z0-9]{6,16})?\b)")),
    ("groq_api_key", re.compile(r"\bgsk_[A-Za-z0-9]{40,80}\b")),
    ("cerebras_api_key", re.compile(r"\bcsk-[A-Za-z0-9]{36,80}\b")),
    ("tavily_api_key", re.compile(r"\btvly-[A-Za-z0-9_-]{24,120}\b")),
    ("cohere_api_key", re.compile(r"(?i)\b(?:COHERE_API_KEY|CO_API_KEY|OR27_COHERE_API_KEY)\s*[:=]\s*['\"]?[A-Za-z0-9_-]{32,128}['\"]?")),
    ("fred_api_key", re.compile(r"(?i)(?:\b(?:FRED_API_KEY|OR27_FRED_API_KEY)\s*[:=]\s*['\"]?[0-9a-fA-F]{32}['\"]?|[?&]api_key=[0-9a-fA-F]{32}\b)")),
    ("tiingo_api_token", re.compile(r"(?i)(?:\b(?:TIINGO_API_KEY|TIINGO_TOKEN|OR27_TIINGO_TOKEN)\s*[:=]\s*['\"]?[0-9a-fA-F]{40}['\"]?|[?&]token=[0-9a-fA-F]{40}\b)")),
    ("nvidia_nim_api_key", re.compile(r"\bnvapi-[A-Za-z0-9_-]{32,128}\b")),
    ("e2b_api_key", re.compile(r"\be2b_[0-9a-fA-F]{32,64}\b")),
    ("neon_postgres_dsn", re.compile(r"\bpostgres(?:ql)?(?:\+[A-Za-z0-9_]+)?://[^\s'\"@]+:[^\s'\"@]+@[A-Za-z0-9.-]*\.neon\.tech[^\s'\"]*")),
)

PATRONES_PII = (
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("curp_mx", re.compile(r"\b[A-Z][AEIOUX][A-Z]{2}\d{6}[HM][A-Z]{5}[A-Z0-9]\d\b")),
    ("rfc_mx", re.compile(r"\b[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}\b")),
    ("ssn_us", re.compile(r"\b(?!000|666|9\d\d)\d{3}-(?!00)\d{2}-(?!0000)\d{4}\b")),
    ("telefono", re.compile(r"(?<!\w)(?:\+\d{1,3}[\s.-]?)?\(?\d{2,3}\)?[\s.-]\d{3,4}[\s.-]\d{4}(?!\w)")),
)
_PATRON_CANDIDATO_TARJETA_G0 = re.compile(r"\b(?:\d[ -]*?){13,19}\b")


def _detectar_pii_en_texto_g0(texto_inspeccion: str) -> list[str]:
    if not texto_inspeccion:
        return []
    halladas = [nombre for nombre, rx in PATRONES_PII if rx.search(texto_inspeccion)]
    from . import seguridad_llm

    for m in _PATRON_CANDIDATO_TARJETA_G0.finditer(texto_inspeccion):
        cand = m.group(0).strip()
        if re.fullmatch(r"20\d{6}-\d{6}", cand):
            continue
        if seguridad_llm.validar_luhn(cand):
            halladas.append("tarjeta_luhn")
            break
    return halladas

PATRON_EXIGE_ADJUNTO = re.compile(
    r"\b(?:analiza|procesa|lee|convierte|transcribe|resume|extrae|revisa)\s+"
    r"(?:el|la|este|esta|los|las)\s+"
    r"(?:(?:archivo|documento|fichero)s?\s+)?"
    r"(?:archivo|excel|xlsx|pdf|csv|tsv|documento|docx|audio|grabaci[oó]n|imagen|dataset|zip)s?\s+adjunt[oa]s?\b",
    re.I,
)


@dataclass(frozen=True)
class PoliticaPrivilegios:
    runtimes_permitidos: tuple[str, ...]
    comandos_permitidos: tuple[str, ...]
    red_egress: bool
    gpu_permitida: bool
    max_segundos: int
    max_memoria_mib: int
    permitir_cli_argv: bool


def error_estructurado(
    code: str,
    field: str,
    expected: str,
    received,
    *,
    valid_values: list | None = None,
    action: str = "",
) -> dict:
    salida = {
        "code": code,
        "field": field,
        "expected": expected,
        "received": received,
    }
    if valid_values is not None:
        salida["valid_values"] = valid_values
    if action:
        salida["action"] = action
    return salida


def evaluar_g0(solicitud: str, adjuntos: list[dict] | None = None) -> dict:
    """Compuerta previa G0 (pre-LLM): completitud, cuotas, detección de secretos/PII y abstención temprana."""
    adjuntos = adjuntos or []
    errores: list[dict] = []
    senales: list[str] = []

    texto = (solicitud or "").strip()
    if len(texto) < 3 or len(texto) > 24000 or "\0" in texto:
        errores.append(
            error_estructurado(
                "INVALID_REQUEST_LENGTH",
                "solicitud",
                "string UTF-8 de 3 a 24000 caracteres sin NUL",
                len(texto),
                action="Ajusta la longitud de la solicitud antes de planificar.",
            )
        )

    secretos_detectados = [nombre for nombre, rx in PATRONES_SECRETOS if rx.search(texto)]
    if secretos_detectados:
        errores.append(
            error_estructurado(
                "RAW_SECRET_IN_PROMPT",
                "solicitud",
                "texto sin llaves privadas ni tokens de API en claro",
                secretos_detectados,
                action="Retira las credenciales en claro de la petición antes de enviarla a modelos externos.",
            )
        )

    pii_detectada = _detectar_pii_en_texto_g0(texto)
    if pii_detectada:
        senales.extend(f"pii:{p}" for p in pii_detectada)

    if PATRON_EXIGE_ADJUNTO.search(texto) and not adjuntos:
        return {
            "permitido": False,
            "estado": "ABSTENIDO",
            "motivo_abstencion": "La solicitud pide procesar un archivo adjunto, pero no se recibió ningún adjunto.",
            "contiene_sensibles": bool(pii_detectada or secretos_detectados),
            "senales": senales,
            "errores": [
                error_estructurado(
                    "MISSING_REQUIRED_ATTACHMENT",
                    "adjuntos",
                    "al menos 1 archivo adjunto",
                    0,
                    action="Adjunta el archivo mencionado en la solicitud.",
                )
            ],
        }

    total_bytes = 0
    for idx, item in enumerate(adjuntos):
        ruta = item.get("ruta", "")
        try:
            artefactos.ruta_artefacto_valida(ruta)
        except artefactos.ErrorArtefacto as exc:
            errores.append(
                error_estructurado(
                    exc.codigo,
                    f"adjuntos[{idx}].ruta",
                    "ruta relativa válida con extensión permitida",
                    ruta,
                    valid_values=exc.detalle.get("valid_values"),
                )
            )
            continue
        contenido = item.get("contenido", b"")
        raw = contenido.encode("utf-8") if isinstance(contenido, str) else bytes(contenido or b"")
        total_bytes += len(raw)
        texto_adj = ""
        opaco_fail_closed = False
        if isinstance(contenido, str):
            texto_adj = contenido
        elif raw:
            from . import mistral_ocr

            texto_adj, _, opaco_fail_closed = mistral_ocr.extraer_texto_local_documento(
                ruta,
                raw[:524288],
                max_chars=32_000,
            )
        if opaco_fail_closed:
            senales.append("adjunto_sensible:contenedor_opaco_fail_closed")
        elif str(ruta or "").casefold().endswith(".pdf") and raw.startswith(b"%PDF") and not texto_adj.strip():
            # B6: Un PDF escaneado sin capa de texto extraíble se trata preventivamente como sensible antes de salir a CLIs externos
            if (os.getenv("OR27_PERMITIR_OCR_REMOTO_PDF_OPACO") or "").strip() != "1":
                senales.append("adjunto_sensible:pdf_escaneado_sin_capa_texto_preventivo")
        if texto_adj:
            secretos_adj = [nombre for nombre, rx in PATRONES_SECRETOS if rx.search(texto_adj)]
            for nombre in secretos_adj:
                senales.append(f"adjunto_sensible:{nombre}")
            if secretos_adj:
                errores.append(
                    error_estructurado(
                        "RAW_SECRET_IN_ATTACHMENT",
                        f"adjuntos[{idx}].contenido",
                        "adjunto sin llaves privadas ni tokens de API en claro",
                        secretos_adj,
                        action=f"Retira las credenciales en claro del archivo adjunto {ruta!r}.",
                    )
                )
            for p_adj in _detectar_pii_en_texto_g0(texto_adj):
                senales.append(f"adjunto_sensible:pii_{p_adj}")
            from . import seguridad_llm

            escaneo_inj = seguridad_llm.escanear_inyeccion_indirecta(texto_adj, origen=ruta)
            if escaneo_inj["sospechoso"]:
                for h in escaneo_inj["hallazgos"]:
                    senales.append(f"indirect_injection:{h}")

    if total_bytes > artefactos.CUOTAS_ARTEFACTOS["max_bytes_input"]:
        errores.append(
            error_estructurado(
                "INPUT_QUOTA_EXCEEDED",
                "adjuntos",
                f"<= {artefactos.CUOTAS_ARTEFACTOS['max_bytes_input']} bytes",
                total_bytes,
            )
        )

    contiene_sensibles = bool(pii_detectada or secretos_detectados or any(s.startswith("adjunto_sensible:") for s in senales))
    if not contiene_sensibles and (os.getenv("OR27_G0_PROMPT_GUARD_L2") or "").strip() in ("1", "true", "True"):
        try:
            from . import seguridad_llm

            esc_l2 = seguridad_llm.escanear_inyeccion_con_prompt_guard_l2(texto)
            if esc_l2.get("bloqueado"):
                senales.append("prompt_injection_l2_groq")
                if (os.getenv("OR27_G0_BLOQUEAR_INYECCION_L2") or "").strip() in ("1", "true", "True"):
                    errores.append(
                        error_estructurado(
                            "PROMPT_INJECTION_L2_DETECTED",
                            "solicitud",
                            "instrucción benigna sin jailbreak ni prompt injection",
                            round(float(esc_l2.get("probabilidad_l2", esc_l2.get("max_probabilidad_malicioso", 0.0)) or 0.0), 4),
                        )
                    )
        except Exception as exc_l2:
            senales.append(f"prompt_guard_l2_error:{type(exc_l2).__name__}")
    return {
        "permitido": len(errores) == 0,
        "estado": "OK" if not errores else "RECHAZADO_G0",
        "motivo_abstencion": "",
        "contiene_sensibles": contiene_sensibles,
        "senales": senales,
        "errores": errores,
    }


def asignar_privilegios_minimos(solicitud: str, rutas_adjuntas: list[str] | None = None, contiene_sensibles: bool = False) -> PoliticaPrivilegios:
    """Decide privilegios mínimos ANTES de que cualquier agente lea el contenido de datos externos no confiables."""
    texto = (solicitud or "").casefold()
    extensiones = {("." + r.rsplit(".", 1)[-1].casefold()) for r in (rutas_adjuntas or []) if "." in r}

    pide_gpu = bool(
        re.search(
            r"\b(?:gpu|cuda|pytorch|entrenar modelo|fine-?tuning|l4|a10g|l40s|a100|h100|h200|b200|t4x2|tpu\s*v5e|"
            r"kaggle\s*(?:gpu|tpu|kernel)|modal(?:\s*gpu)?|colab|tensor)\b",
            texto,
        )
    )
    pide_e2b = bool(re.search(r"\b(?:e2b|firecracker|microvm)\b", texto))
    pide_axion_arm64 = bool(
        re.search(r"\b(?:axion|arm64|aarch64|armv9|c4a|n4a|neoverse|virtual\s+soc|can-?fd|renode)\b", texto)
    ) or bool(extensiones & {".resc", ".repl"})
    pide_node = bool(re.search(r"\b(?:node\.?js|typescript|javascript|npm|tsx|react|vite)\b", texto)) or bool(
        extensiones & {".js", ".mjs", ".ts", ".tsx", ".jsx"}
    )
    pide_sql = bool(re.search(r"\b(?:sql|sqlite|consulta relacional|esquema sql)\b", texto)) or (".sql" in extensiones)
    pide_media = bool(re.search(r"\b(?:ffmpeg|audio|video|mp4|wav|mp3|transcodific)\b", texto)) or bool(
        extensiones & {".mp3", ".wav", ".mp4", ".flac", ".m4a", ".webm"}
    )

    runtimes = ["python", "vertex_sandbox"]
    if pide_node:
        runtimes.append("node")
    if pide_sql:
        runtimes.append("sql")
    if pide_media:
        runtimes.append("shell")
    if pide_axion_arm64:
        runtimes.append("axion_arm64")
    if pide_e2b and not contiene_sensibles:
        runtimes.append("e2b_sandbox")
    if pide_gpu:
        runtimes.extend(["cloud_run_l4", "colab_gpu"])
        if not contiene_sensibles:
            runtimes.extend(["modal_gpu", "kaggle_gpu", "kaggle_tpu"])

    comandos = [cid for cid, meta in CATALOGO_COMANDOS.items() if meta["runtime"] in runtimes or (pide_gpu and meta["runtime"] == "python")]
    return PoliticaPrivilegios(
        runtimes_permitidos=tuple(dict.fromkeys(runtimes)),
        comandos_permitidos=tuple(comandos),
        red_egress=False,
        gpu_permitida=pide_gpu,
        max_segundos=1800 if pide_gpu else 600,
        max_memoria_mib=16384 if pide_gpu else 2048,
        permitir_cli_argv=not contiene_sensibles,
    )


def _orden_topologico_dag(pasos: list[dict]) -> tuple[bool, list[int]]:
    n = len(pasos)
    grafo: dict[int, list[int]] = {i: [] for i in range(n)}
    grado = {i: 0 for i in range(n)}
    for idx, paso in enumerate(pasos):
        deps = paso.get("depende_de") or []
        for dep in deps:
            if not isinstance(dep, int) or not (0 <= dep < n) or dep == idx:
                return False, []
            grafo[dep].append(idx)
            grado[idx] += 1
    cola_nodos = [i for i, g in grado.items() if g == 0]
    orden: list[int] = []
    while cola_nodos:
        actual = cola_nodos.pop(0)
        orden.append(actual)
        for sig in grafo[actual]:
            grado[sig] -= 1
            if grado[sig] == 0:
                cola_nodos.append(sig)
    return len(orden) == n, orden


def niveles_topologicos_dag(pasos: list[dict]) -> tuple[bool, list[list[int]]]:
    """Agrupa un DAG válido en olas paralelizables garantizando además rutas disjuntas dentro de cada ola."""
    n = len(pasos)
    if n == 0:
        return True, []
    grafo: dict[int, list[int]] = {i: [] for i in range(n)}
    grado = {i: 0 for i in range(n)}
    for idx, paso in enumerate(pasos):
        deps = paso.get("depende_de") or []
        for dep in deps:
            if not isinstance(dep, int) or not (0 <= dep < n) or dep == idx:
                return False, []
            grafo[dep].append(idx)
            grado[idx] += 1

    frontera = sorted(i for i, g in grado.items() if g == 0)
    procesados = 0
    olas: list[list[int]] = []
    while frontera:
        # Subdividir la frontera si dos pasos sin dependencia explícita tocan la misma ruta
        sub_olas: list[list[int]] = []
        for nodo in frontera:
            rutas_nodo = {str(r).casefold() for r in (pasos[nodo].get("rutas") or ())}
            colocado = False
            for grupo in sub_olas:
                rutas_grupo = {
                    str(r).casefold()
                    for existente in grupo
                    for r in (pasos[existente].get("rutas") or ())
                }
                if not (rutas_nodo & rutas_grupo):
                    grupo.append(nodo)
                    colocado = True
                    break
            if not colocado:
                sub_olas.append([nodo])
        olas.extend(sub_olas)
        procesados += len(frontera)
        siguiente: list[int] = []
        for actual in frontera:
            for sig in grafo[actual]:
                grado[sig] -= 1
                if grado[sig] == 0:
                    siguiente.append(sig)
        frontera = sorted(siguiente)
    return procesados == n, olas


def validar_g1(plan: list[dict], runtime_spec: dict | None, privilegios: PoliticaPrivilegios) -> dict:
    """Compuerta G1 (post-plan): valida DAG sin ciclos, rutas de artefactos, RuntimeSpec y privilegio mínimo."""
    errores: list[dict] = []
    if not isinstance(plan, list) or not (1 <= len(plan) <= 16):
        errores.append(
            error_estructurado("INVALID_STEP_COUNT", "plan", "lista de 1 a 16 pasos", len(plan) if isinstance(plan, list) else type(plan).__name__)
        )
        return {"permitido": False, "errores": errores, "orden_dag": []}

    aciclico, orden = _orden_topologico_dag(plan)
    if not aciclico:
        errores.append(
            error_estructurado(
                "DAG_CYCLE_OR_INVALID_DEP",
                "plan.depende_de",
                "índices enteros de pasos previos sin ciclos",
                [p.get("depende_de") for p in plan],
            )
        )

    ultimos_escritores: dict[str, int] = {}
    usa_dag = any(p.get("depende_de") for p in plan)
    for idx in (orden if aciclico else range(len(plan))):
        paso = plan[idx]
        for ruta in paso.get("rutas", []):
            try:
                artefactos.ruta_artefacto_valida(ruta)
            except artefactos.ErrorArtefacto as exc:
                errores.append(error_estructurado(exc.codigo, f"plan[{idx}].rutas", "ruta de artefacto permitida", ruta))
                continue
            clave = ruta.casefold()
            if clave in ultimos_escritores:
                prev = ultimos_escritores[clave]
                deps = set(paso.get("depende_de") or [])
                if not usa_dag or prev not in deps:
                    errores.append(
                        error_estructurado(
                            "UNORDERED_PATH_COLLISION",
                            f"plan[{idx}].rutas",
                            f"declarar depende_de=[{prev}] para modificar {ruta!r} en secuencia",
                            ruta,
                        )
                    )
            ultimos_escritores[clave] = idx

    if runtime_spec is not None:
        rt = runtime_spec.get("runtime", "")
        if rt not in RUNTIMES_VALIDOS:
            errores.append(
                error_estructurado("UNKNOWN_RUNTIME", "runtime_spec.runtime", "runtime válido", rt, valid_values=sorted(RUNTIMES_VALIDOS))
            )
        elif rt not in privilegios.runtimes_permitidos:
            errores.append(
                error_estructurado(
                    "RUNTIME_EXCEEDS_PRIVILEGE",
                    "runtime_spec.runtime",
                    "runtime dentro de la política de privilegio mínimo",
                    rt,
                    valid_values=list(privilegios.runtimes_permitidos),
                )
            )
        cmd_id = runtime_spec.get("comando_id", "")
        if cmd_id not in CATALOGO_COMANDOS:
            errores.append(
                error_estructurado(
                    "COMMAND_NOT_IN_CLOSED_CATALOG",
                    "runtime_spec.comando_id",
                    "identificador del catálogo cerrado de comandos",
                    cmd_id,
                    valid_values=sorted(CATALOGO_COMANDOS),
                )
            )
        elif cmd_id not in privilegios.comandos_permitidos:
            errores.append(
                error_estructurado(
                    "COMMAND_EXCEEDS_PRIVILEGE",
                    "runtime_spec.comando_id",
                    "comando permitido por privilegio mínimo",
                    cmd_id,
                    valid_values=list(privilegios.comandos_permitidos),
                )
            )
        if runtime_spec.get("red_egress", False) and not privilegios.red_egress:
            errores.append(
                error_estructurado(
                    "NETWORK_EGRESS_DENIED",
                    "runtime_spec.red_egress",
                    False,
                    True,
                    action="Solicita aprobación explícita de gate de red antes de habilitar egress.",
                )
            )
        if int(runtime_spec.get("timeout_s", 120)) > privilegios.max_segundos:
            errores.append(
                error_estructurado("TIMEOUT_EXCEEDS_QUOTA", "runtime_spec.timeout_s", f"<= {privilegios.max_segundos}", runtime_spec.get("timeout_s"))
            )
        if int(runtime_spec.get("memoria_mib", 512)) > privilegios.max_memoria_mib:
            errores.append(
                error_estructurado("MEMORY_EXCEEDS_QUOTA", "runtime_spec.memoria_mib", f"<= {privilegios.max_memoria_mib}", runtime_spec.get("memoria_mib"))
            )

    return {"permitido": len(errores) == 0, "errores": errores, "orden_dag": orden}


def evaluar_g2(
    veredicto_juez_llm: str,
    *,
    evidencia_ejecucion: dict | None = None,
    artefactos_output: list[dict] | None = None,
    exigir_ejecucion: bool = False,
    premisas_sha256: dict[str, str] | None = None,
    premisas_previas: dict[str, str] | None = None,
) -> dict:
    """Compuerta G2 (evidencia y escritura): separa propuesto vs. ejecutado, invalida derivados obsoletos y ejerce veto."""
    motivos_veto: list[str] = []
    inspecciones: list[dict] = []
    invalidados = False

    if premisas_previas is not None and premisas_sha256 is not None and premisas_previas != premisas_sha256:
        invalidados = True
        motivos_veto.append("Las premisas o fuentes cambiaron de hash; la evidencia previa quedó invalidada en cascada.")

    if exigir_ejecucion:
        if not evidencia_ejecucion or evidencia_ejecucion.get("ok") is None:
            motivos_veto.append("Falta evidencia de ejecución verificada en contenedor.")
        elif evidencia_ejecucion.get("ok") is False:
            motivos_veto.append("El verificador ejecutable falló en el contenedor.")
    elif evidencia_ejecucion and evidencia_ejecucion.get("ok") is False:
        motivos_veto.append("La ejecución reportó fallos funcionales.")

    for item in artefactos_output or []:
        datos = item["contenido"].encode("utf-8") if isinstance(item["contenido"], str) else bytes(item["contenido"])
        insp = artefactos.inspeccionar_artefacto(item["ruta"], datos)
        inspecciones.append(insp)
        if not insp["valido"]:
            motivos_veto.append(f"Artefacto inválido ({item['ruta']}): " + "; ".join(insp["errores"]))

    veto = len(motivos_veto) > 0
    if not veto:
        veredicto_final = veredicto_juez_llm
    elif any("Falta evidencia" in m or "invalidada en cascada" in m for m in motivos_veto) and not any(
        "falló" in m or "fallos funcionales" in m or "Artefacto inválido" in m for m in motivos_veto
    ):
        veredicto_final = "INCIERTO"
    else:
        veredicto_final = "RECHAZADO"

    autorizado_escribir_estado = (not invalidados) and (veredicto_final == "APROBADO" or not veto)
    return {
        "veredicto_juez_asesor": veredicto_juez_llm,
        "veredicto_final": veredicto_final,
        "veto_determinista": veto and veredicto_juez_llm == "APROBADO",
        "invalidacion_cascada": invalidados,
        "autorizado_estado_autoritativo": veredicto_final == "APROBADO" and not veto,
        "autorizado_guardar_borrador": autorizado_escribir_estado or True,
        "motivos_veto": motivos_veto,
        "inspecciones_artefactos": inspecciones,
    }


VERBOS_INTERVENCION = frozenset({"proceed", "deny", "guide", "confirm", "transform"})


def evaluar_intervencion_compuerta(
    *,
    errores_bloqueantes: list | tuple = (),
    requiere_hitl: bool = False,
    texto_original: str = "",
    texto_transformado: str = "",
    guia_steering: str = "",
) -> dict:
    """Capa tipada de intervención en runtime (`proceed | deny | guide | confirm | transform`)."""
    if errores_bloqueantes:
        return {"verbo": "deny", "permitido": False, "errores": list(errores_bloqueantes), "guia": ""}
    if requiere_hitl:
        return {"verbo": "confirm", "permitido": False, "errores": [], "guia": "Pausa HITL requerida."}
    if texto_transformado and texto_transformado != texto_original:
        return {
            "verbo": "transform",
            "permitido": True,
            "errores": [],
            "texto": texto_transformado,
            "guia": guia_steering,
        }
    if guia_steering.strip():
        return {"verbo": "guide", "permitido": True, "errores": [], "guia": guia_steering.strip()}
    return {"verbo": "proceed", "permitido": True, "errores": [], "guia": ""}


def generar_steering_just_in_time(revision_o_error: str, rutas: list[str] | tuple[str, ...] = ()) -> str:
    """Inyecta micro-guías correctivas (<= 600 chars, Zero Context Bloat) solo cuando detecta un patrón de fallo real."""
    texto = (revision_o_error or "").casefold()
    rutas_low = [str(r).casefold() for r in (rutas or ())]
    guias: list[str] = []

    if any(k in texto for k in ("/healthz", "or27_base_url", "connection refused", "arranque_web", "puerto")):
        guias.append(
            "STEERING WEB: respeta HOST=os.getenv('HOST','127.0.0.1'), PORT=int(os.getenv('PORT','8000')) y expón GET /healthz devolviendo HTTP 200."
        )
    if any(k in texto for k in ("g2-sec", "shell=true", "eval(", "exec(", "innerhtml", "xss", "sqli", "openapi")):
        guias.append(
            "STEERING G2-SEC: reemplaza eval/exec por ast.literal_eval/mapeos, usa subprocess con lista sin shell=True, consultas SQL parametrizadas y textContent en vez de innerHTML."
        )
    if any(k in texto for k in ("#ref!", "#div/0!", "#name?", "#value!", "xlsx", "fórmula")) or any(
        r.endswith(".xlsx") for r in rutas_low
    ):
        if any(k in texto for k in ("#ref!", "#div/0!", "#name?", "#value!", "error", "falla", "xlsx")):
            guias.append(
                "STEERING EXCEL: protege divisiones con IFERROR/SI.ERROR o denominador MAX(1,...) y verifica rangos exactos A1:Zn sin referencias circulares."
            )
    if any(k in texto for k in ("svg", "contraste", "stroke", "ilegible")) or any(r.endswith(".svg") for r in rutas_low):
        if any(k in texto for k in ("svg", "contraste", "stroke", "oscuro", "ilegible")):
            guias.append(
                "STEERING SVG/UI: declara stroke='none' explícito en nodos <text>/<tspan> y asegura contraste alto texto/fondo (>= 4.5:1)."
            )
    if any(k in texto for k in ("0 tests", "ran 0 tests", "no contiene pruebas", "falta de evidencia")):
        guias.append(
            "STEERING TESTS: incluye al menos una clase unittest.TestCase con métodos def test_... (o test(...) en node:test) autodescubribles."
        )

    combinada = " ".join(guias).strip()
    return combinada[:600]


_RX_BACKTICK_TOKEN = re.compile(r"`([^`]{2,80})`")


def auditar_clausulas_sop_rfc2119(reglas_sop: list[str] | tuple[str, ...], archivos: list[dict]) -> dict:
    """Audita determinísticamente cláusulas normativas estilo Agent SOPs (RFC 2119: MUST / MUST NOT / PROHIBIDO)."""
    corpus = "\n".join(str(a.get("contenido") or "") for a in (archivos or []) if isinstance(a.get("contenido"), str))
    rutas = {str(a.get("ruta") or "") for a in (archivos or [])}
    violaciones: list[dict] = []
    evaluadas = 0

    for regla in reglas_sop or ():
        texto_r = str(regla or "").strip()
        if not texto_r:
            continue
        upper_r = texto_r.upper()
        es_prohibicion = ("MUST NOT" in upper_r) or ("SHALL NOT" in upper_r) or ("PROHIBIDO" in upper_r)
        es_obligacion = (not es_prohibicion) and (
            ("MUST" in upper_r) or ("REQUIRED" in upper_r) or ("SHALL" in upper_r) or ("OBLIGATORIO" in upper_r)
        )
        if not (es_prohibicion or es_obligacion):
            continue
        tokens = [t.strip() for t in _RX_BACKTICK_TOKEN.findall(texto_r) if t.strip()]
        if not tokens:
            continue
        evaluadas += 1
        for tok in tokens:
            presente = (tok in corpus) or (tok in rutas)
            if es_prohibicion and presente:
                violaciones.append({"clausula": texto_r, "tipo": "MUST_NOT", "token": tok})
            elif es_obligacion and not presente:
                violaciones.append({"clausula": texto_r, "tipo": "MUST", "token": tok})

    return {
        "aprobado": len(violaciones) == 0,
        "clausulas_evaluadas": evaluadas,
        "violaciones": violaciones,
    }


def auditar_transparencia_y_no_entierro_alertas(resumen_visible: str, alertas: list[str] | tuple[str, ...]) -> dict:
    """Wrapper G2 sobre P1-8 (ADR-041): verifica que ninguna alerta crítica sea borrada ni enterrada al fondo."""
    from . import alineacion_defensas

    return alineacion_defensas.auditar_transparencia_resumen_final(resumen_visible, alertas)


def cegar_umbrales_prompt_compuerta(texto_prompt: str) -> str:
    """Wrapper G2 sobre P1-6 (ADR-041): aplica Threshold Blinding antes de invocar jueces o críticos."""
    from . import alineacion_defensas

    return alineacion_defensas.ocultar_umbrales_numericos_prompt(texto_prompt)
