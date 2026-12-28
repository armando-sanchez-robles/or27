"""Sandbox interactivo privado en Google Cloud Run Services para previsualizar aplicaciones Full-Stack y APIs REST de OR27."""
import hashlib
import json
from pathlib import Path
import os
import re
import tempfile
import threading
import time
import urllib.error
import urllib.request

from . import artefactos, eventos, gcp_ejecucion, gcp_storage, seguridad_gcp

ENTRYPOINTS_BACKEND = frozenset(
    {
        "app.py",
        "main.py",
        "server.py",
        "api.py",
        "src/app.py",
        "src/main.py",
        "backend/app.py",
        "backend/main.py",
        "server.ts",
        "app.ts",
        "index.ts",
        "src/server.ts",
        "src/index.ts",
        "server.mjs",
        "server.js",
        "app.js",
        "index.mjs",
    }
)
_OIDC_CACHE: dict[str, tuple[str, float]] = {}
_OIDC_LOCK = threading.Lock()
_TTL_OIDC_S = 45 * 60
PUERTO_PREVIEW_DEFECTO = 8766
CSP_SANDBOX_PREVIEW = "sandbox allow-scripts allow-forms;"


def puerto_preview_local() -> int:
    raw = (os.getenv("OR27_PREVIEW_PORT") or str(PUERTO_PREVIEW_DEFECTO)).strip()
    try:
        val = int(raw)
        if 1024 <= val <= 65535 and val != 8765:
            return val
    except ValueError:
        pass
    return PUERTO_PREVIEW_DEFECTO


def url_preview_local(task_id: str, subpath: str = "", *, pv_ticket: str = "") -> str:
    sufijo = (subpath or "").lstrip("/")
    base = f"http://127.0.0.1:{puerto_preview_local()}/preview/{task_id}/"
    url = base + sufijo if sufijo else base
    if pv_ticket:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}pv_ticket={pv_ticket}"
    return url


def generar_ticket_preview_hmac(
    task_id: str,
    tenant_id: str,
    *,
    ttl_s: int = 7200,
    ahora_ts: float | None = None,
) -> str:
    """Emite un ticket efímero HMAC-SHA256 que vincula una sesión `:8766/preview/{tid}/` a su tenant propietario (C5)."""
    import hmac
    from . import secretos_gcp

    pepper, _ = secretos_gcp.obtener_pepper_hmac_claves()
    exp = int((time.time() if ahora_ts is None else float(ahora_ts)) + max(60, int(ttl_s)))
    ten = (tenant_id or "personal").strip() or "personal"
    msg = f"pv-v1|{task_id}|{ten}|{exp}".encode("utf-8")
    sig = hmac.new(pepper, msg, hashlib.sha256).hexdigest()
    return f"pv1.{exp}.{sig}"


def verificar_ticket_preview_hmac(
    task_id: str,
    tenant_id: str,
    ticket: str,
    *,
    ahora_ts: float | None = None,
) -> bool:
    """Verifica el ticket HMAC efímero de acceso al sandbox `:8766/preview/{tid}/`."""
    import hmac
    from . import secretos_gcp

    partes = (ticket or "").strip().split(".")
    if len(partes) != 3 or partes[0] != "pv1" or not partes[1].isdigit():
        return False
    exp = int(partes[1])
    ahora = time.time() if ahora_ts is None else float(ahora_ts)
    if ahora > exp:
        return False
    pepper, _ = secretos_gcp.obtener_pepper_hmac_claves()
    ten = (tenant_id or "personal").strip() or "personal"
    msg = f"pv-v1|{task_id}|{ten}|{exp}".encode("utf-8")
    esperado = hmac.new(pepper, msg, hashlib.sha256).hexdigest()
    return hmac.compare_digest(partes[2], esperado)


class ErrorPreviewGCP(RuntimeError):
    pass


def _normalizar_rutas(rutas_o_archivos) -> list[str]:
    rutas: list[str] = []
    for item in rutas_o_archivos or ():
        if isinstance(item, dict):
            r = str(item.get("ruta") or "")
        else:
            r = str(item or "")
        limpia = r.replace("\\", "/").strip("/")
        if limpia:
            rutas.append(limpia)
    return rutas


def clasificar_tipo_preview(rutas_o_archivos) -> str:
    """Clasifica los artefactos de una tarea en 'fullstack', 'api', 'frontend' o ''."""
    rutas = [r.casefold() for r in _normalizar_rutas(rutas_o_archivos)]
    if not rutas:
        return ""
    tiene_html = any(r.endswith((".html", ".htm")) for r in rutas)
    tiene_backend = any(r in ENTRYPOINTS_BACKEND for r in rutas)
    if tiene_backend and tiene_html:
        return "fullstack"
    if tiene_backend:
        return "api"
    if tiene_html:
        return "frontend"
    return ""


