# Anforderungsabdeckung v0.2 (Stand 12.12.2026)

Quelle: 172 Anforderungen v0.2. Sichtung per Code/Doku, ohne Testläufe; Hardwarenachweis gesondert (STATUS.md). Bewertung konservativ; Testdateien sind Belege, keine in dieser Sichtung ausgeführten Tests. Phasen: P0 Quellen-/Regelbereinigung, P1 offline isolierte Basis (a-g), P2 Kalibrierung, P3 bessere Erkennung, P4 neue TV-UI, P5 Alt-MVP-Breite, P6 Erweiterungen, M = Alt-MVP-Gate (F-01..F-27 vollständig, v. a. Teams/Bots/Basisstatistik).

## Legende
- UMGESETZT: Code mit konkretem Beleg (Pfade relativ zum Repo; Tests unter app/tests bzw. vision/tests). Hardwarenachweis ist damit nicht automatisch erbracht (Live-Genauigkeit siehe STATUS.md).
- TEILWEISE: Teil vorhanden, Lücke genannt.
- FEHLT: nicht im Code.
- NICHT_PRODUKT: Governance/Prozess/Entscheidung.
- UNKLAR: ohne Hardware/Nutzer nicht beurteilbar.

## Zählung
| Status | MUSS | Gesamt |
|---|---:|---:|
| UMGESETZT | 72 | 87 |
| TEILWEISE | 28 | 36 |
| FEHLT | 2 | 10 |
| NICHT_PRODUKT | 29 | 31 |
| UNKLAR | 5 | 8 |
| Summe | 136 | 172 |

NICHT_PRODUKT bezeichnet Governance, Prozess oder ersetzte Vorgaben.

