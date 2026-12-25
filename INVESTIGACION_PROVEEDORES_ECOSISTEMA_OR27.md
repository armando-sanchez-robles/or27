# Investigación Arquitectónica · Proveedores Gratuitos ($0) y Micro-Suscripciones (<= $20 USD/mes) de Alto ROI para OR27 v4.5

**Fecha de verificación:** 23 de diciembre de 2026  
**Base auditada:** [MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md) (`OR27 v4.5` · 10 familias LLM frontera sobre 9 suscripciones planas + Google Cloud `or27-lab-2026` + Kaggle Zero-Trust + $500 USD/mes en bolsas de créditos gratuitos)

> [!IMPORTANT]
> **Regla de oro de filtrado:** OR27 **no necesita otro chat LLM generalista** (ya tienes 10 familias frontera en 9 planes planos) ni SaaS de trazas LLM (ya exportas OpenTelemetry nativo a Cloud Trace y BigQuery FOCUS). Todo proveedor incluido aquí —sea **$0/mes** o micro-suscripción de **$4 a $20 USD/mes (precio real mes a mes, sin amarre anual forzoso)**— desbloquea una **capacidad física, de infraestructura, multimodal 3D/SVG/SFX, de datos auditados o de seguridad** que hoy no existe en OR27 v4.5.

---

## 1. Mapa de los 7 Huecos Reales de OR27 v4.5 y Qué Proveedor Cierra Cada Uno

```mermaid
flowchart LR
    subgraph OR27["7 Huecos Estructurales en OR27 v4.5"]
        H1["1. GPU Instantanea (<2s)<br/>y H100 / Blackwell ZeroGPU"]
        H2["2. Topologias Multi-Contenedor<br/>(Postgres por App, Redis, Colas, WebSockets 24/7)"]
        H3["3. Assets 3D Reales (.GLB PBR),<br/>Vectores (.SVG) y Audio SFX / Clonacion"]
        H4["4. Navegadores Stealth en la Nube<br/>y Crawling JS Masivo (15k pags/mes)"]
        H5["5. Auditoria CVE de Dependencias (SCA)<br/>y CI Privado / Codespaces"]
        H6["6. Finanzas Auditadas / Mercados<br/>y Computo Simbolico Exacto"]
        H7["7. Audio Masivo (>50 MiB),<br/>Guardrails <35ms y Optimizacion MILP GPU"]
    end

    H1 --> S1["Modal ($30/mes gratis)<br/>+ Hugging Face PRO ($9/mes)"]
    H2 --> S2["Neon ($0) + Upstash ($0)<br/>+ Cloudflare Paid ($5/mes) + Railway Hobby ($5/mes)"]
    H3 --> S3["Tripo3D / Meshy Pro ($20/mes)<br/>+ Recraft ($12-$20/mes / API SVG)<br/>+ ElevenLabs Starter ($6/mes)"]
    H4 --> S4["Firecrawl Hobby ($19/mes)<br/>+ Browserbase Dev ($20/mes)<br/>+ Tavily Free ($0)"]
    H5 --> S5["Google OSV.dev ($0 sin llave)<br/>+ SonarQube ($0) + GitHub Pro ($4/mes)"]
    H6 --> S6["SEC EDGAR + FRED + Alpaca/Tiingo ($0)<br/>+ Wolfram Alpha LLM API (2,000/mes $0)"]
    H7 --> S7["Deepgram ($200 sin caducidad)<br/>+ Groq/Cerebras ($0) + NVIDIA cuOpt/BioNeMo ($0)"]
```

---

## 2. Nivel A · Proveedores Gratuitos y Créditos Sin Costo ($0.00/mes)

