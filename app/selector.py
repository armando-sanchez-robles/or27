"""Preferencias por rol, disponibilidad, independencia y resultados observados."""
import hashlib
import os
import threading
import time
from dataclasses import replace

from . import alineacion_defensas, cola, cumplimiento, estado, eventos, finops, gobierno_claves, prompts_registro, proveedores, resiliencia
from .contratos import validar
from .proveedores import Fallo, RUTAS


def configurado(rol):
    nombre = {"plan": "PLANNER", "revision": "REVIEW"}.get(rol, "WORKER")
    return os.getenv("OR27_" + nombre + "_MODEL", "")


def candidatos(
    rol,
    autores,
    descartados,
    evitar=(),
    preferencia="",
    *,
    permitir_cli_argv=True,
    forzar_tier_economico=False,
    allowed_models=(),
    strict_region_residency="",
    exigir_familia_independiente=True,
    clis_bloqueados_guarda=(),
):
    stats = estado.metricas(rol)
    familias = {RUTAS[a].familia for a in autores if a in RUTAS}
    clis_vetados = {str(x).casefold() for x in (clis_bloqueados_guarda or ())}
    es_rol_juez = rol in ("revision", "verificacion")
    elegido = preferencia or configurado(rol)
    respaldo = os.getenv("OR27_FALLBACK_MODEL", "") if rol not in ("plan", "revision") else ""
    orden = []
    for r in RUTAS.values():
        if not r.binario or r.clave in descartados or r.clave in autores:
            continue
        if clis_vetados and r.cli.casefold() in clis_vetados:
            continue
        if es_rol_juez and (
            r.clave in alineacion_defensas.MODELOS_VETADOS_COMO_JUEZ
            or r.canonico in alineacion_defensas.MODELOS_VETADOS_COMO_JUEZ
            or r.modelo in alineacion_defensas.MODELOS_VETADOS_COMO_JUEZ
        ):
            continue
        if es_rol_juez and exigir_familia_independiente and familias and r.familia in familias:
            # P0-2 (ADR-041): Veto duro anti-misma-familia para revisión y verificación independiente
            continue
        if not permitir_cli_argv and proveedores.ruta_usa_argv_prompt(r):
            continue
        if strict_region_residency and not cumplimiento.ruta_cumple_residencia_regional(r, strict_region_residency):
            continue
        if allowed_models and not (
            gobierno_claves.modelo_permitido_por_lista(r.clave, allowed_models)
            or gobierno_claves.modelo_permitido_por_lista(r.canonico, allowed_models)
            or gobierno_claves.modelo_permitido_por_lista(r.modelo, allowed_models)
        ):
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
        if (fijo or alt) and not forzar_tier_economico:
            peso = -2 if fijo else -1
            motivo = "Preferencia configurada para el rol." if fijo else "Alternativa configurada."
        rango_tier = finops.rango_tier_modelo(r.canonico or r.modelo, familia=r.familia) if forzar_tier_economico else 0
        if forzar_tier_economico and rango_tier == 0:
            motivo += " Degradación FinOps activa (80% presupuesto): perfil económico seleccionado."
        if familias:
            motivo += " Familia independiente." if r.familia not in familias else " Otro modelo de la misma familia."
        orden.append(((r.familia in familias, rango_tier, r.clave in evitar, peso, r.clave), r, motivo))
    return sorted(orden, key=lambda x: x[0])


