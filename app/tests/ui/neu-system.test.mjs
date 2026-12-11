// U-Neu Teil 2: Systembereich (reine Logik: Reiter, Sicherungsliste, Rückmeldung „Sicherung jetzt anlegen“).
import test from "node:test";
import assert from "node:assert/strict";
import { SYSTEM_TABS, systemTab, backupRows, backupNowText, networkBackupSummary, parentRoute, parseRoute } from "../../src/localdarts/server/static/neu/model.js";

test("Systemreiter: unbekannt oder leer → Sicherungen, Elternseite ohne Spiel ist Start", () => {
  assert.deepEqual(Object.keys(SYSTEM_TABS), ["sicherungen", "kameras", "kalibrierung", "service", "beenden"]);
  assert.equal(systemTab(null), "sicherungen");
  assert.equal(systemTab("toString"), "sicherungen");
  assert.equal(systemTab("kalibrierung"), "kalibrierung");
  assert.equal(parentRoute(parseRoute("#/system/kameras")), "#/start");
});

test("Sicherungsliste: neueste zuerst, Grund und Status als Klartext", () => {
  const rows = backupRows({ generations: [
    { name: "backup-a", status: "verified", reason: "startup", created_at: "2026-12-01T08:00:00" },
    { name: "backup-b", status: "defective", reason: "manual", created_at: "2026-12-02T09:30:00" },
    { name: "backup-c", status: "odd", reason: null, created_at: null },
  ] });
  assert.deepEqual(rows.map((r) => r.name), ["backup-b", "backup-a", "backup-c"]);
  assert.deepEqual([rows[0].reason, rows[0].status, rows[0].tone], ["Von Hand", "Defekt", "bad"]);
  assert.deepEqual([rows[1].reason, rows[1].status, rows[1].tone], ["Beim Start", "Geprüft", "ok"]);
  assert.match(rows[1].when, /01\.12\.2026/);
  assert.deepEqual([rows[2].reason, rows[2].status, rows[2].when], ["Grund unbekannt", "Unbekannt", "Datum unbekannt"]);
  assert.deepEqual(backupRows(null), []);
});

test("Rückmeldung je Antwort des Sicherungsendpunkts", () => {
  assert.deepEqual(backupNowText(201, {}), { ok: true, text: "Sicherung angelegt und geprüft." });
  assert.match(backupNowText(409, {}).text, /läuft bereits/);
  assert.match(backupNowText(507, {}).text, /Speicherplatz/);
  assert.match(backupNowText(0, null).text, /Keine Antwort/);
  assert.equal(backupNowText(503, { message: "Sicherung fehlgeschlagen. Details im Serverprotokoll." }).ok, false);
  assert.equal(backupNowText(503, {}).text, "Sicherung fehlgeschlagen.");
});

test("Netzsicherung: Zeit und Größe im Status, Zielkollision mit eigener Meldung", () => {
  assert.equal(networkBackupSummary(null), "Noch keine Netzsicherung in dieser Sitzung.");
  assert.match(networkBackupSummary({ created_at: "2026-12-01T08:00:00", size_bytes: 12345 }),
    /01\.12\.2026.*08:00.*12\.345 Byte/);
  assert.deepEqual(backupNowText(409, { detail: "network_backup_exists", message: "Zielordner besteht bereits." }),
    { ok: false, text: "Zielordner besteht bereits." });
});
