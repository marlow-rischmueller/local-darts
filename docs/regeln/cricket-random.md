# Cricket Random (Vorschlag, F3.10c2, RULE-005)

Regelversion `cricket-random-v1`. Freigegeben durch den Nutzer am 02.12.2026 (E-133); der Modus erscheint als „Cricket Random“.

## Ablauf und Optionen

- Zwei bis 16 Einzelspieler werfen reihum. Eine Aufnahme umfasst bis zu drei Darts. Sie endet beim bestätigten Ziehen oder mit „Nächster Spieler“. Auch eine leere Aufnahme zählt zur Runde. Teams und Bots sind ausgeschlossen.
- Standardmäßig gehören sechs verschiedene Zahlen von 1 bis 20 und Bull zum Zielset. Die Anzahl ist von 3 bis 10 einstellbar. Die Option „Bull als Ziel“ bietet „Ohne Bull“ (`include_bull=0`) und „Mit Bull“ (`include_bull=1`). Bull wird zusätzlich zu den Zahlen aufgenommen.
- Die gespeicherte Match-ID bestimmt die Auswahl. Bei gleichem Match und gleichen Optionen ergibt sich beim Wiederherstellen und bei der Wiedergabe dasselbe Zielset. Alle Spieler haben dieselben Ziele, die ab Spielbeginn auf ihren Karten mit Marks und Punktzahl angezeigt werden.

## Wertung, Spielende und Korrektur

- Es gelten die [Standardregeln](cricket-standard.md). Single, Double und Triple geben 1, 2 und 3 Marks. Single Bull (S25) gibt 1 Mark, Bull (D25) gibt 2 Marks. Bei 3 Marks ist ein Ziel geschlossen. Solange mindestens ein Gegner das Ziel offen hat, bringt jeder überzählige Mark dem Werfer den Zielwert in Punkten (Bull 25). Felder außerhalb des Zielsets und MISS verbrauchen einen Dart ohne Wertung.
- Wer alle Ziele geschlossen und mindestens so viele Punkte wie jeder Gegner hat, sperrt mit dem entscheidenden Dart die Aufnahme und gewinnt mit ihrer Bestätigung. Im Rückstand spielt der Werfer weiter. Das Rundenlimit beträgt standardmäßig 20 und ist von 5 bis 50 einstellbar. Mit „Kein Limit“ endet die Partie nur durch die Siegbedingung. Bei einem Limit gilt: Nach der letzten bestätigten Aufnahme gewinnt die höchste Punktzahl, bei Gleichstand die höhere Summe der Marks. Bleibt Gleichstand, endet das Spiel unentschieden.
- Eine Feldkorrektur berechnet die Wertung der späteren Darts mit demselben Zielset neu und kann die letzte Aufnahme nach Spielende zur erneuten Bestätigung öffnen. Fällt ein Sieg dadurch in eine frühere, bereits bestätigte Aufnahme, werden spätere Darts ab dem Siegtreffer entwertet. Aufnahmen, Spielerzuordnung und Reihenfolge bleiben erhalten. Nach einem Serverneustart sind Korrekturen in bereits beendeten Spielen gesperrt.

## Beispiele

- Match-ID `cricket-example` ergibt bei Standardoptionen die Zahlen 1, 3, 6, 8, 9 und 19 sowie Bull. Match-ID `another-seed` ergibt 1, 4, 7, 11, 15 und 19 sowie Bull.
- Mit Match-ID `cricket-example`, drei Zahlen und ohne Bull stehen 3, 9 und 19 auf den Spielerkarten. A wirft D25, T19 und D19. D25 zählt null, T19 schließt die 19 und D19 bringt 38 Punkte. B schließt die 19 mit T19. A wirft T19, T3 und T9. T19 bringt keine weiteren Punkte. Mit Bestätigung gewinnt A bei 38 zu 0. Die Korrektur von T9 auf T20 öffnet die Aufnahme erneut, die 9 ist wieder offen.
- Beim selben Match mit Standardzielen und fünf Runden werfen A T19, S19 und B T3, T9. Alle späteren Aufnahmen bleiben leer. A gewinnt nach fünf Runden mit 19 zu 0, obwohl mehrere Ziele offen sind.
