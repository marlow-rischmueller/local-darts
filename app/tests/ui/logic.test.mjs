// PK-07: Tests für logic.js. Die Feldnamen des viewModel stehen in
// docs/schnittstellen/PK-07-ui.md nicht fest; sie sind hier als Vorschlag festgelegt:
//   vm.players[i] = {name, rest, legs, sets, active}
//   vm.visit = {slots: [{segment, uncertain, corrected, empty}] (genau 3), sum}
//   vm.banner = Code oder null; vm.warnings, vm.armed, vm.board
import test from "node:test";
import assert from "node:assert/strict";
import * as logic from "../../src/localdarts/server/static/logic.js";
import { liveHarness } from "./live-harness.mjs";
import { buildGameView, compactPlayers } from "../../src/localdarts/server/static/neu/gameview.js";

const { viewModel, segmentFromInput, newCommand, nextPollDelay } = logic;

function dart(slot, segment, extra = {}) {
  return {
    dart_id: `d${slot}`, slot, visit_id: "v1", player: "Anna", raw_segment: segment,
    segment, source: "MANUELL", position: null, uncertain: false, corrected: false,
    score_after: 0, bust: false, checkout: false, ...extra,
  };
}

function state(over = {}) {
  return {
    match_id: "m1", status: "LAEUFT", revision: 3, rules_version: "x01-v1",
    mode: "AUTOMATIK_FREI", board: "LEER_VERIFIZIERT", armed: true,
    current_player: "Anna", current_visit_id: "v1", phase: "OFFEN",
    visit_start_score: 501, in_open: true, darts: [],
    scores: { Anna: 501, Ben: 501, Cleo: 501 }, legs: { Anna: 0, Ben: 0, Cleo: 0 },
    sets: { Anna: 0, Ben: 0, Cleo: 0 }, leg_number: 1, set_number: 1, winner: null,
    provisional_checkout: false, provisional_bust: false, warnings: [], ...over,
  };
}

test("aktiver Spieler und Spielerwerte", () => {
  const vm = viewModel(state({ scores: { Anna: 441, Ben: 501, Cleo: 320 }, legs: { Anna: 1, Ben: 0, Cleo: 2 } }));
  assert.deepEqual(vm.players.map((p) => p.name), ["Anna", "Ben", "Cleo"]);
  assert.deepEqual(vm.players.map((p) => p.active), [true, false, false]);
  assert.equal(vm.players[0].rest, 441);
  assert.equal(vm.players[2].rest, 320);
  assert.equal(vm.players[2].legs, 2);
  assert.equal(vm.players[0].sets, 0);
});

test("Numerische Gastnamen folgen in beiden Kompaktansichten der Wurfreihenfolge", () => {
  const player_order = ["5", "4", "3", "2", "1"];
  const game = state({ current_player: "5", player_order, scores: Object.fromEntries(player_order.map((name) => [name, 501])) });
  assert.deepEqual(viewModel(game).players.map((p) => p.name), player_order);
  assert.deepEqual(compactPlayers(buildGameView(game).players).next.map((p) => p.name), ["4", "3"]);
});

test("drei Plätze, auch ohne Darts", () => {
  const vm = viewModel(state());
  assert.equal(vm.visit.slots.length, 3);
  assert.ok(vm.visit.slots.every((s) => s.empty === true));
  assert.equal(vm.visit.sum, 0);
});

test("Dartplätze zeigen nur Darts des aktuellen Besuchs; Summe", () => {
  const vm = viewModel(state({
    darts: [dart(1, "S1", { visit_id: "v0", player: "Ben" }), dart(1, "T20"), dart(2, "S5")],
    scores: { Anna: 436, Ben: 501, Cleo: 501 },
  }));
  assert.equal(vm.visit.slots[0].segment, "T20");
  assert.equal(vm.visit.slots[1].segment, "S5");
  assert.equal(vm.visit.slots[2].empty, true);
  assert.equal(vm.visit.sum, 65);
});

test("nach leerer Schlussaufnahme zählt die Moduswertung der sichtbaren Darts", () => {
  const vm = viewModel(state({
    rules_version: "segment-training-v1", status: "BEENDET", current_visit_id: "v2",
    presentation: { visit_points: 0 },
    darts: [dart(1, "T7", { effect: 3 }), dart(2, "T20", { effect: 0 })],
  }));
  assert.equal(vm.visit.slots[0].segment, "T7");
  assert.equal(vm.visit.sum, 3);
});

