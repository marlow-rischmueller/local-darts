// PK-18b: reine Logik der komfortablen Trefferkorrektur (Ziehen, Lupe, Pfeiltasten).
// Keine DOM-Abhängigkeit; die Browserprüfung steht in tests/test_correction_browser.py.
import test from "node:test";
import assert from "node:assert/strict";
import {
  ARROW_STEP_MM, ARROW_STEP_LARGE_MM, BOARD_EDGE_MM, LOUPE_SPAN_MM,
  dragThreshold, arrowDelta, clampToBoard, isOutsideBoard, describeSegment, previewFor,
  grabTarget, loupeViewBox, pickLoupeCorner, moveOffset, createCorrection, step,
} from "../../src/localdarts/server/static/correction.js";
import { segmentAt } from "../../src/localdarts/server/static/board.js";

const ORIGIN = [0, 103];  // T20 (Mitte des Triple-Rings der 20)
const run = (state, ...events) => events.reduce((acc, ev) => {
  const out = step(acc.state, ev);
  return { state: out.state, effects: [...acc.effects, out.effect], last: out, handled: out.handled };
}, { state, effects: [] });
const select = (id = "d1", origin = ORIGIN) => ({ type: "select", dartId: id, origin });
const down = (extra = {}) => ({ type: "down", pointerId: 1, pointerType: "mouse", dartId: "d1", origin: ORIGIN,
  client: [100, 100], mm: [0, 103], ...extra });
const move = (client, mm, pointerId = 1) => ({ type: "move", pointerId, client, mm });
const up = (client, mm, pointerId = 1) => ({ type: "up", pointerId, client, mm });
const key = (k, shift = false) => ({ type: "key", key: k, shift });

test("Schwellwert für Klick und Ziehen hängt vom Zeigertyp ab und ist positiv", () => {
  for (const type of ["mouse", "pen", "touch", "unbekannt"]) assert.ok(dragThreshold(type) > 0);
  assert.ok(dragThreshold("touch") > dragThreshold("mouse"), "Finger wackelt stärker als Maus");
});

test("Pfeiltasten: kleine und große Schritte in Boardkoordinaten (y nach oben)", () => {
  assert.ok(ARROW_STEP_MM > 0 && ARROW_STEP_MM <= 1);
  assert.ok(ARROW_STEP_LARGE_MM >= 5 * ARROW_STEP_MM);
  assert.deepEqual(arrowDelta("ArrowUp", false), [0, ARROW_STEP_MM]);
  assert.deepEqual(arrowDelta("ArrowDown", false), [0, -ARROW_STEP_MM]);
  assert.deepEqual(arrowDelta("ArrowLeft", false), [-ARROW_STEP_MM, 0]);
  assert.deepEqual(arrowDelta("ArrowRight", true), [ARROW_STEP_LARGE_MM, 0]);
  assert.equal(arrowDelta("a", false), null);
  assert.equal(arrowDelta("Enter", false), null);
});

test("Begrenzung auf die Boardfläche und Miss-Bereich", () => {
  assert.deepEqual(clampToBoard([10, 20]), [10, 20]);
  const [x, y] = clampToBoard([1000, 0]);
  assert.ok(Math.abs(x - BOARD_EDGE_MM) < 1e-9 && y === 0);
  const [dx, dy] = clampToBoard([-300, 300]);
  assert.ok(Math.hypot(dx, dy) <= BOARD_EDGE_MM + 1e-9);
  assert.ok(dx < 0 && dy > 0, "Richtung bleibt erhalten");
  assert.equal(isOutsideBoard([0, 0]), false);
  assert.equal(isOutsideBoard([0, BOARD_EDGE_MM - 1]), false);
  assert.equal(isOutsideBoard([0, BOARD_EDGE_MM + 1]), true);
  assert.equal(segmentAt(...clampToBoard([500, 500])), "MISS", "Rand liegt im Miss-Bereich");
  assert.deepEqual(clampToBoard([NaN, 3]), [0, 0]);
});

test("Segmentvorschau nutzt segmentAt und liefert deutschen Text", () => {
  assert.deepEqual(previewFor([0, 103]).segment, "T20");
  assert.equal(previewFor([0, 103]).segment, segmentAt(0, 103));
  assert.match(previewFor([0, 103]).text, /Triple 20.*T20/);
  assert.match(previewFor([0, 130]).text, /Single 20/);
  assert.match(previewFor([0, 166]).text, /Double 20/);
  assert.match(previewFor([0, 0]).text, /Bull/);
  assert.equal(previewFor([0, 10]).segment, "S25");
  assert.equal(previewFor([0, 0]).segment, "D25");
  assert.equal(previewFor([0, 200]).segment, "MISS");
  assert.match(describeSegment("MISS"), /Daneben/);
  assert.equal(previewFor([0, BOARD_EDGE_MM + 5]).outside, true);
  assert.equal(previewFor([0, 100]).outside, false);
});

