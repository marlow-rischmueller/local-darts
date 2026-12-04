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
- **Rotation:** Je Tag, ISO-Woche und Monat zählt die neueste gültige Generation, die der Rotation unterliegt. Die Fenster zählen vorhandene Generationen, nicht Kalendertage ab `now`. Die letzte intakte Generation, defekte Generationen, Fehlversuche und Generationen mit `manual`, `pre-update`, `pre-migration` oder `pre-restore` bleiben erhalten. Geschützte Generationen und Generationen nach `now` (verstellte Uhr) belegen keinen Platz in den Fenstern.
- **Fälligkeit:** bei Änderung und ohne gültige Generation am Kalendertag von `now`. Auch `pre-update` zählt als Tagessicherung.
- **Restore:** Quellgeneration und Vorsicherungsordner liegen nach Pfadauflösung außerhalb des Ziels oder im reservierten Unterverzeichnis `backups/` des Serverordners. Ein offenes Journal blockiert einen weiteren Restore. Die Prüfung lehnt eine verlinkte Ziel-DB vor jeder Änderung ab. Danach prüft sie Schemaversion, Quellgeneration und die Freigabe zum Überschreiben. Mit `overwrite` entsteht zuerst eine geprüfte `pre-restore`-Generation. Danach folgen Staging im Ziel und journalgestützter Tausch von DB, WAL/SHM und `files/`.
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

Nach E-99 prüft der Server beim Start und danach stündlich auf eine fällige lokale Sicherung. Jeder Serverordner mit eigener `localdarts.db` hat einen eigenen Unterordner `backups/`. Ein fälliger Lauf verwendet dieselbe Vollprüfung des Bestands für Fälligkeit und Rotation 7/4/3. Ob sich der Spielstand geändert hat, ergibt sich aus den letzten Einträgen in den SQLite-Änderungsprotokollen und den Hashes der Nebendateien. `GET /api/backups` nutzt Manifest und Dateimetadaten und zeigt Defekte aus der letzten Vollprüfung des laufenden Servers an.

**Manuelle Sicherung (F1, U-Neu Teil 2):** `POST /api/backups/now` (Kopf `X-LocalDarts`) führt einen Sicherungslauf mit denselben
Schritten wie ein fälliger Timer-Lauf aus (Bestandsprüfung, Platzprüfung, Nebendateien, Verifikation, Rotation 7/4/3), nur ohne
Fälligkeitsprüfung. Der Manifestgrund `manual` schützt die Generation vor automatischem Löschen und Überschreiben, auch beim
Restore und Rückbau. Manuelle Sicherungen bleiben von der Rotation ausgenommen. Über eine spätere Ausnahme entscheidet der Nutzer
(E-138). Timer-Tick und manueller Lauf schließen sich über
eine Sperre aus. Antworten: `201 {name, reason, status, created_at}`; `409 backup_running` (Lauf aktiv, nichts angelegt);
`507 backup_no_space`; `503 backup_failed`/`backup_cancelled`. Fehler setzen wie beim Timer `backup_failed` in `/api/health`,
der nächste Erfolg löscht ihn. Antworten enthalten keine Pfade. Der Spielbetrieb läuft während der Sicherung weiter.
  Restrisiken (Review 03.12.): Beim Beenden wird ein laufender manueller Lauf nicht abgewartet (Abbruch über `_stop`, hartes
  Prozessende); schlimmstenfalls bleibt ein `tmp-`Ordner, der als „failed“ gelistet wird – gültige Generationen bleiben erhalten.
  Scheitert nur die Rotation, meldet der Endpunkt 503, obwohl eine geprüfte Generation angelegt wurde. Platzmangel während des
  Kopierens führt zu 503 statt 507.

Vor einer Servergeneration muss auf dem Zielvolume mindestens das Dreifache der Größe von Datenbank, WAL und Nebendateien zusammen plus 200 MB frei sein. Bei Platzmangel überspringt der Server die Sicherung und meldet `backup_failed` in `GET /api/health` und in der UI. Die Prüfung misst den verfügbaren Platz zum Zeitpunkt des Starts. Beim Serverstopp signalisiert der Server den Abbruch des Sicherungslaufs und wartet höchstens eine Sekunde auf den Worker. Die Aufbewahrung von Produktdiagnosedaten ist ein eigenes späteres Paket.

`Start-Live501.ps1` übergibt Datenstamm, Serverordner und bei Live-Betrieb die aktive Kalibrierung. Die Vorgabe dafür ist `%USERPROFILE%\LocalDartsData\calibration\2026-11-06_abend`. Der Standard für eine vorhandene Serverkonfiguration ist `<Datenstamm>/server.json`, alternativ `--config-file`.

