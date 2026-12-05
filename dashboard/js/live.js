import {store, onEvent, onState} from "./store.js";
import {liveSummary, liveKpis, deskLine} from "./logic.js";

const $ = (s) => document.querySelector(s);

// B2.16 Live tab: summary sentence, KPI cards and the DESK-01 status line.
export function initLive() {
  const render = () => {
    const st = store.state;
    $("#summary-text").textContent = liveSummary(store.events, st);
    const k = liveKpis(store.events, st, st?.ts ?? Date.now() / 1000);
    for (const [id, v] of Object.entries(k)) {
      const value = $(`#kpi-${id} .kpi-value`), sub = $(`#kpi-${id} .kpi-sub`);
      value.textContent = v.value;
      value.dataset.sev = v.sev ?? "";
      value.dataset.trust = sub.dataset.trust = v.trust ?? "";
      sub.textContent = v.sub;
    }
    // B2.19: the card shows the agent's real state and last command result; no agent, no buttons.
    const d = deskLine(st?.agents?.["DESK-01"], store.events, "DESK-01");
    $("#desk-status").textContent = d.text;
    const last = $("#desk-last");
    last.textContent = d.last;
    last.dataset.ok = d.lastOk === null ? "" : String(d.lastOk);
    for (const b of [$("#btn-lock-desk01"), $("#btn-release-desk01")]) {
      b.disabled = d.status === "disconnected";
      b.title = b.disabled ? "No agent connected on DESK-01" : "";
    }
  };
  onEvent(render);
  onState(render);
  render();
}
