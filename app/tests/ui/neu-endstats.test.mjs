import test from "node:test";
import assert from "node:assert/strict";
import { secondsText, timingView, heatmapView, heatmapSvg, endStatsMarkup } from "../../src/localdarts/server/static/neu/endstats.js";

test("Zeitformat", () => {
  assert.equal(secondsText(45), "45 s");
  assert.equal(secondsText(725), "12 min 05 s");
  assert.equal(secondsText(3720), "1 h 02 min");
  assert.equal(secondsText(null), null);
  assert.equal(secondsText(-1), null);
});

test("Zeiten: Spieldauer, aktiv, Pause, Legs mit Balkenanteil", () => {
  const t = timingView({ duration_s: 900, paused_s: 120, active_s: 780, legs: [{ leg: 1, set: 1, active_s: 300 }, { leg: 2, set: 1, active_s: 480 }] });
  assert.deepEqual(t.rows.map((r) => r.label), ["Spieldauer", "Aktive Spielzeit", "Pause"]);
  assert.match(t.summary, /15 min 00 s \(davon Pause 2 min 00 s\)/);
  assert.equal(t.legs[1].share, 1);
  assert.equal(t.legs[0].share, 300 / 480);
  assert.equal(t.legs[0].label, "Leg 1");
  assert.equal(timingView(null), null);
  assert.equal(timingView({}), null);
});

test("Sets erscheinen in der Legbeschriftung", () => {
  const t = timingView({ duration_s: 10, paused_s: 0, active_s: 10, legs: [{ leg: 1, set: 1, active_s: 5 }, { leg: 2, set: 2, active_s: 5 }] });
  assert.equal(t.legs[1].label, "Set 2 · Leg 2");
});

test("Heatmap: y wird gespiegelt, ungültige Punkte entfallen, Spieler ohne Eintrag entfallen", () => {
  const stats = { players: ["A", "B", "C"], heatmap: { A: { points: [{ x: 10, y: 20 }, { x: "a", y: 1 }], without_position: 2 }, B: { points: [], without_position: 0 } } };
  const h = heatmapView(stats);
  assert.deepEqual(h.map((x) => x.name), ["A", "B"]);
  assert.deepEqual(h[0].dots, [{ x: 10, y: -20 }]);
  assert.equal(h[0].withoutPosition, 2);
  assert.deepEqual(heatmapView({}), []);
});

test("SVG: Punkte, Achsenbeschriftung in mm und Ringmarken", () => {
  const svg = heatmapSvg(0, { dots: [{ x: 1, y: 2 }, { x: 3, y: 4 }], withoutPosition: 0 });
  assert.equal((svg.match(/class="heat-dot"/g) ?? []).length, 2);
  assert.match(svg, />mm</);
  assert.match(svg, />170</);
  assert.match(svg, /viewBox="-250 -250 500 500"/);
});

test("Statistikblock: Namen werden maskiert; ohne Daten leer", () => {
  const html = endStatsMarkup({ players: ["<b>x</b>"], heatmap: { "<b>x</b>": { points: [{ x: 0, y: 0 }], without_position: 1 } },
    timing: { duration_s: 60, paused_s: 0, active_s: 60, legs: [] } });
  assert.doesNotMatch(html, /<b>x<\/b>/);
  assert.match(html, /1 Dart mit Lage, 1 ohne Lage/);
  assert.match(html, /Treffer-Heatmap/);
  assert.equal(endStatsMarkup({}), "");
});
