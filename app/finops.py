"""Motor FinOps para IA (especificación FOCUS): tarificación desde catálogo versionado externo sin precios fijos en código."""
from collections import defaultdict
import csv
from datetime import datetime, timezone
from functools import lru_cache
import base64
import io
import json
import logging
import math
import os
from pathlib import Path
import re
import threading
import time

from . import estado as db, eventos
from .almacen import es_postgres

ESCALA_MILLON = 1_000_000
MODALIDAD_SIN_PRECIO = "cli_externo"
MODOS_FINOPS_VALIDOS = frozenset({"simulacion_paralela", "aplicacion_activa"})
MODO_FINOPS_PREDETERMINADO = "simulacion_paralela"
ORDEN_TIER_ECONOMICO = {"economico": 0, "standard": 1, "frontier": 2}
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
    """Valida el catálogo de precios y falla con `ErrorCatalogoFinOps` si algo no cuadra.

    Vigencia y fuente de cada tarifa: se exigen **por familia** en
    `metadatos_familias` (un proveedor publica todos sus modelos en la misma
    página y los cambia a la vez). Un modelo puede declarar las suyas y
    entonces prevalecen; `calcular_costo_operacion` informa en
    `origen_vigencia` de cuál de los tres niveles salieron (modelo, familia o
    catálogo). Las secciones de cuotas, infraestructura, suscripciones y
    presupuestos las llevan en `metadatos_secciones`.
    """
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

    pres = datos["presupuestos_defecto"]
    if not isinstance(pres, dict) or pres.get("modo_predeterminado") != MODO_FINOPS_PREDETERMINADO:
        # Invariante de OR27: el catálogo nunca puede arrancar limitando Ultra.
        # `aplicacion_activa` se elige por tarea, por clave o por entorno; no aquí.
        raise ErrorCatalogoFinOps(
            f"presupuestos_defecto.modo_predeterminado debe ser {MODO_FINOPS_PREDETERMINADO!r}; "
            "aplicacion_activa es opt-in y no puede ser el modo por defecto del catálogo."
        )
    for campo_pres in (
        "umbral_alerta_temprana_ratio",
        "umbral_degradacion_modelo_ratio",
        "umbral_tope_duro_ratio",
        "tarea_max_api_usd",
        "diario_proyecto_max_api_usd",
        "mensual_global_max_api_usd",
        "creditos_mensuales_gcp_usd",
    ):
        val = float(pres.get(campo_pres, -1))
        if not math.isfinite(val) or val <= 0:
            raise ErrorCatalogoFinOps(f"presupuestos_defecto.{campo_pres} debe ser > 0.")

    # U-3.2 + I15-3.1 (C2): Validar obligatoriamente metadatos por sección, por familia y tipo de cambio MXN->USD
    fx_meta = datos.get("tipo_cambio_referencial")
    if not isinstance(fx_meta, dict):
        raise ErrorCatalogoFinOps("Falta la sección obligatoria 'tipo_cambio_referencial' con vigencia y fuente oficial.")
    tc_val = float(fx_meta.get("mxn_por_usd", 0))
    if not math.isfinite(tc_val) or tc_val <= 0.0:
        raise ErrorCatalogoFinOps("tipo_cambio_referencial.mxn_por_usd debe ser > 0.")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(fx_meta.get("fecha_vigencia") or "")):
        raise ErrorCatalogoFinOps("tipo_cambio_referencial.fecha_vigencia inválido.")
    if not str(fx_meta.get("fuente_oficial_url") or "").startswith("https://"):
        raise ErrorCatalogoFinOps("tipo_cambio_referencial.fuente_oficial_url debe ser HTTPS.")

    meta_fam = datos.get("metadatos_familias")
    if not isinstance(meta_fam, dict) or not meta_fam:
        raise ErrorCatalogoFinOps("Falta la sección obligatoria 'metadatos_familias' con fecha_vigencia y fuente_oficial_url por familia.")
    familias_usadas = {str(v["familia"]) for v in datos["familias_respaldo"].values()} | {
        str(v["familia"]) for v in datos["modelos"].values()
    }
    for fam_k in sorted(familias_usadas):
        info_f = meta_fam.get(fam_k)
        if not isinstance(info_f, dict):
            raise ErrorCatalogoFinOps(f"Faltan metadatos_familias para la familia {fam_k!r}.")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(info_f.get("fecha_vigencia") or "")):
            raise ErrorCatalogoFinOps(f"metadatos_familias.{fam_k}.fecha_vigencia inválido.")
        if not str(info_f.get("fuente_oficial_url") or "").startswith("https://"):
            raise ErrorCatalogoFinOps(f"metadatos_familias.{fam_k}.fuente_oficial_url debe ser HTTPS.")

    secciones_cuotas = (
        "bolsas_creditos_api",
        "cuotas_modal",
        "cuotas_neon",
        "cuotas_upstash",
        "cuotas_deepgram",
        "cuotas_wolfram",
        "cuotas_groq",
        "cuotas_cerebras",
        "cuotas_tavily",
        "cuotas_cohere",
        "cuotas_fred",
        "cuotas_tiingo",
        "cuotas_nvidia_nim",
        "cuotas_e2b",
        "cuotas_lyria",
        "cuotas_axion_arm64",
        "cuotas_kaggle",
        "guardas_cuota",
        "conectores_cero_cuenta_fase1",
        "gobierno_claves_defecto",
        "conciliacion_focus",
    )
    meta_sec = datos.get("metadatos_secciones")
    if not isinstance(meta_sec, dict):
        raise ErrorCatalogoFinOps("Falta la sección obligatoria 'metadatos_secciones'.")
    for sec in secciones_cuotas:
        if sec in datos:
            info_m = meta_sec.get(sec)
            if not isinstance(info_m, dict):
                raise ErrorCatalogoFinOps(f"Faltan metadatos_secciones para {sec!r}.")
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(info_m.get("fecha_vigencia") or "")):
                raise ErrorCatalogoFinOps(f"metadatos_secciones.{sec}.fecha_vigencia inválido.")
            if not str(info_m.get("fuente_oficial_url") or "").startswith("https://"):
                raise ErrorCatalogoFinOps(f"metadatos_secciones.{sec}.fuente_oficial_url debe ser HTTPS.")
    # I16-4.3 (F7): estas tres secciones llevan precios, importes o umbrales y
    # antes no tenían vigencia ni fuente propias. Las que salen de una tarifa
    # pública citan su URL; las que son una decisión o una declaración propia
    # (lo que se paga por una suscripción, los umbrales de presupuesto) citan
    # `fuente_interna`, porque no existe una página oficial que las respalde.
    for sec in ("infraestructura", "suscripciones_planas", "presupuestos_defecto"):
        if sec not in datos:
            continue
        info_m = meta_sec.get(sec)
        if not isinstance(info_m, dict):
            raise ErrorCatalogoFinOps(f"Faltan metadatos_secciones para {sec!r}.")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(info_m.get("fecha_vigencia") or "")):
            raise ErrorCatalogoFinOps(f"metadatos_secciones.{sec}.fecha_vigencia inválido.")
        tiene_url = str(info_m.get("fuente_oficial_url") or "").startswith("https://")
        tiene_interna = bool(str(info_m.get("fuente_interna") or "").strip())
        if not (tiene_url or tiene_interna):
            raise ErrorCatalogoFinOps(
                f"metadatos_secciones.{sec} requiere fuente_oficial_url (HTTPS) o fuente_interna."
            )
    for sub in datos.get("suscripciones_planas") or ():
        if isinstance(sub, dict) and "activa" in sub and not isinstance(sub["activa"], bool):
            raise ErrorCatalogoFinOps(f"suscripciones_planas[{sub.get('id')!r}].activa debe ser true o false.")

    for sec in secciones_cuotas:
        bloque = datos.get(sec)
        if bloque is None:
            continue
        if not isinstance(bloque, dict) or not bloque:
            raise ErrorCatalogoFinOps(f"La sección {sec!r} debe ser un objeto JSON no vacío.")
        for k_c, v_c in bloque.items():
            if isinstance(v_c, bool) or isinstance(v_c, (str, list)):
                continue
            val_c = float(v_c)
            if not math.isfinite(val_c) or val_c < 0.0:
                raise ErrorCatalogoFinOps(f"Valor numérico inválido en {sec}.{k_c}: {v_c!r}")

    return datos


def valor_catalogo(seccion: str, campo: str, *, catalogo: dict | None = None):
    """Lee un parámetro de precios/cuotas directamente desde precios_modelos.json (cero literales fijos en Python)."""
    cat = catalogo or cargar_catalogo_precios()
    bloque = cat.get(seccion)
    if not isinstance(bloque, dict) or campo not in bloque:
        raise ErrorCatalogoFinOps(f"Parámetro {seccion}.{campo} ausente en precios_modelos.json.")
    return bloque[campo]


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
        ("lyria", "gemini"),
        ("gpt", "openai"),
        ("codex", "openai"),
        ("qwen", "qwen"),
        ("deepseek", "deepseek"),
        ("glm", "glm"),
        ("zai", "glm"),
        ("kimi", "kimi"),
        ("minimax", "minimax"),
        ("hailuo", "minimax"),
        ("speech-", "minimax"),
        ("music-", "minimax"),
        ("grok", "grok"),
        ("mistral", "mistral"),
        ("codebuddy", "codebuddy"),
    ):
        if pref in limpio:
            return fam
    return "desconocida"


def resolver_tarifa_modelo(
    modelo: str,
    *,
    familia: str = "",
    catalogo: dict | None = None,
) -> tuple[str, dict]:
    """Resuelve la tarifa aplicable buscando coincidencia exacta, prefijo normalizado o respaldo explícito (sin caer a gemini en silencio)."""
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

    # Variantes con sufijos de esfuerzo (-low, -medium, -high, -xhigh, -build) comparten precio por millón de tokens con su base
    sin_esfuerzo = re.sub(r"-(?:low|medium|high|xhigh|max|ultra|build)$", "", candidato_corto)
    for suf in ("", "-low"):
        if (sin_esfuerzo + suf) in modelos:
            return sin_esfuerzo + suf, modelos[sin_esfuerzo + suf]

    fam_efectiva = (familia or _inferir_familia(candidato)).casefold()
    if fam_efectiva in respaldos:
        return f"familia:{fam_efectiva}", respaldos[fam_efectiva]
    if "desconocida" in respaldos:
        return "familia:desconocida", respaldos["desconocida"]
    raise ErrorCatalogoFinOps(f"No existe tarifa ni respaldo 'desconocida' para el modelo {modelo!r}.")


def estimar_tokens_texto(texto: str, *, catalogo: dict | None = None) -> int:
    """Estimador determinista UTF-8 calibrado desde precios_modelos.json cuando un CLI omite usage exacto."""
    if not texto:
        return 0
    cat = catalogo or cargar_catalogo_precios()
    ratio = float(cat["estimacion_tokens"]["bytes_utf8_por_token"])
    total_bytes = len(texto.encode("utf-8"))
    return max(1, int(math.ceil(total_bytes / ratio)))


