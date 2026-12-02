import test from "node:test";
import assert from "node:assert/strict";
import { liveHarness as runLiveHarness } from "./live-harness.mjs";

const state = { match_id: "m1", status: "LAEUFT", revision: 8, mode: "AUTOMATIK_FREI",
  board: "BELEGT_VERIFIZIERT", current_player: "A", current_visit_id: "v1", phase: "OFFEN",
  scores: { A: 481 }, legs: { A: 0 }, sets: { A: 0 }, darts: [], warnings: [] };
const live = { enabled: true, ready: true, automation: "aktiv", attached_match: "m1", reference_context_id: "worker-a" };
const A = "a".repeat(32), B = "b".repeat(32), C = "c".repeat(32);
function liveHarness(state, live, options = {}) {
  const ids = [...(options.requestIds || [A, B, C])];
  return runLiveHarness(state, live, { ...options, randomUUID: options.randomUUID || (() => {
    const id = ids.shift();
    assert.ok(id, "Unexpected extra request ID generation");
    return `${id.slice(0, 8)}-${id.slice(8, 12)}-${id.slice(12, 16)}-${id.slice(16, 20)}-${id.slice(20)}`;
  }) });
}
const posts = h => h.requests.filter(r => r.init.method === "POST");

const orders = [
  ["checking", "terminal", "http"], ["checking", "http", "terminal"],
  ["terminal", "checking", "http"], ["terminal", "http", "checking"],
  ["http", "checking", "terminal"], ["http", "terminal", "checking"],
];
for (const terminal of ["succeeded", "failed"]) {
  for (const httpState of ["checking", "succeeded", "failed"]) {
    for (const order of orders) {
      for (const stages of [[0, 0, 0], [1, 1, 1], [2, 2, 2], [3, 3, 3], [0, 1, 2], [1, 2, 3]]) {
        test(`immutable A/B identity: ${terminal}/${httpState}; ${order}; stages ${stages}`, async () => {
          const replies = [];
          const h = await liveHarness(state, live, { initialLive: true, requestTimeoutMs: 60000,
            postResponse: () => new Promise(ok => replies.push(ok)) });
          await h.click("reference-recapture");
          await h.click("reference-yes");
          await h.advanceTime(21000);
          const deliver = async (kind) => {
            const result = { request_id: A, state: kind === "checking" ? "checking" :
              kind === "http" ? httpState : terminal, message: `Result A ${kind}` };
            if (kind === "http") {
              replies[0]({ status: 202, json: async () => result });
              await h.message({ type: "state", state });
            } else await h.message({ type: "live", live: { ...live, reference_recapture: result } });
          };
          for (let stage = 0; stage <= 3; stage++) {
            if (stage === 1) {
              await h.click("reference-recapture");
              await h.click("reference-yes");
              assert.equal(posts(h).length, 2);
            }
            if (stage === 2) await h.advanceTime(21000);
            if (stage === 3) await h.message({ type: "live", live: { ...live, reference_recapture:
              { request_id: B, state: "succeeded", message: "Own B complete" } } });
            for (let index = 0; index < order.length; index++) {
              if (stages[index] !== stage) continue;
              await deliver(order[index]);
              const primary = h.nodes.get("reference-status").textContent.split(" Vorherige Leerbildaufnahme:")[0];
              if (stage === 1) {
                assert.match(primary, /Leerbildaufnahme angefordert/);
                assert.equal(h.nodes.get("reference-recapture").disabled, true);
              } else if (stage === 2) {
                assert.match(primary, /^Ergebnis unbekannt/);
                assert.equal(h.nodes.get("reference-recapture").disabled, false);
              } else if (stage === 3) {
                assert.equal(primary, "Own B complete");
                assert.doesNotMatch(h.nodes.get("reference-status").textContent, /Result A/);
              }
            }
          }
          replies[1]({ status: 202, json: async () => ({ request_id: B, state: "checking" }) });
          await h.message({ type: "state", state });
          assert.equal(h.nodes.get("reference-status").textContent, "Own B complete");
          assert.deepEqual(posts(h).map(p => JSON.parse(p.init.body).request_id), [A, B]);
        });
      }
    }
  }
}

