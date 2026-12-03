<!-- Erstellt 22.11.2026 per Code-/Doku-Sichtung (Sonnet-Subagent, nur lesend, ohne Testläufe), Manager-geprüft:
Messangaben gegen docs/m3/PK-19-livetest-1-ergebnis.md korrigiert. Status = Einschätzung, kein Testnachweis. -->

# Anforderungsabdeckung v0.2 (Stand 22.11.2026)

Quelle: 172 Anforderungen v0.2; Bewertung konservativ per Code-/Doku-Sichtung (keine Testläufe). Phasen: P0 Quellen-/Regelbereinigung, P1 offline isolierte Basis (a-g), P2 Kalibrierung, P3 bessere Erkennung, P4 neue TV-UI, P5 Alt-MVP-Breite, P6 Erweiterungen, M = Alt-MVP-Gate (F-01..F-27 vollständig, v. a. Teams/Bots/Basisstatistik).

## Legende
- UMGESETZT: Code mit konkretem Beleg (Pfade relativ zum Repo; Tests unter app/tests bzw. vision/tests). Hardwarenachweis ist damit nicht automatisch erbracht (Live-Genauigkeit siehe STATUS.md).
- TEILWEISE: Teil vorhanden, Lücke genannt.
- FEHLT: nicht im Code.
- NICHT_PRODUKT: Governance/Prozess/Entscheidung.
- UNKLAR: ohne Hardware/Nutzer nicht beurteilbar.

## Zählung
| Status | MUSS | Gesamt |
|---|---|---|
| UMGESETZT | 47 | 47 |
| TEILWEISE | 39 | 40 |
| FEHLT | 16 | 46 |
| NICHT_PRODUKT | 28 | 30 |
| UNKLAR | 6 | 9 |
| Summe | 136 | 172 |

Prüfsumme MUSS: 47 + 39 + 16 + 28 + 6 = 136 (NICHT_PRODUKT = Governance-/Prozessvorgaben, z. B. GOV-001..005, PRD-001,
OPS-ENV-001; sie werden durch Arbeitsweise erfüllt, nicht durch Code). Stand Sichtung 22.11., seither umgesetzt: siehe `PLAN.md`.

