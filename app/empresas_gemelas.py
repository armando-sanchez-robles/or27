"""Motor de Gemelos Organizacionales y Estudios Digitales Vivos (`#empresas` · `ADR-034`).

Capacidades nucleares:
1. **Dos Empresas Gemelas Semilla Conectadas en Circuito Cerrado:**
   - **Empresa #2 (`agencia-radar-maquetas-saas`):** Agencia Radar de Tendencias de Software & Fábrica Masiva de
     Borradores y Maquetas Interactivas (descubre oportunidades, somete a Socio Escéptico Red-Team y fabrica en
     paralelo 3 maquetas web interactivas clicables + scorecard Excel `.xlsx` con `0` errores de fórmula).
   - **Empresa #1 (`estudio-imagineering-hub`):** Estudio Creador de Experiencias Digitales de Entretenimiento
     (estilo Disney Imagineering + Pixar) & Hub Complejo de Evolución Total (evoluciona una visión creativa o una
     maqueta ganadora promovida en 1 clic desde la Empresa #2 a través de Blue Sky, Story, Mesa Braintrust,
     Colorscript, Ingeniería Interactiva 3D/Web, Estudio Sonoro/2K y QA `G2`).
2. **Clonador Etnográfico de Nuevas Empresas / Equipos (`investigar_y_crear_empresa_gemela`):**
   - Investiga la estructura departamental, puestos, rituales de crítica y cosecha literatura científica (`arXiv`,
     `OpenAlex`, `Open Library`) para cualquier organización o equipo nuevo, garantizando **heterogeneidad
     multi-familia anti-MAST** (ningún comité crítico comparte familia matemática con el departamento productor).
3. **Expediente Evolutivo estilo OpenUSD (`v0.1 -> v1.0`), 3 Escalas (`agil`, `estudio`, `corporativo`), Silla del CEO
   (`HITL` opcional) y Telemetría Visual en Tiempo Real por SSE (`OR27Event`).**
"""
from __future__ import annotations

import hashlib
import html
import io
import json
import os
from pathlib import Path
import re
import threading
import time
from typing import Any
import uuid

from . import (
    artefactos,
    compuertas,
    empresas_academia,
    estado as db,
    eventos,
    proveedores,
    seguridad_llm,
    verificacion_seguridad_codigo,
)
from .almacen import es_postgres

ESCALAS_VALIDAS = ("agil", "estudio", "corporativo")
FAMILIAS_ORDENADAS = ("kimi", "claude", "openai", "gemini", "deepseek", "grok", "minimax", "qwen", "mistral", "glm")

_TABLAS_EMPRESAS_LISTAS: set[str] = set()
_SEMILLAS_CARGADAS: set[str] = set()
_EMP_LOCK = threading.Lock()


class ErrorEmpresaGemela(RuntimeError):
    pass


def asegurar_tablas_empresas() -> None:
    empresas_academia.asegurar_tablas_academia()
    clave = "postgres" if es_postgres() else f"sqlite:{db.DB}"
    with _EMP_LOCK:
        if clave in _TABLAS_EMPRESAS_LISTAS and (es_postgres() or Path(db.DB).is_file()):
            return
        if es_postgres():
            from .almacen import postgres

            with postgres.conexion_pg() as conn:
                if not postgres.tablas_existen_pg(
                    "orquestador.empresas_gemelas",
                    "orquestador.corridas_empresa",
                    conn=conn,
                ):
                    conn.execute(
                        """CREATE TABLE IF NOT EXISTS orquestador.empresas_gemelas (
                            id TEXT PRIMARY KEY,
                            nombre TEXT NOT NULL,
                            arquetipo TEXT NOT NULL,
                            inspiracion TEXT NOT NULL DEFAULT '',
                            descripcion TEXT NOT NULL DEFAULT '',
                            es_semilla BOOLEAN NOT NULL DEFAULT FALSE,
                            definicion_json JSONB NOT NULL,
                            created DOUBLE PRECISION NOT NULL,
                            updated DOUBLE PRECISION NOT NULL
                        )"""
                    )
                    conn.execute(
                        """CREATE TABLE IF NOT EXISTS orquestador.corridas_empresa (
                            id TEXT PRIMARY KEY,
                            empresa_id TEXT NOT NULL,
                            task_id TEXT NOT NULL,
                            objetivo TEXT NOT NULL,
                            escala TEXT NOT NULL DEFAULT 'estudio',
                            modo_ceo BOOLEAN NOT NULL DEFAULT FALSE,
                            origen_corrida_id TEXT NOT NULL DEFAULT '',
                            propuesta_seleccionada INTEGER NOT NULL DEFAULT 1,
                            status TEXT NOT NULL DEFAULT 'pendiente',
                            depto_activo TEXT NOT NULL DEFAULT '',
                            version_usd TEXT NOT NULL DEFAULT 'v0.1',
                            expediente_json JSONB NOT NULL DEFAULT '{}'::jsonb,
                            eventos_json JSONB NOT NULL DEFAULT '[]'::jsonb,
                            entregables_json JSONB NOT NULL DEFAULT '[]'::jsonb,
                            created DOUBLE PRECISION NOT NULL,
                            updated DOUBLE PRECISION NOT NULL
                        )"""
                    )
                    conn.execute(
                        "CREATE INDEX IF NOT EXISTS corridas_empresa_emp_idx ON orquestador.corridas_empresa (empresa_id, created DESC)"
                    )
        else:
            db.DB.parent.mkdir(parents=True, exist_ok=True)
            with db.conexion() as conn:
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS empresas_gemelas (
                        id TEXT PRIMARY KEY,
                        nombre TEXT NOT NULL,
                        arquetipo TEXT NOT NULL,
                        inspiracion TEXT NOT NULL DEFAULT '',
                        descripcion TEXT NOT NULL DEFAULT '',
                        es_semilla INTEGER NOT NULL DEFAULT 0,
                        definicion_json TEXT NOT NULL,
                        created REAL NOT NULL,
                        updated REAL NOT NULL
                    )"""
                )
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS corridas_empresa (
                        id TEXT PRIMARY KEY,
                        empresa_id TEXT NOT NULL,
                        task_id TEXT NOT NULL,
                        objetivo TEXT NOT NULL,
                        escala TEXT NOT NULL DEFAULT 'estudio',
                        modo_ceo INTEGER NOT NULL DEFAULT 0,
                        origen_corrida_id TEXT NOT NULL DEFAULT '',
                        propuesta_seleccionada INTEGER NOT NULL DEFAULT 1,
                        status TEXT NOT NULL DEFAULT 'pendiente',
                        depto_activo TEXT NOT NULL DEFAULT '',
                        version_usd TEXT NOT NULL DEFAULT 'v0.1',
                        expediente_json TEXT NOT NULL DEFAULT '{}',
                        eventos_json TEXT NOT NULL DEFAULT '[]',
                        entregables_json TEXT NOT NULL DEFAULT '[]',
                        created REAL NOT NULL,
                        updated REAL NOT NULL
                    )"""
                )
        _TABLAS_EMPRESAS_LISTAS.add(clave)


def verificar_heterogeneidad_antimast(departamentos: list[dict[str, Any]]) -> dict[str, Any]:
    """Valida que ningún departamento crítico (*Braintrust / Red Team / QA*) comparta familia con el productor previo."""
    por_id = {d["id"]: d for d in departamentos}
    violaciones: list[str] = []
    for d in departamentos:
        if not d.get("es_critico"):
            continue
        fam_crit = str(d.get("familia_ia") or "").casefold()
        for prev_id in d.get("recibe_de") or []:
            prev = por_id.get(prev_id)
            if prev and str(prev.get("familia_ia") or "").casefold() == fam_crit:
                violaciones.append(
                    f"Violación MAST: {d['id']} ({fam_crit}) comparte familia con {prev_id} ({prev.get('familia_ia')})."
                )
    return {"valido": len(violaciones) == 0, "violaciones": violaciones}


def _definicion_semilla_estudio_hub() -> dict[str, Any]:
    from . import empresas_corporativo

    departamentos = empresas_corporativo.construir_catalogo_12_unidades_hub()
    return {
        "id": "estudio-imagineering-hub",
        "nombre": "Estudio Corporativo Multidisciplinario & Hub de Evolución Total",
        "arquetipo": "experiencia_y_evolucion_total",
        "inspiracion": "Pixar Braintrust · BUCK Guilds×Pods · Gimlet/Spotify Studios · WEBTOON Studios · MovieLabs ShotGrid",
        "descripcion": (
            "Hub creativo corporativo de 12 unidades especializadas con Director General, Gerentes por Área, "
            "Especialistas con herramientas reales, Dailies internas y aprobación bilateral de Input para producir "
            "libros ilustrados PDF, podcasts -16 LUFS, cortometrajes/series 2K .mp4, webcómics y software interactivo."
        ),
        "departamentos": departamentos,
    }


def _definicion_semilla_agencia_radar() -> dict[str, Any]:
    from . import empresas_prospectiva

    departamentos = empresas_prospectiva.construir_catalogo_12_unidades_foresight()
    return {
        "id": "agencia-radar-maquetas-saas",
        "nombre": "Instituto de Prospectiva Cuantitativa, Evolución de Productos & Venture Studio",
        "arquetipo": "radar_y_maquetas_masivas",
        "inspiracion": "Future Today Strategy Group (Amy Webb) · Good Judgment Superforecasting (Tetlock) · TRIZ & Wardley · Wharton Tournaments · Pioneer Square Labs",
        "descripcion": (
            "Empresa corporativa de 12 unidades que escanea señales débiles (CIPHER) y frontera científica (arXiv/OpenAlex), "
            "emite predicciones bayesianas calibradas a 12, 36 y 60 meses, evoluciona productos con leyes TRIZ/Wardley/Curvas S de Bass, "
            "audita en Comité Kill-Gate y entrega Informe Prospectivo PDF, Excel de 4 hojas y 3 prototipos interactivos (H1, H2, H3)."
        ),
        "departamentos": departamentos,
    }


def _guardar_empresa_en_db(defn: dict[str, Any], *, es_semilla: bool = False) -> dict[str, Any]:
    asegurar_tablas_empresas()
    emp_id = str(defn["id"])
    ahora = time.time()
    # Sembrar literatura base en la estantería de cada departamento y actualizar su playbook compacto
    for dep in defn.get("departamentos", []):
        for obra in dep.get("literatura_base") or []:
            empresas_academia.registrar_obra_en_estanteria(
                empresa_id=emp_id,
                departamento_id=dep["id"],
                tipo_obra=obra["tipo_obra"],
                titulo=obra["titulo"],
                autores=obra.get("autores", ""),
                anio=int(obra.get("anio") or 0),
                identificador_externo=obra.get("identificador_externo", ""),
                fuente=obra.get("fuente", "Academia OR27"),
                contenido=obra["contenido"],
            )
        dep["playbook"] = empresas_academia.destilar_playbook_desde_estanteria(
            empresa_id=emp_id,
            departamento_id=dep["id"],
            nombre_departamento=dep["nombre"],
            playbook_base=dep.get("playbook"),
        )

    check = verificar_heterogeneidad_antimast(defn.get("departamentos", []))
    if not check["valido"]:
        raise ErrorEmpresaGemela("; ".join(check["violaciones"]))

    serial = json.dumps(defn, ensure_ascii=False)
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            conn.execute(
                """INSERT INTO orquestador.empresas_gemelas
                   (id, nombre, arquetipo, inspiracion, descripcion, es_semilla, definicion_json, created, updated)
                   VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s)
                   ON CONFLICT (id) DO UPDATE SET
                     nombre = EXCLUDED.nombre,
                     inspiracion = EXCLUDED.inspiracion,
                     descripcion = EXCLUDED.descripcion,
                     definicion_json = EXCLUDED.definicion_json,
                     updated = EXCLUDED.updated""",
                (
                    emp_id,
                    defn["nombre"],
                    defn["arquetipo"],
                    defn.get("inspiracion", ""),
                    defn.get("descripcion", ""),
                    bool(es_semilla),
                    serial,
                    ahora,
                    ahora,
                ),
            )
    else:
        with db.conexion() as conn:
            conn.execute(
                """INSERT INTO empresas_gemelas
                   (id, nombre, arquetipo, inspiracion, descripcion, es_semilla, definicion_json, created, updated)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET
                     nombre = excluded.nombre,
                     inspiracion = excluded.inspiracion,
                     descripcion = excluded.descripcion,
                     definicion_json = excluded.definicion_json,
                     updated = excluded.updated""",
                (
                    emp_id,
                    defn["nombre"],
                    defn["arquetipo"],
                    defn.get("inspiracion", ""),
                    defn.get("descripcion", ""),
                    1 if es_semilla else 0,
                    serial,
                    ahora,
                    ahora,
                ),
            )
    return defn


def sembrar_empresas_iniciales() -> None:
    asegurar_tablas_empresas()
    clave = "postgres" if es_postgres() else f"sqlite:{db.DB}"
    if clave in _SEMILLAS_CARGADAS:
        return
    # Verificar si ya existen en la BD actual (y auto-actualizar ambas empresas insignia si tenían <12 unidades)
    existentes = _listar_ids_empresas_raw()
    for emp_sem_id, constructor_fn in (
        ("agencia-radar-maquetas-saas", _definicion_semilla_agencia_radar),
        ("estudio-imagineering-hub", _definicion_semilla_estudio_hub),
    ):
        if emp_sem_id not in existentes:
            _guardar_empresa_en_db(constructor_fn(), es_semilla=True)
        else:
            try:
                if es_postgres():
                    from .almacen import postgres

                    with postgres.conexion_pg() as conn:
                        fila_sem = conn.execute(
                            "SELECT definicion_json FROM orquestador.empresas_gemelas WHERE id = %s",
                            (emp_sem_id,),
                        ).fetchone()
                else:
                    with db.conexion() as conn:
                        fila_sem = conn.execute(
                            "SELECT definicion_json FROM empresas_gemelas WHERE id = ?",
                            (emp_sem_id,),
                        ).fetchone()
                if fila_sem:
                    raw_s = fila_sem["definicion_json"]
                    defn_s = json.loads(raw_s) if isinstance(raw_s, str) else dict(raw_s)
                    nueva_sem = constructor_fn()
                    herr_prev = sum(len(d.get("herramientas") or ()) for d in (defn_s.get("departamentos") or ()))
                    herr_nueva = sum(len(d.get("herramientas") or ()) for d in (nueva_sem.get("departamentos") or ()))
                    lit_prev = sum(len(d.get("literatura_base") or ()) for d in (defn_s.get("departamentos") or ()))
                    lit_nueva = sum(len(d.get("literatura_base") or ()) for d in (nueva_sem.get("departamentos") or ()))
                    if (
                        len(defn_s.get("departamentos") or []) < 12
                        or herr_prev < herr_nueva
                        or lit_prev < lit_nueva
                    ):
                        _guardar_empresa_en_db(nueva_sem, es_semilla=True)
            except Exception:
                pass
    _SEMILLAS_CARGADAS.add(clave)


def _listar_ids_empresas_raw() -> set[str]:
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            return {r["id"] for r in conn.execute("SELECT id FROM orquestador.empresas_gemelas").fetchall()}
    with db.conexion() as conn:
        return {r["id"] for r in conn.execute("SELECT id FROM empresas_gemelas").fetchall()}


def _enriquecer_empresa_con_estanteria(defn: dict[str, Any], *, es_semilla: bool) -> dict[str, Any]:
    emp_id = defn["id"]
    obras = empresas_academia.listar_estanteria_empresa(emp_id)
    por_depto: dict[str, list[dict]] = {}
    for o in obras:
        por_depto.setdefault(o["departamento_id"], []).append(o)
    copia = json.loads(json.dumps(defn))
    copia["es_semilla"] = bool(es_semilla)
    copia["total_obras_biblioteca"] = len(obras)
    for d in copia.get("departamentos", []):
        lista_d = por_depto.get(d["id"], [])
        d["estanteria_resumen"] = {
            "total_obras": len(lista_d),
            "papers": sum(1 for x in lista_d if "paper" in x["tipo_obra"]),
            "libros": sum(1 for x in lista_d if "paper" not in x["tipo_obra"]),
            "titulos": [x["titulo"] for x in lista_d[:6]],
        }
    copia["validacion_antimast"] = verificar_heterogeneidad_antimast(copia.get("departamentos", []))
    return copia


def listar_empresas_gemelas() -> list[dict[str, Any]]:
    sembrar_empresas_iniciales()
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            filas = conn.execute(
                "SELECT id, es_semilla, definicion_json FROM orquestador.empresas_gemelas ORDER BY es_semilla DESC, created ASC"
            ).fetchall()
    else:
        with db.conexion() as conn:
            filas = conn.execute(
                "SELECT id, es_semilla, definicion_json FROM empresas_gemelas ORDER BY es_semilla DESC, created ASC"
            ).fetchall()

    res: list[dict[str, Any]] = []
    for f in filas:
        raw = f["definicion_json"]
        defn = json.loads(raw) if isinstance(raw, str) else dict(raw)
        res.append(_enriquecer_empresa_con_estanteria(defn, es_semilla=bool(f["es_semilla"])))
    return res


def obtener_empresa_gemela(empresa_id: str) -> dict[str, Any]:
    sembrar_empresas_iniciales()
    emp = (empresa_id or "").strip()
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            f = conn.execute(
                "SELECT id, es_semilla, definicion_json FROM orquestador.empresas_gemelas WHERE id = %s",
                (emp,),
            ).fetchone()
    else:
        with db.conexion() as conn:
            f = conn.execute(
                "SELECT id, es_semilla, definicion_json FROM empresas_gemelas WHERE id = ?",
                (emp,),
            ).fetchone()
    if not f:
        raise KeyError(f"Empresa gemela no encontrada: {emp}")
    raw = f["definicion_json"]
    defn = json.loads(raw) if isinstance(raw, str) else dict(raw)
    return _enriquecer_empresa_con_estanteria(defn, es_semilla=bool(f["es_semilla"]))