test("foreign WS and malformed or mismatched HTTP never replace own identity or known result", async () => {
  for (const body of [{}, { state: "checking" }, { request_id: B, state: "succeeded", message: "foreign HTTP" },
    { request_id: A, state: "invalid" }]) {
    let reply;
    const h = await liveHarness(state, live, { initialLive: true, requestTimeoutMs: 60000,
      postResponse: () => new Promise(ok => { reply = ok; }) });
    await h.click("reference-recapture");
    await h.click("reference-yes");
    for (const state of ["checking", "succeeded", "failed"]) {
      await h.message({ type: "live", live: { ...live, reference_recapture:
        { request_id: B, state, message: "foreign WS" } } });
      assert.equal(h.nodes.get("reference-recapture").disabled, true);
      assert.doesNotMatch(h.nodes.get("reference-status").textContent, /foreign/);
    }
    await h.advanceTime(21000);
    await h.message({ type: "live", live: { ...live, reference_recapture:
      { request_id: B, state: "succeeded", message: "foreign after expiry" } } });
    assert.match(h.nodes.get("reference-status").textContent, /^Ergebnis unbekannt/);
    await h.message({ type: "live", live: { ...live, reference_recapture:
      { request_id: A, state: "succeeded", message: "Own actual result" } } });
    reply({ status: 202, json: async () => body });
    await h.message({ type: "state", state });
    assert.equal(h.nodes.get("reference-status").textContent, "Own actual result");
    assert.equal(h.nodes.get("reference-recapture").disabled, false);
  }
});

test("review 5: expired B never adopts late checking A while both HTTP replies are held", async () => {
  const ids = ["a".repeat(32), "b".repeat(32)];
  const replies = [];
  const h = await liveHarness(state, live, { initialLive: true, requestTimeoutMs: 60000,
    randomUUID: () => ids.shift(), postResponse: () => new Promise(ok => replies.push(ok)) });
  await h.click("reference-recapture");
  await h.click("reference-yes");
  await h.advanceTime(21000);
  await h.click("reference-recapture");
  await h.click("reference-yes");
  await h.message({ type: "live", live: { ...live, reference_recapture:
    { request_id: "a".repeat(32), state: "checking", message: "A prüft verspätet" } } });
  await h.advanceTime(21000);
  await h.message({ type: "live", live: { ...live, reference_recapture:
    { request_id: "a".repeat(32), state: "succeeded", message: "A übernommen" } } });
  assert.match(h.nodes.get("reference-status").textContent, /^Ergebnis unbekannt/);
  replies[1]({ status: 202, json: async () => ({ request_id: "b".repeat(32), state: "checking" }) });
  await h.message({ type: "live", live: { ...live, reference_recapture:
    { request_id: "b".repeat(32), state: "succeeded", message: "B übernommen" } } });
  assert.equal(h.nodes.get("reference-status").textContent, "B übernommen");
  replies[0]({ status: 202, json: async () => ({ request_id: "a".repeat(32), state: "checking" }) });
});

