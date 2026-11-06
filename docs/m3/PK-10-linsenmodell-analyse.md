# PK-10a – Linsenmodell und Spitzenortung

Stand 06.11.2026, **Teststatus REPLAY**, Basiscommit `76ddb173e47f57eb1acaaaad96723c94d900834f`. Technische Untersuchung; keine Produktänderung, kein Commit, keine Kamerazugriffe. Produktive Kalibrierdateien bleiben unverändert.

## Ergebnis

Die Abweichung am Doppelring hat mehrere Ursachen: die aus neun Klicks bestimmte Homographie, eine nachweisbare Lageänderung zwischen Oktober und November und eine mit einem radialen Term korrigierbare Nichtprojektivität. Sichtbare Farbgrenzen sind außerdem keine exakten Drahtmitten. Die Daten rechtfertigen **Homographie + k1, Zentrum fest**, aber keine behauptete absolute Millimetergenauigkeit.

**Das Hauptproblem im Replay ist die Objekt-/Spitzenortung in `observe.py`.** Eine bessere Geometrie reduziert Kameradifferenzen, behebt die 24 `uneinig` aber nicht. Je nach untersuchtem Fit entstehen nach Korrektur **0–1 statt 4 SICHER**. Ohne Ground Truth bedeutet das weder bessere noch schlechtere Treffergenauigkeit; die bisherige Geometrie kompensiert bei einzelnen Würfen offenbar Ortungsfehler. Die Sicherheitsschwellen wurden nicht verändert.

## Daten und Messverfahren

- 45 Vorher-/Nachher-Sätze vom **24.10.2026**, je drei Kameras, 270 JPEGs mit 1280×720. `detection.label` und Fremdpositionen werden von den Analysewerkzeugen **nicht ausgewertet**.
- Drei aktuelle `board.json`, drei `board_reference.png`, ein vorhandenes S15-History-JSON. Die 135 eingebetteten Replay-Homographien entsprechen den aktuellen Dateien. Die Dateigleichheit ersetzt keine Lageprüfung.
- 57 Leerbilder vom **05.11.2026**, Gerätezuordnung 0=S16, 1=S20, 2=S15. Kantenmessung/Fit auf **Stichprobe 00, 09, 18 je Kamera**; alle 19 Bilder je Kamera für die Lagekontrolle. Das sind Wiederholungen eines kurzen Aufnahmeblocks, keine unabhängigen Tage.
- Pro Bild bis zu 400 Ringkantenpunkte: vier Grenzen bei 99,4/107,4/162/170 mm, 20 Sektoren, fünf Strahlen. Dazu bis zu 120 Schwarz-/Creme-Übergänge an Sektordrähten bei sechs Radien. Bild 00 liefert S16/S20/S15 **520/519/520** Punkte. Alle Sektoren werden abgedeckt.

Die Profile werden in Bildpixeln interpoliert, nach Gaußglättung σ=0,65 px am halben Farb-/Helligkeitskontrast geschnitten. Die Interpolation ist subpixelaufgelöst; sie beweist keine entsprechende Messgenauigkeit. Ausreißer werden durch Kontrast-/Übergangsprüfungen ausgeschlossen; der Fit nutzt Huber-Gewichte ab 1,5 mm. Ein Kantenpunkt liefert nur eine **Normalbedingung**: Radius beim Ring, Querabstand zum Sektordraht. Es werden keine erfundenen zweidimensionalen Punktkorrespondenzen gefittet. px-Restfehler werden mit dem lokalen vollständigen inversen Jacobian aus den Normalabständen berechnet.

Fünffache räumliche Kreuzvalidierung hält jeweils **vier zusammenhängende Sektoren samt sämtlichen Radien** zurück. Andere Bilder werden nicht in den Trainingsfit gemischt. Das verhindert den besonders leichten Informationsübertrag benachbarter Punkte derselben Kante; verbleibende systematische Kantenfehler werden dadurch nicht unabhängig.

## Bewegung und heutige Restfehler

SIFT/RANSAC ausschließlich im Boardbereich liefert Referenz→November 170–214 Inlier, Fit-RMS 0,56–0,66 px. Das folgende P90 misst die Verschiebung von 120 Stützpunkten bei Radius 160 mm, **keinen Kalibrierfehler**:

