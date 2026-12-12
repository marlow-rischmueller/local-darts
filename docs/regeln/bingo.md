# Dart-Bingo (MODE-008)

Freigegeben nach HW4 mit der HW4-Nacharbeit (E-154, 12.12.2026).

Regelversion `bingo-v2` für neue Partien. Zur Auswahl stehen **Reihe** (Standard) und **Volle Karte**.

## Schwierigkeit

| Stufe | Felder der gemeinsamen Karte |
|---|---|
| **Einfach** (Standard) | Acht Singles und Bull in der Mitte |
| **Mittel** | Zwei bis drei Double, fünf bis sechs Singles und Bull in der Mitte |
| **Schwer** | Drei Triple links, drei Double in der mittleren Spalte, zwei Singles und Bull rechts |

Regelversion, Match-ID und Schwierigkeitsstufe legen die Karte fest. Bei Mittel bestimmt die Match-ID auch, ob zwei oder drei Double vorkommen. Jedes konkrete Trefferfeld kommt nur einmal vor.

## Ablauf und Treffer

- 1 bis 4 Einzelspieler spielen höchstens 15 Runden. Jeder wirft pro Runde bis zu drei Darts. Mit der Bestätigung wechselt der Wurf zum nächsten Spieler. Teams und Bots sind ausgeschlossen.
- Alle spielen dieselbe 3×3-Karte und markieren ihre eigenen Treffer.
- Beide Single-Ringe des angegebenen Segments zählen für ein Single-Feld. Outer Bull markiert Bull. Doppelbull markiert Bull und als Joker das erste noch freie andere Feld derselben Zeile von links nach rechts. Der Joker zählt auch bei bereits markiertem Bull. Wiederholte Treffer auf ein markiertes Feld sowie MISS bringen kein weiteres Feld.
- Stehen S10, Bull und S6 in der mittleren Zeile, markiert der erste Doppelbull Bull und S10. Ein weiterer Doppelbull markiert S6.

## Spielende und Korrektur

- In der Variante Reihe gewinnt die erste vollständige waagrechte, senkrechte oder diagonale Dreierreihe. In der Variante Volle Karte müssen alle neun Felder markiert sein. Der entscheidende Treffer sperrt die Aufnahme, die Bestätigung macht den Sieg gültig.
- Nach 15 Runden gewinnt bei unvollständigem Spielziel die höchste Anzahl markierter Felder. Bei Gleichstand zählt, wer diese Anzahl zuerst erreicht hat. Haben alle Beteiligten von Beginn an denselben Wert (null Felder), entscheidet die Wurfreihenfolge.
- Eine Korrektur berechnet alle Markierungen einschließlich der Jokerwahl neu. Liegt der entscheidende Dart dadurch früher in einer Aufnahme, sind die restlichen Darts dieser Aufnahme und sämtliche Darts späterer Aufnahmen entwertet. Diese Treffer zählen weder für Karten noch für Statistik. Historische Aufnahmen bleiben ihren Spielern zugeordnet, auch wenn eine Korrektur einen früheren Sieg ergibt. Entfällt der frühere Sieg durch eine weitere Korrektur, werden die späteren Treffer wieder gewertet. Eine Feldänderung nach Spielende öffnet die Schlussaufnahme zur erneuten Bestätigung.

## Wiedergabe gespeicherter Partien mit `bingo-v1`

Bei `bingo-v1` bestimmen die Regelversion und die Match-ID dieselbe Karte wie bisher. Die Karte hat den Aufbau der heutigen Stufe Schwer. Doppelbull markiert Bull und das erste freie Feld links davon, zuerst das Triple und dann das Double. Revanchen aus `bingo-v1` starten mit `bingo-v2` auf Schwer.

A und B spielen in `bingo-v1` mit Match-ID `bingo-beispiel`.

| | | |
|---|---|---|
| T17 | D9 | S1 |
| T6 | D1 | S4 |
| T5 | D8 | Bull |

In der Variante Reihe gewinnt A nach T17, D9 und S1 mit der ersten bestätigten Aufnahme. Eine Korrektur von S1 zu MISS öffnet diese Aufnahme wieder. Nach der Bestätigung ist B an der Reihe.

A wirft T17, D9 und MISS, danach gewinnt B mit T6, D1 und S4. Wird As MISS zu S1 korrigiert, öffnet sich Bs Schlussaufnahme. Bs drei Darts sind entwertet, Karte und Statistik zeigen A mit drei und B mit null markierten Feldern. Nach Bestätigung gewinnt A. Eine erneute Korrektur von As S1 zu MISS wertet Bs Treffer wieder. Nach Bestätigung gewinnt B mit drei markierten Feldern gegen zwei.

In der Variante Volle Karte wirft A zunächst T17, D9 und S1, in der zweiten Runde T6, D1 und S4 und in der dritten Runde zweimal Doppelbull. Der erste Doppelbull markiert Bull und T5, der zweite D8. B bestätigt alle Aufnahmen leer. A gewinnt nach Bestätigung mit neun markierten Feldern.

## Herkunft

Eigenständiger Entwurf in [Neue Arcade-Spiele](arcade-entwuerfe.md), Abschnitt 2.
