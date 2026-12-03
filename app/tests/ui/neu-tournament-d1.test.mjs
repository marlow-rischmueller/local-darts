import test from "node:test";
import assert from "node:assert/strict";
import { builderBody, builderProblem } from "../../src/localdarts/server/static/neu/model.js";

const modes = [{ rules_version: "x01-v1", fields: [{ name: "start_score", type: "integer", default: 501 }] }];
const entries = ["Anna", "Ben", "Cem"].map((name) => ({ kind: "guest", name }));
const phases = [
  { kind: "groups", version: "x01-v1", values: { "x01-v1": { start_score: "301" } }, best_of: "3", group_count: "1", advance: "3" },
  { kind: "knockout", version: "x01-v1", values: {}, best_of: "1", round_best_of: { 2: "5" } },
];

test("Turnier-Baukasten sendet unabhängige Phasen und Setzliste", () => {
  const body = builderBody(modes, entries, "profile_average", phases);
  assert.equal(body.seeding, "profile_average");
  assert.deepEqual(body.phases, [
    { kind: "groups", rules: { rules_version: "x01-v1", start_score: 301 }, best_of: 3, group_count: 1, advance: 3 },
    { kind: "knockout", rules: { rules_version: "x01-v1", start_score: 501 }, best_of: 1, round_best_of: { 2: 5 } },
  ]);
});

test("Baukasten prüft Teilnehmergrenzen, Phasen und Best of", () => {
  assert.equal(builderProblem(entries, phases), "");
  assert.match(builderProblem(entries.slice(1), phases), /mindestens 3/);
  const full = Array.from({ length: 16 }, (_, i) => ({ kind: "guest", name: String(i) }));
  assert.equal(builderProblem(full, phases), "");
  assert.match(builderProblem([...full, { kind: "guest", name: "17" }], phases), /Höchstens 16/);
  assert.match(builderProblem(entries, []), /Phase/);
  assert.match(builderProblem(entries, [{ ...phases[1], best_of: "2" }]), /ungerade/);
});
