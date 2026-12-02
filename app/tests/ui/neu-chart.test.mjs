// U-Neu: Diagramm mit Achsentiteln/Einheit, Formen je Reihe, Klartext bei leeren Daten (DESIGN.md).
import test from "node:test";
import assert from "node:assert/strict";
import { lineChart, EMPTY_TEXT } from "../../src/localdarts/server/static/neu/chart.js";

const axis = { x: "Spiel (Datum)", y: "3-Dart-Average (Punkte)" };

test("Leere Daten als Klartext", () => {
  assert.match(lineChart([], axis), new RegExp(EMPTY_TEXT));
  assert.match(lineChart([{ name: "A", points: [{ date: "2026-12-01T10:00:00Z", value: null }] }], axis), /Noch keine Spiele/);
});

test("Achsentitel mit Größe und Einheit, Datumsbeschriftung", () => {
  const svg = lineChart([{ name: "", points: [{ date: "2026-12-01T10:00:00Z", value: 50.25 }, { date: "2026-12-02T10:00:00Z", value: 70 }] }], axis);
  assert.match(svg, /3-Dart-Average \(Punkte\)/);
  assert.match(svg, /Spiel \(Datum\)/);
  assert.match(svg, /01\.12\./);
  assert.match(svg, /<polyline /);
  assert.doesNotMatch(svg, /class="legend"/);
});

test("Mehrere Reihen: unterschiedliche Formen und Legende mit Namen", () => {
  const p = (v) => [{ date: "2026-12-01T10:00:00Z", value: v }, { date: "2026-12-02T10:00:00Z", value: v + 5 }];
  const svg = lineChart([{ name: "Anna", points: p(40) }, { name: "Ben <b>", points: p(60) }], axis);
  assert.match(svg, /class="legend"/);
  assert.match(svg, /<circle /);
  assert.match(svg, /<rect /);
  assert.match(svg, /Ben &lt;b&gt;/);
  assert.doesNotMatch(svg, /<b>/);
});
