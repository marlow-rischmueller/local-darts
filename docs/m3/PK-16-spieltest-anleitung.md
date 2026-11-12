# PK-16 – Anleitung für den zweiten Live-Spieltest

Stand 12.11.2026, abgeglichen mit der Oberfläche des integrierten Stands `df41192` von `feature/mvp-auto-x01`
(PK-16a, b, c, d). Alles hier ist bisher nur simuliert und im Replay geprüft; der Test soll es am Board bestätigen
oder widerlegen. Dauer rund 30 bis 45 Minuten.

## Vorbereitung
1. Lichtring und Beleuchtung an, Board leer, drei Kameras angeschlossen. Kurz im Chat melden, dass es losgehen kann.
2. Start: `powershell -ExecutionPolicy Bypass -File tools\Start-Live501.ps1 -Live`, Browser http://127.0.0.1:8765/.
3. Auf der Startseite: Spieler eintragen, Startwert **501**, Eingang **Straight In**, Ausgang **Double Out**
   (voreingestellt), Legs und Sets je 1, dann **„Spiel starten“**.
4. Warten, bis die Statuszeile oben **„Aufnahme 1 · vorläufig. Bereit für Dart 1.“** zeigt und darunter
   **„Automatik bereit“** steht. Steht dort etwas anderes (zum Beispiel „Live-Erkennung ausgefallen oder nicht
   bereit; Wurf manuell eingeben.“ oder „Automatik gesperrt“), den Text notieren und nicht weitermachen.

## Die Anzeigen und Knöpfe, die im Test vorkommen
| Anzeige oder Knopf | Bedeutung |
|---|---|
| „Aufnahme N · vorläufig. Dart 2 erkannt (UNSICHER). Position prüfen oder weiterwerfen: bereit für Dart 3.“ | Dart gebucht, nächster Wurf möglich |
| „… Bitte Darts entfernen.“ | Drei Darts, Überworfen oder Checkout: jetzt herausziehen |
| „Board leer – Aufnahme N bestätigt. Aufnahme N+1 · vorläufig. Bereit für Dart 1.“ | Entnahme erkannt, nächster Spieler |
| „Teilentnahme. Board prüfen – bitte alle Darts entfernen. …“ | Noch nicht alle Darts entfernt |
| „Board nicht als leer erkannt – alle Darts entfernen, dann Leerbild neu aufnehmen“ | Leerbild veraltet; Knopf „Leerbild neu aufnehmen“ benutzen |
| Knopf **„Leerbild neu aufnehmen“**, Dialog **„Ja, Board ist leer · Leerbild aufnehmen“** / „Abbrechen“ | Nimmt bei leerem Board ein neues Leerbild auf |
| Knopf **„Nächster Spieler · manuell bestätigen“** | Bestätigt die Aufnahme von Hand. In den Meldungen heißt dieser Knopf kurz **„Weiter“** |
| Dart 1–3 anklicken, dann aufs Board klicken; „Falsches Ereignis entfernen“; „Korrektur rückgängig“ | Korrektur eines Treffers |
| „Details und Diagnose“ (aufklappbar) | Rohwerte, nur bei Auffälligkeiten nötig |

## Was geprüft wird
Bitte je Punkt notieren: hat funktioniert / hat nicht funktioniert / unklar, dazu die Uhrzeit bei Auffälligkeiten.
Die Bilder und Ereignisse werden automatisch gespeichert; die Uhrzeit genügt, um die Stelle wiederzufinden.

