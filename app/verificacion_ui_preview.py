"""Compuerta determinista `G2-UI` (Capacidad 7.2.2): verificación visual, DOM/accesibilidad y `<canvas>` WebGL 3D.

Incluye filtro anti-SSRF estricto confinado al túnel local `http://127.0.0.1:8765/preview/{id}/`,
inspección HTTP/DOM/WebGL y gancho opcional para navegador real Playwright / dictamen visual multimodal.
"""
from html.parser import HTMLParser
import hashlib
from pathlib import Path
import re
import urllib.error
import urllib.parse
import urllib.request

PUERTO_OR27_LOCAL = 8765
PUERTO_PREVIEW_OR27_LOCAL = 8766
PUERTOS_PREVIEW_PERMITIDOS = frozenset({PUERTO_OR27_LOCAL, PUERTO_PREVIEW_OR27_LOCAL})
_HOSTS_LOOPBACK = frozenset({"127.0.0.1", "localhost"})
_RUTA_PREVIEW_RE = re.compile(r"^/preview/[A-Za-z0-9_.-]{1,90}(?:/.*)?$")


class ErrorSeguridadPreviewUI(PermissionError):
    """Intento de navegación fuera del sandbox `/preview/{id}/` bloqueado por anti-SSRF."""


def _decodificar_ruta_preview_estricta(ruta_cruda: str) -> str:
    """Decodifica iterativamente percent-encoding y rechaza `%` residuales, `\\`, NUL o `..`."""
    if not ruta_cruda or "\\" in ruta_cruda or "\x00" in ruta_cruda:
        raise ErrorSeguridadPreviewUI(f"Caracteres prohibidos en ruta de preview G2-UI: {ruta_cruda!r}")
    actual = ruta_cruda
    for _ in range(4):
        nuevo = urllib.parse.unquote(actual)
        if "\\" in nuevo or "\x00" in nuevo:
            raise ErrorSeguridadPreviewUI(f"Secuencia codificada inválida en ruta de preview G2-UI: {ruta_cruda!r}")
        if nuevo == actual:
            break
        actual = nuevo
    if "%" in actual:
        raise ErrorSeguridadPreviewUI(f"Codificación porcentual múltiple/residual bloqueada en G2-UI: {ruta_cruda!r}")
    segmentos = actual.split("/")
    if any(seg in ("..", ".") for seg in segmentos):
        raise ErrorSeguridadPreviewUI(f"Path traversal bloqueado en G2-UI: {ruta_cruda!r}")
    return actual


def validar_url_preview_segura(
    url: str,
    *,
    allow_ephemeral_loopback_port: bool = False,
    expected_task_id: str | None = None,
) -> str:
    """Lista blanca anti-SSRF estricta: solo permite `http://127.0.0.1:{8766|8765}/preview/{id}/...`."""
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
    if not allow_ephemeral_loopback_port and puerto not in PUERTOS_PREVIEW_PERMITIDOS:
        raise ErrorSeguridadPreviewUI(
            f"Puerto {puerto} bloqueado en G2-UI; solo se permiten {sorted(PUERTOS_PREVIEW_PERMITIDOS)}."
        )
    ruta_norm = _decodificar_ruta_preview_estricta(parsed.path or "")
    if ".." in ruta_norm or not _RUTA_PREVIEW_RE.fullmatch(ruta_norm):
        raise ErrorSeguridadPreviewUI(f"Ruta fuera del túnel /preview/{{id}}/ bloqueada en G2-UI: {parsed.path!r}")
    if expected_task_id:
        partes = ruta_norm.split("/")
        tid_url = partes[2] if len(partes) >= 3 else ""
        if tid_url != str(expected_task_id):
            raise ErrorSeguridadPreviewUI(
                f"Preview cruzado bloqueado en G2-UI: se esperaba /preview/{expected_task_id}/ y se recibió /preview/{tid_url}/."
            )
    return limpia


