"""Cascada documental de 3 escalones y cliente `Mistral OCR 4.1` (`mistral-ocr-latest`) — Capacidad 7.3.1.

Cascada `ADR-015` Regla 4 (de menor a mayor especialidad y costo):
1. Escalón 1 (`markitdown_local_0usd`): `.docx`, `.xlsx`, `.pptx`, `.csv`, `.md` y `.pdf` digitales con densidad >= 50 chars/pág.
2. Escalón 2 (`mistral_ocr_4_1`): `.pdf` escaneados (< 50 chars/pág), tablas multicelda complejas o fórmulas LaTeX,
   protegido por tope mensual duro de páginas (`mistral_ocr_tope_paginas_mes = 1000` en `inventario/precios_modelos.json`)
   y llave custodiada en Secret Manager (`or27-mistral-vibe-key`).
3. Escalón 3 (`anthropic_citations_forense`): auditorías legales/regulatorias que exigen citas verificables por carácter/página.
"""
import base64
import json
from pathlib import Path
import re
import threading
import urllib.error
import urllib.request

from . import finops, perfiles_mcp, secretos_gcp
from .seguridad_gcp import ErrorSeguridadGCP

SECRETO_MISTRAL_KEY = "or27-mistral-vibe-key"
ENDPOINT_MISTRAL_OCR = "https://api.mistral.ai/v1/ocr"
MODELO_MISTRAL_OCR = "mistral-ocr-latest"
_OCR_LOCK = threading.Lock()
_PAGINAS_MES_MEMORIA: dict[str, int] = {}


class ErrorMistralOCR(RuntimeError):
    """Error operativo sanitizado sin exponer llaves API."""


def clasificar_escalon_documento(
    ruta: str,
    *,
    texto_local_extraido: str = "",
    num_paginas: int = 1,
    contiene_tablas_complejas_o_latex: bool = False,
    exige_citas_forenses: bool = False,
) -> dict:
    """Decide determinísticamente qué escalón documental usar sin desperdiciar cuota OCR ni créditos API."""
    if exige_citas_forenses:
        return {
            "escalon": 3,
            "motor": "anthropic_citations_forense",
            "motivo": "La tarea exige dictamen forense con citas verificables por carácter/página.",
        }

    ext = Path(ruta or "").suffix.casefold()
    paginas = max(1, int(num_paginas or 1))
    densidad = len((texto_local_extraido or "").strip()) / paginas
    tiene_latex = contiene_tablas_complejas_o_latex or bool(re.search(r"\\(?:frac|sum|int|begin\{tabular\})", texto_local_extraido or ""))

    if ext == ".pdf" and (densidad < 50 or tiene_latex):
        return {
            "escalon": 2,
            "motor": "mistral_ocr_4_1",
            "motivo": f"PDF escaneado o con tablas complejas/LaTeX (densidad={densidad:.1f} chars/pág).",
        }

    return {
        "escalon": 1,
        "motor": "markitdown_local_0usd",
        "motivo": "Documento Office o PDF digital limpio convertible localmente a $0.00.",
    }


def _clave_mes_actual() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y-%m")


def paginas_ocr_consumidas_mes(clave_mes: str | None = None) -> int:
    mes = clave_mes or _clave_mes_actual()
    with _OCR_LOCK:
        return int(_PAGINAS_MES_MEMORIA.get(mes, 0))


def reiniciar_contador_paginas_ocr_test() -> None:
    with _OCR_LOCK:
        _PAGINAS_MES_MEMORIA.clear()


