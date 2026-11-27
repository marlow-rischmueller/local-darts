// P1.2a: Nach Worker-Start ist die Leer-Referenz unbestätigt (board_evidence "leerbild_bestaetigen").
// Die Anzeige bittet deutlich um Bestätigung über den vorhandenen Knopf, ohne Fehlerbild.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { viewModel } from "../../src/localdarts/server/static/logic.js";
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
  attached_match: "m1", visit_guard: null, board_evidence: "leerbild_bestaetigen", reference_context_id: "worker-a" };
const HINT = /Board leer\? Darts entfernen, Hand weg, dann „Leerbild neu aufnehmen“/;

test("unconfirmed reference asks for confirmation with the existing button and no error look", async () => {
  const ui = await liveHarness(state, live, { initialLive: true });
  const turn = ui.nodes.get("turn-status").textContent;
  assert.match(turn, HINT);
  assert.doesNotMatch(turn, /Board prüfen|ausgefallen|Fehler|verworfen/i);
  const button = ui.nodes.get("reference-recapture");
  assert.equal(button.hidden, false);
  assert.equal(button.disabled, false);
  const html = readFileSync(new URL("../../src/localdarts/server/static/index.html", import.meta.url), "utf8");
  assert.match(html, /id="reference-recapture"[^>]*>Leerbild neu aufnehmen</, "Hinweis nennt den tatsächlichen Knopf");
  assert.match(ui.nodes.get("live-status").textContent, /Live-Erkennung bereit/);
  assert.equal(ui.nodes.get("banner").hidden, true);
  await ui.click("reference-recapture");
  assert.equal(ui.nodes.get("reference-confirm").open, true);
  assert.deepEqual(ui.failures, []);
});

test("hint disappears once the board evidence changes after confirmation", async () => {
  const ui = await liveHarness(state, live, { initialLive: true });
  assert.match(ui.nodes.get("turn-status").textContent, HINT);
  await ui.message({ type: "state", state: { ...state, revision: 4, board: "LEER_VERIFIZIERT", armed: true } });
  await ui.message({ type: "live", live: { ...live, board_evidence: "leerbild_neu" } });
  assert.doesNotMatch(ui.nodes.get("turn-status").textContent, HINT);
});

test("the displayed hint supplies the POST context and a 409 stays in the reference notice", async () => {
  const detail = "Ansicht veraltet – bitte Leerbild erneut bestätigen.";
  const ui = await liveHarness(state, live, { initialLive: true,
    postResponse: async () => ({ status: 409, json: async () => ({ detail }) }) });
  assert.match(ui.nodes.get("turn-status").textContent, HINT);
  await ui.click("reference-recapture");
  await ui.click("reference-yes");
  const post = ui.requests.find(request => request.init.method === "POST");
  assert.equal(JSON.parse(post.init.body).reference_context_id, live.reference_context_id);
  assert.equal(ui.nodes.get("reference-status").textContent, detail);
  assert.equal(ui.nodes.get("reference-status").hidden, false);
  assert.equal(ui.nodes.get("banner").hidden, true);
  assert.equal(ui.nodes.get("notice").hidden, true);
  assert.match(ui.nodes.get("turn-status").textContent, HINT);
  assert.match(ui.nodes.get("live-status").textContent, /Live-Erkennung bereit/);
});

test("a new worker context invalidates an open dialog at the same game revision", async () => {
  const ui = await liveHarness(state, live, { initialLive: true });
  await ui.click("reference-recapture");
  await ui.message({ type: "live", live: { ...live, reference_context_id: "worker-b" } });
  await ui.click("reference-yes");
  assert.equal(ui.requests.filter(request => request.init.method === "POST").length, 0);
  assert.match(ui.nodes.get("reference-status").textContent, /erneut bestätigen/);
  await ui.click("reference-recapture");
  await ui.click("reference-yes");
  const post = ui.requests.find(request => request.init.method === "POST");
  assert.equal(JSON.parse(post.init.body).reference_context_id, "worker-b");
});

test("hint is not offered without an available button or in manual mode", () => {
  const off = viewModel(state, null, live, { canRecaptureEmpty: false }).turnStatus;
  assert.doesNotMatch(off, /Leerbild neu aufnehmen/);
  const manual = viewModel({ ...state, mode: "MANUELL" }, null, live, { canRecaptureEmpty: true }).turnStatus;
  assert.doesNotMatch(manual, HINT);
  const on = viewModel(state, null, live, { canRecaptureEmpty: true }).turnStatus;
  assert.match(on, HINT);
});
