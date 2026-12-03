import test from "node:test";
import assert from "node:assert/strict";
import { goalText, goalBody, goalValue, trainingRows, trainingMarkup, prefsMarkup, prefsBody, prefModes, metricLabel, avatarIcon } from "../../src/localdarts/server/static/neu/profileprefs.js";

const modes = [
  { rules_version: "x01-v1", name: "X01", fields: [{ name: "start_score", label: "Startpunktzahl", type: "integer", default: 501, minimum: 101, maximum: 1001 },
    { name: "out_mode", label: "Out", type: "string", default: "DOUBLE", choices: [{ value: "DOUBLE", label: "Double Out" }, { value: "STRAIGHT", label: "Straight Out" }] }] },
  { rules_version: "bull-off-v1", name: "Ausbullen", fields: [] },
  { rules_version: "checkout-training-v1", name: "Checkout-Training", fields: [{ name: "flag", label: "Flag", type: "integer", default: 1, minimum: 0, maximum: null }] },
];

test("Ziel als Klartext und Anfragekörper", () => {
  assert.equal(goalText({ metric: "success_rate", direction: "gte", target: 40 }), "Erfolgsquote mindestens (≥) 40 %");
  assert.equal(goalText(null), "Kein Ziel gesetzt");
  assert.equal(metricLabel("a.points"), "a · Punkte");
  assert.deepEqual(goalBody("count-up-v1", null), { prefs: { training_goals: { "count-up-v1": null } } });
  assert.deepEqual(goalValue("average", "lte", "55.5"), { metric: "average", direction: "lte", target: 55.5 });
  assert.equal(goalValue("average", "xx", "5"), null);
  assert.equal(goalValue("average", "gte", ""), null);
});

test("Trainingszeilen: Ziele zuerst, Namen aus Katalog", () => {
  const rows = trainingRows({ "b-v1": { goal: null, goal_metrics: { points: { min: 0, max: 9, step: 1 } }, history: [] },
    "checkout-training-v1": { goal: { metric: "success_rate", direction: "gte", target: 30 }, goal_metrics: { success_rate: { min: 0, max: 100, step: 0.01 } }, history: [1], progress: { fraction: 0.5, latest: 20, best: 25, achieved: false } } }, modes);
  assert.deepEqual(rows.map((r) => r.name), ["Checkout-Training", "b-v1"]);
  const html = trainingMarkup(rows);
  assert.match(html, /data-goal-form="checkout-training-v1"/);
  assert.match(html, /Ziel löschen/);
  assert.match(html, /step="0.01"/);
  assert.equal(trainingMarkup([]), "");
});

test("Vorlieben: Ausbullen nicht wählbar, Felder mit Werten, Körper wie bisher", () => {
  assert.equal(prefModes(modes).length, 2);
  const html = prefsMarkup(modes, { rules_version: "x01-v1", start_score: 301, out_mode: "STRAIGHT" }, "x01-v1");
  assert.match(html, /value="301"/);
  assert.match(html, /value="&quot;STRAIGHT&quot;"[^>]*selected|selected[^>]*STRAIGHT/);
  assert.doesNotMatch(html, /max="null"/);
  const body = prefsBody("x01-v1", { start_score: "301", out_mode: '"STRAIGHT"' }, modes[0], { defaultVersion: "x01-v1", hadVersion: true });
  assert.deepEqual(body, { prefs: { rules_version: "x01-v1", start_score: 301, out_mode: "STRAIGHT" } });
  const plain = prefsBody("x01-v1", { start_score: "501" }, modes[0], { defaultVersion: "x01-v1", hadVersion: false });
  assert.equal(plain.prefs.rules_version, undefined);
});

test("Avatar-Symbol aus Katalog", () => {
  assert.equal(avatarIcon([{ key: "star", icon: "⭐" }], "star"), "⭐");
  assert.equal(avatarIcon([], "star"), "");
});
