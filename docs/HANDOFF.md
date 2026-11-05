# Übergabe

Nur der Manager ändert diese Datei; fortlaufend aktuell halten (E-08).

**Kurzstart:** Verbindlich ist `docs/quellen/Initialauftrag_2026-11-05.md`, ergänzt um E-07 bis E-09 in `docs/DECISIONS.md`. Quellen v0.2: `.local/quellen_2026-11-03/`. Tests: `cd vision; .venv\Scripts\python.exe -m pytest` (Echtdaten: `LOCALDARTS_TEST_DATA=<Projekt>\.local`), `cd app; .venv\Scripts\python.exe -m pytest`.

- **Branch:** `feature/mvp-auto-x01`, kein Push, kein Merge nach `main`.
- **Uncommittet:** Auftragsdateien im Projektstamm (bewusst); Worktrees siehe unten.
- **Sicherung:** `%USERPROFILE%\LocalDartsBackups\2026-11-05_vor_entwicklungsstart\`.

| Paket | Stand | Tests | Codex |
|---|---|---|---|
| PK-01 | fertig | Dell, 555 grün (`app`) | Runde 4 FREIGABE |
| PK-02 | `29819d1` | Dell, 585 grün (`app`) | Runde 2 läuft |
| PK-03 | `feature/pk-03-kamera` `9960276`, Worktree `pk-03` | Dell, 435 grün | Runde 3 läuft |
| PK-04 | `feature/pk-04-kalibrierung` `e1c4c90`, Worktree `pk-04` | Dell, 459 grün mit Echtdaten | Runde 1 NACHBESSERN; Nachbesserung läuft (Sonnet) |
| PK-05 | Worktree `pk-05`, `033f244`; Tests a (Sonnet) und b (Opus low) laufen | RED | – |
| PK-06…09 | offen | – | – |

**Modellvergleich (E-09):** V1 PK-05a Sonnet, V2 PK-05b Opus low, V3 PK-06 Opus low, V4 PK-07 Sonnet. Danach verbindlicher Stopp bis zur Nutzerentscheidung.

**Offen:** Sporadischer Einzelfehler `test_sys01…[kill]` nicht reproduziert (20 Läufe grün). Live-Test braucht den Lichtring; Nutzer meldet sich. dartscore-Ausführung bleibt gesperrt.

**Nächster Schritt:** Reviews auswerten, PK-02/03 abschließen, PK-03 und PK-04 in `feature/mvp-auto-x01` mergen.
