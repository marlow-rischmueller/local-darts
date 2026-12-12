# Dart-Golf (MODE-008)

Freigegeben nach HW4 mit der HW4-Nacharbeit (E-154, 12.12.2026).

Regelversion `golf-v1`. Umsetzung nach E-142. Zur Auswahl stehen **9 Bahnen** (Standard) und **18 Bahnen**.

## Ablauf und Treffer

- 1 bis 4 Einzelspieler spielen jede Bahn in derselben Wurfreihenfolge. Teams und Bots sind ausgeschlossen. Das Ziel auf Bahn n ist das Segment n.
- Jeder hat bis zu drei Darts pro Bahn und kann nach jedem Dart einlochen (Aufnahme bestätigen). Ausschließlich der letzte Dart der Aufnahme bestimmt die Schläge. Bei einer leer bestätigten Aufnahme zählen 5 Schläge.

| Feld auf der Zielzahl | Schläge |
|---|---:|
| Double | 1 |
| Triple | 2 |
| Inneres Single | 3 |
| Äußeres Single | 4 |
| Jedes andere Feld oder MISS | 5 |

Das gebuchte Feld bestimmt Segment und Ring. Bei einem Single unterscheidet der Abstand zum Bull zwischen innen (unter 99,4 mm) und außen. Ohne gültige Position zählt der Dart als äußeres Single. Bei einem korrigierten Treffer zählt dessen korrigierte Position. Wie bei Monster Hunt öffnet eine **reine Positionskorrektur** (gleiches Feld, z. B. Single innen statt außen) nach Spielende die Schlussaufnahme nicht; die Bestätigung bleibt gültig, auch wenn sich dadurch Schlagzahl oder Sieger ändern. Eine Feldänderung öffnet die Schlussaufnahme wie gewohnt.

## Spielende und Korrektur

- Nach Bestätigung aller regulären Bahnen gewinnt die niedrigste Schlagzahl. Bei Gleichstand folgt ein Bull-Stechen mit jeweils bis zu drei Darts. Wieder zählt der letzte Dart einer Aufnahme. Doppelbull zählt 1 Schlag, Outer Bull 2, jedes andere Feld und eine leere Aufnahme 3 Schläge.
- Die Wurfreihenfolge bleibt auch im Stechen vollständig erhalten. Wer bereits ausgeschieden ist, kann seine Aufnahme leer bestätigen. Nur die im Gleichstand verbliebenen Spieler werden gewertet. In jedem Stechdurchgang bleiben die Spieler mit der niedrigsten Schlagzahl dieses Durchgangs im Rennen. Die regulären Summen bleiben dabei gleich.
- Es gibt höchstens drei Stechrunden. Besteht danach noch Gleichstand, gewinnt der Erste der verbliebenen Gleichplatzierten in Wurfreihenfolge.
- Korrekturen berechnen Bahnwertungen und Stechen neu. Aufnahmen behalten ihre Zuordnung. Wenn eine Korrektur bereits einen früheren Durchgang entscheidet, bleibt diese Entscheidung beim Nachrechnen späterer Aufnahmen erhalten. Eine Feldänderung nach Spielende öffnet die Schlussaufnahme zur erneuten Bestätigung.

## Beispiel

A und B spielen neun Bahnen mit Match-ID `golf-beispiel`. A wirft auf Bahn 1 D1 und bestätigt, B bestätigt leer. Bis auf einen MISS von B auf Bahn 9 bestätigen beide die folgenden Aufnahmen leer. A gewinnt mit 41 Schlägen gegen 45.

Die Korrektur des letzten MISS zu D9 öffnet Bs Schlussaufnahme. B bestätigt den Treffer. Bei 41:41 folgt das Bull-Stechen. Beide werfen im ersten Durchgang Outer Bull. Im zweiten Durchgang wirft A Doppelbull, B erst MISS und danach Outer Bull. A gewinnt diesen Durchgang mit 1 zu 2 Schlägen und damit das Spiel.

A, B, C und D bestätigen alle neun regulären Bahnen leer. Im Stechen werfen alle je Aufnahme drei MISS. Nach drei Stechrunden (36 Fehlwürfen) gewinnt A durch die Wurfreihenfolge. Weitere Wurfversuche werden abgelehnt. Eine Korrektur des letzten MISS zu Doppelbull öffnet die Schlussaufnahme. Nach Bestätigung gewinnt D. Wird dieser Dart wieder zu MISS korrigiert und bestätigt, gewinnt erneut A.

## Herkunft

Eigenständiger Entwurf in [Neue Arcade-Spiele](arcade-entwuerfe.md), Abschnitt 3.
