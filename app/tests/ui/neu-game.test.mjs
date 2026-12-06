// U-Neu: Feldwahl per Pfeiltasten und Anzeige-Modell der Spielansicht (rein).
import test from "node:test";
import assert from "node:assert/strict";
import { segmentAt, SEGMENT_ORDER } from "../../src/localdarts/server/static/board.js";
import {
  fieldFromSegment, segmentOf, moveField, fieldCenter, fieldLabel, fieldOutline, nudgePosition,
} from "../../src/localdarts/server/static/neu/fieldnav.js";
import {
  buildGameView, gameStatus, canEnterDarts, canCorrect, currentDarts, isBotTurn, winSummary, compactPlayers,
} from "../../src/localdarts/server/static/neu/gameview.js";

test("Jedes Feld: Mittelpunkt liegt im Feld selbst (Board-Geometrie von board.js)", () => {
  for (const number of SEGMENT_ORDER) {
    for (const ring of ["S", "T", "D"]) {
      const [x, y] = fieldCenter({ ring, number });
      assert.equal(segmentAt(x, y), `${ring}${number}`);
    }
  }
  assert.equal(segmentAt(...fieldCenter({ ring: "DB", number: 20 })), "D25");
  assert.equal(segmentAt(...fieldCenter({ ring: "SB", number: 20 })), "S25");
  assert.equal(segmentAt(...fieldCenter({ ring: "M", number: 20 })), "MISS");
});

test("Segment ↔ Feld rundläuft, Beschriftung ohne S-Präfix", () => {
  for (const s of ["S20", "T19", "D16", "D25", "S25", "MISS"]) assert.equal(segmentOf(fieldFromSegment(s)), s);
  assert.equal(fieldLabel("S5"), "5");
  assert.equal(fieldLabel("D25"), "Bull");
  assert.equal(fieldLabel("S25"), "25");
  assert.equal(fieldLabel("MISS"), "Miss");
  assert.equal(fieldLabel("T20"), "T20");
});

test("Pfeiltasten: ↑ nach außen, ↓ nach innen, ←/→ entlang der Boardreihenfolge", () => {
  const f = fieldFromSegment("S20");
  assert.equal(segmentOf(moveField(f, "ArrowUp")), "T20");
  assert.equal(segmentOf(moveField(moveField(f, "ArrowUp"), "ArrowUp")), "D20");
  assert.equal(segmentOf(moveField(f, "ArrowDown")), "S25");
  assert.equal(segmentOf(moveField(moveField(f, "ArrowDown"), "ArrowDown")), "D25");
  assert.equal(segmentOf(moveField(f, "ArrowRight")), "S1");
  assert.equal(segmentOf(moveField(f, "ArrowLeft")), "S5");
  let m = f;
  for (let i = 0; i < 6; i++) m = moveField(m, "ArrowUp");
  assert.equal(segmentOf(m), "MISS");
  assert.equal(segmentOf(moveField(m, "ArrowRight")), "S1");
  assert.equal(segmentOf(moveField(fieldFromSegment("D25"), "ArrowLeft")), "S5");
});

test("Umriss ist ein geschlossener SVG-Pfad", () => {
  for (const s of ["T20", "S3", "D25", "S25", "MISS"]) assert.match(fieldOutline(fieldFromSegment(s)), /^M .* Z$/);
});

const dart = (slot, segment, over = {}) => ({ dart_id: `d${slot}`, slot, visit_id: "v1", player: "Anna", segment, raw_segment: segment,
  source: "MANUELL", position: null, corrected: false, removed: false, voided: false, ...over });
const state = (over = {}) => ({
  match_id: "m1", rules_version: "x01-v1", status: "LAEUFT", mode: "AUTOMATIK_FREI", phase: "OFFEN", current_player: "Anna",
  current_visit_id: "v1", players: ["Anna", "Ben"], scores: { Anna: 301, Ben: 301 }, legs: { Anna: 1, Ben: 0 }, sets: { Anna: 0, Ben: 0 },
  leg_number: 2, set_number: 1, darts: [], revision: 3, bot_levels: {}, ghost_sources: {}, winner: null, ...over,
});

test("Eingabe/Korrektur nur, wenn erlaubt", () => {
  assert.equal(canEnterDarts(state()), true);
  assert.equal(canEnterDarts(state({ mode: "PAUSE" })), false);
  assert.equal(canEnterDarts(state({ darts: [dart(1, "S1"), dart(2, "S1"), dart(3, "S1")] })), false);
  assert.equal(canEnterDarts(state({ bot_levels: { Anna: 60 } })), false);
  assert.equal(isBotTurn(state({ ghost_sources: { Anna: {} } })), true);
  assert.equal(canCorrect(state({ status: "BEENDET" })), false);
  assert.deepEqual(currentDarts(state({ darts: [dart(2, "S1"), dart(1, "T20"), dart(3, "S5", { removed: true }), dart(1, "S9", { visit_id: "v0" })] }))
    .map((d) => d.segment), ["T20", "S1"]);
});

