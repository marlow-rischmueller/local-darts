# Bob’s 27 (Vorschlag, F3.10b1)

Regelversion `bobs-27-v1`. Bis zur Nutzerfreigabe erscheint der Modus als „Bob’s 27 (Vorschau)“.
Für diesen Modus gilt dieses Blatt anstelle des Abschnitts im [Trainingsblatt](training.md).

## Ablauf und Wertung

- 1 bis 4 Einzelspieler starten bei 27 Punkten. Die Runden führen von D1 bis D20. Standardmäßig folgt eine Runde auf das innere Bull (D25). Diese Runde ist abschaltbar.
- Pro Runde hat jeder verbleibende Spieler eine Aufnahme mit bis zu drei Darts auf dasselbe Double. Jeder Treffer addiert den Doublewert. Fehlwürfe verbrauchen einen Dart.
- Bei der Bestätigung einer Aufnahme ohne Treffer wird der Doublewert einmal abgezogen. Das gilt auch für eine manuell bestätigte leere Aufnahme. Wer bei der Bestätigung bei 0 oder darunter liegt, scheidet aus und wird ab dann übersprungen.

## Spielende und Korrektur

- Nach Bestätigung der letzten Aufnahme des letzten Ziels gewinnt der verbleibende Spieler mit den meisten Punkten. Ein Gleichstand bleibt ein Unentschieden. Scheiden alle aus, endet das Spiel ohne Sieger.
- Eine Feldkorrektur berechnet Treffer und Abzüge neu. Eine korrigierte Schlussaufnahme wird erneut bestätigt. Ändert eine Korrektur ein früheres Ausscheiden, kann die Wurfreihenfolge angepasst werden, solange danach keine Darts gespeichert sind. Bei späteren Darts meldet das Spiel einen historischen Konflikt und behält deren Ziele bei.

## Beispiele

- A wirft in Runde 1 S1, T1 und D2 und fällt auf 25 Punkte. Nach einer leeren D2-Aufnahme steht A bei 21. Zwei Treffer auf D3 erhöhen den Stand um 12 auf 33.
- Ohne Bull treffen A und B jedes Rundenziel einmal, B trifft D1 zweimal. B gewinnt mit 449 gegen 447. Wird Bs D20 auf MISS korrigiert, steht B vor der erneuten Bestätigung bei 409. Die Bestätigung zieht 40 ab und A gewinnt mit 447 gegen 369.
- Mit Bull treffen A und B jedes Ziel bis D20 einmal und werfen in ihrer letzten Aufnahme S25, D25, D25. Jeder erhält 100 Punkte für die beiden inneren Bull-Treffer. Beide enden bei 547 Punkten.
