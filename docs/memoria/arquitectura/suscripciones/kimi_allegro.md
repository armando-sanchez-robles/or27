### Inventario vivo verificado de suscripción Kimi Allegro (\$99 USD/mes) y Kimi Code CLI `2.10.0`

> **Estado de integración en OR27:** *Discovery completado e integrado formalmente en [PLAN_ITERACION_7.md](../../../../docs/planes_historicos/PLAN_ITERACION_7.md) como el 4to pilar del Cuarteto Frontera (`Google` + `Anthropic` + `OpenAI` + `Moonshot Kimi`), pendiente de revisar si existen más suscripciones antes de modificar código runtime.*

#### A. Identidad de suscripción y modelos frontera activos sondeados en vivo (`managed:kimi-code`, `source=oauth`)
- **Suscripción confirmada:** **Moonshot AI Kimi `Allegro` (Premium mode · \$99 USD/mes)** con **5x créditos de agente**, hasta **4 tareas de agente concurrentes** (`background.max_running_tasks = 4`) / **8 subtareas Swarm**, acceso completo a **Kimi Code** (`https://api.kimi.com/coding/v1`) y desbloqueo de **`K3.1 Pro Highspeed`**.
- **Binario local verificado:** `C:\Users\arman\.kimi-code\bin\kimi.exe` versión **`2.10.0`** (`kimi doctor` 100 % `OK`, proveedor OAuth `managed:kimi-code` con servicios autenticados `moonshot_search` `/coding/v1/search` y `moonshot_fetch` `/coding/v1/fetch`).

| Modelo sondeado en vivo (`rc=0`) | Arquitectura y ventana | Esfuerzos y modalidades | Latencia sonda JSON real | Estado y rol estratégico óptimo |
|---|---|---|---:|---|
| **`kimi-code/k3.1-pro-highspeed`** *(Desbloqueado por Allegro \$99)* | **2.8T Sparse MoE** (`104B` activos, Gated DSA) · **`1,048,576` tokens (1.05M)** | `low`, `high`, `max` · `thinking` + `image_in` + **`video_in`** (`MoonViT-V2`) · velocidad **2x–3x** (`2x quota`) | **`7.48 s`** (`OK`) | **4ta familia independiente de alta velocidad**, especialista en **3D Web (`Three.js`/WebGL)**, código de largo horizonte (`65.7 %` Terminal-Bench 4.0) y análisis de `1.05M` tokens |
| **`kimi-code/k3.1-pro`** *(Flagship estándar)* | **2.8T Sparse MoE** · **`1,048,576` tokens (1.05M)** | `low`, `high`, `max` · `thinking` + `image_in` + **`video_in`** + `dynamically_loaded_tools` | **`10.54 s`** (`OK`) | Auditoría financiera/documental de `1.05M` tokens, código complejo a 1x consumo de cuota y 4to juez en consenso multi-proveedor |
| **`kimi-code/kimi-for-coding`** *(K2.8 Preview)* | **`1,048,576` tokens (1.05M)** | `low`, `high`, `max` · `thinking` + `image_in` + `video_in` | **`7.20 s`** (`OK`) | Respaldo ágil de generación de código con ventana de 1 millón de tokens |
| **`kimi-code/kimi-for-coding-highspeed`** *(K2.7 Code Highspeed)* | `262,144` tokens (`256k`) | `thinking` + `image_in` + `video_in` | Disponible en catálogo | Peldaño `economico`/rápido de la familia Kimi |
| `kimi-code/k3` y `kimi-code/k3-256k` | Marcados `Retiring Dec 18` en `config.toml` | Retirados en favor de `k3.1-pro` | Excluir de selección | Limpiar del catálogo activo |

#### B. Frontera de capacidades del plan Allegro (\$99/mes): qué es utilizable directo en OR27 vs. exclusivo de `kimi.com` Web
1. **Directamente utilizables desde OR27:**
   - **Hallazgo técnico clave — Transporte `kimi acp` (JSON-RPC 2.0 por `stdin`/`stdout`, verificado hoy `rc=0`):** soporta `promptCapabilities: {"image": true, "embeddedContext": true}` y `mcpCapabilities: {"http": true, "sse": true}` por `stdin`. Migrar OR27 de `kimi -p <argv>` a `kimi acp` **elimina el límite Windows de `32k` caracteres en línea de comandos** (desbloqueando el **1.05M de contexto real**) y **elimina la exposición del prompt en `argv`** (permitiendo retirar a `"kimi"` de `CLIS_ARGV_PROMPT` para tareas sensibles).
   - **Especialización en `3D Modeling / 3D Web`, `Full-Stack con BD` y `Docs/Sheets/Slides`:** K3.1 Pro tiene post-entrenamiento RL específico en **Three.js / WebGL / escenas 3D interactivas y simulaciones físicas**, que OR27 puede compilar, verificar con Playwright (`G2-UI`) y servir en vivo en el Sandbox privado de Cloud Run (`/preview/{id}/`).
   - **Servicios OAuth nativos `moonshot_search` y `moonshot_fetch` + endpoint compatible `/coding/v1` + perfiles `--agent-file` / `--skills-dir`.**
2. **Exclusivos del portal web `kimi.com` (o cubiertos nativamente por OR27 en GCP):**
   - El *Dashboard con task widgets*, los *50 GB de almacenamiento de proyectos web*, el *Website deployment* público en `kimi.com` y el *Swarm / Goal mode / Scheduled tasks* de la UI web no exponen API REST externa para OR27 (OR27 ya provee su propio motor DAG, `autonomia.py` y Cloud Run Preview privado).
   - **`Kimi Claw` (OpenClaw alojado 24/7 en la nube de Kimi):** útil como puente externo opcional de mensajería móvil (Telegram/WhatsApp/Discord), pero por Zero-Trust nunca debe recibir credenciales GCP; si se conecta a OR27, debe hacerlo únicamente como cliente externo autenticado con una **Virtual API Key (`or27_vk_*`)** acotada por RBAC y compuerta HITL.

#### C. Lo agregado personalmente por el usuario en `~/.kimi-code` y los 3 bloqueos actuales detectados en OR27
1. **Lo agregado por el usuario:** `~/.kimi-code/mcp.json` ya contiene la misma **suite de 8 MCPs científicos** (`openalex`, `arxiv`, `semantic-scholar`, `crossref`, `pubmed`, `europepmc`, `google-scholar`, `core`), y `config.toml` fija `default_model = "kimi-code/k3.1-pro"` con `effort = "max"`.
2. **Por qué `kimi` está hoy BLOQUEADO y limitado en OR27 (`app/cli_principales.py`):**
   - **Autobloqueo por `mcp.json` (`cli_principales.py:73-74`):** el adaptador actual lanza `raise Fallo("perfil", "Kimi tiene integraciones MCP adicionales")` en cuanto detecta que existe `~/.kimi-code/mcp.json`, **apagando por completo a Kimi** pese a que verificamos hoy en vivo que `--agent-file` con `tools: []` bloquea el 100 % de herramientas y MCPs.
   - **Resolución de ruta en Windows (`cli_principales.py:42`):** busca solo en `PATH` sin fallback explícito a `~/.kimi-code/bin/kimi.exe`.
   - **Cuello de botella `-p <argv>` (`cli_principales.py:80-82`) + omisión de `k3.1-pro-highspeed` + brecha FinOps:** trunca a `32k` unidades UTF-16 (desperdiciando el 98.5 % de la ventana de `1.05M`), no habilita `k3.1-pro-highspeed` y `precios_modelos.json` aún no registra `"kimi"` como suscripción plana pagada (`desembolso_neto_usd = $0.00`).
