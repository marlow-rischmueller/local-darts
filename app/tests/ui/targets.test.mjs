import test from "node:test";
import assert from "node:assert/strict";
import {
  addTarget, fieldTarget, moveTarget, parseTarget, pointTarget, targetLabels, targetProblem,
} from "../../src/localdarts/server/static/neu/targets.js";
import { moveItem, categoryOf } from "../../src/localdarts/server/static/neu/model.js";
import { arcadeBoardMarkup } from "../../src/localdarts/server/static/modes/arcade.js";
import { newAimGoal } from "../../src/localdarts/server/static/neu/arcade.js";

test("Neues Ziel nur bei Start oder Wechsel in laufender Vermessung", () => {
  const aim = (goal) => ({ status: "LAEUFT", presentation: { arcade: { type: "aim" }, goal } });
  const first = aim("T20");
  assert.equal(newAimGoal(null, first, true), "T20");
  assert.equal(newAimGoal(null, first, false), null);
  assert.equal(newAimGoal(first, { ...aim("T20"), current_player: "Ben" }), null);
  assert.equal(newAimGoal(first, { ...aim("T20"), revision: 5 }), null);
  assert.equal(newAimGoal(first, aim("Bull")), "Bull");
  assert.equal(newAimGoal(first, { ...aim("Bull"), status: "BEENDET" }), null);
  assert.equal(newAimGoal(first, { presentation: { goal: "T19" }, status: "LAEUFT" }), null);
});

const problem = (targets, darts_per_target = 3) => targetProblem({ targets, darts_per_target });

test("Serverformat, Profilwerte und Feldmitten", () => {
  assert.deepEqual(targetLabels(" t20, d16, p( +12 ; -045 ), BULL "), ["T20", "D16", "P(12;-45)", "Bull"]);
  assert.equal(categoryOf({ form_id: "streuung-vermessen" }), "training");
  assert.deepEqual(fieldTarget("S3"), { x: 0, y: -134.7, field: true, label: "S3" });
  assert.equal(fieldTarget("D6").x, 166);
  assert.equal(fieldTarget("T20").y, 103.4);
  assert.equal(fieldTarget("S25").label, "Bull");
  assert.equal(fieldTarget("D25").label, "Bull");
  assert.equal(fieldTarget("MISS"), null);
});

test("Hinzufügen, Verschieben, Entfernen und Grenzen der Liste", () => {
  const labels = targetLabels("T20, D16, Bull");
  const next = addTarget(labels, "p(0;0)").labels;
  assert.deepEqual(moveItem(next, 3, -1), ["T20", "D16", "P(0;0)", "Bull"]);
  assert.deepEqual(next.slice(0, -1), labels);
  assert.ok(addTarget(labels, "t20").error);
  assert.ok(addTarget(["P(0;1)"], "P(-0;+01)").error);
  const ten = Array.from({ length: 10 }, (_, i) => `S${i + 1}`);
  assert.equal(problem(ten.join(",")), "");
  assert.ok(addTarget(ten, "Bull").error);
  for (const text of ["", "T0", "D21", "S25", "Bull,", ",Bull", "T20,t20", "P(1;0), P(+1;-0)",
    "P(1;2.5)", "P(-121;121)", "P(170;1)", "P(0,0)", ten.join(",") + ",Bull"]) assert.ok(problem(text), text);
});

test("Ganze Millimeter, Rand und Pfeiltasten", () => {
  assert.equal(pointTarget(11.6, -45.4).label, "P(12;-45)");
  assert.equal(parseTarget("P(-102;136)").x, -102);
  assert.equal(parseTarget("P(-170;0)").x, -170);
  assert.equal(moveTarget(pointTarget(170, 0), "ArrowRight").x, 170);
  assert.equal(moveTarget(pointTarget(0, 0), "ArrowDown").y, -1);
  assert.equal(moveTarget(pointTarget(0, 0), "ArrowLeft", true).x, -5);
  assert.equal(moveTarget(fieldTarget("T20"), "ArrowUp").label, "D20");
  assert.equal(moveTarget(fieldTarget("T20"), "ArrowRight").label, "T1");
});

test("Dreierschritte und Klartext bei ungültigen Werten", () => {
  for (const n of [3, "6", 30, "150"]) assert.equal(problem("Bull", n), "");
  for (const n of ["", null, 0, -3, 1, 4, 3.5, 151, 153]) assert.match(problem("Bull", n), /Drei/);
});

test("Freier Punkt behält das Fadenkreuz ohne Abdunkelung", () => {
  const point = arcadeBoardMarkup({ type: "aim", ...pointTarget(-4, 23) });
  assert.match(point, /translate\(-4 -23\)/);
  assert.doesNotMatch(point, /<path d="M /);
  assert.match(point, /<circle/);
});

test("Feldziele sparen das Ziel in der Abdunkelung aus", () => {
  for (const label of ["Bull", "S20", "D16", "T1"]) {
    const markup = arcadeBoardMarkup({ type: "aim", ...parseTarget(label) });
    assert.match(markup, /fill-rule="evenodd"/);
    assert.doesNotMatch(markup, /<circle/);
    assert.match(markup, /pointer-events="none"/);
  }
});
