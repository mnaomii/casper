const MAX = 2000;
export const store = {events: [], byId: new Map(), state: null, mode: "live", connected: false, token: window.BVL_TOKEN};
const L = {event: [], state: [], hello: [], conn: []};
const fire = (k, v) => L[k].forEach((fn) => fn(v));
export function pushEvent(ev) {
  if (store.byId.has(ev.id)) return;
  store.events.push(ev);
  store.byId.set(ev.id, ev);
  if (store.events.length > MAX) store.byId.delete(store.events.shift().id);
  fire("event", ev);
}
export function setState(st) { store.state = st; fire("state", st); }
export function setHello(msg) { store.mode = msg.mode; fire("hello", msg); }
export function setConnected(c) { store.connected = c; fire("conn", c); }
export const onEvent = (fn) => L.event.push(fn);
export const onState = (fn) => L.state.push(fn);
export const onHello = (fn) => L.hello.push(fn);
export const onConnection = (fn) => L.conn.push(fn);