| Kamera | Referenz→Leerbild 00, P90 px / mm¹ | Referenz→45 Replay-Bilder, Bereich des P90 px | maximale P90-Lageänderung innerhalb Leerbildblock |
|---|---:|---:|---:|
| S16 | 3,59 / 3,28 | 0,05–0,38 | 0,25 px |
| S20 | 3,31 / 3,35 | 0,05–0,32 | 0,25 px |
| S15 | 5,49 / 5,41 | 0,31–0,69 | 0,25 px |

¹ Umrechnung durch die alte Homographie, ortsabhängig. Eine relative Lageänderung von Kamera/Board/Referenz ist nachgewiesen. Welche Komponente bewegt wurde, lässt sich aus diesen Bildern nicht eindeutig feststellen. Während der Oktoberwürfe liegen dagegen keine Hinweise auf eine vergleichbar große Änderung vor. **Ein November-Fit darf nicht direkt auf Oktoberbilder angewandt werden.** Die Replay-Gegenprobe verwendet historische Referenzfits und registrierte Koordinaten; zusätzlich wurden Novemberfits über beide Registrierungen übertragen. Eine rohe Bildhomographie ist bei Verzeichnung nur näherungsweise exakt.

`measure_geometry` im unveränderten Produktcode misst auf Bild 00 P90 der kombinierten sektoralen Doppelaußen-/Tangentialfehler: **5,73 / 5,73 / 2,47 mm** für S16/S20/S15. Dies ist dieselbe Größenordnung wie die früher dokumentierten 2–7 mm, keine identische Messreihe.

Normal-RMS der heutigen Homographie, jeweils **mm / px**:

| Kamera | Triple innen | Triple außen | Doppel innen | Doppel außen | Sektorübergänge |
|---|---:|---:|---:|---:|---:|
| S16 | 2,92 / 4,85 | 2,68 / 3,88 | 2,61 / 4,73 | 3,23 / 3,63 | 2,75 / 3,31 |
| S20 | 3,07 / 5,19 | 2,85 / 4,17 | 2,49 / 5,10 | 2,89 / 3,60 | 2,86 / 3,39 |
| S15 | 3,02 / 4,04 | 1,88 / 2,58 | 3,07 / 3,95 | 1,63 / 2,14 | 1,08 / 1,47 |

Vorzeichen und Einzelwerte **je Ring und Sektor** stehen in `.local/pk10/run1/{S15,S16,S20}_per_sector.json` und `sectors.csv`, Einzelpunkte in `edges.csv`, Ringaggregate in `rings.csv`. Negative radiale Werte bedeuten innen liegende Messkante. Die Aggregation enthält Bild 00; die Roh-JSONs enthalten alle drei ausgewählten Bilder.

Die alte H auf ihrem historischen Referenzbild ergibt Normal-RMS **1,84/1,85/2,10 mm**. Korrigiert man im November ausschließlich die gemessene Lageänderung, bleiben **1,86/1,93/2,08 mm** statt **2,85/2,84/2,24 mm**. Bewegung erklärt somit einen wesentlichen Teil bei S16/S20, aber nicht den bereits auf der Referenz vorhandenen Rest. Neufit und radialer Term werden im folgenden Vergleich zusätzlich geprüft; diese Fehlerbeträge dürfen nicht additiv zerlegt werden.

## Modellvergleich

RMS der zurückgehaltenen Kanten in mm, identische Messpunkte/Folds:

| Modell | S16 | S20 | S15 |
|---|---:|---:|---:|
| Alte Homographie, ohne Neufit² | 2,845 | 2,840 | 2,243 |
| H neu, viele Kanten | 1,367 | 1,440 | 1,429 |
| H + k1, Zentrum (640,360) px | **1,108** | **1,258** | **1,080** |
| H + k1,k2, Zentrum fest | 1,094 | 1,263 | 1,089 |
| H + k1,k2, Zentrum frei | 1,141 | 1,244 | 1,132 |
| H + kubisches glattes Bildrestfeld | 1,173 | 1,200 | 1,241 |
| K, Pose, k1,k2 frei, drei Starts³ | 1,026–1,182 | 1,094–1,113 | 1,078–1,151 |

² Referenzwert auf allen Messpunkten; hier keine neu geschätzten Parameter. ³ Null Skew, fx/fy/cx/cy frei, sechs Poseparameter, zwei radiale Terme, keine tangentiale Verzeichnung.

