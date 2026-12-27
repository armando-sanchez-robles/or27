"""Motor Editorial y de Álbum Ilustrado Comercial Terminado para Empresas Gemelas (`#empresas`).

Garantiza que cuando el usuario solicita un cuento, libro ilustrado, fábula o guía en PDF a una Empresa Gemela:
1. Los artefactos internos del estudio (`Blue Sky`, `Story Spine`, `Mesa Braintrust`, `OpenUSD`) actúan únicamente como
   dirección creativa tras bambalinas y JAMÁS se imprimen ni filtran dentro del libro terminado.
2. Un autor literario frontera redacta el manuscrito íntegro página por página (título comercial propio, dedicatoria,
   8 capítulos narrativos ricos con diálogos y arco emocional completo, guía cálida para padres/educadores y sinopsis
   comercial de contraportada lista para Amazon KDP, Gumroad, Etsy o imprenta).
3. El departamento de Arte genera láminas ilustradas coherentes en estilo acuarela/gouache infantil usando Vertex AI
   Imagen (`or27-lab-2026`), con respaldo vectorial artístico `<svg>` cuando se ejecuta en modo offline/CI.
4. La maquetación produce un PDF cuadrado de estándar editorial comercial (`8.5in x 8.5in` / `215.9 x 215.9 mm`,
   12 páginas a sangre y márgenes seguros de impresión) mediante Chromium `page.pdf()` (con respaldo PyMuPDF `fitz`),
   auditado por la compuerta `G2-Producto` para verificar 0 jerga técnica en todas las páginas.
"""
from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import html
import json
import os
from pathlib import Path
import re
from typing import Any

from . import ejecucion, proveedores

PALABRAS_PROHIBIDAS_EN_PRODUCTO_FINAL: tuple[str, ...] = (
    "or27",
    "openusd",
    "braintrust",
    "compuerta g2",
    "g2-sec",
    "diseñame",
    "disename",
    "diseñáme",
    "encargo:",
    "propósito de la obra",
    "proposito de la obra",
    "sello editorial mesa",
    "frecuencia armónica",
    "frecuencia armonica",
    "sha256:",
    "capa v0.",
    "blue sky",
)

_PATRON_ENCARGO_LIBRO_RE = re.compile(
    r"\b(?:cuento|cuentos|libro\s+infantil|álbum\s+ilustrado|album\s+ilustrado|fábula|fabula|"
    r"historia\s+para\s+niñ[oa]s|relato\s+ilustrado|cuento\s+corto|ebook|libro\s+en\s+pdf|cuento\s+en\s+pdf)\b",
    re.I,
)

ESQUEMA_MANUSCRITO_EDITORIAL: dict[str, Any] = {
    "type": "object",
    "properties": {
        "titulo": {"type": "string"},
        "subtitulo": {"type": "string"},
        "coleccion_editorial": {"type": "string"},
        "edad_recomendada": {"type": "string"},
        "dedicatoria": {"type": "string"},
        "guia_visual_personajes_en": {"type": "string"},
        "prompt_portada_en": {"type": "string"},
        "capitulos": {
            "type": "array",
            "minItems": 8,
            "maxItems": 8,
            "items": {
                "type": "object",
                "properties": {
                    "numero": {"type": "integer"},
                    "titulo_capitulo": {"type": "string"},
                    "texto_literario": {"type": "string"},
                    "frase_destacada": {"type": "string"},
                    "prompt_ilustracion_en": {"type": "string"},
                    "color_fondo_hex": {"type": "string"},
                    "color_acento_hex": {"type": "string"},
                },
                "required": [
                    "numero",
                    "titulo_capitulo",
                    "texto_literario",
                    "frase_destacada",
                    "prompt_ilustracion_en",
                    "color_fondo_hex",
                    "color_acento_hex",
                ],
                "additionalProperties": False,
            },
        },
        "guia_familia_titulo": {"type": "string"},
        "guia_familia_intro": {"type": "string"},
        "preguntas_conversacion": {
            "type": "array",
            "minItems": 3,
            "maxItems": 4,
            "items": {"type": "string"},
        },
        "actividad_recuerdo": {"type": "string"},
        "sinopsis_contraportada": {"type": "string"},
    },
    "required": [
        "titulo",
        "subtitulo",
        "coleccion_editorial",
        "edad_recomendada",
        "dedicatoria",
        "guia_visual_personajes_en",
        "prompt_portada_en",
        "capitulos",
        "guia_familia_titulo",
        "guia_familia_intro",
        "preguntas_conversacion",
        "actividad_recuerdo",
        "sinopsis_contraportada",
    ],
    "additionalProperties": False,
}


def es_encargo_libro_o_cuento_terminado(objetivo: str) -> bool:
    return bool(_PATRON_ENCARGO_LIBRO_RE.search(objetivo or ""))


def slug_nombre_archivo_pdf(titulo: str) -> str:
    trans = str.maketrans("áéíóúÁÉÍÓÚñÑüÜ", "aeiouAEIOUnNuU")
    base = (titulo or "cuento_ilustrado").translate(trans).lower()
    limpio = re.sub(r"[^a-z0-9]+", "_", base).strip("_")[:48]
    return f"{limpio or 'cuento_ilustrado'}_listo_para_imprimir.pdf"


def _sanitizar_texto_comercial(texto: str) -> str:
    """Elimina cualquier rastro accidental de meta-lenguaje técnico si un modelo lo deslizara."""
    s = (texto or "").strip()
    for prohibida in ("OR27", "OpenUSD", "Braintrust", "Compuerta G2", "G2-Sec", "Blue Sky"):
        s = re.sub(re.escape(prohibida), "", s, flags=re.I)
    return re.sub(r"[ \t]{2,}", " ", s).strip()


