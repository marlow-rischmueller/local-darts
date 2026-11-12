import test from "node:test";
import assert from "node:assert/strict";
import { liveHarness } from "./live-harness.mjs";

const state = { match_id: "m1", status: "LAEUFT", revision: 8, mode: "AUTOMATIK_FREI",
  board: "BELEGT_VERIFIZIERT", current_player: "A", current_visit_id: "v1", phase: "OFFEN",
  scores: { A: 481 }, legs: { A: 0 }, sets: { A: 0 }, darts: [], warnings: [] };
const live = { enabled: true, ready: true, automation: "aktiv", attached_match: "m1" };
const posts = h => h.requests.filter(r => r.init.method === "POST");

test("reference dialog requires explicit confirmation; cancel sends nothing", async () => {
  const h = await liveHarness(state, live, { initialLive: true });
  await h.click("reference-recapture");
  assert.equal(h.nodes.get("reference-confirm").open, true);
  assert.equal(posts(h).length, 0);
  await h.click("reference-no");
  assert.equal(posts(h).length, 0);
  await h.click("reference-recapture");
  await h.click("reference-yes");
  assert.equal(posts(h).length, 1);
  assert.equal(posts(h)[0].url, "/api/matches/m1/reference-recapture");
  assert.deepEqual(JSON.parse(posts(h)[0].init.body), { confirmed: true, base_revision: 8 });
});

test("reference failure and progress are visible; button disabled during capture", async () => {
  const h = await liveHarness(state, live, { initialLive: true });
  await h.message({ type: "live", live: { ...live, reference_recapture: { state: "checking", message: "Prüfe Board" } } });
  assert.equal(h.nodes.get("reference-recapture").disabled, true);
  await h.message({ type: "live", live: { ...live, reference_recapture: { state: "failed", message: "Kamera S15 ohne frische Daten" } } });
  assert.match(h.text(), /Kamera S15 ohne frische Daten/);
  assert.equal(h.nodes.get("reference-recapture").disabled, false);
});

test("a changed revision invalidates the open confirmation dialog", async () => {
  const h = await liveHarness(state, live, { initialLive: true });
  await h.click("reference-recapture");
  await h.message({ type: "state", state: { ...state, revision: 9 } });
  await h.click("reference-yes");
  assert.equal(posts(h).length, 0);
  assert.match(h.text(), /Spielstand oder Live-Status geändert/);
});

test("HTTP refusal and connection error remain visible", async () => {
  for (const postResponse of [
    () => ({ status: 409, json: async () => ({ detail: "Capture-Archiv nicht verfügbar" }) }),
    () => { throw new Error("offline"); },
  ]) {
    const h = await liveHarness(state, live, { initialLive: true, postResponse });
    await h.click("reference-recapture");
    await h.click("reference-yes");
    assert.match(h.text(), /Capture-Archiv nicht verfügbar|Keine Bestätigung vom Server/);
    assert.equal(posts(h).length, 1);
  }
});

test("accepted capture stays busy until worker success arrives over the live channel", async () => {
  const checking = { request_id: "r1", state: "checking", message: "Prüfe drei Kameras" };
  const h = await liveHarness(state, live, { initialLive: true,
    postResponse: () => ({ status: 202, json: async () => checking }) });
  await h.click("reference-recapture");
  await h.click("reference-yes");
  assert.equal(h.nodes.get("reference-recapture").disabled, true);
  assert.match(h.text(), /Prüfe drei Kameras/);
  await h.message({ type: "live", live: { ...live,
    reference_recapture: { ...checking, state: "succeeded", message: "Leerbild übernommen und gesichert" } } });
  assert.equal(h.nodes.get("reference-recapture").disabled, false);
  assert.match(h.text(), /Leerbild übernommen und gesichert/);
  assert.equal(posts(h).length, 1);
});

test("old terminal A cannot release accepted request B or permit a double click", async () => {
  const a = { request_id: "A", state: "succeeded", message: "Altes Leerbild A" };
  const b = { request_id: "B", state: "checking", message: "Prüfe B" };
  const h = await liveHarness(state, { ...live, reference_recapture: a }, { initialLive: true,
    postResponse: () => ({ status: 202, json: async () => b }) });
  await h.click("reference-recapture");
  await h.click("reference-yes");
  assert.equal(h.nodes.get("reference-recapture").disabled, true);
  assert.match(h.nodes.get("reference-status").textContent, /Prüfe B/);
  await h.message({ type: "live", live: { ...live, reference_recapture: a } });
  assert.equal(h.nodes.get("reference-recapture").disabled, true);
  assert.match(h.nodes.get("reference-status").textContent, /Prüfe B/);
  await h.click("reference-recapture");
  await h.click("reference-yes");
  assert.equal(posts(h).length, 1);
  await h.message({ type: "live", live: { ...live,
    reference_recapture: { ...b, state: "succeeded", message: "B übernommen" } } });
  assert.equal(h.nodes.get("reference-recapture").disabled, false);
  assert.match(h.text(), /B übernommen/);
});

