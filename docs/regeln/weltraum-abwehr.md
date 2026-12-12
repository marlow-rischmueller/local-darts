# Weltraum-Abwehr (MODE-008)

Freigegeben nach HW4 mit der HW4-Nacharbeit (E-154, 12.12.2026).

Regelversion `space-defense-v1`. Umsetzung nach E-142.

## Ablauf und Treffer

- 1 bis 4 Spieler verteidigen eine gemeinsame Basis. Sie teilen Punkte und beginnen mit drei Leben. Jeder wirft pro Runde bis zu drei Darts. Mit der Bestätigung wechselt der Wurf zum nächsten Spieler. Gesonderte Teams und Bots sind ausgeschlossen.
- Runde 1 startet mit zwei Angreifern. Zu Beginn jeder weiteren Runde rücken überlebende Angreifer einen Ring nach innen. Anschließend kommen bis zu drei neue in Runde 2, bis zu vier in Runde 3 und entsprechend einer mehr je Runde hinzu. Höchstens sechs sind gleichzeitig aktiv. Ein Segment trägt höchstens einen Angreifer. Regelversion, Match-ID und Runde bestimmen die Reihenfolge der freien Startsegmente.
- Ein Dart auf Segment und Ring eines Angreifers zerstört ihn. Triple auf seinem Segment zerstört ihn in jeder Ring-Stufe. Der Treffer bringt zehn Punkte je Stufe, in der der Angreifer stand. Beide Bull-Felder und MISS sind Fehlwürfe.
- Ein gebuchtes Single zählt bei weniger als 99,4 mm Abstand zur Boardmitte als inneres Single. Ohne gültige Position zählt es als äußeres Single. Bei einem korrigierten Treffer gilt die korrigierte Position.

| Stufe | Feld | Punkte beim Treffer |
|---:|---|---:|
| 1 | Double | 10 |
| 2 | Äußeres Single | 20 |
| 3 | Triple | 30 |
| 4 | Inneres Single | 40 |

## Spielende und Korrektur

- Jeder Angreifer, der am Rundenwechsel vom inneren Single zum Bull vorrückt, verschwindet und kostet ein Leben. Bei null Leben fällt die Basis sofort mit der Bestätigung, die diesen Wechsel auslöst. Die Ergebnisrunde ist die dabei erreichte Runde.
- Nach der letzten Bestätigung in Runde 15 ist die Basis verteidigt, wenn mindestens ein Leben übrig ist. Es folgt kein weiterer Vorstoß. Das gemeinsame Ergebnis umfasst Gesamtpunkte, erreichte Runde und verbleibende Leben. Die Partie hat keine individuelle Rangfolge.
- Eine Änderung des Feldes oder der Ring-Stufe nach Spielende öffnet die Schlussaufnahme zur erneuten Bestätigung. Korrekturen berechnen Angreifer, Punkte und Leben neu. Verschiebt sich das Ende nach vorn, bleiben die späteren Aufnahmen ihren Spielern zugeordnet und die Darts darin sind entwertet. Entfällt das vorgezogene Ende durch eine weitere Korrektur, zählen diese Darts wieder.
- Über „Darts korrigieren“ auf der Ergebnisseite lässt sich eine Aufnahme am Board öffnen. Mit den Pfeiltasten sind inneres und äußeres Single getrennt anwählbar.

## Beispiel

A und B spielen mit Match-ID `weltraum-beispiel`. In Runde 1 stehen Angreifer auf D18 und D5. As T18 zerstört den Angreifer im Double für 10 gemeinsame Punkte. Nach Bs Bestätigung rückt der Angreifer auf der 5 ins äußere Single. Neue Angreifer starten auf D14, D16 und D15. As S5 ohne Position zerstört den Angreifer auf der 5 für 20 weitere Punkte.

Bestätigen A und B mit derselben Match-ID alle Aufnahmen leer, kosten die zwei Angreifer aus Runde 1 beim Übergang zu Runde 5 zwei Leben. Beim Übergang zu Runde 6 erreichen die Angreifer aus Runde 2 das Bull. Die Basis fällt mit null Punkten in Runde 6.

## Herkunft

Eigenständiger Entwurf in [Neue Arcade-Spiele](arcade-entwuerfe.md), Abschnitt 5.
