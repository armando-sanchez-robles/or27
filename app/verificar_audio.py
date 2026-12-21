"""Comprobaciones de audio sin inferencia, conexiones externas ni acceso a tareas reales."""
import tempfile
import unittest
import wave
from pathlib import Path

from . import audio


class AudioLocal(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(tmp)
        self.entrada = self.root / "clip.wav"

    def wav(self, segundos):
        with wave.open(str(self.entrada), "wb") as f:
            f.setparams((1, 2, 8000, 0, "NONE", "PCM"))
            f.writeframes(b"\0\0" * (segundos * 8000))

    def test_silencio(self):
        self.wav(2)
        resultado = audio.analizar(self.entrada, self.root)
        self.assertEqual(resultado["estado_transcripcion"], "sin_senal")
        self.assertEqual(resultado["transcripcion"], "")
        self.assertEqual(resultado["duracion"], 2)
        self.assertIsNone(resultado["pico_dbfs"])
        self.assertEqual(resultado["porcentaje_bajo_menos_45_dbfs"], 100)

    def test_duracion_decodificada(self):
        self.wav(601)
        with self.assertRaisesRegex(ValueError, "10 minutos"):
            audio.analizar(self.entrada, self.root)

    def test_archivo_no_audio(self):
        self.entrada.write_text("texto con extensión falsa", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Audio ilegible"):
            audio.analizar(self.entrada, self.root)


if __name__ == "__main__":
    unittest.main(verbosity=2)
