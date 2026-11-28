import { test } from "node:test";
import assert from "node:assert/strict";
import { describeBackup } from "../../src/localdarts/server/static/backups.js";

test("Sicherungsstatus werden mit Namen und Anlass angezeigt", () => {
  assert.equal(describeBackup({name: "backup-1", status: "verified", reason: "startup"}),
    "Geprüft · backup-1 · Serverstart");
  assert.equal(describeBackup({name: "backup-2", status: "defective", reason: "scheduled"}),
    "Defekt · backup-2 · Tageslauf");
  assert.equal(describeBackup({name: "failed-1", status: "failed"}), "Fehlgeschlagen · failed-1");
});
