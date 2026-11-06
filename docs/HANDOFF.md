# Übergabe

Nur der Manager ändert diese Datei; fortlaufend aktuell halten (E-08).

**Kurzstart:** Verbindlich ist `docs/quellen/Initialauftrag_2026-11-05.md`, ergänzt um E-07 bis E-09 in `docs/DECISIONS.md`. Quellen v0.2: `.local/quellen_2026-11-03/`. Tests: `cd vision; .venv\Scripts\python.exe -m pytest` (Echtdaten: `LOCALDARTS_TEST_DATA=<Projekt>\.local`), `cd app; .venv\Scripts\python.exe -m pytest`.

- **Branch:** `feature/mvp-auto-x01`, kein Push, kein Merge nach `main`.
- **Uncommittet:** Auftragsdateien im Projektstamm (bewusst); Worktrees siehe unten.
- **Sicherung:** `%USERPROFILE%\LocalDartsBackups\2026-11-05_vor_entwicklungsstart\`.

| Paket | Stand | Tests | Codex |
|---|---|---|---|
| PK-01 | fertig | Dell, 555 grün (`app`) | Runde 4 FREIGABE |
| PK-02 | fertig | Dell, 835 grün (`app`) | Runde 6 FREIGABE |
| PK-03 | gemergt `e0ce0de` | Dell, 436 grün | Runde 5 FREIGABE mit dokumentierten Grenzen |
| PK-04 | Worktree `pk-04`, Nachbesserung uncommittet nach Limit | Dell, 662 grün (Stand vor Fix) | Runde 4 NACHBESSERN; Fix läuft |
| PK-05a (V1, Sonnet) | Worktree `pk-05` | Dell, 243 grün | Runde 3 NACHBESSERN; Rest offen |
| PK-05b (V2, Opus low) | Worktree `pk-05`, committet Runde-2-Stand | Dell, 52 grün | Runde 2 NACHBESSERN; Fix durch Limit abgebrochen, ohne Änderungen |
| PK-06 (V3, Opus low) | fertig | Dell, 210 grün | Runde 2 FREIGABE |
| PK-07 (V4, Sonnet) | im Branch | Dell, 835 grün, Node 18 | Runde 2 NACHBESSERN; Fix läuft |
| PK-08, PK-09 | offen | – | – |

**Modellvergleich (E-09):** V1 PK-05a Sonnet, V2 PK-05b Opus low, V3 PK-06 Opus low, V4 PK-07 Sonnet. Danach verbindlicher Stopp bis zur Nutzerentscheidung.

**Offen:** Sporadisch je einmal: `test_sys01…[kill]` (60 Läufe grün) und `test_live::test_user_interrupt_during_api_recording_closes_cleanly`. Echte Kalibrierungen weichen am Doppelring je Sektor 2 bis 7 mm ab, vermutlich fehlende Linsenentzerrung: eigenes Paket vor dem Live-Test nötig. Replay PK-05a: 30 von 45 `UNSICHER`, Ursache offen. Live-Test braucht den Lichtring; Nutzer meldet sich. dartscore-Ausführung bleibt gesperrt.

**Nächster Schritt:** Reviews auswerten, PK-02 abschließen, PK-04 mergen, dann PK-05 und V3/V4.