def _manuscrito_tematico_respaldo(objetivo: str) -> dict[str, Any]:
    """Manuscrito literario temático parametrizado sobre el encargo real del usuario para modo offline/respaldo (U-5.3)."""
    limpio = re.sub(
        r"^(?:diseñame|disename|diseña|crea|escribe|haz|produce)\s+(?:un\s+|una\s+)?(?:cuento|libro|álbum|album|historia|fábula|fabula)"
        r"(?:\s+ilustrado)?(?:\s+en\s+pdf)?(?:\s+para\s+niñ[oa]s)?(?:\s+sobre\s+|\s+acerca\s+de\s+)?",
        "",
        _sanitizar_texto_comercial(objetivo),
        flags=re.I,
    ).strip(" .,:;")
    tema = (limpio.splitlines()[0][:64].strip() if limpio else "las maravillas del mundo natural")
    titulo_obra = f"El Faro de {tema[0].upper() + tema[1:]}"[:68]
    colores_fondo = ("#FFF9EE", "#F5F3FF", "#EFF6FF", "#FEFCE8", "#ECFDF5", "#FFF7ED", "#FDF2F8", "#F0FDFA")
    colores_acento = ("#B45309", "#5B21B6", "#1D4ED8", "#A16207", "#047857", "#C2410C", "#9D174D", "#0F766E")
    etapas = [
        ("Una pregunta junto a la ventana", "Toda gran aventura comienza cuando alguien se detiene a observar con curiosidad."),
        ("El cuaderno de los mapas pequeños", "Anotar lo que no entendemos todavía convierte el misterio en un camino."),
        ("El primer paso hacia afuera", "Salir a explorar exige escuchar con paciencia los ritmos que nos rodean."),
        ("Cuando el viento cambió de rumbo", "Los tropiezos enseñan pistas que nunca aparecen cuando todo sale a la primera."),
        ("Una pista escondida a simple vista", "Mirar de cerca revela conexiones sorprendentes entre las cosas más sencillas."),
        ("Dos pares de manos trabajan mejor", "Compartir una duda con un amigo multiplica las ideas y la alegría."),
        ("La gran prueba de ingenio y calma", "Respirar hondo permite encontrar equilibrio incluso en medio del movimiento."),
        ("Una historia nueva para contar en casa", "Lo que aprendemos con asombro ilumina el camino de quienes vienen detrás."),
    ]
    capitulos = []
    for idx, (tit_c, frase_c) in enumerate(etapas, start=1):
        capitulos.append(
            {
                "numero": idx,
                "titulo_capitulo": tit_c,
                "texto_literario": (
                    f"Aquella mañana luminosa, Clara abrió su libreta de tapas verdes decidida a comprender el secreto de {tema}. "
                    f"Con su lupa de latón en el bolsillo y botas listas para caminar, observó cada detalle con ojos atentos y preguntas nuevas.\n\n"
                    f"—Mira cómo todo guarda un ritmo propio cuando le damos tiempo —dijo sonriendo mientras trazaba un dibujo cuidadoso. "
                    f"Paso a paso, el misterio de {tema} dejó de parecer lejano y se transformó en un descubrimiento cálido para compartir."
                ),
                "frase_destacada": frase_c,
                "prompt_ilustracion_en": (
                    f"Warm hand-painted children's picture book watercolor and soft gouache, strictly no text, no letters: "
                    f"an 8-year-old curious girl named Clara in a green raincoat with a brass magnifying glass exploring {tema[:80]}, chapter {idx}."
                ),
                "color_fondo_hex": colores_fondo[idx - 1],
                "color_acento_hex": colores_acento[idx - 1],
            }
        )
    return {
        "titulo": titulo_obra,
        "subtitulo": f"Una aventura ilustrada sobre {tema}, la curiosidad y el cuidado mutuo",
        "coleccion_editorial": "Colección Lucérnaga de Papel · Álbum Ilustrado",
        "edad_recomendada": "Recomendado de 5 a 9 años · Ideal para lectura en familia",
        "dedicatoria": "Para todas las niñas y niños que hacen preguntas grandes frente a las maravillas cotidianas.",
        "guia_visual_personajes_en": (
            "An 8-year-old girl named Clara with braided dark hair, warm expressive eyes, wearing a sage green raincoat "
            "and carrying a small brass magnifying glass, hand-painted children's picture book watercolor and soft gouache, no text."
        ),
        "prompt_portada_en": (
            f"Children's picture book cover illustration in warm hand-painted watercolor and soft gouache, no text, no letters: "
            f"an 8-year-old girl in a sage green raincoat holding a glowing lantern while discovering {tema[:90]}."
        ),
        "capitulos": capitulos,
        "guia_familia_titulo": "Para conversar y explorar juntos después de leer",
        "guia_familia_intro": (
            f"Este álbum invita a conversar en familia sobre {tema} despertando la observación tranquila, la empatía y el asombro:"
        ),
        "preguntas_conversacion": [
            f"¿Qué fue lo que más te sorprendió o te dio curiosidad acerca de {tema} en esta historia?",
            "Si tuvieras una libreta de explorador como la de Clara, ¿qué tres cosas dibujarías hoy?",
            "¿A quién te gustaría contarle o enseñarle lo que descubrimos en este cuento?",
        ],
        "actividad_recuerdo": (
            f"Actividad en familia · Mi Bitácora de Descubrimientos: doblen dos hojas blancas por la mitad y dibujen juntos "
            f"su escena favorita sobre {tema}, anotando una pregunta nueva para investigar esta semana."
        ),
        "sinopsis_contraportada": (
            f"Clara guarda en su bolsillo una lupa de latón y una pregunta enorme sobre {tema}. A lo largo de ocho escenas llenas de luz, "
            "descubrirá que observar despacio y compartir el camino transforma cualquier duda en una aventura inolvidable."
        ),
    }


