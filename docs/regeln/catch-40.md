# Catch 40 (Vorschlag, F3.10d)

Regelversion `catch-40-v1`. Freigegeben durch den Nutzer am 02.12.2026 (E-133); der Modus erscheint als „Catch 40“.

## Ablauf und Wertung

- Jeder Spieler spielt die Startwerte 61 bis 100 der Reihe nach. Pro Ziel stehen bis zu zwei eigene Aufnahmen mit je höchstens drei Darts zur Verfügung. Die Spieler wechseln nach jeder bestätigten Aufnahme. Reicht die erste Aufnahme ohne Bust zum Checkout noch nicht aus, beginnt die zweite beim erreichten Rest.
- Ein Checkout erfordert exakt null mit einem Double oder dem inneren Bull. Ein negativer Rest, Rest 1 oder null ohne Double ist ein Bust. Checkout und Bust sperren die Aufnahme vorläufig. Nach der Bestätigung geht es zum nächsten Ziel. Das gilt auch nach der zweiten Aufnahme, wenn Rest bleibt.
- Ein Checkout mit zwei gewerteten Darts zählt 3 Punkte, mit drei Darts 2 Punkte, mit vier bis sechs Darts 1 Punkt. MISS zählt als Dart. Leere Slots zählen nicht, auch bei vorzeitiger Bestätigung. Bust und erfolglose Ziele zählen 0 Punkte.
- Jeder Spieler rückt nach Abschluss seines eigenen Ziels weiter. Wer Ziel 100 bereits abgeschlossen hat, gibt weitere Aufnahmen mit „Nächster Spieler“ weiter. Teams und Bots sind ausgeschlossen.

## Spielende und Korrektur

- Nach Bestätigung aller Ziele bis einschließlich 100 gewinnt die höchste Summe. Mehrere Spieler mit gleicher Höchstsumme spielen unentschieden.
- Eine Feldkorrektur berechnet auch spätere Aufnahmen gegen die daraus folgenden Ziele und Reste neu. Die Reihenfolge und die Zuordnung aller Aufnahmen bleiben erhalten. Darts nach einem neu entstandenen Checkout oder Bust in derselben Aufnahme werden bei dieser Wertung entwertet.
- Eine Feldkorrektur nach dem Ende öffnet die letzte Aufnahme zur erneuten Bestätigung. Falls ein Spieler danach noch Ziele offen hat, geht die Partie weiter. Eine reine Positionskorrektur belässt den Abschluss. Wiederherstellung und Replay ergeben denselben Spielstand.

## Beispiele

- Ziel 61 mit T17 und D5 ergibt 3 Punkte. S20, S1 und D20 ergeben 2 Punkte. S20, S1 und MISS in der ersten Aufnahme und D20 in der zweiten ergeben 1 Punkt. Werden bei derselben Folge nur S20 in der ersten und S1, D20 in der zweiten Aufnahme gebucht, ergeben drei Darts 2 Punkte.
- Auf Ziel 61 beendet T20 wegen Rest 1 die erste Aufnahme und das Ziel mit 0 Punkten. T18 und S7 erreichen null ohne Double und zählen ebenfalls 0 Punkte. Zwei leere Aufnahmen beenden das Ziel mit 0 Punkten.
- A und B bestätigen auf 61 bis 99 jeweils zwei leere Aufnahmen je Ziel. Auf 100 wirft A T20, D20 und erzielt 3 Punkte. B wirft T20, S20 und in seiner zweiten Aufnahme D10 für 2 Punkte. Nach Bestätigung gewinnt A mit 3:2. Die Korrektur von D10 auf S20 öffnet die Schlussaufnahme. Nach erneuter Bestätigung gewinnt A mit 3:0.
