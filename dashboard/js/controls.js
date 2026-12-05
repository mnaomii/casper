import {store, onEvent, onState, onHello} from "./store.js";
import {api} from "./api.js";
import {scanProgress} from "./logic.js";

const $ = (s) => document.querySelector(s);
export const confirmAction = (message) => window.confirm(message);

// The API error body is JSON {"detail": ...}; show just the detail.
function errText(e) {
  try {
    const d = JSON.parse(e.message).detail;
    return typeof d === "string" ? d : JSON.stringify(d);
  } catch { return e.message; }
}

export function initControls(say) {
  // Runs fn with the button disabled; fn returns the toast text, or throws.
  const run = (btn, fn) => async () => {
    btn.disabled = true;
    try { say(await fn()); } catch (e) { say(`Error: ${errText(e)}`); } finally { btn.disabled = false; }
  };
  const post = (path, body) => api(`/api/control/${path}`, {method: "POST", body});
  const wire = (id, fn) => { const b = $(id); b.onclick = run(b, fn); return b; };
  const sure = (msg) => confirmAction(msg);

  // calibrate returns 200 at once; the work continues in the background.
  wire("#btn-calibrate-empty", async () => {
    await post("calibrate_empty", {seconds: 30});
    return "Calibrating for 30 s: keep the room empty";
  });

  // A1.16b room scan: the controls only show when the backend reports st.scan.
  const showScan = () => {
    const sc = store.state?.scan, on = !!sc?.active;
    $("#scan-row").hidden = !sc;
    $("#btn-scan-ref").disabled = $("#btn-scan-cur").disabled = on;
    $("#btn-scan-stop").disabled = !on;
    $("#scan-progress").textContent = scanProgress(sc);
  };
  onState(showScan);
  showScan();
  for (const [id, label] of [["#btn-scan-ref", "reference"], ["#btn-scan-cur", "current"]]) {
    wire(id, async () => { await post("scan_start", {label}); return `Scan started (${label})`; });
  }
  wire("#btn-scan-stop", async () => { await post("scan_stop"); return "Scan stopped"; });

  // Top-bar pill: shows the state, a click flips it. Armed = any movement in the room raises an alert.
  const arm = $("#btn-arm");
  const showArm = () => {
    const on = !!store.state?.armed;
    arm.textContent = on ? "Alarm armed" : "Alarm off";
    arm.dataset.armed = String(on);
    arm.title = on ? "Any movement in the room raises an alert. Click to turn the alarm off."
      : "Click to arm: any movement in the room will raise an alert.";
  };
  onState(showArm);
  showArm();
  wire("#btn-arm", async () => {
    if (store.state?.armed && !sure("Turn the alarm off? Movement in the room will no longer raise an alert.")) return "Cancelled";
    const r = await post(store.state && store.state.armed ? "disarm" : "arm");
    store.state = r;
    showArm();
    return r.armed ? "Alarm armed" : "Alarm off";
  });

  wire("#btn-reset-count", async () => {
    if (!sure("Reset the people count to 0?")) return "Cancelled";
    await post("reset_count");
    return "People count reset to 0";
  });
  // B2.19: a 200 only means the command was sent; the DESK-01 card shows the agent's result when it comes back.
  wire("#btn-release-desk01", async () => {
    if (!sure("Release DESK-01 (unlock + remove isolation)?")) return "Cancelled";
    await post("release", {host: "DESK-01"});
    return "Release sent to DESK-01, waiting for the agent";
  });
  wire("#btn-lock-desk01", async () => {
    await post("lock", {host: "DESK-01"});
    return "Lock sent to DESK-01, waiting for the agent";
  });

  // Follow the server's mode only when it changes, so a state tick doesn't undo a pick not yet sent.
  let shownMode;
  const showMode = () => {
    const m = (store.state && store.state.mode) || store.mode;
    if (m !== shownMode) { shownMode = m; $("#select-mode").value = m; }
  };
  onState(showMode);
  onHello(showMode);
  wire("#btn-set-mode", async () => {
    const mode = $("#select-mode").value;
    const M = mode.toUpperCase();
    if (!sure(`Switch to ${M} mode? The dashboard will show ${M} loudly.`)) return "Cancelled";
    const body = {mode};
    if (mode === "replay") {
      const name = window.prompt("Recording file name under recordings/");
      if (!name) return "Cancelled";
      body.file = `recordings/${name}`;
    }
    await post("mode", body);
    return `Switched to ${M} mode`;
  });

  wire("#btn-set-channel", async () => {
    const channel = Number($("#select-channel").value);
    if (!sure(`Set Wi-Fi channel to ${channel} on all nodes?`)) return "Cancelled";
    await post("channel", {channel});
    return `Channel ${channel} sent to all nodes`;
  });
  // Start the picker at the configured channel (config/room.yaml), not at 1.
  api("/api/config/room").then((c) => { if (c?.sensing?.channel) $("#select-channel").value = String(c.sensing.channel); }).catch(() => {});

  // Fallback recording: events seen since Start, saved client-side.
  let recording = false, seen = [];
  onEvent((ev) => { if (recording) seen.push(ev); });
  const rec = $("#btn-record");
  const setRec = (on) => { recording = on; rec.textContent = on ? "Stop & save" : "Record"; };
  let local = false;
  const stamp = () => new Date().toISOString().replace(/[-:]/g, "").replace("T", "-").slice(0, 15);
  const download = (events) => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(events)], {type: "application/json"}));
    a.download = `events-${stamp()}.json`;
    a.click();
    URL.revokeObjectURL(a.href);
    return a.download;
  };
  wire("#btn-record", async () => {
    if (!recording) {
      const scenario = $("#input-scenario").value.trim() || "s1-normal";
      seen = [];
      local = false;
      try { await post("record", {action: "start", scenario}); }
      catch (e) {
        if (!/recorder not available/.test(e.message)) throw e; // 503: record in the browser instead
        local = true;
      }
      setRec(true);
      return local ? "Recording in the browser (backend recorder unavailable)" : "Recording started";
    }
    setRec(false);
    if (local) return `Saved ${download(seen)} (${seen.length} events)`;
    const r = await post("record", {action: "stop"});
    return `Saved ${r.file}`;
  });
}
