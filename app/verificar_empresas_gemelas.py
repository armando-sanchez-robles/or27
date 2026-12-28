"""Suite #43 · Verificación integral de Gemelos Organizacionales y Estudios Digitales Vivos (`#empresas` · `ADR-034`).

Valida de extremo a extremo:
1. Sembrado de las 2 Empresas Gemelas insignia (`agencia-radar-maquetas-saas` y `estudio-imagineering-hub`),
   estantería científica preindexada, Playbooks `<= 4 KiB` y regla Anti-MAST de familias heterogéneas.
2. Cosecha legal Open-Access (`arXiv` XML, `OpenAlex` inverted-index JSON y `Open Library` JSON) con bloqueo anti-SSRF
   y protección PII `G0`.
3. Bóveda de libros propios del usuario (`.md`, `.epub`, `.docx`) con defensa anti-Zip-Slip y consulta RAG L3
   (`BM25` local + reordenamiento opcional `Cohere Rerank 5.0 Pro` + sobre `<datos_no_confiables_or27>`).
4. Ejecución completa de la **Empresa #2 (Agencia Radar de Tendencias SaaS & Fábrica Masiva de Maquetas)**:
   evolución OpenUSD `v0.1 -> v1.0`, 3 maquetas interactivas HTML, `server.py` `/healthz` y `portafolio_viabilidad.xlsx`
   auditado por `G2` con `0` errores de fórmula.
5. Gobernanza **«Silla del CEO» (`modo_ceo=True`, HITL)** en pausa `esperando_aprobacion`, aprobación con directriz
   ejecutiva hacia producción paralela y rechazo seguro hacia `bloqueada`.
6. **Sinergia en 1 clic (`POST /api/empresas/corridas/{id}/promover-hub`)**: toma la maqueta ganadora de la Empresa #2
   y la evoluciona al límite en la **Empresa #1 (Estudio Imagineering & Hub Complejo)** en escala `corporativo`
   (8 departamentos), verificando `colorscript_emocional.svg` XML-válido, `storyboard_2k.json`, `hoja_ruta_evolucion.xlsx`
   y experiencia interactiva `<canvas>` + WebAudio.
7. Clonador Etnográfico de nuevas Empresas/Equipos (`POST /api/empresas`) con heterogeneidad Anti-MAST automática y
   rechazo `403` ante PII.
8. Integración Frontend `#empresas`, `/static/empresas_ui.js`, paridad estricta de IDs DOM y cero secretos en código.
"""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile

from fastapi.testclient import TestClient


ARXIV_MOCK_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/2503.12345v1</id>
    <published>2025-03-18T00:00:00Z</published>
    <title>Multi-Agent Organizational Design and Heterogeneous Review Gates</title>
    <summary>Empirical study showing heterogeneous model families reduce sycophancy and correlated blind spots in software and creative studios by 41 percent.</summary>
    <author><name>Elena Vance</name></author>
    <author><name>Marcus Chen</name></author>
  </entry>
