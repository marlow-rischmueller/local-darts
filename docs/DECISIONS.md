# Entscheidungen

Knapp; wichtige Weichen als ADR.

### E-26 – 07.11.2026: kontrollierter Live-501-Spieltest

Neuer Nutzerauftrag ersetzt die zeitlich abgelaufene Codex-Sonderfreigabe und die
Claude-Modellvorgaben: Codex koordiniert und entwickelt bis zur Vorbereitung des
ersten Live-501-Double-Out-Spiels, maximal zwei Implementierer parallel. Vorhandene
Engine und offline UI bleiben maßgeblich. TDD für neue kritische Spielkommandos durch
separaten Testautor, Review in frischer unabhängiger Session. Beim eng begrenzten
Worker-Stopp-/Bildarchiv-Paket schreibt der Implementierer selbst Regressionstests;
dies ist eine dokumentierte Abweichung zur vollständigen Testautoren-Trennung,
unabhängiges Review bleibt erforderlich. Keine Modellbenchmarks, kein Verfahren B.
Hardware erst nach Bereitschaftsmeldung, Netzwerktransfer erst nach Bestätigung.
Korrektur und Entnahmeakzeptanz sind keine millimetergenaue Ground Truth. Reversibel
auf Feature-Branches; keine Produktivinstallation, kein Push oder Merge nach main.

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
| E-16 | 06.11.2026 | PK-08: Vision läuft als eigener Prozess und spricht per JSON Lines über stdin/stdout mit dem Server; automatische Kommandos entstehen nur im Serverprozess | Getrennte venvs und klare Grenze, HTTP bleibt manuell, Absturz der Kamera trifft das Spiel nicht, Replay ersetzt Worker | gemeinsame venv im selben Prozess; interner HTTP-Endpunkt mit Token | ja | PK-08 |
| E-15 | 06.11.2026 | Nutzerregel: Handoff-Pflege und Context-Richtwerte (100K/150K/200K/220K) stehen in `CLAUDE.md`; kein automatisches Handoff-System | Sessionwechsel ohne Wissensverlust | Hooks, Monitoring | ja | Nutzer, E-08 |
| E-17 | 06.11.2026 | PK-10b: Modell Homographie + k1 mit festem Zentrum, Fit auf Ringmittellinien und Sektorübergängen, in einem optionalen Block der Kalibrierdatei; volles Kameramodell und k2 verworfen. Neukalibrierung landet in neuem Ordner, nie über der produktiven Datei | CV 0,68–0,84 mm statt 2,2–2,8 mm je nach Maß, Parameter stabil; volles K aus einer Ebene nicht eindeutig | K+Pose, Restfeld, k2 | ja | `docs/m3/PK-10-linsenmodell-analyse.md` |
| E-18 | 06.11.2026 | Hauptursache der 24 `uneinig` ist die Spitzenortung, nicht die Geometrie: Querabstand der Achsen zum Dreifachschnitt median 0,64 mm (P90 4,55 mm, Maximum 31,78 mm, Konsistenzmaß ohne Ground Truth), Endpunkte median 12,6 mm. PK-05c stellt die Fusion auf den Achsenschnitt um und verbessert die Maske | Analyse PK-10a, REPLAY | Linsenmodell allein | ja | PK-05, E-10 |
| E-19 | 06.11.2026 | Nutzer nimmt Kalibrierung `.local/kalibrierung/2026-11-06_abend/` vorläufig ab (CV-RMS 0,69 / 0,70 / 0,78 mm). Innere Doppellinie liegt lokal bis 1,2 mm im Farbfeld (Ringbreite im Bild 8,3 bis 9,1 statt 8 mm); Verbesserung später als PK-12 | Rohbilder und Leerbilder sind kalibrierunabhängig gespeichert, ein besserer Fit lässt sich offline nachziehen; `SICHER` verlangt ohnehin 4 mm Drahtabstand | sofort nachkalibrieren | ja | Nutzer, Auftrag 06.11. §8 |
| E-20 | 06.11.2026 | Nutzerentscheidung: heute Handbestätigung beibehalten, Hauptdatensatz in Teil 1 (60), Teil 2 (27), Holdout (38, anderer Tag) aufgeteilt; automatische Übernahme ohne Bestätigung entfällt | Nutzerzeit; Teilpläne behalten die Abdeckung, getrennter Tag macht Holdout unabhängiger | 125 Platzierungen am Stück, `auto_soll` mit Countdown | ja | Nutzer, `docs/m3/PK-11-datensatzplan.md` |
| E-21 | 06.11.2026 | Aufnahmen speichern Burst aus je 3 Originalbildern als PNG, Datensätze im Datenstamm außerhalb Git, Korrekturen nur append-only (`korrekturen.jsonl`), nie durch Ändern von `state.json` oder Bildern | Rohdaten bleiben für alle Verfahren und spätere Kalibrierungen nutzbar; Prüfbarkeit | Differenzbilder, Ablage in `.local/` (Werkzeug verweigert Repos) | ja | Auftrag 06.11. §7 |
| E-22 | 06.11.2026 | Nutzerangebot: Codex-Modell `gpt-6-astra` (hoher Effort) nur bis zum Kontingentreset. Manager gibt PK-05c-Nachbesserung und PCA/Hough-Vergleich an Astra. Abweichung von TDD: Astra schreibt Regressionstests selbst aus den Reproduktionen des Reviews, weil ein vorgeschalteter Testagent die Zeit gekostet hätte; danach ergänzt ein getrennter Agent Gegenfälle, Review unabhängig. Nach dem Reset nur die zwei unterbrochenen Läufe PK-05c und PK-05d mit Astra beenden, keine neuen Astra-Läufe; Astra darf außerhalb der Parallelitätsgrenzen laufen | Schwierigste offene Aufgabe (Fehlerfortpflanzung, Sicherheitswirkung, gescheiterte Reviewrunde), Modellstärke laut Nutzer, kein eigener Vergleichswert | Testagent vorab | ja | Nutzer, E-14 |
| E-23 | 06.11.2026 | Auswertung (PK-14) rechnet mit Kalibrierung der Datensatzkopie, nur per Hash gegen `dataset.json` zugelassen, Lagekorrektur `compensate` je Szene gegen `board_reference.png`. Holdout-Schutz wirkt gegen versehentliche Nutzung, gezielt manipulierte Datensatzordner (Junction) sind außerhalb des Bedrohungsmodells | Alte Kalibrierung darf nicht still auf neue Lage wirken; Datensatz ist per `verify` geprüft | pauschal unkorrigierter Vergleich, Absicherung in `DatasetView` | ja | Auftrag 06.11. Abend §1 |
| E-24 | 07.11.2026 | Verfahren B (`tipest`, PK-05d) bleibt auf `feature/pk-05d`, kein Merge, kein Hauptkandidat: 17 / 18 / 10 von 85 Feld korrekt gegen PK-05c 75 / 75 / 77, im Sweep 4 unzulässig sichere Doppelankünfte, bis 284 ms je Szene. Achsenschnitt bleibt Hauptverfahren. Negatives Experiment, nur Hand-Daten | Auftrag verlangte fairen Vergleich auf identischen Daten | weitere Optimierung von B | ja | Auftrag 06.11. §10 |
| E-25 | 07.11.2026 | Manager stuft Review-Befunde mit rein synthetischem Kern zu dokumentierten Grenzen herunter: Doppelankunft unter 8 mm gleiche Pose (`PK-05-erkennung.md`), dünne Fremdstruktur, reiner Schaft, Präsenz bei Schattenwegfall, Teilentnahme mit Lagesprung, `LEER`-Ausfall bei geschrumpfter Maske (`PK-05e-leererkennung.md`). Abschlussreview bewusst auf neue reale Fehler begrenzt | Weitere Regelrunden ohne echte Würfe bringen Überanpassung; falsche Felder bleiben im Sweep 0; Nutzer kann die Einstufung prüfen | Weitere Runden bis Codex keine Randfälle mehr findet | ja | Auftrag 06.11. Abend §4 |
| E-27 | 11.11.2026 | Nutzerfreigabe Fable 5.2 (bis 16.11.2026 im Plan, Verfügbarkeit vor Einsatz prüfen) für schwierige Analysen, Bildverarbeitung, Architektur, Entnahmeerkennung, Autodarts-Untersuchung; darf implementieren, gezielt einsetzen, günstigeres Modell wenn zuverlässig ausreichend. Keine Modellbenchmarks | Kontingent schonen, Qualität bei schweren Aufgaben | Fable pauschal | ja | Nutzer 11.11. |
| E-28 | 11.11.2026 | Nutzerregel, ersetzt Einschränkung aus E-14/E-26: Codex wieder voll für Entwicklung (Tests, Implementierung, Fehler, Refactoring, Analyse, unabhängige Reviews in frischer Session). Manager Sonnet Medium mit minimalem Kontext; normale Implementierung bevorzugt Codex, komplexe Analyse Fable 5.2; höchstens zwei parallele Implementierungen, getrennte Worktrees; bei Codex-Ausfall Claude-Subagenten | Claude-Wochenkontingent schonen | Claude als Standardimplementierer | ja | Nutzer 11.11. |
| E-30 | 11.11.2026 | Nutzerauftrag, ersetzt die Managerregel aus E-28 und E-13: Fable 5.2 ist Manager (Analyse, Architektur, Ursachenklärung, Bewertung von Reviewbefunden, Integration, Dokumentation) und arbeitet eigenständig entlang der dokumentierten Ziele; Rückfrage nur bei Hardwareaktion, neuer Produktentscheidung, fehlender Genehmigung, irreversibler Aktion oder nicht ableitbarem Konflikt. Codex bevorzugt für Implementierung, Tests, Fehlerbehebung, Analysewerkzeuge, Refactoring und Reviews; Review nie durch die implementierende Session; höchstens zwei parallele Implementierungen in getrennten Worktrees; Sonnet nur bei Bedarf. Keine Modellbenchmarks | Reguläres Claude-Kontingent zu rund 85 % verbraucht, Fable hat eigenes Kontingent; Nutzer will wenig organisatorisch eingreifen | Manager Sonnet Medium, Freigabe je Paket | ja | Nutzer 11.11. |
| E-31 | 11.11.2026 | Entnahmeerkennung nach `docs/m3/PK-16c-entnahme-entwurf.md`: Leerkriterium nach zusammenhängender Fläche, mitlaufende Leerreferenz nur bei bestätigtem `LEER`, Präsenz mit festem Nenner, Entnahme hat Vorrang vor Treffer, `referenz_veraltet` als klarer Zustand, Diagnosewerte. Leerradius zurück auf 350 mm (`4840fc6` wird zurückgenommen). Leerbild-Neuaufnahme nimmt an wie der Workerstart, nicht nach Pixelnähe zur alten Referenz | Ursache an echten Bildern reproduziert, auch bei 190 mm; Review belegt falsches `LEER` und verlorene Außentreffer bei 190 mm | 190 mm behalten; Grenze 60 nur anheben; Referenz nie erneuern | ja | PK-16c, `docs/reviews/PK-16.md` |
| E-32 | 11.11.2026 | PK-17b bis d zurückgestellt. Kein automatisierter Autodarts-Datenzugriff, solange die Zulässigkeit nicht geklärt ist; keine Umgehung von Authentifizierung, kein Abschalten von 2FA, keine privaten Zugangstoken für undokumentierte Zugriffe. Autodarts ist keine Laufzeitkomponente | PK-17a: Trefferereignisse nur über Cloud-Schnittstelle, keine lokale Wurf-API nachgewiesen, Bedenken zu den Nutzungsbedingungen; eigene Erkennung hat Vorrang | Adapter jetzt bauen | ja | Nutzer 11.11., `docs/m3/PK-17a-autodarts-machbarkeit.md` |
| E-33 | 11.11.2026 | Roter Replaytest (20 von 130 Sichten `mehrdeutig`) wird `xfail(strict=True)` mit Begründung; Regeln und Grenzen der Einzeldart-Auswertung bleiben unverändert. Verbesserung der Gabel- und Schattenmasken erst mit Würfen bestätigter Wahrheit | Analyse: Ursache sind überwiegend Gabel-, Rest- und Zweitflächenregeln, nicht die 10-mm-Breite; Lockerung beseitigt den Test nicht und macht keinen Wurf `SICHER`; alle betroffenen Würfe sind ohnehin `UNSICHER` | Breitengrenze lockern; Testgrenze anheben; Test dauerhaft rot lassen | ja | `docs/m3/PK-16e-mehrdeutige-sichten.md` |
| E-34 | 12.11.2026 | PK-16c nach zwei Reviewrunden, präzisiert E-31: Die Trefferauswertung für alles, was erscheint, bleibt wie vor PK-16c (strenge Leerabkürzung mit Summe 60, kein Schalter davor). Das gelockerte Leerkriterium (größte Fläche unter 48, Summe bis 600) gilt nur, solange kein unerklärtes Erscheinen offen ist; die Leerreferenz wird nur als Abschluss einer Entnahme erneuert; die Trefferauswertung nutzt eine eigene feste Referenz. Schalter „nichts Neues“ (K, K′) verworfen. Lagesprung bei steckenden Darts bleibt bekannte Grenze wie zuvor, Folgearbeit PK-16g | Review 1: dünner Außentreffer wurde als leer eingebrannt, Folgedarts verschluckt, schrittweises Einbrennen. Review 2: K′ verschluckt dünne Folgedarts. Messung: Menge und Verteilung der Bildänderung trennen Sprung und Dart nicht | Neues über tolerante Maske erkennen (§5); K′ mit dokumentierter Grenze (§7); Referenz bei jeder Leerbestätigung erneuern | ja | `docs/m3/PK-16c-entnahme-entwurf.md` §6, §8; `docs/reviews/PK-16.md` |
| E-35 | 12.11.2026 | Nutzerauftrag, lockert E-15 (dort waren Hooks verworfen): Projektbezogene Kontextsicherung in `.claude/settings.json`. Auto-Compact-Fenster 300000 für alle Modelle in diesem Projekt; PreCompact-Hook erstellt einen deterministischen technischen Snapshot (Git, Worktrees mit Patches, Prozesse, Agentenprotokolle, Doku-Kopien, inkrementelle Transkriptkopie) unter `.local/claude-handoffs/` und gibt der Zusammenfassung Anweisungen, was sie erhalten muss; PostCompact sichert die Zusammenfassung; SessionStart `compact` fügt Hinweise zur Wiederaufnahme ein. Exit-Code immer 0, keine Modellaufrufe, schreibt nie in `docs/` | Bei Kompaktierung gingen sonst Arbeitsstand und Fortsetzungsinformationen verloren; Hooks sind offiziell und laufen in rund 3 s | Manager schreibt vor jeder Kompaktierung per Modell eine Übergabe (mit Command-Hook nicht möglich, Rekursionsgefahr); Hook überschreibt HANDOFF automatisch (ungeprüfte Inhalte); Kompaktierung bei Fehler blockieren (Endlosschleife) | ja (`.claude/` entfernen) | `.claude/hooks/README.md` |
| E-29 | 11.11.2026 | PK-17 Autodarts-Referenzintegration: nur optional, diagnostisch, lesend; keine Änderung an Autodarts, keine Umgehung von Authentifizierung, keine Zugangsdaten in Repo/Logs. Autodarts-Treffer sind `autodarts_prediction`, nie Ground Truth; Originalausgaben beider Systeme bleiben erhalten. Nur PK-17a (Machbarkeit) verbindlich; b–d abhängig vom Ergebnis. Keine Hardwareversuche vor Bereitschaftsmeldung | Qualität der eigenen Erkennung objektiver messen, Offline-Betrieb bleibt | Autodarts als Pflicht oder automatische Buchung | ja | Nutzer 11.11. |
| E-36 | 12.11.2026 | Nutzerauftrag: Projekt-Skill `/handoff` (nur vom Nutzer auslösbar) für den Wechsel in eine neue Manager-Session mit frischem Kontext. Die alte Session aktualisiert die Doku und schreibt einen Kurzauftrag; `session_handoff.py` sichert einen Snapshot über `context_guard`, startet die neue Session mit `claude --bg` (gleiches Modell, Effort, Rechtemodus; nur für sie `worktree.bgIsolation: none`) und prüft den Start über `claude agents --json`. Die neue Session beendet eine Hintergrund-Vorgängerin per `claude stop`, erst wenn diese untätig ist und keine Hintergrundaufgaben mehr hat; interaktive Vorgänger beendet der Nutzer mit `/exit` (optionaler Starter `claude-manager.ps1` öffnet dann die neue Session). Neue Hooks: SessionStart `startup` (Nachfolgerin erkennen), SessionEnd (nur Protokoll); Compact-Hooks unverändert | Offiziell und real geprüft (CLI 2.1.322, Haiku-Testprojekt): frischer Kontext, kein zweiter arbeitender Manager, Hintergrundbefehle überleben `claude stop`, Fehlstart lässt alles stehen | Subagent oder `--resume` (kein frischer Kontext); Selbststopp der alten Session mitten im Zug; Prozess abschießen; neue Session interaktiv in neuem Fenster; `bgIsolation: none` projektweit in `settings.json` | ja (`.claude/skills/handoff` und Hook-Einträge entfernen) | `.claude/hooks/README.md` |
| E-37 | 12.11.2026 | PK-16b: Die Oberfläche erzeugt die `request_id` der Leerbild-Neuaufnahme selbst und sendet sie mit der Anfrage; der Server prüft Format und Eindeutigkeit und verwendet sie durchgehend (Bridge, Worker, WebSocket). Die Oberfläche übernimmt nie mehr eine Kennung aus WebSocket-Meldungen oder aus der HTTP-Antwort | Review Runde 5: beide MITTEL-Befunde (spätes A wird B zugeordnet; unvollständige HTTP-Antwort löscht die bekannte Kennung) entstehen daraus, dass die Oberfläche ihre Kennung erst erraten oder nachträglich erfahren muss. Vier Reviewrunden fanden jeweils neue Varianten desselben Musters | Einzelfälle weiter flicken (Ratelogik um Sperrliste erweitern, HTTP-Antwort strenger prüfen) | ja | `.local/reviews/pk16b-review-5.md`, `docs/reviews/PK-16.md` |
| E-38 | 13.11.2026 | Nutzerauftrag „Autonome Entwicklungsleitung fortsetzen“ nach den Spieltests 2 und 3: Plan aus `docs/m3/PK-16i-ursachenanalyse.md` freigegeben (PK-16h → PK-16j-a → PK-16i-1 Maskenzusammenführung → PK-16i-2 Fusion mit Spitzen als Messung → Integration; zusätzlich Kamera-Ablation und Ausfallfolgen mit festem Seed), autonome Fortsetzung ohne erneutes GO. Codex-Wochenlimit vom Nutzer zurückgesetzt: Codex `gpt-6.1-sol` ist wieder Implementierer (Low/Medium/High nach Schwierigkeit) und unabhängiger Reviewer (frisch, read-only; High bei Erkennung, Fusion, Kamera- und Zustandslogik); Opus nur Ersatz. Ressourcenregel für den Dell (16 GB), verschärft E-30: höchstens **eine** Codex-Session zugleich, Implementierung und Review nacheinander, keine volle Vision-Suite parallel. Erfolgskriterien: mindestens 9 der 14 Schwarz-Feldfehler behoben, Hand 85 mindestens 75 Felder (bisher 70), Silber höchstens 2 Feldfehler von 53, keine Verschlechterung bestätigter Treffer und der Einzelbild-Baselines, kein falsches `SICHER`, grobe Fehllagen gekennzeichnet, Entnahme-Regressionen grün, Mehrlaufzeit höchstens 10 ms je Bildsatz. Unplausible Ergebnisse werden weiter vorläufig gebucht, aber als prüfbedürftig gekennzeichnet; `SICHER`-Regeln bleiben. Nutzerwünsche heißen PK-18a (Vorwärmen), PK-18b (Korrektur-UX), PK-18c (Checkout-Vorschläge); die Doppelvergabe PK-17a–c entfällt. Sicherung der Spieltestdaten auf `Z:` einmalig freigegeben (Generation `2026-11-13_live501`), keine weiteren Netzwerktransfers. Verworfen: Claude-Agenten als Regelersatz für Codex (nur noch bei erneuter Sperre). |
| E-39 | 13.11.2026 | Nutzeranweisung, präzisiert E-38: Schöpft Codex das 5-Stunden-Limit aus, wartet der Manager auf den Reset und lässt Codex dieselbe Aufgabe fortsetzen. Kein Ausweichen auf Opus oder andere Claude-Agenten und keine Fertigstellung durch den Manager selbst; die Claude-Code-Limits werden so sparsam wie möglich genutzt. Zusätzlich: Solange Lichtring und Raumlicht aus sind, kein Kamerazugriff; kameraabhängige Aufgaben werden zurückgestellt. Verworfen: Opus als Ersatzimplementierer oder -reviewer bei Codex-Sperre (Auftrag §9). |
| E-40 | 13.11.2026 | PK-16i-1, Manager (Opus 5.5) nach drei Reviewrunden mit jeweils neuen Gegenbeispielen zur Ein-Dart-Prüfung (R1, R2, R3: zwei kollineare Darts, schmalerer zweiter Flight, in Teile zerfallener zweiter Dart → `ok` ohne Zweifel → `SICHER`): **Eine Beobachtung aus mehr als einer zusammengeführten Komponente trägt immer einen Zuordnungszweifel und kann nie zu `SICHER` beitragen.** Die Zusammenführung darf Achse und Spitze verbessern (Feldvorschlag bleibt), aber nicht die Qualität. Die Formprüfungen (Ein-Dart-Veto) bleiben zusätzlich zur Ablehnung offensichtlicher Doppelstrukturen. Begründung: Nutzervorgabe Sicherheit vor Feldquote; heuristische Formprüfungen lassen sich nicht vollständig gegen alle Dartgeometrien absichern, die strukturelle Regel schon; `SICHER` war in den Messdaten selten (Schwarz 0, Silber 3, 07.11. 0, Hand 1). Verworfen: weitere Formheuristiken (Wettlauf mit Gegenbeispielen), vollständiges Abschalten der Zusammenführung (verliert die Feldverbesserung 3/13 → 14/2). Einzelkomponenten-Beobachtungen bleiben baselinegleich. |
| E-40a | 13.11.2026 | Präzisierung E-40 (Manager): „Komponente“ meint die Komponenten der Differenzmaske **nach** der baselinegleichen quadratischen Rauschmorphologie (Maskenbereinigung), **vor** kurzer Achsschließung, Gruppierung, Spitzenanbindung und Normalisierung. Jede Beobachtung mit Pixeln aus mehr als einer solchen Komponente trägt Zuordnungszweifel. Grund: Runde 6 zählte Rohpixel vor jeder Morphologie; dadurch galten 588 von 727 Live-Kameraaufrufen und z. B. HB1 mit 63 „Quellen“ als zusammengeführt, alle vier korrekten `SICHER` gingen verloren und `SICHER` wäre faktisch abgeschafft. Die Rauschmorphologie verbindet nur Pixel im Abstand weniger Pixel (berührende Darts sind die bekannte, baselinegleiche Grenze, PK-16i-2). Verworfen: Rohpixelzählung (Anzeige immer UNSICHER, Statusinformation wertlos). |
| E-41 | 14.11.2026 | Manager, PK-16k Runde 2: Zeitversetzte Kamerasichten werden ursächlich über die Aufnahmezeit je Kamera abgesichert (Auswertung erst, wenn jede Kamera nach letzter Bewegung + `settle_s` geliefert hat). Als Grenzen vorläufig angenommen, bis Hardwaremessung am Dell: (a) bei schnellem Sichtwechsel (eine Kamera zeigt den Dart erst ~0,7 s später, ununterscheidbar von gepuffertem Altinhalt mit neuem Empfangszeitpunkt) bleibt die sichtbare Rückfallsperre `UNBEKANNT/kamera_zuordnung_unklar` (synthetisch 18/20 dichter Gruppen), lösbar per LEER/Reset/manuell; (b) bis zu +0,4 s Meldelatenz bei 0,4 s Kameraversatz (bis 0,3 s Versatz keine Zusatzlatenz). Begründung: Sicherheit vor Quote (Doppelbuchung 501 → 461 nachgewiesen), Live-Replay unverändert (244/244 identisch, Sperre nie), reale Häufigkeit nur am Board messbar. Prüfpunkt im nächsten Spieltest: Anzahl Sperren und Latenz. Verworfen: räumliche Sperre ohne Zeitbarriere (18/20 auch bei getrennten Würfen), Lockerung der Ruhebedingung (Doppelbuchung), Zusammenführung per Heuristik ohne Beleg. |
| E-42 | 14.11.2026 | Nutzerentscheidung bei Codex-Wochenlimit (frei ab 20.11.2026, 02:42): bis zum Reset pausieren; danach setzt dieselbe Codex-Session (`01a1d783-eff0-7422-9e12-7c2f2e6f1ac3`) PK-16k Runde 4 ab WIP `f542cd4` fort. Bis dahin nur Dokumentationspflege, kein Ersatz durch Claude-Agenten. Verworfen: Claude-Agenten als Ersatz (Kontingent), vorgezogener Spieltest. |
| E-43 | 20.11.2026 | Nutzerauftrag „Autonome Entwicklungsleitung fortsetzen“ (Manager Opus 5.5 Medium), hebt die Pause aus E-42 auf und lockert E-39: Codex `gpt-6.1-sol` bleibt Standard (Medium normal, High für Bildverarbeitung/Zustandslogik), höchstens eine Codex-Session zugleich; Sonnet-Subagenten (Medium/High) nach Ermessen, wenn wirtschaftlicher/geeigneter; Opus High nur begründet (Komplexität, mehrfaches Scheitern). Reihenfolge PK-16k → PK-18c → PK-18b → PK-18a → PK-16j-b → kleine UI-Texte → PK-16g; zusätzlich PK-19 Aufnahmebedarf (`docs/m3/PK-19-aufnahmebedarf.md`) und PK-19a Bestätigungsmodus. PK-18c (reine App-Logik, leicht) läuft mit Sonnet parallel zu Codex PK-16k, weil ressourcenarm (nur App-Tests) und unabhängig. Keine Hardware bis Bereitschaftsmeldung | Verworfen: PK-18c auf Codex warten (blockiert unnötig), zwei Codex-Sessions (RAM 16 GB, Nutzerregel) |
| E-44 | 20.11.2026 | Manager, PK-16k Runde 4: Die Dev-/Probe-Archive sind ruhige Dreierbursts mit 6–376 s Lücken; Würfe/Entnahmen dazwischen fehlen. Seit HOCH-2-Fix (Freigabe nur mit gemeinsamer Bewegung) sperrt die Maschine dort korrekt. Die 6 Echtdaten-Ruheverträge (HB1, Gesamt-Ruhe, sechs Zielzustände; je `feed`/`feed_timed`) bleiben mit unveränderten Assertions als `xfail(strict)` stehen; aktive Sicherheitstests auf denselben Archiven (kein falsches LEER, kein Entnahmetreffer, keine Treffer ohne gemeinsamen Bewegungsnachweis, Entnahmen LEER). Kontinuierlicher Echtdatennachweis und reale Sperrhäufigkeit werden Hardware-Prüfpunkt und Datenbedarf (PK-19 Zeile K: Daueraufnahme) | Verworfen: Archiv als lückenlosen Strom behandeln (frühere Testannahme, verdeckt HOCH 2); automatische Wiederfreigabe nach Lücke (unbelegt, Doppelbuchungsrisiko); Assertions lockern |
| E-45 | 20.11.2026 | Nutzerentscheidung Eskalationsregel Reviews: Nach Review 1 mit berechtigten Befunden gezielte Nachbesserung mit Ursachenverständnis und Regressionstests. Nach zweitem negativem Review (oder wiederholt schweren Befunden, bei kritischen Fehlern früher) keine weitere Einzelkorrektur ohne Ursachenanalyse: gleiche Grundursache? Ansatz tragfähig? Symptombehandlung durch Sonderregeln? Architektur/Zustandsmodell/Teststrategie ausreichend? Regressionen je Runde? Anforderungen/Invarianten eindeutig? Dafür darf und soll der Manager eigenständig einen unabhängigen **Opus-High-Subagenten** für Ursachen- und Designanalyse einsetzen (Grundursache, Tragfähigkeit, Alternativen, einfachste robuste Lösung, Regressionstests/Invarianten, überflüssige Sonderregeln); danach entscheidet der Manager über Implementierung (Codex/Sonnet); abschließendes unabhängiges Review bleibt Pflicht. Keine Reduktion von Runden durch ignorierte Befunde, abgeschwächte Tests, akzeptierte behebbare Sicherheitsgrenzen, verdeckende `xfail` oder unzureichend geprüfte Integration. Bei Unlösbarkeit trotz Eskalation: Blockade dokumentieren, andere Pakete fortsetzen. **PK-16k:** nach Codex-Runde 6 bei weiteren HOCH-Befunden vor weiteren Codex-Runden Opus-High-Gesamtanalyse der Ausfall-/Verzögerungslogik. Zusätzlich dauerhaft: abgebrochene Entwicklungs-/Regressionstests (z. B. nach Speicherabbruch) darf der Manager ohne Rückfrage wiederholen, unter Ressourcenregeln (seriell, dateiweise, nie parallel zu Codex/Agenten mit Browser-/App-Suite) | Verworfen: feste Rundenobergrenze (würde Befunde verdrängen); fortgesetzte Einzelkorrekturen ohne Ansatzprüfung (PK-16k: 5+ Runden, PK-18b: neue Regressionen je Runde) |
| E-46 | 20.11.2026 | Nutzerentscheidung begrenzte Testparallelität (ersetzt die strikt serielle Vorgabe aus E-43/E-45 für Tests): höchstens **zwei Testdateien gleichzeitig**; Start einer weiteren nur bei ≥ 6 GB freiem RAM, bei < 3 GB keine Neustarts (laufende zu Ende). **Immer allein:** `test_detection_safety_sweep.py` (intern bis 8 Worker), Edge-Browsertests, volle App-Suite. Parallel erlaubt: zwei Vision-Dateien; leichte App-Dateien neben Vision; Node-UI-Tests neben allem außer Browsertests. Neben laufendem Codex/Agenten höchstens eine leichte Testdatei, keine zweite schwere Reihe. Unveränderte Dateien (Quell-/Test-Hashes gegenüber letztem grünen Lauf) werden nicht wiederholt. RAM-Schutz von Claude Code bleibt aktiv; nach Speicherabbruch Wiederholung einmal allein. Umsetzung per eigenem Runner mit RAM-Prüfung, keine neue Abhängigkeit (kein pytest-xdist). Begründung: i3-10100 (4 Kerne/8 Threads), CPU-gebundene Vision-Tests → erwartet Faktor ~1,5–2; Speicherabbruch 20.11. entstand durch Vision-Reihe + Edge/App-Suite gleichzeitig | Verworfen: freie Parallelität (RAM-Abbruch reproduziert); pytest-xdist (neue Abhängigkeit, Sweep-Pool verschachtelt); strikt seriell (zu langsam) |
| E-47 | 20.11.2026 | Manager nach Opus-High-Designanalyse (E-45, `.local/reviews/pk16k-design-analyse.md`): PK-16k wechselt auf **Ansatz D**: Zeitbarriere je Kamera bleibt, die Frage „neuer Dart oder verspätete Sicht eines gebuchten Darts“ wird **geometrisch** (Zuordnungsregel E: späte Sicht / spätes Einzelwackeln / unabhängig) statt über Bewegungsnachweise entschieden. Grundursache der 6 Runden: Bewegung unterscheidet verspätete Altsicht und schnellen Wurf nicht; jede Runde pendelte zwischen Doppelbuchung und Fehlsperre. Befund: R6 sperrte im lückenlosen Echtdatenvertrag 6/121 Zustände (E-44-xfail verdeckte das). Umsetzung subtraktiv ab `03aa356` (Codex High, Runde 7); Bewegungsgruppen, Vorbewegungsregel, Ein-Kamera-Veto entfallen; E-44-xfails werden durch aktiven alten Vertrag ersetzt. Ausgang MEHRDEUTIG vorerst sichtbare Sperre (P1); nicht haftender Hinweis mit Schattendart (P2) ist **Produktentscheidung des Nutzers**. Bekannter Rückschritt: rein komplementäre dichte Gruppen mit synthetischer Vorbewegung (81 Testfälle) jetzt mehrdeutig statt zwei Treffer | Verworfen: weitere Bewegungs-Sonderregeln (R4–R6-Muster); Neuaufbau ab `88618a8` (verliert reviewte Infrastruktur); Kriterium „neue Pixel nur im Korridor“ (machte 2–3-mm-Folgedarts mehrdeutig) |
| E-48 | 20.11.2026 | Nutzerentscheidung PK-16k Ausgang MEHRDEUTIG: **vorerst P1** (sichtbare Sperre `kamera_zuordnung_unklar` bis LEER/Reset/manuell). Entscheidung P1/P2/P2+ nach dem nächsten Spieltest am Board. Pflicht im Spieltest: **jede Sperre/Mehrdeutigkeit zählen und belegen** (Zeitpunkt, Spiel/Durchgang, Dart-Nr., Ursache laut Worker, ob tatsächlich ein weiterer Dart steckte, Aufnahme-Referenz) → Häufigkeit je 100 Darts und je dichter Gruppe. P2 = nicht haftender Hinweis mit Schattendart; P2+ = P2 mit Bestätigungspflicht vor Spielerwechsel | Verworfen: P2 sofort (Häufigkeit unbekannt, zusätzliche Zustandslogik ohne Bedarfsnachweis) |
| E-49 | 20.11.2026 | Nutzerentscheidung Daueraufnahme (PK-19 Zeile K): **Variante A, ereignisgesteuerte Aufnahme mit RAM-Ringpuffer** (neues Offline-Paket **PK-19b**, nach PK-16k/PK-18b). Alle 3 Kameras laufen durch; die letzten Sekunden liegen unkomprimiert im RAM (Größenordnung: 1280×720×3 B ≈ 2,8 MB/Bild, 3 Kameras × 10 Bilder/s × ~3 s ≈ 250 MB). Bei Bewegung wird ein Segment mit Vorlauf (Ruhe ≥ ~2 s), Ereignis und Nachlauf (Ruhe bis Meldung, Entnahme vollständig) im Format v1 (verlustfreies PNG, Aufnahmezeit je Bild) gespeichert; PNG-Kodierung asynchron aus der RAM-Warteschlange, damit die Aufnahme nicht stockt. Schnitte nur in Ruhephasen, jede Lücke ausdrücklich als Lücke im Format markiert (Lehre aus E-44). Speicherschutz: RAM-Obergrenze für Puffer und Warteschlange, bei Überlauf Segment als unvollständig markieren statt Bilder still zu verwerfen. Entwicklung und Tests nur mit simulierten Bildquellen; echter Einsatz erst am Aufnahmetermin nach Bereitschaftsmeldung | Verworfen: durchgehende PNG-Aufnahme (~1,5 GB/min, Plattendurchsatz/Platz); nachträgliches Kürzen (B: braucht vollen Platz, Löschen von Originalen nur mit Freigabe); verlustbehaftetes Video (verfälscht Rauschen/Zeitstempel) |
| E-50 | 20.11.2026 | Manager, PK-19a Bestätigungsmodus (technische Festlegungen): Bestätigungen als **append-only Tabelle `annotations` in derselben SQLite-DB (Schema v2)**, atomare Migration nur aus exakt geprüftem v1, Backup-Prüfung erweitert; Verdikte (richtig/korrigiert/unklar/offen/entfernt) werden aus Spielereignissen + Annotationen **abgeleitet**, eine spätere Korrektur macht „richtig“ ungültig (Veraltung über `event_seq`), „unklar“ bleibt; Export je Spiel `<Datenstamm>/confirmations/<match_id>.json` (Schema `localdarts.pk19a-confirmation/1`), atomar, aus DB neu erzeugbar; Capture-Verknüpfung nur bei eingeschaltetem Modus; Bedienung als einklappbarer Bereich „Testmodus / Bestätigung“ neben Diagnose, Schalter im Spiel (vor dem ersten Wurf einschalten). E-48-Mehrdeutigkeiten aus vorhandenen `BOARD_OBSERVED`-Ereignissen. Replay-Adapter (`pk16j_replay.py --confirmations`) erst nach PK-16k-Merge | Verworfen: eigene Datei statt DB (keine gemeinsame Absturzsicherheit/Backup); statisches Panel (sprengte TV-Layout 783 > 720 px); Änderung von `pk16j_replay.py` jetzt (Konflikt mit PK-16k) |
| E-51 | 20.11.2026 | Manager, PK-19a nach Review 2: Aufnahmebeleg für Worker-Mehrdeutigkeiten (E-48 „Capture-/Aufnahmereferenz“) wird **nicht** in PK-19a erzwungen, weil dafür `vision/live.py` geändert werden muss, das PK-16k parallel umbaut. Neues Paket **PK-19c** (Worker liefert für `kamera_zuordnung_unklar`/MEHRDEUTIG eine Board-Capture-Referenz bzw. Ereignisaufnahme über PK-19b) direkt nach dem PK-16k-Merge; **Pflicht vor dem nächsten Spieltest**. PK-19a exportiert bis dahin ehrlich `capture: null` + Grund. Zweite negative PK-19a-Review → E-45: Ursachenanalyse + Opus-High-Nachbesserung für die übrigen Befunde | Verworfen: Worker jetzt im PK-19a-Branch ändern (Konflikt mit PK-16k R8); PK-19a bis nach PK-16k zurückhalten (blockiert unabhängige, fertige Teile) |
| E-52 | 20.11.2026 | Manager, PK-16k nach Runde 8 (`470a64e`): (a) Die zusätzlichen P1-Sperren durch N2 bei dichter Verdeckung (Simulation 2/20 → 18/20; K nur in zwei Kameras gebucht, dritte verdeckt) werden **akzeptiert** – Grundsatz „im Zweifel sperren statt doppelt buchen“ (E-41/E-47), Sperre ist sichtbar und schnell korrigierbar; reale Häufigkeit wird im Spieltest nach E-48 gezählt und fließt in die P1/P2-Entscheidung des Nutzers ein. (b) **N4** (seitliches Anwachsen eines gebuchten Darts in ≥ 2 Kameras ohne Flächenverlust → Doppelbuchung) bleibt als **bekanntes, aktiv getestetes Restrisiko** (`test_n4_active_limit_two_camera_growth_currently_books_twice`), nicht Regression gegenüber Hauptlinie; ein breites Veto hätte 12/16 nahe Folgedarts gesperrt. Hardware-Prüfpunkt PK-19 K (Belichtungs-/Weißabgleichsdrift, ggf. feste Belichtung); Entscheidung über weitere Maßnahmen nach Messung. Nutzer wird informiert, Veto möglich | Verworfen: N2-Ausnahmeveto für dichte Verdeckung (öffnet Lücke der Klasse Review 4 erneut); breites N4-Veto (75 % Fehlsperren naher Folgedarts) |
| E-53 | 20.11.2026 | Manager, PK-19a Runde 3 (Opus-High-Ursachenanalyse nach E-45): Invarianten **I-A** (UI-Nachladen wird nie verworfen, sondern geschuldet; nach Ruhe zeigt der Bereich den aktuellen Serverstand), **I-Z** (jede Zahl belegt oder ausdrücklich „unbekannt“ mit Spanne/Grund; Quote je 100 **tatsächliche** Darts als Spanne min/max, höchstens 3 je Durchgang, Vergleichsquote je gebuchtem Dart; `dense_group` false nur bei Antwort „nein“ und bekannten Lagen, gemessen am Endstand), **I-S** (nur kanonisch „1“/„2“ wird geöffnet, gesichert, geprüft; Prüfung über nur lesende Verbindung vor jeder Änderung, auch kein WAL-Checkpoint bei Ablehnung). Exportschema `localdarts.pk19a-confirmation/3` | Verworfen: nachsichtiges `int()`; Nenner nur gebuchte Darts; false ohne Antwort; Modusfilter beim Nachladen; Entprellung (Aushungern) |
| E-54 | 20.11.2026 | Manager, PK-19a Runde 4 (`a47229b`): Basis der Dichte-Gruppen-Zählung = **Endstand ohne entfernte Darts** (Zähler und Nenner gleich, entfernte Darts bleiben sichtbar markiert); UI-Aktualisierung über **Dokumentversion** (Schema + letzte Event-Seq + letzte Annotations-Seq; Kopf `X-LocalDarts-Confirmation-Version`, `GET …/confirmation/version`), abgefragt bei Neuzeichnen und sekündlich nur bei offenem Bereich bzw. eingeschaltetem Modus; Rendern per Abgleich statt Ersetzen, Schaltflächen während Schreibvorgang nicht gesperrt. Exportschema `/4` | Verworfen: Basis zum Zeitpunkt des Falls; entfernte Darts als „unbekannt“; WebSocket-/MatchView-Erweiterung (Spielansicht soll unverändert bleiben) |
| E-55 | 21.11.2026 | Nutzerauftrag 21.11. („GO – Entwicklungsplan freigegeben“): Manager Opus 5.5 Medium arbeitet bis zur Live-Testbereitschaft **ohne weitere Rückfragen** (Implementierung, Reviews, Tests, lokale Commits, Integration freigegebener Pakete in `feature/mvp-auto-x01`, Prioritäten). **Bis zu zwei Codex-Sessions gleichzeitig** (je eigener Worktree, keine gemeinsamen Dateien/Schnittstellen ohne Vertrag, nie Implementierung und Review desselben Pakets gleichzeitig, keine großen Testläufe parallel zu zwei Sessions, bei Speicherdruck auf eine reduzieren). Heute keine Sonnet-Subagenten; Opus High nur für Ursachen-/Architekturanalyse (außergewöhnliche Komplexität oder nach zwei erfolglosen Nachbesserungen). PK-19b Offline-Umsetzung genehmigt, sofern Pflichtpakete nicht verzögert werden. Grenzen unverändert: keine Hardware/Kamera/Aufnahme ohne Bereitschaftsmeldung, kein Push, kein Merge nach `main`, keine Änderung von Originalcaptures/Ground Truth | Lockert E-43 (eine Codex-Session) für diese Phase |
| E-56 | 21.11.2026 | Manager im Rahmen der Nutzerleitplanken 21.11. §3, PK-16k Runde 9: **Regel B (Bandkonsistenz, Designanalyse G2/G6)** ersetzt VERVOLLSTÄNDIGUNG/ANWACHSEN. **P-B1:** `assignment_band_px = 3`, **`assignment_band_solo_px = 6` als Vorgabe** (Sicherheit vor Erkennungsquote: Generator Doppelbuchungen 120 → 64 statt 80, Fehlsperren 104 → 80 statt 24; Sperre ist sichtbar und korrigierbar, Doppelbuchung nicht); zusätzlich wird ein gebuchter neuer Dart, der nur eine Sicht hat oder dessen Sicht nahe (≤ `assignment_band_review_px`, Vorgabe 6) am Band eines gebuchten Darts liegt, **nie `SICHER`**, sondern prüfbedürftig mit Grund. Alle Werte konfigurierbar, `solo=None` stellt band3 her. **P-B2:** Folgedart in der Achsverlängerung, nur eine Kamera → Sperre `kamera_zuordnung_unklar` (P1, E-48), manuelle Nachtragung bleibt möglich. Akzeptierte Grenze: einseitige Erscheinungsänderung eines ruhenden Darts in ≥ 2 Kameras kann doppelt buchen (Zwilling zu parallelem Folgedart, ohne 3D nicht unterscheidbar); Messung g_max am Board (PK-19 Zeile K). **Abbruchregel:** Review 6 NACHBESSERN mit HOCH → höchstens eine gezielte Runde 10; danach ohne FREIGABE wird PK-16k für den Live-Test zurückgestellt (integrierter Stand ohne PK-16k, Einschränkungen dokumentiert) | Verworfen: weitere vorgangsbezogene Einzelregeln (R7/R8 konvergierten nicht); band3 ohne Einzelsicht-Band (mehr stille Doppelbuchungen); 3D-Pose jetzt (Architekturänderung, nach dem Spieltest) |
| E-57 | 21.11.2026 | Nutzer 21.11. ~14:55 (Ziel: Live-Test-Beginn 20:00, spätestens 20:30): **Claude-Subagenten (Opus 5.5) zugelassen** – einer implementiert PK-19c sofort (statt nach dem Codex-Reset 18:01), und bei Codex-Nutzungslimit darf ein frischer Subagent ein Review übernehmen (stets andere Session als die Implementierung). Umgesetzt: PK-19c-Implementierung (Opus-Subagent, Worktree `pk19c` = PK-19a R7 + PK-16k R9, `a2dfa83`, da die Sperre `kamera_zuordnung_unklar` nur in PK-16k existiert); PK-19a Nachprüfung 7 durch frischen Opus-Subagenten (Codex-Session unterbrochen); PK-16k Review 6 bleibt bei Codex (Fortsetzung 18:03); PK-19c-Review danach Codex. Replay-Adapter zurückgestellt (für den Test nicht nötig). Ersetzt für heute E-30/„Codex-Limit abwarten“ | Verworfen: bis 18:01 warten (Testbeginn erst spät abends/morgen); PK-19c ohne PK-16k-Basis (Sperre existiert dort nicht) |
| E-58 | 21.11.2026 | Manager, PK-19a integriert (`bbd53ec`, Review 7 FREIGABE durch Opus-Subagent nach E-57, Bericht `.local/reviews/pk19a-review-7.md`): **Invariante I-B** – Bestätigungs-Lesepfade belegen serverseitig höchstens 2 Threads (nicht blockierender Semaphor), warten auf den Store-Lock höchstens 1 s und antworten sonst 503 `busy`; Spielkommandos warten nie auf sie. Akzeptierte NIEDRIG-Grenzen (Folgearbeit, nicht testrelevant): (1) der Datei-Export nutzt denselben Lesepfad und gibt nach 1 s Lock-Wartezeit auf (Datei als veraltet markiert, nächster Anlass schreibt nach; Spielstand/DB unberührt); (2) ein ereignisgetriebenes Lesen, das `busy` erhält, fällt auf den periodischen Takt zurück (Probe: 2,2 s bzw. 6,3 s nach 1–2 busy; bei realistischer Mehrtab-Last 0 busy, ≤ 0,7 s) | Verworfen: weitere Runde vor dem Live-Test (beide Fälle nur unter künstlicher Gleichzeitigkeit, keine Auswirkung auf Spielstand) |
| E-59 | 21.11.2026 | Manager nach PK-16k Review 6 (Opus-Subagent, NACHBESSERN, `.local/reviews/pk16k-review-6.md`): HOCH 1 = Vervollständigung eines nur in einer Kamera/unsicherer Spitze gebuchten Darts bucht doppelt (Regression ggü. R8). Nach Abbruchregel E-56 **genau eine Runde 10** (Opus-Subagent im Rahmen von E-57, da Codex bis 18:01 gesperrt): Band bei Einzelsicht/unsicherer Spitze nicht an `t` verankern (beidseitig in L_max), Fehler in der Bandprüfung → Sperre. **MITTEL 1 (Bildrand, symmetrische Verbreiterung, R8 68/68 → R9 20/68) wird als dokumentierte Grenze akzeptiert**, keine Regression. **Stichtag:** Ist R10 bis ca. 18:45 nicht unabhängig freigegeben, läuft der Live-Test ohne PK-16k und ohne PK-19c (Stand `feature/mvp-auto-x01` mit PK-19a); PK-16k bleibt Folgearbeit (3D-Pose/Neuansatz prüfen) | Verworfen: weitere Runden nach R10 (E-56); Bildrandfall jetzt mitbehandeln (neue Sonderregel, Risiko für Termin) |
| E-60 | 21.11.2026 | Manager: PK-16k R10 (`a8ae6d4`, Review 7 FREIGABE durch frischen Opus-Subagenten, `.local/reviews/pk16k-review-7.md`) und PK-19c (`e52009a`, Review 2 FREIGABE) in `feature/mvp-auto-x01` integriert (`1033cb8`, `303e99d`); Stichtag E-59 eingehalten. Akzeptierte Grenzen für den Live-Test: einseitiges Wachstum eines ruhenden Darts (64/312 Generatorfälle, E-56), Bildrand symmetrisch (8/68), P-B2-Zwilling sperrt (manuell nachtragen), Hinweis Mischbuchung `_mixed_dart` (Härtung `tip_uncertain` als Folgearbeit). Folgearbeit nach dem Test: PK-19b, Replay-Adapter, PK-16k-Härtung/3D-Pose nach Messung g_max | Verworfen: Live-Test ohne PK-16k (bekannte Doppelbuchungen bei Verdeckung im Altstand wären ungeschützt) |
| E-61 | 21.11.2026 | Nutzer nach Live-Test 1 (Bericht `.local/livetest-2026-11-21/bericht-und-plan.html`, Ergebnis `docs/m3/PK-19-livetest-1-ergebnis.md`): **Betriebssicherheit und Ground-Truth-Erfassung vor Erkennungsverbesserung.** (1) Sperrkonzept genehmigt unter Bedingungen: automatisch entsperren nur bei zuverlässig verifiziertem Boardzustand (Frische, Kameraidentität, zeitliche Stabilität, erforderliche Sichten); unverändertes Bild beweist kein Leer; Dart/Hand/Verdeckung nie als Leerbild; gleichmäßige Helligkeits-/Farbänderung tolerieren oder sauber neu einregeln, ohne echte Änderungen zu übersehen; keine automatische Übernahme einer möglicherweise falschen Referenz; keine stillen Spielstandänderungen, keine Doppelbuchung; sonst kontrolliert gesperrt mit verständlicher Wiederherstellung. Vor Implementierung: Ursachenanalyse (insb. Sperre 19:06), Zustandsübergänge (leer / bekannter Spielzustand / unbekannt), Gegenbeispiele, Akzeptanzkriterien. (2) Phase 1 (1.1 Git aus Kamerastart, 1.2 PK-18a, 1.3 Sperrkonzept, 1.4 PK-18e) höchste Priorität, je unabhängig geprüft. **PK-18a:** Kameras laufen nur während einer ausdrücklich gestarteten Live-Sitzung dauerhaft und überstehen Spielwechsel; normaler Serverstart/Offline-Test löst nie Kamerazugriff aus; geordnetes Beenden gibt Kameras zuverlässig frei; Fehler, Abbruch, Prozessausfall abdecken. Phase 2 genehmigt, darf Phase 1 nicht verzögern. Dell: höchstens **eine** Codex-Session zugleich, ressourcenintensive Tests seriell. (3) Git-Abfrage vollständig aus dem Kamerastart, Startzeit/Prozessende per Regressionstest. B5 = sicherheitsrelevant: Referenz nur bei nachgewiesenen Bedingungen, Ablehnung mit Begründung, keine Folgephantome. Phase 3.1 Fehleranalyse früh, nur Analyse (Einzelkamera-Spitzen vs. Fusion, Kalibrier- vs. Segmentierungsversatz, SICHER-Einstufung, Streuung allein kein Beleg); Erkennungsänderungen erst nach Ursache, Vergleichsmessung, unabhängiger Freigabe. Replay-Adapter möglichst vor Live-Test 2. PK-19b zurückgestellt. (4) Sicherung Z: abschließen und dokumentieren (Vollständigkeit, Integrität), vor ressourcenintensiver Arbeit; Ground-Truth-Prüfung (105 bestätigt, Zuordnung, Export aus gesicherter DB, Trennung Prüfmenge); keine Rohdaten/GT ändern; keine weitere Netzwerksicherung ohne Freigabe. (5) Live-Test 2 ohne Termin; vorher Bereitschaftsmeldung (Commits, Reviews/Tests, Sicherheitsnachweise, Restrisiken, Ablauf, eingefrorene Prüfmenge). (6) Manager Opus Medium; Codex Sol Implementierung/Review, High für Zustands-/Sicherheitslogik; nach 2 erfolglosen Nachbesserungen Design-Analyse (Opus High erlaubt); keine Sonnet-Subagenten. Freigabe: Offline-Arbeiten nach Abschluss der Sicherung eigenständig planen, delegieren, prüfen, integrieren bis zur Offline-Bereitschaft für Live-Test 2; Hardware vorbehalten. |

