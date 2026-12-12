import assert from "node:assert/strict";
import test from "node:test";
import * as logic from "../../src/localdarts/server/static/logic.js";

const camera = { fit_rms_mm: 0.62, cv_rms_mm: 0.78, image_rms_mm: 0.89, rms_px: 4.2 };
const live = (cameras) => ({ enabled: true, calibration: { dir: "test", cameras } });

test("Fit, Kreuzvalidierung und Bildauswertung haben eigene Millimetergrenzen", () => {
  const good = logic.calibrationQuality(live({ S15: camera, S16: { ...camera, fit_rms_mm: 0.66 } }));
  assert.equal(good.tone, "ok");
  assert.match(good.summary, /Kalibrierung gut.*0,7 mm/);
  assert.equal(logic.calibrationQuality(live({ S15: {
    fit_rms_mm: 1.5, cv_rms_mm: 1.5, image_rms_mm: 1.8,
  } })).tone, "ok");
  for (const [field, value] of [["fit_rms_mm", 1.51], ["cv_rms_mm", 1.51], ["image_rms_mm", 1.81]]) {
    const bad = logic.calibrationQuality(live({ S15: camera, S20: { ...camera, [field]: value } }));
    assert.equal(bad.tone, "bad", field);
    assert.match(bad.summary, /S20/);
    assert.match(bad.action, /Board.*neu kalibrieren/i);
  }
});

test("Fehlende oder ungültige Messwerte ergeben keine grüne Ampel", () => {
  for (const image_rms_mm of [null, -1, Infinity, undefined]) {
    assert.equal(logic.calibrationQuality(live({ S15: { ...camera, image_rms_mm } })).tone, "warn");
  }
  assert.equal(logic.calibrationQuality(live({})).tone, "warn");
  assert.equal(logic.calibrationQuality({ enabled: true, calibration: { error: "SHA256" } }).tone, "bad");
  assert.equal(logic.calibrationQuality({ enabled: false }).tone, "neutral");
});

test("Die Anzeige übernimmt nur vorhandene Pixelwerte aus Altdateien", () => {
  const { rows } = logic.calibrationView(live({ S15: camera, S20: { ...camera, rms_px: null } }));
  assert.match(rows[0], /RMS Bild 4,2 px/);
  assert.doesNotMatch(rows[1], /px/);
});
