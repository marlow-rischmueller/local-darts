# PK-16i-2 – Spitzen als gewichtete Messung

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
