"""Motor FinOps para IA (especificación FOCUS): tarificación desde catálogo versionado externo sin precios fijos en código."""
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import re

from . import estado as db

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
