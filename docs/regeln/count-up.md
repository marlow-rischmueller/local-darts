# Count Up (Vorschlag, F3.10a)

Regelversion `count-up-v1`. Freigegeben durch den Nutzer am 02.12.2026 (E-133); der Modus erscheint als „Count Up“.
Für Count Up gilt dieser Vorschlag anstelle des Count-Up-Abschnitts im [Trainingsblatt](training.md).

## Ablauf und Wertung

- Gespielt werden 1 bis 20 Runden, standardmäßig 8. In jeder Runde hat jeder Spieler eine Aufnahme mit bis zu drei Darts. Die Aufnahme endet beim bestätigten Ziehen oder mit „Nächster Spieler“.
- Alle starten bei 0. Jedes Feld zählt seine regulären Punkte, etwa 60 für T20, 50 für Bull, 25 für Single Bull und 0 für MISS. Es gibt keinen Bust und keine Eingangs- oder Checkout-Regel. Eine manuell bestätigte leere Aufnahme zählt 0.
- Im Teamspiel werden die Punkte aller Mitglieder addiert. Pro Runde werfen zuerst die ersten Mitglieder der Teams in Teamreihenfolge, danach die zweiten. Ein fehlendes zweites Mitglied wird übersprungen. In ungleich großen Teams hat damit das größere Team mehr Aufnahmen.
- Count Up unterstützt keine Bots.

## Spielende und Korrektur

- Mit Bestätigung der letzten Aufnahme endet das Spiel. Die höchste Summe gewinnt. Teilen sich mehrere Spieler oder Teams die höchste Summe, endet es unentschieden und ohne Sieger.
- Eine Feldkorrektur berechnet die Punktestände neu. Ändert sie nach Spielende das Feld eines gewerteten Darts, wird die letzte Aufnahme erneut geöffnet. Mit der nächsten Bestätigung steht das Ergebnis fest. Eine reine Positionskorrektur belässt den Abschluss.
- Entfernen und Wiederherstellen gelten für die offene Aufnahme. Die Ereignisse bleiben für Neustart und Replay gespeichert. Der Average entspricht Punkten pro Aufnahme, einschließlich bestätigter leerer Aufnahmen. Der Verlauf zeigt die kumulierte Summe nach jeder Aufnahme.

## Beispiele

- Eine Runde mit zwei Spielern: A wirft T20, D25 und S25, B wirft dreimal D20. Nach Bestätigung beider Aufnahmen gewinnt A mit 135:120.
- Zwei Teams mit je zwei Mitgliedern spielen eine Runde. A1 wirft T20, B1 D20, A2 S20 und B2 D20. Beide Teams erreichen 80 und spielen unentschieden. Die Korrektur von A2 auf S19 öffnet die letzte Aufnahme wieder. Nach erneuter Bestätigung gewinnt B mit 80:79.
- Eine Einzelpartie über acht Runden mit jeweils dreimal T20 endet bei 1.440 Punkten und einem Average von 180.
