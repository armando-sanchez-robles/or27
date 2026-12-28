"use strict";

const _HAS_DOM = typeof document !== "undefined" && typeof window !== "undefined";
const _NOOP_EL = new Proxy(
  {
    style: {},
    dataset: {},
    classList: {add() {}, remove() {}, toggle() {}},
    children: [],
    options: [],
    files: []
  },
  {
    get(target, prop) {
      if (prop in target) return target[prop];
      return () => _NOOP_EL;
    },
    set(target, prop, val) {
      target[prop] = val;
      return true;
    }
  }
);
const $ = id => (_HAS_DOM ? document.getElementById(id) : _NOOP_EL);
const node = (tag, css, value) => {
  const el = document.createElement(tag);
  if (css) el.className = css;
  if (value != null) el.textContent = value;
  return el;
};
function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const use = document.createElementNS(svg.namespaceURI, "use");
  use.setAttribute("href", "#i-" + name);
  svg.setAttribute("aria-hidden", "true");
  svg.append(use);
  return svg;
}
function label(id, text) {
  const el = $(id);
  if (el && el.textContent !== text) el.textContent = text;
}
function current(link, active) {
  if (!link) return;
  if (active) link.setAttribute("aria-current", "page");
  else link.removeAttribute("aria-current");
}

const tones = {
  completada: "ok", completado: "ok", correcto: "ok", APROBADO: "ok",
  pendiente: "wait", esperando_aprobacion: "wait", interrumpida: "wait", incierta: "wait", interrumpido: "wait", INCIERTO: "wait",
  error: "bad", rechazada: "bad", bloqueada: "bad", RECHAZADO: "bad", ejecutando: "live"
};
const stateNames = {
  pendiente: "En espera", esperando_aprobacion: "Esperando aprobación", ejecutando: "En curso", incierta: "Sin confirmar", interrumpida: "Interrumpida",
  completada: "Completada", bloqueada: "Bloqueada", rechazada: "Rechazada",
  completado: "Listo", correcto: "Correcto", interrumpido: "Interrumpido", error: "Error"
};
const roleNames = {
  plan: "Planificación", texto: "Texto", codigo: "Código", complejo: "Tarea compleja",
  revision: "Revisión", imagen: "Imagen", audio: "Audio", ejecucion: "Ejecución",
  pruebas: "Pruebas", verificacion: "Verificación G2", memoria: "Memoria"
};
const modeLabels = {
  auto: "Automático",
  texto: "Proyecto y Documentos",
  multimedia: "Estudio MiniMax-H3",
  ejecutar: "Sandbox Python",
  imagen: "Vertex AI Imagen",
  audio: "Audio DSP + Gemini"
};
const familyTitles = {
  gemini: "1 · Google Gemini 4 (AI Ultra 20x)",
  claude: "2 · Anthropic Claude 5.6 & Fable 5.2 (Max 5x)",
  openai: "3 · OpenAI GPT-6.3 Astra & Sol Ultrafast (Pro $200)",
  kimi: "4 · Moonshot Kimi K3.1 (Allegro $99 · 3D Web)",
  qwen: "5 · Alibaba Qwen 4 Max (Token Plan 1M)",
  deepseek: "6 · DeepSeek V4 Pro & Flash (SWE-bench 96.4%)",
  glm: "7 · Z.ai GLM 5.4 Loop Transformer Multimodal",
  minimax: "8 · MiniMax M4 2.74T MoE & Estudio H3 (Explore $55)",
  grok: "9 · xAI Grok 4.7 (1.34s API + Live X)",
  mistral: "10 · Mistral Large 4 & Mistral 5 (Europa 1.05M + OCR 4.1)"
};

const EXCLUDED_PATH = /(^|\/)(?:\.git|\.venv|node_modules|__pycache__)(?:\/|$)|(?:^|\/)(?:\.env|id_rsa|id_ed25519|[^/]+\.(?:pem|key|dpapi))$/i;
const FORBIDDEN_EXT = /\.(?:exe|dll|msi|lnk|com|url|scr|bat|cmd|vbs|ps1|hta|reg)$/i;

let csrfToken = "";
let capabilities = {};
let preferred = "";
let stagedFiles = []; // [{file: File, relPath: string, kind: string}]
let attachmentIssue = "";

const running = t => t && ["pendiente", "ejecutando"].includes(t.status);
const fmtDay = new Intl.DateTimeFormat("es-MX", {day: "numeric", month: "short"});
const fmtTime = new Intl.DateTimeFormat("es-MX", {hour: "2-digit", minute: "2-digit"});
const taskHash = id => "#tarea/" + encodeURIComponent(id);

let selected = "", page = "", task = null, inventory = null, submitting = false;
let recent = [], lastList = "", routeId = 0, lastDetail = "", timer, listCall, detailCall;
let lostConnection = false;
let activeTab = "timeline";

// Estado interactivo de la Guía Maestra (#guia)
let guideInitialized = false;
let guideActiveDiagramId = "";
let guideActiveCatId = "";
let guideMcpConfigs = null;
let guideMcpFormat = "stdio";

// Estado en tiempo real SSE por tarea
let eventSource = null;
let sseTaskId = "";
let sseLastSeq = 0;
let consoleEntries = []; // [{seq, stream, actor, text, type}]
let consoleFilter = "all";
let diagnosticSignals = []; // [string]
let pendingGates = new Map(); // gate_id -> payload
let stopwatchTimer = null;
let sseReconnectTimer = null;
let sseRetryAttempt = 0;
const sseSeenSeqs = new Set();

async function ensureSession() {
  if (csrfToken) return csrfToken;
  try {
    const res = await fetch("/api/sesion", {cache: "no-store"});
    if (res.ok) {
      const data = await res.json();
      csrfToken = data.csrf_token || "";
      if (data.telemetria) updateGlobalTelemetry(data.telemetria);
    }
  } catch (_) {}
  return csrfToken;
}

async function api(path, options = {}) {
  const opts = {cache: "no-store", ...options};
  const headers = new Headers(opts.headers || {});
  if ((opts.method && opts.method !== "GET") || path.startsWith("gobierno/")) {
    await ensureSession();
  }
  if (csrfToken) headers.set("X-OR27-Token", csrfToken);
  opts.headers = headers;

  let response;
  try {
    response = await fetch("/api/" + path, opts);
  } catch (error) {
    if (error.name === "AbortError") throw error;
    const message = opts.method === "POST"
      ? "No se pudo confirmar el envío. Revisa el historial antes de volver a intentarlo."
      : "No se pudo conectar con OR27. Se volverá a intentar.";
    throw new Error(message);
  }
  if (response.status === 403 && ["POST", "DELETE", "PUT", "PATCH"].includes(opts.method) && !opts._retriedCsrf) {
    csrfToken = "";
    await ensureSession();
    return api(path, {...options, _retriedCsrf: true});
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (typeof data?.detail === "string") throw new Error(data.detail);
    if (Array.isArray(data?.detail) && data.detail[0]?.msg) throw new Error(data.detail[0].msg);
    throw new Error("No se pudo completar la solicitud (HTTP " + response.status + ").");
  }
  if (!data) throw new Error("OR27 devolvió una respuesta incompleta.");
  if (data.csrf_token) csrfToken = data.csrf_token;
  if (data.cloud) updateGlobalTelemetry(data.cloud);
  return data;
}

function updateGlobalTelemetry(cloud) {
  if (!cloud) return;
  const gcp = cloud.gcp || {};
  const badge = $("cloudBadge");
  if (badge) {
    badge.className = "pill " + (gcp.disponible ? "ok" : "wait");
    label("cloudBadgeText", gcp.disponible ? `${gcp.project_id || "GCP"} · ${gcp.region || "us-central1"}` : "Modo local");
  }
  const dbName = cloud.db_backend === "postgres" ? "Cloud SQL pgvector + GCS" : "SQLite local + GCS";
  label("teleStorage", dbName);
  const fams = (cloud.familias_activas || []).join(" + ");
  label("teleQuota", cloud.ultra_20x_activo ? `Ultra 20x (${cloud.perfiles_activos} perf · ${fams || "multi"})` : `${cloud.perfiles_activos || 0} perfiles activos`);
}

function notice(message, retry) {
  $("notice").hidden = !message;
  $("notice").textContent = message || "";
  if (retry) {
    const button = node("button", "", "Volver a cargar");
    button.onclick = retry;
    $("notice").append(button);
  }
}

function classifyFile(name) {
  const ext = (name.includes(".") ? "." + name.split(".").pop() : "").toLowerCase();
  if ([".wav", ".mp3", ".m4a", ".ogg", ".aac", ".flac", ".opus", ".webm"].includes(ext)) return "Audio";
  if ([".xlsx", ".xls", ".csv", ".tsv", ".parquet"].includes(ext)) return "Tabla";
  if ([".pdf", ".docx", ".pptx"].includes(ext)) return "Documento";
  if ([".png", ".jpg", ".jpeg", ".webp", ".svg"].includes(ext)) return "Imagen";
  if ([".zip"].includes(ext)) return "ZIP";
  if ([".sqlite", ".sqlite3", ".db", ".sql"].includes(ext)) return "SQL";
  if ([".mp4"].includes(ext)) return "Video";
  return "Código/Texto";
}

function humanSize(bytes) {
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1048576) return (bytes / 1024).toFixed(1) + " KiB";
  return (bytes / 1048576).toFixed(2) + " MiB";
}

function isImageIntent(msg, onlyImagesAttached) {
  const clean = msg.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  if (/\b(?:index\.html|html|css|javascript|python|script|codigo|csv|xlsx|excel|json|sql|ocr|extrae el texto|transcribe)\b/.test(clean)) {
    return false;
  }
  const verbTarget = /\b(?:genera|crea|dibuja|ilustra|disena|haz|produce|pinta|edita|modifica|transforma|retoca|cambia|reemplaza|combina|fusiona|convierte|mejora|restaura|pon|coloca|monta)(?:me|la|lo|le)?\b[^.;\n]{0,65}\b(?:imagen|ilustracion|foto|fotografia|logo|dibujo|retrato|cartel|poster|fondo|escena|persona|avatar|banner)\b/.test(clean);
  if (verbTarget) return true;
  if (onlyImagesAttached && clean.length >= 3 && !/\b(?:analiza|describe|explica|resume|lee|identifica|que ves|cuantos)\b/.test(clean)) {
    return true;
  }
  return false;
}

function detectAutomaticLane() {
  const modoSel = $("modoSelect").value;
  const carrilSel = $("carrilSelect").value;
  const msg = $("message").value.trim().toLowerCase();
  if (carrilSel !== "auto") {
    return {
      cloud_run_job: "Cloud Run Jobs Políglota (forzado, 0 IAM, 0 egress)",
      axion_arm64: "Google Axion Arm64 (G2-HardwareTwin + Auditor AAPCS64)",
      vertex_sandbox: "Vertex AI Sandbox (forzado)",
      colab_mcp: "Google Colab MCP GPU (forzado)",
      modal_gpu: "Modal Serverless GPU (<3 s · T4/L4/A100/H100 · 0 red)",
      e2b_sandbox: "E2B Firecracker MicroVM (<150 ms · Python/Node/Bash + GUI · 0 red)",
      kaggle_gpu: "Kaggle Batch 2× NVIDIA T4 32 GB (forzado, 0 IAM)",
      kaggle_tpu: "Kaggle Batch TPU v5e-8 (forzado, 0 IAM)"
    }[carrilSel] || "Google Cloud";
  }
  const onlyImages = stagedFiles.length > 0 && stagedFiles.every(f => f.kind === "Imagen");
  if (/\b(?:can[- ]?fd|asil[- ]?d|armv9|aarch64|axion|hardware[- ]?twin|iso\s*26262)\b/.test(msg)) {
    return "Google Axion Arm64 · G2-HardwareTwin (CAN-FD CRC-17/21 + AAPCS64)";
  }
  if (/\b(?:blender|\.blend|\.stl|\.3mf|manifold|archviz|mantaflow)\b/.test(msg)) {
    return "Blender 5.2.3 LTS Headless / Modal GPU L4 + G2-Blender-3D";
  }
  if (/\b(?:firecracker|e2b|microvm|x11|tkinter)\b/.test(msg)) {
    return "E2B Firecracker MicroVM (<150 ms · 0 red)";
  }
  if (modoSel === "multimedia" || /\b(?:minimax[- ]h3|image[- ]to[- ]video|anima esta (?:foto|imagen)|locucion|sintesis de voz|pista musical)\b/.test(msg) || /\b(?:genera|crea|produce|haz|anima)\b[^.;\n]{0,60}\b(?:video|mp4|cortometraje)\b/.test(msg)) {
    return "Estudio MiniMax-H3 Video 2K / Speech 2.8 HD + Cloud Run FFmpeg";
  }
  if (/\b(?:three\.?js|webgl|babylon\.?js|shader|escena 3d|juego 3d|simulador 3d)\b/.test(msg)) {
    return "Kimi K3.1 Pro Highspeed (3D Web) + Cloud Run Preview";
  }
  if (modoSel === "imagen" || ((!stagedFiles.length || onlyImages) && isImageIntent(msg, onlyImages))) {
    return onlyImages ? "Vertex AI Gemini Image Edit + Visión" : "Vertex AI Imagen + Gemini Vision";
  }
  if (modoSel === "audio" || (stagedFiles.length === 1 && stagedFiles[0].kind === "Audio")) {
    return capabilities?.deepgram?.configurado
      ? "FFmpeg DSP + Deepgram Nova-3 (Diarización · 250 MiB / 4 h) + Aura-2"
      : "FFmpeg DSP + Vertex AI Gemini Audio";
  }
  if (/\b(?:gpu|cuda|pytorch|entrenar|l4|a100|t4x2|tpu\s*v5e|kaggle\s*(?:gpu|tpu|kernel)|colab|tensor)\b/.test(msg)) {
    return "Google Colab GPU / Kaggle Batch 2× T4 / Cloud Run";
  }
  if (modoSel === "ejecutar") {
    return "Cloud Run / Vertex Sandbox Python";
  }
  if (stagedFiles.some(f => ["Tabla", "Documento", "ZIP", "SQL", "Imagen"].includes(f.kind))) {
    return "Cloud Run Políglota (/input ↔ /output GCS)";
  }
  return "Cloud Run Jobs Políglota + Compuertas G0–G2";
}

function updateAutoLaneUI() {
  label("autoLaneText", detectAutomaticLane());
}

function validateStagedFiles() {
  attachmentIssue = "";
  if (stagedFiles.length > 500) {
    attachmentIssue = "Se superó el máximo de 500 archivos adjuntos.";
    return;
  }
  let total = 0;
  for (const item of stagedFiles) {
    total += item.file.size;
    if (FORBIDDEN_EXT.test(item.relPath)) {
      attachmentIssue = `Extensión ejecutable bloqueada por seguridad: ${item.relPath}`;
      return;
    }
    const esAudioUnicoMasivo = stagedFiles.length === 1 && item.kind === "Audio" && capabilities?.deepgram?.configurado;
    const maxArchivoMib = esAudioUnicoMasivo ? 250 : 50;
    if (item.file.size > maxArchivoMib * 1024 * 1024) {
      attachmentIssue = `El archivo ${item.relPath} supera los ${maxArchivoMib} MiB.`;
      return;
    }
  }
  const maxTotalMib = (stagedFiles.length === 1 && stagedFiles[0].kind === "Audio" && capabilities?.deepgram?.configurado) ? 250 : 100;
  if (total > maxTotalMib * 1024 * 1024) {
    attachmentIssue = `El conjunto de adjuntos supera la cuota de ${maxTotalMib} MiB.`;
  }
}

function renderAttachments() {
  validateStagedFiles();
  $("attachmentTray").hidden = stagedFiles.length === 0;
  const totalBytes = stagedFiles.reduce((acc, x) => acc + x.file.size, 0);
  label("attachmentSummary", `${stagedFiles.length} ${stagedFiles.length === 1 ? "archivo adjunto" : "archivos adjuntos"} (${humanSize(totalBytes)})`);
  $("attachmentList").replaceChildren(...stagedFiles.map((item, idx) => {
    const chip = node("span", "attChip");
    const rm = node("button");
    rm.type = "button";
    rm.setAttribute("aria-label", "Quitar " + item.relPath);
    rm.append(icon("close"));
    rm.onclick = () => {
      stagedFiles.splice(idx, 1);
      renderAttachments();
      resizeComposer();
    };
    chip.append(
      node("span", "attKind", item.kind),
      node("span", "attName", item.relPath),
      node("span", "attSize", humanSize(item.file.size)),
      rm
    );
    return chip;
  }));
  if (attachmentIssue) {
    label("formError", attachmentIssue);
    $("formError").hidden = false;
  } else {
    $("formError").hidden = true;
  }
  updateAutoLaneUI();
}

