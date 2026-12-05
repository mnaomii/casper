import {store, onConnection, onState, onHello} from "./js/store.js";
import {connectWs} from "./js/ws.js";
import {initTimeline} from "./js/timeline.js";
import {initTopbar} from "./js/topbar.js";
import {initLogsVsBody} from "./js/logsvsbody.js";
import {initAlertCard} from "./js/alertcard.js";
import {initMap} from "./js/map.js";
import {initDoor} from "./js/door.js";
import {initCsfStrip} from "./js/csf.js";
import {initControls} from "./js/controls.js";
import {initSound} from "./js/sound.js";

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

initControls(say);
initSound();

if (new URLSearchParams(location.search).get("dev") === "1") {
  import("./js/devpanel.js").then((m) => m.initDevPanel());
}
