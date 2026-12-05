import {api} from "./api.js";

const sensing = (type, title, data, zone) => ({type, source: "sensing", title, ...(zone ? {zone} : {}), data});
const door = (direction) => sensing("door.cross", `Door: ${direction}`, {direction, confidence: 0.9});
const badge = (holder, ok, uid) => ({type: "badge.swipe", source: "badge", title: `Badge: ${holder}`,
  data: {holder, authorized: ok, known: ok, uid_hash: uid}});

// Keep in sync with tools/inject.py examples and the B1.9b scenarios in backend/bvl/core/sim.py.
export const DEV_EVENTS = [
  {id: "zone-enter-desk", label: "Zone enter desk", body: sensing("zone.enter", "Movement in Desk zone", {confidence: 0.85}, "desk")},
  {id: "zone-exit-desk", label: "Zone exit desk", body: sensing("zone.exit", "Desk zone empty", {duration_s: 30}, "desk")},
  {id: "door-in", label: "Door in", body: door("in")},
  {id: "door-out", label: "Door out", body: door("out")},
  {id: "badge-ana", label: "Badge Ana", body: badge("Ana", true, "demo-ana")},
  {id: "badge-unknown", label: "Badge unknown", body: badge("unknown", false, "demo-x")},
  {id: "unlock-desk01", label: "Unlock DESK-01", body: {type: "auth.unlock", source: "agent:DESK-01",
    title: "Unlock DESK-01 (ana)", host: "DESK-01", data: {user: "ana"}}},
  {id: "attempt-remote", label: "Login attempt from .23", body: {type: "auth.attempt", source: "portal",
    title: "Login attempt ana from .23", data: {user: "ana", source_ip: "192.168.43.23", kind: "web", password_ok: true}}},
  {id: "usb-desk01", label: "USB insert DESK-01", body: {type: "usb.inserted", source: "agent:DESK-01",
    title: "USB inserted E: on DESK-01", host: "DESK-01",
    data: {drive: "E:", kind: "storage", volume_label: "DEMO-STICK", volume_serial_hash: "demo0001"}}},
  {id: "upload-desk01", label: "Upload spike DESK-01", body: {type: "net.upload_spike", source: "agent:DESK-01",
    host: "DESK-01", title: "Upload spike on DESK-01",
    data: {pid: 4242, process: "python.exe", exe: "C:\Python312\python.exe", remote_ip: "192.168.43.23",
      remote_port: 9000, rate_bps: 5000000, bytes_total: 20000000, allowlisted: false}}},
  {id: "rogue-ap", label: "Rogue AP", body: {type: "radio.rogue_ap", source: "radio", title: "Rogue AP: BVL-Corp",
    data: {ssid: "BVL-Corp", bssid_hash: "ffeeddcc", channel: 6, security: "WPA2", expected_bssids: ["a1b2c3d4"]}}},
];

function errText(e) {
  try {
    const d = JSON.parse(e.message).detail;
    return typeof d === "string" ? d : JSON.stringify(d);
  } catch { return e.message; }
}

export async function initDevPanel() {
  const panel = document.querySelector("#dev-panel");
  panel.hidden = false;
  const result = document.createElement("div");
  result.id = "dev-result";
  let timer;
  const show = (t) => {
    result.textContent = t;
    clearTimeout(timer);
    timer = setTimeout(() => { result.textContent = ""; }, 4000);
  };
  const add = (cls, text, fn, attr) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = cls;
    b.textContent = text;
    Object.assign(b.dataset, attr);
    b.onclick = async () => {
      try { show(await fn()); } catch (e) { show(`Error: ${errText(e)}`); }
    };
    panel.append(b);
    return b;
  };
  panel.append(result);

  const mode = add("", "Set SIM mode", async () => {
    if (!window.confirm("Switch to SIM mode?")) return "Cancelled";
    await api("/api/control/mode", {method: "POST", body: {mode: "sim"}});
    return "OK: mode SIM";
  });
  mode.id = "dev-mode-sim";
  for (const ev of DEV_EVENTS) {
    add("dev-event", ev.label, async () => `OK: ${(await api("/api/events", {method: "POST", body: ev.body})).id}`,
      {eventId: ev.id});
  }
  try {
    const {scenarios} = await api("/api/sim/scenarios");
    for (const s of scenarios) {
      const b = add("dev-scenario", `Scenario: ${s.name}`, async () => {
        await api("/api/sim/scenario", {method: "POST", body: {name: s.name}});
        return `OK: scenario ${s.name} started`;
      }, {scenario: s.name});
      b.title = s.description;
    }
  } catch (e) { show(`Error: scenarios: ${errText(e)}`); }
}
