import test from "node:test";
import assert from "node:assert/strict";
import { readSetup, writeSetup } from "../../src/localdarts/server/static/setup-storage.js";

test("Entwürfe gelten nur für denselben Serverstart", (t) => {
  const contents = new Map([
    ["localdarts.neu.setup.cricket-standard", JSON.stringify({ entries: ["Alt"], values: { rounds: 5 } })],
    ["localdarts.neu.turnier", JSON.stringify({ entries: ["Alt"] })],
    ["localdarts.startOrder.x01-v1", "bull"],
    ["localdarts.neu.camera-bull", JSON.stringify({ matchId: "bull-off" })],
  ]);
  const previous = Object.getOwnPropertyDescriptor(globalThis, "localStorage");
  Object.defineProperty(globalThis, "localStorage", {
    configurable: true,
    value: { getItem: (key) => contents.get(key) ?? null, setItem: (key, value) => contents.set(key, value) },
  });
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, "localStorage", previous);
    else delete globalThis.localStorage;
  });

  const camera = contents.get("localdarts.neu.camera-bull");
  for (const [key, value] of [
    ["localdarts.neu.setup.cricket-standard", { entries: [{ kind: "guest", name: "Anna" }], values: { rounds: null } }],
    ["localdarts.neu.turnier", { entries: [{ kind: "guest", name: "Ben" }], seeding: "input" }],
    ["localdarts.startOrder.x01-v1", "manual"],
  ]) {
    assert.equal(readSetup(key, "first"), null);
    writeSetup(key, null, value);
    assert.equal(readSetup(key, "first"), null);
    writeSetup(key, "first", value);
    assert.deepEqual(readSetup(key, "first"), value);
    assert.equal(readSetup(key, "second"), null);
    assert.equal(readSetup(key, null), null);
  }
  assert.equal(contents.get("localdarts.neu.camera-bull"), camera);
});
