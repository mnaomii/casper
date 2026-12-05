import test from "node:test";
import assert from "node:assert/strict";

globalThis.window = globalThis; // store.js reads window.BVL_TOKEN
const {DEV_EVENTS} = await import("../js/devpanel.js");

test("DEV_EVENTS ids are unique and bodies have type and source", () => {
  assert.equal(DEV_EVENTS.length, 11);
  assert.equal(new Set(DEV_EVENTS.map((e) => e.id)).size, DEV_EVENTS.length);
  for (const e of DEV_EVENTS) assert.ok(e.body.type && e.body.source, e.id);
});