function addFilesFromList(fileList) {
  const seen = new Set(stagedFiles.map(x => x.relPath.toLowerCase()));
  for (const file of Array.from(fileList || [])) {
    const rel = (file.webkitRelativePath || file.name).replaceAll("\\", "/").replace(/^\/+/, "");
    if (!rel || EXCLUDED_PATH.test(rel)) continue;
    if (seen.has(rel.toLowerCase())) continue;
    seen.add(rel.toLowerCase());
    stagedFiles.push({file, relPath: rel, kind: classifyFile(rel)});
  }
  renderAttachments();
  resizeComposer();
}

function clearAllAttachments() {
  stagedFiles = [];
  attachmentIssue = "";
  $("universalFiles").value = "";
  $("projectFiles").value = "";
  renderAttachments();
  resizeComposer();
}

// Drag & Drop en el componedor universal
["dragenter", "dragover"].forEach(evName => {
  $("form").addEventListener(evName, ev => {
    ev.preventDefault();
    $("form").classList.add("dragging");
    $("dropOverlay").hidden = false;
  });
});
["dragleave", "drop"].forEach(evName => {
  $("form").addEventListener(evName, ev => {
    ev.preventDefault();
    if (evName === "dragleave" && $("form").contains(ev.relatedTarget)) return;
    $("form").classList.remove("dragging");
    $("dropOverlay").hidden = true;
    if (evName === "drop" && ev.dataTransfer?.files?.length) {
      addFilesFromList(ev.dataTransfer.files);
    }
  });
});

$("universalFiles").onchange = () => {
  addFilesFromList($("universalFiles").files);
  $("universalFiles").value = "";
};
$("projectFiles").onchange = () => {
  addFilesFromList($("projectFiles").files);
  $("projectFiles").value = "";
};
$("clearAttachments").onclick = clearAllAttachments;
$("modoSelect").onchange = $("carrilSelect").onchange = () => {
  updateAutoLaneUI();
  resizeComposer();
};
$("preferencia").onchange = () => { preferred = $("preferencia").value; };

function drawList() {
  const nav = $("tasks");
  const links = new Map(Array.from(nav.querySelectorAll("a"), a => [a.dataset.id, a]));
  if (!recent.length) {
    nav.replaceChildren(node("p", "", "Aquí aparecerán tus tareas."));
    return;
  }
  nav.querySelector("p")?.remove();
  const now = new Date().toDateString();
  recent.forEach((item, index) => {
    let link = links.get(item.id);
    if (!link) {
      link = node("a", "recent");
      link.href = taskHash(item.id);
      link.dataset.id = item.id;
      link.append(node("span", "", item.request.slice(0, 120)), node("span"));
      link.title = item.request.slice(0, 300);
    }
    links.delete(item.id);
    const meta = link.lastElementChild;
    const date = new Date(item.created * 1000);
    meta.className = "taskMeta " + (tones[item.status] || "");
    meta.replaceChildren(
      stateNames[item.status] || item.status,
      node("time", "", (date.toDateString() === now ? fmtTime : fmtDay).format(date))
    );
    current(link, item.id === selected);
    if (nav.children[index] !== link) nav.insertBefore(link, nav.children[index] || null);
  });
  for (const link of links.values()) link.remove();
}

function loadList() {
  if (listCall) return listCall;
  listCall = api("tareas").then(items => {
    if (!Array.isArray(items)) throw new Error("Historial no disponible");
    const serialized = JSON.stringify(items);
    if (serialized !== lastList) {
      recent = items;
      drawList();
      lastList = serialized;
    }
    lostConnection = false;
    $("connection").className = "ok";
    label("connection", "Conectado");
  }).catch(() => {
    lostConnection = true;
    $("connection").className = "bad";
    label("connection", "Sin conexión");
    if (!lastList) $("tasks").replaceChildren(node("p", "", "Historial sin conexión. Reintentando…"));
  }).finally(() => { listCall = null; });
  return listCall;
}

function setActiveTab(tabName) {
  activeTab = tabName;
  for (const btn of (_HAS_DOM ? document.querySelectorAll(".wsTab") : [])) {
    const isSel = btn.dataset.tab === tabName;
    btn.classList.toggle("active", isSel);
    btn.setAttribute("aria-selected", String(isSel));
  }
  for (const pane of ["timeline", "logs", "files", "tests"]) {
    $("tab-" + pane).hidden = pane !== tabName;
  }
}
for (const btn of (_HAS_DOM ? document.querySelectorAll(".wsTab") : [])) {
  btn.onclick = () => setActiveTab(btn.dataset.tab);
}

for (const chip of (_HAS_DOM ? document.querySelectorAll(".filterChip") : [])) {
  chip.onclick = () => {
    consoleFilter = chip.dataset.stream;
    for (const c of (_HAS_DOM ? document.querySelectorAll(".filterChip") : [])) c.classList.toggle("active", c === chip);
    renderConsole();
  };
}
$("copyLogsBtn").onclick = () => {
  navigator.clipboard?.writeText($("cloudConsole").textContent || "");
  label("copyLogsBtn", "Copiado");
  setTimeout(() => label("copyLogsBtn", "Copiar"), 1400);
};

function renderConsole() {
  const filtered = consoleEntries.filter(e => {
    if (consoleFilter === "sandbox") return e.category === "sandbox";
    if (consoleFilter === "model") return e.category === "model";
    return true;
  });
  const count = consoleEntries.length;
  $("logBadge").hidden = count === 0;
  label("logBadge", String(count));
  if (!filtered.length) {
    label("cloudConsole", running(task)
      ? "Conectado al bus OR27Event (SSE). Esperando salida de modelos o Cloud Run…"
      : "Sin registros de consola para el filtro seleccionado.");
    return;
  }
  const txt = filtered.map(e => e.line).join("\n");
  label("cloudConsole", txt);
  if ($("autoScrollLogs").checked) {
    const el = $("cloudConsole");
    el.scrollTop = el.scrollHeight;
  }
}

function updatePipelineStepper(data) {
  const st = data?.status || "pendiente";
  const stage = (data?.stage || "").toLowerCase();
  let activeIdx = 0;
  if (st === "pendiente") activeIdx = 0;
  else if (stage.includes("planific") || stage.includes("preparando") || stage.includes("g0")) activeIdx = 1;
  else if (stage.includes("sandbox") || stage.includes("cloud run") || stage.includes("encolado")) activeIdx = 2;
  else if (stage.includes("revisión") || stage.includes("verificación") || stage.includes("pruebas")) activeIdx = 4;
  else if (st === "ejecutando") activeIdx = 3;
  else activeIdx = 5;

  const isErr = ["error", "bloqueada", "rechazada"].includes(st);
  const items = Array.from($("pipelineStepper").children);
  items.forEach((li, idx) => {
    li.className = "";
    if (st === "completada" || idx < activeIdx) li.classList.add("done");
    else if (idx === activeIdx) li.classList.add(isErr ? "error" : (running(data) ? "active" : "done"));
  });
}

function startStopwatch(createdEpoch) {
  clearInterval(stopwatchTimer);
  const tick = () => {
    if (!task || !running(task)) {
      $("liveTimer").hidden = true;
      clearInterval(stopwatchTimer);
      return;
    }
    const base = task.flujo?.turno_creado || createdEpoch || (Date.now() / 1000);
    const sec = Math.max(0, Math.floor(Date.now() / 1000 - base));
    $("liveTimer").hidden = false;
    label("liveTimer", `${String(Math.floor(sec / 60)).padStart(2, "0")}:${String(sec % 60).padStart(2, "0")}`);
  };
  tick();
  stopwatchTimer = setInterval(tick, 1000);
}

function renderSignalsAndGates() {
  $("signalsTray").hidden = diagnosticSignals.length === 0;
  $("signalsTray").replaceChildren(...diagnosticSignals.slice(-8).map(txt => node("span", "signalChip", txt)));

  const gates = Array.from(pendingGates.entries());
  $("gatesTray").hidden = gates.length === 0;
  $("gatesTray").replaceChildren(...gates.map(([gateId, g]) => {
    const card = node("div", "gateCard");
    const info = node("div");
    info.append(
      node("strong", "", "Aprobación requerida · " + (g.titulo || gateId)),
      node("p", "", g.motivo || "Esta operación solicita privilegios elevados (red externa o GPU dedicada).")
    );
    const acts = node("div", "gateActions");
    const okBtn = node("button", "action smallBtn", "Aprobar");
    okBtn.type = "button";
    okBtn.onclick = () => resolveGate(gateId, "aprobar");
    const noBtn = node("button", "dangerBtn", "Rechazar");
    noBtn.type = "button";
    noBtn.onclick = () => resolveGate(gateId, "rechazar");
    acts.append(okBtn, noBtn);
    card.append(info, acts);
    return card;
  }));
}

async function resolveGate(gateId, decision) {
  try {
    await api(`tareas/${encodeURIComponent(selected)}/gates/${encodeURIComponent(gateId)}`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({decision, comentario: ""})
    });
    pendingGates.delete(gateId);
    renderSignalsAndGates();
  } catch (err) {
    notice(err.message);
  }
}

function shouldIngestEventSeq(ev, seenSet, currentMaxSeq) {
  if (!ev || typeof ev !== "object") return {ingest: false, nextMaxSeq: currentMaxSeq};
  const seqNum = Number(ev.seq || 0);
  if (Number.isInteger(seqNum) && seqNum > 0) {
    if (seenSet.has(seqNum)) return {ingest: false, nextMaxSeq: currentMaxSeq};
    seenSet.add(seqNum);
    return {ingest: true, nextMaxSeq: seqNum > currentMaxSeq ? seqNum : currentMaxSeq};
  }
  return {ingest: true, nextMaxSeq: currentMaxSeq};
}

function ingestOR27Event(ev) {
  const dedup = shouldIngestEventSeq(ev, sseSeenSeqs, sseLastSeq);
  if (!dedup.ingest) return;
  sseLastSeq = dedup.nextMaxSeq;
  const type = ev.event_type;
  const p = ev.payload || {};
  const ts = ev.created ? fmtTime.format(new Date(ev.created * 1000)) : "";

  if (type === "CONSOLE_CHUNK") {
    const cat = ["cloud-run", "vertex-sandbox", "colab-mcp", "sandbox"].includes(ev.actor) ? "sandbox" : "model";
    const text = (p.text || "").replace(/\n$/, "");
    consoleEntries.push({seq: ev.seq, category: cat, line: `[${ts} · ${ev.actor || p.stream}] ${text}`});
    renderConsole();
  } else if (type === "SANDBOX_STATE") {
    const sub = $("sandboxSubstate");
    if (p.state === "limpio") {
      sub.hidden = true;
    } else {
      sub.hidden = false;
      sub.className = "pill live";
      label("sandboxSubstate", `${p.lane || "sandbox"}: ${p.state}`);
    }
    const laneMap = {
      cloud_run_job: "GCP Cloud Run Job",
      cloud_run_preview: "GCP Cloud Run Preview",
      vertex_sandbox: "Vertex AI Sandbox",
      colab_mcp: "Google Colab GPU",
      modal_gpu: "Modal Serverless GPU",
      e2b_sandbox: "E2B Firecracker MicroVM",
      axion_arm64: "Google Axion Arm64",
      kaggle_gpu: "Kaggle Batch 2× T4",
      kaggle_tpu: "Kaggle Batch TPU v5e-8"
    };
    label("teleLane", laneMap[p.lane] || "Google Cloud");
    consoleEntries.push({seq: ev.seq, category: "sandbox", line: `[${ts} · SANDBOX] ${p.lane || "gcp"} → ${p.state}${p.execution ? " (" + p.execution + ")" : ""}${p.service ? " (" + p.service + ")" : ""}`});
    renderConsole();
  } else if (type === "MODEL_CALL_STARTED") {
    label("teleModel", p.profile || ev.actor || "—");
    consoleEntries.push({seq: ev.seq, category: "model", line: `[${ts} · MODELO] ▶ ${p.stage} (${p.profile})${p.replay ? " [REPLAY CAPTURA]" : ""}`});
    renderConsole();
  } else if (type === "MODEL_CALL_CHUNK") {
    const sub = $("sandboxSubstate");
    sub.hidden = false;
    sub.className = "pill live";
    const kb = p.bytes_received ? `${(Number(p.bytes_received) / 1024).toFixed(1)} KiB` : "";
    const snippet = p.delta ? p.delta.replace(/\s+/g, " ").trim().slice(0, 54) : `generando salida ${kb}`;
    label("sandboxSubstate", `${p.cli || ev.actor || "modelo"}: ${snippet}`);
  } else if (type === "MODEL_CALL_FINISHED") {
    $("sandboxSubstate").hidden = true;
    const dur = p.duration_s != null ? ` en ${Number(p.duration_s).toFixed(1)}s` : "";
    const tokTxt = p.tokens?.total ? ` · ${p.tokens.total.toLocaleString("es-MX")} tok ($${Number(p.api_equivalente_usd || 0).toFixed(4)} API eq.)` : "";
    consoleEntries.push({seq: ev.seq, category: "model", line: `[${ts} · MODELO] ■ ${p.stage} → ${p.status}${dur}${tokTxt}`});
    renderConsole();
  } else if (type === "COST_UPDATED") {
    const acc = p.acumulado_tarea || {};
    const apiUsd = Number(acc.api_equivalente_usd ?? p.api_equivalente_usd ?? 0);
    const netoUsd = Number(acc.desembolso_neto_usd ?? p.desembolso_neto_usd ?? 0);
    const totTok = Number(acc.total_tokens ?? p.tokens?.total ?? 0);
    label("teleQuota", `API Eq. $${apiUsd.toFixed(4)} · ${totTok.toLocaleString("es-MX")} tok (Neto $${netoUsd.toFixed(2)})`);
  } else if (type === "DIAGNOSTIC_SIGNAL") {
    if (p.gate === "G0") {
      diagnosticSignals.push(`G0: ${p.estado}`);
      diagnosticSignals.push(`Runtimes: ${(p.runtimes_permitidos || []).join(", ")}`);
      if (p.contiene_sensibles) diagnosticSignals.push("PII protegida (argv CLI bloqueado)");
    } else if (p.signal) {
      diagnosticSignals.push(`${p.signal}: ${p.destino || p.archivo || ""}`);
    }
    renderSignalsAndGates();
  } else if (type === "GATE_REQUESTED") {
    const gid = p.gate_id || ("gate-" + ev.seq);
    pendingGates.set(gid, p);
    renderSignalsAndGates();
  } else if (type === "GATE_RESOLVED") {
    if (p.gate_id) pendingGates.delete(p.gate_id);
    diagnosticSignals.push(`Gate ${p.gate_id}: ${p.decision}`);
    renderSignalsAndGates();
  } else if (type === "STATE_DELTA") {
    if (task && ev.task_id === task.id) {
      if (p.status) task.status = p.status;
      if (p.stage) task.stage = p.stage;
      if (p.veredicto !== undefined) task.veredicto = p.veredicto;
      if (p.error !== undefined) task.error = p.error;
      $("status").className = "pill " + (tones[task.status] || "");
      label("status", stateNames[task.status] || task.status);
      label("stage", task.stage || "");
      $("cancelBtn").hidden = !running(task);
      updatePipelineStepper(task);
    }
  } else if (["RUN_FINISHED", "RUN_ERROR", "RUN_CANCELLED"].includes(type)) {
    consoleEntries.push({seq: ev.seq, category: "model", line: `[${ts} · OR27] ${type}`});
    renderConsole();
    refresh();
  }
}

function closeSSE() {
  clearTimeout(sseReconnectTimer);
  sseReconnectTimer = null;
  if (eventSource) {
    eventSource.close();
    eventSource = null;
  }
  sseTaskId = "";
  $("sseStatus").hidden = true;
}

