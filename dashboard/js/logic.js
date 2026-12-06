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
// Alerts and command results inherit the digital layer but are not log lines (an alert row once showed "✓ verified").
export const isLogEvent = (ev) => !/^(alert|response)\./.test(ev.type) &&
  (ev.layer === "digital" || ev.layer === "radio" || ev.type === "badge.swipe");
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
    case "door.cross": return `Door crossing ${d.direction === "out" ? "out" : "in"}`;
    case "zone.enter": return `Someone entered ${zoneName(q(ev.zone))}`;
    case "zone.exit": return `Someone left ${zoneName(q(ev.zone))}`;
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
  const m = new Map(), acked = ackedIds(events);
  for (const e of events) {
    if (typeof e.type === "string" && e.type.startsWith("alert.")) {
      for (const id of e.related || []) m.set(id, {alertId: e.id, alertType: e.type, acked: acked.has(e.id)});
    }
  }
  return m;
}
// B2.20: short human verdicts instead of rule ids.
const VERDICT = {tailgate: "Tailgate", ghost: "Entry, no badge", after_hours: "Movement while armed", badge_denied: "Badge denied",
  linger: "Lingering", usb_intrusion: "USB, nobody badged", login_no_body: "Login, desk empty", unlock_no_body: "Unlock, desk empty",
  exfiltration: "Exfiltration", bruteforce: "Password guessing", sensing_blinded: "Sensing blinded", node_offline: "Node offline",
  deauth_flood: "Deauth flood", rogue_ap: "Rogue access point"};
