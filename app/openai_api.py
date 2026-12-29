"""Puente HTTPS seguro a créditos mensuales de OpenAI API ($200 USD/mes · tope duro $190) — Capacidad 7.4.2.

Reglas estrictas de arquitectura y almacenamiento (`ADR-015` / Principio 4):
1. Custodia `or27-openai-api-credits-key` exclusivamente en Google Cloud Secret Manager.
2. Verifica síncronamente el tope duro de `$190.00 USD/mes` antes de cualquier llamada (`$0.00` cargo a tarjeta).
3. `/v1/files` (100 GB brutos gratuitos) se usa SOLO como staging efímero con borrado inmediato garantizado
   (`DELETE /v1/files/{id}` en `finally:`), y bloquea mecánicamente crear `Vector Stores > 1 GiB` para evitar el cargo
   de `$0.10/GB/día` (GCS + Cloud SQL `pgvector` + Google Drive 30 TB permanecen como único almacén permanente).
"""
import json
import urllib.error
import urllib.request
import uuid

from . import finops, secretos_gcp
from .seguridad_gcp import ErrorSeguridadGCP

SECRETO_OPENAI_API_CREDITS = "or27-openai-api-credits-key"
ENDPOINT_OPENAI_RESPONSES = "https://api.openai.com/v1/responses"
ENDPOINT_OPENAI_FILES = "https://api.openai.com/v1/files"
# Timeouts HTTP de cada tramo; la reserva de la bolsa cubre la suma de los tramos que la llamada usa.
TIMEOUT_OPENAI_SUBIDA_S = 60
TIMEOUT_OPENAI_RESPONSES_S = 120
TIMEOUT_OPENAI_BORRADO_S = 20


def _limite_gratuito_vector_store_bytes() -> int:
    return int(finops.valor_catalogo("bolsas_creditos_api", "openai_vector_store_free_max_bytes"))


class ErrorOpenAICredits(RuntimeError):
    """Error operativo sanitizado sin exponer llaves API."""


def validar_staging_vector_store(bytes_totales: int) -> None:
    """Bloquea mecánicamente indexar > 1 GiB en OpenAI Vector Stores para evitar cargos de $0.10/GB/día."""
    if int(bytes_totales or 0) > _limite_gratuito_vector_store_bytes():
        raise ErrorOpenAICredits(
            f"Bloqueado: {bytes_totales} bytes supera la capa gratuita de 1 GiB en OpenAI Vector Stores. Usa Cloud SQL pgvector + GCS."
        )


