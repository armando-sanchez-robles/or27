"""Desacoplamiento de flujos específicos como estrategias/plugins fuera del núcleo, manteniendo planificador -> ejecutor -> verificador."""
from dataclasses import dataclass
import re
from typing import Callable


@dataclass(frozen=True)
class EstrategiaTarea:
    id: str
    nombre: str
    modo_flujo: str
    carril_sugerido: str
    requiere_verificador_ejecutable: bool
    detector: Callable[[str, list[str]], bool]


class RegistroEstrategias:
    def __init__(self):
        self._orden: list[EstrategiaTarea] = []
        self._mapa: dict[str, EstrategiaTarea] = {}

    def registrar(self, estrategia: EstrategiaTarea) -> None:
        self._orden = [e for e in self._orden if e.id != estrategia.id]
        self._orden.append(estrategia)
        self._mapa[estrategia.id] = estrategia

    def obtener(self, estrategia_id: str) -> EstrategiaTarea | None:
        return self._mapa.get(estrategia_id)

    def listar(self) -> list[dict]:
        return [
            {
                "id": e.id,
                "nombre": e.nombre,
                "modo_flujo": e.modo_flujo,
                "carril_sugerido": e.carril_sugerido,
                "requiere_verificador_ejecutable": e.requiere_verificador_ejecutable,
            }
            for e in self._orden
        ]

    def seleccionar(self, solicitud: str, rutas_adjuntas: list[str] | None = None, modo_forzado: str = "auto") -> EstrategiaTarea:
        rutas = [r.casefold() for r in (rutas_adjuntas or [])]
        if modo_forzado == "multimedia":
            return self._mapa["estudio_multimedia_h3"]
        if modo_forzado == "imagen":
            return self._mapa["imagen_multimodal"]
        if modo_forzado == "audio":
            return self._mapa["audio_dsp"]
        if modo_forzado == "ejecutar":
            return self._mapa["sandbox_python"]
        for est in self._orden:
            if est.detector(solicitud or "", rutas):
                return est
        return self._mapa["general_verificado"]


def _normalizar_ascii(texto: str) -> str:
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFD", (texto or "").lower().strip()) if not unicodedata.combining(c))


def _es_multimedia_h3(req: str, rutas: list[str]) -> bool:
    """Detecta producción generativa saliente de Video 2K (.mp4), Locución TTS (.mp3) o Música (MiniMax-H3/Speech/Music)."""
    exts_audio = (".wav", ".mp3", ".flac", ".ogg", ".opus", ".aac", ".m4a", ".webm")
    if len(rutas) == 1 and rutas[0].endswith(exts_audio):
        return False
    texto = _normalizar_ascii(req)
    if re.search(r"\b(?:index\.html|html|css|javascript|python|script|codigo|three\.?js|webgl|csv|xlsx|sql)\b", texto):
        return False
    pide_video = bool(
        re.search(
            r"\b(?:genera|crea|produce|haz|anima|renderiza|filma)(?:me|lo|la)?\b"
            r"[^.;\n]{0,70}\b(?:video|clip|cortometraje|animacion|mp4|escena en movimiento)\b",
            texto,
        )
        or re.search(r"\b(?:anima\s+esta\s+(?:foto|imagen)|image[- ]to[- ]video|minimax[- ]h3)\b", texto)
    )
    pide_voz_o_musica = bool(
        re.search(
            r"\b(?:genera|crea|produce|sintetiza|compone|compon|narra|graba|edita)(?:me|la|lo)?\b"
            r"[^.;\n]{0,75}\b(?:locucion|narracion\s+en\s+audio|voz\s+en\s+off|sintesis\s+de\s+voz|pista\s+musical|cancion|musica\s+original|banda\s+sonora|soundtrack|lyria(?:\s*4)?|stem|stems)\b",
            texto,
        )
        or re.search(r"\blyria[-\s]?4\b", texto)
    )
    return pide_video or pide_voz_o_musica


def _es_audio(req: str, rutas: list[str]) -> bool:
    exts = {".wav", ".mp3", ".flac", ".ogg", ".opus", ".aac", ".m4a", ".webm"}
    return len(rutas) == 1 and any(rutas[0].endswith(ext) for ext in exts)