## E-62 (21.11.2026): Inkrementelle Sicherung freigegeben; bis zu zwei Codex-Sessions bei echtem Mehrwert
- Nutzer: „Das Okay für die Sicherungen gebe ich dir hiermit. Wenn sinnvoll darfst du auch wieder 2 codex sessions gleichzeitig
  nutzen. Mach das aber nur wenn es wirklich einen mehrwert bietet und nicht nur weil du es jetzt darfst.“
- Umsetzung des Vorschlags „inkrementelle Generationen“ (nur neue unveränderliche Captures/Datensätze kopieren, DB-Schnappschuss
  stets vollständig, Manifest mit SHA256 und Verweis auf Vorgängergeneration, Prüfbefehl für Wiederherstellbarkeit über die
  Kette, gelegentliche Vollgeneration) ist freigegeben; Priorität nach Phase 1. Der Manager kündigt jeden tatsächlichen
  Netzwerktransfer vorher an.
- Zweite Codex-Session nur, wenn sie den kritischen Pfad verkürzt und keine Datei-/Ressourcenkonflikte entstehen
  (z. B. read-only Analyse parallel zu einer Implementierung). Ressourcenintensive Tests bleiben seriell (E-46, E-61).
- Erste Nutzung: Designanalyse PK-18f/e/a (read-only) parallel zu PK-18g, weil sie Voraussetzung für die Pakete 1.2–1.4 ist
  und keine Dateien von PK-18g berührt.

