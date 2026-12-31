# HW5 – Boardtest E1/E2 und „Streuung vermessen“ (Kamera erst nach „HW5 bereit“)

Ersetzt `E-boardtest.md` und `streuung-boardtest.md`. Nur, was sich nicht automatisch prüfen lässt. Dauer ca. 50 min,
Ergebnisse `AKTUELLE_HARDWARE`. B und C sind Pflicht. Bis C bestanden ist, bleibt der Modus „Vorschau“.

**Abbruch:** Sofort stoppen und melden: Dart falsch gebucht und nicht korrigierbar; Sieg oder Bust nach falscher Regel; Dart doppelt oder verloren; Board gilt als leer, obwohl ein Dart steckt; Erkennung hängt; Feedback-Dialog blockiert das Spiel.

**Vom Nutzer:** 3 Darts, Lichtring an, TV hochkant, eigenes Profil. Nach „HW5 bereit“ laufen keine Tests oder Agenten.

**Start (Claude):** `tools\Start-Live501.ps1 -Live -Hardwaretest -OpenBrowser` (nicht das Desktop-Symbol). Claude prüft, dass der
neue Aufnahmeordner `AUFBEWAHREN` enthält. Am Ende Server über die Oberfläche („Beenden“) schließen.

## Teil A – Start und Kalibrierung (8 min)
| # | Handlung | Erwartet | Prüft |
|---|---|---|---|
| A1 | Lichtring an, Board leer. Claude startet den Server (nach „HW5 bereit“). | Firefox zeigt die Startseite; System → Kameras: drei Kameras in Ordnung. | Start |
| A2 | X01 mit 1 Gast, 6 Kontrollwürfe: 2 × Single, 1 × Double, 1 × Triple, 1 × Bull, 1 × nahe am Draht. Danach Spiel abbrechen. | Alle Felder richtig gebucht. Nur bei Fehltreffern oder Empfehlung in der App neu kalibrieren. Abweichung am Draht nur notieren. | Kalibrierung |

## Teil B – In-/Out-Regel je Spieler, Pflicht (15 min)
| # | Handlung | Erwartet | Prüft |
|---|---|---|---|
| B1 | X01 einrichten: 2 Gäste, Startwert 101, Spielregel Double Out. „Handicap“ aufklappen: bei Spieler 2 „Ausgang“ = „Straight Out“. | Je Spieler Startwert, „Eingang“ und „Ausgang“ (Voreinstellung „wie Spiel“); am Hochkant-TV nichts abgeschnitten. | Setup |
| B2 | Spiel starten, Anzeige am Hochkant-TV ansehen. | Spieler 2 trägt hinter dem Namen „SO“, Spieler 1 nicht. Checkout-Hinweis je Spieler passend. | Anzeige |
| B3 | Spielen, bis Spieler 2 mit einem Single auf genau 0 kommt (bei Bedarf per Korrektur nachhelfen). | Sieg für Spieler 2. | Straight Out |
| B4 | Ergebnisseite ansehen, dann „Revanche“. | Ergebnis nennt die abweichende Regel; Revanche übernimmt sie beim selben Spieler, Anwurf wechselt. | Revanche |
| B5 | In der Revanche: Spieler 1 kommt mit einem Single auf 0. | Überworfen, kein Sieg. | Double Out |

## Teil C – Streuung vermessen, Pflicht (20 min)
| # | Handlung | Erwartet | Prüft |
|---|---|---|---|
| C1 | Training → „Streuung vermessen“, eigenes Profil (kein Gast), Testmodus aus. Ziele „T20, Bull“ (D16 entfernen), 33 Darts je Ziel, starten. | Zielmarke auf T20, von der Abwurflinie aus erkennbar. | Setup, Zielmarke |
| C2 | Auf T20 werfen (11 Aufnahmen). Nur echte Fehler korrigieren. | Jeder Dart erscheint; der Zähler läuft („von 66 Darts“). | Erfassung |
| C3 | Bei einer Aufnahme einen Dart absichtlich auf ein anderes Feld korrigieren. Feld merken. | Korrektur wird übernommen. | Korrektur |
| C4 | Nach der 11. Aufnahme prüfen. | Zielmarke springt auf Bull. | Zielfolge |
| C5 | Auf Bull werfen (11 Aufnahmen). | „Vermessung abgeschlossen“, kein Sieger. | Ende |
| C6 | „Streuung auswerten“. | 65 Darts verwendet, 1 als korrigiert ausgeschlossen, Zielkarte, „vorläufig“. Unter 60 verwendbaren Darts nur „Noch N Darts“: dann zweite kurze Vermessung und Profil → „Streuung auswerten“. | Auswertung |
| C7 | Versatz und Streuung mit dem Eindruck am Board vergleichen. | Richtung stimmt, Größenordnung in mm plausibel. | Plausibilität |
| C8 | Normales Kameraspiel starten; währenddessen Profilseite → „Streuung auswerten“ öffnen. | Hinweis „Ein Kameraspiel läuft“, keine Berechnung; Erkennung bleibt flüssig. | Kameraschutz |

## Teil D – Feedback-Knopf (5 min)
| # | Handlung | Erwartet | Prüft |
|---|---|---|---|
| D1 | Startseite am Hochkant-TV: Knopf „Feedback“ oben ansehen. | Gut sichtbar, unauffällig, Kopfzeile nicht umgebrochen oder abgeschnitten. | Layout |
| D2 | „Feedback“ → „Wunsch“, kurzen Text → „Senden“. | „Danke – gespeichert“, Dialog schließt. | Speichern |
| D3 | Im Spiel: Spielmenü → „Feedback“ → „Fehler“, Text → „Senden“. Danach 3 Darts werfen. | Dialog lesbar; danach läuft die Erkennung normal, keine Tastenkürzel ausgelöst. | Spiel ungestört |

## Auswertung danach (Claude, ohne Hardware)
Feedback mit `python -m localdarts.server feedback` auslesen (Seite, Zeit, beim Fehler die Spiel-ID). Ereignisse in `localdarts.db` und
Worker-Protokoll prüfen. Rohaufnahmen nie ändern. Merge/Push nach `main` nur mit Freigabe (macht den Dartlabor-Code öffentlich).
