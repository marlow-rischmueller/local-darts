# Halve-It (Vorschlag, F3.10e1)

Regelversion `halve-it-v1`. Freigegeben durch den Nutzer am 02.12.2026 (E-133); der Modus erscheint als „Halve-It“.

## Ablauf und Wertung

- Der Modus unterstützt 1 bis 4 Einzelspieler. Die gemeinsame Aufstellung begrenzt Einzelpartien auf vier Plätze. Teams und Bots sind ausgeschlossen.
- Alle starten mit 40 Punkten. Die feste Zielfolge lautet **20, 16, Double, 17, Triple, 18, Bull, 19**. Jeder Spieler hat eine Aufnahme mit bis zu drei Darts je Ziel. Nach Bestätigung wechselt der Spieler. Nach dem letzten Spieler beginnt das nächste Ziel.
- Auf ein Zahlenziel zählen alle Ringe der Zahl. Auf Double zählen alle Doppel einschließlich D25, auf Triple alle Dreifachen. Auf Bull zählen S25 und D25. Jeder Treffer addiert seinen Feldwert.
- Bei Bestätigung ohne Zieltreffer halbiert sich der Stand einmal und wird abgerundet. Das gilt auch bei leeren Aufnahmen. Falsche Felder und MISS zählen 0. Bei einem Stand von 0 bleiben Fehlaufnahmen bei 0. Der nächste Treffer addiert wieder Punkte.

## Spielende und Korrektur

- Nach der letzten bestätigten Aufnahme gewinnt die höchste Summe. Bei gleicher Höchstsumme endet die Partie unentschieden.
- Eine Feldkorrektur berechnet die Aufnahme und spätere Aufnahmen einschließlich der Halbierungen neu. Reihenfolge und Spieler bleiben erhalten. Nach Spielende öffnet eine Feldänderung die Schlussaufnahme zur erneuten Bestätigung. Eine reine Positionsänderung lässt das Ergebnis bestehen. Wiederherstellung und Replay verwenden die gespeicherten Darts und Bestätigungen.

## Beispiele

- A wirft je Ziel S20/T20/D16, leer, D1/T20/D25, S17, D20/S18/MISS, T18/S19, S25/D25/S20 und S19. Nach den Bestätigungen lauten die Stände 120, 60, 112, 129, 64, 118, 193 und 212.
- A und B bestätigen je sieben leere Aufnahmen und stehen bei 0:0. Auf Ziel 19 trifft A S19, B wirft MISS. A gewinnt 19:0. Korrigiert B seinen letzten Dart nach dem Ende zu S19, entsteht nach erneuter Bestätigung ein 19:19.
- A startet mit S20, B mit D20. Nach fünf leeren Aufnahmen pro Spieler trifft A S25 und S19 in den letzten beiden Runden. B bestätigt eine leere Aufnahme und einen MISS. A gewinnt 45:0. Wird As S20 aus Runde 1 zu MISS korrigiert, gewinnt A nach erneuter Bestätigung 44:0, weil A nach den fünf Halbierungen mit 0 statt 1 Punkt in die Bull-Runde geht.
