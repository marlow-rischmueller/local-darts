# Modellvergleich Subagenten, Fortschreibung Stand 07.11.2026

**Status:** Vorschlag des Managers, keine Entscheidung. Nur Ergebnisse aus der laufenden Entwicklung (PK-05c bis PK-14), keine simulierten Tests, keine neuen Benchmarks. Der Stand vom 06.11.2026 steht unverändert darunter.

## Datenbasis und Lücken
- **Claude:** Agentenprotokolle (`subagents/agent-*.jsonl`, `.meta.json`), Werkzeug `.local/reviews/agent_stats3.py` (Lauf als `agent_stats4.py`, Rohdaten `agent_stats4.json`), Rechnung `modellvergleich_0711.py`. Preise und Zeitregel wie im Stand 06.11. (API-Gegenwert, kein Abo-Verbrauch).
- **Codex:** Modell, Effort, Tokens aus `.local/reviews/*.log`; aktive Minuten aus den Rollouts unter `~/.codex/sessions` (`codex_stats.py`, `codex_stats.json`), nur Metadaten.
- **Befunde:** `.local/reviews/pk-*-review-*.md`; B = BLOCKER, H = HOCH, M = MITTEL, N = NIEDRIG. Aufträge nach E-09, E-13, E-14, E-22 und `TASKS.md`; Runden nach Startzeiten von Agenten und Rollouts zugeordnet.
- **Lücken:** Codex-API-Gegenwert nicht berechenbar (Logfuß nennt nur die Summe). Fortgesetzte Codex-Sitzungen (PK-05c Astra, PK-05d) haben ein gemeinsames Rollout; Minuten dort nicht je Log trennbar. Für PK-10b Runde 1, PK-11b/c/e fehlen Implementierungslog bzw. Review-Befunde. PK-05f hat noch kein Review. Codex-Minuten können Wartezeit auf Befehle enthalten.
- **Störgrößen:** Claude-Limit 22:50 bis 23:30 und Codex-Limit ab 23:55 (06.11.) unterbrachen PK-05c, PK-05d, PK-08b; Wandzeit nicht verwertbar. Manager-Eingriffe beendeten Befundketten (`ebf0379` nach PK-05c Runde 2, `9b4887a` nach Runde 3).

## A. Pakete mit Reviewfolge
Reviewer immer Codex Sol (`gpt-6.1-sol`), Effort in Runde 1 meist `high`, später `medium`/`low`; nie Astra. Runden = Reviews bis FREIGABE.

| Paket | Implementierer je Runde | Runden | Befunde B/H/M/N | Art der Befunde | Quelle |
|---|---|---|---|---|---|
| PK-09 Backup | R1 Sonnet med Tests, Opus low Impl; R2, R3 Sol med | 3 | 0/7/1/0 | Absturz-/Fehlerpfade im Restore, Snapshot-Konsistenz | `pk-09-review-1..3` |
| PK-08a Bridge | R1 Sonnet med, Opus low; R2 Sol med | 2 | 1/5/1/0 | Zuordnung Visit/Spieler, Fehlerfälle des Workers | `pk-08a-review-1,2` |
| PK-08b Worker | R1, R2 Sonnet med, Sonnet high; R3 Sol med; R4 Sol low/med | 4 | 0/6/2/0 | Rennen, Wiederanlauf, veraltete Bilder | `pk-08b-review-1..4` |
| PK-08c Live-Status | R1 Sol med; R2 Sonnet low | 2 | 0/0/1/0 | veralteter Status nach Neuverbindung | `pk-08c-review-1,2` |
| PK-10b Linsenfit | R2, R3 Sol high (R1 ohne Log) | 3 | 0/4/3/0 | schlechte Fits angenommen, Eingabeprüfung, Atomarität | `pk-10b-review-1..3` |
| PK-11a Datensatz | R1 Sonnet med, Opus med; R2 bis R4 Opus med | 4 | 0/8/6/0 | Resume- und Integritätsprüfung | `pk-11a-review-1..4` |
| PK-11d | R1 Sol high | 1 | 0/0/0/0 | – | `pk-11d-review-1` |
| PK-11f | R1, R2 Sol med; R3, R4 Sonnet low | 4 | 0/3/2/1 | Holdout-Zugriff, Prüflogik | `pk-11f-review-1..4` |
| PK-14 Auswertung | R1 Sonnet med, Sonnet high; R2 bis R4 Sonnet med/low | 4 | 2/5/4/1 | Holdout-Schutz (Pfad, Junction), Zeitmessung, Wahrheit fließt ins Verfahren | `pk-14-review-1..4` |
| PK-05c Achsenfusion | R1 Sonnet high, Opus med; **R2 Astra high**; R3 Sonnet med, **Opus high**; R4 Sonnet med, Opus med | 4, offen | 3/4/7/1 | falsches Segment `SICHER`, Doppelankunft `SICHER`, Schatten/Textur, Kontrollseed | `pk-05c-review-1..4` |
| PK-05d Verfahren B | Astra high, nach Limit Sol high (gleiche Sitzung) | kein Review | – | negatives Experiment | E-24, `pk-05d-impl-*.log` |
| PK-05e Leererkennung | R1 Sonnet med, Opus med; R2 Sol med | 2, offen | 2/4/3/0 | falsches `LEER`, Teilentnahme erzeugt Treffer | `pk-05e-review-1,2` |
| PK-05f Bewegung | Sonnet med, Sonnet high, Bereinigung Sonnet low | Review offen | – | – | `agent_stats4.json` |

