// U-Neu: reine Logik der neuen Oberfläche (Adressen, Katalog, Aufstellung, Best of, Revanche, Zeiträume).
import test from "node:test";
import assert from "node:assert/strict";
import {
  parseRoute, routeHash, parentRoute, groupModes, categoryOf, modeTldr, modeTeaser, bestOf, lineupProblem, matchBody,
  entriesFromConfig, rematchBody, moveItem, startErrorText, periodQuery, niceTicks, modeSummary,
} from "../../src/localdarts/server/static/neu/model.js";

const X01 = {
  rules_version: "x01-v1", form_id: "x01", name: "X01", bots: true, minimum_players: 1, summary: ["start_score", "out_rule"],
  fields: [
    { name: "start_score", label: "Startwert", type: "integer", default: 501, choices: [{ value: 301, label: "301" }, { value: 501, label: "501" }, { value: 701, label: "701" }] },
    { name: "out_rule", label: "Out", type: "string", default: "DOUBLE", choices: [{ value: "DOUBLE", label: "Double Out" }, { value: "SINGLE", label: "Single Out" }] },
    { name: "legs_to_win_set", label: "Legs je Set", type: "integer", default: 1, minimum: 1, maximum: 9 },
    { name: "sets_to_win_match", label: "Sets", type: "integer", default: 1, minimum: 1, maximum: 9 },
  ],
};
const CRICKET = { rules_version: "cricket-v1", form_id: "cricket", name: "Cricket Standard", bots: false, minimum_players: 2, fields: [],
  help_sections: [{ title: "Ablauf", text: "Zwei bis vier Einzelspieler werfen reihum. 15 bis 20 und Bull sind die Ziele." },
    { title: "Marks", text: "Drei Marks schließen eine Zahl. Danach bringt sie Punkte." }] };

test("Adressen: Hash ↔ Seite, unbekannte Adressen landen auf Start", () => {
  assert.deepEqual(parseRoute("#/spiel/abc"), { page: "spiel", id: "abc", sub: null, known: true });
  assert.deepEqual(parseRoute("#/profile/p1/30d"), { page: "profile", id: "p1", sub: "30d", known: true });
  assert.deepEqual(parseRoute(""), { page: "start", id: null, sub: null, known: true });
  assert.equal(parseRoute("#/gibtsnicht/1").page, "start");
  assert.equal(parseRoute("#/gibtsnicht/1").known, false);
  assert.equal(routeHash("setup", "x01"), "#/setup/x01");
  assert.equal(routeHash("profile", "a b"), "#/profile/a%20b");
  assert.equal(parseRoute(routeHash("profile", "a b")).id, "a b");
  assert.equal(routeHash("start"), "#/start");
});

test("Elternseite für direkt aufgerufene Adressen", () => {
  assert.equal(parentRoute(parseRoute("#/profile/p1")), "#/profile");
  assert.equal(parentRoute(parseRoute("#/system/beenden")), "#/system");
  assert.equal(parentRoute(parseRoute("#/setup/x01")), "#/start");
});

test("Katalog: Kategorien in fester Reihenfolge, Ausbullen ausgeblendet", () => {
  const modes = [CRICKET, X01, { form_id: "bobs-27", rules_version: "bobs-27-v1" }, { form_id: "killer", rules_version: "killer-v1" },
    { form_id: "bull-off", rules_version: "bull-off-v1" }, { form_id: "neu-irgendwas", rules_version: "n-v1" }];
  const groups = groupModes(modes);
  assert.deepEqual(groups.map((g) => g.key), ["x01", "cricket", "training", "party", "other"]);
  assert.equal(groups.flatMap((g) => g.modes).length, 5);
  assert.equal(categoryOf({ form_id: "cricket-hidden" }), "cricket");
});

test("Kurzregel: X01 nach Optionen, Cricket mit unterscheidendem Satz", () => {
  assert.match(modeTldr(X01, { start_score: 301, out_rule: "DOUBLE" }), /^Von 301 genau auf 0/);
  assert.match(modeTldr(X01, { start_score: 301, out_rule: "DOUBLE" }), /Double/);
  assert.match(modeTldr(CRICKET), /Drei Marks/);
  assert.equal(modeTeaser(CRICKET), "Drei Marks schließen eine Zahl.");
});

test("Best of: Erster mit n Legs/Sets", () => {
  assert.equal(bestOf({ legs_to_win_set: 1, sets_to_win_match: 1 }).active, false);
  assert.deepEqual(bestOf({ legs_to_win_set: 3, sets_to_win_match: 1 }).text, "Best of 5 Legs");
  const sets = bestOf({ legs_to_win_set: 3, sets_to_win_match: 2 });
  assert.equal(sets.showSets, true);
  assert.equal(sets.text, "Best of 3 Sets · je Set Best of 5 Legs");
  assert.equal(bestOf(null).active, false);
});