test("matching terminal WS before HTTP is retained; foreign terminal during HTTP is ignored", async () => {
  for (const earlyId of ["B", "A"]) {
    let resolve;
    const response = new Promise(ok => { resolve = ok; });
    const b = { request_id: "B", state: "checking", message: "Prüfe B" };
    const h = await liveHarness(state, live, { initialLive: true, postResponse: () => response });
    await h.click("reference-recapture");
    await h.click("reference-yes");
    await h.click("reference-yes");
    await h.message({ type: "live", live: { ...live,
      reference_recapture: { request_id: earlyId, state: "succeeded", message: `${earlyId} fertig` } } });
    assert.equal(h.nodes.get("reference-recapture").disabled, true);
    assert.equal(posts(h).length, 1);
    resolve({ status: 202, json: async () => b });
    await h.message({ type: "live", live });
    assert.equal(h.nodes.get("reference-recapture").disabled, earlyId !== "B");
    assert.match(h.nodes.get("reference-status").textContent, earlyId === "B" ? /B fertig/ : /Prüfe B/);
  }
});

test("stale reference evidence offers the real recapture button on the first live update", async () => {
  const h = await liveHarness({ ...state, board: "UNBEKANNT", armed: false }, live);
  await h.message({ type: "live", live: { ...live, board_evidence: "referenz_veraltet" } });
  assert.match(h.nodes.get("turn-status").textContent,
    /Board nicht als leer erkannt – alle Darts entfernen, dann Leerbild neu aufnehmen/);
  assert.equal(h.nodes.get("reference-recapture").hidden, false);
  assert.equal(h.nodes.get("reference-recapture").disabled, false);
  await h.click("reference-recapture");
  assert.equal(h.nodes.get("reference-confirm").open, true);
});

test("stale reference instruction requires a recapture control in the DOM", async () => {
  const h = await liveHarness({ ...state, board: "UNBEKANNT", armed: false }, live);
  h.nodes.get("reference-recapture").setAttribute("data-action", "unavailable");
  await h.message({ type: "live", live: { ...live, board_evidence: "referenz_veraltet" } });
  assert.doesNotMatch(h.nodes.get("turn-status").textContent, /Leerbild neu aufnehmen/);
});

test("server restart and reconnect resolve an accepted request missing from the new server", async () => {
  const checking = { request_id: "A", state: "checking", message: "Prüfe A" };
  const h = await liveHarness(state, live, { initialLive: true,
    postResponse: () => ({ status: 202, json: async () => checking }) });
  await h.click("reference-recapture");
  await h.click("reference-yes");
  await h.reconnect();
  await h.message({ type: "live", live: { ...live, ready: false, reference_recapture: null } });
  await h.message({ type: "state", state: { ...state, mode: "RECOVERY_PRUEFUNG", revision: 9 } });
  await h.message({ type: "state", state: { ...state, revision: 10 } });
  await h.message({ type: "live", live: { ...live, reference_recapture: null } });
  assert.equal(h.nodes.get("reference-recapture").disabled, false);
  assert.match(h.nodes.get("reference-status").textContent,
    /Ergebnis unbekannt, bitte Board prüfen und bei Bedarf erneut aufnehmen/);
  await h.click("reference-recapture");
  assert.equal(h.nodes.get("reference-confirm").open, true);
});

test("explicit server null resolves checking even without a transport reconnect", async () => {
  const checking = { request_id: "A", state: "checking", message: "Prüfe A" };
  const h = await liveHarness(state, live, { initialLive: true,
    postResponse: () => ({ status: 202, json: async () => checking }) });
  await h.click("reference-recapture");
  await h.click("reference-yes");
  await h.message({ type: "live", live: { ...live, reference_recapture: null } });
  assert.equal(h.nodes.get("reference-recapture").disabled, false);
  assert.match(h.text(), /Ergebnis unbekannt/);
});