Für H+k1 liegen Trainings-RMS bei **1,013/1,134/1,055 mm**, die Tests auf Bild 09/18 bei **1,029/1,119/1,070 mm**. Die dort unabhängig neu gefitteten Abbildungen ändern sich im RMS um höchstens **0,056 mm** auf Boardstützpunkten. k1 ist auf Bild 00 **0,1264/0,1097/0,1206**, bei Normierung auf 640 px; auf den historischen Referenzen **0,1214/0,1081/0,1219**. Ähnliche Vorzeichen und Größenordnungen über alle Kameras und beide Zeitstände stützen einen realen radialen Beitrag. Die positiven Werte beschreiben in dieser Konvention eine nach außen zunehmende Vergrößerung; sie sind keine unabhängig vermessenen Objektivkonstanten.

**Kantenkonvention als Kontrolle:** Nach einem Fit auf Ringmittellinien beträgt die sichtbare Farbbandbreite im Median Triple **9,18–9,34 mm**, Doppel **9,49–9,82 mm**, statt nominal 8 mm. Erhöhte Drähte, perspektivische Verdeckung, Überstrahlung und Farbauftrag können dazu beitragen; ihre Anteile sind nicht getrennt messbar. Bei voller Bindung aller vier Farbgrenzen bleibt deshalb ein systematischer Innen-/Außenversatz von ungefähr ±0,6–0,9 mm. Das ist kein Beweis weiterer Linsenverzeichnung.

Ein alternativer Fit auf **Mittellinien beider Farbringe plus Sektorübergängen** ergibt CV-RMS H **0,902/0,969/0,999**, H+k1 **0,710/0,841/0,684 mm**; k1 **0,1049/0,0852/0,1004**. Diese CV misst andere, weniger von der Bandbreite abhängige Beobachtungen und ist kein direkter Genauigkeitsvergleich mit der Tabelle. Sie stützt dasselbe einfache Modell, zeigt aber eine relevante Abhängigkeit der Koeffizienten von der Kantenkonvention. Für einen nächsten Kalibrierprototyp ist diese Mittellinienvariante vorzuziehen; die absoluten Drahtpositionen bleiben zu prüfen.

Verworfen: k2 verbessert nur S16 geringfügig und ist zwischen Kameras/Bildern weniger stabil; das freie Zentrum wandert im Vollfit auf x≈501–712 px, ohne konsistenten CV-Gewinn. Das Restfeld gewinnt nur bei S20 etwas und verliert bei den anderen Kameras. Beim vollen Kameramodell variieren fx je nach Start etwa **308–440 / 263–335 / 446–552 px**, teilweise bei stark abweichendem fx/fy; ein eindeutiger intrinsischer Fit ist nicht belegt. Ein einzelnes ideales Ebenen-H liefert nur die zwei Bedingungen `r1·r2=0` und `|r1|=|r2|`. Das Werkzeug konstruiert für jede Kamera mehrere verschiedene K/Pose-Lösungen derselben unverzeichneten Ebene. Verzeichnete Kanten können zusätzliche Information geben, hier konkurriert sie mit den sichtbaren Kantenfehlern. Für belastbare K/Pose wären unabhängige Intrinsikdaten bzw. mehrere geneigte Zielansichten nötig.

## Replay: Geometrie gegen Spitzenortung

Alle 45 Aufnahmen; Abstandsmedian über **117 Kamerapaare** bei identischen Detektorpixeln. `spread_mm` der Fusion ist bei `uneinig` oft nur der Abstand einer ausgewählten Einzelkamera zu sich selbst und deshalb kein brauchbares Gesamtmaß.

| Geometrie | SICHER | uneinig | medianer Spitzenpaarabstand mm |
|---|---:|---:|---:|
| Original | **4** | **24** | **14,46** |
| Historische Referenz, H neu + Lagekorrektur | 0 | 27 | 11,93 |
| Historische Referenz, H+k1 + Lagekorrektur | 0 | 24 | 11,66 |
| Historische Referenz, H+k1+k2 + Lagekorrektur | 0 | 26 | 11,63 |
| November H+k1, übertragen | 1 | 23 | 11,94 |
| Historische Mittellinien H+k1 + Lagekorrektur | 0 | 26 | 11,75 |
| November Mittellinien H+k1, übertragen | 0 | 25 | 11,99 |

