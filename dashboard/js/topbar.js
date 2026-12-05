import {store, onEvent} from "./store.js";
import {modeClass, sensingClass, agentStatus} from "./logic.js";

const $ = (s) => document.querySelector(s);
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};

// Called on every state message (and on connection change).
export function initTopbar() {
  const st = store.state || {};
  const mode = String(st.mode || store.mode || "live");
  const mb = $("#mode-badge");
  mb.textContent = mode.toUpperCase();
  mb.className = modeClass(mode);
  mb.dataset.mode = mode;

  const nodes = $("#nodes-status");
  nodes.replaceChildren(el("span", "", "Nodes "));
  for (let n = 0; n < 4; n++) {
    const info = (st.nodes || {})[n];
    const d = el("span", "node-dot");
    d.dataset.node = n;
    d.dataset.status = info ? (info.online ? "online" : "offline") : "unknown";
    d.title = `Node ${n}: ${d.dataset.status}`;
    nodes.append(d);
  }

  const ag = $("#agent-status");
  const hosts = Object.entries(st.agents || {});
  ag.replaceChildren();
  if (!hosts.length) ag.textContent = "Agent: none";
  for (const [host, a] of hosts) {
    const s = agentStatus(a);
    const c = el("span", "agent-chip", `${host} ${s}`);
    c.dataset.host = host;
    c.dataset.status = s;
    ag.append(c);
  }

  const armed = $("#armed-toggle");
  const cb = el("input");
  cb.type = "checkbox";
  cb.disabled = true;
  cb.checked = !!st.armed;
  armed.replaceChildren(cb, el("span", "", st.armed ? " ARMED" : " DISARMED"));

  const sn = $("#sensing-status");
  sn.textContent = `Sensing: ${st.sensing ?? "—"}`;
  sn.className = st.sensing ? sensingClass(st.sensing) : "";

  const cs = $("#conn-status");
  cs.textContent = store.connected ? "online" : "offline";
  cs.className = store.connected ? "conn-ok" : "conn-bad";
  updateReportLink();
}

// Report link follows the latest alert.* event; hidden until one exists.
function updateReportLink() {
  const a = store.events.findLast((e) => String(e.type).startsWith("alert."));
  const l = $("#link-report");
  l.hidden = !a;
  if (a) l.setAttribute("href", `/api/report/${encodeURIComponent(a.id)}`);
}
onEvent(updateReportLink);

// Audit-log integrity (B1.8b): polled every 30 s.
async function pollAudit() {
  const a = $("#audit-status");
  let ok = false;
  try { ok = (await (await fetch("/api/audit/verify")).json()).ok === true; } catch { /* shown as tampered/unknown */ }
  a.textContent = ok ? "Audit log integrity ✓" : "Audit log TAMPERED ✗";
  a.style.color = ok ? "#81c784" : "#e57373";
}
pollAudit();
setInterval(pollAudit, 30000);
