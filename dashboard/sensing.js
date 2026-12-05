// Sensing debug page (cards A5.1, A5.2, A5.3, A5.4): live per-link z charts, rate, RSSI, node status, calibration wizard.
// Data: /ws/ui {"kind":"state"} messages at 5 Hz, or a local generator with ?mock=1.
"use strict";

const LINKS = ["0-1", "1-2", "2-3", "0-3", "0-2", "1-3"];
const NODES = ["0", "1", "2", "3"];
const N_SAMPLES = 150;          // 30 s at 5 Hz
const W = 300, H = 120, Z_MAX = 20;
const PARAMS = new URLSearchParams(location.search);
const MOCK = PARAMS.get("mock") === "1";
const TOKEN = window.BVL_TOKEN || PARAMS.get("token") || "";

let zOn = 5, zOff = 3;
// From room.yaml (A1.14): device names instead of N0..N3, and only the links the room has (no 1-2 in the 2-board
// layout: laptop and phone only transmit). Defaults until the config arrives (or with file:// / ?mock=1).
let nodeNames = {};
let roomLinks = null;
let doorLink = "0-3";
let wsState = MOCK ? "MOCK" : "connecting";
let lastState = null;
const samples = {};
const active = {};
LINKS.forEach((l) => { samples[l] = []; active[l] = false; });

const SVG_NS = "http://www.w3.org/2000/svg";

function el(id) { return document.getElementById(id); }

function svgEl(tag, attrs) {
  const node = document.createElementNS(SVG_NS, tag);
  Object.entries(attrs || {}).forEach(([k, v]) => node.setAttribute(k, String(v)));
  return node;
}

function yFor(z) { return H - (Math.max(0, Math.min(Z_MAX, z)) / Z_MAX) * H; }

function pushSample(link, z) {
  const ring = samples[link];
  ring.push(typeof z === "number" && isFinite(z) ? z : 0);
  if (ring.length > N_SAMPLES) ring.splice(0, ring.length - N_SAMPLES);
}

function buildChart(link) {
  const svg = el("chart-" + link);
  if (!svg) return;
  svg.textContent = "";
  const title = svgEl("title");
  title.textContent = link;
  svg.appendChild(title);
  [5, 10, 15].forEach((z) => svg.appendChild(svgEl("line", { x1: 0, x2: W, y1: yFor(z), y2: yFor(z), class: "grid-line" })));
  svg.appendChild(svgEl("line", { x1: 0, x2: W, y1: yFor(zOn), y2: yFor(zOn), class: "z-on", "data-role": "z-on" }));
  svg.appendChild(svgEl("line", { x1: 0, x2: W, y1: yFor(zOff), y2: yFor(zOff), class: "z-off", "data-role": "z-off" }));
  const label = svgEl("text", { x: 3, y: 10, class: "axis" });
  label.textContent = "z";
  svg.appendChild(label);
  const top = svgEl("text", { x: W - 3, y: 10, class: "axis", "text-anchor": "end" });
  top.textContent = String(Z_MAX);
  svg.appendChild(top);
  svg.appendChild(svgEl("polyline", { class: "trace", points: "", "data-role": "trace" }));
}

function renderChart(link) {
  const svg = el("chart-" + link);
  if (!svg) return;
  const trace = svg.querySelector('[data-role="trace"]');
  const ring = samples[link];
  const step = W / (N_SAMPLES - 1);
  const offset = N_SAMPLES - ring.length;
  trace.setAttribute("points", ring.map((z, i) => ((offset + i) * step).toFixed(1) + "," + yFor(z).toFixed(1)).join(" "));
  trace.setAttribute("class", active[link] ? "trace active" : "trace");
}

function setBanner(sensing) {
  const b = el("banner");
  if (sensing === "replay") {
    b.className = "replay"; b.textContent = "REPLAY";
  } else if (sensing === "blinded" || sensing === "uncalibrated") {
    b.className = "alarm"; b.textContent = sensing.toUpperCase();
  } else {
    b.className = ""; b.textContent = "";
  }
}

