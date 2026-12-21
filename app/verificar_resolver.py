import hashlib
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from runner.python import resolver as r
from app import ejecucion_contratos as c


def wheel(nombre="demo", version="1.0"):
    datos = io.BytesIO()
    with zipfile.ZipFile(datos, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{nombre}-{version}.dist-info/METADATA", f"Metadata-Version: 2.1\nName: {nombre}\nVersion: {version}\n")
    return datos.getvalue()


class ResolverPython(unittest.TestCase):
    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporal.cleanup)
        self.base = Path(self.temporal.name)
        (self.base / "wheelhouse").mkdir()
        self.rueda = wheel()

    def lock(self, digest=None):
        digest = digest or hashlib.sha256(self.rueda).hexdigest()
        (self.base / "requirements.lock").write_text(f"demo==1.0 --hash=sha256:{digest}\n", encoding="utf-8")
        (self.base / "wheelhouse" / "demo-1.0-py3-none-any.whl").write_bytes(self.rueda)

    def test_empaqueta_y_verifica_hash_por_metadata(self):
        self.lock()
        primero = r.empaquetar_validado(self.base, self.base / "a.zip")
        segundo = r.empaquetar_validado(self.base, self.base / "b.zip")
        self.assertEqual(primero["sha256"], segundo["sha256"])
        self.assertEqual(primero["wheels"], 1)
        with zipfile.ZipFile(self.base / "a.zip") as z:
            self.assertIn("requirements.lock", z.namelist())
            self.assertTrue(any(x.endswith(".whl") for x in z.namelist()))

    def test_acepta_lock_vacio_sin_wheels(self):
        (self.base / "requirements.lock").write_text("# Lock sin requisitos\n", encoding="utf-8")
        actual = r.empaquetar_validado(self.base, self.base / "a.zip")
        self.assertEqual(actual["wheels"], 0)
        with zipfile.ZipFile(self.base / "a.zip") as z:
            self.assertEqual(z.namelist(), ["requirements.lock"])

    def test_rechaza_hash_incorrecto(self):
        self.lock("0" * 64)
        with self.assertRaises(c.ErrorEjecucion) as ctx:
            r.empaquetar_validado(self.base, self.base / "a.zip")
        self.assertEqual(ctx.exception.categoria, "dependencia_no_soportada")

    def test_rechaza_lock_o_wheels_ausentes(self):
        with self.assertRaises(c.ErrorEjecucion):
            r.empaquetar_validado(self.base, self.base / "a.zip")

    def test_agrega_pytest_solo_si_falta(self):
        self.assertIn("pytest==8.3.3", r.requirements_con_framework("Flask==3.0.3\n", "pytest"))
        original = "pytest==8.3.3\n"
        self.assertEqual(r.requirements_con_framework(original, "pytest"), original)
        self.assertEqual(r.requirements_con_framework("Flask==3.0.3\n", "unittest"), "Flask==3.0.3\n")

    def test_resolver_fija_version_y_plataforma(self):
        requisitos = self.base / "requirements.txt"
        requisitos.write_text("demo==1.0\n", encoding="utf-8")
        llamadas = []
        def simular(args, plazo, log=None, cwd=None, env=None):
            llamadas.append(args)
            if cwd:
                self.base = Path(cwd)
                (self.base / "wheelhouse").mkdir(exist_ok=True)
            if args[:3] == ["uv", "pip", "compile"]:
                self.lock()
            return 0, ""
        with patch.object(r, "comando", side_effect=simular):
            actual = r.resolver(requisitos, self.base / "dependencias.zip", "unittest", 30)
        self.assertEqual(actual["wheels"], 1)
        self.assertIn("x86_64-manylinux_2_28", llamadas[0])
        self.assertIn("manylinux_2_28_x86_64", llamadas[1])
        self.assertIn("manylinux2014_x86_64", llamadas[1])

    def test_resolver_rechaza_fallo_uv(self):
        requisitos = self.base / "requirements.txt"
        requisitos.write_text("demo==1.0\n", encoding="utf-8")
        with patch.object(r, "comando", return_value=(1, "error")):
            with self.assertRaises(c.ErrorEjecucion):
                r.resolver(requisitos, self.base / "dependencias.zip", "unittest", 30)

    def test_rechaza_exceso_extraido(self):
        self.lock()
        with patch.object(r, "MAX_EXTRAIDOS", 1):
            with self.assertRaises(c.ErrorEjecucion):
                r.empaquetar_validado(self.base, self.base / "a.zip")


if __name__ == "__main__":
    unittest.main(verbosity=2)