## E-63 (21.11.2026, Manager im Rahmen E-61): PK-18e-Rückfallebene – Leer-Referenz nur mit Nutzerbestätigung plus Objektveto
- Grundlage: PK-18e-Vorqualifizierung (`.local/reviews/pk18e-quali-1.md`, `.local/pk18e-quali/BERICHT.txt`; 672 reale
  Bildsätze, 2 016 Kamerazeilen, 248 synthetische Gegenfälle, Quellen SHA256-unverändert). Kalibrieranker: **0 Fehlannahmen**
  (alle 105 bestätigten Dartzustände, Hand, Double/MISS abgelehnt), aber **96/282 saubere Leerbilder fälschlich abgelehnt**
  (größte Restfläche stets 230–350 mm: Zahlenring-/Außenkonturen, Transformationsrand, Parallaxe). Sitzungsanker: 0 reale
  Fehlannahmen, aber 26/248 synthetische dünne/farbgleiche/Randstrukturen übersehen; auch strengere Schwellen lösen das nicht.
  Kein automatischer Freigabeschwellensatz qualifiziert.
- Entscheidung (vorab in der Manager-Bewertung von PK-18f Teil 2 als Rückfall festgelegt): **Keine automatische
  Referenzübernahme.** Neue Leer-Referenz (Sitzungsstart, Neuaufnahme, nach Sperre) nur nach ausdrücklicher Nutzerbestätigung
  „Board ist leer“ mit Anzeige der drei frischen Bilder. Zusätzlich automatisches **Objektveto** (Kalibrieranker im
  qualifizierten Bereich, Hand/Dart/Verdeckung): Veto verhindert die Übernahme und nennt Kamera/Grund; kein pauschales
  Überstimmen per Klick. Frische, Identität, Ruhe und Bindung weiterhin automatisch geprüft.
- Automatische LEER-Erkennung nach regulärer Entnahme gegen die **bestätigte** Sitzungsreferenz bleibt (heutiges Verhalten);
  ob deren automatische Erneuerung bleibt, wird in PK-18e mit Messung entschieden (Vergleich gegen bestätigten Anker statt
  Kette, Veto zusätzlich).
- Verworfen: großzügige Kalibrierschwellen (würden alle 105 Dartfälle annehmen); Ausblenden von Außen-/Randbereichen ohne
  Abdeckungsnachweis; reiner Sitzungsvergleich als alleinige Freigabe.
- Folge für Bedienung: Bei Sitzungsstart und nach einer Sperre ein Bestätigungsklick (mit Bildern). Nutzer informiert; Einspruch
  möglich.

## E-64 (22.11.2026, Manager im Rahmen E-61/E-45): Boardnachweis trägt Herkunft statt imperativem Widerruf
- Anlass: PK-18a Review 3 und 4 fanden wiederholt dieselbe Restklasse – ein alter Boardnachweis (`armed`/`may_resume`) blieb
  nach Generations-/Markengrenzen spielwirksam, weil der Widerruf an jeder Grenze ausgelöst werden muss (vergessene Grenze =
  fail-open). Zweite Opus-High-Analyse: `.local/pk18a/design2/ANALYSE.md` (Proben: Herkunfts-Variante schließt alle Fälle auch
  bei abgeschaltetem Widerruf).
- Entscheidung: Jeder Nachweis (LEER-Freigabe, EVT-10-Rückkehrberechtigung) speichert einen **opaken Nachweiskontext**
  (Boot, Lauf, Herkunftslinie, Automatik-Aktivierung), den die Bridge bildet; die Spiel-Engine vergleicht ihn nur auf
  Gleichheit (`Match._refusal`, neuer Ablehnungsgrund `stale_evidence`), kennt aber keine Vision-Begriffe. Neue Linie bei jeder
  Marke außer eng begrenzter Vererbung (gleicher Lauf/Spiel, ohne Bereitschaftsverlust, Automatik aktiv, keine Recapture/
  ausstehende Entwertung). Compare-and-Set bei Revisionsübernahme. Widerruf bleibt für Anzeige/Persistenz, trägt die Sicherheit
  nicht mehr. Additive, optionale Event-Felder; Altlogs replayen unverändert, altes `armed` passt nie zu Live-Kontext.
- Bewusste fail-closed-Folgen (keine neue Produktentscheidung, Richtung E-61 „im Zweifel gesperrt“): Korrektur/Entfernen/
  Moduswechsel während Erkennungsausfall verlangt danach frisches LEER; nach Leerbild-Neuaufnahme keine automatischen Darts im
  geschützten Durchgang bis „Weiter“; Fortsetzen nach Speicherfehler sendet neue Marke.
- Verworfen: weitere Widerrufspunkte (zweimal gescheitert); Prüfung nur in der Bridge (zwei Wahrheitsquellen).
- Offen für PK-18f: I1 – erstes LEER nach Worker-Absturz schließt den Durchgang über alten Belegungsnachweis (widerspricht
  PK-18f §4A „Wiederherstellungs-LEER schließt keinen Durchgang“).

## E-65 (22.11.2026, Nutzer): Einmalige Ausnahme – Nachprüfung 5 PK-18a durch Opus
- Anlass: Codex-Wochenlimit bis 27.11.2026 12:21; Nachprüfung 5 von PK-18a (`f97e151`) ohne Ergebnis abgebrochen.
- Nutzerentscheidung: „Ich erlaube eine einmalige Ausnahme: führe die Review jetzt einmalig mit Opus durch und halte die
  Ergebnisse fest. Nach dieser Prüfung erstellst du einen vollständigen Bericht und wartest dann auf weitere Instruktionen von mir.“
- Folge: frische Opus-High-Session als unabhängiger Reviewer (nur lesen/testen), Auftrag wie `.local/reviews/pk18a-review-prompt-5.md`.
  Keine weitere Implementierung, keine Integration ohne neue Anweisung. E-30/Codex-Limit-Regel gilt danach unverändert weiter.

## E-66 (22.11.2026, Nutzer): Bereinigung, Vereinfachung und Fertigstellung – Entwicklungsfreigabe
- Grundlage: unabhängige Gesamtanalyse vom 22.11.2026 (Kernbefund: Erkennung im Live-Test 1 bei 101/105, Hauptproblem ist
  Komplexität aus verteilter Buchungsfreigabe, Prozessaufwand und vermischten Entwicklungswerkzeugen). Plan: `docs/PLAN.md`.
- Ziel: einfache, zuverlässige, wartbare Software mit allen Funktionen aus Pflichtenheft und Produktarchitektur.
- Manager arbeitet eigenständig, entscheidet technisch selbst und dokumentiert; keine Genehmigung je Paket.
- **PK-18a geparkt** (Branch und Tag `sicherung-2026-11-22-pk18a-r5` bleiben). Architektur unabhängig prüfen; einfachste
  nachweisbar zuverlässige Lösung, keine unnötigen Komplettumbauten.
- Kameras starten mit der Software und bleiben über Spielwechsel bereit; Erkennung/Buchung davon getrennt, nur bei gültigem
  Spiel- und Boardzustand. Offline-Tests ohne Hardware; Ressourcen des Dell beachten.
- **Prüfaufwand nach Risiko (ersetzt die Pauschalregel aus E-30):** unabhängiges Review für Erkennung, Kameraverwaltung,
  Spielzustand/Buchung und Datenintegrität; leichtere Prüfung (Tests + Manager-Diff) für UI, Werkzeuge, Doku, verhaltensneutrale
  Bereinigung. Testanforderungen nie zur Freigabe abschwächen. Bei wiederholtem Scheitern Ansatz grundsätzlich prüfen (E-45 bleibt).
- Git-Bereinigung freigegeben nach Prüfung: integrierte Branches/Worktrees, temporäre Artefakte. Verboten: erzwungene Löschungen,
  Änderungen an Sicherungstags, Löschen von Rohaufnahmen, bestätigter Ground Truth, benötigter Kalibrierung; kein Push, kein
  Merge nach `main`, keine Netzwerktransfers. Echte Kameratests nur nach Bereitschaftsmeldung.
- Codex für Implementierung und Reviews, sobald das Limit es erlaubt (frei ab 27.11.2026 12:21); bis dahin Analyse, Doku und
  risikoarme Verbesserungen durch den Manager.

## E-67 (22.11.2026, Manager): Produktive Kalibrierung im Datenstamm
- Kopie `.local/kalibrierung/2026-11-06_abend` → `%USERPROFILE%\LocalDartsData\calibration\2026-11-06_abend` (40 Dateien,
  SHA256 identisch, Liste `…\calibration\2026-11-06_abend.sha256`). `Start-Live501.ps1`/`Backup-Live501.ps1` nutzen sie als Vorgabe.
- Original in `.local` bleibt vorerst unverändert (Testdaten `LOCALDARTS_TEST_DATA=<Repo>\.local` verweisen darauf).
- Grund: produktive Daten gehören nicht in den Scratch-Bereich (Projektregel), Risiko beim Aufräumen. Verworfen: Verschieben
  ohne Kopie (bricht Echtdatentests), Kalibrierung ins Repo (Maschinenkonfiguration gehört nicht nach Git).

## E-68 (22.11.2026, Manager im Rahmen E-66): Dauerhafter Kamerabetrieb ohne Sitzungsmodell und ohne Bridge-Neubau
- Befund (Code `feature/mvp-auto-x01`): Der Server startet den Worker bereits beim Start im Live-Modus (`lifespan` →
  `bridge.start()`), ohne `--live` nie (Offline-Tests ohne Hardware). Kameras werden nur neu geöffnet, weil
  `LiveBridge.attach()` bei Spielwechsel den Lauf beendet (`_retire`) und „Test beenden“ `bridge.stop()` aufruft. Der Worker
  hat mit `_machine = None` → `_arm()` bereits einen vollständigen Anlaufpfad ohne Kamerazugriff.
- Entscheidung: **P1.1** – Spielwechsel = neue Marke + `rearm` im Worker (Automat und alle sitzungsbezogenen Worker-Felder
  wie bei Prozessstart, Bildquelle bleibt offen); „Test beenden“/`detach` = `standby` (Kameras bleiben offen, keine
  Auswertung, geringe CPU-Last); Server-Ende gibt Kameras wie bisher frei. Nachweis der Gleichwertigkeit: Differenztest
  „rearm im laufenden Worker“ ≙ „frischer Worker“ auf derselben Bildfolge; bestehende Bindungsprüfung der Bridge
  verwirft Altmeldungen. Gegenproben aus PK-18a (A→B→A, Stop/Start, Meldungen unterwegs, Ausfall) als Abnahmetests übernehmen,
  soweit sie auf das neue Verhalten passen.
- Verworfen: (a) PK-18a-Sitzungsmodell mit Nachweisherkunft (E-64): +3 948 Zeilen, fünf negative Reviews derselben
  Fehlerklasse, Ursache sind neue nebenläufige Zustände; bleibt geparkt auf `feature/pk18a-live-sitzung`. (b) Neubau der
  Bridge als Ein-Thread-Ereignisschleife: würde die Fehlerklasse strukturell ausschließen, ist aber für P1.1 nicht nötig,
  weil der integrierte, mehrfach geprüfte Sperrablauf unverändert bleibt; wieder prüfen, falls P1.x erneut Nebenläufigkeits-
  befunde liefert.
- E-61 „normaler Serverstart löst nie Kamerazugriff aus“ ist durch E-66 ersetzt: Start der Software im Live-Modus
  aktiviert die Kameras; Offline-/Teststart weiterhin ohne Kamerazugriff.

## E-69 (22.11.2026, Manager im Rahmen E-66): PK-18e/18f vereinfacht auf P1.2/P1.3/P1.4
- Befund: Der PK-18e-Auftrag (`.local/prompts/pk18e-impl-1.md`) setzt das geparkte PK-18a-Sitzungsmodell voraus und bündelt
  Prüfer, Bilderanzeige, Nachweisidentität und Veto in einem Schritt. I1 auf der Hauptlinie bestätigt (Worker-Test rot,
  `docs/pakete/P1.4-i1-neustart-leer.md`): Neustart mit steckendem Dart → LEER → Durchgang wird als Entnahme geschlossen.
- Entscheidung: (1) **P1.4** zuerst: vorhandenen Durchgangsschutz `_reference_visit_guards` bei jedem Binden eines Laufs an
  einen Durchgang mit aktiven Darts setzen. (2) **P1.2a**: Referenz nach `_arm` unbestätigt, Bestätigung über den
  vorhandenen, geprüften Ablauf „Leerbild neu aufnehmen“ plus Einregelzeit; Erstbindungsausnahme entfällt. (3) **P1.2b**
  Objektveto getrennt, messbasiert. (4) **P1.3** nach P1.2 neu bewerten.
- Abweichung von E-63: Die drei frischen Bilder werden zunächst **nicht** in der App angezeigt; der Nutzer bestätigt am Board.
  Grund: Bildübertragung Worker→App ist neue Schnittstelle und für die Sicherheit nicht tragend (Bestätigung + automatische
  Frische/Ruhe/Identität). Einfach nachrüstbar mit F3.5 (Kameradiagnose), die ohnehin Bilder braucht.
- Verworfen: PK-18e-Auftrag unverändert (Abhängigkeit PK-18a, Größe); automatische Referenzübernahme (E-63, nicht qualifiziert).

## E-70 (23.11.2026, Manager im Rahmen E-66): Statistik-Definitionen (F3.3)
- 3-Dart-Average = 3 × Punkte / Darts; Bust-Darts zählen mit 0 Punkten; Punkte vor Double-In 0; nach Checkout/Bust entwertete
  Darts zählen nicht. First 9 = erste drei Visits je Spieler und Leg. 100+/140+ kumulativ, 180 genau. Checkout-Quote =
  gewonnene Legs / Visits mit Rest ≤ 170, die laut `checkout_hint` mit drei Darts lösbar sind. Einfach änderbar in
  `app/src/localdarts/game/stats.py` (`stats_version`). Verworfen: Doppelversuche je Dart (SOLL STAT-006, braucht Zielerkennung).

## E-71 (23.11.2026, Manager im Rahmen E-66): B2.2 Rest – Replay-Werkzeuge bleiben getrennt
- Geprüft: `pk16j_replay.py` (Standbild-Replay + `compare`, Basis der Replay-Referenz B0.4), `pk16k_feed_replay.py`
  (Feed-Replay, nutzt `pk16j_replay`), `pk16_live_auswertung.py` (lesendes Audit von Captures/Journalen/SQLite für
  Live-Tests), dazu `bench_png.py`, `fake_record.py` (von `tests/ctrl_c_probe.py` genutzt), `pk11_make_plans.py` (von
  `test_dataset_pk11d.py` genutzt). Alle haben einen eigenen, dokumentierten Zweck und eigene Tests bzw. Nutzer.
- Entscheidung: keine Zusammenführung zu einem Werkzeug. Ein gemeinsamer Einstieg spart kaum Code, verändert aber das
  Vergleichswerkzeug der Replay-Referenz und alle Verweise in `docs/m3/`. Die Einmalwerkzeuge sind bereits entfernt (`da5e787`).
- Verworfen: Umbenennen in sprechende Namen (nur Verweisänderungen, kein Gewinn an Zuverlässigkeit).

## E-72 (23.11.2026, Manager im Rahmen E-66): B2.1 entfällt – Optionen sind nicht tot
- Geprüft: `axis_method="hough"` wird von `evaluation/locator.py` (Auswertungs-Lokator) genutzt und in
  `test_detection_axis_safety.py`/Safety-Sweep abgesichert; `_fuse_end_supported` ist der Kern, auf dem `supported_pair`
  aufbaut. Nur der Konfigurationswert `position_method="end_supported"` wird produktiv nicht gewählt.
- Entscheidung: nichts entfernen. Gewinn (wenige Zeilen) steht in keinem Verhältnis zu Eingriff in Erkennung, Sweep und
  Replay-Vergleich. Produktiv bleiben `pca` und `supported_pair` (Standardwerte in `detection/config.py`).

## E-73 (23.11.2026, Nutzerentscheidung): Teams und Leerbild-Bestätigung, MVP als Zwischenziel
- Teams (F3.2b, RULE-003): vorgeschlagener Regelumfang gilt – 2–4 Teams mit je 1–2 Spielern, gemeinsamer Teamrest,
  Reihenfolge A1, B1, A2, B2, Bust setzt den Teamrest auf den Stand vor dem Visit, Statistik je Spieler und Team.
  Umsetzung möglichst einfach und erweiterbar (Team als Gruppe über Spielern; Regeln in der Faltung, kein Sonderpfad).
- Leerbild-Bestätigung (P1.2b): die Bilder aller drei Kameras werden angezeigt (ersetzt die Abweichung aus E-69).
  Das automatische Objektveto bleibt unabhängig davon verpflichtend; Anzeige ersetzt keine Prüfung.
- MVP-Abnahme ist Zwischenziel; alle vorgesehenen Produktfunktionen (auch F3.10 SOLL/KANN) bleiben bis zur endgültigen
  Fertigstellung im Plan.

## E-74 (23.11.2026, Manager): F3.3b Anzeige Spielzeit und Heatmap
- „Spielzeit“ = aktive Zeit ohne Pause; Pause in Klammern ab 1 min (gerundet); < 1 min als „< 1 min“. `timing.legs`
  nur abgeschlossene Legs. Heatmap-Punkte per DOM in die Markerebene des wiederverwendeten Boards, Randzahlen per CSS
  ausgeblendet (statt Textersatz im Board-Markup: bricht nicht bei Änderungen an `board.js`).
- Verworfen: Spielzeit inkl. Pause (widerspricht STAT-004-Akzeptanzidee „Menüpause zählt nicht“).

## E-75 (23.11.2026, F3.8b): Kleinster garantierter Viewport, Regelhilfe, Anzeigeoptionen
- Kleinster garantierter Viewport: 390x844 (CSS-Pixel, Hochformat Mobil). Matrix 1280x720, 1920x1080, 3840x2160 (Faktor
  1/1,75/2, CSS = physisch/Faktor), 960x1080, 1080x1920, 390x844 als Browsertest; 55-Zoll-Abnahme bleibt Phase 4 (Hardware).
- Regelhilfe und Anzeigeoptionen als Dialoge, Knöpfe in der Kopfzeile (kein Layoutsprung im Spiel). Die Konfiguration
  eines Spiels steht nicht im Spielzustand (MatchView-Vertrag unverändert); sie wird beim Start je Gerät gemerkt
  (`localStorage`, höchstens 20 Spiele). Für unbekannte Konfiguration zeigt die Hilfe alle Varianten mit Hinweis.
  **Geändert 23.11. (F3.8c):** Konfiguration kommt per `GET /api/matches/{id}/config` vom Server (alle Geräte gleich);
  Gerätespeicherung der Konfiguration entfallen. MatchView-Vertrag weiter unverändert.
- Kopfzeilenknöpfe bewusst niedrig (Kopfzeilenhöhe unverändert): höhere Knöpfe ließen die Seite bei 1280x720 über die
  Viewporthöhe wachsen, der Scrollbalken verschob das Board (test_r5_19 rot).
- Verworfen: Config im Spielzustand (Backend-/Vertragsänderung), Hilfe als `<details>` im Spiel (verschiebt Layout).

## E-76 (23.11.2026, Manager): S1 – Replay linear statt Zusammenfassungs-Cache
- Messung (SIMULIERT, `.local/s1/`): Replay ist quadratisch, weil `GameState._rescore` bei jedem Dart-/Visit-Event alle
  Visits seit Matchbeginn neu wertet; 500 Matches à 155 Events → `list_matches` 52,8 s, echte DB (14 Matches) 159 ms.
- Entscheidung: Ursache beheben – Neuberechnung nur des aktuellen Visits ab Zwischenstand, Korrekturen weiter vollständig.
  Kritisch (Spielzustand) → Codex, Gleichheitsorakel gegen die heutige Neuberechnung, unabhängiges Review. Reihenfolge nach
  P1.4 → P1.2a → P1.1 (heute ohne Nutzerwirkung).
- Verworfen: Zusammenfassung in DB cachen (Schemaänderung, Invalidierung, hilft `load_match`/Backup nicht), In-Memory-Cache
  (nur warm), lazy Neuberechnung bei `view()` (Ablehnungsprüfung liest Zustand mitten im Replay).