## Matrix
| ID | Prio | Phase | Kurztitel | Status | Beleg/Lücke |
|---|---|---|---|---|---|
| PRD-001 | MUSS | P0 | Private Steel-Darts-Software, Weitergabe optional | NICHT_PRODUKT | Produktvision, kein Feature |
| OFF-001 | MUSS | P1 | Offline vollständig spielbar | TEILWEISE | Spiel, Korrektur, Recovery lokal; Kalibrier-/Statistik-UI fehlen |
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
| CAM-004 | MUSS | P1 | Bildqualität/FPS/Aussetzer erfassen | TEILWEISE | cameras/health.py FrameHealth; keine Diagnoseanzeige in UI |
| CAM-005 | MUSS | P1 | Kameraausfall hält Scoring sicher an | UMGESETZT | live/bridge.py, test_pk16k_camera_outage.py (simuliert) |
| CAM-006 | MUSS | P1 | Wiederkehrende Kamera kontrolliert reinitialisieren | TEILWEISE | Nur simuliert (PK-16k); kein Hardwarenachweis |
| CAM-007 | MUSS | P1 | Start und manuell spielen mit 0–2 Kameras | UMGESETZT | server/settings.py live_worker=None; test_server_api.py |
| CAM-008 | KANN | P6 | Zwei-Kamera-Automatik als Option | FEHLT | Nicht vorhanden |
| CAL-001 | MUSS | P2 | Automatische Erstkalibrierung beim Fehlen | FEHLT | Nur Offline-CLI calibrate-fit; kein Erststart-Ablauf in App |
| CAL-002 | MUSS | P2 | Geometrie/Orientierung aller Kameras ermitteln | UMGESETZT | vision calibration/fit_cli.py; Kalibrierung 2026-11-06_abend RMS ≤0,78 mm |
| CAL-003 | MUSS | P2 | Kalibrierung mit Lichtring und leerem Board | TEILWEISE | dataset/calibrate.py: Nutzer bestätigt leer; Lichtringprüfung fehlt |
| CAL-004 | MUSS | P2 | Kalibrierergebnis mit Güte anzeigen und speichern | TEILWEISE | Artefakt mit Güte vorhanden; keine Anzeige in UI |
| CAL-005 | MUSS | P2 | Begründeter Fehler bei Scheitern | TEILWEISE | Fit meldet Fehler in CLI; kein UI-Ablauf mit Wiederholung |
| CAL-006 | MUSS | P2 | Manuelle Punktkorrektur mit Lupe/Pfeiltasten | FEHLT | Nur Dart-Positionskorrektur (correction.js), keine Kalibrierpunkte |
| CAL-007 | MUSS | P2 | Drift prüfen, nur Empfehlung | TEILWEISE | calibration/session.py DriftConfig; keine Empfehlung an Nutzer |
| CAL-008 | SOLL | P2 | Schnelle Nachkalibrierung ca. 30 s | FEHLT | Nicht vorhanden |
| CAL-009 | MUSS | P2 | Schnellverfahren gegen lange vergleichen | UNKLAR | Kein Vergleich dokumentiert |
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
| GAME-014 | MUSS | M | Profile, Gäste und Teams | FEHLT | Nur Spielernamen als Text; keine Profile/Teams |
| GAME-015 | MUSS | M | Basisstatistik, Checkout-Hilfe, Restscore-Anzeigen | TEILWEISE | app/src/localdarts/game/checkout_hint.py, Restscore/Legs in UI; keine Basisstatistik |
| DET-001 | MUSS | P1 | Bewährten Erkennungspfad als Vergleich erhalten | NICHT_PRODUKT | ADR-0005: eigener Kern, dartscore nur Referenz |
| DET-002 | MUSS | P3 | Einschläge von Störungen unterscheiden | TEILWEISE | detection/machine.py; Live-Test 1 (21.11.): 101/105 Feld richtig, 0 Phantom, 0 falsch SICHER; ältere Messung 13.11. 14/90 falsch |
| DET-003 | MUSS | P3 | Ergebnis mit Score, Position, Unsicherheit | UMGESETZT | detection/fuse.py; docs/schnittstellen/PK-05-erkennung.md |
| DET-004 | MUSS | P3 | Entnahme/Board-Leer zuverlässig erkennen | UMGESETZT | test_pk16c_entnahme.py; live 34/34 Entnahmen (STATUS 13.11.) |
| DET-005 | SOLL | P3 | Eigene Schaftlinien-/Mehrkameraschnitt-Erkennung | TEILWEISE | detection/fuse.py Fusion; Schaftlinienverfahren offen |
| DET-006 | MUSS | P3 | Schattenauswertung/Vergleichsmodus | FEHLT | Nur Offline-Replay (evaluation/), kein Live-Shadow |
| DET-007 | SOLL | P3 | Verfahren wählbar (klassisch/Linien/Hybrid) | FEHLT | Nicht vorhanden |
| DET-008 | MUSS | P3 | Diagnosemodus standardmäßig aus, schaltbar | TEILWEISE | live_capture.py nur per --test-data-dir; kein UI-Schalter |
| DET-009 | MUSS | P3 | Scoringqualität nach Trefferklassen messen | TEILWEISE | vision evaluation/score.py, lage.py; Replay-Daten |
| DET-010 | SOLL | P3 | Trefferquote um 99 % anstreben | UNKLAR | Qualität live ungenügend, kein Ziel messbar |
| PERF-001 | MUSS | P1 | Erkennungslatenz mit Perzentilen messen | TEILWEISE | PK-16j Replay-Laufzeit; Latenz Einschlag→Score live fehlt |
| PERF-002 | SOLL | P3 | 0,5 s/0,3 s Latenzziele | UNKLAR | Ohne Livemessung nicht beurteilbar |
| PERF-003 | MUSS | P1 | CPU/RAM/FPS getrennt messen | TEILWEISE | Kamera-FPS gemessen; CPU/RAM/UI-Last nicht dokumentiert |
| PERF-004 | MUSS | P1 | Spielbetrieb vor Hintergrundlast schützen | UNKLAR | Keine Lastmessung vorhanden |
| PERF-005 | MUSS | P3 | Entnahme→bereit, Folgedart messen | UNKLAR | Erfordert Hardwaremessung |
| REL-001 | MUSS | P1 | Mehrstündige Stabilitätstests | UNKLAR | Nicht dokumentiert |
| REL-002 | SOLL | P6 | 12/24-h-Dauertests | UNKLAR | SOLL P6, nicht geplant |
| REL-003 | MUSS | P1 | Eingriffe pro 100 Darts dokumentieren | TEILWEISE | server/report.py Akzeptanzdaten; keine Kennzahl |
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
| DATA-001 | MUSS | P1 | Dart-Rohereignisse mit Provenienz | TEILWEISE | storage/store.py events; Profil-Bezug fehlt (keine Profile) |
| DATA-002 | MUSS | P1 | Korrekturen ohne Verlust der Rohdaten | UMGESETZT | store.py Trigger events_no_update/delete; annotations |
| DATA-003 | MUSS | P1 | Unbekannte/geschätzte Position kennzeichnen | TEILWEISE | report.py position_contract; Zielabsicht nicht erfasst |
| DATA-004 | MUSS | P1 | Zeitstempel/Pausen für Dauerstatistik | TEILWEISE | Events mit at; Dauer-/Menüzeitlogik fehlt |
| DATA-005 | MUSS | P1 | Schemaversionierung, Migration, Import/Export | TEILWEISE | store.py Schema v1→v2; Import/Export fehlt |
| STAT-001 | MUSS | M | Match-/Legstatistik (Average, First 9) | FEHLT | Keine Statistikberechnung im Code |
| STAT-002 | MUSS | P4 | Heatmap je Spieler/Match/Leg | FEHLT | Nicht vorhanden |
| STAT-003 | SOLL | P5 | First 9/12/15, Single-Dart-Average | FEHLT | Nicht vorhanden |
| STAT-004 | SOLL | P5 | Spiel-/Leg-Dauerstatistik | FEHLT | Nicht vorhanden |
| STAT-005 | SOLL | P5 | Checkout-Quote und -Effizienz | FEHLT | Nicht vorhanden |
| STAT-006 | SOLL | P5 | Doppelversuche analysieren | FEHLT | Nicht vorhanden |
| STAT-007 | SOLL | P5 | Trefferhäufigkeit, 100+/140+/180 | FEHLT | Nicht vorhanden |
| STAT-008 | SOLL | P5 | Gruppierung, Trends, Bot-Vergleich | FEHLT | Nicht vorhanden |
| STAT-009 | SOLL | P5 | Trainingshistorie und Pläne | FEHLT | Nicht vorhanden |
| STAT-010 | MUSS | P1 | Statistik aus Ereignisverlauf neu berechenbar | UMGESETZT | GameState.apply Replay; test_replay_determinism.py |
| RULE-001 | MUSS | P1 | X01-Wahrheitstabelle | UMGESETZT | test_x01_table.py, test_x01_cases.py |
| RULE-002 | MUSS | P1 | Lokale Regelhilfe je Modus | FEHLT | Keine Hilfe in index.html/app.js |
| RULE-003 | MUSS | M | Teamregeln bestätigen | FEHLT | Keine Teamregel-Tabelle |
| RULE-004 | MUSS | P5 | Ausbullen-Regeln | FEHLT | Nicht vorhanden |
| RULE-005 | MUSS | P5 | RandomCricket-Regeln | FEHLT | Nicht vorhanden |
| RULE-006 | MUSS | P5 | Regelfreigabe je neuem Modus | NICHT_PRODUKT | Prozess vor Implementierung |
| MODE-001 | MUSS | P1 | 501 Standard, 301/701 konfigurierbar | UMGESETZT | app/src/localdarts/game/config.py START_SCORES, rules_version |
| MODE-002 | SOLL | P5 | Cricket-Varianten | FEHLT | Nur X01 vorhanden |
| MODE-003 | SOLL | P5 | Sieben Trainingsmodi | FEHLT | Nur X01 vorhanden |
| MODE-004 | SOLL | P5 | Catch 40, Highscore u. a. | FEHLT | Nur X01 vorhanden |
| MODE-005 | SOLL | P5 | Partyspiele inkl. Elimination | FEHLT | Nur X01 vorhanden |
| MODE-006 | SOLL | P5 | Lokales Turnier | FEHLT | Nur X01 vorhanden |
| MODE-007 | SOLL | P5 | Arcade-Spiele erhalten | FEHLT | Nur X01 vorhanden |
| MODE-008 | KANN | P6 | Neue Arcade-Spiele | ERFÜLLT (Abnahme: prototypische Regelblätter) | `docs/regeln/arcade-entwuerfe.md` (Schiffe versenken, Bingo, Golf, Schatzsuche, Weltraum-Abwehr; nicht spielbar, Umsetzung = Nutzerentscheidung) |
| BOT-001 | MUSS | M | Lokale Bots mit Spielstärke | FEHLT | Nur Enum Source.BOT in commands.py |
| BOT-002 | KANN | P6 | Personalisierter Bot/Ghost | FEHLT | Nicht vorhanden |
| UI-001 | MUSS | P4 | Alle Funktionen am TV per Maus/Tastatur | TEILWEISE | Spiel-UI vorhanden; Kalibrierung, Kamera, Statistik, Profile fehlen |
| UI-002 | MUSS | P4 | Dashboard, Schnellstart, Wiederaufnahme | TEILWEISE | app.js Startformular, Wiederaufnahme; kein Dashboard/Vorlagen |
| UI-003 | MUSS | P4 | Dunkle Sportansicht, Statusleiste | UMGESETZT | static/app.css, app.js; test_ui_browser.py |
| UI-004 | MUSS | P4 | Virtuelles Board mit Positionen | UMGESETZT | static/board.js; test_ui_browser.py |
| UI-005 | MUSS | P4 | Mehrere Spieler gleichzeitig, kompakte Ansicht | TEILWEISE | 4 Spieler in app.js; kompakte Alternative nicht belegt |
| UI-006 | MUSS | P4 | Drei anklickbare Dartfelder | UMGESETZT | app.js Dart-Slots; test_correction_browser.py |
| UI-007 | MUSS | P4 | Korrektur per Board, Segmente, Tastaturkürzel | TEILWEISE | Board-/Segmentkorrektur ja; S/D/T-Kürzel fehlen |
| UI-008 | MUSS | P4 | Viewport/TV/DPI/Resize ohne Datenverlust | TEILWEISE | CSS-Media-Queries; reale TV/DPI-Matrix offen |
| UI-009 | SOLL | P4 | Adaptive Ansichten, wählbare Layouts | FEHLT | Nicht vorhanden |
| UI-010 | KANN | P6 | Layout-Editor, Themes | FEHLT | Nicht vorhanden |
| UI-011 | MUSS | P4 | Tastaturbedienung, Fokus, Kontrastoptionen | TEILWEISE | Pfeiltasten, focus-visible; Kontrast/Schrift/Animationsoptionen fehlen |
| UI-012 | SOLL | P5 | Animationseffekte 140/180 | FEHLT | Nicht vorhanden |
| UI-013 | KANN | P6 | Live-Kamerabilder in UI | FEHLT | Nicht vorhanden |
| UI-014 | MUSS | P4 | Viewport-Tests und 55-Zoll-Abnahme | TEILWEISE | Browsertests vorhanden; kleinste Viewports/Abnahme offen |
| UI-015 | SOLL | P5 | TV-Vorlagen und Profilpräferenzen | FEHLT | Nicht vorhanden |
| PROF-001 | MUSS | M | Lokale Profile, Gast, Avatar | FEHLT | Keine Profilverwaltung |
| PROF-002 | SOLL | P5 | Achievements/Badges | FEHLT | Nicht vorhanden |
| PROF-003 | KANN | P6 | Selfie/Fotomediathek | FEHLT | Nicht vorhanden |
| BKP-001 | MUSS | P1 | Tägliche/vor-Update-Sicherung, Restore | TEILWEISE | storage/backup.py due_daily_backup; nicht im Server verdrahtet |
| BKP-002 | MUSS | P1 | Backupgenerationen und Aufbewahrung | UMGESETZT | backup.py RotationPolicy 7/4/3; test_backup.py |
| BKP-003 | MUSS | P1 | Backups prüfen, Restore testen | UMGESETZT | backup.py verify_backup, RestoreRefused; test_backup_review_2.py |
| BKP-004 | SOLL | P5 | Backup auf Netzwerkordner | FEHLT | Nicht vorhanden (Sicherung nur manuell per Skript) |
| PRIV-001 | MUSS | P1 | Keine permanente Rohkameraspeicherung | UMGESETZT | Captures nur mit --test-data-dir (tools/Start-Live501.ps1) |
| PRIV-002 | MUSS | P1 | Zeitbegrenzung Diagnosebilder (30 Tage) | FEHLT | Keine automatische Löschung im Code |
| PRIV-003 | MUSS | P1 | Keine Geheimnisse/Daten in Git/Logs | TEILWEISE | .local ignoriert, Daten außerhalb Repo; Log-Prüfung fehlt |
| SEC-001 | MUSS | P1 | API/UI nur lokal erreichbar | UMGESETZT | server/settings.py Loopback; test_server_security.py |
| SEC-002 | MUSS | P1 | Schreibende API-Aktionen schützen | UMGESETZT | server/security.py Host/Origin-Prüfung; test_server_security.py |
| SEC-003 | SOLL | P6 | Heimnetz-Modus mit Kopplung | FEHLT | Nicht vorhanden (SOLL P6) |
| SEC-004 | MUSS | P1 | RDP/SSH getrennt von App-API | NICHT_PRODUKT | OS-Konfiguration |
| SEC-005 | MUSS | P0 | dartscore-Audit | NICHT_PRODUKT | Dokumentierter Audit (docs/m0) |
| SEC-006 | MUSS | P1 | Kein unzulässiger Fremdcode/Gewichte | NICHT_PRODUKT | Prozess/Lizenz (ADR-0002) |
| SEC-007 | MUSS | P1 | Keine Telemetrie/Auto-Updatesuche | UMGESETZT | Kein Netzwerk-/Updatecode in app/src, vision/src |
| OPS-001 | MUSS | P1 | Autostart nach Windows-Login | FEHLT | Nur manuelles tools/Start-Live501.ps1; Autostart nur dokumentiert |
| OPS-002 | MUSS | P1 | Update mit Sicherung und Rollback | FEHLT | Kein Update-/Rollbackmechanismus |
| OPS-003 | MUSS | P1 | Reproduzierbare Dell-Installation | TEILWEISE | Gepinnte requirements; kein Installationsskript |
| OPS-004 | MUSS | P1 | M1a vision/ und Replay erhalten | NICHT_PRODUKT | Erhaltungsregel |
| OPS-005 | MUSS | P1 | Begrenzte Logs mit sicherem Export | TEILWEISE | logging in server/app.py; keine Konfiguration/Export |
| MIG-001 | MUSS | P0 | Übernahme-/Ablöseplan | NICHT_PRODUKT | Dokumentation |
| GOV-006 | MUSS | P0 | M1b nur gegen Originalkriterien | NICHT_PRODUKT | Governance/Prozess |
| GOV-007 | MUSS | P0 | 27-F-Pflichtenheft als Zielvertrag | NICHT_PRODUKT | Governance/Prozess |
| GOV-008 | MUSS | P0 | Getrennte Testgates je Meilenstein | NICHT_PRODUKT | Governance/Prozess |
| GOV-009 | MUSS | P0 | Produktiv-/Testdaten Dell trennen | NICHT_PRODUKT | Governance/Prozess |
| NAME-001 | KANN | P4 | Eigener Produktname | NICHT_PRODUKT | Entscheidung, kein Feature |
| SND-001 | KANN | P6 | Ansagen und Audio | FEHLT | Nicht vorhanden |
| MODE-009 | SOLL | P5 | 170er-Finishmodus | FEHLT | Nur X01 vorhanden |
| MODE-010 | SOLL | P5 | Trainingsergebnisse mit Profil koppeln | FEHLT | Nur X01 vorhanden |
| DATA-006 | MUSS | M | Lokaler Datenexport Historie/Statistik | TEILWEISE | server/report.py JSON je Match; kein Historien-/Statistikexport |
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
| DATA-BASE-002 | MUSS | P1 | Mindestdatensatz inkl. Kalibrierversion | TEILWEISE | Regelversion gespeichert; Kalibrier-/Messprovenienz im Match fehlt |
| DATA-BASE-003 | MUSS | P1 | Automatische Spielzeit nur aktive Zeit | TEILWEISE | Zeitstempel vorhanden; keine Spielzeitberechnung |
| BKP-BASE-001 | MUSS | P1 | Backup umfasst Korrekturen, Konfiguration, Kalibrierung | TEILWEISE | backup.py extra_files; Einbindung in App fehlt |
| PRIV-BASE-001 | MUSS | P1 | Aufbewahrung/Löschen je Datenart | FEHLT | Keine Löschverwaltung |
| SEC-BASE-001 | MUSS | P1 | Alle Endpunkte gegen LAN-Zugriff/Übergröße | UMGESETZT | server/security.py HTTP+WebSocket, max_body_bytes |
| GT-BASE-001 | MUSS | P1 | Fallfamilien gemeinsam in Split | UMGESETZT | test_dataset_pk11f_holdout.py |
| QA-BASE-001 | MUSS | P0 | Prüfabsicht von Nachweis trennen | NICHT_PRODUKT | Prozess/QA |
| OPS-BASE-001 | MUSS | P1 | Offline-Kaltstart, Build-Herkunft | NICHT_PRODUKT | Nachweisprozess |
| STAT-BASE-001 | MUSS | P1 | Statistikformeln vorab spezifizieren | NICHT_PRODUKT | Spezifikation/Doku |
| M1B-EVID-001 | MUSS | P0 | M1b-Kriterien mit Nachweis abgleichen | NICHT_PRODUKT | Nachweisprozess |

