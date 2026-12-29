"""Puente HTTPS seguro a créditos mensuales de Anthropic API ($100 USD/mes · tope duro $95) — Capacidad 7.4.2.

Habilita `Anthropic Citations API` para dictámenes forenses/regulatorios sobre documentos y PDFs con citas
verificables por carácter o página (`citas_verificadas.json`), custodiando `or27-anthropic-api-credits-key`
exclusivamente en Google Cloud Secret Manager.
"""
import base64
import json
import urllib.error
import urllib.request

from . import finops, secretos_gcp
from .seguridad_gcp import ErrorSeguridadGCP

SECRETO_ANTHROPIC_API_CREDITS = "or27-anthropic-api-credits-key"
ENDPOINT_ANTHROPIC_MESSAGES = "https://api.anthropic.com/v1/messages"
VERSION_ANTHROPIC_API = "2023-06-01"
# Timeout HTTP de la llamada a Messages; la reserva de la bolsa vive al menos este plazo más el margen del catálogo.
TIMEOUT_ANTHROPIC_MESSAGES_S = 90


class ErrorAnthropicCredits(RuntimeError):
    """Error operativo sanitizado sin exponer llaves API."""


def dictaminar_documento_con_citas(
    *,
    pregunta: str,
    documento_texto_o_pdf: str | bytes,
    titulo_documento: str = "documento_auditado",
    es_pdf: bool = False,
    modelo: str = "claude-sonnet-5-6",
    max_tokens: int = 2048,
    task_id: str = "",
    gestor_secretos: secretos_gcp.GestorSecretosGCP | None = None,
    http_transport=None,
) -> dict:
    """Invoca Anthropic Citations API apartando el peor caso de la llamada en la bolsa de $95 USD/mes antes de llamar.

    La reserva es atómica (`finops.reservar_bolsa_creditos_api`): dos llamadas simultáneas no pueden gastar
    el mismo saldo. Se libera siempre al terminar, también si la llamada falla.
    """
    # El peor caso usa el mismo `max_tokens` acotado que viaja en el payload.
    max_tokens_efectivo = max(256, min(16384, int(max_tokens)))
    est_in = (len(documento_texto_o_pdf) // 4) if isinstance(documento_texto_o_pdf, (bytes, bytearray)) else finops.estimar_tokens_texto(str(documento_texto_o_pdf))
    pre_calc = finops.calcular_costo_operacion(
        proveedor_cli="anthropic-api",
        modelo=modelo,
        familia="claude",
        input_tokens=est_in + finops.estimar_tokens_texto(pregunta),
        output_tokens=max_tokens_efectivo,
    )
    guarda = finops.reservar_bolsa_creditos_api(
        "anthropic-api",
        costo_peor_caso_usd=pre_calc["api_equivalente_usd"],
        timeout_operacion_s=TIMEOUT_ANTHROPIC_MESSAGES_S,
    )
    if not guarda["permitido"]:
        raise ErrorAnthropicCredits(
            f"Tope preventivo de créditos Anthropic API alcanzado (${guarda['consumido_mes_usd']:.2f} / ${guarda['tope_preventivo_usd']:.2f} USD). $0 cargo a tarjeta."
        )
    try:
        return _dictaminar_con_reserva(
            pregunta=pregunta,
            documento_texto_o_pdf=documento_texto_o_pdf,
            titulo_documento=titulo_documento,
            es_pdf=es_pdf,
            modelo=modelo,
            max_tokens_efectivo=max_tokens_efectivo,
            est_in=est_in,
            task_id=task_id,
            gestor_secretos=gestor_secretos,
            http_transport=http_transport,
        )
    finally:
        # El costo real ya quedó en cost_ledger (o la llamada falló): la reserva deja de hacer falta.
        finops.liberar_reserva_cuota_conector(guarda["reserva_id"])


def _dictaminar_con_reserva(
    *,
    pregunta: str,
    documento_texto_o_pdf: str | bytes,
    titulo_documento: str,
    es_pdf: bool,
    modelo: str,
    max_tokens_efectivo: int,
    est_in: int,
    task_id: str,
    gestor_secretos: secretos_gcp.GestorSecretosGCP | None,
    http_transport,
) -> dict:
    """Cuerpo de la llamada a Citations API; quien llama ya apartó el peor caso y libera la reserva al volver."""
    if es_pdf:
        raw_pdf = documento_texto_o_pdf if isinstance(documento_texto_o_pdf, (bytes, bytearray)) else str(documento_texto_o_pdf).encode("utf-8")
        fuente_doc = {
            "type": "base64",
            "media_type": "application/pdf",
            "data": base64.b64encode(bytes(raw_pdf)).decode("ascii"),
        }
    else:
        texto_doc = documento_texto_o_pdf.decode("utf-8", "replace") if isinstance(documento_texto_o_pdf, (bytes, bytearray)) else str(documento_texto_o_pdf)
        fuente_doc = {
            "type": "text",
            "media_type": "text/plain",
            "data": texto_doc,
        }

    payload = {
        "model": modelo,
        "max_tokens": max_tokens_efectivo,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "document",
                        "source": fuente_doc,
                        "title": titulo_documento[:120],
                        "citations": {"enabled": True},
                    },
                    {"type": "text", "text": pregunta},
                ],
            }
        ],
    }

    if http_transport is not None:
        resp_json = http_transport(payload)
    else:
        g = gestor_secretos or secretos_gcp.GESTOR_SECRETOS
        try:
            api_key = g.obtener_texto(SECRETO_ANTHROPIC_API_CREDITS)
        except (secretos_gcp.ErrorSecretManagerGCP, ErrorSeguridadGCP) as exc:
            raise ErrorAnthropicCredits("Secreto or27-anthropic-api-credits-key no disponible en Secret Manager.") from exc
        req = urllib.request.Request(
            ENDPOINT_ANTHROPIC_MESSAGES,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={
                "x-api-key": api_key,
                "anthropic-version": VERSION_ANTHROPIC_API,
                "content-type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_ANTHROPIC_MESSAGES_S) as resp:
                resp_json = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                g.notificar_fallo_autenticacion(SECRETO_ANTHROPIC_API_CREDITS, exc.code)
            raise ErrorAnthropicCredits(f"Anthropic Citations API devolvió HTTP {exc.code}.") from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ErrorAnthropicCredits(f"Error de red contactando Anthropic API ({type(exc).__name__}).") from None

    bloques = resp_json.get("content") if isinstance(resp_json, dict) else []
    texto_respuesta: list[str] = []
    citas_verificadas: list[dict] = []
    for b in bloques or ():
        if not isinstance(b, dict) or b.get("type") != "text":
            continue
        texto_respuesta.append(str(b.get("text") or ""))
        for c in b.get("citations") or ():
            if isinstance(c, dict):
                citas_verificadas.append(
                    {
                        "cita_literal": str(c.get("cited_text") or ""),
                        "documento": str(c.get("document_title") or titulo_documento),
                        "tipo_ubicacion": str(c.get("type") or "char_location"),
                        "inicio": int(c.get("start_char_index") or c.get("start_page_number") or 0),
                        "fin": int(c.get("end_char_index") or c.get("end_page_number") or 0),
                    }
                )

    toks = finops.extraer_tokens_dict_uso(resp_json.get("usage") if isinstance(resp_json, dict) else None)
    reg_costo = None
    if task_id:
        reg_costo = finops.registrar_uso_y_costo(
            task_id=task_id,
            agent_role="citations_forense",
            proveedor_cli="anthropic-api",
            modelo=modelo,
            familia="claude",
            token_source="exact" if toks["exacto"] else "estimated",
            input_tokens=toks["input"] if toks["exacto"] else est_in,
            output_tokens=toks["output"] if toks["exacto"] else finops.estimar_tokens_texto("".join(texto_respuesta)),
            cache_read_tokens=toks["cache_read"],
            cache_write_tokens=toks["cache_write"],
            emitir_sse=False,
        )

    return {
        "modelo": modelo,
        "respuesta": "".join(texto_respuesta).strip(),
        "total_citas": len(citas_verificadas),
        "citas_verificadas": citas_verificadas,
        "finops": reg_costo,
    }
