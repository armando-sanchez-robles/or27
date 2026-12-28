"""Supervisor aislado dentro de Cloud Run Jobs para el runner políglota de OR27 (UID 65534, sin IAM)."""
import ctypes
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile

sys.path.insert(0, "/opt/or27")
from app import artefactos, ejecucion_contratos as contratos  # noqa: E402

UID_NOBODY = 65534
GID_NOBODY = 65534
PR_SET_NO_NEW_PRIVS = 38
CLONE_NEWNET = 0x40000000
READINESS_SEGUNDOS = 8


def _opener_directo():
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _descargar_input(url: str, sha256_esperado: str, destino: Path) -> None:
    with _opener_directo().open(url, timeout=90) as resp:
        datos = resp.read(artefactos.CUOTAS_ARTEFACTOS["max_bytes_input"] + 1)
    if len(datos) > artefactos.CUOTAS_ARTEFACTOS["max_bytes_input"]:
        raise ValueError("El paquete de entrada excede la cuota máxima.")
    real = hashlib.sha256(datos).hexdigest()
    if sha256_esperado and real != sha256_esperado:
        raise ValueError(f"SHA-256 de entrada no coincide: {real} != {sha256_esperado}")
    destino.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(datos)) as zf:
        for info in zf.infolist():
            p = PurePosixPath(info.filename)
            if p.is_absolute() or ".." in p.parts or info.is_dir():
                continue
            target = destino.joinpath(*p.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(zf.read(info))
            target.chmod(0o444)


def _subir_put(url: str, datos: bytes, content_type: str = "application/zip") -> None:
    req = urllib.request.Request(url, data=datos, method="PUT", headers={"Content-Type": content_type})
    with _opener_directo().open(req, timeout=120) as resp:
        if resp.status not in (200, 201):
            raise RuntimeError(f"Error HTTP {resp.status} al subir artefactos a GCS.")


def _activar_loopback_netns() -> None:
    """Levanta la interfaz `lo` (127.0.0.1) dentro del nuevo namespace `CLONE_NEWNET` antes de soltar root."""
    if os.name == "nt":
        return
    try:
        import fcntl
        import struct

        SIOCSIFFLAGS = 0x8914
        SIOCGIFFLAGS = 0x8913
        IFF_UP = 0x1
        IFF_RUNNING = 0x40
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock_lo:
            ifreq = struct.pack("16sH14s", b"lo", 0, b"")
            res = fcntl.ioctl(sock_lo.fileno(), SIOCGIFFLAGS, ifreq)
            flags = struct.unpack("16sH14s", res)[1]
            ifreq_up = struct.pack("16sH14s", b"lo", flags | IFF_UP | IFF_RUNNING, b"")
            fcntl.ioctl(sock_lo.fileno(), SIOCSIFFLAGS, ifreq_up)
    except Exception:
        pass


def _aislar_namespace_red_proceso_actual(*, exigir: bool = False) -> bool:
    """Aplica `unshare(CLONE_NEWNET)` + activación de `lo` en Linux (I15-1.3)."""
    if os.name == "nt" or os.geteuid() != 0:
        return False
    try:
        libc_net = ctypes.CDLL("libc.so.6", use_errno=True)
        rc_unshare = libc_net.unshare(CLONE_NEWNET)
        if rc_unshare != 0:
            if exigir:
                err_n = ctypes.get_errno()
                raise PermissionError(f"Kernel rechazó unshare(CLONE_NEWNET) (errno={err_n}).")
            return False
        _activar_loopback_netns()
        return True
    except PermissionError:
        raise
    except Exception as exc:
        if exigir:
            raise PermissionError(f"No se pudo aislar el namespace de red CLONE_NEWNET: {exc}") from exc
        return False


def _reducir_privilegios(*, aislar_red_kernel: bool = False):
    """Prepara el proceso hijo. Con `aislar_red_kernel`, falla cerrado (I16-2.3): si el kernel no concede un
    namespace de red vacío, el código no llega a ejecutarse. Medido el 28-dic-2026 en Cloud Run gen2: `unshare`
    está permitido como root y deja el proceso sin salida de red."""
    if os.name == "nt":
        return None  # el runner solo se despliega en Linux; en Windows únicamente corren pruebas locales
    if os.geteuid() != 0:
        if not aislar_red_kernel:
            return None

        def _sin_privilegio():
            raise PermissionError("Sin privilegio para crear el namespace de red: no se ejecuta código sin aislamiento.")

        return _sin_privilegio

    def _preexec():
        if aislar_red_kernel:
            _aislar_namespace_red_proceso_actual(exigir=True)
        os.setgroups([])
        os.setgid(GID_NOBODY)
        os.setuid(UID_NOBODY)
        try:
            libc = ctypes.CDLL("libc.so.6")
            libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0)
        except Exception:
            pass

    return _preexec


