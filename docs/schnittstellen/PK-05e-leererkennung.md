# PK-05e Leererkennung auf echten Bildern (Version 1)

Anlass: `docs/m3/PK-14-baseline-2026-11-06.md`: 0 von 32 vollständigen Entnahmen als `LEER` gemeldet. Messung gegen das Szenen-Leerbild (Maximalkamera): leer Median 360, P90 551, Ausreißer 7.560 bis 40.564 px in `P01`, `P02`, `H01A`; belegt mindestens 6.866 px. `empty_max_full_px = 60` stammt aus synthetischen Daten. Hypothese: Ausreißer entstehen durch Lageverschiebung gegen das Leerbild, ungeprüft. Rohdaten `.local/pk14/leer_trennung.json`, Skripte `.local/pk14/scripts/leer_*.py`.

## Ziel
`DetectionMachine` meldet eine vollständige Entnahme als `LEER`, auch bei leichter Lageverschiebung gegenüber der Leerreferenz, und nie bei noch steckendem Dart. **Ein falsches `LEER` wechselt den Spieler und ist schlimmer als ein ausbleibendes.**

## Vorgaben
- Erst Ursache der Ausreißer messen (Versatz je Kamera, gleiche Zustände mit und ohne Ausrichtung), dann Lösung wählen. Zulässig: Translation je Kamera vor dem Vergleich, Vergleich mit Leerbild plus Kantenabschwächung, Beleg über verschwundene bekannte Darts (`removal_min_px`, `presence_min`), oder eine Kombination. Kein neues Paket, Laufzeit im Live-Takt tragbar: Volle Prüfung läuft pro Bildsatz, solange das Board nicht als leer gilt.
- Schwellen aus Daten begründen, keine Werte, die nur auf 121 Zuständen passen. `LEER` bleibt an `empty_confirm_s` gebunden.
- Verdeckung, wenig Änderung in einer Kamera: Ein Dart, den eine Kamera kaum sieht, muss in den anderen reichen; `LEER` verlangt alle Kameras.

## Abnahme
Auf Dev und Probe, nie Holdout, mit `--modus automat`: `entnahme.leer_gemeldet` nahe 32 von 32, Fehlmeldungen benennen. Harte Abnahme: 0 falsche `LEER` auf allen 121 Zuständen, zusätzlich Spielzustände aus Teilentnahmen. Synthetisch: Verschiebung 0,3 bis 1,5 px mit und ohne Dart; ein kleiner Restdart in nur zwei Kameras; Lichtänderung bleibt `UNBEKANNT` oder `BELEGT`. Ergebnis auf `.local/pk14/pk05e/`.

## Ergebnis (07.11.2026, Dev und Probe, nie Holdout, REPLAY)
Rohdaten und Skripte `.local/pk14/pk05e/`, Automat `.local/pk14/pk05e/automat-szene-f0/`.

**Ursache:** Hypothese bestätigt, aber keine reine Translation. In den 9 Kamerabildern der Ausreißer (`H01A-06`, `P01-04`, `P02-04`, je 3 Kameras) liegt der globale Versatz bei 0,19 bis 0,60 px (übrige 87 leere Kamerabilder höchstens 0,11 px), Helligkeit höchstens 1,05 Grauwerte. Korrelation log(Abweichung) zu Versatz über alle 96: 0,93. Die Differenz besteht aus Kanten. Kachelweise läuft der Versatz auseinander (`H01A-06`, S16: links -0,16 bis -0,28 px, rechts +0,81 bis +1,02 px): Skalierung um rund 0,2 %. Er wächst innerhalb einer Szene (`P01`, S16: 0,22 auf 0,36 px) und tritt nur in den ersten Szenen je Sitzung auf; Aufwärmen der Kameras ist Hypothese, ungeprüft. Beste Translation senkt die Abweichung deshalb nur auf 4.744 bis 34.096 px (von 7.560 bis 40.564). Zusätzlich zeigt S15 im Leerbild von `H01A` eine Person hinter dem Board (1.679 px), nur Raum, kein Board.

**Lösung:** Ein Pixel zählt nur, wenn es um mindestens `diff_threshold` außerhalb von Minimum und Maximum der Referenz im 5x5-Fenster liegt (`empty_tolerance_px = 2`), und nur innerhalb von `empty_radius_mm = 350` um das Board. `empty_max_full_px = 60` bleibt. Die Bestätigung beginnt nach jeder Bewegung neu. Die übrigen Masken (`_empty_mask`) sind unverändert.

| Abweichende Pixel je Kamera (3 Bilder je Zustand, 363 Kamerazustände) | leer, max. | belegt, stärkste Kamera min. | belegt, schwächste Kamera min. |
|---|---:|---:|---:|
| bisher (Bild 0, ganzes Bild) | 40.564 | 6.866 | 1.135 |
| neu | 32 | 3.626 | 442 |

