// Independent acceptance tests: instructions reflect server state and never score darts.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { viewModel } from "../../src/localdarts/server/static/logic.js";
import { liveHarness } from "./live-harness.mjs";

function state(over = {}) {
  return {
    match_id: "m1", revision: 1, status: "LAEUFT", mode: "AUTOMATIK_FREI",
    current_player: "Anna", current_visit_id: "v0001", phase: "OFFEN",
    board: "LEER_VERIFIZIERT", armed: true, darts: [],
    visit_start_score: 501, scores: { Anna: 501, Ben: 501 },
    legs: { Anna: 0, Ben: 0 }, sets: { Anna: 0, Ben: 0 },
    provisional_checkout: false, provisional_bust: false, winner: null,
    visit_phases: { v0001: "OFFEN" }, warnings: [], ...over,
  };
}

function dart(slot, extra = {}) {
  return {
    dart_id: `v0001-d${slot}`, visit_id: "v0001", slot, player: "Anna",
    raw_segment: "S20", segment: "S20", source: "AUTOMATISCH",
    uncertain: false, corrected: false, removed: false, voided: false,
    ...extra,
  };
}

function instruction(s, previous = null) {
  const result = viewModel(s, previous, liveReady).turnStatus;
  assert.equal(typeof result, "string", "viewModel exposes a complete German turnStatus");
  assert.ok(result.trim().length > 0);
  return result;
}

const readyFor = (text, number) => assert.match(text, new RegExp(`bereit.*dart\\s*${number}`, "i"));
const removeDarts = (text) => assert.match(text, /(?:darts|alle).*entfern|entfern.*darts/i);

test("empty verified board names the current visit and Dart 1; unknown board asks for checking", () => {
  const text = instruction(state());
  assert.match(text, /aufnahme\s*1\b/i);
  readyFor(text, 1);
  const unknown = instruction(state({ board: "UNBEKANNT", armed: false }));
  assert.match(unknown, /board.*pr[üu]f|pr[üu]f.*board/i);
  assert.doesNotMatch(unknown, /bereit.*dart\s*1/i);
});

test("one and two uncertain detections ask for checking and the next dart", () => {
  for (const count of [1, 2]) {
    const text = instruction(state({
      board: "BELEGT_VERIFIZIERT", revision: count + 1,
      darts: Array.from({ length: count }, (_, i) => dart(i + 1, { uncertain: i === count - 1 })),
    }));
    assert.match(text, new RegExp(`dart\\s*${count}.*erkannt`, "i"));
    assert.match(text, /unsicher/i);
    assert.match(text, /pr[üu]f/i);
    assert.match(text, new RegExp(`weiter.*dart\\s*${count + 1}|dart\\s*${count + 1}.*weiter`, "i"));
  }
});

test("three darts, Bust and Checkout request takeout and stay provisional", () => {
  const locked = [
    { darts: [dart(1), dart(2), dart(3)] },
    { darts: [dart(1)], provisional_bust: true },
    { darts: [dart(1, { segment: "D20", checkout: true })], provisional_checkout: true,
      scores: { Anna: 0, Ben: 501 } },
  ];
  for (const over of locked) {
    const text = instruction(state({ ...over, phase: "VORLAEUFIG_GESPERRT", board: "BELEGT_VERIFIZIERT" }));
    assert.match(text, /vorl[äa]ufig/i);
    removeDarts(text);
    assert.doesNotMatch(text, /gewonnen|sieger|best[äa]tigt/i);
  }
});

test("partial takeout requests all remaining darts and never confirms the visit", () => {
  const text = instruction(state({ board: "TEILENTNAHME", armed: false,
    phase: "VORLAEUFIG_GESPERRT", darts: [dart(1), dart(2), dart(3)] }));
  assert.match(text, /alle|vollst[äa]ndig/i);
  removeDarts(text);
  assert.doesNotMatch(text, /best[äa]tigt|bereit.*dart\s*1/i);
});

test("removed detections do not occupy the next instructed dart slot", () => {
  const text = instruction(state({ board: "BELEGT_VERIFIZIERT",
    darts: [dart(1), dart(2, { removed: true }), dart(2, { dart_id: "v0001-d3" })] }));
  assert.match(text, /weiter.*dart\s*3|dart\s*3.*weiter/i);
  assert.doesNotMatch(text, /dart\s*4/i);
});

test("only observed empty-board transition confirms the previous visit", () => {
  const before = state({ revision: 4, board: "BELEGT_VERIFIZIERT", phase: "VORLAEUFIG_GESPERRT",
    darts: [dart(1), dart(2), dart(3)] });
  const after = state({ revision: 5, current_visit_id: "v0002", current_player: "Ben",
    darts: before.darts, visit_phases: { v0001: "FINAL", v0002: "OFFEN" } });
  const text = instruction(after, before);
  assert.match(text, /aufnahme\s*1.*best[äa]tigt/i);
  assert.match(text, /aufnahme\s*2\b/i);
  readyFor(text, 1);
  assert.doesNotMatch(instruction(after), /best[äa]tigt/i, "reload has no observed completion");
  const manualNext = instruction({ ...after, board: "UNBEKANNT", armed: false }, before);
  assert.doesNotMatch(manualNext, /best[äa]tigt/i, "manual next does not prove board takeout");
  const alreadyEmpty = { ...before, board: "LEER_VERIFIZIERT",
    darts: before.darts.map((d) => ({ ...d, source: "MANUELL" })) };
  assert.doesNotMatch(instruction({ ...after, armed: false }, alreadyEmpty), /best[äa]tigt/i,
    "manual next from a board that was already empty is not an observed takeout");
});