Bei vollständigem Neulauf von `observe_camera` mit dem historischen H+k1-Modell bleiben **0 SICHER/24 uneinig**, Paarmedian **12,61 mm**. Der Unterschied zum festen Pixelversuch stammt aus der geometrieabhängigen Wahl des plausiblen Endes; gefunden werden weiterhin dieselben Strukturen. Der Mittellinien-Neulauf ergibt **0/26**, Median **12,25 mm**. Die Referenzvariante H+k1 liefert als übrige Gründe `zu_wenig_kameras=11`, `streuung=7`, `mehrdeutig=3`.

Die diagnostische Zerlegung verwendet nur die **36 Würfe mit drei gefundenen Achsen**: zwei Geraden schneiden sich konstruktionsbedingt ohne Restfehler und wären als Beleg ungeeignet.

| Konsistenzmaß, Median / P90 mm | Original | historisches H+k1 |
|---|---:|---:|
| Abstand der gemeldeten Spitzen zwischen Kameras | 14,99 / 123,11 | 12,56 / 118,68 |
| Querabstand der Achsen zum gemeinsamen Dreifachschnitt | 1,38 / 5,81 | **0,64 / 4,55** |
| Längsabstand des nächstliegenden Endes zum Achsenschnitt | 5,39 / 90,39 | **4,86 / 86,74** |

Die reine Geometriekorrektur verschiebt gemeldete Spitzen über alle 126 Beobachtungen im Median **2,34 mm**, P90 **4,04 mm**. Das ist relevant, erklärt aber die großen längsgerichteten Endpunktfehler nicht. Bei neun weiteren Würfen scheitert je eine Kamera bereits mit `nicht_laenglich` (S15/S20/S16: 4/3/2); eine Linsenkorrektur repariert diese Bildsegmentierung nicht. Insgesamt werden 126/135 Beobachtungen gefunden, sieben als mehrdeutig, drei mit unbekannter Textur, keine als `tip_ambiguous` markiert.

**Visuelle Stichprobe, keine Ground Truth:** `audit_00.jpg` zeigt für Aufnahme `2026-10-24/011329_613308` die S15-Achse nur auf Flight/oberem Schaft; der gemeldete Endpunkt liegt bei **(719,75;146,89) px**, sichtbar oberhalb des tatsächlichen Schaftendes. Sein nächstes Achsenende liegt **112,3 mm** vom Dreikamera-Schnitt entfernt (S16 9,5; S20 2,9 mm). `audit_01.jpg` und `audit_10.jpg` zeigen weitere verkürzte bzw. verworfene Strukturen. Magenta markiert den Konsistenzschnitt, **keine wahre Eintrittsposition**.

Der Code erklärt diesen Mechanismus: Differenzschwelle 25, 5×5-Schließen, Auswahl **nur der größten Zusammenhangskomponente**, danach PCA/Abschnittsfit und Endpunkte aus `t.min()/t.max()`. Eine vom Flight getrennte dünne Spitze fehlt im Fit; ein Schatten-/Restpixel kann das Extrem verschieben. Die Fusion verlangt zusätzlich einen Endpunktabstand ≤6 mm und für SICHER drei Kameras mit ≤3 mm Streuung. Ein passender Achsenschnitt allein reicht bewusst nicht.

Empfindlichkeitskontrolle bei unveränderten Bildern und unveränderter Geometrie: Schwelle 15 bzw. 35 statt 25 verändert die Detektionsentscheidung bei **18/135 bzw. 14/135** Kamerabildern. Bei beidseitig erfolgreicher Detektion verschiebt sich die gemeldete Spitze im Median **5,92 bzw. 3,37 mm**; die stärker geänderte der beiden Achsenendlagen um **10,60 bzw. 5,00 mm** (115 bzw. 112 Vergleiche). Das zweite Maß umfasst auch das Flightende; beide Maße enthalten Komponenten-/Endwechsel und sind keine gemessenen Fehler gegen Ground Truth. Eine Schwellenänderung ist daher keine belegte Reparatur.