async function loadEventHistoryPaginated(tid, maxPages = 10, pageSize = 500) {
  let pagesLoaded = 0;
  let hasMore = false;
  while (pagesLoaded < maxPages) {
    const batch = await api(`tareas/${encodeURIComponent(tid)}/eventos?after=${sseLastSeq}&limit=${pageSize}`);
    if (selected !== tid || !Array.isArray(batch) || !batch.length) {
      hasMore = false;
      break;
    }
    const prevSeq = sseLastSeq;
    for (const ev of batch) ingestOR27Event(ev);
    pagesLoaded++;
    if (batch.length < pageSize || sseLastSeq <= prevSeq) {
      hasMore = false;
      break;
    }
    hasMore = true;
  }
  return hasMore;
}

async function connectSSE(tid) {
  if (sseTaskId === tid && eventSource) return;
  closeSSE();
  sseTaskId = tid;

  // Cargar historial paginado de event_log para no truncar silenciosamente tareas con >500 eventos (E12)
  let remainingPages = false;
  try {
    remainingPages = await loadEventHistoryPaginated(tid, 10, 500);
    if (selected !== tid) return;
  } catch (_) {}

  if (!task || !running(task)) {
    $("sseStatus").hidden = false;
    $("sseStatus").className = "pill " + (remainingPages ? "wait" : "ok");
    label("sseStatus", remainingPages ? `EventLog · #${sseLastSeq} (clic para cargar más)` : `EventLog · #${sseLastSeq}`);
    if (remainingPages) {
      $("sseStatus").onclick = async () => {
        const stillMore = await loadEventHistoryPaginated(tid, 10, 500).catch(() => false);
        $("sseStatus").className = "pill " + (stillMore ? "wait" : "ok");
        label("sseStatus", stillMore ? `EventLog · #${sseLastSeq} (clic para cargar más)` : `EventLog · #${sseLastSeq}`);
        if (!stillMore) $("sseStatus").onclick = null;
      };
    } else {
      $("sseStatus").onclick = null;
    }
    return;
  }

  // U-7.9: Autenticación SSE mediante cookie HttpOnly SameSite=Strict (0 tokens expuestos en URL)
  await ensureSession();
  const q = new URLSearchParams({after: String(sseLastSeq)});
  const es = new EventSource(`/api/tareas/${encodeURIComponent(tid)}/stream?${q.toString()}`);
  eventSource = es;
  $("sseStatus").hidden = false;
  $("sseStatus").className = "pill live";
  label("sseStatus", "SSE en vivo");

  const types = [
    "RUN_STARTED", "RUN_FINISHED", "RUN_ERROR", "RUN_CANCELLED",
    "STEP_STARTED", "STEP_FINISHED", "STEP_ERROR",
    "MODEL_CALL_STARTED", "MODEL_CALL_CHUNK", "MODEL_CALL_FINISHED",
    "SANDBOX_STATE", "CONSOLE_CHUNK", "STATE_DELTA",
    "GATE_REQUESTED", "GATE_RESOLVED", "DIAGNOSTIC_SIGNAL", "COST_UPDATED"
  ];
  for (const tName of types) {
    es.addEventListener(tName, msg => {
      if (selected !== tid) return;
      sseRetryAttempt = 0;
      try {
        ingestOR27Event(JSON.parse(msg.data));
      } catch (_) {}
    });
  }
  es.onerror = () => {
    if (selected !== tid) return;
    es.close();
    eventSource = null;
    if (!running(task)) {
      $("sseStatus").className = "pill ok";
      label("sseStatus", `Sincronizado · #${sseLastSeq}`);
      return;
    }
    const delayMs = Math.min(15000, 1000 * Math.pow(2, sseRetryAttempt));
    sseRetryAttempt = Math.min(sseRetryAttempt + 1, 5);
    $("sseStatus").className = "pill wait";
    label("sseStatus", `Reconectando SSE…`);
    clearTimeout(sseReconnectTimer);
    sseReconnectTimer = setTimeout(() => {
      if (selected === tid && running(task)) connectSSE(tid);
    }, delayMs);
  };
}

function drawSteps(steps) {
  $("plan").hidden = !steps.length;
  label("progress", steps.filter(item => item.estado === "completado").length + " de " + steps.length + " completados");
  steps.forEach((step, index) => {
    let row = $("steps").children[index];
    if (!row) {
      row = node("details");
      const summary = node("summary");
      summary.append(node("span"), node("span", "stepHeading"), node("span"));
      row.append(summary, node("p", "stepBody"));
      $("steps").append(row);
    }
    const [mark, heading, badge] = row.firstElementChild.children;
    const tone = tones[step.estado] || "";
    mark.className = "stepNumber " + tone;
    mark.replaceChildren(step.estado === "completado" ? icon("check") : String(index + 1));
    heading.replaceChildren(step.titulo);
    if (step.modelo) {
      heading.append(node("span", "meta", step.modelo));
      if (step.estado === "ejecutando") label("teleModel", step.modelo);
    }
    badge.className = "pill " + tone;
    badge.textContent = stateNames[step.estado] || step.estado;
    const deps = step.depende_de?.length ? `Depende de paso(s): ${step.depende_de.map(d => d + 1).join(", ")}` : "";
    row.lastElementChild.textContent = [step.instruccion, deps, step.rutas?.join(" · ")].filter(Boolean).join("\n\n");
  });
  while ($("steps").children.length > steps.length) $("steps").lastElementChild.remove();
}

async function archiveToDrive(ruta = "") {
  const fb = $("driveFeedback");
  fb.hidden = false;
  fb.textContent = "Archivando y verificando SHA-256 en Google Cloud / Drive 30 TB…";
  try {
    const res = await api(`tareas/${encodeURIComponent(selected)}/archivar-drive`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ruta})
    });
    if (res.webViewLink) {
      fb.textContent = `Guardado en Google Drive 30 TB: ${res.name} (SHA-256 ${res.sha256.slice(0, 12)}…) — ${res.webViewLink}`;
    } else {
      fb.textContent = `Respaldado en bóveda Cloud (${res.gs_uri}) · SHA-256 ${res.sha256.slice(0, 12)}…`;
    }
  } catch (err) {
    fb.textContent = "No se pudo archivar en la nube: " + err.message;
  }
}
$("archiveAllDriveBtn").onclick = () => archiveToDrive("");
$("closeInlinePreview").onclick = () => { $("inlineFilePreviewWrap").hidden = true; };

async function previewTextFile(tid, path) {
  try {
    const res = await fetch(`/api/tareas/${encodeURIComponent(tid)}/archivo/${path.split("/").map(encodeURIComponent).join("/")}`, {cache: "no-store"});
    if (!res.ok) throw new Error("HTTP " + res.status);
    const txt = await res.text();
    label("inlinePreviewTitle", path);
    label("inlineFilePreview", txt.slice(0, 80000));
    $("inlineFilePreviewWrap").hidden = false;
  } catch (err) {
    notice("No se pudo abrir la vista previa: " + err.message);
  }
}

const previewKindNames = {
  fullstack: "Full-Stack + DB",
  api: "API REST",
  frontend: "Frontend / SPA"
};
let previewBusy = false;

function currentEmbedUrl(prev) {
  if (!prev) return "";
  const mode = $("embedTargetSelect").value;
  if (mode === "console") return prev.console_url || "";
  if (mode === "docs") return prev.docs_url || "";
  return prev.local_url || "";
}

function drawPreviewSandbox(data) {
  const flow = data.flujo || {};
  const prev = flow.preview || null;
  const isActive = prev?.estado === "activo" && Boolean(prev?.local_url);
  const canPreview = Boolean(data.previsualizable || prev) && !running(data);
  $("previewSandboxCard").hidden = !canPreview;
  if (!canPreview) return;

  const tipo = prev?.tipo || data.tipo_preview || "api";
  label("previewKindBadge", previewKindNames[tipo] || "Web / API");

  const currentTurn = flow.turno || 1;
  const outdatedTurn = isActive && prev.turno && prev.turno !== currentTurn;

  if (previewBusy) {
    $("previewStatusPill").className = "pill live";
    label("previewStatusPill", "Sincronizando Cloud Run…");
  } else if (isActive) {
    $("previewStatusPill").className = "pill " + (outdatedTurn ? "wait" : "ok");
    label("previewStatusPill", outdatedTurn ? `Activo (Turno ${prev.turno} · hay cambios)` : "Activo · Cloud Run Privado");
  } else if (prev?.estado === "detenido") {
    $("previewStatusPill").className = "pill";
    label("previewStatusPill", "Apagado (0 costo)");
  } else {
    $("previewStatusPill").className = "pill wait";
    label("previewStatusPill", "Sin desplegar");
  }

  $("deployPreviewBtn").disabled = previewBusy;
  label(
    "deployPreviewBtn",
    isActive
      ? (outdatedTurn ? `Actualizar Sandbox (Turno ${currentTurn})` : "Redesplegar Sandbox")
      : "Probar en Sandbox Cloud Run"
  );

  $("openPreviewTabLink").hidden = !isActive;
  $("openApiConsoleLink").hidden = !isActive;
  $("openSwaggerLink").hidden = !isActive || tipo === "frontend";
  $("toggleEmbedPreviewBtn").hidden = !isActive;
  $("destroyPreviewBtn").hidden = !isActive;
  $("destroyPreviewBtn").disabled = previewBusy;

  if (isActive) {
    $("openPreviewTabLink").href = prev.local_url;
    $("openApiConsoleLink").href = prev.console_url;
    $("openSwaggerLink").href = prev.docs_url;
    label(
      "previewSandboxMeta",
      `${prev.motor_detectado || "Cloud Run"} · Servicio ${prev.service_name} · Proxy OIDC privado (--no-allow-unauthenticated, scale-to-zero, UID 65534)`
    );
    label("toggleEmbedPreviewBtn", $("previewEmbedWrap").hidden ? "Vista integrada" : "Ocultar vista");
  } else {
    $("previewEmbedWrap").hidden = true;
    $("previewIframe").removeAttribute("src");
    label(
      "previewSandboxMeta",
      "Despliega un contenedor aislado privado (--no-allow-unauthenticated, scale-to-zero, UID 65534) en Google Cloud Run para probar interfaz, endpoints y base de datos en vivo."
    );
  }
}

$("deployPreviewBtn").onclick = async () => {
  if (!selected || previewBusy) return;
  previewBusy = true;
  if (task) drawPreviewSandbox(task);
  const fb = $("previewFeedback");
  fb.hidden = false;
  fb.textContent = "Empaquetando artefactos y desplegando servicio privado en Google Cloud Run (15–30 s)…";
  try {
    const meta = await api(`tareas/${encodeURIComponent(selected)}/preview`, {method: "POST"});
    if (task && task.flujo) task.flujo.preview = meta;
    lastDetail = "";
    fb.textContent = `Sandbox activo en Cloud Run (${meta.motor_detectado || meta.service_name}). Ya puedes abrir la aplicación, la Consola API o probarla aquí mismo.`;
    if (task) {
      drawPreviewSandbox(task);
      $("embedTargetSelect").value = (meta.tipo === "api") ? "console" : "app";
      $("previewEmbedWrap").hidden = false;
      $("previewIframe").src = currentEmbedUrl(meta);
      label("toggleEmbedPreviewBtn", "Ocultar vista");
    }
  } catch (err) {
    fb.textContent = "No se pudo desplegar el sandbox: " + err.message;
  } finally {
    previewBusy = false;
    if (task) drawPreviewSandbox(task);
  }
};

$("toggleEmbedPreviewBtn").onclick = () => {
  const prev = task?.flujo?.preview;
  if (!prev || prev.estado !== "activo") return;
  const mostrar = $("previewEmbedWrap").hidden;
  $("previewEmbedWrap").hidden = !mostrar;
  if (mostrar) {
    if (!$("previewIframe").getAttribute("src")) {
      $("embedTargetSelect").value = (prev.tipo === "api") ? "console" : "app";
      $("previewIframe").src = currentEmbedUrl(prev);
    }
  } else {
    $("previewIframe").removeAttribute("src");
  }
  label("toggleEmbedPreviewBtn", mostrar ? "Ocultar vista" : "Vista integrada");
};

$("embedTargetSelect").onchange = () => {
  const prev = task?.flujo?.preview;
  if (!prev || prev.estado !== "activo" || $("previewEmbedWrap").hidden) return;
  $("previewIframe").src = currentEmbedUrl(prev);
};

$("reloadEmbedPreviewBtn").onclick = () => {
  const prev = task?.flujo?.preview;
  if (!prev || prev.estado !== "activo") return;
  const base = currentEmbedUrl(prev);
  if (base) $("previewIframe").src = base + (base.includes("?") ? "&" : "?") + "_t=" + Date.now();
};

$("destroyPreviewBtn").onclick = async () => {
  if (!selected || previewBusy) return;
  previewBusy = true;
  if (task) drawPreviewSandbox(task);
  const fb = $("previewFeedback");
  fb.hidden = false;
  fb.textContent = "Eliminando servicio en Google Cloud Run y limpiando blobs en GCS…";
  try {
    const res = await api(`tareas/${encodeURIComponent(selected)}/preview`, {method: "DELETE"});
    if (task && task.flujo) task.flujo.preview = {...(task.flujo.preview || {}), ...res};
    lastDetail = "";
    $("previewEmbedWrap").hidden = true;
    $("previewIframe").removeAttribute("src");
    fb.textContent = "Sandbox destruido y artefactos temporales limpiados en Google Cloud.";
  } catch (err) {
    fb.textContent = "No se pudo destruir el sandbox: " + err.message;
  } finally {
    previewBusy = false;
    if (task) drawPreviewSandbox(task);
  }
};

