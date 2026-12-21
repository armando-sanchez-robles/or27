"""Motor FinOps para IA (especificación FOCUS): tarificación desde catálogo versionado externo sin precios fijos en código."""
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import re
import threading
import time

from . import estado as db, eventos
from .almacen import es_postgres

ESCALA_MILLON = 1_000_000
CAMPOS_TARIFA_MODELO = (
    "familia",
    "tier_economico",
    "umbral_contexto_largo_tokens",
    "input_por_1m_usd",
    "input_largo_por_1m_usd",
    "output_por_1m_usd",
    "output_largo_por_1m_usd",
    "cache_read_por_1m_usd",
    "cache_write_por_1m_usd",
    "reasoning_por_1m_usd",
    "imagen_por_unidad_usd",
)
TIERS_VALIDOS = frozenset({"economico", "standard", "frontier"})


class ErrorCatalogoFinOps(ValueError):
    pass


def ruta_catalogo_precios() -> Path:
    personalizada = (os.getenv("OR27_PRECIOS_CATALOGO") or "").strip()
    if personalizada:
        return Path(personalizada)
    return db.ROOT / "inventario" / "precios_modelos.json"


def validar_catalogo_precios(datos: dict) -> dict:
    if not isinstance(datos, dict):
        raise ErrorCatalogoFinOps("El catálogo de precios debe ser un objeto JSON.")
    for requerido in (
        "version_catalogo",
        "fecha_vigencia",
        "moneda",
        "fuente_oficial_url",
        "multiplicadores_region",
        "presupuestos_defecto",
        "estimacion_tokens",
        "infraestructura",
        "familias_respaldo",
        "modelos",
    ):
        if requerido not in datos:
            raise ErrorCatalogoFinOps(f"Falta la sección obligatoria {requerido!r} en precios_modelos.json.")

    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(datos["fecha_vigencia"])):
        raise ErrorCatalogoFinOps("fecha_vigencia debe tener formato ISO YYYY-MM-DD.")
    fuente = str(datos["fuente_oficial_url"])
    if not fuente.startswith("https://"):
        raise ErrorCatalogoFinOps("fuente_oficial_url debe ser una URL HTTPS oficial verificable.")
    if datos["moneda"] != "USD":
        raise ErrorCatalogoFinOps("La moneda base del catálogo FinOps debe ser USD.")

    def _validar_entrada_modelo(nombre: str, item: dict) -> None:
        if not isinstance(item, dict) or not set(CAMPOS_TARIFA_MODELO) <= item.keys():
            faltan = sorted(set(CAMPOS_TARIFA_MODELO) - set(item if isinstance(item, dict) else ()))
            raise ErrorCatalogoFinOps(f"Modelo {nombre!r} incompleto; faltan campos: {faltan}")
        if item["tier_economico"] not in TIERS_VALIDOS:
            raise ErrorCatalogoFinOps(f"Modelo {nombre!r} tiene tier_economico inválido: {item['tier_economico']!r}")
        if int(item["umbral_contexto_largo_tokens"]) < 1:
            raise ErrorCatalogoFinOps(f"Modelo {nombre!r} requiere umbral_contexto_largo_tokens >= 1.")
        for campo_num in CAMPOS_TARIFA_MODELO[3:]:
            val = float(item[campo_num])
            if not math.isfinite(val) or val < 0:
                raise ErrorCatalogoFinOps(f"Tarifa inválida en {nombre}.{campo_num}: {item[campo_num]!r}")

    if not datos["modelos"] or not datos["familias_respaldo"]:
        raise ErrorCatalogoFinOps("El catálogo debe declarar modelos y familias_respaldo no vacíos.")
    for clave, entrada in datos["modelos"].items():
        _validar_entrada_modelo(clave, entrada)
    for fam, entrada in datos["familias_respaldo"].items():
        _validar_entrada_modelo(f"familia:{fam}", entrada)

    for k_inf, v_inf in datos["infraestructura"].items():
        val = float(v_inf)
        if not math.isfinite(val) or val < 0:
            raise ErrorCatalogoFinOps(f"Tarifa de infraestructura inválida en {k_inf!r}.")

    for reg, mult in datos["multiplicadores_region"].items():
        val = float(mult)
        if not math.isfinite(val) or val <= 0:
            raise ErrorCatalogoFinOps(f"Multiplicador regional inválido para {reg!r}.")

    return datos


