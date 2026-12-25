"""Auditoría determinista SCA (Software Composition Analysis) costo-$0 y cero-cuenta con Google `OSV.dev`.

Integra `https://api.osv.dev/v1/querybatch` y `/v1/vulns/{id}` en la compuerta `G2-Sec`
(`app/verificacion_seguridad_codigo.py`), como endpoint REST (`/api/seguridad/sca`) y como
servidor MCP `stdio` de solo lectura (`python -X utf8 -B -m app.osv_sca --mcp-stdio`).

Invariantes Zero-Trust:
- Lista blanca estricta anti-SSRF exclusiva hacia `https://api.osv.dev/v1/...`.
- Cero credenciales requeridas ($0.00/mes, sin registro ni llave API).
- Degradación limpia offline (`estado="offline_omitido"`) en entornos sin salida a Internet o CI aislado.
- Envoltura anti-prompt-injection (`nonce`) cuando se expone vía MCP a modelos LLM.
"""
from __future__ import annotations

from functools import lru_cache
import json
import math
import os
from pathlib import Path
import re
import sys
import tomllib
from typing import Callable
import urllib.error
import urllib.parse
import urllib.request

URL_OSV_QUERYBATCH = "https://api.osv.dev/v1/querybatch"
URL_OSV_VULN_PREFIX = "https://api.osv.dev/v1/vulns/"
HOST_OSV_PERMITIDO = "api.osv.dev"
MAX_QUERIES_POR_LOTE = 500
MAX_HIDRATACIONES_VULN = 30
TIMEOUT_OSV_S = 6.0

_VULN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{2,96}$")
_REQ_PIN_RE = re.compile(
    r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]*\])?\s*(===|==|~=|>=)\s*([A-Za-z0-9][A-Za-z0-9._!+-]*)"
)
_SEMVER_CLEAN_RE = re.compile(r"^(\^|~|>=|=)?\s*v?(\d+\.\d+(?:\.\d+)?(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?)$")
_GOMOD_REQ_RE = re.compile(r"^\s*([A-Za-z0-9._/-]+\.[A-Za-z0-9._/-]+)\s+(v\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+incompatible)?)\b")

# Tablas oficiales FIRST.org CVSS v3.0 / v3.1 para puntuar vectores CVSS cuando OSV no incluye float directo
_CVSS3_AV = {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.20}
_CVSS3_AC = {"L": 0.77, "H": 0.44}
_CVSS3_PR_U = {"N": 0.85, "L": 0.62, "H": 0.27}
_CVSS3_PR_C = {"N": 0.85, "L": 0.68, "H": 0.50}
_CVSS3_UI = {"N": 0.85, "R": 0.62}
_CVSS3_CIA = {"H": 0.56, "L": 0.22, "N": 0.0}


class ErrorOSV(RuntimeError):
    pass


class ErrorSeguridadOSV(PermissionError):
    pass


def validar_url_osv_segura(url: str) -> str:
    """Garantiza anti-SSRF estricto: únicamente HTTPS hacia `api.osv.dev/v1/(querybatch|vulns/...)`."""
    texto = (url or "").strip()
    parsed = urllib.parse.urlsplit(texto)
    if parsed.scheme != "https" or parsed.hostname != HOST_OSV_PERMITIDO or parsed.port not in (None, 443):
        raise ErrorSeguridadOSV(f"URL bloqueada fuera de la lista blanca OSV.dev: {url!r}")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ErrorSeguridadOSV(f"Credenciales o parámetros inesperados en URL OSV.dev: {url!r}")
    if parsed.path == "/v1/querybatch":
        return texto
    if parsed.path.startswith("/v1/vulns/"):
        vuln_id = urllib.parse.unquote(parsed.path[len("/v1/vulns/") :])
        if "/" not in vuln_id and ".." not in vuln_id and _VULN_ID_RE.fullmatch(vuln_id):
            return texto
    raise ErrorSeguridadOSV(f"Ruta de endpoint OSV.dev no autorizada: {parsed.path!r}")


def _roundup_cvss3(val: float) -> float:
    int_input = round(val * 100_000)
    if (int_input % 10_000) == 0:
        return int_input / 100_000.0
    return (math.floor(int_input / 10_000) + 1) / 10.0


