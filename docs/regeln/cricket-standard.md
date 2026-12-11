# Cricket Standard (Vorschlag, F3.10c1)

Regelversion `cricket-standard-v1`. Freigegeben durch den Nutzer am 02.12.2026 (E-133); der Modus erscheint als „Cricket Standard“.

## Ablauf und Wertung

- Zwei bis 16 Einzelspieler werfen reihum. Eine Aufnahme umfasst bis zu drei Darts. Sie endet beim bestätigten Ziehen oder mit „Nächster Spieler“. Auch eine leere Aufnahme zählt zur Runde. Teams und Bots sind ausgeschlossen.
- Alle starten mit null Marks und null Punkten. Ziele sind 15, 16, 17, 18, 19, 20 und Bull. Single, Double und Triple geben 1, 2 und 3 Marks. Single Bull (S25) gibt 1 Mark, Bull (D25) gibt 2 Marks. Andere Felder und MISS verbrauchen einen Dart ohne Wertung.
- Ein Ziel ist bei 3 Marks geschlossen. Soweit ein Dart mehr Marks bringt als zum Schließen nötig sind, bekommt der Werfer für jeden überzähligen Mark den Zielwert in Punkten, sofern mindestens ein Gegner dieses Ziel offen hat. Bull zählt dabei 25 Punkte je überzähligem Mark. Ist das Ziel bei allen geschlossen, erzielen weitere Treffer dort keine Punkte.
- Die Spielerkarten zeigen je Ziel 0 bis 3 Marks und die Punktzahl. Die Dartanzeige nennt die neu gebuchten Marks und Punkte.

## Spielende und Korrektur

- Wer alle Ziele geschlossen und mindestens so viele Punkte wie jeder Gegner hat, sperrt mit dem entscheidenden Dart die Aufnahme und gewinnt mit ihrer Bestätigung. Wer beim Schließen aller Ziele zurückliegt, spielt weiter.
- Das Rundenlimit beträgt standardmäßig 20. Zulässig sind 5 bis 50 vollständige Runden mit je einer Aufnahme pro Spieler. Mit „Kein Limit“ endet die Partie nur durch die Siegbedingung. Bei einem Limit gilt: Nach der letzten bestätigten Aufnahme gewinnt die höchste Punktzahl, bei Gleichstand die höhere Summe der Marks. Bleibt Gleichstand, endet das Spiel unentschieden.
- Eine Feldkorrektur berechnet die Wertung der späteren Darts neu. Auch nach Ende kann sie die letzte Aufnahme zur erneuten Bestätigung öffnen. Fällt ein Sieg durch die Korrektur in eine frühere, bereits bestätigte Aufnahme, werden spätere Darts ab dem Siegtreffer entwertet. Alle Aufnahmen mitsamt Spielerzuordnung und Reihenfolge bleiben erhalten. Nach einem Serverneustart gilt die bestehende Einschränkung für bereits beendete Spiele.

## Beispiele

- A wirft D20, T20 und T14. T20 schließt die 20 und bringt 40 Punkte, solange die 20 bei B offen ist. T14 zählt null. B schließt die 20 mit T20. In der nächsten Aufnahme bringen A T20, D25 und D25 zusammen 25 weitere Punkte und schließen Bull. A steht bei 65 Punkten.
- A schließt mit T15, T16, T17 und in der nächsten eigenen Aufnahme mit T18, T19, T20. Dazwischen hat B mit T20, S20, S20 die 20 geschlossen und 40 Punkte erzielt. A schließt danach Bull mit D25, S25 und bleibt zunächst bei 0 Punkten. In der nächsten eigenen Aufnahme bringen S15 und S25 zusammen 40 Punkte. A gewinnt mit Bestätigung bei 40 zu 40.
- Bei fünf Runden beginnt A mit T20, S20 und B mit T19, T18, T17. Alle weiteren Aufnahmen bleiben leer. A gewinnt 20 zu 0 trotz weniger Marks. Bei A T20, S19 und B T18 gewinnt A mit 4 zu 3 Marks. Bei A T20 und B T19 endet die Partie unentschieden.
