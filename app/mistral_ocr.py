"""Cascada documental de 3 escalones y cliente `Mistral OCR 4.1` (`mistral-ocr-latest`) — Capacidad 7.3.1.

Cascada `ADR-015` Regla 4 (de menor a mayor especialidad y costo):
1. Escalón 1 (`markitdown_local_0usd`): `.docx`, `.xlsx`, `.pptx`, `.csv`, `.md` y `.pdf` digitales con densidad >= 50 chars/pág.
2. Escalón 2 (`mistral_ocr_4_1`): `.pdf` escaneados (< 50 chars/pág), tablas multicelda complejas o fórmulas LaTeX,
   protegido por tope mensual duro de páginas (`mistral_ocr_tope_paginas_mes = 1000` en `inventario/precios_modelos.json`)
   y llave custodiada en Secret Manager (`or27-mistral-vibe-key`).
3. Escalón 3 (`anthropic_citations_forense`): auditorías legales/regulatorias que exigen citas verificables por carácter/página.
"""
import base64
import json
from pathlib import Path
import re
import threading
import time
import urllib.error
import urllib.request

from . import estado as db, finops, perfiles_mcp, secretos_gcp
from .almacen import es_postgres
from .seguridad_gcp import ErrorSeguridadGCP

SECRETO_MISTRAL_KEY = "or27-mistral-vibe-key"
ENDPOINT_MISTRAL_OCR = "https://api.mistral.ai/v1/ocr"
MODELO_MISTRAL_OCR = "mistral-ocr-latest"
_OCR_LOCK = threading.Lock()
_PAGINAS_MES_MEMORIA: dict[str, int] = {}
_OCR_REINICIO_TEST_TS: float = 0.0
_DB_PRODUCCION_DEFECTO = db.ROOT / "datos" / "orquestador.sqlite"


class ErrorMistralOCR(RuntimeError):
    """Error operativo sanitizado sin exponer llaves API."""


def clasificar_escalon_documento(
    ruta: str,
    *,
    texto_local_extraido: str = "",
    num_paginas: int = 1,
    contiene_tablas_complejas_o_latex: bool = False,
    exige_citas_forenses: bool = False,
) -> dict:
    """Decide determinísticamente qué escalón documental usar sin desperdiciar cuota OCR ni créditos API."""
    if exige_citas_forenses:
        return {
            "escalon": 3,
            "motor": "anthropic_citations_forense",
            "motivo": "La tarea exige dictamen forense con citas verificables por carácter/página.",
        }

    ext = Path(ruta or "").suffix.casefold()
    paginas = max(1, int(num_paginas or 1))
    densidad = len((texto_local_extraido or "").strip()) / paginas
    tiene_latex = contiene_tablas_complejas_o_latex or bool(re.search(r"\\(?:frac|sum|int|begin\{tabular\})", texto_local_extraido or ""))

    if ext == ".pdf" and (densidad < 50 or tiene_latex):
        return {
            "escalon": 2,
            "motor": "mistral_ocr_4_1",
            "motivo": f"PDF escaneado o con tablas complejas/LaTeX (densidad={densidad:.1f} chars/pág).",
        }

    return {
        "escalon": 1,
        "motor": "markitdown_local_0usd",
        "motivo": "Documento Office o PDF digital limpio convertible localmente a $0.00.",
    }


def _clave_mes_actual() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y-%m")


def _persistencia_ledger_activa(*, es_transporte_simulado: bool = False) -> bool:
    if es_postgres():
        return True
    if db.DB != _DB_PRODUCCION_DEFECTO:
        return True
    return not es_transporte_simulado


def paginas_ocr_consumidas_mes(clave_mes: str | None = None) -> int:
    mes = clave_mes or _clave_mes_actual()
    with _OCR_LOCK:
        mem = int(_PAGINAS_MES_MEMORIA.get(mes, 0))
        desde_test = _OCR_REINICIO_TEST_TS
    if mes == _clave_mes_actual() and (es_postgres() or db.DB.is_file()):
        tope_mes = int(finops.valor_catalogo("guardas_cuota", "mistral_ocr_tope_paginas_mes"))
        desde = max(finops.inicio_mes_utc_ts(), desde_test)
        uso = finops.consultar_uso_conector_sql(
            "mistral-ocr",
            tope_preventivo=tope_mes,
            metrica="imagenes",
            desde_ts=desde,
        )
        return max(mem, int(round(float(uso["usado"]))))
    return mem


