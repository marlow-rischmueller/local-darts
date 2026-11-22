// F3.3: Anzeige des Match-Averages und des Statistikblocks (reine Logik in logic.js).
import test from "node:test";
import assert from "node:assert/strict";
import { averageLabel, statsBlock } from "../../src/localdarts/server/static/logic.js";

const metrics = (over = {}) => ({
  average: 150.5, first9_average: 150.5, darts: 6, points: 301, visits: 2, highest_visit: 180,
  count_100: 2, count_140: 1, count_180: 1, legs_won: 0, highest_finish: null,
  best_leg_darts: null, checkout_chances: 0, checkout_rate: null, ...over,
});
const stats = {
  stats_version: 1, match_id: "m1", players: ["Anna", "Ben"],
  match: { Anna: metrics(), Ben: metrics({ average: null, first9_average: null, darts: 0, points: 0 }) },
  legs: [],
};

test("Average je Spieler, ohne Darts Strich, ohne Statistik leer", () => {
  assert.equal(averageLabel(stats, "Anna"), "Ø 150,50");
  assert.equal(averageLabel(stats, "Ben"), "Ø –");
  assert.equal(averageLabel(null, "Anna"), "");
  assert.equal(averageLabel(stats, "Unbekannt"), "");
});

test("Statistikblock: eine Zeile je Spieler mit allen Kennzahlen", () => {
  const rows = statsBlock(stats);
  assert.equal(rows.length, 2);
  assert.deepEqual(rows[0], {
    name: "Anna", average: "150,50", first9: "150,50", darts: 6, highestVisit: 180,
    c100: 2, c140: 1, c180: 1, legsWon: 0, highestFinish: "–", checkout: "–",
  });
  assert.equal(rows[1].average, "–");
  assert.deepEqual(statsBlock(null), []);
});

test("Checkout-Quote wird als Prozent angezeigt", () => {
  const rows = statsBlock({ ...stats, match: { Anna: metrics({ checkout_rate: 0.25, highest_finish: 40 }) }, players: ["Anna"] });
  assert.equal(rows[0].checkout, "25 %");
  assert.equal(rows[0].highestFinish, 40);
});

test("viewModel liefert Average je Spieler und Statistikzeilen nur mit Statistik", async () => {
  const { viewModel } = await import("../../src/localdarts/server/static/logic.js");
  const state = {
    match_id: "m1", status: "BEENDET", revision: 3, current_player: "Anna", current_visit_id: "v1",
    scores: { Anna: 0, Ben: 120 }, legs: { Anna: 1, Ben: 0 }, sets: { Anna: 1, Ben: 0 }, darts: [], warnings: [],
  };
  const withStats = viewModel(state, null, null, { stats });
  assert.equal(withStats.players[0].average, "Ø 150,50");
  assert.equal(withStats.players[1].average, "Ø –");
  assert.equal(withStats.statsRows.length, 2);
  const without = viewModel(state, null, null, {});
  assert.equal("average" in without.players[0], false);
  assert.deepEqual(without.statsRows, []);
});
