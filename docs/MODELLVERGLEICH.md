# Modellvergleich Subagenten (Stand 06.11.2026)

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
