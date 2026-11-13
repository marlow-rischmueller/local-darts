# PK-16i – Ursachenanalyse der Feldfehler aus Spieltest 2 (13.11.2026)

Stand 13.11.2026, Manager (Fable 5.2). Nur lesende Auswertung gespeicherter Daten, keine Codeänderung, kein
Hardwaretest, keine Parameteränderung. Skripte und Rohausgaben: `.local/pk16i/scripts/` (`analyse1.py`, `analyse2.py`,
`diag_img.py`), `.local/pk16i/results/` (`analyse1.txt` je Dart, `analyse2.txt`, Diagnosebilder).

## Datenbasis und Wahrheit
- Live 90: Berichte und Worker-Journale beider Spiele, 90 von 90 Darts über die Position zugeordnet.
  **Bestätigt** sind nur 16 Darts (14 Feld korrigiert, 2 Lage korrigiert bei gleichem Feld). Die 74 unkorrigierten
  Darts sind **keine** Wahrheit. Klickpositionen sind auf einige Millimeter ungenau.
- Hand 85 (Probe 25, Teil 1 60; Soll-Position, Unsicherheit 3 mm): gespeicherter Lauf
  `.local/pk16b/results/automat-szene-f0-df41192` (84 mit Beobachtungen).

## Belegt
1. **Die dritte Kamera fehlt nicht, die Fusion verwirft sie.** 74 von 90 Darts haben drei gefundene Achsen, 15 zwei,
   1 eine; gebucht wurden aber 77 aus zwei Kameras. Nicht gefunden: 14-mal `nicht_laenglich` (S20 7, S16 5, S15 2),
   2-mal `zu_klein`, 1-mal `keine_aenderung`.
2. **Die Spitze je Kamera ist häufig um 70 bis 125 mm entlang der Achse zu kurz, die Achse selbst stimmt meist.**
   Bestätigte Live-Darts: Abstand Spitze zu Klick median S15 72 mm, S16 87 mm, S20 4 mm; Querabstand der Achse zum
   Klick median 7,5 / 4,4 / 2,3 mm. Hand 85 mit Soll-Position zeigt dasselbe unabhängig: Spitze median 4 bis 7 mm,
   aber bei 19 bis 24 von rund 80 Sichten je Kamera über 40 mm daneben; Achsabstand median 1,6 bis 2,0 mm.
3. **Ursache der kurzen Spitze (Sichtprüfung an Diagnosebildern, z. B. `g2-v0005-d1.png`, `g2-v0004-d2.png`):**
   Der dunkle Barrel hebt sich gegen Board und Hintergrund schwächer ab als Flight und Schaft. Bei
   `diff_threshold = 25` zerfällt die Maske; die größte Fläche ist nur Flight plus Schaft und endet am Barrelanfang.
   Die Barrel- und Spitzenstücke liegen sichtbar in der Verlängerung, werden aber nicht angebunden (`_detached_tip`
   reicht nur 40 px weit und verlangt 80 % des Stücks im Band). Weil die Blickrichtung flach ist, bedeuten wenige
   Dutzend Pixel rund 100 mm in der Boardebene.
4. **Folgefehler Achse:** Die Achse wird dann nur an Flight und Schaft angepasst und über rund 100 mm zur Spitze
   verlängert. Bei S15 liegt sie in den Fehlerfällen 9 bis 14 mm quer neben dem Klick (Fläche nur 3600 bis 4000 px).
   Der Schnitt zweier solcher Achsen landet 7 bis 20 mm neben der Wahrheit, also im Nachbarfeld.
5. **Folgefehler Fusion:** Weil die kurzen Spitzen mehr als 40 mm vom Schnitt liegen, scheitert die Endpunktstützung
   (`uneinig`: 11 der 14 Fehler, `mehrdeutig`: 3). Der Ersatzweg `supported_pair` wählt das Paar, dessen dritte Achse
   am nächsten vorbeiläuft, ohne die Spitzen zu nutzen. Gewählt wurde 9-mal S15+S16, obwohl in 12 von 14 Fällen ein
   richtiger Kandidat vorlag (Spitze einer Kamera 11-mal, anderer Paarschnitt 9-mal). `spread_mm` misst bei zwei
   Kameras den Abstand der (kurzen) Spitzen zum Schnitt; deshalb korreliert er mit den Fehlern, ist aber Symptom.
