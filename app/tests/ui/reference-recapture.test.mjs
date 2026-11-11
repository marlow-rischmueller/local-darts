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
