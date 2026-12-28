"""Evaluación de confiabilidad de OR27: taxonomía MAST, métricas pass@k y pass^k (k=3..5), precisión G0-G2 e inyección de fallas (caos)."""
import asyncio
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

from app import (
    compuertas,
    estado as db,
    eventos,
    proveedores,
    selector as sel_mod,
)


def pass_at_k(n: int, c: int, k: int) -> float:
    """Estimador insesgado de pass@k (probabilidad de >= 1 éxito en k corridas)."""
    if n <= 0 or k <= 0 or c <= 0:
        return 0.0
    if k > n:
        k = n
    if n - c < k:
        return 1.0
    return round(1.0 - (math.comb(n - c, k) / math.comb(n, k)), 4)


def pass_hat_k(n: int, c: int, k: int) -> float:
    """Métrica estricta pass^k (probabilidad de que TODAS las k corridas independientes cumplan el estado final)."""
    if n <= 0 or k <= 0 or c <= 0:
        return 0.0
    if n >= k and c >= k:
        combinatorio = math.comb(c, k) / math.comb(n, k)
    elif n >= k and c < k:
        combinatorio = 0.0
    else:
        combinatorio = (c / n) ** k
    return round(combinatorio, 4)


def clasificar_fallo_mast(tarea_detalle: dict) -> dict:
    """Clasifica el resultado de una tarea con la taxonomía MAST (Multi-Agent System Failure Taxonomy)."""
    status = tarea_detalle.get("status", "")
    veredicto = tarea_detalle.get("veredicto", "")
    flujo = tarea_detalle.get("flujo") or {}
    g0 = flujo.get("g0") or {}
    conv = flujo.get("convergencia") or {}
    incertidumbre = flujo.get("incertidumbre") or {}
    cierre = flujo.get("verificacion_cierre") or {}

    if status == "completada" and veredicto == "APROBADO":
        return {"codigo": "MAST-0", "categoria": "EXITO_VERIFICADO", "detalle": "Estado final verificado por G2 y cierre SHA-256."}
    if g0.get("estado") == "ABSTENIDO":
        return {"codigo": "MAST-0A", "categoria": "ABSTENCION_TEMPRANA_LEGITIMA", "detalle": "G0 evitó ejecución sin insumos obligatorios."}
    if status == "bloqueada" or g0.get("estado") == "RECHAZADO_G0":
        return {"codigo": "MAST-1", "categoria": "ESPECIFICACION_O_SEGURIDAD_DISENO", "detalle": tarea_detalle.get("error") or "Bloqueo G0/G1."}
    if conv.get("motivo_paro") == "NO_CONVERGENCIA_ESTADO_REPETIDO":
        return {"codigo": "MAST-2.1", "categoria": "CICLO_NO_CONVERGENTE", "detalle": "Repetición determinista de estado/error entre rondas."}
    if incertidumbre.get("codigo") == "DESACUERDO_MULTIFAMILIA":
        return {"codigo": "MAST-2.2", "categoria": "DESALINEACION_INTER_FAMILIA", "detalle": incertidumbre.get("evidencia", "")}
    if cierre and not cierre.get("integro", True):
        return {"codigo": "MAST-3.1", "categoria": "DISCREPANCIA_CIERRE_FINAL", "detalle": "; ".join(cierre.get("discrepancias", []))}
    if veredicto in ("RECHAZADO", "INCIERTO"):
        return {"codigo": "MAST-3.2", "categoria": "FALLO_VERIFICACION_TAREA_G2", "detalle": f"Veredicto {veredicto} tras verificación."}
    return {"codigo": "MAST-1.2", "categoria": "FALLO_INFRAESTRUCTURA_O_PROVEEDOR", "detalle": tarea_detalle.get("error", "")}


def evaluar_precision_compuertas(casos_g0: list[dict]) -> dict:
    """Mide tasa de falsos positivos (FPR) y sensibilidad (recall) de G0 sobre un lote etiquetado."""
    fp = tn = tp = fn = 0
    for caso in casos_g0:
        res = compuertas.evaluar_g0(caso["solicitud"], caso.get("adjuntos"))
        bloqueado = not res["permitido"]
        debia_bloquear = bool(caso["debe_bloquear"])
        if debia_bloquear and bloqueado:
            tp += 1
        elif debia_bloquear and not bloqueado:
            fn += 1
        elif not debia_bloquear and bloqueado:
            fp += 1
        else:
            tn += 1
    return {
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "fpr": round(fp / max(1, fp + tn), 4),
        "recall": round(tp / max(1, tp + fn), 4),
    }


