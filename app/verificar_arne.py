"""Regresiones del arnés para los fallos adjudicados de la batería real."""
import hashlib
import importlib
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from . import estado as db, memoria, motor, verificacion
from .contratos import revisar_archivos, revisar_dictamen_requisitos, sintaxis_python
from .proveedores import Fallo


class SelectorFalso:
    def __init__(self, respuesta=None):
        self.respuesta = respuesta
        self.prompt = ""
        self.kwargs = {}
        self.llamadas = 0

    def pedir(self, *args, **kwargs):
        self.llamadas += 1
        self.prompt = args[2]
        self.kwargs = kwargs
        if self.respuesta is None:
            raise AssertionError("No debía invocarse el modelo")
        salida = self.respuesta["archivos"] if "archivos" in self.respuesta else self.respuesta
        return salida, "independiente:modelo", 1


class Arnes(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(db, "DB", base / "test.sqlite"))
        self.enterContext(patch.object(db, "TASKS", base / "tareas"))
        self.enterContext(patch.dict(os.environ, {"OR27_EMBEDDINGS": "0"}, clear=False))
        db.iniciar()
        memoria.iniciar()

    def tarea(self, rutas=("informe.json",), originales=None, criterios=None):
        tid = db.crear("Regresión del arnés")
        t = db.obtener(tid)
        t["plan"] = [{"titulo": "Entrega", "instruccion": "Entrega", "tipo": "codigo", "rutas": list(rutas)}]
        t["flujo"].update(turno=1, ronda=1, modo="texto", criterios=criterios or ["Cumplir la petición"],
                          entregas={}, dictamenes=[], archivos_proyecto=originales or {}, planificador="autor")
        db.actualizar(t)
        return t

    def test_informe_conserva_esquema_y_rutas_reales(self):
        solicitud = ("Entrega informe.json con resumen, componentes, hallazgos, pruebas y limites. "
                     "Cada hallazgo incluye archivo, problema, impacto, evidencia y prioridad.")
        datos = {k: [] for k in ("resumen", "componentes", "hallazgos", "pruebas", "limites")}
        datos.update(resumen="Análisis", hallazgos=[{"archivo": "facturacion/almacen.py", "problema": "Escape",
                       "impacto": "Escritura fuera", "evidencia": "No hay guarda", "prioridad": "alta"}])
        obj = {"archivos": [{"ruta": "informe.json", "contenido": json.dumps(datos)}]}
        self.assertEqual(revisar_archivos(obj, ["informe.json"], solicitud=solicitud,
                                          fuentes={"facturacion/almacen.py"}), obj["archivos"])
        falta = dict(datos)
        falta.pop("pruebas")
        with self.assertRaises(Fallo):
            revisar_archivos({"archivos": [{"ruta": "informe.json", "contenido": json.dumps(falta)}]},
                             ["informe.json"], solicitud=solicitud)
        inventada = json.loads(json.dumps(datos))
        inventada["hallazgos"][0]["archivo"] = "Servicio de emisión"
        with self.assertRaises(Fallo):
            revisar_archivos({"archivos": [{"ruta": "informe.json", "contenido": json.dumps(inventada)}]},
                             ["informe.json"], solicitud=solicitud, fuentes={"facturacion/almacen.py"})

    def test_sintaxis_python_se_valida_antes_de_revisar(self):
        valido = {"archivos": [{"ruta": "modelos.py", "contenido": "class Contacto:\n    pass\n"}]}
        self.assertEqual(revisar_archivos(valido, ["modelos.py"]), valido["archivos"])
        invalido = {"archivos": [{"ruta": "modelos.py", "contenido": " @dataclass\nclass Contacto:\n    pass\n"}]}
        with self.assertRaises(Fallo):
            revisar_archivos(invalido, ["modelos.py"])
        self.assertEqual(sintaxis_python([valido["archivos"][0]]), {"modelos.py": "valido"})
        self.assertIn("linea 1", sintaxis_python([invalido["archivos"][0]])["modelos.py"])

    def test_matriz_exige_cobertura_y_veredicto_coherente(self):
        criterios = ["Primero", "Segundo"]
        obj = {"veredicto": "APROBADO", "evidencia": "Todo cubierto", "cambios": "", "evaluaciones": [
            {"id": "R1", "requisito": "Primero", "estado": "CUMPLE", "evidencia": "Código"},
            {"id": "R2", "requisito": "Segundo", "estado": "CUMPLE", "evidencia": "Prueba"}]}
        self.assertEqual(revisar_dictamen_requisitos(obj, criterios), obj)
        incompleto = dict(obj, evaluaciones=obj["evaluaciones"][:1])
        with self.assertRaises(Fallo):
            revisar_dictamen_requisitos(incompleto, criterios)
        incoherente = dict(obj, evaluaciones=[obj["evaluaciones"][0],
                           {"id": "R2", "requisito": "Segundo", "estado": "INCIERTO", "evidencia": "Falta código"}])
        with self.assertRaises(Fallo):
            revisar_dictamen_requisitos(incoherente, criterios)
        incoherente["veredicto"] = "INCIERTO"
        incoherente["cambios"] = "Recuperar evidencia"
        self.assertEqual(revisar_dictamen_requisitos(incoherente, criterios), incoherente)

    def test_auditoria_no_convierte_el_motor_en_requisito(self):
        t = self.tarea()
        t["request"] = ("Audita el proyecto sin modificarlo. Entrega informe.json con hallazgos y pruebas, "
                        "y distingue evidencia estática de resultados pendientes de ejecución.")
        selector = SelectorFalso({"limite": "", "criterios": ["Cubrir la auditoría"], "pasos": [
            {"titulo": "Informe", "instruccion": "Analizar las fuentes", "tipo": "complejo",
             "rutas": ["informe.json"]}]})
        self.assertTrue(motor.planificar(t, selector))
        self.assertIn("no añadas Docker, ACI ni resultados runtime", selector.prompt)
        self.assertIn("distingue evidencia estática de ejecuciones pendientes", selector.prompt)
        self.assertIn("1 a 10 criterios", selector.prompt)
        self.assertIn("agrupando requisitos heredados relacionados", selector.prompt)

    def test_revisor_ajusta_criterios_de_ejecucion_no_solicitada(self):
        t = self.tarea(criterios=["Informe completo", "Ejecutar pruebas en Docker"])
        t["request"] = "Audita el proyecto sin modificarlo y entrega informe.json con pruebas especificadas."
        selector = SelectorFalso({"veredicto": "APROBADO", "evidencia": "La auditoría cumple", "cambios": "",
                                  "evaluaciones": [
                                      {"id": "R1", "requisito": "Informe completo", "estado": "CUMPLE",
                                       "evidencia": "Cubre las fuentes"},
                                      {"id": "R2", "requisito": "Ejecutar pruebas en Docker", "estado": "CUMPLE",
                                       "evidencia": "La ejecución era un añadido no contractual"}]})
        motor.dictaminar(t, selector, [], contexto={}, fuentes=[], proyecto=[])
        self.assertEqual(t["veredicto"], "APROBADO")
        self.assertIn("Si un criterio R exige ejecución", selector.prompt)
        self.assertIn("no lo uses para FALLA o INCIERTO", selector.prompt)

    def test_contexto_reserva_fuente_y_excluye_entrega_actual(self):
        original = {"ruta": "modulo.py", "contenido": "def real():\n    return 1\n"}
        informe = {"ruta": "informe.json", "contenido": "x" * (memoria.MAX_CONTEXTO + 5000)}
        t = self.tarea(originales={"modulo.py": "hash"})
        t["flujo"]["turno"] = 4
        with patch.object(memoria, "recuperar", return_value=([], 0)):
            salida = memoria.contexto(t, [original, informe], "auditoría", [informe])
        self.assertIn(dict(original, origen="fuente_completa"), salida)
        self.assertFalse(any(a["ruta"] == "informe.json" for a in salida))
        self.assertEqual(memoria.fuentes_faltantes(t, [original, informe], salida), [])
        self.assertEqual(memoria.fuentes_faltantes(t, [original, informe], []), ["modulo.py"])

    def test_revision_sin_fuente_obligatoria_es_incierta(self):
        t = self.tarea(originales={"modulo.py": "hash"})
        proyecto = [{"ruta": "modulo.py", "contenido": "X = 1"}]
        motor.dictaminar(t, SelectorFalso(), [], fuentes=[], proyecto=proyecto)
        self.assertEqual(t["veredicto"], "INCIERTO")
        self.assertIn("Faltan fuentes obligatorias", t["review"])

    def test_python_sin_verificacion_independiente_es_incierto(self):
        t = self.tarea(rutas=("modulo.py",))
        motor.dictaminar(t, SelectorFalso(), [], fuentes=[], proyecto=[], independiente=None)
        self.assertEqual(t["veredicto"], "INCIERTO")
        self.assertIn("evidencia ejecutable independiente", t["review"])

    def test_presupuesto_de_entrega_excluye_turnos_anteriores(self):
        t = self.tarea(rutas=("servicio.py", "persistencia.py", "pruebas.py"))
        t["flujo"]["turno"] = 4
        t["flujo"]["entregas"] = {
            "heredado.py": {"turno": 3},
            "servicio.py": {"turno": 4},
            "persistencia.py": {"turno": 4},
        }
        archivos = [
            {"ruta": "heredado.py", "contenido": "x" * 78264},
            {"ruta": "servicio.py", "contenido": "x" * 20851},
            {"ruta": "persistencia.py", "contenido": "x" * 18434},
        ]
        self.assertEqual(motor.espacio_disponible(t, archivos, {"pruebas.py"}), 80715)
        self.assertLessEqual(44931, motor.espacio_disponible(t, archivos, {"pruebas.py"}))
        self.assertEqual([a["ruta"] for a in motor.entregas_turno(t, archivos)],
                         ["servicio.py", "persistencia.py"])

    def test_suite_independiente_no_ve_implementacion_ni_entra_en_entrega(self):
        t = self.tarea(rutas=("modulo.py",))
        prueba = "import unittest\nclass T(unittest.TestCase):\n    def test_publico(self):\n        pass\n"
        selector = SelectorFalso({"archivos": [{"ruta": "or27_verificacion.py", "contenido": prueba}]})
        implementacion = [{"ruta": "modulo.py", "contenido": "def calcular(x):\n    return x * 41 + 1\n"}]
        with patch.object(motor, "archivos_trabajo", return_value=implementacion):
            verificacion.generar(t, selector)
            verificacion.generar(t, selector)
        self.assertEqual(selector.llamadas, 1)
        self.assertIn("def calcular", selector.prompt)
        self.assertIn("no fije un tipo o precondición", selector.prompt)
        self.assertNotIn("return x * 41 + 1", selector.prompt)
        self.assertEqual(verificacion.contenido(t), prueba)
        self.assertNotIn("or27_verificacion.py", t["flujo"]["entregas"])
        captura = {}
        with patch.object(verificacion.ejecucion, "ejecutar_proyecto",
                          side_effect=lambda archivos, patron, directorio_evidencias=None, arranque_web=False: captura.update(archivos=archivos, patron=patron, arranque_web=arranque_web) or
                              # El sandbox simulado falla contra el producto mutado, como una suite que discrimina.
                              dict(ok="return x * 41 + 1" in archivos[0]["contenido"], salida="Ran 1 test\nOK", error="", motor="Azure simulado")):
            resultado = verificacion.ejecutar(t, implementacion)
        self.assertTrue(resultado["ok"])
        self.assertEqual(captura["patron"], verificacion.PATRON)
        self.assertEqual(captura["archivos"][-1]["contenido"], prueba)
        self.assertEqual(t["flujo"]["pruebas_independientes"][-1]["origen"], "independiente")

    def test_suite_web_comparte_contrato_de_arranque(self):
        t = self.tarea(rutas=("app.py", "static/index.html"))
        prueba = "import unittest\nclass T(unittest.TestCase):\n    def test_publico(self): pass\n"
        selector = SelectorFalso({"archivos": [{"ruta": "or27_verificacion.py", "contenido": prueba}]})
        with patch.dict(os.environ, {"OR27_MOTOR_PRUEBAS": "azure", "OR27_AZURE_PIPELINE": "build-v1"}), \
                patch.object(motor, "archivos_trabajo", return_value=[]):
            verificacion.generar(t, selector)
        self.assertIn("OR27_BASE_URL", selector.prompt)
        self.assertIn("no lances ni detengas procesos", selector.prompt)
        self.assertIn("HOST", selector.prompt)
        self.assertIn("DB_PATH", selector.prompt)

    def test_validacion_web_rechaza_arranque_manual(self):
        valida = ("import os, unittest\nclass T(unittest.TestCase):\n"
                  "    def test_url(self): self.assertTrue(os.environ['OR27_BASE_URL'])\n")
        self.assertEqual(verificacion.validar_suite(
            {"archivos": [{"ruta": "or27_verificacion.py", "contenido": valida}]}, web=True)[0]["contenido"], valida)
        with self.assertRaises(Fallo):
            verificacion.validar_suite({"archivos": [{"ruta": "or27_verificacion.py",
                "contenido": "import unittest\nclass T(unittest.TestCase):\n    def test_url(self): pass\n"}]}, web=True)
        with self.assertRaises(Fallo):
            verificacion.validar_suite({"archivos": [{"ruta": "or27_verificacion.py",
                "contenido": "import subprocess, unittest\n" + valida}]}, web=True)

    def test_suite_nueva_conserva_contrato_y_cubre_base_inexistente(self):
        t = self.tarea(rutas=("modulo.py",))
        anterior = ("import unittest\nclass T(unittest.TestCase):\n"
                    "    def test_identificadores_textuales_y_enteros(self): pass\n")
        verificacion.guardar_suite(t, {"ruta": verificacion.NOMBRE, "contenido": anterior}, "anterior", 1)
        t["flujo"]["turno"] = 2
        db.actualizar(t)
        nueva = ("import unittest\nclass T(unittest.TestCase):\n"
                 "    def test_base_inexistente(self): pass\n")
        selector = SelectorFalso({"archivos": [{"ruta": verificacion.NOMBRE, "contenido": nueva}]})
        verificacion.generar(t, selector)
        self.assertIn("test_identificadores_textuales_y_enteros", selector.prompt)
        self.assertIn("rutas padre existentes", selector.prompt)
        self.assertIn("API pública sobre una base migrada", selector.prompt)
        self.assertIn("orden de operaciones", selector.prompt)
        self.assertIn("registros vigentes", selector.prompt)
        self.assertIn("estructura pública de retorno exacta", selector.prompt)
        self.assertIn("suite_anterior", selector.prompt)
        self.assertIn(anterior, verificacion.contenido(t))
        self.assertIn(nueva, verificacion.contenido(t))
        captura = {}
        with patch.object(verificacion.ejecucion, "ejecutar_proyecto",
                          side_effect=lambda archivos, patron, directorio_evidencias=None, arranque_web=False: captura.update(archivos=archivos, patron=patron, arranque_web=arranque_web) or
                              dict(ok=True, salida="Ran 2 tests\nOK", error="", motor="Azure simulado")):
            verificacion.ejecutar(t, [])
        self.assertEqual(captura["patron"], verificacion.PATRON)
        self.assertEqual([a["ruta"] for a in captura["archivos"]],
                         ["or27_t1_verificacion.py", "or27_verificacion.py"])
        with self.assertRaises(Fallo):
            verificacion.validar_suite({"archivos": [{"ruta": verificacion.NOMBRE,
                                        "contenido": "import unittest\nclass T(unittest.TestCase):\n    pass\n"}]},
                                       {"test_identificadores_textuales_y_enteros"})

    def test_repara_modulo_heredado_sin_tocar_suite_actual(self):
        t = self.tarea(rutas=("modulo.py",))
        anterior = ("import unittest\nclass T(unittest.TestCase):\n"
                    "    def test_color(self): self.assertRegex('#00f0ff', r'#00ffff')\n")
        verificacion.guardar_suite(t, {"ruta": verificacion.NOMBRE, "contenido": anterior}, "anterior", 1)
        t["flujo"]["turno"] = 2
        db.actualizar(t)
        actual = "import unittest\nclass T(unittest.TestCase):\n    def test_nuevo(self): pass\n"
        verificacion.generar(t, SelectorFalso({"archivos": [{"ruta": verificacion.NOMBRE, "contenido": actual}]}))
        reparada = anterior.replace("#00ffff", "#00f0ff")
        selector = SelectorFalso({"archivos": [{"ruta": verificacion.NOMBRE, "contenido": reparada}]})
        resultado = {"ok": False, "salida": "FAIL: test_color (or27_t1_verificacion.T)", "error": ""}
        juicio = {"veredicto": "APROBADO", "revisor": "revisor:modelo"}
        self.assertTrue(verificacion.reparar(t, selector, resultado, juicio))
        previa = t["flujo"]["suites_anteriores"][0]
        self.assertEqual(verificacion.contenido_meta(t, previa), reparada)
        self.assertEqual(verificacion.contenido_actual(t), actual)
        self.assertEqual(previa["modelo"], "independiente:modelo")
        self.assertEqual(t["flujo"]["reparaciones_verificacion"][-1]["anterior"]["archivo"], previa["archivo"])

    def test_aprobado_con_suite_roja_no_anula_el_fallo(self):
        t = self.tarea(rutas=("modulo.py",))
        selector = SelectorFalso({"veredicto": "APROBADO", "evidencia": "El producto cumple", "cambios": "",
                                  "evaluaciones": [{"id": "R1", "requisito": "Cumplir la petición",
                                                    "estado": "CUMPLE", "evidencia": "Revisión estática"}]})
        independiente = {"ok": False, "salida": "test_identificadores_textuales_y_enteros ERROR: id textual rechazado"}
        with patch.object(verificacion, "reparar", return_value=False):
            motor.dictaminar(t, selector, [], contexto={"pruebas": [{"ok": True, "salida": "OK"}]},
                             fuentes=[], proyecto=[], independiente=independiente)
        self.assertEqual(t["veredicto"], "RECHAZADO")
        self.assertIn("id textual rechazado", t["review"])
        self.assertIn("U-INDEPENDIENTE", t["review"])

    def test_suite_reparada_y_verde_permite_aprobar(self):
        t = self.tarea(rutas=("modulo.py",))
        selector = SelectorFalso({"veredicto": "APROBADO", "evidencia": "Las expectativas inválidas fueron aisladas",
                                  "cambios": "", "evaluaciones": [{"id": "R1", "requisito": "Cumplir la petición",
                                  "estado": "CUMPLE", "evidencia": "Contrato y código coherentes"}]})
        with (patch.object(verificacion, "reparar", return_value=True),
              patch.object(verificacion, "ejecutar", return_value={"ok": True, "salida": "OK"})):
            motor.dictaminar(t, selector, [], contexto={"pruebas": [{"ok": True, "salida": "OK"}]},
                             fuentes=[], proyecto=[], independiente={"ok": False, "salida": "rojo"})
        self.assertEqual(t["veredicto"], "APROBADO")
        self.assertIn("nueva ejecución terminó en verde", t["review"])

    def test_correccion_acepta_solo_las_rutas_modificadas(self):
        t = self.tarea(rutas=("a.py", "b.py"))
        t["flujo"]["entregas"] = {"a.py": {"modelo": "autor:uno"}, "b.py": {"modelo": "autor:dos"}}
        t["flujo"]["dictamenes"] = [{"turno": 1, "revisor": "juez:modelo"}]
        selector = SelectorFalso({"archivos": [{"ruta": "a.py", "contenido": "A = 1\n"}]})
        with patch.object(motor, "archivos_trabajo", return_value=[]):
            motor.corregir(t, selector, [])
        self.assertEqual(set(t["flujo"]["entregas"]), {"a.py", "b.py"})
        self.assertIn("solo los archivos que necesiten cambios", selector.prompt)
        self.assertIn("orden de operaciones", selector.prompt)
        with self.assertRaises(Fallo):
            motor.revisar_correccion({"archivos": [{"ruta": "c.py", "contenido": "C = 1\n"}]}, t, set())

    def test_revisor_recibe_fallo_y_excluye_al_disenador(self):
        t = self.tarea(rutas=("modulo.py",))
        t["flujo"]["verificacion_independiente"] = {"modelo": "disenador:modelo"}
        t["flujo"]["partes_informe"] = [{"turno": 1, "modelo": "redactor:uno"},
                                         {"turno": 1, "modelo": "redactor:dos"}]
        selector = SelectorFalso({"veredicto": "RECHAZADO", "evidencia": "La prueba demuestra el incumplimiento",
                                  "cambios": "Corregir la implementación", "evaluaciones": [
                                      {"id": "R1", "requisito": "Cumplir la petición", "estado": "FALLA",
                                       "evidencia": "La prueba independiente falla"}]})
        independiente = {"ok": False, "salida": "Fallo de contrato", "error": "Fallo de contrato"}
        motor.dictaminar(t, selector, [], contexto={"independiente": independiente,
                                                   "pruebas": [{"ok": True, "salida": "OK"}]}, independiente=independiente)
        self.assertEqual(t["veredicto"], "RECHAZADO")
        self.assertIn("disenador:modelo", selector.kwargs["autores"])
        self.assertTrue({"redactor:uno", "redactor:dos"} <= selector.kwargs["autores"])
        t["flujo"]["entregas"]["modulo.py"] = {"modelo": "ultimo:modelo"}
        corrector = SelectorFalso({"archivos": [{"ruta": "modulo.py", "contenido": "X = 1\n"}]})
        with patch.object(motor, "archivos_trabajo", return_value=[]):
            motor.corregir(t, corrector, [])
        self.assertEqual({"redactor:uno", "redactor:dos", "ultimo:modelo"}, corrector.kwargs["evitar"])

    def informe_fragmentado(self, interrumpir=False, previo=True, grande=False, tipo="complejo"):
        fuente = "X = 1\n"
        originales = {"modulo.py": hashlib.sha256(fuente.encode("utf-8")).hexdigest()}
        t = self.tarea(originales=originales, criterios=["Primero", "Segundo", "Tercero", "Cuarto"])
        t["plan"] = [{"titulo": "Informe", "instruccion": "Actualiza el informe", "tipo": tipo,
                      "rutas": ["informe.json"], "estado": "pendiente", "modelo": ""}]
        t["request"] = ("Entrega informe.json con resumen, componentes, hallazgos, pruebas y limites. "
                        "Cada hallazgo incluye archivo, problema, impacto, evidencia y prioridad.")
        db.guardar(db.TASKS / t["id"] / "proyecto" / "base" / "modulo.py", fuente)
        base = {"resumen": "Anterior", "componentes": [{"id": "C0", "nombre": "Base"}], "hallazgos": [
                    {"id": "H1", "archivo": "modulo.py", "problema": "Original", "impacto": "Previo",
                     "evidencia": "Original", "prioridad": "alta"}],
                "modelo_amenazas": [{"id": "T1", "amenaza": "Conservada"}],
                "pruebas": [{"id": "P0", "descripcion": "Previa"}], "limites": ["Estático"]}
        if not previo:
            base = {}
        if grande:
            base["notas"] = [{"id": f"N{i}", "detalle": "x" * 180} for i in range(250)]
        if previo:
            t["flujo"]["turno"] = 0
            motor.conservar(t, [{"ruta": "informe.json", "contenido": json.dumps(base)}], "previo", 99)
            t["flujo"]["turno"] = 1
            db.actualizar(t)
        hallazgo = ({"id": "H1", "problema": "Uno"} if previo else
                    {"id": "H1", "archivo": "modulo.py", "problema": "Uno", "impacto": "Previo",
                     "evidencia": "Ampliada", "prioridad": "alta"})
        partes = [
            {"resumen": "Inicial", "componentes": [], "hallazgos": [hallazgo],
             "pruebas": [], "limites": []},
            {"resumen": "Ampliado", "pruebas": [{"id": "P1", "descripcion": "Primera"}]},
            {"componentes": [{"id": "C1"}], "hallazgos": [{"id": "H1", "evidencia": "Ampliada"}],
             "limites": (["Estático"] if previo else []) + ["Sin ejecución"], "fragmento": 1},
        ]
        if grande:
            partes[0]["migracion_compatible"] = {"pasos": [
                {"id": f"M{i}", "sql": "m" * 180} for i in range(200)]}
            partes[1]["analisis_consultas_paginacion"] = {"consultas": [
                {"id": f"C{i}", "sql": "a" * 180} for i in range(100)]}
        llamadas = []

        class SelectorPartes:
            def __init__(self):
                self.evento = 0
                self.interrumpir = interrumpir

            def pedir(self, *args, **kwargs):
                indice = int(args[0].split("Fragmento ")[1].split("/")[0])
                llamadas.append(args)
                if self.interrumpir and indice == 3:
                    self.interrumpir = False
                    raise Fallo("tiempo", "Interrupción simulada")
                self.evento += 1
                return ([{"ruta": f"parte-{indice}.json", "contenido": json.dumps(partes[indice - 1])}],
                        f"modelo-{indice}", self.evento)

        selector = SelectorPartes()
        if interrumpir:
            with self.assertRaises(Fallo):
                motor.producir(t, selector)
            t = db.obtener(t["id"])
            self.assertEqual(t["plan"][0]["estado"], "pendiente")
            self.assertEqual([p["indice"] for p in t["flujo"]["partes_informe"]], [1, 2])
            if previo:
                self.assertEqual(t["flujo"]["entregas"]["informe.json"]["evento"], 99)
            else:
                self.assertNotIn("informe.json", t["flujo"]["entregas"])
        motor.producir(t, selector)
        esperadas = 4 if interrumpir else 3
        self.assertEqual(len(llamadas), esperadas)
        indices = [int(args[2].rsplit('"fragmento": ', 1)[1].splitlines()[0].rstrip(",")) for args in llamadas]
        self.assertEqual(indices, [1, 2, 3] if not interrumpir else [1, 2, 3, 3])
        for args, indice in zip(llamadas, indices):
            self.assertEqual(args[1], "complejo")
            self.assertIn(f"Devuelve exactamente la ruta parte-{indice}.json", args[2])
        self.assertIn('"resumen": "Inicial"', llamadas[1][2])
        self.assertIn('"id": "P1"', llamadas[2][2])
        entregado = next(a for a in motor.leer_version(t) if a["ruta"] == "informe.json")
        datos = json.loads(entregado["contenido"])
        self.assertEqual(datos["resumen"], "Ampliado")
        self.assertEqual(datos.get("modelo_amenazas"), base.get("modelo_amenazas"))
        self.assertEqual(datos["hallazgos"], [{"id": "H1", "archivo": "modulo.py", "problema": "Uno",
                                               "impacto": "Previo", "evidencia": "Ampliada", "prioridad": "alta"}])
        self.assertEqual([p["id"] for p in datos["pruebas"]], (["P0"] if previo else []) + ["P1"])
        self.assertEqual(datos["componentes"], ([{"id": "C0", "nombre": "Base"}] if previo else []) + [{"id": "C1"}])
        self.assertEqual(datos["limites"], (["Estático"] if previo else []) + ["Sin ejecución"])
        self.assertNotIn("fragmento", datos)
        self.assertEqual(set(t["flujo"]["entregas"]), {"informe.json"})
        if grande:
            self.assertGreater(len(json.dumps(datos, ensure_ascii=False, indent=2)), 120000)
            self.assertLessEqual(len(entregado["contenido"]), 120000)
            self.assertNotIn("\n", entregado["contenido"])
            self.assertEqual(len(datos["notas"]), 250)
            self.assertEqual(len(datos["migracion_compatible"]["pasos"]), 200)
            self.assertEqual(len(datos["analisis_consultas_paginacion"]["consultas"]), 100)
        self.assertEqual(t["flujo"]["entregas"]["informe.json"]["evento"], 3)
        self.assertEqual(t["flujo"]["entregas"]["informe.json"]["modelo"], "modelo-3")
        for parte in t["flujo"]["partes_informe"]:
            ruta = db.TASKS / t["id"] / parte["archivo"]
            self.assertEqual(json.loads(ruta.read_text(encoding="utf-8")), partes[parte["indice"] - 1])
        return t

    def test_informe_en_tres_partes_conserva_campos_y_trazabilidad(self):
        self.informe_fragmentado()

    def test_informe_nuevo_en_tres_partes_conserva_campos_obligatorios(self):
        self.informe_fragmentado(previo=False)

    def test_informe_se_fragmenta_aunque_el_plan_lo_etiquete_codigo(self):
        self.informe_fragmentado(previo=False, tipo="codigo")

    def test_informe_reanuda_despues_del_segundo_fragmento(self):
        self.informe_fragmentado(interrumpir=True)

    def test_informe_grande_cabe_compacto_sin_descontar_dos_veces_el_anterior(self):
        self.informe_fragmentado(grande=True)

    def test_compactacion_preserva_estructura_y_rechaza_perdida_de_ids(self):
        t = self.tarea(criterios=["Primero", "Segundo", "Tercero", "Cuarto"])
        t["plan"][0].update(tipo="complejo", estado="pendiente")
        t["request"] = ("Entrega informe.json con resumen, componentes, hallazgos, pruebas y limites. "
                        "Cada hallazgo incluye archivo, problema, impacto, evidencia y prioridad.")
        base = {"resumen": "Anterior", "componentes": [], "hallazgos": [
                    {"id": "H1", "archivo": "informe.json", "problema": "Uno", "impacto": "Uno",
                     "evidencia": "Uno", "prioridad": "alta"}], "pruebas": [], "limites": [],
                "notas": [{"id": "N1", "detalle": "x" * 70000}]}
        t["flujo"]["turno"] = 0
        motor.conservar(t, [{"ruta": "informe.json", "contenido": json.dumps(base)}], "previo", 99)
        t["flujo"]["turno"] = 1
        db.actualizar(t)
        ampliacion = [{"id": "A1", "detalle": "y" * 59000}]
        compactado = json.loads(json.dumps(base))
        compactado["notas"][0]["detalle"] = "Breve"
        compactado["ampliacion"] = [{"id": "A1", "detalle": "Breve"}]
        llamadas = []

        class SelectorCompactacion:
            def pedir(self, *args, **kwargs):
                llamadas.append(args)
                if "Compactación" in args[0]:
                    return ([{"ruta": "informe.json", "contenido": json.dumps(compactado)}], "compactador", 4)
                indice = int(args[0].split("Fragmento ")[1].split("/")[0])
                contenido = {"ampliacion": ampliacion} if indice == 1 else {}
                return ([{"ruta": f"parte-{indice}.json", "contenido": json.dumps(contenido)}],
                        f"modelo-{indice}", indice)

        motor.producir(t, SelectorCompactacion())
        self.assertEqual(len(llamadas), 4)
        self.assertIn("Compactación", llamadas[-1][0])
        self.assertEqual(llamadas[-1][1], "complejo")
        datos = json.loads(motor.leer_version(t)[0]["contenido"])
        self.assertEqual(datos, compactado)
        self.assertLessEqual(len(motor.leer_version(t)[0]["contenido"]), 120000)
        self.assertEqual(t["flujo"]["entregas"]["informe.json"]["modelo"], "compactador")
        perdido = json.loads(json.dumps(datos))
        perdido["notas"] = []
        selector = SelectorFalso({"archivos": [{"ruta": "informe.json", "contenido": json.dumps(perdido)}]})
        with self.assertRaises(Fallo):
            motor.compactar_informe(t, selector, t["plan"][0], datos, 120000)

    def test_correccion_fragmentada_reanuda_la_ronda_dos(self):
        t = self.tarea(criterios=["Primero", "Segundo", "Tercero", "Cuarto"])
        t["plan"][0].update(tipo="complejo", estado="completado")
        base = {"resumen": "Anterior", "componentes": [], "hallazgos": [
                    {"archivo": "informe.json", "problema": "Duplicado", "impacto": "Ambigüedad",
                     "evidencia": "Dos entradas", "prioridad": "alta"}], "pruebas": [], "limites": []}
        motor.conservar(t, [{"ruta": "informe.json", "contenido": json.dumps(base)}], "autor:previo", 99)
        t["flujo"]["partes_informe"] = [{"turno": 1, "ronda": 1, "modelo": "autor:previo"}]
        t["flujo"]["dictamenes"] = [{"turno": 1, "revisor": "juez:modelo"}]
        t["review"] = "Elimina duplicados y conserva el resto."
        t["veredicto"] = "RECHAZADO"
        salidas = [{"resumen": "Corregido"}, {"pruebas": [{"id": "P1", "descripcion": "Nueva"}]},
                   {"limites": ["Sin ejecución"]}]
        llamadas = []

        class SelectorCorreccion:
            def __init__(self):
                self.evento = 0
                self.fallo = True

            def pedir(self, *args, **kwargs):
                indice = int(args[0].split("Fragmento ")[1].split("/")[0])
                llamadas.append((args, kwargs))
                if self.fallo and indice == 3:
                    self.fallo = False
                    raise Fallo("tiempo", "Interrupción simulada")
                self.evento += 1
                return ([{"ruta": f"parte-{indice}.json", "contenido": json.dumps(salidas[indice - 1])}],
                        f"corrector:{indice}", self.evento)

        selector = SelectorCorreccion()
        with self.assertRaises(Fallo):
            motor.corregir(t, selector, motor.leer_version(t))
        t = db.obtener(t["id"])
        self.assertEqual(t["flujo"]["ronda"], 2)
        self.assertEqual([p["indice"] for p in t["flujo"]["partes_informe"] if p.get("ronda") == 2], [1, 2])
        self.assertEqual(t["veredicto"], "RECHAZADO")
        motor.corregir(t, selector, motor.leer_version(t))
        indices = [int(args[0].split("Fragmento ")[1].split("/")[0]) for args, _ in llamadas]
        self.assertEqual(indices, [1, 2, 3, 3])
        for args, kwargs in llamadas:
            self.assertIn("Elimina duplicados", args[2])
            self.assertEqual(kwargs["autores"], {"juez:modelo"})
            self.assertIn("autor:previo", kwargs["evitar"])
        self.assertEqual(t["review"], "")
        self.assertEqual(t["veredicto"], "")
        self.assertEqual(t["plan"][0]["estado"], "completado")
        datos = json.loads(motor.leer_version(t)[0]["contenido"])
        self.assertEqual(datos["resumen"], "Corregido")
        self.assertEqual(datos["hallazgos"], base["hallazgos"])
        self.assertEqual(datos["pruebas"], salidas[1]["pruebas"])
        self.assertEqual(datos["limites"], salidas[2]["limites"])
        self.assertEqual(t["flujo"]["entregas"]["informe.json"]["version"], 2)

    def test_fusion_no_concatena_indices_ni_planes_numerados_repetidos(self):
        anterior = {"indices": [{"nombre": "ux_facturas_clave", "coste": "Escritura"}],
                    "pasos": [{"numero": 1, "nombre": "Plan antiguo"},
                              {"numero": 2, "nombre": "Otro paso antiguo"}]}
        nuevo = {"indices": [{"nombre": "ux_facturas_clave", "consulta_que_acelera": "Por clave",
                               "coste_escritura": "Una entrada"}],
                 "pasos": [{"numero": 1, "nombre": "Plan nuevo"},
                           {"numero": 2, "nombre": "Dependencia nueva"},
                           {"numero": 3, "nombre": "Cierre"}]}
        salida = motor.fusionar_valor(anterior, nuevo)
        self.assertEqual(salida["indices"], nuevo["indices"])
        self.assertEqual(salida["pasos"], nuevo["pasos"])
        distintos = motor.fusionar_valor([{"id": "H1", "ruta": "a.py", "nombre": "mismo"}],
                                         [{"id": "H2", "ruta": "a.py", "nombre": "mismo"}])
        self.assertEqual([x["id"] for x in distintos], ["H1", "H2"])

    def test_fusion_actualiza_componentes_y_secuencias_ordenadas(self):
        anterior = {"componentes": [{"modulo": "reservas/servicio.py", "descripcion": "Anterior"},
                                    {"modulo": "reservas/calendario.py", "descripcion": "Conservar"}],
                    "pasos": [{"orden": 1, "detalle": "Traza anterior"},
                              {"orden": 2, "detalle": "Otro paso anterior"}]}
        nuevo = {"componentes": [{"modulo": "reservas/servicio.py", "etapa": "Actualizada"}],
                 "pasos": [{"orden": 1, "detalle": "Traza nueva completa"}]}
        salida = motor.fusionar_valor(anterior, nuevo)
        self.assertEqual(salida["componentes"], [{"modulo": "reservas/servicio.py", "etapa": "Actualizada"},
                                                 {"modulo": "reservas/calendario.py", "descripcion": "Conservar"}])
        self.assertEqual(salida["pasos"], nuevo["pasos"])
        self.assertEqual(motor.fusionar_valor(["A", "B"], ["B", "C"]), ["B", "C"])
        self.assertEqual(motor.fusionar_valor(["A"], []), ["A"])
        reglas = motor.fusionar_valor([{"regla": "Idempotencia", "estado": "Antiguo"}],
                                      [{"regla": "Idempotencia", "estado": "Actualizado"}], "contraste_readme")
        self.assertEqual(reglas, [{"regla": "Idempotencia", "estado": "Actualizado"}])
        casos = motor.fusionar_valor([{"caso": "Misma clave", "resultado_esperado": "Uno"}],
                                     [{"caso": "Misma clave", "accion": "Repetir", "resultado_esperado": "Uno"}],
                                     "casos_idempotencia")
        self.assertEqual(casos, [{"caso": "Misma clave", "accion": "Repetir", "resultado_esperado": "Uno"}])
        propuestos = motor.fusionar_valor(["Caso en prosa", {"id": "CP1", "caso": "Estructurado"}],
                                          ["Caso en prosa", {"id": "CP1", "caso": "Estructurado"}],
                                          "casos_propuestos")
        self.assertEqual(propuestos, [{"id": "CP1", "caso": "Estructurado"}])
        catalogo = motor.fusionar_valor(
            [{"nombre": "Caso heredado", "entrada": "x", "resultado_esperado": "y"},
             {"id": "C01", "nombre": "Anterior", "entrada": "x"}],
            [{"id": "C01", "nombre": "Vigente", "entrada": "x2"},
             {"id": "C02", "nombre": "Nuevo", "entrada": "z"}], "casos_propuestos")
        self.assertEqual(catalogo, [{"id": "C01", "nombre": "Vigente", "entrada": "x2"},
                                    {"id": "C02", "nombre": "Nuevo", "entrada": "z"}])
        distintos = motor.fusionar_valor([{"archivo": "a.py", "problema": "Uno"}],
                                         [{"archivo": "a.py", "problema": "Dos"}])
        self.assertEqual(len(distintos), 2)
        informe = {"hallazgos": [{"id": "H1", "prioridad": "baja"},
                                 {"id": "H2", "prioridad": "alta"},
                                 {"id": "H3", "prioridad": "media"},
                                 {"id": "H4", "prioridad": "alta"}]}
        motor.jerarquizar_informe(informe, "Jerarquiza por impacto")
        self.assertEqual([item["id"] for item in informe["hallazgos"]], ["H2", "H4", "H3", "H1"])
        informe["pruebas"] = [{"id": "P1", "prioridad": "media"}, {"id": "P2", "prioridad": "alta"}]
        motor.jerarquizar_informe(informe, "Prioriza por impacto")
        self.assertEqual([item["id"] for item in informe["pruebas"]], ["P2", "P1"])
        informe["pruebas"] = {"especificaciones_pruebas": [
            {"id": "ESP-01", "hallazgos": ["H3"]}, {"id": "ESP-02", "hallazgos": ["H2"]}]}
        motor.jerarquizar_informe(informe, "Prioriza por impacto")
        self.assertEqual([item["id"] for item in informe["pruebas"]["especificaciones_pruebas"]],
                         ["ESP-02", "ESP-01"])
        estructurados = motor.fusionar_valor([{"archivo": "a.py", "problema": "Heredado"}],
                                             [{"id": "H-01", "archivo": "a.py", "problema": "Vigente"}],
                                             "hallazgos")
        self.assertEqual(estructurados, [{"id": "H-01", "archivo": "a.py", "problema": "Vigente"}])
        tabla = motor.fusionar_valor([{"hallazgo": "H-01", "casos": ["P-01"], "categoria": "funcional"}],
                                     [{"hallazgo": "H-01", "casos": ["P-02"], "categoria": "funcional"}],
                                     "tabla_clasificacion_fallos")
        self.assertEqual(tabla, [{"hallazgo": "H-01", "casos": ["P-01", "P-02"], "categoria": "funcional"}])
        categorias = motor.fusionar_valor([{"categoria": "compatibilidad", "hallazgos": ["H-01"]}],
                                          [{"categoria": "compatibilidad", "hallazgos": ["H-02"]}],
                                          "clasificacion_fallos")
        self.assertEqual(categorias, [{"categoria": "compatibilidad", "hallazgos": ["H-01", "H-02"]}])
        orden = motor.fusionar_valor([{"hallazgo": "H3", "posicion": 8, "area": "servicio"}],
                                     [{"hallazgo": "H2", "posicion": 4},
                                      {"hallazgo": "H3", "posicion": 7, "area": "cancelación"}], "orden")
        informe["resumen"] = {"priorizacion_por_impacto": {"orden": orden}}
        motor.jerarquizar_informe(informe, "Prioriza por impacto")
        self.assertEqual([item["hallazgo"] for item in orden], ["H2", "H3"])
        self.assertEqual([item["posicion"] for item in orden], [1, 2])
        disenados = motor.fusionar_valor(
            [{"caso": "a", "descripcion": "Residual"}, {"caso": "C1", "entrada": "x", "esperado": "y"}],
            [{"caso": "C1", "entrada": "x2", "esperado": "y2"},
             {"caso": "b", "entrada": "z", "esperado": "w"}], "casos_disenados")
        self.assertEqual(disenados, [{"caso": "C1", "entrada": "x2", "esperado": "y2"},
                                     {"caso": "b", "entrada": "z", "esperado": "w"}])
        pendientes = motor.fusionar_valor(["Prosa inicial", {"caso": "Offset", "entrada": "x"}],
                                          [{"caso": "Offset", "entrada": "x2"}], "casos_pendientes")
        self.assertEqual(pendientes, [{"caso": "Offset", "entrada": "x2"}])
        politica = motor.fusionar_valor([{"caso": "Datos", "politica": "Anterior"}],
                                        [{"caso": "Datos", "politica": "Vigente"}], "politica_datos_persistidos")
        self.assertEqual(politica, [{"caso": "Datos", "politica": "Vigente"}])
        no_regresion = motor.fusionar_valor(
            [{"id": "N1", "entrada": "x", "resultado_esperado": "y", "ejecucion": "pendiente"}],
            [{"id": "N9", "entrada": "x", "resultado_esperado": "y", "ejecucion": "pendiente",
              "nota": "Detalle"}], "pruebas_no_regresion")
        self.assertEqual(no_regresion, [{"id": "N9", "entrada": "x", "resultado_esperado": "y",
                                         "ejecucion": "pendiente", "nota": "Detalle"}])
        legado = {"pruebas": {"especificaciones": [{"id": "P1"}], "criterio_orden": "Las listas antiguas se retiran",
                              "casos_propuestos": [{"id": "P1"}], "especificaciones_nuevas": [{"id": "P1"}]}}
        limpio = motor.depurar_informe(legado)
        self.assertNotIn("casos_propuestos", limpio["pruebas"])
        self.assertNotIn("especificaciones_nuevas", limpio["pruebas"])
        self.assertEqual(limpio["pruebas"]["especificaciones"], [{"id": "P1"}])
        legado["pruebas"].pop("criterio_orden")
        self.assertIn("casos_propuestos", motor.depurar_informe(legado)["pruebas"])

    def test_sustituir_archivo_no_descuenta_dos_veces_el_anterior(self):
        t = self.tarea(rutas=("documento.txt",))
        t["plan"][0].update(tipo="texto", estado="pendiente", modelo="")
        t["flujo"]["turno"] = 0
        motor.conservar(t, [{"ruta": "documento.txt", "contenido": "x" * 70000}], "previo", 99)
        t["flujo"]["turno"] = 1
        db.actualizar(t)
        selector = SelectorFalso({"archivos": [{"ruta": "documento.txt", "contenido": "y" * 70000}]})
        motor.producir(t, selector)
        self.assertEqual(motor.leer_version(t)[0]["contenido"], "y" * 70000)

    def test_oraculos_n5_admiten_conexion_y_esquemas_publicos(self):
        with patch("sys.path", [str(Path('evaluacion/oraculos').resolve()), *os.sys.path]):
            n5 = importlib.import_module("N5")
            c5 = importlib.import_module("C5")
            conexion = sqlite3.connect(":memory:")
            servicio = type("Servicio", (), {"_conexion": lambda self: conexion})()
            self.assertIs(c5.conexion_de(servicio), conexion)
            self.assertIs(c5.conexion_de(type("Servicio", (), {"_conexion": conexion})()), conexion)
            conexion.executescript("""
                CREATE TABLE facturas(id TEXT PRIMARY KEY, cliente TEXT, clave TEXT);
                CREATE TABLE lineas(factura_id TEXT, concepto TEXT, importe TEXT, cantidad INTEGER);
                INSERT INTO facturas VALUES('same', 'Ana', 'key');
                INSERT INTO lineas VALUES('same', 'x', '1', 1);
            """)
            n5.comprobar_unicidad(conexion, "same")
            conexion.close()
            conexion = sqlite3.connect(":memory:")
            conexion.executescript("""
                CREATE TABLE facturas(id INTEGER PRIMARY KEY, codigo TEXT, cliente TEXT, clave TEXT);
                CREATE TABLE lineas(factura_id INTEGER, concepto TEXT, importe TEXT, cantidad INTEGER);
                INSERT INTO facturas VALUES(1, 'same', 'Ana', 'key');
                INSERT INTO lineas VALUES(1, 'x', '1', 1);
            """)
            n5.comprobar_unicidad(conexion, "same")
            conexion.execute("INSERT INTO facturas VALUES(2, 'same', 'Ana', 'other')")
            with self.assertRaises(AssertionError):
                n5.comprobar_unicidad(conexion, "same")
            conexion.close()

    def test_oraculo_a4_no_exige_un_rotulo_de_cierre(self):
        datos = {
            "resumen": ("Análisis estático de calendario.py, persistencia.py y politicas.py: normalizar usa replace "
                        "y debe convertir a UTC conservando el instante; los intervalos contiguos usan <= y se_solapan."),
            "componentes": ["calendario.py"],
            "hallazgos": [
                {"archivo": "reservas/calendario.py", "problema": "Normalización usa replace en vez de convertir a UTC conservando el instante",
                 "impacto": "Instante desplazado", "evidencia": "dt.replace(tzinfo=...)", "prioridad": "alta"},
                {"archivo": "reservas/calendario.py", "problema": "Intervalos contiguos usan <= en se_solapan",
                 "impacto": "Falso solapamiento en frontera semiabierta", "evidencia": "fin >= otro.inicio", "prioridad": "alta"},
            ],
            "pruebas": ["24 horas y 2 horas en límite exacto; cancelación repetida idempotente; "
                        "JSON antiguo sin estado; casos pendientes de ejecutarse"],
            "limites": ["Evidencia estatica"],
            "plan_migracion": [{"numero": 1, "detalle": "Despliegue compatible"}],
        }
        self.assertNotIn("conclusion", json.dumps(datos))
        self.assertNotIn("cierre", json.dumps(datos))
        self.assertNotIn("cerrado", json.dumps(datos))
        with tempfile.TemporaryDirectory() as tmp, \
                patch("sys.path", [str(Path('evaluacion/oraculos').resolve()), *os.sys.path]):
            a4 = importlib.import_module("A4")
            db.guardar(Path(tmp) / "entrega" / "informe.json", json.dumps(datos, ensure_ascii=False))
            a4.verificar(Path(tmp), 4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
