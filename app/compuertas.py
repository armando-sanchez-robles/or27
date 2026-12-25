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
)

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

    pii_detectada = [nombre for nombre, rx in PATRONES_PII if rx.search(texto)]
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
        raw = contenido.encode("utf-8") if isinstance(contenido, str) else bytes(contenido)
        total_bytes += len(raw)
        if isinstance(contenido, str):
            for nombre, rx in PATRONES_SECRETOS:
                if rx.search(contenido):
                    senales.append(f"adjunto_sensible:{nombre}")
            from . import seguridad_llm

            escaneo_inj = seguridad_llm.escanear_inyeccion_indirecta(contenido, origen=ruta)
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
                            round(float(esc_l2.get("max_probabilidad_malicioso") or 0.0), 4),
                        )
                    )
        except Exception:
            pass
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