## B. Kosten und Zeit
**Claude** (Tests- und Impl.-Agenten zusammen; aktive Minuten; API-Gegenwert):

| Lauf | Modell, Effort | Min | $ |
|---|---|---|---|
| PK-09 R1 | Sonnet med + Opus low | 12,6 | 2,41 |
| PK-08a R1 | Sonnet med + Opus low | 17,2 | 2,72 |
| PK-08b R1, R2, Anpassung | Sonnet med/high/low | 34,2 | 3,36 |
| PK-08c | Sonnet low | 9,5 | 0,62 |
| PK-11a (4 Runden) | Sonnet med + Opus med | 83,7 | 14,73 |
| PK-11f R2 bis R4 | Sonnet low | 9,8 | 1,19 |
| PK-14 (4 Runden) | Sonnet med/high/low | 47,9 | 6,12 |
| PK-14 Fehlerursachen (Analyse) | Opus med | 30,4 | 5,05 |
| PK-05c R1 | Sonnet high + Opus med | 34,2 | 4,95 |
| PK-05c R3 | Sonnet med + **Opus high** | 115,8 | 9,90 |
| PK-05c R4 | Sonnet med + Opus med | 67,6 | 4,55 |
| PK-05c Schärfen | Sonnet low | 6,2 | 0,31 |
| PK-05e R1 | Sonnet med + Opus med | 45,2 | 6,32 |
| PK-05f | Sonnet med/high/low | 42,5 | 2,49 |

**Codex** (Tokens aus Logfuß, Minuten aus Rollout):

| Lauf | Modell, Effort | Tokens | Min |
|---|---|---|---|
| PK-05c Astra Teilstand (Limit) + Abschluss | `gpt-6-astra` high | 127.077 + 207.604 = 334.681 | 39,4 (Sitzung) |
| PK-05d Astra (Limit) | `gpt-6-astra` high | 101.354 | 32,1 (Sitzung, alle drei) |
| PK-05d Sol (Limit) + Sol Abschluss | `gpt-6.1-sol` high | 238.374 + 266.956 = 505.330 | s. o. |
| PK-09 R2, R3 Tests + Impl. | Sol med | 254.094 | 23,4 |
| PK-08a R2 | Sol med | 168.353 | 17,8 |
| PK-08b R3, R4 (inkl. abgebrochener Lauf 3.386) | Sol med/low | 214.202 | 20,0 |
| PK-08c Tests + Impl. | Sol med | 178.744 | 25,6 |
| PK-10b R2, R3 | Sol high/med | 231.774 | 31,4 |
| PK-11f R1, R2 | Sol med | 278.690 | 34,8 |
| PK-05e R2 | Sol med | 196.856 | 40,4 |
| Reviews gesamt (Sol): PK-05c 292.125 (22,4 min); PK-09 149.854; PK-08a 140.003; PK-08b 154.272; PK-10b 264.856; PK-11a 337.286; PK-11f 150.692; PK-14 168.082; PK-05e 130.975 | Sol high/med/low | – | 0,2 bis 10,5 je Review |