In einer PowerShell im Projektstamm:

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) 'app\src')
& .\app\.venv\Scripts\python.exe -m localdarts.storage.restore --data-dir <Serverordner> --data-root <Datenstamm> <Generation> --overwrite
& .\app\.venv\Scripts\python.exe -m localdarts.storage.restore --recover
& .\app\.venv\Scripts\python.exe -m localdarts.server --data-dir <Serverordner> --data-root <Datenstamm> --calibration-dir <AktiverKalibrierordner> --pre-update-backup
```

Die CLI verlangt die exklusive Serversperre. Der Dialog gibt einen Restore-Befehl mit dem konkreten Daten- und Serverordner aus. Ohne diese Optionen verwendet Restore `%LOCALDARTS_DATA_DIR%` bzw. `%USERPROFILE%\LocalDartsData` mit `live501/app/`. Ein Generationsname und die Vorsicherung verwenden `backups/` im gewählten Serverordner. Ältere Generationen im gemeinsamen Datenstamm können gezielt über ihren vollständigen Pfad angegeben werden. Die CLI meldet den Pfad der wiederhergestellten Nebendateien zur manuellen Übernahme.

### Netzsicherung per Klick (N1)

In der neuen Oberfläche unter System › Sicherungen startet „Auf Netzlaufwerk sichern“ genau einen Hintergrundlauf.
Das Ziel wird durch `Settings.network_backup_dir` beziehungsweise `LOCALDARTS_NETWORK_BACKUP_DIR` festgelegt,
mit Standard `Z:\LocalDartsSicherung`. Die Erreichbarkeitsprobe hat drei Sekunden Zeit. Ein fehlender Zielordner
wird exklusiv angelegt, wenn sein unmittelbarer Elternordner erreichbar ist. Bestehende Ziele werden geprüft.
Auf dem Ziel werden ausschließlich neue Dateien und Ordner angelegt. Fehlversuche bleiben dort erhalten.

`POST /api/backups/network` verlangt die üblichen Same-Origin-Prüfungen und antwortet sofort mit
`202 {"status":"running"}`. Ein paralleler Klick erhält `409 backup_running`.
`GET /api/backups/network` liefert `status` (`idle/running/ok/failed`), `created_at`, `size_bytes`, `message`,
bei Fehlern zusätzlich `detail`, sowie `last_network_backup` mit Zeit und Größe des letzten Erfolgs dieser Serversitzung.
Alle Angaben sind pfadfrei. Die UI fragt den Status während eines laufenden Auftrags erneut ab.
Nach mehr als `NETWORK_STALL_S = 600` Sekunden ohne Kopierfortschritt meldet ein Wächter `failed` mit
„Netzlaufwerk antwortet nicht“. Ein neuer Klick erhält eine eigene Auftragskennung und einen neuen exklusiven Ordner.
Ein abgelaufener Auftrag kann den Status eines späteren Auftrags nicht überschreiben. Der Kopierthread ist ein Daemon
und wird beim Serverstopp nicht abgewartet. Sobald ein blockierter Zugriff zurückkehrt, wirkt das Abbruchsignal.

Die neueste voll verifizierte lokale Generation wird unter `network-<Zeitstempel>-<Auftragskennung>/backup-<Generation>/` kopiert.
Die lokale Rotation schont ausschließlich Generationen mit noch laufenden Kopierthreads, auch nach deren Zeitüberschreitung.
Alle übrigen Generationen rotieren weiter nach den vorhandenen Regeln. Nach dem Schließen der Quellhandles wird auch
deren Aufbewahrung beim nächsten Tick erneut geprüft.

Nach Rücklesen und Vergleich aller Zielhashes wird `FERTIG.sha256` exklusiv angelegt und ihr gesamter Inhalt
mit einem Schreibaufruf geschrieben. Die letzte, mit Zeilenumbruch abgeschlossene Zeile muss
`# VOLLSTÄNDIG <Anzahl Dateien>` lauten und die Anzahl muss exakt zu den vorangehenden SHA-256-Zeilen passen.
`localdarts.storage.network_backup.is_complete(folder)` prüft dieses Markerformat samt Abschluss und Anzahl.
Abgeschnittene Marker gelten als unvollständig. Zur späteren Inhaltsprüfung sind die Dateihashes erneut
gegen die Hashliste zu vergleichen. Ein externer Junctiontausch zwischen Pfadprüfung und Zugriff bleibt
ein dokumentiertes TOCTOU-Restrisiko.

### Manueller externer Transfer mit PowerShell

`Backup-Live501.ps1 -Transfer -Destination <Ziel> -Generation <Name>` verwendet das Transferverfahren der Hauptlinie. Der Standard-Datenstamm ist wie beim Launcher `LOCALDARTS_DATA_DIR` oder andernfalls `%USERPROFILE%\LocalDartsData`. Der Transfer verlangt `live501/app/localdarts.db` im gewählten Stamm. Bei einem abweichenden Datenstamm lässt sich die Quelle mit `-DataRoot` angeben. Das Skript kopiert den frischen SQLite-Snapshot sowie Kalibrierung, Berichte, Captures und Datensätze gemäß Quellenbestand. Der Snapshot im Transferskript verwendet die tatsächlichen Schreibgrenzen des Dateisystems. Nach dem Kopieren vergleicht das Werkzeug die SHA-256-Werte und veröffentlicht das Manifest der einzelnen Generation. Ein fehlender oder nicht startbarer App-Interpreter führt zu einem Fehlerexit. Netzwerktransfers sind vorher anzukündigen. Die inkrementelle Kette nach E-62 ist einem späteren Paket zugeordnet.

## Tests

`test_backup.py` prüft das Speichermodul. Die F3.4-Abnahme verteilt sich auf `test_server_backups.py`, `test_live501_tools.py`, `test_backups_browser.py` und `ui/backups.test.mjs`.
