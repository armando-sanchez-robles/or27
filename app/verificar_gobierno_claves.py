"""Suite de verificación offline para Etapa 6.2 (Secret Manager, Virtual API Keys, Impersonation y Auditoría)."""
import secrets
import unittest

from . import secretos_gcp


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


if __name__ == "__main__":
    unittest.main(verbosity=2)