def calcular_puntaje_cvss_v3(vector_o_numero: str | float | int) -> float | None:
    """Calcula el Base Score oficial CVSS v3.0/v3.1 desde número directo o vector `CVSS:3.1/AV:.../C:./I:./A:.`."""
    if isinstance(vector_o_numero, (int, float)):
        v = float(vector_o_numero)
        return v if 0.0 <= v <= 10.0 else None
    raw = str(vector_o_numero or "").strip()
    if not raw:
        return None
    try:
        v_num = float(raw)
        return v_num if 0.0 <= v_num <= 10.0 else None
    except ValueError:
        pass
    if not raw.upper().startswith("CVSS:3."):
        return None
    partes = {}
    for seg in raw.split("/")[1:]:
        if ":" in seg:
            k, val = seg.split(":", 1)
            partes[k.upper()] = val.upper()
    try:
        scope = partes["S"]
        av = _CVSS3_AV[partes["AV"]]
        ac = _CVSS3_AC[partes["AC"]]
        pr = (_CVSS3_PR_C if scope == "C" else _CVSS3_PR_U)[partes["PR"]]
        ui = _CVSS3_UI[partes["UI"]]
        c = _CVSS3_CIA[partes["C"]]
        i = _CVSS3_CIA[partes["I"]]
        a = _CVSS3_CIA[partes["A"]]
    except KeyError:
        return None
    iss = 1.0 - ((1.0 - c) * (1.0 - i) * (1.0 - a))
    if iss <= 0.0:
        return 0.0
    if scope == "U":
        impact = 6.42 * iss
    else:
        impact = 7.52 * (iss - 0.029) - 3.25 * ((iss - 0.02) ** 15)
    if impact <= 0.0:
        return 0.0
    exploitability = 8.22 * av * ac * pr * ui
    if scope == "U":
        return _roundup_cvss3(min(impact + exploitability, 10.0))
    return _roundup_cvss3(min(1.08 * (impact + exploitability), 10.0))


def _severidad_desde_puntaje(score: float | None) -> str:
    if score is None:
        return "MEDIUM"
    if score >= 9.0:
        return "CRITICAL"
    if score >= 7.0:
        return "HIGH"
    if score >= 4.0:
        return "MEDIUM"
    if score > 0.0:
        return "LOW"
    return "LOW"


def clasificar_severidad_osv(vuln: dict) -> tuple[str, float | None]:
    """Determina `(SEVERIDAD_NORMALIZADA, cvss_score)` desde un objeto de vulnerabilidad OSV."""
    mejor_score: float | None = None
    for item in vuln.get("severity") or ():
        if isinstance(item, dict):
            sc = calcular_puntaje_cvss_v3(item.get("score") or "")
            if sc is not None and (mejor_score is None or sc > mejor_score):
                mejor_score = sc
    for contenedor in (vuln.get("database_specific"), vuln.get("ecosystem_specific")):
        if isinstance(contenedor, dict):
            sc_db = calcular_puntaje_cvss_v3(contenedor.get("cvss_score") or contenedor.get("score") or "")
            if sc_db is not None and (mejor_score is None or sc_db > mejor_score):
                mejor_score = sc_db
    if mejor_score is not None:
        return _severidad_desde_puntaje(mejor_score), mejor_score

    mapa_txt = {
        "CRITICAL": "CRITICAL",
        "HIGH": "HIGH",
        "MODERATE": "MEDIUM",
        "MEDIUM": "MEDIUM",
        "IMPORTANT": "HIGH",
        "LOW": "LOW",
    }
    for contenedor in (vuln.get("database_specific"), vuln.get("ecosystem_specific")):
        if isinstance(contenedor, dict):
            sev_raw = str(contenedor.get("severity") or "").strip().upper()
            if sev_raw in mapa_txt:
                return mapa_txt[sev_raw], None
    for aff in vuln.get("affected") or ():
        if isinstance(aff, dict):
            for contenedor in (aff.get("ecosystem_specific"), aff.get("database_specific")):
                if isinstance(contenedor, dict):
                    sev_raw = str(contenedor.get("severity") or "").strip().upper()
                    if sev_raw in mapa_txt:
                        return mapa_txt[sev_raw], None
    return "HIGH", None


