# Cricket Tactics (Vorschlag, F3.10c2)

Regelversion `cricket-tactics-v1`. Freigegeben durch den Nutzer am 02.12.2026 (E-133); der Modus erscheint als „Cricket Tactics“.

## Ablauf und Wertung

- Zwei bis 16 Einzelspieler werfen reihum. Eine Aufnahme umfasst bis zu drei Darts. Sie endet beim bestätigten Ziehen oder mit „Nächster Spieler“. Auch eine leere Aufnahme zählt zur Runde. Teams und Bots sind ausgeschlossen.
- Ziele sind die Zahlen 10 bis 20 sowie Bull. Die Spielerkarten zeigen je Ziel 0 bis 3 Marks und die Punktzahl. Die Dartanzeige nennt die neu gebuchten Marks und Punkte.
- Gewertet wird wie bei [Cricket Standard](cricket-standard.md). Single, Double und Triple ergeben 1, 2 und 3 Marks. Single Bull (S25) gibt 1 Mark, Bull (D25) gibt 2 Marks. Andere Felder und MISS verbrauchen einen Dart ohne Wertung.
- Bei 3 Marks ist ein Ziel geschlossen. Überzählige Marks bringen dem Werfer den Zielwert pro Mark, solange mindestens ein Gegner dieses Ziel offen hat. Bull zählt dabei 25 Punkte je überzähligem Mark.

## Spielende und Korrektur

- Wer alle zwölf Ziele geschlossen und mindestens so viele Punkte wie jeder Gegner hat, sperrt mit dem entscheidenden Dart die Aufnahme und gewinnt mit ihrer Bestätigung. Wer beim Schließen aller Ziele zurückliegt, spielt weiter.
- Das Rundenlimit beträgt standardmäßig 20 und ist von 5 bis 50 einstellbar. Mit „Kein Limit“ endet die Partie nur durch die Siegbedingung. Bei einem Limit gilt: Nach der letzten bestätigten Aufnahme gewinnt die höchste Punktzahl, bei Gleichstand die höhere Summe der Marks. Bleibt Gleichstand, endet das Spiel unentschieden.
- Eine Feldkorrektur berechnet die Wertung der späteren Darts neu und kann die letzte Aufnahme nach Spielende zur erneuten Bestätigung öffnen. Fällt ein Sieg dadurch in eine frühere, bereits bestätigte Aufnahme, werden spätere Darts ab dem Siegtreffer entwertet. Aufnahmen, Spielerzuordnung und Reihenfolge bleiben erhalten. Nach einem Serverneustart sind Korrekturen in bereits beendeten Spielen gesperrt.

## Beispiele

- A wirft T9, T10 und D10. T9 zählt null, T10 schließt die 10 und D10 bringt 20 Punkte. B schließt die 10 mit T10. In der nächsten Aufnahme bringt A ein weiterer Treffer auf die 10 null Punkte.
- Sind für A alle Zahlen geschlossen und A liegt vorne, schließt D25, S25 auch Bull. Die Aufnahme ist gesperrt. Mit der Bestätigung gewinnt A. Eine Korrektur des S25 zu T9 öffnet die Aufnahme wieder und lässt Bull bei 2 Marks stehen.
- Nach fünf Runden mit A T10, S10 und B T11, T12 sowie ansonsten leeren Aufnahmen gewinnt A mit 10 Punkten trotz weniger Marks. Bei A T10, S11 und B T12 gewinnt A mit 4 zu 3 Marks. Bei A T10 und B T11 endet die Partie unentschieden.