- Nachtrag S1-Review 1 (28.11., Manager): Wertgleichheit bestätigt. Befund „wiederholtes Buchen+Entfernen im selben offenen Visit bleibt quadratisch“ **angenommen**: Basis `6d1dbda` dort ebenso quadratisch, real nur wenige entfernte Darts je Visit; Ziel gilt für reguläre Logs. Verworfen: entfernte Darts aus der Visit-Wertung auslagern (Eingriff in `Scoreboard.play`, Risiko ohne Nutzen). Testlücken (Matchende/Checkout-Edit im Fuzz, `test_live501_requirements.py` im Sammeltreiber) werden geschlossen.

## E-77 (23.11.2026, Nutzerauftrag): Fertigstellung mit Claude-Subagenten während Codex-Limit
Quelle: `docs/quellen/Nutzerauftrag_2026-11-23_Fertigstellung.md` (wörtlich). Ergänzt E-66; ersetzt für die Dauer des
Codex-Wochenlimits die Regel „kritische Arbeit wartet auf Codex“ (Memory `codex-limit-warten`).
- Manager: Claude Opus (Medium). Solange Codex gesperrt ist (Wochenlimit bis 27.11.2026 12:21), setzt der Manager
  Claude-Subagenten für die Umsetzung ein: **Sonnet** für überschaubare Implementierung, UI, Werkzeuge, Tests;
  **Opus** für Architektur, schwierige Ursachenanalyse, Zustandsmaschinen und anspruchsvolle sicherheitskritische Pakete.
- Unabhängige Reviews immer in getrennter, frischer Session (anderer Subagent als der Implementierer; kritisch → Opus-Review).
  Sobald Codex verfügbar ist: Codex (Sol) bevorzugt für Implementierung und Reviews; laufende Claude-Pakete werden
  fertiggestellt, nicht abgebrochen.
- Reihenfolge: (1) verifizierter Stand mit Vergleichspunkt (volle Suiten, bekannte Fehler/Skip/xfail nachvollziehbar),
  (2) Betriebssicherheit P1.4 → P1.2a → P1.1 → P1.2b/P1.2c → P1.3, danach gezielten Hardwaretest vorbereiten
  (Durchführung nur nach Bereitschaftsmeldung), (3) Produktgrundlagen (F3.2 Profile/Gäste/Teams, F3.4 Backup/Aufbewahrung,
  F3.5/F3.6 Diagnose/Kalibrierung, F3.7b Installation/Update/Rollback, Rest Bedienung/Statistik), (4) Spielmodi/Funktionen
  (F3.10 Cricket, Training, F3.9 Bots …), (5) Systemabnahme. Reihenfolge nach technischen Abhängigkeiten anpassbar.
- PK-18a: Erkenntnisse und Regressionstests nutzen, Architektur nicht ungeprüft übernehmen.
- Performance (S1): nur bei nachgewiesenem Bedarf; S1 ist gemessen (E-76), heute ohne Nutzerwirkung → nach Phase 1.
- Ressourcen: höchstens zwei Implementierungen parallel, Tests nach E-46 seriell; Berichte an den Nutzer bei
  Meilensteinen, ohne die Arbeit anzuhalten.
- Grenzen unverändert: keine Hardware ohne Bereitschaftsmeldung, Rohaufnahmen/Ground Truth unverändert, kein Push/`main`,
  keine destruktiven Git-Aktionen, `Z:` nur lesen/neu anlegen, keine eigenständige Einlösung kostenfreier Codex-Resets,
  nur der Nutzer löst `/handoff` aus.
- Verworfen: auf Codex warten (verliert 3,5 Tage bei klarer Reihenfolge); Codex-Reset selbst einlösen (Nutzerverbot).## E-78 (23.11.2026, Manager, E-45 nach zwei negativen Reviews P1.4): Geschützter Durchgang = nur manuell
- Ursache der Review-Befunde (W1, B1, W3, Szenario I auf Basis): Der Durchgangsschutz verwarf nur LEER, während das Board
  schärfen und automatische Darts buchen durfte. Mischzustand „geschärft, Entnahme wirkungslos“ → Darts des nächsten
  Spielers im alten Durchgang (Fehlbuchung). Jede Einzelkorrektur (Dartanzahl beim Setzen/Gebrauch) erzeugte neue Lücken.
- Entscheidung: Ein geschützter Durchgang ist **vollständig manuell**. Solange `_reference_visit_guards[match]` dem
  aktuellen Durchgang entspricht, verwirft die Bridge alle automatischen Board- und Dart-Ereignisse dieses Durchgangs
  (gezählt, kein Buchen, kein Schärfen). Schutz endet nur bei Durchgangswechsel („Weiter“/manueller Abschluss) oder
  Spielende; Dartanzahl spielt dafür keine Rolle. Gilt für Neustart-Schutz (P1.4) und Leerbild-Neuaufnahme mit Treffern.
  Jeder aktive Schutz ist im Status mit einem Klartext sichtbar.
- Folge: nach Absturz/Leerbild mit Treffern trägt der Nutzer den Rest des Durchgangs manuell ein und drückt „Weiter“;
  danach Automatik normal. Strenger als vorher, fail-closed, einfache Invariante.
- Verworfen: LEER-only-Schutz mit Dartprüfung beim Setzen (W1) oder Gebrauch (B1); Abschärfen per `ObserveBoard`
  (Spiellogik koppelt an Bridge-Zustand, mehr Übergänge).
- Nachtrag Review 3 (Freigabe ja): Einschränkung der Folge „danach Automatik normal“ beim Neustart-Fall – die unbestätigte
  Leer-Referenz des neuen Laufs enthält die steckenden Darts; der Worker meldet nach „Weiter“ je Marke erneut ungestörtes
  LEER und schärft den nächsten Durchgang, obwohl Darts stecken (Basis schloss sogar sofort). Behebung durch P1.2a
  (Referenz erst nach Nutzerbestätigung). G1 (Hinweis bleibt bei „Weiter“ ohne laufenden Worker bis zum nächsten Lauf
  sichtbar, nur Anzeige) → mit P1.1 erledigen.
## E-79 (23.11.2026, Manager, P1.2a): Leerbild-Bestätigung – Einregelzeit und Startweg
- Einregelzeit `REFERENCE_SETTLE_S = 8 s` zählt ab dem ersten vollständigen Bildsatz und beginnt bei jedem
  Generationswechsel einer Kamera (Wiederverbindung) neu; unlesbare Metadaten → Neubeginn (fail-closed). Grund: Kameras
  öffnen nach `source.start()` asynchron (real 3,9–4,9 s nach Rechnerstart); ab Startbefehl wäre ein Farbstich-Leerbild
  wieder möglich (Review W1). Folge: nach Wiederverbindung 8 s keine Bestätigung – akzeptiert.
- Unbestätigt gehen keine Board-Zeilen außer dem Hinweis hinaus; Ausfälle nur über `status ready=false`.
- Bestätigung braucht das Capture-Archiv (`--test-data-dir`); produktiver Start `Start-Live501.ps1 -Live` und Autostart
  setzen es. Knopf bleibt „Leerbild neu aufnehmen“ (einheitlich mit bestehenden Hinweisen).
- Verworfen: Einregelzeit ab `source.start()` (s. o.); Bestätigung ohne Archiv (Leerbild nicht nachvollziehbar gesichert).
## E-80 (26.11.2026, Manager, P1.2b Schritt 1): Objektveto nur im Board ≤ 170 mm
- Veto, wenn in einer Kamera die größte Restkomponente gegen die Kalibrierreferenz K im steckbaren Board (≤ 170 mm)
  L ≥ 50 px beträgt; unprüfbar → Veto; Veto gibt nie frei. Messung REPLAY (`.local/p12b-veto/BERICHT.md`): 0 von 282
  Leer-Bildsätzen abgelehnt, 356 von 356 belegten abgelehnt (Abstand ~8×/~11×).
- Band 170–230 mm nur Kennzahl (abweichend vom Pakettext „≤ 170 / 170–230“): reale Leerbilder zeigen dort L bis 2848.
- Pflicht für Schritt 2 (Live-Anbindung): Vergleich gegen K; jede Ausnahme und jeder fehlende Kamerakontext → Veto (keine
  „2 von 3“-Regel; 38 belegte Fälle nur von einer Kamera erkannt); Prüfung (~2,2 s) nicht blockierend in der
  JSONL-Schleife; Abnahmetest „bestätigtes Leerbild mit steckenden Darts → Veto“. Lichtwechsel vor Robustheitsaussage messen.
- Verworfen: Veto auch im Band 170–230 mm (alle realen Leerbilder abgelehnt); Sitzungsanker statt K (kein unabhängiger Vergleich).
## E-81 (27.11.2026, Manager, P1.1-Review 1): `rearm` = immer unbestätigte Referenz (wie Prozessstart)
- Befund Review 1 (Codex, reproduziert): Mit über `rearm` erhaltener bestätigter Referenz kennt der neu gebaute Automat
  steckende Darts nicht; ein schwach sichtbarer Dart, der in Spiel A LEER verhinderte, ergibt nach `rearm`
  `LEER_VERIFIZIERT`. Gleiches gilt für Darts, die im Standby (ohne Auswertung) geworfen werden.
- Entscheidung: Nach `rearm` gilt die Leer-Referenz immer als unbestätigt (Hinweis `leerbild_bestaetigen`), exakt wie
  nach Prozessstart (Spezifikation P1.1 ursprünglich). Manager-Festlegung 1 aus `p11-impl-2` (Erhalt) entfällt, ebenso
  P1.2-Spezifikation Punkt 5. Folge: je neuem Spiel/Fortsetzen einmal „Leerbild übernehmen“ (mit Objektveto P1.2b2 und
  Kamerabildern P1.2c).
- Verworfen: Erhalt nur bei LEER ohne bekannte Darts (Standby-Würfe unsichtbar); Automat samt bekannten Darts über
  Standby weiterführen (Auswertung im Standby, mehr Zustände).
## E-82 (27.11.2026, Manager): Leerbild-Bestätigung an angezeigten Live-Anlauf gebunden; Review-Ausweichweg
- Befund P1.1-Review 2 (reproduziert): Eine verspätete Bestätigung aus Spiel A wird nach A→B→A angenommen (Revision
  unverändert über `rearm`) und kann ein Bild mit Dart zur Referenz machen (z. B. zweites Gerät mit alter Ansicht).
  Entscheidung: Bridge gibt eine Kennung des aktuellen Worker-Anlaufs aus (ändert sich bei `rearm`/`standby`/Neustart);
  `reference_recapture` verlangt die Kennung des angezeigten Hinweises, sonst 409. Verworfen: nur `base_revision`
  (bleibt gleich), Zeitfenster (willkürlich).
- Codex-Reviews P1.1 1 und 2 wurden vom OpenAI-Inhaltsfilter („cybersecurity risk“) abgebrochen, jeweils nach
  verwertbarem Befund. Ausweichweg: weiteres Review durch frischen Claude-Opus-Subagenten (E-77-Regel für nicht nutzbares
  Codex); Codex bleibt für Implementierung bevorzugt. Bei künftigen Codex-Reviews kleinere, fokussierte Aufträge.

## E-83 (27.11.2026, Manager): Leerbild-Austausch nur über ein einziges Schlusstor (Ursachenanalyse nach E-45)
- Anlass: P1.2b2-Reviews 1 und 2 negativ; jede Runde fand ein weiteres Zeitfenster zwischen gelesenem Bildsatz und
  Austausch (Wurf während Veto, während Archiv, verspätet verarbeiteter Satz, weil `at` vor dem Lock gelesen wird).
- Ursache: Die Sicherheit wurde als Kette von Zwischenprüfungen formuliert statt als Invariante am Austauschpunkt.
- Entscheidung (Invariante): Referenz wird nur installiert und `LEER` nur ausgegeben, wenn **unmittelbar vor dem
  Austausch unter `_rebind_lock`** gilt: (a) der autorisierende Bildsatz wurde nach Abschluss aller blockierenden
  Schritte (Veto, Archiv, Journal) gelesen, (b) sein Alter zum Entscheidungszeitpunkt (`clock() - at`) ≤
  `max_frame_gap_s`, (c) er ist vollständig, kamerafrisch und in voller Auflösung leer gegen die neue Referenz
  (bestehende Schwelle), (d) Veto ok für alle Kameras, Bindung/Stop/Frist unverändert. Zwischenprüfungen dürfen nur
  früher ablehnen, nie freigeben.
- Folge: `processing_s` (Abzug der Verarbeitungszeit bei der Lückenprüfung) bleibt zulässig, weil das Schlusstor den
  aktuellen Zustand prüft; eine Lücke davor kann keinen Dart verbergen, der beim Tor noch im Bild ist.
  Ein vor dem Tor geworfener und wieder entfernter Dart ist kein Referenzfehler.
- Verworfen: Kameraschleife während Veto/Archiv anhalten (blockiert Kommandos, E-80); weitere einzelne Zeitprüfungen
  an jeder Stelle (Ursache der Review-Schleife); Archiv asynchron (mehr Nebenläufigkeit, kein Sicherheitsgewinn).

## E-84 (27.11.2026, Manager): Garantieumfang der Leerbild-Aufnahme; E-83 (b) präzisiert
- Anlass: P1.2b2-Review 3 (nein). Befund B: Alter am Schlusstor über Lesezeit `at` statt Kamera-Aufnahmezeit gemessen.
- Präzisierung E-83 (b): maßgeblich ist das Alter der **Kamerabilder** des autorisierenden Satzes:
  `clock() - min(source_t)` ≤ `max_frame_gap_s` zum Entscheidungszeitpunkt (gleiche monotone Uhr).
- Teure Prüfungen (Vollbildvergleich) vor `_rebind_lock`; unter dem Lock nur billige Prüfungen (Alter, Bindung, Stop,
  Frist, Kamerastatus), damit `stop` nie hinter OpenCV wartet.
- **Garantieumfang:** Die Aufnahme garantiert, dass (1) die neue Referenz kein Objekt enthält (Veto + Vollbildvergleich
  aller verwendeten Sätze) und (2) der jüngste geprüfte Satz höchstens `max_frame_gap_s` alt und leer war. Ein Objekt,
  das **danach** ins Board kommt, ist ein neues Ereignis gegenüber einer leeren Referenz und wird von der normalen
  Erkennung behandelt wie jeder Wurf nach `LEER`; seine Erkennbarkeit (z. B. sehr dünne Änderung unter der
  Bewegungsschwelle) ist eine allgemeine Erkennungsgrenze, kein Befund dieses Pakets. Stop während des Austauschs ist
  unkritisch, solange danach nichts ausgegeben wird.
- Verworfen: Zustand „Board zum Ausgabezeitpunkt leer“ garantieren (physikalisch nicht erreichbar, jede Prüfung hat ein
  Bildalter); Kameraschleife bis zur Ausgabe anhalten (E-80).

## E-85 (27.11.2026, Manager): Worker-Ausgabe über einen Schreib-Thread; Zustellgarantie (Ursachenanalyse nach E-45, P1.2c)
- Anlass: P1.2c Review 1 und 2 negativ zur Worker-Ausgabe (Review 1: großer Snapshot blockiert Kameraschleife;
  Review 2: Warteschlange kann bei blockierter Pipe Spielmeldungen sammeln, die bei hartem Prozessende verloren gehen).
- Analyse: Die JSONL-Pipe ist nur blockiert, wenn der Bridge-Leser nicht liest (er verarbeitet Meldungen im eigenen
  Thread, z. B. `session.handle`). Vorher (synchrone Ausgabe) stand dann die Kameraschleife; ein harter Abbruch verlor die
  gerade geschriebene Meldung und alle noch nicht erkannten Würfe ebenso. Der Schreib-Thread ist damit nicht schlechter,
  aber die Erkennung läuft weiter. Ein dauerhaft blockierter Leser ist ein Ausfall der Bridge (Neustart, Wiederherstellung,
  Korrektur), kein Normalbetrieb.
- Entscheidung: Schreib-Thread bleibt einzige Ausgabestelle. Garantie: (a) Reihenfolge und Zeilenatomarität; (b) liest die
  Bridge, wird beim Stopp alles Eingereihte zugestellt – der Schreib-Thread bekommt nach Freigabe der Kameras eine eigene
  Restfrist zum Leeren (Kameras hängen davon nicht ab); (c) höchstens ein Snapshot gleichzeitig unterwegs, weitere
  Anfragen werden ohne Wachstum beantwortet; (d) Verlust nur bei hartem Prozessende mit blockiertem Leser – wie vorher.
- Verworfen: Snapshot über eigenen Kanal (Socket/Datei; Komplexität bzw. I2); synchrone Ausgabe (blockiert Erkennung);
  Snapshot entfernen (Nutzen der Kamerabilder bei der Bestätigung).
- Präzisierung nach Review 3 (27.11.2026, Manager): (b) gilt für den Normalfall – der Rückstand beim Stopp umfasst nur die
  Meldungen der letzten Sekunde(n) und wird in der Restfrist (3 s) zugestellt. Ein Rückstand, der in 3 s nicht lesbar ist,
  entsteht nur nach langer Leserblockade und fällt unter (d). Ein unbegrenztes Warten wird verworfen: die Bridge beendet den
  Prozess ohnehin nach ihrer Stoppfrist, und ein hängender Stopp verzögert Neustart und Wiederherstellung.
  (e) neu: Die Ausgabewarteschlange ist begrenzt (Obergrenze an Zeilen). Wird sie erreicht, gilt der Leser als ausgefallen:
  der Worker meldet nichts Weiteres, beendet sich mit Fehlercode (fail-closed) und die Bridge startet ihn neu (Wiederherstellung
  wie bei Absturz, E-81). Kein stilles Verwerfen einzelner Spielmeldungen.
  Polling der Kamerabilder bei Serverfehler im 10-s-Abstand, solange der Hinweis sichtbar ist, ist beabsichtigt (Server kann
  sich erholen; eine Anfrage je 10 s je Ansicht).
- Abgrenzung nach Review 4 (28.11.2026, Manager): Hängt der Bridge-Verarbeitungsthread selbst (z. B. in `session.handle`),
  kann keine Worker-seitige Maßnahme Neustart oder `UNBEKANNT` auslösen – das galt schon vor P1.2c (synchrone Ausgabe) und
  ist ein Bridge-Ausfall, kein Worker-Thema. (e) sichert daher nur: kein unbegrenztes Speicherwachstum, fail-closed Ende,
  Neustart, sobald die Bridge weiterläuft. Ein Wächter für hängende Bridge-Verarbeitung ist eigenes Paket (TASKS T2),
  nicht Teil von P1.2c.

## E-86 (28.11.2026, Manager): T2 – Berichts-/Bestätigungsexport aus dem Wurfpfad lösen (Analyse `.local/reviews/t2-analyse-1.md`)
- Befund: Der Bridge-Leser hält nach einem angenommenen Wurf `Matches`-Lock und ruft synchron `publish_state()` →
  `save_report()` (mkdir/write/fsync/replace) sowie Bestätigungsexport (`link_capture` → Export-Lock) auf. Ein hängender
  Datei-I/O oder ein Export-Lock-Halter hält damit die gesamte Wurfverarbeitung fest; außerdem Lock-Inversion Export-Lock ↔
  Store-Lock (heute nur durch 1-s-Frist auflösbar). SQLite-Busy ist auf 5 s begrenzt.
- Entscheidung (Variante b): Spielereignisse und Capture-Verknüpfung bleiben synchron in SQLite (Quelle der Wahrheit).
  Berichts- und Bestätigungsdateien entstehen nach dem Commit in einem eigenen Export-Thread je Prozess, je Spiel
  zusammengefasst („letzter Stand gewinnt“, kein Rückstau), ohne Store-/Matches-Lock während der Dateioperation. Fehler/
  Verzug sichtbar im Status, nie still. Beim Beenden begrenztes Leeren. Lock-Inversion entfällt.
- Verworfen: (a) nichts tun (I/O-Hänger blockiert Buchung); (c) Wächter mit Neustart (Timeout beendet den hängenden Thread
  nicht, Gefahr verspäteter Commits/doppelter Buchungen, mehrere Tage Aufwand). Ein dauerhaft hängender SQLite-Commit bleibt
  ein Serverausfall (Wiederherstellung über `RECOVERY_PRUEFUNG` beim Neustart).

## E-87 (28.11.2026, Nutzer): Codex-Wochenlimit – Stand sichern und berichten statt automatisch umschalten
- Ändert E-77: Beim Codex-Wochenlimit setzt der Manager nicht mehr selbstständig Claude-Subagenten ein. Er sichert den Stand
  (WIP-Commit im Paket-Worktree, kein Merge ohne Freigabe), erstellt einen Bericht bis zum erreichten Stand (fertig/teilweise/
  offen, Tests, nächste Schritte) in `docs/HANDOFF.md` und an den Nutzer. Der Nutzer entscheidet über die Fortsetzung mit
  Subagenten. 5h-Limit unverändert: abwarten, dieselbe Session fortsetzen.
- Nachtrag nach T2-Review 2 (28.11., Manager): Ein bereits begonnenes `os.replace` ist nicht abbrechbar. „Letzter Stand gewinnt“
  wird daher über **einen Schreiber je Datenstamm** gesichert: Ein neuer Exporter desselben Datenstamms im selben Prozess schreibt
  erst, wenn ein zurückgelassener alter Schreiber beendet ist, und meldet danach alle Spiele erneut an (Status bis dahin
  `pending`, sichtbar). Prozessübergreifend endet der alte Schreiber mit seinem Prozess. WAL ist Voraussetzung der Entkopplung:
  Der Store prüft den tatsächlichen Journalmodus beim Öffnen und bricht sonst mit klarer Meldung ab (lokales NTFS unterstützt WAL).
- Nachtrag 2, E-45-Ursachenanalyse nach drei negativen T2-Reviews (28.11., Manager): Buchungspfad (J1) war in allen drei Reviews
  ohne Befund; die Befunde wachsen aus einem Szenario, das der Produktbetrieb nicht braucht – **mehrere Server-Instanzen auf
  demselben Datenstamm** (überlappender Start, Nachfolger wartet auf hängenden Vorgänger). Ursache ist also nicht die
  Entkopplung, sondern die zugelassene Mehrfachinstanz. Vereinfachung: **Exklusive Datenstamm-Sperre** (OS-Dateisperre auf einer
  Sperrdatei im Datenstamm, gehalten für die Lebensdauer der App/des Prozesses). Eine zweite Instanz – anderer Prozess oder selber
  Prozess, solange der alte Exporter noch lebt – startet nicht und meldet das klar (fail-closed). Damit entfallen Wartelogik und
  Neuerfassung beim Übernehmen; der Start erfasst die Spiele einmal unter der Sperre. Prozessende gibt die Sperre frei. Kein
  Logging im Stopp-Pfad nach Fristablauf (Status statt Log). Match-IDs, die sich nur in Groß-/Kleinschreibung unterscheiden,
  lehnt die API beim Anlegen ab (Windows-Dateinamen). Verworfen: weitere Nachbesserung der Mehrinstanz-Übergabe (dritte Runde
  ohne Konvergenz); Rückkehr zum synchronen Export (I/O-Hänger blockiert wieder die Buchung).
- Nachtrag 3 nach T2-Review 4 (28.11., Manager): Befund „blockierte Log-Ausgabe verhindert Prozessende“ ist **vorbestehend und
  durch T2 nicht verschlechtert** – vor T2 protokollierte derselbe Exportfehler synchron im Kommando-/Bridge-Pfad
  (`app.py:94` auf `feature/mvp-auto-x01`) und blockierte damit zusätzlich die Buchung. Ein hängendes `stderr`/Log-Laufwerk ist
  ein Systemausfall wie ein hängender SQLite-Commit (Wiederherstellung über Neustart; das OS gibt die Datenstamm-Sperre beim
  Prozessende frei). Nicht T2-Umfang; als T3 (nicht blockierende Protokollierung, z. B. `QueueHandler`) vermerkt.
  Kollidierende Alt-IDs (nur Groß-/Kleinschreibung): echter Datenbestand `live501` hat 14 Spiele, 0 Kollisionen (Manager-Prüfung,
  nur lesend). Trotzdem fail-closed: Der Exporter schreibt für kollidierende IDs keine Datei und meldet `not_saved` mit Grund.
- Nachtrag 4 nach T2-Review 5 (28.11., Manager): Gemeinsame Ursache der Kollisionsbefunde ist eine **nicht injektive Abbildung
  Spiel-ID → Dateiname** (Windows ignoriert Groß-/Kleinschreibung; Hash-Ersatzname kann einer echten ID gleichen). Statt
  Kollisionserkennung zur Laufzeit (Wettläufe, Unicode-Faltung): Dateiname ist die ID nur, wenn sie `[a-z0-9_-]{1,64}` erfüllt;
  sonst `h.` + SHA-256 der UTF-8-ID (Punkt ist in IDs nicht zulässig → keine Überschneidung). Gilt für Bericht und Bestätigung.
  Die Laufzeit-Kollisionsprüfung (`match_id_case_conflict` im Exporter) entfällt; die 409-Prüfung beim Anlegen bleibt.
  Echter Bestand `live501`: alle 14 IDs erfüllen das Muster → Dateinamen unverändert. Dauerhaftes `not_saved` in der UI: Abfrage
  endet nach begrenzter Zeit (10 min) mit bleibendem Hinweis „nicht gespeichert, JSON-Download verfügbar“.
