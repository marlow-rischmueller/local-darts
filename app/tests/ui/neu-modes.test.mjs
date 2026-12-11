// U-Neu Teil 2: Ausbullen ohne Kamera, Cricket-Marks, Teamnamen, Ghost-Legs, Siegseite je Modus (reine Logik).
import test from "node:test";
import assert from "node:assert/strict";
import {
  bullStart, bullMethod, bullHit, bullDistance, bullRepeat, bullNextHit, bullRemaining, applyBullOrder,
  cricketMarks, markSymbol, finalRows, teamsFor, teamName, teamNameProblem, matchBody, teamNamesFromConfig, modeSummary,
  placeFor, entriesFromConfig, GHOST_LEGS, repeatBody,
} from "../../src/localdarts/server/static/neu/model.js";
import { rankBullRound } from "../../src/localdarts/server/static/bull-off.js";

test("Cricket ohne Limit bleibt beim Spielstart, bei der Wiederholung und in der Zusammenfassung erhalten", () => {
  const mode = {
    name: "Cricket Standard", rules_version: "cricket-standard-v1", summary: ["rounds"],
    fields: [{ name: "rounds", label: "Rundenlimit", default: 20, type: "integer", none_label: "Kein Limit" }],
  };
  const config = { players: ["A", "B"], rounds: null };
  assert.equal(matchBody(mode, { rounds: null }, []).rounds, null);
  assert.equal(matchBody(mode, {}, []).rounds, 20);
  assert.equal(repeatBody(mode, config).rounds, null);
  assert.equal(modeSummary(mode, config), "Kein Limit");
  assert.equal(modeSummary(mode, { rounds: 5 }), "5 Rundenlimit");
});

test("Ausbullen nach Treffer: Reihenfolge nach Rang, Gleichstand an der Spitze wird nur unter den Führenden wiederholt", () => {
  let s = bullMethod(bullStart([0, 1, 2]), "hit");
  assert.equal(s.phase, "hit");
  assert.equal(bullNextHit(s), 0);
  s = bullHit(s, 1); // 0: Outer Bull
  s = bullHit(s, 2); // 1: Bull
  s = bullHit(s, 2); // 2: Bull
  assert.equal(s.phase, "tie");
  assert.deepEqual(s.tied, [1, 2]);
  s = bullRepeat(s);
  assert.deepEqual(s.contenders, [1, 2]);
  s = bullHit(s, 0); // 1: kein Bull
  s = bullHit(s, 1); // 2: Outer Bull
  assert.equal(s.phase, "result");
  assert.deepEqual(s.order, [2, 1, 0]);
});

test("Ausbullen nach Abstand: Gruppen mit gleichem Abstand teilen den Rang", () => {
  let s = bullMethod(bullStart([0, 1, 2, 3]), "distance");
  s = bullDistance(s, [2]);
  assert.deepEqual(bullRemaining(s), [0, 1, 3]);
  s = bullDistance(s, [0, 3]);
  s = bullDistance(s, [1]);
  assert.equal(s.phase, "result");
  assert.deepEqual(s.order, [2, 0, 3, 1]);
  // Gleichstand ganz vorn → Wiederholung
  let t = bullMethod(bullStart(["a", "b", "c"]), "distance");
  t = bullDistance(t, ["a", "c"]);
  t = bullDistance(t, ["b"]);
  assert.equal(t.phase, "tie");
  assert.deepEqual(t.tied, ["a", "c"]);
});

test("Ausbullen: gleiche Rangfolge wie die bisherige Oberfläche (rankBullRound)", () => {
  const scores = { 0: 1, 1: 0, 2: 2, 3: 1 };
  let s = bullMethod(bullStart([0, 1, 2, 3]), "hit");
  for (const id of [0, 1, 2, 3]) s = bullHit(s, scores[id]);
  const legacy = rankBullRound([0, 1, 2, 3], [0, 1, 2, 3], new Map(Object.entries(scores).map(([k, v]) => [Number(k), v])));
  assert.deepEqual(s.order, legacy.order);
});

