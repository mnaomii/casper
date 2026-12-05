import {onEvent} from "./store.js";
import {isFreshDoorEvent} from "./logic.js";

const NS = "http://www.w3.org/2000/svg";
let timer;

function arrow(svg) {
  let g = svg.querySelector("#door-arrow");
  if (g) return g;
  // map.js rebuilds the SVG on init, so the arrow is created lazily and re-created if wiped.
  const m = svg.querySelector("#door-marker");
  // A1.15: map.js stores x,y,angle,tx,ty for the door's wall; without it, the left wall as before.
  const [x, y, angle, tx, ty] = m?.dataset.arrow ? m.dataset.arrow.split(",").map(Number)
    : [80, m ? (+m.getAttribute("y1") + +m.getAttribute("y2")) / 2 : 230, 0, 0, -16];
  g = document.createElementNS(NS, "g");
  g.id = "door-arrow";
  g.setAttribute("transform", `translate(${x},${y})`);
  const rot = document.createElementNS(NS, "g");     // rotation here, so the CSS "out" flip on the path still works
  rot.setAttribute("transform", `rotate(${angle})`);
  const p = document.createElementNS(NS, "path");
  p.setAttribute("d", "M-30 0 H20 M8 -10 L20 0 L8 10");
  rot.append(p);
  const t = document.createElementNS(NS, "text");
  t.setAttribute("x", tx);
  t.setAttribute("y", ty);
  t.setAttribute("text-anchor", "middle");
  g.append(rot, t);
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
