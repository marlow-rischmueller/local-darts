# Cricket Hidden (Vorschlag, F3.10c2)

Regelversion `cricket-hidden-v1`. Freigegeben durch den Nutzer am 02.12.2026 (E-133); der Modus erscheint als „Cricket Hidden“.

## Ablauf und Aufdecken

- Zwei bis 16 Einzelspieler werfen reihum. Eine Aufnahme umfasst bis zu drei Darts. Sie endet beim bestätigten Ziehen oder mit „Nächster Spieler“. Auch eine leere Aufnahme zählt zur Runde. Teams und Bots sind ausgeschlossen.
- Die Match-ID bestimmt dasselbe gemeinsame Zielset wie bei [Cricket Random](cricket-random.md). Standard sind sechs verschiedene Zahlen von 1 bis 20 plus Bull. Einstellbar sind 3 bis 10 Zahlen sowie „Mit Bull“ oder „Ohne Bull“.
- Jedes Ziel erscheint auf allen Karten zunächst als „?“. Der erste gültige Treffer auf ein Ziel deckt es sofort für alle auf und gibt dem Werfer die Marks des Treffers. Bereits sichtbare Ziele stehen in Zahlenreihenfolge mit Bull am Ende, gefolgt von den Fragezeichen für die übrigen Ziele. Felder außerhalb des Zielsets und MISS verbrauchen einen Dart ohne Wertung.

## Wertung, Spielende und Korrektur

- Es gelten die [Standardregeln](cricket-standard.md). Single, Double und Triple geben 1, 2 und 3 Marks. Single Bull (S25) gibt 1 Mark, Bull (D25) gibt 2 Marks. Bei 3 Marks ist das Ziel geschlossen. Überzählige Marks bringen dem Werfer den Zielwert pro Mark (Bull 25), solange mindestens ein Gegner das Ziel offen hat.
- Wer alle Ziele geschlossen und mindestens so viele Punkte wie jeder Gegner hat, sperrt mit dem entscheidenden Dart die Aufnahme und gewinnt mit ihrer Bestätigung. Im Rückstand spielt der Werfer weiter. Das Rundenlimit beträgt standardmäßig 20 und ist von 5 bis 50 einstellbar. Mit „Kein Limit“ endet die Partie nur durch die Siegbedingung. Bei einem Limit gilt: Nach der letzten bestätigten Aufnahme gewinnt die höchste Punktzahl, bei Gleichstand die höhere Summe der Marks. Bleibt Gleichstand, endet das Spiel unentschieden.
- Die Wertung und die aufgedeckten Ziele ergeben sich aus den gültigen Darts. Entfällt durch Korrektur oder Entfernen der letzte gültige Treffer auf ein Ziel, wird es für alle wieder verdeckt. Wiederherstellen eines Darts oder Zurücksetzen einer Korrektur berechnet den Stand ebenfalls neu.
- Eine Feldkorrektur kann die letzte Aufnahme nach Spielende zur erneuten Bestätigung öffnen. Fällt ein Sieg dadurch in eine frühere, bereits bestätigte Aufnahme, werden spätere Darts ab dem Siegtreffer entwertet. Aufnahmen, Spielerzuordnung und Reihenfolge bleiben erhalten. Beim Wiederherstellen und bei der Wiedergabe gilt derselbe Stand der gültigen Treffer. Nach einem Serverneustart sind Korrekturen in bereits beendeten Spielen gesperrt.

## Beispiele

- Match-ID `cricket-example`, drei Zahlen, ohne Bull. Am Start sehen beide „? · ? · ?“. A wirft T20 und beide Anzeigen bleiben gleich. Eine Korrektur auf D3 zeigt bei A „3: 2 · ? · ?“, bei B „3: 0 · ? · ?“. Setzt A die Korrektur zurück, sehen beide wieder „? · ? · ?“.
- Mit derselben Match-ID, drei Zahlen und Bull wirft A T19, D19 und erhält 38 Punkte. B wirft S19, D25. Bei A sind „19: 3 · Bull: 0“ sichtbar, bei B „19: 1 · Bull: 2“, jeweils mit zwei Fragezeichen. Werden beide 19er von A zu Nichtzielen korrigiert, bleibt die 19 durch Bs Treffer sichtbar und As Punkte entfallen. Wird danach Bs S19 zu T9 korrigiert, erscheint die 9 und die 19 ist wieder verdeckt.
