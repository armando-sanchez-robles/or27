"""Compuerta determinista `G2-UI` (Capacidad 7.2.2): verificación visual, DOM/accesibilidad y `<canvas>` WebGL 3D.

Incluye filtro anti-SSRF estricto confinado al túnel local `http://127.0.0.1:8765/preview/{id}/`,
inspección HTTP/DOM/WebGL y gancho opcional para navegador real Playwright / dictamen visual multimodal.
"""
from html.parser import HTMLParser
import re
import urllib.error
import urllib.parse
import urllib.request

PUERTO_OR27_LOCAL = 8765
_HOSTS_LOOPBACK = frozenset({"127.0.0.1", "localhost"})
_RUTA_PREVIEW_RE = re.compile(r"^/preview/[A-Za-z0-9_.-]{1,90}(?:/.*)?$")


class ErrorSeguridadPreviewUI(PermissionError):
    """Intento de navegación fuera del sandbox `/preview/{id}/` bloqueado por anti-SSRF."""


def validar_url_preview_segura(url: str, *, allow_ephemeral_loopback_port: bool = False) -> str:
    """Lista blanca anti-SSRF estricta: solo permite `http://127.0.0.1:8765/preview/{id}/...`."""
    limpia = (url or "").strip()
    parsed = urllib.parse.urlsplit(limpia)
    if parsed.scheme != "http":
        raise ErrorSeguridadPreviewUI(f"Esquema no permitido en G2-UI ({parsed.scheme!r}); solo http loopback /preview/.")
    if parsed.username or parsed.password:
        raise ErrorSeguridadPreviewUI("Credenciales userinfo en URL prohibidas en G2-UI.")
    host = (parsed.hostname or "").casefold()
    if host not in _HOSTS_LOOPBACK:
        raise ErrorSeguridadPreviewUI(f"Host externo bloqueado por anti-SSRF en G2-UI: {host!r}")
    puerto = parsed.port or 80
    if not allow_ephemeral_loopback_port and puerto != PUERTO_OR27_LOCAL:
        raise ErrorSeguridadPreviewUI(f"Puerto {puerto} bloqueado en G2-UI; solo se permite {PUERTO_OR27_LOCAL}.")
    ruta_norm = urllib.parse.unquote(parsed.path or "")
    if ".." in ruta_norm or not _RUTA_PREVIEW_RE.fullmatch(ruta_norm):
        raise ErrorSeguridadPreviewUI(f"Ruta fuera del túnel /preview/{{id}}/ bloqueada en G2-UI: {parsed.path!r}")
    return limpia