def _instalar_guarda_sin_red_subproceso(env_destino: dict) -> None:
    """Instala guardas de socket solo-loopback en Python (`sitecustomize.py`) y Node (`--require`) cuando `OR27_NETWORK_DISABLED=1` (U-7.7)."""
    guard_dir = Path("/tmp/_or27_netguard")
    guard_dir.mkdir(parents=True, exist_ok=True)
    py_guard = guard_dir / "sitecustomize.py"
    py_guard.write_text(
        "import socket as _s\n"
        "_orig_connect = _s.socket.connect\n"
        "_orig_connect_ex = _s.socket.connect_ex\n"
        "def _es_loopback(addr):\n"
        "    if not isinstance(addr, tuple) or not addr:\n"
        "        return True\n"
        "    h = str(addr[0] or '').strip().lower()\n"
        "    return h in ('127.0.0.1', 'localhost', '::1', '0.0.0.0') or h.startswith('127.')\n"
        "def _chk_connect(self, addr):\n"
        "    if not _es_loopback(addr):\n"
        "        raise PermissionError(f'Egress de red externa deshabilitado en or27-polyglot-runner: {addr!r}')\n"
        "    return _orig_connect(self, addr)\n"
        "def _chk_connect_ex(self, addr):\n"
        "    if not _es_loopback(addr):\n"
        "        raise PermissionError(f'Egress de red externa deshabilitado en or27-polyglot-runner: {addr!r}')\n"
        "    return _orig_connect_ex(self, addr)\n"
        "_s.socket.connect = _chk_connect\n"
        "_s.socket.connect_ex = _chk_connect_ex\n",
        encoding="utf-8",
    )
    js_guard = guard_dir / "netguard.cjs"
    js_guard.write_text(
        "'use strict';\n"
        "const net = require('node:net');\n"
        "const origConnect = net.Socket.prototype.connect;\n"
        "net.Socket.prototype.connect = function(...args) {\n"
        "  const opt = (typeof args[0] === 'object' && args[0] !== null) ? args[0] : { host: typeof args[1] === 'string' ? args[1] : '127.0.0.1' };\n"
        "  const h = String(opt.host || '127.0.0.1').trim().toLowerCase();\n"
        "  if (h && !['127.0.0.1', 'localhost', '::1'].includes(h) && !h.startsWith('127.')) {\n"
        "    throw new Error('Egress de red externa deshabilitado en or27-polyglot-runner: ' + h);\n"
        "  }\n"
        "  return origConnect.apply(this, args);\n"
        "};\n",
        encoding="utf-8",
    )
    if os.name != "nt" and os.geteuid() == 0:
        os.chown(guard_dir, 0, 0)
        guard_dir.chmod(0o755)
        for f_g in (py_guard, js_guard):
            os.chown(f_g, 0, 0)
            f_g.chmod(0o644)
    prev_py = env_destino.get("PYTHONPATH", "")
    env_destino["PYTHONPATH"] = f"{guard_dir}:{prev_py}" if prev_py else str(guard_dir)
    prev_node = env_destino.get("NODE_OPTIONS", "")
    env_destino["NODE_OPTIONS"] = f"--require={js_guard} {prev_node}".strip()