test("confirmed match end names winner; aborted test clearly ends", () => {
  const won = instruction(state({ status: "BEENDET", winner: "Anna", phase: "FINAL" }));
  assert.match(won, /Anna/);
  assert.match(won, /gewonnen|sieger/i);
  const stopped = instruction(state({ status: "ABGEBROCHEN", armed: false }));
  assert.match(stopped, /test.*beendet|beendet.*test/i);
  assert.doesNotMatch(stopped, /weiterwerfen|bereit.*dart/i);
});

test("actual UI displays accessible turn status and duplicate state keeps completion text stable", async () => {
  const html = readFileSync(new URL("../../src/localdarts/server/static/index.html", import.meta.url), "utf8");
  assert.match(html, /<[^>]*id="turn-status"[^>]*role="status"|<[^>]*role="status"[^>]*id="turn-status"/i);
  const before = state({ revision: 4, phase: "VORLAEUFIG_GESPERRT", board: "BELEGT_VERIFIZIERT",
    darts: [dart(1), dart(2), dart(3)] });
  const ui = await liveHarness(before, { enabled: false }, { initialLive: true });
  assert.deepEqual(ui.failures, []);
  const status = ui.nodes.get("turn-status");
  assert.ok(status && !status.hidden);
  removeDarts(status.textContent);
  const after = state({ revision: 5, current_visit_id: "v0002", current_player: "Ben",
    darts: before.darts, visit_phases: { v0001: "FINAL", v0002: "OFFEN" } });
  await ui.message({ type: "state", state: after });
  const confirmed = status.textContent;
  assert.match(confirmed, /aufnahme\s*1.*best[äa]tigt/i);
  readyFor(confirmed, 1);
  await ui.message({ type: "state", state: structuredClone(after) });
  assert.equal(status.textContent, confirmed, "duplicate LEER state creates no additional completion");
  assert.equal(ui.requests.filter((request) => request.init.method === "POST").length, 0,
    "instructions never submit scoring or next-player commands");
});

const liveReady = { enabled: true, running: true, ready: true, automation: "aktiv", notice: null };

test("live failures mid-visit immediately replace throwing instructions, recovery restores them", async () => {
  const ui = await liveHarness(state({ darts: [dart(1)], board: "BELEGT_VERIFIZIERT" }), liveReady, { initialLive: true });
  const text = () => ui.nodes.get("turn-status").textContent;
  readyFor(text(), 2);
  for (const failure of [
    { automation: "gestoppt" }, { automation: "pausiert" },
    { ready: false }, { ready: false, notice: "worker_fehler" },
    { ready: false, running: false, notice: "worker_ausfall" },
  ]) {
    await ui.message({ type: "live", live: { ...liveReady, ...failure } });
    assert.doesNotMatch(text(), /weiterwerfen|bereit.*dart/i);
    assert.match(text(), /Automatik|Worker|Live-Erkennung/i);
    assert.match(text(), /manuell/i);
    await ui.message({ type: "live", live: liveReady });
    readyFor(text(), 2);
    assert.doesNotMatch(text(), /entfernen/i);
  }
  await ui.reconnect();
  assert.doesNotMatch(text(), /weiterwerfen|bereit.*dart/i, "reconnect must await fresh readiness");
});

test("manual mode does not wait for a nonexistent automation or demand an empty reference", async () => {
  const ui = await liveHarness(state({ armed: false, board: "UNBEKANNT" }), { enabled: false }, { initialLive: true });
  const text = () => ui.nodes.get("turn-status").textContent;
  assert.match(text(), /manuell/i);
  assert.doesNotMatch(text(), /Automatik wartet|Board prüfen|Leerbild|entfernen/i);
  await ui.message({ type: "state", state: state({ revision: 2, armed: false, board: "UNBEKANNT", darts: [dart(1, { source: "MANUELL" })] }) });
  assert.match(text(), /manuell/i);
  assert.doesNotMatch(text(), /Automatik wartet|Leerbild|entfernen/i);
  await ui.message({ type: "live", live: liveReady });
  await ui.message({ type: "state", state: state({ revision: 3, mode: "MANUELL", armed: false, board: "UNBEKANNT" }) });
  assert.match(text(), /Manueller Betrieb/i, "explicit manual game mode also bypasses live automation");
  assert.doesNotMatch(text(), /Automatik wartet|Leerbild|entfernen/i);
});

test("unknown board, partial removal and discarded dart explain complete removal and recovery", async () => {
  const ui = await liveHarness(state(), liveReady, { initialLive: true });
  const text = () => ui.nodes.get("turn-status").textContent;
  for (const board of ["TEILENTNAHME", "UNBEKANNT"]) {
    await ui.message({ type: "state", state: state({ revision: board === "TEILENTNAHME" ? 2 : 3, board, armed: false }) });
    removeDarts(text());
    assert.match(text(), /Board.*prüfen/i);
    assert.match(text(), /Board leer.*Leerbild neu aufnehmen.*Weiter/i);
    assert.doesNotMatch(text(), /weiterwerfen|bereit.*dart/i);
  }
  await ui.message({ type: "state", state: state({ revision: 4, armed: false }) });
  await ui.message({ type: "live", live: { ...liveReady, notice: "dart_verworfen" } });
  removeDarts(text());
  assert.match(text(), /verworfen/i);
  await ui.message({ type: "state", state: state({ revision: 5 }) });
  assert.doesNotMatch(text(), /entfernen/i, "stale notice cannot demand takeout once throwing is allowed");
  readyFor(text(), 1);
});