for (const body of [{}, { state: "checking" }]) {
  test(`review 5: malformed late HTTP ${JSON.stringify(body)} never erases own ID`, async () => {
    let reply;
    const id = "a".repeat(32);
    const h = await liveHarness(state, live, { initialLive: true, requestTimeoutMs: 60000,
      randomUUID: () => id, postResponse: () => new Promise(ok => { reply = ok; }) });
    await h.click("reference-recapture");
    await h.click("reference-yes");
    await h.message({ type: "live", live: { ...live, reference_recapture:
      { request_id: id, state: "checking", message: "A prüft" } } });
    await h.advanceTime(21000);
    reply({ status: 202, json: async () => body });
    await h.message({ type: "state", state });
    await h.message({ type: "live", live: { ...live, reference_recapture:
      { request_id: id, state: "succeeded", message: "A übernommen" } } });
    assert.equal(h.nodes.get("reference-status").textContent, "A übernommen");
    assert.equal(h.nodes.get("reference-recapture").disabled, false);
  });
}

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
  assert.deepEqual(JSON.parse(posts(h)[0].init.body), { confirmed: true, base_revision: 8, request_id: A,
    reference_context_id: live.reference_context_id });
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
  const checking = { request_id: A, state: "checking", message: "Prüfe drei Kameras" };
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
  const a = { request_id: A, state: "succeeded", message: "Altes Leerbild A" };
  const b = { request_id: B, state: "checking", message: "Prüfe B" };
  const h = await liveHarness(state, { ...live, reference_recapture: a }, { initialLive: true, requestIds: [B],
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
  for (const earlyId of [B, A]) {
    let resolve;
    const response = new Promise(ok => { resolve = ok; });
    const b = { request_id: B, state: "checking", message: "Prüfe B" };
    const h = await liveHarness(state, live, { initialLive: true, requestIds: [B], postResponse: () => response });
    await h.click("reference-recapture");
    await h.click("reference-yes");
    await h.click("reference-yes");
    await h.message({ type: "live", live: { ...live,
      reference_recapture: { request_id: earlyId, state: "succeeded", message: `${earlyId === B ? "B" : "A"} fertig` } } });
    assert.equal(h.nodes.get("reference-recapture").disabled, earlyId !== B);
    assert.equal(posts(h).length, 1);
    resolve({ status: 202, json: async () => b });
    await h.message({ type: "live", live });
    assert.equal(h.nodes.get("reference-recapture").disabled, earlyId !== B);
    assert.match(h.nodes.get("reference-status").textContent, earlyId === B ? /B fertig/ : /Prüfe B/);
  }
});

test("stale reference evidence offers the real recapture button on the first live update", async () => {
  const h = await liveHarness({ ...state, board: "UNBEKANNT", armed: false }, live);
  await h.message({ type: "live", live: { ...live, board_evidence: "referenz_veraltet" } });
  assert.match(h.nodes.get("turn-status").textContent,
    /Licht oder Bild hat sich geändert – bitte kurz warten\. Bleibt die Meldung: alle Darts entfernen, dann Leerbild neu aufnehmen/);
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
  const checking = { request_id: A, state: "checking", message: "Prüfe A" };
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
  const checking = { request_id: A, state: "checking", message: "Prüfe A" };
  const h = await liveHarness(state, live, { initialLive: true,
    postResponse: () => ({ status: 202, json: async () => checking }) });
  await h.click("reference-recapture");
  await h.click("reference-yes");
  await h.message({ type: "live", live: { ...live, reference_recapture: null } });
  assert.equal(h.nodes.get("reference-recapture").disabled, false);
  assert.match(h.text(), /Ergebnis unbekannt/);
});

test("local deadline releases checking even with a cached server checking state", async () => {
  const checking = { request_id: A, state: "checking", message: "Prüfe A" };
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
  const checking = { request_id: A, state: "checking", message: "Prüfe A" };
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
  const checking = { request_id: A, state: "checking", message: "Prüfe A" };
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
  const b = { request_id: B, state: "checking", message: "Prüfe B" };
  let count = 0;
  const h = await liveHarness(state, live, { initialLive: true,
    postResponse: () => ++count === 1 ? pendingA : { status: 202, json: async () => b } });
  await h.click("reference-recapture");
  await h.click("reference-yes");
  await h.advanceTime(30000);
  assert.equal(h.nodes.get("reference-recapture").disabled, false);
  await h.click("reference-recapture");
  await h.click("reference-yes");
  resolveA({ status: 202, json: async () => ({ request_id: A, state: "checking", message: "Prüfe A" }) });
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
    reference_recapture: { request_id: A, state: "checking", message: "Prüfe A" } } });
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
    reference_recapture: { request_id: A, state: "checking", message: "Prüfe A" } } });
  reject(new Error("offline"));
  await h.message({ type: "state", state });
  assert.equal(h.nodes.get("reference-recapture").disabled, false);
  assert.match(h.nodes.get("reference-status").textContent, /Ergebnis unbekannt/);
});

