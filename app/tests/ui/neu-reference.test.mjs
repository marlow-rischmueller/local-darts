import test from "node:test";
import assert from "node:assert/strict";
import { createReference, createSnapshotPoller, snapshotTiles, REFERENCE_LIMIT_MS, REFERENCE_UNKNOWN } from "../../src/localdarts/server/static/neu/reference.js";

const state = { match_id: "m1", status: "LAEUFT", revision: 8, mode: "AUTOMATIK_FREI", board: "BELEGT_VERIFIZIERT" };
const live = { enabled: true, ready: true, automation: "aktiv", attached_match: "m1", reference_context_id: "ctx-a", board_evidence: "leerbild_bestaetigen" };

function setup(over = {}) {
  const ctx = { live: { ...live }, state: { ...state }, posts: [], changes: 0, timers: [], reply: () => ({ code: 202, data: { request_id: "REQ", state: "checking", message: "läuft" } }) };
  const ids = ["aaaa-aaaa", "bbbb-bbbb"];
  const R = createReference({
    api: async (method, path, body) => { ctx.posts.push({ method, path, body }); return ctx.reply(body); },
    uuid: () => ids.shift(), getMatchId: () => "m1", getLive: () => ctx.live, getState: () => ctx.state,
    onChange: () => { ctx.changes++; },
    timers: { set: (fn, ms) => { const t = { fn, ms }; ctx.timers.push(t); return t; }, clear: (t) => { if (t) t.cleared = true; } },
    ...over,
  });
  return { R, ctx };
}

test("ohne Bedarf bleibt der Bereich verborgen", () => {
  const { R, ctx } = setup();
  ctx.live = { ...live, board_evidence: "ok" };
  assert.equal(R.view().show, false);
  ctx.live = { ...live, enabled: false };
  assert.equal(R.view().show, false);
});

test("Leerbild zu bestätigen: Knopf und Kamerabilder erscheinen", () => {
  const { R } = setup();
  const v = R.view();
  assert.equal(v.show, true);
  assert.equal(v.available, true);
  assert.equal(v.showSnapshot, true);
  assert.equal(v.contextId, "ctx-a");
});

test("Live-Hinweis (reference_hint) blendet den Bereich ein, Knopf nur bei bereitem Worker", () => {
  const { R, ctx } = setup();
  ctx.live = { ...live, board_evidence: undefined, reference_hint: "Licht prüfen" };
  assert.equal(R.view().show, true);
  ctx.live = { ...ctx.live, ready: false };
  assert.equal(R.view().available, false);
});

test("Ablauf: bestätigen, senden mit Request- und Kontext-ID, Live-Ergebnis beendet", async () => {
  const { R, ctx } = setup();
  assert.equal(R.open(), true);
  await R.confirm();
  assert.equal(ctx.posts.length, 1);
  assert.equal(ctx.posts[0].path, "/api/matches/m1/reference-recapture");
  assert.deepEqual(ctx.posts[0].body, { confirmed: true, base_revision: 8, request_id: "aaaaaaaa", reference_context_id: "ctx-a" });
  assert.equal(R.view().checking, true); // fremde Antwort-ID wird ignoriert, eigene Anfrage läuft
  const request = R._state.active;
  assert.equal(request.result.state, "checking");
  R.onLive({ ...ctx.live, reference_recapture: { request_id: "aaaaaaaa", state: "succeeded", message: "Leerbild übernommen." } });
  const v = R.view();
  assert.equal(v.message, "Leerbild übernommen.");
  assert.equal(v.state, "succeeded");
});

test("Während der Aufnahme ist der Knopf gesperrt", async () => {
  const { R, ctx } = setup();
  ctx.reply = () => ({ code: 202, data: { request_id: "aaaaaaaa", state: "checking", message: "Keine Darts werfen." } });
  R.open();
  await R.confirm();
  const v = R.view();
  assert.equal(v.checking, true);
  assert.equal(v.available, false);
  assert.equal(v.show, true);
  assert.match(v.message, /Keine Darts/);
});

