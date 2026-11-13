# PK-16i-1: Dartfragmente entlang einer gestützten Achse

13.11.2026, Implementierung mit TDD im Worktree `pk16i1`, Branch `feature/pk16i1-maske`.
**Implementierungsbericht, keine unabhängige Freigabe.** Kein Commit, Push, Hardwarezugriff oder
Ändern der Originalbilder/Kalibrierungen. Managerdokumente unverändert.

## Verfahren

Die Differenzschwelle und der quadratische 5-px-Schließkern bleiben unverändert. Die Komponenten
werden vor Länglichkeit, Achsfit und Endpunktwahl gruppiert. Jede ausreichend große längliche
Komponente kann die Suchachse liefern; damit kann ein Barrel den großen, selbst nicht länglichen
Flight erschließen. Die Suche wächst in beide Richtungen entlang dieser Geraden, verwendet nur
vorhandene Maskenstücke und erfindet keine Pixel in langen Lücken.

Quer zur Suchachse gilt ein Band von mindestens `tip_band_px`, einer mittleren Breite des
Startstücks oder einem Viertel der Querbreite des untersuchten Stücks. Bei schmalen länglichen
Stücken müssen zusätzlich beide eigenen Achsenenden zur Suchachse passen; breite Flightflächen
brauchen dagegen keine parallele Eigenachse. Längs dürfen die getrennten Stücke höchstens einen
3-px-Abschnitt überlappen: getrennte parallele Äste werden nicht zur selben Struktur erklärt.
Abstand und Gesamtausdehnung werden in **Bildpixeln** begrenzt. Die größte gestützte Pixelgruppe
gewinnt; ohne gestützte Gruppe bleibt die bisherige größte Fläche und kann weiter scheitern.

Die frühere eigenständige `_close_along_axis`-Suche und
die erst nach dem Länglichkeitstest laufende einseitige `_detached_tip`-Suche entfallen.
`_fit_axis`, `_choose_tip_end`, Gabel-, Reststruktur- und Körperbreitenprüfung bleiben gemeinsam
benutzt. Die Breitenfolge wirkt weiterhin bei Achsfit und Spitzenende, nicht als Farbregel.

Jedes angebundene Stück wird separat mit `_texture_state` geprüft. `kept` verhindert die
Anbindung, `unknown` setzt Texturzweifel. Die lokale `_tip_zone_keeps_board`-Prüfung wirkt auch
auf angebundene Stücke und auf die fertige Spitzenzone; lokale Schattenanteile setzen ebenfalls
Texturzweifel. Diese Zweifel sperren unverändert `SICHER`. Für die zweite Fläche zählen alle
nicht gruppierten Labels gegen die **bisherige größte Komponentenfläche**, nicht gegen eine
vergrößerte Gruppensumme. Gabel und Reststruktur prüfen die ganze Gruppe weiterhin.

## Parameter und Diagnosen

| Parameter | Wert/Einheit | Begründung |
|---|---|---|
| `max_dart_length_mm` (neu) | 180 mm physische Länge | Ein Dart ist rund 150 mm lang; 30 mm Reserve für Form und perspektivisch näheren Flight. |
| `join_gap_fraction` (neu) | 0,4, dimensionslos | Höchstens 40 % der plausiblen ganzen Dartprojektion dürfen zwischen zwei belegten Stücken fehlen. Eine weit entfernte zweite Struktur wird nicht beliebig angebunden. |
| `join_gap_support_ratio` (neu) | 3, dimensionslos | Die freie Lücke darf zugleich höchstens dreimal so lang sein wie das kürzere belegte Stück. Mindestens ein Viertel des lokalen Anschlussintervalls muss damit sichtbare Längsevidenz sein; ein Restfleck darf keinen langen Anschluss rechtfertigen. |
| `min_area_px` (unverändert) | 120 px | Auch eine Startachse muss selbst ausreichend belegt sein. Ein kurzer Restfleck darf einem großen runden Flight keine Achse erfinden. Kleinere Stücke ab 8 px dürfen einer bereits gestützten Achse folgen. |
| `tip_band_px`, `slice_px`, Breitenfaktoren (unverändert) | 6 px / 3 px / bestehende Faktoren | Querbelegung, Längsüberlappung und Unterscheidung von Flight und schmalem Körper. |

Die Umrechnung der physischen Länge verwendet den größten lokalen Bildmaßstab, bestimmt aus
dem kleinsten Singulärwert des Bild→Board-Jacobians am Kandidaten und am Boardzentrum. Dies ist
der Maßstab ohne die Verkürzung durch den flachen Blick. **Nicht** verwendet wird die Länge der
rückprojizierten Dartachse in Board-mm: der Dart steht aus der Boardebene. Die Ebenenkalibrierung
enthält keine volle 3D-Pose; die resultierende Obergrenze ist konservative Geometrie, kein exakt
rekonstruiertes 3D-Längenmaß. Auf den untersuchten Livefällen beträgt sie meist 317–320 px.

`CameraObservation` erhält hinten angefügt `merged_components` (einschließlich Startstück;
normal 1) und `max_join_gap_px` (größte freie Lücke entlang der Suchachse). Bestehende Felder
bleiben erhalten. `area_px` zählt weiterhin die ausgewerteten Strukturpixel, ohne künstliche
lange Brücken. `axis_close=False` schaltet die Gruppierung ab.
Die bisherigen Konfigurationsfelder `tip_band_len_px` und
`tip_piece_inside` bleiben zur Schnittstellenkompatibilität vorhanden, sind aber Legacy der
ersetzten Suche. Keine Anpassung von `diff_threshold` oder bestehenden numerischen Schwellen.

## TDD und negative Experimente

Neue Datei `vision/tests/test_pk16i_segmente.py`: Barrel-/Schaftlücke (jeweils auch gespiegelt),
runder Flight plus Barrel, runder Flight ohne Barrel, Stücke auf beiden Seiten, Schatten,
zwei Darts, nicht kollineare Struktur und zu große Lücke. Dazu zwei ausgewählte Live-Captures
hinter `LOCALDARTS_LIVE501_DATA`. Die erste rote Phase ergab 11 fehlgeschlagene synthetische
Tests, 1 bestandenen und 2 übersprungene; separat schlugen beide Livefälle rot an.
Zwei Fehler im synthetischen Aufbau wurden korrigiert: die gespiegelte Spitze lag zunächst
wegen eines unzentrierten synthetischen Boardkoordinatensystems außerhalb des Plausibilitätsradius;
eine geplante Zweitfläche lag unter dem bestehenden relativen Flächenkriterium. Keine bestehenden
Tests wurden geändert oder abgeschwächt.

Zusätzlicher Gegenfall: Ein 45-px-Fleck darf einem großen runden Flight keine Achse geben.
Er schlug zunächst rot an und besteht mit der Mindestbelegung der Startachse. Dies begrenzt
auch die bisher nicht ausreichend abgesicherte Interpretation kleiner Reststrukturen.

Der erste breite gezielte Testlauf ergab **577 bestanden, 3 erwartete xfail, 1 Fehler**:
`test_dart_is_still_found_under_a_mild_lighting_change` fand einen neun Pixel großen Restfleck
66 px hinter dem vollständigen Dart und verlängerte die Spitze um 71 px. Die reine physische
Gesamtlängengrenze genügte hier nicht. Neuer synthetischer Gegenfall
`test_short_rest_cannot_bridge_a_long_gap_behind_a_complete_dart` zuerst rot (65 px Fehler),
anschließend zusätzliche lokale Belegungsgrenze `join_gap_support_ratio`. Der Grenzwert ist
ein Verhältnis sichtbarer Länge zu leerer Lücke, keine Änderung der Licht-/Differenzschwellen.
Die nachfolgenden finalen Messläufe tragen deshalb den Zusatz `final2`; die Tabellen unten
verwenden diesen korrigierten Stand. Der Fehlerbericht bleibt in `pk16i1-tests-betroffen.txt`.

