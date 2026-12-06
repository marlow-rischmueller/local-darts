import assert from "node:assert/strict";
import test from "node:test";
import { callerText, chooseVoice, clampRate, createCaller, localVoices, sampleText } from "../../src/localdarts/server/static/caller.js";

test("Punkte, Bust, Rest und Sieg auf Deutsch und Englisch", () => {
  for (const [result, de, en] of [
    [{ points: 95 }, "95", "95"],
    [{ points: 180 }, "Hundertachtzig!", "One hundred and eighty!"],
    [{ points: 0 }, "Kein Score.", "No score."],
    [{ points: 0, bust: true }, "Überworfen.", "Bust."],
    [{ finish: 40 }, "Sie benötigen 40", "You require 40"],
    [{ points: 60, finish: 40 }, "60, Sie benötigen 40", "60, You require 40"],
    [{ win: "leg" }, "Leg gewonnen.", "Game shot."],
    [{ win: "set" }, "Satz gewonnen.", "Game shot."],
    [{ win: "match" }, "Spiel gewonnen.", "Game shot."],
  ]) {
    assert.equal(callerText("de", result), de);
    assert.equal(callerText("en", result), en);
  }
});

const deVoice = { lang: "de-DE", name: "Hedda", voiceURI: "hedda", localService: true };
const enVoice = { lang: "en-GB", name: "Hazel", voiceURI: "hazel", localService: true };

test("Stimmen nach Sprache filtern und Online- sowie Natural-Stimmen ausschließen", () => {
  const voices = [
    { ...deVoice, voiceURI: "online", localService: false },
    { ...deVoice, voiceURI: "remote", name: "Katja (Natural)" },
    { ...deVoice, voiceURI: "Microsoft Natural", name: "Katja" },
    { ...deVoice, voiceURI: "unknown", localService: 1 },
    deVoice, enVoice,
    { ...enVoice, lang: "EN-US", voiceURI: "zira" },
  ];
  assert.deepEqual(localVoices(voices, "de"), [deVoice]);
  assert.equal(chooseVoice(voices, "de", "online"), deVoice);
  assert.equal(chooseVoice(voices, "en", "zira").voiceURI, "zira");
  assert.equal(chooseVoice([deVoice], "en"), undefined);
});

test("Aufnahme, Rest und bestätigter Sieg werden je einmal angesagt", () => {
  const heard = [];
  const caller = createCaller({
    localStorage: { getItem: () => '{"enabled":true,"lang":"en"}' },
    speechSynthesis: { getVoices: () => [enVoice], speak: (speech) => heard.push(speech.text), cancel: () => heard.push("cancel") },
    SpeechSynthesisUtterance: class { constructor(text) { this.text = text; } },
  });
  const first = { rules_version: "x01-v1", revision: 1, current_visit_id: "v1", phase: "OFFEN",
    current_player: "Kim", visit_start_score: 501, darts: [] };
  const full = { ...first, revision: 4, phase: "VORLAEUFIG_GESPERRT", darts: [
    { dart_id: "d1", visit_id: "v1", segment: "T20", score_after: 441 },
    { dart_id: "d2", visit_id: "v1", segment: "T20", score_after: 381 },
    { dart_id: "d3", visit_id: "v1", segment: "T20", score_after: 321 },
  ] };
  const closed = { ...full, revision: 5, current_visit_id: "v2", phase: "OFFEN", current_player: "Max",
    checkout_hint: ["D20"], scores: { Kim: 321, Max: 40 }, visit_phases: { v1: "FINAL" } };
  caller.observe(null, first);
  caller.observe(first, full);
  caller.observe(full, full);
  caller.observe(full, closed);
  assert.deepEqual(heard, ["One hundred and eighty!", "You require 40"]);
  const corrected = { ...closed, revision: 6, darts: [{ ...full.darts[0], segment: "S20" }, ...full.darts.slice(1)] };
  caller.observe(closed, corrected);
  assert.deepEqual(heard, ["One hundred and eighty!", "You require 40", "cancel"]);

  const checkout = { ...corrected, revision: 7, phase: "VORLAEUFIG_GESPERRT", visit_start_score: 40,
    darts: [...corrected.darts, { dart_id: "d4", visit_id: "v2", segment: "D20", checkout: true }] };
  caller.observe(corrected, checkout);
  assert.equal(heard.at(-1), "cancel");
  const win = { ...checkout, revision: 8, phase: "FINAL", status: "BEENDET",
    winner: "Max", visit_phases: { v1: "FINAL", v2: "FINAL" } };
  caller.observe(checkout, win);
  caller.observe({ ...checkout, revision: 10 }, { ...win, revision: 11 });
  assert.deepEqual(heard, ["One hundred and eighty!", "You require 40", "cancel", "Game shot."]);
});

test("Ansagetext enthält keinen Punkt nach Zahlen", () => {
  for (const lang of ["de", "en"]) {
    for (const text of [callerText(lang, { points: 8, finish: 32 }), callerText(lang, { points: 95 }), callerText(lang, { finish: 40 })]) {
      assert.doesNotMatch(text, /\d\./);
    }
  }
  assert.equal(sampleText("de"), "8, Sie benötigen 32");
});

test("Sprechtempo wird auf 0,8 bis 1,3 begrenzt", () => {
  assert.equal(clampRate(0.1), 0.8);
  assert.equal(clampRate(5), 1.3);
  assert.equal(clampRate("1.1"), 1.1);
  assert.equal(clampRate(undefined), 1);
  assert.equal(clampRate("x"), 1);
});

test("alle lokalen Stimmen der Sprache werden gelistet", () => {
  const voices = ["Hedda", "Katja", "Stefan"].map((name) => ({ ...deVoice, name, voiceURI: name }));
  assert.deepEqual(localVoices([...voices, enVoice], "de").map((voice) => voice.name), ["Hedda", "Katja", "Stefan"]);
});
