import test from "node:test";
import assert from "node:assert/strict";
import { parseStartScore, startScoreOverrides } from "../../src/localdarts/server/static/modes/x01.js";
import { matchBody, rematchBody } from "../../src/localdarts/server/static/neu/model.js";

const mode = { form_id: "x01", rules_version: "x01-v1", fields: [{ name: "start_score", default: 501, type: "integer" }] };

test("X01 accepts integer start scores at both limits", () => {
  for (const n of [2, 301, 501, 701, 100001]) {
    assert.equal(parseStartScore(n), n);
    assert.equal(parseStartScore(String(n)), n);
  }
  for (const value of [1, 100002, 2.5, "2.5", "", "2e0", true, null]) {
    assert.equal(parseStartScore(value), null);
  }
});

test("team handicap follows the team order and singles handicap follows rematch rotation", () => {
  const entries = [{ kind: "guest", name: "B", team: 1 }, { kind: "guest", name: "A", team: 0 }];
  const body = matchBody(mode, { start_score: 501, teamStartScores: { 0: 301, 1: 2 } }, entries, true);
  assert.deepEqual(body.teams.map((team) => team.name), ["Team B", "Team A"]);
  assert.deepEqual(body.start_scores, [2, 301]);
  const rematch = rematchBody(mode, { players: ["A", "B"], start_score: 501, start_scores: [501, 301] });
  assert.deepEqual(rematch.lineup.map((place) => place.guest_name), ["B", "A"]);
  assert.deepEqual(rematch.start_scores, [301, 501]);
});

test("empty handicap fields inherit the common start", () => {
  assert.deepEqual(startScoreOverrides(["", "301"], 501), [501, 301]);
  assert.deepEqual(startScoreOverrides(["301", ""], 501), [301, 501]);
  assert.equal(startScoreOverrides(["", "501"], 501), undefined);
  assert.throws(() => startScoreOverrides(["2.5"], 501), /Startwert/);
});
