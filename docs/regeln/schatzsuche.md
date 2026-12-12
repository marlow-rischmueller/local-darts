# Schatzsuche (MODE-008)

Freigegeben nach HW4 mit der HW4-Nacharbeit (E-154, 12.12.2026).

Regelversion `treasure-hunt-v1`. Umsetzung nach E-142.

## Ablauf und Treffer

- 1 bis 4 Einzelspieler spielen 10 Runden. Jeder wirft pro Runde bis zu drei Darts. Mit der Bestätigung wechselt der Wurf zum nächsten Spieler. Teams und Bots sind ausgeschlossen.
- Alle suchen dasselbe verdeckte Feld. In jeder Runde legen Regelversion, Match-ID und Rundennummer die Reihenfolge der 80 Felder fest. Bull ist als Ziel ausgeschlossen. Nach jedem Fund gilt sofort das nächste Feld der Runde, auch für verbleibende Darts derselben Aufnahme. Zu Beginn der nächsten Runde startet eine neue Folge.
- Der kürzeste Abstand auf dem Board bestimmt den Hinweis. Dasselbe Segment und seine beiden Nachbarn sind heiß, zwei oder drei Schritte sind warm, alles Weitere ist kalt. Die 5 und die 1 sind Nachbarn der 20. Jeder Hinweis nennt zusätzlich, ob der Ring stimmt. Beide Bull-Felder und MISS ergeben „Kalt · falscher Ring“.
- Ein Fund verlangt das richtige Segment und den richtigen Ring. Dart 1 bringt 30 Punkte, Dart 2 bringt 20 Punkte und Dart 3 bringt 10 Punkte. Der Wurfplatz zählt innerhalb der Aufnahme weiter, wenn ein neuer Schatz versteckt wird.
- Inneres und äußeres Single sind verschiedene Ringe. Ein gebuchtes Single liegt bei weniger als 99,4 mm Abstand zur Boardmitte innen. Ohne gültige Position zählt es als äußeres Single. Bei einem korrigierten Treffer gilt die korrigierte Position.

## Spielende und Korrektur

- Nach der letzten bestätigten Aufnahme gewinnt die höchste Punktzahl. Bei Gleichstand gewinnt, wer diesen Wert zuerst erreicht hat. Besteht der Gleichstand von Beginn an, entscheidet die Wurfreihenfolge. Solo zählt auch die Anzahl gehobener Schätze.
- Eine Korrektur berechnet Punkte, Hinweise und die Schatzfolge neu. Die Darts der folgenden Aufnahmen werden gegen die korrigierte Folge gewertet. Eine Änderung des Feldes oder der Ring-Stufe öffnet nach Spielende die Schlussaufnahme zur erneuten Bestätigung.
- Über „Darts korrigieren“ auf der Ergebnisseite lässt sich eine Aufnahme am Board öffnen. Mit den Pfeiltasten sind inneres und äußeres Single getrennt anwählbar.

## Beispiel

A und B spielen mit Match-ID `schatz-beispiel`. In Runde 1 liegt der erste Schatz auf T13, danach folgen D3 und T6. A wirft T18 und erhält „Warm · richtiger Ring“. D4 ergibt „Heiß · falscher Ring“. B trifft T13, D3 und T6 und erhält 60 Punkte. Wird Bs T13 zu MISS korrigiert, bleibt der Schatz auf T13 und Bs beide folgenden Darts bringen keine Punkte.

In Runde 10 ist das erste Ziel D20. D5 ist heiß und D12 warm, jeweils im richtigen Ring. Ein anschließendes D20 hebt den Schatz mit dem dritten Dart für 10 Punkte.

## Herkunft

Eigenständiger Entwurf in [Neue Arcade-Spiele](arcade-entwuerfe.md), Abschnitt 4.
