# Übergabe

Nur der Manager ändert diese Datei; fortlaufend aktuell halten (E-08).

**Kurzstart:** Verbindlich ist `docs/quellen/Initialauftrag_2026-11-05.md`, ergänzt um E-07 bis E-12 in `docs/DECISIONS.md`. Quellen v0.2: `.local/quellen_2026-11-03/`. Tests: `cd vision; .venv\Scripts\python.exe -m pytest` (Echtdaten: `LOCALDARTS_TEST_DATA=<Projekt>\.local`), `cd app; .venv\Scripts\python.exe -m pytest`, `cd app; node --test tests/ui/logic.test.mjs`.

## Stand 06.11.2026, Sessionwechsel empfohlen (Context über 220K)
Autonome Entwicklung freigegeben (E-13 bis E-15, `CLAUDE.md`). Codex darf bis 07.11.2026, 00:16 MEZ auch entwickeln; den Kontingentreset löst nur der Nutzer ein.

**Noch nichts davon ist nach `feature/mvp-auto-x01` gemergt.** Alle Pakete liegen auf eigenen Branches, Worktrees unter `.local/worktrees/`. Keine venv in Worktrees: `PYTHONPATH=<worktree>\vision\src` bzw. `app\src` mit der venv des Hauptprojekts. Kein `--basetemp` im Repository, der Aufnahmeschutz blockiert sonst ältere CLI-Tests. Codex read-only kann pytest nicht ausführen (Temp), Suiten prüft der Manager selbst.

| Paket | Branch, Stand | Nächster Schritt |
|---|---|---|
| PK-05c Achsenfusion | `feature/pk-05c-achsen`, implementiert. Agent: 1398 passed; Replay `SICHER` 4 → 15, `UNSICHER` 41 → 30 (Konsistenz, keine Wahrheit) | Codex-Review läuft: `.local/reviews/pk-05c-review-1.md`, Log `.log`, Prompt `pk-05c-prompt-1.md`. Fehlt die Datei nach dem Wechsel, Review neu starten |
| PK-10b Linsenmodell | `feature/pk-10-linse`, `cd1ab86` plus Tests `36c4853`. Runde 1 NACHBESSERN | Codex-Implementierung läuft (Prompt `.local/reviews/pk-10b-impl-2.md`, Log `pk-10b-impl-2.log`), uncommittet im Worktree. Danach Suite, Commit, neue Review-Session |
| PK-08a Bridge | `feature/pk-08-live`, Tests `22bc270` rot. Runde 1 NACHBESSERN | Frischer Agent setzt „Nachtrag nach Codex-Runde 1“ in `docs/schnittstellen/PK-08-live.md` um (Bindung), danach Review |
| PK-08b Worker | noch nicht begonnen | `python -m localdarts_vision.live`, sendet `binding` in `dart` und `board`, beendet sich bei stdin-EOF, nutzt `DetectionMachine` |
| PK-09 Backup | `feature/pk-09-backup`, Tests `9dcbc29` rot. Runde 1 NACHBESSERN | Frischer Agent setzt `.local/reviews/pk-09-nachbesserung-1.md` um, dann Review |
| PK-08 UI | offen | `live`-Status in `app.js` anzeigen, Hinweis `dart_verworfen`; Live-Status beim Verbinden senden |

**Laufende Hintergrundarbeit beim Schreiben:** Codex PK-10b-Implementierung, Codex-Review PK-05c. Beide schreiben nur in `.local/reviews/` bzw. den Worktree `pk-10`. Vor dem Fortsetzen mit `git -C .local/worktrees/pk-10 status --short` und dem Log prüfen, ob sie fertig sind.

**Abendablauf nach Lichtring-Bestätigung durch den Nutzer** (gilt bis dahin als aus; keine Bewertung bei Tageslicht): Leerbilder je Kamera in einen neuen Ordner aufnehmen, `calibrate-fit` je Kamera mit neuem Zielordner, `overlay.png` sichten, Ergebnis nur über `--calibration-dir` nutzen; produktive Kalibrierung nicht überschreiben. Es gibt noch kein fertiges Leerbild-Aufnahmewerkzeug; `.local/start_2026-11-05/hw_probe.py` und `identity_probe.py` sind Vorlagen, der DSHOW-Index ist nicht stabil (E-03). Voraussetzung: PK-10b FREIGABE.

**Offene Entscheidungen PK-05c, vom Review zu bestätigen:** zwei gleichzeitig neue Darts ergeben synthetisch 5 von 650 `SICHER` (dokumentiert als Grenze); `fork_fraction` an Replay-Daten gewählt, knappe Marge; Selbstwiderspruchs-Regel und `outlier_tip_mm`; `test_tip_hidden_in_one_camera_is_recovered_from_its_axis` vom Implementierer verzweigt. Strikter Paarwinkel macht Darts nahe der Verbindungslinie zweier Kameras zu `UNSICHER` (Absicht).

- **Branch:** `feature/mvp-auto-x01`, kein Push, kein Merge nach `main` (`main` = `7b922d9`).
- **Uncommittet:** nur die Auftragsdateien im Projektstamm (bewusst).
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
| PK-05c, PK-08, PK-09, PK-10 | in Arbeit, siehe oben | Runde 1 je NACHBESSERN, PK-05c offen |

**Offene Fehler und Risiken**
- **Nutzerhinweis 06.11.2026:** Lichtring derzeit aus, Board nur bei Tageslicht beleuchtet; Livebilder können von älteren Aufnahmen abweichen. Das Board wurde in den letzten Tagen minimal verstellt und Fixierungen wurden nachgezogen (Datum unbekannt). Gespeicherte Kalibrierungen, Leerbilder und Aufnahmen gelten daher nicht ungeprüft für den heutigen Aufbau. Jede Live-Bewertung braucht Prüfung gegen die Basis und vermutlich eine neue Kalibrierung; produktive Kalibrierung nicht überschreiben.
- Ursache der Abweichung geklärt (`docs/m3/PK-10-linsenmodell-analyse.md` auf `feature/pk-10-linse`): Lageänderung, 9-Punkt-Homographie und Radialanteil; Hauptursache von `uneinig` ist die Spitzenortung (E-17, E-18).
- Schwellen von PK-05 sind synthetisch; am echten Board nachziehen.
- Sporadisch je einmal: `test_sys01…[kill]` und `test_live::test_user_interrupt_during_api_recording_closes_cleanly`, Ursache offen.
- Nachbesserungen PK-05 und PK-07 nicht zusammen unter Last gemessen.

**Offen beim Nutzer:** Lichtring gilt als aus, bis der Nutzer das Einschalten bestätigt (geplant Abend 06.11.2026, dann Neukalibrierung; Manager meldet sich dann); dartscore-Ausführung bleibt gesperrt; Codex-Kontingentreset löst nur der Nutzer ein.

**Nächste sichere Schritte:** PK-10b und PK-05c abschließen, PK-08a nachbessern, PK-09 nachbessern, PK-08b bauen, Pakete in `feature/mvp-auto-x01` mergen (E-16 steht in `docs/DECISIONS.md` auf `pk-08` vor E-15, beim Merge ordnen), Abendkalibrierung, Live-Test, sporadische Tests untersuchen.
