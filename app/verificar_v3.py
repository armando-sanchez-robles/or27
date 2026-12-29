"""Regresión de OR27 v3 con SQLite temporal. Ejecutar con python -m app.verificar_v3."""
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

# No iniciar procesos ni siquiera para comprobar las versiones de los CLI al importar.
with patch("subprocess.run", side_effect=OSError("Detección de CLI deshabilitada para la prueba")):
    from . import audio, ejecucion, estado as db, imagen, motor, proveedores, server
    from .contratos import ENTREGA, REVISION


def dictamen():
    return dict(veredicto="APROBADO", evidencia="El contenido coincide con el encargo.", cambios="")


def perfil(nombre, **prioridad):
    return proveedores.Ruta(nombre, "1", "modelo", nombre, "modelo", prioridad, ("simulado",))


class FlujosV3(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(db, "DB", base / "tareas.sqlite"))
        self.enterContext(patch.object(db, "TASKS", base / "tareas"))
        self.enterContext(patch.dict(os.environ, {k: "" for k in os.environ if k.startswith("OR27_") and k != "OR27_CONFIG_OPERATIVA"}))
        perfiles = [perfil("normal", texto=1, codigo=1, complejo=1), perfil("reserva"),
                    perfil("juez", revision=1)]
        self.enterContext(patch.dict(proveedores.RUTAS, {r.clave: r for r in perfiles}, clear=True))
        self.enterContext(patch("subprocess.Popen", side_effect=AssertionError("Proceso externo")))
        self.invocar = self.enterContext(patch.object(proveedores, "invocar", side_effect=self.responder))
        self.generar = self.enterContext(patch.object(imagen, "generar"))
        self.revisar = self.enterContext(patch.object(imagen, "revisar", return_value=dictamen()))
        self.correr = self.enterContext(patch.object(ejecucion, "ejecutar"))
        self.analizar = self.enterContext(patch.object(audio, "analizar"))
        self.nombre = "analisis.txt"
        self.contenidos = iter(["Se acordó reunirse el miércoles."])
        for modulo in (imagen, ejecucion, audio):
            capacidad = dict(disponible=True, motor="Simulado", detalle="", transcripcion=True)
            self.enterContext(patch.object(modulo, "disponible", return_value=capacidad))
        # El propio motor concluye antes de devolver el ID, sin sondeo ni servidor de red.
        self.enterContext(patch.object(server, "encolar", side_effect=self.procesar))
        self.client = self.enterContext(TestClient(server.app))

    @staticmethod
    def procesar(tid):
        motor.ejecutar(tid)
        return {"id": tid}

    def responder(self, ruta, prompt, esquema):
        if esquema == REVISION:
            obj = dictamen()
        else:
            self.assertEqual(ENTREGA, esquema)
            obj = {"archivos": [{"ruta": self.nombre, "contenido": next(self.contenidos)}]}
        return obj, ruta.canonico, None

    def enviar(self, url="/api/tareas", **kwargs):
        res = self.client.post(url, **kwargs)
        self.assertEqual(res.status_code, 200, res.text)
        self.url = "/api/tareas/" + res.json()["id"]
        detalle = self.client.get(self.url)
        self.assertEqual(detalle.status_code, 200)
        return detalle.json()

    def comprobar(self, tarea, *archivos):
        self.assertEqual(tarea["status"], "completada", tarea)
        self.assertEqual(tarea["veredicto"], "APROBADO")
        self.assertCountEqual(tarea["archivos"], archivos)
        self.assertEqual(tarea["flujo"]["version"], 4)

    def descargar(self, archivo):
        res = self.client.get(self.url + "/archivo/" + archivo)
        self.assertEqual(res.status_code, 200)
        return res.content

    def simular_png(self):
        buf = io.BytesIO()
        Image.new("RGB", (80, 80), "blue").save(buf, format="PNG")
        png = buf.getvalue()
        self.generar.return_value = png, dict(ancho=80, alto=80, bytes=len(png))
        return png

    def test_imagen_auto_revision_y_descarga(self):
        png = self.simular_png()
        t = self.enviar(json=dict(mensaje="Crea una imagen azul.", modo="auto", preferencia="reserva:modelo"))
        self.comprobar(t, "imagen.png")
        self.assertEqual(t["flujo"]["modo"], "imagen")
        self.assertEqual(t["flujo"]["preferencia"], "")
        self.generar.assert_called_once()
        self.revisar.assert_called_once()
        self.invocar.assert_not_called()
        self.assertEqual(self.descargar("imagen.png"), png)
        vista = self.client.get(self.url + "/imagen")
        self.assertEqual(vista.headers["content-type"], "image/png")
        self.assertEqual(vista.content, png)
        carpeta = db.TASKS / t["id"] / "resultado"
        (carpeta / "extra.txt").write_bytes(b"extra")
        self.assertEqual(self.client.get(self.url + "/archivo/extra.txt").status_code, 404)
        (carpeta / "imagen.png").write_bytes(b"modificado")
        for sufijo in ("/imagen", "/archivo/imagen.png"):
            self.assertEqual(self.client.get(self.url + sufijo).status_code, 409)

    def test_imagen_sin_revision_conserva_borrador(self):
        png = self.simular_png()
        self.revisar.side_effect = proveedores.Fallo("tiempo", "Se agotó la revisión")
        t = self.enviar(json=dict(mensaje="Un cuadrado azul.", modo="imagen"))
        self.assertEqual((t["status"], t["veredicto"]), ("incierta", "INCIERTO"))
        self.assertEqual(self.descargar("imagen.png"), png)
        self.assertEqual(t["eventos"][-1]["status"], "error")

    def test_audio_analisis_y_reserva(self):
        voz = "La reunión será el miércoles."
        info = dict(motor="Local", codec="pcm_s16le", frecuencia_hz=16000, canales=1,
                    duracion=3.5, pico_dbfs=-4, rms_dbfs=-22, porcentaje_bajo_menos_45_dbfs=7,
                    transcripcion=voz, estado_transcripcion="completa", idioma="es",
                    observaciones=[], segmentos=[])
        self.analizar.return_value = info
        t = self.enviar("/api/audio", data=dict(mensaje="Resume los acuerdos.", preferencia="reserva:modelo"),
                        files={"archivo": ("grabacion.WAV", b"contenido local", "audio/wav")})
        self.comprobar(t, "transcripcion.txt", "metricas.json", "analisis.txt")
        self.analizar.assert_called_once()
        self.assertEqual(t["flujo"]["audio"]["transcripcion"], voz)
        self.assertIn(voz, self.descargar("transcripcion.txt").decode())
        self.assertEqual(json.loads(self.descargar("metricas.json"))["duracion"], 3.5)
        self.assertIn("miércoles", self.descargar("analisis.txt").decode())
        self.assertEqual(self.client.get(self.url + "/archivo/audio.wav").status_code, 404)
        autor, juez = self.invocar.call_args_list
        self.assertEqual(autor.args[0].clave, "reserva:modelo")
        self.assertEqual(juez.args[0].clave, "juez:modelo")
        for llamada in (autor, juez):
            self.assertIn(voz, llamada.args[1])
            self.assertNotIn("contenido local", llamada.args[1])

    def test_audio_reinicio_con_adjunto(self):
        self.analizar.side_effect = ValueError("Entrada dañada")
        primero = self.enviar("/api/audio", data=dict(preferencia="reserva:modelo"),
                              files={"archivo": ("pista.mp3", b"audio", "audio/mpeg")})
        self.assertEqual(primero["status"], "error")
        self.invocar.assert_not_called()
        self.analizar.side_effect = None
        self.analizar.return_value = dict(transcripcion="", estado_transcripcion="sin_senal", duracion=2,
                                          motor="Local", segmentos=[], observaciones=[])
        self.contenidos = iter(["No hay voz identificable."])
        segundo = self.enviar(self.url + "/reiniciar")
        self.comprobar(segundo, "transcripcion.txt", "metricas.json", "analisis.txt")
        self.assertEqual(segundo["flujo"]["origen"], primero["id"])
        self.assertEqual(segundo["flujo"]["preferencia"], "reserva:modelo")
        entrada1, entrada2 = (c.args[0] for c in self.analizar.call_args_list)
        self.assertNotEqual(entrada1, entrada2)
        self.assertEqual(entrada2.read_bytes(), b"audio")
        self.assertIn("sin_senal", self.descargar("transcripcion.txt").decode())

    def test_python_auto_corrige_un_fallo(self):
        self.nombre = "programa.py"
        self.contenidos = iter(["print(x)", "print(6 * 7)"])
        self.correr.side_effect = [dict(ok=False, error="Nombre x desconocido", salida="", motor="Prueba"),
                                   dict(ok=True, error="", salida="42\n", motor="Prueba")]
        t = self.enviar(json=dict(mensaje="Ejecuta en Python el producto de 6 y 7."))
        self.comprobar(t, "programa.py", "salida.txt")
        self.assertEqual(t["flujo"]["modo"], "ejecutar")
        self.assertEqual(t["flujo"]["salida"].strip(), "42")
        self.assertEqual(self.correr.call_count, 2)
        self.assertEqual(self.descargar("programa.py").strip(), b"print(6 * 7)")
        self.assertEqual(self.descargar("salida.txt").strip(), b"42")
        primero, segundo, juez = self.invocar.call_args_list
        self.assertIn("Nombre x desconocido", segundo.args[1])
        self.assertIn("42", juez.args[1])
        self.assertNotEqual(primero.args[0].clave, juez.args[0].clave)
        self.assertNotEqual(segundo.args[0].clave, juez.args[0].clave)

    def test_transcripcion_sin_voz_no_se_aprueba(self):
        self.analizar.return_value = dict(transcripcion="", estado_transcripcion="sin_senal", duracion=1,
                                         motor="Local", segmentos=[], observaciones=[])
        self.contenidos = iter(["La señal está en silencio."])
        t = self.enviar("/api/audio", data=dict(mensaje="Transcribe la conversación."),
                        files={"archivo": ("pista.wav", b"audio")})
        self.assertEqual(t["veredicto"], "INCIERTO")
        self.assertIn("metricas.json", t["archivos"])

    def test_reanudar_complejo_prueba_otro_perfil(self):
        from .selector import Selector
        primera = proveedores.RUTAS["normal:modelo"]
        segunda = perfil("alternativa", complejo=5)
        proveedores.RUTAS[segunda.clave] = segunda
        tid = db.crear("Crea una página web.")
        db.registrar(tid, "Paso 1", "complejo", primera, "", 185, "", None,
                     proveedores.Fallo("tiempo", "Tiempo agotado"))
        self.nombre = "index.html"
        self.contenidos = iter(["<html></html>"])
        Selector(db.obtener(tid)).pedir("Paso 1", "complejo", "Prueba", ENTREGA, lambda obj: obj)
        usada = self.invocar.call_args.args[0]
        self.assertEqual(usada.clave, segunda.clave)
        self.assertEqual(usada.plazo(180), 900)
        with patch.dict(os.environ, {"OR27_TIMEOUT_ALTERNATIVA": "95"}):
            self.assertEqual(usada.plazo(180), 95)

    def test_python_dos_fallos_terminan_en_rechazo(self):
        self.nombre = "programa.py"
        self.contenidos = iter(["print(x)", "print(y)"])
        self.correr.return_value = dict(ok=False, error="Nombre desconocido", salida="", motor="Prueba")
        t = self.enviar(json=dict(mensaje="Imprime una suma.", modo="ejecutar"))
        self.assertEqual((t["status"], t["veredicto"]), ("rechazada", "RECHAZADO"))
        self.assertEqual(len(t["flujo"]["dictamenes"]), 2)
        self.assertEqual(self.correr.call_count, 2)
        self.assertEqual(self.invocar.call_count, 2)
        self.assertEqual(self.descargar("salida.txt"), b"Nombre desconocido")

    def test_python_sin_motor_no_invoca_modelos(self):
        ejecucion.disponible.return_value = dict(disponible=False, motor="Prueba", detalle="Falta el motor")
        t = self.enviar(json=dict(mensaje="Imprime un promedio.", modo="ejecutar"))
        self.assertEqual(t["status"], "bloqueada")
        self.assertFalse(t["archivos"])
        self.invocar.assert_not_called()
        self.correr.assert_not_called()

    def test_imagen_seguimiento_regenera_en_el_mismo_chat(self):
        self.simular_png()
        self.enviar(json=dict(mensaje="Crea una imagen azul.", modo="imagen"))
        self.enviar(self.url + "/mensajes", json=dict(mensaje="Añade estrellas", modo="imagen"))
        self.assertEqual(self.generar.call_count, 2)
        self.assertEqual(self.revisar.call_count, 2)
        actual = self.client.get(self.url).json()
        self.assertEqual(actual["flujo"]["turno"], 2)
        self.assertEqual(len(actual["mensajes"]), 2)
        self.assertEqual(len(actual["snapshots"]), 2)

    def test_audio_seguimiento_reutiliza_analisis_local(self):
        voz = "La reunión será el miércoles."
        self.analizar.return_value = dict(motor="Local", transcripcion=voz, estado_transcripcion="completa",
                                          duracion=2, segmentos=[], observaciones=[])
        self.contenidos = iter(["Primer informe", "Informe corregido"])
        self.enviar("/api/audio", data=dict(mensaje="Resume"), files={"archivo": ("a.wav", b"audio")})
        self.enviar(self.url + "/mensajes", json=dict(mensaje="Señala la fecha", modo="audio"))
        actual = self.client.get(self.url).json()
        self.assertEqual(actual["status"], "completada", actual)
        self.assertEqual(self.analizar.call_count, 1)
        self.assertIn("Informe corregido", self.descargar("analisis.txt").decode())
        self.assertEqual(actual["flujo"]["turno"], 2)

    def test_python_seguimiento_reutiliza_programa_anterior(self):
        self.nombre = "programa.py"
        self.contenidos = iter(["print(6 * 7)", "print(20 + 22)"])
        self.correr.side_effect = [dict(ok=True, error="", salida="42\n", motor="Prueba"),
                                   dict(ok=True, error="", salida="42\n", motor="Prueba")]
        self.enviar(json=dict(mensaje="Ejecuta en Python el producto de 6 y 7.", modo="ejecutar"))
        self.enviar(self.url + "/mensajes", json=dict(mensaje="Ahora suma 20 y 22", modo="ejecutar"))
        actual = self.client.get(self.url).json()
        self.assertEqual(actual["status"], "completada", actual)
        self.assertEqual(self.correr.call_count, 2)
        self.assertIn("print(6 * 7)", self.invocar.call_args_list[-2].args[1])
        self.assertIn("print(20 + 22)", self.invocar.call_args_list[-1].args[1])
        self.assertEqual(actual["flujo"]["turno"], 2)

    def test_deteccion_y_entradas_invalidas(self):
        self.assertEqual(server.detectar("Escribe código Python sin ejecutarlo."), "texto")
        self.assertEqual(server.detectar("No lo ejecutes, dame el código de Python."), "texto")
        self.assertEqual(server.detectar("Créame una imagen de una montaña."), "imagen")
        self.assertEqual(server.detectar("Crea un archivo con los datos."), "texto")
        for campos in [dict(modo="audio"), dict(preferencia="inexistente:1")]:
            res = self.client.post("/api/tareas", json=dict(mensaje="Prueba inválida", **campos))
            self.assertEqual(res.status_code, 400)
        for nombre, contenido, estado in [("texto.txt", b"texto", 415), ("vacio.wav", b"", 400)]:
            res = self.client.post("/api/audio", files={"archivo": (nombre, contenido)})
            self.assertEqual(res.status_code, estado)
        self.assertEqual(self.client.get("/api/tareas").json(), [])
        self.invocar.assert_not_called()
        self.analizar.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
