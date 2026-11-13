# PK-16i-2 – Spitzen als gewichtete Messung

Die folgenden Abschnitte dokumentieren Runde 1 (`c3f4e01`, WIP-Sicherung durch
den Manager). Das aktuelle Verfahren und die Nachbesserung stehen im Nachtrag
„Runde 2“ am Dateiende; historische Endzahlen bleiben als Vergleich erhalten.

Implementierung im Worktree `pk16i2`, ausgehend von `60bf21b`. Uncommittet;
unabhängige Prüfung und Entscheidung liegen beim Manager. Keine Kamera/Hardware,
keine Änderung von Quelldaten, Kalibrierung oder Wahrheit, kein Holdout.

## Verfahren und Grenzen

`fuse.py` berechnet zunächst den bisherigen Vorschlag einschließlich aller
SICHER-Prüfungen. Ein bisher sicheres Ergebnis behält exakt seine LS-Position;
es gibt keinen neuen Weg zu SICHER. Zusätzlich sperren Herkunft >1 und
Budgetabbruch direkt, auch wenn ein abgeleitetes Texturflag fehlen sollte.
Herkunfts-, Struktur- und Texturzweifel sämtlicher Eingaben bleiben Qualitätsvetos,
auch nach Kameraauswahl. Für ein lediglich unklares Spitzenende gelten weiter
die bisherigen End-/Achsprüfungen; dessen Spitzengewicht ist null.
`machine.py`, Entnahme-, Leer- und Bewegungslogik bleiben unverändert.

Für unsichere Ergebnisse liefern zweifelsfreie Spitzen Startpunkte. Eine solche
Spitze braucht Unterstützung durch mindestens eine fremde Achse. Die passende
Gruppe gewinnt nach Spitzenkonsens, Anzahl passender Achsen, normiertem Restfehler
und stabiler Kamera-ID. Alle konsistenten Achsen dieser Gruppe gehen ein,
einschließlich einer dritten Kamera mit unbrauchbarer Spitze.
Die verwendeten Spitzen müssen auch untereinander längs kompatibel sein:
paarweiser Abstand höchstens Summe ihrer Längsbudgets. Die größte kohärente
Teilmenge gewinnt, danach die normierte Nähe zum Achsenschnitt. Eine isolierte
Spitze weiter als `max_tip_gap_mm` vom Schnitt bekommt kein Gewicht. Damit
können einige gute Spitzen einen schlecht bestimmten Fernschnitt begrenzen,
während eine einzelne kurze Spitze den korrekten flachen Schnitt nicht zieht.

Danach wird eine 2×2-Ausgleichsrechnung gelöst: pro Achse eine Normalenmessung
mit Gewicht `1/e_quer²`, pro brauchbarer Spitze eine Längsmessung mit
`1/e_laengs²`. Quer- und Längsevidenz derselben Spitze werden nicht doppelt gezählt.
Das Querbudget interpoliert/extrapoliert die vorhandenen Endpunktbudgets an der
Startlage. Nullbudgets bezeichnen exakte synthetische Eingaben (numerischer
Nennerboden 1e-9 mm). Flache Schnittwinkel erzeugen automatisch eine schwache
Eigenrichtung der Normalenmatrix; dort wirken gute Längsmessungen stärker.
Das gemeldete Fehlerbudget wird mit der gewichteten Messmatrix fortgepflanzt,
auch bei zwei Kameras: Maximum über die Ecken des Messfehlerquaders, mit
Restfehlern zusätzlich zum jeweiligen Messbudget. Dies gilt bei festgehaltener
Auswahl und Gewichtung; weder robuste Neuauswahl noch gemeinsame systematische
Kalibrierfehler werden dadurch statistisch begrenzt. Ein unabhängiges lineares
Orakel prüft die Fortpflanzung. Zusatz-TDD: zunächst ein roter Fall wegen
fehlendem Zweikamera-Budget, danach grün.

Das Längsbudget ist das Maximum aus `agreement_mm` und der Länge eines belegten
Spitzenintervalls (`max(axis_pixel_error_px, end_min_px)` Pixel), umgerechnet mit
`Länge(axis_mm)/Länge(axis_px)`. Dieser gemessene Sehnenmaßstab berücksichtigt
Blickverkürzung, ist ohne lokale Homographie in der Beobachtung jedoch nur ein
mittlerer Pixel→mm-Maßstab, kein exakter lokaler Jacobian. `agreement_mm` bleibt
ein konservatives Budget für Endlage/Parallaxe, kein statistisches Sigma.
Kompatibilität braucht höchstens das größere aus diesem Längsbudget plus fremdem
Querbudget und `agreement_mm`. Es werden keine Fall- oder Sektorkonstanten ergänzt.

Gruppierte, texturunsichere, strukturell mehrdeutige, budgetbegrenzte und
spitzenmehrdeutige Beobachtungen erhalten **Spitzengewicht null**. Ebenso
Spitzen abseits ihrer eigenen Achse oder ohne fremde Achsenstützung. Ihre Achsen
können weiter zum unsicheren Vorschlag beitragen; ihr Zweifel bleibt erhalten.
Fehlt brauchbare Spitzenevidenz, bleibt der frühere Achsen-/Paarvorschlag.
Bei fast parallelen Achsen unter `min_axis_angle_deg` bleibt der bisherige
Spitzenkonsens, statt einen Fernschnitt zu erzwingen. Eine Einzelkamera wird
niemals SICHER.