**Parallaxe:** Homographien gelten für die Brettebene. Ein sichtbarer Punkt an Nadel/Schaft über der Ebene wird kamerabhängig versetzt zurückprojiziert. Gerade Schaftachsen enthalten dagegen im Idealmodell den Eintrittspunkt. Große Längsfehler bei kleineren Querfehlern passen sowohl zu verkürzten Differenzmasken als auch zu erhöhten sichtbaren Endpunkten. Ohne bekannte Eintrittspositionen, Punkt-Höhen und unabhängige Kameraposen ist keine exakte statistische Aufteilung in Linse/Ortung/Parallaxe möglich. Die Messungen belegen einen dominanten Endpunkt-/Objektanteil, keine vollständige Varianzzerlegung. Auch der Neulauf fittet Achsen weiterhin im Rohbild; ein Fit auf optisch entzerrten Schaftpixeln wurde nicht untersucht. Nächster Erkennungsschritt: dünnen Schaft bis zum Boardübergang prüfen und mehrere Komponenten/Verdeckungen berücksichtigen; Sicherheitsregeln nicht allein zur Erhöhung der Quote lockern.

## Laufzeit

Intel Core i3-10100 @3,60 GHz, vorhandene Windows-Python-Umgebung; OpenCV auf einen Thread begrenzt, keine GPU. Prototyp, sieben Wiederholungsblöcke nach Aufwärmen, Median, S16 H+k1:

| Operation | Zeit |
|---|---:|
| `to_image`, ein Punkt | 40,2 µs |
| `to_board`, ein Punkt, zwölf Newton-Schritte | 256,4 µs |
| `to_image` / `to_board`, 200 Punkte als Batch | 55,0 / 376,6 µs |
| `observe_camera`, Original, je 1280×720-Bildpaar | ca. 11 ms |
| drei Kameras einschließlich Fusion/Konsistenzdiagnostik, H+k1-Neulauf | 34,7 ms; P90 41,2 ms |

Die Mittellinienvariante nutzt denselben Projektionscode. Nur benötigte Punkte werden umgerechnet; eine vollständige Bildentzerrung ist hierfür nicht nötig. Messwerte stehen in `summary.json` und `diagnostics.json`; Bildlesen, Lage-Registrierung und Offline-Fits sind nicht in der Detektionszeit enthalten. Keine Garantie eines Live-Durchsatzes mit USB-Kameras. Rundlaufprüfungen auf Boardstützpunkten liegen unter 10⁻⁷ mm, die radiale Ableitung ist im Bildbereich positiv. Ein synthetischer Kontrollfit gewinnt bekanntes k1=0,08 für alle Kameras innerhalb 10⁻⁵ zurück; das prüft die Numerik, nicht die reale Kalibrierung.

## Konkreter Vorschlag für PK-10b

**Projektionsmodell:** `u = H_u(board_mm)`, `v=u-c`, `r²=v·v/s²`, `pixel=c+v(1+k1 r²+k2 r⁴)`. Zunächst **k2=0**, c=(640,360) px, s=640 px; H und k1 gemeinsam fitten. Kein volles K und kein Restfeld. Kandidaten wurden aus Ringmittellinien/Sektorübergängen reproduzierbar erzeugt; ihre Felder sind ein Vorschlag und werden vom heutigen Loader noch nicht verwendet.

Rückwärtskompatibles Dateischema: Das bestehende `homography` bleibt als Legacy-Näherung erhalten; die neue Vorwärtsabbildung liegt vollständig in einem optionalen Block:

```json
{
  "schema_version": 2,
  "homography": "unveränderte bisherige 3x3-Matrix",
  "projection": {
    "model": "homography_radial_v1",
    "homography_undistorted": "neu gefittete 3x3-Matrix",
    "center_px": [640.0, 360.0],
    "scale_px": 640.0,
    "k1": "kameraspezifischer Fitwert",
    "k2": 0.0
  }
}
```

Im echten Kandidaten stehen numerische Arrays/Zahlen. `camera_id`, `image_size`, Legacy-Klickpunkte/Datum bleiben lesbar. Zusätzliche Provenienz: Modellhash, Bildhash, Fitprotokoll, Boardgeometrie und CV-Ergebnis. **Alte reine Homographie-Dateien behalten exakt ihr Verhalten.** Ein unbekannter Projektionsmodellname muss im neuen Loader einen Fehler auslösen; kein stilles Ignorieren. `undistorted=false` bleibt für rohe Eingabebilder richtig. Ältere Leser verwenden nur die bekannte Näherung; sie müssen bei einer späteren Migration als solche erkennbar bleiben.