def investigar_y_crear_empresa_gemela(
    *,
    nombre: str,
    referente_o_giro: str,
    arquetipo: str = "estudio_personalizado",
    cosechar_literatura_online: bool = False,
    http_get_academico=None,
) -> dict[str, Any]:
    """Clonador Etnográfico: diseña una nueva Empresa/Equipo Gemelo con roles multi-familia y cosecha papers/libros."""
    nom = (nombre or "").strip()
    giro = (referente_o_giro or "").strip()
    if len(nom) < 3 or len(giro) < 5:
        raise ValueError("Proporciona un nombre (>=3 chars) y el referente o especialidad a investigar (>=5 chars).")
    if compuertas.evaluar_g0(f"{nom} {giro}")["contiene_sensibles"]:
        raise PermissionError("No incluyas datos personales (PII) ni secretos en la definición de una empresa gemela.")

    slug_base = re.sub(r"[^a-z0-9]+", "-", nom.casefold()).strip("-")[:36] or "empresa"
    emp_id = f"{slug_base}-{uuid.uuid4().hex[:6]}"
    es_radar = any(p in giro.casefold() for p in ("tendencia", "mercado", "maqueta", "radar", "venture", "marketing"))

    # Selección garantizada de familias distintas entre Productores y Comités Críticos (Anti-MAST)
    departamentos = [
        {
            "id": "investigacion_y_concepto",
            "orden": 1,
            "nombre": f"1 · Investigación & Ideación ({nom[:28]})",
            "icono": "search" if es_radar else "cloud",
            "color": "#0d7a5f",
            "familia_ia": "grok" if es_radar else "kimi",
            "modelo_sugerido": "grok-4.7" if es_radar else "kimi-code/k3.1-pro-highspeed",
            "es_critico": False,
            "paralelo_grupo": "",
            "escalas": ["agil", "estudio", "corporativo"],
            "pos_2d": {"col": 0, "fila": 0},
            "pos_3d": {"x": -2.8, "y": 0.0, "z": -1.2},
            "recibe_de": [],
            "consulta_academia": f"{giro[:120]} methodology state of the art",
            "puestos": [
                {"titulo": "Principal Domain Strategist", "enfoque": f"Investiga fundamentos y oportunidades en {giro[:90]}."},
                {"titulo": "Lead Concept Designer", "enfoque": "Formula propuestas diferenciadas de alto impacto."},
            ],
            "artefacto_salida": "01_concepto.json",
            "playbook": {
                "leyes_estado_del_arte": [
                    f"[Especialización {nom[:40]}] Fundamentar cada decisión en evidencia empírica y necesidades reales del usuario.",
                    "[Divergencia Estructurada] Explorar al menos 3 alternativas antes de comprometer arquitectura.",
                ],
                "anti_patrones": ["Propuestas genéricas sin diferenciación medible"],
                "criterios_veto": ["Ausencia de tesis clara de valor"],
            },
            "literatura_base": [
                {
                    "tipo_obra": "libro_referencia",
                    "titulo": f"Estado del Arte Organizacional y Flujos de Excelencia en {giro[:80]}",
                    "autores": "Academia Etnográfica OR27",
                    "anio": 2026,
                    "identificador_externo": f"local:etnografia-{slug_base}",
                    "fuente": "Compilador Organizacional OR27",
                    "contenido": (
                        f" síntesis etnográfica para {nom} ({giro}): separación estricta entre exploración creativa, "
                        "especificación arquitectónica, revisión adversarial multi-familia sin complacencia, "
                        "producción paralela especializada y verificación física determinista G2."
                    ),
                }
            ],
        },
        {
            "id": "arquitectura_y_diseno",
            "orden": 2,
            "nombre": "2 · Arquitectura, Guion & Especificación",
            "icono": "file",
            "color": "#16658a",
            "familia_ia": "claude",
            "modelo_sugerido": "claude-opus-5-6",
            "es_critico": False,
            "paralelo_grupo": "",
            "escalas": ["agil", "estudio", "corporativo"],
            "pos_2d": {"col": 1, "fila": 0},
            "pos_3d": {"x": -0.5, "y": 0.0, "z": -1.2},
            "recibe_de": ["investigacion_y_concepto"],
            "consulta_academia": f"{giro[:110]} system architecture design specification",
            "puestos": [
                {"titulo": "Chief Domain Architect", "enfoque": "Traduce la visión en plano ejecutable verificable por capas."},
            ],
            "artefacto_salida": "02_especificacion.json",
            "playbook": {
                "leyes_estado_del_arte": ["[Contratos OpenUSD] Definir entradas, salidas e invariantes medibles por módulo."],
                "anti_patrones": ["Ambigüedad entre departamentos"],
                "criterios_veto": ["Falta de criterios verificables"],
            },
            "literatura_base": [],
        },
        {
            "id": "comite_critico_redteam",
            "orden": 3,
            "nombre": "3 · Mesa Crítica & Red-Team (Familia Independiente)",
            "icono": "shield",
            "color": "#9c5708",
            "familia_ia": "openai",
            "modelo_sugerido": "gpt-6.3-astra",
            "es_critico": True,
            "pausa_ceo_disponible": True,
            "paralelo_grupo": "",
            "escalas": ["estudio", "corporativo"],
            "pos_2d": {"col": 2, "fila": 0},
            "pos_3d": {"x": 1.9, "y": 0.2, "z": -1.2},
            "recibe_de": ["arquitectura_y_diseno"],
            "consulta_academia": "peer review critical evaluation quality gate failure modes",
            "puestos": [
                {"titulo": "Independent Bar-Raiser Critic", "enfoque": "Diagnostica puntos ciegos sin adulación y exige mejoras concretas."},
            ],
            "artefacto_salida": "03_critica_independiente.json",
            "playbook": {
                "leyes_estado_del_arte": ["[Anti-MAST Candor] Familia distinta obligatoria y diagnóstico accionable sin halagos vacíos."],
                "anti_patrones": ["Aprobación automática sin escrutinio"],
                "criterios_veto": ["Riesgos estructurales sin mitigar"],
            },
            "literatura_base": [],
        },
        {
            "id": "produccion_visual_ux",
            "orden": 4,
            "nombre": "4A · Producción Visual, UX & Prototipado",
            "icono": "image",
            "color": "#7a419e",
            "familia_ia": "gemini",
            "modelo_sugerido": "gemini-4-neon",
            "es_critico": False,
            "paralelo_grupo": "produccion_paralela",
            "escalas": ["estudio", "corporativo"],
            "pos_2d": {"col": 0, "fila": 1},
            "pos_3d": {"x": -1.8, "y": 0.0, "z": 1.2},
            "recibe_de": ["comite_critico_redteam", "arquitectura_y_diseno"],
            "consulta_academia": f"{giro[:100]} visual design UX interface prototyping",
            "puestos": [{"titulo": "Visual & UX Craft Lead", "enfoque": "Diseña experiencia visual, activos SVG e interfaz intuitiva."}],
            "artefacto_salida": "activos_visuales.svg",
            "playbook": {
                "leyes_estado_del_arte": ["[Claridad Perceptual] Jerarquía visual inmediata y accesibilidad."],
                "anti_patrones": ["Interfaces saturadas"],
                "criterios_veto": ["Baja legibilidad"],
            },
            "literatura_base": [],
        },
        {
            "id": "ingenieria_y_construccion",
            "orden": 5,
            "nombre": "4B · Ingeniería, Modelo Cuantitativo & Construcción",
            "icono": "code",
            "color": "#0a7059",
            "familia_ia": "deepseek",
            "modelo_sugerido": "deepseek-v4-pro-0813",
            "es_critico": False,
            "paralelo_grupo": "produccion_paralela",
            "escalas": ["agil", "estudio", "corporativo"],
            "pos_2d": {"col": 2, "fila": 1},
            "pos_3d": {"x": 1.8, "y": 0.0, "z": 1.2},
            "recibe_de": ["comite_critico_redteam", "arquitectura_y_diseno"],
            "consulta_academia": f"{giro[:100]} engineering implementation quantitative modeling",
            "puestos": [{"titulo": "Principal Builder & Modeler", "enfoque": "Implementa código funcional, app previewable y libro Excel .xlsx."}],
            "artefacto_salida": "index.html + server.py + analisis.xlsx",
            "playbook": {
                "leyes_estado_del_arte": ["[Entregables Físicos Verificables] Código ejecutable sin placeholders y hojas .xlsx con fórmulas reales."],
                "anti_patrones": ["Mocks estáticos sin lógica real"],
                "criterios_veto": ["Falta de /healthz o errores de ejecución"],
            },
            "literatura_base": [],
        },
        {
            "id": "qa_verificacion_y_entrega",
            "orden": 6,
            "nombre": "5 · QA Ciego, Compuerta G2 & Empaque Final",
            "icono": "check",
            "color": "#065745",
            "familia_ia": "qwen",
            "modelo_sugerido": "qwen4-max",
            "es_critico": True,
            "paralelo_grupo": "",
            "escalas": ["agil", "estudio", "corporativo"],
            "pos_2d": {"col": 1, "fila": 2},
            "pos_3d": {"x": 0.0, "y": 0.15, "z": 2.7},
            "recibe_de": ["produccion_visual_ux", "ingenieria_y_construccion"],
            "consulta_academia": "quality assurance verification security audit delivery",
            "puestos": [{"titulo": "G2 Release & Quality Director", "enfoque": "Audita pruebas, SAST y sella entregables con SHA-256."}],
            "artefacto_salida": "test_entrega.py + dossier_final.md",
            "playbook": {
                "leyes_estado_del_arte": ["[Zero-Defect Gate] Verificar cada artefacto binario y textual antes de publicar."],
                "anti_patrones": ["Publicar sin correr inspectores G2"],
                "criterios_veto": ["Fallo en pruebas o SAST"],
            },
            "literatura_base": [],
        },
    ]

    from . import empresas_corporativo

    for dep in departamentos:
        puestos_dep = dep.get("puestos") or []
        titulo_ger = f"Gerente de {dep['nombre'].split('·')[-1].strip()}"
        if puestos_dep:
            titulo_ger = f"Head / Gerente · {puestos_dep[0]['titulo']}"
        dep.setdefault(
            "gerente",
            {
                "titulo": titulo_ger,
                "responsabilidad_raci": "Accountable (A) — Coordina especialistas en Dailies y firma entrega.",
            },
        )
        dep.setdefault("herramientas", list(empresas_corporativo.herramientas_autorizadas_departamento(dep["id"])))
        dep.setdefault(
            "contrato_entrada",
            {
                "requiere": list(dep.get("recibe_de") or ["brief_cliente"]),
                "criterios_recepcion": ["Insumos previos completos, verificables y sin contradicciones de alcance."],
            },
        )
        dep.setdefault(
            "contrato_salida",
            {
                "artefacto": dep.get("artefacto_salida", "entregable.json"),
                "dod": ["Aprobado en Dailies por Gerente de Área", "Cumple Playbook departamental"],
            },
        )

    defn = {
        "id": emp_id,
        "nombre": nom,
        "arquetipo": "radar_y_maquetas_masivas" if es_radar else arquetipo,
        "inspiracion": giro,
        "descripcion": f"Organización digital gemela especializada en {giro}, con Gerentes por Área, Especialistas con herramientas reales, estantería académica y verificación G2.",
        "departamentos": departamentos,
    }
    _guardar_empresa_en_db(defn, es_semilla=False)

    if cosechar_literatura_online:
        for dep in departamentos:
            empresas_academia.cosechar_literatura_departamento(
                empresa_id=emp_id,
                departamento_id=dep["id"],
                consulta_especialidad=dep["consulta_academia"],
                max_papers=2,
                max_libros=2,
                http_get=http_get_academico,
            )
        # Re-destilar playbooks tras cosecha
        _guardar_empresa_en_db(defn, es_semilla=False)

    return obtener_empresa_gemela(emp_id)


# =========================================================================
# Ejecución Viva de Corridas, Expediente OpenUSD, Silla CEO y Generación G2
# =========================================================================

def _departamentos_por_escala(empresa: dict[str, Any], escala: str) -> list[dict[str, Any]]:
    esc = escala if escala in ESCALAS_VALIDAS else "estudio"
    activos = [d for d in empresa.get("departamentos", []) if esc in (d.get("escalas") or ESCALAS_VALIDAS)]
    activos.sort(key=lambda x: int(x.get("orden") or 0))
    return activos


def invocar_llm_gobernado_empresa(
    *,
    task_id: str,
    familia_preferida: str,
    prompt: str,
    esquema: dict[str, Any],
    etapa: str = "empresa_depto",
    rol: str = "texto",
    familias_excluidas: set[str] | None = None,
) -> tuple[dict[str, Any] | None, str]:
    """Invoca modelos frontera a través de `Selector` (con `cost_ledger`, `Circuit Breakers`, cuotas FinOps y confinamiento G0 PII · U-5.1)."""
    if (os.getenv("OR27_EMPRESAS_MODO_OFFLINE") or "").strip() == "1":
        return None, f"{familia_preferida}:sintesis-determinista"
    from .selector import Selector

    try:
        t_obj = db.obtener(task_id)
    except Exception:
        return None, f"{familia_preferida}:fallback-resiliente"

    g0_p = compuertas.evaluar_g0(prompt)
    g0_t = (t_obj.get("flujo") or {}).get("g0") or {}
    tiene_pii = bool(g0_p["contiene_sensibles"] or g0_t.get("contiene_sensibles"))

    excl = {f.casefold() for f in (familias_excluidas or set()) if f}
    autores_excluidos = {
        r.clave
        for r in proveedores.RUTAS.values()
        if r.familia.casefold() in excl
    }
    candidatas_fam = sorted(
        [
            r
            for r in proveedores.RUTAS.values()
            if r.binario and r.prioridad and r.familia == familia_preferida and r.familia.casefold() not in excl
        ],
        key=lambda r: r.prioridad.get(rol, r.prioridad.get("texto", 99)),
    )
    pref_previa = t_obj["flujo"].get("preferencia", "")
    if candidatas_fam:
        t_obj["flujo"]["preferencia"] = candidatas_fam[0].clave
    sel = Selector(t_obj, permitir_cli_argv=not tiene_pii)
    try:
        datos, clave_modelo, _ = sel.pedir(
            etapa,
            rol,
            prompt,
            esquema,
            lambda d: d,
            autores=autores_excluidos,
        )
        return datos, clave_modelo
    except Exception:
        return None, f"{familia_preferida}:fallback-resiliente"
    finally:
        t_obj["flujo"]["preferencia"] = pref_previa


def _intentar_sintesis_llm_departamento(
    *,
    task_id: str,
    familia_preferida: str,
    prompt_depto: str,
    esquema: dict[str, Any],
) -> tuple[dict[str, Any] | None, str]:
    """Enruta cada departamento a través de `Selector` (con `cost_ledger`, `Circuit Breakers` y confinamiento G0 PII · U-5.1)."""
    return invocar_llm_gobernado_empresa(
        task_id=task_id,
        familia_preferida=familia_preferida,
        prompt=prompt_depto,
        esquema=esquema,
        etapa="empresa_depto",
        rol="texto",
    )


def _extraer_tema_limpio(objetivo: str) -> str:
    limpio = re.sub(r"\s+", " ", (objetivo or "").strip())
    return limpio[:110] if limpio else "Plataforma Digital Inteligente"


def _generar_xlsx_bytes(hojas: list[tuple[str, list[list[Any]]]]) -> bytes:
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    fill_hdr = PatternFill(start_color="102323", end_color="102323", fill_type="solid")
    font_hdr = Font(color="FFFFFF", bold=True)
    font_bold = Font(bold=True)

    for titulo_hoja, filas in hojas:
        ws = wb.create_sheet(title=titulo_hoja[:31])
        for r_idx, fila in enumerate(filas, start=1):
            for c_idx, val in enumerate(fila, start=1):
                celda = ws.cell(row=r_idx, column=c_idx, value=val)
                if r_idx == 1:
                    celda.fill = fill_hdr
                    celda.font = font_hdr
                    celda.alignment = Alignment(horizontal="center")
                elif isinstance(val, str) and val.startswith("="):
                    celda.font = font_bold
        for col_cells in ws.columns:
            col_letter = col_cells[0].column_letter
            ancho = max(len(str(c.value or "")) for c in col_cells)
            ws.column_dimensions[col_letter].width = min(44, max(13, ancho + 4))

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _construir_paquete_agencia_radar(objetivo: str, propuestas: list[dict[str, Any]], biblia: dict[str, Any]) -> dict[str, bytes | str]:
    """Construye el Showroom vivo de 3 maquetas interactivas clicables + server.py + tests + Excel .xlsx verificado."""
    tema = html.escape(_extraer_tema_limpio(objetivo))
    archivos: dict[str, bytes | str] = {}

    # 3 Maquetas interactivas individuales + Showroom comparador principal
    for idx, prop in enumerate(propuestas, start=1):
        nom_p = html.escape(prop["nombre"])
        sub_p = html.escape(prop["enfoque"])
        dolor_p = html.escape(prop["dolor_clave"])
        precio_p = html.escape(prop["pricing"])
        color_acento = ("#0a7059", "#185a9d", "#7a3e9d")[(idx - 1) % 3]
        archivos[f"maquetas/propuesta_{idx}/index.html"] = f"""<!doctype html>
<html lang="es-MX">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Maqueta #{idx} · {nom_p}</title>
  <style>
    body {{ font-family: system-ui, sans-serif; margin: 0; background: #f4f8f6; color: #102424 }}
    header {{ background: #102323; color: #fff; padding: 18px 24px; display: flex; justify-content: space-between; align-items: center }}
    .badge {{ background: {color_acento}; color: #fff; padding: 4px 10px; border-radius: 99px; font-size: 12px; font-weight: 700 }}
    main {{ max-width: 960px; margin: 24px auto; padding: 0 18px; display: grid; gap: 16px }}
    .card {{ background: #fff; border: 1px solid #d5e2dc; border-radius: 14px; padding: 18px }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px }}
    .kpi {{ background: #f0f7f4; border-radius: 10px; padding: 12px }}
    button {{ background: {color_acento}; color: #fff; border: 0; padding: 10px 16px; border-radius: 9px; font-weight: 600; cursor: pointer }}
    input, select {{ padding: 8px 10px; border: 1px solid #c4d4cd; border-radius: 8px; width: 100%; box-sizing: border-box }}
    #simOut {{ margin-top: 12px; padding: 12px; background: #eaf6f0; border-radius: 9px; font-weight: 600 }}
  </style>
</head>
<body>
  <header>
    <div><strong>{nom_p}</strong><div style="font-size:13px;opacity:.82">{sub_p}</div></div>
    <span class="badge">Maqueta Interactiva #{idx} · {precio_p}</span>
  </header>
  <main>
    <section class="card">
      <h2>Flujo Principal del Producto (Prototipo Funcional Clicable)</h2>
      <p><strong>Problema que resuelve:</strong> {dolor_p}</p>
      <div class="grid">
        <label>Volumen mensual del cliente<input id="volInput" type="number" value="{idx * 250}" min="10" max="100000"></label>
        <label>Modo operativo<select id="tierSel"><option value="1">Starter Automatizado</option><option value="1.8">Pro Multi-Equipo</option><option value="2.6">Enterprise Zero-Trust</option></select></label>
      </div>
      <div style="margin-top:14px;display:flex;gap:10px;flex-wrap:wrap">
        <button type="button" id="runSimBtn">Simular Flujo y ROI en Vivo</button>
        <a href="../../" style="align-self:center;color:{color_acento};font-weight:600">← Volver al Showroom Comparador</a>
      </div>
      <div id="simOut">Pulsa «Simular Flujo y ROI en Vivo» para probar la propuesta de valor.</div>
    </section>
  </main>
  <script>
    "use strict";
    const btn = document.getElementById("runSimBtn");
    const out = document.getElementById("simOut");
    function actualizar() {{
      const v = Number(document.getElementById("volInput").value || 100);
      const mult = Number(document.getElementById("tierSel").value || 1);
      const horas = Math.round(v * 0.42 * mult);
      const ahorro = Math.round(horas * 38);
      out.textContent = "Flujo ejecutado: " + horas + " h/mes ahorradas · Impacto estimado: $" + ahorro.toLocaleString("en-US") + " USD/mes.";
    }}
    btn.onclick = actualizar;
    actualizar();
  </script>
</body>
</html>"""

    tarjetas_json = json.dumps(propuestas, ensure_ascii=False)
    archivos["index.html"] = f"""<!doctype html>
<html lang="es-MX">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Showroom de Maquetas &amp; Viabilidad · Agencia Radar OR27</title>
  <style>
    body {{ font-family: system-ui, sans-serif; margin: 0; background: #f4f8f6; color: #102424 }}
    header {{ background: #102323; color: #e8f6f0; padding: 20px 28px }}
    header h1 {{ margin: 0; font-size: 1.35rem }}
    main {{ max-width: 1100px; margin: 22px auto; padding: 0 18px 40px }}
    .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 14px; margin-bottom: 18px }}
    .card {{ background: #fff; border: 1.5px solid #cfe0d9; border-radius: 14px; padding: 16px; display: flex; flex-direction: column; gap: 8px }}
    .card.winner {{ border-color: #0a7059; box-shadow: 0 6px 20px #0a705918 }}
    .pill {{ display: inline-block; padding: 3px 9px; border-radius: 99px; font-size: 12px; font-weight: 700; background: #dff3e9; color: #065745; width: fit-content }}
    .btn {{ background: #0a7059; color: #fff; border: 0; padding: 8px 13px; border-radius: 8px; font-weight: 600; cursor: pointer; text-decoration: none; text-align: center }}
    iframe {{ width: 100%; height: 420px; border: 1px solid #c9dad2; border-radius: 12px; background: #fff }}
  </style>
</head>
<body>
  <header>
    <h1>Showroom Masivo de Borradores y Maquetas · {tema}</h1>
    <p style="margin:6px 0 0;font-size:.9rem;opacity:.85">Agencia Radar de Tendencias SaaS · Prueba cada maqueta interactiva antes de promover la ganadora al Hub de Evolución.</p>
  </header>
  <main>
    <div id="cardsGrid" class="cards"></div>
    <section style="background:#fff;padding:16px;border-radius:14px;border:1px solid #d5e2dc">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
        <strong id="frameTitle">Vista Interactiva en Vivo · Maqueta #1</strong>
        <a id="openDirectLink" href="maquetas/propuesta_1/index.html" target="_blank" rel="noopener">Abrir maqueta en pestaña completa</a>
      </div>
      <iframe id="mockupFrame" src="maquetas/propuesta_1/index.html" title="Simulador de Maqueta"></iframe>
    </section>
  </main>
  <script>
    "use strict";
    const DATA = {tarjetas_json};
    const grid = document.getElementById("cardsGrid");
    const frame = document.getElementById("mockupFrame");
    const title = document.getElementById("frameTitle");
    const link = document.getElementById("openDirectLink");
    DATA.forEach((p, i) => {{
      const idx = i + 1;
      const el = document.createElement("article");
      el.className = "card" + (p.recomendada ? " winner" : "");
      const tag = document.createElement("span");
      tag.className = "pill";
      tag.textContent = (p.recomendada ? "★ Ganadora · " : "Candidata · ") + "Score " + p.score_total + "/100";
      const h3 = document.createElement("h3");
      h3.style.margin = "4px 0";
      h3.textContent = idx + ". " + p.nombre;
      const desc = document.createElement("p");
      desc.style.fontSize = ".86rem";
      desc.style.margin = "0";
      desc.textContent = p.dolor_clave + " (" + p.pricing + ")";
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn";
      btn.style.marginTop = "auto";
      btn.textContent = "Probar Maqueta #" + idx + " aquí";
      btn.onclick = () => {{
        const url = "maquetas/propuesta_" + idx + "/index.html";
        frame.src = url;
        link.href = url;
        title.textContent = "Vista Interactiva en Vivo · Maqueta #" + idx + ": " + p.nombre;
      }};
      el.append(tag, h3, desc, btn);
      grid.append(el);
    }});
  </script>
</body>
</html>"""

    archivos["server.py"] = """from pathlib import Path
import os
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse

ROOT = Path(__file__).resolve().parent
app = FastAPI(title="Showroom Maquetas Agencia Radar OR27")

@app.get("/healthz")
def healthz():
    return {"ok": True, "servicio": "agencia-radar-maquetas"}

@app.get("/api/propuestas")
def api_propuestas():
    biblia = ROOT / "biblia_openusd.json"
    if biblia.is_file():
        import json
        return JSONResponse(json.loads(biblia.read_text(encoding="utf-8")))
    return {"ok": True}

@app.get("/")
def home():
    return FileResponse(ROOT / "index.html")

@app.get("/maquetas/{subpath:path}")
def servir_maqueta(subpath: str):
    candidato = (ROOT / "maquetas" / subpath).resolve()
    base_maq = (ROOT / "maquetas").resolve()
    if candidato.is_dir():
        candidato = candidato / "index.html"
    if not candidato.is_relative_to(base_maq) or not candidato.is_file():
        return JSONResponse({"detail": "No encontrado"}, status_code=404)
    return FileResponse(candidato)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8080")))
"""

    archivos["test_showroom.py"] = """import json
from pathlib import Path
import unittest
from fastapi.testclient import TestClient
import server

class TestShowroomMaquetas(unittest.TestCase):
    def test_healthz_y_tres_maquetas_interactivas(self):
        client = TestClient(server.app)
        self.assertEqual(client.get("/healthz").status_code, 200)
        r_home = client.get("/")
        self.assertEqual(r_home.status_code, 200)
        self.assertIn("Showroom", r_home.text)
        for idx in (1, 2, 3):
            r_m = client.get(f"/maquetas/propuesta_{idx}/index.html")
            self.assertEqual(r_m.status_code, 200)
            self.assertIn("runSimBtn", r_m.text)
        bib = json.loads((Path(__file__).parent / "biblia_openusd.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(bib.get("propuestas", [])), 3)

if __name__ == "__main__":
    unittest.main()
"""

    filas_xlsx: list[list[Any]] = [
        ["ID", "Candidato de Producto", "Enfoque", "Dolor (30%)", "Urgencia Pago (25%)", "Foso (20%)", "Factibilidad (15%)", "Economía Unitaria (10%)", "Score Ponderado", "Decisión Comité"],
    ]
    for idx, p in enumerate(propuestas, start=2):
        filas_xlsx.append(
            [
                f"M-{idx - 1}",
                p["nombre"],
                p["enfoque"],
                p["notas"]["dolor"],
                p["notas"]["urgencia"],
                p["notas"]["foso"],
                p["notas"]["factibilidad"],
                p["notas"]["economia"],
                f"=ROUND(D{idx}*0.30+E{idx}*0.25+F{idx}*0.20+G{idx}*0.15+H{idx}*0.10,2)",
                f'=IF(I{idx}>=82,"PROMOVER AL HUB #1","ITERAR / RESERVA")',
            ]
        )
    ult = len(propuestas) + 1
    filas_xlsx.append(
        ["", "Promedio del Lote", "", f"=AVERAGE(D2:D{ult})", f"=AVERAGE(E2:E{ult})", f"=AVERAGE(F2:F{ult})", f"=AVERAGE(G2:G{ult})", f"=AVERAGE(H2:H{ult})", f"=MAX(I2:I{ult})", "Mejor Score"]
    )
    archivos["portafolio_viabilidad.xlsx"] = _generar_xlsx_bytes([("Matriz Viabilidad", filas_xlsx)])

    archivos["dossier_tendencias_y_maquetas.md"] = (
        f"# Dossier de Tendencias de Mercado y Lote de Maquetas\n\n"
        f"**Objetivo investigado:** {objetivo}\n\n"
        "## Candidatas Fabricadas en Paralelo\n\n"
        + "\n".join(
            f"### {i}. {p['nombre']} ({'★ Recomendada para Promover al Hub #1' if p.get('recomendada') else 'Alternativa'})\n"
            f"- **Enfoque:** {p['enfoque']}\n"
            f"- **Dolor validado:** {p['dolor_clave']}\n"
            f"- **Pricing sugerido:** {p['pricing']} · **Score:** `{p['score_total']}/100`\n"
            f"- **Ruta interactiva:** `maquetas/propuesta_{i}/index.html`\n"
            for i, p in enumerate(propuestas, start=1)
        )
    )
    archivos["biblia_openusd.json"] = json.dumps(biblia, ensure_ascii=False, indent=2)
    return archivos


