# Übergabe

**Kurzstart für neue Sessions:** Verbindlich ist `docs/quellen/Initialauftrag_2026-11-05.md`; er hat Vorrang vor älteren Regeln in `CLAUDE.md`. Quellen v0.2 liegen entpackt unter `.local/quellen_2026-11-03/` (Neuaufbau aus dem ZIP im Projektstamm). Tests: `cd vision; .venv\Scripts\python.exe -m pytest`, `cd app; .venv\Scripts\python.exe -m pytest`. Review: `codex review` durch den Manager.

- **Branch:** `feature/mvp-auto-x01` (von `main` `7b922d9`).
- **Uncommittet:** nur die beiden Auftragsdateien im Projektstamm, bewusst unberührt.
- **Zuletzt:** Bestandsaufnahme, Sicherung, ADR-0005, Paketplan.
- **Letzte Tests:** `vision` 288 passed (`01a4cfb`, Dell).
- **Sicherung:** `%USERPROFILE%\LocalDartsBackups\2026-11-05_vor_entwicklungsstart\` mit `SHA256SUMS.txt` (Bundle, ZIP, `.local` ohne venvs).
- **Offen, Nutzer:** ADR-0005 bestätigen; `CLAUDE.md` um den Kurzstart ergänzen (Änderung wurde vom Auto-Mode gesperrt); Ausführung von dartscore-Code bleibt gesperrt, bis der Nutzer sie erlaubt.
- **Nächste sichere Aufgabe:** PK-01 (Testagent), parallel PK-03.
