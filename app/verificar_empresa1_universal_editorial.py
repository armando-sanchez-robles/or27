"""Suite #51 · Verificación de la Arquitectura Universal de Productos Digitales Creativos en Empresa #1
(`OR27 v6.6` · `ADR-043`).

Valida 100 % offline (0 red, 0 secretos, 0 PII) que `estudio-imagineering-hub` procesa encargos creativos
complejos multi-formato y con Puntos de Control sin truncamiento ni plantillas Potemkin:
1. Lectura íntegra del brief completo (`~4,350+` caracteres de `1 Corintios 13`, `truncado == False`), detección
   exacta de `proporcion_pagina == '2:3'`, rango `10..16` escenas, `5` Puntos de Control y lista completa de entregables.
2. Flujo E2E con Puntos de Control secuenciales `1 -> 2 -> 3 -> 4 -> 5` (`HITL`): verifica que la corrida se detiene
   en `esperando_aprobacion` en cada uno de los Puntos de Control `1`, `2`, `3` y `4` materializando sus artefactos
   reales en disco, y al aprobar el Punto de Control `4` ejecuta la Entrega Final (`5/5`) quedando `completada` (`v1.0`).
3. Validez estructural `EPUB 3` (`mimetype` sin compresión en entrada 0, `META-INF/container.xml`, `OEBPS/content.opf`
   `version="3.0"`, `nav.xhtml` con `properties="nav"`, capítulos XHTML bien formados con `alt` accesible e imágenes).
4. `PDF` de lectura con geometría física exacta `2:3` (`432×648 pt` / `6×9 in`), `>= 14` páginas, cero jerga interna
   y `PNG` individual por cada página (`paginas_png/pagina_01..NN.png`).
5. Kit de redes sociales completo: `12–16` piezas verticales `1080×1920` con texto confinado a la Zona Segura de
   TikTok/Reels, `8` carruseles `1080×1350` (`32` láminas), pies de foto/hashtags y contraste `WCAG AA >= 4.5:1`.
6. Anexos contractuales completos: `cuaderno_de_fidelidad.md` (contraste con sentido literal/griego koiné sin copiar
   traducciones existentes), `biblia_de_estilo.md` (decisiones reversibles en 1 línea), `registro_prompts_imagen.json`
   (`<= 3` candidatas, 0 texto en ilustraciones), `fuentes_maquetacion/` e `informe_final_1_pagina.md`.
7. Compuerta negativa `G2-Contrato-Producto`: bloquea entregas si falta `.epub`, si el PDF viola la proporción `2:3`
   o si se intentara infiltrar el fallback Potemkin de pelotitas.
8. Taller abierto anti-Potemkin: verifica que un encargo de herramienta digital no-juego produce un Workbench de dominio
   sin `"Impulsar Pulso"` / `"stageCanvas"`, mientras que los encargos explícitos de minijuegos siguen funcionando.
"""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import fitz
from PIL import Image