Neue `review_flags` und ein entsprechender primärer Grund kennzeichnen
`sicht_widerspruch` (grober Querwiderspruch gegenüber dem gestützten Vorschlag),
`lage_unplausibel` (außerhalb `plausible_radius_mm`) und `einzelsicht_zweifel`.
Alle bleiben vorläufige, ausdrücklich UNSICHERE Buchungen. Ein realer Fehler
>50 mm ist ohne Wahrheit nicht allgemein erkennbar: Eine einzelne fehlerhafte
Messung innerhalb des Plausibilitätsradius kann nur anhand ihrer vorhandenen
Zweifel gekennzeichnet werden. Auch ein realer weiter Fehlwurf kann unplausibel
markiert werden; er wird deshalb nicht verworfen oder auf das Board geklemmt.

## TDD und negative Versuche

Auf unveränderter Produktion: `tdd-red.txt`, **20 fehlgeschlagen / 17 bestanden**.
Neue synthetische Fälle: alle Zweierkombinationen bei 20/25/35°, kurze Spitze,
richtige Schnittgeometrie trotz Ausreißerspitze, grob falsche Sicht, drei
konsistente Kameras, sämtliche Herkunfts-/Qualitätsvetos, Einzelkameras,
Plausibilitätskennzeichnung, Reihenfolge und kein neuer SICHER-Pfad.
Weitere Gegenproben prüfen die tatsächliche Abnahme des Spitzengewichts bei
schlechterem Pixelmaßstab und ein Veto einer abgelehnten Kamera.

Ein anfänglicher fester 20-mm-Kompatibilitätskreis nahm eine fremde Achse in
einer synthetischen Ausreißerprobe auf; die korrekte Lage verschlechterte sich
um 8,97 mm. Ersetzt durch die Summe der vorhandenen geometrischen Budgets.
Ein fester 6-mm-Kreis war dagegen für fehlerbehaftete flache Achsen zu eng.
Nullbudgets als gewöhnliche 3-mm-Budgets zu behandeln verschob exakte Achsen;
exakte Messungen erhalten jetzt entsprechend hohe Information. Ein früher
Versuch erzwang den 286-mm-Fernschnitt fast paralleler exakter Linien; der
bestehende Winkel-/Konsensrückfall bleibt nun aktiv. Kein Echtdatenlauf zur
Abstimmung dieser Varianten.

Zwei bestehende Testverträge ändern sich gezielt: Eine richtige dritte Achse
mit kurzer Spitze darf nun an UNSICHER mitwirken (Positions- und Qualitätschecks
bleiben); der gemeldete Achsenrestfehler muss sich bei gewichteten unsicheren
Positionen auf die tatsächliche neue Lage beziehen, nicht auf den alten LS-Punkt.
Keine xfail-Änderung. Ein neues Maßstabstest-Orakel hatte zunächst ein falsches
Vorzeichen des unabhängig berechneten Schnittpunkts; korrigiert, keine Lockerung.

Ein erster Messstart wurde vor Abschluss angehalten und vollständig nach
`.local/pk16i2/messstart-abgebrochen/` verschoben (inklusive Quelltextstand).
Keine seiner Kennzahlen wird als Endmessung verwendet. Grund war eine weitere
synthetische Gegenprobe, keine Auswertung der Echtdatenfelder: Bei 20° Schnitt
lag eine 25 mm kurze Spitze noch im Querbudget und verschob den korrekten
Schnitt. Zusatz-TDD `tdd-flat-outlier-red.txt`: vier rot, 15 grün, 40 abgewählt;
einschließlich fehlender grober Querwiderspruchskennzeichnung bei nur zwei
Kameras. Längskonsens und allgemeines Zweikamera-Veto beheben beide Fälle.
Eine isolierte 50-mm-Fernspitze bei 9° wurde separat zuerst rot belegt
(`tdd-far-tip-red.txt`); die vorhandene `max_tip_gap_mm`-Grenze sperrt jetzt
deren Alleineinfluss. Der begonnene erneute Sicherheitssweep wurde für diese
letzte synthetische Ergänzung gestoppt; sein Teilprotokoll zählt nicht als grün.
Danach werden die gezielten Prüfungen und eine vollständige serielle Endmessung
auf einheitlichem Code ausgeführt. Keine Fälle, Sektoren oder Messzahlen dienen
als neue Gewichtskonstanten.

## Endmessung (REPLAY)

Messziele nicht vollständig erfüllt: Hand85 schlechter als R7, bestätigte Feldverschlechterungen gegenüber R7.

Quellstand `60bf21ba3149d3b1cb829012522b5c96467bd16b` plus uncommitteter Patch. Alle endgültigen Rohartefakte unter
`C:/Users/Darts/Projects/CustomDartSoftware/.local/worktrees/pk16i2/.local/pk16i2/`. Der frühere angehaltene Start in `messstart-abgebrochen/`
ist ausgeschlossen. Auf dem abschließenden Produktionsstand wurden die folgenden
Läufe vollständig nacheinander ausgeführt; jede Auswahl genau einmal Live und Hand.

| Datensatz | Baseline | R7 | Neu richtig/falsch | SICHER Endlauf / falsch |
|---|---:|---:|---:|---:|
| Schwarz | 3/13 | 14/2 | 14/2 | 0/0 |
| Silber | 49/4 | 50/3 | 51/2 | 3/0 |
| 07.11. | 1/4 | 5/0 | 4/1 | 0/0 |
| Hand85 | 70/15 | 78/7 | 77/8 | 1/0 |

