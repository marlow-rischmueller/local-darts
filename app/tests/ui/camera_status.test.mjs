// F3.5a: reine Anzeigelogik des Kamerastatus.
import test from "node:test";
import assert from "node:assert/strict";
import * as logic from "../../src/localdarts/server/static/logic.js";

const { cameraRows, trackCameras, cameraOverall } = logic;

test("Diagnoseaufnahmen sind beim Laden und ohne Capture-Verzeichnis gesperrt", () => {
  const { diagnosticCaptureView } = logic;
  assert.equal(diagnosticCaptureView(null).disabled, true);
  const view = diagnosticCaptureView({ diagnostic_captures: true, available: false });
  assert.equal(view.disabled, true);
  assert.match(view.hint, /--test-data-dir/);
});

test("Diagnoseaufnahmen zeigen den Serverwert und den nächsten Durchgang", () => {
  const { diagnosticCaptureView } = logic;
  for (const enabled of [false, true]) {
    const view = diagnosticCaptureView({ diagnostic_captures: enabled, available: true });
    assert.equal(view.checked, enabled);
    assert.equal(view.disabled, false);
    assert.match(view.hint, /ab nächstem Spiel\/Durchgang/i);
  }
});

test("bekannte Status in Klartext, FPS formatiert", () => {
  const live = { cameras: { cam2: { status: "FRISCH", fps: 29.96 }, cam1: { status: "SCHWARZ", fps: 0 } } };
  const rows = cameraRows(live, trackCameras({}, live, 1000), 1000);
  assert.deepEqual(rows.map((r) => r.id), ["cam1", "cam2"]);
  assert.equal(rows[1].text, "OK (frisches Bild)");
  assert.equal(rows[1].ok, true);
  assert.equal(rows[1].fps, "30.0");
  assert.equal(rows[0].text, "Schwarzes Bild");
  assert.equal(rows[0].ok, false);
  assert.equal(rows[0].fps, "0.0");
});

test("weitere Klartexte", () => {
  const live = { cameras: { a: { status: "NICHT_FRISCH" }, b: { status: "BESCHAEDIGT" }, c: { status: "AUSGEFALLEN" } } };
  const rows = cameraRows(live, {}, 0);
  assert.equal(rows[0].text, "Kein aktuelles Bild");
  assert.equal(rows[1].text, "Bild beschädigt");
  assert.equal(rows[2].text, "Kamera ausgefallen");
  assert.ok(rows.every((r) => !r.ok));
});

test("unbekannter Status wird wörtlich gezeigt, nie als OK", () => {
  const rows = cameraRows({ cameras: { a: { status: "OK" }, b: { status: "Wunder" }, c: {}, d: null } }, {}, 0);
  assert.equal(rows[0].text, "Unbekannt: OK");
  assert.equal(rows[1].text, "Unbekannt: Wunder");
  assert.equal(rows[2].text, "Unbekannt: (kein Status)");
  assert.equal(rows[3].text, "Unbekannt: (kein Status)");
  assert.ok(rows.every((r) => r.ok === false));
});

test("FPS fehlend oder ungültig ergibt Strich", () => {
  const rows = cameraRows({ cameras: { a: { status: "FRISCH" }, b: { status: "FRISCH", fps: "x" }, c: { status: "FRISCH", fps: -1 } } }, {}, 0);
  assert.deepEqual(rows.map((r) => r.fps), ["–", "–", "–"]);
});

test("Aussetzer werden je Kamera als ganze Zahl einschließlich Null angezeigt", () => {
  const live = { cameras: { a: {}, b: {}, c: {}, d: {}, e: {} }, metrics: { cameras: {
    a: { dropouts: 0 }, b: { dropouts: 3 }, c: { dropouts: null }, d: { dropouts: -1 }, e: { dropouts: 1.1 },
  } } };
  assert.deepEqual(cameraRows(live, {}, 0).map((row) => row.dropouts), ["0", "3", "–", "–", "–"]);
  assert.equal(cameraRows({ cameras: { a: {} } }, {}, 0)[0].dropouts, "–");
});

test("Worker und Server zeigen CPU und RAM mit fehlenden Werten als Strich", () => {
  const live = { metrics: { cpu_percent: 25.5, rss_mb: 0 }, server_metrics: { cpu_percent: null, rss_mb: 48.75 } };
  assert.deepEqual(logic.cameraProcessRows(live), ["Worker · CPU 25,5 % des Systems · RAM 0 MB", "Server · CPU – · RAM 48,8 MB"]);
  assert.deepEqual(logic.cameraProcessRows({ metrics: { cpu_percent: -1, rss_mb: Infinity } }),
    ["Worker · CPU – · RAM –", "Server · CPU – · RAM –"]);
});

