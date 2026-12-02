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
    { pair_id: 1, round: 3, seeds: [null, null], match_id: null, status: "waiting", winner: null, locked: false, result_changed: false },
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
  assert.deepEqual(rounds[2].pairs[0].sides.map((s) => s.name), ["Noch offen", "Noch offen"]);
  assert.deepEqual(bracketRounds({ pairings: [] }), []);
});

test("Kopfzeile und Listeneintrag", () => {
  assert.deepEqual(tournamentHeadline({ ...DATA, winner: 5 }), { text: "Turniersieger: E", tone: "ok" });
  assert.equal(tournamentHeadline({ ...DATA, status: "aborted" }).text, "Turnier abgebrochen");
  assert.equal(tournamentHeadline(DATA).text, "");
  const item = tournamentListLabel({ ...DATA, mode_name: "X01" });
  assert.equal(item.title, "X01 · 5 Teilnehmer");
  assert.equal(item.state, "Läuft");
});
