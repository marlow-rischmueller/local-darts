# Live-Test und Aufnahmetermin 1: Anleitung

Stand 21.11.2026 (Manager), festgeschrieben für den Softwarestand unten (PK-19a, PK-16k, PK-19c integriert). Die Hintergründe zu Mengen und Sets stehen in `PK-19-aufnahmebedarf.md` §3–§5.
Dauer: Mindestprogramm etwa 2,5 h, vollständig etwa 3,5 h. Pausen sind jederzeit möglich, weil alles laufend gespeichert wird.

## Teil A: Mitbringen und vorbereiten

**Dartsets (vier, nicht alle):**

| Kürzel im Testmodus | Welches Set | Würfe Minimum / Ziel |
|---|---|---:|
| `S-SCHWARZ` | bisheriges schwarzes Set | 60 / 120 |
| `S-SILBER` | bisheriges silbernes Set | 60 / 120 (+15 für Teil C) |
| `S-KONTRAST-<stichwort>` | das Set, das sich am stärksten von beiden unterscheidet: zuerst die Länge (längstes oder kürzestes), dann Flight/Schaft, dann Barrelfarbe | 45 / 90 |
| `S-NEU-<stichwort>` | ein weiteres, bisher nie benutztes Set mit normaler Länge | 30 / 60 (nur Prüfmenge) |

Je Set vorab notieren: Gesamtlänge in mm (Spitze bis Flightende), Barrelfarbe und Oberfläche, Schaftlänge, Flightform und
-farbe. **Ist ein Set länger als 180 mm, bitte im Chat sagen.**

**Vorbereitung am Board:**
1. Lichtring und Raumlicht an, Board leer, drei Kameras angeschlossen. Im Chat melden: „Bin am Board, Kameras dran, Licht an.“
   Erst danach starte ich Hardwareprüfungen.
2. Ich prüfe vor dem Start die Kamerazuordnung und die Kalibrierung und nenne den freigegebenen Softwarestand (Code-Stand **`01eb114`** auf `feature/mvp-auto-x01`, danach nur Doku; geprüft 21.11.: Vision 4627 grün, App 1791 grün, Node 364 grün).
3. Start: `powershell -ExecutionPolicy Bypass -File tools\Start-Live501.ps1 -Live`, Browser http://127.0.0.1:8765/.
4. Spiel anlegen: 501, Straight In, Double Out, 1 Leg. „Spiel starten“. Warten auf **„Automatik bereit“** und
   **„Bereit für Dart 1.“**. Steht dort etwas anderes, den Text notieren und nicht weitermachen.
5. **Vor dem ersten Wurf jedes Spiels:** Bereich **Testmodus / Bestätigung** aufklappen, **Testmodus aktiv** einschalten,
   Wurfart **Wurf**, Dartmodell = Kürzel des Sets. Das Kürzel gilt ab dem nächsten Dart. **Ein Spiel = ein Set**,
   kein Setwechsel innerhalb eines Spiels.

## Teil B: Software-Prüfpunkte (zuerst, etwa 30 min, Set beliebig)

Je Punkt notieren: ok / nicht ok / unklar, bei Auffälligkeiten mit Uhrzeit.

