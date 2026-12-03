# Bermuda-Dreieck (Vorschlag, F3.10e1)

Regelversion `bermuda-v1`. Freigegeben durch den Nutzer am 02.12.2026 (E-133); der Modus erscheint als „Bermuda-Dreieck“.

## Ablauf und Wertung

- Der Modus unterstützt 1 bis 4 Einzelspieler. Die gemeinsame Aufstellung begrenzt Einzelpartien auf vier Plätze. Teams und Bots sind ausgeschlossen.
- Alle starten mit 40 Punkten. Die feste Zielfolge lautet **12, 13, 14, Double, 15, 16, 17, Triple, 18, 19, 20, 25, 50**. Jeder Spieler hat je Ziel eine Aufnahme mit bis zu drei Darts. Nach Bestätigung wechselt der Spieler. Nach dem letzten Spieler beginnt das nächste Ziel.
- Auf ein Zahlenziel von 12 bis 20 zählen alle Ringe der Zahl. Double umfasst alle Doppel einschließlich D25, Triple alle Dreifachen. Ziel 25 ist das äußere Bull (S25), Ziel 50 das innere Bull (D25). Treffer addieren den Feldwert.
- Wie bei [Halve-It](halve-it.md) halbiert sich der Stand bei Bestätigung einer Aufnahme ohne Zieltreffer einmal, abgerundet. Das gilt auch für eine leere Aufnahme und für Würfe auf das jeweils andere Bull-Feld. Ein Stand von 0 kann mit dem nächsten Treffer wieder steigen.

## Spielende und Korrektur

- Nach der letzten bestätigten Aufnahme gewinnt die höchste Summe. Bei gleicher Höchstsumme endet die Partie unentschieden.
- Eine Feldkorrektur berechnet die Aufnahme und spätere Aufnahmen einschließlich der Halbierungen neu. Reihenfolge und Spieler bleiben erhalten. Nach Spielende öffnet eine Feldänderung die Schlussaufnahme zur erneuten Bestätigung. Eine reine Positionsänderung lässt das Ergebnis bestehen. Wiederherstellung und Replay verwenden die gespeicherten Darts und Bestätigungen.

## Beispiele

- A wirft je Ziel S12, S13, MISS, D20/S14, S15, D16, S17, T1/D20, S18, S19, S20, D25/S25 und S25/D25. Nach den Bestätigungen lauten die Stände 52, 65, 32, 72, 87, 119, 136, 139, 157, 176, 196, 221 und 271.
- A und B bestätigen je zwölf leere Aufnahmen und stehen bei 0:0. Auf Ziel 50 wirft A S25, B trifft D25 und gewinnt 50:0. Wird Bs D25 nach dem Ende zu S25 korrigiert, entsteht nach erneuter Bestätigung ein 0:0.