test("die Aufnahme eines ausgeschiedenen Spielers zeigt die Weitergabe an", () => {
  const vm = viewModel(state({
    rules_version: "bobs-27-v1", mode: "MANUELL",
    presentation: { turn_instruction: "Ausgeschieden. Mit „Nächster Spieler“ weitergeben." },
  }));
  assert.equal(vm.turnInstruction, "Ausgeschieden. Mit „Nächster Spieler“ weitergeben.");
});

test("Nach Entfernen eines Bot-Darts bleiben alle aktiven Bot-Darts sichtbar", () => {
  const darts = [
    dart(0, "S1", { dart_id: "d1", source: "BOT", removed: true }),
    dart(1, "T20", { dart_id: "d2", source: "BOT" }),
    dart(2, "S5", { dart_id: "d3", source: "BOT" }),
    dart(3, "T20", { dart_id: "d4", source: "BOT" }),
  ];
  const vm = viewModel(state({ darts, bot_levels: { Anna: 80 } }));
  assert.deepEqual(vm.visit.slots.map((slot) => slot.dartId), ["d2", "d3", "d4"]);
  assert.deepEqual(vm.visit.removed.map((entry) => entry.dart_id), ["d1"]);
});

test("unsicherer und korrigierter Dart sind markiert", () => {
  const vm = viewModel(state({
    darts: [dart(1, "S20", { uncertain: true }), dart(2, "D10", { corrected: true, raw_segment: "S10" })],
  }));
  assert.equal(vm.visit.slots[0].uncertain, true);
  assert.equal(vm.visit.slots[0].corrected, false);
  assert.equal(vm.visit.slots[1].corrected, true);
  assert.equal(vm.visit.slots[1].uncertain, false);
  assert.equal(vm.visit.slots[1].segment, "D10");
});

test("vorläufiger Checkout ist kein Sieg", () => {
  const vm = viewModel(state({
    darts: [dart(1, "D20", { checkout: true })], provisional_checkout: true,
    phase: "VORLAEUFIG_GESPERRT", scores: { Anna: 0, Ben: 501, Cleo: 501 },
  }));
  assert.equal(vm.banner, "CHECKOUT_VORLAEUFIG");
  assert.notEqual(vm.banner, "SIEGER");
});

test("Bust", () => {
  const vm = viewModel(state({
    darts: [dart(1, "T20", { bust: true })], provisional_bust: true, phase: "VORLAEUFIG_GESPERRT",
  }));
  assert.equal(vm.banner, "BUST_VORLAEUFIG");
});

test("Sieger", () => {
  const vm = viewModel(state({ status: "BEENDET", winner: "Ben", scores: { Anna: 40, Ben: 0, Cleo: 90 } }));
  assert.equal(vm.banner, "SIEGER");
  assert.ok(JSON.stringify(vm).includes("Ben"));
});

test("historischer Konflikt", () => {
  const vm = viewModel(state({ status: "HISTORISCH_KONFLIKT", warnings: ["historischer_konflikt"] }));
  assert.equal(vm.banner, "HISTORISCHER_KONFLIKT");
  assert.ok(vm.warnings.includes("historischer_konflikt"));
});

test("Pause", () => {
  const vm = viewModel(state({ mode: "PAUSE", armed: false }));
  assert.equal(vm.banner, "PAUSE");
  assert.equal(vm.armed, false);
});

test("Recovery", () => {
  const vm = viewModel(state({ mode: "RECOVERY_PRUEFUNG", armed: false }));
  assert.equal(vm.banner, "RECOVERY");
});

test("ohne besonderen Zustand kein Banner; armed und Board übernommen", () => {
  const vm = viewModel(state({ board: "BELEGT_VERIFIZIERT", armed: true }));
  assert.equal(vm.banner, null);
  assert.equal(vm.armed, true);
  assert.equal(vm.board, "BELEGT_VERIFIZIERT");
});

test("Warnungen werden durchgereicht", () => {
  assert.deepEqual(viewModel(state({ warnings: ["darts_entwertet"] })).warnings, ["darts_entwertet"]);
});

test("leerer Zustand (null/undefined/{}) wirft nicht", () => {
  for (const s of [null, undefined, {}]) {
    const vm = viewModel(s);
    assert.deepEqual(vm.players, []);
    assert.equal(vm.banner, null);
    assert.equal(vm.visit.slots.length, 3);
  }
});

test("viewModel verändert den Eingabezustand nicht", () => {
  const s = state({ darts: [dart(1, "T20")] });
  const copy = JSON.stringify(s);
  viewModel(s);
  assert.equal(JSON.stringify(s), copy);
});