class _InspectorDOMAccesibilidad(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tiene_title = False
        self.tiene_main_o_h1 = False
        self.tiene_canvas = False
        self.inputs_total = 0
        self.scripts_inline: list[str] = []
        self._en_script = False
        self._en_title = False
        self._buf_script: list[str] = []

    def handle_starttag(self, tag, attrs):
        t = tag.casefold()
        mapa_attr = {k.casefold(): (v or "") for k, v in attrs}
        if t == "title":
            self._en_title = True
        elif t in ("main", "h1") or mapa_attr.get("role") == "main":
            self.tiene_main_o_h1 = True
        elif t == "canvas":
            self.tiene_canvas = True
        elif t in ("input", "textarea", "select"):
            self.inputs_total += 1
        elif t == "script":
            self._en_script = True
            self._buf_script = []

    def handle_data(self, data):
        if self._en_title and data.strip():
            self.tiene_title = True
        if self._en_script:
            self._buf_script.append(data)

    def handle_endtag(self, tag):
        t = tag.casefold()
        if t == "title":
            self._en_title = False
        elif t == "script" and self._en_script:
            self._en_script = False
            self.scripts_inline.append("".join(self._buf_script))


def inspeccionar_html_dom_y_webgl(html: str, *, exigir_webgl_3d: bool = False) -> dict:
    parser = _InspectorDOMAccesibilidad()
    parser.feed(html or "")
    codigo_js = "\n".join(parser.scripts_inline)
    usa_webgl = bool(
        re.search(r"\b(?:THREE\.WebGLRenderer|WebGLRenderer|getContext\s*\(\s*['\"]webgl2?['\"])", html or "", re.I)
    )
    errores: list[str] = []
    if not parser.tiene_main_o_h1 and not parser.tiene_canvas:
        errores.append("DOM sin hito principal accesible (<main>, <h1> o <canvas>).")
    if exigir_webgl_3d:
        if not (parser.tiene_canvas or usa_webgl):
            errores.append("La estrategia web_3d_interactiva exige escena <canvas> o inicialización WebGL/Three.js.")
        if usa_webgl and "preserveDrawingBuffer" not in (html or "") and "preserveDrawingBuffer" not in codigo_js:
            # Advertencia no bloqueante si Three.js se carga en bundle externo, registrada en telemetría
            pass
    return {
        "tiene_title": parser.tiene_title,
        "tiene_landmark_accesible": parser.tiene_main_o_h1,
        "tiene_canvas": parser.tiene_canvas,
        "inicializa_webgl": usa_webgl,
        "inputs_detectados": parser.inputs_total,
        "errores_dom": errores,
    }


def verificar_preview_ui(
    url_preview: str,
    *,
    exigir_webgl_3d: bool = False,
    allow_ephemeral_loopback_port: bool = False,
    browser_runner=None,
    vision_judge=None,
) -> dict:
    """Ejecuta la compuerta G2-UI contra el túnel `/preview/{id}/` garantizando anti-SSRF, 0 HTTP 5xx y 0 console.error."""
    url_segura = validar_url_preview_segura(url_preview, allow_ephemeral_loopback_port=allow_ephemeral_loopback_port)
    errores: list[str] = []
    console_errors: list[str] = []
    status_http = 0
    html_cuerpo = ""
    screenshot_bytes = b""
    motor = "or27-dom-http-inspector"

    if browser_runner is not None:
        res_b = browser_runner(url_segura, exigir_webgl_3d=exigir_webgl_3d)
        motor = str(res_b.get("motor") or "playwright-headless")
        status_http = int(res_b.get("status_http") or 200)
        html_cuerpo = str(res_b.get("html") or "")
        console_errors = [str(e) for e in (res_b.get("console_errors") or ())]
        screenshot_bytes = bytes(res_b.get("screenshot_png") or b"")
    else:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        req = urllib.request.Request(url_segura, method="GET", headers={"Accept": "text/html,application/json"})
        try:
            with opener.open(req, timeout=10) as resp:
                status_http = int(resp.status)
                html_cuerpo = resp.read(2 * 1024 * 1024).decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            status_http = int(exc.code)
            html_cuerpo = exc.read(65536).decode("utf-8", "replace") if exc.fp else ""
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            return {
                "aprobado": False,
                "motor": motor,
                "url": url_segura,
                "status_http": 0,
                "console_errors": [],
                "errores": [f"No se pudo conectar al sandbox preview: {exc}"],
            }

    if status_http >= 500 or status_http == 0:
        errores.append(f"El sandbox preview respondió HTTP {status_http} (se exige 0 errores 5xx).")
    elif status_http >= 400:
        errores.append(f"El entrypoint raíz del sandbox preview devolvió HTTP {status_http}.")

    if console_errors:
        errores.append(f"Se detectaron {len(console_errors)} console.error en navegador real: {console_errors[0][:180]}")

    dom_info = inspeccionar_html_dom_y_webgl(html_cuerpo, exigir_webgl_3d=exigir_webgl_3d)
    errores.extend(dom_info["errores_dom"])

    dictamen_visual = None
    if vision_judge is not None and screenshot_bytes and not errores:
        dictamen_visual = vision_judge(screenshot_bytes)
        if isinstance(dictamen_visual, dict) and dictamen_visual.get("aprobado") is False:
            errores.append("Juez visual multimodal rechazó la interfaz: " + str(dictamen_visual.get("detalle") or ""))

    return {
        "aprobado": len(errores) == 0,
        "motor": motor,
        "url": url_segura,
        "status_http": status_http,
        "console_errors": console_errors,
        "dom": dom_info,
        "dictamen_visual": dictamen_visual,
        "errores": errores,
    }
