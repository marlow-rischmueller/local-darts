import test from "node:test";
import assert from "node:assert/strict";
import { segmentAt, clickToBoard, boardMarkup } from "../../src/localdarts/server/static/board.js";
import { viewModel } from "../../src/localdarts/server/static/logic.js";
import { liveHarness } from "./live-harness.mjs";

const dart = (over = {}) => ({ dart_id: "v1-d1", slot: 1, visit_id: "v1", player: "A",
  raw_segment: "S20", segment: "S20", position: [1, 130], corrected_position: null,
  source: "AUTOMATISCH", uncertain: true, corrected: false, removed: false, ...over });
const state = (over = {}) => ({ match_id: "m1", status: "LAEUFT", revision: 8,
  mode: "AUTOMATIK_FREI", board: "BELEGT_VERIFIZIERT", armed: true,
  current_player: "A", current_visit_id: "v1", phase: "OFFEN", visit_start_score: 501,
  scores: { A: 481 }, legs: { A: 0 }, sets: { A: 0 }, darts: [dart()], warnings: [], ...over });
const posted = (h) => h.requests.filter((r) => r.init.method === "POST").map((r) => JSON.parse(r.init.body));

test("board geometry: clockwise sectors, all rings, real click coordinates with letterboxing", () => {
  assert.equal(segmentAt(0, 130), "S20");
  assert.equal(segmentAt(130, 0), "S6");
  assert.equal(segmentAt(0, -130), "S3");
  assert.equal(segmentAt(-130, 0), "S11");
  for (const [radius, code] of [[0, "D25"], [12, "S25"], [100, "T20"], [165, "D20"], [175, "MISS"]]) {
    assert.equal(segmentAt(0, radius), code);
  }
  assert.equal(segmentAt(NaN, 1), null);
  assert.deepEqual(clickToBoard(260, 80, { left: 20, top: 10, width: 480, height: 480 }, "-240 -240 480 480"), { x_mm: 0, y_mm: 170 });
  assert.deepEqual(clickToBoard(240, 200, { left: 0, top: 0, width: 480, height: 600 }, "-240 -240 480 480"), { x_mm: 0, y_mm: 100 });
  assert.match(boardMarkup(), /data-field="T20"/);
});

test("only active darts occupy slots and visit sum uses the engine Bust result", () => {
  const vm = viewModel(state({ scores: { A: 501 }, provisional_bust: true,
    darts: [dart({ removed: true, slot: 0 }), dart({ dart_id: "v1-d2", slot: 1, segment: "T20" })] }));
  assert.equal(vm.visit.slots[0].dartId, "v1-d2");
  assert.equal(vm.visit.removed.length, 1);
  assert.equal(vm.visit.sum, 0);
});

test("real UI selection sends a revisioned position correction, removal and reset", async () => {
  const h = await liveHarness(state({ darts: [dart({ corrected: true, corrected_position: [2, 103] })] }), null);
  assert.match(h.nodes.get("diagnostic-json").textContent, /corrected_position/);
  assert.match(h.nodes.get("slots").textContent, /manuell bestätigt; Automatik: UNSICHER/);
  await h.clickSlot(0);
  await h.clickBoard(240, 137);
  assert.deepEqual(posted(h)[0], { type: "correct_dart", command_id: "test-command", dart_id: "v1-d1", segment: "T20", base_revision: 8, position: [0, 103] });
  await h.clickSlot(0);
  await h.click("remove-dart");
  assert.equal(posted(h)[1].type, "remove_dart");
  await h.clickSlot(0);
  await h.click("reset-correction");
  assert.equal(posted(h)[2].type, "reset_dart_correction");
});

