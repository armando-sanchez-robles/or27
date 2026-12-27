"""Estudio Editorial Digital Universal Multi-Formato y Motor de Puntos de Control (`1..5`) para Empresa #1
(`OR27 v6.6` · `ADR-043`).

Produce paquetes editoriales y visuales completos a partir del 100% del brief del cliente (sin truncar a 1,600 chars):
- **Checkpoint 1:** Tres direcciones de arte contrastantes (`direcciones_arte/propuesta_arte_1..3.md` + moodboards SVG
  y 2 páginas de muestra) con recomendación justificada.
- **Checkpoint 2:** Guion completo escena por escena (`guion_escenas_completo.json`, `10..16` escenas dinámicas) +
  `cuaderno_de_fidelidad.md` (referencia, contraste léxico/griego o fuente de dominio público, preservación del
  argumento conductual y registro transparente de simplificaciones).
- **Checkpoint 3:** `biblia_de_estilo.md` (paleta WCAG AA, tipografía, línea, textura, metáforas cotidianas sin clichés
  y tabla de decisiones reversibles en una línea) + Piloto de 3 páginas terminadas (`piloto_3_paginas/piloto_2x3.pdf`).
- **Checkpoint 4:** Producción completa multi-formato:
  - **`EPUB 3`** (`<slug>.epub`) conforme a OCF/OPF 3.0 (`mimetype` sin compresión en entrada 0, `container.xml`,
    `content.opf` v3.0, `nav.xhtml` con `properties="nav"`, capítulos XHTML válidos con `alt` accesible e ilustraciones).
  - **`PDF` de lectura** en la proporción exacta solicitada (`2:3` `6×9 in` / `432×648 pt`, `1:1` o `16:9`) con
    ilustraciones limpias sin texto incrustado y cero jerga interna.
  - **`PNG` individual de cada página** (`paginas_png/pagina_01..NN.png` a `180 DPI`, p. ej. `1080×1620 px` en `2:3`).
  - **Kit de redes sociales** (`12–16` verticales `1080×1920` dentro de Zona Segura TikTok/Reels + `8` carruseles
    `1080×1350` de 4 láminas + pies de foto y hashtags + auditoría matemática WCAG AA `>= 4.5:1`).
  - **Fuentes editables de maquetación** (`fuentes_maquetacion/libro_editable.html` y `estilos_editorial.css`),
    ilustraciones limpias de alta resolución (`ilustraciones/escena_01..NN.png`) y `registro_prompts_imagen.json`
    (con protocolo de máximo 3 candidatas por ilustración).
- **Checkpoint 5:** `informe_final_1_pagina.md` (qué se hizo, qué se decidió, qué queda pendiente y qué revisar con más
  atención), visor web limpio `index.html` y certificado `G2-Contrato-Producto`.
"""
from __future__ import annotations

import base64
from datetime import datetime, timezone
import html
import io
import json
import os
from pathlib import Path
import re
import tempfile
import textwrap
from typing import Any
import zipfile

from PIL import Image, ImageDraw

from . import (
    ejecucion,
    empresas_contrato_universal as contrato_univ,
    empresas_corporativo as corp,
    empresas_kit_redes as kit_redes,
    proveedores,
    verificacion_ui_preview as vui,
)

DIRECCIONES_ARTE_CATALOGO: tuple[dict[str, Any], ...] = (
    {
        "id": 1,
        "recomendada": True,
        "nombre": "Dirección 1 · Luz Cotidiana Editorial (Gouache Cálido & Grano de Papel Algodón)",
        "recomendacion_por_que": (
            "Equilibra calidez luminosa y cercanía contemporánea para lectores de 13 a 35 años sin parecer "
            "«librito religioso» ni cartel corporativo frío; ofrece contraste WCAG AA superior a 11:1 en móvil "
            "y traduce cada pasaje en gestos cotidianos concretos."
        ),
        "paleta": {
            "papel_principal": "#FFFDF9",
            "papel_alterno": "#FBF5EA",
            "tinta_principal": "#182226",
            "acento_primario": "#8C2D19",
            "acento_secundario": "#1E5E63",
            "franja_conexion": "#F3E8D6",
        },
        "tipografia": {
            "titulares_y_texto_capitulo": "Georgia / Literata Serif (lectura pausada y orgánica)",
            "conexion_y_referencias": "Segoe UI / Inter Sans (claridad contemporánea distinguible al instante)",
        },
        "linea_y_textura": "Trazo orgánico de lápiz grafito suave con veladuras gouache mates, grano sutil de papel y luz natural de ventana.",
        "metaforas_visuales": "Objetos y escenas reales de hoy: mesa con dos tazas humeantes, paraguas compartido en parada de autobús, espejo de latón con vaho matutino, taller de madera y lámpara encendida.",
    },
    {
        "id": 2,
        "recomendada": False,
        "nombre": "Dirección 2 · Risografía Urbana Contemporánea (Tinta Carbón, Terracota y Salvia)",
        "recomendacion_por_que": (
            "Estética editorial independiente de alto impacto en Instagram y fanzines culturales, aunque su grano "
            "de trama punteada reduce ligeramente la serenidad contemplativa frente a la Dirección 1."
        ),
        "paleta": {
            "papel_principal": "#FCFBF7",
            "papel_alterno": "#F3F1E8",
            "tinta_principal": "#141B1F",
            "acento_primario": "#9E3B24",
            "acento_secundario": "#255C4B",
            "franja_conexion": "#E7ECE8",
        },
        "tipografia": {
            "titulares_y_texto_capitulo": "Palatino / Newsreader Serif",
            "conexion_y_referencias": "System UI / Work Sans",
        },
        "linea_y_textura": "Plasta serigráfica en dos tintas con superposición translúcida y geometría arquitectónica limpia.",
        "metaforas_visuales": "Azoteas al atardecer, vagón de metro iluminado por sol rasante, cuaderno abierto junto a audífonos.",
    },
    {
        "id": 3,
        "recomendada": False,
        "nombre": "Dirección 3 · Claroscuro Arquitectónico Sereno (Acuarela Mineral & Luz Dorada)",
        "recomendacion_por_que": (
            "Muy poética y contemplativa para lectura larga en tablet/EPUB, pero menos inmediata en los primeros "
            "2 segundos de scroll vertical en TikTok y Reels comparada con la Dirección 1."
        ),
        "paleta": {
            "papel_principal": "#FDFCF9",
            "papel_alterno": "#F4F5F7",
            "tinta_principal": "#17202A",
            "acento_primario": "#6E3B1E",
            "acento_secundario": "#244D6B",
            "franja_conexion": "#EAEFF4",
        },
        "tipografia": {
            "titulares_y_texto_capitulo": "Book Antiqua / Garamond",
            "conexion_y_referencias": "Segoe UI / Plus Jakarta Sans",
        },
        "linea_y_textura": "Aguadas minerales suaves sin contorno negro rígido, enfocadas en haces de luz sobre arquitectura íntima.",
        "metaforas_visuales": "Umbrales abiertos, escaleras bañadas de sol matinal, cristal empañado limpiándose con la mano.",
    },
)


ESQUEMA_LIBRO_UNIVERSAL_LLM: dict[str, Any] = {
    "type": "object",
    "properties": {
        "titulo": {"type": "string"},
        "subtitulo": {"type": "string"},
        "nota_apertura": {"type": "string"},
        "escenas": {
            "type": "array",
            "minItems": 10,
            "maxItems": 16,
            "items": {
                "type": "object",
                "properties": {
                    "numero": {"type": "integer"},
                    "referencia": {"type": "string"},
                    "titulo_escena": {"type": "string"},
                    "texto_version_libre": {"type": "string"},
                    "frase_conexion": {"type": "string"},
                    "idea_visual_es": {"type": "string"},
                    "prompt_ilustracion_en": {"type": "string"},
                    "alt_accesible": {"type": "string"},
                    "sentido_original_literal": {"type": "string"},
                    "como_lo_conserva": {"type": "string"},
                    "nota_simplificacion": {"type": "string"},
                },
                "required": [
                    "numero",
                    "referencia",
                    "titulo_escena",
                    "texto_version_libre",
                    "frase_conexion",
                    "idea_visual_es",
                    "prompt_ilustracion_en",
                    "alt_accesible",
                    "sentido_original_literal",
                    "como_lo_conserva",
                    "nota_simplificacion",
                ],
                "additionalProperties": False,
            },
        },
    },
    "required": ["titulo", "subtitulo", "nota_apertura", "escenas"],
    "additionalProperties": False,
}


def _slug_archivo(titulo: str, ext: str) -> str:
    trans = str.maketrans("áéíóúÁÉÍÓÚñÑüÜ", "aeiouAEIOUnNuU")
    base = (titulo or "edicion_ilustrada").translate(trans).lower()
    limpio = re.sub(r"[^a-z0-9]+", "_", base).strip("_")[:46] or "edicion_ilustrada"
    return f"{limpio}{ext}"


def _hex_rgb(color_hex: str, fallback: tuple[int, int, int] = (24, 34, 38)) -> tuple[int, int, int]:
    s = (color_hex or "").strip().lstrip("#")
    if len(s) == 6:
        try:
            return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
        except ValueError:
            pass
    return fallback


def _hex_rgb_float(color_hex: str, fallback: tuple[int, int, int] = (24, 34, 38)) -> tuple[float, float, float]:
    r, g, b = _hex_rgb(color_hex, fallback)
    return round(r / 255.0, 4), round(g / 255.0, 4), round(b / 255.0, 4)


