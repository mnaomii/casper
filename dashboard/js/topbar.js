import {store} from "./store.js";
import {modeClass, sensingView, agentStatus, blindedNodes} from "./logic.js";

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
  const blind = st.sensing === "blinded" ? blindedNodes(store.events) : new Set();
  for (let n = 0; n < 4; n++) {
    const info = (st.nodes || {})[n];
    const d = el("span", "node-dot");
    d.dataset.node = n;
    d.dataset.status = blind.has(String(n)) ? "blinded" : info ? (info.online ? "online" : "offline") : "unknown";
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

  const sn = $("#sensing-status");
  const sv = sensingView(st);
  sn.textContent = `Sensing: ${sv.word}`;
  sn.className = sv.cls;

  const cs = $("#conn-status");
  cs.textContent = store.connected ? "online" : "offline";
  cs.className = store.connected ? "conn-ok" : "conn-bad";
}

// Audit-log integrity (B1.8b): polled every 30 s.
async function pollAudit() {
  const a = $("#audit-status");
  let ok = false;
  try { ok = (await (await fetch("/api/audit/verify")).json()).ok === true; } catch { /* shown as tampered/unknown */ }
  a.textContent = ok ? "Audit log ✓" : "Audit log TAMPERED ✗";
  a.style.color = ok ? "var(--ok)" : "var(--crit)";
}
pollAudit();
setInterval(pollAudit, 30000);
