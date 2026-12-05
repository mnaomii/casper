import {store, onEvent} from "./store.js";
import {showAlert, onShownAlert} from "./alertcard.js";
import {api} from "./api.js";
import {hhmmss, isLogEvent, logSays, roomSays, checkMark, buildEvidenceMap} from "./logic.js";

const MAX_ROWS = 300;
const $ = (s) => document.querySelector(s);
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};

export function initLogsVsBody() {
  const body = $("#lvb-body");
  const filters = $("#lvb-filters");
  const bAll = el("button", "chip-filter", "All");
  const bSus = el("button", "chip-filter", "Suspicious");
  const sel = el("select");
  bAll.id = "lvb-filter-all";
  bSus.id = "lvb-filter-suspicious";
  sel.id = "lvb-filter-host";
  sel.setAttribute("aria-label", "Host");
  sel.append(new Option("All hosts", ""));
  filters.replaceChildren(bAll, bSus, sel);
  const hosts = new Set();
  let onlySus = false;
  let picked = null;
  let shownId = null; // B2.21: rows that are evidence of the alert on the card are highlighted

  const render = () => {
    bAll.setAttribute("aria-pressed", String(!onlySus));
    bSus.setAttribute("aria-pressed", String(onlySus));
    const evs = store.events;
    const rows = [];
    const evidence = buildEvidenceMap(evs);
    for (let i = evs.length - 1; i >= 0 && rows.length < MAX_ROWS; i--) {
      const ev = evs[i];
      if (!isLogEvent(ev)) continue;
      if (sel.value && ev.host !== sel.value) continue;
      const c = checkMark(ev, evidence, evs);
      if (onlySus && c.kind !== "bad") continue;
      const tr = el("tr", `lvb-row check-${c.kind}${c.acked ? " acked" : ""}`);
      tr.dataset.eventId = ev.id;
      tr.dataset.host = ev.host || "";
      tr.append(el("td", "lvb-time", hhmmss(ev.ts)), el("td", "lvb-log", logSays(ev)),
        el("td", "lvb-room", roomSays(ev, evs)), el("td", "lvb-check", c.label ? `${c.mark} ${c.label}` : c.mark));
      if (c.kind === "bad") { tr.dataset.alertId = c.alertId; tr.dataset.alertType = c.alertType;
        if (c.alertId === shownId) tr.classList.add("current");
        tr.tabIndex = 0;
        if (ev.id === picked) {
          const a = el("a", "", "Report");
          a.id = "lvb-open-report";
          a.href = `/api/report/${encodeURIComponent(c.alertId)}`;
          a.target = "_blank";
          a.rel = "noopener";
          tr.querySelector(".lvb-check").append(" ", a);
        }
      }
      rows.push(tr);
    }
    if (!rows.length) { // B2.22 empty state: say it is watching, not broken
      const td = el("td", "", onlySus ? "Nothing suspicious so far." : sel.value ? `No log events from ${sel.value} yet.`
        : "Watching. Log events appear here as they arrive.");
      td.colSpan = 4;
      rows.push(el("tr", "lvb-empty"));
      rows[0].append(td);
    }
    body.replaceChildren(...rows);
  };
  const seen = (ev) => {
    if (ev.host && !hosts.has(ev.host)) { hosts.add(ev.host); sel.append(new Option(ev.host, ev.host)); }
  };
  store.events.forEach(seen);
  onShownAlert((a) => { shownId = a?.id ?? null; render(); });
  onEvent((ev) => { seen(ev); render(); });
  bAll.onclick = () => { onlySus = false; render(); };
  bSus.onclick = () => { onlySus = true; render(); };
  sel.onchange = render;
  const pick = (e) => {
    const tr = e.target.closest("tr.check-bad");
    if (!tr || e.target.closest("a")) return;
    picked = tr.dataset.eventId;
    showAlert(tr.dataset.alertId);
    render();
  };
  body.onclick = pick;
  body.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(e); } };

  let covLoaded = false;
  const loadCoverage = () => {
    if (covLoaded) return;
    covLoaded = true;
    api("/api/csf/coverage", {}).then(({rows, functions = {}}) => {
      let prev = null;
      $("#cov-body").replaceChildren(...rows.map((r) => {
        const tr = document.createElement("tr");
        // the function name only where a new group starts
        const fn = r.function === prev ? "" : functions[r.function] || r.function;
        prev = r.function;
        for (const t of [fn, `${r.id} ${r.title}`, r.implemented_by.join(", "), r.limits]) {
          const td = document.createElement("td");
          td.textContent = t;
          tr.append(td);
        }
        return tr;
      }));
    }).catch(() => {
      covLoaded = false;
      $("#cov-body").textContent = "Coverage unavailable";
    });
  };

  const TABS = ["live", "timeline", "coverage", "setup"];
  const show = (which) => {
    if (which === "coverage") loadCoverage();
    for (const n of TABS) {
      $(`#panel-${n}`).hidden = n !== which;
      $(`#tab-${n}`).setAttribute("aria-selected", String(n === which));
    }
  };
  for (const n of TABS) $(`#tab-${n}`).onclick = () => show(n);
  show("live");
  render();
}
