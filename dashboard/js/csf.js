import {onEvent} from "./store.js";
import {api} from "./api.js";
import {functionsOf} from "./logic.js";

let maps = {functions: {}, categories: {}, subcategories: {}};
const seen = {}; // function prefix -> Set of ids seen

export const csfTitle = (id) => maps.subcategories?.[id] ?? maps.categories?.[id] ?? "";
const line = (id) => (csfTitle(id) ? `${id}: ${csfTitle(id)}` : id);

function setTip(fn, tile) {
  const ids = [...(seen[fn] || [])];
  tile.title = `${maps.functions?.[fn] ?? fn}: ${ids.map(line).join("; ")}`;
}

export function initCsfStrip() {
  const pop = document.createElement("div");
  pop.id = "csf-popover";
  pop.hidden = true;
  document.body.append(pop);
  api("/api/csf", {}).then((m) => { maps = m; }).catch(() => {});

  const show = (target, ids, head) => {
    pop.replaceChildren(...[head, ...ids.map(line)].filter(Boolean).map((t) => {
      const d = document.createElement("div");
      d.textContent = t;
      return d;
    }));
    const r = target.getBoundingClientRect();
    pop.style.left = `${r.left + window.scrollX}px`;
    pop.style.top = `${r.bottom + window.scrollY + 4}px`;
    pop.hidden = false;
  };
  document.addEventListener("click", (e) => {
    const chip = e.target.closest?.(".csf-chip");
    const tile = e.target.closest?.(".csf-tile");
    if (chip) show(chip, [chip.dataset.csf]);
    else if (tile) {
      const fn = tile.id.slice(4);
      show(tile, [...(seen[fn] || [])], maps.functions?.[fn] ?? fn);
    } else if (!e.target.closest?.("#csf-popover")) pop.hidden = true;
  });

  onEvent((ev) => {
    const ids = ev.data?.csf;
    if (!Array.isArray(ids)) return;
    for (const fn of functionsOf(ids)) {
      const tile = document.querySelector(`#csf-${fn}`);
      if (!tile) continue;
      (seen[fn] ??= new Set());
      ids.filter((i) => i.split(".")[0] === fn).forEach((i) => seen[fn].add(i));
      tile.dataset.count = String(Number(tile.dataset.count || 0) + 1);
      setTip(fn, tile);
      tile.classList.add("pulse");
      clearTimeout(tile._t);
      tile._t = setTimeout(() => tile.classList.remove("pulse"), 2000);
    }
  });
}
