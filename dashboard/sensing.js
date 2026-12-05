// Sensing debug page (card A5.1): live per-link z charts, rate, RSSI and node status.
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
    box.innerHTML = "<b>N" + n + "</b> " + (info.online ? "online" : "offline") + "<br>" +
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
  return { ts: Date.now() / 1000, mode: "sim", sensing: mock.sensing, occupancy: links["0-3"].active ? 1 : 0, links, nodes, calibration: mock.calibration };
}

function startMock() {
  renderStatus();
  setInterval(() => onState(mockState()), 200);
}

// ---------------------------------------------------------------- config
function loadConfig() {
  if (location.protocol === "file:") return Promise.resolve();
  return fetch("/api/config/room").then((r) => (r.ok ? r.json() : null)).then((cfg) => {
    const s = cfg && cfg.sensing;
    if (s && typeof s.z_on === "number") zOn = s.z_on;
    if (s && typeof s.z_off === "number") zOff = s.z_off;
  }).catch(() => {});
}

function init() {
  LINKS.forEach(buildChart);
  renderNodes({});
  renderStatus();
  loadConfig().then(() => {
    LINKS.forEach(buildChart);
    LINKS.forEach(renderChart);
    if (MOCK) startMock(); else connect();
  });
}

document.addEventListener("DOMContentLoaded", init);
