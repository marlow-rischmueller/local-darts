// PK-19a Runde 5 (Review 4, NIEDRIG 2): höchstens eine Leseanfrage je Tab gleichzeitig, Backoff bei Fehlern.
import test from "node:test";
import assert from "node:assert/strict";
import { createBackoff, createReadGate } from "../../src/localdarts/server/static/confirmation.js";

test("Backoff: ohne Fehler bleibt die Wartezeit bei der Basis (1 s)", () => {
  const backoff = createBackoff();
  assert.equal(backoff.delay, 1000);
  assert.equal(backoff.failing, false);
});

test("Backoff: jeder Fehler verdoppelt die Wartezeit bis zur Obergrenze von 10 s", () => {
  const backoff = createBackoff();
  const seen = [];
  for (let i = 0; i < 7; i += 1) { backoff.failure(); seen.push(backoff.delay); }
  assert.deepEqual(seen, [2000, 4000, 8000, 10000, 10000, 10000, 10000]);
  assert.equal(backoff.failing, true);
});

test("Backoff: ein Erfolg setzt sofort auf 1 s zurück", () => {
  const backoff = createBackoff();
  for (let i = 0; i < 5; i += 1) backoff.failure();
  assert.equal(backoff.delay, 10000);
  backoff.success();
  assert.equal(backoff.delay, 1000);
  assert.equal(backoff.failing, false);
  backoff.failure();
  assert.equal(backoff.delay, 2000);
});

test("Backoff: Basis und Obergrenze sind einstellbar, Fehlerzahl läuft nicht über", () => {
  const backoff = createBackoff({ baseMs: 100, maxMs: 500 });
  for (let i = 0; i < 5000; i += 1) backoff.failure();
  assert.equal(backoff.delay, 500);
  backoff.success();
  assert.equal(backoff.delay, 100);
});

test("Lesetor: solange eine Abfrage läuft (auch hängend), beginnt keine neue", () => {
  const gate = createReadGate();
  assert.equal(gate.begin(), true);
  assert.equal(gate.active, true);
  for (let i = 0; i < 20; i += 1) assert.equal(gate.begin(), false, "hängende Abfrage blockiert jede weitere");
  gate.end();
  assert.equal(gate.active, false);
  assert.equal(gate.begin(), true);
});

test("Lesetor: end ohne laufende Abfrage ist harmlos", () => {
  const gate = createReadGate();
  gate.end();
  assert.equal(gate.begin(), true);
});

test("Lesetor und Backoff zusammen: 60 s mit dauerhaft hängender Abfrage ergeben genau eine Anfrage", () => {
  const gate = createReadGate();
  const backoff = createBackoff();
  let starts = 0;
  for (let t = 0; t < 60; t += 1) if (gate.begin()) { starts += 1; backoff.failure(); }  // nie beendet
  assert.equal(starts, 1);
});