def _ruta_segura_workspace(workspace: Path, relativa: str) -> Path:
    base = workspace.resolve()
    destino = (base / relativa).resolve()
    if not destino.is_relative_to(base):
        raise ValueError(f"Entrypoint fuera de /workspace: {relativa!r}")
    return destino


def _construir_comando(spec: dict, workspace: Path, salida_meta: Path) -> list[str]:
    cmd_id = spec["comando_id"]
    patron = spec.get("patron_pruebas", "test*.py")
    entrada = spec.get("entrypoint", "")
    py_tools = "/opt/or27-tools/bin/python" if Path("/opt/or27-tools/bin/python").is_file() else sys.executable
    junit_path = salida_meta / "junit.xml"

    if cmd_id == "python_unittest":
        return [py_tools, "/opt/or27/runner/python/unittest_runner.py", str(workspace), patron, str(junit_path)]
    if cmd_id == "python_pytest":
        candidatas = [str(p) for p in sorted(workspace.rglob(patron)) if p.is_file()]
        return [py_tools, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--junitxml={junit_path}", *candidatas]
    if cmd_id == "python_script":
        objetivo = _ruta_segura_workspace(workspace, entrada or "programa.py")
        return [py_tools, "-B", "-X", "utf8", str(objetivo)]
    if cmd_id == "node_test":
        return ["node", "--test"]
    if cmd_id == "node_script":
        objetivo = _ruta_segura_workspace(workspace, entrada or "index.mjs")
        return ["node", str(objetivo)]
    if cmd_id == "tsx_script":
        objetivo = _ruta_segura_workspace(workspace, entrada or "index.ts")
        return ["tsx", str(objetivo)]
    if cmd_id == "sqlite_script":
        objetivo = _ruta_segura_workspace(workspace, entrada or "script.sql")
        nombre_db = PurePosixPath(spec.get("sqlite_db") or "resultado.sqlite").name
        db_out = Path("/output") / nombre_db
        return ["sqlite3", "-bail", str(db_out), f".read {objetivo.as_posix()}"]
    if cmd_id == "shell_pipeline":
        objetivo = _ruta_segura_workspace(workspace, entrada or "pipeline.sh")
        return ["/bin/sh", "-e", str(objetivo)]
    raise ValueError(f"Comando no permitido en catálogo cerrado: {cmd_id!r}")


def _puerto_libre() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _detener_proceso(proc) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            proc.terminate()
        else:
            os.killpg(proc.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError, OSError):
        proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        try:
            if os.name == "nt":
                proc.kill()
            else:
                os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            proc.kill()
        proc.wait()


def _comando_servidor_python(workspace: Path, entrada: Path, py_tools: str, puerto: int) -> list[str]:
    import ast as _ast

    texto = entrada.read_text(encoding="utf-8", errors="replace")
    tiene_main = "__main__" in texto or ".serve_forever(" in texto or "uvicorn.run(" in texto or "app.run(" in texto
    respeta_port_env = "PORT" in texto
    try:
        arbol = _ast.parse(texto)
        asignados: set[str] = set()
        for nodo in arbol.body:
            if isinstance(nodo, _ast.Assign):
                for t in nodo.targets:
                    if isinstance(t, _ast.Name):
                        asignados.add(t.id)
            elif isinstance(nodo, _ast.AnnAssign) and isinstance(nodo.target, _ast.Name):
                asignados.add(nodo.target.id)
        if "app" in asignados and (not tiene_main or not respeta_port_env):
            if "FastAPI" in texto or "Starlette" in texto:
                return [py_tools, "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", str(puerto)]
            if "Flask" in texto:
                return [py_tools, "-m", "flask", "--app", "app", "run", "--host", "127.0.0.1", "--port", str(puerto)]
    except SyntaxError:
        pass
    return [py_tools, "-B", str(entrada)]


def _iniciar_web(workspace: Path, env_base: dict, dir_meta: Path):
    entrada = _ruta_segura_workspace(workspace, "app.py")
    if not entrada.is_file():
        raise contratos.ErrorEjecucion("contrato_invalido", "El arranque web exige app.py en la raíz del proyecto.")
    puerto = _puerto_libre()
    tmp_dir = Path(tempfile.mkdtemp(prefix="or27-web-", dir="/tmp"))
    if os.name != "nt" and os.geteuid() == 0:
        os.chown(tmp_dir, UID_NOBODY, GID_NOBODY)
        tmp_dir.chmod(0o755)
    db_path = tmp_dir / "catalogo.sqlite3"
    base_url = f"http://127.0.0.1:{puerto}"
    env_web = dict(
        env_base,
        HOST="127.0.0.1",
        PORT=str(puerto),
        DB_PATH=str(db_path),
        DATABASE_URL=f"sqlite:///{db_path.as_posix()}",
        OR27_BASE_URL=base_url,
        OR27_DB_PATH=str(db_path),
        NO_PROXY="127.0.0.1,localhost",
        no_proxy="127.0.0.1,localhost",
        PYTHONUNBUFFERED="1",
    )
    py_tools = "/opt/or27-tools/bin/python" if Path("/opt/or27-tools/bin/python").is_file() else sys.executable
    cmd_srv = _comando_servidor_python(workspace, entrada, py_tools, puerto)
    srv_log_path = dir_meta / "servidor.log"
    proc = None
    try:
        with srv_log_path.open("w", encoding="utf-8") as srv_log:
            proc = subprocess.Popen(
                cmd_srv,
                cwd=workspace,
                env=env_web,
                stdin=subprocess.DEVNULL,
                stdout=srv_log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                preexec_fn=_reducir_privilegios(),
            )
        fin = time.monotonic() + READINESS_SEGUNDOS
        opener = _opener_directo()
        while True:
            rc = proc.poll()
            if rc is not None:
                raise contratos.ErrorEjecucion(
                    "pruebas_fallidas",
                    f"El servidor terminó con código {rc} antes de aceptar conexiones en {base_url}. Consulta servidor.log.",
                )
            try:
                with opener.open(base_url + "/", timeout=0.3):
                    break
            except urllib.error.HTTPError:
                break
            except (urllib.error.URLError, TimeoutError, OSError):
                if time.monotonic() >= fin:
                    raise contratos.ErrorEjecucion(
                        "pruebas_fallidas",
                        f"La API no respondió en {base_url} durante {READINESS_SEGUNDOS} segundos; app.py debe respetar HOST y PORT.",
                    )
                time.sleep(0.05)
    except Exception:
        _detener_proceso(proc)
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise
    return proc, tmp_dir, env_web, puerto


def _ejecutar_streaming(cmd: list[str], cwd: Path, env: dict, plazo: int, *, aislar_red_kernel: bool = False) -> tuple[int, str, bool]:
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            preexec_fn=_reducir_privilegios(aislar_red_kernel=aislar_red_kernel),
        )
    except subprocess.SubprocessError as exc:
        if aislar_red_kernel:
            raise contratos.ErrorEjecucion(
                "infraestructura",
                "INFRA_SIN_AISLAMIENTO: el runner no pudo aislar la red del proceso y no ejecutó el código.",
            ) from exc
        raise
    acumulado = bytearray()

    def _lector():
        assert proc.stdout is not None
        while True:
            linea = proc.stdout.readline()
            if not linea:
                break
            acumulado.extend(linea)
            if len(acumulado) > 131072:
                del acumulado[:-65536]
            sys.stdout.write(linea.decode("utf-8", "replace"))
            sys.stdout.flush()

    hilo = threading.Thread(target=_lector, daemon=True)
    hilo.start()
    timed_out = False
    try:
        rc = proc.wait(timeout=plazo)
    except subprocess.TimeoutExpired:
        timed_out = True
        _detener_proceso(proc)
        rc = 124
    hilo.join(timeout=3.0)
    return rc, bytes(acumulado[-65536:]).decode("utf-8", "replace"), timed_out


