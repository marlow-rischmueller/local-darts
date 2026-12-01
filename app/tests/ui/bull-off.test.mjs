import assert from "node:assert/strict";
import test from "node:test";
import { orderBullOffLineup, rankBullRound } from "../../src/localdarts/server/static/bull-off.js";

test("Bull kommt vor Outer Bull, danach behalten Fehldarts ihre Reihenfolge", () => {
  const order = [1, 2, 3, 4];
  const scores = new Map([[1, 0], [2, 1], [3, 0], [4, 2]]);
  assert.deepEqual(rankBullRound(order, order, scores), { order: [4, 2, 1, 3], tied: [] });
  assert.deepEqual(order, [1, 2, 3, 4]);
});

test("Nur die Spitze wiederholt, bis ein Sieger feststeht", () => {
  let order = [1, 2, 3, 4];
  let tied = order;
  ({ order, tied } = rankBullRound(order, tied, new Map([[1, 2], [2, 1], [3, 2], [4, 2]])));
  assert.deepEqual(order, [1, 3, 4, 2]);
  assert.deepEqual(tied, [1, 3, 4]);
  ({ order, tied } = rankBullRound(order, tied, new Map([[1, 1], [3, 0], [4, 1]])));
  assert.deepEqual(order, [1, 4, 3, 2]);
  assert.deepEqual(tied, [1, 4]);
  for (let round = 0; round < 10; round += 1) {
    ({ order, tied } = rankBullRound(order, tied, new Map([[1, 0], [4, 0]])));
    assert.deepEqual(tied, [1, 4]);
  }
  assert.deepEqual(rankBullRound(order, tied, new Map([[1, 0], [4, 2]])), {
    order: [4, 1, 3, 2], tied: [],
  });
});

test("Abstandsränge lassen sich mit stabilen Gleichständen auswerten", () => {
  const order = ["Team A", "Team B", "Team C", "Team D"];
  const scores = new Map([["Team D", 4], ["Team B", 4], ["Team C", 3], ["Team A", 3]]);
  assert.deepEqual(rankBullRound(order, order, scores), {
    order: ["Team B", "Team D", "Team A", "Team C"], tied: ["Team B", "Team D"],
  });
});

test("Die Einzelaufstellung folgt dem Rang und behält ihre Zuordnung zum Formular", () => {
  const places = [{ slot: 1, guest_name: "Anna" }, { slot: 3, profile_id: "ben" }];
  assert.deepEqual(orderBullOffLineup({ places }, [3, 1]).places, [places[1], places[0]]);
  assert.deepEqual(places.map(({ slot }) => slot), [1, 3]);
});

test("Teams wechseln als Einheit mitsamt der bestehenden Mitgliederreihenfolge", () => {
  const places = [{ slot: 1, profile_id: "anna" }, { slot: 2, guest_name: "Ben" },
    { slot: 5, guest_name: "Cem" }];
  const teams = [{ name: "Team A", players: [1, 5] }, { name: "Team B", players: [2] }];
  assert.deepEqual(orderBullOffLineup({ places, teams }, ["Team B", "Team A"]), {
    places, teams: [teams[1], teams[0]],
  });
  assert.deepEqual(teams.map(({ name }) => name), ["Team A", "Team B"]);
});
