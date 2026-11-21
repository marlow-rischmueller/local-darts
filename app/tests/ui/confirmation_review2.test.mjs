// PK-19a Runde 2 (Review 1, Befunde 4, 9, 10): Anzeigebasis, Generationen gegen Lese-Schreib-Rennen, Spitzenmodus.
import test from "node:test";
import assert from "node:assert/strict";
import {
  createGate, reasonText, tipStillValid, verdictBody, verdictLine,
} from "../../src/localdarts/server/static/confirmation.js";

const uuid = () => "id-1";
const row = (extra = {}) => ({ dart_id: "v0001-d1", visit_no: 1, slot: 1, detected_field: "T20", final_field: "T20",
  current_field: "T20", dart_rev: 2, verdict: "offen", confirmed_field: null, verdict_field: null, tip_position_mm: null, ...extra });

test("Befund 4: der Anfragekörper trägt das angezeigte Feld und die Revision des Darts", () => {
  assert.deepEqual(verdictBody(row({ final_field: "S1", dart_rev: 7 }), "richtig", uuid), {
    type: "dart_verdict", annotation_id: "id-1", dart_id: "v0001-d1", verdict: "richtig", shown_field: "S1", dart_rev: 7 });
  assert.equal(verdictBody(row(), "unklar", uuid).shown_field, "T20");
});

test("Befund 4: veraltete Anzeige hat einen deutschen Hinweis", () => {
  assert.match(reasonText("anzeige_veraltet"), /veraltet/);
  assert.match(reasonText("anzeige_veraltet"), /neu geladen/);
});

test("Befund 3: unklar bleibt sichtbar und nennt das inzwischen korrigierte Feld", () => {
  const unclear = row({ verdict: "unklar", final_field: "S1", current_field: "S1", verdict_field: "T20" });
  assert.equal(verdictLine(unclear), "unklar · jetzt Feld S1");
  assert.equal(verdictLine(row({ verdict: "unklar", verdict_field: "T20" })), "unklar");
});

test("Befund 9: eine Leseantwort älterer Generation wird verworfen", () => {
  const gate = createGate();
  const read = gate.ticket();           // GET startet
  gate.bump();                          // POST beginnt
  assert.equal(gate.isCurrent(read), false);
  const later = gate.ticket();
  gate.bump();                          // POST endet
  assert.equal(gate.isCurrent(later), false);
  assert.equal(gate.isCurrent(gate.ticket()), true);
});

test("Befund 9: ohne Schreibvorgang bleibt jede Leseantwort gültig", () => {
  const gate = createGate();
  const a = gate.ticket();
  const b = gate.ticket();
  assert.equal(gate.isCurrent(a) && gate.isCurrent(b), true);
});

test("Befund 9: Ablauf wie im Review (GET zurückgehalten, POST fertig, GET freigegeben)", () => {
  const gate = createGate();
  const ui = { doc: { verdict: "offen" } };
  const getTicket = gate.ticket();
  const getBody = { verdict: "offen" };
  gate.bump(); ui.doc = { verdict: "richtig" }; gate.bump();   // POST erfolgreich
  if (gate.isCurrent(getTicket)) ui.doc = getBody;               // GET kommt verspätet
  assert.equal(ui.doc.verdict, "richtig");
});

test("Befund 10: Spitzenmodus gilt nur bei eingeschaltetem Modus und vorhandenem, nicht entferntem Dart", () => {
  const doc = (mode, extra) => ({ meta: { confirmation_mode: mode }, darts: [row(extra)] });
  assert.equal(tipStillValid(doc(true, {}), "v0001-d1"), true);
  assert.equal(tipStillValid(doc(false, {}), "v0001-d1"), false);
  assert.equal(tipStillValid(doc(true, { verdict: "entfernt" }), "v0001-d1"), false);
  assert.equal(tipStillValid(doc(true, {}), "v0001-d9"), false);
  assert.equal(tipStillValid(null, "v0001-d1"), false);
  assert.equal(tipStillValid(doc(true, {}), null), false);
});
