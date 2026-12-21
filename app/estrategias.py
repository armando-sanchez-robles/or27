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


def _es_audio(req: str, rutas: list[str]) -> bool:
    exts = {".wav", ".mp3", ".flac", ".ogg", ".opus", ".aac", ".m4a", ".webm"}
    return len(rutas) == 1 and any(rutas[0].endswith(ext) for ext in exts)


def _es_imagen(req: str, rutas: list[str]) -> bool:
    import unicodedata

    exts_img = (".png", ".jpg", ".jpeg", ".webp")
    if rutas and not all(r.endswith(exts_img) for r in rutas):
        return False
    texto = "".join(c for c in unicodedata.normalize("NFD", (req or "").lower().strip()) if not unicodedata.combining(c))
    # Si pide explícitamente código, HTML, CSV, Excel, JSON o transcripción/OCR textual, no es generación de imagen
    if re.search(r"\b(?:index\.html|html|css|javascript|python|script|codigo|csv|xlsx|excel|json|sql|ocr|extrae el texto|transcribe)\b", texto):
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
    return bool(re.search(r"\b(?:gpu|cuda|pytorch|entrenar modelo|fine-?tuning|a100|l4|colab|tensor)\b", req, re.I))


def _es_informe_json(req: str, rutas: list[str]) -> bool:
    return bool(re.search(r"\bEntrega informe\.json\b", req, re.I))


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
REGISTRO.registrar(EstrategiaTarea("audio_dsp", "Audio DSP + Transcripción", "audio", "vertex_multimodal", False, _es_audio))
REGISTRO.registrar(EstrategiaTarea("imagen_multimodal", "Imagen + Revisión Visual", "imagen", "vertex_multimodal", False, _es_imagen))
REGISTRO.registrar(EstrategiaTarea("datos_gpu", "Cómputo Científico / GPU NVIDIA", "texto", "colab_mcp", True, _es_gpu_datos))
REGISTRO.registrar(EstrategiaTarea("informe_auditoria", "Informe Estructurado Fragmentable", "texto", "cloud_run_job", False, _es_informe_json))
REGISTRO.registrar(EstrategiaTarea("web_poliglota", "Aplicación Web / API Verificada", "texto", "cloud_run_job", True, _es_web_app))
REGISTRO.registrar(EstrategiaTarea("sandbox_python", "Ejecución Directa en Sandbox", "ejecutar", "vertex_sandbox", True, _es_sandbox_directo))
REGISTRO.registrar(EstrategiaTarea("general_verificado", "Proyecto General Multi-Runtime", "texto", "cloud_run_job", True, lambda _r, _a: True))
