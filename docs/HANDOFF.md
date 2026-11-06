# Übergabe

Nur der Manager ändert diese Datei; fortlaufend aktuell halten (E-08).

**Kurzstart:** Verbindlich ist `docs/quellen/Initialauftrag_2026-11-05.md`, ergänzt um E-07 bis E-12 in `docs/DECISIONS.md`. Quellen v0.2: `.local/quellen_2026-11-03/`. Tests: `cd vision; .venv\Scripts\python.exe -m pytest` (Echtdaten: `LOCALDARTS_TEST_DATA=<Projekt>\.local`), `cd app; .venv\Scripts\python.exe -m pytest`, `cd app; node --test tests/ui/logic.test.mjs`.

## Stand 06.11.2026, 18:52: Vorbereitung Abendaufnahme (Vorrang)
Auftrag: `docs/quellen/Auftrag_2026-11-06_Datensatz.md`. Ablauf und Befehle: `docs/m3/PK-11-abendablauf.md`. Format: `docs/schnittstellen/PK-11-datensatz.md`. Pläne: `docs/m3/PK-11-datensatzplan.md`.
- **PK-10b** fertig, Runde 3 FREIGABE, gemergt (`338f4a5`).
- **PK-11a/b/c** auf `feature/pk-11a-datensatz` integriert (Worktree `pk-11a`; UI aus `feature/pk-11b-ui`, Pläne `73f8093`). Noch nicht in `feature/mvp-auto-x01`. Codex Runde 1 NACHBESSERN (`.local/reviews/pk-11a-review-1.md`, 5 HOCH, 4 MITTEL), Nachbesserung läuft (Claude Opus medium), Runde 2 offen. Keine echte Aufnahme vor Abschluss der Befunde.
- **Hardware, Lichtring an, 18:44 bis 18:50 (AKTUELLE_HARDWARE):** `check`: 29,7 FPS je Kamera, MJPG, 1280×720, 0 Wiederholbilder. Gerät 0 = S16, 1 = S20, 2 = S15. Sättigungswarnung S16 (25 % Zentrum), S15. Ruhemessung 150 s (`.local/pk11/noise-1.json`): bei `pixel_threshold=12` Bewegung und Änderung 0 auf allen Kameras, Tick 5,8 ms; Standardwerte bleiben. Änderung durch echten Dart noch nicht gemessen.
- **Vorabkalibrierung** `.local/kalibrierung/2026-11-06_abend/`: ANGENOMMEN S15 0,69 mm, S16 0,70 mm, S20 0,78 mm CV-RMS; Overlays vom Manager gesichtet, passen, kein Dart sichtbar. Nutzerabnahme offen; Nutzer bestätigte Lichtring und freies Board und gab die Vorabkalibrierung frei. Produktive Kalibrierung unverändert.
- **Simuliert:** Probeplan 25 Platzierungen über Server, `verify` Exit 0.
- **Vorfall:** Codex-Limit 17:10, Warte-Shells prüften nur Ausgabedatei, Ausfall erst 18:38 bemerkt. Codex künftig immer direkt als Hintergrundbefehl starten, damit das Prozessende meldet.

**Datensatz-Abweichung Set (Nutzerangabe 06.11., 21:07):** `haupt-teil1-2026-11-06`, Szenen H17A und HB2 (Platzierungen 21 bis 27) mit Set 1 statt geplant Set 2 gesteckt; ab H12A-01 Set 2. `state.json` nennt dort `dart_set` 2. Maßgeblich: `anmerkungen.jsonl` im Datensatzordner. Offen: `correct` um `dart_set` erweitern, damit `open_dataset` das auswertet; Set-Abdeckung neu rechnen.

## Vorheriger Stand 06.11.2026
Autonome Entwicklung freigegeben (E-13 bis E-15, `CLAUDE.md`). Codex darf bis 07.11.2026, 00:16 MEZ auch entwickeln; den Kontingentreset löst nur der Nutzer ein.

