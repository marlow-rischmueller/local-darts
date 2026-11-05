# Übergabe

Nur der Manager ändert diese Datei; fortlaufend aktuell halten (E-08).

**Kurzstart:** Verbindlich ist `docs/quellen/Initialauftrag_2026-11-05.md`, ergänzt um E-07 bis E-09 in `docs/DECISIONS.md`. Quellen v0.2: `.local/quellen_2026-11-03/`. Tests: `cd vision; .venv\Scripts\python.exe -m pytest` (Echtdaten: `LOCALDARTS_TEST_DATA=<Projekt>\.local`), `cd app; .venv\Scripts\python.exe -m pytest`.

- **Branch:** `feature/mvp-auto-x01`, kein Push, kein Merge nach `main`.
- **Uncommittet:** Auftragsdateien im Projektstamm (bewusst); Worktrees siehe unten.
- **Sicherung:** `%USERPROFILE%\LocalDartsBackups\2026-11-05_vor_entwicklungsstart\`.

| Paket | Stand | Tests | Codex |
|---|---|---|---|
| PK-01 | fertig | Dell, 555 grün (`app`) | Runde 4 FREIGABE |
| PK-02 | im Branch | Dell, 593 grün (`app`) | Runde 4 NACHBESSERN, Restbefund in Arbeit |
| PK-03 | gemergt `e0ce0de` | Dell, 436 grün | Runde 5 FREIGABE mit dokumentierten Grenzen |
| PK-04 | `feature/pk-04-kalibrierung`, Worktree `pk-04` | Dell, 614 grün mit Echtdaten | Runde 3 läuft |
| PK-05a (V1) | Worktree `pk-05` | Dell, 130 grün mit Echtdaten | Runde 1 läuft |
| PK-05b (V2) | Worktree `pk-05`, Tests `963dbb7` | RED | Implementierung läuft (Opus low) |
| PK-06 (V3) | Schnittstelle da | – | Tests laufen (Opus low) |
| PK-07 (V4), PK-08, PK-09 | offen | – | – |

**Modellvergleich (E-09):** V1 PK-05a Sonnet, V2 PK-05b Opus low, V3 PK-06 Opus low, V4 PK-07 Sonnet. Danach verbindlicher Stopp bis zur Nutzerentscheidung.

**Offen:** Sporadisch je einmal: `test_sys01…[kill]` (60 Läufe grün) und `test_live::test_user_interrupt_during_api_recording_closes_cleanly`. Echte Kalibrierungen liegen am Doppelring bis 4,4 mm daneben (`MAX_COMBINED_ERROR_MM` 5,0): vor Live-Test `compensate` einsetzen und neu bewerten. Replay PK-05a: 30 von 45 `UNSICHER`, Ursache offen. Live-Test braucht den Lichtring; Nutzer meldet sich. dartscore-Ausführung bleibt gesperrt.

**Nächster Schritt:** Reviews auswerten, PK-02 abschließen, PK-04 mergen, dann PK-05 und V3/V4.
