"""Embeddings en la nube con gemini-embedding-001 (Vertex AI, 768 dimensiones MRL) usando credenciales DPAPI."""
import os

from . import seguridad_gcp

MODELO_GCP = "gemini-embedding-001"
DIMENSIONES_GCP = 768
LOTE_MAXIMO = 64


def disponible_gcp() -> tuple[bool, str]:
    if os.getenv("OR27_EMBEDDINGS", "auto").lower() in ("0", "false", "no", "off"):
        return False, "desactivados"
    try:
        seguridad_gcp.cargar_config_gcp()
        if not seguridad_gcp.ruta_secreto_gcp().is_file():
            return False, "credencial_ausente"
        import google.genai  # noqa: F401
    except Exception as exc:
        return False, f"no_disponible:{type(exc).__name__}"
    return True, "disponible"


def _cliente_genai():
    from google import genai

    cfg = seguridad_gcp.cargar_config_gcp()
    creds = seguridad_gcp.credenciales_gcp()
    return genai.Client(vertexai=True, project=cfg.project_id, location=cfg.region, credentials=creds)


def generar_vectores(textos: list[str], tarea: str = "RETRIEVAL_DOCUMENT", dimensiones: int = DIMENSIONES_GCP) -> list[list[float]]:
    """Genera embeddings de 768 dimensiones en lotes mediante Vertex AI (cubierto por créditos GCP)."""
    if not textos:
        return []
    from google.genai import types

    cliente = _cliente_genai()
    salida: list[list[float]] = []
    for inicio in range(0, len(textos), LOTE_MAXIMO):
        bloque = textos[inicio:inicio + LOTE_MAXIMO]
        resp = cliente.models.embed_content(
            model=MODELO_GCP,
            contents=bloque,
            config=types.EmbedContentConfig(task_type=tarea, output_dimensionality=dimensiones),
        )
        for item in resp.embeddings:
            valores = list(item.values)
            if len(valores) != dimensiones:
                raise ValueError(f"Dimensión inesperada de {MODELO_GCP}: {len(valores)} != {dimensiones}")
            salida.append(valores)
    return salida


def vector_consulta_gcp(texto: str, dimensiones: int = DIMENSIONES_GCP) -> list[float]:
    vectores = generar_vectores([texto], tarea="RETRIEVAL_QUERY", dimensiones=dimensiones)
    return vectores[0]