Schwarz: 16 bestätigte/90, 74 unbestätigt. Silber: 18 explizit und 35 implizit bestätigt.
07.11.: fünf bestätigte/34, 29 unbestätigt. Hand85: alle 85 einschließlich Nichterkennung,
Soll-/Sichtposition etwa 3 mm unsicher. Implizite Positionen sind keine mm-Wahrheit.

| Datensatz / Wahrheitsklasse | n | richtig/falsch neu |
|---|---:|---:|
| Schwarz / akzeptiert_unbestaetigt | 74 | 0/0 (unbewertet) |
| Schwarz / bestaetigt_feld_korrigiert | 14 | 13/1  |
| Schwarz / bestaetigt_lage_korrigiert | 2 | 1/1  |
| Silber / bestaetigt_feld_korrigiert | 4 | 2/2  |
| Silber / bestaetigt_lage_korrigiert | 14 | 14/0  |
| Silber / implizit_bestaetigt | 35 | 35/0  |
| 07.11. / akzeptiert_unbestaetigt | 29 | 0/0 (unbewertet) |
| 07.11. / bestaetigt_feld_korrigiert | 3 | 2/1  |
| 07.11. / bestaetigt_lage_korrigiert | 2 | 2/0  |
| Hand85 / feld_sicher | 50 | 45/5  |
| Hand85 / grenznah | 35 | 32/3  |

### Reparierte und verschlechterte Darts

| Datensatz / ID / Dart | Wahrheit | Feld R7 → neu | Einordnung |
|---|---|---|---|
| 07.11. / 2026-11-07T173038-714458Z-698c3c6d485b4e298c0d239e39642917/binding-5-seq-16 / v0004-d1 | T20 | T20 → S20 | degraded |
| Silber / 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-44-seq-63 / v0013-d3 | MISS | S18 → MISS | repaired |
| Hand85 / probe-2026-11-06/0019_P04-02 / 0019_P04-02 | S16 | S16 → MISS | degraded |

**Ursachen der beiden Regressionen (gespeicherte Fusionsaufrufe, kein neuer Erkennungslauf):**

- 07.11. `v0004-d1`: Die einzige zweifelsfreie Spitze stammt von S15; S16/S20
  bleiben gruppiert/texturunsicher und erhalten Spitzengewicht null. Messung und
  Achsengewichte verschieben den Dreikameravorschlag um 1,25 mm nach innen über
  die Triplegrenze: T20→S20, Sollabstand 2,862→3,966 mm. Weiter UNSICHER.
- Probe `0019_P04-02`: Die formal zweifelsfreie S20-Spitze liegt selbst rund 26 mm
  falsch. Sie wählt die schwache, mehrdeutige S16-Achse mit breitem Fehlerbudget;
  die gute S15-Achse mit gruppierter Spitze fällt aus der Gruppe. S15+S20 wird
  durch S16+S20 ersetzt, S16→MISS, Fehler 1,453→25,326 mm. Die neue Kennzeichnung
  `sicht_widerspruch` macht die Verschlechterung sichtbar, behebt sie aber nicht.

Der unveränderte alte Algorithmus auf jeweils identischen gespeicherten Eingaben
liefert genau die R7-Position: direkte Fusionsregressionen, keine bloße Vorlaufkaskade.
Offen ist insbesondere der übermäßige Einfluss einer einzelnen formal sauberen,
inhaltlich aber falschen Spitze gegenüber einem guten Achsenpaar.
Beleg: `inspect_regressions.py` / `regression-analysis.txt`, `fusion-calls.jsonl`.

Alle Feldwechsel (auch unbestätigte und falsch→anders falsch) einzeln in
`feldwechsel-r7.md` und `feldwechsel-baseline.md`, vollständige Koordinaten,
Qualitätsänderungen, Verluste/Zusätze und jede positive Positionsfehlerdifferenz
in `results-details.json` bzw. `positionsverschlechterungen-*.md`.
Verlorene Erkennungen gegenüber R7: 0; zusätzliche: 0.
Neue SICHER gegenüber R7: 0; verlorene: 0. Einzelheiten in
`results-details.json:comparisons.r7.quality_changes`; jede sichere Ausgabe wurde
zusätzlich gegen den alten Algorithmus auf identischen Beobachtungen geprüft.

### Grobe Fehllagen und Kennzeichnung

Aktuelle Lagefehler >50 mm: Schwarz 0, Silber 0, 07.11. 1, Hand85 2. Alle drei verbleibenden groben Fehllagen sind UNSICHER und tragen einen eigenen Prüfgrund.

| ID / Dart | Feld R7 → neu | Fehler R7 → neu mm | Qualität / Grund neu | Flags neu |
|---|---|---:|---|---|
| 2026-11-07T173038-714458Z-698c3c6d485b4e298c0d239e39642917/binding-22-seq-48 / v0010-d1 | MISS → MISS | 189.351 → 189.351 | UNSICHER/einzelsicht_zweifel | einzelsicht_zweifel |
| 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-44-seq-63 / v0013-d3 | S18 → MISS | 88.579 → 4.512 | UNSICHER/sicht_widerspruch | sicht_widerspruch |
| haupt-teil1-2026-11-06/0004_H01A-01 / 0004_H01A-01 | MISS → MISS | 1822.868 → 1822.868 | UNSICHER/lage_unplausibel | (Handformat: primärer Grund) |
| haupt-teil1-2026-11-06/0015_HB1-05 / 0015_HB1-05 | S16 → S16 | 64.361 → 64.361 | UNSICHER/sicht_widerspruch | (Handformat: primärer Grund) |

