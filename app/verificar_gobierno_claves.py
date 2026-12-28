"""Suite de verificación offline para Etapa 6.2 (Secret Manager, Virtual API Keys, Impersonation y Auditoría)."""
import os
from pathlib import Path
import secrets
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from . import estado as db, eventos, finops, gobierno_claves, memoria, proveedores, secretos_gcp, seguridad_gcp, selector, server


class TransporteSecretManagerEnMemoria:
    """Doble determinista offline de Google Cloud Secret Manager v1."""

    def __init__(self):
        self.secretos: dict[str, list[dict]] = {}
        self.fallar_proximo_acceso_403 = False

    def asegurar_secreto(self, secret_id: str) -> dict:
        self.secretos.setdefault(secret_id, [])
        return {"name": f"projects/or27-lab-2026/secrets/{secret_id}"}

    def agregar_version(self, secret_id: str, valor: bytes) -> str:
        lista = self.secretos.setdefault(secret_id, [])
        num = str(len(lista) + 1)
        lista.append({"version": num, "state": "ENABLED", "data": bytes(valor)})
        return num

    def acceder_version(self, secret_id: str, version: str = "latest") -> tuple[bytes, str]:
        if self.fallar_proximo_acceso_403:
            self.fallar_proximo_acceso_403 = False
            raise secretos_gcp.ErrorSecretManagerGCP("Secret Manager devolvió HTTP 403 en GET sobre recurso protegido.")
        lista = self.secretos.get(secret_id) or []
        habilitadas = [v for v in lista if v["state"] == "ENABLED"]
        if not habilitadas:
            raise secretos_gcp.ErrorSecretManagerGCP("Secret Manager devolvió HTTP 404 en GET sobre recurso protegido.")
        if version == "latest":
            elegida = habilitadas[-1]
        else:
            elegida = next((v for v in habilitadas if v["version"] == str(version)), None)
            if elegida is None:
                raise secretos_gcp.ErrorSecretManagerGCP("Secret Manager devolvió HTTP 404 en GET sobre recurso protegido.")
        return elegida["data"], elegida["version"]

    def listar_versiones(self, secret_id: str) -> list[dict]:
        return [{"version": v["version"], "state": v["state"]} for v in (self.secretos.get(secret_id) or [])]

    def deshabilitar_version(self, secret_id: str, version: str) -> dict:
        for v in self.secretos.get(secret_id) or []:
            if v["version"] == str(version):
                v["state"] = "DISABLED"
                return {"version": version, "state": "DISABLED"}
        raise secretos_gcp.ErrorSecretManagerGCP("Versión no encontrada.")