- `CameraCalibration.to_image`: optional H_u und anschließend radiale Vorwärtsabbildung.
- `to_board`: radiale Abbildung kontrolliert invertieren, danach H_u⁻¹. Inverse Matrix zwischenspeichern; Iterationsabbruch nach Residuum, endliche Werte, monotone Ableitung und gültigen Bildbereich prüfen. Punkte außerhalb der vermessenen Boardfläche besitzen keine belegte Genauigkeit.
- `mm_per_px`: geometrisches Mittel aus dem **gesamten** Jacobian. Mit `f=1+k1 r²+k2 r⁴` gilt `J_D=f I+(2k1+4k2 r²) vvᵀ/s²`; `J=J_D J_H`, Ergebnis `1/sqrt(abs(det(J)))`. Nur der H-Anteil wäre falsch. Detection und alle Geometrieproben müssen dieselben Methoden verwenden.
- Baseline: bisheriger Hash bindet nur H. Neues vollständiges Modell einschließlich c/s/k1/k2/H_u, Bildgröße und Geometriekonvention binden. Bei Modellwechsel Baseline neu auf passender Referenz erzeugen, bestehende nicht übernehmen. Reine H-Dateien dürfen ihre bisherige Bindung behalten. Die aktuelle 1,5-mm-Driftschwelle wird hier nicht neu validiert oder verschärft.
- Session-Drift: `corr_raw @ H_u` ist mit Verzeichnung nicht korrekt. SIFT darf rohe Deskriptoren liefern; **Merkmalskoordinaten vor dem Homographie-Fit entzerren**, dann `D(C_u H_u(board))`, invers `H_u⁻¹ C_u⁻¹ D⁻¹(pixel)`. `SessionCalibration` muss Korrekturdomäne und vollständige Abbildung tragen. Maske und maximale Drift weiterhin im rohen Bild über vollständig projizierte Stützpunkte bewerten. RANSAC-Pixelschwelle in ihrer Domäne ausdrücklich definieren. Korrektur bleibt nur im Speicher.

Die drei reviewfähigen Kandidaten liegen unter `.local/pk10/run1/candidates/<Kamera>/board.pk10.json`, bewusst mit anderem Namen. Nicht automatisch aktivieren: Ring-/Drahtmitten und absolute Trefferlage sind noch nicht unabhängig vermessen. Die Verbesserung des Geometriemodells kann separat umgesetzt werden; sie ist keine Lösung für die niedrige Replay-Sicherheitsquote.

## Reproduzieren und Grenzen

Im Worktree, PowerShell, vorhandene Abhängigkeiten numpy/OpenCV/Standardbibliothek:

```powershell
$py = 'C:\Users\Darts\Projects\CustomDartSoftware\vision\.venv\Scripts\python.exe'
$env:PYTHONPATH = (Join-Path (Get-Location) 'vision\src')
& $py vision/tools/pk10_analyse.py --data ..\.. --out .local/pk10/run1
& $py vision/tools/pk10_diagnostics.py --data ..\.. --out .local/pk10/run1
& $py vision/tools/pk10_tables.py --data ..\.. --out .local/pk10/run1
$env:LOCALDARTS_TEST_DATA = (Resolve-Path ..\..).Path
& $py -m pytest vision/tests/test_detection_replay.py -q --basetemp=.local/pk10/pytest-replay-neu
```

Bestehender Replay-Test: **2 bestanden**, Originalzählung 4 SICHER/41 UNSICHER/0 KEIN_TREFFER. Ein erster Testlauf scheiterte nur an einem nicht zugänglichen systemweiten pytest-Tempverzeichnis; mit lokalem `--basetemp` erfolgreich. Analyseoutputs liegen ausschließlich git-ignoriert im Worktree. `manifest_all.json` enthält SHA-256 der 379 Quelldateien; `tables_summary.json` die numerischen Kontrollen. `geometry.json`, `diagnostics.json`, `replay_registered.json`, `observations.json`, `recording_motion.json` und CSVs erlauben die Nachprüfung ohne Berichtsrundung. Overlay-Stichproben `audit_00/01/02/10/20/30.jpg` sind Diagnosebilder. Kein Fremdcode wurde gelesen oder übernommen.

Offen bleiben absolute Eintrittspositionen, die Höhe der tatsächlich erkannten Endpunkte, die physische Drahtmittenkonvention, eine unabhängige Intrinsikmessung und Tages-/Montagestabilität. Die kleine Wiederholstreuung desselben Leerbildblocks ist keine absolute Genauigkeit. Rekonstruktion der Kamera-/Boardbewegung und die beste produktive Spitzenortung benötigen zusätzliche kontrollierte Daten; die vorhandenen Fremdlabels können sie nicht ersetzen.
