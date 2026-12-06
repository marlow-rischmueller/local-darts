# Speicherbelegung, Bereinigung und Delta-Sicherung (05.12.2026, nur Plan – nichts gelöscht, nichts gesichert)

Messung 05.12. ~15:00, Laufwerk C: **frei 29,3 GB** (wie vor der Bereinigung am 28.11.). Rohlisten im Scratchpad der Session
(`sizes.csv`, `sizes-temp.csv`). Jede Löschung und die Sicherung erst nach ausdrücklicher Freigabe des Nutzers je Gruppe.

## Bereinigung – Kandidaten

| Gruppe | Ort | Belegt | Inhalt | Risiko | Empfehlung |
|---|---|---|---|---|---|
| 1 | `%LOCALAPPDATA%\Temp` außer `claude` | **65,6 GB** (≈ 725 Einträge) | Test-Arbeitsordner vom 29.11.–04.12.: `mt` 11,1, `v1` 7,3, `k1b` 7,1, `mt3` 4,2, `c1` 2,0, `localdarts-*` 8,1, `f38d-*`, `LocalDarts-R*`, `u2*`, Edge-Entpacker `msedge_*` | keins (neu erzeugbar; zurzeit läuft kein Codex/Python/Node) | freigeben |
| 2 | `~\.claude\jobs\a9715c1e\tmp` | 2,9 GB | Test-Temp eines Claude-Jobs vom 02.12. (`f34-*`, `bench`, `exp`) | keins | freigeben |
| 3 | `.local\pk16j\*-audit-inputs` (12 Ordner) | 13,4 GB (r7 allein 3,3) | Replay-Zwischenstände vom 13./20.11., per `vision/tools/pk16j_replay.py` neu erzeugbar; kein Test liest sie; **in der Sicherung vom 22.11. enthalten** | gering | freigeben (oder r7 behalten → 10,1 GB) |
| 4a | `.local\worktrees\*` außer `pk18a` | 0,23 GB | 42 Restordner bereits abgemeldeter Worktrees + Fehldatei `nul` (reservierter Name) | keins | freigeben |
| 4b | `.local\verify-*` (64) und alte Paket-/Reviewordner (73, u. a. `m1b` 0,4) | 0,94 GB | Testprotokolle und Nachweise alter Pakete | gering, aber Nachweiswert | behalten (Gewinn klein) |

**Summe Empfehlung (1–3 + 4a): ≈ 82 GB → C: frei ≈ 111 GB.**

### Muss bleiben
- `LocalDartsData` (hw1 5,9 · live501 3,3 · datasets 1,1 · calibration/snapshots 0,1 GB): Rohaufnahmen, Ground Truth, Kalibrierung, DB.
- `.local\oss_sandbox` 2,2 GB, `pk05c`, `kalibrierung`, `hw1`, `p12b-veto`, `pk18e-quali`, `pk19a-review3`, `live501`: von Tests/Werkzeugen gelesen.
- `.local\worktrees\pk18a` (geparkter Branch `feature/pk18a-live-sitzung`, 7 nicht integrierte Commits).
- `.local\archiv`, `quellen_2026-11-03`, ZIP/Initialauftrag im Projektstamm (Anforderungsquellen).
- `~\.codex` (5,0 GB): Werkzeug des Nutzers, nicht Projekt.
- Git: 23 MB, keine Altlasten.

### Ursache des Wiederanstiegs
Temp wuchs vom 28.11. bis 04.12. erneut um ≈ 66 GB: Codex-/Manager-Läufe setzen je Paket ein eigenes `TEMP` (`mt`, `v1`,
`k1b`, `c1`, …); darin pytest-Läufe und Browser-Entpacker, die nie aufgeräumt werden. Vorschlag: nach jeder Paketintegration
den paketeigenen Temp-Ordner zur Löschung vorschlagen (Löschen weiter nur nach Freigabe).

## Netzlaufwerk und Delta-Sicherung
- `Z:` = `\\192.168.178.41\DevShare`, verbunden, **498 GB frei**. Vorhanden: Vollsicherung Projekt 22.11. (28,4 GB, 260 675 Dateien,
  Dauer 3:38 h, 3,4 MB/s) + ZIP 12,5 GB; Daten-Generationen 07./13./21.11. (`live501`) und 28.11. (`hw1`).
- Abgleich (robocopy `/L`, nur lesend) mit allen vorhandenen Sicherungen. **Noch nicht gesichert:**

| Bereich | Dateien | MB |
|---|---|---|
| Projekt (davon `.local\archiv` 436, `worktrees` 232, `verify-uneu2` 178, `reviews` 116, `.git` 23, Code/Doku 17) | 34 574 | 1 245 |
| `live501\captures` (HW2 02.12., 30.11., 2 Würfe 28.11.) | 897 | 606 |
| `live501\app` (Spieldatenbank, Berichte) | 118 | 52 |
| `calibration` (Stand 02.12.) | 82 | 49 |
| `snapshots` (DB-Stände vor Schema4/HW2) | 128 | 53 |
| `live501\logs` | 1 | 0 |
| `hw1`, `datasets` | 0 | 0 (vollständig gesichert) |
| **Summe** | **35 800** | **≈ 2 006** |

- Skript `.local/backup-2026-12-05/Backup-Delta.ps1`: Standard nur Plan; mit `-Transfer` kopiert es genau diese Dateien in einen
  **neuen** Ordner `Z:\…\Projekt-Sicherungen\CustomDartSoftware_delta_<Zeitstempel>` (Ordnerstruktur erhalten, `manifest.csv`,
  Größenprüfung jeder Datei). Vorhandenes auf Z: wird nur gelesen. Folgeläufe berücksichtigen frühere Delta-Ordner automatisch.
- Erwartete Dauer: ≈ 20–40 min (2 GB, viele kleine Dateien).
- Grenzen: gelöschte Dateien werden nicht vermerkt (Wiederherstellung = Vollsicherung + Deltas in Reihenfolge); die Datei `nul` ist
  nicht lesbar und wird übersprungen.
- Empfohlene Reihenfolge: **erst sichern, dann löschen**.

## Ergebnis Freigabe (Nutzer 05.12.: Sicherung, danach Gruppen 1, 2, 3 ganz und 4a löschen)
- Delta-Sicherung `Z:\LocalDartsBackups\CustomDartSoftware\Projekt-Sicherungen\CustomDartSoftware_delta_2026-12-05_153748`
  (15:37–16:18): 35 811 Dateien, 2,02 GB, `manifest.csv` im Ziel. Nachprüfung mit Langpfaden: alle vorhanden, Größe gleich; einzige
  Abweichung ist die während des Laufs wachsende Skriptausgabe `transfer-ausgabe.txt`. Die Skriptprüfung meldete zunächst 111
  „fehlend“ – Fehlalarm, weil `Test-Path` in PowerShell 5.1 Pfade über 260 Zeichen nicht findet (Skript bei Wiederverwendung anpassen).
- Gruppe 1+2: 309 Einträge gelöscht, frei 27,2 → 94,5 GB. 419 Temp-Einträge (2,05 GB) mit Zugriffsverweigerung (Codex-Sandbox-Rechte) bleiben.
- Gruppe 3: 12 `*-audit-inputs` gelöscht (vorher geprüft: alle 12 640 Dateien unverändert in der Vollsicherung 22.11.).
- Gruppe 4a: `nul` und 5 Restordner gelöscht; 36 Restordner (228 MB) mit Zugriffsverweigerung (Codex-Sandbox-Rechte) bleiben.
- C: frei danach **107,9 GB**. Protokoll `.local/speicher-bereinigung-2026-12-05.txt`.