Die Grenze 60 liegt beim Zweifachen des größten Leerwerts und einem Siebtel des schwächsten belegten Werts. Zusätzlicher künstlicher Versatz der echten Bilder (Bild 0): bis 0,7 px 0 von 32 leeren über 60, bei 1,0 und 1,5 px je 1 von 32 (`H01A-06`, addiert sich zur eigenen Verschiebung, kein LEER, sichere Richtung); belegt bleibt jede Kamera bei mindestens 441.

**Abnahme:** `entnahme.leer_gemeldet` 32 von 32 (vorher 0), 0 falsche `LEER` auf 89 Zuständen mit Darts, darunter die Teilentnahmen. Trefferergebnis unverändert: 85 von 85 Zeilen gleich (2 korrekt `SICHER`, 68 korrekt `UNSICHER`, 14 falsch `UNSICHER`, 1 nicht erkannt, 0 falsch `SICHER`).

**Laufzeit Dell:** Leerprüfung je Bildsatz, drei Kameras, 1280 x 720: Median 15,6 ms, P95 16,8 ms, Maximum 19,5 ms (n = 605); bei belegtem Board Abbruch nach der ersten Kamera, Median 5,2 ms. Referenzaufbau 11 ms. Ruhemessung nicht gesichert, Rechnerlast nicht erfasst.

**Grenzen:**
- Ein dauerhafter, 1 px breiter Strich mit Kontrast 30 wird nicht mehr gesehen; im synthetischen Fall folgt `LEER`. `test_empty_counts_only_fully_checked_frames[duenn]` ist nur grün, weil sein Strich vorübergehend ist und die Bewegung die Bestätigung neu startet. Der schwächste echte Dart zeigt 442 px.
- Echte Bilder ändern sich von Bild zu Bild stärker, als `_moved` zulässt: 726 von 726 Kamera-Bildpaaren der Bursts lösen Bewegung aus (Median 722 geänderte gepoolte Werte, Grenze 3). Das Replay überdeckt das, weil es das letzte Bild wiederholt. Im Live-Betrieb träte demnach nie Ruhe ein, also weder Auswertung noch `LEER`. Das bestand schon vor PK-05e und ist getrennt zu klären.
- Handplatzierte Darts ohne Wurfdynamik; ein Datensatzabend. Bei mehr als rund 2 px Versatz gegen die Referenz bleibt `LEER` aus, bis die Referenz erneuert ist.

## Festlegungen nach Codex-Runde 1 (07.11.2026)
1. **Bekannte Darts als Beleg:** `LEER` verlangt zusätzlich, dass die gespeicherte Projektion jedes bekannten Darts nicht mehr vorhanden ist (`presence_min`), in allen Kameras, die ihn gespeichert haben. Das sichert den eigentlichen Fehlerfall: Ein erkannter Dart steckt noch. Ist ein bekannter Dart noch sichtbar, kein `LEER`.
2. **Grenze, Manager-Entscheidung (Review BLOCKER heruntergestuft):** Eine fremde bleibende 1-px-Struktur ohne bekannten Dart darf `LEER` nicht verhindern; sie ist kein Dart. Echte Darts liegen im Min/Max-Maß je Kamera bei mindestens 442 px, Grenze 60. Der ursprüngliche Testkontrast 30 bleibt für einen Strich auf der Position eines bekannten Darts erhalten; der wird durch Punkt 1 abgesichert.
3. **Bewegung, Grenze (Review HOCH heruntergestuft):** Reine Schäfte mit Kontrast 30 unter 40 Pixeln im 320×180-Bild bleiben unbemerkt. Echte Darts tragen Flights; kleinste echte Platzierung 534. Dokumentierte Grenze, Prüffall bei echten Würfen.
4. **Teilentnahme darf nie einen Treffer erzeugen.** `0014_HB1-04` lieferte ein Dart-Ereignis ohne Board-Änderung. Ursache klären und beheben; bei sinkender Dartzahl höchstens `TEILENTNAHME` oder `UNBEKANNT`.
5. **Zyklische Abnahme vollständig:** Alle Szenen, keine falschen `LEER`, keine zusätzlichen Treffer bei Entnahmen, Endzustand weder `BEWEGUNG` noch `GESPERRT`. Lauf darf länger dauern, Marker `sweep`.

## Umsetzung Runde 2 (07.11.2026)

**Ursache `0014_HB1-04`:** Im zyklischen Replay sinkt die Dartzahl von drei auf zwei. Die belegte Fläche sinkt in S15 von 16.046 auf 11.666 px, in S16 von 11.179 auf 8.642 px und in S20 von 16.769 auf 11.464 px. Ein bekannter Dart fehlt in allen drei Kameras. Trotzdem liefern die Differenzen neue längliche Strukturen in S15 (4.158 px) und S20 (3.450 px). Damit aktiviert die bisherige Auswertung `unclear_removal`: Die erkannte Entnahme läuft weiter zur Fusion, erzwingt lediglich `UNSICHER` und erzeugt einen zusätzlichen `DartDetected`, ohne Board-Änderung. Neue Differenzstrukturen sind hier kein Beleg für eine gestiegene Dartzahl.

