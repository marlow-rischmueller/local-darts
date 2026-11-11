# PK-16e – Roter Replaytest: mehrdeutige Kamerasichten

Stand 11.11.2026. Analyse durch Codex (read-only, `.local/reviews/pk16e-analyse-1.md`), Bewertung durch den Manager.
REPLAY auf vorhandenen Aufnahmen, kein Hardwaretest, keine Holdout-Daten, keine Parameteränderung.

## Befund (gemessen)

`test_real_single_throws_are_not_flagged_wholesale_as_ambiguous` lädt 45 Einzelwurf-Aufnahmen vom 24.10.
(`.local/oss_sandbox/dartscore_home/data/recordings`), 135 Sichten, 130 gefunden, **20 `mehrdeutig`** (Grenze 10 %).

| Auslösende Regel in `observe.py` | Sichten (mit Überschneidung) |
|---|---:|
| Gabel: Querlücke in benachbarten Abschnitten oder Gabelanteil ≥ 40 % | 12 |
| Reststruktur > 5 % | 5 |
| Zweite Komponentenfläche | 4 |
| Breite über 10 mm | 2 |
| Breite unter 3 mm | 2 |

- Die frühere Vermutung „`max_core_width_mm = 10`“ trifft nicht zu: ohne Obergrenze blieben 19, ohne beide
  Breitengrenzen 17 Sichten markiert.
- Alle 16 betroffenen Würfe sind `UNSICHER`, auch wenn man die Markierung rechnerisch entfernt. Die Markierung ändert
  aber die Kamerawahl und in 11 Fällen die Position (höchstens 3,2 mm), einmal das vorgeschlagene Feld. Ob richtig
  oder falsch, ist ohne Ground Truth nicht entscheidbar.
- Sichtprüfung: echte Überlagerungen und Schatten, keine zweiten Darts. Schwerpunkt Kamera S20 (10 von 20).
- **Live-Test 07.11. (36 Captures):** 21 von 98 gefundenen Sichten `mehrdeutig` (S20 12, S15 5, S16 4); 9 Darts mit
  Grund `mehrdeutig`, 9 `uneinig`, 6 `endpunkt`; 25 von 36 Darts nutzen nur zwei Kameras, 3 nur eine; 1 `SICHER`.

## Entscheidung (E-33)

Die Regeln und Grenzen der eingefrorenen Einzeldart-Auswertung bleiben unverändert: Eine Lockerung beseitigt den
roten Test nicht, macht keinen Wurf `SICHER` und ihre Sicherheitswirkung ist nur im Verbund belegt. Der Test bleibt
als Messung bestehen und ist als `xfail(strict=True)` mit Verweis auf dieses Dokument markiert; jede Verbesserung
schlägt damit sofort an. Das ist ein dokumentiertes Qualitätsdefizit, keine Freigabe.

Für den Spielbetrieb heißt das: Treffer werden weiter vorläufig als `UNSICHER` gebucht und sind korrigierbar.

## Folgearbeit

Gabel- und Schattenmasken gezielt verbessern, vor allem für S20. Voraussetzung sind Würfe mit bestätigter Wahrheit
unter der aktuellen Beleuchtung (nächster Spieltest mit Korrekturen, später Datensatz Teil 2). Abstimmung nur auf
Simulation, Dev und Probe; danach vollständiger Sicherheits-Sweep mit frischem Kontrollseed.
