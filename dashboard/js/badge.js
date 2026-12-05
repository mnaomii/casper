// D1.6 emulated badge reader: one button per demo card -> POST /api/badge/tap.
const $ = (id) => document.getElementById(id);

export const cardClass = (c) => (c.authorized ? "bt-card bt-auth" : "bt-card bt-denied");
export const cardNote = (c) => (!c.known ? "not in badges.yaml: denied" : c.authorized ? "authorized" : "known, not authorized");

function result(text, ok) {
  const r = $("bt-result");
  r.textContent = text;
  r.className = ok ? "bt-ok" : "bt-fail";
}

const token = () => window.BVL_TOKEN || $("bt-token").value;

async function tap(c) {
  try {
    const r = await fetch("/api/badge/tap", {method: "POST",
      headers: {Authorization: `Bearer ${token()}`, "Content-Type": "application/json"}, body: JSON.stringify({card: c.id})});
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof body.detail === "string" ? body.detail : `HTTP ${r.status}`);
    result(`${new Date().toTimeString().slice(0, 8)} ${body.holder}: ${body.authorized ? "authorized" : "denied"}`, body.authorized);
  } catch (e) {
    result(`Error: ${e.message}`, false);
  }
}

async function init() {
  if (!window.BVL_TOKEN) $("bt-token-row").hidden = false;
  try {
    const r = await fetch("/api/badge/cards");
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const {cards} = await r.json();
    $("bt-cards").replaceChildren(...cards.map((c) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = cardClass(c);
      b.dataset.card = c.id;
      b.textContent = c.holder;
      const s = document.createElement("small");
      s.textContent = cardNote(c);
      b.append(s);
      b.onclick = () => tap(c);
      return b;
    }));
  } catch (e) {
    result(`Error: cards: ${e.message}`, false);
  }
}

if (typeof document !== "undefined") init();
