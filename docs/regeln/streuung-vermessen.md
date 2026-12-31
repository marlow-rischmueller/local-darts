# Streuung vermessen (Vorschau)

Regelversion `streuung-vermessen-v1`. Nutzerauftrag 28.12.2026 (E-164); „Vorschau“ bleibt, bis der Nutzer den Boardtest bestanden hat.

## Ablauf
- 1 bis 4 Einzelspieler. Keine Teams, keine Bots, kein Sieger.
- Ziele (`targets`): Liste aus 1 bis 10 unterschiedlichen Einträgen (keine Wiederholung), durch Komma getrennt, Vorgabe `T20, D16, Bull`.
  Erlaubt: `S1`–`S20`, `D1`–`D20`, `T1`–`T20`, `Bull` und ein freier Punkt `P(x;y)` in ganzen Millimetern
  (Bull = 0/0, x nach rechts, y nach oben, Abstand zur Mitte höchstens 170 mm).
- Zielpunkt in mm: Feldmitte auf der Mittellinie des Segments. Triple r = 103,4; Double r = 166; Single = äußeres Einzelfeld r = 134,7;
  Bull = 0/0.
- `darts_per_target`: Vorgabe 30, 3 bis 150 in Dreierschritten, gilt je Spieler und Ziel.
- Jede Aufnahme hat bis zu drei Darts und endet beim bestätigten Ziehen oder mit „Nächster Spieler“. Die Spieler wechseln je Aufnahme;
  nachdem alle ihre Aufnahmen auf ein Ziel geworfen haben, folgt das nächste Ziel.
- Ziel der Aufnahme folgt allein aus der Spielkonfiguration und der Aufnahmenummer.
- Nicht erkannte Darts werden nicht nachgeholt. Nach der letzten Aufnahme ist die Vermessung abgeschlossen; Abbrechen ist jederzeit möglich,
  die geworfenen Darts bleiben auswertbar.
- Die Spielerkarte zeigt die geworfenen Aufnahmedarts und die geplante Anzahl.

## Welche Darts in die Auswertung eingehen
- Verwendet: automatisch erkannt, mit Lage, nicht korrigiert (auch keine reine Lagekorrektur), nicht entfernt.
  Unsicher erkannte und entwertete Darts mit Lage zählen mit.
- Ausgeschlossen: Bot, manuell eingegeben, korrigiert, entfernt, ohne Lage. Die Auswertung zeigt Anzahl und Anteil.
- Abweichung je Dart = Lage minus Zielpunkt seiner Aufnahme.
- Profil: alle Vermessungen des Profils im gewählten Zeitraum, auch abgebrochene, ohne Testmodus. Gäste: nur die aktuelle Vermessung.

## Aussagekraft
- Unter 60 verwendbaren Darts keine Empfehlung und keine Zielkarte. 60 bis 149 „vorläufig“, ab 150 „belastbar“.
- Alle Ergebnisse sind eine Modellrechnung. Der Ertrag ist die erwartete Punktzahl je Dart, kein Finish-Rat.

## Beispiele
- A mit Zielen `T20, Bull` und 6 Darts je Ziel: Aufnahmen 1–2 auf T20, 3–4 auf Bull.
- A und B mit `D16` und 3 Darts je Ziel: A, B, dann abgeschlossen. Wird danach das Feld eines Darts korrigiert, öffnet die letzte
  Aufnahme erneut; eine reine Lagekorrektur öffnet wie in allen Modi nicht (der Dart fällt trotzdem aus der Auswertung).
