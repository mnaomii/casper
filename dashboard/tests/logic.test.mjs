import test from "node:test";
import assert from "node:assert/strict";
import {severityRank, hhmmss, LAYER_ICON} from "../js/logic.js";

test("severityRank orders severities", () => {
  const r = ["info", "low", "medium", "high", "critical"].map(severityRank);
  assert.deepEqual(r, [0, 1, 2, 3, 4]);
});
test("hhmmss format", () => assert.match(hhmmss(0), /^\d\d:\d\d:\d\d$/));
test("LAYER_ICON has the five layers", () => {
  assert.deepEqual(Object.keys(LAYER_ICON).sort(), ["digital", "physical", "radio", "response", "system"]);
});
