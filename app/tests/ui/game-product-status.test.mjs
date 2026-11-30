import assert from "node:assert/strict";
import test from "node:test";
import { viewModel } from "../../src/localdarts/server/static/logic.js";

const state = {
  status: "LAEUFT", mode: "AUTOMATIK_FREI", current_player: "Anna", current_visit_id: "v1",
  phase: "OFFEN", board: "BELEGT_VERIFIZIERT", armed: true,
  darts: [{ visit_id: "v1", slot: 1, segment: "T20", source: "AUTOMATISCH" }],
};
const ready = { enabled: true, ready: true, automation: "aktiv" };

test("Die Spielansage nennt den nächsten Schritt und hält Aufnahmedetails bereit", () => {
  const game = viewModel(state, null, ready);
  assert.equal(game.turnInstruction, "Dart 2 bitte werfen.");
  assert.match(game.turnStatus, /Aufnahme 1.*vorläufig.*SICHER/);
  assert.deepEqual(game.actionFlags, []);
  const removal = viewModel({ ...state, board: "TEILENTNAHME", armed: false }, null, ready);
  assert.equal(removal.turnInstruction, "Board leer? Bitte alle Darts ziehen.");
  assert.deepEqual(removal.actionFlags, []);
  assert.match(viewModel({ ...state, mode: "MANUELL" }, null, ready).turnInstruction, /Dart 2 manuell eingeben/);
});

test("Statuschips verlangen eine Handlung bei echter Sperre oder gespeichertem Hinweis", () => {
  const blocked = viewModel(state, null, { ...ready, ready: false });
  assert.match(blocked.turnInstruction, /manuell eingeben/);
  assert.deepEqual(blocked.actionFlags, ["Automatik gesperrt · Wurf manuell eingeben."]);
  const manual = viewModel({ ...state, mode: "MANUELL", armed: false }, null, ready);
  assert.deepEqual(manual.actionFlags, []);
  const paused = viewModel({ ...state, mode: "PAUSE", armed: false }, null, { ...ready, ready: false });
  assert.equal(paused.turnInstruction, "Spiel pausiert. Zum Weiterspielen „Fortsetzen“ wählen.");
  assert.deepEqual(paused.actionFlags, []);
  const warning = viewModel({ ...state, warnings: ["darts_entwertet"] }, null, ready);
  assert.deepEqual(warning.actionFlags, ["Darts entwertet · Aufnahme prüfen."]);
});