test("Aufstellung: Mindestzahl, Gastnamen, Bots nur wo erlaubt", () => {
  assert.equal(lineupProblem([], X01), "Bitte Spieler hinzufügen.");
  assert.match(lineupProblem([{ kind: "profile", id: "a" }], CRICKET), /mindestens 2/);
  assert.match(lineupProblem([{ kind: "guest", name: " " }], X01), /Gastname fehlt/);
  assert.match(lineupProblem([{ kind: "guest", name: "Tom" }, { kind: "guest", name: "tom " }], X01), /verschieden/);
  assert.match(lineupProblem([{ kind: "bot", level: 50 }, { kind: "profile", id: "a" }], CRICKET), /keine Bots/);
  assert.equal(lineupProblem([{ kind: "bot", level: 50 }, { kind: "profile", id: "a" }], X01), "");
});

test("Startanfrage über die bestehende API-Form", () => {
  const body = matchBody(X01, { start_score: "301" }, [{ kind: "profile", id: "p1" }, { kind: "guest", name: "Tom" },
    { kind: "bot", level: 60 }, { kind: "ghost", id: "p1", legs: 5 }]);
  assert.equal(body.rules_version, "x01-v1");
  assert.equal(body.start_score, 301);
  assert.equal(body.out_rule, "DOUBLE");
  assert.deepEqual(body.lineup, [{ slot: 1, profile_id: "p1" }, { slot: 2, guest_name: "Tom" }, { slot: 3, bot_level: 60 },
    { slot: 4, ghost_profile_id: "p1", ghost_legs: 5 }]);
});

test("Revanche: gleiche Regeln, Startreihenfolge rotiert; Teams behalten Reihenfolge", () => {
  const config = { start_score: 301, out_rule: "DOUBLE", legs_to_win_set: 2, sets_to_win_match: 1, players: ["Anna", "Tom", "Bot 60"],
    profiles: { Anna: "pa" }, bots: { "Bot 60": { level: 60 } } };
  assert.deepEqual(entriesFromConfig(config), [{ kind: "profile", id: "pa" }, { kind: "guest", name: "Tom" }, { kind: "bot", level: 60 }]);
  const body = rematchBody(X01, config);
  assert.deepEqual(body.lineup.map((p) => Object.keys(p)[1]), ["guest_name", "bot_level", "profile_id"]);
  assert.equal(body.legs_to_win_set, 2);
  const teams = rematchBody(X01, { ...config, players: ["Anna", "Tom"], bots: {}, teams: [{ name: "A", players: ["Anna"] }, { name: "B", players: ["Tom"] }] });
  assert.deepEqual(teams.teams, [{ name: "A", players: [1] }, { name: "B", players: [2] }]);
  assert.equal(teams.lineup[0].profile_id, "pa");
});

test("Ghost aus Konfiguration", () => {
  assert.deepEqual(entriesFromConfig({ players: ["G"], bots: { G: { profile_id: "pa", limit: 3 } } }), [{ kind: "ghost", id: "pa", legs: 3 }]);
});

test("Reihenfolge verschieben bleibt in Grenzen", () => {
  assert.deepEqual(moveItem([1, 2, 3], 0, 1), [2, 1, 3]);
  assert.deepEqual(moveItem([1, 2, 3], 0, -1), [1, 2, 3]);
});

test("Startfehler in Klartext, Kalibrierkonflikt mit Servertext", () => {
  assert.equal(startErrorText(409, { detail: "calibration_in_progress", message: "Kalibrierung läuft." }), "Kalibrierung läuft.");
  assert.match(startErrorText(409, { detail: "calibration_in_progress" }), /Kalibrierauftrag/);
  assert.match(startErrorText(503, {}), /nicht gespeichert/);
  assert.match(startErrorText(422, { detail: "duplicate_players" }), /verschieden/);
});

test("Zeitraum → from-Parameter, Achsenteilung rund", () => {
  const now = new Date(2026, 11, 3, 7, 0);
  assert.equal(periodQuery("all", now), "");
  assert.equal(periodQuery("7d", now), "from=2026-11-27");
  assert.equal(periodQuery("30d", now), "from=2026-11-04");
  assert.deepEqual(niceTicks(41, 79), [40, 50, 60, 70, 80]);
  assert.ok(niceTicks(50, 50).length >= 2);
});

test("Kurzbeschreibung der Optionen", () => {
  assert.equal(modeSummary(X01, { start_score: 301, out_rule: "DOUBLE" }), "301 · Double Out");
});
