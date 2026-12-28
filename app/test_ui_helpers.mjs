/**
 * Suite unitaria JS (Node built-in `node:test`) para funciones puras de `app/ui.js` (E10, E12, E13, E14, E19).
 * Ejecutar con: `node --test app/test_ui_helpers.mjs`
 */
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const uiSource = fs.readFileSync(path.join(__dirname, "ui.js"), "utf8");

function loadUiPureHelpers() {
  const ctx = vm.createContext({
    Intl,
    URLSearchParams,
    Headers,
    FormData: class FormData {},
    Set,
    Map,
    Int32Array,
    Number,
    String,
    Boolean,
    Array,
    Object,
    Math,
    Date,
    JSON,
    RegExp,
    Proxy,
    Error,
    Promise,
    setTimeout: () => 0,
    clearTimeout: () => {},
    setInterval: () => 0,
    clearInterval: () => {},
  });
  ctx.globalThis = ctx;
  vm.runInContext(uiSource, ctx, { filename: "app/ui.js" });
  assert.ok(ctx.OR27_UI_PURE, "app/ui.js debe exportar globalThis.OR27_UI_PURE");
  return ctx.OR27_UI_PURE;
}

const UI = loadUiPureHelpers();

test("E10 + E14: formatGovKpiSlo muestra disponibilidad y burn rate reales y jamás enmascara errores HTTP como 100% Saludable", () => {
  assert.equal(UI.formatGovKpiSlo({ status: "rejected", reason: new Error("HTTP 500") }), "No disponible (error HTTP)");
  assert.equal(UI.formatGovKpiSlo(null), "No disponible (error HTTP)");
  assert.equal(
    UI.formatGovKpiSlo({ status: "fulfilled", value: { slos: { ventana_eventos: 0, disponibilidad_pct: 100, burn_rate_1h: 0 } } }),
    "Sin muestra (0 tareas)"
  );
  assert.equal(
    UI.formatGovKpiSlo({
      status: "fulfilled",
      value: { slos: { ventana_eventos: 25, disponibilidad_pct: 96.0, burn_rate_1h: 4.0 } },
    }),
    "96.0% · Burn 4.00x"
  );
});

test("E10 + E14: formatGovKpiGcpKeys, formatGovKpiProtocols y formatGovKpiActiveKeys reportan error explícito ante fallo HTTP", () => {
  assert.equal(UI.formatGovKpiGcpKeys({ status: "rejected", reason: new Error("HTTP 403") }), "No disponible (error HTTP)");
  assert.equal(UI.formatGovKpiGcpKeys({ status: "fulfilled", value: { claves_con_riesgo: 0 } }), "0 riesgos detectados");
  assert.equal(UI.formatGovKpiGcpKeys({ status: "fulfilled", value: { claves_con_riesgo: 2 } }), "2 alertas IAM");

  assert.equal(UI.formatGovKpiProtocols({ status: "rejected", reason: new Error("HTTP 405") }), "No disponible (error HTTP)");
  assert.equal(
    UI.formatGovKpiProtocols({ status: "fulfilled", value: { total_herramientas: 12, acp_disponible: true } }),
    "MCP (12 tools) + ACP v1"
  );

  assert.equal(UI.formatGovKpiActiveKeys({ status: "rejected" }), "No disponible (error HTTP)");
  assert.equal(
    UI.formatGovKpiActiveKeys({
      status: "fulfilled",
      value: { claves: [{ status: "active" }, { status: "rotating_grace" }, { status: "revoked" }] },
    }),
    "2 activas (3 total)"
  );
});

test("E12: shouldIngestEventSeq deduplica estrictamente por seq monótono y preserva eventos sin seq", () => {
  const seen = new Set();
  let maxSeq = 0;

  let r = UI.shouldIngestEventSeq({ seq: 1, event_type: "RUN_STARTED" }, seen, maxSeq);
  assert.deepEqual({ ...r }, { ingest: true, nextMaxSeq: 1 });
  maxSeq = r.nextMaxSeq;

  // Evento duplicado con seq=1 debe rechazarse
  r = UI.shouldIngestEventSeq({ seq: 1, event_type: "RUN_STARTED" }, seen, maxSeq);
  assert.deepEqual({ ...r }, { ingest: false, nextMaxSeq: 1 });

  // Evento fuera de orden seq=5 seguido de seq=3: ambos nuevos se aceptan, maxSeq permanece en 5
  r = UI.shouldIngestEventSeq({ seq: 5, event_type: "STEP_STARTED" }, seen, maxSeq);
  assert.deepEqual({ ...r }, { ingest: true, nextMaxSeq: 5 });
  maxSeq = r.nextMaxSeq;

  r = UI.shouldIngestEventSeq({ seq: 3, event_type: "CONSOLE_CHUNK" }, seen, maxSeq);
  assert.deepEqual({ ...r }, { ingest: true, nextMaxSeq: 5 });
});

test("E13: syncCanonicalLanesSelect sincroniza opciones desde carriles_canonicos del backend preservando selección válida", () => {
  const mockSelect = { value: "axion_arm64", options: [] };
  const ok = UI.syncCanonicalLanesSelect(
    mockSelect,
    ["auto", "cloud_run_job", "axion_arm64", "e2b_sandbox"],
    {
      auto: "Automático",
      cloud_run_job: "Cloud Run Jobs",
      axion_arm64: "Google Axion Arm64",
      e2b_sandbox: "E2B Firecracker",
    }
  );
  assert.equal(ok, true);
  assert.equal(mockSelect.options.length, 4);
  assert.equal(mockSelect.value, "axion_arm64");
  assert.equal(mockSelect.options[2].textContent, "Google Axion Arm64");
});

test("Funciones puras auxiliares: durationText, classifyFile, humanSize y computeUnifiedDiff", () => {
  assert.equal(UI.durationText(125), "2:05");
  assert.equal(UI.durationText(-1), "");
  assert.equal(UI.classifyFile("modelo.xlsx"), "Tabla");
  assert.equal(UI.classifyFile("podcast.wav"), "Audio");
  assert.equal(UI.humanSize(2048), "2.0 KiB");

  const diffIgual = UI.computeUnifiedDiff("a\nb", "a\nb", "t1", "t2");
  assert.equal(diffIgual.length, 1);
  assert.match(diffIgual[0].text, /Sin diferencias/);

  const diffCambio = UI.computeUnifiedDiff("hola\nmundo", "hola\nor27", "t1", "t2");
  assert.ok(diffCambio.some(l => l.cls === "diffDel" && l.text === "- mundo"));
  assert.ok(diffCambio.some(l => l.cls === "diffAdd" && l.text === "+ or27"));
});