Alle weiteren >50-mm-Lagen stehen mit ID, Wahrheit, Qualität und Grund unter
`results-details.json:summary.current.<Datensatz>.gross`. Kein Wahrheitsersatz durch
nur akzeptierte Livepositionen. Die Kennzeichnung ist keine allgemeine Garantie,
jeden tatsächlichen >50-mm-Fehler ohne Positionswahrheit erkennen zu können.

### Kamera-Ablation

| Kameras | Schwarz | Silber | 07.11. | Hand85 | Entnahmen Hand | unzugeordnete Hand-Ereignisse |
|---|---:|---:|---:|---:|---:|---:|
| S15-S16 | 14/2 | 51/2 | 3/2 | 72/13 | 32/32 | 0 |
| S15-S20 | 13/3 | 49/4 | 3/2 | 71/14 | 32/32 | 1 |
| S16-S20 | 13/3 | 50/3 | 3/2 | 75/10 | 32/32 | 1 |
| S15 | 11/5 | 46/7 | 2/3 | 67/18 | 32/32 | 3 |
| S16 | 10/6 | 49/4 | 2/3 | 64/21 | 32/32 | 0 |
| S20 | 13/3 | 46/7 | 2/3 | 61/24 | 32/32 | 3 |

Feldzahlen verwenden ausschließlich die oben genannten Wahrheitsklassen.
Alle Ablationen höchstens UNSICHER; ausgelassene Kameras liefern keine Beobachtung.
Die Handablation filtert Bilder/Kalibrierungen vor dem unveränderten Szenenautomaten;
die Lagekompensation bleibt die archivierte/szenenweise Basis. Das ist Erkennungsverhalten
mit kleinerem Kamerasatz, kein Nachweis des Live-Workers bei Kameraausfall.
Originale Entnahme-/Bewegungsschwellen sind unverändert.

### Gepaarte Laufzeit

Referenz `feature/mvp-auto-x01` = `0755f156dff2982e43c95f6e28485623967cb2a5`; dessen Erkennung enthält
bereits PK-16i-1. `config.py`, `observe.py`, `machine.py` wurden vor der Messung
auf Textidentität geprüft. Kein Umdeuten des früheren +45-ms-Befunds gegen die
ältere Maskenfassung als aktueller Vergleich.

Ein warmer plus drei alternierende gepaarte Durchläufe auf identischen geladenen
Arrays, drei Kameras: `observe_camera` + `_agreeing_tips` + `fuse`, Bildlesen außen.
Median je Bildsatz, dann gepaarte Differenz; sämtliche Rohwiederholungen und
Ausnahme-IDs in `timing.json`. Keine Worker-/USB-/Gesamtlatenzgarantie.

| Datensatz | n | Referenz / neu Median ms | gepaart Δ Median / P90 / Max ms | >+10 ms |
|---|---:|---:|---:|---:|
| Schwarz | 90 | 89.49/89.83 | 0.39/1.27/4.87 | 0 |
| Silber | 53 | 90.61/91.50 | 0.55/1.83/3.98 | 0 |
| 07.11. | 34 | 94.24/94.13 | 0.16/1.31/2.27 | 0 |
| Hand85 | 85 | 90.55/91.14 | 0.29/1.50/2.73 | 0 |

### Tests, Herkunft und Übergabe

- `final3-test_pk16i2_fusion.txt`: 60 passed in 0.24s
- `final3-test_detection_fuse.txt`: 92 passed in 3.04s
- `final3-test_detection_axis.txt`: 237 passed in 15.19s
- `final3-test_detection_axis_safety.txt`: 62 passed in 10.21s
- `final3-test_detection_safety_sweep.txt`: 94 passed, 1 skipped in 557.13s (0:09:17)
- `final3-test_detection_machine.txt`: 89 passed in 132.67s (0:02:12)
- `final3-test_pk16c_entnahme.txt`: 28 passed, 3 xfailed in 118.25s (0:01:58)
- `final3-test_pk16i_review3.txt`: 32 passed in 1.61s
- `final3-test_pk16i_e40a.txt`: 44 passed in 3.00s

Summe **738 bestanden**, drei bekannte strikte PK-16c-xfail, ein erwarteter Skip
ohne frischen Kontrollseed; kein XPASS. Jede Datei einzeln, beide Datenvariablen,
Hauptprojekt-venv aus `vision/`, keine volle Suite. Alle früheren unvollständigen
Test-/Messstarts sind ausdrücklich keine Abschlussnachweise.

Jeder Lauf enthält `provenance.json`, `fusion-calls.jsonl`, `fusion-audit.json`.
Alle Detektordateihashes wurden nach Abschluss gegen den aktuellen Quelltext geprüft.
Live-Quell-/Kalibrierungsinventare vor/nachher gleich, keine Replay-Eingabefehler.
Endumkehr erhält Herkunft/Mehrdeutigkeit/Textur; Kameraauswahl löscht keine Vetos.
PK-16j-Vergleiche gegen R7, Baseline und jede Ablation in `compare-*/compare.json`.
Handvergleich gegen R7 und `automat-szene-f0-df41192` im vollständigen Ergebnisartefakt.
Hand-Entnahmen vollständig: `{'erwartet': 32, 'leer_gemeldet': 32}`;
unzugeordnete Hand-Ereignisse: 1.

