import test from "node:test";
import assert from "node:assert/strict";
import { parseStartScore, startScoreOverrides } from "../../src/localdarts/server/static/modes/x01.js";

test("X01 accepts integer start scores at both limits", () => {
  for (const n of [2, 301, 501, 701, 100001]) {
    assert.equal(parseStartScore(n), n);
    assert.equal(parseStartScore(String(n)), n);
  }
  for (const value of [1, 100002, 2.5, "2.5", "", "2e0", true, null]) {
    assert.equal(parseStartScore(value), null);
  }
});

test("empty handicap fields inherit the common start", () => {
  assert.deepEqual(startScoreOverrides(["", "301"], 501), [501, 301]);
  assert.deepEqual(startScoreOverrides(["301", ""], 501), [301, 501]);
  assert.equal(startScoreOverrides(["", "501"], 501), undefined);
  assert.throws(() => startScoreOverrides(["2.5"], 501), /Startwert/);
});
