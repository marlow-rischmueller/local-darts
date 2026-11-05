# Entscheidungen

Knapp; wichtige Weichen als ADR.

| Nr. | Datum | Entscheidung | Grund | Verworfen | Reversibel | Bezug |
|---|---|---|---|---|---|---|
| E-01 | 05.11.2026 | Eigener Kern, dartscore nur Referenz | Vertragslücken sitzen im Kern | Fork, Teilübernahme | ja (Branch) | ADR-0005 |
| E-02 | 05.11.2026 | Entwicklung auf `feature/mvp-auto-x01`, Pakete bei Bedarf in Worktrees unter `.local/worktrees/` | Initialauftrag §3 | direkt auf `main` | ja | Initialauftrag |
| E-03 | 05.11.2026 | Kameraidentität per Bildinhalt gegen Referenzbild prüfen, nie per DSHOW-Index | DSHOW-Reihenfolge wechselte erneut (siehe STATUS); klare Trennung 587–631 gegen ≤ 69 Inlier | Seriennummer („YHTek“ doppelt), Index, Port allein | ja | CAM-002, EVT-16 |
| E-04 | 05.11.2026 | UI ohne Node-Build | Offline-Kaltstart, kleinster Pfad zum MVP | React/Vite | ja | SYS-09 |
| E-05 | 05.11.2026 | `ctrl_c_probe.py` setzt geerbtes Strg+C-Attribut zurück | Beide Fehlschläge kamen vom Agent-Elternprozess, nicht vom Produkt | Tests überspringen | ja | R-30 |
| E-06 | 05.11.2026 | Sicherung auf derselben Platte (`%USERPROFILE%\LocalDartsBackups\`) | Kein zweites Medium verfügbar; schützt nur gegen Repo-Fehler, nicht gegen Plattendefekt | – | ja | Initialauftrag §3 |
| E-07 | 05.11.2026 | Nutzerregel: Subagenten laufen standardmäßig auf aktuellem Sonnet, Effort je Aufgabe so niedrig wie vertretbar. Opus nur, nachdem das Codex-Review zweimal negativ war und Nachbesserungen nicht geholfen haben. Pakete bleiben klein und präzise | Limits schonen | gleiches Modell wie der Manager | ja | Nutzer, Initialauftrag §4 |