def extraer_version_corregida_osv(vuln: dict, ecosistema: str = "", paquete: str = "") -> str:
    """Obtiene la primera versión `fixed` aplicable al paquete y ecosistema dados."""
    eco_low = (ecosistema or "").casefold()
    pkg_low = (paquete or "").casefold()
    candidatas: list[str] = []
    for aff in vuln.get("affected") or ():
        if not isinstance(aff, dict):
            continue
        pkg_obj = aff.get("package") if isinstance(aff.get("package"), dict) else {}
        if eco_low and str(pkg_obj.get("ecosystem") or "").casefold() not in ("", eco_low):
            continue
        if pkg_low and str(pkg_obj.get("name") or "").casefold() not in ("", pkg_low):
            continue
        for rng in aff.get("ranges") or ():
            if not isinstance(rng, dict):
                continue
            for ev in rng.get("events") or ():
                if isinstance(ev, dict) and ev.get("fixed"):
                    candidatas.append(str(ev["fixed"]))
    return candidatas[-1] if candidatas else ""


def _normalizar_nombre_pypi(nombre: str) -> str:
    return re.sub(r"[-_.]+", "-", (nombre or "").strip()).lower()


def _parsear_requirements_txt(ruta: str, texto: str) -> list[dict]:
    deps: list[dict] = []
    acumulada = ""
    linea_inicio = 1
    for num, cruda in enumerate(texto.splitlines(), 1):
        sin_comentario = cruda.split("#", 1)[0].strip()
        if not acumulada:
            linea_inicio = num
        if sin_comentario.endswith("\\"):
            acumulada += sin_comentario[:-1].strip() + " "
            continue
        linea = (acumulada + sin_comentario).strip()
        acumulada = ""
        if not linea or linea.startswith(("-", "git+", "http://", "https://", "file:", ".")):
            continue
        sin_marcador = linea.split(";", 1)[0].strip()
        sin_hashes = sin_marcador.split("--hash", 1)[0].strip()
        if "," in sin_hashes and "==" not in sin_hashes:
            continue
        m = _REQ_PIN_RE.match(sin_hashes)
        if not m:
            continue
        nombre, op, ver = m.group(1), m.group(2), m.group(3)
        if "*" in ver:
            continue
        deps.append(
            {
                "ecosistema": "PyPI",
                "paquete": _normalizar_nombre_pypi(nombre),
                "version": ver,
                "exacto": op in ("==", "==="),
                "ruta": ruta,
                "linea": linea_inicio,
            }
        )
    return deps


def _parsear_pyproject_toml(ruta: str, texto: str) -> list[dict]:
    deps: list[dict] = []
    try:
        data = tomllib.loads(texto)
    except tomllib.TOMLDecodeError:
        return deps
    project = data.get("project") if isinstance(data.get("project"), dict) else {}
    listas_pep508: list[str] = []
    if isinstance(project.get("dependencies"), list):
        listas_pep508.extend(str(x) for x in project["dependencies"])
    opt = project.get("optional-dependencies")
    if isinstance(opt, dict):
        for grupo in opt.values():
            if isinstance(grupo, list):
                listas_pep508.extend(str(x) for x in grupo)
    for spec in listas_pep508:
        m = _REQ_PIN_RE.match(spec.split(";", 1)[0].strip())
        if m and "*" not in m.group(3):
            deps.append(
                {
                    "ecosistema": "PyPI",
                    "paquete": _normalizar_nombre_pypi(m.group(1)),
                    "version": m.group(3),
                    "exacto": m.group(2) in ("==", "==="),
                    "ruta": ruta,
                    "linea": 1,
                }
            )
    poetry_deps = (((data.get("tool") or {}).get("poetry") or {}).get("dependencies"))
    if isinstance(poetry_deps, dict):
        for pkg, spec in poetry_deps.items():
            if pkg.casefold() == "python":
                continue
            ver_raw = spec.get("version", "") if isinstance(spec, dict) else (spec if isinstance(spec, str) else "")
            m_sv = _SEMVER_CLEAN_RE.match(str(ver_raw).strip())
            if m_sv:
                pref, ver = m_sv.group(1) or "", m_sv.group(2)
                deps.append(
                    {
                        "ecosistema": "PyPI",
                        "paquete": _normalizar_nombre_pypi(pkg),
                        "version": ver,
                        "exacto": pref in ("", "="),
                        "ruta": ruta,
                        "linea": 1,
                    }
                )
    return deps