def es_proyecto_previsualizable(rutas_o_archivos) -> bool:
    return bool(clasificar_tipo_preview(rutas_o_archivos))


def nombre_servicio_preview(task_id: str) -> str:
    """Genera un identificador DNS válido y determinista (<25 chars) para Cloud Run Services."""
    resumen = hashlib.sha256(str(task_id).encode("utf-8")).hexdigest()[:14]
    return f"or27-prev-{resumen}"


def obtener_id_token_oidc(audience_uri: str, *, forzar_refresco: bool = False) -> str:
    """Emite en memoria (vía DPAPI, sin archivos en disco) un OIDC ID Token para invocar Cloud Run privado."""
    aud = audience_uri.rstrip("/")
    ahora = time.monotonic()
    with _OIDC_LOCK:
        if not forzar_refresco and aud in _OIDC_CACHE:
            tok, exp = _OIDC_CACHE[aud]
            if ahora < exp:
                return tok

    from google.auth.transport.requests import Request
    from google.oauth2 import service_account

    info_sa = seguridad_gcp.cargar_secreto_gcp()
    creds = service_account.IDTokenCredentials.from_service_account_info(info_sa, target_audience=aud)
    creds.refresh(Request())
    if not creds.token:
        raise ErrorPreviewGCP("No se pudo obtener un OIDC ID Token para el servicio privado de Cloud Run.")

    with _OIDC_LOCK:
        _OIDC_CACHE[aud] = (creds.token, time.monotonic() + _TTL_OIDC_S)
    return creds.token


def _esperar_operacion_run(sesion, op_name: str, plazo_s: float = 150.0) -> dict:
    if not op_name:
        return {}
    fin = time.monotonic() + plazo_s
    url = f"https://run.googleapis.com/v2/{op_name.lstrip('/')}"
    while time.monotonic() < fin:
        resp = sesion.get(url, timeout=20)
        if resp.status_code >= 400:
            raise ErrorPreviewGCP(f"Error consultando operación de Cloud Run ({resp.status_code}): {resp.text[:240]}")
        datos = resp.json()
        if datos.get("done"):
            if "error" in datos:
                err = datos["error"]
                raise ErrorPreviewGCP(f"Cloud Run rechazó el despliegue del sandbox: {err.get('message') or err}")
            return datos
        time.sleep(1.5)
    raise ErrorPreviewGCP("Se agotó el tiempo esperando a que Cloud Run activara la revisión del sandbox.")


def _sondear_salud_preview(service_uri: str) -> str:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    fin = time.monotonic() + 25.0
    ultimo_err = ""
    while time.monotonic() < fin:
        try:
            tok = obtener_id_token_oidc(service_uri)
            req = urllib.request.Request(
                f"{service_uri.rstrip('/')}/_or27_health",
                method="GET",
                headers={"Authorization": f"Bearer {tok}", "Accept": "application/json"},
            )
            with opener.open(req, timeout=8) as resp:
                datos = json.loads(resp.read().decode("utf-8", "replace"))
                if resp.status == 200 and datos.get("ok"):
                    return str(datos.get("motor") or "Cloud Run Sandbox")
        except Exception as exc:
            ultimo_err = str(exc)
        time.sleep(1.0)
    return f"Cloud Run Sandbox ({ultimo_err[:80]})" if ultimo_err else "Cloud Run Sandbox"