def reiniciar_contador_paginas_ocr_test() -> None:
    global _OCR_REINICIO_TEST_TS
    with _OCR_LOCK:
        _PAGINAS_MES_MEMORIA.clear()
        _OCR_REINICIO_TEST_TS = time.time() + 0.000001


def procesar_pdf_mistral_ocr(
    pdf_bytes: bytes,
    *,
    nombre_archivo: str = "documento.pdf",
    paginas_estimadas: int = 1,
    task_id: str = "",
    gestor_secretos: secretos_gcp.GestorSecretosGCP | None = None,
    http_transport=None,
) -> dict:
    """Procesa un PDF escaneado/LaTeX con `Mistral OCR 4.1`, respetando el tope mensual duro de páginas y escudo `nonce`."""
    if not pdf_bytes or not bytes(pdf_bytes).startswith(b"%PDF"):
        raise ErrorMistralOCR("El contenido recibido no es un archivo PDF válido (%PDF).")

    cat = finops.cargar_catalogo_precios()
    guardas = cat["guardas_cuota"]
    tope_mes = int(guardas["mistral_ocr_tope_paginas_mes"])
    tarifa_1000 = float(guardas["mistral_ocr_por_1000_paginas_usd"])

    mes = _clave_mes_actual()
    pags_req = max(1, int(paginas_estimadas or 1))
    usar_sql_ocr = bool(task_id or _persistencia_ledger_activa(es_transporte_simulado=(http_transport is not None)))
    res_ocr_id = ""
    if usar_sql_ocr:
        desde_ocr = max(finops.inicio_mes_utc_ts(), _OCR_REINICIO_TEST_TS)
        res_ocr = finops.verificar_y_reservar_cuota_conector(
            "mistral-ocr",
            tope_preventivo=tope_mes,
            unidades=float(pags_req),
            metrica="imagenes",
            desde_ts=desde_ocr,
        )
        if not res_ocr["permitido"]:
            raise ErrorMistralOCR(
                f"Tope mensual preventivo de Mistral OCR 4.1 alcanzado ({int(res_ocr['usado'])}/{tope_mes} páginas en {mes})."
            )
        res_ocr_id = res_ocr["reserva_id"]
    usadas = paginas_ocr_consumidas_mes(mes)
    if (not usar_sql_ocr) and (usadas + pags_req > tope_mes):
        raise ErrorMistralOCR(
            f"Tope mensual preventivo de Mistral OCR 4.1 alcanzado ({usadas}/{tope_mes} páginas en {mes})."
        )

    try:
        payload = {
            "model": MODELO_MISTRAL_OCR,
            "document": {
                "type": "document_url",
                "document_url": "data:application/pdf;base64," + base64.b64encode(bytes(pdf_bytes)).decode("ascii"),
            },
            "include_image_base64": False,
        }

        if http_transport is not None:
            respuesta = http_transport(payload)
        else:
            g = gestor_secretos or secretos_gcp.GESTOR_SECRETOS
            try:
                api_key = g.obtener_texto(SECRETO_MISTRAL_KEY)
            except (secretos_gcp.ErrorSecretManagerGCP, ErrorSeguridadGCP) as exc:
                raise ErrorMistralOCR("Credencial or27-mistral-vibe-key no configurada en Secret Manager.") from exc
            req = urllib.request.Request(
                ENDPOINT_MISTRAL_OCR,
                data=json.dumps(payload).encode("utf-8"),
                method="POST",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=90) as resp:
                    respuesta = json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                if exc.code in (401, 403):
                    g.notificar_fallo_autenticacion(SECRETO_MISTRAL_KEY, exc.code)
                raise ErrorMistralOCR(f"Mistral OCR 4.1 devolvió HTTP {exc.code}.") from None
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                raise ErrorMistralOCR(f"Fallo de red invocando Mistral OCR 4.1 ({type(exc).__name__}).") from None

        paginas_resp = respuesta.get("pages") if isinstance(respuesta, dict) else []
        if not isinstance(paginas_resp, list):
            paginas_resp = []
        pags_reales = max(1, len(paginas_resp) or pags_req)
        with _OCR_LOCK:
            _PAGINAS_MES_MEMORIA[mes] = int(_PAGINAS_MES_MEMORIA.get(mes, 0)) + pags_reales

        md_unido = "\n\n".join(
            f"<!-- Página {int(p.get('index', idx)) + 1} -->\n{str(p.get('markdown') or '').strip()}"
            for idx, p in enumerate(paginas_resp)
            if isinstance(p, dict)
        ).strip()
        costo_ocr = round((pags_reales / 1000.0) * tarifa_1000, 6)
        if usar_sql_ocr:
            finops.registrar_uso_y_costo(
                task_id=task_id or "ocr-sistema",
                agent_role="ocr_especialista",
                proveedor_cli="mistral-ocr",
                modelo=MODELO_MISTRAL_OCR,
                familia="mistral",
                token_source="compute",
                imagenes_generadas=pags_reales,
                costo_reportado_proveedor_usd=costo_ocr,
                emitir_sse=bool(task_id),
            )
    finally:
        finops.liberar_reserva_cuota_conector(res_ocr_id)

    blindado = perfiles_mcp.blindar_respuesta_conector_externo(md_unido, conector=f"mistral_ocr:{nombre_archivo}")
    return {
        "modelo": MODELO_MISTRAL_OCR,
        "paginas_procesadas": pags_reales,
        "paginas_acumuladas_mes": paginas_ocr_consumidas_mes(mes),
        "tope_paginas_mes": tope_mes,
        "api_equivalente_usd": costo_ocr,
        "markdown": md_unido,
        "sobre_seguro": blindado["sobre_seguro"],
        "riesgo_inyeccion": blindado["riesgo_inyeccion"],
    }