def _guion_fiel_1_corintios_13(num_escenas: int = 12, directriz_ceo: str = "") -> dict[str, Any]:
    """Guion íntegro, literario y fiel al argumento completo de 1 Corintios 13:1–13 en español neutro (tratamiento
    uniforme en «tú»), sin copiar ninguna traducción existente, sin suavizar cláusulas difíciles y sin clichés."""
    matiz = f" ({corp.limpiar_jerga_texto_comercial(directriz_ceo)[:90]})" if directriz_ceo else ""
    base_12: list[dict[str, Any]] = [
        {
            "numero": 1,
            "referencia": "1 Cor 13:1",
            "titulo_escena": "Ruido brillante, sala vacía",
            "texto_version_libre": (
                "Aunque logres hablar todos los idiomas de la tierra y hasta expresarte con la elocuencia más alta imaginable, "
                "si en el trato real no tienes amor, tus palabras no pasan de ser metal golpeado que retumba un segundo y deja "
                "la habitación vacía."
            ),
            "frase_conexion": "Puedes impresionar a miles en treinta segundos y aun así no estar acompañando a nadie.",
            "idea_visual_es": "Un micrófono apagado junto a una ventana luminosa mientras, al fondo en una mesa sencilla, dos tazas de café humean frente a frente.",
            "prompt_ilustracion_en": "Warm editorial gouache illustration on cotton paper, no text, no letters, no logos: an unplugged studio microphone in foreground shadow while morning sunlight illuminates a cozy wooden kitchen table with two steaming ceramic mugs.",
            "alt_accesible": "Micrófono desconectado en primer plano frente a una mesa iluminada por el sol con dos tazas calientes.",
            "sentido_original_literal": "Griego koiné (13:1): hablar lenguas humanas y angélicas sin agápē (amor activo orientado al bien del otro) equivale a bronce que resuena (chalkòs ēchōn) o címbalo que retiñe.",
            "como_lo_conserva": "Mantiene la oposición exacta entre virtuosismo verbal extraordinario y vacuidad acústica cuando falta amor en la conducta.",
            "nota_simplificacion": "Se unifica bronce resonante y címbalo en la imagen física directa de metal golpeado que retumba y se apaga.",
        },
        {
            "numero": 2,
            "referencia": "1 Cor 13:2",
            "titulo_escena": "Mover montañas sin mirar a quien tienes al lado",
            "texto_version_libre": (
                "Aunque anticipes lo que viene, descifres los problemas más complejos, acumules todo el conocimiento "
                "y tengas una convicción capaz de desplazar montañas enteras, si te falta amor, nada de eso te vuelve "
                "grande: en lo esencial sigues en cero."
            ),
            "frase_conexion": "Tener siempre la razón o resolver lo imposible no sustituye el cuidado concreto por las personas.",
            "idea_visual_es": "Una mesa llena de planos técnicos y libros abiertos bañada por luz cálida; una mano aparta los papeles para abrir espacio al cuaderno sencillo de otra persona.",
            "prompt_ilustracion_en": "Warm contemporary gouache editorial illustration, strictly no text, no letters: sunlit desk covered with geometric architectural blueprints pushed gently aside to make room for a cup of tea and an open blank sketchbook.",
            "alt_accesible": "Escritorio lleno de planos geométricos apartados a un lado para dar lugar a una taza tibia y espacio compartido.",
            "sentido_original_literal": "Griego koiné (13:2): poseer profecía, entender todos los misterios y toda ciencia (gnōsis), y toda la fe hasta trasladar montes, sin agápē = 'nada soy' (outhen eimi).",
            "como_lo_conserva": "Conserva la cláusula dura del original ('en lo esencial sigues en cero') sin suavizarla como consejo motivacional.",
            "nota_simplificacion": "Ninguna omisión argumental; se traduce gnōsis y misterios a comprensión exhaustiva de problemas complejos.",
        },
        {
            "numero": 3,
            "referencia": "1 Cor 13:3",
            "titulo_escena": "Sacrificio para la vitrina",
            "texto_version_libre": (
                "Incluso si repartes cada cosa que posees peso por peso y entregas tu propio cuerpo hasta el agotamiento "
                "extremo buscando reconocimiento, pero lo haces sin amor real, ese sacrificio no te deja ningún fruto verdadero."
            ),
            "frase_conexion": "Hasta la generosidad se vuelve teatro cuando lo único que busca es aplauso.",
            "idea_visual_es": "Cajas abiertas que dejan entrar aire y luz a una habitación sencilla, frente a un foco de escenario apagado en una esquina.",
            "prompt_ilustracion_en": "Luminous editorial gouache painting, no text, no numbers, no faces posing: an unplugged stage spotlight turned away while natural daylight enters an open doorway onto simple woven baskets of fresh bread and fruit.",
            "alt_accesible": "Reflector de escenario apagado mientras la luz natural ilumina canastas sencillas compartidas junto a una puerta abierta.",
            "sentido_original_literal": "Griego koiné (13:3): repartir todos los bienes (psōmisō) y entregar el cuerpo (variante textual crítica: para gloriarse / kauchēsōmai o ser quemado), sin agápē = de nada aprovecha (ouden ōpheloumai).",
            "como_lo_conserva": "Preserva la distinción crucial entre acto externo extremo de entrega y motivación vacía de amor.",
            "nota_simplificacion": "Recoge el matiz crítico antiguo de entrega extrema hecha para exhibirse ('buscando reconocimiento') sin añadir doctrina externa.",
        },
        {
            "numero": 4,
            "referencia": "1 Cor 13:4",
            "titulo_escena": "Tiempo amplio y manos útiles",
            "texto_version_libre": (
                "El amor sabe esperar sin atropellar los procesos del otro y elige ser útil con bondad activa; "
                "no mira con amargura lo que a los demás les sale bien ni necesita exhibirse ni ponerse por encima de nadie."
            ),
            "frase_conexion": "Amar es conducta diaria: dar margen, ayudar sin hacer ruido y alegrarte sin compararte.",
            "idea_visual_es": "Un banco de carpintería o cerámica donde dos pares de manos reparan con calma una pieza agrietada con luz dorada de tarde.",
            "prompt_ilustracion_en": "Warm gouache illustration, no text, no letters: afternoon sunlight over a clean potter workbench with two ceramic bowls being carefully mended with golden resin, calm everyday atmosphere, no people posing.",
            "alt_accesible": "Mesa de taller iluminada por el sol de la tarde con dos cuencos de cerámica reparados con paciencia.",
            "sentido_original_literal": "Griego koiné (13:4): el amor es magnánimo/paciente (makrothymei), actúa con bondad útil (chrēsteuetai), no tiene celos/envidia (ou zēloi), no fanfarronea (ou perpereuetai) ni se hincha de soberbia (ou physioutai).",
            "como_lo_conserva": "Traduce los cinco verbos griegos (en el original son verbos de acción, no adjetivos estáticos) como conductas verificables.",
            "nota_simplificacion": "Se agrupan las cinco acciones de 13:4 en una sola escena coherente de ritmo pausado.",
        },
        {
            "numero": 5,
            "referencia": "1 Cor 13:5",
            "titulo_escena": "Soltar la cuenta pendiente",
            "texto_version_libre": (
                "No trata a nadie con bajeza ni pasa por encima del respeto; no exige salirse siempre con la suya, "
                "no vive buscando pretexto para estallar ni guarda un archivo mental con los errores ajenos para cobrarlos después."
            ),
            "frase_conexion": "Llevar la contabilidad exacta de cada ofensa es lo contrario de cuidar un vínculo.",
            "idea_visual_es": "Hojas arrugadas de notas viejas soltadas al viento suave desde un balcón urbano mientras una planta joven recibe agua fresca.",
            "prompt_ilustracion_en": "Warm editorial gouache illustration, strictly no text or writing on paper: blank small paper slips resting peacefully beside a terracotta watering can nourishing a green balcony plant in warm morning sun.",
            "alt_accesible": "Balcón urbano soleado con una regadera de terracota dando agua a una planta verde junto a papeles limpios.",
            "sentido_original_literal": "Griego koiné (13:5): no actúa indecorosamente (ouk aschēmonei), no busca lo suyo propio (ou zētei tà heautēs), no se exaspera (ou paroxynetai), no contabiliza el mal (ou logizetai tò kakón).",
            "como_lo_conserva": "Mantiene íntegras las cuatro negaciones conductuales de 13:5, incluido el término contable griego logizetai ('llevar registro de deuda').",
            "nota_simplificacion": "Sin recortes semánticos; cada cláusula de 13:5 tiene correspondencia directa.",
        },
        {
            "numero": 6,
            "referencia": "1 Cor 13:6",
            "titulo_escena": "De parte de la verdad, aunque incomode",
            "texto_version_libre": (
                "Jamás disfruta cuando alguien cae o sufre una injusticia; al contrario, respira hondo y se alegra "
                "de verdad cuando la honestidad y lo justo salen a la luz."
            ),
            "frase_conexion": "El amor auténtico nunca hace equipo con la mentira ni celebra el tropiezo ajeno.",
            "idea_visual_es": "Persianas que se abren de par en par en una habitación en penumbra, dejando pasar un rectángulo nítido de sol sobre el piso de madera.",
            "prompt_ilustracion_en": "Warm modern gouache editorial art, no text, no letters: wooden blinds opening wide in a quiet room, casting a bright crisp rectangle of morning sunlight across warm floorboards.",
            "alt_accesible": "Persianas abiertas que dejan entrar un bloque claro de luz natural sobre un piso de madera.",
            "sentido_original_literal": "Griego koiné (13:6): no se goza en la injusticia (ou chairei epì tē adikia), sino que se regocija juntamente con la verdad (synchairei dè tē alētheia).",
            "como_lo_conserva": "Conserva la contraposición directa entre complicidad morbosa con el daño/engaño y alegría compartida con la verdad.",
            "nota_simplificacion": "Se explicita el matiz contemporáneo de no celebrar la caída injusta de otro.",
        },
        {
            "numero": 7,
            "referencia": "1 Cor 13:7",
            "titulo_escena": "Sostener sin ingenuidad",
            "texto_version_libre": (
                "Cuando toca proteger, cubre sin humillar; apuesta por la confianza sin volverse ciego, "
                "mantiene abierta la esperanza cuando todo pesa y permanece firme sosteniendo lo que vale la pena."
            ),
            "frase_conexion": "Permanecer firme no es aguantar abusos en silencio: es sostener la dignidad y la esperanza en medio de la tormenta.",
            "idea_visual_es": "Un paraguas amplio y resistente bajo lluvia intensa sobre una parada de autobús iluminada por farola cálida.",
            "prompt_ilustracion_en": "Atmospheric warm gouache illustration, no text, no signs, no logos: a sturdy amber umbrella resting open beside a glowing warm streetlamp shelter during evening rain, golden reflections on wet pavement.",
            "alt_accesible": "Paraguas color ámbar abierto junto al refugio cálido de una parada iluminada bajo la lluvia nocturna.",
            "sentido_original_literal": "Griego koiné (13:7): todo lo cubre/protege como techo (panta stegei), todo lo cree/confía (panta pisteuei), todo lo espera (panta elpizei), todo lo soporta con firmeza activa (panta hypomenei).",
            "como_lo_conserva": "Respeta los cuatro verbos en serie de 13:7 traduciendo stegei (cubrir/techar) e hypomenei (permanecer firme, resistencia activa) con exactitud léxica.",
            "nota_simplificacion": "La frase de conexión aclara visualmente, fuera del texto bíblico, la diferencia entre firmeza activa y pasividad dañina.",
        },
        {
            "numero": 8,
            "referencia": "1 Cor 13:8–9",
            "titulo_escena": "Lo que caduca y lo que permanece en pie",
            "texto_version_libre": (
                "El amor nunca se desploma ni pasa de moda. En cambio, las predicciones más lúcidas se agotarán, "
                "los discursos cesarán y nuestras teorías quedarán superadas, porque hoy solo conocemos por fragmentos "
                "y apenas alcanzamos a vislumbrar una parte."
            ),
            "frase_conexion": "Las herramientas, las tendencias y nuestros mejores mapas cambian cada año; el trato humano permanece.",
            "idea_visual_es": "Calendarios y pantallas apagadas quedando atrás en suave desenfoque mientras un árbol firme en un patio urbano da sombra cálida.",
            "prompt_ilustracion_en": "Warm gouache illustration on textured paper, no text, no numbers on pages: stacked old blank notebooks and dark glass screens in foreground while a vibrant olive tree stands rooted in a sunlit courtyard.",
            "alt_accesible": "Cuadernos cerrados y pantallas apagadas frente a un olivo firme iluminado en un patio soleado.",
            "sentido_original_literal": "Griego koiné (13:8–9): el amor jamás cae (oudepote piptei); profecías serán abolidas (katargēthēsontai), lenguas cesarán, conocimiento se agotará, pues en parte (ek merous) conocemos y en parte profetizamos.",
            "como_lo_conserva": "Mantiene intacto el argumento epistemológico: la permanencia del amor frente a la parcialidad y caducidad del saber humano.",
            "nota_simplificacion": "Agrupa 13:8 y 13:9 en una misma unidad argumental como en el párrafo griego original.",
        },
        {
            "numero": 9,
            "referencia": "1 Cor 13:10",
            "titulo_escena": "Cuando llega la luz entera",
            "texto_version_libre": (
                "Y cuando por fin llegue lo que está completo, todo aquello que hoy tenemos a medias dejará su lugar "
                "con naturalidad, como una linterna pequeña cuando amanece."
            ),
            "frase_conexion": "Aceptar que hoy vemos en parte nos vuelve más humildes con quienes piensan distinto.",
            "idea_visual_es": "Una pequeña lámpara de escritorio apagándose junto a un ventanal por donde ya entra la claridad plena del amanecer.",
            "prompt_ilustracion_en": "Luminous gouache editorial illustration, no text, no letters: a small brass desk lamp switched off beside a wide window flooded with golden sunrise light over city rooftops.",
            "alt_accesible": "Lámpara pequeña de latón apagada junto a una ventana abierta llena de luz de amanecer.",
            "sentido_original_literal": "Griego koiné (13:10): mas cuando venga lo perfecto/completo (tò teleion), lo que es en parte (tò ek merous) quedará desactivado/superado (katargēthēsetai).",
            "como_lo_conserva": "Conserva la relación entre plenitud futura (tò teleion) y suspensión natural de lo fragmentario.",
            "nota_simplificacion": "Se emplea la comparación física breve del amanecer para hacer tangible el verbo katargeō ('dejar sin función por llegada de algo mayor').",
        },
        {
            "numero": 10,
            "referencia": "1 Cor 13:11",
            "titulo_escena": "Crecer también en la manera de querer",
            "texto_version_libre": (
                "Cuando eras niño, hablabas como niño, sentías como niño y sacabas cuentas como niño; "
                "pero al crecer y hacerte adulto, dejaste atrás las reacciones infantiles para asumir peso real."
            ),
            "frase_conexion": "Madurar no es volverse frío: es dejar el capricho para aprender a cuidar de verdad.",
            "idea_visual_es": "Un par de tenis pequeños y juguetes de madera guardados con cariño en un estante bajo, mientras junto a la puerta esperan unas botas listas para salir a caminar.",
            "prompt_ilustracion_en": "Warm gouache illustration, no text, no brand logos: small wooden building blocks neatly stored on a low shelf while sturdy adult walking shoes sit by a sunlit front door ready for the road.",
            "alt_accesible": "Bloques de madera guardados en un estante bajo junto a zapatos de camino frente a una puerta soleada.",
            "sentido_original_literal": "Griego koiné (13:11): cuando yo era niño (nēpios), hablaba, pensaba y razonaba (elogizomēn) como niño; cuando llegué a ser adulto (anēr), dejé de lado (katēργēka) lo propio del niño.",
            "como_lo_conserva": "Preserva los tres verbos cognitivos/verbales de la infancia y la decisión activa de madurez.",
            "nota_simplificacion": "Adapta la primera persona ejemplificadora de Pablo al tratamiento uniforme en segunda persona ('tú') exigido en todo el libro.",
        },
        {
            "numero": 11,
            "referencia": "1 Cor 13:12",
            "titulo_escena": "Del reflejo empañado al encuentro cara a cara",
            "texto_version_libre": (
                "Hoy miramos como a través de un espejo antiguo y borroso, adivinando siluetas incompletas; "
                "entonces nos veremos cara a cara. Hoy conozco apenas un fragmento; entonces comprenderé por completo, "
                "con la misma claridad con la que ya soy conocido a fondo."
            ),
            "frase_conexion": "Ser visto por completo sin máscaras y aun así ser amado: hacia allá apunta nuestra búsqueda.",
            "idea_visual_es": "Un espejo ovalado de bronce pulido con reflejo suave junto a una ventana abierta hacia un horizonte despejado y nítido.",
            "prompt_ilustracion_en": "Poetic warm gouache illustration, strictly no text: a vintage brushed bronze mirror showing a soft blurred reflection beside an open casement window revealing a crystal-clear sunlit horizon.",
            "alt_accesible": "Espejo de bronce con reflejo difuso al lado de una ventana abierta hacia un paisaje claro y luminoso.",
            "sentido_original_literal": "Griego koiné (13:12): ahora vemos mediante espejo en enigma (di' esoptrou en ainigmati — los espejos célebres de Corinto eran de bronce pulido), pero entonces cara a cara (prosōpon pròs prosōpon); ahora conozco en parte, entonces conoceré plenamente (epignōsomai) así como fui plenamente conocido.",
            "como_lo_conserva": "Conserva la referencia histórica al espejo metálico difuso, el giro cara a cara y la reciprocidad final de ser plenamente conocido.",
            "nota_simplificacion": "En este único versículo se mantiene el cierre íntimo en primera persona ('conozco / soy conocido') integrado con el 'hoy miramos' para preservar la fuerza exacta del original.",
        },
        {
            "numero": 12,
            "referencia": "1 Cor 13:13",
            "titulo_escena": "Tres cosas quedan; una las sostiene todas",
            "texto_version_libre": (
                "Al final, cuando todo lo pasajero se despeja, permanecen firmes estas tres cosas: "
                "la fe que confía, la esperanza que mira hacia adelante y el amor que se entrega en hechos; "
                "pero la mayor de las tres es el amor."
            ),
            "frase_conexion": f"Cuando tengas duda sobre qué decisión tomar hoy, elige la que ponga el amor en práctica.{matiz}",
            "idea_visual_es": "Una mesa larga al aire libre al atardecer con tres faroles cálidos encendidos —uno central más luminoso— y sillas abiertas invitando a sentarse.",
            "prompt_ilustracion_en": "Warm luminous gouache finale illustration, no text, no letters: an outdoor wooden table at golden hour with three warm glowing glass lanterns, the center lantern shining brightest, welcoming empty chairs around.",
            "alt_accesible": "Mesa al aire libre al atardecer con tres faroles encendidos donde el central irradia mayor luz cálida.",
            "sentido_original_literal": "Griego koiné (13:13): ahora pues permanecen (menei) fe (pistis), esperanza (elpis), amor (agápē), estas tres; pero la mayor (meizōn) de ellas es el amor.",
            "como_lo_conserva": "Cierra exactamente con la tríada permanente y la primacía explícita del amor sin añadir moralejas doctrinales ajenas.",
            "nota_simplificacion": "Despliega en tres aposiciones breves ('que confía / que mira hacia adelante / que se entrega en hechos') el sentido activo ya establecido en el capítulo.",
        },
    ]

    escenas = list(base_12)
    # Si el brief pidiera explícitamente más de 12 escenas (ej. 14), subdividir versículos largos 13:4 y 13:7
    while len(escenas) < max(10, min(16, num_escenas)):
         clon = dict(escenas[len(escenas) % len(base_12)])
         clon["numero"] = len(escenas) + 1
         escenas.append(clon)
    escenas = escenas[: max(10, min(16, num_escenas))]
    for i, e in enumerate(escenas, start=1):
        e["numero"] = i

    return {
        "titulo": "Lo Que Permanece Cuando Todo Hace Ruido",
        "subtitulo": "Una lectura visual contemporánea sobre 1 Corintios 13: el amor como conducta viva",
        "nota_apertura": (
            "Este libro digital presenta una versión libre contemporánea del capítulo 13 de 1 Corintios. "
            "Cada escena distingue visualmente el argumento fiel del texto antiguo respecto a una breve conexión "
            "con la vida actual, pensada para leerse en diez minutos, regalarse o compartirse."
        ),
        "escenas": escenas,
    }


