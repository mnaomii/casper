import {store, onEvent, onState} from "./store.js";
import {liveSummary, liveKpis, agentStatus} from "./logic.js";

const $ = (s) => document.querySelector(s);

// B2.16 Live tab: summary sentence, KPI cards and the DESK-01 status line.
export function initLive() {
  const render = () => {
    const st = store.state;
    $("#summary-text").textContent = liveSummary(store.events, st);
    const k = liveKpis(store.events, st, st?.ts ?? Date.now() / 1000);
    for (const [id, v] of Object.entries(k)) {
      const value = $(`#kpi-${id} .kpi-value`);
      value.textContent = v.value;
      value.dataset.sev = v.sev ?? "";
      $(`#kpi-${id} .kpi-sub`).textContent = v.sub;
    }
    const ag = st?.agents?.["DESK-01"];
    $("#desk-status").textContent = ag ? `agent ${agentStatus(ag)}` : "no agent";
  };
  onEvent(render);
  onState(render);
  render();
}
