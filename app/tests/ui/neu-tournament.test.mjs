// U-Neu Teil 2: Turnier (reine Logik: Prüfung der Aufstellung, Anfrage, Turnierbaum).
import test from "node:test";
import assert from "node:assert/strict";
import {
  tournamentProblem, tournamentBody, tournamentErrorText, bracketRounds, tournamentHeadline, tournamentListLabel,
  parseRoute, parentRoute,
} from "../../src/localdarts/server/static/neu/model.js";

const g = (name) => ({ kind: "guest", name });

test("Turnier-Adressen und Elternseite", () => {
  assert.deepEqual(parseRoute("#/turnier/neu"), { page: "turnier", id: "neu", sub: null, known: true });
  assert.equal(parentRoute(parseRoute("#/turnier/abc")), "#/turnier");
  assert.equal(parentRoute(parseRoute("#/turnier")), "#/start");
});

test("Aufstellung: 4 bis 8 Teilnehmer, Gastnamen nötig und verschieden", () => {
  assert.match(tournamentProblem([g("A"), g("B"), g("C")]), /mindestens 4/);
  assert.equal(tournamentProblem([g("A"), g("B"), g("C"), { kind: "profile", id: "p" }]), "");
  assert.match(tournamentProblem([g("A"), g("B"), g("C"), g(" ")]), /Gastname fehlt/);
  assert.match(tournamentProblem([g("A"), g("a"), g("C"), g("D")]), /verschieden/);
  assert.match(tournamentProblem(Array.from({ length: 9 }, (_, i) => g(`P${i}`))), /Höchstens 8/);
});

test("Anfrage wie bisherige Oberfläche: participants, seeding, rules mit Zahlenfeldern", () => {
  const mode = { rules_version: "x01-v1", fields: [{ name: "start_score", type: "integer", default: 501 }, { name: "out_rule", type: "string", default: "DOUBLE" }] };
  assert.deepEqual(tournamentBody(mode, { start_score: "301" }, [g(" Anna "), { kind: "profile", id: "p1" }], "random"), {
    participants: [{ guest_name: "Anna" }, { profile_id: "p1" }],
    seeding: "random",
    rules: { rules_version: "x01-v1", start_score: 301, out_rule: "DOUBLE" },
  });
  assert.equal(tournamentBody(mode, {}, [], "x").seeding, "input");
  assert.match(tournamentErrorText(422, { detail: "duplicate_players" }), /eigenen Namen/);
  assert.match(tournamentErrorText(422, {}), /prüfen/);
});

const DATA = {
  participants: [{ name: "A" }, { name: "B" }, { name: "C" }, { name: "D" }, { name: "E" }],
  pairings: [
    { pair_id: 4, round: 1, seeds: [1, null], match_id: null, status: "bye", winner: 1, locked: false, result_changed: false },
    { pair_id: 5, round: 1, seeds: [4, 5], match_id: "m5", status: "finished", winner: 5, locked: true, result_changed: false },
    { pair_id: 2, round: 2, seeds: [1, 5], match_id: "m2", status: "running", winner: null, locked: false, result_changed: false },
    { pair_id: 3, round: 2, seeds: [null, null], status: "waiting" },
    { pair_id: 1, round: 3, seeds: [null, null], status: "waiting", sources: [[2, "winner"], [3, "winner"]] },
  ],
  status: "active", winner: null, next_pairing_id: 2,
};

test("Turnierbaum: Rundennamen, Freilos, Sieger, festgeschriebene Plätze, Partie nur wenn nicht laufend", () => {
  const rounds = bracketRounds(DATA);
  assert.deepEqual(rounds.map((r) => r.label), ["Viertelfinale", "Halbfinale", "Finale"]);
  const [bye, played] = rounds[0].pairs;
  assert.deepEqual(bye.sides.map((s) => s.name), ["A", "Freilos"]);
  assert.equal(bye.sides[0].winner, true);
  assert.equal(played.sides[1].winner, true);
  assert.match(played.note, /festgeschrieben/);
  assert.equal(played.matchId, "m5");
  assert.equal(rounds[1].pairs[0].matchId, null);
  assert.equal(rounds[1].pairs[0].next, true);
  assert.deepEqual(rounds[2].pairs[0].sides.map((s) => s.name), ["Sieger HF1", "Sieger HF2"]);
  assert.deepEqual(bracketRounds({ pairings: [] }), []);
});

