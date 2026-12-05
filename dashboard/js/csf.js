import {api} from "./api.js";

let maps = {functions: {}, categories: {}, subcategories: {}};

export const csfTitle = (id) => maps.subcategories?.[id] ?? maps.categories?.[id] ?? "";
const line = (id) => (csfTitle(id) ? `${id}: ${csfTitle(id)}` : id);

// Click a CSF chip on the alert card: a popover names the id. The full map is the Coverage tab.
export function initCsfChips() {
  const pop = document.createElement("div");
  pop.id = "csf-popover";
  pop.hidden = true;
  document.body.append(pop);
  api("/api/csf", {}).then((m) => { maps = m; }).catch(() => {});

  document.addEventListener("click", (e) => {
    const chip = e.target.closest?.(".csf-chip");
    if (chip) {
      pop.textContent = line(chip.dataset.csf);
      const r = chip.getBoundingClientRect();
      pop.style.left = `${r.left + window.scrollX}px`;
      pop.style.top = `${r.bottom + window.scrollY + 4}px`;
      pop.hidden = false;
    } else if (!e.target.closest?.("#csf-popover")) pop.hidden = true;
  });
}