| Nr. | Ablauf | Erwartung |
|---|---|---|
| B1 | 3 Darts werfen, alle ziehen, zurücktreten; 5× zügig wiederholen | Nach 1–2 s Ruhe „Board leer – Aufnahme N bestätigt.“, kein Zusatztreffer beim Ziehen |
| B2 | 3 Darts, nur einen ziehen, 5 s warten, dann den Rest | Erst „Teilentnahme …“, Bestätigung erst nach dem letzten Dart |
| B3 | 3 Darts, mit der Hand vor das Board greifen, nichts ziehen | Kein neuer Treffer, keine Bestätigung |
| B4 (PK-16h 7) | Board leer, „Bereit für Dart 1.“: **„Leerbild neu aufnehmen“** → „Ja, Board ist leer · Leerbild aufnehmen“ | „Leerbildaufnahme angefordert …“, dann „Leerbild übernommen und gesichert …“; Spielstand gleich, nächster Dart wird erkannt. **Am 13.11. nicht bestanden, seitdem repariert, am Board noch nie geprüft.** |
| B5 (PK-16h 8) | Dasselbe, während die Hand vor dem Board ist | Abgelehnt mit Begründung, nichts ändert sich, Knopf wieder bedienbar |
| B6 (PK-16h 9) | Nur falls „Board nicht als leer erkannt …“ von selbst erscheint: alle Darts ziehen, Leerbild neu aufnehmen | Treffer der Aufnahme bleiben, Bestätigung mit „Nächster Spieler · manuell bestätigen“, danach normal weiter. Uhrzeit notieren |
| B7 | Einen gebuchten Dart korrigieren: **ziehen** (Marker auf das richtige Feld schieben); einen zweiten per **Pfeiltasten** und **Enter**; einen dritten anwählen und mit **Escape** abbrechen | Lupe beim Ziehen, Korrektur bleibt nach der Entnahme; nach Escape keine Änderung |
| B8 | Ein Dart, der **nicht** gebucht wurde (fehlt in der Anzeige): von Hand nachtragen über das Eingabefeld „Dart eingeben“ (Single/Double/Triple, dann Zahl; die Felder Dart 1–3 sind nur für gebuchte Darts anklickbar) | Nachtrag zählt, Spielstand stimmt |
| B9 | Einen Phantomtreffer (falls einer auftritt) mit „Falsches Ereignis entfernen“ löschen | Spielstand stimmt wieder |

## Teil C: Zeit- und Verdeckungsprüfung PK-16k (etwa 15 min, `S-SILBER`, Testmodus an)

- 5 Besuche je 3 Darts **schnell hintereinander** auf T20, enge Gruppe erwünscht.
- Nach jedem Besuch kurz prüfen: **genau drei** Buchungen? Doppelbuchung oder fehlender Dart → korrigieren bzw. nachtragen
  und im Testmodus beim betroffenen Dart **Unklar** wählen, falls das Feld nicht sicher ist.
- Erscheint **„Automatik gesperrt“ / unklare Kamerazuordnung**: Das ist der bewusst sichere Zustand. Im Testmodus erscheint
  der Fall in der Liste **Mehrdeutigkeiten**: *Steckte ein weiterer Dart?* mit Ja/Nein/Unklar beantworten. Dann den Dart von
  Hand eintragen und normal weiterspielen. Jede Sperre wird gezählt (Entscheidung E-48 nach dem Termin).

## Teil D: Bestätigte Würfe (Hauptteil, etwa 1,5–2 h)

Reihenfolge der Spiele (je Spiel ein Set, Testmodus an, Dartmodell gesetzt):

| Spiel | Set | Rolle |
|---|---|---|
| 1 | `S-SCHWARZ` | Entwicklung |
| 2 | `S-SILBER` | Entwicklung |
| 3 | `S-KONTRAST-…` | Entwicklung |
| 4 | `S-SCHWARZ` | **Prüfmenge** (nicht abstimmen) |
| 5 | `S-SILBER` | **Prüfmenge** |
| 6 | `S-NEU-…` | **Prüfmenge** (falls Zeit) |
| 7+ | Zielmengen: weiter abwechselnd | ungerade = Entwicklung, gerade = Prüfmenge |

Ein Spiel 501 dauert 50–60 Darts. Wird ein Spiel vorzeitig beendet, trotzdem speichern. Die Spielnummer zählt weiter.

**Nach jedem Besuch, vor dem Ziehen der Darts, jeden Dart einzeln prüfen:**
1. Stimmt das angezeigte Feld mit dem Board überein? → **Richtig**.
2. Falsch → normal korrigieren (ziehen, Pfeiltasten oder Klick). Das korrigierte Feld gilt als bestätigt, kein weiterer Klick nötig.
3. Nicht sicher erkennbar (z. B. auf dem Draht) → **Unklar**.
4. Dart steckt, wurde aber nicht gebucht → von Hand nachtragen, danach **Richtig** für den Nachtrag.
5. Gebuchter Dart ohne echten Wurf (Phantom) → „Falsches Ereignis entfernen“, Uhrzeit notieren.
6. Optional, nur wenn Zeit: **Spitze setzen** für eine genaue Lage. Das bestätigt **kein** Feld, sondern nur die Lage.