Offen: unabhängiges Review/Gesamtprüfung beim Manager; gegebenenfalls oben genannte
Messzieldefizite. Sehnenmaßstab statt lokalem Jacobian, Auswahl-/Modell-/Kalibrierfehler
außerhalb des linearen Fehlerquaders, mehrdeutige Enden und vollständig unbrauchbare
Spitzen bleiben Grenzen. Bei fehlender glaubwürdiger Spitzenmessung bleibt der alte
Positionsvorschlag. Entwicklungsdaten, kein unabhängiger Holdout. Kein Commit/Push/Merge.

## Runde 2 – Referenzschnitt vor Einzelspitze

Ausgangspunkt Manager-WIP `c3f4e016f384d36015aa31a5fdf4509ae3f585e9`.
Die Änderungen dieser Runde bleiben uncommittet. `machine.py`, `observe.py`,
Konfiguration, Originaldaten und Managerdokumente bleiben unverändert.

### Ursachen und allgemeine Korrektur

Runde 1 setzte eine formal saubere Spitze als Anker **vor** die Auswahl der
Achsen. Bei P04-02 stützte die schwache/mehrdeutige S16-Achse durch ihr großes,
zusätzlich extrapoliertes Fehlerbudget den falschen S20-Anker. Das gute Paar
S15+S20 wurde verworfen. Am 07.11. verschoben sowohl andere Achsengewichte als
auch eine gröbere S15-Längsmessung den bereits besseren Dreikameraschnitt.
Ein plausibles Pixelende ist weder ein Beweis für den Einstichpunkt noch ein
Grund, ein geometrisch engeres Achsenpaar zu ersetzen.

Jetzt hat ein bereits konsistenter, strukturell brauchbarer Achsschnitt Vorrang.
Gruppierung/Texturzweifel bleiben Qualitätsvetos, schließen eine brauchbare
Achse aber nicht pauschal aus. Strukturell mehrdeutige oder budgetbegrenzte Achsen
dürfen ein solches Paar nicht verdrängen. Ist die alte Referenz geometrisch
konsistent, aber strukturell unklar und mit allen brauchbaren Spitzen vereinbar,
bleibt ihr Vorschlag erhalten. Andernfalls werden bei fehlender brauchbarer
Referenz konsistente Achsengruppen mit Spitzenstützung verglichen. Das erhält
insbesondere die Silber-Reparatur, deren
altes Paar die strukturell mehrdeutige S20-Achse enthielt. Konsistente präzisere
Drittachsen aktualisieren die Referenz vor dem Spitzenvergleich; eine exakt
denselben Schnitt stützende gröbere Achse trägt ohne Lageänderung bei.

Für Normalenmatrix N und Fehlerbudgets e (Endpunktinterpolation plus vorhandener
Achsenrestfehler) gilt für den bestehenden ungewichteten Schnitt:
`B = (NᵀN)⁻¹Nᵀ`, `C = B diag(e²) Bᵀ`. C ist der geometrisch fortgepflanzte
RSS-Informationsmaßstab, kein statistisches Konfidenzintervall. Kleine Schnittwinkel
vergrößern automatisch die schlecht bestimmte Richtung. Die Pixel→mm-Längsskalierung
der Spitze bleibt wie in Runde 1; keine neue Feld-, Kamera- oder Fallkonstante.

Eine Spitzenmessung in Achsrichtung d wirkt nur, wenn sie **präziser** ist:
`e_spitze² < dᵀ C d`. Sonst ist ihr Gewicht null, unabhängig von Feld und
Drahtabstand. Der Referenzpunkt wird dabei nicht durch andere Achsengewichte
neu zentriert. Bei zugelassenen Spitzen lautet die Aktualisierung
`(C⁻¹ + Σ ddᵀ/e_spitze²) x = C⁻¹ x_ref + Σ d(dᵀ t)/e_spitze²`.
Damit bleiben ein gut bestimmter Schnitt und seine Feldseite bei gröberer
Spitzeninformation unverändert. Die harten Fehlerquader werden über die lineare
Abbildung der alten LS-Achsfehler und der neuen Längsmessungen separat fortgepflanzt.
Auswahl-/Kalibrierfehler werden dadurch nicht statistisch begrenzt.

Konsistenz einer Spitze wird **gegen diese Achsenreferenz** geprüft: je Längs-/
Querrichtung der exakte L1-Fehlerquader `Σ |dᵀ B_i| e_i` plus das entsprechende
Spitzenbudget. Ein grober Widerspruch bekommt Gewicht null und `sicht_widerspruch`;
er führt nicht zur spitzengetriebenen Auswahl eines Ersatzpaares. Für die grobe
Kennzeichnung gilt zusätzlich das unveränderte `outlier_tip_mm`-Parallaxebudget.
Bekannte kleine Parallaxe darf die bisherigen Gründe nicht überdecken.
SICHER-Pfad, dessen Positionen und sämtliche Herkunftsvetos bleiben unverändert.
Numerisch nicht auflösbare Fehlerkovarianzen fallen auf die unsichere alte
Referenz zurück; die Grenze ist die Maschinenpräzision, kein Datensatzparameter.

### TDD und gezielte Diagnose

