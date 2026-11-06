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
| E-08 | 05.11.2026 | Nutzerregel: `docs/HANDOFF.md` wird fortlaufend gepflegt (nach Paket, wichtigem Commit, Review, Blocker, Grundsatzentscheidung und vor längeren Arbeiten) und nur vom Manager geändert; kompakt halten | Handoff soll jederzeit den echten Stand zeigen | nur Update bei Sessionende | ja | Nutzer |
| E-09 | 05.11.2026 | Modellvergleich mit vorab festgelegter Zuordnung: V1 PK-05a Sonnet, V2 PK-05b Opus 5.5 `effort: low`, V3 PK-06 Opus 5.5 `effort: low`, V4 PK-07 Sonnet. Test- und Implementierungsagent je Aufgabe mit derselben Variante. PK-02/03/04 zählen nicht mit, weil sie bereits laufen. Nach dem Vergleich verbindlicher Stopp bis zur Nutzerentscheidung; Sonnet bleibt bis dahin Standard | Nutzerauftrag; Paare aus ohnehin anstehender Arbeit mit ähnlichem Gebiet (Vision, App) | künstliche Doppelimplementierung | ja | Nutzer |
| E-10 | 06.11.2026 | `SICHER` verlangt drei Kameras innerhalb 3 mm und mindestens 4 mm Drahtabstand; `UNSICHER` wird gewertet und angezeigt | Ein falscher sicherer Treffer ist schlimmer als eine Rückfrage | zwei Kameras genügen | ja | PK-05, GAME-006 |
| E-11 | 06.11.2026 | Kalibrierprüfung gegen Basiswert je Kamera statt absoluter Grenze | Echte Abweichung 2 bis 7 mm überdeckt absolute Grenzen | absolute Grenze | ja | PK-04 |
| E-12 | 06.11.2026 | Store sperrt nach fehlgeschlagenem Rollback bis zum Neustart | Neuverbindung erzeugte neue Fehler | Neuverbindung | ja | PK-02 |
| E-13 | 06.11.2026 | Nutzerregel, ersetzt E-07: Manager wählt Modell und Effort je Subagent frei (Sonnet, Opus 5.5, je Low/Medium/High). Sonnet ist Standard, Opus für Komplexes auch ohne negatives Review. Keine weiteren Modellbenchmarks | Gesamteffizienz bis zur Freigabe zählt, nicht der einzelne Aufruf | Eskalation nur nach zwei negativen Reviews | ja | Nutzer, `docs/MODELLVERGLEICH.md` |
| E-14 | 06.11.2026 | Nutzerregel: maximal ein Claude-Entwicklungsagent und ein Codex-Entwicklungsagent parallel. Bis 07.11.2026, 00:16 MEZ darf Codex auch Tests, Implementierung, Fehlerbehebung, Refactoring und Untersuchungen übernehmen; Implementierung und Review in getrennten Sessions. Kontingentreset löst nur der Nutzer ein | Kontingent produktiv nutzen, Qualitätsregeln bleiben | Codex nur als Reviewer (gilt danach wieder) | ja | Nutzer |
| E-15 | 06.11.2026 | Nutzerregel: Handoff-Pflege und Context-Richtwerte (100K/150K/200K/220K) stehen in `CLAUDE.md`; kein automatisches Handoff-System | Sessionwechsel ohne Wissensverlust | Hooks, Monitoring | ja | Nutzer, E-08 |