- Nachtrag 5 nach T2-Review 6 (28.11., Manager): Befund „Altdatei unter bisherigem Namen bleibt neben `h.<hash>.json` liegen“
  betrifft nur Spiele, deren ID nicht `[a-z0-9_-]{1,64}` erfüllt **und** für die vor T2 eine Exportdatei geschrieben wurde. Echter
  Bestand geprüft (nur lesend): 14 Berichte, 7 Bestätigungen, alle Dateinamen erfüllen das Muster → Fall tritt nicht auf; neue
  IDs mit Großbuchstaben erhalten sofort den neuen Namen. Abgeleitete Exportdateien werden nicht automatisch gelöscht (keine
  Löschung ohne Freigabe). Angenommen und dokumentiert; Auswertewerkzeuge sollen doppelte Berichte je Spiel weiter laut
  ablehnen (`pk16j_replay`) – `autofreigabe_replay` entsprechend nachziehen (T4). UI-Frist gilt erst, wenn keine Exportart mehr
  `pending` ist (Review 6, Befund 2) – UI-Änderung, Prüfung per Tests + Manager-Diff.

## E-88 (28.11.2026, Manager): F3.2a – E-45-Ursachenanalyse nach zwei negativen Reviews
- Befunde Review 1+2 sind dieselben zwei Muster: (a) UI-Startsperre hängt an der Aktualität des Profilkatalogs im Browser
  (Archivieren/Löschen während einer anderen Ansicht → Platz fällt still weg); (b) Backup-Prüfung vergleicht einzelne Felder
  Profil ↔ letzter Logeintrag, jede Runde findet ein weiteres Feld/einen weiteren Widerspruch.
- Entscheidung: (a) Der Start sendet **immer** alle belegten Plätze unverändert (Gast-Name oder Profil-UUID), nie gekürzt; der Server
  ist die einzige Prüfinstanz und lehnt unbekannte/archivierte Profile mit 409 und Platzangabe ab; die UI zeigt das am Platz an.
  Der Katalog dient nur der Anzeige. (b) Backup-Prüfung als vollständige Invariante: `profile_log` je Profil chronologisch falten
  (jedes `old_json` = vorheriger Stand, erster Eintrag = Anlage), abgeleitete Felder (`name_key`) mit derselben Funktion neu
  berechnen, Ergebnis spaltengleich zur Tabelle (inkl. `created_at`), Eindeutigkeit der Schlüssel über alle Profile inkl. archivierter;
  sonst nicht wiederherstellbar mit Grund. Gleiche Prüfung beim Öffnen des Stores nicht nötig (dort schreibt nur die API).
- Verworfen: weitere Einzelfeldvergleiche bzw. weitere Client-Sperren (Flickwerk, E-45); Profil-Log ganz aus der Backup-Prüfung
  nehmen (Nutzer erwartet nachvollziehbare Profilhistorie, PROF-001).
- Nachtrag E-88 nach Review 4 (28.11., Manager): Review 3/4 fanden nur noch Lücken derselben Klasse „von Hand gebaute SQLite-Zeile
  besteht die Faltung, verletzt aber eine Schreibpfad-Regel“ (Präferenzwert, ID-Format, Zeitformat) und einen UI-Pfad, der einen
  Platz vor dem Server verwirft („Wie zuletzt“ mit Alt-Leerzeichen-Gast). Abschließender Grundsatz statt weiterer Einzelfälle:
  **jede Profilzeile und jeder Logeintrag muss vollständig dieselbe Validierung wie der Schreibpfad bestehen (alle Felder inkl.
  ID- und Zeitformat), und die UI verwirft nie einen Platz** – auch nicht aus „Wie zuletzt“; leere Plätze lehnt der Server mit
  Platzangabe ab. Bedrohungsmodell der Backup-Prüfung: Beschädigung und Inkonsistenz aus App-Schreibvorgängen; eine absichtlich
  konstruierte Datenbank, die alle Schreibpfadregeln erfüllt, ist außerhalb (Manifest-Hashes sichern die Dateien). Weitere Befunde
  dieser Art gelten als Hinweis, nicht als Freigabehindernis.


## E-89 (28.11.2026, Nutzer, HW1): Ein laufendes Spiel; Desktop-Verknüpfung statt Autostart
- **Ein laufendes Spiel:** Paralleles Unterbrechen/Weiterspielen mehrerer Spiele ist kein realer Anwendungsfall. Beim Start
  eines neuen Spiels, während eines läuft, genügt die Warnung „Es läuft noch ein Spiel – wirklich ein neues starten? Das alte
  wird beendet.“ Wiederaufnahme nach Absturz/Neustart bleibt Pflicht. Verworfen: Liste mehrerer unterbrochener Spiele als
  Hauptweg (mehr Zustände, Verwechslungsgefahr). Umsetzung als UI-/Server-Paket (bestehende Daten bleiben lesbar).
- **Start per Desktop-Verknüpfung** (`Desktop\LocalDarts.lnk`, erzeugt mit `tools\Install-Autostart.ps1 -StartupDir <Desktop>`);
  Autostart nicht gewünscht, HW1 Teil C entfällt. F3.7: Werkzeug auf „Verknüpfung anlegen“ (Desktop als Standard) umstellen.
- HW1 B7/B8 (Kamera abziehen) entfallen: Kabel nicht zugänglich und gesichert; Kameraausfall nur per Fake/Replay prüfen.

## E-90 (29.11.2026, Manager): L1 – Hintergrund nur als glatte Helligkeitsänderung ignorieren
- Anlass: L1-Review 1 (`.local/reviews/l1-review-1.md`) B: reine Board-Maske (260 mm + 30 px) blendet bei den steilen Kameras
  (≈ 54–56° zur Normalen, Abstand ≈ 350 mm, Pose aus Homographie geschätzt `.local/hw1/pose_schaetzung.py`) Flights/Hände vor
  dem Board aus. Ein sicheres 3D-Volumen (Zylinder 260 mm × 0–200 mm vor dem Board) deckt 92–94 % des Bildes – Maske wäre wirkungslos.
- **Entscheidung:** Bewegungsmaß innerhalb der Board-Maske unverändert (ganzes Signal). Außerhalb zählt nur **strukturierte**
  Änderung: Differenzbild minus stark geglättete Differenz (Hochpass); glatte, flächige Helligkeitsänderungen (Wand/Schatten,
  HW1-Ursache) zählen dort nicht. Vorversuch `.local/hw1/bewegung_hochpass.py` (σ = 6 px im Viertelbild): A14 S15 39 % → 0 %.
  Objekte mit Kanten (Flight, Hand, Arm) zählen außerhalb weiter; Nachweis per synthetischem Flight-Test des Reviewers.
- Verworfen: reine Maske (Review-B); 3D-Volumen (wirkungslos, Posenschätzung unsicher); Hochpass überall (ändert Verhalten auf dem Board ohne Bedarf).

## E-91 (29.11.2026, Nutzer/Manager): HW1-Folgerungen und Arbeitsweise während der Abwesenheit des Nutzers
- **M1 abgelehnt** (Leerbild ohne Nutzerbestätigung automatisch freigeben): Objektveto übersieht Darts im Zahlenring/Surround
  (HW1 A7/A8 0 % gesperrt, `docs/analysen/bericht-2026-11-28-hw1.md`). Manuelle Leerbildbestätigung bleibt Pflicht (Nutzerfreigabe 28.11.).
- **P1.3 ohne eigenes Paket:** Raumlicht stört nicht, Board-Licht aus sperrt sicher; nur der Licht-Hinweis ist Teil von L1.
- **L1-Grundansatz:** Bewegung für die Ruhebarriere nur in Board-Umgebung (260 mm + 30 px) voll, außerhalb nach E-90. Verworfen:
  nur das Vergleichsintervall ändern (HW1-Hintergrundbewegung bleibt bei 2,6 s in 4–39 % der Paare).
- **Bis zur Rückkehr des Nutzers (Abend 29.11.):** Entwicklung eigenständig nach Plan (L1 → T5 → U1 → F3.4/B2.5 → hardwarefreie
  Teile F3.5b/F3.6/F3.7b → F3.1b/F3.2b/F3.9/F3.10). Codex-5h-Limit: abwarten, gleiche Session fortsetzen. **Erneutes
  Codex-Wochenlimit:** abweichend von E-87 ohne Rückfrage Claude-Subagenten nach E-77 (Sonnet überschaubar, Opus kritisch/Review,
  Review getrennt) – vom Nutzer am 28.11. angekündigt und nicht widersprochen. Hardwaretests weiter nur nach Bereitschaftsmeldung.

## E-92 (29.11.2026, Manager, E-45-Ansatzprüfung): L1 – Hintergrundtoleranz nur bei der manuellen Leerbildaufnahme
- Anlass: zwei negative L1-Reviews (`.local/reviews/l1-review-1.md`, `l1-review-2.md`). Jede Bildfilterung außerhalb der
  Board-Umgebung kann bei den steilen Kameras (≈ 54–56°) Objekte vor dem Board (unscharfer Flight/Arm, dunkle Silhouette)
  ausblenden; im **Spielpfad** zieht das LEER vor bzw. verhindert das Entwerten einer bestätigten Leer-Referenz. Ein Filter,
  der beides trennt, ist ohne 3D-Information nicht belegbar (E-90-Posenschätzung: Volumen vor dem Board = 92–94 % des Bildes).
- Ursache des HW1-Problems liegt nur in der **manuellen Leerbildaufnahme** (16/18 Ablehnungen durch Wandbewegung S15); die
  Spiel-Freigabezeit war in HW1 bereits besser als am 21.11. (Median 7,4 s gegenüber 11,3 s).
- **Entscheidung:** Das Bewegungsmaß des Spielautomaten (`DetectionMachine.feed`/`_moving_cameras`, Ruhebarriere, Entwerten
  bestätigter Referenzen) bleibt **exakt wie im Basisstand `3930803`** (Vollbild), Nachweis per Replay-Gleichheit. Nur die drei
  Bewegungsprüfungen der manuellen Aufnahme (`ReferenceRecapture.feed`, Prüfung während des Objektvetos, Prüfung vor der
  Installation) verwenden das E-90-Maß (Board-Umgebung voll, außerhalb Hochpass). Begründung der Restrisikoannahme: Der Nutzer
  bestätigt das leere Board ausdrücklich (Pflicht), Objektveto und Vollauflösungs-Schlusstor (E-83/E-84) bleiben unverändert;
  ein Objekt vor dem Board, das in die neue Referenz gerät, führt später zu „nicht leer“/Sperre (fail-closed), nie zu einem Treffer.
  Maskenaufbau nur bei der Aufnahme (Cache je Kalibrierung/Bildgröße zulässig); die `_lock`-Freigabe und die
  Generationsprüfung in `_arm` aus `2dbe858` entfallen wieder (nicht mehr nötig, Review-2-W veralteter Automat).
- Verworfen: weitere Filterverfeinerung (dritter Flickversuch, E-45); 3D-Volumen (wirkungslos); Hintergrundtoleranz im Spiel.

## E-93 (29.11.2026, Manager): L1 – Erstbild-Anker der Leerbildaufnahme nach Bewegung neu setzen
- Anlass: L1-Review 4 (`.local/reviews/l1-review-4.md`, Freigabe mit Bedingung) W1: Steht der Nutzer im ersten Satz noch vor
  dem Board, scheitert die Aufnahme dauerhaft an der kumulativen Prüfung (Zeitüberschreitung).
- **Entscheidung:** Setzt die Paarprüfung der Aufnahme die Ruhe zurück (Bewegung erkannt), wird der Erstbild-Anker auf den Satz
  gesetzt, mit dem die neue Ruhephase beginnt; die kumulative 16-px-Prüfung gilt ab dort bis zur Installation. Schwaches Auftauchen
  ohne Paarbewegung (Review-3-B) bleibt erfasst; ein Dart, der mit erkannter Bewegung (Hand) gesteckt wird, ist nach der Bewegung
  Teil der Ruhephase – das entspricht dem Basisstand (Objektveto/Schlusstor wie bisher). Zeitüberschreitung bei kumulativer
  Abweichung nennt die Ursache („Board/Licht verändert sich während der Aufnahme – vom Board wegtreten“).
- Verworfen: nur dokumentieren (häufiger Bedienfall: Nutzer steht nach Bestätigung am Board).

## E-94 (29.11.2026, Manager, E-45 nach zwei T5-Reviews): T5 vereinfachen statt Ersatz-Prozessbaum
- Anlass: T5-Review 1 und 2 (`.local/reviews/t5-review-1.md`, `t5-review-2.md`) negativ; die Nachbesserung erzeugte einen
  Snapshot-basierten Ersatz-Prozessbaum (`windows_tree.py`) mit eigenen Lücken (Enkel nach Zwischenprozess) und Daueraufwand.
- **Entscheidung:** (1) Regulärer Pfad bleibt das Job-Objekt (Worker angehalten erzeugt, zugewiesen, fortgesetzt). (2) Schlägt die
  Zuweisung fehl (nur bei inkompatiblen Fremd-Jobs, auf dem Dart-PC nicht zu erwarten), startet Live mit deutlicher Warnung im Log; beim
  Beenden `taskkill /T /F` auf den Worker. Verbleibende Enkel in diesem Sonderfall sind ein dokumentiertes Restrisiko. Der Snapshot-Tracker
  entfällt. (3) Launcher: nach gespeichertem Abbruch höchstens bis zur Gesamtfrist warten, dann Prozessbaum per `taskkill /T /F` beenden,
  Exit 130. (4) Logging: Fehler des Datei-Handlers gehen an das ursprüngliche stderr, nie zurück in die Umleitung. (5) Frühe Startfehler:
  Startskript hält das Fenster bei Exitcode ≠ 0 und ≠ 130 offen („Fehler – Taste drücken“) und schreibt den Exitcode in die Logdatei.
- Verworfen: weiterer Ausbau der Prozessbaum-Rekonstruktion (Komplexität, prinzipiell lückenhaft); Live-Start bei Job-Fehler verweigern (W2 Review 1).

## E-95 (29.11.2026, Nutzer): Einfacher Ansatz zuerst
- „Für zukünftige Implementationen sollte auch immer erst ein einfacher Ansatz versucht werden zu implementieren. Unnötige Komplexität
  bringt uns nichts.“ Jeder Implementierungsauftrag verlangt den einfachsten tragfähigen Ansatz; Erweiterungen nur mit Nachweis, dass der
  einfache nicht reicht. Bei Review-Befunden zuerst Vereinfachung/Umfangsbegrenzung prüfen (vgl. E-92, E-94).

## E-96 (29.11.2026, Nutzer): Review-Befunde nach Eintrittswahrscheinlichkeit und Folgen gewichten
- Anlass: L1 (4 Reviews) und T5 (3 Reviews) scheiterten überwiegend an konstruierten Randfällen; Nutzer: seltene Edge Cases sind „nicht so
  schlimme Fehler“.
- **Entscheidung:** Ein Befund blockiert nur, wenn (a) er im realistischen Betrieb am Dart-PC vorkommen kann ODER (b) seine Folge ein falscher
  Treffer/falsches `SICHER`, eine übergangene Objektprüfung (Dart im Board), Verlust/Verfälschung bestätigter Spieldaten oder ein dauerhaft
  blockiertes System ist. Seltene Randfälle ohne diese Folgen werden als Restrisiko im Paketbericht/STATUS dokumentiert, nicht nachgebessert.
  Selbst eingeführte Regressionen gegenüber dem Vorstand blockieren immer.
- Umsetzung: Jeder Review-Auftrag verlangt je Befund die Einstufung „realistisch/selten“ und die Folge; der Manager entscheidet danach.
- Verworfen: jeden technisch reproduzierbaren Befund nachbessern (zu viele Runden, wachsende Komplexität, widerspricht E-95).

## E-97 (29.11.2026, Manager, E-45 nach zwei U1-Reviews): Abschlussvermerk vereinfachen
- Anlass: U1-Review 1 (Startprüfung spielte alle Altpartien nach, 10–15 s) und Review 2 (Vermerk-Nachtrag beim Serverstart bricht bei einer
  defekten Altpartie den ganzen Start ab; „Fortsetzen“-Liste weiter 11,6 s; Abschlusslogik an drei Stellen).
- **Entscheidung:** Ein einziger Vermerk je Partie: „terminal bei Sequenz N“, geschrieben in derselben Transaktion wie das Ereignis, wenn die
  Partie danach BEENDET oder ABGEBROCHEN ist. Partie gilt als abgeschlossen genau dann, wenn N = letzte Ereignissequenz (eine spätere Korrektur
  macht den Vermerk automatisch ungültig). Fehlende Vermerke werden **nicht** beim Serverstart, sondern bei Bedarf je Partie nachgetragen; eine
  nicht abspielbare Partie wird protokolliert und als „Status unklar“ geführt (Startschutz warnt, Serverstart und andere Partien bleiben nutzbar).
  Die „Fortsetzen“-Liste nutzt dieselbe Abfrage (nur offene Partien, serverseitig gefiltert).
- Verworfen: Vermerk nur für BEENDET plus SQL-Sonderregel für Abbrüche (mehrere Stellen); reiner Speicher-Cache ohne Persistenz (erster Start nach
  Neustart wieder langsam); Nachtrag beim Serverstart (Regression bei defekter Altpartie).

## E-98 (30.11.2026, Manager, E-96): U1 nach Review 3 freigegeben, einmaliger Vermerk-Nachtrag als Restrisiko
- U1-Review 3 (`.local/reviews/u1-review-3.md`, Codex `01a229cf…`) bestätigt: Befunde aus Review 1/2 behoben, Terminal-Vermerk korrekt
  (Korrektur, Rücknahme, Kopie, Schreibfehler, gleichzeitige Starts). Einziger neuer B: bei einer **Altdatenbank mit ~1.000 Partien ohne
  Vermerk** dauert der erste Zugriff einmalig ~10 s (Browser-Zeitlimit 8 s).
- Messung echte Datenbank (nur lesend, `live501pp\localdarts.db`): 17 Partien, 979 Ereignisse → Nachtrag im Millisekundenbereich; danach
  dauerhaft ~10 ms. Eintritt am Dart-PC damit ausgeschlossen, Folge höchstens eine einmalige Fehlmeldung ohne Datenverlust.
- **Entscheidung:** Restrisiko (R5/B1 Review 3) dokumentieren, keine weitere Mechanik (E-95). Manager-Tests und Merge.

## E-99 (30.11.2026, Manager, E-45/E-95 nach zwei F3.4-Reviews): F3.4 auf lokale Sicherung reduzieren
- Anlass: F3.4-Review 1 (6 B) und Review 2 (6 B) – fast alle Befunde stammen aus der inkrementellen SHA-Transferkette, der neuen
  Diagnosebereinigung und gecachten Prüfungen (Spezifikation des Managers, Festlegungen 5 und 7).
- **Entscheidung:** F3.4 umfasst nur noch: (1) lokale Generationen durch den Server (Start/täglich/vor Update) mit Vollprüfung der neuen
  Generation vor Veröffentlichung; (2) Rotation 7/4/3 und Fälligkeit mit Vollprüfung wie bisher in `backup.py` (Datenbank klein: echte DB
  17 Partien), nur `GET /api/backups` darf gespeicherte Ergebnisse anzeigen; (3) vor jeder Sicherung Platzprüfung (frei ≥ 3 × DB-Größe +
  200 MB, sonst überspringen mit `backup_failed`-Hinweis), eigene Reste bei Fehler sofort entfernen; (4) Restore-CLI mit Sperre und
  Sicherheitskopie; (5) Health/UI-Hinweis. **Externer Transfer:** `tools/Backup-Live501.ps1` bleibt wie auf der Hauptlinie (frischer Snapshot,
  Kalibrierung, Berichte, Captures, `datasets/`), nur Exitcode-Fehler (B6 Review 2) wird behoben. **Diagnosebereinigung entfällt** (es gibt
  noch keinen Produkt-Diagnoseordner; PRIV-002 später mit eigenem Paket).
- Verworfen: inkrementelle SHA-Archivkette mit Verify/Extract (E-62 bleibt Ziel, aber eigenes späteres Paket, wenn der einfache Transfer zu
  langsam wird); Bereinigung mit Schutzlisten (Löschrisiko bei frei konfigurierbaren Pfaden).

## E-100 (30.11.2026, Nutzerentscheidung): eine Codex-Session gleichzeitig, höchstens zwei Codex-Reviews je Paket
- Anlass: Codex-Wochenlimit am 30.11. erreicht (Nutzer hat einmaligen Reset selbst eingelöst); viele Reviewrunden (L1/T5/F3.4 je 4).
- **Regel:** Immer nur **eine** Codex-Session gleichzeitig (Implementierung oder Review). Höchstens **zwei** Codex-Reviews je Paket; danach
  prüft der Manager verbleibende Punkte selbst am Diff (E-96-Gewichtung) oder reduziert den Umfang (E-95). Aufträge knapp und zielgenau,
  Sol mit passendem Effort (high für kritische Implementierung/Review, sonst medium). Präzisiert E-45 (Ursachenanalyse nach zweitem
  negativem Review bleibt) und ersetzt „höchstens zwei parallele Implementierungen“ für Codex.
- Nutzerergänzung: Ist nach zwei Reviews keine Freigabe erreicht, war der Auftrag zu groß oder zu ungenau. Der Manager schärft dann den
  Auftrag nach (Umfang teilen/verkleinern, Ziel, Invarianten und Abnahmekriterien präziser) und dokumentiert die Ursache, statt weiter
  einzelne Befunde nachbessern zu lassen.
- Verworfen: zwei parallele Codex-Sessions (Limitverbrauch); unbegrenzte Reviewrunden.

## E-101 (30.11.2026, Manager, E-100/E-96): F3.9 nach zwei Reviews integriert
- Review 1 (`01a22c4b…`): B1 Doppelwurf nach Entfernen eines Bot-Darts, B2 Korrekturziffer landet nach Visitwechsel beim Menschen → Codex-Nachbesserung
  `00cdb17`/`9b37573`. Review 2: B1 behoben, B2 nur teilweise (Restziffer nach dem Wechsel).
- **Entscheidung:** Rest B2 per Manager-Fix `660cd0a` (nach Visitwechsel mit offener Ziffer werden weitere Ziffern bis 600 ms nach der letzten Taste
  verworfen); Regressionstest vor dem Fix rot, danach grün. Kein drittes Codex-Review (E-100).
- Verworfen: Tastatur während Bot-Visits ganz sperren (verhindert Korrekturen per Tastatur); Bot wartet auf UI-Zustand (Server kennt ihn nicht).

## E-102 (30.11.2026, Manager, E-96/E-100): F3.6a nach Review 1 integriert
- Review 1 (`.local/reviews/f36a-review-1.md`): B3 (eigene Regression: relatives `-CalibrationDir` nicht mehr aufgelöst) → Manager-Fix `f13f671`
  mit Regressionstest (vorher rot). Übrige Befunde gewichtet:
  - B1 (Datei zwischen Hashprüfung und Laden ersetzt) **selten** – setzt manuelles Überschreiben während des Worker-Starts voraus → Restrisiko.
  - B2 (Sicherung nimmt Zeigerziel ohne Hashprüfung) Folge nur „Sicherung enthält nicht aktive Kalibrierung“, kein Datenverlust, kein
    falscher Treffer; Zeigerwechsel im Betrieb gibt es erst mit F3.6b → dort Sicherungspfad aus dem Worker-Status ableiten.
  - W1 (Drift-Empfehlung fehlt) bewusst: Worker liefert noch keine Driftauswertung im Status; Anzeige kommt mit F3.6b.
- Kein weiteres Codex-Review (E-100: Rest per Manager-Diff).

## E-103 (30.11.2026, Manager, E-95): F3.7b vereinfacht – Releases ohne eigene venvs
- Statt je Release neue venvs aus einem Offline-Wheel-Ordner: **Release = `git archive` des Commits** nach
  `%LOCALAPPDATA%\LocalDarts\releases\<yyyyMMdd-commit>`; **gemeinsame venvs** `%LOCALAPPDATA%\LocalDarts\venv\{app,vision}`, beim ersten
  Install einmalig aus den bestehenden Repo-venvs kopiert (offline). Unterscheiden sich `requirements.txt` des neuen Releases von denen, mit
  denen die venvs gebaut wurden (Hash in `venv\requirements.sha256`), bricht Update mit Hinweis ab (manueller Schritt, selten).