Auf unverändertem WIP-Code: `tdd-red.txt` **23 fehlgeschlagen, ein bestanden,
60 abgewählt**. Neue synthetische Muster: einzelne falsche Spitze gegen ein
untereinander konsistentes Paar plus schwache dritte Sicht (25/30 mm, 60/90°,
alle drei Kamerapaare); gröbere Spitzenmessung über innere/äußere Triplegrenzen
(zwei/drei Kameras, drei Rotationen). Anschließend alle Fälle grün.
Eine weitere numerische Extremprobe bestand bereits vor dem defensiven
Konditionsschutz (`numerical-before.txt`); sie wird nicht als rot behauptet.
Keine bestehende Assertion und keine xfail-Markierung dieser oder anderer
Testdateien wurde in Runde 2 gelockert. Nach den Legacy-Schemaproben enthielt
die Fusionsdatei zunächst 88 Fälle; die weiteren neun stehen unten.

Ein Zwischenstand kennzeichnete auch bekannte 9–12-mm-Parallaxe als groben
Widerspruch; fünf alte Grund-Assertions wurden rot. Die Messzulassung bleibt
streng, die grobe Kennzeichnung verlangt jetzt zusätzlich das bereits bestehende
20-mm-Ausreißerbudget. Die Alttests wurden dafür nicht geändert.

Vor dem ersten R2-Vorlauf wurden die drei beauftragten gespeicherten
Fusionsaufrufe zur Ursachenprüfung gerechnet; diese Diagnose benötigte keine
zusätzlichen Bild-/Szenenreplays (`case-diagnostic.txt` unter dem R2-Artefaktpfad).
Der spätere negative Vorlauf und seine Korrekturen sind unten gesondert aufgeführt:

- P04-02: axiale S20-Abweichung 27,11 mm; Schnitt-L1-Budget 4,29 mm plus
  Spitzenbudget 6,22 mm. Klarer Widerspruch, keine neue Position; S16 wie R7.
- 07.11. v0004-d1: axiale S15-Schnittunsicherheit RSS 3,72 mm, Spitze 6,00 mm.
  Die Spitze ist gröber und bekommt Gewicht null; exakt T20/R7. Ein Bildbeleg für
  eine physikalisch bessere R1-Verschiebung liegt nicht vor und ist für diese
  modellbasierte Ablehnung nicht erforderlich.
- Silber v0013-d3: brauchbare Referenz S15+S16, S16-Spitze kompatibel; S20 bleibt
  als grob widersprechende Sicht gekennzeichnet. Diagnose weiterhin MISS.

### Historischer Beobachtungstyp

Der historische Review-1-Adapter liefert Beobachtungsobjekte ohne die späteren
Herkunftsfelder. Eine zusätzliche TDD-Probe belegte drei Abstürze (ein/zwei/drei
Kameras). Fehlende Herkunft bedeutet nun Zweifel statt Absturz oder unterstellter
Einzelkomponente; die drei Proben und die historischen Reviews sind grün.
Für aktuelle `CameraObservation`-Objekte mit vorhandenen Feldern ist der
Schemafallback semantisch identisch. Nach der letzten Modellkorrektur wurden
sämtliche unten aufgeführten Dateien einschließlich der langsamen Prüfungen
erneut einzeln ausgeführt. Der HB1-Zugriff
benötigte zusätzlich Sandbox-Leserechte, keine Änderung der Kalibrierung.

### Ergänzung: Referenzwechsel und präzisere Drittachse

Der erste R2-Vorlauf reparierte beide beauftragten R1-Regressionen, erzeugte aber
zwei andere: Silber `v0012-d1` S20→T20 und Hand `H07A-01` D7→S7. Erkennungsläufe
und Vergleiche dieses Stands sind unter `vorlauf-referenzwahl/` erhalten; die
geplante Laufzeitmessung wurde angehalten. Die Endmessung des endgültigen Codes
steht separat unten. Neun zusätzliche feldunabhängige synthetische Proben waren
zunächst rot (`tdd-reference-red.txt`), danach alle bisherigen und neuen Fälle grün.

- Bei Silber wurde eine plausible, aber strukturell unklare Referenz allein
  wegen der Qualitätsauswahl ersetzt. Die einzige saubere Spitze passte zum
  bisherigen Schnitt und war mit 6 mm gröber als dessen 4,76-mm-RSS. Jetzt
  begründet Zweifel allein keinen neuen Ort: Passen alle brauchbaren Spitzen
  zur bisherigen unklaren Referenz, bleibt deren vorläufiger Vorschlag stehen.
  Erst ein Widerspruch rechtfertigt die Wahl einer anderen glaubwürdigen Gruppe.
- Bei H07A-01 blieb eine brauchbare S20-Achse ungenutzt, weil sie den alten
  Paarschnitt nicht numerisch exakt traf. Der flache S15+S16-Schnitt war entlang
  S15 mit etwa 14 mm schlecht bestimmt; die isolierte 6-mm-Spitze bekam deshalb
  zu viel Einfluss. Konsistente, präzisere dritte Querinformation muss zuerst
  eingehen; danach wird die Längspräzision der Spitze neu verglichen.

Für die zusätzliche Normale n gilt `K=Cn/(nᵀCn+e_quer²)` und
`x_ref←x_ref+K nᵀ(p−x_ref)`. Kovarianz und lineare Fehlerabbildung werden in
Joseph-Form fortgepflanzt. Gröbere Achsen dürfen den Schnitt nicht neu zentrieren;
bei exakt bestätigtem Schnitt können sie ohne Lageänderung beitragen.
Der harte Fehlerquader verwendet anschließend diese tatsächliche lineare
Abbildung, nicht die Pseudoinverse eines anderen ungewichteten Schätzers.
Keine Feldgrenze oder Fall-ID steuert diese Entscheidung.

