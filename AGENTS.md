# CustomDartSoftware

Verbindliche Projektregeln: `CLAUDE.md`, `docs/quellen/Initialauftrag_2026-11-05.md`,
`docs/quellen/Auftrag_2026-11-06_Datensatz.md`, `docs/DECISIONS.md`.
Neuere ausdrückliche Nutzeraufträge haben Vorrang. Aktueller Einstieg: `docs/HANDOFF.md`.

Seit 11.11.2026 (E-30) leitet Claude Fable 5.2 als Manager. Codex-Sessions bearbeiten genau den
Auftrag, den der Manager übergibt (Tests, Implementierung oder Review), im genannten Worktree.
Eine implementierende Session gibt ihre Änderung nie selbst frei; Reviews laufen in einer anderen,
frischen Session. Höchstens zwei Implementierungen parallel.
Keine Hardware- oder Kameratests vor Bereitschaftsmeldung des Nutzers, kein Push, kein Merge nach
`main`, keine Änderung von Originaldaten, keine Holdout-Daten zur Abstimmung.
Nur der Manager pflegt `docs/HANDOFF.md`, `docs/STATUS.md`, `docs/TASKS.md` und `docs/DECISIONS.md`.
