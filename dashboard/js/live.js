import {store, onEvent, onState} from "./store.js";
import {liveSummary, liveKpis} from "./logic.js";

const $ = (s) => document.querySelector(s);

// B2.16 Live tab: summary sentence and KPI cards.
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
  };
  onEvent(render);
  onState(render);
  render();
}