| # | Proveedor | Costo | Cuota Gratuita Verificada (Dic 2026) | Hueco Exacto que Cierra en OR27 | "Letra Chiquita" / Regla Zero-Trust |
|---|---|---:|---|---|---|
| **A1** | **Google `OSV.dev` API** | **$0.00** | REST API ilimitada (`POST /v1/querybatch`) sin llave ni cuenta | **SCA en `G2-Sec`** ([app/verificacion_seguridad_codigo.py](app/verificacion_seguridad_codigo.py)): audita CVEs en `requirements.txt` y `package.json` | Superior a Snyk Free (que corta a los 200 tests/mes) |
| **A2** | **SEC EDGAR + FRED + Tiingo/Alpaca Free** | **$0.00** | `data.sec.gov` (XBRL `10-K`/`10-Q` sin llave) + `FRED` macro + `Alpaca IEX` / `Twelve Data Basic` (800/día) | **Finanzas reales en `P1`:** estados financieros auditados, tasas Fed y series OHLCV reales para libros `.xlsx` | SEC exige cabecera `User-Agent` válida; envolver todo con escudo `nonce` |
| **A3** | **Wolfram\|Alpha LLM API** | **$0.00** | **2,000 llamadas/mes gratis** (uso no comercial / prototipado) | **Oráculo matemático/físico determinista:** integrales simbólicas, EDOs, constantes físicas y actuaría sin alucinaciones | Licencia no comercial; ideal para verificación científica en `P1` y `G2` |
| **A4** | **Modal (`modal.com` Starter)** | **$0.00** | **$30 USD/mes gratis recurrentes** al segundo (`T4`, `L4`, `A100`, `H100`, `B200`), 10 GPUs, 1 TiB egress | **GPU Serverless `<2 s`** en [app/gcp_ejecucion.py](app/gcp_ejecucion.py) cuando esperar ~60 s de notebook Kaggle es lento | Fijar región cobra `1.15x–1.75x`; poner tope duro local en `$28/mes` en `finops.py` |
| **A5** | **Neon Serverless Postgres** | **$0.00** | **100 proyectos**, 10 *branches* Copy-on-Write/proy, `100 CU-h/mes`, 1 GB/proy (20 GB total) + MCP oficial | **PostgreSQL real aislado por cada App Full-Stack** entregada, sin tocar `or27-pg-central` | Despierta en `<500 ms` (evita el límite de 2 proyectos y pausa de 7 días de Supabase Free) |
| **A6** | **Upstash (`Redis` + `QStash`)** | **$0.00** | Redis HTTPS serverless + `QStash` **1,000 mensajes/día** (colas FIFO + cron HTTP) | **Caché Redis, sesiones y tareas diferidas** para apps generadas por OR27 | **Trampa crítica:** **NO registrar tarjeta** (agregar tarjeta convierte toda la cuenta a pago) |
| **A7** | **NVIDIA NIM (`build.nvidia.com`)** | **$0.00** | Developer Program: endpoints gratuitos rate-limited (`cuOpt`, `BioNeMo`, `Cosmos`) | **Investigación de Operaciones en GPU (`cuOpt` VRP/MILP)** y **plegado biomolecular (`BioNeMo`)** | Uso de desarrollo/prototipado; contenedores NIM descargables |
| **A8** | **Deepgram (`Nova-3` + `Aura`)** | **$0.00** | **$200 USD de crédito gratis SIN caducidad y SIN tarjeta** (~700+ horas STT) | **Audio masivo `>50 MiB`** ([app/audio.py](app/audio.py)), diarización multi-hablante y voz WebSocket `<300 ms` | Sin tarjeta nunca cobra excedentes |
| **A9** | **Groq LPU + Cerebras Cloud** | **$0.00** | *Groq:* `Prompt Guard 2` + `Whisper v3 Turbo` (8 h/día)<br>*Cerebras:* **1,000,000 tok/día** a `~2,000 tok/s` | **Clasificador anti-injection `<35 ms`** en `G0` y subtareas síncronas ultrarrápidas | Ventana Free acotada (`~8k` en Cerebras); no usar para código largo |
| **A10** | **Tavily + Cohere `Rerank 3.5`** | **$0.00** | **1,000 búsquedas/mes** en Tavily + **1,000 llamadas/mes** en Cohere Rerank 3.5 (ambos sin tarjeta) | **Búsqueda web agéntica** y **Cross-Encoder Reranking multilingüe** sobre `pgvector` + FTS | Bloquear en `P1` cuando `contiene_sensibles=True` |
| **A11** | **E2B (`Sandbox` + `Desktop`)** | **$0.00** | **$100 USD crédito inicial** (*one-time* Hobby) en MicroVMs Firecracker `<150 ms` | **Escritorio Linux GUI aislado (`E2B Desktop`)** para pruebas *Computer Use* | Crédito único (no mensual recurrente) |

---

## 3. Nivel B · Catálogo de Micro-Suscripciones Pagadas (<= $20 USD/mes, Pago Mensual Real)

Ordenadas de **$4 a $20 USD/mes** evaluando estrictamente cuánto valor **nuevo y no redundante** agregan a OR27 v4.5:

