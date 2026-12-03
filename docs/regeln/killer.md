# Killer (`killer-v1`)

Freigegeben durch den Nutzer am 02.12.2026 (E-133).

## Ablauf und Wertung

- Zwei bis 100 Einzelspieler werfen reihum bis zu drei Darts. Teams und Bots sind ausgeschlossen.
- Alle starten mit **3 Leben**. Einstellbar sind **1–5 Leben**.
- Jeder Startplatz erhält eine eigene Zahl von 1 bis 20. Dazu werden die Zahlen nach dem SHA-256-Hash der
  UTF-8-Zeichenfolge `killer-v1:<Zahl>:<Match-ID>` sortiert und in Startreihenfolge vergeben.
  Das Double bleibt während der gesamten Partie beim selben Spieler und steht auf seiner Karte.
  Ab 21 Spielern wird die Rangfolge reihum erneut vergeben (Startplatz 21 erhält die Zahl von Startplatz 1 usw.);
  ein Double gehört dann mehreren Spielern. Jeder Inhaber wird mit dem Treffer auf dieses Double zum Killer.
  Trifft ein Killer ein geteiltes Double, verlieren alle anderen lebenden Inhaber je ein Leben, er selbst nicht.
- Der erste Treffer auf das eigene Double macht den Werfer zum Killer. Ab dem nächsten Dart kostet jedes
  Double einer vergebenen Zahl deren Besitzer ein Leben. Das eigene Double kostet dann ein eigenes Leben.
- Singles, Triples, Bull, Fehlwürfe und Doubles freier Zahlen oder ausgeschiedener Spieler haben keine Wirkung.

## Ausscheiden, Sieg und Korrektur

Bei 0 Leben scheidet ein Spieler sofort aus. Trifft ihn sein eigener Dart, ist seine Aufnahme gesperrt.
Seine späteren Aufnahmen bleiben in der Wurfreihenfolge und werden über „Nächster Spieler“ weitergegeben.
Bleibt nur noch ein Spieler übrig, sperrt der auslösende Dart die Aufnahme. Mit deren Bestätigung gewinnt
der Überlebende, auch wenn ein anderer Spieler den letzten Dart geworfen hat.

Eine Korrektur berechnet Aktivierung, Leben und Ausscheiden ab der korrigierten Aufnahme neu. Entsteht
der Sieg in einer bereits bestätigten Aufnahme, zählen alle späteren Darts bis zu einer Rückkorrektur nicht.
Aufnahmen und Spielerzuordnung bleiben erhalten.

## Beispiele

- Mit Match-ID `killer-example` und Startreihenfolge A, B, C lauten die Zahlen 12, 3 und 4. A wirft D3, S12, D12.
  Nur D12 wirkt und macht A zum Killer. B trifft zweimal D3 und danach Bull. Das erste D3 macht B zum Killer,
  das zweite kostet B ein Leben, Bull bleibt wirkungslos.
- Im selben Beispiel mit zwei Startleben trifft C D4 und D3. B scheidet aus. A trifft D3, D12, D4.
  B bleibt bei 0, A und C haben je ein Leben. B gibt weiter. C trifft D4 und scheidet aus.
  A gewinnt mit der Bestätigung. Korrektur zu T4 öffnet die Aufnahme von C wieder.
- In der Standardpartie mit Match-ID `mode-contract` hat A D18, B hat D2. A wirft D18, D2, D2, B gibt
  weiter, A trifft erneut D2 und gewinnt mit Bestätigung. Korrektur des letzten Darts zu MISS gibt B ein Leben zurück.