def extraer_texto_local_documento(
    ruta: str,
    raw_bytes: bytes,
    *,
    max_chars: int = 24_000,
) -> tuple[str, int, bool]:
    """Extrae texto/tablas localmente a $0.00 (Escalón 1) desde PDF, XLSX, DOCX, PPTX, CSV/TXT y ZIP.

    Devuelve `(texto_extraido, num_paginas, contenedor_opaco_o_cifrado)` con semántica fail-closed ante cifrado/corrupción.
    """
    import io
    import zipfile

    ext = Path(ruta or "").suffix.casefold()
    datos = bytes(raw_bytes or b"")
    if not datos:
        return "", 1, False

    if ext in {".txt", ".md", ".csv", ".tsv", ".json", ".yaml", ".yml", ".xml", ".html", ".htm", ".py", ".js", ".ts", ".sql"}:
        try:
            txt = datos.decode("utf-8")
        except UnicodeDecodeError:
            txt = datos.decode("latin-1", errors="replace")
        return txt[:max_chars], 1, ("\x00" in txt[:4096])

    if ext == ".pdf":
        if not datos.startswith(b"%PDF"):
            return "", 1, True
        try:
            import pypdf

            reader = pypdf.PdfReader(io.BytesIO(datos))
            if reader.is_encrypted:
                return "", max(1, len(reader.pages) if not reader.is_encrypted else 1), True
            pags = max(1, len(reader.pages))
            trozos = []
            acum = 0
            for idx, page in enumerate(reader.pages[:40], 1):
                t_p = (page.extract_text() or "").strip()
                if t_p:
                    bloque = f"[Página {idx}]\n{t_p}"
                    trozos.append(bloque)
                    acum += len(bloque)
                    if acum >= max_chars:
                        break
            return "\n\n".join(trozos)[:max_chars], pags, False
        except Exception:
            try:
                import fitz

                doc = fitz.open(stream=datos, filetype="pdf")
                if doc.is_encrypted:
                    return "", 1, True
                pags = max(1, len(doc))
                trozos = [f"[Página {i + 1}]\n{doc[i].get_text('text').strip()}" for i in range(min(40, pags))]
                return "\n\n".join(trozos)[:max_chars], pags, False
            except Exception:
                return "", 1, True

    if ext == ".xlsx":
        try:
            import openpyxl

            wb = openpyxl.load_workbook(io.BytesIO(datos), read_only=True, data_only=True)
            partes = []
            acum = 0
            for ws in wb.worksheets[:12]:
                filas_txt = [f"[Hoja: {ws.title}]"]
                for fila in ws.iter_rows(max_row=200, max_col=30, values_only=True):
                    if any(celda is not None and str(celda).strip() != "" for celda in fila):
                        filas_txt.append("\t".join("" if c is None else str(c) for c in fila))
                bloque = "\n".join(filas_txt)
                partes.append(bloque)
                acum += len(bloque)
                if acum >= max_chars:
                    break
            wb.close()
            return "\n\n".join(partes)[:max_chars], max(1, len(partes)), False
        except Exception:
            return "", 1, True

    if ext == ".docx":
        try:
            import docx

            doc = docx.Document(io.BytesIO(datos))
            lineas = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
            for tabla in doc.tables[:15]:
                for row in tabla.rows[:100]:
                    celdas = [c.text.strip().replace("\n", " ") for c in row.cells]
                    if any(celdas):
                        lineas.append(" | ".join(celdas))
            return "\n".join(lineas)[:max_chars], 1, False
        except Exception:
            return "", 1, True

    if ext == ".pptx":
        try:
            import pptx

            prs = pptx.Presentation(io.BytesIO(datos))
            slides_txt = []
            for idx, slide in enumerate(prs.slides[:40], 1):
                items = [sh.text.strip() for sh in slide.shapes if getattr(sh, "has_text_frame", False) and sh.text.strip()]
                if items:
                    slides_txt.append(f"[Diapositiva {idx}]\n" + "\n".join(items))
            return "\n\n".join(slides_txt)[:max_chars], max(1, len(prs.slides)), False
        except Exception:
            return "", 1, True

    if ext == ".zip":
        try:
            with zipfile.ZipFile(io.BytesIO(datos)) as zf:
                partes_z = []
                acum = 0
                for info in zf.infolist()[:20]:
                    if info.is_dir():
                        continue
                    if info.flag_bits & 0x1:  # ZIP cifrado
                        return "", 1, True
                    if ".." in info.filename or info.file_size > 4 * 1024 * 1024:
                        continue
                    sub_raw = zf.read(info.filename)
                    sub_txt, _, sub_opaco = extraer_texto_local_documento(
                        info.filename,
                        sub_raw,
                        max_chars=max(1000, max_chars - acum),
                    )
                    if sub_opaco:
                        return "", 1, True
                    if sub_txt:
                        bloque_z = f"[ZIP/{info.filename}]\n{sub_txt}"
                        partes_z.append(bloque_z)
                        acum += len(bloque_z)
                        if acum >= max_chars:
                            break
                return "\n\n".join(partes_z)[:max_chars], 1, False
        except Exception:
            return "", 1, True

    # Otros formatos binarios (imágenes/audio/video/3D): intentar solo si son UTF-8 legible
    try:
        dec = datos.decode("utf-8")
        if "\x00" not in dec:
            return dec[:max_chars], 1, False
    except UnicodeDecodeError:
        pass
    return "", 1, False


