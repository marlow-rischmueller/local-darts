# Bereinigungsprotokoll

Nachweis aller Entfernungen im Rahmen von E-66. Je Eintrag: was, warum, wie geprüft, wo erhalten.

## 22.11.2026 – Git-Struktur (Manager)
**Prüfung vorab:** Für jeden Branch `git merge-base --is-ancestor <branch> feature/mvp-auto-x01`; für jeden Worktree
`git status --porcelain` (alle 0 Änderungen) und ignorierte Inhalte außer venv/Caches. Branch-Spitzen vor der Bereinigung:
`.local/archiv/branches-vor-bereinigung-2026-11-22.txt`. Sicherungstags unverändert.

- **30 Branches gelöscht** mit `git branch -d` (nicht erzwungen; Git lehnt nicht enthaltene Branches ab): alle
  vollständig in `feature/mvp-auto-x01` enthalten (live501-ui/-worker, pk-03, pk-04, pk-05, pk-05c, pk-05e, pk-08, pk-09,
  pk-10, pk-11a/b/f, pk-14, pk16-statuszeile, pk16a, pk16b, pk16b-v2, pk16c, pk16h, pk16i1-maske/-axis-test, pk16i2,
  pk16ja, pk16k, pk18b, pk18c, pk18g, pk19a, pk19c). Commits bleiben über den Integrationsbranch erreichbar.
- **Erhalten:** `feature/pk18a-live-sitzung` (geparkt, nicht integriert, Worktree `.local/worktrees/pk18a` bleibt),
  `feature/pk-05d` (negatives Experiment E-24; Löschen ginge nur erzwungen), `main`.
- **32 Worktrees entfernt** (`git worktree remove` ohne `--force`, inkl. Temp-Worktree `pk18a-review5-baseline-729aa58`).
  Vorher: venv-Junctions in pk16k, pk18b, pk18c, pk19a, pk19c mit `rmdir` nur als Verknüpfung gelöst (Ziel-venv geprüft intakt).
  Ignorierte Arbeitsdaten der Worktrees (`.local`, Belege/Proben, 67 PNG-Diagnosebilder aus pk16i1, keine DB, keine
  Rohaufnahmen) **verschoben** nach `.local/archiv/worktree-local/<worktree>/`. Verbliebene Reste (Kopien versionierter
  Dateien, durch die Codex-Sandbox gesperrte `.pytest_cache`) verschoben nach `.local/archiv/worktree-reste/`.
