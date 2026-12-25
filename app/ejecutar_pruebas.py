"""Ejecutor unificado de todas las suites de verificación offline de OR27."""
import subprocess
import sys
import time

SUITES = (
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
    ("evaluacion.verificar_azure", [sys.executable, "-X", "utf8", "-B", "-m", "evaluacion.verificar_azure"]),
)


def main() -> int:
    fallos = []
    inicio_total = time.monotonic()
    for nombre, cmd in SUITES:
        inicio = time.monotonic()
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
            rc, out, err = res.returncode, res.stdout, res.stderr
        except subprocess.TimeoutExpired as exc:
            rc = 124
            out = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
            err = "TIMEOUT tras 240s"
        dt = time.monotonic() - inicio
        estado = "OK" if rc == 0 else "FALLO"
        print(f"[{estado:5}] {nombre:<34} ({dt:5.2f}s)", flush=True)
        if rc != 0:
            fallos.append((nombre, out[-1500:], err[-1500:]))
    total = time.monotonic() - inicio_total
    print(f"\nResumen: {len(SUITES) - len(fallos)}/{len(SUITES)} suites en verde ({total:.2f}s).")
    for nombre, out, err in fallos:
        print(f"\n--- FALLO: {nombre} ---\n{err}\n{out}")
    return 1 if fallos else 0


if __name__ == "__main__":
    raise SystemExit(main())