- Rest wie Spezifikation: `current`-Junction, Update nur bei gestopptem Server, Pre-Update-Sicherung über F3.4
  (`--pre-update-backup`), `history.json`, Rollback = Junction zurück; bei Schemaänderung nur mit `-RestoreData` (F3.4-Restore).
  Selbsttest vor Aktivierung: Import-/Start-Smoke (`python -m localdarts.server --help` bzw. Kernmodule importieren), keine Testsuite im Release.
- Verworfen: Wheel-Ordner und venv je Release (mehr Mechanik, Paketänderungen sind selten); Testsuite im Release (Dauer, Testabhängigkeiten).

## E-104 (30.11.2026, Manager, E-66): Team-Wurfreihenfolge und Zuschnitt F3.6b
- F3.2b: Startteam rotiert je Leg (wie Einzelspiel); in jedem Leg beginnt jedes Team mit seinem ersten Spieler; Runde r
  wirft je Team Spieler `r mod Teamgröße` (1 vs 2: A1, B1, A1, B2). Einfach änderbar (`MatchConfig.player_at`).
  Verworfen: Spielerindex über Legs fortzählen (Review F3.2b B1: Leg 2 begann mit A2, für Spieler nicht nachvollziehbar).
- F3.6b geteilt (E-100, kleinere Aufträge): F3.6b1 Worker-Kommandos `calibrate`/`activate_calibration` (vision), F3.6b2 App-API/UI.
- Grenzwert „Güte ausreichend“ (CAL-010) = bestehende Fit-Grenzen in `calibration/fit.py` (Kreuzvalidierung und Trainings-RMS
  ≤ 1,5 mm, Bild-RMS ≤ 1,8 mm); Produktivkalibrierung 2026-11-06_abend liegt bei 0,55–0,68 mm Trainings-RMS (fit-report.json,
  HISTORISCH_BERICHTET). Verworfen: neue, strengere Grenze ohne Messreihe.

## E-105 (30.11.2026, Manager, E-96/E-100): F3.6b1 nach zwei Reviews integriert
- Review 1: B1/B2/W1/W2 nachgebessert (Codex `a7f1151`/`9dd92b0`). Review 2: B1, W1 behoben; W2 (gleiche ID nach Abschluss)
  per Manager-Fix mit Test (vorher rot).
- Restrisiken (selten): B2-Rest – Kamera-Wiederverbindung genau während der Aktivierung prüft die neue Generation noch mit alten
  Identitätsreferenzen (Folge: Zuordnung erst beim nächsten Generationswechsel neu geprüft); W1-Rest – Stopp unmittelbar vor dem
  Umbenennen hinterlässt einen vollständigen, nicht aktivierten Ordner ohne Ergebnisnachricht. Beides ohne falsche Treffer.

## E-106 (30.11.2026, Manager, E-96/E-100): F3.6b2 nach zwei Reviews integriert
- Review 1: B1 (Spielstart während Kalibrierung) und B2 (Aktivierung beliebiger Ordner per API) nachgebessert (`a265f4a`/`672c2b5`);
  Review 2: B2 behoben, B1 bewusst so: nach dem Timeout (600 s) ist Binden wieder erlaubt, der Worker pausiert die Erkennung bis
  Fit-Ende (keine falschen Treffer, nur Pause).
- Restrisiken (selten): Worker antwortet nicht → Spielstart bis 600 s gesperrt (Worker-Ende setzt sofort `failed`); späte
  Aktivierungsantwort nach Timeout → Zeiger gewechselt, Auftrag `failed`, kein „Zurück“-Ziel gemerkt (R1).
- Merge `6c597d1`.

## E-107 (30.11.2026, Manager, E-96/E-100): F3.5b1 nach einem Review plus Manager-Diff integriert
- Review 1: B1 (Broadcast nur wegen Messwerten), W1 (eingefrorener Stream zählte nicht als Aussetzer), R1 (Bericht bei defekter
  Zuordnungsdatei) nachgebessert (`81531e3`/`bbfabaf`), Prüfung per Manager-Diff statt zweitem Review (kleine, lokal prüfbare Fixes).
- Restrisiko B2: Zuordnungsdatei wird synchron bei Neuzuordnung geschrieben (wenige hundert Byte); langsamer Datenträger kann die
  Sperrmeldung minimal verzögern. Verworfen: Hintergrundschreiben (mehr Mechanik, Nutzen gering).
- F3.5b geteilt: DET-008 (Capture-Schalter in der UI) folgt als F3.5b2. Merge `4c7785a`.

## E-108 (30.11.2026, Nutzerauftrag): Oberfläche überarbeiten (U2) und Fortschritts-Checkliste im Bericht
- Nutzer: Browser-Darstellung intuitiv, wenige unnötige Klicks, Stil zunächst nach Apples Designprinzipien; Bericht mit Checkliste
  (erledigt abgehakt, Rest bis Fertigstellung) im gleichen Design wie die Oberfläche.
- Umsetzung: Paket U2 (`docs/pakete/U2-ui-design.md`) nach F3.5b2; U2a Stil (CSS-Tokens, Komponenten, ohne DOM-/Testbruch) mit
  Klickpfad-Analyse, U2b Klickreduktion. Klasse normal (UI), Spiel-/Buchungslogik unangetastet.
- Verworfen: Framework/Build-Kette oder UI-Bibliothek (Leitplanke Vanilla-JS ohne Build, offline); Webfonts (offline, Lizenz).

## E-109 (30.11.2026, Manager): F3.5b2 Diagnoseaufnahmen per Schalter (DET-008)
- Standard aus, wirkt ab nächstem Bind; Bestätigungs-/Testmodus erzwingt Captures sofort per eigener Worker-Nachricht `captures`
  **ohne** neue Bindung (Review 1 B1/B3: Neubinden verwarf ungebuchte Darts und brach Leerbildprüfung ab). Alte Bridge ohne Feld → an.
- Restrisiko B2 (selten): Bindungswechsel zwischen Bildabruf und Auswertung kann eine Mehrdeutigkeit ohne Capture buchen lassen.
- Nebenbei behoben: Leg-Zeitstatistik nach Korrektur eines Siegwurfs. Review 2 FREIGABE ja. Merge `10f4146`.

## E-110 (30.11.2026, Nutzer): Hardwaretest HW2 am 02.12.2026 abends
- Umfang: Kalibrierung Echtlauf, Autostart/Update auf dem Dell, Live-Test 2 (feste Prüfmenge, Latenz, Leerbild, Korrektur, Offline),
  optional unbeaufsichtigter Dauerbetrieb; ca. 1,5–2 h am Board. Bis dahin weiter implementieren, Hardwarerelevantes mitaufnehmen.
- Vorbereitung: `docs/pakete/HW2-testsitzung.md` + Startskript nach HW1-Muster, Hauptlinie vorher vollständig grün.

## E-111 (30.11.2026, Nutzer): Spielmodi modular
- Nutzer: weitere Modi so modular, dass neue Modi ergänzt und bestehende geändert/erweitert werden können. Umsetzung als Modulstruktur in
  `docs/pakete/F3.10-spielmodi.md` (ein Modul je Modus, Registry, generische Server-/UI-Beschreibung, Versionierung, Vertragstests).
- F3.10a-Erstfassung (Count Up in `scoring.py`) wird vor Review auf diese Struktur umgestellt.
- Verworfen: Plugin-Laden zur Laufzeit aus beliebigen Ordnern (Sicherheit/Komplexität, kein Bedarf).

## E-112 (30.11.2026, Nutzer-Rückmeldung zur Oberfläche): Paket U3 Produktreife vor HW2
- Rückmeldung: wirkt wie Beta; Übersichtsseite fehlt; Kalibrierwerte erklären; Beenden-Knopf; Spielseite zu sehr Testversion.
- Umsetzung `docs/pakete/U3-produktreife.md`: U3a Übersicht + Beenden, U3b Spielseite mit Service-Bereich und Klartext-Status,
  U3c Kalibrierung erklärt. Reihenfolge: nach F3.10a, vor HW2 (02.12.), damit in HW2 mitgetestet.
- Beenden für alle verbundenen Geräte mit Bestätigung (Haushaltsnetz, gleiche Schutzregel wie übrige schreibende APIs). Verworfen:
  nur vom lokalen Rechner (Bedienung am TV erfolgt oft per Handy).

## E-113 (01.12.2026, Manager, E-100): F3.10a nach zwei Reviews mit Manager-Fix integriert
- Review 2 B2 (realistisch): leere Schlussaufnahme ließ nach Spielende keinen Dart zur Korrektur wählen → Manager-Fix `logic.js`: nach Spielende
  letzte Aufnahme mit Darts anzeigen (Node-Test vorher rot), Server-Test Korrektur über leere Schlussaufnahme.
- Wie X01 (bestehendes Verhalten, Restrisiko): nach Serverneustart keine Korrektur beendeter Partien; nur letzte Aufnahme wählbar.
- Merge `8bdf461`. Count Up bleibt „Vorschau“ bis zur Regelfreigabe durch den Nutzer (`docs/regeln/count-up.md`).

## E-114 (01.12.2026, Manager): F3.10b1 integriert, Bob's 27 ohne Kerneingriff
- Review 1 B1: Kern-Reconcile für Ausscheiden löschte fremde Aufnahmen → Kernänderung zurückgenommen; Ziel je eigener Aufnahmezahl,
  Ausgeschiedene bleiben in der Reihenfolge (ein Tipp zum Weitergeben). Verworfen: generischer „Folgen“-Mechanismus im Kern (fehleranfällig).
- Review 2 B2 (gespeicherte Partien der Erstfassung `6792908` mit anderer Zählweise) entfällt: Erstfassung nie integriert/genutzt, keine Daten.
  Grundsatz bleibt: nach Integration Regeländerung nur mit neuer `rules_version`.
- Merge `eeae584`; Modi als Vorschau bis Nutzerfreigabe.

## E-115 (01.12.2026, Manager, E-96): F3.10b2 integriert
- Codex `9f23d72`/`b0f01ae`/`cab6288` (Session `01a22fd3-24a7-7230-a8b2-1078b61ae2da`), Kern/X01 bytegleich; Review 1 (`01a22fdf-ffc8-7261-9d07-0219648ed250`)
  nur B1: Korrektur eines früheren 121-Versuchs wertet spätere Versuche gegen das neue Ziel um (ohne Konfliktmeldung).
- Als Restrisiko angenommen: in der UI ist nur die letzte Aufnahme korrigierbar (E-113), B1 nur per direkter API erreichbar; Neuberechnung
  späterer Aufnahmen entspricht X01. Verworfen: Konfliktmechanismus je Modus (Kerneingriff, vgl. E-114).
- Merge `3529bf0`; alle vier Modi „Vorschau“ bis Regelfreigabe.

## E-116 (01.12.2026, Manager, E-96): F3.10c1 Cricket integriert
- Codex `ce1d377`/`2acafb9`/`7217afc` (Session `01a22fe3-313c-7ec1-bf45-80e0c2eadb2c`), Kern/X01 bytegleich, generische Servervalidierung vor Ersetzen.
- Review 1 (`01a22ff5-0cae-70b2-8861-353037606740`): B1 Korrektur nach Limit-Ende öffnet letzte Aufnahme zur erneuten Bestätigung → gewolltes, im
  Regelblatt beschriebenes Verhalten wie Count Up (kein Datenverlust). W1 Cut-Throat gleichzeitige Sieger → Regel „erster in Wurfreihenfolge“ im
  Regelblatt ergänzt (`0e0b471`, zur Nutzerfreigabe).
- Merge `7c0e825`; Varianten Tactics/Hidden/Random folgen als F3.10c2.

## E-117 (01.12.2026, Manager, E-96): F3.10c2 Cricket Tactics/Random/Hidden integriert
- Codex `d93f8a0`/`c740fdc` (Session `01a22ff8-000e-73f2-9e7e-1049a1ca1385`); Review 1 (`01a23005-5934-7fe1-bce4-19db87b34849`) nur B1: Hidden-Zielset
  aus öffentlicher Match-ID per SHA-256 berechenbar. Als Restrisiko angenommen (lokales Heimspiel, Aufwand bewusster Manipulation; kein Daten-/
  Buchungsfehler). Verworfen: geheimer Seed im Match (Kern-/Ereignisänderung, E-114).
- Merge `3ddadf4`; Varianten „Vorschau“ bis Regelfreigabe.

## E-118 (01.12.2026, Manager): F3.10d Übungen integriert, Profilvalidierung korrigiert
- Codex `5711526`/`f3cf9ec` (Session `01a23008-250f-7661-a903-bbfc37d87d39`); Review 1 (`01a230a5-7868-7300-9a9e-f6b1b78beed8`) B1: Profilwerte anderer
  Modi (z. B. `rounds` 1–4 aus Count Up/Highscore) wurden gegen das zuletzt registrierte Feld (Cricket ≥ 5) geprüft → Moduswechsel im Profil abgelehnt.
  Fehler bestand seit F3.10c1 auf der Hauptlinie.
- Manager-Fix `facd973` (Test vorher rot): Fremdwerte gelten, wenn irgendein Modus sie unter diesem Feldnamen zulässt; eigene Felder streng.
  Profil-, Modus-, Vertrags- und Profil-Browsertests grün (519 + 21).
- Merge `b10dd8a`; Modi „Vorschau“.

## E-119 (01.12.2026, Manager): F3.10e1 Partyspiele Teil 1 integriert
- Codex `ee6d7ed`/`d3d9913` (Session `01a230ab-b8ac-73f1-b17f-521e79b34076`); Review 1 (`01a230b6-839e-7e83-a52e-cd1f600f9a7b`) FREIGABE ja.
- Spielerzahl bleibt 1–4 (Kerngrenze `config.py`); 5–8 Spieler für Partyspiele als eigenes späteres Kernpaket (nur mit Review), nicht im Modus.
- Merge `fa61bc9`; Shanghai, Halve-It, Bermuda „Vorschau“.

## E-120 (01.12.2026, Manager, E-96): F3.10e2 Partyspiele Teil 2 integriert
- Codex `210382b`/`0c8ab16` (Session `01a230b9-d021-7ed2-94e1-410834b9b79f`); Review 1 (`01a230c5-4065-7c53-a331-0fc444111b6b`) nein:
  B1 rückwirkender Sieg öffnet Schlussaufnahme zur erneuten Bestätigung → angenommen wie E-116 (kein Datenverlust, in UI nur letzte Aufnahme korrigierbar);
  W1 Bust-Dartzählung in Statistik → behoben `ccc97e7`/`11e3f48` (Test vorher rot), Manager-Diff; R1 bestehende Einschränkung nach Neustart.
- Merge `d917c06`; Killer, Gotcha, Elimination „Vorschau“. Partyspiele (MODE-005) damit vollständig.

## E-121 (01.12.2026, Manager): F3.10f Ausbullen manuell integriert
- Codex `57555e5`/`a11b223` (Session `01a230ca-a7a4-70a1-b3bc-9f3cd5a3f0a0`), Klasse normal: Node 507, Edge Product 16/Profiles 10/UI-Flows 18/Viewport 19; Manager-Diff.
- Nur UI: ermittelte Startreihenfolge geht als Aufstellung an die bestehende API; Kern/Ereignisse unverändert. „Mit Profilregeln“ nutzt das Profil des
  Startspielers nach Ausbullen (folgerichtig, Regelblatt `ausbullen.md` zur Freigabe). Automatisches Ausbullen erst nach Positionsreferenz (RULE-004).
- Merge `16ef8b1`.

## E-122 (01.12.2026, Manager, E-96/E-100): F3.10g Turnier integriert, Schema 4
- Codex `ba8a248`…`caa7a11`, Nachbesserung `097f079`/`f7a278b` (Session `01a230d4-7940-7af0-8214-533c83b14eb9`). Schema 3→4 additiv (Tabellen
  `tournaments`, `tournament_log`, append-only Trigger); Rollback über `Update-LocalDarts.ps1 -RestoreData` (Review geprüft).
- Review 1 (`01a230f1-9aeb-7440-b01b-06f32077a450`) B1/B2/W1 behoben. Review 2 (`01a230fd-a450-7eb0-ae2e-a170180416fb`): neuer B2 (Turniere der
  Erstfassung mit Unicode-Leernamen) entfällt – Erstfassung nie integriert, keine Daten (wie E-114). B1-Rest: nach Turnierabbruch Korrektur der zuletzt
  gestarteten Partie nur bis Neustart möglich – Restrisiko, entspricht bestehender Neustartsperre. R1 (extern veränderte Daten) Restrisiko.
- Merge `b7ca02e`; Turnier „Vorschau“, Regelblatt `turnier.md` zur Freigabe.

## E-123 (01.12.2026, Manager): F3.10h1 Spielerstatistik integriert
- Codex `8335816`/`ad81a94` (Session `01a23116-912f-70d3-ad3a-417fd7baccd1`, nach 5h-Limit fortgesetzt), Klasse normal (nur lesende Auswertung,
  kein Schema): Manager-Diff + Tests (Profile/Migration/Statistik 119 grün; Codex: Edge 16/18/19/1, Node 507, 200 Partien < 1 s).
- Testkorrekturen nach Test-Commit geprüft: handgerechneter Average bis 170 war falsch (135,6 = 3·452/10), Modus-ID, boolesche DOM-Abfragen – fachlich korrekt.
- Formeln `docs/regeln/statistik.md` Vorschau (Formel-Gate STAT-003/005/006). Offen F3.10h2: Trainingsziele/-pläne (STAT-009, MODE-010).
- Merge `897bfb4`.

## E-124 (01.12.2026, Manager, E-100): F3.10i1 Arcade integriert
- Codex `129e89a`/`c77215a`, Nachbesserung `20efd09`/`8b050cf`/`801a6cb` (Session `01a231bb-79df-72f0-afed-bc94c05a8fad`). Lizenz dartscore MIT
  (© 2026 Alexander Bartholomäi), nur Spielidee übernommen, eigenständig umgesetzt (Review-Stichprobe ohne Fremdcode), Herkunft in den Regelblättern.
- Review 1 (`01a231cc-b16b-7150-8640-3f5316c51473`) B1/B2 (gemeinsame Anzeige) behoben, statt Review 2 Manager-Diff + Tests (Node 510, Korrektur-Edge/-Tests
  120, Codex Arcade 34, Produkt/UI-Flows 18/18): `editableDart` erlaubt nach Spielende die angezeigte letzte Aufnahme mit Darts; Server prüft weiter.
- Positionskorrektur kann Arcade-Sieger nach Ende ändern (regelgemäß, konsistent in Persistenz/Bericht/Statistik; Arcade nicht turnierfähig). R1 = E-113.
- Merge `4b2ad33`. MODE-008 (neue Arcade-Spiele) bleibt späteres Paket (KANN).

## E-125 (01.12.2026, Manager, E-96): F3.10h2 Trainingsverlauf und Ziele integriert
- Codex `2238c15`/`315b972` (Session `01a231d8-4bb0-7493-ba15-9c0fffdd23bc`): Verlauf aus Ereignisspeicher, Ziele in Profilpräferenzen (Schema 4 bleibt).
- Review 1 (`01a231e4-b577-71b1-af6e-ecf843612e9a`) nein: B1 Rollback auf eine Version mit Schema 4 **ohne** Ziele würde Profiländerungen blockieren.
  Entfällt praktisch: produktive Daten sind Schema 3 (Live-DB unverändert), Schema 4 und Ziele kommen nur gemeinsam in die nächste Auslieferung; Rollback
  geht damit immer über `-RestoreData` auf den Stand vor Schema 4. **Bedingung:** keine Auslieferung eines Stands zwischen `b7ca02e` und diesem Merge.
  W1 (kombinierter Test Ziel + Moduswechsel/Spielstart) als Restrisiko; Spielstart übernimmt nur Felder des Regelmodus.
- Merge `cbfc7c7`.

## E-126 (01.12.2026, Manager, E-100): F3.10i2 Ghost-Bot integriert
- Codex `6438a4e`/`4d8aae9`, Nachbesserung `bb35567`/`afe877b` (Session `01a23208-a988-7941-af7e-47f91e0b5874`). Nur X01; bis 5 beste gewonnene
  Einzel-Legs (gleiche Start-/In-/Out-Regel, korrigierter Stand) werden in die Match-Konfiguration eingefroren; Seed-Bots ereignisgleich.
- Review 1 (`01a23217-a4d1-7d10-b482-9f16419ceb1d`) B1 Teamquelle, W1 Grenzen behoben (Suche ≤ 200 jüngste beendete Partien, ≤ 5 Legs × 60 Darts/60 Aufnahmen);
  statt Review 2 Manager-Diff. R1 (manipulierte Konfiguration → Fehlwürfe) Restrisiko.
- Merge `57dec42`. Damit F3.10 bis auf MODE-008 (neue Arcade-Spiele, KANN) und 5–8 Spieler vollständig als Vorschau.

## E-127 (01.12.2026, Manager, E-95): 5–8 Spieler und inkrementelles Backup nicht umsetzen, solange kein Bedarf
- 5–8 Spieler: keine Anforderung (Katalog GAME/PROFILE: 1–4 Spieler; Turnier 4–8 Teilnehmer ist bereits über Einzelpartien gelöst). Kernänderung an
  `config.py`/Zustandsmaschine wäre kritisch ohne Nutzen → entfällt bis zu ausdrücklichem Wunsch.
- Inkrementelles Backup (E-62/E-99): Sicherungen derzeit 26 MB, Vollsicherung schnell genug; E-99-Bedingung „wenn der einfache Transfer zu langsam
  wird“ nicht erfüllt → zurückgestellt.
- Verbleibend Software: F3.8 Touch-Ziele Kopfzeile, Regelblatt-Freigabepaket für den Nutzer; danach HW2/Phase 4.

## E-128 (01.12.2026, Manager): F3.8d Touch-Ziele integriert
- Codex `22e1c99`/`058297d`/`3a82b33` (nur CSS, Klasse normal, Manager-Diff): bei `pointer: coarse` oder ≤ 600 px alle Bedienelemente ≥ 44×44 CSS-px (Apple HIG);
  Edge-Messung 390×844/1080×1920 ohne Überlappung/Querscrollen; 1920×1080 alle 339 Zielgrößen in 22 Zuständen unverändert. Ausnahme SVG-Dartmarker (Dartfelder
  bieten dieselbe Korrektur). Seriell grün: Node 510, Static 28, Security 86, Viewport 22, Produkt 18, UI-Flows 18, Korrektur 56.
- Merge `a650d7c`. Damit F3.8 vollständig; Softwarepakete bis auf Freigaben und Hardware (HW2/Phase 4) abgeschlossen.

## E-129 (01.12.2026, Nutzer): Startreihenfolge, automatisches Ausbullen, mehr Spieler, Turnier-Baukasten freigegeben
- Pakete A (Reihenfolge wählbar), B (automatisches Ausbullen), C (mehr Spieler), D1–D3 (Turnier-Baukasten, Swiss,
  Double Elimination) freigegeben; Priorität A → B → C → D. Spezifikation `docs/pakete/F3.11-reihenfolge-ausbullen-spieler-turnier.md`.
- Ausbullen: nicht korrigierte Position gilt beim Ziehen als bestätigt (Nutzer), Bull vor Outer Bull, gleicher Ring → Nachwurf, < 3 mm Gleichstand.
- Obergrenze 100 Spieler je Partie (C1) und 100 Turnierteilnehmer (Anmerkung überholt D1q 3–16); Grund: keine fachliche
  Grenze, nur Eingabeschutz. Verworfen: 8 (Anzeige-Grenze, Nutzer will Liste/Rotation stattdessen).
- Swiss nach LoL-Worlds-Art (Bilanzgruppen, W/L-Schwellen). Mehrere Boards/Zeitplan nur als Idee (Spezifikation „Ideen für später“).
- Ersetzt E-127 (5–8 Spieler entfällt). Merge nach HW2.

## E-130 (01.12.2026, Manager auf Nutzerfrage): F3.11 vor HW2 teilweise integrieren
- A (nur UI, Manager-Diff, Edge 83/83) jetzt gemergt `e268d53`. B nur bei Review ohne schweren Befund und grünen App-/Vision-Suiten bis Mi 02.12. 12:00,
  dann optionaler HW2-Punkt C11 (Ausbullen mit Kamera, grobe Plausibilität; Messschieber-Abnahme RULE-004 später). C/D nach HW2. Prüfmenge HW2 Teil B unverändert.
- Verworfen: alles vor HW2 (zu wenig Prüfzeit), nichts vor HW2 (Nutzer möchte mittesten).

