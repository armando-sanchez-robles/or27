"""Renderizado real de la conversación en Edge/Chrome sin inferencia."""
import hashlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen


def esperar(url, proceso):
    for _ in range(80):
        if proceso.poll() is not None:
            raise RuntimeError("El servidor temporal terminó antes de tiempo")
        try:
            with urlopen(url, timeout=2) as res:
                if res.status == 200:
                    return
        except OSError:
            time.sleep(.25)
    raise RuntimeError("El servidor temporal no respondió")


def sembrar(t, contenido):
    from . import estado as db
    turno = db.turno_actual(t)
    digest = hashlib.sha256(contenido.encode()).hexdigest()
    ruta = db.TASKS / t["id"] / "registros" / f"turno-{turno}" / "version-1" / str(turno) / "documento.txt"
    db.guardar(ruta, contenido)
    db.guardar(db.TASKS / t["id"] / "resultado" / "documento.txt", contenido)
    t["flujo"]["entregas"]["documento.txt"] = dict(modelo="local:semilla", evento=turno,
        sha256=digest, version=1, turno=turno)
    t["flujo"]["snapshot_actual"] = {"documento.txt": digest}
    t["flujo"]["dictamenes"] = [dict(veredicto="APROBADO", evidencia="Control web", cambios="",
                                    revisor="local:semilla", entregas=t["flujo"]["entregas"], turno=turno)]
    relativo = f"pruebas/artefactos/turno-{turno}-ronda-1-productor"
    contenido_log = "Servidor simulado en puerto 43127"
    ruta_log = db.TASKS / t["id"] / relativo / "servidor.log"
    db.guardar(ruta_log, contenido_log)
    t["flujo"]["pruebas"] = [dict(
        ok=True, salida="OK · 4 pruebas", error="", patron="test*.py",
        turno=turno, ronda=1, motor="Azure ACI simulado", categoria="exito", etapa="pruebas",
        arranque="correcto", puerto=43127, pruebas_descubiertas=4, pruebas_ejecutadas=4,
        origen="productor", directorio=relativo,
        evidencias=[{"ruta": "servidor.log", "bytes": len(contenido_log.encode()),
                     "sha256": hashlib.sha256(contenido_log.encode()).hexdigest()}])]
    plan = [dict(titulo="Documento", instruccion="Crear documento", tipo="texto", rutas=["documento.txt"],
                 estado="completado", modelo="local:semilla")]
    db.actualizar(t, status="completada", stage="Entrega aprobada", plan=plan,
                  review="# Veredicto: APROBADO\n\nControl web", veredicto="APROBADO", snapshot=True)
    return t


def main():
    with tempfile.TemporaryDirectory(prefix="or27-web-") as tmp:
        os.environ["OR27_WORKDIR"] = tmp
        os.environ["OR27_EMBEDDINGS"] = "0"
        from . import estado as db
        db.iniciar()
        tid = db.crear("Primera versión de la conversación", modo="texto")
        t = sembrar(db.obtener(tid), "Contenido uno")
        t = db.nuevo_turno(t, "Segunda versión dentro del mismo chat")
        sembrar(t, "Contenido dos")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            puerto = sock.getsockname()[1]
        servidor = subprocess.Popen([sys.executable, "-B", "-X", "utf8", "-m", "uvicorn", "app.server:app",
                                     "--host", "127.0.0.1", "--port", str(puerto)],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            base = f"http://127.0.0.1:{puerto}"
            esperar(base + "/api/capacidades", servidor)
            from playwright.sync_api import sync_playwright
            navegador = next((p for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                                          r"C:\Program Files\Google\Chrome\Application\chrome.exe") if Path(p).is_file()), None)
            if not navegador:
                raise RuntimeError("No hay navegador local para la comprobación")
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=navegador, headless=True)
                for ancho, alto, nombre in ((1280, 900, "interfaz-v4.png"), (390, 844, "interfaz-v4-movil.png")):
                    page = browser.new_page(viewport={"width": ancho, "height": alto})
                    errores = []
                    page.on("pageerror", lambda exc: errores.append(str(exc)))
                    page.goto(base + "/#tarea/" + tid)
                    page.wait_for_selector("#detail:not([hidden])")
                    page.wait_for_selector(".message:nth-child(2)")
                    for texto in ("Primera versión de la conversación", "Segunda versión dentro del mismo chat",
                                  "Continuar esta tarea", "Versiones por turno", "Pruebas del proyecto",
                                  "fase pruebas", "arranque correcto", "puerto 43127",
                                  "4 descubiertos", "4 ejecutados", "servidor.log"):
                        assert texto in page.locator("body").inner_text(), texto
                    page.locator("#chatMessage").fill("Una nueva prueba")
                    assert page.locator("#chatSend").is_enabled()
                    page.locator("#versionsCard").evaluate("el => el.open = true")
                    page.locator("#versions button").first.click()
                    page.wait_for_selector("#versionFiles .file")
                    metricas = page.evaluate("""() => ({
                        viewport: innerWidth,
                        documento: document.documentElement.scrollWidth,
                        cuerpo: document.body.scrollWidth,
                        fuera: Array.from(document.querySelectorAll('body *')).filter(e => {
                            const r=e.getBoundingClientRect(); return r.right > innerWidth + 1 && r.width && getComputedStyle(e).display !== 'none';
                        }).slice(0,12).map(e => [e.id || e.className || e.tagName, e.getBoundingClientRect().right])
                    })""")
                    if metricas["documento"] > ancho + 1:
                        raise AssertionError(f"Desbordamiento {ancho}: {metricas}")
                    assert not errores, errores
                    page.screenshot(path=str(Path(db.ROOT) / "datos" / nombre))
                    if ancho == 390:
                        page.goto(base + "/#nueva")
                        page.locator('input[name="modo"][value="texto"]').check()
                        proyecto = Path(tmp) / "proyecto"
                        proyecto.mkdir()
                        (proyecto / "a.py").write_text("X=1", encoding="utf-8")
                        (proyecto / "LEEME.md").write_text("Prueba", encoding="utf-8")
                        page.locator("#projectFiles").set_input_files(str(proyecto))
                        page.wait_for_function("document.querySelector('#projectName').textContent.includes('2 archivos')")
                    page.close()
                browser.close()
            print(json.dumps({"ok": True, "tarea": tid, "capturas": ["datos/interfaz-v4.png",
                              "datos/interfaz-v4-movil.png"]}, ensure_ascii=False))
        finally:
            servidor.terminate()
            try:
                servidor.wait(timeout=10)
            except subprocess.TimeoutExpired:
                servidor.kill()


if __name__ == "__main__":
    main()