## Matrix
| ID | Prio | Phase | Kurztitel | Status | Beleg/Lücke |
|---|---|---|---|---|---|
| PRD-001 | MUSS | P0 | Private Steel-Darts-Software, Weitergabe optional | NICHT_PRODUKT | Produktvision, kein Feature |
| OFF-001 | MUSS | P1 | Offline vollständig spielbar | UMGESETZT | Lokaler Spielbetrieb, Kalibrierung und Statistik: app/src/localdarts/server/app.py, static/neu/system.js, game/stats.py. |
| OFF-002 | MUSS | P1 | Lokale CPU-Ausführung ohne GPU | UNKLAR | Vision läuft auf Dell-CPU (STATUS.md); Last/Latenz live nicht gemessen |
| OS-001 | MUSS | P1 | Windows 11 Dell als Referenzziel | UMGESETZT | tools/Start-Live501.ps1; Tests auf Dell (docs/STATUS.md) |
| OPS-ENV-001 | MUSS | P0 | Dev/Test/Produktivdaten getrennt | NICHT_PRODUKT | Organisatorisch; Datenstamm außerhalb Repo nur Teilaspekt |
| GOV-001 | MUSS | P0 | Kein Commit/Push ohne Freigabe | NICHT_PRODUKT | Governance/Prozess |
| GOV-002 | MUSS | P0 | Freigabe bei Installation/Fremdcode/ADR | NICHT_PRODUKT | Governance/Prozess |
| GOV-003 | MUSS | P0 | Interviewentscheidungen haben Vorrang | NICHT_PRODUKT | Governance/Prozess |
| GOV-004 | MUSS | P0 | Arbeitspakete risikobasiert begrenzen | NICHT_PRODUKT | Governance/Prozess |
| GOV-005 | MUSS | P0 | Defaults von Entscheidungen unterscheiden | NICHT_PRODUKT | Governance/Prozess |
| CAM-001 | MUSS | P1 | Drei OV9732 parallel, überwacht | UMGESETZT | vision cameras/rig.py; 29,7 FPS je Kamera am Dell (STATUS.md) |
| CAM-002 | MUSS | P1 | Kameras unabhängig vom DSHOW-Index identifizieren | UMGESETZT | vision cameras/identity.py (SIFT-Referenz), test_cameras_identity.py |
| CAM-003 | MUSS | P1 | Kamerazuweisung mit Herkunft speichern | TEILWEISE | Referenzbilder je Kamera; Herkunft/Gültigkeit nicht als Zuweisungsdatensatz belegt |
| CAM-004 | MUSS | P1 | Bildqualität/FPS/Aussetzer erfassen | UMGESETZT | Kamerastatus und Messwerte: app/src/localdarts/server/static/neu/system.js; app/tests/test_camera_metrics.py. |
| CAM-005 | MUSS | P1 | Kameraausfall hält Scoring sicher an | UMGESETZT | live/bridge.py, test_pk16k_camera_outage.py (simuliert) |
| CAM-006 | MUSS | P1 | Wiederkehrende Kamera kontrolliert reinitialisieren | TEILWEISE | Nur simuliert (PK-16k); kein Hardwarenachweis |
| CAM-007 | MUSS | P1 | Start und manuell spielen mit 0–2 Kameras | UMGESETZT | server/settings.py live_worker=None; test_server_api.py |
| CAM-008 | KANN | P6 | Zwei-Kamera-Automatik als Option | FEHLT | Nicht vorhanden |
| CAL-001 | MUSS | P2 | Automatische Erstkalibrierung beim Fehlen | TEILWEISE | Geführte Kalibrierung in der App: app/src/localdarts/server/static/neu/system.js; automatischer Erststart beim Fehlen nicht belegt. |
| CAL-002 | MUSS | P2 | Geometrie/Orientierung aller Kameras ermitteln | UMGESETZT | vision calibration/fit_cli.py; Kalibrierung 2026-11-06_abend RMS ≤0,78 mm |
| CAL-003 | MUSS | P2 | Kalibrierung mit Lichtring und leerem Board | TEILWEISE | dataset/calibrate.py: Nutzer bestätigt leer; Lichtringprüfung fehlt |
| CAL-004 | MUSS | P2 | Kalibrierergebnis mit Güte anzeigen und speichern | UMGESETZT | Güte, Vergleich und Raster in app/src/localdarts/server/static/neu/system.js; app/tests/test_calibration_job.py; HW4-N 6. |
| CAL-005 | MUSS | P2 | Begründeter Fehler bei Scheitern | UMGESETZT | Kalibrierauftrag und Fehleranzeige: app/src/localdarts/server/app.py, static/neu/system.js; app/tests/test_calibration_job.py. |
| CAL-006 | MUSS | P2 | Manuelle Punktkorrektur mit Lupe/Pfeiltasten | FEHLT | Nur Dart-Positionskorrektur (correction.js), keine Kalibrierpunkte |
| CAL-007 | MUSS | P2 | Drift prüfen, nur Empfehlung | UMGESETZT | Drift-Hinweis mit Prüfempfehlung: app/src/localdarts/server/static/neu/system.js; vision/src/localdarts_vision/calibration/session.py; HW4-N 6. |
| CAL-008 | SOLL | P2 | Schnelle Nachkalibrierung ca. 30 s | TEILWEISE | App-Kalibrierablauf vorhanden; Dauerziel nicht allgemein nachgewiesen (docs/STATUS.md HW2). |
| CAL-009 | MUSS | P2 | Schnellverfahren gegen lange vergleichen | TEILWEISE | RMS-Vergleich bisher/neu in app/src/localdarts/server/static/neu/system.js; Vergleich Schnellverfahren gegen lange Kalibrierung nicht belegt. |
| CAL-010 | MUSS | P2 | Kalibriergüte an Referenzpunkten messen | TEILWEISE | CV-RMS gemessen; unabhängige Referenzpunkte/Grenzwerte nicht freigegeben |
| GAME-001 | MUSS | P1 | X01 mit 1–4 Spielern und Solo | UMGESETZT | app/src/localdarts/game/config.py MAX_PLAYERS; test_config.py |
| GAME-002 | MUSS | P1 | 501 Standard, In/Out konfigurierbar | UMGESETZT | app/src/localdarts/game/config.py InRule/OutRule; test_in_out_rules.py |
| GAME-003 | MUSS | P1 | Legs/Sets und Siegermittlung | UMGESETZT | app/src/localdarts/game/scoring.py; test_legs_sets.py |
| GAME-004 | MUSS | P1 | Jeden Dart einzeln vorläufig dokumentieren | UMGESETZT | app/src/localdarts/game/events.py DART_RECORDED; storage/store.py |
| GAME-005 | MUSS | P1 | Durchgang vorläufig beenden, final nach Entnahme | UMGESETZT | app/src/localdarts/game/state.py VisitPhase; test_board_finalization.py |
| GAME-006 | MUSS | P1 | Unsichere Darts vorläufig mit Kennzeichnung | UMGESETZT | server/static/app.js (UNSICHER); confirmation_ui.js |
| GAME-007 | MUSS | P1 | Entnahme prüfen, Nächster-Spieler-Button | UMGESETZT | app/src/localdarts/game/commands.py ManualNext; test_board_finalization.py |
| GAME-008 | MUSS | P1 | Automatik erst bei geeignetem Board scharf | UMGESETZT | app/src/localdarts/game/state.py AUTOMATIK_GESPERRT, ObserveBoard |
| GAME-009 | MUSS | P1 | Durchgang nach Absturz wiederherstellen | UMGESETZT | server/app.py /resume, RECOVERY_PRUEFUNG; test_storage_crash.py |
| GAME-010 | MUSS | P1 | Darts/Durchgänge nachträglich korrigieren | UMGESETZT | app/src/localdarts/game/commands.py CorrectDart; test_corrections.py |
| GAME-011 | MUSS | P1 | Konflikt bei historischer Korrektur anzeigen | UMGESETZT | app/src/localdarts/game/state.py HISTORISCH_KONFLIKT |
| GAME-012 | MUSS | P4 | Bereichswechsel pausiert Buchung | TEILWEISE | Manuelle Pause (test_pause_modes.py); kein Bereichswechsel/Einblendungs-Logik |
| GAME-013 | MUSS | P1 | Schnelle Darts/Spielerwechsel ohne Vertauschung | TEILWEISE | test_invariants.py simuliert; live am Board nicht belegt |
| GAME-014 | MUSS | M | Profile, Gäste und Teams | UMGESETZT | Profile, Gäste und Teams: app/src/localdarts/storage/profiles.py; app/tests/test_profiles.py, test_teams.py; E-73. |
| GAME-015 | MUSS | M | Basisstatistik, Checkout-Hilfe, Restscore-Anzeigen | UMGESETZT | Statistik und Checkout-Hilfe: app/src/localdarts/game/stats.py, checkout_hint.py; app/tests/test_stats.py. |
| DET-001 | MUSS | P1 | Bewährten Erkennungspfad als Vergleich erhalten | NICHT_PRODUKT | ADR-0005: eigener Kern, dartscore nur Referenz |
| DET-002 | MUSS | P3 | Einschläge von Störungen unterscheiden | TEILWEISE | detection/machine.py; Live-Test 1 (21.11.): 101/105 Feld richtig, 0 Phantom, 0 falsch SICHER; ältere Messung 13.11. 14/90 falsch |
| DET-003 | MUSS | P3 | Ergebnis mit Score, Position, Unsicherheit | UMGESETZT | detection/fuse.py; docs/schnittstellen/PK-05-erkennung.md |
| DET-004 | MUSS | P3 | Entnahme/Board-Leer zuverlässig erkennen | UMGESETZT | test_pk16c_entnahme.py; live 34/34 Entnahmen (STATUS 13.11.) |
| DET-005 | SOLL | P3 | Eigene Schaftlinien-/Mehrkameraschnitt-Erkennung | TEILWEISE | detection/fuse.py Fusion; Schaftlinienverfahren offen |
| DET-006 | MUSS | P3 | Schattenauswertung/Vergleichsmodus | FEHLT | Nur Offline-Replay (evaluation/), kein Live-Shadow |
| DET-007 | SOLL | P3 | Verfahren wählbar (klassisch/Linien/Hybrid) | FEHLT | Nicht vorhanden |
| DET-008 | MUSS | P3 | Diagnosemodus standardmäßig aus, schaltbar | UMGESETZT | Diagnoseaufnahmen per UI schaltbar, standardmäßig aus: E-109; app/tests/test_live_capture_diagnostics.py. |
| DET-009 | MUSS | P3 | Scoringqualität nach Trefferklassen messen | TEILWEISE | Live-Daten nach Trefferklasse und Drahtnähe: `vision/tools/erkennung_kennzahlen.py`, `docs/analysen/erkennung-kennzahlen-2026-12.md`; Basis sind Nutzerkorrekturen, keine unabhängige Ground Truth je Klasse (D/T/Bull mit kleinen Zahlen); Replay: evaluation/score.py |
| DET-010 | SOLL | P3 | Trefferquote um 99 % anstreben | UNKLAR | Qualität live ungenügend, kein Ziel messbar |
| PERF-001 | MUSS | P1 | Erkennungslatenz mit Perzentilen messen | TEILWEISE | HW2 Bild zu Buchung inklusive Perzentil dokumentiert; Einschlag bis Score weiterhin nicht vollständig gemessen (docs/STATUS.md HW2). |
| PERF-002 | SOLL | P3 | 0,5 s/0,3 s Latenzziele | UNKLAR | Ohne Livemessung nicht beurteilbar |
| PERF-003 | MUSS | P1 | CPU/RAM/FPS getrennt messen | TEILWEISE | Kamera-FPS gemessen; CPU/RAM/UI-Last nicht dokumentiert |
| PERF-004 | MUSS | P1 | Spielbetrieb vor Hintergrundlast schützen | UNKLAR | Keine Lastmessung vorhanden |
| PERF-005 | MUSS | P3 | Entnahme→bereit, Folgedart messen | UNKLAR | Erfordert Hardwaremessung |
| REL-001 | MUSS | P1 | Mehrstündige Stabilitätstests | UNKLAR | Nicht dokumentiert |
| REL-002 | SOLL | P6 | 12/24-h-Dauertests | UNKLAR | SOLL P6, nicht geplant |
| REL-003 | MUSS | P1 | Eingriffe pro 100 Darts dokumentieren | UMGESETZT | Werkzeug `vision/tools/erkennung_kennzahlen.py` (Eingriffe je 100 Auto-Darts je Match/Tag/gesamt, Wilson-Intervall); Analyse `docs/analysen/erkennung-kennzahlen-2026-12.md` (E3, 17.12.: 6,4 je 100 ab 01.12.) |
| GT-001 | MUSS | P1 | Verifizierte Soll-Segmente protokollieren | UMGESETZT | vision evaluation/truth.py; dataset hand_platziert |
| GT-002 | MUSS | P1 | Positionsreferenz-Datensatz | TEILWEISE | 85 handplatzierte Darts; mm-Referenz begrenzt (evaluation/lage.py) |
| GT-003 | MUSS | P1 | Schwierige/uneindeutige Treffer erfassen | UMGESETZT | dataset/coverage.py; test_dataset_pk11f_coverage.py |
| GT-004 | MUSS | P1 | Splits Training/Validierung/Abnahme trennen | UMGESETZT | test_dataset_pk11f_holdout.py |
| GT-005 | MUSS | P1 | Geführte Aufnahme 0–3 Darts, Sequenzen | UMGESETZT | dataset/plan.py, session.py; PK-11 |
| GT-006 | MUSS | P1 | Datensatzumfang stufenweise erweitern | TEILWEISE | Nur 85 Platzierungen; Umfangsbegründung offen |
| QA-001 | MUSS | P0 | Testgetriebene Entwicklung | NICHT_PRODUKT | Prozess/QA |
| QA-002 | MUSS | P1 | Reproduzierbare lokale Tests | NICHT_PRODUKT | Prozess/QA |
| QA-003 | MUSS | P0 | Unabhängiger Prüfagent | NICHT_PRODUKT | Prozess/QA |
| QA-004 | MUSS | P0 | Freigabe je Arbeitspaket | NICHT_PRODUKT | Prozess/QA |
| QA-005 | MUSS | P0 | Positiv-/Negativtests und Trace | NICHT_PRODUKT | Prozess/QA |
| DATA-001 | MUSS | P1 | Dart-Rohereignisse mit Provenienz | TEILWEISE | Ereignisse und Profile vorhanden: app/src/localdarts/storage/store.py, profiles.py; vollständige Provenienz je Rohereignis prüfen. |
| DATA-002 | MUSS | P1 | Korrekturen ohne Verlust der Rohdaten | UMGESETZT | store.py Trigger events_no_update/delete; annotations |
| DATA-003 | MUSS | P1 | Unbekannte/geschätzte Position kennzeichnen | TEILWEISE | report.py position_contract; Zielabsicht nicht erfasst |
| DATA-004 | MUSS | P1 | Zeitstempel/Pausen für Dauerstatistik | UMGESETZT | Aktive Zeit und Pausen aus Events: app/src/localdarts/game/stats.py; app/tests/test_stats.py; E-74. |
| DATA-005 | MUSS | P1 | Schemaversionierung, Migration, Import/Export | TEILWEISE | store.py Schema v1→v2; Import/Export fehlt |
| STAT-001 | MUSS | M | Match-/Legstatistik (Average, First 9) | UMGESETZT | Average und First 9: app/src/localdarts/game/stats.py; app/tests/test_stats.py; E-70. |
| STAT-002 | MUSS | P4 | Heatmap je Spieler/Match/Leg | TEILWEISE | Heatmap je Spieler und Match: app/src/localdarts/server/static/neu/endstats.js; Filter je Leg nicht belegt (E-74). |
| STAT-003 | SOLL | P5 | First 9/12/15, Single-Dart-Average | TEILWEISE | First 9 und Average: app/src/localdarts/game/stats.py; First 12/15 und Single-Dart-Average nicht vollständig belegt. |
| STAT-004 | SOLL | P5 | Spiel-/Leg-Dauerstatistik | UMGESETZT | Aktive Match- und Legzeiten aus Ereignissen: app/src/localdarts/game/stats.py; E-74. |
| STAT-005 | SOLL | P5 | Checkout-Quote und -Effizienz | UMGESETZT | Checkout-Statistik: app/src/localdarts/game/stats.py, server/stats_extended.py; app/tests/test_stats_extended.py; E-70. |
| STAT-006 | SOLL | P5 | Doppelversuche analysieren | TEILWEISE | Checkout-Zieldaten in app/src/localdarts/server/stats_extended.py; vollständige Erfassung tatsächlicher Doppelversuche nicht belegt (E-70). |
| STAT-007 | SOLL | P5 | Trefferhäufigkeit, 100+/140+/180 | UMGESETZT | Trefferhäufigkeiten und hohe Aufnahmen: app/src/localdarts/game/stats.py; app/tests/test_stats.py; E-70. |
| STAT-008 | SOLL | P5 | Gruppierung, Trends, Bot-Vergleich | TEILWEISE | Profilvergleich und Trends: app/src/localdarts/server/stats_compare.py, stats_extended.py; Bot-Vergleich nicht vollständig belegt. |
| STAT-009 | SOLL | P5 | Trainingshistorie und Pläne | TEILWEISE | Trainingshistorie und Ziele: app/src/localdarts/server/static/neu/profileprefs.js; vollständige Trainingspläne nicht belegt. |
| STAT-010 | MUSS | P1 | Statistik aus Ereignisverlauf neu berechenbar | UMGESETZT | GameState.apply Replay; test_replay_determinism.py |
| RULE-001 | MUSS | P1 | X01-Wahrheitstabelle | UMGESETZT | test_x01_table.py, test_x01_cases.py |
| RULE-002 | MUSS | P1 | Lokale Regelhilfe je Modus | UMGESETZT | Lokale Regelhilfe: app/tests/test_help_display_browser.py; E-75, E-133. |
| RULE-003 | MUSS | M | Teamregeln bestätigen | UMGESETZT | Teamregeln bestätigt E-73; Implementierung app/tests/test_teams.py. |
| RULE-004 | MUSS | P5 | Ausbullen-Regeln | TEILWEISE | Regeln und Modus: app/src/localdarts/game/modes/bull_off.py; app/tests/test_bull_off.py. Kamera-Messgenauigkeit nicht abgenommen, Modus bleibt Vorschau. |
| RULE-005 | MUSS | P5 | RandomCricket-Regeln | UMGESETZT | Random Cricket: app/src/localdarts/game/modes/cricket.py; app/tests/test_scoring_cricket_random.py; E-133. |
| RULE-006 | MUSS | P5 | Regelfreigabe je neuem Modus | NICHT_PRODUKT | Prozess vor Implementierung |
| MODE-001 | MUSS | P1 | 501 Standard, 301/701 konfigurierbar | UMGESETZT | app/src/localdarts/game/config.py START_SCORES, rules_version |
| MODE-002 | SOLL | P5 | Cricket-Varianten | UMGESETZT | Cricket-Varianten: app/src/localdarts/game/modes/cricket.py; app/tests/test_scoring_cricket_standard.py und test_scoring_cricket_random.py. |
| MODE-003 | SOLL | P5 | Sieben Trainingsmodi | UMGESETZT | Trainingsmodi unter app/src/localdarts/game/modes/; z. B. target_training.py, checkout_training.py, segment_training.py und round_the_world.py. |
| MODE-004 | SOLL | P5 | Catch 40, Highscore u. a. | UMGESETZT | Catch 40 und Highscore: app/src/localdarts/game/modes/catch_40.py, highscore.py; app/tests/test_scoring_catch_40.py. |
| MODE-005 | SOLL | P5 | Partyspiele inkl. Elimination | UMGESETZT | Partyspiele einschließlich Elimination: app/src/localdarts/game/modes/killer.py, gotcha.py; app/tests/test_scoring_elimination.py. |
| MODE-006 | SOLL | P5 | Lokales Turnier | UMGESETZT | Lokale Turniere: app/src/localdarts/server/tournaments.py; app/tests/test_tournaments.py. |
| MODE-007 | SOLL | P5 | Arcade-Spiele erhalten | UMGESETZT | Arcade-Modi: app/src/localdarts/game/modes/bingo.py, golf.py, treasure_hunt.py; HW4-N, docs/TASKS.md. |
| MODE-008 | KANN | P6 | Neue Arcade-Spiele | UMGESETZT | Bingo, Golf, Schatzsuche, Weltraum-Abwehr und Schiffe versenken: app/src/localdarts/game/modes/; E-142, HW4-N in docs/TASKS.md (freigegeben). |
| BOT-001 | MUSS | M | Lokale Bots mit Spielstärke | UMGESETZT | Lokale Bots und Spielstärken: app/tests/test_bots.py; E-101. |
| BOT-002 | KANN | P6 | Personalisierter Bot/Ghost | TEILWEISE | Ghost-Bots: app/tests/test_ghost_bots.py; vollständige Personalisierung nicht belegt. |
| UI-001 | MUSS | P4 | Alle Funktionen am TV per Maus/Tastatur | TEILWEISE | Kalibrierung, Kamera, Profile und Statistik in App; vollständige Bedienbarkeit aller Funktionen nicht nachgewiesen: static/neu/system.js, profiles.js. |
| UI-002 | MUSS | P4 | Dashboard, Schnellstart, Wiederaufnahme | UMGESETZT | Startansicht und Vorlagen: app/src/localdarts/server/static/neu/main.js; app/tests/test_tournament_start_and_templates.py. |
| UI-003 | MUSS | P4 | Dunkle Sportansicht, Statusleiste | UMGESETZT | static/app.css, app.js; test_ui_browser.py |
| UI-004 | MUSS | P4 | Virtuelles Board mit Positionen | UMGESETZT | static/board.js; test_ui_browser.py |
| UI-005 | MUSS | P4 | Mehrere Spieler gleichzeitig, kompakte Ansicht | UMGESETZT | Kompakte Mehrspieleransicht: app/tests/test_large_lineups_browser.py; docs/STATUS.md F3.8b. |
| UI-006 | MUSS | P4 | Drei anklickbare Dartfelder | UMGESETZT | app.js Dart-Slots; test_correction_browser.py |
| UI-007 | MUSS | P4 | Korrektur per Board, Segmente, Tastaturkürzel | UMGESETZT | Board-/Segmentkorrektur und Tastatureingabe: app/src/localdarts/server/static/correction.js; app/tests/test_keyboard_entry_browser.py. |
| UI-008 | MUSS | P4 | Viewport/TV/DPI/Resize ohne Datenverlust | TEILWEISE | Viewport-Matrix als Browsertest: app/tests/test_viewport_matrix_browser.py; reale TV-/DPI-Abnahme offen (E-75). |
| UI-009 | SOLL | P4 | Adaptive Ansichten, wählbare Layouts | FEHLT | Nicht vorhanden |
| UI-010 | KANN | P6 | Layout-Editor, Themes | FEHLT | Nicht vorhanden |
| UI-011 | MUSS | P4 | Tastaturbedienung, Fokus, Kontrastoptionen | TEILWEISE | Fokus und Anzeigeoptionen: app/tests/test_help_display_browser.py, test_keyboard_entry_browser.py; vollständige Bedienbarkeit nicht belegt (E-75). |
| UI-012 | SOLL | P5 | Animationseffekte 140/180 | FEHLT | Nicht vorhanden |
| UI-013 | KANN | P6 | Live-Kamerabilder in UI | FEHLT | Nicht vorhanden |
| UI-014 | MUSS | P4 | Viewport-Tests und 55-Zoll-Abnahme | TEILWEISE | Viewport-Matrix: app/tests/test_viewport_matrix_browser.py; 55-Zoll-Abnahme offen (E-75). |
| UI-015 | SOLL | P5 | TV-Vorlagen und Profilpräferenzen | TEILWEISE | Profilpräferenzen: app/src/localdarts/server/static/neu/profileprefs.js; vollständige TV-Vorlagen nicht belegt. |
| PROF-001 | MUSS | M | Lokale Profile, Gast, Avatar | UMGESETZT | Lokale Profile, Gäste und Avatare: app/src/localdarts/storage/profiles.py; app/tests/test_profiles.py. |
| PROF-002 | SOLL | P5 | Achievements/Badges | UMGESETZT | Meilensteine: app/src/localdarts/server/milestones.py; app/tests/test_milestones.py. |
| PROF-003 | KANN | P6 | Selfie/Fotomediathek | FEHLT | Nicht vorhanden |
| BKP-001 | MUSS | P1 | Tägliche/vor-Update-Sicherung, Restore | UMGESETZT | Server-Sicherungen bei Start/täglich/vor Update und Restore: app/src/localdarts/server/backups.py; app/tests/test_server_backups.py; E-99. |
| BKP-002 | MUSS | P1 | Backupgenerationen und Aufbewahrung | UMGESETZT | backup.py RotationPolicy 7/4/3; test_backup.py |
| BKP-003 | MUSS | P1 | Backups prüfen, Restore testen | UMGESETZT | backup.py verify_backup, RestoreRefused; test_backup_review_2.py |
| BKP-004 | SOLL | P5 | Backup auf Netzwerkordner | UMGESETZT | Netzwerksicherung: app/src/localdarts/storage/network_backup.py; app/tests/test_server_network_backup.py. |
| PRIV-001 | MUSS | P1 | Keine permanente Rohkameraspeicherung | UMGESETZT | Captures nur mit --test-data-dir (tools/Start-Live501.ps1) |
| PRIV-002 | MUSS | P1 | Zeitbegrenzung Diagnosebilder (30 Tage) | UMGESETZT | 30-Tage-Löschung beim neuen Aufnahmelauf mit Bestandsschutz: vision/src/localdarts_vision/live_capture.py; vision/tests/test_live_capture_retention.py; E-157. |
| PRIV-003 | MUSS | P1 | Keine Geheimnisse/Daten in Git/Logs | TEILWEISE | .local ignoriert, Daten außerhalb Repo; Log-Prüfung fehlt |
| SEC-001 | MUSS | P1 | API/UI nur lokal erreichbar | UMGESETZT | server/settings.py Loopback; test_server_security.py |
| SEC-002 | MUSS | P1 | Schreibende API-Aktionen schützen | UMGESETZT | server/security.py Host/Origin-Prüfung; test_server_security.py |
| SEC-003 | SOLL | P6 | Heimnetz-Modus mit Kopplung | FEHLT | Nicht vorhanden (SOLL P6) |
| SEC-004 | MUSS | P1 | RDP/SSH getrennt von App-API | NICHT_PRODUKT | OS-Konfiguration |
| SEC-005 | MUSS | P0 | dartscore-Audit | NICHT_PRODUKT | Dokumentierter Audit (docs/m0) |
| SEC-006 | MUSS | P1 | Kein unzulässiger Fremdcode/Gewichte | NICHT_PRODUKT | Prozess/Lizenz (ADR-0002) |
| SEC-007 | MUSS | P1 | Keine Telemetrie/Auto-Updatesuche | UMGESETZT | Kein Netzwerk-/Updatecode in app/src, vision/src |
| OPS-001 | MUSS | P1 | Autostart nach Windows-Login | NICHT_PRODUKT | Autostart ausdrücklich durch Desktop-Verknüpfung ersetzt: E-89; tools/Install-Verknuepfung.ps1. |
| OPS-002 | MUSS | P1 | Update mit Sicherung und Rollback | UMGESETZT | Update mit Vorab-Backup und Rollback: tools/Update-LocalDarts.ps1; app/tests/test_install_update_tools.py; E-103. |
| OPS-003 | MUSS | P1 | Reproduzierbare Dell-Installation | UMGESETZT | Installationswerkzeug: tools/Install-LocalDarts.ps1; app/tests/test_install_update_tools.py; Dell-Hardwarenachweis gesondert. |
| OPS-004 | MUSS | P1 | M1a vision/ und Replay erhalten | NICHT_PRODUKT | Erhaltungsregel |
| OPS-005 | MUSS | P1 | Begrenzte Logs mit sicherem Export | TEILWEISE | Begrenzte Logwarteschlange und Diagnoseexport: app/src/localdarts/server/log_queue.py; app/tests/test_diagnose_export.py; vollständige Geheimnisprüfung offen. |
| MIG-001 | MUSS | P0 | Übernahme-/Ablöseplan | NICHT_PRODUKT | Dokumentation |
| GOV-006 | MUSS | P0 | M1b nur gegen Originalkriterien | NICHT_PRODUKT | Governance/Prozess |
| GOV-007 | MUSS | P0 | 27-F-Pflichtenheft als Zielvertrag | NICHT_PRODUKT | Governance/Prozess |
| GOV-008 | MUSS | P0 | Getrennte Testgates je Meilenstein | NICHT_PRODUKT | Governance/Prozess |
| GOV-009 | MUSS | P0 | Produktiv-/Testdaten Dell trennen | NICHT_PRODUKT | Governance/Prozess |
| NAME-001 | KANN | P4 | Eigener Produktname | NICHT_PRODUKT | Entscheidung, kein Feature |
| SND-001 | KANN | P6 | Ansagen und Audio | UMGESETZT | Offline-Punkteansage Deutsch/Englisch über Windows-Stimmen: app/src/localdarts/server/static/caller.js; app/tests/ui/caller.test.mjs, test_caller_browser.py; Stimmen am Board noch zu prüfen. |
| MODE-009 | SOLL | P5 | 170er-Finishmodus | UMGESETZT | 170er-Finish: app/tests/test_scoring_finish_170.py; Spielmodi unter app/src/localdarts/game/modes/. |
| MODE-010 | SOLL | P5 | Trainingsergebnisse mit Profil koppeln | UMGESETZT | Training mit Profilbezug: app/tests/test_profile_training.py; app/src/localdarts/server/static/neu/profileprefs.js. |
| DATA-006 | MUSS | M | Lokaler Datenexport Historie/Statistik | TEILWEISE | Match-Report und Statistik-API: app/src/localdarts/server/report.py, profile_stats.py; vollständiger Historien-/Statistikexport nicht belegt. |
| UI-016 | MUSS | P4 | dartscore-UI als Fallback | NICHT_PRODUKT | ADR-0005: eigener Kern, kein dartscore-Einsatz |
| GOV-010 | SOLL | P5 | Erweiterungsregister für Ideen | NICHT_PRODUKT | Governance/Prozess |
| NFR-001 | MUSS | P1 | Browserübergreifende lokale Nutzung | UNKLAR | Nur Browsertests, vereinbarte Browserliste nicht belegt |
| NFR-002 | MUSS | P1 | Modul-/API-Grenzen dokumentiert | UMGESETZT | docs/schnittstellen/PK-01..14; CONFIRMATION_VERSION |
| DET-BASE-001 | MUSS | P1 | Sicherer Erkennungs-/Ereignisvertrag | UMGESETZT | PK-05-erkennung.md; test_detection_safety_sweep.py |
| DET-BASE-002 | MUSS | P1 | Sicherer Board-leer/Entnahme-Vertrag | UMGESETZT | PK-05e-leererkennung.md; test_detection_empty.py |
| CAM-BASE-001 | MUSS | P1 | Kameraidentität, Frame-Frische, Geometriezuordnung | UMGESETZT | cameras/health.py, identity.py; PK-16k |
| CAL-BASE-001 | MUSS | P1 | Gültiger manueller Kalibrierpfad | UMGESETZT | Kalibrierung 2026-11-06_abend; Start-Live501.ps1 prüft Dateien |
| GAME-BASE-001 | MUSS | P1 | Betriebs-/Bewertungs-/Boardzustand getrennt | UMGESETZT | app/src/localdarts/game/state.py OperatingMode/VisitPhase/BoardState |
| GAME-BASE-002 | MUSS | P1 | Aktionen idempotent, versionsgeprüft | UMGESETZT | app/src/localdarts/game/commands.py command_id, revision; test_command_protocol.py |
| GAME-BASE-003 | MUSS | P1 | Pause/Gerätefehler/Resume sicher | UMGESETZT | test_pause_modes.py; RECOVERY_PRUEFUNG |
| DATA-BASE-001 | MUSS | P1 | Ereignis erst nach konsistenter Persistenz bestätigen | UMGESETZT | storage/store.py Transaktion; test_storage_crash.py |
| DATA-BASE-002 | MUSS | P1 | Mindestdatensatz inkl. Kalibrierversion | UMGESETZT | Ereignis `CALIBRATION_BOUND` (Ordner + SHA-256) vor der ersten Kamerabuchung je Match (`live/bridge.py` `_record_calibration`, `game/match.py`), im Match-Bericht (`server/report.py`); Tests `test_live_bridge.py`; Kalibrierwechsel nur ohne gebundenes Spiel. Echtdaten 17.12. (E4): 16/16 Matches mit Kameradarts seit 01.12. gebunden |
| DATA-BASE-003 | MUSS | P1 | Automatische Spielzeit nur aktive Zeit | UMGESETZT | Aktive Zeit ohne Pause: app/src/localdarts/game/stats.py; E-74. |
| BKP-BASE-001 | MUSS | P1 | Backup umfasst Korrekturen, Konfiguration, Kalibrierung | TEILWEISE | Server-Backup eingebunden: app/src/localdarts/server/backups.py; vollständiger Umfang aller Konfigurationen und Kalibrierungen nicht belegt. |
| PRIV-BASE-001 | MUSS | P1 | Aufbewahrung/Löschen je Datenart | TEILWEISE | Diagnosebilder mit 30-Tage-Regel und Bestandsschutz (E-157); vollständige Löschverwaltung je Datenart nicht belegt. |
| SEC-BASE-001 | MUSS | P1 | Alle Endpunkte gegen LAN-Zugriff/Übergröße | UMGESETZT | server/security.py HTTP+WebSocket, max_body_bytes |
| GT-BASE-001 | MUSS | P1 | Fallfamilien gemeinsam in Split | UMGESETZT | test_dataset_pk11f_holdout.py |
| QA-BASE-001 | MUSS | P0 | Prüfabsicht von Nachweis trennen | NICHT_PRODUKT | Prozess/QA |
| OPS-BASE-001 | MUSS | P1 | Offline-Kaltstart, Build-Herkunft | NICHT_PRODUKT | Nachweisprozess |
| STAT-BASE-001 | MUSS | P1 | Statistikformeln vorab spezifizieren | NICHT_PRODUKT | Spezifikation/Doku |
| M1B-EVID-001 | MUSS | P0 | M1b-Kriterien mit Nachweis abgleichen | NICHT_PRODUKT | Nachweisprozess |

