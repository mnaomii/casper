import {store, onEvent} from "./store.js";
import {layerOf, hhmmss, LAYER_ICON, SEV_WORD, logSays} from "./logic.js";

const MAX_ROWS = 500;
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};

function row(ev) {
  const layer = layerOf(ev);
  const li = el("li", `tl-row layer-${layer} sev-${ev.severity}`);
  li.dataset.eventId = ev.id;
  li.dataset.type = ev.type;
  const isAlert = ev.type.startsWith("alert.");
  li.append(el("span", "tl-time", hhmmss(ev.ts)), el("span", "tl-icon", LAYER_ICON[layer] || ""),
    el("span", "tl-layer", layer), el("span", "tl-title", logSays(ev)),
    el("span", "tl-sev", (isAlert ? "⚠ " : "") + (SEV_WORD[ev.severity] || ev.severity)));
  let pre = null;
  li.onclick = (e) => {
    if (e.target.closest(".tl-children")) return;
    if (pre) { pre.remove(); pre = null; return; }
    pre = el("pre", "tl-json", JSON.stringify(ev.data, null, 2));
    li.insertBefore(pre, li.querySelector(".tl-children"));
  };
  if (isAlert) {
    const ul = el("ul", "tl-children");
    for (const id of ev.related || []) {
      const r = store.byId.get(id);
      if (!r) continue;
      const c = el("li", `tl-row tl-child layer-${layerOf(r)} sev-${r.severity}`);
      c.dataset.eventId = id;
      c.append(el("span", "tl-title", logSays(r)), el("span", "tl-time", hhmmss(r.ts)));
      ul.append(c);
    }
    li.append(ul);
  }
  return li;
}

export function initTimeline() {
  const list = document.querySelector("#timeline");
  const add = (ev) => {
    list.prepend(row(ev));
    while (list.children.length > MAX_ROWS) list.lastChild.remove();
  };
  store.events.forEach(add);
  onEvent(add);
  document.querySelectorAll("#timeline-filters .chip-filter").forEach((b) => {
    b.onclick = () => b.classList.toggle("off", list.classList.toggle(`hidden-layer-${b.dataset.layer}`));
  });
}
