export const LAYER_ICON = {physical: "🚶", digital: "💻", radio: "📡", response: "🛡", system: "⚙"};
export const SEV_WORD = {info: "INFO", low: "LOW", medium: "MED", high: "HIGH", critical: "CRIT"};
const RANK = {info: 0, low: 1, medium: 2, high: 3, critical: 4};
export const layerOf = (ev) => ev.layer;
export const severityRank = (sev) => RANK[sev] ?? 0;
export const hhmmss = (ts) => new Date(ts * 1000).toTimeString().slice(0, 8);
export const modeClass = (mode) => `mode-${mode === "replay" || mode === "sim" ? mode : "live"}`;
export const sensingClass = (s) => (s === "uncalibrated" || s === "blinded" ? "bad" : s === "calibrating" || s === "replay" ? "warn" : "ok");
export const agentStatus = (a) => (!a.connected ? "disconnected" : a.isolated ? "isolated" : a.locked ? "locked" : "connected");

// --- B2.12 Logs vs Body ---
export const isLogEvent = (ev) => ev.layer === "digital" || ev.layer === "radio" || ev.type === "badge.swipe";
const q = (v) => (v === undefined || v === null || v === "" ? "?" : v);
const octet = (ip) => (typeof ip === "string" && ip.includes(".") ? ip.split(".").pop() : "?");
export function logSays(ev) {
  const d = ev.data || {};
  switch (ev.type) {
    case "badge.swipe": return `Badge: ${q(d.holder)} (${d.authorized ? "authorized" : "denied"})`;
    case "auth.unlock": return `Unlock ${q(ev.host)} (${q(d.user)})`;
    case "auth.lock": return `Lock ${q(ev.host)} (${q(d.user)})`;
    case "auth.login": return `Login ${q(d.user)} from .${octet(d.source_ip)} (${q(d.decision)})`;
    case "auth.attempt": return `Login attempt ${q(d.user)} from .${octet(d.source_ip)}`;
    case "usb.inserted": return `USB inserted ${q(d.drive)} on ${q(ev.host)}`;
    case "usb.removed": return `USB removed ${q(d.drive)} on ${q(ev.host)}`;
    case "net.upload_spike": return `Upload ${q(d.process)} -> ${q(d.remote_ip)}`;
    default: return ev.title;
  }
}
export const zoneName = (id) => String(id).charAt(0).toUpperCase() + String(id).slice(1);
export const doorCrossings = (ev, events) =>
  events.filter((e) => e.type === "door.cross" && e.data?.direction === "in" && e.ts >= ev.ts && e.ts <= ev.ts + 10).length;
export function roomSays(ev, events = []) {
  const bc = ev.data?.body_check;
  if (ev.type === "badge.swipe") {
    const n = doorCrossings(ev, events);
    return n >= 1 ? `${n} in at door` : "Door: no crossing";
  }
  if (!bc) return "—";
  if (bc.sensing !== "ok") return `Sensing ${bc.sensing}`;
  if (bc.zone == null) return "No zone bound";
  return bc.body === true ? `${zoneName(bc.zone)}: person` : bc.body === false ? `${zoneName(bc.zone)}: EMPTY` : "—";
}
export function buildEvidenceMap(events) {
  const m = new Map();
  for (const e of events) {
    if (typeof e.type === "string" && e.type.startsWith("alert.")) for (const id of e.related || []) m.set(id, {alertId: e.id, alertType: e.type});
  }
  return m;
}
export function checkMark(ev, evidence = new Map(), events = []) {
  const bc = ev.data?.body_check;
  const bad = evidence.get(ev.id);
  if (bad) return {kind: "bad", mark: "✗", label: bad.alertType.replace(/^alert\./, ""), ...bad};
  if (bc && bc.sensing !== "ok") return {kind: "warn", mark: "⚠", label: "can't verify"};
  if (bc?.body === true || (ev.type === "badge.swipe" && doorCrossings(ev, events) === 1)) return {kind: "ok", mark: "✓", label: "verified"};
  return {kind: "na", mark: "—", label: ""};
}

// --- B2.4 Alert card ---
export function pickAlert(events, ackedIds = new Set()) {
  return events.findLast((e) => String(e.type).startsWith("alert.") && severityRank(e.severity) >= 3 && !ackedIds.has(e.id)) ?? null;
}