def extraer_texto_documento_cascada(
    ruta: str,
    raw_bytes: bytes,
    *,
    task_id: str = "",
    permitir_ocr_remoto: bool = True,
    max_chars: int = 16_000,
) -> dict:
    """Ejecuta la cascada documental (Escalón 1 local -> Escalón 2 Mistral OCR 4.1) y envuelve con escudo `nonce`."""
    from . import seguridad_llm

    texto_local, num_paginas, opaco = extraer_texto_local_documento(ruta, raw_bytes, max_chars=max_chars)
    decision = clasificar_escalon_documento(ruta, texto_local_extraido=texto_local, num_paginas=num_paginas)
    motor_usado = decision["motor"]
    escalon_usado = int(decision["escalon"])
    texto_final = texto_local

    if escalon_usado == 2 and permitir_ocr_remoto and Path(ruta or "").suffix.casefold() == ".pdf":
        try:
            res_ocr = procesar_pdf_mistral_ocr(
                raw_bytes,
                nombre_archivo=Path(ruta).name,
                paginas_estimadas=num_paginas,
                task_id=task_id,
            )
            if res_ocr.get("markdown"):
                texto_final = str(res_ocr["markdown"])[:max_chars]
                motor_usado = MODELO_MISTRAL_OCR
        except ErrorMistralOCR:
            motor_usado = "markitdown_local_0usd"
            escalon_usado = 1

    if not texto_final.strip():
        return {
            "ruta": ruta,
            "escalon": escalon_usado,
            "motor": motor_usado,
            "opaco_o_cifrado": opaco,
            "texto_limpio": "",
            "texto_blindado": "",
        }

    # B6: Pasar siempre el resultado del OCR/extracción por redacción DLP L1 antes de inyectarlo en cualquier prompt o CLI
    red_l1 = seguridad_llm.redactar_pii_y_secretos_l1(texto_final, redactar_emails=True)
    esc_inj = seguridad_llm.escanear_inyeccion_indirecta(red_l1["texto"], origen=ruta)
    sobre, _ = seguridad_llm.envolver_datos_no_confiables(esc_inj["texto_neutralizado"], fuente=ruta)
    return {
        "ruta": ruta,
        "escalon": escalon_usado,
        "motor": motor_usado,
        "opaco_o_cifrado": opaco,
        "redacciones_dlp_l1": red_l1["total_redacciones"],
        "riesgo_inyeccion": esc_inj["riesgo"],
        "texto_limpio": esc_inj["texto_neutralizado"],
        "texto_blindado": sobre,
    }
