"""Suite #60 · I16-6.4: comportamiento del propio runner `app.ejecutar_pruebas`.

Cada prueba lanza suites falsas de verdad (procesos hijo) y comprueba el
veredicto del runner: una suite que falla con código 0, que ejecuta menos tests
de los declarados u omite más de los declarados debe salir en FALLO, y ninguna
variable con pinta de credencial del entorno de quien lanza la batería debe
llegar al proceso de la suite.

Ejecutar con: python -X utf8 -B -m app.verificar_iteracion_16_runner
"""
from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from . import ejecutar_pruebas as ep

_CABECERA = "import os, sys, unittest\n\n\nclass T(unittest.TestCase):\n"
_TRES_VERDES = "".join(f"    def test_{i}(self):\n        self.assertTrue(True)\n\n" for i in range(3))


def _diez_con_omitidos(omitidos: int) -> str:
    cuerpo = ""
    for i in range(10):
        if i < omitidos:
            cuerpo += "    @unittest.skip('omitida a propósito')\n"
        cuerpo += f"    def test_{i}(self):\n        self.assertTrue(True)\n\n"
    return _CABECERA + cuerpo + "\nif __name__ == '__main__':\n    unittest.main()\n"


SUITES_FALSAS = {
    "verde": _CABECERA + _TRES_VERDES + "\nif __name__ == '__main__':\n    unittest.main()\n",
    # unittest.main(exit=False): el proceso termina con código 0 aunque haya fallos.
    "falla_rc0": _CABECERA + _TRES_VERDES
    + "    def test_rota(self):\n        self.assertEqual(1, 2)\n\n\nif __name__ == '__main__':\n    unittest.main(exit=False)\n",
    "error_rc0": _CABECERA + _TRES_VERDES
    + "    def test_revienta(self):\n        raise RuntimeError('error de la prueba')\n\n\nif __name__ == '__main__':\n    unittest.main(exit=False)\n",
    # No usa unittest: solo imprime un resumen rojo y sale 0.
    "imprime_failed": "import sys\nsys.stderr.write('Ran 3 tests in 0.001s\\n\\nFAILED (failures=1)\\n')\n",
    "imprime_errors": "import sys\nsys.stderr.write('Ran 3 tests in 0.001s\\n\\nOK (errors=2)\\n')\n",
    # Suite sana cuya salida cita esas palabras fuera de la línea de resumen.
    "texto_inocente": _CABECERA + _TRES_VERDES
    + "    def test_cita(self):\n        print('el informe del caso decía: FAILED (failures=1), errors=0, failures=0')\n"
    + "        print('errors=3 es el campo de un registro, no un resumen')\n\n\nif __name__ == '__main__':\n    unittest.main()\n",
    "cero_tests": "import unittest\n\nif __name__ == '__main__':\n    unittest.main(exit=False)\n",
    "silenciosa": "pass\n",
    "un_omitido": _diez_con_omitidos(1),
    "casi_todo_omitido": _diez_con_omitidos(9),
    "todo_omitido": _diez_con_omitidos(10),
    # Vuelca los nombres y valores de su entorno en su carpeta temporal.
    "entorno": _CABECERA
    + "    def test_volcar(self):\n        import json\n"
    + "        with open(os.path.join(os.environ['TEMP'], 'entorno.json'), 'w', encoding='utf-8') as f:\n"
    + "            json.dump(dict(os.environ), f)\n\n\nif __name__ == '__main__':\n    unittest.main()\n",
}

# Nombres y valores inventados; ninguno es una credencial real.
VARIABLES_CON_PINTA_DE_CREDENCIAL = {
    "PROVEEDOR_INVENTADO_API_KEY": "valor-de-pega-uno",
    "OTRO_SERVICIO_TOKEN": "valor-de-pega-dos",
    "MI_SECRETO": "valor-de-pega-tres",
    "AWS_SECRET_ACCESS_KEY": "valor-de-pega-cuatro",
    "GOOGLE_APPLICATION_CREDENTIALS": "valor-de-pega-cinco.json",
    "OPENAI_API_KEY": "valor-de-pega-seis",
    "OR27_ADMIN_TOKEN": "valor-de-pega-siete",
    "OR27_AUDIT_HMAC_KEY": "valor-de-pega-ocho",
    "OR27_DB_DSN": "postgresql://usuario:valor-de-pega-nueve@127.0.0.1:5432/base",
    "HTTPS_PROXY": "http://usuario:valor-de-pega-diez@127.0.0.1:9",
    "VARIABLE_CUALQUIERA_SIN_DECLARAR": "valor-de-pega-once",
}