test("Zugriff auf Marker: nächster innerhalb der Toleranz, sonst keiner", () => {
  const markers = [{ dartId: "a", point: [0, 100] }, { dartId: "b", point: [6, 100] }];
  assert.equal(grabTarget(markers, [5, 100], 1), "b");
  assert.equal(grabTarget(markers, [1, 100], 1), "a");
  assert.equal(grabTarget(markers, [60, 100], 1), null, "zu weit entfernt");
  // Kleine Darstellung (wenig Pixel je mm): Toleranz wächst, damit Finger treffen
  assert.equal(grabTarget([{ dartId: "a", point: [0, 100] }], [0, 125], 0.5), "a");
  assert.equal(grabTarget([{ dartId: "a", point: [0, 100] }], [0, 125], 3), null);
  assert.equal(grabTarget([], [0, 0], 1), null);
});

test("Lupe: viewBox zentriert auf die Spitze (SVG-y gespiegelt)", () => {
  assert.equal(loupeViewBox([10, 20]), `${10 - LOUPE_SPAN_MM / 2} ${-20 - LOUPE_SPAN_MM / 2} ${LOUPE_SPAN_MM} ${LOUPE_SPAN_MM}`);
  assert.equal(loupeViewBox([0, 0], 20), "-10 -10 20 20");
});

test("Lupenecke liegt nie unter der Spitze und springt nicht ohne Not", () => {
  assert.equal(pickLoupeCorner("tl", [100, -100]), "tl", "bleibt, solange die Spitze weit weg ist");
  assert.notEqual(pickLoupeCorner("tl", [-200, 200]), "tl", "Spitze in der Lupenecke: wechseln");
  for (const corner of ["tl", "tr", "bl", "br"]) {
    for (const p of [[-200, 200], [200, 200], [-200, -200], [200, -200], [0, 0], [0, 200]]) {
      const next = pickLoupeCorner(corner, p);
      assert.notEqual(next, undefined);
      assert.equal(pickLoupeCorner(next, p), next, "stabil nach der Wahl");
    }
  }
  assert.equal(pickLoupeCorner(undefined, [0, 0]), "tl");
});

test("Verschiebung des Markers in SVG-Koordinaten", () => {
  assert.deepEqual(moveOffset([0, 103], [5, 110]), [5, -7]);
});

test("Klick unter dem Schwellwert löst keine Korrektur aus, sondern wählt nur aus", () => {
  const r = run(createCorrection(), down(), move([102, 101], [1, 102]), up([102, 101], [1, 102]));
  assert.deepEqual(r.effects.map((e) => e.kind), ["none", "none", "select"]);
  assert.equal(r.effects[2].dartId, "d1");
  assert.ok(!r.effects.some((e) => e.kind === "commit" || e.kind === "preview"));
});

test("Ziehen über den Schwellwert: Vorschau, beim Loslassen genau ein Commit", () => {
  const r = run(createCorrection(), down(), move([100, 120], [0, 80]), move([130, 140], [20, 60]),
    up([130, 140], [20, 60]));
  const kinds = r.effects.map((e) => e.kind);
  assert.deepEqual(kinds, ["none", "preview", "preview", "commit"]);
  assert.equal(r.effects[1].segment, segmentAt(0, 80));
  const commit = r.effects[3];
  assert.equal(commit.dartId, "d1");
  assert.deepEqual(commit.position, [20, 60]);
  assert.equal(commit.segment, segmentAt(20, 60));
  assert.equal(kinds.filter((k) => k === "commit").length, 1);
  assert.equal(r.state.mode, "idle");
});

test("Greifversatz: Spitze springt nicht zum Zeiger", () => {
  // Zeiger greift 5 mm neben der Spitze; Spitze folgt mit demselben Versatz
  const r = run(createCorrection(), down({ mm: [5, 103] }), move([100, 120], [5, 80]), up([100, 120], [5, 80]));
  assert.deepEqual(r.effects.at(-1).position, [0, 80]);
});

test("Loslassen außerhalb des Boards bricht ab", () => {
  const out = [0, BOARD_EDGE_MM + 30];
  const r = run(createCorrection(), down(), move([100, 200], out), up([100, 200], out));
  assert.equal(r.effects[1].outside, true);
  assert.equal(r.effects.at(-1).kind, "cancel");
  assert.ok(!r.effects.some((e) => e.kind === "commit"));
});

test("Escape während des Ziehens bricht ab; späteres Loslassen sendet nichts", () => {
  const r = run(createCorrection(), down(), move([100, 140], [0, 60]), key("Escape"),
    move([100, 150], [0, 50]), up([100, 150], [0, 50]));
  assert.deepEqual(r.effects.map((e) => e.kind), ["none", "preview", "cancel", "none", "none"]);
  assert.equal(r.state.mode, "idle");
});

