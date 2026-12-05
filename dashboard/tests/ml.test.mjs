import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import vm from "node:vm";

// ML6: rendering of state.ml (#371) on the Live tab (app.js) and on sensing.html (sensing.js).
// app.js's imports start the dashboard (topbar.js polls the audit log on import), so the test loads app.js
// without them: only its pure ML functions are used, and start() is skipped because node has no document.
const appSrc = readFileSync(new URL("../app.js", import.meta.url), "utf8").replace(/^import .*$/gm, "");
const {mlLines, mlHtml, ML_MISMATCH} = await import(`data:text/javascript,${encodeURIComponent(appSrc)}`);

// sensing.js is a classic script: run it in a sandbox and read its functions back.
const ctx = vm.createContext({window: {}, location: {search: "", protocol: "file:", host: ""}, URLSearchParams,
  document: {addEventListener() {}}});
vm.runInContext(readFileSync(new URL("../sensing.js", import.meta.url), "utf8"), ctx);
const S = vm.runInContext("({mlView, mlTableHtml, mlPush, mlSparkPath})", ctx);
const plain = (v) => JSON.parse(JSON.stringify(v)); // objects from the sandbox have another Object.prototype

const LABELS = {door: "Entrance", desk: "Desk (DESK-01)", workbench: "Workbench", rack: "Server rack"};
const BASE = {ts: 100, sensing: "ok", occupancy: 0, zones: {}, links: {}};
const ml = (over = {}) => ({...BASE, ml: {
  mode: "auto",
  presence: {label: "occupied", p: 0.94, used: true},
  zone: {label: "desk", p: 0.81, used: true},
  count: {label: "2+", p: 0.72, used: false},
  model_date: "2026-12-04",
  count_mismatch: false,
  ...over,
}});
const texts = (st) => mlLines(st, LABELS).map((l) => l.text);

test("no ml in the state: nothing rendered", () => {
  for (const st of [null, undefined, {}, BASE, {...BASE, ml: null}]) {
    assert.deepEqual(mlLines(st, LABELS), []);
    assert.equal(mlHtml(st, LABELS), "");
    assert.equal(S.mlView(st, LABELS), null);
  }
});

test("mode off: hidden entirely, even with a mismatch flag", () => {
  const st = ml({mode: "off", count_mismatch: true});
  assert.deepEqual(mlLines(st, LABELS), []);
  assert.equal(mlHtml(st, LABELS), "");
  assert.equal(S.mlView(st, LABELS), null);
});

test("auto with mixed used flags: ML where it drives, advisory where the rule decides", () => {
  assert.deepEqual(texts(ml()), ["Presence: occupied 0.94 · ML", "Zone: Desk (DESK-01) 0.81 · ML", "People: 2+ 0.72 · advisory"]);
  const html = mlHtml(ml(), LABELS);
  assert.equal((html.match(/data-used="true"/g) || []).length, 2);
  assert.ok(!html.includes(ML_MISMATCH));
  const v = plain(S.mlView(ml(), LABELS));
  assert.deepEqual(v.rows.map((r) => [r.name, r.label, r.p, r.by]),
    [["Presence", "occupied", "0.94", "ML"], ["Zone", "Desk (DESK-01)", "0.81", "ML"], ["People", "2+", "0.72", "advisory"]]);
  assert.equal(v.model, "Model date: 2026-12-04");
  assert.equal(v.note, "");
});

test("shadow: every decision advisory, even if a used flag says otherwise", () => {
  const st = ml({mode: "shadow", zone: {label: "rack", p: 0.5, used: true}});
  assert.deepEqual(texts(st), ["Presence: occupied 0.94 · advisory", "Zone: Server rack 0.50 · advisory", "People: 2+ 0.72 · advisory"]);
  assert.ok(!mlHtml(st, LABELS).includes('data-used="true"'));
  const v = plain(S.mlView(st, LABELS));
  assert.deepEqual(v.rows.map((r) => r.by), ["advisory", "advisory", "advisory"]);
  assert.match(v.mode, /^shadow/);
});

