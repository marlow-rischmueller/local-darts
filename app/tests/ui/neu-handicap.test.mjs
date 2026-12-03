import test from "node:test";
import assert from "node:assert/strict";

import { handicapScores } from "../../src/localdarts/server/static/neu/handicap.js";

const groups = [
  { slot: 1, profiles: ["a"] },
  { slot: 2, profiles: ["b"] },
  { slot: 3, profiles: ["c"] },
  { slot: 4, profiles: [null] },
];

test("start scores are rounded to tens and skip profiles without enough data", () => {
  const scores = handicapScores(501, groups, { a: 42, b: 63 });
  assert.deepEqual(scores.map(({ slot, score }) => [slot, score]), [[1, 330], [2, 501]]);
  assert.deepEqual(handicapScores(501, groups, { a: 42 }), []);
  assert.deepEqual(handicapScores("?", groups, { a: 42, b: 63 }), []);
});

test("extreme proposals are valid for all X01 in/out rules", () => {
  assert.deepEqual(handicapScores(100001, groups, { a: 0.01, b: 180 }).map(({ score }) => score), [10, 100001]);
  // Unter 10 gibt es keinen sinnvollen Vorschlag (kleinster Vorschlagswert 10 läge über dem Startwert).
  assert.deepEqual(handicapScores(3, groups, { a: 42, b: 63 }), []);
  assert.deepEqual(handicapScores(9, groups, { a: 42, b: 63 }), []);
});

test("team averages require data for each member", () => {
  const teams = [
    { slot: 1, profiles: ["a", "b"] },
    { slot: 2, profiles: ["c"] },
    { slot: 3, profiles: ["d", null] },
  ];
  assert.deepEqual(handicapScores(501, teams, { a: 40, b: 60, c: 100, d: 60 })
    .map(({ slot, score }) => [slot, score]), [[1, 250], [2, 501]]);
  assert.deepEqual(handicapScores(501, teams, { a: 40, c: 100, d: 60 }), []);
});