test("segmentFromInput positiv", () => {
  assert.equal(segmentFromInput(3, 20), "T20");
  assert.equal(segmentFromInput(2, 20), "D20");
  assert.equal(segmentFromInput(1, 20), "S20");
  assert.equal(segmentFromInput(1, 25), "S25");
  assert.equal(segmentFromInput(2, 25), "D25");
  assert.equal(segmentFromInput(1, 1), "S1");
});

test("segmentFromInput negativ", () => {
  for (const [m, n] of [[3, 25], [2, 0], [1, 0], [1, 21], [0, 5], [4, 5], [1, -1], [1, 1.5], [1, "x"]]) {
    assert.throws(() => segmentFromInput(m, n), undefined, `${m}/${n}`);
  }
});

test("newCommand nutzt die UUID-Funktion und base_revision", () => {
  let calls = 0;
  const uuid = () => `id-${++calls}`;
  const c = newCommand("correct_dart", { dart_id: "d1", segment: "T20", base_revision: 7 }, uuid);
  assert.equal(c.type, "correct_dart");
  assert.equal(c.command_id, "id-1");
  assert.equal(c.base_revision, 7);
  assert.equal(c.dart_id, "d1");
  assert.equal(c.segment, "T20");
  assert.equal(calls, 1);
  const d = newCommand("manual_next", { visit_id: "v1" }, uuid);
  assert.equal(d.command_id, "id-2");
});

test("nextPollDelay steigt und ist begrenzt", () => {
  const delays = Array.from({ length: 40 }, (_, i) => nextPollDelay(i));
  assert.ok(delays.every((d) => Number.isFinite(d) && d > 0));
  for (let i = 1; i < delays.length; i++) assert.ok(delays[i] >= delays[i - 1], `i=${i}`);
  assert.ok(delays[5] > delays[0]);
  assert.ok(delays[39] <= 60000);
  assert.equal(delays[39], delays[38]);
  assert.ok(nextPollDelay(1000) <= 60000);
});

// PK-08c: echte Nachrichtenverarbeitung und sichtbare Ausgabe der app.js.
// Texte/DOM-IDs sind frei; der konkrete Worker-Grund muss erkennbar bleiben.
const liveStatus = (over = {}) => ({
  enabled: true, running: true, ready: true, reason: "Testworker bereit",
  cameras: {}, calibration: "test", attached_match: "m1", counters: {},
  run: 1, automation: "aktiv", notice: null, ...over,
});

test("Cricket zeigt entwertete Darts mit 0 Marks und dem Hinweis nicht gewertet", async () => {
  const ui = await liveHarness(state({
    rules_version: "cricket-standard-v1",
    presentation: { dart_unit: "Marks" },
    darts: [dart(1, "T20", { effect: "0 Marks · 0 Punkte", voided: true })],
  }), liveStatus());
  assert.match(ui.nodes.get("slots").textContent, /0 Marks, nicht gewertet/);
});

for (const [mode, presentation] of [
  ["count-up-v1", {}],
  ["fruit-samurai-v1", { arcade: { type: "fruit-samurai", fruit: "watermelon", rest: [], pieces: [] } }],
]) {
  test(`${mode}: Nach leerer Schlussaufnahme lässt sich der letzte Dart korrigieren`, async () => {
    const ui = await liveHarness(state({
      rules_version: mode, status: "BEENDET", current_visit_id: "v2", phase: "FINAL",
      presentation: { ...presentation, visit_points: 0, can_correct_finished: true },
      darts: [dart(1, "T19", { dart_id: "older", visit_id: "v0" }), dart(1, "T20")],
    }), liveStatus());
    assert.match(ui.nodes.get("slots").textContent, /T20/);
    assert.doesNotMatch(ui.nodes.get("slots").textContent, /T19/);
    await ui.clickSlot(0);
    await ui.clickNumber();
    const post = ui.requests.find((r) => r.init.method === "POST");
    assert.ok(post, "Korrektur der letzten sichtbaren Aufnahme muss gesendet werden");
    const correction = JSON.parse(post.init.body);
    assert.equal(correction.type, "correct_dart");
    assert.equal(correction.dart_id, "d1");
    assert.equal(correction.base_revision, 3);
  });
}

test("Live-Status ist beim Verbinden auch ohne späteren Statuswechsel sichtbar", async () => {
  const ui = await liveHarness(state(), liveStatus({ ready: false, reason: "Kalibrierung Test fehlt" }),
    { initialLive: true });
  assert.deepEqual(ui.failures, []);
  await ui.click("turn-details-toggle");
  assert.match(ui.text(), /Kalibrierung Test fehlt/);
});

