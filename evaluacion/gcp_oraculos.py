"""Backend de oráculos externos aislados en Google Cloud Run Jobs (`or27-polyglot-runner`, UID 65534, 0 IAM)."""
from __future__ import annotations

from pathlib import Path
import time

from app import gcp_ejecucion, seguridad_gcp

ORACULOS = Path(__file__).resolve().parent / "oraculos"


class OraculosGCP:
    def _archivos(self, caso: dict, directorio: Path, turno: int) -> list[dict]:
        nombre_oraculo = str(caso.get("oraculo") or "").strip()
        if not nombre_oraculo or "/" in nombre_oraculo or "\\" in nombre_oraculo or not (ORACULOS / nombre_oraculo).is_file():
            raise ValueError(f"Oráculo inválido o inexistente: {nombre_oraculo!r}")
        if not 1 <= int(turno) <= 10:
            raise ValueError(f"Turno de oráculo fuera de rango: {turno!r}")

        archivos: list[dict] = []
        for origen, prefijo in (
            (directorio / "proyecto", "caso/proyecto"),
            (directorio / "entrega", "caso/entrega"),
            (ORACULOS, "oraculos"),
        ):
            if not origen.is_dir() or origen.is_symlink():
                raise ValueError(f"Falta el directorio de evaluación: {origen.name}")
            for ruta in sorted(origen.rglob("*")):
                if ruta.is_symlink():
                    raise ValueError("La evaluación contiene un enlace simbólico no admitido.")
                if ruta.is_file():
                    if origen == ORACULOS and (ruta.suffix.casefold() != ".py" or "__pycache__" in ruta.parts):
                        continue
                    archivos.append(
                        {
                            "ruta": f"{prefijo}/{ruta.relative_to(origen).as_posix()}",
                            "contenido": ruta.read_text(encoding="utf-8"),
                        }
                    )

        runner_py = (
            "from pathlib import Path\n"
            "import subprocess\n"
            "import sys\n\n"
            "base = Path(__file__).resolve().parent\n"
            "(base / 'caso' / 'proyecto').mkdir(parents=True, exist_ok=True)\n"
            "(base / 'caso' / 'entrega').mkdir(parents=True, exist_ok=True)\n"
            f"script = base / 'oraculos' / {nombre_oraculo!r}\n"
            f"rc = subprocess.call([sys.executable, '-B', '-X', 'utf8', str(script), str(base / 'caso'), {str(int(turno))!r}])\n"
            "raise SystemExit(rc)\n"
        )
        archivos.append({"ruta": "_run_oraculo.py", "contenido": runner_py})
        return archivos

    def ejecutar(self, caso: dict, directorio: Path, turno: int) -> dict:
        inicio = time.monotonic()
        try:
            archivos = self._archivos(caso, directorio, turno)
            resultado = gcp_ejecucion.ejecutar_cloud_run_job(
                archivos,
                {
                    "comando_id": "python_script",
                    "runtime": "python",
                    "entrypoint": "_run_oraculo.py",
                    "timeout_s": 300,
                },
            )
        except (seguridad_gcp.ErrorSeguridadGCP, ValueError, OSError, UnicodeError) as exc:
            return {
                "estado": "no_verificado",
                "codigo": None,
                "salida": str(exc),
                "duracion": round(time.monotonic() - inicio, 3),
                "motor": "GCP Cloud Run · or27-polyglot-runner",
            }

        ok = resultado.get("ok")
        codigo = resultado.get("codigo") if resultado.get("codigo") is not None else resultado.get("exit_code")
        cat = resultado.get("categoria", "")
        if ok is None or cat in ("infraestructura", "timeout", "error_recoleccion", "evidencia_invalida") or codigo in (124, 125, 126, 127):
            estado = "no_verificado"
        else:
            estado = "superado" if ok else "fallo"
        salida = (resultado.get("salida") or resultado.get("error") or "")[-12000:]
        return {
            "estado": estado,
            "codigo": 0 if ok is True and codigo is None else codigo,
            "salida": salida,
            "duracion": round(time.monotonic() - inicio, 3),
            "motor": resultado.get("motor", "GCP Cloud Run · or27-polyglot-runner"),
        }


def comprobar_oraculos() -> OraculosGCP:
    ok_cfg, cfg, detalle = gcp_ejecucion.gcp_runner_disponible()
    if not ok_cfg or cfg is None:
        raise RuntimeError(f"El runner GCP Cloud Run no está disponible para oráculos: {detalle}")
    # Validar que las credenciales DPAPI / ADC de GCP se pueden cargar antes de consumir inferencia
    seguridad_gcp.credenciales_gcp()
    return OraculosGCP()
