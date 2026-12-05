import {store, onConnection, onState, onHello} from "./js/store.js";
import {api} from "./js/api.js";
import {connectWs} from "./js/ws.js";
import {initTimeline} from "./js/timeline.js";
import {initTopbar} from "./js/topbar.js";
import {initLogsVsBody} from "./js/logsvsbody.js";
import {initAlertCard} from "./js/alertcard.js";
import {initMap} from "./js/map.js";
import {initDoor} from "./js/door.js";
import {initCsfStrip} from "./js/csf.js";

const toast = document.querySelector("#toast");
let toastTimer;
const say = (t) => {
  toast.textContent = t;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.textContent = ""; }, 4000);
};

onConnection((c) => {
  document.body.classList.toggle("online", c);
  initTopbar();
});
onState(initTopbar);
onHello(initTopbar);
initTopbar();
initTimeline();
initLogsVsBody();
initAlertCard(say);
initMap();
initDoor();
initCsfStrip();
connectWs();

document.querySelector("#btn-lock-desk01").onclick = async () => {
  try {
    const r = await api("/api/control/lock", {method: "POST", body: {host: "DESK-01"}});
    say(r.cmd_id ? `cmd_id: ${r.cmd_id}` : JSON.stringify(r));
  } catch (e) {
    say(`Error: ${e.message}`);
  }
};