test("Ausbullen-Ergebnis ordnet Einzelspieler bzw. ganze Teams", () => {
  const e = [{ name: "A", team: 0 }, { name: "B", team: 1 }, { name: "C", team: 0 }, { name: "D", team: 1 }];
  assert.deepEqual(applyBullOrder(e, [2, 0, 3, 1], false).map((x) => x.name), ["C", "A", "D", "B"]);
  assert.deepEqual(applyBullOrder(e, [1, 0], true).map((x) => x.name), ["B", "D", "A", "C"]);
});

test("Cricket-Marks aus der Server-Darstellung, verdeckte Zahlen und Fremdformate", () => {
  assert.deepEqual(cricketMarks("15: 0 · 20: 3 · Bull: 2"), [
    { label: "15", marks: 0 }, { label: "20", marks: 3 }, { label: "Bull", marks: 2 }]);
  assert.deepEqual(cricketMarks("7: 1 · ? · ?"), [{ label: "7", marks: 1 }, { label: "?", marks: null }, { label: "?", marks: null }]);
  assert.equal(cricketMarks("Ziel 61 · Rest 61"), null);
  assert.equal(cricketMarks(""), null);
  assert.deepEqual(markSymbol(0), { sym: "", text: "0 Marks" });
  assert.equal(markSymbol(1).sym, "/");
  assert.equal(markSymbol(2).sym, "X");
  assert.equal(markSymbol(4).sym, "⊗");
  assert.equal(markSymbol(3).text, "geschlossen");
});

test("Eigene Teamnamen: leer → Standardname, doppelte Namen werden gemeldet", () => {
  const e = [{ kind: "guest", name: "A", team: 0 }, { kind: "guest", name: "B", team: 1 }];
  assert.deepEqual(teamsFor(e, ["Haie", ""]), [{ name: "Haie", players: [1] }, { name: "Team B", players: [2] }]);
  assert.equal(teamName([" Wölfe "], 0), "Wölfe");
  assert.equal(teamNameProblem(e, ["X", "x"]), "Teamnamen müssen verschieden sein.");
  assert.equal(teamNameProblem(e, ["X", ""]), "");
  const mode = { rules_version: "x01-v1", fields: [] };
  assert.deepEqual(matchBody(mode, {}, e, true, ["Haie", "Wale"]).teams.map((t) => t.name), ["Haie", "Wale"]);
  assert.deepEqual(teamNamesFromConfig({ teams: [{ name: "Haie", players: [] }] }), ["Haie"]);
});

test("Ghost-Legs: Auswahl 1–5 wird als ghost_legs übertragen und aus der Konfiguration übernommen", () => {
  assert.deepEqual(GHOST_LEGS, [1, 2, 3, 4, 5]);
  assert.deepEqual(placeFor({ kind: "ghost", id: "p", legs: 2 }, 1), { slot: 1, ghost_profile_id: "p", ghost_legs: 2 });
  const cfg = { players: ["G"], bots: { G: { profile_id: "p", limit: 3 } } };
  assert.deepEqual(entriesFromConfig(cfg), [{ kind: "ghost", id: "p", legs: 3 }]);
});

test("Zusammenfassung: Freitextfelder ohne Erklärtext", () => {
  const mode = { name: "Target", summary: ["targets", "rounds"], fields: [
    { name: "targets", label: "Ziele (1–20 oder Bull, mit Kommas getrennt)", type: "string", default: "20, 19" },
    { name: "rounds", label: "Runden", type: "integer", default: 3 }] };
  assert.equal(modeSummary(mode, {}), "20, 19 · 3 Runden");
});

test("Siegseite: Endstand je Spieler mit Einheit, Sieger markiert", () => {
  const vm = { players: [{ name: "A", rest: 40 }, { name: "B", rest: 12 }], scoreLabel: "Punkte", winner: "A" };
  assert.deepEqual(finalRows(vm), [
    { name: "A", value: 40, members: null, label: "Punkte", winner: true },
    { name: "B", value: 12, members: null, label: "Punkte", winner: false }]);
  assert.equal(finalRows({ players: [{ name: "T", rest: 1, members: ["x"] }], winner: null })[0].label, "Punkte");
});