def _parsear_pipfile_lock(ruta: str, texto: str) -> list[dict]:
    deps: list[dict] = []
    try:
        data = json.loads(texto)
    except ValueError:
        return deps
    if not isinstance(data, dict):
        return deps
    for seccion in ("default", "develop"):
        bloque = data.get(seccion)
        if not isinstance(bloque, dict):
            continue
        for pkg, info in bloque.items():
            if not isinstance(info, dict):
                continue
            ver = str(info.get("version") or "").strip()
            if ver.startswith("=="):
                ver = ver[2:].strip()
            if ver and "*" not in ver:
                deps.append(
                    {
                        "ecosistema": "PyPI",
                        "paquete": _normalizar_nombre_pypi(pkg),
                        "version": ver,
                        "exacto": True,
                        "ruta": ruta,
                        "linea": 1,
                    }
                )
    return deps


def _parsear_toml_lock_packages(ruta: str, texto: str, ecosistema: str) -> list[dict]:
    deps: list[dict] = []
    try:
        data = tomllib.loads(texto)
    except tomllib.TOMLDecodeError:
        return deps
    paquetes = data.get("package")
    if not isinstance(paquetes, list):
        return deps
    for item in paquetes:
        if not isinstance(item, dict):
            continue
        nombre = str(item.get("name") or "").strip()
        ver = str(item.get("version") or "").strip()
        if not nombre or not ver:
            continue
        if ecosistema == "PyPI":
            nombre = _normalizar_nombre_pypi(nombre)
        deps.append(
            {
                "ecosistema": ecosistema,
                "paquete": nombre,
                "version": ver,
                "exacto": True,
                "ruta": ruta,
                "linea": 1,
            }
        )
    return deps


def _parsear_package_json(ruta: str, texto: str) -> list[dict]:
    deps: list[dict] = []
    try:
        data = json.loads(texto)
    except ValueError:
        return deps
    if not isinstance(data, dict):
        return deps
    lineas = texto.splitlines()
    for seccion in ("dependencies", "devDependencies"):
        bloque = data.get(seccion)
        if not isinstance(bloque, dict):
            continue
        for pkg, spec in bloque.items():
            if not isinstance(spec, str):
                continue
            limpio = spec.strip()
            if not limpio or limpio.startswith(("workspace:", "file:", "link:", "git+", "http://", "https://", "npm:")):
                continue
            m_sv = _SEMVER_CLEAN_RE.match(limpio)
            if not m_sv:
                continue
            pref, ver = m_sv.group(1) or "", m_sv.group(2)
            num_linea = next((idx for idx, ln in enumerate(lineas, 1) if f'"{pkg}"' in ln), 1)
            deps.append(
                {
                    "ecosistema": "npm",
                    "paquete": pkg.strip(),
                    "version": ver,
                    "exacto": pref in ("", "="),
                    "ruta": ruta,
                    "linea": num_linea,
                }
            )
    return deps


def _parsear_package_lock_json(ruta: str, texto: str) -> list[dict]:
    deps: list[dict] = []
    try:
        data = json.loads(texto)
    except ValueError:
        return deps
    if not isinstance(data, dict):
        return deps
    if isinstance(data.get("packages"), dict):
        for clave_pkg, info in data["packages"].items():
            if not clave_pkg or not isinstance(info, dict):
                continue
            ver = str(info.get("version") or "").strip()
            if not ver:
                continue
            if "node_modules/" in clave_pkg:
                nombre = clave_pkg.rsplit("node_modules/", 1)[-1].strip("/")
            else:
                continue
            if nombre:
                deps.append(
                    {
                        "ecosistema": "npm",
                        "paquete": nombre,
                        "version": ver,
                        "exacto": True,
                        "ruta": ruta,
                        "linea": 1,
                    }
                )
    elif isinstance(data.get("dependencies"), dict):
        for pkg, info in data["dependencies"].items():
            if isinstance(info, dict) and info.get("version"):
                deps.append(
                    {
                        "ecosistema": "npm",
                        "paquete": str(pkg),
                        "version": str(info["version"]),
                        "exacto": True,
                        "ruta": ruta,
                        "linea": 1,
                    }
                )
    return deps