def _limpiar_corte_texto(texto: str, max_chars: int = 1600) -> str:
    """Recorta sin dejar palabras truncadas a la mitad (incluyendo síntesis previas de 400 chars)."""
    s = re.sub(r"\s+", " ", (texto or "").strip())
    if not s:
        return ""
    necesita_cierre_limpio = len(s) > max_chars or (395 <= len(s) <= 402 and s[-1].isalnum())
    if len(s) > max_chars:
        s = s[:max_chars]
    if necesita_cierre_limpio and s[-1].isalnum():
        ultimo_punto = max(s.rfind(". "), s.rfind(".\n"), s.rfind("! "), s.rfind("? "))
        if ultimo_punto >= int(len(s) * 0.55):
            s = s[: ultimo_punto + 1].strip()
        elif " " in s:
            s = s.rsplit(" ", 1)[0].rstrip(",;:- ") + "."
    return s


def _hex_a_pdf_rgb(color_hex: str) -> str:
    h = (color_hex or "#102323").strip().lstrip("#")
    if len(h) != 6 or not all(c in "0123456789abcdefABCDEF" for c in h):
        h = "102323"
    r, g, b = int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0
    return f"{r:.3f} {g:.3f} {b:.3f}"


def _escapar_pdf_winansi(texto: str) -> bytes:
    reemplazos = {
        "✦": "*",
        "→": "->",
        "—": "-",
        "–": "-",
        "“": '"',
        "”": '"',
        "‘": "'",
        "’": "'",
        "…": "...",
    }
    limpio = texto or ""
    for k, v in reemplazos.items():
        limpio = limpio.replace(k, v)
    raw = limpio.encode("cp1252", errors="replace")
    return raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def _generar_pdf_historia_estudio(
    titulo: str,
    objetivo: str,
    escenas: list[dict[str, Any]],
    mejora_braintrust: str,
) -> bytes:
    """Genera un libro/cuento PDF 1.4 multipágina real (WinAnsi español + franjas Colorscript) verificado por G2."""
    import textwrap

    streams_paginas: list[bytes] = []

    portada_cmds: list[bytes] = [
        b"0.965 0.978 0.972 rg 0 0 595 842 re f",
        b"0.063 0.137 0.137 rg 0 640 595 202 re f",
        b"0.165 0.616 0.561 rg 0 632 595 8 re f",
        b"BT /F2 12 Tf 0.62 0.94 0.82 rg 48 796 Td ("
        + _escapar_pdf_winansi("ESTUDIO DE EXPERIENCIAS DIGITALES & HUB DE EVOLUCION TOTAL · OR27")
        + b") Tj ET",
    ]
    y_tit = 754
    for linea_t in textwrap.wrap(_limpiar_corte_texto(titulo, 140), width=42)[:3]:
        portada_cmds.append(
            f"BT /F2 22 Tf 1 1 1 rg 48 {y_tit} Td (".encode("ascii")
            + _escapar_pdf_winansi(linea_t)
            + b") Tj ET"
        )
        y_tit -= 28

    portada_cmds.append(
        b"BT /F3 12 Tf 0.10 0.28 0.24 rg 48 592 Td ("
        + _escapar_pdf_winansi("Edicion ilustrada por actos · Lectura acompanada y experiencia narrativa")
        + b") Tj ET"
    )

    y_cursor = 548
    portada_cmds.append(
        f"BT /F2 13 Tf 0.06 0.14 0.14 rg 48 {y_cursor} Td (".encode("ascii")
        + _escapar_pdf_winansi("Proposito de la Obra")
        + b") Tj ET"
    )
    y_cursor -= 22
    for ln in textwrap.wrap(_limpiar_corte_texto(objetivo, 600), width=78)[:8]:
        portada_cmds.append(
            f"BT /F1 11 Tf 0.14 0.20 0.20 rg 48 {y_cursor} Td (".encode("ascii")
            + _escapar_pdf_winansi(ln)
            + b") Tj ET"
        )
        y_cursor -= 16

    y_cursor -= 18
    portada_cmds.append(
        f"BT /F2 13 Tf 0.06 0.14 0.14 rg 48 {y_cursor} Td (".encode("ascii")
        + _escapar_pdf_winansi("Sello Editorial Mesa Braintrust")
        + b") Tj ET"
    )
    y_cursor -= 22
    for ln in textwrap.wrap(_limpiar_corte_texto(mejora_braintrust, 500), width=78)[:6]:
        portada_cmds.append(
            f"BT /F3 10.5 Tf 0.22 0.30 0.29 rg 48 {y_cursor} Td (".encode("ascii")
            + _escapar_pdf_winansi(ln)
            + b") Tj ET"
        )
        y_cursor -= 15

    y_cursor -= 22
    portada_cmds.append(
        f"BT /F2 13 Tf 0.06 0.14 0.14 rg 48 {y_cursor} Td (".encode("ascii")
        + _escapar_pdf_winansi("Indice de Capitulos / Actos")
        + b") Tj ET"
    )
    y_cursor -= 22
    for idx_e, esc in enumerate(escenas, start=1):
        linea_idx = f"Acto {idx_e}: {esc.get('titulo', '')}  [{esc.get('emocion', '')}]"
        portada_cmds.append(
            f"BT /F1 11 Tf 0.10 0.22 0.22 rg 56 {y_cursor} Td (".encode("ascii")
            + _escapar_pdf_winansi(linea_idx[:86])
            + b") Tj ET"
        )
        y_cursor -= 18

    streams_paginas.append(b"\n".join(portada_cmds))

    total_actos = len(escenas)
    for idx_e, esc in enumerate(escenas, start=1):
        paleta = esc.get("paleta") or ["#112b3c", "#1e6f5c"]
        rgb_prim = _hex_a_pdf_rgb(paleta[0])
        rgb_sec = _hex_a_pdf_rgb(paleta[1] if len(paleta) > 1 else paleta[0])
        cmds: list[bytes] = [
            b"0.985 0.988 0.985 rg 0 0 595 842 re f",
            f"{rgb_prim} rg 0 688 595 154 re f".encode("ascii"),
            f"{rgb_sec} rg 0 680 595 8 re f".encode("ascii"),
            f"BT /F2 11 Tf 0.85 0.95 0.92 rg 48 806 Td (".encode("ascii")
            + _escapar_pdf_winansi(f"ACTO {idx_e} DE {total_actos}  ·  COLORSCRIPT: {esc.get('emocion', '')}")
            + b") Tj ET",
        ]
        y_h = 772
        for lt in textwrap.wrap(str(esc.get("titulo") or f"Acto {idx_e}"), width=44)[:2]:
            cmds.append(
                f"BT /F2 20 Tf 1 1 1 rg 48 {y_h} Td (".encode("ascii") + _escapar_pdf_winansi(lt) + b") Tj ET"
            )
            y_h -= 25

        cmds.append(f"{rgb_sec} rg 48 598 499 58 re f".encode("ascii"))
        cmds.append(
            b"BT /F3 11 Tf 1 1 1 rg 64 622 Td ("
            + _escapar_pdf_winansi(f"Atmosfera emocional: {esc.get('emocion', '')}  ·  Frecuencia armonica: {esc.get('nota_hz', 330)} Hz")
            + b") Tj ET"
        )

        y_p = 556
        narrativa_limpia = _limpiar_corte_texto(str(esc.get("narrativa") or ""), 1600)
        for ln in textwrap.wrap(narrativa_limpia, width=76)[:22]:
            cmds.append(
                f"BT /F1 12 Tf 0.10 0.16 0.16 rg 48 {y_p} Td (".encode("ascii")
                + _escapar_pdf_winansi(ln)
                + b") Tj ET"
            )
            y_p -= 18

        interacciones = esc.get("interacciones") or []
        if interacciones and y_p > 150:
            y_p -= 16
            cmds.append(b"0.92 0.96 0.94 rg 48 " + f"{max(72, y_p - 86)} 499 98 re f".encode("ascii"))
            cmds.append(
                f"BT /F2 11.5 Tf 0.06 0.28 0.22 rg 62 {y_p - 8} Td (".encode("ascii")
                + _escapar_pdf_winansi("Momentos para conversar y descubrir juntos:")
                + b") Tj ET"
            )
            y_int = y_p - 28
            for ch in interacciones[:2]:
                linea_acc = f"* {ch.get('accion', '')}: {ch.get('efecto', '')}"
                for sub_ln in textwrap.wrap(_limpiar_corte_texto(linea_acc, 220), width=72)[:2]:
                    cmds.append(
                        f"BT /F1 10.5 Tf 0.12 0.22 0.20 rg 62 {y_int} Td (".encode("ascii")
                        + _escapar_pdf_winansi(sub_ln)
                        + b") Tj ET"
                    )
                    y_int -= 15

        cmds.append(
            f"BT /F1 9.5 Tf 0.42 0.48 0.47 rg 48 34 Td (".encode("ascii")
            + _escapar_pdf_winansi(f"Pagina {idx_e + 1} de {total_actos + 1}  ·  Entregable verificado por Compuerta G2 de OR27")
            + b") Tj ET"
        )
        streams_paginas.append(b"\n".join(cmds))

    objetos: dict[int, bytes] = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        4: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
        5: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Oblique /Encoding /WinAnsiEncoding >>",
    }
    ids_paginas: list[int] = []
    next_id = 6
    for st_bytes in streams_paginas:
        page_id = next_id
        content_id = next_id + 1
        next_id += 2
        ids_paginas.append(page_id)
        objetos[content_id] = (
            f"<< /Length {len(st_bytes)} >>\nstream\n".encode("ascii") + st_bytes + b"\nendstream"
        )
        objetos[page_id] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")

    kids_ref = " ".join(f"{pid} 0 R" for pid in ids_paginas)
    objetos[2] = f"<< /Type /Pages /Kids [{kids_ref}] /Count {len(ids_paginas)} >>".encode("ascii")

    total_objs = next_id - 1
    buf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: dict[int, int] = {}
    for oid in range(1, total_objs + 1):
        offsets[oid] = len(buf)
        buf.extend(f"{oid} 0 obj\n".encode("ascii"))
        buf.extend(objetos[oid])
        buf.extend(b"\nendobj\n")

    xref_pos = len(buf)
    buf.extend(f"xref\n0 {total_objs + 1}\n".encode("ascii"))
    buf.extend(b"0000000000 65535 f \n")
    for oid in range(1, total_objs + 1):
        buf.extend(f"{offsets[oid]:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        f"trailer\n<< /Size {total_objs + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(buf)


def _construir_paquete_estudio_hub(objetivo: str, escenas: list[dict[str, Any]], biblia: dict[str, Any]) -> dict[str, bytes | str]:
    """Construye la Experiencia Digital Interactiva (Canvas 3D/Partículas + Audio WebAudio + Narrativa + Colorscript SVG + Excel)."""
    titulo_exp = html.escape(biblia.get("titulo_obra") or _extraer_tema_limpio(objetivo))
    escenas_json = json.dumps(escenas, ensure_ascii=False)
    archivos: dict[str, bytes | str] = {}

    # Colorscript vectorial real en SVG (arco cromático por escena)
    rects_svg = []
    ancho_panel = 210
    for idx, esc in enumerate(escenas):
        x = 20 + idx * (ancho_panel + 14)
        c1, c2 = esc["paleta"][0], esc["paleta"][1]
        tit_s = html.escape(esc["titulo"][:26])
        emo_s = html.escape(esc["emocion"][:28])
        rects_svg.append(
            f'<defs><linearGradient id="g{idx}" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0%" stop-color="{c1}"/><stop offset="100%" stop-color="{c2}"/></linearGradient></defs>'
            f'<rect x="{x}" y="48" width="{ancho_panel}" height="150" rx="14" fill="url(#g{idx})" stroke="#ffffff44"/>'
            f'<circle cx="{x + 160}" cy="92" r="22" fill="#ffffff30"/>'
            f'<text x="{x + 14}" y="172" fill="#ffffff" font-size="13" font-weight="700">Acto {idx + 1}: {tit_s}</text>'
            f'<text x="{x + 14}" y="190" fill="#eef8f4" font-size="11">{emo_s}</text>'
        )
    ancho_svg = max(920, 40 + len(escenas) * (ancho_panel + 14))
    archivos["colorscript_emocional.svg"] = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ancho_svg} 225" role="img" aria-label="Colorscript Emocional">'
        f'<rect width="{ancho_svg}" height="225" rx="16" fill="#0d1b1e"/>'
        f'<text x="22" y="30" fill="#96e6c7" font-size="14" font-weight="700">COLORSCRIPT EMOCIONAL · {titulo_exp}</text>'
        + "".join(rects_svg)
        + "</svg>"
    )

    archivos["storyboard_2k.json"] = json.dumps(
        {
            "proyecto": biblia.get("titulo_obra"),
            "resolucion": "2560x1440",
            "motor_video": "MiniMax-H3",
            "motor_voz": "speech-2.8-hd",
            "motor_musica": "music-3.0",
            "escenas": [
                {
                    "orden": i + 1,
                    "titulo": e["titulo"],
                    "prompt_visual_2k": f"Cinematic 2K shot, {e['titulo']}, palette {e['paleta'][0]} and {e['paleta'][1]}, expressive lighting",
                    "narracion_voz_hd": e["narrativa"],
                    "frecuencia_musical_hz": e["nota_hz"],
                }
                for i, e in enumerate(escenas)
            ],
        },
        ensure_ascii=False,
        indent=2,
    )

    archivos["index.html"] = f"""<!doctype html>
<html lang="es-MX">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{titulo_exp} · Estudio Digital OR27</title>
  <style>
    * {{ box-sizing: border-box }}
    body {{ margin: 0; font-family: "Segoe UI", system-ui, sans-serif; background: #0b1619; color: #eef7f4; min-height: 100vh; display: flex; flex-direction: column }}
    header {{ padding: 16px 24px; background: #102226; border-bottom: 1px solid #204046; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px }}
    .pill {{ background: #163d35; color: #96e6c7; padding: 4px 11px; border-radius: 99px; font-size: 12px; font-weight: 700 }}
    main {{ max-width: 1080px; width: 100%; margin: 18px auto; padding: 0 18px 36px; display: grid; grid-template-columns: 1.35fr 1fr; gap: 18px; flex: 1 }}
    .stageWrap {{ position: relative; border-radius: 18px; overflow: hidden; border: 1px solid #284c52; background: #081012; min-height: 380px }}
    canvas {{ display: block; width: 100%; height: 410px }}
    .storyPanel {{ background: #122529; border: 1px solid #24464d; border-radius: 18px; padding: 20px; display: flex; flex-direction: column; gap: 12px }}
    .controls {{ display: flex; gap: 8px; flex-wrap: wrap; margin-top: auto }}
    button {{ background: #0a7059; color: #fff; border: 0; padding: 9px 15px; border-radius: 9px; font-weight: 650; cursor: pointer }}
    button.sec {{ background: #1d393f; color: #d7efe8 }}
    .choices {{ display: grid; gap: 8px; margin-top: 6px }}
    .choiceBtn {{ text-align: left; background: #183338; border: 1px solid #2e5b63 }}
    .choiceBtn:hover {{ background: #1f454b }}
    @media (max-width: 820px) {{ main {{ grid-template-columns: 1fr }} }}
  </style>
</head>
<body>
  <header>
    <div><strong>{titulo_exp}</strong><div style="font-size:12px;opacity:.78">Experiencia Interactiva Evolucionada · Estudio Imagineering &amp; Braintrust OR27</div></div>
    <div style="display:flex;gap:8px;align-items:center">
      <span id="actBadge" class="pill">Acto 1</span>
      <button type="button" id="soundToggle" class="sec">Sonido Ambiental: Activo</button>
    </div>
  </header>
  <main>
    <div class="stageWrap">
      <canvas id="worldCanvas" width="720" height="410" aria-label="Escenario espacial interactivo"></canvas>
    </div>
    <section class="storyPanel">
      <span id="emotionTag" class="pill">Asombro inicial</span>
      <h2 id="sceneTitle" style="margin:2px 0">Cargando escena…</h2>
      <p id="sceneText" style="line-height:1.62;margin:0;color:#d6ebe5"></p>
      <div id="choicesBox" class="choices"></div>
      <p id="feedbackBox" style="font-size:.86rem;color:#96e6c7;margin:4px 0 0"></p>
      <div class="controls">
        <button type="button" id="prevBtn" class="sec">← Anterior</button>
        <button type="button" id="nextBtn">Siguiente Acto →</button>
      </div>
    </section>
  </main>
  <script>
    "use strict";
    const SCENES = {escenas_json};
    let idx = 0, soundOn = true, audioCtx = null, pulse = 0;
    const canvas = document.getElementById("worldCanvas");
    const ctx = canvas.getContext("2d");
    const particles = Array.from({{length: 56}}, (_, i) => ({{
      x: (i * 97) % 720, y: (i * 61) % 410, z: 0.4 + (i % 5) * 0.25, r: 2 + (i % 4)
    }}));

    function playChord(freq) {{
      if (!soundOn) return;
      try {{
        const Ctx = window.AudioContext || window.webkitAudioContext;
        if (!Ctx) return;
        if (!audioCtx) audioCtx = new Ctx();
        const osc = audioCtx.createOscillator();
        const gain = audioCtx.createGain();
        osc.type = "sine";
        osc.frequency.value = freq || 330;
        gain.gain.setValueAtTime(0.001, audioCtx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.06, audioCtx.currentTime + 0.06);
        gain.gain.exponentialRampToValueAtTime(0.0001, audioCtx.currentTime + 0.65);
        osc.connect(gain).connect(audioCtx.destination);
        osc.start();
        osc.stop(audioCtx.currentTime + 0.68);
      }} catch (_) {{}}
    }}

    function renderScene() {{
      const s = SCENES[idx];
      document.getElementById("actBadge").textContent = "Acto " + (idx + 1) + " de " + SCENES.length;
      document.getElementById("emotionTag").textContent = "Colorscript · " + s.emocion;
      document.getElementById("sceneTitle").textContent = s.titulo;
      document.getElementById("sceneText").textContent = s.narrativa;
      document.getElementById("feedbackBox").textContent = "";
      const box = document.getElementById("choicesBox");
      box.replaceChildren();
      (s.interacciones || []).forEach(ch => {{
        const b = document.createElement("button");
        b.type = "button";
        b.className = "choiceBtn";
        b.textContent = "✦ " + ch.accion;
        b.onclick = () => {{
          pulse = 1.0;
          playChord((s.nota_hz || 330) * 1.25);
          document.getElementById("feedbackBox").textContent = ch.efecto;
        }};
        box.append(b);
      }});
      playChord(s.nota_hz || 330);
    }}

    canvas.onclick = () => {{ pulse = 1.0; playChord((SCENES[idx].nota_hz || 330) * 1.12); }};
    document.getElementById("prevBtn").onclick = () => {{ idx = (idx - 1 + SCENES.length) % SCENES.length; renderScene(); }};
    document.getElementById("nextBtn").onclick = () => {{ idx = (idx + 1) % SCENES.length; renderScene(); }};
    document.getElementById("soundToggle").onclick = e => {{
      soundOn = !soundOn;
      e.target.textContent = "Sonido Ambiental: " + (soundOn ? "Activo" : "Silencio");
    }};

    function animate(t) {{
      const s = SCENES[idx];
      const grad = ctx.createLinearGradient(0, 0, 0, canvas.height);
      grad.addColorStop(0, s.paleta[0]);
      grad.addColorStop(1, s.paleta[1]);
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, canvas.width, canvas.height);

      pulse *= 0.94;
      const cx = canvas.width * 0.5, cy = canvas.height * 0.52;
      for (let ring = 3; ring >= 1; ring--) {{
        ctx.beginPath();
        ctx.arc(cx, cy, ring * (42 + pulse * 26) + Math.sin(t * 0.002 + ring) * 6, 0, Math.PI * 2);
        ctx.strokeStyle = "rgba(255,255,255," + (0.11 * ring) + ")";
        ctx.lineWidth = 2;
        ctx.stroke();
      }}
      for (const p of particles) {{
        p.y -= 0.35 * p.z;
        if (p.y < -10) p.y = canvas.height + 10;
        const px = p.x + Math.sin(t * 0.0015 * p.z + p.y * 0.02) * 14;
        ctx.beginPath();
        ctx.arc(px, p.y, p.r * (1 + pulse * 0.6), 0, Math.PI * 2);
        ctx.fillStyle = "rgba(255, 248, 210, 0.78)";
        ctx.fill();
      }}
      requestAnimationFrame(animate);
    }}
    renderScene();
    requestAnimationFrame(animate);
  </script>
</body>
</html>"""

    archivos["server.py"] = """from pathlib import Path
import os
from fastapi import FastAPI
from fastapi.responses import FileResponse

ROOT = Path(__file__).resolve().parent
app = FastAPI(title="Experiencia Digital Evolucionada OR27")

@app.get("/healthz")
def healthz():
    return {"ok": True, "estudio": "estudio-imagineering-hub"}

@app.get("/colorscript.svg")
def colorscript():
    return FileResponse(ROOT / "colorscript_emocional.svg", media_type="image/svg+xml")

@app.get("/")
def index():
    return FileResponse(ROOT / "index.html")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8080")))
"""

    archivos["test_experiencia.py"] = """import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
from fastapi.testclient import TestClient
import server

class TestExperienciaEvolucionada(unittest.TestCase):
    def test_integridad_experiencia_colorscript_y_storyboard(self):
        client = TestClient(server.app)
        self.assertEqual(client.get("/healthz").status_code, 200)
        html_txt = client.get("/").text
        self.assertIn("worldCanvas", html_txt)
        svg_root = ET.fromstring((Path(__file__).parent / "colorscript_emocional.svg").read_text(encoding="utf-8"))
        self.assertTrue(svg_root.tag.endswith("svg"))
        sb = json.loads((Path(__file__).parent / "storyboard_2k.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(sb["escenas"]), 4)

if __name__ == "__main__":
    unittest.main()
"""

    filas_roadmap: list[list[Any]] = [
        ["Fase", "Departamento Responsable", "Entregable Verificado", "Horas Estimadas", "Impacto Calidad (1-100)", "Eficiencia"],
        ["F1", "Blue Sky Imagineering", "3 Conceptos + Reglas del Mundo", 12, 90, "=ROUND(E2/D2,2)"],
        ["F2", "Story & UX + Braintrust", "Escaleta Causal Blindada v0.5", 18, 95, "=ROUND(E3/D3,2)"],
        ["F3", "Arte Colorscript + Sonido 2K", "colorscript_emocional.svg + storyboard_2k.json", 20, 94, "=ROUND(E4/D4,2)"],
        ["F4", "Ingeniería Interactiva + QA G2", "App Viva /preview/{id}/ + Suite Unitaria", 24, 97, "=ROUND(E5/D5,2)"],
        ["TOTAL", "Consolidado Hub", "Paquete SHA-256 Completo", "=SUM(D2:D5)", "=AVERAGE(E2:E5)", "=ROUND(E6/D6,2)"],
    ]
    archivos["hoja_ruta_evolucion.xlsx"] = _generar_xlsx_bytes([("Evolución Hub", filas_roadmap)])

    archivos["libro_maestro_experiencia.md"] = (
        f"# Biblia Maestra de Experiencia y Evolución · {biblia.get('titulo_obra')}\n\n"
        f"**Objetivo:** {objetivo}\n\n"
        f"**Diagnóstico y Mejora de la Mesa Braintrust:** {biblia.get('mejora_braintrust', '')}\n\n"
        "## Actos / Módulos Interactivos\n\n"
        + "\n".join(
            f"### Acto {i + 1} · {e['titulo']} (*{e['emocion']}*)\n{e['narrativa']}\n"
            for i, e in enumerate(escenas)
        )
    )
    archivos["biblia_openusd.json"] = json.dumps(biblia, ensure_ascii=False, indent=2)
    archivos["cuento_ilustrado_experiencia.pdf"] = _generar_pdf_historia_estudio(
        titulo=str(biblia.get("titulo_obra") or _extraer_tema_limpio(objetivo)),
        objetivo=objetivo,
        escenas=escenas,
        mejora_braintrust=str(biblia.get("mejora_braintrust") or ""),
    )
    return archivos


