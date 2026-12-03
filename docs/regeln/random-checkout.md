# Random Checkout (Vorschlag, F3.10b2)

Regelversion `random-checkout-v1`. Freigegeben durch den Nutzer am 02.12.2026 (E-133); der Modus erscheint als „Random Checkout“.
Für diesen Modus gilt dieses Blatt anstelle des Abschnitts im [Trainingsblatt](training.md).

## Ablauf und Wertung

- 1 bis 4 Einzelspieler spielen 1 bis 50 Versuche mit jeweils einer Aufnahme pro Person. Standard sind 10. Eine bestätigt leere Aufnahme zählt als Fehlversuch.
- Alle erhalten für dieselbe Versuchsnummer denselben Startwert. Er wird aus der gespeicherten Match-ID und der Versuchsnummer gezogen. Zur Auswahl stehen die in drei Darts lösbaren Werte von 2 bis 170. Ausgeschlossen sind 159, 162, 163, 165, 166, 168 und 169.
- Double Out erfordert exakt null Rest mit einem Double oder dem inneren Bull. Negativer Rest, Rest 1 oder null ohne Double ergibt einen Bust. Jeder Bust und jeder nach Bestätigung verbliebene Rest zählt als Fehlversuch. Wenn der Rest mit den übrigen Darts der Aufnahme lösbar ist, zeigt die Spielkarte einen Checkout-Vorschlag an.
- Nach dem letzten Versuch entscheidet die Zahl der erfolgreichen Checkouts. Bei gleicher Versuchszahl entspricht sie der Rangfolge nach Erfolgsquote. Gleiche Höchstwerte ergeben ein Unentschieden.

## Korrekturen und Wiederherstellung

Eine Feldkorrektur kann Erfolg, Bust und die gewerteten Darts innerhalb der betroffenen Aufnahme ändern. Die Startwerte und übrigen Aufnahmen bleiben erhalten.
Solange die beendete Partie im Server zur Korrektur verfügbar ist, öffnet eine Feldkorrektur die letzte Aufnahme zur erneuten Bestätigung. Laden und Replay liefern dieselbe Zielfolge aus der Match-ID und der Versuchsnummer.

## Beispiele

- Mit Match-ID `random-example` und drei Versuchen lauten die Ziele 120, 60 und 144. A schließt 120 mit T20, S20, D20 und 60 mit S20, D20 ab, bestätigt dann leer. B bestätigt alle drei Aufnahmen leer. A gewinnt 2:0 mit rund 66,7 Prozent Erfolgsquote.
- Im zweiten Versuch derselben Partie lässt S20 noch 40 Rest und den Vorschlag D20. Nach Wiederherstellung bleibt D20 der Vorschlag. Nach Abschluss mit D20 beginnt der dritte Versuch bei 144.