export const verdictLabel = (type) => {
  const k = String(type).replace(/^alert\./, "");
  return VERDICT[k] ?? k.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
};
export function checkMark(ev, evidence = new Map(), events = []) {
  const bc = ev.data?.body_check;
  const bad = evidence.get(ev.id);
  if (bad) return {kind: "bad", mark: "✗", ...bad, label: verdictLabel(bad.alertType) + (bad.acked ? " · acked" : "")};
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
// B2.24 coverage: the area the links can see is the convex hull of the nodes (every link joins two nodes).
// In the square layout that is the whole room; in the diamond the four corner triangles are outside it.
export function coverageHull(points) {
  const pts = [...new Map(points.map((p) => [`${p[0]},${p[1]}`, [Number(p[0]), Number(p[1])]])).values()]
    .sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  if (pts.length < 3) return pts;
  const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const half = (list) => {
    const h = [];
    for (const p of list) {
      while (h.length >= 2 && cross(h[h.length - 2], h[h.length - 1], p) <= 1e-9) h.pop();
      h.push(p);
    }
    h.pop();
    return h;
  };
  return [...half(pts), ...half([...pts].reverse())];
}
export function insidePolygon([x, y], poly, eps = 1e-9) {
  let inside = false, onEdge = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j];
    const crossp = (xj - xi) * (y - yi) - (yj - yi) * (x - xi);
    if (Math.abs(crossp) < eps && Math.min(xi, xj) - eps <= x && x <= Math.max(xi, xj) + eps
        && Math.min(yi, yj) - eps <= y && y <= Math.max(yi, yj) + eps) onEdge = true;
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside || onEdge;
}
// a zone cut down to the covered part (Sutherland-Hodgman against the convex hull), so its fill and its alert
// outline stop at the hull edge instead of running into a dead corner. No hull (fewer than 3 nodes): unchanged.
export function clipToHull(poly, hull, eps = 1e-9) {
  const pts = poly.map((p) => [Number(p[0]), Number(p[1])]);
  if (hull.length < 3) return pts;
  const area = hull.reduce((a, p, i) => { const q = hull[(i + 1) % hull.length]; return a + p[0] * q[1] - q[0] * p[1]; }, 0);
  const sign = area >= 0 ? 1 : -1;
  let out = pts;
  for (let i = 0; i < hull.length && out.length; i++) {
    const a = hull[i], b = hull[(i + 1) % hull.length];
    const side = (p) => sign * ((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]));
    const cut = (p, q) => { const t = side(p) / (side(p) - side(q)); return [p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])]; };
    const input = out;
    out = [];
    for (let j = 0; j < input.length; j++) {
      const p = input[j], q = input[(j + 1) % input.length], pin = side(p) >= -eps, qin = side(q) >= -eps;
      if (pin) out.push(p);
      if (pin !== qin) out.push(cut(p, q));
    }
  }
  // drop repeated points left where a zone vertex sits on the hull edge
  return out.filter((p, i) => { const q = out[(i + 1) % out.length]; return Math.hypot(p[0] - q[0], p[1] - q[1]) > 1e-9; });
}
// room corners the hull does not reach, each with a label spot a third of the way to the room centre
export function deadCorners(hull, sideM) {
  if (hull.length < 3) return [];
  const c = sideM / 2;
  return [[0, 0], [sideM, 0], [sideM, sideM], [0, sideM]].filter((p) => !insidePolygon(p, hull))
    .map((p) => ({corner: p, label: [p[0] + (c - p[0]) * 0.3, p[1] + (c - p[1]) * 0.3]}));
}
export const toPx = ([x, y], sideM) => { const s = 300 / sideM; return [80 + x * s, 80 + y * s]; };
// A1.15: where the door marker, its label and the IN/OUT arrow go, from room.yaml `door.side`
// ("left" = the square layout, "top" = the diamond layout with the phone in front of the door; also
// "right", "bottom"). The arrow points into the room; tx/ty place its IN/OUT text next to it.
export function doorMarker(side, sideM) {
  const lo = sideM / 3, hi = (2 * sideM) / 3;
  const at = {
    left: [[0, lo], [0, hi]], right: [[sideM, lo], [sideM, hi]],
    top: [[lo, 0], [hi, 0]], bottom: [[lo, sideM], [hi, sideM]],
  };
  const s = at[side] ? side : "left";
  const [a, b] = at[s].map((p) => toPx(p, sideM));
  const mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
  const label = {
    left: {x: a[0] - 10, y: a[1] + 10, anchor: "end"}, right: {x: a[0] + 10, y: a[1] + 10, anchor: "start"},
    top: {x: b[0] + 12, y: b[1] + 5, anchor: "start"}, bottom: {x: b[0] + 12, y: b[1] + 5, anchor: "start"},
  }[s];
  const arrow = {
    left: {angle: 0, tx: 0, ty: -16}, right: {angle: 180, tx: 0, ty: -16},
    top: {angle: 90, tx: 34, ty: 5}, bottom: {angle: 270, tx: 34, ty: 5},
  }[s];
  return {side: s, x1: a[0], y1: a[1], x2: b[0], y2: b[1], label, arrow: {x: mid[0], y: mid[1], ...arrow}};
}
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
// zCap: a link's weight stops growing at z 20 (as the zone classifier clips it), so a very stable link whose z
// shoots to 100+ on any movement (the laptop links) cannot drag the dot to its own midpoint.
export function motionCentre(links, nodes, zFloor = 2, zCap = 20) {
  const pts = [];
  for (const [id, v] of Object.entries(links || {})) {
    const [a, b] = id.split("-").map((n) => nodes[n]?.pos);
    const w = Math.min(v?.z ?? 0, zCap) - zFloor;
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
// The alert card already shows the explanation, so the summary does not repeat it.
export function liveSummary(events, state) {
  const acked = ackedIds(events);
  const alerts = events.filter(isAlert);
  const open = alerts.filter((e) => !acked.has(e.id));
  const parts = [];
  if (!open.length) parts.push("No open alerts.");
  else {
    const a = open[open.length - 1];
    parts.push(`${plural(open.length, "open alert")}. Latest: ${a.title} at ${hhmmss(a.ts).slice(0, 5)}.`);
  }
  const sv = sensingView(state);
  if (state?.occupancy != null) {
    parts.push(!state.sensing || sv.trusted ? `${people(state.occupancy)} in the room now.` : `Room count unverified: sensing ${sv.word}.`);
  }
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
  const sv = sensingView(state);
  const unverified = !!state?.sensing && !sv.trusted;
  return {
    people: {value: state?.occupancy ?? "—", trust: unverified ? "unverified" : "",
      sub: unverified ? `unverified: sensing ${sv.word}` : `${plural(swipes, "badge swipe")} in the last 10 min`},
    alerts: {value: open.length, sev: open.length ? worst : "", sub: `${alerts.length} total · ${alerts.length - open.length} acknowledged`},
    logins: {value: verified + denied, sub: `${verified} verified · ${denied} denied`},
    sensing: state?.mode === "sim" && sv.trusted
      ? {value: "—", sev: "", sub: "SIM mode: no sensor nodes"}
      : {value: nodes.length ? `${nodes.filter((n) => n.online).length}/${nodes.length}` : "—", sev: sv.cls === "bad" ? "high" : "",
        sub: `nodes online · sensing ${sv.word}`},
  };
}

// --- B2.19 Truthful state ---
// SIM has no sensor nodes, so its "ok" means simulated, not measured. Blinded wins in every mode.
export function sensingView(state) {
  const s = state?.sensing;
  if (!s) return {word: "—", cls: "", trusted: false};
  if (s !== "blinded" && state.mode === "sim") return {word: "simulated", cls: "", trusted: true};
  return {word: s, cls: sensingClass(s), trusted: s === "ok" || s === "replay"};
}
// Nodes named by sensing_blinded alerts since sensing was last restored.
export function blindedNodes(events) {
  let out = new Set();
  for (const e of events) {
    if (e.type === "system.sensing_restored") out = new Set();
    else if (e.type === "alert.sensing_blinded") for (const n of [e.data?.node, ...(e.data?.nodes || [])]) if (n != null) out.add(String(n));
  }
  return out;
}
// Command results the agent hub publishes for a host: lock, isolate, suspend, release, or their failure.
const RESULT = new Set(["response.lock", "response.isolate", "response.suspend", "response.release", "response.failed"]);
export const commandResults = (events, host, from = -Infinity, to = Infinity) =>
  events.filter((e) => RESULT.has(e.type) && (e.host ?? e.data?.host) === host && e.ts >= from && e.ts <= to);
export const resultOk = (e) => e.type !== "response.failed" && e.data?.ok !== false;
const resultText = (e) => {
  const why = resultOk(e) ? "" : e.data?.error || e.data?.detail || "";
  return why ? `${e.title}: ${why}` : e.title;
};
const AGENT_ACTION = /\b(lock|isolat|suspend|releas)/i;
// The rule's planned response is not proof the agent did it: show the command results that followed the alert.
export function responseOutcome(alert, events) {
  const planned = alert?.data?.response;
  if (!planned) return null;
  if (!alert.host || !AGENT_ACTION.test(planned)) return {kind: "plan", text: `Response: ${planned}`};
  // results until the next alert on the same host takes over (its lock is its own), at most 60 s
  const next = events.find((e) => isAlert(e) && e.host === alert.host && e.ts > alert.ts + 2);
  const rs = commandResults(events, alert.host, alert.ts - 2, Math.min(alert.ts + 60, next ? next.ts - 2 : Infinity));
  if (!rs.length) return {kind: "pending", text: `Response: ${planned}, waiting for the agent`};
  const failed = rs.filter((e) => !resultOk(e));
  const shown = failed.length ? failed : rs;
  return {kind: failed.length ? "failed" : "ok", text: `Response: ${[...new Set(shown.map(resultText))].join(" · ")} (${hhmmss(shown.at(-1).ts)})`};
}
const AGENT_WORD = {disconnected: "Agent not connected", connected: "Agent connected", locked: "Locked", isolated: "Isolated"};
export function deskLine(agent, events, host) {
  const status = agent ? agentStatus(agent) : "disconnected";
  const r = commandResults(events, host).at(-1);
  return {status, text: AGENT_WORD[status], last: r ? `Last command: ${resultText(r)} at ${hhmmss(r.ts)}` : "", lastOk: r ? resultOk(r) : null};
}
// --- B2.21 Alert flow ---
// Open (unacknowledged) alerts, worst first, newest first within a severity.
export function openAlerts(events) {
  const acked = ackedIds(events);
  return events.filter((e) => isAlert(e) && !acked.has(e.id))
    .sort((x, y) => severityRank(y.severity) - severityRank(x.severity) || y.ts - x.ts);
}
// B2.22: the card's text when no alert is shown, so "nothing here" never reads like "nothing works".
export function idleText(events) {
  const open = openAlerts(events).length;
  if (open) return `${plural(open, "lower-severity alert")} open, listed below.`;
  const last = events.findLast((e) => e.type === "response.ack");
  return last ? `All clear · ${plural(ackedIds(events).size, "alert")} acknowledged, last at ${hhmmss(last.ts).slice(0, 5)}.`
    : "Watching the logs and the room.";
}
// The alert's proof in a few words for the map caption: what the logs said and what the room saw.
export function proofLines(alert, events, byId) {
  const out = [];
  const add = (t) => { if (t && t !== "—" && !out.includes(t)) out.push(t); };
  let crossings = 0;
  for (const id of alert?.related || []) {
    const ev = byId.get(id);
    if (!ev || isAlert(ev)) continue;
    if (ev.type === "door.cross") { crossings++; continue; }
    if (isLogEvent(ev)) add(logSays(ev));
    add(roomSays(ev, events));
  }
  if (crossings && !out.some((t) => t.endsWith("at door"))) add(`${crossings} door crossing${crossings === 1 ? "" : "s"}`);
  return out.slice(0, 3);
}
// What the room showed for the alert's evidence (first related event the room can speak about).
export function roomAtAlert(alert, events, byId) {
  for (const id of alert?.related || []) {
    const ev = byId.get(id);
    const s = ev ? roomSays(ev, events) : "—";
    if (s !== "—") return s.startsWith("Sensing ") ? `${s}, can't verify` : s;
  }
  return null;
}

// --- A1.16b room scan (proof of concept) ---
// Heat cells -> px rects. values is row-major, row 0 = top (door side), so cell (col, row) sits at x = col*pixel_m, y = row*pixel_m.
export function heatRects(image, sideM, minV = 0.15) {
  if (!image?.values) return [];
  const pm = image.pixel_m, w = pm * (300 / sideM), out = [];
  image.values.forEach((v, i) => {
    if (!(v >= minV)) return;
    const [x, y] = toPx([(i % image.nx) * pm, Math.floor(i / image.nx) * pm], sideM);
    out.push({x, y, w, opacity: Math.min(v, 1) * 0.7});
  });
  return out;
}
export const spotClass = (ok) => (ok === true ? "ok" : ok === false ? "missed" : "pending");
export function scanBanner(sc) {
  if (!sc?.active || !sc.spot) return "";
  const t = Math.ceil(sc.remaining_s ?? 0), l = sc.spot.label;
  return `${sc.phase === "capture" ? `Measuring ${l}` : `Place phone at ${l}`} · ${t} s · ${sc.done}/${sc.total}`;
}
// max_db = largest per-line signal drop; the backend sends peak null (all zeros) below cfg.scan.min_db
export const scanCaption = (img, minDb = 3) => !img ? "" : !img.peak ? `Wi-Fi obstacle estimate · no change above ${minDb} dB` :
  `Wi-Fi obstacle estimate · proof of concept · ${img.mode === "model" ? "one scan, noisier" : "two scans"} · strongest drop ${img.max_db.toFixed(1)} dB`;