test("adopted: a model that did not beat the rules is shown as not adopted", () => {
  const st = ml({presence: {label: "occupied", p: 0.94, used: true, adopted: true},
    zone: {label: "desk", p: 0.81, used: false, adopted: true}, count: {label: "2+", p: 0.72, used: false, adopted: false}});
  assert.deepEqual(texts(st), ["Presence: occupied 0.94 · ML", "Zone: Desk (DESK-01) 0.81 · advisory",
    "People: 2+ 0.72 · not adopted, rules decide"]);
  const shadow = {...st, ml: {...st.ml, mode: "shadow"}};
  assert.deepEqual(texts(shadow).map((t) => t.split(" · ")[1]), ["advisory", "advisory", "not adopted, rules decide"]);
  assert.deepEqual(plain(S.mlView(st, LABELS)).rows.map((r) => [r.by, r.adopted]),
    [["ML", "yes"], ["advisory", "yes"], ["advisory", "no, rules decide"]]);
  assert.deepEqual(plain(S.mlView(ml(), LABELS)).rows.map((r) => r.adopted), ["-", "-", "-"]); // field absent
  assert.ok(S.mlTableHtml(S.mlView(st, LABELS), {}, 100).includes('<th scope="col">Adopted</th>'));
});

test("count_mismatch: the note is shown on both pages", () => {
  const st = ml({count_mismatch: true});
  assert.equal(ML_MISMATCH, "Sensing sees someone, door count is 0");
  assert.ok(mlHtml(st, LABELS).endsWith(`<span class="ml-note">${ML_MISMATCH}</span>`));
  assert.equal(S.mlView(st, LABELS).note, ML_MISMATCH);
});

test("null decisions: skipped on the Live tab, a dash row on sensing.html", () => {
  const st = ml({presence: null, count: null});
  assert.deepEqual(texts(st), ["Zone: Desk (DESK-01) 0.81 · ML"]);
  assert.deepEqual(plain(S.mlView(st, LABELS)).rows.map((r) => [r.label, r.p, r.by]),
    [["-", "-", "-"], ["Desk (DESK-01)", "0.81", "ML"], ["-", "-", "-"]]);
  const none = ml({presence: null, zone: null, count: null});
  assert.equal(mlHtml(none, LABELS), "");
  assert.equal(mlHtml({...none, ml: {...none.ml, count_mismatch: true}}, LABELS), `<span class="ml-note">${ML_MISMATCH}</span>`);
});

test("zone labels: config label, else the id; null zone and uncertain; html escaped", () => {
  assert.deepEqual(texts(ml({zone: {label: "uncertain", p: 0.31, used: true}})).slice(1, 2), ["Zone: uncertain 0.31 · ML"]);
  assert.deepEqual(texts(ml({zone: {label: null, p: 0.6, used: false}})).slice(1, 2), ["Zone: none 0.60 · advisory"]);
  assert.deepEqual(mlLines(ml(), {}).map((l) => l.text).slice(1, 2), ["Zone: desk 0.81 · ML"]);
  assert.ok(mlHtml(ml(), {desk: "<b>Desk</b>"}).includes("Zone: &#60;b&#62;Desk&#60;/b&#62; 0.81"));
  assert.ok(S.mlTableHtml(S.mlView(ml(), {desk: "<i>"}), {}, 100).includes("&#60;i&#62;"));
});

test("missing model date and probability", () => {
  const st = ml({model_date: null, count: {label: "1", used: false}});
  assert.equal(texts(st)[2], "People: 1 · advisory");
  const v = S.mlView(st, LABELS);
  assert.equal(v.model, "Model date: unknown");
  assert.equal(v.rows[2].p, "-");
});

test("sparkline ring buffer keeps the last 60 s and restarts when the clock goes back", () => {
  const hist = {presence: [], zone: [], count: []};
  for (let t = 0; t <= 100; t += 0.2) S.mlPush(hist, ml(), t);
  assert.ok(hist.presence[0].t >= 40 - 1e-9 && hist.presence.length <= 302, String(hist.presence.length));
  S.mlPush(hist, BASE, 101);        // no ml: nothing pushed
  assert.ok(hist.presence.at(-1).t < 101);
  S.mlPush(hist, ml({count: null}), 5); // replay restarted
  assert.equal(hist.presence.length, 1);
  assert.equal(hist.count[0].p, null);
});

test("sparkline path: newest at the right, p=1 at the top, gaps break the line", () => {
  const ring = [{t: 40, p: 0}, {t: 70, p: 1}, {t: 80, p: null}, {t: 100, p: 0.5}];
  assert.equal(S.mlSparkPath(ring, 100), "M0.0 23.0L60.0 1.0M120.0 12.0");
  assert.equal(S.mlSparkPath([], 100), "");
  const html = S.mlTableHtml(S.mlView(ml(), LABELS), {presence: ring}, 100);
  assert.equal((html.match(/<svg class="spark"/g) || []).length, 3);
  assert.ok(html.includes('d="M0.0 23.0L60.0 1.0M120.0 12.0"'));
  assert.ok(html.includes('<tr data-by="advisory"><th scope="row">People</th><td>2+</td><td class="num">0.72</td>'));
});
