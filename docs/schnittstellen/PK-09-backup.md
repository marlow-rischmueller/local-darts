# PK-09 Schnittstelle Backup/Restore

Modul `localdarts.storage.backup`, nur Standardbibliothek. Quelle: BKP-001, BKP-002, BKP-003, BKP-BASE-001, Vertrag 04 §4, SYS-04 bis SYS-06. Der Server nutzt es seit F3.4.

```python
create_backup(store_or_db_path, backup_dir, *, now, extra_files=(), reason="scheduled") -> BackupResult  # path, manifest, created_at
verify_backup(path) -> VerifyResult                       # ok, problems, schema_version
list_backups(backup_dir) -> BackupListing                 # valid, defective, failed (BackupInfo: path, created_at, reason, problems)
rotate_backups(backup_dir, policy, *, now) -> RotationResult  # kept, deleted
restore_backup(path, target, *, overwrite=False, now=None, safety_dir=None, allow_local_backups=False) -> RestoreResult
recover_interrupted_restore(target) -> RecoveryResult     # target (aufgelöst), recovered: bool
due_daily_backup(backup_dir, *, now, changed_since_last) -> bool
RotationPolicy(daily=7, weekly=4, monthly=3)

BackupError(StorageError) <- RestoreRefused <- {UnverifiedBackupError, IncompatibleSchemaError, TargetExistsError}
RestoreInterruptedError(StorageError)  # aus store, backup und storage importierbar
```

## Format
- Generationsordner `backup-<Zeit>[-NNN]` mit `manifest.json` (UTF-8), `localdarts.db` (eigenständig, ohne `-wal`/`-shm`) und `files/`. Format 1 enthält flache Nebendateien. Format 2 unterstützt Verzeichnisbäume. Beide Formate bleiben lesbar.
- Manifest: `format_version`, `schema_version`, `created_at` (lokale Zeit von `now`), `app_version`, `reason`, `files` (`{sha256, size}` je relativem Pfad), `manifest_sha256`. Letzteres erkennt Beschädigung des Manifests selbst, ist aber kein Schutz gegen gezielte Fälschung.

