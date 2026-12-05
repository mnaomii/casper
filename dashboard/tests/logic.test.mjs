import test from "node:test";
import assert from "node:assert/strict";
import {severityRank, hhmmss, LAYER_ICON, modeClass, sensingClass, agentStatus} from "../js/logic.js";

test("severityRank orders severities", () => {
  const r = ["info", "low", "medium", "high", "critical"].map(severityRank);
  assert.deepEqual(r, [0, 1, 2, 3, 4]);
});
test("hhmmss format", () => assert.match(hhmmss(0), /^\d\d:\d\d:\d\d$/));
test("LAYER_ICON has the five layers", () => {
  assert.deepEqual(Object.keys(LAYER_ICON).sort(), ["digital", "physical", "radio", "response", "system"]);
});
test("modeClass", () => {
  assert.deepEqual(["live", "replay", "sim"].map(modeClass), ["mode-live", "mode-replay", "mode-sim"]);
});
test("sensingClass", () => {
  assert.deepEqual(["uncalibrated", "blinded", "calibrating", "replay", "ok"].map(sensingClass), ["bad", "bad", "warn", "warn", "ok"]);
});
test("agentStatus", () => {
  assert.equal(agentStatus({connected: false, isolated: true}), "disconnected");
  assert.equal(agentStatus({connected: true, isolated: true, locked: true}), "isolated");
  assert.equal(agentStatus({connected: true, locked: true}), "locked");
  assert.equal(agentStatus({connected: true}), "connected");
});
