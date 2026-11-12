# PK-16 – Anleitung für den zweiten Live-Spieltest

Stand 12.11.2026, Entwurf des Managers. Gilt für den integrierten Stand von `feature/mvp-auto-x01` mit PK-16a, c, d
und (nach Freigabe) PK-16b. Alles hier ist bisher nur simuliert und im Replay geprüft; der Test soll es am Board
bestätigen oder widerlegen. Dauer rund 30 bis 45 Minuten.

## Vorbereitung
1. Lichtring und Beleuchtung an, Board leer, drei Kameras angeschlossen. Kurz im Chat melden, dass es losgehen kann.
2. Start: `powershell -ExecutionPolicy Bypass -File tools\Start-Live501.ps1 -Live`, Browser http://127.0.0.1:8765/.
3. Warten, bis die Statuszeile Bereitschaft zeigt (drei Kameras frisch, rund 30 FPS). Zeigt sie etwas anderes, den
   Text notieren und nicht weitermachen.
4. Neues 501-Double-Out-Spiel mit einem oder zwei Spielern anlegen, Automatik frei.

## Was geprüft wird
Bitte je Punkt notieren: hat funktioniert / hat nicht funktioniert / unklar, dazu die Uhrzeit bei Auffälligkeiten.
Die Bilder und Ereignisse werden automatisch gespeichert; die Uhrzeit genügt, um die Stelle wiederzufinden.

| Nr. | Ablauf | Erwartung |
|---|---|---|
| 1 | Drei Darts normal werfen, alle drei herausziehen, zurücktreten | Nach etwa 1 bis 2 Sekunden Ruhe wird die Aufnahme bestätigt und die nächste beginnt. Kein zusätzlicher Treffer beim Herausziehen. **Das war der Hauptfehler im ersten Test.** |
| 2 | Das fünfmal hintereinander wiederholen, zügig wie im echten Spiel | Jede Aufnahme wird bestätigt, kein Hänger bei „Teilentnahme“, kein abgewiesener Dart danach |
| 3 | Drei Darts werfen, nur einen herausziehen, 5 Sekunden warten, dann die anderen | Erst „Teilentnahme“, keine Bestätigung; nach dem letzten Dart Bestätigung |
| 4 | Drei Darts werfen, am Board stehen bleiben und mit der Hand kurz vor das Board greifen, ohne Darts zu ziehen | Kein neuer Treffer, keine Bestätigung; die drei Treffer bleiben |
| 5 | Einen Dart bewusst in den Zahlenring oder knapp neben das Board werfen (falls das gefahrlos geht) | Wird als Fehlwurf gezählt; solange er steckt, keine Bestätigung |
| 6 | Einen falsch erkannten Treffer mit der Maus korrigieren, dann Darts ziehen | Korrektur bleibt, Aufnahme wird mit dem korrigierten Wert bestätigt |
| 7 | Knopf „Leerbild neu aufnehmen“ bei leerem Board drücken, Dialog bestätigen | Meldung über Erfolg, Spielstand unverändert, nächster Dart wird erkannt |
| 8 | Dasselbe, während die Hand vor dem Board ist oder jemand im Bild läuft | Wird mit Begründung abgelehnt, nichts ändert sich |
| 9 | Falls die Anzeige „Board nicht als leer erkannt“ erscheint: alle Darts entfernen, „Leerbild neu aufnehmen“ | Danach geht es normal weiter. Bitte notieren, wann und nach welcher Aktion die Anzeige kam |
| 10 | Ein vollständiges 501 bis zum Checkout auf ein Doppel spielen, mit Korrekturen, wo nötig | Bust und Checkout werden richtig gewertet, das Spiel endet, der Bericht wird gespeichert |

## Was bitte zusätzlich notiert wird
- Bei jedem Wurf, der falsch angezeigt wird: kurz korrigieren. Jede Korrektur ist für uns ein bestätigtes Feld und
  damit die erste echte Messgrundlage für die Treffergenauigkeit (PK-16f). Wer mag, bestätigt auch richtige Treffer
  laut mit „stimmt“ in einer Strichliste: Anzahl richtiger und falscher Anzeigen genügt.
- Zusatztreffer, die ohne Wurf erscheinen (zum Beispiel nach einem Stoß gegen das Board): Uhrzeit notieren, Treffer
  in der Oberfläche entfernen. Das ist eine bekannte Grenze (PK-16g).
- Alles, was sich träge anfühlt: Die Leerprüfung ist etwas teurer geworden.

## Danach
1. Server im Startfenster beenden.
2. Sicherung: `powershell -ExecutionPolicy Bypass -File tools\Backup-Live501.ps1 -Transfer` (erst nach Serverstopp).
3. Notizen in den Chat geben. Die Auswertung der gespeicherten Aufnahmen läuft dann ohne Kameras.

## Bekannte Grenzen, kein Fehler des Tests
- Fast alle Treffer werden als unsicher angezeigt und vorläufig gebucht; im ersten Test lagen 3 von 34 grob daneben.
- Ein Bildsprung bei steckenden Darts kann einen Zusatztreffer erzeugen.
- Ob das Board bei der Leerbild-Neuaufnahme wirklich leer ist, kann die Software nicht prüfen; das bestätigt der Dialog.