## Regeln
- **Snapshot:** eigene Nur-Lese-Verbindung, `sqlite3.Connection.backup` in einem Schritt. Der Stand endet an einem Commit. Verbindung und Lock des Stores werden nie benutzt, ein Backup kann den Store also weder sperren noch vergiften und läuft auch aus einem gesperrten Store.
- **Ablauf:** Temp-Ordner `tmp-<id>` in `backup_dir`, fsync, volle Prüfung, Handles schließen, atomares Umbenennen. Eine vorhandene Generation wird nie ersetzt.
- **Fehlversuche:** Der Server protokolliert den Fehler und der Lauf räumt sein eigenes Staging sofort auf. Legacy-Ordner mit Fehlversuchen und Reste nach einem harten Prozessabbruch lassen sich manuell prüfen und entfernen.
- **Prüfung** (ändert nichts): Manifest, Pfade, Größen, Prüfsummen, nicht deklarierte Dateien, `integrity_check`, Schema einschließlich `foreign_key_list(events)`, Fremdschlüssel, direkte Suche nach Events ohne Match, lückenlose `seq`, Replay jedes Matches. Neueres Schema ergibt `ok=False`.
- **Pfade:** Manifest-Einträge liegen unter `files/` oder sind `localdarts.db`. Traversal, Backslashes und Verknüpfungen machen die Generation ungültig.
- **Rotation:** Je Tag, ISO-Woche und Monat zählt die neueste gültige Generation. Die Fenster zählen vorhandene Generationen, nicht Kalendertage ab `now`. Nie gelöscht werden die letzte intakte Generation, defekte Generationen, Fehlversuche und `pre-update`, `pre-migration`, `pre-restore`. Generationen nach `now` (verstellte Uhr) bleiben und belegen keinen Platz.
- **Fälligkeit:** bei Änderung und ohne gültige Generation am Kalendertag von `now`. Auch `pre-update` zählt als Tagessicherung.
- **Restore:** Quellgeneration und Vorsicherungsordner liegen nach Pfadauflösung außerhalb des Ziels. Die CLI erlaubt bei einem gemeinsamen Daten- und Serverordner zusätzlich dessen reserviertes Unterverzeichnis `backups/`. Ein offenes Journal blockiert einen weiteren Restore. Die Prüfung lehnt eine verlinkte Ziel-DB vor jeder Änderung ab. Danach prüft sie Schemaversion, Quellgeneration und die Freigabe zum Überschreiben. Mit `overwrite` entsteht zuerst eine geprüfte `pre-restore`-Generation. Danach folgen Staging im Ziel und journalgestützter Tausch von DB, WAL/SHM und `files/`.
- **Wiederanlauf:** Vor dem ersten Verschieben wird `target/.restore-journal.json` mit Vorhaben, Generation und Altpfaden geschrieben und per fsync gesichert. `EventStore` prüft vor jedem SQLite-Verbindungsaufbau das Journal sowohl im Elternordner des übergebenen als auch des aufgelösten DB-Pfads. An jedem der beiden Orte verweigert ein vorhandenes Journal das Öffnen mit `RestoreInterruptedError`, auch bei fehlender DB, unlesbarem Journal oder einem Journal als defektem Symlink. Das sperrt auch historische Restore-Zustände mit einer DB-Verknüpfung während eines unterbrochenen Rückbaus. Nach vollständig eingesetztem Bestand wird zuerst das Journal entfernt (Commitpunkt), danach der Altbestand bereinigt. `recover_interrupted_restore` rollt bei vorhandenem Journal zum Altbestand zurück, versucht alle Schritte unabhängig und entfernt das Journal zuletzt. Ohne Journal bleibt alles unverändert (`recovered=False`), nach vollständigem Rückbau gilt `recovered=True`. Unterbrechungen des Rückbaus sind wiederholbar; Fehler werden gesammelt als `BackupError` gemeldet und das Journal bleibt. Bei automatischem Rückbau bleibt der ursprüngliche Tauschfehler die Ausnahmeursache. Ein ungültiges Journal wird ohne Änderungen abgelehnt.
- **Nebendateien:** Größe, mtime und SHA-256 vor dem DB-Snapshot und nach dem Kopieren müssen übereinstimmen, ebenso der kopierte Inhalt. Änderungen wiederholen den gesamten Snapshot, höchstens drei Versuche; danach entsteht eine fehlgeschlagene Generation mit `BackupError`.
- **Vorsicherung ohne Liveänderung:** Unter dem vorausgesetzten exklusiven Zugriff werden DB und vorhandenes WAL zuerst in ein temporäres Systemverzeichnis außerhalb des Repos kopiert. SQLite liest für die `pre-restore`-Generation diese Kopie; dadurch entstehen vor dem Restore-Journal keine neuen WAL-/SHM-Dateien am Ziel. Die temporäre Kopie wird anschließend entfernt und benötigt zusätzlichen Speicherplatz.

## Grenzen
- Backups laufen im Aufrufer-Thread und nicht im Spielpfad. Ein langer Snapshot verzögert nur den WAL-Checkpoint.
- Restore verlangt einen geschlossenen Store. Windows weist das Ersetzen dann ab (Rückbau, `BackupError`), POSIX erkennt es nicht.
- Eine beschädigte Live-Datenbank lässt sich nicht als `pre-restore` sichern, Restore mit `overwrite` bricht dort ab. Vorgehen: Datei von Hand beiseite legen, dann in das leere Ziel herstellen.
- Restore und Recovery verlangen exklusiven Zugriff durch den Aufrufer; sie dürfen nicht gleichzeitig mit einem Store-Start oder einem weiteren Restore laufen. Nach dem Commitpunkt zurückgebliebene `.restore-old-*` werden ohne Journal nicht automatisch verändert.
- fsync für Verzeichnisse entfällt auf Windows, wo das Öffnen von Verzeichnissen nicht unterstützt ist. Die Absturztests prüfen Prozessabbrüche, keine Stromausfälle oder defekten Datenträger.
- Eine Pfadliste in `extra_files` kopiert flach. Ein Mapping gibt relative Namen unter `files/` an. Der Server verwendet ein erneut aufrufbares Mapping, damit die Prüfung auch Änderungen des Dateibestands erkennt. Atomarer Austausch der Quelldateien bleibt Aufgabe des Aufrufers. Inhaltliche Versionsbezüge zwischen DB und Nebendateien kann das Modul nicht prüfen.
- `pre-*`-Generationen sammeln sich an; Bereinigung ist manuell, ebenso bei defekten Generationen.