6. **Grobe Fehllage (147 mm, Spiel 2 v0004-d2):** S20 sieht den Dart von vorn, der Flight verdeckt den Schaft; die
   Achse wird quer durch die Flightfläche gelegt (Streckung 2,6, Körperbreite 29 mm) und trotzdem geschnitten. Das
   getrennte Barrelstück unter dem Flight blieb ungenutzt. S15 lag allein 8 mm neben dem Klick.
7. **Abhängigkeit vom Ort:** 10 der 14 Fehler liegen im oberen Bereich (Sektoren 20, 1, 5, 12, 18, 4, 9), in dem der
   Nutzer überwiegend warf; dort sehen S15 und S16 den Dart seitlich mit dunklem Barrel vor dunklem Hintergrund.
   Eine Aussage über andere Sektoren ist aus den Daten nicht möglich.

## Nicht bestätigt bzw. offen
- „Eine Kamera ist übergewichtet“: nicht bestätigt. Die Fusion gewichtet nicht; sie wählt Paare.
- Kalibrierung als Hauptursache: nicht gestützt. Wo die Maske vollständig ist, liegen Spitze und Achse 2 bis 5 mm am
  Klick bzw. Soll. Ein Beitrag von 1 bis 3 mm an Drähten (E-19) bleibt möglich und ist mit diesen Daten nicht trennbar.
- Drei Fehler mit 3 bis 7 mm Abstand (T20/T1, S8/S11, S1/T1) liegen in der Größe von Klick- und Kalibrierunsicherheit.
- Schatten: in den geprüften Bildern nicht ursächlich; Schattenregeln können aber das Anbinden der Barrelstücke
  verhindern (Texturprüfung), das ist im Paket zu messen.
- Zwei der 14 Fehler haben keinen richtigen Kandidaten aus den gespeicherten Beobachtungen.

## Prototyp nur auf gespeicherten Beobachtungen (kein Produktcode)
Paarschnitt, den eine Kameraspitze im Umkreis von 6 bis 15 mm stützt, sonst unverändert:
Live bestätigte Felder richtig 2 → 8 bis 10 von 16, keine Verschlechterung, kein unbestätigter Dart ändert sein Feld;
Hand 70 → 72 von 84 (3 repariert, 1 verschlechtert). Die Fusion allein behebt also etwa die Hälfte; der Rest braucht
vollständige Masken.

## Nachtrag: Spieltest 3 mit silbernen Barrels (13.11.2026, 02:00–02:16 MEZ)

Hardwaretest am Dell, unveränderte Software (HEAD `4a7a2fa`, Code wie `dc2010f`) und Kalibrierung `2026-11-06_abend`,
Licht wie Test 2. Ein 501 Double Out, 23 Aufnahmen, 53 automatische Darts, Status BEENDET. Darts: Länge und Form wie
zuvor; Barrel silbern, Schaft und Flight andersfarbig (grün/weiß, Schaft hell/durchscheinend) – Barrel ist also nicht
die einzige Änderung. Daten: Bericht `...\live501\app\reports\faf7b1cc672b4bfcb6865a1536f059b9.json`, Captures
`...\live501\captures\2026-11-13T010023-211545Z-50a1857e…` (Vorlauf `2026-11-13T005904…`, Match `83403820…`, abgebrochen,
0 Darts). Protokoll `.local/pk16-spieltest3/`, Auswertung `.local/pk16i/results/analyse3.txt`, `analyse4.txt`,
Bilder `g3-*.png`. Vorab-Kopie der App-Daten: `snapshots\live501-app-vor-2026-11-13-silbertest`. Keine Sicherung auf `Z:`.

**Wahrheitsregel (Nutzer):** Jeder Dart wurde gegen die Anzeige geprüft und bei abweichender Lage nachpositioniert, auch
bei richtigem Feld. Korrigiert = bestätigte Lage; unkorrigiert = vom Nutzer als richtig angesehen (implizit, Toleranz
der Sichtprüfung unbekannt). Damit sind alle 53 Darts verwertbar, anders als in Test 2.

