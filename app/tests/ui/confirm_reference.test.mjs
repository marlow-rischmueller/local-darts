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

const snapshotURL = "/api/live/snapshot";
const snapshot = {
  available: true,
  cameras: {
    S15: { status: "FRISCH", at: 1_800_000_000, jpeg: "/9j/2Q==", reason: null },
    S16: { status: "FRISCH", at: 1_800_000_000, jpeg: "/9j/2Q==", reason: null },
    S20: { status: "AUSGEFALLEN", at: null, jpeg: null, reason: "Kamera ausgefallen" },
  },
};
const response = (data) => ({ status: 200, json: async () => data });
const snapshots = (ui) => ui.requests.filter(({ url }) => url === snapshotURL);

test("preview polls only during the confirmation hint and displays a reason in place of a missing image", async () => {
  const ui = await liveHarness(state, live, { snapshotResponse: async () => response(snapshot) });
  const preview = ui.nodes.get("reference-snapshot");
  assert.equal(snapshots(ui).length, 0);
  assert.equal(preview?.hidden, true);
  await ui.message({ type: "live", live });
  assert.equal(snapshots(ui).length, 1);
  assert.equal(preview.hidden, false);
  assert.equal(preview.querySelectorAll("figure").length, 3);
  assert.equal(preview.querySelectorAll("img").length, 2);
  assert.equal(preview.querySelectorAll("time").length, 2);
  assert.match(preview.textContent, /S20.*Kamera ausgefallen/);
  await ui.advanceTime(2000);
  assert.equal(snapshots(ui).length, 2);
  await ui.message({ type: "live", live: { ...live, board_evidence: "leerbild_neu" } });
  assert.equal(preview.hidden, true);
  assert.equal(preview.children.length, 0);
  await ui.advanceTime(6000);
  assert.equal(snapshots(ui).length, 2);
});

test("checking and failed recapture keep the preview until successful, including retries after unavailable", async () => {
  let calls = 0;
  const ui = await liveHarness(state, live, { initialLive: true, snapshotResponse: async () =>
    response(++calls === 1 ? { available: false, reason: "Keine Antwort der Kameras" } : snapshot) });
  const preview = ui.nodes.get("reference-snapshot");
  assert.match(preview?.textContent || "", /Keine Antwort der Kameras/);
  const update = (state, message) => ui.message({ type: "live", live: { ...live, board_evidence: null,
    reference_recapture: { request_id: "leerbild", state, message } } });
  await update("checking", "Objektprüfung läuft");
  await ui.advanceTime(2000);
  assert.equal(preview.querySelectorAll("img").length, 2);
  await update("failed", "Leerbild abgelehnt");
  await ui.advanceTime(2000);
  assert.equal(snapshots(ui).length, 3);
  await update("succeeded", "Leerbild übernommen");
  assert.equal(preview.hidden, true);
  await ui.advanceTime(6000);
  assert.equal(snapshots(ui).length, 3);
});

test("a snapshot client error stops retries while the preview stays visible", async () => {
  const ui = await liveHarness(state, live, { initialLive: true,
    snapshotResponse: async () => ({ status: 403, json: async () => ({}) }) });
  assert.match(ui.nodes.get("reference-snapshot").textContent, /nicht verfügbar/);
  await ui.advanceTime(30000);
  assert.equal(snapshots(ui).length, 1);
});

for (const [kind, failure] of [
  ["server", async () => ({ status: 503, json: async () => ({}) })],
  ["network", async () => { throw new TypeError("fetch failed"); }],
]) {
  test(`snapshot ${kind} failures back off to 10 seconds and a 200 resets the interval`, async () => {
    let calls = 0;
    const ui = await liveHarness(state, live, { initialLive: true,
      snapshotResponse: async () => ++calls <= 4 ? failure() : response({ available: false }) });
    assert.equal(snapshots(ui).length, 1);
    for (const [index, delay] of [4000, 8000, 10000, 10000, 2000].entries()) {
      await ui.advanceTime(delay - 1);
      assert.equal(snapshots(ui).length, index + 1);
      await ui.advanceTime(1);
      assert.equal(snapshots(ui).length, index + 2);
    }
  });
}

test("a late preview reply from the previous worker context is discarded", async () => {
  const pending = [];
  const ui = await liveHarness(state, live, { initialLive: true,
    snapshotResponse: () => new Promise((resolve) => pending.push(resolve)) });
  assert.equal(pending.length, 1);
  await ui.message({ type: "live", live: { ...live, reference_context_id: "worker-b" } });
  pending[0](response(snapshot));
  await ui.advanceTime(0);
  const preview = ui.nodes.get("reference-snapshot");
  assert.equal(preview.querySelectorAll("img").length, 0);
  assert.equal(pending.length, 2);
  pending[1](response(snapshot));
  await ui.advanceTime(0);
  assert.equal(preview.querySelectorAll("img").length, 2);
});