@lru_cache(maxsize=8)
def _cargar_catalogo_cacheado(ruta_str: str, mtime_ns: int) -> dict:
    texto = Path(ruta_str).read_text(encoding="utf-8")
    return validar_catalogo_precios(json.loads(texto))


def cargar_catalogo_precios(ruta: Path | None = None) -> dict:
    origen = Path(ruta) if ruta is not None else ruta_catalogo_precios()
    stat = origen.stat()
    return _cargar_catalogo_cacheado(str(origen.resolve()), stat.st_mtime_ns)


def _inferir_familia(identificador: str) -> str:
    limpio = identificador.casefold()
    for pref, fam in (
        ("claude", "claude"),
        ("haiku", "claude"),
        ("sonnet", "claude"),
        ("opus", "claude"),
        ("fable", "claude"),
        ("gemini", "gemini"),
        ("imagen", "gemini"),
        ("gpt", "openai"),
        ("codex", "openai"),
        ("qwen", "qwen"),
        ("deepseek", "deepseek"),
        ("glm", "glm"),
        ("zai", "glm"),
        ("kimi", "kimi"),
        ("grok", "grok"),
    ):
        if pref in limpio:
            return fam
    return "gemini"


def resolver_tarifa_modelo(
    modelo: str,
    *,
    familia: str = "",
    catalogo: dict | None = None,
) -> tuple[str, dict]:
    """Resuelve la tarifa aplicable buscando coincidencia exacta, prefijo normalizado o respaldo de familia."""
    cat = catalogo or cargar_catalogo_precios()
    modelos = cat["modelos"]
    respaldos = cat["familias_respaldo"]

    candidato = (modelo or "").strip()
    if ":" in candidato:
        _, _, candidato = candidato.partition(":")
    if "/" in candidato and candidato not in modelos:
        candidato_corto = candidato.rsplit("/", 1)[-1]
    else:
        candidato_corto = candidato

    for clave in (candidato, candidato_corto):
        if clave in modelos:
            return clave, modelos[clave]

    # Variantes con sufijos de esfuerzo (-low, -medium, -high, -xhigh) comparten precio por millón de tokens con su base
    sin_esfuerzo = re.sub(r"-(?:low|medium|high|xhigh|max|ultra)$", "", candidato_corto)
    for suf in ("", "-low"):
        if (sin_esfuerzo + suf) in modelos:
            return sin_esfuerzo + suf, modelos[sin_esfuerzo + suf]

    fam_efectiva = (familia or _inferir_familia(candidato)).casefold()
    if fam_efectiva in respaldos:
        return f"familia:{fam_efectiva}", respaldos[fam_efectiva]
    primera_fam = next(iter(respaldos))
    return f"familia:{primera_fam}", respaldos[primera_fam]


def estimar_tokens_texto(texto: str, *, catalogo: dict | None = None) -> int:
    """Estimador determinista UTF-8 calibrado desde precios_modelos.json cuando un CLI omite usage exacto."""
    if not texto:
        return 0
    cat = catalogo or cargar_catalogo_precios()
    ratio = float(cat["estimacion_tokens"]["bytes_utf8_por_token"])
    total_bytes = len(texto.encode("utf-8"))
    return max(1, int(math.ceil(total_bytes / ratio)))