function renderStatus() {
  const s = lastState || {};
  el("top-status").innerHTML = "sensing <b>" + (s.sensing || "-") + "</b> &nbsp; occupancy <b>" +
    (s.occupancy === undefined ? "-" : s.occupancy) + "</b> &nbsp; <b>" + wsState + "</b>";
}

function renderNodes(nodes) {
  NODES.forEach((n) => {
    const box = el("node-" + n);
    const info = (nodes || {})[n] || {};
    box.className = info.online ? "node online" : "node";
    const rx = typeof info.rx_rate === "number" ? info.rx_rate.toFixed(0) : "-";
    box.innerHTML = "<b>" + nodeLabel(n) + "</b> " + (info.online ? "online" : "offline") + "<br>" +
      (info.chip || "?") + " fw " + (info.fw || "?") + " &middot; rx " + rx + "/s";
  });
}

function onState(state) {
  lastState = state || {};
  const links = lastState.links || {};
  LINKS.forEach((l) => {
    const info = links[l] || {};
    pushSample(l, info.z);
    active[l] = !!info.active;
    renderChart(l);
    const rate = typeof info.rate_hz === "number" ? info.rate_hz.toFixed(1) : "-";
    const rssi = info.rssi === null || info.rssi === undefined ? "-" : info.rssi + " dBm";
    el("stats-" + l).textContent = "rate " + rate + " Hz  rssi " + rssi;
  });
  renderNodes(lastState.nodes);
  setBanner(lastState.sensing);
  renderStatus();
  renderWizard(lastState);
  countConfusion(lastState);
  renderMl(lastState);
  if (typeof window.onSensingState === "function") window.onSensingState(lastState);
}

function connect() {
  const proto = location.protocol === "https:" ? "wss://" : "ws://";
  const ws = new WebSocket(proto + location.host + "/ws/ui");
  ws.onopen = () => { wsState = "LIVE"; renderStatus(); };
  ws.onclose = () => { wsState = "disconnected (retrying)"; renderStatus(); setTimeout(connect, 2000); };
  ws.onerror = () => { wsState = "error"; renderStatus(); };
  ws.onmessage = (msg) => {
    let data;
    try { data = JSON.parse(msg.data); } catch (e) { return; }
    if (data && data.kind === "state") onState(data.state);
  };
}

// ---------------------------------------------------------------- mock
const mock = { t0: Date.now(), sensing: "ok", calibration: { empty_at: null, zones: [], templates: {} } };

function mockState() {
  const t = (Date.now() - mock.t0) / 1000;
  const links = {};
  LINKS.forEach((l, i) => {
    let z = 2 + 1.5 * Math.sin(t / (3 + i) + i) + 0.4 * Math.sin(t * 1.7 + i * 2);
    if (l === "0-3" && t % 10 < 1.5) z = 12 + 4 * Math.sin(t * 4);
    z = Math.max(0, z);
    links[l] = { z: Math.round(z * 100) / 100, active: z > zOn, rate_hz: 50 + Math.sin(t + i) * 1.5, rssi: -45 + Math.round(Math.sin(t / 5 + i) * 2) };
  });
  const nodes = {};
  NODES.forEach((n) => { nodes[n] = { online: true, last_seen: Date.now() / 1000, chip: "esp32", fw: "0.1.0", rx_rate: 150, port: "COM" + (5 + Number(n)), channel: 11 }; });
  // A5.4 mock: a person walks door -> desk -> workbench -> rack -> away (8 s each); the "classifier"
  // is right about 80 % of the time, otherwise it reports a random zone or nothing.
  const walk = ["door", "desk", "workbench", "rack", null];
  const truth = walk[Math.floor(t / 8) % walk.length];
  let predicted = truth;
  if (Math.random() < 0.2) {
    const pick = Math.floor(Math.random() * (walk.length));
    predicted = walk[pick];
  }
  const zones = {};
  ["door", "desk", "workbench", "rack"].forEach((z) => {
    zones[z] = { occupied: z === predicted, presumed: false, last_motion: z === predicted ? Date.now() / 1000 : null, score: z === predicted ? 0.8 : 0.05 };
  });
  // ML6 mock: zone and presence driven by the model, the people count only advisory.
  const wobble = 0.08 * Math.sin(t * 1.3);
  const ml = {
    mode: "auto",
    presence: { label: truth ? "occupied" : "empty", p: Math.min(1, 0.88 + wobble), used: true, adopted: true },
    zone: { label: predicted || null, p: predicted ? 0.72 + wobble : 0.55, used: true, adopted: true },
    count: { label: truth ? "1" : "0", p: 0.64 + wobble, used: false, adopted: false },
    model_date: "2026-12-05",
    count_mismatch: false,
  };
  return { ts: Date.now() / 1000, mode: "sim", sensing: mock.sensing, occupancy: predicted ? 1 : 0, zones, links, nodes, calibration: mock.calibration, ml };
}