test("removed event stays visible and can be restored", async () => {
  const h = await liveHarness(state({ darts: [dart({ removed: true, slot: 0 })] }), null);
  assert.match(h.nodes.get("removed-darts").textContent, /Rohfeld S20/);
  const restore = h.nodes.get("removed-darts").children[0].children[1];
  restore.listeners.click();
  await new Promise(setImmediate);
  assert.equal(posted(h)[0].type, "restore_dart");
  assert.equal(posted(h)[0].base_revision, 8);
});

test("segment-only correction has no invented current marker, original stays explicit", async () => {
  const h = await liveHarness(state({ darts: [dart({ corrected: true, segment: "D20" })] }), null);
  const svg = h.nodes.get("board-host").querySelector("svg");
  const markers = svg.querySelector('[data-layer="markers"]');
  assert.match(markers.textContent, /R1/);
  assert.equal(markers.querySelectorAll("circle").length, 0);
});

test("automatic report failure is visible without opening details", async () => {
  let status = { report: "pending", confirmation: null, stop_timed_out: true };
  const h = await liveHarness(state(), null, { exportStatusResponse: () => status });
  const notice = h.nodes.get("export-notice");
  await h.message({ type: "state", state: state(), report: { saved: false, pending: true } });
  await h.advanceTime(1000);
  assert.equal(notice.hidden, false);
  assert.match(notice.textContent, /Zusatzbericht steht aus/);
  assert.match(notice.textContent, /Exportfrist beim Serverstopp abgelaufen/);
  status = { report: "not_saved", confirmation: null };
  await h.advanceTime(1000);
  assert.equal(notice.hidden, false);
  assert.match(notice.textContent, /Zusatzbericht nicht gespeichert. JSON-Download verfügbar/);
  status = { report: "saved", confirmation: null };
  await h.advanceTime(1000);
  assert.equal(notice.hidden, true);
});

test("new 501 returns to the default form only after a deliberate action", async () => {
  const h = await liveHarness(state({ status: "BEENDET", winner: "A" }), null);
  assert.equal(h.nodes.get("game").hidden, false);
  assert.equal(h.nodes.get("new-501").hidden, false);
  await h.click("new-501");
  assert.equal(h.nodes.get("game").hidden, true);
  assert.equal(h.nodes.get("start").hidden, false);
});

test("Zur Startseite lässt das Spiel laufen und bietet es als laufendes Spiel zum Fortsetzen an", async () => {
  const matchList = [{ match_id: "m1", status: "LAEUFT", players: ["A"] }];
  const h = await liveHarness(state(), null, { matchList });
  const home = h.nodes.get("go-home");
  assert.equal(home.hidden, false);
  await h.click("go-home");
  assert.equal(h.nodes.get("game").hidden, true);
  assert.equal(h.nodes.get("overview").hidden, false);
  assert.equal(h.nodes.get("start").hidden, true);
  assert.equal(h.nodes.get("resume").hidden, false);
  assert.equal(h.nodes.get("resume-title").textContent, "Laufendes Spiel");
  assert.match(h.nodes.get("resume-list").textContent, /Fortsetzen.*A/);
  assert.deepEqual(posted(h), []);
});

for (const failure of [409, 503, "Netzfehler"]) {
  test(`Fortsetzen lädt die Spielliste nach ${failure} erneut`, async () => {
    const matchList = [{ match_id: "m1", status: "LAEUFT", players: ["A"] }];
    const h = await liveHarness(state(), null, {
      matchList,
      postResponse: async (url) => {
        assert.equal(url, "/api/matches/m1/resume");
        matchList.splice(0, 1, { match_id: "m2", status: "LAEUFT", players: ["Ben"] });
        if (failure === "Netzfehler") throw new Error(failure);
        return { status: failure, json: async () => ({}) };
      },
    });
    await h.click("go-home");
    const list = h.nodes.get("resume-list");
    await list.children[0].children[0].listeners.click();
    assert.equal(h.requests.filter(({ url }) => url === "/api/matches?unfinished=true").length, 2);
    assert.equal(list.textContent, "Fortsetzen: Ben");
    assert.match(h.nodes.get("overview-msg").textContent, /konnte nicht fortgesetzt werden/);
    assert.equal(h.nodes.get("overview").hidden, false);
  });
}