def calcular_costo_operacion(
    *,
    proveedor_cli: str,
    modelo: str,
    familia: str = "",
    region: str = "global",
    input_tokens: int = 0,
    output_tokens: int = 0,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
    reasoning_tokens: int = 0,
    imagenes_generadas: int = 0,
    vcpu_segundos: float = 0.0,
    gib_segundos: float = 0.0,
    gpu_l4_segundos: float = 0.0,
    colab_ccu: float = 0.0,
    costo_reportado_proveedor_usd: float | None = None,
    cubierto_por_creditos_gcp: bool = True,
    catalogo: dict | None = None,
) -> dict:
    """Calcula la triple contabilidad paralela FOCUS (ListCost API equivalente vs. BilledCost GCP vs. EffectiveCost neto)."""
    cat = catalogo or cargar_catalogo_precios()
    clave_tarifa, tarifa = resolver_tarifa_modelo(modelo, familia=familia, catalogo=cat)

    in_tok = max(0, int(input_tokens))
    out_tok = max(0, int(output_tokens))
    cr_tok = max(0, int(cache_read_tokens))
    cw_tok = max(0, int(cache_write_tokens))
    rs_tok = max(0, int(reasoning_tokens))
    imgs = max(0, int(imagenes_generadas))

    es_contexto_largo = (in_tok + cr_tok + cw_tok) > int(tarifa["umbral_contexto_largo_tokens"])
    tasa_in = float(tarifa["input_largo_por_1m_usd"] if es_contexto_largo else tarifa["input_por_1m_usd"])
    tasa_out = float(tarifa["output_largo_por_1m_usd"] if es_contexto_largo else tarifa["output_por_1m_usd"])
    tasa_cr = float(tarifa["cache_read_por_1m_usd"])
    tasa_cw = float(tarifa["cache_write_por_1m_usd"])
    tasa_rs = float(tarifa["reasoning_por_1m_usd"])
    tasa_img = float(tarifa["imagen_por_unidad_usd"])

    mult_map = cat["multiplicadores_region"]
    mult_reg = float(mult_map.get(region, mult_map.get("global", 1.0)))

    costo_in = (in_tok / ESCALA_MILLON) * tasa_in * mult_reg
    costo_out = (out_tok / ESCALA_MILLON) * tasa_out * mult_reg
    costo_cr = (cr_tok / ESCALA_MILLON) * tasa_cr * mult_reg
    costo_cw = (cw_tok / ESCALA_MILLON) * tasa_cw * mult_reg
    costo_rs = (rs_tok / ESCALA_MILLON) * tasa_rs * mult_reg
    costo_img = imgs * tasa_img

    inf = cat["infraestructura"]
    costo_compute = (
        max(0.0, float(vcpu_segundos)) * float(inf["cloud_run_vcpu_segundo_usd"])
        + max(0.0, float(gib_segundos)) * float(inf["cloud_run_gib_segundo_usd"])
        + max(0.0, float(gpu_l4_segundos)) * float(inf["cloud_run_l4_gpu_segundo_usd"])
        + max(0.0, float(colab_ccu)) * float(inf["colab_ccu_unidad_usd"])
    )

    calculado_lista = costo_in + costo_out + costo_cr + costo_cw + costo_rs + costo_img + costo_compute
    if costo_reportado_proveedor_usd is not None and costo_reportado_proveedor_usd > 0 and calculado_lista == 0.0:
        api_equivalente = float(costo_reportado_proveedor_usd)
    else:
        api_equivalente = calculado_lista

    cli_norm = (proveedor_cli or "").strip().casefold()
    rutas_ultra = {x.casefold() for x in cat.get("rutas_cubiertas_suscripcion_ultra", ())}
    rutas_gcp = {x.casefold() for x in cat.get("rutas_facturadas_gcp_creditos", ())}

    if cli_norm in rutas_ultra:
        gcp_bruto = costo_compute
        desembolso_neto = 0.0
        modalidad_cobertura = "google_ai_ultra_20x"
    elif cli_norm in rutas_gcp:
        gcp_bruto = api_equivalente
        desembolso_neto = 0.0 if cubierto_por_creditos_gcp else gcp_bruto
        modalidad_cobertura = "gcp_creditos_100usd" if cubierto_por_creditos_gcp else "gcp_payg"
    else:
        gcp_bruto = costo_compute
        desembolso_neto = float(costo_reportado_proveedor_usd) if costo_reportado_proveedor_usd is not None else 0.0
        modalidad_cobertura = "cli_externo"

    ahorro_ultra = max(0.0, api_equivalente - desembolso_neto)

    return {
        "api_equivalente_usd": round(api_equivalente, 8),
        "gcp_bruto_usd": round(gcp_bruto, 8),
        "desembolso_neto_usd": round(desembolso_neto, 8),
        "ahorro_ultra_usd": round(ahorro_ultra, 8),
        "modalidad_cobertura": modalidad_cobertura,
        "familia": tarifa["familia"],
        "tier_economico": tarifa["tier_economico"],
        "tarifa_resuelta": clave_tarifa,
        "tramo_contexto": "largo" if es_contexto_largo else "estandar",
        "region": region,
        "multiplicador_region": mult_reg,
        "pricing_version": cat["version_catalogo"],
        "fecha_vigencia": cat["fecha_vigencia"],
        "fuente_oficial_url": cat["fuente_oficial_url"],
        "tokens": {
            "input": in_tok,
            "output": out_tok,
            "cache_read": cr_tok,
            "cache_write": cw_tok,
            "reasoning": rs_tok,
            "total": in_tok + out_tok + cr_tok + cw_tok + rs_tok,
        },
        "desglose_usd": {
            "input": round(costo_in, 8),
            "output": round(costo_out, 8),
            "cache_read": round(costo_cr, 8),
            "cache_write": round(costo_cw, 8),
            "reasoning": round(costo_rs, 8),
            "imagen": round(costo_img, 8),
            "compute": round(costo_compute, 8),
        },
    }