function drawFiles(item) {
  const paths = item.archivos || [];
  const approved = item.status === "completada" && item.veredicto === "APROBADO";
  $("fileBadge").hidden = !paths.length;
  label("fileBadge", String(paths.length));
  label("filesTitle", approved ? "Entregables verificados (SHA-256)" : paths.length ? "Borradores retenidos" : "Sin archivos publicados aún");
  $("draft").hidden = approved || !paths.length;
  $("archiveAllDriveBtn").hidden = !paths.length;

  const key = JSON.stringify([item.id, item.flujo?.turno, paths, approved]);
  if ($("files").dataset.key === key) return;
  $("files").dataset.key = key;
  $("driveFeedback").hidden = true;
  $("inlineFilePreviewWrap").hidden = true;

  $("analysisText").hidden = true;
  if (item.flujo?.modo === "audio" && paths.includes("analisis.txt")) {
    fetch("/api/tareas/" + encodeURIComponent(item.id) + "/archivo/analisis.txt", {cache: "no-store"})
      .then(res => res.ok ? res.text() : Promise.reject())
      .then(text => {
        if ($("files").dataset.key !== key) return;
        label("analysisText", text);
        $("analysisText").hidden = false;
      }).catch(() => {});
  }

  $("previewError").hidden = true;
  const preview = $("preview");
  preview.hidden = true;
  preview.removeAttribute("src");
  if (item.flujo?.modo === "imagen" && paths.includes("imagen.png")) {
    preview.onload = () => { preview.hidden = false; };
    preview.onerror = () => { $("previewError").hidden = false; };
    preview.src = "/api/tareas/" + encodeURIComponent(item.id) + "/imagen";
  }

  const entregas = item.flujo?.entregas || {};
  const buildFileRow = path => {
    const row = node("div", "fileRow");
    const left = node("div", "fileMain");
    const sha = entregas[path]?.sha256 ? ` · sha256:${entregas[path].sha256.slice(0, 8)}` : "";
    left.append(icon("file"), node("span", "", path), node("small", "meta", sha));

    const actions = node("div", "fileActions");
    if (/\.(?:txt|md|py|js|mjs|ts|tsx|json|csv|tsv|html|css|sql|sh|yaml|yml|toml|xml)$/i.test(path)) {
      const pBtn = node("button", "outline smallBtn", "Ver");
      pBtn.type = "button";
      pBtn.onclick = () => previewTextFile(item.id, path);
      actions.append(pBtn);
    }
    const dBtn = node("button", "outline smallBtn", "Drive 30 TB");
    dBtn.type = "button";
    dBtn.onclick = () => archiveToDrive(path);

    const dl = node("a", "outline smallBtn");
    dl.href = "/api/tareas/" + encodeURIComponent(item.id) + "/archivo/" + path.split("/").map(encodeURIComponent).join("/");
    dl.download = path.split("/").pop();
    dl.append(icon("download"), node("span", "", "Descargar"));
    actions.append(dBtn, dl);
    row.append(left, actions);
    return row;
  };

  const explicitPrimary = item.flujo?.producto_principal && paths.includes(item.flujo.producto_principal)
    ? item.flujo.producto_principal
    : paths.find(p => !p.includes("/") && /\.(?:pdf|xlsx|docx|pptx|mp4)$/i.test(p)) || "";

  const nodesOut = [];
  if (explicitPrimary) {
    const extUpper = explicitPrimary.split(".").pop().toUpperCase();
    const hero = node("div", "primaryProductCard");
    const info = node("div", "primaryProductInfo");
    const badge = node("span", "primaryProductKicker", "★ Producto Final Terminado · Listo para usar, imprimir o vender");
    const titleTxt = item.flujo?.titulo_producto ? `${item.flujo.titulo_producto} (${explicitPrimary})` : explicitPrimary;
    const g2p = item.flujo?.g2_producto;
    const subTxt = g2p?.paginas
      ? `${g2p.paginas} páginas ilustradas verificadas · Formato comercial 21.6 × 21.6 cm (0 jerga técnica)`
      : `Archivo principal verificado (${extUpper})`;
    info.append(badge, node("strong", "primaryProductTitle", titleTxt), node("span", "meta", subTxt));

    const heroActions = node("div", "primaryProductActions");
    const mainDl = node("a", "action smallBtn");
    mainDl.href = "/api/tareas/" + encodeURIComponent(item.id) + "/archivo/" + explicitPrimary.split("/").map(encodeURIComponent).join("/");
    mainDl.download = explicitPrimary.split("/").pop();
    mainDl.append(icon("download"), node("span", "", `Descargar Producto Final (.${extUpper})`));

    const driveMain = node("button", "outline smallBtn", "Drive 30 TB");
    driveMain.type = "button";
    driveMain.onclick = () => archiveToDrive(explicitPrimary);
    heroActions.append(mainDl, driveMain);
    hero.append(info, heroActions);
    nodesOut.push(hero);

    const restPaths = paths.filter(p => p !== explicitPrimary);
    if (restPaths.length) {
      if (item.flujo?.corrida_empresa_id) {
        const det = node("details", "auxFilesDetails");
        const sum = node("summary", "", `Archivos complementarios, láminas e ingeniería del estudio (${restPaths.length})`);
        const box = node("div", "auxFilesBody");
        box.append(...restPaths.map(buildFileRow));
        det.append(sum, box);
        nodesOut.push(det);
      } else {
        nodesOut.push(...restPaths.map(buildFileRow));
      }
    }
  } else {
    nodesOut.push(...paths.map(buildFileRow));
  }

  $("files").replaceChildren(...nodesOut);

  setupDiffControls(item);
}

// Comparador LCS de Diffs entre turnos
function computeUnifiedDiff(oldText, newText, labelA, labelB) {
  const a = oldText.split("\n");
  const b = newText.split("\n");
  if (a.length * b.length > 400000) {
    return [{cls: "diffHdr", text: `--- ${labelA} (${a.length} líneas)\n+++ ${labelB} (${b.length} líneas)\nArchivo extenso: comparación resumida por tamaño.`}];
  }
  const n = a.length, m = b.length;
  const dp = Array.from({length: n + 1}, () => new Int32Array(m + 1));
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
    }
  }
  const out = [
    {cls: "diffHdr", text: `--- ${labelA}`},
    {cls: "diffHdr", text: `+++ ${labelB}`}
  ];
  let i = 0, j = 0, changes = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) {
      out.push({cls: "", text: "  " + a[i]});
      i++; j++;
    } else if (dp[i + 1][j] >= dp[i][j + 1]) {
      out.push({cls: "diffDel", text: "- " + a[i++]});
      changes++;
    } else {
      out.push({cls: "diffAdd", text: "+ " + b[j++]});
      changes++;
    }
  }
  while (i < n) { out.push({cls: "diffDel", text: "- " + a[i++]}); changes++; }
  while (j < m) { out.push({cls: "diffAdd", text: "+ " + b[j++]}); changes++; }
  if (!changes) return [{cls: "diffHdr", text: `Sin diferencias entre ${labelA} y ${labelB}.`}];
  return out;
}

function setupDiffControls(item) {
  const snaps = item.snapshots || [];
  const paths = (item.archivos || []).filter(p => /\.(?:txt|md|py|js|mjs|ts|tsx|json|csv|html|css|sql|sh|yaml|yml|toml)$/i.test(p));
  $("diffCard").hidden = snaps.length < 2 || !paths.length;
  if ($("diffCard").hidden) return;

  const fSel = $("diffFileSelect");
  fSel.replaceChildren(...paths.map(p => new Option(p, p)));
  const bSel = $("diffBaseTurn");
  const tSel = $("diffTargetTurn");
  bSel.replaceChildren(...snaps.map(s => new Option("Turno " + s.turno, String(s.turno))));
  tSel.replaceChildren(...snaps.map(s => new Option("Turno " + s.turno, String(s.turno))));
  if (snaps.length >= 2) {
    bSel.value = String(snaps[snaps.length - 2].turno);
    tSel.value = String(snaps[snaps.length - 1].turno);
  }
}

$("runDiffBtn").onclick = async () => {
  const file = $("diffFileSelect").value;
  const tA = $("diffBaseTurn").value;
  const tB = $("diffTargetTurn").value;
  if (!file || !tA || !tB) return;
  try {
    const encPath = file.split("/").map(encodeURIComponent).join("/");
    const [rA, rB] = await Promise.all([
      fetch(`/api/tareas/${encodeURIComponent(selected)}/turnos/${tA}/archivo/${encPath}`),
      fetch(`/api/tareas/${encodeURIComponent(selected)}/turnos/${tB}/archivo/${encPath}`)
    ]);
    const txtA = rA.ok ? await rA.text() : "(no existía en turno " + tA + ")";
    const txtB = rB.ok ? await rB.text() : "(ausente en turno " + tB + ")";
    const lines = computeUnifiedDiff(txtA, txtB, `${file} (Turno ${tA})`, `${file} (Turno ${tB})`);
    $("diffOutput").replaceChildren(...lines.map(l => node("span", l.cls, l.text + "\n")));
  } catch (err) {
    label("diffOutput", "Error calculando diff: " + err.message);
  }
};

function durationText(value) {
  const seconds = Math.round(Number(value));
  if (value == null || !Number.isFinite(seconds) || seconds < 0) return "";
  return Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
}

function drawMedia(flow) {
  label("taskMode", modeLabels[flow.modo] || "Automático");
  const output = typeof flow.salida === "string" ? flow.salida : "";
  $("outputCard").hidden = !flow.ejecucion;
  label("runtime", flow.ejecucion?.motor || "");
  if (flow.ejecucion?.motor) label("teleLane", flow.ejecucion.motor);
  label("output", output || "El programa terminó sin imprimir texto.");

  const aud = flow.audio;
  $("audioCard").hidden = !aud;
  label("audioLength", durationText(aud?.duracion));
  label("audioState", aud ? `${aud.motor || "Audio"} · ${aud.estado_transcripcion.replaceAll("_", " ")}` : "");
  $("transcriptPanel").hidden = !aud?.transcripcion;
  label("transcript", aud?.segmentos?.length
    ? aud.segmentos.map(s => "[" + durationText(s.inicio) + " – " + durationText(s.fin) + "]  " + s.texto).join("\n")
    : aud?.transcripcion || "");
}

function drawEvents(events) {
  $("eventsCard").hidden = !events.length;
  label("eventCount", String(events.length));
  if (events.length) {
    const lastModel = events[events.length - 1].model;
    if (lastModel) label("teleModel", lastModel);
  }
  $("events").replaceChildren(...events.map(event => {
    const row = node("div", "event");
    const title = node("div", "sectionTop");
    title.append(
      node("strong", "", event.stage),
      node("span", "pill " + (tones[event.status] || ""), stateNames[event.status] || event.status)
    );
    const price = event.cost == null ? "Incluido en cuota / créditos" : "USD " + Number(event.cost).toFixed(5);
    const duration = event.duration == null ? "" : Number(event.duration).toFixed(1) + " s";
    row.append(title, node("div", "meta", [
      event.model,
      event.modelo_real !== event.model && event.modelo_real,
      roleNames[event.categoria] || event.categoria,
      duration,
      price
    ].filter(Boolean).join(" · ")));
    if (event.motivo) row.append(node("p", "", event.motivo));
    if (event.detail) row.append(node("p", "notice", event.detail));
    return row;
  }));
}

function drawMessages(items) {
  $("messages").replaceChildren(...items.map(item => {
    const row = node("article", "message");
    row.append(node("strong", "meta", "Turno " + item.turno + " · Tú"), node("p", "", item.contenido));
    return row;
  }));
}

function drawTests(flow) {
  const results = [...(flow.pruebas || []), ...(flow.pruebas_independientes || [])];
  $("testBadge").hidden = !results.length;
  label("testBadge", String(results.length));
  label("testsSummary", results.length
    ? results.map(r => r.ok === true ? "Verde" : r.ok === false ? "Fallo" : "Sin evidencia").join(" · ")
    : "No se ejecutaron suites en este turno.");
  if (!results.length) {
    $("tests").replaceChildren(node("p", "meta", "Las suites Python/Node/SQL y los inspectores deterministas G2 aparecerán aquí cuando la tarea las ejecute."));
    return;
  }
  $("tests").replaceChildren(...results.map(result => {
    const row = node("div", "testResult");
    const state = result.ok === true ? "Superada" : result.ok === false ? "Fallo detectado" : "No concluyente";
    const origen = result.origen === "independiente" ? "Verificador independiente G2 · " : "Suite del proyecto · ";
    row.append(node("strong", "", origen + (result.patron || result.comando_id || "Ejecución") + " · " + state));
    if (result.motor) label("teleLane", result.motor);
    const meta = [
      result.motor,
      result.categoria,
      Number.isInteger(result.pruebas_descubiertas) ? result.pruebas_descubiertas + " descubiertos" : "",
      Number.isInteger(result.pruebas_ejecutadas) ? result.pruebas_ejecutadas + " ejecutados" : "",
      Array.isArray(result.artefactos) && result.artefactos.length ? result.artefactos.length + " artefactos inspeccionados" : ""
    ].filter(Boolean).join(" · ");
    if (meta) row.append(node("p", "meta", meta));
    row.append(node("pre", "", result.ok === false ? result.error : result.salida || result.error || "Sin salida"));
    const evidencias = result.evidencias || [];
    if (evidencias.length) {
      const links = node("div", "evidenceLinks");
      for (const evidencia of evidencias) {
        const link = node("a", "outline smallBtn", evidencia.ruta);
        link.href = "/api/tareas/" + encodeURIComponent(selected) + "/evidencias/" + result.turno + "/" + result.ronda + "/" + encodeURIComponent(result.origen || "productor") + "/" + evidencia.ruta.split("/").map(encodeURIComponent).join("/");
        link.download = evidencia.ruta.split("/").pop();
        links.append(link);
      }
      row.append(links);
    }
    return row;
  }));
}

function drawVersions(data) {
  const snapshots = data.snapshots || [];
  $("versionsCard").hidden = !snapshots.length;
  label("versionCount", String(snapshots.length));
  if ($("versions").dataset.task !== data.id) {
    $("versions").dataset.task = data.id;
    $("versionFiles").replaceChildren();
  }
  $("versions").replaceChildren(...snapshots.map(snapshot => {
    const button = node("button", "outline version", "Turno " + snapshot.turno + " · " + (stateNames[snapshot.status] || snapshot.status));
    button.type = "button";
    button.onclick = () => showVersion(snapshot.turno);
    return button;
  }));
}

async function showVersion(turno) {
  try {
    const data = await api("tareas/" + encodeURIComponent(selected) + "/turnos/" + turno);
    const allPaths = [...new Set([...(data.entregas || []), ...(data.archivos || [])])];
    const links = allPaths.map(path => {
      const link = node("a", "outline smallBtn", path);
      link.href = "/api/tareas/" + encodeURIComponent(selected) + "/turnos/" + turno + "/archivo/" + path.split("/").map(encodeURIComponent).join("/");
      link.download = path.split("/").pop();
      return link;
    });
    const wrap = node("div", "evidenceLinks");
    wrap.append(...links);
    $("versionFiles").replaceChildren(node("h3", "", "Instantánea del turno " + turno), wrap);
  } catch (error) {
    notice(error.message);
  }
}

function drawTask(data) {
  const key = JSON.stringify(data);
  const changedTask = !task || task.id !== data.id;
  if (lastDetail === key) return;
  lastDetail = key;
  task = data;
  const flow = data.flujo || {};

  if (flow.g0 && !diagnosticSignals.length) {
    diagnosticSignals.push(`G0: ${flow.g0.estado}`);
    if (flow.g0.contiene_sensibles) diagnosticSignals.push("PII protegida");
    renderSignalsAndGates();
  }

  drawMedia(flow);
  updatePipelineStepper(data);
  startStopwatch(data.created);

  $("origin").hidden = !flow.origen;
  if (flow.origen) $("origin").href = taskHash(flow.origen);
  label("request", data.request);
  $("request").hidden = Boolean(data.mensajes?.length);
  drawMessages(data.mensajes || []);
  drawTests(flow);
  drawVersions(data);

  const mem = flow.memoria || {};
  label("memoryInfo", mem.embeddings ? "Memoria híbrida: " + mem.embeddings.replaceAll("_", " ") : "Memoria híbrida FTS + pgvector");

  const date = new Date(data.created * 1000);
  label("when", fmtDay.format(date) + " · " + fmtTime.format(date));
  $("when").dateTime = date.toISOString();
  $("status").className = "pill " + (tones[data.status] || "");
  label("status", stateNames[data.status] || data.status);
  label("stage", data.stage || "");

  $("cancelBtn").hidden = !running(data);
  $("error").hidden = !data.error;
  label("error", data.error || "");
  $("resume").hidden = !data.reanudable || !["error", "interrumpida"].includes(data.status);
  $("retry").hidden = !["error", "interrumpida", "rechazada", "incierta", "bloqueada"].includes(data.status);
  $("edit").hidden = running(data);
  $("exportOtelLink").href = `/api/tareas/${encodeURIComponent(data.id)}/otel`;
  $("exportOtelLink").download = `or27-otel-${data.id}.json`;

  drawSteps(data.plan || []);
  $("criteria").hidden = !flow.criterios?.length;
  $("criteriaList").replaceChildren(...(flow.criterios || []).map(item => node("li", "", item)));
  drawFiles(data);
  drawPreviewSandbox(data);
  if (data.finops && data.finops.operaciones > 0) {
    label(
      "teleQuota",
      `API Eq. $${Number(data.finops.api_equivalente_usd || 0).toFixed(4)} · ${Number(data.finops.total_tokens || 0).toLocaleString("es-MX")} tok (Neto $${Number(data.finops.desembolso_neto_usd || 0).toFixed(2)})`
    );
  }

  const reviews = flow.dictamenes || [];
  const latest = data.review && reviews.at(-1);
  const previous = reviews.length > 1 || (!data.review && reviews.length) ? reviews[0] : null;
  const content = review => [review.evidencia, review.cambios].filter(Boolean).join("\n\n");
  $("reviewCard").hidden = !data.review && !previous;
  $("review").hidden = !data.review;
  $("verdict").className = "pill " + (tones[data.veredicto] || "");
  $("verdict").hidden = !data.veredicto;
  label("verdict", data.veredicto || "");
  label("reviewedBy", latest ? "Revisión " + reviews.length + " · " + latest.revisor : "");
  label("review", latest ? content(latest) : data.review || "");
  $("previous").hidden = !previous;
  label("previousText", previous ? previous.veredicto + " · " + previous.revisor + "\n\n" + content(previous) : "");

  drawEvents(data.eventos || []);
  $("detail").hidden = false;
  $("chatForm").hidden = !data.flujo;
  resizeChat();

  if (changedTask || (running(data) && !eventSource)) {
    connectSSE(data.id);
  }
}