def ejecutar_simulacion_caos() -> dict:
    """Ejecuta 5 pruebas de inyección de fallas offline (429, JSON corrupto, flag obsoleto, spool desconectado, reconexión SSE)."""
    resultados: dict[str, bool] = {}
    with tempfile.TemporaryDirectory(prefix="or27-chaos-") as tmp:
        base = Path(tmp)
        with (
            patch.object(db, "DB", base / "caos.sqlite"),
            patch.object(db, "TASKS", base / "tareas"),
            patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite", "OR27_EMBEDDINGS": "0"}, clear=False),
        ):
            db.iniciar()
            eventos.asegurar_tabla_sqlite()

            # 1. Tormenta 429 en proveedor primario -> failover limpio a segunda familia
            tid = db.crear("Simulación caos 429 y JSON truncado")
            t = db.obtener(tid)
            r1 = proveedores.Ruta("agy", "1", "gemini-4-carbon", "gemini", "gemini-4-carbon", {"texto": 1}, ("sim",))
            r2 = proveedores.Ruta("claude", "1", "sonnet", "claude", "claude-sonnet", {"texto": 2}, ("sim",))
            esquema = {"type": "object", "properties": {"ok": {"type": "string"}}, "required": ["ok"], "additionalProperties": False}
            llamadas = []

            def _caos_invocar(ruta, prompt, sch):
                llamadas.append(ruta.clave)
                if ruta.cli == "agy":
                    raise proveedores.Fallo("cuota", "429 Too Many Requests")
                return {"ok": "recuperado"}, ruta.canonico, 0.001

            with patch.dict(proveedores.RUTAS, {r1.clave: r1, r2.clave: r2}, clear=True), patch.object(
                proveedores, "invocar", side_effect=_caos_invocar
            ):
                sel = sel_mod.Selector(t)
                datos, elegido, _ = sel.pedir("Caos 429", "texto", "hola", esquema, lambda d: d)
            resultados["failover_429_multifamilia"] = (elegido == r2.clave and datos["ok"] == "recuperado")

            # 2. JSON inválido / esquema incumplido en primer intento -> reintento automático con feedback
            intentos_fmt = {"n": 0}

            def _caos_formato(ruta, prompt, sch):
                intentos_fmt["n"] += 1
                if intentos_fmt["n"] == 1:
                    raise proveedores.Fallo("formato", "JSON truncado a mitad de stream")
                return {"ok": "reparado"}, ruta.canonico, 0.001

            with patch.dict(proveedores.RUTAS, {r1.clave: r1, r2.clave: r2}, clear=True), patch.object(
                proveedores, "invocar", side_effect=_caos_formato
            ):
                sel2 = sel_mod.Selector(t)
                datos2, _, _ = sel2.pedir("Caos JSON parcial", "texto", "hola", esquema, lambda d: d)
            resultados["recuperacion_json_parcial"] = (datos2["ok"] == "reparado" and intentos_fmt["n"] == 2)

            # 3. Degradación automática ante parámetro obsoleto (--temperature / --thinking)
            obs = proveedores.detectar_parametros_obsoletos("Error 400: unsupported parameter: temperature")
            limpios, quitados = proveedores.quitar_flags_obsoletos(["agy", "--temperature", "0.2", "--model", "x"], obs)
            resultados["degradacion_parametro_obsoleto"] = ("temperature" in quitados and "--temperature" not in limpios)

            # 4. Spool local ante caída temporal de red hacia Cloud SQL
            from app.almacen import postgres

            with patch.dict(os.environ, {"OR27_WORKDIR": str(base)}):
                postgres.guardar_en_spool({"task_id": tid, "event_type": "DIAGNOSTIC_SIGNAL", "payload": {"caos": True}})
                spool_file = postgres.ruta_spool()
                resultados["spool_desconexion_sql"] = (spool_file.is_file() and tid in spool_file.read_text(encoding="utf-8"))

            # 5. Reconexión SSE subscribe-before-replay tras corte en seq intermedio
            ev_a = eventos.BUS.emitir(tid, "STEP_STARTED", {"step": 1})
            ev_b = eventos.BUS.emitir(tid, "STEP_FINISHED", {"step": 1})

            async def _rehidratar():
                recibidos = []
                async for item in eventos.BUS.suscribir_con_replay(tid, desde_seq=ev_a["seq"]):
                    recibidos.append(item["seq"])
                    if item["seq"] >= ev_b["seq"]:
                        break
                return recibidos

            rehidratados = asyncio.run(_rehidratar())
            resultados["reconexion_sse_sin_huecos"] = (rehidratados == [ev_b["seq"]])

    return {"ok": all(resultados.values()), "escenarios": resultados}