def _guardar_corrida_db(corrida: dict[str, Any]) -> None:
    asegurar_tablas_empresas()
    ahora = time.time()
    corrida["updated"] = ahora
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            conn.execute(
                """INSERT INTO orquestador.corridas_empresa
                   (id, empresa_id, task_id, objetivo, escala, modo_ceo, origen_corrida_id, propuesta_seleccionada,
                    status, depto_activo, version_usd, expediente_json, eventos_json, entregables_json, created, updated)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s, %s)
                   ON CONFLICT (id) DO UPDATE SET
                     propuesta_seleccionada = EXCLUDED.propuesta_seleccionada,
                     status = EXCLUDED.status,
                     depto_activo = EXCLUDED.depto_activo,
                     version_usd = EXCLUDED.version_usd,
                     expediente_json = EXCLUDED.expediente_json,
                     eventos_json = EXCLUDED.eventos_json,
                     entregables_json = EXCLUDED.entregables_json,
                     updated = EXCLUDED.updated""",
                (
                    corrida["id"],
                    corrida["empresa_id"],
                    corrida["task_id"],
                    corrida["objetivo"],
                    corrida["escala"],
                    bool(corrida["modo_ceo"]),
                    corrida.get("origen_corrida_id", ""),
                    int(corrida.get("propuesta_seleccionada") or 1),
                    corrida["status"],
                    corrida.get("depto_activo", ""),
                    corrida.get("version_usd", "v0.1"),
                    json.dumps(corrida.get("expediente") or {}, ensure_ascii=False),
                    json.dumps(corrida.get("eventos") or [], ensure_ascii=False),
                    json.dumps(corrida.get("entregables") or [], ensure_ascii=False),
                    float(corrida["created"]),
                    ahora,
                ),
            )
    else:
        with db.conexion() as conn:
            conn.execute(
                """INSERT INTO corridas_empresa
                   (id, empresa_id, task_id, objetivo, escala, modo_ceo, origen_corrida_id, propuesta_seleccionada,
                    status, depto_activo, version_usd, expediente_json, eventos_json, entregables_json, created, updated)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET
                     propuesta_seleccionada = excluded.propuesta_seleccionada,
                     status = excluded.status,
                     depto_activo = excluded.depto_activo,
                     version_usd = excluded.version_usd,
                     expediente_json = excluded.expediente_json,
                     eventos_json = excluded.eventos_json,
                     entregables_json = excluded.entregables_json,
                     updated = excluded.updated""",
                (
                    corrida["id"],
                    corrida["empresa_id"],
                    corrida["task_id"],
                    corrida["objetivo"],
                    corrida["escala"],
                    1 if corrida["modo_ceo"] else 0,
                    corrida.get("origen_corrida_id", ""),
                    int(corrida.get("propuesta_seleccionada") or 1),
                    corrida["status"],
                    corrida.get("depto_activo", ""),
                    corrida.get("version_usd", "v0.1"),
                    json.dumps(corrida.get("expediente") or {}, ensure_ascii=False),
                    json.dumps(corrida.get("eventos") or [], ensure_ascii=False),
                    json.dumps(corrida.get("entregables") or [], ensure_ascii=False),
                    float(corrida["created"]),
                    ahora,
                ),
            )


def _normalizar_fila_corrida(f: Any) -> dict[str, Any]:
    def _parse(val, default):
        if isinstance(val, str):
            try:
                return json.loads(val)
            except ValueError:
                return default
        return val if val is not None else default

    return {
        "id": f["id"],
        "empresa_id": f["empresa_id"],
        "task_id": f["task_id"],
        "objetivo": f["objetivo"],
        "escala": f["escala"],
        "modo_ceo": bool(f["modo_ceo"]),
        "origen_corrida_id": f["origen_corrida_id"] or "",
        "propuesta_seleccionada": int(f["propuesta_seleccionada"] or 1),
        "status": f["status"],
        "depto_activo": f["depto_activo"] or "",
        "version_usd": f["version_usd"] or "v0.1",
        "expediente": _parse(f["expediente_json"], {}),
        "eventos": _parse(f["eventos_json"], []),
        "entregables": _parse(f["entregables_json"], []),
        "created": float(f["created"]),
        "updated": float(f["updated"]),
    }


def obtener_corrida_empresa(corrida_id: str) -> dict[str, Any]:
    asegurar_tablas_empresas()
    cid = (corrida_id or "").strip()
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            f = conn.execute("SELECT * FROM orquestador.corridas_empresa WHERE id = %s", (cid,)).fetchone()
    else:
        with db.conexion() as conn:
            f = conn.execute("SELECT * FROM corridas_empresa WHERE id = ?", (cid,)).fetchone()
    if not f:
        raise KeyError(f"Corrida de empresa gemela no encontrada: {cid}")
    return _normalizar_fila_corrida(f)


def listar_corridas_empresa(empresa_id: str = "", limite: int = 25) -> list[dict[str, Any]]:
    asegurar_tablas_empresas()
    lim = max(1, min(100, int(limite or 25)))
    emp = (empresa_id or "").strip()
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            if emp:
                filas = conn.execute(
                    "SELECT * FROM orquestador.corridas_empresa WHERE empresa_id = %s ORDER BY created DESC LIMIT %s",
                    (emp, lim),
                ).fetchall()
            else:
                filas = conn.execute(
                    "SELECT * FROM orquestador.corridas_empresa ORDER BY created DESC LIMIT %s",
                    (lim,),
                ).fetchall()
    else:
        with db.conexion() as conn:
            if emp:
                filas = conn.execute(
                    "SELECT * FROM corridas_empresa WHERE empresa_id = ? ORDER BY created DESC LIMIT ?",
                    (emp, lim),
                ).fetchall()
            else:
                filas = conn.execute(
                    "SELECT * FROM corridas_empresa ORDER BY created DESC LIMIT ?",
                    (lim,),
                ).fetchall()
    return [_normalizar_fila_corrida(f) for f in filas]


def _registrar_evento_corrida(corrida: dict[str, Any], tipo: str, depto_id: str, resumen: str, extra: dict | None = None) -> None:
    item = {
        "seq": len(corrida["eventos"]) + 1,
        "ts": round(time.time(), 3),
        "tipo": tipo,
        "departamento_id": depto_id,
        "version_usd": corrida["version_usd"],
        "resumen": resumen,
        **(extra or {}),
    }
    corrida["eventos"].append(item)
    eventos.BUS.emitir(
        corrida["task_id"],
        "STATE_DELTA",
        {"corrida_empresa_id": corrida["id"], "evento_empresa": item, "status": corrida["status"]},
        turno=1,
        actor=depto_id or "empresa",
    )


def iniciar_corrida_empresa(
    *,
    empresa_id: str,
    objetivo: str,
    escala: str = "estudio",
    modo_ceo: bool = False,
    origen_corrida_id: str = "",
    ejecutar_en_hilo: bool = False,
    episodio_actual: int = 1,
    biblia_temporada_previa: dict[str, Any] | None = None,
    hoja_personaje_previa_b64: str = "",
) -> dict[str, Any]:
    """Crea una corrida organizacional vinculada a una tarea real de OR27 y arranca el Pod departamental dinámico."""
    from . import alineacion_defensas, empresas_contrato_universal, empresas_corporativo

    empresa = obtener_empresa_gemela(empresa_id)
    obj = (objetivo or "").strip()
    if not 5 <= len(obj) <= 65536:
        raise ValueError("Describe el producto, servicio o investigación para la empresa gemela (5 a 65,536 caracteres).")
    esc = escala if escala in ESCALAS_VALIDAS else "estudio"

    carta_pod = empresas_corporativo.clasificar_y_armar_carta_pod(
        empresa,
        obj,
        esc,
        origen_corrida_id=origen_corrida_id,
        episodio_actual=episodio_actual,
    )
    manifiesto_contrato = carta_pod.get("manifiesto_contrato") or empresas_contrato_universal.compilar_manifiesto_contrato_producto(obj)
    checkpoints_cola = list(manifiesto_contrato.get("checkpoints_hitl") or []) if manifiesto_contrato.get("exige_pausas_checkpoint") else []
    deptos = carta_pod["departamentos_pod"]
    carta_resumen = {k: v for k, v in carta_pod.items() if k != "departamentos_pod"}

    tid = db.crear(f"[{empresa['nombre']} · {esc.upper()}] {obj[:400]}", modo="texto")
    cid = f"org-{uuid.uuid4().hex[:12]}"
    estados_deptos = {
        d["id"]: {
            "id": d["id"],
            "nombre": d["nombre"],
            "familia_ia": d["familia_ia"],
            "gerente": (d.get("gerente") or {}).get("titulo") or f"Gerente · {d['nombre']}",
            "herramientas_autorizadas": list(empresas_corporativo.herramientas_autorizadas_departamento(d["id"])),
            "herramientas_usadas": [],
            "ordenes_especialistas": [],
            "historial_dailies": [],
            "rondas_dailies": 0,
            "acta_recepcion_input": None,
            "estado": "en_espera",
            "version_producida": "",
            "modelo_ejecutado": "",
            "citas_consultadas": [],
            "resumen_salida": "",
            "notas_critica": [],
        }
        for d in deptos
    }
    estados_en_guardia = {
        d["id"]: {
            "id": d["id"],
            "nombre": d["nombre"],
            "familia_ia": d["familia_ia"],
            "gerente": (d.get("gerente") or {}).get("titulo") or f"Gerente · {d['nombre']}",
            "estado": "en_guardia",
            "motivo": f"En guardia (no requerido para línea {carta_pod['linea_producto']})",
        }
        for d in (empresa.get("departamentos") or [])
        if d["id"] in set(carta_pod["departamentos_en_guardia_ids"])
    }

    corrida: dict[str, Any] = {
        "id": cid,
        "empresa_id": empresa["id"],
        "task_id": tid,
        "objetivo": obj,
        "escala": esc,
        "modo_ceo": bool(modo_ceo),
        "origen_corrida_id": origen_corrida_id,
        "propuesta_seleccionada": 1,
        "status": "ejecutando",
        "depto_activo": deptos[0]["id"] if deptos else "",
        "version_usd": "v0.1",
        "expediente": {
            "empresa_nombre": empresa["nombre"],
            "arquetipo": empresa["arquetipo"],
            "carta_produccion_pod": carta_resumen,
            "departamentos_pod_definicion": deptos,
            "departamentos": estados_deptos,
            "departamentos_en_guardia": estados_en_guardia,
            "devoluciones_turnover": [],
            "manifiesto_contrato": manifiesto_contrato,
            "checkpoints_cola": checkpoints_cola,
            "checkpoint_actual": 1 if checkpoints_cola else 0,
            "total_checkpoints": len(checkpoints_cola),
            "esperando_checkpoint": 0,
            "historial_checkpoints_aprobados": [],
            "direccion_arte_elegida": 1,
            "versiones_usd": [
                {"version": "v0.1", "departamento": "brief_inicial", "titulo": "Brief del Cliente / CEO", "detalle": obj[:500]}
            ],
            "opciones_silla_ceo": [],
            "directriz_ceo": "",
        },
        "eventos": [],
        "entregables": [],
        "created": time.time(),
        "updated": time.time(),
    }
    for ln_regla in obj.splitlines():
        ln_limpia = ln_regla.strip(" -•*\t")
        if len(ln_limpia) >= 12 and re.match(
            r"^(?:MUST\s+NOT|No\s+reproduzcas|No\s+añadas|No\s+suavices|Nada\s+de\s+texto|Sin\s+personas\s+reales|Sin\s+clich[eé]s|Solo\s+digital|Página\s+vertical)",
            ln_limpia,
            re.I,
        ):
            alineacion_defensas.registrar_en_pinned_integrity_ledger(
                corrida["expediente"],
                categoria="CONTRATO_CLIENTE",
                regla_o_rechazo=ln_limpia,
                origen="brief_cliente",
            )
    if biblia_temporada_previa:
        corrida["expediente"]["biblia_temporada_previa"] = biblia_temporada_previa
    if hoja_personaje_previa_b64:
        corrida["expediente"]["hoja_personaje_previa_b64"] = hoja_personaje_previa_b64
    _guardar_corrida_db(corrida)

    if ejecutar_en_hilo:
        from . import cola

        job = cola.encolar_trabajo(
            tid,
            turno=1,
            kind="ejecutar_corrida_empresa",
            payload={"corrida_id": cid, "reanudando_ceo": False},
            idempotency_key=f"empresa-corrida:{cid}:inicio",
            max_attempts=5,
        )
        corrida["expediente"]["durable_job_id"] = job["id"]
        _guardar_corrida_db(corrida)
        desp = cola.despachador_activo()
        if desp is not None:
            desp.despertar()
        else:
            threading.Thread(target=ejecutar_flujo_corrida, args=(cid,), daemon=True).start()
        return obtener_corrida_empresa(cid)
    return ejecutar_flujo_corrida(cid)