for (const terminal of ["succeeded", "failed"]) {
  for (const order of ["http-first", "ws-first"]) {
    test(`late ${terminal} replaces provisional unknown (${order})`, async () => {
      let resolve;
      const response = new Promise(ok => { resolve = ok; });
      const h = await liveHarness(state, live, { initialLive: true, requestTimeoutMs: 60000,
        postResponse: () => response });
      await h.click("reference-recapture");
      await h.click("reference-yes");
      await h.advanceTime(21000);
      assert.equal(h.nodes.get("reference-recapture").disabled, false);
      const result = { request_id: A, state: terminal, message: `Tatsächliches Ergebnis A: ${terminal}` };
      if (order === "ws-first") await h.message({ type: "live", live: { ...live, reference_recapture: result } });
      resolve({ status: 202, json: async () => ({ request_id: A, state: "checking", message: "Prüfe A" }) });
      await h.message({ type: "state", state });
      if (order === "http-first") await h.message({ type: "live", live: { ...live, reference_recapture: result } });
      assert.match(h.nodes.get("reference-status").textContent, /Tatsächliches Ergebnis A/);
      assert.doesNotMatch(h.nodes.get("reference-status").textContent, /Ergebnis unbekannt/);
      assert.equal(h.nodes.get("reference-recapture").disabled, false);
    });
  }
}

test("late A is information during B, and cannot overwrite B's terminal result", async () => {
  let resolveA;
  const a = new Promise(ok => { resolveA = ok; });
  const b = { request_id: B, state: "checking", message: "B wird geprüft" };
  let posts = 0;
  const h = await liveHarness(state, live, { initialLive: true, requestTimeoutMs: 60000,
    postResponse: () => ++posts === 1 ? a : { status: 202, json: async () => posts === 2
      ? b : { request_id: C, state: "checking", message: "C wird geprüft" } } });
  await h.click("reference-recapture");
  await h.click("reference-yes");
  await h.advanceTime(21000);
  await h.click("reference-recapture");
  await h.click("reference-yes");
  resolveA({ status: 202, json: async () => ({ request_id: A, state: "checking" }) });
  const aResult = { request_id: A, state: "succeeded", message: "A tatsächlich übernommen" };
  await h.message({ type: "live", live: { ...live, reference_recapture: aResult } });
  assert.equal(h.nodes.get("reference-recapture").disabled, true);
  assert.match(h.nodes.get("reference-status").textContent, /B wird geprüft/);
  assert.match(h.nodes.get("reference-status").textContent, /A tatsächlich übernommen/);
  await h.message({ type: "live", live: { ...live,
    reference_recapture: { ...b, state: "failed", message: "Eigenes Ergebnis B" } } });
  await h.message({ type: "live", live: { ...live, reference_recapture: aResult } });
  assert.equal(h.nodes.get("reference-recapture").disabled, false);
  assert.match(h.nodes.get("reference-status").textContent, /Eigenes Ergebnis B/);
  assert.doesNotMatch(h.nodes.get("reference-status").textContent, /A tatsächlich übernommen/);
  await h.click("reference-recapture");
  await h.click("reference-yes");
  await h.message({ type: "live", live: { ...live, reference_recapture: aResult } });
  assert.match(h.nodes.get("reference-status").textContent, /C wird geprüft/);
  assert.doesNotMatch(h.nodes.get("reference-status").textContent, /A tatsächlich übernommen/);
});

test("expiry of B cannot mistake cached checking A for B's identity", async () => {
  let count = 0, resolveB;
  const b = new Promise(ok => { resolveB = ok; });
  const a = { request_id: A, state: "checking", message: "Prüfe A" };
  const h = await liveHarness(state, live, { initialLive: true, requestTimeoutMs: 60000,
    postResponse: () => ++count === 1 ? { status: 202, json: async () => a } : b });
  await h.click("reference-recapture");
  await h.click("reference-yes");
  await h.message({ type: "live", live: { ...live, reference_recapture: a } });
  await h.advanceTime(21000);
  await h.click("reference-recapture");
  await h.click("reference-yes");
  await h.advanceTime(21000);
  await h.message({ type: "live", live: { ...live,
    reference_recapture: { ...a, state: "succeeded", message: "A ist fertig" } } });
  assert.match(h.nodes.get("reference-status").textContent, /Ergebnis unbekannt/);
  assert.doesNotMatch(h.nodes.get("reference-status").textContent, /A ist fertig/);
  resolveB({ status: 202, json: async () => ({ request_id: B, state: "checking" }) });
  await h.message({ type: "live", live: { ...live,
    reference_recapture: { request_id: B, state: "failed", message: "B ist abgelehnt" } } });
  assert.match(h.nodes.get("reference-status").textContent, /B ist abgelehnt/);
});

