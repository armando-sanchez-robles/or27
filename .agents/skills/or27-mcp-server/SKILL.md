---
name: or27-mcp-server
description: Contratos Zero-Trust del servidor MCP oficial de OR27 (or27-orchestrator) en stdio y Streamable HTTP (/api/mcp) para que otras IAs deleguen tareas verificadas G0-G1-G2.
---

# Servidor MCP Oficial de OR27 (`or27-orchestrator`)

## 1. Propósito y Transportes Duales

`app/mcp_servidor.py` expone **OR27 v6.0** como un servidor **Model Context Protocol (MCP)** completo (JSON-RPC 2.0 `2024-11-05` y `2025-03-26`) para que agentes externos (Antigravity, Claude Desktop/Code, OpenAI Codex, Moonshot Kimi, Qwen Code, Z.ai OpenCode, Cursor o clientes HTTP remotos) deleguen tareas complejas verificadas por `G0 -> G1 -> Ejecución Aislada -> G2`.

1. **Transporte local `stdio` (NDJSON y `Content-Length:` auto-detectado):**
   ```bash
   python -X utf8 -B -m app.mcp_servidor --stdio
   ```
   - En `OR27_MCP_BACKEND=auto` (predeterminado), si Uvicorn responde en `OR27_MCP_API_URL` (`http://127.0.0.1:8765`), delega por HTTP reflejando eventos SSE en la UI web; si Uvicorn está apagado, ejecuta directamente contra el almacén transaccional local.
2. **Transporte Streamable HTTP (`POST /api/mcp`):**
   - Disponible en `http://127.0.0.1:8765/api/mcp` (descubrimiento en `GET /api/mcp/estado` y plantillas listas en `GET /api/mcp/clientes` o `--imprimir-config`).
   - Autenticable con **Virtual API Keys (`or27_vk_*`)** emitidas en `POST /api/gobierno/claves` vía `Authorization: Bearer <clave>`, aplicando cuotas RPM/TPM, listas blancas `allowed_models`, tope diario FinOps y auditoría en `credential_audit_log`.

## 2. Las 12 Herramientas, 4 Recursos y 3 Prompts Expuestos

- **Descubrimiento y Catálogo:** `or27_capabilities_and_health`, `or27_search_task_catalog` (16 categorías · 128 plantillas `T-01.1`..`T-16.8`).
- **Orquestación Autónoma Multi-Turno:** `or27_create_task` (con `wait_seconds` opcional), `or27_get_task_status`, `or27_continue_task`, `or27_read_artifact` (verifica hash SHA-256 en disco), `or27_control_task` (`cancel`, `resume`, `verify_audit_chain`).
- **Ejecución Aislada y Oráculos Deterministas:** `or27_execute_sandbox` (`e2b_sandbox` `<150 ms`, `modal_gpu` `<3 s`, `vertex_sandbox`, `cloud_run_job`), `or27_symbolic_math_oracle` (`Wolfram|Alpha` + `G2-Math`), `or27_route_optimizer_vrp` (`NVIDIA cuOpt` + Held-Karp exacto), `or27_fast_asic_triage` (`Cerebras CS-3 ~2,100 tok/s <-> Groq LPU` + `Prompt Guard 2`) y `or27_finops_and_sca_audit` (`FOCUS 1.1` + `Google OSV.dev` CVSS v3.1).
- **Recursos:** `or27://sistema/capacidades`, `or27://sistema/finops`, `or27://guia/categorias`, `or27://tareas/recientes`.

## 3. Invariantes de Seguridad Zero-Trust

1. **Escudo Anti-Recursión (`OR27_SUBAGENTE_INTERNO=1`):** `entorno_modelo()` purga `OR27_VIRTUAL_*` / `OR27_MCP_*` e inyecta `OR27_SUBAGENTE_INTERNO=1` en todos los CLIs subordinados. `or27-mcp` rechaza cualquier `tools/call` originada desde un subagente interno para impedir bucles infinitos.
2. **HITL Inviolable:** jamás existe herramienta MCP para auto-aprobar compuertas humanas (`esperando_aprobacion` en Perfil `P2`); solo un humano puede aprobarlas en la UI de OR27.
3. **Confinamiento de PII y Cero Secretos:** `G0`/DLP bloquea `P1` y sandboxes comunitarios externos (`Modal`/`Kaggle`/`E2B`) cuando detecta PII, y toda salida MCP redacta tokens y `or27_vk_*`.
