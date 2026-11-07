# Übergabe

## 07.11.2026: Codex bereitet Live-501 bis 19:00 MEZ vor (IN ARBEIT)

Neuester Nutzerauftrag: Codex übernimmt Manager und Entwicklung, maximal zwei
Implementierungsagenten, unabhängiges Review in frischer Session. Nur dieses Ziel;
keine Hardware vor Bereitschaftsmeldung, kein Verfahren B, kein Push/main-Merge.
Basis geprüft: `feature/mvp-auto-x01`, `5a3c8d4`; zwei unversionierte Auftragsdateien
im Stamm bleiben unangetastet. Keine AGENTS.md vorhanden gewesen; kurzer Verweis ergänzt.

Quellcodesicherung vor Änderungen: `%USERPROFILE%\LocalDartsBackups\2026-11-07_vor_codex_live501\source-5a3c8d4.zip`,
SHA-256 `8DACEBB4676B785C8E138CE2A009EC18E34E360C1C1048DA00933C9C8B2396F4`.
Die alten Python-PIDs 17320/12488 gehörten zu EINEM verwaisten UI-Testserver
auf Port 53929 (`%TEMP%\pk08c-green-5e51e521c774427199d5f4d5652134c5\uidata0`).
Beendet per eindeutig geprüfter CIM-Prozesszuordnung; keine Kameraprozesse gestartet.

Aktive Aufgaben: unabhängiger Testautor `tests_live501` (nur neue Tests im Hauptbaum);
Implementierer `worker_data` auf `feature/live501-worker`, Worktree `.local/worktrees/live501-worker`
(Worker-Stopp, Originalbilder, Diagnose/Audit, Bridge). Paket A danach in frischer
Implementierung: Board-UI, Korrekturen/Entfernen/Undo in bestehender Engine, Spielbericht.
Gemeinsamer Vertrag: Board-mm x rechts/y oben; Rohposition `position`, Korrektur
`corrected_position`; Entfernung eigenes `removed`, nicht vorhandenes `voided`.
Worker ergänzt `capture_ref/debug`; Bindung erhält Match-/Visit-Kontext für Zuordnung.

Der bekannte rote Replaytest bleibt unverändert. Neue Tests/Review noch ausstehend.
Netzwerksicherung wird vorbereitet, Transfer erst nach ausdrücklicher Nutzerbestätigung.

Zwischenprüfung 07.11., ca. 16:57 MEZ: gezielt mit echten vorhandenen Aufnahmen
`test_real_single_throws_are_not_flagged_wholesale_as_ambiguous` plus
`test_detection_machine.py` und `test_detection_empty.py`: **152 bestanden, 1 rot**
in 351,44 s. Rot unverändert `(20,130)` mehrdeutige Kamerasichten (Grenze 10 %),
kein Test abgeschwächt. Neues unabhängiges Review `review_live501` läuft separat;
frühe Befunde zu Korrekturpunkt-Gültigkeit, alter Visit-Zuordnung in Diagnosen
und sichtbaren Berichtfehlern an Implementierer übermittelt. Noch keine Endfreigabe.
Kalibrierung zusätzlich außerhalb des Repos gesichert unter demselben Backupordner
als `kalibrierung_2026-11-06_abend`: **40 Dateien, sämtliche SHA-256 identisch**.

17:05 MEZ: beide Implementierer fertig, Worktrees sauber. A `7f886bf`: 339
Python-Fokustests, 31 Node-Tests und 2 echte Edge/CDP-Abläufe (Quer-/Hochformat,
Rotation) grün; Browser benötigte Eskalation für lokalen Debugport, kein Hardwarezugriff.
B `c4223ec`: 160 bestehende und 23 neue Tests grün. Unabhängige frische Session
hat beide Enddiffs freigegeben: `.local/reviews/pk15-review-a-7f886bf.md` und
`pk15-review-b-c4223ec.md`; eigene Reviewerläufe A 32 Python + 7 Node, B 23 grün,
zusätzlich echter Windows-venv-Prozessbaum mit Fake beendet. Integration folgt jetzt.
Root erstellt Start-/Backup-Helfer (`tools/`), separater Testautor prüft sie;
noch kein Netzwerktransfer und keine Hardware. Kein anderer Implementierer aktiv.

Nur der Manager ändert diese Datei; fortlaufend aktuell halten (E-08, E-15).

