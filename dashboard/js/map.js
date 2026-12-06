import {store, onState} from "./store.js";
import {api} from "./api.js";
import {DEFAULT_ROOM, doorMarker, toPx, polygonPoints, coverageHull, clipToHull, deadCorners, linkState, zoneFill, agentLook, zoneGlow, alertZones, motionCentre, blindedNodes,
  proofLines, verdictLabel, heatRects, spotClass, scanBanner, scanCaption} from "./logic.js";
import {onShownAlert} from "./alertcard.js";

// Accuracy gate (#337): set false if the recorded median error of the estimate is above ~0.75 m.
const SHOW_ESTIMATE = true;

const NS = "http://www.w3.org/2000/svg";
const $ = (s) => document.querySelector(s);
function s(tag, attrs = {}, text) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (text !== undefined) e.textContent = text;
  return e;
}

// B2.24: a small glyph per device inside its node circle (drawn, not emoji): laptop, phone or ESP32 board
function nodeIcon(nd) {
  const g = s("g", {class: "node-icon"});
  const name = String(nd.name || "").toLowerCase();
  if (nd.kind === "ext" && /phone/.test(name)) {
    g.append(s("rect", {x: -4.5, y: -8, width: 9, height: 16, rx: 2}), s("path", {d: "M-1.5 5 H1.5"}));
  } else if (nd.kind === "ext") {
    g.append(s("rect", {x: -7, y: -6, width: 14, height: 9, rx: 1}), s("path", {d: "M-9.5 4.5 H9.5 L7.5 7 H-7.5 Z"}));
  } else {
    g.append(s("rect", {x: -5.5, y: -5.5, width: 11, height: 11, rx: 1.5}),
      s("path", {d: "M-3 -8.5 V-5.5 M0 -8.5 V-5.5 M3 -8.5 V-5.5 M-3 5.5 V8.5 M0 5.5 V8.5 M3 5.5 V8.5"}));
  }
  return g;
}

