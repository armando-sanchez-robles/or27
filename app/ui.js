"use strict";

const $ = id => document.getElementById(id);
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
  if ($(id).textContent !== text) $(id).textContent = text;
}
function current(link, active) {
  if (active) link.setAttribute("aria-current", "page");
  else link.removeAttribute("aria-current");
}
const tones = {
  completada: "ok", completado: "ok", correcto: "ok", APROBADO: "ok",
  pendiente: "wait", interrumpida: "wait", incierta: "wait", interrumpido: "wait", INCIERTO: "wait",
  error: "bad", rechazada: "bad", bloqueada: "bad", RECHAZADO: "bad", ejecutando: "live"
};
const stateNames = {
  pendiente: "En espera", ejecutando: "En curso", incierta: "Sin confirmar", interrumpida: "Interrumpida",
  completada: "Completada", bloqueada: "Bloqueada", rechazada: "Rechazada",
  completado: "Listo", correcto: "Correcto", interrumpido: "Interrumpido", error: "Error"
};
const roleNames = {plan: "Planificación", texto: "Texto", codigo: "Código", complejo: "Tarea compleja", revision: "Revisión", imagen: "Imagen", audio: "Audio", ejecucion: "Ejecución", pruebas: "Pruebas", memoria: "Memoria"};
const modes = {
  auto: ["Automático", "Describe la tarea o el resultado que necesitas…", "OR27 elige el tipo de tarea. Para adjuntar una grabación, selecciona Audio."],
  texto: ["Texto", "Analiza un proyecto, pide cambios o crea una aplicación…", "Admite carpetas de texto y ejecuta en Docker las pruebas detectadas en el proyecto."],
  imagen: ["Imagen", "Describe la escena, los colores y el estilo de la imagen…", "Codex genera una imagen en formato PNG."],
  audio: ["Audio", "Indica qué quieres extraer de la grabación…", "La transcripción es local. Se puede enviar el texto a los modelos."],
  ejecutar: ["Python", "Describe el cálculo o programa de Python que quieres ejecutar…", "OR27 escribe y ejecuta Python y muestra la salida."]
};
const modo = () => $("form").elements.modo.value;
let capabilities = {}, audioIssue = "", preferred = "", projectIssue = "";
let projectReading = Promise.resolve([]);
const running = task => task && ["pendiente", "ejecutando"].includes(task.status);
const fmtDay = new Intl.DateTimeFormat("es-MX", {day: "numeric", month: "short"});
const fmtTime = new Intl.DateTimeFormat("es-MX", {hour: "2-digit", minute: "2-digit"});
const taskHash = id => "#tarea/" + encodeURIComponent(id);
let selected = "", page = "", task = null, inventory = null, submitting = false;
let recent = [], lastList = "", routeId = 0, lastDetail = "", timer, listCall, detailCall;
let lostConnection = false;

async function api(path, options = {}) {
  let response;
  try {
    response = await fetch("/api/" + path, {cache: "no-store", ...options});
  } catch (error) {
    if (error.name === "AbortError") throw error;
    const message = options.method === "POST"
      ? "No se pudo confirmar el envío. Revisa el historial antes de volver a intentarlo."
      : "No se pudo conectar con OR27. Se volverá a intentar.";
    throw new Error(message);
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (typeof data?.detail === "string") throw new Error(data.detail);
    if (Array.isArray(data?.detail) && data.detail[0]?.msg) throw new Error(data.detail[0].msg);
    throw new Error("No se pudo completar la solicitud (HTTP " + response.status + ").");
  }
  if (!data) throw new Error("OR27 devolvió una respuesta incompleta.");
  return data;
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

// Mantener los enlaces de historial entre actualizaciones para conservar foco y desplazamiento.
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
    meta.replaceChildren(stateNames[item.status] || item.status,
      node("time", "", (date.toDateString() === now ? fmtTime : fmtDay).format(date)));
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
    label("connection", "Servidor local");
  }).catch(() => {
    lostConnection = true;
    $("connection").className = "bad";
    label("connection", "Sin conexión");
    if (!lastList) $("tasks").replaceChildren(node("p", "", "Historial sin conexión. Reintentando…"));
  }).finally(() => { listCall = null; });
  return listCall;
}

