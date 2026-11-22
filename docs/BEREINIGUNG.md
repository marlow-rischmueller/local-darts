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

## 22.11.2026 – Einmalige Analysewerkzeuge entfernt (B2.2, Teil 1)
Entfernt (1 135 Zeilen), zuletzt vorhanden in `5cc30e0` (`git show 5cc30e0:vision/tools/<datei>`):
`vision/tools/pk10_analyse.py`, `pk10_diagnostics.py`, `pk10_tables.py` (einmalige Linsenmodell-Analyse PK-10, Ergebnis in
`docs/m3/PK-10-linsenmodell-analyse.md`), `pk11_segment_fixture.py`, `pk11_ui_mock.mjs` (einmalige PK-11-Hilfen).
Prüfung: keine Referenz aus `app/`, `vision/src`, `vision/tests`, `tools/`, `.claude/` (grep auf Datei- und Funktionsnamen);
nur historische Doku verweist darauf. Kein Produkt- oder Testverhalten betroffen.

## 23.11.2026 – Paket-Worktree F3.3
`feature/f33-statistik` (`20a094f`) per `--no-ff` in `84bb004` integriert, danach `git branch -d` und Worktree `.local/worktrees/f33` entfernt (venv-Junctions vorher mit `rmdir` gelöst).

## 23.11.2026 – Paket-Worktree F3.7a
`feature/f37a-autostart` (`8a5b9d1`) per `--no-ff` in `db2a78b` integriert, danach `git branch -d` und Worktree `.local/worktrees/f37a` entfernt (Junction vorher gelöst).