def resolver_suscripcion_plana(proveedor_cli: str, modelo: str, *, catalogo: dict | None = None) -> str:
    """Resuelve la modalidad de cobertura de las 9 suscripciones planas según (proveedor_cli, prefijo_modelo)."""
    cat = catalogo or cargar_catalogo_precios()
    cli_norm = (proveedor_cli or "").strip().casefold()
    mod_norm = (modelo or "").strip().casefold()
    for item in cat.get("suscripciones_planas") or ():
        if not isinstance(item, dict):
            continue
        if str(item.get("cli") or "").strip().casefold() != cli_norm:
            continue
        pref = str(item.get("prefijo_modelo") or "").strip().casefold()
        if not pref or mod_norm.startswith(pref):
            return str(item.get("id") or "")
    rutas_ultra = {x.casefold() for x in cat.get("rutas_cubiertas_suscripcion_ultra", ())}
    if cli_norm in rutas_ultra:
        return "google_ai_ultra_20x"
    return ""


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
    credito_restante_bolsa_usd: float | None = None,
    vibe_tiene_suscripcion: bool | None = None,
    es_batch: bool = False,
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
    mult_reg = float(mult_map[region] if region in mult_map else mult_map["global"])
    factor_batch = float(valor_catalogo("bolsas_creditos_api", "descuento_batch_api_ratio", catalogo=cat)) if es_batch else 1.0

    costo_in = (in_tok / ESCALA_MILLON) * tasa_in * mult_reg * factor_batch
    costo_out = (out_tok / ESCALA_MILLON) * tasa_out * mult_reg * factor_batch
    costo_cr = (cr_tok / ESCALA_MILLON) * tasa_cr * mult_reg * factor_batch
    costo_cw = (cw_tok / ESCALA_MILLON) * tasa_cw * mult_reg * factor_batch
    costo_rs = (rs_tok / ESCALA_MILLON) * tasa_rs * mult_reg * factor_batch
    costo_img = imgs * tasa_img

    inf = cat["infraestructura"]
    cli_norm = (proveedor_cli or "").strip().casefold()
    rutas_gcp = {x.casefold() for x in cat.get("rutas_facturadas_gcp_creditos", ())}
    # C3: Solo imputar cómputo Cloud Run/Colab cuando el proveedor pertenece realmente a GCP (nunca en E2B/Modal externos)
    if cli_norm == "e2b-sandbox":
        costo_compute = 0.0
    else:
        costo_compute = (
            max(0.0, float(vcpu_segundos)) * float(inf["cloud_run_vcpu_segundo_usd"])
            + max(0.0, float(gib_segundos)) * float(inf["cloud_run_gib_segundo_usd"])
            + max(0.0, float(gpu_l4_segundos)) * float(inf["cloud_run_l4_gpu_segundo_usd"])
            + max(0.0, float(colab_ccu)) * float(inf["colab_ccu_unidad_usd"])
        )

    calculado_lista = costo_in + costo_out + costo_cr + costo_cw + costo_rs + costo_img + costo_compute
    if cli_norm in ("kaggle-ai-models", "kaggle-compute", "modal-compute", "deepgram-api", "e2b-sandbox", "gemini-api", "vertex") and costo_reportado_proveedor_usd is not None and costo_reportado_proveedor_usd > 0:
        api_equivalente = max(calculado_lista, float(costo_reportado_proveedor_usd))
    elif costo_reportado_proveedor_usd is not None and costo_reportado_proveedor_usd > 0 and calculado_lista == 0.0:
        api_equivalente = float(costo_reportado_proveedor_usd)
    else:
        api_equivalente = calculado_lista
    suscripcion_plana = resolver_suscripcion_plana(proveedor_cli, modelo, catalogo=cat)

    # U-3.6: Mistral Vibe autenticado por API key sin suscripción pagada (has_paid_vibe_entitlement=False) NO es $0 plano
    if suscripcion_plana == "mistral_vibe":
        if vibe_tiene_suscripcion is None:
            usa_api_key_payg = not estado_suscripcion_vibe(catalogo=cat)["has_paid_vibe_entitlement"]
        else:
            usa_api_key_payg = not bool(vibe_tiene_suscripcion)
        if usa_api_key_payg:
            suscripcion_plana = ""

    def _aplicar_bolsa_creditos(monto_usd: float, nombre_bolsa: str, nombre_exhausta: str) -> tuple[float, str]:
        if credito_restante_bolsa_usd is None:
            return 0.0, nombre_bolsa
        rem = max(0.0, float(credito_restante_bolsa_usd))
        excedente = max(0.0, float(monto_usd) - rem)
        return excedente, (nombre_bolsa if excedente == 0.0 else nombre_exhausta)

    if suscripcion_plana:
        # ADR-015 Regla 6: Las suscripciones planas verificadas jamás suman total_cost_usd de lista a desembolso_neto_usd
        gcp_bruto = costo_compute
        desembolso_neto = 0.0
        modalidad_cobertura = suscripcion_plana
    elif cli_norm == "vibe":
        gcp_bruto = costo_compute
        desembolso_neto = api_equivalente
        modalidad_cobertura = "mistral_api_key_payg"
    elif cli_norm in rutas_gcp:
        gcp_bruto = api_equivalente
        if not cubierto_por_creditos_gcp:
            desembolso_neto = gcp_bruto
            modalidad_cobertura = "gcp_payg"
        else:
            desembolso_neto, modalidad_cobertura = _aplicar_bolsa_creditos(gcp_bruto, "gcp_creditos_100usd", "gcp_payg_excedente")
    elif cli_norm == "anthropic-api":
        gcp_bruto = costo_compute
        etiqueta = "anthropic_api_creditos_100usd_batch" if es_batch else "anthropic_api_creditos_100usd"
        desembolso_neto, modalidad_cobertura = _aplicar_bolsa_creditos(api_equivalente, etiqueta, "anthropic_api_payg_excedente")
    elif cli_norm == "openai-api":
        gcp_bruto = costo_compute
        etiqueta = "openai_api_creditos_200usd_batch" if es_batch else "openai_api_creditos_200usd"
        desembolso_neto, modalidad_cobertura = _aplicar_bolsa_creditos(api_equivalente, etiqueta, "openai_api_payg_excedente")
    elif cli_norm == "kaggle-ai-models":
        gcp_bruto = costo_compute
        desembolso_neto, modalidad_cobertura = _aplicar_bolsa_creditos(api_equivalente, "kaggle_ai_models_100usd", "kaggle_ai_models_excedente")
    elif cli_norm == "kaggle-compute":
        gcp_bruto = costo_compute
        desembolso_neto = 0.0
        modalidad_cobertura = "kaggle_computo_gratuito"
    elif cli_norm == "modal-compute":
        gcp_bruto = costo_compute
        desembolso_neto, modalidad_cobertura = _aplicar_bolsa_creditos(api_equivalente, "modal_starter_30usd", "modal_payg_excedente")
    elif cli_norm == "deepgram-api":
        gcp_bruto = costo_compute
        desembolso_neto, modalidad_cobertura = _aplicar_bolsa_creditos(api_equivalente, "deepgram_creditos_200usd", "deepgram_payg_excedente")
    elif cli_norm == "wolfram-alpha":
        gcp_bruto = costo_compute
        desembolso_neto = 0.0
        modalidad_cobertura = "wolfram_alpha_free_2000_mes"
    elif cli_norm == "groq-lpu":
        gcp_bruto = costo_compute
        desembolso_neto = 0.0
        modalidad_cobertura = "groq_lpu_free_sin_tarjeta"
    elif cli_norm == "cerebras-cs3":
        gcp_bruto = costo_compute
        desembolso_neto = 0.0
        modalidad_cobertura = "cerebras_cs3_free_1m_dia"
    elif cli_norm == "tavily-search":
        gcp_bruto = costo_compute
        desembolso_neto = 0.0
        modalidad_cobertura = "tavily_researcher_free_1000_mes"
    elif cli_norm == "cohere-rerank":
        gcp_bruto = costo_compute
        desembolso_neto = 0.0
        modalidad_cobertura = "cohere_trial_free_1000_mes"
    elif cli_norm == "fred-macro":
        gcp_bruto = costo_compute
        desembolso_neto = 0.0
        modalidad_cobertura = "fred_stlouisfed_free_sin_tarjeta"
    elif cli_norm == "tiingo-market":
        gcp_bruto = costo_compute
        desembolso_neto = 0.0
        modalidad_cobertura = "tiingo_starter_free_sin_tarjeta"
    elif cli_norm == "nvidia-nim":
        gcp_bruto = costo_compute
        desembolso_neto = 0.0
        modalidad_cobertura = "nvidia_nim_developer_free_40rpm"
    elif cli_norm in ("upstash-redis", "upstash-qstash"):
        gcp_bruto = costo_compute
        desembolso_neto = 0.0
        modalidad_cobertura = "upstash_free_sin_tarjeta"
    elif cli_norm == "e2b-sandbox":
        gcp_bruto = 0.0
        desembolso_neto, modalidad_cobertura = _aplicar_bolsa_creditos(api_equivalente, "e2b_hobby_creditos_100usd", "e2b_payg_excedente")
    elif cli_norm == "gemini-api":
        gcp_bruto = costo_compute
        desembolso_neto = float(costo_reportado_proveedor_usd) if costo_reportado_proveedor_usd is not None else api_equivalente
        modalidad_cobertura = "gemini_developer_api_paid_tier"
    else:
        gcp_bruto = costo_compute
        desembolso_neto = float(costo_reportado_proveedor_usd) if costo_reportado_proveedor_usd is not None else 0.0
        modalidad_cobertura = MODALIDAD_SIN_PRECIO

    # Un proveedor que el catálogo no conoce no tiene plan que lo cubra: su
    # desembolso de 0 significa "no se sabe", no "salió gratis". No aporta ahorro.
    sin_precio = modalidad_cobertura == MODALIDAD_SIN_PRECIO
    ahorro_ultra = 0.0 if sin_precio else max(0.0, api_equivalente - desembolso_neto)

    meta_fam = (cat.get("metadatos_familias") or {}).get(tarifa["familia"]) or {}
    return {
        "api_equivalente_usd": round(api_equivalente, 8),
        "gcp_bruto_usd": round(gcp_bruto, 8),
        "desembolso_neto_usd": round(desembolso_neto, 8),
        "ahorro_ultra_usd": round(ahorro_ultra, 8),
        "modalidad_cobertura": modalidad_cobertura,
        "sin_precio": sin_precio,
        "familia": tarifa["familia"],
        "tier_economico": tarifa["tier_economico"],
        "tarifa_resuelta": clave_tarifa,
        "tramo_contexto": "largo" if es_contexto_largo else "estandar",
        "region": region,
        "multiplicador_region": mult_reg,
        "pricing_version": cat["version_catalogo"],
        "fecha_vigencia": str(tarifa.get("fecha_vigencia") or meta_fam.get("fecha_vigencia") or cat["fecha_vigencia"]),
        "fuente_oficial_url": str(tarifa.get("fuente_oficial_url") or meta_fam.get("fuente_oficial_url") or cat["fuente_oficial_url"]),
        "origen_vigencia": "modelo" if tarifa.get("fecha_vigencia") else ("familia" if meta_fam.get("fecha_vigencia") else "catalogo"),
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
    """Normaliza contadores de tokens devueltos por proveedores/CLIs (Claude, Gemini, OpenAI, Qwen, Grok) sin doble cobro."""
    if not isinstance(uso, dict):
        return {"exacto": False, "input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "reasoning": 0}

    cache_sub = uso.get("cache") if isinstance(uso.get("cache"), dict) else {}
    cache_creation_sub = uso.get("cache_creation") if isinstance(uso.get("cache_creation"), dict) else {}
    prompt_details = uso.get("prompt_tokens_details") if isinstance(uso.get("prompt_tokens_details"), dict) else {}
    input_details = uso.get("input_tokens_details") if isinstance(uso.get("input_tokens_details"), dict) else {}
    comp_details = uso.get("completion_tokens_details") if isinstance(uso.get("completion_tokens_details"), dict) else {}
    out_details = uso.get("output_tokens_details") if isinstance(uso.get("output_tokens_details"), dict) else {}

    in_raw = _entero_no_negativo(
        uso.get("input_tokens")
        or uso.get("inputTokens")
        or uso.get("prompt_tokens")
        or uso.get("promptTokenCount")
        or uso.get("prompt")
        or uso.get("input")
    )
    out_raw = _entero_no_negativo(
        uso.get("output_tokens")
        or uso.get("outputTokens")
        or uso.get("completion_tokens")
        or uso.get("candidatesTokenCount")
        or uso.get("candidates")
        or uso.get("output")
    )

    # Anthropic reporta cache_read_input_tokens separado de input_tokens; OpenAI/Grok/Qwen/Gemini lo anidan dentro del total
    cr_separado = _entero_no_negativo(
        uso.get("cache_read_input_tokens")
        or uso.get("cacheReadInputTokens")
        or cache_sub.get("read")
    )
    cr_incluido = _entero_no_negativo(
        prompt_details.get("cached_tokens")
        or input_details.get("cached_tokens")
        or uso.get("cached_input_tokens")
        or uso.get("cachedTokens")
        or uso.get("cached_tokens")
        or uso.get("cachedContentTokenCount")
    )
    if cr_separado > 0:
        cr_tok = cr_separado
        in_tok = in_raw
    else:
        cr_tok = cr_incluido
        in_tok = max(0, in_raw - cr_incluido)

    cw_base = _entero_no_negativo(
        uso.get("cache_creation_input_tokens")
        or uso.get("cacheCreationInputTokens")
        or uso.get("cache_write_tokens")
        or cache_sub.get("write")
    )
    cw_1h = _entero_no_negativo(
        uso.get("cacheCreationEphemeral1hInputTokens")
        or uso.get("cache_creation_ephemeral_1h_input_tokens")
        or cache_creation_sub.get("ephemeral_1h_input_tokens")
    )
    cw_5m = _entero_no_negativo(cache_creation_sub.get("ephemeral_5m_input_tokens"))
    cw_tok = cw_base if cw_base >= (cw_1h + cw_5m) and cw_base > 0 else (cw_base + cw_1h + cw_5m)

    rs_separado = _entero_no_negativo(
        uso.get("reasoning_tokens")
        or uso.get("reasoningTokens")
        or uso.get("thoughtsTokenCount")
        or uso.get("reasoning")
    )
    # C3: En OpenAI Responses / Codex CLI `reasoning_output_tokens` ya viene incluido dentro de `output_tokens`
    rs_incluido = _entero_no_negativo(
        comp_details.get("reasoning_tokens")
        or out_details.get("reasoning_tokens")
        or uso.get("reasoning_output_tokens")
    )
    if rs_separado > 0 and rs_incluido == 0:
        rs_tok = rs_separado
        out_tok = out_raw
    else:
        rs_tok = rs_incluido if rs_incluido > 0 else rs_separado
        out_tok = max(0, out_raw - rs_incluido)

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
                if not postgres.tablas_existen_pg("orquestador.cost_ledger", conn=conn):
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


def _credito_restante_bolsa_proveedor(proveedor_cli: str, *, ahora_ts: float, catalogo: dict) -> float | None:
    """Consulta vía SQL SUM directo el remanente de crédito de una bolsa antes de insertar en cost_ledger (U-3.5 / U-3.6)."""
    prov = (proveedor_cli or "").strip().casefold()
    bolsas = catalogo.get("bolsas_creditos_api") if isinstance(catalogo.get("bolsas_creditos_api"), dict) else {}
    rutas_gcp = {x.casefold() for x in catalogo.get("rutas_facturadas_gcp_creditos", ())}
    mapa_bolsa = {
        "anthropic-api": ("anthropic_api_creditos_mensuales_usd", inicio_mes_utc_ts(ahora_ts), False),
        "openai-api": ("openai_api_creditos_mensuales_usd", inicio_mes_utc_ts(ahora_ts), False),
        "kaggle-ai-models": ("kaggle_ai_models_mensual_usd", inicio_mes_utc_ts(ahora_ts), False),
        "modal-compute": ("modal_starter_creditos_mensuales_usd", inicio_mes_utc_ts(ahora_ts), False),
        "deepgram-api": ("deepgram_creditos_sin_caducidad_usd", 0.0, False),
        "e2b-sandbox": ("e2b_hobby_creditos_unicos_usd", 0.0, False),
    }
    if prov in rutas_gcp:
        credito_total = float(bolsas["gcp_creditos_mensuales_usd"])
        usado = _sumar_columna_ledger_sql(
            columna="gcp_bruto_usd",
            desde_ts=inicio_mes_utc_ts(ahora_ts),
            hasta_ts=ahora_ts + 60,
            prefijo_cobertura="gcp_",
        )
        return max(0.0, credito_total - usado)
    if prov not in mapa_bolsa:
        return None
    campo_cred, desde_v, _ = mapa_bolsa[prov]
    credito_total = float(bolsas[campo_cred])
    usado = _sumar_columna_ledger_sql(
        columna="api_equivalente_usd",
        desde_ts=desde_v,
        hasta_ts=ahora_ts + 60,
        proveedor=prov,
    )
    return max(0.0, credito_total - usado)


def _sumar_columna_ledger_sql(
    *,
    columna: str = "api_equivalente_usd",
    desde_ts: float = 0.0,
    hasta_ts: float | None = None,
    proveedor: str = "",
    modalidad_cobertura: str = "",
    prefijo_cobertura: str = "",
) -> float:
    """Ejecuta SUM(...) directo en SQL sin LIMIT 5000 (U-3.5)."""
    columnas_validas = {
        "api_equivalente_usd",
        "gcp_bruto_usd",
        "desembolso_neto_usd",
        "ahorro_ultra_usd",
        "imagenes",
        "operaciones_count",
    }
    if columna not in columnas_validas:
        raise ValueError(f"Columna no permitida en agregación SQL FinOps: {columna!r}")
    asegurar_tabla_finops()
    fin = float(hasta_ts) if hasta_ts is not None else (time.time() + 60)
    expr = "COUNT(*)" if columna == "operaciones_count" else f"COALESCE(SUM({columna}), 0)"
    filtros = ["created >= {p}", "created <= {p}"]
    params: list = [float(desde_ts), fin]
    if proveedor:
        filtros.append("LOWER(provider) = {p}")
        params.append(proveedor.strip().casefold())
    if modalidad_cobertura:
        filtros.append("modalidad_cobertura = {p}")
        params.append(modalidad_cobertura.strip())
    if prefijo_cobertura:
        filtros.append("modalidad_cobertura LIKE {p}")
        params.append(prefijo_cobertura.strip() + "%")
    where_tpl = " AND ".join(filtros)
    if es_postgres():
        from .almacen import postgres

        sql = f"SELECT {expr} AS val FROM orquestador.cost_ledger WHERE " + where_tpl.format(p="%s")
        with postgres.conexion_pg() as conn:
            fila = conn.execute(sql, tuple(params)).fetchone()
            return float((fila or {}).get("val") or 0.0)
    sql = f"SELECT {expr} AS val FROM cost_ledger WHERE " + where_tpl.format(p="?")
    with db.conexion() as conn:
        fila = conn.execute(sql, tuple(params)).fetchone()
        return float(fila["val"] or 0.0)


def conteo_ledger_proveedor_periodo(*, proveedor: str, desde_ts: float, hasta_ts: float | None = None, sumar_unidades_imagenes: bool = False) -> int:
    """Cuenta operaciones o unidades persistidas en cost_ledger para conectores sin estado volátil en RAM (U-3.5)."""
    col = "imagenes" if sumar_unidades_imagenes else "operaciones_count"
    return int(round(_sumar_columna_ledger_sql(columna=col, desde_ts=desde_ts, hasta_ts=hasta_ts, proveedor=proveedor)))


_RESERVAS_TABLA_LISTA: set[str] = set()
_RESERVA_CUOTA_LOCK = threading.Lock()


def asegurar_tabla_reservas_cuota() -> None:
    clave_db = "postgres" if es_postgres() else f"sqlite:{db.DB}"
    with _TABLA_LOCK:
        if clave_db in _RESERVAS_TABLA_LISTA:
            return
        if es_postgres():
            from .almacen import postgres

            with postgres.conexion_pg() as conn:
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS orquestador.connector_quota_reservations (
                        id TEXT PRIMARY KEY,
                        provider TEXT NOT NULL,
                        metric TEXT NOT NULL,
                        model_scope TEXT NOT NULL DEFAULT '',
                        units DOUBLE PRECISION NOT NULL,
                        status TEXT NOT NULL DEFAULT 'reserved',
                        expires_at DOUBLE PRECISION NOT NULL,
                        created DOUBLE PRECISION NOT NULL
                    )"""
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS connector_quota_res_idx ON orquestador.connector_quota_reservations (provider, metric, status, expires_at)"
                )
        else:
            db.DB.parent.mkdir(parents=True, exist_ok=True)
            with db.conexion() as conn:
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS connector_quota_reservations (
                        id TEXT PRIMARY KEY,
                        provider TEXT NOT NULL,
                        metric TEXT NOT NULL,
                        model_scope TEXT NOT NULL DEFAULT '',
                        units REAL NOT NULL,
                        status TEXT NOT NULL DEFAULT 'reserved',
                        expires_at REAL NOT NULL,
                        created REAL NOT NULL
                    )"""
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS connector_quota_res_idx ON connector_quota_reservations (provider, metric, status, expires_at)"
                )
        _RESERVAS_TABLA_LISTA.add(clave_db)


def _alcance_reserva(modelo_contiene: str, modelos_excluir: tuple[str, ...], modelo_prefijo: str) -> str:
    """Etiqueta que separa las reservas de un mismo proveedor según qué modelos cuentan."""
    if modelo_prefijo:
        return ("^" + modelo_prefijo).strip().casefold()
    return (modelo_contiene or ("!" + ",".join(modelos_excluir) if modelos_excluir else "")).strip().casefold()


def _expr_metrica_cuota_sql(metrica: str) -> str:
    mapa = {
        "operaciones_count": "COUNT(*)",
        "api_equivalente_usd": "COALESCE(SUM(api_equivalente_usd), 0)",
        "input_tokens": "COALESCE(SUM(CASE WHEN input_tokens > 0 THEN input_tokens ELSE 1 END), 0)",
        "total_tokens_activos": "COALESCE(SUM(input_tokens + output_tokens + reasoning_tokens), 0)",
        "imagenes": "COALESCE(SUM(imagenes), 0)",
    }
    if metrica not in mapa:
        raise ValueError(f"Métrica de cuota SQL desconocida: {metrica!r}")
    return mapa[metrica]


def _construir_where_cuota_sql(
    *,
    proveedor: str,
    desde_ts: float,
    hasta_ts: float,
    modelo_contiene: str = "",
    modelos_excluir: tuple[str, ...] = (),
    modelo_prefijo: str = "",
    cualquier_proveedor: bool = False,
    ph: str = "?",
) -> tuple[str, tuple]:
    clauses = [f"created >= {ph}", f"created <= {ph}"]
    params: list = [float(desde_ts), float(hasta_ts)]
    if not cualquier_proveedor:
        clauses.append(f"LOWER(provider) = {ph}")
        params.append(proveedor.strip().casefold())
    if modelo_prefijo:
        clauses.append(f"LOWER(model) LIKE {ph}")
        params.append(f"{modelo_prefijo.strip().casefold()}%")
    if modelo_contiene:
        clauses.append(f"LOWER(model) LIKE {ph}")
        params.append(f"%{modelo_contiene.strip().casefold()}%")
    for excl in modelos_excluir or ():
        if excl.strip():
            clauses.append(f"LOWER(model) NOT LIKE {ph}")
            params.append(f"%{excl.strip().casefold()}%")
    return " AND ".join(clauses), tuple(params)


def consultar_uso_conector_sql(
    proveedor: str,
    *,
    tope_preventivo: float,
    metrica: str = "operaciones_count",
    desde_ts: float = 0.0,
    hasta_ts: float | None = None,
    modelo_contiene: str = "",
    modelos_excluir: tuple[str, ...] = (),
    modelo_prefijo: str = "",
    cualquier_proveedor: bool = False,
) -> dict:
    """Consulta uso directo en SQL (incluyendo reservas activas) con semántica estricta FAIL-CLOSED (C4)."""
    prov = (proveedor or "").strip().casefold()
    tope = float(tope_preventivo)
    expr = _expr_metrica_cuota_sql(metrica)
    ahora = time.time()
    fin = float(hasta_ts) if hasta_ts is not None else (ahora + 60)
    scope = _alcance_reserva(modelo_contiene, modelos_excluir, modelo_prefijo)
    try:
        asegurar_tabla_finops()
        asegurar_tabla_reservas_cuota()
        if es_postgres():
            from .almacen import postgres

            where_sql, params = _construir_where_cuota_sql(
                proveedor=prov,
                desde_ts=desde_ts,
                hasta_ts=fin,
                modelo_contiene=modelo_contiene,
                modelos_excluir=modelos_excluir,
                modelo_prefijo=modelo_prefijo,
                cualquier_proveedor=cualquier_proveedor,
                ph="%s",
            )
            with postgres.conexion_pg() as conn:
                fila = conn.execute(f"SELECT {expr} AS val FROM orquestador.cost_ledger WHERE {where_sql}", params).fetchone()
                fila_r = conn.execute(
                    """SELECT COALESCE(SUM(units), 0) AS rval FROM orquestador.connector_quota_reservations
                       WHERE provider = %s AND metric = %s AND model_scope = %s AND status = 'reserved' AND expires_at > %s AND created >= %s""",
                    (prov, metrica, scope, ahora, float(desde_ts)),
                ).fetchone()
                usado = float((fila or {}).get("val") or 0.0) + float((fila_r or {}).get("rval") or 0.0)
        else:
            where_sql, params = _construir_where_cuota_sql(
                proveedor=prov,
                desde_ts=desde_ts,
                hasta_ts=fin,
                modelo_contiene=modelo_contiene,
                modelos_excluir=modelos_excluir,
                modelo_prefijo=modelo_prefijo,
                cualquier_proveedor=cualquier_proveedor,
                ph="?",
            )
            with db.conexion() as conn:
                fila = conn.execute(f"SELECT {expr} AS val FROM cost_ledger WHERE {where_sql}", params).fetchone()
                fila_r = conn.execute(
                    """SELECT COALESCE(SUM(units), 0) AS rval FROM connector_quota_reservations
                       WHERE provider = ? AND metric = ? AND model_scope = ? AND status = 'reserved' AND expires_at > ? AND created >= ?""",
                    (prov, metrica, scope, ahora, float(desde_ts)),
                ).fetchone()
                usado = float(fila["val"] or 0.0) + float(fila_r["rval"] or 0.0)
        return {
            "proveedor": prov,
            "metrica": metrica,
            "usado": round(usado, 8),
            "tope_preventivo": tope,
            "restante_preventivo": round(max(0.0, tope - usado), 8),
            "permitido": usado < tope,
        }
    except Exception as exc:
        return {
            "proveedor": prov,
            "metrica": metrica,
            "usado": tope,
            "tope_preventivo": tope,
            "restante_preventivo": 0.0,
            "permitido": False,
            "error_fail_closed": type(exc).__name__,
        }


def ttl_reserva_segundos(timeout_operacion_s: float | None = None, *, catalogo: dict | None = None) -> int:
    """Plazo de vida de una reserva: el timeout máximo de la operación más un margen (I16-4.2).

    Los dos valores viven en `reservas_cuota` del catálogo. Sin timeout conocido
    devuelve el plazo por defecto; con timeout, nunca menos que ese plazo.
    """
    cat = catalogo or cargar_catalogo_precios()
    defecto = int(valor_catalogo("reservas_cuota", "ttl_defecto_s", catalogo=cat))
    if timeout_operacion_s is None:
        return max(1, defecto)
    margen = int(valor_catalogo("reservas_cuota", "margen_s", catalogo=cat))
    return max(defecto, int(math.ceil(max(0.0, float(timeout_operacion_s)))) + margen, 1)


def verificar_y_reservar_cuota_conector(
    proveedor: str,
    *,
    tope_preventivo: float,
    unidades: float = 1.0,
    metrica: str = "operaciones_count",
    desde_ts: float = 0.0,
    hasta_ts: float | None = None,
    modelo_contiene: str = "",
    modelos_excluir: tuple[str, ...] = (),
    ttl_reserva_s: int | None = None,
    modelo_prefijo: str = "",
    cualquier_proveedor: bool = False,
) -> dict:
    """Verifica y reserva cuota atómicamente en SQL (`BEGIN IMMEDIATE` / advisory lock) y falla cerrado ante errores (C4).

    `ttl_reserva_s` es cuánto vive la reserva si nadie la libera. Debe cubrir la
    operación entera: si vence antes, la cuota se vuelve a prestar mientras la
    primera operación sigue en vuelo. Sin valor, usa el plazo por defecto del
    catálogo; las operaciones largas pasan `ttl_reserva_segundos(timeout)`.

    `modelo_prefijo` y `cualquier_proveedor` sirven a los presupuestos que se
    miden por modelo y no por proveedor (Lyria se asienta como `vertex` o como
    `gemini-api` según la credencial). En ese caso `proveedor` solo nombra la
    bolsa a la que pertenecen las reservas.
    """
    import sqlite3
    import uuid

    if ttl_reserva_s is None:
        ttl_reserva_s = ttl_reserva_segundos()

    prov = (proveedor or "").strip().casefold()
    tope = float(tope_preventivo)
    req_u = max(0.0, float(unidades))
    expr = _expr_metrica_cuota_sql(metrica)
    ahora = time.time()
    fin = float(hasta_ts) if hasta_ts is not None else (ahora + 60)
    expira = ahora + max(1, int(ttl_reserva_s))
    scope = _alcance_reserva(modelo_contiene, modelos_excluir, modelo_prefijo)
    res_id = f"qres-{uuid.uuid4().hex}"

    with _RESERVA_CUOTA_LOCK:
        try:
            asegurar_tabla_finops()
            asegurar_tabla_reservas_cuota()
            if es_postgres():
                from .almacen import postgres

                where_sql, params = _construir_where_cuota_sql(
                    proveedor=prov,
                    desde_ts=desde_ts,
                    hasta_ts=fin,
                    modelo_contiene=modelo_contiene,
                    modelos_excluir=modelos_excluir,
                    modelo_prefijo=modelo_prefijo,
                    cualquier_proveedor=cualquier_proveedor,
                    ph="%s",
                )
                with postgres.conexion_pg() as conn:
                    conn.execute("SELECT pg_advisory_xact_lock(270099)")
                    conn.execute(
                        "DELETE FROM orquestador.connector_quota_reservations WHERE expires_at <= %s",
                        (ahora,),
                    )
                    fila = conn.execute(f"SELECT {expr} AS val FROM orquestador.cost_ledger WHERE {where_sql}", params).fetchone()
                    fila_r = conn.execute(
                        """SELECT COALESCE(SUM(units), 0) AS rval FROM orquestador.connector_quota_reservations
                           WHERE provider = %s AND metric = %s AND model_scope = %s AND status = 'reserved' AND expires_at > %s AND created >= %s""",
                        (prov, metrica, scope, ahora, float(desde_ts)),
                    ).fetchone()
                    usado = float((fila or {}).get("val") or 0.0) + float((fila_r or {}).get("rval") or 0.0)
                    proyectado = round(usado + req_u, 8)
                    if proyectado <= tope:
                        conn.execute(
                            """INSERT INTO orquestador.connector_quota_reservations
                               (id, provider, metric, model_scope, units, status, expires_at, created)
                               VALUES (%s, %s, %s, %s, %s, 'reserved', %s, %s)""",
                            (res_id, prov, metrica, scope, req_u, expira, ahora),
                        )
                        permitido = True
                    else:
                        res_id = ""
                        permitido = False
            else:
                where_sql, params = _construir_where_cuota_sql(
                    proveedor=prov,
                    desde_ts=desde_ts,
                    hasta_ts=fin,
                    modelo_contiene=modelo_contiene,
                    modelos_excluir=modelos_excluir,
                    modelo_prefijo=modelo_prefijo,
                    cualquier_proveedor=cualquier_proveedor,
                    ph="?",
                )
                conn_sq = sqlite3.connect(db.DB, timeout=30, isolation_level=None)
                conn_sq.row_factory = sqlite3.Row
                try:
                    conn_sq.execute("PRAGMA busy_timeout=30000")
                    conn_sq.execute("BEGIN IMMEDIATE")
                    conn_sq.execute("DELETE FROM connector_quota_reservations WHERE expires_at <= ?", (ahora,))
                    fila = conn_sq.execute(f"SELECT {expr} AS val FROM cost_ledger WHERE {where_sql}", params).fetchone()
                    fila_r = conn_sq.execute(
                        """SELECT COALESCE(SUM(units), 0) AS rval FROM connector_quota_reservations
                           WHERE provider = ? AND metric = ? AND model_scope = ? AND status = 'reserved' AND expires_at > ? AND created >= ?""",
                        (prov, metrica, scope, ahora, float(desde_ts)),
                    ).fetchone()
                    usado = float(fila["val"] or 0.0) + float(fila_r["rval"] or 0.0)
                    proyectado = round(usado + req_u, 8)
                    if proyectado <= tope:
                        conn_sq.execute(
                            """INSERT INTO connector_quota_reservations
                               (id, provider, metric, model_scope, units, status, expires_at, created)
                               VALUES (?, ?, ?, ?, ?, 'reserved', ?, ?)""",
                            (res_id, prov, metrica, scope, req_u, expira, ahora),
                        )
                        conn_sq.execute("COMMIT")
                        permitido = True
                    else:
                        conn_sq.execute("ROLLBACK")
                        res_id = ""
                        permitido = False
                except Exception:
                    try:
                        conn_sq.execute("ROLLBACK")
                    except Exception:
                        pass
                    raise
                finally:
                    conn_sq.close()

            return {
                "proveedor": prov,
                "metrica": metrica,
                "usado": round(usado, 8),
                "unidades_solicitadas": req_u,
                "proyectado": proyectado,
                "tope_preventivo": tope,
                "restante_preventivo": round(max(0.0, tope - (proyectado if permitido else usado)), 8),
                "permitido": permitido,
                "reserva_id": res_id,
            }
        except Exception as exc:
            return {
                "proveedor": prov,
                "metrica": metrica,
                "usado": tope,
                "unidades_solicitadas": req_u,
                "proyectado": round(tope + req_u, 8),
                "tope_preventivo": tope,
                "restante_preventivo": 0.0,
                "permitido": False,
                "reserva_id": "",
                "error_fail_closed": type(exc).__name__,
            }


def liberar_reserva_cuota_conector(reserva_id: str) -> None:
    """Elimina una reserva temporal una vez que la operación se asentó en cost_ledger o abortó antes de consumir."""
    rid = (reserva_id or "").strip()
    if not rid:
        return
    with _RESERVA_CUOTA_LOCK:
        try:
            asegurar_tabla_reservas_cuota()
            if es_postgres():
                from .almacen import postgres

                with postgres.conexion_pg() as conn:
                    conn.execute("DELETE FROM orquestador.connector_quota_reservations WHERE id = %s", (rid,))
            else:
                with db.conexion() as conn:
                    conn.execute("DELETE FROM connector_quota_reservations WHERE id = ?", (rid,))
        except Exception:
            pass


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
    es_batch: bool = False,
    emitir_sse: bool = True,
) -> dict:
    """Calcula el costo FOCUS, lo persiste en cost_ledger (append-only) y emite COST_UPDATED en tiempo real."""
    asegurar_tabla_finops()
    ahora = time.time()
    cat_actual = cargar_catalogo_precios()
    credito_rem = _credito_restante_bolsa_proveedor(proveedor_cli, ahora_ts=ahora, catalogo=cat_actual)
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
        credito_restante_bolsa_usd=credito_rem,
        es_batch=es_batch,
        catalogo=cat_actual,
    )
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
    if calculo["familia"] == "desconocida":
        eventos.BUS.emitir(
            task_id or "finops-sistema",
            "DIAGNOSTIC_SIGNAL",
            {
                "signal": "FINOPS_UNCATEGORIZED_MODEL",
                "provider": proveedor_cli,
                "model": modelo,
                "tarifa_resuelta": calculo["tarifa_resuelta"],
            },
            turno=int(turno or 1),
            actor="finops",
        )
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