| Nr. | Ablauf | Erwartung |
|---|---|---|
| 1 | Drei Darts normal werfen, alle drei herausziehen, zurücktreten | Nach etwa 1 bis 2 Sekunden Ruhe „Board leer – Aufnahme N bestätigt.“ und „Bereit für Dart 1.“ Kein zusätzlicher Treffer beim Herausziehen. **Das war der Hauptfehler im ersten Test.** |
| 2 | Das fünfmal hintereinander wiederholen, zügig wie im echten Spiel | Jede Aufnahme wird bestätigt, kein Hänger bei „Teilentnahme“, kein abgewiesener Dart danach |
| 3 | Drei Darts werfen, nur einen herausziehen, 5 Sekunden warten, dann die anderen | Erst „Teilentnahme. …“, keine Bestätigung; nach dem letzten Dart Bestätigung |
| 4 | Drei Darts werfen, am Board stehen bleiben und mit der Hand kurz vor das Board greifen, ohne Darts zu ziehen | Kein neuer Treffer, keine Bestätigung; die drei Treffer bleiben |
| 5 | Einen Dart bewusst in den Zahlenring oder knapp neben das Board werfen (falls das gefahrlos geht) | Wird als Fehlwurf gezählt; solange er steckt, keine Bestätigung |
| 6 | Einen falsch erkannten Treffer korrigieren (Dart anklicken, dann aufs Board klicken), dann Darts ziehen | Korrektur bleibt, Aufnahme wird mit dem korrigierten Wert bestätigt |
| 7 | Bei leerem Board und „Bereit für Dart 1.“: „Leerbild neu aufnehmen“, im Dialog „Ja, Board ist leer · Leerbild aufnehmen“ | Erst „Leerbildaufnahme angefordert. Keine Darts werfen.“, nach wenigen Sekunden „Leerbild übernommen und gesichert. …“. Spielstand unverändert, nächster Dart wird erkannt |
| 8 | Dasselbe, während die Hand vor dem Board ist oder jemand im Bild läuft | Wird mit Begründung abgelehnt („Leerbild nicht übernommen: …“), nichts ändert sich, Knopf wieder bedienbar |
| 9 | Nur falls „Board nicht als leer erkannt …“ von selbst erscheint: alle Darts entfernen, „Leerbild neu aufnehmen“ | Meldung „Leerbild übernommen und gesichert. Vorhandene Treffer bleiben offen; mit Weiter bestätigen.“ Die gebuchten Treffer der Aufnahme bleiben; die Aufnahme wird dann **nicht** von selbst bestätigt, sondern mit „Nächster Spieler · manuell bestätigen“. Danach geht es normal weiter. Bitte notieren, wann und nach welcher Aktion die Anzeige kam |
| 10 | Ein vollständiges 501 bis zum Checkout auf ein Doppel spielen, mit Korrekturen, wo nötig | „Überworfen (vorläufig)“ und „Checkout (vorläufig)“ erscheinen richtig; nach der Entnahme „Spiel gewonnen: Name“; „Spielbericht herunterladen“ funktioniert |

Erscheint bei der Leerbildaufnahme **„Ergebnis unbekannt, bitte Board prüfen und bei Bedarf erneut aufnehmen“**
(keine Antwort innerhalb von 20 Sekunden): Uhrzeit notieren, einmal erneut versuchen.

## Was bitte zusätzlich notiert wird
- Bei jedem Wurf, der falsch angezeigt wird: kurz korrigieren. Jede Korrektur ist für uns ein bestätigtes Feld und
  damit die erste echte Messgrundlage für die Treffergenauigkeit (PK-16f). Wer mag, führt eine Strichliste:
  Anzahl richtiger und falscher Anzeigen genügt.
- Zusatztreffer, die ohne Wurf erscheinen (zum Beispiel nach einem Stoß gegen das Board): Uhrzeit notieren, Treffer
  mit „Falsches Ereignis entfernen“ löschen. Das ist eine bekannte Grenze (PK-16g).
- Alles, was sich träge anfühlt: Die Leerprüfung ist etwas teurer geworden.

## Danach
1. Server im Startfenster beenden (ein nicht zu Ende gespieltes Spiel vorher mit „Abbrechen“ beenden).
2. Sicherung: `powershell -ExecutionPolicy Bypass -File tools\Backup-Live501.ps1 -Transfer` (erst nach Serverstopp).
3. Notizen in den Chat geben. Die Auswertung der gespeicherten Aufnahmen läuft dann ohne Kameras.

## Bekannte Grenzen, kein Fehler des Tests
- Fast alle Treffer werden als UNSICHER angezeigt und vorläufig gebucht; im ersten Test lagen 3 von 34 grob daneben.
- Ein Bildsprung bei steckenden Darts kann einen Zusatztreffer erzeugen.
- Ob das Board bei der Leerbild-Neuaufnahme wirklich leer ist, kann die Software nicht prüfen; das bestätigt der Dialog.
- Die Meldungen nennen den Knopf „Nächster Spieler · manuell bestätigen“ kurz „Weiter“; die Beschriftung wird später
  vereinheitlicht.