## E-131 (01.12.2026, Manager): F3.11 B nicht vor HW2
- Review 2 (`01a232e5-ded7-7e82-a890-52df749c9a11`): B1/B2 behoben, neue Blocker B3 (Kalibriersperre trifft reine Positionskorrektur beendeter X01) und
  B4 (Ausbullen-Start löscht Bot-Zuordnung einer beendeten X01-Partie). Beide berühren X01/Live-501. Nach zwei negativen Reviews (E-45/E-100) kein
  Risiko für HW2: B bleibt auf dem Branch, Nachbesserung B3/B4 mit Regressionstests, danach Manager-Diff und Merge nach HW2. HW2 testet A, nicht B.
- Verworfen: B mit Restfehlern vor HW2 mergen (Gefahr für Live-501-Prüfung).

## E-132 (01.12.2026, Nutzer): D1+ freigegeben inkl. Handicap; X01 freier Startwert je Spieler
- Paket X: X01-Startwert frei 2–9999, optional je Spieler/Team verschieden (Standard gleich); Turnier nutzt es manuell. Reihenfolge A → B → C → X → D.
- Manager-Festlegungen: Bereich 2–9999 (Double-Out-Minimum), Eingabe eingeklappt, keine Automatik aus Average (E-95).
- Nachtrag Nutzer 01.12.: Bereich jede ganze Zahl 2–100001 (statt 9999; Obergrenze auf 1 endend, „Dart-Charakter“).

## E-133 (02.12.2026, Nutzer): Alle 33 Regelblätter freigegeben
- Freigabe auf Stand `70f867d` über `.local/berichte/Regelblaetter-Freigabe.html`: alle 33 Blätter FREIGEGEBEN (x01, ausbullen, 13 Training,
  7 Cricket, 6 Party, 2 Arcade, turnier, ghost-bot, statistik). Nutzer behält sich spätere Anpassungen/Ergänzungen vor.
- Später beschlossene Änderungen bleiben gültig und gehen vor: X01 freier Startwert/Handicap (E-132), Ausbullen mit Kamera (E-129/E-131),
  Startreihenfolge (E-129/E-130), Spielerzahl (E-129), Turnier-Baukasten (E-129/E-132). Deren Regelblätter werden mit den Paketen fortgeschrieben.
- Folgearbeit nach HW2 (Paket R, Klasse normal): Modusstatus `vorschau` → `freigegeben` in den ModeSpecs, „(Vorschau)“-Hinweise und
  „Bis zur Nutzerfreigabe…“-Sätze in `docs/regeln/` anpassen, betroffene Tests. Nicht vor HW2 (Hauptlinie eingefroren). Ausnahme: der neue
  Kamera-Ausbullen-Modus bleibt Vorschau bis zur Messabnahme RULE-004.
- Umgesetzt 03.12.2026 (Paket R): alle ModeSpecs außer `bull-off-v1` auf `freigegeben`, Regelblätter mit Freigabevermerk; Vorschau-Abzeichen folgen dem Serverstatus. MODE-008 (KANN) bleibt offen.

## E-134 (02.12.2026, Nutzer): HW2-Umfang angepasst; Autostart zurückgestellt
- Handytests B6/C7 gestrichen (derzeit unwichtig). Teil D (Autostart/Update) verschoben; Autostart gilt als überflüssig, solange die
  Desktop-Verknüpfung zuverlässig startet. C2/C3/C8 bewusst übersprungen. Prüfmenge Teil B nur grob in Zielrichtung geworfen (Bericht vermerkt).
- Verworfen: Autostart weiter als HW-Abnahmepunkt führen (kein Nutzen für den Nutzer derzeit).

## E-135 (02.12.2026, Nutzer): Keine „sicher/unsicher“-Anzeige im Spiel; F-08 präzisiert
- Im Spiel wird keine Qualitätskennzeichnung mehr angezeigt (kein Text, kein Marker-Unterschied). Der Spieler sieht jeden Treffer in Score und
  virtuellem Board und korrigiert bei Bedarf per Klick. F-08 gilt damit als erfüllt durch sichtbare Position + einfache Korrektur; keine stille Falschbuchung bleibt Pflicht.
- Intern bleibt die Qualität erhalten (Journal, Captures, Auswertung, Testmodus, Service-Bereich).
- Ausnahme bleibt: nicht erkannter Dart, Sperre oder Fehlerzustand → immer klarer Hinweis mit nächstem Schritt (kein Qualitätsetikett, sondern Handlungszustand).
- Folgen: Paket K2 (Qualitätslogik) entfällt als kritisches Paket; Anzeigeentfernung wird Teil von U-Neu; Veto-Feinabstimmung nur noch optional für interne Statistik.
- Grund: HW2 73/75 `UNSICHER` bei 62/66 automatisch korrekt – Markierung ohne Aussagekraft; Buchung war ohnehin identisch.
- Verworfen: Logik neu abstimmen und Anzeige behalten (kein Nutzen für den Spieler); Status ganz entfernen (verliert Entwicklungsmessgröße).

## E-136 (02.12.2026, Nutzer + Manager): Leerbild automatisch (K1); Arbeitsauftrag bis Prototyp
- Nutzer: Leerbild beim Spielstart automatisch; nur bei erkanntem Dart/Fremdkörper Meldung „entfernen“ – so viel wie möglich automatisch.
  Nach Worker-Neustart nie stilles Verwerfen (HW2 B5).
- Manager-Umsetzung (ändert E-63 für den Normalfall): Die Leer-Referenz wird **automatisch** übernommen, wenn Frische, Identität, Ruhe und
  **Objektveto** bestehen und **kein Durchgang mit aktiven (nicht entnommenen) Darts** gebunden ist (Spielstart, nach abgeschlossener Entnahme).
  Bei Veto: Klartext „Objekt erkannt (Kamera …) – bitte entfernen“, danach erneuter automatischer Versuch. Nach Neustart **mit** aktiven Darts
  im Durchgang (B5-Fall) bleibt eine Ein-Tipp-Bestätigung nach dem Ziehen (Restrisiko E-63: Veto übersieht dünne Strukturen); Zustand und
  Aufforderung sind immer sichtbar, verworfene Darts erzeugen immer einen Hinweis. Meldetexte nennen die Ursache (Licht, Neustart, Objekt).
- Nachtrag 02.12. (Nutzer: Priorität „möglichst alles automatisch ohne Eingaben“): Auch nach Neustart mit aktiven Darts automatisch –
  Hinweis „Erkennung neu gestartet – bitte Darts ziehen“, Übernahme erst wenn Objektveto frei; manueller Knopf bleibt Rückfall.
  Restrisiko E-63 (dünne Restobjekte) vom Nutzer ausdrücklich akzeptiert (02.12.), Nachmessung im nächsten HW-Test.
- Klasse kritisch: Tests zuerst, unabhängiges Review in getrennter Session. Bestätigung per Replay/Tests; Hardwarebestätigung im nächsten HW-Test.
- Arbeitsauftrag Nutzer: Reihenfolge K1 → F3.11 B (B3/B4) → klickbarer Entwurf U-Neu, danach Pause mit Bericht + Prototyp im Browser.
  Claude-Subagenten erlaubt, höchstens 2 parallel (E-77-Modellwahl); Codex gesperrt bis 07.12.
- Verworfen: vollautomatisch auch mit aktiven Darts im Durchgang (E-63-Messung: 26/248 synthetische Restobjekte übersehen);
  weiter immer manuell (Nutzerwunsch).
- Umsetzungsdetails K1 (Opus-Subagent, Manager übernimmt): Worker startet nach 8 s Einregeln selbst `reference_recapture` (Versuche `auto-<n>`,
  alle Prüfungen inkl. Objektveto), Retry 3 s nach Fehlschlag (nicht während laufender Maske/Veto); jede `status`-Zeile trägt `reference`
  (`confirmed` bzw. `cause`/`message`: einregeln, pruefen, objekt, licht, warten, manuell); neue Zeile `dart_discarded{binding,reason}` →
  Bridge `notice="dart_verworfen"`; `--manual-reference` schaltet die Automatik ab (Testumgebung standardmäßig manuell, K1-Tests mit Automatik);
  manuelle Aufnahme hat Vorrang vor einem laufenden Auto-Versuch; Auto-Übernahme mit aktiven Darts schützt den Durchgang (P1.4/E-78).
  Verworfen: bei `referenz_veraltet` automatisch neu aufnehmen (Neuaufnahme bei bestätigter Referenz im laufenden Spiel liegt außerhalb K1) –
  stattdessen Text „bitte kurz warten …“. Restrisiko: Dart während eines Auto-Versuchs → Versuch scheitert, Dart als verworfen gemeldet.

## E-137 (02.12.2026, Nutzer + Manager): Entwurf U-Neu freigegeben; Gestaltungsregeln verbindlich; Nachtarbeit bis 03.12. 9 Uhr
- Nutzer: Grunddesign und Hochkant-Layout passen. Änderungswünsche: Profile/Statistik deutlich mehr Kennzahlen, Zeitraumwahl,
  Spielervergleich gesamt und Head-to-Head, Achsenbeschriftung im Average-Verlauf, Zurück führt zur vorherigen Seite (nicht zum
  zuletzt gewählten Profil); kein großer „Spiel starten“-Knopf ohne eigene Funktion, Modi nach Kategorien; Spielansicht mit
  Legs/Sets bei „Best of“, Korrektur per Pfeiltasten. Gestaltungsregeln dokumentieren → `docs/DESIGN.md` (verbindlich).
- Freigabe: selbstständig weiterarbeiten, bis 2 passende Claude-Subagenten parallel, bis 03.12.2026 9:00; dann laufende Arbeiten
  abschließen, Stand sichern, Bericht.
- Manager-Umsetzung: Neue Oberfläche parallel zur alten unter eigener Adresse (Fundament Server/Regeln/Logikmodule bleibt),
  Bildschirm für Bildschirm; Umschalten erst bei Funktionsgleichheit. Statistik-Erweiterung serverseitig aus dem Ereignisverlauf
  (STAT-010, Formeln `08_Statistikformeln_und_weitere_Defaults.md`), getrennt von der UI. Prüfklasse UI/Statistik normal
  (Tests + Manager-Diff); Buchungswege bleiben serverseitig abgesichert.
- Verworfen: alte Oberfläche weiter flicken (E-45, strukturelle Befunde); Framework/Build einführen (Leitplanken).
- STAT2 (Nachtrag 03.12., Manager): Statistik-Erweiterung rein ableitend aus dem Ereignisverlauf, keine Schema-Änderung (STAT-010).
  `period=all|365d|90d|30d|7d` (Server-Uhr, Bezug Matchende UTC) schließt `from/to` aus (422). Head-to-Head nur Spiele mit beiden
  Profilen in verschiedenen Teams; Bots/Ghosts ausgeschlossen, Bot-Spiele in Profilstatistik gezählt und mit `matches_vs_bots`
  gekennzeichnet. Quoten ohne Nenner `null` statt 0 %. Erweiterte Kennzahlen vorerst nur X01. Verworfen: persistierte Statistiktabellen
  (Integrität/Neuberechenbarkeit); Cache erst bei gemessenem Bedarf.
- K1b (Nachtrag 03.12., Manager nach unabhängigem Review „Freigabe mit Auflagen“): Backoff 3/6/10 s bei Ablehnungen in Folge,
  Rücksetzen auf 3 s durch Bildänderung (Stichprobe), neue Marke, Licht-/Bewegungsablehnung; Nutzeraufnahme wartet auf laufende
  Vorprüfung statt abzulehnen, Neustarthinweis erst ab 8 s Thread-Alter. Jeder Nutzerauftrag (auch sofort abgelehnte) setzt
  `_leer_binding` zurück – **bewusst**: Folge ist höchstens ein zusätzliches, wahres `LEER referenz_bestaetigt` unter derselben Marke.
  Deckel 10 s beibehalten (Review: 20 s halbiert Last nur noch, verdoppelt Wartezeit bei versagender Änderungserkennung); Nachmessung
  CPU bei steckendem Dart im nächsten HW-Test. Verworfen: fester längerer Abstand; freundliche Ablehnung statt Warten; zwei Vetos parallel.
- **Nachtrag U-Neu Teil 2–4 (Manager, 03.12. nachts, normal/Manager-Diff):** Ausbullen ohne Kamera als Setup-Blatt; Turnierpartien
  ohne „Revanche“, stattdessen „Zum Turnierbaum“; Cricket-Marks aus `presentation.cards.detail`; „Sicherung jetzt anlegen“ als eigener
  Endpunkt `POST /api/backups/now` (Grund `manual`, unterliegt der normalen Rotation – Schutz vor Rotation ist Nutzerfrage);
  `cpu_percent` = Anteil am Gesamtsystem (÷ `os.cpu_count()`, max. 100 %). Teil 3: eigener localStorage-Schlüssel
  `localdarts.neu.bullOffSetup.v1`; Bestätigungsmodus/Test/Diagnose unter System › Service; Rückfall-Link zur alten UI nur dort;
  Zahlenfeld bleibt weg (DESIGN.md); Profilverwaltung (anlegen/archivieren) in der neuen UI. Teil 4: Ausbullen-Partien bleiben im
  Spielverlauf, beschriftet „Ausbullen“, Ergebnisseite zeigt Rangfolge; `GET /api/matches` liefert additiv `rules_version`;
  Anzeigeoptionen unter System › Service (Schlüssel `localdarts.display.v1` mit alter UI geteilt); Leerbild-Bereich nur bei Bedarf
  (Beweislage `leerbild_bestaetigen`/`referenz_veraltet`, Live-Hinweis, Board unbekannt, laufende/fehlgeschlagene Aufnahme);
  Heatmap am Spielende nur X01 (andere Modi liefern keine Positionen in `/stats`); Balken ohne Inline-Style (`<progress>`, CSP-Test).
  Verworfen: Ausbullen-Partien ausfiltern (Nutzer fände sie nicht wieder); neuer System-Tab „Anzeige“ (Tab-Liste per Test fixiert).

## E-138 (03.12.2026, Nutzer): Codex wieder verfügbar; Claude-Subagenten beendet; Ziel vollständige Fertigstellung
- Laufender Claude-Subagent beendet Paket C und übergibt; danach **keine neuen Claude-Subagenten**. Implementierung und unabhängige
  Reviews über Codex: Standard **Sol, Effort medium**; high nur begründet (schwierige Zustandslogik, Erkennung, sicherheitskritische
  Ursachenanalyse) und kurz dokumentieren. Max. eine Codex-Session gleichzeitig; Implementierung und Review nacheinander in getrennten
  frischen Sessions; max. zwei Reviewrunden je Ansatz, danach Manager-Ursachenanalyse/Neuansatz statt dritter Patchrunde (E-45/E-100).
  Ressourcenintensive Tests und Codex seriell. Bei erneuter Codex-Sperre keine Ersatzimplementierung durch Claude-Subagenten.
- Reihenfolge: C (Codex-Review, Tests, Integration) → volle ressourcenschonende Regression → X → D → übrige Pflichtfunktionen.
  Zwei bekannte instabile App-Tests untersuchen (nicht als bestanden werten). `/neu` weiter prüfen; `/` nicht ohne Nutzerentscheidung
  ersetzen. HW3 vorbereiten, Durchführung erst nach Bereitschaftsmeldung.
- **Manuelle Sicherungen:** Entscheidung über Ausnahme von der Rotation bleibt beim Nutzer; **bis dahin dürfen manuell angelegte
  Sicherungen nicht automatisch gelöscht oder überschrieben werden** (Umsetzung als Datenintegritäts-Paket, kritisch).
- Frühere Entscheidungen (z. B. Autostart) nicht ohne neue sachliche Grundlage wieder aufrollen. `/handoff` löst nur der Nutzer aus.
- **Nachtrag E-138 BK1 (Manager, 03.12.):** `manual` geschützt in Rotation, Restore und Rückbau, belegt keinen Rotationsplatz; Kollision → Suffix.
  Codex-Review `bk1-review-1` KEINE FREIGABE wegen Rollback auf eine Release-Version vor BK1 (deren Rotation kennt den Schutz nicht) → vom
  Manager als Restrisiko akzeptiert (E-96: alter Code nicht änderbar; Update/Rollback-Ablauf zurückgestellt; tritt höchstens beim ersten Rollback
  über BK1 hinweg auf). Weiteres Restrisiko: Restore-Quelle mit eingebetteter manueller Generation kann nach Abbruch den Rückbau sperren (selten).
  Manuelle Sicherungen wachsen unbegrenzt; Platzmangel wird beim Sicherungslauf gemeldet. Verworfen: Schutz im Update-Skript (unnötige Komplexität).
- **Nachtrag E-129 Umsetzung C (Manager, 03.12.):** `ModeSpec.max_players` je Modus (Standard 4), Obergrenze 100, gemeinsame `lineup_limit` für
  Spielkern und API; Bot/Ghost 4, Teams 4×2, Kamera-Ausbullen 4; **Killer höchstens 20** (nur 20 Doubles). Verworfen: geteilte Doubles ab 21
  (unbestätigte neue Regel, Review fand Selbstverlust-Fehler) – mehr als 20 bei Killer: vom Nutzer verworfen (20 bestätigt). Kompaktansicht ab 5 Spielern in
  Wurfreihenfolge aus dem Spielstand; Cricket ≥ 5 als scrollbare Tabelle mit fixierter Feldspalte; alte UI blendet überzählige Plätze aus (erhält Eingaben).
- **Nutzer 03.12.:** Killer höchstens 20 Spieler bestätigt („20 Spieler reichen locker“). Offene Nutzerfrage dazu entfällt.
- **Nutzer 03.12. (zu E-138):** Manuelle Sicherungen rotieren vorerst nicht; der Nutzer löscht bei Bedarf einzelne selbst. BK1-Verhalten ist damit
  die gültige Festlegung (keine offene Frage mehr).

### Nachtrag E-132 Umsetzung X (03.12.2026)
Startwert 3 wird mit Double- oder Master-In und Double- oder Master-Out abgelehnt (Spiel und Turnier, HTTP 422), weil kein Leg je enden kann
(Ausnahme Master/Master: T1). Durchrechnung 2–100001: einziger solcher Wert. Verworfen: Bot-Sonderlogik/Endlosschutz – Ablehnung ist einfacher und
für Menschen ebenso nötig. Ghost-Gegner nur bis Startwert 3600 (60-Dart-Grenze je Quell-Leg), als Restrisiko dokumentiert.

### E-139 Teilnehmergrenze 16 überall, nur ein Board (03.12.2026, Nutzer)
Höchstens **16 Spieler je Partie in allen Modi (auch Killer, ersetzt 20)** und **16 Turnierteilnehmer** (Minimum 3); Bot/Ghost 4 und Teams 4×2 bleiben.
Ersetzt die 100er-Grenzen aus E-129/D1. Grund: Nutzer erwartet höchstens ~10 Personen; Turnierbaum passt ohne Scrollen auf den Hochkant-TV
(4 Runden), kalter Turnier-Cache unkritisch. Zwischenstand 20/32 (17:40) verworfen. Testaufwand sinkt kaum (Turnierlogik wird modular mit
gesetzten Ergebnissen geprüft) – nur Leistungsproben am Maximum werden kleiner.
**Mehrere Boards verworfen** (Nutzer): Die Software betreut genau ein Board mit einem Kamerasatz; Idee aus F3.11 „Ideen für später“ gestrichen.

### E-140 Turnier-Empfehlungen, transparente Auslosung, neue Pakete (03.12.2026, Nutzer)
- Gruppenphase: Gruppengröße und Weiterkommende je Gruppe bekommen eine **Empfehlung aus der Teilnehmerzahl**, jederzeit überschreibbar (D1+).
- **Transparente Regeln** für Zufallsauslosung, Swiss-Wiederholungspaarungen (wenn keine neue Paarung mehr möglich ist) und Gleichstände in Gruppen:
  festgehalten im Regelblatt `docs/regeln/turnier.md` und bei Bedarf in der Oberfläche als Erklärung (Overlay/Info) angezeigt (D1+, D2).
- Neue Pakete aufgenommen (Reihenfolge nach D3): **Punkteansage** offline, wahlweise Deutsch oder Englisch (erfüllt SND-001); **Spielstärke (Elo)** je
  Profil; **Meilensteine**; **Handicap-Vorschlag** (wo sinnvoll, aus Spielstärke/Average). Übrige Vorschläge verworfen bzw. später im Bericht.
- MODE-008 (KANN) = neue Arcade-Spiele (Schiffe versenken, Dart-Bingo, Dart-Golf, Schatzsuche, Weltraum-Abwehr); Abnahme laut Anforderung:
  prototypische Regelblätter mit Boardzuordnung und Endbedingung.

## E-141 MODE-008 als prototypische Regelblätter (03.12.2026)
- MODE-008 (KANN) wird laut Abnahmekriterium der Anforderung durch prototypische Regelblätter mit Boardzuordnung und Endbedingung erfüllt:
  `docs/regeln/arcade-entwuerfe.md` (Schiffe versenken, Dart-Bingo, Dart-Golf, Schatzsuche, Weltraum-Abwehr), vom Manager verfasst (Doku).
- Grund: Abnahme verlangt keine spielbaren Modi; Umsetzung wäre eine neue Produktentscheidung (Umfang, Reihenfolge) → Nutzer.
  Verworfen: alle fünf direkt als Modi bauen (großer kritischer Umfang ohne Auftrag).
- Korrektur: Im 22-Uhr-Bericht stand zunächst fälschlich, diese Spiele liefen bereits; berichtigt.

## E-142 Arcade-Spiele aus MODE-008 umsetzen (04.12.2026, Nutzer)
- Alle fünf Entwürfe (`docs/regeln/arcade-entwuerfe.md`) freigegeben: Schiffe versenken, Dart-Bingo, Dart-Golf, Schatzsuche, Weltraum-Abwehr.
- Schiffe versenken mit Schwierigkeitsstufen: Einfach (Entwurf: Schiffe über Nachbarsegmente, Triple versenkt), Schwer (Schiff in einem
  Segment, Teile auf den Ringen), Experte (wie Schwer ohne Hilfen). Golf zunächst wie Entwurf; Nutzer testet, ggf. golfnähere Variante später.
- Umsetzung als neue Modi (Klasse kritisch: Spielzustand) über Codex, Pakete A1 Bingo+Golf, A2 Schatzsuche+Weltraum, A3 Schiffe; je Paket
  Tests zuerst, unabhängiges Review, max. zwei Runden. Status „Vorschau“ bis zum Nutzertest; Regelblätter je Modus nach Muster `monster-hunt.md`.

## E-143 Umschalten, Autostart, neue Pakete (04.12.2026, Nutzer)
- **Umschalten vor HW3:** `/` zeigt die neue Oberfläche (bisher `/neu`), damit HW3 sie gleich mittestet. Die alte Oberfläche bleibt als
  **Fallback** unter `/alt` erhalten (nicht löschen); `/neu` bleibt als Alias gültig. Vorrang vor A1-Review, Fertigstellung vor 19:00.
- **Autostart verworfen:** Start per Desktop-Symbol (`tools/Install-Verknuepfung.ps1`, Ziel Desktop) genügt (bestätigt E-134).
- **Restordner:** Löschfreigabe für zurückgebliebene Worktree-/Tempordner nach Merge (auch künftig). Ordner mit gesperrtem
  `.pytest_cache` aus der Codex-Sandbox lassen sich ohne Adminrechte nicht löschen → bleiben, Liste in `BEREINIGUNG.md`.
- **Neue Pakete nach den Arcade-Modi (A1–A3):** S1 **Selbsttest beim Start** (Kameras, Kalibrierung, Speicherplatz, Sicherung; Ampel mit
  Klartext auf der Startseite); R1 **Revanche nach Spielende** (ein Tipp: gleiche Aufstellung und Optionen, Anwurf gewechselt; optional per
  Ansage angeboten); N1 **Sicherung auf das Netzlaufwerk nur per Klick** in der Oberfläche (Laufwerk nicht immer verfügbar: vorher prüfen,
  klare Meldung; auf Z: nur neue Dateien/Ordner anlegen, nie ändern, überschreiben, verschieben oder löschen).
- Nicht übernommen (vorerst): Turnier-Autopilot, Kalibrier-Drift-Warnung, Ruhemodus, Wochenrückblick, automatische Netzlaufwerk-Sicherung.

## E-144 Windows-Kontosperre durch Edge-Browsertests (04.12.2026, Nutzer)
- Befund des Nutzers: 197× Ereignis 4625 aus Edge (LogonType 2, 0xC000006A), 17× 4740 Sperre des Kontos `Darts`.
- Ursache sehr wahrscheinlich die eigene Browser-Testsuite: `app/tests/test_ui_flows.py` (`page`) und `test_ui_browser.py` (`run_edge`)
  starten je Test headless Edge 158.0.4370.45 mit frischem Profilordner (Chromium `CheckBlankPasswordWithPrefs` → LogonUser mit leerem
  Kennwort). Quellen: WebView2Feedback #5722/#5794, Playwright #43036 (Standalone-Edge 154–157 betroffen, kein bestätigter Fix;
  persistentes Profil reduziert laut einem Bot-Test nur). Chromium-Issues ohne Anmeldung nicht lesbar. Security-Log ohne Rechte nicht lesbar.