_POLITICA_LOCK = threading.Lock()
_POLITICA_RUNTIME: dict = {}
_SENALES_EMITIDAS: set[tuple[str, str, str]] = set()
_ULTIMA_ALERTA_BILLING: dict = {}


def inicio_dia_utc_ts(ahora_ts: float | None = None) -> float:
    base = datetime.fromtimestamp(time.time() if ahora_ts is None else float(ahora_ts), tz=timezone.utc)
    return base.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def inicio_mes_utc_ts(ahora_ts: float | None = None) -> float:
    base = datetime.fromtimestamp(time.time() if ahora_ts is None else float(ahora_ts), tz=timezone.utc)
    return base.replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()


def fraccion_mes_transcurrida(ahora_ts: float | None = None) -> float:
    """Parte del mes UTC en curso que ya pasó, entre 0 y 1."""
    ts_ref = time.time() if ahora_ts is None else float(ahora_ts)
    inicio = inicio_mes_utc_ts(ts_ref)
    dt = datetime.fromtimestamp(inicio, tz=timezone.utc)
    siguiente = dt.replace(year=dt.year + 1, month=1) if dt.month == 12 else dt.replace(month=dt.month + 1)
    duracion = siguiente.timestamp() - inicio
    return max(0.0, min(1.0, (ts_ref - inicio) / duracion)) if duracion > 0 else 1.0


