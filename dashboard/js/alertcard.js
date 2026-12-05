import {store, onEvent, onState} from "./store.js";
import {api} from "./api.js";
import {pickAlert, ackedIds, hhmmss, agentStatus, SEV_WORD} from "./logic.js";

const $ = (s) => document.querySelector(s);
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};

let pinned = null;
let rerender = () => {};
// Show a specific alert (not just the newest) until the user returns to the latest.
export function showAlert(id) { pinned = id; rerender(); }

export function initAlertCard(say = () => {}) {
  const card = $("#alert-card");
  const title = el("h2", "", "No active alert");
  title.id = "alert-title";
  const sev = el("span");
  sev.id = "alert-severity";
  const time = el("span");
  time.id = "alert-time";
  const expl = el("p");
  expl.id = "alert-explanation";
  const resp = el("p");
  resp.id = "alert-response";
  const csf = el("div");
  csf.id = "alert-csf";
  const ev = el("ul");
  ev.id = "alert-evidence";
  const actions = el("div");
  actions.id = "alert-actions";
  const rel = el("button");
  rel.id = "btn-alert-release";
  rel.type = "button";
  const ack = el("button", "", "Acknowledge");
  ack.id = "btn-alert-ack";
  ack.type = "button";
  const link = el("a", "", "Incident report");
  link.id = "alert-report-link";
  link.target = "_blank";
  link.rel = "noopener";
  const latest = el("a", "", "Back to latest alert");
  latest.id = "alert-latest";
  latest.href = "#";
  latest.hidden = true;
  latest.onclick = (e) => { e.preventDefault(); showAlert(null); };
  actions.append(rel, ack, link, latest);
  const head = el("div", "alert-head");
  head.append(sev, time);
  card.replaceChildren(title, head, expl, resp, csf, ev, actions);

  let cur = null;
  const render = () => {
    const a = (cur = (pinned && store.byId.get(pinned)) || pickAlert(store.events, ackedIds(store.events)));
    latest.hidden = !pinned || a?.id !== pinned;
    card.className = a ? `sev-${a.severity}` : "";
    if (a) card.dataset.alertId = a.id; else delete card.dataset.alertId;
    title.textContent = a ? a.title : "No active alert";
    sev.textContent = a ? SEV_WORD[a.severity] : "";
    sev.className = a ? `sev-${a.severity}` : "";
    head.hidden = !a;
    time.textContent = a ? hhmmss(a.ts) : "";
    expl.textContent = a ? a.data?.explanation ?? "" : "";
    resp.textContent = a && a.data?.response ? `System response: ${a.data.response}` : "";
    csf.replaceChildren(...(a?.data?.csf || []).map((id) => {
      const c = el("span", "csf-chip", id);
      c.dataset.csf = id;
      return c;
    }));
    ev.replaceChildren(...(a?.related || []).filter((id) => store.byId.has(id)).map((id) => {
      const r = store.byId.get(id);
      const li = el("li", "", `${hhmmss(r.ts)} ${r.title}`);
      li.dataset.eventId = id;
      return li;
    }));
    const ag = a?.host && store.state?.agents?.[a.host];
    const held = ag && ["locked", "isolated"].includes(agentStatus(ag));
    rel.hidden = !held;
    if (held) rel.textContent = `Release ${a.host}`;
    ack.hidden = !a;
    link.hidden = !a;
    if (a) link.href = `/api/report/${encodeURIComponent(a.id)}`;
  };
  rel.onclick = async () => {
    if (!cur?.host || !confirm(`Release ${cur.host}?`)) return;
    try {
      const r = await api("/api/control/release", {method: "POST", body: {host: cur.host}});
      say(r.cmd_id ? `cmd_id: ${r.cmd_id}` : JSON.stringify(r));
    } catch (e) {
      say(`Error: ${e.message}`);
    }
  };
  // The ack comes back to every open dashboard as an event (and lands in the audit log); render() then skips it.
  ack.onclick = async () => {
    const a = cur; // the ack's own event can re-render (and clear cur) before the POST resolves
    if (!a) return;
    ack.disabled = true;
    try {
      await api("/api/events", {method: "POST", body: {type: "response.ack", source: "dashboard",
        title: `Acknowledged: ${a.title}`, related: [a.id]}});
      if (pinned === a.id) showAlert(null);
    } catch (e) {
      say(`Error: ${e.message}`);
    } finally {
      ack.disabled = false;
    }
  };
  rerender = render;
  onEvent(render);
  onState(render);
  render();
}
