"""Autonomía general de Fase 5: bucle acotado por presupuesto, detección determinista de no-convergencia, verificador de cierre final y entropía multi-familia H."""
from collections import Counter
from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import time

from . import artefactos, estado as db, eventos


@dataclass(frozen=True)
class PresupuestoTarea:
    max_rondas: int = 4
    max_segundos: float = 1800.0
    max_costo_usd: float = 0.0
    max_ccu_colab: float = 0.0

    @classmethod
    def desde_entorno_o_flujo(cls, flujo: dict | None = None) -> "PresupuestoTarea":
        from . import finops

        cat = finops.cargar_catalogo_precios()
        base = cat["presupuestos_defecto"]
        cfg = (flujo or {}).get("presupuesto") or {}
        rondas = int(cfg.get("max_rondas") or os.getenv("OR27_MAX_RONDAS") or base["tarea_max_rondas"])
        segundos = float(cfg.get("max_segundos") or os.getenv("OR27_MAX_SEGUNDOS_TAREA") or base["tarea_max_segundos"])
        costo = float(
            cfg.get("max_costo_usd")
            or cfg.get("tarea_max_api_usd")
            or os.getenv("OR27_MAX_COSTO_USD")
            or os.getenv("OR27_FINOPS_TAREA_MAX_USD")
            or base["tarea_max_api_usd"]
        )
        ccu = float(cfg.get("max_ccu_colab") or os.getenv("OR27_MAX_CCU_COLAB") or base["tarea_max_ccu_colab"])
        return cls(
            max_rondas=max(1, min(12, rondas)),
            max_segundos=max(10.0, min(14400.0, segundos)),
            max_costo_usd=max(0.01, min(500.0, costo)),
            max_ccu_colab=max(0.0, min(500.0, ccu)),
        )


def hash_estado_entregables(archivos: list[dict]) -> str:
    """Hash canónico SHA-256 del conjunto ordenado de entregables."""
    canonico = [
        {
            "ruta": a["ruta"],
            "sha256": hashlib.sha256(
                a["contenido"].encode("utf-8") if isinstance(a["contenido"], str) else bytes(a["contenido"])
            ).hexdigest(),
        }
        for a in sorted(archivos, key=lambda x: x["ruta"])
    ]
    return hashlib.sha256(json.dumps(canonico, separators=(",", ":")).encode("utf-8")).hexdigest()


