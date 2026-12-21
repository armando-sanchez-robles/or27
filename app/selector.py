"""Preferencias por rol, disponibilidad, independencia y resultados observados."""
import hashlib
import os
import time
from dataclasses import replace

from . import cola, estado, eventos, proveedores
from .contratos import validar
from .proveedores import Fallo, RUTAS


def configurado(rol):
    nombre = {"plan": "PLANNER", "revision": "REVIEW"}.get(rol, "WORKER")
    return os.getenv("OR27_" + nombre + "_MODEL", "")


def candidatos(rol, autores, descartados, evitar=(), preferencia="", *, permitir_cli_argv=True):
    stats = estado.metricas(rol)
    familias = {RUTAS[a].familia for a in autores if a in RUTAS}
    elegido = preferencia or configurado(rol)
    respaldo = os.getenv("OR27_FALLBACK_MODEL", "") if rol not in ("plan", "revision") else ""
    orden = []
    for r in RUTAS.values():
        if not r.binario or r.clave in descartados or r.clave in autores:
            continue
        if not permitir_cli_argv and r.cli in proveedores.CLIS_ARGV_PROMPT:
            continue
        nombres = (r.modelo, r.clave, r.canonico)
        fijo = elegido in nombres
        alt = respaldo in nombres
        if rol not in r.prioridad and not (fijo or alt):
            continue
        data = stats.get((r.clave, r.version), {})
        peso = r.prioridad.get(rol, 10)
        motivo = f"Prioridad {peso} para {rol} según el inventario."
        if data.get("intentos", 0) >= 3:
            n = data["intentos"]
            peso += 6 * (data["errores"] + data["rechazados"]) / n
            peso -= 1.5 * data["aprobados"] / n
            motivo += f" Historial de {n} intentos, {data['errores']} errores y {data['aprobados']} aprobaciones."
        if fijo or alt:
            peso = -2 if fijo else -1
            motivo = "Preferencia configurada para el rol." if fijo else "Alternativa configurada."
        if familias:
            motivo += " Familia independiente." if r.familia not in familias else " Otro modelo de la misma familia."
        orden.append(((r.familia in familias, r.clave in evitar, peso, r.clave), r, motivo))
    return sorted(orden, key=lambda x: x[0])


class Selector:
    def __init__(self, tarea, *, permitir_cli_argv: bool = True):
        self.tarea = tarea
        self.descartados = set()
        self.inactivos = set()
        self.permitir_cli_argv = permitir_cli_argv

    def pedir(self, etapa, rol, prompt, schema, comprobar, autores=(), evitar=(), step=None):
        preferencia = self.tarea["flujo"].get("preferencia", "") if rol not in ("plan", "revision") else ""
        previos = estado.fallos_previos(self.tarea["id"], etapa)
        opciones = candidatos(
            rol, autores, self.descartados, set(evitar) | previos, preferencia,
            permitir_cli_argv=self.permitir_cli_argv,
        )
        errores = []
        ultimo = None
        for _ in range(3):
            if cola.cancelacion_solicitada(self.tarea["id"]):
                raise cola.TrabajoCancelado("Ejecución cancelada por solicitud del usuario.")
            opciones = [p for p in opciones if p[1].cli not in self.inactivos]
            if not opciones:
                break
            indice = next((i for i, p in enumerate(opciones) if p[1].cli != ultimo), 0)
            _, ruta, motivo = opciones.pop(indice)
            if rol == "complejo":
                ruta = replace(ruta, complejo=True)
            if previos and ruta.clave not in previos:
                motivo += " Se priorizó un perfil que aún no falló en este paso."
            if errores:
                motivo += " Alternativa tras " + errores[-1] + "."
            if step is not None:
                step.update(modelo=ruta.clave, estado="ejecutando")
            estado.actualizar(self.tarea, stage=f"{etapa} · {ruta.modelo}")
            inicio = time.monotonic()
            error = costo = None
            real = ""
            digest = hashlib.sha256(estado.serializar(
                {"prompt": prompt, "schema": schema, "perfil": ruta.clave}).encode("utf-8")).hexdigest()
            existente = estado.captura(self.tarea["id"], etapa, ruta.clave, digest)
            turno_act = estado.turno_actual(self.tarea)
            ev_inicio = eventos.BUS.emitir(
                self.tarea["id"],
                "MODEL_CALL_STARTED",
                {"stage": etapa, "role": rol, "profile": ruta.clave, "replay": bool(existente), "input_sha256": digest},
                turno=turno_act,
                actor=ruta.clave,
            )
            manifiesto = None
            try:
                if existente:
                    datos, real, costo = existente["datos"], existente["real"], existente["cost"]
                    manifiesto = existente.get("manifest") or {}
                else:
                    with proveedores.contexto_llamada(
                        task_id=self.tarea["id"],
                        turno=turno_act,
                        etapa=etapa,
                        permitir_cli_argv=self.permitir_cli_argv,
                    ):
                        datos, real, costo = proveedores.invocar(ruta, prompt, schema)
                    meta_cli = proveedores.metadatos_ultima_llamada()
                    manifiesto = eventos.construir_manifiesto_llamada(
                        modelo_solicitado=ruta.modelo,
                        modelo_resuelto=real or ruta.modelo,
                        ruta_cli=ruta.cli,
                        version_cli=ruta.version,
                        input_sha256=digest,
                        parametros_aceptados=meta_cli.get("accepted_params"),
                        parametros_degradados=meta_cli.get("degraded_params"),
                        procedencia=etapa,
                    )
                    estado.guardar_captura(
                        self.tarea["id"], etapa, ruta.clave, digest, datos, real, costo, manifest=manifiesto
                    )
                validar(datos, schema)
                salida = comprobar(datos)
            except Fallo as e:
                error = e
            duracion = time.monotonic() - inicio
            evento = existente["event_id"] if existente else None
            if evento is None:
                evento = estado.registrar(self.tarea["id"], etapa, rol, ruta, motivo,
                                          duracion, real, costo, error)
                estado.vincular_captura(self.tarea["id"], etapa, ruta.clave, digest, evento)
            eventos.BUS.emitir(
                self.tarea["id"],
                "MODEL_CALL_FINISHED",
                {
                    "stage": etapa,
                    "role": rol,
                    "profile": ruta.clave,
                    "model_resolved": real,
                    "duration_s": round(duracion, 4),
                    "cost_usd": costo,
                    "status": "error" if error else "ok",
                    "error_code": error.codigo if error else "",
                    "manifest": manifiesto or {},
                },
                turno=turno_act,
                actor=ruta.clave,
                parent_event_id=ev_inicio["seq"] if ev_inicio["seq"] > 0 else None,
            )
            if error is None:
                return salida, ruta.clave, evento
            ultimo = ruta.cli
            errores.append(f"{ruta.clave} ({error.codigo})")
            if error.codigo in ("inicio", "sesion", "cuota"):
                self.inactivos.add(ruta.cli)
            if error.codigo not in ("contrato", "formato"):
                self.descartados.add(ruta.clave)
            if error.codigo == "contrato":
                prompt += "\nValidación local del intento anterior: " + str(error)
        info = ", ".join(errores) or "sin perfiles compatibles instalados y disponibles"
        raise Fallo("agotado", f"{etapa}. No se pudo obtener una respuesta válida. {info}. Consulta la actividad de modelos.")
