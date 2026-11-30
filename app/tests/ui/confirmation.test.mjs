// PK-19a: reine Logik des Bestätigungsmodus. Keine DOM-Abhängigkeit.
import test from "node:test";
import assert from "node:assert/strict";
import {
  RECENT_DARTS, TIP_LIMIT_MM, actionsFor, ambiguityTitle, answerBody, dartTitle, metaBody, metaFields, reasonText,
  reportBody, summaryText, tipBody, tipFromPointer, verdictBody, verdictLine, verdictText, visibleRows,
} from "../../src/localdarts/server/static/confirmation.js";

const uuid = () => "id-1";
const row = (extra = {}) => ({ dart_id: "v0001-d1", visit_no: 1, slot: 1, detected_field: "T20", final_field: "T20",
  verdict: "offen", confirmed_field: null, tip_position_mm: null, ...extra });
const RECT = { left: 0, top: 0, width: 480, height: 480 };  // 1 px = 1 mm bei viewBox 480

test("Beschriftung: unveränderter und korrigierter Dart", () => {
  assert.equal(dartTitle(row()), "Besuch 1 · Dart 1: T20");
  assert.equal(dartTitle(row({ final_field: "S5", verdict: "korrigiert" })), "Besuch 1 · Dart 1: T20 → S5");
  assert.equal(verdictLine(row({ verdict: "richtig", confirmed_field: "T20", tip_position_mm: [1.5, 99] })),
    "richtig · Feld T20 · Spitze 1.5 / 99 mm");
  assert.equal(verdictText("offen"), "noch offen");
  assert.equal(verdictText("irgendwas"), "noch offen");
});

test("Schaltflächen: nur bei eingeschaltetem Modus und nicht für entfernte Darts", () => {
  assert.deepEqual(actionsFor(row(), true), { richtig: true, unklar: true, tip: true, clearTip: false });
  assert.deepEqual(actionsFor(row(), false), { richtig: false, unklar: false, tip: false, clearTip: false });
  assert.deepEqual(actionsFor(row({ verdict: "entfernt" }), true), { richtig: false, unklar: false, tip: false, clearTip: false });
  assert.equal(actionsFor(row({ verdict: "richtig" }), true).richtig, false);
  assert.equal(actionsFor(row({ verdict: "unklar" }), true).unklar, false);
  assert.equal(actionsFor(row({ tip_position_mm: [0, 1] }), true).clearTip, true);
});

test("Liste: neueste zuerst, entfernte ausgeblendet, begrenzt, auf Wunsch vollständig", () => {
  const darts = Array.from({ length: 20 }, (_, i) => row({ dart_id: `d${i + 1}`, verdict: i === 4 ? "entfernt" : "offen" }));
  const recent = visibleRows({ darts });
  assert.equal(recent.length, RECENT_DARTS);
  assert.equal(recent[0].dart_id, "d20");
  assert.ok(recent.every((r) => r.verdict !== "entfernt"));
  assert.equal(visibleRows({ darts }, true).length, 19);
  assert.deepEqual(visibleRows(null), []);
});

test("Anfragekörper tragen Typ, neue ID und genau die Felder der Schnittstelle", () => {
  assert.deepEqual(metaBody({ confirmation_mode: true }, uuid), { type: "meta", annotation_id: "id-1", confirmation_mode: true });
  assert.deepEqual(verdictBody({ dart_id: "d1", final_field: "T20", dart_rev: 3 }, "richtig", uuid),
    { type: "dart_verdict", annotation_id: "id-1", dart_id: "d1", verdict: "richtig", shown_field: "T20", dart_rev: 3 });
  assert.deepEqual(tipBody("d1", [1, 2], uuid), { type: "tip_position", annotation_id: "id-1", dart_id: "d1", position: [1, 2] });
  assert.deepEqual(tipBody("d1", null, uuid).position, null);
  assert.deepEqual(answerBody("obs:7", "ja", null, uuid), { type: "ambiguity_answer", annotation_id: "id-1", key: "obs:7", further_dart: "ja" });
  assert.deepEqual(answerBody("obs:7", "nein", "x", uuid).note, "x");
  assert.deepEqual(reportBody(null, "", uuid), { type: "ambiguity_report", annotation_id: "id-1" });
  assert.deepEqual(reportBody("v0001", "verdeckt", uuid), { type: "ambiguity_report", annotation_id: "id-1", visit_id: "v0001", note: "verdeckt" });
});

test("Spitzenposition aus Klick: Bull, T20-Mitte, Rundung, außerhalb", () => {
  assert.deepEqual(tipFromPointer(240, 240, RECT, "-240 -240 480 480"), [0, 0]);
  assert.deepEqual(tipFromPointer(240, 137, RECT, "-240 -240 480 480"), [0, 103]);
  assert.deepEqual(tipFromPointer(240.04, 136.96, RECT, "-240 -240 480 480"), [0, 103]);
  assert.equal(tipFromPointer(1, 1, RECT, "-240 -240 480 480"), null);  // Ecke: weit außerhalb des Boards
  assert.ok(TIP_LIMIT_MM <= 250);
  assert.equal(tipFromPointer(10, 10, { left: 0, top: 0, width: 0, height: 0 }, "-240 -240 480 480"), null);
  assert.equal(tipFromPointer(10, 10, null, "-240 -240 480 480"), null);
});

test("Mehrdeutigkeit und Zusammenfassung", () => {
  assert.equal(ambiguityTitle({ player: "Anna", visit_no: 2, dart_no: 3, source: "worker" }), "Anna, Besuch 2 · Dart 3 · Kamera unklar");
  assert.equal(ambiguityTitle({ visit_no: 1, source: "manuell" }), "Besuch 1 · manuell gemeldet");
  const counts = { richtig: 2, korrigiert: 1, unklar: 0, offen: 3, ambiguities: 1, ambiguities_per_100_darts: 16.67 };
  assert.equal(summaryText({ counts }), "Darts: 2 richtig, 1 korrigiert, 0 unklar, 3 offen · 1 Mehrdeutigkeit (16.67 je 100 Darts)");
  assert.equal(summaryText({ counts: { ...counts, ambiguities: 0, ambiguities_per_100_darts: null } }),
    "Darts: 2 richtig, 1 korrigiert, 0 unklar, 3 offen · 0 Mehrdeutigkeiten");
  assert.equal(summaryText(null), "");
});

test("Übersicht zählt auch bestätigte Korrekturen", () => {
  const counts = { richtig: 1, korrigiert: 0, korrigiert_gesamt: 1, unklar: 0, offen: 0, ambiguities: 0 };
  assert.equal(summaryText({ counts }),
    "Darts: 1 richtig, 1 korrigiert (gesamt), 0 unklar, 0 offen · 0 Mehrdeutigkeiten");
});

test("Meta-Anzeige und Fehlertexte", () => {
  assert.deepEqual(metaFields(null), { mode: false, throwMode: "", dartModel: "" });
  assert.deepEqual(metaFields({ meta: { confirmation_mode: true, throw_mode: "wurf", dart_model: "silber" } }),
    { mode: true, throwMode: "wurf", dartModel: "silber" });
  assert.equal(reasonText("bestaetigung_aus"), "Testmodus ist ausgeschaltet.");
  assert.equal(reasonText("etwas_neues"), "Angabe nicht gespeichert.");
  assert.equal(reasonText(undefined), "Angabe nicht gespeichert.");
});
