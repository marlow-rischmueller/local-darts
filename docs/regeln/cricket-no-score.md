# Cricket No Score (Vorschlag, F3.10c1)

Regelversion `cricket-no-score-v1`. Freigegeben durch den Nutzer am 02.12.2026 (E-133); der Modus erscheint als „Cricket No Score“.

## Ablauf und Wertung

- Zwei bis vier Einzelspieler werfen reihum bis zu drei Darts je Aufnahme. Bestätigtes Ziehen oder „Nächster Spieler“ beendet die Aufnahme. Teams und Bots sind ausgeschlossen.
- Ziele sind 15 bis 20 und Bull. Single, Double und Triple geben 1, 2 und 3 Marks. S25 gibt 1 Mark, D25 gibt 2 Marks. Andere Felder und MISS verbrauchen einen Dart ohne Wirkung.
- Bei 3 Marks ist ein Ziel geschlossen. Überzählige Marks verfallen, auch wenn Gegner das Ziel noch offen haben. Die Spielerkarten zeigen je Ziel 0 bis 3 Marks und stets 0 Punkte. Je Dart werden nur neu gebuchte Marks angezeigt.

## Spielende und Korrektur

- Wer zuerst alle sieben Ziele schließt, sperrt mit dem letzten Treffer sofort die Aufnahme und gewinnt mit deren Bestätigung. Die Partie hat kein Rundenlimit.
- Eine Feldkorrektur berechnet die Marks ab dem korrigierten Dart neu. Sie kann die letzte Aufnahme nach Spielende öffnen. Ergibt eine Korrektur einen früheren Sieg in einer bereits bestätigten Aufnahme, verlieren die Darts danach ihre Wertung. Bestätigte Leeraufnahmen, Wurf-IDs, Reihenfolge und Spielerzuordnung bleiben erhalten. Nach einem Serverneustart gilt die bestehende Einschränkung für bereits beendete Spiele.

## Beispiele

- A wirft D20, T20, T20. Der erste Dart bringt zwei Marks, der zweite schließt das Ziel mit einem Mark, der dritte bringt null. A und B stehen bei 0 Punkten.
- A schließt T15, T16, T17 und in der nächsten eigenen Aufnahme T18, T19, T20. B trifft in der ersten Aufnahme T18, T19, T20 und in der zweiten D25, MISS. A gewinnt mit Bestätigung von D25, S25. Die Korrektur von S25 auf MISS öffnet Bull und die letzte Aufnahme wieder.
- In derselben Ausgangslage für A enthält dessen Bull-Aufnahme D25, MISS, T20. Nach zwei bestätigten Leeraufnahmen wirft B T17. Korrigiert man den ursprünglichen MISS zu S25, gewinnt A rückwirkend in der bestätigten Bull-Aufnahme. Der folgende T20 von A und der T17 von B bleiben gebucht und werden entwertet. Die Rückkorrektur zu MISS stellt die Wertung von B wieder her.
