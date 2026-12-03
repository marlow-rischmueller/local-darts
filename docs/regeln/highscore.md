# Highscore (Vorschlag, F3.10d)

Regelversion `highscore-v1`. Freigegeben durch den Nutzer am 02.12.2026 (E-133); der Modus erscheint als „Highscore“.

## Ablauf und Wertung

- Highscore ist ein Preset von [Count Up](count-up.md) mit Einzelwertung für einen oder mehrere Spieler. Beide addieren die regulären Feldpunkte. Highscore bietet 1 bis 30 Aufnahmen pro Spieler, standardmäßig 10. Count Up bietet 1 bis 20 Runden, standardmäßig 8, und unterstützt Teams. Highscore unterstützt weder Teams noch Bots.
- Alle starten bei 0. Die Spieler wechseln nach jeder bestätigten Aufnahme. Jeder hat bis zu drei Darts pro Aufnahme. MISS und leere Aufnahmen zählen 0. Es gibt keinen Bust.

## Spielende und Korrektur

- Nach der letzten bestätigten Aufnahme gewinnt die höchste Summe. Gleichstand an der Spitze ergibt ein Unentschieden.
- Feldkorrekturen berechnen die Summen neu. Eine Feldänderung nach Spielende öffnet die Schlussaufnahme zur erneuten Bestätigung. Die Reihenfolge und Zuordnung der Aufnahmen bleiben erhalten. Eine reine Positionskorrektur belässt den Abschluss. Wiederherstellung und Replay verwenden die gespeicherten Darts und Bestätigungen.

## Beispiele

- Zwei Aufnahmen pro Spieler. A wirft T20, D25 und S25, B wirft dreimal D20. A bestätigt in Runde zwei eine leere Aufnahme. B wirft S20 und gewinnt 140:135. Wird S20 nach Ende zu MISS korrigiert, gewinnt A nach erneuter Bestätigung 135:120.
- In einer Runde mit einer leeren Aufnahme pro Spieler endet die Partie 0:0 ohne Sieger.