**Kurzstart:** Verbindlich sind `docs/quellen/Initialauftrag_2026-11-05.md`, `docs/quellen/Auftrag_2026-11-06_Datensatz.md` und `docs/DECISIONS.md`. Quellen v0.2: `.local/quellen_2026-11-03/`. Tests: `cd vision; .venv\Scripts\python.exe -m pytest` (Echtdaten: `LOCALDARTS_TEST_DATA=<Projekt>\.local`, rund 11 min), `cd app; .venv\Scripts\python.exe -m pytest`, `cd app; node --test tests/ui/logic.test.mjs`, `node --test vision/tests/web/`.

## Stand 07.11.2026, 08:00: sicherer Punkt, Sessionwechsel empfohlen
**Branch:** `feature/mvp-auto-x01`, kein Push, kein Merge nach `main`. Uncommittet nur die zwei Auftragsdateien im Projektstamm (deshalb `dirty: True` in `.local/pk14/final-1`). Laufende Agenten: keine.

| Paket | Stand |
|---|---|
| PK-05c, e, f Erkennung, Leerprüfung, Ruhe | Gemergt, Abschlussreview FREIGABE im bewusst begrenzten Umfang, Manager-Grenzen E-25. Feld 75/75/77 von 85, Automat 70, `SICHER` 1/0/0, 0 falsch, Entnahme 32/32, 0 falsche `LEER` (`.local/pk14/final-1/`). Frischer Kontrollseed 88419026 bestanden. Eingefrorene Parameter: `docs/schnittstellen/PK-05-erkennung.md` Runde 4 |
| PK-05d Verfahren B | Negativ, nicht gemergt, E-24 |
| PK-08a, b, c Live | Gemergt, Codex FREIGABE; nur mit Fakes geprüft |
| PK-09, PK-11f, PK-14 | Gemergt, FREIGABE |
| Modellvergleich | `docs/MODELLVERGLEICH.md`, Abschnitt 07.11.2026, Vorschlag, keine Entscheidung |

**Tests `c5bb6ff`:** `vision` 2243 grün, 1 rot, 1 übersprungen (mit `LOCALDARTS_TEST_DATA`, 30 min); `app` 1049 grün, 4 übersprungen; Node UI 24 grün. **Rot:** `test_real_single_throws_are_not_flagged_wholesale_as_ambiguous`: 20 von 130 Kamerasichten der echten Würfe vom 24.10. sind `mehrdeutig` (Grenze 10 %), wohl `max_core_width_mm=10`. Nicht abgeschwächt, Wirkung nur Richtung `UNSICHER`. War bei allen Agentenläufen übersprungen, weil `LOCALDARTS_TEST_DATA` fehlte. Vor dem Spieltest klären.

**Erster Hardwarelauf 07:55, unvollständig:** `python -m localdarts_vision.live` gegen `.local/kalibrierung/2026-11-06_abend`: nur `IDENTITAET_UNBESTAETIGT`, rund 15 FPS, kurz `SCHWARZ`. Auch `dataset check` findet 0 Inlier, dasselbe Werkzeug lief am 06.11. Hypothese: Lichtring aus oder Blick verändert, ungeprüft, Nutzer fragen. **Worker-Fehler bei echter Quelle:** `stop` beendet ihn nicht innerhalb 15 s, Testskript musste ihn abbrechen; prüfen, ob Identifikation oder Rig blockiert. Skript `.local/pk14/scripts/live_smoke.py` (`reset_visit` braucht noch `visit_id`, Skript anpassen).

**Nächste Schritte:** 1. Nutzer: Lichtring an bestätigen, dann `dataset check` und Hardwarelauf wiederholen. 2. `stop`-Blockade beheben. 3. Roten Replaytest klären. 4. App mit Worker und erster X01-Probelauf mit dem Nutzer. 5. Laufzeit in Ruhe messen, Erkennung Bild 0 bis 2 im Median 91 ms gemessen, Rechner war belegt. 6. Teil 2, Holdout, PK-11g, PK-13, PK-12 nach Bedarf. Offen beim Nutzer: Kalibrierung produktiv, Einstufungen E-25, Modellempfehlung.

**Prüfpunkte für echte Würfe:** Wurfdynamik, Wackeln, `0008_P02-02-before`-Zusatzereignis, Auto-Belichtung, Personen im Hintergrund, Doppelankunft, `SICHER`-Quote nahe 0: Fast jeder Dart bleibt `UNSICHER`, jeder Zehnte falsch.

## Stand 06.11.2026, Abend: Sessionwechsel
**Heutiges Ergebnis:** PK-10b und PK-11 fertig und in `feature/mvp-auto-x01` gemergt. Kalibrierung und 85 Platzierungen aufgenommen. Bericht: `docs/m3/PK-11-abschlussbericht-2026-11-06.md`. Nächster inhaltlicher Schritt: Erkennung gegen den Datensatz messen.