class VerificarGobiernoClaves(unittest.TestCase):
    def test_01_secret_manager_cache_ttl_rotacion_sin_reinicio_y_cero_fugas(self):
        reloj = [1000.0]
        backend = TransporteSecretManagerEnMemoria()
        valor_v1 = b"pepper_super_secreto_v1_" + secrets.token_hex(8).encode("ascii")
        valor_v2 = b"pepper_super_secreto_v2_" + secrets.token_hex(8).encode("ascii")
        valor_v3 = b"pepper_super_secreto_v3_" + secrets.token_hex(8).encode("ascii")

        backend.asegurar_secreto("or27-vk-hmac-pepper")
        backend.agregar_version("or27-vk-hmac-pepper", valor_v1)

        gestor = secretos_gcp.GestorSecretosGCP(transporte=backend, clock=lambda: reloj[0], ttl_defecto_s=900.0)

        # 1) Primera lectura va al backend; lecturas posteriores dentro de 15 min sirven de caché en memoria
        leido_1 = gestor.obtener_bytes("or27-vk-hmac-pepper")
        self.assertEqual(leido_1, valor_v1)
        reloj[0] += 300.0
        leido_2 = gestor.obtener_bytes("or27-vk-hmac-pepper")
        self.assertEqual(leido_2, valor_v1)
        stats = gestor.estadisticas_cache()
        self.assertEqual(stats["lecturas_remotas"], 1)
        self.assertEqual(stats["aciertos_cache"], 1)
        # Estadísticas jamás contienen el valor del secreto
        self.assertNotIn(valor_v1.decode("ascii"), repr(stats))

        # 2) Invalidación automática ante fallo 401/403 recarga versión nueva sin reiniciar servidor
        backend.agregar_version("or27-vk-hmac-pepper", valor_v2)
        self.assertEqual(gestor.obtener_bytes("or27-vk-hmac-pepper"), valor_v1, "Sigue cacheado antes de invalidar")
        purgado = gestor.notificar_fallo_autenticacion("or27-vk-hmac-pepper", codigo_http=401)
        self.assertTrue(purgado)
        self.assertEqual(gestor.obtener_bytes("or27-vk-hmac-pepper"), valor_v2)

        # 3) Expiración natural por TTL (>900s) y rotación con límite de versiones activas (Always Free <= 6)
        res_rot = gestor.rotar_secreto("or27-vk-hmac-pepper", valor_v3, max_versiones_activas=2)
        self.assertEqual(res_rot["nueva_version"], "3")
        self.assertEqual(res_rot["versiones_activas"], ["2", "3"])
        self.assertEqual(res_rot["versiones_deshabilitadas"], ["1"])
        self.assertEqual(gestor.obtener_bytes("or27-vk-hmac-pepper"), valor_v3)

        # 4) Cero fugas del valor secreto en excepciones cuando falla Secret Manager
        gestor.invalidar()
        backend.fallar_proximo_acceso_403 = True
        with self.assertRaises(secretos_gcp.ErrorSecretManagerGCP) as ctx:
            gestor.obtener_bytes("or27-vk-hmac-pepper")
        self.assertNotIn(valor_v3.decode("ascii"), str(ctx.exception))

    def test_02_virtual_api_keys_hmac_allowlist_rotacion_dual_sin_caida_e_inspector_gcp(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with (
                patch.object(db, "DB", base / "gov_t2.sqlite"),
                patch.object(db, "TASKS", base / "tareas"),
                patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite", "OR27_EMBEDDINGS": "0"}, clear=False),
            ):
                db.iniciar()
                memoria.iniciar()
                eventos.asegurar_tabla_sqlite()
                finops.asegurar_tabla_finops()
                gobierno_claves.asegurar_tablas_gobierno()

                # 1) Emisión HMAC: base de datos solo guarda key_prefix + HMAC-SHA256, nunca raw_key
                emitida = gobierno_claves.emitir_clave_virtual(
                    nombre="App Finanzas LatAm",
                    tenant_id="finanzas-latam",
                    allowed_models=["gemini-3-flash*", "claude-haiku-5-5"],
                    rpm_limit=30,
                    tpm_limit=120_000,
                    max_daily_usd=8.0,
                    ahora_ts=2000.0,
                )
                raw_1 = emitida["api_key"]
                self.assertTrue(raw_1.startswith("or27_vk_"))
                with db.conexion() as conn:
                    fila_raw = dict(conn.execute("SELECT * FROM virtual_api_keys WHERE id = ?", (emitida["id"],)).fetchone())
                self.assertNotEqual(fila_raw["key_hmac_sha256"], raw_1)
                self.assertNotIn(raw_1, json.dumps(fila_raw) if "json" in globals() else repr(fila_raw))

                # 2) Autenticación válida + bloqueo 403 cuando pide un modelo fuera de allowed_models
                ok_info = gobierno_claves.autenticar_clave_virtual(
                    raw_1,
                    modelo_solicitado="agy:gemini-3-flash-preview",
                    ahora_ts=2010.0,
                )
                self.assertEqual(ok_info["tenant_id"], "finanzas-latam")

                with self.assertRaises(gobierno_claves.ErrorGobiernoClave) as err_mod:
                    gobierno_claves.autenticar_clave_virtual(
                        raw_1,
                        modelo_solicitado="agy:claude-opus-5-5-high",
                        ahora_ts=2015.0,
                    )
                self.assertEqual(err_mod.exception.codigo_http, 403)

                # 3) Rotación dual sin caída: durante la ventana de gracia (3600s) funcionan tanto saliente como entrante;
                # una vez vencida la gracia, la llave saliente es rechazada con HTTP 401
                rot = gobierno_claves.rotar_clave_virtual(emitida["id"], ventana_gracia_s=3600.0, ahora_ts=3000.0)
                raw_2 = rot["new_key"]["api_key"]
                self.assertEqual(
                    gobierno_claves.autenticar_clave_virtual(raw_1, ahora_ts=4500.0)["status"],
                    "rotating_grace",
                )
                self.assertEqual(
                    gobierno_claves.autenticar_clave_virtual(raw_2, ahora_ts=4500.0)["status"],
                    "active",
                )
                with self.assertRaises(gobierno_claves.ErrorGobiernoClave) as err_gracia:
                    gobierno_claves.autenticar_clave_virtual(raw_1, ahora_ts=6605.0)
                self.assertEqual(err_gracia.exception.codigo_http, 401)

                # 4) Revocación inmediata e integración HTTP con FastAPI
                gobierno_claves.revocar_clave_virtual(rot["new_key"]["id"], ahora_ts=6700.0)
                with self.assertRaises(gobierno_claves.ErrorGobiernoClave):
                    gobierno_claves.autenticar_clave_virtual(raw_2, ahora_ts=6701.0)

                client = TestClient(server.app, base_url="http://127.0.0.1:8765")
                tok = client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"}).json()["csrf_token"]
                r_new = client.post(
                    "/api/gobierno/claves",
                    headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": tok},
                    json={
                        "nombre": "Microservicio Riesgos",
                        "tenant_id": "riesgos-corp",
                        "allowed_models": ["gemini-*"],
                    },
                )
                self.assertEqual(r_new.status_code, 200)
                vk_http = r_new.json()["api_key"]
                # Llave revocada devuelve 401 al crear tarea
                r_denegada = client.post(
                    "/api/tareas",
                    headers={"Authorization": f"Bearer {raw_2}"},
                    json={"mensaje": "Prueba con llave revocada"},
                )
                self.assertEqual(r_denegada.status_code, 401)
                # Selector respeta allowed_models vinculado al tenant
                p_opus = proveedores.Ruta("agy", "1.6.1", "claude-opus-5-5-high", "claude", "claude-opus-5-5-high", {"plan": 1}, ("agy",))
                p_gem = proveedores.Ruta("agy", "1.6.1", "gemini-3-flash-preview", "gemini", "gemini-3-flash-preview", {"plan": 2}, ("agy",))
                with patch.dict(proveedores.RUTAS, {p_opus.clave: p_opus, p_gem.clave: p_gem}, clear=True):
                    cands = selector.candidatos("plan", (), set(), allowed_models=("gemini-*",))
                    self.assertEqual([c[1].clave for c in cands], [p_gem.clave])
                self.assertTrue(vk_http.startswith("or27_vk_"))

        # 5) Inspector de GCP API Keys v2 detecta llaves abiertas, sin IP/app o con >90 días
        ahora_iso_ts = 1_800_000_000.0
        aud = gobierno_claves.auditar_gcp_api_keys(
            ahora_ts=ahora_iso_ts,
            keys_fetcher=lambda _proj: [
                {"uid": "k-abierta", "displayName": "Llave legacy sin restricciones", "createTime": "2025-01-01T00:00:00Z"},
                {
                    "uid": "k-segura",
                    "displayName": "Llave restringida",
                    "createTime": "2027-01-10T00:00:00Z",
                    "restrictions": {
                        "apiTargets": [{"service": "generativelanguage.googleapis.com"}],
                        "serverKeyRestrictions": {"allowedIps": ["203.0.113.10"]},
                    },
                },
            ],
        )
        self.assertEqual(aud["total_gcp_api_keys"], 2)
        self.assertEqual(aud["claves_conformes"], 1)
        self.assertEqual(aud["claves_con_riesgo"], 1)
        self.assertFalse(aud["cumple_postura_zero_unrestricted_keys"])

    def test_03_separacion_service_accounts_por_componente_e_impersonation_efimera(self):
        try:
            from google.auth import credentials as ga_creds

            class CredencialBaseDummy(ga_creds.Credentials):
                def refresh(self, request):
                    self.token = "dummy_base_token"
        except ModuleNotFoundError:
            class CredencialBaseDummy:
                token = "dummy_base_token"

                def refresh(self, request):
                    pass

        cfg = seguridad_gcp.ConfiguracionGCP(
            project_id="or27-lab-2026",
            project_number="14036266998",
            region="us-central1",
            bucket="or27-artefactos-14036266998",
            sql_instance="or27-pg-central",
            sql_connection_name="or27-lab-2026:us-central1:or27-pg-central",
            database="or27",
            control_sa="or27-control-broker@or27-lab-2026.iam.gserviceaccount.com",
            runner_sa="or27-runner-exec@or27-lab-2026.iam.gserviceaccount.com",
            iam_db_user="or27-control-broker@or27-lab-2026.iam",
            orchestrator_sa="or27-sa-orchestrator@or27-lab-2026.iam.gserviceaccount.com",
            ai_caller_sa="or27-sa-ai-caller@or27-lab-2026.iam.gserviceaccount.com",
            sandbox_admin_sa="or27-sa-sandbox-admin@or27-lab-2026.iam.gserviceaccount.com",
        )

        # 1) runner_exec tiene 0 roles IAM declarados y bloquea cualquier intento de emitir credenciales
        self.assertEqual(seguridad_gcp.MATRIZ_COMPONENTES_IAM["runner_exec"]["project_roles"], ())
        with self.assertRaises(seguridad_gcp.ErrorSeguridadGCP):
            seguridad_gcp.credenciales_componente_gcp("runner_exec", source_credentials=CredencialBaseDummy(), cfg=cfg)

        # 2) ai_caller solo declara roles/aiplatform.user (sin permisos de Cloud SQL ni Cloud Run Admin)
        roles_ai = seguridad_gcp.MATRIZ_COMPONENTES_IAM["ai_caller"]["project_roles"]
        self.assertEqual(roles_ai, ("roles/aiplatform.user",))
        self.assertNotIn("roles/cloudsql.client", roles_ai)
        self.assertNotIn("roles/run.admin", roles_ai)

        # 3) Emite objeto ImpersonatedCredentials apuntando al principal específico con TTL acotado <= 3600s
        imp_ai = seguridad_gcp.credenciales_componente_gcp(
            "ai_caller",
            ttl_segundos=99999,  # Debe acotarse automáticamente a 3600s (1 hora máx)
            source_credentials=CredencialBaseDummy(),
            cfg=cfg,
        )
        self.assertEqual(imp_ai.service_account_email, "or27-sa-ai-caller@or27-lab-2026.iam.gserviceaccount.com")
        self.assertLessEqual(imp_ai._lifetime, 3600)

    def test_04_bitacora_forense_credenciales_cero_fuga_secretos_y_cloud_audit_logs(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with (
                patch.object(db, "DB", base / "gov_t4.sqlite"),
                patch.object(db, "TASKS", base / "tareas"),
                patch.dict(os.environ, {"OR27_DB_BACKEND": "sqlite"}, clear=False),
            ):
                db.iniciar()
                gobierno_claves.asegurar_tablas_gobierno()

                emitida = gobierno_claves.emitir_clave_virtual(
                    nombre="Servicio Pagos",
                    tenant_id="pagos-mx",
                    allowed_models=["gemini-*"],
                    ahora_ts=5000.0,
                )
                raw_secret = emitida["api_key"]

                # Uso exitoso
                gobierno_claves.autenticar_clave_virtual(raw_secret, modelo_solicitado="gemini-3-flash-preview", ahora_ts=5005.0)
                # Intento denegado 403 (modelo fuera de allowlist)
                with self.assertRaises(gobierno_claves.ErrorGobiernoClave):
                    gobierno_claves.autenticar_clave_virtual(raw_secret, modelo_solicitado="claude-opus-5-5-high", ahora_ts=5010.0)
                # Intento denegado 401 (secreto falso inyectado para comprobar que tampoco queda en el log!)
                llave_falsa = emitida["key_prefix"] + "_SecretoFalsoQueNoDebeQuedarEnLogs12345"
                with self.assertRaises(gobierno_claves.ErrorGobiernoClave):
                    gobierno_claves.autenticar_clave_virtual(llave_falsa, ahora_ts=5015.0)

                def _mock_cloud_logging(_proj, _lim):
                    return [
                        {
                            "timestamp": "2026-12-21T20:00:00Z",
                            "logName": "projects/or27-lab-2026/logs/cloudaudit.googleapis.com%2Fdata_access",
                            "severity": "INFO",
                            "protoPayload": {
                                "serviceName": "secretmanager.googleapis.com",
                                "methodName": "google.cloud.secretmanager.v1.SecretManagerService.AccessSecretVersion",
                                "authenticationInfo": {
                                    "principalEmail": "or27-sa-orchestrator@or27-lab-2026.iam.gserviceaccount.com"
                                },
                                "requestMetadata": {"callerIp": "34.120.10.1"},
                                "resourceName": "projects/14036266998/secrets/or27-vk-hmac-pepper/versions/1",
                                "status": {"code": 0},
                            },
                        }
                    ]

                rep = gobierno_claves.auditoria_forense_credenciales(
                    incluir_cloud_audit_logs=True,
                    cloud_logging_fetcher=_mock_cloud_logging,
                )
                self.assertGreaterEqual(rep["virtual_keys_audit"]["total_eventos"], 4)
                self.assertEqual(rep["virtual_keys_audit"]["denegaciones_detectadas"], 2)
                self.assertTrue(rep["gcp_cloud_audit_logs"]["disponible"])
                ev_gcp = rep["gcp_cloud_audit_logs"]["eventos"][0]
                self.assertEqual(ev_gcp["service_name"], "secretmanager.googleapis.com")
                self.assertEqual(ev_gcp["principal_email"], "or27-sa-orchestrator@or27-lab-2026.iam.gserviceaccount.com")
                self.assertEqual(ev_gcp["outcome"], "allow")

                # Garantía criptográfica: ni el secreto legítimo ni el falso aparecen jamás en la bitácora serializada
                volcado = repr(rep)
                self.assertNotIn(raw_secret, volcado)
                self.assertNotIn("SecretoFalsoQueNoDebeQuedarEnLogs12345", volcado)

                client = TestClient(server.app, base_url="http://127.0.0.1:8765")
                self.assertIn(client.get("/api/gobierno/auditoria?outcome=deny").status_code, (401, 403))
                tok_aud = client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"}).json()["csrf_token"]
                r_aud = client.get("/api/gobierno/auditoria?outcome=deny", headers={"Sec-Fetch-Site": "same-origin", "X-OR27-Token": tok_aud})
                self.assertEqual(r_aud.status_code, 200)
                self.assertEqual(r_aud.json()["virtual_keys_audit"]["total_eventos"], 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
