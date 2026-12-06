import test from "node:test";
import assert from "node:assert/strict";
import {severityRank, hhmmss, LAYER_ICON, modeClass, sensingClass, agentStatus} from "../js/logic.js";

test("severityRank orders severities", () => {
  const r = ["info", "low", "medium", "high", "critical"].map(severityRank);
  assert.deepEqual(r, [0, 1, 2, 3, 4]);
});
test("hhmmss format", () => assert.match(hhmmss(0), /^\d\d:\d\d:\d\d$/));
test("LAYER_ICON has the five layers", () => {
  assert.deepEqual(Object.keys(LAYER_ICON).sort(), ["digital", "physical", "radio", "response", "system"]);
});
test("modeClass", () => {
  assert.deepEqual(["live", "replay", "sim"].map(modeClass), ["mode-live", "mode-replay", "mode-sim"]);
});
test("sensingClass", () => {
  assert.deepEqual(["uncalibrated", "blinded", "calibrating", "replay", "ok"].map(sensingClass), ["bad", "bad", "warn", "warn", "ok"]);
});
test("agentStatus", () => {
  assert.equal(agentStatus({connected: false, isolated: true}), "disconnected");
  assert.equal(agentStatus({connected: true, isolated: true, locked: true}), "isolated");
  assert.equal(agentStatus({connected: true, locked: true}), "locked");
  assert.equal(agentStatus({connected: true}), "connected");
});

import {isLogEvent, logSays, roomSays, checkMark, buildEvidenceMap} from "../js/logic.js";
test("logSays", () => {
  assert.equal(logSays({type: "badge.swipe", data: {holder: "Ana", authorized: false}}), "Badge: Ana (denied)");
  assert.equal(logSays({type: "badge.swipe", data: {holder: "Ana", authorized: true, emulated: true}}),
    "Badge (emulated): Ana (authorized)");
  assert.equal(logSays({type: "auth.unlock", host: "DESK-01", data: {user: "ana"}}), "Unlock DESK-01 (ana)");
  assert.equal(logSays({type: "auth.lock", host: "DESK-01", data: {user: "ana"}}), "Lock DESK-01 (ana)");
  assert.equal(logSays({type: "auth.login", data: {user: "ana", source_ip: "192.168.43.23", decision: "deny"}}), "Login ana from .23 (deny)");
  assert.equal(logSays({type: "auth.attempt", data: {user: "ana", source_ip: "192.168.43.23"}}), "Login attempt ana from .23");
  assert.equal(logSays({type: "usb.inserted", host: "DESK-01", data: {drive: "E:"}}), "USB inserted E: on DESK-01");
  assert.equal(logSays({type: "usb.removed", host: "DESK-01", data: {}}), "USB removed ? on DESK-01");
  assert.equal(logSays({type: "net.upload_spike", data: {process: "x.exe", remote_ip: "1.2.3.4"}}), "Upload x.exe -> 1.2.3.4");
  assert.equal(logSays({type: "other", title: "T"}), "T");
  assert.equal(logSays({type: "door.cross", data: {direction: "in"}}), "Door crossing in");
  assert.equal(logSays({type: "zone.enter", zone: "desk", data: {}}), "Someone entered Desk");
});
test("isLogEvent", () => {
  assert.ok(isLogEvent({layer: "digital", type: "x"}) && isLogEvent({layer: "physical", type: "badge.swipe"}));
  assert.ok(!isLogEvent({layer: "physical", type: "zone.enter"}));
  // B2.19: alerts and command results inherit the digital layer but are not log lines
  assert.ok(!isLogEvent({layer: "digital", type: "alert.usb_intrusion"}));
  assert.ok(!isLogEvent({layer: "digital", type: "response.failed"}));
});
const bcEv = (bc) => ({type: "auth.attempt", ts: 1, data: {body_check: bc}});
test("roomSays", () => {
  assert.equal(roomSays(bcEv({zone: "desk", body: false, sensing: "ok"})), "Desk: EMPTY");
  assert.equal(roomSays(bcEv({zone: "desk", body: true, sensing: "ok"})), "Desk: person");
  assert.equal(roomSays(bcEv({zone: "desk", body: true, sensing: "blinded"})), "Sensing blinded");
  assert.equal(roomSays(bcEv({zone: null, body: null, sensing: "ok"})), "No zone bound");
  assert.equal(roomSays({type: "auth.attempt", ts: 1, data: {}}), "—");
  const sw = {type: "badge.swipe", ts: 100, data: {}};
  assert.equal(roomSays(sw, []), "Door: no crossing");
  assert.equal(roomSays(sw, [{type: "door.cross", ts: 103, data: {direction: "in"}}]), "1 in at door");
});
test("checkMark", () => {
  assert.equal(checkMark(bcEv({zone: "desk", body: true, sensing: "blinded"})).kind, "warn");
  assert.equal(checkMark(bcEv({zone: "desk", body: true, sensing: "ok"})).kind, "ok");
  assert.equal(checkMark(bcEv({zone: "desk", body: false, sensing: "ok"})).mark, "—");
  assert.equal(checkMark({type: "badge.swipe", ts: 100, data: {}}, new Map(), [{type: "door.cross", ts: 101, data: {direction: "in"}}]).kind, "ok");
});
test("buildEvidenceMap + bad precedence", () => {
  const m = buildEvidenceMap([{id: "e_al", type: "alert.login_no_body", related: ["e_a"]}, {id: "e_x", type: "auth.attempt", related: ["e_b"]}]);
  assert.deepEqual(m.get("e_a"), {alertId: "e_al", alertType: "alert.login_no_body", acked: false});
  assert.equal(m.has("e_b"), false);
  const ev = {id: "e_a", type: "auth.attempt", ts: 1, data: {body_check: {zone: "desk", body: true, sensing: "ok"}}};
  const c = checkMark(ev, m);
  assert.equal(c.kind, "bad");
  assert.equal(c.mark, "✗");
  assert.equal(c.label, "Login, desk empty");
  assert.equal(c.alertId, "e_al");
  assert.equal(checkMark({...ev, id: "e_z", data: {body_check: {zone: "desk", body: true, sensing: "blinded"}}}, m).kind, "warn");
});