## C. Einzelfälle
- **PK-05c Astra (R2).** Astra bekam die schwerste Aufgabe (gescheiterte Reviewrunde 1, Sicherheitswirkung) und schrieb die Regressionstests selbst (E-22). Eigenbericht: PCA 77/74/76 von 85 Feld korrekt (Hough 75/73/69), 0 falsch `SICHER`, 63 Sicherheitstests grün. Review R2 (Sol med): 1 B, 1 H, 2 M, darunter wieder ein falsches Segment `SICHER` (D17 → S17, 5,17 mm) und eine sichere Doppelankunft, also neue Gegenfälle derselben Klasse. Die Befundzahl (1/1/2) gleicht Runde 1 (Opus med) und Runde 3 (Opus high). Astra: 39 min, 335.000 Tokens; Opus high R3: 116 min, $9,90, zusätzlich ein Verfahrensfehler (Kontrollseed vor der Korrektur ausgewertet). Erst nach der Managerfestlegung `9b4887a` blieb R4 ohne B (0/1/1/1). Kein FREIGABE im Datenstand; `TASKS.md` führt IMPL.
- **PK-05d Astra und Sol.** Eine Codex-Sitzung, nach dem Limit mit Sol fortgesetzt. Astra-Zwischenstand v2: 18,8 % Feld korrekt. Ergebnis: 17/18/10 von 85 gegen PK-05c mit 75 bis 77, vier unzulässig sichere Doppelankünfte, bis 284 ms (E-24). Das Verfahren scheiterte; beide Modelle landeten im selben Bereich, ein Review fand nicht statt. Kein Modellvergleich möglich, auch wegen der schweren Aufgabe.
- **PK-08a, PK-09 (Opus low, Nachbesserung Sol med).** Runde 1 hatte 7 (PK-08a, 1 B) bzw. 6 Befunde (PK-09, nur H/M). Sol med schloss PK-08a in einer, PK-09 in zwei Runden (7 H/1 M, dann 2 H, dann FREIGABE). PK-08b: Sonnet high brauchte zwei Runden, Sol med R3 hatte noch 1 H, Sol low R4 FREIGABE.
- **PK-11f, PK-14, PK-08c (Sonnet low als Nachbesserer).** R3/R4 mit je 1 H oder 1 M erledigte Sonnet low in 1 bis 4 min je Lauf ($0,3 bis $0,6).
- **PK-11a (Opus med).** 14 Befunde, drei Nachbesserungsrunden, 84 min, $14,73. PK-11d (Sol high) bekam Runde 1 FREIGABE, PK-11f (Sol med) 3 Befunde in R1, PK-11a (Opus med) 9; Aufgaben nicht gleich (Aufnahmekern gegen Datenwerkzeug).
- **PK-05e/f.** R1 (Opus med): 1 B, 2 H, 1 M; R2 (Sol med): wieder 1 B, 2 H, 2 M (Schattenfläche verfälscht Präsenz, Teilentnahme erzeugt Treffer). Zwei Punkte hat der Manager als Grenze festgelegt. PK-05f ohne Review, kein Qualitätsurteil.

## D. Auswertung und Grenzen
- **Befunde in Runde 1:** Opus low 7, 6 (PK-08a, PK-09); Sonnet 5, 7 (PK-08b, PK-14); Opus med 9, 4, 4 (PK-11a, PK-05c, PK-05e); Sol med 1, 3 (PK-08c, PK-11f); Sol high 0, 6 (PK-11d, PK-10b; Runde 1 von 10b ohne Log, Zuordnung unsicher). Kein Trend, den die Aufgaben nicht ebenso erklären.
- **Nachbesserung:** Eng umrissene Restbefunde schlossen Sol med/low und Sonnet low in 1 bis 2 Runden. In PK-05c endete die Kette erst mit einer Managerentscheidung, wie schon am 06.11. (Entwurfsänderung wirkt stärker als Modellwechsel).
- **Astra:** n = 1 vergleichbare Runde, gezielt auf die schwerste Aufgabe gelegt, ohne vorgeschalteten Testagenten, ohne Astra-Review. Beobachtet: weniger aktive Zeit und weniger Tokens als Opus high bei gleicher Befundzahl. Weder Überlegenheit noch Unterlegenheit belegt.
- **Nicht vergleichbar:** Aufgaben, Effort, Teststrategie, Limitpausen und Manageranteil unterscheiden sich; Codex-Kosten fehlen; je Modell 1 bis 4 Pakete.

## E. Empfehlung des Managers (Vorschlag, keine Entscheidung)
1. Neue Pakete mit Sonnet oder Sol medium beginnen; Opus nur bei unklarem Entwurf, nicht pauschal.
2. Enge Restbefunde (1 H oder 1 M) an Sonnet low oder Sol low geben.
3. Tritt ein Blocker derselben Klasse zum zweiten Mal auf (PK-05c R1 bis R3), zuerst Entwurfsfestlegung durch den Manager, danach erst Modellwechsel.
4. Astra nur mit unabhängigem Review und Testagenten erneut einsetzen, sonst bleibt ein Vergleich nicht möglich.