## Fehlende/teilweise MUSS-Funktionen nach Produktbereich
Pflichtenheft-Bezug in Klammern (F = docs/01-pflichtenheft.md Abschnitt 3).

1. **Profile/Gäste/Teams** (F-12): GAME-014, PROF-001, RULE-003, DATA-001 (Profilbezug). Fehlt: Profilverwaltung, Gastspieler, Avatar, Teammodus samt freigegebener Teamregel-Tabelle; Spieler sind nur Namenstexte.
2. **Bots** (F-12/MVP-Gate M): BOT-001. Fehlt: lokale Bots mit Spielstärke und statistischer Prüfung.
3. **Statistik und Export** (F-17, F-27): STAT-001, STAT-002 (Heatmap, P4), GAME-015, DATA-004, DATA-006, DATA-005 (Import/Export), DATA-BASE-003. Fehlt: Average, First 9, Checkout-Zähler, Spielerhistorie, Heatmap, Spielzeitberechnung, Historien-/Statistikexport. Vorhanden nur Checkout-Hilfe und Match-JSON-Report.
4. **Kalibrier-UI/-Ablauf** (F-03): CAL-001, CAL-003, CAL-004, CAL-005, CAL-006, CAL-007, CAL-010. Fehlt: geführter Erst-/Nachkalibrierablauf in der App, Qualitätsanzeige, Fehlerbegründung mit Wiederholung, manuelle Punktkorrektur mit Lupe/Pfeiltasten, Driftempfehlung, Referenzpunkt-Grenzwerte. Offline-Kern (Fit, Drift-SIFT) existiert in vision/.
5. **Kamera-Diagnose und -Zuordnung** (F-01, F-04, F-23): CAM-003, CAM-004, CAM-006, DET-008, PERF-003. Fehlt: Diagnoseansicht (FPS, Aussetzer, Status), gespeicherte Zuordnung mit Herkunft, Diagnoseschalter in UI, Hardwarenachweis Wiedereinbindung, Lastmessung.
6. **Erkennungsqualität** (F-02, F-06..F-09): DET-002, DET-009, PERF-001, GT-002, GT-006. Live-Test 1 (21.11.) 101/105 Feld richtig (13.11. noch 14/90 falsch); Latenz live und Messdatenumfang offen.
7. **Autostart/Betrieb** (F-21, F-24): OPS-001, OPS-005, OPS-003. Fehlt: Autostart nach Windows-Login mit Browser auf TV, Installationsskript, konfigurierbare Logs mit sicherem Export.
8. **Update/Rollback/Backup** (F-25, F-22): OPS-002, BKP-001, BKP-BASE-001, PRIV-002, PRIV-003, PRIV-BASE-001. Fehlt: kontrolliertes Update mit Vorab-Backup und Rollback, Backup-Zeitplan im Server (Modul vorhanden, nicht verdrahtet), Aufbewahrung/30-Tage-Löschung nach Datenart, Log-Geheimnisprüfung.
9. **Spielregeln/Hilfe/Spielmodi** (F-11..F-14, MVP): RULE-002, GAME-012, GAME-013, RULE-004/005 (P5). Fehlt: lokale Regelhilfe vor Modusaktivierung, automatische Pause bei Bereichswechsel, Livenachweis schneller Serien; Ausbullen/Cricket erst P5. Zusätzliche Modi nur SOLL (MODE-002..010).
10. **UI/Mobil/TV** (F-16, F-18, F-19, F-20): UI-001, UI-002, UI-005, UI-007, UI-008, UI-011, UI-014. Fehlt: Dashboard mit Vorlagen, kompakte Mehrspieleransicht, Tastaturkürzel S/D/T+Zahl, Kontrast-/Schrift-/Animationsoptionen, reale 55-Zoll-/DPI-/Viewport-Abnahme, Bedienung aller Funktionen (Kalibrierung, Kamera, Statistik) über UI.
11. **Datenintegrität-Rest** (F-27): DATA-BASE-002, DATA-003. Fehlt: Kalibrier-/Messprovenienz im Match, Zielabsicht-Kennzeichnung.
12. **Performance/Zuverlässigkeit (hardwareabhängig)**: OFF-002, PERF-004, PERF-005, REL-001, NFR-001 sind UNKLAR; REL-003 teilweise.

## SOLL/KANN offen

- SOLL: CAL-008 (FEHL), DET-005 (TEIL), DET-007 (FEHL), DET-010 (UNKL), PERF-002 (UNKL), REL-002 (UNKL), STAT-003 (FEHL), STAT-004 (FEHL), STAT-005 (FEHL), STAT-006 (FEHL), STAT-007 (FEHL), STAT-008 (FEHL), STAT-009 (FEHL), MODE-002 (FEHL), MODE-003 (FEHL), MODE-004 (FEHL), MODE-005 (FEHL), MODE-006 (FEHL), MODE-007 (FEHL), UI-009 (FEHL), UI-012 (FEHL), UI-015 (FEHL), PROF-002 (FEHL), BKP-004 (FEHL), SEC-003 (FEHL), MODE-009 (FEHL), MODE-010 (FEHL)

- KANN: CAM-008 (FEHL), MODE-008 (FEHL), BOT-002 (FEHL), UI-010 (FEHL), UI-013 (FEHL), PROF-003 (FEHL), SND-001 (FEHL)