test("live-Nachricht zeigt Worker-Ausfall und lässt manuelle Eingabe nutzbar", async () => {
  const ui = await liveHarness(state(), liveStatus());
  await ui.message({ type: "live", live: liveStatus({
    running: false, ready: false, reason: "Worker Testabsturz", notice: "worker_ausfall",
  }) });
  assert.equal(ui.nodes.get("numbers").children[0].disabled, false);
  await ui.clickNumber();
  const request = ui.requests.find((r) => r.init.method === "POST");
  assert.ok(request, "manueller Dart muss gesendet werden");
  const body = JSON.parse(request.init.body);
  assert.equal(body.type, "record_dart");
  assert.equal(body.source, "MANUELL");
  await ui.click("turn-details-toggle");
  assert.match(ui.text(), /Worker Testabsturz/);
});

test("dart_verworfen ist sichtbar und verlangt manuelles Nachtragen", async () => {
  const ui = await liveHarness(state(), liveStatus());
  const rest = ui.nodes.get("players").textContent;
  await ui.message({ type: "live", live: liveStatus({ notice: "dart_verworfen" }) });
  assert.equal(ui.nodes.get("players").textContent, rest, "Live-Hinweis verändert keinen Spielstand");
  assert.match(ui.text(), /verworfen/i);
  assert.match(ui.text(), /manuell|nachtragen/i);
});

test("Live-Wiederkehr aktualisiert den sichtbaren Status ohne state-Nachricht", async () => {
  const ui = await liveHarness(state(), liveStatus());
  await ui.click("turn-details-toggle");
  await ui.message({ type: "live", live: liveStatus({ ready: false, reason: "Kamera Testausfall" }) });
  assert.match(ui.text(), /Kamera Testausfall/);
  await ui.message({ type: "live", live: liveStatus({ reason: "Kamera Testwiederkehr" }) });
  assert.match(ui.text(), /Kamera Testwiederkehr/);
  assert.doesNotMatch(ui.text(), /Kamera Testausfall/);
});

test("Neuverbindung ohne live-Nachricht verwirft den veralteten Live-Status", async () => {
  const ui = await liveHarness(state(), liveStatus({ reason: "Veralteter Testgrund bereit" }),
    { initialLive: true });
  await ui.click("turn-details-toggle");
  assert.match(ui.text(), /Veralteter Testgrund bereit/);
  await ui.reconnect();
  assert.doesNotMatch(ui.text(), /Veralteter Testgrund bereit/);
});

test("Neuverbindung zeigt den neu gesendeten Live-Status", async () => {
  const ui = await liveHarness(state(), liveStatus({ reason: "Alter Testgrund" }), { initialLive: true });
  await ui.click("turn-details-toggle");
  await ui.reconnect();
  await ui.message({ type: "live", live: liveStatus({ ready: false, reason: "Neuer Testgrund" }) });
  assert.match(ui.text(), /Neuer Testgrund/);
});

// PK-18c: Checkout-Vorschlag aus dem Anzeigezustand
test("viewModel: Checkout-Vorschlag mit Bull-Beschriftung", () => {
  const vm = viewModel(state({ checkout_hint: ["T20", "T20", "D25"] }));
  assert.deepEqual(vm.checkout.segments, ["T20", "T20", "D25"]);
  assert.equal(vm.checkout.text, "T20 T20 Bull");
  assert.equal(viewModel(state({ checkout_hint: ["D20"] })).checkout.text, "D20");
  assert.equal(viewModel(state({ checkout_hint: ["S25", "D8"] })).checkout.text, "25 D8");
});

test("viewModel: kein Checkout ohne gültigen Vorschlag, bei Bust, Checkout oder Spielende", () => {
  assert.equal(viewModel(state()).checkout, null);
  assert.equal(viewModel(state({ checkout_hint: null })).checkout, null);
  assert.equal(viewModel(state({ checkout_hint: [] })).checkout, null);
  assert.equal(viewModel(state({ checkout_hint: ["X9"] })).checkout, null);
  assert.equal(viewModel(state({ checkout_hint: ["D1", "D1", "D1", "D1"] })).checkout, null);
  assert.equal(viewModel(state({ checkout_hint: ["D20"], provisional_bust: true })).checkout, null);
  assert.equal(viewModel(state({ checkout_hint: ["D20"], provisional_checkout: true })).checkout, null);
  assert.equal(viewModel(state({ checkout_hint: ["D20"], status: "BEENDET", winner: "Anna" })).checkout, null);
});