class RunnerConSuitesFalsas(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="or27_runner_falsas_")
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        paquete = self.base / "paquetes" / "fk"
        paquete.mkdir(parents=True)
        (paquete / "__init__.py").write_text("", encoding="utf-8")
        for nombre, fuente in SUITES_FALSAS.items():
            (paquete / f"{nombre}.py").write_text(fuente, encoding="utf-8")
        self.raiz_tmp = self.base / "corrida"
        self.raiz_tmp.mkdir()
        # PYTHONPATH es una de las variables que el runner deja pasar: así el hijo encuentra el paquete falso.
        self.enterContext(patch.dict(os.environ, {"PYTHONPATH": str(self.base / "paquetes")}))
        self._idx = 0

    def cmd(self, modulo: str) -> list[str]:
        return [sys.executable, "-X", "utf8", "-B", "-m", f"fk.{modulo}"]

    def correr(self, modulo: str, **kw) -> dict:
        self._idx += 1
        return ep._ejecutar_una_suite(self._idx, f"fk.{modulo}", self.cmd(modulo), self.raiz_tmp, 60, **kw)

    def assertVerde(self, r: dict) -> None:
        self.assertEqual(r["rc"], 0, r["err"][-800:] + r["out"][-400:])

    def assertFallo(self, r: dict, fragmento: str = "FAIL_CLOSED_RUNNER") -> None:
        self.assertNotEqual(r["rc"], 0, f"la suite debió salir en FALLO: {r['err'][-600:]}")
        self.assertIn(fragmento, r["err"])


class FalloConCodigoCero(RunnerConSuitesFalsas):
    def test_suite_sana_sale_verde(self) -> None:
        r = self.correr("verde")
        self.assertVerde(r)
        self.assertEqual((r["tests"], r["skipped"]), (3, 0))

    def test_unittest_main_exit_false_con_fallo_es_fallo(self) -> None:
        r = self.correr("falla_rc0")
        self.assertEqual(r["tests"], 4)
        self.assertFallo(r, "FAILED (failures=1)")

    def test_unittest_main_exit_false_con_error_es_fallo(self) -> None:
        self.assertFallo(self.correr("error_rc0"), "FAILED (errors=1)")

    def test_resumen_failed_impreso_con_salida_cero_es_fallo(self) -> None:
        self.assertFallo(self.correr("imprime_failed"), "FAILED (failures=1)")

    def test_contador_de_errores_mayor_que_cero_es_fallo(self) -> None:
        self.assertFallo(self.correr("imprime_errors"), "errors=2")

    def test_citar_failed_dentro_de_una_frase_no_es_fallo(self) -> None:
        r = self.correr("texto_inocente")
        self.assertVerde(r)
        self.assertEqual(r["tests"], 4)


class MinimoDeTests(RunnerConSuitesFalsas):
    def test_suite_con_cero_tests_es_fallo(self) -> None:
        r = self.correr("cero_tests")
        self.assertEqual(r["tests"], 0)
        self.assertFallo(r)

    def test_suite_que_no_reporta_nada_es_fallo(self) -> None:
        self.assertFallo(self.correr("silenciosa"))

    def test_minimo_declarado_por_suite(self) -> None:
        with patch.dict(ep.MINIMO_TESTS_POR_SUITE, {"fk.verde": 3}):
            self.assertVerde(self.correr("verde"))
        with patch.dict(ep.MINIMO_TESTS_POR_SUITE, {"fk.verde": 4}):
            self.assertFallo(self.correr("verde"), "mínimo declarado es 4")
        self.assertFallo(self.correr("verde", minimo_tests=10), "mínimo declarado es 10")

    def test_pisos_y_omisiones_declarados_son_de_suites_registradas(self) -> None:
        registradas = {n for n, _ in ep.SUITES_OFFLINE}
        self.assertEqual(set(ep.MINIMO_TESTS_POR_SUITE) - registradas, set())
        self.assertEqual(set(ep.OMISIONES_ESPERADAS) - registradas, set())
        self.assertTrue(all(isinstance(v, int) and v >= 1 for v in ep.MINIMO_TESTS_POR_SUITE.values()))
        self.assertTrue(all(isinstance(v, int) and v >= 1 for v in ep.OMISIONES_ESPERADAS.values()))
        self.assertIn("app.verificar_iteracion_16_runner", registradas)