_AVISOS_TOPE_DIARIO: set[tuple[str, int]] = set()


def evaluar_tope_diario_clave(vk: dict, *, ahora_ts: float | None = None) -> dict:
    """Compara el gasto de hoy del tenant con `max_daily_usd` de su clave, según el modo FinOps (I16-4.1).

    - `simulacion_paralela` (modo por defecto): mide `api_equivalente_usd`, que
      incluye el uso cubierto por suscripciones con desembolso de $0. Superar
      el tope **avisa y no bloquea**: bloquear aquí limitaría Ultra.
    - `aplicacion_activa` (opt-in): mide `desembolso_neto_usd`, el dinero que
      sale de verdad, y superar el tope bloquea.

    El modo sale de la clave y, si no lo declara, de la política global.
    Devuelve el veredicto; no lanza ni responde HTTP.
    """
    ts_ref = time.time() if ahora_ts is None else float(ahora_ts)
    modo = obtener_politica_finops({"modo_finops": vk.get("modo_finops")})["modo_finops"]
    tope = float(vk.get("max_daily_usd") or 0.0)
    activa = modo == "aplicacion_activa"
    metrica = "desembolso_neto_usd" if activa else "api_equivalente_usd"
    salida = {
        "modo_finops": modo,
        "metrica": metrica,
        "tope_diario_usd": tope,
        "gasto_hoy_usd": 0.0,
        "superado": False,
        "bloquea": False,
        "aviso": "",
    }
    if tope <= 0.0:
        return salida
    tenant = str(vk.get("tenant_id") or "")
    gasto = gasto_periodo_usd(desde_ts=inicio_dia_utc_ts(ts_ref), hasta_ts=ts_ref + 60, tenant_id=tenant)
    medido = float(gasto[metrica])
    salida["gasto_hoy_usd"] = medido
    salida["api_equivalente_hoy_usd"] = float(gasto["api_equivalente_usd"])
    salida["desembolso_neto_hoy_usd"] = float(gasto["desembolso_neto_usd"])
    if medido < tope:
        return salida
    salida["superado"] = True
    salida["bloquea"] = activa
    if activa:
        salida["aviso"] = (
            f"Presupuesto diario max_daily_usd de la Virtual API Key agotado "
            f"(desembolso ${medido:.4f} / ${tope:.2f} USD)."
        )
    else:
        salida["aviso"] = (
            f"max_daily_usd superado en equivalente API (${medido:.4f} / ${tope:.2f} USD); "
            "simulacion_paralela no bloquea."
        )
        clave_aviso = (str(vk.get("id") or tenant), int(inicio_dia_utc_ts(ts_ref)))
        if clave_aviso not in _AVISOS_TOPE_DIARIO:
            _AVISOS_TOPE_DIARIO.add(clave_aviso)
            logging.getLogger("or27.finops").warning(
                "Tope diario superado sin bloqueo (simulacion_paralela): tenant=%s gasto_api_eq=%.4f tope=%.2f",
                tenant or "global",
                medido,
                tope,
            )
    return salida


def gasto_periodo_usd(*, desde_ts: float, hasta_ts: float | None = None, tenant_id: str | None = None) -> dict:
    """Agrega consumo desde cost_ledger en una ventana temporal opcionalmente filtrada por tenant/proyecto."""
    asegurar_tabla_finops()
    fin = float(hasta_ts) if hasta_ts is not None else (time.time() + 60)
    tenant = (tenant_id or "").strip()
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            if tenant:
                fila = conn.execute(
                    """SELECT
                        COUNT(*) AS ops,
                        COALESCE(SUM(input_tokens + output_tokens + cache_read_tokens + cache_write_tokens + reasoning_tokens), 0) AS tokens,
                        COALESCE(SUM(api_equivalente_usd), 0) AS api_eq,
                        COALESCE(SUM(gcp_bruto_usd), 0) AS gcp_bruto,
                        COALESCE(SUM(desembolso_neto_usd), 0) AS neto,
                        COALESCE(SUM(ahorro_ultra_usd), 0) AS ahorro
                       FROM orquestador.cost_ledger
                       WHERE created >= %s AND created <= %s AND tenant_id = %s""",
                    (float(desde_ts), fin, tenant),
                ).fetchone()
            else:
                fila = conn.execute(
                    """SELECT
                        COUNT(*) AS ops,
                        COALESCE(SUM(input_tokens + output_tokens + cache_read_tokens + cache_write_tokens + reasoning_tokens), 0) AS tokens,
                        COALESCE(SUM(api_equivalente_usd), 0) AS api_eq,
                        COALESCE(SUM(gcp_bruto_usd), 0) AS gcp_bruto,
                        COALESCE(SUM(desembolso_neto_usd), 0) AS neto,
                        COALESCE(SUM(ahorro_ultra_usd), 0) AS ahorro
                       FROM orquestador.cost_ledger
                       WHERE created >= %s AND created <= %s""",
                    (float(desde_ts), fin),
                ).fetchone()
    else:
        with db.conexion() as conn:
            if tenant:
                fila = conn.execute(
                    """SELECT
                        COUNT(*) AS ops,
                        COALESCE(SUM(input_tokens + output_tokens + cache_read_tokens + cache_write_tokens + reasoning_tokens), 0) AS tokens,
                        COALESCE(SUM(api_equivalente_usd), 0) AS api_eq,
                        COALESCE(SUM(gcp_bruto_usd), 0) AS gcp_bruto,
                        COALESCE(SUM(desembolso_neto_usd), 0) AS neto,
                        COALESCE(SUM(ahorro_ultra_usd), 0) AS ahorro
                       FROM cost_ledger
                       WHERE created >= ? AND created <= ? AND tenant_id = ?""",
                    (float(desde_ts), fin, tenant),
                ).fetchone()
            else:
                fila = conn.execute(
                    """SELECT
                        COUNT(*) AS ops,
                        COALESCE(SUM(input_tokens + output_tokens + cache_read_tokens + cache_write_tokens + reasoning_tokens), 0) AS tokens,
                        COALESCE(SUM(api_equivalente_usd), 0) AS api_eq,
                        COALESCE(SUM(gcp_bruto_usd), 0) AS gcp_bruto,
                        COALESCE(SUM(desembolso_neto_usd), 0) AS neto,
                        COALESCE(SUM(ahorro_ultra_usd), 0) AS ahorro
                       FROM cost_ledger
                       WHERE created >= ? AND created <= ?""",
                    (float(desde_ts), fin),
                ).fetchone()
    return {
        "operaciones": int(fila["ops"] or 0),
        "total_tokens": int(fila["tokens"] or 0),
        "api_equivalente_usd": round(float(fila["api_eq"] or 0.0), 8),
        "gcp_bruto_usd": round(float(fila["gcp_bruto"] or 0.0), 8),
        "desembolso_neto_usd": round(float(fila["neto"] or 0.0), 8),
        "ahorro_ultra_usd": round(float(fila["ahorro"] or 0.0), 8),
    }