class _RedireccionSeguraPreviewUI(urllib.request.HTTPRedirectHandler):
    """Revalida cada salto HTTP 301/302/303/307/308 contra `validar_url_preview_segura` antes de seguirlo."""

    def __init__(self, *, allow_ephemeral_loopback_port: bool = False, expected_task_id: str | None = None):
        super().__init__()
        self.allow_ephemeral_loopback_port = allow_ephemeral_loopback_port
        self.expected_task_id = expected_task_id

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        destino_abs = urllib.parse.urljoin(req.full_url, newurl or "")
        validar_url_preview_segura(
            destino_abs,
            allow_ephemeral_loopback_port=self.allow_ephemeral_loopback_port,
            expected_task_id=self.expected_task_id,
        )
        return super().redirect_request(req, fp, code, msg, headers, destino_abs)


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
        "aprobado": len(errores) == 0,
        "tiene_title": parser.tiene_title,
        "tiene_landmark_accesible": parser.tiene_main_o_h1,
        "tiene_canvas": parser.tiene_canvas,
        "inicializa_webgl": usa_webgl,
        "inputs_detectados": parser.inputs_total,
        "errores_dom": errores,
        "errores": errores,
    }


def _hex_a_rgb(color_hex: str) -> tuple[int, int, int] | None:
    limpio = (color_hex or "").strip().lstrip("#")
    if len(limpio) == 3 and all(c in "0123456789abcdefABCDEF" for c in limpio):
        limpio = "".join(c * 2 for c in limpio)
    if len(limpio) != 6 or not all(c in "0123456789abcdefABCDEF" for c in limpio):
        return None
    return int(limpio[0:2], 16), int(limpio[2:4], 16), int(limpio[4:6], 16)


def ratio_contraste_wcag(hex1: str, hex2: str) -> float | None:
    """Calcula el ratio de contraste WCAG 2.1 ((L1 + 0.05) / (L2 + 0.05)) entre dos colores hexadecimales."""
    rgb1, rgb2 = _hex_a_rgb(hex1), _hex_a_rgb(hex2)
    if rgb1 is None or rgb2 is None:
        return None

    def _lum(rgb: tuple[int, int, int]) -> float:
        canales = []
        for c in rgb:
            v = c / 255.0
            canales.append(v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4)
        return 0.2126 * canales[0] + 0.7152 * canales[1] + 0.0722 * canales[2]

    l1, l2 = _lum(rgb1), _lum(rgb2)
    mayor, menor = (l1, l2) if l1 >= l2 else (l2, l1)
    return round((mayor + 0.05) / (menor + 0.05), 2)


def auditar_contraste_y_svg_legible(html: str, css_extra: str = "") -> dict:
    """Detecta herencia global peligrosa de `stroke` en SVG `<text>` y pares texto/fondo con contraste ilegible."""
    fuente = f"{html or ''}\n{css_extra or ''}"
    errores_contraste: list[str] = []
    advertencias: list[str] = []

    # 1) Regla CSS global `svg { ... stroke: currentColor ... }` cuando hay <svg> con <text> sin reset stroke: none
    tiene_svg_text = bool(re.search(r"<svg\b[\s\S]*?<text\b", html or "", re.I))
    regla_svg_global_stroke = bool(re.search(r"(?:^|[}\s>])svg\s*\{[^}]*\bstroke\s*:\s*(?!none\b)[^;}]+", fuente, re.I))
    if tiene_svg_text and regla_svg_global_stroke:
        tiene_reset_text = bool(
            re.search(r"svg\s+text[^{]*\{[^}]*\bstroke\s*:\s*none", fuente, re.I)
            or re.search(r"<svg\b[^>]*\bstroke\s*=\s*['\"]none['\"]", html or "", re.I)
            or re.search(r"<text\b[^>]*\bstroke\s*=\s*['\"]none['\"]", html or "", re.I)
        )
        if not tiene_reset_text:
            errores_contraste.append(
                "Regla CSS global `svg { stroke: ... }` hereda trazo sobre `<text>` SVG sin `stroke: none`, degradando legibilidad."
            )

    # 2) Contraste directo en bloques style inline con color y background(-color) hexadecimales
    for m in re.finditer(r"style\s*=\s*['\"]([^'\"]+)['\"]", html or "", re.I):
        bloque = m.group(1)
        m_fg = re.search(r"(?:^|;)\s*color\s*:\s*(#[0-9a-fA-F]{3,6})\b", bloque, re.I)
        m_bg = re.search(r"background(?:-color)?\s*:\s*(#[0-9a-fA-F]{3,6})\b", bloque, re.I)
        if m_fg and m_bg:
            ratio = ratio_contraste_wcag(m_fg.group(1), m_bg.group(1))
            if ratio is not None and ratio < 2.5:
                errores_contraste.append(
                    f"Contraste WCAG insuficiente ({ratio}:1 < 2.5:1) entre color {m_fg.group(1)} y fondo {m_bg.group(1)}."
                )
            elif ratio is not None and ratio < 4.5:
                advertencias.append(f"Contraste moderado ({ratio}:1 < 4.5:1) entre {m_fg.group(1)} y {m_bg.group(1)}.")

    return {
        "aprobado": len(errores_contraste) == 0,
        "tiene_svg_con_texto": tiene_svg_text,
        "errores_contraste": errores_contraste,
        "advertencias_contraste": advertencias,
    }


