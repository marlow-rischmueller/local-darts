// K1 (E-136): unbestätigte Leer-Referenz ist dauerhaft sichtbar (reference_hint), Meldetexte nennen die Ursache.
import test from "node:test";
import assert from "node:assert/strict";
import { viewModel } from "../../src/localdarts/server/static/logic.js";
import { buildGameView } from "../../src/localdarts/server/static/neu/gameview.js";
import { liveHarness } from "./live-harness.mjs";

const state = {
  match_id: "m1", revision: 3, status: "LAEUFT", mode: "AUTOMATIK_FREI",
  current_player: "Anna", current_visit_id: "v0001", phase: "OFFEN",
  board: "UNBEKANNT", armed: false, darts: [],
  visit_start_score: 501, scores: { Anna: 501, Ben: 501 },
  legs: { Anna: 0, Ben: 0 }, sets: { Anna: 0, Ben: 0 },
  provisional_checkout: false, provisional_bust: false, winner: null,
  visit_phases: { v0001: "OFFEN" }, warnings: [],
};
const live = { enabled: true, running: true, ready: true, automation: "aktiv", notice: null,
  attached_match: "m1", visit_guard: null, board_evidence: null, reference_context_id: "worker-a",
  reference: null, reference_hint: null };
const RESTART = "Erkennung neu gestartet – bitte Darts ziehen; bisherige Darts bleiben gezählt.";
const caps = { canRecaptureEmpty: true };

function turn(s, l) {
  const vm = viewModel(s, null, l, caps);
  return { instruction: vm.turnInstruction, detail: vm.turnDetail };
}

test("reference hint is the turn instruction while the reference is unconfirmed", () => {
  const hinted = { ...live, reference: { confirmed: false, cause: "objekt" },
    reference_hint: "Objekt erkannt (Kamera S20) – bitte entfernen." };
  assert.equal(turn(state, hinted).instruction, "Objekt erkannt (Kamera S20) – bitte entfernen.");
  // also wins over the one-shot board evidence of older workers
  assert.equal(turn(state, { ...hinted, board_evidence: "leerbild_bestaetigen" }).instruction,
    "Objekt erkannt (Kamera S20) – bitte entfernen.");
});

test("Neustart mit geschützter Aufnahme zeigt einen Schritt und den Weiter-Knopf", () => {
  const darts = [{ dart_id: "v0001-d1", visit_id: "v0001", removed: false, source: "AUTOMATISCH", uncertain: false }];
  const hinted = { ...live, notice: "dart_verworfen", visit_guard: "Automatik pausiert",
    reference: { confirmed: false, cause: "objekt" }, reference_hint: RESTART };
  for (const notice of ["dart_verworfen", "dart_ignoriert"]) {
    const view = buildGameView({ ...state, darts }, { live: { ...hinted, notice }, canRecaptureEmpty: true });
    assert.equal(view.status.text, "Darts ziehen, dann „Weiter“ tippen.");
    assert.equal(view.status.detail, "");
    assert.deepEqual(view.status.action, { kind: "next", label: "Weiter" });
  }
});

test("Eine andere Live-Ablehnung bleibt auch bei geschützter Aufnahme sichtbar", () => {
  const hinted = { ...live, notice: "abgelehnt", visit_guard: "Automatik pausiert",
    reference: { confirmed: false, cause: "objekt" }, reference_hint: RESTART };
  assert.match(buildGameView(state, { live: hinted }).status.detail, /Spielstand prüfen/);
});

test("stale reference names light change instead of only asking to remove darts", () => {
  const status = turn(state, { ...live, board_evidence: "referenz_veraltet" });
  assert.match(status.instruction, /^Licht oder Bild hat sich geändert – bitte kurz warten\./);
});

test("live details show the reference hint", async () => {
  const h = await liveHarness(state, { ...live, reference: { confirmed: false, cause: "einregeln" },
    reference_hint: "Kameras regeln ein – Leerbild folgt automatisch." }, { initialLive: true });
  assert.match(h.nodes.get("live-status").textContent, /Kameras regeln ein – Leerbild folgt automatisch\./);
  assert.match(h.nodes.get("turn-status").textContent, /Kameras regeln ein/);
});
