# Checkout Training (Vorschlag, F3.10d)

Regelversion `checkout-training-v1`. Freigegeben durch den Nutzer am 02.12.2026 (E-133); der Modus erscheint als „Checkout Training“.

## Ablauf und Wertung

- Jeder Spieler hat 1 bis 50 Versuche mit je einer Aufnahme und bis zu drei Darts, standardmäßig 10 Versuche. Alle Versuche beginnen beim gewählten festen Startwert, standardmäßig 170. Damit entspricht die Wertung dem [170er-Finish](training.md#170er-finish-finish-170-v1-mode-009).
- Erlaubt sind ganzzahlige Startwerte von 2 bis 170, die mit bis zu drei Darts im Double Out lösbar sind. Die Werte 159, 162, 163, 165, 166, 168 und 169 sind deshalb ausgeschlossen.
- Exakt null mit Double oder innerem Bull ist ein Erfolg. Ein negativer Rest, Rest 1 oder null ohne Double ist ein Bust und beendet den Versuch sofort vorläufig. Auch Checkout, drei geworfene Darts oder manuelle Bestätigung beenden den Versuch. Eine bestätigte leere Aufnahme zählt als Fehlversuch. Teams und Bots sind ausgeschlossen.
- Die Erfolgsquote sind erfolgreiche Checkouts geteilt durch bestätigte Versuche pro Spieler. Ohne bestätigten Versuch bleibt die Quote offen.

## Spielende und Korrektur

- Nach der letzten bestätigten Aufnahme gewinnt die höchste Erfolgsquote. Bei gleicher höchster Quote endet die Partie unentschieden.
- Feldkorrekturen berechnen Erfolg und Quote neu. Reihenfolge und Spielerzuordnung bleiben erhalten. Eine Feldänderung nach Ende öffnet die letzte Aufnahme zur erneuten Bestätigung. Eine reine Positionskorrektur belässt den Abschluss. Wiederherstellung und Replay verwenden den gespeicherten Startwert.

## Beispiele

- Startwert 40, zwei Versuche. A wirft im ersten Versuch T20 (Bust) und im zweiten D20. B wirft zweimal D20 und gewinnt mit 100 % gegen 50 %. Wird Bs letzter D20 nach Spielende zu S20 korrigiert, endet die Partie nach erneuter Bestätigung mit zweimal 50 % unentschieden.
- Startwert 2 gelingt mit D1. Auf 170 schließen T20, T20 und inneres Bull ab. Bei äußerem Bull bleiben 25 Rest und der Versuch scheitert.
