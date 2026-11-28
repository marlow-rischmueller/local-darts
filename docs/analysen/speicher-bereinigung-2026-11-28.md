# Speicherbelegung und Bereinigungsplan (28.11.2026, nur Plan – nichts gelöscht)

Messung 28.11. 02:15, Laufwerk C: 237 GB, **frei 29,3 GB**. Rohliste: `.local/speicher-2026-11-28.csv`.
Ausgeführt: **keine** Löschung. Jede Löschung erst nach ausdrücklicher Freigabe des Nutzers je Gruppe.

## Überblick
| Ort | Belegt | Art |
|---|---|---|
| `%LOCALAPPDATA%\Temp` (Testläufe) | **71,8 GB** | Temporäre pytest-Ordner, vollständig neu erzeugbar |
| Repo `.local\` | 17,1 GB | davon 13,4 GB Replay-Zwischenstände `pk16j` |
| `~\.codex` | 5,0 GB | Codex-Programm/Verlauf (Werkzeug, nicht Projekt) |
| `~\LocalDartsData` | 3,4 GB | Produktivdaten, Rohaufnahmen, Kalibrierung |
| venvs, `~\.claude` | 0,6 GB | Laufzeit |

## Gruppe 1 – Löschen empfohlen: Test-Temp (≈ 70 GB, Risiko keins)
Ursache: Die Gesamtprüfungsskripte des Managers (`.local/verify-*/run.sh`) geben jeder Testdatei einen eigenen
`--basetemp` (`vdfb-*`, `adfb-*`, `integf*`, `p11b-*`); Codex-Läufe ebenso (`pk16k-r*`, `p12c-r*`, `p12c-g*`, `pk18a-*`).
pytest räumt solche Ordner nie auf. **Jede Gesamtprüfung hinterlässt ≈ 25–35 GB.**

| Präfix | Anzahl | GB | Zeitraum |
|---|---|---|---|
| `vdfb-*` (Vision-Gesamtprüfung) | 198 | 23,2 | 27.–28.11. |
| `adfb-*` (App-Gesamtprüfung) | 165 | 11,4 | 27.–28.11. |
| `integf*`, `integf-app*`, `integ19a*` | 95 | 18,0 | 21.–23.11. |
| `pk16k-r*`, `pk16kmgr*` | 102 | 8,2 | 14.–21.11. |
| `pytest-of-Darts` (pytest-Standard, hält nur 3 Läufe) | 1 | 3,5 | laufend |
| `p11b-*`, `p12c-r*`, `p12c-g*`, `p*`, `pk18a-*`, `p12b2-*`, `mgr-browser-base` | ≈ 60 | ≈ 6,4 | 20.–28.11. |
| `msedge_*` (Edge-Testprofile/Entpacker) | ≈ 740 | 0,7 | 06.–28.11. |

Inhalt geprüft (Stichprobe je Präfix): nur `test_*`-Arbeitsordner von pytest, keine Rohdaten, keine Ground Truth.
**Vorschlag:** alle oben genannten Ordner löschen, außer solchen, die beim Löschen gerade in Benutzung sind.
**Vorbeugung (sofort umgesetzt, keine Löschung):** Prüfskripte und Codex-Aufträge setzen kein eigenes `--basetemp`
mehr pro Datei; pytest-Standard (`pytest-of-Darts`, behält automatisch nur die letzten 3 Läufe) reicht.

## Gruppe 2 – Löschen nach Freigabe möglich: Replay-Zwischenstände `pk16j` (13,4 GB, Risiko gering)
`.local/pk16j/*-audit-inputs` (12 Ordner, 727 `.npz` je Ordner): Zwischenergebnisse der PK-16i1-Auswertungsrunden r3–r7
vom 13.11. (abgeleitet aus den Captures in `LocalDartsData\live501\captures`, per `vision/tools/pk16j_replay.py`
jederzeit neu erzeugbar). Kein Test liest sie (grep in `vision/tests` ohne Treffer). Die 77 übrigen Ordner (Berichte, Texte,
wenige MB) bleiben als Nachweis.
**Vorschlag:** die 12 `*-audit-inputs` löschen; alternativ nur r3–r6 löschen und r7 (letzte Runde, 3,3 GB) behalten.

## Gruppe 3 – Zusammenfassen/prüfen (≈ 1 GB, geringer Nutzen)
- `.local/archiv` 0,43 GB, `.local/m1b` 0,40 GB, `.local/pk14`, `pk05c`, `pk16k-review5`, `pk18e-quali`: alte Paketdaten.
  Vorschlag: behalten (klein, Nachweise zu Entscheidungen) oder als ZIP zusammenfassen – Gewinn < 0,5 GB.
- Restordner `.local/worktrees/p12b2fix`, `.local/worktrees/p12c` (bereits abgemeldet, Codex-Testdaten): löschen nach Freigabe.
- `~\.codex\sessions` 0,48 GB: alte Codex-Verläufe; nicht anfassen (Werkzeug des Nutzers).

## Gruppe 4 – Muss bleiben
| Ort | GB | Grund |
|---|---|---|
| `LocalDartsData\live501\captures` | 2,25 | Rohaufnahmen + Ground Truth der Live-Tests (Regel: nie ändern/löschen); Basis für Replay/Tests |
| `LocalDartsData\datasets` | 1,14 | Datensätze haupt-teil1/probe vom 06.11. (Ground Truth, Holdout) |
| `LocalDartsData\calibration`, `snapshots`, `backup-staging`, `live501\app` | 0,02 | Produktive Kalibrierung, Datenbank/Berichte |
| `.local/oss_sandbox` | 2,18 | Testdaten für `test_calibration_projection/real.py`, `test_detection_replay.py` (Recordings, Kalibrierung); Fremdsoftware getrennt (ADR-0002/0005). Teilweise reduzierbar (`ThrowVision_run` 0,85, `venv` 0,42, `dartscore_venv` 0,26), aber nur nach eigener Prüfung |
| `~\.codex\packages` | 3,76 | Codex-Programm |
| venvs | 0,2 | Laufzeit |

## Bedarf in den nächsten Tagen
HW1-Aufnahmen ≤ 8 GB; eine Gesamtprüfung (ohne Vorbeugung) bis zu 35 GB → **ohne Bereinigung wäre schon die nächste
Gesamtprüfung nicht mehr sicher möglich.** Mit Vorbeugung braucht eine Gesamtprüfung nur noch einige GB, die pytest selbst wieder freigibt.

## Freigabe-Vorschlag
| Gruppe | Gewinn | Empfehlung |
|---|---|---|
| 1 Test-Temp | ≈ 70 GB | freigeben |
| 2 `pk16j` audit-inputs | 13,4 GB (oder 10,1 GB mit r7 behalten) | freigeben |
| 3 Worktree-Restordner | < 0,2 GB | freigeben |
| 3 Archiv-ZIP, oss_sandbox-Teile | < 2 GB | später, nicht nötig |
Nach Freigabe 1+2: frei ≈ 110 GB.

## Ergebnis Freigabe (Nutzer 28.11. 02:17: „Gruppe 1 kann entfernt werden, den Rest behalten wir vorerst bis `.local` nochmal komplett geprüft wird“)
- Gruppe 1 ausgeführt 02:18: 1319 Temp-Ordner gelöscht (nur Ordner mit pytest-/Edge-Arbeitsstruktur), frei **29,3 → 99,8 GB**.
  Protokoll `.local/speicher-bereinigung-gruppe1-2026-11-28.txt`.
- Rest ≈ 2,0 GB (141 Ordner) bewusst stehen gelassen: 11 mit Zugriffsverweigerung (Codex-Sandbox-Rechte) und 130 ohne
  eindeutige pytest-Struktur (z. B. Codex-Hilfsskripte `p11rev3`). Kein erneuter Versuch ohne Prüfung.
- Gruppen 2–4 bleiben bis zur Gesamtprüfung von `.local`.
