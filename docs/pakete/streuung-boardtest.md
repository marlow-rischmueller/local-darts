# Streuung vermessen – kurzer Boardtest (durch den Nutzer)

> Ersetzt durch `HW5-testsitzung.md` (30.12.2026).

Ziel: nur, was sich nicht automatisch prüfen lässt (E-164). Dauer ca. 20 Minuten. Ergebnisse `AKTUELLE_HARDWARE`.
Bis dieser Test bestanden ist, trägt der Modus „Vorschau“.

**Abbruch:** Sofort stoppen und notieren: Treffer falsch gebucht und nicht korrigierbar, Dart doppelt oder verloren, Erkennung hängt.

**Start:** `tools\Start-Live501.ps1 -Live -Hardwaretest -OpenBrowser` (nicht das Desktop-Symbol; schützt die Aufnahmen).
Am Ende Server über die Oberfläche („Beenden“) schließen.

**Vorbereitung:** Lichtring an, TV hochkant, 3 Darts, ein eigenes Profil (Gäste haben keine Profilauswertung).

| # | Handlung | Erwartet |
|---|---|---|
| S1 | Training → „Streuung vermessen“, eigenes Profil, Ziele auf `T20, Bull` (D16 entfernen), 33 Darts je Ziel, starten. | Zielmarke auf T20; am TV von der Abwurflinie aus erkennbar. |
| S2 | Auf T20 werfen (11 Aufnahmen). Darts bewusst zielen, nichts korrigieren außer echten Fehlern. | Jeder Dart erscheint; Zähler läuft mit („von 66 Darts“). |
| S3 | Bei einer Aufnahme einen Dart absichtlich auf ein anderes Feld korrigieren. Feld merken. | Korrektur wird übernommen; der Dart zählt später als „korrigiert“ ausgeschlossen. |
| S4 | Nach der 11. Aufnahme prüfen. | Marke springt auf Bull. |
| S5 | Auf Bull werfen (11 Aufnahmen). | Am Ende „Vermessung abgeschlossen“, kein Sieger. |
| S6 | „Streuung auswerten“ (bei Spielende). | 65 Darts verwendet, 1 als korrigiert ausgeschlossen, Zielkarte, „vorläufig“, Modellrechnung. Bei weniger als 60 verwendbaren Darts steht nur „noch N Darts“: dann eine zweite kurze Vermessung und „Profil von …“ öffnen. |
| S7 | Versatz und Streuung mit dem Eindruck am Board vergleichen (z. B. „meine Darts lagen tief links“). | Richtung stimmt; Größenordnung in mm plausibel. |
| S8 | Ein normales Kameraspiel starten und während des Spiels die Profilseite → „Streuung auswerten“ öffnen. | Hinweis „Ein Kameraspiel läuft“, keine Berechnung; Erkennung bleibt flüssig. |

Rückmeldung je Zeile: ok / Abweichung (kurz beschreiben, gern über „Feedback“ in der App).

Nicht Teil des Tests: freier Zielpunkt, mehrere Spieler, Zeitraumfilter (automatisch geprüft, SIMULIERT).