def main() -> int:
    inicio = time.monotonic()
    input_url = os.environ.pop("OR27_INPUT_URL", "")
    input_sha = os.environ.pop("OR27_INPUT_SHA256", "")
    output_put_url = os.environ.pop("OR27_OUTPUT_PUT_URL", "")
    spec = json.loads(os.environ.pop("OR27_RUNTIME_SPEC", "{}"))
    plazo = max(5, min(1800, int(spec.get("timeout_s", 300))))

    dir_input = Path("/input")
    dir_work = Path("/workspace")
    dir_out = Path("/output")
    dir_meta = Path("/meta")
    for carpeta in (dir_work, dir_out, dir_meta):
        carpeta.mkdir(parents=True, exist_ok=True)

    if input_url:
        _descargar_input(input_url, input_sha, dir_input)
        shutil.copytree(dir_input, dir_work, dirs_exist_ok=True)

    if os.name != "nt" and os.geteuid() == 0:
        for base in (dir_work, dir_out, dir_meta, Path("/tmp")):
            os.chown(base, UID_NOBODY, GID_NOBODY)
            base.chmod(0o755)
            for sub in base.rglob("*"):
                os.chown(sub, UID_NOBODY, GID_NOBODY)
                sub.chmod(0o755 if sub.is_dir() else 0o644)

    env_limpio = {
        "PATH": "/opt/or27-tools/bin:/usr/local/bin:/usr/bin:/bin",
        "HOME": "/tmp",
        "TMPDIR": "/tmp",
        "LANG": "C.UTF-8",
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "OR27_INPUT_DIR": str(dir_input),
        "OR27_OUTPUT_DIR": str(dir_out),
    }
    red_deshabilitada = (os.getenv("OR27_NETWORK_DISABLED") or "1").strip() != "0" and not bool(spec.get("permitir_red_externa"))
    if red_deshabilitada:
        _instalar_guarda_sin_red_subproceso(env_limpio)

    es_prueba = spec.get("comando_id") in ("python_unittest", "python_pytest", "node_test")
    patron = spec.get("patron_pruebas", "test*.py")
    arranque_web = bool(spec.get("arranque_web", False))
    servidor = None
    tmp_web = None
    puerto_web = None
    categoria_forzada = None
    error_arranque = ""

    print(f"[OR27-SANDBOX] Iniciando {spec.get('comando_id')} ({spec.get('runtime')})", flush=True)
    try:
        if spec.get("comando_id") in ("python_unittest", "python_pytest"):
            candidatas = [p for p in dir_work.rglob(patron) if p.is_file()]
            if not candidatas:
                categoria_forzada = "sin_pruebas"
                rc, salida_txt, timed_out = 0, "", False
            else:
                if arranque_web:
                    servidor, tmp_web, env_limpio, puerto_web = _iniciar_web(dir_work, env_limpio, dir_meta)
                cmd = _construir_comando(spec, dir_work, dir_meta)
                rc, salida_txt, timed_out = _ejecutar_streaming(
                    cmd,
                    dir_work,
                    env_limpio,
                    plazo,
                    aislar_red_kernel=red_deshabilitada and not arranque_web,
                )
        else:
            cmd = _construir_comando(spec, dir_work, dir_meta)
            rc, salida_txt, timed_out = _ejecutar_streaming(
                cmd,
                dir_work,
                env_limpio,
                plazo,
                aislar_red_kernel=red_deshabilitada,
            )
    except contratos.ErrorEjecucion as exc:
        categoria_forzada = exc.categoria
        error_arranque = str(exc)
        rc, salida_txt, timed_out = 1, error_arranque, False
    finally:
        _detener_proceso(servidor)
        if tmp_web is not None:
            shutil.rmtree(tmp_web, ignore_errors=True)

    inspecciones = []
    archivos_zip: dict[str, bytes] = {}
    for archivo_out in sorted(p for p in dir_out.rglob("*") if p.is_file()):
        rel = archivo_out.relative_to(dir_out).as_posix()
        raw = archivo_out.read_bytes()
        insp = artefactos.inspeccionar_artefacto(rel, raw, exigir_sin_placeholders=bool(spec.get("exigir_sin_placeholders", True)))
        inspecciones.append(insp)
        archivos_zip[f"output/{rel}"] = raw

    srv_log = dir_meta / "servidor.log"
    if srv_log.is_file():
        archivos_zip["servidor.log"] = srv_log.read_bytes()

    junit_file = dir_meta / "junit.xml"
    conteos = {"pruebas_descubiertas": 0, "pruebas_ejecutadas": 0, "pruebas_fallidas": 0, "errores": 0, "omitidas": 0}
    if junit_file.is_file():
        raw_junit = junit_file.read_bytes()
        archivos_zip["junit.xml"] = raw_junit
        try:
            conteos = contratos.analizar_junit(raw_junit)
        except Exception:
            pass

    artefactos_ok = all(i["valido"] for i in inspecciones)
    if categoria_forzada is not None:
        categoria = categoria_forzada
        ok = contratos.OK_CATEGORIA[categoria]
    elif timed_out:
        categoria = "timeout"
        ok = None
    elif es_prueba and junit_file.is_file():
        if conteos["pruebas_fallidas"] or conteos["errores"] or rc != 0:
            categoria, ok = "pruebas_fallidas", False
        elif conteos["pruebas_descubiertas"] < 1:
            categoria, ok = "sin_pruebas", None
        else:
            categoria, ok = ("exito", True) if artefactos_ok else ("pruebas_fallidas", False)
    elif es_prueba and spec.get("comando_id") == "node_test":
        ok = (rc == 0) and artefactos_ok
        categoria = "exito" if ok else "pruebas_fallidas"
    else:
        ok = (rc == 0) and artefactos_ok
        categoria = "exito" if ok else "pruebas_fallidas"

    errores_art = [f"{i['ruta']}: {'; '.join(i['errores'])}" for i in inspecciones if not i["valido"]]
    detalle_err = error_arranque or salida_txt
    if errores_art:
        detalle_err = (detalle_err + "\nArtefactos rechazados por G2: " + " | ".join(errores_art)).strip()

    resumen = {
        "ok": ok,
        "categoria": categoria,
        "exit_code": rc,
        "duracion_s": round(time.monotonic() - inicio, 3),
        "motor": f"GCP Cloud Run · {spec.get('runtime', 'polyglot')}",
        "comando_id": spec.get("comando_id"),
        "puerto": puerto_web,
        # Qué impidió la salida de red: el kernel (frontera) o solo la guarda dentro del proceso (defensa en profundidad)
        "aislamiento_red": (
            "red_permitida" if not red_deshabilitada
            else "guarda_proceso" if (arranque_web or os.name == "nt")
            else "kernel"
        ),
        "salida": salida_txt if ok else "",
        "error": "" if ok else (detalle_err or f"Falló con código {rc}."),
        **conteos,
        "artefactos": inspecciones,
    }
    archivos_zip["ejecucion.log"] = salida_txt.encode("utf-8")
    archivos_zip["pruebas.log"] = salida_txt.encode("utf-8")
    archivos_zip["artefactos_manifiesto.json"] = json.dumps(inspecciones, ensure_ascii=False, indent=2).encode("utf-8")
    archivos_zip["resultado.json"] = json.dumps(resumen, ensure_ascii=False, indent=2).encode("utf-8")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zout:
        for nombre, contenido in sorted(archivos_zip.items()):
            zout.writestr(nombre, contenido)
    if output_put_url:
        _subir_put(output_put_url, buf.getvalue())

    print(f"[OR27-SANDBOX] Finalizado categoria={categoria} rc={rc} artefactos={len(inspecciones)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