def _parsear_go_mod(ruta: str, texto: str) -> list[dict]:
    deps: list[dict] = []
    en_bloque = False
    for num, cruda in enumerate(texto.splitlines(), 1):
        linea = cruda.split("//", 1)[0].strip()
        if not linea:
            continue
        if linea.startswith("require (") or linea == "require(":
            en_bloque = True
            continue
        if en_bloque and linea == ")":
            en_bloque = False
            continue
        cuerpo = linea[len("require ") :].strip() if linea.startswith("require ") else (linea if en_bloque else "")
        if not cuerpo:
            continue
        m = _GOMOD_REQ_RE.match(cuerpo)
        if m:
            deps.append(
                {
                    "ecosistema": "Go",
                    "paquete": m.group(1),
                    "version": m.group(2),
                    "exacto": True,
                    "ruta": ruta,
                    "linea": num,
                }
            )
    return deps


def _parsear_cargo_toml(ruta: str, texto: str) -> list[dict]:
    deps: list[dict] = []
    try:
        data = tomllib.loads(texto)
    except tomllib.TOMLDecodeError:
        return deps
    for seccion in ("dependencies", "dev-dependencies"):
        bloque = data.get(seccion)
        if not isinstance(bloque, dict):
            continue
        for pkg, spec in bloque.items():
            ver_raw = spec.get("version", "") if isinstance(spec, dict) else (spec if isinstance(spec, str) else "")
            m_sv = _SEMVER_CLEAN_RE.match(str(ver_raw).strip())
            if m_sv:
                pref, ver = m_sv.group(1) or "", m_sv.group(2)
                deps.append(
                    {
                        "ecosistema": "crates.io",
                        "paquete": str(pkg),
                        "version": ver,
                        "exacto": pref == "=",
                        "ruta": ruta,
                        "linea": 1,
                    }
                )
    return deps


def extraer_dependencias_proyecto(archivos: list[dict]) -> list[dict]:
    """Extrae dependencias versionadas de manifiestos Python, Node.js, Go y Rust sin ejecutar código."""
    crudas: list[dict] = []
    tiene_npm_lock = False
    tiene_py_lock = False

    normalizados: list[tuple[str, str, str]] = []
    for item in archivos or ():
        ruta = str(item.get("ruta") or "").replace("\\", "/")
        if not ruta:
            continue
        raw = item.get("contenido", "")
        if isinstance(raw, (bytes, bytearray)):
            try:
                texto = bytes(raw).decode("utf-8")
            except UnicodeDecodeError:
                continue
        else:
            texto = str(raw or "")
        nombre = Path(ruta).name.casefold()
        if nombre == "package-lock.json":
            tiene_npm_lock = True
        elif nombre in ("pipfile.lock", "poetry.lock", "uv.lock"):
            tiene_py_lock = True
        normalizados.append((ruta, nombre, texto))

    for ruta, nombre, texto in normalizados:
        if (nombre == "requirements.txt" or (nombre.startswith("requirements") and nombre.endswith(".txt")) or nombre == "constraints.txt"):
            crudas.extend(_parsear_requirements_txt(ruta, texto))
        elif nombre == "pyproject.toml" and not tiene_py_lock:
            crudas.extend(_parsear_pyproject_toml(ruta, texto))
        elif nombre == "pipfile.lock":
            crudas.extend(_parsear_pipfile_lock(ruta, texto))
        elif nombre in ("poetry.lock", "uv.lock"):
            crudas.extend(_parsear_toml_lock_packages(ruta, texto, "PyPI"))
        elif nombre == "package-lock.json":
            crudas.extend(_parsear_package_lock_json(ruta, texto))
        elif nombre == "package.json" and not tiene_npm_lock:
            crudas.extend(_parsear_package_json(ruta, texto))
        elif nombre == "go.mod":
            crudas.extend(_parsear_go_mod(ruta, texto))
        elif nombre == "cargo.lock":
            crudas.extend(_parsear_toml_lock_packages(ruta, texto, "crates.io"))
        elif nombre == "cargo.toml":
            crudas.extend(_parsear_cargo_toml(ruta, texto))

    vistas: dict[tuple[str, str, str], dict] = {}
    for dep in crudas:
        clave = (dep["ecosistema"], dep["paquete"], dep["version"])
        existente = vistas.get(clave)
        if existente is None or (dep["exacto"] and not existente["exacto"]):
            vistas[clave] = dep
        if len(vistas) >= MAX_QUERIES_POR_LOTE:
            break
    return list(vistas.values())


