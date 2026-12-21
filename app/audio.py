"""Medición y transcripción local de audio, sin descargar pesos durante las tareas."""
import importlib.util
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading

MAX_BYTES = 50 * 1024 * 1024
MAX_SEGUNDOS = 600
FRECUENCIA = 16000
EXTENSIONES = {".wav", ".mp3", ".flac", ".ogg", ".opus", ".aac", ".m4a", ".webm"}
FORMATOS = "wav,mp3,flac,ogg,aac,mov,matroska"
OCULTO = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_TURNO = threading.BoundedSemaphore(1)


def _modelo():
    """Solo acepta instantáneas locales con modelo, configuración y tokenizador."""
    if not importlib.util.find_spec("faster_whisper"):
        return None
    hf = Path(os.getenv("HF_HOME", Path.home() / ".cache" / "huggingface"))
    cache = Path(os.getenv("HF_HUB_CACHE", hf / "hub"))
    elegido = os.getenv("OR27_WHISPER_MODEL")
    for nombre in ([elegido] if elegido else ("small", "base", "tiny")):
        if nombre in ("small", "tiny", "base"):
            repo = cache / f"models--Systran--faster-whisper-{nombre}" / "snapshots"
            caminos = sorted(repo.glob("*"), reverse=True)
        else:
            caminos = [Path(nombre).expanduser()]
        for carpeta in caminos:
            if all((carpeta / n).is_file() for n in ("config.json", "tokenizer.json", "model.bin")):
                return nombre if nombre in ("small", "tiny", "base") else "local", carpeta.resolve()
    return None


def disponible():
    faltan = [cli for cli in ("ffprobe", "ffmpeg") if not shutil.which(cli)]
    if not importlib.util.find_spec("numpy"):
        faltan.append("numpy")
    if faltan:
        return dict(disponible=False, motor="FFmpeg", transcripcion=False,
                    detalle="Falta instalar " + ", ".join(faltan) + ".")
    modelo = _modelo()
    if modelo:
        return dict(disponible=True, motor=f"FFmpeg + faster-whisper {modelo[0]}",
                    transcripcion=True,
                    detalle="Análisis técnico y transcripción local. Hasta 10 minutos y 50 MiB.")
    from . import multimodal_gcp
    ok_gcp, detalle_gcp = multimodal_gcp.gcp_multimodal_disponible()
    if ok_gcp:
        return dict(disponible=True, motor="FFmpeg + Vertex AI Gemini Audio",
                    transcripcion=True,
                    detalle=f"Análisis técnico DSP y transcripción en {detalle_gcp}. Hasta 10 minutos y 50 MiB.")
    return dict(disponible=True, motor="FFmpeg",
                transcripcion=False,
                detalle="Solo análisis técnico. Faltan faster-whisper o Vertex AI GCP. Hasta 10 minutos y 50 MiB.")


def _llamar(args, limite, carpeta, datos=None):
    env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
               HF_HUB_DISABLE_TELEMETRY="1", TOKENIZERS_PARALLELISM="false",
               OMP_NUM_THREADS="2", OPENBLAS_NUM_THREADS="1")
    resultado = subprocess.run(args, input=datos, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, env=env, timeout=limite,
                               cwd=carpeta, creationflags=OCULTO)
    if resultado.returncode:
        raise ValueError("No se pudo procesar el archivo de audio.")
    return resultado.stdout


def _decodificar(entrada, carpeta):
    opciones = ["-v", "error", "-max_alloc", "67108864", "-threads", "1",
                "-protocol_whitelist", "file", "-format_whitelist", FORMATOS]
    try:
        salida = _llamar([shutil.which("ffprobe"), *opciones, "-select_streams", "a:0",
                          "-show_entries", "stream=codec_name,sample_rate,channels",
                          "-of", "json", "-i", str(entrada)], 30, carpeta)
        info = json.loads(salida)["streams"][0]
        frecuencia = int(info["sample_rate"])
        canales = int(info["channels"])
        if not 0 < frecuencia <= 384000 or not 0 < canales <= 8:
            raise ValueError
        # Decodificar un segundo de más permite detectar excesos sin confiar en cabeceras.
        pcm = _llamar([shutil.which("ffmpeg"), "-nostdin", "-xerror", *opciones,
                       "-i", str(entrada), "-map", "0:a:0", "-vn", "-sn", "-dn",
                       "-t", str(MAX_SEGUNDOS + 1), "-ac", "1", "-ar", str(FRECUENCIA),
                       "-f", "s16le", "pipe:1"], 60, carpeta)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Se agotó el tiempo de lectura del audio.") from exc
    except (IndexError, KeyError, OSError, TypeError, ValueError) as exc:
        raise ValueError("Audio ilegible, dañado o sin una pista compatible. Prueba con WAV o MP3.") from exc
    if len(pcm) > MAX_SEGUNDOS * FRECUENCIA * 2:
        raise ValueError("El audio supera los 10 minutos permitidos.")
    if len(pcm) < 2:
        raise ValueError("El archivo no contiene muestras de audio.")
    return pcm, dict(codec=info.get("codec_name", "desconocido"), frecuencia_hz=frecuencia, canales=canales)