_TABLA_LISTA: set[str] = set()
_TABLA_LOCK = threading.Lock()


def _entero_no_negativo(valor) -> int:
    try:
        return max(0, int(valor or 0))
    except (TypeError, ValueError):
        return 0


def extraer_tokens_dict_uso(uso: dict | None) -> dict:
    """Normaliza contadores de tokens devueltos por distintos proveedores/CLIs (Claude, Gemini, OpenAI, Qwen, Grok)."""
    if not isinstance(uso, dict):
        return {"exacto": False, "input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "reasoning": 0}

    in_tok = _entero_no_negativo(
        uso.get("input_tokens")
        or uso.get("inputTokens")
        or uso.get("prompt_tokens")
        or uso.get("promptTokenCount")
        or uso.get("prompt")
    )
    out_tok = _entero_no_negativo(
        uso.get("output_tokens")
        or uso.get("outputTokens")
        or uso.get("completion_tokens")
        or uso.get("candidatesTokenCount")
        or uso.get("candidates")
    )
    cr_tok = _entero_no_negativo(
        uso.get("cache_read_input_tokens")
        or uso.get("cacheReadInputTokens")
        or uso.get("cached_tokens")
        or uso.get("cachedContentTokenCount")
    )
    cw_tok = _entero_no_negativo(
        uso.get("cache_creation_input_tokens")
        or uso.get("cacheCreationInputTokens")
        or uso.get("cache_write_tokens")
    )
    rs_tok = _entero_no_negativo(
        uso.get("reasoning_tokens")
        or uso.get("reasoningTokens")
        or uso.get("thoughtsTokenCount")
        or (uso.get("output_tokens_details") or {}).get("reasoning_tokens")
    )
    exacto = (in_tok + out_tok + cr_tok + cw_tok + rs_tok) > 0
    return {
        "exacto": exacto,
        "input": in_tok,
        "output": out_tok,
        "cache_read": cr_tok,
        "cache_write": cw_tok,
        "reasoning": rs_tok,
    }


def extraer_tokens_vertex_response(resp) -> dict:
    """Extrae usage_metadata oficial del SDK google-genai sobre Vertex AI."""
    meta = getattr(resp, "usage_metadata", None)
    if meta is None:
        return {"exacto": False, "input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "reasoning": 0}
    in_tok = _entero_no_negativo(getattr(meta, "prompt_token_count", 0))
    out_tok = _entero_no_negativo(getattr(meta, "candidates_token_count", 0))
    cr_tok = _entero_no_negativo(getattr(meta, "cached_content_token_count", 0))
    rs_tok = _entero_no_negativo(getattr(meta, "thoughts_token_count", 0))
    # En Vertex AI prompt_token_count incluye los tokens leídos de caché; descontar cr_tok para no cobrarlos dos veces
    in_no_cache = max(0, in_tok - cr_tok)
    exacto = (in_no_cache + out_tok + cr_tok + rs_tok) > 0
    return {
        "exacto": exacto,
        "input": in_no_cache,
        "output": out_tok,
        "cache_read": cr_tok,
        "cache_write": 0,
        "reasoning": rs_tok,
    }


def asegurar_tabla_finops() -> None:
    clave_db = "postgres" if es_postgres() else f"sqlite:{db.DB}"
    with _TABLA_LOCK:
        if clave_db in _TABLA_LISTA:
            return
        if es_postgres():
            from .almacen import postgres

            with postgres.conexion_pg() as conn:
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS orquestador.cost_ledger (
                        id BIGSERIAL PRIMARY KEY,
                        task_id TEXT NOT NULL,
                        turno INTEGER NOT NULL DEFAULT 1,
                        event_id BIGINT,
                        tenant_id TEXT NOT NULL DEFAULT 'personal',
                        agent_role TEXT NOT NULL,
                        provider TEXT NOT NULL,
                        model TEXT NOT NULL,
                        familia TEXT NOT NULL DEFAULT '',
                        region TEXT NOT NULL DEFAULT 'global',
                        pricing_version TEXT NOT NULL,
                        token_source TEXT NOT NULL DEFAULT 'estimated',
                        input_tokens INTEGER NOT NULL DEFAULT 0,
                        output_tokens INTEGER NOT NULL DEFAULT 0,
                        cache_read_tokens INTEGER NOT NULL DEFAULT 0,
                        cache_write_tokens INTEGER NOT NULL DEFAULT 0,
                        reasoning_tokens INTEGER NOT NULL DEFAULT 0,
                        imagenes INTEGER NOT NULL DEFAULT 0,
                        vcpu_segundos DOUBLE PRECISION NOT NULL DEFAULT 0,
                        gib_segundos DOUBLE PRECISION NOT NULL DEFAULT 0,
                        api_equivalente_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
                        gcp_bruto_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
                        desembolso_neto_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
                        ahorro_ultra_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
                        modalidad_cobertura TEXT NOT NULL DEFAULT '',
                        created DOUBLE PRECISION NOT NULL
                    )"""
                )
                conn.execute("CREATE INDEX IF NOT EXISTS cost_ledger_task_idx ON orquestador.cost_ledger (task_id, id)")
                conn.execute("CREATE INDEX IF NOT EXISTS cost_ledger_created_idx ON orquestador.cost_ledger (created DESC, tenant_id)")
        else:
            db.DB.parent.mkdir(parents=True, exist_ok=True)
            with db.conexion() as conn:
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS cost_ledger (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        task_id TEXT NOT NULL,
                        turno INTEGER NOT NULL DEFAULT 1,
                        event_id INTEGER,
                        tenant_id TEXT NOT NULL DEFAULT 'personal',
                        agent_role TEXT NOT NULL,
                        provider TEXT NOT NULL,
                        model TEXT NOT NULL,
                        familia TEXT NOT NULL DEFAULT '',
                        region TEXT NOT NULL DEFAULT 'global',
                        pricing_version TEXT NOT NULL,
                        token_source TEXT NOT NULL DEFAULT 'estimated',
                        input_tokens INTEGER NOT NULL DEFAULT 0,
                        output_tokens INTEGER NOT NULL DEFAULT 0,
                        cache_read_tokens INTEGER NOT NULL DEFAULT 0,
                        cache_write_tokens INTEGER NOT NULL DEFAULT 0,
                        reasoning_tokens INTEGER NOT NULL DEFAULT 0,
                        imagenes INTEGER NOT NULL DEFAULT 0,
                        vcpu_segundos REAL NOT NULL DEFAULT 0,
                        gib_segundos REAL NOT NULL DEFAULT 0,
                        api_equivalente_usd REAL NOT NULL DEFAULT 0,
                        gcp_bruto_usd REAL NOT NULL DEFAULT 0,
                        desembolso_neto_usd REAL NOT NULL DEFAULT 0,
                        ahorro_ultra_usd REAL NOT NULL DEFAULT 0,
                        modalidad_cobertura TEXT NOT NULL DEFAULT '',
                        created REAL NOT NULL
                    )"""
                )
                conn.execute("CREATE INDEX IF NOT EXISTS cost_ledger_task_idx ON cost_ledger (task_id, id)")
                conn.execute("CREATE INDEX IF NOT EXISTS cost_ledger_created_idx ON cost_ledger (created DESC, tenant_id)")
        _TABLA_LISTA.add(clave_db)


def listar_costos_tarea(task_id: str) -> list[dict]:
    if not task_id:
        return []
    asegurar_tabla_finops()
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            filas = conn.execute(
                "SELECT * FROM orquestador.cost_ledger WHERE task_id = %s ORDER BY id ASC",
                (task_id,),
            ).fetchall()
            return [dict(r) for r in filas]
    with db.conexion() as conn:
        filas = conn.execute(
            "SELECT * FROM cost_ledger WHERE task_id = ? ORDER BY id ASC",
            (task_id,),
        ).fetchall()
        return [dict(r) for r in filas]


def resumen_costo_tarea(task_id: str) -> dict:
    filas = listar_costos_tarea(task_id)
    in_tok = sum(int(f["input_tokens"]) for f in filas)
    out_tok = sum(int(f["output_tokens"]) for f in filas)
    cr_tok = sum(int(f["cache_read_tokens"]) for f in filas)
    cw_tok = sum(int(f["cache_write_tokens"]) for f in filas)
    rs_tok = sum(int(f["reasoning_tokens"]) for f in filas)
    api_eq = round(sum(float(f["api_equivalente_usd"]) for f in filas), 8)
    gcp_bruto = round(sum(float(f["gcp_bruto_usd"]) for f in filas), 8)
    neto = round(sum(float(f["desembolso_neto_usd"]) for f in filas), 8)
    ahorro = round(sum(float(f["ahorro_ultra_usd"]) for f in filas), 8)
    return {
        "task_id": task_id,
        "operaciones": len(filas),
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "cache_read_tokens": cr_tok,
        "cache_write_tokens": cw_tok,
        "reasoning_tokens": rs_tok,
        "total_tokens": in_tok + out_tok + cr_tok + cw_tok + rs_tok,
        "api_equivalente_usd": api_eq,
        "gcp_bruto_usd": gcp_bruto,
        "desembolso_neto_usd": neto,
        "ahorro_ultra_usd": ahorro,
    }


def registrar_uso_y_costo(
    *,
    task_id: str,
    turno: int = 1,
    event_id: int | None = None,
    tenant_id: str = "personal",
    agent_role: str = "orquestador",
    proveedor_cli: str,
    modelo: str,
    familia: str = "",
    region: str = "global",
    token_source: str = "estimated",
    input_tokens: int = 0,
    output_tokens: int = 0,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
    reasoning_tokens: int = 0,
    imagenes_generadas: int = 0,
    vcpu_segundos: float = 0.0,
    gib_segundos: float = 0.0,
    gpu_l4_segundos: float = 0.0,
    colab_ccu: float = 0.0,
    costo_reportado_proveedor_usd: float | None = None,
    emitir_sse: bool = True,
) -> dict:
    """Calcula el costo FOCUS, lo persiste en cost_ledger (append-only) y emite COST_UPDATED en tiempo real."""
    asegurar_tabla_finops()
    calculo = calcular_costo_operacion(
        proveedor_cli=proveedor_cli,
        modelo=modelo,
        familia=familia,
        region=region,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_read_tokens=cache_read_tokens,
        cache_write_tokens=cache_write_tokens,
        reasoning_tokens=reasoning_tokens,
        imagenes_generadas=imagenes_generadas,
        vcpu_segundos=vcpu_segundos,
        gib_segundos=gib_segundos,
        gpu_l4_segundos=gpu_l4_segundos,
        colab_ccu=colab_ccu,
        costo_reportado_proveedor_usd=costo_reportado_proveedor_usd,
    )
    ahora = time.time()
    tenant_limpio = (tenant_id or "personal").strip()[:80] or "personal"
    fuente_tok = token_source if token_source in ("exact", "estimated", "compute") else "estimated"
    parametros = (
        task_id or "sin-tarea",
        int(turno or 1),
        event_id,
        tenant_limpio,
        agent_role,
        proveedor_cli,
        modelo,
        calculo["familia"],
        region,
        calculo["pricing_version"],
        fuente_tok,
        calculo["tokens"]["input"],
        calculo["tokens"]["output"],
        calculo["tokens"]["cache_read"],
        calculo["tokens"]["cache_write"],
        calculo["tokens"]["reasoning"],
        max(0, int(imagenes_generadas)),
        round(max(0.0, float(vcpu_segundos)), 4),
        round(max(0.0, float(gib_segundos)), 4),
        calculo["api_equivalente_usd"],
        calculo["gcp_bruto_usd"],
        calculo["desembolso_neto_usd"],
        calculo["ahorro_ultra_usd"],
        calculo["modalidad_cobertura"],
        ahora,
    )
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            fila = conn.execute(
                """INSERT INTO orquestador.cost_ledger (
                    task_id, turno, event_id, tenant_id, agent_role, provider, model, familia, region,
                    pricing_version, token_source, input_tokens, output_tokens, cache_read_tokens,
                    cache_write_tokens, reasoning_tokens, imagenes, vcpu_segundos, gib_segundos,
                    api_equivalente_usd, gcp_bruto_usd, desembolso_neto_usd, ahorro_ultra_usd,
                    modalidad_cobertura, created
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s
                ) RETURNING id""",
                parametros,
            ).fetchone()
            ledger_id = int(fila["id"])
    else:
        with db.conexion() as conn:
            cur = conn.execute(
                """INSERT INTO cost_ledger (
                    task_id, turno, event_id, tenant_id, agent_role, provider, model, familia, region,
                    pricing_version, token_source, input_tokens, output_tokens, cache_read_tokens,
                    cache_write_tokens, reasoning_tokens, imagenes, vcpu_segundos, gib_segundos,
                    api_equivalente_usd, gcp_bruto_usd, desembolso_neto_usd, ahorro_ultra_usd,
                    modalidad_cobertura, created
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?
                )""",
                parametros,
            )
            ledger_id = int(cur.lastrowid)

    acumulado = resumen_costo_tarea(task_id) if task_id else {}
    registro = {
        "ledger_id": ledger_id,
        "task_id": task_id,
        "turno": int(turno or 1),
        "event_id": event_id,
        "tenant_id": tenant_limpio,
        "agent_role": agent_role,
        "provider": proveedor_cli,
        "model": modelo,
        "token_source": fuente_tok,
        **calculo,
        "acumulado_tarea": acumulado,
        "created": ahora,
    }
    if emitir_sse and task_id:
        eventos.BUS.emitir(
            task_id,
            "COST_UPDATED",
            {
                "ledger_id": ledger_id,
                "agent_role": agent_role,
                "provider": proveedor_cli,
                "model": modelo,
                "token_source": fuente_tok,
                "tokens": calculo["tokens"],
                "api_equivalente_usd": calculo["api_equivalente_usd"],
                "gcp_bruto_usd": calculo["gcp_bruto_usd"],
                "desembolso_neto_usd": calculo["desembolso_neto_usd"],
                "ahorro_ultra_usd": calculo["ahorro_ultra_usd"],
                "acumulado_tarea": acumulado,
            },
            turno=int(turno or 1),
            actor=f"{proveedor_cli}:{modelo}",
        )
    return registro
