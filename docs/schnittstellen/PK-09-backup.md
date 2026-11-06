# PK-09 Schnittstelle Backup/Restore (Version 1)

Modul `localdarts.storage.backup`, nur Standardbibliothek. Quelle: BKP-001, BKP-002, BKP-003, BKP-BASE-001, Vertrag 04 §4, SYS-04 bis SYS-06. Kein Serverumbau; Zeitplan und Anbindung an Update/Migration folgen im aufrufenden Paket.

```python
create_backup(store_or_db_path, backup_dir, *, now, extra_files=(), reason="scheduled") -> BackupResult  # path, manifest, created_at
verify_backup(path) -> VerifyResult                       # ok, problems, schema_version
list_backups(backup_dir) -> BackupListing                 # valid, defective, failed (BackupInfo: path, created_at, reason, problems)
rotate_backups(backup_dir, policy, *, now) -> RotationResult  # kept, deleted
restore_backup(path, target, *, overwrite=False, now=None, safety_dir=None) -> RestoreResult  # db_path, files_dir, previous_backup
due_daily_backup(backup_dir, *, now, changed_since_last) -> bool
RotationPolicy(daily=7, weekly=4, monthly=3)

BackupError(StorageError) <- RestoreRefused <- {UnverifiedBackupError, IncompatibleSchemaError, TargetExistsError}
```

## Format
- Generationsordner `backup-<Zeit>[-NNN]` mit `manifest.json` (UTF-8), `localdarts.db` (eigenständig, ohne `-wal`/`-shm`) und `files/<Dateiname>`.
- Manifest: `format_version`, `schema_version`, `created_at` (lokale Zeit von `now`), `app_version`, `reason`, `files` (`{sha256, size}` je relativem Pfad), `manifest_sha256`. Letzteres erkennt Beschädigung des Manifests selbst, ist aber kein Schutz gegen gezielte Fälschung.

## Regeln
- **Snapshot:** eigene Nur-Lese-Verbindung, `sqlite3.Connection.backup` in einem Schritt. Der Stand endet an einem Commit. Verbindung und Lock des Stores werden nie benutzt, ein Backup kann den Store also weder sperren noch vergiften und läuft auch aus einem gesperrten Store.
- **Ablauf:** Temp-Ordner `tmp-<id>` in `backup_dir`, fsync, volle Prüfung, Handles schließen, atomares Umbenennen. Eine vorhandene Generation wird nie ersetzt.
- **Fehlversuche:** werden zu `failed-<id>` mit `failure.txt` und erscheinen unter `failed`, nie als gültig. Der nächste erfolgreiche Lauf entfernt sie; `tmp-*` erst ab 24 Stunden Alter, weil jüngere zu einem laufenden Backup gehören können.
- **Prüfung** (ändert nichts): Manifest, Pfade, Größen, Prüfsummen, nicht deklarierte Dateien, `integrity_check`, Schema, Fremdschlüssel, lückenlose `seq`, Replay jedes Matches. Neueres Schema ergibt `ok=False`.
- **Pfade:** Manifest-Einträge sind nur `localdarts.db` oder `files/<reiner Dateiname>`. Traversal und Backslashes machen die Generation ungültig; Restore schreibt nichts davon.
- **Rotation:** Je Tag, ISO-Woche und Monat zählt die neueste gültige Generation. Die Fenster zählen vorhandene Generationen, nicht Kalendertage ab `now`. Nie gelöscht werden die letzte intakte Generation, defekte Generationen, Fehlversuche und `pre-update`, `pre-migration`, `pre-restore`. Generationen nach `now` (verstellte Uhr) bleiben und belegen keinen Platz.
- **Fälligkeit:** bei Änderung und ohne gültige Generation am Kalendertag von `now`. Auch `pre-update` zählt als Tagessicherung.
- **Restore:** Reihenfolge der Ablehnung: neueres Schema, ungeprüft, Ziel belegt ohne `overwrite`. Mit `overwrite` wird der Bestand zuerst als `pre-restore`-Generation gesichert (Standardziel: Ordner der Quellgeneration). Scheitert das, bleibt das Ziel unberührt. Danach Staging im Ziel und Tausch; alte `-wal`/`-shm` wandern mit weg.

## Grenzen
- Backups laufen im Aufrufer-Thread und nicht im Spielpfad. Ein langer Snapshot verzögert nur den WAL-Checkpoint.
- Restore verlangt einen geschlossenen Store. Windows weist das Ersetzen dann ab (Rückbau, `BackupError`), POSIX erkennt es nicht.
- Eine beschädigte Live-Datenbank lässt sich nicht als `pre-restore` sichern, Restore mit `overwrite` bricht dort ab. Vorgehen: Datei von Hand beiseite legen, dann in das leere Ziel herstellen.
- Der Tausch ist mehrschrittig. Bei Absturz mittendrin bleibt der Altbestand in `.restore-old-*`, die Sicherung in `pre-restore`.
- `extra_files` werden flach kopiert, ohne Schutz gegen gleichzeitiges Schreiben durch den Aufrufer.
- `pre-*`-Generationen sammeln sich an; Bereinigung ist manuell, ebenso bei defekten Generationen.

## Test
```
cd app
.venv\Scripts\python.exe -m pytest tests/test_backup.py -q
```
