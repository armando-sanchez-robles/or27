"""Medición de procesos sin dependencias, con pico de working set en Windows."""
import ctypes
import os
import subprocess
import threading
import time


def working_set(pid):
    if os.name != "nt":
        return 0
    class Contadores(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("fallos", ctypes.c_ulong),
                    ("pico", ctypes.c_size_t), ("actual", ctypes.c_size_t),
                    ("resto", ctypes.c_size_t * 7)]
    abrir = ctypes.windll.kernel32.OpenProcess
    abrir.restype = ctypes.c_void_p
    abrir.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    proceso = abrir(0x1000, False, pid)
    if not proceso:
        return 0
    try:
        datos = Contadores()
        datos.cb = ctypes.sizeof(Contadores)
        consultar = ctypes.windll.psapi.GetProcessMemoryInfo
        consultar.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
        if consultar(proceso, ctypes.byref(datos), datos.cb):
            return datos.pico
        return 0
    finally:
        ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(proceso))


def medir_proceso(comando, entrada=None, timeout=120, cwd=None, env=None):
    inicio = time.monotonic()
    proc = subprocess.Popen(comando, cwd=cwd, env=env, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    pico = 0
    salida, error = bytearray(), bytearray()
    lectores = [threading.Thread(target=lambda canal, destino: destino.extend(canal.read()),
                                args=(proc.stdout, salida), daemon=True),
                threading.Thread(target=lambda canal, destino: destino.extend(canal.read()),
                                args=(proc.stderr, error), daemon=True)]
    for lector in lectores:
        lector.start()
    try:
        if entrada is not None:
            proc.stdin.write(entrada)
            proc.stdin.close()
        time.sleep(.5)
        while proc.poll() is None:
            pico = max(pico, working_set(proc.pid))
            if time.monotonic() - inicio > timeout:
                proc.kill()
                raise TimeoutError(f"El proceso superó {timeout} segundos")
            time.sleep(.5)
        pico = max(pico, working_set(proc.pid))
        for lector in lectores:
            lector.join(timeout=5)
    finally:
        if proc.poll() is None:
            proc.kill()
        for canal in (proc.stdin, proc.stdout, proc.stderr):
            if canal:
                canal.close()
    return {"codigo": proc.returncode, "salida": salida.decode("utf-8", "replace"),
            "error": error.decode("utf-8", "replace"), "pico_mib": round(pico / 1024 / 1024, 2),
            "duracion": round(time.monotonic() - inicio, 3)}