</feed>
"""

OPENALEX_MOCK_JSON = json.dumps(
    {
        "results": [
            {
                "id": "https://openalex.org/W99887766",
                "doi": "https://doi.org/10.1145/3654321",
                "display_name": "Parallel Prototyping in High-Velocity Software Discovery",
                "publication_year": 2024,
                "type": "article",
                "authorships": [{"author": {"display_name": "Steven Dow"}}],
                "abstract_inverted_index": {
                    "Parallel": [0],
                    "prototyping": [1],
                    "improves": [2],
                    "product": [3],
                    "viability": [4],
                    "and": [5],
                    "reduces": [6],
                    "design": [7],
                    "fixation": [8],
                    "dramatically.": [9],
                },
            }
        ]
    }
).encode("utf-8")

OPENLIBRARY_MOCK_JSON = json.dumps(
    {
        "docs": [
            {
                "key": "/works/OL12345W",
                "title": "The Imagineering Pyramid of Interactive Worlds",
                "author_name": ["Marty Sklar"],
                "first_publish_year": 2015,
                "isbn": ["9781423107668"],
                "subject": ["Theme design", "Interactive narrative", "Colorscript", "Spatial storytelling"],
                "first_sentence": ["Every memorable digital attraction begins with an emotional thesis and clear visual contrast."],
            }
        ]
    }
).encode("utf-8")


def _http_get_academico_falso(url: str) -> bytes:
    if "export.arxiv.org" in url:
        return ARXIV_MOCK_XML
    if "api.openalex.org" in url:
        return OPENALEX_MOCK_JSON
    if "openlibrary.org" in url:
        return OPENLIBRARY_MOCK_JSON
    raise AssertionError(f"URL inesperada en mock académico: {url}")


class VerificarEmpresasGemelasOR27(unittest.TestCase):
    def setUp(self):
        from app import (
            cola,
            empresas_academia,
            empresas_gemelas,
            estado as db,
            eventos,
            finops,
            gobierno_claves,
            memoria,
        )

        base = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="or27-emp-test-")))
        self.base = base
        self.enterContext(patch.object(db, "DB", base / "empresas_test.sqlite"))
        self.enterContext(patch.object(db, "TASKS", base / "tareas"))
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "OR27_WORKDIR": str(base),
                    "OR27_DB_BACKEND": "sqlite",
                    "OR27_EMBEDDINGS": "0",
                    "OR27_EMPRESAS_MODO_OFFLINE": "1",
                },
                clear=False,
            )
        )

        empresas_academia._TABLAS_ACADEMIA_LISTAS.clear()
        empresas_gemelas._TABLAS_EMPRESAS_LISTAS.clear()
        empresas_gemelas._SEMILLAS_CARGADAS.clear()

        db.iniciar()
        memoria.iniciar()
        cola.asegurar_tabla_sqlite()
        eventos.asegurar_tabla_sqlite()
        finops.asegurar_tabla_finops()
        gobierno_claves.asegurar_tablas_gobierno()
        empresas_gemelas.asegurar_tablas_empresas()

    def tearDown(self):
        from app import empresas_academia, empresas_gemelas

        empresas_academia._TABLAS_ACADEMIA_LISTAS.clear()
        empresas_gemelas._TABLAS_EMPRESAS_LISTAS.clear()
        empresas_gemelas._SEMILLAS_CARGADAS.clear()

    def test_01_semillas_insignia_estanteria_playbooks_y_regla_antimast(self):
        from app import empresas_academia, empresas_gemelas

        catalogo = empresas_gemelas.listar_empresas_gemelas()
        ids = {e["id"] for e in catalogo}
        self.assertIn("agencia-radar-maquetas-saas", ids)
        self.assertIn("estudio-imagineering-hub", ids)

        for emp in catalogo:
            self.assertTrue(emp["validacion_antimast"]["valido"], emp["validacion_antimast"])
            self.assertGreaterEqual(len(emp["departamentos"]), 8)
            self.assertGreaterEqual(emp["total_obras_biblioteca"], 3)
            for dep in emp["departamentos"]:
                pb_bytes = len(json.dumps(dep["playbook"], ensure_ascii=False).encode("utf-8"))
                self.assertLessEqual(pb_bytes, empresas_academia.MAX_BYTES_PLAYBOOK_ROL)

        # Verificar que Anti-MAST rechaza cuando una mesa crítica comparte familia con su productor inmediato
        deptos_invalidos = [
            {"id": "prod", "nombre": "Productor", "familia_ia": "claude", "es_critico": False, "recibe_de": []},
            {"id": "crit", "nombre": "Crítico Complaciente", "familia_ia": "claude", "es_critico": True, "recibe_de": ["prod"]},
        ]
        ver = empresas_gemelas.verificar_heterogeneidad_antimast(deptos_invalidos)
        self.assertFalse(ver["valido"])
        self.assertGreaterEqual(len(ver["violaciones"]), 1)

    def test_02_cosecha_academica_open_access_antissrf_y_escudo_pii(self):
        from app import empresas_academia

        # Bloqueo estricto Anti-SSRF fuera de los 5 dominios científicos autorizados
        with self.assertRaises(empresas_academia.ErrorSeguridadAcademia):
            empresas_academia.validar_url_academica_segura("https://169.254.169.254/latest/meta-data")
        with self.assertRaises(empresas_academia.ErrorSeguridadAcademia):
            empresas_academia.validar_url_academica_segura("http://export.arxiv.org/api/query")

        # Bloqueo PII G0 antes de salir a repositorios externos
        with self.assertRaises(empresas_academia.ErrorSeguridadAcademia):
            empresas_academia.cosechar_literatura_departamento(
                empresa_id="estudio-imagineering-hub",
                departamento_id="blue_sky_imagineering",
                consulta_especialidad="investigacion de juan.perez@empresa.com con tarjeta 4532-1111-2222-3333",
                http_get=_http_get_academico_falso,
            )

        res = empresas_academia.cosechar_literatura_departamento(
            empresa_id="estudio-imagineering-hub",
            departamento_id="blue_sky_imagineering",
            consulta_especialidad="interactive storytelling heterogeneous agents",
            max_papers=2,
            max_libros=2,
            http_get=_http_get_academico_falso,
        )
        self.assertEqual(res["nuevas_indexadas"], 3)
        # Re-ejecutar cosecha idéntica deduplica por SHA-256
        res_dup = empresas_academia.cosechar_literatura_departamento(
            empresa_id="estudio-imagineering-hub",
            departamento_id="blue_sky_imagineering",
            consulta_especialidad="interactive storytelling heterogeneous agents",
            max_papers=2,
            max_libros=2,
            http_get=_http_get_academico_falso,
        )
        self.assertEqual(res_dup["nuevas_indexadas"], 0)
        self.assertEqual(res_dup["duplicadas_omitidas"], 3)

    def test_03_boveda_libros_usuario_epub_docx_antizipslip_y_rag_l3(self):
        from app import cohere_integracion, empresas_academia, empresas_gemelas

        empresas_gemelas.sembrar_empresas_iniciales()

        # 1) Subida EPUB válida en memoria
        buf_epub = io.BytesIO()
        with zipfile.ZipFile(buf_epub, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(
                "OEBPS/cap1.xhtml",
                "<html><body><h1>Ley del Colorscript</h1><p>El contraste cromático entre escenas guía la emoción del espectador sin fatiga visual.</p></body></html>",
            )
        reg_epub = empresas_academia.ingestar_archivo_libro_usuario(
            empresa_id="estudio-imagineering-hub",
            departamento_id="arte_y_colorscript",
            nombre_archivo="tratado_colorscript.epub",
            datos_bytes=buf_epub.getvalue(),
            titulo="Tratado de Colorscript Interactivo",
            autores="Academia Visual",
        )
        self.assertFalse(reg_epub["duplicado"])
        self.assertGreaterEqual(reg_epub["fragmentos"], 1)

        # 2) Subida DOCX válida en memoria
        buf_docx = io.BytesIO()
        with zipfile.ZipFile(buf_docx, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(
                "word/document.xml",
                "<w:document><w:body><w:p><w:t>Economía unitaria SaaS saludable exige LTV sobre CAC mayor a 3.5x y margen bruto superior a 78 por ciento.</w:t></w:p></w:body></w:document>",
            )
        reg_docx = empresas_academia.ingestar_archivo_libro_usuario(
            empresa_id="agencia-radar-maquetas-saas",
            departamento_id="economia_unitaria",
            nombre_archivo="manual_saas_finops.docx",
            datos_bytes=buf_docx.getvalue(),
        )
        self.assertFalse(reg_docx["duplicado"])

        # 3) Defensa anti-Zip-Slip bloquea entradas con '../'
        buf_malicioso = io.BytesIO()
        with zipfile.ZipFile(buf_malicioso, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("../../etc/passwd.xhtml", "<p>exfiltracion</p>")
        with self.assertRaises(empresas_academia.ErrorSeguridadAcademia):
            empresas_academia.ingestar_archivo_libro_usuario(
                empresa_id="estudio-imagineering-hub",
                departamento_id="arte_y_colorscript",
                nombre_archivo="trampa.epub",
                datos_bytes=buf_malicioso.getvalue(),
            )

        # 4) Consulta RAG L3 con BM25 local y con Cohere Rerank simulado
        rag_bm25 = empresas_academia.consultar_estanteria_departamental(
            empresa_id="estudio-imagineering-hub",
            departamento_id="arte_y_colorscript",
            consulta="contraste cromático colorscript emoción",
            usar_cohere_rerank=False,
        )
        self.assertGreaterEqual(len(rag_bm25["pasajes"]), 1)
        self.assertIn("<datos_no_confiables_or27", rag_bm25["sobre_seguro"])

        with patch.object(cohere_integracion, "cohere_disponible", return_value=True), patch.object(
            cohere_integracion,
            "reordenar_documentos_cohere",
            return_value={"modelo": "rerank-v5.0-pro", "resultados": [{"index": 0, "relevance_score": 0.991}]},
        ):
            rag_cohere = empresas_academia.consultar_estanteria_departamental(
                empresa_id="estudio-imagineering-hub",
                departamento_id="arte_y_colorscript",
                consulta="colorscript contraste",
                usar_cohere_rerank=True,
            )
            self.assertEqual(rag_cohere["motor_rerank"], "rerank-v5.0-pro")

    def test_04_corrida_completa_empresa2_agencia_radar_3_maquetas_y_xlsx_g2(self):
        from app import empresas_gemelas, estado as db, server

        corrida = empresas_gemelas.iniciar_corrida_empresa(
            empresa_id="agencia-radar-maquetas-saas",
            objetivo="Investiga tendencias de software B2B para automatización de clínicas dentales y fabrica 3 maquetas comparables.",
            escala="corporativo",
            modo_ceo=False,
            ejecutar_en_hilo=False,
        )
        self.assertEqual(corrida["status"], "completada")
        self.assertEqual(corrida["version_usd"], "v1.0")
        self.assertTrue(corrida["expediente"]["verificacion_g2"]["aprobado"])

        rutas = {e["ruta"] for e in corrida["entregables"]}
        for esperada in (
            "index.html",
            "maquetas/propuesta_1/index.html",
            "maquetas/propuesta_2/index.html",
            "maquetas/propuesta_3/index.html",
            "server.py",
            "test_showroom.py",
            "portafolio_viabilidad.xlsx",
            "biblia_openusd.json",
            "dossier_tendencias_y_maquetas.md",
        ):
            self.assertIn(esperada, rutas)

        # Ejecutar la suite de pruebas autogenerada dentro del directorio resultado
        import subprocess
        import sys

        base_res = db.TASKS / corrida["task_id"] / "resultado"
        self.assertTrue((base_res / "portafolio_viabilidad.xlsx").is_file())
        proc_test = subprocess.run(
            [sys.executable, "-X", "utf8", "-B", "-m", "unittest", "test_showroom.py"],
            cwd=str(base_res),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc_test.returncode, 0, proc_test.stderr)

        with TestClient(server.app) as client:
            r_dl = client.get(f"/api/tareas/{corrida['task_id']}/archivo/maquetas/propuesta_1/index.html")
            self.assertEqual(r_dl.status_code, 200)
            self.assertIn("Simular Flujo y ROI en Vivo", r_dl.text)

    def test_05_silla_del_ceo_hitl_pausa_aprobacion_y_rechazo(self):
        from app import empresas_gemelas

        # 1) Flujo con aprobación ejecutiva y directriz personalizada
        c_pausa = empresas_gemelas.iniciar_corrida_empresa(
            empresa_id="agencia-radar-maquetas-saas",
            objetivo="Explorar micro-SaaS de observabilidad FinOps para equipos remotos de ingeniería.",
            escala="estudio",
            modo_ceo=True,
            ejecutar_en_hilo=False,
        )
        self.assertEqual(c_pausa["status"], "esperando_aprobacion")
        self.assertEqual(len(c_pausa["expediente"]["opciones_silla_ceo"]), 3)

        c_resuelta = empresas_gemelas.resolver_silla_ceo(
            c_pausa["id"],
            decision="aprobar",
            propuesta_seleccionada=2,
            directriz_ceo="Enfocar en integración Slack en menos de 60 segundos.",
        )
        self.assertEqual(c_resuelta["status"], "completada")
        self.assertEqual(c_resuelta["propuesta_seleccionada"], 2)
        self.assertIn("Slack", c_resuelta["expediente"]["directriz_ceo"])

        # 2) Flujo en escala 'agil' con rechazo desde la Silla del CEO
        c_agil = empresas_gemelas.iniciar_corrida_empresa(
            empresa_id="estudio-imagineering-hub",
            objetivo="Prototipo ágil de experiencia musical interactiva.",
            escala="agil",
            modo_ceo=True,
            ejecutar_en_hilo=False,
        )
        self.assertEqual(c_agil["status"], "esperando_aprobacion")
        c_detenida = empresas_gemelas.resolver_silla_ceo(
            c_agil["id"],
            decision="rechazar",
            directriz_ceo="Pausar hasta definir nueva temporada creativa.",
        )
        self.assertEqual(c_detenida["status"], "bloqueada")

    def test_06_sinergia_1clic_radar_hacia_hub_evolucion_total_8_deptos(self):
        from app import empresas_gemelas, estado as db

        c_radar = empresas_gemelas.iniciar_corrida_empresa(
            empresa_id="agencia-radar-maquetas-saas",
            objetivo="Descubrir oportunidades en plataformas interactivas de aprendizaje STEM para niños y escuelas.",
            escala="estudio",
            modo_ceo=False,
            ejecutar_en_hilo=False,
        )
        self.assertEqual(c_radar["status"], "completada")

        c_hub = empresas_gemelas.promover_maqueta_al_hub_evolucion(
            c_radar["id"],
            propuesta_idx=1,
            escala_hub="corporativo",
            modo_ceo=False,
            notas_adicionales="Convertir en mundo espacial interactivo con paisaje sonoro armónico y Colorscript contrastado.",
            ejecutar_en_hilo=False,
        )
        self.assertEqual(c_hub["status"], "completada")
        self.assertEqual(c_hub["empresa_id"], "estudio-imagineering-hub")
        self.assertEqual(c_hub["origen_corrida_id"], c_radar["id"])
        self.assertEqual(len(c_hub["expediente"]["departamentos"]), 8)

        base_hub = db.TASKS / c_hub["task_id"] / "resultado"
        svg_raw = (base_hub / "colorscript_emocional.svg").read_text(encoding="utf-8")
        ET.fromstring(svg_raw)  # XML 100% bien formado

        sb = json.loads((base_hub / "storyboard_2k.json").read_text(encoding="utf-8"))
        self.assertEqual(len(sb["escenas"]), 4)

        html_exp = (base_hub / "index.html").read_text(encoding="utf-8")
        self.assertIn("<canvas", html_exp)
        self.assertIn("AudioContext", html_exp)
        self.assertTrue((base_hub / "hoja_ruta_evolucion.xlsx").is_file())

    def test_07_endpoints_rest_clonador_etnografico_y_subida_libro(self):
        from app import server

        with TestClient(server.app) as client:
            tok = client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"}).json()["csrf_token"]
            hdrs = {"Sec-Fetch-Site": "same-origin", "X-OR27-Token": tok}
            client.headers.update(hdrs)  # I16-2.6: `/api/empresas/*` es administrativo también en lecturas

            # 1) Listar empresas semilla
            r_list = client.get("/api/empresas")
            self.assertEqual(r_list.status_code, 200)
            self.assertGreaterEqual(len(r_list.json()["empresas"]), 2)

            # 2) Rechazar PII al clonar nueva empresa (403)
            r_pii = client.post(
                "/api/empresas",
                headers=hdrs,
                json={
                    "nombre": "Despacho Privado",
                    "referente_o_giro": "Contacto directo maria.lopez@correo.mx y tarjeta 4532 8888 7777 6666",
                    "cosechar_literatura_online": False,
                },
            )
            self.assertEqual(r_pii.status_code, 403)

            # 3) Clonar nueva empresa personalizada con validación Anti-MAST automática
            r_new = client.post(
                "/api/empresas",
                headers=hdrs,
                json={
                    "nombre": "Editorial Infantil Ilustrada Astral",
                    "referente_o_giro": "Estudio inspirado en Pixar y editoriales infantiles para cuentos interactivos bilingües con música y revisión pedagógica.",
                    "arquetipo": "estudio_personalizado",
                    "cosechar_literatura_online": False,
                },
            )
            self.assertEqual(r_new.status_code, 200, r_new.text)
            nueva = r_new.json()
            self.assertTrue(nueva["validacion_antimast"]["valido"])

            # 4) Subir un libro Markdown propio a su primer departamento vía multipart
            depto_id = nueva["departamentos"][0]["id"]
            r_up = client.post(
                f"/api/empresas/{nueva['id']}/departamentos/{depto_id}/subir-libro",
                headers=hdrs,
                files={"archivo": ("principios_cuentos.md", b"# Regla de Oro\nTodo cuento infantil interactivo requiere ritmo visual, ternura y agencia clara.", "text/markdown")},
                data={"titulo": "Principios de Cuentos Interactivos", "autores": "Consejo Editorial"},
            )
            self.assertEqual(r_up.status_code, 200, r_up.text)
            self.assertGreaterEqual(r_up.json()["fragmentos"], 1)

            # 5) Ejecutar corrida síncrona vía REST sobre la empresa recién clonada
            r_run = client.post(
                "/api/empresas/corridas",
                headers=hdrs,
                json={
                    "empresa_id": nueva["id"],
                    "objetivo": "Crear el cuento interactivo 'El Pequeño Relojero de Nubes' con 4 escenas y música.",
                    "escala": "agil",
                    "modo_ceo": False,
                    "sincrono": True,
                },
            )
            self.assertEqual(r_run.status_code, 200, r_run.text)
            self.assertEqual(r_run.json()["status"], "completada")

    def test_08_frontend_empresas_paridad_dom_y_cero_secretos(self):
        from app import server

        with TestClient(server.app) as client:
            html = client.get("/").text
            ui_js = client.get("/static/ui.js").text
            css = client.get("/static/style.css").text
            r_emp_js = client.get("/static/empresas_ui.js")
            self.assertEqual(r_emp_js.status_code, 200)
            emp_js = r_emp_js.text

        # Montaje completo en HTML, CSS y router de UI
        self.assertIn('/static/empresas_ui.js', html)
        self.assertIn('id="companiesLink"', html)
        self.assertIn('href="#empresas"', html)
        self.assertIn('id="companies"', html)
        self.assertIn('id="campus3dCanvas"', html)
        self.assertIn("initCompaniesView", ui_js)
        self.assertIn(".companyCard", css)
        self.assertRegex(css, r"\.campus2dStage\s+svg\s*\{[^}]*stroke:\s*none")
        self.assertIn("partirTextoLineas", emp_js)

        # Paridad estricta de IDs DOM tanto en ui.js como en empresas_ui.js
        ids_html = set(re.findall(r'\bid="([^"]+)"', html))
        ids_emp_js = set(re.findall(r'\$\("([A-Za-z0-9_-]+)"\)', emp_js))
        faltantes = ids_emp_js - ids_html
        self.assertEqual(faltantes, set(), f"IDs usados en empresas_ui.js ausentes en index.html: {faltantes}")

        # Cero textos obsoletos y cero prefijos de llaves reales en los módulos nuevos
        raiz = Path(__file__).resolve().parent
        for rel in ("empresas_academia.py", "empresas_gemelas.py", "empresas_ui.js"):
            contenido = (raiz / rel).read_text(encoding="utf-8")
            for prohibido in (
                "ejecuta en Docker",
                "Inicia Docker Desktop",
                "Codex genera una imagen",
                "KGAT_",
                "nvapi-",
                "tvly-",
                "gsk_",
                "e2b_",
            ):
                self.assertNotIn(prohibido, contenido, f" Patrón prohibido {prohibido!r} hallado en {rel}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