test("Nach Zur Startseite bleibt ein wiederholter Wurfrequest beim ursprünglichen Spiel", async () => {
  const initial = state();
  let attempts = 0;
  const h = await liveHarness(initial, null, {
    postResponse: async () => {
      if (++attempts === 1) throw new Error("Netzfehler");
      return { status: 200, json: async () => ({ status: "ACCEPTED", state: initial }) };
    },
  });
  await h.clickNumber();
  await h.click("go-home");
  await h.enterMatch("m2");
  await h.advanceTime(1000);
  const requests = h.requests.filter((r) => r.init.method === "POST");
  assert.deepEqual(requests.map((r) => r.url), ["/api/matches/m1/commands", "/api/matches/m1/commands"]);
  assert.equal(requests[0].init.body, requests[1].init.body);
});

test("Testende zeigt Standby und lässt die Startseite für das nächste Spiel offen", async () => {
  const standby = { enabled: true, running: true, ready: false, standby: true, reason: "wartet", attached_match: null };
  const h = await liveHarness(state({ status: "BEENDET", winner: "A" }), standby, {
    initialLive: true,
    postResponse: async () => ({ status: 200, json: async () => ({ status: "stopped", live: standby }) }),
  });
  assert.match(h.nodes.get("live-status").textContent, /Kameras im Standby/);
  assert.doesNotMatch(h.nodes.get("live-status").textContent, /ausgefallen|gesperrt/);
  await h.message({ type: "live", live: { ...standby, cameras: { S20: { status: "AUSGEFALLEN" } } } });
  assert.match(h.nodes.get("live-status").textContent, /Standby.*S20.*Kamera ausgefallen/);
  await h.click("end-test");
  assert.equal(h.nodes.get("game").hidden, true);
  assert.equal(h.nodes.get("start").hidden, false);
  assert.match(h.nodes.get("start-msg").textContent, /Test beendet.*Kameras im Standby/);
  assert.doesNotMatch(h.nodes.get("start-msg").textContent, /Strg\+C/);
});

test("Startseite meldet Exportfehler nach Testende und beendet die Statusabfrage", async () => {
  let status = { report: "pending", confirmation: "pending" };
  const h = await liveHarness(state({ status: "BEENDET", winner: "A" }), null, {
    exportStatusResponse: () => status,
    postResponse: async () => ({ status: 200, json: async () => ({ status: "stopped" }) }),
  });
  const reads = () => h.requests.filter((r) => r.url === "/api/matches/m1/export-status").length;
  await h.advanceTime(1000);
  const before = reads();
  await h.click("end-test");
  assert.equal(h.nodes.get("start").hidden, false);
  await h.advanceTime(1000);
  assert.ok(reads() > before, "Die Startseite fragt den Export des beendeten Spiels weiter ab");
  status = { report: "not_saved", confirmation: "pending" };
  await h.advanceTime(1000);
  assert.match(h.text(), /Zusatzbericht nicht gespeichert/);
  status = { report: "not_saved", confirmation: "not_saved" };
  await h.advanceTime(1000);
  const notice = h.nodes.get("start-export-notice");
  assert.equal(notice.hidden, false);
  assert.match(notice.textContent, /Zusatzbericht nicht gespeichert.*Bestätigungsexport nicht gespeichert/);
  for (const delay of [2000, 4000, 8000, 16000, 30000, 30000]) {
    const beforeRetry = reads();
    await h.advanceTime(delay - 1);
    assert.equal(reads(), beforeRetry);
    await h.advanceTime(1);
    assert.equal(reads(), beforeRetry + 1);
  }
  status = { report: "saved", confirmation: "saved" };
  await h.advanceTime(30000);
  assert.equal(notice.hidden, true);
  const settled = reads();
  await h.advanceTime(5000);
  assert.equal(reads(), settled);
});