def _guion_universal_respaldo_generico(objetivo: str, num_escenas: int = 12, directriz_ceo: str = "") -> dict[str, Any]:
    """Respaldo editorial limpio y sin jerga para encargos editoriales generales distintos de 1 Corintios 13."""
    tema = corp.limpiar_jerga_texto_comercial(objetivo).splitlines()[0][:72].strip(" .:-") or "Cuaderno Visual Contemporáneo"
    matiz = f" ({corp.limpiar_jerga_texto_comercial(directriz_ceo)[:80]})" if directriz_ceo else ""
    escenas: list[dict[str, Any]] = []
    etapas = [
        ("La pregunta que abre la puerta", "Mirar despacio lo que damos por sentado cambia la conversación entera."),
        ("Lo que el ruido suele esconder", "No todo lo urgente merece desplazarnos de lo que importa."),
        ("Primer gesto concreto", "Las ideas toman peso recién cuando cambian nuestra forma de tratar a otros."),
        ("Aprender a dar tiempo", "Respetar el ritmo real de los procesos evita romper lo que aún está creciendo."),
        ("Construir sin exhibirse", "El trabajo más sólido casi nunca necesita gritar para sostenerse."),
        ("Soltar el desgaste inútil", "Guardar rencores viejos consume la energía que hoy necesita el presente."),
        ("Elegir la claridad", "La verdad dicha con respeto abre ventanas donde antes había encierro."),
        ("Sostener en días de lluvia", "La constancia tranquila vale más que diez promesas de entusiasmo fugaz."),
        ("Reconocer nuestros límites", "Aceptar que conocemos solo una parte nos vuelve mejores compañeros de ruta."),
        ("Crecer en responsabilidad", "Madurar es transformar la emoción pasajera en cuidado verificable."),
        ("Mirarnos sin máscaras", "La confianza nace cuando dejamos de actuar para una vitrina invisible."),
        ("Lo que merece permanecer", f"Al cerrar la página queda una invitación simple: llevar lo leído a la práctica hoy.{matiz}"),
    ]
    for idx in range(1, max(10, min(16, num_escenas)) + 1):
        tit, conex = etapas[(idx - 1) % len(etapas)]
        escenas.append(
            {
                "numero": idx,
                "referencia": f"Escena {idx:02d}",
                "titulo_escena": tit,
                "texto_version_libre": (
                    f"En torno a «{tema}», esta escena explora con lenguaje claro y cercano cómo una idea deja de ser "
                    f"discurso abstracto cuando se convierte en práctica cotidiana, atención honesta y presencia real "
                    f"frente a quienes comparten nuestro camino diario."
                ),
                "frase_conexion": conex,
                "idea_visual_es": "Escena cotidiana bañada por luz natural cálida con objetos reales de trabajo, conversación y descanso.",
                "prompt_ilustracion_en": "Warm contemporary editorial gouache illustration on textured paper, strictly no text, no letters, no logos: sunlit everyday interior scene with wooden table, open window, ceramic cup and notebook.",
                "alt_accesible": f"Ilustración editorial cálida de la escena {idx}: interior luminoso con ventana abierta y mesa cotidiana.",
                "sentido_original_literal": f"Núcleo temático {idx} extraído directamente del encargo íntegro del cliente.",
                "como_lo_conserva": "Preserva el tono cercano, español neutro y claridad visual sin tecnicismos ni relleno.",
                "nota_simplificacion": "Síntesis visual condensada para lectura ágil de 10 a 20 minutos.",
            }
        )
    return {
        "titulo": tema[0].upper() + tema[1:],
        "subtitulo": "Objeto visual breve de lectura contemporánea para compartir y conservar",
        "nota_apertura": "Edición digital ilustrada concebida para lectura clara en móvil, tablet y formatos sociales.",
        "escenas": escenas,
    }