$("cancelBtn").onclick = async () => {
  if (!selected || !running(task)) return;
  $("cancelBtn").disabled = true;
  try {
    await api(`tareas/${encodeURIComponent(selected)}/cancelar`, {method: "POST"});
    await refresh();
  } catch (err) {
    notice(err.message);
  } finally {
    $("cancelBtn").disabled = false;
  }
};

// Catálogo de inventario IA
const modelState = model => model.activo ? "active" : model.reserva ? "reserve" : "other";
const filterLabels = {active: "Activo", reserve: "En reserva", other: "Fuera de selección"};
const normalize = text => String(text).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

function describeModel(model) {
  const row = node("details");
  const summary = node("summary");
  const availability = modelState(model);
  const title = model.id + (model.perfil ? " · Perfil " + model.perfil : "");
  summary.append(
    node("span", "", title),
    node("span", "pill " + ({active: "ok", reserve: "wait"}[availability] || ""), filterLabels[availability])
  );
  const info = node("dl", "modelBody");
  function prop(name, value) {
    if (Array.isArray(value)) value = value.join(", ");
    if (value) info.append(node("dt", "", name), node("dd", "", value));
  }
  prop("Familia", model.familia);
  prop("Modelo canónico", model.canonico);
  prop("Evidencia", model.estado?.replaceAll("_", " "));
  prop("Modalidades", model.modalidades);
  prop("Contexto", model.contexto && model.contexto.toLocaleString("es-MX") + " tokens");
  prop("Prioridad por rol", Object.entries(model.prioridad || {}).map(([role, n]) => (roleNames[role] || role) + " " + n));
  const stats = model.historial;
  prop("Historial", stats?.intentos ? `${stats.intentos} intentos · ${stats.aprobados} aprobados · ${stats.errores} errores` : "Sin intentos registrados");
  prop("Notas", model.notas);
  row.append(summary, info);
  return row;
}

function drawCatalog() {
  if (!inventory) return;
  const query = normalize($("search").value.trim()).split(/\s+/);
  const filter = $("availability").value;
  const all = inventory.interfaces.flatMap(entry => entry.modelos);
  const count = all.filter(m => m.activo).length;
  const reserva = all.filter(m => m.reserva).length;
  label("inventorySummary", `${inventory.interfaces.length} interfaces · ${all.length} perfiles · ${count} activos (incluyendo Google AI Ultra 20x) · ${reserva} en reserva`);
  const expanded = new Set(Array.from($("interfaces").querySelectorAll(".cli[open]"), row => row.dataset.id));
  const rows = [];
  let found = 0;
  for (const cli of inventory.interfaces) {
    const base = [cli.nombre, cli.comando, cli.id, cli.version, ...cli.capacidades].join(" ");
    const matches = model => {
      const text = normalize([base, model.id, model.canonico, model.estado, model.familia, model.notas, ...Object.keys(model.prioridad || {})].join(" "));
      return query.every(term => text.includes(term)) && (!filter || modelState(model) === filter);
    };
    const models = cli.modelos.filter(matches);
    if (cli.modelos.length && !models.length) continue;
    if (!cli.modelos.length && (filter || !query.every(term => normalize(base).includes(term)))) continue;
    const block = node("details", "panel cli");
    block.dataset.id = cli.id;
    block.open = Boolean(query[0] || filter || expanded.has(cli.id));
    const summary = node("summary");
    const caption = node("span", "caption", cli.nombre);
    caption.append(node("span", "meta", cli.comando + " · " + (cli.version || "Versión sin confirmar")));
    summary.append(
      node("span", "symbol", cli.id.slice(0, 2).toUpperCase()),
      caption,
      node("span", "meta", models.length === 1 ? "1 perfil" : models.length + " perfiles")
    );
    const tags = node("div", "chips");
    tags.append(...cli.capacidades.map(cap => node("span", "", cap)));
    block.append(summary, tags);
    for (const [name, title] of [[cli.ficha, "Ficha técnica"], [cli.pruebas_v3, "Registro de sonda"]]) {
      if (typeof name !== "string" || !name) continue;
      const link = node("a", "sheet", title + " (.md)");
      link.href = "/api/fichas/" + encodeURIComponent(name.replace(/\.md$/, ""));
      link.download = name.replace(/\.md$/, "") + ".md";
      block.append(link);
    }
    const table = node("div", "models");
    table.append(...models.map(describeModel));
    block.append(table);
    rows.push(block);
    found += models.length;
  }
  label("results", rows.length
    ? (query[0] || filter ? `${found} perfiles coinciden con el filtro.` : "Perfiles verificados con herramientas deshabilitadas y aislamiento de credenciales.")
    : "Sin coincidencias.");
  $("interfaces").replaceChildren(...rows);
}
$("search").oninput = $("availability").onchange = drawCatalog;

function schedule() {
  clearTimeout(timer);
  if (document.hidden) return;
  const active = lostConnection || running(task) || recent.some(running);
  // Con SSE activo el sondeo de respaldo es ligero (6s activo, 20s reposo)
  timer = setTimeout(refresh, active ? (eventSource ? 6000 : 2500) : 20000);
}

async function refresh() {
  const activeRoute = routeId;
  const list = loadList();
  if (selected && !detailCall) {
    detailCall = new AbortController();
    try {
      const data = await api("tareas/" + encodeURIComponent(selected), {signal: detailCall.signal});
      if (activeRoute !== routeId) return;
      drawTask(data);
      if ($("notice").dataset.retrying) {
        notice("");
        delete $("notice").dataset.retrying;
      }
    } catch (error) {
      if (activeRoute !== routeId || error.name === "AbortError") return;
      $("notice").dataset.retrying = "1";
      notice(error.message, refresh);
    } finally {
      if (activeRoute === routeId) {
        detailCall = null;
        $("loading").hidden = true;
      }
    }
  }
  await list;
  if (activeRoute === routeId) schedule();
}

async function loadCatalog() {
  const activeRoute = routeId;
  try {
    const [data, health] = await Promise.all([api("inventario"), api("salud").catch(() => null)]);
    if (activeRoute !== routeId) return;
    inventory = data;
    if (health) {
      label("healthApproval", `${((health.tareas?.tasa_aprobacion || 0) * 100).toFixed(1)} % (${health.tareas?.total_muestra || 0} tareas)`);
      label("healthAbstain", `${((health.tareas?.tasa_abstencion_incierto || 0) * 100).toFixed(1)} %`);
      label("healthLatency", `${health.modelos?.latencia_p50_s || 0}s / ${health.modelos?.latencia_p95_s || 0}s`);
      label("healthStrategies", `${(health.estrategias || []).length} plugins · ${health.finops_gcp?.proyecto || "GCP"}`);
    }
    drawCatalog();
    $("catalog").hidden = false;
  } catch (error) {
    if (activeRoute === routeId) notice(error.message, route);
  } finally {
    if (activeRoute === routeId) $("loading").hidden = true;
  }
}

function fmtUsd(val) {
  return "$" + Number(val || 0).toFixed(4) + " USD";
}

function renderFinOpsTable(headers, rowsNodes, emptyText) {
  if (!rowsNodes.length) return node("p", "meta", emptyText);
  const table = node("table", "finopsTable");
  const thead = node("thead");
  const trH = node("tr");
  for (const h of headers) trH.append(node("th", "", h));
  thead.append(trH);
  const tbody = node("tbody");
  tbody.append(...rowsNodes);
  table.append(thead, tbody);
  return table;
}

function updateBudgetBar(fillId, textId, info) {
  const gasto = Number(info?.gasto_usd || 0);
  const lim = Number(info?.limite_usd || 1);
  const rest = Number(info?.restante_usd || 0);
  const pct = Math.min(100, Math.max(0, (gasto / Math.max(0.01, lim)) * 100));
  label(textId, `${fmtUsd(gasto)} de $${lim.toFixed(2)} USD (${pct.toFixed(1)}% · restante $${rest.toFixed(2)} USD)`);
  const fill = $(fillId);
  fill.style.width = pct.toFixed(1) + "%";
  fill.className = "budgetFill" + (pct >= 100 ? " bad" : pct >= 80 ? " warn" : "");
}

function drawFinOps(data) {
  const cat = data.catalogo || {};
  label("finopsCatalogMeta", `Catálogo v${cat.version || "—"} (${cat.fecha_vigencia || "—"}) · Fuente oficial Vertex AI Pricing · Esquema FOCUS 1.1`);
  label("finopsTodayUsd", `${fmtUsd(data.hoy?.api_equivalente_usd)} (${Number(data.hoy?.total_tokens || 0).toLocaleString("es-MX")} tok)`);
  label("finopsMonthUsd", `${fmtUsd(data.mes?.api_equivalente_usd)} (Neto $${Number(data.mes?.desembolso_neto_usd || 0).toFixed(2)})`);
  label("finopsUltraSavings", fmtUsd(data.mes?.ahorro_ultra_usd));
  const eu = data.economia_unitaria || {};
  label("finopsUnitCost", `${fmtUsd(eu.costo_promedio_tarea_aprobada_usd)} (${eu.tareas_aprobadas || 0}/${eu.tareas_con_costo || 0} aprob.)`);

  const pres = data.presupuesto || {};
  const pol = pres.politica || {};
  const activo = pres.modo_finops === "aplicacion_activa";
  $("finopsPolicyStatus").className = "pill " + (activo ? "wait" : "ok");
  label("finopsPolicyStatus", activo ? "Enforcement activo · Degrada 80% / Corta 100%" : "Simulación paralela · Ultra 100% libre");
  $("finopsModeSelect").value = pres.modo_finops || "simulacion_paralela";
  if (pol.tarea_max_api_usd) $("finopsTaskCapInput").value = Number(pol.tarea_max_api_usd).toFixed(2);
  if (pol.diario_proyecto_max_api_usd) $("finopsDailyCapInput").value = Number(pol.diario_proyecto_max_api_usd).toFixed(2);

  updateBudgetBar("finopsDailyBarFill", "finopsDailyBarText", pres.niveles?.diario_proyecto);
  updateBudgetBar("finopsMonthlyBarFill", "finopsMonthlyBarText", pres.niveles?.mensual_global);

  const fed = data.federacion_suscripciones || {};
  const bolsas = fed.bolsas_creditos_mensuales || {};
  const guardas = fed.guardas || {};
  const subRows = [
    ...(fed.suscripciones || []).map(s => {
      const tr = node("tr");
      tr.append(
        node("td", "", s.nombre || s.id),
        node("td", "", "Suscripción plana ($0 neto)"),
        node("td", "numCell", String(s.operaciones || 0)),
        node("td", "numCell", Number(s.total_tokens || 0).toLocaleString("es-MX")),
        node("td", "numCell", fmtUsd(s.ahorro_usd))
      );
      return tr;
    }),
    ...[
      ["Bolsa Créditos Google Cloud ($100/mes)", `Consumido ${fmtUsd(bolsas.gcp_100usd?.consumido_usd)} / $100.00`, "Crédito activo"],
      ["Bolsa Créditos Anthropic API ($100/mes · Citations/Batch)", `Consumido ${fmtUsd(bolsas.anthropic_api_100usd?.consumido_usd)} / tope duro $${Number(bolsas.anthropic_api_100usd?.tope_preventivo_usd || 95).toFixed(2)}`, "Tope preventivo $95"],
      ["Bolsa Créditos OpenAI API ($200/mes · Responses/Batch)", `Consumido ${fmtUsd(bolsas.openai_api_200usd?.consumido_usd)} / tope duro $${Number(bolsas.openai_api_200usd?.tope_preventivo_usd || 190).toFixed(2)}`, "Tope preventivo $190"],
      ["Bolsa Kaggle AI Models ($100/mes · $10/día) + GPU/TPU", `Hoy ${fmtUsd(bolsas.kaggle_ai_models_100usd?.consumido_hoy_usd)}/$10 · Mes ${fmtUsd(bolsas.kaggle_ai_models_100usd?.consumido_usd)}/$${Number(bolsas.kaggle_ai_models_100usd?.tope_preventivo_usd || 95).toFixed(0)} · GPU ${Number(guardas.kaggle_computo?.gpu_t4x2?.usadas_7d_horas || 0).toFixed(1)}/30h · TPU ${Number(guardas.kaggle_computo?.tpu_v5e8?.usadas_7d_horas || 0).toFixed(1)}/20h`, (guardas.kaggle_computo?.gpu_t4x2?.en_guarda_preventiva || guardas.kaggle_computo?.tpu_v5e8?.en_guarda_preventiva) ? "Guarda activa" : "NO-LINK · 429.5 GB Priv."],
      ["Bolsa Modal Serverless GPU ($30/mes · <2 s T4/L4/A100/H100/B200)", `Consumido ${fmtUsd(bolsas.modal_starter_30usd?.consumido_usd)} / tope duro $${Number(bolsas.modal_starter_30usd?.tope_preventivo_usd || 28).toFixed(2)} ($30.00 gratis)`, "Tope $28 · block_network=True"],
      ["Neon Serverless Postgres ($0/mes sin tarjeta · 100 Proyectos · 100 CU-h)", "Branching Copy-on-Write <340 ms por App Full-Stack + Neon Auth / S3 / Realtime + MCP", "Guarda 85 CU-h · 8 ramas"],
      ["Upstash Serverless Redis + QStash ($0/mes SIN tarjeta)", "Redis HTTPS (500k cmd/mes) + Colas/Cron HTTP QStash (1,000 msg/día) + MCP oficial", "Guarda 450k cmd · 900 msg/d"],
      ["Bolsa Deepgram Nova-3 + Aura-2 ($200 USD SIN caducidad ni tarjeta)", `Consumido acum. ${fmtUsd(bolsas.deepgram_200usd_sin_caducidad?.consumido_acumulado_usd)} / tope duro $${Number(bolsas.deepgram_200usd_sin_caducidad?.tope_preventivo_usd || 190).toFixed(2)} ($200.00 gratis)`, "Tope $190 · 250 MiB / 4 h"],
      ["Oráculo Simbólico Wolfram|Alpha LLM API ($0/mes · 2,000 llamadas/mes)", `Mes: ${Number(guardas.wolfram_alpha?.usadas_mes || 0)} / guarda ${Number(guardas.wolfram_alpha?.tope_preventivo_mes || 1850)} (${Number(guardas.wolfram_alpha?.limite_free_mes || 2000)} gratis · P1 MCP + G2-Math)`, guardas.wolfram_alpha?.en_guarda_preventiva ? "Guarda activa" : "Guarda 1,850/2,000"],
      ["Groq Cloud LPU ($0/mes SIN tarjeta · Prompt Guard 2 + Whisper Turbo)", `Hoy PG2: ${Number(guardas.groq_lpu?.prompt_guard_2?.usadas_hoy || 0)}/12,500 · Whisper: ${Math.round(Number(guardas.groq_lpu?.whisper_turbo?.segundos_usados_hoy || 0) / 60)}/420 min · Triaje: ${Number(guardas.groq_lpu?.triaje_lpu?.usadas_hoy || 0)}/900`, guardas.groq_lpu?.prompt_guard_2?.permitido === false ? "Guarda activa" : "<35 ms LPU ($0)"],
      ["Cerebras Wafer-Scale CS-3 ($0/mes SIN tarjeta · 1,000,000 tok/día)", `Hoy: ${Number(guardas.cerebras_cs3?.tokens_usados_hoy || 0).toLocaleString("es-MX")} / guarda ${Number(guardas.cerebras_cs3?.tope_preventivo_tokens_dia || 900000).toLocaleString("es-MX")} tok (1M gratis · Par ASIC Dual <-> Groq)`, guardas.cerebras_cs3?.permitido === false ? "Guarda activa" : "~2,000+ tok/s CS-3"],
      ["Tavily AI Search + Extract + MCP ($0/mes SIN tarjeta · 1,000 créditos/mes)", `Mes: ${Number(guardas.tavily_search?.creditos_usados_mes || 0)} / guarda ${Number(guardas.tavily_search?.tope_preventivo_creditos || 900)} (${Number(guardas.tavily_search?.creditos_mes_free || 1000)} gratis · P1 MCP)`, guardas.tavily_search?.permitido === false ? "Guarda activa" : "Guarda 900/1,000"],
      ["Cohere Cross-Encoder Rerank 5.0 Pro / 3.5 ($0/mes SIN tarjeta · 1,000 llamadas/mes)", `Mes: ${Number(guardas.cohere_rerank?.llamadas_usadas_mes || 0)} / guarda ${Number(guardas.cohere_rerank?.tope_preventivo_llamadas || 900)} (${Number(guardas.cohere_rerank?.llamadas_mes_free || 1000)} gratis · L3 pgvector+FTS+P1)`, guardas.cohere_rerank?.permitido === false ? "Guarda activa" : "Guarda 900/1,000"],
      ["FRED Reserva Federal de St. Louis ($0/mes SIN tarjeta · +800,000 series macro)", `Mes: ${Number(guardas.fred_macro?.llamadas_usadas_mes || 0).toLocaleString("es-MX")} / guarda ${Number(guardas.fred_macro?.tope_preventivo_llamadas || 45000).toLocaleString("es-MX")} (FEDFUNDS · SOFR · CPI · PCE · DGS10 · P1 MCP)`, guardas.fred_macro?.permitido === false ? "Guarda activa" : "<=90 rpm ($0)"],
      ["Tiingo Starter Market Data ($0/mes SIN tarjeta · OHLCV adjClose + IEX + Cripto)", `1h: ${Number(guardas.tiingo_market?.req_usadas_1h || 0)}/45 · Hoy: ${Number(guardas.tiingo_market?.req_usadas_hoy || 0)}/900 · Símbolos mes: ${Number(guardas.tiingo_market?.simbolos_unicos_mes || 0)}/450 (P1 MCP)`, guardas.tiingo_market?.permitido === false ? "Guarda activa" : "Guarda 45/h · 900/d · 450 tk"],
      ["NVIDIA NIM Developer GPU ($0/mes SIN tarjeta · Nemotron 3.5 120B VL + Laguna XS + VRP/cuOpt)", `Mes: ${Number(guardas.nvidia_nim?.llamadas_usadas_mes || 0)} / guarda ${Number(guardas.nvidia_nim?.tope_preventivo_llamadas || 900)} (${Number(guardas.nvidia_nim?.llamadas_mes_free || 1000)} gratis · <=36 rpm · P1 MCP)`, guardas.nvidia_nim?.permitido === false ? "Guarda activa" : "Guarda 900/1,000"],
      ["Bolsa E2B Firecracker <150 ms + Desktop Linux GUI ($100 USD Hobby SIN tarjeta)", `Consumido acum. ${fmtUsd(bolsas.e2b_hobby_100usd_unico?.consumido_acumulado_usd)} / tope duro $${Number(bolsas.e2b_hobby_100usd_unico?.tope_preventivo_usd || 90).toFixed(2)} ($100.00 gratis)`, "Tope $90 · allow_internet=False"],
      ["Conectores Fase 1 Costo-$0 Sin Cuenta (OSV.dev · SEC EDGAR · Macro/FX)", "Activos en G2-Sec y Perfil P1 (Banco Mundial · Tesoro EE. UU. · BCE FX · 0 llaves)", "5 APIs oficiales ($0)"],
      ["Guarda Grok Build / Mistral Vibe", `Grok 7d: ${fmtUsd(guardas.grok_semanal?.consumido_7d_api_eq_usd)} · Vibe mes: ${fmtUsd(guardas.mistral_vibe?.consumido_mes_api_eq_usd)} (${guardas.mistral_vibe?.mechanism || "auto"})`, guardas.grok_semanal?.en_guarda_preventiva || guardas.mistral_vibe?.en_guarda_preventiva ? "Guarda activa" : "Sano"]
    ].map(([nom, est, nota]) => {
      const tr = node("tr");
      tr.append(node("td", "", nom), node("td", "", est), node("td", "numCell", "—"), node("td", "numCell", "—"), node("td", "numCell", nota));
      return tr;
    })
  ];
  $("finopsSubscriptions").replaceChildren(
    renderFinOpsTable(["Suscripción / Bolsa de Créditos", "Régimen / Estado", "Llamadas", "Tokens", "Ahorro / Guarda"], subRows, "Cargando federación de 9 suscripciones…")
  );

  const modelRows = (data.por_modelo || []).map(m => {
    const tr = node("tr");
    tr.append(
      node("td", "monoCell", `${m.provider}:${m.model}`),
      node("td", "", m.familia || "—"),
      node("td", "numCell", String(m.operaciones)),
      node("td", "numCell", `${Number(m.input_tokens || 0).toLocaleString("es-MX")} / ${Number(m.output_tokens || 0).toLocaleString("es-MX")}`),
      node("td", "numCell", Number(m.cache_read_tokens || 0).toLocaleString("es-MX")),
      node("td", "numCell", fmtUsd(m.api_equivalente_usd)),
      node("td", "numCell", "$" + Number(m.desembolso_neto_usd || 0).toFixed(4))
    );
    return tr;
  });
  $("finopsByModel").replaceChildren(
    renderFinOpsTable(["Modelo", "Familia", "Llamadas", "Tokens In / Out", "Caché", "API Eq. (FOCUS List)", "Neto Real"], modelRows, "Aún no hay operaciones registradas en cost_ledger.")
  );

  const taskRows = (data.por_tarea || []).map(t => {
    const tr = node("tr");
    const tdLink = node("td");
    const a = node("a", "origin", t.titulo || t.task_id);
    a.href = taskHash(t.task_id);
    tdLink.append(a);
    tr.append(
      tdLink,
      node("td", "", t.tenant_id || "personal"),
      node("td", "", t.veredicto || stateNames[t.status] || t.status),
      node("td", "numCell", Number(t.total_tokens || 0).toLocaleString("es-MX")),
      node("td", "numCell", fmtUsd(t.api_equivalente_usd)),
      node("td", "numCell", fmtUsd(t.ahorro_ultra_usd))
    );
    return tr;
  });
  $("finopsByTask").replaceChildren(
    renderFinOpsTable(["Tarea", "Proyecto / Tenant", "Estado", "Tokens", "Costo API Eq.", "Ahorro Ultra 20x"], taskRows, "Sin tareas con consumo registrado todavía.")
  );

  const roleTenantRows = [
    ...(data.por_rol || []).map(r => {
      const tr = node("tr");
      tr.append(node("td", "", "Rol · " + (roleNames[r.agent_role] || r.agent_role)), node("td", "numCell", String(r.operaciones)), node("td", "numCell", Number(r.total_tokens || 0).toLocaleString("es-MX")), node("td", "numCell", fmtUsd(r.api_equivalente_usd)));
      return tr;
    }),
    ...(data.por_proyecto || []).map(p => {
      const tr = node("tr");
      tr.append(node("td", "", "Tenant · " + p.tenant_id), node("td", "numCell", String(p.operaciones)), node("td", "numCell", Number(p.total_tokens || 0).toLocaleString("es-MX")), node("td", "numCell", fmtUsd(p.api_equivalente_usd)));
      return tr;
    })
  ];
  $("finopsByRoleTenant").replaceChildren(
    renderFinOpsTable(["Dimensión (Rol / Centro de Costos)", "Operaciones", "Tokens", "Costo API Eq."], roleTenantRows, "Sin desglose por rol o tenant todavía.")
  );
}