def _manuscrito_respaldo_literario(objetivo: str) -> dict[str, Any]:
    """Manuscrito literario íntegro y cálido para modo offline/CI (100 % libre de jerga técnica)."""
    obj_low = (objetivo or "").casefold()
    es_abuelo = "abuelo" in obj_low or "duelo" in obj_low or "muerte" in obj_low
    if not es_abuelo:
        return _manuscrito_tematico_respaldo(objetivo)
    titulo_obra = "El Martes de las Estrellas de Papel"
    subtitulo_obra = "Un cuento para descubrir que el amor verdadero sigue iluminando cada paso"
    return {
        "titulo": titulo_obra,
        "subtitulo": subtitulo_obra,
        "coleccion_editorial": "Colección Lucérnaga de Papel · Álbum Ilustrado",
        "edad_recomendada": "Recomendado de 5 a 9 años · Ideal para lectura en familia",
        "dedicatoria": "Para quienes llevan en el bolsillo una risa, una canción o un abrazo que el tiempo jamás puede borrar.",
        "guia_visual_personajes_en": (
            "A 7-year-old boy named Nico with curly chestnut hair, warm olive skin, wearing a mustard yellow knitted "
            "sweater and denim overalls; warm cozy wooden workshop memories with paper stars and a gentle golden lantern, "
            "hand-painted children's picture book watercolor and soft gouache style, warm textures, no text."
        ),
        "prompt_portada_en": (
            "Children's picture book cover illustration in warm hand-painted watercolor and soft gouache, no text, no letters: "
            "a 7-year-old boy with curly chestnut hair in a mustard sweater holding a glowing origami paper star on a wooden porch "
            "at twilight while warm golden fireflies rise toward a starry sky, tender heartwarming atmosphere."
        ),
        "capitulos": [
            {
                "numero": 1,
                "titulo_capitulo": "Los martes olían a madera y canela",
                "texto_literario": (
                    "Todos los días de la semana tenían un sonido distinto en la casa de Nico, pero los martes eran sus favoritos. "
                    "Los martes sonaban a la bicicleta antigua del abuelo Mateo frenando frente al portón y olían a viruta de madera recién cortada y a pan con canela.\n\n"
                    "En la mesa junto a la ventana del jardín, el abuelo abría su caja de hojalata azul. Adentro guardaba lápices cortos, "
                    "hilos de colores y cuadrados de papel dorado. «Cada cosa pequeña guarda una historia grande si la miras despacio», "
                    "decía el abuelo mientras doblaba una estrella de cinco puntas con sus manos grandes y pacientes."
                ),
                "frase_destacada": "Cada cosa pequeña guarda una historia grande si la miras despacio.",
                "prompt_ilustracion_en": "Warm watercolor children's book illustration, no text: an affectionate grandfather with silver glasses and a 7-year-old boy in a mustard sweater folding golden origami stars at a sunlit wooden table with a blue tin box and cinnamon bread.",
                "color_fondo_hex": "#FFF9EE",
                "color_acento_hex": "#B45309",
            },
            {
                "numero": 2,
                "titulo_capitulo": "La silla silenciosa junto al jardín",
                "texto_literario": (
                    "Un martes de otoño, la bicicleta no sonó frente al portón. Mamá se arrodilló junto a Nico, tomó sus manos con mucha ternura "
                    "y le explicó con palabras suaves que el cuerpo del abuelo Mateo se había cansado después de vivir tantos inviernos y primaveras, "
                    "y que había muerto en paz.\n\n"
                    "Nico miró la silla de madera junto a la ventana. Todo parecía demasiado quieto, como si alguien hubiera bajado el volumen del jardín. "
                    "En el pecho sintió un nudo redondo y pesado, parecido a una piedra fría que no sabía dónde acomodar."
                ),
                "frase_destacada": "Todo parecía demasiado quieto, como si alguien hubiera bajado el volumen del jardín.",
                "prompt_ilustracion_en": "Tender watercolor storybook illustration, no text: a mother gently hugging a 7-year-old boy in a mustard sweater inside a warm living room while golden autumn leaves drift past an empty wooden chair by the window.",
                "color_fondo_hex": "#F5F3FF",
                "color_acento_hex": "#5B21B6",
            },
            {
                "numero": 3,
                "titulo_capitulo": "El niño que quiso borrar un día",
                "texto_literario": (
                    "Esa noche, Nico tomó su crayón gris y caminó hacia el calendario colgado en su cuarto. Si los martes dolían tanto sin el abuelo, "
                    "pensó que lo mejor era tacharlos todos para saltar directo del lunes al miércoles.\n\n"
                    "Pero cuando estaba a punto de cubrir el primer recuadro, algo brilló sobre su repisa: era la caja de hojalata azul que mamá había dejado allí para él. "
                    "Nico dejó el crayón sobre la cama y levantó la tapa con cuidado, escuchando el suave clic metálico que tan bien conocía."
                ),
                "frase_destacada": "Adentro de la caja azul esperaba un pequeño clic que sonaba a abrazo.",
                "prompt_ilustracion_en": "Warm gouache and watercolor children's illustration, no text: a 7-year-old boy in his cozy bedroom at night holding a crayon near a wall calendar, turning toward a softly glowing blue tin box on his wooden shelf.",
                "color_fondo_hex": "#EFF6FF",
                "color_acento_hex": "#1D4ED8",
            },
            {
                "numero": 4,
                "titulo_capitulo": "El mapa de los dobleces imperfectos",
                "texto_literario": (
                    "Dentro de la caja había siete pliegos de papel dorado sin doblar y una estrella a medio terminar, con una esquina un poquito chueca "
                    "que Nico había doblado semanas atrás. Debajo había un dibujo del abuelo: un farolito rodeado de pequeñas huellas.\n\n"
                    "Nico tomó la estrella chueca entre sus dedos. Al tocar los pliegues, recordó de golpe la risa tibia del abuelo cuando le decía: "
                    "«Las estrellas chuecas son las que mejor encuentran caminos nuevos». Sin darse cuenta, una lágrima cayó sobre el papel y, al mismo tiempo, "
                    "una sonrisa pequeñita le calentó las mejillas."
                ),
                "frase_destacada": "Las estrellas chuecas son las que mejor encuentran caminos nuevos.",
                "prompt_ilustracion_en": "Heartwarming children's picture book watercolor, no text: close warm view of a young boy sitting on a rug examining golden origami paper sheets and a slightly crooked paper star beside a hand-drawn lantern sketch.",
                "color_fondo_hex": "#FEFCE8",
                "color_acento_hex": "#A16207",
            },
            {
                "numero": 5,
                "titulo_capitulo": "Las lágrimas también riegan semillas",
                "texto_literario": (
                    "Al día siguiente, Nico salió al jardín con su mamá. Junto al limonero seguía la maceta de barro donde el abuelo y él habían sembrado "
                    "bulbos de campanillas antes de que empezara el frío. Nico tenía miedo de que las flores ya nunca quisieran abrir.\n\n"
                    "—¿Está bien si todavía estoy triste, mamá? —preguntó bajito.\n"
                    "—Claro que está bien, mi amor —respondió ella abrazándolo—. Extrañar a alguien es la forma en que el corazón dice cuánto lo quiere. "
                    "La tristeza y la alegría pueden vivir juntas, igual que la lluvia y el sol cuidan la misma maceta."
                ),
                "frase_destacada": "Extrañar a alguien es la forma en que el corazón dice cuánto lo quiere.",
                "prompt_ilustracion_en": "Gentle sunlit watercolor storybook illustration, no text: a boy in a mustard sweater and his mother kneeling by a clay flower pot with tiny green sprouts under a lemon tree in a peaceful garden.",
                "color_fondo_hex": "#ECFDF5",
                "color_acento_hex": "#047857",
            },
            {
                "numero": 6,
                "titulo_capitulo": "Lo que las manos aprendieron juntas",
                "texto_literario": (
                    "Cuando llegó el siguiente martes, Nico no tachó el calendario. Se sentó en la mesa de la ventana, sacó un cuadrado dorado de la caja azul "
                    "e intentó hacer la estrella él solo. El primer pliegue le salió torcido y el segundo se deshizo.\n\n"
                    "Nico cerró los ojos un instante y respiró hondo. Recordó el ritmo tranquilo de las manos del abuelo: «primero el valle, luego la montaña, "
                    "después el abrazo al centro». Sus propios dedos recordaban el camino. Al abrir los ojos, sobre la mesa brillaba una estrella completa hecha por él."
                ),
                "frase_destacada": "Sus propias manos guardaban la música paciente que habían aprendido juntos.",
                "prompt_ilustracion_en": "Warm golden-hour watercolor children's illustration, no text: a 7-year-old boy proudly completing a bright golden origami star at a wooden table by a sunlit garden window, warm uplifting light.",
                "color_fondo_hex": "#FFF7ED",
                "color_acento_hex": "#C2410C",
            },
            {
                "numero": 7,
                "titulo_capitulo": "Una guirnalda para compartir",
                "texto_literario": (
                    "Esa tarde vino Lucía, su prima más pequeña, que también miraba la silla vacía sin saber qué decir. Nico corrió por la caja de hojalata azul "
                    "y puso dos papeles dorados sobre la mesa.\n\n"
                    "—Ven, Lucía. El abuelo Mateo me enseñó un secreto para hacer estrellas viajeras —le dijo con voz firme y dulce—. "
                    "Mientras les daba forma, Nico le contó la historia de cuando el abuelo intentó arreglar un timbre y terminó haciendo música para los pájaros. "
                    "Pronto, la cocina volvió a llenarse de carcajadas y olor a pan con canela."
                ),
                "frase_destacada": "Contar sus historias hacía que la casa volviera a llenarse de luz y canela.",
                "prompt_ilustracion_en": "Joyful tender watercolor storybook scene, no text: a 7-year-old boy teaching his younger cousin girl how to fold golden paper stars at a cozy kitchen table while warm afternoon light fills the room.",
                "color_fondo_hex": "#FDF2F8",
                "color_acento_hex": "#9D174D",
            },
            {
                "numero": 8,
                "titulo_capitulo": "El martes que volvió a brillar",
                "texto_literario": (
                    "Al anochecer, Nico colgó una pequeña guirnalda de estrellas de papel frente a la ventana del jardín. Afuera, en la maceta bajo el limonero, "
                    "la primera campanilla azul acababa de abrir sus pétalos hacia el cielo estrellado.\n\n"
                    "Nico comprendió entonces algo muy importante: el abuelo Mateo ya no llegaba en bicicleta, pero vivía en las historias que contaban en la mesa, "
                    "en la paciencia de sus manos al doblar papel y en el cariño con que cuidaba a los demás. Y así, cada martes volvió a ser un día lleno de vida."
                ),
                "frase_destacada": "Quien nos enseñó a mirar con amor camina con nosotros en cada nuevo descubrimiento.",
                "prompt_ilustracion_en": "Magical peaceful twilight watercolor children's book illustration, no text: a garland of golden origami stars hanging in a cozy window overlooking a blooming blue flower under a starry sky, a content boy looking out.",
                "color_fondo_hex": "#F0FDFA",
                "color_acento_hex": "#0F766E",
            },
        ],
        "guia_familia_titulo": "Para conversar y abrazar los recuerdos juntos",
        "guia_familia_intro": (
            "Cuando un niño despide a su abuelo o a un ser querido, necesita saber que todas sus emociones son válidas: "
            "la tristeza, las preguntas, el silencio y también las ganas de volver a jugar y reír. Estas preguntas pueden "
            "acompañar la lectura en un momento tranquilo:"
        ),
        "preguntas_conversacion": [
            "¿Cuál es tu recuerdo favorito o la cosa más divertida que aprendiste con tu abuelo o con alguien que extrañas mucho?",
            "Si pudieras guardar tres recuerdos especiales dentro de una cajita azul como la de Nico, ¿cuáles elegirías?",
            "¿Qué enseñanza o costumbre bonita de esa persona te gustaría seguir haciendo o enseñarle a alguien más?",
        ],
        "actividad_recuerdo": (
            "Actividad en familia · La Estrella de los Recuerdos: recorten juntos una estrella en papel o cartulina. "
            "En cada punta escriban o dibujen un recuerdo feliz, una palabra cariñosa, una comida favorita o una canción "
            "que les recuerde a su abuelo, y cuélguenla en un rincón luminoso de casa."
        ),
        "sinopsis_contraportada": (
            "Para Nico, los martes siempre olían a madera, pan con canela y estrellas de papel dobladas junto al abuelo Mateo. "
            "Cuando el abuelo muere, Nico siente que quiere borrar los martes del calendario... hasta que una cajita de hojalata azul "
            "le revela que todo lo aprendido con amor permanece vivo en nuestras manos y en nuestras historias.\n\n"
            "Un álbum ilustrado tierno, luminoso y profundamente humano, creado para acompañar a niñas, niños y familias "
            "a transitar el duelo con serenidad, esperanza y gratitud."
        ),
    }