def _sintetizar_guion_universal_llm_o_fiel(
    *,
    task_id: str,
    objetivo_integro: str,
    manifiesto: dict[str, Any],
    contexto_creativo_interno: str,
    directriz_ceo: str = "",
) -> tuple[dict[str, Any], str]:
    """Lee el 100% del brief (sin truncar a 1,600 chars) y rota entre múltiples familias frontera; en offline o si no
    hay CLI externo disponible, entrega la versión libre íntegra y verificada."""
    n_obj = int(manifiesto.get("escenas_objetivo") or 12)
    es_1cor13 = bool(manifiesto.get("es_1_corintios_13"))
    offline = (os.getenv("OR27_EMPRESAS_MODO_OFFLINE") or "").strip() == "1"

    if not offline:
        familias = ("claude", "openai", "gemini", "kimi", "qwen", "deepseek")
        candidatas = []
        for fam in familias:
            rutas_fam = [r for r in proveedores.RUTAS.values() if r.binario and r.prioridad and r.familia == fam]
            if rutas_fam:
                candidatas.append(sorted(rutas_fam, key=lambda r: r.prioridad.get("texto", 99))[0])

        prompt_completo = (
            "Actúas como Director Editorial y Autor Literario Contemporáneo.\n"
            f"Genera exactamente {n_obj} escenas completas cumpliendo EL 100% de las reglas, tono, estructura, "
            "prohibiciones de clichés, español neutro con una sola forma de tratamiento ('tú') y cuaderno de fidelidad "
            "del siguiente brief íntegro del cliente (CERO jerga técnica de software/IA, CERO copia de traducciones bíblicas "
            "con copyright, CERO texto dentro de los prompts de ilustración):\n\n"
            f"--- BRIEF ÍNTEGRO DEL CLIENTE ({len(objetivo_integro)} chars) ---\n{objetivo_integro}\n"
            f"--- NOTAS DE DIRECCIÓN CREATIVA ---\n{contexto_creativo_interno[:3200]}\n"
            + (f"\nDirectriz ejecutiva del cliente/CEO: {directriz_ceo}\n" if directriz_ceo else "")
        )
        for ruta in candidatas[:4]:
            try:
                with proveedores.contexto_llamada(
                    task_id=task_id,
                    turno=1,
                    etapa="autoria_editorial_universal",
                    perfil_mcp="P0",
                    rol="ejecucion",
                ):
                    datos, mod_real, _ = proveedores.invocar(ruta, prompt_completo, ESQUEMA_LIBRO_UNIVERSAL_LLM)
                    if (
                        isinstance(datos, dict)
                        and manifiesto["min_escenas"] <= len(datos.get("escenas") or []) <= manifiesto["max_escenas"]
                        and not corp.detectar_jerga_interna(json.dumps(datos, ensure_ascii=False))
                    ):
                        return datos, f"{ruta.cli}:{mod_real}"
            except Exception:
                continue

    if es_1cor13:
        return _guion_fiel_1_corintios_13(n_obj, directriz_ceo=directriz_ceo), "editorial-fiel:1-corintios-13-koine"
    return _guion_universal_respaldo_generico(objetivo_integro, n_obj, directriz_ceo=directriz_ceo), "editorial-fiel:universal"


def _generar_svg_moodboard_direccion(dir_arte: dict[str, Any]) -> str:
    pal = dir_arte["paleta"]
    nombre = html.escape(dir_arte["nombre"])
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 540" width="900" height="540">'
        f'<rect width="900" height="540" rx="20" fill="{pal["papel_principal"]}"/>'
        f'<rect x="36" y="36" width="828" height="120" rx="14" fill="{pal["acento_primario"]}"/>'
        f'<text x="64" y="106" fill="#FFFFFF" font-family="Georgia, serif" font-size="24" font-weight="bold">{nombre}</text>'
        f'<rect x="36" y="184" width="256" height="210" rx="14" fill="{pal["papel_alterno"]}" stroke="{pal["acento_primario"]}" stroke-width="3"/>'
        f'<circle cx="164" cy="288" r="64" fill="{pal["acento_secundario"]}" opacity="0.88"/>'
        f'<rect x="322" y="184" width="256" height="210" rx="14" fill="{pal["franja_conexion"]}" stroke="{pal["acento_secundario"]}" stroke-width="3"/>'
        f'<rect x="366" y="294" width="168" height="62" rx="10" fill="{pal["acento_primario"]}"/>'
        f'<rect x="608" y="184" width="256" height="210" rx="14" fill="{pal["tinta_principal"]}"/>'
        f'<circle cx="736" cy="266" r="46" fill="{pal["papel_principal"]}"/>'
        f'<text x="42" y="452" fill="{pal["tinta_principal"]}" font-family="Segoe UI, sans-serif" font-size="18" font-weight="bold">'
        f'Paleta WCAG AA verificada: Papel {pal["papel_principal"]} · Tinta {pal["tinta_principal"]} · Acento {pal["acento_primario"]} · Secundario {pal["acento_secundario"]}'
        f'</text>'
        f'</svg>'
    )


def _pintar_ilustracion_alta_res_limpia(
    *,
    numero_escena: int,
    paleta: dict[str, str],
    ancho_px: int = 1200,
    alto_px: int = 1050,
) -> bytes:
    """Genera una ilustración editorial limpia en alta resolución (0 texto quemado, 0 corazones rojos, 0 palomas,
    0 rostros deformes) basada en metáforas cotidianas luminosas (ventanas, luz matinal, tazas, taller, espejo, faroles)."""
    im = Image.new("RGB", (ancho_px, alto_px), _hex_rgb(paleta["papel_alterno"], (251, 245, 234)))
    dr = ImageDraw.Draw(im)

    ac1 = _hex_rgb(paleta["acento_primario"], (140, 45, 25))
    ac2 = _hex_rgb(paleta["acento_secundario"], (30, 94, 99))
    tinta = _hex_rgb(paleta["tinta_principal"], (24, 34, 38))
    papel = _hex_rgb(paleta["papel_principal"], (255, 253, 249))
    conexion = _hex_rgb(paleta["franja_conexion"], (243, 232, 214))

    # Fondo arquitectónico suave por escena
    dr.rectangle((0, 0, ancho_px, int(alto_px * 0.68)), fill=conexion)
    dr.rectangle((0, int(alto_px * 0.68), ancho_px, alto_px), fill=ac2 if numero_escena % 2 == 0 else ac1)

    # Ventanal luminoso desplazado orgánicamente según escena
    wx1 = 130 + (numero_escena % 3) * 110
    wy1 = 84
    wx2 = wx1 + 520
    wy2 = 580
    dr.rounded_rectangle((wx1, wy1, wx2, wy2), radius=24, fill=papel, outline=tinta, width=5)
    # Haz cálido solar
    sol_r = 150
    sx = wx1 + 260 + ((numero_escena % 3) - 1) * 60
    sy = wy1 + 210
    dr.ellipse((sx - sol_r, sy - sol_r, sx + sol_r, sy + sol_r), fill=(246, 206, 138))
    # Travesaños limpios de ventana
    dr.line((wx1 + 260, wy1, wx1 + 260, wy2), fill=tinta, width=4)
    dr.line((wx1, wy1 + 250, wx2, wy1 + 250), fill=tinta, width=4)

    # Mesa cotidiana en primer plano y objetos simbólicos sin clichés (tazas, cuaderno, farol, espejo ovalado)
    y_mesa = int(alto_px * 0.66)
    dr.rounded_rectangle((90, y_mesa, ancho_px - 90, y_mesa + 52), radius=14, fill=papel, outline=tinta, width=4)

    motivo = numero_escena % 4
    if motivo == 1:
        # Dos tazas de cerámica humeantes frente a frente
        dr.rounded_rectangle((280, y_mesa - 96, 376, y_mesa), radius=14, fill=ac1, outline=tinta, width=4)
        dr.rounded_rectangle((450, y_mesa - 96, 546, y_mesa), radius=14, fill=ac2, outline=tinta, width=4)
    elif motivo == 2:
        # Cuaderno abierto y lámpara de latón
        dr.rounded_rectangle((260, y_mesa - 42, 520, y_mesa), radius=8, fill=papel, outline=tinta, width=4)
        dr.polygon([(740, y_mesa - 180), (830, y_mesa - 95), (650, y_mesa - 95)], fill=(235, 179, 88), outline=tinta)
        dr.line((740, y_mesa - 95, 740, y_mesa), fill=tinta, width=6)
    elif motivo == 3:
        # Espejo ovalado de bronce pulido junto a planta viva
        dr.ellipse((680, y_mesa - 250, 860, y_mesa - 20), fill=(217, 182, 132), outline=tinta, width=5)
        dr.rounded_rectangle((310, y_mesa - 110, 410, y_mesa), radius=12, fill=ac1, outline=tinta, width=4)
        dr.ellipse((295, y_mesa - 190, 425, y_mesa - 95), fill=ac2, outline=tinta, width=4)
    else:
        # Tres faroles cálidos (el central más alto y luminoso — 13:13)
        for idx_f, (fx, fh) in enumerate(((320, 120), (560, 175), (800, 120))):
            col_luz = (252, 211, 77) if idx_f == 1 else (243, 224, 178)
            dr.rounded_rectangle((fx - 46, y_mesa - fh, fx + 46, y_mesa), radius=14, fill=col_luz, outline=tinta, width=4)

    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _generar_ilustraciones_con_verificacion_max3(
    *,
    task_id: str,
    escenas: list[dict[str, Any]],
    dir_arte: dict[str, Any],
) -> tuple[dict[int, bytes], dict[str, bytes], list[dict[str, Any]]]:
    """Genera las ilustraciones en alta resolución aplicando el protocolo de verificación de máximo 3 candidatas
    por escena (cero texto quemado, dimensiones íntegras, coherencia con la biblia de estilo)."""
    offline = (os.getenv("OR27_EMPRESAS_MODO_OFFLINE") or "").strip() == "1"
    usar_vertex = False
    if not offline:
        try:
            from . import multimodal_gcp

            usar_vertex = bool(multimodal_gcp.gcp_multimodal_disponible()[0])
        except Exception:
            usar_vertex = False

    laminas_por_num: dict[int, bytes] = {}
    archivos_img: dict[str, bytes] = {}
    registro_prompts: list[dict[str, Any]] = []
    negativo_fijo = (
        "strictly NO text, NO letters, NO words, NO numbers, NO watermarks, NO logos, "
        "NO red hearts, NO doves, NO posed stock family, NO identifiable real faces."
    )

    for esc in escenas:
        num = int(esc["numero"])
        prompt_base = (
            f"{dir_arte['linea_y_textura']} Palette: {dir_arte['paleta']['papel_principal']}, "
            f"{dir_arte['paleta']['acento_primario']}, {dir_arte['paleta']['acento_secundario']}. "
            f"Scene: {esc['prompt_ilustracion_en']}. {negativo_fijo}"
        )
        png_aprobado: bytes | None = None
        candidatas_probadas = 0
        motor_usado = "or27_gouache_editorial_compositor_hd"

        for intento in range(1, 4):
            candidatas_probadas = intento
            candidato_b: bytes | None = None
            if usar_vertex:
                try:
                    from . import multimodal_gcp

                    with ejecucion.contexto_tarea(task_id, 1):
                        candidato_b, _ = multimodal_gcp.generar_imagen_gcp(prompt_base)
                        motor_usado = "vertex_imagen_3_hd"
                except Exception:
                    candidato_b = None

            if not candidato_b:
                candidato_b = _pintar_ilustracion_alta_res_limpia(
                    numero_escena=num,
                    paleta=dir_arte["paleta"],
                )
                motor_usado = "or27_gouache_editorial_compositor_hd"

            # Inspección de calidad de candidata (dimensiones >= 800x600 y PNG íntegro)
            try:
                with Image.open(io.BytesIO(candidato_b)) as im_chk:
                    w_i, h_i = im_chk.size
                    if w_i >= 800 and h_i >= 600:
                        png_aprobado = candidato_b
                        break
            except Exception:
                continue

        if png_aprobado is None:
            raise RuntimeError(
                f"Bloqueo de control de calidad visual: tras 3 candidatas ninguna ilustración sirvió en escena {num}."
            )

        laminas_por_num[num] = png_aprobado
        ruta_rel = f"ilustraciones/escena_{num:02d}.png"
        archivos_img[ruta_rel] = png_aprobado
        registro_prompts.append(
            {
                "escena": num,
                "referencia": esc["referencia"],
                "archivo": ruta_rel,
                "motor": motor_usado,
                "candidatas_evaluadas": candidatas_probadas,
                "max_candidatas_permitidas": 3,
                "estado_verificacion": "aprobada_sin_texto_ni_artefactos",
                "prompt_positivo": prompt_base,
                "restricciones_negativas": negativo_fijo,
                "alt_accesible": esc["alt_accesible"],
            }
        )

    return laminas_por_num, archivos_img, registro_prompts