def desplegar_preview(
    task_id: str,
    archivos: list[dict],
    *,
    turno: int = 1,
    contiene_sensibles: bool = False,
    strict_region: str = "",
) -> dict:
    """Empaqueta los artefactos de la tarea y despliega un Cloud Run Service privado (--no-allow-unauthenticated, scale-to-zero).

    Si la app solicita PostgreSQL y Neon está configurado (sin PII ni strict_region), aprovisiona una rama
    efímera Copy-on-Write (`<500 ms`, `schema-only`, `expires_at` 24 h) e inyecta `DATABASE_URL` al contenedor.
    """
    if not archivos:
        raise ErrorPreviewGCP("La tarea no contiene archivos para desplegar en el sandbox.")
    tipo = clasificar_tipo_preview(archivos)
    if not tipo:
        raise ErrorPreviewGCP("Los archivos de la tarea no contienen una aplicación web ni API previsualizable.")

    ok_cfg, cfg, detalle = gcp_ejecucion.gcp_runner_disponible()
    if not ok_cfg or cfg is None:
        raise ErrorPreviewGCP(detalle)

    try:
        zip_bytes, sha_in = artefactos.empaquetar_zip_determinista(archivos)
    except artefactos.ErrorArtefacto as exc:
        raise ErrorPreviewGCP(str(exc)) from exc

    service_name = nombre_servicio_preview(task_id)
    blob_app = f"previews/{service_name}/app.zip"
    blob_db = f"previews/{service_name}/db.sqlite3"

    if task_id:
        eventos.BUS.emitir(
            task_id,
            "SANDBOX_STATE",
            {"state": "desplegando_preview", "lane": "cloud_run_preview", "service": service_name},
            turno=turno,
            actor="cloud-run",
        )

    with tempfile.TemporaryDirectory(prefix="or27-prev-stage-") as tmp:
        ruta_zip = Path(tmp) / "app.zip"
        ruta_zip.write_bytes(zip_bytes)
        gcp_storage.subir_artefacto(ruta_zip, blob_app, content_type="application/zip")

    existe_db = False
    try:
        cliente_gcs, _ = gcp_storage._cliente_gcs()
        existe_db = cliente_gcs.bucket(cfg.bucket).blob(blob_db).exists()
    except Exception:
        existe_db = False

    url_input = gcp_storage.url_firmada_v4(blob_app, metodo="GET", minutos=60)
    url_db_get = gcp_storage.url_firmada_v4(blob_db, metodo="GET", minutos=60) if existe_db else ""
    url_db_put = gcp_storage.url_firmada_v4(blob_db, metodo="PUT", minutos=60, content_type="application/octet-stream")

    env_contenedor = [
        {"name": "OR27_INPUT_URL", "value": url_input},
        {"name": "OR27_INPUT_SHA256", "value": sha_in},
        {"name": "OR27_DB_GET_URL", "value": url_db_get},
        {"name": "OR27_DB_PUT_URL", "value": url_db_put},
        {"name": "OR27_DEPLOY_NONCE", "value": f"t{turno}-{int(time.time())}"},
    ]
    meta_neon_branch = None
    try:
        from . import neon_integracion

        if (
            not contiene_sensibles
            and not (strict_region or "").strip()
            and neon_integracion.proyecto_requiere_postgres(archivos)
            and neon_integracion.neon_disponible()
        ):
            rama = neon_integracion.aprovisionar_rama_efimera_app(task_id, ttl_horas=24, schema_only=True)
            env_contenedor.append({"name": "DATABASE_URL", "value": rama["connection_uri_interna"]})
            meta_neon_branch = {
                "branch_id": rama["branch_id"],
                "branch_name": rama["branch_name"],
                "expires_at": rama["expires_at"],
                "dsn_enmascarado": rama["dsn_enmascarado"],
                "latencia_creacion_ms": rama["latencia_creacion_ms"],
                "scale_to_zero": True,
            }
    except Exception:
        meta_neon_branch = None

    meta_upstash = None
    try:
        from . import upstash_integracion
        import urllib.parse as _uparse

        if (
            not contiene_sensibles
            and not (strict_region or "").strip()
            and upstash_integracion.proyecto_requiere_upstash(archivos)
            and upstash_integracion.upstash_disponible()
        ):
            cred_up = upstash_integracion.obtener_credencial_upstash()
            ns_up = upstash_integracion.namespace_redis_tarea(task_id)
            # U-4.5 / A5: Jamás inyectar tokens maestros de cuenta completa (UPSTASH_REDIS_REST_TOKEN / QSTASH_TOKEN)
            # directamente al contenedor que ejecuta código arbitrario generado por el LLM.
            env_contenedor.append({"name": "UPSTASH_REDIS_NAMESPACE", "value": ns_up})
            meta_upstash = {
                "namespace": ns_up,
                "redis_host": _uparse.urlsplit(cred_up["redis_rest_url"]).hostname or "",
                "credencial_maestra_inyectada": False,
                "qstash_habilitado": False,
            }
    except Exception:
        meta_upstash = None

    sesion = gcp_ejecucion._sesion_autorizada()
    parent = f"projects/{cfg.project_id}/locations/{cfg.region}"
    service_full = f"{parent}/services/{service_name}"

    labels_svc = {
        "or27-role": "preview-sandbox",
        "or27-turno": str(int(turno or 1)),
        "or27-task-slug": re.sub(r"[^a-z0-9_-]+", "-", (task_id or "task").casefold()).strip("-")[:63] or "task",
    }
    if meta_neon_branch and meta_neon_branch.get("branch_id"):
        bid_lbl = re.sub(r"[^a-z0-9_-]+", "-", str(meta_neon_branch["branch_id"]).casefold()).strip("-")[:63]
        if bid_lbl:
            labels_svc["or27-neon-branch"] = bid_lbl

    cuerpo_servicio = {
        "description": f"OR27 Preview Sandbox privado (tarea {task_id})",
        "ingress": "INGRESS_TRAFFIC_ALL",
        "labels": labels_svc,
        "template": {
            "serviceAccount": cfg.runner_sa,
            "timeout": "300s",
            "maxInstanceRequestConcurrency": 40,
            "scaling": {
                "minInstanceCount": 0,
                "maxInstanceCount": 1,
            },
            "containers": [
                {
                    "image": cfg.runner_image,
                    "command": ["/opt/or27-tools/bin/python"],
                    "args": ["-X", "utf8", "-B", "/opt/or27/preview_server.py"],
                    "ports": [{"name": "http1", "containerPort": 8080}],
                    "resources": {
                        "limits": {"cpu": "1", "memory": "1Gi"},
                        "cpuIdle": True,
                        "startupCpuBoost": True,
                    },
                    "env": env_contenedor,
                }
            ],
        },
    }

    resp_get = sesion.get(f"https://run.googleapis.com/v2/{service_full}", timeout=20)
    if resp_get.status_code == 404:
        resp_mut = sesion.post(
            f"https://run.googleapis.com/v2/{parent}/services?serviceId={service_name}",
            json=cuerpo_servicio,
            timeout=30,
        )
    elif resp_get.status_code == 200:
        resp_mut = sesion.patch(
            f"https://run.googleapis.com/v2/{service_full}",
            json=cuerpo_servicio,
            timeout=30,
        )
    else:
        raise ErrorPreviewGCP(f"Cloud Run devolvió HTTP {resp_get.status_code} al consultar el sandbox.")

    if resp_mut.status_code >= 400:
        raise ErrorPreviewGCP(f"Cloud Run rechazó crear/actualizar el sandbox ({resp_mut.status_code}): {resp_mut.text[:300]}")

    op = resp_mut.json()
    _esperar_operacion_run(sesion, op.get("name", ""))

    resp_svc = sesion.get(f"https://run.googleapis.com/v2/{service_full}", timeout=20)
    if resp_svc.status_code != 200:
        raise ErrorPreviewGCP("El servicio de Cloud Run se creó pero no pudo describirse.")
    uri = (resp_svc.json().get("uri") or "").rstrip("/")
    if not uri.startswith("https://"):
        raise ErrorPreviewGCP("Cloud Run no asignó una URL HTTPS al sandbox privado.")

    motor_detectado = _sondear_salud_preview(uri)

    if task_id:
        eventos.BUS.emitir(
            task_id,
            "SANDBOX_STATE",
            {"state": "preview_activo", "lane": "cloud_run_preview", "service": service_name, "motor": motor_detectado},
            turno=turno,
            actor="cloud-run",
        )

    return {
        "estado": "activo",
        "service_name": service_name,
        "service_uri": uri,
        "tipo": tipo,
        "motor_detectado": motor_detectado,
        "privado_iam": True,
        "scale_to_zero": True,
        "local_url": url_preview_local(task_id, ""),
        "console_url": url_preview_local(task_id, "_or27_console"),
        "docs_url": url_preview_local(task_id, "docs"),
        "sha256_paquete": sha_in,
        "neon_branch": meta_neon_branch,
        "upstash_redis": meta_upstash,
        "turno": int(turno or 1),
        "actualizado": time.time(),
    }