for (const [size, upperRounds, lowerRounds] of [
  [4, [[2, 3], [1]], [[17], [18]]],
  [8, [[4, 5, 6, 7], [2, 3], [1]], [[17, 18], [19, 20], [21], [22]]],
  [16, [[8, 9, 10, 11, 12, 13, 14, 15], [4, 5, 6, 7], [2, 3], [1]],
    [[17, 18, 19, 20], [21, 22, 23, 24], [25, 26], [27, 28], [29], [30]]],
]) {
  for (const double of [false, true]) {
    test(`Kürzel und Zubringer für ${size} Spieler (${double ? "DE" : "SE"})`, () => {
      const pairings = [];
      const add = (pair_id, round, bracket, sources = []) => pairings.push({
        pair_id, round, bracket, sources, seeds: [null, null], status: "waiting", best_of: 1,
      });
      upperRounds.forEach((ids, i) => ids.forEach((id) => add(id, i + 1, double ? "winner" : undefined,
        i ? [[2 * id, "winner"], [2 * id + 1, "winner"]] : [])));
      const [firstLower] = lowerRounds[0];
      const [, lowerSecond] = lowerRounds;
      const lastLower = lowerRounds.at(-1)[0];
      if (double) {
        lowerRounds.forEach((ids, i) => ids.forEach((id, j) => {
          const sources = i === 0 ? upperRounds[0].slice(2 * j, 2 * j + 2).map((src) => [src, "loser"])
            : i === 1 ? [[lowerRounds[0][j], "winner"], [upperRounds[1][ids.length === 1 ? j : j ^ 1], "loser"]]
            : [];
          add(id, i + 1, "loser", sources);
        }));
        add(31, 1, "final", [[1, "winner"], [lastLower, "winner"]]);
      }
      const rounds = bracketRounds({ pairings });
      const pairs = new Map(rounds.flatMap((r) => r.pairs.map((p) => [p.id, p])));
      const names = (id) => pairs.get(id).sides.map((s) => s.name);
      assert.deepEqual(rounds.filter((r) => r.bracket === "winner").map((r) => r.pairs.map((p) => p.code)),
        upperRounds.map((ids, i) => {
          const prefix = ["", "HF", "VF", "AF"][upperRounds.length - i - 1];
          return ids.length === 1 ? [double ? "WF" : "F"] : ids.map((_, j) => prefix + (j + 1));
        }));
      assert.deepEqual(names(1), ["Sieger HF1", "Sieger HF2"]);
      if (double) {
        const firstPrefix = { 4: "HF", 8: "VF", 16: "AF" }[size];
        const crossed = { 4: "WF", 8: "HF2", 16: "VF2" }[size];
        const lower = rounds.filter((r) => r.bracket === "loser").flatMap((r) => r.pairs.map((p) => p.code));
        assert.deepEqual(lower, [...Array.from({ length: size - 3 }, (_, i) => `L${i + 1}`), "LF"]);
        assert.deepEqual(names(firstLower), [`Verlierer ${firstPrefix}1`, `Verlierer ${firstPrefix}2`]);
        assert.deepEqual(names(lowerSecond[0]), ["Sieger L1", `Verlierer ${crossed}`]);
        assert.equal(pairs.get(31).code, "GF");
        assert.deepEqual(names(31), ["Sieger WF", "Sieger LF"]);
      }
    });
  }
}

test("Kopfzeile und Listeneintrag", () => {
  assert.deepEqual(tournamentHeadline({ ...DATA, winner: 5 }), { text: "Turniersieger: E", tone: "ok" });
  assert.equal(tournamentHeadline({ ...DATA, status: "aborted" }).text, "Turnier abgebrochen");
  assert.equal(tournamentHeadline(DATA).text, "");
  const item = tournamentListLabel({ ...DATA, mode_name: "X01" });
  assert.equal(item.title, "X01 · 5 Teilnehmer");
  assert.equal(item.state, "Läuft");
});
