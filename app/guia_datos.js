"use strict";

/*
 * OR27 v7.0 · Guía Maestra Interactiva, Diagramas de Arquitectura e Inventario Exhaustivo de Tareas
 * 16 Categorías · 128 Tipos de Tareas Ejecutables · 5 Diagramas SVG Interactivos · 8 Flujos Operativos
 * Cero secretos · Cero PII · Sin dependencias ni CDNs externos.
 */

window.OR27_GUIA_MAESTRA = {
  version: "OR27 v7.0",
  kpis: [
    {etiqueta: "Taxonomía Ejecutable", valor: "16 Categorías · 128 Tareas", detalle: "Plantillas listas para cargar en 1 clic"},
    {etiqueta: "Federación Cognitiva", valor: "10 Familias · 9 Suscripciones", detalle: "$0.00 costo marginal en rutas planas"},
    {etiqueta: "Cómputo y Sandboxes", valor: "8 Carriles Aislados + Preview", detalle: "Cloud Run · Modal GPU · E2B · Kaggle · Vertex · Colab"},
    {etiqueta: "Ecosistema y Compuertas", valor: "17 Conectores · G0→G1→G2+", detalle: "$830 USD en bolsas gratuitas protegidas"}
  ],

  diagramas: [
    {
      id: "pipeline-maestro",
      titulo: "1 · Flujo Maestro G0 → G1 → Ejecución → G2 → SHA-256",
      subtitulo: "Ciclo completo Zero-Trust desde la solicitud hasta el entregable certificado y auditable",
      resumen: "Toda tarea atraviesa cinco barreras deterministas: saneamiento de entrada y DLP/Prompt Guard 2 en G0, planificación DAG con privilegio mínimo en G1, ejecución sin credenciales en uno de los 8 carriles aislados, verificación ciega e inspectores de formato/seguridad en G2 junto a un revisor independiente en P0, y sellado criptográfico SHA-256 con contabilidad FinOps FOCUS 1.1.",
      svg: `<svg viewBox="0 0 980 390" role="img" aria-label="Diagrama del flujo maestro extremo a extremo en OR27">
        <title>Flujo Maestro Extremo a Extremo OR27 v7.0</title>
        <defs>
          <marker id="ag1" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#0a7059"/>
          </marker>
          <marker id="agWarn" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#b4690e"/>
          </marker>
        </defs>
        <rect x="8" y="8" width="964" height="374" rx="16" fill="#f7fbf9" stroke="#cbe0d7"/>
        <text x="26" y="34" fill="#095845" font-size="13" font-weight="700">PLANO DE CONTROL ZERO-TRUST · OR27 v7.0 (us-central1 + Federación de 10 Familias Frontera)</text>

        <!-- Fila superior: Ingreso -> G0 -> Memoria -> G1/Selector -->
        <rect x="24" y="54" width="166" height="92" rx="12" fill="#ffffff" stroke="#8ec7b3" stroke-width="1.6"/>
        <text x="38" y="76" fill="#0a7059" font-size="11" font-weight="700">1. INGRESO &amp; BROKER</text>
        <text x="38" y="95" fill="#102424" font-size="11">UI SSE / Virtual Key</text>
        <text x="38" y="112" fill="#586c6a" font-size="10">CSRF HMAC + Rate Limit</text>
        <text x="38" y="128" fill="#586c6a" font-size="10">Cola PG SKIP LOCKED</text>

        <line x1="190" y1="100" x2="220" y2="100" stroke="#0a7059" stroke-width="2" marker-end="url(#ag1)"/>

        <rect x="224" y="54" width="210" height="92" rx="12" fill="#eaf7f1" stroke="#0a7059" stroke-width="1.8"/>
        <text x="238" y="76" fill="#065745" font-size="11" font-weight="700">2. COMPUERTA G0 (ESCUDO)</text>
        <text x="238" y="95" fill="#102424" font-size="11">DLP L1 + Cloud DLP L2</text>
        <text x="238" y="112" fill="#102424" font-size="10">Groq Prompt Guard 2 (&lt;35 ms)</text>
        <text x="238" y="128" fill="#095845" font-size="10">Sobre Nonce + Confinamiento PII</text>

        <line x1="434" y1="100" x2="464" y2="100" stroke="#0a7059" stroke-width="2" marker-end="url(#ag1)"/>

        <rect x="468" y="54" width="220" height="92" rx="12" fill="#ffffff" stroke="#8ec7b3" stroke-width="1.6"/>
        <text x="482" y="76" fill="#0a7059" font-size="11" font-weight="700">3. MEMORIA HÍBRIDA L1-L3</text>
        <text x="482" y="95" fill="#102424" font-size="11">Cloud SQL pgvector (768d)</text>
        <text x="482" y="112" fill="#586c6a" font-size="10">FTS Español/Simple + RRF</text>
        <text x="482" y="128" fill="#095845" font-size="10">L3: Cohere Rerank 5.0 Pro</text>

        <line x1="688" y1="100" x2="718" y2="100" stroke="#0a7059" stroke-width="2" marker-end="url(#ag1)"/>

        <rect x="722" y="54" width="232" height="92" rx="12" fill="#eaf7f1" stroke="#0a7059" stroke-width="1.8"/>
        <text x="736" y="76" fill="#065745" font-size="11" font-weight="700">4. G1 · DAG &amp; SELECTOR</text>
        <text x="736" y="95" fill="#102424" font-size="11">10 Familias + Circuit Breakers</text>
        <text x="736" y="112" fill="#102424" font-size="10">Privilegio Mínimo + Perfil P0..P3</text>
        <text x="736" y="128" fill="#095845" font-size="10">FinOps Simulación / Enforcement</text>

        <!-- Conector descendente -->
        <path d="M 838 146 L 838 178 L 838 190" fill="none" stroke="#0a7059" stroke-width="2" marker-end="url(#ag1)"/>

        <!-- Fila inferior derecha a izquierda: Ejecucion -> G2 -> Revisor Cruzado -> Cierre -->
        <rect x="706" y="194" width="248" height="106" rx="12" fill="#102323" stroke="#2c6b5a" stroke-width="1.8"/>
        <text x="720" y="216" fill="#96e6c7" font-size="11" font-weight="700">5. EJECUCIÓN AISLADA (0 LLAVES)</text>
        <text x="720" y="235" fill="#ffffff" font-size="10.5">• Cloud Run Jobs (UID 65534, 0 IAM)</text>
        <text x="720" y="251" fill="#d7efe6" font-size="10">• Preview /preview/{id}/ + Neon + Upstash</text>
        <text x="720" y="267" fill="#d7efe6" font-size="10">• Modal GPU &lt;3s · E2B &lt;150ms / Desktop</text>
        <text x="720" y="283" fill="#d7efe6" font-size="10">• Vertex · Colab · Kaggle 2xT4 / TPU v5e-8</text>

        <line x1="706" y1="247" x2="672" y2="247" stroke="#0a7059" stroke-width="2" marker-end="url(#ag1)"/>

        <rect x="442" y="194" width="226" height="106" rx="12" fill="#eaf7f1" stroke="#0a7059" stroke-width="1.8"/>
        <text x="456" y="216" fill="#065745" font-size="11" font-weight="700">6. VETO DETERMINISTA G2</text>
        <text x="456" y="235" fill="#102424" font-size="10.5">• G2-Test: or27_verificacion.py ciego</text>
        <text x="456" y="251" fill="#102424" font-size="10">• G2-Sec: AST + XSS + OpenAPI + OSV</text>
        <text x="456" y="267" fill="#102424" font-size="10">• G2-UI (WebGL) · G2-Math (Wolfram)</text>
        <text x="456" y="283" fill="#095845" font-size="10">• G2-Office (.xlsx 0 err) · G2-Media</text>

        <line x1="442" y1="247" x2="408" y2="247" stroke="#0a7059" stroke-width="2" marker-end="url(#ag1)"/>

        <rect x="214" y="194" width="190" height="106" rx="12" fill="#ffffff" stroke="#8ec7b3" stroke-width="1.6"/>
        <text x="228" y="216" fill="#0a7059" font-size="11" font-weight="700">7. REVISOR CRUZADO P0</text>
        <text x="228" y="235" fill="#102424" font-size="10.5">Familia B ≠ Productor A</text>
        <text x="228" y="251" fill="#586c6a" font-size="10">Entropía H · Árbitro Fable 5.2</text>
        <text x="228" y="267" fill="#586c6a" font-size="10">G2+ Cuádruple Multi-Lab</text>
        <text x="228" y="283" fill="#095845" font-size="10">P2 HITL esperando_aprobacion</text>

        <line x1="214" y1="247" x2="184" y2="247" stroke="#0a7059" stroke-width="2" marker-end="url(#ag1)"/>

        <rect x="24" y="194" width="156" height="106" rx="12" fill="#dff3e9" stroke="#0a7059" stroke-width="1.8"/>
        <text x="36" y="216" fill="#065745" font-size="11" font-weight="700">8. ENTREGA &amp; BÓVEDA</text>
        <text x="36" y="235" fill="#102424" font-size="10.5">Hash Chain SHA-256</text>
        <text x="36" y="251" fill="#102424" font-size="10">Signed URLs V4 (GCS)</text>
        <text x="36" y="267" fill="#102424" font-size="10">Google Drive 30 TB</text>
        <text x="36" y="283" fill="#095845" font-size="10">Ledger FOCUS + OTel</text>

        <!-- Bucle de autocorreccion acotada -->
        <path d="M 309 300 L 309 346 L 830 346 L 830 304" fill="none" stroke="#b4690e" stroke-width="1.8" stroke-dasharray="6 4" marker-end="url(#agWarn)"/>
        <rect x="404" y="330" width="330" height="28" rx="8" fill="#fff7e8" stroke="#e7b96b"/>
        <text x="418" y="348" fill="#875414" font-size="10.2" font-weight="600">Autocorrección acotada (máx. 3 rondas + DetectorConvergencia SHA-256)</text>
      </svg>`,
      etapas: [
        {paso: "G0 · Admisión y Escudo", detalle: "Redacta PII/secretos en milisegundos, clasifica inyección indirecta con Llama Prompt Guard 2 (<35 ms), encapsula adjuntos/datos externos en sobres con nonce criptográfico y marca contiene_sensibles para confinar la tarea."},
        {paso: "G1 · Planificación y Selección", detalle: "Construye un DAG verificable, elige la familia óptima entre las 10 disponibles respetando Circuit Breakers y presupuestos FinOps, y monta solo el perfil MCP mínimo requerido (P0 por defecto)."},
        {paso: "Ejecución sin Credenciales", detalle: "entorno_modelo() purga todas las llaves cloud/API/DB antes de lanzar CLIs o contenedores. Los runners operan como UID 65534 con 0 permisos IAM."},
        {paso: "G2 y Revisión Multi-Familia", detalle: "Un modelo de familia distinta genera pruebas ciegas (or27_verificacion.py), los inspectores binarios validan formato/seguridad/matemática y otro revisor aislado en P0 emite el veredicto final."}
      ]
    },
    {
      id: "enrutamiento-carriles",
      titulo: "2 · Árbol de Enrutamiento de los 8 Carriles de Cómputo",
      subtitulo: "Cómo decide OR27 dónde ejecutar código, GPUs, TPUs, escritorios Linux y aplicaciones Full-Stack",
      resumen: "OR27 combina latencia sub-segundo, potencia GPU/TPU gratuita y aislamiento empresarial en Google Cloud. Si G0 detecta datos personales o confidenciales (PII), bloquea automáticamente los carriles comunitarios externos y confina la carga en GCP us-central1.",
      svg: `<svg viewBox="0 0 980 410" role="img" aria-label="Árbol de decisión de los 8 carriles de cómputo de OR27">
        <title>Árbol de Enrutamiento de los 8 Carriles Aislados de OR27</title>
        <defs>
          <marker id="ag2" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#0a7059"/>
          </marker>
          <marker id="agPii" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#a63224"/>
          </marker>
        </defs>
        <rect x="8" y="8" width="964" height="394" rx="16" fill="#f7fbf9" stroke="#cbe0d7"/>
        <text x="26" y="34" fill="#095845" font-size="13" font-weight="700">MATRIZ DE DECISIÓN DE CÓMPUTO AISLADO · 8 CARRILES + GUARDIA DE CONFINAMIENTO PII</text>

        <!-- Nodo raíz -->
        <rect x="355" y="50" width="270" height="58" rx="12" fill="#102323" stroke="#0a7059" stroke-width="1.8"/>
        <text x="375" y="73" fill="#96e6c7" font-size="11.5" font-weight="700">CLASIFICADOR G1 + CARRIL PREFERIDO</text>
        <text x="375" y="92" fill="#e5f5ee" font-size="10.2">Evalúa PII (G0), duración, GPU/TPU, GUI y red</text>

        <!-- Rama PII izquierda -->
        <path d="M 355 79 L 155 79 L 155 128" fill="none" stroke="#a63224" stroke-width="2" marker-end="url(#agPii)"/>
        <rect x="32" y="132" width="246" height="74" rx="11" fill="#fff0ed" stroke="#d88275" stroke-width="1.6"/>
        <text x="46" y="153" fill="#983525" font-size="11" font-weight="700">¿CONTIENE PII / SENSIBLES = SÍ?</text>
        <text x="46" y="171" fill="#102424" font-size="10.2">Bloquea Kaggle, Modal, E2B y APIs P1.</text>
        <text x="46" y="188" fill="#983525" font-size="10" font-weight="600">Confina 100 % en GCP us-central1 / local</text>

        <!-- Ramas principales -->
        <path d="M 490 108 L 490 132" fill="none" stroke="#0a7059" stroke-width="2" marker-end="url(#ag2)"/>
        <path d="M 625 79 L 820 79 L 820 128" fill="none" stroke="#0a7059" stroke-width="2" marker-end="url(#ag2)"/>

        <!-- Grupo Centro: GCP Core -->
        <rect x="304" y="134" width="372" height="114" rx="12" fill="#eaf7f1" stroke="#0a7059" stroke-width="1.7"/>
        <text x="318" y="155" fill="#065745" font-size="11" font-weight="700">NÚCLEO EMPRESARIAL GOOGLE CLOUD (us-central1 · 0 IAM)</text>
        <text x="318" y="175" fill="#102424" font-size="10.3">1. Cloud Run Jobs (or27-polyglot-runner): Python 3.13, Node/TS,</text>
        <text x="332" y="190" fill="#586c6a" font-size="9.8">Office/PDF, FFmpeg, SQLite · UID 65534 · suites multi-archivo.</text>
        <text x="318" y="208" fill="#102424" font-size="10.3">2. Cloud Run Preview (/preview/{id}/): Web/API/3D viva con OIDC,</text>
        <text x="332" y="223" fill="#095845" font-size="9.8">Swagger /docs + Neon PG18 CoW (&lt;340 ms) + Upstash Redis/QStash.</text>
        <text x="318" y="239" fill="#102424" font-size="10.3">3. Vertex AI Sandbox: scripts matemáticos y validación numérica rápida.</text>

        <!-- Grupo Derecha: MicroVMs ultra-rapidas -->
        <rect x="700" y="134" width="252" height="114" rx="12" fill="#ffffff" stroke="#8ec7b3" stroke-width="1.6"/>
        <text x="714" y="155" fill="#0a7059" font-size="11" font-weight="700">MICROVMs &amp; LINUX GUI (&lt;150 ms)</text>
        <text x="714" y="175" fill="#102424" font-size="10.3">4. E2B Firecracker MicroVM:</text>
        <text x="726" y="191" fill="#586c6a" font-size="9.8">Arranque &lt;150 ms · Python/Node/Bash</text>
        <text x="726" y="206" fill="#586c6a" font-size="9.8">allow_internet_access=False + kill().</text>
        <text x="714" y="224" fill="#102424" font-size="10.3">5. E2B Desktop X11 GUI (1280x720):</text>
        <text x="726" y="239" fill="#095845" font-size="9.8">Captura PNG real · guarda $90/$100.</text>

        <!-- Fila inferior: Aceleradores GPU y TPU -->
        <path d="M 490 248 L 490 274" fill="none" stroke="#0a7059" stroke-width="2" marker-end="url(#ag2)"/>

        <rect x="32" y="278" width="296" height="106" rx="12" fill="#ffffff" stroke="#8ec7b3" stroke-width="1.6"/>
        <text x="46" y="299" fill="#0a7059" font-size="11" font-weight="700">6. MODAL SERVERLESS GPU (&lt;3 s)</text>
        <text x="46" y="318" fill="#102424" font-size="10.3">GPUs bajo demanda: T4 · L4 · A10G · L40S</text>
        <text x="46" y="334" fill="#102424" font-size="10.3">A100 · H100 · H200 · Blackwell B200</text>
        <text x="46" y="351" fill="#586c6a" font-size="9.8">block_network=True · facturación al segundo</text>
        <text x="46" y="367" fill="#095845" font-size="9.8" font-weight="600">$30 USD/mes gratis recurrentes (tope $28)</text>

        <rect x="346" y="278" width="288" height="106" rx="12" fill="#ffffff" stroke="#8ec7b3" stroke-width="1.6"/>
        <text x="360" y="299" fill="#0a7059" font-size="11" font-weight="700">7. GOOGLE COLAB MCP (ULTRA 20x)</text>
        <text x="360" y="318" fill="#102424" font-size="10.3">Runtimes interactivos GPU NVIDIA L4 / A100</text>
        <text x="360" y="334" fill="#102424" font-size="10.3">y TPU incluidos en Google AI Ultra 20x.</text>
        <text x="360" y="351" fill="#586c6a" font-size="9.8">Ideal para cuadernos científicos iterativos</text>
        <text x="360" y="367" fill="#095845" font-size="9.8" font-weight="600">Conmutación automática a Modal / Kaggle</text>

        <rect x="652" y="278" width="300" height="106" rx="12" fill="#eaf7f1" stroke="#0a7059" stroke-width="1.7"/>
        <text x="666" y="299" fill="#065745" font-size="11" font-weight="700">8. KAGGLE BATCH GPU &amp; TPU HEADLESS</text>
        <text x="666" y="318" fill="#102424" font-size="10.3">• kaggle_gpu: 2× NVIDIA T4 (32 GB) · 30 h/sem</text>
        <text x="666" y="334" fill="#102424" font-size="10.3">• kaggle_tpu: TPU v5e-8 · 20 h/sem + 429.5 GB</text>
        <text x="666" y="351" fill="#586c6a" font-size="9.8">is_private=true · enable_internet=false · NO-LINK</text>
        <text x="666" y="367" fill="#095845" font-size="9.8" font-weight="600">Entrenamientos largos (&gt;15 min hasta 9-12 h)</text>
      </svg>`,
      etapas: [
        {paso: "Sub-segundo y GUI Linux", detalle: "E2B Firecracker (<150 ms) ejecuta scripts efímeros sin red; E2B Desktop levanta X11 1280x720 para capturar aplicaciones gráficas reales en PNG."},
        {paso: "Políglota y Full-Stack en vivo", detalle: "Cloud Run Jobs corre proyectos completos con pruebas ciegas; Cloud Run Preview expone la app/API autenticada por OIDC con ramas PostgreSQL 18 en Neon (<340 ms) y Redis/QStash en Upstash."},
        {paso: "Escalera de Aceleradores GPU/TPU", detalle: "Modal (<3 s en T4..B200) atiende inferencia/cálculo CUDA inmediato; Kaggle Batch absorbe entrenamientos largos en doble T4 (32 GB VRAM) o TPU v5e-8 sin gastar créditos GCP."}
      ]
    },
    {
      id: "perfiles-mcp-zero-bloat",
      titulo: "3 · Perfiles MCP Zero-Bloat (P0 · P1 · P2 · P3)",
      subtitulo: "Montaje efímero por intención sin contaminar ventana de contexto ni exponer credenciales",
      resumen: "En lugar de cargar decenas de servidores MCP en cada llamada (lo que degrada razonamiento e infla tokens), OR27 arranca siempre en P0 (0 MCPs). Cuando se elige P1, P2 o P3, el planificador monta únicamente el conector especialista de la intención activa en los 7 CLIs de código y mantiene al Revisor aislado en P0.",
      svg: `<svg viewBox="0 0 980 400" role="img" aria-label="Arquitectura Zero-Bloat de Perfiles MCP P0, P1, P2 y P3">
        <title>Arquitectura de Perfiles MCP Confinados P0, P1, P2 y P3</title>
        <rect x="8" y="8" width="964" height="384" rx="16" fill="#f7fbf9" stroke="#cbe0d7"/>
        <text x="26" y="34" fill="#095845" font-size="13" font-weight="700">GOBIERNO ZERO-BLOAT DE HERRAMIENTAS EXTERNAS · 4 PERFILES CONFINADOS</text>

        <!-- P0 -->
        <rect x="24" y="54" width="214" height="266" rx="12" fill="#102323" stroke="#0a7059" stroke-width="1.8"/>
        <text x="38" y="78" fill="#96e6c7" font-size="12" font-weight="700">P0 · ESTÁNDAR PURO</text>
        <text x="38" y="97" fill="#ffffff" font-size="10.5" font-weight="600">0 MCPs Montados (Default)</text>
        <text x="38" y="120" fill="#d7efe6" font-size="10">• Máxima velocidad y precisión</text>
        <text x="38" y="138" fill="#d7efe6" font-size="10">• 0 tokens de esquemas externos</text>
        <text x="38" y="156" fill="#d7efe6" font-size="10">• 0 superficie de exfiltración</text>
        <text x="38" y="182" fill="#96e6c7" font-size="10.2" font-weight="700">REGLA INVARIANTE ADR-031:</text>
        <text x="38" y="200" fill="#ffffff" font-size="10">Todo Revisor (rol=revision) y</text>
        <text x="38" y="216" fill="#ffffff" font-size="10">toda tarea con PII detectada</text>
        <text x="38" y="232" fill="#ffffff" font-size="10">en G0 operan SIEMPRE en P0.</text>
        <rect x="38" y="256" width="186" height="46" rx="8" fill="#1b3a36"/>
        <text x="48" y="275" fill="#96e6c7" font-size="9.8" font-weight="600">Ideal para: Código, Refactor,</text>
        <text x="48" y="291" fill="#d7efe6" font-size="9.8">3D Web, Office/PDF, Matemáticas</text>

        <!-- P1 -->
        <rect x="254" y="54" width="332" height="266" rx="12" fill="#eaf7f1" stroke="#0a7059" stroke-width="1.8"/>
        <text x="268" y="78" fill="#065745" font-size="12" font-weight="700">P1 · INVESTIGACIÓN VERIFICADA (1 GRUPO/INTENCIÓN)</text>
        <text x="268" y="98" fill="#102424" font-size="10.2" font-weight="600">Montaje selectivo solo-lectura en los 7 CLIs:</text>
        <text x="268" y="118" fill="#102424" font-size="10">• Finanzas/Macro: SEC EDGAR XBRL + FRED (+800k) + Tiingo</text>
        <text x="268" y="136" fill="#102424" font-size="10">• Simbólico y Física: Wolfram|Alpha LLM API (G2-Math)</text>
        <text x="268" y="154" fill="#102424" font-size="10">• Optimización GPU: NVIDIA NIM (Nemotron VL / cuOpt VRP)</text>
        <text x="268" y="172" fill="#102424" font-size="10">• Ciencia de Datos: Kaggle Official MCP + Datasets V4</text>
        <text x="268" y="190" fill="#102424" font-size="10">• Código y Docs SDK: Z.ai zread (GitHub) + Context7</text>
        <text x="268" y="208" fill="#102424" font-size="10">• Web y Rerank L3: Tavily Search/Extract + Cohere 5.0 Pro</text>
        <text x="268" y="226" fill="#102424" font-size="10">• Tiempo Real: Grok 4.7 Live X + Mistral cables AFP/AP</text>
        <text x="268" y="244" fill="#102424" font-size="10">• Ciencia y OCR: 8 MCPs Científicos + Mistral OCR 4.1</text>
        <text x="268" y="262" fill="#102424" font-size="10">• Seguridad SCA: Google OSV.dev multi-ecosistema</text>
        <rect x="268" y="276" width="304" height="32" rx="8" fill="#ffffff" stroke="#b6dccb"/>
        <text x="278" y="296" fill="#095845" font-size="9.8" font-weight="600">Sin estampidas: elige 1 buscador especialista por tarea</text>

        <!-- P2 -->
        <rect x="602" y="54" width="170" height="266" rx="12" fill="#fff9ed" stroke="#e2b461" stroke-width="1.7"/>
        <text x="616" y="78" fill="#875414" font-size="12" font-weight="700">P2 · EJECUTIVO HITL</text>
        <text x="616" y="98" fill="#102424" font-size="10.2" font-weight="600">Productividad Personal:</text>
        <text x="616" y="118" fill="#102424" font-size="10">• Gmail corporativo/personal</text>
        <text x="616" y="136" fill="#102424" font-size="10">• Google Calendar</text>
        <text x="616" y="154" fill="#102424" font-size="10">• Google Drive 30 TB</text>
        <text x="616" y="172" fill="#102424" font-size="10">• Claude Docs / Pages</text>
        <rect x="616" y="196" width="142" height="110" rx="8" fill="#fff2d6" stroke="#e4bc71"/>
        <text x="625" y="216" fill="#754608" font-size="9.8" font-weight="700">PAUSA HUMANA (HITL):</text>
        <text x="625" y="233" fill="#69491a" font-size="9.5">Lectura redactada con</text>
        <text x="625" y="248" fill="#69491a" font-size="9.5">DLP L1. Cualquier envío</text>
        <text x="625" y="263" fill="#69491a" font-size="9.5">o escritura pausa en</text>
        <text x="625" y="279" fill="#875414" font-size="9.5" font-weight="700">esperando_aprobacion</text>

        <!-- P3 -->
        <rect x="788" y="54" width="168" height="266" rx="12" fill="#ffffff" stroke="#8ec7b3" stroke-width="1.6"/>
        <text x="802" y="78" fill="#0a7059" font-size="12" font-weight="700">P3 · CLOUD &amp; CI</text>
        <text x="802" y="98" fill="#102424" font-size="10.2" font-weight="600">Inspección Read-Only:</text>
        <text x="802" y="118" fill="#102424" font-size="10">• GCP MCP Toolbox</text>
        <text x="802" y="136" fill="#102424" font-size="10">• Cloud SQL (SELECT)</text>
        <text x="802" y="154" fill="#102424" font-size="10">• BigQuery FOCUS 1.1</text>
        <text x="802" y="172" fill="#102424" font-size="10">• Cloud Trace &amp; Logs</text>
        <text x="802" y="190" fill="#102424" font-size="10">• GitHub Actions CI</text>
        <rect x="802" y="212" width="140" height="94" rx="8" fill="#eef6f3" stroke="#bdd8ce"/>
        <text x="811" y="232" fill="#065745" font-size="9.8" font-weight="700">CANDADOS P3:</text>
        <text x="811" y="249" fill="#102424" font-size="9.5">Sin DDL/DML ni IAM</text>
        <text x="811" y="264" fill="#102424" font-size="9.5">mutante. Tope estricto</text>
        <text x="811" y="280" fill="#095845" font-size="9.5" font-weight="700">maxBytes &lt;= 50 MiB</text>

        <!-- Barra inferior transversal de sanitizacion -->
        <rect x="24" y="334" width="932" height="42" rx="10" fill="#dff3e9" stroke="#0a7059"/>
        <text x="42" y="359" fill="#065745" font-size="10.8" font-weight="700">ESCUDO TRANSVERSAL EN RETORNO MCP: Redacción DLP L1 + Escaneo Prompt Guard 2 + &lt;datos_no_confiables_or27 nonce="..."&gt;</text>
      </svg>`,
      etapas: [
        {paso: "P0 · Cero Bloat por Defecto", detalle: "Ningún esquema MCP innecesario entra al prompt. Los revisores adversariales corren siempre en P0 para impedir contaminación por fuentes externas."},
        {paso: "P1 · Especialista Único por Intención", detalle: "El clasificador detecta si la consulta es financiera (SEC/FRED/Tiingo), simbólica (Wolfram), logística (NVIDIA cuOpt), científica (8 MCPs) o web (Tavily+Cohere) e inyecta solo ese grupo."},
        {paso: "P2 HITL y P3 Read-Only", detalle: "P2 exige clic humano explícito antes de enviar correos o modificar calendario/Drive; P3 restringe consultas GCP/BigQuery a SELECT con tope de 50 MiB."}
      ]
    },
    {
      id: "revision-adversarial-multi-familia",
      titulo: "4 · Revisión Adversarial de 10 Familias, Pruebas Ciegas y G2+",
      subtitulo: "Separación estricta entre Productor, Diseñador Ciego de Pruebas, Inspectores y Árbitro de Entropía",
      resumen: "Ningún modelo en OR27 califica jamás su propio trabajo ni escribe únicamente sus propias pruebas. Tres familias matemáticamente independientes intervienen para erradicar el reward hacking y las alucinaciones.",
      svg: `<svg viewBox="0 0 980 380" role="img" aria-label="Diagrama de revisión adversarial multi-familia y pruebas ciegas">
        <title>Revisión Adversarial Multi-Familia, Pruebas Ciegas y G2+</title>
        <defs>
          <marker id="ag4" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#0a7059"/>
          </marker>
        </defs>
        <rect x="8" y="8" width="964" height="364" rx="16" fill="#f7fbf9" stroke="#cbe0d7"/>
        <text x="26" y="34" fill="#095845" font-size="13" font-weight="700">ARQUITECTURA ANTI-REWARD-HACKING · 10 FAMILIAS INDEPENDIENTES + CUÁDRUPLE AUDITORÍA G2+</text>

        <!-- Productor -->
        <rect x="26" y="64" width="210" height="118" rx="12" fill="#ffffff" stroke="#8ec7b3" stroke-width="1.7"/>
        <text x="40" y="87" fill="#0a7059" font-size="11" font-weight="700">FAMILIA A · PRODUCTOR</text>
        <text x="40" y="106" fill="#102424" font-size="10.3">Ej. Claude 5.6 / GPT-6.2 Sol /</text>
        <text x="40" y="122" fill="#102424" font-size="10.3">Kimi K3.1 / DeepSeek V4 / GLM 5.4</text>
        <text x="40" y="142" fill="#586c6a" font-size="9.8">Construye artefactos e incluye</text>
        <text x="40" y="157" fill="#586c6a" font-size="9.8">pruebas unitarias del proyecto.</text>

        <!-- Diseñador ciego -->
        <rect x="26" y="206" width="210" height="118" rx="12" fill="#eaf7f1" stroke="#0a7059" stroke-width="1.7"/>
        <text x="40" y="229" fill="#065745" font-size="11" font-weight="700">FAMILIA B · ORÁCULO CIEGO</text>
        <text x="40" y="248" fill="#102424" font-size="10.3">Recibe SOLO requisitos y firmas,</text>
        <text x="40" y="264" fill="#102424" font-size="10.3">SIN ver el código implementado.</text>
        <text x="40" y="284" fill="#095845" font-size="9.8" font-weight="600">Genera or27_verificacion.py</text>
        <text x="40" y="299" fill="#586c6a" font-size="9.8">(sanitizado contra mocks/trampas)</text>

        <line x1="236" y1="123" x2="278" y2="175" stroke="#0a7059" stroke-width="2" marker-end="url(#ag4)"/>
        <line x1="236" y1="265" x2="278" y2="210" stroke="#0a7059" stroke-width="2" marker-end="url(#ag4)"/>

        <!-- Ejecucion y Veto G2 -->
        <rect x="284" y="114" width="224" height="162" rx="12" fill="#102323" stroke="#0a7059" stroke-width="1.8"/>
        <text x="298" y="138" fill="#96e6c7" font-size="11" font-weight="700">SANDBOX + INSPECTORES G2</text>
        <text x="298" y="159" fill="#ffffff" font-size="10">1. Corre tests propios + ciegos</text>
        <text x="298" y="177" fill="#d7efe6" font-size="10">2. G2-Sec: AST, XSS, OpenAPI, OSV</text>
        <text x="298" y="195" fill="#d7efe6" font-size="10">3. G2-UI: HTTP 200, DOM y WebGL</text>
        <text x="298" y="213" fill="#d7efe6" font-size="10">4. G2-Math: Oráculo Wolfram|Alpha</text>
        <text x="298" y="231" fill="#d7efe6" font-size="10">5. G2-Office: .xlsx 0 err / PDF / ZIP</text>
        <text x="298" y="249" fill="#96e6c7" font-size="10" font-weight="600">Fallo objetivo = VETO INMEDIATO</text>

        <line x1="508" y1="195" x2="544" y2="195" stroke="#0a7059" stroke-width="2" marker-end="url(#ag4)"/>

        <!-- Revisor C + Entropia -->
        <rect x="550" y="64" width="202" height="130" rx="12" fill="#eaf7f1" stroke="#0a7059" stroke-width="1.8"/>
        <text x="564" y="87" fill="#065745" font-size="11" font-weight="700">FAMILIA C · REVISOR P0</text>
        <text x="564" y="106" fill="#102424" font-size="10.2">Aislado sin red ni MCPs (P0).</text>
        <text x="564" y="123" fill="#102424" font-size="10.2">Audita evidencia real de G2.</text>
        <text x="564" y="143" fill="#095845" font-size="9.8" font-weight="600">Entropía de Shannon H:</text>
        <text x="564" y="159" fill="#586c6a" font-size="9.8">Si H &gt; 0.90 → Árbitro Supremo</text>
        <text x="564" y="174" fill="#586c6a" font-size="9.8">(Claude Fable 5.2) o INCIERTO</text>

        <!-- G2+ Cuadruple -->
        <rect x="550" y="210" width="202" height="114" rx="12" fill="#ffffff" stroke="#8ec7b3" stroke-width="1.6"/>
        <text x="564" y="232" fill="#0a7059" font-size="11" font-weight="700">COMPUERTA G2+ (OPT-IN)</text>
        <text x="564" y="251" fill="#102424" font-size="10">Cuádruple Auditoría Multi-Lab:</text>
        <text x="564" y="268" fill="#586c6a" font-size="9.8">• Claude UltraReview</text>
        <text x="564" y="283" fill="#586c6a" font-size="9.8">• OpenAI Codex Review</text>
        <text x="564" y="298" fill="#586c6a" font-size="9.8">• Qwen Review + Grok Auditor</text>

        <line x1="752" y1="129" x2="788" y2="180" stroke="#0a7059" stroke-width="2" marker-end="url(#ag4)"/>
        <line x1="752" y1="267" x2="788" y2="210" stroke="#0a7059" stroke-width="2" marker-end="url(#ag4)"/>

        <!-- Veredicto Final -->
        <rect x="794" y="128" width="160" height="134" rx="12" fill="#dff3e9" stroke="#0a7059" stroke-width="1.9"/>
        <text x="810" y="154" fill="#065745" font-size="11.5" font-weight="700">VEREDICTO FINAL</text>
        <text x="810" y="177" fill="#095845" font-size="10.5" font-weight="700">• APROBADO</text>
        <text x="810" y="196" fill="#875414" font-size="10.5" font-weight="700">• INCIERTO (Honesto)</text>
        <text x="810" y="215" fill="#983525" font-size="10.5" font-weight="700">• RECHAZADO</text>
        <text x="810" y="239" fill="#586c6a" font-size="9.5">Sin falsos positivos ni</text>
        <text x="810" y="252" fill="#586c6a" font-size="9.5">aprobaciones complacientes</text>
      </svg>`,
      etapas: [
        {paso: "Independencia Matemática Real", detalle: "Si Gemini 4 o Claude 5.6 produce el código, el revisor se elige entre otra familia independiente (OpenAI GPT-6.3, Kimi K3.1, Qwen 4, DeepSeek V4, GLM 5.4, MiniMax M4, Grok 4.7 o Mistral Large 4)."},
        {paso: "Suite Ciega or27_verificacion.py", detalle: "El diseñador de pruebas no ve los bugs del productor; valida invariantes de negocio desde fuera y bloquea mocks tramposos o sys.exit(0)."},
        {paso: "Abstención Honesta y G2+", detalle: "Cuando la evidencia es ambigua (entropía H > 0.90), escala al árbitro de reserva o declara INCIERTO en vez de inventar certeza. En entregas críticas, G2+ ejecuta 4 auditores de laboratorios distintos."}
      ]
    },
    {
      id: "pipelines-multimodales",
      titulo: "5 · Pipelines Multimodales y Full-Stack (Video 2K · Audio 4h · Imagen · Preview)",
      subtitulo: "Carriles especializados para producción audiovisual MiniMax-H3, audio masivo Deepgram/Groq, Vertex AI y SaaS",
      resumen: "Además de software y documentos, OR27 cuenta con cuatro motores multimodales e interactivos gobernados por compuertas físicas (ffprobe, streaming DSP en <2 MiB RAM, revisor visual independiente y proxy OIDC con bases de datos efímeras).",
      svg: `<svg viewBox="0 0 980 390" role="img" aria-label="Diagrama de los 4 pipelines multimodales y Full-Stack de OR27">
        <title>Pipelines Multimodales y Full-Stack de OR27 v7.0</title>
        <rect x="8" y="8" width="964" height="374" rx="16" fill="#f7fbf9" stroke="#cbe0d7"/>
        <text x="26" y="34" fill="#095845" font-size="13" font-weight="700">4 CARRILES MULTIMODALES E INTERACTIVOS VERIFICADOS FÍSICAMENTE</text>

        <!-- Carril 1: Video 2K MiniMax-H3 -->
        <rect x="24" y="54" width="932" height="72" rx="11" fill="#ffffff" stroke="#8ec7b3" stroke-width="1.5"/>
        <text x="40" y="76" fill="#0a7059" font-size="11.2" font-weight="700">A · ESTUDIO AUDIOVISUAL 2K (MiniMax-H3 + FFmpeg Cloud Run)</text>
        <text x="40" y="96" fill="#102424" font-size="10.3">Guion JSON (storyboard.json)  ──▶  mmx H3 Video 2K + Speech 2.8 HD + Music 3.0  ──▶  Montaje FFmpeg Cloud Run  ──▶  G2-Media (ffprobe pistas/duración)</text>
        <text x="40" y="113" fill="#586c6a" font-size="9.6">Guarda FinOps automática: verifica mmx quota show (&gt;= 20 % libre) antes de renderizar video para proteger la cuota semanal de código M4.</text>

        <!-- Carril 2: Audio 250 MiB / 4h -->
        <rect x="24" y="138" width="932" height="72" rx="11" fill="#eaf7f1" stroke="#0a7059" stroke-width="1.5"/>
        <text x="40" y="160" fill="#065745" font-size="11.2" font-weight="700">B · INGENIERÍA DE AUDIO MASIVO (Hasta 250 MiB / 4 Horas + Voz &lt;300 ms)</text>
        <text x="40" y="180" fill="#102424" font-size="10.3">Streaming DSP (&lt;2 MiB RAM: dBFS/RMS/silencios)  ──▶  ¿Sin PII?: Deepgram Nova-3 Diarización / Groq Whisper  │  ¿Con PII?: Local/Vertex GCP  ──▶  Aura-2 TTS</text>
        <text x="40" y="197" fill="#095845" font-size="9.6">Bolsa $200 USD Deepgram sin caducidad (guarda $185) + respaldo gratuito LPU &gt;200x en Groq Whisper Large v3 Turbo.</text>

        <!-- Carril 3: Imagen Vertex AI -->
        <rect x="24" y="222" width="932" height="72" rx="11" fill="#ffffff" stroke="#8ec7b3" stroke-width="1.5"/>
        <text x="40" y="244" fill="#0a7059" font-size="11.2" font-weight="700">C · IMAGEN GENERATIVA Y EDICIÓN GUIADA POR FOTOS (Vertex AI us-central1)</text>
        <text x="40" y="264" fill="#102424" font-size="10.3">Creación pura: Vertex Imagen 3/4  │  Con foto adjunta: gemini-2.5-flash-image  ──▶  Inspección PNG + Auditoría Visual Independiente (gemini-3.1-pro-preview)</text>
        <text x="40" y="281" fill="#586c6a" font-size="9.6">Valida fidelidad cromática, composición, ausencia de artefactos corruptos y cumplimiento exacto de restricciones del usuario.</text>

        <!-- Carril 4: Full-Stack Preview -->
        <rect x="24" y="306" width="932" height="62" rx="11" fill="#102323" stroke="#0a7059" stroke-width="1.6"/>
        <text x="40" y="328" fill="#96e6c7" font-size="11.2" font-weight="700">D · SANDBOX INTERACTIVO FULL-STACK Y 3D WEB (/preview/{id}/)</text>
        <text x="40" y="348" fill="#ffffff" font-size="10.3">Rama Neon PostgreSQL 18 CoW (&lt;340 ms) + Upstash Redis/QStash  ──▶  Cloud Run Service privado (--no-allow-unauthenticated + Proxy OIDC + G2-UI)</text>
      </svg>`,
      etapas: [
        {paso: "Video 2K Determinista", detalle: "El LLM nunca invoca generadores de video en bucle libre: diseña un storyboard.json validado y el motor determinista ensambla video 2K, locución HD y música con FFmpeg."},
        {paso: "Audio sin Desbordar RAM", detalle: "Analiza archivos WAV/MP3/FLAC/M4A de hasta 250 MiB por bloques constantes (<2 MiB RAM), diariza hablantes con Deepgram Nova-3 y confina grabaciones sensibles en GCP/local."},
        {paso: "Apps Vivas con Datos Reales", detalle: "Las apps generadas se prueban directamente en el navegador dentro del iframe OIDC de OR27 con Swagger /docs, consola API, PostgreSQL 18 efímero y Redis serverless."}
      ]
    }
  ],

  flujosOperativos: [
    {
      id: "flujo-codigo",
      titulo: "Ingeniería de Software Políglota",
      etiqueta: "P0 · Cloud Run Jobs",
      pasos: ["G0 · DLP y Nonce", "Plan DAG + Familia A", "Oráculo ciego Familia B", "Cloud Run UID 65534", "G2-Sec/Test + Revisor C"],
      garantia: "0 credenciales en contenedor, escaneo CVEs OSV.dev y suite ciega anti-trampas."
    },
    {
      id: "flujo-fullstack",
      titulo: "Full-Stack SaaS + Preview Vivo",
      etiqueta: "Neon PG18 + Upstash + Cloud Run",
      pasos: ["Rama Neon CoW <340 ms", "Upstash Redis / QStash", "Pruebas HTTP reales", "G2-UI + OpenAPI 3.1", "Proxy OIDC /preview/{id}/"],
      garantia: "Servicio privado --no-allow-unauthenticated con scale-to-zero y Swagger /docs vivo."
    },
    {
      id: "flujo-3d",
      titulo: "3D Web, WebGL y Simuladores",
      etiqueta: "Kimi K3.1 + G2-UI WebGL",
      pasos: ["Diseño espacial Three.js/GLSL", "Empaquetado sin secretos", "Inspección DOM y <canvas>", "Validación WebGL G2-UI", "Vista interactiva 60 FPS"],
      garantia: "Post-entrenamiento espacial K3.1 Pro + verificación estructural del lienzo 3D."
    },
    {
      id: "flujo-cuantitativo",
      titulo: "Finanzas, Simbólico y VRP GPU",
      etiqueta: "P1 · SEC/FRED/Tiingo/Wolfram/NIM",
      pasos: ["G0 · Sin PII", "MCP especialista único P1", "Cálculo Python en Sandbox", "G2-Math Wolfram / cuOpt", "Reporte .xlsx/.pdf auditado"],
      garantia: "Cifras XBRL/Fed auditadas, integrales exactas Wolfram y rutas óptimas Held-Karp/cuOpt."
    },
    {
      id: "flujo-gpu-ml",
      titulo: "Ciencia de Datos y GPU/TPU",
      etiqueta: "Modal <3s · Kaggle 2xT4 / TPU",
      pasos: ["Kaggle MCP / Dataset V4", "Modal GPU <3s o Kaggle Batch", "Ejecución 0-red y privada", "Métricas y artefactos G2", "Bóveda GCS / Drive 30 TB"],
      garantia: "Desde T4 hasta H100/B200 en Modal (<3 s) o 50 h/sem combinadas GPU+TPU en Kaggle."
    },
    {
      id: "flujo-office",
      titulo: "Documentos Office, OCR y Citas",
      etiqueta: "Mistral OCR 4.1 + G2-Office",
      pasos: ["Ingesta / Mistral OCR 4.1", "Síntesis 1M ctx / Citations", "Generación Python en runner", "Inspector .xlsx/.pdf/.docx/.pptx", "Descarga SHA-256"],
      garantia: "Cero errores #REF!/#DIV/0! en Excel, estructura XML/PDF íntegra y citas trazables."
    },
    {
      id: "flujo-media",
      titulo: "Video 2K, Imagen y Audio 4 h",
      etiqueta: "MiniMax-H3 · Vertex · Deepgram",
      pasos: ["Guarda FinOps de cuota", "Storyboard / DSP Streaming", "Render H3 / Imagen / Nova-3", "Montaje FFmpeg + ffprobe", "Revisor Visual / Entrega"],
      garantia: "Video 2K con pista de audio verificada, diarización de 4 h y edición guiada por fotos."
    },
    {
      id: "flujo-ejecutivo",
      titulo: "Gobierno Cloud P3, ASIC y HITL P2",
      etiqueta: "Cerebras ~2,100 tok/s · P2/P3",
      pasos: ["Triaje ASIC Dual <350 ms", "Consulta SELECT <=50 MiB (P3)", "Borrador redactado DLP (P2)", "Pausa esperando_aprobacion", "Auditoría SHA-256 + FOCUS"],
      garantia: "Ningún correo o evento externo sale sin confirmación humana explícita en la UI."
    }
  ],

  categorias: [
    {
      id: "cat-01-software",
      numero: "01",
      icono: "code",
      titulo: "Ingeniería de Software, Arquitectura Políglota y Refactorización",
      resumen: "Desarrollo desde cero, evolución multi-turno y refactorización segura de proyectos Python, TypeScript/Node, SQL y Bash verificados con pruebas ciegas independientes en contenedores sin credenciales.",
      carrilIdeal: "Cloud Run Jobs (UID 65534)",
      perfilIdeal: "P0 · Zero-Bloat",
      compuertas: "G0 · G1 · G2-Test Ciego · G2-Sec · Revisor P0",
      modelosDestacados: "Claude Sonnet/Opus 5.6 · GPT-6.2 Sol · DeepSeek V4 Pro · Gemini 4 Carbon",
      explicacion: "Puedes pedir desde un módulo algorítmico aislado hasta adjuntar una carpeta completa (hasta 500 archivos) para corregir bugs o migrar arquitectura. OR27 nunca modifica tu carpeta local: trabaja sobre instantáneas inmutables, genera una suite ciega or27_verificacion.py con una segunda familia y audita el resultado con una tercera.",
      tareas: [
        {
          id: "t-01-1",
          codigo: "T-01.1",
          titulo: "Módulo de dominio en Python con aritmética exacta y suite de casos borde",
          subtipo: "Python 3.13 + unittest",
          descripcion: "Construye bibliotecas financieras, contables o de reglas de negocio con Decimal exacto, validación de invariantes y cobertura exhaustiva de errores.",
          flujo: ["G0 · Saneamiento", "Familia A · Código + tests", "Familia B · or27_verificacion.py", "Cloud Run UID 65534", "G2-Sec + Revisor P0"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Módulo .py, suite test_*.py y reporte de ejecución G2",
          prompt: "Crea un módulo Python motor_facturacion.py usando Decimal exacto para gestionar facturas multi-moneda con descuentos escalonados, retenciones, notas de crédito parciales y conciliación de saldos, junto con test_motor_facturacion.py cubriendo redondeo bancario, pagos excedentes e idempotencia."
        },
        {
          id: "t-01-2",
          codigo: "T-01.2",
          titulo: "Motor en TypeScript / Node.js ejecutado con tsx en contenedor políglota",
          subtipo: "TypeScript + Node",
          descripcion: "Desarrolla paquetes TypeScript tipados, motores de reglas o validadores JSON/AST verificados directamente con Node y tsx dentro de or27-polyglot-runner.",
          flujo: ["G1 · Plan TS", "Generación .ts estricta", "Ejecución tsx en Cloud Run", "G2-Sec AST/OSV", "Revisión cruzada P0"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Código TypeScript (.ts), pruebas automatizadas y salida verificada",
          prompt: "Desarrolla en TypeScript estricto un motor de evaluación de políticas RBAC/ABAC con soporte para condiciones jerárquicas, ventanas horarias UTC, caché LRU con expiración y pruebas automatizadas ejecutables con Node/tsx que validen permisos denegados por defecto."
        },
        {
          id: "t-01-3",
          codigo: "T-01.3",
          titulo: "Refactorización arquitectónica de carpeta de proyecto adjunta (hasta 500 archivos)",
          subtipo: "Carpeta adjunta + Diffs",
          descripcion: "Desacopla monolitos, elimina código duplicado, extrae capas limpias y conserva el 100 % de compatibilidad hacia atrás con comparador visual de diffs entre turnos.",
          flujo: ["Streaming carpeta -> Snapshot", "Análisis de dependencias", "Refactor incremental", "Pruebas + G2-Test", "Comparador Diff por turno"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: true,
          adjunto_sugerido: "Adjunta la carpeta del proyecto con el botón «Carpeta»",
          entregables: "Proyecto refactorizado, pruebas de no-regresión e historial de diffs",
          prompt: "Analiza el proyecto adjunto, separa la lógica de negocio del acceso a datos aplicando arquitectura hexagonal (puertos y adaptadores), elimina acoplamientos circulares y añade pruebas de regresión que garanticen compatibilidad total con la interfaz pública actual."
        },
        {
          id: "t-01-4",
          codigo: "T-01.4",
          titulo: "Caza de bugs raíz y condiciones de carrera con prueba de regresión ciega",
          subtipo: "Debugging + Regresión",
          descripcion: "Reproduce fallos intermitentes, bloqueos de concurrencia o fugas de estado con una prueba que falla antes del parche y pasa de forma determinista después.",
          flujo: ["Diagnóstico causa raíz", "Test reproductor del fallo", "Parche mínimo seguro", "Verificación ciega G2", "Auditoría multi-familia"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Código corregido, prueba de regresión específica y dictamen técnico",
          prompt: "Construye una cola de trabajos concurrente en Python con reservas por lease temporal, demuestra y corrige las condiciones de carrera de doble reclamo (double-claim) y escritura tardía de trabajadores expirados (zombie worker overwrite), e incluye pruebas multi-hilo deterministas."
        },
        {
          id: "t-01-5",
          codigo: "T-01.5",
          titulo: "Intérprete, compilador DSL o parser recursivo sin eval inseguro",
          subtipo: "Parsers & AST",
          descripcion: "Crea lenguajes específicos de dominio (fórmulas contables, filtros SQL seguros, reglas de alertas) con lexer, AST propio y límites contra denegación de servicio.",
          flujo: ["Gramática formal EBNF", "Lexer + Parser AST", "G2-Sec (0 eval/exec)", "Fuzzing de entradas malformadas", "Veredicto G2"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Lexer, parser AST, evaluador acotado y batería de pruebas de seguridad",
          prompt: "Implementa en Python un intérprete seguro sin usar eval() para un mini-lenguaje de fórmulas de negocio (operadores aritméticos, funciones SI, MIN, MAX, REDONDEAR, variables tipadas y límite de profundidad AST), con mensajes de error con línea/columna y 25 pruebas unitarias."
        },
        {
          id: "t-01-6",
          codigo: "T-01.6",
          titulo: "Motor transaccional SQLite con migraciones idempotentes y auditoría",
          subtipo: "SQLite + Transacciones ACID",
          descripcion: "Diseña almacenes locales robustos en WAL mode con migraciones versionadas hacia adelante, claves foráneas estrictas y bitácora append-only.",
          flujo: ["Esquema SQL + Índices", "Migrador v1→v3 idempotente", "Ejecución ACID en runner", "Inspector .sqlite G2", "Revisión cruzada"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Motor de persistencia Python, script de migraciones y base .sqlite verificada",
          prompt: "Crea un sistema de libro mayor contable de partida doble sobre SQLite con migraciones de esquema versionadas (v1 a v3), validación estricta de que cada póliza sume cero (cargo = abono), encadenamiento SHA-256 por asiento y pruebas de rollback ante fallos."
        },
        {
          id: "t-01-7",
          codigo: "T-01.7",
          titulo: "Herramienta CLI profesional con subcomandos, JSON estructurado y códigos POSIX",
          subtipo: "CLI + Automatización",
          descripcion: "Construye utilidades de línea de comandos con argparse, modo --dry-run, salida humana o --json y manejo limpio de errores y señales.",
          flujo: ["Contrato CLI y flags", "Implementación modular", "Pruebas subprocess reales", "G2-Test ciego", "Entrega empaquetada"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "CLI ejecutable, documentación de uso y suite de integración por subproceso",
          prompt: "Desarrolla una herramienta CLI en Python llamada auditar_csv.py con subcomandos validar, perfilar y anonimizar, soporte para archivos grandes en streaming, salida opcional en formato --json, modo --strict con códigos de salida distintos de cero y suite completa con unittest."
        },
        {
          id: "t-01-8",
          codigo: "T-01.8",
          titulo: "Diseño de SDK cliente resiliente con reintentos jitter, Circuit Breaker e idempotencia",
          subtipo: "SDK + Resiliencia",
          descripcion: "Empaqueta clientes HTTP/RPC desacoplados con backoff exponencial, apertura/semi-apertura de circuito, timeouts por fase y telemetría.",
          flujo: ["Diseño de contratos", "Implementación sin red externa", "Servidor mock local en tests", "G2-Test + G2+ opcional", "Entrega certificada"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: true,
          entregables: "SDK Python documentado, simulador de fallos HTTP local y pruebas de caos",
          prompt: "Construye un SDK cliente HTTP en Python usando solo biblioteca estándar con Circuit Breaker de 3 estados (cerrado, abierto, semi-abierto), backoff exponencial con full-jitter, respeto de cabecera Retry-After, llaves de idempotencia automáticas y pruebas contra un servidor HTTP local efímero."
        }
      ]
    },

    {
      id: "cat-02-fullstack",
      numero: "02",
      icono: "cloud",
      titulo: "Aplicaciones Web Full-Stack, SaaS y Preview Vivo en Cloud Run",
      resumen: "Aplicaciones web completas desplegables con 1 clic en un contenedor privado de Google Cloud Run (/preview/{id}/) con PostgreSQL 18 efímero en Neon (<340 ms), Redis/QStash en Upstash o SQLite sincronizado en GCS.",
      carrilIdeal: "Cloud Run Jobs + Preview Service",
      perfilIdeal: "P0 / P1 (según integraciones)",
      compuertas: "G0 · G1 · G2-Test HTTP · G2-Sec · G2-UI · Proxy OIDC",
      modelosDestacados: "Claude Sonnet 5.6 · GPT-6.2 Sol Ultrafast · Gemini 4 Neon · Kimi K3.1",
      explicacion: "Al aprobarse la tarea, aparece la tarjeta «Sandbox Interactivo en Cloud Run»: despliega un servicio --no-allow-unauthenticated con UID 65534 y scale-to-zero que solo tú puedes abrir mediante el proxy OIDC integrado, ya sea en pestaña nueva o en vista embebida junto con Swagger /docs.",
      tareas: [
        {
          id: "t-02-1",
          codigo: "T-02.1",
          titulo: "SaaS Full-Stack con PostgreSQL 18 Copy-on-Write aislado en Neon (<340 ms)",
          subtipo: "FastAPI + Neon Postgres 18",
          descripcion: "Crea aplicaciones transaccionales multi-tabla compatibles con DATABASE_URL de rama efímera Neon PostgreSQL 18 y degradación limpia a SQLite en pruebas locales.",
          flujo: ["Esquema SQL compatible PG18/SQLite", "Backend FastAPI + Frontend UI", "Pruebas HTTP reales", "G2-UI + G2-Sec", "Preview Cloud Run + Rama Neon"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          requiere_preview: true,
          entregables: "App Full-Stack, migraciones SQL, suite HTTP y despliegue vivo /preview/{id}/",
          prompt: "Crea una aplicación Full-Stack en FastAPI + HTML/CSS/JS para gestión de tickets de soporte SLA multi-equipo que use DATABASE_URL (PostgreSQL 18 en Neon con fallback automático a SQLite si no está definida), incluya tablero Kanban filtrable, métricas de tiempo de resolución, endpoint /healthz y pruebas integrales."
        },
        {
          id: "t-02-2",
          codigo: "T-02.2",
          titulo: "Aplicación en tiempo real con caché serverless y contadores en Upstash Redis HTTPS",
          subtipo: "FastAPI + Upstash Redis REST",
          descripcion: "Integra almacenamiento clave-valor de baja latencia por HTTPS (UPSTASH_REDIS_REST_URL) para sesiones, rankings en vivo y caché con fallback en memoria.",
          flujo: ["Adaptador Redis HTTPS + fallback", "UI reactiva + API REST", "G2-Sec (0 llaves fijas)", "Pruebas de caché y TTL", "Preview vivo en Cloud Run"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          requiere_preview: true,
          entregables: "Servicio web Full-Stack con adaptador Upstash Redis REST y pruebas deterministas",
          prompt: "Desarrolla una aplicación web de monitoreo de lanzamientos y feature-flags en FastAPI con interfaz interactiva, usando Upstash Redis por REST HTTPS (con fallback automático en memoria para pruebas sin red) para evaluar banderas por porcentaje de usuarios, registrar contadores por minuto y exponer /healthz."
        },
        {
          id: "t-02-3",
          codigo: "T-02.3",
          titulo: "Sistema con colas diferidas, reintentos y trabajos programados vía Upstash QStash",
          subtipo: "Webhooks + QStash Serverless",
          descripcion: "Diseña flujos asíncronos desacoplados donde la UI encola tareas pesadas o recordatorios diferidos con verificación criptográfica de firma.",
          flujo: ["Productor/Consumidor QStash", "Verificación de firma JWT/HMAC", "Idempotencia por messageId", "Pruebas E2E simuladas", "Preview Cloud Run"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          requiere_preview: true,
          entregables: "Aplicación web con panel de trabajos diferidos, receptor idempotente y tests",
          prompt: "Construye una aplicación FastAPI con panel visual para programar envíos y reportes diferidos compatible con Upstash QStash (y ejecutor local síncrono de respaldo en pruebas), con deduplicación idempotente por ID de mensaje, historial de estados, reintentos manuales y pruebas completas."
        },
        {
          id: "t-02-4",
          codigo: "T-02.4",
          titulo: "Portal empresarial con autenticación JWT, hash Bcrypt/PBKDF2 y roles RBAC",
          subtipo: "Auth Segura + Sesiones",
          descripcion: "Implementa registro, inicio de sesión, rotación de tokens y vistas diferenciadas por rol (admin, auditor, operador) auditado por G2-Sec.",
          flujo: ["Hash seguro de contraseñas", "JWT con expiración exp/iat", "G2-Sec (anti alg:none / XSS)", "Suite de control de acceso", "Sandbox Preview OIDC"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: true,
          requiere_preview: true,
          entregables: "Portal web autenticado, middleware RBAC y suite de seguridad",
          prompt: "Crea un portal web Full-Stack en FastAPI para aprobación de órdenes de compra con autenticación JWT firmada (secreto leído de variable de entorno con efímero seguro en tests), hash PBKDF2-HMAC-SHA256, tres roles (solicitante, aprobador, auditor), bitácora de cambios e interfaz limpia."
        },
        {
          id: "t-02-5",
          codigo: "T-02.5",
          titulo: "Dashboard analítico SPA autocontenido con gráficos SVG/Canvas y filtros instantáneos",
          subtipo: "SPA HTML/CSS/JS Puro",
          descripcion: "Entrega tableros ejecutivos ultrarrápidos sin dependencias externas que cargan CSV/JSON en cliente, grafican KPIs y exportan reportes.",
          flujo: ["Diseño UI responsivo", "Gráficos SVG/Canvas nativos", "G2-UI (0 XSS / 0 CDNs rotos)", "Validación móvil y escritorio", "Descarga o Preview"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          requiere_preview: true,
          entregables: "Aplicación web autocontenida y verificada visualmente por G2-UI",
          prompt: "Crea un dashboard ejecutivo interactivo autocontenido (index.html + app.js + styles.css) para analizar ventas, margen bruto, retención por cohorte y pronóstico trimestral, con carga de archivos CSV propios, datos de demostración incluidos, gráficos SVG interactivos, modo oscuro y exportación CSV."
        },
        {
          id: "t-02-6",
          codigo: "T-02.6",
          titulo: "Aplicación CRUD con SQLite persistido automáticamente en GCS ante scale-to-zero",
          subtipo: "Flask/FastAPI + SQLite GCS",
          descripcion: "Ideal para herramientas personales ligeras: el contenedor Cloud Run sincroniza el archivo SQLite contra GCS para conservar tus cambios entre sesiones.",
          flujo: ["Backend ligero + SQLite WAL", "UI accesible con validación", "Pruebas CRUD completas", "G2-UI + G2-Test", "Preview con sync GCS"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          requiere_preview: true,
          entregables: "Aplicación CRUD completa lista para desplegar en el Sandbox de Cloud Run",
          prompt: "Desarrolla una aplicación web completa en FastAPI + SQLite para gestionar un laboratorio de experimentos de IA (hipótesis, prompts versionados, métricas de latencia/calidad, etiquetas y comparador lado a lado), con interfaz web responsiva, búsqueda de texto completo y pruebas automatizadas."
        },
        {
          id: "t-02-7",
          codigo: "T-02.7",
          titulo: "Motor de reservas y agenda con prevención de traslapes UTC y exportación iCalendar (.ics)",
          subtipo: "Calendario + Concurrencia",
          descripcion: "Gestiona citas, salas o recursos con zonas horarias normalizadas en UTC, detección matemática de solapamientos y descarga de invitaciones .ics.",
          flujo: ["Modelo temporal UTC estricto", "Bloqueo anti-doble-reserva", "Generador RFC 5545 (.ics)", "Suite ciega de bordes DST", "Preview interactivo"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          requiere_preview: true,
          entregables: "App web de reservas, exportador .ics y pruebas de colisión horaria",
          prompt: "Crea una aplicación web en FastAPI + SQLite para reserva de consultorios y salas con normalización estricta en UTC, bloqueo transaccional contra reservas solapadas, reglas de horario hábil, cancelación con liberación inmediata, descarga de archivo .ics estándar y vista semanal interactiva."
        },
        {
          id: "t-02-8",
          codigo: "T-02.8",
          titulo: "Portal operativo B2B con generación en vivo de reportes Excel (.xlsx) y PDF",
          subtipo: "Full-Stack + Reportería Viva",
          descripcion: "Combina captura de datos en interfaz web con descarga instantánea de libros Excel con fórmulas y estados de cuenta en PDF desde el mismo backend.",
          flujo: ["UI + API de negocio", "Motor openpyxl / PDF en vivo", "Pruebas de descarga binaria", "G2-Sec + G2-UI", "Sandbox Cloud Run"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          requiere_preview: true,
          entregables: "Portal web B2B con endpoints de exportación .xlsx y .pdf probados",
          prompt: "Construye una aplicación web Full-Stack en FastAPI para control de presupuestos de obra civil (partidas, avance físico, estimaciones y desviaciones) que muestre indicadores en pantalla y permita descargar en vivo tanto el corte ejecutivo en PDF como el libro Excel .xlsx con fórmulas dinámicas."
        }
      ]
    },

    {
      id: "cat-03-apis",
      numero: "03",
      icono: "terminal",
      titulo: "Diseño, Contratos OpenAPI 3.1 y Auditoría de APIs REST / Webhooks",
      resumen: "Microservicios y APIs empresariales con especificación OpenAPI verificada estilo 42Crunch en G2-Sec, Swagger UI (/docs) y Consola Interactiva de Pruebas (/_or27_console) lista para explorar.",
      carrilIdeal: "Cloud Run Jobs + Preview API",
      perfilIdeal: "P0 · Zero-Bloat",
      compuertas: "G0 · G1 · G2-Sec OpenAPI · G2-Test HTTP (OR27_BASE_URL)",
      modelosDestacados: "Claude Opus/Sonnet 5.6 · GPT-6.3 Astra · DeepSeek V4 · Qwen 4 Max",
      explicacion: "OR27 exige que toda API arranque respetando PORT, exponga /healthz y valide entradas con esquemas estrictos. En G2-Sec se inspecciona el contrato OpenAPI contra exposición de comodines inseguros, errores 500 no controlados e inyecciones, y en el Sandbox puedes probar cada endpoint desde /_or27_console o /docs.",
      tareas: [
        {
          id: "t-03-1",
          codigo: "T-03.1",
          titulo: "API REST empresarial FastAPI con contrato OpenAPI 3.1 estricto y Swagger /docs",
          subtipo: "FastAPI + OpenAPI 3.1",
          descripcion: "Diseña servicios REST con modelos Pydantic tipados, códigos HTTP semánticos (201, 404, 409, 422), correlación X-Request-ID y documentación viva.",
          flujo: ["Esquemas Pydantic estrictos", "Endpoints + /healthz", "Auditoría OpenAPI G2-Sec", "Suite HTTP TestClient", "Consola /_or27_console"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          requiere_preview: true,
          entregables: "Servicio FastAPI, esquema OpenAPI 3.1 validado y pruebas contractuales",
          prompt: "Diseña e implementa una API REST en FastAPI para gestión de inventario multi-almacén (productos, lotes con caducidad FEFO, transferencias atómicas y kardex auditable) con esquemas Pydantic estrictos, códigos 201/409/422 bien documentados en OpenAPI 3.1, /healthz y 20 pruebas contractuales."
        },
        {
          id: "t-03-2",
          codigo: "T-03.2",
          titulo: "Pasarela transaccional de pagos/órdenes con llaves de idempotencia (Idempotency-Key)",
          subtipo: "Fintech API + Idempotencia",
          descripcion: "Garantiza exactamente-un-cargo ante reintentos de red almacenando la huella del payload y devolviendo la respuesta original o 409 ante conflicto.",
          flujo: ["Middleware Idempotency-Key", "Hash SHA-256 del cuerpo", "Bloqueo transaccional ACID", "Pruebas de reintentos concurrentes", "G2-Sec + Revisor P0"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: true,
          requiere_preview: true,
          entregables: "API transaccional idempotente, motor de estados y suite de concurrencia",
          prompt: "Construye una API REST en FastAPI para procesamiento de órdenes de pago y reembolsos parciales con soporte obligatorio de cabecera Idempotency-Key (detección de replay exacto vs. conflicto 409 si cambia el payload), máquina de estados finita estricta y pruebas de concurrencia."
        },
        {
          id: "t-03-3",
          codigo: "T-03.3",
          titulo: "API multi-tenant con Rate Limiting Token Bucket y cabeceras RFC (Retry-After)",
          subtipo: "Gobierno de Tráfico API",
          descripcion: "Protege endpoints costosos por API key o inquilino con cuotas RPM/burst, cabeceras X-RateLimit-* y respaldo distribuido Upstash o memoria.",
          flujo: ["Algoritmo Token Bucket / Sliding", "Aislamiento por tenant_id", "Cabeceras 429 Retry-After", "Pruebas deterministas de reloj", "Preview API"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          requiere_preview: true,
          entregables: "API con limitador de tasa multi-nivel y pruebas con reloj inyectable",
          prompt: "Implementa una API FastAPI multi-tenant con limitación de tráfico por plan (Free, Pro, Enterprise) usando algoritmo Token Bucket con reloj inyectable para pruebas sin esperas reales, cabeceras X-RateLimit-Remaining y Retry-After en respuestas HTTP 429, y aislamiento estricto de datos entre tenants."
        },
        {
          id: "t-03-4",
          codigo: "T-03.4",
          titulo: "API de búsqueda de alto volumen con paginación por cursores opacos y filtros seguros",
          subtipo: "Cursor Pagination + FTS",
          descripcion: "Evita la degradación O(N) de OFFSET/LIMIT usando cursores keyset firmados en Base64URL, ordenamiento estable y filtrado parametrizado anti-SQLi.",
          flujo: ["Índices compuestos SQLite/PG", "Cursor firmado HMAC", "G2-Sec anti-SQLi", "Pruebas de inserción intermedia", "Swagger /docs"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          requiere_preview: true,
          entregables: "Servicio de búsqueda keyset-paginated y pruebas sin duplicados ni saltos",
          prompt: "Desarrolla una API REST en FastAPI + SQLite FTS5 para consultar millones de eventos de auditoría mediante paginación por cursores opacos firmados (keyset pagination sin OFFSET), filtros por rango temporal ISO-8601, actor y severidad, garantizando cero registros duplicados u omitidos ante nuevas inserciones."
        },
        {
          id: "t-03-5",
          codigo: "T-03.5",
          titulo: "Receptor y despachador de Webhooks firmados con HMAC-SHA256 y ventana anti-replay",
          subtipo: "Seguridad de Webhooks",
          descripcion: "Valida firmas con hmac.compare_digest en tiempo constante, rechaza marcas de tiempo expiradas (>5 min) y registra entregas en cola dead-letter.",
          flujo: ["Verificación compare_digest", "Ventana temporal anti-replay", "Cola DLQ de fallos", "G2-Sec criptográfico", "Pruebas de ataque replay"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: true,
          requiere_preview: true,
          entregables: "Hub de webhooks entrantes/salientes con DLQ e inspección de firmas",
          prompt: "Crea un microservicio FastAPI de ingesta y reenvío de webhooks que valide firmas HMAC-SHA256 en tiempo constante con rotación dual de secretos (secreto activo + secreto previo en gracia), bloquee ataques replay con ventana de 300 segundos y mantenga una bandeja Dead-Letter Queue consultable."
        },
        {
          id: "t-03-6",
          codigo: "T-03.6",
          titulo: "Auditoría y endurecimiento de especificación OpenAPI existente estilo 42Crunch",
          subtipo: "Auditoría OpenAPI + Parche",
          descripcion: "Corrige esquemas openapi.json/.yaml laxos agregando límites maxLength/maximum, esquemas de error, securitySchemes y validación de salida.",
          flujo: ["Adjuntar openapi.yaml/.json", "Detección de brechas OWASP API", "Endurecimiento de esquemas", "G2-Sec OpenAPI Gate", "Reporte + API corregida"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: true,
          adjunto_sugerido: "Opcional: adjunta tu openapi.json o código de rutas",
          entregables: "Especificación OpenAPI 3.1 endurecida, implementación validada y matriz OWASP API",
          prompt: "Diseña una API bancaria de consulta de movimientos y transferencias internas con contrato OpenAPI 3.1 endurecido bajo criterios OWASP API Security Top 10 (prevención de BOLA/IDOR, límites estrictos en todos los strings/arrays, additionalProperties=false, respuestas 401/403/429 tipadas) y suite que valide el propio esquema OpenAPI."
        },
        {
          id: "t-03-7",
          codigo: "T-03.7",
          titulo: "Generación de suite de pruebas contractuales E2E parametrizada por OR27_BASE_URL",
          subtipo: "Contract Testing HTTP",
          descripcion: "Crea baterías de pruebas capaces de correr tanto en memoria como contra el contenedor vivo levantado en Cloud Run usando OR27_BASE_URL.",
          flujo: ["Diseño de casos positivos/negativos", "Cliente dual TestClient / HTTP", "Ejecución en runner aislado", "Verificación ciega G2", "Reporte de cobertura API"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "API + suite contractual compatible con ejecución local y remota OR27_BASE_URL",
          prompt: "Crea un servicio REST de gestión de pólizas de seguro y su suite contractual completa que soporte ejecución automática contra OR27_BASE_URL cuando la variable esté presente (y TestClient en caso contrario), verificando latencias, cabeceras de seguridad, flujos CRUD completos y errores 4xx."
        },
        {
          id: "t-03-8",
          codigo: "T-03.8",
          titulo: "API de streaming SSE (Server-Sent Events) con reconexión Last-Event-ID sin pérdida",
          subtipo: "SSE + Tiempo Real",
          descripcion: "Implementa canales de eventos en vivo con buffer numerado por secuencia para que clientes móviles o web retomen exactamente donde se quedaron.",
          flujo: ["Buffer secuencial persistente", "Endpoint text/event-stream", "Soporte Last-Event-ID", "Pruebas de corte y reconexión", "Preview en Cloud Run"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          requiere_preview: true,
          entregables: "Backend SSE con replay por secuencia, cliente web de prueba y tests",
          prompt: "Implementa en FastAPI un servidor de notificaciones operativas mediante Server-Sent Events (SSE) con numeración monótona de eventos, reenvío exacto de eventos perdidos al reconectar con la cabecera Last-Event-ID, página HTML de monitoreo en vivo y pruebas unitarias del protocolo."
        }
      ]
    },

    {
      id: "cat-04-3d-web",
      numero: "04",
      icono: "grid",
      titulo: "Gráficos 3D Web Interactivos, WebGL, Shaders GLSL y Simuladores",
      resumen: "Escenas espaciales 3D, simulaciones físicas, shaders procedurales y videojuegos en navegador impulsados por la especialización RL espacial de Kimi K3.1 Pro y verificados por G2-UI en Cloud Run.",
      carrilIdeal: "Cloud Run Preview (/preview/{id}/)",
      perfilIdeal: "P0 · Zero-Bloat (skill or27-3d-web)",
      compuertas: "G0 · G1 · G2-UI (DOM + Canvas WebGL) · G2-Sec",
      modelosDestacados: "Kimi K3.1 Pro Highspeed · Gemini 4 Neon · Claude Sonnet 5.6 · Grok 4.7",
      explicacion: "Bajo la convención or27-3d-web, OR27 genera aplicaciones 3D limpias con controles de cámara suaves, bucle requestAnimationFrame desacoplado por delta-time, degradación elegante cuando el navegador corre headless y vista inmediata dentro del Sandbox Interactivo de Cloud Run.",
      tareas: [
        {
          id: "t-04-1",
          codigo: "T-04.1",
          titulo: "Escena interactiva 3D con iluminación PBR, cámara orbital y panel de parámetros",
          subtipo: "Three.js / WebGL 3D",
          descripcion: "Construye entornos 3D navegables con materiales físicos, sombras suaves, selección de objetos por raycasting y controles interactivos.",
          flujo: ["Skill or27-3d-web + Kimi K3.1", "Escena WebGL + controles", "G2-UI inspección <canvas>", "G2-Sec anti-XSS", "Preview vivo 60 FPS"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          requiere_preview: true,
          entregables: "Aplicación 3D Web completa lista para explorar en el Sandbox Cloud Run",
          prompt: "Crea una aplicación 3D Web interactiva servida por un pequeño servidor Python/FastAPI (con /healthz) que renderice en WebGL un parque eólico costero al atardecer: turbinas animadas con velocidad de viento ajustable, iluminación solar dinámica, cámara orbital con ratón/táctil y telemetría de potencia generada en tiempo real."
        },
        {
          id: "t-04-2",
          codigo: "T-04.2",
          titulo: "Simulador físico orbital / gravitacional N-cuerpos con integrador numérico estable",
          subtipo: "Física 3D + Simulación",
          descripcion: "Combina integración simpléctica (Verlet / RK4) con trazado tridimensional de órbitas, vectores de velocidad y conservación de energía en vivo.",
          flujo: ["Integrador RK4 / Velocity Verlet", "Renderizado 3D de trayectorias", "Pruebas numéricas de conservación", "G2-UI Canvas", "Preview interactivo"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          requiere_preview: true,
          entregables: "Simulador 3D interactivo + módulo físico verificado con pruebas",
          prompt: "Desarrolla un simulador 3D interactivo de mecánica orbital de N cuerpos (sistema Tierra-Luna-Satélite y punto de Lagrange L2) con integrador simpléctico Velocity Verlet, estelas orbitales 3D, controles para lanzar maniobras Hohmann delta-v, medidor de error de energía total y servidor FastAPI con pruebas del motor físico."
        },
        {
          id: "t-04-3",
          codigo: "T-04.3",
          titulo: "Laboratorio de Shaders GLSL procedurales (océano, terreno fractal o nebulosa)",
          subtipo: "WebGL2 + Shaders GLSL",
          descripcion: "Escribe vertex y fragment shaders nativos en WebGL2 sin bibliotecas externas pesadas, con sliders para frecuencia, octavas de ruido y paleta.",
          flujo: ["Compilación WebGL2 GLSL", "Uniforms interactivos en UI", "Fallback limpio sin GPU", "G2-UI + G2-Sec", "Preview en Cloud Run"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          requiere_preview: true,
          entregables: "Aplicación WebGL2 con shaders GLSL comentados y controles en tiempo real",
          prompt: "Crea un laboratorio interactivo de shaders GLSL sobre WebGL2 puro (cero dependencias externas) que genere un terreno montañoso con océano dinámico mediante ruido fractal fBm y raymarching, con controles en pantalla para altura de olas, elevación solar, niebla atmosférica y captura PNG del lienzo."
        },
        {
          id: "t-04-4",
          codigo: "T-04.4",
          titulo: "Visualizador arquitectónico / planta industrial 3D con corte de secciones y cotas",
          subtipo: "Arquitectura & Gemelo 3D",
          descripcion: "Permite recorrer estructuras multicapa, activar planos de corte, ocultar pisos, medir distancias entre nodos y consultar fichas por elemento.",
          flujo: ["Geometría paramétrica 3D", "Picking espacial y capas", "Validación estructural G2-UI", "Pruebas de modelo paramétrico", "Preview Cloud Run"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          requiere_preview: true,
          entregables: "Visor arquitectónico 3D paramétrico desplegable en el Sandbox",
          prompt: "Construye un visualizador arquitectónico 3D Web paramétrico para un centro de datos modular: permite ajustar número de racks, pasillos fríos/calientes, ocultar techo y muros, visualizar un mapa térmico 3D de flujo de aire por rack, inspeccionar consumo en kW al hacer clic y calcular PUE estimado."
        },
        {
          id: "t-04-5",
          codigo: "T-04.5",
          titulo: "Videojuego 3D ligero en navegador con física de colisiones, cámara y puntuación",
          subtipo: "Juego 3D Web + HUD",
          descripcion: "Desarrolla juegos 3D completos ejecutables en navegador con bucle delta-time fijo, controles teclado/táctil, audio WebAudio sintético y HUD.",
          flujo: ["Arquitectura ECS / Game Loop", "Colisiones AABB/Esfera", "Audio procedural WebAudio", "G2-UI + pruebas lógicas", "Jugable en /preview/{id}/"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          requiere_preview: true,
          entregables: "Videojuego 3D Web autocontenido listo para jugar en el Sandbox",
          prompt: "Crea un videojuego 3D en navegador (servido con FastAPI para el Sandbox de OR27) donde piloteas un dron de rescate a través de un cañón procedural con anillos de control, ráfagas de viento, física suave de inercia, minimapa, efectos de sonido sintetizados con WebAudio API y tabla local de mejores tiempos."
        },
        {
          id: "t-04-6",
          codigo: "T-04.6",
          titulo: "Visualizador molecular y cristalográfico 3D interactivo (enlaces, ángulos y celdas)",
          subtipo: "Ciencia 3D en WebGL",
          descripcion: "Renderiza estructuras atómicas, redes cristalinas o superficies matemáticas 3D en representación esferas-barras con medición de distancias en Å.",
          flujo: ["Parser XYZ/PDB ligero", "Geometría 3D instanciada", "Cálculo exacto de ángulos/enlaces", "Pruebas geométricas Python", "Preview 3D"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          requiere_preview: true,
          entregables: "Visor molecular/cristalográfico 3D con moléculas precargadas y carga XYZ",
          prompt: "Desarrolla un visor 3D Web interactivo de estructuras moleculares y redes cristalinas (incluyendo benceno, cafeína, grafeno y celda diamante, más carga de coordenadas .xyz), con modos esferas-y-barras y Van der Waals, medición interactiva de distancias y ángulos de enlace, y backend FastAPI con pruebas."
        },
        {
          id: "t-04-7",
          codigo: "T-04.7",
          titulo: "Gemelo digital 3D con telemetría SSE en vivo desde backend Python",
          subtipo: "Digital Twin 3D + SSE",
          descripcion: "Conecta sensores simulados o reales en FastAPI mediante Server-Sent Events hacia una maqueta 3D que cambia estado, alertas y vibración en vivo.",
          flujo: ["Simulador estocástico FastAPI", "Stream SSE tiempo real", "Escena 3D sincronizada", "Pruebas de alertas y umbrales", "Preview Full-Stack 3D"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          requiere_preview: true,
          entregables: "Gemelo digital Full-Stack (FastAPI SSE + Escena 3D WebGL) y pruebas",
          prompt: "Crea un gemelo digital 3D Full-Stack (FastAPI + SSE + WebGL) de una línea de embotellado con 4 estaciones: el backend transmite cada segundo temperatura, presión, RPM y anomalías detectadas por z-score; la vista 3D anima las bandas y resalta en ámbar/rojo cualquier estación en alerta permitiendo inyectar fallos de prueba."
        },
        {
          id: "t-04-8",
          codigo: "T-04.8",
          titulo: "Explorador 3D de superficies matemáticas, campos vectoriales y nubes de puntos",
          subtipo: "Visualización Matemática 3D",
          descripcion: "Grafica en 3D superficies paramétricas z=f(x,y), gradientes, líneas de corriente de sistemas de Lorenz/Rossler y proyecciones PCA/UMAP.",
          flujo: ["Evaluador matemático seguro", "Mallado 3D con mapa de color", "Controles de corte y rotación", "G2-UI + pruebas numéricas", "Preview 3D"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          requiere_preview: true,
          entregables: "Explorador matemático 3D interactivo con presets de sistemas dinámicos",
          prompt: "Construye un laboratorio matemático 3D Web interactivo que permita explorar superficies multivariables, campos de gradiente y atractores caóticos 3D (Lorenz, Rossler y Thomas) integrados en tiempo real, con mapa de colores por curvatura/velocidad, rotación libre y exportación de puntos en CSV."
        }
      ]
    },

    {
      id: "cat-05-finanzas",
      numero: "05",
      icono: "sheet",
      titulo: "Finanzas Cuantitativas, SEC EDGAR XBRL, Macro FRED y Mercados Tiingo",
      resumen: "Análisis financiero institucional alimentado por datos oficiales costo-$0 en Perfil P1: estados XBRL auditados de la SEC, +800,000 series de la Reserva Federal (FRED), precios ajustados Tiingo, Tesoro de EE. UU., Banco Mundial y BCE.",
      carrilIdeal: "Cloud Run Jobs / Vertex Sandbox",
      perfilIdeal: "P1 · Finanzas y Macro Auditada",
      compuertas: "G0 (Sin PII) · P1 Nonce · G2-Office (.xlsx) · G2-Math · Revisor P0",
      modelosDestacados: "Claude Opus 5.6 · GPT-6.3 Astra · Kimi K3.1 (1.05M) · Gemini 4 Carbon",
      explicacion: "En vez de inventar ingresos o tasas desactualizadas, el Perfil P1 monta automáticamente los conectores oficiales (SEC EDGAR, FRED, Tiingo, U.S. Treasury, World Bank y BCE FX) envueltos en sobres anti-injection, ejecuta los cálculos exactos en Python y entrega modelos Excel .xlsx sin errores de fórmula o reportes PDF.",
      tareas: [
        {
          id: "t-05-1",
          codigo: "T-05.1",
          titulo: "Valuación DCF institucional con estados auditados XBRL 10-K / 10-Q de SEC EDGAR",
          subtipo: "SEC EDGAR XBRL + Excel DCF",
          descripcion: "Extrae ingresos, EBIT, flujo libre de caja, deuda y acciones diluidas directamente de data.sec.gov y construye un modelo DCF con tabla de sensibilidad.",
          flujo: ["P1 · SEC EDGAR XBRL + Tesoro", "Cálculo FCF y WACC en Python", "Libro .xlsx con fórmulas vivas", "G2-Office (0 errores #REF!)", "Revisor financiero P0"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Libro Excel .xlsx multi-hoja (Histórico XBRL, DCF, Sensibilidad WACC/g) + resumen ejecutivo",
          prompt: "Consulta en SEC EDGAR los estados financieros XBRL anuales (10-K) más recientes de Microsoft (MSFT) y la tasa libre de riesgo a 10 años del Tesoro de EE. UU. / FRED; construye un modelo de valuación DCF a 5 años en un archivo valuacion_msft.xlsx con fórmulas dinámicas y matriz de sensibilidad WACC vs. crecimiento terminal."
        },
        {
          id: "t-05-2",
          codigo: "T-05.2",
          titulo: "Tablero macroeconómico con series oficiales de la Reserva Federal (FRED +800k series)",
          subtipo: "FRED St. Louis Fed",
          descripcion: "Cruza tasas FEDFUNDS, SOFR, inflación CPI/PCE, desempleo UNRATE, spread de recesión T10Y2Y y tipo de cambio DEXMXUS con datos reales de la Fed.",
          flujo: ["P1 · or27-fred-macro", "Alineación temporal y tasas YoY", "Gráficos y tablas verificadas", "G2-Office / CSV / PDF", "Dictamen P0"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Informe macroeconómico PDF/Markdown + dataset CSV limpio con fuentes FRED",
          prompt: "Obtén desde FRED las observaciones recientes de FEDFUNDS, inflación subyacente CPILFESL, rendimiento del bono a 10 años DGS10, diferencial T10Y2Y y tipo de cambio DEXMXUS; calcula la tasa real ex-post, analiza el régimen monetario actual y genera un informe PDF con gráficos junto con el CSV consolidado."
        },
        {
          id: "t-05-3",
          codigo: "T-05.3",
          titulo: "Backtesting cuantitativo de estrategias con precios OHLCV adjClose reales de Tiingo",
          subtipo: "Tiingo Market Data + Backtest",
          descripcion: "Usa adjClose (ajustado por splits y dividendos reales) de acciones y ETFs en Tiingo para medir CAGR, Sharpe, Sortino, Max Drawdown y rotación.",
          flujo: ["P1 · or27-tiingo-market", "Motor backtest sin look-ahead bias", "Cálculo Sharpe/Drawdown/Calmar", "Suite de pruebas del motor", "Reporte cuantitativo"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Código del backtester, pruebas anti-lookahead, métricas CSV y reporte gráfico",
          prompt: "Descarga con Tiingo los precios diarios ajustados (adjClose) de SPY, QQQ, TLT y GLD de los últimos 3 años; ejecuta en Python un backtest mensual de paridad de riesgo (inverse-volatility) con costos de transacción de 10 bps frente a un benchmark 60/40, reportando CAGR, Sharpe, Sortino y Maximum Drawdown."
        },
        {
          id: "t-05-4",
          codigo: "T-05.4",
          titulo: "Optimización de portafolio de Markowitz, Frontera Eficiente y VaR / CVaR Monte Carlo",
          subtipo: "Riesgo de Mercado + VaR",
          descripcion: "Calcula matriz de covarianzas empírica, cartera de mínima varianza, máximo Sharpe y pérdidas esperadas en cola (Expected Shortfall al 99 %).",
          flujo: ["P1 · Tiingo + FRED (tasa libre)", "Optimización cuadrática Python", "Simulación Monte Carlo 50k", "G2-Test matemático", "Excel + Informe PDF"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Pesos óptimos, curva de Frontera Eficiente PNG/PDF y libro .xlsx de riesgo",
          prompt: "Con precios históricos reales de Tiingo para AAPL, MSFT, NVDA, JPM, XOM y LLY y la tasa libre de riesgo de corto plazo en FRED, calcula en Python la Frontera Eficiente sin ventas en corto, el portafolio de máximo Ratio de Sharpe y el VaR / CVaR paramétrico e histórico al 95 % y 99 % a 10 días."
        },
        {
          id: "t-05-5",
          codigo: "T-05.5",
          titulo: "Monitor multi-activo de cotizaciones intradía IEX y criptoactivos con Tiingo",
          subtipo: "Tiingo IEX + Cripto",
          descripcion: "Consulta precios recientes IEX de renta variable estadounidense y pares cripto (BTCUSD, ETHUSD) respetando la triple guarda gratuita de Tiingo.",
          flujo: ["P1 · tiingo_iex_quote + crypto", "Cálculo de volatilidad y correlación", "Validación en Sandbox Python", "Tabla auditada CSV/JSON", "Revisión P0"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Instantánea comparativa de mercado verificada y análisis de dispersión",
          prompt: "Consulta mediante Tiingo las cotizaciones IEX actuales e historial reciente de SPY, QQQ, NVDA y MSFT junto con BTCUSD, calcula la correlación rodante de 30 días y la volatilidad anualizada de cada activo, y entrega una ficha ejecutiva comparativa con tabla CSV verificada."
        },
        {
          id: "t-05-6",
          codigo: "T-05.6",
          titulo: "Comparativa fundamental multi-empresa (Peers XBRL) y múltiplos de valuación",
          subtipo: "SEC EDGAR Peer Benchmarking",
          descripcion: "Compara márgenes brutos/operativos, ROIC, apalancamiento neto y crecimiento de ingresos entre competidores directos usando hechos XBRL estandarizados.",
          flujo: ["P1 · SEC EDGAR + Tiingo", "Normalización contable XBRL", "Cálculo ROIC, márgenes y múltiplos", "Inspector .xlsx G2", "Dictamen comparativo"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Matriz comparativa de competidores en Excel .xlsx y análisis ejecutivo",
          prompt: "Extrae de SEC EDGAR los fundamentales XBRL auditados y de Tiingo la capitalización/precio reciente para comparar financiera y operativamente a AAPL, MSFT y GOOGL (crecimiento de ingresos, margen operativo, FCF conversion y efectivo neto), entregando un libro comparativo peers_tech.xlsx y conclusiones."
        },
        {
          id: "t-05-7",
          codigo: "T-05.7",
          titulo: "Análisis macro internacional y riesgo cambiario (Banco Mundial + BCE FX + Tesoro)",
          subtipo: "Macro Global Costo-$0",
          descripcion: "Cruza PIB, inflación y deuda/PIB del Banco Mundial con tipos de cambio de referencia del Banco Central Europeo y la curva soberana de EE. UU.",
          flujo: ["P1 · World Bank + BCE + Treasury", "Panel de datos multi-país", "Cálculo de paridad y spreads", "Reporte PDF + CSV", "Revisor P0"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Estudio macroeconómico comparativo por país y series limpias en CSV",
          prompt: "Usando los conectores oficiales del Banco Mundial, tipos de cambio del BCE y tasas del Tesoro de EE. UU., elabora un estudio comparativo entre México, Estados Unidos, Alemania y Japón (crecimiento del PIB, inflación, inversión respecto al PIB y evolución cambiaria reciente) con tablas CSV y reporte PDF."
        },
        {
          id: "t-05-8",
          codigo: "T-05.8",
          titulo: "Valuación de renta fija, curva de rendimientos, duración modificada y convexidad",
          subtipo: "Renta Fija + Inmunización",
          descripcion: "Modela carteras de bonos gubernamentales y corporativos sobre la curva real del Tesoro, midiendo sensibilidad ante choques paralelos y de pendiente.",
          flujo: ["P1 · Curva U.S. Treasury / FRED", "Interpolación Nelson-Siegel/Spline", "Duración Macaulay y Convexidad", "Pruebas exactas Python", "Libro .xlsx de bonos"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Calculadora de bonos verificada, pruebas unitarias y reporte de estrés de tasas",
          prompt: "Obtén la curva actual de rendimientos del Tesoro de EE. UU. (plazos 3M, 2Y, 5Y, 10Y y 30Y), construye en Python un motor de valuación e inmunización de una cartera de 4 bonos con cálculo exacto de YTM, Duración Modificada, DV01, Convexidad y pérdidas/ganancias ante choques de +100 y -100 bps."
        }
      ]
    },

    {
      id: "cat-06-simbolico",
      numero: "06",
      icono: "check",
      titulo: "Matemáticas Simbólicas, Física, Química y Actuaría (Wolfram|Alpha + G2-Math)",
      resumen: "Cálculo simbólico exacto, ecuaciones diferenciales, constantes físicas CODATA y actuaría respaldados por Wolfram|Alpha LLM API en Perfil P1 y por la compuerta determinista G2-Math.",
      carrilIdeal: "Vertex Sandbox / Cloud Run Jobs",
      perfilIdeal: "P1 · Cómputo Simbólico y Física",
      compuertas: "G0 (Sin PII) · P1 Wolfram Oracle · G2-Math ·Ejecución Python",
      modelosDestacados: "Claude Fable 5.2 / Opus 5.6 · GPT-6.3 Astra · DeepSeek V4 · Gemini 4 Carbon",
      explicacion: "Los LLMs puros pueden equivocarse en signos algebraicos o factores de integración. En OR27 el modelo consulta el servidor MCP or27-wolfram-oracle en P1 y además verifica numérica y simbólicamente cada expresión en Python dentro del sandbox antes de emitir la demostración.",
      tareas: [
        {
          id: "t-06-1",
          codigo: "T-06.1",
          titulo: "Resolución exacta de integrales definidas, impropias y series infinitas",
          subtipo: "Cálculo Simbólico + G2-Math",
          descripcion: "Obtiene la forma cerrada simbólica exacta (con pi, logaritmos o funciones gamma/zeta) y la contrasta con cuadratura numérica de alta precisión.",
          flujo: ["P1 · wolfram_symbolic_oracle", "Derivación paso a paso", "Cuadratura numérica en Sandbox", "G2-Math verificación", "Documento con LaTeX limpio"],
          modo: "texto",
          carril: "vertex_sandbox",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Desarrollo analítico paso a paso y script Python de doble verificación numérica",
          prompt: "Resuelve de forma simbólica exacta y verifica con Wolfram|Alpha y un módulo Python (calculo_integrales.py + test_calculo_integrales.py con unittest) las siguientes integrales impropias: (1) integral de 0 a infinito de (x^3 / (e^x - 1)) dx, y (2) integral de 0 a infinito de (cos(2x) / (x^2 + 9)) dx, documentando el desarrollo analítico."
        },
        {
          id: "t-06-2",
          codigo: "T-06.2",
          titulo: "Ecuaciones diferenciales ordinarias/parciales (EDOs/EDPs) con condiciones de frontera",
          subtipo: "EDOs / Sistemas Dinámicos",
          descripcion: "Encuentra la solución analítica exacta y verifica simbólicamente que satisface tanto la ecuación diferencial como las condiciones iniciales.",
          flujo: ["Planteamiento de la EDO", "Consulta Wolfram|Alpha LLM API", "Sustitución y prueba numérica RK4", "G2-Math verificación", "Gráfica de respuesta temporal"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Solución analítica cerrada, código de verificación RK4 y gráfica PNG/PDF",
          prompt: "Obtén la solución analítica exacta del oscilador amortiguado forzado y''(t) + 2*y'(t) + 5*y(t) = 10*cos(2*t) con condiciones iniciales y(0)=1, y'(0)=0, verifícala con el oráculo simbólico Wolfram|Alpha y compárala contra un integrador Runge-Kutta de 4to orden en Python graficando régimen transitorio y estacionario."
        },
        {
          id: "t-06-3",
          codigo: "T-06.3",
          titulo: "Transformadas de Laplace / Fourier y análisis de estabilidad de sistemas de control",
          subtipo: "Ingeniería de Control",
          descripcion: "Calcula funciones de transferencia, polos, ceros, márgenes de ganancia/fase, respuesta al escalón y criterios de estabilidad de Routh-Hurwitz.",
          flujo: ["P1 · Wolfram simbólico", "Polos, ceros y fracción parcial", "Simulación temporal/frecuencia Python", "G2-Math + G2-Test", "Reporte técnico de control"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Análisis simbólico de estabilidad, sintonización PID y gráficas Bode/escalón",
          prompt: "Para una planta con función de transferencia G(s) = 20 / (s * (s + 2) * (s + 5)), determina simbólicamente mediante Routh-Hurwitz y Wolfram|Alpha el rango exacto de ganancia proporcional Kp para estabilidad en lazo cerrado, diseña un controlador PID con sobreimpulso menor al 10 % y verifica la respuesta en Python."
        },
        {
          id: "t-06-4",
          codigo: "T-06.4",
          titulo: "Álgebra lineal simbólica, polinomio característico, autovalores y cadenas de Markov",
          subtipo: "Matrices & Procesos Estocásticos",
          descripcion: "Calcula espectros exactos, distribuciones estacionarias, tiempos medios de absorción y potencias n-ésimas de matrices paramétricas.",
          flujo: ["Diagonalización / Jordan simbólica", "Contraste con Wolfram|Alpha", "Simulación Monte Carlo en Python", "G2-Test de invariantes", "Informe matemático"],
          modo: "texto",
          carril: "vertex_sandbox",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Demostración matricial exacta y validación estocástica ejecutable",
          prompt: "Dada una cadena de Markov absorbente de calificación crediticia con 4 estados (Vigente, Mora-30, Mora-90 y Castigo/Pago), calcula de manera exacta la matriz fundamental N = (I - Q)^(-1), el número esperado de meses antes de absorción y las probabilidades finales, verificando los resultados analíticos contra Wolfram y Monte Carlo."
        },
        {
          id: "t-06-5",
          codigo: "T-06.5",
          titulo: "Física e ingeniería con constantes CODATA exactas y consistencia dimensional",
          subtipo: "Física + Análisis Dimensional",
          descripcion: "Resuelve problemas de electromagnetismo, termodinámica, óptica, transferencia de calor o mecánica cuántica con conversión exacta de unidades SI.",
          flujo: ["P1 · Constantes CODATA Wolfram", "Verificación de unidades SI", "Modelo computacional Python", "G2-Math tolerancia estricta", "Ficha de ingeniería"],
          modo: "texto",
          carril: "vertex_sandbox",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Cálculo físico verificado con unidades SI exactas y análisis de sensibilidad",
          prompt: "Usando constantes físicas CODATA exactas verificadas en Wolfram|Alpha, calcula la potencia radiada por unidad de área (Stefan-Boltzmann), el pico de longitud de onda de Wien y la fracción de energía emitida en el espectro visible (380 nm a 750 nm) para un cuerpo negro a 5,778 K, validando la integración de Planck en Python."
        },
        {
          id: "t-06-6",
          codigo: "T-06.6",
          titulo: "Estequiometría química, equilibrio termodinámico (ΔG, Kp) y cinética de reacciones",
          subtipo: "Química & Ingeniería Química",
          descripcion: "Balancea reacciones redox complejas, calcula masas molares exactas, reactivo limitante, pH de soluciones buffer y perfiles cinéticos.",
          flujo: ["P1 · Propiedades químicas Wolfram", "Balance matricial de átomos/carga", "Integración cinética en Python", "Pruebas de conservación de masa", "Reporte técnico"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Balance estequiométrico verificado, simulador cinético Python y tablas CSV",
          prompt: "Verifica las masas molares exactas con Wolfram|Alpha, balancea algebraicamente la reacción redox entre permanganato de potasio (KMnO4) y sulfato ferroso (FeSO4) en medio ácido sulfúrico (H2SO4), y construye un módulo Python con pruebas que calcule reactivo limitante, rendimiento teórico y balance de átomos/carga."
        },
        {
          id: "t-06-7",
          codigo: "T-06.7",
          titulo: "Cálculo actuarial de primas netas, anualidades contingentes y reservas matemáticas",
          subtipo: "Actuaría & Seguros",
          descripcion: "Modela tablas de mortalidad Gompertz-Makeham, valor presente actuarial, reservas prospectivas/retrospectivas y solvencia de carteras.",
          flujo: ["Ley de mortalidad Makeham", "Verificación de integrales Wolfram", "Tablas de conmutación en Python", "Libro .xlsx actuarial", "G2-Office + G2-Math"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Motor actuarial Python, pruebas de equivalencia prospectiva=retrospectiva y .xlsx",
          prompt: "Implementa en Python un modelo actuarial de seguro dotal mixto a 20 años para edad x=35 bajo ley de mortalidad de Makeham e interés técnico del 4.5 % anual: calcula prima neta única, prima anual nivelada y evolución de la reserva matemática año por año, verificando la igualdad reserva prospectiva = retrospectiva y exportando a Excel."
        },
        {
          id: "t-06-8",
          codigo: "T-06.8",
          titulo: "Auditoría matemática forense de fórmulas y algoritmos existentes con contraejemplos",
          subtipo: "Verificación Formal / Contraejemplos",
          descripcion: "Inspecciona ecuaciones de papers, hojas de cálculo o código productivo para demostrar equivalencia algebraica o encontrar el contraejemplo exacto.",
          flujo: ["Extracción de fórmulas", "Simplificación simbólica Wolfram", "Búsqueda sistemática en Python", "Demostración o contraejemplo", "Dictamen G2-Math"],
          modo: "texto",
          carril: "vertex_sandbox",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Dictamen matemático formal con prueba simbólica y script reproducible",
          prompt: "Audita matemáticamente la estabilidad numérica y exactitud algebraica de tres fórmulas distintas para calcular la varianza muestral en una sola pasada (fórmula ingenua E[X^2]-E[X]^2 vs. algoritmo online de Welford vs. Chan paralelo) sobre datos con media 10^9 y desviación 1, verificando identidades simbólicas y pérdida de dígitos IEEE-754."
        }
      ]
    },

    {
      id: "cat-07-optimizacion-nim",
      numero: "07",
      icono: "diff",
      titulo: "Investigación de Operaciones, Logística VRP/TSP y GPU NVIDIA NIM",
      resumen: "Optimización combinatoria de rutas vehiculares (cuOpt + Held-Karp exacto / 2-opt), programación lineal entera (MILP) y microservicios especializados GPU en NVIDIA NIM (Nemotron 3.5 Super VL 120B y Laguna XS 2.1).",
      carrilIdeal: "Cloud Run Jobs + NVIDIA NIM GPU",
      perfilIdeal: "P1 · Optimización GPU y NIM",
      compuertas: "G0 (Sin PII) · P1 or27-nvidia-nim · G2-Test Restricciones · Revisor P0",
      modelosDestacados: "NVIDIA Nemotron 3.5 Super VL 120B · Laguna XS 2.1 · Claude Opus 5.6 · GPT-6.3",
      explicacion: "Los LLMs son excelentes formulando modelos matemáticos, pero nunca deben adivinar rutas óptimas a ojo. En OR27, el Perfil P1 delega el cálculo combinatorio al solver híbrido de or27-nvidia-nim (cuOpt GPU + Held-Karp exacto y VRP 2-opt) y valida matemáticamente capacidades, visitas únicas y costo total en G2.",
      tareas: [
        {
          id: "t-07-1",
          codigo: "T-07.1",
          titulo: "Ruteo vehicular capacitado multi-flota (CVRP) con costo óptimo verificado",
          subtipo: "NVIDIA cuOpt / VRP Solver",
          descripcion: "Asigna paradas de reparto a una flota con capacidad máxima por camión minimizando kilómetros totales y verificando que ninguna ruta exceda carga.",
          flujo: ["P1 · nvidia_cuopt_vrp_solver", "Matriz Haversine / distancias", "Validación dura de capacidades", "Mapa SVG/HTML + CSV rutas", "G2-Test optimalidad"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Plan maestro de rutas por vehículo (CSV/JSON), mapa visual SVG y pruebas de factibilidad",
          prompt: "Resuelve un problema de ruteo vehicular capacitado (CVRP) para un centro de distribución en Monterrey con 14 clientes geolocalizados, demandas de entre 80 y 320 kg y una flota de 4 camionetas con capacidad de 750 kg cada una; usa el solver VRP de OR27, verifica que todas las restricciones se cumplan al 100 % y genera hoja de ruta CSV y mapa SVG."
        },
        {
          id: "t-07-2",
          codigo: "T-07.2",
          titulo: "Problema del Agente Viajero (TSP) exacto con programación dinámica Held-Karp",
          subtipo: "TSP Exacto + Cota Inferior",
          descripcion: "Obtiene el ciclo hamiltoniano de costo mínimo matemático garantizado para instancias medianas y cuantifica el ahorro porcentual frente a ruta voraz.",
          flujo: ["P1 · Solver Held-Karp / cuOpt", "Comparación vs. Nearest-Neighbor", "Verificación de permutación válida", "Visualización del tour óptimo", "Reporte técnico"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Tour óptimo certificado, comparativa contra heurísticas y pruebas unitarias",
          prompt: "Calcula el circuito cerrado óptimo exacto (TSP) para inspeccionar 12 subestaciones eléctricas con coordenadas (x, y) asimétricas por pendientes viales, compara el costo exacto obtenido con Held-Karp / solver NVIDIA NIM frente a la heurística del vecino más cercano y entrega el itinerario ordenado con gráfico del recorrido."
        },
        {
          id: "t-07-3",
          codigo: "T-07.3",
          titulo: "Planificación de cadena de suministro, transporte multi-planta e inventarios",
          subtipo: "Investigación de Operaciones",
          descripcion: "Minimiza costos combinados de producción, flete y almacenamiento entre fábricas, centros regionales y clientes con análisis de precios sombra.",
          flujo: ["Formulación matemática lineal", "Solver exacto en Python", "Verificación de balance de flujo", "Libro .xlsx de despacho", "G2-Office + G2-Test"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Modelo de optimización Python, matriz óptima en Excel .xlsx y análisis de sensibilidad",
          prompt: "Formula y resuelve en Python un problema de red de suministro de 3 plantas productoras, 2 centros de consolidación y 8 mercados finales a lo largo de 4 trimestres con capacidades máximas, inventario de seguridad y costos de transporte diferenciados; verifica conservación de flujo en cada nodo y exporta el plan óptimo a Excel."
        },
        {
          id: "t-07-4",
          codigo: "T-07.4",
          titulo: "Asignación óptima de turnos de personal, guardias médicas o tripulaciones",
          subtipo: "Scheduling & Rostering",
          descripcion: "Genera calendarios libres de conflictos respetando descansos mínimos legales, habilidades certificadas por puesto y equidad de guardias nocturnas.",
          flujo: ["Restricciones duras y blandas", "Búsqueda exacta / Branch & Bound", "Validador independiente de reglas", "Calendario .xlsx y .csv", "Revisión P0"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Rol de turnos óptimo verificado al 100 % contra reglas laborales + Excel",
          prompt: "Construye un optimizador en Python para programar 14 días de turnos (matutino, vespertino, nocturno) de 12 enfermeros con niveles Junior/Senior: exige al menos 1 Senior por turno, prohíbe turno matutino tras guardia nocturna, limita a máximo 5 turnos por semana y equilibra la carga nocturna, entregando validador de restricciones y tabla Excel."
        },
        {
          id: "t-07-5",
          codigo: "T-07.5",
          titulo: "Optimización de corte industrial (Cutting Stock) y empaquetado de contenedores",
          subtipo: "Minimización de Merma",
          descripcion: "Reduce desperdicio de bobinas de acero, papel, vidrio o tarimas calculando patrones de corte óptimos y porcentaje exacto de aprovechamiento.",
          flujo: ["Generación de patrones factibles", "Optimización entera de bobinas", "Verificación de piezas surtidas", "Diagrama SVG de patrones", "Reporte de ahorro"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Plan de corte con merma mínima, diagrama visual SVG de patrones y suite de pruebas",
          prompt: "Desarrolla un motor de optimización Cutting Stock 1D en Python para cortar barras maestras de acero de 12,000 mm de longitud con pérdida por sierra (kerf) de 4 mm para surtir pedidos exactos de 6 longitudes distintas, minimizando el total de barras maestras usadas y dibujando en SVG los patrones de corte."
        },
        {
          id: "t-07-6",
          codigo: "T-07.6",
          titulo: "Ruta crítica CPM / PERT probabilístico y compresión costo-tiempo (Crashing)",
          subtipo: "Gestión Cuantitativa de Proyectos",
          descripcion: "Identifica holguras totales/libres, probabilidad de terminar a tiempo y qué actividades acelerar al menor costo marginal por día ganado.",
          flujo: ["Grafo DAG de precedencias", "Cálculo CPM + Monte Carlo PERT", "Optimización de Crashing", "Diagrama de Gantt SVG / Excel", "G2-Test"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Motor CPM/PERT, curva costo-duración óptima, Gantt SVG y libro .xlsx",
          prompt: "Implementa en Python un analizador de proyectos CPM/PERT y compresión costo-tiempo (project crashing) para una parada de mantenimiento industrial de 16 actividades con tiempos optimista/probable/pesimista y costos de aceleración por día: identifica la ruta crítica, la probabilidad de cumplir en 28 días y el plan mínimo para reducir 5 días."
        },
        {
          id: "t-07-7",
          codigo: "T-07.7",
          titulo: "Inferencia especializada y síntesis técnica sobre microservicios GPU NVIDIA NIM",
          subtipo: "Nemotron 3.5 Super VL 120B",
          descripcion: "Aprovecha el catálogo gratuito de NVIDIA NIM (Nemotron 3.5 Super VL 120B y Lightning 30B) desde P1 como perspectiva adicional en problemas de ingeniería.",
          flujo: ["P1 · nvidia_nim_specialized_gpu", "Failover automático NVCF", "Contraste en Sandbox Python", "Sobre Nonce anti-injection", "Revisión cruzada P0"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Solución técnica contrastada con microservicio NVIDIA NIM y validada en código",
          prompt: "Consulta el microservicio especializado de NVIDIA NIM en P1 para contrastar arquitecturas de colas de baja latencia (ring buffer lock-free LMAX Disruptor vs. canales MPMC acotados) y construye en Python una simulación discreta de colas M/M/c verificada contra la fórmula exacta de Erlang-C."
        },
        {
          id: "t-07-8",
          codigo: "T-07.8",
          titulo: "Diseño óptimo de ubicación de almacenes (Facility Location) y cobertura máxima",
          subtipo: "Diseño de Red Logística",
          descripcion: "Decide qué centros regionales abrir equilibrando CAPEX fijo de apertura contra costos variables de última milla y niveles de servicio en horas.",
          flujo: ["Modelo binario de apertura", "Evaluación exacta de combinaciones", "Análisis de resiliencia N-1", "Mapa de cobertura SVG + CSV", "G2-Test"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Selección óptima de ubicaciones, análisis de contingencia N-1 y reporte ejecutivo",
          prompt: "Resuelve en Python un modelo de ubicación de instalaciones capacitadas (Capacitated Facility Location) con 7 sitios candidatos (cada uno con costo fijo anual y capacidad máxima) para abastecer a 20 zonas metropolitanas con SLA de entrega menor a 6 horas, incluyendo análisis de contingencia si cae el almacén principal."
        }
      ]
    },

    {
      id: "cat-08-gpu-ml",
      numero: "08",
      icono: "cloud",
      titulo: "Ciencia de Datos, Machine Learning y Cómputo GPU/TPU (Modal · Kaggle · Colab)",
      resumen: "Ejecución acelerada desde GPUs serverless instantáneas (<3 s en Modal: T4, L4, A100, H100, B200) hasta entrenamientos largos en Kaggle Batch (2× T4 32 GB 30 h/sem y TPU v5e-8 20 h/sem) con datasets reales ingeridos a GCS.",
      carrilIdeal: "Modal GPU (<3 s) / Kaggle GPU-TPU / Colab MCP",
      perfilIdeal: "P0 o P1 (Kaggle Official MCP)",
      compuertas: "G0 (Bloqueo PII en Kaggle/Modal) · 0 Red en Sandbox · G2-Test Métricas",
      modelosDestacados: "Gemini 4 Carbon · Claude Opus 5.6 · GPT-6.3 Astra · DeepSeek V4",
      explicacion: "OR27 separa radicalmente exploración y cómputo pesado: descubre datasets reales con Kaggle MCP en P1, los descarga al bucket privado de GCS con Signed URLs V4 de solo lectura, lanza cómputo CUDA instantáneo en Modal (<3 s, $30/mes gratis) o lotes multi-hora en Kaggle GPU/TPU (privados, sin internet y sin IAM) y audita las métricas finales en G2.",
      tareas: [
        {
          id: "t-08-1",
          codigo: "T-08.1",
          titulo: "Cómputo CUDA / PyTorch instantáneo (<3 s cold-start) en Modal Serverless GPU",
          subtipo: "Modal GPU (T4..H100/B200)",
          descripcion: "Ejecuta álgebra tensorial, fine-tuning rápido o inferencia batch en GPUs NVIDIA dedicadas con red bloqueada (block_network=True) y cobro al segundo.",
          flujo: ["G0 · Verificar 0 PII", "Guarda FinOps $28/$30 Modal", "Arranque contenedor GPU <3 s", "Captura métricas y stdout", "Verificación G2"],
          modo: "ejecutar",
          carril: "modal_gpu",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Salida verificada de ejecución en GPU NVIDIA serverless y telemetría de tiempos",
          prompt: "Escribe y ejecuta en Python un benchmark científico que detecte si hay GPU CUDA disponible (y opere también en CPU como respaldo), entrene un perceptrón multicapa residual sobre un problema sintético no lineal de 40,000 muestras con validación cruzada estratificada y reporte pérdida, ROC-AUC, calibración Brier y throughput."
        },
        {
          id: "t-08-2",
          codigo: "T-08.2",
          titulo: "Entrenamiento profundo multi-hora en Kaggle Batch Dual-GPU (2× NVIDIA T4 = 32 GB VRAM)",
          subtipo: "Kaggle Batch GPU (30 h/sem)",
          descripcion: "Empuja kernels privados sin internet (is_private=true, enable_internet=false, 0 IAM) para entrenamientos extensos de visión, series de tiempo o NLP.",
          flujo: ["G0 · 0 PII + Frontera NO-LINK", "Empuje kernel privado 2×T4", "Monitoreo headless status/output", "Descarga de métricas y pesos", "G2-Test"],
          modo: "ejecutar",
          carril: "kaggle_gpu",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Artefactos de entrenamiento, historial de épocas y métricas validadas fuera de muestra",
          prompt: "Diseña y ejecuta un experimento de pronóstico probabilístico multi-horizonte sobre series temporales estacionales con ruido heterocedástico, comparando un modelo neuronal secuencial frente a un baseline estadístico fuerte mediante validación walk-forward estricta y reportando MAE, RMSE y cobertura del intervalo al 90 %."
        },
        {
          id: "t-08-3",
          codigo: "T-08.3",
          titulo: "Entrenamiento tensorial de gran escala en Kaggle Batch TPU v5e-8 (20 h/sem gratis)",
          subtipo: "Kaggle Batch TPU v5e-8",
          descripcion: "Aprovecha las 20 horas semanales gratuitas de acelerador Google TPU v5e-8 bajo aislamiento privado para álgebra matricial masiva y transformadores.",
          flujo: ["G0 · Confinamiento sin PII", "Guarda semanal 18/20 h TPU", "Kernel privado TPU sin red", "Recolección de artefactos", "Auditoría G2"],
          modo: "ejecutar",
          carril: "kaggle_tpu",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Resultados de cómputo tensorial acelerado y métricas reproducibles con semilla fija",
          prompt: "Construye y ejecuta un experimento reproducible con semilla fija para factorización matricial regularizada de gran escala y búsqueda de hiperparámetros, midiendo error de reconstrucción en conjunto de retención, estabilidad numérica y tiempo por iteración."
        },
        {
          id: "t-08-4",
          codigo: "T-08.4",
          titulo: "Descubrimiento de datasets reales, esquemas y modelos open-weights con Kaggle MCP",
          subtipo: "P1 · Kaggle Official MCP",
          descripcion: "Consulta en solo lectura el servidor oficial https://www.kaggle.com/mcp para hallar datasets con licencia clara, columnas reales y benchmarks previos.",
          flujo: ["P1 · Kaggle Official MCP", "Filtro de licencia y tamaño", "Sobre Nonce anti-injection", "Diseño de pipeline de datos", "Reporte curado"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Catálogo curado de datasets reales con metadatos verificados y pipeline Python listo",
          prompt: "Usa Kaggle MCP en P1 para identificar datasets públicos de alta calidad y tamaño menor a 200 MiB sobre detección de fraude en transacciones o predicción de abandono de clientes (churn), documenta sus esquemas/licencias y genera un pipeline completo en Python de validación de esquema, detección de data leakage y evaluación."
        },
        {
          id: "t-08-5",
          codigo: "T-08.5",
          titulo: "Pipeline completo de Machine Learning tabular sin fuga de datos (Zero Data Leakage)",
          subtipo: "ML Tabular + Calibración",
          descripcion: "Construye pipelines con imputación dentro de cada fold, validación estratificada/temporal, curvas Precision-Recall, calibración e importancia por permutación.",
          flujo: ["Auditoría anti-leakage", "Validación cruzada anidada", "Umbral óptimo costo-beneficio", "G2-Test sobre datos nuevos", "Reporte + modelo serializado"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          adjunto_sugerido: "Puedes adjuntar tu archivo .csv/.parquet o pedir generación de benchmark",
          entregables: "Pipeline Python modular, pruebas anti-leakage, gráficos de calibración y reporte CSV/PDF",
          prompt: "Desarrolla un pipeline reproducible en Python para clasificación binaria desbalanceada (tasa positiva 3 %) con validación cruzada estratificada sin data leakage, calibración de probabilidades, selección de umbral óptimo según matriz de costos de negocio, importancia de variables por permutación y suite completa de pruebas."
        },
        {
          id: "t-08-6",
          codigo: "T-08.6",
          titulo: "Detección estadística de anomalías, deriva de datos (PSI / KS Drift) y observabilidad ML",
          subtipo: "MLOps & Drift Detection",
          descripcion: "Monitorea modelos en producción calculando Population Stability Index (PSI), test Kolmogorov-Smirnov, Jensen-Shannon y alertas de recalibración.",
          flujo: ["Cálculo exacto PSI / KS / JS", "Detección de anomalías robustas", "Simulación de deriva gradual", "Suite ciega G2-Test", "Dashboard HTML/CSV"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Motor de observabilidad MLOps, pruebas estadísticas y reporte visual de drift",
          prompt: "Crea un módulo de monitoreo MLOps en Python que compare distribuciones de entrenamiento vs. producción para variables numéricas y categóricas usando PSI (Population Stability Index), divergencia Jensen-Shannon y prueba de dos muestras Kolmogorov-Smirnov exacta, generando alertas semafóricas y reporte HTML/CSV."
        },
        {
          id: "t-08-7",
          codigo: "T-08.7",
          titulo: "Diseño y análisis riguroso de experimentos A/B (frecuentista, secuencial y bayesiano)",
          subtipo: "Inferencia Causal & A/B Testing",
          descripcion: "Calcula tamaño muestral, potencia estadística (1-β), reducción de varianza CUPED, corrección por comparaciones múltiples y probabilidad bayesiana.",
          flujo: ["Cálculo de potencia y MDE", "Reducción de varianza CUPED", "Control de tasa FDR Benjamini", "Verificación Monte Carlo Type-I", "Informe ejecutivo"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Biblioteca de experimentación A/B verificada por Monte Carlo y reporte de decisión",
          prompt: "Implementa en Python un motor de análisis de experimentos A/B con cálculo de tamaño de muestra mínimo detectable (MDE), reducción de varianza pre-experimento mediante CUPED, detección de Sample Ratio Mismatch (SRM chi-cuadrado) y simulación Monte Carlo que demuestre control exacto del error Tipo I al 5 %."
        },
        {
          id: "t-08-8",
          codigo: "T-08.8",
          titulo: "Experimentación interactiva acelerada en Google Colab MCP (Google AI Ultra 20x)",
          subtipo: "Colab MCP GPU / TPU",
          descripcion: "Enruta cargas exploratorias hacia los runtimes GPU L4/A100 de Colab incluidos en tu suscripción Google AI Ultra 20x con conmutación limpia a Modal/Cloud Run.",
          flujo: ["Selector de carril colab_mcp", "Ejecución aislada con semilla", "Captura de métricas numéricas", "Conmutación resiliente si ocupado", "Verificación G2"],
          modo: "ejecutar",
          carril: "colab_mcp",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Resultados numéricos reproducibles del experimento científico",
          prompt: "Ejecuta en Python una simulación Monte Carlo vectorizada de 250,000 trayectorias de difusión con saltos de Merton para valuar opciones asiáticas y de barrera knock-out, reportando estimador puntual, error estándar, reducción de varianza con variables antitéticas y tiempo total de cómputo."
        }
      ]
    },

    {
      id: "cat-09-e2b-firecracker",
      numero: "09",
      icono: "terminal",
      titulo: "MicroVMs Firecracker (<150 ms) y Escritorio Linux GUI (E2B Sandbox & Desktop)",
      resumen: "Ejecución aislada por virtualización KVM Firecracker con arranque en menos de 150 ms sin red (allow_internet_access=False) y automatización visual de aplicaciones gráficas X11 Linux con capturas PNG reales 1280×720.",
      carrilIdeal: "E2B Firecracker MicroVM (<150 ms)",
      perfilIdeal: "P0 · Zero-Bloat",
      compuertas: "G0 (0 PII) · Guarda $90/$100 E2B · allow_internet_access=False · sb.kill()",
      modelosDestacados: "GPT-6.2 Sol Ultrafast · Claude Sonnet 5.6 · Grok 4.7 · Gemini 4 Neon",
      explicacion: "Cuando necesitas validar un algoritmo al instante sin esperar el arranque de un job pesado, o renderizar y fotografiar una aplicación de escritorio Linux real en X11, el carril e2b_sandbox levanta una MicroVM Firecracker limpia, bloquea la salida a internet, recoge stdout/PNG y destruye la VM en el bloque finally.",
      tareas: [
        {
          id: "t-09-1",
          codigo: "T-09.1",
          titulo: "Ejecución algorítmica ultrarrápida (<150 ms cold-start) en MicroVM Firecracker sin red",
          subtipo: "E2B Firecracker Python",
          descripcion: "Corre scripts matemáticos, criptográficos o de estructuras de datos en una MicroVM dedicada con kernel aislado y destrucción inmediata.",
          flujo: ["G0 · Sin PII", "Arranque MicroVM <150 ms", "allow_internet_access=False", "Captura stdout/stderr + kill()", "Auditoría de salida"],
          modo: "ejecutar",
          carril: "e2b_sandbox",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Salida exacta verificada desde MicroVM Firecracker efímera",
          prompt: "Escribe y ejecuta en Python un benchmark comparativo de estructuras de índices espaciales (KD-Tree vs. Ball-Tree vs. búsqueda exhaustiva) sobre 25,000 puntos en 8 dimensiones, verificando que los k=10 vecinos más cercanos coincidan al 100 % con la búsqueda exacta e imprimiendo tiempos p50 y p99."
        },
        {
          id: "t-09-2",
          codigo: "T-09.2",
          titulo: "Perfilado aislado de memoria RAM (tracemalloc) y complejidad asintótica empírica",
          subtipo: "Benchmarking & Memoria",
          descripcion: "Mide consumo pico exacto de bytes en heap y factor de crecimiento temporal O(N), O(N log N) u O(N^2) en un entorno Linux sin ruido del host.",
          flujo: ["Instrumentación tracemalloc", "Ejecución en E2B MicroVM", "Ajuste empírico de complejidad", "Tabla de escalabilidad", "Verificación G2"],
          modo: "ejecutar",
          carril: "e2b_sandbox",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Informe cuantitativo de latencia y pico de RAM por tamaño de entrada N",
          prompt: "Ejecuta en el sandbox aislado una comparativa empírica usando tracemalloc y perf_counter entre procesamiento de registros con diccionarios estándar, namedtuple, dataclass(slots=True) y generadores en streaming para N = 10,000, 100,000 y 500,000 elementos, reportando MiB pico y microsegundos por operación."
        },
        {
          id: "t-09-3",
          codigo: "T-09.3",
          titulo: "Pruebas de fuzzing y parsing defensivo sobre formatos binarios o archivos hostiles",
          subtipo: "Aislamiento por Hardware KVM",
          descripcion: "Somete parsers ZIP, JSON, XML o protocolos binarios a miles de mutaciones malformadas (zip-bombs, recursión profunda, UTF-8 inválido) dentro de KVM.",
          flujo: ["Generador de mutaciones hostiles", "Ejecución confinada Firecracker", "Control de memoria y tiempo", "0 crashes no controlados", "Reporte de robustez"],
          modo: "ejecutar",
          carril: "e2b_sandbox",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Parser endurecido + evidencia de resistencia ante 5,000 entradas mutadas",
          prompt: "Implementa un validador defensivo de paquetes binarios TLV (Type-Length-Value) anidados y ejecuta dentro del sandbox aislado una campaña de fuzzing de 5,000 tramas truncadas, longitudes corruptas y anidamiento extremo, demostrando cero excepciones no controladas y consumo acotado de memoria."
        },
        {
          id: "t-09-4",
          codigo: "T-09.4",
          titulo: "Prototipado y validación de aplicaciones gráficas Linux X11 con captura PNG 1280×720",
          subtipo: "E2B Desktop Linux GUI",
          descripcion: "Diseña aplicaciones de escritorio Linux (Tkinter / Cairo / X11) verificables mediante renderizado gráfico real en pantalla virtual 1280×720.",
          flujo: ["Diseño UI escritorio Linux", "Modo headless / X11 1280x720", "Exportación de captura PNG", "Pruebas de lógica desacoplada", "Revisión visual/código"],
          modo: "texto",
          carril: "e2b_sandbox",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Aplicación GUI Linux modular con controlador testeable y renderizado PNG",
          prompt: "Desarrolla una aplicación científica en Python con arquitectura MVC limpia (controlador 100 % verificable sin pantalla + suite test_filtros.py con unittest + interfaz gráfica Tkinter / renderizador PNG de respaldo) para diseñar filtros digitales FIR/IIR, mostrando diagrama de respuesta en frecuencia, polos/ceros y exportación de coeficientes en CSV."
        },
        {
          id: "t-09-5",
          codigo: "T-09.5",
          titulo: "Simulación de topologías multi-proceso POSIX, pipes, sockets UNIX y señales",
          subtipo: "Sistemas Operativos Linux",
          descripcion: "Prueba supervisores de procesos, workers con backpressure sobre sockets UNIX y apagado elegante SIGTERM dentro de un kernel Linux real.",
          flujo: ["Orquestador multi-proceso Linux", "Ejecución real en MicroVM E2B", "Inyección de fallos en workers", "Verificación 0 procesos huérfanos", "Reporte"],
          modo: "ejecutar",
          carril: "e2b_sandbox",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Supervisor multi-proceso verificado en Linux real con métricas de throughput",
          prompt: "Escribe y ejecuta en el sandbox Linux un supervisor maestro-trabajadores en Python que coordine 4 procesos hijos por colas acotadas con backpressure, detecte caída súbita de un trabajador para reencolar su tarea sin pérdida y realice apagado limpio garantizando cero procesos huérfanos."
        },
        {
          id: "t-09-6",
          codigo: "T-09.6",
          titulo: "Verificación criptográfica y pruebas de protocolos de seguridad sin dependencias externas",
          subtipo: "Criptografía Aplicada",
          descripcion: "Valida árboles de Merkle, firmas HMAC, derivación HKDF/PBKDF2, tokens firmados y pruebas de integridad contra vectores oficiales RFC.",
          flujo: ["Vectores oficiales RFC", "Ejecución rápida en Firecracker", "Comparación bit-a-bit", "Inspección G2-Sec", "Entrega verificada"],
          modo: "ejecutar",
          carril: "e2b_sandbox",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Implementación verificada contra vectores RFC y pruebas de detección de manipulación",
          prompt: "Implementa y ejecuta en Python un árbol de Merkle auditable con pruebas de inclusión O(log N) y prevención de ataque de segunda preimagen (prefijos 0x00 para hojas y 0x01 para nodos internos según RFC 6962), validando 1,000 pruebas de inclusión positivas y detección del 100 % de hojas adulteradas."
        },
        {
          id: "t-09-7",
          codigo: "T-09.7",
          titulo: "Laboratorio de algoritmos de grafos, flujo máximo, caminos mínimos y particionamiento",
          subtipo: "Algoritmos & Grafos",
          descripcion: "Ejecuta y contrasta Dinic, Dijkstra, A*, Tarjan SCC y emparejamiento bipartito Hopcroft-Karp sobre grafos de decenas de miles de aristas.",
          flujo: ["Generador de grafos aleatorios/duros", "Ejecución en MicroVM E2B", "Teorema Max-Flow = Min-Cut", "Tiempos y exactitud", "Salida certificada"],
          modo: "ejecutar",
          carril: "e2b_sandbox",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Verificación experimental del teorema Max-Flow Min-Cut y métricas de velocidad",
          prompt: "Implementa y ejecuta en Python el algoritmo de Dinic para flujo máximo en redes de telecomunicaciones de 500 nodos y 4,000 enlaces con capacidades heterogéneas, verificando matemáticamente en 50 redes distintas que el valor del flujo máximo iguala exactamente la capacidad del corte mínimo (Max-Flow Min-Cut)."
        },
        {
          id: "t-09-8",
          codigo: "T-09.8",
          titulo: "Validación cruzada políglota (Python + Node.js + Bash) en entorno Linux efímero",
          subtipo: "Interoperabilidad Políglota",
          descripcion: "Comprueba que un formato de serialización, firma canónica JSON o protocolo funcione de forma idéntica entre implementaciones de distintos lenguajes.",
          flujo: ["Especificación canónica", "Ejecución cruzada en Linux", "Comparación SHA-256 de salidas", "G2-Test paridad 100 %", "Artefactos multi-lenguaje"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Implementaciones Python y TypeScript/Node con paridad binaria verificada",
          prompt: "Implementa la canonicalización determinista de JSON (estilo RFC 8785 JCS) y firma HMAC-SHA256 tanto en Python como en TypeScript/Node.js, y crea una suite de pruebas cruzada que verifique que ambas implementaciones producen exactamente el mismo hash hexadecimal sobre 30 casos borde Unicode y numéricos."
        }
      ]
    },

    {
      id: "cat-10-office-ocr",
      numero: "10",
      icono: "file",
      titulo: "Reportería Ejecutiva Office / PDF, Mistral OCR 4.1 y Auditoría Documental",
      resumen: "Generación programática de libros Excel (.xlsx con 0 errores de fórmula), informes PDF, Word (.docx), PowerPoint (.pptx), OCR matemático/tabular con Mistral OCR 4.1 y citas exactas sobre PDFs.",
      carrilIdeal: "Cloud Run Jobs (or27-polyglot-runner)",
      perfilIdeal: "P0 (Generación) / P1 (Mistral OCR 4.1)",
      compuertas: "G2-Office (.xlsx 0 #REF!, .pdf, .docx, .pptx, .csv, .zip) + SHA-256",
      modelosDestacados: "Claude Opus/Sonnet 5.6 (128k out + Citations) · Mistral Large 4 / OCR 4.1 · GPT-6.2 Sol",
      explicacion: "OR27 no entrega texto plano disfrazado: genera binarios reales dentro de Cloud Run y los somete a inspectores físicos en G2 (abre cada hoja .xlsx verificando que existan fórmulas reales y 0 errores #REF!/#DIV/0!/#VALUE!/#NAME?, cuenta páginas legibles en PDF, diapositivas en .pptx, párrafos en .docx y validez estructural en .zip).",
      tareas: [
        {
          id: "t-10-1",
          codigo: "T-10.1",
          titulo: "Libro financiero Excel (.xlsx) multi-hoja con fórmulas dinámicas y 0 errores auditados",
          subtipo: "Excel .xlsx Verificado G2",
          descripcion: "Construye modelos presupuestales, estados proforma, amortizaciones y KPIs con formato corporativo, fórmulas Excel vivas y validación G2-Office.",
          flujo: ["Script openpyxl en Cloud Run", "Fórmulas SUM/IF/INDEX/IRR", "Inspector G2 (.xlsx 0 errores)", "Sello SHA-256", "Descarga + Bóveda Drive"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Archivo binario .xlsx multi-hoja auditado sin un solo error de fórmula",
          prompt: "Genera un libro Excel profesional presupuesto_corporativo_2027.xlsx con 4 hojas vinculadas por fórmulas dinámicas (Supuestos, Ingresos por Línea, OPEX/CAPEX y Flujo de Caja Mensual + Resumen Anual), formato numérico contable, encabezados estilizados y análisis de escenarios Base, Optimista y Conservador."
        },
        {
          id: "t-10-2",
          codigo: "T-10.2",
          titulo: "Informe ejecutivo PDF maquetado con tablas, portada, KPIs y gráficos vectoriales",
          subtipo: "PDF Ejecutivo + Gráficas",
          descripcion: "Produce reportes listos para dirección o auditoría con tipografía limpia, paginación numerada, tablas estilizadas y gráficas generadas con datos reales.",
          flujo: ["Cálculo de datos y gráficas", "Maquetación PDF en runner", "Inspector G2-PDF (>0 págs texto)", "Revisión cruzada P0", "Descarga verificada"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Documento PDF multi-página verificado por el inspector binario G2",
          prompt: "Genera un informe ejecutivo en PDF (reporte_arquitectura_ia.pdf) de al menos 4 páginas sobre estrategia Enterprise GenAI FinOps y seguridad Zero-Trust, incluyendo portada ejecutiva, tabla comparativa de controles OWASP LLM Top 10, dos gráficas embebidas de eficiencia de costos/latencia y plan de adopción por trimestres."
        },
        {
          id: "t-10-3",
          codigo: "T-10.3",
          titulo: "Documento corporativo, contrato o manual operativo estructurado en Word (.docx)",
          subtipo: "Word .docx Profesional",
          descripcion: "Crea políticas ISO/SOC2, contratos de nivel de servicio (SLA), RFCs técnicos y manuales con jerarquía de títulos, tablas de control y anexos.",
          flujo: ["Redacción extensa 128k out", "Compilación python-docx", "Inspector XML .docx en G2", "Revisión de coherencia P0", "Entrega .docx"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Documento Word .docx editable con estilos jerárquicos y tablas formales",
          prompt: "Elabora en formato Word (politica_gobierno_ia_zero_trust.docx) un manual corporativo completo de Gobierno de Inteligencia Artificial Generativa: alcance, clasificación de datos y PII, arquitectura de sandboxes sin credenciales, gestión de Virtual API Keys, respuesta a incidentes de prompt injection y matriz RACI en tablas."
        },
        {
          id: "t-10-4",
          codigo: "T-10.4",
          titulo: "Presentación ejecutiva de consejo o arquitectura en PowerPoint (.pptx)",
          subtipo: "PowerPoint .pptx Ejecutivo",
          descripcion: "Diseña mazos de diapositivas panorámicas 16:9 con jerarquía visual clara, tarjetas de métricas, comparativas arquitectónicas y notas del orador.",
          flujo: ["Guion ejecutivo slide-by-slide", "Generación python-pptx 16:9", "Inspector G2 (.pptx válido)", "Revisor independiente P0", "Descarga .pptx"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Presentación PowerPoint .pptx panorámica verificada con notas del presentador",
          prompt: "Crea una presentación ejecutiva en PowerPoint (estrategia_migracion_cloud_ia.pptx) de 10 diapositivas panorámicas 16:9 para comité directivo: diagnóstico actual, arquitectura objetivo multi-modelo con compuertas G0-G2, modelo financiero FinOps FOCUS, mitigación de riesgos de seguridad, cronograma en 3 olas y KPIs de éxito."
        },
        {
          id: "t-10-5",
          codigo: "T-10.5",
          titulo: "OCR de alta precisión sobre PDFs escaneados, tablas densas y ecuaciones (Mistral OCR 4.1)",
          subtipo: "P1 · Mistral OCR 4.1",
          descripcion: "Digitaliza estados de cuenta escaneados, facturas complejas o artículos con fórmulas LaTeX cuando los extractores PDF convencionales fallan.",
          flujo: ["Adjuntar PDF escaneado/imagen", "G0 · DLP + sobre Nonce", "Mistral OCR 4.1 / MarkItDown", "Estructuración a Excel/CSV/MD", "Validación G2"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          adjunto_sugerido: "Adjunta el PDF escaneado o imagen de tabla densa en el componedor",
          entregables: "Transcripción Markdown/LaTeX fiel + tablas reconstruidas en .xlsx y .csv",
          prompt: "Extrae con máxima fidelidad todo el texto, tablas numéricas y fórmulas del documento PDF adjunto; verifica que las sumas de filas y columnas cuadren matemáticamente y entrega tanto la versión Markdown estructurada como un libro Excel .xlsx con las tablas limpias."
        },
        {
          id: "t-10-6",
          codigo: "T-10.6",
          titulo: "Auditoría forense de contratos y expedientes PDF con citas exactas por página/carácter",
          subtipo: "Auditoría Documental + Citas",
          descripcion: "Analiza pliegos de licitación, contratos o normativas extensas anclando cada hallazgo o riesgo a su página y cita textual verificable.",
          flujo: ["Ingesta de expediente PDF/DOCX", "Ventana larga 1M tokens", "Anclaje textual página/cláusula", "Matriz de riesgos en .xlsx/.pdf", "Revisor P0 anti-alucinación"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: true,
          adjunto_sugerido: "Adjunta uno o varios PDFs / contratos para auditar",
          entregables: "Dictamen de hallazgos con citas textuales exactas y matriz de riesgos en Excel",
          prompt: "Realiza una auditoría exhaustiva de los documentos adjuntos identificando obligaciones financieras, penalizaciones, cláusulas de rescisión, riesgos de propiedad intelectual y contradicciones internas; cita textualmente página y sección exacta para cada hallazgo y exporta la matriz de control en Excel (.xlsx) y resumen PDF."
        },
        {
          id: "t-10-7",
          codigo: "T-10.7",
          titulo: "Consolidación y limpieza de múltiples archivos CSV / Excel heterogéneos con auditoría",
          subtipo: "ETL Documental + Calidad Datos",
          descripcion: "Cruza archivos adjuntos con codificaciones mixtas, fechas dispares y duplicados difusos, entregando base limpia (.sqlite + .xlsx + reporte de rechazos).",
          flujo: ["Lectura streaming adjuntos", "Normalización Unicode y fechas", "Conciliación de cifras control", "Inspectores G2 (.csv/.xlsx/.sqlite)", "Entrega certificada"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          adjunto_sugerido: "Adjunta tus archivos .csv o .xlsx a conciliar (o prueba con datos generados)",
          entregables: "Dataset maestro limpio (.csv y .sqlite), libro de conciliación .xlsx y bitácora de anomalías",
          prompt: "Construye y ejecuta un pipeline ETL auditable en Python que concilie extractos bancarios contra registros contables internos (incluyendo diferencias por comisiones, fechas valor T+1/T+2 y referencias parciales), generando base SQLite consultable, reporte Excel .xlsx de partidas conciliadas vs. pendientes y pruebas unitarias."
        },
        {
          id: "t-10-8",
          codigo: "T-10.8",
          titulo: "Paquete ejecutivo integral multi-formato (.xlsx + .pdf + .pptx + .zip firmado)",
          subtipo: "Kit Ejecutivo Completo",
          descripcion: "Genera en una sola corrida coherente el modelo numérico en Excel, el documento extenso en PDF y la presentación de síntesis en PowerPoint.",
          flujo: ["Fuente única de verdad en Python", "Render simultáneo .xlsx/.pdf/.pptx", "Empaquetado .zip sin corrupción", "Inspectores G2 en los 4 formatos", "Bóveda Drive 30 TB"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Libro .xlsx, informe .pdf, presentación .pptx y paquete .zip con cifras 100 % consistentes",
          prompt: "Prepara un paquete ejecutivo completo y numéricamente consistente para el caso de negocio de automatización de atención al cliente con IA: genera desde la misma fuente de datos en Python (1) modelo_roi.xlsx con VAN/TIR a 36 meses, (2) caso_negocio.pdf detallado y (3) presentacion_comite.pptx de 7 láminas."
        }
      ]
    },

    {
      id: "cat-11-multimedia-h3",
      numero: "11",
      icono: "image",
      titulo: "Estudio Audiovisual Generativo 2K: Video con Sonido, Voz HD y Música (MiniMax-H3)",
      resumen: "Producción audiovisual determinista (storyboard.json → mmx MiniMax-H3 Video 2K + Speech 2.8 HD + Music 3.0 → montaje FFmpeg en Cloud Run → inspección ffprobe G2-Media) cubierta por tu suscripción Explore.",
      carrilIdeal: "Estudio MiniMax-H3 + Cloud Run FFmpeg",
      perfilIdeal: "P0 (skill or27-media-studio)",
      compuertas: "Guarda FinOps mmx quota (>=20%) · FFmpeg · G2-Media (ffprobe resolución/audio)",
      modelosDestacados: "MiniMax-H3 / Hailuo-02 · Speech 2.8 HD · Music 3.0 · MiniMax-M4",
      explicacion: "Para evitar que un agente agote tu cuota semanal generando clips al azar, OR27 usa el flujo determinista de or27-media-studio: verifica primero el saldo semanal con mmx quota show, estructura un storyboard.json preciso, sintetiza video 2K, locución y música, los ensambla con FFmpeg y valida pistas de video/audio reales con ffprobe.",
      tareas: [
        {
          id: "t-11-1",
          codigo: "T-11.1",
          titulo: "Producción Text-to-Video 2K cinematográfica con audio estéreo nativo (MiniMax-H3)",
          subtipo: "Video 2K + Audio Estéreo",
          descripcion: "Genera secuencias de video en alta definición 2K con movimiento de cámara controlado, iluminación cinematográfica y paisaje sonoro integrado.",
          flujo: ["Guarda FinOps mmx >= 20%", "Diseño storyboard.json", "Síntesis MiniMax-H3 2K", "Inspección ffprobe G2-Media", "MP4 listo para descarga"],
          modo: "multimedia",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Archivo de video .mp4 2K verificado con ffprobe y storyboard.json reproducible",
          prompt: "Produce un video cinematográfico en 2K de una toma aérea suave al amanecer sobre un viaducto ferroviario moderno cruzando un valle con niebla ligera en la sierra mexicana, luz dorada rasante, movimiento de cámara travelling frontal estable y sonido ambiental realista."
        },
        {
          id: "t-11-2",
          codigo: "T-11.2",
          titulo: "Animación Image-to-Video dando vida y movimiento de cámara a una fotografía adjunta",
          subtipo: "Foto Adjunta → Video 2K",
          descripcion: "Toma una ilustración, render arquitectónico o fotografía que adjuntes y anima luces, agua, atmósfera y desplazamiento suave de cámara.",
          flujo: ["Adjuntar imagen base PNG/JPG", "Anclaje de primer fotograma", "Render Image-to-Video H3", "Validación binaria MP4 G2", "Entrega firmada SHA-256"],
          modo: "multimedia",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          adjunto_sugerido: "Adjunta la fotografía o ilustración base que deseas animar",
          entregables: "Video .mp4 animado fielmente a partir de tu imagen adjunta",
          prompt: "Anima la imagen adjunta conservando intactos la composición y los rasgos del sujeto principal, añadiendo movimiento cinematográfico lento de acercamiento (dolly-in), iluminación natural viva y profundidad atmosférica sutil."
        },
        {
          id: "t-11-3",
          codigo: "T-11.3",
          titulo: "Cápsula audiovisual completa: Video 2K + Locución Speech 2.8 HD + Música 3.0",
          subtipo: "Montaje Integral FFmpeg",
          descripcion: "Combina escenas visuales, narración profesional en español con dicción natural y música original mezclada con ducking automático en FFmpeg.",
          flujo: ["Guion escena-voz-música", "Render H3 + Speech 2.8 + Music 3.0", "Mezcla y normalización FFmpeg", "G2-Media (video + pista audio)", "MP4 maestro + pistas sueltas"],
          modo: "multimedia",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Video final .mp4 ensamblado con locución y música, más archivos de audio individuales",
          prompt: "Produce una cápsula audiovisual ejecutiva de presentación tecnológica sobre cómo funciona una plataforma de IA con seguridad Zero-Trust: incluye escena visual limpia de centro de datos moderno en 2K, locución profesional en español neutro con Speech 2.8 HD y fondo musical electrónico minimalista con Music 3.0 ensamblados en MP4."
        },
        {
          id: "t-11-4",
          codigo: "T-11.4",
          titulo: "Secuencia narrativa multi-escena con consistencia visual de personaje (S2V-01)",
          subtipo: "Consistencia de Sujeto",
          descripcion: "Mantiene la identidad visual del protagonista a través de distintos planos (plano general, medio y detalle) ensamblados con transiciones limpias.",
          flujo: ["Referencia de sujeto --subject-ref", "Generación por escena del guion", "Concatenación FFmpeg Cloud Run", "Verificación duración/codecs G2", "Entrega MP4"],
          modo: "multimedia",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          adjunto_sugerido: "Opcional: adjunta imagen de referencia del personaje o producto",
          entregables: "Cortometraje multi-plano .mp4 y manifiesto storyboard.json",
          prompt: "Crea una secuencia audiovisual de 2 escenas conectadas protagonizada por una ingeniera aeroespacial en un hangar iluminado: escena 1 revisando hologramas de telemetría junto a un satélite y escena 2 observando el despegue nocturno desde la sala de control, manteniendo estética y vestuario consistentes."
        },
        {
          id: "t-11-5",
          codigo: "T-11.5",
          titulo: "Locución profesional HD para documentales, cursos y audiolibros (Speech 2.8 HD)",
          subtipo: "Síntesis de Voz Estudio HD",
          descripcion: "Genera narraciones largas con entonación expresiva, pausas respiratorias naturales, control de ritmo y normalización de sonoridad LUFS.",
          flujo: ["Guion fonético optimizado", "Síntesis MiniMax Speech 2.8 HD", "Normalización FFmpeg -16 LUFS", "Inspección de audio G2-Media", "Archivo MP3/WAV maestro"],
          modo: "multimedia",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Audio de locución masterizado y guion sincronizado",
          prompt: "Genera con Speech 2.8 HD una locución documental de tono cálido, claro y profesional en español latinoamericano (90 segundos) explicando la historia del cálculo simbólico desde Leibniz hasta los oráculos computacionales modernos, normalizada lista para publicación."
        },
        {
          id: "t-11-6",
          codigo: "T-11.6",
          titulo: "Composición musical original instrumental o ambiental libre de regalías (Music 3.0)",
          subtipo: "MiniMax Music 3.0",
          descripcion: "Compone pistas originales para intros de podcast, videojuegos 3D, presentaciones corporativas o concentración especificando tempo, instrumentos y estructura.",
          flujo: ["Estructura musical y tempo BPM", "Generación MiniMax Music 3.0", "Fade-in / Fade-out en FFmpeg", "Verificación de canales/duración", "Entrega MP3/WAV"],
          modo: "multimedia",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Pista musical estéreo masterizada y ficha técnica de producción",
          prompt: "Compón con MiniMax Music 3.0 una pieza instrumental original de estilo synthwave cinemático cálido a 98 BPM (piano eléctrico analógico, cuerdas suaves y percusión sutil) ideal como música de fondo para una demostración de arquitectura de software."
        },
        {
          id: "t-11-7",
          codigo: "T-11.7",
          titulo: "Demo visual animada para lanzamiento de producto o arquitectura técnica",
          subtipo: "Product Reveal Audiovisual",
          descripcion: "Presenta dispositivos, conceptos científicos o flujos industriales con iluminación de estudio, macro-fotografía virtual y diseño sonoro sincronizado.",
          flujo: ["Storyboard técnico por planos", "Render 2K + audio + voz", "Ensamblaje FFmpeg con títulos", "ffprobe G2-Media", "MP4 listo para presentación"],
          modo: "multimedia",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Spot de presentación .mp4 en alta definición con pista de audio estéreo",
          prompt: "Produce un spot audiovisual de presentación de producto en estética de estudio minimalista oscuro mostrando de cerca una oblea de silicio Wafer-Scale iluminada por trazos cobrizos de datos, acompañada de música ambiental tecnológica y locución breve sobre inferencia de ultra-baja latencia."
        },
        {
          id: "t-11-8",
          codigo: "T-11.8",
          titulo: "Diseño y validación de guion maestro storyboard.json reusable para series de videos",
          subtipo: "Arquitectura Audiovisual JSON",
          descripcion: "Construye plantillas storyboard.json parametrizadas (tiempos, planos, prompts visuales, locución y mezcla FFmpeg) para producción por lotes.",
          flujo: ["Skill or27-media-studio", "Esquema JSON validado", "Script validador de tiempos/LUFS", "G2-Test del esquema", "Plantilla lista para serie"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Generador Python de storyboards validados, esquema JSON y pruebas",
          prompt: "Siguiendo las convenciones de or27-media-studio, crea un generador y validador en Python de archivos storyboard.json para una serie de 5 micro-cápsulas educativas de ciberseguridad (45 segundos cada una), validando sincronía exacta entre duración de locución, clips de video 2K, ducking musical y comandos FFmpeg."
        }
      ]
    },

    {
      id: "cat-12-imagen-vertex",
      numero: "12",
      icono: "image",
      titulo: "Creación, Edición con Fotos Adjuntas y Revisión Visual (Vertex AI Imagen)",
      resumen: "Síntesis fotorrealista con Vertex AI Imagen 3/4, edición guiada por fotografías personales adjuntas con gemini-2.5-flash-image y auditoría visual independiente con gemini-3.1-pro-preview.",
      carrilIdeal: "Vertex AI Multimodal (us-central1)",
      perfilIdeal: "P0 · Zero-Bloat",
      compuertas: "G0 · Inspector PNG real · Revisor Visual Independiente Gemini Pro Vision",
      modelosDestacados: "Vertex AI Imagen 3/4 · gemini-2.5-flash-image · gemini-3.1-pro-preview · GPT-6.1 Terra",
      explicacion: "En modo Imagen, OR27 distingue automáticamente si estás creando desde cero (enruta a Imagen en Vertex AI) o si adjuntaste una o más fotos de referencia (enruta a gemini-2.5-flash-image para transformar la escena respetando el sujeto). Después, un revisor visual independiente inspecciona el PNG generado contra tus instrucciones.",
      tareas: [
        {
          id: "t-12-1",
          codigo: "T-12.1",
          titulo: "Fotografía e ilustración de alta resolución desde texto con Vertex AI Imagen",
          subtipo: "Text-to-Image Vertex AI",
          descripcion: "Genera paisajes, fotografía gastronómica/arquitectónica o arte editorial con control de lente, iluminación, paleta cromática y revisión visual.",
          flujo: ["Optimización visual sin PII", "Vertex AI Imagen (us-central1)", "Verificación cabecera/dimensiones PNG", "Auditoría Gemini Pro Vision", "Vista previa + Bóveda Drive"],
          modo: "imagen",
          carril: "auto",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Imagen PNG de alta resolución revisada por oráculo visual independiente",
          prompt: "Crea una fotografía arquitectónica editorial de una biblioteca contemporánea construida en madera laminada y piedra volcánica frente a un bosque nuboso, luz natural difusa entrando por tragaluces cenitales, reflejos suaves en piso pulido, lente gran angular 24 mm, sin texto ni marcas de agua."
        },
        {
          id: "t-12-2",
          codigo: "T-12.2",
          titulo: "Edición y transformación guiada por fotografías adjuntas (gemini-2.5-flash-image)",
          subtipo: "Edición Multimodal con Foto",
          descripcion: "Modifica iluminación, estación del año, fondo, vestuario o acabado material de una foto adjunta preservando la identidad y geometría del sujeto.",
          flujo: ["Adjuntar foto(s) PNG/JPG/WEBP", "Enrutamiento gemini-2.5-flash-image", "Edición fiel al sujeto original", "Comparación visual por revisor", "Entrega PNG"],
          modo: "imagen",
          carril: "auto",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          adjunto_sugerido: "Adjunta tu fotografía o boceto en el componedor antes de ejecutar",
          entregables: "Imagen PNG editada respetando el sujeto de referencia adjunto",
          prompt: "Tomando como referencia exacta el objeto o sujeto principal de la fotografía adjunta, colócalo sobre una mesa de estudio minimalista de nogal con iluminación lateral cálida de hora dorada y fondo desenfocado suave, manteniendo intactas sus proporciones y detalles."
        },
        {
          id: "t-12-3",
          codigo: "T-12.3",
          titulo: "Ilustración técnica, isométrica y conceptual para portadas e informes",
          subtipo: "Ilustración Editorial / Isométrica",
          descripcion: "Produce arte limpio en estilo isométrico 3D, grabado científico o acuarela arquitectónica ideal para acompañar presentaciones y artículos.",
          flujo: ["Dirección artística limpia", "Generación Vertex AI Imagen", "Chequeo de artefactos visuales", "Revisión independiente", "Descarga PNG"],
          modo: "imagen",
          carril: "auto",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Ilustración PNG limpia verificada sin texto deformado",
          prompt: "Genera una ilustración isométrica limpia y detallada de un ecosistema energético sostenible integrado (parque solar, turbinas marinas, subestación de almacenamiento en baterías y centro de cómputo verde conectado por líneas luminosas turquesa), paleta esmeralda, marfil y grafito sobre fondo claro, sin texto."
        },
        {
          id: "t-12-4",
          codigo: "T-12.4",
          titulo: "Visualización de diseño industrial, empaques y prototipos físicos de producto",
          subtipo: "Diseño Industrial & Packaging",
          descripcion: "Explora materiales (aluminio anodizado, cerámica mate, vidrio esmerilado) e iluminación de estudio antes de fabricar o modelar en CAD.",
          flujo: ["Especificación de materiales/lente", "Síntesis Vertex AI Imagen", "Auditoría de realismo y encuadre", "Iteración multi-turno en chat", "PNG final"],
          modo: "imagen",
          carril: "auto",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Render fotorrealista de producto en PNG listo para revisión de diseño",
          prompt: "Genera una fotografía de estudio macro de un dispositivo portátil de monitoreo ambiental fabricado en aluminio anodizado verde bosque mate y cristal curvo, descansando sobre roca basáltica húmeda con iluminación suave de caja de luz profesional, enfoque nítido, sin logotipos ni texto."
        },
        {
          id: "t-12-5",
          codigo: "T-12.5",
          titulo: "Conversión de boceto a mano alzada en render arquitectónico o ilustración terminada",
          subtipo: "Sketch-to-Render con Adjunto",
          descripcion: "Adjunta una foto de un dibujo en libreta o pizarrón y conviértelo en una visualización fotorrealista respetando trazos y proporciones.",
          flujo: ["Adjuntar foto del boceto", "Interpretación espacial Flash-Image", "Renderizado de materiales y luz", "Revisión visual comparativa", "PNG de alta fidelidad"],
          modo: "imagen",
          carril: "auto",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          adjunto_sugerido: "Adjunta la foto o captura de tu boceto a mano",
          entregables: "Render PNG terminado fiel a la geometría del boceto original",
          prompt: "Convierte el boceto adjunto en una visualización arquitectónica fotorrealista diurna respetando estrictamente la volumetría y perspectiva dibujadas, aplicando concreto aparente claro, celosías de madera cálida, vegetación nativa y cielo despejado."
        },
        {
          id: "t-12-6",
          codigo: "T-12.6",
          titulo: "Generación programática de diagramas vectoriales SVG y gráficos científicos exactos",
          subtipo: "SVG Vectorial Exacto (Python)",
          descripcion: "Cuando requieres texto nítido, cotas milimétricas y vectores editables (.svg), OR27 los programa matemáticamente en Python en vez de usar difusión raster.",
          flujo: ["Geometría vectorial exacta Python", "Tipografía y leyendas precisas", "Validación XML SVG bien formado", "Conversión adicional PNG/PDF", "Revisión P0"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Archivo vectorial .svg editable, versión .png/.pdf y script generador",
          prompt: "Genera mediante un script Python limpio un diagrama arquitectónico vectorial en formato .svg (editable y con tipografía exacta) que ilustre una arquitectura Zero-Trust de IA en Google Cloud con capas de Ingreso, Escudo DLP, Sandboxes Efímeros, Base Vectorial y Auditoría SHA-256, usando paleta corporativa esmeralda."
        },
        {
          id: "t-12-7",
          codigo: "T-12.7",
          titulo: "Inspección visual forense y extracción estructurada desde capturas UI o diagramas adjuntos",
          subtipo: "Visión Multimodal → Código/JSON",
          descripcion: "Analiza capturas de pantalla de interfaces, diagramas de red o pizarras fotografiadas para reconstruirlas en HTML/CSS, Terraform o tablas.",
          flujo: ["Adjuntar captura PNG/JPG", "Análisis multimodal alta resolución", "Traducción a código/esquema", "Verificación G2-UI / G2-Test", "Artefacto funcional"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          adjunto_sugerido: "Adjunta la captura de pantalla, mockup o foto de diagrama",
          entregables: "Implementación funcional HTML/CSS/JS o especificación técnica extraída de la imagen",
          prompt: "Inspecciona detalladamente la imagen o diagrama adjunto, extrae toda su estructura funcional, componentes y relaciones, y reconstrúyelo como una interfaz web HTML/CSS/JS interactiva y accesible (o especificación JSON/Mermaid verificada si es un diagrama de arquitectura)."
        },
        {
          id: "t-12-8",
          codigo: "T-12.8",
          titulo: "Iteración artística multi-turno conservando estilo y composición en el mismo workspace",
          subtipo: "Refinamiento Visual por Turnos",
          descripcion: "Genera una imagen base en el turno 1 y pide ajustes finos en el chat del workspace (cambiar hora del día, ángulo o paleta) conservando historial de versiones.",
          flujo: ["Turno 1: Imagen base Vertex AI", "Snapshot inmutable v1", "Turno 2+: Ajuste guiado", "Revisión visual por turno", "Comparación de versiones"],
          modo: "imagen",
          carril: "auto",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Serie versionada de imágenes PNG descargables por turno",
          prompt: "Crea una pintura digital estilo arte conceptual cinematográfico de un observatorio astronómico en la cima de un volcán nevado bajo un cielo estrellado nítido con la Vía Láctea reflejada en una laguna cratérica tranquila, tonos azul profundo y ámbar cálido en las cúpulas, sin texto."
        }
      ]
    },

    {
      id: "cat-13-audio-voz",
      numero: "13",
      icono: "audio",
      titulo: "Ingeniería de Audio Masivo (250 MiB / 4 h), Diarización y Voz <300 ms",
      resumen: "Medición acústica DSP en streaming (<2 MiB RAM), transcripción diarizada multi-hablante de hasta 4 horas con Deepgram Nova-3 ($200 gratis), respaldo Groq Whisper >200x, confinamiento PII y voz Aura-2 (<300 ms).",
      carrilIdeal: "Motor Audio DSP + Deepgram / Groq / Vertex GCP",
      perfilIdeal: "P0 (con enrutamiento automático PII)",
      compuertas: "Streaming <2 MiB RAM · Guarda $185/$200 Deepgram · Confinamiento PII Automático",
      modelosDestacados: "Deepgram Nova-3 & Aura-2 · Groq Whisper v3 Turbo · Gemini Audio · faster-whisper",
      explicacion: "OR27 procesa grabaciones largas sin cargar el archivo completo en memoria: primero mide en streaming duración, canales, pico dBFS, RMS y silencios; luego elige el motor óptimo (Deepgram Nova-3 para archivos grandes de hasta 250 MiB con etiquetas [Hablante N], Groq Whisper v3 Turbo como respaldo LPU gratuito, o confinamiento automático a GCP/local si G0 detecta PII).",
      tareas: [
        {
          id: "t-13-1",
          codigo: "T-13.1",
          titulo: "Transcripción diarizada multi-hablante ([Hablante N]) de juntas largas (hasta 4 h / 250 MiB)",
          subtipo: "Deepgram Nova-3 Diarization",
          descripcion: "Separa quién dijo qué con marcas de tiempo exactas en reuniones de consejo, entrevistas técnicas o clases extensas sin truncar grabaciones grandes.",
          flujo: ["Adjuntar WAV/MP3/M4A/FLAC", "DSP Streaming <2 MiB RAM", "Deepgram Nova-3 Diarización", "Síntesis de minutas y acuerdos", "Transcripción + Reporte"],
          modo: "audio",
          carril: "auto",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          adjunto_sugerido: "Adjunta un archivo de audio (.wav, .mp3, .m4a, .ogg, .flac hasta 250 MiB)",
          entregables: "Transcripción completa diarizada por hablante + minuta ejecutiva de acuerdos",
          prompt: "Transcribe la grabación adjunta identificando a cada participante con diarización y marcas de tiempo, y elabora una minuta ejecutiva estructurada con decisiones tomadas, compromisos asignados por responsable, riesgos mencionados y preguntas abiertas."
        },
        {
          id: "t-13-2",
          codigo: "T-13.2",
          titulo: "Diagnóstico acústico forense DSP (pico dBFS, sonoridad RMS, clipping y silencios)",
          subtipo: "Análisis Acústico DSP",
          descripcion: "Evalúa objetivamente la salud técnica de una grabación (saturación digital, ruido de fondo, porcentaje de silencio muerto, balance estéreo y tasa de muestreo).",
          flujo: ["Adjuntar grabación de audio", "Medición PCM por bloques", "Detección de clipping y silencios", "Transcripción + diagnóstico", "Recomendaciones de cadena DSP"],
          modo: "audio",
          carril: "auto",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          adjunto_sugerido: "Adjunta el archivo de audio a inspeccionar",
          entregables: "Ficha técnica acústica (dBFS, RMS, silencios, formato) y guía de masterización",
          prompt: "Realiza un diagnóstico técnico DSP completo del archivo de audio adjunto (nivel pico dBFS, energía RMS, relación voz/silencio, posibles cortes o saturación), transcribe su contenido íntegro y propón la cadena exacta de filtros FFmpeg para normalizarlo a estándar de podcast."
        },
        {
          id: "t-13-3",
          codigo: "T-13.3",
          titulo: "Transcripción confidencial con datos personales (PII) confinada a GCP / motor local",
          subtipo: "Audio Confidencial Zero-Trust",
          descripcion: "Cuando el prompt o contexto indica información médica, legal o personal sensible, G0 bloquea APIs externas y procesa el audio exclusivamente en entorno confinado.",
          flujo: ["G0 · Marca contiene_sensibles", "Bloqueo automático Deepgram/Groq", "Transcripción Vertex GCP / Local", "Redacción opcional de PII", "Entrega segura"],
          modo: "audio",
          carril: "auto",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          adjunto_sugerido: "Adjunta la grabación confidencial",
          entregables: "Transcripción procesada sin salir del perímetro autorizado y resumen redactado",
          prompt: "Procesa bajo estricto confinamiento de privacidad la grabación adjunta, genera su transcripción con marcas de tiempo y entrega un resumen ejecutivo anonimizando cualquier nombre propio, teléfono, correo o identificador sensible detectado."
        },
        {
          id: "t-13-4",
          codigo: "T-13.4",
          titulo: "Extracción de requisitos de software e historias de usuario desde grabación de discovery",
          subtipo: "Voz de Cliente → Backlog Técnico",
          descripcion: "Convierte una llamada grabada con usuarios o stakeholders en historias de usuario con criterios Gherkin, riesgos técnicos y trazabilidad al minuto exacto.",
          flujo: ["Transcripción con timestamps", "Extracción de requisitos y reglas", "Trazabilidad [mm:ss] por historia", "Revisión de consistencia", "Backlog listo para ejecutar"],
          modo: "audio",
          carril: "auto",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          adjunto_sugerido: "Adjunta el audio de la sesión de levantamiento de requerimientos",
          entregables: "Especificación funcional, historias Gherkin ancladas a marcas de tiempo y matriz de dudas",
          prompt: "Transcribe la sesión grabada adjunta y transforma todo lo discutido en una especificación de ingeniería trazable: requisitos funcionales, requisitos no funcionales (latencia, seguridad, volumen), historias de usuario con criterios Dado/Cuando/Entonces y el minuto exacto [mm:ss] donde se solicitó cada punto."
        },
        {
          id: "t-13-5",
          codigo: "T-13.5",
          titulo: "Auditoría de calidad de atención telefónica / soporte con rúbrica cuantitativa",
          subtipo: "QA Call-Center & Soporte",
          descripcion: "Mide tiempos de espera en silencio, cumplimiento de protocolo, empatía, resolución en primer contacto y objeciones sobre grabaciones reales.",
          flujo: ["Métricas DSP de silencios", "Diarización Agente vs. Cliente", "Evaluación por rúbrica objetiva", "Evidencia textual con timestamp", "Reporte QA"],
          modo: "audio",
          carril: "auto",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          adjunto_sugerido: "Adjunta la grabación de la llamada de soporte o ventas",
          entregables: "Tarjeta de calificación QA justificada con fragmentos exactos y métricas de silencio",
          prompt: "Analiza y transcribe la llamada adjunta separando intervenciones, evalúa la calidad de atención en una rúbrica del 1 al 5 (claridad técnica, tiempos de silencio, manejo de objeciones y cierre con siguientes pasos concretos) citando las marcas de tiempo exactas como evidencia."
        },
        {
          id: "t-13-6",
          codigo: "T-13.6",
          titulo: "Apuntes estructurados, glosario técnico y banco de reactivos desde clases o conferencias",
          subtipo: "Educación & Conferencias",
          descripcion: "Convierte conferencias de varias horas en apuntes capitulados por tema, fórmulas clave explicadas y cuestionario de autoevaluación con respuestas.",
          flujo: ["Transcripción larga Nova-3", "Segmentación temática por capítulos", "Síntesis didáctica + glosario", "Banco de preguntas verificadas", "Guía de estudio"],
          modo: "audio",
          carril: "auto",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          adjunto_sugerido: "Adjunta la grabación de la clase, seminario o conferencia",
          entregables: "Guía de estudio capitulada con marcas de tiempo, glosario y autoevaluación",
          prompt: "Transcribe la clase o conferencia adjunta, divídela en capítulos temáticos con sus marcas de tiempo de inicio, sintetiza los conceptos técnicos centrales con ejemplos claros, construye un glosario de términos clave y redacta 10 preguntas de evaluación con respuesta justificada."
        },
        {
          id: "t-13-7",
          codigo: "T-13.7",
          titulo: "Procesamiento programático de audio con FFmpeg y síntesis DSP en contenedor Python",
          subtipo: "DSP Programático + FFmpeg",
          descripcion: "Genera tonos de calibración, espectrogramas, filtros pasa-banda, detección VAD de actividad de voz o normalización EBU R128 mediante código reproducible.",
          flujo: ["Síntesis/procesamiento PCM + FFmpeg", "Ejecución en Cloud Run Job", "Inspección binaria WAV/MP3 G2", "Suite de pruebas espectrales FFT", "Artefactos descargables"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Herramienta DSP en Python, archivos de audio calibrados, espectrograma PNG y tests",
          prompt: "Desarrolla y ejecuta en Python + FFmpeg un analizador y limpiador acústico que genere señales de prueba con ruido blanco y zumbido de red de 60 Hz, aplique un filtro notch digital y normalización de sonoridad, verifique mediante FFT la atenuación superior a 35 dB en 60 Hz y exporte los WAV antes/después junto con su espectrograma PNG."
        },
        {
          id: "t-13-8",
          codigo: "T-13.8",
          titulo: "Guionización bilingüe y generación de respuestas de voz ultrarrápidas (Aura-2 <300 ms)",
          subtipo: "Asistentes de Voz & TTS",
          descripcion: "Diseña flujos conversacionales telefónicos/voz de baja latencia compatibles con los endpoints /api/deepgram/sintetizar (Aura-2 ES/EN) y /api/groq/transcribir.",
          flujo: ["Diseño de máquina de diálogo", "Reglas SSML/puntuación natural", "Pruebas de latencia y truncamiento", "Validación G2-Test", "Módulo listo para voz"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Motor de diálogo para agente de voz de baja latencia con pruebas unitarias",
          prompt: "Construye en Python un orquestador de turnos conversacionales para un asistente de voz de baja latencia (<300 ms TTS) con detección de barge-in (interrupción del usuario), segmentación inteligente por frases cortas para streaming TTS en español e inglés, redactado automático de PII en transcripciones y 15 pruebas unitarias."
        }
      ]
    },

    {
      id: "cat-14-investigacion-p1",
      numero: "14",
      icono: "search",
      titulo: "Investigación Científica, Web Agéntica, GitHub (zread) y Tiempo Real (Live X)",
      resumen: "Síntesis verificada sobre 8 bases científicas (PubMed, arXiv, OpenAlex, Semantic Scholar, CrossRef, EuropePMC, CORE), búsqueda web Tavily + Cohere Rerank 5.0 Pro, GitHub remoto sin clonar (zread), Context7, Live X (Grok 4.7) y AFP/AP (Mistral).",
      carrilIdeal: "Cloud Run Jobs + Perfil MCP P1",
      perfilIdeal: "P1 · Investigación Verificada",
      compuertas: "G0 (Sin PII) · Anti-SSRF · Cohere Rerank L3 · Sobre Nonce · Revisor P0",
      modelosDestacados: "Claude Opus 5.6 · GPT-6.3 Astra · Grok 4.7 (Live X) · GLM-5.4 (zread) · Mistral Large 4",
      explicacion: "El Perfil P1 convierte a OR27 en un analista de investigación auditable: selecciona automáticamente el conector adecuado (literatura científica con DOIs reales, repositorios públicos de GitHub vía Z.ai zread, documentación viva de SDKs vía Context7, prensa AFP/AP, pulso en vivo en X o búsqueda web Tavily reordenada semánticamente por Cohere Rerank 5.0 Pro).",
      tareas: [
        {
          id: "t-14-1",
          codigo: "T-14.1",
          titulo: "Revisión sistemática de literatura científica con DOIs y PMIDs verificados (8 MCPs)",
          subtipo: "PubMed · arXiv · OpenAlex · CrossRef",
          descripcion: "Busca artículos revisados por pares y preprints reales, verifica metadatos bibliográficos cruzados y prohíbe citas fabricadas.",
          flujo: ["P1 · 8 MCPs Científicos", "Verificación cruzada DOI/PMID", "Sobre Nonce anti-injection", "Tabla de evidencia CSV + PDF", "Revisor P0 anti-alucinación"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Estado del arte con bibliografía verificada (DOI/año/autores reales) y matriz CSV",
          prompt: "Realiza en Perfil P1 una revisión sistemática actualizada de literatura científica sobre técnicas de mitigación de alucinaciones y verificación formal en sistemas multiagente con LLMs; consulta arXiv, OpenAlex, Semantic Scholar y CrossRef, incluye únicamente artículos reales con su DOI o arXiv ID verificado y entrega informe estructurado más tabla CSV comparativa."
        },
        {
          id: "t-14-2",
          codigo: "T-14.2",
          titulo: "Inspección arquitectónica de repositorios públicos de GitHub sin clonarlos (Z.ai zread)",
          subtipo: "P1 · Z.ai zread GitHub MCP",
          descripcion: "Explora árbol de directorios, implementación interna, issues y patrones de diseño de proyectos open-source en GitHub sin gastar disco ni red en el runner.",
          flujo: ["P1 · Conector zread", "Lectura selectiva de árbol/archivos", "Síntesis de patrones e invariantes", "Prototipo verificable en Sandbox", "Revisión P0"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Mapa arquitectónico del repositorio analizado y ejemplo funcional verificado",
          prompt: "Utilizando el conector de lectura de repositorios en Perfil P1, analiza la arquitectura interna de FastAPI / Starlette para el manejo de dependencias, middlewares ASGI y ciclo de vida lifespan; documenta el flujo exacto de ejecución y construye una mini-implementación educativa en Python con pruebas unitarias."
        },
        {
          id: "t-14-3",
          codigo: "T-14.3",
          titulo: "Investigación web profunda con extracción limpia y Cohere Rerank 5.0 Pro (Tavily)",
          subtipo: "Tavily Search/Extract + Rerank L3",
          descripcion: "Recopila fuentes técnicas/regulatorias actuales en la web, reordena los fragmentos más relevantes con Cross-Encoder multilingüe y cita cada URL.",
          flujo: ["P1 · Tavily Search + anti-SSRF", "L3 · Cohere Rerank 5.0 Pro", "Encapsulado Nonce G0", "Síntesis comparativa citada", "Reporte Markdown/PDF"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Dossier de investigación con fuentes primarias trazables y matriz comparativa",
          prompt: "Investiga con fuentes web oficiales actualizadas en Perfil P1 el estándar FinOps FOCUS 1.1 / 1.2 para atribución de costos de cargas GenAI y GPU cloud: compara columnas obligatorias, métricas BilledCost vs. EffectiveCost, patrones de showback/chargeback y genera una guía práctica junto con un validador Python de esquemas FOCUS."
        },
        {
          id: "t-14-4",
          codigo: "T-14.4",
          titulo: "Generación de código con APIs recientes sin métodos deprecados usando Context7",
          subtipo: "P1 · Context7 Live SDK Docs",
          descripcion: "Consulta la documentación oficial vigente de frameworks que cambian rápido antes de escribir una sola línea de código.",
          flujo: ["P1 · Context7 documentación viva", "Extracción de firmas vigentes", "Implementación + pruebas en runner", "G2-Test ejecución real", "Revisor P0"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Código actualizado sin warnings de deprecación y suite de pruebas en verde",
          prompt: "Consulta con Context7 en P1 las prácticas vigentes de Pydantic v2 (ConfigDict, field_validator, model_validator, TypeAdapter y serialización discriminada por tagged unions) y construye un motor de validación de eventos financieros polimórficos con cero métodos deprecados de v1 y 20 pruebas unitarias."
        },
        {
          id: "t-14-5",
          codigo: "T-14.5",
          titulo: "Inteligencia en tiempo real de incidentes cloud, CVEs y lanzamientos en X (Grok 4.7)",
          subtipo: "P1 · xAI Grok 4.7 Live X",
          descripcion: "Capta señales tempranas de caídas de proveedores, avisos de seguridad 0-day publicados por investigadores y lanzamientos técnicos recién anunciados.",
          flujo: ["P1 · Grok 4.7 Live X + Web", "Contraste cruzado anti-rumor", "Sobre Nonce de datos externos", "Clasificación de impacto", "Boletín ejecutivo"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Reporte de inteligencia temprana separando hechos verificados vs. señales en observación",
          prompt: "Realiza en Perfil P1 un barrido de inteligencia técnica reciente sobre vulnerabilidades críticas en cadenas de suministro de paquetes Python/npm y servidores MCP para agentes de IA, distinguiendo avisos confirmados con CVE oficial frente a reportes preliminares y proponiendo controles concretos de mitigación."
        },
        {
          id: "t-14-6",
          codigo: "T-14.6",
          titulo: "Monitoreo regulatorio internacional y verificación periodística (Mistral + AFP/AP)",
          subtipo: "Regulación & Cables Verificados",
          descripcion: "Analiza marcos regulatorios (EU AI Act, NIST AI RMF, DORA, ISO 42001) respaldado por fuentes primarias e información periodística verificada.",
          flujo: ["P1 · Búsqueda verificada", "Mapeo artículo → control técnico", "Matriz de cumplimiento .xlsx", "G2-Office (0 errores)", "Dictamen P0"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          entregables: "Matriz de cumplimiento normativo en Excel (.xlsx) e informe ejecutivo",
          prompt: "Elabora un mapeo técnico verificable de los requisitos de sistemas de IA de alto riesgo y modelos de propósito general (EU AI Act y NIST AI RMF) hacia controles de ingeniería concretos (linaje de datos, evaluación pre-despliegue, supervisión humana HITL, bitácora inmutable y ciberseguridad), entregando matriz Excel .xlsx y guía."
        },
        {
          id: "t-14-7",
          codigo: "T-14.7",
          titulo: "Auditoría de veracidad bibliográfica y detección de referencias fabricadas en manuscritos",
          subtipo: "Auditoría Anti-Citas Falsas",
          descripcion: "Verifica cada referencia de una bibliografía o borrador contra CrossRef, OpenAlex y PubMed, señalando títulos inexistentes, años erróneos o autores trocados.",
          flujo: ["Extracción de referencias del texto", "P1 · CrossRef + OpenAlex + PubMed", "Clasificación Verificada/Discrepante", "Reporte CSV/PDF de auditoría", "Revisor P0"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          adjunto_sugerido: "Adjunta el borrador PDF/DOCX/MD/BibTeX cuya bibliografía quieres auditar",
          entregables: "Dictamen referencia-por-referencia con metadatos oficiales corregidos y BibTeX limpio",
          prompt: "Audita contra CrossRef, OpenAlex y arXiv en Perfil P1 una lista de 12 referencias fundamentales sobre arquitecturas Transformer, RAG híbrido, leyes de escalado y evaluación de agentes (como Attention Is All You Need, RAG de Lewis et al., Chinchilla y SWE-bench), entregando BibTeX 100 % verificado con DOIs/IDs exactos y tabla CSV."
        },
        {
          id: "t-14-8",
          codigo: "T-14.8",
          titulo: "Síntesis y cruce analítico sobre corpus masivos de hasta 1.05 millones de tokens",
          subtipo: "Contexto Ultra-Largo 1.05M",
          descripcion: "Explota las ventanas de 1M–1.05M tokens de Kimi K3.1 Pro (vía kimi acp), Claude 5.6, Gemini 4, Qwen 4 y Mistral 5 junto a la memoria híbrida + Cohere Rerank.",
          flujo: ["Carga multi-archivo streaming", "Ventana 1.05M + Rerank L3", "Mapa cruzado de contradicciones", "Entregable extenso hasta 128k-262k", "Revisión P0"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          adjunto_sugerido: "Adjunta colecciones grandes de código, logs o documentos",
          entregables: "Síntesis integral cruzada, índice maestro y tablas de trazabilidad",
          prompt: "Analiza de forma transversal todos los archivos adjuntos (o diseña un protocolo verificable con script Python de indexación por fragmentos, matriz de trazabilidad cruzada y detección de contradicciones terminológicas/numéricas entre documentos de un data-room técnico) entregando reporte consolidado y tabla CSV."
        }
      ]
    },

    {
      id: "cat-15-devsecops",
      numero: "15",
      icono: "shield",
      titulo: "Ciberseguridad DevSecOps, SAST OWASP, SCA OSV.dev y Cuádruple Revisión G2+",
      resumen: "Auditoría SAST de código fuente, detección de CVEs reales con puntaje CVSS v3.1 vía Google OSV.dev, defensa neuronal contra prompt injection (<35 ms en Groq) y Cuádruple Revisión Multi-Lab (Claude + Codex + Qwen + Grok).",
      carrilIdeal: "Cloud Run Jobs + Compuertas G2-Sec & G2+",
      perfilIdeal: "P0 / P1 (Google OSV.dev SCA)",
      compuertas: "G0 DLP + Prompt Guard 2 · G2-Sec (AST/XSS/OpenAPI/OSV.dev) · G2+ 4 Labs",
      modelosDestacados: "Claude UltraReview · Codex Review · Qwen Review · Grok Security Auditor",
      explicacion: "En tareas críticas de seguridad puedes activar la casilla «Compuerta G2+ Multi-Lab»: además del análisis estático AST, inspección OpenAPI y consulta en vivo de vulnerabilidades en Google OSV.dev, cuatro auditores independientes de laboratorios distintos revisan la entrega antes de aprobarla.",
      tareas: [
        {
          id: "t-15-1",
          codigo: "T-15.1",
          titulo: "Auditoría SAST profunda OWASP Top 10 y remediación verificada con pruebas de ataque",
          subtipo: "SAST + Parches + Exploit Tests",
          descripcion: "Detecta y corrige SQL Injection, XSS, SSRF, Path Traversal, deserialización insegura, timing attacks y secretos expuestos demostrando el bloqueo con tests.",
          flujo: ["Análisis AST y flujo de datos", "Pruebas negativas de ataque", "Remediación segura parametrizada", "G2-Sec + G2+ Cuádruple", "Dictamen OWASP"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: true,
          adjunto_sugerido: "Opcional: adjunta el archivo o carpeta de código a auditar",
          entregables: "Código endurecido, suite de pruebas anti-ataque (SSRF/SQLi/Traversal/XSS) y reporte SAST",
          prompt: "Construye un módulo de descarga de reportes e importación de archivos para una intranet empresarial y audítalo bajo G2+: incluye protección anti-SSRF con validación de IPs privadas/link-local/metadata cloud (169.254.169.254) tras resolución DNS, protección Path Traversal/Zip-Slip, consultas SQL parametrizadas y pruebas que intenten cada vector de ataque."
        },
        {
          id: "t-15-2",
          codigo: "T-15.2",
          titulo: "Auditoría SCA multi-ecosistema de dependencias y CVEs reales con Google OSV.dev",
          subtipo: "P1 · OSV.dev SCA + CVSS v3.1",
          descripcion: "Escanea requirements.txt, package-lock.json, pyproject.toml, go.mod o Cargo.lock contra api.osv.dev identificando CVEs activos y versión mínima segura.",
          flujo: ["Adjuntar lockfile o manifiesto", "P1 · Consulta batch OSV.dev", "Cálculo exacto CVSS v3.1", "Plan de actualización sin ruptura", "Reporte SBOM/SCA"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P1",
          auditoria_profunda: false,
          adjunto_sugerido: "Adjunta requirements.txt, package-lock.json, go.mod o Cargo.lock",
          entregables: "Reporte SCA de vulnerabilidades con severidad CVSS v3.1 y manifiesto actualizado",
          prompt: "Crea una herramienta en Python de análisis de composición de software (SCA) con calculadora exacta de puntaje base CVSS v3.1 (según la fórmula oficial FIRST.org para vectores CVSS:3.1/AV:.../AC:...), parser de requirements.txt y package.json, clasificación Critical/High/Medium/Low y batería completa de pruebas con vectores oficiales."
        },
        {
          id: "t-15-3",
          codigo: "T-15.3",
          titulo: "Cuádruple Revisión Adversarial Multi-Laboratorio (G2+: Claude + Codex + Qwen + Grok)",
          subtipo: "Compuerta G2+ Élite",
          descripcion: "Somete módulos críticos (autenticación, pagos, criptografía, aislamiento multi-tenant) al escrutinio cruzado de 4 motores de revisión independientes.",
          flujo: ["Implementación de alta criticidad", "Suite ciega or27_verificacion.py", "G2-Sec determinista", "G2+ (Claude+Codex+Qwen+Grok)", "Sello SHA-256"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: true,
          entregables: "Componente crítico aprobado por G2 y por la Cuádruple Auditoría Multi-Lab",
          prompt: "Implementa un broker de llaves de API virtuales (prefijo vk_, almacenamiento exclusivo por HMAC-SHA256 con pepper rotatorio, rotación dual con ventana de gracia sin caída, listas blancas de modelos permitidos y revocación instantánea) y somételo a Cuádruple Auditoría G2+ con suite exhaustiva de seguridad."
        },
        {
          id: "t-15-4",
          codigo: "T-15.4",
          titulo: "Evaluación Red-Team defensiva contra Prompt Injection indirecta (OWASP LLM01)",
          subtipo: "Seguridad Agéntica & Escudos LLM",
          descripcion: "Diseña y prueba defensas en capas (delimitadores con nonce aleatorio, separación instrucción/dato, redacción DLP y validación de herramientas salientes).",
          flujo: ["Corpus de inyecciones indirectas", "Escudo Nonce + clasificador", "RBAC agéntico sobre tool-calls", "Medición FPR y tasa de bloqueo", "Reporte OWASP LLM"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: true,
          entregables: "Firewall agéntico en Python, banco defensivo de pruebas y métricas de detección",
          prompt: "Desarrolla en Python un escudo defensivo para agentes LLM contra prompt injection indirecta en documentos y resultados web: incluye envoltorio con nonce criptográfico irrepetible, detector de intentos de cierre prematuro de etiqueta, bloqueo de exfiltración por Markdown/URLs con datos sensibles y 30 pruebas defensivas."
        },
        {
          id: "t-15-5",
          codigo: "T-15.5",
          titulo: "Motor DLP de detección, clasificación y tokenización reversible/irreversible de PII",
          subtipo: "Privacidad, GDPR / LFPDPPP & DLP",
          descripcion: "Identifica correos, teléfonos, tarjetas (con validación Luhn), RFC/CURP/SSN y llaves cloud/API para anonimizar logs y datasets antes de compartirlos.",
          flujo: ["Detectores + algoritmo de Luhn", "Pseudonimización HMAC consistente", "Cero falsos positivos en hashes Git", "Suite de precisión/recall", "Herramienta + reporte"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Motor DLP en Python sin falsos positivos sobre SHA-1/MD5 y suite de pruebas",
          prompt: "Construye un motor DLP en Python para anonimizar logs y datasets empresariales: detecta tarjetas bancarias validando dígito de Luhn, correos, teléfonos, RFC/CURP y tokens de APIs cloud evitando falsos positivos con hashes SHA-1/SHA-256 de Git, y reemplaza entidades por pseudónimos deterministas HMAC manteniendo integridad referencial."
        },
        {
          id: "t-15-6",
          codigo: "T-15.6",
          titulo: "Modelado de amenazas STRIDE + OWASP LLM Top 10 con controles verificables",
          subtipo: "Arquitectura de Seguridad",
          descripcion: "Produce matrices formales de amenazas para sistemas cloud/IA mapeando superficie de ataque, impacto, probabilidad residual y pruebas automatizadas.",
          flujo: ["Descomposición de fronteras de confianza", "Análisis STRIDE + OWASP LLM", "Controles preventivos y detectivos", "Exportación .xlsx + .pdf", "Revisión P0"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Documento de Threat Modeling en PDF y matriz ejecutable de controles en Excel .xlsx",
          prompt: "Elabora un Modelado de Amenazas completo (STRIDE + OWASP Top 10 + OWASP LLM Top 10) para una plataforma SaaS multi-tenant que procesa contratos PDF con agentes IA y bases vectoriales pgvector: entrega diagrama de fronteras de confianza, informe técnico en PDF y matriz de riesgos/controles en Excel .xlsx."
        },
        {
          id: "t-15-7",
          codigo: "T-15.7",
          titulo: "Hardening de contenedores Docker, políticas IAM de privilegio mínimo y VPC-SC",
          subtipo: "Seguridad Cloud & Contenedores",
          descripcion: "Audita y genera Dockerfiles sin root (UID 65534), imágenes fijadas por digest SHA-256, políticas IAM segregadas y perímetros VPC Service Controls.",
          flujo: ["Auditoría CIS Docker / GCP IAM", "Generación de políticas mínimas", "Validador automático en Python", "G2-Test sobre reglas malas/buenas", "Paquete IaC seguro"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Plantillas endurecidas + linter en Python que bloquea comodines IAM y contenedores root",
          prompt: "Construye un linter de seguridad DevSecOps en Python que audite Dockerfiles y manifiestos IAM/Cloud Run YAML detectando ejecución como root, imágenes con tag :latest sin digest @sha256, roles primitivos roles/owner o roles/editor, servicios públicos accidentales y variables de entorno con secretos en texto plano, con 25 pruebas."
        },
        {
          id: "t-15-8",
          codigo: "T-15.8",
          titulo: "Bitácora forense inmutable con encadenamiento hash SHA-256 y verificador de integridad",
          subtipo: "Auditoría Criptográfica Tamper-Evident",
          descripcion: "Diseña registros de auditoría donde cualquier borrado, reordenamiento o edición de un byte rompe matemáticamente la cadena criptográfica.",
          flujo: ["Cadena prev_hash -> entry_hash", "Persistencia append-only SQLite", "Verificador de cortes y adulteración", "G2+ Auditoría opcional", "Módulo certificado"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: true,
          entregables: "Motor de auditoría encadenada SHA-256, exportador de recibos firmados y tests forenses",
          prompt: "Implementa en Python + SQLite un sistema de bitácora forense tamper-evident con encadenamiento criptográfico SHA-256 por secuencia, sellos de cierre diario (checkpoints firmados) y un verificador que identifique el número exacto de fila alterada, eliminada o insertada fuera de orden."
        }
      ]
    },

    {
      id: "cat-16-cloud-finops-hitl",
      numero: "16",
      icono: "cloud",
      titulo: "Arquitectura GCP (P3), FinOps FOCUS, Triaje ASIC (~2,100 tok/s), Benchmarks y P2 HITL",
      resumen: "Inspección de solo lectura sobre GCP/BigQuery FOCUS (<=50 MiB en P3), inferencia síncrona Wafer-Scale Cerebras CS-3 (~2,100 tok/s) <-> Groq LPU, evaluación multi-modelo con Kaggle Benchmarks ($100/mes) y productividad P2 con pausa humana HITL.",
      carrilIdeal: "Plano de Control GCP + ASIC Dual + Cloud Run",
      perfilIdeal: "P3 (GCP Read-Only) / P2 (Ejecutivo HITL) / P0",
      compuertas: "maxBytes <= 50 MiB (P3) · Pausa esperando_aprobacion (P2) · Guarda 900k tok/día CS-3",
      modelosDestacados: "Cerebras CS-3 (~2,100 tok/s) · Groq LPU · Gemini 4 · Claude 5.6 · Kaggle Benchmarks",
      explicacion: "Esta categoría agrupa las capacidades de operación empresarial y gobierno diario de OR27: diagnóstico vivo de infraestructura GCP sin riesgo de mutación (P3), sub-tareas masivas de clasificación a más de 2,000 tokens/s, benchmarking objetivo entre modelos usando los $100/mes gratuitos de Kaggle AI Models y coordinación personal asistida (P2) con confirmación humana obligatoria.",
      tareas: [
        {
          id: "t-16-1",
          codigo: "T-16.1",
          titulo: "Diagnóstico FinOps FOCUS 1.1 y optimización de costos IA/Cloud en solo lectura (Perfil P3)",
          subtipo: "P3 · BigQuery FOCUS (<=50 MiB)",
          descripcion: "Analiza consumo por familia de modelos, rol agéntico, ahorro por suscripciones planas y deriva contable sin exceder jamás la capa gratuita de BigQuery.",
          flujo: ["P3 · SELECT-only <= 50 MiB", "Análisis unitario Costo/Tarea", "Simulación vs. Enforcement 80/100%", "Tablas CSV + recomendaciones", "Revisión P0"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P3",
          auditoria_profunda: false,
          entregables: "Motor/reporte FinOps FOCUS 1.1 con análisis de ahorro por caché, batch y suscripciones",
          prompt: "Construye en Python un simulador y analizador contable FinOps compatible con FOCUS 1.1 para una flota empresarial multi-LLM (suscripciones planas + Pay-as-You-Go + Prompt Caching 1h + Batch API -50 %), calculando BilledCost, EffectiveCost, ahorro neto, costo unitario por tarea aprobada y degradación automática al 80 % del presupuesto."
        },
        {
          id: "t-16-2",
          codigo: "T-16.2",
          titulo: "Diseño y validación de Infraestructura como Código (Terraform GCP + Cloud Run + IAM)",
          subtipo: "IaC Terraform & Arquitectura GCP",
          descripcion: "Genera módulos Terraform limpios para Cloud Run, Cloud SQL IAM Auth, Artifact Registry por digest, Secret Manager y presupuestos Cloud Billing.",
          flujo: ["Arquitectura Well-Architected GCP", "Módulos Terraform parametrizados", "Validador estático HCL/políticas", "G2-Sec 0 permisos excesivos", "Documentación + Diagrama"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P3",
          auditoria_profunda: false,
          entregables: "Módulos Terraform GCP listos para revisión, validador de seguridad en Python y guía",
          prompt: "Diseña los módulos Terraform completos para desplegar en Google Cloud una arquitectura agéntica Zero-Trust: Cloud Run privado (--no-allow-unauthenticated), Service Accounts segregadas por rol (orquestador, invocador IA y runner con 0 permisos IAM), Cloud SQL PostgreSQL con autenticación IAM, GCS con ciclo de vida y alertas de presupuesto."
        },
        {
          id: "t-16-3",
          codigo: "T-16.3",
          titulo: "Pipelines de triaje, ruteo semántico y extracción JSON ultrarrápida (~2,100 tok/s ASIC Dual)",
          subtipo: "Cerebras CS-3 <-> Groq LPU",
          descripcion: "Diseña clasificadores de intenciones, extractores de entidades y routers de baja latencia (<350 ms) con failover automático en 0 ms entre dos ASICs distintos.",
          flujo: ["Disciplina contexto <=20k chars", "Primario: Cerebras CS-3 (~2,100 t/s)", "Failover 0 ms: Groq LPU (~900 t/s)", "Bloqueo ante PII + Guarda diaria", "Suite de pruebas"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Arquitectura y motor en Python de arbitraje dual ASIC con esquemas JSON estrictos",
          prompt: "Implementa en Python un enrutador y clasificador de tickets/eventos de ultra-baja latencia con arbitraje dual entre dos proveedores síncronos, presupuesto de latencia p95 < 400 ms, degradación determinista por reglas locales ante PII o agotamiento de cuota diaria, validación estricta de JSON de salida y 20 pruebas unitarias."
        },
        {
          id: "t-16-4",
          codigo: "T-16.4",
          titulo: "Suite de evaluación comparativa multi-LLM con Kaggle Benchmarks (@kbench.task)",
          subtipo: "Kaggle Benchmarks ($100/mes gratis)",
          descripcion: "Crea tareas reproducibles @kbench.task con oráculos deterministas y métrica pass^k para comparar modelos frontera sin tocar tus créditos API comerciales.",
          flujo: ["Skill or27-kaggle-benchmarks", "Definición @kbench.task + oráculos", "Métrica pass@1 y pass^3 (consistencia)", "Validación local sin costo", "Paquete listo para evaluación"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Suite de evaluación multi-modelo con oráculos deterministas y cálculo pass^k",
          prompt: "Siguiendo las buenas prácticas de evaluación determinista y Kaggle Benchmarks (@kbench.task), construye en Python un arnés de evaluación para agentes de código y finanzas con 10 casos dorados verificables sin juez subjetivo, cálculo exacto de pass@k y pass^k (confiabilidad en k corridas consecutivas) y detector de regresiones para CI."
        },
        {
          id: "t-16-5",
          codigo: "T-16.5",
          titulo: "Procesamiento masivo asíncrono al -50 % de costo con OpenAI / Anthropic Batch APIs",
          subtipo: "Batch API (-50 %) + Bolsas $300/mes",
          descripcion: "Prepara lotes JSONL validados, estimadores previos de costo contra los topes protectores ($190/$200 OpenAI y $95/$100 Anthropic) y reconciliadores de respuestas.",
          flujo: ["Constructor JSONL custom_id único", "Estimador FinOps pre-vuelo", "Deduplicación y manejo de expirados", "G2-Test sobre lotes simulados", "Artefactos JSONL + script"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Empaquetador/reconciliador Batch JSONL con guardas presupuestales y pruebas",
          prompt: "Desarrolla en Python un gestor de trabajos por lotes JSONL compatible con Message Batches / Batch API (-50 % descuento): valida unicidad de custom_id, estima tokens y costo máximo antes de enviar bloqueando si supera el umbral preventivo mensual, particiona lotes grandes y reconcilia resultados parciales o fallidos."
        },
        {
          id: "t-16-6",
          codigo: "T-16.6",
          titulo: "Coordinación ejecutiva asistida de agendas, minutas y borradores con pausa HITL",
          subtipo: "Productividad Ejecutiva + HITL Obligatorio",
          descripcion: "Sintetiza agendas, prepara borradores de respuesta o propone bloques de reunión aplicando redacción DLP L1 y revisión humana explícita antes de cualquier envío externo.",
          flujo: ["Lectura local con redacción DLP L1", "Preparación de borrador/agenda", "Compuerta HITL esperando_aprobacion", "Aprobación o rechazo humano en UI", "Bitácora auditable"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Resumen ejecutivo de agenda/pendientes y borradores sujetos a aprobación humana",
          prompt: "Organiza un plan semanal ejecutivo de bloques de trabajo profundo, revisión de arquitectura y seguimiento de entregables críticos, preparando plantillas claras de comunicación de avance en Markdown y un validador Python con pruebas unittest que verifique ausencia de PII antes de cualquier envío externo."
        },
        {
          id: "t-16-7",
          codigo: "T-16.7",
          titulo: "Observabilidad OpenTelemetry GenAI, cálculo de SLOs/Error Budgets y análisis de trazas",
          subtipo: "SRE & OpenTelemetry GenAI",
          descripcion: "Instrumenta spans gen_ai.*, calcula latencias p50/p95/p99, presupuestos de error multi-ventana (burn-rate alerts) y correlación trace_id extremo a extremo.",
          flujo: ["Semántica OTel GenAI 1.28+", "Cálculo burn-rate rápido/lento", "Exportador JSON / Cloud Trace", "Pruebas con trazas sintéticas", "Reporte SRE"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Motor de telemetría OTel GenAI y evaluador de SLOs con alertas burn-rate",
          prompt: "Implementa en Python un analizador de trazas OpenTelemetry GenAI y calculador de SLOs estilo Google SRE Workbook: ingiere spans de planificación, llamadas a modelos y sandboxes, calcula disponibilidad, tasa de abstención honesta, latencia p50/p95 y alertas multi-ventana de consumo de Error Budget (burn-rate 1h/6h)."
        },
        {
          id: "t-16-8",
          codigo: "T-16.8",
          titulo: "Empaquetado certificado de entregables con manifiesto SHA-256 para Bóveda Drive 30 TB",
          subtipo: "Custodia & Cumplimiento",
          descripcion: "Genera paquetes de cierre de proyecto con manifiesto criptográfico de cada archivo, recibo de pruebas G2 superadas y metadatos listos para archivar en 1 clic.",
          flujo: ["Recolección de artefactos", "Manifiesto SHA-256 + linaje", "Empaquetado .zip determinista", "Verificación G2-ZIP", "Botón Guardar en Drive 30 TB"],
          modo: "texto",
          carril: "cloud_run_job",
          perfil_mcp: "P0",
          auditoria_profunda: false,
          entregables: "Paquete .zip determinista, manifiesto JSON/MD firmado con SHA-256 y verificador",
          prompt: "Construye una utilidad en Python para generar paquetes de cierre de auditoría reproducibles (reproducible builds): normaliza timestamps y permisos dentro del archivo .zip para que dos ejecuciones con el mismo contenido produzcan exactamente el mismo hash SHA-256, genera un manifiesto de custodia verificable e incluye pruebas."
        }
      ]
    }
  ],

  playbookArquitecturaAxionPhysicalAI: {
    version: "ADR-047 · OR27 v7.0",
    titulo: "Referencia Google Cloud AI Solutions Architect · Google Axion (Armv9) & Shift-Left Physical AI",
    regionActiva: "us-central1",
    carrilIntegrado: "axion_arm64",
    compuertaHardware: "G2-HardwareTwin (SimuladorSoCVirtualOR27 · CAN-FD ISO 11898-1 CRC-17/21 + CAN 2.0B CRC-15)",
    matrizDecisionGCP: [
      {
        familia: "Google Axion N4A (Arm Neoverse N3)",
        usoIdeal: "Microservicios cloud-native, APIs REST, PostgreSQL/Redis y runners batch costo-eficientes.",
        politicaOR27: "n4a-standard-2 Spot (-91 %, TTL <= 900 s, 0 IAM, destrucción garantizada)."
      },
      {
        familia: "Google Axion C4A (Arm Neoverse V2 · Armv9.0)",
        usoIdeal: "Compilación nativa C++/Rust/Go, Edge AI SIMD SVE2/NEON y verificación multi-arch linux/arm64.",
        politicaOR27: "c4a-highcpu-2 Spot (-91 %, TTL <= 900 s, 0 IAM) + auditoría estática AAPCS64."
      },
      {
        familia: "Google Axion C4A metal (96 vCPUs Bare-Metal)",
        usoIdeal: "Exclusivamente cargas enterprise que no admiten virtualización anidada (SoCs virtuales 2-4 GHz estilo Innexis ANA, hipervisores Type-1 y granjas Android Automotive OS).",
        politicaOR27: "Bloqueada por política FinOps en OR27 personal; sustituida a costo $0 por G2-HardwareTwin (VSI CAN-FD / Renode / QEMU)."
      }
    ]
  }
};