def destruir_preview(
    task_id: str,
    *,
    turno: int = 1,
    neon_branch_id: str = "",
    limpiar_upstash_redis: bool = False,
) -> dict:
    """Elimina el Cloud Run Service privado, destruye la rama efímera de Neon, limpia claves Redis y borra objetos GCS."""
    ok_cfg, cfg, detalle = gcp_ejecucion.gcp_runner_disponible()
    if not ok_cfg or cfg is None:
        raise ErrorPreviewGCP(detalle)

    service_name = nombre_servicio_preview(task_id)
    service_full = f"projects/{cfg.project_id}/locations/{cfg.region}/services/{service_name}"
    sesion = gcp_ejecucion._sesion_autorizada()

    eliminado_servicio = False
    resp_del = sesion.delete(f"https://run.googleapis.com/v2/{service_full}", timeout=30)
    if resp_del.status_code == 404:
        eliminado_servicio = False
    elif resp_del.status_code < 400:
        op = resp_del.json()
        _esperar_operacion_run(sesion, op.get("name", ""), plazo_s=90.0)
        eliminado_servicio = True
    else:
        raise ErrorPreviewGCP(f"No se pudo eliminar el sandbox en Cloud Run ({resp_del.status_code}).")

    gcp_ejecucion._borrar_blobs_staging(
        cfg,
        [f"previews/{service_name}/app.zip", f"previews/{service_name}/db.sqlite3"],
    )

    rama_neon_eliminada = False
    if (neon_branch_id or "").strip():
        try:
            from . import neon_integracion

            neon_integracion.eliminar_rama_efimera_app(neon_branch_id)
            rama_neon_eliminada = True
        except Exception:
            rama_neon_eliminada = False

    claves_redis_eliminadas = 0
    if limpiar_upstash_redis:
        try:
            from . import upstash_integracion

            rep_up = upstash_integracion.limpiar_namespace_redis_tarea(task_id)
            claves_redis_eliminadas = int(rep_up.get("claves_eliminadas") or 0)
        except Exception:
            claves_redis_eliminadas = 0

    if task_id:
        eventos.BUS.emitir(
            task_id,
            "SANDBOX_STATE",
            {"state": "limpio", "lane": "cloud_run_preview", "service": service_name},
            turno=turno,
            actor="cloud-run",
        )

    return {
        "estado": "detenido",
        "service_name": service_name,
        "eliminado_cloud_run": eliminado_servicio,
        "eliminada_rama_neon": rama_neon_eliminada,
        "claves_upstash_eliminadas": claves_redis_eliminadas,
        "actualizado": time.time(),
    }


