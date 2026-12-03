# Elimination (`elimination-v1`)

Freigegeben durch den Nutzer am 02.12.2026 (E-133).

Für zwei bis vier Einzelspieler. Start bei 0, bis zu drei Darts pro Aufnahme, Ziel **301 Punkte** (einstellbar
**101–501**). Feldwerte, Bust, gesperrte Aufnahme bei exaktem Ziel, Bestätigung und Korrekturen laufen wie
bei [Gotcha](gotcha.md).

## Rücksetzung

Erreicht der Werfer mit einem Treffer den aktuellen Stand eines Gegners, fällt dieser auf seinen Stand
vor seiner letzten bestätigten Aufnahme zurück. Ohne frühere Aufnahme gilt 0. Bei einer leeren oder
überworfenen letzten Aufnahme kann der gegnerische Stand gleich bleiben. Der Vorschlag begrenzt den
Verlust auf den zuletzt erzielten Zuwachs. Wirkungen aus früheren Aufnahmen auf andere Gegner bleiben
bestehen. Überwirft der Werfer später in derselben Aufnahme, verfällt auch diese Rücksetzung.

Korrekturen berechnen die Punktestände und den Beginn jeder bestätigten Aufnahme neu. Ein rückwirkender
Sieg entwertet nachfolgende Darts bis zur Rückkorrektur. Aufnahmen und Spielerzuordnung bleiben erhalten.

## Beispiele

- B beginnt seine letzte bestätigte Aufnahme bei 10 und trifft D20 für insgesamt 50. A beginnt bei 0
  und trifft Bull. A erreicht 50, B fällt auf 10 und wirft in seiner nächsten Aufnahme regulär weiter.
- Steht B bei 10 und bestätigt eine leere Aufnahme, bleibt B bei 10, wenn A anschließend ebenfalls 10
  erreicht. Dasselbe gilt, wenn B bei 10 startet und mit zwei T20 das Ziel von 101 überwirft.
- A, B und C starten bei 0. A trifft S10. B trifft S10 und setzt A auf 0. C trifft S20. A gibt weiter.
  B trifft erneut S10 und setzt C auf 0. C trifft S20 und setzt B auf 10. Wird Bs erstes S10 zu S11
  korrigiert, entfallen die Rücksetzungen. Die Stände sind dann A 10, B 21 und C 40.
