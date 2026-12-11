# Cricket Cut-Throat (Vorschlag, F3.10c1)

Regelversion `cricket-cut-throat-v1`. Freigegeben durch den Nutzer am 02.12.2026 (E-133); der Modus erscheint als „Cricket Cut-Throat“.

## Ablauf und Wertung

- Zwei bis 16 Einzelspieler werfen reihum bis zu drei Darts je Aufnahme. Bestätigtes Ziehen oder „Nächster Spieler“ beendet die Aufnahme. Auch eine leere Aufnahme zählt zur Runde. Teams und Bots sind ausgeschlossen.
- Alle starten mit null Marks und null Punkten. Ziele sind 15 bis 20 und Bull. Single, Double und Triple geben 1, 2 und 3 Marks. S25 gibt 1 Mark, D25 gibt 2 Marks. Andere Felder und MISS verbrauchen einen Dart ohne Wertung.
- Ein Ziel ist bei 3 Marks geschlossen. Jeder überzählige Mark, auch auf dem Dart zum Schließen, belastet **jeden Gegner mit offenem Ziel** mit dem Zielwert in Punkten. Bei Bull sind das 25 Punkte je Mark. Der Werfer und Gegner mit geschlossenem Ziel erhalten dadurch keine Punkte.
- Die Spielerkarten zeigen je Ziel 0 bis 3 Marks und die Punktzahl. Beim Dart stehen neu gebuchte Marks und die Punkte je betroffenem Gegner.

## Spielende und Korrektur

- Wer alle Ziele geschlossen und höchstens so viele Punkte wie jeder Gegner hat, gewinnt mit Bestätigung der Aufnahme. Sobald ein Dart diese Bedingung erfüllt, ist die Aufnahme gesperrt. Der Sieg kann auch während einer gegnerischen Aufnahme vorbereitet werden, wenn Strafpunkte die Rangfolge ändern. Erfüllen durch denselben Dart mehrere Spieler die Bedingung, gewinnt der Spieler, der in der Wurfreihenfolge zuerst kommt (Vorschlag, zur Freigabe).
- Das Rundenlimit beträgt standardmäßig 20, einstellbar von 5 bis 50 vollständigen Runden. Mit „Kein Limit“ endet die Partie nur durch die Siegbedingung. Bei einem Limit gilt: Nach der letzten Bestätigung gewinnt die niedrigste Punktzahl, bei Gleichstand die höhere Summe der Marks. Bleibt Gleichstand, endet das Spiel unentschieden.
- Eine Feldkorrektur berechnet neu, für wen Ziele offen waren und wem spätere Darts Punkte geben. Sie kann die letzte Aufnahme nach Spielende zur erneuten Bestätigung öffnen. Bei einem vorgezogenen Sieg in einer bereits bestätigten Aufnahme bleiben die Folgeaufnahmen samt Wurfreihenfolge und Spielerzuordnung erhalten. Darts nach dem Siegtreffer werden entwertet. Nach einem Serverneustart gilt die bestehende Einschränkung für bereits beendete Spiele.

## Beispiele

- A wirft T19, T19. B, C und D erhalten je 57 Punkte. B schließt mit T19, C trifft D19. D wirft D19, T19. Der letzte Dart schließt für D und gibt C weitere 38 Punkte. Sobald C die 19 schließt, ist das Ziel für alle tot.
- A schließt T15, T16, T17, B wirft T20, S20, S20 und belastet A mit 40 Punkten. A schließt T18, T19, T20, B bestätigt leer. A schließt Bull mit D25, S25 und hat noch zu viele Punkte zum Sieg. Nach einer weiteren leeren Aufnahme von B wirft A S15 und S25. B erhält zusammen 40 Punkte. A gewinnt mit Bestätigung bei 40 zu 40.
- Bei fünf Runden beginnt A mit T20, S20 und B mit T19, T18, T17. Alle weiteren Aufnahmen bleiben leer. A gewinnt 0 zu 20 trotz weniger Marks. Bei A T20, S19 und B T18 gewinnt A mit 4 zu 3 Marks. Bei A T20 und B T19 endet die Partie unentschieden.