## Verbleibende MUSS-Lücken

Die Matrix enthält den jeweiligen konkreten Rest; Hardware- und Abnahmenachweise stehen gesondert in `docs/STATUS.md`.

- **FEHLT:** CAL-006, DET-006.
- **TEILWEISE:** CAM-003, CAM-006, CAL-001, CAL-003, CAL-009, CAL-010, GAME-012, GAME-013, DET-002, DET-009, PERF-001, PERF-003, RULE-004, GT-002, GT-006, DATA-001, DATA-003, DATA-005, STAT-002, UI-001, UI-008, UI-011, UI-014, PRIV-003, OPS-005, DATA-006, BKP-BASE-001, PRIV-BASE-001.
- **UNKLAR:** OFF-002, PERF-004, PERF-005, REL-001, NFR-001.

## SOLL/KANN offen

- **SOLL:** CAL-008 (TEILWEISE), DET-005 (TEILWEISE), DET-007 (FEHLT), DET-010 (UNKLAR), PERF-002 (UNKLAR), REL-002 (UNKLAR), STAT-003 (TEILWEISE), STAT-006 (TEILWEISE), STAT-008 (TEILWEISE), STAT-009 (TEILWEISE), UI-009 (FEHLT), UI-012 (FEHLT), UI-015 (TEILWEISE), SEC-003 (FEHLT).
- **KANN:** CAM-008 (FEHLT), BOT-002 (TEILWEISE), UI-010 (FEHLT), UI-013 (FEHLT), PROF-003 (FEHLT).