function build(svg, cfg) {
  const side = cfg.room?.side_m || 3;
  svg.setAttribute("viewBox", "0 0 460 480"); // the bottom band holds the shown alert's proof caption
  svg.replaceChildren();
  const hatch = s("pattern", {id: "hatch", width: 8, height: 8, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)"});
  hatch.append(s("rect", {width: 8, height: 8, fill: "rgba(230,232,235,.06)"}), s("line", {x1: 0, y1: 0, x2: 0, y2: 8, stroke: "#8b919a", "stroke-width": 2}));
  // B2.24 coverage: what the links can see is the hull of the nodes; outside it (diamond corners) nothing is read
  const hull = coverageHull(Object.values(cfg.nodes).map((n) => n.pos));
  const dead = deadCorners(hull, side);
  const deadHatch = s("pattern", {id: "dead-hatch", width: 10, height: 10, patternUnits: "userSpaceOnUse", patternTransform: "rotate(-45)"});
  deadHatch.append(s("rect", {width: 10, height: 10, fill: "#0d0e10"}), s("line", {x1: 0, y1: 0, x2: 0, y2: 10, stroke: "#2a2e34", "stroke-width": 3}));
  svg.append(s("defs", {}), s("rect", {class: "room-bg", x: 80, y: 80, width: 300, height: 300, rx: 10}));
  svg.firstChild.append(hatch, deadHatch);
  if (dead.length) {
    svg.append(s("rect", {class: "dead-area", x: 80, y: 80, width: 300, height: 300, rx: 10}),
      s("polygon", {class: "coverage-area", points: polygonPoints(hull, side)}));
    for (const d of dead) {
      const [x, y] = toPx(d.label, side);
      const t = s("text", {class: "dead-label", x, y});
      t.append(s("tspan", {x, dy: "-0.2em"}), s("tspan", {x, dy: "1.2em"}));
      t.firstChild.textContent = "no";
      t.lastChild.textContent = "coverage";
      svg.append(t);
    }
  }
  const centre = toPx([side / 2, side / 2], side);
  const labels = [];
  for (const [id, z] of Object.entries(cfg.zones)) {
    const pts = z.polygon.map((p) => toPx(p, side));
    // cut to the covered part, so the fill and an alert's outline both stop at the hull edge
    svg.append(s("polygon", {id: `zone-${id}`, points: polygonPoints(clipToHull(z.polygon, hull), side), "data-fill": "empty"}));
    let cx = pts.reduce((a, p) => a + p[0], 0) / pts.length, cy = pts.reduce((a, p) => a + p[1], 0) / pts.length;
    if (dead.length) {   // inside the covered part, clear of the nodes on the walls
      cx += (centre[0] - cx) * 0.4;
      cy += (centre[1] - cy) * 0.4;
    }
    labels.push(s("text", {id: `zone-label-${id}`, class: "zone-label", x: cx, y: cy}, z.label || id));
    if (id === "desk") {
      const g = s("g", {id: "laptop-desk01", transform: `translate(${cx},${cy - 30})`, "data-agent": "disconnected"});
      // drawn rather than an emoji: grey strokes, colour only for its locked/isolated state
      g.append(s("rect", {class: "laptop-shape", x: -15, y: -24, width: 30, height: 19, rx: 2}),
        s("path", {class: "laptop-shape", d: "M-20 -3 H20 L17 2 H-17 Z"}),
        s("text", {id: "laptop-lock-overlay", class: "lock-label", x: 26, y: -8, display: "none"}, "LOCKED"),
        s("text", {id: "laptop-isolated-overlay", class: "iso-label", "text-anchor": "middle", y: 22, display: "none"}, "ISOLATED"));
      labels.push(g);
    }
  }
  // A1.16b: scan layer above the zones, below links and nodes; filled by drawScan()
  svg.append(s("g", {id: "scan-heat"}), s("g", {id: "scan-objects"}), s("g", {id: "scan-spots"}));
  for (const o of cfg.objects || []) {
    const pts = o.polygon.map((p) => toPx(p, side)), top = pts.reduce((a, p) => (p[1] < a[1] ? p : a));
    svg.querySelector("#scan-objects").append(s("polygon", {class: "obj-poly", points: polygonPoints(o.polygon, side)}),
      s("text", {class: "obj-label", x: top[0], y: top[1] - 4}, o.name));
  }
  for (const l of cfg.links) {
    const [a, b] = l.split("-").map((n) => toPx(cfg.nodes[n].pos, side));
    svg.append(s("line", {id: `link-${l}`, x1: a[0], y1: a[1], x2: b[0], y2: b[1], "data-state": "none", "stroke-width": 2}));
  }
  svg.append(s("polygon", {id: "zone-focus", display: "none"}));
  svg.append(...labels);
  const proof = s("text", {id: "alert-proof", x: 230, y: 434, "text-anchor": "middle", display: "none"});
  proof.append(s("tspan", {class: "proof-head", x: 230}), s("tspan", {class: "proof-body", x: 230, dy: 22}));
  svg.append(proof);
  const est = s("g", {id: "motion-est", display: "none"});
  est.append(s("circle", {id: "motion-est-ring", r: 30}), s("circle", {class: "est-dot", r: 7}),
    s("text", {class: "est-label", y: 26, "text-anchor": "middle"}, "estimated"));
  svg.append(est);
  // top: banner y22, sensing warning y42, Phone name y58; bottom: Laptop name y412, alert proof y434/456, caption y476
  svg.append(s("text", {id: "scan-caption", class: "scan-cap", x: 230, y: 476, "text-anchor": "middle"}),
    s("text", {id: "scan-banner", class: "scan-banner", x: 230, y: 22, "text-anchor": "middle"}));
  svg.append(s("text", {id: "map-sensing-warn", class: "map-warn", x: 230, y: 42, "text-anchor": "middle", display: "none"},
    "Sensing blinded: the room view can't be trusted"));
  const dm = doorMarker(cfg.door?.side, side);    // A1.15: the door's wall comes from room.yaml door.side
  const da = dm.arrow;
  svg.append(s("line", {id: "door-marker", x1: dm.x1, y1: dm.y1, x2: dm.x2, y2: dm.y2, stroke: "#ffffff", "stroke-width": 8,
                        "data-arrow": [da.x, da.y, da.angle, da.tx, da.ty].join(",")}),
    s("text", {class: "door-label", x: dm.label.x, y: dm.label.y, "text-anchor": dm.label.anchor}, "DOOR"));
  for (const [n, nd] of Object.entries(cfg.nodes)) {
    const [x, y] = toPx(nd.pos, side);
    const icon = nodeIcon(nd);
    icon.setAttribute("transform", `translate(${x},${y})`);
    svg.append(s("circle", {id: `node-${n}`, cx: x, cy: y, r: 16, "data-status": "unknown"}), icon);
    // every node's room.yaml name, outside the room, on the side away from the centre
    const dx = x - centre[0], dy = y - centre[1], len = Math.hypot(dx, dy) || 1;
    const side_ = Math.abs(dx) > Math.abs(dy) ? (dx < 0 ? "end" : "start") : "middle";
    const nx = x + (dx / len) * 26, ny = y + (dy / len) * 26 + (side_ === "middle" ? (dy < 0 ? 0 : 10) : 4);
    svg.append(s("text", {class: "node-name", x: nx, y: ny, "text-anchor": side_}, nd.name || n));
  }
  const legendDead = $("#legend-dead");
  if (legendDead) legendDead.hidden = !dead.length;
}

function draw(cfg) {
  const st = store.state;
  if (!st) return;
  const now = st.ts ?? Date.now() / 1000, alerts = alertZones(store.events);
  for (const id of Object.keys(cfg.zones)) {
    const z = st.zones?.[id], p = $(`#zone-${id}`), glow = zoneGlow(z, now);
    p.dataset.fill = zoneFill(z);
    p.dataset.alert = alerts[id] ?? "";
    // an alert zone is told by its coloured outline; a light tint keeps the presence glow readable underneath
    p.style.fillOpacity = alerts[id] ? 0.12 + 0.2 * glow : p.dataset.fill === "presumed" ? 1 : 0.03 + 0.3 * glow;
  }
  const hasNodes = Object.keys(st.nodes || {}).length > 0, hasLinks = Object.keys(st.links || {}).length > 0;
  $("#legend-link").hidden = !hasLinks; // SIM has no links: don't explain marks that can't appear
  $("#legend-est").hidden = !SHOW_ESTIMATE || !hasLinks;
  const blinded = st.sensing === "blinded", blind = blinded ? blindedNodes(store.events) : new Set();
  $("#map-sensing-warn").setAttribute("display", blinded ? "inline" : "none");
  for (const n of Object.keys(cfg.nodes)) {
    $(`#node-${n}`).dataset.status = blind.has(n) ? "blinded" : !hasNodes ? "unknown" : st.nodes[n]?.online ? "online" : "offline";
  }
  for (const l of cfg.links) {
    const ln = $(`#link-${l}`), v = st.links?.[l];
    ln.dataset.state = linkState(v);
    ln.style.strokeWidth = 2 + Math.min(v?.z ?? 0, 10) * 0.8;
  }
  const side = cfg.room?.side_m || 3;
  // A1.16: the backend's smoothed dot (state.track, also what the path export records); older backends: compute it here
  const live = st.sensing === "ok" || st.sensing === "replay";
  const c = SHOW_ESTIMATE && live ? ("track" in st ? st.track : motionCentre(st.links, cfg.nodes)) : null;
  const est = $("#motion-est");
  est.setAttribute("display", c ? "inline" : "none");
  if (c) {
    const [x, y] = toPx(c.pos, side);
    est.style.transform = `translate(${x}px, ${y}px)`;
    $("#motion-est-ring").setAttribute("r", Math.max(c.spread, 0.3) * (300 / side));
  }
  drawScan(cfg, st.scan);
  drawFocus(cfg);
  const host = "DESK-01";
  const look = agentLook(st.agents?.[host]);
  $("#laptop-desk01").dataset.agent = look.status;
  $("#laptop-lock-overlay").setAttribute("display", look.locked ? "inline" : "none");
  $("#laptop-isolated-overlay").setAttribute("display", look.isolated ? "inline" : "none");
}

// A1.16b: heatmap when idle, spot dots + banner while a scan runs. st.scan may be missing: draw nothing.
function drawScan(cfg, sc) {
  const side = cfg.room?.side_m || 3, active = !!sc?.active, img = active ? null : sc?.image;
  const heat = $("#scan-heat"), spots = $("#scan-spots"), b = scanBanner(sc);
  heat.replaceChildren(...heatRects(img, side).map((r) => s("rect", {class: "scan-heat", x: r.x, y: r.y, width: r.w, height: r.w, opacity: r.opacity})));
  if (img?.peak) { // no peak cross when the backend found nothing above min_db
    const [x, y] = toPx([img.peak.x, img.peak.y], side);
    heat.append(s("path", {class: "scan-peak", d: `M${x - 5} ${y}H${x + 5}M${x} ${y - 5}V${y + 5}`}));
  }
  const kids = [];
  for (const p of active ? sc.spots || [] : []) {
    const [x, y] = toPx([p.x, p.y], side);
    kids.push(s("circle", {class: "scan-dot", "data-ok": spotClass(p.ok), cx: x, cy: y, r: 4}));
    if (p.ok === false) kids.push(s("path", {class: "scan-x", d: `M${x - 3} ${y - 3}L${x + 3} ${y + 3}M${x + 3} ${y - 3}L${x - 3} ${y + 3}`}));
  }
  if (b) {
    const [x, y] = toPx([sc.spot.x, sc.spot.y], side);
    if (sc.phase === "capture") {
      for (const [n, nd] of Object.entries(cfg.nodes)) {
        if (nd.kind === "ext") continue;
        const [rx, ry] = toPx(nd.pos, side);
        kids.push(s("line", {class: "scan-ray", x1: x, y1: y, x2: rx, y2: ry}));
      }
    }
    kids.push(s("circle", {class: "scan-ring", cx: x, cy: y, r: 10}), s("text", {class: "scan-spot-label", x: x + 13, y: y - 9}, sc.spot.label));
  }
  spots.replaceChildren(...kids);
  $("#scan-banner").textContent = b;
  $("#scan-caption").textContent = scanCaption(img, cfg.scan?.min_db);
}

// B2.21: outline the shown alert's zone, light the door if the proof came through it, and caption the proof.
let shown = null;
function drawFocus(cfg) {
  const svg = $("#floor-map"), a = shown, z = a?.zone ? cfg.zones[a.zone] : null;
  const focus = $("#zone-focus"), proof = $("#alert-proof"), door = $("#door-marker");
  if (!focus) return;
  const lines = a ? proofLines(a, store.events, store.byId) : [];
  const viaDoor = (a?.related || []).some((id) => ["badge.swipe", "door.cross"].includes(store.byId.get(id)?.type));
  door.dataset.alert = a && viaDoor ? a.severity : "";
  focus.setAttribute("display", z ? "inline" : "none");
  if (z) {
    const hull = coverageHull(Object.values(cfg.nodes).map((n) => n.pos));   // B2.24b: not into a dead corner
    focus.setAttribute("points", polygonPoints(clipToHull(z.polygon, hull), cfg.room?.side_m || 3));
    focus.dataset.sev = a.severity;
  }
  proof.setAttribute("display", a ? "inline" : "none");
  proof.dataset.sev = a?.severity ?? "";
  const head = a ? `${verdictLabel(a.type)}${z ? ` · ${z.label || a.zone}` : ""}` : "";
  proof.firstChild.textContent = head;
  proof.lastChild.textContent = lines.join(" · ");
  const label = a ? `Room map. Shown alert: ${a.title}. ${lines.join(", ")}` : "Room map: zones, sensor links and nodes";
  if (svg.getAttribute("aria-label") !== label) svg.setAttribute("aria-label", label);
}

// A1.16: download the path of the last N minutes (standalone HTML: map, zones visited, CSV inside)
export async function exportPath(minutes = 10) {
  const btn = $("#btn-export-path");
  if (btn) btn.disabled = true;
  try {
    const r = await fetch(`/api/track/export?minutes=${minutes}`, {headers: {Authorization: `Bearer ${store.token}`}});
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const name = (r.headers.get("Content-Disposition") || "").match(/filename="([^"]+)"/)?.[1] || "path.html";
    const a = Object.assign(document.createElement("a"), {href: URL.createObjectURL(await r.blob()), download: name});
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  } catch (err) {
    if (btn) btn.title = `Export failed: ${err.message}`;
  } finally {
    if (btn) btn.disabled = false;
  }
}

export async function initMap() {
  let cfg = DEFAULT_ROOM;
  try { cfg = await api("/api/config/room"); } catch { /* 404 or offline: use defaults */ }
  if (!cfg?.zones || !cfg?.nodes || !cfg?.links) cfg = DEFAULT_ROOM;
  build($("#floor-map"), cfg);
  $("#legend-est").hidden = !SHOW_ESTIMATE;
  $("#btn-export-path")?.addEventListener("click", () => exportPath(10));
  onState(() => draw(cfg));
  onShownAlert((a) => { shown = a; drawFocus(cfg); });
  draw(cfg);
}