| # | Proveedor y Plan | Precio Mes a Mes | Qué Desbloquea Exactamente (Verificado Dic 2026) | Hueco Crítico de OR27 que Resuelve | Veredicto de ROI para OR27 |
|---|---|---:|---|---|---|
| **B1** | **GitHub Pro** *(Personal)* | **$4.00 / mes** | **$18 USD/mes incluidos en cómputo GitHub Actions** en repos privados, **180 core-hours/mes + 20 GB en Codespaces**, 2 GB Packages, *Rulesets/CODEOWNERS* privados | Permite pasar repositorios a **privados** sin quedarte sin minutos de CI (`.github/workflows/ci.yml`) y te da **180 h-núcleo/mes de VM Linux dev** | **ROI Altísimo ($4 -> $18 en cómputo CI + Codespaces)** |
| **B2** | **Cloudflare Workers Paid** | **$5.00 / mes** | `10M req/mes`, `30M CPU-ms`, **`R2` (10 GB, $0 egress)**, **`D1` SQLite**, **`Queues`**, **`Durable Objects` (WebSockets con estado)** y **`Browser Rendering` (Chrome headless)** + MCP oficial | Publicación edge permanente **$0 egress** para apps/escenas 3D/videos generados + **WebSockets persistentes** que Cloud Run scale-to-zero corta | **Top #1 Infraestructura Edge ($5/mes)** |
| **B3** | **Railway Hobby** | **$5.00 / mes** *(incluye $5 en uso)* | Despliegue multi-servicio real (**Docker + Postgres + Redis + Kafka/RabbitMQ + Workers 24/7**) en red privada interna facturado al segundo contra los $5 incluidos | Rompe de raíz el **límite de contenedor único** de [MEMORIA_DISENO_OR27.md](MEMORIA_DISENO_OR27.md) para arquitecturas de microservicios reales | **Top #1 Sandboxes Multi-Contenedor ($5/mes con *Usage Cap* activo)** |
| **B4** | **ElevenLabs Starter** | **$6.00 / mes** *($5/mes anual)* | `30,000 créditos/mes` con **REST API**, **Instant Voice Cloning** (clonación instantánea de voz), **Sound Effects API (SFX foley)**, doblaje y licencia comercial | `MiniMax speech-2.8-hd` hace locución, pero **no genera efectos de sonido SFX foley ni clona voces por API** para tus videos 2K en `estudio_multimedia_h3` | **Alto ROI Audiovisual ($6/mes)** |
| **B5** | **Hugging Face PRO** | **$9.00 / mes** | **`8x` cuota diaria `ZeroGPU`** (acceso prioritario a `H200` / `RTX PRO 6000 Blackwell`), **`1 TB` almacenamiento privado**, $2/mes créditos Inference, 10 ZeroGPU Spaces con **SSH Dev Mode** y `huggingface.co/mcp` | Multiplica por 8 la capacidad gratuita de correr **1.5M+ modelos especializados no-LLM** (`TabPFN`, `SAM-2`, visión médica) y suma **1 TB privado** | **Top #1 IA Open-Weights & Datos ($9/mes)** |
| **B6** | **Recraft Basic** *(o Paquetes API SVG)* | **$12.00 / mes** *(API prepago desde $10 sin caducar)* | Generación nativa de **vectores `.svg` reales y editables** (logos, iconos UI, ilustraciones vectoriales con paleta hexadecimal exacta), 1,000 créditos/mes y modo privado | Vertex `Imagen 3/4` solo entrega píxeles `.png`; **Recraft entrega `.svg` vectorial limpio** inyectable directo en el código HTML/React generado por OR27 | **Alto ROI Frontend/Diseño** *(para OR27 conviene comprar paquete API prepago de $10–$20 que no caduca: `~$0.08/SVG`)* |
| **B7** | **Firecrawl Hobby** | **$19.00 / mes** *($16/mes anual)* | **`15,000 páginas/mes`** (15x el plan Free), renderizado JS completo en SPAs, `/extract` a JSON tipado, `/crawl` recursivo a Markdown limpio y servidor MCP oficial | Alimenta el Perfil `P1` ([app/perfiles_mcp.py](app/perfiles_mcp.py)) con extracción masiva de portales dinámicos modernos donde un lector HTTP simple recibe HTML vacío | **Excelente si haces investigación web/scraping intensivo** |
| **B8** | **Tripo3D Pro** o **Meshy Pro** | **$20.00 / mes** | **REST API + MCP** con **3,000 créditos/mes (Tripo3D)** o **1,000 créditos/mes (Meshy)** para *Text-to-3D* e *Image-to-3D*, exportando **mallas `.glb` / `.obj` / `.fbx` con texturas PBR y rigging** | **Revoluciona `web_3d_interactiva` (`Three.js`/WebGL):** pasa de cubos/esferas primitivas en código a **objetos, personajes y escenarios 3D `.glb` reales con texturas PBR** cargados con `GLTFLoader` | **Top #1 Diferenciador para Apps y Juegos 3D Web ($20/mes)** |
| **B9** | **Browserbase Developer** | **$20.00 / mes** | **`100 horas/mes` de navegadores Chrome headless en la nube**, 25 sesiones concurrentes, Playwright CDP remoto, *Stealth* + 1 GB proxy residencial, *Session Replay* y MCP Stagehand | Ejecuta pruebas visuales `G2-UI` y automatizaciones E2E en navegadores cloud aislados **sin consumir RAM local de tu PC Windows** ni inflar la imagen de Cloud Run | **Alto ROI para QA E2E (`G2-UI`) y automatización web compleja** |
| **B10** | **Vercel Pro** | **$20.00 / mes** *(incluye $20 en Fluid Compute)* | `1 TB` transferencia, `10M` edge requests, **$20 en créditos Fluid Compute**, *Preview Deployments* automáticos y servidor MCP oficial de Vercel | Hosting comercial pulido para proyectos `Next.js` / `React` generados por OR27 *(aunque **Cloudflare $5 + Railway $5 = $10/mes** cubre más arquitecturas por la mitad)* | **Opcional (solo si priorizas ecosistema Next.js puro)** |