## Betrieb

Der Server prüft beim Start und danach stündlich die Fälligkeit anhand der letzten Einträge in den drei SQLite-Änderungsprotokollen und der Hashes der Nebendateien. Die stärkere Vollprüfung findet vor der Veröffentlichung einer neuen Generation statt. Rotation 7/4/3 und `GET /api/backups` nutzen danach das veröffentlichte Manifest und prüfen den Dateibestand anhand seiner Metadaten. Die Vollprüfung ist weiterhin vor dem Restore und über `verify_backup` verfügbar. `GET /api/health` enthält `backup_failed`. Der Server signalisiert beim Stopp den Abbruch des Sicherungslaufs und wartet höchstens eine Sekunde auf den Worker.

`Start-Live501.ps1` übergibt Datenstamm, Serverordner und bei Live-Betrieb die aktive Kalibrierung. Die Vorgabe dafür ist `%USERPROFILE%\LocalDartsData\calibration\2026-11-06_abend`. Der Standard für eine vorhandene Serverkonfiguration ist `<Datenstamm>/server.json`, alternativ `--config-file`.

In einer PowerShell im Projektstamm:

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) 'app\src')
& .\app\.venv\Scripts\python.exe -m localdarts.storage.restore --data-dir <Serverordner> --data-root <Datenstamm> <Generation> --overwrite
& .\app\.venv\Scripts\python.exe -m localdarts.storage.restore --recover
& .\app\.venv\Scripts\python.exe -m localdarts.server --data-dir <Serverordner> --data-root <Datenstamm> --pre-update-backup
```

Die CLI verlangt die exklusive Serversperre. Der Dialog gibt einen Restore-Befehl mit dem konkreten Daten- und Serverordner aus. Ohne diese Optionen verwendet Restore `%LOCALDARTS_DATA_DIR%` bzw. `%USERPROFILE%\LocalDartsData` mit `live501/app/` und `backups/`. Die CLI meldet den Pfad der wiederhergestellten Nebendateien zur manuellen Übernahme.

### Externes Archiv

`Backup-Live501.ps1 -Transfer -Destination <Ziel>` erstellt pro Lauf mit der SQLite-Backup-API einen frischen geprüften Snapshot in einem lokalen temporären Ordner. Der Transfer veröffentlicht ihn zusammen mit noch nicht übertragenen Generationen sowie neuen oder geänderten Dateien aus `live501/captures/` und `datasets/` in einem fortlaufenden `transfer-########`-Ordner. Das Manifest hält Pfade, Größen, SHA-256 und den Hash des Vorgängermanifests fest. Gleichlautende Dateiinhalte teilen sich ein Objekt. Bei unverändertem Datenstand enthält der neue Transferordner den Verweis auf den frischen Snapshot und dessen Manifest als neues Objekt.

`-Verify -Destination <Ziel>` liest die gesamte Kette und prüft die SHA-256-Objekte. `-Verify -Destination <Ziel> -ExtractGeneration <Generation> -ExtractTo <Ordner>` erstellt einen erneut geprüften PK-09-Ordner für den Offline-Restore. Capture-Pfade und Versionen sind in den Transfermanifesten ihren Objekten zugeordnet. Für ein Netzwerkziel ist der manuelle Zugriff vorher anzukündigen. Bestehende Sicherungen im alten Skriptformat sind eigenständige Bestände.

## Tests

`test_backup.py` prüft das Speichermodul. Die F3.4-Abnahme verteilt sich auf `test_server_backups.py`, `test_live501_tools.py`, `test_backups_browser.py` und `ui/backups.test.mjs`.
