import {store, pushEvent, setState, setHello, setConnected} from "./store.js";
import {api} from "./api.js";

let delay = 1000;
let failures = 0;
let poll = null;

// Fallback after 3 failed reconnects: poll until the socket works again.
function startPoll() {
  if (poll) return;
  poll = setInterval(async () => {
    const last = store.events.length ? store.events[store.events.length - 1].ts : 0;
    try { (await api(`/api/events?since=${last}&limit=200`)).forEach(pushEvent); } catch { /* retry */ }
  }, 500);
}

export function connectWs() {
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/ui`);
  ws.onopen = async () => {
    delay = 1000; failures = 0;
    clearInterval(poll); poll = null;
    setConnected(true);
    try { (await api("/api/events?since=0&limit=200")).forEach(pushEvent); } catch { /* ws still feeds us */ }
  };
  ws.onmessage = (m) => {
    const msg = JSON.parse(m.data);
    if (msg.kind === "hello") setHello(msg);
    else if (msg.kind === "state") setState(msg.state);
    else if (msg.kind === "event") pushEvent(msg.event);
  };
  ws.onclose = () => {
    setConnected(false);
    if (++failures >= 3) startPoll();
    setTimeout(connectWs, delay);
    delay = Math.min(delay * 2, 5000);
  };
}
