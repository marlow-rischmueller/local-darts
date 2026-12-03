# 170er-Finish (Vorschlag, F3.10b2)

Regelversion `finish-170-v1`. Freigegeben durch den Nutzer am 02.12.2026 (E-133); der Modus erscheint als „170er-Finish“.
Für diesen Modus gilt dieses Blatt anstelle des Abschnitts im [Trainingsblatt](training.md).

## Ablauf und Wertung

- 1 bis 4 Einzelspieler haben 1 bis 50 Versuche pro Person. Standard sind 10. Jeder Versuch startet bei 170 und umfasst eine Aufnahme mit bis zu drei Darts.
- Double Out erfordert exakt null Rest mit einem Double oder dem inneren Bull. Negativer Rest, Rest 1 oder null ohne Double ergibt einen Bust. Eine bestätigte Aufnahme mit Rest oder eine bestätigte leere Aufnahme zählt ebenfalls als Fehlversuch. Nach der Bestätigung startet der nächste Versuch bei 170.
- Wenn in der laufenden Aufnahme ein Checkout möglich ist, zeigt die Spielkarte den Vorschlag an. Zu Beginn ist das T20, T20, Bull.
- Nach dem letzten Versuch entscheidet die Zahl erfolgreicher Checkouts. Bei gleicher Versuchszahl entspricht sie der Rangfolge nach Erfolgsquote. Gleiche Höchstwerte ergeben ein Unentschieden.

## Korrekturen und Wiederherstellung

Eine Feldkorrektur ändert das Ergebnis der betroffenen Aufnahme. Alle anderen Aufnahmen behalten ihren Startwert und ihre Wertung.
Solange die beendete Partie im Server zur Korrektur verfügbar ist, öffnet eine Feldkorrektur die letzte Aufnahme zur erneuten Bestätigung. Beim Laden ergibt dieselbe Ereignisfolge wieder dieselbe Wertung.

## Beispiele

- A wirft T20, T20, S25 und bestätigt mit 25 Rest. Der zweite Versuch beginnt wieder bei 170. T20, T20, D25 ergibt einen Erfolg und bei zwei Versuchen 50 Prozent. Eine nachträgliche Korrektur von D25 auf S25 ändert die Quote nach erneuter Bestätigung auf null Prozent.
- T20, T20, T17 überwirft 170. T20, D25, T20 erreicht null ohne Double. Beide Aufnahmen scheitern per Bust. T20, T18, T18 lässt 2 Rest und scheitert mit Bestätigung der Aufnahme. Der jeweils nächste Versuch startet bei 170.