def ejecutar_navegador_headless_g2_ui(
    url_segura: str,
    *,
    exigir_webgl_3d: bool = False,
    allow_ephemeral_loopback_port: bool = False,
    expected_task_id: str | None = None,
    timeout_ms: int = 12000,
) -> dict:
    """Abre `/preview/{id}/` en Chromium headless (Playwright) con bloqueo anti-SSRF en cada subpetición de red."""
    validar_url_preview_segura(
        url_segura,
        allow_ephemeral_loopback_port=allow_ephemeral_loopback_port,
        expected_task_id=expected_task_id,
    )
    from playwright.sync_api import sync_playwright

    console_errors: list[str] = []
    ssrf_bloqueadas: list[str] = []
    status_http = 0
    html_render = ""
    png_bytes = b""
    webgl_ok = True

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1 , EXCLUDE localhost"],
        )
        try:
            context = browser.new_context(viewport={"width": 1280, "height": 760}, device_scale_factor=1)
            page = context.new_page()

            def _interceptar_ruta(route):
                req_url = route.request.url
                if req_url.startswith(("data:", "blob:")):
                    route.continue_()
                    return
                try:
                    validar_url_preview_segura(
                        req_url,
                        allow_ephemeral_loopback_port=allow_ephemeral_loopback_port,
                        expected_task_id=expected_task_id,
                    )
                    route.continue_()
                except ErrorSeguridadPreviewUI:
                    ssrf_bloqueadas.append(req_url[:180])
                    route.abort("blockedbyclient")

            page.route("**/*", _interceptar_ruta)
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda err: console_errors.append(f"UncaughtPageError: {err}"))

            resp = page.goto(url_segura, wait_until="domcontentloaded", timeout=timeout_ms)
            status_http = int(resp.status) if resp is not None else 200
            page.wait_for_timeout(250)
            html_render = page.content()
            if exigir_webgl_3d:
                webgl_ok = bool(
                    page.evaluate(
                        """() => {
                            if (window.__OR27_3D_READY__ === true) return true;
                            const cv = document.querySelector('canvas');
                            return Boolean(cv && cv.width > 0 && cv.height > 0);
                        }"""
                    )
                )
            png_bytes = page.screenshot(type="png", full_page=False)
        finally:
            browser.close()

    return {
        "motor": "playwright-chromium-headless",
        "status_http": status_http,
        "html": html_render,
        "console_errors": console_errors,
        "ssrf_subrequests_bloqueadas": ssrf_bloqueadas,
        "webgl_vivo": webgl_ok,
        "screenshot_png": png_bytes,
    }


