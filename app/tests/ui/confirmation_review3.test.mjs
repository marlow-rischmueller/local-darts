// PK-19a Runde 3 (Review 2, Befund 3; Invariante I-A): Abgleich Anzeige <-> Server verwirft nie eine Änderung.
import test from "node:test";
import assert from "node:assert/strict";
import { createSync, docIsStale, summaryText } from "../../src/localdarts/server/static/confirmation.js";

test("Befund 3: Spieländerung während eines Schreibvorgangs wird nach dessen Ende nachgeladen", () => {
  const sync = createSync();
  sync.writeStart();
  assert.equal(sync.changed(), false, "während des Schreibens nicht sofort laden");
  assert.equal(sync.owed, true, "aber vorgemerkt");
  assert.equal(sync.writeEnd(true), true, "nach erfolgreichem Schreiben trotzdem nachladen");
});

test("I-A: erfolgreiches Schreiben ohne Spieländerung verlangt kein Nachladen", () => {
  const sync = createSync();
  sync.writeStart();
  assert.equal(sync.writeEnd(true), false);
});

test("I-A: abgelehntes oder unbekanntes Schreibergebnis verlangt immer ein Nachladen", () => {
  const sync = createSync();
  sync.writeStart();
  assert.equal(sync.writeEnd(false), true);
});

test("I-A: eine vom Schreiben überholte Leseantwort wird verworfen und die Schuld bleibt", () => {
  const sync = createSync();
  const ticket = sync.ticket();
  assert.equal(sync.owed, false);
  sync.writeStart();
  assert.equal(sync.accept(ticket), false);
  assert.equal(sync.owed, true);
  assert.equal(sync.writeEnd(true), true);
  const fresh = sync.ticket();
  assert.equal(sync.accept(fresh), true);
  assert.equal(sync.owed, false);
});

test("I-A: Lesen während des Schreibens wird beim Ende überholt (Antwort kam erst danach)", () => {
  const sync = createSync();
  sync.writeStart();
  const ticket = sync.ticket();
  assert.equal(sync.writeEnd(true), false);
  assert.equal(sync.accept(ticket), false, "Antwort nach Schreibende ist veraltet");
  assert.equal(sync.owed, true);
});

test("I-A: Leseschuld nach Netzfehler bleibt bestehen", () => {
  const sync = createSync();
  sync.ticket();
  sync.failed();
  assert.equal(sync.owed, true);
});

test("I-A: nacheinander laufende Schreibvorgänge laden erst nach dem letzten", () => {
  const sync = createSync();
  sync.writeStart();
  sync.writeStart();
  sync.changed();
  assert.equal(sync.writeEnd(true), false);
  assert.equal(sync.busy, true);
  assert.equal(sync.writeEnd(true), true);
  assert.equal(sync.busy, false);
});

test("I-A: Dokument ist veraltet, wenn seine Revision unter der angezeigten liegt oder es ein anderes Spiel ist", () => {
  const doc = { match_id: "m", match: { revision: 5 } };
  assert.equal(docIsStale(doc, "m", 5), false);
  assert.equal(docIsStale(doc, "m", 4), false);
  assert.equal(docIsStale(doc, "m", 6), true);
  assert.equal(docIsStale(doc, "x", 5), true);
  assert.equal(docIsStale(null, "m", 5), true);
  assert.equal(docIsStale(doc, "m", Number.NaN), true, "ohne bekannte Revision lieber nachladen");
});

test("I-Z: unbekannte Quote zeigt die belegte Spanne statt einer Zahl", () => {
  const counts = { richtig: 1, korrigiert: 0, unklar: 0, offen: 1, ambiguities: 1,
    ambiguities_per_100_darts: "unbekannt", ambiguities_per_100_darts_range: [33.33, 50] };
  assert.equal(summaryText({ counts }),
    "Darts: 1 richtig, 0 korrigiert, 0 unklar, 1 offen · 1 Mehrdeutigkeit (33.33 bis 50 je 100 Darts, Antworten offen)");
  assert.match(summaryText({ counts: { ...counts, ambiguities_per_100_darts_range: null } }), /je 100 Darts: unbekannt/);
});
