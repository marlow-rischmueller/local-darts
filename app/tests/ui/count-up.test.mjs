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

test("Nach Spielende mit leerer Schlussaufnahme bleibt die letzte Aufnahme mit Darts korrigierbar", () => {
  const darts = [
    { dart_id: "d1", visit_id: "v0008", slot: 1, segment: "S20", removed: false },
    { dart_id: "d2", visit_id: "v0008", slot: 2, segment: "S5", removed: false },
  ];
  const vm = viewModel({ ...state, status: "BEENDET", winner: "A", current_visit_id: "v0009", darts });
  assert.deepEqual(vm.visit.slots.map((slot) => slot.dartId), ["d1", "d2", null]);
  const running = viewModel({ ...state, current_visit_id: "v0009", darts });
  assert.deepEqual(running.visit.slots.map((slot) => slot.dartId), [null, null, null]);
});