---

## Stand 06.11.2026 (bisheriger Inhalt, unverändert)

**Status:** Empfehlung des Managers, keine Entscheidung. Bis zur Nutzerfreigabe bleibt Sonnet Standard (E-07, E-09).

## Datenbasis
- **Modell, Effort, Tokens, Zeit:** Agentenprotokolle `~/.claude/projects/.../subagents/agent-*.jsonl` und `.meta.json`, ausgewertet mit `.local/reviews/agent_stats3.py`, Rohdaten `.local/reviews/agent_stats3.json`. Das Modell jeder Antwort ist protokolliert, die Zuordnung also belegt.
- **Effort der ersten Opus-Agenten:** nicht protokolliert (`effort: null`, geerbt). Ihre Stufe ist unbekannt.
- **Zeit:** aktive Agentenminuten aus Zeitstempeln (Lücken über 30 min entfernt, Einzellücken auf 5 min gedeckelt). Wandzeit ist wegen Warteschlange und zweier Limitpausen nicht vergleichbar.
- **Kosten:** API-Gegenwert, kein tatsächlicher Abo-Verbrauch. Preise aus der Skill-Tabelle (Stand 06.10.2026): Opus 5.5 $4/$20, Sonnet 5.5 $2/$10, Cache-Lesen je $0,20; Cache-Schreiben mit 1,25× Eingabepreis angenommen. Wie das Abo-Limit die Modelle gewichtet, ist nicht ermittelbar.
- **Codex:** Tokens aus den Logs; ein Lauf ohne Abschlusszähler (PK-02 Runde 1, Zeitlimit) fehlt in der Summe.

## A. Vergleichsaufgaben
Test- und Implementierungsagent je Aufgabe mit derselben Variante, Zuordnung vorab festgelegt (E-09).

| Aufgabe | Art | Variante | Runden bis FREIGABE | Befunde B/W(M)/K | Nachbesserungen | Agent-min | Codex-min | Tokens Ausgabe | API-Gegenwert | Codex-Tokens | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| V1 PK-05a Erkennung | Bildverarbeitung, Geometrie | Sonnet, Tests `high`, Impl. `medium` | 5 | 7 / 5 / 0 | 4 | 50,4 | 22,4 | 135.719 | $5,14 (+$0,70 abgebrochener Vorlauf) | 311.108 | FREIGABE mit Grenze |
| V2 PK-05b Automat | Zustandslogik, Bildfolgen | Opus 5.5 `low` | 5 | 1 / 11 / 0 | 4 | 53,8 | 22,9 | 124.128 | $6,98 | 235.867 | FREIGABE mit Grenzen |
| V3 PK-06 Server | API, Sicherheit | Opus 5.5 `low` | 2 | 0 / 2 / 2 | 1 | 21,1 | 6,3 | 89.141 | $3,80 | 118.436 | FREIGABE |
| V4 PK-07 UI | Browser-Logik, Layout | Sonnet `medium` | 6 | 0 / 9 / 3 | 5 | 37,7 | 15,6 | 84.666 | $2,83 | 249.487 | FREIGABE |

Alle vier nutzten dieselben Reviews; Nachbesserungen gingen an denselben Agenten zurück. V2 und V4 liefen teils über die Limitpause, ihre Agent-Minuten sind davon nicht betroffen.

**Summen:** Sonnet (V1+V4) 11 Runden, 24 Befunde, 7 Blocker, $7,97 (+$0,70), 88 Agent-min. Opus low (V2+V3) 7 Runden, 16 Befunde, 1 Blocker, $10,78, 75 Agent-min.

## B. Historischer Vergleich
| Paket | Tests + Implementierung | Nachbesserung | Runden | Befunde B/W(M)/K | Runde-1-Befunde | Erstfassung API-Gegenwert | Nachbesserung |
|---|---|---|---|---|---|---|---|
| PK-01 X01-Kern | Opus (Effort unbekannt) | Sonnet | 4 | 4 / 6 / 1 | 6 | $6,62 | $1,12 |
| PK-03 Kamera | Opus (Effort unbekannt) | Sonnet | 5 | 2 / 10 / 1 | 8 | $4,46 | $2,80 |
| PK-02 Persistenz | Sonnet | Sonnet | 6 | 2 / 14 / 2 | 10 | zusammen $2,89 | – |
| PK-04 Kalibrierung | Sonnet | Sonnet | 7 | 2 / 9+4 / 3 | 8 | zusammen $6,47 | – |

