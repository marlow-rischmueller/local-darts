# Schiffe versenken (MODE-008)

Freigegeben nach HW4 mit der HW4-Nacharbeit (E-154, 12.12.2026).

Regelversion `battleship-v1`. Umsetzung nach E-142. Die Schwierigkeit ist **Einfach** (Standard), **Schwer** oder **Experte**.

## Ablauf und Treffer

- 1 bis 4 Einzelspieler werfen je Aufnahme bis zu drei Darts. Nach Bestätigung ist der nächste Spieler an der Reihe. Jeder zielt auf die Flotte des nächsten Spielers, der letzte auf die des ersten. Solo ist die eigene Flotte das Ziel.
- Die Flotten beginnen verdeckt. Regelversion, Match-ID und Spielername legen die nicht überlappende Platzierung fest. Gewertet wird das erkannte oder korrigierte Feld. MISS ist ein Fehlwurf.
- **Einfach.** Schlachtschiff, Kreuzer und Zerstörer belegen vier, drei und zwei benachbarte Segmente in Board-Reihenfolge (20, 1, 18, 4, …, 5, 20). Single trifft das Segment. Double trifft das Segment und deckt beide Nachbarsegmente als Schiff oder Wasser auf. Triple trifft alle Teile des Schiffs im Zielsegment und versenkt es sofort.
- **Schwer.** Ein Schlachtschiff (vier Teile), zwei Kreuzer (je drei) und zwei Zerstörer (je zwei) liegen auf fünf verschiedenen Segmenten. Jedes Teil belegt einen Ring des Schiffsegments. Von innen nach außen sind das inneres Single, Triple, äußeres Single und Double. Ein Single ohne Position zählt außen. Jedes Teil muss einzeln getroffen werden. Ein freier Ring auf einem Schiffssegment meldet „Schiff gesichtet“ und markiert das Segment.
- **Experte.** Dieselben Flotten und Ringe wie auf Schwer. Freie Ringe und Bull zählen als Wasser. Es gibt keine Sichtung und keine Bull-Hilfe.
- Beide Bull-Felder decken auf Einfach und Schwer je ein noch verdecktes Schiffsfeld der Zielflotte in reproduzierbarer Reihenfolge auf. Aufdecken zählt erst beim späteren Treffer. Erneute Treffer auf dasselbe Feld erhöhen den Spielstand nicht.

## Spielende und Korrektur

- Wer alle Teile der Zielflotte getroffen hat, gewinnt mit der Bestätigung. Solo zeigt das Ergebnis, wie viele Darts bis dahin nötig waren.
- Nach spätestens 20 Runden gewinnt, wer die meisten verschiedenen Schiffssegmente getroffen hat. Dafür genügt auf Schwer und Experte ein getroffener Ring pro Segment. Bei Gleichstand gewinnt, wer diese Anzahl zuerst erreicht hat. Besteht der Gleichstand von Beginn an, entscheidet die Wurfreihenfolge.
- Eine Korrektur berechnet Treffer, Sichtungen und aufgedeckte Felder neu. Liegt der entscheidende Dart dadurch früher, werden alle späteren Darts entwertet. Entfällt der frühere Sieg, zählen diese Darts wieder. Eine Feldänderung nach Spielende öffnet die Schlussaufnahme zur erneuten Bestätigung. Auf Schwer und Experte gilt das auch beim Wechsel zwischen innerem und äußerem Single desselben Segments.

## Beispiele

A und B spielen `schiffe-beispiel` auf Einfach. Bs Schlachtschiff liegt auf 11, 14, 9 und 12, der Kreuzer auf 5, 20 und 1, der Zerstörer auf 17 und 3. A wirft T9, T1 und T3. Die drei Schiffe sind versenkt, A gewinnt mit der Bestätigung. Wird T3 zu MISS korrigiert, öffnet sich die Schlussaufnahme und A hat sieben getroffene Segmente. Nach der Bestätigung wirft B.

Anna und Ben spielen `schiffe-tv` auf Schwer. Bens Zerstörer auf 16 belegt Double und inneres Single. D16 trifft einen Teil, T16 und S16 ohne Position melden „Schiff gesichtet“. Wird das letzte S16 auf inneres Single korrigiert, ist der Zerstörer versenkt. Annas Spielstand bleibt bei einem getroffenen Segment.

## Herkunft

Eigenständiger Entwurf in [Neue Arcade-Spiele](arcade-entwuerfe.md), Abschnitt 1.