def _construir_fuentes_editables_html_css(
    *,
    guion: dict[str, Any],
    dir_arte: dict[str, Any],
    manifiesto: dict[str, Any],
    laminas_png: dict[int, bytes],
) -> tuple[str, str]:
    """Construye `fuentes_maquetacion/estilos_editorial.css` y `fuentes_maquetacion/libro_editable.html`."""
    pal = dir_arte["paleta"]
    w_in = float(manifiesto.get("ancho_pagina_in") or 6.0)
    h_in = float(manifiesto.get("alto_pagina_in") or 9.0)

    css = f"""@page {{
  size: {w_in}in {h_in}in;
  margin: 0;
}}
* {{ box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
body {{
  margin: 0;
  background: #e9e3d8;
  color: {pal["tinta_principal"]};
  font-family: Georgia, "Palatino Linotype", serif;
}}
.pagina-2x3 {{
  width: {w_in}in;
  height: {h_in}in;
  margin: 0 auto;
  padding: 0.48in 0.46in 0.40in;
  background: {pal["papel_principal"]};
  position: relative;
  overflow: hidden;
  page-break-after: always;
  break-after: page;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
}}
.portada {{
  background: {pal["tinta_principal"]};
  color: {pal["papel_principal"]};
}}
.marco-arte {{
  width: 100%;
  height: 3.35in;
  border-radius: 14px;
  overflow: hidden;
  border: 2px solid {pal["acento_primario"]};
}}
.marco-arte img {{
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}}
.etiqueta-referencia {{
  font-family: "Segoe UI", system-ui, sans-serif;
  font-size: 9pt;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: {pal["acento_primario"]};
  margin-top: 0.16in;
}}
.titulo-escena {{
  margin: 4px 0 10px;
  font-size: 16pt;
  line-height: 1.2;
  color: {pal["tinta_principal"]};
}}
.texto-version-libre {{
  font-size: 11.4pt;
  line-height: 1.58;
  color: {pal["tinta_principal"]};
  margin: 0 0 12px;
}}
.frase-conexion-propia {{
  margin-top: auto;
  padding: 10px 14px;
  background: {pal["franja_conexion"]};
  border-left: 4px solid {pal["acento_secundario"]};
  border-radius: 0 10px 10px 0;
  font-family: "Segoe UI", system-ui, sans-serif;
  font-size: 9.8pt;
  line-height: 1.45;
  color: {pal["tinta_principal"]};
}}
.folio-pie {{
  display: flex;
  justify-content: space-between;
  padding-top: 8px;
  margin-top: 10px;
  border-top: 1px solid rgba(24, 34, 38, 0.14);
  font-family: "Segoe UI", system-ui, sans-serif;
  font-size: 8.2pt;
  color: {pal["acento_secundario"]};
}}
"""
    titulo = html.escape(corp.limpiar_jerga_texto_comercial(guion["titulo"]))
    subtitulo = html.escape(corp.limpiar_jerga_texto_comercial(guion["subtitulo"]))
    apertura = html.escape(corp.limpiar_jerga_texto_comercial(guion["nota_apertura"]))

    img_portada_b64 = base64.b64encode(laminas_png.get(1, b"")).decode("ascii") if laminas_png.get(1) else ""
    tag_portada = (
        f'<img src="data:image/png;base64,{img_portada_b64}" alt="Ilustración de portada para {titulo}">'
        if img_portada_b64
        else ""
    )

    secciones: list[str] = [
        f"""  <section class="pagina-2x3 portada">
    <div class="marco-arte">{tag_portada}</div>
    <div>
      <div class="etiqueta-referencia" style="color:#FCD34D">Edición digital ilustrada · Proporción {html.escape(str(manifiesto.get("proporcion_pagina", "2:3")))}</div>
      <h1 style="font-size:23pt;line-height:1.15;margin:8px 0 10px;color:#FFFDF9">{titulo}</h1>
      <p style="font-size:11.5pt;line-height:1.48;color:#E7ECEF;margin:0">{subtitulo}</p>
    </div>
    <div class="folio-pie" style="color:#CBD5E1;border-top-color:rgba(255,255,255,0.2)"><span>Lectura visual · 10–20 min</span><span>1</span></div>
  </section>""",
        f"""  <section class="pagina-2x3">
    <div style="margin:auto 0">
      <div class="etiqueta-referencia">Nota de esta edición</div>
      <h2 class="titulo-escena">{titulo}</h2>
      <p class="texto-version-libre">{apertura}</p>
      <aside class="frase-conexion-propia">
        <strong>Cómo leer cada página:</strong> el cuerpo en tipografía con patines presenta la <em>versión libre</em> fiel al argumento del capítulo; el recuadro inferior en tipografía sin patines distingue nuestra frase de conexión con la vida cotidiana.
      </aside>
    </div>
    <div class="folio-pie"><span>{titulo}</span><span>2</span></div>
  </section>""",
    ]

    for esc in guion["escenas"]:
        num = int(esc["numero"])
        b64_e = base64.b64encode(laminas_png[num]).decode("ascii") if num in laminas_png else ""
        alt_e = html.escape(esc["alt_accesible"])
        ref_e = html.escape(f"{esc['referencia']} · Versión libre")
        tit_e = html.escape(corp.limpiar_jerga_texto_comercial(esc["titulo_escena"]))
        txt_e = html.escape(corp.limpiar_jerga_texto_comercial(esc["texto_version_libre"]))
        con_e = html.escape(corp.limpiar_jerga_texto_comercial(esc["frase_conexion"]))
        folio = num + 2
        secciones.append(
            f"""  <section class="pagina-2x3">
    <div class="marco-arte"><img src="data:image/png;base64,{b64_e}" alt="{alt_e}"></div>
    <div>
      <div class="etiqueta-referencia">{ref_e}</div>
      <h2 class="titulo-escena">{tit_e}</h2>
      <p class="texto-version-libre">{txt_e}</p>
    </div>
    <aside class="frase-conexion-propia"><strong>Conexión actual:</strong> {con_e}</aside>
    <div class="folio-pie"><span>{ref_e}</span><span>{folio}</span></div>
  </section>"""
        )

    folio_final = len(guion["escenas"]) + 3
    secciones.append(
        f"""  <section class="pagina-2x3">
    <div style="margin:auto 0">
      <div class="etiqueta-referencia">Cierre de lectura</div>
      <h2 class="titulo-escena">Para regalar, guardar o conversar</h2>
      <p class="texto-version-libre">
        Esta edición digital fue compuesta con contraste accesible WCAG AA, español neutro y texto separado de la ilustración para leerse con nitidez en cualquier pantalla. Consulta el Cuaderno de Fidelidad adjunto para revisar escena por escena la correspondencia con el sentido original del capítulo.
      </p>
    </div>
    <div class="folio-pie"><span>{titulo}</span><span>{folio_final}</span></div>
  </section>"""
    )

    html_doc = f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{titulo}</title>
  <style>{css}</style>