def configurar_politica_finops(
    *,
    modo_finops: str | None = None,
    tarea_max_api_usd: float | None = None,
    diario_proyecto_max_api_usd: float | None = None,
    mensual_global_max_api_usd: float | None = None,
) -> dict:
    """Actualiza en memoria el modo FinOps global (por defecto simulacion_paralela; opt-in aplicacion_activa)."""
    with _POLITICA_LOCK:
        if modo_finops is not None:
            if modo_finops not in MODOS_FINOPS_VALIDOS:
                raise ValueError(f"modo_finops inválido: {modo_finops!r}")
            _POLITICA_RUNTIME["modo_finops"] = modo_finops
        for clave, val in (
            ("tarea_max_api_usd", tarea_max_api_usd),
            ("diario_proyecto_max_api_usd", diario_proyecto_max_api_usd),
            ("mensual_global_max_api_usd", mensual_global_max_api_usd),
        ):
            if val is not None:
                num = float(val)
                if not math.isfinite(num) or num <= 0.0:
                    raise ValueError(f"{clave} debe ser un número positivo.")
                _POLITICA_RUNTIME[clave] = num
    return obtener_politica_finops()


def restablecer_politica_finops() -> dict:
    with _POLITICA_LOCK:
        _POLITICA_RUNTIME.clear()
        _SENALES_EMITIDAS.clear()
    return obtener_politica_finops()


def _numero_positivo(*candidatos_num, respaldo: float) -> float:
    for item in candidatos_num:
        if item in (None, ""):
            continue
        try:
            val = float(item)
            if math.isfinite(val) and val > 0.0:
                return val
        except (TypeError, ValueError):
            continue
    return float(respaldo)


def obtener_politica_finops(flujo: dict | None = None, *, catalogo: dict | None = None) -> dict:
    cat = catalogo or cargar_catalogo_precios()
    base = cat["presupuestos_defecto"]
    flujo_d = flujo if isinstance(flujo, dict) else {}
    pres_flujo = flujo_d.get("presupuesto") if isinstance(flujo_d.get("presupuesto"), dict) else {}
    with _POLITICA_LOCK:
        rt = dict(_POLITICA_RUNTIME)

    modo_resuelto = base["modo_predeterminado"]
    for candidato_modo in (
        flujo_d.get("modo_finops"),
        rt.get("modo_finops"),
        (os.getenv("OR27_FINOPS_MODO") or "").strip(),
    ):
        if candidato_modo in MODOS_FINOPS_VALIDOS:
            modo_resuelto = candidato_modo
            break

    tarea_max = _numero_positivo(
        pres_flujo.get("tarea_max_api_usd"),
        pres_flujo.get("max_costo_usd"),
        rt.get("tarea_max_api_usd"),
        os.getenv("OR27_FINOPS_TAREA_MAX_USD"),
        respaldo=float(base["tarea_max_api_usd"]),
    )
    diario_max = _numero_positivo(
        pres_flujo.get("diario_proyecto_max_api_usd"),
        rt.get("diario_proyecto_max_api_usd"),
        os.getenv("OR27_FINOPS_DIARIO_MAX_USD"),
        respaldo=float(base["diario_proyecto_max_api_usd"]),
    )
    mensual_max = _numero_positivo(
        pres_flujo.get("mensual_global_max_api_usd"),
        rt.get("mensual_global_max_api_usd"),
        os.getenv("OR27_FINOPS_MENSUAL_MAX_USD"),
        respaldo=float(base["mensual_global_max_api_usd"]),
    )
    return {
        "modo_finops": modo_resuelto,
        "limita_ultra_en_vivo": modo_resuelto == "aplicacion_activa",
        "umbral_alerta_temprana_ratio": float(base["umbral_alerta_temprana_ratio"]),
        "umbral_degradacion_modelo_ratio": float(base["umbral_degradacion_modelo_ratio"]),
        "umbral_tope_duro_ratio": float(base["umbral_tope_duro_ratio"]),
        "tarea_max_api_usd": tarea_max,
        "diario_proyecto_max_api_usd": diario_max,
        "mensual_global_max_api_usd": mensual_max,
        "creditos_mensuales_gcp_usd": float(base["creditos_mensuales_gcp_usd"]),
    }


def rango_tier_modelo(modelo: str, *, familia: str = "", catalogo: dict | None = None) -> int:
    _, tarifa = resolver_tarifa_modelo(modelo, familia=familia, catalogo=catalogo)
    return ORDEN_TIER_ECONOMICO.get(tarifa["tier_economico"], 1)


def evaluar_politica_presupuesto(
    task_id: str = "",
    *,
    tenant_id: str = "personal",
    flujo: dict | None = None,
    emitir_senales: bool = False,
    turno: int = 1,
    ahora_ts: float | None = None,
    catalogo: dict | None = None,
) -> dict:
    """Evalúa presupuestos (tarea, diario por tenant y mensual global) en simulación paralela o aplicación activa."""
    cat = catalogo or cargar_catalogo_precios()
    pol = obtener_politica_finops(flujo, catalogo=cat)
    tenant = (tenant_id or (flujo or {}).get("tenant_id") or "personal").strip() or "personal"
    ts_ref = time.time() if ahora_ts is None else float(ahora_ts)

    gasto_tarea = resumen_costo_tarea(task_id)["api_equivalente_usd"] if task_id else 0.0
    gasto_hoy = gasto_periodo_usd(desde_ts=inicio_dia_utc_ts(ts_ref), hasta_ts=ts_ref + 60, tenant_id=tenant)["api_equivalente_usd"]
    gasto_mes = gasto_periodo_usd(desde_ts=inicio_mes_utc_ts(ts_ref), hasta_ts=ts_ref + 60, tenant_id=None)["api_equivalente_usd"]

    niveles = {
        "tarea": {
            "gasto_usd": gasto_tarea,
            "limite_usd": pol["tarea_max_api_usd"],
            "restante_usd": round(max(0.0, pol["tarea_max_api_usd"] - gasto_tarea), 6),
            "ratio": round(gasto_tarea / pol["tarea_max_api_usd"], 6),
        },
        "diario_proyecto": {
            "gasto_usd": gasto_hoy,
            "limite_usd": pol["diario_proyecto_max_api_usd"],
            "restante_usd": round(max(0.0, pol["diario_proyecto_max_api_usd"] - gasto_hoy), 6),
            "ratio": round(gasto_hoy / pol["diario_proyecto_max_api_usd"], 6),
        },
        "mensual_global": {
            "gasto_usd": gasto_mes,
            "limite_usd": pol["mensual_global_max_api_usd"],
            "restante_usd": round(max(0.0, pol["mensual_global_max_api_usd"] - gasto_mes), 6),
            "ratio": round(gasto_mes / pol["mensual_global_max_api_usd"], 6),
        },
    }
    nivel_critico = max(niveles, key=lambda k: niveles[k]["ratio"])
    ratio_max = niveles[nivel_critico]["ratio"]

    if ratio_max >= pol["umbral_tope_duro_ratio"]:
        estado_umbral = "tope_duro_100"
        accion_simulada = "corte_duro_100"
    elif ratio_max >= pol["umbral_degradacion_modelo_ratio"]:
        estado_umbral = "degradacion_80"
        accion_simulada = "degradar_modelo_80"
    elif ratio_max >= pol["umbral_alerta_temprana_ratio"]:
        estado_umbral = "alerta_50"
        accion_simulada = "alerta_temprana_50"
    else:
        estado_umbral = "normal"
        accion_simulada = "permitir"

    modo = pol["modo_finops"]
    senal = ""
    if modo == "aplicacion_activa":
        if estado_umbral == "tope_duro_100":
            permitido = False
            forzar_economico = True
            accion_efectiva = "corte_duro_100"
            senal = "FINOPS_ENFORCED_HARD_STOP_100"
        elif estado_umbral == "degradacion_80":
            permitido = True
            forzar_economico = True
            accion_efectiva = "degradar_modelo_80"
            senal = "FINOPS_ENFORCED_DOWNGRADE_80"
        elif estado_umbral == "alerta_50":
            permitido = True
            forzar_economico = False
            accion_efectiva = "alerta_temprana_50"
            senal = "FINOPS_BUDGET_WARN_50"
        else:
            permitido = True
            forzar_economico = False
            accion_efectiva = "permitir"
    else:
        # Modo predeterminado simulacion_paralela: NUNCA bloquea ni degrada Google AI Ultra 20x ni créditos GCP
        permitido = True
        forzar_economico = False
        accion_efectiva = "permitir_ultra_sin_limite"
        if estado_umbral == "tope_duro_100":
            senal = "FINOPS_SIM_WOULD_STOP_100"
        elif estado_umbral == "degradacion_80":
            senal = "FINOPS_SIM_WOULD_DOWNGRADE_80"
        elif estado_umbral == "alerta_50":
            senal = "FINOPS_SIM_ALERTA_50"

    if emitir_senales and task_id and senal:
        llave_senal = (task_id, modo, senal)
        emitir = False
        with _POLITICA_LOCK:
            if llave_senal not in _SENALES_EMITIDAS:
                _SENALES_EMITIDAS.add(llave_senal)
                emitir = True
        if emitir:
            eventos.BUS.emitir(
                task_id,
                "DIAGNOSTIC_SIGNAL",
                {
                    "signal": senal,
                    "modo_finops": modo,
                    "nivel_critico": nivel_critico,
                    "ratio_presupuesto": ratio_max,
                    "gasto_usd": niveles[nivel_critico]["gasto_usd"],
                    "limite_usd": niveles[nivel_critico]["limite_usd"],
                    "accion_simulada": accion_simulada,
                    "accion_efectiva": accion_efectiva,
                },
                turno=int(turno or 1),
            )

    return {
        "modo_finops": modo,
        "tenant_id": tenant,
        "permitido": permitido,
        "forzar_tier_economico": forzar_economico,
        "estado_umbral": estado_umbral,
        "accion_simulada": accion_simulada,
        "accion_efectiva": accion_efectiva,
        "senal": senal,
        "nivel_critico": nivel_critico,
        "ratio_max": ratio_max,
        "gasto_nivel_critico_usd": niveles[nivel_critico]["gasto_usd"],
        "limite_nivel_critico_usd": niveles[nivel_critico]["limite_usd"],
        "niveles": niveles,
        "politica": pol,
    }


def procesar_alerta_cloud_billing_pubsub(payload_pubsub: dict) -> dict:
    """Decodifica notificaciones Pub/Sub de Google Cloud Billing Budgets sin bloquear cuotas Ultra 20x."""
    if not isinstance(payload_pubsub, dict):
        raise ValueError("Payload de Cloud Billing Budgets inválido.")
    if "message" in payload_pubsub and isinstance(payload_pubsub["message"], dict):
        raw_b64 = payload_pubsub["message"].get("data") or ""
        decodificado = base64.b64decode(raw_b64).decode("utf-8") if raw_b64 else "{}"
        datos = json.loads(decodificado)
        atributos = payload_pubsub["message"].get("attributes") or {}
    else:
        datos = payload_pubsub
        atributos = {}

    alerta = {
        "budget_name": str(datos.get("budgetDisplayName") or atributos.get("budgetId") or "or27-gcp-budget"),
        "cost_amount": float(datos.get("costAmount") or 0.0),
        "budget_amount": float(datos.get("budgetAmount") or 0.0),
        "threshold_exceeded": float(datos.get("alertThresholdExceeded") or 0.0),
        "currency_code": str(datos.get("currencyCode") or "MXN"),
        "received_at": time.time(),
    }
    with _POLITICA_LOCK:
        _ULTIMA_ALERTA_BILLING.clear()
        _ULTIMA_ALERTA_BILLING.update(alerta)
    return alerta


def ultima_alerta_cloud_billing() -> dict:
    with _POLITICA_LOCK:
        return dict(_ULTIMA_ALERTA_BILLING)


