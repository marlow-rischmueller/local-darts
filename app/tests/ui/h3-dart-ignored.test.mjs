// HW3/H3: Steckender Dart nach Worker-Neustart wird ignoriert – kein Aufruf zum Nachtragen (Doppelbuchung).
import test from "node:test";
import assert from "node:assert/strict";
import { viewModel } from "../../src/localdarts/server/static/logic.js";
import { buildGameView } from "../../src/localdarts/server/static/neu/gameview.js";
import { liveHarness } from "./live-harness.mjs";

const IGNORED = "Steckender Dart ignoriert – bitte Darts ziehen.";
const state = {
  match_id: "m1", revision: 3, status: "LAEUFT", mode: "AUTOMATIK_FREI",
  current_player: "Anna", current_visit_id: "v0001", phase: "OFFEN",
  board: "LEER_VERIFIZIERT", armed: false,
  darts: [{ dart_id: "v0001-d1", visit_id: "v0001", removed: false, source: "AUTOMATISCH", uncertain: false,
    raw_segment: "S1", effective_segment: "S1", player: "Anna" }],
  visit_start_score: 501, scores: { Anna: 500, Ben: 501 },
  legs: { Anna: 0, Ben: 0 }, sets: { Anna: 0, Ben: 0 },
  provisional_checkout: false, provisional_bust: false, winner: null,
  visit_phases: { v0001: "OFFEN" }, warnings: [],
};
const live = { enabled: true, running: true, ready: true, automation: "aktiv", notice: null, reason: "",
  attached_match: "m1", visit_guard: null, board_evidence: null, reference_context_id: "worker-a",
  reference: null, reference_hint: null, cameras: {}, counters: {}, run: 2 };
const caps = { canRecaptureEmpty: true };

const vm = (s, l) => viewModel(s, null, l, caps);
const text = (model) => [model.turnInstruction, model.turnDetail, ...(model.actionFlags ?? [])].join(" ");

test("dart_ignoriert: Darts ziehen, kein Nachtragen (Aufnahme geschützt nach Neustart)", () => {
  const model = vm(state, { ...live, notice: "dart_ignoriert", visit_guard: "Automatik für diesen Durchgang pausiert" });
  assert.equal(model.turnInstruction, "Board leer? Bitte alle Darts ziehen.");
  assert.match(model.turnDetail, /Steckender Dart ignoriert – bitte Darts ziehen\./);
  assert.ok(model.actionFlags.includes(IGNORED));
  assert.doesNotMatch(text(model), /nachtragen|verworfen/i);
});

test("dart_ignoriert: Warten auf leeres Board, Hinweis auch neben dem Neustart-Hinweis", () => {
  const model = vm({ ...state, darts: [], board: "UNBEKANNT" }, { ...live, notice: "dart_ignoriert" });
  assert.match(model.turnDetail, /Steckender Dart ignoriert/);
  assert.doesNotMatch(text(model), /nachtragen|verworfen/i);
  const hinted = vm(state, { ...live, notice: "dart_ignoriert",
    reference: { confirmed: false, cause: "neustart" }, reference_hint: "Erkennung neu gestartet – bitte Darts ziehen." });
  assert.ok(hinted.turnDetail.endsWith(IGNORED), hinted.turnDetail);
  assert.doesNotMatch(text(hinted), /nachtragen|verworfen/i);
});

test("Gegenprobe: dart_verworfen verlangt weiter manuelles Nachtragen", () => {
  const model = vm(state, { ...live, notice: "dart_verworfen" });
  assert.match(text(model), /Dart verworfen; Wurf manuell nachtragen/);
  assert.ok(model.actionFlags.includes("Dart verworfen · Wurf manuell nachtragen."));
  assert.doesNotMatch(text(model), /Steckender Dart/);
});

test("neue Oberfläche: Statuszeile nennt den ignorierten Dart ohne Nachtragen", () => {
  const view = buildGameView(state, { live: { ...live, notice: "dart_ignoriert" }, canRecaptureEmpty: true });
  const shown = JSON.stringify(view);
  assert.match(shown, /Steckender Dart ignoriert – bitte Darts ziehen\./);
  assert.doesNotMatch(shown, /nachtragen/i);
});

test("alte Oberfläche: Live-Details nennen den ignorierten Dart ohne Nachtragen", async () => {
  const ui = await liveHarness(state, live);
  await ui.message({ type: "live", live: { ...live, notice: "dart_ignoriert" } });
  await ui.click("turn-details-toggle");
  assert.match(ui.text(), /Steckender Dart ignoriert/);
  assert.doesNotMatch(ui.text(), /nachtragen/i);
});