---

## 4. Transparencia Financiera: Planes que Aparentan <= $20/mes pero Rebasan el Tope en Pago Mensual

> [!WARNING]
> Varios proveedores anuncian tarifas de `$16–$19/mes` en grande, pero esa cifra **exige pagar 1 año completo por adelantado** y su cobro mes a mes supera los $20 USD:
> - **ElevenLabs Creator:** cuesta **$22.00/mes** en facturación mensual (`$18.33/mes` solo pagando $220 anuales). Para mantenerte `<= $20/mes` usa **ElevenLabs Starter ($6/mes)**.
> - **Financial Modeling Prep (FMP) Starter:** cuesta **$29.00/mes** mensual (`$19/mes` solo pagando $228 anuales). Quédate en $0 combinando **`SEC EDGAR` + `FRED` + `Tiingo Starter ($0)` + `Twelve Data Basic ($0)`**.
> - **Twelve Data Grow / Tiingo Power:** cuestan **$29/mes** y **$30/mes** respectivamente (rebasan el límite de $20/mes).
> - **Recraft Web vs. API:** la suscripción web Basic ($12/mes) **no incluye créditos de la REST API**; la API de Recraft funciona con paquetes prepagados separados que **no caducan** (puedes cargar **$10 o $20 una sola vez** en la API sin suscripción recurrente, lo cual es incluso mejor para OR27).

---

## 5. Tres "Combos" Estratégicos Recomendados para OR27 v4.5

Dependiendo de qué tipo de proyectos quieras potenciar más en OR27, estas combinaciones maximizan capacidades sin duplicar nada de lo que ya pagas:

1. **Combo A · "Infraestructura Full-Stack Sin Límites + IA Especializada" ($19 USD/mes total para 3 proveedores + todo el Nivel A $0):**
   - **Cloudflare Workers Paid ($5/mes)** + **Railway Hobby ($5/mes)** + **Hugging Face PRO ($9/mes)** = **$19.00 USD/mes**.
   - *Efecto en OR27:* rompes el límite de contenedor único (microservicios con Postgres/Redis/colas en Railway + WebSockets y hosting $0 egress en Cloudflare) y sumas `8x ZeroGPU` Blackwell/H200 + `1 TB` privado + `huggingface.co/mcp` + `Modal $30/mes gratis` + `OSV.dev` + `SEC EDGAR`.
2. **Combo B · "Estudio 3D Web AAA, Diseño Vectorial SVG y Cine SFX" ($20–$26/mes + Recraft API prepago $10 único):**
   - **Tripo3D Pro o Meshy Pro ($20/mes)** para generar mallas `.glb` PBR reales por API en `web_3d_interactiva` (`Three.js`), complementado con un paquete **prepago sin caducidad de $10 en Recraft API** (`.svg` vectoriales reales) y/o **ElevenLabs Starter ($6/mes)** para SFX foley y clonación de voz en `estudio_multimedia_h3`.
3. **Combo C · "DevSecOps Privado + QA Browser Cloud" ($23–$24/mes total):**
   - **GitHub Pro ($4/mes)** (repos privados con $18/mes de CI Actions incluidos + 180 core-hours Codespaces) + **Browserbase Developer ($20/mes)** (100 h/mes de Chrome headless en la nube para `G2-UI`) o **Firecrawl Hobby ($19/mes)** (15,000 páginas JS/mes para `P1`).
