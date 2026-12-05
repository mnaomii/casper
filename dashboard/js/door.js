import {onEvent} from "./store.js";
import {isFreshDoorEvent} from "./logic.js";

const NS = "http://www.w3.org/2000/svg";
let timer;

function arrow(svg) {
  let g = svg.querySelector("#door-arrow");
  if (g) return g;
  // map.js rebuilds the SVG on init, so the arrow is created lazily and re-created if wiped.
  const m = svg.querySelector("#door-marker");
  const y = m ? (+m.getAttribute("y1") + +m.getAttribute("y2")) / 2 : 230;
  g = document.createElementNS(NS, "g");
  g.id = "door-arrow";
  g.setAttribute("transform", `translate(80,${y})`);
  const p = document.createElementNS(NS, "path");
  p.setAttribute("d", "M-30 0 H20 M8 -10 L20 0 L8 10");
  const t = document.createElementNS(NS, "text");
  t.setAttribute("y", -16);
  t.setAttribute("text-anchor", "middle");
  g.append(p, t);
  svg.append(g);
  return g;
}

export function initDoor() {
  onEvent((ev) => {
    const svg = document.querySelector("#floor-map");
    if (!svg || !isFreshDoorEvent(ev, Date.now() / 1000)) return;
    const dir = ev.data?.direction === "out" ? "out" : "in";
    const g = arrow(svg), occ = document.querySelector("#occupancy");
    g.dataset.direction = dir;
    g.querySelector("text").textContent = dir.toUpperCase();
    g.removeAttribute("hidden");
    g.style.display = "";
    occ?.classList.add("pulse");
    clearTimeout(timer);
    timer = setTimeout(() => {
      g.setAttribute("hidden", "");
      g.style.display = "none";
      occ?.classList.remove("pulse");
    }, 1500);
  });
}