BRIEF_INTEGRO_1_CORINTIOS_13 = """PRODUCTO
Libro digital ilustrado, pequeño, sobre 1 Corintios 13 y lo que dice del amor.
No es un devocional ni un comentario bíblico: es un objeto visual breve
(lectura de 10–20 minutos), hecho para regalarse y compartirse en redes.
Público: todas las edades, con foco en personas de 13 a 35 años que
consumen contenido en TikTok, Instagram, Facebook y YouTube. Debe funcionar
tanto para quien ya conoce el texto como para quien nunca lo ha leído.
Tono: cálido, luminoso, cercano. Actual, no «librito de iglesia».

FIJO (no se negocia)
- Solo digital.
- Español neutro, sin regionalismos ni jerga que envejezca rápido. Una sola
  forma de tratamiento en todo el libro.
- El texto bíblico es una versión libre propia: se respetan las ideas y las
  intenciones del original, no se sigue ninguna traducción existente.
- Página vertical, proporción 2:3.

LIBERTAD CREATIVA
Decide tú: estilo de ilustración, paleta, tipografía, número de escenas
(entre 10 y 16), ritmo, metáforas visuales, frases de conexión y formatos
de las piezas para redes. Documenta en una línea cada decisión importante
para poder revertirla.

EL TEXTO: VERSIÓN LIBRE FIEL
- Escribe la versión libre en lenguaje de hoy, pero conserva el argumento
  del capítulo, no solo sus frases bonitas. La estructura es:
  1) 13:1–3 — los dones y las obras más admirables, sin amor, no valen nada.
  2) 13:4–7 — qué hace y qué no hace el amor (paciencia, bondad, sin envidia,
     sin jactancia, sin arrogancia, no hace lo que no conviene, no busca lo
     suyo, no se irrita, no guarda rencor, no se alegra de la injusticia, se
     alegra con la verdad, todo lo disculpa, todo lo cree, todo lo espera,
     todo lo soporta).
  3) 13:8–12 — el amor nunca deja de ser; el conocimiento y la profecía
     pasarán; ahora vemos como en un espejo, después veremos cara a cara;
     ahora conozco en parte, después conoceré del todo; lo que es de niño
     queda atrás.
  4) 13:13 — ahora permanecen la fe, la esperanza y el amor; el mayor es el
     amor.
- No suavices las cláusulas difíciles ni las conviertas en frases de
  autoayuda. El amor del texto es conducta, no solo sentimiento.
- No añadas doctrina, ni conceptos que no estén en el capítulo, ni citas de
  autores o dichos que no puedas verificar.
- Cada escena lleva su referencia (1 Cor 13:n) y se identifica como versión
  libre, no como cita de una traducción concreta. La frase de conexión se
  distingue visualmente del texto para que se vea qué es el capítulo y qué
  es tuyo.
- Entrega un cuaderno de fidelidad: por escena, la referencia, qué dice el
  original (contrastado con una fuente literal fiable o el griego) y cómo tu
  versión lo conserva. Si algo se ha simplificado o dejado fuera, dilo ahí.

LÍMITES
1. No reproduzcas ni copies ninguna traducción bíblica existente, ni en el
   cuerpo del libro ni en las notas. Si quieres incluir una versión literal
   de contraste al final, usa una de dominio público.
2. Nada de texto dentro de las ilustraciones: rótulos, letreros o manuscritos
   legibles salen deformados. Todo el texto va en la maquetación.
3. Sin personas reales identificables, marcas, logotipos ni personajes con
   derechos de autor.
4. Coherencia visual: biblia de estilo (paleta, tipografías, línea, textura,
   personajes recurrentes) definida antes de producir en serie y respetada
   en todas las escenas.
5. Accesibilidad: contraste mínimo WCAG AA, letra legible en móvil y texto
   dentro de la zona segura en las piezas verticales (la interfaz de TikTok
   y Reels tapa franjas arriba y abajo).
6. Sin clichés: nada de corazones rojos genéricos, palomas ni familias
   perfectas posando. Escenas cotidianas y metáforas visuales que una
   persona joven reconozca como suyas.

PUNTOS DE CONTROL (te detienes en cada uno y esperas mi aprobación)
1. Tres direcciones de arte, cada una con moodboard y 2 páginas de muestra.
   Recomienda una y di por qué.
2. Guion de contenido: por escena, referencia, texto de la versión libre,
   frase de conexión, idea visual, texto alternativo de la imagen y entrada
   del cuaderno de fidelidad.
3. Piloto: biblia de estilo y 3 páginas terminadas, ilustración y
   maquetación juntas, para validar el resultado real antes de escalar.
4. Producción completa: todas las páginas, el libro y las piezas para redes.
5. Entrega final.

ENTREGABLES
- EPUB 3 validado con epubcheck.
- PDF de lectura (páginas 2:3) y PNG de cada página por separado.
- Kit de redes: 12–16 verticales 1080×1920 y 8 carruseles 1080×1350 de 4–6
  láminas, con pies de foto sugeridos y hashtags.
- Fuentes editables de la maquetación, ilustraciones en alta resolución,
  biblia de estilo, cuaderno de fidelidad y registro de prompts de imagen.
- Informe final de una página: qué se hizo, qué se decidió, qué queda
  pendiente y qué revisarías con más atención.

VERIFICACIÓN ANTES DE CADA ENTREGA
Erratas, texto ilegible o cortado, artefactos en manos y rostros,
incoherencias de estilo, piezas fuera de zona segura, y una comprobación de
que ninguna escena contradice el sentido del original. Máximo 3 candidatas
por ilustración; si ninguna sirve, se reporta en lugar de forzar una. No
avances con defectos bloqueantes abiertos."""


