"""Valida el banco, los fixtures y que los oráculos rechacen el estado inicial."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import unquote

from . import ejecutar, reevaluar


class ServidorFalso(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def responder(self, contenido, tipo="application/json"):
        if isinstance(contenido, (dict, list)):
            contenido = json.dumps(contenido).encode()
        elif isinstance(contenido, str):
            contenido = contenido.encode()
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(contenido)))
        self.end_headers()
        self.wfile.write(contenido)

    def do_POST(self):
        cuerpo = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.server.envios.append((self.path, json.loads(cuerpo) if cuerpo else {}))
        if self.path in ("/api/tareas", "/api/tareas/control/mensajes", "/api/tareas/control/reanudar"):
            self.responder({"id": "control"})
        else:
            self.send_error(404)

    def do_GET(self):
        if self.path == "/api/tareas/control":
            archivos = sorted(p.relative_to(self.server.control).as_posix()
                              for p in self.server.control.rglob("*") if p.is_file())
            self.responder({"id": "control", "status": "completada", "veredicto": "APROBADO",
                            "archivos": archivos, "eventos": []})
            return
        prefijo = "/api/tareas/control/archivo/"
        if self.path.startswith(prefijo):
            nombre = unquote(self.path[len(prefijo):])
            ruta = ejecutar.destino(self.server.control, nombre)
            self.responder(ruta.read_bytes(), "application/octet-stream")
            return
        self.send_error(404)


class Banco(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.datos = ejecutar.cargar_casos()
        cls.casos = cls.datos["casos"]

    def test_matriz_y_contratos(self):
        self.assertEqual(len(self.casos), 15)
        self.assertEqual(len({c["id"] for c in self.casos}), 15)
        for categoria in ("analisis", "cambios", "creacion"):
            self.assertEqual([c["nivel"] for c in self.casos if c["categoria"] == categoria], [1, 2, 3, 4, 5])
        for caso in self.casos:
            with self.subTest(caso=caso["id"]):
                self.assertEqual(len(caso["turnos"]), 4)
                self.assertTrue((ejecutar.ORACULOS / caso["oraculo"]).is_file())
                self.assertTrue(all(t["mensaje"].strip() for t in caso["turnos"]))
                if caso["categoria"] == "creacion":
                    self.assertNotIn("proyecto", caso)
                else:
                    self.assertTrue((ejecutar.BASE / "proyectos" / caso["proyecto"]).is_dir())

    def test_fixtures_son_texto_y_rutas_seguras(self):
        for proyecto in (ejecutar.BASE / "proyectos").iterdir():
            for ruta in proyecto.rglob("*"):
                self.assertFalse(ruta.is_symlink())
                if ruta.is_file():
                    ruta.read_text(encoding="utf-8")
                    nombre = ruta.relative_to(proyecto).as_posix()
                    with tempfile.TemporaryDirectory() as tmp:
                        destino = ejecutar.destino(Path(tmp), nombre)
                        self.assertTrue(destino.is_relative_to(Path(tmp)))
        with tempfile.TemporaryDirectory() as tmp:
            for nombre in ("../x", "/x", "a\\b", "a/../../x", "", "a//b"):
                with self.subTest(nombre=nombre), self.assertRaises(ValueError):
                    ejecutar.destino(Path(tmp), nombre)

    def test_paquete_de_proyecto_conserva_nombres(self):
        texto = ejecutar.texto_proyecto(ejecutar.BASE / "proyectos" / "precios")
        self.assertIn("ARCHIVO DEL PROYECTO: precios.py", texto)
        self.assertIn("ROUND_HALF_UP", texto)
        self.assertIn("FIN ARCHIVO: casos.csv", texto)

    def test_oraculos_rechazan_todos_los_estados_iniciales(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for caso in self.casos:
                raiz = base / caso["id"]
                origen = ejecutar.BASE / "proyectos" / caso.get("proyecto", "vacio")
                if origen.is_dir():
                    shutil.copytree(origen, raiz / "proyecto")
                else:
                    (raiz / "proyecto").mkdir(parents=True)
                (raiz / "entrega").mkdir()
                for turno in range(1, 5):
                    with self.subTest(caso=caso["id"], turno=turno):
                        res = subprocess.run([sys.executable, "-B", "-X", "utf8",
                                              str(ejecutar.ORACULOS / caso["oraculo"]), str(raiz), str(turno)],
                                             stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
                        self.assertNotEqual(res.returncode, 0,
                            f"El oráculo aprobó el estado inicial: {(res.stdout + res.stderr).decode('utf-8', 'replace')}")

    def test_cliente_no_confunde_fallo_http_con_entrega(self):
        cliente = ejecutar.Cliente("http://127.0.0.1:1", 0.01, 0)
        codigo, datos, error = cliente.llamada("GET", "/api/tareas")
        self.assertEqual(codigo, 0)
        self.assertEqual(datos, {})
        self.assertIn("Sin conexión", error)

    def test_conversacion_completa_y_control_positivo(self):
        servidor = ThreadingHTTPServer(("127.0.0.1", 0), ServidorFalso)
        servidor.control = ejecutar.BASE / "controles" / "N1"
        servidor.envios = []
        hilo = Thread(target=servidor.serve_forever, daemon=True)
        hilo.start()

        def local(backend, caso, carpeta, turno):
            res = subprocess.run([sys.executable, "-B", "-X", "utf8",
                                  str(ejecutar.ORACULOS / caso["oraculo"]), str(carpeta), str(turno)],
                                 stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
            return {"estado": "superado" if res.returncode == 0 else "fallo", "codigo": res.returncode,
                    "salida": (res.stdout + res.stderr).decode("utf-8", "replace"), "duracion": 0}

        try:
            cliente = ejecutar.Cliente(f"http://127.0.0.1:{servidor.server_port}", 5, .01)
            caso = next(c for c in self.casos if c["id"] == "N1")
            with tempfile.TemporaryDirectory() as tmp, patch.object(ejecutar, "ejecutar_oraculo", side_effect=local):
                resultado = ejecutar.ejecutar_caso(cliente, None, caso, Path(tmp) / "N1", 4, "", False)
                iniciales = [ruta for ruta, _ in servidor.envios]
                copia = Path(tmp) / "N1-reanudar"
                shutil.copytree(Path(tmp) / "N1", copia)
                anterior = json.loads((copia / "resultado.json").read_text(encoding="utf-8"))
                anterior["turnos"] = anterior["turnos"][:2]
                ejecutar.escribir_json(copia / "resultado.json", anterior)
                servidor.envios.clear()
                resultado = ejecutar.ejecutar_caso(cliente, None, caso, copia, 4, "", False, reanudar=True)
                envios = [ruta for ruta, _ in servidor.envios]

                copia_error = Path(tmp) / "N1-error"
                shutil.copytree(Path(tmp) / "N1", copia_error)
                anterior_error = json.loads((copia_error / "resultado.json").read_text(encoding="utf-8"))
                anterior_error["turnos"] = anterior_error["turnos"][:3]
                anterior_error["turnos"][-1].update(estado="error_entrega", oraculo={"estado": "no_ejecutado"})
                ejecutar.escribir_json(copia_error / "resultado.json", anterior_error)
                servidor.envios.clear()
                resultado_error = ejecutar.ejecutar_caso(
                    cliente, None, caso, copia_error, 4, "", False, reanudar=True)
                envios_error = [ruta for ruta, _ in servidor.envios]

                primero = Path(tmp) / "N1-primer-error"
                (primero / "inicial").mkdir(parents=True)
                (primero / "turnos" / "01").mkdir(parents=True)
                ejecutar.escribir_json(primero / "resultado.json", {
                    "id": "N1", "nivel": 1, "id_tarea": "control", "turnos": [
                        {"turno": 1, "estado": "error_entrega", "oraculo": {"estado": "no_ejecutado"}}]})
                servidor.envios.clear()
                resultado_primero = ejecutar.ejecutar_caso(
                    cliente, None, caso, primero, 4, "", False, reanudar=True)
                envios_primero = [ruta for ruta, _ in servidor.envios]
        finally:
            servidor.shutdown()
            servidor.server_close()
            hilo.join(timeout=5)
        self.assertTrue(resultado["exito_funcional"], resultado)
        self.assertTrue(resultado["continuidad"], resultado)
        self.assertEqual(resultado["id_tarea"], "control")
        self.assertEqual(iniciales, ["/api/tareas"] + ["/api/tareas/control/mensajes"] * 3)
        self.assertEqual(envios, ["/api/tareas/control/mensajes", "/api/tareas/control/mensajes"])
        self.assertEqual(len(resultado["turnos"]), 4)
        self.assertTrue(all(t["oraculo"]["estado"] == "superado" for t in resultado["turnos"]))
        self.assertTrue(resultado_error["exito_funcional"], resultado_error)
        self.assertEqual(envios_error, ["/api/tareas/control/reanudar", "/api/tareas/control/mensajes"])
        self.assertEqual([t["turno"] for t in resultado_error["turnos"]], [1, 2, 3, 4])
        self.assertEqual(len(resultado_error["intentos"]), 1)
        self.assertEqual(resultado_error["intentos"][0]["estado"], "error_entrega")
        self.assertEqual(envios_primero, ["/api/tareas/control/reanudar"] + ["/api/tareas/control/mensajes"] * 3)
        self.assertEqual(len(resultado_primero["turnos"]), 4)
        self.assertTrue(resultado_primero["exito_funcional"])
        self.assertEqual(len(resultado_primero["intentos"]), 1)
    def test_continuar_tras_turno_evaluado_usa_mensajes_no_reanudar(self):
        class ClienteCompleto:
            def __init__(self):
                self.rutas = []

            def llamada(self, metodo, ruta, datos=None):
                self.rutas.append(ruta)
                return 200, {"id": "control"}, ""

            def esperar(self, tid):
                return {"status": "completada", "archivos": ["precios_nuevos.py"], "eventos": []}, None

            def descargar(self, tid, nombre):
                return b"contenido"

        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            (raiz / "turnos" / "01").mkdir(parents=True)
            shutil.copytree(ejecutar.BASE / "controles" / "N1", raiz / "turnos" / "01" / "proyecto")
            ejecutar.escribir_json(raiz / "resultado.json", {
                "id": "N1", "nivel": 1, "id_tarea": "control", "turnos": [
                    {"turno": 1, "estado": "evaluado", "continuidad": "inicio",
                     "oraculo": {"estado": "superado"}}]})
            cliente = ClienteCompleto()
            backend = type("Backend", (), {"ejecutar": lambda self, caso, carpeta, turno: {"estado": "superado"}})()
            resultado = ejecutar.ejecutar_caso(cliente, backend, next(c for c in self.casos if c["id"] == "N1"),
                                              raiz, 2, "", False, reanudar=True)
        self.assertEqual(cliente.rutas, ["/api/tareas/control", "/api/tareas/control/mensajes"])
        self.assertEqual(resultado["turnos"][-1]["continuidad"], "mismo_chat")
        self.assertNotIn("/reanudar", cliente.rutas)

        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            (raiz / "turnos" / "01").mkdir(parents=True)
            shutil.copytree(ejecutar.BASE / "controles" / "N1", raiz / "turnos" / "01" / "proyecto")
            ejecutar.escribir_json(raiz / "resultado.json", {
                "id": "N1", "nivel": 1, "id_tarea": "control", "turnos": [
                    {"turno": 1, "estado": "evaluado", "continuidad": "inicio", "oraculo": {"estado": "superado"}},
                    {"turno": 2, "estado": "sin_continuidad", "continuidad": "fallo",
                     "oraculo": {"estado": "no_ejecutado"}}]})
            cliente = ClienteCompleto()
            backend = type("Backend", (), {"ejecutar": lambda self, caso, carpeta, turno: {"estado": "superado"}})()
            resultado = ejecutar.ejecutar_caso(cliente, backend, next(c for c in self.casos if c["id"] == "N1"),
                                              raiz, 2, "", False, reanudar=True)
        self.assertEqual(cliente.rutas, ["/api/tareas/control", "/api/tareas/control/mensajes"])
        self.assertEqual(resultado["turnos"][-1]["continuidad"], "mismo_chat")
        self.assertEqual(len(resultado["intentos"]), 1)
        self.assertEqual(resultado["intentos"][0]["estado"], "sin_continuidad")

    def test_reanudar_turno_ya_creado_no_duplica_el_mensaje(self):
        class ClienteExistente:
            def __init__(self, estado):
                self.estado = estado
                self.rutas = []

            def llamada(self, metodo, ruta, datos=None):
                self.rutas.append(ruta)
                if metodo == "GET":
                    return 200, {"id": "control", "status": self.estado, "flujo": {"turno": 2}}, None
                return 200, {"id": "control"}, None

            def esperar(self, tid):
                return {"status": "completada", "archivos": ["precios_nuevos.py"], "eventos": []}, None

            def descargar(self, tid, nombre):
                return b"contenido"

        for estado, posteriores in (("interrumpida", ["/api/tareas/control/reanudar"]), ("completada", [])):
            with self.subTest(estado=estado), tempfile.TemporaryDirectory() as tmp:
                raiz = Path(tmp)
                (raiz / "turnos" / "01").mkdir(parents=True)
                shutil.copytree(ejecutar.BASE / "controles" / "N1", raiz / "turnos" / "01" / "proyecto")
                ejecutar.escribir_json(raiz / "resultado.json", {
                    "id": "N1", "nivel": 1, "id_tarea": "control", "turnos": [
                        {"turno": 1, "estado": "evaluado", "continuidad": "inicio",
                         "oraculo": {"estado": "superado"}}]})
                cliente = ClienteExistente(estado)
                backend = type("Backend", (), {"ejecutar": lambda self, caso, carpeta, turno: {"estado": "superado"}})()
                resultado = ejecutar.ejecutar_caso(cliente, backend, next(c for c in self.casos if c["id"] == "N1"),
                                                  raiz, 2, "", False, reanudar=True)
                self.assertEqual(cliente.rutas, ["/api/tareas/control"] + posteriores)
                self.assertTrue(resultado["exito_funcional"], resultado)
                self.assertTrue(resultado["continuidad"], resultado)

    def test_reconstruye_desde_snapshots_sin_reinferir(self):
        caso = next(c for c in self.casos if c["id"] == "N1")

        class ClienteHistorial:
            def __init__(self):
                self.rutas = []

            def llamada(self, metodo, ruta, datos=None):
                self.rutas.append(ruta)
                if metodo != "GET":
                    raise AssertionError("No debía enviar ni reanudar turnos")
                if ruta == "/api/tareas/control":
                    return 200, {"id": "control", "status": "error", "flujo": {"turno": 4},
                                 "mensajes": [{"turno": i, "rol": "user", "contenido": t["mensaje"]}
                                              for i, t in enumerate(caso["turnos"], 1)],
                                 "snapshots": [{"turno": i, "status": "completada", "veredicto": "APROBADO"}
                                               for i in range(1, 5)], "eventos": []}, None
                turno = int(ruta.rsplit("/", 1)[1])
                return 200, {"status": "completada", "veredicto": "APROBADO",
                             "entregas": ["precios_nuevos.py"]}, None

            def descargar_turno(self, tid, turno, nombre):
                return b"contenido recuperado"

        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            (raiz / "inicial").mkdir()
            for i in (1, 2):
                (raiz / "turnos" / f"{i:02d}" / "proyecto").mkdir(parents=True)
            (raiz / "turnos" / "03").mkdir(parents=True)
            ejecutar.escribir_json(raiz / "resultado.json", {
                "id": "N1", "nivel": 1, "id_tarea": "control", "turnos": [
                    {"turno": 1, "estado": "evaluado", "continuidad": "inicio",
                     "estado_orquestador": "completada", "oraculo": {"estado": "superado"}},
                    {"turno": 2, "estado": "evaluado", "continuidad": "mismo_chat",
                     "estado_orquestador": "completada", "oraculo": {"estado": "superado"}},
                    {"turno": 3, "estado": "error_entrega", "oraculo": {"estado": "no_ejecutado"}}]})
            cliente = ClienteHistorial()
            llamadas = []
            backend = type("Backend", (), {"ejecutar": lambda self, c, carpeta, turno:
                                            llamadas.append(turno) or {"estado": "superado"}})()
            resultado = ejecutar.ejecutar_caso(cliente, backend, caso, raiz, 4, "", False, reanudar=True)
            self.assertTrue(resultado["exito_funcional"], resultado)
            self.assertTrue(resultado["continuidad"], resultado)
            self.assertEqual(llamadas, [3, 4])
            self.assertEqual(len(resultado["turnos"]), 4)
            self.assertEqual(resultado["intentos"][0]["estado"], "error_entrega")
            self.assertTrue((raiz / "turnos" / "03" / "entrega" / "precios_nuevos.py").is_file())
            detalle = json.loads((raiz / "turnos" / "04" / "detalle.json").read_text(encoding="utf-8"))
            self.assertEqual(detalle["flujo"]["turno"], 4)
            self.assertTrue(detalle["recuperado_snapshot"])
            self.assertFalse(any(r.endswith(("/mensajes", "/reanudar")) for r in cliente.rutas))
            self.assertTrue(list((raiz / "intentos").glob("turno-03-*")))

    def test_reanudar_actualiza_max_turnos_de_configuracion(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp) / "caso"
            ejecutar.escribir_json(raiz.parent / "configuracion.json", {"max_turnos": 1})
            ejecutar.actualizar_max_turnos(raiz, 4)
            datos = json.loads((raiz.parent / "configuracion.json").read_text(encoding="utf-8"))
        self.assertEqual(datos["max_turnos"], 4)

    def test_resumen_reanudacion_conserva_los_demas_casos(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            for identificador in ("C1", "A1"):
                ejecutar.escribir_json(raiz / identificador / "resultado.json", {
                    "id": identificador, "nivel": 1, "turnos": [], "exito_funcional": False,
                    "continuidad": False, "aprobacion_orquestador": False})
            resultados = ejecutar.cargar_resultados(raiz)
            ejecutar.informe(raiz, resultados)
            resumen = json.loads((raiz / "resumen.json").read_text(encoding="utf-8"))
        self.assertEqual([c["id"] for c in resultados], ["A1", "C1"])
        self.assertEqual(resumen["resumen"]["casos"], 2)

    def test_reevaluacion_acotada_corrige_turnos_y_conserva_otros(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            ejecutar.escribir_json(raiz / "configuracion.json", {"max_turnos": 1})
            for identificador, nivel, estados in (("N4", 4, ["fallo"]),
                                                  ("N5", 5, ["no_verificado", "fallo", "superado", "superado"])):
                turnos = [{"turno": numero, "estado": "evaluado",
                           "continuidad": "inicio" if numero == 1 else "mismo_chat",
                           "estado_orquestador": "completada",
                           "oraculo": {"estado": estado, "codigo": int(estado == "fallo")},
                           "costo_conocido": 0, "costo_desconocido": False}
                          for numero, estado in enumerate(estados, 1)]
                ejecutar.escribir_json(raiz / f"{identificador}-r1" / "resultado.json", {
                    "id": identificador, "nivel": nivel, "turnos": turnos,
                    "exito_funcional": False, "continuidad": False, "aprobacion_orquestador": False})
            llamadas = []

            def oraculo(backend, caso, carpeta, turno):
                llamadas.append(caso["id"])
                return {"estado": "superado", "codigo": 0}

            with patch.object(sys, "argv", ["reevaluar", str(raiz), "--casos", "N5", "--max-turnos", "4"]), \
                    patch.object(reevaluar, "comprobar_oraculos", return_value=object()), \
                    patch.object(reevaluar, "ejecutar_oraculo", side_effect=oraculo):
                reevaluar.main()
            configuracion = json.loads((raiz / "configuracion.json").read_text(encoding="utf-8"))
            n4 = json.loads((raiz / "N4-r1" / "resultado.json").read_text(encoding="utf-8"))
            n5 = json.loads((raiz / "N5-r1" / "resultado.json").read_text(encoding="utf-8"))
            resumen = json.loads((raiz / "resumen.json").read_text(encoding="utf-8"))
            turno = json.loads((raiz / "N5-r1" / "turnos" / "01" / "turno.json").read_text(encoding="utf-8"))
        self.assertEqual(configuracion["max_turnos"], 4)
        self.assertEqual(llamadas, ["N5", "N5"])
        self.assertFalse(n4["exito_funcional"])
        self.assertNotIn("historial_oraculos", n4["turnos"][0])
        self.assertTrue(n5["exito_funcional"])
        self.assertTrue(n5["continuidad"])
        self.assertTrue(n5["aprobacion_orquestador"])
        self.assertEqual(n5["turnos"][0]["historial_oraculos"][0]["estado"], "no_verificado")
        self.assertEqual(turno["oraculo"]["estado"], "superado")
        self.assertEqual(resumen["resumen"]["casos"], 2)
        self.assertEqual(resumen["resumen"]["turnos_superados"], 4)

    def test_reevaluacion_rechaza_caso_ausente_antes_de_azure(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            ejecutar.escribir_json(raiz / "configuracion.json", {"max_turnos": 4})
            ejecutar.escribir_json(raiz / "N5-r1" / "resultado.json", {
                "id": "N5", "nivel": 5, "turnos": [], "exito_funcional": False,
                "continuidad": False, "aprobacion_orquestador": False})
            with patch.object(sys, "argv", ["reevaluar", str(raiz), "--casos", "N4"]), \
                    patch.object(reevaluar, "comprobar_oraculos") as disponibilidad, \
                    self.assertRaises(ValueError):
                reevaluar.main()
        disponibilidad.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
