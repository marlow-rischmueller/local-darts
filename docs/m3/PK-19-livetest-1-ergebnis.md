# Live-Test 1 (21.11.2026): Ergebnis

Softwarestand `01eb114`, Dell, 3 × OV9732, 18:38–20:25. Rohdaten: `%USERPROFILE%\LocalDartsData\live501\` (Läufe
`captures\2026-11-21T*`), Sicherung `Z:\LocalDartsBackups\CustomDartSoftware\2026-11-21_live501`. Notizen
`.local/livetest-2026-11-21/notizen.md`, Bericht mit Plan `.local/livetest-2026-11-21/bericht-und-plan.html`.

## Erkennung (bestätigte Würfe, Testmodus)

| Abschnitt | Match | Set | Darts | Feld richtig | korrigiert | übersehen | Phantom | Sperre |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Spiel 1 (Pilot) | `2481a11b…` | schwarz 150 mm | 15 | 15 | 0 | 0 | 0 | 0 |
| Spiel 2 (Pilot) | `8b4a9104…` | silber 150 mm | 15 | 14 | 1 | 0 | 0 | 0 |
| Teil C | `7f5d2d64…` | silber | 15 | 15 | 0 | 0 | 0 | 0 |
| Spiel 3 | `fd22afa0…` | S-KONTRAST-kurz 135 mm | 60 | 57 | 3 | 0 | 0 | 0 |
| **Summe** | | | **105** | **101** | **4** | **0** | **0** | **0** |

Alle 105 Darts mit Capture, jede `row_id` aufgelöst, erkanntes Feld = Capture-Detektion. Feldfehler: `8b4a…/v0002-d3`
MISS→S3 (`sicht_widerspruch`, Streuung 153 mm); `fd22…/v0001-d3` und `v0002-d1` S5→T5, `v0014-d1` S12→S9 (alle drei
Kameras, Streuung ≤ 2,7 mm, `textur_unbekannt`). Bouncer `fd22…/v0012-d2` (MISS richtig, Lage ungültig).
Pilotentscheidung: 0/30 übersehen → große Aufnahme, PK-19b zurückgestellt.

## Prüfpunkte
B1–B4, B7–B9 ok; B6 nicht aufgetreten; **B5 nicht ok** (Leerbild mit ruhender Hand angenommen → Phantom S11).

## Betriebsbefunde
1. Worker-Start: `detect_git_commit()` in allen Live-Läufen seit 07.11. `None`; Start 6–41 s, zweimal Dauerhänger
   (`git.exe` hält Pipe, `subprocess.run`-Timeout greift unter Windows nicht) → Serverneustart nötig. Behelf: PATH ohne Git.
2. Dauersperre beim Spielstart: 18:38 S15-Weißabgleich (`grosse_abdeckung`); 19:06 keine LEER-Bestätigung nach
   `reset_visit` (Ursache offen, Lauf `2026-11-21T190130…`).
3. Leerbild-Neuaufnahme ohne Abgleich mit Kalibrierreferenz (B5).
4. UX: Nachtrag nur über Eingabefeld (PK-18d), keine Bouncer-Kennzeichnung, Zähler „korrigiert“ nach späterem „Richtig“ 0.

Plan (Entwurf, Nutzerprüfung offen): Phase 1 Betrieb (Git aus Worker, PK-18a, Sperrkonzept/PK-18f, PK-18e), Phase 2 UX
(PK-18d, Bouncer), Phase 3 offline (Fehleranalyse, Replay-Adapter, PK-16k-Härtung; PK-19b zurückgestellt), Phase 4
Live-Test 2 mit Prüfmenge.

## Sicherung und Ground-Truth-Prüfung (21.11., 20:24–21:05, Manager)
- **Sicherung** `Z:\LocalDartsBackups\CustomDartSoftware\2026-11-21_live501` (Netzwerksicherung vom Nutzer freigegeben),
  `tools\Backup-Live501.ps1 -Transfer`, Exitcode 0, Log `.local/live501/backup-logs/2026-11-21_live501-ceed1cd9….log`:
  datasets 2 041, calibration 40, captures 3 358, app_reports 14, database_snapshot 2 Dateien – jeweils
  „VERIFIED … SHA256 identisch“, Abschluss `COMPLETE: …\manifest.json`. Die Markerdatei `incomplete.txt` enthält per Design
  den Abschlusstext „COMPLETE: siehe manifest.json“. DB-Schnappschuss `localdarts.db` SHA256 `4caea968…39c3` (450 560 Byte).
  Nicht enthalten: `app\confirmations\` (aus der DB vollständig ableitbar, siehe unten). Dauer ~31 min für ~3,4 GB
  (Vollgeneration; neu seit 13.11. nur ~1,1 GB Captures). Vorschlag inkrementelle Generationen: nach Phase 1, nur mit Freigabe.
- **Ground Truth, nur lesend** (Kopie des gesicherten DB-Schnappschusses im Scratch; App-Code `confirmation.py`,
  Skript im Sitzungs-Scratchpad):
  - 105 Würfe, alle `verdict = richtig` (davon 4 nach Feldkorrektur: `replay_truth_class = bestaetigt_feld_korrigiert`),
    0 `unklar`, 0 ohne Urteil.
  - Jeder Wurf hat genau einen Capture-Verweis (`run_id/capture_id`), alle 105 verschieden, alle `capture.json` vorhanden.
  - Neuexport aus der gesicherten DB = Exportdateien vom Abend für Spiel 1, 2, Teil C vollständig identisch (ohne
    `generated_at`); Spiel 3: alle Würfe identisch, einzig `match.last_event_at` neuer (Ereignis nach dem letzten Export,
    20:21:48, ohne Wurfänderung).
  - **Prüfmenge:** keine getrennt. Alle vier Spiele wurden für Fehleranalyse (`PK-19-livetest-1-feldfehler.md`) und
    Planung gesehen → ausschließlich Entwicklungsdaten. Die eingefrorene Prüfmenge muss in Live-Test 2 vorab festgelegt und
    nie zur Abstimmung verwendet werden.