test("Spielansicht: Dart n von 3, Legs bei Best of, Checkout, Rückgängig", () => {
  const st = state({ scores: { Anna: 100, Ben: 301 }, darts: [dart(1, "T20")], checkout_hint: null });
  const gv = buildGameView(st, { config: { legs_to_win_set: 3, sets_to_win_match: 1 } });
  assert.equal(gv.throwLabel, "Dart 2 von 3");
  assert.equal(gv.best.text, "Best of 5 Legs");
  assert.match(gv.progress, /Leg 2 · Best of 5 Legs/);
  assert.equal(gv.players.find((p) => p.name === "Anna").legs, 1);
  assert.equal(gv.slots[0].label, "T20");
  assert.equal(gv.slots[1].empty, true);
  assert.equal(gv.canUndo, true);
  const single = buildGameView(state(), { config: { legs_to_win_set: 1, sets_to_win_match: 1 } });
  assert.equal(single.best.active, false);
  assert.equal(single.progress.includes("Best of"), false);
});

test("Statuszeile: nur bei Handlungsbedarf, nie Sicherheitskennzeichnung", () => {
  const plain = gameStatus(state(), { turnInstruction: "Dart 1 bitte werfen.", actionFlags: [] }, null);
  assert.equal(plain, null);
  const takeout = gameStatus(state(), { turnInstruction: "Darts ziehen und Board leeren.", actionFlags: [] }, null);
  assert.equal(takeout.action.kind, "next");
  const hint = gameStatus(state(), { turnInstruction: "Referenz prüfen: Board leeren.", actionFlags: [] }, { reference_hint: "x" });
  assert.equal(hint.tone, "warn");
  assert.equal(gameStatus(state({ mode: "PAUSE" }), { turnInstruction: "", actionFlags: [] }, null).action.kind, "resume");
  const sel = gameStatus(state(), { turnInstruction: "", actionFlags: [] }, null, { dartIndex: 1, stage: "adjust", segment: "T20" });
  assert.equal(sel.text, "Dart 2 ändern → T20");
  for (const s of [takeout, hint, sel]) assert.doesNotMatch(`${s.text} ${s.detail}`, /\b(SICHER|UNSICHER|unsicher)\b/);
  const gv = buildGameView(state({ darts: [dart(1, "T20", { uncertain: true })] }), {});
  assert.doesNotMatch(JSON.stringify([gv.status, gv.slots, gv.throwLabel]), /SICHER|unsicher/i);
});

test("Siegbildschirm: Sieger, Checkout aus der Schlussaufnahme, Kennzahlen", () => {
  const st = state({ status: "BEENDET", winner: "Anna", scores: { Anna: 0, Ben: 120 },
    darts: [dart(1, "T20", { visit_id: "v9" }), dart(2, "T7", { visit_id: "v9" }), dart(3, "D20", { visit_id: "v9" }),
      dart(1, "S1", { visit_id: "v8", player: "Ben" })].map((d, i) => ({ ...d, dart_id: `x${i}` })) });
  st.darts = [st.darts[3], ...st.darts.slice(0, 3)];
  const stats = { match: { Anna: { average: 100.33, highest_visit: 180, legs_won: 1, checkout_chances: 2, checkout_rate: 0.5, darts: 9, highest_finish: 121 } } };
  const w = winSummary(st, stats);
  assert.equal(w.winner, "Anna");
  assert.deepEqual(w.checkout, ["T20", "T7", "D20"]);
  assert.equal(w.checkoutPoints, 121);
  assert.equal(w.doubleRate, 0.5);
  assert.deepEqual(w.others, [{ name: "Ben", score: 120 }]);
});

test("F3.11 C: ab 5 Spielern kompakt – aktiver Spieler, nächste zwei, Rest in Wurfreihenfolge", () => {
  const players = (n, at) => Array.from({ length: n }, (_, i) => ({ name: `P${i + 1}`, active: i === at }));
  assert.equal(compactPlayers(players(4, 0)), null);
  const view = compactPlayers(players(12, 10));
  assert.equal(view.active.name, "P11");
  assert.deepEqual(view.next.map((p) => p.name), ["P12", "P1"]);
  assert.deepEqual(view.rest.map((p) => p.name), ["P2", "P3", "P4", "P5", "P6", "P7", "P8", "P9", "P10"]);
  assert.deepEqual(compactPlayers(players(5, 0)).rest.map((p) => p.name), ["P4", "P5"]);
});

test("Pfeiltasten verschieben die Position fein (0,5 mm, Umschalt 5 mm) und bleiben im Board", () => {
  assert.deepEqual(nudgePosition([0, 100], "ArrowUp"), [0, 100.5]);
  assert.deepEqual(nudgePosition([0, 100], "ArrowLeft"), [-0.5, 100]);
  assert.deepEqual(nudgePosition([10, 100], "ArrowDown", true), [10, 95]);
  assert.equal(nudgePosition([0, 0], "Enter"), null);
  const [x, y] = nudgePosition([224.9, 0], "ArrowRight", true);
  assert.ok(Math.hypot(x, y) <= 225 + 1e-9);
});

test("Statuszeile der Korrektur nennt das Segment unter der Position, nicht eine Feldwahl", () => {
  const s = gameStatus(state(), { turnInstruction: "", actionFlags: [] }, null, { dartIndex: 0, stage: "adjust", segment: "D20" });
  assert.match(s.text, /Dart 1 ändern → D20/);
  assert.match(s.detail, /Enter/);
});
