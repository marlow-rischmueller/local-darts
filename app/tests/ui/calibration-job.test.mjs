import test from "node:test";
import assert from "node:assert/strict";
import * as logic from "../../src/localdarts/server/static/logic.js";

const old = "2026-11-06_abend";
const next = "2026-11-30_123456";
const standby = { enabled: true, running: true, standby: true, calibration: { dir: old } };
const fit = { state: "done", ok: true, dir: next, cameras: {
  S20: { ok: true, normal_rms_mm: 0, cv_rms_mm: 0.72, reason: null },
} };

test("Standby erlaubt Aufnahme und zeigt Fortschritt eines laufenden Auftrags", () => {
  assert.equal(logic.calibrationJobView(standby).blocked, "");
  const view = logic.calibrationJobView({ ...standby, calibration_job: { state: "running" } });
  assert.match(view.blocked, /läuft/);
  assert.match(view.message, /läuft/);
  assert.equal(view.activateDir, null);
});

test("Erfolgreicher Fit zeigt Kameraqualität und bietet den neuen Ordner zur Aktivierung an", () => {
  const view = logic.calibrationJobView({ ...standby, calibration_job: fit });
  assert.equal(view.activateDir, next);
  assert.equal(view.previousDir, null);
  assert.match(view.rows[0], /S20.*OK.*0 mm.*0,72 mm/);
});

test("Laufende Phase nennt die tatsächlich bearbeitete Kamera", () => {
  const live = { ...standby, calibration_job: { state: "running", progress: { phase: "fit", cameras: ["S16"] } } };
  assert.equal(logic.calibrationJobView(live).message, "Fit berechnen · S16 …");
});

test("Vergleich nutzt Fit- und CV-RMS in mm und bewertet die exakte Schwelle", () => {
  const camera = { fit_rms_mm: 0.62, cv_rms_mm: 0.7, rms_px: 200 };
  const calibration = { dir: old, cameras: { S15: camera, S16: camera, S20: { rms_px: 100 } } };
  const cameras = {
    S15: { normal_rms_mm: 0.6, cv_rms_mm: 0.719, rms_px: 20 },
    S16: { normal_rms_mm: 0.64, cv_rms_mm: 0.68 },
    S20: { normal_rms_mm: 0, cv_rms_mm: null },
  };
  const rows = logic.calibrationComparison({ ...standby, calibration, calibration_job: { ...fit, cameras } });
  assert.deepEqual(rows.map(({ delta, rating }) => [delta, rating]), [
    ["-0,02", "besser"], ["+0,019", "gleich"], ["+0,02", "schlechter"], ["-0,02", "besser"],
    ["—", ""], ["—", ""],
  ]);
  assert.equal(rows[4].before, "—");
  assert.equal(rows[4].after, "0");
});

test("Abgelehnter Fit zeigt Gründe und Messwerte ohne Aktivierungsangebot", () => {
  const view = logic.calibrationJobView({ ...standby, calibration_job: {
    ...fit, state: "failed", ok: false, reason: "Qualitätsgrenze überschritten",
    cameras: { S20: { ok: false, normal_rms_mm: null, cv_rms_mm: 1.8, reason: "CV zu hoch" } },
  } });
  assert.equal(view.activateDir, null);
  assert.match(view.message, /Qualitätsgrenze überschritten/);
  assert.match(view.rows[0], /S20.*CV zu hoch.*1,8 mm/);
});

test("Aktivierung bietet den bisherigen Ordner an, Spielbindung sperrt die Aktionen", () => {
  const live = { ...standby, calibration: { dir: next }, previous_calibration_dir: old,
    calibration_job: { state: "done", ok: true, dir: next, cameras: {} } };
  const view = logic.calibrationJobView(live);
  assert.match(view.message, /aktiviert/);
  assert.equal(view.previousDir, old);
  assert.equal(view.activateDir, null);
  assert.match(logic.calibrationJobView({ ...live, standby: false, attached_match: "spiel" }).blocked, /Spiel/);
  assert.match(logic.calibrationJobView({ ...live, running: false }).blocked, /Worker/);
});

test("H2: Fristablauf des Fits kommt als Klartext an", () => {
  const reason = "Kalibrier-Fit nicht innerhalb von 120 s beendet.";
  const view = logic.calibrationJobView({ ...standby, calibration_job: {
    state: "failed", ok: false, dir: null, cameras: {}, reason } });
  assert.equal(view.message, reason);
  assert.equal(view.blocked, "");
  assert.equal(view.activateDir, null);
});

test("H4: Bindung an beendetes oder abgebrochenes Spiel bietet „Spiel lösen“, laufendes nicht", () => {
  const bound = { ...standby, standby: false, attached_match: "spiel" };
  for (const status of ["BEENDET", "ABGEBROCHEN"]) {
    assert.deepEqual(logic.calibrationReleaseView(bound, { match_id: "spiel", status }),
      { matchId: "spiel", label: "Spiel lösen" });
  }
  assert.equal(logic.calibrationReleaseView(bound, { match_id: "spiel", status: "LAEUFT" }), null);
  assert.equal(logic.calibrationReleaseView(bound, null), null);
  assert.equal(logic.calibrationReleaseView(bound, { match_id: "anderes", status: "BEENDET" }), null);
  assert.equal(logic.calibrationReleaseView(standby, { match_id: "spiel", status: "BEENDET" }), null);
});

test("H4: Antwort von end-test wird Klartext", () => {
  assert.match(logic.calibrationReleaseText(200, { live: { standby: true } }), /gelöst.*Standby/);
  assert.match(logic.calibrationReleaseText(409, { detail: "match_still_running" }), /läuft noch/);
  assert.match(logic.calibrationReleaseText(409, { detail: "different_match_attached" }), /anderes Spiel/);
  assert.match(logic.calibrationReleaseText(0, null), /Keine Antwort/);
});
