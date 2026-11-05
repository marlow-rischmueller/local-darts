# Übergabe

**Kurzstart für neue Sessions:** Verbindlich ist `docs/quellen/Initialauftrag_2026-11-05.md`; er hat Vorrang vor älteren Regeln in `CLAUDE.md`. Quellen v0.2 liegen entpackt unter `.local/quellen_2026-11-03/` (Neuaufbau aus dem ZIP im Projektstamm). Tests: `cd vision; .venv\Scripts\python.exe -m pytest`, `cd app; .venv\Scripts\python.exe -m pytest`. Review: `codex review` durch den Manager.

- **Branch:** `feature/mvp-auto-x01` (von `main` `7b922d9`).
- **Uncommittet:** nur die beiden Auftragsdateien im Projektstamm, bewusst unberührt.
- **Zuletzt:** Bestandsaufnahme, Sicherung, ADR-0005, Paketplan.
- **Letzte Tests:** `vision` 288 passed (`01a4cfb`, Dell).
- **Sicherung:** `%USERPROFILE%\LocalDartsBackups\2026-11-05_vor_entwicklungsstart\` mit `SHA256SUMS.txt` (Bundle, ZIP, `.local` ohne venvs).
- **Offen, Nutzer:** Ausführung von dartscore-Code bleibt gesperrt, bis der Nutzer sie erlaubt.
- **Nächste sichere Aufgabe:** PK-01 (Testagent), parallel PK-03.

## Stand bei Limit-Abbruch (05.11.2026, abends)
- **PK-01:** FERTIG, Codex Runde 4 FREIGABE (`docs/reviews/PK-01.md`).
- **PK-02:** `1ac65f0`, Review 1 NACHBESSERN (`.local/reviews/pk-02-review-1.md`). Sonnet-Nachbesserung lief im Hauptcheckout, evtl. unvollständig und uncommittet: Tests prüfen, dann Review 2.
- **PK-03:** Branch `feature/pk-03-kamera`, `21ca598`, Review 2 NACHBESSERN. Nachbesserung (Befunde 2, 3; Befund 1 als Grenze) lief im Worktree, evtl. uncommittet. Danach Review 3, Merge in `feature/mvp-auto-x01`. Echtbilder: EINDEUTIG, Inlier 226–291.
- **PK-04:** Branch `feature/pk-04-kalibrierung`, `e1c4c90`, Review 1 NACHBESSERN (`.local/reviews/pk-04-review-1.md`, 2 Blocker: Hintergrund umgeht Driftgrenze, Spiegelung und Ringfehler gelten als gültig). Nachbesserung NICHT gestartet.
- **PK-05:** Worktree `.local/worktrees/pk-05`, Testagent lief, Tests evtl. uncommittet. Implementierung nicht gestartet.
- **PK-06…09:** nicht begonnen.
- **Live-Test:** braucht Lichtring; Nutzer meldet sich.
