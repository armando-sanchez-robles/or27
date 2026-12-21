import hashlib
import importlib.util
import sys
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path


class ResultadoJUnit(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.casos = []
        self.inicios = {}

    def startTest(self, test):
        self.inicios[id(test)] = time.monotonic()
        super().startTest(test)

    def registrar(self, test, estado, detalle=""):
        ident = test.id() if hasattr(test, "id") else str(test)
        preparacion = ("setUpClass", "tearDownClass", "setUpModule", "tearDownModule")
        if ident.startswith(preparacion):
            clase, nombre = "OR27.preparacion", ident
        else:
            clase, separador, nombre = ident.rpartition(".")
            if not separador:
                clase, nombre = "OR27.descubrimiento", ident
        duracion = max(0.0, time.monotonic() - self.inicios.get(id(test), time.monotonic()))
        self.casos.append({"clase": clase, "nombre": nombre, "estado": estado,
                           "detalle": detalle, "duracion": duracion})

    def addSuccess(self, test):
        super().addSuccess(test)
        self.registrar(test, "success")

    def addError(self, test, err):
        super().addError(test, err)
        self.registrar(test, "error", self._exc_info_to_string(err, test))

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.registrar(test, "failure", self._exc_info_to_string(err, test))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.registrar(test, "skipped", reason)

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self.registrar(test, "skipped", self._exc_info_to_string(err, test))

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self.registrar(test, "failure", "Éxito inesperado")

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            estado = "failure" if issubclass(err[0], unittest.TestCase.failureException) else "error"
            self.registrar(subtest, estado, self._exc_info_to_string(err, subtest))


def escribir_junit(destino, resultado, descubiertas, duracion):
    conteos = {estado: sum(caso["estado"] == estado for caso in resultado.casos)
               for estado in ("failure", "error", "skipped")}
    raiz = ET.Element("testsuite", {
        "name": "unittest",
        "tests": str(len(resultado.casos)),
        "discovered": str(descubiertas),
        "executed": str(resultado.testsRun),
        "failures": str(conteos["failure"]),
        "errors": str(conteos["error"]),
        "skipped": str(conteos["skipped"]),
        "time": f"{duracion:.3f}",
    })
    for item in resultado.casos:
        caso = ET.SubElement(raiz, "testcase", {
            "classname": item["clase"], "name": item["nombre"],
            "time": f"{item['duracion']:.3f}",
        })
        if item["estado"] != "success":
            etiqueta = {"failure": "failure", "error": "error", "skipped": "skipped"}[item["estado"]]
            detalle = item["detalle"] or etiqueta
            ET.SubElement(caso, etiqueta, {"message": detalle.strip().splitlines()[-1]}).text = detalle
    ET.ElementTree(raiz).write(Path(destino), encoding="utf-8", xml_declaration=True)


def descubrir(cargador, inicio, patron):
    base = Path(inicio)
    suite = cargador.discover(inicio, pattern=patron, top_level_dir=inicio)
    for ruta in sorted(base.rglob(patron)):
        if ruta.parent == base or (ruta.parent / "__init__.py").exists():
            continue
        relativo = ruta.relative_to(base).as_posix()
        nombre = "_or27_" + hashlib.sha256(relativo.encode("utf-8")).hexdigest()[:20]
        try:
            especificacion = importlib.util.spec_from_file_location(nombre, ruta)
            modulo = importlib.util.module_from_spec(especificacion)
            sys.modules[nombre] = modulo
            especificacion.loader.exec_module(modulo)
        except Exception as exc:
            suite.addTest(cargador._make_failed_import_test(nombre, exc))
        else:
            suite.addTest(cargador.loadTestsFromModule(modulo))
    return suite


def main():
    if len(sys.argv) != 4:
        raise SystemExit("Uso: unittest_runner.py <directorio> <patron> <junit.xml>")
    inicio, patron, destino = sys.argv[1:]
    cargador = unittest.TestLoader()
    suite = descubrir(cargador, inicio, patron)
    descubiertas = suite.countTestCases()
    antes = time.monotonic()
    resultado = unittest.TextTestRunner(verbosity=2, resultclass=ResultadoJUnit).run(suite)
    escribir_junit(destino, resultado, descubiertas, time.monotonic() - antes)
    return 0 if resultado.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