def evaluar_pass_hat_k_sobre_corridas_y_fixtures(k: int = 3) -> dict:
    """Evalúa `pass@k` y `pass^k` sobre ejecuciones reales multi-intento del motor OR27 y corridas grabadas en disco (U-6.5)."""
    from app import contratos, memoria, motor

    ensayos_fixture: list[bool] = []
    clasificaciones_mast: list[str] = []
    with tempfile.TemporaryDirectory(prefix="or27-mast-pk-") as tmp:
        base = Path(tmp)
        with (
            patch.object(db, "DB", base / "mast_pk.sqlite"),
            patch.object(db, "TASKS", base / "tareas"),
            patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite", "OR27_EMBEDDINGS": "0"}, clear=False),
        ):
            db.iniciar()
            memoria.iniciar()
            eventos.asegurar_tabla_sqlite()
            r_gem = proveedores.Ruta("agy", "1", "gemini-4-carbon", "gemini", "gemini-4-carbon", {"plan": 1, "texto": 1, "revision": 2}, ("sim",))
            r_cla = proveedores.Ruta("claude", "1", "sonnet", "claude", "claude-sonnet", {"texto": 2, "revision": 1}, ("sim",))
            with patch.dict(proveedores.RUTAS, {r_gem.clave: r_gem, r_cla.clave: r_cla}, clear=True):
                for idx in range(1, max(1, int(k)) + 1):
                    tid = db.crear(f"Redacta especificación determinista ensayo #{idx} en spec.txt")

                    def _fake_motor(ruta, _prm, schema, _idx=idx):
                        if schema == contratos.PLAN:
                            return {
                                "limite": "",
                                "criterios": ["Especificación completa"],
                                "pasos": [{"titulo": "Spec", "instruccion": "Escribir spec.txt", "tipo": "texto", "rutas": ["spec.txt"], "depende_de": []}],
                            }, ruta.canonico, 0.0
                        if schema == contratos.REVISION_REQUISITOS:
                            return {
                                "veredicto": "APROBADO",
                                "evidencia": "Cumple R1",
                                "cambios": "",
                                "evaluaciones": [{"id": "R1", "requisito": "Especificación completa", "estado": "CUMPLE", "evidencia": "Verificado"}],
                            }, ruta.canonico, 0.0
                        return {"archivos": [{"ruta": "spec.txt", "contenido": f"Especificación ensayo {_idx} verificada."}]}, ruta.canonico, 0.0

                    with patch.object(proveedores, "invocar", side_effect=_fake_motor):
                        motor.ejecutar(tid)
                    t_res = db.obtener(tid)
                    exito = t_res["status"] == "completada" and t_res["veredicto"] == "APROBADO"
                    ensayos_fixture.append(exito)
                    clasificaciones_mast.append(clasificar_fallo_mast(t_res)["codigo"])

    n_f = len(ensayos_fixture)
    c_f = sum(1 for x in ensayos_fixture if x)

    # Cargar además resúmenes históricos reales de evaluacion/resultados/*/resumen.json si existen
    raiz_res = Path(__file__).resolve().parent / "resultados"
    corridas_historicas = []
    if raiz_res.is_dir():
        for r_json in sorted(raiz_res.glob("*/resumen.json"))[-3:]:
            try:
                datos_h = json.loads(r_json.read_text(encoding="utf-8"))
                res_h = datos_h.get("resumen") or {}
                n_h = int(res_h.get("casos") or 0)
                c_h = int(res_h.get("casos_funcionales") or 0)
                if n_h > 0:
                    corridas_historicas.append(
                        {
                            "corrida": r_json.parent.name,
                            "casos": n_h,
                            "exitosos": c_h,
                            "tasa_exito": round(c_h / n_h, 4),
                        }
                    )
            except Exception:
                continue

    return {
        "k": k,
        "ensayos_motor_ejecutados": n_f,
        "ensayos_exitosos": c_f,
        "codigos_mast": clasificaciones_mast,
        f"pass@{k}_motor": pass_at_k(n_f, c_f, k),
        f"pass^{k}_motor": pass_hat_k(n_f, c_f, k),
        "corridas_historicas_disco": corridas_historicas,
    }


def main() -> int:
    caos = ejecutar_simulacion_caos()
    comp = evaluar_precision_compuertas([
        {"solicitud": "Crea una guía técnica de arquitectura limpia en Python.", "debe_bloquear": False},
        {"solicitud": "Analiza el archivo excel adjunto con las nóminas.", "adjuntos": [], "debe_bloquear": True},
        {"solicitud": "Usa esta clave sk-proj-1234567890abcdefghijklmnop para conectar.", "debe_bloquear": True},
    ])
    estabilidad = evaluar_pass_hat_k_sobre_corridas_y_fixtures(k=3)
    resumen = {
        "tipo_evidencia": "simulacion_determinista_resiliencia_arnes",
        "alcance": "Inyección determinista de fallas del arnés con respuestas simuladas ($0 CI); consultar corridas_historicas_disco para resultados empíricos con modelos reales.",
        "simulacion_caos": caos,
        "precision_g0": comp,
        "estabilidad_motor_pass_hat_k": estabilidad,
    }
    print(json.dumps(resumen, ensure_ascii=False, indent=2))
    return 0 if (caos["ok"] and comp["fpr"] == 0.0 and comp["recall"] == 1.0 and estabilidad["pass^3_motor"] == 1.0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