for (const action of ["new-501", "end-test"]) {
  test(`Exportfehler nach ${action} bleibt im nächsten Spiel sichtbar`, async () => {
    let previous = { report: "pending", confirmation: "pending" };
    const url = "/api/matches/m1/export-status";
    const h = await liveHarness(state({ status: "BEENDET", winner: "A" }), null, {
      exportStatusResponse: (path) => path === url ? previous : { report: "saved", confirmation: null },
      postResponse: async () => ({ status: 200, json: async () => ({ status: "stopped" }) }),
    });
    const reads = () => h.requests.filter((r) => r.url === url).length;
    await h.advanceTime(1000);
    await h.click(action);
    assert.equal(h.nodes.get("start").hidden, false);
    const beforeSwitch = reads();
    await h.enterMatch("m2");
    await h.message({ type: "state", state: state({ match_id: "m2" }) });
    assert.equal(h.nodes.get("game").hidden, false);
    previous = { report: "not_saved", confirmation: "pending" };
    await h.advanceTime(1000);
    assert.ok(reads() > beforeSwitch, "Der Export des alten Spiels wird weiter abgefragt");
    const notice = h.nodes.get("start-export-notice");
    assert.equal(notice.hidden, false);
    assert.match(notice.textContent, /m1.*Zusatzbericht nicht gespeichert/);

    previous = { report: "not_saved", confirmation: "saved" };
    await h.advanceTime(1000);
    assert.equal(notice.hidden, false);
    assert.match(notice.textContent, /m1.*Zusatzbericht nicht gespeichert/);
    previous = { report: "saved", confirmation: "saved" };
    await h.advanceTime(2000);
    assert.equal(notice.hidden, true);
    const settled = reads();
    await h.advanceTime(5000);
    assert.equal(reads(), settled);
  });
}

test("404 beendet die Exportabfrage eines beendeten Spiels mit neutralem Hinweis", async () => {
  let status = { report: "pending", confirmation: "pending" };
  const oldUrl = "/api/matches/m1/export-status";
  const h = await liveHarness(state({ status: "BEENDET", winner: "A" }), null, {
    exportStatusResponse: (path) => path === oldUrl ? status : { report: "saved", confirmation: null },
  });
  const reads = () => h.requests.filter((r) => r.url === oldUrl).length;
  await h.advanceTime(1000);
  await h.click("new-501");
  await h.advanceTime(1000);
  const notice = h.nodes.get("start-export-notice");
  assert.match(notice.textContent, /Zusatzbericht steht aus/);
  const before = reads();
  status = null;
  await h.advanceTime(1000);
  assert.equal(reads(), before + 1);
  assert.equal(notice.hidden, false);
  assert.match(notice.textContent, /m1.*Exportstatus nicht verfügbar/);
  assert.doesNotMatch(notice.textContent, /steht aus|nicht gespeichert/);
  await h.advanceTime(5000);
  assert.equal(reads(), before + 1);
});

test("404 beendet die Abfrage im offenen Spiel mit demselben neutralen Hinweis", async () => {
  let status = { report: "pending", confirmation: "pending" };
  const h = await liveHarness(state(), null, { exportStatusResponse: () => status });
  const reads = () => h.requests.filter((r) => r.url === "/api/matches/m1/export-status").length;
  await h.advanceTime(1000);
  const notice = h.nodes.get("export-notice");
  assert.match(notice.textContent, /Zusatzbericht steht aus/);
  status = null;
  await h.advanceTime(1000);
  assert.equal(notice.hidden, false);
  assert.equal(notice.textContent, "Exportstatus nicht verfügbar. Das Spiel ist nicht mehr vorhanden.");
  const settled = reads();
  await h.advanceTime(5000);
  assert.equal(reads(), settled);
});