class MaximoDeOmitidos(RunnerConSuitesFalsas):
    def test_un_omitido_sin_declarar_es_fallo(self) -> None:
        r = self.correr("un_omitido")
        self.assertEqual((r["tests"], r["skipped"]), (10, 1))
        self.assertFallo(r, "máximo declarado es 0")

    def test_omision_declarada_sale_verde(self) -> None:
        with patch.dict(ep.OMISIONES_ESPERADAS, {"fk.un_omitido": 1}):
            self.assertVerde(self.correr("un_omitido"))

    def test_nueve_de_diez_omitidos_es_fallo(self) -> None:
        r = self.correr("casi_todo_omitido")
        self.assertEqual((r["tests"], r["skipped"]), (10, 9))
        self.assertFallo(r)
        with patch.dict(ep.OMISIONES_ESPERADAS, {"fk.casi_todo_omitido": 1}):
            self.assertFallo(self.correr("casi_todo_omitido"), "máximo declarado es 1")

    def test_todo_omitido_es_fallo_aunque_se_declare(self) -> None:
        with patch.dict(ep.OMISIONES_ESPERADAS, {"fk.todo_omitido": 10}):
            self.assertFallo(self.correr("todo_omitido"), "100%")

    def test_perfil_de_integracion_conserva_sus_omisiones(self) -> None:
        # Las suites vivas se omiten a propósito cuando no hay credenciales: ese perfil no cambia.
        self.assertVerde(self.correr("casi_todo_omitido", perfil="integracion"))


