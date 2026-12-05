import {store, onConnection, onState, onHello} from "./js/store.js";
import {connectWs} from "./js/ws.js";
import {api} from "./js/api.js";
import {initTimeline} from "./js/timeline.js";
import {initTopbar} from "./js/topbar.js";
import {initLogsVsBody} from "./js/logsvsbody.js";
import {initAlertCard} from "./js/alertcard.js";
import {initMap} from "./js/map.js";
import {initDoor} from "./js/door.js";
import {initCsfChips} from "./js/csf.js";
import {initLive} from "./js/live.js";
import {initControls} from "./js/controls.js";
import {initSound} from "./js/sound.js";

// --- ML6: what the ML layer thinks (state.ml from the sensing engine, #371) ---
// Pure functions of the state so node tests run them without a browser.
// No state.ml (older backend, no model) or mode "off": nothing is rendered and the card stays as before.
const ML_DECISIONS = [["presence", "Presence"], ["zone", "Zone"], ["count", "People"]];
export const ML_MISMATCH = "Sensing sees someone, door count is 0";
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const mlOn = (ml) => !!ml && typeof ml === "object" && ml.mode !== "off";

// One line per decision: "Zone: Desk (DESK-01) 0.81 · ML". ML only when it drives the decision (mode auto and
// used); otherwise the rule decides and the ML output is advisory, or "not adopted" when the model did not beat
// the rules offline (adopted: false). A null decision is skipped.
const mlBy = (ml, d) => (ml.mode === "auto" && d.used === true ? "ML" : d.adopted === false ? "not adopted, rules decide" : "advisory");
export function mlLines(state, zoneLabels = {}) {
  const ml = state?.ml;
  if (!mlOn(ml)) return [];
  const out = [];
  for (const [key, name] of ML_DECISIONS) {
    const d = ml[key];
    if (!d || typeof d !== "object") continue;
    const label = key === "zone" && d.label != null ? zoneLabels[d.label] ?? d.label : d.label ?? "none";
    const p = Number.isFinite(d.p) ? ` ${d.p.toFixed(2)}` : "";
    const by = mlBy(ml, d);
    out.push({key, used: by === "ML", text: `${name}: ${label}${p} · ${by}`});
  }
  return out;
}

export function mlHtml(state, zoneLabels = {}) {
  const lines = mlLines(state, zoneLabels);
  const mismatch = mlOn(state?.ml) && state.ml.count_mismatch === true;
  if (!lines.length && !mismatch) return "";
  return lines.map((l) => `<span class="ml-line" data-used="${l.used}">${esc(l.text)}</span>`).join("") +
    (mismatch ? `<span class="ml-note">${ML_MISMATCH}</span>` : "");
}

// The lines live in the Sensing card; the box exists only while there is something to show.
function initMl() {
  const labels = {};
  let shown = "";
  const render = () => {
    const html = mlHtml(store.state, labels);
    if (html === shown) return;
    shown = html;
    let box = document.querySelector("#ml-lines");
    if (!html) { box?.remove(); return; }
    if (!box) {
      box = Object.assign(document.createElement("div"), {id: "ml-lines", className: "ml-lines"});
      box.setAttribute("aria-label", "ML decisions");
      document.querySelector("#kpi-sensing").append(box);
    }
    box.innerHTML = html;
  };
  api("/api/config/room").then((cfg) => {
    for (const [id, z] of Object.entries(cfg?.zones || {})) if (z?.label) labels[id] = z.label;
    shown = "";
    render();
  }).catch(() => { /* no config: zone ids are shown */ });
  onState(render);
  render();
}

function start() {
  const toast = document.querySelector("#toast");
  let toastTimer;
  const say = (t) => {
    toast.textContent = t;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toast.textContent = ""; }, 4000);
  };

  onConnection((c) => {
    document.body.classList.toggle("online", c);
    initTopbar();
  });
  onState(initTopbar);
  onHello(initTopbar);
  initTopbar();
  initTimeline();
  initLogsVsBody();
  initAlertCard(say);
  initMap();
  initDoor();
  initCsfChips();
  initLive();
  initMl();
  connectWs();

  initControls(say);
  initSound();

  if (new URLSearchParams(location.search).get("dev") === "1") {
    import("./js/devpanel.js").then((m) => m.initDevPanel());
  }
}

if (typeof document !== "undefined") start(); // node tests import the pure functions only
