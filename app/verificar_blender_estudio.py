"""Suite #53 · Verificación Integral `OR27 × Blender 5.2.3 LTS` (9 Líneas 3D, Sandbox AST, Offload GPU, `G2-Blender-3D`, MCP `P1` y Empresa #1 · `OR27 v6.8` · `ADR-045`).

Valida 100 % offline (0 red, 0 secretos, 0 PII, costo `$0.00`):
1. Clasificación exacta de las **9 líneas de Blender** y arbitraje híbrido de cómputo Local (`MX450 2 GB`) vs.
   Cloud GPU (`Modal L4 24 GB` / `Kaggle 2×T4 32 GB`) con confinamiento estricto ante PII (`G0`).
2. Guardián AST SAST `auditar_script_bpy_seguro()` bloqueando red, subprocesos, reflexión y secretos `.dpapi`,
   más defensa anti-SSRF en el puente local `127.0.0.1:9876`.
3. Construcción y auditoría determinista **`G2-Blender-3D`** en las **9 especialidades** (`.glb`, `.stl`, `.3mf`,
   `.usda`, `contact_sheet_4_vistas.png`, `.mp4`, UVs + colisionadores `UCX_*`) y rechazo formal de mallas
   no-manifold con agujeros en impresión 3D.
4. Ejecución real headless contra **`Blender 5.2.3 LTS`** instalado en la estación (`--background -Y --factory-startup`),
   verificando `.blend`, Pixar OpenUSD binario `.usdc` (`PXR-USDC`), `.glb`, render `Cycles` y `sequence_editor.strips` (VSE 5.2).
5. Corrida corporativa E2E en **Empresa #1 (`estudio-imagineering-hub`)** sobre `estudio_blender_3d` con visor 3D
   interactivo `360°` Zero-CDN, montaje MCP `or27-blender-studio` en Perfil `P1`, validación del skill #21
   `or27-blender-studio` y endpoints REST `/api/blender/*`.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


class VerificarBlenderEstudioOR27(unittest.TestCase):
    def setUp(self):
        from app import (
            cola,
            empresas_academia,
            empresas_gemelas,
            estado as db,
            eventos,
            finops,
            gobierno_claves,
            memoria,
        )

        base = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="or27-blender52-")))
        self.base = base
        self.enterContext(patch.object(db, "DB", base / "blender52.sqlite"))
        self.enterContext(patch.object(db, "TASKS", base / "tareas"))
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "OR27_WORKDIR": str(base),
                    "OR27_DB_BACKEND": "sqlite",
                    "OR27_EMBEDDINGS": "0",
                    "OR27_EMPRESAS_MODO_OFFLINE": "1",
                },
                clear=False,
            )
        )
        empresas_academia._TABLAS_ACADEMIA_LISTAS.clear()
        empresas_gemelas._TABLAS_EMPRESAS_LISTAS.clear()
        empresas_gemelas._SEMILLAS_CARGADAS.clear()

        db.iniciar()
        memoria.iniciar()
        cola.asegurar_tabla_sqlite()
        eventos.asegurar_tabla_sqlite()
        finops.asegurar_tabla_finops()
        gobierno_claves.asegurar_tablas_gobierno()
        empresas_gemelas.asegurar_tablas_empresas()

    def tearDown(self):
        from app import empresas_academia, empresas_gemelas

        empresas_academia._TABLAS_ACADEMIA_LISTAS.clear()
        empresas_gemelas._TABLAS_EMPRESAS_LISTAS.clear()
        empresas_gemelas._SEMILLAS_CARGADAS.clear()

    def test_01_clasificacion_9_dominios_y_arbitraje_gpu_local_vs_cloud_con_guarda_pii(self):
        from app import blender_estudio

        casos = [
            ("Modela un vehículo explorador modular en 3D", "modelado_3d"),
            ("Crea una animación 3D de cortometraje publicitario en Blender", "animacion_3d"),
            ("Construye un asset 3D game-ready con LOD0 y UCX_ para Unreal Engine y Unity", "videojuegos_assets"),
            ("Diseña interiores realistas ArchViz de una casa con cielo Nishita", "arquitectura_archviz"),
            ("Simula efectos visuales VFX de explosión, fuego y humo con Mantaflow", "efectos_visuales_vfx"),
            ("Diseña una pieza mecánica para impresión 3D en .stl y .3mf manifold", "impresion_3d"),
            ("Crea una escultura digital detallada como arcilla con Multiresolution", "escultura_digital"),
            ("Haz edición de video en Blender usando el Video Sequence Editor VSE", "edicion_video_vse"),
            ("Genera un packshot de diseño de productos para tienda online e-commerce", "diseno_producto_packshot"),
        ]
        for prompt, esperado in casos:
            c = blender_estudio.clasificar_dominio_blender(prompt)
            self.assertEqual(c["id"], esperado, f"Fallo clasificando {prompt!r}: {c}")

        # 1) Tarea ligera (<2048 MiB) corre en local a $0.00
        p_loc = blender_estudio.planificar_computo_blender_local_o_cloud(
            "Pieza en .stl para impresión 3D",
            vram_local_override_mib=2048,
        )
        self.assertEqual(p_loc["carril_elegido"], "local_blender_52_directo")
        self.assertIsNone(p_loc["offload_cloud_gpu"])

        # 2) Tarea pesada (4K / personaje orgánico TRELLIS-Hunyuan3D) planifica offload gratuito a Modal L4 24GB
        p_cloud = blender_estudio.planificar_computo_blender_local_o_cloud(
            "Esculpe un personaje orgánico detallado y renderiza en 4K Cycles",
            vram_local_override_mib=2048,
        )
        self.assertEqual(p_cloud["carril_elegido"], "hybrid_local_bpy_plus_modal_l4_24gb")
        self.assertEqual(p_cloud["offload_cloud_gpu"]["gpu_objetivo"], "L4")
        self.assertTrue(p_cloud["offload_cloud_gpu"]["block_network"])
        self.assertEqual(p_cloud["offload_cloud_gpu"]["desembolso_neto_esperado_usd"], 0.0)

        # 3) PII detectado en G0 bloquea estrictamente cualquier offload externo
        p_pii = blender_estudio.planificar_computo_blender_local_o_cloud(
            "Renderiza 4K de casa privada",
            contiene_sensibles=True,
            vram_local_override_mib=2048,
        )
        self.assertTrue(p_pii["confinado_por_pii"])
        self.assertEqual(p_pii["carril_elegido"], "local_blender_52_confinado")
        self.assertIsNone(p_pii["offload_cloud_gpu"])

    def test_02_sandbox_ast_sast_bpy_y_anti_ssrf_puente_mcp(self):
        from app import blender_estudio

        for dom_id in blender_estudio.DOMINIOS_BLENDER_9:
            codigo = blender_estudio.generar_script_bpy_blender_52(dom_id)
            aud = blender_estudio.auditar_script_bpy_seguro(codigo)
            self.assertTrue(aud["aprobado"], f"Script legítimo de {dom_id} rechazado: {aud}")

        maliciosos = [
            "import subprocess\nsubprocess.run(['whoami'])",
            "import socket\nsocket.create_connection(('8.8.8.8', 53))",
            "import os\nos.system('calc.exe')",
            "import bpy\neval('1+1')",
            "from pathlib import Path\nPath('C:/OR27/seguridad/modal-token.dpapi').read_bytes()",
            "import os\nx = os.environ['GOOGLE_APPLICATION_CREDENTIALS']",
        ]
        for mal in maliciosos:
            aud_m = blender_estudio.auditar_script_bpy_seguro(mal)
            self.assertFalse(aud_m["aprobado"], f"Debió bloquearse: {mal}")

        with self.assertRaises(blender_estudio.ErrorSeguridadBlender):
            blender_estudio.probar_puente_blender_mcp_vivo(host="192.168.1.50")
        with self.assertRaises(blender_estudio.ErrorSeguridadBlender):
            blender_estudio.probar_puente_blender_mcp_vivo(host="127.0.0.1", contiene_sensibles=True)

    def test_03_construccion_y_g2_blender_3d_en_las_9_lineas_mas_rechazo_no_manifold(self):
        from app import artefactos, blender_estudio

        for dom_id in blender_estudio.DOMINIOS_BLENDER_9:
            res = blender_estudio.construir_proyecto_blender(
                f"Proyecto de prueba para {dom_id}",
                dominio_forzado=dom_id,
                ejecutar_blender_real=False,
            )
            self.assertTrue(res["g2_blender_3d"]["aprobado"], res["g2_blender_3d"])
            self.assertIn(res["producto_principal"], res["archivos"])
            self.assertIn("contact_sheet_4_vistas.png", res["archivos"])
            for ruta, cont in res["archivos"].items():
                raw = cont.encode("utf-8") if isinstance(cont, str) else bytes(cont)
                insp = artefactos.inspeccionar_artefacto(ruta, raw, exigir_sin_placeholders=False)
                self.assertTrue(insp["valido"], f"Artefacto inválido en {dom_id} -> {ruta}: {insp}")

            if dom_id == "impresion_3d":
                topo = res["g2_blender_3d"]["detalles"]["topologia_malla"]
                self.assertTrue(topo["es_watertight"])
                self.assertEqual(topo["aristas_abiertas"], 0)
                self.assertGreaterEqual(topo["espesor_minimo_estimado_mm"], 1.2)
                self.assertGreater(topo["volumen_cm3"], 1.0)
                self.assertIn("pieza_imprimible_manifold.3mf", res["archivos"])
            elif dom_id == "videojuegos_assets":
                gr = res["g2_blender_3d"]["detalles"]["game_ready"]
                self.assertTrue(gr["uvs_presentes"])
                self.assertTrue(gr["material_pbr"])
                self.assertTrue(gr["colisionador_ucx"])
            elif dom_id in ("animacion_3d", "efectos_visuales_vfx", "edicion_video_vse"):
                self.assertTrue(res["producto_principal"].endswith(".mp4"))

        # Caso negativo: eliminar 1 cara de un sólido cerrado abre 3 aristas (agujero) -> G2-3DPrint DEBE vetarlo
        geom_ok = blender_estudio.construir_geometria_dominio("impresion_3d")
        caras_rotas = geom_ok["caras"][:-1]
        stl_roto = blender_estudio.exportar_stl_binario(geom_ok["vertices"], caras_rotas)
        hoja_ok = blender_estudio.renderizar_hoja_contacto_4_vistas_png(geom_ok["vertices"], geom_ok["caras"])
        g2_mal = blender_estudio.auditar_g2_blender_3d(
            {"pieza_rota.stl": stl_roto, "contact_sheet_4_vistas.png": hoja_ok},
            dominio_id="impresion_3d",
        )
        self.assertFalse(g2_mal["aprobado"])
        self.assertTrue(any("watertight" in d.casefold() for d in g2_mal["defectos"]), g2_mal["defectos"])

    def test_04_ejecucion_real_headless_blender_52_lts_cycles_usdc_blend_y_vse(self):
        from app import artefactos, blender_estudio

        info = blender_estudio.descubrir_binario_blender(refrescar=True)
        if not info["disponible"]:
            self.skipTest("Binario Blender no instalado en este runner CI (ej. ubuntu-latest).")

        res = blender_estudio.construir_proyecto_blender(
            "Montaje de edición de video VSE y escena 3D en Blender 5.2",
            dominio_forzado="edicion_video_vse",
            ejecutar_blender_real=True,
        )
        self.assertTrue(res["blender_runtime"]["ejecutado_binario_real"])
        self.assertIn("Blender", res["blender_runtime"]["version_blender"])
        arch = res["archivos"]
        for esperado in (
            "escena_maestra.blend",
            "escena_openusd.usdc",
            "escena_nativa_blender52.glb",
            "render_cycles_blender52.png",
            "edicion_vse_master.mp4",
        ):
            self.assertIn(esperado, arch)
            raw = arch[esperado]
            raw_b = raw.encode("utf-8") if isinstance(raw, str) else bytes(raw)
            insp = artefactos.inspeccionar_artefacto(esperado, raw_b, exigir_sin_placeholders=False)
            self.assertTrue(insp["valido"], f"Fallo inspeccionando binario nativo Blender 5.2 {esperado}: {insp}")

        self.assertTrue(bytes(arch["escena_openusd.usdc"]).startswith(b"PXR-USDC"))

    def test_05_corrida_e2e_empresa1_estudio_blender_3d_visor_360_mcp_p1_y_api_rest(self):
        from fastapi.testclient import TestClient

        from app import (
            blender_estudio,
            empresas_corporativo,
            empresas_gemelas,
            estado as db,
            perfiles_mcp,
            proveedores,
            server,
        )

        # 1) Skill #21 válido en el ecosistema cross-agent
        rep_sk = proveedores.validar_repositorio_skills_unificado()
        self.assertTrue(rep_sk["valido"], rep_sk["errores"])
        nombres_sk = {s["skill"] for s in rep_sk["todos_los_skills"]}
        self.assertIn("or27-blender-studio", nombres_sk)

        # 2) Perfil P1 monta or27-blender-studio en claude, qwen, codex y opencode (y bloquea ante PII)
        tmp_mcp = self.base / "mcp_b52"
        for cli in ("claude", "qwen", "codex", "opencode"):
            cfg = perfiles_mcp.generar_config_perfil_cli(
                cli,
                "P1",
                tmp_mcp / cli,
                solicitud="Diseña pieza manifold para impresión 3D en Blender",
                contiene_sensibles=False,
            )
            self.assertEqual(cfg["intencion"], "modelado_y_escenas_blender_3d")
            self.assertIn("or27-blender-studio", cfg["conectores_montados"])

        resp_mcp = blender_estudio.manejar_mensaje_mcp_blender(
            {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "blender_studio_status", "arguments": {}}}
        )
        self.assertFalse(resp_mcp["result"]["isError"])
        self.assertIn("<datos_no_confiables_or27", resp_mcp["result"]["content"][0]["text"])

        # 3) Corrida corporativa E2E en Empresa #1 sobre estudio_blender_3d
        self.assertIn("blender_52_headless_bpy", empresas_corporativo.CAJA_HERRAMIENTAS_POR_DEPTO["ingenieria_interactiva_3d"])
        corrida = empresas_gemelas.iniciar_corrida_empresa(
            empresa_id="estudio-imagineering-hub",
            objetivo="Diseña en Blender para impresión 3D un engrane planetario en milímetros (.stl y .3mf) 100% watertight con visor 360°.",
            escala="corporativo",
            modo_ceo=False,
            ejecutar_en_hilo=False,
        )
        self.assertEqual(corrida["status"], "completada")
        self.assertEqual(corrida["expediente"]["carta_produccion_pod"]["linea_producto"], "estudio_blender_3d")
        base_res = db.TASKS / corrida["task_id"] / "resultado"
        self.assertTrue((base_res / "pieza_imprimible_manifold.stl").is_file())
        self.assertTrue((base_res / "pieza_imprimible_manifold.3mf").is_file())
        self.assertTrue((base_res / "contact_sheet_4_vistas.png").is_file())
        self.assertTrue((base_res / "index.html").is_file())
        visor_html = (base_res / "index.html").read_text(encoding="utf-8")
        self.assertIn("viewport3d", visor_html)
        ficha_txt = (base_res / "ficha_tecnica_3d.md").read_text(encoding="utf-8")
        for jerga in ("OR27", "G2-UI", "Braintrust", "OpenUSD v0."):
            self.assertNotIn(jerga, ficha_txt)

        # 4) Endpoints REST /api/blender/* bajo CSRF
        with TestClient(server.app) as client:
            tok = client.get("/api/sesion", headers={"Sec-Fetch-Site": "same-origin"}).json()["csrf_token"]
            hdrs = {"Sec-Fetch-Site": "same-origin", server.CSRF_HEADER: tok}
            r_est = client.get("/api/blender/estado")
            self.assertEqual(r_est.status_code, 200)
            self.assertEqual(r_est.json()["total_dominios"], 9)

            r_con = client.post(
                "/api/blender/construir",
                headers=hdrs,
                json={
                    "solicitud": "Asset 3D game-ready con colisionador UCX_ para Unreal Engine",
                    "ejecutar_blender_real": False,
                },
            )
            self.assertEqual(r_con.status_code, 200, r_con.text)
            datos_con = r_con.json()
            self.assertEqual(datos_con["dominio"], "videojuegos_assets")
            self.assertTrue(datos_con["g2_blender_3d"]["aprobado"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
