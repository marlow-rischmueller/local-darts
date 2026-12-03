// U-Neu Teil 3: Ausbullen mit Kamera (bull-off-v1) – Aufstellung, Rückabbildung des Ergebnisses, Anzeige (reine Logik).
import test from "node:test";
import assert from "node:assert/strict";
import { cameraBullOffBody, cameraBullOrder, bullOffView, applyBullOrder, matchBody } from "../../src/localdarts/server/static/neu/model.js";
import { canCorrectPosition } from "../../src/localdarts/server/static/neu/gameview.js";

const profiles = new Map([["p1", { name: "Anna" }]]);
const entries = [{ kind: "profile", id: "p1" }, { kind: "guest", name: "Ben" }, { kind: "bot", level: 50 }, { kind: "ghost", id: "p1", legs: 2 }];

test("Kamera-Ausbullen: Bots und Ghosts stehen als Gast mit ihrem Namen in der Aufstellung", () => {
  assert.deepEqual(cameraBullOffBody(entries, false, [], profiles), {
    rules_version: "bull-off-v1",
    lineup: [{ slot: 1, profile_id: "p1" }, { slot: 2, guest_name: "Ben" }, { slot: 3, guest_name: "Bot 50" }, { slot: 4, guest_name: "Ghost von Anna" }],
  });
  const teams = [{ kind: "guest", name: "A", team: 1 }, { kind: "guest", name: "B", team: 0 }, { kind: "guest", name: "C", team: 1 }];
  assert.deepEqual(cameraBullOffBody(teams, true, ["", "Pfeile"]).teams, [{ name: "Pfeile", players: [1, 3] }, { name: "Team A", players: [2] }]);
});

test("Kamera-Ausbullen: Server-Reihenfolge (Namen) wird auf die Aufstellung abgebildet", () => {
  const players = ["Anna", "Ben", "Bot 50", "Ghost von Anna"];
  const ids = cameraBullOrder(["Bot 50", "Anna", "Ghost von Anna", "Ben"], { players, entries });
  assert.deepEqual(ids, [2, 0, 3, 1]);
  const ordered = applyBullOrder(entries, ids, false);
  const mode = { rules_version: "x01-v1", fields: [] };
  // Bot und Ghost bleiben im eigentlichen Spiel Bot und Ghost.
  assert.deepEqual(matchBody(mode, {}, ordered).lineup, [{ slot: 1, bot_level: 50 }, { slot: 2, profile_id: "p1" },
    { slot: 3, ghost_profile_id: "p1", ghost_legs: 2 }, { slot: 4, guest_name: "Ben" }]);
  assert.equal(cameraBullOrder(["Anna", "Ben"], { players, entries }), null, "unvollständig");
  assert.equal(cameraBullOrder(["Anna", "Anna", "Ben", "Bot 50"], { players, entries }), null, "doppelt");
  assert.equal(cameraBullOrder(["X", "Anna", "Ben", "Bot 50"], { players, entries }), null, "unbekannt");
});

test("Kamera-Ausbullen: Teams werden über ihren Namen zugeordnet", () => {
  const teamEntries = [{ kind: "guest", name: "A", team: 0 }, { kind: "guest", name: "B", team: 1 }, { kind: "guest", name: "C", team: 0 }];
  const ids = cameraBullOrder(["Pfeile", "Team A"], { entries: teamEntries, teams: true, teamNames: ["", "Pfeile"] });
  assert.deepEqual(ids, [1, 0]);
  assert.deepEqual(applyBullOrder(teamEntries, ids, true).map((e) => e.name), ["B", "A", "C"]);
});

function bullState(overrides = {}, bull = {}) {
  return {
    status: "LAEUFT", current_player: "Anna", teams: null, mode: "AUTOMATIK_FREI",
    presentation: { can_correct_finished: true, bull_off: { distance_mm: null, position_missing: false, throwers: [], rethrow: false, ranking: [], order: [], ...bull } },
    ...overrides,
  };
}

test("Kamera-Ausbullen: Anzeige nennt Werfer, Abstand und Rangliste im Klartext", () => {
  assert.equal(bullOffView({ presentation: {} }), null);
  let v = bullOffView(bullState({}, { distance_mm: 12.345 }));
  assert.equal(v.turn, "Anna ist dran");
  assert.equal(v.distance, "Abstand zum Bull: 12,35 mm");
  assert.equal(v.done, false);
  v = bullOffView(bullState({ current_player: "Ben" }, { rethrow: true, throwers: ["Anna", "Ben"],
    ranking: [[{ name: "Anna", segment: "D25", distance_mm: 3 }, { name: "Ben", segment: "D25", distance_mm: 5 }], [{ name: "Cem", segment: "S20", distance_mm: 40 }]] }));
  assert.equal(v.turn, "Nachwurf: Anna, Ben · Ben ist dran");
  assert.deepEqual(v.ranking.map((r) => [r.rank, r.tie]), [[1, true], [3, false]]);
  assert.equal(v.ranking[0].text, "Anna · Bull · 3 mm / Ben · Bull · 5 mm");
  v = bullOffView(bullState({ status: "BEENDET" }, { order: ["Ben", "Anna"] }));
  assert.equal(v.turn, "");
  assert.equal(v.done, true);
  const teamTurn = bullOffView(bullState({ current_player: "Cem", teams: [{ name: "Team B", players: ["Ben", "Cem"] }] }));
  assert.equal(teamTurn.turn, "Team B ist dran");
});

test("Kamera-Ausbullen: Position bleibt nach dem Ende korrigierbar, Pause sperrt", () => {
  assert.equal(canCorrectPosition(bullState({ status: "BEENDET", phase: "FINAL" })), true);
  assert.equal(canCorrectPosition(bullState({ status: "BEENDET", phase: "FINAL", mode: "PAUSE" })), false);
  assert.equal(canCorrectPosition({ status: "BEENDET", mode: "AUTOMATIK_FREI", presentation: {} }), false);
  assert.equal(canCorrectPosition(bullState({ status: "ABGEBROCHEN" })), false);
});