- Maßnahmen: Edge-Fixtures überspringen ohne `LOCALDARTS_ALLOW_CHROMIUM=1` (technische Sperre, Ersatz folgt); globale Regeln
  `~/.claude/CLAUDE.md` und `~/.codex/AGENTS.md` (neu angelegt); Claude-Code-PreToolUse-Hook `~/.claude/hooks/block-chromium.ps1`
  (Selbsttest ohne Browserstart: `block-chromium-selftest.py`).
- Nutzer: Firefox (161.0.1) für Tests, Browserinstanz wiederverwenden → Paket BT1: Harness auf Firefox/WebDriver BiDi, eine Instanz je
  Testsitzung, Isolation über Benutzerkontexte.
- Verworfen: persistentes Edge-Profil (nur Reduktion, unbestätigt); `AutofillAiWalletPrivatePasses` abschalten (laut Bericht nur WebView2
  wirksam); jede Änderung an Windows-Sicherheitsrichtlinien.
- Nebenbei: Nutzer hält schnelle Doppeleingabe für unrealistisch → Tastaturpuffer (`fix/neu2-flake`) verworfen, Test tippt bei Hinweis
  erneut (`73668dc`).

## E-145 Testlaufzeit messen und optimieren (04.12.2026, Nutzer)
- Nutzer: „nach BT1 die Laufzeiten messen und prüfen wo Zeit eingespart werden kann oder optimierungs potential besteht“.
- Vorgehen: Der volle App-Lauf nach dem BT1-Merge läuft mit `--durations=0`. Die Laufzeiten werden ausgewertet nach Datei, Fixture-Setup (Server/Browser) und Wartezeiten, außerdem wird nach doppelten Szenarien gesucht (`test_neu*`).
- Danach folgt ein Bericht mit gemessenem Einsparpotenzial je Maßnahme; Umsetzung als eigenes Paket T1.
- Grenzen: Keine Prüfung entfällt, Zählung vorher = nachher (B2.4-Regel), Browser nur Firefox.
- Verworfen: Dateien nur zusammenlegen, weil das kaum Laufzeit spart.

## E-146 Testumfang je Anlass, Paket T1 (04.12.2026, Nutzer)
- Nutzer: „Regulär reicht der Kernlauf, nur bei UI Änderungen oder Ähnlichem brauchen wir die browser tests. Vor einem merge sollte alles durchlaufen. T1 Kann trotzdem umgesetzt werden.“
- Regel:
  - Regulär läuft der Kernlauf `-m "not browser"`.
  - Bei UI-Änderungen kommen zusätzlich die betroffenen Browserdateien bzw. alle Browsertests dazu.
  - Vor jedem Merge auf die Integration läuft die volle Suite (App inkl. Browser, Node; Vision bei Erkennungsänderungen).
- T1 (normal, Testinfrastruktur):
  - Startzeit der Testserver aus der Laufzeit nehmen, mit voller Isolation je Test.
  - Bestätigungstests mit gesteuerter Uhr statt echter Wartezeiten.
  - Keine Prüfung entfällt; die Zählung muss vorher und nachher gleich sein.

## E-147 Autostart endgültig verworfen (06.12.2026, Nutzer)
- LocalDarts startet **nur** über die Desktop-Verknüpfung (`tools/Install-Verknuepfung.ps1`, Ziel Desktop), nie automatisch beim
  PC-Start. Grund: Der PC wird auch für anderes genutzt. Bestätigt E-134/E-143.
- Geprüft 06.12.: kein Eintrag im Autostart-Ordner, keine geplante Aufgabe. Die Option `-Ziel Autostart` im Werkzeug nicht verwenden
  (Entfernen aus dem Werkzeug bei nächster Werkzeugarbeit; Tests betroffen). F3.7a-Einrichten auf dem Dell entfällt.

## E-148 Temp-Ordner aus Codex-Sandbox und Aufräumen nach Testläufen (06.12.2026, Nutzer)
- Befund: Codex führt Befehle unter dem lokalen Sandbox-Konto `DART-PC\CodexSandboxOffline` aus. Was es anlegt, gehört diesem Konto;
  das Nutzerkonto `Darts` kann es ohne Adminrechte weder lesen noch löschen. Stand 06.12.: 415 solche Einträge in `%LOCALAPPDATA%\Temp`
  (u. a. `pytest-of-Darts`, angelegt 06.12. 03:12, der Standard-Basisordner von pytest → blockierte den HW3-Vorlauf) und 36 Worktree-Restordner.
- Regel: Codex setzt `TEMP`/`TMP` je Lauf auf `%LOCALAPPDATA%\Temp\cx-<paket>` und löscht ihn vor Sessionende selbst (`AGENTS.md`).
  Manager-Testläufe nutzen ebenfalls einen eigenen Temp-Ordner und löschen ihn nach dem Lauf (Logs in `.local/verify-*` bleiben).
- Altbestand: Skript `.local/bereinigung/Remove-CodexSandboxReste.ps1` (ohne Schalter nur Liste; `-Loeschen` als Administrator durch den
  Nutzer). Verworfen: Rechte/Sicherheitsrichtlinien dauerhaft ändern; Sandbox abschalten.

## E-149 HW3-Nacharbeit per Claude-Subagenten, Push Feature-Branch (06.12.2026, Nutzer)
- Codex hat sein Limit erreicht → **Ausnahme zu E-138**: Der Manager lässt `docs/pakete/HW3-nacharbeit.md` von Claude-Subagenten umsetzen
  (E-77: Opus für H1–H4, Sonnet für Oberfläche U*; Review jeweils in frischer, getrennter Subagent-Session; seriell, eine Umsetzung zurzeit).
- Feature-Branch `feature/mvp-auto-x01` nach GitHub gepusht (erste externe Kopie seit 20.10.); `main` erst nach HW4.
- U7 Punkteansage: Zahl und Zeitpunkt stimmen. Fehler: Text `"8."` (Punkt nach Zahl) → Ordinalaussprache („achte“). Stimme klingt
  robotisch; installiert sind nur Hedda/Katja/Stefan (alte Windows-Stimmen). U7a: Text ohne Punkt nach Zahlen, beste lokale Stimme,
  Sprechtempo prüfen. U7b (Produktentscheidung offen): natürlichere Offline-Stimme nur mit neuer Abhängigkeit (z. B. Piper, MIT) → Nutzer fragen.

## E-150 Punkteansage: vorerst Windows-Stimmen, Auswahl in der Oberfläche (06.12.2026, Nutzer)
- Option 1: vorhandene lokale Windows-Stimmen; „8.“-Fehler beheben; Stimme in der Oberfläche wählbar mit „Probe anhören“ (zum Testen).
- Verworfen vorerst: Piper (natürliche Offline-Stimme, neue Abhängigkeit) → frühestens nach HW4 als eigenes Paket, erneute Nutzerfreigabe.

## E-151 Testumfang je Paket (06.12.2026, Nutzer)
- Je Paket nur die relevanten Tests (betroffene Dateien, bei UI die betroffenen Firefox-Dateien); keine Gesamtläufe pro Paket/Review.
- Volle Suite (App inkl. Browser, Node, Vision mit Echtdaten) genau einmal gesammelt vor Merge/Push. Präzisiert E-146.

## E-152 `main` vor HW4 veröffentlicht (10.12.2026, Nutzer; bestätigt 11.12.)
- `main` per Fast-Forward auf `d6c0e5c` gebracht und gepusht. Das GitHub-Repo ist öffentlich und dient als Referenz für Bewerbungen und CV.
- Ersetzt die Regel „`main` erst nach HW4“ (E-149, `HW3-nacharbeit.md`). Die HW3-Korrekturen sind bis HW4 nur durch Tests/Replay belegt.
- Folge: Alles Gepushte ist öffentlich. Keine Personendaten, Kamerabilder oder Maschinenkonfiguration committen. Weitere Pushes nur auf Nutzerauftrag.

## E-153 HW4 bestanden; Festlegungen des Nutzers aus HW4 (11.12.2026)
- HW4 (AKTUELLE_HARDWARE, Code `d6c0e5c`): H1–H4 am Board ohne Wiederauftreten, kein kritischer Befund. Während HW4 bewusst keine Codeänderung.
- **Festgelegt:** Systemcheck der Startseite aktualisiert sich selbst, in beide Richtungen. App-Zurück führt auf allen Seiten eine Ebene nach oben, nicht
  wie Browser-Zurück. Ergebnisseite zeigt die Statistik ausgeklappt. Cricket: 0 Treffer = leeres Feld. Rundenlimit mit „Kein Limit“. Setup-Werte nur gemerkt,
  solange der Server läuft. Regeln im Spiel direkt erreichbar. Turnierbaum mit Spielkürzeln, Herkunft („Sieger VF2“) und abschaltbaren Linien. Turniere löschbar.
- **Regel für Hardwaretests:** Auf die Checkliste kommt nur, was weder automatisch noch vom Manager prüfbar ist.
- **Offen (Besprechung HW4-Bericht):** Paketreihenfolge, Turnierbaum A/B, Partien bei Turnierlöschung behalten, Spielerauswahl nach Neustart, Piper, CAL-006.

## E-154 HW4-Nacharbeit freigegeben (11.12.2026, Nutzer)
- Reihenfolge HW4-N 1–8 wie vorgeschlagen; Manager Claude, Umsetzung per Codex (E-138, E-100). Turnierbaum nach Entwurf A (links → rechts).
- Turniere werden **ausgeblendet**, nicht gelöscht, und der Knopf heißt auch so. Partien, Statistik und Elo bleiben unverändert.
- Setup-Werte **und** zuletzt gewählte Spieler bleiben nur gemerkt, solange der Server läuft; danach Standardwerte und leere Auswahl.
- Windows-Stimmen genügen vorerst; Stimmenwahl mit „Probe anhören“ bleibt. Piper und manuelle Kalibrierpunkte (CAL-006) zurückgestellt, Autostart bleibt aus (E-147).

## E-155 Leerbild-Restfall: Korrektur verworfen, Restrisiko bleibt (11.12.2026, Manager)
- HW4-N 3: Zwei Codex-Korrekturen (`c790c0a`, `8788056`) hielten nach dem Ziehen jede neue Struktur außerhalb des Objektvetos als
  „möglicher gekippter Dart“ fest. Beide unabhängigen Reviews (`01a266b2`, `01a266dc`): NACHBESSERN wegen H1-Rückfall – ein beim Ziehen
  entstehender Surround-Abdruck (≥ ~40 px) hält das leere Board dauerhaft in TEILENTNAHME und sperrt den Auto-Versuch.
- Grund (E-45, E-96): Aus der Bildänderung allein ist ein gekippter Surround-Dart > 170 mm nicht von einem Abdruck zu unterscheiden. H1 ist am
  Board beobachtet (HW3) und blockiert das Spiel; der Restfall ist selten, am Board nie aufgetreten und bucht nichts Falsches (Dart im Surround
  zählt nicht, wird beim späteren Ziehen nur als Änderung gesehen).
- Übernommen: Bridge-Test Aufnahmeschutz + `trigger=entnahme`; beide Kipp-Szenarien als `xfail(strict=True)` dokumentiert.
- Verworfen: Korrektur in `machine.py`; Branch `feature/hw4n-3` bleibt ungemergt (Löschen nur erzwungen möglich). Wiedervorlage nur mit
  zusätzlichem Merkmal (z. B. Schaft-/Flight-Form im Surround) oder Boardbeobachtung.

## E-156 Codex-Modell und Effort dynamisch (11.12.2026, Nutzer)
- Ergänzt E-138/E-100: Der Manager wählt je Auftrag aus **Luna, Terra, Sol** (jeweils neueste Version; Stand 11.12.: `gpt-6-luna`,
  `gpt-6.1-terra`, `gpt-6.2-sol`) und Effort **low, medium, high** nach Aufgabe und Risiko. Höhere Stufen (xhigh/max/ultra) und andere
  Modelle (Astra u. a.) nicht freigegeben. Übrige Regeln (eine Session, max. zwei Reviews, getrennte Review-Session) unverändert.
- Wahl und Ergebnis kurz in `.local/codex-effizienz.md` festhalten (begleitende Effizienzbeobachtung des Nutzers, keine Benchmarks).

## E-157 Diagnosebilder: 30-Tage-Löschung mit Bestandsschutz (12.12.2026, Manager)
- PRIV-002 (HW4-N 7): Der Live-Worker löscht beim Anlegen eines neuen Aufnahmelaufs (`--test-data-dir`) Laufordner, deren Zeitstempel im
  Run-ID-Namen älter als 30 Tage ist. Nur Ordner im exakten Run-ID-Muster direkt unter dem Aufnahmestamm; nie Kalibrierungen, Datensätze,
  Ground Truth, `.local/` oder andere Ordner. Jede Löschung wird protokolliert.
- Schutz: Laufordner mit Markierungsdatei `AUFBEWAHREN` oder mit Run-ID in `<Aufnahmestamm>/aufbewahren.txt` bleiben dauerhaft.
- Bestandsschutz: Die 29 vorhandenen Läufe (Nov./Dez. 2026) sind Replay-Prüfdaten der Tests (`LOCALDARTS_LIVE501_DATA`). Der Manager
  trägt sie vor dem Merge in `aufbewahren.txt` ein (neue Datei, keine Änderung an Aufnahmen). Ob künftige HW-Testaufnahmen
  automatisch geschützt werden, entscheidet der Nutzer (Wiedervorlage im Bericht).
- Verworfen: Löschung nach Dateialter (mtime) – Kopien/Wiederherstellungen würden sonst falsch eingeordnet; Löschung im Server statt Worker –
  nur der Worker kennt den Aufnahmestamm sicher; Bestand ungeschützt lassen – zerstört Prüfdaten.

## E-158 Volle Testsuite je Datei über `tools/Test-Suite.ps1` (12.12.2026, Manager)
- Anlass: Volle Vision-Suite am 12.12. in einem einzigen pytest-Prozess gestartet → bei 58 % wegen Speichermangel abgebrochen.
  Der bewährte Lauf je Datei (27.11., `.local/verify-dfbd0c8/run.sh`) lag nur als Einmalskript in `.local` und wurde nicht benutzt.
- Entscheidung: versioniertes Werkzeug `tools/Test-Suite.ps1` (jede Testdatei eigener Prozess, seriell, Warten auf ≥ 6 GB frei,
  eigener TEMP mit Löschung, Summen aus JUnit). Pflicht für jede volle Suite (CLAUDE.md, Abschnitt Tests).
- Verworfen: `pytest-xdist`/`--forked` (neue Abhängigkeit, parallele Prozesse erhöhen den Spitzenbedarf); Speicher der Tests
  senken (T1, großer Umfang, trifft nur zwei Dateien); weiter Einmalskripte (gingen vergessen).

## E-159 Diagnosebilder: Hardwaretests immer schützen, normale Spiele kürzer (12.12.2026, Nutzer)
- Nutzer: „Tests sollen immer geschützt werden. Normale Spiele müssen nicht 30 Tage aufbewahrt werden; je nach Speicherbedarf
  dürfen sie früher gelöscht werden.“ Ändert E-157 (30 Tage).
- Umsetzung: `Start-Live501.ps1 -Hardwaretest` → Worker `--keep-captures` → neuer Lauf erhält beim Anlegen die Markierung
  `AUFBEWAHREN`. Ungeschützte Läufe: löschen ab 7 Tagen **oder** wenn sie zusammen mehr als 2 GiB belegen (älteste zuerst);
  der neue Lauf zählt nie. Bestand (29 Läufe) bleibt über `aufbewahren.txt` geschützt. Werte als Konstanten, leicht änderbar.
- Verworfen: Schutz per Handeintrag nach jedem Test (vergessbar, vgl. E-158); Erkennung über Tageszeit/Sitzungsdauer (unzuverlässig);
  nur Größengrenze ohne Alter (kleine Läufe blieben unbegrenzt liegen).

## E-160 Turnier-UI nach Boardtest HW4-N (12.12.2026, Nutzer)
- Boardtest unauffällig → Merge/Push `main` (`08382d7`). Wünsche: Spielphase im Turnier-Setup ohne Vorauswahl (bisher K.-o. vorausgewählt, musste
  für Double Elimination erst entfernt werden); ausgeblendete Turniere ansehen und wieder einblenden. Paket HW4-N 10 (normal, Codex Sol medium),
  Start erst nach Nutzerfreigabe. Stimmen: Hedda (de), Susan (en) bleiben; natürlichere Caller-Stimme (lokales neuronales TTS) später prüfen.
- Verworfen: Double Elimination statt K.-o. vorauswählen (verschiebt das Problem); ausgeblendete Turniere löschbar machen (nicht gewünscht, Daten bleiben).

## E-161 Erweiterungen E1–E4 (17.12.2026, Nutzer)
- Nach Sichtung aller vorgemerkten Erweiterungen und Abdeckungslücken: E0 Doku-Stand, E1 Feedback-Funktion, E2 In-/Out-Regel je Spieler,
  E3 Erkennungsqualität messen (REL-003, DET-009, Draht-Grenzfälle Feld 10), E4 Kalibrierversion im Match – eigenständig in dieser Reihenfolge
  (Codex nach E-100/E-156, Prüfaufwand nach Risiko).
- Zurückgestellt: Bedienung per Handy/Heimnetz, Piper-Stimme, manuelle Kalibrierpunkte (CAL-006), Live-Überlagerung.
- E1-Vorgabe (Manager, einfach änderbar): Knopf „Feedback“ (Übersicht + im Spiel erreichbar), Art Fehler/Wunsch, Freitext, Kontext automatisch
  (Seite, Zeit, Spiel-ID, App-Version), Datei `feedback\feedback.jsonl` im Datenstamm, keine Kamerabilder. Verworfen: Speicherung in der Spiel-DB
  (vermischt Produktdaten mit Rückmeldungen; JSON Lines ist ohne Server lesbar).

## E-162 E4 ohne Code erledigt (17.12.2026, Manager)
- DATA-BASE-002 war in `ANFORDERUNGEN-ABDECKUNG.md` veraltet: Die Bridge bindet vor der ersten Kamerabuchung `CALIBRATION_BOUND` (Kalibrierordner
  + SHA-256) ins Match, der Bericht gibt es aus, Kalibrieren/Aktivieren ist nur ohne gebundenes Spiel möglich (kein Wechsel mitten im Match).
- Nachweis (AKTUELLE_HARDWARE-Daten, nur lesend): Live-DB, alle 16 Matches mit automatischen Darts seit 01.12. tragen genau eine Bindung
  (02.12./11.12./12.12. Kalibrierungen). Verworfen: zusätzliche Kalibrierangabe je Dart (redundant, da kein Wechsel im Match möglich).

## E-163 E2 freigegeben trotz NACHBESSERN (17.12.2026, Manager)
- Review 1 (Codex Sol high `01a28518`) meldet zwei mittlere Befunde, beide nur in der Statistik (`_metrics`/`_dart_facts` in `modes/x01.py`):
  (1) feste 170er-Grenze unterschlägt Checkout-Chancen bei Master-Out (bis 180) und Straight-Out; (2) bei Double-/Master-In zählen Darts vor dem
  Öffnen als Checkout-Versuch. Beide Logiken sind unverändert vorbestehend (Basis `190352a` hatte sie schon für globale Regeln); E2 gibt nur die
  Ausgangsregel je Spieler hinein. Buchung, Sieg, Bust und Anzeige sind nicht betroffen.
- Nach E-96/E-100: keine zweite Reviewrunde für Vorbestehendes; Folgepaket E5 (normal) in `TASKS.md`. Nachweise vor Merge: Python 539, Firefox
  5 + Static/neu/neu2 83, Node 666, Real-DB-Replay + Determinismus + Ghost 64 grün (SIMULIERT/REPLAY).
- Verworfen: Befunde im E2-Merge mitbeheben (vergrößert ein kritisches Paket um nicht dazugehörige Statistiklogik).

## E-164 Modus „Streuung vermessen“ (28.12.2026, Nutzerauftrag Dartlabor-Integration, Variante B)
- Auftrag: `DevWorkflow\.local\prompts\2026-12-28-dartlabor-integration.md`, Grundlage `Unspent-Usage\berichte\P3-localdarts.md`, Rechenkern aus
  `Unspent-Usage\dartlabor` `e210c0e` (nur lesend). Regeln: `docs/regeln/streuung-vermessen.md`.
- Nutzer: Profil = alle Vermessungen eines Profils, auch abgebrochene, Zeitraum wählbar (Standard alles), Testmodus zählt nicht, Gäste nur die
  aktuelle Sitzung. Bei Codex-Wochenlimit geeignete Claude-Subagenten. Nach zwei Reviews ohne Freigabe erst Umfang reduzieren bzw. Pakete
  kleiner schneiden, dann dürfen einzelne Punkte entfallen (ohne Rückfrage; nie falsche Buchung oder falsche Werte).
- Manager-Festlegungen (einfach änderbar): Ziele als Textfeld im Start-Event (kein Schema-Wechsel); Ergebnisse werden immer aus den Ereignissen
  berechnet, nichts gespeichert; Rechnung im Browser (Web Worker) nur auf der Auswertungsseite und nicht während eines Kameraspiels.
- Verworfen: Profil je Sitzung (150 Darts am Stück nötig); Rechenkern nach Python portieren (zweite Implementierung ohne Referenz);
  Heatmap/`counted_darts` der bestehenden Statistik als Datenquelle (enthält korrigierte und manuelle Darts).

## E-165 Nachbesserungen nach HW5 (30.12.2026, Nutzer)
- HW5 bestanden (18/18). Pakete HW5-N1…N5 (TASKS). Merge/Push `main` erst nach der Nachbesserung (Dartlabor-Code wird damit öffentlich).
- N4: Auswertungsseite zuerst als Entwurf (Fazit, eigene Würfe, Übungshinweise, Zielkarte unter „Details“), Bau erst nach Freigabe.
- N5: nur messen; Änderung an Erkennung/Kalibrierung wäre eigenes kritisches Paket mit Vorlage beim Nutzer.
- Nachtrag Nutzer 30.12.: Streuungsmessungen optional mit Dartset kennzeichnen, um Sets desselben Spielers zu vergleichen (HW5-N6).
- N4: Erklärung „Warum dort?“ angenommen; Kartendarstellung noch offen (Entwurf mit fünf Varianten).
- N4 Karte (Nutzer 30.12. spät): Varianten 1–4 (Felder, Top 3, Zahlenkranz, Trefferwolke) gefallen und werden umschaltbar gebaut; Zonen entfallen vorerst
  (Idee gut, Umsetzung nicht). Bau erst nach der laufenden Messsitzung (Rechenlast darf die Erkennung nicht bremsen).
- N4 Nachtrag: Zonen bleiben, werden überarbeitet (Variante 5) und im Entwurf mit den neuen Messdaten gezeigt. Dartset der Messung vom 30.12. spät
  (nach Serverstart 23:04): silbernes Barrel, kurzer Schaft, neue Flights – bei HW5-N6 dieser Messung zuordnen, nicht mit den 64 Darts davor gleichsetzen.

## E-166 Streuung: Vergleich, Auswahl, Ideen-Brainstorming (30.12.2026, Nutzer)
- Entwurf 4 mit Vergleich beider Messungen, neuen Zonen, Ausweichziel; Profilauswertung mit Auswahl einzelner Messungen;
  Dartset-Merkmal nachträglich änderbar (Anmerkung); Heatmap in allen Modi; Option „Ziele abwechseln“ (Vorgabe an).
- Brainstorming: je bis zu 10 Läufe `gpt-6.1-terra` und `gpt-6-luna`, nur lesend, low/medium nach Manager, je Runde ein Paar
  (Ausnahme von E-100), Abbruch je Modell bei 3 Läufen mit höchstens 1 neuer Idee. Verworfen: Sol als Orchestrator
  (verschachtelte Codex-Läufe in der Sandbox, zusätzlicher Verbrauch).
- Nachtrag 31.12. (Nutzer): Zonendarstellung angenommen, fünf Kartenvarianten (inkl. Zonen) kommen in die Seite (N4).
  Lageangaben auf der Scheibe als „weiter innen (Richtung Bull)“ / „weiter außen“, nicht „über/unter“.
- Nachtrag 31.12. (Nutzer): **Entwurf 4 abgenommen** mit fünf Kartenvarianten. Bedingungen: Beschriftungen verdecken keine
  Felder (Nummern außerhalb der Scheibe), Farblegenden mit Farbfeld, Trefferwolke Grün/Blau/Rot.
