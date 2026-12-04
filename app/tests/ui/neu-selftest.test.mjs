import test from "node:test";
import assert from "node:assert/strict";
import { selftestMarkup } from "../../src/localdarts/server/static/neu/selftest.js";

const ready = { checks: Object.fromEntries(
  ["cameras", "calibration", "storage", "backup", "database"].map((key) => [key, { tone: "ok", text: "OK" }]),
) };

test("Bei Grün bleibt nur der kleine Bereitschaftshinweis", () => {
  const html = selftestMarkup(ready);
  assert.match(html, /System bereit/);
  assert.doesNotMatch(html, /Kameras|Kalibrierung|Speicherplatz|Sicherung|Datenbank|href/);
});

test("Warnung und Fehler haben Klartext, Priorität und passende Systemlinks", () => {
  const html = selftestMarkup({ checks: { ...ready.checks,
    cameras: { tone: "neutral", text: "Erkennung nicht gestartet." },
    storage: { tone: "warn", text: "Wenig Speicherplatz." },
    backup: { tone: "bad", text: "Sicherung fehlgeschlagen." },
  } });
  assert.match(html, /data-tone="bad"/);
  assert.match(html, /Sicherung fehlgeschlagen/);
  assert.match(html, /Wenig Speicherplatz/);
  assert.match(html, /Erkennung nicht gestartet/);
  assert.match(html, /href="#\/system\/service"/);
  assert.match(html, /href="#\/system\/sicherungen"/);
  assert.doesNotMatch(html, /System bereit|href="#\/system\/kameras"/);
});

test("Grau bleibt neutral und fehlende Antworten melden keine Bereitschaft", () => {
  const html = selftestMarkup({ checks: { ...ready.checks,
    cameras: { tone: "neutral", text: "Erkennung nicht gestartet." },
  } });
  assert.match(html, /data-tone="neutral"/);
  assert.doesNotMatch(html, /System bereit|href/);
  for (const data of [null, {}, { checks: { cameras: ready.checks.cameras } }]) {
    assert.match(selftestMarkup(data), /Systemcheck nicht verfügbar/);
  }
});
