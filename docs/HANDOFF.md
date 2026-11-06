# Übergabe

Nur der Manager ändert diese Datei; fortlaufend aktuell halten (E-08).

**Kurzstart:** Verbindlich ist `docs/quellen/Initialauftrag_2026-11-05.md`, ergänzt um E-07 bis E-12 in `docs/DECISIONS.md`. Quellen v0.2: `.local/quellen_2026-11-03/`. Tests: `cd vision; .venv\Scripts\python.exe -m pytest` (Echtdaten: `LOCALDARTS_TEST_DATA=<Projekt>\.local`), `cd app; .venv\Scripts\python.exe -m pytest`, `cd app; node --test tests/ui/logic.test.mjs`.

## Laufend (Session 06.11.2026)
Autonome Entwicklung wieder freigegeben (E-13 bis E-15, `CLAUDE.md`). Codex darf bis 07.11.2026, 00:16 MEZ auch entwickeln.

- **PK-10:** Analyse fertig (`docs/m3/PK-10-linsenmodell-analyse.md` auf `feature/pk-10-linse`). Ergebnis: Linsenmodell H+k1 lohnt, Hauptursache von `uneinig` ist aber die Spitzenortung (E-17, E-18). PK-10b: Codex-Testsession läuft, danach getrennte Implementierungssession. Logs `.local/pk10/`. Muss bis zur Abendkalibrierung nutzbar sein.
- **PK-08a Bridge:** Tests `3cbfba8`, Implementierung Opus low läuft, Worktree `pk-08`, Branch `feature/pk-08-live`. Danach Teil b (Worker `localdarts_vision.live`).
- **PK-09:** `0470ca8` auf `feature/pk-09-backup`, Codex Runde 1 NACHBESSERN. Festlegungen `.local/reviews/pk-09-nachbesserung-1.md`; wartet auf freien Agentenplatz.
- **PK-05c (neu):** Fusion auf Achsenschnitt, Maske verbessern; Start nach PK-08a.

- **Branch:** `feature/mvp-auto-x01`, kein Push, kein Merge nach `main` (`main` = `7b922d9`).
- **Uncommittet:** nur die Auftragsdateien im Projektstamm (bewusst).
- **Worktrees:** `pk-03`, `pk-04`, `pk-05` sauber und gemergt, können entfernt werden; `pk-08`, `pk-09`, `pk-10` aktiv. Worktrees haben keine eigene venv: `PYTHONPATH=<worktree>\vision\src` mit `vision\.venv` des Hauptprojekts.
- **Laufende Agenten:** siehe oben.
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
| PK-08 Live-Strecke, PK-09 Backup, PK-10 Linsenmodell | offen | – |

**Offene Fehler und Risiken**
- **Nutzerhinweis 06.11.2026:** Lichtring derzeit aus, Board nur bei Tageslicht beleuchtet; Livebilder können von älteren Aufnahmen abweichen. Das Board wurde in den letzten Tagen minimal verstellt und Fixierungen wurden nachgezogen (Datum unbekannt). Gespeicherte Kalibrierungen, Leerbilder und Aufnahmen gelten daher nicht ungeprüft für den heutigen Aufbau. Jede Live-Bewertung braucht Prüfung gegen die Basis und vermutlich eine neue Kalibrierung; produktive Kalibrierung nicht überschreiben.
- Echte Kalibrierungen weichen am Doppelring je Sektor 2 bis 7 mm ab, vermutlich fehlende Linsenentzerrung. Replay: nur 4 von 45 echten Würfen `SICHER`, 24 `uneinig`. Bleibt das so, werden Doubles und Triples unzuverlässig.
- Schwellen von PK-05 sind synthetisch; am echten Board nachziehen.
- Sporadisch je einmal: `test_sys01…[kill]` und `test_live::test_user_interrupt_during_api_recording_closes_cleanly`, Ursache offen.
- Nachbesserungen PK-05 und PK-07 nicht zusammen unter Last gemessen.

**Offen beim Nutzer:** Lichtring gilt als aus, bis der Nutzer das Einschalten bestätigt (geplant Abend 06.11.2026, dann Neukalibrierung; Manager meldet sich dann); dartscore-Ausführung bleibt gesperrt; Codex-Kontingentreset löst nur der Nutzer ein.

**Nächste sichere Schritte:** PK-08a prüfen, PK-10b umsetzen, PK-05c starten, PK-09 nachbessern, PK-08b; Abendkalibrierung nach Lichtring-Bestätigung; sporadische Tests untersuchen.