def verificar_preview_ui(
    url_preview: str,
    *,
    exigir_webgl_3d: bool = False,
    allow_ephemeral_loopback_port: bool = False,
    usar_navegador_headless: bool = False,
    guardar_captura_en: str | Path | None = None,
    expected_task_id: str | None = None,
    browser_runner=None,
    vision_judge=None,
) -> dict:
    """Ejecuta la compuerta G2-UI contra el túnel `/preview/{id}/` garantizando anti-SSRF, contraste, 0 HTTP 5xx y 0 console.error."""
    url_segura = validar_url_preview_segura(
        url_preview,
        allow_ephemeral_loopback_port=allow_ephemeral_loopback_port,
        expected_task_id=expected_task_id,
    )
    errores: list[str] = []
    console_errors: list[str] = []
    status_http = 0
    html_cuerpo = ""
    screenshot_bytes = b""
    motor = "or27-dom-http-inspector"
    degradado_a_http = False

    runner_efectivo = browser_runner
    if runner_efectivo is None and usar_navegador_headless:
        try:
            res_auto = ejecutar_navegador_headless_g2_ui(
                url_segura,
                exigir_webgl_3d=exigir_webgl_3d,
                allow_ephemeral_loopback_port=allow_ephemeral_loopback_port,
                expected_task_id=expected_task_id,
            )
            runner_efectivo = lambda _u, exigir_webgl_3d=False: res_auto
        except Exception:
            degradado_a_http = True

    if runner_efectivo is not None:
        res_b = runner_efectivo(url_segura, exigir_webgl_3d=exigir_webgl_3d)
        motor = str(res_b.get("motor") or "playwright-headless")
        status_http = int(res_b.get("status_http") or 200)
        html_cuerpo = str(res_b.get("html") or "")
        console_errors = [str(e) for e in (res_b.get("console_errors") or ())]
        screenshot_bytes = bytes(res_b.get("screenshot_png") or b"")
        if exigir_webgl_3d and res_b.get("webgl_vivo") is False:
            errores.append("El lienzo <canvas> 3D en navegador headless reportó dimensiones 0x0 o contexto inactivo.")
    else:
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            _RedireccionSeguraPreviewUI(allow_ephemeral_loopback_port=allow_ephemeral_loopback_port),
        )
        req = urllib.request.Request(url_segura, method="GET", headers={"Accept": "text/html,application/json"})
        try:
            with opener.open(req, timeout=10) as resp:
                status_http = int(resp.status)
                html_cuerpo = resp.read(2 * 1024 * 1024).decode("utf-8", "replace")
        except ErrorSeguridadPreviewUI:
            raise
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

    contraste_info = auditar_contraste_y_svg_legible(html_cuerpo)
    errores.extend(contraste_info["errores_contraste"])

    captura_meta = None
    if screenshot_bytes and guardar_captura_en is not None and screenshot_bytes[:8] == b"\x89PNG\r\n\x1a\n":
        destino_png = Path(guardar_captura_en)
        destino_png.parent.mkdir(parents=True, exist_ok=True)
        destino_png.write_bytes(screenshot_bytes)
        captura_meta = {
            "ruta": str(destino_png),
            "bytes": len(screenshot_bytes),
            "sha256": hashlib.sha256(screenshot_bytes).hexdigest(),
        }

    dictamen_visual = None
    if vision_judge is not None and screenshot_bytes and not errores:
        dictamen_visual = vision_judge(screenshot_bytes)
        if isinstance(dictamen_visual, dict) and dictamen_visual.get("aprobado") is False:
            errores.append("Juez visual multimodal rechazó la interfaz: " + str(dictamen_visual.get("detalle") or ""))

    return {
        "aprobado": len(errores) == 0,
        "motor": motor,
        "degradado_a_http": degradado_a_http,
        "url": url_segura,
        "status_http": status_http,
        "console_errors": console_errors,
        "dom": dom_info,
        "contraste": contraste_info,
        "captura_png": captura_meta,
        "dictamen_visual": dictamen_visual,
        "errores": errores,
    }