function startMock() {
  renderStatus();
  setInterval(() => onState(mockState()), 200);
}

// ---------------------------------------------------------------- calibration wizard (A5.2)
const ZONES = ["door", "desk", "workbench", "rack"];
const zoneLabels = { door: "Entrance", desk: "Desk", workbench: "Workbench", rack: "Rack" };
let wizardBusy = false;

function wizardButtons() {
  return [el("btn-empty")].concat(ZONES.map((z) => el("btn-zone-" + z))).filter(Boolean);
}

function setWizardMsg(text, isError) {
  const m = el("wizard-msg");
  m.textContent = text;
  m.className = isError ? "error" : "";
}

function renderTemplate(zone, vec) {
  const svg = el("tpl-" + zone);
  if (!svg) return;
  svg.textContent = "";
  if (!Array.isArray(vec) || vec.length !== LINKS.length) {
    const t = svgEl("text", { x: 60, y: 28, "text-anchor": "middle" });
    t.textContent = "not calibrated";
    svg.appendChild(t);
    return;
  }
  const bw = 120 / LINKS.length;
  vec.forEach((v, i) => {
    const h = Math.max(0, Math.min(1, Number(v) || 0)) * 38;
    svg.appendChild(svgEl("rect", { x: i * bw + 2, y: 40 - h, width: bw - 4, height: h }));
    const t = svgEl("text", { x: i * bw + bw / 2, y: 47, "text-anchor": "middle" });
    t.textContent = LINKS[i];
    svg.appendChild(t);
  });
}

function pad2(n) { return String(n).padStart(2, "0"); }

function renderWizard(state) {
  const cal = (state && state.calibration) || {};
  const done = cal.zones || [];
  const templates = cal.templates || {};
  ZONES.forEach((z) => {
    renderTemplate(z, templates[z]);
    const tick = el("tick-" + z);
    if (tick) tick.textContent = done.indexOf(z) >= 0 ? "✓" : "";
  });
  const at = el("empty-at");
  if (at) {
    if (typeof cal.empty_at === "number") {
      const d = new Date(cal.empty_at * 1000);
      at.textContent = "Empty calibration: " + pad2(d.getHours()) + ":" + pad2(d.getMinutes()) + ":" + pad2(d.getSeconds());
    } else {
      at.textContent = "Empty calibration: none";
    }
  }
  const btn = el("btn-empty");
  if (btn) btn.style.display = state && state.sensing === "replay" ? "none" : "";
}

function startCountdown(seconds) {
  const prog = el("wizard-progress");
  const end = Date.now() + seconds * 1000;
  const tick = () => {
    const left = Math.max(0, Math.ceil((end - Date.now()) / 1000));
    prog.textContent = left + " s";
    return left;
  };
  tick();
  const timer = setInterval(() => { if (tick() <= 0) clearInterval(timer); }, 250);
  return { stop: () => clearInterval(timer), end };
}

function fakeTemplate(zone) {
  const base = { door: [0.2, 0.1, 0.1, 0.9, 0.3, 0.3], desk: [0.9, 0.1, 0.1, 0.2, 0.3, 0.3],
                 workbench: [0.1, 0.9, 0.1, 0.1, 0.3, 0.3], rack: [0.1, 0.1, 0.9, 0.2, 0.3, 0.3] }[zone];
  const n = Math.sqrt(base.reduce((a, v) => a + v * v, 0));
  return base.map((v) => v / n);
}