test("Zeitgrenze: ohne Ergebnis wird es als unbekannt gemeldet, Sperre fällt", async () => {
  const { R, ctx } = setup();
  ctx.reply = () => ({ code: 202, data: { request_id: "aaaaaaaa", state: "checking", message: "…" } });
  R.open();
  await R.confirm();
  const t = ctx.timers.at(-1);
  assert.equal(t.ms, REFERENCE_LIMIT_MS);
  t.fn();
  const v = R.view();
  assert.equal(v.message, REFERENCE_UNKNOWN);
  assert.equal(v.available, true);
});

test("Server lehnt ab: Klartext des Servers, Knopf wieder frei", async () => {
  const { R, ctx } = setup();
  ctx.reply = () => ({ code: 409, data: { detail: "Board nicht leer" } });
  R.open();
  await R.confirm();
  const v = R.view();
  assert.equal(v.message, "Board nicht leer");
  assert.equal(v.state, "failed");
  assert.equal(v.available, true);
});

test("Keine Antwort (Netz): unbekannt mit Hinweis", async () => {
  const { R, ctx } = setup();
  ctx.reply = () => ({ code: 0, data: null });
  R.open();
  await R.confirm();
  assert.match(R.view().message, /Keine Bestätigung vom Server/);
});

test("Veralteter Kontext oder geänderter Stand: kein Request, Klartext", async () => {
  const a = setup();
  a.R.open();
  a.ctx.live = { ...a.ctx.live, reference_context_id: "ctx-b" };
  await a.R.confirm();
  assert.equal(a.ctx.posts.length, 0);
  assert.match(a.R.view().message, /veraltet/);
  const b = setup();
  b.R.open();
  b.ctx.state = { ...b.ctx.state, revision: 9 };
  await b.R.confirm();
  assert.equal(b.ctx.posts.length, 0);
  assert.match(b.R.view().message, /Spielstand oder Live-Status geändert/);
});

test("Kein Knopf ohne laufendes Spiel oder bei gestoppter Automatik", () => {
  const { R, ctx } = setup();
  ctx.state = { ...state, status: "BEENDET" };
  assert.equal(R.open(), false);
  ctx.state = state;
  ctx.live = { ...live, automation: "gestoppt" };
  assert.equal(R.open(), false);
});

test("snapshotTiles: sortiert, Grund bei fehlendem Bild, Klartext bei Ausfall", () => {
  const r = snapshotTiles({ available: true, cameras: { S2: { jpeg: "AAA", at: 1 }, S1: { reason: "Kamera weg" } } });
  assert.deepEqual(r.tiles.map((t) => t.name), ["S1", "S2"]);
  assert.equal(r.tiles[0].jpeg, null);
  assert.equal(r.tiles[0].reason, "Kamera weg");
  assert.equal(snapshotTiles({ available: false, reason: "Kein Live" }).reason, "Kein Live");
  assert.match(snapshotTiles(null).reason, /nicht verfügbar/);
});

test("Poller: Takt bei 200, Rückstau bei Fehlern, Stopp bei 4xx und bei Abschalten", async () => {
  const timers = [];
  const got = [];
  let code = 200;
  const p = createSnapshotPoller({ api: async () => ({ code, data: { available: true } }), onData: (d, c) => got.push(c),
    timers: { set: (fn, ms) => { timers.push({ fn, ms }); return timers.length; }, clear: () => {} }, now: () => 0 });
  assert.equal(p.sync("c1"), true);
  assert.equal(p.sync("c1"), false);
  await new Promise((r) => setImmediate(r));
  assert.deepEqual(got, [200]);
  assert.equal(timers.at(-1).ms, 2000);
  code = 503;
  timers.at(-1).fn();
  await new Promise((r) => setImmediate(r));
  assert.equal(timers.at(-1).ms, 4000);
  code = 404;
  timers.at(-1).fn();
  await new Promise((r) => setImmediate(r));
  assert.equal(timers.length, 2);
  p.sync(null);
  assert.equal(p.active(), null);
});
