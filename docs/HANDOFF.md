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
- Weiter erledigt: Anforderungsabdeckung `docs/ANFORDERUNGEN-ABDECKUNG.md` (Sonnet-Subagent `a81e5bed22628bdd8`, nur
  lesend; Manager korrigierte veraltete Messangabe 14/90 → Live-Test 1), Phase-3-Pakete F3.1–F3.10 in `PLAN.md`,
  P1.1-Spezifikation `docs/pakete/P1.1-dauerbetrieb.md`, B2.2 Teil 1 (fünf Einmalwerkzeuge entfernt, `da5e787`).
- P1.4/I1: Fund stammt aus PK-18a-Analyse (`.local/pk18a/design2/ANALYSE.md`). Mögliche Hauptlinien-Abschwächung:
  `_resend_leer` unterdrückt das erste LEER eines neuen Prozesses bei erster Marke; LEER über `feed` nach Neustart
  (Referenz = belegtes Board) aber denkbar, `Match._closes` prüft nur `occupied`. → Reproduktionstest (App+Worker-Fake)
  nach Ende der Ausgangsmessung schreiben.
- **Laufend:** B0.3 Ausgangsmessung `.local/baseline-2026-11-22/run.sh` (Hintergrund, Start 23:20, auf Arbeitsverzeichnis
  → bis Ende keinen getesteten Code ändern).
- **Als Nächstes:** B0.3 auswerten → I1-Reproduktion → B0.4 Replay-Referenz (`vision/tools/pk16j_replay.py replay|compare`
  über alle Sitzungen in `%USERPROFILE%\LocalDartsData\live501\captures`) → B2.2 Rest/B2.4 → Codex-Aufträge P1.1–P1.4
  (ab 27.11. 12:21).
- **Blocker:** Codex bis 27.11.2026 12:21. Hardware nur nach Bereitschaftsmeldung.
