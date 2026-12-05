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
    case "badge.swipe": return `Badge${d.emulated ? " (emulated)" : ""}: ${q(d.holder)} (${d.authorized ? "authorized" : "denied"})`;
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
// --- B2.3 Floor map ---
export const DEFAULT_ROOM = {
  room: {name: "Demo Lab", side_m: 3.0},
  nodes: {0: {name: "NW", pos: [0, 0]}, 1: {name: "NE", pos: [3, 0]}, 2: {name: "SE", pos: [3, 3]}, 3: {name: "SW", pos: [0, 3]}},
  links: ["0-1", "1-2", "2-3", "0-3", "0-2", "1-3"],
  door: {link: "0-3", side: "left"},
  zones: {
    door: {label: "Entrance", polygon: [[0, 0], [1.5, 1.5], [0, 3]]},
    desk: {label: "Desk (DESK-01)", polygon: [[0, 0], [3, 0], [1.5, 1.5]]},
    workbench: {label: "Workbench", polygon: [[3, 0], [3, 3], [1.5, 1.5]]},
    rack: {label: "Server rack", polygon: [[0, 3], [3, 3], [1.5, 1.5]], restricted: true},
  },
};
export const toPx = ([x, y], sideM) => { const s = 300 / sideM; return [80 + x * s, 80 + y * s]; };
export const polygonPoints = (poly, sideM) => poly.map((p) => toPx(p, sideM).join(",")).join(" ");
export const linkState = (l) => (!l || l.z == null ? "none" : l.z < 3 ? "ok" : l.z < 5 ? "warn" : "hot");
export const zoneFill = (z) => (z?.occupied ? "occupied" : z?.presumed ? "presumed" : "empty");
export const agentLook = (a) => ({locked: !!a?.locked, isolated: !!a?.isolated, status: a ? agentStatus(a) : "disconnected"});

export const isFreshDoorEvent = (ev, nowSec) => ev.type === "door.cross" && nowSec - ev.ts <= 5;

// --- B2.17 Live map ---
export const FADE_S = 10;
// 0..1 brightness of a zone: fresh motion is brightest, fades over FADE_S; an occupied zone keeps a floor.
export function zoneGlow(z, nowSec) {
  const age = z?.last_motion == null ? Infinity : nowSec - z.last_motion;
  const recent = Math.max(0, Math.min(1, 1 - age / FADE_S));
  return z?.occupied ? 0.4 + 0.6 * recent : 0.4 * recent;
}
// zone -> worst severity among open (unacknowledged) alerts that name it.
export function alertZones(events) {
  const acked = ackedIds(events), out = {};
  for (const e of events) {
    if (!String(e.type).startsWith("alert.") || !e.zone || acked.has(e.id)) continue;
    if (severityRank(e.severity) > severityRank(out[e.zone])) out[e.zone] = e.severity;
  }
  return out;
}
// Display only, rules never use it: z-weighted mean of the link midpoints (metres) and the weighted spread
// around it for the uncertainty ring. null when no link is above the noise floor.
export function motionCentre(links, nodes, zFloor = 2) {
  const pts = [];
  for (const [id, v] of Object.entries(links || {})) {
    const [a, b] = id.split("-").map((n) => nodes[n]?.pos);
    const w = (v?.z ?? 0) - zFloor;
    if (w > 0 && a && b) pts.push({w, x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2});
  }
  const sum = pts.reduce((s, p) => s + p.w, 0);
  if (sum < 1) return null;
  const x = pts.reduce((s, p) => s + p.w * p.x, 0) / sum, y = pts.reduce((s, p) => s + p.w * p.y, 0) / sum;
  const spread = Math.sqrt(pts.reduce((s, p) => s + p.w * ((p.x - x) ** 2 + (p.y - y) ** 2), 0) / sum);
  return {pos: [x, y], spread};
}

// --- B2.16 Live tab ---
// An ack is a response.ack event whose related ids are the alerts it acknowledges, so every dashboard agrees.
export const ackedIds = (events) => new Set(events.filter((e) => e.type === "response.ack").flatMap((e) => e.related || []));
const isAlert = (e) => String(e.type).startsWith("alert.");
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const people = (n) => (n === 1 ? "1 person is" : `${n} people are`);

// Template from rule output only (never written by a model): open alert, room now, acknowledged count.
export function liveSummary(events, state) {
  const acked = ackedIds(events);
  const alerts = events.filter(isAlert);
  const open = alerts.filter((e) => !acked.has(e.id));
  const parts = [];
  if (!open.length) parts.push("No open alerts.");
  else {
    const a = open[open.length - 1];
    parts.push(`${plural(open.length, "open alert")}. Latest: ${a.title} at ${hhmmss(a.ts).slice(0, 5)}.`);
    if (a.data?.explanation) parts.push(a.data.explanation);
  }
  if (state?.occupancy != null) parts.push(`${people(state.occupancy)} in the room now.`);
  if (alerts.length > open.length) parts.push(`${plural(alerts.length - open.length, "earlier alert")} acknowledged.`);
  return parts.join(" ");
}

export function liveKpis(events, state, nowSec) {
  const acked = ackedIds(events);
  const alerts = events.filter(isAlert);
  const open = alerts.filter((e) => !acked.has(e.id));
  const worst = open.reduce((w, e) => (severityRank(e.severity) > severityRank(w) ? e.severity : w), "info");
  const swipes = events.filter((e) => e.type === "badge.swipe" && nowSec - e.ts <= 600).length;
  const verified = events.filter((e) => e.type === "auth.verified").length;
  const denied = events.filter((e) => e.type === "alert.login_no_body").length;
  const nodes = Object.values(state?.nodes || {});
  return {
    people: {value: state?.occupancy ?? "—", sub: `${plural(swipes, "badge swipe")} in the last 10 min`},
    alerts: {value: open.length, sev: open.length ? worst : "", sub: `${alerts.length} total · ${alerts.length - open.length} acknowledged`},
    logins: {value: verified + denied, sub: `${verified} verified · ${denied} denied`},
    sensing: {value: nodes.length ? `${nodes.filter((n) => n.online).length}/${nodes.length}` : "—", sub: `nodes online · sensing ${state?.sensing ?? "—"}`},
  };
}