test("Zeit seit letzter Statusänderung", () => {
  let since = trackCameras({}, { cameras: { a: { status: "FRISCH" } } }, 1000);
  assert.equal(cameraRows({ cameras: { a: { status: "FRISCH" } } }, since, 1000)[0].since, "gerade eben");
  since = trackCameras(since, { cameras: { a: { status: "FRISCH" } } }, 8000);
  assert.equal(since.a.at, 1000);
  assert.equal(cameraRows({ cameras: { a: { status: "FRISCH" } } }, since, 8000)[0].since, "seit 7 s");
  assert.equal(cameraRows({ cameras: { a: { status: "FRISCH" } } }, since, 1000 + 125000)[0].since, "seit 2 min 5 s");
  since = trackCameras(since, { cameras: { a: { status: "SCHWARZ" } } }, 9000);
  assert.equal(since.a.at, 9000);
  assert.deepEqual(trackCameras(since, { cameras: {} }, 10000), {});
  assert.deepEqual(trackCameras(since, null, 10000), {});
});

test("ohne live oder cameras keine Zeilen", () => {
  assert.deepEqual(cameraRows(null, {}, 0), []);
  assert.deepEqual(cameraRows({}, {}, 0), []);
  assert.deepEqual(cameraRows({ cameras: [1] }, {}, 0), []);
});

test("Gesamtzustand", () => {
  assert.equal(cameraOverall(null), "Keine Live-Erkennung aktiv.");
  assert.equal(cameraOverall({ enabled: false }), "Keine Live-Erkennung aktiv.");
  assert.equal(cameraOverall({ enabled: true, ready: true }), "Erkennung bereit");
  assert.equal(cameraOverall({ enabled: true, ready: false, reason: "Kamera 2 fehlt" }), "Erkennung gesperrt: Kamera 2 fehlt");
  assert.equal(cameraOverall({ enabled: true, ready: false, standby: true, reason: "kein Spiel" }), "Kameras im Standby · kein Spiel");
  assert.equal(cameraOverall({ enabled: true, ready: false }), "Erkennung gesperrt: Grund unbekannt");
  assert.equal(cameraOverall({ enabled: true, ready: true, calibration: "ok-2026" }), "Erkennung bereit · Kalibrierung: ok-2026");
});

test("Standby folgt dem Feld und nennt ausgefallene Kameras im Gesamtzustand", () => {
  const live = { enabled: true, ready: false, standby: true, reason: "wartet",
    cameras: { S15: { status: "FRISCH" }, S20: { status: "AUSGEFALLEN" } } };
  assert.match(cameraOverall(live), /Standby.*S20.*Kamera ausgefallen/);
  assert.doesNotMatch(cameraOverall(live), /S15/);
  assert.doesNotMatch(cameraOverall({ ...live, standby: false, reason: "kein Spiel" }), /Standby/);
});

test("Standby nennt nach einem Neustart 'kein Spiel' einmal und zeigt den echten Ausfallgrund", () => {
  const live = { enabled: true, running: true, ready: false, standby: true, notice: "worker_ausfall", reason: "kein Spiel" };
  assert.equal(cameraOverall(live), "Kameras im Standby · kein Spiel");
  assert.equal(cameraOverall({ ...live, running: false, notice: undefined, reason: "Worker beendet" }),
    "Kameras im Standby · kein Spiel · Worker beendet");
});

test("Standby zeigt einen Quellenstartfehler bei laufendem Worker und ohne Kamerastatus einmal", () => {
  const reason = "Bildquelle nicht startbar: Anschluss fehlt";
  assert.equal(cameraOverall({ enabled: true, running: true, ready: false, standby: true, reason }),
    `Kameras im Standby · kein Spiel · ${reason}`);
});

test("unbestätigte Kamerazuordnung (Quelle meldet IDENTITAET_UNBESTAETIGT) ist nie OK", () => {
  const live = { cameras: { S15: { status: "IDENTITAET_UNBESTAETIGT", fps: 30 } } };
  const [row] = cameraRows(live, trackCameras({}, live, 0), 0);
  assert.equal(row.text, "Kamerazuordnung nicht bestätigt");
  assert.equal(row.ok, false);
});

test("Kalibrierung zeigt vorhandene RMS-Werte einschließlich Null in ihrer jeweiligen Einheit", () => {
  const view = logic.calibrationView({ enabled: true, calibration: {
    dir: "selected", created_at: "2026-11-06T12:00:00Z",
    cameras: { S16: {}, S15: { cv_rms_mm: 0, rms_px: 1.2, fit_rms_mm: 0.25 } },
  } });
  assert.match(view.summary, /selected.*2026-11-06/);
  assert.match(view.rows[0], /^S15.*0 mm.*0,25 mm.*1,2 px/);
  assert.match(view.rows[1], /^S16.*nicht verfügbar/);
  assert.doesNotMatch(view.summary, /Drift/);
});

test("Kalibrierblock zeigt den Sperrgrund, manuelle Ansicht zeigt keine scheinbare Kalibrierung", () => {
  const error = "Kalibrierung nicht verwendbar: SHA256 stimmt nicht";
  const blocked = logic.calibrationView({ enabled: true, calibration: { error } });
  assert.equal(blocked.summary, error);
  assert.deepEqual(blocked.rows, []);
  assert.match(logic.calibrationView({ enabled: false }).summary, /Keine Live-Erkennung/);
  assert.match(logic.calibrationView({ enabled: true }).summary, /Kalibrierung.*nicht/);
});