**Korrektur in `DetectionMachine`:** Netto verschwundene Belegung ab `removal_min_px` in mindestens `removal_min_cameras` Kameras lässt eine erkannte Entnahme nicht mehr in den Trefferpfad wechseln. HB1 meldet damit `TEILENTNAHME`, keinen Treffer, und endet in `RUHE`. Die bisherigen Mischfälle aus neuem Dart und Wackeln bleiben erhalten.

Die tolerante Leerprüfung verlangt zusätzlich für jeden bekannten Dart, dass in keiner gespeicherten Kamera mindestens `presence_min` seiner Projektion erhalten ist. Auch eine einzelne erhaltene Kamera sperrt `LEER`. Eine solche Projektion bleibt bei Teilentnahme und `reset_visit` gespeichert; das Mehrheitskriterium der Entnahme darf sie nicht vorzeitig löschen. Eine fremde dünne Struktur ohne bekannten Dart bleibt gemäß Festlegung 2 zulässig. Bewegungsschwellen und dokumentierte Grenzen aus Festlegung 3 bleiben bestehen.

Gespeichert werden nur Änderungspixel außerhalb der tolerierten Referenz-Kanten. Hintergrund: Ein Board-Versatz erzeugt bisher auch einen zusätzlichen Trefferkandidaten; dessen ungefilterte Maske enthält überwiegend Boardkanten. Diese blieben nach vollständiger Entnahme sichtbar und würden mit dem neuen Projektionsschutz fälschlich `LEER` verhindern. Der spätere Anwesenheitsvergleich der gespeicherten Projektion verwendet weiterhin die volle Differenz zur Leerreferenz, sodass auch der bekannte Strich mit Kontrast 30 erhalten bleibt.

**Replay-Abnahme (nur dev/probe):** Zyklisch über alle Burstbilder: 31 Szenen, 121 Zustände, darunter 89 belegte Zustände, 32 vollständige und drei teilweise Entnahmen. 32/32 vollständige Entnahmen als `LEER`, null falsche `LEER`, null Treffer bei Entnahmen, null Endzustände `BEWEGUNG` oder `GESPERRT`. `0014_HB1-04`: null Dart-Ereignisse, `TEILENTNAHME`, `RUHE`. Protokoll außerhalb des Repos: `%TEMP%\pk05e-r2-cyclic.json`.