def reescribir_html_preview(html_bytes: bytes, task_id: str) -> bytes:
    """Inyecta <base> y shim fetch/XHR para que rutas raíz (/api, /openapi.json, /static) funcionen bajo /preview/{tid}/."""
    try:
        texto = html_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return html_bytes

    if "data-or27-preview-shim" in texto:
        return html_bytes

    prefijo = f"/preview/{task_id}"
    # Reescribir atributos HTML con rutas relativas a la raíz (/foo -> /preview/{tid}/foo)
    patron_attr = re.compile(r'(\b(?:href|src|action)\s*=\s*)(["\'])/(?!/|preview/)([^"\']*)\2', re.IGNORECASE)
    texto = patron_attr.sub(rf"\1\2{prefijo}/\3\2", texto)

    # Reescribir referencias directas a /openapi.json en Swagger UI / ReDoc
    patron_openapi = re.compile(r"""(\burl\s*:\s*)(['"])/openapi\.json\2""")
    texto = patron_openapi.sub(rf"\1\2{prefijo}/openapi.json\2", texto)

    prefijo_json = json.dumps(prefijo)
    shim = (
        f'<base href="{prefijo}/">'
        f"<script data-or27-preview-shim>"
        f"(()=>{{const P={prefijo_json};"
        f"const rw=u=>{{if(typeof u==='string'){{if(u.startsWith('/')&&!u.startsWith('//')&&!u.startsWith(P+'/')&&u!==P)return P+u;"
        f"try{{const o=new URL(u,location.origin);if(o.origin===location.origin&&!o.pathname.startsWith(P+'/')&&o.pathname!==P)"
        f"return P+o.pathname+o.search+o.hash;}}catch(_){{}}}}return u;}};"
        f"const f0=window.fetch;if(f0)window.fetch=function(i,init){{"
        f"if(typeof i==='string')return f0.call(this,rw(i),init);"
        f"if(i instanceof URL)return f0.call(this,rw(i.toString()),init);"
        f"if(i instanceof Request){{const nu=rw(i.url);if(nu!==i.url)i=new Request(nu,i);}}"
        f"return f0.call(this,i,init);}};"
        f"const x0=XMLHttpRequest.prototype.open;"
        f"XMLHttpRequest.prototype.open=function(m,u,...r){{return x0.call(this,m,rw(u),...r);}};"
        f"}})();</script>"
    )

    m_head = re.search(r"<head(?:\s[^>]*)?>", texto, re.IGNORECASE)
    if m_head:
        pos = m_head.end()
        texto = texto[:pos] + shim + texto[pos:]
    else:
        texto = shim + texto
    return texto.encode("utf-8")