function drawSteps(steps) {
  $("plan").hidden = !steps.length;
  label("progress", steps.filter(item => item.estado === "completado").length + " de " + steps.length);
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
    if (step.modelo) heading.append(node("span", "meta", step.modelo));
    badge.className = "pill " + tone;
    badge.textContent = stateNames[step.estado] || step.estado;
    row.lastElementChild.textContent = [step.instruccion, step.rutas?.join(" · ")].filter(Boolean).join("\n\n");
  });
  while ($("steps").children.length > steps.length) $("steps").lastElementChild.remove();
}
function drawFiles(item) {
  const paths = item.archivos || [];
  const approved = item.status === "completada" && item.veredicto === "APROBADO";
  $("filesCard").hidden = !paths.length;
  label("filesTitle", approved ? "Archivos aprobados" : "Borradores");
  $("draft").hidden = approved;
  const key = JSON.stringify([item.id, item.flujo?.turno, paths]);
  if ($("files").dataset.key === key) return;
  $("files").dataset.key = key;
  $("analysisText").hidden = true;
  if (item.flujo?.modo === "audio" && paths.includes("analisis.txt")) {
    fetch("/api/tareas/" + encodeURIComponent(item.id) + "/archivo/analisis.txt", {cache: "no-store"})
      .then(res => res.ok ? res.text() : Promise.reject())
      .then(text => {
        if ($("files").dataset.key !== key) return;
        label("analysisText", text);
        $("analysisText").hidden = false;
      }).catch(() => {
        if ($("files").dataset.key !== key) return;
        label("analysisText", "No se pudo verificar el informe para mostrarlo aquí.");
        $("analysisText").hidden = false;
      });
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
  $("files").replaceChildren(...paths.map(path => {
    const link = node("a", "file");
    link.href = "/api/tareas/" + encodeURIComponent(item.id) + "/archivo/" + path.split("/").map(encodeURIComponent).join("/");
    link.download = path.split("/").pop();
    link.setAttribute("aria-label", "Descargar " + path);
    link.append(icon("file"), node("span", "", path), icon("download"));
    return link;
  }));
}
function durationText(value) {
  const seconds = Math.round(Number(value));
  if (value == null || !Number.isFinite(seconds) || seconds < 0) return "";
  return Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
}
function drawMedia(flow) {
  $("taskMode").hidden = !modes[flow.modo];
  label("taskMode", modes[flow.modo]?.[0] || "");
  const output = typeof flow.salida === "string" ? flow.salida : "";
  $("outputCard").hidden = !flow.ejecucion;
  label("runtime", flow.ejecucion?.motor || "");
  label("output", output || "El programa terminó sin imprimir texto.");
  const audio = flow.audio;
  $("audioCard").hidden = !audio;
  label("audioLength", durationText(audio?.duracion));
  label("audioState", audio ? "Transcripción automática · " + audio.estado_transcripcion.replaceAll("_", " ") : "");
  $("transcriptPanel").hidden = !audio?.transcripcion;
  label("transcript", audio?.segmentos?.length
    ? audio.segmentos.map(s => "[" + durationText(s.inicio) + " – " + durationText(s.fin) + "]  " + s.texto).join("\n")
    : audio?.transcripcion || "");
}
function drawEvents(events) {
  $("eventsCard").hidden = !events.length;
  label("eventCount", String(events.length));
  $("events").replaceChildren(...events.map(event => {
    const row = node("div", "event");
    const title = node("div", "sectionTop");
    title.append(node("strong", "", event.stage), node("span", "pill " + (tones[event.status] || ""), stateNames[event.status] || event.status));
    const price = event.cost == null ? "Costo desconocido" : "USD " + Number(event.cost).toFixed(5) + " estimados";
    const duration = event.duration == null ? "" : Number(event.duration).toFixed(1) + " s";
    row.append(title, node("div", "meta", [event.model, event.modelo_real !== event.model && event.modelo_real,
      roleNames[event.categoria] || event.categoria, duration, price].filter(Boolean).join(" · ")));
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
  $("testsCard").hidden = !results.length;
  label("testsSummary", results.length ? results.map(r => r.ok === true ? "Correctas" : r.ok === false ? "Fallo" : "Sin ejecutar").join(" · ") : "");
  $("tests").replaceChildren(...results.map(result => {
    const row = node("div", "testResult");
    const state = result.ok === true ? "Correctas" : result.ok === false ? "Fallo" : "No ejecutadas";
    const origen = result.origen ? result.origen + " · " : "";
    row.append(node("strong", "", origen + (result.patron || "Pruebas") + " · " + state));
    const meta = [result.motor, result.categoria,
      result.etapa ? "fase " + result.etapa : "",
      result.arranque && result.arranque !== "no_aplica" ? "arranque " + result.arranque : "",
      Number.isInteger(result.puerto) ? "puerto " + result.puerto : "",
      Number.isInteger(result.pruebas_descubiertas) ? result.pruebas_descubiertas + " descubiertos" : "",
      Number.isInteger(result.pruebas_ejecutadas) ? result.pruebas_ejecutadas + " ejecutados" : ""].filter(Boolean).join(" · ");
    if (meta) row.append(node("p", "meta", meta));
    row.append(node("pre", "", result.ok === false ? result.error : result.salida || result.error || "Sin salida"));
    const evidencias = result.evidencias || [];
    if (evidencias.length) {
      const links = node("div", "evidenceLinks");
      for (const evidencia of evidencias) {
        const link = node("a", "file", evidencia.ruta);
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
    const links = data.archivos.map(path => {
      const link = node("a", "file", path);
      link.href = "/api/tareas/" + encodeURIComponent(selected) + "/turnos/" + turno + "/archivo/" + path.split("/").map(encodeURIComponent).join("/");
      link.download = path.split("/").pop();
      return link;
    });
    $("versionFiles").replaceChildren(node("h3", "", "Archivos del turno " + turno), ...links);
  } catch (error) {
    notice(error.message);
  }
}
function drawTask(data) {
  const key = JSON.stringify(data);
  if (lastDetail === key) return;
  lastDetail = key;
  task = data;
  const flow = data.flujo || {};
  drawMedia(flow);
  $("origin").hidden = !flow.origen;
  if (flow.origen) $("origin").href = taskHash(flow.origen);
  label("request", data.request);
  $("request").hidden = Boolean(data.mensajes?.length);
  drawMessages(data.mensajes || []);
  drawTests(flow);
  drawVersions(data);
  const memoria = flow.memoria || {};
  label("memoryInfo", memoria.embeddings ? "Memoria: " + memoria.embeddings.replaceAll("_", " ") : "Memoria FTS5");
  const date = new Date(data.created * 1000);
  label("when", fmtDay.format(date) + " · " + fmtTime.format(date));
  $("when").dateTime = date.toISOString();
  $("status").className = "pill " + (tones[data.status] || "");
  label("status", stateNames[data.status] || data.status);
  label("stage", data.stage || "");
  $("error").hidden = !data.error;
  label("error", data.error || "");
  $("resume").hidden = !data.reanudable || !["error", "interrumpida"].includes(data.status);
  $("retry").hidden = !["error", "interrumpida", "rechazada", "incierta", "bloqueada"].includes(data.status);
  $("edit").hidden = running(data);
  drawSteps(data.plan || []);
  $("criteria").hidden = !flow.criterios?.length;
  $("criteriaList").replaceChildren(...(flow.criterios || []).map(item => node("li", "", item)));
  drawFiles(data);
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
}

const modelState = model => model.activo ? "active" : model.reserva ? "reserve" : "other";
const filterLabels = {active: "Activo", reserve: "En reserva", other: "Fuera de selección"};
const normalize = text => String(text).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
function describeModel(model) {
  const row = node("details");
  const summary = node("summary");
  const availability = modelState(model);
  const title = model.id + (model.perfil ? " · Perfil " + model.perfil : "");
  summary.append(node("span", "", title), node("span", "pill " + ({active: "ok", reserve: "wait"}[availability] || ""), filterLabels[availability]));
  const info = node("dl", "modelBody");
  function prop(name, value) {
    if (Array.isArray(value)) value = value.join(", ");
    if (value) info.append(node("dt", "", name), node("dd", "", value));
  }
  prop("Modelo", model.canonico);
  prop("Evidencia", model.estado?.replaceAll("_", " "));
  prop("Modalidades", model.modalidades);
  prop("Contexto", model.contexto && model.contexto.toLocaleString("es-MX") + " tokens");
  prop("Salida máxima", model.salida && model.salida.toLocaleString("es-MX") + " tokens");
  prop("Esfuerzo", model.esfuerzo);
  prop("Prioridad por rol", Object.entries(model.prioridad || {}).map(([role, n]) => (roleNames[role] || role) + " " + n));
  const stats = model.historial;
  prop("Historial local", stats?.intentos ? stats.intentos + " intentos · " + stats.aprobados + " aprobaciones · " + stats.errores + " errores" : "Sin intentos registrados");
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
  label("inventorySummary", inventory.interfaces.length + " interfaces · " + all.length + " perfiles · " + count + " activos · " + reserva + " en reserva · " + inventory.fecha);
  const expanded = new Set(Array.from($("interfaces").querySelectorAll(".cli[open]"), row => row.dataset.id));
  const rows = [];
  let found = 0;
  for (const cli of inventory.interfaces) {
    const base = [cli.nombre, cli.comando, cli.id, cli.version, ...cli.capacidades].join(" ");
    const matches = model => {
      const text = normalize([base, model.id, model.canonico, model.estado, model.familia, model.esfuerzo,
        model.modalidades, model.notas, ...Object.keys(model.prioridad || {})].join(" "));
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
    summary.append(node("span", "symbol", cli.id.slice(0, 2).toUpperCase()), caption,
      node("span", "meta", models.length === 1 ? "1 perfil" : models.length + " perfiles"));
    const tags = node("div", "chips");
    tags.append(...cli.capacidades.map(cap => node("span", "", cap)));
    block.append(summary, tags);
    for (const [title, text] of [["Prueba", cli.prueba], ["Límites", cli.limites]]) {
      if (!text) continue;
      const line = node("p");
      line.append(node("strong", "", title + ". "), text);
      block.append(line);
    }
    for (const [name, title] of [[cli.ficha, "Ficha técnica"], [cli.pruebas_v3, "Pruebas de la versión 3"]]) {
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
  label("results", rows.length ? (query[0] || filter ? found + " perfiles coinciden con el filtro." :
    "Abre una interfaz para consultar sus pruebas y modelos. Solo los perfiles activos entran en la selección automática.") :
    "Sin coincidencias. Prueba otro nombre o cambia el filtro.");
  $("interfaces").replaceChildren(...rows);
}
$("search").oninput = $("availability").onchange = drawCatalog;

function schedule() {
  clearTimeout(timer);
  if (document.hidden) return;
  const active = lostConnection || running(task) || recent.some(running);
  timer = setTimeout(refresh, active ? 3000 : 15000);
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
      if (activeRoute !== routeId) return;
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
    const data = await api("inventario");
    if (activeRoute !== routeId) return;
    inventory = data;
    drawCatalog();
    $("catalog").hidden = false;
  } catch (error) {
    if (activeRoute === routeId) notice(error.message, route);
  } finally {
    if (activeRoute === routeId) $("loading").hidden = true;
  }
}

const mobile = matchMedia("(max-width: 900px)");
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
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && !$("shade").hidden) toggleMenu(false);
});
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
function route() {
  routeId++;
  detailCall?.abort();
  detailCall = null;
  clearTimeout(timer);
  selected = location.hash.match(/^#tarea\/([\w-]+)$/)?.[1] || "";
  page = selected ? "detail" : location.hash === "#inventario" ? "catalog" : "welcome";
  task = null;
  lastDetail = "";
  notice("");
  delete $("notice").dataset.retrying;
  $("welcome").hidden = page !== "welcome";
  $("catalog").hidden = $("detail").hidden = true;
  $("loading").hidden = page === "welcome";
  for (const panel of ["eventsCard", "criteria", "previous", "transcriptPanel"]) $(panel).open = false;
  $("steps").replaceChildren();
  $("chatMessage").value = "";
  $("chatError").hidden = true;
  $("versions").dataset.task = "";
  $("versionFiles").replaceChildren();
  $("scroll").scrollTop = 0;
  $("review").scrollTop = 0;
  label("title", {welcome: "Nueva tarea", detail: "Detalle de tarea", catalog: "Inventario de IA"}[page]);
  document.title = $("title").textContent + " · OR27";
  current($("catalogLink"), page === "catalog");
  current($("new"), page === "welcome");
  for (const link of $("tasks").querySelectorAll("a")) current(link, link.dataset.id === selected);
  if (page === "catalog") loadCatalog();
  if (page === "welcome") {
    renderMode();
    loadComposer();
  }
  refresh();
}

function loadComposer() {
  const activeRoute = routeId;
  // La comprobación de los motores locales puede tardar más que la consulta de modelos.
  api("capacidades").then(data => {
    if (routeId !== activeRoute) return;
    capabilities = data;
    renderMode();
  }).catch(() => {
    if (routeId === activeRoute) notice("No se pudo consultar la disponibilidad de las herramientas.", loadComposer);
  });
  api("inventario").then(data => {
    if (routeId !== activeRoute) return;
    inventory = data;
    const select = $("preferencia");
    select.replaceChildren(new Option("Modelo automático", ""));
    for (const cli of inventory.interfaces) {
      const group = node("optgroup");
      group.label = cli.nombre;
      for (const model of cli.modelos) {
        if (!model.activo && !model.reserva) continue;
        const name = model.id + (model.reserva ? " · Reserva" : "");
        group.append(new Option(name, cli.id + ":" + model.id));
      }
      if (group.children.length) select.append(group);
    }
    select.value = preferred;
    if (select.selectedIndex < 0) select.value = preferred = "";
  }).catch(() => {
    if (routeId === activeRoute) notice("No se pudo actualizar la lista de modelos.", loadComposer);
  });
}

function renderMode() {
  const key = modo();
  const cap = capabilities[key];
  $("message").placeholder = modes[key][1];
  $("attachment").hidden = key !== "audio";
  $("projectAttachment").hidden = key !== "texto";
  $("modelControl").hidden = key === "imagen";
  $("imageEngine").hidden = key !== "imagen";
  $("preferencia").disabled = submitting || key === "imagen";
  const disabled = cap?.disponible === false;
  const info = [];
  if (disabled) info.push("Modo no disponible.");
  if (cap?.detalle) info.push(cap.detalle);
  let help = modes[key][2];
  if (cap?.detalle && key === "imagen") help = "Codex genera un PNG.";
  if (cap?.disponible && key === "ejecutar") help = cap.motor + ".";
  if (cap?.detalle && key === "audio") {
    help = cap.transcripcion ? "El texto puede enviarse a los modelos." : "La transcripción no está disponible.";
  }
  label("modeHelp", help);
  label("capInfo", info.join(" "));
  $("capInfo").classList.toggle("unavailable", disabled);
  for (const button of $("examples").children) {
    button.hidden = (button.dataset.mode === "texto") !== (key === "texto");
  }
  resizeComposer();
}
function changeMode(key) {
  $("form").elements.modo.value = Object.hasOwn(modes, key) ? key : "auto";
  $("formError").hidden = true;
  renderMode();
}
$("preferencia").onchange = () => { preferred = $("preferencia").value; };
$("modes").onchange = () => changeMode(modo());

function audioChanged() {
  const file = $("archivo").files[0];
  const formats = "WAV, MP3, M4A, OGG, AAC, FLAC, OPUS o WEBM";
  audioIssue = "";
  if (file && !/\.(wav|mp3|m4a|ogg|aac|flac|opus|webm)$/i.test(file.name)) audioIssue = "Elige un archivo " + formats + ".";
  else if (file && !file.size) audioIssue = "El archivo está vacío.";
  else if (file?.size > 50 * 1024 * 1024) audioIssue = "El archivo supera los 50 MiB.";
  label("audioName", file?.name || "Elegir audio");
  const size = file && (file.size / 1048576).toLocaleString("es-MX", {maximumFractionDigits: 2}) + " MiB";
  label("audioInfo", audioIssue || (file ? size : formats + " · Hasta 50 MiB y 10 minutos"));
  $("removeFile").hidden = !file;
  $("attachment").classList.toggle("invalid", Boolean(audioIssue));
  $("formError").hidden = true;
  resizeComposer();
  if (!file || audioIssue) return;
  // Los formatos sin decodificador en el navegador se comprueban también en el servidor.
  const audio = new Audio();
  const url = URL.createObjectURL(file);
  audio.preload = "metadata";
  audio.onloadedmetadata = audio.onerror = () => {
    URL.revokeObjectURL(url);
    if (file !== $("archivo").files[0] || !Number.isFinite(audio.duration)) return;
    if (audio.duration > 600) audioIssue = "El audio supera los 10 minutos.";
    label("audioInfo", audioIssue || size + " · " + durationText(audio.duration));
    $("attachment").classList.toggle("invalid", Boolean(audioIssue));
    resizeComposer();
  };
  audio.src = url;
}
function clearAudio() {
  $("archivo").value = "";
  audioChanged();
}
$("archivo").onchange = audioChanged;
$("removeFile").onclick = clearAudio;

function resizeComposer() {
  const input = $("message");
  input.style.height = "auto";
  input.style.height = input.scrollHeight + "px";
  $("send").disabled = submitting || !input.value.trim() || capabilities[modo()]?.disponible === false ||
    (modo() === "texto" && Boolean(projectIssue)) ||
    (modo() === "audio" && (!$("archivo").files.length || Boolean(audioIssue)));
  $("count").hidden = input.value.length < 10000;
  label("count", input.value.length + "/12000");
}
function resizeChat() {
  const input = $("chatMessage");
  input.style.height = "auto";
  input.style.height = input.scrollHeight + "px";
  $("chatSend").disabled = submitting || running(task) || !input.value.trim();
}
function projectPath(file) {
  return (file.webkitRelativePath || file.name).replaceAll("\\", "/");
}
function clearProject() {
  $("projectFiles").value = "";
  projectIssue = "";
  projectReading = Promise.resolve([]);
  label("projectName", "Añadir carpeta de proyecto");
  label("projectInfo", "Texto UTF-8 · hasta 500 archivos y 5 MiB");
  $("projectAttachment").classList.remove("invalid");
}
function readProject() {
  projectReading = (async () => {
    const files = Array.from($("projectFiles").files);
    const excluded = /(^|\/)(?:\.git|\.venv|node_modules|__pycache__)(?:\/|$)|(?:^|\/)(?:\.env|id_rsa|id_ed25519|[^/]+\.(?:pem|key))$/i;
    const binary = /\.(?:exe|dll|zip|lnk|jpe?g|png|gif|webp|mp3|wav|mp4|mov|xlsx|docx|pptx|pdf|rar|msi|com|url|pyc)$/i;
    const selected = files.filter(file => !excluded.test(projectPath(file)) && !binary.test(file.name));
    projectIssue = "";
    if (selected.length > 500) projectIssue = "La carpeta supera 500 archivos de texto.";
    if (selected.reduce((total, file) => total + file.size, 0) > 5 * 1024 * 1024)
      projectIssue = "La carpeta supera 5 MiB de texto.";
    const archivos = [];
    try {
      for (const file of selected) {
        const contenido = new TextDecoder("utf-8", {fatal: true}).decode(await file.arrayBuffer());
        archivos.push({ruta: projectPath(file), contenido});
      }
    } catch (error) {
      projectIssue = "Hay un archivo que no es texto UTF-8 válido.";
    }
    label("projectName", selected.length ? selected.length + " archivos de proyecto" : "Añadir carpeta de proyecto");
    label("projectInfo", projectIssue || (files.length - selected.length + " archivos excluidos · " +
      (selected.reduce((total, file) => total + file.size, 0) / 1048576).toFixed(2) + " MiB"));
    $("projectAttachment").classList.toggle("invalid", Boolean(projectIssue));
    resizeComposer();
    return projectIssue ? [] : archivos;
  })();
  return projectReading;
}
$("projectFiles").onchange = readProject;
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
function fill(text) {
  $("message").value = text;
  $("formError").hidden = true;
  resizeComposer();
  $("message").focus();
}
$("examples").onclick = event => {
  const button = event.target.closest("button");
  if (button && !submitting) {
    changeMode(button.dataset.mode);
    fill(button.dataset.prompt);
    if (modo() === "audio" && !$("archivo").files.length) $("archivo").focus();
  }
};
$("message").oninput = () => {
  $("formError").hidden = true;
  resizeComposer();
};
$("message").onkeydown = event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing && !mobile.matches) {
    event.preventDefault();
    $("form").requestSubmit();
  }
};
async function send(path, body, seguimiento = false) {
  if (submitting) return;
  const activeRoute = routeId;
  submitting = true;
  const controls = ["resume", "retry", "edit", "send", "message", "modes", "archivo", "removeFile", "preferencia",
    "chatSend", "chatMessage", "projectFiles"];
  for (const id of controls) $(id).disabled = true;
  $("form").setAttribute("aria-busy", "true");
  $("formError").hidden = true;
  notice("");
  try {
    const options = {method: "POST"};
    if (body instanceof FormData) options.body = body;
    else if (body) {
      options.headers = {"Content-Type": "application/json"};
      options.body = JSON.stringify(body);
    }
    const result = await api(path, options);
    if (body && !seguimiento) {
      $("message").value = "";
      clearAudio();
      clearProject();
      changeMode("auto");
    }
    if (seguimiento) $("chatMessage").value = "";
    const id = result.id || selected;
    if (activeRoute !== routeId) return;
    if (id === selected) route();
    else location.hash = taskHash(id);
  } catch (error) {
    if (activeRoute !== routeId) return;
    if (body) {
      label("formError", error.message);
      $("formError").hidden = false;
    } else notice(error.message);
  } finally {
    submitting = false;
    for (const id of controls) $(id).disabled = false;
    $("form").removeAttribute("aria-busy");
    renderMode();
    resizeChat();
  }
}
$("form").onsubmit = async event => {
  event.preventDefault();
  const mensaje = $("message").value.trim();
  if (mensaje.length < 3) {
    label("formError", "Escribe al menos tres caracteres para describir la tarea.");
    $("formError").hidden = false;
    return;
  }
  if ($("send").disabled) return;
  const tipo = modo();
  const preferencia = tipo === "imagen" ? "" : $("preferencia").value;
  if (tipo === "audio") {
    const form = new FormData();
    form.append("mensaje", mensaje);
    form.append("preferencia", preferencia);
    form.append("archivo", $("archivo").files[0]);
    send("audio", form);
  } else {
    const archivos = tipo === "texto" ? await projectReading : [];
    if (projectIssue) {
      label("formError", projectIssue);
      $("formError").hidden = false;
      return;
    }
    send("tareas", {mensaje, modo: tipo, preferencia, archivos});
  }
};
$("chatForm").onsubmit = event => {
  event.preventDefault();
  const mensaje = $("chatMessage").value.trim();
  if (mensaje.length < 3 || running(task)) return;
  send("tareas/" + selected + "/mensajes", {mensaje, modo: task.flujo?.modo || "texto", preferencia: ""}, true);
};
$("retry").onclick = () => send("tareas/" + selected + "/reiniciar");
$("resume").onclick = () => send("tareas/" + selected + "/reanudar");
$("edit").onclick = () => {
  const {request, flujo} = task;
  window.addEventListener("hashchange", () => {
    clearAudio();
    changeMode(flujo?.modo || "texto");
    preferred = flujo?.preferencia || "";
    $("preferencia").value = preferred;
    if ($("preferencia").selectedIndex < 0) $("preferencia").value = "";
    fill(request);
    if (modo() === "audio") label("audioName", "Vuelve a elegir el audio para esta nueva tarea");
  }, {once: true});
  location.hash = "#nueva";
};
window.addEventListener("hashchange", route);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) clearTimeout(timer);
  else refresh();
});
audioChanged();
route();