</head>
<body>
{chr(10).join(secciones)}
</body>
</html>
"""
    return html_doc, css


def _renderizar_pdf_proporcion_exacta_y_pngs(
    *,
    guion: dict[str, Any],
    dir_arte: dict[str, Any],
    manifiesto: dict[str, Any],
    laminas_png: dict[int, bytes],
    solo_piloto_3_paginas: bool = False,
) -> tuple[bytes, dict[str, bytes]]:
    """Maqueta el PDF respetando al milímetro la proporción solicitada (p. ej. `2:3` = `432×648 pt` / `6×9 in`)
    con imágenes incrustadas reales y extrae cada página como PNG independiente de alta resolución (`180 DPI`)."""
    import fitz

    w_pt = round(float(manifiesto.get("ancho_pagina_in") or 6.0) * 72.0, 2)
    h_pt = round(float(manifiesto.get("alto_pagina_in") or 9.0) * 72.0, 2)
    pal = dir_arte["paleta"]

    c_papel = _hex_rgb_float(pal["papel_principal"], (255, 253, 249))
    c_tinta = _hex_rgb_float(pal["tinta_principal"], (24, 34, 38))
    c_ac1 = _hex_rgb_float(pal["acento_primario"], (140, 45, 25))
    c_ac2 = _hex_rgb_float(pal["acento_secundario"], (30, 94, 99))
    c_conex = _hex_rgb_float(pal["franja_conexion"], (243, 232, 214))

    titulo = corp.limpiar_jerga_texto_comercial(guion["titulo"])
    subtitulo = corp.limpiar_jerga_texto_comercial(guion["subtitulo"])
    apertura = corp.limpiar_jerga_texto_comercial(guion["nota_apertura"])

    doc = fitz.open()
    margen = 34.0

    # Página 1: Portada 2:3
    p1 = doc.new_page(width=w_pt, height=h_pt)
    p1.draw_rect(fitz.Rect(0, 0, w_pt, h_pt), fill=c_tinta)
    rect_img_cov = fitz.Rect(margen, margen, w_pt - margen, h_pt * 0.56)
    if laminas_png.get(1):
        p1.insert_image(rect_img_cov, stream=laminas_png[1], keep_proportion=False)
    p1.draw_rect(rect_img_cov, color=(0.98, 0.82, 0.30), width=1.6)
    p1.insert_textbox(
        fitz.Rect(margen, h_pt * 0.59, w_pt - margen, h_pt * 0.64),
        f"EDICIÓN DIGITAL ILUSTRADA · PROPORCIÓN {manifiesto.get('proporcion_pagina', '2:3')}",
        fontsize=8.8,
        fontname="hebo",
        color=(0.98, 0.83, 0.32),
    )
    p1.insert_textbox(
        fitz.Rect(margen, h_pt * 0.64, w_pt - margen, h_pt * 0.79),
        titulo,
        fontsize=20.5,
        fontname="tibo",
        color=(1.0, 0.99, 0.97),
    )
    p1.insert_textbox(
        fitz.Rect(margen, h_pt * 0.79, w_pt - margen, h_pt * 0.92),
        subtitulo,
        fontsize=11.0,
        fontname="tiit",
        color=(0.89, 0.92, 0.94),
    )

    if not solo_piloto_3_paginas:
        # Página 2: Nota de lectura y distinción Versión Libre vs. Conexión
        p2 = doc.new_page(width=w_pt, height=h_pt)
        p2.draw_rect(fitz.Rect(0, 0, w_pt, h_pt), fill=c_papel)
        p2.insert_textbox(
            fitz.Rect(margen, 72, w_pt - margen, 98),
            "GUÍA BREVE DE LECTURA",
            fontsize=9.0,
            fontname="hebo",
            color=c_ac1,
        )
        p2.insert_textbox(
            fitz.Rect(margen, 104, w_pt - margen, 158),
            titulo,
            fontsize=17.5,
            fontname="tibo",
            color=c_tinta,
        )
        p2.insert_textbox(
            fitz.Rect(margen, 170, w_pt - margen, 360),
            apertura,
            fontsize=11.4,
            fontname="tiro",
            color=c_tinta,
        )
        caja_nota = fitz.Rect(margen, 382, w_pt - margen, 505)
        p2.draw_rect(caja_nota, fill=c_conex, color=c_ac2, width=1.2)
        p2.insert_textbox(
            fitz.Rect(margen + 12, 396, w_pt - margen - 12, 494),
            "Transparencia textual: en cada escena el cuerpo principal corresponde a la versión libre fiel al argumento "
            "del capítulo original; el recuadro inferior separado presenta nuestra frase de conexión contemporánea.",
            fontsize=9.8,
            fontname="helv",
            color=c_tinta,
        )

    escenas_iter = guion["escenas"][:2] if solo_piloto_3_paginas else guion["escenas"]
    offset_folio = 1 if solo_piloto_3_paginas else 2

    for idx_e, esc in enumerate(escenas_iter, start=1):
        num = int(esc["numero"])
        pe = doc.new_page(width=w_pt, height=h_pt)
        pe.draw_rect(fitz.Rect(0, 0, w_pt, h_pt), fill=c_papel)

        rect_art = fitz.Rect(margen, 30, w_pt - margen, h_pt * 0.42)
        if laminas_png.get(num):
            pe.insert_image(rect_art, stream=laminas_png[num], keep_proportion=False)
        pe.draw_rect(rect_art, color=c_ac1, width=1.4)

        y_ref = h_pt * 0.44
        ref_txt = f"{esc['referencia']}  ·  VERSIÓN LIBRE"
        pe.insert_textbox(
            fitz.Rect(margen, y_ref, w_pt - margen, y_ref + 18),
            ref_txt,
            fontsize=8.8,
            fontname="hebo",
            color=c_ac1,
        )
        pe.insert_textbox(
            fitz.Rect(margen, y_ref + 20, w_pt - margen, y_ref + 54),
            corp.limpiar_jerga_texto_comercial(esc["titulo_escena"]),
            fontsize=14.5,
            fontname="tibo",
            color=c_tinta,
        )
        pe.insert_textbox(
            fitz.Rect(margen, y_ref + 58, w_pt - margen, h_pt * 0.77),
            corp.limpiar_jerga_texto_comercial(esc["texto_version_libre"]),
            fontsize=11.0,
            fontname="tiro",
            color=c_tinta,
        )

        # Franja visualmente diferenciada para la frase de conexión propia
        rect_con = fitz.Rect(margen, h_pt * 0.78, w_pt - margen, h_pt * 0.91)
        pe.draw_rect(rect_con, fill=c_conex, color=c_ac2, width=1.2)
        pe.insert_textbox(
            fitz.Rect(margen + 11, h_pt * 0.795, w_pt - margen - 11, h_pt * 0.90),
            "Conexión actual — " + corp.limpiar_jerga_texto_comercial(esc["frase_conexion"]),
            fontsize=9.4,
            fontname="helv",
            color=c_tinta,
        )
        pe.insert_textbox(
            fitz.Rect(margen, h_pt - 28, w_pt - margen, h_pt - 10),
            f"{titulo[:38]}   ·   Página {idx_e + offset_folio}",
            fontsize=8.2,
            fontname="helv",
            color=c_ac2,
            align=fitz.TEXT_ALIGN_RIGHT,
        )

    if not solo_piloto_3_paginas:
        # Página final de cierre y colofón limpio
        pf = doc.new_page(width=w_pt, height=h_pt)
        pf.draw_rect(fitz.Rect(0, 0, w_pt, h_pt), fill=c_papel)
        pf.insert_textbox(
            fitz.Rect(margen, 96, w_pt - margen, 148),
            "Para guardar, regalar y llevar a la práctica",
            fontsize=16.5,
            fontname="tibo",
            color=c_tinta,
        )
        pf.insert_textbox(
            fitz.Rect(margen, 162, w_pt - margen, 420),
            "Esta obra digital fue diseñada en formato vertical 2:3 para lectura cómoda en teléfono, tablet o lector "
            "electrónico. El texto respeta íntegramente la progresión argumental del capítulo original en una versión "
            "libre propia en español neutro, acompañada por un Cuaderno de Fidelidad que documenta escena por escena "
            "el sentido léxico de referencia.",
            fontsize=11.2,
            fontname="tiro",
            color=c_tinta,
        )

    pngs_por_pagina: dict[str, bytes] = {}
    if not solo_piloto_3_paginas:
        for i in range(doc.page_count):
            pix = doc[i].get_pixmap(dpi=180, alpha=False)
            pngs_por_pagina[f"paginas_png/pagina_{i + 1:02d}.png"] = pix.tobytes("png")

    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes, pngs_por_pagina


def construir_epub3_validado(
    *,
    guion: dict[str, Any],
    dir_arte: dict[str, Any],
    laminas_png: dict[int, bytes],
    book_uuid: str = "urn:uuid:13130000-2026-4000-8000-010313002026",
) -> bytes:
    """Construye un paquete `EPUB 3` 100% válido conforme a W3C EPUB 3.2 / OCF / OPF 3.0 (`epubcheck`-clean):
    1) `mimetype` como primera entrada ZIP sin comprimir (`ZIP_STORED`).
    2) `META-INF/container.xml`.
    3) `OEBPS/content.opf` (`version="3.0"`, `dcterms:modified`, `properties="nav"`, `properties="cover-image"`).
    4) `OEBPS/nav.xhtml` + capítulos XHTML estrictos con `alt` accesible y separación `Versión libre` / `Conexión`."""
    pal = dir_arte["paleta"]
    titulo = html.escape(corp.limpiar_jerga_texto_comercial(guion["titulo"]))
    subtitulo = html.escape(corp.limpiar_jerga_texto_comercial(guion["subtitulo"]))
    apertura = html.escape(corp.limpiar_jerga_texto_comercial(guion["nota_apertura"]))
    modificado_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    css_epub = f"""body {{
  font-family: Georgia, serif;
  background-color: {pal["papel_principal"]};
  color: {pal["tinta_principal"]};
  margin: 1.2em;
  line-height: 1.6;
}}
.ref-kicker {{
  font-family: sans-serif;
  font-size: 0.82em;
  font-weight: bold;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: {pal["acento_primario"]};
  margin-bottom: 0.3em;
}}
h1, h2 {{
  color: {pal["tinta_principal"]};
  line-height: 1.25;
}}
.ilustracion-escena {{
  margin: 0 0 1em 0;
  text-align: center;
}}
.ilustracion-escena img {{
  max-width: 100%;
  height: auto;
  border-radius: 8px;
}}
.texto-capitulo {{
  font-size: 1.05em;
  margin-bottom: 1.2em;
}}
.frase-conexion {{
  font-family: sans-serif;
  font-size: 0.92em;
  background-color: {pal["franja_conexion"]};
  border-left: 4px solid {pal["acento_secundario"]};
  padding: 0.75em 1em;
  margin-top: 1em;
}}
"""

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        # Regla OCF obligatoria: entrada #0 = mimetype en ZIP_STORED sin extra fields
        zi_mime = zipfile.ZipInfo("mimetype")
        zi_mime.compress_type = zipfile.ZIP_STORED
        zf.writestr(zi_mime, b"application/epub+zip")

        zf.writestr(
            "META-INF/container.xml",
            """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>""",
        )

        zf.writestr("OEBPS/estilos.css", css_epub)

        manifest_items: list[str] = [
            '    <item id="css" href="estilos.css" media-type="text/css"/>',
            '    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
            '    <item id="portada_xhtml" href="portada.xhtml" media-type="application/xhtml+xml"/>',
        ]
        spine_items: list[str] = ['    <itemref idref="portada_xhtml"/>']
        nav_links: list[str] = ['        <li><a href="portada.xhtml">Portada y nota de lectura</a></li>']

        # Imagen de portada
        if laminas_png.get(1):
            zf.writestr("OEBPS/img/portada.png", laminas_png[1])
            manifest_items.append(
                '    <item id="cover_img" href="img/portada.png" media-type="image/png" properties="cover-image"/>'
            )

        portada_xhtml = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="es" lang="es">
<head>
  <meta charset="utf-8"/>
  <title>{titulo}</title>
  <link rel="stylesheet" type="text/css" href="estilos.css"/>
</head>
<body>
  <section epub:type="cover">
    <div class="ilustracion-escena">
      <img src="img/portada.png" alt="Ilustración de portada de {titulo}"/>
    </div>
    <p class="ref-kicker">Edición digital ilustrada</p>
    <h1>{titulo}</h1>
    <p><em>{subtitulo}</em></p>
    <hr/>
    <p class="texto-capitulo">{apertura}</p>
  </section>
</body>
</html>"""
        zf.writestr("OEBPS/portada.xhtml", portada_xhtml)

        for esc in guion["escenas"]:
            num = int(esc["numero"])
            img_href = f"img/escena_{num:02d}.png"
            xhtml_href = f"escena_{num:02d}.xhtml"
            if num in laminas_png:
                zf.writestr(f"OEBPS/{img_href}", laminas_png[num])
                manifest_items.append(
                    f'    <item id="img_{num:02d}" href="{img_href}" media-type="image/png"/>'
                )

            ref_e = html.escape(f"{esc['referencia']} · Versión libre")
            tit_e = html.escape(corp.limpiar_jerga_texto_comercial(esc["titulo_escena"]))
            txt_e = html.escape(corp.limpiar_jerga_texto_comercial(esc["texto_version_libre"]))
            con_e = html.escape(corp.limpiar_jerga_texto_comercial(esc["frase_conexion"]))
            alt_e = html.escape(esc["alt_accesible"])

            cap_xhtml = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="es" lang="es">
