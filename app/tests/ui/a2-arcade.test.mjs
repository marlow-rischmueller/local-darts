import test from "node:test";
import assert from "node:assert/strict";
import { arcadeBoardMarkup } from "../../src/localdarts/server/static/modes/index.js";
import { dartFeedback, resultCorrection } from "../../src/localdarts/server/static/neu/arcade.js";
import { fieldCenter, fieldFromSegment, moveField, segmentOf } from "../../src/localdarts/server/static/neu/fieldnav.js";

test("Ergebniskorrektur setzt eine aktive Serversitzung voraus", () => {
  const state = {
    status: "BEENDET", match_id: "schatz",
    presentation: { can_correct_finished: true, split_single_rings: true },
    darts: [{ visit_id: "v0001", player: "Anna" }],
  };
  assert.equal(resultCorrection({ ...state, session_active: false }), "");
  assert.match(resultCorrection({ ...state, session_active: true }), /Darts korrigieren/);
});

test("Schatzhinweise bleiben ihrem Dart zugeordnet und erscheinen als Klartext", () => {
  const slots = [
    { index: 0, effect: "Heiß · falscher Ring" },
    { index: 1, effect: "Kalt · richtiger Ring" },
    { index: 2, effect: "Entwertet", voided: true },
  ];
  assert.match(dartFeedback(slots), /Dart 1<\/span> Heiß · falscher Ring.*Dart 2<\/span> Kalt · richtiger Ring/s);
  assert.doesNotMatch(dartFeedback(slots), /Entwertet/);
  assert.equal(dartFeedback([]), "");
});

test("Angreifer liegen auf Board-Koordinaten und zeigen ihre Stufe als Zahl", () => {
  const markup = arcadeBoardMarkup({ type: "space-defense", attackers: [
    { segment: 20, stage: 4, ring: "Inneres Single", x: 0, y: 58 },
  ] });
  assert.match(markup, /data-arcade-object="attacker"/);
  assert.match(markup, /transform="translate\(0 -58\)"/);
  assert.match(markup, /<title>Segment 20 · Inneres Single · Stufe 4<\/title>/);
  assert.match(markup, /<text[^>]+>4<\/text>/);
  assert.equal(arcadeBoardMarkup({ type: "space-defense", attackers: [] }), "");
});

test("Die Pfeiltasten wählen innere und äußere Singles getrennt", () => {
  const outer = fieldFromSegment("S20", 20, { splitSingles: true, position: null });
  const triple = moveField(outer, "ArrowDown", true);
  const inner = moveField(triple, "ArrowDown", true);
  assert.equal(segmentOf(triple), "T20");
  assert.equal(segmentOf(inner), "S20");
  assert.ok(Math.hypot(...fieldCenter(inner)) < 99.4);
  assert.ok(Math.hypot(...fieldCenter(outer)) > 107.4);
  assert.deepEqual(fieldFromSegment("S20", 20, { splitSingles: true, position: fieldCenter(inner) }), inner);
});
