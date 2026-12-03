// F3.8b: Regelhilfe X01 (RULE-002), Anzeigeoptionen (UI-011), Kompaktentscheidung (UI-005). Reine Logik.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as logic from "../../src/localdarts/server/static/logic.js";
import { START_SCORE_MIN, START_SCORE_MAX } from "../../src/localdarts/server/static/modes/x01.js";

const {
  rulesHelp, START_SCORES, IN_RULES, OUT_RULES, DISPLAY_DEFAULTS, parseDisplayOptions, displayPlan,
  useCompactCards,
} = logic;

const html = readFileSync(new URL("../../src/localdarts/server/static/index.html", import.meta.url), "utf8");

function selectValues(name) {
  const block = new RegExp(`<select name="${name}">(.*?)</select>`, "s").exec(html)[1];
  return [...block.matchAll(/<option(?:\s+value="([^"]*)")?[^>]*>([^<]*)<\/option>/g)].map((m) => m[1] ?? m[2]);
}

const cfg = (start_score, in_rule, out_rule, legs = 1, sets = 1) => ({
  start_score, in_rule, out_rule, legs_to_win_set: legs, sets_to_win_match: sets,
});

test("Optionslisten der Hilfe entsprechen dem Startformular", () => {
  const start = /<input name="start_score" type="number" min="(\d+)" max="(\d+)" step="1" value="(\d+)"/.exec(html);
  assert.deepEqual(start.slice(1).map(Number), [START_SCORE_MIN, START_SCORE_MAX, 501]);
  assert.deepEqual(START_SCORES, [301, 501, 701]);
  assert.deepEqual(Object.keys(IN_RULES), selectValues("in_rule"));
  assert.deepEqual(Object.keys(OUT_RULES), selectValues("out_rule"));
});

test("rulesHelp liefert für jede Kombination der Formularoptionen Text und Rechenbeispiel", () => {
  let count = 0;
  for (const start of START_SCORES) {
    for (const inRule of selectValues("in_rule")) {
      for (const outRule of selectValues("out_rule")) {
        const help = rulesHelp(cfg(start, inRule, outRule));
        count += 1;
        assert.equal(help.known, true);
        const text = help.sections.map((s) => `${s.heading} ${s.text}`).join("\n");
        assert.ok(text.includes(String(start)), `Startwert ${start}`);
        assert.ok(text.includes(IN_RULES[inRule]), `In ${inRule}`);
        assert.ok(text.includes(OUT_RULES[outRule]), `Out ${outRule}`);
        for (const key of ["Ziel", "Eingang", "Ausgang", "Überwerfen", "Legs und Sets", "Korrektur"]) {
          const section = help.sections.find((s) => s.heading === key);
          assert.ok(section && section.text.trim().length > 20, `${key} ${start}/${inRule}/${outRule}`);
        }
        assert.ok(help.example.length >= 3, "Beispiel mit Aufnahme, Checkout und Bust");
        assert.ok(help.example.every((line) => typeof line === "string" && line.length > 10));
        // Rechenbeispiel stimmt: erste Zeile nennt den berechneten Rest.
        const first = inRule === "DOUBLE" ? start - 160 : start - 180;
        assert.ok(help.example[0].includes(String(first)), `Beispiel ${help.example[0]}`);
      }
    }
  }
  assert.equal(count, 27);
});

test("501 mit Straight In: T20, T20, T20 ergibt 321", () => {
  const help = rulesHelp(cfg(501, "STRAIGHT", "DOUBLE"));
  assert.ok(help.example[0].includes("T20, T20, T20") && help.example[0].includes("321"));
});

test("Korrektur besteht aus genau drei Sätzen", () => {
  const text = rulesHelp(cfg(501, "STRAIGHT", "DOUBLE")).sections.find((s) => s.heading === "Korrektur").text;
  assert.equal(text.split(/(?<=[.!?])\s+/).filter(Boolean).length, 3);
});

test("Legs und Sets werden aus der Konfiguration erzeugt", () => {
  const one = rulesHelp(cfg(501, "STRAIGHT", "DOUBLE", 1, 1)).sections.find((s) => s.heading === "Legs und Sets").text;
  const many = rulesHelp(cfg(501, "STRAIGHT", "DOUBLE", 3, 2)).sections.find((s) => s.heading === "Legs und Sets").text;
  assert.notEqual(one, many);
  assert.ok(many.includes("3") && many.includes("2"));
});

test("Bust-Regel nennt Rest 1 nur bei Double/Master Out", () => {
  const bust = (out) => rulesHelp(cfg(501, "STRAIGHT", out)).sections.find((s) => s.heading === "Überwerfen").text;
  assert.ok(bust("DOUBLE").includes("Rest 1"));
  assert.ok(bust("MASTER").includes("Rest 1"));
  assert.ok(!bust("STRAIGHT").includes("Rest 1"));
});

test("unbekannte oder ungültige Konfiguration liefert allgemeine Hilfe mit allen Varianten", () => {
  for (const bad of [null, undefined, {}, cfg(100002, "STRAIGHT", "DOUBLE"), cfg(501, "X", "DOUBLE"), "text"]) {
    const help = rulesHelp(bad);
    assert.equal(help.known, false);
    const text = help.sections.map((s) => s.text).join("\n");
    for (const start of START_SCORES) assert.ok(text.includes(String(start)));
    for (const label of [...Object.values(IN_RULES), ...Object.values(OUT_RULES)]) assert.ok(text.includes(label), label);
    assert.ok(help.example.length >= 1);
  }
});

test("Anzeigeoptionen: Standardwerte, Normalisierung, kaputter Speicher", () => {
  assert.deepEqual(DISPLAY_DEFAULTS, { fontPercent: 100, highContrast: false, reducedMotion: null });
  for (const raw of [null, undefined, "", "{", "[]", "null", "42", '"x"']) {
    assert.deepEqual(parseDisplayOptions(raw), DISPLAY_DEFAULTS, String(raw));
  }
  assert.deepEqual(parseDisplayOptions(JSON.stringify({ fontPercent: 150, highContrast: true, reducedMotion: true })),
    { fontPercent: 150, highContrast: true, reducedMotion: true });
  assert.equal(parseDisplayOptions(JSON.stringify({ fontPercent: 133 })).fontPercent, 100);
  assert.equal(parseDisplayOptions(JSON.stringify({ highContrast: "ja" })).highContrast, false);
  assert.equal(parseDisplayOptions(JSON.stringify({ reducedMotion: "x" })).reducedMotion, null);
});

test("displayPlan: Klassen, Skalierung und Systemvorgabe für reduzierte Animationen", () => {
  assert.deepEqual(displayPlan(DISPLAY_DEFAULTS, false), { classes: [], scale: 1 });
  assert.deepEqual(displayPlan(DISPLAY_DEFAULTS, true), { classes: ["rm"], scale: 1 });
  assert.deepEqual(displayPlan({ ...DISPLAY_DEFAULTS, reducedMotion: false }, true), { classes: [], scale: 1 });
  assert.deepEqual(displayPlan({ ...DISPLAY_DEFAULTS, reducedMotion: true }, false), { classes: ["rm"], scale: 1 });
  assert.deepEqual(displayPlan({ fontPercent: 125, highContrast: true, reducedMotion: null }, false),
    { classes: ["fs-125", "hc"], scale: 1.25 });
  assert.deepEqual(displayPlan({ fontPercent: 150, highContrast: false, reducedMotion: true }, false),
    { classes: ["fs-150", "rm"], scale: 1.5 });
});

test("Kompaktentscheidung: ab 5 Spielern oder wenn Karten nicht passen", () => {
  assert.equal(useCompactCards(1), false);
  assert.equal(useCompactCards(4), false);
  assert.equal(useCompactCards(4, {}), false);
  assert.equal(useCompactCards(5), true);
  assert.equal(useCompactCards(8, { overflowX: false, heightRatio: 0.1 }), true);
  assert.equal(useCompactCards(3, { overflowX: true, heightRatio: 0.1 }), true);
  assert.equal(useCompactCards(3, { overflowX: false, heightRatio: 0.7 }), true);
  assert.equal(useCompactCards(3, { overflowX: false, heightRatio: 0.3 }), false);
});

test("rulesHelp akzeptiert die Serverkonfiguration (zusätzliche Felder) und kennt die Variante", () => {
  const server = { match_id: "m1", players: ["A", "B"], rules_version: 1, ...cfg(301, "DOUBLE", "MASTER", 3, 2) };
  const help = rulesHelp(server);
  assert.equal(help.known, true);
  assert.match(help.title, /301/);
  assert.match(help.sections.find((s) => s.heading === "Eingang").text, /Double In/);
});

test("rulesHelp fällt ohne Serverkonfiguration auf alle Varianten mit Hinweis zurück", () => {
  for (const bad of [undefined, null, {}, { start_score: 999 }]) {
    const help = rulesHelp(bad);
    assert.equal(help.known, false);
    assert.match(help.note, /nicht bekannt/);
  }
});
