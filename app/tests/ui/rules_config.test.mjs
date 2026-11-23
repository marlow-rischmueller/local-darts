// F3.8c: Die Regelhilfe holt die Konfiguration des laufenden Spiels vom Server (einmal je Spiel, E-75).
import test from "node:test";
import assert from "node:assert/strict";
import { liveHarness } from "./live-harness.mjs";

const state = { match_id: "m1", status: "LAEUFT", revision: 1, mode: "AUTOMATIK_FREI", board: "BELEGT_VERIFIZIERT", armed: true,
  current_player: "A", current_visit_id: "v1", phase: "OFFEN", visit_start_score: 301,
  scores: { A: 301 }, legs: { A: 0 }, sets: { A: 0 }, darts: [], warnings: [] };
const live = { enabled: false };
const server = { match_id: "m1", players: ["A"], start_score: 301, in_rule: "DOUBLE", out_rule: "MASTER",
  legs_to_win_set: 1, sets_to_win_match: 1, rules_version: 1 };
const ok = (data) => async () => ({ status: 200, json: async () => data });
const configRequests = (h) => h.requests.filter((r) => String(r.url).endsWith("/api/matches/m1/config"));
const rules = (h) => h.nodes.get("rules-body").textContent;

test("Hilfe im Spiel zeigt die Serverkonfiguration und ruft sie nur einmal ab", async () => {
  const h = await liveHarness(state, live, { configResponse: ok(server) });
  assert.equal(configRequests(h).length, 0, "kein Abruf ohne Öffnen der Hilfe (Polling)");
  await h.click("rules-open");
  assert.equal(h.nodes.get("rules-dialog").open, true);
  assert.match(rules(h), /301/);
  assert.match(rules(h), /Double In/);
  assert.doesNotMatch(h.nodes.get("rules-note").textContent, /nicht bekannt/);
  await h.click("rules-open");
  assert.equal(configRequests(h).length, 1);
  assert.equal(configRequests(h)[0].init.method, "GET");
});

test("Hilfe im Spiel fällt bei Serverfehler auf alle Varianten zurück und versucht es beim nächsten Öffnen erneut", async () => {
  let fail = true;
  const h = await liveHarness(state, live, {
    configResponse: async () => { if (fail) throw new Error("offline"); return { status: 200, json: async () => server }; },
  });
  await h.click("rules-open");
  assert.equal(h.nodes.get("rules-dialog").open, true);
  assert.match(h.nodes.get("rules-note").textContent, /nicht bekannt/);
  fail = false;
  await h.click("rules-open");
  assert.match(rules(h), /Double In/);
});

test("Hilfe im Spiel fällt bei 404 oder unbrauchbarer Antwort zurück", async () => {
  for (const response of [async () => ({ status: 404, json: async () => ({ detail: "match_not_found" }) }), ok({ irgendwas: 1 })]) {
    const h = await liveHarness(state, live, { configResponse: response });
    await h.click("rules-open");
    assert.match(h.nodes.get("rules-note").textContent, /nicht bekannt/);
  }
});
