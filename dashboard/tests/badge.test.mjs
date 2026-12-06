import test from "node:test";
import assert from "node:assert/strict";

const {cardClass, cardNote} = await import("../js/badge.js");

test("tap page labels: authorized, known-unauthorized, unknown", () => {
  assert.equal(cardClass({authorized: true, known: true}), "bt-card bt-auth");
  assert.equal(cardClass({authorized: false, known: false}), "bt-card bt-denied");
  assert.equal(cardNote({authorized: true, known: true}), "authorized");
  assert.equal(cardNote({authorized: false, known: true}), "known, not authorized");
  assert.equal(cardNote({authorized: false, known: false}), "not in badges.yaml: denied");
});

const {demoResetText} = await import("../js/badge.js");
test("demo reset message", () => {
  assert.equal(demoResetText({occupancy: 0, acknowledged: 3}), "Demo reset: people count 0, 3 open alerts acknowledged");
  assert.equal(demoResetText({occupancy: 0, acknowledged: 1}), "Demo reset: people count 0, 1 open alert acknowledged");
  assert.equal(demoResetText({occupancy: 0, acknowledged: 0}), "Demo reset: people count 0, no open alerts");
});