class EntornoPorListaBlanca(RunnerConSuitesFalsas):
    def entorno_del_hijo(self) -> tuple[dict, Path]:
        r = self.correr("entorno")
        self.assertVerde(r)
        sub_tmp = self.raiz_tmp / f"s_{self._idx:03d}"
        return json.loads((sub_tmp / "entorno.json").read_text(encoding="utf-8")), sub_tmp

    def test_variables_con_pinta_de_credencial_no_llegan_al_hijo(self) -> None:
        with patch.dict(os.environ, VARIABLES_CON_PINTA_DE_CREDENCIAL):
            hijo, _ = self.entorno_del_hijo()
        nombres = {k.upper() for k in hijo}
        self.assertEqual(nombres & set(VARIABLES_CON_PINTA_DE_CREDENCIAL), set())
        volcado = json.dumps(hijo)
        self.assertNotIn("valor-de-pega", volcado)

    def test_el_hijo_recibe_lo_que_necesita_y_lo_que_fija_el_runner(self) -> None:
        with patch.dict(os.environ, {"OR27_AUDIT_KEY_MODE": "archivo", "OR27_DATA_DIR": "ruta-del-operador"}):
            hijo, sub_tmp = self.entorno_del_hijo()
        hijo = {k.upper(): v for k, v in hijo.items()}
        self.assertEqual(hijo["OR27_DATA_DIR"], str(sub_tmp / "datos"))
        self.assertEqual(hijo["OR27_CONFIG_OPERATIVA"], str(sub_tmp / "operacion.json"))
        self.assertEqual(hijo["OR27_DB_BACKEND"], "sqlite")
        self.assertEqual(hijo["OR27_DISABLE_PREVIEW_LISTENER"], "1")
        self.assertEqual(hijo["OR27_AUDIT_KEY_MODE"], "archivo")
        self.assertEqual((hijo["TEMP"], hijo["TMP"], hijo["TMPDIR"]), (str(sub_tmp),) * 3)
        self.assertEqual(hijo["PATH"], os.environ["PATH"])
        obligatorias = ("SYSTEMROOT", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "PATHEXT", "COMSPEC") if os.name == "nt" else ("HOME",)
        for nombre in obligatorias:
            if nombre in os.environ:
                self.assertEqual(hijo.get(nombre), os.environ[nombre], nombre)

    def test_entorno_tipico_de_linux_y_de_windows(self) -> None:
        sub = self.base / "sub"
        linux = {
            "HOME": "/home/runner", "PATH": "/usr/bin", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8",
            "LD_LIBRARY_PATH": "/opt/hostedtoolcache/Python/3.13/x64/lib", "pythonLocation": "/opt/hostedtoolcache/Python/3.13/x64",
            "OR27_AUDIT_KEY_MODE": "archivo", "CI": "true",
            "GH_TOKEN": "valor-de-pega", "ACTIONS_RUNTIME_TOKEN": "valor-de-pega", "OR27_DB_DSN": "valor-de-pega",
            "OR27_REQUIRE_AUTH": "1", "OR27_SQLITE_GCS_SYNC": "1",
        }
        env = ep._higienizar_entorno_offline(linux, sub, "cache.json")
        for nombre in ("HOME", "PATH", "LANG", "LC_ALL", "LD_LIBRARY_PATH", "pythonLocation", "OR27_AUDIT_KEY_MODE", "CI"):
            self.assertEqual(env.get(nombre), linux[nombre], nombre)
        for nombre in ("GH_TOKEN", "ACTIONS_RUNTIME_TOKEN", "OR27_DB_DSN", "OR27_REQUIRE_AUTH", "OR27_SQLITE_GCS_SYNC"):
            self.assertNotIn(nombre, env)
        self.assertEqual(env["OR27_CLI_PROBE_CACHE"], "cache.json")
        windows = {
            "SystemRoot": r"C:\Windows", "Path": r"C:\Windows\System32", "PATHEXT": ".COM;.EXE", "ComSpec": r"C:\Windows\System32\cmd.exe",
            "USERPROFILE": r"C:\Users\ci", "LOCALAPPDATA": r"C:\Users\ci\AppData\Local", "APPDATA": r"C:\Users\ci\AppData\Roaming",
            "ProgramFiles(x86)": r"C:\Program Files (x86)", "TEMP": r"C:\t", "AZURE_CLIENT_SECRET": "valor-de-pega",
        }
        env_w = ep._higienizar_entorno_offline(windows, sub)
        self.assertEqual(
            {k for k in windows if k in env_w},
            set(windows) - {"AZURE_CLIENT_SECRET"},
        )
        self.assertEqual(env_w["TEMP"], str(sub))


class VeredictoGlobal(RunnerConSuitesFalsas):
    def main_con(self, *modulos: str, workers: int = 1) -> tuple[int, str]:
        suites = tuple((f"fk.{m}", self.cmd(m)) for m in modulos)
        salida = io.StringIO()
        with patch.object(ep, "SUITES_OFFLINE", suites), contextlib.redirect_stdout(salida):
            rc = ep.main(["--workers", str(workers), "--filtro", "fk."])
        return rc, salida.getvalue()

    def test_bateria_sana_devuelve_cero(self) -> None:
        rc, texto = self.main_con("verde", "texto_inocente")
        self.assertEqual(rc, 0, texto)
        self.assertIn("2/2 suites en verde", texto)

    def test_una_suite_roja_con_codigo_cero_tumba_la_bateria(self) -> None:
        for workers in (1, 2):
            rc, texto = self.main_con("verde", "falla_rc0", workers=workers)
            self.assertEqual(rc, 1, texto)
            self.assertIn("1/2 suites en verde", texto)
            self.assertIn("FALLO: fk.falla_rc0", texto)

    def test_omitidos_de_mas_tumban_la_bateria(self) -> None:
        rc, texto = self.main_con("verde", "casi_todo_omitido")
        self.assertEqual(rc, 1, texto)
        self.assertIn("FALLO: fk.casi_todo_omitido", texto)


if __name__ == "__main__":
    unittest.main(verbosity=2)