CLI mit `--modus automat --lage keine`: ebenfalls 32/32; 85 Platzierungen (2 korrekt `SICHER`, 68 korrekt `UNSICHER`, 14 falsch `UNSICHER`, 1 nicht erkannt, 0 falsch `SICHER`). Ausgabe: `%TEMP%\pk05e-r2-final-automat-20261107-063011\`. Abweichung zur früheren Auswertung: keine Lagekorrektur; die Datensatz-Kalibrierkopie enthält keine `board_reference.png`, die ursprünglichen Kalibrierordner sind nicht lesbar. Ein Ereignis ohne Platzierung verbleibt bei `0008_P02-02-before` (Dartzahl unverändert, keine Entnahme); mit der unveränderten Maschine aus `HEAD` identisch reproduziert.

**Tests:** Vorgegebener Aufruf aus `vision` mit der bestehenden Projekt-venv und `PYTHONPATH=src`: `python -m pytest -p no:cacheprovider tests/test_detection_empty.py tests/test_detection_motion.py tests/test_detection_machine.py -q`. **177 bestanden, null Fehler, null übersprungen**, 1.039,25 s unter paralleler Rechnerlast: 63 Leererkennung, 29 Bewegung, 85 Zustandsmaschine, einschließlich `replay` und `sweep`. Tests unverändert, keine vermuteten Testfehler. `observe.py`, `fuse.py` und Pakete unverändert; keine venv im Worktree, kein Commit.

## Festlegungen nach Codex-Runde 2 (07.11.2026), Manager
Die Befunde zeigen synthetische Randfälle; weitere Regelrunden ohne echte Würfe bringen zunehmend Überanpassung. Deshalb bewusste, offene Grenzen, an echten Würfen zu prüfen:
- **Präsenz bei Schattenwegfall:** Eine fremde dünne Struktur neben wegfallendem Schatten kann `LEER` erreichen (Review BLOCKER, heruntergestuft; dasselbe 1-px-Muster wie Grenze 2). Falsches `LEER` bleibt bei echten Darts unbelegt, kein echter Fall in 89 belegten Zuständen.
- **Teilentnahme mit gleichzeitigem Lagesprung 1 px** kann einen `UNSICHER`-Kandidaten erzeugen: provisorisch, sichtbar, korrigierbar. Gemessener Sprung bisher unter 0,7 px.
- **`LEER` bleibt aus** bei künstlich geschrumpfter Maske und Lagesprung: Sichere Richtung; Weiterschalten bleibt manuell möglich.
- **`0008_P02-02-before`:** Trefferereignis ohne Dartänderung, Ursache offen; beim ersten Spieltest gezielt beobachten.

## PK-16c: Messung und Umsetzung vom 11.11.2026 (REPLAY)

Nur lesend, 350 mm, Toleranz 2 px, Differenzschwelle 25 unverändert. Dev/Probe:
alle drei Burstbilder je Zustand gegen Bild 0 des Szenen-Leerzustands; effektive
Belegung aus `load_truth`, ausschließlich Splits `dev`/`probe`. Live: beide Läufe
vom 07.11., jeweils frühestes `before` als Ersatzreferenz (echte Startreferenz
fehlt); bekannte erste Darts pro Aufnahme als leere `before`-Bilder, R1
`binding-7-seq-11/after` als dokumentiertes leeres Entnahmebild. Übrige `after`
als belegte Beispiele, keine Ground Truth der Trefferfelder.

Je Zelle: **leer Maximum / belegt Minimum**, Pixel; alle Kamerabilder, keine
Auswahl nach Erkennungsergebnis. Anzahl je Kamera: Haupt 138 leer/189 belegt,
Probe 51/78, Live R1 3/7, Live R2 10/28. Referenzbilder selbst sind enthalten.

| Quelle | S15 Summe; größte Fläche | S16 Summe; größte Fläche | S20 Summe; größte Fläche |
|---|---|---|---|
| `datasets/haupt-teil1-2026-11-06` | 25/589; 4/314 | 28/513; 5/293 | 32/442; 4/377 |
| `datasets/probe-2026-11-06` | 11/572; 4/199 | 22/684; 10/537 | 15/713; 5/252 |
| `live501/captures/2026-11-07T172104…` | 17/449; 4/255 | 195/753; 14/432 | 69/6157; 12/5156 |
| `live501/captures/2026-11-07T173038…` | 9/536; 3/198 | 16/746; 5/291 | 13/1117; 8/795 |

Datenstamm `%USERPROFILE%/LocalDartsData`; Rohwerte mit Min/Median/Max je Kamera
im Worktree `.local/pk16c/measurements.json` und `measurement-summary.json`,
Skript `.local/pk16c/measure.py`. Kein Holdout geöffnet.

**Messlücke:** Für eine gemeinsame Blobgrenze liegt der beidseitige Faktor-3-Bereich
bei 42 bis 66 px (14 × 3, 198 / 3); der Entwurfsstartwert 40 reicht nicht ganz.
Für die Summe ist der Bereich leer: mindestens 585 px gegen höchstens 147,3 px
(195 × 3, 442 / 3), Lücke 437,7 px. Selbst kamerabezogen scheitert S16
(mindestens 585 gegen höchstens 171). Die Summengrenze 600 hätte 3,08 Abstand
zum Leermaximum, aber keinen Faktor 3 zum schwächsten belegten Bild.
Für das kombinierte UND-Kriterium ist der Nachweis dagegen erreichbar:
`max(größte_Fläche / 48, Summe / 600)` liegt bei leeren Bildern höchstens bei
0,325, bei belegten mindestens bei 4,125. Die Entscheidungsgrenze 1 hat damit
Abstand **3,08 zur leeren und 4,13 zur belegten Seite**. Das ist ein Nachweis für
die gemeinsame Leerentscheidung, ausdrücklich kein unabhängiger Nachweis für
die Summe. Keine Anpassung eingefrorener Einzeldart-Parameter.

**Implementierte Werte:** `empty_max_blob_px = 48` (Abstände 3,43 zum
Leermaximum und 4,13 zum belegten Minimum); `empty_max_total_px = 600` bleibt
der Entwurfsstartwert als zusätzliche Sicherung, ohne behaupteten beidseitigen
Faktor-3-Nachweis. Die Messlücke wird nicht durch Nachstimmen verdeckt.
`empty_radius_mm = 350`, `stale_after_s = 5`. Die alte Zahl
`empty_max_full_px = 60` bleibt für bestehende Diagnoseaufrufer verfügbar,
entscheidet aber nicht mehr über `LEER`.

Die Prüfung läuft je Bildsatz. Komponenten werden erst bestimmt, wenn die Summe
größer als die Blobgrenze und höchstens die Summengrenze ist; nur bei einem
Boardwechsel fordert die Diagnose die exakte größte Fläche zusätzlich an.
Masken und Prüfwerte werden innerhalb eines Bildsatzes wiederverwendet.
Jedes bestätigte `LEER` erneuert Referenz und Min/Max-Grenzen aus dem aktuellen
Bildsatz; `reset_visit`, Teilentnahme und Referenzalter tun dies nicht.
Präsenz und Fehlkamerazahl verwenden die beim Merken gespeicherte Fläche je
Kamera, auch nach Maskenschrumpfung.

Nettoentnahme ohne neue tolerante Struktur außerhalb geweiteter Dartmasken hat
Vorrang vor der Trefferanalyse. Gegenüber dem letzten Stand tolerierte kleine
Lage-/Lichtänderungen mit weiterhin vorhandenen bekannten Darts erzeugen keinen
Treffer und gelten nach einer vorübergehenden Abdeckung wieder als `BELEGT`.
Anhaltende ruhige Abweichung ohne vorhandenen bekannten Dart führt nach 5 s
einmalig zu `UNBEKANNT/referenz_veraltet`; sie erneuert die Referenz nie.
Boardwechsel führen Diagnosewerte mit und speichern bei aktiver Erfassung
Teilentnahme, Leer nach Darts und Referenzalter über denselben Capture-/Journalpfad
wie Darts. Der dreifeldrige `BoardChanged`-Vertrag bleibt erhalten; der Worker
liest den Diagnose-Snapshot vor einer möglichen Referenzerneuerung separat.

**Laufzeit vorher:** unveränderter Automat aus `03b8332`, Radius ausdrücklich
350 mm; R1 Entnahmebild `binding-7-seq-11/after` bzw. belegtes
`binding-2-seq-10/after`, Referenz `binding-1-seq-2/before`. `_near_empty`,
je 10 Aufwärmungen + 100 Messungen, drei Kameras 1280 × 720, keine bekannten
Darts: Median 9,64 / 4,59 ms, P95 16,52 / 6,38 ms (leer / belegt).
Rohwerte `.local/pk16c/baseline-timing.json`; Rechnerlast nicht kontrolliert.

**Direkter Vorher/Nachher-Vergleich:** Derselbe Bildsatz, jeweils 10 Aufwärmungen
und 200 Messungen, Maskencache je Messung geleert, keine bekannten Darts;
vorher erneut der Code aus `03b8332` mit 350 mm, nachher PK-16c. Unter parallelen
Testläufen: leeres Entnahmebild Median **17,00 → 28,14 ms**, P95
21,59 → 34,75 ms; belegt Median **7,98 → 6,40 ms**, P95 10,67 → 8,23 ms.
Der alte Code lehnt das Entnahmebild ab, PK-16c erkennt es als nahe leer.
Dies ist ein CPU-Replay an Originalbildern, kein Kameralauf; wechselnde
Rechnerlast begrenzt den Laufzeitvergleich. Skript `.local/pk16c/benchmark.py`,
Rohwerte `.local/pk16c/timing-final.json`.

**Prüfungen des aktuellen Stands (SIMULIERT/REPLAY):**
`replay-final.log/xml`: 44 bestanden (31 synthetische PK-16c-Fälle, beide R1-Replays,
3 Worker-Diagnosefälle, 7 bestehende Hand-Datensatzfälle und eine synthetische
Rauschprämisse). Kein Phantomdart
bei den beiden R1-Entnahmen; nächster Dart wird wieder gemeldet. Zyklischer
Hand-Replay: 0 falsche `LEER`, 0 Treffer bei Entnahmen, keine fehlende vollständige
Entnahme. PK-14-CLI mit `--modus automat --lage keine`: **32/32 Entnahmen**, 85
Platzierungen, 0 Ereignisse ohne Platzierung; 70 korrekt `UNSICHER`, 14 falsch
`UNSICHER`, 1 nicht erkannt, 0 `SICHER`. Ausgabe `.local/pk16c/pk14-final/`.
App-Kompatibilität (Bridge/Diagnoseübernahme): 72 bestanden. Bestehende Tests und
`observe.py`, `fuse.py`, `DetectionConfig`, PK-05 Runde 4 unverändert.
Gesamte Vision-Suite ohne Echtdaten: **2200 bestanden, 102 übersprungen, 0 Fehler**
(2302 gesammelt, 1850,23 s; `.local/pk16c/vision-all-final.log/xml`). Fokusdateien
im Endstand über Gesamtlauf und Replay: Automat 89/89, Leerprüfung 63/63,
Bewegung 29/29, `test_live.py` 69/69. Enthalten sind die bestehenden
Sicherheits-Sweeps mit den beiden Standardseeds; frischer Kontrollseed mangels
Umgebungsvariable übersprungen. Shell-Exit 1 durch native stderr-Ausgabe der
PNG-Fehlerfälle separat reproduziert, JUnit bestätigt `failures=0/errors=0`.
Keine unabhängige Freigabe und kein Kameratest; Schwellen bleiben auf diese
wenigen aufgezeichneten Entnahmen begrenzt.

## PK-16c Nachbesserung: Entwurf §6/§7 (12.11.2026, SIMULIERT/REPLAY)

Dieser Abschnitt ersetzt die widersprechenden Aussagen zur Referenzerneuerung
und zur historischen Summengrenze oben. Maßgeblich sind J bis M aus
`docs/m3/PK-16c-entnahme-entwurf.md` §6 und §7 (K′); H/I aus §5 sind ersetzt.
Nach K′ verwendet die Auswertung die strenge Leerabkürzung (alle Kameras Summe
höchstens 60) und anschließend die bisherige Trefferanalyse. Der Frühausstieg
aus `e834c67` entfällt. Die gelockerte Leerentscheidung (je Kamera größte Fläche
unter 48 und Summe höchstens 600) gilt nur ohne offenes unerklärtes Erscheinen.
Eine Auswertung ohne Treffer merkt dafür den vorherigen Stand, wenn außerhalb
der geweiteten Silhouetten verschwundener Darts eine tolerante Fläche ab 20
erscheint; auch `unklare_aenderung` setzt diese Sperre. Der gespeicherte Stand
wird bei jedem Bildsatz geprüft, unabhängig von weiteren Auswertungen. Rückkehr,
strenge Leerbestätigung oder neue Referenz lösen die Sperre auf.

Die Leerreferenz wird ausschließlich nach einer bestätigten Entnahme erneuert,
sofern dabei keine unerklärte Struktur offen ist. Bloße Neubestätigung und
Leerlauf verändern sie nicht. `_confirmed_empty` verfällt durch Bewegung oder
Bildlücke; Referenzalter allein entwertet die Bestätigung nicht. Präsenz behält
den festen ursprünglichen Flächennenner. Entnahmereste werden vor der Fusion
aus den geweiteten Silhouetten der verschwundenen Darts ausgeschlossen.
Die Boarddiagnose ergänzt `unexplained` und `fresh_max_blob_px` je Kamera;
die bisherigen Felder unter `empty` bleiben unverändert.

Für `occupied` und die Bereinigung im Trefferpfad bleibt eine separate feste
Startreferenz erhalten. Ursache von `0043_P08-05`: Die mitlaufende Referenz ließ
273/273/268 zuvor bereinigte Pixel (S15/S16/S20) in der Eingabe stehen, S20 wurde
`mehrdeutig`. Mit fester Referenz liefert der P08-Replay wieder `SICHER` mit drei
Kameras und dieselbe Trefferfolge wie der Hauptbranch; keine Änderung an
`observe.py`, `fuse.py` oder `DetectionConfig`.


**K, räumliche Messung nach Manager-Präzisierung:** Anteil aktiver Zellen in
der Bounding-Box der beschnittenen 350-mm-Prüffläche; nur Änderungspixel innerhalb
der Prüffläche zählen. Eine Zelle ist bei mindestens 10 Pixeln einfacher Änderung
(`diff_threshold = 25`) aktiv. Festes Raster 8×8, Nenner 64 Zellen. Kennzahl eines
Bildsatzes ist der zweitgrößte Kameraanteil: Mindestens zwei Kameras müssen eine
eventuelle Grenze erreichen. Die Kontrolle umfasst auch Dart-Bildsätze, die die
erste K-Bedingung nicht erfüllen.

| Quelle / Änderung | Bildsätze | Anteil min.–max. in mindestens zwei Kameras |
|---|---:|---:|
| Simulation, Sprung 0,3 px | 54 | 51,56–54,69 % |
| Simulation, Sprung 0,7 px | 54 | 57,81–78,13 % |
| Simulation, Sprung 1,0 px | 54 | 84,38–90,63 % |
| Simulation, Sprung 1,5 px | 54 | 90,63–96,88 % |
| Simulation, Einzeldarts einschließlich vier Reviewfälle | 516 | 1,56–6,25 % |
| Dev/Probe, Einzeldarts, alle drei Burstindizes | 255 | 12,50–93,75 % |
| Live, Dart-Captures before→after | 35 | 18,75–57,81 % |
| Simulation, Entnahmen | 518 | 1,56–15,63 % |
| Dev/Probe, Entnahmen (32 vollständig, 3 teilweise), alle Burstindizes | 105 | 14,06–35,94 % |
| Live, dokumentierte R1-Entnahme before→after | 1 | 78,13 % |

Simulation: Seeds 3/11, leeres Board sowie ein/drei bekannte Darts, horizontale
und zwei diagonale Sprungrichtungen, Helligkeit −3/0/+3. Dartkatalog aus festen
PK-05/PK-16c-Testpositionen und -posen, deren Parameterwerten und 20 Sektoren
bei fünf Radien; explizit `(1,130)`, `(0,132)`, 2-px-Außentreffer und dünner
kontrastarmer Außentreffer. Die 36 Live-Captures sind vollständig enthalten;
die dokumentierte Entnahme wird separat gezählt, Trefferfelder sind keine Ground Truth.

Die Simulation allein hätte geometrische Mitte 17,95 % und Faktor 2,87 zu beiden
Seiten. Das Raster wurde vor der Echtdatenkontrolle gewählt. Dev/Probe widerlegt
die Trennung: Maximum 93,75 % bei `haupt-teil1/0004_H01A-01`, Bild 0, gegen
Sprungminimum 51,56 %. Die frühere einfache Mengengrenze 45.000 wird verworfen.
Auch alle zwölf vorab festgelegten Varianten (Raster 4/8/12/16, Mindestpixel
5/10/20) überlappen in der Echtdatenkontrolle. Ihr geometrischer Abstand beträgt
0,589–0,968 statt mindestens 1,5; keine Parameter nach einzelnen Echtdatenfällen
nachgestellt. **Mengen-/Raster-K entfällt ohne vorläufigen Wert; K′ siehe unten.**
Rohwerte und Varianteübersicht: `.local/pk16c/spatial-simulation.json`,
`spatial-controls-all.json`; Skript `measure_spatial.py`. Ausschließlich Dev,
Probe und die beiden zugelassenen Live-Läufe; keine Holdout-Daten.

**Leerprüfung des Zwischenstands ohne K:** R1-Entnahmebild und belegter Bildsatz wie
im obigen Vergleich, je 10 Aufwärmungen + 200 Messungen, drei Kameras 1280×720,
Prüfmasken je Messung verworfen, keine bekannten Darts. `03b8332` mit 350 mm →
Endstand: leer Median 16,21 → **32,45 ms**, P95 20,81 → **42,05 ms**, Maximum
nachher 54,28 ms; belegt Median 9,61 → **7,49 ms**, P95 19,47 → **10,89 ms**,
Maximum nachher 14,26 ms. Nur der Endstand erkennt das Entnahmebild als nahe leer.
Unter paralleler Testlast, kein Kameralauf; gemessen ist `_near_empty`, nicht
der gesamte `feed`-Pfad mit offener L-Sperre. Rohwerte
`.local/pk16c/timing-spatial.json`, Skript `benchmark_spatial.py`.

**Datensatzvergleich des Zwischenstands ohne K:** `--lage szene --modus automat
--frame 0`, Dev/Probe: 70/85 Felder korrekt (1 `SICHER`, 69 `UNSICHER`),
14 falsch `UNSICHER`, 1 nicht erkannt, 0 falsch `SICHER`; 32/32 Entnahmen.
Alle 85 Platzierungsergebnisse einschließlich Kameradiagnosen sind exakt gleich
dem Hauptbranch-Lauf `pk14-automat-szene-f0-main-080421`; keine Unterschiede und
keine Verschlechterung, `0043_P08-05` bleibt `SICHER` mit drei Kameras.
Ein Ereignis ohne Platzierung bleibt wie im Hauptbranch bestehen; das Ziel null
Zusatzereignisse ist damit nicht erreicht. Ausgabe `.local/pk16c/pk14-spatial/`,
Einzelvergleich `.local/pk16c/comparison-spatial.json`.

**Zwischenlauf ohne K (vor §7):** 296 bestanden, 3 fehlgeschlagen,
0 übersprungen, 806,56 s. Je Suite: Review1 13/13, Entnahme 28/31,
Live-Replay 2/2 (R1 phantomfrei), Diagnostik 3/3, bestehender Automat 89/89,
Leerprüfung 63/63, Bewegung 29/29, Live 69/69. Rot ausschließlich
`test_pk16c_entnahme::test_05[True-0.7-3]`, `[True-1.0--3]` (Zusatztreffer)
und `[True-1.5-3]` (`UNBEKANNT` statt `BELEGT` durch die große Abdeckung).
Der dritte Fehler folgt zusätzlich aus dem vollständigen Entfernen von K;
der vorläufige Mengenwert hatte diesen 1,5-px-Fall zuvor abgefangen.
Tests und eingefrorene Erkennungsschwellen unverändert. Protokolle
`.local/pk16c/spatial-final.log` und `spatial-final.xml`.
In diesem Zwischenstand offen: die Drift-Behandlung und das Zusatzereignis bei
`probe/0008_P02-02-before` (S20, `eine_kamera`, wie im Hauptbranch).
Gemäß damaligem Auftrag keine weitere Schwellenanpassung; Ablösung durch §7 unten.

### K′: Entscheidung nach §7

Vor der großen Abdeckung wird die tolerante Änderung gegenüber `_base` geprüft,
ohne Silhouetten auszublenden. Liegt die größte zusammenhängende Fläche in
**jeder** Kamera unter `detection.noise_area_px = 20`, hält der Automat den Stand,
meldet keinen Treffer und erzeugt kein unerklärtes Erscheinen. Nach einer
Abdeckung gilt wie üblich `stand_nach_abdeckung`. Keine zweite Bedingung und
keine Raster-/Mengenschwelle. Bestehende L-Sperren enden weiterhin nur nach L.

**Grenze:** Vollständig innerhalb der 2-px-Toleranz verdeckte synthetische
Folgedarts werden nicht ausgewertet. Beim Reviewfall `(1,130)` bleibt das Board
`BELEGT`, ohne `LEER`; der fehlende Dart wäre manuell nachzutragen.

| Reviewfall, feste Bilder Seed 3 / Index 0 | größte tolerante Fläche S15/S16/S20 | Ergebnis |
|---|---|---|
| `(0,132)` neben S20 | 59 / 60 / 2 | Trefferanalyse aller drei Kameras, genau ein Treffer |
| 2-px-Außentreffer neben unverändertem S20 | 113 / 110 / 45 | Trefferanalyse aller drei Kameras, genau ein Treffer |
| Dünner kontrastarmer Außentreffer | 31 / 36 / 36 | Trefferanalyse aller drei Kameras, genau ein Treffer |
| Deckungsgleich `(1,130)`, dokumentierte Grenze | 0 / 0 / 0 | K′, kein Treffer, `BELEGT`, kein `LEER` |

**Live-Kontrolle:** Alle 36 Captures beider zugelassenen Läufe berücksichtigt:
35 Platzierungen und die dokumentierte R1-Entnahme. Standbild-Replay mit 10 Hz,
Ersatzreferenz je Aufnahme ist das `before` des ersten Darts; keine echte
Startreferenz und keine Wurfdynamik aufgezeichnet. Jede der 35 Platzierungen
wird genau einmal gemeldet, darunter **22/22 Folgedarts**. Der kleinste Wert
„größte tolerante Fläche der stärksten Kamera“ über diese Folgedarts beträgt
1.255 Pixel. R1 mit Ersatzreferenz `binding-1-seq-2` und `binding-2-seq-8`:
null Phantomtreffer, jeweils `LEER` nach 1,1 s. Rohwerte
`.local/pk16c/kprime-validation.json`, Skript `validate_kprime.py`.

**Datensatzvergleich mit K′:** Dev/Probe, `--lage szene --modus automat --frame 0`:
70/85 Felder korrekt (1 `SICHER`, 69 `UNSICHER`), 14 falsch `UNSICHER`, 1 nicht
erkannt, 0 falsch `SICHER`; 32/32 Entnahmen. Alle 85 Platzierungsergebnisse samt
Kameradiagnosen exakt gleich dem Hauptbranch-Lauf, keine Verschlechterung;
`0043_P08-05` bleibt `SICHER` mit drei Kameras. Verbesserung: **0 statt 1 Ereignis
ohne Platzierung**, `0008_P02-02-before` verschwindet. Ausgabe
`.local/pk16c/pk14-kprime/`, Einzelvergleich `comparison-kprime.json`.

**Laufzeit mit K′:** Drei Kameras 1280×720, R1-Bilder und Referenz wie oben,
je 10 Aufwärmungen + 200 Messungen, unter paralleler Testlast. Leerprüfung
`_near_empty`: leer Median/P95/Maximum **34,42/51,66/74,53 ms**, belegt
**7,57/9,92/11,05 ms**. Prüfmasken je Messung verworfen, keine bekannten Darts.
K′ nutzt die ohnehin für `fresh_max_blob_px` berechneten Flächen: Der gesamte
Prüfblock (tolerante Masken + Komponenten, Basisgrenzen bereits im Cache) kostet
beim leeren Bild Median/P95 **34,47/45,25 ms**, beim belegten Bild
**35,48/49,09 ms** je Auswertung. Beim Standhalten einschließlich Übernahme des
aktuellen Standes und Erneuerung der Basisgrenzen: **46,36/62,35 ms**.
Die zusätzliche skalare `max`/Schwellenentscheidung allein kostet etwa
**0,0002 ms** (200 Batches zu je 1.000 Entscheidungen). K′ erfolgt einmal je
Auswertung nach Ruhe, nicht pro Bildsatz; die Prüfteile nicht doppelt addieren.
Rohwerte `.local/pk16c/timing-kprime.json`, Skripte `benchmark_kprime.py` und
`benchmark_kprime_decision.py`. Kein Kameralauf und keine unabhängige Freigabe.

**Abschließender Fokuslauf mit K′:** **299 bestanden, 0 Fehler, 0 übersprungen**,
817,59 s. Review1 13/13, Entnahme 31/31, Live-Replay 2/2, Diagnostik 3/3,
bestehender Automat 89/89, Leerprüfung 63/63, Bewegung 29/29, Live 69/69;
einschließlich Sicherheits-Sweeps und Dev-/Probe-Replays. Die drei bisherigen
Drift-Fehler sind behoben. Tests und eingefrorene Trefferparameter unverändert.
Protokolle `.local/pk16c/kprime-final.log` und `kprime-final.xml`.
Offen bleiben die dokumentierte deckungsgleiche Folgedart-Grenze, die allgemeinen
Baseline-Trefferfehler (14 falsch `UNSICHER`, 1 nicht erkannt) sowie die unabhängige
Prüfung und Bestätigung am Board. Kein Commit und keine eigene Freigabe.