def ejecutar_responses_estructurado(
    *,
    prompt: str,
    esquema_json: dict,
    nombre_esquema: str = "or27_response",
    modelo: str = "gpt-6.3-astra",
    background: bool = False,
    archivo_efimero: tuple[str, bytes] | None = None,
    task_id: str = "",
    gestor_secretos: secretos_gcp.GestorSecretosGCP | None = None,
    files_transport=None,
    responses_transport=None,
) -> dict:
    """Invoca OpenAI Responses API (`strict: true`) limpiando cualquier archivo efímero de `/v1/files` en `finally:`.

    Antes de llamar aparta el costo estimado en la bolsa mensual con una reserva atómica
    (`finops.reservar_bolsa_creditos_api`) y la libera siempre al terminar, también si la llamada falla.
    """
    est_in = finops.estimar_tokens_texto(prompt)
    if archivo_efimero is not None:
        validar_staging_vector_store(len(archivo_efimero[1]))
        est_in += max(1, len(archivo_efimero[1]) // 4)

    pre_calc = finops.calcular_costo_operacion(
        proveedor_cli="openai-api",
        modelo=modelo,
        familia="openai",
        input_tokens=est_in,
        output_tokens=2048,
    )
    timeout_total_s = TIMEOUT_OPENAI_RESPONSES_S
    if archivo_efimero is not None:
        timeout_total_s += TIMEOUT_OPENAI_SUBIDA_S + TIMEOUT_OPENAI_BORRADO_S
    guarda = finops.reservar_bolsa_creditos_api(
        "openai-api",
        costo_peor_caso_usd=pre_calc["api_equivalente_usd"],
        timeout_operacion_s=timeout_total_s,
    )
    if not guarda["permitido"]:
        raise ErrorOpenAICredits(
            f"Tope preventivo de créditos OpenAI API alcanzado (${guarda['consumido_mes_usd']:.2f} / ${guarda['tope_preventivo_usd']:.2f} USD). $0 cargo a tarjeta."
        )
    try:
        return _ejecutar_responses_con_reserva(
            prompt=prompt,
            esquema_json=esquema_json,
            nombre_esquema=nombre_esquema,
            modelo=modelo,
            background=background,
            archivo_efimero=archivo_efimero,
            est_in=est_in,
            task_id=task_id,
            gestor_secretos=gestor_secretos,
            files_transport=files_transport,
            responses_transport=responses_transport,
        )
    finally:
        # El costo real ya quedó en cost_ledger (o la llamada falló): la reserva deja de hacer falta.
        finops.liberar_reserva_cuota_conector(guarda["reserva_id"])


def _ejecutar_responses_con_reserva(
    *,
    prompt: str,
    esquema_json: dict,
    nombre_esquema: str,
    modelo: str,
    background: bool,
    archivo_efimero: tuple[str, bytes] | None,
    est_in: int,
    task_id: str,
    gestor_secretos: secretos_gcp.GestorSecretosGCP | None,
    files_transport,
    responses_transport,
) -> dict:
    """Cuerpo de la llamada a Responses API; quien llama ya apartó el costo y libera la reserva al volver."""
    api_key = ""
    g = gestor_secretos or secretos_gcp.GESTOR_SECRETOS
    if files_transport is None or responses_transport is None:
        try:
            api_key = g.obtener_texto(SECRETO_OPENAI_API_CREDITS)
        except (secretos_gcp.ErrorSecretManagerGCP, ErrorSeguridadGCP) as exc:
            raise ErrorOpenAICredits("Secreto or27-openai-api-credits-key no disponible en Secret Manager.") from exc

    file_id_subido = ""
    archivo_borrado = False
    try:
        if archivo_efimero is not None:
            nombre_f, bytes_f = archivo_efimero
            if files_transport is not None:
                res_up = files_transport("UPLOAD", nombre_f, bytes_f)
                file_id_subido = str(res_up["id"])
            else:
                boundary = "----OR27Boundary" + uuid.uuid4().hex
                cuerpo = (
                    f"--{boundary}\r\nContent-Disposition: form-data; name=\"purpose\"\r\n\r\nuser_data\r\n"
                    f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{nombre_f}\"\r\n"
                    f"Content-Type: application/octet-stream\r\n\r\n"
                ).encode("utf-8") + bytes(bytes_f) + f"\r\n--{boundary}--\r\n".encode("utf-8")
                req_up = urllib.request.Request(
                    ENDPOINT_OPENAI_FILES,
                    data=cuerpo,
                    method="POST",
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": f"multipart/form-data; boundary={boundary}"},
                )
                with urllib.request.urlopen(req_up, timeout=TIMEOUT_OPENAI_SUBIDA_S) as r_up:
                    file_id_subido = str(json.loads(r_up.read().decode("utf-8"))["id"])

        bloques_input: list[dict] = [{"type": "input_text", "text": prompt}]
        if file_id_subido:
            bloques_input.insert(0, {"type": "input_file", "file_id": file_id_subido})

        payload = {
            "model": modelo,
            "background": bool(background),
            "input": [{"role": "user", "content": bloques_input}],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": nombre_esquema,
                    "strict": True,
                    "schema": esquema_json,
                }
            },
        }

        if responses_transport is not None:
            resp_json = responses_transport(payload)
        else:
            req_r = urllib.request.Request(
                ENDPOINT_OPENAI_RESPONSES,
                data=json.dumps(payload).encode("utf-8"),
                method="POST",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            )
            try:
                with urllib.request.urlopen(req_r, timeout=TIMEOUT_OPENAI_RESPONSES_S) as r_res:
                    resp_json = json.loads(r_res.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                if exc.code in (401, 403):
                    g.notificar_fallo_autenticacion(SECRETO_OPENAI_API_CREDITS, exc.code)
                raise ErrorOpenAICredits(f"OpenAI Responses API devolvió HTTP {exc.code}.") from None
    finally:
        if file_id_subido:
            if files_transport is not None:
                files_transport("DELETE", file_id_subido, b"")
                archivo_borrado = True
            elif api_key:
                try:
                    req_del = urllib.request.Request(
                        f"{ENDPOINT_OPENAI_FILES}/{file_id_subido}",
                        method="DELETE",
                        headers={"Authorization": f"Bearer {api_key}"},
                    )
                    with urllib.request.urlopen(req_del, timeout=TIMEOUT_OPENAI_BORRADO_S):
                        archivo_borrado = True
                except Exception:
                    archivo_borrado = False

    texto_out = str(resp_json.get("output_text") or "")
    if not texto_out:
        for item in resp_json.get("output") or ():
            if isinstance(item, dict):
                for c in item.get("content") or ():
                    if isinstance(c, dict) and isinstance(c.get("text"), str):
                        texto_out += c["text"]
    datos = json.loads(texto_out) if texto_out.strip() else {}
    toks = finops.extraer_tokens_dict_uso(resp_json.get("usage") if isinstance(resp_json, dict) else None)
    reg_costo = None
    if task_id:
        reg_costo = finops.registrar_uso_y_costo(
            task_id=task_id,
            agent_role="openai_responses",
            proveedor_cli="openai-api",
            modelo=modelo,
            familia="openai",
            token_source="exact" if toks["exacto"] else "estimated",
            input_tokens=toks["input"] if toks["exacto"] else est_in,
            output_tokens=toks["output"] if toks["exacto"] else finops.estimar_tokens_texto(texto_out),
            cache_read_tokens=toks["cache_read"],
            reasoning_tokens=toks["reasoning"],
            emitir_sse=False,
        )
    return {
        "modelo": modelo,
        "datos": datos,
        "file_id_efimero": file_id_subido,
        "staging_limpiado": archivo_borrado if file_id_subido else True,
        "finops": reg_costo,
    }