def _http_osv_real(metodo: str, url: str, payload: dict | None = None, timeout_s: float = TIMEOUT_OSV_S) -> dict:
    url_segura = validar_url_osv_segura(url)
    cuerpo = json.dumps(payload).encode("utf-8") if payload is not None else None
    cabeceras = {
        "Accept": "application/json",
        "User-Agent": "OR27-G2Sec-OSV-Scanner/4.6 (+https://osv.dev)",
    }
    if cuerpo is not None:
        cabeceras["Content-Type"] = "application/json"
    req = urllib.request.Request(url_segura, data=cuerpo, headers=cabeceras, method=metodo.upper())
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        raw = resp.read(4 * 1024 * 1024)
    return json.loads(raw.decode("utf-8"))


@lru_cache(maxsize=512)
def _hidratar_vuln_cacheada(vuln_id: str, timeout_s: float = TIMEOUT_OSV_S) -> dict:
    if not _VULN_ID_RE.fullmatch(vuln_id or ""):
        raise ErrorSeguridadOSV(f"Identificador de vulnerabilidad OSV inválido: {vuln_id!r}")
    return _http_osv_real("GET", f"{URL_OSV_VULN_PREFIX}{urllib.parse.quote(vuln_id, safe='')}", None, timeout_s)


def limpiar_cache_osv() -> None:
    _hidratar_vuln_cacheada.cache_clear()