async function loadFinOps() {
  const activeRoute = routeId;
  try {
    const data = await api("finops/resumen");
    if (activeRoute !== routeId) return;
    drawFinOps(data);
    $("finops").hidden = false;
  } catch (error) {
    if (activeRoute === routeId) notice(error.message, route);
  } finally {
    if (activeRoute === routeId) $("loading").hidden = true;
  }
}

$("finopsSavePolicyBtn").onclick = async () => {
  try {
    await api("finops/modo", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        modo_finops: $("finopsModeSelect").value,
        tarea_max_api_usd: Number($("finopsTaskCapInput").value || 2.5),
        diario_proyecto_max_api_usd: Number($("finopsDailyCapInput").value || 15.0)
      })
    });
    await loadFinOps();
  } catch (err) {
    notice(err.message);
  }
};

$("finopsResetPolicyBtn").onclick = async () => {
  try {
    await api("finops/modo", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({restablecer: true})
    });
    await loadFinOps();
  } catch (err) {
    notice(err.message);
  }
};

$("finopsReconcileBtn").onclick = async () => {
  $("finopsReconcileBtn").disabled = true;
  try {
    const rep = await api("finops/conciliacion?dias=30");
    $("finopsReconcileBox").hidden = false;
    label(
      "finopsReconcileBox",
      `Estado: ${rep.estado_conciliacion} · Dataset: ${rep.project_id}.${rep.dataset} (${rep.tabla_bigquery || "v_focus_1_1"})\n` +
      `OR27 GCP Bruto: $${Number(rep.or27_ledger?.gcp_bruto_usd || 0).toFixed(4)} USD · BigQuery BilledCost: $${Number(rep.bigquery_focus?.billed_cost_usd || 0).toFixed(4)} USD · EffectiveCost: $${Number(rep.bigquery_focus?.effective_cost_usd || 0).toFixed(4)} USD · Drift: ${rep.drift_pct}%\n` +
      `${rep.nota_arquitectura || ""}`
    );
  } catch (err) {
    notice(err.message);
  } finally {
    $("finopsReconcileBtn").disabled = false;
  }
};

/* =========================================================================
 * Guía Maestra Interactiva e Inventario de 128 Tipos de Tareas (#guia)
 * ========================================================================= */
const guideLaneNames = {
  auto: "Motor Multimodal",
  cloud_run_job: "Cloud Run Políglota",
  vertex_sandbox: "Vertex Sandbox",
  modal_gpu: "Modal GPU <3 s",
  e2b_sandbox: "E2B Firecracker <150 ms",
  colab_mcp: "Colab MCP GPU",
  kaggle_gpu: "Kaggle 2×T4 GPU",
  kaggle_tpu: "Kaggle TPU v5e-8"
};

function renderGuideDiagram(data) {
  const diagramas = data.diagramas || [];
  if (!diagramas.length) return;
  const actual = diagramas.find(d => d.id === guideActiveDiagramId) || diagramas[0];
  guideActiveDiagramId = actual.id;

  const tabs = $("guideDiagramTabs");
  tabs.replaceChildren();
  for (const diag of diagramas) {
    const btn = node("button", "guideDiagTab" + (diag.id === actual.id ? " active" : ""), diag.titulo);
    btn.type = "button";
    btn.setAttribute("role", "tab");
    btn.setAttribute("aria-selected", String(diag.id === actual.id));
    btn.onclick = () => {
      guideActiveDiagramId = diag.id;
      renderGuideDiagram(data);
    };
    tabs.append(btn);
  }

  label("guideDiagramTitle", actual.titulo);
  label("guideDiagramSubtitle", actual.subtitulo || "");
  $("guideDiagramCanvas").innerHTML = actual.svg || "";
  label("guideDiagramSummary", actual.resumen || "");

  const stepsBox = $("guideDiagramSteps");
  stepsBox.replaceChildren();
  for (const st of actual.etapas || []) {
    const card = node("div", "guideStageStep");
    card.append(node("strong", "", st.paso), node("p", "", st.detalle));
    stepsBox.append(card);
  }
}

function loadGuideTaskIntoComposer(tarea) {
  const promptText = tarea.prompt || "";
  const modo = tarea.modo || "auto";
  const carril = tarea.carril || "auto";
  const perfil = tarea.perfil_mcp || "P0";
  const g2Plus = Boolean(tarea.auditoria_profunda);
  const attachNote = tarea.adjunto_sugerido || "";

  const applyToComposer = () => {
    $("modoSelect").value = modo;
    $("carrilSelect").value = carril;
    $("perfilMcpSelect").value = perfil;
    $("auditoriaProfundaCheck").checked = g2Plus;
    if (modo !== "auto" || carril !== "auto" || perfil !== "P0" || g2Plus) {
      $("advancedOptions").open = true;
    }
    $("message").value = promptText;
    $("formError").hidden = true;
    if (attachNote) {
      label("modeHelp", `Plantilla ${tarea.codigo} cargada · Sugerencia: ${attachNote}.`);
    } else {
      label("modeHelp", `Plantilla ${tarea.codigo} (${tarea.titulo}) preconfigurada en carril ${guideLaneNames[carril] || carril} · Perfil ${perfil}.`);
    }
    resizeComposer();
    $("scroll").scrollTop = 0;
    $("message").focus();
  };

  if (location.hash === "#nueva") {
    applyToComposer();
  } else {
    window.addEventListener("hashchange", applyToComposer, {once: true});
    location.hash = "#nueva";
  }
}

function renderGuideCatalog() {
  const data = window.OR27_GUIA_MAESTRA;
  if (!data) return;

  const q = ($("guideSearchInput").value || "").trim().toLowerCase();
  const modeFilter = $("guideModeFilter").value;
  const laneFilter = $("guideLaneFilter").value;
  const profileFilter = $("guideProfileFilter").value;

  const nav = $("guideCategoryNav");
  nav.replaceChildren();
  const allChip = node("button", "guideCatChip" + (!guideActiveCatId ? " active" : ""), "Todas (16)");
  allChip.type = "button";
  allChip.onclick = () => {
    guideActiveCatId = "";
    renderGuideCatalog();
  };
  nav.append(allChip);

  for (const cat of data.categorias || []) {
    const chip = node("button", "guideCatChip" + (guideActiveCatId === cat.id ? " active" : ""));
    chip.type = "button";
    const num = node("span", "catNum", cat.numero);
    const shortName = cat.titulo.split(",")[0].split(":")[0];
    chip.append(num, document.createTextNode(shortName));
    chip.onclick = () => {
      guideActiveCatId = guideActiveCatId === cat.id ? "" : cat.id;
      renderGuideCatalog();
    };
    nav.append(chip);
  }

  const list = $("guideCategoriesList");
  list.replaceChildren();

  let visibleCats = 0;
  let visibleTasks = 0;
  const filteringActive = Boolean(q || modeFilter || laneFilter || profileFilter || guideActiveCatId);

  for (const cat of data.categorias || []) {
    if (guideActiveCatId && cat.id !== guideActiveCatId) continue;
    const catHaystack = `${cat.numero} ${cat.titulo} ${cat.resumen} ${cat.explicacion} ${cat.modelosDestacados}`.toLowerCase();
    const matchedTasks = (cat.tareas || []).filter(t => {
      if (modeFilter && t.modo !== modeFilter) return false;
      if (laneFilter && t.carril !== laneFilter) return false;
      if (profileFilter && t.perfil_mcp !== profileFilter) return false;
      if (!q) return true;
      if (catHaystack.includes(q)) return true;
      const taskText = `${t.codigo} ${t.titulo} ${t.subtipo} ${t.descripcion} ${t.entregables} ${(t.flujo || []).join(" ")} ${t.prompt}`.toLowerCase();
      return taskText.includes(q);
    });

    if (!matchedTasks.length) continue;
    visibleCats++;
    visibleTasks += matchedTasks.length;

    const details = node("details", "panel guideCategoryCard");
    details.open = filteringActive || visibleCats <= 2;

    const summary = node("summary");
    const badge = node("span", "guideCatIconBadge");
    badge.append(icon(cat.icono || "code"));

    const heading = node("div", "guideCatHeading");
    const titleRow = node("div", "guideCatTitleRow");
    titleRow.append(
      node("span", "guideCatNumber", `CAT ${cat.numero}`),
      node("h3", "", cat.titulo),
      node("span", "pill ok", `${matchedTasks.length} ${matchedTasks.length === 1 ? "tipo" : "tipos"}`)
    );
    heading.append(titleRow, node("p", "", cat.resumen));
    summary.append(badge, heading);

    const body = node("div", "guideCatBody");
    const metaRow = node("div", "guideCatMetaRow");
    for (const [k, v] of [
      ["Carril principal", cat.carrilIdeal],
      ["Perfil MCP", cat.perfilIdeal],
      ["Compuertas activas", cat.compuertas],
      ["Modelos ideales", cat.modelosDestacados]
    ]) {
      const item = node("div", "guideCatMetaItem");
      item.append(node("span", "", k), node("strong", "", v));
      metaRow.append(item);
    }
    body.append(metaRow, node("p", "guideCatExplain", cat.explicacion));

    const grid = node("div", "guideTaskGrid");
    for (const tarea of matchedTasks) {
      const card = node("article", "guideTaskCard");

      const top = node("div", "guideTaskTop");
      top.append(node("span", "guideTaskCode", `${tarea.codigo} · ${tarea.subtipo}`));

      const badges = node("div", "guideTaskBadges");
      badges.append(node("span", "guideMiniBadge", guideLaneNames[tarea.carril] || tarea.carril));
      const pClass = tarea.perfil_mcp === "P1" ? " p1" : tarea.perfil_mcp === "P2" ? " p2" : tarea.perfil_mcp === "P3" ? " p3" : "";
      badges.append(node("span", "guideMiniBadge" + pClass, tarea.perfil_mcp));
      if (tarea.requiere_preview) badges.append(node("span", "guideMiniBadge", "Preview /preview/{id}/"));
      if (tarea.auditoria_profunda) badges.append(node("span", "guideMiniBadge g2plus", "G2+ 4 Labs"));
      top.append(badges);

      const flowBar = node("div", "guideMicroFlow");
      (tarea.flujo || []).forEach((step, idx) => {
        if (idx > 0) flowBar.append(node("span", "guideMicroArrow", "→"));
        flowBar.append(node("span", "guideMicroStep", step));
      });

      const deliv = node("p", "guideTaskDeliverable");
      deliv.append(node("strong", "", "Entregable verificado: "), document.createTextNode(tarea.entregables || ""));

      card.append(top, node("h4", "", tarea.titulo), node("p", "guideTaskDesc", tarea.descripcion), flowBar, deliv);

      if (tarea.adjunto_sugerido) {
        card.append(node("p", "guideAttachNote", `Adjunto recomendado: ${tarea.adjunto_sugerido}`));
      }

      const promptBox = node("details", "guidePromptDetails");
      promptBox.append(
        node("summary", "", "Ver prompt de ejemplo listo para ejecutar"),
        node("pre", "guidePromptPreview", tarea.prompt)
      );
      card.append(promptBox);

      const actions = node("div", "guideTaskActions");
      const loadBtn = node("button", "action smallBtn", "Cargar en Componedor");
      loadBtn.type = "button";
      loadBtn.onclick = () => loadGuideTaskIntoComposer(tarea);

      const copyBtn = node("button", "outline smallBtn", "Copiar prompt");
      copyBtn.type = "button";
      copyBtn.onclick = async () => {
        try {
          await navigator.clipboard.writeText(tarea.prompt || "");
          copyBtn.textContent = "¡Copiado!";
          setTimeout(() => { copyBtn.textContent = "Copiar prompt"; }, 1400);
        } catch (_) {
          promptBox.open = true;
        }
      };
      actions.append(loadBtn, copyBtn);
      card.append(actions);
      grid.append(card);
    }

    body.append(grid);
    details.append(summary, body);
    list.append(details);
  }

  if (!visibleTasks) {
    list.append(node("p", "panel meta", "No se encontraron tipos de tarea con los filtros seleccionados. Pulsa «Limpiar filtros» para ver el catálogo completo."));
  }

  label(
    "guideResultsCount",
    `Mostrando ${visibleCats} ${visibleCats === 1 ? "categoría" : "categorías"} y ${visibleTasks} ${visibleTasks === 1 ? "tipo de tarea ejecutable" : "tipos de tareas ejecutables"}`
  );
}