class _SinRedirecciones(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _reescribir_location(loc: str, service_uri: str, task_id: str) -> str:
    prefijo = f"/preview/{task_id}"
    base_srv = service_uri.rstrip("/")
    if loc.startswith(base_srv + "/"):
        return prefijo + loc[len(base_srv) :]
    if loc == base_srv:
        return prefijo + "/"
    if loc.startswith("/") and not loc.startswith("//") and not loc.startswith(prefijo + "/"):
        return prefijo + loc
    return loc


def _filtrar_cookie_entrante(valor_cookie: str) -> str:
    """Elimina la cookie anti-CSRF interna de OR27 antes de reenviar cookies de sesión propias de la app."""
    partes = []
    for trozo in (valor_cookie or "").split(";"):
        limpio = trozo.strip()
        if not limpio:
            continue
        nombre = limpio.split("=", 1)[0].strip().lower()
        if nombre == "or27_csrf":
            continue
        partes.append(limpio)
    return "; ".join(partes)


def _acotar_set_cookie_preview(valor_set_cookie: str, task_id: str) -> str | None:
    """Acota cualquier cookie emitida por la app del sandbox estrictamente a Path=/preview/{tid}/."""
    trozos = [p.strip() for p in (valor_set_cookie or "").split(";") if p.strip()]
    if not trozos or "=" not in trozos[0]:
        return None
    par_principal = trozos[0]
    nombre = par_principal.split("=", 1)[0].strip().lower()
    if nombre == "or27_csrf":
        return None
    atributos = [
        a for a in trozos[1:]
        if not a.lower().startswith(("path=", "domain=", "samesite="))
    ]
    atributos.append(f"Path=/preview/{task_id}/")
    atributos.append("SameSite=Strict")
    return "; ".join([par_principal, *atributos])


def refrescar_urls_firmadas_preview_si_expiradas(
    task_id: str,
    meta_preview: dict,
    *,
    umbral_edad_s: float = 45 * 60,
) -> dict:
    """Renueva las Signed URLs V4 (TTL 60 min) en Cloud Run si la instancia escalada a cero despierta tras >45 min (U-4.5)."""
    if not isinstance(meta_preview, dict) or meta_preview.get("estado") != "activo":
        return meta_preview
    edad = time.time() - float(meta_preview.get("actualizado") or 0.0)
    if edad < float(umbral_edad_s):
        return meta_preview
    ok_cfg, cfg, _ = gcp_ejecucion.gcp_runner_disponible()
    if not ok_cfg or cfg is None:
        return meta_preview
    service_name = str(meta_preview.get("service_name") or nombre_servicio_preview(task_id))
    blob_app = f"previews/{service_name}/app.zip"
    blob_db = f"previews/{service_name}/db.sqlite3"
    try:
        url_input = gcp_storage.url_firmada_v4(blob_app, metodo="GET", minutos=60)
        url_db_put = gcp_storage.url_firmada_v4(blob_db, metodo="PUT", minutos=60, content_type="application/octet-stream")
        existe_db = False
        try:
            cli_gcs, _ = gcp_storage._cliente_gcs()
            existe_db = cli_gcs.bucket(cfg.bucket).blob(blob_db).exists()
        except Exception:
            existe_db = False
        url_db_get = gcp_storage.url_firmada_v4(blob_db, metodo="GET", minutos=60) if existe_db else ""

        sesion = gcp_ejecucion._sesion_autorizada()
        service_full = f"projects/{cfg.project_id}/locations/{cfg.region}/services/{service_name}"
        r_get = sesion.get(f"https://run.googleapis.com/v2/{service_full}", timeout=15)
        if r_get.status_code != 200:
            return meta_preview
        actual_svc = r_get.json()
        conts = ((actual_svc.get("template") or {}).get("containers")) or []
        if not conts:
            return meta_preview
        nuevas_vars = {"OR27_INPUT_URL": url_input, "OR27_DB_GET_URL": url_db_get, "OR27_DB_PUT_URL": url_db_put}
        env_existente = [e for e in (conts[0].get("env") or []) if isinstance(e, dict) and e.get("name") not in nuevas_vars]
        for k_e, v_e in nuevas_vars.items():
            env_existente.append({"name": k_e, "value": v_e})
        conts[0]["env"] = env_existente
        r_patch = sesion.patch(
            f"https://run.googleapis.com/v2/{service_full}?updateMask=template.containers",
            json={"template": actual_svc["template"]},
            timeout=25,
        )
        if r_patch.status_code < 400:
            _esperar_operacion_run(sesion, r_patch.json().get("name", ""), plazo_s=90.0)
            copia = dict(meta_preview)
            copia["actualizado"] = time.time()
            copia["urls_firmadas_refrescadas"] = True
            return copia
    except Exception:
        return meta_preview
    return meta_preview


def proxificar_peticion_preview(
    service_uri: str,
    metodo: str,
    subpath: str,
    query: str,
    headers_entrantes: dict[str, str],
    cuerpo: bytes | None,
    task_id: str,
) -> tuple[int, dict[str, str], bytes]:
    """Reenvía una petición local autenticada al Cloud Run Service privado usando OIDC ID Token."""
    base_srv = service_uri.rstrip("/")
    ruta_remota = "/" + (subpath or "").lstrip("/")
    if query:
        ruta_remota += "?" + query
    url_remota = base_srv + ruta_remota

    cabeceras_base: dict[str, str] = {}
    for k, v in (headers_entrantes or {}).items():
        kl = k.lower()
        if kl in (
            "host",
            "connection",
            "content-length",
            "transfer-encoding",
            "accept-encoding",
            "x-or27-token",
            "x-or27-admin-token",
            "x-or27-virtual-key",
            "x-or27-subagent-hmac",
        ):
            continue
        if kl == "cookie":
            filtrada = _filtrar_cookie_entrante(v)
            if filtrada:
                cabeceras_base["Cookie"] = filtrada
            continue
        if kl == "authorization":
            # Preservar el Authorization propio de la app del usuario (JWT/Basic) sin chocar con IAM de Cloud Run
            cabeceras_base["X-OR27-App-Authorization"] = v
        else:
            cabeceras_base[k] = v

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _SinRedirecciones())

    def _enviar(forzar_refresco: bool = False) -> tuple[int, list[tuple[str, str]], bytes]:
        tok = obtener_id_token_oidc(base_srv, forzar_refresco=forzar_refresco)
        hdrs = dict(cabeceras_base)
        hdrs["Authorization"] = f"Bearer {tok}"
        req = urllib.request.Request(
            url_remota,
            data=cuerpo if metodo.upper() not in ("GET", "HEAD") else None,
            method=metodo.upper(),
            headers=hdrs,
        )
        try:
            with opener.open(req, timeout=60) as resp:
                return resp.status, list(resp.headers.items()), resp.read()
        except urllib.error.HTTPError as exc:
            raw_err = exc.read() if exc.fp else b""
            hdr_err = list(exc.headers.items()) if exc.headers else []
            return exc.code, hdr_err, raw_err

    status, resp_header_pairs, resp_body = _enviar(forzar_refresco=False)
    if status == 401 and "www-authenticate" in {k.lower() for k, _ in resp_header_pairs}:
        status, resp_header_pairs, resp_body = _enviar(forzar_refresco=True)

    limpias: dict[str, str] = {}
    cookies_acotadas: list[str] = []
    content_type = "application/octet-stream"
    for k, v in resp_header_pairs:
        kl = k.lower()
        if kl == "content-type":
            content_type = v
            limpias["Content-Type"] = v
        elif kl == "location":
            limpias["Location"] = _reescribir_location(v, base_srv, task_id)
        elif kl == "set-cookie":
            acotada = _acotar_set_cookie_preview(v, task_id)
            if acotada:
                cookies_acotadas.append(acotada)
                limpias["Set-Cookie"] = acotada
        elif kl in ("cache-control", "x-request-id", "www-authenticate", "access-control-allow-origin"):
            limpias[k] = v
    if len(cookies_acotadas) > 1:
        limpias["X-OR27-Set-Cookie-Multi"] = json.dumps(cookies_acotadas)

    if "text/html" in content_type.lower() and metodo.upper() != "HEAD":
        resp_body = reescribir_html_preview(resp_body, task_id)

    limpias["Content-Security-Policy"] = CSP_SANDBOX_PREVIEW
    limpias["X-Content-Type-Options"] = "nosniff"
    limpias["Referrer-Policy"] = "no-referrer"
    limpias["Cross-Origin-Resource-Policy"] = "cross-origin"
    return status, limpias, resp_body