class Selector:
    def __init__(self, tarea, *, permitir_cli_argv: bool = True):
        self.tarea = tarea
        self.descartados = set()
        self.inactivos = set()
        self.permitir_cli_argv = permitir_cli_argv
        self._lock = threading.RLock()

    def pedir(self, etapa, rol, prompt, schema, comprobar, autores=(), evitar=(), step=None):
        with self._lock:
            flujo_tarea = self.tarea.setdefault("flujo", {})
            turno_act = estado.turno_actual(self.tarea)
            pol_finops = finops.evaluar_politica_presupuesto(
                self.tarea["id"],
                tenant_id=str(flujo_tarea.get("tenant_id") or "personal"),
                flujo=flujo_tarea,
                emitir_senales=True,
                turno=turno_act,
            )
            flujo_tarea["finops_estado"] = {
                "modo_finops": pol_finops["modo_finops"],
                "estado_umbral": pol_finops["estado_umbral"],
                "accion_simulada": pol_finops["accion_simulada"],
                "accion_efectiva": pol_finops["accion_efectiva"],
                "nivel_critico": pol_finops["nivel_critico"],
                "ratio_max": pol_finops["ratio_max"],
            }
            if not pol_finops["permitido"]:
                raise Fallo(
                    "presupuesto",
                    f"Tope duro FinOps alcanzado ({pol_finops['nivel_critico']}: "
                    f"${pol_finops['gasto_nivel_critico_usd']:.4f} / ${pol_finops['limite_nivel_critico_usd']:.2f} USD "
                    f"en modo aplicacion_activa). PRESUPUESTO_COSTO_AGOTADO.",
                )
            preferencia = flujo_tarea.get("preferencia", "") if rol not in ("plan", "revision") else ""
            previos = estado.fallos_previos(self.tarea["id"], etapa)
            clis_guarda = finops.proveedores_bloqueados_por_guardas_cuota(
                modo_finops=pol_finops["modo_finops"],
                task_id=self.tarea["id"],
                turno=turno_act,
            )
            opciones = candidatos(
                rol, autores, set(self.descartados), set(evitar) | previos, preferencia,
                permitir_cli_argv=self.permitir_cli_argv,
                forzar_tier_economico=pol_finops["forzar_tier_economico"],
                allowed_models=tuple(flujo_tarea.get("allowed_models") or ()),
                strict_region_residency=str(flujo_tarea.get("strict_region_residency") or ""),
                clis_bloqueados_guarda=clis_guarda,
            )
        errores = []
        codigos_fallo = []
        ultimo = None
        for _ in range(3):
            proveedores.limpiar_metadatos_llamada()
            with self._lock:
                tid_actual = self.tarea["id"]
            if cola.cancelacion_solicitada(tid_actual):
                raise cola.TrabajoCancelado("Ejecución cancelada por solicitud del usuario.")
            es_sonda_cb = False
            with self._lock:
                opciones = [p for p in opciones if proveedores.suscripcion_id_ruta(p[1]) not in self.inactivos]
                if not opciones:
                    break
                indice_sano = None
                estado_cb_elegido = ""
                for i, p in enumerate(opciones):
                    if proveedores.suscripcion_id_ruta(p[1]) == ultimo:
                        continue
                    ok_cb, st_cb = resiliencia.CIRCUITOS.permite_ejecucion(p[1].clave)
                    if ok_cb:
                        indice_sano = i
                        estado_cb_elegido = st_cb
                        break
                if indice_sano is None:
                    for i, p in enumerate(opciones):
                        ok_cb, st_cb = resiliencia.CIRCUITOS.permite_ejecucion(p[1].clave)
                        if ok_cb:
                            indice_sano = i
                            estado_cb_elegido = st_cb
                            break
                indice = (
                    indice_sano
                    if indice_sano is not None
                    else next((i for i, p in enumerate(opciones) if proveedores.suscripcion_id_ruta(p[1]) != ultimo), 0)
                )
                es_sonda_cb = estado_cb_elegido == "HALF_OPEN"
                _, ruta, motivo = opciones.pop(indice)
                if rol == "complejo":
                    ruta = replace(ruta, complejo=True)
                if previos and ruta.clave not in previos:
                    motivo += " Se priorizó un perfil que aún no falló en este paso."
                if errores:
                    motivo += " Alternativa tras " + errores[-1] + "."
                if step is not None:
                    step.update(modelo=ruta.clave, estado="ejecutando")
                # B2: Actualizar únicamente `stage` en BD sin copiar generation ni pisar flujo/gates_resueltos concurrentes
                estado.actualizar_etapa_en_ejecucion(self.tarea["id"], f"{etapa} · {ruta.modelo}")
                self.tarea["stage"] = f"{etapa} · {ruta.modelo}"
                flujo_t = dict(self.tarea.get("flujo") or {})
                solicitud_ctx = str(flujo_t.get("actual") or self.tarea.get("request") or "")
                turno_act = estado.turno_actual(self.tarea)
            inicio = time.monotonic()
            error = costo = None
            real = ""
            contiene_sensibles = bool((flujo_t.get("g0") or {}).get("contiene_sensibles"))
            perfil_raw = str(flujo_t.get("perfil_mcp") or "P0").strip().upper()
            if rol == "revision" or (perfil_raw == "P1" and contiene_sensibles):
                perfil_efectivo = "P0"
            elif perfil_raw in ("P1", "P3"):
                perfil_efectivo = perfil_raw
            else:
                perfil_efectivo = "P0"
            material_digest = {"prompt": prompt, "schema": schema, "perfil": ruta.clave}
            if perfil_efectivo != "P0":
                material_digest["perfil_mcp"] = perfil_efectivo
            digest = hashlib.sha256(estado.serializar(material_digest).encode("utf-8")).hexdigest()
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
            sonda_cerrada = False
            try:
                if existente:
                    datos, real, costo = existente["datos"], existente["real"], existente["cost"]
                    manifiesto = existente.get("manifest") or {}
                else:
                    with proveedores.contexto_llamada(
                        task_id=tid_actual,
                        turno=turno_act,
                        etapa=etapa,
                        rol=rol,
                        permitir_cli_argv=self.permitir_cli_argv,
                        perfil_mcp=perfil_efectivo,
                        solicitud=solicitud_ctx,
                        contiene_sensibles=contiene_sensibles,
                    ):
                        proveedores.limpiar_metadatos_llamada()
                        datos, real, costo = proveedores.invocar(ruta, prompt, schema)
                    meta_cli = proveedores.metadatos_ultima_llamada()
                    meta_prompt = prompts_registro.metadatos_prompt_para_llamada(rol, prompt, etapa=etapa)
                    manifiesto = eventos.construir_manifiesto_llamada(
                        modelo_solicitado=ruta.modelo,
                        modelo_resuelto=real or ruta.modelo,
                        ruta_cli=ruta.cli,
                        version_cli=ruta.version,
                        input_sha256=digest,
                        parametros_aceptados=meta_cli.get("accepted_params"),
                        parametros_degradados=meta_cli.get("degraded_params"),
                        procedencia=etapa,
                        prompt_meta=meta_prompt,
                        usage=meta_cli.get("usage") if isinstance(meta_cli.get("usage"), dict) else None,
                    )
                # B7: Validar esquema y contrato ANTES de persistir la captura para no reproducir salidas inválidas al reanudar
                validar(datos, schema)
                salida = comprobar(datos)
                if not existente:
                    estado.guardar_captura(
                        tid_actual, etapa, ruta.clave, digest, datos, real, costo, manifest=manifiesto
                    )
            except Fallo as e:
                error = e
            finally:
                if es_sonda_cb and not sonda_cerrada:
                    resiliencia.CIRCUITOS.liberar_sonda(ruta.clave)
            duracion = time.monotonic() - inicio
            evento = existente["event_id"] if existente else None
            registro_finops = None
            if evento is None:
                evento = estado.registrar(self.tarea["id"], etapa, rol, ruta, motivo,
                                          duracion, real, costo, error)
                estado.vincular_captura(self.tarea["id"], etapa, ruta.clave, digest, evento)
                meta_uso = (manifiesto or {}).get("usage") or proveedores.metadatos_ultima_llamada().get("usage")
                toks = finops.extraer_tokens_dict_uso(meta_uso)
                if toks["exacto"]:
                    fuente_tok = "exact"
                    in_t, out_t = toks["input"], toks["output"]
                    cr_t, cw_t, rs_t = toks["cache_read"], toks["cache_write"], toks["reasoning"]
                else:
                    fuente_tok = "estimated"
                    in_t = finops.estimar_tokens_texto(prompt)
                    out_t = finops.estimar_tokens_texto(estado.serializar(datos)) if error is None and isinstance(datos, dict) else 0
                    cr_t = cw_t = rs_t = 0
                registro_finops = finops.registrar_uso_y_costo(
                    task_id=self.tarea["id"],
                    turno=turno_act,
                    event_id=evento,
                    tenant_id=str(self.tarea.get("flujo", {}).get("tenant_id") or "personal"),
                    agent_role=rol,
                    proveedor_cli=ruta.cli,
                    modelo=real or ruta.canonico or ruta.modelo,
                    familia=ruta.familia,
                    region="global",
                    token_source=fuente_tok,
                    input_tokens=in_t,
                    output_tokens=out_t,
                    cache_read_tokens=cr_t,
                    cache_write_tokens=cw_t,
                    reasoning_tokens=rs_t,
                    costo_reportado_proveedor_usd=costo if isinstance(costo, (int, float)) else None,
                )
                alineacion_defensas.evaluar_anomalia_reasoning_tokens(
                    rol=rol,
                    modelo=real or ruta.canonico or ruta.modelo,
                    complejidad_alta=(rol == "complejo"),
                    reasoning_tokens=rs_t,
                    output_tokens=out_t,
                    task_id=self.tarea["id"],
                    turno=turno_act,
                )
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
                    "api_equivalente_usd": (registro_finops or {}).get("api_equivalente_usd"),
                    "tokens": (registro_finops or {}).get("tokens"),
                    "token_source": (registro_finops or {}).get("token_source"),
                    "status": "error" if error else "ok",
                    "error_code": error.codigo if error else "",
                    "manifest": manifiesto or {},
                },
                turno=turno_act,
                actor=ruta.clave,
                parent_event_id=ev_inicio["seq"] if ev_inicio["seq"] > 0 else None,
            )
            if error is None:
                resiliencia.CIRCUITOS.registrar_exito(ruta.clave)
                return salida, ruta.clave, evento
            resiliencia.CIRCUITOS.registrar_fallo(
                ruta.clave,
                es_transitorio=resiliencia.es_error_transitorio_proveedor(error.codigo, str(error)),
            )
            ultimo = proveedores.suscripcion_id_ruta(ruta)
            errores.append(f"{ruta.clave} ({error.codigo})")
            codigos_fallo.append(error.codigo)
            with self._lock:
                if error.codigo in ("inicio", "sesion", "cuota"):
                    self.inactivos.add(proveedores.suscripcion_id_ruta(ruta))
                if error.codigo not in ("contrato", "formato"):
                    self.descartados.add(ruta.clave)
            if error.codigo == "contrato":
                prompt += "\nValidación local del intento anterior: " + str(error)
        info = ", ".join(errores) or "sin perfiles compatibles instalados y disponibles"
        raise Fallo(
            "agotado",
            f"{etapa}. No se pudo obtener una respuesta válida. {info}. Consulta la actividad de modelos.",
            codigos_causa=tuple(codigos_fallo),
        )
