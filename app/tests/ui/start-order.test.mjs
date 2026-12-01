import assert from "node:assert/strict";
import test from "node:test";
import { moveEntry, syncOrder } from "../../src/localdarts/server/static/start-order.js";

test("Ein Eintrag kann nach oben oder unten über mehrere Plätze verschoben werden", () => {
  const order = [1, 2, 4];
  assert.deepEqual(moveEntry(order, 1, 4), [2, 4, 1]);
  assert.deepEqual(moveEntry(order, 4, 1), [4, 1, 2]);
  assert.deepEqual(order, [1, 2, 4]);
});

test("Teams werden als ganze Einträge umsortiert", () => {
  assert.deepEqual(moveEntry(["Team A", "Team B", "Team C"], "Team B", "Team A"),
    ["Team B", "Team A", "Team C"]);
});

test("Ein fehlender Ziel- oder Starteintrag lässt die Reihenfolge bestehen", () => {
  const order = [1, 3];
  assert.deepEqual(moveEntry(order, 1, 1), [1, 3]);
  assert.deepEqual(moveEntry(order, 1, undefined), [1, 3]);
  assert.deepEqual(moveEntry(order, 2, 1), [1, 3]);
});

test("Die manuelle Reihenfolge behält belegte Plätze und hängt neue Plätze an", () => {
  const order = [4, 3, 1];
  assert.deepEqual(syncOrder(order, [1, 2, 4, 5]), [4, 1, 2, 5]);
  assert.deepEqual(order, [4, 3, 1]);
  assert.deepEqual(syncOrder([], [1, 3, 4]), [1, 3, 4]);
  assert.deepEqual(syncOrder(order, []), []);
});
