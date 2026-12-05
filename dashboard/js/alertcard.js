import {store, onEvent, onState} from "./store.js";
import {api} from "./api.js";
import {pickAlert, ackedIds, hhmmss, SEV_WORD, responseOutcome, roomAtAlert, logSays, openAlerts, idleText} from "./logic.js";

const $ = (s) => document.querySelector(s);
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};
const QUEUE_MAX = 6;

let pinned = null;
let rerender = () => {};
// Show a specific alert (not just the newest) until the user returns to the latest.
export function showAlert(id) { pinned = id; rerender(); }
// B2.21: the map and Logs vs Room follow whichever alert the card shows.
const shownFns = [];
export const onShownAlert = (fn) => shownFns.push(fn);

export function initAlertCard(say = () => {}) {
  const card = $("#alert-card");
  const title = el("h2", "", "No active alert");
  title.id = "alert-title";
  title.tabIndex = -1; // focus lands here when the last alert is acknowledged
  const sev = el("span");
  sev.id = "alert-severity";
  const time = el("span");
  time.id = "alert-time";
  const expl = el("p");
  expl.id = "alert-explanation";
  const room = el("p");
  room.id = "alert-room";
  const resp = el("p");
  resp.id = "alert-response";
  const csf = el("div");
  csf.id = "alert-csf";
  const ev = el("ul");
  ev.id = "alert-evidence";
  const actions = el("div");
  actions.id = "alert-actions";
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
  actions.append(ack, link, latest);
  const head = el("div", "alert-head");
  head.append(sev, time);
  card.replaceChildren(title, head, expl, room, resp, csf, ev, actions);

  const queue = $("#alert-queue"), queueHead = $("#queue-heading"), queueList = $("#alert-queue ul");
  let queueKey = "";
  // Rebuilt only when the list changes: render runs on every state tick and would steal keyboard focus.
  const renderQueue = (a) => {
    const others = openAlerts(store.events).filter((e) => e.id !== a?.id);
    const key = others.map((e) => e.id).join();
    if (key === queueKey) return;
    queueKey = key;
    queue.hidden = !others.length;
    queueHead.textContent = `Also open (${others.length})`;
    queueList.replaceChildren(...others.slice(0, QUEUE_MAX).map((e) => {
      const b = el("button", "queue-item");
      b.type = "button";
      b.dataset.alertId = e.id;
      b.append(el("span", `q-sev sev-${e.severity}`, SEV_WORD[e.severity] || e.severity), el("span", "q-title", e.title),
        el("span", "q-time", hhmmss(e.ts)));
      b.onclick = () => showAlert(e.id);
      const li = el("li");
      li.append(b);
      return li;
    }));
    if (others.length > QUEUE_MAX) queueList.append(el("li", "q-more", `+${others.length - QUEUE_MAX} more in the Timeline`));
  };

  let cur = null, lastShown;
  const render = () => {
    const auto = pickAlert(store.events, ackedIds(store.events));
    const a = (cur = (pinned && store.byId.get(pinned)) || auto);
    latest.hidden = !pinned || a?.id !== pinned || a?.id === auto?.id; // only when it would change the card
    card.className = a ? `sev-${a.severity}` : "";
    if (a) card.dataset.alertId = a.id; else delete card.dataset.alertId;
    title.textContent = a ? a.title : "No active alert";
    sev.textContent = a ? SEV_WORD[a.severity] : "";
    sev.className = a ? `sev-${a.severity}` : "";
    head.hidden = !a;
    time.textContent = a ? hhmmss(a.ts) : "";
    expl.textContent = a ? a.data?.explanation ?? "" : idleText(store.events);
    const rs = a ? roomAtAlert(a, store.events, store.byId) : null;
    room.textContent = rs ? `Room at the time: ${rs}` : "";
    room.hidden = !rs;
    const out = a ? responseOutcome(a, store.events) : null;
    resp.textContent = out?.text ?? "";
    resp.dataset.kind = out?.kind ?? "";
    resp.hidden = !out;
    csf.replaceChildren(...(a?.data?.csf || []).map((id) => {
      const c = el("span", "csf-chip", id);
      c.dataset.csf = id;
      return c;
    }));
    ev.replaceChildren(...(a?.related || []).filter((id) => store.byId.has(id)).map((id) => {
      const r = store.byId.get(id);
      const li = el("li", "", `${hhmmss(r.ts)} ${logSays(r)}`);
      li.dataset.eventId = id;
      return li;
    }));
    if (!a && document.activeElement === ack) title.focus();
    ack.hidden = !a;
    link.hidden = !a;
    if (a) link.href = `/api/report/${encodeURIComponent(a.id)}`;
    renderQueue(a);
    if ((a?.id ?? null) !== lastShown) {
      lastShown = a?.id ?? null;
      card.style.animation = "none"; // restart the 3-beat pulse for each newly shown alert
      void card.offsetWidth;
      card.style.animation = "";
      shownFns.forEach((fn) => fn(a));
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
      const left = openAlerts(store.events).filter((e) => e.id !== a.id).length;
      say(left ? `Acknowledged · ${left} still open` : "Acknowledged · no open alerts");
    } catch (e) {
      say(`Error: ${e.message}`);
    } finally {
      ack.disabled = false;
      (ack.hidden ? title : ack).focus(); // keyboard users stay on the card, on the next alert
    }
  };
  // Screen readers hear new alerts; replayed history on page load stays quiet.
  const announcer = $("#alert-announcer");
  onEvent((e) => {
    if (String(e.type).startsWith("alert.") && Date.now() / 1000 - e.ts <= 10) {
      announcer.textContent = `New ${SEV_WORD[e.severity] || ""} alert: ${e.title}`;
    }
  });
  rerender = render;
  onEvent(render);
  onState(render);
  render();
}