def _celda_csv_segura(valor) -> str:
    texto = str("" if valor is None else valor)
    if texto and texto[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + texto
    return texto


def _consultar_filas_ledger_ventana(desde_ts: float, hasta_ts: float, tenant_id: str = "", *, limite: int | None = None) -> list[dict]:
    asegurar_tabla_finops()
    tenant = (tenant_id or "").strip()
    clausula_lim_pg = f" LIMIT {int(limite)}" if limite is not None and int(limite) > 0 else ""
    clausula_lim_sq = f" LIMIT {int(limite)}" if limite is not None and int(limite) > 0 else ""
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            if tenant:
                filas = conn.execute(
                    f"""SELECT * FROM orquestador.cost_ledger
                       WHERE created >= %s AND created <= %s AND tenant_id = %s
                       ORDER BY id DESC{clausula_lim_pg}""",
                    (float(desde_ts), float(hasta_ts), tenant),
                ).fetchall()
            else:
                filas = conn.execute(
                    f"""SELECT * FROM orquestador.cost_ledger
                       WHERE created >= %s AND created <= %s
                       ORDER BY id DESC{clausula_lim_pg}""",
                    (float(desde_ts), float(hasta_ts)),
                ).fetchall()
            return [dict(r) for r in filas]
    with db.conexion() as conn:
        if tenant:
            filas = conn.execute(
                f"""SELECT * FROM cost_ledger
                   WHERE created >= ? AND created <= ? AND tenant_id = ?
                   ORDER BY id DESC{clausula_lim_sq}""",
                (float(desde_ts), float(hasta_ts), tenant),
            ).fetchall()
        else:
            filas = conn.execute(
                f"""SELECT * FROM cost_ledger
                   WHERE created >= ? AND created <= ?
                   ORDER BY id DESC{clausula_lim_sq}""",
                (float(desde_ts), float(hasta_ts)),
            ).fetchall()
        return [dict(r) for r in filas]


def resumen_tablero_finops(*, tenant_id: str = "", limite_tareas: int = 25, ahora_ts: float | None = None) -> dict:
    """Agrega métricas ejecutivas FinOps: hoy, mes, presupuesto restante, ahorro Ultra 20x, por tarea, modelo y rol."""
    cat = cargar_catalogo_precios()
    ts_ref = time.time() if ahora_ts is None else float(ahora_ts)
    inicio_dia = inicio_dia_utc_ts(ts_ref)
    inicio_mes = inicio_mes_utc_ts(ts_ref)
    ventana_inicio = min(inicio_mes, ts_ref - (31 * 86400))

    hoy = gasto_periodo_usd(desde_ts=inicio_dia, hasta_ts=ts_ref + 60, tenant_id=tenant_id or None)
    mes = gasto_periodo_usd(desde_ts=inicio_mes, hasta_ts=ts_ref + 60, tenant_id=tenant_id or None)
    presupuesto = evaluar_politica_presupuesto("", tenant_id=tenant_id or "personal", ahora_ts=ts_ref, catalogo=cat)

    filas = _consultar_filas_ledger_ventana(ventana_inicio, ts_ref + 60, tenant_id=tenant_id)
    mapa_tareas_meta = {t["id"]: t for t in db.listar_tareas(limit=300)}

    por_modelo_acc: dict[str, dict] = defaultdict(
        lambda: {
            "model": "",
            "provider": "",
            "familia": "",
            "operaciones": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "cache_read_tokens": 0,
            "reasoning_tokens": 0,
            "total_tokens": 0,
            "api_equivalente_usd": 0.0,
            "gcp_bruto_usd": 0.0,
            "desembolso_neto_usd": 0.0,
            "ahorro_ultra_usd": 0.0,
        }
    )
    por_tarea_acc: dict[str, dict] = defaultdict(
        lambda: {
            "task_id": "",
            "titulo": "",
            "status": "desconocido",
            "veredicto": "",
            "tenant_id": "personal",
            "operaciones": 0,
            "total_tokens": 0,
            "api_equivalente_usd": 0.0,
            "gcp_bruto_usd": 0.0,
            "desembolso_neto_usd": 0.0,
            "ahorro_ultra_usd": 0.0,
            "updated": 0.0,
        }
    )
    por_rol_acc: dict[str, dict] = defaultdict(
        lambda: {"agent_role": "", "operaciones": 0, "total_tokens": 0, "api_equivalente_usd": 0.0}
    )
    por_tenant_acc: dict[str, dict] = defaultdict(
        lambda: {"tenant_id": "", "operaciones": 0, "total_tokens": 0, "api_equivalente_usd": 0.0, "desembolso_neto_usd": 0.0}
    )

    for f in filas:
        in_t = int(f["input_tokens"] or 0)
        out_t = int(f["output_tokens"] or 0)
        cr_t = int(f["cache_read_tokens"] or 0)
        cw_t = int(f["cache_write_tokens"] or 0)
        rs_t = int(f["reasoning_tokens"] or 0)
        tot_t = in_t + out_t + cr_t + cw_t + rs_t
        api_eq = float(f["api_equivalente_usd"] or 0.0)
        bruto = float(f["gcp_bruto_usd"] or 0.0)
        neto = float(f["desembolso_neto_usd"] or 0.0)
        ahorro = float(f["ahorro_ultra_usd"] or 0.0)

        clave_m = f"{f['provider']}:{f['model']}"
        item_m = por_modelo_acc[clave_m]
        item_m["model"] = f["model"]
        item_m["provider"] = f["provider"]
        item_m["familia"] = f["familia"]
        item_m["operaciones"] += 1
        item_m["input_tokens"] += in_t
        item_m["output_tokens"] += out_t
        item_m["cache_read_tokens"] += cr_t
        item_m["reasoning_tokens"] += rs_t
        item_m["total_tokens"] += tot_t
        item_m["api_equivalente_usd"] = round(item_m["api_equivalente_usd"] + api_eq, 8)
        item_m["gcp_bruto_usd"] = round(item_m["gcp_bruto_usd"] + bruto, 8)
        item_m["desembolso_neto_usd"] = round(item_m["desembolso_neto_usd"] + neto, 8)
        item_m["ahorro_ultra_usd"] = round(item_m["ahorro_ultra_usd"] + ahorro, 8)

        tid = f["task_id"]
        meta_t = mapa_tareas_meta.get(tid) or {}
        item_t = por_tarea_acc[tid]
        item_t["task_id"] = tid
        item_t["titulo"] = (meta_t.get("title") or tid)[:90]
        item_t["status"] = meta_t.get("status") or "registrada"
        item_t["veredicto"] = meta_t.get("veredicto") or ""
        item_t["tenant_id"] = f["tenant_id"] or "personal"
        item_t["operaciones"] += 1
        item_t["total_tokens"] += tot_t
        item_t["api_equivalente_usd"] = round(item_t["api_equivalente_usd"] + api_eq, 8)
        item_t["gcp_bruto_usd"] = round(item_t["gcp_bruto_usd"] + bruto, 8)
        item_t["desembolso_neto_usd"] = round(item_t["desembolso_neto_usd"] + neto, 8)
        item_t["ahorro_ultra_usd"] = round(item_t["ahorro_ultra_usd"] + ahorro, 8)
        item_t["updated"] = max(item_t["updated"], float(f["created"] or 0.0))

        rol = f["agent_role"] or "orquestador"
        item_r = por_rol_acc[rol]
        item_r["agent_role"] = rol
        item_r["operaciones"] += 1
        item_r["total_tokens"] += tot_t
        item_r["api_equivalente_usd"] = round(item_r["api_equivalente_usd"] + api_eq, 8)

        ten = f["tenant_id"] or "personal"
        item_ten = por_tenant_acc[ten]
        item_ten["tenant_id"] = ten
        item_ten["operaciones"] += 1
        item_ten["total_tokens"] += tot_t
        item_ten["api_equivalente_usd"] = round(item_ten["api_equivalente_usd"] + api_eq, 8)
        item_ten["desembolso_neto_usd"] = round(item_ten["desembolso_neto_usd"] + neto, 8)

    aprobadas = [v for v in por_tarea_acc.values() if v["status"] == "completada" or v["veredicto"] == "APROBADO"]
    no_aprobadas = [
        v for v in por_tarea_acc.values() if v["status"] in ("rechazada", "incierta", "error", "bloqueada")
    ]
    costo_aprobadas = sum(v["api_equivalente_usd"] for v in aprobadas)
    costo_no_aprobadas = round(sum(v["api_equivalente_usd"] for v in no_aprobadas), 8)
    promedio_aprobada = round(costo_aprobadas / len(aprobadas), 8) if aprobadas else 0.0

    federacion = estado_suscripciones_y_guardas(filas_mes=filas, catalogo=cat, ahora_ts=ts_ref)
    costo_subs_declarado = float(federacion["costo_suscripciones_mensual_declarado_usd"])
    api_lista_mes = float(mes["api_equivalente_usd"])
    desembolso_mes = float(mes["desembolso_neto_usd"])

    # I16-4.4 (F5). Tres correcciones para que el ahorro no se infle ni se hunda:
    # 1) la suscripción se prorratea por la parte del mes ya transcurrida;
    # 2) en la vista de un tenant solo se le carga su parte, proporcional a su
    #    uso de las suscripciones (antes cada tenant cargaba el 100 %);
    # 3) lo asentado sin precio de catálogo no cuenta como ahorro y se lista.
    fraccion_mes = fraccion_mes_transcurrida(ts_ref)
    costo_subs_prorrateado = round(costo_subs_declarado * fraccion_mes, 8)
    ids_subs = {str(x["id"]) for x in federacion["suscripciones"]}
    filas_del_mes = [f for f in filas if float(f["created"] or 0.0) >= inicio_mes]
    uso_subs_vista = sum(
        float(f["api_equivalente_usd"] or 0.0) for f in filas_del_mes if str(f["modalidad_cobertura"] or "") in ids_subs
    )
    if tenant_id:
        uso_subs_global = sum(
            float(f["api_equivalente_usd"] or 0.0)
            for f in _consultar_filas_ledger_ventana(inicio_mes, ts_ref + 60)
            if str(f["modalidad_cobertura"] or "") in ids_subs
        )
        participacion = (uso_subs_vista / uso_subs_global) if uso_subs_global > 0.0 else 0.0
    else:
        participacion = 1.0
    participacion = max(0.0, min(1.0, participacion))
    costo_subs_asignado = round(costo_subs_prorrateado * participacion, 8)

    sin_precio_acc: dict[str, dict] = {}
    for f in filas_del_mes:
        if str(f["modalidad_cobertura"] or "") != MODALIDAD_SIN_PRECIO:
            continue
        clave_sp = f"{f['provider']}:{f['model']}"
        item_sp = sin_precio_acc.setdefault(
            clave_sp,
            {"provider": f["provider"], "model": f["model"], "operaciones": 0, "api_estimado_usd": 0.0, "desembolso_reportado_usd": 0.0},
        )
        item_sp["operaciones"] += 1
        item_sp["api_estimado_usd"] = round(item_sp["api_estimado_usd"] + float(f["api_equivalente_usd"] or 0.0), 8)
        item_sp["desembolso_reportado_usd"] = round(item_sp["desembolso_reportado_usd"] + float(f["desembolso_neto_usd"] or 0.0), 8)
    api_sin_precio = sum(v["api_estimado_usd"] for v in sin_precio_acc.values())
    neto_sin_precio = sum(v["desembolso_reportado_usd"] for v in sin_precio_acc.values())
    ahorro_bruto = round((api_lista_mes - api_sin_precio) - (desembolso_mes - neto_sin_precio), 8)
    ahorro_neto_real = round(ahorro_bruto - costo_subs_asignado, 8)

    return {
        "generado_ts": ts_ref,
        "catalogo": {
            "version": cat["version_catalogo"],
            "fecha_vigencia": cat["fecha_vigencia"],
            "moneda": cat["moneda"],
            "fuente_oficial_url": cat["fuente_oficial_url"],
        },
        "hoy": hoy,
        "mes": mes,
        "api_lista_equivalente_usd": api_lista_mes,
        "costo_suscripciones_mensual_declarado_usd": costo_subs_declarado,
        "fraccion_mes_transcurrida": round(fraccion_mes, 6),
        "costo_suscripciones_prorrateado_usd": costo_subs_prorrateado,
        "participacion_suscripciones": round(participacion, 6),
        "costo_suscripciones_asignado_usd": costo_subs_asignado,
        "ahorro_bruto_lista_vs_desembolso_usd": ahorro_bruto,
        "ahorro_neto_real_usd": ahorro_neto_real,
        "proveedores_sin_precio": sorted(sin_precio_acc.values(), key=lambda x: (-x["api_estimado_usd"], x["provider"], x["model"])),
        "presupuesto": presupuesto,
        "alerta_cloud_billing": ultima_alerta_cloud_billing(),
        "federacion_suscripciones": federacion,
        "economia_unitaria": {
            "tareas_con_costo": len(por_tarea_acc),
            "tareas_aprobadas": len(aprobadas),
            "costo_promedio_tarea_aprobada_usd": promedio_aprobada,
            "costo_tareas_no_aprobadas_usd": costo_no_aprobadas,
        },
        "por_modelo": sorted(por_modelo_acc.values(), key=lambda x: (-x["api_equivalente_usd"], x["model"])),
        "por_tarea": sorted(por_tarea_acc.values(), key=lambda x: -x["updated"])[: max(1, min(200, int(limite_tareas)))],
        "por_rol": sorted(por_rol_acc.values(), key=lambda x: -x["api_equivalente_usd"]),
        "por_proyecto": sorted(por_tenant_acc.values(), key=lambda x: -x["api_equivalente_usd"]),
    }


def estado_suscripcion_vibe(*, catalogo: dict | None = None, home_dir: Path | None = None) -> dict:
    """Decide si Mistral Vibe se cobra como suscripción plana o como API key de pago por uso (I16-4.4).

    Manda la declaración del catálogo (`suscripciones_planas[mistral_vibe].activa`):
    quien paga la suscripción lo sabe mejor que la forma de una credencial en
    disco. Solo si el catálogo no declara nada se recurre a la detección local,
    que mira `whoami_cache.json` y, si no existe, la presencia de
    `MISTRAL_API_KEY`. `origen` dice cuál de las dos se usó.
    """
    cat = catalogo or cargar_catalogo_precios()
    for item in cat.get("suscripciones_planas") or ():
        if isinstance(item, dict) and item.get("id") == "mistral_vibe" and isinstance(item.get("activa"), bool):
            return {
                "detectado": False,
                "mechanism": "declarado_en_catalogo",
                "has_paid_vibe_entitlement": bool(item["activa"]),
                "origen": "catalogo",
            }
    info = inspeccionar_modo_autenticacion_vibe(home_dir=home_dir)
    if info["detectado"]:
        tiene = bool(info["has_paid_vibe_entitlement"])
    else:
        tiene = not bool((os.getenv("MISTRAL_API_KEY") or "").strip())
    return {**info, "has_paid_vibe_entitlement": tiene, "origen": "deteccion_local"}


def inspeccionar_modo_autenticacion_vibe(*, home_dir: Path | None = None) -> dict:
    """Inspecciona whoami_cache.json de Mistral Vibe sin leer ni exponer llaves API ni correos.

    Describe solo lo que hay en esta máquina. La decisión de cobro la toma
    `estado_suscripcion_vibe`, donde prevalece el catálogo.
    """
    base = Path(home_dir) if home_dir is not None else Path.home()
    ruta = base / ".vibe" / "whoami_cache.json"
    if not ruta.is_file():
        return {"detectado": False, "mechanism": "desconocido", "has_paid_vibe_entitlement": False}
    try:
        raw = json.loads(ruta.read_text(encoding="utf-8"))
        info = raw.get("data") if isinstance(raw.get("data"), dict) else raw
        mec = str(info.get("auth_mechanism") or info.get("mechanism") or "api_key")
        ent = bool(info.get("has_paid_vibe_entitlement", False))
        return {"detectado": True, "mechanism": mec, "has_paid_vibe_entitlement": ent}
    except (OSError, ValueError):
        return {"detectado": False, "mechanism": "desconocido", "has_paid_vibe_entitlement": False}


_CAMPOS_BOLSA_CREDITOS = {
    "anthropic-api": ("anthropic_api_tope_preventivo_usd", "anthropic_api_creditos_mensuales_usd"),
    "openai-api": ("openai_api_tope_preventivo_usd", "openai_api_creditos_mensuales_usd"),
    "kaggle-ai-models": ("kaggle_ai_models_mensual_tope_preventivo_usd", "kaggle_ai_models_mensual_usd"),
    "modal-compute": ("modal_starter_tope_preventivo_usd", "modal_starter_creditos_mensuales_usd"),
    "deepgram-api": ("deepgram_tope_preventivo_usd", "deepgram_creditos_sin_caducidad_usd"),
    "e2b-sandbox": ("e2b_hobby_tope_preventivo_usd", "e2b_hobby_creditos_unicos_usd"),
    "gcp": ("gcp_creditos_mensuales_usd", "gcp_creditos_mensuales_usd"),
}
_BOLSAS_SIN_CADUCIDAD = frozenset({"deepgram-api", "e2b-sandbox"})


def _parametros_bolsa_creditos(prov_norm: str, bolsas: dict) -> tuple[float, float]:
    """Devuelve (tope preventivo, crédito total) de una bolsa de dinero, leídos del catálogo."""
    if prov_norm not in _CAMPOS_BOLSA_CREDITOS:
        raise ValueError(f"Bolsa de créditos API desconocida: {prov_norm!r}")
    campo_tope, campo_credito = _CAMPOS_BOLSA_CREDITOS[prov_norm]
    return float(bolsas[campo_tope]), float(bolsas[campo_credito])


def reservar_bolsa_creditos_api(
    proveedor_api: str,
    *,
    costo_peor_caso_usd: float,
    timeout_operacion_s: float | None = None,
    ahora_ts: float | None = None,
    catalogo: dict | None = None,
) -> dict:
    """Comprueba el tope de una bolsa de dinero y aparta el peor caso en una sola operación (I16-4.2).

    `verificar_tope_bolsa_creditos_api` solo lee: dos llamadas simultáneas ven
    el mismo saldo y las dos pasan. Esta función suma lo asentado en
    `cost_ledger` más lo apartado por operaciones en vuelo y, si cabe, aparta
    `costo_peor_caso_usd` dentro de la misma transacción.

    Quien llama asienta el costo real con `registrar_uso_y_costo` y después
    libera con `liberar_reserva_cuota_conector(reserva_id)`, también si la
    operación falla. Si el proceso muere, la reserva vence sola tras
    `ttl_reserva_segundos(timeout_operacion_s)`.

    La bolsa `gcp` no se aparta aquí: su consumo se mide por cobertura, no por
    proveedor, y sigue con `verificar_tope_bolsa_creditos_api`.
    """
    cat = catalogo or cargar_catalogo_precios()
    bolsas = cat.get("bolsas_creditos_api") if isinstance(cat.get("bolsas_creditos_api"), dict) else {}
    ts_ref = time.time() if ahora_ts is None else float(ahora_ts)
    prov_norm = (proveedor_api or "").strip().casefold()
    if prov_norm == "gcp":
        raise ValueError("La bolsa 'gcp' no admite reserva; usa verificar_tope_bolsa_creditos_api.")
    tope, credito_total = _parametros_bolsa_creditos(prov_norm, bolsas)
    desde_ventana = 0.0 if prov_norm in _BOLSAS_SIN_CADUCIDAD else inicio_mes_utc_ts(ts_ref)
    peor_caso = max(0.0, float(costo_peor_caso_usd))
    res = verificar_y_reservar_cuota_conector(
        prov_norm,
        tope_preventivo=tope,
        unidades=peor_caso,
        metrica="api_equivalente_usd",
        desde_ts=desde_ventana,
        ttl_reserva_s=ttl_reserva_segundos(timeout_operacion_s, catalogo=cat),
    )
    salida = {
        "proveedor_api": prov_norm,
        "creditos_mensuales_usd": credito_total,
        "tope_preventivo_usd": tope,
        "consumido_mes_usd": float(res["usado"]),
        "proyectado_usd": float(res["proyectado"]),
        "restante_preventivo_usd": float(res["restante_preventivo"]),
        "permitido": bool(res["permitido"]),
        "reserva_id": str(res.get("reserva_id") or ""),
        "reservado_usd": peor_caso if res["permitido"] else 0.0,
    }
    if "error_fail_closed" in res:
        salida["error_fail_closed"] = res["error_fail_closed"]
    return salida


def verificar_tope_bolsa_creditos_api(
    proveedor_api: str,
    *,
    costo_estimado_llamada_usd: float = 0.0,
    ahora_ts: float | None = None,
    catalogo: dict | None = None,
) -> dict:
    """Verifica topes preventivos duros vía SQL SUM directo y fail-closed para garantizar $0 tarjeta (U-3.5)."""
    cat = catalogo or cargar_catalogo_precios()
    bolsas = cat.get("bolsas_creditos_api") if isinstance(cat.get("bolsas_creditos_api"), dict) else {}
    ts_ref = time.time() if ahora_ts is None else float(ahora_ts)
    prov_norm = (proveedor_api or "").strip().casefold()
    desde_ventana = 0.0 if prov_norm in _BOLSAS_SIN_CADUCIDAD else inicio_mes_utc_ts(ts_ref)

    tope, credito_total = _parametros_bolsa_creditos(prov_norm, bolsas)

    try:
        if prov_norm == "gcp":
            gastado = round(
                _sumar_columna_ledger_sql(
                    columna="gcp_bruto_usd",
                    desde_ts=desde_ventana,
                    hasta_ts=ts_ref + 60,
                    prefijo_cobertura="gcp_",
                ),
                8,
            )
        else:
            gastado = round(
                _sumar_columna_ledger_sql(
                    columna="api_equivalente_usd",
                    desde_ts=desde_ventana,
                    hasta_ts=ts_ref + 60,
                    proveedor=prov_norm,
                ),
                8,
            )
    except Exception as exc:
        # Fail-closed: un fallo consultando cost_ledger jamás debe asumirse como $0 consumido
        return {
            "proveedor_api": prov_norm,
            "creditos_mensuales_usd": credito_total,
            "tope_preventivo_usd": tope,
            "consumido_mes_usd": tope,
            "proyectado_usd": round(tope + max(0.0, float(costo_estimado_llamada_usd)), 8),
            "restante_preventivo_usd": 0.0,
            "permitido": False,
            "error_fail_closed": type(exc).__name__,
        }

    proyectado = round(gastado + max(0.0, float(costo_estimado_llamada_usd)), 8)
    permitido = proyectado <= tope
    return {
        "proveedor_api": prov_norm,
        "creditos_mensuales_usd": credito_total,
        "tope_preventivo_usd": tope,
        "consumido_mes_usd": gastado,
        "proyectado_usd": proyectado,
        "restante_preventivo_usd": round(max(0.0, tope - gastado), 8),
        "permitido": permitido,
    }


def proveedores_bloqueados_por_guardas_cuota(
    *,
    modo_finops: str = "simulacion_paralela",
    task_id: str = "",
    turno: int = 1,
    ahora_ts: float | None = None,
    catalogo: dict | None = None,
) -> set[str]:
    """Conecta guardas_cuota de precios_modelos.json (grok_semanal, mistral_vibe API key) al Selector (U-3.5)."""
    cat = catalogo or cargar_catalogo_precios()
    guardas_cfg = cat.get("guardas_cuota") if isinstance(cat.get("guardas_cuota"), dict) else {}
    ts_ref = time.time() if ahora_ts is None else float(ahora_ts)
    tope_grok = float(guardas_cfg["grok_semanal_max_api_eq_usd"])
    tope_vibe_api = float(guardas_cfg["vibe_api_key_mensual_max_api_eq_usd"])

    try:
        gasto_grok_7d = _sumar_columna_ledger_sql(
            columna="api_equivalente_usd",
            desde_ts=ts_ref - (7 * 86400),
            hasta_ts=ts_ref + 60,
            modalidad_cobertura="xai_grok_build",
        )
        vibe_info = inspeccionar_modo_autenticacion_vibe()
        usa_vibe_api_key = (
            (vibe_info["detectado"] and not vibe_info["has_paid_vibe_entitlement"])
            or (not vibe_info["detectado"] and bool((os.getenv("MISTRAL_API_KEY") or "").strip()))
        )
        gasto_vibe_mes = (
            _sumar_columna_ledger_sql(
                columna="api_equivalente_usd",
                desde_ts=inicio_mes_utc_ts(ts_ref),
                hasta_ts=ts_ref + 60,
                proveedor="vibe",
            )
            if usa_vibe_api_key
            else 0.0
        )
    except Exception:
        return {"grok", "vibe"} if modo_finops == "aplicacion_activa" else set()

    en_guarda: set[str] = set()
    if gasto_grok_7d >= tope_grok:
        en_guarda.add("grok")
    if usa_vibe_api_key and gasto_vibe_mes >= tope_vibe_api:
        en_guarda.add("vibe")

    if en_guarda and task_id:
        senal = "FINOPS_ENFORCED_QUOTA_GUARD" if modo_finops == "aplicacion_activa" else "FINOPS_SIM_QUOTA_GUARD"
        llave = (task_id, modo_finops, senal + ":" + ",".join(sorted(en_guarda)))
        emitir = False
        with _POLITICA_LOCK:
            if llave not in _SENALES_EMITIDAS:
                _SENALES_EMITIDAS.add(llave)
                emitir = True
        if emitir:
            eventos.BUS.emitir(
                task_id,
                "DIAGNOSTIC_SIGNAL",
                {
                    "signal": senal,
                    "modo_finops": modo_finops,
                    "proveedores_en_guarda": sorted(en_guarda),
                    "bloqueados_efectivamente": sorted(en_guarda) if modo_finops == "aplicacion_activa" else [],
                },
                turno=int(turno or 1),
            )

    return en_guarda if modo_finops == "aplicacion_activa" else set()


def estado_suscripciones_y_guardas(
    *,
    filas_mes: list[dict] | None = None,
    catalogo: dict | None = None,
    ahora_ts: float | None = None,
    incluir_cuota_viva_mmx: bool = False,
) -> dict:
    """Consolida ahorro por cada una de las 9 suscripciones, las 3 bolsas de créditos ($400/mes) y guardas activas."""
    cat = catalogo or cargar_catalogo_precios()
    ts_ref = time.time() if ahora_ts is None else float(ahora_ts)
    inicio_mes = inicio_mes_utc_ts(ts_ref)
    filas = (
        [f for f in filas_mes if float(f.get("created") or 0.0) >= inicio_mes]
        if filas_mes is not None
        else _consultar_filas_ledger_ventana(inicio_mes, ts_ref + 60)
    )

    catalogo_subs: dict[str, dict] = {}
    for s in cat.get("suscripciones_planas") or ():
        if isinstance(s, dict) and s.get("id") and s["id"] not in catalogo_subs:
            catalogo_subs[s["id"]] = {
                "id": s["id"],
                "nombre": s.get("nombre") or s["id"],
                "costo_mensual_declarado_usd": float(s.get("costo_mensual_declarado_usd") or 0.0),
                "operaciones": 0,
                "total_tokens": 0,
                "ahorro_usd": 0.0,
                "api_equivalente_usd": 0.0,
            }

    gasto_grok_7d = 0.0
    gasto_vibe_mes = 0.0
    corte_7d = ts_ref - (7 * 86400)
    for f in filas:
        cob = str(f.get("modalidad_cobertura") or "")
        toks = (
            int(f.get("input_tokens") or 0)
            + int(f.get("output_tokens") or 0)
            + int(f.get("cache_read_tokens") or 0)
            + int(f.get("cache_write_tokens") or 0)
            + int(f.get("reasoning_tokens") or 0)
        )
        api_eq = float(f.get("api_equivalente_usd") or 0.0)
        ah = float(f.get("ahorro_ultra_usd") or 0.0)
        if cob in catalogo_subs:
            entry = catalogo_subs[cob]
            entry["operaciones"] += 1
            entry["total_tokens"] += toks
            entry["ahorro_usd"] = round(entry["ahorro_usd"] + ah, 8)
            entry["api_equivalente_usd"] = round(entry["api_equivalente_usd"] + api_eq, 8)
        if cob == "xai_grok_build" and float(f.get("created") or 0.0) >= corte_7d:
            gasto_grok_7d = round(gasto_grok_7d + api_eq, 8)
        if cob in ("mistral_vibe", "mistral_api_key_payg") or str(f.get("provider") or "").casefold() == "vibe":
            gasto_vibe_mes = round(gasto_vibe_mes + api_eq, 8)

    vibe_auth = estado_suscripcion_vibe(catalogo=cat)
    tope_grok = float(valor_catalogo("guardas_cuota", "grok_semanal_max_api_eq_usd", catalogo=cat))
    tope_vibe_api = float(valor_catalogo("guardas_cuota", "vibe_api_key_mensual_max_api_eq_usd", catalogo=cat))

    cuota_mmx = {"disponible": False, "consultada": False}
    if incluir_cuota_viva_mmx:
        from . import minimax_multimodal

        umbral_mm = int(valor_catalogo("guardas_cuota", "minimax_semanal_min_pct", catalogo=cat))
        cuota_mmx = {"consultada": True, **minimax_multimodal.consultar_cuota_minimax(umbral_alerta_semanal_pct=umbral_mm)}

    gasto_gcp_mes = round(
        sum(float(f.get("gcp_bruto_usd") or 0.0) for f in filas if str(f.get("modalidad_cobertura") or "").startswith("gcp_")),
        8,
    )
    gasto_claude_api = round(
        sum(float(f.get("api_equivalente_usd") or 0.0) for f in filas if str(f.get("provider") or "").casefold() == "anthropic-api"),
        8,
    )
    gasto_openai_api = round(
        sum(float(f.get("api_equivalente_usd") or 0.0) for f in filas if str(f.get("provider") or "").casefold() == "openai-api"),
        8,
    )
    inicio_dia = inicio_dia_utc_ts(ts_ref)
    gasto_kaggle_mes = round(
        sum(float(f.get("api_equivalente_usd") or 0.0) for f in filas if str(f.get("provider") or "").casefold() == "kaggle-ai-models"),
        8,
    )
    gasto_kaggle_dia = round(
        sum(
            float(f.get("api_equivalente_usd") or 0.0)
            for f in filas
            if str(f.get("provider") or "").casefold() == "kaggle-ai-models" and float(f.get("created") or 0.0) >= inicio_dia
        ),
        8,
    )
    gasto_modal_mes = round(
        sum(float(f.get("api_equivalente_usd") or 0.0) for f in filas if str(f.get("provider") or "").casefold() == "modal-compute"),
        8,
    )
    filas_acum = filas if filas_mes is not None else _consultar_filas_ledger_ventana(0.0, ts_ref + 60)
    gasto_deepgram_acum = round(
        sum(float(f.get("api_equivalente_usd") or 0.0) for f in filas_acum if str(f.get("provider") or "").casefold() == "deepgram-api"),
        8,
    )
    gasto_e2b_acum = round(
        sum(float(f.get("api_equivalente_usd") or 0.0) for f in filas_acum if str(f.get("provider") or "").casefold() == "e2b-sandbox"),
        8,
    )
    wolfram_cfg = cat.get("cuotas_wolfram") if isinstance(cat.get("cuotas_wolfram"), dict) else {}
    llamadas_wolfram_mes = sum(1 for f in filas if str(f.get("provider") or "").casefold() == "wolfram-alpha")
    tope_wolfram_mes = int(wolfram_cfg["llamadas_tope_preventivo"])
    limite_wolfram_free = int(wolfram_cfg["llamadas_mes_free"])
    from . import (
        cerebras_integracion,
        cohere_integracion,
        fred_integracion,
        groq_integracion,
        kaggle_integracion,
        nvidia_nim_integracion,
        tavily_integracion,
        tiingo_integracion,
    )

    estado_kg = kaggle_integracion.resumen_cuotas_computo_kaggle(ahora_ts=ts_ref)
    estado_gq = groq_integracion.resumen_cuotas_diarias_groq(ahora_ts=ts_ref, catalogo=cat)
    estado_cb = cerebras_integracion.resumen_cuota_diaria_cerebras(ahora_ts=ts_ref, catalogo=cat)
    estado_tv = tavily_integracion.estado_cuota_mensual_tavily(ahora_ts=ts_ref, catalogo=cat)
    estado_ch = cohere_integracion.estado_cuota_mensual_cohere(ahora_ts=ts_ref, catalogo=cat)
    estado_fr = fred_integracion.estado_cuota_mensual_fred(ahora_ts=ts_ref, catalogo=cat)
    estado_ti_raw = tiingo_integracion.estado_cuota_tiingo(ahora_ts=ts_ref, catalogo=cat)
    estado_ti = {k: v for k, v in estado_ti_raw.items() if k != "lista_simbolos_mes"}
    estado_nv = nvidia_nim_integracion.estado_cuota_mensual_nvidia_nim(ahora_ts=ts_ref, catalogo=cat)

    costo_subs_total = round(sum(float(v["costo_mensual_declarado_usd"]) for v in catalogo_subs.values()), 8)
    api_eq_subs_mes = round(sum(float(v["api_equivalente_usd"]) for v in catalogo_subs.values()), 8)

    return {
        "total_suscripciones_registradas": len(catalogo_subs),
        "costo_suscripciones_mensual_declarado_usd": costo_subs_total,
        "api_lista_equivalente_suscripciones_usd": api_eq_subs_mes,
        "ahorro_neto_suscripciones_usd": round(api_eq_subs_mes - costo_subs_total, 8),
        "suscripciones": list(catalogo_subs.values()),
        "bolsas_creditos_mensuales": {
            "gcp_100usd": {
                "credito_usd": float(valor_catalogo("bolsas_creditos_api", "gcp_creditos_mensuales_usd", catalogo=cat)),
                "consumido_usd": gasto_gcp_mes,
            },
            "anthropic_api_100usd": {
                "credito_usd": float(valor_catalogo("bolsas_creditos_api", "anthropic_api_creditos_mensuales_usd", catalogo=cat)),
                "tope_preventivo_usd": float(valor_catalogo("bolsas_creditos_api", "anthropic_api_tope_preventivo_usd", catalogo=cat)),
                "consumido_usd": gasto_claude_api,
            },
            "openai_api_200usd": {
                "credito_usd": float(valor_catalogo("bolsas_creditos_api", "openai_api_creditos_mensuales_usd", catalogo=cat)),
                "tope_preventivo_usd": float(valor_catalogo("bolsas_creditos_api", "openai_api_tope_preventivo_usd", catalogo=cat)),
                "consumido_usd": gasto_openai_api,
            },
            "kaggle_ai_models_100usd": {
                "credito_usd": float(valor_catalogo("bolsas_creditos_api", "kaggle_ai_models_mensual_usd", catalogo=cat)),
                "tope_preventivo_usd": float(valor_catalogo("bolsas_creditos_api", "kaggle_ai_models_mensual_tope_preventivo_usd", catalogo=cat)),
                "diario_credito_usd": float(valor_catalogo("bolsas_creditos_api", "kaggle_ai_models_diario_usd", catalogo=cat)),
                "diario_tope_preventivo_usd": float(valor_catalogo("bolsas_creditos_api", "kaggle_ai_models_diario_tope_preventivo_usd", catalogo=cat)),
                "consumido_hoy_usd": gasto_kaggle_dia,
                "consumido_usd": gasto_kaggle_mes,
            },
            "modal_starter_30usd": {
                "credito_usd": float(valor_catalogo("bolsas_creditos_api", "modal_starter_creditos_mensuales_usd", catalogo=cat)),
                "tope_preventivo_usd": float(valor_catalogo("bolsas_creditos_api", "modal_starter_tope_preventivo_usd", catalogo=cat)),
                "consumido_usd": gasto_modal_mes,
            },
            "deepgram_200usd_sin_caducidad": {
                "credito_usd": float(valor_catalogo("bolsas_creditos_api", "deepgram_creditos_sin_caducidad_usd", catalogo=cat)),
                "tope_preventivo_usd": float(valor_catalogo("bolsas_creditos_api", "deepgram_tope_preventivo_usd", catalogo=cat)),
                "consumido_acumulado_usd": gasto_deepgram_acum,
            },
            "e2b_hobby_100usd_unico": {
                "credito_usd": float(valor_catalogo("bolsas_creditos_api", "e2b_hobby_creditos_unicos_usd", catalogo=cat)),
                "tope_preventivo_usd": float(valor_catalogo("bolsas_creditos_api", "e2b_hobby_tope_preventivo_usd", catalogo=cat)),
                "consumido_acumulado_usd": gasto_e2b_acum,
            },
        },
        "guardas": {
            "grok_semanal": {
                "consumido_7d_api_eq_usd": gasto_grok_7d,
                "limite_7d_api_eq_usd": tope_grok,
                "en_guarda_preventiva": gasto_grok_7d >= tope_grok,
            },
            "mistral_vibe": {
                **vibe_auth,
                "consumido_mes_api_eq_usd": gasto_vibe_mes,
                "limite_modo_api_key_usd": tope_vibe_api,
                "en_guarda_preventiva": (not vibe_auth.get("has_paid_vibe_entitlement")) and (gasto_vibe_mes >= tope_vibe_api),
            },
            "minimax_explore": cuota_mmx,
            "kaggle_computo": estado_kg,
            "wolfram_alpha": {
                "usadas_mes": llamadas_wolfram_mes,
                "tope_preventivo_mes": tope_wolfram_mes,
                "limite_free_mes": limite_wolfram_free,
                "en_guarda_preventiva": llamadas_wolfram_mes >= tope_wolfram_mes,
            },
            "groq_lpu": estado_gq,
            "cerebras_cs3": estado_cb,
            "tavily_search": estado_tv,
            "cohere_rerank": estado_ch,
            "fred_macro": estado_fr,
            "tiingo_market": estado_ti,
            "nvidia_nim": estado_nv,
        },
    }


def generar_showback_focus(
    *,
    dias: int = 30,
    tenant_id: str = "",
    formato: str = "json",
    ahora_ts: float | None = None,
) -> dict | str:
    """Genera reporte Showback/Chargeback compatible con columnas FinOps FOCUS 1.1 (JSON o CSV seguro)."""
    ts_ref = time.time() if ahora_ts is None else float(ahora_ts)
    ventana_s = max(1, min(365, int(dias))) * 86400
    filas = _consultar_filas_ledger_ventana(ts_ref - ventana_s, ts_ref + 60, tenant_id=tenant_id)
    columnas = [
        "ChargePeriodStart",
        "CostCenterTenant",
        "TaskId",
        "Turno",
        "AgentRole",
        "ProviderName",
        "ResourceModel",
        "Familia",
        "Region",
        "PricingVersion",
        "TokenSource",
        "InputTokens",
        "OutputTokens",
        "CacheReadTokens",
        "ReasoningTokens",
        "ConsumedTokensTotal",
        "ListCostUSD",
        "BilledCostUSD",
        "EffectiveCostUSD",
        "UltraSavingsUSD",
        "CoverageMode",
        "BillingCurrency",
    ]
    registros_focus = []
    for f in reversed(filas):
        tot_tok = (
            int(f["input_tokens"] or 0)
            + int(f["output_tokens"] or 0)
            + int(f["cache_read_tokens"] or 0)
            + int(f["cache_write_tokens"] or 0)
            + int(f["reasoning_tokens"] or 0)
        )
        iso_ts = datetime.fromtimestamp(float(f["created"] or 0.0), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        registros_focus.append(
            {
                "ChargePeriodStart": iso_ts,
                "CostCenterTenant": f["tenant_id"] or "personal",
                "TaskId": f["task_id"],
                "Turno": int(f["turno"] or 1),
                "AgentRole": f["agent_role"],
                "ProviderName": f["provider"],
                "ResourceModel": f["model"],
                "Familia": f["familia"],
                "Region": f["region"],
                "PricingVersion": f["pricing_version"],
                "TokenSource": f["token_source"],
                "InputTokens": int(f["input_tokens"] or 0),
                "OutputTokens": int(f["output_tokens"] or 0),
                "CacheReadTokens": int(f["cache_read_tokens"] or 0),
                "ReasoningTokens": int(f["reasoning_tokens"] or 0),
                "ConsumedTokensTotal": tot_tok,
                "ListCostUSD": float(f["api_equivalente_usd"] or 0.0),
                "BilledCostUSD": float(f["gcp_bruto_usd"] or 0.0),
                "EffectiveCostUSD": float(f["desembolso_neto_usd"] or 0.0),
                "UltraSavingsUSD": float(f["ahorro_ultra_usd"] or 0.0),
                "CoverageMode": f["modalidad_cobertura"],
                "BillingCurrency": "USD",
            }
        )

    if formato.casefold() == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(columnas)
        for item in registros_focus:
            writer.writerow([_celda_csv_segura(item[c]) for c in columnas])
        return buf.getvalue()

    return {
        "esquema": "FOCUS-1.1",
        "ventana_dias": max(1, min(365, int(dias))),
        "tenant_filtro": tenant_id or "todos",
        "registros": len(registros_focus),
        "columnas": columnas,
        "filas": registros_focus,
    }


def auditar_suscripciones_locales() -> dict:
    """Inspecciona de forma segura (0 llaves/PII) los CLIs detectados en el host y el entitlement real de Mistral Vibe."""
    from . import proveedores

    cat = cargar_catalogo_precios()
    vibe_real = inspeccionar_modo_autenticacion_vibe()
    vibe_cobro = estado_suscripcion_vibe(catalogo=cat)
    clis_binarios: dict[str, dict] = {}
    for r in proveedores.RUTAS.values():
        if r.cli not in clis_binarios:
            clis_binarios[r.cli] = {
                "cli": r.cli,
                "version_esperada": r.version,
                "detectado": bool(r.binario),
                "perfiles": 0,
            }
        clis_binarios[r.cli]["perfiles"] += 1

    subs_rep = []
    vistos = set()
    for s in cat.get("suscripciones_planas") or ():
        if not isinstance(s, dict) or not s.get("id") or s["id"] in vistos:
            continue
        vistos.add(s["id"])
        cli_s = str(s.get("cli") or "")
        item_s = {
            "id": s["id"],
            "nombre": s.get("nombre") or s["id"],
            "cli": cli_s,
            "costo_mensual_declarado_usd": float(s.get("costo_mensual_declarado_usd") or 0.0),
            "binario_detectado": bool(clis_binarios.get(cli_s, {}).get("detectado")),
        }
        if s["id"] == "mistral_vibe":
            item_s["entitlement_host"] = vibe_real
            item_s["tarificacion_efectiva_host"] = (
                "mistral_vibe_suscripcion_plana"
                if vibe_real.get("has_paid_vibe_entitlement")
                else "mistral_api_key_payg"
            )
            # Lo que OR27 aplica de verdad al asentar costos, y de dónde sale.
            item_s["tarificacion_aplicada"] = (
                "mistral_vibe_suscripcion_plana" if vibe_cobro["has_paid_vibe_entitlement"] else "mistral_api_key_payg"
            )
            item_s["origen_tarificacion_aplicada"] = vibe_cobro["origen"]
        subs_rep.append(item_s)

    return {
        "catalogo_version": cat["version_catalogo"],
        "suscripciones": subs_rep,
        "clis": list(sorted(clis_binarios.values(), key=lambda x: x["cli"])),
        "mistral_vibe_host": vibe_real,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Utilidad FinOps FOCUS 1.1 de OR27.")
    parser.add_argument(
        "--auditar-suscripciones",
        action="store_true",
        help="Inspecciona el estado real de los CLIs locales y el entitlement de Mistral Vibe sin exponer credenciales.",
    )
    args_cli = parser.parse_args()
    if args_cli.auditar_suscripciones:
        print(json.dumps(auditar_suscripciones_locales(), ensure_ascii=False, indent=2))
    else:
        cat_ok = cargar_catalogo_precios()
        print(json.dumps({"ok": True, "version_catalogo": cat_ok["version_catalogo"]}, ensure_ascii=False))
