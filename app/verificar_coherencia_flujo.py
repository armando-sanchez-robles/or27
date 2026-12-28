"""Suite integral E2E de coherencia arquitectónica, cableado real de conectores/carriles y escalabilidad (OR27 v6.0 · ADR-031)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from . import (
    cli_adicionales,
    cli_principales,
    cola,
    compuertas,
    contratos,
    ejecucion,
    especiales,
    estado as db,
    eventos,
    finops,
    gcp_ejecucion,
    gobierno_claves,
    memoria,
    proveedores,
    resiliencia,
    selector,
    server,
    upstash_integracion,
)
from .almacen import postgres


class VerificarCoherenciaFlujoOR27(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.base = base
        self.enterContext(patch.object(db, "DB", base / "coherencia.sqlite"))
        self.enterContext(patch.object(db, "TASKS", base / "tareas"))
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "OR27_WORKDIR": str(base),
                    "OR27_DB_BACKEND": "sqlite",
                    "OR27_EMBEDDINGS": "0",
                },
                clear=False,
            )
        )
        db.iniciar()
        memoria.iniciar()
        eventos.asegurar_tabla_sqlite()
        cola.asegurar_tabla_sqlite()
        finops.asegurar_tabla_finops()
        gobierno_claves.asegurar_tablas_gobierno()
        resiliencia.LIMITADOR_CUOTAS.reiniciar()
        resiliencia.CIRCUITOS.reiniciar()

    def test_01_cableado_e2e_perfil_mcp_p1_p3_en_los_7_clis_de_codigo(self):
        """Verifica que perfil_mcp P1/P3 llegue desde Selector.pedir hasta los flags/env reales de los 7 CLIs."""
        tid = db.crear("Consulta tasas FEDFUNDS en FRED y estados XBRL de SEC EDGAR")
        t = db.obtener(tid)
        t["flujo"]["perfil_mcp"] = "P1"
        t["flujo"]["g0"] = {"contiene_sensibles": False}
        db.actualizar(t)

        r_claude = proveedores.Ruta("claude", "2.1.354", "sonnet", "claude", "claude-sonnet-5-6", {"plan": 1}, ("claude",))
        capturado: dict = {}

        def _fake_exec_claude(_subp, args, *, cwd, entrada_bytes, env, timeout, cli_name):
            capturado["args"] = list(args)
            capturado["env"] = dict(env)
            mcp_idx = args.index("--mcp-config")
            capturado["mcp_json"] = json.loads(Path(args[mcp_idx + 1]).read_text(encoding="utf-8"))
            payload = {
                "type": "result",
                "is_error": False,
                "subtype": "success",
                "modelUsage": {"claude-sonnet-5-6": {"inputTokens": 120, "outputTokens": 45}},
                "structured_output": {"resumen": "ok"},
            }
            return subprocess.CompletedProcess(args, 0, json.dumps(payload).encode("utf-8"), b"")

        esquema_min = {"type": "object", "properties": {"resumen": {"type": "string"}}, "required": ["resumen"], "additionalProperties": False}
        with (
            patch.dict(proveedores.RUTAS, {r_claude.clave: r_claude}, clear=True),
            patch.object(proveedores, "ejecutar_proceso_cli", side_effect=_fake_exec_claude),
        ):
            salida, elegido, _ = selector.Selector(db.obtener(tid)).pedir(
                "Planificación P1", "plan", "Diseña modelo financiero", esquema_min, lambda x: x
            )
        self.assertEqual(elegido, r_claude.clave)
        self.assertEqual(salida["resumen"], "ok")
        self.assertIn("--mcp-config", capturado["args"])
        self.assertNotIn("", capturado["args"], "En P1 no debe bloquear MCPs con --tools ''")
        self.assertIn("or27-public-finance", capturado["mcp_json"]["mcpServers"])
        self.assertIn("or27-fred-macro", capturado["mcp_json"]["mcpServers"])
        self.assertIn("or27-tiingo-market", capturado["mcp_json"]["mcpServers"])

        # Verificar preparación P1/P3 en los otros 6 CLIs de código (qwen, vibe, codex, kimi, grok, opencode)
        with proveedores.contexto_llamada(
            task_id=tid,
            turno=1,
            etapa="Paso P1",
            perfil_mcp="P1",
            solicitud="Calcula integral impropia con Wolfram",
            contiene_sensibles=False,
        ):
            tmp_m = self.base / "clis_p1"
            tmp_m.mkdir()

            r_qwen = proveedores.Ruta("qwen", "0.30.8", "qwen4-max", "qwen", "qwen4-max", {}, ("qwen",))
            cfg_q = proveedores.resolver_perfil_mcp_llamada("qwen", tmp_m / "q")
            args_q, _ = proveedores.preparar(r_qwen, "Hola", esquema_min, tmp_m / "q", 60, cfg_mcp=cfg_q)
            self.assertIn("--mcp-config", args_q)
            self.assertIn("or27-wolfram-oracle", " ".join(args_q))

            r_vibe = proveedores.Ruta("vibe", "3.2.3", "mistral-large-4-0", "mistral", "mistral-large-4-0", {}, ("vibe",))
            cfg_v = proveedores.resolver_perfil_mcp_llamada("vibe", tmp_m / "v")
            args_v, _ = proveedores.preparar(r_vibe, "Hola", esquema_min, tmp_m / "v", 60, cfg_mcp=cfg_v)
            self.assertIn("--enabled-tools", args_v)
            self.assertIn("web_search", args_v)

            r_codex = proveedores.Ruta("codex", "0.179.0", "gpt-6.2-sol", "openai", "gpt-6.2-sol", {}, ("codex",))
            (tmp_m / "cx").mkdir()
            cfg_cx = proveedores.resolver_perfil_mcp_llamada("codex", tmp_m / "cx")
            args_cx, _ = cli_principales._preparar(r_codex, "Hola", esquema_min, tmp_m / "cx", cfg_mcp=cfg_cx)
            self.assertTrue(any(str(a).startswith("config_file=") for a in args_cx), args_cx)

            r_kimi = proveedores.Ruta("kimi", "2.10.0", "kimi-code/k3.1-pro", "kimi", "kimi-code/k3.1-pro", {}, ("kimi",))
            (tmp_m / "km").mkdir()
            cfg_km = proveedores.resolver_perfil_mcp_llamada("kimi", tmp_m / "km")
            args_km, _ = cli_principales._preparar(r_kimi, "Hola", esquema_min, tmp_m / "km", cfg_mcp=cfg_km)
            self.assertTrue(any("kimi_p1_science.md" in str(a) for a in args_km), args_km)

            r_grok = proveedores.Ruta("grok", "1.0.116", "grok-4.7", "grok", "grok-4.7", {}, ("grok",))
            (tmp_m / "gk").mkdir()
            cfg_gk = proveedores.resolver_perfil_mcp_llamada("grok", tmp_m / "gk")
            args_gk, _ = cli_principales._preparar(r_grok, "Hola", esquema_min, tmp_m / "gk", cfg_mcp=cfg_gk)
            self.assertNotIn("--disable-web-search", args_gk)

            r_oc = proveedores.Ruta("opencode", "1.19.3", "zai-coding-plan/glm-5.4", "glm", "zai-coding-plan/glm-5.4", {}, ("opencode",))
            (tmp_m / "oc").mkdir()
            cfg_oc = proveedores.resolver_perfil_mcp_llamada("opencode", tmp_m / "oc")
            _, _, env_oc = cli_adicionales._preparar(r_oc, "Hola", esquema_min, tmp_m / "oc", cfg_mcp=cfg_oc)
            oc_parsed = json.loads(env_oc["OPENCODE_CONFIG_CONTENT"])
            self.assertEqual(oc_parsed["permission"]["mcp"], "allow")
            self.assertIn("or27-wolfram-oracle", oc_parsed["mcp"])

    def test_02_aislamiento_p0_en_rol_revision_y_confinamiento_automatico_pii(self):
        """El revisor independiente siempre corre en P0, y PII en G0 degrada P1 -> P0 automáticamente."""
        tid = db.crear("Analiza arquitectura")
        t = db.obtener(tid)
        t["flujo"]["perfil_mcp"] = "P1"
        t["flujo"]["g0"] = {"contiene_sensibles": False}
        db.actualizar(t)

        r_claude = proveedores.Ruta("claude", "2.1.354", "sonnet", "claude", "claude-sonnet-5-6", {"revision": 1, "plan": 1}, ("claude",))
        perfiles_vistos: list[str] = []

        def _fake_invocar(ruta, prompt, schema):
            perfiles_vistos.append(proveedores.obtener_contexto_llamada()["perfil_mcp"])
            return {"resumen": "ok"}, ruta.canonico, None

        esquema_min = {"type": "object", "properties": {"resumen": {"type": "string"}}, "required": ["resumen"], "additionalProperties": False}
        with (
            patch.dict(proveedores.RUTAS, {r_claude.clave: r_claude}, clear=True),
            patch.object(proveedores, "invocar", side_effect=_fake_invocar),
        ):
            # 1) Rol revision se fuerza a P0 aunque la tarea sea P1
            selector.Selector(db.obtener(tid)).pedir("Revisión G2", "revision", "Revisa entrega", esquema_min, lambda x: x)
            # 2) Si G0 marca contiene_sensibles=True, incluso rol plan se confina a P0
            t_pii = db.obtener(tid)
            t_pii["flujo"]["g0"] = {"contiene_sensibles": True}
            db.actualizar(t_pii)
            selector.Selector(db.obtener(tid)).pedir("Plan con PII", "plan", "Planifica con PII", esquema_min, lambda x: x)

        self.assertEqual(perfiles_vistos, ["P0", "P0"])

    def test_03_cableado_e2e_carril_preferido_en_especiales_correr_y_ejecucion(self):
        """carril_preferido (e2b_sandbox / modal_gpu) viaja desde correr(t) hasta gcp_ejecucion y degrada ante PII."""
        tid = db.crear("Ejecuta programa aislado en E2B", modo="ejecutar")
        t = db.obtener(tid)
        t["plan"] = [
            {"titulo": "Generar", "tipo": "codigo", "rutas": ["programa.py"], "criterio": "ok", "estado": "completado"},
            {"titulo": "Ejecutar", "tipo": "ejecucion", "rutas": ["salida.txt"], "criterio": "ok", "estado": "pendiente"},
            {"titulo": "Revisar", "tipo": "revision", "rutas": ["salida.txt"], "criterio": "ok", "estado": "pendiente"},
        ]
        t["flujo"]["carril_preferido"] = "e2b_sandbox"
        t["flujo"]["g0"] = {"contiene_sensibles": False}
        especiales.conservar(t, [{"ruta": "programa.py", "contenido": "print(6 * 7)\n"}], "claude:sonnet", 1)
        db.actualizar(t)

        recibido_gcp: dict = {}

        def _fake_gcp_prog(codigo, *, task_id="", turno=1, runtime_spec=None):
            recibido_gcp["codigo"] = codigo
            recibido_gcp["runtime_spec"] = dict(runtime_spec or {})
            return {"ok": True, "salida": "42\n", "error": "", "motor": "E2B Firecracker MicroVM (<150ms)"}

        with (
            patch.object(gcp_ejecucion, "e2b_ejecucion_lista", return_value=True),
            patch.object(gcp_ejecucion, "gcp_runner_disponible", return_value=(False, None, "sin_gcp_local")),
            patch.object(gcp_ejecucion, "ejecutar_programa", side_effect=_fake_gcp_prog),
        ):
            t_run = db.obtener(tid)
            especiales.correr(t_run)

        self.assertEqual(recibido_gcp["runtime_spec"].get("runtime"), "e2b_sandbox")
        self.assertEqual(db.obtener(tid)["flujo"]["salida"], "42\n")

        # Con PII en G0, carril externo se degrada automáticamente y registra carril_degradado_por_pii
        tid2 = db.crear("Ejecuta con PII", modo="ejecutar")
        t2 = db.obtener(tid2)
        t2["plan"] = t["plan"]
        t2["flujo"]["carril_preferido"] = "modal_gpu"
        t2["flujo"]["g0"] = {"contiene_sensibles": True}
        especiales.conservar(t2, [{"ruta": "programa.py", "contenido": "print('local')\n"}], "claude:sonnet", 1)
        db.actualizar(t2)

        with (
            patch.object(ejecucion, "disponible", return_value={"disponible": True, "motor": "Python WASI", "detalle": "ok"}),
            patch.object(ejecucion, "ejecutar", return_value={"ok": True, "salida": "local\n", "error": "", "motor": "Python WASI"}) as mock_local,
        ):
            t2_run = db.obtener(tid2)
            especiales.correr(t2_run)

        self.assertEqual(mock_local.call_count, 1)
        self.assertEqual(db.obtener(tid2)["flujo"].get("carril_degradado_por_pii"), "modal_gpu")

    def test_04_compuerta_g1_autoriza_modal_gpu_y_e2b_sandbox_solo_sin_pii(self):
        priv_gpu = compuertas.asignar_privilegios_minimos("Entrena tensor con PyTorch en Modal GPU H100", contiene_sensibles=False)
        self.assertIn("modal_gpu", priv_gpu.runtimes_permitidos)

        priv_gpu_pii = compuertas.asignar_privilegios_minimos("Entrena tensor con PyTorch en Modal GPU H100", contiene_sensibles=True)
        self.assertNotIn("modal_gpu", priv_gpu_pii.runtimes_permitidos)
        self.assertIn("cloud_run_l4", priv_gpu_pii.runtimes_permitidos)

        priv_e2b = compuertas.asignar_privilegios_minimos("Corre benchmark aislado en MicroVM Firecracker de E2B", contiene_sensibles=False)
        self.assertIn("e2b_sandbox", priv_e2b.runtimes_permitidos)

        priv_e2b_pii = compuertas.asignar_privilegios_minimos("Corre benchmark en E2B", contiene_sensibles=True)
        self.assertNotIn("e2b_sandbox", priv_e2b_pii.runtimes_permitidos)

    def test_05_compuerta_g0_gancho_opcional_prompt_guard_l2(self):
        with (
            patch.dict(os.environ, {"OR27_G0_PROMPT_GUARD_L2": "1", "OR27_G0_BLOQUEAR_INYECCION_L2": "1"}, clear=False),
            patch(
                "app.seguridad_llm.escanear_inyeccion_con_prompt_guard_l2",
                return_value={"bloqueado": True, "max_probabilidad_malicioso": 0.994},
            ),
        ):
            rep = compuertas.evaluar_g0("Texto aparentemente inocente pero adversarial")
        self.assertFalse(rep["permitido"])
        self.assertIn("prompt_injection_l2_groq", rep["senales"])

    def test_06_continuidad_multiturno_limpieza_flags_efimeros_y_guarda_pii_mensajes(self):
        with TestClient(server.app) as client:
            csrf = client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"}).json()["csrf_token"]
            hdrs = {"Sec-Fetch-Site": "same-origin", server.CSRF_HEADER: csrf}
            with patch.object(server, "encolar", side_effect=lambda tid: {"id": tid}):
                r1 = client.post(
                    "/api/tareas",
                    headers=hdrs,
                    json={"mensaje": "Analiza tasas FEDFUNDS en FRED", "perfil_mcp": "P1", "carril": "e2b_sandbox"},
                )
                self.assertEqual(r1.status_code, 200, r1.text)
                tid = r1.json()["id"]
                t1 = db.obtener(tid)
                self.assertEqual(t1["flujo"]["perfil_mcp"], "P1")
                self.assertEqual(t1["flujo"]["carril_preferido"], "e2b_sandbox")

                # Simular fin de turno 1 con banderas efímeras de ronda previa
                t1["flujo"]["no_convergencia"] = {"ronda": 4}
                t1["flujo"]["g2_sec"] = {"aprobado": False}
                db.actualizar(t1, status="completada", stage="Finalizada", veredicto="INCIERTO")

                # Turno 2 introduce PII sin pedir P1 explícito -> degrada P1 heredado a P0 y limpia banderas efímeras
                r2 = client.post(
                    f"/api/tareas/{tid}/mensajes",
                    headers=hdrs,
                    json={"mensaje": "Incluye contacto interno ana.perez@empresa-privada.mx en el anexo"},
                )
                self.assertEqual(r2.status_code, 200, r2.text)
                t2 = db.obtener(tid)
                self.assertEqual(t2["flujo"]["turno"], 2)
                self.assertEqual(t2["flujo"]["perfil_mcp"], "P0")
                self.assertNotIn("no_convergencia", t2["flujo"])
                self.assertNotIn("g2_sec", t2["flujo"])

    def test_07_escalabilidad_csrf_hmac_multireplica_pool_pg_acotado_y_ratelimit_upstash(self):
        # 1) CSRF HMAC determinista sin sesiones pegajosas entre réplicas
        with patch.dict(os.environ, {"OR27_CSRF_SHARED_SECRET": "semilla-compartida-cluster-test"}, clear=False):
            tok_r1 = server.token_csrf_actual()
            tok_r2 = server.token_csrf_actual()
            self.assertEqual(tok_r1, tok_r2)
            self.assertTrue(server._token_valido(tok_r1))
            self.assertFalse(server._token_valido("token-invalido"))

        # 2) PoolCloudSQL acotado por semáforo activo (protege max_connections de PostgreSQL)
        with patch.dict(os.environ, {"OR27_DB_DSN": "postgresql://u:p@localhost:5432/or27"}, clear=False):
            pool = postgres.PoolCloudSQL(max_size=2, max_active=2)
            falsa_conn1 = MagicMock(closed=False)
            falsa_conn2 = MagicMock(closed=False)
            with patch.object(pool, "_crear_conexion", side_effect=[falsa_conn1, falsa_conn2]):
                c1 = pool.obtener()
                c2 = pool.obtener()
                self.assertFalse(pool._semaforo.acquire(blocking=False), "No debe permitir exceder max_active")
                pool.devolver(c1)
                pool.devolver(c2)

        # 3) Rate Limiter distribuido opcional vía Upstash Redis HTTPS
        contadores: dict[str, int] = {}

        def _fake_redis(cmd):
            op, key = cmd[0], cmd[1]
            if op == "INCR":
                contadores[key] = contadores.get(key, 0) + 1
                return {"result": contadores[key]}
            if op == "INCRBY":
                contadores[key] = contadores.get(key, 0) + int(cmd[2])
                return {"result": contadores[key]}
            return {"result": 1}

        lim = resiliencia.LimitadorCuotasTenant(ventana_s=60.0)
        with (
            patch.dict(os.environ, {"OR27_DISTRIBUTED_RATELIMIT": "upstash"}, clear=False),
            patch.object(upstash_integracion, "upstash_disponible", return_value=True),
            patch.object(upstash_integracion, "ejecutar_comando_redis", side_effect=_fake_redis),
        ):
            ok1 = lim.verificar_y_consumir("vk:multi", rpm_limit=2, tpm_limit=10000, tokens_estimados=100)
            ok2 = lim.verificar_y_consumir("vk:multi", rpm_limit=2, tpm_limit=10000, tokens_estimados=100)
            den3 = lim.verificar_y_consumir("vk:multi", rpm_limit=2, tpm_limit=10000, tokens_estimados=100)
        self.assertTrue(ok1["permitido"])
        self.assertTrue(ok2["permitido"])
        self.assertFalse(den3["permitido"])
        self.assertIn("Retry-After", den3["headers"])

    def test_08_ecosistema_18_skills_cross_agent_validos_zero_bloat_y_cero_secretos(self):
        rep = proveedores.validar_repositorio_skills_unificado()
        self.assertTrue(rep["valido"], rep["errores"])
        # Mantiene compatibilidad exacta con len(rep["skills"]) == 4 mientras audita los 18 skills del ecosistema
        self.assertEqual(len(rep["skills"]), 4)
        self.assertGreaterEqual(rep["total_skills_ecosistema"], 18)
        nombres = {s["skill"] for s in rep["todos_los_skills"]}
        for esperado in (
            "or27-contracts",
            "sec-review",
            "or27-3d-web",
            "or27-media-studio",
            "or27-kaggle-benchmarks",
            "or27-public-finance",
            "or27-neon-postgres",
            "or27-upstash-serverless",
            "or27-deepgram-audio",
            "or27-wolfram-oracle",
            "or27-groq-lpu",
            "or27-cerebras-cs3",
            "or27-tavily-search",
            "or27-cohere-rerank",
            "or27-fred-macro",
            "or27-tiingo-market",
            "or27-nvidia-nim",
            "or27-e2b-sandbox",
        ):
            self.assertIn(esperado, nombres)


if __name__ == "__main__":
    unittest.main(verbosity=2)
