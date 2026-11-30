import test from "node:test";
import assert from "node:assert/strict";
import { rulesHelp, viewModel } from "../../src/localdarts/server/static/logic.js";

const state = {
  rules_version: "count-up-v1", round_number: 2, rounds: 8, status: "LAEUFT",
  current_player: "A", current_visit_id: "v0003", visit_start_score: 60,
  scores: { A: 110, B: 25 }, checkout_hint: ["D20"],
};

test("Count Up zeigt steigende Aufnahme und Runde ohne Checkout-Hinweis", () => {
  const vm = viewModel(state);
  assert.equal(vm.visit.sum, 50);
  assert.equal(vm.players[0].rest, 110);
  assert.equal(vm.checkout, null);
  assert.equal(vm.roundLabel, "Runde 2 von 8");
  assert.equal(vm.scoreLabel, "Summe");
});

test("Ein beendeter Gleichstand hat einen eigenen Status", () => {
  const vm = viewModel({ ...state, status: "BEENDET", winner: null });
  assert.equal(vm.banner, "UNENTSCHIEDEN");
  assert.match(vm.turnStatus, /Unentschieden/);
});

test("Die Regelhilfe von Count Up bezieht sich auf Punkte und Rundenzahl", () => {
  const help = rulesHelp({ rules_version: "count-up-v1", rounds: 4 });
  assert.match(help.title, /Count Up/);
  assert.match(JSON.stringify(help), /4 Runden/);
});