def _redactar_manuscrito_llm(
    *,
    task_id: str,
    objetivo: str,
    contexto_creativo_interno: str,
) -> tuple[dict[str, Any], str]:
    """Invoca un escritor literario frontera para producir el libro comercial completo (o fallback offline en CI)."""
    if (os.getenv("OR27_EMPRESAS_MODO_OFFLINE") or "").strip() == "1":
        return _manuscrito_respaldo_literario(objetivo), "offline:manuscrito-editorial"

    orden_familias = ("claude", "openai", "gemini", "kimi", "qwen", "deepseek")
    candidatas = []
    for fam in orden_familias:
        rutas_fam = [
            r
            for r in proveedores.RUTAS.values()
            if r.binario and r.prioridad and r.familia == fam
        ]
        if rutas_fam:
            candidatas.append(sorted(rutas_fam, key=lambda r: r.prioridad.get("texto", 99))[0])

    prompt_editorial = (
        "Actúas como Autor Principal de Literatura Infantil y Director Editorial de un sello internacional de álbumes ilustrados.\n"
        "Tu misión es entregar un PRODUCTO EDITORIAL TERMINADO, LISTO PARA IMPRIMIRSE Y ENTREGARSE A UN NIÑO O VENDERSE EN LIBRERÍAS / AMAZON KDP.\n\n"
        "REGLAS EDITORIALES ESTRICTAS (OBLIGATORIAS):\n"
        "1. CERO META-TEXTO Y CERO JERGA TÉCNICA: El libro terminado JAMÁS debe mencionar sistemas, software, prompts, encargos, "
        "departamentos, actos técnicos, 'OR27', 'OpenUSD', 'Braintrust', 'Compuerta G2', ni repetir la frase 'Diseñame un cuento...'. "
        "Inventa un título literario memorable, poético y comercial propio.\n"
        "2. CALIDAD LITERARIA REAL: Escribe exactamente 8 capítulos narrativos consecutivos en español neutro cálido, con ritmo de lectura "
        "en voz alta, diálogos naturales, imágenes sensoriales, ternura honesta (sin ser cursi ni frío) y un arco emocional completo que "
        "ayude genuinamente al niño a procesar el tema pedido. Cada capítulo debe tener entre 110 y 175 palabras (2 a 3 párrafos bien cerrados).\n"
        "3. CONTINUIDAD VISUAL DE ILUSTRACIONES: Define en `guia_visual_personajes_en` (en inglés) la apariencia exacta del protagonista "
        "(edad, cabello, ropa, colores) y el estilo pictórico (warm hand-painted children's picture book watercolor and soft gouache, no text, no letters). "
        "Cada `prompt_ilustracion_en` y `prompt_portada_en` debe describir la escena visual concreta repitiendo los rasgos clave del protagonista y prohibiendo texto dentro de la imagen.\n"
        "4. PALETA SUAVE DE PAPEL IMPRIMIBLE: En cada capítulo, `color_fondo_hex` debe ser un tono pastel muy claro de papel (#FFF9EE, #F5F3FF, #EFF6FF, #ECFDF5, #FFF7ED, #FDF2F8, #F0FDFA) "
        "y `color_acento_hex` un tono oscuro elegante con alto contraste de lectura.\n\n"
        f"Dirección creativa interna del estudio (úsala solo como inspiración invisible, NO la cites como notas técnicas):\n{contexto_creativo_interno[:3200]}\n\n"
        f"Brief íntegro solicitado por el cliente:\n{objetivo[:24000]}\n"
    )

    from . import empresas_gemelas

    for fam in orden_familias:
        datos, modelo_res = empresas_gemelas.invocar_llm_gobernado_empresa(
            task_id=task_id,
            familia_preferida=fam,
            prompt=prompt_editorial,
            esquema=ESQUEMA_MANUSCRITO_EDITORIAL,
            etapa="autoria_libro_final",
            rol="texto",
        )
        if isinstance(datos, dict) and len(datos.get("capitulos") or []) == 8:
            return datos, modelo_res

    return _manuscrito_respaldo_literario(objetivo), "fallback:manuscrito-editorial"


def _svg_ilustracion_artistica(indice: int, color_acento: str, color_fondo: str) -> str:
    """Genera una lámina vectorial ilustrada cálida (acuarela geométrica libro infantil, 0 texto) como respaldo."""
    ac = color_acento if re.fullmatch(r"#[0-9a-fA-F]{6}", color_acento or "") else "#0F766E"
    bg = color_fondo if re.fullmatch(r"#[0-9a-fA-F]{6}", color_fondo or "") else "#FFF9EE"
    cielos = [
        ("#1E3A5F", "#F59E0B"),
        ("#312E81", "#C084FC"),
        ("#1E293B", "#38BDF8"),
        ("#422006", "#FACC15"),
        ("#064E3B", "#34D399"),
        ("#7C2D12", "#FDBA74"),
        ("#701A75", "#F472B6"),
        ("#0F172A", "#2DD4BF"),
    ]
    c_top, c_glow = cielos[indice % len(cielos)]
    estrellas = "".join(
        f'<circle cx="{70 + ((i * 97 + indice * 41) % 660)}" cy="{42 + ((i * 53 + indice * 29) % 170)}" '
        f'r="{2.2 + (i % 3) * 1.4}" fill="#FFFBEB" opacity="{0.55 + (i % 4) * 0.12}"/>'
        for i in range(14)
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 470" width="100%" height="100%">'
        f'<defs>'
        f'<linearGradient id="sky{indice}" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="{c_top}"/><stop offset="68%" stop-color="{ac}"/><stop offset="100%" stop-color="{bg}"/>'
        f'</linearGradient>'
        f'<radialGradient id="sun{indice}" cx="68%" cy="34%" r="42%">'
        f'<stop offset="0%" stop-color="#FFFBEB" stop-opacity="0.95"/>'
        f'<stop offset="45%" stop-color="{c_glow}" stop-opacity="0.55"/>'
        f'<stop offset="100%" stop-color="{c_glow}" stop-opacity="0"/>'
        f'</radialGradient>'
        f'</defs>'
        f'<rect width="800" height="470" rx="22" fill="url(#sky{indice})"/>'
        f'<rect width="800" height="470" rx="22" fill="url(#sun{indice})"/>'
        f'{estrellas}'
        f'<circle cx="544" cy="160" r="56" fill="#FEF3C7" opacity="0.92"/>'
        f'<path d="M0 355 Q200 290 410 345 T800 330 L800 470 L0 470 Z" fill="#1E293B" opacity="0.28"/>'
        f'<path d="M0 392 Q260 340 520 388 T800 372 L800 470 L0 470 Z" fill="#0F172A" opacity="0.42"/>'
        f'<polygon points="400,158 416,196 458,200 426,227 436,268 400,246 364,268 374,227 342,200 384,196" '
        f'fill="#FDE68A" stroke="#FEF9C3" stroke-width="3"/>'
        f'</svg>'
    )