function initGuideView() {
  const data = window.OR27_GUIA_MAESTRA;
  if (!data) return;
  if (!guideInitialized) {
    guideInitialized = true;

    const kpiStrip = $("guideKpiStrip");
    kpiStrip.replaceChildren();
    for (const kpi of data.kpis || []) {
      const box = node("div", "teleItem");
      box.append(
        node("span", "teleLabel", kpi.etiqueta),
        node("strong", "", kpi.valor),
        node("span", "guideKpiDetail", kpi.detalle || "")
      );
      kpiStrip.append(box);
    }

    const flowsGrid = $("guideFlowsGrid");
    flowsGrid.replaceChildren();
    for (const fl of data.flujosOperativos || []) {
      const card = node("article", "guideFlowCard");
      const top = node("div", "guideFlowTop");
      top.append(node("strong", "", fl.titulo), node("span", "pill ok", fl.etiqueta));
      const ol = node("ol", "guideFlowSteps");
      (fl.pasos || []).forEach((p, idx) => {
        ol.append(node("li", "", `${idx + 1}. ${p}`));
      });
      card.append(top, ol, node("p", "guideFlowGuarantee", fl.garantia || ""));
      flowsGrid.append(card);
    }

    renderGuideDiagram(data);
    renderGuideCatalog();
    loadGuideMcpClientSnippets();
  }
}

function renderGuideMcpSnippet() {
  if (!guideMcpConfigs) return;
  let texto = "";
  if (guideMcpFormat === "codex") {
    texto = guideMcpConfigs.transporte_codex_toml?.config_toml || "";
  } else if (guideMcpFormat === "http") {
    texto = JSON.stringify(guideMcpConfigs.transporte_streamable_http?.config_json || {}, null, 2);
  } else if (guideMcpFormat === "cli") {
    texto = (guideMcpConfigs.transporte_stdio?.comando_claude_code || "") +
      "\n\n# Inspeccionar configuración completa desde terminal:\npython -X utf8 -B -m app.mcp_servidor --imprimir-config";
  } else {
    texto = JSON.stringify(guideMcpConfigs.transporte_stdio?.config_json || {}, null, 2);
  }
  label("guideMcpSnippet", texto);
  for (const btn of $("guideMcpTabs").querySelectorAll("button")) {
    btn.classList.toggle("active", btn.dataset.mcpFormat === guideMcpFormat);
  }
}

function loadGuideMcpClientSnippets() {
  api("mcp/clientes").then(cfg => {
    guideMcpConfigs = cfg;
    renderGuideMcpSnippet();
  }).catch(() => {
    label(
      "guideMcpSnippet",
      '{\n  "mcpServers": {\n    "or27": {\n      "command": "python",\n      "args": ["-X", "utf8", "-B", "-m", "app.mcp_servidor", "--stdio"]\n    }\n  }\n}'
    );
  });
}

$("guideMcpTabs").onclick = event => {
  const btn = event.target.closest("button[data-mcp-format]");
  if (!btn) return;
  guideMcpFormat = btn.dataset.mcpFormat || "stdio";
  renderGuideMcpSnippet();
};

$("guideCopyMcpConfigBtn").onclick = async () => {
  try {
    await navigator.clipboard.writeText($("guideMcpSnippet").textContent || "");
    $("guideCopyMcpConfigBtn").textContent = "¡Configuración copiada!";
    setTimeout(() => { $("guideCopyMcpConfigBtn").textContent = "Copiar configuración activa"; }, 1500);
  } catch (_) {}
};

$("guideSearchInput").oninput = renderGuideCatalog;
$("guideModeFilter").onchange = renderGuideCatalog;
$("guideLaneFilter").onchange = renderGuideCatalog;
$("guideProfileFilter").onchange = renderGuideCatalog;
$("guideResetFiltersBtn").onclick = () => {
  $("guideSearchInput").value = "";
  $("guideModeFilter").value = "";
  $("guideLaneFilter").value = "";
  $("guideProfileFilter").value = "";
  guideActiveCatId = "";
  renderGuideCatalog();
};
$("guideExpandAllBtn").onclick = () => {
  for (const d of $("guideCategoriesList").querySelectorAll("details.guideCategoryCard")) d.open = true;
};
$("guideCollapseAllBtn").onclick = () => {
  for (const d of $("guideCategoriesList").querySelectorAll("details.guideCategoryCard")) d.open = false;
};

const mobile = _HAS_DOM && typeof matchMedia === "function" ? matchMedia("(max-width: 900px)") : {matches: false};
function toggleMenu(show) {
  $("sidebar").classList.toggle("open", show);
  $("menu").setAttribute("aria-expanded", String(show));
  $("shade").hidden = !show;
  $("main").inert = show;
  if (show) $("close").focus();
  else if (mobile.matches) $("menu").focus();
}
$("menu").onclick = () => toggleMenu(true);
$("close").onclick = $("shade").onclick = () => toggleMenu(false);
mobile.onchange = () => toggleMenu(false);
if (_HAS_DOM) {
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && !$("shade").hidden) toggleMenu(false);
  });
}
$("skip").onclick = event => {
  event.preventDefault();
  $("main").focus();
};
$("sidebar").onclick = event => {
  const link = event.target.closest("a");
  if (!link) return;
  if (mobile.matches) toggleMenu(false);
  if (link.id === "new" && page === "welcome") $("message").focus();
};

function resetLiveTaskState() {
  closeSSE();
  clearInterval(stopwatchTimer);
  sseLastSeq = 0;
  sseRetryAttempt = 0;
  sseSeenSeqs.clear();
  consoleEntries = [];
  diagnosticSignals = [];
  pendingGates.clear();
  $("sandboxSubstate").hidden = true;
  $("liveTimer").hidden = true;
  $("previewSandboxCard").hidden = true;
  $("previewEmbedWrap").hidden = true;
  $("previewIframe").removeAttribute("src");
  $("previewFeedback").hidden = true;
  renderConsole();
  renderSignalsAndGates();
}

function route() {
  routeId++;
  detailCall?.abort();
  detailCall = null;
  clearTimeout(timer);
  const nextSelected = location.hash.match(/^#tarea\/([\w-]+)$/)?.[1] || "";
  if (nextSelected !== selected) {
    resetLiveTaskState();
    setActiveTab("timeline");
  }
  selected = nextSelected;
  page = selected
    ? "detail"
    : location.hash === "#empresas"
      ? "companies"
      : location.hash === "#guia"
        ? "guide"
        : location.hash === "#inventario"
          ? "catalog"
          : location.hash === "#finops"
            ? "finops"
            : location.hash === "#gobierno"
              ? "governance"
              : "welcome";
  task = null;
  lastDetail = "";
  notice("");
  delete $("notice").dataset.retrying;
  if (page !== "companies" && typeof window.stopCompaniesLiveView === "function") {
    window.stopCompaniesLiveView();
  }
  $("welcome").hidden = page !== "welcome";
  $("companies").hidden = page !== "companies";
  $("guide").hidden = page !== "guide";
  $("governance").hidden = page !== "governance";
  $("catalog").hidden = $("detail").hidden = $("finops").hidden = true;
  $("loading").hidden = page === "welcome" || page === "guide" || page === "companies" || page === "governance";
  for (const panel of ["eventsCard", "criteria", "previous", "transcriptPanel"]) $(panel).open = false;
  $("steps").replaceChildren();
  $("chatMessage").value = "";
  $("chatError").hidden = true;
  $("versions").dataset.task = "";
  $("versionFiles").replaceChildren();
  $("scroll").scrollTop = 0;
  label("title", {
    welcome: "Nueva tarea",
    companies: "Gemelos Organizacionales y Estudios Vivos",
    guide: "Guía Maestra de Tareas y Flujos",
    detail: "Workspace en vivo",
    catalog: "Inventario IA Ultra",
    finops: "FinOps y Costos",
    governance: "Gobierno, Credenciales y SLOs"
  }[page]);
  document.title = $("title").textContent + " · OR27 Cloud";
  current($("companiesLink"), page === "companies");
  current($("guideLink"), page === "guide");
  current($("catalogLink"), page === "catalog");
  current($("finopsLink"), page === "finops");
  current($("governanceLink"), page === "governance");
  current($("new"), page === "welcome");
  for (const link of $("tasks").querySelectorAll("a")) current(link, link.dataset.id === selected);
  if (page === "companies" && typeof window.initCompaniesView === "function") window.initCompaniesView();
  if (page === "guide") initGuideView();
  if (page === "catalog") loadCatalog();
  if (page === "finops") loadFinOps();
  if (page === "governance") loadGovernance();
  if (page === "welcome") {
    updateAutoLaneUI();
    loadComposer();
    resizeComposer();
  }
  refresh();
}

function syncCanonicalLanesSelect(selectEl, carrilesCanonicos, etiquetasUi) {
  if (!selectEl || !Array.isArray(carrilesCanonicos) || !carrilesCanonicos.length) return false;
  const labels = etiquetasUi && typeof etiquetasUi === "object" ? etiquetasUi : {};
  const prevVal = selectEl.value || "auto";
  const opts = carrilesCanonicos.map(lane => {
    const opt = _HAS_DOM ? new Option(labels[lane] || lane, lane) : {value: lane, textContent: labels[lane] || lane};
    return opt;
  });
  if (typeof selectEl.replaceChildren === "function") {
    selectEl.replaceChildren(...opts);
  } else {
    selectEl.options = opts;
  }
  selectEl.value = carrilesCanonicos.includes(prevVal) ? prevVal : "auto";
  return true;
}

function loadComposer() {
  const activeRoute = routeId;
  api("capacidades").then(data => {
    if (routeId !== activeRoute) return;
    capabilities = data;
    syncCanonicalLanesSelect($("carrilSelect"), data.carriles_canonicos, data.etiquetas_carriles_ui);
    const motors = [
      data.ejecutar?.disponible && data.ejecutar.motor,
      data.imagen?.disponible && data.imagen.motor,
      data.audio?.disponible && data.audio.motor
    ].filter(Boolean);
    label("capInfo", motors.length ? "Motores activos: " + motors.join(" · ") : "");
    resizeComposer();
  }).catch(() => {});

  api("inventario").then(data => {
    if (routeId !== activeRoute) return;
    inventory = data;
    const select = $("preferencia");
    select.replaceChildren(new Option("Arbitraje automático de 10 Familias Frontera (ADR-015)", ""));
    const byFamily = new Map();
    for (const cli of inventory.interfaces) {
      for (const model of cli.modelos) {
        if (!model.activo && !model.reserva) continue;
        const fam = model.familia || cli.id;
        if (!byFamily.has(fam)) byFamily.set(fam, []);
        byFamily.get(fam).push({cli, model});
      }
    }
    const orderedFams = [...Object.keys(familyTitles), ...Array.from(byFamily.keys()).filter(k => !(k in familyTitles))];
    for (const fam of orderedFams) {
      const items = byFamily.get(fam);
      if (!items?.length) continue;
      const group = node("optgroup");
      group.label = familyTitles[fam] || `Familia · ${fam}`;
      for (const {cli, model} of items) {
        const name = `${cli.id}:${model.id}${model.reserva ? " · Reserva Élite" : ""}`;
        group.append(new Option(name, cli.id + ":" + model.id));
      }
      select.append(group);
    }
    select.value = preferred;
    if (select.selectedIndex < 0) select.value = preferred = "";
  }).catch(() => {});
}

function resizeComposer() {
  const input = $("message");
  input.style.height = "auto";
  input.style.height = input.scrollHeight + "px";
  const modoSel = $("modoSelect").value;
  const faltaAudio = modoSel === "audio" && !stagedFiles.some(f => f.kind === "Audio");
  $("send").disabled = submitting || input.value.trim().length < 3 || Boolean(attachmentIssue) || faltaAudio;
  $("count").hidden = input.value.length < 18000;
  label("count", input.value.length + "/24000");
  updateAutoLaneUI();
}

function resizeChat() {
  const input = $("chatMessage");
  input.style.height = "auto";
  input.style.height = input.scrollHeight + "px";
  $("chatSend").disabled = submitting || running(task) || input.value.trim().length < 3;
}

$("examples").onclick = event => {
  const button = event.target.closest("button");
  if (!button || submitting) return;
  $("modoSelect").value = button.dataset.mode || "auto";
  $("message").value = button.dataset.prompt || "";
  $("formError").hidden = true;
  resizeComposer();
  if ($("modoSelect").value === "audio" && !stagedFiles.length) {
    $("universalFiles").click();
  } else {
    $("message").focus();
  }
};

$("message").oninput = () => {
  if (!attachmentIssue) $("formError").hidden = true;
  resizeComposer();
};
$("message").onkeydown = event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing && !mobile.matches) {
    event.preventDefault();
    $("form").requestSubmit();
  }
};
$("chatMessage").oninput = () => {
  $("chatError").hidden = true;
  resizeChat();
};
$("chatMessage").onkeydown = event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing && !mobile.matches) {
    event.preventDefault();
    $("chatForm").requestSubmit();
  }
};