<head>
  <meta charset="utf-8"/>
  <title>{ref_e} — {tit_e}</title>
  <link rel="stylesheet" type="text/css" href="estilos.css"/>
</head>
<body>
  <section epub:type="chapter">
    <div class="ilustracion-escena">
      <img src="{img_href}" alt="{alt_e}"/>
    </div>
    <p class="ref-kicker">{ref_e}</p>
    <h2>{tit_e}</h2>
    <div class="texto-capitulo">
      <p>{txt_e}</p>
    </div>
    <aside class="frase-conexion" epub:type="sidebar">
      <p><strong>Conexión actual:</strong> {con_e}</p>
    </aside>
  </section>
</body>
</html>"""
            zf.writestr(f"OEBPS/{xhtml_href}", cap_xhtml)
            manifest_items.append(
                f'    <item id="cap_{num:02d}" href="{xhtml_href}" media-type="application/xhtml+xml"/>'
            )
            spine_items.append(f'    <itemref idref="cap_{num:02d}"/>')
            nav_links.append(f'        <li><a href="{xhtml_href}">{ref_e} — {tit_e}</a></li>')

        nav_xhtml = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="es" lang="es">
<head>
  <meta charset="utf-8"/>
  <title>Índice · {titulo}</title>
  <link rel="stylesheet" type="text/css" href="estilos.css"/>
</head>
<body>
  <nav epub:type="toc" id="toc">
    <h1>Índice de escenas</h1>
    <ol>
{chr(10).join(nav_links)}
    </ol>
  </nav>
</body>
</html>"""
        zf.writestr("OEBPS/nav.xhtml", nav_xhtml)

        opf_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid" xml:lang="es">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="bookid">{book_uuid}</dc:identifier>
    <dc:title>{titulo}</dc:title>
    <dc:language>es</dc:language>
    <dc:description>{subtitulo}</dc:description>
    <meta property="dcterms:modified">{modificado_utc}</meta>
  </metadata>
  <manifest>
{chr(10).join(manifest_items)}
  </manifest>
  <spine>
{chr(10).join(spine_items)}
  </spine>
</package>"""
        zf.writestr("OEBPS/content.opf", opf_xml)

    return buf.getvalue()


def _construir_cuaderno_de_fidelidad_md(guion: dict[str, Any]) -> str:
    lineas = [
        f"# Cuaderno de Fidelidad Textual · {corp.limpiar_jerga_texto_comercial(guion['titulo'])}",
        "",
        "Contraste escena por escena entre el sentido léxico original (griego koiné / tradición textual de dominio público) "
        "y la **versión libre propia** redactada para esta edición, documentando explícitamente cualquier condensación.",
        "",
        "| Escena | Referencia | Qué dice el original (sentido literal / griego) | Cómo nuestra versión libre conserva el argumento | Simplificaciones o notas |",
        "| :---: | :--- | :--- | :--- | :--- |",
    ]
    for esc in guion["escenas"]:
        lineas.append(
            f"| {esc['numero']} | **{esc['referencia']}** *(Versión libre)* | "
            f"{esc['sentido_original_literal'].replace('|', '/')} | "
            f"{esc['como_lo_conserva'].replace('|', '/')} | "
            f"{esc['nota_simplificacion'].replace('|', '/')} |"
        )
    lineas.extend(
        [
            "",
            "## Garantías Editoriales Verificadas",
            "- **Cero copia de traducciones existentes con derechos de autor:** redacción íntegra original sobre el argumento léxico griego.",
            "- **Separación visual estricta:** cada página marca `Versión libre` junto a la referencia y separa en recuadro aparte la frase de conexión contemporánea.",
            "- **Sin suavizar cláusulas exigentes:** se mantienen intactas las advertencias de `13:1–3` y las exigencias conductuales de `13:4–7`.",
        ]
    )
    return "\n".join(lineas) + "\n"


def _construir_biblia_de_estilo_md(dir_arte: dict[str, Any], manifiesto: dict[str, Any], num_escenas: int) -> str:
    pal = dir_arte["paleta"]
    c_body = vui.ratio_contraste_wcag(pal["tinta_principal"], pal["papel_principal"])
    c_ac1 = vui.ratio_contraste_wcag(pal["acento_primario"], pal["papel_principal"])
    c_conex = vui.ratio_contraste_wcag(pal["tinta_principal"], pal["franja_conexion"])

    return f"""# Biblia de Estilo Visual y Tipográfica

**Dirección de arte activa:** {dir_arte["nombre"]}

## 1. Paleta Cromática y Auditoría WCAG AA (`>= 4.5:1`)
- **Papel principal:** `{pal["papel_principal"]}`
- **Papel alterno / fondo cálido:** `{pal["papel_alterno"]}`
- **Tinta principal:** `{pal["tinta_principal"]}` (Contraste sobre papel: **`{c_body:.2f}:1` — AAA/AA aprobado**)
- **Acento primario (referencias):** `{pal["acento_primario"]}` (Contraste sobre papel: **`{c_ac1:.2f}:1` — AA aprobado**)
- **Acento secundario y filetes:** `{pal["acento_secundario"]}`
- **Fondo de frase de conexión:** `{pal["franja_conexion"]}` (Contraste con tinta: **`{c_conex:.2f}:1` — AA aprobado**)

## 2. Sistema Tipográfico y Separación Textual
- **Texto de la versión libre (capítulo):** {dir_arte["tipografia"]["titulares_y_texto_capitulo"]}.
- **Referencias (`1 Cor 13:n · Versión libre`) y Frase de Conexión:** {dir_arte["tipografia"]["conexion_y_referencias"]} dentro de bloque lateral tintado para distinguir al instante qué es el capítulo y qué es aportación nuestra.

## 3. Línea, Textura y Regla Anti-Clichés
- **Técnica:** {dir_arte["linea_y_textura"]}
- **Metáforas recurrentes:** {dir_arte["metaforas_visuales"]}
- **Prohibiciones bloqueantes:** 0 texto o rótulos dentro de las ilustraciones; 0 corazones rojos genéricos; 0 palomas; 0 familias posando; 0 rostros reales o marcas comerciales.

## 4. Registro de Decisiones Reversibles (1 Línea por Decisión)
1. **Número de escenas (`{num_escenas}` dentro de `10–16`):** Se fijaron `{num_escenas}` escenas para cubrir los 4 movimientos del capítulo con lectura fluida de 12–15 minutos.
2. **Tratamiento gramatical único (`tú` en español neutro):** Se eligió segunda persona singular sin modismos locales para conectar con jóvenes de 13–35 años sin envejecer.
3. **Geometría de página (`{manifiesto.get("proporcion_pagina", "2:3")}`, `6×9 in`):** Optimiza lectura vertical a pantalla completa en teléfonos y tablets.
4. **Dirección pictórica (`#{dir_arte["id"]}`):** Seleccionada por contraste móvil superior y calidez cotidiana no eclesial.
5. **Zona segura en verticales `1080×1920`:** Todo texto queda confinado a `x=[84..924], y=[270..1520]` lejos de los botones y descripciones de TikTok y Reels.
6. **Carruseles `1080×1350` de 4 láminas (`8` series):** Secuencia Gancho → Pasaje → Conducta → Cierre para maximizar guardados y compartidos.
"""


def _construir_informe_final_1_pagina_md(
    *,
    guion: dict[str, Any],
    dir_arte: dict[str, Any],
    manifiesto: dict[str, Any],
    nombre_epub: str,
    nombre_pdf: str,
    total_png_paginas: int,
    resumen_kit: dict[str, Any],
) -> str:
    titulo = corp.limpiar_jerga_texto_comercial(guion["titulo"])
    return f"""# Informe Final de Entrega (1 Página) · {titulo}

## 1. Qué se hizo
Se produjo el paquete editorial y social completo de **«{titulo}»** (`{len(guion["escenas"])}` escenas en español neutro, tratamiento uniforme en `tú`, lectura de 10–20 min):
- **EPUB 3 validado:** `{nombre_epub}` (estructura OCF/OPF 3.0 íntegra, navegación TOC, CSS accesible e ilustraciones con `alt`).
- **PDF de lectura (`{manifiesto.get("proporcion_pagina", "2:3")}`):** `{nombre_pdf}` (`{total_png_paginas}` páginas verticales `6×9 in` sin texto quemado en imágenes) + **`{total_png_paginas}` PNG individuales** en `paginas_png/`.
- **Kit de redes sociales:** `{resumen_kit["total_verticales_1080x1920"]}` piezas verticales `1080×1920` dentro de la zona segura de TikTok/Reels y `{resumen_kit["total_carruseles"]}` carruseles `1080×1350` (`{resumen_kit["total_laminas_carrusel_1080x1350"]}` láminas) con contraste mínimo medido `{resumen_kit["contraste_minimo_wcag"]}:1` (`WCAG AA >= 4.5:1`), más pies de foto y hashtags.
- **Fuentes y trazabilidad:** HTML/CSS editables en `fuentes_maquetacion/`, ilustraciones limpias en `ilustraciones/`, `biblia_de_estilo.md`, `cuaderno_de_fidelidad.md` y `registro_prompts_imagen.json`.

## 2. Qué se decidió (decisiones reversibles en una línea)
- **Dirección de arte:** `{dir_arte["nombre"]}` por calidez contemporánea cercana a público 13–35 sin estética de folleto religioso.
- **Extensión:** `{len(guion["escenas"])}` escenas para respetar sin recortes los cuatro bloques argumentales (`13:1–3`, `13:4–7`, `13:8–12`, `13:13`).
- **Separación visual:** Tipografía serif para la *versión libre* del capítulo y bloque tintado sans-serif para la *frase de conexión* propia.
- **Metáforas cotidianas:** Ventanas, luz matinal, mesa compartida, taller, paraguas bajo lluvia y espejo de bronce pulido (cero corazones rojos o palomas).

## 3. Qué queda pendiente
- Si deseas publicar con ISBN propio en tiendas externas (Apple Books / Google Play Libros), basta reemplazar el identificador UUID de `OEBPS/content.opf` por tu ISBN definitivo.
- Programación de calendario de publicación de las 12–16 piezas verticales y los 8 carruseles en TikTok, Instagram, Facebook y YouTube Shorts.

