# Aufgaben

## PK-15 – Live-501 am 07.11.2026 bis 19:00 MEZ (aktuelle Priorität)

Plan und Abnahme: `docs/m3/PK-15-live501-spieltest.md`. Alles außerhalb dieses
Spieltests ist bis zur Vorbereitung zurückgestellt. A: UI/Engine-Edition/Bericht
auf `feature/live501-ui` (IMPL, Tests separat RED nachgewiesen). B: Worker-Stopp,
Bildarchiv/Diagnose auf `feature/live501-worker` (IMPL). Maximal zwei Implementierer.
Manager führt Integration, relevante Suiten und unabhängige Reviews aus; Hardware
erst nach Nutzermeldung. Keine aktuelle Hardwarefreigabe und kein neues Verfahren B.

Ablauf je Paket: Testagent → frischer Implementierungsagent → Codex-Review durch Manager (Initialauftrag §4). Status: `OFFEN`, `TESTS`, `IMPL`, `REVIEW`, `FERTIG`, `REVIEW_AUSSTEHEND`.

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
| PK-16a | 38 Live-Captures auswerten (Werkzeug + Bericht, Herkunftsklassen bestätigt/korrigiert/akzeptiert/unprüfbar), keine Parameteränderung | `vision/tools`, `docs` | Auftrag 11.11. §5A | PK-15 | IMPL (Codex) |
| PK-16b | Leerbild-Neuaufnahme im Livebetrieb (Worker-Kommando, UI-Knopf, Stabilitätsprüfung, Bestätigung) | `vision`, `app` | Auftrag 11.11. §5B | PK-15 | IMPL (Codex) |
| PK-16c | Entnahmeerkennung verbessern (Ursache Teilentnahme, 190-mm-Review, Entwurf, Tests), roter Replaytest klären, Reviews `2ef42c6`/`4840fc6` | `vision/.../detection` | Auftrag 11.11. §6, §15 | PK-16a | OFFEN |
| PK-17a | Autodarts-Machbarkeit: Version, lesende Schnittstellen, Koordinaten, Parallelbetrieb Kameras (ohne Hardware) | `docs` | Auftrag 11.11. §7–9 | – | OFFEN |
| PK-17b–d | Lesender Adapter, gemeinsame Trefferanzeige, Referenzdatenerfassung | – | Auftrag 11.11. §13 | PK-17a | zurückgestellt bis Ergebnis |