import {pickAlert} from "../js/logic.js";
test("pickAlert", () => {
  const evs = [
    {id: "a", type: "alert.ghost", severity: "high"},
    {id: "b", type: "alert.linger", severity: "medium"},
    {id: "c", type: "door.cross", severity: "critical"},
  ];
  assert.equal(pickAlert(evs, new Set()).id, "a");
  assert.equal(pickAlert(evs, new Set(["a"])), null);
  evs.push({id: "d", type: "alert.exfiltration", severity: "critical"});
  assert.equal(pickAlert(evs, new Set()).id, "d");
  assert.equal(pickAlert(evs, new Set(["d"])).id, "a");
});

import {polygonPoints, linkState, zoneFill, agentLook, toPx} from "../js/logic.js";
test("map helpers", () => {
  assert.equal(polygonPoints([[0, 0], [3, 0], [1.5, 1.5]], 3), "80,80 380,80 230,230");
  assert.deepEqual(toPx([3, 3], 3), [380, 380]);
  assert.deepEqual([{z: 2.9}, {z: 3}, {z: 5}, undefined, {z: null}].map(linkState), ["ok", "warn", "hot", "none", "none"]);
  assert.equal(zoneFill({occupied: false, presumed: true}), "presumed");
  assert.equal(zoneFill({occupied: true, presumed: true}), "occupied");
  assert.equal(zoneFill(undefined), "empty");
  assert.deepEqual(agentLook({connected: true, locked: true}), {locked: true, isolated: false, status: "locked"});
});

import {isFreshDoorEvent} from "../js/logic.js";
test("isFreshDoorEvent", () => {
  assert.equal(isFreshDoorEvent({type: "door.cross", ts: 100}, 104), true);
  assert.equal(isFreshDoorEvent({type: "door.cross", ts: 100}, 106), false);
  assert.equal(isFreshDoorEvent({type: "zone.enter", ts: 100}, 100), false);
});

import {ackedIds, liveSummary, liveKpis} from "../js/logic.js";
const tailgate = {id: "a1", type: "alert.tailgate", severity: "high", ts: 0, title: "Tailgating at the door",
  data: {explanation: "One badge, two people."}};