Erst wenn alle drei Darts eine Angabe haben, ziehen. Die Zeile *Darts: x richtig, y korrigiert, z unklar, n offen* sollte
am Spielende **0 offen** zeigen.

Je Runde zusätzlich ein bewusst gewähltes Ziel werfen (abwechselnd T20, T19, D16, D20, Bull), damit Doubles, Triples und
Bull vorkommen.

## Teil E: Zusatzaufnahmen (falls Zeit, etwa 30–40 min)

- **K, ruhende Darts (Recorder, ganz am Ende nach Teil F Schritt 2, weil der Server die Kameras belegt):** je 3 Darts
  `S-SCHWARZ` und `S-SILBER` stecken lassen, 10 min niemand vor dem Board. Aufnahme mit dem bestehenden Recorder
  (`python -m localdarts_vision record`, Befehl nenne ich im Chat), Ringpuffer PK-19b gibt es erst nach dem Test. Misst, wie stark sich das Bild eines ruhenden Darts von selbst verändert (Grenze aus E-56).
  **Startet nur nach deiner ausdrücklichen Freigabe im Chat.**
- **E, enge Gruppen:** 10 Besuche, Darts absichtlich dicht (< 15 mm) auf T20/T19/Bull, jeden Dart bestätigen, Verdeckung notieren.
- **G, Lagesprung:** 2–3 Darts stecken, Board leicht anstoßen. Erwartung: kein neuer Treffer. Tritt einer auf, Uhrzeit notieren.

## Teil F: Abschluss und Sicherung

1. Laufendes Spiel zu Ende spielen oder mit „Abbrechen“ beenden. Im Testmodus **Bestätigungsdaten herunterladen**
   (zusätzliche Kopie).
2. Server im Startfenster beenden.
3. Sicherung: `powershell -ExecutionPolicy Bypass -File tools\Backup-Live501.ps1 -Transfer` (erst nach dem Serverstopp).
4. Im Chat melden: Notizen (Uhrzeiten, Strichliste B1–B9), welche Spiele mit welchem Set liefen und die Set-Beschreibungen.
5. Danach werte ich ohne Kameras aus. Gespeichert sind Spieldatenbank und Bestätigungen unter
   `%USERPROFILE%\LocalDartsData\live501\app\` (`confirmations\<spiel>.json`) und die Kameracaptures je Dart unter
   `…\live501\captures\`. Speicherbedarf etwa 5 MB je Dart, also rund 1–1,5 GB für den Termin.
   **Prüfmenge:** Die Zuordnung Spiel → Set → Prüfmenge schreibe ich fest, bevor jemand Ergebnisse ansieht.

## Bekannte Grenzen (kein Fehler des Tests)

- Viele Treffer erscheinen als UNSICHER. Das ist gewollt, die Bestätigung im Testmodus liefert die Wahrheit.
- Ein sehr naher Folgedart, den nur eine Kamera sieht (oder der genau in Verlängerung eines steckenden Darts liegt), wird
  gesperrt statt gebucht („unklare Kamerazuordnung“). Er ist dann von Hand nachzutragen; im Testmodus erscheint der Fall
  mit Kamerabild unter **Mehrdeutigkeiten**.
- Selten kann ein steckender Dart, dessen Bild sich nur auf einer Seite verändert (z. B. Flight wird sichtbar, Dart am
  Bildrand), als zweiter Dart gebucht werden. Er ist dann in aller Regel als prüfbedürftig markiert (nahe an einem gebuchten Dart). Mit
  „Falsches Ereignis entfernen“ löschen und die Uhrzeit notieren.
- Ein Bildsprung bei steckenden Darts kann einen Zusatztreffer erzeugen (PK-16g, Folgearbeit).
- **Würfe, die das System gar nicht bemerkt, haben kein Kamerabild.** Captures entstehen nur bei Ereignissen (Treffer,
  Entnahme, Leerbild, unklare Zuordnung). Den Dart von Hand nachtragen und bestätigen, er wird gezählt. Der Ringpuffer
  (PK-19b), der auch solche Würfe festhält, folgt nach diesem Test.
- Die Meldungen nennen den Knopf „Nächster Spieler · manuell bestätigen“ kurz „Weiter“.
