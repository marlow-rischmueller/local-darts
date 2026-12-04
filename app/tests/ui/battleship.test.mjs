import test from "node:test";
import assert from "node:assert/strict";
import { battleshipFields, battleshipBoards, battleshipLegend, resultCorrection } from "../../src/localdarts/server/static/neu/arcade.js";

test("Zielflotten zeigen nur bekannte Felder und benennen versenkte Schiffe", () => {
  const ben = { owner: "Ben", fields: [
    { segment: 14, stage: 1, status: "hit" },
    { segment: 16, stage: 0, status: "sighted" },
    { segment: 16, stage: 3, status: "water" },
    { segment: 10, stage: 2, status: "sunk" },
    { segment: 6, stage: 4, status: "revealed" },
  ], sunk: ["Zerstörer"] };
  const markup = battleshipFields(ben);
  for (const status of ["hit", "sighted", "water", "sunk", "revealed"]) {
    assert.match(markup, new RegExp(`<path[^>]+data-fleet-status="${status}"`));
  }
  assert.equal((markup.match(/<path/g) ?? []).length, 5);
  const fleets = [ben, { owner: "<Anna>", fields: [], sunk: [] }];
  assert.match(battleshipBoards(fleets), /Flotte Ben.*Zerstörer versenkt/s);
  assert.match(battleshipBoards(fleets, "Ben"), /Flotte &lt;Anna&gt;/);
  assert.doesNotMatch(battleshipBoards(fleets, "Ben"), /Zerstörer/);
  assert.match(battleshipLegend(fleets), /Schiff gesichtet/);
  assert.equal(battleshipLegend(fleets.slice(1)), "");
});

test("Bei Einfach kann ein beendetes Spiel ebenfalls korrigiert werden", () => {
  assert.match(resultCorrection({
    status: "BEENDET", session_active: true, match_id: "flotte",
    presentation: { can_correct_finished: true, show_result_correction: true, split_single_rings: false },
    darts: [{ visit_id: "v0001", player: "Anna" }],
  }), /Darts korrigieren/);
});
