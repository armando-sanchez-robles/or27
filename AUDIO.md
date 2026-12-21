# Análisis local de audio en OR27

El módulo [audio.py](app/audio.py) inspecciona la primera pista del archivo con ffprobe. FFmpeg la convierte a PCM mono de 16 kHz en memoria para medirla y transcribirla con faster-whisper en CPU. En esta fase el archivo de audio y sus muestras permanecen en la laptop. Para resumir o revisar el resultado, el orquestador puede enviar los datos derivados, incluida la transcripción, a los proveedores elegidos.

Se admiten WAV, MP3, M4A, AAC, FLAC, OGG, Opus y WebM con una pista compatible. Se permiten hasta 50 MiB, ocho canales y diez minutos de audio decodificado. Se limita el tiempo de inspección a 30 segundos y el de conversión a 60 segundos. No se abren protocolos de red ni listas de reproducción.

## Qué devuelve

- `duracion` en segundos, `codec`, `frecuencia_hz` y `canales` de origen.
- `pico_dbfs` y `rms_dbfs` de la señal convertida. Ambos son nulos para una señal de amplitud cero. El porcentaje de bajo nivel se calcula en ventanas de 100 ms con RMS inferior a −45 dBFS. Sirve para estimar pausas o zonas tenues sin asumir que todos los silencios equivalen a ausencia de voz.
- `transcripcion`, `idioma`, `probabilidad_idioma`, `segmentos` con inicio y fin en segundos, y observaciones. La probabilidad corresponde a la detección del idioma. Las palabras, los nombres y los tiempos pueden contener errores.
- `estado_transcripcion` distingue `completa`, `sin_senal`, `sin_voz_detectada`, `no_disponible` y `error`. En los cuatro últimos casos quedan las mediciones sin atribuir frases al archivo. No se identifican hablantes.

## Instalación y modelos

En la laptop revisada ya estaban disponibles FFmpeg y ffprobe 8.1.1, NumPy 2.4.2, faster-whisper 1.2.1, CTranslate2 4.7.1 y los modelos multilingües Small y Tiny. No se modificó el Python global. Para reproducir el entorno en otra instalación, añade FFmpeg y ffprobe a PATH e instala [requirements-audio.txt](requirements-audio.txt) en el entorno de OR27.

```powershell
python -m pip install -r requirements-audio.txt
python -c "from app.audio import disponible; print(disponible())"
```

Las tareas no descargan pesos. Busca un modelo CTranslate2 completo de Systran en la caché local de Hugging Face, en orden Small, Base y Tiny. Se puede elegir uno con `OR27_WHISPER_MODEL` usando `small`, `base`, `tiny` o la ruta local de una carpeta con `config.json`, `tokenizer.json` y `model.bin`. Si falta el modelo y hay que descargarlo en otra máquina, se puede preparar explícitamente una vez con el siguiente comando.

```powershell
python -c "from faster_whisper.utils import download_model; download_model('small')"
```

Se utiliza un único turno de transcripción simultáneo por servidor y un proceso local con tres hilos, cuantización INT8 y un límite de siete minutos por inferencia. Si se agota ese plazo, el resultado conserva las mediciones y marca la transcripción como fallida.

## Comprobaciones

`python -X utf8 -m app.verificar_audio` verifica el rechazo de un archivo de texto disfrazado de WAV, el límite para una pista de 601 segundos y el comportamiento ante silencio digital.

Las muestras locales `datos/audio-pruebas/muestra.wav` y `muestra.mp3` contienen 9.38 segundos de voz sintética en español sobre una reunión. Para producir el WAV se instaló únicamente en `datos/audio-pruebas/tts` el paquete de prueba espeakng-loader 0.2.4. No es una dependencia del servidor. La primera prueba con Small recuperó el tema, las diez de la mañana y el viernes, pero confundió «Ana» con «Ahora». Tiny introdujo repeticiones. Se priorizó Small y se ajustó el control de repeticiones.
