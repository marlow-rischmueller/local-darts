# Aufgaben

## Aktuelle Priorität: PK-16 (stabiler Spielbetrieb nach dem ersten Live-Test)

Ziel: vollständiges 501-Double-Out-Spiel mit automatischer Erkennung, Korrektur und zuverlässiger Bestätigung
durch Entnahme. Reihenfolge und Stand: `docs/HANDOFF.md`. PK-15 (erster Live-Test 07.11.) ist durchgeführt,
Plan `docs/m3/PK-15-live501-spieltest.md`. Hardware erst nach Nutzermeldung.

Ablauf je Paket: Testagent → frischer Implementierungsagent → unabhängiges Codex-Review, gestartet vom Manager (E-30). Status: `OFFEN`, `TESTS`, `IMPL`, `REVIEW`, `FERTIG`, `REVIEW_AUSSTEHEND`.

| Paket | Ziel | Komponenten | Anforderungen / Fälle | Abhängig von | Status |
|---|---|---|---|---|---|
| PK-01 | X01-Kern, Event-Sourcing, Zustandsvertrag | `app/src/localdarts/game` | GAME-001…011, RULE-001, GAME-BASE-001/002; X01-01…19, EVT-01…04, 07, 08, 11, 12, 13, 14, 17 | – | FERTIG (Codex Runde 4 FREIGABE) |
| PK-02 | Append-only-Persistenz, Crash-Grenzen | `app/.../storage` | DATA-*, DATA-BASE-*; SYS-01…03 | PK-01 | FERTIG (Codex Runde 6 FREIGABE) |
| PK-03 | Kameraidentität per Bild, Frische, Status | `vision/.../cameras` | CAM-001…007, CAM-BASE-001; EVT-15, 16 | – | FERTIG (Runde 5, Grenzen dokumentiert) |
| PK-04 | Kalibrierung laden, Gültigkeit, Punkt→Segment | `vision/.../calibration` | CAL-BASE-001; SYS-10, 11 | PK-03 | FERTIG (Runde 7, Grenzen dokumentiert) |
| PK-05 | Erkennung und Board-Zustand, Replay gegen 45 Aufnahmen | `vision/.../detection` | DET-BASE-001/002; EVT-05, 06, 07 | PK-03, PK-04 | FERTIG (a Runde 5, b Runde 5, Grenzen dokumentiert) |
| PK-06 | Server, API, WebSocket, Sicherheit | `app/.../server` | SEC-001/002, SEC-BASE-001; SYS-07, 08 | PK-01, PK-02 | FERTIG (Codex Runde 2 FREIGABE) |
| PK-07 | TV-UI Hoch-/Querformat, Korrektur, manuelle Eingabe | `app/.../ui` | MVP §6 | PK-06 | FERTIG (Runde 6) |
| PK-08 | Vertikale Live-Strecke Dell | `app`, `vision` | MVP-Abnahmeidee | PK-05, PK-07 | a, b, c FERTIG (Codex FREIGABE, gemergt); offen Hardwarelauf, Spieltest |
| PK-09 | Backup, Restore | `app/.../storage` | BKP-*; SYS-04…06 | PK-02 | FERTIG (Runde 3 FREIGABE, gemergt) |
| PK-10 | Linsenmodell, Neukalibrierung aus Leerbildern | `vision/.../calibration` | CAL-BASE-001, Genauigkeit Doppel/Triple | PK-04 | FERTIG (Teil b Runde 3 FREIGABE, gemergt) |
| PK-05c | Fusion über Achsenschnitt, bessere Maske, Ursache der 24 `uneinig` | `vision/.../detection` | DET-BASE-001/002 | PK-05 | FERTIG mit Grenzen (Runde 5 FREIGABE im begrenzten Umfang, gemergt, 1 Replaytest rot siehe HANDOFF) |
| PK-11 | Aufnahmewerkzeug Ground Truth: Kern, Browser-Board, Pläne | `vision/.../dataset` | Auftrag 06.11. | PK-03, PK-04, PK-10 | FERTIG (a Runde 4, d Runde 1 FREIGABE; Probe und Teil 1 aufgenommen) |
| PK-12 | Optional, bei Bedarf: Kalibrierung mit beiden Ringkanten getrennt, boardspezifische Ringradien gemeinsam aus drei Kameras, ggf. `k2`; Farbunschärfe durch MJPG berücksichtigen, optional Nutzer-Messwerte des Boards; Bewertung an bestätigten Treffern nahe Drähten; Anwendung offline auf gespeicherte Daten | `vision/.../calibration` | E-19 | PK-11, Datensatz | OFFEN |
| PK-11f | `dataset correct` um `dart_set` erweitern, `anmerkungen.jsonl` aus Teil 1 übernehmen (H17A, HB2: tatsächlich Set 1), Set-Abdeckung von Teil 1 neu rechnen; Sektoren 6, 8, 9, 11, 13, 14 nur im Holdout prüfen; Holdout-Korrekturen im `report` filtern; `occlusion` ohne Vorgabewert erfragen | `vision/.../dataset` | Auftrag 06.11. | PK-11 | FERTIG (Runde 4 FREIGABE, gemergt) |
| PK-13 | Nutzerwunsch 06.11.2026: Maßstabsgetreue SVG-Boardgrafik aus `dataset/web/board.mjs` in die Spiel-UI übernehmen; erkannte Treffer des aktuellen Durchgangs werden an ihrer Position angezeigt, sofern das Browserfenster groß genug ist, sonst ausgeblendet | `app/.../ui`, Live-Strecke | MVP §6 | PK-07, PK-08 | OFFEN |
| PK-11g | Nutzerwunsch 06.11.2026, für künftige Aufnahmen: Pläne mit Umstecken planen, also einzelne Darts entfernen und an anderer Stelle neu setzen, wo das neue relevante Zustände ergibt, statt immer alle zu entfernen. Spart Entnahmen und Platzierungen; nur wo sinnvoll, Datensatz-Abdeckung darf nicht leiden. Vor Teil 2 und Holdout in `pk11_make_plans.py` einarbeiten | `vision/tools`, `vision/datasets/plans` | Auftrag 06.11. §4 | PK-11 | OFFEN |
| PK-14 | Erkennung gegen Probe und Teil 1 messen: je Szene Lagekorrektur aus `empty`, Trefferfeld, falsch `SICHER`, Anteil sicher, Positionsabweichung nur als Soll-Abstand, Laufzeit; Grundlage für PK-05c | `vision/.../evaluation` | Auftrag 06.11. §10 | PK-11, PK-11f | FERTIG (Runde 4 FREIGABE, gemergt) |
| PK-05d | Verfahren B, unabhängige Spitzenschätzung je Kamera | `vision/.../detection` | Auftrag 06.11. §10 | PK-14 | Negatives Experiment, nicht gemergt (E-24) |
| PK-05e | Leererkennung auf echten Bildern | `vision/.../detection` | MVP Entnahme | PK-05c | FERTIG mit Grenzen (gemergt) |
| PK-05f | Bewegung und Ruhe auf echten Bildern | `vision/.../detection` | MVP Live | PK-05c | FERTIG mit Grenzen (gemergt) |
| PK-16 | Nach erstem Live-501-Test 07.11.2026: Reviews von `2ef42c6`/`4840fc6`; 38 Live-Captures systematisch auswerten (falsch lokalisiert / nicht erkannt / Entnahmezustand); Leer-/Teilentnahme verbessern; 190 mm am Board prüfen; Leerbild-Neuaufnahme im Livebetrieb; vollständiges 501-Double-Out-Spiel | `app`, `vision/.../detection` | Live-Test 07.11. | PK-15 | OFFEN |
| PK-16a | 36 Live-Captures auswerten (Werkzeug + Bericht, Herkunftsklassen bestätigt/korrigiert/akzeptiert/unprüfbar), keine Parameteränderung | `vision/tools`, `docs` | Auftrag 11.11. §5A | PK-15 | FERTIG (Runde 5 FREIGABE, gemergt `681c7d4`) |
| PK-16b | Leerbild-Neuaufnahme im Livebetrieb (Worker-Kommando, UI-Knopf, Stabilitätsprüfung, Bestätigung) | `vision`, `app` | Auftrag 11.11. §5B | PK-16c | FERTIG (sieben Reviewrunden, Runde 7 FREIGABE, gemergt `df41192`; E-37); am Board 13.11. NICHT bestanden → PK-16h. Folgepunkt klein: Meldungen nennen den Knopf „Nächster Spieler · manuell bestätigen“ noch „Weiter“ |
| PK-16c | Entnahmeerkennung nach `docs/m3/PK-16c-entnahme-entwurf.md` (E-31), Leerradius zurück auf 350 mm | `vision/.../detection`, `vision/.../live.py` | Auftrag 11.11. Phase B, C | PK-16a | FERTIG (Runde 4 FREIGABE, gemergt `3ea26a5`); am Board 13.11. bestätigt (34/34 Aufnahmen durch Entnahme) |
| PK-16g | Lageausgleich vor der Differenz (Phasenkorrelation für Lage, Mittelwert für Helligkeit zwischen letztem Stand und aktuellem Bild), danach unveränderte Trefferauswertung; behebt Zusatztreffer bei plötzlichem Lagesprung mit steckenden Darts (3 Tests `xfail(strict)` in `test_pk16c_entnahme.py`); Nachweis Datensatzvergleich und Sicherheits-Sweep | `vision/.../detection/machine.py` | Entwurf PK-16c §8 | PK-16c | OFFEN |
| PK-16d | Statuszeile nachbessern (Worker-Bereitschaft, manueller Betrieb, Entnahmehinweise) | `app/.../static` | Review `2ef42c6` | – | FERTIG (Runde 3 FREIGABE, gemergt `08b219f`) |
| PK-16e | Roter Replaytest 20/130 mehrdeutige Kamerasichten: Ursache geklärt (`docs/m3/PK-16e-mehrdeutige-sichten.md`), Test `xfail(strict)` (E-33). Offen: Gabel- und Schattenmasken verbessern (S20), braucht Würfe mit bestätigter Wahrheit; Live 07.11.: 21 von 98 Sichten mehrdeutig, 25 von 36 Darts nur zwei Kameras | `vision/.../detection` | Auftrag 11.11. Phase D | Spieltest | Analyse FERTIG, Verbesserung OFFEN |
| PK-16f | Fehler der Wurferkennung im Live-Test: Analyse `docs/m3/PK-16f-live-wurffehler.md` (3 grobe Fehlortungen aus unverträglichen Achsenschnitten bzw. Einzelsicht, keine Doppelerkennung). Offen: Vorschlag bei `UNSICHER` plausibilisieren, `SICHER` unverändert | `vision/.../detection/fuse.py` | Auftrag 11.11. Phase D | PK-16c | Analyse FERTIG, Umsetzung OFFEN (nach PK-16b) |
| PK-16h | Leerbild-Neuaufnahme am Board immer abgelehnt („Kamera S15 ohne frische, zugeordnete Daten“): Schlussprüfung `live.py:841` misst Stempelalter nach ~1,5 s Archivierung gegen 1,0 s. Schlussprüfung auf Unverändertheit statt Alter, Test mit verzögerter Archivierung; danach Prüfpunkte 7–9 am Board | `vision/.../live.py`, Tests | Spieltest 2, 13.11. | PK-16b | FERTIG (Runde 1 FREIGABE, gemergt `6127211`); Prüfpunkte 7–9 am Board offen (wartet auf Licht/Bereitschaft) |
| PK-16i | Treffergenauigkeit: 14 von 90 Feldern falsch (16 %, Untergrenze), Fehler steigen mit Kamera-Spread (>100 mm: 9 von 15), 77 von 90 Darts nur aus zwei Kameras. Ursachenanalyse an den Captures (Spitze je Kamera, Paarwahl, Gating, dritte Sicht), danach Verbesserung; Vergleich mit Open-Source-Ansätzen erneut prüfen. Umfasst PK-16e/f | `vision/.../detection` | Spieltest 2, Nutzerbewertung „inakzeptabel“ | PK-16h | IN ARBEIT (E-38): PK-16i-1 FERTIG (Review Runde 5 FREIGABE, E-40/E-40a, gemergt `3b25a80`, Testnachtrag `60bf21b`); PK-16i-2 (Fusion, Kamera-Ablation) FERTIG (Review FREIGABE, gemergt `88618a8`; NIEDRIG-Nachtrag Overflow offen); Gesamttests integriert grün; Kameraausfall-Matrix PK-16k FERTIG 21.11. (Regel B, R10, Review 7 FREIGABE, gemergt `1033cb8`, E-56/E-59; Grenzen: einseitiges Wachstum 64 Generatorfälle, Bildrand 8/68); Erfolgskriterien in E-38 |
| PK-18a | Kameras/Worker beim Start des Werkzeugs vorbereiten, Spiel sofort nach „Spiel starten“ bereit | `app`, `vision/.../live.py` | Nutzerwunsch 13.11. | – | OFFEN |
| FERTIG (gemergt `bc1c886`) (Sonnet High, Worktree `pk18b`) |
| PK-18c | Checkout-Vorschläge im Checkout-Bereich anzeigen | `app` (Regeln/UI) | Nutzerwunsch 13.11. | – | FERTIG (Review 2 FREIGABE, gemergt `644e462`) |
| PK-18d | Manueller Nachtrag: leeres Feld Dart 1–3 anklicken, Dart per Klick auf dem virtuellen Board platzieren (wie Korrektur mit Lupe; Feld + Lage) | `app` (UI) | Nutzerwunsch 21.11. (Live-Test B8) | – | OFFEN |
| PK-18e | Leerbild-Neuaufnahme gegen Kalibrierreferenz plausibilisieren (Hand/Arm im Bild ablehnen) | `vision/.../live.py` | Live-Test 21.11. B5 nicht ok | – | OFFEN |
| PK-18f | Globale Farb-/Helligkeitsänderung (Kamera-Weißabgleich beim Start) ohne Dauersperre erholen | `vision` | Live-Test 21.11. Start-Sperre S15 | – | OFFEN |
| PK-18g | Live-Worker startet ohne Git-Abfrage (Hänger 21.11.), Startzeit-Test | `vision/.../live_capture.py`, `recording/format.py` | Live-Test 21.11. | – | OFFEN (Priorität 1) |
| PK-18h | Testmodus: Bouncer kennzeichnen; Zähler „korrigiert“ nach späterem „Richtig“ | `app` | Live-Test 21.11. | – | OFFEN |
| PK-16j | a: Replay-Messwerkzeug `vision/tools/pk16j_replay.py` (Vorher-Nachher, Wahrheitsklassen, Kamera-Ablation) und Reparatur `pk16_live_auswertung.py`; b: Worker-Stop beim Serverende im Journal prüfen, Auswertungsdetails | `app`, `vision/tools` | Spieltest 2, E-38 | – | a FERTIG (Runde 2 FREIGABE, gemergt `9184bc1`, Baseline `.local/pk16j/baseline-4a7a2fa`); b OFFEN |
| PK-17a | Autodarts-Machbarkeit: Version, lesende Schnittstellen, Koordinaten, Parallelbetrieb Kameras (ohne Hardware) | `docs` | Auftrag 11.11. §7–9 | – | FERTIG (Bericht `docs/m3/PK-17a-autodarts-machbarkeit.md`) |
| PK-17b–d | Lesender Adapter, gemeinsame Trefferanzeige, Referenzdatenerfassung | – | Auftrag 11.11. §13 | PK-17a | zurückgestellt (E-32) |
| PK-19 | Aufnahmebedarf neue reale Testdaten, Trennung Entwicklung/Regression/Holdout | `docs` | Auftrag 20.11. §7 | – | FERTIG (`docs/m3/PK-19-aufnahmebedarf.md`) |
| PK-19a | Bestätigungsmodus: jeden Dart richtig/korrigiert/unklar erfassen, Dartmodell je Spiel, Ausgabe lesbar für `pk16j_replay.py` | `app`, `vision/tools` | Auftrag 20.11. §7.4 | PK-18b | FERTIG 21.11. (Review 7 FREIGABE, gemergt `bbd53ec`, E-58; Fix `18568ab`) |

- **PK-19b Ereignisaufnahme mit RAM-Ringpuffer** (E-49) – OFFEN, **erstes Folgepaket nach dem Live-Test** (Nutzer 21.11.). Offline-Paket: Ringpuffer je Kamera,
  Segmentierung Ruhe→Ereignis→Ruhe, asynchrone PNG-Kodierung, Lückenmarkierung im Format v1, RAM-Obergrenze, Tests mit
  simulierter Quelle; Replay-Kompatibilität mit `feed_timed`. Kein Kamerazugriff bis Aufnahmetermin.

- **PK-19c** (E-51): Vision-Worker liefert für `kamera_zuordnung_unklar`/MEHRDEUTIG eine Board-Capture-Referenz (bzw. über PK-19b-Ereignisaufnahme); nach PK-16k-Merge, Pflicht vor nächstem Spieltest. FERTIG 21.11. (Review 2 FREIGABE, gemergt `303e99d`).

- **Replay-Adapter Bestätigungsexport** (`.local/prompts/pk19-replay-adapter-1.md`) – OFFEN, nach dem Live-Test (für den Test nicht nötig).