const exfil = {id: "a2", type: "alert.exfiltration", severity: "critical", ts: 0, title: "Exfiltration", data: {}};
const ack = (id) => ({id: `k-${id}`, type: "response.ack", ts: 1, related: [id]});
test("ackedIds collects the alerts every response.ack names", () => {
  assert.deepEqual([...ackedIds([tailgate, ack("a1"), {type: "response.ack"}])], ["a1"]);
});
test("liveSummary", () => {
  assert.equal(liveSummary([], {occupancy: 0}), "No open alerts. 0 people are in the room now.");
  const s = liveSummary([exfil, ack("a2"), tailgate], {occupancy: 1});
  assert.match(s, /^1 open alert\. Latest: Tailgating at the door at \d\d:\d\d\. 1 person is in the room now\. 1 earlier alert acknowledged\.$/);
  assert.match(liveSummary([tailgate], null), /^1 open alert\. Latest: Tailgating at the door at \d\d:\d\d\.$/);
  assert.equal(liveSummary([], {occupancy: 0, sensing: "blinded"}), "No open alerts. Room count unverified: sensing blinded.");
});
test("liveKpis", () => {
  const evs = [exfil, tailgate, ack("a1"), {type: "badge.swipe", ts: 900}, {type: "badge.swipe", ts: 100},
    {type: "auth.verified", ts: 0}, {type: "alert.login_no_body", id: "a3", severity: "high", ts: 0}];
  const k = liveKpis(evs, {occupancy: 2, sensing: "ok", nodes: {0: {online: true}, 1: {online: false}}}, 1000);
  assert.deepEqual(k.people, {value: 2, trust: "", sub: "1 badge swipe in the last 10 min"});
  assert.deepEqual(k.alerts, {value: 2, sev: "critical", sub: "3 total · 1 acknowledged"});
  assert.deepEqual(k.logins, {value: 2, sub: "1 verified · 1 denied"});
  assert.deepEqual(k.sensing, {value: "1/2", sev: "", sub: "nodes online · sensing ok"});
  assert.deepEqual(liveKpis([], null, 0).sensing, {value: "—", sev: "", sub: "nodes online · sensing —"});
  assert.deepEqual(liveKpis([], {mode: "sim", sensing: "ok", occupancy: 1}, 0).sensing, {value: "—", sev: "", sub: "SIM mode: no sensor nodes"});
  const blind = liveKpis([], {mode: "live", sensing: "blinded", occupancy: 0, nodes: {}}, 0);
  assert.deepEqual(blind.people, {value: 0, trust: "unverified", sub: "unverified: sensing blinded"});
  assert.equal(blind.sensing.sev, "high");
  assert.equal(liveKpis([], null, 0).alerts.sev, "");
});

import {zoneGlow, alertZones, motionCentre, DEFAULT_ROOM} from "../js/logic.js";
test("zoneGlow fades over 10 s; occupied keeps a floor", () => {
  assert.equal(zoneGlow({occupied: true, last_motion: 100}, 100), 1);
  assert.equal(zoneGlow({occupied: true, last_motion: 100}, 200), 0.4);
  assert.equal(zoneGlow({occupied: false, last_motion: 100}, 105), 0.2);
  assert.equal(zoneGlow({occupied: false, last_motion: 100}, 111), 0);
  assert.equal(zoneGlow(undefined, 0), 0);
});
test("alertZones: worst open alert per zone, acked alerts drop out", () => {
  const evs = [{id: "a", type: "alert.tailgate", severity: "high", zone: "door"},
    {id: "b", type: "alert.ghost", severity: "critical", zone: "door"},
    {id: "c", type: "alert.linger", severity: "medium", zone: "rack"},
    {id: "d", type: "alert.deauth_flood", severity: "high", zone: null},
    {id: "k", type: "response.ack", related: ["b"]}];
  assert.deepEqual(alertZones(evs), {door: "high", rack: "medium"});
});
test("motionCentre: z-weighted link midpoints, null below the noise floor", () => {
  const n = DEFAULT_ROOM.nodes;
  assert.equal(motionCentre({}, n), null);
  assert.equal(motionCentre({"0-1": {z: 2.5}}, n), null);
  assert.deepEqual(motionCentre({"0-1": {z: 5}}, n), {pos: [1.5, 0], spread: 0});
  const c = motionCentre({"0-1": {z: 5}, "2-3": {z: 5}, "0-2": {z: 1}}, n);
  assert.deepEqual(c, {pos: [1.5, 1.5], spread: 1.5});
});