def procesar_pdf_mistral_ocr(
    pdf_bytes: bytes,
    *,
    nombre_archivo: str = "documento.pdf",
    paginas_estimadas: int = 1,
    task_id: str = "",
    gestor_secretos: secretos_gcp.GestorSecretosGCP | None = None,
    http_transport=None,
) -> dict:
    """Procesa un PDF escaneado/LaTeX con `Mistral OCR 4.1`, respetando el tope mensual duro de páginas y escudo `nonce`."""
    if not pdf_bytes or not bytes(pdf_bytes).startswith(b"%PDF"):
        raise ErrorMistralOCR("El contenido recibido no es un archivo PDF válido (%PDF).")

    cat = finops.cargar_catalogo_precios()
    guardas = cat.get("guardas_cuota") if isinstance(cat.get("guardas_cuota"), dict) else {}
    tope_mes = int(guardas.get("mistral_ocr_tope_paginas_mes", 1000))
    tarifa_1000 = float(guardas.get("mistral_ocr_por_1000_paginas_usd", 4.0))

    mes = _clave_mes_actual()
    pags_req = max(1, int(paginas_estimadas or 1))
    with _OCR_LOCK:
        usadas = int(_PAGINAS_MES_MEMORIA.get(mes, 0))
        if usadas + pags_req > tope_mes:
            raise ErrorMistralOCR(
                f"Tope mensual preventivo de Mistral OCR 4.1 alcanzado ({usadas}/{tope_mes} páginas en {mes})."
            )

    payload = {
        "model": MODELO_MISTRAL_OCR,
        "document": {
            "type": "document_url",
            "document_url": "data:application/pdf;base64," + base64.b64encode(bytes(pdf_bytes)).decode("ascii"),
        },
        "include_image_base64": False,
    }

    if http_transport is not None:
        respuesta = http_transport(payload)
    else:
        g = gestor_secretos or secretos_gcp.GESTOR_SECRETOS
        try:
            api_key = g.obtener_texto(SECRETO_MISTRAL_KEY)
        except (secretos_gcp.ErrorSecretManagerGCP, ErrorSeguridadGCP) as exc:
            raise ErrorMistralOCR("Credencial or27-mistral-vibe-key no configurada en Secret Manager.") from exc
        req = urllib.request.Request(
            ENDPOINT_MISTRAL_OCR,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                respuesta = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                g.notificar_fallo_autenticacion(SECRETO_MISTRAL_KEY, exc.code)
            raise ErrorMistralOCR(f"Mistral OCR 4.1 devolvió HTTP {exc.code}.") from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ErrorMistralOCR(f"Fallo de red invocando Mistral OCR 4.1 ({type(exc).__name__}).") from None

    paginas_resp = respuesta.get("pages") if isinstance(respuesta, dict) else []
    if not isinstance(paginas_resp, list):
        paginas_resp = []
    pags_reales = max(1, len(paginas_resp) or pags_req)
    with _OCR_LOCK:
        _PAGINAS_MES_MEMORIA[mes] = int(_PAGINAS_MES_MEMORIA.get(mes, 0)) + pags_reales

    md_unido = "\n\n".join(
        f"<!-- Página {int(p.get('index', idx)) + 1} -->\n{str(p.get('markdown') or '').strip()}"
        for idx, p in enumerate(paginas_resp)
        if isinstance(p, dict)
    ).strip()
    costo_ocr = round((pags_reales / 1000.0) * tarifa_1000, 6)
    if task_id:
        finops.registrar_uso_y_costo(
            task_id=task_id,
            agent_role="ocr_especialista",
            proveedor_cli="vibe",
            modelo=MODELO_MISTRAL_OCR,
            familia="mistral",
            token_source="exact",
            costo_reportado_proveedor_usd=costo_ocr,
            emitir_sse=False,
        )

    blindado = perfiles_mcp.blindar_respuesta_conector_externo(md_unido, conector=f"mistral_ocr:{nombre_archivo}")
    return {
        "modelo": MODELO_MISTRAL_OCR,
        "paginas_procesadas": pags_reales,
        "paginas_acumuladas_mes": paginas_ocr_consumidas_mes(mes),
        "tope_paginas_mes": tope_mes,
        "api_equivalente_usd": costo_ocr,
        "markdown": md_unido,
        "sobre_seguro": blindado["sobre_seguro"],
        "riesgo_inyeccion": blindado["riesgo_inyeccion"],
    }