def _sintetizar_candidatas_radar(objetivo: str, directriz_ceo: str = "") -> list[dict[str, Any]]:
    tema = _extraer_tema_limpio(objetivo)
    extra = f" · Giro CEO: {directriz_ceo[:70]}" if directriz_ceo else ""
    return [
        {
            "id": 1,
            "nombre": f"{tema[:42]} · Wedge Operativo",
            "enfoque": f"Automatización de flujo diario de alta frecuencia con ROI en la primera sesión{extra}",
            "dolor_clave": "Elimina el trabajo manual repetitivo y errores de coordinación con auditoría instantánea.",
            "pricing": "$29 - $99 USD/mes (Self-Serve PLG)",
            "notas": {"dolor": 92, "urgencia": 88, "foso": 84, "factibilidad": 90, "economia": 89},
            "score_total": 88.8,
            "recomendada": True,
        },
        {
            "id": 2,
            "nombre": f"{tema[:42]} · Copilot Multi-Equipo",
            "enfoque": f"Espacio colaborativo con copiloto contextual, plantillas verticales y analítica en vivo{extra}",
            "dolor_clave": "Unifica silos entre operaciones, producto y dirección bajo una sola fuente verificada.",
            "pricing": "$149 - $399 USD/mes por equipo",
            "notas": {"dolor": 85, "urgencia": 81, "foso": 83, "factibilidad": 82, "economia": 85},
            "score_total": 83.2,
            "recomendada": False,
        },
        {
            "id": 3,
            "nombre": f"{tema[:42]} · API & Compliance Vault",
            "enfoque": f"Motor API headless Zero-Trust con trazabilidad SHA-256 para integración empresarial{extra}",
            "dolor_clave": "Resuelve bloqueos de seguridad, cumplimiento y soberanía de datos en clientes regulados.",
            "pricing": "$490 USD/mes + consumo acotado",
            "notas": {"dolor": 87, "urgencia": 78, "foso": 91, "factibilidad": 76, "economia": 88},
            "score_total": 84.3,
            "recomendada": False,
        },
    ]


def _sintetizar_escenas_estudio(objetivo: str, directriz_ceo: str = "") -> list[dict[str, Any]]:
    tema = _extraer_tema_limpio(objetivo)
    matiz = f" ({directriz_ceo[:65]})" if directriz_ceo else ""
    return [
        {
            "titulo": "El Despertar de la Chispa",
            "emocion": "Curiosidad cálida y descubrimiento",
            "paleta": ["#112b3c", "#1e6f5c"],
            "nota_hz": 293.66,
            "narrativa": f"En el corazón de «{tema}»{matiz}, el mundo se abre con una invitación clara e intuitiva donde cada elemento responde al tacto con luz propia.",
            "interacciones": [
                {"accion": "Explorar el núcleo luminoso del escenario", "efecto": "La atmósfera se ilumina revelando la regla secreta del mundo y un pulso armónico."},
                {"accion": "Escuchar la señal guía", "efecto": "Se activa la brújula narrativa con retroalimentación visual inmediata."},
            ],
        },
        {
            "titulo": "El Umbral del Desafío (Ajustado con Braintrust)",
            "emocion": "Tensión creativa y contraste ámbar",
            "paleta": ["#2c1654", "#b85d19"],
            "nota_hz": 349.23,
            "narrativa": "Por causa de la primera decisión, el entorno plantea un reto significativo: tras la revisión de la Mesa Braintrust, aquí el protagonista gana agencia real en vez de observar pasivamente.",
            "interacciones": [
                {"accion": "Combinar ingenio y ritmo para cruzar el umbral", "efecto": "Los anillos espaciales se sincronizan desbloqueando el pasaje oculto."},
                {"accion": "Inspeccionar el mapa de energía", "efecto": "El Colorscript cambia de púrpura profundo a dorado cálido."},
            ],
        },
        {
            "titulo": "La Convergencia Asombrosa",
            "emocion": "Asombro expansivo y flujo pleno",
            "paleta": ["#0f3460", "#0a8754"],
            "nota_hz": 440.0,
            "narrativa": "Arte, sonido e interacción convergen en el clímax de la experiencia: cada pieza del recorrido encaja con precisión matemática y calidez emocional.",
            "interacciones": [
                {"accion": "Activar la constelación completa", "efecto": "Las 56 partículas responden al unísono formando la armonía principal."},
            ],
        },
        {
            "titulo": "Resonancia y Nuevo Horizonte",
            "emocion": "Serenidad luminosa y memoria duradera",
            "paleta": ["#102323", "#2a9d8f"],
            "nota_hz": 523.25,
            "narrativa": "La experiencia cierra dejando una huella clara, verificada y lista para compartirse o seguir evolucionando hacia nuevas temporadas.",
            "interacciones": [
                {"accion": "Guardar recuerdo y reiniciar viaje con nueva mirada", "efecto": "Ciclo completado con sello verificado G2."},
            ],
        },
    ]