import {sensingView, blindedNodes, commandResults, responseOutcome, deskLine, roomAtAlert} from "../js/logic.js";
test("sensingView: SIM is simulated, blinded wins everywhere", () => {
  assert.deepEqual(sensingView({mode: "sim", sensing: "ok"}), {word: "simulated", cls: "", trusted: true});
  assert.deepEqual(sensingView({mode: "sim", sensing: "blinded"}), {word: "blinded", cls: "bad", trusted: false});
  assert.deepEqual(sensingView({mode: "live", sensing: "ok"}), {word: "ok", cls: "ok", trusted: true});
  assert.equal(sensingView({mode: "live", sensing: "uncalibrated"}).trusted, false);
  assert.deepEqual(sensingView(null), {word: "—", cls: "", trusted: false});
});
test("blindedNodes: since the last restore", () => {
  const b = (data) => ({type: "alert.sensing_blinded", data});
  assert.deepEqual([...blindedNodes([b({node: 2}), b({nodes: [0, 1]})])], ["2", "0", "1"]);
  assert.deepEqual([...blindedNodes([b({node: 2}), {type: "system.sensing_restored"}, b({node: 3})])], ["3"]);
});
const lockAlert = {id: "al", type: "alert.login_no_body", host: "DESK-01", ts: 100, data: {response: "login denied, DESK-01 locked"}};
const failed = {type: "response.failed", host: "DESK-01", ts: 100, title: "Lock failed on DESK-01", data: {error: "agent not connected"}};
const locked = {type: "response.lock", host: "DESK-01", ts: 101, title: "Locked DESK-01", data: {ok: true}};
test("responseOutcome: plan, waiting, done, failed", () => {
  assert.equal(responseOutcome({data: {}}, []), null);
  assert.deepEqual(responseOutcome({host: "DESK-01", ts: 0, data: {response: "alert only"}}, []), {kind: "plan", text: "Response: alert only"});
  assert.equal(responseOutcome(lockAlert, []).kind, "pending");
  const f = responseOutcome(lockAlert, [failed, {...failed, host: "OTHER"}]);
  assert.equal(f.kind, "failed");
  assert.match(f.text, /^Response: Lock failed on DESK-01: agent not connected \(\d\d:\d\d:\d\d\)$/);
  assert.match(responseOutcome(lockAlert, [locked]).text, /^Response: Locked DESK-01 \(/);
  assert.equal(responseOutcome(lockAlert, [{...locked, ts: 500}]).kind, "pending"); // a later manual lock is not this alert's
  assert.equal(responseOutcome(lockAlert, [{...locked, data: {ok: false}}]).kind, "failed");
  // the next alert on the same host owns the results after it; repeats collapse
  const usb = {id: "u", type: "alert.usb_intrusion", host: "DESK-01", ts: 111};
  const f2 = responseOutcome(lockAlert, [lockAlert, failed, {...failed, ts: 101}, usb, {...failed, ts: 111}]);
  assert.match(f2.text, /^Response: Lock failed on DESK-01: agent not connected \(/);
  assert.equal(f2.text.split("Lock failed").length, 2);
  assert.equal(commandResults([failed, {type: "response.ack", host: "DESK-01", ts: 100}], "DESK-01").length, 1);
});
test("deskLine: agent state and last command result", () => {
  assert.deepEqual(deskLine(undefined, [], "DESK-01"), {status: "disconnected", text: "Agent not connected", last: "", lastOk: null});
  const d = deskLine({connected: true, locked: true}, [failed, locked], "DESK-01");
  assert.equal(d.text, "Locked");
  assert.match(d.last, /^Last command: Locked DESK-01 at /);
  assert.equal(d.lastOk, true);
  assert.equal(deskLine(undefined, [failed], "DESK-01").lastOk, false);
});
test("roomAtAlert: the room's side of the evidence", () => {
  const att = {id: "e1", type: "auth.attempt", ts: 1, data: {body_check: {zone: "desk", body: false, sensing: "ok"}}};
  const byId = new Map([["e1", att], ["e2", {...att, id: "e2", data: {body_check: {zone: "desk", sensing: "blinded"}}}]]);
  assert.equal(roomAtAlert({related: ["missing", "e1"]}, [], byId), "Desk: EMPTY");
  assert.equal(roomAtAlert({related: ["e2"]}, [], byId), "Sensing blinded, can't verify");
  assert.equal(roomAtAlert({related: []}, [], byId), null);
});

import {verdictLabel} from "../js/logic.js";
test("verdictLabel: human words, readable fallback", () => {
  assert.equal(verdictLabel("alert.usb_intrusion"), "USB, nobody badged");
  assert.equal(verdictLabel("alert.tailgate"), "Tailgate");
  assert.equal(verdictLabel("alert.new_rule_x"), "New rule x");
});
test("acknowledged verdicts are marked", () => {
  const evs = [{id: "al", type: "alert.tailgate", related: ["sw"]}, {id: "k", type: "response.ack", related: ["al"]}];
  const c = checkMark({id: "sw", type: "badge.swipe", ts: 0, data: {}}, buildEvidenceMap(evs), evs);
  assert.equal(c.kind, "bad");
  assert.equal(c.acked, true);
  assert.equal(c.label, "Tailgate · acked");
});

import {openAlerts, proofLines} from "../js/logic.js";
test("openAlerts: unacknowledged, worst then newest first", () => {
  const evs = [{id: "m", type: "alert.linger", severity: "medium", ts: 5}, {id: "h1", type: "alert.tailgate", severity: "high", ts: 1},
    {id: "h2", type: "alert.ghost", severity: "high", ts: 2}, {id: "x", type: "door.cross", ts: 3}, {id: "k", type: "response.ack", related: ["h2"]}];
  assert.deepEqual(openAlerts(evs).map((e) => e.id), ["h1", "m"]);
});
test("proofLines: log and room sides of the evidence, door crossings counted", () => {
  const sw = {id: "sw", type: "badge.swipe", layer: "physical", ts: 100, data: {holder: "Ana", authorized: true}};
  const c1 = {id: "c1", type: "door.cross", ts: 101, data: {direction: "in"}}, c2 = {...c1, id: "c2", ts: 103};
  const evs = [sw, c1, c2], byId = new Map(evs.map((e) => [e.id, e]));
  assert.deepEqual(proofLines({related: ["sw", "c1", "c2"]}, evs, byId), ["Badge: Ana (authorized)", "2 in at door"]);
  assert.deepEqual(proofLines({related: ["c1"]}, evs, byId), ["1 door crossing"]);
  const att = {id: "at", type: "auth.attempt", layer: "digital", ts: 1, data: {user: "ana", source_ip: "1.2.3.23", body_check: {zone: "desk", body: false, sensing: "ok"}}};
  assert.deepEqual(proofLines({related: ["at", "gone"]}, [att], new Map([["at", att]])), ["Login attempt ana from .23", "Desk: EMPTY"]);
});

import {idleText} from "../js/logic.js";
test("idleText: watching, lower-severity open, or all clear", () => {
  assert.equal(idleText([]), "Watching the logs and the room.");
  assert.equal(idleText([{id: "m", type: "alert.linger", severity: "medium", ts: 0}]), "1 lower-severity alert open, listed below.");
  assert.match(idleText([{id: "h", type: "alert.tailgate", severity: "high", ts: 0}, {type: "response.ack", ts: 0, related: ["h"]}]),
    /^All clear · 1 alert acknowledged, last at \d\d:\d\d\.$/);
});

// A1.15: door marker follows room.yaml door.side
import {doorMarker} from "../js/logic.js";
test("doorMarker left matches the old fixed marker", () => {
  const d = doorMarker("left", 3);
  assert.deepEqual([d.x1, d.y1, d.x2, d.y2], [80, 180, 80, 280]);
  assert.deepEqual(d.label, {x: 70, y: 190, anchor: "end"});
  assert.deepEqual(d.arrow, {x: 80, y: 230, angle: 0, tx: 0, ty: -16});
});
test("doorMarker top for the diamond layout", () => {
  const d = doorMarker("top", 3);
  assert.deepEqual([d.x1, d.y1, d.x2, d.y2], [180, 80, 280, 80]);
  assert.equal(d.arrow.angle, 90);
  assert.deepEqual([d.arrow.x, d.arrow.y], [230, 80]);
});
test("doorMarker unknown side falls back to left", () => assert.equal(doorMarker(undefined, 3).side, "left"));

// A1.16b room scan
import {heatRects, spotClass, scanBanner, scanCaption} from "../js/logic.js";
test("heatRects: row 0 is the top, small values skipped", () => {
  const r = heatRects({nx: 2, ny: 2, pixel_m: 1.5, values: [0.1, 1, 0.5, 0]}, 3);
  assert.deepEqual(r, [{x: 230, y: 80, w: 150, opacity: 0.7}, {x: 80, y: 230, w: 150, opacity: 0.35}]);
  assert.deepEqual(heatRects(null, 3), []);
});
test("spotClass", () => assert.deepEqual([true, false, null].map(spotClass), ["ok", "missed", "pending"]));
test("scan banner", () => {
  const sc = {active: true, phase: "settle", remaining_s: 3.2, done: 5, total: 16, spot: {label: "B2"}};
  assert.equal(scanBanner(sc), "Place phone at B2 · 4 s · 5/16");
  assert.equal(scanBanner({...sc, phase: "capture", remaining_s: 4}), "Measuring B2 · 4 s · 5/16");
});
test("st.scan missing renders nothing", () => {
  assert.equal(scanBanner(undefined), "");
  assert.equal(scanCaption(null), "");
});
test("scanCaption", () => {
  const peak = {x: 1, y: 1};
  assert.equal(scanCaption({mode: "diff", peak, max_db: 8.123}), "Wi-Fi obstacle estimate · proof of concept · two scans · strongest drop 8.1 dB");
  assert.match(scanCaption({mode: "model", peak, max_db: 5}), /one scan, noisier · strongest drop 5.0 dB/);
  assert.equal(scanCaption({peak: null, max_db: 1}), "Wi-Fi obstacle estimate · no change above 3 dB");
  assert.equal(scanCaption({peak: null}, 4), "Wi-Fi obstacle estimate · no change above 4 dB");
});

// B2.24 coverage hull and dead corners
import {coverageHull, insidePolygon, deadCorners} from "../js/logic.js";
test("coverageHull: square layout covers the room, diamond leaves four corners", () => {
  const square = coverageHull([[0, 0], [3, 0], [3, 3], [0, 3]]);
  assert.equal(square.length, 4);
  assert.deepEqual(deadCorners(square, 3), []);
  const diamond = coverageHull([[0, 1.5], [1.5, 0], [1.5, 3], [3, 1.5]]);
  assert.equal(diamond.length, 4);
  const dead = deadCorners(diamond, 3);
  assert.deepEqual(dead.map((d) => d.corner), [[0, 0], [3, 0], [3, 3], [0, 3]]);
  assert.ok(Math.abs(dead[0].label[0] - 0.45) < 1e-9 && Math.abs(dead[0].label[1] - 0.45) < 1e-9);
});
test("insidePolygon: inside, outside, on an edge", () => {
  const diamond = [[0, 1.5], [1.5, 0], [3, 1.5], [1.5, 3]];
  assert.equal(insidePolygon([1.5, 1.5], diamond), true);
  assert.equal(insidePolygon([0.2, 0.2], diamond), false);
  assert.equal(insidePolygon([0.75, 0.75], diamond), true);   // on the C6-laptop edge
});
test("motionCentre caps a link's weight at z 20", () => {
  const n = DEFAULT_ROOM.nodes;
  // without the cap the z 200 link would hold ~92 % of the weight; capped, both weigh the same
  const c = motionCentre({"0-1": {z: 200}, "2-3": {z: 20}}, n);
  assert.deepEqual(c.pos, [1.5, 1.5]);
});
// B2.24b: zones and the alert outline stop at the coverage hull
import {clipToHull} from "../js/logic.js";
test("clipToHull: the diamond's door triangle loses its two dead corners", () => {
  const diamond = coverageHull([[0, 1.5], [1.5, 0], [1.5, 3], [3, 1.5]]);
  const door = clipToHull([[0, 0], [3, 0], [1.5, 1.5]], diamond);
  for (const p of door) assert.ok(insidePolygon(p, diamond), `${p} inside the diamond`);
  const area = (poly) => Math.abs(poly.reduce((a, p, i) => { const q = poly[(i + 1) % poly.length]; return a + p[0] * q[1] - q[0] * p[1]; }, 0)) / 2;
  assert.ok(Math.abs(area(door) - 1.125) < 1e-9);       // a quarter of the diamond (4.5 m2), not 2.25
});
test("clipToHull: square layout and a hull-less room leave the zone as it is", () => {
  const tri = [[0, 0], [3, 0], [1.5, 1.5]];
  assert.deepEqual(clipToHull(tri, coverageHull([[0, 0], [3, 0], [3, 3], [0, 3]])), tri);
  assert.deepEqual(clipToHull(tri, [[0, 0], [3, 3]]), tri);
});