test("a new local recapture takes precedence over the previous server result", async () => {
  const previous = { ...live, board_evidence: "leerbild_neu",
    reference_recapture: { request_id: "vorher", state: "succeeded", message: "Leerbild übernommen" } };
  let rejectRecapture;
  const ui = await liveHarness(state, previous, { initialLive: true,
    postResponse: () => new Promise((resolve) => { rejectRecapture = resolve; }),
    snapshotResponse: async () => response(snapshot) });
  assert.equal(snapshots(ui).length, 0);
  await ui.click("reference-recapture");
  await ui.click("reference-yes");
  assert.equal(snapshots(ui).length, 1);
  rejectRecapture({ status: 409, json: async () => ({ detail: "Leerbildaufnahme abgelehnt" }) });
  await ui.advanceTime(2000);
  assert.equal(snapshots(ui).length, 2);
  const notice = ui.nodes.get("reference-status");
  const button = ui.nodes.get("reference-recapture");
  assert.equal(notice.textContent, "Leerbildaufnahme abgelehnt");
  assert.equal(button.disabled, false);
  await ui.message({ type: "live", live: { ...previous, reference_recapture: {
    request_id: "danach", state: "checking", message: "Anderer Client prüft",
  } } });
  assert.equal(button.disabled, true);
  assert.equal(notice.textContent, "Anderer Client prüft");
  assert.equal(ui.nodes.get("reference-snapshot").hidden, false);
  await ui.message({ type: "live", live: { ...previous,
    reference_recapture: { ...previous.reference_recapture, request_id: "danach" } } });
  assert.equal(button.disabled, false);
  assert.equal(notice.textContent, "Leerbild übernommen");
  assert.equal(ui.nodes.get("reference-snapshot").hidden, true);
  await ui.advanceTime(6000);
  assert.equal(snapshots(ui).length, 2);
});

test("a newer remote result supersedes a notice from an invalidated confirmation dialog", async () => {
  const ui = await liveHarness(state, live, { initialLive: true,
    postResponse: async () => ({ status: 409, json: async () => ({ detail: "Leerbildaufnahme abgelehnt" }) }),
    snapshotResponse: async () => response(snapshot) });
  const button = ui.nodes.get("reference-recapture");
  const notice = ui.nodes.get("reference-status");
  const preview = ui.nodes.get("reference-snapshot");
  await ui.click("reference-recapture");
  await ui.click("reference-yes");
  assert.equal(notice.textContent, "Leerbildaufnahme abgelehnt");
  await ui.click("reference-recapture");
  await ui.message({ type: "state", state: { ...state, revision: state.revision + 1 } });
  await ui.click("reference-yes");
  assert.equal(ui.requests.filter(({ init }) => init.method === "POST").length, 1);
  assert.match(notice.textContent, /Leerbildaufnahme erneut öffnen/);

  const update = (state, message) => ui.message({ type: "live", live: { ...live, board_evidence: null,
    reference_recapture: { request_id: "zweiter-client", request_number: 2, state, message } } });
  await update("checking", "Anderer Client prüft das Leerbild");
  assert.equal(button.disabled, true);
  assert.equal(preview.hidden, false);
  assert.equal(notice.textContent, "Anderer Client prüft das Leerbild");
  await update("succeeded", "Leerbild übernommen");
  assert.equal(button.disabled, false);
  assert.equal(preview.hidden, true);
  assert.equal(notice.textContent, "Leerbild übernommen");
});

test("only recapture messages from the current match and worker context are shown", async () => {
  const ui = await liveHarness(state, live, { initialLive: true });
  const message = "Leerbild abgelehnt";
  const result = { request_id: "own", match_id: "m1", reference_context_id: "worker-a", state: "failed", message };
  const update = (reference_recapture) => ui.message({
    type: "live", live: { ...live, board_evidence: null, reference_recapture },
  });
  const notice = ui.nodes.get("reference-status");
  await update({ ...result, match_id: "m2" });
  assert.equal(notice.hidden, true);
  await update({ ...result, reference_context_id: "worker-b" });
  assert.equal(notice.hidden, true);
  await update(result);
  assert.equal(notice.hidden, false);
  assert.equal(notice.textContent, message);
});

test("a switch on another device clears the local hint and stops polling with a request in flight", async () => {
  let deliverSnapshot;
  let completeRecapture;
  const ui = await liveHarness(state, live, { initialLive: true,
    postResponse: () => new Promise((resolve) => { completeRecapture = resolve; }),
    snapshotResponse: () => new Promise((resolve) => { deliverSnapshot = resolve; }) });
  assert.equal(snapshots(ui).length, 1);
  await ui.click("reference-recapture");
  await ui.click("reference-yes");
  assert.match(ui.nodes.get("reference-status").textContent, /angefordert/);
  await ui.message({ type: "live", live: { enabled: true, running: true, ready: false, standby: false,
    reason: "", cameras: {}, calibration: "" } });
  assert.equal(ui.nodes.get("reference-status").hidden, true);
  assert.doesNotMatch(ui.nodes.get("turn-status").textContent, HINT);
  assert.equal(ui.nodes.get("reference-snapshot").hidden, true);
  deliverSnapshot(response(snapshot));
  completeRecapture(response({ state: "failed", message: "Verspätete Antwort" }));
  await ui.advanceTime(6000);
  assert.equal(snapshots(ui).length, 1);
  assert.equal(ui.nodes.get("reference-snapshot").children.length, 0);
  assert.equal(ui.nodes.get("reference-status").hidden, true);
});
