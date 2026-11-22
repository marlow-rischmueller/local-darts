# Übergabe

Nur der Manager ändert diese Datei. Kompakt halten (≤ ~120 Zeilen); Abgeschlossenes ins Archiv.
Frühere Übergaben: `docs/archiv/HANDOFF-bis-2026-11-07.md`, `docs/archiv/HANDOFF-2026-11-07-bis-2026-11-22.md`.

## Stand 22.11.2026 – Bereinigung und Fertigstellung (E-66), Manager Opus 5.5
- Branch `feature/mvp-auto-x01`; Plan `docs/PLAN.md`; Pakete `docs/TASKS.md`.
- Erledigt: E-66 (Nutzerfreigabe), E-67 (Kalibrierung nach `%USERPROFILE%\LocalDartsData\calibration\2026-11-06_abend`,
  SHA256-Liste daneben), E-68 (Architektur P1.1), Git-Bereinigung (`docs/BEREINIGUNG.md`: 30 Branches, 32 Worktrees),
  Doku neu (`CLAUDE.md`, `README.md`, `AGENTS.md`, `docs/02-architektur.md`, `STATUS`, `TASKS`, dieses HANDOFF).
- Worktrees: nur `.local/worktrees/pk18a` (geparkt, venv-Junctions auf Hauptverzeichnis – vor Entfernen mit `rmdir` lösen).
- Branches: `feature/mvp-auto-x01`, `feature/pk18a-live-sitzung` (geparkt), `feature/pk-05d` (negatives Experiment,
  nur erzwungen löschbar → bleibt), `main`.
- **Laufend:**
  - B0.3 Ausgangsmessung: `.local/baseline-2026-11-22/run.sh` (Hintergrund), Ergebnis `summary.txt`, JUnit-Dateien je Testdatei.
  - Anforderungsabdeckung: Sonnet-Subagent (nur lesend), Ausgabe `.local/plan-2026-11-22/anforderungsabdeckung.md`.
- **Als Nächstes:** B0.3 auswerten → B0.4 Replay-Referenz → Abdeckung in `docs/ANFORDERUNGEN-ABDECKUNG.md` und Phase-3-
  Pakete → P1.1-Spezifikation und Codex-Auftrag vorbereiten (Start nach 27.11. 12:21) → B2.2/B2.4 (normal, ohne Codex).
- **Blocker:** Codex bis 27.11.2026 12:21. Hardware nur nach Bereitschaftsmeldung.
