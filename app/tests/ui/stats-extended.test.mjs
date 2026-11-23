// F3.3c: Doppelquote und häufigstes Feld im Spielende-Block (reine Logik in logic.js).
import test from "node:test";
import assert from "node:assert/strict";
import { statsExtras, viewModel } from "../../src/localdarts/server/static/logic.js";

const base = { average: 100, first9_average: 100, darts: 9, points: 300, visits: 3, highest_visit: 100 };
const stats = {
  stats_version: 3, match_id: "m1", players: ["Anna", "Ben", "Cleo"],
  match: {
    Anna: { ...base, checkout_attempts: 11, checkout_hits: 3, checkout_dart_rate: 3 / 11,
      segment_counts: { S1: 2, T20: 12, D16: 12 } },
    Ben: { ...base, checkout_attempts: 0, checkout_hits: 0, checkout_dart_rate: null, segment_counts: {} },
    Cleo: { ...base },
  },
  legs: [],
};

test("statsExtras: Doppelquote und häufigstes Feld je Spieler", () => {
  assert.deepEqual(statsExtras(stats), [
    { name: "Anna", doubles: "Doppel: 3/11 · 27 %", favorite: "Häufigstes Feld: D16 (12×)" },
    { name: "Ben", doubles: "Doppel: –", favorite: "" },
    { name: "Cleo", doubles: "Doppel: –", favorite: "" },
  ]);
  assert.deepEqual(statsExtras(null), []);
});

test("viewModel: statsExtras nur mit Statistik, statsRows unverändert", () => {
  const state = {
    match_id: "m1", status: "BEENDET", revision: 3, current_player: "Anna", current_visit_id: "v1",
    scores: { Anna: 0, Ben: 120, Cleo: 5 }, legs: { Anna: 1, Ben: 0, Cleo: 0 }, sets: { Anna: 1, Ben: 0, Cleo: 0 },
    darts: [], warnings: [],
  };
  assert.equal(viewModel(state, null, null, { stats }).statsExtras.length, 3);
  assert.deepEqual(viewModel(state, null, null, {}).statsExtras, []);
  assert.equal(Object.keys(viewModel(state, null, null, { stats }).statsRows[0]).length, 11);
});