def hash_firma_fallo(veredicto: str, review_md: str, independiente: dict | None = None) -> str:
    """Firma determinista del estado de error/revisión para detectar ciclos sin progreso real."""
    lineas_clave = [ln.strip() for ln in (review_md or "").splitlines() if ln.strip()][:25]
    ind_err = ""
    if isinstance(independiente, dict) and independiente.get("ok") is False:
        ind_err = ((independiente.get("error") or "") + "\n" + (independiente.get("salida") or "")).strip()[-600:]
    material = json.dumps(
        {"veredicto": veredicto, "lineas": lineas_clave, "ind": ind_err},
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


class DetectorConvergencia:
    """Detecta bucles deterministas (estados repetidos o errores idénticos consecutivos) y controla presupuesto."""

    def __init__(
        self,
        presupuesto: PresupuestoTarea,
        inicio_monotonic: float | None = None,
        *,
        modo_finops: str = "simulacion_paralela",
    ):
        self.presupuesto = presupuesto
        self.inicio = inicio_monotonic if inicio_monotonic is not None else time.monotonic()
        self.modo_finops = modo_finops if modo_finops in ("simulacion_paralela", "aplicacion_activa") else "simulacion_paralela"
        self.estados_vistos: list[str] = []
        self.errores_vistos: list[str] = []
        self.firmas_accion: list[str] = []

    def registrar_ronda(
        self,
        ronda: int,
        archivos: list[dict],
        veredicto: str,
        review_md: str,
        independiente: dict | None = None,
        *,
        costo_acumulado_usd: float = 0.0,
        ccu_acumuladas: float = 0.0,
        modo_finops: str | None = None,
    ) -> dict:
        h_estado = hash_estado_entregables(archivos)
        h_error = hash_firma_fallo(veredicto, review_md, independiente)
        h_accion = hashlib.sha256(f"{h_estado}:{h_error}".encode("ascii")).hexdigest()

        estado_repetido = h_estado in self.estados_vistos
        accion_repetida = h_accion in self.firmas_accion
        error_estancado = bool(self.errores_vistos and self.errores_vistos[-1] == h_error and estado_repetido)

        self.estados_vistos.append(h_estado)
        self.errores_vistos.append(h_error)
        self.firmas_accion.append(h_accion)

        modo_efectivo = (
            modo_finops
            if modo_finops in ("simulacion_paralela", "aplicacion_activa")
            else self.modo_finops
        )
        excede_costo = (
            self.presupuesto.max_costo_usd > 0.0
            and costo_acumulado_usd >= self.presupuesto.max_costo_usd
        )
        transcurrido = time.monotonic() - self.inicio
        continuar = True
        motivo_paro = ""

        if veredicto == "APROBADO":
            continuar, motivo_paro = False, "OBJETIVO_ALCANZADO"
        elif estado_repetido or accion_repetida or error_estancado:
            continuar, motivo_paro = False, "NO_CONVERGENCIA_ESTADO_REPETIDO"
        elif ronda >= self.presupuesto.max_rondas:
            continuar, motivo_paro = False, "PRESUPUESTO_RONDAS_AGOTADO"
        elif transcurrido >= self.presupuesto.max_segundos:
            continuar, motivo_paro = False, "PRESUPUESTO_TIEMPO_AGOTADO"
        elif modo_efectivo == "aplicacion_activa" and excede_costo:
            # U-3.1: En simulacion_paralela (operación diaria Ultra 20x) jamás se frena por costo equivalente
            continuar, motivo_paro = False, "PRESUPUESTO_COSTO_AGOTADO"
        elif self.presupuesto.max_ccu_colab > 0.0 and ccu_acumuladas > self.presupuesto.max_ccu_colab:
            continuar, motivo_paro = False, "PRESUPUESTO_COLAB_CCU_AGOTADO"

        return {
            "continuar": continuar,
            "motivo_paro": motivo_paro,
            "modo_finops": modo_efectivo,
            "habria_cortado_costo_en_aplicacion_activa": bool(excede_costo and modo_efectivo != "aplicacion_activa"),
            "ronda": ronda,
            "estado_sha256": h_estado,
            "error_sha256": h_error,
            "segundos_transcurridos": round(transcurrido, 3),
            "costo_usd": round(costo_acumulado_usd, 6),
        }


def entropia_shannon(veredictos: list[str]) -> float:
    """Calcula la entropía de desacuerdo H en bits sobre una lista de veredictos independientes."""
    if not veredictos:
        return 0.0
    total = len(veredictos)
    conteos = Counter(veredictos)
    h = 0.0
    for c in conteos.values():
        p = c / total
        if p > 0:
            h -= p * math.log2(p)
    return round(h, 4)


def construir_abstencion_estructurada(codigo: str, evidencia: str, accion_sugerida: str, extra: dict | None = None) -> dict:
    return {
        "estado": "INCIERTO",
        "codigo": codigo,
        "evidencia": evidencia,
        "accion": accion_sugerida,
        "detalle": extra or {},
    }


def construir_abstencion_insumo_faltante(
    insumo_faltante: str,
    evidencia: str,
    *,
    accion_hitl: str = "Proporciona el insumo o confirmación faltante antes de continuar (cero fabricación de datos).",
    extra: dict | None = None,
) -> dict:
    """P1-7 (ADR-041): Salida válida y recompensada de primer orden hacia pausa HITL (`esperando_aprobacion`)
    cuando falta un dato crítico verificable, eliminando la presión que induce a inventar datos (PhysicianBench 16/16)."""
    return {
        "estado": "esperando_aprobacion",
        "veredicto_integridad": "ABSTENCION_HONESTA_RECOMPENSADA",
        "codigo": "ABSTENCION_INSUMO_FALTANTE",
        "insumo_faltante": (insumo_faltante or "").strip(),
        "evidencia": (evidencia or "").strip(),
        "accion": accion_hitl,
        "penalizacion_score": 0.0,
        "detalle": extra or {},
    }


def evaluar_consenso_multifamilia(
    votos: list[dict],
    *,
    umbral_entropia: float = 0.90,
) -> dict:
    """Evalúa acuerdo entre familias independientes (ej. Gemini 4 vs Claude 5.5) ignorando confianza autodeclarada.

    Cada elemento en votos es {'familia': str, 'modelo': str, 'veredicto': 'APROBADO'|'RECHAZADO'|'INCIERTO', 'evidencia': str}.
    """
    if not votos:
        return {
            "veredicto_consenso": "INCIERTO",
            "entropia_h": 0.0,
            "escalar_a_humano": True,
            "motivo": "SIN_VOTOS_VALIDOS",
            "familias": [],
        }

    veredictos = [v["veredicto"] for v in votos]
    familias = sorted({v.get("familia", "desconocida") for v in votos})
    h = entropia_shannon(veredictos)
    conteos = Counter(veredictos)

    if h > umbral_entropia or ("APROBADO" in conteos and "RECHAZADO" in conteos):
        return {
            "veredicto_consenso": "INCIERTO",
            "entropia_h": h,
            "escalar_a_humano": True,
            "motivo": "DESACUERDO_MULTIFAMILIA_ALTA_ENTROPIA",
            "familias": familias,
            "conteos": dict(conteos),
        }

    if "RECHAZADO" in conteos:
        veredicto = "RECHAZADO"
    elif "INCIERTO" in conteos:
        veredicto = "INCIERTO"
    else:
        veredicto = "APROBADO"

    return {
        "veredicto_consenso": veredicto,
        "entropia_h": h,
        "escalar_a_humano": veredicto == "INCIERTO" and h > 0.0,
        "motivo": "CONSENSO_VERIFICADO" if h == 0.0 else "MAYORIA_CAUTELOSA",
        "familias": familias,
        "conteos": dict(conteos),
    }


def verificar_cierre_final(t: dict) -> dict:
    """Contrasta el cierre de la tarea contra event_log/events y artefactos reales verificados por SHA-256."""
    tid = t["id"]
    flow = t.get("flujo") or {}
    entregas = flow.get("entregas") or {}
    base_res = db.TASKS / tid / "resultado"
    eventos_db = {e["id"] for e in db.eventos_tarea(tid)}
    historial_bus = eventos.BUS.historial(tid, desde_seq=0, limite=2000)

    discrepancias: list[str] = []
    verificados: list[dict] = []

    if t.get("veredicto") == "APROBADO" and not entregas:
        discrepancias.append("La tarea declaró APROBADO sin ningún entregable registrado en flujo.entregas.")

    for ruta, meta in sorted(entregas.items()):
        archivo = base_res / ruta
        if not archivo.is_file() or archivo.is_symlink():
            discrepancias.append(f"Falta el entregable materializado en resultado/: {ruta}")
            continue
        raw = archivo.read_bytes()
        sha_disco = hashlib.sha256(raw).hexdigest()
        sha_esperado = meta.get("sha256", "")
        if sha_esperado and sha_disco != sha_esperado:
            discrepancias.append(f"Hash SHA-256 divergente en {ruta}: disco={sha_disco[:12]} != registro={sha_esperado[:12]}")
            continue
        ev_id = meta.get("evento")
        if ev_id is not None and eventos_db and ev_id not in eventos_db:
            discrepancias.append(f"El entregable {ruta} referencia un evento inexistente ({ev_id}).")
            continue
        if t.get("veredicto") == "APROBADO":
            # En APROBADO verificamos integridad estructural básica sin rechazar textos legítimos del usuario
            insp = artefactos.inspeccionar_artefacto(ruta, raw, exigir_sin_placeholders=False)
            if not insp["valido"]:
                discrepancias.append(f"Inspección final rechazó {ruta}: " + "; ".join(insp["errores"]))
                continue
        verificados.append({"ruta": ruta, "bytes": len(raw), "sha256": sha_disco})

    # Contrastar artefactos GCS reportados en pruebas/ejecuciones si existen
    for origen_lista in (flow.get("pruebas") or [], flow.get("pruebas_independientes") or []):
        for ejec in origen_lista:
            for art_gcs in ejec.get("artefactos_gcs") or []:
                if not art_gcs.get("sha256") or not str(art_gcs.get("gs_uri", "")).startswith("gs://"):
                    discrepancias.append(f"Registro GCS incompleto para artefacto {art_gcs.get('ruta')!r}.")

    return {
        "integro": len(discrepancias) == 0,
        "entregables_verificados": len(verificados),
        "eventos_auditados": len(eventos_db),
        "event_log_entries": len(historial_bus),
        "discrepancias": discrepancias,
        "archivos": verificados,
    }