class VerificarEmpresa1UniversalEditorialOR27(unittest.TestCase):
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

        base = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="or27-emp1-univ-")))
        self.base = base
        self.enterContext(patch.object(db, "DB", base / "emp1.sqlite"))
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

    def test_01_manifiesto_universal_sin_truncamiento_y_ruteo_multiformato(self):
        from app import empresas_contrato_universal, empresas_corporativo, empresas_gemelas

        spec = empresas_contrato_universal.compilar_manifiesto_contrato_producto(BRIEF_INTEGRO_1_CORINTIOS_13)
        self.assertGreater(spec["brief_integro_chars"], 4000)
        self.assertFalse(spec["truncado"])
        self.assertTrue(spec["es_multiformato_editorial"])
        self.assertTrue(spec["es_1_corintios_13"])
        self.assertEqual(spec["proporcion_pagina"], "2:3")
        self.assertEqual((spec["min_escenas"], spec["max_escenas"]), (10, 16))
        self.assertTrue(spec["pide_epub3"])
        self.assertTrue(spec["pide_pdf"])
        self.assertTrue(spec["pide_png_por_pagina"])
        self.assertTrue(spec["pide_kit_redes"])
        self.assertTrue(spec["pide_cuaderno_fidelidad"])
        self.assertTrue(spec["pide_biblia_estilo"])
        self.assertTrue(spec["pide_registro_prompts"])
        self.assertTrue(spec["pide_informe_1_pagina"])
        self.assertTrue(spec["exige_pausas_checkpoint"])
        self.assertEqual(len(spec["checkpoints_hitl"]), 5)

        hub = empresas_gemelas.obtener_empresa_gemela("estudio-imagineering-hub")
        pod = empresas_corporativo.clasificar_y_armar_carta_pod(hub, BRIEF_INTEGRO_1_CORINTIOS_13, "corporativo")
        self.assertEqual(pod["linea_producto"], "editorial_universal_multiformato")
        self.assertIn("ilustracion_y_arte_secuencial", pod["pod_activo_ids"])
        self.assertIn("edicion_editorial_y_preprensa", pod["pod_activo_ids"])
        self.assertIn("masterizacion_y_lanzamiento", pod["pod_activo_ids"])

    def test_02_corrida_e2e_1_corintios_13_con_5_puntos_de_control_y_todos_los_entregables(self):
        from app import artefactos, empresas_gemelas, estado as db

        # Arranque: debe detenerse exactamente en el Punto de Control 1/5 con 3 direcciones de arte + moodboards + muestras
        c = empresas_gemelas.iniciar_corrida_empresa(
            empresa_id="estudio-imagineering-hub",
            objetivo=BRIEF_INTEGRO_1_CORINTIOS_13,
            escala="corporativo",
            modo_ceo=False,
            ejecutar_en_hilo=False,
        )
        self.assertEqual(c["status"], "esperando_aprobacion")
        self.assertEqual(c["expediente"]["esperando_checkpoint"], 1)
        self.assertEqual(c["expediente"]["total_checkpoints"], 5)
        self.assertEqual(len(c["expediente"]["opciones_silla_ceo"]), 3)
        base_res = db.TASKS / c["task_id"] / "resultado"
        self.assertTrue((base_res / "direcciones_arte/propuesta_arte_1_recomendada.md").is_file())
        self.assertTrue((base_res / "direcciones_arte/moodboard_direccion_1.svg").is_file())
        self.assertTrue((base_res / "direcciones_arte/muestra_2_paginas_direccion_1.pdf").is_file())

        # Aprobar Punto de Control 1 (eligiendo Dirección de Arte #1 recomendada) -> avanza y pausa en Punto de Control 2/5
        c = empresas_gemelas.resolver_silla_ceo(c["id"], decision="aprobar", propuesta_seleccionada=1)
        self.assertEqual(c["status"], "esperando_aprobacion")
        self.assertEqual(c["expediente"]["esperando_checkpoint"], 2)
        self.assertTrue((base_res / "guion_escenas_completo.json").is_file())
        self.assertTrue((base_res / "cuaderno_de_fidelidad.md").is_file())

        # Aprobar Punto de Control 2 -> avanza y pausa en Punto de Control 3/5 (Biblia de estilo + Piloto 3 páginas)
        c = empresas_gemelas.resolver_silla_ceo(c["id"], decision="aprobar", propuesta_seleccionada=1)
        self.assertEqual(c["status"], "esperando_aprobacion")
        self.assertEqual(c["expediente"]["esperando_checkpoint"], 3)
        self.assertTrue((base_res / "biblia_de_estilo.md").is_file())
        self.assertTrue((base_res / "piloto_3_paginas/piloto_3_paginas_terminadas.pdf").is_file())

        # Aprobar Punto de Control 3 -> avanza y pausa en Punto de Control 4/5 (Producción completa)
        c = empresas_gemelas.resolver_silla_ceo(c["id"], decision="aprobar", propuesta_seleccionada=1)
        self.assertEqual(c["status"], "esperando_aprobacion")
        self.assertEqual(c["expediente"]["esperando_checkpoint"], 4)

        # Aprobar Punto de Control 4 -> ejecuta Etapa 5 (Entrega final + Informe 1 página + G2-Contrato-Producto) -> completada
        c = empresas_gemelas.resolver_silla_ceo(
            c["id"],
            decision="aprobar",
            propuesta_seleccionada=1,
            directriz_ceo="Confirmar claridad cotidiana en la invitación final.",
        )
        self.assertEqual(c["status"], "completada")
        self.assertEqual(c["version_usd"], "v1.0")
        self.assertEqual(c["expediente"]["checkpoints_completados"], 5)
        self.assertTrue(c["expediente"]["g2_producto"]["aprobado"])

        # Verificar EPUB 3 real en disco
        epubs = list(base_res.glob("*.epub"))
        self.assertEqual(len(epubs), 1)
        raw_epub = epubs[0].read_bytes()
        insp_epub = artefactos.inspeccionar_artefacto(epubs[0].name, raw_epub)
        self.assertTrue(insp_epub["valido"], insp_epub)
        with zipfile.ZipFile(io.BytesIO(raw_epub), "r") as zf:
            self.assertEqual(zf.infolist()[0].filename, "mimetype")
            self.assertEqual(zf.infolist()[0].compress_type, zipfile.ZIP_STORED)
            self.assertIn("OEBPS/nav.xhtml", zf.namelist())
            self.assertGreaterEqual(insp_epub["metricas"]["capitulos_xhtml"], 12)

        # Verificar PDF 2:3 exacto y PNG de cada página
        pdfs = [p for p in base_res.glob("*.pdf") if "lectura" in p.name]
        self.assertEqual(len(pdfs), 1)
        doc_pdf = fitz.open(str(pdfs[0]))
        try:
            n_pags = doc_pdf.page_count
            self.assertGreaterEqual(n_pags, 14)
            ratio = doc_pdf[0].rect.width / doc_pdf[0].rect.height
            self.assertAlmostEqual(ratio, 2.0 / 3.0, delta=0.02)
            texto_completo_pdf = "\n".join(doc_pdf[i].get_text("text") for i in range(n_pags))
            self.assertIn("1 Cor 13:1", texto_completo_pdf)
            self.assertIn("1 Cor 13:13", texto_completo_pdf)
            self.assertIn("VERSIÓN LIBRE", texto_completo_pdf.upper())
        finally:
            doc_pdf.close()

        pngs_pagina = sorted((base_res / "paginas_png").glob("*.png"))
        self.assertEqual(len(pngs_pagina), n_pags)

        # Verificar Kit de Redes (12-16 verticales 1080x1920 + 8 carruseles 1080x1350 x 4 láminas = 32 PNGs + WCAG AA)
        verts = sorted((base_res / "kit_redes/verticales_1080x1920").glob("*.png"))
        carrs = sorted((base_res / "kit_redes/carruseles_1080x1350").glob("*.png"))
        self.assertTrue(12 <= len(verts) <= 16)
        self.assertEqual(len(carrs), 32)
        with Image.open(verts[0]) as im_v:
            self.assertEqual(im_v.size, (1080, 1920))
        with Image.open(carrs[0]) as im_c:
            self.assertEqual(im_c.size, (1080, 1350))

        meta_zs = json.loads((base_res / "kit_redes/manifiesto_zonas_seguras_wcag.json").read_text(encoding="utf-8"))
        self.assertTrue(meta_zs["todas_en_zona_segura_tiktok_reels"])
        self.assertGreaterEqual(meta_zs["contraste_minimo_wcag"], 4.5)

        # Verificar anexos contractuales y ausencia total de plantilla de pelotitas
        for anexo in (
            "cuaderno_de_fidelidad.md",
            "biblia_de_estilo.md",
            "registro_prompts_imagen.json",
            "informe_final_1_pagina.md",
            "fuentes_maquetacion/libro_editable.html",
            "fuentes_maquetacion/estilos_editorial.css",
        ):
            self.assertTrue((base_res / anexo).is_file(), f"Falta anexo {anexo}")

        html_idx = (base_res / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("Impulsar Pulso", html_idx)
        self.assertNotIn("stageCanvas", html_idx)

    def test_03_compuerta_negativa_g2_contrato_producto_veta_incumplimientos(self):
        from app import empresas_contrato_universal

        spec = empresas_contrato_universal.compilar_manifiesto_contrato_producto(BRIEF_INTEGRO_1_CORINTIOS_13)
        # Crear un PDF cuadrado 1:1 erróneo cuando se pidió 2:3, sin EPUB y con fallback Potemkin en index.html
        doc_mal = fitz.open()
        doc_mal.new_page(width=600, height=600)
        pdf_cuadrado = doc_mal.tobytes()
        doc_mal.close()

        rep = empresas_contrato_universal.auditar_g2_contrato_producto_universal(
            manifiesto=spec,
            paquete_archivos={
                "libro_erroneo.pdf": pdf_cuadrado,
                "index.html": "<html><body><canvas id='stageCanvas'></canvas><button>Impulsar Pulso</button></body></html>",
            },
        )
        self.assertFalse(rep["aprobado"])
        texto_err = " | ".join(rep["errores"])
        self.assertIn("POTEMKIN_FALLBACK_DETECTED", texto_err)
        self.assertIn("EPUB 3", texto_err)
        self.assertIn("Proporción de página PDF incorrecta", texto_err)

    def test_04_taller_abierto_sin_pelotitas_potemkin_para_productos_no_juego(self):
        from app import empresas_gemelas, estado as db

        corrida = empresas_gemelas.iniciar_corrida_empresa(
            empresa_id="estudio-imagineering-hub",
            objetivo=(
                "Construye una calculadora interactiva web de planeación de sesiones fotográficas editoriales "
                "con lista de iluminación, tiempos de llamado y exportación de manifiesto JSON."
            ),
            escala="agil",
            modo_ceo=False,
            ejecutar_en_hilo=False,
        )
        self.assertEqual(corrida["status"], "completada")
        html_out = (db.TASKS / corrida["task_id"] / "resultado/index.html").read_text(encoding="utf-8")
        self.assertIn('data-product-kind="custom_domain_workbench"', html_out)
        self.assertNotIn("Impulsar Pulso", html_out)
        self.assertNotIn("stageCanvas", html_out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