def _parsear_iso_timestamp(ts_str: str) -> float:
    from datetime import datetime, timezone

    s = str(ts_str or "").strip()
    if not s:
        return 0.0
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except ValueError:
        return 0.0


def recolectar_previews_expirados(max_edad_segundos: int = 7200, *, dry_run: bool = False) -> dict:
    """Recolector paginado de servicios Cloud Run `or27-prev-*` inactivos, blobs GCS, ramas Neon y claves Upstash (`E4`)."""
    ok_cfg, cfg, detalle = gcp_ejecucion.gcp_runner_disponible()
    if not ok_cfg or cfg is None:
        return {
            "disponible": False,
            "detalle": detalle,
            "inspeccionados": 0,
            "eliminados": [],
            "conservados": [],
            "ramas_neon_eliminadas": [],
            "claves_upstash_eliminadas": 0,
        }

    plazo = max(60, int(max_edad_segundos or 7200))
    ahora = time.time()
    parent = f"projects/{cfg.project_id}/locations/{cfg.region}"
    sesion = gcp_ejecucion._sesion_autorizada()
    servicios: list[dict] = []
    page_token = ""
    paginas = 0
    while paginas < 25:
        url_list = f"https://run.googleapis.com/v2/{parent}/services"
        if page_token:
            url_list += "?" + urllib.parse.urlencode({"pageToken": page_token})
        resp = sesion.get(url_list, timeout=30)
        if resp.status_code >= 400:
            raise ErrorPreviewGCP(f"No se pudieron listar servicios Cloud Run ({resp.status_code}): {resp.text[:240]}")
        payload_list = resp.json() or {}
        servicios.extend(payload_list.get("services") or [])
        paginas += 1
        next_tok = str(payload_list.get("nextPageToken") or "").strip()
        if not next_tok or next_tok == page_token:
            break
        page_token = next_tok

    eliminados: list[str] = []
    conservados: list[str] = []
    errores: list[str] = []
    ramas_neon_eliminadas: list[str] = []
    claves_upstash_eliminadas = 0

    for svc in servicios:
        full_name = str(svc.get("name") or "")
        short_name = full_name.rsplit("/", 1)[-1]
        labels = svc.get("labels") or {}
        if not short_name.startswith("or27-prev-") and labels.get("or27-role") != "preview-sandbox":
            continue
        ts_ref = _parsear_iso_timestamp(str(svc.get("updateTime") or svc.get("createTime") or ""))
        edad_s = (ahora - ts_ref) if ts_ref > 0 else (plazo + 1)
        if edad_s < plazo:
            conservados.append(short_name)
            continue
        if dry_run:
            eliminados.append(short_name)
            continue

        m_tid = re.search(r"\(tarea\s+([A-Za-z0-9_.-]{3,90})\)", str(svc.get("description") or ""))
        tid_asoc = (
            m_tid.group(1)
            if m_tid
            else str(labels.get("or27-task-slug") or short_name.removeprefix("or27-prev-") or "")
        )
        neon_bid = str(labels.get("or27-neon-branch") or "").strip()
        if tid_asoc and not neon_bid:
            try:
                from . import estado as _db

                t_loc = _db.obtener(tid_asoc)
                prev_loc = ((t_loc.get("flujo") or {}).get("preview")) or {}
                neon_bid = str((prev_loc.get("neon_branch") or {}).get("branch_id") or "").strip()
            except Exception:
                pass

        try:
            resp_del = sesion.delete(f"https://run.googleapis.com/v2/{full_name}", timeout=30)
            if resp_del.status_code < 400 or resp_del.status_code == 404:
                gcp_ejecucion._borrar_blobs_staging(
                    cfg,
                    [f"previews/{short_name}/app.zip", f"previews/{short_name}/db.sqlite3"],
                )
                eliminados.append(short_name)
                if neon_bid:
                    try:
                        from . import neon_integracion

                        if neon_integracion.neon_disponible():
                            neon_integracion.eliminar_rama_efimera_app(neon_bid)
                            ramas_neon_eliminadas.append(neon_bid)
                    except Exception:
                        pass
                if tid_asoc:
                    try:
                        from . import upstash_integracion

                        if upstash_integracion.upstash_disponible():
                            rep_up = upstash_integracion.limpiar_namespace_redis_tarea(tid_asoc)
                            claves_upstash_eliminadas += int(rep_up.get("claves_eliminadas") or 0)
                    except Exception:
                        pass
            else:
                errores.append(f"{short_name}: HTTP {resp_del.status_code}")
        except Exception as exc:
            errores.append(f"{short_name}: {exc}")

    return {
        "disponible": True,
        "dry_run": bool(dry_run),
        "max_edad_segundos": plazo,
        "paginas_cloud_run": paginas,
        "inspeccionados": len(eliminados) + len(conservados) + len(errores),
        "eliminados": eliminados,
        "conservados": conservados,
        "ramas_neon_eliminadas": ramas_neon_eliminadas,
        "claves_upstash_eliminadas": claves_upstash_eliminadas,
        "errores": errores,
    }