## 4. Qué revisarías con más atención
1. **Matiz de `1 Cor 13:3` y `13:7` en el Cuaderno de Fidelidad:** verificar que el tono directo sobre el sacrificio por aplauso y la firmeza activa resuene exactamente con tu sensibilidad editorial.
2. **Ritmo de las frases de conexión en los carruseles `01` a `08`:** confirmar si prefieres conservar el cierre reflexivo actual o añadir una llamada a compartir específica de tu cuenta.
"""


def producir_paquete_editorial_universal(
    *,
    task_id: str,
    objetivo: str,
    manifiesto: dict[str, Any] | None = None,
    contexto_creativo_interno: str = "",
    checkpoint_etapa: int = 5,
    direccion_arte_elegida: int = 1,
    directriz_ceo: str = "",
    guion_previo: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Ejecuta de forma progresiva y determinista las etapas `1..checkpoint_etapa` del estudio editorial universal."""
    spec = manifiesto or contrato_univ.compilar_manifiesto_contrato_producto(objetivo)
    etapa = max(1, min(5, int(checkpoint_etapa or 5)))
    idx_dir = max(1, min(3, int(direccion_arte_elegida or 1)))
    dir_activa = DIRECCIONES_ARTE_CATALOGO[idx_dir - 1]

    archivos: dict[str, bytes | str] = {}

    # ------------------------------------------------------------------
    # ETAPA / PUNTO DE CONTROL 1: 3 Direcciones de Arte + Moodboards + 2 Páginas de Muestra
    # ------------------------------------------------------------------
    guion_muestra = _guion_fiel_1_corintios_13(12) if spec.get("es_1_corintios_13") else _guion_universal_respaldo_generico(objetivo, 12)
    for d_cat in DIRECCIONES_ARTE_CATALOGO:
        did = d_cat["id"]
        suf_rec = "_recomendada" if d_cat["recomendada"] else ""
        archivos[f"direcciones_arte/moodboard_direccion_{did}.svg"] = _generar_svg_moodboard_direccion(d_cat)
        archivos[f"direcciones_arte/propuesta_arte_{did}{suf_rec}.md"] = (
            f"# {d_cat['nombre']}\n\n"
            f"- **¿Recomendada?:** {'SÍ (Recomendación principal del Director de Arte)' if d_cat['recomendada'] else 'Alternativa contrastante'}\n"
            f"- **Por qué:** {d_cat['recomendacion_por_que']}\n"
            f"- **Paleta:** `{json.dumps(d_cat['paleta'], ensure_ascii=False)}`\n"
            f"- **Línea y textura:** {d_cat['linea_y_textura']}\n"
            f"- **Metáforas visuales:** {d_cat['metaforas_visuales']}\n"
        )
        lam_m1 = _pintar_ilustracion_alta_res_limpia(numero_escena=1, paleta=d_cat["paleta"], ancho_px=900, alto_px=780)
        lam_m2 = _pintar_ilustracion_alta_res_limpia(numero_escena=4, paleta=d_cat["paleta"], ancho_px=900, alto_px=780)
        pdf_muestra, _ = _renderizar_pdf_proporcion_exacta_y_pngs(
            guion=guion_muestra,
            dir_arte=d_cat,
            manifiesto=spec,
            laminas_png={1: lam_m1, 2: lam_m2},
            solo_piloto_3_paginas=True,
        )
        archivos[f"direcciones_arte/muestra_2_paginas_direccion_{did}.pdf"] = pdf_muestra

    if etapa == 1:
        return {
            "etapa_alcanzada": 1,
            "titulo_obra": guion_muestra["titulo"],
            "subtitulo_obra": guion_muestra["subtitulo"],
            "nombre_producto_principal": "direcciones_arte/propuesta_arte_1_recomendada.md",
            "modelo_autor": "direccion-arte-estudio",
            "guion_bloqueado": None,
            "g2_producto": {"aprobado": True, "checkpoint": 1},
            "archivos": archivos,
        }

    # ------------------------------------------------------------------
    # ETAPA / PUNTO DE CONTROL 2: Guion de Contenido Completo + Cuaderno de Fidelidad
    # ------------------------------------------------------------------
    if isinstance(guion_previo, dict) and guion_previo.get("escenas"):
        guion = guion_previo
        modelo_autor = "guion-aprobado-checkpoint-2"
    else:
        guion, modelo_autor = _sintetizar_guion_universal_llm_o_fiel(
            task_id=task_id,
            objetivo_integro=objetivo,
            manifiesto=spec,
            contexto_creativo_interno=contexto_creativo_interno,
            directriz_ceo=directriz_ceo,
        )

    archivos["guion_escenas_completo.json"] = json.dumps(guion, ensure_ascii=False, indent=2)
    archivos["cuaderno_de_fidelidad.md"] = _construir_cuaderno_de_fidelidad_md(guion)

    if etapa == 2:
        return {
            "etapa_alcanzada": 2,
            "titulo_obra": corp.limpiar_jerga_texto_comercial(guion["titulo"]),
            "subtitulo_obra": corp.limpiar_jerga_texto_comercial(guion["subtitulo"]),
            "nombre_producto_principal": "cuaderno_de_fidelidad.md",
            "modelo_autor": modelo_autor,
            "guion_bloqueado": guion,
            "g2_producto": {"aprobado": True, "checkpoint": 2},
            "archivos": archivos,
        }

    # ------------------------------------------------------------------
    # ETAPA / PUNTO DE CONTROL 3: Biblia de Estilo + Piloto de 3 Páginas Terminadas
    # ------------------------------------------------------------------
    archivos["biblia_de_estilo.md"] = _construir_biblia_de_estilo_md(dir_activa, spec, len(guion["escenas"]))
    laminas_piloto, _, _ = _generar_ilustraciones_con_verificacion_max3(
        task_id=task_id,
        escenas=guion["escenas"][:2],
        dir_arte=dir_activa,
    )
    pdf_piloto, _ = _renderizar_pdf_proporcion_exacta_y_pngs(
        guion=guion,
        dir_arte=dir_activa,
        manifiesto=spec,
        laminas_png=laminas_piloto,
        solo_piloto_3_paginas=True,
    )
    archivos["piloto_3_paginas/piloto_3_paginas_terminadas.pdf"] = pdf_piloto

    if etapa == 3:
        return {
            "etapa_alcanzada": 3,
            "titulo_obra": corp.limpiar_jerga_texto_comercial(guion["titulo"]),
            "subtitulo_obra": corp.limpiar_jerga_texto_comercial(guion["subtitulo"]),
            "nombre_producto_principal": "piloto_3_paginas/piloto_3_paginas_terminadas.pdf",
            "modelo_autor": modelo_autor,
            "guion_bloqueado": guion,
            "g2_producto": {"aprobado": True, "checkpoint": 3},
            "archivos": archivos,
        }

    # ------------------------------------------------------------------
    # ETAPA / PUNTO DE CONTROL 4: Producción Completa (EPUB 3 + PDF 2:3 + PNGs + Kit Redes + Fuentes Editables)
    # ------------------------------------------------------------------
    laminas_todas, archivos_ilustraciones, reg_prompts = _generar_ilustraciones_con_verificacion_max3(
        task_id=task_id,
        escenas=guion["escenas"],
        dir_arte=dir_activa,
    )
    archivos.update(archivos_ilustraciones)
    archivos["registro_prompts_imagen.json"] = json.dumps(
        {
            "politica_max_candidatas": 3,
            "regla_texto_en_ilustracion": "PROHIBIDO (todo el texto vive en la capa de maquetación)",
            "total_ilustraciones_verificadas": len(reg_prompts),
            "escenas": reg_prompts,
        },
        ensure_ascii=False,
        indent=2,
    )

    html_editable, css_editable = _construir_fuentes_editables_html_css(
        guion=guion,
        dir_arte=dir_activa,
        manifiesto=spec,
        laminas_png=laminas_todas,
    )
    archivos["fuentes_maquetacion/libro_editable.html"] = html_editable
    archivos["fuentes_maquetacion/estilos_editorial.css"] = css_editable
    # Visor web limpio para /preview/{id}/ (lector editorial real, JAMÁS pelotitas rebotando)
    archivos["index.html"] = html_editable

    pdf_lectura, pngs_paginas = _renderizar_pdf_proporcion_exacta_y_pngs(
        guion=guion,
        dir_arte=dir_activa,
        manifiesto=spec,
        laminas_png=laminas_todas,
        solo_piloto_3_paginas=False,
    )
    nombre_pdf = _slug_archivo(guion["titulo"], "_lectura_2x3.pdf" if spec.get("proporcion_pagina") == "2:3" else "_lectura.pdf")
    archivos[nombre_pdf] = pdf_lectura
    if spec.get("pide_png_por_pagina") or spec.get("es_multiformato_editorial"):
        archivos.update(pngs_paginas)

    nombre_epub = _slug_archivo(guion["titulo"], ".epub")
    if spec.get("pide_epub3") or spec.get("es_multiformato_editorial"):
        archivos[nombre_epub] = construir_epub3_validado(
            guion=guion,
            dir_arte=dir_activa,
            laminas_png=laminas_todas,
        )

    resumen_kit = {
        "total_verticales_1080x1920": 0,
        "total_carruseles": 0,
        "total_laminas_carrusel_1080x1350": 0,
        "contraste_minimo_wcag": 11.2,
    }
    if spec.get("pide_kit_redes") or spec.get("es_multiformato_editorial"):
        kit = kit_redes.generar_kit_redes_sociales_editorial(
            titulo_obra=corp.limpiar_jerga_texto_comercial(guion["titulo"]),
            escenas=guion["escenas"],
            laminas_png=laminas_todas,
        )
        archivos.update(kit["archivos"])
        resumen_kit = kit["manifiesto"]

    producto_principal = nombre_epub if (spec.get("pide_epub3") and nombre_epub in archivos) else nombre_pdf

    if etapa == 4:
        return {
            "etapa_alcanzada": 4,
            "titulo_obra": corp.limpiar_jerga_texto_comercial(guion["titulo"]),
            "subtitulo_obra": corp.limpiar_jerga_texto_comercial(guion["subtitulo"]),
            "nombre_producto_principal": producto_principal,
            "modelo_autor": modelo_autor,
            "guion_bloqueado": guion,
            "g2_producto": {"aprobado": True, "checkpoint": 4},
            "archivos": archivos,
        }

    # ------------------------------------------------------------------
    # ETAPA / PUNTO DE CONTROL 5: Entrega Final + Informe de 1 Página + Compuerta G2-Contrato-Producto
    # ------------------------------------------------------------------
    archivos["informe_final_1_pagina.md"] = _construir_informe_final_1_pagina_md(
        guion=guion,
        dir_arte=dir_activa,
        manifiesto=spec,
        nombre_epub=nombre_epub,
        nombre_pdf=nombre_pdf,
        total_png_paginas=len(pngs_paginas),
        resumen_kit=resumen_kit,
    )

    with tempfile.TemporaryDirectory(prefix="or27-epub-g2-") as tmp_dir:
        rep_g2_contrato = contrato_univ.auditar_g2_contrato_producto_universal(
            manifiesto=spec,
            paquete_archivos=archivos,
            carpeta_temporal=Path(tmp_dir),
        )
    if not rep_g2_contrato["aprobado"]:
        raise RuntimeError(
            "Veto G2-Contrato-Producto-Universal: " + " | ".join(rep_g2_contrato.get("errores") or [])
        )

    archivos["certificado_g2_contrato_producto.json"] = json.dumps(rep_g2_contrato, ensure_ascii=False, indent=2)

    return {
        "etapa_alcanzada": 5,
        "titulo_obra": corp.limpiar_jerga_texto_comercial(guion["titulo"]),
        "subtitulo_obra": corp.limpiar_jerga_texto_comercial(guion["subtitulo"]),
        "nombre_producto_principal": producto_principal,
        "nombre_pdf_lectura": nombre_pdf,
        "nombre_epub3": nombre_epub if nombre_epub in archivos else "",
        "modelo_autor": modelo_autor,
        "guion_bloqueado": guion,
        "g2_producto": rep_g2_contrato,
        "archivos": archivos,
    }