def auditar_dependencias_osv(
    archivos: list[dict],
    *,
    http_transport: Callable[[str, str, dict | None], dict] | None = None,
    permitir_degradacion_offline: bool = True,
    timeout_s: float = TIMEOUT_OSV_S,
) -> dict:
    """Ejecuta SCA determinista contra Google `OSV.dev` sobre todos los manifiestos presentes en `archivos`."""
    dependencias = extraer_dependencias_proyecto(archivos)
    if not dependencias:
        return {
            "aprobado": True,
            "estado": "sin_manifiestos",
            "proveedor": "google_osv_dev",
            "costo_usd": 0.0,
            "paquetes_analizados": 0,
            "vulnerabilidades": [],
            "hallazgos_g2_sec": [],
        }

    if http_transport is None and (os.getenv("OR27_OSV_OFFLINE") or "").strip() == "1":
        return {
            "aprobado": True,
            "estado": "offline_omitido",
            "proveedor": "google_osv_dev",
            "costo_usd": 0.0,
            "paquetes_analizados": len(dependencias),
            "vulnerabilidades": [],
            "hallazgos_g2_sec": [],
        }

    def _invocar(metodo: str, url: str, body: dict | None = None) -> dict:
        url_ok = validar_url_osv_segura(url)
        if http_transport is not None:
            return http_transport(metodo, url_ok, body)
        if metodo.upper() == "GET" and url_ok.startswith(URL_OSV_VULN_PREFIX):
            vid = urllib.parse.unquote(url_ok[len(URL_OSV_VULN_PREFIX) :])
            return _hidratar_vuln_cacheada(vid, timeout_s)
        return _http_osv_real(metodo, url_ok, body, timeout_s)

    queries = [
        {"package": {"name": d["paquete"], "ecosystem": d["ecosistema"]}, "version": d["version"]}
        for d in dependencias
    ]

    try:
        lote = _invocar("POST", URL_OSV_QUERYBATCH, {"queries": queries})
    except ErrorSeguridadOSV:
        raise
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        if permitir_degradacion_offline:
            return {
                "aprobado": True,
                "estado": "offline_omitido",
                "proveedor": "google_osv_dev",
                "costo_usd": 0.0,
                "paquetes_analizados": len(dependencias),
                "detalle_offline": str(exc)[:200],
                "vulnerabilidades": [],
                "hallazgos_g2_sec": [],
            }
        raise ErrorOSV(f"Error consultando Google OSV.dev: {exc}") from exc

    resultados = lote.get("results") if isinstance(lote, dict) else []
    if not isinstance(resultados, list):
        resultados = []

    hidratadas: dict[str, dict] = {}
    presupuesto_hidratacion = MAX_HIDRATACIONES_VULN
    vulnerabilidades: list[dict] = []
    hallazgos_g2: list[dict] = []

    for dep, res_dep in zip(dependencias, resultados):
        vulns_raw = (res_dep.get("vulns") if isinstance(res_dep, dict) else None) or []
        if not isinstance(vulns_raw, list):
            continue
        for v_stub in vulns_raw[:5]:
            if not isinstance(v_stub, dict):
                continue
            vid = str(v_stub.get("id") or "").strip()
            if not vid or not _VULN_ID_RE.fullmatch(vid):
                continue
            detalle_v = v_stub
            tiene_info_completa = bool(v_stub.get("severity") or v_stub.get("affected") or v_stub.get("database_specific"))
            if not tiene_info_completa:
                if vid in hidratadas:
                    detalle_v = hidratadas[vid]
                elif presupuesto_hidratacion > 0:
                    presupuesto_hidratacion -= 1
                    try:
                        detalle_v = _invocar("GET", f"{URL_OSV_VULN_PREFIX}{urllib.parse.quote(vid, safe='')}", None)
                        if isinstance(detalle_v, dict):
                            hidratadas[vid] = detalle_v
                        else:
                            detalle_v = v_stub
                    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
                        detalle_v = v_stub

            sev, score = clasificar_severidad_osv(detalle_v)
            aliases = [str(a) for a in (detalle_v.get("aliases") or ()) if isinstance(a, str)]
            cve_principal = next((a for a in aliases if a.upper().startswith("CVE-")), vid)
            version_fija = extraer_version_corregida_osv(detalle_v, dep["ecosistema"], dep["paquete"])
            resumen = str(detalle_v.get("summary") or detalle_v.get("details") or "Vulnerabilidad reportada en OSV.dev").strip()
            resumen_corto = " ".join(resumen.split())[:180]

            # Si el manifiesto solo declaró un rango aproximado (^/~ sin lockfile), degradar a MEDIUM para evitar falsos bloqueos
            severidad_efectiva = sev if dep["exacto"] else ("MEDIUM" if sev in ("CRITICAL", "HIGH") else sev)
            sugerencia = f" Actualiza a >= {version_fija}." if version_fija else " Actualiza a una versión parcheada."
            nota_pin = "" if dep["exacto"] else " (rango sin lockfile)"

            reg_vuln = {
                "osv_id": vid,
                "cve": cve_principal,
                "aliases": aliases,
                "ecosistema": dep["ecosistema"],
                "paquete": dep["paquete"],
                "version": dep["version"],
                "pin_exacto": dep["exacto"],
                "version_corregida": version_fija,
                "severidad_osv": sev,
                "severidad_efectiva": severidad_efectiva,
                "cvss_score": score,
                "ruta": dep["ruta"],
                "linea": dep["linea"],
                "resumen": resumen_corto,
            }
            vulnerabilidades.append(reg_vuln)
            hallazgos_g2.append(
                {
                    "regla": "SEC-SCA-OSV-CVE",
                    "severidad": severidad_efectiva,
                    "ruta": dep["ruta"],
                    "linea": dep["linea"],
                    "cwe": "CWE-1395",
                    "detalle": (
                        f"{dep['ecosistema']} {dep['paquete']}=={dep['version']}{nota_pin} afectado por {cve_principal}"
                        f"{f' (CVSS {score:.1f})' if score is not None else ''}: {resumen_corto}.{sugerencia}"
                    ),
                }
            )

    bloqueantes = [h for h in hallazgos_g2 if h["severidad"] in ("CRITICAL", "HIGH")]
    return {
        "aprobado": len(bloqueantes) == 0,
        "estado": "auditado_osv",
        "proveedor": "google_osv_dev",
        "costo_usd": 0.0,
        "paquetes_analizados": len(dependencias),
        "total_vulnerabilidades": len(vulnerabilidades),
        "bloqueantes": len(bloqueantes),
        "vulnerabilidades": vulnerabilidades,
        "hallazgos_g2_sec": hallazgos_g2,
    }


