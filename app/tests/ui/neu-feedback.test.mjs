import test from "node:test";
import assert from "node:assert/strict";
import { feedbackRequest, feedbackError } from "../../src/localdarts/server/static/neu/feedback.js";

test("Feedback trimmt den Text und sendet nur Art, Text und aktuellen Kontext", () => {
  assert.deepEqual(feedbackRequest("wunsch", "  Größere Schrift\nbitte  ", "#/start"), {
    body: { kind: "wunsch", text: "Größere Schrift\nbitte", context: { page: "#/start" } },
  });
  assert.deepEqual(feedbackRequest("fehler", "Dart fehlt", "#/spiel/m1", "m1"), {
    body: { kind: "fehler", text: "Dart fehlt", context: { page: "#/spiel/m1", match_id: "m1" } },
  });
});

test("Feedback prüft leere Texte, Art und Zeichenlänge nach dem Trimmen", () => {
  assert.match(feedbackRequest("wunsch", " \n\t ", "#/start").error, /Text eingeben/);
  assert.match(feedbackRequest("bild", "Text", "#/start").error, /Fehler oder Wunsch/);
  assert.equal(feedbackRequest("wunsch", " " + "🎯".repeat(2000) + "\n", "#/start").body.text, "🎯".repeat(2000));
  assert.match(feedbackRequest("wunsch", "🎯".repeat(2001), "#/start").error, /2000 Zeichen/);
  assert.equal([...feedbackRequest("wunsch", "Text", "🎯".repeat(201)).body.context.page].length, 200);
});

test("Fehlermeldungen nennen das Speicher- oder Verbindungsproblem", () => {
  assert.match(feedbackError(503), /konnte nicht gespeichert werden/);
  assert.match(feedbackError(0), /Keine Verbindung/);
  assert.match(feedbackError(422), /Eingabe prüfen/);
});