test("local deadline releases checking even with a cached server checking state", async () => {
  const checking = { request_id: "A", state: "checking", message: "Prüfe A" };
  const h = await liveHarness(state, live, { initialLive: true,
    postResponse: () => ({ status: 202, json: async () => checking }) });
  await h.click("reference-recapture");
  await h.click("reference-yes");
  await h.message({ type: "live", live: { ...live, reference_recapture: checking } });
  await h.advanceTime(30000);
  assert.equal(h.nodes.get("reference-recapture").disabled, false);
  assert.match(h.text(), /Ergebnis unbekannt/);
});

test("reconnect retains the lock if the server still knows the same request", async () => {
  const checking = { request_id: "A", state: "checking", message: "Prüfe A" };
  const h = await liveHarness(state, live, { initialLive: true,
    postResponse: () => ({ status: 202, json: async () => checking }) });
  await h.click("reference-recapture");
  await h.click("reference-yes");
  await h.reconnect();
  await h.message({ type: "live", live: { ...live, reference_recapture: checking } });
  assert.equal(h.nodes.get("reference-recapture").disabled, true);
  assert.match(h.nodes.get("reference-status").textContent, /Prüfe A/);
});

test("a different terminal after reconnect resolves own request as unknown", async () => {
  const checking = { request_id: "A", state: "checking", message: "Prüfe A" };
  const h = await liveHarness(state, live, { initialLive: true,
    postResponse: () => ({ status: 202, json: async () => checking }) });
  await h.click("reference-recapture");
  await h.click("reference-yes");
  await h.reconnect();
  await h.message({ type: "live", live: { ...live,
    reference_recapture: { request_id: "other", state: "succeeded", message: "fremd fertig" } } });
  assert.equal(h.nodes.get("reference-recapture").disabled, false);
  assert.match(h.nodes.get("reference-status").textContent, /Ergebnis unbekannt/);
  assert.doesNotMatch(h.nodes.get("reference-status").textContent, /fremd fertig/);
});

test("late HTTP after the local deadline cannot replace or release a newer request", async () => {
  let resolveA;
  const pendingA = new Promise(ok => { resolveA = ok; });
  const b = { request_id: "B", state: "checking", message: "Prüfe B" };
  let count = 0;
  const h = await liveHarness(state, live, { initialLive: true,
    postResponse: () => ++count === 1 ? pendingA : { status: 202, json: async () => b } });
  await h.click("reference-recapture");
  await h.click("reference-yes");
  await h.advanceTime(30000);
  assert.equal(h.nodes.get("reference-recapture").disabled, false);
  await h.click("reference-recapture");
  await h.click("reference-yes");
  resolveA({ status: 202, json: async () => ({ request_id: "A", state: "checking", message: "Prüfe A" }) });
  await h.message({ type: "live", live: { ...live, reference_recapture: b } });
  assert.equal(posts(h).length, 2);
  assert.equal(h.nodes.get("reference-recapture").disabled, true);
  assert.match(h.nodes.get("reference-status").textContent, /Prüfe B/);
  await h.message({ type: "live", live: { ...live,
    reference_recapture: { ...b, state: "succeeded", message: "B fertig" } } });
  assert.equal(h.nodes.get("reference-recapture").disabled, false);
});

test("checking WS before a lost HTTP response is also bounded locally", async () => {
  const response = new Promise(() => {});
  const h = await liveHarness(state, live, { initialLive: true, postResponse: () => response });
  await h.click("reference-recapture");
  await h.click("reference-yes");
  await h.message({ type: "live", live: { ...live,
    reference_recapture: { request_id: "A", state: "checking", message: "Prüfe A" } } });
  await h.advanceTime(30000);
  assert.equal(h.nodes.get("reference-recapture").disabled, false);
  assert.match(h.nodes.get("reference-status").textContent, /Ergebnis unbekannt/);
});

test("HTTP transport failure does not leave its cached WS checking state locked", async () => {
  let reject;
  const response = new Promise((_, fail) => { reject = fail; });
  const h = await liveHarness(state, live, { initialLive: true, postResponse: () => response });
  await h.click("reference-recapture");
  await h.click("reference-yes");
  await h.message({ type: "live", live: { ...live,
    reference_recapture: { request_id: "A", state: "checking", message: "Prüfe A" } } });
  reject(new Error("offline"));
  await h.message({ type: "state", state });
  assert.equal(h.nodes.get("reference-recapture").disabled, false);
  assert.match(h.nodes.get("reference-status").textContent, /Ergebnis unbekannt/);
});
