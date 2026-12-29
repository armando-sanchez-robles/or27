"""Ejecutor unificado de todas las suites de verificación de OR27 (paralelo aislado + conteo real de tests y skipped)."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

SUITES_OFFLINE: tuple[tuple[str, list[str]], ...] = (
    ("inventario/comprobar.py", [sys.executable, "-X", "utf8", "-B", "inventario/comprobar.py"]),
    ("app.verificar", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar"]),
    ("app.verificar_v3", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_v3"]),
    ("app.verificar_v4", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_v4"]),
    ("app.verificar_audio", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_audio"]),
    ("app.verificar_memoria", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_memoria"]),
    ("app.verificar_arne", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_arne"]),
    ("app.verificar_azure", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_azure"]),
    ("app.verificar_ejecucion_contratos", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_ejecucion_contratos"]),
    ("app.verificar_runner", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_runner"]),
    ("app.verificar_resolver", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_resolver"]),
    ("app.verificar_build", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_build"]),
    ("app.verificar_evidencias", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_evidencias"]),
    ("app.verificar_fase2", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_fase2"]),
    ("app.verificar_fase3", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_fase3"]),
    ("app.verificar_fase4", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_fase4"]),
    ("app.verificar_fase5", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_fase5"]),
    ("app.verificar_preview", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_preview"]),
    ("app.verificar_finops", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_finops"]),
    ("app.verificar_gobierno_claves", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_gobierno_claves"]),
    ("app.verificar_resiliencia", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_resiliencia"]),
    ("app.verificar_seguridad_llm", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_seguridad_llm"]),
    ("app.verificar_sre_compliance", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_sre_compliance"]),
    ("app.verificar_federacion_frontera", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_federacion_frontera"]),
    ("app.verificar_kaggle", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_kaggle"]),
    ("app.verificar_fase1_cero_cuenta", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_fase1_cero_cuenta"]),
    ("app.verificar_modal", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_modal"]),
    ("app.verificar_neon", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_neon"]),
    ("app.verificar_upstash", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_upstash"]),
    ("app.verificar_deepgram", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_deepgram"]),
    ("app.verificar_wolfram", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_wolfram"]),
    ("app.verificar_groq", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_groq"]),
    ("app.verificar_cerebras", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_cerebras"]),
    ("app.verificar_tavily", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_tavily"]),
    ("app.verificar_cohere", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_cohere"]),
    ("app.verificar_fred", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_fred"]),
    ("app.verificar_tiingo", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_tiingo"]),
    ("app.verificar_nvidia_nim", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_nvidia_nim"]),
    ("app.verificar_e2b", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_e2b"]),
    ("app.verificar_coherencia_flujo", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_coherencia_flujo"]),
    ("app.verificar_mcp_servidor", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_mcp_servidor"]),
    ("app.verificar_empresas_gemelas", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_empresas_gemelas"]),
    ("app.verificar_iteracion_8", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_iteracion_8"]),
    ("app.verificar_empresa_corporativa", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_empresa_corporativa"]),
    ("app.verificar_empresa_foresight", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_empresa_foresight"]),
    ("app.verificar_lyria", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_lyria"]),
    ("app.verificar_physical_ai_axion", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_physical_ai_axion"]),
    ("app.verificar_alineacion_entropica", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_alineacion_entropica"]),
    ("app.verificar_stanford_pm_empresa2", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_stanford_pm_empresa2"]),
    ("app.verificar_empresa1_universal_editorial", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_empresa1_universal_editorial"]),
    ("app.verificar_lidr_ai_engineer_empresa2", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_lidr_ai_engineer_empresa2"]),
    ("app.verificar_blender_estudio", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_blender_estudio"]),
    ("app.verificar_memoria_episodica_funes", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_memoria_episodica_funes"]),
    ("app.verificar_iteracion_14", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_iteracion_14"]),
    ("app.verificar_iteracion_15_adversaria", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_iteracion_15_adversaria"]),
    ("app.verificar_iteracion_16_rutas", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_iteracion_16_rutas"]),
    ("app.verificar_iteracion_16_almacen", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_iteracion_16_almacen"]),
    ("app.verificar_iteracion_16_finops", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_iteracion_16_finops"]),
    ("app.verificar_iteracion_16_runner", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_iteracion_16_runner"]),
    ("evaluacion.verificar_azure", [sys.executable, "-X", "utf8", "-B", "-m", "evaluacion.verificar_azure"]),
    # Suite #61 (I16-6.1/6.2): banco, oráculos medidos contra el corpus y métricas de corrida. Antes no corría en CI.
    ("evaluacion.comprobar", [sys.executable, "-X", "utf8", "-B", "-m", "evaluacion.comprobar"]),
)

# Alias retrocompatible para consumidores externos e introspección
SUITES = SUITES_OFFLINE

SUITES_INTEGRACION: tuple[tuple[str, list[str]], ...] = (
    ("app.verificar_integracion_viva", [sys.executable, "-X", "utf8", "-B", "-m", "app.verificar_integracion_viva"]),
)

# Mínimo de tests que cada suite debe ejecutar (I16-6.4). Una suite sin entrada usa
# `MINIMO_TESTS_POR_DEFECTO`. Los pisos declarados son el conteo observado al
# registrarlos: añadir pruebas no obliga a tocarlos; bajarlos es una decisión
# explícita que queda en el diff. Va aparte de `SUITES_OFFLINE` para que esa
# tupla siga siendo (nombre, comando) y coincida con `pyproject.toml`.
MINIMO_TESTS_POR_DEFECTO = 1
MINIMO_TESTS_POR_SUITE: dict[str, int] = {
    "app.verificar": 14,
    "app.verificar_v3": 13,
    "app.verificar_v4": 11,
    "app.verificar_azure": 34,
    "app.verificar_runner": 18,
    "app.verificar_fase2": 7,
    "app.verificar_fase3": 6,
    "app.verificar_finops": 8,
    "app.verificar_gobierno_claves": 4,
    "app.verificar_sre_compliance": 3,
    "app.verificar_kaggle": 10,
    "app.verificar_neon": 10,
    "app.verificar_coherencia_flujo": 8,
    "app.verificar_mcp_servidor": 10,
    "app.verificar_empresas_gemelas": 8,
    "app.verificar_iteracion_8": 11,
    "app.verificar_blender_estudio": 5,
    "app.verificar_iteracion_14": 14,
    "app.verificar_iteracion_15_adversaria": 13,
    "app.verificar_iteracion_16_rutas": 86,
    "app.verificar_iteracion_16_almacen": 25,
    "app.verificar_iteracion_16_finops": 13,
    "app.verificar_iteracion_16_runner": 21,
    "evaluacion.comprobar": 18,
    "evaluacion.verificar_azure": 6,
}

# Máximo de tests omitidos que se tolera por suite en el perfil offline. Por
# defecto ninguno: toda omisión esperada se declara aquí con su motivo.
MAX_OMITIDOS_POR_DEFECTO = 0
OMISIONES_ESPERADAS: dict[str, int] = {
    "app.verificar_azure": 1,  # test_dpapi_cifra_y_recupera: DPAPI solo existe en Windows
    "app.verificar_blender_estudio": 1,  # test_04: render real, solo si el binario de Blender está instalado
}

_RE_RAN = re.compile(r"Ran\s+(\d+)\s+tests?\s+in\s+[\d.]+s")
_RE_SKIPPED = re.compile(r"skipped=(\d+)")
# Línea de resumen de unittest: "FAILED (failures=1, errors=2)", "OK (skipped=1)", "NO TESTS RAN (skipped=3)".
_RE_RESUMEN_UNITTEST = re.compile(r"^[ \t]*([A-Z][A-Z ]*?)[ \t]*\(([^()\n]*)\)[ \t]*$", re.MULTILINE)
_RE_CONTADOR_RESUMEN = re.compile(r"\b(failures|errors|unexpected successes)=(\d+)")

# Entorno de las suites offline: lista blanca (I16-6.4). Solo pasan las variables
# que el sistema operativo, Python y las herramientas locales (node, git, ffmpeg,
# CLIs instaladas en el perfil del usuario) necesitan para arrancar. Ninguna
# credencial del entorno de quien lanza la batería llega a una suite, tenga el
# nombre que tenga. Los nombres se comparan sin distinguir mayúsculas.
_VARS_ENTORNO_PERMITIDAS_OFFLINE = frozenset({
    # Windows
    "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "OS",
    "USERPROFILE", "USERNAME", "USERDOMAIN", "HOMEDRIVE", "HOMEPATH", "COMPUTERNAME",
    "LOCALAPPDATA", "APPDATA", "PROGRAMDATA", "ALLUSERSPROFILE", "PUBLIC",
    "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432",
    "COMMONPROGRAMFILES", "COMMONPROGRAMFILES(X86)", "COMMONPROGRAMW6432",
    "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "PROCESSOR_ARCHITEW6432",
    "PROCESSOR_IDENTIFIER", "PROCESSOR_LEVEL", "PROCESSOR_REVISION", "SESSIONNAME",
    # POSIX
    "HOME", "USER", "LOGNAME", "SHELL", "TERM", "LANG", "LANGUAGE", "TZ",
    "LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH", "PKG_CONFIG_PATH",
    "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_RUNTIME_DIR",
    "SSL_CERT_FILE", "SSL_CERT_DIR",
    # Comunes
    "PATH", "TEMP", "TMP", "TMPDIR", "NO_COLOR",
    # Python (incluye lo que fija actions/setup-python)
    "PYTHONPATH", "PYTHONHOME", "PYTHONUTF8", "PYTHONIOENCODING", "PYTHONHASHSEED",
    "PYTHONDONTWRITEBYTECODE", "PYTHONUNBUFFERED", "PYTHONWARNINGS", "PYTHONNOUSERSITE",
    "VIRTUAL_ENV", "CONDA_PREFIX", "PYTHONLOCATION", "PYTHON_ROOT_DIR", "PYTHON2_ROOT_DIR", "PYTHON3_ROOT_DIR",
    # Indicadores de CI sin valor secreto
    "CI", "GITHUB_ACTIONS", "RUNNER_OS", "RUNNER_ARCH",
})
_PREFIJOS_ENTORNO_PERMITIDOS_OFFLINE = ("LC_",)
# Variables OR27_* que una suite offline hereda de quien lanza la batería. El resto
# de OR27_* (autenticación, DSN, sincronización, llaves) no pasa; las que el runner
# necesita (OR27_DATA_DIR, OR27_CONFIG_OPERATIVA, OR27_DB_BACKEND…) las fija él mismo.
_VARS_OR27_HEREDABLES_OFFLINE = frozenset({
    "OR27_AUDIT_KEY_MODE",  # ci.yml: sin DPAPI en los runners se acepta la llave de auditoría en archivo
})
# Lista negra histórica: se conserva como segunda barrera por si alguien añade
# por error uno de estos nombres a las listas blancas de arriba.
_VARS_CREDENCIALES_PURGAR_OFFLINE = (
    "MISTRAL_API_KEY",
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "GROQ_API_KEY",
    "CEREBRAS_API_KEY",
    "COHERE_API_KEY",
    "CO_API_KEY",
    "TAVILY_API_KEY",
    "E2B_API_KEY",
    "WOLFRAM_APP_ID",
    "DEEPGRAM_API_KEY",
    "TIINGO_API_KEY",
    "FRED_API_KEY",
    "NVIDIA_API_KEY",
    "OR27_REQUIRE_AUTH",
    "OR27_ADMIN_TOKEN",
    "OR27_SQLITE_GCS_SYNC",
    "OR27_DATA_DIR",
    "OR27_SUBAGENTE_INTERNO",
    "OR27_ANTI_RECURSION_HMAC",
)


def _variable_permitida_offline(nombre: str) -> bool:
    clave = nombre.upper()
    if clave in _VARS_CREDENCIALES_PURGAR_OFFLINE:
        return False
    if clave in _VARS_ENTORNO_PERMITIDAS_OFFLINE or clave in _VARS_OR27_HEREDABLES_OFFLINE:
        return True
    return clave.startswith(_PREFIJOS_ENTORNO_PERMITIDOS_OFFLINE)


def _fallos_declarados_en_salida(stdout: str, stderr: str) -> str:
    """Devuelve la línea de resumen de unittest que declara un fallo, o "" si no hay ninguna.

    Una suite puede terminar con código 0 habiendo fallado (por ejemplo con
    `unittest.main(exit=False)`): lo que cuenta es lo que el propio unittest
    resume, "FAILED (...)" o contadores `failures=`/`errors=` mayores que cero.
    """
    for m in _RE_RESUMEN_UNITTEST.finditer(f"{stderr}\n{stdout}"):
        palabra = m.group(1).strip()
        if palabra == "FAILED":
            return m.group(0).strip()
        if palabra in ("OK", "NO TESTS RAN") and any(int(n) > 0 for _, n in _RE_CONTADOR_RESUMEN.findall(m.group(2))):
            return m.group(0).strip()
    return ""


def _extraer_conteos(stdout: str, stderr: str, rc: int) -> tuple[int, int, bool]:
    combinado = f"{stderr}\n{stdout}"
    m_ran = _RE_RAN.findall(combinado)
    if m_ran:
        ejecutados = sum(int(x) for x in m_ran)
        tiene_ran = True
    else:
        ejecutados = 0
        tiene_ran = False
    m_skip = _RE_SKIPPED.findall(combinado)
    omitidos = sum(int(x) for x in m_skip) if m_skip else 0
    return ejecutados, omitidos, tiene_ran


def _higienizar_entorno_offline(base_env: dict[str, str], sub_tmp: Path, cli_cache_path: str = "") -> dict[str, str]:
    """ Construye un entorno determinista y hermético para suites offline (E12)."""
    env = {k: v for k, v in base_env.items() if _variable_permitida_offline(k)}
    # Cada suite recibe su propio directorio de datos: ninguna escribe en la
    # carpeta de datos del repositorio ni en la de operación.
    env["OR27_DATA_DIR"] = str(sub_tmp / "datos")
    # La configuración operativa de esta máquina (qué base es la vigente) no entra en las suites: varias
    # quitan OR27_DB_BACKEND para probar el valor por defecto y leerían la instalación real.
    env["OR27_CONFIG_OPERATIVA"] = str(sub_tmp / "operacion.json")
    env["OR27_DB_BACKEND"] = "sqlite"
    env["OR27_DISABLE_PREVIEW_LISTENER"] = "1"
    env["TEMP"] = str(sub_tmp)
    env["TMP"] = str(sub_tmp)
    env["TMPDIR"] = str(sub_tmp)
    if cli_cache_path:
        env["OR27_CLI_PROBE_CACHE"] = cli_cache_path
    return env


def _precalentar_cache_clis(raiz_tmp: Path) -> str:
    """Sondea los binarios CLI locales una sola vez para evitar N×7 subprocesos `--version` en suites paralelas."""
    try:
        from . import proveedores

        mapa: dict[str, list[str]] = {}
        for r in proveedores.RUTAS.values():
            mapa[f"{r.cli}@{r.version}"] = list(r.binario)
        ruta = raiz_tmp / "cli_probe_cache.json"
        ruta.write_text(json.dumps(mapa, ensure_ascii=False), encoding="utf-8")
        return str(ruta)
    except Exception:
        return ""


def _ejecutar_una_suite(
    idx: int,
    nombre: str,
    cmd: list[str],
    raiz_tmp: Path,
    timeout_s: int,
    cli_cache_path: str = "",
    perfil: str = "offline",
    minimo_tests: int | None = None,
    max_omitidos: int | None = None,
) -> dict:
    if minimo_tests is None:
        minimo_tests = MINIMO_TESTS_POR_SUITE.get(nombre, MINIMO_TESTS_POR_DEFECTO)
    if max_omitidos is None:
        max_omitidos = OMISIONES_ESPERADAS.get(nombre, MAX_OMITIDOS_POR_DEFECTO)
    sub_tmp = raiz_tmp / f"s_{idx:03d}"
    sub_tmp.mkdir(parents=True, exist_ok=True)
    if perfil == "offline":
        env = _higienizar_entorno_offline(os.environ, sub_tmp, cli_cache_path)
    else:
        env = dict(os.environ)
        env["TEMP"] = str(sub_tmp)
        env["TMP"] = str(sub_tmp)
        env["TMPDIR"] = str(sub_tmp)
        if cli_cache_path:
            env["OR27_CLI_PROBE_CACHE"] = cli_cache_path
    inicio = time.monotonic()
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            env=env,
        )
        rc, out, err = res.returncode, res.stdout, res.stderr
    except subprocess.TimeoutExpired as exc:
        rc = 124
        out = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        err = f"TIMEOUT tras {timeout_s}s"
    dt = time.monotonic() - inicio
    ejecutados, omitidos, tiene_ran = _extraer_conteos(out, err, rc)
    es_unittest = "-m" in cmd
    if rc == 0:
        if es_unittest and (not tiene_ran or ejecutados < 1):
            rc = 2
            err = f"{err}\nFAIL_CLOSED_RUNNER: La suite unittest {nombre!r} no reportó 'Ran N tests' con N >= 1."
        elif not es_unittest and ejecutados == 0:
            ejecutados = 1
        resumen_fallo = _fallos_declarados_en_salida(out, err)
        if rc == 0 and resumen_fallo:
            rc = 4
            err = f"{err}\nFAIL_CLOSED_RUNNER: La suite {nombre!r} salió con código 0 pero su salida declara fallos: {resumen_fallo!r}."
        if rc == 0 and ejecutados < max(1, int(minimo_tests)):
            rc = 2
            err = f"{err}\nFAIL_CLOSED_RUNNER: La suite {nombre!r} ejecutó {ejecutados} tests; su mínimo declarado es {minimo_tests}."
        if rc == 0 and perfil == "offline" and ejecutados > 0 and omitidos >= ejecutados:
            rc = 3
            err = f"{err}\nFAIL_CLOSED_RUNNER: La suite offline {nombre!r} omitió el 100% de sus pruebas ({omitidos}/{ejecutados})."
        if rc == 0 and perfil == "offline" and omitidos > max(0, int(max_omitidos)):
            rc = 3
            err = (
                f"{err}\nFAIL_CLOSED_RUNNER: La suite offline {nombre!r} omitió {omitidos} de {ejecutados} pruebas; "
                f"el máximo declarado es {max_omitidos} (ver OMISIONES_ESPERADAS)."
            )
    return {
        "idx": idx,
        "nombre": nombre,
        "rc": rc,
        "dt": dt,
        "tests": ejecutados,
        "skipped": omitidos,
        "out": out,
        "err": err,
    }


def _workers_por_defecto() -> int:
    raw = os.environ.get("OR27_TEST_WORKERS", "4").strip()
    try:
        val = int(raw)
    except ValueError:
        val = 4
    return max(1, min(val, 12))


def seleccionar_suites(perfil: str, filtro: str = "") -> list[tuple[str, list[str]]]:
    base: list[tuple[str, list[str]]] = []
    if perfil in ("offline", "todos"):
        base.extend(SUITES_OFFLINE)
    if perfil in ("integracion", "todos"):
        for nombre, cmd in SUITES_INTEGRACION:
            mod_rel = nombre.replace(".", "/") + ".py"
            if Path(mod_rel).exists() or perfil == "integracion":
                base.append((nombre, cmd))
    if filtro:
        needle = filtro.lower()
        base = [(n, c) for n, c in base if needle in n.lower()]
    return base


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ejecutor unificado de suites de verificación OR27.")
    parser.add_argument(
        "--perfil",
        choices=("offline", "integracion", "todos"),
        default="offline",
        help="Perfil de verificación a ejecutar (default: offline).",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=_workers_por_defecto(),
        help="Número de suites en paralelo con directorios temporales aislados.",
    )
    parser.add_argument(
        "--secuencial",
        action="store_true",
        help="Fuerza ejecución secuencial (workers=1).",
    )
    parser.add_argument(
        "--filtro",
        default="",
        help="Ejecuta únicamente las suites cuyo nombre contenga esta subcadena.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=360,
        help="Timeout máximo por suite en segundos (default: 360).",
    )
    parser.add_argument(
        "--timeout-global",
        type=int,
        default=1800,
        help="Timeout global máximo para toda la corrida en segundos (default: 1800).",
    )
    args = parser.parse_args(argv)
    workers = 1 if args.secuencial else max(1, min(args.workers, 12))
    suites = seleccionar_suites(args.perfil, args.filtro)
    if not suites:
        print(f"No se encontraron suites para perfil={args.perfil!r} filtro={args.filtro!r}.", flush=True)
        return 1

    resultados: list[dict] = []
    inicio_total = time.monotonic()
    plazo_global = max(30, int(args.timeout_global))
    with tempfile.TemporaryDirectory(prefix="or27_runner_") as master_tmp:
        raiz_tmp = Path(master_tmp).resolve()
        cli_cache = _precalentar_cache_clis(raiz_tmp)
        if workers == 1:
            for idx, (nombre, cmd) in enumerate(suites):
                restante_g = max(5, int(plazo_global - (time.monotonic() - inicio_total)))
                r = _ejecutar_una_suite(idx, nombre, cmd, raiz_tmp, min(args.timeout, restante_g), cli_cache, args.perfil)
                resultados.append(r)
                estado = "OK" if r["rc"] == 0 else "FALLO"
                nota_skip = f", {r['skipped']} skipped" if r["skipped"] else ""
                print(
                    f"[{estado:5}] {r['nombre']:<42} ({r['tests']:>3} tests{nota_skip}, {r['dt']:5.2f}s)",
                    flush=True,
                )
        else:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futuros = {
                    pool.submit(_ejecutar_una_suite, idx, nombre, cmd, raiz_tmp, args.timeout, cli_cache, args.perfil): idx
                    for idx, (nombre, cmd) in enumerate(suites)
                }
                for fut in as_completed(futuros):
                    r = fut.result()
                    resultados.append(r)
                    estado = "OK" if r["rc"] == 0 else "FALLO"
                    nota_skip = f", {r['skipped']} skipped" if r["skipped"] else ""
                    print(
                        f"[{estado:5}] {r['nombre']:<42} ({r['tests']:>3} tests{nota_skip}, {r['dt']:5.2f}s)",
                        flush=True,
                    )
                    if (time.monotonic() - inicio_total) > plazo_global:
                        for f_pend in futuros:
                            f_pend.cancel()
                        break

    resultados.sort(key=lambda x: x["idx"])
    if len(resultados) < len(suites):
        print(f"\nTIMEOUT GLOBAL excedido ({plazo_global}s): completadas {len(resultados)}/{len(suites)} suites.", flush=True)
        return 1
    fallos = [r for r in resultados if r["rc"] != 0]
    total_tests = sum(r["tests"] for r in resultados)
    total_skipped = sum(r["skipped"] for r in resultados)
    total_dt = time.monotonic() - inicio_total
    print(
        f"\nResumen ({args.perfil}): {len(suites) - len(fallos)}/{len(suites)} suites en verde | "
        f"{total_tests} tests ejecutados | {total_skipped} skipped | {total_dt:.2f}s (workers={workers}).",
        flush=True,
    )
    for r in fallos:
        print(f"\n--- FALLO: {r['nombre']} (rc={r['rc']}) ---\n{r['err'][-1500:]}\n{r['out'][-1500:]}", flush=True)
    return 1 if fallos else 0


if __name__ == "__main__":
    raise SystemExit(main())