def _es_imagen(req: str, rutas: list[str]) -> bool:
    if _es_multimedia_h3(req, rutas) or _es_web_3d(req, rutas) or _es_web_app(req, rutas):
        return False
    exts_img = (".png", ".jpg", ".jpeg", ".webp")
    if rutas and not all(r.endswith(exts_img) for r in rutas):
        return False
    texto = _normalizar_ascii(req)
    # Si pide explícitamente código, HTML, Web/3D, CSV, Excel, JSON, video/locución/música o transcripción/OCR textual, no es imagen estática
    if re.search(
        r"\b(?:index\.html|html|css|javascript|three\.?js|webgl|aplicacion|app\s+web|python|script|codigo|csv|xlsx|excel|json|sql|ocr|extrae el texto|transcribe|video|mp4|locucion|pista musical|cancion)\b",
        texto,
    ):
        return False
    pide_generar_o_editar = bool(
        re.search(
            r"\b(?:genera|crea|dibuja|ilustra|disena|haz|produce|pinta|edita|modifica|transforma|retoca|cambia|reemplaza|combina|fusiona|convierte|mejora|restaura|pon|coloca|monta)(?:me|la|lo|le)?\b"
            r"[^.;\n]{0,65}\b(?:imagen|ilustracion|foto|fotografia|logo|dibujo|retrato|cartel|poster|fondo|escena|persona|avatar|banner)\b",
            texto,
        )
    )
    if pide_generar_o_editar:
        return True
    if rutas:
        # Con solo imágenes adjuntas y una instrucción visual/escénica, activar edición multimodal de imagen
        if not re.search(r"\b(?:analiza|describe|explica|resume|lee|identifica|que ves|cuantos)\b", texto):
            return True
    return False


def _es_gpu_datos(req: str, rutas: list[str]) -> bool:
    return bool(re.search(r"\b(?:gpu|cuda|pytorch|entrenar modelo|fine-?tuning|a100|l4|t4x2|tpu\s*v5e|kaggle\s*(?:gpu|tpu|kernel)|colab|tensor)\b", req, re.I))


def _es_informe_json(req: str, rutas: list[str]) -> bool:
    return bool(re.search(r"\bEntrega informe\.json\b", req, re.I))


def _es_web_3d(req: str, rutas: list[str]) -> bool:
    texto = _normalizar_ascii(req)
    return bool(
        re.search(
            r"\b(?:three\.?js|webgl|webgl2|babylon\.?js|glsl|shader|escena\s+3d|juego\s+3d|simulador\s+3d|modelado\s+3d|web\s+3d)\b",
            texto,
        )
    )


def _es_web_app(req: str, rutas: list[str]) -> bool:
    if any(r == "app.py" or r.endswith((".html", ".tsx", ".ts")) for r in rutas):
        return True
    return bool(re.search(r"\b(?:fastapi|flask|api rest|aplicaci[oó]n web|index\.html)\b", req, re.I))


def _es_sandbox_directo(req: str, rutas: list[str]) -> bool:
    if rutas:
        return False
    if re.search(r"\b(?:no|sin)\s+(?:lo\s+|la\s+)?(?:ejecut|corr)", req, re.I):
        return False
    return bool(re.search(r"\b(?:ejecuta|ejecútalo|corre)\b", req, re.I) and re.search(r"\b(?:python|script|programa)\b", req, re.I))


REGISTRO = RegistroEstrategias()
# Precedencia ADR-015: estudio_multimedia_h3 antes de imagen_multimodal; web_3d_interactiva antes de web_poliglota
REGISTRO.registrar(EstrategiaTarea("estudio_multimedia_h3", "Estudio Audiovisual Video 2K / Voz HD / Música (MiniMax-H3)", "multimedia", "minimax_h3_ffmpeg", False, _es_multimedia_h3))
REGISTRO.registrar(EstrategiaTarea("audio_dsp", "Audio DSP + Transcripción", "audio", "vertex_multimodal", False, _es_audio))
REGISTRO.registrar(EstrategiaTarea("imagen_multimodal", "Imagen + Revisión Visual", "imagen", "vertex_multimodal", False, _es_imagen))
REGISTRO.registrar(EstrategiaTarea("datos_gpu", "Cómputo Científico / GPU NVIDIA", "texto", "colab_mcp", True, _es_gpu_datos))
REGISTRO.registrar(EstrategiaTarea("informe_auditoria", "Informe Estructurado Fragmentable", "texto", "cloud_run_job", False, _es_informe_json))
REGISTRO.registrar(EstrategiaTarea("web_3d_interactiva", "Aplicación / Escena 3D Web Interactiva (Three.js / WebGL)", "texto", "cloud_run_job", True, _es_web_3d))
REGISTRO.registrar(EstrategiaTarea("web_poliglota", "Aplicación Web / API Verificada", "texto", "cloud_run_job", True, _es_web_app))
REGISTRO.registrar(EstrategiaTarea("sandbox_python", "Ejecución Directa en Sandbox", "ejecutar", "vertex_sandbox", True, _es_sandbox_directo))
REGISTRO.registrar(EstrategiaTarea("general_verificado", "Proyecto General Multi-Runtime", "texto", "cloud_run_job", True, lambda _r, _a: True))