Die neuen Proben prüfen alle Kamerapaare, einen kompatiblen Spitzenpunkt bei
unklarer Referenz und eine präzisere dritte Querachse mit unabhängig berechnetem
Aktualisierungsorakel. Alle bisherigen 88 Fusionsfälle bleiben unverändert;
die Datei enthält nun 97. Danach werden die betroffenen Dateien erneut seriell geprüft.

Die sechs Einzelkameraläufe bleiben verwendbar: Nur drei im Einzelkamerapfad
nicht aufgerufene Funktionen unterscheiden sich im AST; alle übrigen AST-Knoten
und Detektordateien sind gleich. Zusätzlich liefern alle 800 gespeicherten
Einzelkamera-Fusionsaufrufe exakt dieselben vollständigen Ergebnisse.
`reuse-validation.json` dokumentiert dies pro Lauf; alte Provenienz wird nicht
durch neue Codehashes ersetzt. Hauptläufe, Zweikamerapaare und gepaarte Laufzeit
werden auf dem nachgebesserten Code neu berechnet.

### Endmessung Runde 2

Die gemessenen Ziele dieser Runde sind erfüllt; unabhängiges Review ausstehend.

| Datensatz | Baseline | R7 | R1 | R2 richtig/falsch | SICHER / falsch |
|---|---:|---:|---:|---:|---:|
| Schwarz | 3/13 | 14/2 | 14/2 | 14/2 | 0/0 |
| Silber | 49/4 | 50/3 | 51/2 | 51/2 | 3/0 |
| 07.11. | 1/4 | 5/0 | 4/1 | 5/0 | 0/0 |
| Hand85 | 70/15 | 78/7 | 77/8 | 78/7 | 1/0 |

Wahrheit unverändert: Schwarz 16 bestätigte/90, 07.11. fünf bestätigte/34;
74 bzw. 29 nur akzeptierte Darts bleiben unbewertet. Silber 18 explizite und 35
implizite Bestätigungen; Hand alle 85 mit etwa 3 mm Soll-/Sichtunsicherheit,
einschließlich Nichterkennung. Kein Holdout.

**Alle Feldänderungen gegen R7:**

| Datensatz / ID / Dart | Wahrheit | Feld vorher → R2 | Status |
|---|---|---|---|
| Silber / 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-44-seq-63 / v0013-d3 | MISS / bestaetigt_lage_korrigiert | S18 → MISS | repaired |

**Alle Feldänderungen gegen Runde 1:**

| Datensatz / ID / Dart | Wahrheit | Feld vorher → R2 | Status |
|---|---|---|---|
| 07.11. / 2026-11-07T173038-714458Z-698c3c6d485b4e298c0d239e39642917/binding-5-seq-16 / v0004-d1 | T20 / bestaetigt_feld_korrigiert | S20 → T20 | repaired |
| Hand85 / probe-2026-11-06/0019_P04-02 / 0019_P04-02 | S16 / grenznah | MISS → S16 | repaired |

Gegen Baseline einzeln in `feldwechsel-baseline.md`; jede positive Lagefehlerdifferenz
in `positionsverschlechterungen-{r7,r1,baseline}.md`. Alle Koordinaten und Qualitätswechsel
in `results-details.json`. SICHER neu/verloren gegen R7: 0/0.
Keine sichere Ausgabe ohne alten SICHER-Pfad auf identischen Beobachtungen;
deren Positionen bleiben exakt gleich. Verlorene/zusätzliche Erkennungen gegen R7:
0/0.

| ID / Dart | Feld R7 / R1 / R2 | Fehler R7 / R1 / R2 mm | Qualität / Grund R2 |
|---|---|---:|---|
| 2026-11-07T173038-714458Z-698c3c6d485b4e298c0d239e39642917/binding-5-seq-16 / v0004-d1 | T20 / S20 / T20 | 2.862 / 3.966 / 2.862 | UNSICHER/textur_unbekannt |
| 2026-11-07T173038-714458Z-698c3c6d485b4e298c0d239e39642917/binding-22-seq-48 / v0010-d1 | MISS / MISS / MISS | 189.351 / 189.351 / 189.351 | UNSICHER/einzelsicht_zweifel |
| 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-43-seq-58 / v0012-d1 | S20 / S20 / S20 | — / — / — | UNSICHER/mehrdeutig |
| 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-44-seq-63 / v0013-d3 | S18 / MISS / MISS | 88.579 / 4.512 / 5.361 | UNSICHER/sicht_widerspruch |
| probe-2026-11-06/0019_P04-02 / 0019_P04-02 | S16 / MISS / S16 | 1.453 / 25.326 / 1.453 | UNSICHER/sicht_widerspruch |
| haupt-teil1-2026-11-06/0004_H01A-01 / 0004_H01A-01 | MISS / MISS / MISS | 1822.868 / 1822.868 / 1822.868 | UNSICHER/lage_unplausibel |
| haupt-teil1-2026-11-06/0015_HB1-05 / 0015_HB1-05 | S16 / S16 / S16 | 64.361 / 64.361 / 64.361 | UNSICHER/sicht_widerspruch |
| haupt-teil1-2026-11-06/0078_H07A-01 / 0078_H07A-01 | D7 / D7 / D7 | 2.147 / 2.295 / 1.281 | UNSICHER/endpunkt |