| | Schwarz (Test 2, 90 Darts) | Silber (Test 3, 53 Darts) |
|---|---|---|
| Feld falsch | 14 (16 %, Untergrenze) | 4 (8 %) |
| nur Lage korrigiert | 2 (Lage wurde meist nicht korrigiert) | 14 |
| Abstand erkannt–korrigiert, Median / max | 12,7 / 147 mm (n = 16) | 5,3 / 94 mm (n = 18) |
| Lage über 50 mm daneben | 2 | 1 (Fehlwurf, Feld MISS richtig) |
| Spitze über 40 mm von der Endposition, S15 / S16 / S20 | 39 / 36 / 25 % | 4 / 0 / 2 % |
| Spitze zur Endposition, Median | 11,0 / 7,8 / 5,4 mm | 4,5 / 4,4 / 2,8 mm |
| Achse über 5 mm quer daneben | 24 / 7 / 12 % | 6 / 0 / 8 % |
| größter Spitzenabstand der Kameras, Median; über 50 mm | 79 mm; 62 % | 7 mm; 6 % |
| `spread_mm` im Journal, Median; über 50 mm | 44 mm; 48 % | 0,7 mm; 4 % |
| drei Achsen gefunden / in der Fusion benutzt | 74 / 12 von 90 | 31 / 28 von 53 |
| `nicht_laenglich` S15 / S16 / S20 | 2 / 5 / 7 | 4 / **19** / 1 |
| `mehrdeutig` S15 / S16 / S20 | 18 / 13 / 26 | 2 / 2 / 3 |
| `SICHER` | 0 | 3 (keiner korrigiert) |

**Bewertung**
1. Die Ursachenanalyse ist bestätigt: Mit gut sichtbarem Barrel verschwinden die zu kurzen Spitzen fast ganz, die
   Kameras sind sich einig, und die Fusion nutzt drei Kameras, sobald sie vorhanden sind.
2. **Der Mechanismus ist allgemeiner als „dunkler Barrel“:** Jetzt reißt die Maske am hellen Schaft ab. S16 sieht den
   Schaft vor hellem Hintergrund; die größte Fläche ist dann nur der Flight und wird als `nicht_laenglich` verworfen
   (19 von 53), obwohl das Barrelstück vollständig in der Maske liegt (`g3-v0002-d2.png`). In `g3-v0008-d2.png` endet
   die S15-Maske am Schaft, Spitze 158 mm daneben. Die Schwäche ist „nur die größte zusammenhängende Fläche zählt“.
3. Fällt S16 aus, bleibt das Paar S15+S20 mit 20 bis 35° Schnittwinkel. Dessen Schnitt ist radial schlecht bestimmt:
   Die Einzelspitzen liegen 2 bis 8 mm am Klick, der gebuchte Schnitt aber 5 bis 20 mm (z. B. v0001-d3, v0008-d3).
   Die Fusion nutzt gute Spitzen nicht als Messung.
4. Drei der vier Feldfehler sind Ringgrenzen bei 3 bis 5 mm Abstand (S20/T20, S19/T19, T20/S1), der vierte (15 mm)
   folgt aus Punkt 2. Die radiale Abweichung der korrigierten Darts ist im Mittel −3,3 mm (Median −1,4 mm, n = 18);
   ein kleiner systematischer Anteil aus Kalibrierung oder Spitzenende ist möglich, aber nicht belegt.
5. Der Spitzenstützungs-Prototyp bringt auf Silber nichts (49 → 48 von 53); er hilft nur, solange Spitzen zu kurz sind.

**Folgen für die Strategie:** A wird breiter gefasst (Bruchstücke derselben Dartachse farbunabhängig zusammenführen,
in beide Richtungen, Startfläche nicht zwingend die größte). B nutzt Spitzen als gewichtete Messung neben den Achsen
statt nur zur Paarwahl. Kalibrierung (PK-12) bleibt nachrangig, wird aber nach A und B an den Ringgrenzfällen neu bewertet.