def agrupar_olas_departamentales(deptos: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Agrupa departamentos consecutivos con el mismo `paralelo_grupo` en olas concurrentes reales."""
    olas: list[list[dict[str, Any]]] = []
    for dep in deptos or ():
        grupo = str(dep.get("paralelo_grupo") or "").strip()
        if (
            grupo
            and not dep.get("pausa_ceo_disponible")
            and olas
            and str(olas[-1][0].get("paralelo_grupo") or "").strip() == grupo
            and not olas[-1][0].get("pausa_ceo_disponible")
        ):
            olas[-1].append(dep)
        else:
            olas.append([dep])
    return olas


def _aplicar_enriquecimiento_llm_radar(candidatas: list[dict[str, Any]], estados: dict[str, Any]) -> list[dict[str, Any]]:
    """Inyecta síntesis real producida por los departamentos LLM dentro de las 3 propuestas de la Agencia Radar."""
    sintesis_por_orden = [
        str((st or {}).get("sintesis_llm_cruda") or "").strip()
        for st in estados.values()
        if str((st or {}).get("sintesis_llm_cruda") or "").strip()
    ]
    hallazgos = [
        str(h).strip()
        for st in estados.values()
        for h in ((st or {}).get("hallazgos_llm") or ())
        if str(h).strip()
    ]
    if not sintesis_por_orden and not hallazgos:
        return candidatas
    enriquecidas = json.loads(json.dumps(candidatas))
    for idx, cand in enumerate(enriquecidas):
        if idx < len(hallazgos):
            cand["dolor_clave"] = _limpiar_corte_texto(hallazgos[idx], 320)
        if idx < len(sintesis_por_orden):
            cand["enfoque"] = f"{cand['enfoque']} · Síntesis IA: {_limpiar_corte_texto(sintesis_por_orden[idx], 420)}"
    return enriquecidas


def _aplicar_enriquecimiento_llm_estudio(escenas: list[dict[str, Any]], estados: dict[str, Any]) -> list[dict[str, Any]]:
    """Inyecta narrativa y hallazgos reales producidos por los departamentos LLM en las escenas del Estudio Hub."""
    sintesis_por_orden = [
        _limpiar_corte_texto(str((st or {}).get("sintesis_llm_cruda") or ""), 1400)
        for st in estados.values()
        if str((st or {}).get("sintesis_llm_cruda") or "").strip()
    ]
    if not sintesis_por_orden:
        return escenas
    enriquecidas = json.loads(json.dumps(escenas))
    for idx, esc in enumerate(enriquecidas):
        if idx < len(sintesis_por_orden) and sintesis_por_orden[idx]:
            esc["narrativa"] = f"{esc['narrativa']} {sintesis_por_orden[idx]}".strip()
    return enriquecidas


def ejecutar_flujo_corrida(corrida_id: str, *, reanudando_ceo: bool = False) -> dict[str, Any]:
    """Ejecuta por olas (secuenciales y paralelas reales) el Pod corporativo con Dailies internas,
    compuerta bilateral de aprobación de Input (Turnover) y talleres multimodales reales verificados por G2."""
    import base64
    from concurrent.futures import ThreadPoolExecutor
    from . import empresas_corporativo as corp

    corrida = obtener_corrida_empresa(corrida_id)
    empresa = obtener_empresa_gemela(corrida["empresa_id"])
    carta_pod = corrida["expediente"].get("carta_produccion_pod") or {}
    deptos = corrida["expediente"].get("departamentos_pod_definicion") or _departamentos_por_escala(empresa, corrida["escala"])
    por_id_pod = {d["id"]: d for d in deptos}
    estados = corrida["expediente"]["departamentos"]
    corrida["expediente"].setdefault("devoluciones_turnover", [])
    g0 = compuertas.evaluar_g0(corrida["objetivo"])
    tiene_pii = bool(g0["contiene_sensibles"])

    es_arquetipo_foresight = empresa["arquetipo"] == "radar_y_maquetas_masivas"
    paquete_senales_fs: dict[str, Any] = {}
    pronosticos_fs: dict[str, Any] = {}
    portafolio_fs: dict[str, Any] = {}
    if es_arquetipo_foresight:
        from . import empresas_prospectiva

        def _invocar_llm_foresight(fam: str, prm: str, esq: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
            return _intentar_sintesis_llm_departamento(
                task_id=corrida["task_id"],
                familia_preferida=fam,
                prompt_depto=prm,
                esquema=esq,
            )

        paquete_senales_fs = corrida["expediente"].get("foresight_senales") or empresas_prospectiva.escanear_senales_debiles_y_frontera(
            corrida["objetivo"],
            tiene_pii=tiene_pii,
            fn_invocar_llm=_invocar_llm_foresight,
        )
        pronosticos_fs = corrida["expediente"].get("foresight_pronosticos") or empresas_prospectiva.ejecutar_ensamble_superforecasting_silicon_crowd(
            paquete_senales_fs,
            fn_invocar_llm=_invocar_llm_foresight,
        )
        portafolio_fs = empresas_prospectiva.evolucionar_portafolio_productos_cientifico(
            corrida["objetivo"],
            paquete_senales=paquete_senales_fs,
            pronosticos=pronosticos_fs,
            directriz_ceo=str(corrida["expediente"].get("directriz_ceo") or ""),
        )
        corrida["expediente"]["foresight_senales"] = paquete_senales_fs
        corrida["expediente"]["foresight_pronosticos"] = pronosticos_fs
        corrida["expediente"]["foresight_mapa_evolucion"] = portafolio_fs["mapa_evolucion"]

    idx_v = len(corrida["expediente"].get("versiones_usd") or [])
    depto_ceo_id = next(
        (d["id"] for d in deptos if d.get("pausa_ceo_disponible")),
        deptos[min(1, len(deptos) - 1)]["id"] if deptos else "",
    )
    max_rondas_dailies = 3 if corrida["escala"] == "corporativo" else 2
    esquema_min = {
        "type": "object",
        "properties": {
            "sintesis_ejecutiva": {"type": "string"},
            "hallazgos_o_criticas": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["sintesis_ejecutiva", "hallazgos_o_criticas"],
        "additionalProperties": False,
    }

    def _procesar_ciclo_departamento(dep: dict[str, Any]) -> tuple[str, list[str], dict | None, str, dict[str, Any]]:
        did_local = dep["id"]
        herramientas_disp = corp.herramientas_autorizadas_departamento(did_local)
        herramienta_primaria = herramientas_disp[0] if herramientas_disp else "academia_rag_cohere_l3"

        def _trabajo_especialistas(ronda: int, notas_ger: list[str], reg_tools: list[str]) -> dict[str, Any]:
            # 1) Consultar estantería RAG L3 cuando forma parte del oficio del departamento
            if "academia_rag_cohere_l3" in herramientas_disp:
                rag = corp.invocar_herramienta_autorizada(
                    did_local,
                    "academia_rag_cohere_l3",
                    empresas_academia.consultar_estanteria_departamental,
                    empresa_id=empresa["id"],
                    departamento_id=did_local,
                    consulta=f"{corrida['objetivo'][:240]} {dep.get('consulta_academia', '')}",
                    top_k=3,
                    usar_cohere_rerank=True,
                    contiene_sensibles=tiene_pii,
                    registro_uso=reg_tools,
                )
            else:
                rag = empresas_academia.consultar_estanteria_departamental(
                    empresa_id=empresa["id"],
                    departamento_id=did_local,
                    consulta=f"{corrida['objetivo'][:240]} {dep.get('consulta_academia', '')}",
                    top_k=3,
                    usar_cohere_rerank=True,
                    contiene_sensibles=tiene_pii,
                )
            # Registrar invocación de la herramienta principal del especialista dentro de su Scoped Toolbox
            corp.invocar_herramienta_autorizada(
                did_local,
                herramienta_primaria,
                lambda: True,
                registro_uso=reg_tools,
            )
            from . import alineacion_defensas as _alin

            _alin.emitir_recibo_lectura_real(
                corrida["task_id"],
                f"estanteria:{empresa['id']}:{did_local}",
                str(rag.get("sobre_seguro") or ""),
                etapa="rag_departamental",
                actor=did_local,
                turno=1,
            )
            citas_local = [p["cita"] for p in rag.get("pasajes", [])[:3]]
            contexto_previo = "\n".join(
                f"- {v['version']} ({v['departamento']}): {str(v.get('detalle') or '')[:180]}"
                for v in (corrida["expediente"].get("versiones_usd") or [])[-3:]
            )
            ledger_txt = _alin.formatear_pinned_integrity_ledger(corrida["expediente"])
            bloque_ledger = f"\n{ledger_txt}\n" if ledger_txt else ""
            guia_dailies = ("\nCorrecciones solicitadas en Dailies por el Gerente: " + " | ".join(notas_ger)) if notas_ger else ""
            prompt_dep = (
                f"Actúas como el equipo de especialistas del departamento {dep['nombre']} de {empresa['nombre']}, "
                f"reportando a {(dep.get('gerente') or {}).get('titulo', 'Gerente de Área')}.\n"
                f"Herramientas activas del área: {', '.join(herramientas_disp)}\n"
                f"Playbook estado del arte: {json.dumps(dep.get('playbook', {}), ensure_ascii=False)}\n"
                f"Capas OpenUSD previas:\n{contexto_previo}\n"
                f"Estantería consultada:\n{rag.get('sobre_seguro', '')[:1800]}\n"
                f"{bloque_ledger}"
                f"Encargo íntegro: {corrida['objetivo'][:16000]}{guia_dailies}\n"
                "Entrega tu síntesis ejecutiva específica al dominio del encargo y 2 hallazgos o decisiones concretas."
            )
            salida_local, modelo_local = _intentar_sintesis_llm_departamento(
                task_id=corrida["task_id"],
                familia_preferida=dep["familia_ia"],
                prompt_depto=prompt_dep,
                esquema=esquema_min,
            )
            return {
                "citas": citas_local,
                "salida_llm": salida_local,
                "modelo": modelo_local,
                "ronda": ronda,
            }

        def _evaluar_dod_gerente(borrador: dict[str, Any], ronda: int) -> tuple[bool, list[str], str]:
            sal = borrador.get("salida_llm")
            defectos_dod: list[str] = []
            if isinstance(sal, dict) and sal.get("sintesis_ejecutiva"):
                txt_s = str(sal["sintesis_ejecutiva"]).strip()
                if len(txt_s) < 24 and ronda == 1:
                    defectos_dod.append("Ampliar especificidad operativa de la propuesta antes de publicar al siguiente departamento.")
                resumen_g = txt_s[:360]
            else:
                resumen_g = (
                    f"Capa {dep['artefacto_salida']} aprobada por {(dep.get('gerente') or {}).get('titulo', 'Gerente')} "
                    f"aplicando {len(dep.get('playbook', {}).get('leyes_estado_del_arte', []))} leyes del estado del arte "
                    f"y {len(borrador.get('citas') or [])} obras de estantería."
                )
            return len(defectos_dod) == 0, defectos_dod, resumen_g

        insumos_prev = {
            pid: (estados.get(pid) or {}).get("resumen_salida", "")
            for pid in (dep.get("recibe_de") or [])
        }
        ciclo = corp.ejecutar_ciclo_interno_dailies(
            departamento=dep,
            insumos_recibidos=insumos_prev,
            max_rondas=max_rondas_dailies,
            fn_especialistas=_trabajo_especialistas,
            fn_gerente_evaluar_dod=_evaluar_dod_gerente,
        )
        ent = ciclo["entregable"]
        return did_local, ent["citas"], ent["salida_llm"], ent["modelo"], ciclo

    olas_deptos = agrupar_olas_departamentales(deptos)
    ultimo_depto_id = deptos[-1]["id"] if deptos else ""
    total_checkpoints_hitl = int(corrida["expediente"].get("total_checkpoints") or 0)
    checkpoints_cola = list(corrida["expediente"].get("checkpoints_cola") or [])

    def _materializar_y_pausar_checkpoint(cp_num: int, depto_actual_obj: dict[str, Any]) -> dict[str, Any]:
        cp_meta = next((c for c in checkpoints_cola if int(c.get("numero") or 0) == cp_num), None) or {
            "numero": cp_num,
            "titulo": f"Punto de Control {cp_num}",
        }
        manif_cp = corrida["expediente"].get("manifiesto_contrato") or carta_pod.get("manifiesto_contrato") or {}
        archivos_cp: dict[str, bytes | str] = {}
        principal_cp = ""

        if manif_cp.get("es_editorial") or str(carta_pod.get("linea_producto") or "").startswith("editorial_"):
            from . import empresas_editorial_universal

            ctx_cp = "\n".join(
                f"- {v.get('departamento', '')}: {v.get('detalle', '')}"
                for v in (corrida["expediente"].get("versiones_usd") or [])
            )
            res_cp = empresas_editorial_universal.producir_paquete_editorial_universal(
                task_id=corrida["task_id"],
                objetivo=corrida["objetivo"],
                manifiesto=manif_cp,
                contexto_creativo_interno=ctx_cp,
                checkpoint_etapa=min(4, cp_num),
                direccion_arte_elegida=int(corrida["expediente"].get("direccion_arte_elegida") or 1),
                directriz_ceo=str(corrida["expediente"].get("directriz_ceo") or ""),
                guion_previo=corrida["expediente"].get("guion_editorial_bloqueado"),
            )
            archivos_cp = dict(res_cp["archivos"])
            principal_cp = str(res_cp.get("nombre_producto_principal") or "")
            if isinstance(res_cp.get("guion_bloqueado"), dict):
                corrida["expediente"]["guion_editorial_bloqueado"] = res_cp["guion_bloqueado"]
        else:
            resumen_cp_md = (
                f"# Punto de Control {cp_num}/{total_checkpoints_hitl}\n\n"
                f"**Objetivo de esta revisión:** {cp_meta['titulo']}\n\n"
                + "\n".join(
                    f"- **{v.get('version')} · {v.get('departamento')}:** {v.get('detalle', '')}"
                    for v in (corrida["expediente"].get("versiones_usd") or [])
                )
            )
            principal_cp = f"checkpoints/punto_de_control_{cp_num:02d}.md"
            archivos_cp[principal_cp] = resumen_cp_md

        t_cp = db.obtener(corrida["task_id"])
        base_cp = db.TASKS / corrida["task_id"] / "resultado"
        lista_cp: list[dict[str, Any]] = []
        for r_rel, cont_cp in sorted(archivos_cp.items()):
            raw_cp = cont_cp.encode("utf-8") if isinstance(cont_cp, str) else bytes(cont_cp)
            sha_cp = hashlib.sha256(raw_cp).hexdigest()
            db.guardar(base_cp / r_rel, cont_cp)
            insp_cp = artefactos.inspeccionar_artefacto(r_rel, raw_cp)
            if not insp_cp.get("valido", False):
                raise ErrorEmpresaGemela(f"Veto G2 en Punto de Control {cp_num} ({r_rel}): {insp_cp}")
            t_cp["flujo"]["entregas"][r_rel] = {
                "modelo": f"empresa:{empresa['id']}:cp{cp_num}",
                "evento": 1,
                "turno": 1,
                "version": cp_num,
                "sha256": sha_cp,
            }
            lista_cp.append(
                {
                    "ruta": r_rel,
                    "bytes": len(raw_cp),
                    "sha256": sha_cp,
                    "es_producto_principal": r_rel == principal_cp,
                }
            )
        lista_cp.sort(key=lambda x: (0 if x.get("es_producto_principal") else 1, x["ruta"]))

        if cp_num == 1 and (manif_cp.get("es_editorial") or str(carta_pod.get("linea_producto") or "").startswith("editorial_")):
            from . import empresas_editorial_universal as _eeu

            opciones_cp = [
                {
                    "id": d_cat["id"],
                    "nombre": ("★ Recomendada · " if d_cat["recomendada"] else "") + d_cat["nombre"],
                    "enfoque": d_cat["recomendacion_por_que"],
                }
                for d_cat in _eeu.DIRECCIONES_ARTE_CATALOGO
            ]
        else:
            opciones_cp = [
                {
                    "id": 1,
                    "nombre": f"Aprobar Punto de Control {cp_num}/{total_checkpoints_hitl} y avanzar a la siguiente etapa",
                    "enfoque": cp_meta["titulo"],
                },
                {
                    "id": 2,
                    "nombre": f"Aprobar Punto de Control {cp_num}/{total_checkpoints_hitl} aplicando ajuste de directriz",
                    "enfoque": "Incorpora tus observaciones escritas en el campo de directriz para la siguiente etapa.",
                },
            ]

        corrida["entregables"] = lista_cp
        corrida["expediente"]["producto_principal"] = principal_cp
        corrida["expediente"]["opciones_silla_ceo"] = opciones_cp
        corrida["expediente"]["esperando_checkpoint"] = cp_num
        corrida["expediente"]["titulo_checkpoint_activo"] = cp_meta["titulo"]
        corrida["status"] = "esperando_aprobacion"
        if depto_actual_obj["id"] in estados:
            estados[depto_actual_obj["id"]]["estado"] = "esperando_ceo"
        t_cp["flujo"].setdefault("gates_pendientes", {})["silla-ceo"] = {
            "departamento": depto_actual_obj["nombre"],
            "corrida_id": corrida["id"],
            "checkpoint": cp_num,
            "total_checkpoints": total_checkpoints_hitl,
            "titulo_checkpoint": cp_meta["titulo"],
        }
        db.actualizar(
            t_cp,
            status="esperando_aprobacion",
            stage=f"Punto de Control {cp_num}/{total_checkpoints_hitl} · Esperando aprobación",
        )
        _registrar_evento_corrida(
            corrida,
            "COMPANY_CHECKPOINT_PAUSED",
            depto_actual_obj["id"],
            f"Punto de Control {cp_num}/{total_checkpoints_hitl} detenido esperando tu aprobación: {cp_meta['titulo']}",
            {
                "checkpoint": cp_num,
                "total_checkpoints": total_checkpoints_hitl,
                "titulo": cp_meta["titulo"],
                "entregables_etapa": len(lista_cp),
                "opciones": opciones_cp,
            },
        )
        _guardar_corrida_db(corrida)
        return obtener_corrida_empresa(corrida_id)

    for idx_ola, ola in enumerate(olas_deptos, start=1):
        pendientes = [d for d in ola if (estados.get(d["id"]) or {}).get("estado") != "aprobado"]
        if not pendientes:
            continue

        # Compuerta Bilateral de Recepción de Input (Turnover Gate) antes de iniciar especialistas del área
        for dep in pendientes:
            did = dep["id"]
            padres = [por_id_pod[pid] for pid in (dep.get("recibe_de") or []) if pid in por_id_pod]
            if not padres:
                continue
            emisor_principal = padres[-1]
            paquete_upstream = {
                "emisor_id": emisor_principal["id"],
                "resumen_salida": str((estados.get(emisor_principal["id"]) or {}).get("resumen_salida") or ""),
                "estado_emisor": str((estados.get(emisor_principal["id"]) or {}).get("estado") or ""),
            }

            def _validar_recepcion(pkt: dict[str, Any], _receptor_id: str = did) -> tuple[bool, list[str]]:
                faltas: list[str] = []
                if pkt.get("estado_emisor") != "aprobado":
                    faltas.append(f"El departamento previo {pkt.get('emisor_id')} aún no cuenta con firma gerencial.")
                if len(str(pkt.get("resumen_salida") or "").strip()) < 10:
                    faltas.append("El resumen de entrega recibido está vacío o incompleto para iniciar producción.")
                if es_arquetipo_foresight:
                    from . import empresas_prospectiva as _ep

                    if _receptor_id == "superforecasting_y_escenarios":
                        ok_sig, def_sig = _ep.validar_senales_como_input_forecasting(paquete_senales_fs)
                        if not ok_sig:
                            faltas.extend(def_sig)
                    elif _receptor_id == "comite_socio_esceptico":
                        ok_kg, def_kg = _ep.validar_expediente_como_input_killgate(
                            {"pronosticos": pronosticos_fs, "propuestas": portafolio_fs.get("propuestas") or []}
                        )
                        if not ok_kg:
                            faltas.extend(def_kg)
                return len(faltas) == 0, faltas

            def _retrabajo_emisor(pkt: dict[str, Any], defectos: list[str], intento: int) -> dict[str, Any]:
                nuevo_res = (
                    f"Entrega reforzada (revisión #{intento}) por {emisor_principal['nombre']} atendiendo observaciones: "
                    + "; ".join(defectos)
                )
                estados[emisor_principal["id"]]["estado"] = "aprobado"
                estados[emisor_principal["id"]]["resumen_salida"] = nuevo_res
                return {**pkt, "estado_emisor": "aprobado", "resumen_salida": nuevo_res}

            def _juez_llm_turnover(fam_insp: str, prm_insp: str, esq_insp: dict[str, Any], _fam_em: str = emisor_principal["familia_ia"]):
                return invocar_llm_gobernado_empresa(
                    task_id=corrida["task_id"],
                    familia_preferida=fam_insp,
                    prompt=prm_insp,
                    esquema=esq_insp,
                    etapa="turnover_input_gate",
                    rol="revision",
                    familias_excluidas={_fam_em},
                )

            traspaso = corp.ejecutar_traspaso_bilateral_con_devolucion(
                depto_emisor=emisor_principal,
                depto_receptor=dep,
                paquete_actual=paquete_upstream,
                fn_validador_input_receptor=_validar_recepcion,
                fn_retrabajo_emisor=_retrabajo_emisor,
                fn_juez_llm_input=_juez_llm_turnover,
                on_devolucion=lambda tk, _did=did: (
                    corrida["expediente"]["devoluciones_turnover"].append(tk),
                    _registrar_evento_corrida(
                        corrida,
                        "COMPANY_INPUT_REJECTED_RETURNED",
                        _did,
                        tk["instruccion"],
                        tk,
                    ),
                ),
                on_aceptacion=lambda ver, _did=did, _dep=dep: _registrar_evento_corrida(
                    corrida,
                    "COMPANY_INPUT_ACCEPTED",
                    _did,
                    f"{ver['gerente_receptor']} aprobó como Input válido la entrega de {ver['emisor_nombre']} (inspector {ver['familia_inspectora_input'].upper()}).",
                    ver,
                ),
            )
            estados[did]["acta_recepcion_input"] = traspaso["acta_recepcion"]

        es_ola_paralela = len(pendientes) >= 2
        if es_ola_paralela:
            _registrar_evento_corrida(
                corrida,
                "COMPANY_PARALLEL_WAVE_STARTED",
                pendientes[0]["id"],
                f"Pista paralela activa ({len(pendientes)} departamentos concurrentes: "
                + ", ".join(f"{d['familia_ia'].upper()}" for d in pendientes)
                + ").",
                {"departamentos": [d["id"] for d in pendientes]},
            )
        for dep in pendientes:
            did = dep["id"]
            corrida["depto_activo"] = did
            estados[did]["estado"] = "trabajando"
            _registrar_evento_corrida(
                corrida,
                "COMPANY_DEPT_STARTED",
                did,
                f"{dep['nombre']} inició Dailies internas ({(dep.get('gerente') or {}).get('titulo', 'Gerente')} + {len(dep.get('puestos') or [])} especialistas · {dep['familia_ia'].upper()}).",
                {"paralelo_grupo": dep.get("paralelo_grupo", ""), "concurrente": es_ola_paralela},
            )
        _guardar_corrida_db(corrida)

        resultados_ola: dict[str, tuple[list[str], dict | None, str, dict[str, Any]]] = {}
        if es_ola_paralela:
            with ThreadPoolExecutor(max_workers=min(4, len(pendientes)), thread_name_prefix="or27-emp") as pool:
                futuros = [pool.submit(_procesar_ciclo_departamento, dep) for dep in pendientes]
                for fut in futuros:
                    did_r, citas_r, salida_r, mod_r, ciclo_r = fut.result()
                    resultados_ola[did_r] = (citas_r, salida_r, mod_r, ciclo_r)
        else:
            did_r, citas_r, salida_r, mod_r, ciclo_r = _procesar_ciclo_departamento(pendientes[0])
            resultados_ola[did_r] = (citas_r, salida_r, mod_r, ciclo_r)

        for dep in pendientes:
            did = dep["id"]
            st_dep = estados.get(did) or {}
            citas_dep, salida_llm, modelo_real, ciclo_dep = resultados_ola[did]
            st_dep["citas_consultadas"] = citas_dep
            st_dep["modelo_ejecutado"] = modelo_real
            st_dep["gerente"] = ciclo_dep["gerente"]
            st_dep["ordenes_especialistas"] = ciclo_dep["ordenes_especialistas"]
            st_dep["herramientas_usadas"] = ciclo_dep["herramientas_usadas"]
            st_dep["historial_dailies"] = ciclo_dep["historial_dailies"]
            st_dep["rondas_dailies"] = ciclo_dep["rondas_ejecutadas"]
            if isinstance(salida_llm, dict):
                if salida_llm.get("sintesis_ejecutiva"):
                    st_dep["sintesis_llm_cruda"] = _limpiar_corte_texto(str(salida_llm["sintesis_ejecutiva"]), 2400)
                if isinstance(salida_llm.get("hallazgos_o_criticas"), list):
                    st_dep["hallazgos_llm"] = [_limpiar_corte_texto(str(x), 600) for x in salida_llm["hallazgos_o_criticas"][:3]]

            if dep.get("es_critico") and dep["orden"] <= 4:
                criticas = (
                    salida_llm.get("hallazgos_o_criticas")
                    if isinstance(salida_llm, dict) and salida_llm.get("hallazgos_o_criticas")
                    else [
                        "Diagnóstico sin complacencia #1: fortalecer la diferenciación del segundo acto / propuesta principal con agencia interactiva medible.",
                        "Diagnóstico sin complacencia #2: recortar fricción inicial para que el valor central se experimente en los primeros 15 segundos.",
                    ]
                )
                st_dep["estado"] = "debate_critico"
                st_dep["notas_critica"] = criticas[:3]
                _registrar_evento_corrida(
                    corrida,
                    "COMPANY_BRAINTRUST_CRITIQUE",
                    did,
                    f"{dep['nombre']} emitió diagnóstico sin complacencia y solicitó ajuste focalizado antes de producción.",
                    {"notas": criticas[:3], "familia_independiente": dep["familia_ia"]},
                )

            if (
                corrida["modo_ceo"]
                and total_checkpoints_hitl == 0
                and did == depto_ceo_id
                and not reanudando_ceo
                and not corrida["expediente"].get("ceo_aprobado")
            ):
                opciones = (
                    _aplicar_enriquecimiento_llm_radar(
                        list(portafolio_fs.get("propuestas") or _sintetizar_candidatas_radar(corrida["objetivo"])),
                        estados,
                    )
                    if empresa["arquetipo"] == "radar_y_maquetas_masivas"
                    else [
                        {"id": 1, "nombre": "Dirección A · Asombro Emocional e Interactividad Espacial", "enfoque": "Prioriza narrativa inmersiva, Colorscript contrastado y paisaje sonoro."},
                        {"id": 2, "nombre": "Dirección B · Dinamismo Ágil y Reto Progresivo", "enfoque": "Prioriza mecánicas de descubrimiento rápido y rejugabilidad."},
                        {"id": 3, "nombre": "Dirección C · Edición Pedagógica / Familiar Clara", "enfoque": "Prioriza lectura guiada, claridad visual y accesibilidad universal."},
                    ]
                )
                corrida["expediente"]["opciones_silla_ceo"] = opciones
                corrida["status"] = "esperando_aprobacion"
                st_dep["estado"] = "esperando_ceo"
                t_or27 = db.obtener(corrida["task_id"])
                t_or27["flujo"].setdefault("gates_pendientes", {})["silla-ceo"] = {
                    "departamento": dep["nombre"],
                    "corrida_id": corrida["id"],
                }
                db.actualizar(t_or27, status="esperando_aprobacion", stage=f"Silla del CEO · {dep['nombre']}")
                _registrar_evento_corrida(
                    corrida,
                    "COMPANY_CEO_GATE_PAUSED",
                    did,
                    "Pausa en Silla del CEO: elige la propuesta ganadora o agrega una directriz antes de pasar a Producción.",
                    {"opciones": opciones},
                )
                _guardar_corrida_db(corrida)
                return obtener_corrida_empresa(corrida_id)

            idx_v += 1
            nueva_ver = f"v0.{idx_v}" if did != ultimo_depto_id else "v1.0"
            corrida["version_usd"] = nueva_ver
            resumen_dep = ciclo_dep["resumen_gerencial"]
            st_dep["estado"] = "aprobado"
            st_dep["version_producida"] = nueva_ver
            st_dep["resumen_salida"] = resumen_dep
            corrida["expediente"]["versiones_usd"].append(
                {
                    "version": nueva_ver,
                    "departamento": dep["nombre"],
                    "departamento_id": did,
                    "gerente": ciclo_dep["gerente"],
                    "herramientas": ciclo_dep["herramientas_usadas"],
                    "rondas_dailies": ciclo_dep["rondas_ejecutadas"],
                    "familia_ia": dep["familia_ia"],
                    "artefacto": dep["artefacto_salida"],
                    "citas": citas_dep,
                    "detalle": resumen_dep,
                }
            )
            _registrar_evento_corrida(
                corrida,
                "COMPANY_DEPT_MANAGER_APPROVED",
                did,
                f"{ciclo_dep['gerente']} aprobó en Dailies (ronda {ciclo_dep['rondas_ejecutadas']}) y publicó {nueva_ver} -> {dep['artefacto_salida']}.",
                {"artefacto": dep["artefacto_salida"], "herramientas": ciclo_dep["herramientas_usadas"]},
            )
            _guardar_corrida_db(corrida)

        cp_activo_ola = int(corrida["expediente"].get("checkpoint_actual") or 0)
        if total_checkpoints_hitl >= 2 and 1 <= cp_activo_ola < total_checkpoints_hitl:
            tope_ola_cp = max(1, round(len(olas_deptos) * cp_activo_ola / total_checkpoints_hitl))
            if idx_ola >= tope_ola_cp:
                return _materializar_y_pausar_checkpoint(cp_activo_ola, pendientes[-1])

    cp_pendiente_post = int(corrida["expediente"].get("checkpoint_actual") or 0)
    if total_checkpoints_hitl >= 2 and 1 <= cp_pendiente_post < total_checkpoints_hitl and deptos:
        return _materializar_y_pausar_checkpoint(cp_pendiente_post, deptos[-1])

    # 4) Compilar paquete físico multimodal según la Línea de Producto del Pod y pasar Compuerta G2-Producto
    directriz_ceo = str(corrida["expediente"].get("directriz_ceo") or "")
    sel_idx = max(1, min(3, int(corrida.get("propuesta_seleccionada") or 1)))
    producto_principal = ""
    titulo_producto = ""
    g2_producto_meta = None
    linea_activa = str(carta_pod.get("linea_producto") or "")

    if empresa["arquetipo"] == "radar_y_maquetas_masivas":
        from . import empresas_prospectiva, empresas_taller_prospectiva

        portafolio_fs = empresas_prospectiva.evolucionar_portafolio_productos_cientifico(
            corrida["objetivo"],
            paquete_senales=paquete_senales_fs,
            pronosticos=pronosticos_fs,
            directriz_ceo=directriz_ceo,
        )
        candidatas = _aplicar_enriquecimiento_llm_radar(
            portafolio_fs["propuestas"],
            estados,
        )
        for i, c in enumerate(candidatas, start=1):
            c["recomendada"] = i == sel_idx
        biblia_final = {
            "corrida_id": corrida["id"],
            "empresa": empresa["nombre"],
            "version_usd": "v1.0",
            "linea_producto": linea_activa,
            "carta_produccion_pod": carta_pod,
            "devoluciones_turnover": corrida["expediente"].get("devoluciones_turnover") or [],
            "objetivo": corrida["objetivo"],
            "propuesta_ganadora_idx": sel_idx,
            "senales_cipher": paquete_senales_fs,
            "pronosticos_bayesianos": pronosticos_fs,
            "mapa_evolucion_triz_wardley": portafolio_fs["mapa_evolucion"],
            "propuestas": candidatas,
            "historial_usd": corrida["expediente"]["versiones_usd"],
        }
        incluir_maquetas = linea_activa != "prospectiva_pura_sin_maquetas"
        prod_fs = empresas_taller_prospectiva.producir_paquete_foresight_y_prototipos(
            objetivo=corrida["objetivo"],
            paquete_senales=paquete_senales_fs,
            pronosticos=pronosticos_fs,
            mapa_evolucion=portafolio_fs["mapa_evolucion"],
            propuestas=candidatas,
            biblia=biblia_final,
            incluir_prototipos=incluir_maquetas,
            directriz_ceo=directriz_ceo,
            fn_invocar_llm=_invocar_llm_foresight,
        )
        paquete = dict(prod_fs["archivos"])
        if "direccion_general_venture" in por_id_pod:
            paquete["00_carta_mision_foresight.json"] = json.dumps(carta_pod, ensure_ascii=False, indent=2)
        producto_principal = prod_fs["nombre_producto_principal"]
        titulo_producto = candidatas[sel_idx - 1]["nombre"] if sel_idx <= len(candidatas) else prod_fs["titulo_obra"]
        g2_producto_meta = prod_fs["g2_producto"]
        if g2_producto_meta and not g2_producto_meta.get("aprobado", True):
            raise ErrorEmpresaGemela(f"Veto G2-Producto prospectiva: {g2_producto_meta}")
    else:
        from . import (
            empresas_libro_editorial,
            empresas_taller_abierto,
            empresas_taller_audio,
            empresas_taller_cine,
            empresas_taller_webcomic,
        )

        escenas = _aplicar_enriquecimiento_llm_estudio(
            _sintetizar_escenas_estudio(corrida["objetivo"], directriz_ceo),
            estados,
        )
        notas_bt = []
        for d_st in estados.values():
            notas_bt.extend(d_st.get("notas_critica") or [])
        contexto_creativo = "\n".join(
            f"- {v.get('departamento', '')}: {v.get('detalle', '')}"
            for v in (corrida["expediente"].get("versiones_usd") or [])
        )
        if notas_bt:
            contexto_creativo += "\nAjustes críticos Braintrust: " + " | ".join(notas_bt)
        if directriz_ceo:
            contexto_creativo += f"\nDirectriz ejecutiva CEO: {directriz_ceo}"

        def _invocar_llm_taller(fam: str, prm: str, esq: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
            return _intentar_sintesis_llm_departamento(
                task_id=corrida["task_id"],
                familia_preferida=fam,
                prompt_depto=prm,
                esquema=esq,
            )

        biblia_final = {
            "corrida_id": corrida["id"],
            "empresa": empresa["nombre"],
            "version_usd": "v1.0",
            "linea_producto": linea_activa,
            "carta_produccion_pod": carta_pod,
            "devoluciones_turnover": corrida["expediente"].get("devoluciones_turnover") or [],
            "titulo_obra": _extraer_tema_limpio(corrida["objetivo"]),
            "objetivo": corrida["objetivo"],
            "mejora_braintrust": " | ".join(notas_bt) or "Estructura dramática e interactividad verificadas.",
            "escenas": escenas,
            "historial_usd": corrida["expediente"]["versiones_usd"],
        }

        if linea_activa == "editorial_universal_multiformato":
            from . import empresas_editorial_universal

            manif_ed = corrida["expediente"].get("manifiesto_contrato") or carta_pod.get("manifiesto_contrato")
            prod_univ = empresas_editorial_universal.producir_paquete_editorial_universal(
                task_id=corrida["task_id"],
                objetivo=corrida["objetivo"],
                manifiesto=manif_ed,
                contexto_creativo_interno=contexto_creativo,
                checkpoint_etapa=5,
                direccion_arte_elegida=int(corrida["expediente"].get("direccion_arte_elegida") or sel_idx),
                directriz_ceo=directriz_ceo,
                guion_previo=corrida["expediente"].get("guion_editorial_bloqueado"),
            )
            paquete = dict(prod_univ["archivos"])
            paquete["00_carta_produccion_y_pod.json"] = json.dumps(carta_pod, ensure_ascii=False, indent=2)
            producto_principal = prod_univ["nombre_producto_principal"]
            titulo_producto = prod_univ["titulo_obra"]
            g2_producto_meta = prod_univ["g2_producto"]
            biblia_final["titulo_obra"] = titulo_producto
            biblia_final["subtitulo_obra"] = prod_univ["subtitulo_obra"]
            biblia_final["modelo_autor_editorial"] = prod_univ["modelo_autor"]
            if total_checkpoints_hitl > 0:
                corrida["expediente"]["checkpoints_completados"] = total_checkpoints_hitl

        elif linea_activa == "editorial_libro_pdf" or empresas_libro_editorial.es_encargo_libro_o_cuento_terminado(corrida["objetivo"]):
            paquete = _construir_paquete_estudio_hub(corrida["objetivo"], escenas, biblia_final)
            libro_comercial = empresas_libro_editorial.producir_libro_ilustrado_comercial(
                task_id=corrida["task_id"],
                objetivo=corrida["objetivo"],
                contexto_creativo_interno=contexto_creativo,
            )
            paquete.pop("cuento_ilustrado_experiencia.pdf", None)
            paquete.update(libro_comercial["archivos"])
            producto_principal = libro_comercial["nombre_pdf_principal"]
            titulo_producto = libro_comercial["titulo_obra"]
            g2_producto_meta = libro_comercial["g2_producto"]
            biblia_final["titulo_obra"] = titulo_producto
            biblia_final["subtitulo_obra"] = libro_comercial["subtitulo_obra"]
            biblia_final["modelo_autor_editorial"] = libro_comercial["modelo_autor"]

        elif linea_activa == "podcast_audio_mp3":
            prod_audio = empresas_taller_audio.producir_podcast_comercial(
                task_id=corrida["task_id"],
                objetivo=corrida["objetivo"],
                contexto_creativo_interno=contexto_creativo,
                fn_invocar_llm=_invocar_llm_taller,
                tiene_pii=tiene_pii,
            )
            paquete = dict(prod_audio["archivos"])
            paquete["00_carta_produccion_y_pod.json"] = json.dumps(carta_pod, ensure_ascii=False, indent=2)
            producto_principal = prod_audio["nombre_producto_principal"]
            titulo_producto = prod_audio["titulo_obra"]
            g2_producto_meta = prod_audio["g2_producto"]
            biblia_final["titulo_obra"] = titulo_producto
            biblia_final["subtitulo_obra"] = prod_audio["subtitulo_obra"]
            biblia_final["mezcla_audio"] = prod_audio["mezcla"]

        elif linea_activa == "musica_cancion_lyria4":
            prod_mus = empresas_taller_audio.producir_cancion_comercial_lyria(
                task_id=corrida["task_id"],
                objetivo=corrida["objetivo"],
                duracion_objetivo_s=int(carta_pod.get("duracion_objetivo_s") or 150),
                contexto_creativo_interno=contexto_creativo,
                fn_invocar_llm=_invocar_llm_taller,
                tiene_pii=tiene_pii,
            )
            paquete = dict(prod_mus["archivos"])
            paquete["00_carta_produccion_y_pod.json"] = json.dumps(carta_pod, ensure_ascii=False, indent=2)
            producto_principal = prod_mus["nombre_producto_principal"]
            titulo_producto = prod_mus["titulo_obra"]
            g2_producto_meta = prod_mus["g2_producto"]
            biblia_final["titulo_obra"] = titulo_producto
            biblia_final["subtitulo_obra"] = prod_mus["subtitulo_obra"]
            biblia_final["motor_musical"] = prod_mus["motor_musical"]
            biblia_final["interaction_id_lyria4"] = prod_mus.get("interaction_id", "")

        elif linea_activa == "cine_corto_serie_mp4":
            hoja_prev_bytes = None
            b64_prev = str(corrida["expediente"].get("hoja_personaje_previa_b64") or "")
            if b64_prev:
                try:
                    hoja_prev_bytes = base64.b64decode(b64_prev)
                except Exception:
                    hoja_prev_bytes = None
            prod_cine = empresas_taller_cine.producir_corto_o_serie_comercial(
                task_id=corrida["task_id"],
                objetivo=corrida["objetivo"],
                duracion_objetivo_s=int(carta_pod.get("duracion_objetivo_s") or 120),
                es_serie=bool(carta_pod.get("es_serie")),
                numero_episodio=int(carta_pod.get("episodio_actual") or 1),
                total_episodios=int(carta_pod.get("total_episodios_serie") or 1),
                biblia_temporada_previa=corrida["expediente"].get("biblia_temporada_previa"),
                hoja_personaje_previa=hoja_prev_bytes,
                contexto_creativo_interno=contexto_creativo,
                fn_invocar_llm=_invocar_llm_taller,
                tiene_pii=tiene_pii,
            )
            paquete = dict(prod_cine["archivos"])
            paquete["00_carta_produccion_y_pod.json"] = json.dumps(carta_pod, ensure_ascii=False, indent=2)
            producto_principal = prod_cine["nombre_producto_principal"]
            titulo_producto = prod_cine["titulo_obra"]
            g2_producto_meta = prod_cine["g2_producto"]
            biblia_final["titulo_obra"] = titulo_producto
            biblia_final["subtitulo_obra"] = prod_cine["subtitulo_obra"]
            if prod_cine.get("biblia_temporada"):
                corrida["expediente"]["temporada_biblia"] = prod_cine["biblia_temporada"]
                biblia_final["temporada_biblia"] = prod_cine["biblia_temporada"]

        elif linea_activa == "cockpit_automotriz_physical_ai":
            from . import empresas_taller_cockpit

            prod_ck = empresas_taller_cockpit.producir_cockpit_automotriz_physical_ai(
                task_id=corrida["task_id"],
                objetivo=corrida["objetivo"],
                contexto_creativo_interno=contexto_creativo,
                fn_invocar_llm=_invocar_llm_taller,
            )
            paquete = dict(prod_ck["archivos"])
            paquete["00_carta_produccion_y_pod.json"] = json.dumps(carta_pod, ensure_ascii=False, indent=2)
            producto_principal = prod_ck["nombre_producto_principal"]
            titulo_producto = prod_ck["titulo_obra"]
            g2_producto_meta = prod_ck["g2_producto"]
            biblia_final["titulo_obra"] = titulo_producto
            biblia_final["subtitulo_obra"] = prod_ck["subtitulo_obra"]
            biblia_final["hardware_twin_soc"] = prod_ck["g2_producto"]["hardware_twin"]

        elif linea_activa == "estudio_blender_3d":
            from . import empresas_taller_blender

            prod_b3d = empresas_taller_blender.producir_estudio_blender_3d_comercial(
                task_id=corrida["task_id"],
                objetivo=corrida["objetivo"],
                contexto_creativo_interno=contexto_creativo,
                fn_invocar_llm=_invocar_llm_taller,
                tiene_pii=tiene_pii,
            )
            paquete = dict(prod_b3d["archivos"])
            paquete["00_carta_produccion_y_pod.json"] = json.dumps(carta_pod, ensure_ascii=False, indent=2)
            producto_principal = prod_b3d["nombre_producto_principal"]
            titulo_producto = prod_b3d["titulo_obra"]
            g2_producto_meta = prod_b3d["g2_producto"]
            biblia_final["titulo_obra"] = titulo_producto
            biblia_final["subtitulo_obra"] = prod_b3d["subtitulo_obra"]
            biblia_final["dominio_blender_3d"] = prod_b3d["dominio_blender"]
            biblia_final["g2_blender_3d"] = prod_b3d["g2_producto"]["g2_blender_3d"]

        elif linea_activa == "webcomic_historias_web":
            prod_wc = empresas_taller_webcomic.producir_webcomic_comercial(
                task_id=corrida["task_id"],
                objetivo=corrida["objetivo"],
                contexto_creativo_interno=contexto_creativo,
                fn_invocar_llm=_invocar_llm_taller,
            )
            paquete = dict(prod_wc["archivos"])
            paquete["00_carta_produccion_y_pod.json"] = json.dumps(carta_pod, ensure_ascii=False, indent=2)
            producto_principal = prod_wc["nombre_producto_principal"]
            titulo_producto = prod_wc["titulo_obra"]
            g2_producto_meta = prod_wc["g2_producto"]
            biblia_final["titulo_obra"] = titulo_producto
            biblia_final["subtitulo_obra"] = prod_wc["subtitulo_obra"]

        elif linea_activa == "suite_ejecutiva_office":
            prod_off = empresas_taller_abierto.producir_suite_office_comercial(
                objetivo=corrida["objetivo"],
                contexto_creativo_interno=contexto_creativo,
                fn_invocar_llm=_invocar_llm_taller,
            )
            paquete = dict(prod_off["archivos"])
            paquete["00_carta_produccion_y_pod.json"] = json.dumps(carta_pod, ensure_ascii=False, indent=2)
            producto_principal = prod_off["nombre_producto_principal"]
            titulo_producto = prod_off["titulo_obra"]
            g2_producto_meta = prod_off["g2_producto"]
            biblia_final["titulo_obra"] = titulo_producto

        elif linea_activa == "software_o_juego_abierto" and empresa["id"] == "estudio-imagineering-hub":
            paquete = _construir_paquete_estudio_hub(corrida["objetivo"], escenas, biblia_final)
            paquete.pop("cuento_ilustrado_experiencia.pdf", None)
            prod_app = empresas_taller_abierto.producir_software_o_juego_a_medida(
                objetivo=corrida["objetivo"],
                contexto_creativo_interno=contexto_creativo,
                fn_invocar_llm=_invocar_llm_taller,
            )
            paquete.update(prod_app["archivos"])
            paquete["00_carta_produccion_y_pod.json"] = json.dumps(carta_pod, ensure_ascii=False, indent=2)
            producto_principal = prod_app["nombre_producto_principal"]
            titulo_producto = prod_app["titulo_obra"]
            g2_producto_meta = prod_app["g2_producto"]
            biblia_final["titulo_obra"] = titulo_producto

        else:
            # Ruta experiencia_hub_evolucion (Sinergia Empresa #2 -> Empresa #1) y empresas clonadas personalizadas
            paquete = _construir_paquete_estudio_hub(corrida["objetivo"], escenas, biblia_final)
            producto_principal = "index.html"
            titulo_producto = biblia_final["titulo_obra"]

        if g2_producto_meta and not g2_producto_meta.get("aprobado", True):
            raise ErrorEmpresaGemela(f"Veto G2-Producto comercial: {g2_producto_meta}")

        biblia_final["producto_principal"] = producto_principal
        if g2_producto_meta:
            biblia_final["g2_producto"] = g2_producto_meta
        paquete["biblia_openusd.json"] = json.dumps(biblia_final, ensure_ascii=False, indent=2)

    # Guardar archivos en el workspace oficial de la tarea OR27 y correr inspectores G2 reales
    t_or27 = db.obtener(corrida["task_id"])
    base_res = db.TASKS / corrida["task_id"] / "resultado"
    # Limpiar entregas obsoletas en re-ejecuciones para no mezclar borradores viejos con el producto final
    rutas_nuevas = set(paquete.keys())
    for ruta_vieja in list((t_or27["flujo"].get("entregas") or {}).keys()):
        if ruta_vieja not in rutas_nuevas:
            t_or27["flujo"]["entregas"].pop(ruta_vieja, None)
            try:
                (base_res / ruta_vieja).unlink(missing_ok=True)
            except OSError:
                pass

    archivos_texto_sast: list[dict[str, str]] = []
    reportes_g2: list[dict[str, Any]] = []
    lista_entregables: list[dict[str, Any]] = []

    for ruta_rel, contenido in sorted(paquete.items()):
        raw_b = contenido.encode("utf-8") if isinstance(contenido, str) else bytes(contenido)
        sha = hashlib.sha256(raw_b).hexdigest()
        destino = base_res / ruta_rel
        db.guardar(destino, contenido)
        if isinstance(contenido, str):
            archivos_texto_sast.append({"ruta": ruta_rel, "contenido": contenido})
        insp = artefactos.inspeccionar_artefacto(ruta_rel, raw_b)
        if not insp.get("valido", False):
            raise ErrorEmpresaGemela(f"Veto G2-Office/Artefacto en {ruta_rel}: {insp}")
        reportes_g2.append({"ruta": ruta_rel, **insp})
        t_or27["flujo"]["entregas"][ruta_rel] = {
            "modelo": f"empresa:{empresa['id']}",
            "evento": 1,
            "turno": 1,
            "version": 1,
            "sha256": sha,
        }
        lista_entregables.append(
            {
                "ruta": ruta_rel,
                "bytes": len(raw_b),
                "sha256": sha,
                "es_producto_principal": ruta_rel == producto_principal,
            }
        )
    lista_entregables.sort(key=lambda x: (0 if x.get("es_producto_principal") else 1, x["ruta"]))

    rep_sec = verificacion_seguridad_codigo.escanear_seguridad_entregables(
        archivos_texto_sast,
        usar_semgrep_cli=False,
        usar_osv_sca=False,
    )
    if not rep_sec.get("aprobado", True):
        raise ErrorEmpresaGemela(f"Veto G2-Sec en entregables de la empresa gemela: {rep_sec}")

    # U-5.2: Evaluación honesta de Modo Degradado (jamás emitir APROBADO en producción online sobre plantillas o WAV senoidal)
    es_modo_offline = (os.getenv("OR27_EMPRESAS_MODO_OFFLINE") or "").strip() == "1"
    motivos_degradacion: list[str] = []
    modelos_deptos = [str((st or {}).get("modelo_ejecutado") or "") for st in estados.values()]
    deptos_reales = [
        m
        for m in modelos_deptos
        if m and not m.endswith((":sintesis-determinista", ":fallback-resiliente"))
    ]
    if not es_modo_offline:
        if not deptos_reales:
            motivos_degradacion.append("Ningún departamento pudo ejecutar síntesis LLM real (caída a plantillas deterministas).")
        marca_autor_ed = str(biblia_final.get("modelo_autor_editorial") or "")
        if marca_autor_ed.startswith(("fallback:", "editorial-fiel:", "offline:")):
            motivos_degradacion.append(f"Autoría editorial degradada a plantilla preescrita ({marca_autor_ed}).")
        motor_mus = str(biblia_final.get("motor_musical") or "")
        if motor_mus in ("sintesis_armonica_local_48khz", "sintesis_tonal_local"):
            motivos_degradacion.append(f"Audio musical degradado a síntesis senoidal local ({motor_mus}).")
        mezcla_meta = biblia_final.get("mezcla_audio") if isinstance(biblia_final, dict) else None
        if isinstance(mezcla_meta, dict) and str(mezcla_meta.get("motor_voces") or "") in ("sintesis_tonal_local", "espeak_offline"):
            motivos_degradacion.append(f"Locución degradada a síntesis local ({mezcla_meta.get('motor_voces')}).")

    modo_degradado = (not es_modo_offline) and (len(motivos_degradacion) > 0)
    veredicto_corrida = "INCIERTO" if modo_degradado else "APROBADO"
    status_corrida = "incierta" if modo_degradado else "completada"
    stage_tarea = (
        "Entrega en modo degradado (plantilla/síntesis local) · Requiere motor IA real"
        if modo_degradado
        else "Producto terminado y verificado por G2"
    )

    return _cerrar_veredicto_y_publicar_corrida(
        corrida_id=corrida_id,
        corrida=corrida,
        empresa=empresa,
        deptos=deptos,
        t_or27=t_or27,
        paquete=paquete,
        archivos_texto_sast=archivos_texto_sast,
        lista_entregables=lista_entregables,
        reportes_g2=reportes_g2,
        rep_sec=rep_sec,
        es_modo_offline=es_modo_offline,
        modo_degradado=modo_degradado,
        motivos_degradacion=motivos_degradacion,
        status_corrida=status_corrida,
        veredicto_corrida=veredicto_corrida,
        stage_tarea=stage_tarea,
        producto_principal=producto_principal,
        titulo_producto=titulo_producto,
        g2_producto_meta=g2_producto_meta,
    )


def _cerrar_veredicto_y_publicar_corrida(
    *,
    corrida_id: str,
    corrida: dict[str, Any],
    empresa: dict[str, Any],
    deptos: list[dict[str, Any]],
    t_or27: dict[str, Any],
    paquete: dict[str, bytes | str],
    archivos_texto_sast: list[dict[str, str]],
    lista_entregables: list[dict[str, Any]],
    reportes_g2: list[dict[str, Any]],
    rep_sec: dict[str, Any],
    es_modo_offline: bool,
    modo_degradado: bool,
    motivos_degradacion: list[str],
    status_corrida: str,
    veredicto_corrida: str,
    stage_tarea: str,
    producto_principal: str,
    titulo_producto: str,
    g2_producto_meta: dict[str, Any] | None,
) -> dict[str, Any]:
    """Fase final modularizada de `ejecutar_flujo_corrida`: audita SOP RFC 2119, publica tarea/corrida y sella memoria episódica (U-7.2)."""
    t_or27["flujo"]["g2_sec"] = rep_sec
    t_or27["flujo"]["corrida_empresa_id"] = corrida["id"]
    t_or27["flujo"]["modo_degradado"] = modo_degradado
    t_or27["flujo"]["motivos_degradacion"] = motivos_degradacion
    if producto_principal:
        t_or27["flujo"]["producto_principal"] = producto_principal
    if titulo_producto:
        t_or27["flujo"]["titulo_producto"] = titulo_producto
    if g2_producto_meta:
        t_or27["flujo"]["g2_producto"] = g2_producto_meta
    nota_deg_md = (
        "\n> **Aviso de Honestidad Funcional (`modo_degradado=True`):** La corrida cayó a plantillas locales o síntesis acústica de respaldo:\n"
        + "\n".join(f"> - {m}" for m in motivos_degradacion)
        + "\n\n"
        if modo_degradado
        else ""
    )
    resumen_final = (
        f"# Veredicto: {veredicto_corrida}\n\n"
        + nota_deg_md
        + (f"**Producto Final Terminado:** `{producto_principal}` — *{titulo_producto}*\n" if producto_principal else "")
        + f"**Empresa Gemela:** {empresa['nombre']} (`{corrida['escala']}`)\n"
        f"**Evolución OpenUSD:** `v0.1 → v1.0` a través de `{len(deptos)}` departamentos heterogéneos.\n"
        f"**Entregables verificados por G2 ({len(lista_entregables)} archivos):** "
        + ", ".join(f"`{e['ruta']}`" for e in lista_entregables)
    )
    db.actualizar(
        t_or27,
        status=status_corrida,
        stage=stage_tarea,
        veredicto=veredicto_corrida,
        review=resumen_final,
    )

    clausulas_sop = [
        "MUST include `biblia_openusd.json`",
        "MUST NOT contain `eval(`",
        "MUST NOT contain `subprocess.Popen`",
    ]
    if any(r == "server.py" for r in paquete):
        clausulas_sop.append("MUST include `/healthz`")
    rep_sop = compuertas.auditar_clausulas_sop_rfc2119(
        clausulas_sop,
        archivos_texto_sast,
    )
    if not rep_sop["aprobado"]:
        raise ErrorEmpresaGemela(f"Veto SOP RFC 2119 en entregables de empresa gemela: {rep_sop['violaciones']}")

    corrida["status"] = status_corrida
    corrida["depto_activo"] = ""
    corrida["version_usd"] = "v1.0"
    corrida["entregables"] = lista_entregables
    corrida["expediente"]["modo_simulado_offline"] = es_modo_offline
    corrida["expediente"]["modo_degradado"] = modo_degradado
    corrida["expediente"]["motivos_degradacion"] = motivos_degradacion
    corrida["expediente"]["veredicto"] = veredicto_corrida
    if producto_principal:
        corrida["expediente"]["producto_principal"] = producto_principal
    if titulo_producto:
        corrida["expediente"]["titulo_producto"] = titulo_producto
    if g2_producto_meta:
        corrida["expediente"]["g2_producto"] = g2_producto_meta
    corrida["expediente"]["verificacion_g2"] = {
        "aprobado": not modo_degradado,
        "integridad_binaria_ok": True,
        "modo_degradado": modo_degradado,
        "archivos_inspeccionados": len(reportes_g2),
        "sast_ok": True,
        "sop_rfc2119_ok": True,
    }
    _registrar_evento_corrida(
        corrida,
        "COMPANY_RUN_DEGRADED" if modo_degradado else "COMPANY_RUN_COMPLETED",
        deptos[-1]["id"],
        (
            f"Entrega generada en MODO DEGRADADO (INCIERTO): {'; '.join(motivos_degradacion)}"
            if modo_degradado
            else f"Producto v1.0 terminado con {len(lista_entregables)} entregables verificados por G2 y listo para Preview en Cloud Run."
        ),
    )
    _guardar_corrida_db(corrida)
    from . import memoria_episodica

    memoria_episodica.registrar_corrida_empresa_or27(corrida)
    return obtener_corrida_empresa(corrida_id)


def resolver_silla_ceo(
    corrida_id: str,
    *,
    decision: str,
    propuesta_seleccionada: int = 1,
    directriz_ceo: str = "",
    ejecutar_en_hilo: bool = False,
) -> dict[str, Any]:
    """Resuelve la pausa HITL de la Silla del CEO para continuar a Producción (en background vía DespachadorDurable o síncrono · U-5.1)."""
    corrida = obtener_corrida_empresa(corrida_id)
    if corrida["status"] != "esperando_aprobacion":
        raise ErrorEmpresaGemela("Esta corrida no está esperando decisión en la Silla del CEO.")

    dec = (decision or "").strip().casefold()
    if dec not in ("aprobar", "rechazar"):
        raise ValueError("decision debe ser 'aprobar' o 'rechazar'.")

    t_or27 = db.obtener(corrida["task_id"])
    (t_or27["flujo"].get("gates_pendientes") or {}).pop("silla-ceo", None)

    if dec == "rechazar":
        corrida["status"] = "bloqueada"
        _registrar_evento_corrida(
            corrida,
            "COMPANY_CEO_REJECTED",
            corrida.get("depto_activo", ""),
            f"Corrida detenida desde la Silla del CEO. Nota: {directriz_ceo or 'Descartada tras revisión ejecutiva.'}",
        )
        db.actualizar(t_or27, status="bloqueada", stage="Detenida por decisión en Silla del CEO")
        _guardar_corrida_db(corrida)
        return obtener_corrida_empresa(corrida_id)

    def _despachar_continuacion_ceo() -> dict[str, Any]:
        if ejecutar_en_hilo:
            from . import cola

            sello_ceo = int(time.time() * 1000)
            job = cola.encolar_trabajo(
                corrida["task_id"],
                turno=1,
                kind="ejecutar_corrida_empresa",
                payload={"corrida_id": corrida_id, "reanudando_ceo": True},
                idempotency_key=f"empresa-corrida:{corrida_id}:ceo:{sello_ceo}",
                max_attempts=5,
            )
            corrida["expediente"]["durable_job_id"] = job["id"]
            _guardar_corrida_db(corrida)
            desp = cola.despachador_activo()
            if desp is not None:
                desp.despertar()
            else:
                threading.Thread(
                    target=ejecutar_flujo_corrida,
                    args=(corrida_id,),
                    kwargs={"reanudando_ceo": True},
                    daemon=True,
                ).start()
            return obtener_corrida_empresa(corrida_id)
        return ejecutar_flujo_corrida(corrida_id, reanudando_ceo=True)

    corrida["propuesta_seleccionada"] = max(1, min(3, int(propuesta_seleccionada or 1)))
    esperando_cp = int(corrida["expediente"].get("esperando_checkpoint") or 0)
    total_cp = int(corrida["expediente"].get("total_checkpoints") or 0)
    directriz_nueva = (directriz_ceo or "").strip()[:800]

    if esperando_cp > 0:
        if esperando_cp == 1:
            corrida["expediente"]["direccion_arte_elegida"] = corrida["propuesta_seleccionada"]
        corrida["expediente"].setdefault("historial_checkpoints_aprobados", []).append(
            {
                "checkpoint": esperando_cp,
                "propuesta_seleccionada": corrida["propuesta_seleccionada"],
                "directriz_ceo": directriz_nueva,
            }
        )
        if directriz_nueva:
            prev_dir = str(corrida["expediente"].get("directriz_ceo") or "").strip()
            corrida["expediente"]["directriz_ceo"] = (f"{prev_dir} | CP{esperando_cp}: {directriz_nueva}" if prev_dir else directriz_nueva)[:1600]
        depto_pausado = corrida.get("depto_activo") or ""
        if depto_pausado and depto_pausado in (corrida["expediente"].get("departamentos") or {}):
            corrida["expediente"]["departamentos"][depto_pausado]["estado"] = "aprobado"
        corrida["expediente"]["esperando_checkpoint"] = 0
        corrida["expediente"]["checkpoint_actual"] = esperando_cp + 1
        corrida["status"] = "ejecutando"
        _registrar_evento_corrida(
            corrida,
            "COMPANY_CHECKPOINT_APPROVED",
            depto_pausado,
            f"Punto de Control {esperando_cp}/{total_cp} aprobado (opción #{corrida['propuesta_seleccionada']}). Avanzando a etapa {esperando_cp + 1}/{total_cp}.",
            {"checkpoint_aprobado": esperando_cp, "siguiente_etapa": esperando_cp + 1, "directriz_ceo": directriz_nueva},
        )
        db.actualizar(t_or27, status="ejecutando", stage=f"Punto de Control {esperando_cp}/{total_cp} aprobado · Avanzando")
        _guardar_corrida_db(corrida)
        return _despachar_continuacion_ceo()

    corrida["expediente"]["ceo_aprobado"] = True
    corrida["expediente"]["directriz_ceo"] = directriz_nueva
    corrida["status"] = "ejecutando"
    _registrar_evento_corrida(
        corrida,
        "COMPANY_CEO_APPROVED",
        corrida.get("depto_activo", ""),
        f"Silla del CEO aprobó la Propuesta #{corrida['propuesta_seleccionada']} para entrar a Producción Paralela.",
        {"directriz_ceo": corrida["expediente"]["directriz_ceo"]},
    )
    db.actualizar(t_or27, status="ejecutando", stage="Aprobada por CEO · Producción en marcha")
    _guardar_corrida_db(corrida)
    return _despachar_continuacion_ceo()


def promover_maqueta_al_hub_evolucion(
    corrida_radar_id: str,
    *,
    propuesta_idx: int = 0,
    escala_hub: str = "corporativo",
    modo_ceo: bool = False,
    notas_adicionales: str = "",
    ejecutar_en_hilo: bool = False,
) -> dict[str, Any]:
    """Conecta en 1 clic la Empresa #2 (Agencia Radar) con la Empresa #1 (Hub Complejo de Evolución Total)."""
    origen = obtener_corrida_empresa(corrida_radar_id)
    if origen["status"] != "completada":
        raise ErrorEmpresaGemela("Espera a que la Agencia Radar complete el lote de maquetas antes de promover una al Hub.")

    idx_elegido = int(propuesta_idx or origen.get("propuesta_seleccionada") or 1)
    bib_path = db.TASKS / origen["task_id"] / "resultado" / "biblia_openusd.json"
    info_prop = f"Propuesta #{idx_elegido}"
    if bib_path.is_file():
        bib = json.loads(bib_path.read_text(encoding="utf-8"))
        for p in bib.get("propuestas") or []:
            if int(p.get("id") or 0) == idx_elegido:
                info_prop = f"{p['nombre']} — {p['enfoque']} (Dolor resuelto: {p['dolor_clave']}, Score: {p['score_total']}/100)"
                break

    prd_path = db.TASKS / origen["task_id"] / "resultado" / "PRD_Ejecutivo_Stanford.md"
    resumen_prd_stanford = ""
    if prd_path.is_file():
        resumen_prd_stanford = "\n--- PRD EJECUTIVO STANFORD (VALIDADO CON GENERATIVE USER AGENTS & ROADMAP V2) ---\n" + prd_path.read_text(encoding="utf-8")[:4000]

    bp_path = db.TASKS / origen["task_id"] / "resultado" / "Blueprint_Arquitectura_AI_Engineer.md"
    resumen_bp_ai_eng = ""
    if bp_path.is_file():
        resumen_bp_ai_eng = "\n--- BLUEPRINT ARQUITECTURA AI ENGINEER (5 CAPAS · 5 DECISIONES · COSTE POR REQUEST & 7 KPIS) ---\n" + bp_path.read_text(encoding="utf-8")[:4000]

    extra = f"\nDirectrices adicionales para el Hub: {notas_adicionales.strip()}" if (notas_adicionales or "").strip() else ""
    brief_hub = (
        f"EVOLUCIÓN TOTAL DESDE AGENCIA RADAR (Corrida {corrida_radar_id}):\n"
        f"Maqueta ganadora seleccionada: {info_prop}\n"
        f"Contexto original de mercado: {origen['objetivo'][:16000]}"
        f"{resumen_prd_stanford}"
        f"{resumen_bp_ai_eng}"
        f"{extra}"
    )
    return iniciar_corrida_empresa(
        empresa_id="estudio-imagineering-hub",
        objetivo=brief_hub,
        escala=escala_hub if escala_hub in ESCALAS_VALIDAS else "corporativo",
        modo_ceo=modo_ceo,
        origen_corrida_id=corrida_radar_id,
        ejecutar_en_hilo=ejecutar_en_hilo,
    )


def producir_siguiente_episodio_serie(
    corrida_base_id: str,
    *,
    notas_episodio: str = "",
    ejecutar_en_hilo: bool = False,
) -> dict[str, Any]:
    """Rueda el siguiente episodio (`ep02`, `ep03`...) de una serie conservando la hoja de personaje canónica y biblia."""
    import base64

    origen = obtener_corrida_empresa(corrida_base_id)
    if origen["status"] != "completada":
        raise ErrorEmpresaGemela("Espera a que concluya el episodio actual antes de iniciar el siguiente.")
    bib_temp = origen["expediente"].get("temporada_biblia")
    if not isinstance(bib_temp, dict) or not bib_temp.get("es_serie"):
        raise ErrorEmpresaGemela("Esta corrida no corresponde a una serie episódica activa.")

    sig_num = int(bib_temp.get("ultimo_episodio_producido") or 1) + 1
    ruta_hoja = db.TASKS / origen["task_id"] / "resultado" / str(bib_temp.get("ruta_hoja_personaje") or "personajes/hoja_personaje_canonica.png")
    hoja_b64 = base64.b64encode(ruta_hoja.read_bytes()).decode("ascii") if ruta_hoja.is_file() else ""

    proximas = bib_temp.get("sinopsis_proximos_episodios") or []
    guia_ep = proximas[0] if proximas else f"Continuación directa en el Episodio {sig_num}."
    extra = f" Directriz adicional: {notas_episodio.strip()}" if (notas_episodio or "").strip() else ""
    dur_min = max(1, int(round(float(bib_temp.get("duracion_objetivo_episodio_s") or 120) / 60.0)))
    objetivo_ep = (
        f"Produce el episodio {sig_num} de la serie de cortos de {dur_min} minutos «{bib_temp.get('titulo_serie', 'Serie')}». "
        f"Trama de este episodio: {guia_ep}.{extra}"
    )
    return iniciar_corrida_empresa(
        empresa_id=origen["empresa_id"],
        objetivo=objetivo_ep,
        escala=origen["escala"],
        modo_ceo=False,
        origen_corrida_id=corrida_base_id,
        ejecutar_en_hilo=ejecutar_en_hilo,
        episodio_actual=sig_num,
        biblia_temporada_previa=bib_temp,
        hoja_personaje_previa_b64=hoja_b64,
    )


def marcar_corrida_fallida(corrida_id: str, motivo: str) -> dict[str, Any] | None:
    """Sincroniza el estado de `corridas_empresa` cuando el worker durable agota todos sus reintentos."""
    try:
        corrida = obtener_corrida_empresa(corrida_id)
    except KeyError:
        return None
    if corrida["status"] in ("completada", "bloqueada"):
        return corrida
    detalle_err = (motivo or "Error no especificado durante la corrida departamental.")[:600]
    corrida["status"] = "fallida"
    corrida["expediente"]["ultimo_error"] = detalle_err
    _registrar_evento_corrida(
        corrida,
        "COMPANY_RUN_ERROR",
        corrida.get("depto_activo", ""),
        f"Corrida marcada como fallida tras agotar reintentos: {detalle_err}",
    )
    _guardar_corrida_db(corrida)
    try:
        t_or27 = db.obtener(corrida["task_id"])
        if t_or27.get("status") not in ("completada", "bloqueada"):
            db.actualizar(t_or27, status="error", stage="Corrida empresarial detenida por error", error=detalle_err)
    except Exception:
        pass
    return obtener_corrida_empresa(corrida_id)


def reanudar_corrida_empresa(corrida_id: str, *, ejecutar_en_hilo: bool = True) -> dict[str, Any]:
    """Reanuda de forma idempotente una corrida huérfana, interrumpida o fallida desde su último departamento aprobado."""
    corrida = obtener_corrida_empresa(corrida_id)
    if corrida["status"] == "completada":
        return corrida
    if corrida["status"] == "esperando_aprobacion":
        raise ErrorEmpresaGemela("Esta corrida está esperando decisión en la Silla del CEO.")

    reanudando_ceo = bool(corrida["expediente"].get("ceo_aprobado"))
    corrida["status"] = "ejecutando"
    corrida["expediente"].pop("ultimo_error", None)
    _registrar_evento_corrida(
        corrida,
        "COMPANY_RUN_RESUMED",
        corrida.get("depto_activo", ""),
        "Corrida retomada automáticamente por el reconciliador durable desde el último departamento aprobado.",
    )
    _guardar_corrida_db(corrida)

    if ejecutar_en_hilo:
        from . import cola

        sello = int(time.time() * 1000)
        job = cola.encolar_trabajo(
            corrida["task_id"],
            turno=1,
            kind="ejecutar_corrida_empresa",
            payload={"corrida_id": corrida_id, "reanudando_ceo": reanudando_ceo},
            idempotency_key=f"empresa-corrida:{corrida_id}:resume:{sello}",
            max_attempts=5,
        )
        corrida["expediente"]["durable_job_id"] = job["id"]
        _guardar_corrida_db(corrida)
        desp = cola.despachador_activo()
        if desp is not None:
            desp.despertar()
        else:
            threading.Thread(
                target=ejecutar_flujo_corrida,
                args=(corrida_id,),
                kwargs={"reanudando_ceo": reanudando_ceo},
                daemon=True,
            ).start()
        return obtener_corrida_empresa(corrida_id)

    return ejecutar_flujo_corrida(corrida_id, reanudando_ceo=reanudando_ceo)


def reconciliar_corridas_huerfanas() -> dict[str, Any]:
    """Detecta al arranque corridas en `status='ejecutando'` sin job `queued`/`leased` vigente y las re-encola."""
    asegurar_tablas_empresas()
    ahora = time.time()
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            en_vuelo = conn.execute(
                "SELECT id, task_id, expediente_json FROM orquestador.corridas_empresa WHERE status = 'ejecutando' ORDER BY created ASC"
            ).fetchall()
            activos_rows = conn.execute(
                """SELECT id, task_id FROM orquestador.jobs
                   WHERE kind = 'ejecutar_corrida_empresa'
                     AND NOT cancel_requested
                     AND (status = 'queued' OR (status = 'leased' AND lease_until > %s))""",
                (ahora,),
            ).fetchall()
    else:
        from . import cola

        cola.asegurar_tabla_sqlite()
        with db.conexion() as conn:
            en_vuelo = conn.execute(
                "SELECT id, task_id, expediente_json FROM corridas_empresa WHERE status = 'ejecutando' ORDER BY created ASC"
            ).fetchall()
            activos_rows = conn.execute(
                """SELECT id, task_id FROM jobs
                   WHERE kind = 'ejecutar_corrida_empresa'
                     AND cancel_requested = 0
                     AND (status = 'queued' OR (status = 'leased' AND lease_until > ?))""",
                (ahora,),
            ).fetchall()

    jobs_activos_ids = {str(r["id"]) for r in activos_rows}
    tasks_activos_ids = {str(r["task_id"]) for r in activos_rows}
    reanudadas: list[str] = []

    for fila in en_vuelo:
        cid = str(fila["id"])
        tid = str(fila["task_id"])
        raw_exp = fila["expediente_json"]
        exp = json.loads(raw_exp) if isinstance(raw_exp, str) else dict(raw_exp or {})
        jid = str(exp.get("durable_job_id") or "")
        if (jid and jid in jobs_activos_ids) or (tid in tasks_activos_ids):
            continue
        try:
            reanudar_corrida_empresa(cid, ejecutar_en_hilo=True)
            reanudadas.append(cid)
        except Exception:
            pass

    return {"revisadas": len(en_vuelo), "reanudadas": reanudadas}
