# Round the World (Vorschlag, F3.10b2)

Regelversion `round-the-world-v1`. Freigegeben durch den Nutzer am 02.12.2026 (E-133); der Modus erscheint als „Round the World“.
Für diesen Modus gilt dieses Blatt anstelle des Abschnitts im [Trainingsblatt](training.md).

## Ablauf und Wertung

- 1 bis 4 Einzelspieler spielen die Ziele 1 bis 20 nacheinander. Standardmäßig folgt Bull als 21. Ziel. Die Option „Ohne Bull“ beendet die Partie nach Ziel 20.
- Jeder Spieler hat pro Ziel eine Aufnahme mit bis zu drei Darts. Nach bestätigter Entnahme oder „Nächster Spieler“ ist der nächste Spieler an der Reihe. Eine bestätigte leere Aufnahme ergibt null Punkte.
- Nur Treffer auf dem Rundenziel zählen. Single gibt 1, Double 2 und Triple 3 Punkte. Auf Bull zählen S25 und D25 mit 1 bzw. 2 Punkten.
- Nach der letzten bestätigten Aufnahme gewinnt die höchste Summe. Gleiche Höchstpunkte ergeben ein Unentschieden.

## Korrekturen und Wiederherstellung

Eine Korrektur wertet den Dart für sein ursprüngliches Rundenziel neu. Alle Aufnahmen behalten Spieler und Ziel.
Solange die beendete Partie im Server zur Korrektur verfügbar ist, öffnet eine Feldkorrektur die letzte Aufnahme zur erneuten Bestätigung. Beim Laden ergibt die Ereignisfolge dieselbe Wertung.

## Beispiele

- Runde 1 bringt A mit S1, D1, T1 sechs Punkte. B erzielt mit T20, T2, MISS null Punkte. Alle Aufnahmen für 2 bis 20 bleiben leer. Auf Bull addiert A mit S25, D25, T20 drei Punkte. B bestätigt leer. A gewinnt 9:0.
- Ohne Bull erzielt A mit T1 drei Punkte und B mit D20 zwei Punkte. Die übrigen Aufnahmen bleiben leer. Ändert A nach dem Ende T1 zu MISS, gewinnt B nach erneuter Bestätigung 2:0.