def _generar_ilustraciones_libro(
    manuscrito: dict[str, Any],
    *,
    task_id: str,
) -> tuple[bytes | None, dict[int, bytes], dict[str, bytes]]:
    """Genera portada + 8 láminas PNG con Vertex AI Imagen cuando está disponible (0 costo fuera de créditos GCP)."""
    archivos_png: dict[str, bytes] = {}
    if (os.getenv("OR27_EMPRESAS_MODO_OFFLINE") or "").strip() == "1":
        return None, {}, archivos_png

    from . import multimodal_gcp

    if not multimodal_gcp.gcp_multimodal_disponible()[0]:
        return None, {}, archivos_png

    guia_chars = str(manuscrito.get("guia_visual_personajes_en") or "").strip()
    prefijo_estilo = (
        "Warm hand-painted children's picture book illustration, soft watercolor and gouache on textured cotton paper, "
        "gentle expressive lighting, timeless literary art style, strictly NO text, NO words, NO letters, NO watermark. "
        f"Character & world consistency: {guia_chars[:380]}. Scene: "
    )

    portada_bytes: bytes | None = None
    laminas_cap: dict[int, bytes] = {}

    tareas_img: list[tuple[str, int, str]] = [
        ("portada", 0, prefijo_estilo + str(manuscrito.get("prompt_portada_en") or "")[:450])
    ]
    for cap in manuscrito.get("capitulos") or []:
        n_cap = int(cap.get("numero") or 1)
        tareas_img.append(
            (f"cap_{n_cap}", n_cap, prefijo_estilo + str(cap.get("prompt_ilustracion_en") or "")[:450])
        )

    def _pedir_una(item: tuple[str, int, str]) -> tuple[str, int, bytes | None]:
        clave, num, prompt_img = item
        try:
            with ejecucion.contexto_tarea(task_id, 1):
                png_b, _meta = multimodal_gcp.generar_imagen_gcp(prompt_img)
                return clave, num, png_b
        except Exception:
            return clave, num, None

    with ThreadPoolExecutor(max_workers=3, thread_name_prefix="or27-libro-img") as pool:
        for clave, num, png_res in pool.map(_pedir_una, tareas_img):
            if not png_res:
                continue
            if clave == "portada":
                portada_bytes = png_res
                archivos_png["ilustraciones/00_portada.png"] = png_res
            else:
                laminas_cap[num] = png_res
                archivos_png[f"ilustraciones/{num:02d}_capitulo_{num}.png"] = png_res

    return portada_bytes, laminas_cap, archivos_png