def _mediciones(pcm):
    import numpy as np

    muestras = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
    pico = float(np.abs(muestras).max())
    cuadrados = np.square(muestras)
    rms = math.sqrt(float(np.mean(cuadrados, dtype=np.float64)))
    # Promedio cuadrático en ventanas de 100 ms. El último bloque puede ser parcial.
    paso = FRECUENCIA // 10
    longitudes = np.diff(np.append(np.arange(0, muestras.size, paso), muestras.size))
    potencias = np.add.reduceat(cuadrados, np.arange(0, muestras.size, paso)) / longitudes
    bajas = int(longitudes[potencias < 10 ** (-45 / 10)].sum())
    return dict(duracion=round(muestras.size / FRECUENCIA, 4),
                pico_dbfs=round(20 * math.log10(pico), 2) if pico else None,
                rms_dbfs=round(20 * math.log10(rms), 2) if rms else None,
                porcentaje_bajo_menos_45_dbfs=round(bajas * 100 / muestras.size, 2))


def _transcribir(pcm, modelo, duracion):
    import numpy as np
    from faster_whisper import WhisperModel

    voz = WhisperModel(modelo, device="cpu", cpu_threads=3, compute_type="int8",
                       local_files_only=True)
    onda = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
    trozos, info = voz.transcribe(onda, beam_size=2, temperature=0.0, vad_filter=True,
                                  no_repeat_ngram_size=6, condition_on_previous_text=False)
    segmentos = []
    for trozo in trozos:
        texto = trozo.text.strip()
        if texto:
            inicio = min(duracion, max(0, trozo.start))
            fin = min(duracion, max(inicio, trozo.end))
            segmentos.append(dict(inicio=round(inicio, 2), fin=round(fin, 2), texto=texto))
    return dict(segmentos=segmentos, idioma=info.language if segmentos else None,
                probabilidad_idioma=round(float(info.language_probability), 3) if segmentos else None,
                transcripcion=" ".join(x["texto"] for x in segmentos))


def analizar(entrada: Path, carpeta: Path):
    """Analiza la primera pista. No envía el fichero, los metadatos o el texto fuera del equipo."""
    entrada = Path(entrada)
    if entrada.is_symlink() or not entrada.is_file():
        raise ValueError("Adjunta un archivo de audio local.")
    if entrada.suffix.lower() not in EXTENSIONES:
        raise ValueError("Elige audio WAV, MP3, M4A, FLAC, AAC, OGG, Opus o WebM.")
    if not 0 < entrada.stat().st_size <= MAX_BYTES:
        raise ValueError("El archivo está vacío o supera los 50 MiB.")
    perfil = disponible()
    if not perfil["disponible"]:
        raise ValueError(perfil["detalle"])
    carpeta = Path(carpeta).resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    pcm, info = _decodificar(entrada.resolve(), carpeta)
    info.update(_mediciones(pcm))
    notas = ["Niveles medidos sobre la primera pista convertida a mono y 16 kHz.",
             "El porcentaje de bajo nivel usa ventanas de 100 ms por debajo de −45 dBFS. Puede incluir pausas o sonido tenue."]
    info.update(motor=perfil["motor"], observaciones=notas, transcripcion="",
                idioma=None, segmentos=[], estado_transcripcion="no_disponible")
    modelo = _modelo()
    if info["pico_dbfs"] is None:
        info["estado_transcripcion"] = "sin_senal"
        notas.append("La señal decodificada contiene solo ceros.")
    elif modelo is None:
        from . import multimodal_gcp
        if multimodal_gcp.gcp_multimodal_disponible()[0]:
            try:
                info.update(multimodal_gcp.transcribir_audio_gcp(pcm, info["duracion"]))
                if info["transcripcion"]:
                    info["estado_transcripcion"] = "completa"
                    notas.append("Transcripción automática vía Vertex AI Gemini Audio. Las palabras o tiempos pueden contener errores.")
                else:
                    info["estado_transcripcion"] = "sin_voz_detectada"
                    notas.append("El modelo no identificó voz transcribible. No deduzcas el contenido del audio.")
            except Exception:
                info["estado_transcripcion"] = "error"
                notas.append("La transcripción en Vertex AI falló. Solo se verificaron las métricas técnicas.")
        else:
            notas.append(perfil["detalle"])
    else:
        # El límite de proceso también cubre la carga del modelo y las bibliotecas nativas.
        try:
            with _TURNO:
                salida = _llamar([sys.executable, "-X", "utf8", str(Path(__file__).resolve()),
                                   "--transcribir", str(modelo[1])], 420, carpeta, pcm)
            info.update(json.loads(salida))
            if info["transcripcion"]:
                info["estado_transcripcion"] = "completa"
                notas.append("Transcripción automática. Las palabras, cifras, nombres y tiempos pueden contener errores.")
            else:
                info["estado_transcripcion"] = "sin_voz_detectada"
                notas.append("El modelo no identificó voz transcribible. No deduzcas el contenido del audio.")
        except (OSError, ValueError, subprocess.TimeoutExpired):
            info["estado_transcripcion"] = "error"
            notas.append("La transcripción local falló o superó siete minutos. Solo se verificaron las métricas técnicas.")
    return info


if __name__ == "__main__" and sys.argv[1:2] == ["--transcribir"]:
    muestras = sys.stdin.buffer.read(MAX_SEGUNDOS * FRECUENCIA * 2)
    print(json.dumps(_transcribir(muestras, sys.argv[2], len(muestras) / (2 * FRECUENCIA)), allow_nan=False))