# --- Servidor MCP `stdio` JSON-RPC 2.0 ligero de solo lectura para P1 / P3 ---

_MCP_TOOLS_OSV = [
    {
        "name": "osv_audit_dependencies",
        "description": "Audita manifiestos de dependencias (requirements.txt, package.json, lockfiles, go.mod, Cargo.toml) contra Google OSV.dev ($0, solo lectura).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "archivos": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "ruta": {"type": "string"},
                            "contenido": {"type": "string"},
                        },
                        "required": ["ruta", "contenido"],
                    },
                }
            },
            "required": ["archivos"],
        },
    },
    {
        "name": "osv_get_vulnerability",
        "description": "Consulta el detalle oficial CVE / GHSA / PYSEC en Google OSV.dev por identificador.",
        "inputSchema": {
            "type": "object",
            "properties": {"vuln_id": {"type": "string"}},
            "required": ["vuln_id"],
        },
    },
]


def manejar_mensaje_mcp_osv(
    mensaje: dict,
    *,
    http_transport: Callable[[str, str, dict | None], dict] | None = None,
) -> dict | None:
    """Procesa un mensaje JSON-RPC 2.0 del protocolo MCP para `or27-osv-sca`."""
    from . import perfiles_mcp

    metodo = str(mensaje.get("method") or "")
    msg_id = mensaje.get("id")
    params = mensaje.get("params") if isinstance(mensaje.get("params"), dict) else {}

    if metodo.startswith("notifications/"):
        return None
    if metodo == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": str(params.get("protocolVersion") or "2024-11-05"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "or27-osv-sca", "version": "4.6.0"},
            },
        }
    if metodo == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if metodo == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": _MCP_TOOLS_OSV}}
    if metodo == "tools/call":
        nombre_tool = str(params.get("name") or "")
        args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        try:
            if nombre_tool == "osv_audit_dependencies":
                archivos = args.get("archivos") if isinstance(args.get("archivos"), list) else []
                rep = auditar_dependencias_osv(archivos, http_transport=http_transport, permitir_degradacion_offline=False)
                blindado = perfiles_mcp.blindar_respuesta_conector_externo(
                    json.dumps(rep, ensure_ascii=False), conector="google_osv_dev"
                )
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {"content": [{"type": "text", "text": blindado["sobre_seguro"]}], "isError": False},
                }
            if nombre_tool == "osv_get_vulnerability":
                vid = str(args.get("vuln_id") or "").strip()
                url_v = validar_url_osv_segura(f"{URL_OSV_VULN_PREFIX}{urllib.parse.quote(vid, safe='')}")
                datos = http_transport("GET", url_v, None) if http_transport else _hidratar_vuln_cacheada(vid)
                sev, score = clasificar_severidad_osv(datos if isinstance(datos, dict) else {})
                resumen = {
                    "id": datos.get("id", vid),
                    "aliases": datos.get("aliases", []),
                    "severidad": sev,
                    "cvss_score": score,
                    "summary": str(datos.get("summary") or "")[:500],
                    "details": str(datos.get("details") or "")[:2000],
                }
                blindado = perfiles_mcp.blindar_respuesta_conector_externo(
                    json.dumps(resumen, ensure_ascii=False), conector="google_osv_dev"
                )
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {"content": [{"type": "text", "text": blindado["sobre_seguro"]}], "isError": False},
                }
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32601, "message": f"Herramienta desconocida: {nombre_tool}"},
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {"content": [{"type": "text", "text": f"Error OSV.dev: {exc}"}], "isError": True},
            }
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Método no soportado: {metodo}"}}


def servir_mcp_stdio() -> int:
    """Bucle MCP `stdio` (NDJSON JSON-RPC 2.0) para los 7 CLIs de código."""
    for linea in sys.stdin:
        texto = linea.strip()
        if not texto:
            continue
        try:
            msg = json.loads(texto)
        except ValueError:
            continue
        resp = manejar_mensaje_mcp_osv(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    if "--mcp-stdio" in sys.argv:
        raise SystemExit(servir_mcp_stdio())