def _construir_html_imprimible_12_paginas(
    manuscrito: dict[str, Any],
    portada_png: bytes | None,
    laminas_png: dict[int, bytes],
) -> str:
    """Construye el HTML+CSS @page cuadrado `8.5in x 8.5in` (12 páginas) listo para imprenta y venta comercial."""
    titulo = html.escape(_sanitizar_texto_comercial(manuscrito["titulo"]))
    subtitulo = html.escape(_sanitizar_texto_comercial(manuscrito["subtitulo"]))
    coleccion = html.escape(_sanitizar_texto_comercial(manuscrito["coleccion_editorial"]))
    edad = html.escape(_sanitizar_texto_comercial(manuscrito["edad_recomendada"]))
    dedicatoria = html.escape(_sanitizar_texto_comercial(manuscrito["dedicatoria"]))

    if portada_png:
        b64_cov = base64.b64encode(portada_png).decode("ascii")
        arte_portada_html = f'<img class="coverArtImg" src="data:image/png;base64,{b64_cov}" alt="{titulo}">'
    else:
        arte_portada_html = f'<div class="coverSvgWrap">{_svg_ilustracion_artistica(0, "#B45309", "#FFF9EE")}</div>'

    paginas_capitulos_html: list[str] = []
    for idx, cap in enumerate(manuscrito["capitulos"], start=1):
        num_c = int(cap.get("numero") or idx)
        tit_c = html.escape(_sanitizar_texto_comercial(cap["titulo_capitulo"]))
        frase_c = html.escape(_sanitizar_texto_comercial(cap["frase_destacada"]))
        bg_hex = cap.get("color_fondo_hex") if re.fullmatch(r"#[0-9a-fA-F]{6}", str(cap.get("color_fondo_hex") or "")) else "#FFF9EE"
        ac_hex = cap.get("color_acento_hex") if re.fullmatch(r"#[0-9a-fA-F]{6}", str(cap.get("color_acento_hex") or "")) else "#9A3412"

        parrafos_raw = [
            _sanitizar_texto_comercial(p)
            for p in re.split(r"\n\s*\n", str(cap.get("texto_literario") or "").strip())
            if _sanitizar_texto_comercial(p)
        ]
        if not parrafos_raw:
            parrafos_raw = [_sanitizar_texto_comercial(str(cap.get("texto_literario") or ""))]

        parrafos_html = "".join(
            f'<p class="{"firstPara" if pi == 0 else "storyPara"}">{html.escape(p)}</p>'
            for pi, p in enumerate(parrafos_raw[:4])
        )

        png_c = laminas_png.get(num_c)
        if png_c:
            b64_c = base64.b64encode(png_c).decode("ascii")
            arte_cap = f'<img class="chapterArtImg" src="data:image/png;base64,{b64_c}" alt="{tit_c}">'
        else:
            arte_cap = f'<div class="chapterSvgWrap">{_svg_ilustracion_artistica(idx, ac_hex, bg_hex)}</div>'

        folio = idx + 2  # Págs. 3 a 10
        paginas_capitulos_html.append(
            f"""
    <section class="bookPage storyPage" style="background:{bg_hex}; --accent:{ac_hex}">
      <div class="artFrame">{arte_cap}</div>
      <div class="storyBody">
        <div class="chapterKicker">Capítulo {idx}</div>
        <h2 class="chapterTitle">{tit_c}</h2>
        <div class="storyProse">{parrafos_html}</div>
        <blockquote class="pullQuote">«{frase_c}»</blockquote>
      </div>
      <footer class="pageFolio"><span>{titulo}</span><span>{folio}</span></footer>
    </section>"""
        )

    guia_tit = html.escape(_sanitizar_texto_comercial(manuscrito["guia_familia_titulo"]))
    guia_intro = html.escape(_sanitizar_texto_comercial(manuscrito["guia_familia_intro"]))
    preguntas_li = "".join(
        f"<li>{html.escape(_sanitizar_texto_comercial(q))}</li>"
        for q in (manuscrito.get("preguntas_conversacion") or [])[:4]
    )
    actividad = html.escape(_sanitizar_texto_comercial(manuscrito["actividad_recuerdo"]))

    sinopsis_parrafos = "".join(
        f"<p>{html.escape(_sanitizar_texto_comercial(p))}</p>"
        for p in re.split(r"\n\s*\n", str(manuscrito.get("sinopsis_contraportada") or "").strip())
        if _sanitizar_texto_comercial(p)
    )

    return f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{titulo}</title>
  <style>
    @page {{
      size: 8.5in 8.5in;
      margin: 0;
    }}
    * {{ box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
    html, body {{
      margin: 0;
      padding: 0;
      background: #e7e2d8;
      color: #1f2937;
      font-family: Georgia, "Palatino Linotype", "Book Antiqua", serif;
    }}
    .bookPage {{
      width: 8.5in;
      height: 8.5in;
      margin: 0 auto;
      position: relative;
      overflow: hidden;
      page-break-after: always;
      break-after: page;
      display: flex;
      flex-direction: column;
    }}
    .bookPage:last-child {{
      page-break-after: auto;
      break-after: auto;
    }}
    @media screen {{
      body {{ padding: 24px 0; }}
      .bookPage {{ margin-bottom: 24px; box-shadow: 0 14px 36px rgba(15, 23, 42, 0.18); border-radius: 6px; }}
    }}

    /* PÁGINA 1 · PORTADA COMERCIAL */
    .coverPage {{
      background: #142230;
      color: #fffdf8;
      justify-content: space-between;
    }}
    .coverArtBox {{
      width: 100%;
      height: 5.55in;
      position: relative;
      overflow: hidden;
      background: #1b2e40;
    }}
    .coverArtImg, .coverSvgWrap, .coverSvgWrap svg {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }}
    .coverTitleBand {{
      height: 2.95in;
      background: linear-gradient(180deg, #142230 0%, #0d1822 100%);
      border-top: 5px solid #f59e0b;
      padding: 0.34in 0.62in 0.38in;
      display: flex;
      flex-direction: column;
      justify-content: center;
      text-align: center;
    }}
    .coverCollection {{
      font-family: "Segoe UI", system-ui, sans-serif;
      font-size: 9.5pt;
      letter-spacing: 0.14em;
      text-transform: uppercase;
      color: #fcd34d;
      font-weight: 700;
      margin-bottom: 8px;
    }}
    .coverMainTitle {{
      margin: 0;
      font-size: 27pt;
      line-height: 1.14;
      color: #ffffff;
      font-weight: 700;
    }}
    .coverSubtitle {{
      margin: 10px auto 0;
      max-width: 6.6in;
      font-size: 12.2pt;
      line-height: 1.42;
      color: #e2e8f0;
      font-style: italic;
    }}

    /* PÁGINA 2 · PORTADILLA Y DEDICATORIA */
    .dedicationPage {{
      background: #fbf7ef;
      padding: 1.1in 1.05in 0.8in;
      justify-content: space-between;
      text-align: center;
    }}
    .ornament {{
      color: #b45309;
      font-size: 18pt;
      letter-spacing: 0.3em;
    }}
    .dedicationTitle {{
      font-size: 22pt;
      color: #1e293b;
      margin: 0 0 8px;
    }}
    .dedicationSub {{
      font-size: 11.5pt;
      color: #64748b;
      font-style: italic;
      margin: 0;
    }}
    .dedicationQuote {{
      margin: 0 auto;
      max-width: 5.6in;
      font-size: 14pt;
      line-height: 1.65;
      color: #334155;
      font-style: italic;
      padding: 24px 28px;
      border-top: 1px solid #e2d6c3;
      border-bottom: 1px solid #e2d6c3;
    }}
    .editionFooter {{
      font-family: "Segoe UI", system-ui, sans-serif;
      font-size: 9.5pt;
      color: #64748b;
      line-height: 1.5;
    }}

    /* PÁGINAS 3 A 10 · CAPÍTULOS ILUSTRADOS */
    .storyPage {{
      padding: 0.46in 0.58in 0.42in;
      justify-content: space-between;
    }}
    .artFrame {{
      width: 100%;
      height: 3.55in;
      border-radius: 16px;
      overflow: hidden;
      border: 3px solid rgba(255, 255, 255, 0.92);
      box-shadow: 0 6px 18px rgba(15, 23, 42, 0.10);
      background: #ffffff;
      flex: none;
    }}
    .chapterArtImg, .chapterSvgWrap, .chapterSvgWrap svg {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }}
    .storyBody {{
      flex: 1;
      padding-top: 0.22in;
      display: flex;
      flex-direction: column;
      justify-content: flex-start;
    }}
    .chapterKicker {{
      font-family: "Segoe UI", system-ui, sans-serif;
      font-size: 8.8pt;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.12em;
      color: var(--accent);
      margin-bottom: 3px;
    }}
    .chapterTitle {{
      margin: 0 0 10px;
      font-size: 16.5pt;
      line-height: 1.2;
      color: #0f172a;
    }}
    .storyProse p {{
      margin: 0 0 9px;
      font-size: 11.4pt;
      line-height: 1.56;
      color: #1e293b;
      text-align: justify;
    }}
    .firstPara::first-letter {{
      float: left;
      font-size: 29pt;
      line-height: 0.86;
      padding-right: 7px;
      padding-top: 3px;
      font-weight: 700;
      color: var(--accent);
    }}
    .pullQuote {{
      margin: auto 0 4px;
      padding: 8px 14px;
      background: rgba(255, 255, 255, 0.74);
      border-left: 3.5px solid var(--accent);
      border-radius: 0 8px 8px 0;
      font-size: 10.4pt;
      font-style: italic;
      color: #334155;
    }}
    .pageFolio {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding-top: 6px;
      border-top: 1px solid rgba(15, 23, 42, 0.10);
      font-family: "Segoe UI", system-ui, sans-serif;
      font-size: 8.8pt;
      color: #64748b;
    }}

    /* PÁGINA 11 · GUÍA DE ACOMPAÑAMIENTO FAMILIAR */
    .guidePage {{
      background: #f6faf7;
      padding: 0.72in 0.75in 0.55in;
      justify-content: space-between;
    }}
    .guideHeader {{
      border-bottom: 2px solid #0f766e;
      padding-bottom: 12px;
    }}
    .guideBadge {{
      font-family: "Segoe UI", system-ui, sans-serif;
      font-size: 9pt;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.12em;
      color: #0f766e;
    }}
    .guideTitle {{
      margin: 6px 0 0;
      font-size: 20pt;
      color: #0f172a;
    }}
    .guideIntro {{
      font-size: 11.6pt;
      line-height: 1.6;
      color: #334155;
      margin: 16px 0;
    }}
    .guideList {{
      margin: 0;
      padding-left: 22px;
      display: flex;
      flex-direction: column;
      gap: 12px;
      font-size: 11.4pt;
      line-height: 1.55;
      color: #1e293b;
    }}
    .activityCard {{
      background: #ffffff;
      border: 1.5px solid #99f6e4;
      border-left: 5px solid #0f766e;
      border-radius: 12px;
      padding: 18px 20px;
      font-size: 11.2pt;
      line-height: 1.58;
      color: #134e4a;
      box-shadow: 0 4px 12px rgba(15, 118, 110, 0.06);
    }}

    /* PÁGINA 12 · CONTRAPORTADA COMERCIAL (KDP / IMPRENTA) */
    .backCoverPage {{
      background: linear-gradient(180deg, #142230 0%, #0f1a24 100%);
      color: #f8fafc;
      padding: 0.85in 0.85in 0.65in;
      justify-content: space-between;
    }}
    .backSynopsisBox {{
      max-width: 6.4in;
    }}
    .backKicker {{
      font-family: "Segoe UI", system-ui, sans-serif;
      font-size: 9.5pt;
      text-transform: uppercase;
      letter-spacing: 0.14em;
      color: #fcd34d;
      font-weight: 700;
      margin-bottom: 14px;
    }}
    .backSynopsisBox p {{
      font-size: 13pt;
      line-height: 1.68;
      color: #f1f5f9;
      margin: 0 0 16px;
    }}
    .backBottomRow {{
      display: flex;
      justify-content: space-between;
      align-items: flex-end;
      gap: 24px;
      border-top: 1px solid rgba(255, 255, 255, 0.16);
      padding-top: 22px;
    }}
    .backMeta {{
      font-family: "Segoe UI", system-ui, sans-serif;
      font-size: 10pt;
      color: #cbd5e1;
      line-height: 1.6;
    }}
    .isbnBox {{
      width: 2.0in;
      height: 1.2in;
      background: #ffffff;
      color: #334155;
      border-radius: 6px;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      font-family: "Segoe UI", system-ui, sans-serif;
      font-size: 8.5pt;
      text-align: center;
      padding: 8px;
      flex: none;
    }}
  </style>
</head>
<body>
  <!-- Página 1: Portada Ilustrada -->
  <section class="bookPage coverPage">
    <div class="coverArtBox">{arte_portada_html}</div>
    <div class="coverTitleBand">
      <div class="coverCollection">{coleccion}</div>
      <h1 class="coverMainTitle">{titulo}</h1>
      <p class="coverSubtitle">{subtitulo}</p>
    </div>
  </section>

  <!-- Página 2: Portadilla y Dedicatoria -->
  <section class="bookPage dedicationPage">
    <div>
      <div class="ornament">* * *</div>
      <h2 class="dedicationTitle">{titulo}</h2>
      <p class="dedicationSub">{subtitulo}</p>
    </div>
    <blockquote class="dedicationQuote">{dedicatoria}</blockquote>
    <div class="editionFooter">
      <div><strong>{coleccion}</strong></div>
      <div>{edad}</div>
      <div>Formato editorial cuadrado 21.6 × 21.6 cm (8.5 × 8.5 in) · Listo para impresión y distribución digital</div>
    </div>
  </section>

  <!-- Páginas 3 a 10: 8 Capítulos Ilustrados -->
  {"".join(paginas_capitulos_html)}

  <!-- Página 11: Guía Familiar / Pedagógica -->
  <section class="bookPage guidePage">
    <div>
      <div class="guideHeader">
        <div class="guideBadge">Guía de lectura acompañada</div>
        <h2 class="guideTitle">{guia_tit}</h2>
      </div>
      <p class="guideIntro">{guia_intro}</p>
      <ol class="guideList">{preguntas_li}</ol>
    </div>
    <div class="activityCard">{actividad}</div>
    <footer class="pageFolio"><span>{titulo}</span><span>11</span></footer>
  </section>

  <!-- Página 12: Contraportada Comercial -->
  <section class="bookPage backCoverPage">
    <div class="backSynopsisBox">
      <div class="backKicker">{coleccion}</div>
      {sinopsis_parrafos}
    </div>
    <div class="backBottomRow">
      <div class="backMeta">
        <div><strong>{titulo}</strong></div>
        <div>{edad}</div>
        <div>Edición ilustrada completa · Impresión a color</div>
      </div>
      <div class="isbnBox">
        <strong>Espacio ISBN / Código de Barras</strong>
        <span>Listo para Amazon KDP, imprenta o tienda digital</span>
      </div>
    </div>
  </section>
</body>
</html>"""


def _renderizar_pdf_con_playwright_o_fitz(html_libro: str, manuscrito: dict[str, Any]) -> bytes:
    """Maqueta el PDF comercial de 12 páginas con Chromium `page.pdf()` en vivo; en modo offline/CI o sin Chromium usa PyMuPDF."""
    modo_offline = (os.getenv("OR27_EMPRESAS_MODO_OFFLINE") or "").strip() == "1"
    if not modo_offline:
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                try:
                    page = browser.new_page(viewport={"width": 1020, "height": 1020})
                    page.set_content(html_libro, wait_until="load", timeout=25000)
                    pdf_bytes = page.pdf(
                        print_background=True,
                        prefer_css_page_size=True,
                        margin={"top": "0in", "right": "0in", "bottom": "0in", "left": "0in"},
                    )
                    if pdf_bytes and pdf_bytes.startswith(b"%PDF-"):
                        return pdf_bytes
                finally:
                    browser.close()
        except Exception:
            pass

    # Respaldo 100% offline determinista con PyMuPDF (`fitz`) de 12 páginas cuadradas `612 x 612 pt` (8.5in x 8.5in)
    import fitz

    doc = fitz.open()
    w, h = 612, 612

    # Pág. 1: Portada
    p1 = doc.new_page(width=w, height=h)
    p1.draw_rect(fitz.Rect(0, 0, w, h), color=(0.08, 0.13, 0.19), fill=(0.08, 0.13, 0.19))
    p1.draw_rect(fitz.Rect(36, 36, w - 36, 370), color=(0.96, 0.62, 0.04), fill=(0.14, 0.24, 0.34), width=2)
    p1.insert_textbox(
        fitz.Rect(48, 396, w - 48, 424),
        _sanitizar_texto_comercial(manuscrito["coleccion_editorial"]).upper(),
        fontsize=10,
        fontname="helv",
        color=(0.99, 0.83, 0.30),
        align=fitz.TEXT_ALIGN_CENTER,
    )
    p1.insert_textbox(
        fitz.Rect(44, 426, w - 44, 515),
        _sanitizar_texto_comercial(manuscrito["titulo"]),
        fontsize=24,
        fontname="tibo",
        color=(1, 1, 1),
        align=fitz.TEXT_ALIGN_CENTER,
    )
    p1.insert_textbox(
        fitz.Rect(56, 516, w - 56, 584),
        _sanitizar_texto_comercial(manuscrito["subtitulo"]),
        fontsize=12,
        fontname="tiit",
        color=(0.88, 0.91, 0.94),
        align=fitz.TEXT_ALIGN_CENTER,
    )

    # Pág. 2: Dedicatoria
    p2 = doc.new_page(width=w, height=h)
    p2.draw_rect(fitz.Rect(0, 0, w, h), fill=(0.985, 0.968, 0.937))
    p2.insert_textbox(
        fitz.Rect(64, 110, w - 64, 180),
        _sanitizar_texto_comercial(manuscrito["titulo"]),
        fontsize=20,
        fontname="tibo",
        color=(0.12, 0.16, 0.23),
        align=fitz.TEXT_ALIGN_CENTER,
    )
    p2.insert_textbox(
        fitz.Rect(80, 235, w - 80, 385),
        _sanitizar_texto_comercial(manuscrito["dedicatoria"]),
        fontsize=13,
        fontname="tiit",
        color=(0.20, 0.25, 0.33),
        align=fitz.TEXT_ALIGN_CENTER,
    )
    p2.insert_textbox(
        fitz.Rect(64, 500, w - 64, 566),
        _sanitizar_texto_comercial(manuscrito["edad_recomendada"]),
        fontsize=10,
        fontname="helv",
        color=(0.39, 0.45, 0.55),
        align=fitz.TEXT_ALIGN_CENTER,
    )

    # Págs. 3 a 10: 8 Capítulos
    for idx, cap in enumerate(manuscrito["capitulos"], start=1):
        pc = doc.new_page(width=w, height=h)
        pc.draw_rect(fitz.Rect(0, 0, w, h), fill=(0.99, 0.975, 0.94))
        pc.draw_rect(fitz.Rect(42, 38, w - 42, 236), color=(0.70, 0.33, 0.04), fill=(0.16, 0.28, 0.38), width=1.5)
        pc.insert_textbox(
            fitz.Rect(44, 250, w - 44, 272),
            f"CAPÍTULO {idx}",
            fontsize=9,
            fontname="hebo",
            color=(0.70, 0.33, 0.04),
        )
        pc.insert_textbox(
            fitz.Rect(44, 270, w - 44, 306),
            _sanitizar_texto_comercial(cap["titulo_capitulo"]),
            fontsize=16,
            fontname="tibo",
            color=(0.06, 0.09, 0.16),
        )
        pc.insert_textbox(
            fitz.Rect(44, 310, w - 44, 516),
            _sanitizar_texto_comercial(cap["texto_literario"]),
            fontsize=11.2,
            fontname="tiro",
            color=(0.12, 0.16, 0.23),
        )
        pc.insert_textbox(
            fitz.Rect(48, 520, w - 48, 562),
            "«" + _sanitizar_texto_comercial(cap["frase_destacada"]) + "»",
            fontsize=10.2,
            fontname="tiit",
            color=(0.25, 0.30, 0.38),
        )
        pc.insert_textbox(
            fitz.Rect(44, 574, w - 44, 596),
            str(idx + 2),
            fontsize=9,
            fontname="helv",
            color=(0.40, 0.45, 0.52),
            align=fitz.TEXT_ALIGN_RIGHT,
        )

    # Pág. 11: Guía familiar
    p11 = doc.new_page(width=w, height=h)
    p11.draw_rect(fitz.Rect(0, 0, w, h), fill=(0.965, 0.98, 0.97))
    texto_guia = (
        _sanitizar_texto_comercial(manuscrito["guia_familia_titulo"])
        + "\n\n"
        + _sanitizar_texto_comercial(manuscrito["guia_familia_intro"])
        + "\n\n"
        + "\n\n".join(f"• {_sanitizar_texto_comercial(q)}" for q in manuscrito["preguntas_conversacion"])
        + "\n\n"
        + _sanitizar_texto_comercial(manuscrito["actividad_recuerdo"])
    )
    p11.insert_textbox(fitz.Rect(48, 54, w - 48, 560), texto_guia, fontsize=11.5, fontname="tiro", color=(0.08, 0.18, 0.16))

    # Pág. 12: Contraportada
    p12 = doc.new_page(width=w, height=h)
    p12.draw_rect(fitz.Rect(0, 0, w, h), fill=(0.08, 0.13, 0.19))
    p12.insert_textbox(
        fitz.Rect(56, 76, w - 56, 440),
        _sanitizar_texto_comercial(manuscrito["sinopsis_contraportada"]),
        fontsize=12.5,
        fontname="tiro",
        color=(0.95, 0.97, 0.99),
    )
    p12.draw_rect(fitz.Rect(w - 196, h - 128, w - 56, h - 48), fill=(1, 1, 1))
    p12.insert_textbox(
        fitz.Rect(w - 190, h - 114, w - 62, h - 54),
        "ISBN / Código de barras\nListo para imprenta o KDP",
        fontsize=8.5,
        fontname="helv",
        color=(0.2, 0.25, 0.3),
        align=fitz.TEXT_ALIGN_CENTER,
    )

    out_bytes = doc.tobytes()
    doc.close()
    return out_bytes


def auditar_pdf_producto_comercial(pdf_bytes: bytes) -> dict[str, Any]:
    """Compuerta `G2-Producto`: verifica >= 10 páginas reales, texto narrativo completo y 0 jerga técnica infiltrada."""
    import fitz

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        num_paginas = doc.page_count
        textos_por_pagina = [doc[i].get_text("text") or "" for i in range(num_paginas)]
    finally:
        doc.close()

    corpus_completo = "\n".join(textos_por_pagina)
    corpus_low = corpus_completo.casefold()
    jerga_detectada = [p for p in PALABRAS_PROHIBIDAS_EN_PRODUCTO_FINAL if p in corpus_low]
    palabras_totales = len(re.findall(r"\w+", corpus_completo))
    paginas_cuento_con_texto = sum(1 for t in textos_por_pagina[2:10] if len(t.strip()) >= 120)

    errores: list[str] = []
    if num_paginas < 10:
        errores.append(f"El libro PDF tiene solo {num_paginas} páginas (se exigen >= 10 páginas editoriales).")
    if jerga_detectada:
        errores.append(f"Se filtró jerga interna del sistema al producto final: {jerga_detectada}")
    if paginas_cuento_con_texto < 8:
        errores.append(f"Solo {paginas_cuento_con_texto}/8 capítulos contienen narrativa completa en el PDF.")

    return {
        "aprobado": len(errores) == 0,
        "paginas": num_paginas,
        "palabras_totales": palabras_totales,
        "capitulos_verificados": paginas_cuento_con_texto,
        "jerga_filtrada": jerga_detectada,
        "errores": errores,
    }


def producir_libro_ilustrado_comercial(
    *,
    task_id: str,
    objetivo: str,
    contexto_creativo_interno: str,
) -> dict[str, Any]:
    """Ejecuta la línea editorial completa: manuscrito literario + ilustraciones + PDF 12 págs. + G2-Producto."""
    manuscrito, modelo_autor = _redactar_manuscrito_llm(
        task_id=task_id,
        objetivo=objetivo,
        contexto_creativo_interno=contexto_creativo_interno,
    )
    portada_png, laminas_png, archivos_ilustraciones = _generar_ilustraciones_libro(
        manuscrito,
        task_id=task_id,
    )
    html_imprimible = _construir_html_imprimible_12_paginas(manuscrito, portada_png, laminas_png)
    pdf_bytes = _renderizar_pdf_con_playwright_o_fitz(html_imprimible, manuscrito)
    reporte_g2_prod = auditar_pdf_producto_comercial(pdf_bytes)
    if not reporte_g2_prod["aprobado"]:
        raise RuntimeError("Veto G2-Producto en libro terminado: " + "; ".join(reporte_g2_prod["errores"]))

    nombre_pdf_principal = slug_nombre_archivo_pdf(manuscrito["titulo"])
    markdown_limpio = (
        f"# {_sanitizar_texto_comercial(manuscrito['titulo'])}\n\n"
        f"*{_sanitizar_texto_comercial(manuscrito['subtitulo'])}*\n\n"
        f"> {_sanitizar_texto_comercial(manuscrito['dedicatoria'])}\n\n---\n\n"
        + "\n\n".join(
            f"## Capítulo {c['numero']} · {_sanitizar_texto_comercial(c['titulo_capitulo'])}\n\n"
            f"{_sanitizar_texto_comercial(c['texto_literario'])}\n\n"
            f"*«{_sanitizar_texto_comercial(c['frase_destacada'])}»*"
            for c in manuscrito["capitulos"]
        )
        + f"\n\n---\n\n## {_sanitizar_texto_comercial(manuscrito['guia_familia_titulo'])}\n\n"
        f"{_sanitizar_texto_comercial(manuscrito['guia_familia_intro'])}\n\n"
        + "\n".join(f"- {_sanitizar_texto_comercial(q)}" for q in manuscrito["preguntas_conversacion"])
        + f"\n\n**{_sanitizar_texto_comercial(manuscrito['actividad_recuerdo'])}**\n"
    )

    archivos_producto: dict[str, bytes | str] = {
        nombre_pdf_principal: pdf_bytes,
        "edicion_imprimible_cuento.html": html_imprimible,
        "manuscrito_literario_limpio.md": markdown_limpio,
        **archivos_ilustraciones,
    }
    return {
        "titulo_obra": _sanitizar_texto_comercial(manuscrito["titulo"]),
        "subtitulo_obra": _sanitizar_texto_comercial(manuscrito["subtitulo"]),
        "modelo_autor": modelo_autor,
        "nombre_pdf_principal": nombre_pdf_principal,
        "ilustraciones_vertex_generadas": len(archivos_ilustraciones),
        "g2_producto": reporte_g2_prod,
        "archivos": archivos_producto,
    }
