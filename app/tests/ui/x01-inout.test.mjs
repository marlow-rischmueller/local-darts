import test from "node:test";
import assert from "node:assert/strict";
import { entriesFromConfig, matchBody, modeSummary, repeatBody, valuesFromConfig } from "../../src/localdarts/server/static/neu/model.js";

const mode = {
  form_id: "x01", rules_version: "x01-v1", summary: ["start_score", "out_rule"],
  fields: [
    { name: "start_score", default: 501, type: "integer" },
    { name: "in_rule", default: "STRAIGHT", choices: [{ value: "STRAIGHT", label: "Straight In" }, { value: "DOUBLE", label: "Double In" }] },
    { name: "out_rule", default: "DOUBLE", choices: [{ value: "DOUBLE", label: "Double Out" }, { value: "STRAIGHT", label: "Straight Out" }] },
  ],
};

test("X01-Regelabweichungen folgen den umsortierten Spielern", () => {
  const entries = [{ kind: "guest", name: "Ben", outRule: "STRAIGHT" },
    { kind: "guest", name: "Anna", inRule: "DOUBLE" }];
  const body = matchBody(mode, {}, entries);
  assert.deepEqual(body.in_rules, ["STRAIGHT", "DOUBLE"]);
  assert.deepEqual(body.out_rules, ["STRAIGHT", "DOUBLE"]);
  const changed = matchBody(mode, { in_rule: "DOUBLE", out_rule: "STRAIGHT" }, entries.toReversed());
  assert.equal(Object.hasOwn(changed, "in_rules"), false);
  assert.equal(Object.hasOwn(changed, "out_rules"), false);
});

test("Setup und Wiederholen stellen Teamregeln in Teamreihenfolge wieder her", () => {
  const config = {
    players: ["Ben", "Anna", "Cleo"],
    teams: [{ name: "Rot", players: ["Anna"] }, { name: "Blau", players: ["Ben", "Cleo"] }],
    in_rule: "STRAIGHT", out_rule: "DOUBLE", in_rules: ["DOUBLE", "STRAIGHT"], out_rules: ["DOUBLE", "STRAIGHT"],
  };
  const entries = entriesFromConfig(config);
  const body = matchBody(mode, valuesFromConfig(mode, config), entries, true, ["Rot", "Blau"]);
  assert.deepEqual(body.teams.map((team) => team.name), ["Blau", "Rot"]);
  assert.deepEqual(body.in_rules, ["STRAIGHT", "DOUBLE"]);
  assert.deepEqual(body.out_rules, ["STRAIGHT", "DOUBLE"]);
  const repeat = repeatBody(mode, config);
  assert.deepEqual(repeat.in_rules, ["DOUBLE", "STRAIGHT"]);
  assert.deepEqual(repeat.out_rules, ["DOUBLE", "STRAIGHT"]);
  assert.match(modeSummary(mode, config), /Rot[^·]*Double In/);
  assert.match(modeSummary(mode, config), /Blau[^·]*Straight Out/);
});
