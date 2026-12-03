import test from "node:test";
import assert from "node:assert/strict";
import { builderBody, builderProblem, groupOptions, templateBody, templatePhases } from "../../src/localdarts/server/static/neu/model.js";

const modes = [{ rules_version: "x01-v1", fields: [{ name: "start_score", type: "integer", default: 501 }] }];
const entries = ["Anna", "Ben", "Cem"].map((name) => ({ kind: "guest", name }));
const phases = [
  { kind: "groups", version: "x01-v1", values: { "x01-v1": { start_score: "301" } }, best_of: "3", group_count: "1", advance: "3" },
  { kind: "knockout", version: "x01-v1", values: {}, best_of: "1", round_best_of: { 2: "5" } },
];

test("Double Elimination erhält eigenes Best of je Baumrunde und für das Grand Final", () => {
  const double = { ...phases[1], kind: "double_elimination", round_best_of: { 2: "5" },
    loser_round_best_of: { 1: "3", 3: "9" }, final_best_of: "7" };
  assert.equal(builderProblem(entries, [double]), "");
  const fromTemplate = templatePhases(templateBody(modes, "Freitag", "input", [double]));
  const [data] = builderBody(modes, entries, "input", fromTemplate).phases;
  assert.deepEqual(data.round_best_of, { 2: 5 });
  assert.deepEqual(data.loser_round_best_of, { 1: 3 });
  assert.equal(data.final_best_of, 7);
  assert.match(builderProblem(entries, [double, phases[0]]), /abschließen/);
  assert.match(builderProblem(entries, [{ ...double, final_best_of: "2" }]), /ungerade/);
});

test("Nach Swiss lehnt der Baukasten eine maximale Gruppengröße von zwei ab", () => {
  const six = ["Anna", "Ben", "Cem", "Dana", "Eli", "Flo"].map((name) => ({ kind: "guest", name }));
  const swiss = { ...phases[1], kind: "swiss", win_target: "1", loss_limit: "1" };
  const groups = { ...phases[0], groupBy: "size", group_size: "2", advance: "1" };
  assert.match(builderProblem(six, [swiss, groups]), /Gruppengröße mindestens drei/);
  assert.equal(builderProblem(six, [swiss, { ...groups, group_size: undefined }]), "");
});

test("Vorlage erhält Anwurf und Gruppenempfehlungen ohne Teilnehmer", () => {
  const setup = [{ ...phases[0], groupBy: "count", group_count: undefined, starter: "bull_off" },
    { ...phases[1], starter: "random" }];
  const body = templateBody(modes, "Freitag", "random", setup);
  assert.equal(body.participants, undefined);
  assert.equal(body.phases[0].group_by, "count");
  assert.equal(body.phases[0].group_count, undefined);
  const restored = templatePhases(body);
  assert.equal(restored[0].groupBy, "count");
  const tournament = builderBody(modes, entries, "random", restored);
  assert.equal(tournament.phases[0].group_count, 1);
  assert.equal(tournament.phases[0].starter, "bull_off");
  assert.equal(tournament.phases[1].starter, "random");
});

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

test("Gruppenempfehlung berücksichtigt Teilnehmerzahl und lässt sich überschreiben", () => {
  for (let count = 3; count <= 16; count++) {
    const options = groupOptions({ groupBy: "size" }, count);
    assert.equal(options.groups, Math.ceil(count / 4));
    assert.ok(options.advance <= Math.floor(count / options.groups));
    assert.ok(2 ** Math.ceil(Math.log2(options.next)) - options.next <= 2);
  }
  const grouped = { ...phases[0], groupBy: "size", group_size: "3", advance: "1" };
  const ten = Array.from({ length: 10 }, (_, i) => ({ kind: "guest", name: String(i) }));
  const body = builderBody(modes, ten, "input", [grouped, phases[1]]);
  assert.equal(body.phases[0].group_size, 3);
  assert.equal(body.phases[0].group_count, undefined);
  assert.equal(body.phases[0].advance, 1);
  assert.equal(groupOptions(grouped, 10).next, 4);
});

test("Swiss sendet Rundenauslosung und Best of nach Bilanz, Vorlagen behalten automatische Schwellen", () => {
  const swiss = { kind: "swiss", version: "x01-v1", values: {}, best_of: "1", first_round: "seeded", starter: "seeded",
    win_target: "3", loss_limit: "", record_best_of: { "0-0": "3", "2-0": "5", "1-1": "7", "0-1": "" } };
  const setup = [swiss, { ...phases[1], starter: "seeded" }];
  assert.equal(builderProblem(entries, setup), "");
  const body = builderBody(modes, entries, "input", setup);
  assert.deepEqual(body.phases[0], { kind: "swiss", rules: { rules_version: "x01-v1", start_score: 501 },
    best_of: 1, first_round: "seeded", starter: "seeded", win_target: 3, record_best_of: { "0-0": 3, "2-0": 5 } });
  const template = templateBody(modes, "Swiss", "input", setup);
  assert.equal(template.phases[0].loss_limit, undefined);
  assert.deepEqual(builderBody(modes, entries, "input", templatePhases(template)), body);
  assert.match(builderProblem(entries, [{ ...swiss, loss_limit: "0" }]), /1 bis 16/);
});
