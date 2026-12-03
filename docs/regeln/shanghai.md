# Shanghai (Vorschlag, F3.10e1)

Regelversion `shanghai-v1`. Freigegeben durch den Nutzer am 02.12.2026 (E-133); der Modus erscheint als „Shanghai“.

## Ablauf und Wertung

- Der Modus unterstützt 1 bis 4 Einzelspieler. Die gemeinsame Aufstellung begrenzt Einzelpartien auf vier Plätze. Teams und Bots sind ausgeschlossen.
- Alle starten mit 0 Punkten. Das Standardspiel dauert sieben Runden, wählbar sind 1 bis 20. Runde n zielt auf Zahl n. Jeder Spieler hat pro Runde eine Aufnahme mit bis zu drei Darts. Nach jeder Bestätigung wechselt der Spieler. Nach dem letzten Spieler beginnt die nächste Runde.
- Auf der Zielzahl zählen Single, Double und Triple den einfachen, doppelten und dreifachen Zahlenwert. Andere Felder, MISS und leere Aufnahmen bringen 0 Punkte.

## Spielende und Korrektur

- Single, Double und Triple derselben Zielzahl in einer Aufnahme ergeben in beliebiger Reihenfolge einen Shanghai. Die Aufnahme sperrt. Die Bestätigung beendet die Partie mit diesem Spieler als Sieger, unabhängig von der Punktesumme.
- Ohne Shanghai entscheidet die höchste Summe nach der letzten bestätigten Aufnahme. Bei gleicher Höchstsumme endet die Partie unentschieden.
- Eine Feldkorrektur berechnet die Punkte der betroffenen und späteren Aufnahmen neu. Aufnahmen behalten Reihenfolge und Spieler. Ein neuer Shanghai kann in einer offenen Aufnahme entstehen. Bei bereits bestätigten früheren Aufnahmen werden nur die Punkte korrigiert, weil ein rückwirkender Sofortsieg über die gemeinsame Schnittstelle spätere leere Aufnahmen verwerfen könnte.
- Nach Spielende öffnet eine Feldänderung die Schlussaufnahme zur erneuten Bestätigung. Dabei kann ein Shanghai entfallen oder neu entstehen. Eine reine Positionsänderung lässt das Ergebnis bestehen. Wiederherstellung und Replay verwenden die gespeicherten Darts und Bestätigungen.

## Beispiele

- Standardspiel A gegen B. A wirft T20, D1, S1 und erhält 3 Punkte. B wirft dreimal T1 und erhält 9 Punkte. In Runde 2 wirft A T2, S2, D2 und gewinnt mit Bestätigung bei einem Stand von 15:9. Wird D2 nach Spielende zu S2 korrigiert, öffnet sich die Aufnahme bei 13:9. Nach Bestätigung ist B auf Ziel 2 an der Reihe.
- Bei einer Runde wirft A T1, D1, T20 und B T1, S1. A gewinnt 5:4. Eine Korrektur von Bs S1 zu D1 führt nach erneuter Bestätigung zum Unentschieden bei 5:5.
- A bestätigt in Runde 1 S1, D1, MISS. Wird der MISS erst nach weiteren Aufnahmen zu T1 korrigiert, erhält A 6 Punkte für Runde 1. Die Partie läuft mit den späteren Aufnahmen weiter.
