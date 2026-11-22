# Git-Sicherung vor unabhängiger Gesamtüberprüfung (22.11.2026)

Entwicklung auf Nutzeranweisung unterbrochen. Kein Push, kein Merge nach `main`, keine destruktiven Git-Aktionen.
Die ZIP-Sicherung des Projektordners (inkl. `.git`, `.local`) erstellt der Nutzer selbst.

## Wiederherstellungspunkte (lokale, annotierte Tags)
- `sicherung-2026-11-22-vor-gesamtpruefung` → `feature/mvp-auto-x01` (Integrationsstand inkl. PK-18g und dieser Datei).
- `sicherung-2026-11-22-pk18a-r5` → `f97e151` auf `feature/pk18a-live-sitzung` (PK-18a Runde 5, nicht integriert).

## Branches
- `feature/mvp-auto-x01`: Integrationsbranch, 493 Commits vor `main`. Zuletzt integriert: PK-18g (`b23296f`), davor u. a.
  PK-19a, PK-19c, PK-16k R10, PK-18b, PK-18c. Danach nur Dokumentation (HANDOFF/DECISIONS bis E-65).
- `main` `7b922d9`: unverändert (1 Commit vor `origin/main`, alter Stand, nicht gepusht).
- **Nicht integriert (Commits nicht in `feature/mvp-auto-x01`):**
  - `feature/pk18a-live-sitzung` (Worktree `.local/worktrees/pk18a`, HEAD `f97e151`, 7 Commits: `385eafa`, Merge `7d2a487`,
    `89d7dbb`, `a71c552`, `54c4436`, `c056a3c`, `f97e151`). Alle „unreviewed“; Nachprüfung 5 (Opus, E-65):
    **NACHBESSERN** (M1 L2-Regression, M2 quadratische Widerrufsprüfung unter Lock, M3 Browser-Regressionen; Sicherheit hält).
    Bericht `.local/reviews/pk18a-review-5-opus.md`, Analysen `.local/pk18a/design*/ANALYSE.md`.
  - `feature/pk-05d` (4 Commits, 07.11.): negatives Experiment, bewusst nicht integriert.
- Alle übrigen 31 Feature-Branches sind vollständig in `feature/mvp-auto-x01` enthalten (Worktrees unter `.local/worktrees/`,
  jeweils ohne uncommittete Änderungen).

## Uncommittet
- Alle Worktrees sauber (geprüft 22.11.).
- Hauptverzeichnis: zwei unversionierte Nutzerdateien (`CustomDartSoftware_ClaudeCode_Anforderungen_Entwicklungsstart_2026-11-03.zip`,
  `CustomDartSoftware_ClaudeCode_Initialauftrag.md`) – bewusst nicht committet (Quelldokumente des Nutzers; in der ZIP-Sicherung enthalten).
- Temporärer Review-Worktree `%TEMP%\pk18a-review5-baseline-729aa58` (detached `729aa58`, sauber) noch registriert;
  nicht entfernt (Freigabe ausstehend). Nicht Teil der ZIP-Sicherung.
- Nicht in Git (per Design): `.local/` (Prompts, Reviews, Belege, Proben), Daten unter `%USERPROFILE%\LocalDartsData`.

## Offene Arbeiten
- PK-18a: Runde 6 (M1–M3, N1, N2) oder Parken – Nutzerentscheidung nach Vergleichsanalyse (PK-18a vs. stabile Architektur +
  PK-18e; Analyse im Gesprächsverlauf vom 22.11., Kern: kein Live-Test-1-Problem erfordert nachweislich PK-18a, nur die
  E-61-Sitzungsanforderungen).
- PK-18e (Auftrag vorbereitet `.local/prompts/pk18e-impl-1.md`, Basis offen), PK-18f (inkl. I1), Phase 2 (PK-18d, PK-18h),
  Phase 3 (Replay-Adapter, PK-16k-Härtung), inkrementelle Sicherung (E-62), Bereitschaftsmeldung Live-Test 2.
- Offene Bedienentscheidungen ohne Nutzerantwort: Sitzungsende durch jeden Browser; Sitzungsende erhält Spiel; E-63-Bestätigung;
  E-64-fail-closed-Folgen.
- Codex-Wochenlimit bis 27.11.2026 12:21. Keine laufenden Agenten, Codex-Sessions oder Hintergrundbefehle.