for (const finished of [false, true]) {
  test(`Ausstehende Bestätigung hält die Exportabfrage offen (${finished ? "Startseite" : "Spielansicht"})`, async () => {
    let status = { report: "not_saved", confirmation: "pending" };
    const h = await liveHarness(state({ status: finished ? "BEENDET" : "LAEUFT" }), null, {
      exportStatusResponse: () => status,
    });
    if (finished) await h.click("new-501");
    const reads = () => h.requests.filter((r) => r.url === "/api/matches/m1/export-status").length;
    const notice = h.nodes.get(finished ? "start-export-notice" : "export-notice");
    await h.advanceTime(1000);
    assert.match(notice.textContent, /Zusatzbericht nicht gespeichert.*Bestätigungsexport steht aus/);
    await h.advanceTime(11 * 60_000);

    const beforeFailure = reads();
    status = { ...status, confirmation: "not_saved" };
    await h.advanceTime(30_000);
    assert.equal(reads(), beforeFailure + 1, "Die Abfrage läuft nach elf Minuten im 30-Sekunden-Takt weiter");
    assert.match(notice.textContent, /Zusatzbericht nicht gespeichert.*Bestätigungsexport nicht gespeichert/);
    assert.doesNotMatch(notice.textContent, /steht aus/);

    await h.advanceTime(9 * 60_000);
    const beforeDeadline = reads();
    await h.advanceTime(30_000);
    assert.equal(reads(), beforeDeadline + 1, "Mit dem zweiten Fehler beginnt die Zehn-Minuten-Frist");
    await h.advanceTime(60_000);
    const settled = reads();
    await h.advanceTime(60_000);
    assert.equal(reads(), settled);
    assert.equal(notice.hidden, false);
    assert.match(notice.textContent, /Zusatzbericht nicht gespeichert.*Bestätigungsexport nicht gespeichert/);
  });

  test(`Dauerhafter Exportfehler endet nach zehn Minuten mit Hinweis (${finished ? "Startseite" : "Spielansicht"})`, async () => {
    const status = { report: "not_saved", confirmation: "not_saved" };
    const h = await liveHarness(state({ status: finished ? "BEENDET" : "LAEUFT" }), null, {
      exportStatusResponse: () => status,
    });
    if (finished) await h.click("new-501");
    const reads = () => h.requests.filter((r) => r.url === "/api/matches/m1/export-status").length;
    const notice = h.nodes.get(finished ? "start-export-notice" : "export-notice");
    await h.advanceTime(1000);
    assert.equal(reads(), 1);
    assert.match(notice.textContent, /Zusatzbericht nicht gespeichert.*Bestätigungsexport nicht gespeichert/);
    await h.advanceTime(599999);
    const settled = reads();
    assert.ok(settled > 1, "Der Fehler wird innerhalb der Frist erneut geprüft");
    await h.advanceTime(1);
    assert.equal(reads(), settled);
    await h.advanceTime(120000);
    assert.equal(reads(), settled);
    assert.equal(notice.hidden, false);
    assert.match(notice.textContent, /nicht gespeichert. JSON-Download verfügbar/);
  });
}

test("Der Wechsel zur Startseite verlängert die Exportfehlerfrist nicht", async () => {
  const status = { report: "not_saved", confirmation: null };
  const h = await liveHarness(state({ status: "BEENDET" }), null, { exportStatusResponse: () => status });
  const reads = () => h.requests.filter((r) => r.url === "/api/matches/m1/export-status").length;
  await h.advanceTime(1000 + 9 * 60 * 1000);
  await h.click("new-501");
  await h.advanceTime(59999);
  const settled = reads();
  assert.ok(settled > 1);
  await h.advanceTime(120001);
  assert.equal(reads(), settled);
  assert.match(h.nodes.get("start-export-notice").textContent, /nicht gespeichert. JSON-Download verfügbar/);
});