async function send(path, body, seguimiento = false) {
  if (submitting) return;
  const activeRoute = routeId;
  submitting = true;
  const controls = ["resume", "retry", "edit", "send", "message", "preferencia", "modoSelect", "carrilSelect", "finopsModoTask", "perfilMcpSelect", "auditoriaProfundaCheck", "usarConsensoCheck", "chatSend", "chatMessage", "universalFiles", "projectFiles"];
  for (const id of controls) if ($(id)) $(id).disabled = true;
  $("form").setAttribute("aria-busy", "true");
  $("formError").hidden = true;
  notice("");
  try {
    const options = {method: "POST"};
    if (body instanceof FormData) {
      options.body = body;
    } else if (body) {
      options.headers = {"Content-Type": "application/json"};
      options.body = JSON.stringify(body);
    }
    const result = await api(path, options);
    if (body && !seguimiento) {
      $("message").value = "";
      $("modoSelect").value = "auto";
      $("carrilSelect").value = "auto";
      $("finopsModoTask").value = "";
      $("perfilMcpSelect").value = "P0";
      $("auditoriaProfundaCheck").checked = false;
      if ($("usarConsensoCheck")) $("usarConsensoCheck").checked = false;
      clearAllAttachments();
    }
    if (seguimiento) $("chatMessage").value = "";
    const id = result.id || selected;
    if (activeRoute !== routeId) return;
    if (id === selected) route();
    else location.hash = taskHash(id);
  } catch (error) {
    if (activeRoute !== routeId) return;
    if (seguimiento) {
      label("chatError", error.message);
      $("chatError").hidden = false;
    } else if (body) {
      label("formError", error.message);
      $("formError").hidden = false;
    } else {
      notice(error.message);
    }
  } finally {
    submitting = false;
    for (const id of controls) if ($(id)) $(id).disabled = false;
    $("form").removeAttribute("aria-busy");
    resizeComposer();
    resizeChat();
  }
}

$("form").onsubmit = event => {
  event.preventDefault();
  const mensaje = $("message").value.trim();
  if (mensaje.length < 3) {
    label("formError", "Escribe al menos 3 caracteres para describir la tarea.");
    $("formError").hidden = false;
    return;
  }
  if ($("send").disabled) return;
  const modo = $("modoSelect").value;
  const carril = $("carrilSelect").value;
  const modoFinops = $("finopsModoTask").value;
  const perfilMcp = $("perfilMcpSelect").value || "P0";
  const auditoriaProfunda = Boolean($("auditoriaProfundaCheck").checked);
  const usarConsenso = Boolean($("usarConsensoCheck") && $("usarConsensoCheck").checked);
  const preferencia = modo === "imagen" ? "" : $("preferencia").value;

  if (stagedFiles.length > 0 || carril !== "auto") {
    const fd = new FormData();
    fd.append("mensaje", mensaje);
    fd.append("preferencia", preferencia);
    fd.append("modo", modo);
    fd.append("carril", carril);
    fd.append("perfil_mcp", perfilMcp);
    fd.append("auditoria_profunda", auditoriaProfunda ? "1" : "0");
    fd.append("usar_consenso", usarConsenso ? "1" : "0");
    if (modoFinops) fd.append("modo_finops", modoFinops);
    fd.append("rutas_relativas", JSON.stringify(stagedFiles.map(x => x.relPath)));
    for (const item of stagedFiles) {
      fd.append("archivos", item.file, item.file.name);
    }
    send("tareas/universal", fd);
  } else {
    send("tareas", {mensaje, modo, preferencia, carril, modo_finops: modoFinops, perfil_mcp: perfilMcp, auditoria_profunda: auditoriaProfunda, usar_consenso: usarConsenso, archivos: []});
  }
};

$("chatForm").onsubmit = event => {
  event.preventDefault();
  const mensaje = $("chatMessage").value.trim();
  if (mensaje.length < 3 || running(task)) return;
  send("tareas/" + encodeURIComponent(selected) + "/mensajes", {
    mensaje,
    modo: task?.flujo?.modo || "texto",
    preferencia: ""
  }, true);
};

$("retry").onclick = () => send("tareas/" + encodeURIComponent(selected) + "/reiniciar");
$("resume").onclick = () => send("tareas/" + encodeURIComponent(selected) + "/reanudar");
$("edit").onclick = () => {
  if (!task) return;
  const {request, flujo} = task;
  window.addEventListener("hashchange", () => {
    clearAllAttachments();
    $("modoSelect").value = flujo?.modo || "auto";
    preferred = flujo?.preferencia || "";
    $("preferencia").value = preferred;
    if ($("preferencia").selectedIndex < 0) $("preferencia").value = "";
    $("message").value = request;
    resizeComposer();
    $("message").focus();
  }, {once: true});
  location.hash = "#nueva";
};

function formatGovKpiSlo(saludSettled) {
  if (!saludSettled || saludSettled.status !== "fulfilled" || !saludSettled.value) {
    return "No disponible (error HTTP)";
  }
  const slo = saludSettled.value.slos || {};
  if (Number(slo.ventana_eventos ?? -1) === 0) {
    return "Sin muestra (0 tareas)";
  }
  const rawSli = slo.objetivos?.slo_1_disponibilidad_operativa?.sli;
  const pctNum = slo.disponibilidad_pct != null
    ? Number(slo.disponibilidad_pct)
    : (rawSli != null ? Number(rawSli) * 100 : NaN);
  if (!Number.isFinite(pctNum)) {
    return "No disponible (sin métrica SLO)";
  }
  const burnVal = slo.burn_rate_1h ?? slo.burn_rate;
  const burnTxt = burnVal != null && Number.isFinite(Number(burnVal))
    ? ` · Burn ${Number(burnVal).toFixed(2)}x`
    : "";
  return `${pctNum.toFixed(1)}%${burnTxt}`;
}

function formatGovKpiActiveKeys(clavesSettled) {
  if (!clavesSettled || clavesSettled.status !== "fulfilled" || !clavesSettled.value) {
    return "No disponible (error HTTP)";
  }
  const listaK = clavesSettled.value.claves || [];
  const activas = listaK.filter(x => x.status === "active" || x.status === "rotating_grace" || x.status === "rotating").length;
  return `${activas} activas (${listaK.length} total)`;
}

function formatGovKpiProtocols(mcpSettled) {
  if (!mcpSettled || mcpSettled.status !== "fulfilled" || !mcpSettled.value) {
    return "No disponible (error HTTP)";
  }
  const m = mcpSettled.value;
  return `MCP (${m.total_herramientas || 12} tools) + ${m.acp_disponible ? "ACP v1" : "HTTP"}`;
}

function formatGovKpiGcpKeys(gcpKeysSettled) {
  if (!gcpKeysSettled || gcpKeysSettled.status !== "fulfilled" || !gcpKeysSettled.value) {
    return "No disponible (error HTTP)";
  }
  const gk = gcpKeysSettled.value;
  const hall = gk.claves_con_riesgo != null ? Number(gk.claves_con_riesgo) : (gk.hallazgos || []).length;
  return hall === 0 ? "0 riesgos detectados" : `${hall} alertas IAM`;
}
let govInitialized = false;

function renderGovKeysTable(claves) {
  const wrap = $("govKeysTableWrap");
  wrap.replaceChildren();
  if (!claves.length) {
    wrap.append(node("p", "meta", "No hay Virtual API Keys emitidas aún. Crea una arriba para autenticar clientes MCP, ACP o API multi-tenant."));
    return;
  }
  const table = node("table", "finopsTable");
  const thead = node("thead");
  const trh = node("tr");
  for (const h of ["Prefijo", "Nombre", "Tenant", "Estado", "Cuota RPM / TPM", "Tope Diario", "Acciones"]) {
    trh.append(node("th", "", h));
  }
  thead.append(trh);
  const tbody = node("tbody");
  for (const k of claves) {
    const tr = node("tr");
    const esRotacionGracia = k.status === "rotating_grace" || k.status === "rotating";
    const stTone = k.status === "active" ? "ok" : esRotacionGracia ? "wait" : "bad";
    const tdStatus = node("td");
    tdStatus.append(node("span", "pill " + stTone, k.status));
    const tdActs = node("td");
    const actsBox = node("div", "govKeyActions");
    if (k.status === "active") {
      const rotBtn = node("button", "outline smallBtn", "Rotar (Gracia)");
      rotBtn.type = "button";
      rotBtn.onclick = async () => {
        try {
          const res = await api(`gobierno/claves/${encodeURIComponent(k.id)}/rotar`, {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({ventana_gracia_s: 3600, ttl_dias: 90})
          });
          const claveEmitida = res.new_key?.api_key || res.nueva?.api_key || res.api_key || "";
          if (claveEmitida) {
            label("govIssuedKeyValue", claveEmitida);
            $("govIssuedKeyBanner").hidden = false;
          }
          await loadGovernance();
        } catch (err) {
          notice(err.message);
        }
      };
      actsBox.append(rotBtn);
    }
    if (k.status !== "revoked") {
      const revBtn = node("button", "dangerBtn", "Revocar");
      revBtn.type = "button";
      revBtn.onclick = async () => {
        try {
          await api(`gobierno/claves/${encodeURIComponent(k.id)}`, {method: "DELETE"});
          await loadGovernance();
        } catch (err) {
          notice(err.message);
        }
      };
      actsBox.append(revBtn);
    }
    tdActs.append(actsBox);
    tr.append(
      node("td", "monoCell", k.key_prefix || k.id),
      node("td", "", k.nombre || "—"),
      node("td", "monoCell", k.tenant_id || "personal"),
      tdStatus,
      node("td", "monoCell", `${k.rpm_limit} / ${Number(k.tpm_limit || 0).toLocaleString("es-MX")}`),
      node("td", "monoCell", `$${Number(k.max_daily_usd || 0).toFixed(2)}`),
      tdActs
    );
    tbody.append(tr);
  }
  table.append(thead, tbody);
  wrap.append(table);
}

function renderGovAuditTable(eventosAud) {
  const wrap = $("govAuditTableWrap");
  wrap.replaceChildren();
  if (!eventosAud.length) {
    wrap.append(node("p", "meta", "Sin eventos registrados en credential_audit_log para el filtro actual."));
    return;
  }
  const table = node("table", "finopsTable");
  const thead = node("thead");
  const trh = node("tr");
  for (const h of ["Hora", "Acción", "Resultado", "Prefijo / Actor", "Tenant", "Recurso"]) {
    trh.append(node("th", "", h));
  }
  thead.append(trh);
  const tbody = node("tbody");
  for (const ev of eventosAud.slice(0, 40)) {
    const tr = node("tr");
    const tdOut = node("td");
    tdOut.append(node("span", "pill " + (ev.outcome === "allow" ? "ok" : "bad"), ev.outcome || "—"));
    const ts = ev.created ? fmtTime.format(new Date(ev.created * 1000)) : "—";
    tr.append(
      node("td", "monoCell", ts),
      node("td", "monoCell", ev.action || "—"),
      tdOut,
      node("td", "monoCell", ev.key_prefix || ev.actor || "local"),
      node("td", "monoCell", ev.tenant_id || "personal"),
      node("td", "monoCell", ev.resource || "—")
    );
    tbody.append(tr);
  }
  table.append(thead, tbody);
  wrap.append(table);
}

async function loadGovernance() {
  if (!govInitialized) {
    govInitialized = true;
    $("govRefreshBtn").onclick = () => loadGovernance();
    $("govAuditOutcomeFilter").onchange = () => loadGovernance();
    $("govCopyIssuedKeyBtn").onclick = () => {
      const val = $("govIssuedKeyValue").textContent || "";
      if (val && navigator.clipboard) navigator.clipboard.writeText(val);
    };
    $("govCreateKeyForm").onsubmit = async ev => {
      ev.preventDefault();
      $("govCreateKeyBtn").disabled = true;
      try {
        const creada = await api("gobierno/claves", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({
            nombre: $("govKeyName").value.trim(),
            tenant_id: $("govKeyTenant").value.trim() || "personal",
            rpm_limit: Number($("govKeyRpm").value || 60),
            tpm_limit: Number($("govKeyTpm").value || 250000),
            max_daily_usd: Number($("govKeyDailyUsd").value || 15),
            modo_finops: $("govKeyFinopsMode").value
          })
        });
        if (creada.api_key) {
          label("govIssuedKeyValue", creada.api_key);
          $("govIssuedKeyBanner").hidden = false;
        }
        $("govKeyName").value = "";
        await loadGovernance();
      } catch (err) {
        notice(err.message);
      } finally {
        $("govCreateKeyBtn").disabled = false;
      }
    };
    $("govVerifyChainBtn").onclick = async () => {
      const tid = $("govAuditTaskSelect").value;
      const box = $("govChainResultBox");
      if (!tid) return;
      box.hidden = false;
      box.textContent = `Verificando cadena hash SHA-256 de event_log para tarea ${tid}…`;
      try {
        const res = await api(`tareas/${encodeURIComponent(tid)}/integridad-auditoria`);
        box.textContent = JSON.stringify(res, null, 2);
      } catch (err) {
        box.textContent = err.message;
      }
    };
    $("govRunGepaDryBtn").onclick = async () => {
      const box = $("govGepaResultBox");
      box.hidden = false;
      box.textContent = "Ejecutando evolución reflexiva Pareto GEPA contra Eval Gate…";
      try {
        const res = await api("evaluacion/gepa");
        box.textContent = JSON.stringify({
          modo: res.modo,
          plantilla: res.plantilla_evaluada,
          total_candidatos: res.total_candidatos,
          aprobados_eval_gate: res.aprobados_eval_gate,
          recomendado: res.recomendado,
          kaggle_benchmarks: res.kaggle_benchmarks
        }, null, 2);
      } catch (err) {
        box.textContent = err.message;
      }
    };
  }

  const outcome = $("govAuditOutcomeFilter").value;
  const [saludRes, clavesRes, audRes, mcpRes, gcpKeysRes] = await Promise.allSettled([
    api("salud"),
    api("gobierno/claves"),
    api("gobierno/auditoria" + (outcome ? `?outcome=${encodeURIComponent(outcome)}` : "")),
    api("mcp/estado"),
    api("gobierno/gcp-api-keys")
  ]);

  label("govKpiSlo", formatGovKpiSlo(saludRes));
  label("govKpiActiveKeys", formatGovKpiActiveKeys(clavesRes));
  if (clavesRes.status === "fulfilled") {
    renderGovKeysTable(clavesRes.value.claves || []);
  } else {
    $("govKeysTableWrap").replaceChildren(
      node("p", "notice", "No disponible: no se pudo consultar /api/gobierno/claves (" + (clavesRes.reason?.message || "error HTTP") + ").")
    );
  }
  label("govKpiProtocols", formatGovKpiProtocols(mcpRes));
  label("govKpiGcpKeys", formatGovKpiGcpKeys(gcpKeysRes));
  if (audRes.status === "fulfilled") {
    renderGovAuditTable(
      audRes.value.virtual_keys_audit?.eventos ||
      audRes.value.eventos_locales ||
      audRes.value.eventos ||
      []
    );
  } else {
    $("govAuditTableWrap").replaceChildren(
      node("p", "notice", "No disponible: no se pudo consultar /api/gobierno/auditoria (" + (audRes.reason?.message || "error HTTP") + ").")
    );
  }

  // Poblar selector de tareas para auditoría Merkle SHA-256
  const selTask = $("govAuditTaskSelect");
  const prevVal = selTask.value;
  selTask.replaceChildren();
  if (!recent.length) {
    selTask.append(new Option("Sin tareas recientes para auditar", ""));
  } else {
    for (const t of recent.slice(0, 25)) {
      selTask.append(new Option(`${t.id.slice(0, 12)} · ${t.request.slice(0, 44)}`, t.id));
    }
    if (prevVal && Array.from(selTask.options).some(o => o.value === prevVal)) selTask.value = prevVal;
  }
}

globalThis.OR27_UI_PURE = {
  classifyFile,
  humanSize,
  isImageIntent,
  durationText,
  computeUnifiedDiff,
  shouldIngestEventSeq,
  formatGovKpiSlo,
  formatGovKpiActiveKeys,
  formatGovKpiProtocols,
  formatGovKpiGcpKeys,
  syncCanonicalLanesSelect
};

if (_HAS_DOM) {
  window.addEventListener("hashchange", route);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) clearTimeout(timer);
    else refresh();
  });
  ensureSession();
  route();
}
