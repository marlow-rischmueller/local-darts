// U-Neu: reine Logik der neuen Oberfläche (Adressen, Katalog, Aufstellung, Best of, Zeiträume).
import test from "node:test";
import assert from "node:assert/strict";
import {
  parseRoute, routeHash, parentRoute, groupModes, categoryOf, modeTldr, modeTeaser, bestOf, lineupProblem, matchBody,
  entriesFromConfig, repeatBody, startGroups, cricketVariants, variantLabel, replacesHistory, deadTargets, moveItem, startErrorText, periodParam, niceTicks, modeSummary, metricText, compareRows, durationText, teamsFor, maxPlayers,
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

test("Elternseiten aller Routen und Herkunft der System-Reiter", () => {
  for (const [hash, parent] of [
    ["#/setup/x01", "#/start"], ["#/spiel/m1", "#/start"], ["#/spiel/m1/v0001", "#/sieg/m1"],
    ["#/sieg/m1", "#/start"], ["#/profile", "#/start"], ["#/profile/p1", "#/profile"],
    ["#/turnier", "#/start"], ["#/turnier/neu", "#/turnier"], ["#/turnier/t1", "#/turnier"],
    ["#/system", "#/start"], ["#/system/service/m1", "#/system/service"],
  ]) assert.equal(parentRoute(parseRoute(hash)), parent, hash);
  for (const tab of ["sicherungen", "kameras", "kalibrierung", "service", "beenden"]) {
    assert.equal(parentRoute(parseRoute(`#/system/${tab}`)), "#/start");
    assert.equal(parentRoute(parseRoute(`#/system/${tab}`), "#/spiel/m1"), "#/spiel/m1");
    assert.equal(parentRoute(parseRoute(`#/system/${tab}/m1`), "#/spiel/m1"), `#/system/${tab}`);
  }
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

test("Letztes Spiel wiederholen: Regeln und Reihenfolge aus der Konfiguration", () => {
  const config = { start_score: 301, out_rule: "DOUBLE", legs_to_win_set: 2, sets_to_win_match: 1, players: ["Anna", "Tom", "Bot 60"],
    profiles: { Anna: "pa" }, bots: { "Bot 60": { level: 60 } } };
  assert.deepEqual(entriesFromConfig(config), [{ kind: "profile", id: "pa" }, { kind: "guest", name: "Tom" }, { kind: "bot", level: 60 }]);
  const body = repeatBody(X01, config);
  assert.deepEqual(body.lineup.map((p) => Object.keys(p)[1]), ["profile_id", "guest_name", "bot_level"]);
  assert.equal(body.legs_to_win_set, 2);
  const teams = repeatBody(X01, { ...config, players: ["Anna", "Tom"], bots: {}, teams: [{ name: "A", players: ["Anna"] }, { name: "B", players: ["Tom"] }] });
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

test("Zeitraum → STAT2-period, Achsenteilung rund", () => {
  assert.equal(periodParam("all"), "period=all");
  assert.equal(periodParam("365d"), "period=365d");
  assert.equal(periodParam("quatsch"), "period=all");
  assert.deepEqual(niceTicks(41, 79), [40, 50, 60, 70, 80]);
  assert.ok(niceTicks(50, 50).length >= 2);
});

test("Kurzbeschreibung der Optionen", () => {
  assert.equal(modeSummary(X01, { start_score: 301, out_rule: "DOUBLE" }), "301 · Double Out");
});

test("Kennzahlen nach Einheit; fehlend nie als 0", () => {
  assert.equal(metricText(0.5, "Anteil 0-1"), "50 %");
  assert.equal(metricText(null, "Anteil 0-1"), "–");
  assert.equal(metricText(105.333, "Punkte"), "105,33");
  assert.equal(metricText(121, "Punkte"), "121");
  assert.equal(durationText(3725), "1 h 2 min");
  assert.equal(metricText(42, "Sekunden"), "42 s");
});

test("Vergleich: bester Wert nur eindeutig und nach Richtung", () => {
  const rows = compareRows({
    metrics: [{ key: "average", label: "Avg", unit: "Punkte", better: "higher" }, { key: "best_leg_darts", label: "Bestes Leg", unit: "Darts", better: "lower" },
      { key: "count_180", label: "180er", unit: "Aufnahmen", better: "higher" }, { key: "playtime_s", label: "Zeit", unit: "Sekunden", better: null }],
    profiles: [{ metrics: { average: 60, best_leg_darts: 15, count_180: 1, playtime_s: 10 } }, { metrics: { average: 70.5, best_leg_darts: null, count_180: 1, playtime_s: 20 } }],
  });
  assert.deepEqual(rows[0].cells.map((c) => c.best), [false, true]);
  assert.deepEqual(rows[1].cells.map((c) => c.text), ["15", "–"]);
  assert.deepEqual(rows[1].cells.map((c) => c.best), [false, false]);
  assert.deepEqual(rows[2].cells.map((c) => c.best), [false, false]);
  assert.deepEqual(rows[3].cells.map((c) => c.best), [false, false]);
});

test("Teams: bis 4 Teams zu je 2, Startanfrage mit Plätzen, Konfiguration rundläuft", () => {
  const e = (team, id) => ({ kind: "profile", id, team });
  assert.match(lineupProblem([e(0, "a"), e(0, "b")], X01, true), /zwei Teams/);
  assert.match(lineupProblem([e(0, "a"), e(0, "b"), e(0, "c"), e(1, "d")], X01, true), /zwei Spieler je Team/);
  assert.equal(lineupProblem([e(1, "a"), e(0, "b"), e(1, "c"), e(0, "d"), e(2, "e")], X01, true), "");
  assert.match(lineupProblem(Array.from({ length: 5 }, (_, i) => e(i % 2, `p${i}`)), X01, false), /Höchstens 4/);
  assert.deepEqual(teamsFor([e(1, "a"), e(0, "b"), e(1, "c")]), [{ name: "Team B", players: [1, 3] }, { name: "Team A", players: [2] }]);
  const body = matchBody(X01, {}, [e(0, "a"), e(1, "b")], true);
  assert.deepEqual(body.teams, [{ name: "Team A", players: [1] }, { name: "Team B", players: [2] }]);
  assert.equal(matchBody(X01, {}, [e(0, "a")]).teams, undefined);
  const config = { players: ["Anna", "Ben"], profiles: { Anna: "pa", Ben: "pb" }, teams: [{ name: "Rot", players: ["Anna"] }, { name: "Blau", players: ["Ben"] }] };
  assert.deepEqual(entriesFromConfig(config), [{ kind: "profile", id: "pa", team: 0 }, { kind: "profile", id: "pb", team: 1 }]);
});

test("F3.11 C: Höchstzahl je Modus wie der Server, mit Bot/Ghost 4, Teams 8", () => {
  const big = { ...X01, max_players: 16 };
  const guests = (n) => Array.from({ length: n }, (_, i) => ({ kind: "guest", name: `G${i}` }));
  assert.equal(maxPlayers(false, big), 16);
  assert.equal(maxPlayers(true, big), 8);
  assert.equal(maxPlayers(false, X01), 4);
  assert.equal(lineupProblem(guests(16), big), "");
  assert.match(lineupProblem(guests(17), big), /Höchstens 16 Spieler\./);
  assert.match(lineupProblem([...guests(4), { kind: "bot", level: 50 }], big), /Höchstens 4 Spieler mit Bot oder Ghost/);
  assert.equal(lineupProblem([...guests(3), { kind: "bot", level: 50 }], big), "");
});

const VARIANTS = ["cricket-standard", "cricket-cut-throat", "cricket-no-score", "cricket-tactics", "cricket-random", "cricket-hidden"]
  .map((form_id) => ({ form_id, rules_version: `${form_id}-v1`, name: form_id === "cricket-standard" ? "Cricket Standard"
    : `Cricket ${{ "cricket-cut-throat": "Cut-Throat", "cricket-no-score": "No Score", "cricket-tactics": "Tactics", "cricket-random": "Random", "cricket-hidden": "Hidden" }[form_id]}` }));

test("U1 Startseite: Cricket nur als eine Kachel, Varianten im Setup wählbar", () => {
  const groups = startGroups([X01, ...VARIANTS, { form_id: "bobs-27", rules_version: "bobs-27-v1" }]);
  const cricket = groups.find((g) => g.key === "cricket");
  assert.deepEqual(cricket.modes.map((m) => [m.form_id, m.name]), [["cricket-standard", "Cricket"]]);
  assert.deepEqual(groups.map((g) => g.key), ["x01", "cricket", "training"]);
  assert.equal(cricketVariants([X01, ...VARIANTS]).length, 6);
  assert.deepEqual(VARIANTS.map(variantLabel), ["Standard", "Cut-Throat", "No Score", "Tactics", "Random", "Hidden"]);
  assert.equal(groupModes(VARIANTS)[0].modes.length, 6); // Katalog selbst bleibt unverändert
});

test("U5 Verlauf: nur Wechsel innerhalb der System-Seiten ersetzt den Eintrag", () => {
  const to = (h) => parseRoute(h);
  assert.equal(replacesHistory(to("#/system/anzeige"), to("#/system/sicherungen")), true);
  assert.equal(replacesHistory(to("#/system"), to("#/system/service/abc")), true);
  assert.equal(replacesHistory(to("#/spiel/abc"), to("#/system/service/abc")), false); // Eintritt aus dem Spiel bleibt ein Eintrag
  assert.equal(replacesHistory(to("#/system"), to("#/start")), false);
  assert.equal(replacesHistory(to("#/start"), to("#/system")), false);
});

test("U6 Cricket: Zahl ist tot, wenn alle Spieler sie geschlossen haben", () => {
  const p = (...m) => ({ marks: m.map((marks, i) => ({ label: String(15 + i), marks })) });
  assert.deepEqual([...deadTargets([p(3, 3, 1), p(3, 2, 3), p(4, 3, 0)])], ["15"]);
  assert.deepEqual([...deadTargets([p(3, 3), p(3, 3)])], ["15", "16"]);
  assert.equal(deadTargets([p(3), p(2)]).size, 0);
  assert.equal(deadTargets([p(3)]).size, 0); // ein einzelner Spieler: nie „tot“
  assert.equal(deadTargets([{ marks: [{ label: "?", marks: null }] }, { marks: [{ label: "?", marks: null }] }]).size, 0);
  assert.equal(deadTargets([{ marks: null }, { marks: null }]).size, 0);
});