test("changing matches releases old control state and ignores its late HTTP and socket", async () => {
  let resolve;
  const pending = new Promise(ok => { resolve = ok; });
  const h = await liveHarness(state, live, { initialLive: true, requestTimeoutMs: 60000, postResponse: () => pending });
  await h.click("reference-recapture");
  await h.click("reference-yes");
  await h.enterMatch("m2");
  await h.message({ type: "state", state: { ...state, match_id: "m2" } });
  await h.message({ type: "live", live: { ...live, attached_match: "m2", reference_recapture: null } });
  assert.equal(h.nodes.get("reference-recapture").disabled, false);
  resolve({ status: 202, json: async () => ({ request_id: A, state: "succeeded", message: "Alter Erfolg A" }) });
  await h.previousSocketMessage({ type: "live", live: { ...live,
    reference_recapture: { request_id: A, state: "succeeded", message: "Alter Erfolg A" } } });
  assert.equal(h.nodes.get("reference-recapture").disabled, false);
  assert.doesNotMatch(h.nodes.get("reference-status").textContent, /Alter Erfolg A/);
});

test("malformed WS remains bounded and old socket cannot complete a current request", async () => {
  const checking = { request_id: A, state: "checking", message: "Prüfe A" };
  const h = await liveHarness(state, live, { initialLive: true,
    postResponse: () => ({ status: 202, json: async () => checking }) });
  await h.click("reference-recapture");
  await h.click("reference-yes");
  await h.reconnect();
  await h.message({ type: "live", live: { ...live, reference_recapture: checking } });
  await h.previousSocketMessage({ type: "live", live: { ...live,
    reference_recapture: { ...checking, state: "succeeded", message: "alter Socket" } } });
  assert.equal(h.nodes.get("reference-recapture").disabled, true);
  await h.rawMessage("{ invalid json");
  await h.message({ type: "live", live: { ...live, reference_recapture: { ...checking, state: "invalid" } } });
  await h.advanceTime(21000);
  assert.equal(h.nodes.get("reference-recapture").disabled, false);
  assert.match(h.nodes.get("reference-status").textContent, /Ergebnis unbekannt/);
});

for (const terminal of ["succeeded", "failed"]) {
  test(`late terminal HTTP ${terminal} alone replaces provisional unknown`, async () => {
    let resolve;
    const pending = new Promise(ok => { resolve = ok; });
    const h = await liveHarness(state, live, { initialLive: true, requestTimeoutMs: 60000, postResponse: () => pending });
    await h.click("reference-recapture");
    await h.click("reference-yes");
    await h.advanceTime(21000);
    resolve({ status: 202, json: async () => ({ request_id: A, state: terminal, message: `HTTP ${terminal}` }) });
    await h.message({ type: "state", state });
    assert.match(h.nodes.get("reference-status").textContent, new RegExp(`HTTP ${terminal}`));
    assert.equal(h.nodes.get("reference-recapture").disabled, false);
  });
}

for (const payload of [null, {}, { request_id: A, state: "invalid" }]) {
  test(`malformed HTTP acceptance remains bounded: ${JSON.stringify(payload)}`, async () => {
    const h = await liveHarness(state, live, { initialLive: true,
      postResponse: () => ({ status: 202, json: async () => payload }) });
    await h.click("reference-recapture");
    await h.click("reference-yes");
    await h.advanceTime(21000);
    assert.equal(h.nodes.get("reference-recapture").disabled, false);
    assert.match(h.nodes.get("reference-status").textContent, /Ergebnis unbekannt/);
  });
}