function startWizardStep(kind, zone, seconds) {
  if (wizardBusy) return;
  wizardBusy = true;
  wizardButtons().forEach((b) => { b.disabled = true; });
  setWizardMsg(kind === "empty" ? "Stay OUTSIDE the square and keep still"
    : "Walk around inside the " + (zoneLabels[zone] || zone) + " zone", false);
  const countdown = startCountdown(seconds);
  const finish = (ok, text) => {
    countdown.stop();
    el("wizard-progress").textContent = "";
    setWizardMsg(text, !ok);
    wizardBusy = false;
    wizardButtons().forEach((b) => { b.disabled = false; });
  };

  if (MOCK) {
    setTimeout(() => {
      if (kind === "empty") {
        mock.calibration.empty_at = Date.now() / 1000;
      } else {
        mock.calibration.templates[zone] = fakeTemplate(zone);
        if (mock.calibration.zones.indexOf(zone) < 0) mock.calibration.zones.push(zone);
      }
      finish(true, "Done");
    }, seconds * 1000);
    return;
  }

  const url = kind === "empty" ? "/api/control/calibrate_empty" : "/api/control/calibrate_zone";
  const body = kind === "empty" ? { seconds } : { zone, seconds };
  // No fetch timeout: the server may answer only when the calibration is over.
  fetch(url, {
    method: "POST",
    headers: { "Authorization": "Bearer " + TOKEN, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  }).then((r) => r.text().then((text) => {
    if (r.ok) finish(true, "Done");
    else finish(false, "Error " + r.status + ": " + text);
  })).catch((err) => finish(false, "Error: " + err));
}

function initWizard() {
  const btn = el("btn-empty");
  if (btn) btn.addEventListener("click", () => startWizardStep("empty", null, 30));
  ZONES.forEach((z) => {
    const b = el("btn-zone-" + z);
    if (b) b.addEventListener("click", () => startWizardStep("zone", z, 20));
  });
  renderWizard(null);
}

// ---------------------------------------------------------------- live confusion (A5.4)
const CONF_ROWS = ["door", "desk", "workbench", "rack", "empty"];      // true label
const CONF_COLS = ["door", "desk", "workbench", "rack", "none"];       // predicted
const CONF_KEYS = { "1": "door", "2": "desk", "3": "workbench", "4": "rack", "0": "empty" };
let confTrue = null;
let confCounts = {};

function confReset() {
  confCounts = {};
  CONF_ROWS.forEach((r) => { confCounts[r] = {}; CONF_COLS.forEach((c) => { confCounts[r][c] = 0; }); });
  renderConfusion();
}

// Predicted zone = first zone (door, desk, workbench, rack) with occupied: true, else "none".
function predictedZone(state) {
  const zones = (state && state.zones) || {};
  for (const z of ["door", "desk", "workbench", "rack"]) {
    if (zones[z] && zones[z].occupied) return z;
  }
  return "none";
}

function isCorrect(row, col) {
  return row === col || (row === "empty" && col === "none");
}

function countConfusion(state) {
  if (!confTrue) return;              // only count while a true label is set
  confCounts[confTrue][predictedZone(state)] += 1;
  renderConfusion();
}

function pct(num, den) {
  return den ? Math.round((100 * num) / den) + " %" : "n/a";
}

function renderConfusion() {
  const table = el("confusion");
  if (!table) return;
  let html = "<tr><th>true \\ predicted</th>" + CONF_COLS.map((c) => "<th>" + c + "</th>").join("") + "<th>accuracy</th></tr>";
  let okAll = 0, totalAll = 0;
  CONF_ROWS.forEach((r) => {
    let ok = 0, total = 0;
    const cells = CONF_COLS.map((c) => {
      const n = confCounts[r][c];
      total += n;
      if (isCorrect(r, c)) ok += n;
      return "<td" + (isCorrect(r, c) ? ' class="diag"' : "") + ">" + n + "</td>";
    }).join("");
    okAll += ok; totalAll += total;
    html += "<tr" + (r === confTrue ? ' class="current"' : "") + "><th>" + r + "</th>" + cells + "<td>" + pct(ok, total) + "</td></tr>";
  });
  table.innerHTML = html;
  el("conf-overall").textContent = "Overall accuracy: " + pct(okAll, totalAll) + " (" + totalAll + " samples at 5 Hz)";
}

function setConfTrue(label) {
  confTrue = label;
  CONF_ROWS.forEach((r) => {
    const b = el("btn-true-" + r);
    if (b) b.className = r === label ? "on" : "";
  });
  renderConfusion();
}

function initConfusion() {
  CONF_ROWS.forEach((r) => {
    const b = el("btn-true-" + r);
    if (b) b.addEventListener("click", () => setConfTrue(confTrue === r ? null : r));
  });
  const reset = el("btn-confusion-reset");
  if (reset) reset.addEventListener("click", confReset);
  document.addEventListener("keydown", (ev) => {
    const tag = (ev.target && ev.target.tagName) || "";
    if (ev.ctrlKey || ev.metaKey || ev.altKey || tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
    if (CONF_KEYS[ev.key]) setConfTrue(CONF_KEYS[ev.key]);
  });
  confReset();
}

// ---------------------------------------------------------------- subcarrier heatmap (A5.3)
const HM_COLS = 52, HM_ROWS = 100;    // 52 useful subcarriers x 10 s at 10 Hz
let hmSocket = null, hmTimer = null, hmImage = null;

function hmColour(v) {
  // 0.6 -> blue, 1.0 -> white-ish, 1.4 -> red
  const x = Math.max(0, Math.min(1, (v - 0.6) / 0.8));
  const r = Math.round(x < 0.5 ? 60 + x * 2 * 195 : 255);
  const g = Math.round(x < 0.5 ? 90 + x * 2 * 150 : 240 - (x - 0.5) * 2 * 200);
  const b = Math.round(x < 0.5 ? 255 : 255 - (x - 0.5) * 2 * 215);
  return [r, g, b];
}

function hmPushRow(amps) {
  const canvas = el("heatmap");
  if (!canvas || !Array.isArray(amps)) return;
  const ctx = canvas.getContext("2d");
  if (!hmImage) hmImage = ctx.createImageData(HM_COLS, HM_ROWS);
  const d = hmImage.data;
  d.copyWithin(0, HM_COLS * 4);                   // scroll up one row
  const base = (HM_ROWS - 1) * HM_COLS * 4;
  for (let i = 0; i < HM_COLS; i++) {
    const [r, g, b] = hmColour(Number(amps[i]) || 0);
    d[base + i * 4] = r; d[base + i * 4 + 1] = g; d[base + i * 4 + 2] = b; d[base + i * 4 + 3] = 255;
  }
  ctx.putImageData(hmImage, 0, 0);
}

function hmClear() {
  hmImage = null;
  const canvas = el("heatmap");
  if (canvas) canvas.getContext("2d").clearRect(0, 0, HM_COLS, HM_ROWS);
}

function hmMockRow(t) {
  const out = [];
  for (let i = 0; i < HM_COLS; i++) {
    out.push(1 + 0.25 * Math.sin(i * 0.35 + t * 1.3) * Math.sin(t * 0.4) + 0.05 * (Math.random() - 0.5));
  }
  return out;
}

function hmConnect(link) {
  if (hmSocket) { hmSocket.onclose = null; hmSocket.close(); hmSocket = null; }
  if (hmTimer) { clearInterval(hmTimer); hmTimer = null; }
  hmClear();
  if (MOCK) {
    const t0 = Date.now();
    hmTimer = setInterval(() => hmPushRow(hmMockRow((Date.now() - t0) / 1000 + LINKS.indexOf(link))), 100);
    return;
  }
  const proto = location.protocol === "https:" ? "wss://" : "ws://";
  const ws = new WebSocket(proto + location.host + "/ws/sensing?link=" + encodeURIComponent(link));
  ws.onmessage = (msg) => {
    let data;
    try { data = JSON.parse(msg.data); } catch (e) { return; }
    if (data && data.link === link) hmPushRow(data.amps);
  };
  ws.onclose = () => { if (hmSocket === ws) setTimeout(() => { if (hmSocket === ws) hmConnect(link); }, 3000); };
  hmSocket = ws;
}

function initHeatmap() {
  const sel = el("hm-link");
  if (!sel) return;
  sel.addEventListener("change", () => hmConnect(sel.value));
  hmConnect(sel.value);
}

// ---------------------------------------------------------------- ML decisions (ML6)
// state.ml from the sensing engine (#371): per decision the model's label, its probability and whether it drives
// the decision ("ML") or only advises while the rule decides. No state.ml or mode "off": the section stays hidden.
const ML_DECISIONS = [["presence", "Presence"], ["zone", "Zone"], ["count", "People"]];
const ML_WINDOW_S = 60;                 // sparkline span
const ML_MISMATCH = "Sensing sees someone, door count is 0";
const SPARK_W = 120, SPARK_H = 24;
const mlHistory = { presence: [], zone: [], count: [] };

function mlEsc(s) {
  return String(s).replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
}

function mlOn(ml) { return !!ml && typeof ml === "object" && ml.mode !== "off"; }

function mlProb(d) { return d && typeof d.p === "number" && isFinite(d.p) ? d.p : null; }

// Ring buffer per decision of {t, p} over the last ML_WINDOW_S seconds; p null = no output (gap in the line).
function mlPush(hist, state, nowS) {
  const ml = state && state.ml;
  if (!mlOn(ml)) return;
  ML_DECISIONS.forEach(([key]) => {
    const ring = hist[key];
    if (ring.length && nowS < ring[ring.length - 1].t) ring.length = 0;   // clock went back: replay restarted
    ring.push({ t: nowS, p: mlProb(ml[key]) });
    while (ring.length && ring[0].t < nowS - ML_WINDOW_S) ring.shift();
  });
}

// SVG path of the probability (0 at the bottom, 1 at the top), newest sample at the right edge.
function mlSparkPath(ring, nowS) {
  let d = "", pen = false;
  (ring || []).forEach((s) => {
    if (s.p === null) { pen = false; return; }
    const x = SPARK_W - ((nowS - s.t) / ML_WINDOW_S) * SPARK_W;
    const y = 1 + (1 - Math.max(0, Math.min(1, s.p))) * (SPARK_H - 2);
    d += (pen ? "L" : "M") + x.toFixed(1) + " " + y.toFixed(1);
    pen = true;
  });
  return d;
}

// Everything the section shows, as plain data: null when it is hidden.
function mlView(state, labels) {
  const ml = state && state.ml;
  if (!mlOn(ml)) return null;
  const rows = ML_DECISIONS.map(([key, name]) => {
    const d = ml[key] && typeof ml[key] === "object" ? ml[key] : null;
    const p = mlProb(d);
    let label = "-";
    if (d) label = key === "zone" && d.label != null ? ((labels || {})[d.label] || d.label) : (d.label == null ? "none" : d.label);
    // adopted: the model beat the rules offline; false means the rules decide whatever the mode
    const adopted = !d || typeof d.adopted !== "boolean" ? "-" : d.adopted ? "yes" : "no, rules decide";
    return { key, name, label: String(label), p: p === null ? "-" : p.toFixed(2), adopted,
      by: d ? (ml.mode === "auto" && d.used === true ? "ML" : "advisory") : "-" };
  });
  return {
    mode: ml.mode === "auto" ? "auto: ML drives the decisions it won, rules the rest" : "shadow: advisory only, the rules decide",
    rows,
    model: "Model date: " + (ml.model_date || "unknown"),
    note: ml.count_mismatch === true ? ML_MISMATCH : "",
  };
}

function mlTableHtml(view, hist, nowS) {
  const head = '<tr><th scope="col">Decision</th><th scope="col">Now</th><th scope="col">p</th>' +
    '<th scope="col">Decided by</th><th scope="col">Adopted</th><th scope="col">Last ' + ML_WINDOW_S + " s</th></tr>";
  return head + view.rows.map((r) => '<tr data-by="' + r.by + '"><th scope="row">' + r.name + "</th><td>" + mlEsc(r.label) +
    '</td><td class="num">' + r.p + "</td><td>" + r.by + "</td><td>" + r.adopted +
    '</td><td><svg class="spark" viewBox="0 0 ' + SPARK_W + " " + SPARK_H +
    '" role="img" aria-label="' + r.name + ' probability, last ' + ML_WINDOW_S + ' s"><line class="spark-mid" x1="0" x2="' + SPARK_W +
    '" y1="' + SPARK_H / 2 + '" y2="' + SPARK_H / 2 + '"/><path class="spark-line" d="' + mlSparkPath((hist || {})[r.key], nowS) +
    '"/></svg></td></tr>').join("");
}

function renderMl(state) {
  const sec = el("ml-panel");
  if (!sec) return;
  const nowS = state && typeof state.ts === "number" ? state.ts : Date.now() / 1000;
  mlPush(mlHistory, state, nowS);
  const view = mlView(state, zoneLabels);
  sec.hidden = !view;
  if (!view) return;
  el("ml-mode").textContent = view.mode;
  el("ml-table").innerHTML = mlTableHtml(view, mlHistory, nowS);
  el("ml-model").textContent = view.model;
  el("ml-note").textContent = view.note;
}

// ---------------------------------------------------------------- config
function nodeLabel(n) { return nodeNames[n] || "N" + n; }

function linkLabel(l) {
  const [a, b] = l.split("-");
  const name = nodeNames[a] && nodeNames[b] ? nodeNames[a] + " ↔ " + nodeNames[b] : l;
  return l === doorLink ? name + " (door)" : name;
}

function applyRoomNames() {
  LINKS.forEach((l) => {
    const svg = el("chart-" + l);
    const box = svg && svg.parentElement;
    if (!box) return;
    box.style.display = roomLinks && !roomLinks.includes(l) ? "none" : "";
    const h = box.querySelector("h2");
    if (h) { h.textContent = linkLabel(l); h.title = "link " + l; }
  });
  const sel = el("hm-link");
  if (sel) {
    Array.from(sel.options).forEach((o) => {
      o.setAttribute("value", o.value);      // keep the link id as the value before the label changes
      if (roomLinks && !roomLinks.includes(o.value)) { o.remove(); return; }
      o.textContent = linkLabel(o.value);
    });
  }
  renderNodes((lastState && lastState.nodes) || {});
}

function loadConfig() {
  if (location.protocol === "file:") return Promise.resolve();
  return fetch("/api/config/room").then((r) => (r.ok ? r.json() : null)).then((cfg) => {
    const s = cfg && cfg.sensing;
    if (s && typeof s.z_on === "number") zOn = s.z_on;
    if (s && typeof s.z_off === "number") zOff = s.z_off;
    const zones = (cfg && cfg.zones) || {};
    ZONES.forEach((z) => { if (zones[z] && zones[z].label) zoneLabels[z] = zones[z].label; });
    ZONES.forEach((z) => { const b = el("btn-zone-" + z); if (b) b.textContent = "Walk in " + zoneLabels[z] + " (20 s)"; });
    const nodes = (cfg && cfg.nodes) || {};
    Object.keys(nodes).forEach((n) => { if (nodes[n] && nodes[n].name) nodeNames[String(n)] = String(nodes[n].name); });
    if (cfg && Array.isArray(cfg.links)) roomLinks = cfg.links.map(String);
    if (cfg && cfg.door && cfg.door.link) doorLink = String(cfg.door.link);
    applyRoomNames();
  }).catch(() => {});
}

function init() {
  LINKS.forEach(buildChart);
  initWizard();
  initConfusion();
  renderNodes({});
  renderStatus();
  loadConfig().then(() => {
    LINKS.forEach(buildChart);
    LINKS.forEach(renderChart);
    if (MOCK) startMock(); else connect();
    initHeatmap();
  });
}

document.addEventListener("DOMContentLoaded", init);
