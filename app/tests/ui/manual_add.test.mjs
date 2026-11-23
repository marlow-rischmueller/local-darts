// F3.1a: Zustandslogik des manuellen Nachtrags per Board (reine Funktion in logic.js).
import test from "node:test";
import assert from "node:assert/strict";
import { manualAddInfo, manualAddHint } from "../../src/localdarts/server/static/logic.js";

const E = { empty: true, dartId: null };
const D = (n) => ({ empty: false, dartId: `d${n}`, segment: "S20" });

test("nur das erste freie Feld ist wählbar", () => {
  assert.deepEqual(manualAddInfo([E, E, E], true, null).selectable, [true, false, false]);
  assert.deepEqual(manualAddInfo([D(1), E, E], true, null).selectable, [false, true, false]);
  assert.deepEqual(manualAddInfo([D(1), D(2), E], true, null).selectable, [false, false, true]);
  assert.deepEqual(manualAddInfo([D(1), D(2), D(3)], true, null).selectable, [false, false, false]);
});

test("Feld 3 bei leerem Feld 2 nicht wählbar", () => {
  assert.deepEqual(manualAddInfo([D(1), E, E], true, 2).selectable, [false, true, false]);
  assert.equal(manualAddInfo([D(1), E, E], true, 2).selected, null);
});

test("gesperrt: nichts wählbar, keine Auswahl, kein Hinweis", () => {
  const i = manualAddInfo([E, E, E], false, 0);
  assert.deepEqual(i.selectable, [false, false, false]);
  assert.equal(i.selected, null);
  assert.equal(i.hint, null);
});

test("gültige Auswahl liefert Hinweistext mit Dartnummer", () => {
  const i = manualAddInfo([D(1), E, E], true, 1);
  assert.equal(i.selected, 1);
  assert.equal(i.hint, "Dart 2 nachtragen: Feld wählen oder auf das Board klicken");
  assert.equal(manualAddHint(0), "Dart 1 nachtragen: Feld wählen oder auf das Board klicken");
});

test("ohne Auswahl kein Hinweis", () => {
  assert.equal(manualAddInfo([E, E, E], true, null).hint, null);
});