test("pointercancel während des Ziehens bricht ab", () => {
  const r = run(createCorrection(), down(), move([100, 140], [0, 60]), { type: "cancel_pointer", pointerId: 1 });
  assert.equal(r.effects.at(-1).kind, "cancel");
  assert.equal(r.state.mode, "idle");
});

test("fremder Zeiger (Mehrfachberührung) stört das Ziehen nicht", () => {
  const r = run(createCorrection(), down(), move([100, 140], [0, 60]), move([5, 5], [100, 100], 2),
    down({ pointerId: 2, dartId: "d2" }), up([5, 5], [100, 100], 2), up([100, 140], [0, 60]));
  assert.equal(r.effects.filter((e) => e.kind === "commit").length, 1);
  assert.equal(r.effects.at(-1).dartId, "d1");
});

test("Auswahl, Pfeiltasten, Enter: eine Korrektur erst bei Bestätigung", () => {
  const r = run(createCorrection(), select(), key("ArrowLeft"), key("ArrowLeft"), key("ArrowDown", true), key("Enter"));
  const kinds = r.effects.map((e) => e.kind);
  assert.deepEqual(kinds, ["none", "preview", "preview", "preview", "commit"]);
  assert.equal(kinds.filter((k) => k === "commit").length, 1);
  const [x, y] = r.effects[3].position;
  assert.ok(Math.abs(x - (0 - 2 * ARROW_STEP_MM)) < 1e-9);
  assert.ok(Math.abs(y - (103 - ARROW_STEP_LARGE_MM)) < 1e-9);
  assert.equal(r.effects[3].segment, segmentAt(x, y));
  assert.equal(r.effects[4].dartId, "d1");
  assert.deepEqual(r.effects[4].position, [x, y]);
});

test("Pfeiltaste ohne Auswahl oder ohne Position bewegt nichts und gilt als unbehandelt", () => {
  const r = run(createCorrection(), key("ArrowLeft"));
  assert.equal(r.effects[0].kind, "none");
  assert.equal(r.handled, false);
  const r2 = run(createCorrection(), select("d1", null), key("ArrowLeft"));
  assert.equal(r2.effects.at(-1).kind, "none");
  assert.equal(r2.handled, false);
});

test("Pfeiltaste nach Auswahl ist behandelt (Seite scrollt nicht), Enter ohne Verschiebung nicht", () => {
  const r = run(createCorrection(), select(), key("ArrowUp"));
  assert.equal(r.handled, true);
  const idle = run(createCorrection(), select(), key("Enter"));
  assert.equal(idle.effects.at(-1).kind, "none");
  assert.equal(idle.handled, false, "Enter auf einem Knopf bleibt Sache des Knopfs");
});

test("Pfeiltasten bleiben auf der Boardfläche", () => {
  let r = run(createCorrection(), select("d1", [BOARD_EDGE_MM - 1, 0]), key("ArrowRight", true), key("ArrowRight", true));
  const [x, y] = r.effects.at(-1).position;
  assert.ok(Math.hypot(x, y) <= BOARD_EDGE_MM + 1e-9);
  assert.equal(r.effects.at(-1).outside, false);
});

test("Escape bricht Pfeiltasten-Verschiebung ab und behält die Auswahl; zweites Escape hebt sie auf", () => {
  const r = run(createCorrection(), select(), key("ArrowUp"), key("Escape"), key("Escape"));
  assert.deepEqual(r.effects.map((e) => e.kind), ["none", "preview", "cancel", "deselect"]);
  assert.equal(r.state.mode, "idle");
  // nach dem ersten Escape wirkt Enter nicht mehr
  const again = run(createCorrection(), select(), key("ArrowUp"), key("Escape"), key("Enter"));
  assert.equal(again.effects.at(-1).kind, "none");
});

test("Auswahlwechsel oder Abwahl verwirft eine laufende Verschiebung", () => {
  let r = run(createCorrection(), select(), key("ArrowUp"), select("d2", [10, 10]));
  assert.equal(r.effects.at(-1).kind, "cancel");
  r = run(r.state, key("ArrowUp"));
  assert.equal(r.effects.at(-1).dartId, "d2");
  r = run(r.state, { type: "deselect" });
  assert.equal(r.effects.at(-1).kind, "cancel");
  assert.equal(r.state.mode, "idle");
});

test("Greifen eines anderen Darts während der Auswahl; Abbruch behält die alte Auswahl", () => {
  const r = run(createCorrection(), select("d1"), down({ dartId: "d2", origin: [50, 50], mm: [50, 50], client: [10, 10] }),
    move([10, 60], [50, 0]), key("Escape"));
  assert.equal(r.effects.at(-1).kind, "cancel");
  assert.equal(r.state.mode, "selected");
  assert.equal(r.state.selection.dartId, "d1");
});

test("Zustand wird nie mutiert", () => {
  const s0 = createCorrection();
  const frozen = JSON.stringify(s0);
  step(s0, select());
  step(s0, down());
  assert.equal(JSON.stringify(s0), frozen);
});
