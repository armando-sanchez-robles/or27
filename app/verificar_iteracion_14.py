"""Suite #55 · Verificación Integral de Iteración 14 (`ADR-047` · `OR27 v7.0`).

Cubre regresiones deterministas del Bloque 1 (`P0` · `U-1.1` a `U-1.10`) y se amplía bloque por bloque.
"""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient


class VerificarIteracion14OR27(unittest.TestCase):
    def setUp(self):
        from app import cola, empresas_gemelas, estado as db, eventos, finops, gobierno_claves, mcp_servidor, memoria

        base = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="or27-iter14-")))
        self.base = base
        self.enterContext(patch.object(db, "DB", base / "iter14.sqlite"))
        self.enterContext(patch.object(db, "TASKS", base / "tareas"))
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "OR27_WORKDIR": str(base),
                    "OR27_DB_BACKEND": "sqlite",
                    "OR27_EMBEDDINGS": "0",
                    "OR27_EMPRESAS_MODO_OFFLINE": "1",
                    "OR27_MCP_BACKEND": "direct",
                    "OR27_DISABLE_PREVIEW_LISTENER": "1",
                },
                clear=False,
            )
        )
        os.environ.pop("OR27_REQUIRE_AUTH", None)
        os.environ.pop("OR27_ADMIN_TOKEN", None)
        os.environ.pop("OR27_SUBAGENTE_INTERNO", None)
        mcp_servidor._DBS_INICIALIZADAS.clear()
        mcp_servidor._SESIONES_ACP.clear()

        db.iniciar()
        memoria.iniciar()
        cola.asegurar_tabla_sqlite()
        eventos.asegurar_tabla_sqlite()
        finops.asegurar_tabla_finops()
        gobierno_claves.asegurar_tablas_gobierno()
        empresas_gemelas.asegurar_tablas_empresas()

    def test_01_u1_1_u1_2_u1_3_u1_4_cero_ejecucion_host(self):
        from app import axion_physical_ai, blender_estudio, code_agent, compuertas, ejecucion

        # U-1.1: Node tests sin Docker ni GCP devuelven ok=None, jamás invocan node.exe en host
        with (
            patch.object(ejecucion, "_motor_resuelto", return_value="local"),
            patch.object(ejecucion, "_imagen_por_tag", return_value=""),
        ):
            res_node = ejecucion.ejecutar_pruebas_node_aisladas(
                [{"ruta": "a.test.mjs", "contenido": "import test from 'node:test'; test('x', () => {});"}]
            )
            self.assertIsNone(res_node["ok"])
            self.assertIn("U-1.1", res_node["error"])

        # U-1.2: CodeAgent endurece AST (nt, importlib, pathlib, getattr, dunders) y jamás corre en host
        for mal in (
            "import nt\n",
            "import importlib\n",
            "import shutil\n",
            "import builtins\n",
            "x = getattr({}, 'get')\n",
            "x = (1).__class__\n",
        ):
            with self.assertRaises(code_agent.ErrorSeguridadCodeAgent):
                code_agent.validar_ast_code_agent(mal)

        with patch.object(ejecucion, "ejecutar", side_effect=ValueError("sin contenedor")):
            res_ca = code_agent.ejecutar_turno_code_agent(
                objetivo="Analizar datos sensibles con RFC XAXX010101000 y correo a@b.com",
                insumos={"valores": [10, 20]},
                codigo_python="publicar_resultado({'s': sum(INSUMOS_OR27['valores'])})",
                carril_preferido="e2b_sandbox",
            )
            self.assertFalse(res_ca["ok"])
            self.assertTrue(res_ca["sin_sandbox_aislado"])
            self.assertTrue(res_ca["confinado_por_pii"])

        # U-1.3: axion_arm64 en RUNTIMES_VALIDOS y sin ejecución local ni cargos falsos
        self.assertIn("axion_arm64", compuertas.RUNTIMES_VALIDOS)
        res_ax = axion_physical_ai.ejecutar_en_axion_arm64_efimero("print('no host')")
        self.assertIsNone(res_ax["ok"])
        self.assertFalse(res_ax["disponible_remoto"])

        # U-1.4: Blender SAST bloquea os.startfile, from os import ..., getattr, open, python_file_run y scripts externos
        for mal_bpy in (
            "import os\nos.startfile('calc.exe')",
            "from os import system\nsystem('whoami')",
            "import bpy\ngetattr(bpy, 'ops')",
            "f = open('secreto.txt')",
            "import bpy\nbpy.ops.script.python_file_run(filepath='x.py')",
            "from pathlib import Path\nPath('a').read_text()",
        ):
            aud = blender_estudio.auditar_script_bpy_seguro(mal_bpy)
            self.assertFalse(aud["aprobado"], f"Debió bloquearse: {mal_bpy}")

        # Script bpy válido por AST pero NO emitido por generar_script_bpy_blender_52 es rechazado en blender.exe local
        with self.assertRaises(blender_estudio.ErrorSeguridadBlender):
            blender_estudio.ejecutar_script_blender_headless("import bpy\n", directorio_trabajo=self.base / "b_ext")

    def test_02_u1_5_u1_6_claude_disallowed_tools_y_listas_blancas_entorno(self):
        from app import proveedores, seguridad_azure

        ruta_claude = proveedores.Ruta("claude", "2.1.354", "sonnet", "claude", "claude-sonnet-5-6", {"plan": 1}, ("claude",))
        args_p1, _ = proveedores.preparar(
            ruta_claude,
            "Investiga",
            {"type": "object", "properties": {"ok": {"type": "string"}}, "required": ["ok"], "additionalProperties": False},
            self.base,
            60,
            cfg_mcp={"perfil": "P1", "flags_extra": ["--mcp-config", "cfg.json"]},
        )
        idx = args_p1.index("--disallowedTools")
        bloqueadas = set(args_p1[idx + 1].split(","))
        for tool_critica in ("Bash", "Edit", "Write", "Read", "Glob", "Grep", "LS", "WebFetch", "WebSearch", "Task"):
            self.assertIn(tool_critica, bloqueadas)

        env_contaminado = {
            "PATH": "/usr/bin",
            "USERPROFILE": "C:/Users/demo",
            "ANTHROPIC_API_KEY": "sk-ant-secreto",
            "OPENAI_API_KEY": "sk-proj-secreto",
            "GITHUB_TOKEN": "ghp_secreto",
            "GH_TOKEN": "ghp_secreto2",
            "HF_TOKEN": "hf_secreto",
            "XAI_API_KEY": "xai-secreto",
            "MISTRAL_API_KEY": "mistral-secreto",
            "OR27_CSRF_SHARED_SECRET": "csrf-super-secreto",
            "DATABASE_URL": "postgresql://u:p@host/db",
            "CODEX_HOME": "C:/codex_custom",
        }
        min_env = seguridad_azure.entorno_sandbox_minimo(env_contaminado, config_dir=self.base / "cfg1")
        self.assertNotIn("USERPROFILE", min_env)
        self.assertNotIn("CODEX_HOME", min_env)
        for sec in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GITHUB_TOKEN", "GH_TOKEN", "HF_TOKEN", "XAI_API_KEY", "MISTRAL_API_KEY", "OR27_CSRF_SHARED_SECRET", "DATABASE_URL"):
            self.assertNotIn(sec, min_env)

        cli_claude_env = seguridad_azure.entorno_cli_suscripcion("claude", env_contaminado, config_dir=self.base / "cfg2")
        self.assertIn("USERPROFILE", cli_claude_env)
        self.assertNotIn("CODEX_HOME", cli_claude_env)
        for sec in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GITHUB_TOKEN", "OR27_CSRF_SHARED_SECRET", "DATABASE_URL"):
            self.assertNotIn(sec, cli_claude_env)

    def test_03_u1_7_u1_8_u1_9_auth_csrf_bypass_admin_idor_y_anti_recursion(self):
        from app import estado as db, gobierno_claves, mcp_servidor, proveedores, server

        with TestClient(server.app, base_url="http://127.0.0.1:8765") as client:
            # 1) U-1.8: Header X-OR27-Virtual-Key falso JAMÁS exime CSRF; falla con 401 antes del endpoint
            r_fake_vk = client.post(
                "/api/gobierno/claves",
                headers={"X-OR27-Virtual-Key": "falso-sin-hmac", "Origin": "http://127.0.0.1:8765"},
                json={"nombre": "x", "tenant_id": "t1"},
            )
            self.assertEqual(r_fake_vk.status_code, 401)

            # 2) U-1.7: /api/capacidades no expone csrf_token y Origin: null es bloqueado
            cap = client.get("/api/capacidades").json()
            self.assertNotIn("csrf_token", cap)
            self.assertEqual(client.get("/api/sesion", headers={"Origin": "null"}).status_code, 403)
            self.assertEqual(client.get("/api/sesion", headers={"Sec-Fetch-Dest": "iframe"}).status_code, 403)

            # 3) Emitir 2 Virtual API Keys de tenants distintos y verificar bloqueo Admin + anti-IDOR
            vk_a = gobierno_claves.emitir_clave_virtual(nombre="Servicio A", tenant_id="tenant-alfa")["api_key"]
            vk_b = gobierno_claves.emitir_clave_virtual(nombre="Servicio B", tenant_id="tenant-beta")["api_key"]

            # Virtual Key de tenant NO puede invocar /api/gobierno/* ni /api/finops/modo ni resolver gates HITL
            self.assertEqual(
                client.get("/api/gobierno/claves", headers={"Authorization": f"Bearer {vk_a}"}).status_code,
                403,
            )
            self.assertEqual(
                client.post(
                    "/api/finops/modo",
                    headers={"Authorization": f"Bearer {vk_a}"},
                    json={"modo_finops": "simulacion_paralela"},
                ).status_code,
                403,
            )

            tid_a = db.crear("Tarea privada de tenant-alfa", modo="texto")
            t_a = db.obtener(tid_a)
            t_a["flujo"]["tenant_id"] = "tenant-alfa"
            db.actualizar(t_a)

            self.assertEqual(
                client.get(f"/api/tareas/{tid_a}", headers={"Authorization": f"Bearer {vk_a}"}).status_code,
                200,
            )
            self.assertEqual(
                client.get(f"/api/tareas/{tid_a}", headers={"Authorization": f"Bearer {vk_b}"}).status_code,
                403,
            )
            lista_b = client.get("/api/tareas", headers={"Authorization": f"Bearer {vk_b}"}).json()
            self.assertEqual([x["id"] for x in lista_b], [])

            # Gate HITL rechazado para tenant Virtual Key incluso sobre su propia tarea
            self.assertEqual(
                client.post(
                    f"/api/tareas/{tid_a}/gates/g1",
                    headers={"Authorization": f"Bearer {vk_a}"},
                    json={"decision": "aprobar", "comentario": "auto"},
                ).status_code,
                403,
            )

            # 4) U-1.9: Anti-recursión HTTP sobre /api/mcp y /api/acp cuando un subagente CLI está en vuelo
            with proveedores.registrar_subagente_en_vuelo(tid_a):
                r_rec_mcp = client.post(
                    "/api/mcp",
                    json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
                )
                self.assertEqual(r_rec_mcp.status_code, 403)
                r_rec_acp = client.post(
                    "/api/acp",
                    json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                )
                self.assertEqual(r_rec_acp.status_code, 403)

            # 5) ACP multi-tenant + cota LRU de _SESIONES_ACP
            puente_a = mcp_servidor.PuenteControlOR27(
                modo_backend="direct",
                contexto_vk_preautenticado=gobierno_claves.autenticar_clave_virtual(vk_a),
            )
            puente_b = mcp_servidor.PuenteControlOR27(
                modo_backend="direct",
                contexto_vk_preautenticado=gobierno_claves.autenticar_clave_virtual(vk_b),
            )
            nueva_s = mcp_servidor.manejar_mensaje_acp_or27(
                {"jsonrpc": "2.0", "id": 1, "method": "session/new", "params": {}},
                puente=puente_a,
            )
            sid_a = nueva_s["result"]["sessionId"]
            robo_s = mcp_servidor.manejar_mensaje_acp_or27(
                {"jsonrpc": "2.0", "id": 2, "method": "session/status", "params": {"sessionId": sid_a}},
                puente=puente_b,
            )
            self.assertIn("error", robo_s)
            self.assertEqual(robo_s["error"]["code"], -32003)

            # 6) OR27_REQUIRE_AUTH=1 bloquea lectura anónima sin credenciales
            with patch.dict(os.environ, {"OR27_REQUIRE_AUTH": "1"}, clear=False):
                client.cookies.clear()
                self.assertEqual(client.get("/api/tareas").status_code, 401)
                self.assertEqual(
                    client.get("/api/tareas", headers={"Authorization": f"Bearer {vk_a}"}).status_code,
                    200,
                )

    def test_04_u1_10_anti_ssrf_redirects_y_doble_codificacion_g2_ui(self):
        from app import verificacion_ui_preview as vui

        # Doble codificación y backslash bloqueados
        for mal_url in (
            "http://127.0.0.1:8766/preview/t1/%252e%252e/api/sesion",
            "http://127.0.0.1:8766/preview/t1/..\\api\\sesion",
            "http://127.0.0.1:8766/api/sesion",
        ):
            with self.assertRaises(vui.ErrorSeguridadPreviewUI):
                vui.validar_url_preview_segura(mal_url)

        # Redirección HTTP 302 hacia fuera de /preview/{id}/ bloqueada por _RedireccionSeguraPreviewUI
        class RedirectMaliciosoHandler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_GET(self):
                self.send_response(302)
                self.send_header("Location", "http://169.254.169.254/latest/meta-data/")
                self.end_headers()

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), RedirectMaliciosoHandler)
        port = httpd.server_address[1]
        th = threading.Thread(target=httpd.serve_forever, daemon=True)
        th.start()
        try:
            with self.assertRaises(vui.ErrorSeguridadPreviewUI):
                vui.verificar_preview_ui(
                    f"http://127.0.0.1:{port}/preview/demo-ssrf/",
                    allow_ephemeral_loopback_port=True,
                    usar_navegador_headless=False,
                )
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
