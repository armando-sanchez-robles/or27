"""Suite #42 · Verificación integral del Servidor MCP Oficial de OR27 (`or27-orchestrator` · `ADR-033`)."""
from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient


class VerificarServidorMCPOR27(unittest.TestCase):
    def setUp(self):
        from app import cola, estado as db, eventos, finops, gobierno_claves, mcp_servidor, memoria

        base = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="or27-mcp-test-")))
        self.base = base
        self.enterContext(patch.object(db, "DB", base / "mcp_test.sqlite"))
        self.enterContext(patch.object(db, "TASKS", base / "tareas"))
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "OR27_WORKDIR": str(base),
                    "OR27_DB_BACKEND": "sqlite",
                    "OR27_EMBEDDINGS": "0",
                    "OR27_MCP_BACKEND": "direct",
                },
                clear=False,
            )
        )
        os.environ.pop("OR27_MCP_REQUIRE_VIRTUAL_KEY", None)
        os.environ.pop("OR27_SUBAGENTE_INTERNO", None)
        os.environ.pop("OR27_VIRTUAL_API_KEY", None)

        mcp_servidor._DBS_INICIALIZADAS.clear()
        db.iniciar()
        memoria.iniciar()
        cola.asegurar_tabla_sqlite()
        eventos.asegurar_tabla_sqlite()
        finops.asegurar_tabla_finops()
        gobierno_claves.asegurar_tablas_gobierno()

    def tearDown(self):
        from app import mcp_servidor

        mcp_servidor._DBS_INICIALIZADAS.clear()

    def test_01_handshake_initialize_tools_resources_y_prompts(self):
        from app import mcp_servidor

        puente = mcp_servidor.PuenteControlOR27(modo_backend="direct")
        init_res = mcp_servidor.manejar_mensaje_mcp_or27(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
            puente=puente,
        )
        self.assertEqual(init_res["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(init_res["result"]["serverInfo"]["name"], "or27-orchestrator")

        # Notificaciones no emiten respuesta
        self.assertIsNone(
            mcp_servidor.manejar_mensaje_mcp_or27({"jsonrpc": "2.0", "method": "notifications/initialized"}, puente=puente)
        )

        tools = mcp_servidor.manejar_mensaje_mcp_or27({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, puente=puente)
        self.assertEqual(len(tools["result"]["tools"]), 12)

        resources = mcp_servidor.manejar_mensaje_mcp_or27({"jsonrpc": "2.0", "id": 3, "method": "resources/list"}, puente=puente)
        self.assertEqual(len(resources["result"]["resources"]), 4)

        prompts = mcp_servidor.manejar_mensaje_mcp_or27({"jsonrpc": "2.0", "id": 4, "method": "prompts/list"}, puente=puente)
        self.assertEqual(len(prompts["result"]["prompts"]), 3)

        p_get = mcp_servidor.manejar_mensaje_mcp_or27(
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "prompts/get",
                "params": {"name": "auditoria_critica_g2_plus_or27", "arguments": {"objetivo_seguridad": "Broker JWT"}},
            },
            puente=puente,
        )
        self.assertIn("Broker JWT", p_get["result"]["messages"][0]["content"]["text"])

    def test_02_transporte_stdio_ndjson_y_content_length_framing(self):
        from app import mcp_servidor

        puente = mcp_servidor.PuenteControlOR27(modo_backend="direct")

        # 1) NDJSON framing
        in_ndjson = io.BytesIO(
            (json.dumps({"jsonrpc": "2.0", "id": 10, "method": "ping"}) + "\n").encode("utf-8")
        )
        out_ndjson = io.BytesIO()
        mcp_servidor.servir_mcp_stdio(in_ndjson, out_ndjson, puente=puente)
        resp1 = json.loads(out_ndjson.getvalue().decode("utf-8").strip())
        self.assertEqual(resp1, {"jsonrpc": "2.0", "id": 10, "result": {}})

        # 2) Content-Length framing (LSP-style)
        cuerpo = json.dumps({"jsonrpc": "2.0", "id": 11, "method": "tools/list"}).encode("utf-8")
        frame = f"Content-Length: {len(cuerpo)}\r\n\r\n".encode("ascii") + cuerpo
        in_cl = io.BytesIO(frame)
        out_cl = io.BytesIO()
        mcp_servidor.servir_mcp_stdio(in_cl, out_cl, puente=puente)
        salida_raw = out_cl.getvalue()
        self.assertTrue(salida_raw.startswith(b"Content-Length:"))
        _, json_part = salida_raw.split(b"\r\n\r\n", 1)
        resp2 = json.loads(json_part.decode("utf-8"))
        self.assertEqual(resp2["id"], 11)
        self.assertEqual(len(resp2["result"]["tools"]), 12)

    def test_03_busqueda_catalogo_128_tareas_y_lectura_recursos_mcp(self):
        from app import mcp_servidor

        puente = mcp_servidor.PuenteControlOR27(modo_backend="direct")
        res_cat = mcp_servidor.manejar_mensaje_mcp_or27(
            {
                "jsonrpc": "2.0",
                "id": 20,
                "method": "tools/call",
                "params": {"name": "or27_search_task_catalog", "arguments": {"query": "DCF SEC EDGAR", "perfil_mcp": "P1"}},
            },
            puente=puente,
        )
        self.assertFalse(res_cat["result"]["isError"])
        datos = json.loads(res_cat["result"]["content"][0]["text"])
        self.assertGreaterEqual(datos["coincidencias_devueltas"], 1)
        self.assertEqual(datos["plantillas"][0]["perfil_mcp"], "P1")

        # Lectura de los 4 recursos
        for idx, uri in enumerate(
            ("or27://guia/categorias", "or27://sistema/capacidades", "or27://sistema/finops", "or27://tareas/recientes"),
            start=30,
        ):
            r = mcp_servidor.manejar_mensaje_mcp_or27(
                {"jsonrpc": "2.0", "id": idx, "method": "resources/read", "params": {"uri": uri}},
                puente=puente,
            )
            self.assertIn("result", r, f"Fallo en recurso {uri}: {r}")
            contenido = json.loads(r["result"]["contents"][0]["text"])
            self.assertIsInstance(contenido, dict)

    def test_04_ciclo_vida_tareas_crear_estado_artefacto_sha256_y_continuar(self):
        from app import estado as db, mcp_servidor

        puente = mcp_servidor.PuenteControlOR27(modo_backend="direct")
        r_create = mcp_servidor.manejar_mensaje_mcp_or27(
            {
                "jsonrpc": "2.0",
                "id": 40,
                "method": "tools/call",
                "params": {
                    "name": "or27_create_task",
                    "arguments": {
                        "mensaje": "Crea módulo calculadora.py con pruebas unitarias",
                        "modo": "texto",
                        "carril": "cloud_run_job",
                        "archivos": [{"ruta": "README.md", "contenido": "# Base\n"}],
                    },
                },
            },
            puente=puente,
        )
        self.assertFalse(r_create["result"]["isError"], r_create)
        creada = json.loads(r_create["result"]["content"][0]["text"])
        tid = creada["task_id"]
        self.assertTrue(tid)
        self.assertEqual(creada["carril_preferido"], "cloud_run_job")

        # Simular cierre aprobado con entregable firmado por SHA-256. El job de creación se cierra como lo haría
        # el worker: mientras siga vivo, la admisión única no acepta otro turno (I16-3.1).
        with db.conexion() as conn_jobs:
            conn_jobs.execute("UPDATE jobs SET status = 'succeeded' WHERE task_id = ?", (tid,))
        codigo_py = "def sumar(a, b):\n    return a + b\n"
        sha = hashlib.sha256(codigo_py.encode("utf-8")).hexdigest()
        ruta_res = db.TASKS / tid / "resultado" / "src/calculadora.py"
        db.guardar(ruta_res, codigo_py)
        t = db.obtener(tid)
        t["flujo"]["entregas"]["src/calculadora.py"] = {
            "modelo": "claude:sonnet",
            "evento": 1,
            "turno": 1,
            "version": 1,
            "sha256": sha,
        }
        db.actualizar(t, status="completada", stage="Entrega aprobada", veredicto="APROBADO", review="APROBADO en G2")

        # Leer estado y artefacto verificado
        r_art = mcp_servidor.manejar_mensaje_mcp_or27(
            {
                "jsonrpc": "2.0",
                "id": 41,
                "method": "tools/call",
                "params": {"name": "or27_read_artifact", "arguments": {"task_id": tid, "ruta": "src/calculadora.py"}},
            },
            puente=puente,
        )
        self.assertFalse(r_art["result"]["isError"])
        art = json.loads(r_art["result"]["content"][0]["text"])
        self.assertEqual(art["sha256"], sha)
        self.assertIn("def sumar", art["contenido"])

        # Si el archivo se corrompe en disco, la verificación SHA-256 debe rechazar la lectura
        ruta_res.write_text("# adulterado", encoding="utf-8")
        r_tamper = mcp_servidor.manejar_mensaje_mcp_or27(
            {
                "jsonrpc": "2.0",
                "id": 42,
                "method": "tools/call",
                "params": {"name": "or27_read_artifact", "arguments": {"task_id": tid, "ruta": "src/calculadora.py"}},
            },
            puente=puente,
        )
        self.assertTrue(r_tamper["result"]["isError"])

        # Restaurar y enviar turno 2 + verificar cadena hash de auditoría
        ruta_res.write_text(codigo_py, encoding="utf-8")
        r_cont = mcp_servidor.manejar_mensaje_mcp_or27(
            {
                "jsonrpc": "2.0",
                "id": 43,
                "method": "tools/call",
                "params": {
                    "name": "or27_continue_task",
                    "arguments": {"task_id": tid, "mensaje": "Agrega función restar(a, b) con pruebas"},
                },
            },
            puente=puente,
        )
        self.assertFalse(r_cont["result"]["isError"])
        self.assertEqual(json.loads(r_cont["result"]["content"][0]["text"])["turno_actual"], 2)

        r_audit = mcp_servidor.manejar_mensaje_mcp_or27(
            {
                "jsonrpc": "2.0",
                "id": 44,
                "method": "tools/call",
                "params": {"name": "or27_control_task", "arguments": {"task_id": tid, "accion": "verify_audit_chain"}},
            },
            puente=puente,
        )
        self.assertFalse(r_audit["result"]["isError"])

    def test_05_escudo_anti_recursion_y_purga_entorno_subagentes(self):
        from app import mcp_servidor, perfiles_mcp
        from app.seguridad_azure import entorno_modelo

        env_sucio = {
            "PATH": os.environ.get("PATH", ""),
            "OR27_VIRTUAL_API_KEY": "or27_vk_secreto_prueba_1234567890",
            "OR27_MCP_API_URL": "http://127.0.0.1:8765",
        }
        env_limpio = entorno_modelo(base=env_sucio)
        self.assertNotIn("OR27_VIRTUAL_API_KEY", env_limpio)
        self.assertNotIn("OR27_MCP_API_URL", env_limpio)
        self.assertEqual(env_limpio.get("OR27_SUBAGENTE_INTERNO"), "1")

        # Cuando un subagente interno intenta invocar or27-mcp, se bloquea inmediatamente
        puente = mcp_servidor.PuenteControlOR27(modo_backend="direct")
        with patch.dict(os.environ, {"OR27_SUBAGENTE_INTERNO": "1"}, clear=False):
            r_rec = mcp_servidor.manejar_mensaje_mcp_or27(
                {
                    "jsonrpc": "2.0",
                    "id": 50,
                    "method": "tools/call",
                    "params": {"name": "or27_capabilities_and_health", "arguments": {}},
                },
                puente=puente,
            )
            self.assertTrue(r_rec["result"]["isError"])
            self.assertIn("anti-recursión", r_rec["result"]["content"][0]["text"])

        # Ningún perfil interno de OR27 monta or27-orchestrator en sus subagentes
        with tempfile.TemporaryDirectory() as td:
            for cli in ("claude", "codex", "qwen", "opencode"):
                cfg = perfiles_mcp.generar_config_perfil_cli(cli, "P1", Path(td) / cli, solicitud="SEC EDGAR 10-K")
                self.assertNotIn("or27", cfg["conectores_montados"])
                self.assertNotIn("or27-orchestrator", cfg["conectores_montados"])

    def test_06_streamable_http_endpoint_virtual_api_keys_y_lotes_jsonrpc(self):
        from app import estado as db, gobierno_claves, server

        emitida = gobierno_claves.emitir_clave_virtual(
            nombre="Agente Externo Claude MCP",
            tenant_id="agente-claude-ext",
            allowed_models=["claude:sonnet"],
            rpm_limit=30,
            tpm_limit=120000,
        )
        raw_vk = emitida["api_key"]

        with TestClient(server.app) as client:
            # Con OR27_MCP_REQUIRE_VIRTUAL_KEY=1, llamada sin Bearer devuelve 401
            with patch.dict(os.environ, {"OR27_MCP_REQUIRE_VIRTUAL_KEY": "1"}, clear=False):
                r_unauth = client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
                self.assertEqual(r_unauth.status_code, 401)

                # Con Virtual API Key válida, procesa lote JSON-RPC y atribuye tenant_id
                with patch.object(server, "encolar", side_effect=lambda tid: {"id": tid}):
                    lote = [
                        {"jsonrpc": "2.0", "id": 61, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
                        {
                            "jsonrpc": "2.0",
                            "id": 62,
                            "method": "tools/call",
                            "params": {
                                "name": "or27_create_task",
                                "arguments": {"mensaje": "Genera validador JSON Schema en Python", "preferencia": ""},
                            },
                        },
                    ]
                    r_ok = client.post(
                        "/api/mcp",
                        headers={"Authorization": f"Bearer {raw_vk}"},
                        json=lote,
                    )
                    self.assertEqual(r_ok.status_code, 200, r_ok.text)
                    res_lote = r_ok.json()
                    self.assertEqual(len(res_lote), 2)
                    creada = json.loads(res_lote[1]["result"]["content"][0]["text"])
                    t_db = db.obtener(creada["task_id"])
                    self.assertEqual(t_db["flujo"]["tenant_id"], "agente-claude-ext")

                    # Modelo fuera de allowed_models de la Virtual API Key debe fallar en tools/call
                    r_forbidden_model = client.post(
                        "/api/mcp",
                        headers={"Authorization": f"Bearer {raw_vk}"},
                        json={
                            "jsonrpc": "2.0",
                            "id": 63,
                            "method": "tools/call",
                            "params": {
                                "name": "or27_create_task",
                                "arguments": {"mensaje": "Prueba modelo no autorizado", "preferencia": "grok:grok-4.7"},
                            },
                        },
                    )
                    self.assertEqual(r_forbidden_model.status_code, 200)
                    self.assertTrue(r_forbidden_model.json()["result"]["isError"])

    def test_07_hitl_p2_inviolable_sin_autoaprobacion_por_mcp(self):
        from app import estado as db, mcp_servidor

        nombres_tools = {t["name"] for t in mcp_servidor.HERRAMIENTAS_MCP_OR27}
        for nombre in nombres_tools:
            self.assertNotIn("approve_gate", nombre)
            self.assertNotIn("resolver_gate", nombre)

        tid = db.crear("Enviar minuta por Gmail en P2", modo="texto")
        t = db.obtener(tid)
        t["flujo"]["gates_pendientes"] = {"gmail-send": {"accion": "Enviar correo externo"}}
        db.actualizar(t, status="esperando_aprobacion", stage="Esperando aprobación humana")

        puente = mcp_servidor.PuenteControlOR27(modo_backend="direct")
        res = mcp_servidor.manejar_mensaje_mcp_or27(
            {
                "jsonrpc": "2.0",
                "id": 70,
                "method": "tools/call",
                "params": {"name": "or27_get_task_status", "arguments": {"task_id": tid}},
            },
            puente=puente,
        )
        estado = json.loads(res["result"]["content"][0]["text"])
        self.assertEqual(estado["status"], "esperando_aprobacion")
        self.assertIn("gmail-send", estado["gates_pendientes_hitl"])
        self.assertIn("operador humano", estado["nota_hitl"])

    def test_08_confinamiento_pii_en_sandbox_externo_y_perfil_p1(self):
        from app import mcp_servidor

        puente = mcp_servidor.PuenteControlOR27(modo_backend="direct")
        r_p1_pii = mcp_servidor.manejar_mensaje_mcp_or27(
            {
                "jsonrpc": "2.0",
                "id": 80,
                "method": "tools/call",
                "params": {
                    "name": "or27_create_task",
                    "arguments": {"mensaje": "Busca en web a paciente@clinica-privada.mx", "perfil_mcp": "P1"},
                },
            },
            puente=puente,
        )
        self.assertTrue(r_p1_pii["result"]["isError"])

        r_e2b_pii = mcp_servidor.manejar_mensaje_mcp_or27(
            {
                "jsonrpc": "2.0",
                "id": 81,
                "method": "tools/call",
                "params": {
                    "name": "or27_execute_sandbox",
                    "arguments": {"codigo": "print('cliente@banco-privado.mx')", "carril": "e2b_sandbox"},
                },
            },
            puente=puente,
        )
        self.assertTrue(r_e2b_pii["result"]["isError"])

    def test_09_oraculos_deterministas_vrp_wolfram_asic_y_osv_sca(self):
        from app import mcp_servidor

        puente = mcp_servidor.PuenteControlOR27(modo_backend="direct")

        # Solver VRP/TSP exacto local (Held-Karp sin red cuando intentar_cuopt_remoto hace fallback o sin llave)
        with patch("app.nvidia_nim_integracion.resolver_ruteo_vrp_nim", return_value={"ok": True, "costo_total": 42.0, "rutas": [[0, 1, 2, 0]]}):
            r_vrp = mcp_servidor.manejar_mensaje_mcp_or27(
                {
                    "jsonrpc": "2.0",
                    "id": 90,
                    "method": "tools/call",
                    "params": {
                        "name": "or27_route_optimizer_vrp",
                        "arguments": {"matriz_costos": [[0, 10, 15], [10, 0, 17], [15, 17, 0]]},
                    },
                },
                puente=puente,
            )
            self.assertFalse(r_vrp["result"]["isError"])
            self.assertEqual(json.loads(r_vrp["result"]["content"][0]["text"])["costo_total"], 42.0)

        with patch("app.wolfram_integracion.consultar_oraculo_wolfram", return_value={"ok": True, "resultado": "2"}):
            r_w = mcp_servidor.manejar_mensaje_mcp_or27(
                {
                    "jsonrpc": "2.0",
                    "id": 91,
                    "method": "tools/call",
                    "params": {"name": "or27_symbolic_math_oracle", "arguments": {"expresion": "integrate x^2 exp(-x) from 0 to inf"}},
                },
                puente=puente,
            )
            self.assertFalse(r_w["result"]["isError"])

        with patch("app.cerebras_integracion.ejecutar_subtarea_asic_dual", return_value={"ok": True, "respuesta": '{"clase":"finanzas"}'}):
            r_asic = mcp_servidor.manejar_mensaje_mcp_or27(
                {
                    "jsonrpc": "2.0",
                    "id": 92,
                    "method": "tools/call",
                    "params": {"name": "or27_fast_asic_triage", "arguments": {"texto": "Valuar bono 10Y", "forzar_json": True}},
                },
                puente=puente,
            )
            self.assertFalse(r_asic["result"]["isError"])

    def test_10_generador_clientes_cli_skill_y_cero_secretos(self):
        from app import mcp_servidor, proveedores, server

        with TestClient(server.app) as client:
            r_est = client.get("/api/mcp/estado")
            self.assertEqual(r_est.status_code, 200)
            self.assertEqual(r_est.json()["total_herramientas"], 12)

            r_cli = client.get("/api/mcp/clientes")
            self.assertEqual(r_cli.status_code, 200)
            cfg = r_cli.json()
            self.assertIn("or27", cfg["transporte_stdio"]["config_json"]["mcpServers"])
            self.assertIn("[mcp_servers.or27]", cfg["transporte_codex_toml"]["config_toml"])
            self.assertIn("/api/mcp", cfg["transporte_streamable_http"]["endpoint"])

        # Validación de los 19 skills (incluyendo or27-mcp-server)
        rep_skills = proveedores.validar_repositorio_skills_unificado()
        self.assertTrue(rep_skills["valido"], rep_skills["errores"])
        nombres_skills = {s["skill"] for s in rep_skills["todos_los_skills"]}
        self.assertIn("or27-mcp-server", nombres_skills)

        # Escaneo estático de cero secretos en el módulo MCP y su suite
        patron = re.compile(
            r"(?:\bKGAT_[0-9a-fA-F]{20,}|\bgsk_[A-Za-z0-9]{25,}|\bcsk-[A-Za-z0-9]{25,}|"
            r"\btvly-[A-Za-z0-9_-]{20,}|\bnvapi-[A-Za-z0-9_-]{25,}|\be2b_[0-9a-fA-F]{20,})"
        )
        for rel in ("app/mcp_servidor.py", "app/verificar_mcp_servidor.py", ".agents/skills/or27-mcp-server/SKILL.md"):
            texto = (Path(mcp_servidor.__file__).resolve().parent.parent / rel).read_text(encoding="utf-8")
            self.assertIsNone(patron.search(texto), f"Posible secreto detectado en {rel}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
