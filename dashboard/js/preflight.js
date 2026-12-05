const $ = (id) => document.getElementById(id);

function row(c) {
  const tr = document.createElement("tr");
  tr.id = `pf-${c.name}`;
  tr.className = c.ok ? "pf-ok" : "pf-fail";
  for (const t of [c.ok ? "OK" : "FAIL", c.name, c.detail]) {
    const td = document.createElement("td");
    td.textContent = t;
    tr.appendChild(td);
  }
  return tr;
}

function summary(text, cls) {
  const s = $("pf-summary");
  s.textContent = text;
  s.className = cls;
}

async function run() {
  const lock = $("pf-test-lock").checked; // a real lock: only on this explicit tick
  const headers = lock ? {Authorization: `Bearer ${$("pf-token").value}`} : {};
  $("pf-rows").replaceChildren();
  summary("running...", "");
  try {
    const r = await fetch(lock ? "/api/preflight?test_lock=1" : "/api/preflight", {headers});
    if (!r.ok) throw new Error(r.status === 404 ? "endpoint /api/preflight not available (404)" : `HTTP ${r.status}`);
    const {checks} = await r.json();
    $("pf-rows").replaceChildren(...checks.map(row));
    const bad = checks.filter((c) => !c.ok).length;
    summary(bad ? `${bad} RED` : "ALL GREEN", bad ? "pf-fail" : "pf-ok");
  } catch (e) {
    summary(`FAIL: ${e.message}`, "pf-fail");
  }
}

$("pf-run").addEventListener("click", run);