Rohstände/Messläufe unter `C:\Users\Darts\Projects\CustomDartSoftware\.local\pk16j\`:

- `pk16i1-gruppe-v1` / `pk16i1-vergleich-v1`: 12 `KeyError` durch gekrümmte Startstücke,
  die nicht in ihr eigenes Suchband passten. Ungültiger Zwischenstand, keine Qualitätsfreigabe.
- `pk16i1-gruppe-v2`: Guard und breiteres, an der vorhandenen Dartbreite begründetes Suchband;
  lokale Texturzweifel erhalten. Keine Replayfehler. Zu kurze Startflecken noch möglich.
- `pk16i1-gruppe-v3`, `pk16i1-vergleich-v3`, `pk16i1-hand-v3`, `pk16i1-laufzeit-v3`:
  Mindestbelegung der Startachse; ohne die bisherige kurze gerichtete Formglättung.
  Schwarz 14/16 bestätigte Felder richtig, Silber 51/53, Hand 74/85; ein Silber- und drei
  Hand-Felder verschlechtert.
- `pk16i1-gruppe-v4`, `pk16i1-vergleich-v4`, `pk16i1-hand-v4`: zusätzliche kurze Formglättung
  der ausgewählten Gruppe, ohne weitere Labels aufzunehmen (bisheriger 9-px-Linienkern).
  Die drei Hand-Regressionen bleiben, Silber sinkt auf 50/53. Die Vermutung, die entfernte
  Formglättung sei der entscheidende Grund der Altdartregressionen, bestätigt sich damit nicht.
  Experiment verworfen, kein dritter Maskenmechanismus im finalen Code.

## Texturprüfung an echten Barrels

Nur lesende Untersuchung der fünf im Auftrag benannten Captures, je drei Kameras.
Diagnoseskripte und Komponententabellen im Worktree unter `.local/pk16i1/`:
`diagnose.py`, `diagnose-v1.txt`, `core_texture.py`, `pair_debug.py`; nach dem kleinen
internen `_foreground`-Refactoring nutzt `diagnose_changes.py` die aktuelle Signatur.
`diag*-png`/`schwarz_*-png` sind annotierte Arbeitsbilder, keine veränderten Originale.

Bei den neun sichtbaren abgetrennten Barrelkomponenten in diesen Fällen liefert die
globale Korrelation kein `kept`: sieben `lost`, zwei `unknown`. Beispiele: Schwarz 2 v0005-d1
S15, 186 px, Korrelation 0,754 (`unknown`), S16 452 px, 0,140 (`lost`); Schwarz 2 v0004-d2
S20, 358 px, 0,799 (`unknown`); Schwarz 1 v0011-d3 S15/S16, 562/933 px,
0,101/0,330 (`lost`). Silber v0002-d2 S16 1279 px ist `lost`.
Damit ist in dieser gezielt untersuchten Auswahl **keine fälschliche vollständige
Schattenablehnung eines echten dunklen Barrels nachgewiesen**. Kein Anlass zum Lockern der
Texturschwellen. Die anfangs noch fehlende Anbindung des 186-px-Stücks hatte eine geometrische
Ursache: 12,26 px Querabweichung bei einem nur 11,05 px breiten halben Startband; mit einer
vollen vorhandenen Startbreite wird es gestützt.

Die lokale Teilgruppenprüfung findet auch auf echten Barrels erhaltene Texturanteile:
beispielsweise beim 186-px-Stück, aber auch bei mehreren global `lost` klassifizierten Barrels.
Erosion um einen Pixel beseitigt das nicht durchgehend (94 Kernpixel beim ersten Beispiel).
Ein lokaler Rest allein beweist daher keinen vollständig texturerhaltenden Schatten.
Solche Fälle werden unverändert vorsichtig als `texture_unknown` behandelt; ein global
`kept` klassifiziertes Stück wird weiterhin niemals aufgenommen. Kein Umdeuten von
`unknown` zu sicherem Dart, keine datenabhängige Umstellung der Korrelation.

## Messmethodik

Baseline Live: `baseline-4a7a2fa`, gleicher Adapter, gleiche Quelle, Kalibrierung und Wahrheitsregeln.
Schwarz: 16 explizit bestätigte Darts, 74 unbestätigte; Silber: 18 explizit und 35 implizit
bestätigte; 07.11.: 5 explizit bestätigte und 29 unbestätigte. Die 67 weiteren Captures sind
nicht vergleichbar. Fehlende Wahrheit wird nicht durch Endberichtpositionen ersetzt.
Die alte historische Zahl 19 für Silber S16 `nicht_laenglich` ist im rekonstruierten
Replay **18 plus einmal `lichtaenderung`**. Maßgeblich für Vorher/Nachher ist dieser Replay.

Spitzen-/Achsfehler werden getrennt ausgewiesen: gegen explizite Klickpositionen mit unbekannter
mm-Toleranz sowie ergänzend gegen die endgültigen Berichtpositionen als **Diagnoseproxy**.
Der Proxy schließt unbestätigte bzw. implizite Positionen ein und ist keine Positionswahrheit.
Die historischen Prozentzahlen 39/36/25 % usw. beziehen sich auf diesen weiteren Vergleich,
nicht allein auf die bestätigten Klicks. Hand 85 sind untersuchte Handplatzierungen mit
Soll-/Sichtposition und etwa 3 mm Unsicherheit, kein unabhängiger Holdout.

## Finale Ergebnisse (REPLAY)

Finaler Lauf `pk16i1-final2`, Vergleich `pk16i1-final2-vergleich`, Handlauf
`pk16i1-final2-hand85`. Alle Pfade liegen unter dem oben genannten `.local\pk16j\`.
Live: 244/244 Capture-IDs gleich, keine verlorenen/zusätzlichen Treffer, keine Replayfehler.
Die Eingabeinventare werden vom Replay vor/nachher geprüft. Die Baseline und der neue Lauf
verwenden denselben Quellen- und Kalibrierungspfad und dieselben Wahrheitsregeln.

| Daten/Klasse | n | Feld richtig vorher → nachher | falsch/fehlend vorher → nachher |
|---|---:|---:|---:|
| Schwarz, Feld korrigiert | 14 | 1 → 12 | 13 → 2 |
| Schwarz, nur Lage korrigiert | 2 | 2 → 2 | 0 → 0 |
| Schwarz, unbestätigt | 74 | keine Wertung | keine Wertung |
| Silber, Feld korrigiert | 4 | 0 → 3 | 4 → 1 |
| Silber, nur Lage korrigiert | 14 | 14 → 13 | 0 → 1 |
| Silber, implizit bestätigt | 35 | 35 → 35 | 0 → 0 |
| 07.11., Feld korrigiert | 3 | 0 → 3 | 3 → 0 |
| 07.11., nur Lage korrigiert | 2 | 1 → 2 | 1 → 0 |
| 07.11., unbestätigt | 29 | keine Wertung | keine Wertung |
| Hand, `feld_sicher` | 50 | 40 → 42 | 10 → 8 |
| Hand, `grenznah` | 35 | 30 → 32 | 5 → 3 |

| Datensatz | richtige Felder | repariert / verschlechtert | drei gefundene Achsen | SICHER (falsch) | Fusionslage >50 mm | Lagemedian / Maximum mm |
|---|---|---|---|---|---|---|
| Schwarz | 3/16 → 14/16 | 11 / 0 | 74/90 → 87/90 | 0 (0) → 0 (0) | 1/16 → 0/16 | 12,84 / 146,56 → 5,07 / 24,57 |
| Silber | 49/53 → 51/53 | 3 / 1 | 31/53 → 53/53 | 3 (0) → 3 (0) | 1/18 → 1/18 | 5,11 / 93,93 → 3,76 / 88,55 |
| 07.11. | 1/5 → 5/5 | 4 / 0 | 29/34 → 32/34 | 0 (0) → 0 (0) | 3/5 → 0/5 | 182,36 / 196,79 → 3,50 / 6,57 |
| Hand 85 | 70/85 → 74/85 | 7 / 3 | 68/85 → 80/85 | 1 (0) → 1 (0) | 2/84 → 3/84 | 3,02 / 1822,87 → 2,56 / 202,88 |

Die Lagespalten für Live umfassen ausschließlich explizite Klickpositionen; für Hand alle 84
erkannten Platzierungen mit Soll-/Sichtposition. Ein Handdart bleibt unerkannt. Von den zehn
weiterhin falschen erkannten Hand-Feldern wechseln zwei von einem falschen in ein anderes
falsches Feld. Keine Behauptung, dass die Hand-Positionsfehler millimetergenaue Messungen wären.

### Kameras: zu kurze Spitzen und Querfehler

Je Zelle S15 / S16 / S20. Brüche sind Anzahl >40 mm / gefundene Achsen mit Positionsbezug;
der Nenner steigt durch die zusätzliche Erkennung. Die reine Distanz trennt axial zu kurz und
quer versetzt nicht; ergänzend stehen deshalb die Achsenquerfehler darunter.

| Bezug | Spitzenabstand >40 mm vorher | nachher |
|---|---|---|
| Schwarz, nur bestätigte Klicks | 10/16 / 12/13 / 3/15 | 2/16 / 1/16 / 1/16 |
| Silber, nur bestätigte Klicks | 1/16 / 0/7 / 1/18 | 0/18 / 0/18 / 1/18 |
| 07.11., nur bestätigte Klicks | 2/4 / 2/3 / 3/4 | 0/4 / 1/4 / 0/4 |
| Hand, Soll-/Sichtposition | 20/80 / 24/78 / 19/77 | 3/83 / 8/83 / 10/82 |
| Schwarz, Endberichtproxy (keine Wahrheit) | 36/87 / 35/85 / 23/81 | 7/90 / 4/89 / 4/88 |
| Silber, Endberichtproxy (keine Positionswahrheit) | 2/49 / 0/34 / 1/52 | 1/53 / 0/53 / 1/53 |
| 07.11., Endberichtproxy (keine Wahrheit) | 12/33 / 9/32 / 6/31 | 0/33 / 2/33 / 1/33 |

Bestätigte Schwarz-Spitzen: Median S15/S16/S20 **72,36/85,63/4,46 → 7,07/5,49/3,95 mm**.
Bestätigte Silber-Spitzen: 4,39/4,35/3,25 → 4,58/5,37/3,17 mm; hier kommen elf neue
S16-Sichten und zwei S15-Sichten hinzu, ein unveränderter Nenner wäre irreführend.
Hand: Median 5,75/7,07/4,21 → 4,20/5,19/3,59 mm.

| Bestätigte Achsen | Querfehler Median mm vorher → nachher | Anzahl >5 mm vorher → nachher |
|---|---|---|
| Schwarz | 7,74/4,49/2,23 → 2,29/2,57/2,25 | 11/6/4 → 5/4/3 |
| Silber | 1,81/3,42/1,70 → 1,90/2,12/1,54 | 3/0/3 → 2/0/3 |
| 07.11. | 2,62/1,58/29,62 → 1,57/1,57/2,05 | 1/1/3 → 0/0/0 |

| Datensatz/Grund | S15 vorher → nachher | S16 vorher → nachher | S20 vorher → nachher |
|---|---:|---:|---:|
| Schwarz `nicht_laenglich` | 2 → 0 | 5 → 1 | 7 → 1 |
| Schwarz `mehrdeutig` | 17 → 16 | 12 → 8 | 24 → 34 |
| Silber `nicht_laenglich` | 4 → 0 | 18 → 0 | 1 → 0 |
| Silber `mehrdeutig` | 2 → 2 | 2 → 3 | 4 → 5 |
| 07.11. `nicht_laenglich` | 1 → 1 | 2 → 1 | 3 → 1 |
| 07.11. `mehrdeutig` | 5 → 6 | 5 → 3 | 13 → 12 |
| Hand `nicht_laenglich` | 3 → 0 | 6 → 0 | 6 → 2 |
| Hand `mehrdeutig` | 27 → 28 | 21 → 24 | 21 → 26 |

Weitere erfolglose Sichten: Schwarz S15 `zu_klein` 1→0, S20 `keine_aenderung` 2→1;
Silber S16 `lichtaenderung` 1→0. Hand S15 `keine_aenderung` 1→1, S20 `zu_gross` 1→0,
S16 `lichtaenderung` 0→1. Sonstige Gründe und komplette Einzelbeobachtungen stehen in
`pk16i1-final2/metrics.json`, `darts.jsonl` und `pk16i1-final2-hand85/results.jsonl`.
Mehr gefundene, aber weiterhin mehrdeutige Sichten werden nicht als zusätzliche sichere Achsen ausgegeben.

### Unbestätigte Feldwechsel, einzeln angesehen

- Schwarz 2 `v0003-d2`, `binding-5-seq-18`: T5 → T12, Position
  (−46,25;95,75) → (−49,46;91,89), etwa 5,0 mm. Zuvor nur S16, jetzt drei gefundene
  Sichten, Vorschlag aus S15/S16, `mehrdeutig`. S15 enthält im Bild die getrennten Barrelstücke;
  im vollständigen Automaten wirken auch die veränderten Altdartmasken auf ihre Reinigung.
  Kein Beleg für die richtige Drahtseite, daher keine Fehler-/Reparaturwertung.
- 07.11., Sitzung 17:30, `v0009-d3`, `binding-21-seq-45`: S15 → S10, etwa 1,6 mm.
  S16 bekommt seinen getrennten Körper zurück; der Vorschlag nutzt nun alle drei Kameras
  statt S16/S20. `mehrdeutig` → `drahtnah`, weiterhin `UNSICHER`. Beide Felder liegen an
  derselben Sektorgrenze; ohne bestätigte Wahrheit keine Fehlerwertung.

Keine weiteren unbestätigten Live-Feldwechsel, kein Feldwechsel bei den 35 implizit bestätigten
Silberdarts. Insgesamt 22 Feldwechsel im Vergleich, davon 2 ohne gemeinsame Feldwahrheit.

## Bestätigte Verschlechterungen und Ursachen

**Vier Feldregressionen bleiben. Das Paket erfüllt die Bedingung „keine Verschlechterung
bestätigter Treffer“ nicht und ist deshalb nicht abnahmefähig.** Sämtliche Fälle bleiben
`UNSICHER`; keine Schwellen wurden auf ihre Felder abgestimmt und `fuse.py` wurde nicht geändert.

| Fall | Feld vorher → nachher; Wahrheit | Lageabstand vorher → nachher mm | Erklärung |
|---|---|---|---|
| Silber `v0013-d3`, `binding-44-seq-63` | MISS → S18; MISS | 93,93 → 88,55 | S15 wird durch den angebundenen Barrel wieder gefunden. S15/S16 melden Spitzen um (56,45;181,21) / (50,01;183,20), etwas über der bestehenden 6-mm-Einigung. S20 enthält überlagerte Flights und eine stark falsche Achse. Die unveränderte `supported_pair`-Auswahl nimmt S15/S20; vorher wurde allein die ebenfalls um 94 mm falsche S20-Spitze als MISS vorgeschlagen. Maskengewinn, aber echte Feldregression der Fusion. |
| Hand `0050_HB2-02` | S25 → S16; S25 | 6,40 → 30,57 | Die veränderte Beobachtung des ersten Cluster-Darts beeinflusst die Altdartzuordnung. Das neue S20-Spitzenstück wird als zum wackelnden Altdart gehörig entfernt; S20 endet rund 130 mm zu kurz. Die Fusion wählt S16/S20 statt der besser passenden S15-Spitzenstützung. |
| Hand `0051_HB2-03` | S25 → S5; S25 | 5,20 → 31,41 | Folge desselben Clusterverlaufs: Bei der Altdartreinigung entfällt der große S16-Kandidat (vorher etwa 6634 px, danach 1145 px Rest). S20 wird verlängert, die Fusion wählt nun S16/S20. Der falsche Vorgängertreffer beeinflusst damit den Folgezustand. |
| Hand `0079_H07A-02` | S7 → S19; S7 | 9,88 → 41,55 | S20 bleibt nach Altdartbereinigung als 829-px-Rest `nicht_laenglich` statt einer gefundenen 987-px-Struktur. Dadurch entfällt das bisherige Paar S15/S20; S15/S16 schneiden sich weit innen. |

Für die drei Handfälle wurde der tatsächliche `replay_scene`-/`DetectionMachine`-Pfad mit einem
rein beobachtenden Adapter untersucht, nicht bloß die Bilder einzeln ausgewertet. Protokoll:
`pk16i1-hand-diagnose-v4.txt`, Bilder im Worktree `.local/pk16i1/hand-diag/`. Das verworfene
Formglättungsexperiment zeigt dieselben vier Feldregressionen. Die genaue historische
Komponentenzuordnung lässt sich aus den gespeicherten Ergebniszeilen nur begrenzt rekonstruieren;
die neue Entfernung der genannten Strukturen ist im aktuellen Automaten direkt beobachtet.

Weitere weiterhin falsche Handfelder mit ungünstigerer Lage: Probe `0015_P03-03`, S11→S6 bei
Soll S25, 20,49→21,12 mm; Haupt `0015_HB1-05`, S16→D16 bei Soll D25, 64,36→164,98 mm.
Beide waren vorher bereits falsch; insbesondere letzterer ist eine verbleibende grobe Fehllage.
Haupt `0004_H01A-01` verbessert sich von 1822,87 auf 202,88 mm, bleibt aber falsch (MISS,
Soll D1) und ist die dritte grobe Hand-Fehllage. Die zwei verbleibenden Schwarz-Feldfehler liegen nachher höchstens 7 mm von den Klicks;
eine endgültige Bewertung an Drähten bleibt durch Klick-/Kalibrierunsicherheit begrenzt.

Positionsverschlechterung bei weiterhin richtigem Hand-Feld: Probe `0041_P08-03`, S12 bleibt
S12, der Sollabstand steigt 21,47→53,91 mm. Das Paar S15/S16 und der Grund `uneinig` bleiben;
die veränderten Beobachtungsachsen verschieben den schlecht gestützten Paarschnitt. Dieser
Fall ist die zweite grobe Hand-Fehllage nachher (neben `0015_HB1-05`), keine Feldregression.

Vollständige Einzelauflistung **aller** positiven Positionsdistanzänderungen einschließlich
kleinster Änderungen: `pk16i1-final2/positionsverschlechterungen.json`, mit ID, Wahrheit,
Distanz, Feld, Fusionsgrund und Kamerawahl beider Läufe. Live sind es vier Fälle: Schwarz 2
`v0006-d2` repariert T5→S5, liegt aber 19,28→24,57 mm vom Klick entfernt. Die zusätzliche
Reststücksicherung verwirft kurze Anschlussstücke; der weiterhin unzureichend gestützte
Achsenschnitt verschiebt sich dadurch trotz richtigem Feld. Bei Silber bleiben drei Fälle
mit unverändert richtigem Feld: `v0001-d2` 3,49→3,73 mm, `v0002-d1` 0,85→0,93 mm,
`v0003-d1` 5,00→5,04 mm. Ihre Subpixel-/Paarfitänderung ist gegenüber der unbekannten
Klicktoleranz nicht als gesicherter Positionsfehler unterscheidbar. Bei Hand sind es 34
positive Differenzen; nur die fünf oben einzeln erklärten Fälle nehmen um mehr als 3 mm zu
(`0041_P08-03`, `0015_HB1-05`, `0050_HB2-02`, `0051_HB2-03`, `0079_H07A-02`).
Die übrigen Änderungen liegen innerhalb der angegebenen etwa 3 mm Soll-/Sichtunsicherheit.
Alle zugehörigen Skripte, ursprüngliche und finale Beobachtungsimplementierung sowie
Diagnosetabellen sind zusätzlich als Messbelege in `pk16i1-diagnose` gesichert.

## Automat, Entnahme und Fusion

`machine.py` und `fuse.py` sind unverändert. `_foreground` wird ausschließlich in `observe.py`
verwendet. Der Automat ruft `observe_camera` über `_observe_window` in zwei unterschiedlichen
Pfaden auf: `_changes` für die Zuordnung wackelnder Altdarts und `_observe_remaining` für den
neuen Treffer. Das Cropping übersetzt die erweiterten Beobachtungen mit `dataclasses.replace`
zurück; die neuen Diagnosefelder bleiben dabei erhalten. `_agreeing_tips` sieht dieselben
Felder wie zuvor, bekommt aber vollständige/neue Achsenenden. Diese geänderten Eingaben können
die Endwahl, Paarwahl und nachfolgende Altdartzuordnung ändern, wie die vier Fälle oben belegen.

Leer- und Präsenzkriterien verwenden hingegen `_change_mask`, `_deviating_mask`, `_empty_check`,
`_near_empty`, `_present` und die gespeicherten Silhouetten; sie rufen die neue Gruppierung nicht
auf. Entnahmevorrang, feste Trefferreferenz, Leerschwellen und Phantomschutz sind im Quellcode
unverändert. Die 85 Handplatzierungen liefern weiterhin 32/32 Leerentnahmen und 1 nicht einer
Platzierung zugeordnetes Ereignis, genau wie die Basis. Das ersetzt nicht die gezielten Tests.
Eine pauschale Behauptung unveränderter **Altdartbehandlung** wäre trotz unveränderten Quellcodes
falsch: die oben dokumentierten Replayregressionen stehen ihr entgegen.

## Laufzeit

`observe_camera` wurde vor/nachher auf identischen bereits geladenen Vorher-/Nachher-Arrays und
Kalibrierungen gemessen: ein warmer Durchlauf, dann drei Wiederholungen, Reihenfolge je
Wiederholung/Bildsatz alterniert. Summiert werden die drei Kameras, Bildlesen ist ausgeschlossen.
Live: alle 177 gebuchten Bildsätze in `pk16i1-final2-laufzeit-live/timing.json`.
Hand: alle 85 Bildsätze in `pk16i1-final2-laufzeit-hand85/timing.json` (Frame 0, Szenenkompensation).

| Bildsätze | Median vorher / nachher ms | Median der gepaarten Differenz ms | P90 / Maximum der Differenz ms | Bildsätze mit >10 ms Mehrlaufzeit |
|---|---:|---:|---:|---:|
| Schwarz, 90 | 91,19 / 82,94 | −9,88 | 16,95 / 38,27 | 15 |
| Silber, 53 | 91,84 / 79,82 | −16,84 | 3,53 / 69,22 | 3 |
| 07.11., 34 | 91,50 / 83,62 | −12,34 | 8,67 / 57,46 | 4 |
| Hand, 85 | 86,38 / 76,04 | −12,92 | 10,80 / 267,25 | 10 |

Der Median ist schneller, die Forderung **höchstens 10 ms zusätzlich für jeden einzelnen
Bildsatz** wird damit nicht erfüllt. Teilstückfits und zusätzliche lokale Texturprüfungen
kosten bei fragmentierten/mehrdeutigen Masken Zeit; kurze Masken können dagegen eine wesentlich
kleinere finale Spitzenzone bekommen. Die Rohwiederholungen bleiben zur Trennung von
Rechenaufwand und Rechnerstreuung erhalten. Keine Hardware-/Kameradurchsatzmessung.
Der Replaymedian für `_evaluate` einschließlich Reinigung und Altdartauswertung beträgt
Schwarz 210,51→204,41 ms, Silber 216,21→199,41 ms und 07.11. 217,64→212,55 ms.

## Tests und Übergabe

Gezielte Tests und anschließend genau eine volle Vision-Suite laufen strikt nacheinander,
mit beiden Echtdatenvariablen, der Hauptprojekt-venv und dem Worktree-`PYTHONPATH`.
Keine Änderung/Umbenennung bestehender `xfail(strict=True)`-Tests.
Nach der Restfleckkorrektur: **351 bestanden**, einschließlich aller 16 neuen Tests sowie
`test_detection_camera.py`, `test_detection_axis.py` und `test_detection_axis_safety.py`
mit Echtdaten, 25,43 s. Protokoll `pk16i1-tests-betroffen-korrektur.txt`.
Der vorherige breitere Lauf enthält 577 bestandene, 3 erwartete xfail und den anschließend
behobenen Lichtwechsel-Fehler (803,82 s, `pk16i1-tests-betroffen.txt`). Darin waren alle
Maschinen-, Leer-, Bewegungs- und PK-16c-Dateien grün bzw. erwartete xfail.
Genau eine vollständige Vision-Suite auf dem finalen Code, mit beiden Echtdatenvariablen:
**2541 bestanden, 1 übersprungen, 4 erwartete xfail, 0 fehlgeschlagen, 0 XPASS**,
2229,65 s (**37:09 min**), Exitcode 0. Protokoll `pk16i1-vision-voll.txt`.
Keine bestehenden Tests oder xfail-Markierungen geändert.

Die vier unverändert erwarteten xfail sind einzeln:

- `test_detection_review1.py::test_real_single_throws_are_not_flagged_wholesale_as_ambiguous`
  (PK-16e/E-33, Mehrdeutigkeit im alten Einzelwurf-Replay).
- `test_pk16c_entnahme.py::test_05_small_drift_and_light_preserve_board[0.7-3-True]`.
- `test_pk16c_entnahme.py::test_05_small_drift_and_light_preserve_board[1.0--3-True]`.
- `test_pk16c_entnahme.py::test_05_small_drift_and_light_preserve_board[1.5-3-True]`.

Es gibt **keinen unerwartet bestandenen xfail**, also auch keine umetikettierte Verbesserung.
Der eine Skip ist der optionale frische Kontrollsweep in `test_detection_safety_sweep.py:452`:
`LOCALDARTS_SWEEP_CONTROL_SEED` war nicht gesetzt. Die vorhandenen Sweepfälle liefen;
ein neuer unabhängiger Kontrollseed bleibt Aufgabe der Integration nach PK-16i-2.
Die Maschinen-/Entnahme-/Phantomschutztests bleiben grün bzw. an den bekannten Driftgrenzen
unverändert xfail. Das hebt die vier realen Feldregressionen oben nicht auf.

Grenzen der Gruppierung: Eine gestützte Startachse braucht weiterhin mindestens 120 Pixel;
lauter kleinere Stücke liefern keinen Treffer. Sehr kurze echte Spitzenreste hinter einer
großen Lücke können durch die lokale Belegungsgrenze ausgeschlossen bleiben. Eine schon
zusammenhängende Überlagerung mehrerer Darts wird nicht in einzelne Darts zerlegt. Die
Mehrdeutigkeitsprüfungen müssen deshalb aktiv bleiben, und eine Ebenenkalibrierung allein
beweist keine exakte 3D-Dartlänge. Keiner dieser untersuchten Datensätze ist unabhängiger Holdout.

Offen für PK-16i-2 und Managerentscheidung: Spitzen als Messungen in die Fusion aufnehmen,
die überlagerte falsche S20-Achse nicht allein per dritter Geraden stützen, vollständige
Clusterfolgen statt isolierter Darts erneut prüfen. Die drei Altdartregressionen brauchen
gegebenenfalls ein ausdrücklich abgegrenztes Automatenpaket; sie sind nicht durch eine
Lockerung der `SICHER`-Regeln zu lösen. Den einzelnen verbliebenen groben Fehllagen fehlt
weiterhin eine eigene Plausibilitätskennzeichnung. Laufzeitspitzen begrenzen und dann
erneut messen. Unabhängiges Review durch eine frische andere Session steht aus.

## Runde 2: Laufzeit und Nachbardarts (13.11.2026)

Dieser Nachtrag ergänzt die Messgeschichte der Runde 1. Der Zwischencommit ist
`b9161d7`; die Änderungen dieser Runde bleiben uncommittet und sind nicht freigegeben.
Kein Hardwarezugriff, keine Originaldaten-/Kalibrierungsänderung, kein Holdout.
`machine.py`, `fuse.py` und die Manager-Dokumente bleiben unverändert.

### Aufwand begrenzen, Texturentscheidung erhalten

Alle 32 bisherigen Bildsätze mit mehr als 10 ms zusätzlichem Aufwand wurden einzeln
profiliert. Die vollständigen Komponenten-, Fit- und Funktionszahlen stehen in
`pk16i1-r2-final-live/r1-spitzenprofil.json`. Bei `0004_H01A-01` hatten die drei
Kameras 373/342/348 relevante Stücke und 100/223/172 Achsfits. Andere Spitzen
entstanden schon bei wenigen Stücken durch wiederholte photometrische Gruppen
in `_tip_zone_keeps_board` (z. B. H10A-02 S15: 99 ms in drei Aufrufen im Profil).
Profilzeiten enthalten Instrumentierungsaufwand; sie ersetzen nicht die gepaarte
Laufzeitmessung. Es gab keine exponentielle Teilmengensuche: Aufwand entstand
durch jede Startachse gegen viele Stücke sowie wiederholte Fits und Texturarbeit.
Die lesbare Zuordnung **jedes** der 32 Einzelfälle einschließlich Fit- und
Stückzahlen steht in `pk16i1-r2-final-live/ursachen-spitzen.md`.

Fläche und Bounding-Box-Abstand filtern vor dem Fit; Pixel werden nur aus dem
Komponentenausschnitt gelesen. Fits, Körperstützen und Texturzustände sind je Stück
zwischengespeichert. Nur die endgültig gewählte Gruppe erhält zusätzliche lokale
Spitzentexturprüfungen. Die Schattenprüfung berechnet mögliche vollständige
3×3-Nachbarschaften einmal lokal und überspringt photometrische Intervalle, die
keine solche Fläche enthalten können. Die anschließenden Pixel-, Varianz- und
Korrelationsbedingungen entsprechen exakt Runde 1; 32 unabhängige Oracle-Fälle
prüfen dies für Grau-/Farbbilder, Löcher und Randlagen.

Einziger neuer Parameter: `max_group_pieces=256`, Einheit **Komponenten** nach
Flächen-/Entfernungsfilter. Das ist ein Ressourcenbudget, keine geometrische
Erkennungsschwelle. Bei Überschreitung wird die unveränderte Hauptfläche verwendet,
`grouping_limited=True` gesetzt und die Beobachtung ausdrücklich mehrdeutig sowie
texturunsicher; damit entsteht kein `SICHER`. Ein eigener Test prüft Ergebnis und
maximal einen Achsfit im Rückfall. Die Arbeit der Gruppensuche ist damit begrenzt;
die unvermeidliche Masken-/Komponentenberechnung bleibt von der Bildgröße abhängig.

Die bereits vorhandenen Läufe `pk16i1-r2-perf-live` und `pk16i1-r2-perf-hand85`
isolieren diese Optimierung **vor** den folgenden Geometriekorrekturen. Feld und
Position sind dort gegenüber `pk16i1-final2` für sämtliche Darts exakt gleich.
Sie wurden wiederverwendet. Der abschließende Lauf enthält zusätzlich die
beabsichtigten Geometrieänderungen; jede Positions-/Feldabweichung wird separat
in `r2-details.json` erfasst, nicht als Optimierungsparität ausgegeben.

### Gruppierung an tatsächlich sichtbaren Körperstücken prüfen

Rote synthetische Tests zeigten drei Fehler: Ein größeres benachbartes Barrel
konnte die Achse eines bereits sichtbaren Schafts überstimmen; ein dünner quer
gesehener Flight wurde wegen seiner mittleren Breite als Körperachse behandelt;
Boardplausibilität konnte das breite Flightende zur Spitze machen, obwohl dort
kein Körperstück lag. Die drei Tests in `test_pk16i_nachbarn.py` bestehen nach
der Korrektur. Bestehende Tests und xfail-Markierungen wurden nicht abgeschwächt.

Eine Startfläche darf ihre eigene Achse stützen. Breite Flights müssen die
Suchachse innerhalb ihres belegten Umrisses schneiden, brauchen aber keine
eigene parallele Längsachse. Die gemeinsame Richtung wird anschließend aus den
belegten schmalen Körperabschnitten bestimmt: vorhandene Abschnittsmitten,
Breitenfaktor, Breitenquantil und Schaft-Mindestanteil werden wiederverwendet.
Körperstützen, die dieser gemeinsamen Achse widersprechen, verwerfen die Gruppe.
Die Enden stammen weiterhin aus tatsächlichen Gruppenpixeln; es wird nichts
verlängert. Wenn nur das breite Flightende auf dem Board plausibel wäre, muss
dort auch eine Körperstütze vorhanden sein. Keine Erkennungsschwelle wurde verändert.

### Altdartursache: Korrektur der Vermutung aus Runde 1

Die instrumentierten vollständigen Szenen HB2, H07A, HB1 und P08 protokollieren
`_remember`, `_observe_remaining`, Maskenüberlappungen und `_accept_wobble`.
`_remember` speichert `_change_mask & _deviating_mask`, **nicht** die gruppierte
Beobachtungsmaske. Die gespeicherten Flächen waren vor/Runde 1 identisch. Bei
HB2-02 und H07A-02 gab es keine Wackelbereinigung, die neue Teile entfernte.
Nur HB2-03 verlor in Runde 1 S16-Komponenten mit 6476 und 250 Pixeln, als Folge
der schon falschen HB2-02-Position. Die korrigierte Gruppierung behebt HB2-02
und anschließend HB2-03, ohne Automatenänderung und ohne diese Entfernung.

H07A-02: Der quer sichtbare Flight hatte 829 Pixel, das echte Barrel 786 Pixel.
Seine alte Eigenachse durfte das Barrel nicht abweisen. Die neue Körperachse
verbessert die Lage deutlich, liegt aber weiter im falschen Doppelring. Ein
weiteres Spitzenstück bleibt mit erhaltener Textur ausgeschlossen. Eine Anpassung
von Textur- oder Ringschwellen wäre hier keine begründete Lösung.

P08-03: S16 verband in Runde 1 den Hauptflight (8294 Pixel) mit dem benachbarten
Barrel (293 Pixel) statt dem echten Barrel (256 Pixel). Dessen größere Fläche
gewann, obwohl seine Richtung dem schon sichtbaren Schaft widersprach. Die neue
Körperprüfung beseitigt dies. S20 zeigt zusätzlich überlagerte Flightteile;
deren breites Ende darf keine neue Spitze begründen. Die genaue Restlage wird
unten mit Feld und Abstand ausgewiesen.

HB1-05: Die Eingangsbilder von S20 waren vor/Runde 1 identisch; es gab dort weder
eine zusätzliche Entfernung noch eine Gruppierung. Echte separate Reste mit
236/170 Pixeln behalten nach der bestehenden Prüfung die Boardtextur und werden
nicht angebunden. Die alte kurze morphologische Schließung änderte den Fit der
abgeschnittenen Hauptfläche; die nachfolgende Paarwahl verstärkt diesen Unterschied.
Eine sichere Trennung der schon zusammenhängenden Überlagerung bzw. eine andere
Paarwahl wäre ein größeres Paket. Die Texturprüfung wird dafür nicht gelockert.

### Abschlussmessung Runde 2

Alle Pfade in diesem Abschnitt liegen unter `C:/Users/Darts/Projects/CustomDartSoftware/.local/pk16j/`. Live wurde genau einmal mit `vision/tools/pk16j_replay.py run` aus dem Worktree gerechnet, Hand genau einmal mit den zwei freigegebenen Datensätzen, `--lage szene --modus automat --frame 0`. Keine weiteren Datensätze wurden untersucht. Beide Laufzeitmessungen liefen anschließend einzeln mit einem warmen und drei alternierend angeordneten Messdurchläufen auf bereits geladenen identischen Bildern/Kalibrierungen.

| Datensatz | Baseline richtig/falsch | Runde 1 | Runde 2 | Repariert / verschlechtert gegen Baseline | Drei Achsen vorher / R1 / R2 | SICHER R2 / falsch SICHER |
|---|---:|---:|---:|---:|---:|---:|
| Schwarz | 3/13 | 14/2 | 15/1 | 13 / 1 | 74 / 87 / 89 | 0 / 0 |
| Silber | 49/4 | 51/2 | 50/3 | 2 / 1 | 31 / 53 / 53 | 3 / 0 |
| 07.11. | 1/4 | 5/0 | 5/0 | 4 / 0 | 29 / 32 / 31 | 0 / 0 |
| Hand85 | 70/15 | 74/11 | 79/6 | 10 / 1 | 68 / 80 / 81 | 1 / 0 |

Schwarz zählt 16 explizit bestätigte Darts von 90, 07.11. fünf von 34; übrige Darts sind unbestätigt. Silber zählt alle 53 einschließlich impliziter Bestätigung. Hand zählt alle 85 einschließlich einer Nichterkennung. Die Wahrheitsklassen werden getrennt ausgewiesen:

| Datensatz / Wahrheitsklasse | n | Baseline richtig/falsch | R1 | R2 |
|---|---:|---:|---:|---:|
| Schwarz / akzeptiert_unbestaetigt | 74 | unbewertet | unbewertet | unbewertet |
| Schwarz / bestaetigt_feld_korrigiert | 14 | 1/13 | 12/2 | 14/0 |
| Schwarz / bestaetigt_lage_korrigiert | 2 | 2/0 | 2/0 | 1/1 |
| Silber / bestaetigt_feld_korrigiert | 4 | 0/4 | 3/1 | 2/2 |
| Silber / bestaetigt_lage_korrigiert | 14 | 14/0 | 13/1 | 13/1 |
| Silber / implizit_bestaetigt | 35 | 35/0 | 35/0 | 35/0 |
| 07.11. / akzeptiert_unbestaetigt | 29 | unbewertet | unbewertet | unbewertet |
| 07.11. / bestaetigt_feld_korrigiert | 3 | 0/3 | 3/0 | 3/0 |
| 07.11. / bestaetigt_lage_korrigiert | 2 | 1/1 | 2/0 | 2/0 |
| Hand85 / feld_sicher | 50 | 40/10 | 42/8 | 46/4 |
| Hand85 / grenznah | 35 | 30/5 | 32/3 | 33/2 |

Die unveränderte Automatenlogik meldet **32/32 Hand-Entnahmen**, wie Baseline und Runde 1. `SICHER` bleibt je Datensatz bei 0/3/0/1; kein falsches `SICHER` in den bewertbaren Wahrheitsklassen.

| Bildsätze | Median Baseline / R2 (ms) | Median Differenz (ms) | Maximum Differenz R1 → R2 (ms) | >+10 ms R1 → R2 |
|---|---:|---:|---:|---:|
| Schwarz, 90 | 93.40 / 47.48 | -46.78 | 38.27 → -10.71 | 15 → 0 |
| Silber, 53 | 90.35 / 44.48 | -45.39 | 69.22 → -16.29 | 3 → 0 |
| 07.11., 34 | 93.40 / 49.53 | -43.99 | 57.46 → -20.45 | 4 → 0 |
| Hand85, 85 | 88.15 / 46.66 | -39.86 | 267.25 → 93.08 | 10 → 1 |

Damit bleiben **1/262 Ausnahmen**, Maximum +93,08 ms bei `0004_H01A-01`. Im gezielten Profil nach der einzigen Vollmessung brauchen die drei Gruppensuchen 44/105/73 ms (inklusive Profilaufwand). Auch nach Flächen-/Entfernungsfilter bleiben viele Stücke unter dem 256er-Budget: die Suchachsen prüfen weiterhin viele mögliche Körper/Flights; 65/60 Texturzustände werden in S16/S20 ausgewertet. Das ist eine begrenzte, aber weiterhin quadratische Gruppensuche, keine unbegrenzte Vollbild-/Teilmengenoperation. Eine weitere Absenkung des Budgets nur für diesen Datensatz wurde verworfen; konservativer Rückfall würde Ergebnisse verändern. Das Laufzeitziel für **jeden** Bildsatz ist daher nicht vollständig erfüllt. Profil: `pk16i1-r2-final-live/r2-spitzenprofil.json`.

#### Alle Feldänderungen gegenüber Runde 1

| Datensatz / Dart | Wahrheit | Klasse | Feld A → B | Abstand A → B (mm) | Positionsänderung (mm) | Einordnung |
|---|---|---|---|---:|---:|---|
| Schwarz / v0008-d3 (2026-11-12T232929-341536Z-37b33cfd661342ec9b5ef0004e1113fc) | T4 | bestaetigt_feld_korrigiert | S4 → T4 | 6.82 → 1.01 | 7.27 | repaired |
| Schwarz / v0001-d2 (2026-11-12T235320-931528Z-6ef41a7c062c47b4ae2b11e85ad1d561) | None | akzeptiert_unbestaetigt | T20 → S20 | — → — | 4.20 | unconfirmed |
| Schwarz / v0003-d2 (2026-11-12T235320-931528Z-6ef41a7c062c47b4ae2b11e85ad1d561) | None | akzeptiert_unbestaetigt | T12 → S5 | — → — | 8.72 | unconfirmed |
| Schwarz / v0004-d3 (2026-11-12T235320-931528Z-6ef41a7c062c47b4ae2b11e85ad1d561) | D20 | bestaetigt_feld_korrigiert | S20 → D20 | 4.71 → 4.44 | 1.99 | repaired |
| Schwarz / v0005-d2 (2026-11-12T235320-931528Z-6ef41a7c062c47b4ae2b11e85ad1d561) | S12 | bestaetigt_lage_korrigiert | S12 → S5 | 7.95 → 5.91 | 5.31 | degraded |
| Silber / v0008-d2 (2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d) | T20 | bestaetigt_feld_korrigiert | T20 → S20 | 2.58 → 2.59 | 0.71 | degraded |
| Hand85 / 0015_P03-03 (probe-2026-11-06) | S25 | feld_sicher | S6 → S25 | 21.12 → 17.15 | 17.55 | repaired |
| Hand85 / 0031_P06-03 (probe-2026-11-06) | S3 | grenznah | T17 → S3 | 21.20 → 10.20 | 24.71 | repaired |
| Hand85 / 0041_P08-03 (probe-2026-11-06) | S9 | feld_sicher | S12 → S9 | 53.91 → 1.67 | 52.47 | repaired |
| Hand85 / 0050_HB2-02 (haupt-teil1-2026-11-06) | S25 | feld_sicher | S16 → S25 | 30.57 → 4.52 | 28.36 | repaired |
| Hand85 / 0051_HB2-03 (haupt-teil1-2026-11-06) | S25 | feld_sicher | S5 → S25 | 31.41 → 5.25 | 34.43 | repaired |
| Hand85 / 0079_H07A-02 (haupt-teil1-2026-11-06) | S7 | grenznah | S19 → D7 | 41.55 → 4.65 | 43.01 | changed_wrong |

Die zwei unbestätigten Feldwechsel (beide Schwarz 2: `v0001-d2` und `v0003-d2`) werden nicht als Fehler gewertet: geändert hat sich die gestützte Achsen-/Paarlage, es gibt keine unabhängige bestätigte Feldwahrheit. Die Rohbeobachtungen und Koordinaten bleiben zur Sichtprüfung erhalten.

Beide S15-Nachherbilder wurden einzeln gesichtet: v0001-d2 zeigt zwei getrennte
Schaftprojektionen, v0003-d2 stark überlagerte Schäfte/Flights. Die angebundenen
Stückzahlen bleiben in allen Kameras jeweils unverändert (2/4/1 bzw. 2/2/1).
v0001-d2 verschiebt sich bei unveränderter Dreikamerastützung um 4,20 mm,
v0003-d2 beim unveränderten Paar S15/S16 um 8,72 mm. Daraus lässt sich ohne
Bestätigung weder das alte noch das neue Feld als richtig ableiten.

Es gibt 206 Feld-/Positionsabweichungen gegenüber Runde 1; **jede einzelne** steht in `pk16i1-r2-final-live/abweichungen-r1.md` und maschinenlesbar in `r2-details.json`. Die reine Optimierung hatte null Abweichungen. Gegen die ursprüngliche Baseline gibt es 32 positive Positionsfehlerdifferenzen, ebenfalls einzeln in `lageverschlechterungen-baseline.md`; auch kleinste Änderungen werden nicht verschwiegen. Keine bestätigte Position wird in R2 um mehr als 10 mm schlechter als in Runde 1.

#### Spitzen, Ablehnungen und grobe Fehllagen

Anzahl Spitzen über 40 mm / Anzahl gefundener Spitzen gegen **explizit bestätigte Positionen**, Kamerareihenfolge S15 / S16 / S20. Die Nenner steigen durch neu gefundene Achsen.

| Datensatz | Baseline | Runde 1 | Runde 2 |
|---|---|---|---|
| Schwarz | 10/16 / 12/13 / 3/15 | 2/16 / 1/16 / 1/16 | 1/16 / 1/16 / 1/16 |
| Silber | 1/16 / 0/7 / 1/18 | 0/18 / 0/18 / 1/18 | 0/18 / 0/18 / 1/18 |
| 07.11. | 2/4 / 2/3 / 3/4 | 0/4 / 1/4 / 0/4 | 0/4 / 1/4 / 1/4 |
| Hand85 | 20/80 / 24/78 / 19/77 | 3/83 / 8/83 / 10/82 | 4/83 / 6/83 / 11/83 |

Ergänzend der bisherige, schwächere **Endberichts-Positionsproxy** für alle Darts, auch unbestätigte (Anzahl >40 mm / gefunden; keine unabhängige Wahrheit):

| Datensatz | Baseline | Runde 1 | Runde 2 |
|---|---|---|---|
| Schwarz | 36/87 / 35/85 / 23/81 | 7/90 / 4/89 / 4/88 | 6/90 / 4/90 / 4/89 |
| Silber | 2/49 / 0/34 / 1/52 | 1/53 / 0/53 / 1/53 | 1/53 / 0/53 / 1/53 |
| 07.11. | 12/33 / 9/32 / 6/31 | 0/33 / 2/33 / 1/33 | 1/33 / 3/33 / 3/32 |

Die 07.11.-Übertragbarkeit ist damit **nicht durchgehend besser als Runde 1**: eine dreiachsige Beobachtung weniger und zusätzliche grobe Spitzenabstände gegen den unbestätigten Proxy. Das wird trotz unverändert 5/5 bestätigter Felder nicht als Erfolg verdeckt.

| Datensatz / Kamera | nicht_laenglich Baseline / R1 / R2 | mehrdeutig Baseline / R1 / R2 |
|---|---:|---:|
| Schwarz / S15 | 2 / 0 / 0 | 17 / 16 / 17 |
| Schwarz / S16 | 5 / 1 / 0 | 12 / 8 / 10 |
| Schwarz / S20 | 7 / 1 / 0 | 24 / 34 / 34 |
| Silber / S15 | 4 / 0 / 0 | 2 / 2 / 2 |
| Silber / S16 | 18 / 0 / 0 | 2 / 3 / 2 |
| Silber / S20 | 1 / 0 / 0 | 4 / 5 / 4 |
| 07.11. / S15 | 1 / 1 / 1 | 5 / 6 / 6 |
| 07.11. / S16 | 2 / 1 / 1 | 5 / 3 / 4 |
| 07.11. / S20 | 3 / 1 / 2 | 13 / 12 / 10 |

Silber S16: Die ursprüngliche Diagnose zählte 19 Ausfälle; das eingefrorene Replay weist davon 18 als `nicht_laenglich` und einen als `lichtaenderung` aus. Beide Runden finden alle 53 S16-Achsen. Alle weiteren Gründe, Achsenquerabstände, Median/P90/Maximum der Spitzenabstände und Replaylaufzeiten stehen vollständig in `extended-metrics.json`; Hand nach Kamera in `pk16i1-r2-final-hand85/summary.json`.

Grobe fusionierte Fehllagen >50 mm gegen explizite Positionen: Schwarz 1→0→0, Silber 1→1→1, 07.11. 3→0→0. Hand R2 bleibt bei H01A-01 und HB1-05.

#### Einzelne Abnahmefälle und verbleibende Regressionen

| Fall | Baseline Feld / Positionsfehler mm | Runde 1 | Runde 2 | Befund |
|---|---|---|---|---|
| Hand HB2-02 | S25 / 6,40 | S16 / 30,57 | S25 / 4,52 | Querflight/Barrel stützen gemeinsame Körperachse; repariert |
| Hand HB2-03 | S25 / 5,20 | S5 / 31,41 | S25 / 5,25 | Falsche Besitz-/Wackelkaskade nach HB2-02 entfällt |
| Hand H07A-02 | S7 / 9,88 | S19 / 41,55 | D7 / 4,65 | Lage besser, bestätigtes Feld weiter falsch; keine Ringschwellenkorrektur |
| Schwarz 2 v0006-d2 | T5 / 19,28 | S5 / 24,57 | S5 / 2,50 | Sichtbare Körperstütze verbessert gemeinsame Achse |
| Hand P08-03 | S12 / 21,47 | S12 / 53,91 | S9 / 1,67 | Nachbarbarrel widerspricht sichtbarem Schaft und wird verworfen |
| Hand HB1-05 | S16 / 64,36 | D16 / 164,98 | D16 / 164,98 | Zusammenhängende Überlagerung und ungünstige Paarwahl; ungelöst |
| Schwarz 2 v0005-d2 | S12 / 11,58 | S12 / 7,95 | S5 / 5,91 | Neue bestätigte Feldregression trotz genauerer Position |
| Silber v0008-d2 | S20 / 14,41 | T20 / 2,58 | S20 / 2,59 | Reparatur aus R1 geht verloren, neue Dreikamerastützung statt Paar S15/S16 |
| Silber v0013-d3 | MISS / 93,93 | S18 / 88,55 | S18 / 88,55 | Weiter falsches Paar S15/S20; ausdrücklich PK-16i-2 |

Die neue Schwarz-Regression ist kein angebundener Nachbardart: die Stückzahlen
bleiben S15/S16/S20 bei 3/3/2 und die Fusion verwendet weiter S15/S16. Die neue
Körperachse bringt die S15-Spitze von etwa 6,10 auf 0,83 mm an die Klickposition;
der resultierende Geradenschnitt liegt trotzdem im Nachbarfeld. Das alte Feld
durch eine schlechtere Achse wiederherzustellen wäre eine Datenanpassung.
Silber v0008-d2 wechselt bei praktisch gleichem Positionsfehler auf die andere
Ringseite; ein Schwellen- oder Kalibrierungseingriff wurde ebenfalls verworfen.

Für Silber v0013-d3 lassen sich **nicht alle Kameras als richtig bestätigen**:

| Kamera | Spitze zur bestätigten Position Baseline / R1 / R2 (mm) | Bewertung |
|---|---:|---|
| S15 | nicht gefunden / 9,70 / 9,65 | wiedergewonnene, brauchbare Beobachtung |
| S16 | 3,53 / 3,43 / 3,43 | leicht besser |
| S20 | 93,93 / 93,86 / 93,86 | minimal besser, weiterhin grob falsch |

Die S20-Achse bleibt eine durch die überlagerte Struktur gestützte falsche
Beobachtung; die Fusion darf sie nicht dem guten S16-Paar vorziehen. `fuse.py`
wurde nicht geändert. Die dafür erforderliche Fusionsarbeit ist keine Freigabe
der jetzigen bestätigten Feldregressionen.

#### Nachweis der unveränderten Automatenpfade

`machine.py:745` ruft die Beobachtung in einem kalibrierten Ausschnitt auf,
`:757` für den verbleibenden Dart und `:763` bei wackelnden Komponenten für die
Besitzzuteilung. Diese Pfade profitieren bzw. hängen von den geänderten Achsen ab;
ein Verhaltensgleichheitsversprechen für alle möglichen Szenen wäre falsch.
Die vier gezielt instrumentierten Szenen erklären die gemessenen Änderungen.
`:835` kann die Enden nach kamerübergreifendem Abstand umdrehen; auch dieser Code
bleibt unverändert. Die Leer-/Entnahmeentscheidung verwendet ihre eigenen
`_empty_mask`/`_change_mask`/`_near_empty`-Pfade, nicht die gruppierten Pixel.
Ihre Implementierung und Maskenschwellen sind unverändert. Betroffene Maschinen-
und PK-16c-Tests sowie 32/32 reale Hand-Entnahmen sichern die untersuchten Fälle ab.

Die lokalen Diagnoseeingaben und Instrumentierung liegen im Worktree unter
`.local/pk16i1/r2-inputs/`, `r2-owner-trace.json`, `r2-owner-current.json` und
`r2-live-cases.json`. Das zentrale Ergebnisartefakt enthält zusätzlich alle
32 ursprünglichen Spitzenprofile und die eine verbleibende Ausnahme, sodass
die Laufzeitbefunde auch ohne erneute Rechnung nachvollziehbar sind.

#### Nicht erfolgreiche bzw. bewusst begrenzte Ansätze

- Nur einen neuen Gruppenfit ohne Schaftstütze zu verwenden ließ das größere
  Nachbarbarrel gewinnen (roter Nachbartest). Eine dünne Flightkante allein ist
  ebenfalls keine Körperachse (zwei weitere rote Tests).
- Nur die Eigenachsen parallel zu verlangen verlor den quer sichtbaren Flight
  in HB2/H07A. Entscheidend ist seine Breite **in der gemeinsamen Projektion**.
- Ein uneingeschränkter Körperfit ohne Endprüfung konnte in P08 S20 eine alte
  Flightkante mit einem neuen runden Flight verbinden und das breite Ende zur
  Spitze machen. Der dritte neue Nachbartest belegt den konservativen Ausschluss.
- Das 256er-Budget nur wegen H01A-01 abzusenken wäre keine ergebnisgleiche
  Laufzeitoptimierung. Die verbleibende Ausnahme wird ausgewiesen.
- Dunkle Reste mit erhaltener Boardtextur nur zur Verbesserung von HB1-05
  freizuschalten oder Feld-/Ringschwellen nachzujustieren wurde nicht umgesetzt.

**Stand nach Runde 2: nicht abnahmereif.** Laufzeitspitzen sind auf eine begründete
Ausnahme reduziert, HB2 und P08 sind repariert und Hand erreicht 79/85. Es bleiben
die bestätigte H07A-Feldregression, die neue Schwarz-Feldregression, die verlorene
Silber-Reparatur, HB1-05 sowie die schlechteren Einzelbeobachtungen vom 07.11.
Eine Freigabe darf daraus nicht abgeleitet werden. Für PK-16i-2 bleiben robuste
Paarwahl mit Spitzenevidenz und eine Behandlung der überlagerten S20-Strukturen
offen; eine sichere Zerlegung bereits zusammenhängender Darts wäre ein eigenes
größeres Segmentierungspaket. Unabhängiges Review steht unverändert aus.

### Test- und Artefaktnachweis Runde 2

Betroffene Dateien zuerst, ohne parallele Test-/Messprozesse, mit beiden
Echtdatenvariablen: **520 bestanden, 3 erwartete xfail, 0 XPASS**, 307,41 s.
Protokoll: `pk16i1-r2-tests-betroffen.txt`. Enthalten sind die beiden neuen Dateien,
`test_pk16i_segmente.py`, `test_detection_camera.py`, `test_detection_axis.py`,
`test_detection_axis_safety.py`, `test_detection_machine.py`, `test_pk16c_entnahme.py`
und `test_pk16c_review1.py`. Die neuen Dateien enthalten zusammen 38 Fälle.
Rote Ausgangsprotokolle liegen im Worktree unter
`.local/pk16i1/r2-budget-red.txt` und `r2-nachbarn-red.txt`.

Neue Messpfade (jeweils unter dem zentralen `.local/pk16j/`):

- `pk16i1-r2-final-live/`: vollständiges Replay, manifestierte Quellen, zusätzliche
  Kennzahlen, jede Einzelabweichung und beide Profilstufen.
- `pk16i1-r2-final-hand85/`: Hand 85 einschließlich Entnahmeauswertung.
- `pk16i1-r2-vergleich-baseline/`: offizieller Replayvergleich gegen `baseline-4a7a2fa`.
- `pk16i1-r2-vergleich-r1/`: offizieller Replayvergleich gegen `pk16i1-final2`.
- `pk16i1-r2-laufzeit-live/timing.json` und
  `pk16i1-r2-laufzeit-hand85/timing.json`: alle gepaarten Rohwiederholungen.
- `pk16i1-r2-vision-voll.txt`: genau ein Lauf der gesamten Vision-Suite nach den
  Messungen, `--tb=short -q -p no:cacheprovider`, keine Repository-basetemp.

Die gemessenen SHA-256-Werte von `observe.py`/`config.py` stehen in
`pk16i1-r2-final-live/r2-details.json` und wurden vor Abschluss erneut abgeglichen.
Nach den Abschlussmessungen gab es keine Änderung am Produktionscode.
Der offizielle R1-Vergleich hat 244 gemeinsame Zeilen, keine verlorene oder
zusätzliche Erkennung und keine Vergleichswarnung. Positionsgleichheit behauptet
er nicht; dafür liegen die gesonderten Einzelabweichungen vor.

Die einmalige Gesamtsuite auf genau diesem Produktionscode ist abgeschlossen:
**2579 bestanden, 1 übersprungen, 4 erwartete xfail, 0 fehlgeschlagen, 0 XPASS**,
2213,62 s (**36:53 Minuten**), **Exitcode 0**. Das Protokoll enthält den Exitcode.
Der Skip bleibt der optionale frische Sicherheitssweep ohne
`LOCALDARTS_SWEEP_CONTROL_SEED`; die vorhandenen beiden Sweepstichproben liefen.
Die unverändert erwarteten xfail sind auch in Runde 2 einzeln:

- `test_detection_review1.py::test_real_single_throws_are_not_flagged_wholesale_as_ambiguous`.
- `test_pk16c_entnahme.py::test_05_small_drift_and_light_preserve_board[0.7-3-True]`.
- `test_pk16c_entnahme.py::test_05_small_drift_and_light_preserve_board[1.0--3-True]`.
- `test_pk16c_entnahme.py::test_05_small_drift_and_light_preserve_board[1.5-3-True]`.

Kein unerwartet bestandener xfail und keine geänderte Markierung. Die grünen
Tests und unveränderten Entnahmen ersetzen keine Freigabe der oben einzeln
genannten realen Regressionen. Es wurde nichts committet, gepusht oder gemergt.

## Runde 3: unabhängiges Review 1 (13.11.2026)

Ausgangspunkt ist Managercommit `3605a84`. Der vollständige Reviewbericht liegt
unter `.local/reviews/pk16i1-review-1.md` im Hauptprojekt. Seine drei HOCH-Befunde
wurden zuerst mit den exakten Bildreproduktionen bzw. der originalen HB1-Szene
als rote Tests festgehalten (`.local/pk16i1/r3-review-rot.txt` im Worktree:
vier Fehler). `test_pk16i_review1.py` ergänzt außerdem den Feed-Fall mit zwei
vollständigen Dartformen, kurze Normalisierungslücken, einen kleineren zweiten
Flight unterhalb der Flächenschwelle und das Fitbudget verworfener Gruppen.
Bestehende Tests und xfail-Markierungen bleiben unverändert.

### Befund 1: zweite Objektfolge und unbewiesene Zuordnung

Kollinearität und maximale Länge reichen nicht aus. Der gemeinsame Gruppenfit
wird zusätzlich anhand seiner tatsächlich belegten Querbreiten geprüft. Ein
weiterer breiter Flightbereich hinter einem belegten schmalen Körperabschnitt
verwirft die Gruppe. Die Abschnittsbreite (`slice_px`), das Körperquantil
(`core_quantile`), der vorhandene Breitenfaktor (`shaft_width_factor`) und die
kleinste gestützte Linienlänge (`hough_min_length_px`) bleiben unverändert.
Lücken ohne Pixel sind kein Beleg für einen zweiten Schaft. Die vorhandenen
Breiten-/Körperprüfungen des gewählten Spitzenendes bleiben zusätzlich aktiv.
Eine neue lange Gruppe ohne eindeutige Objektzuordnung erhält Textur-/
Zuordnungszweifel und kann damit keine sichere Qualitätsentscheidung erzeugen.

Auch eine verworfene zweite Breitenfolge bleibt als Zweifel erhalten, wenn
danach die Hauptfläche oder eine andere Gruppe gewählt wird. Sonst könnte eine
kleinere zweite Dartform unterhalb von `second_area_fraction` erneut verschwinden.
Der zusätzliche rote Test mit unterschiedlich großen Flights belegt genau dies.
Unbenutzte Komponenten bleiben weiterhin in der bisherigen Zweitflächenprüfung.

Nur die bereits vor PK-16i-1 vorhandene kurze Spitzenzuordnung darf ihre alte
Qualitätsmöglichkeit behalten: dieselbe Kandidatenmenge im ursprünglichen
40-px-Band, mindestens 80 % der Stückpixel innerhalb des Bandes, keine entfernte
Zweitfläche oberhalb der ursprünglichen Flächenschwelle und keine eigenen
Texturzweifel. Das ist ein Kompatibilitäts-/Qualitätsveto, keine Lockerung der
Fusion. Die neuen langen Zuordnungen bekommen dadurch kein neues `SICHER`.
Die unveränderte positive Gegenprobe
`test_detached_tips_in_all_cameras_give_the_true_position` bleibt erhalten.

Die Review-Reproduktion mit zwei vollständigen Formen bleibt getrennt und
mehrdeutig. Die beiden `DetectionMachine.feed`-Gegenproben (zwei vollständige
Formen bzw. das separate 105-Pixel-Stück) dürfen nie `SICHER` werden. Auch der
kurze 9-px-Achsschluss darf zwei vollständige, unabhängig erkennbare
Flight-/Körperfolgen nicht normalisieren: in diesem Konflikt wird ausdrücklich
ohne Achse als `mehrdeutig`, `ambiguous=True`, `texture_unknown=True` abgelehnt.

### Befund 2: Texturzweifel dürfen nicht verdünnt werden

Der Zustand der Hauptkomponente wird vor jeder Gruppierung festgehalten und
zwischengespeichert. Jeder gewählte Teil, einschließlich `best`, bekommt seine
eigene lokale Spitzenprüfung mit seiner eigenen Endwahl. Zweifel werden mit
ODER verknüpft, auch über die kurze Formnormalisierung hinweg. Die globale
Prüfung der Gruppe und ihrer neuen Spitze kommt hinzu und kann einen früheren
Zweifel nicht löschen. Eingefügte Schließpixel zählen weiterhin nicht als
photometrische Änderungsevidenz. Die photometrischen Grenzwerte und die in
Runde 2 optimierte Schattenentscheidung wurden nicht geändert.

Der exakte Reviewfall (`default_rng(161)`, Schattenzone `[96:105,150:166]`)
meldet weiterhin `texture_unknown=True`; ein zusätzlicher Spy im Test stellt
sicher, dass tatsächlich die eigene Zone der Hauptkomponente geprüft wird.

### Befund 3: Singleton-Geometrie und HB1-05

Die Vermutung aus Runde 2, HB1-05 ausschließlich der Fusion zuzuordnen, war
unzureichend. Auf identischen bereinigten Eingaben ändert schon der fehlende
kurze Achsschluss die S20-Achse. Die ursprüngliche 9-px-Formnormalisierung
(Radius `close_kernel_px-1`) wird wiederverwendet. Sie wird einmal vorbereitet;
die neue lange Suche arbeitet weiterhin auf den ursprünglichen Komponenten,
damit die Glättung keine Flight-/Barrel-Geometrie vorgibt. Ohne neue Gruppe
gelten die normalisierte Hauptmaske und der ursprüngliche Fit. Eine kurze
Spitzenkandidatenmenge wird im selben Gruppenprüfer mit dem ursprünglichen
gemeinsamen Fit geprüft; `_detached_tip` wird nicht als paralleler Mechanismus
zurückgebracht. Die Masken-/Flächenobergrenzen der Baseline gelten ebenfalls.

Der HB1-Regressionstest spielt die Originalszene mit sämtlichen gespeicherten
Burstbildern durch `DetectionMachine` und vergleicht die finale S20-Beobachtung
auf genau denselben bereinigten Arrays mit `9184bc1`. Achsenenden und Spitze
müssen bis auf 1e-6 mm übereinstimmen. Im gezielten vollständigen Szenenablauf
kehrt auch die fusionierte Lage von 164,98 auf 64,36 mm zurück; das ursprünglich
schon falsche Feld S16 bleibt dabei falsch. Das ist keine Behauptung einer
gelösten Fusion für diesen Dart.

Ein vorgelagerter Rohbildaudit untersuchte alle 262 freigegebenen Bildpaare
ohne Fusion. Dabei wurden 452 Singleton-Beobachtungen und 18 anfängliche
Unterschiede gefunden (`.local/pk16i1/r3-singletons-raw.json`). Die gezielte
Ursachenprüfung unterschied fehlende kurze Spitzenkandidaten von abgelehnten
Mehrfachobjekt-Normalisierungen. Rohbildpaare mit noch sichtbaren Altdarts sind
dabei ausdrücklich nicht die vom Automaten bereinigten Eingaben.

Der abschließende Audit erfasst deshalb **jeden tatsächlichen Singleton-Aufruf**
der beiden Abschlussläufe, einschließlich Komponenten-/Altdartbeobachtungen und
finalem `_observe_remaining`. Eingabearrays, vollständige lokale Kalibrierung,
Konfiguration, Aufrufkontext und neue Beobachtung werden gespeichert; erst
anschließend wird `9184bc1` auf diesen identischen Arrays ausgeführt. Die
Quelltextidentität des verwendeten Baseline-Snapshots mit `9184bc1` wurde geprüft.
Gleiche Geometrie (1e-6 mm), explizite Mehrdeutigkeitsablehnung und jede sonstige
Abweichung werden getrennt gezählt. Die gespeicherten Eingaben machen auch
negative Befunde ohne erneuten Datensatzlauf reproduzierbar.

### Herkunft, Laufzeit und negative Zwischenstände

Beide Abschlussordner erhalten `provenance.json` mit tatsächlichem HEAD,
SHA-256 des Detektions-Diffs und SHA-256 jeder Datei `detection/*.py`.
Die Hashes werden am Ende erneut verglichen. Diese Begleitdatei belegt auch
die Handmessung unabhängig von der älteren Git-Metadatenroutine des Auswerters;
das Auswertungsmodul selbst wurde nicht geändert. Der Audit-Adapter ändert
keine Bilder oder Ergebnisse; seine erfasste Speicher-/Hash-I/O wird von den
Replay-Zeiten abgezogen. Der gesonderte Vergleich von `observe_camera` auf
geladenen Bildern läuft vollständig ohne diesen Adapter.

Die Bounding-Box-Prüfung je Startachse wird vektorisiert. Dieselbe Stückmenge
wird unabhängig von ihrer Startachse nur einmal vollständig gefittet und
geprüft. Der rote Fitbudgettest sank von sechs gleichen Gruppenfits auf einen.
Das vorhandene 256er-Komponentenbudget und sein konservativer Rückfall bleiben.
Gezielte H01A-01-Messungen und Profile bleiben im Worktree unter
`.local/pk16i1/r3-h01-*`; die abschließende Vollmessung ist maßgeblich.

Negative Zwischenstände: Die Normalisierung vor der langen Suche veränderte
zwei bisher gefundene Live-Achsen und wurde deshalb von deren Suchmaske getrennt.
Ein pauschales Unsicherheitsveto für alle Gruppen brach den bestehenden positiven
Kurztippentest; ersetzt wurde es durch die ursprüngliche enge Kandidatenmenge,
ohne dessen Test oder Schwellen zu ändern. Die neue kurze Prüfung erreichte
anfangs Einpixelreste vor der Mindestflächenprüfung (13 NaN-Ausnahmen in
Kamera-/Wackeltests); die mathematische Vorbedingung greift jetzt vor dem Fit.
Die Nachprüfung aller Kamera-/Maschinenfälle blieb grün. `machine.py`, `fuse.py`
und Manager-Dokumente wurden nicht geändert; keine Abhängigkeiten ergänzt.

### Abschlusszahlen Runde 3

Die während der unterbrochenen Session erzeugten `pk16i1-r3-final-*`-Ordner sind ein **Zwischenstand vor den letzten Audit-Korrekturen**. Seine 863 gespeicherten Singleton-Eingaben wurden vollständig wiederverwendet: 861 Aufrufergebnisse blieben gleich, zwei mussten explizit abgelehnt werden (`pk16i1-r3-equivalence/`). Die folgenden endgültigen Zahlen stammen ausschließlich aus dem abschließenden vollständigen Lauf auf aktuellem Patch unter `pk16i1-r3-abschluss-*`. Die Herkunft beider Endläufe ist jeweils in `provenance.json` dokumentiert.

| Datensatz | Vorher richtig/falsch | R2 | R3 | Repariert / verschlechtert gegen Baseline | Drei Achsen vorher / R2 / R3 | SICHER vorher / R2 / R3 | Falsch SICHER R3 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Schwarz | 3/13 | 15/1 | 14/2 | 12 / 1 | 74 / 89 / 88 | 0 / 0 / 0 | 0 |
| Silber | 49/4 | 50/3 | 50/3 | 2 / 1 | 31 / 53 / 53 | 3 / 3 / 3 | 0 |
| 07.11. | 1/4 | 5/0 | 5/0 | 4 / 0 | 29 / 31 / 31 | 0 / 0 / 0 | 0 |
| Hand85 | 70/15 | 79/6 | 77/8 | 9 / 2 | 68 / 81 / 78 | 1 / 1 / 1 | 0 |

Nur bewertbare Wahrheit zählt: Schwarz 16 von 90, 07.11. fünf von 34; die übrigen Live-Darts bleiben unbestätigt. Silber enthält 18 explizit und 35 implizit bestätigte Darts. Hand enthält alle 85 einschließlich Nichterkennungen.

| Datensatz / Wahrheitsklasse | n | Vorher | R2 | R3 richtig/falsch |
|---|---:|---:|---:|---:|
| Schwarz / akzeptiert_unbestaetigt | 74 | unbewertet | unbewertet | unbewertet |
| Schwarz / bestaetigt_feld_korrigiert | 14 | 1/13 | 14/0 | 13/1 |
| Schwarz / bestaetigt_lage_korrigiert | 2 | 2/0 | 1/1 | 1/1 |
| Silber / bestaetigt_feld_korrigiert | 4 | 0/4 | 2/2 | 2/2 |
| Silber / bestaetigt_lage_korrigiert | 14 | 14/0 | 13/1 | 13/1 |
| Silber / implizit_bestaetigt | 35 | 35/0 | 35/0 | 35/0 |
| 07.11. / akzeptiert_unbestaetigt | 29 | unbewertet | unbewertet | unbewertet |
| 07.11. / bestaetigt_feld_korrigiert | 3 | 0/3 | 3/0 | 3/0 |
| 07.11. / bestaetigt_lage_korrigiert | 2 | 1/1 | 2/0 | 2/0 |
| Hand85 / feld_sicher | 50 | 40/10 | 46/4 | 44/6 |
| Hand85 / grenznah | 35 | 30/5 | 33/2 | 33/2 |

#### Alle Feldänderungen und verlorenen Reparaturen

| Fall | Wahrheit / Klasse | Feld A → B | Abstand A → B mm | Einordnung |
|---|---|---|---:|---|
| schwarz_1 / v0008-d3 / binding-18-seq-39 | T4 / bestaetigt_feld_korrigiert | T4 → S4 | 1.01 → 14.29 | degraded |
| probe-2026-11-06/0009_P02-02 | D20 / feld_sicher | D20 → S20 | 4.72 → 4.89 | degraded |
| haupt-teil1-2026-11-06/0004_H01A-01 | D1 / feld_sicher | MISS → None | 126.78 → — | changed_wrong |
| haupt-teil1-2026-11-06/0005_H01A-02 | S1 / feld_sicher | S1 → None | 3.94 → — | degraded |
| haupt-teil1-2026-11-06/0015_HB1-05 | D25 / feld_sicher | D16 → S16 | 164.98 → 64.36 | changed_wrong |

Verlorene Reparaturen sind **Schwarz 1 v0008-d3 (T4→S4)** und **Probe 0009_P02-02 (D20→S20)**. Zusätzlich geht der zuvor bereits baseline-richtige Treffer **Haupt 0005_H01A-02 (S1→kein Ereignis)** verloren. Das ist eine neue bestätigte Nichterkennung, keine verlorene Reparatur. H01A-01 liefert nun ebenfalls kein Ereignis statt des schon falschen MISS. In dieser Szene werden S15/S16 der ersten Platzierung ausdrücklich mehrdeutig abgelehnt, S20 meldet `zu_gross`; die Folgeplatzierung bleibt im unveränderten Automaten ohne Treffer. Diese Kaskade wird nicht durch Phantomschutz-/Entnahmelockerung kaschiert.

HB1-05 erreicht **64,360957 mm** und S16 wie die ursprüngliche Baseline, statt R2 164,978783 mm/D16. Das ist erreichtes Baseline-Verhalten; ein wörtliches Ziel ≤64,00 mm wird damit um 0,36 mm verfehlt und nicht durch Rundung als erfüllt ausgegeben. Der Feldfehler bei Soll D25 bleibt für die Positions-/Fusionsarbeit offen.

Bereits bestehende bestätigte Regressionen zur Baseline bleiben Schwarz 2 v0005-d2 (S12→S5), Silber v0013-d3 (MISS→S18) und Hand H07A-02 (S7→D7). Jede positive Positionsfehlerdifferenz zur Baseline steht zusätzlich in `positionsverschlechterungen-baseline.md`, auch unter 1 mm; alle 194 Positions-/Feldänderungen zu R2 stehen in `abweichungen-r2.md` und maschinenlesbar in `r3-details.json`.

Unbestätigte Feldwechsel gegen Baseline werden einzeln ohne Fehlerwertung geführt:

| Fall | Wahrheit / Klasse | Feld A → B | Abstand A → B mm | Einordnung |
|---|---|---|---:|---|
| 2026-11-07T173038-714458Z-698c3c6d485b4e298c0d239e39642917 / v0009-d3 / binding-21-seq-45 | None / akzeptiert_unbestaetigt | S15 → S10 | — → — | unconfirmed |
| schwarz_2 / v0001-d2 / binding-1-seq-3 | None / akzeptiert_unbestaetigt | T20 → S20 | — → — | unconfirmed |
| schwarz_2 / v0003-d2 / binding-5-seq-18 | None / akzeptiert_unbestaetigt | T5 → S5 | — → — | unconfirmed |

#### Vollständiger Singleton-Audit

| Endlauf | Aufrufe / eindeutige Inputs | Gleiche Geometrie (inkl. beidseitiger Ablehnung) | Neue explizite Ablehnung | Sonstige Geometrieabweichung | Verlorene Textur-/Strukturzweifel |
|---|---:|---:|---:|---:|---:|
| pk16i1-r3-abschluss-live | 460 / 460 | 459 | 1 | 0 | 0 / 0 |
| pk16i1-r3-abschluss-hand85 | 403 / 403 | 399 | 4 | 0 | 0 / 0 |

Alle angenommenen Singleton-Achsen und -Spitzen stimmen mit 9184bc1 bis 1e-6 mm überein. Die fünf abweichenden Fälle erhalten ausdrücklich keine neue Achse: Schwarz 1 `binding-4-seq-7/S20`, Hand `0004_H01A-01/S15`, `0004_H01A-01/S16`, `0050_HB2-02/S20`, `0093_H03B-02/S16`. Im letzten Fall wurde ein altes kurzes Spitzenstück wegen Überschreitung der plausiblen Gruppenlänge verworfen; vorher wurde dann fälschlich die Hauptfläche ohne dessen Texturzweifel ausgegeben. Jetzt ist die gesamte Zuordnung ausdrücklich unklar. Der 40-px-Kompatibilitätsfilter darf zudem Kandidaten nicht schon über den Abstand zum Hauptflächenzentrum verlieren; er bleibt durch sein eigenes endliches Band und das Komponentenbudget begrenzt. Zwei zusätzliche rote Skalenvarianten belegen beide Ablehnungswege.

Die pro Stück erhaltenen Zweifel werden nur noch dann durch weitere lokale reine ODER-Prüfungen ergänzt, solange noch kein Zweifel feststeht. Ein bereits gesetztes Flag kann dadurch weder gelöscht noch die Qualität aufgewertet werden. Haupt-/Stück-Texturzustände werden weiterhin separat geprüft und gespeichert; die Review-Schattenreproduktion kontrolliert die Hauptkomponentenprüfung.

#### Laufzeit des finalen Codes

Drei Kameras je Bildsatz, Bildlesen ausgeschlossen; ein warmer plus drei alternierend angeordnete Messdurchläufe, Median je Bildsatz. R2 und R3 werden jeweils gegen die identische ältere Detektorfassung gepaart gemessen.

| Datensatz | Baseline / R3 Median ms | Median Δ ms | >+10 ms R2 → R3 | Max Δ R2 → R3 ms |
|---|---:|---:|---:|---:|
| Schwarz | 91.44 / 89.03 | -0.36 | 0 → 21 | -10.71 → 27.51 |
| Silber | 89.39 / 90.57 | 0.48 | 0 → 18 | -16.29 → 28.79 |
| 07.11. | 92.38 / 94.00 | 1.45 | 0 → 10 | -20.45 → 41.81 |
| Hand85 | 87.01 / 90.78 | 5.64 | 1 → 28 | 93.08 → 33.01 |

**Das Laufzeitziel bleibt verfehlt:** 77/262 Bildsätze über +10 ms, Maximum 41.81 ms. H01A-01 verbessert sich von 85,36→178,44 ms in R2 auf **83,64→101,23 ms** in R3 (+17,59 ms); die Ausnahme ist kleiner, nicht beseitigt. Hauptkomponenten-Texturprüfung und Baseline-Normalisierung kosten gegenüber R2 zusätzliche Arbeit; sie dürfen zur Laufzeitverbesserung nicht erneut entfallen. Vektorisierte Boxfilter, Fitcache und reine ODER-Kurzschlüsse reichen für das gemeinsame Budget noch nicht aus. Sämtliche 77 Ausnahme-IDs und gepaarten Rohmessungen bleiben erhalten; keine Schwelle wurde zur Vermeidung dieser Fälle verändert.

Hand-Entnahmen bleiben **32/32**. Die Nichterkennungen steigen gegenüber R2 von einer auf drei; der Rückgang grober Hand-Lagefehler >50 mm von zwei auf einen ist deshalb teilweise eine Ablehnung von H01A-01 und kein reparierter Treffer. Kein falsches SICHER in den bewertbaren Wahrheitsklassen.

**Keine Abnahmebehauptung:** Die drei konkreten HOCH-Reproduktionen und der vollständige Singleton-Audit sind abgesichert. Laufzeitbudget, H01-Folgenichterkennung und die verbleibenden Feld-/Fusionsfehler sind offen. Die Messdaten sind weiterhin untersuchte Entwicklungsdaten, kein unabhängiger Holdout.

Zusätzlich geht eine **Ortsreparatur** verloren: 07.11. (17:30), `v0010-d1`,
`binding-22-seq-48`, bestätigter MISS. Der Positionsfehler steigt von R2
**6,57 auf 189,35 mm** bei unverändertem Feld MISS. Die uniforme Wiederherstellung
der Baseline-Geometrie ist deshalb keine universelle Genauigkeitsverbesserung.
Diese Verschlechterung betrifft die Beobachtung/Endpunktwahl und ihre nachfolgende
Verwendung; sie wird nicht allein der Fusion zugeschrieben. Unter allen bestätigten
R2→R3-Ortsvergleichen überschreiten nur dieser Fall und Schwarz 1 `v0008-d3`
(1,01→14,29 mm) eine zusätzliche Verschlechterung von 10 mm. Beide stehen auch
mit vollständigen Koordinaten in `r3-details.json`/`abweichungen-r2.md`.

#### Kameraergebnisse Runde 3

Spitzenabstand >40 mm / gefundene Spitzen, Kamerareihenfolge S15 / S16 / S20, nur explizit bestätigte Positionen (nicht alle Feldbestätigungen besitzen eine Position):

| Datensatz | Baseline | R2 | R3 |
|---|---|---|---|
| Schwarz | 10/16 / 12/13 / 3/15 | 1/16 / 1/16 / 1/16 | 1/16 / 1/16 / 1/16 |
| Silber | 1/16 / 0/7 / 1/18 | 0/18 / 0/18 / 1/18 | 0/18 / 0/18 / 1/18 |
| 07.11. | 2/4 / 2/3 / 3/4 | 0/4 / 1/4 / 1/4 | 0/4 / 1/4 / 2/4 |

Silber S16 bleibt bei **53/53 gefundenen Achsen und null `nicht_laenglich`**. Alle anderen Ablehnungs-/Mehrdeutigkeitsgründe je Kamera, Spitzenmediane/P90/Maxima und Achsenquerfehler stehen in `pk16i1-r3-abschluss-live/extended-metrics.json`. Gleiche >40-mm-Anzahlen schließen Lageverschlechterungen innerhalb dieser Klasse nicht aus: Schwarz S15 hat in R3 ein Maximum von 120,58 mm statt R2 48,90 mm, 07.11. S20 189,35 statt 111,34 mm.

Grobe fusionierte Fehllagen >50 mm gegen explizite Positionen: Schwarz **0→0**, Silber **1→1**, 07.11. **0→1**, Hand **2→1** (R2→R3). Bei Hand entfällt H01A-01 durch Nichterkennung, nicht durch eine genauere Position.

Silber `v0013-d3` bleibt ausdrücklich offen. Spitzenabstand Baseline / R2 / R3:
S15 nicht gefunden / **9,65 / 9,65 mm**, S16 **3,53 / 3,43 / 3,53 mm**,
S20 **93,93 / 93,85 / 93,93 mm**. Die Singleton-Kompatibilität stellt bei S16/S20
die Baseline wieder her; S20 bleibt mehrdeutig und grob falsch. Nur S15 wird
gegenüber der Baseline wiedergewonnen. Die falsche Paarwahl darf deshalb nicht
mit drei richtigen Kamerabeobachtungen begründet werden; die Fusionsarbeit bleibt
PK-16i-2, die überlagerte S20-Struktur zugleich ein Beobachtungsproblem.

#### Abschließende Tests Runde 3: Gesamtlauf unvollständig

Auf dem finalen Produktionscode: **301 bestanden in 21,79 s** bei den gezielten
betroffenen Dateien (`pk16i1-r3-resume-tests-gezielt.txt`). Die zehn neuen
Review-Regressionstestfälle sind darin enthalten. Vor den letzten Audit-Korrekturen
waren zusätzlich 527 Tests und drei bekannte xfail in zwei seriellen Teilblöcken
dokumentiert; dieser frühere Nachweis ersetzt den finalen Gesamtlauf nicht.

**Der einzige abschließende Gesamtlauf wurde extern wegen kritisch wenig
Arbeitsspeicher beendet und ist ausdrücklich unvollständig.** Laut Nutzer beendete
Claude Code den Hintergrundbefehl gegen 13:32 Uhr am 13.11.2026. Start war
12:53:15; das Protokoll endet nach dem 97-%-Band mit zwei Punkten, ohne
pytest-Abschlussblock oder Gesamt-Exitcode. Aus den Fortschrittszeichen ergeben
sich **2.530 bestandene Call-Ergebnisse, vier xfail und ein Skip**: 2.535
berichtete Fälle, keine gemeldeten Fehler und kein XPASS bis zum Abbruch.
Die neue Nutzervorgabe untersagt einen Neustart; danach wurden keine Tests
oder Messungen mehr gestartet.

Rekonstruktion ohne neue Sammlung oder Python-Import der Tests: Die Standard-
Dateireihenfolge, Quellparametrisierungen und die vorhandenen Tempordner unter
`C:/Users/Darts/AppData/Local/Temp/pytest-of-Darts/pytest-729/` verorten den
Abbruch im begonnenen
`test_reference_recapture.py::test_removed_board_recapture_rebuilds_machine_and_emits_leer`.
Neuester Tempordner: `test_removed_board_recapture_r0`, 13:32:36, davor
`test_rebinding_aborts_recaptur0`, 13:32:35. Das `-q`-Protokoll enthält keine
Node-IDs; die Zuordnung ist daher rekonstruiert und kein namentliches Testprotokoll.

| Ohne abschließendes Ergebnis | Fälle | Rekonstruierter Stand |
|---|---:|---|
| `test_reference_recapture.py` ab obigem Fall | 11 | ein Fall unterbrochen, zehn folgende nicht mehr erreicht |
| `test_roundtrip.py` | 10 | nicht mehr erreicht |
| `test_sync.py` | 6 | nicht mehr erreicht |
| `test_synthetic.py` | 15 | nicht mehr erreicht |
| `test_verify.py` | 17 | nicht mehr erreicht |
| Gesamt | **59** | **ein unterbrochener und 58 folgende Fälle** |

Die Fallzahlen passen zu 2.594 Fällen insgesamt. Alle früher einsortierten
Python-Testdateien sind nach dieser Rekonstruktion abgeschlossen, insbesondere
die neuen PK-16i-Reviewtests, Budget-, Nachbar-, Segmenttests, PK-16c-Entnahme-/
Maschinentests und PK-16j. Die vier xfail entsprechen der bekannten
PK-16e-Gesamtmehrdeutigkeit und den drei PK-16c-Lagesprungvarianten; keine
Markierung wurde verändert. **Keine Aussage über das Ergebnis des nicht
abgeschlossenen Rests und keine Behauptung einer grünen Gesamtsuite.**

Endgültige Messartefakte unter
`C:/Users/Darts/Projects/CustomDartSoftware/.local/pk16j/`:

- `pk16i1-r3-abschluss-live/` und `pk16i1-r3-abschluss-hand85/`
- `pk16i1-r3-abschluss-vergleich-baseline/` und `pk16i1-r3-abschluss-vergleich-r2/`
- `pk16i1-r3-abschluss-laufzeit-live/timing.json` und `pk16i1-r3-abschluss-laufzeit-hand85/timing.json`
- `pk16i1-r3-abschluss-vision-voll.txt` (**abgebrochen**, unverändert erhalten)

Beide Ergebnisordner enthalten `provenance.json`: HEAD
`3605a847b96d78cc40c512b50725ca48de6eed30`, Detektor-Diff-SHA256
`ba4d83c36f7ea6f85ae503e10f7598f1c5b8fc59f7cc22e3ac0fc6bb161878c4`
und SHA256 jeder `detection/*.py`. Der Produktionscode ist seit den Messungen
unverändert; anschließend wurden nur Ergebnisdokumentation und Bericht ergänzt.
Externer Abschlussbericht: `.local/reviews/pk16i1-impl-3.md`.

### Runde 4 – unabhängiges Review 2

Ausgangspunkt `5ec35c46ef5cb754ffc9fee0f77d5c5856e6646f`. Der kleine zweite
Flight (119 Pixel neben 1.906 Pixeln) unterschritt die gemeinsame Breitenreferenz;
das kurze Kompatibilitätsband hob anschließend den Zuordnungszweifel auf. Jetzt
prüft ein zusätzliches Veto jede ansonsten zweifelsfreie ausgewählte Gruppe auf
mehrere **einzeln** vollständige Dartformen. `_complete_dart_piece` erhält dabei
den vorhandenen Achsfit; die Prüfung endet bei der zweiten Form. Eine kleinere
Fläche als `min_area_px` schützt eine tatsächlich erkannte zweite Dartform nicht
vor diesem Veto: Für Fragmente gilt die vorhandene `tip_piece_min_px`-Grenze.
Eine gemeinsame Breitenreferenz oder das Kompatibilitätsband kann das Veto nicht
mehr löschen. Bereits zweifelhafte Gruppen bleiben zweifelhaft, auch wenn die
zusätzliche reine Qualitätsprüfung übersprungen wird. Keine neue Zahl/Schwelle.

Bei widersprüchlicher kurzer Normalisierung bleibt die vorhandene
Baseline-Geometrie als Beobachtung mit **`ambiguous=True` und
`texture_unknown=True`** erhalten. Damit muss der unveränderte Automat die
Änderung nicht mangels zweier Achsen als Abdeckung einordnen und den Folgedart
verschlucken. Im gezielten Original-H01A-Burstreplay wird H01A-02 wieder S1/
UNSICHER; die entsprechenden Singleton-Achsen/-Spitzen stimmen bis 1e-6 mm mit
9184bc1 überein. `machine.py` und `fuse.py` bleiben unverändert.

Roter Nachweis auf unveränderter Produktion `5ec35c4`:
`.local/pk16i1/r4-review-rot.txt`, **23 fehlgeschlagen**. Neue Testdatei
`test_pk16i_review2.py`: Originalreproduktion Schwarz/Silber, zehn geometrische
Varianten je Farbe (Flight-Halbbreiten 4/5/6/8 px, verschiedene Abstände,
Winkel ±6° und verdeckte Spitzenanteile) mit beobachtungs- und maschinenseitigem
Qualitätsschutz; zusätzlich beide originalen `feed`-Reproduktionen und die
H01A-Originalszene. Die einzelne Testdatei besteht nach der Korrektur mit
**23 bestanden**. Die Konstruktionen verlangen ausdrücklich, dass beide Formen
bereits einzeln als vollständiger Dart erkannt werden; dies ist kein Beweis für
beliebig verdeckte, unterhalb dieser Formerkennung liegende Objekte.

Ein alter Test wird an den ausdrücklich geänderten Vertrag angepasst:
`test_short_normalization_cannot_hide_two_complete_darts_either` verlangt nun
eine gefundene mehrdeutige/texturunsichere Beobachtung statt `found=False` und
prüft zusätzlich die exakte Baseline-Geometrie. Der Qualitätsschutz wird nicht
gelockert; kein xfail wird geändert. Keine volle Testsuite in Runde 4, die
Gesamtprüfung übernimmt nach Nutzervorgabe der Manager. Abschließende Messungen
und Testergebnisse werden unten ergänzt.

#### Endmessung Runde 4

| Datensatz | Baseline richtig/falsch | R2 | R3 | R4 | SICHER R2/R3/R4 | falsche SICHER R4 |
|---|---:|---:|---:|---:|---:|---:|
| Schwarz | 3/13 | 15/1 | 14/2 | 14/2 | 0 / 0 / 0 | 0 |
| Silber | 49/4 | 50/3 | 50/3 | 50/3 | 3 / 3 / 3 | 0 |
| 07.11. | 1/4 | 5/0 | 5/0 | 5/0 | 0 / 0 / 0 | 0 |
| Hand85 | 70/15 | 79/6 | 77/8 | 78/7 | 1 / 1 / 1 | 0 |

Schwarz 16 bestätigte/90, Silber 53 einschließlich impliziter Bestätigung, 07.11. fünf bestätigte/34, Hand alle 85 einschließlich Nichterkennungen. Unbestätigte Feldwechsel werden einzeln ohne Fehlerwertung geführt. Wahrheitsklassen, Qualitätswechsel, alle Positions-/Feldänderungen und Ausnahmen: `r4-details.json`.

Feldänderungen R3 → R4:

| ID / Dart | Wahrheit | Feld alt → R4 | Lagefehler alt → R4 mm | Status |
|---|---|---|---:|---|
| haupt-teil1-2026-11-06/0004_H01A-01 /  | D1 | None → MISS | — → 1822.868 | changed_wrong |
| haupt-teil1-2026-11-06/0005_H01A-02 /  | S1 | None → S1 | — → 3.938 | repaired |

Feldänderungen R2 → R4 (einschließlich verbliebener verlorener Reparaturen):

| ID / Dart | Wahrheit | Feld alt → R4 | Lagefehler alt → R4 mm | Status |
|---|---|---|---:|---|
| 2026-11-12T232929-341536Z-37b33cfd661342ec9b5ef0004e1113fc/binding-18-seq-39 / v0008-d3 | T4 | T4 → S4 | 1.008 → 14.289 | degraded |
| probe-2026-11-06/0009_P02-02 /  | D20 | D20 → S20 | 4.720 → 4.893 | degraded |
| haupt-teil1-2026-11-06/0015_HB1-05 /  | D25 | D16 → S16 | 164.979 → 64.361 | changed_wrong |

Jede weitere positive Lagefehlerdifferenz, auch unter 1 mm, steht in `positionsverschlechterungen-before.md`, `-r2.md`, `-r3.md`. Alle Koordinaten und Verschiebungen bleiben in `r4-details.json` erhalten. Diese Daten sind bereits untersuchte Entwicklungsdaten, kein unabhängiger Holdout.

| Datensatz | >+10 ms R2/R3/R4 | Max. Δ ms R2/R3/R4 | Baseline/R4 Median ms aktuell |
|---|---:|---:|---:|
| Schwarz | 0/21/23 | -10.71/27.51/26.95 | 90.57/88.90 |
| Silber | 0/18/19 | -16.29/28.79/29.20 | 88.39/90.22 |
| 07.11. | 0/10/8 | -20.45/41.81/45.14 | 96.02/94.42 |
| Hand85 | 1/28/28 | 93.08/33.01/35.26 | 86.99/90.97 |

Insgesamt **78/262** über +10 ms, Maximum **+45.14 ms**. Ein warmer plus drei alternierende gepaarte Durchläufe je Version auf identischen geladenen Arrays, drei Kameras, Bildlesen ausgeschlossen. Vergleiche R2/R3 sind vorhandene frühere Messungen, keine gleichzeitig neu vermessenen Versionen.

H01A-01 r2: 85.36→178.44 ms (Δ 93.08). H01A-01 r3: 83.64→101.23 ms (Δ 17.59). H01A-01 r4: 84.28→92.64 ms (Δ 8.36).

Singleton-Äquivalenz gegen 9184bc1, wiederverwendetes Auditwerkzeug auf tatsächlich während der Endläufe gespeicherten bereinigten Inputs inklusive lokaler Kalibrierungen:

- live: `{"calls": 460, "unique_inputs": 460, "classes": {"same_geometry": 459, "explicit_ambiguity_rejection": 1}, "lost_texture": 0, "lost_structure": 0}`
- hand85: `{"calls": 414, "unique_inputs": 414, "classes": {"same_geometry": 413, "explicit_ambiguity_rejection": 1}, "lost_texture": 0, "lost_structure": 0}`

Alle einzelnen Abweichungen stehen zusätzlich in `singleton-audit.json` und `r4-details.json`; Textur-/Strukturzweifel werden gesondert auf Verlust geprüft.

Entnahmen: `{"erwartet": 32, "leer_gemeldet": 32}`; Ereignisse ohne Handplatzierung: 1.

Gezielte Tests, **jede Datei einzeln und nacheinander**, beide Echtdatenvariablen gesetzt; Logs Worktree `.local/pk16i1/r4-test-*.txt`:

- `r4-test-test_detection_camera.txt`: 36 passed in 7.60s
- `r4-test-test_detection_machine.txt`: 89 passed in 123.34s (0:02:03)
- `r4-test-test_pk16c_entnahme.txt`: 28 passed, 3 xfailed in 118.46s (0:01:58)
- `r4-test-test_pk16c_live_replay.txt`: 2 passed in 7.97s
- `r4-test-test_pk16c_review1.txt`: 14 passed in 46.65s
- `r4-test-test_pk16i_budget.txt`: 35 passed in 0.43s
- `r4-test-test_pk16i_nachbarn.txt`: 3 passed in 0.14s
- `r4-test-test_pk16i_review1.txt`: 10 passed in 5.88s
- `r4-test-test_pk16i_review2.txt`: 23 passed in 8.22s
- `r4-test-test_pk16i_segmente.txt`: 16 passed in 0.46s

Summe **256 bestanden**, drei bekannte strikte PK-16c-xfail, kein XPASS; keine xfail-Markierung verändert. **Keine volle Suite in Runde 4**; Gesamtprüfung nach Nutzervorgabe durch den Manager. Der R3-Gesamtlauf bleibt ausdrücklich unvollständig und wird nicht als erfolgreicher Nachweis übernommen.

Kopien aller Endtestprotokolle und des roten Nachweises liegen zusätzlich unter `.local/pk16j/pk16i1-r4-abschluss-tests/`.

Alle einmaligen Endmessungen unter `C:/Users/Darts/Projects/CustomDartSoftware/.local/pk16j/`:

- `pk16i1-r4-abschluss-live/`
- `pk16i1-r4-abschluss-hand85/`
- `pk16i1-r4-abschluss-laufzeit-live/timing.json`
- `pk16i1-r4-abschluss-laufzeit-hand85/timing.json`
- `pk16i1-r4-abschluss-vergleich-baseline/`
- `pk16i1-r4-abschluss-vergleich-r2/`
- `pk16i1-r4-abschluss-vergleich-r3/`

Live und Hand besitzen jeweils `provenance.json` mit tatsächlichem HEAD, Detektor-Diff-Hash und SHA256 jeder `detection/*.py`; nach den Messungen erneut unverändert geprüft. Vergleichsbasis: `baseline-4a7a2fa`, Hand `../pk16b/results/automat-szene-f0-df41192`, `pk16i1-r2-final-{live,hand85}`, `pk16i1-r3-abschluss-{live,hand85}`.

Grenzen/offen: unabhängige Abnahme; heuristische Erkennung vollständiger Dartformen (kein Nachweis für beliebig verdeckte, nicht mehr als solche erkennbare Formen); verbleibende Feld-/Positionsfehler und Laufzeitbudget gemäß Zahlen. Silber v0013-d3 bleibt falsche Paar-/Endpunktwahl mit grob falscher S20-Beobachtung; PK-16i-2. HB1-05 bleibt beim in R3 nachgewiesenen Baseline-Verhalten 64,360957 mm, S16 statt Soll D25; das wörtliche ≤64,00-mm-Ziel ist nicht erfüllt. Keine Freigabe durch diese Session.


#### Einzelbefunde nach der Endmessung Runde 4

Gegenüber Runde 3 **kein verlorenes richtiges Feld**, ein zurückgewonnenes Feld:
H01A-02 S1/UNSICHER, Positionsfehler 3,938 mm. Die zweite Änderung ist die
wieder ausgegebene falsche H01A-01-Platzierung: **MISS/UNSICHER/uneinig** bei
Soll D1, Position `(21,977; -1664,757)` mm, Fehler **1822,868 mm**; R2 hatte
bereits einen falschen MISS, aber nur 126,782 mm Fehler, R3 kein Ereignis.
S15 und S16 bleiben beide mehrdeutig und texturunsicher; ihre verlängerten
Baseline-Achsen schneiden sich weit außerhalb des Boards. S20 bleibt
`zu_gross` (65.632 Pixel). Dieser grobe Schnittfehler wird weder als reparierte
Position noch als sicheres Ergebnis gewertet. Die unveränderte Fusion liefert
hier eine unbrauchbare unsichere Position; die Positionswahl bleibt offen.

Einziger zusätzlicher positiver Positionsfehler unter den beidseitig vorhandenen
bestätigten R3/R4-Ergebnissen: **HB2-02 S25 bleibt S25, 4,321→6,397 mm**
(+2,076 mm). Die zuvor abgelehnte S20-Beobachtung lebt nun ebenfalls als
mehrdeutige/texturunsichere Baseline-Beobachtung weiter und beeinflusst die
Fusion. Alle übrigen positiven Differenzen zu Baseline/R2 stehen einzeln in
den Positionsverschlechterungsdateien. Insbesondere bleibt der schon in R3
verlorene Ortsgewinn 07.11. v0010-d1 (6,574→189,351 mm gegenüber R2) offen.
Die verlorenen Feldreparaturen gegenüber R2 bleiben Schwarz v0008-d3 T4→S4
(akzeptiertes Ein-Dart-Veto) und Probe P02-02 D20→S20 (Singleton-Baseline).

Der offizielle Live-Vergleich R3/R4 meldet für alle 244 gemeinsamen Captures
**keine verlorene/zusätzliche Erkennung und keinen Feldwechsel**, auch nicht
bei unbestätigten Darts. SICHER bleibt 0/3/0/1 für Schwarz/Silber/07.11./Hand,
kein falsches SICHER in bewertbaren Klassen. Drei Achsen und Kameradiagnostik
stehen in `r4-details.json`/`extended-metrics.json`.

Das nachrangige Laufzeitziel ist **nicht erreicht**: 78/262 über +10 ms,
Maximum +45,14 ms gegenüber R3 77/262/+41,81 ms. H01A-01 liegt in diesem
gepaarten Lauf mit +8,36 ms im Ziel; dies beseitigt die übrigen Ausnahmen nicht.
Keine Aussage einer allgemeinen Beschleunigung aus zeitversetzten Messungen.

Provenienz der Endläufe: tatsächlicher HEAD `5ec35c46ef5cb754ffc9fee0f77d5c5856e6646f`,
Detektor-Diff-SHA256 `33bdd7153f8d23cdbdeaa4cb9a8a6ff86da3da056931bb131198f931dea22baf`.
Die gespeicherten SHA256 aller Detektordateien wurden nach den Messungen erneut
gegen den unveränderten Produktionscode geprüft. Keine weitere Messung oder
Gesamtsuite gestartet. Abschlussbericht `.local/reviews/pk16i1-impl-4.md`.

### Runde 5 – E-40: bedingungsloser Zuordnungszweifel

Ausgangspunkt `198c118e7867d16ef7424e3850affc3cbfc897a4`, Review 3 vollständig
gelesen. Die verbindliche Managerentscheidung E-40 wurde im Hauptbaum
`docs/DECISIONS.md` gelesen (der Worktree enthält diese neue Tabellenzeile noch
nicht); der ausdrückliche Nutzerauftrag hat ohnehin Vorrang. Manager-Dokumente
bleiben unverändert.

Die Ausnahme für Gruppen im kurzen Kompatibilitätsband entfällt vollständig.
Jede ausgegebene Gruppe mit `merged_components > 1` erhält nun unabhängig von
Formerkennung, Breiten und Bandlage einen Zuordnungszweifel. Wie bereits bisher
wird dieser über `texture_unknown=True` an die Qualitätsentscheidung gegeben;
ein zusätzliches Feld oder eine Änderung an `machine.py`/`fuse.py` ist nicht
nötig. Die vorhandenen Ein-Dart-/Breitenfolgenvetos bleiben zusätzlich erhalten.
Maskenauswahl, Achsfit, Spitzenwahl und Einzelkomponentenpfade bleiben gleich.
Keine neue Formheuristik, keine neue Schwelle oder Abhängigkeit.

`test_pk16i_review3.py` reproduziert beide Gegenbeispiele exakt in Schwarz und
Silber: 107-Pixel-Flightvariante sowie 39-/55-Pixel-Bruchstücke, die nur gemeinsam
eine vollständige zweite Dartform ergeben. Direkte Beobachtung und `feed` sind
abgesichert; 16 generische Gruppierungsfälle aus den bestehenden Segment-/
Reviewkonstruktionen einschließlich Spiegelung und acht Gegenproben mit nur
einer gruppierten Kamera sichern das strukturelle Veto. Letztere prüfen
`_agreeing_tips` einschließlich tatsächlicher Endumkehr und anschließend `fuse`.

Roter Nachweis auf unveränderter Produktion `198c118`:
`.local/pk16i1/r5-review-rot.txt`, **22 fehlgeschlagen, zehn bestanden**.
Nach der Änderung **32 bestanden**. Abschließend zehn betroffene Dateien einzeln
und strikt seriell: **364 bestanden, drei unveränderte strikte PK-16c-xfail,
kein XPASS**. Kein Alttest wurde angepasst; damit auch keine Aufweichung alter
Assertions oder xfail-Markierungen. Keine volle Vision-Suite in Runde 5.

Die Produktionsänderung entfernt die bisherige Qualitätsausnahme; sie ändert
keine geometrische Suche. Deshalb nach Nutzervorgabe keine neue Laufzeit-
Vollmessung. R4 hatte 78/262 Überschreitungen über +10 ms, maximal +45,14 ms;
das bleibt ein offener früherer Befund und ist kein R5-Laufzeitnachweis.
Die einmaligen seriellen Live-/Hand-Endmessungen und der Singleton-Audit werden
nach Abschluss unten ergänzt.

#### Endmessung Runde 5

| Datensatz | Baseline richtig/falsch | R4 | R5 | SICHER R4→R5 | verlorene SICHER | falsche SICHER R5 |
|---|---:|---:|---:|---:|---:|---:|
| Schwarz | 3/13 | 14/2 | 14/2 | 0→0 | 0 | 0 |
| Silber | 49/4 | 50/3 | 50/3 | 3→3 | 0 | 0 |
| 07.11. | 1/4 | 5/0 | 5/0 | 0→0 | 0 | 0 |
| Hand85 | 70/15 | 78/7 | 78/7 | 1→1 | 0 | 0 |

Schwarz: 16 bestätigte von 90; Silber: 53 inklusive impliziter Bestätigung; 07.11.: fünf bestätigte von 34; Hand: alle 85 inklusive Nichterkennung. Vollständige Wahrheitsklassen und Qualitätsänderungen: `r5-details.json`.

**Verlorene SICHER: keine; neue SICHER: keine.** Die bisherigen vier sicheren Ergebnisse bleiben erhalten.

**Sämtliche 177 Live-Darts und 85 Handplatzierungen sind in Feld und Position exakt gleich zu R4**, einschließlich Nichterkennungen und unbestätigter Live-Darts. Keine gewonnene/verlorene Feldreparatur oder zusätzliche Positionsverschlechterung. Die E-40-Änderung betrifft ausschließlich die Qualitätsabsicherung; in diesen Messdaten bleibt auch die Qualitätsklasse unverändert.

Singleton-Äquivalenz gegen 9184bc1, erneut mit dem wiederverwendeten Auditwerkzeug auf den tatsächlich während der Endläufe gespeicherten bereinigten Inputs und lokalen Kalibrierungen:

- live: `{"calls": 460, "unique_inputs": 460, "classes": {"same_geometry": 459, "explicit_ambiguity_rejection": 1}, "lost_texture": 0, "lost_structure": 0}`
- hand85: `{"calls": 414, "unique_inputs": 414, "classes": {"same_geometry": 413, "explicit_ambiguity_rejection": 1}, "lost_texture": 0, "lost_structure": 0}`

Keine sonstige Geometrieabweichung, kein verlorener Textur-/Strukturzweifel; alle angenommenen Singleton-Achsen und Spitzen baselinegleich bis 1e-6 mm. Die expliziten Ablehnungen bleiben als solche gekennzeichnet.

Zusätzlich wurde jede gruppierte Beobachtung während des Replays geprüft und in `group-observations.jsonl` gespeichert:

- live: 267 gruppierte Aufrufe, **null ohne Zweifel**.
- hand85: 127 gruppierte Aufrufe, **null ohne Zweifel**.

Entnahmen: `{"erwartet": 32, "leer_gemeldet": 32}`.

**Laufzeit nicht neu vermessen:** kleine Änderung des Qualitätsvetos, keine neue geometrische Suche. Nach Nutzervorgabe entfällt deshalb eine weitere Laufzeit-Vollmessung. R4 bleibt mit 78/262 über +10 ms und Maximum +45,14 ms ein offener früherer Befund; keine R5-Laufzeitgarantie oder behauptete Beschleunigung.

Gezielte Dateien einzeln und strikt nacheinander, beide Echtdatenvariablen gesetzt:

- `r5-test-test_detection_camera.txt`: 36 passed in 7.58s
- `r5-test-test_detection_fuse.txt`: 92 passed in 2.96s
- `r5-test-test_detection_machine.txt`: 89 passed in 122.80s (0:02:02)
- `r5-test-test_pk16c_entnahme.txt`: 28 passed, 3 xfailed in 117.65s (0:01:57)
- `r5-test-test_pk16i_budget.txt`: 35 passed in 0.43s
- `r5-test-test_pk16i_nachbarn.txt`: 3 passed in 0.14s
- `r5-test-test_pk16i_review1.txt`: 10 passed in 5.85s
- `r5-test-test_pk16i_review2.txt`: 23 passed in 8.24s
- `r5-test-test_pk16i_review3.txt`: 32 passed in 1.41s
- `r5-test-test_pk16i_segmente.txt`: 16 passed in 0.46s

Summe **364 bestanden, drei bekannte strikte PK-16c-xfail, kein XPASS**. Keine volle Vision-Suite; Gesamtprüfung beim Manager.

Einmalige serielle Endläufe unter `C:/Users/Darts/Projects/CustomDartSoftware/.local/pk16j/`:

- `pk16i1-r5-abschluss-live/`
- `pk16i1-r5-abschluss-hand85/`
- `pk16i1-r5-abschluss-vergleich-baseline/`
- `pk16i1-r5-abschluss-vergleich-r4/`
- `pk16i1-r5-abschluss-tests/`

Vergleichsbasen: `pk16i1-r4-abschluss-{live,hand85}`, `baseline-4a7a2fa`, Hand `../pk16b/results/automat-szene-f0-df41192`. Live/Hand enthalten jeweils `provenance.json` mit tatsächlichem HEAD, Detektor-Diff-Hash und SHA256 aller `detection/*.py`, nach Messung unverändert geprüft. `singleton-audit.json` enthält jeden Befund, `r5-details.json` die Einzelzeilenänderungen und verlorenen SICHER. Originaldatenmanifest wird vom Replaywerkzeug auf Unverändertheit geprüft.

Geänderte Dateien: `vision/src/localdarts_vision/detection/observe.py`, neu `vision/tests/test_pk16i_review3.py`, `docs/m3/PK-16i-1-maskenzusammenfuehrung.md`. `fuse.py`, `machine.py`, `config.py`, Alttests und Manager-Dokumente unverändert.

Offen bleiben unabhängige Abnahme/Gesamtprüfung, das bekannte Laufzeitdefizit und die Positions-/Fusionsfehler aus R4: insbesondere H01A-01 MISS/UNSICHER/uneinig mit 1822,868 mm, Silber v0013-d3 mit grob falscher S20-Sicht, 07.11. v0010-d1 mit 189,351 mm. Die Gruppierung liefert weiterhin unsichere Feldvorschläge; E-40 begründet keine Garantie, dass eine Gruppe physisch genau einen Dart enthält. Alle Messbilder sind bekannte Entwicklungsdaten, kein unabhängiger Holdout.

Endlauf-Provenienz: HEAD `198c118e7867d16ef7424e3850affc3cbfc897a4`, Detektor-Diff-SHA256 `85134d215d22952d18cedf503a84156d6f49da085405e2d85b71309d740aa8b5`. Der offizielle Live-Vergleich umfasst alle 244 gemeinsamen Captures: keine zusätzliche/verlorene Erkennung und kein Feldwechsel. Abschlussbericht `.local/reviews/pk16i1-impl-5.md`.

### Runde 6 – Rohkomponentenherkunft vor jeder Morphologie

Ausgangspunkt `9705cad5505b1c3a5d6b7a6df56b223fe813d026`, Review 4 vollständig
gelesen. Der Normalisierungspfad setzte die Herkunft nach kurzem Achsschluss auf
`{best}` zurück. Außerdem konnte bereits der quadratische 5-px-Schluss mehrere
Rohkomponenten zu einem Label verbinden. Ein Herkunftszähler aus diesen späteren
Labels genügt daher auch mit E-40 nicht.

Die Herkunft beginnt jetzt beim reinen Schwellwert-Differenzsignal **vor jeder
Morphologie**. Nach allen geometrischen Entscheidungen werden dessen Rohlabels
an genau den tatsächlich verwendeten Punkten ausgewertet: Label 0 (synthetische
Brücke) zählt nicht; jeder andere beitragende Rohlabel zählt, auch unterhalb der
8-px-Stückgrenze. Unverwendete Nachbarn/Schatten zählen nicht. Ohne morphologische
Änderung werden die ohnehin vorhandenen Labels wiederverwendet. Auswahl der
Punkte, Masken, Fits, Endwahl und Mehrdeutigkeitsprüfung bleiben unverändert.
`merged_components` beschreibt jetzt diese Herkunft; mehr als eine Quelle setzt
zusätzlich `texture_unknown=True`. Ablehnungen vor einer Punktauswahl melden
null Quellen; spätere Ablehnungen behalten die Herkunft der ausgewählten Punkte.

Geprüfte Pfade: quadratischer Schluss einschließlich `axis_close=False`, kurzer
Achsschluss, lange Gruppierung in beide Richtungen, kurze Spitzenanbindung,
Normalisierung mit anschließender Spitzenanbindung, Konflikt-/Budgetrückfall,
entfernte Schatten und ausgeschlossene Nachbarn. `_detached_tip` ist bereits
integriert und existiert nicht als zusätzlicher unabhängiger Anbindepfad.
`machine.py`, `fuse.py` und Konfiguration bleiben unverändert.

Die neuen Tests ermitteln Quellen unabhängig per NumPy-Schwellwertmaske vor
Morphologie und den über `_core_width_px` beobachteten echten Punkten. Der
gemeldete Zähler ist nur ein zu prüfendes Ergebnis, kein Gruppierungsorakel.
Roter Nachweis auf unveränderter Produktion `9705cad`:
`.local/pk16i1/r6-review-rot.txt`, **22 fehlgeschlagen, vier bestanden**.
Nach Korrektur alle **26 grün**. Originalfälle Schwarz/Silber direkt und über
`feed`, dazu Stückgrößen, Abstände, Winkel und alle oben genannten Pfade;
Varianten prüfen Achse und Spitze exakt gegen `9705cad`.

Alttestkorrekturen/-härtungen, ohne gelockerten Qualitätsschutz:

- Review 1 / HB1: Der alte erwartete Zähler 1 war falsch (beobachtete Eingabe:
  63 Rohkomponenten). Jetzt unabhängiger Quellenabgleich, Zweifel bei mehreren
  Quellen und weiterhin unveränderte Baseline-Achsen-/Spitzenassertionen.
- Review 2 / H01: Herkunft unabhängig geprüft; die alte zählerabhängige Bedingung
  für den Baseline-Vergleich entfällt, der Vergleich wird damit nicht übersprungen.
- Review 3 / direkte Gegenbeispiele: Rohlabels statt bereits geschlossener Labels
  als Voraussetzung; gemeldeter Zähler zusätzlich gegen unabhängige Quelle geprüft.
- Review 3 / `feed`: tatsächliche Quellen der einzelnen Kameraaufrufe werden
  geprüft, statt Gruppierung aus dem gemeldeten Zähler abzuleiten.
- Review 3 / generische Gruppen: Fixture und Veto stützen sich auf Quellen der
  verwendeten Pixel; keine Erkennung durch `merged_components > 1` als Prämisse.

Keine xfail-Änderung. Der Endaudit speichert **alle** Beobachtungsaufrufe und
verwendeten Punkte, damit ein korrigierter Zähler alte Baseline-Prüffälle nicht
aus dem Audit entfernt. Er vergleicht alle Geometrien mit R5 und sowohl die
historischen R5-Singletons als auch echte Roh-Singletons gegen `9184bc1`.
Endmessung und finale Testergebnisse werden unten ergänzt.

#### Endmessung Runde 6

| Datensatz | Baseline richtig/falsch | R5 | R6 | SICHER R5→R6 | verloren | falsche SICHER R6 |
|---|---:|---:|---:|---:|---:|---:|
| Schwarz | 3/13 | 14/2 | 14/2 | 0→0 | 0 | 0 |
| Silber | 49/4 | 50/3 | 50/3 | 3→0 | 3 | 0 |
| 07.11. | 1/4 | 5/0 | 5/0 | 0→0 | 0 | 0 |
| Hand85 | 70/15 | 78/7 | 78/7 | 1→0 | 1 | 0 |

Schwarz 16 bestätigte/90, Silber 53 inklusive impliziter Bestätigung, 07.11. fünf bestätigte/34, Hand alle 85 inklusive Nichterkennung. Wahrheitsklassen vollständig in `r6-details.json`.

Verlorene SICHER einzeln:

| ID / Dart | Feld | Wahrheit | R6 | Grund | Position |
|---|---|---|---|---|---|
| 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-41-seq-49 / v0010-d2 | S17 | S17 | UNSICHER | textur_unbekannt | gleich |
| 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-42-seq-53 / v0011-d1 | MISS | MISS | UNSICHER | textur_unbekannt | gleich |
| 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-51-seq-86 / v0019-d2 | MISS | MISS | UNSICHER | textur_unbekannt | gleich |
| probe-2026-11-06/0043_P08-05 /  | S8 | S8 | UNSICHER | textur_unbekannt | gleich |

Neue SICHER: 0. Alle 20 Änderungen von Qualitätsklasse **oder Grund** stehen einzeln in `dart-quality-changes.md` und `r6-details.json`; jede Kamera-Flagänderung zusätzlich in `camera-quality-changes.jsonl` beider Endläufe.

**Alle Felder und Positionen der 177 Live-Darts und 85 Handplatzierungen sind exakt gleich zu R5**, einschließlich unbestätigter Darts/Nichterkennungen. Keine verlorene Feldreparatur oder neue Positionsverschlechterung.

**Geometrieaudit ohne Zähler-Blindstelle:** Alle Kameraaufrufe inklusive tatsächlich verwendeter Punkte wurden gespeichert. Vergleich aller Geometrien gegen R5; historische R5-Singletons und echte Roh-Singletons zusätzlich gegen 9184bc1. So verschwinden durch korrigierte Zähler keine früheren Prüffälle.

- live: `{"calls": 727, "unique_inputs": 727, "r5_geometry_differences": 0, "historical_singletons": {"n": 460, "classes": {"same_geometry": 459, "explicit_ambiguity_rejection": 1}}, "raw_singletons": {"n": 1, "classes": {"same_geometry": 1}}, "restored_origin_count": 321, "corrected_counts": 696, "quality_flag_changes": 352, "lost_texture": 0, "lost_structure": 0}`
- hand85: `{"calls": 541, "unique_inputs": 541, "r5_geometry_differences": 0, "historical_singletons": {"n": 414, "classes": {"same_geometry": 413, "explicit_ambiguity_rejection": 1}}, "raw_singletons": {"n": 2, "classes": {"same_geometry": 2}}, "restored_origin_count": 225, "corrected_counts": 505, "quality_flag_changes": 284, "lost_texture": 0, "lost_structure": 0}`

Toleranz 1e-6 mm/px; keine Geometrieabweichung zu R5, kein verlorener Textur-/Strukturzweifel zu R5 oder zur überprüften Baseline. Historische explizite Ablehnungen bleiben gekennzeichnet. HB1-05 behält die Baseline-Achse/-Spitze und 64,360957 mm Gesamtfehler (S16 bei Soll D25), nicht als ≤64,00 mm gerundet.

- live: 588 unabhängig nach Rohlabels/Punkten erkannte Mehrquellenaufrufe, keiner ohne Zweifel.
- hand85: 352 unabhängig nach Rohlabels/Punkten erkannte Mehrquellenaufrufe, keiner ohne Zweifel.

Entnahmen: `{"erwartet": 32, "leer_gemeldet": 32}`. Keine zusätzliche Laufzeit-Vollmessung beauftragt; reine Provenienzprüfung mit bedarfsweise zusätzlichem Labelbild, keine Änderung der geometrischen Suche. R4s 78/262 Überschreitungen/+45,14 ms bleiben ein offener früherer Befund, kein R6-Laufzeitnachweis. Instrumentierte Replayzeiten werden nicht als isolierter Performancenachweis ausgegeben.

Gezielte Tests, jede Datei einzeln und nacheinander; beide Echtdatenvariablen gesetzt:

- `r6-test-test_detection_camera.txt`: 36 passed in 7.72s
- `r6-test-test_detection_fuse.txt`: 92 passed in 2.99s
- `r6-test-test_detection_machine.txt`: 89 passed in 122.38s (0:02:02)
- `r6-test-test_pk16c_entnahme.txt`: 28 passed, 3 xfailed in 118.39s (0:01:58)
- `r6-test-test_pk16i_budget.txt`: 35 passed in 0.43s
- `r6-test-test_pk16i_nachbarn.txt`: 3 passed in 0.14s
- `r6-test-test_pk16i_review1.txt`: 10 passed in 5.86s
- `r6-test-test_pk16i_review2.txt`: 23 passed in 8.54s
- `r6-test-test_pk16i_review3.txt`: 32 passed in 1.54s
- `r6-test-test_pk16i_review4.txt`: 26 passed in 1.28s
- `r6-test-test_pk16i_segmente.txt`: 16 passed in 0.46s

Summe **390 bestanden, drei bekannte strikte PK-16c-xfail, kein XPASS**. Keine volle Suite; Gesamtprüfung beim Manager.

Einmalige serielle Endläufe unter `C:/Users/Darts/Projects/CustomDartSoftware/.local/pk16j/`:

- `pk16i1-r6-abschluss-live/`
- `pk16i1-r6-abschluss-hand85/`
- `pk16i1-r6-abschluss-vergleich-baseline/`
- `pk16i1-r6-abschluss-vergleich-r5/`
- `pk16i1-r6-abschluss-tests/`

Beide Endläufe enthalten `provenance.json` (tatsächlicher HEAD, Detektor-Diff-Hash und SHA256 aller `detection/*.py`), `observations-index.jsonl`, gespeicherte Originalkopien/lokale Kalibrierungen/verwendete Punkte und `geometry-audit.json`. Codehashes nach Messung unverändert geprüft; Datenmanifest vom Replaywerkzeug geprüft. Baseline: `baseline-4a7a2fa`, Hand `../pk16b/results/automat-szene-f0-df41192`; direkter Vergleich `pk16i1-r5-abschluss-{live,hand85}`.

Geändert: `observe.py`, `vision/tests/helpers.py`, `test_pk16i_review1.py`, `test_pk16i_review2.py`, `test_pk16i_review3.py`, neu `test_pk16i_review4.py`, Paketdoku. `machine.py`, `fuse.py`, `config.py`, Manager-Dokumente unverändert.

Offen: unabhängiges Review/Gesamtprüfung, bekanntes Laufzeitdefizit und Positions-/Fusionsfehler (H01A-01 1822,868 mm unsicher, Silber v0013-d3, 07.11. v0010-d1 189,351 mm). Physisch mehrere berührende Darts mit nur einer Rohkomponente bleiben die bekannte Baseline-Grenze; Herkunftszahl ist kein physischer Ein-Dart-Beweis. Entwicklungsdaten, kein unabhängiger Holdout.

R6-Endlauf-Provenienz: HEAD `9705cad5505b1c3a5d6b7a6df56b223fe813d026`, Detektor-Diff-SHA256 `93c2279dee3e2eeaf6c508d8a6857d2a208dd21378e3d9d42212d155195431b6`. Offizieller R5/R6-Vergleich: 244 gemeinsame Captures, keine verlorene/zusätzliche Erkennung und kein Feldwechsel. Abschlussbericht `.local/reviews/pk16i1-impl-6.md`.

### Runde 7 – Herkunftseinheit nach E-40a

Ausgangspunkt `d991bf275850999ea4e632530c2041d6d1922e0f`. Managerbewertung R6 und
E-40a im Hauptbaum `docs/DECISIONS.md` vollständig gelesen. Die R6-Zählung vor
jeder Morphologie wird ausdrücklich verworfen: Die Herkunftseinheit ist die
Komponente **nach der baselinegleichen quadratischen Rauschmorphologie**, vor
allen dart-spezifischen Anbindungen. `source_labels` hält deshalb die ursprünglichen
Labels dieser bereinigten Maske fest. Die R6-Punktauswertung und alle erfassten
Normalisierungs-/Gruppierungs-/Spitzen-/Rückfallpfade bleiben unverändert.
Auch die Auswahl selbst, Fits, Endpunkte, `machine.py`, `fuse.py` und `config.py`
ändern sich nicht. Der zusätzliche Labeldurchlauf vor der Rauschbereinigung entfällt.

Das unabhängige Testorakel berechnet NumPy-Differenz/Schwelle und Rauschschließung
als Dilatation plus Erosion, ohne die Produktionsfunktion aufzurufen. Kernelgröße
kommt aus der unveränderten Konfiguration. E-40a-Herkunft wird weiterhin anhand
der tatsächlich verwendeten Punkte geprüft, nicht aus dem gemeldeten Zähler
abgeleitet. Historische Helfernamen mit `raw` meinen hier die Basis vor
dart-spezifischen Anbindungen, nicht die verworfene R6-Rohpixelbasis.

Neue `test_pk16i_e40a.py`: **acht rot / 36 bestanden auf unveränderter Produktion
d991bf2**, danach **44 grün**. Beide Farben: Baseline-SICHER bei ausschließlicher
Rauschverbindung, alle Original-Gegenbeispiele Review 1–4 mit explizit geprüften
zwei bzw. drei Komponenten **nach** Rauschmorphologie, direkt und über `feed`.
Mit deaktiviertem Achsschluss werden Kernel 1/3/5 und gerade Lücken 1–10 Pixel
gegen `9184bc1` geprüft: identische bereinigte Maske; horizontale Lücken größer
als `k-1` bleiben getrennt. Eine zusätzliche Fernanbindung über die Baseline-
Rauschmorphologie wurde dabei nicht gefunden. Wenn getrennte Komponenten später
angebunden werden, setzt dieselbe Herkunftsauswertung weiterhin Zweifel.
Berührende bzw. schon in der Baseline-Bereinigung verbundene Formen bleiben
deren bekannte Grenze; keine neue Formheuristik wird eingeführt.

Alttestanpassungen:

- `helpers.py`: Herkunftsmaskenbasis nach E-40a, unabhängig als Dilatation/Erosion;
  die tatsächliche konfigurierte Kernelgröße wird übergeben. Dadurch verwenden
  auch HB1/H01 und die gehärteten Review-3-Tests dieselbe korrekte Definition;
  deren Geometrie-/Qualitätsassertionen bleiben bestehen.
- Review 4 / Varianten: `shift=3` liegt vollständig in der Rauschschließung und
  erwartet nun eine Quelle. Für alle tatsächlich mehrquelligen Varianten bleibt
  der Zweifel zwingend; sämtliche Geometrieassertionen bleiben bestehen.
- Review 4 / Pfadmatrix: quadratischer Schluss, deaktivierter Achsschluss und
  Ein-Pixel-Rest innerhalb der Rauschmorphologie zählen als eine Quelle.
  Alle anderen Anbindungspfad- und Herkunftsassertionen bleiben bestehen.

Die neue positive SICHER-Gegenprobe verhindert eine pauschale Einstufung aller
Beobachtungen als unsicher. Keine xfail-Änderungen. Zwölf gezielte Dateien
einzeln/seriell: **434 bestanden, drei bekannte strikte xfail, kein XPASS**.
Keine volle Suite. Einmalige Endmessungen/Audit werden unten ergänzt.

#### Endmessung Runde 7

HB1-05 S20 im tatsächlichen remaining-Aufruf: beitragende Komponenten nach E-40a **2**, statt R6-Rohpixelbeispiel 63. Achse/Spitze weiterhin baselinegleich, Gesamtfehler 64,360957 mm; keine Rundung zu einem wörtlich erfüllten ≤64,00-mm-Ziel.

| Datensatz | Baseline richtig/falsch | R5 | R6 | R7 | SICHER R5/R6/R7 | falsch SICHER R7 |
|---|---:|---:|---:|---:|---:|---:|
| Schwarz | 3/13 | 14/2 | 14/2 | 14/2 | 0/0/0 | 0 |
| Silber | 49/4 | 50/3 | 50/3 | 50/3 | 3/0/3 | 0 |
| 07.11. | 1/4 | 5/0 | 5/0 | 5/0 | 0/0/0 | 0 |
| Hand85 | 70/15 | 78/7 | 78/7 | 78/7 | 1/0/1 | 0 |

Schwarz 16 bestätigte/90, Silber 53 inklusive impliziter Bestätigung, 07.11. fünf bestätigte/34, Hand alle 85 inklusive Nichterkennung. Vollständige Klassen in `r7-details.json`.

**Alle Qualitätsklassen-/Grundänderungen r5 → R7 einzeln:**

| ID / Dart | Feld | r5 → R7 | Grund alt → R7 | Position |
|---|---|---|---|---|
| 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-25-seq-18 / v0004-d2 | S19 | UNSICHER → UNSICHER | drahtnah → textur_unbekannt | gleich |
| 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-37-seq-37 / v0008-d1 | S20 | UNSICHER → UNSICHER | drahtnah → textur_unbekannt | gleich |
| 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-48-seq-75 / v0016-d2 | MISS | UNSICHER → UNSICHER |  → textur_unbekannt | gleich |

Verlorene SICHER: 0; gewonnene SICHER: 0. Aufgehobener R6-Zuordnungszweifel ist ausschließlich bei höchstens einer E-40a-Quelle und fehlendem R5-Texturzweifel erlaubt; dies prüft der Audit pro Aufruf. Mehrquellen behalten Zweifel, andere Qualitätsblocker bleiben wirksam.

Alle Felder und Positionen von 177 Live-Darts und 85 Handplatzierungen exakt gleich zu r5. Keine verlorene Feldreparatur oder Positionsverschlechterung.

**Alle Qualitätsklassen-/Grundänderungen r6 → R7 einzeln:**

| ID / Dart | Feld | r6 → R7 | Grund alt → R7 | Position |
|---|---|---|---|---|
| 2026-11-07T172104-231275Z-1d895bcc74af45daad4832d87511b823/binding-2-seq-8 / v0002-d1 | S5 | UNSICHER → UNSICHER | textur_unbekannt → drahtnah | gleich |
| 2026-11-12T235320-931528Z-6ef41a7c062c47b4ae2b11e85ad1d561/binding-18-seq-49 / v0009-d3 | S20 | UNSICHER → UNSICHER | textur_unbekannt → drahtnah | gleich |
| 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-12-seq-7 / v0002-d1 | S5 | UNSICHER → UNSICHER | textur_unbekannt → drahtnah | gleich |
| 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-25-seq-19 / v0004-d3 | S25 | UNSICHER → UNSICHER | textur_unbekannt → drahtnah | gleich |
| 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-31-seq-28 / v0006-d2 | S20 | UNSICHER → UNSICHER | textur_unbekannt →  | gleich |
| 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-32-seq-34 / v0007-d3 | S10 | UNSICHER → UNSICHER | textur_unbekannt → drahtnah | gleich |
| 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-40-seq-44 / v0009-d2 | S16 | UNSICHER → UNSICHER | textur_unbekannt → drahtnah | gleich |
| 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-41-seq-48 / v0010-d1 | S15 | UNSICHER → UNSICHER | textur_unbekannt → drahtnah | gleich |
| 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-41-seq-49 / v0010-d2 | S17 | UNSICHER → SICHER | textur_unbekannt →  | gleich |
| 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-42-seq-53 / v0011-d1 | MISS | UNSICHER → SICHER | textur_unbekannt →  | gleich |
| 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-44-seq-62 / v0013-d2 | MISS | UNSICHER → UNSICHER | textur_unbekannt → winkel | gleich |
| 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-48-seq-76 / v0016-d3 | S1 | UNSICHER → UNSICHER | textur_unbekannt → drahtnah | gleich |
| 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-49-seq-79 / v0017-d1 | S1 | UNSICHER → UNSICHER | textur_unbekannt → drahtnah | gleich |
| 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-51-seq-86 / v0019-d2 | MISS | UNSICHER → SICHER | textur_unbekannt →  | gleich |
| 2026-11-13T010023-211545Z-50a1857e473145d484a90eaf1c15c32d/binding-54-seq-93 / v0021-d1 | MISS | UNSICHER → UNSICHER | textur_unbekannt → winkel | gleich |
| probe-2026-11-06/0043_P08-05 /  | S8 | UNSICHER → SICHER | textur_unbekannt → ok | gleich |
| haupt-teil1-2026-11-06/0055_H12A-02 /  | S12 | UNSICHER → UNSICHER | textur_unbekannt → drahtnah | gleich |

Verlorene SICHER: 0; gewonnene SICHER: 4. Aufgehobener R6-Zuordnungszweifel ist ausschließlich bei höchstens einer E-40a-Quelle und fehlendem R5-Texturzweifel erlaubt; dies prüft der Audit pro Aufruf. Mehrquellen behalten Zweifel, andere Qualitätsblocker bleiben wirksam.

Alle Felder und Positionen von 177 Live-Darts und 85 Handplatzierungen exakt gleich zu r6. Keine verlorene Feldreparatur oder Positionsverschlechterung.

**Geometrie-/Herkunftsaudit aller Kameraaufrufe**, keine Filterung durch den korrigierten Zähler:

- live: `{"calls": 727, "unique_inputs": 727, "r5_geometry_differences": 0, "r6_geometry_differences": 0, "historical_singletons": {"n": 460, "classes": {"same_geometry": 459, "explicit_ambiguity_rejection": 1}}, "source_singletons": {"n": 262, "classes": {"same_geometry": 262}}, "r6_assignment_cleared": 312, "quality_flag_changes": 352, "lost_texture": 0, "lost_structure": 0}`
- hand85: `{"calls": 541, "unique_inputs": 541, "r5_geometry_differences": 0, "r6_geometry_differences": 0, "historical_singletons": {"n": 414, "classes": {"same_geometry": 413, "explicit_ambiguity_rejection": 1}}, "source_singletons": {"n": 186, "classes": {"same_geometry": 186}}, "r6_assignment_cleared": 265, "quality_flag_changes": 284, "lost_texture": 0, "lost_structure": 0}`

Alle Geometrien zu R5/R6 gleich bis 1e-6 mm/px. Historische R5-Singletons bleiben vollständig zusätzlich gegen 9184bc1 geprüft; echte E-40a-Einzelquellen ebenfalls. Keine verlorenen Textur-/Strukturzweifel zu R5/überprüfter Baseline. R6-Zuordnungszweifel dürfen nach E-40a gezielt entfallen; jede Kamera-Flagänderung steht in `camera-quality-changes.jsonl`, sämtliche Referenzwerte in `geometry-audit.json`.

- live: **327** Mehrquellenaufrufe nach E-40a, **null ohne Zweifel**.
- hand85: **168** Mehrquellenaufrufe nach E-40a, **null ohne Zweifel**.

Entnahmen: `{"erwartet": 32, "leer_gemeldet": 32}`. Keine neue Laufzeit-Vollmessung; der zusätzliche R6-Rohlabeldurchlauf entfällt, daraus wird keine gemessene Beschleunigung behauptet. R4s 78/262 über +10 ms/+45,14 ms bleiben offener früherer Befund, kein R7-Laufzeitnachweis.

Gezielte Tests: jede Datei einzeln/nacheinander, beide Echtdatenvariablen gesetzt:

- `r7-test-test_detection_camera.txt`: 36 passed in 7.59s
- `r7-test-test_detection_fuse.txt`: 92 passed in 2.97s
- `r7-test-test_detection_machine.txt`: 89 passed in 123.44s (0:02:03)
- `r7-test-test_pk16c_entnahme.txt`: 28 passed, 3 xfailed in 118.64s (0:01:58)
- `r7-test-test_pk16i_budget.txt`: 35 passed in 0.43s
- `r7-test-test_pk16i_e40a.txt`: 44 passed in 2.97s
- `r7-test-test_pk16i_nachbarn.txt`: 3 passed in 0.14s
- `r7-test-test_pk16i_review1.txt`: 10 passed in 5.89s
- `r7-test-test_pk16i_review2.txt`: 23 passed in 8.49s
- `r7-test-test_pk16i_review3.txt`: 32 passed in 1.58s
- `r7-test-test_pk16i_review4.txt`: 26 passed in 1.23s
- `r7-test-test_pk16i_segmente.txt`: 16 passed in 0.46s

**434 bestanden, drei bekannte strikte PK-16c-xfail, kein XPASS**. Keine volle Suite; Gesamtprüfung beim Manager.

Einmalige serielle Endläufe unter `C:/Users/Darts/Projects/CustomDartSoftware/.local/pk16j/`:

- `pk16i1-r7-abschluss-live/`
- `pk16i1-r7-abschluss-hand85/`
- `pk16i1-r7-abschluss-vergleich-baseline/`
- `pk16i1-r7-abschluss-vergleich-r5/`
- `pk16i1-r7-abschluss-vergleich-r6/`
- `pk16i1-r7-abschluss-tests/`

Vergleichsbasen: `pk16i1-r5-abschluss-{live,hand85}`, `pk16i1-r6-abschluss-{live,hand85}`, `baseline-4a7a2fa`, Hand `../pk16b/results/automat-szene-f0-df41192`. Beide Endläufe enthalten `provenance.json` (tatsächlicher HEAD/Diff-Hash/Detektordateihashes/Herkunftsdefinition), `observations-index.jsonl`, gespeicherte Eingabekopien/Kalibrierungen/Punkte, Gruppen- und Qualitätslisten und Geometrieaudit. Produktionshashes nach Messung unverändert geprüft; Datenmanifest vom Replaywerkzeug geprüft.

Geändert: `observe.py`, `vision/tests/helpers.py`, `test_pk16i_review4.py`, neu `test_pk16i_e40a.py`, Paketdoku. `fuse.py`, `machine.py`, `config.py`, Review-1–3-Dateien und Manager-Dokumente unverändert.

Offen: unabhängige Abnahme/Gesamtprüfung, bekanntes Laufzeitdefizit, Positions-/Fusionsfehler (H01A-01 unsichere 1822,868 mm; Silber v0013-d3; 07.11. v0010-d1 unsichere 189,351 mm). Nach Baseline-Bereinigung bereits zusammenhängende Doppelstrukturen bleiben deren bekannte Grenze. Bekannte Entwicklungsdaten, kein unabhängiger Holdout.

R7-Endlauf-Provenienz: HEAD `d991bf275850999ea4e632530c2041d6d1922e0f`, Detektor-Diff-SHA256 `164310eb331c4448f923ea24b4690d312c802b6196ec91c88ca6151420987a51`. Alle vier korrekten R5-SICHER sind wiederhergestellt: Silber v0010-d2/S17, v0011-d1/MISS, v0019-d2/MISS und Probe 0043_P08-05/S8. Gegen R5 keine Änderung der Qualitätsklasse; drei zusätzliche Zuordnungsgründe bleiben bei bereits unsicheren Silber-Darts korrekt ausgewiesen. Gegen R6 vier SICHER zurück, sonst nur andere Ablehnungsgründe. Abschlussbericht `.local/reviews/pk16i1-impl-7.md`.