| Thema | Stand |
|---|---|
| Kalibrierung | `.local/kalibrierung/2026-11-06_abend/`, vorläufig abgenommen (E-19), nicht produktiv installiert. Produktiv unverändert `.local/oss_sandbox/dartscore_home/data/calibration/` |
| Datensätze | `%USERPROFILE%\LocalDartsData\datasets\`: `probe-2026-11-06` (25), `haupt-teil1-2026-11-06` (60). Beide `verify` OK, außerhalb Git |
| Noch aufzunehmen | `haupt-v1-teil2` (27), `haupt-v1-holdout` (38, anderer Tag). Vorher PK-11g |
| Aufnahme und Kalibrierung | Ablauf `docs/m3/PK-11-abendablauf.md`, Format `docs/schnittstellen/PK-11-datensatz.md`, Pläne `docs/m3/PK-11-datensatzplan.md` |

**Datenbesonderheiten, vor jeder Auswertung beachten:**
1. **Bewegung:** Bild verschiebt sich beim Stecken um 0,5 bis 1 px gegen die Kalibrierung, nach Pause fast zurück (Hypothese Board oder Halterung, ungeprüft). Je Szene `empty` zur Lagekorrektur nutzen (`SessionCalibration`). Teil 1 Zustand `0010_HB1-empty` trägt deshalb `zustand_verschoben_bestaetigt`; das Board war laut Nutzer leer.
2. **Set:** Teil 1 Szenen H17A und HB2 (Platzierungen 21 bis 27) tatsächlich Set 1, `state.json` nennt 2. Maßgeblich `anmerkungen.jsonl` im Datensatz.
3. **Belegung:** Probe 0042, 0043 korrigiert in `korrekturen.jsonl`; `open_dataset(...).states()` liefert `effective_darts_on_board`.
4. **Wahrheit:** Alle 85 Felder „wie geplant“, ±3 mm Augenmaß, keine Millimeterwahrheit. Grenzfälle ungeprüft gegen Bilder. `occlusion` ist überall der Vorgabewert `keine`, unzuverlässig; Plan-Tags nutzen.
5. **Art:** `hand_platziert`, keine Wurfprüfung. Holdout nie zur Abstimmung nutzen. Sektoren 6, 8, 9, 11, 13, 14 sind im Hauptplan nur im Holdout.

## Pakete
| Paket | Branch, Stand | Nächster Schritt |
|---|---|---|
| PK-11f | offen | `dataset correct` um `dart_set`, Set-Abdeckung Teil 1, Sektorverteilung bewerten; Holdout-Korrekturen im `report` filtern (Codex MITTEL) |
| PK-11g | offen | Umstecken in Plänen vor Teil 2 und Holdout |
| PK-12 | optional | beide Ringkanten, boardspezifische Radien, ggf. `k2`; bei Bedarf Messwerte des Nutzers |
| PK-13 | offen, nach PK-08 | Boardgrafik in Spiel-UI |
| PK-05c Achsenfusion | `feature/pk-05c-achsen`, `11cca8e`. Codex Runde 1 NACHBESSERN mit 1 BLOCKER, 1 HOCH, 2 MITTEL (`.local/reviews/pk-05c-review-1.md`). Replay 4 → 15 `SICHER` **nicht belastbar** | 1. Falscher sicherer Treffer D17 → S17: Restfehler begrenzt den Ortsfehler nicht, Drahtabstand muss geometrisch abgeleitete Unsicherheit abdecken. 2. Zwei Darts im selben Fenster verschmelzen zu `SICHER`: dagegen sichern, 5 von 650 Fälle und beide Review-Beispiele als Regressionstests. 3. Bandsuche: Texturprüfung auch für Zusatzstücke. 4. Die `pk10_*`-Werkzeuge sind inzwischen gemergt. Getrennte Test- und Implementierungsagenten |
| PK-08a Bridge | `feature/pk-08-live`, Tests `22bc270` rot, Runde 1 NACHBESSERN | Frischer Agent setzt „Nachtrag nach Codex-Runde 1“ in `docs/schnittstellen/PK-08-live.md` um, danach Review |
| PK-08b Worker | nicht begonnen | `python -m localdarts_vision.live`, sendet `binding` in `dart` und `board`, beendet sich bei stdin-EOF, nutzt `DetectionMachine` |
| PK-08 UI | offen | `live`-Status in `app.js`, Hinweis `dart_verworfen`, Live-Status beim Verbinden |
| PK-09 Backup | `feature/pk-09-backup`, Tests `9dcbc29` rot, Runde 1 NACHBESSERN | Frischer Agent setzt `.local/reviews/pk-09-nachbesserung-1.md` um, dann Review |
| PK-01 bis PK-07, PK-10, PK-11 | gemergt, Codex FREIGABE (`docs/reviews/`) | Grenzen dort |

**Nächste sichere Schritte:** Erst PK-11f, dann Erkennung gegen Teil 1 und Probe auswerten (`dev` und `probe`, nie Holdout), Bestandsanalyse Abschnitt „Vorschlag“: PK-05c-Sicherheit, Hough als Variante, gemeinsame Schnittstelle, Verfahren B, Vergleich. Danach Auftrag 06.11. §10. PK-08 und PK-09 parallel möglich. E-16 steht in `docs/DECISIONS.md` auf `pk-08`, beim Merge ordnen.

**Regeln aus heutigem Vorfall:** Codex immer direkt als Hintergrundbefehl starten (`codex exec ... ; echo exit`), damit das Prozessende meldet; nie nur auf eine Ausgabedatei warten. Limitfehler stehen im Log. Am 06.11. fiel dadurch 17:10 bis 18:38 aus.

## Umgebung
- **Branch:** `feature/mvp-auto-x01`, kein Push, kein Merge nach `main` (`main` = `7b922d9`).
- **Uncommittet:** nur Auftragsdateien im Projektstamm (bewusst).
- **Worktrees:** `pk-03`, `pk-04`, `pk-05`, `pk-10`, `pk-11a`, `pk-11b` sauber und gemergt, können entfernt werden; `pk-05c`, `pk-08`, `pk-09` aktiv. Keine venv in Worktrees: `PYTHONPATH=<worktree>\vision\src` mit `vision\.venv` des Hauptprojekts. Werkzeug im Hauptprojekt: aus `vision/` mit `PYTHONPATH=src`. Kein `--basetemp` im Repository. Codex read-only kann pytest nicht ausführen, Suiten prüft der Manager.
- **Geräte:** DSHOW-Index nicht stabil; heute 0 = S16, 1 = S20, 2 = S15. Lichtring heute an; vor neuer Aufnahme neu bestätigen lassen.
- **Letzte Tests:** siehe `docs/STATUS.md`.
- **Sicherung:** `%USERPROFILE%\LocalDartsBackups\2026-11-05_vor_entwicklungsstart\` (Stand vor Entwicklung). Datensätze sind nicht gesichert.
- **Codex:** Sonderfreigabe bis 07.11.2026, 00:16 MEZ; Kontingentreset löst nur der Nutzer ein.
- **Laufende Hintergrundarbeit beim Schreiben:** keine Agenten, keine Kameras, kein Server.

**Offene Fehler und Risiken**
- Bildverschiebung beim Stecken (siehe oben); Einfluss auf Würfe unbekannt.
- Sättigung Boardzentrum S16 und S15 (rund 25 %) ungeprüft in ihrer Wirkung auf die Erkennung.
- Schwellen von PK-05 sind synthetisch; jetzt gegen den Datensatz nachziehen.
- Sporadisch je einmal: `test_sys01…[kill]` und `test_live::test_user_interrupt_during_api_recording_closes_cleanly`, Ursache offen.
- Nachbesserungen PK-05 und PK-07 nicht zusammen unter Last gemessen.

**Offen beim Nutzer:** dartscore-Ausführung bleibt gesperrt; Entscheidung, ob die Abend-Kalibrierung produktiv werden soll; Kontingentreset.

## 07.11.2026 ~18:xx: Claude übernimmt von Codex (Limit erreicht)
Codex-Stand bei Übernahme: Commits bis `d815c59` vollständig; ungesichert nur die
Statuszeile "Aufnahme n / Dart n / bitte Darts entfernen" (logic.js/app.js/index.html/css)
plus Tests. Unverändert übernommen und committet (kein eigener Code ergänzt).
Prüfung: App-Suite 1109 grün/4 skipped (Windows-Symlink), UI-Node-Tests 39 grün; alles simuliert,
nichts am Board geprüft. Codex-Review der Statuszeile: AUSSTEHEND. Roter Replaytest (20,130) unverändert.
Start: `powershell -File tools\Start-Live501.ps1 -Live` (Port 8765), Browser http://127.0.0.1:8765/
(ohne -Live: Simulation). Hardware erst nach Meldung des Nutzers. Z:-Sicherung: nicht ausgeführt.