Alle weiteren >50-mm-Fehler und Kennzeichnungen stehen einzeln in
`results-details.json:summary.current`; implizit bestätigte Positionen zählen
nicht als Positionswahrheit.

| Kameras | Schwarz | Silber | 07.11. | Hand85 | Entnahmen Hand | unzugeordnet Hand |
|---|---:|---:|---:|---:|---:|---:|
| S15-S16 | 14/2 | 51/2 | 4/1 | 71/14 | 32/32 | 0 |
| S15-S20 | 13/3 | 48/5 | 3/2 | 71/14 | 32/32 | 1 |
| S16-S20 | 13/3 | 50/3 | 3/2 | 76/9 | 32/32 | 1 |
| S15 | 11/5 | 46/7 | 2/3 | 67/18 | 32/32 | 3 |
| S16 | 10/6 | 49/4 | 2/3 | 64/21 | 32/32 | 0 |
| S20 | 13/3 | 46/7 | 2/3 | 61/24 | 32/32 | 3 |

Gruppenauswahl geändert, daher alle drei Zweikamera-Ablationen neu, jeweils Live
und Hand seriell. Die sechs Einzelkameraläufe des Vorlaufs werden wiederverwendet:
unveränderter ausgeführter AST-Pfad und sämtliche gespeicherten Fusionsaufrufe
exakt gleich (`reuse-validation.json`); ursprüngliche Provenienz bleibt erhalten.
Keine schwarzen Ersatzbilder, keine Worker-Ausfallsimulation. Alle
Ablationen höchstens UNSICHER. Vollständiger Handlauf: Entnahmen
`{'erwartet': 32, 'leer_gemeldet': 32}`, unzugeordnete Ereignisse 1.

| Datensatz | n | Referenz / R2 Median ms | Δ Median / P90 / Max ms | >+10 ms |
|---|---:|---:|---:|---:|
| Schwarz | 90 | 90.26/90.41 | 0.30/1.56/4.01 | 0 |
| Silber | 53 | 90.12/90.40 | 0.46/1.51/3.46 | 0 |
| 07.11. | 34 | 93.57/93.86 | 0.50/1.44/2.12 | 0 |
| Hand85 | 85 | 90.20/90.25 | 0.22/1.38/2.99 | 0 |

Gepaarter Vergleich gegen `feature/mvp-auto-x01` `80e7e3e1c2fd82de237e3ebe4940f2b18364e736` (bereits PK-16i-1):
ein warmer plus drei alternierende Läufe auf identischen geladenen Arrays,
`observe_camera`×3 + `_agreeing_tips` + `fuse`; I/O außen. Rohwiederholungen und
Ausnahmen in `timing.json`; kein Worker-/USB-/Gesamtlatenznachweis.

**Gezielte Tests, einzeln und seriell:**

- `test-test_pk16i2_fusion.txt`: 97 passed in 0.29s
- `test-test_detection_fuse.txt`: 92 passed in 2.99s
- `test-test_detection_axis.txt`: 237 passed in 15.12s
- `test-test_detection_axis_safety.txt`: 62 passed in 10.14s
- `test-test_detection_machine.txt`: 89 passed in 122.27s (0:02:02)
- `test-test_detection_safety_sweep.txt`: 94 passed, 1 skipped in 574.17s (0:09:34)
- `test-test_pk16c_entnahme.txt`: 28 passed, 3 xfailed in 118.44s (0:01:58)
- `test-test_pk16i_budget.txt`: 35 passed in 0.43s
- `test-test_pk16i_e40a.txt`: 44 passed in 2.99s
- `test-test_pk16i_nachbarn.txt`: 3 passed in 0.14s
- `test-test_pk16i_review1.txt`: 10 passed in 5.84s
- `test-test_pk16i_review2.txt`: 23 passed in 8.50s
- `test-test_pk16i_review3.txt`: 32 passed in 1.58s
- `test-test_pk16i_review4.txt`: 26 passed in 1.23s
- `test-test_pk16i_segmente.txt`: 16 passed in 0.47s

Summe **888 bestanden**, drei bekannte strikte PK-16c-xfail, ein erwarteter
Skip ohne frischen Kontrollseed, kein XPASS. Keine volle Suite. Frühere
Zwischenprüfungen sind durch Modellkorrekturen begründet; sämtliche hier
aufgeführten Dateien wurden auf dem endgültigen Code erneut einzeln geprüft.
Keine rote Altteständerung zum Grünmachen.

Endartefakte `C:/Users/Darts/Projects/CustomDartSoftware/.local/worktrees/pk16i2/.local/pk16i2-r2/`: `abschluss-{live,hand85}`, `ablation-*`,
`compare-*`, `results-details.json`, `timing.json`, Tests und TDD-Nachweise.
Jeder Lauf enthält Provenienz, Fusionsaufrufe und Audit. Alle Detektordateihashes
nachher unverändert geprüft; Live-Quell-/Kalibrierungsinventare unverändert,
keine Replay-Eingabefehler. Endeumkehr bewahrt sämtliche Herkunfts-/Texturzweifel.
Offen: unabhängiges Review/Managerentscheidung; keine aus diesen Endzahlen abgeleitete Zielabweichung.
Sehnenmaßstab, Modell-/Kalibrierfehler und fehlende glaubwürdige Referenz bleiben
Grenzen. Keine eigene Freigabe, kein Commit/Push/Merge.