**Bewertung:** Kein Paket bestand Runde 1, unabhängig vom Modell. Sonnet-Pakete brauchten im Mittel 6,5 Runden, Opus-Pakete 4,5. Das ist kein belastbarer Modellunterschied:
- Die späteren Runden der Opus-Pakete fuhr bereits Sonnet.
- PK-02 prüfte Fehler-auf-Fehler-Pfade, PK-04 stieß auf ein Messproblem echter Kameras, das kein Modell lösen konnte: Die Kalibrierung weicht ohne Linsenentzerrung 2 bis 7 mm ab.
- Die Runde-1-Befundzahl unterscheidet sich kaum (6, 8 gegenüber 10, 8), Blocker gar nicht (2, 2 gegenüber 1, 2).

Pro Paket war Sonnet insgesamt günstiger: PK-02 $2,89 gegenüber PK-01 $7,74, trotz mehr Runden. Dem steht die größere Erstfassung von PK-01 gegenüber (473 Tests, 869 Zeilen beim ersten Stand).

## Neue Fehler durch Nachbesserungen
Belegt: PK-02 Runde 3 (alle 3 aus der Neuverbindung), V1 Runde 3 (Fallback-Regression), V2 Runde 2 (Laufzeit, Wackelzuordnung), V4 Runde 3 und 5 (Rennen, Wiederholschleife). V3 hatte keine. Mehrere dieser Fälle gehen auf Vorgaben des Managers zurück, sind also nicht allein dem Modell zuzurechnen. Das Muster „Heuristik abdichten“ erzeugte in allen Modellen neue Gegenfälle; Entwurfsänderungen des Managers beendeten sie jeweils (Events als JSON-Text, Store-Sperre, Basiswert je Kamera, drei Kameras für `SICHER`).

## C. Wirtschaftlichkeit
Bis zur Freigabe kostete Opus low in der Stichprobe rund 35 % mehr API-Gegenwert als Sonnet ($10,78 gegenüber $7,97; mit Vorlauf 24 %), bei 15 % weniger Agentenzeit und 36 % weniger Runden. Codex-Tokens: Opus low 354.303, Sonnet 560.595. Jede Runde kostet zusätzlich etwa 50.000 Codex-Tokens und Managerzeit; dieser Manageraufwand ist nicht je Aufgabe messbar. Sonnet arbeitet in viel mehr kleinen Schritten (144 gegenüber 64 Antworten), die Cache-Lesekosten bleiben dabei niedrig.

## D. Qualität
**Belegt:** Alle vier Aufgaben erreichten FREIGABE. Opus low hatte in der Stichprobe weniger Blocker (1 gegenüber 7) und mit V3 das einzige Paket mit nur einer Nachbesserung.

**Unsicher (n = 4, je Paar nur eine Aufgabe, unterschiedliche Fachgebiete):**
- V3 ist ein gängiges, gut spezifiziertes Problem; V4 hat viele Browser-Rennen.
- Die Blocker von V1 sind überwiegend adversariale Bildfälle, die V2 als Aufgabe gar nicht hatte.
- Das Vision-Paar ist bei Runden, Zeit und Befundzahl praktisch gleich (5 / 5, 50 / 54 min, 12 / 12).
- Prüfaufträge wurden in späten Runden enger und nannten akzeptierte Grenzen; das gilt für beide Varianten.
- Effortstufen waren nicht identisch (Sonnet `high` bei einem Testagenten).

## E. Empfehlung (vorläufig)
**Unterschiedliche Modelle je Aufgabenart, Sonnet bleibt Standard:**
1. Sonnet für Tests, UI, klar umrissene Pakete und alle Nachbesserungen.
2. Opus 5.5 `low` für die Erstimplementierung neuer, sicherheits- oder zustandskritischer Module mit vollständiger Schnittstelle.
3. Fällt ein Review zweimal negativ aus, entscheidet zuerst der Manager über eine Entwurfsänderung; ein Modellwechsel hilft dort nachweislich weniger.

**Grund:** Der Mehrpreis von etwa 24 bis 35 % ist klein gegenüber den eingesparten Runden, falls sich der Effekt bestätigt; belegt ist er noch nicht. Sonnet als Standard für alles bliebe eine vertretbare, günstigere Alternative.