**Noch nichts davon ist nach `feature/mvp-auto-x01` gemergt.** Alle Pakete liegen auf eigenen Branches, Worktrees unter `.local/worktrees/`. Keine venv in Worktrees: `PYTHONPATH=<worktree>\vision\src` bzw. `app\src` mit der venv des Hauptprojekts. Kein `--basetemp` im Repository, der Aufnahmeschutz blockiert sonst ältere CLI-Tests. Codex read-only kann pytest nicht ausführen (Temp), Suiten prüft der Manager selbst.

| Paket | Branch, Stand | Nächster Schritt |
|---|---|---|
| PK-05c Achsenfusion | `feature/pk-05c-achsen`, `11cca8e`. Codex Runde 1 NACHBESSERN mit 1 BLOCKER, 1 HOCH, 2 MITTEL (`.local/reviews/pk-05c-review-1.md`). Replay 4 → 15 `SICHER` ist daher **nicht belastbar** | Manager-Entwurf vor Nachbesserung: 1. Falscher sicherer Treffer D17 → S17 (6,21 mm Fehler bei 1,83 mm Restfehler): Restfehler begrenzt den Ortsfehler nicht, Drahtabstand muss eine aus Geometrie abgeleitete Unsicherheit abdecken, nicht bloß 4 mm. 2. Zwei Darts im selben Auswertefenster verschmelzen zu `SICHER`: Automat und Strukturprüfung nachweisbar dagegen sichern, die 5 von 650 Fälle und beide Review-Beispiele als Regressionstests aufnehmen. 3. Bandsuche: Texturprüfung auch für Zusatzstücke. 4. `pk10_*`-Werkzeuge kommen mit dem Merge von PK-10. Getrennte Test- und Implementierungsagenten |
| PK-10b Linsenmodell | gemergt `338f4a5`, Runde 3 FREIGABE (`docs/reviews/PK-10b-codex-runde3.md`) | Abendkalibrierung |
| PK-08a Bridge | `feature/pk-08-live`, Tests `22bc270` rot. Runde 1 NACHBESSERN | Frischer Agent setzt „Nachtrag nach Codex-Runde 1“ in `docs/schnittstellen/PK-08-live.md` um (Bindung), danach Review |
| PK-08b Worker | noch nicht begonnen | `python -m localdarts_vision.live`, sendet `binding` in `dart` und `board`, beendet sich bei stdin-EOF, nutzt `DetectionMachine` |
| PK-09 Backup | `feature/pk-09-backup`, Tests `9dcbc29` rot. Runde 1 NACHBESSERN | Frischer Agent setzt `.local/reviews/pk-09-nachbesserung-1.md` um, dann Review |
| PK-08 UI | offen | `live`-Status in `app.js` anzeigen, Hinweis `dart_verworfen`; Live-Status beim Verbinden senden |

**Laufende Hintergrundarbeit beim Schreiben:** keine.

**Bestandsanalyse Erkennung 06.11.2026:** `docs/m3/erkennung-bestandsanalyse-2026-11-06.md`, uncommittet. Niedrige SICHER-Quote kommt überwiegend von Maske und Achsfindung, nicht von der Kalibrierung (Oktoberkalibrierung beim Replay 8 bis 23 min alt; H+k1 15 → 17 SICHER). **Wartet auf Nutzerentscheidung** zur Reihenfolge (Wahrheitsdatensatz, Hough-Variante, Verfahren A/B). Bis dahin keine Erkennungsänderung.

**Abendablauf nach Lichtring-Bestätigung durch den Nutzer** (gilt bis dahin als aus; keine Bewertung bei Tageslicht): Leerbilder je Kamera in einen neuen Ordner aufnehmen, `calibrate-fit` je Kamera mit neuem Zielordner, `overlay.png` sichten, Ergebnis nur über `--calibration-dir` nutzen; produktive Kalibrierung nicht überschreiben. Es gibt noch kein fertiges Leerbild-Aufnahmewerkzeug; `.local/start_2026-11-05/hw_probe.py` und `identity_probe.py` sind Vorlagen, der DSHOW-Index ist nicht stabil (E-03). Voraussetzung: PK-10b FREIGABE.

