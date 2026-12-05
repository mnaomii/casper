import {onEvent} from "./store.js";
import {severityRank} from "./logic.js";

let ctx;
window.__lastBeep = 0;

function beep() {
  ctx ||= new AudioContext();
  if (ctx.state === "suspended") ctx.resume();
  const o = ctx.createOscillator();
  o.frequency.value = 880;
  o.connect(ctx.destination);
  o.start();
  o.stop(ctx.currentTime + 0.4);
  window.__lastBeep++;
}

export function initSound() {
  const t = document.querySelector("#sound-toggle");
  onEvent((ev) => {
    // Fresh = within 5 s, so replayed/old events on page load stay silent.
    // HIGH and CRITICAL (every demo alert is HIGH); the toggle stays off by default
    if (t.checked && severityRank(ev.severity) >= 3 && Date.now() / 1000 - ev.ts <= 5) beep();
  });
}
