# CustomDartSoftware

Verbindliche Projektregeln: `CLAUDE.md` (Fassung ab 22.11.2026, E-66) und `docs/DECISIONS.md`.
Arbeitsplan: `docs/PLAN.md`. Neuere ausdrückliche Nutzeraufträge haben Vorrang. Einstieg: `docs/HANDOFF.md`.

Claude leitet als Manager. Codex-Sessions bearbeiten genau den Auftrag, den der Manager übergibt (Tests,
Implementierung oder Review), im genannten Worktree. Eine implementierende Session gibt ihre Änderung nie selbst
frei; Reviews laufen in einer anderen, frischen Session. Höchstens zwei Implementierungen parallel.
Tests nie abschwächen, um eine Freigabe zu erreichen. Keine Hardware- oder Kameratests vor Bereitschaftsmeldung des
Nutzers, kein Push, kein Merge nach `main`, keine Änderung von Rohaufnahmen, Ground Truth oder Kalibrierungen, keine
Holdout-Daten zur Abstimmung. Nur der Manager pflegt `docs/HANDOFF.md`, `docs/STATUS.md`, `docs/TASKS.md`,
`docs/DECISIONS.md` und `docs/PLAN.md`.

**Browser (E-144):** Niemals Edge/Chrome/Chromium starten (auch nicht headless; sperrt das Windows-Konto). Browsertests nur mit Firefox,
eine Instanz je Testsitzung. `LOCALDARTS_ALLOW_CHROMIUM` nie setzen.

**Temp-Dateien (E-148):** Codex läuft unter dem Sandbox-Konto `CodexSandbox…`; was es anlegt, kann der Nutzer ohne Adminrechte nicht löschen.
Deshalb für jeden Test-/Werkzeuglauf `TEMP`/`TMP` auf einen eigenen Ordner `%LOCALAPPDATA%\Temp\cx-<paket>` setzen (nie den
Standardordner `%TEMP%\pytest-of-*` verwenden) und diesen Ordner **vor Sessionende selbst löschen**; Löschung im Abschlussbericht nennen.