**PK-05c geklärt durch Review:** Die beiden Winkelverschärfungen sind berechtigt. Die Selbstwiderspruchs-Regel ist nur Eingabeprüfung, `outlier_tip_mm` schützt nicht vor dem BLOCKER. Das Argument „jeder Dart gegen das Bild davor“ ist widerlegt. `fork_fraction` ist kein unabhängiger Sicherheitsnachweis. Darts nahe der Verbindungslinie zweier Kameras bleiben absichtlich `UNSICHER`.

- **Branch:** `feature/mvp-auto-x01`, kein Push, kein Merge nach `main` (`main` = `7b922d9`).
- **Uncommittet:** Auftragsdateien im Projektstamm (bewusst), Bestandsanalyse und diese Handoff-Änderung.
- **Worktrees:** `pk-03`, `pk-04`, `pk-05` sauber und gemergt, können entfernt werden; `pk-05c`, `pk-08`, `pk-09`, `pk-10` aktiv. Worktrees haben keine eigene venv: `PYTHONPATH=<worktree>\vision\src` mit `vision\.venv` des Hauptprojekts.
- **Letzte Tests (06.11.2026, Dell):** `vision` 1161 passed mit Echtdaten, `app` 843 passed, Node 18 passed.
- **Sicherung:** `%USERPROFILE%\LocalDartsBackups\2026-11-05_vor_entwicklungsstart\` (Stand vor Entwicklung).

| Paket | Stand | Codex |
|---|---|---|
| PK-01 X01-Kern | gemergt | Runde 4 FREIGABE |
| PK-02 Persistenz | gemergt | Runde 6 FREIGABE |
| PK-03 Kamera | gemergt | Runde 5 FREIGABE, Grenzen |
| PK-04 Kalibrierung | gemergt | Runde 7 FREIGABE, Grenzen |
| PK-05a/b Erkennung | gemergt | je Runde 5 FREIGABE, Grenzen |
| PK-06 Server | gemergt | Runde 2 FREIGABE |
| PK-07 TV-UI | gemergt | Runde 6 FREIGABE |
| PK-05c, PK-08, PK-09, PK-10 | in Arbeit, siehe oben | Runde 1 je NACHBESSERN |

**Offene Fehler und Risiken**
- **Nutzerhinweis 06.11.2026:** Lichtring derzeit aus, Board nur bei Tageslicht beleuchtet; Livebilder können von älteren Aufnahmen abweichen. Das Board wurde in den letzten Tagen minimal verstellt und Fixierungen wurden nachgezogen (Datum unbekannt). Gespeicherte Kalibrierungen, Leerbilder und Aufnahmen gelten daher nicht ungeprüft für den heutigen Aufbau. Jede Live-Bewertung braucht Prüfung gegen die Basis und vermutlich eine neue Kalibrierung; produktive Kalibrierung nicht überschreiben.
- Ursache der Abweichung geklärt (`docs/m3/PK-10-linsenmodell-analyse.md` auf `feature/pk-10-linse`): Lageänderung, 9-Punkt-Homographie und Radialanteil; Hauptursache von `uneinig` ist die Spitzenortung (E-17, E-18).
- Schwellen von PK-05 sind synthetisch; am echten Board nachziehen.
- Sporadisch je einmal: `test_sys01…[kill]` und `test_live::test_user_interrupt_during_api_recording_closes_cleanly`, Ursache offen.
- Nachbesserungen PK-05 und PK-07 nicht zusammen unter Last gemessen.

**Offen beim Nutzer:** Lichtring gilt als aus, bis der Nutzer das Einschalten bestätigt (geplant Abend 06.11.2026, dann Neukalibrierung; Manager meldet sich dann); dartscore-Ausführung bleibt gesperrt; Codex-Kontingentreset löst nur der Nutzer ein.

**Nächste sichere Schritte:** PK-10b abschließen, PK-05c nach Entwurf nachbessern, PK-08a nachbessern, PK-09 nachbessern, PK-08b bauen, Pakete in `feature/mvp-auto-x01` mergen (E-16 steht in `docs/DECISIONS.md` auf `pk-08` vor E-15, beim Merge ordnen), Abendkalibrierung, Live-Test, sporadische Tests untersuchen.
