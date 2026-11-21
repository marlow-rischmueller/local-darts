# PK-16k – Kameraausfall im Live-Worker

## Runde 10: Band bei Einzelsicht-K/unsicherer Spitze nicht an `t` verankert (E-59, Review ausstehend)

Letzte gezielte Runde nach Review 6 (Abbruchregel E-56/E-59). Keine Eigenfreigabe.
Geändert ist nur die Regel-B-Bandprüfung (`_band_coordinates`/`_band_explains`)
und das Merkmal `_KnownDart.tip_uncertain`, das `_remember` bei der Buchung setzt.

**Review 6 HOCH 1 (Einzelsicht-Vervollständigung bucht doppelt):** Regel B nahm an,
dass die projizierte K-Spitze `t` die wahre Spitze ist. Bei einem nur in einer
Kamera gebuchten K ist `t` aber das sichtbare Ende eines Teilstücks (Spitze
verdeckt) oder bei `tip_ambiguous` womöglich das falsche Ende. Die spätere
Vervollständigung lag dann längs vor `t` (along −25 bis −47 px < −8 px) und galt
als UNABH.

Kriterium „unsicher verankert“ (aus vorhandenem Code, keine neue Schwelle):

- **einzige Sicht:** K wurde mit genau einer Achsensicht gebucht oder hat nur eine
  Achse. Das gleiche Kriterium nutzt Regel B bereits für SPAET
  (`machine.py`, „Bei einer Einzelsicht sind beide Enden mögliche Spitzen“,
  `len(known.axes_mm) == 1`).
- **unsichere Spitze:** Eine gebuchte Sicht hatte `CameraObservation.tip_ambiguous`
  („Spitzenende unklar“, `observe.py`). Die Fusion behandelt solche Enden bereits
  als unbestimmt (`fuse._ends`, `_orientations`).

Für solche K erklärt das Band eine Sicht, wenn sie quer ≤ `width` zur K-Geraden
liegt und **die Vereinigung aus gebuchter und neuer Achse längs in ein Intervall
der Länge L_max passt**, in beide Richtungen (L_max wie bisher an der Achsenmitte
der gebuchten Sicht). Die bisherige verankerte Prüfung bleibt hinreichend. Sie
kann also nur zusätzlich sperren, nie eine Buchung öffnen; die Abweichung um
höchstens `tip_window_px` an der Spitze erzeugt keine neue Buchung. Für K mit
≥ 2 Sichten und sicherer Spitze bleibt die Geometrie aus Runde 9 exakt
unverändert. Folge nach P-B2: Ein echter Folgedart kollinear vor der Spitze
innerhalb L_max, in nur einer Kamera sichtbar, ist der Zwilling der
Vervollständigung und sperrt (P1).

**Review 6 NIEDRIG 2 (Fehler öffnet Buchung):** Ist das Band nicht berechenbar
(`CalibrationError`, nicht endliche Werte, unbestimmte K-Gerade, fehlende
Kandidatenachse), gilt die Sicht als erklärt, also nicht unabhängig
(MEHRDEUTIG → P1-Sperre). Im P-B1-Prüfband führt dasselbe zu
`nahe_gebuchtem_dart`. Die Diagnose zeigt `comparisons[].error`
(z. B. `kalibrierung`) sowie additiv `booked` und `anchored`.

**Review 6 MITTEL 1 (Bildrand, symmetrische Verbreiterung) bleibt unverändert**
(Managerentscheidung E-59). Das ist eine dokumentierte Grenze: Eine am Bildrand
abgeschnittene K-Sicht macht symmetrisches Wachstum einseitig. Review 6 misst
mit `probe2.py edge` **20/68 Doppelbuchungen in R9** (Spitze bei x = 16/240/246/252
bzw. y = 2/4/6/10 px), gegenüber 68/68 in R8; Review 7 misst mit R10 **8/68** (Spitze bei x = 16/240/252).
Das ist also keine Regression.
Die Zweitbuchung ist UNSICHER mit `nahe_gebuchtem_dart`.

### Generatorfamilie „Vervollständigung Einzelsicht“ (SIMULIERT)

`pk16k_band_cases.solo_completion_specs()`, Test
`test_pk16k_band_solo_completion.py` (A-Phase 7/30, beide Feed-Pfade):

- 48 Fälle „derselbe Dart“: K nur in S15, S16 oder S20, Intervall (.25,.75),
  (.5,1), (.3,1), (.15,1) bzw. Spitzenstück (0,f) mit f = .3–.6. Danach wird
  dieselbe Kamera voll, mit und ohne späte Sichten. Erwartung aus der Physik:
  nie eine zweite Buchung.
- 10 Kontrollen „echter Folgedart“: 40 mm entfernt in allen Kameras,
  25 px quer zur K-Geraden in einer Kamera, kollinear mit Vereinigung > L_max
  (S15/S20) → gebucht; kollinear vor der Spitze innerhalb L_max in einer
  Kamera → P-B2-Sperre.
- Rot auf R9 `9feeb01`: **80 Doppelbuchungen in 192 Läufen** der 48 Fälle.
  Das entspricht Review 6: `solo` 48/96 und `shortsolo` 32/96. Dazu kommt die
  P-B2-Kontrolle S15 (4 Läufe gebucht statt gesperrt).
- Grün auf R10: 232/232. Die Kontrollen bleiben gebucht.
- Fehlerpfad: `test_band_error_is_not_independent` erzwingt `CalibrationError`
  in der Bandprüfung. Auf R9 wird gebucht (4/4 rot), auf R10 wird gesperrt (4/4).

### Geänderte Bestandstests Runde 10

`test_pk16k_band_review.py`:

- `test_pure_band_limits_and_orientation`: Der Prüf-K erhält eine zweite Sicht
  (S15). Damit gilt die verankerte R9-Geometrie. Alle neun Erwartungen bleiben
  unverändert. Mit nur einer Sicht wäre der Fall jetzt per Definition
  unverankert.
- `test_degenerate_and_missing_axes_are_unexplained` heißt jetzt
  `…_are_not_independent`. Eine degenerierte K-Achse bzw. eine fehlende
  Kandidatenachse gilt nach Review 6 NIEDRIG 2 als **erklärt (Sperre)**. Ohne
  K-Sicht in der Kamera ist das Band weiterhin nicht anwendbar.
- Neu ist `test_unanchored_band_for_single_view_or_uncertain_tip` mit
  Grenzwerten der Vereinigung (180 px beidseitig, quer 3 px) sowie dem
  Gegenfall „zwei Sichten, sichere Spitze → verankert“.
- Auf R9 schlagen in dieser Datei 10 Fälle fehl, auf R10 laufen alle 50.

### Regression Runde 9 → Runde 10 (Vorgabe band3+solo6, SIMULIERT)

Gleiches Messskript wie in R9 (`.local/pk16k-r9/measure.py`, Kopie in
`.local/pk16k-r10/`): A-Phase 7/18/30/50 × beide Feed-Pfade, 960 Läufe.
**0 von 960 Läufen ändern ihr Ergebnis.** Die G4-Familien haben ausschließlich
mehrsichtig gebuchte K mit sicherer Spitze, deshalb bleibt die Geometrie dort
unverändert.

| Familie (Läufe) | Doppelt R9 | Doppelt R10 | Fehlsperre R9 | Fehlsperre R10 |
|---|---:|---:|---:|---:|
| Ergänzung (120) | 0 | 0 | 0 | 0 |
| Verbreiterung (96) | 56 | 56 | 0 | 0 |
| Spät (32) | 0 | 0 | 0 | 0 |
| Kombination (64) | 8 | 8 | 0 | 0 |
| Drehung um Spitze (72) | 0 | 0 | 0 | 0 |
| Nah ≤ 4 mm (144) | 0 | 0 | 48 | 48 |
| Mittel 6–12 mm (144) | 0 | 0 | 8 | 8 |
| Andere Neigung (32) | 0 | 0 | 0 | 0 |
| Fern ≥ 25 mm (48) | 0 | 0 | 0 | 0 |
| Axiales Ende (48) | 0 | 0 | 24 | 24 |
| **Neu: Vervollständigung Einzelsicht, derselbe Dart (384)** | **160** | **0** | – | – |
| Neu: echte Folgedarts (80) | 0 | 0 | 8 | 16 |

Die zusätzlichen 8 Sperren bei echten Folgedarts betreffen
`solo-follow-axial-front-S15`. Das ist der kollineare Folgedart innerhalb L_max
vor der Spitze, nur in einer Kamera sichtbar, also der P-B2-Zwilling
(R9: S15 gebucht, S20 gesperrt; R10: beide gesperrt). Dazu kommen
`solo-follow-far40`, `-lateral25` und `-axial-beyond`: 64/64 gebucht.

### Tests Runde 10 (SIMULIERT/REPLAY, keine Freigabe)

Die 19 Dateien liefen einzeln und seriell, mit mindestens 5000 MB freiem
Speicher vor jedem Lauf. Ergebnis: **2150 bestanden, 3 bestehende Drift-XFAIL**
(`test_pk16c_entnahme.py`), keine Skips.

| Datei | bestanden |
|---|---:|
| `test_pk16k_band_safety.py` | 156 |
| `test_pk16k_band_availability.py` | 208 |
| `test_pk16k_band_droop.py` | 36 |
| `test_pk16k_band_twins.py` | 44 |
| `test_pk16k_band_grid.py` | 8 |
| `test_pk16k_band_review.py` | 50 |
| `test_pk16k_band_solo_completion.py` (neu) | 236 |
| `test_pk16k_partial_views.py` | 152 |
| `test_pk16k_assignment_invariants.py` | 328 |
| `test_pk16k_camera_outage.py` | 507 |
| `test_pk16k_motion_episodes.py` | 39 |
| `test_pk16k_feed_replay.py` | 8 |
| `test_detection_machine.py` | 89 |
| `test_detection_fuse.py` | 92 |
| `test_live_worker.py` | 57 |
| `test_pk16c_entnahme.py` | 28 (+ 3 XFAIL) |
| `test_detection_empty.py` | 65 |
| `test_pk16c_live_replay.py` (mit Daten) | 2 |
| `test_detection_motion.py` (Echtdatenvertrag) | 45 |

Der Echtdatenvertrag 121/53/32 und LEER 32/32 ist Teil von
`test_detection_motion.py` und unverändert grün. Snapshot-Replay: **244/244**,
Feed-Replay je Pfad **180/180**. Gegenüber den R9-Belegen sind Snapshot und
beide Feed-Pfade in allen 244 Captures identisch; nur die Diagnosefelder
`booked`/`anchored` kommen additiv hinzu. Belege: `.local/pk16k-r10/` im
Hauptprojekt (`runs.jsonl`, `ram.jsonl`, `green-*.txt`, `red-*.txt`,
`regression-r9-vs-r10.md`, `solo-r9/r10.jsonl`, `replay-summary.json`,
`replay-vs-r9.json`). Nicht ausgeführt: Safety-Sweep, App-Suite, Hardware.

**Offene Grenzen:**

- MITTEL 1: am Bildrand 8/68 Doppelbuchungen (R10, Review 7; R9 20/68), siehe oben.
- Die aktiven Zwillingsgrenzen aus G4/E-56 bleiben unverändert: 64
  Doppelbuchungen bei einseitigem Wachstum.
- Ein kollinearer echter Folgedart vor der Spitze eines Einzelsicht-K, der nur
  in einer Kamera sichtbar ist, sperrt nach P-B2. Die Vereinigung mit L_max
  ≈ 180 px ist dabei großzügig gegenüber einer Dartlänge von etwa 100 px im
  Harness.
- Der Harness nutzt für alle Kameras dieselbe Homographie.

## Runde 9: Regel B – Bandkonsistenz (E-56, Review ausstehend)

Diese Regel ersetzt VERVOLLSTÄNDIGUNG und ANWACHSEN aus Runde 8 vollständig.
Die folgenden Runden dokumentieren historische Zwischenstände. Verbindliche
Spezifikation: `.local/reviews/pk16k-design-analyse.md`, G1–G9, insbesondere G2/G6;
Produktentscheidungen P-B1/P-B2 gemäß E-56. Keine Eigenfreigabe.

Für jede Kandidatensicht und jeden gebuchten Dart K gilt in dieser Reihenfolge:

1. **SPAET:** Kamera bei K ungebucht und R7/R8-Verträglichkeit erfüllt.
2. **WACKELN:** K verliert ausschließlich in dieser Kamera Fläche und `_matches` gilt.
3. **BAND:** Beide Achsenenden liegen im endlichen Bildband von K.
4. **UNABH:** Keine Erklärung durch irgendeinen K. Bereits eine solche Sicht
   öffnet den normalen Buchungspfad.

Das Band beginnt an der projizierten K-Spitze `t`. Seine Richtung zeigt von `t`
zum weiter entfernten Ende der gebuchten K-Achse. Quer gilt `across ≤ width`,
längs `−tip_window_px ≤ along ≤ L_max`. **L_max wird an der Achsenmitte der
gebuchten Sicht** mit `_dart_length_px` bestimmt (physische Höchstlänge 180 mm),
niemals invers an der extrapolierten Spitze. Die Kalibrierung prüft ihre
Projektionsdomäne; ungültige Geometrie liefert keine BAND-Erklärung.
Die Prüfung ist pur, ohne Bewegungs- oder Ergänzungshistorie. Zeitvalidierung,
Ruhebarriere, Entnahme und Feldbestimmung bleiben wie zuvor.

Sind sämtliche Kandidatensichten erklärt, bleibt **P1** unverändert:
`GESPERRT/UNBEKANNT`, Grund `kamera_zuordnung_unklar`, bis LEER/Reset/manuell.
Damit sperren insbesondere Review 5 HOCH 1 (beidseitige Ergänzung), HOCH 2
(Einzelsicht-K plus spätere Sichten und symmetrisches Wachstum) sowie N4
**symmetrisch**. Die zusätzlichen dichten Verdeckungssperren aus Runde 8 entfallen:
Regel B erwartet wieder **2/20** statt 18/20 pro Rasterzeile.

### Konfiguration und Sicherheitsinvariante P-B1

Die bestehende Konfigurationsklasse heißt im Code `MachineConfig`.

| Parameter | Vorgabe | Bedeutung |
|---|---:|---|
| `assignment_band_px` | 3.0 px | Grundband: Leertoleranz 2 + Achsfehler 1 px |
| `assignment_band_solo_px` | 6.0 px | Breite bei genau einer gefundenen Kandidatensicht mit Pixelachse |
| `assignment_band_review_px` | 6.0 px | Unabhängiges Prüfband für P-B1 |

Alle Breiten müssen endlich und > 0 sein; nur `assignment_band_solo_px` erlaubt
`None` (dann gilt das Grundband, Vergleichsvariante „band3“).

**Ein gebuchter Kandidat mit genau einer Achsensicht oder mit irgendeiner Sicht
im Prüfband eines gebuchten K wird nie SICHER.** Die Maschine stuft unmittelbar
vor Meldung/Speicherung an genau einer Stelle auf höchstens `UNSICHER` ab und
ergänzt `FusedDart.review_flags`: `einzelsicht` bzw. `nahe_gebuchtem_dart`.
Vorhandene Gründe/Flags und E-40a bleiben erhalten; Spitze, Feld, verwendete
Kameras und Fehlerbudgets werden dafür nicht geändert. Der Worker reicht die
Entscheidung weiter, ohne zweite Qualitätslogik.

### Additive Diagnose und Zwillingsgrenze

Worker-Protokoll unverändert, nur additive Diagnose:

- Treffer: `debug.assignment` und vorhandenes `debug.review_flags`.
- P1-Sperre: `debug.assignment` neben dem unveränderten `evidence`.
  Seit PK-19c (E-51) archiviert der Worker diese Diagnose zusätzlich in einer Capture (`detection.debug.assignment`,
  höchstens eine je Sperrepisode, höchstens 100 je Lauf); Details `PK-19a-bestaetigungsmodus.md` §2.
- `assignment.views[camera_id]` enthält `class` (SPAET/WACKELN/BAND/UNABH) und
  `comparisons` mit K-Index, Klasse, maximalem `across`, Intervall `along` und
  `limit`. Bei ungebuchter/ungültiger Achse sind Abstände `null`.

Das ermöglicht E-48-Zählung je Kamera. Die App-Schnittstelle braucht keine
Umstellung. Es wird keine reale Sperrquote aus Simulationen abgeleitet.

**Ehrliche Grenze nach G5:** Einseitige Erscheinungsänderung kann dieselbe
Bildinformation liefern wie ein paralleler Folgedart. Bei 6 px Dartbreite liegen
die neuen Achsen im Harness bei etwa 4,5/5,3/6,6 px Querabstand für Wachstum
um 2/3/5 px. Das 6-px-Einzelsichtband sperrt die ersten beiden Fälle und ebenso
deren echte Einzelsicht-Folgedarts. `widen-one5-S15` liegt weiterhin außerhalb;
es bleibt zusätzlich zu Mehrsicht-`widen-one*` und `combo-complete+widen-one`
eine **aktive Doppelbuchungsgrenze**. P-B1 kennzeichnet die gebuchte Einzelsicht
immer als prüfbedürftig. Auch Mehrsicht-Wachstum bleibt bei Grundbreite 3 px
teilweise ununterscheidbar von echten nahen Folgedarts; ein Review-Flag beweist
keine physische Dartanzahl.

Umgekehrt sperren echte Folgedarts axial am Schaftende in nur einer Kamera
(Review 5 MITTEL, Zwilling „verkürzte Sicht wird voll“). Mit solo=6 kommen die
in G4 benannten nahen Einzelsicht-Fälle bis etwa 6 mm hinzu. Bei verschmolzenen
2-mm-x-Folgedarts entsteht teilweise gar kein Kandidat; diese Detektionsgrenze
bleibt gesondert ausgewiesen. Andere Neigung und ferne Folgedarts bleiben
verfügbar. Die Harness-Kameras teilen dieselbe Homographie; die geometrische
Argumentation für verschiedene reale Kameraposen ist kein Hardwarebeleg.

Die festen Generatoren liegen in `vision/tests/pk16k_band_cases.py`; aktive
parametrisierte Tests prüfen jede Spezifikation bei A-Phase 7/30 über beide
Feed-Pfade. Alle verbleibenden Wachstumsausnahmen haben unabhängig gezeichnete
parallele Zwillingspartner; zusätzlich wird das axiale Paar aus `probe_twins.py`
geprüft. N4 symmetrisch ist invertiert; I13 `second_solo` bleibt gesperrt.
P-B1-Tests erzwingen auch einen SICHER-Eingang aus der Fusion und prüfen die
Abstufung im echten Worker-Ausgang samt unveränderter Feldbestimmung.

Hardware-Prüfpunkt PK-19 K, erst nach Bereitschaft: g_max und Fläche einseitiger
Silhouettenänderungen bei ruhenden Darts je Kamera über zehn Minuten messen,
symmetrische/einseitige Änderungen ≥ `min_area_px` zählen und halbe Schaft-/
Barrelbreite erfassen; gegebenenfalls feste Belichtung prüfen. Jede P1-Sperre
weiter nach E-48 zählen und belegen. 3D-Pose bleibt ein eigenes Folgepaket.

### Tests Runde 9 (SIMULIERT/REPLAY, keine Freigabe)

21 Dateien einzeln geprüft: **2039 bestanden, 3 bestehende Drift-XFAIL**,
keine verbleibenden Skips. Die 493 neuen Tests umfassen Generatoren (A-Phase
7/30, beide Pfade), Zwillinge, P-B1/Geometrie/Diagnose und das dichte Raster.
Jede neue Testdatei läuft unter zwei Minuten (längste: Verfügbarkeit 63,94 s).
N4 symmetrisch ist die einzige geänderte bestehende Erwartung (8 Fälle);
I13 `second_solo` und alle anderen Bestandsassertions bleiben erhalten.

Gültige Rotbelege auf `470a64e`: Sicherheit 36 rot/120 grün, Verfügbarkeit
20/188, P-B1/Geometrie 32/0, N4 8/0, Zwillinge 4/40. Das neue Raster scheitert
zusätzlich 8/8 auf dem unveränderten R8-Git-Blob, unter Regel B 8/8 grün:
jeweils 2/20 gesperrt und 18/20 gebucht, beide Pfade und 0/0,2 s Versatz.
Ein Fehler in der neuen Mittellücken-Sperrerwartung wurde vor der Implementierung
gemäß G4 korrigiert; beide Rotprotokolle bleiben erhalten.

Alter Dauerstromvertrag je Pfad: **121/121 RUHE, 32/32 Erstwürfe,
53/53 Folgeplatzierungen mit genau einem Treffer, LEER 32/32**. Die bisherigen
Invarianten, Ausfallmatrix, Bewegung, Entnahme, Leerprüfung, Worker und E-40a
sind unverändert grün. Belege: `.local/pk16k-r9/` im Hauptprojekt,
insbesondere `runs.jsonl`, `ram.jsonl`, `red-proof.json`, `test-summary.json`.
Keine volle Vision-Suite und kein Safety-Sweep; keine Hardware/Holdouts.

Snapshot-Replay: **244/244** Captures aus sieben Sitzungen stimmen in allen
bisherigen Erkennungsfeldern überein; neue Sichtdiagnose und je zweimal
`einzelsicht`/`nahe_gebuchtem_dart` sind separat ausgewiesen. Keine
Qualitätsabstufung auf diesen Daten (bereits UNSICHER); kein Verlust von SICHER.
Feed-Replay je Pfad: 244 Captures, **180/180 After-Treffer**, keine Before-
Treffer, Mehrfachmeldungen, Sperren, fehlenden Einzelzeiten oder Feld-/Positions-/
Qualitätsabweichungen zum Snapshot. Quellen und Kalibrierprüfungen unverändert.
Beleg: `replay-summary.json`. Dies ist weiterhin Modellreplay gepaarter Captures,
kein Nachweis echter Einschlagdynamik oder Kamera-/Treiberlatenz.

### Regressionstabelle Runde 9

Neu gemessen: je Spezifikation A-Phase 7/18/30/50 × beide Feed-Pfade.
R8 aus dem unveränderten Git-Blob `470a64e`, Bandvarianten aus `vision/src`.
Alle **2400 Einzelläufe** (einschließlich Nachsacken) stimmen in Trefferanzahl
und Ergebnis mit den G4-Belegen überein: **0 Abweichungen**. Keine Erwartung
an Messwerte angepasst. `regression-summary.json`, `measure-*.jsonl`.

| Familie / Metrik (Läufe) | R8 | band3, solo=None | band3+solo6, Vorgabe |
|---|---:|---:|---:|
| Ergänzung / Doppelbuchungen (120) | 16 | 0 | 0 |
| Verbreiterung / Doppelbuchungen (96) | 64 | 72 | 56 |
| Spät / Doppelbuchungen (32) | 0 | 0 | 0 |
| Kombination / Doppelbuchungen (64) | 40 | 8 | 8 |
| **Doppelbuchungen gesamt (312)** | **120** | **80** | **64** |
| Nah ≤4 mm / Fehlsperren (144) | 40 | 0 | 48 |
| Mittel 6–12 mm / Fehlsperren (144) | 40 | 0 | 8 |
| Andere Neigung / Fehlsperren (32) | 0 | 0 | 0 |
| Fern ≥25 mm / Fehlsperren (48) | 0 | 0 | 0 |
| Axiales Ende, inkl. Kontrollen / Fehlsperren (48) | 24 | 24 | 24 |
| **Fehlsperren gesamt (416)** | **104** | **24** | **80** |
| Zusätzlich ohne Kandidaten verpasst (in „nah“ enthalten) | 16 | 16 | 16 |

Verlorene echte Folgewürfe einschließlich Fehlsperren: 120/40/96 von 416.
Nachsacken (72 je Variante): stets 0 Doppelbuchungen, 56 ok und 16 Sperren.
Bei Vorgabe stammen die 64 Doppelbuchungen aus Mehrsicht-`widen-one*` (48),
`combo-complete+widen-one` (8) und `widen-one5-S15` (8). Letzteres ergänzt die
verkürzte Ausnahmenliste im Auftrag, folgt aber unverändert aus G4/E-56 und
der vorgegebenen 6-px-Schwelle; kein zusätzlicher Schwellenumbau.

## Runde 8: Teilsicht-Vervollständigung (Review 4, N1–N5)

**Offene Verfügbarkeitsregression:** Die vorgeschriebene N2-Regel erhöht im
dichten Verdeckungsraster beide Gruppen von 2/20 auf 18/20 Sperren; der
Referenzprototyp `extend_solo` bestätigt das. 128 zusätzliche Sperren im
960er-Raster, nicht alle bisherigen Verfügbarkeitsziele erfüllt. Keine weitere
Regeländerung vorgenommen; Managerentscheidung zu N2 und Review ausstehend.

Basis `b92118f`, uncommittet; unabhängiges Review ausstehend. Die Regel aus
Runde 7 wird ausschließlich gemäß Nachtrag N2 ergänzt. Eine gebuchte Achse
belegt keine vollständige Silhouette. Für eine bereits gebuchte Kamera muss
die neue Sicht weiterhin `_matches(K, c, O_c)` erfüllen. Ihre beiden Enden
werden auf Ks gebuchte Pixelachse projiziert:

- **VERVOLLSTÄNDIGUNG:** Querabstand, axiale Überlappung und Intervalllücke
  jeweils höchstens `wobble_corridor_px` (15 px), an beiden Achsenenden.
- **ANWACHSEN:** Querabstand und Lücke höchstens 15 px; K hat mindestens zwei
  gebuchte Sichten. In keiner anderen gebuchten Kamera darf eine Komponente
  von mindestens `noise_area_px` (20 px) aus `added` an Ks dilatierter Maske
  oder Achskorridor entstehen. Einzelsicht-K ist ausdrücklich ausgeschlossen.

Keine neue Schwelle, Wartefrist oder Bewegungsregel. Beide Feed-Pfade nutzen
dieselbe Entscheidung. Eine unabhängige Sicht öffnet weiterhin den normalen
Buchungspfad; vollständig erklärte Kandidaten bleiben nach E-48 **P1**-gesperrt.
I11–I14 in `vision/tests/test_pk16k_partial_views.py` sichern beide Seiten
der Teilsicht, eine/zwei Kameras, 0,7/1,8/3/5 s, Worker → Bridge → SQLite samt
Wiederherstellung, einseitiges Anwachsen, Einzelsicht-K, echte Folgedarts,
Glanzlicht und gemeinsames Absinken. Nahe Folgedarts (2/3/4 mm, andere Neigung)
werden zusätzlich mit/ohne Verdeckung in S16 über beide Feed-Pfade geprüft.

**Aktive Grenze N4:** Seitliches Anwachsen in mindestens zwei gebuchten
Kameras ohne Flächenverlust kann weiterhin einen zweiten `UNSICHER`-Treffer
erzeugen. `test_n4_active_limit_two_camera_growth_currently_books_twice` hält
dieses Verhalten ausdrücklich fest, ohne `xfail`. Ein breites Korridorveto
verhindert diese Buchung, sperrt aber nahe echte Folgedarts (Gegenversuch unter
`.local/pk16k-r8/probe_n4.py`). Dieselbe Bild-/Achsenevidenz kann von einem
nahen zweiten Dart mit Verdeckung in der dritten Kamera stammen. Eine sichere
Trennung mit den vorgegebenen Größen ist damit nicht belegt; kein zusätzliches
Veto übernommen. Das ist ein offenes Doppelbuchungsrisiko, keine Freigabe.

**Hardware-Prüfpunkt PK-19 K, erst nach Bereitschaft:** Bei ruhenden Darts
Wachstum ohne Flächenverlust in mindestens zwei Kameras durch Belichtungs-,
Weißabgleichs- oder Raumlichtänderungen erfassen (Komponenten ≥ `min_area_px`).
Häufigkeit und Capture-Referenzen protokollieren; gegebenenfalls feste
OV9732-Belichtung prüfen bzw. Produktentscheidung vorbereiten. Jede tatsächliche
P1-Sperre gemäß E-48 mit Zeitpunkt, Durchgang/Dart, Ursache, physischem
Folgedart und Aufnahmebeleg zählen; Quote je 100 Darts und dichter Gruppe.

Der Feed-Replay-Adapter verschiebt beim Offsetwechsel die gemeinsame Modellzeit
so weit vorwärts, dass jede Einzelzeit fortschreitet. Relative Quellzeitabstände
bleiben erhalten, innerhalb der Phasen gilt weiterhin 10 Hz. Die 10 → 17/16,8-s-
Reproduktion und 0,4 s Versatz sind aktive Tests, einschließlich Besuchswechsel.
Dies bleibt ein Modellreplay gepaarter Captures, keine echte Daueraufnahme.

### Ergebnisse Runde 8 (SIMULIERT/REPLAY, Review ausstehend)

**1756 grün** (davon 106 unveränderte R7-App-Tests übernommen), 3 bekannte
Drift-XFAIL, 1 optionaler SKIP. 18 Vision-Dateien neu geprüft. I11–I14 einschließlich
SQLite 481/ein Dart nach Wiederherstellung grün; I1–I10 unverändert. Alter Vertrag
beide Pfade: 121/121 RUHE, 32/32 Erstwürfe, 53/53 Folgeplatzierungen je genau ein
Treffer, LEER 32/32. Ausgangsstand: 64 neue Bildtests und 2 Adaptertests rot.
RAM-Minimum 7.755 GiB, höchstens zwei Dateien, Safety-Sweep allein.

N4 aktuell: 8/8 Doppelbuchungen als aktiver Grenztest. Verworfener breiter
Korridorversuch: 8/8 N4 gesperrt, jedoch 12/16 nahe echte Folgedarts gesperrt
(75 %, aktuell 0/16); 2/3/4 mm je mit/ohne S16-Verdeckung betroffen.

960 Rasterläufe; 8 abweichende Zeilen gegenüber R7. **Neue N2-
Verfügbarkeitsregression:** beide dichten Verdeckungsgruppen 2/20 → 18/20
Sperren (128 zusätzliche Sperren im gesamten Raster). K hat nur S15/S16 gebucht,
S16 bleibt unverändert, S15 wird als ANWACHSEN erklärt, S20 als SPÄTE_SICHT.
Der unveränderte Referenzprototyp `extend_solo` zeigt ebenfalls 18/20 Sperren
(20/20 Entscheidungen gleich, `n2-occlusion.json`). N2 wurde nicht eigenmächtig
geändert; unabhängiges Review und Managerentscheidung zur Verfügbarkeit offen.
Nicht alle bisherigen Verfügbarkeitsziele sind damit erfüllt. Werte gelten jeweils
für beide Feed-Pfade und 0/0,2 s Aufnahmeversatz; keine reale Sperrquote.

| Fall (je 20 Punkte) | Sperre | Zwei Treffer | Ohne zweite Meldung/Sperre |
|---|---|---|---|
| Komplementär, zwei neue Sichten, Vorbewegung | 20/20 | 0/20 | 0/20 |
| Komplementär, eine neue Sicht, Vorbewegung | 20/20 | 0/20 | 0/20 |
| Komplementär, zwei neue Sichten, sofort | 20/20 | 0/20 | 0/20 |
| Komplementär, eine neue Sicht, sofort | 20/20 | 0/20 | 0/20 |
| Verdeckung, Fernpunkt, sofort | 0/20 | 20/20 | 0/20 |
| Verdeckung, Fernpunkt, spätere Einzelbewegung | 0/20 | 20/20 | 0/20 |
| Verdeckung, dicht, Vorbewegung | 18/20 | 2/20 | 0/20 |
| Verdeckung, dicht, spätere Einzelbewegung | 18/20 | 2/20 | 0/20 |
| Gebuchte unveränderte Kamera, eine neue Sicht, Vorbewegung | 0/20 | 20/20 | 0/20 |
| Gebuchte unveränderte Kamera, eine neue Sicht, sofort | 0/20 | 20/20 | 0/20 |
| Gebuchte unveränderte Kameras, zwei neue Sichten, Vorbewegung | 0/20 | 20/20 | 0/20 |
| Gebuchte unveränderte Kameras, zwei neue Sichten, sofort | 0/20 | 20/20 | 0/20 |

Latenz E-41: -0.1…+0.4 s zusätzlich; bis 0,3 s Versatz
maximal +0,0 s. Folgewürfe 0.3…0.7 s nach letzter Bewegungsquellzeit.
P1-gesperrte Fälle haben keine automatische Meldelatenz.
Standbild-Replay 244/244 identisch; Feed-Replay je 244 Objekte/180 Wurfauswertungen,
180 After-Treffer, keine Before-/Mehrfachtreffer/Sperren/Abweichungen. Quellen
unverändert. Keine reale Hardwaremessung.

Vollständige Testtabelle und Rotbelege: `.local/reviews/pk16k-impl-8.md` im
Hauptprojekt; Rohbelege im Worktree `.local/pk16k-r8/`.

## Runde 7: Ansatz D und geometrische Zuordnung (E-45/E-47)

Basis `03aa356`, uncommittet, unabhängiges Review ausstehend. Verbindlich ist
die Designanalyse `.local/reviews/pk16k-design-analyse.md`, §§5.1/5.2/5.5/6/7.
Die folgenden älteren Runden beschreiben historische Zwischenstände.

Die Zeitvalidierung und Ruhebarriere bleiben: je Kamera streng fortschreitende
Quellzeiten, Auswertung erst bei `min(t_c) >= last_motion + settle_s`.
Das normale rauschrobuste Bewegungsmaß, Ausfall/Wiederkehr und vorgemerkter Reset
bleiben erhalten. Bewegung entscheidet ausschließlich über Ruhe; Bewegungsgruppen,
Intervalle, Vorbewegungsfreigabe, Ein-Kamera-Veto und Feed/Snapshot-Sonderpfad
sind entfernt. Auch `_last_dart_at` und die nur dafür gespeicherten Kamerazeiten
entfallen. Es gibt keine neue Schwelle und keine zusätzliche Wartefrist.

**Regel E** (`_assignment_ambiguous`) erklärt jede gefundene Kandidatensicht
durch gebuchte Darts: fehlende, geometrisch kompatible K-Sicht = SPÄTE_SICHT;
bereits gebuchte passende Sicht mit verschwundener K-Fläche in genau dieser
Kamera = SPÄTES_EINZELWACKELN; sonst UNABHÄNGIG. Die Kompatibilität verwendet
`close_dart_mm`/`wobble_tip_mm`, Kandidatenspitze und beide Achsenenden sowie
bei Einzelsicht-K beide alten Achsenenden. Schon eine unabhängige Sicht erlaubt
den normalen Buchungspfad; Nähe, Mehrfachstruktur und Mischung begrenzen wie
bisher die Qualität. Die Entscheidung nutzt Basisbild, Endbild und gebuchte
Darts, keine Bewegungshistorie, identisch über `feed`, `feed_timed` und Snapshot.

Alle Sichten erklärt heißt MEHRDEUTIG. `_ambiguous_assignment` kapselt den
vorläufigen **P1**-Ausgang `GESPERRT/kamera_zuordnung_unklar` bis LEER/Reset.
P2 (nicht haftender Hinweis und Schattendart) ist ausdrücklich nicht umgesetzt;
Design-I10 gilt erst bei P2. Aktive P1-Tests sichern stattdessen die Haftung.

**E-44 präzisiert:** Vertrag A aus `88618a8` ist wieder aktiv, einschließlich
HB1 und der sechs Problemzustände, je beide Feed-Pfade. Die ruhigen Burstbilder
modellieren sofortiges Erscheinen in einem lückenlosen 10-Hz-Strom; bei
`feed_timed` bleiben relative Einzelzeiten aus `state.json` erhalten (gemessen
bis 44,54 ms; in der Analyse auf 40 ms gerundet, keine Zeiten gekappt).
Die sechs strikten XFAIL entfallen. Zusätzlich muss jede Erst-/Folgeplatzierung
genau einen Treffer ergeben (32/32 und 53/53); Ziel: 121/121 Ruhe, LEER 32/32.
Vertrag B mit tatsächlichen Archivlücken bleibt separat aktiv: nach Bildausfall
keine automatische Freigabe bei belegtem Board, kein falsches LEER, keine
Entnahmetreffer, jede volle Entnahme LEER, protokolliertes `accept_reference`
als einziger Reset. Keiner der beiden Verträge belegt echte Einschlagdynamik.

**Erwartungsänderungen ausdrücklich:** Die 80 dichten `leading1`-Rasterfälle
mit Rechteck-Vorbewegung und der gemeinsame Satzzeitfall (zusammen 81) erwarten
jetzt MEHRDEUTIG statt zwei Treffer. Das ist ein Rückschritt für diesen
synthetischen Testaufbau: Endbilder enthalten ausschließlich komplementäre
Sichten und sind ohne weitere Information unentscheidbar. Ohne Vorbewegung
sperrte bereits R6. Die übrigen 426 Outage-Erwartungen bleiben unverändert.
Die Tests interner Bewegungsattribute wurden durch beobachtbare Invarianztests
ersetzt; Reset bestätigt dabei in beiden Varianten dasselbe Bild.

Zusätzlicher Live-Zeitpfad: `vision/tools/pk16k_feed_replay.py --source <live501>
--calibration <kalibrierung> --out <neuer Ordner>` führt dieselben gepaarten
Captures durch beide Feed-Pfade. Pro Besuch bleibt die Maschine bestehen,
before/after werden als 10-Hz-Modellstrom eingespielt (0,6/1,8 s); vorhandene
relative `source_t`-Abstände bleiben erhalten. Keine direkte `_evaluate`- oder
Basisbild-Zuweisung. Die historischen Pausen werden ausdrücklich geschlossen;
die fehlenden Live-Zwischenbilder kann dieses Replay nicht rekonstruieren.
Quell-/Kalibrierungshashes werden vorher/nachher verglichen.

Offen bis Daueraufnahme am Dell (PK-19 K): tatsächlicher Inhaltsversatz und
Puffer-Bursts mit frischer Empfangszeit, Verfügbarkeit von Aufnahmezeitstempeln,
Teilsicht-/Mehrdeutigkeitsquote in echten Gruppen, einseitiges Nachschwingen
nach Buchung sowie reale Meldelatenz/CPU-Kosten. Keine Hardware in Runde 7.

### Ergebnisse Runde 7

**1598 grün, 3 bekannte Drift-XFAIL, 1 optionaler SKIP,
keine verbleibenden Fehler/XPASS**, 19 vollständige Testdateien. Nur
SIMULIERT/REPLAY, keine volle Suite. Zwei Dateien höchstens, zweiter Start nur bei
mindestens 6 GiB; unter 3 GiB kein Start; Safety-Sweep allein (beide regulären Seeds).
RAM vor jeder Datei in `ram.jsonl`, Minimum der Abschlussläufe **7.127 GiB**.
Hauptprojekt-venvs, Worktree-src, beide Datenvariablen wie R6; eindeutige TEMP-Verzeichnisse.
`runs.jsonl` hält Befehle, Zeiten, Exitcodes und unveränderten Maschinenhash;
`code-final.json` sichert 217 Quell-/Testdateien. Die beiden Sandbox-Lesefehler
bei geschützter Originalkalibrierung sind mit denselben Eingaben erneut grün.
Ein falscher CLI-Unterbefehl im Messrunner wurde vor dem gültigen Live-Lauf
korrigiert. Frühere Fehlerlogs bleiben erhalten; bereits grüne Dateien wurden
bei der Wiederaufnahme nicht wiederholt. Bekannte pytest-Cache-/Starlette-Warnungen.

| Datei | Ergebnis | Dauer |
|---|---|---|
| `vision/tests/test_pk16k_assignment_invariants.py` | 328 grün | 86.46 s |
| `vision/tests/test_pk16k_motion_episodes.py` | 39 grün | 38.74 s |
| `vision/tests/test_pk16k_camera_outage.py` | 507 grün | 163.90 s |
| `vision/tests/test_detection_machine.py` | 89 grün | 145.28 s |
| `vision/tests/test_live_worker.py` | 57 grün | 66.26 s |
| `vision/tests/test_detection_motion.py` | 45 grün | 476.88 s |
| `vision/tests/test_pk16c_entnahme.py` | 28 grün, 3 XFAIL | 155.91 s |
| `vision/tests/test_pk16c_review1.py` | 14 grün | 69.20 s |
| `vision/tests/test_reference_recapture.py` | 125 grün | 152.36 s |
| `vision/tests/test_pk16c_live_replay.py` | 2 grün | 11.23 s |
| `vision/tests/test_pk16i_review1.py` | 10 grün | 7.28 s |
| `vision/tests/test_pk16i_review2.py` | 23 grün | 10.56 s |
| `vision/tests/test_replay_timing.py` | 8 grün | 1.34 s |
| `vision/tests/test_pk16k_feed_replay.py` | 2 grün | 0.47 s |
| `vision/tests/test_pk16j_replay.py` | 56 grün | 7.03 s |
| `app/tests/test_pk16k_camera_outage.py` | 36 grün | 3.09 s |
| `app/tests/test_live_bridge.py` | 70 grün | 6.58 s |
| `vision/tests/test_detection_empty.py` | 65 grün | 334.91 s |
| `vision/tests/test_detection_safety_sweep.py` | 94 grün, 1 SKIP | 572.86 s |

### Sperrquoten, Archiv und Latenz

960 deterministische Rasterläufe: je 20 Punkte, beide Feed-Pfade und 0/0,2 s
S20-Aufnahmeversatz. Jeder Tabellenwert gilt für alle vier Varianten.
Keine Doppelbuchung, kein unzulässiges SICHER des Folgedarts, keine fehlende
Zweitmeldung ohne sichtbare Zuordnungssperre. Einzelpositionen in `grid.json`.

| Fall (je 20 Punkte) | Sperre | Zwei Treffer | Ohne zweite Meldung und Sperre |
|---|---|---|---|
| Komplementär, zwei neue Sichten, Vorbewegung | 20/20 | 0/20 | 0/20 |
| Komplementär, eine neue Sicht, Vorbewegung | 20/20 | 0/20 | 0/20 |
| Komplementär, zwei neue Sichten, sofort | 20/20 | 0/20 | 0/20 |
| Komplementär, eine neue Sicht, sofort | 20/20 | 0/20 | 0/20 |
| Verdeckung, Fernpunkt, sofort | 0/20 | 20/20 | 0/20 |
| Verdeckung, Fernpunkt, spätere Einzelbewegung | 0/20 | 20/20 | 0/20 |
| Verdeckung, dicht, Vorbewegung | 2/20 | 18/20 | 0/20 |
| Verdeckung, dicht, spätere Einzelbewegung | 2/20 | 18/20 | 0/20 |
| Gebuchte unveränderte Kamera, eine neue Sicht, Vorbewegung | 0/20 | 20/20 | 0/20 |
| Gebuchte unveränderte Kamera, eine neue Sicht, sofort | 0/20 | 20/20 | 0/20 |
| Gebuchte unveränderte Kameras, zwei neue Sichten, Vorbewegung | 0/20 | 20/20 | 0/20 |
| Gebuchte unveränderte Kameras, zwei neue Sichten, sofort | 0/20 | 20/20 | 0/20 |

Die 2/20 dichten Verdeckungsfälle sind `(-4,-3)` und `(4,3)`:
S15 liefert `zu_klein`; verwertbar bleibt nur die komplementäre S20-Sicht.
Die Erklärung folgt jetzt Regel E, nicht einem Ein-Kamera-Veto. Neu instrumentiert:
`occluded-dense-trace.json`. Bei tatsächlich unabhängigen Sichten 20/20 zweite
Treffer mit/ohne Zwischenbewegung. Gegenprobe 2-/3-mm-Folgedarts bleibt grün.
Rückschritt R6 → R7 bei komplementären zwei Sichten mit synthetischer Vorbewegung:
0/20 → 20/20 Sperren; ohne Vorbewegung schon zuvor 20/20. Keine reale Sperrquote.

Neuer vollständiger Archivbeleg: **121/121 RUHE, Erstwurf 32/32, Folgewurf 53/53
je genau ein Treffer, LEER 32/32**, keine Entnahmetreffer/falsches LEER.
Beide Feed-Pfade aktiv grün; zusätzlicher Einzelzustandsbeleg in
`current-old-contract.json`/`archive-summary.json` (gleicher Vertrag wie Rotprobe).
Die Lückenverträge bleiben aktiv grün.

Latenz wie E-41: 60 Erstwurfproben (vier Zeitursprünge, jede
Kamera, 0…0,4 s Versatz), Vergleich gegen `f8baa8c.feed`:
**-0.1…+0.4 s zusätzlich**,
bis 0,3 s Versatz maximal **+0.0 s**.
24 Verdeckungs-/Einzelbewegungs-Folgewürfe:
**0.3…0.7 s** nach letzter Bewegungs-Quellzeit.
`latency-phases.json`, `latency-following.json`. Keine zusätzliche Wartefrist.
P1-gesperrte Fälle haben keine automatische Meldelatenz. 10-Hz-Simulation,
kein neuer USB-/Dell-Livenachweis.

### Live-Replay einschließlich Zeitpfad

Standbild-Replay: **244/244 exakt identisch** zu `.local/pk16j/pk16k-live`, gleiche
IDs und Kalibrierungsprüfungen, sieben Sitzungen. Keine Verluste/Zusätze/Feldwechsel,
Replayfehler oder Vergleichswarnungen. Quellen unverändert; `replay-equivalence.json`.

Zusätzlich dieselben echten Captures als Folge before → after durch die echte
Maschine, ohne direkten `_evaluate`-Aufruf. Pro Besuch Maschine/gebuchte Darts
behalten; relative archivierte Einzelzeiten erhalten; historische Pausen geschlossen.
Das ist ein **Feed-Modellreplay gepaarter Captures**, keine nachträglich erfundene
Daueraufnahme. Vorher-Phasen-Meldungen werden separat protokolliert und nicht versteckt.

| Pfad | Objekte / ausgewertet | After-Treffer | Before-Treffer | Zuordnungssperren | Abweichende Snapshot-Ergebnisse |
|---|---|---|---|---|---|
| `feed` | 244 / 180 | 180 | 0 | 0 | 0 |
| `feed_timed` | 244 / 180 | 180 | 0 | 0 | 0 |

Beide Zeitpfade: 0 unterschiedliche Entscheidungen/Positionen
untereinander. Details, IDs und alle Sperr-/Grenzmeldungen in `feed-summary.json`,
`live-feed/<Pfad>/darts.jsonl`. Quellen unverändert, keine Eingabefehler.
Keine fehlenden originalen Einzelzeiten, keine Meldung in der Before-Phase,
keine Mehrfachmeldung über beide Modellphasen. Alle 180 Wurfresultate in
Position/Qualität/Feld identisch zum Snapshot; die übrigen 64 Objekte sind
Board-/Referenz-Captures, wie dort ohne Wurfauswertung. Der Feed-Adapter
übernimmt Basis/Zustand ausschließlich über die Maschinenpfade. Das ist keine
gemessene Live-Fehlerquote: echte Würfe, Entnahmen, Pausen und Kamerafrische
zwischen Captures fehlen weiterhin (PK-19 K).


## Nachbesserung Runde 6 (Basis 8975859, E-41/E-44)

### Pflichtsichten und haftender Bewegungsnachweis

Review 3 belegt zwei Fehlsperren: Die Vereinigungsmenge mit Altdart-Sichten
verlangte Bewegung auch in der unveränderten S16-Sicht. Außerdem verglich die
Freigabe die jeweils letzten Bewegungszeiten; spätere S20-Bewegung überschrieb
damit einen schon gültigen gemeinsamen Nachweis. Beide Reproduktionen sind auf
8975859 rot, je beide Feed-Pfade und 1,8/3/5 s erster Bildphase: 12/12 Fehlsperren.

Die Pflichtmenge besteht jetzt ausschließlich aus den gefundenen neuen
Restbeobachtungen gegenüber dem gebuchten Stand. Die Aufnahmezeiten dieser Bilder
werden je Kamera festgehalten; Bewegung muss nach den jeweiligen Buchungsbildern
liegen, nicht erst nach dem späteren Ausgabezeitpunkt der Meldung.

Nur das unveränderte normale Bewegungsmaß (`_moving_cameras`/`_moved`, reduzierte
Bilder, 5×5-Gaußfilter, `motion_threshold`, `motion_min_px`) liefert Belege.
Eine Änderung liegt zwischen vorheriger und aktueller Kameraaufnahme. Bis zur
bestehenden Ruhefrist zusammenhängende Bewegung bildet ein Intervall. Gemeinsame
Intervalle überlappen oder beginnen innerhalb `settle_s`; es gibt keine neue frei
gewählte Frist. Einmal belegte Kameragruppen bleiben gültig, auch bei späterer
Einzelbewegung. Buchung, Reset, Ausfall/Wiederkehr und Entnahme löschen die Belege.
Der erste Satz nach einer Lücke ist nur ein Zeitanker. Höchstens 2³ Gruppen und
ein Intervall je Kamera, keine wachsende Bildhistorie. Die globale Ruhebarriere
über die Quellzeiten aller gelieferten Kameras bleibt erhalten.

### Rückfall bei nicht unterscheidbaren Projektionen

Zwei gleichzeitig eintreffende neue Endbilder können auch zwei verspätete Sichten
des Altdarts sein. Der erste Fix ohne Zusatzrückfall öffnete 15 alte Negativfälle
(`negative-focused.txt`). Bei geometrisch kompatiblen **neuen Sichten** muss daher
zusätzlich normale Bewegung vor der abschließenden Bildänderung in jeder neuen
Sicht vorliegen (`erste Bewegung < letzte Bewegung`, z. B. Hand, anschließend
Dart). Der Beleg ist ebenfalls haftend; keine neue Pixel- oder Zeitschwelle.
Bei bereits gebuchten Sichtmengen bleibt die bisherige Wackel-/Folgedartauswertung
erhalten (unter anderem die vorhandenen 2-/3-mm-Folgedarts).

Eine einzelne neue kompatible Sicht wird gemäß R6-Punkt 3 gesperrt. Beide
Achsenenden bleiben bei Einzelsichten mögliche Spitzen; dafür gilt die bestehende
`close_dart_mm`-Grenze. So gibt ein falsch gewähltes entferntes Ende die alten
Gitterecken nicht frei. Eine deutlich andere Projektion mit eigenem frischem
Bewegungsnachweis braucht dagegen keine Bewegung unveränderter Altsichten.

**Abweichung vom früheren pauschalen 0/20-Ziel:** Die alten Positivfälle
S15+S16 → nur S20 zeigen nur eine neue kompatible Sicht. Sie sind nach dem
ausdrücklichen Ein-Kamera-Veto jetzt Sperrtests; Sicherheit und Quote werden
getrennt ausgewiesen. Das 0/20-Ziel für zwei neue Sichten bleibt bestehen.
Die alten Fernpunkt-Endbilder zeigen tatsächlich einen anderen Dart und sind
gemäß neuer Pflichtmengenregel Positivfälle. E-44-Assertions, XFAIL-Markierungen
und aktive Archivtests bleiben unverändert. `observe.py`/`fuse.py` unverändert;
der gepaarte Standbild-Replay behält seinen bisherigen räumlichen Vergleich.

| Datei (vollständig, nacheinander) | Ergebnis | Laufzeit |
|---|---|---|
| `vision/tests/test_pk16k_camera_outage.py` | 507 grün | 133.49 s |
| `vision/tests/test_pk16k_motion_episodes.py` | 39 grün | 29.36 s |
| `vision/tests/test_detection_machine.py` | 89 grün | 121.49 s |
| `vision/tests/test_live_worker.py` | 57 grün | 52.81 s |
| `vision/tests/test_pk16c_entnahme.py` | 28 grün, 3 XFAIL | 117.79 s |
| `vision/tests/test_pk16c_review1.py` | 14 grün | 46.83 s |
| `vision/tests/test_detection_safety_sweep.py` | 94 grün, 1 SKIP | 569.00 s |
| `vision/tests/test_reference_recapture.py` | 125 grün | 114.93 s |
| `vision/tests/test_detection_motion.py` | 39 grün, 6 XFAIL | 343.94 s |
| `vision/tests/test_detection_empty.py` | 65 grün | 295.58 s |
| `vision/tests/test_pk16c_live_replay.py` | 2 grün | 8.10 s |
| `vision/tests/test_pk16i_review1.py` | 10 grün | 5.96 s |
| `vision/tests/test_pk16i_review2.py` | 23 grün | 8.50 s |
| `vision/tests/test_replay_timing.py` | 8 grün | 1.01 s |
| `app/tests/test_pk16k_camera_outage.py` | 36 grün | 3.07 s |
| `app/tests/test_live_bridge.py` | 70 grün | 6.53 s |

20.11.2026: **1206 grün, 9 XFAIL,
1 SKIP, keine Fehler/XPASS**. XFAIL: sechs unveränderte
E-44-Verträge und drei bekannte Driftgrenzen; SKIP: optionaler Kontrollseed.
RAM vor jeder Datei protokolliert, Minimum **8.923 GiB**; Abbruchgrenze
2 GiB, nie unterschritten. Beide regulären Safety-Seeds ausgeführt. Keine volle
Suite. Hauptprojekt-venvs, cwd `vision/`/`app/`, beide Datenvariablen und Worktree-
`PYTHONPATH`; Einzelaufruf `python -m pytest tests/<Datei> -q --tb=short
--basetemp <eindeutiger TEMP-Ordner>`. Logs/Exitcodes/Quellhash/RAM unter
`.local/pk16k-r6/`, `runs.jsonl`/`ram.jsonl`. Erfolgreiche Läufe nach einer reinen
Unicode-Ausgabepanne des Runners nur bei gleichem Quellhash und Exitcode 0 übernommen.


640 Rasterläufe, pro Zelle 20 Reviewpunkte (dx −12..12/4, dy −3/0/3, ohne (0,0)).
Beide Feed-Pfade, ohne/mit 0,2 s S20-Aufnahmeversatz. Ein Einzelwert gilt
für alle vier Varianten; ein Bereich nennt deren Minimum/Maximum.

| Fall | Sperre | Zwei Treffer | Ohne Zweitmeldung, ohne Zuordnungssperre |
|---|---|---|---|
| Dichte Gruppe, zwei neue Sichten, gemeinsame Vorbewegung | 0/20 | 20/20 | 0/20 |
| Dichte Gruppe, nur eine neue kompatible Sicht, Vorbewegung | 20/20 | 0/20 | 0/20 |
| Dichte Gruppe, zwei neue Sichten, nur Endbildänderung | 20/20 | 0/20 | 0/20 |
| Dichte Gruppe, eine neue Sicht, nur Endbildänderung | 20/20 | 0/20 | 0/20 |
| Verdeckung, neuer Dart nur S15/S20, S16 unverändert, Fernpunkt | 0/20 | 20/20 | 0/20 |
| Verdeckung/Fernpunkt plus spätere Einzelbewegung S20 | 0/20 | 20/20 | 0/20 |
| Verdeckung, dichte Gruppe, gemeinsame Vorbewegung nur S15/S20 | 2/20 | 18/20 | 0/20 |
| Verdeckung/dichte Gruppe plus spätere Einzelbewegung S20 | 2/20 | 18/20 | 0/20 |

**Zielabweichung explizit:** Das alte pauschale 0/20-Ziel für kompatible
Ein-Kamera-Vorschläge wird mit dem ausdrücklichen R6-Punkt-3-Veto nicht
beibehalten. Die Umsetzung folgt diesem Veto und der Sicherheitspriorität
aus Punkt 4; sie behauptet keine zusätzliche Managerfreigabe der Rückfrage.
R4-Altpositivfälle entsprechend als Sperrproben erhalten. Endbildänderungen
nahe alter Geometrie bleiben ohne Vorbewegung unentscheidbar (zwei späte
Altsichten können zeitlich gemeinsam sein). Keine stillschweigende Lockerung.
Alle Varianten/Offsets im Rohbeleg `grid.json`; keine Quote für echten Spielbetrieb.

Die 2/20 Sperren im dichten Verdeckungsraster sind exakt die Offsets
`(-4,-3)` und `(4,3)`, in allen vier Varianten. S15 liefert wegen der
Überlagerung `zu_klein`; tatsächlich verwertbar bleibt nur S20. Gemeinsame
Bewegung S15/S20 ist vorhanden und haftet, die Sperre folgt dem Ein-Kamera-
Veto. Keine versteckte Zeitüberschreitung; keine Änderung an der Erkennung.
Beleg: `occluded-dense-trace.json`. Im Raster kein Mehrfach-/SICHER-Ereignis
und keine fehlende Zweitmeldung ohne sichtbare Zuordnungssperre.

Latenz neu: 60 Erstwurfproben wie R4 (vier monotone Ursprünge, jede Kamera,
0–0,4 s Versatz), Vergleich `feed` aus f8baa8c: **-0.1 bis +0.4 s zusätzlich**;
bis 0,3 s Versatz maximal +0.0 s.
24 Folgewurfproben der Review-3-Fälle (Verdeckung / spätere Einzelbewegung, 0/0,2/0,4 s Versatz):
Meldung **0.3–0.7 s nach letzter Bewegungs-Quellzeit**. Davon Ruhezeit/gegebenenfalls Aufnahmeversatz,
keine zusätzliche Wartefrist für Haftung. Gesperrte Fälle liefern keine automatische
Meldung (siehe Quotentabelle). E-41 eingehalten. 10-Hz-Simulation,
keine Dell-/USB-Latenzmessung. Rohdaten `latency-phases.json`, `latency-following.json`.

Einmaliger abschließender Live-Replay über sieben Sitzungen, Worktree-src und
Hauptprojektkalibrierung: **244/244 Replayobjekte exakt identisch** zu
Hauptprojekt `.local/pk16j/pk16k-live`, gleiche IDs und Kalibrierungsprüfungen.
0 Verluste/Zusätze/Feldwechsel/Replayfehler/Vergleichswarnungen,
`source_unchanged=true`. Belege `live-run.txt`, `live-compare.txt`,
`replay-equivalence.json`. Gepaarte Captures, kein kontinuierlicher Echtdatennachweis.

Kontinuierliche Echtdaten und reale Sperrhäufigkeit bleiben gemäß E-44/PK-19 K
Hardware-Prüfpunkte. Simulation ersetzt keinen USB-Ausfall am Dell. Quellzeiten
sind monotone Softwarezeiten; gepufferter Altinhalt mit plausiblen Empfangszeiten
bleibt nur begrenzt unterscheidbar. Keine Kamera, Holdouts oder Originaldatenänderung.

## Nachbesserung Runde 5 (E-44, Basis ca396eb)

Managerentscheidung vom 20.11.2026: Die ruhigen Dev-/Probe-Dreierbursts mit
6–376 s Aufzeichnungslücke enthalten die Würfe/Entnahmen dazwischen nicht.
Sie können keinen kontinuierlichen Bewegungsnachweis liefern. Die Produktion
sperrt bei fehlendem Nachweis korrekt; **keine Produktionsänderung in Runde 5**.

Genau drei Motion-Testfunktionen mit je zwei Feed-Parametrisierungen (HB1-
Vorbedingung, Gesamt-Ruhetest, sechs Zielzustände) tragen nun `xfail(strict=True)`.
Ihre ursprünglichen Assertions bleiben unverändert; ein unerwartetes Bestehen
wird zum Fehler. Grund exakt:

> E-44: Archiv ohne kontinuierlichen Bewegungsstrom (Lücken > max_frame_gap_s); Nachweis braucht Daueraufnahme PK-19 Zeile K

Sechs zusätzliche **aktive** Sicherheitsprüfungen je Feed-Pfad verwenden denselben
gemeinsamen Lückenhelfer über alle Dev-/Probe-Szenen: kein falsches LEER, kein
Entnahmetreffer, keine Buchung ohne aufgezeichneten gemeinsamen Bewegungsnachweis,
kein dauerhaftes `BEWEGUNG`, vollständige Entnahmen enden `LEER/RUHE`, P02-Before
erreicht nach protokolliertem `accept_reference` Ruhe ohne Phantomtreffer/LEER.
Die Replay-Ergebnisse werden pro Feed-Pfad einmal berechnet, ohne Bilder zu halten.

Der kontinuierliche Echtdaten-Nachweis und die reale Sperrhäufigkeit bleiben offen.
Beides ist Hardware-Prüfpunkt; der Aufnahmebedarf steht in PK-19 Zeile K
(Daueraufnahme aller drei Kameras mit Einzelzeiten, einschließlich Entnahmen).
Keine Aufnahme und kein Kamerazugriff in dieser Runde.

| Datei (vollständig, einzeln nacheinander) | Ergebnis | Laufzeit |
|---|---|---|
| `vision/tests/test_detection_motion.py` | 39 bestanden, 6 XFAIL | 407.65 s |
| `vision/tests/test_detection_empty.py` | 65 bestanden | 353.01 s |
| `vision/tests/test_replay_timing.py` | 8 bestanden | 1.34 s |

Ergebnis am 20.11.2026: **112 bestanden, genau 6 strikte XFAIL, 0 Fehler/XPASS/SKIP**.
Die zwölf neuen aktiven Archivfälle (sechs Eigenschaften × zwei Feed-Pfade) sind
bestanden. AST-Vergleich: alle 24 bisherigen Testkörper unverändert. Nur genau die
sechs beauftragten Parametrisierungen sind als XFAIL markiert; keine aktive
Sicherheitsprüfung ist XFAIL. Hauptprojekt-Vision-venv, cwd `vision/`, Worktree-
`PYTHONPATH`, beide vorgegebenen Datenvariablen. Logs: `.local/pk16k-r5/`.


## Nachbesserung Runde 4 (Basis 55b419e, E-41)

Uncommittet, unabhängiges Review ausstehend. Diese Runde ersetzt den zeitlichen
Freigabenachweis aus Runde 3 und die empfindlichere Vollbild-Bewegungsprüfung.

### Befunde und Korrektur

Der Live-Zeitpfad zählte zusätzlich alle Vollbild-Differenzpixel. Schon 20 räumlich
verteilte Pixel oder ein 20-Pixel-Flackern verhinderten Ruhe, obwohl `_moved`
keine Bewegung meldete. Die sechs Echtszenen aus Runde 3 blieben mit fortlaufenden
Einzelzeiten vollständig in `BEWEGUNG` ohne Treffer; derselbe Replay über `feed`
war grün. Die Barriere verwendet nun in beiden Pfaden ausschließlich dasselbe
Bewegungsmaß: Flächenmittel-Verkleinerung, 5×5-Gaußfilter, `motion_threshold`,
`motion_min_px`, getrennt je Kamera. Keine neue Schwelle, keine empfindlichere
Vollbild-Ersatzregel. Kleine Schaftänderungen darunter setzen die Ruhe nicht neu;
eine zweifelhafte neue Projektion bleibt über die Zuordnungssperre geschützt.

Zeitabstand allein schaltet die Sperre nicht mehr ab. Gespeichert wird die letzte
normale Bewegung jeder Kamera mit ihrer Quellzeit (bei `feed` gemeinsame Satzzeit).
Ein kompatibler Vorschlag wird nur dann als neue Episode zugelassen, wenn die alten
und neuen sehenden Kameras seit der letzten Meldung gemeinsam Bewegung lieferten:
alle nach der letzten Dartmeldung, innerhalb eines `settle_s`-Fensters und erst
nach erfüllter globaler Ruhebarriere. Fehlende Ereignisse, isolierte/späte Änderungen
und bloß vergangene Zeit belegen dies nicht. Die vorhandene räumliche Rückfallsperre
bleibt dann bestehen, auch bei 1–5 s Verzögerung. Bei Ausfall/Reset werden die
Bewegungsnachweise verworfen. Die alte Einzelzeit des Wackelns ist damit überflüssig.

Auch räumlicher Abstand allein gibt im Live-Pfad keine unzugeordnete Sicht frei:
Einzelsichten können das andere Achsenende vorschlagen. Die Gegenprobe mit den
Gitterecken `(-12,-3)`/`(12,3)` war im ersten Fixentwurf achtmal rot, obwohl keine
gemeinsame Bewegung vorlag (`isolated-corners-red.txt`). Diese isolierten neuen
Sichten werden nun ebenfalls gesperrt; der direkte Standbild-Replay behält seinen
bisherigen räumlichen Vergleich.

### Echtdaten und Gruppenaufbau

Motion und Leerbild werden zusätzlich über `feed_timed` geprüft. Der gemeinsame
Test-Replay-Helfer erhält Burstindex-Abstände und Kameraversatz aus `state.json`.
Historische Einzelzeiten werden nicht zyklisch zurückgespult; der ausdrücklich
synthetische Ruhe-Nachlauf prüft gespeichertes Bildrauschen mit fortlaufenden Zeiten.
Er ersetzt keine fehlende Bewegung zwischen zwei Aufnahmen.

Nach Managerantwort vom 20.11. bildet derselbe Helfer in **beiden** Feed-Pfaden jede
Aufzeichnungslücke über `max_frame_gap_s` als `feed(None, ...)` ab: der Eingang für
Bildausfall wie im Worker, danach Wiederaufnahme mit dem nächsten Burst. Nur eine
protokollierte Referenzannahme (`abweichung_bestaetigt`, Flag
`zustand_verschoben_bestaetigt`, `abweichung.darts_on_board`) löst anschließend den
öffentlichen `reset_visit` aus. Automatisches `before`, Soll-Darts und bestätigte
Feldannotation lösen keinen Reset und keine Buchung aus. Die bestehenden
Ergebnisassertionen bleiben unverändert streng.

Die frühere Gruppenattrappe zeigte den Folgedart nur in komplementären Kameras,
während die übrigen Sichten stillstanden: dieselbe Bildfolge kann ein verspäteter
Altdart sein. Für echte Folgewürfe enthält sie nun ein gemeinsames Bewegungsbild
vor den ruhigen Endbildern. Ergebnisassertionen unverändert, 20 Review-Gitterpunkte
pro Richtung und Versatz, zusätzlich beide Feed-Einstiege. Die ursprüngliche
statische Folge bleibt als Gegenprobe erhalten und wird getrennt quantifiziert.
Eine Freigabe allein nach 1,8 s Pause würde den zweiten Reviewbefund wieder öffnen.
Auch die Fernpunkt-Attrappe erhält für echte Folgewürfe diesen Bewegungsnachweis;
die unveränderte statische Folge bleibt in allen sechs Teilmengen als Sperrprobe.

### Belege und Abschlussprüfung Runde 4

Rot auf `55b419e`: `.local/pk16k-r4/review2-red-55b419e.txt` (22 rot, 10 grün),
einschließlich 501→461 über Worker/Bridge/SQLite und Wiederherstellung;
`real-red-55b419e.txt` (alle sechs Zustände mit Einzelzeiten `BEWEGUNG`, null Treffer).
Die gezielten Gegenproben sind nach der Korrektur grün. Die vollständige Matrix
ist um beide Feed-Pfade im gesamten Gruppenraster erweitert und neu geprüft.

| Datei (jeweils vollständig, nacheinander) | Ergebnis | Zeit |
|---|---|---|
| `vision/tests/test_detection_motion.py` | 6 rot, 27 grün | 288.10 s |
| `vision/tests/test_detection_empty.py` | 65 grün | 315.23 s |
| `vision/tests/test_pk16k_camera_outage.py` | 499 grün | 159.44 s |
| `vision/tests/test_detection_machine.py` | 89 grün | 161.09 s |
| `vision/tests/test_live_worker.py` | 57 grün | 54.78 s |
| `vision/tests/test_pk16c_entnahme.py` | 28 grün, 3 XFAIL | 135.24 s |
| `vision/tests/test_pk16c_review1.py` | 14 grün | 57.71 s |
| `vision/tests/test_detection_safety_sweep.py` | 94 grün, 1 SKIP | 627.81 s |
| `vision/tests/test_reference_recapture.py` | 125 grün | 117.96 s |
| `vision/tests/test_pk16c_live_replay.py` | 2 grün | 8.46 s |
| `vision/tests/test_pk16i_review1.py` | 10 grün | 6.10 s |
| `vision/tests/test_pk16i_review2.py` | 23 grün | 9.05 s |
| `vision/tests/test_replay_timing.py` | 8 grün | 1.02 s |
| `app/tests/test_pk16k_camera_outage.py` | 36 grün | 3.19 s |
| `app/tests/test_live_bridge.py` | 70 grün | 6.40 s |

Neu ausgeführt am 20.11., nach WIP-Fortsetzung: **1147 grün,
6 rot, 3 XFAIL, 1 SKIP**.
Die sechs roten Fälle sind drei unverändert strenge Motion-Verträge in beiden
Feed-Pfaden: HB1 fehlt nach Bildausfall schon der vorher erkannte Dart;
Gesamtreplay (88/121 Zustände gesperrt, ausschließlich `GESPERRT`, kein dauerhaftes
`BEWEGUNG`); sechs Zielzustände ohne beobachtete Würfe (`GESPERRT`, null Treffer).
Keine falschen LEER, keine Entnahmetreffer, keine fehlende volle Entnahme im
Gesamtreplay. P02-Referenzannahme und tatsächliche Lücken separat auditiert.
Die acht Helferfälle und die 499-Fälle-Matrix sind davon getrennte Nachweise.

Befehlsform: Hauptprojekt-venv, cwd `vision/` bzw. `app/`, `python -m pytest
tests/<Datei> -q --tb=short --basetemp <eindeutiger TEMP-Ordner>` (Safety: `-v`).
Beide vorgegebenen Echtdatenvariablen gesetzt, `PYTHONPATH` auf Worktree-src.
`rg` über alle Vision-Testdateien: Echtdaten-Feed zusätzlich in Motion, Empty,
PK16c-Live-Replay, PK16i-Review1/2; alle enthalten. Keine volle Suite.
Nichtfunktionale Warnungen: pytest-Cache-Zugriff; App ggf. bekannte Starlette-Warnung.
Logs und Start-/Endzeiten: `.local/pk16k-r4/final-results.json`, `test-*.txt`, `app-*.txt`.


480 deterministische Rasterläufe, jeweils 20 Punkte; beide Sichtrichtungen,
beide Feed-Pfade, ohne und mit 0,2 s S20-Aufnahmeversatz. Jeder Tabellenwert
gilt für jede der acht Kombinationen einer Zeile.

| Bildfolge | Sperren | Genau zwei Treffer | Sonstige |
|---|---|---|---|
| Getrennte Würfe, gemeinsames Bewegungsbild | 0/20 | 20/20 | 0/20 |
| Statische komplementäre Sichten, 1,8 s Pause | 20/20 | 0/20 | 0/20 |
| Statische komplementäre Sichten, 0,7 s Pause | 20/20 | 0/20 | 0/20 |

Die statischen Folgen belegen keine neue Episode und bleiben bewusst gesperrt:
gleiche Pixel sind auch mit einer verspäteten Altsicht vereinbar. Die Grenze
ist nun konservativer als E-41/R2 (damals 18/20): kein Freigeben einzelner
Gitterpunkte durch falsch gewähltes Achsenende. Kein Rückschritt bei Würfen
mit gemeinsamer Bewegung: durchgehend 0/20 Sperren.

Latenz: 60 Offline-Proben, vier monotone Zeitursprünge, jede Kamera, Versatz
0–0,4 s, 10-Hz-Worker; Vergleich mit `feed` aus `f8baa8c`.
Zusatzlatenz **-0.1 bis +0.4 s**;
bei Versatz ≤0,3 s maximal **+0.0 s**.
Meldung nach erster Dartaufnahme: aktuell 0.3–0.7 s, Vergleich 0.3–0.8 s. Keine zusätzliche Wartefrist gegenüber WIP;
Quantisierung bei 10 Hz, keine Dell-/USB-Messung. E-41-Grenze bleibt.
Rohdaten: `grid.json`, `latency-phases.json`; Skripte `measure.py`, `latency_phases.py`.

Live-Replay am Ende **einmal** über alle sieben Sitzungen ausgeführt, Worktree-
`PYTHONPATH`, Hauptprojektkalibrierung, Vergleich gegen `.local/pk16j/pk16k-live`:
**244/244 Replayobjekte exakt identisch**, gleiche IDs und Kalibrierungsprüfungen;
0 Verluste, Zusätze, Feldwechsel, Vergleichswarnungen oder Replayfehler.
`source_unchanged=true`. Logs: `live-run.txt`, `live-compare.txt`,
`replay-equivalence.{json,txt}`. Dieses Werkzeug prüft gepaarte Captures;
es liefert keinen fehlenden kontinuierlichen Bewegungsstrom für den Archivtest.

**Archivgrenze nach korrekter Lückenabbildung:** Die 31 Dev-/Probe-Szenen enthalten
121 Übergänge mit 6,239–375,666 s Aufzeichnungslücke (alle über 1 s), bei 120 ändert
sich die dokumentierte Belegung. Es handelt sich um gespeicherte ruhige Bursts,
nicht um einen lückenlosen Bewegungsstrom. Der vorherige Replay komprimierte diese
Lücken auf einen vermeintlich lückenlosen 10-Hz-Strom. Ein unaufgezeichneter Wurf
darf nach Bildausfall nicht allein aus einem veränderten Board gebucht werden.

P02 `0008_P02-02-before`: Zwischen den Rohbildern fehlen 102,146 s (gemeinsamer
Satzabstand 102,182 s). Die Aufnahmenotiz belegt, dass Dart 2 in dieser Lücke schon
gesteckt und wieder entfernt wurde, bevor Dart 1 bestätigt wurde. Der neue
`before` enthält die ausdrücklich angenommene Referenz mit einem Dart; der
allgemeine protokollierte Reset führt nun in **beiden** Feed-Pfaden zu `RUHE`, ohne
Phantomtreffer oder falsches LEER. Die weiteren P02-Würfe liegen wiederum in
unaufgezeichneten Lücken und bleiben nach Wiederaufnahme gesperrt. Die vollständige
Entnahme führt in beiden Pfaden zu `RUHE/LEER`, ohne Treffer. Belege:
`.local/pk16k-r4/recording-gap-audit.{json,txt}`, Original `state.json` und
Aufnahmevertrag `docs/schnittstellen/PK-11-datensatz.md` § Referenz.

Die ursprünglichen sechs Zielzustände sind unter diesem realen Ausfallablauf keine
gesunden lückenlosen Streams. Ruhe **mit erkannten Würfen** ist dort ohne fehlende
Zwischenbilder oder eine unbelegte Wiederfreigabe nicht nachweisbar. Diese Grenze
wird als offener Nachweis berichtet; weder Assertions noch Produktionsschutz werden
gelockert. Lückenlose gemeinsame Bewegung ist gesondert in beiden Produktions-
Feed-Pfaden mit zwei Treffern und Ruhe geprüft (`test_replay_timing.py`).

Grenzen: Die Zeitnachweise stammen aus der Quelle, nicht aus einem Hardwarestempel
der Belichtung. Gepufferter Inhalt mit plausiblen Empfangszeiten bleibt begrenzt
entscheidbar; isolierte kompatible Sichten werden vorsichtshalber gesperrt.
Reale Sperrhäufigkeit und USB-/CPU-Latenz bleiben gemäß E-41 Hardware-Prüfpunkte.
Keine Kamera, keine Holdout-Daten, keine Originaldaten-/Kalibrierungsänderung.

## Nachbesserung Runde 3 (Basis 9a9d9d1, E-41)

Uncommittet, unabhängiges Review ausstehend. E-41 (Managerentscheidung im
Hauptprojekt) nimmt die schnellen Sichtwechsel-Sperren und bis +0,4 s Zusatzlatenz
vorläufig als Grenzen an. Die folgenden Fehlsperren getrennt aufgenommener
Echtszenen fallen **nicht** unter diese Grenze.

### Ursache der sechs Fehlsperren

Der unveränderte Test `test_real_replay_without_repeating_the_last_frame_reaches_rest`
ist auf 9a9d9d1 rot (31 Szenen, 121 Zustände, sechs gesperrt). Im mit `git archive`
unter `.local/pk16k-r3/baseline-f8/` entpackten f8baa8c ist derselbe Test grün;
pytest lief dort aus `vision/` mit dessen eigenem `src`. Es handelt sich um eine
Regression aus Runde 2, nicht um einen Fehler des älteren Datensatzes.

| Datensatz / Zustand | Ursprünglicher Grund und Sichten | Zeitnachweis |
|---|---|---|
| Probe `0015_P03-03` | `kamera_zuordnung_unklar`; neuer Vorschlag nur S16, beide Altdarts mit S15/S16/S20; unspezifisch als spätes Wackeln behandelt | Replay Auswertung 4,0 s, Bewegung 3,6 s, letzter Dart 2,1 s; reale Aufnahmelücke 12,871 s |
| Hand `0005_H01A-02` | `kamera_zuordnung_unklar`; neuer Vorschlag S15/S16/S20, Altdart nur S15; überlappende neue Sichten als alte Projektion behandelt | Replay 2,1 / 1,8 / 0,3 s; reale Lücke 22,028 s |
| Hand `0006_H01A-03` | fortbestehende Sperre aus H01A-02; keine neue Guardentscheidung | reale Lücke 14,208 s |
| Hand `0007_H01A-04` | dieselbe Folgesperre bei Teilentnahme 3→2 Darts; kein vollständiges LEER zum Aufheben | reale Lücke 8,948 s |
| Hand `0008_H01A-05` | dieselbe Folgesperre beim nächsten hinzugefügten Dart | reale Lücke 16,080 s |
| Hand `0020_H20C-03` | `kamera_zuordnung_unklar`; neuer Vorschlag nur S20, beide Altdarts mit S15/S16/S20; unspezifisches Wackelveto | Replay 4,0 / 3,6 / 2,1 s; reale Lücke 11,805 s |

Die übrigen fünf Übergänge fügen laut unveränderter Belegungswahrheit jeweils
genau einen Dart hinzu. Der Versatz zwischen Kameras pro Burstindex ist höchstens 40 ms;
kein Nachweis einer Doppelankunft. Alle sechs Fälle hatten **keine** Einzelzeiten
im `feed`-Aufruf und keine `kamera_zeit_ungueltig`-Sperre. Die gemeinsame Replayzeit
lief mit 0,1 s weiter. Runde 2 setzte `_timing_clear` jedoch nur bei `feed_timed`;
somit galt selbst eine getrennte Episode bei `feed` immer als zeitlich ungeklärt.
Zusätzlich genügte für spätes Wackeln verschwundene Altdartfläche in irgendeiner
Kamera, ohne eine vorausgehende zugeordnete Wackelbewegung zu verlangen.

Belege: `.local/pk16k-r3/current-red.{txt,json}`, `f8-before.{txt,json}`,
`scene-metadata.{txt,json}`. Die Rohzeiten wurden nur gelesen, nicht umgeschrieben.

### Allgemeine Korrektur

`feed(frames, at)` behandelt `at` wieder als gemeinsame Zeit des übergebenen
Bildsatzes/Replay-Schrittes. Die vorhandene Ruhebedingung kann damit auch dort
getrennte Episoden belegen; die Livequelle verwendet unverändert ihre echten
Einzelzeiten über `feed_timed`. Es werden keine Einzelzeiten erfunden oder
aufgezeichnete Burstzeiten zyklisch zurückgespult. Der Replay-Test und seine
Assertions bleiben unverändert.

Bei nachweislich getrennten Episoden kann eine alte Projektion nur als verspätetes Wackeln gesperrt werden, wenn die
bestehende Wackelbehandlung diesem Altdart kurz vorher tatsächlich eine Bewegung
zugeordnet hat. Diese Zuordnung basiert bereits auf verschwundener Fläche in
der Kameramehrheit und einer zugeordneten Achse bzw. Projektion; ihr Zeitpunkt wird am Altdart
gemerkt, auf Basis ihrer Quellzeit (`_last_motion`), nicht der späteren Auswertezeit.
Die spätere Bewegung muss **strikt danach**, innerhalb der vorhandenen maximalen
Bildlücke eintreffen. Eine zugleich in derselben Auswertung zugeordnete
Wackelbewegung ist kein Nachweis eines verspäteten Bildes: Die Spur von P03-03
und H20C-03 zeigt dafür identische Bewegungs-/Wackelzeit 3,6 s
(`same-batch-red.txt`, `same-batch-trace.json`). Bloß verschwundene Pixel eines lange ruhigen Altdarts
reichen dort nicht mehr. Bei zeitlich unklaren Episoden bleibt die bisherige
konservative Sperre dagegen unverändert: Ein schneller einseitiger 40°→50°-Wechsel
nach nur 0,7 s erzeugte im Fixentwurf sonst zwei Meldungen, weil noch keine
Wackelzuordnung vorausging (`fast-wobble-red.txt`). Die neue Herkunftsprüfung
begrenzt deshalb ausschließlich das Veto bei zeitlich getrennten Episoden.
Keine szenenspezifische Zahl, kein geänderter Erkennungsparameter.

Zwei neue synthetische, zuvor rote Fälle prüfen den echten Folgedart bei gemeinsamer
Bildsatzzeit in beiden Sichtrichtungen. Ein weiterer roter Fall des Fixentwurfs
kombiniert perspektivisches Wackeln mit 0,4 s Aufnahmeversatz und 0,6 s
Sichtverzögerung: Bei Auswertung 3,1 s war die neue Bewegung auf 2,4 s datiert,
die vorherige Wackelzuordnung aber auf Auswertezeit 2,5 s; der negative Abstand
ließ fälschlich einen zweiten Dart zu. Die Speicherung der Quellzeit behebt dies
(`wobble-clock-red.txt`, `wobble-clock-trace.json`). Die acht gezielten
Regressionen sind anschließend grün (`targeted-final-green.txt`).
Die Review-1-Reproduktionen (überlappende
Doppelbuchung über Worker/Bridge/SQLite, perspektivisches 40°→50°-Wackeln mit/ohne
Einzelzeiten) sind nach der Korrektur gezielt grün. Der vollständige Echtdaten-Test
ist wieder grün, ohne Sperren, falsches LEER oder Treffer bei Entnahmen; 32/32
vollständige Entnahmen liefern LEER.

### Abschlussprüfungen Runde 3

**986 bestanden, 3 bestehende XFAILs, 1 bestehender Skip.** Alle 14 Dateien einzeln,
nacheinander aus `vision/` bzw. `app/`, Hauptprojekt-venvs,
`pytest tests/<Datei> -q --tb=short --basetemp <eigener TEMP-Ordner>`
(Sicherheitsdurchlauf `-v`). Beide Echtdatenvariablen wie beauftragt gesetzt.
Sechs vollständige Protokolle nach Nutzungslimit bei identischen Code-Hashes
übernommen; unterbrochenen Sicherheitslauf und älteren Recapture-Lauf erneuert.

| Datei | Ergebnis | Sekunden |
|---|---|---:|
| `vision/tests/test_detection_motion.py` | 29 bestanden | 206.15 |
| `vision/tests/test_pk16k_camera_outage.py` | 346 bestanden | 98.56 |
| `vision/tests/test_detection_machine.py` | 89 bestanden | 122.57 |
| `vision/tests/test_live_worker.py` | 57 bestanden | 53.63 |
| `vision/tests/test_pk16c_entnahme.py` | 28 bestanden, 3 XFAIL | 118.24 |
| `vision/tests/test_pk16c_review1.py` | 14 bestanden | 46.97 |
| `vision/tests/test_detection_safety_sweep.py` | 94 bestanden, 1 Skip | 548.30 |
| `vision/tests/test_reference_recapture.py` | 125 bestanden | 125.44 |
| `vision/tests/test_detection_empty.py` | 63 bestanden | 268.78 |
| `vision/tests/test_pk16c_live_replay.py` | 2 bestanden | 8.12 |
| `vision/tests/test_pk16i_review1.py` | 10 bestanden | 5.89 |
| `vision/tests/test_pk16i_review2.py` | 23 bestanden | 8.68 |
| `app/tests/test_pk16k_camera_outage.py` | 36 bestanden | 3.32 |
| `app/tests/test_live_bridge.py` | 70 bestanden | 6.80 |

Der Skip betrifft den ungesetzten frischen Kontrollseed, die drei XFAILs die
bestehende Driftgrenze. Zusätzlich nur pytest-Cachewarnungen (nicht beschreibbar)
und die bestehende Starlette-Warnung; keine fehlgeschlagene Assertion.
Die Matrix bleibt mit **98,56 s unter 3 min**. Die vier zusätzlich gefundenen
Echtdaten-Dateien: `test_detection_empty.py`, `test_pk16c_live_replay.py`,
`test_pk16i_review1.py`, `test_pk16i_review2.py`. Suche über `rg`, inklusive
`replay_scene → feed` und `Sim.hold_frames → feed`; Beleg:
`real-feed-discovery.json`/`real-feed-search.txt`. Keine volle Suite.

**Sperrquoten/Latenz neu gemessen, exakt wie Runde 2:** 160 Gitterfälle,
beide Sichtrichtungen, je 20 Punkte. Getrennte Würfe (1,8 s): **0/20**
gesperrt, ohne Versatz sowie mit 0,2 s echtem S20-Aufnahmeversatz.
Schneller Sichtwechsel (0,7 s): jeweils **18/20**, gemäß E-41 angenommen.
60 Latenzproben: Meldung nach 0,3/0,4/0,5/0,6/0,7 s bei
0/0,1/0,2/0,3/0,4 s Versatz; zusätzlich zur f8-`feed`-Basis −0,1 bis +0,4 s.
Bis 0,3 s Versatz maximal 0 s zusätzlich; bei 0,4 s maximal +0,4 s.
Runde 3 fügt keine Wartebedingung hinzu. Beide Mess-JSONs stimmen vollständig
mit Runde 2 überein (`measurement-equivalence.json`). Logische Simulationszeit,
kein Nachweis echter USB-/CPU-Latenz.

**Live-Replay einmal am Ende:** alle sieben Sitzungen, Worktree-`vision/src` im
`PYTHONPATH`, `run` und `compare` gegen
`C:/Users/Darts/Projects/CustomDartSoftware/.local/pk16j/pk16k-live`.
**244/244 vollständige Replay-Ergebnisse exakt identisch**, keine verlorenen oder
zusätzlichen Treffer, keine Feldwechsel, keine Vergleichswarnungen/Replayfehler.
`source_unchanged=true`, Kalibrierungsprüfungen unverändert.
Belege unter `.local/pk16k-r3/`: `live-final/summary.json`,
`live-compare/compare.json`, `replay-equivalence.json`. Geprüfte Python-Hashes:
`final-code.json`; Änderungen seit den übernommenen Läufen ausgeschlossen.


## Nachbesserung Runde 2 (Basis f8baa8c)

Uncommittet, **keine Eigenfreigabe**. Review 1 vollständig ausgewertet. Die folgende
Runde ersetzt die unbedingte Zuordnungssperre aus Runde 1 im zeitgestempelten Live-Pfad.

**Ursache:** `CameraRig._publish` stempelt neuen Inhalt mit der monotonen Uhr des
Lesethreads; `LiveSource.frame_metadata()` beschreibt den tatsächlich ausgelieferten
Satz. Der Worker nutzte diese Einzelzeiten bisher nur zur Diagnose/Archivierung.
`DetectionMachine.feed` maß Ruhe mit der Worker-Zeit und `_moved` über alle Kameras.
Damit konnte ein altes Teilbild die letzte Änderung plus Ruhezeit noch nicht abdecken.
Die exakte S15-Schaftänderung des Reviews wird im verkleinerten Bewegungsbild erkannt
(56 geänderte Pixel, Grenze 40); eine zusätzliche 1-Pixel-Variante bleibt darunter
(1 Pixel im Bewegungsbild, 139 im Vollbild). Ein späteres S15+S20-Ergebnis teilte S15 mit dem bekannten Treffer und
umging die `isdisjoint`-Sperre. Reset unmittelbar nach `_lock` wurde mangels `_current`
verworfen. Die 18/20-Gruppensperren nutzten gar keinen zeitlichen Trennungsnachweis.

**Änderung:** Der Worker reicht `source_t` über `feed_timed` an dieselbe Maschine
weiter (bestehende `feed`-Instrumentierung bleibt wirksam). Für die Auswertung muss
`min(source_t aller Kameras) >= letzte Bewegungszeit + settle_s` gelten. Bewegungen
werden in diesem Pfad mit ihrer Aufnahme-/Inhaltszeit geführt; auch Änderungen ab
der vorhandenen `noise_area_px` im Vollbild beginnen die Ruhe neu. Nicht endliche,
stehende, rückläufige, zukünftige oder zu alte Einzelzeiten führen zu
`UNBEKANNT/kamera_zeit_ungueltig`. Ohne Einzelzeiten bleibt der bestehende Replaypfad.
Nach dem Quellen-Zeitvertrag getrennte Episoden lösen keine räumliche Gruppensperre mehr aus:
der Bewegungsbeginn liegt nach der letzten Dartmeldung plus dem bestehenden
`max_frame_gap_s` (1 s), und alle Kameras erfüllen die Ruhebarriere. Innerhalb dieser
möglichen Datenlücke bleibt die Zuordnung neuer Projektionen konservativ. Sie erfasst
auch überlappende Sichten. Einseitiges Wackeln eines bereits bekannten Darts mit
verschwundener Altdartfläche wird unabhängig von diesem Abstand abgesichert.
Der Reset wird bis zum nächsten gültigen ruhigen Bildsatz vorgemerkt,
auch über weitere Bildlücken hinweg. Ein *neuer* Ausfall nach einem Reset behält
weiterhin die unabhängige Worker-Ausfallsperre bis LEER/weiterem Reset.

**Rotbelege:** Neue Reviewauswahl am unveränderten R1-Code: **82 fehlgeschlagen,
11 bestanden** (überlappender Doppelwurf, Reset, Ruhebarriere, 72 Gruppengitterfälle).
Perspektivischer 40°→50°-Wackelfall zusätzlich rot auf dem ersten Zwischenstand.
Eine gesonderte Probe mit isoliertem R1-Guard und bereits neuer Zeitbarriere zeigt
über echte Workerzeilen/Bridge/SQLite **461 statt 481**; der neue Guard hält 481 und
genau einen gespeicherten Dart. Protokolle `.local/pk16k-r2/{review-red,
followup-red,bridge-overlap-red}.txt`. Kein roter Test als grün umgedeutet;
ein anfänglicher Red-Proben-Setupfehler (DB im Git-Baum) wurde vor der echten
Reproduktion durch einen Tempordner außerhalb Git behoben.

Weitere Zwischenstandproben: `timed-followup-red.txt` belegt zwei Fehler (Wackler
mit Einzelzeiten nach längerer Pause, Reset mit vorhandenem, noch nicht zeitlich
ruhigem Satz); beide korrigiert. `small-shaft-red.txt` belegt mit dem originalen
R1-feed die fehlende Bewegungsaktualisierung der 1-Pixel-Variante.
Ein vorhandener Worker-Bindungstest lief isoliert grün, im Dateilauf aber einmal
in sein Timeout. Bei der endlichen Fake-Bildqueue fehlte die Bestätigung der
Bindungsverarbeitung vor der nächsten Bildphase. Jetzt wartet er auf angewendete
Bindungen 2 und 3; seine Assertions sind unverändert (`worker-final-before-ack-failed.txt`).

### Gruppengitter und Restgrenze

Je Richtung S15+S16→S20 und S20→S15+S16, 20 Punkte
`dx=-12..12 Schritt 4`, `dy=-3,0,3`, ohne (0,0), um (0,103).
"Aufnahmeversatz" puffert Bild **und zugehörige Aufnahmezeit**, nicht nur den Inhalt.

| Dauer der ersten Bildphase | Aufnahmeversatz | R2 gesperrt je Richtung | erkannte Folgedarts |
|---|---:|---:|---:|
| 1,8 s, getrennte Ruheepisode | 0 s | **0/20** | 20/20 |
| 1,8 s, getrennte Ruheepisode | 0,2 s (S20) | **0/20** | 20/20 |
| 0,7 s, schneller Sichtwechsel | 0 s | **18/20** | 2/20 |
| 0,7 s, schneller Sichtwechsel | 0,2 s (S20) | **18/20** | 2/20 |

**Seit E-41 vorläufig angenommene Grenze:** Das Ziel 0/20 ohne Versetzung ist für schnelle Sichtwechsel nicht allgemein
erreicht. Die alte Lag-Attrappe rendert alte Boardinhalte mit neuem Rauschen und neuen
Empfangszeiten. Eine zeitliche Barriere kann diese scheinbar frischen Inhalte nicht von
einem neuen nahen Dart unterscheiden. `source_t` ist auch produktiv ein Empfangs-/
Inhaltszeitpunkt, kein Hardwarestempel der Belichtung. Ohne zusätzliche Aufnahme- oder
Zuordnungsinformation bleibt hier die sichtbare Rückfallsperre. Die Quote wird nicht
als behoben dargestellt; der Manager hat diese Rückfallsperre bis zur Hardwaremessung angenommen. Das 1-s-Fenster ist eine
konservative Nutzung der vorhandenen maximalen Bildlücke, keine gemessene USB-Garantie.
`fast_target_probe.py` prüft das 0/20-Ziel auf diesen Messwerten ausdrücklich rot
(`fast-target-red.txt`); die grüne Regressionstabelle ist keine Freigabe dieses Teilziels.

### Meldelatenz (SIMULIERT)

60 kausale 10-Hz-Proben: jede verzögerte Kamera S15/S16/S20, Versatz
0/0,1/0,2/0,3/0,4 s, monotone Zeitursprünge 1/10/100/1000 s. Kontrolle mit dem
unveränderten `feed` aus f8baa8c. Neue Meldung ab erster Bildänderung jeweils nach
0,3/0,4/0,5/0,6/0,7 s. **Zusätzlich −0,1 bis +0,4 s.** Bei Versatz bis 0,3 s
maximal 0 s zusätzlich; bei 0,4 s Versatz kann die Basis schon nach 0,3 s einen
Teilbild-Treffer melden, während die neue Barriere erst nach 0,7 s erfüllt ist.
Damit wird der Richtwert +0,3 s in diesem Fall **überschritten**.

**Seit E-41 vorläufig angenommen:** +0,4 s bei so alten Teilbildern; der Quellversatz
bleibt Prüfpunkt einer gesonderten Aufnahme-/Hardwarearbeit. Keine Ruhebedingung zugunsten
der Latenz gelockert. Die ursprünglichen 15 Proben nur beim Zeitursprung 100 s
hatten diese frühe Basismeldung durch Gleitkomma-/10-Hz-Quantisierung verdeckt;
sie belegen keine allgemeine Latenzgrenze. Gemessen ist logische Quellzeit,
keine USB-/CPU-Latenz. Einzelwerte: `.local/pk16k-r2/latency-phases.json`,
reproduzierbar mit `latency_phases.py`; Gitter in `measurements.json`/`measure.py`.

### Abschlussprüfungen Runde 2

Dateien jeweils einzeln/seriell, Hauptprojekt-venvs, pytest aus `vision/` bzw.
`app/`, eigene `--basetemp`-Verzeichnisse außerhalb Git, Datenvariablen laut Auftrag.

| Datei | Ergebnis / Sekunden |
|---|---|
| Vision `test_pk16k_camera_outage.py` | 342 bestanden / 97,03 |
| Vision `test_detection_machine.py` | 89 / 122,27 |
| Vision `test_live_worker.py` | 57 / 52,73 |
| Vision `test_pk16c_entnahme.py` | 28 + 3 bekannte xfail / 145,54 |
| Vision `test_pk16c_review1.py` | 14 / 56,99 |
| Vision `test_detection_safety_sweep.py` | 94 + 1 erwarteter Skip / 575,54 |
| Vision `test_reference_recapture.py` | 125 / 125,54 |
| Vision `test_cameras_health.py` | 57 / 6,10 |
| Vision `test_live_source.py` | 15 / 0,68 |
| App `test_pk16k_camera_outage.py` | 36 / 3,38 |
| App `test_live_bridge.py` | 70 / 7,17; bestehende Starlette-Warnung |

Abschlussauswahl **927 bestanden, 3 bekannte xfail, 1 erwarteter Skip**, kein XPASS.
Keine volle Suite. Nach den letzten Korrekturen wurden die zeitabhängigen Matrix-,
Worker- und Neuaufnahmefälle erneut vollständig geprüft. Der ohne Einzelzeiten
arbeitende Maschinen-/Sweep-Pfad bleibt durch diese letzten Korrekturen unverändert.
`git diff --check` ohne Befund. Alle Rohprotokolle unter `.local/pk16k-r2/`.

**Live-Replay einmal vollständig am Ende:** alle sieben Sitzungen, 244 Captures,
gegen `C:/Users/Darts/Projects/CustomDartSoftware/.local/pk16j/pk16k-live`:
keine verlorenen/zusätzlichen Treffer, keine Feldwechsel, **alle 244 vollständigen
Replay-Ergebnisse exakt identisch** (einschließlich Lage, Qualität, Gründen und
Beobachtungen). Keine Replayfehler, Quellinventar unverändert, gleiche Kalibrierprüfungen.
Artefakte: `.local/pk16k-r2/live-final`, `live-compare`, `replay-equivalence.json`.
Ein erster Aufruf scheiterte bereits bei der Kalibrierungsinventur an Sandbox-Leserechten;
erst nach der Lesefreigabe wurde ein vollständiger Lauf verarbeitet. Es gab keine
Replay-/Feldabstimmung. Der Snapshot-Adapter benutzt `_evaluate` direkt; er belegt
Erkennungsidentität, während die Zeitbedingungen durch die Sequenzmatrix geprüft werden.

## Historischer Stand Runde 1

14.11.2026, `feature/pk16k-ausfall`, Basis `88618a8`. **SIMULIERT**,
uncommittet, unabhängiges Review/Managerentscheidung ausstehend. Bezug: F-23,
E-38/E-39/E-40/E-40a, PK-16b W04/W10 und PK-16c Wiederanlauf.

## Aufbau und Matrix

`vision/tests/test_pk16k_camera_outage.py`: Seed **16011**, 256×256-Bilder,
Quellzeit ohne Schlafen. Echte `FrameHealth`, `CameraRig._publish`,
`IdentifiedRigSource`, `DetectionMachine`, Worker-`_step` und JSON-Ausgabe.
Kein Kameratreiber/Lesethread; Identifikation und Kompensation sind Fakes.
Archiv-I/O wird an `publish` injiziert; vorhandene Neuaufnahmetests ergänzen
die Prüfung mit echtem temporärem PNG-Archiv. Sieben Fälle leiten tatsächliche
Worker-Zeilen durch die Bridge bis in Spielkern/SQLite und Wiederherstellung.
Die separate App-Datei prüft zusätzlich manuelle Eingabe und drei gespeicherte Darts.

Jede Zelle wird mit **Lesefehler (`None`), Schwarzbild und eingefrorenem Inhalt**
gerechnet. `G` = alle drei Varianten bestanden: kein Dart beim Ausfall, kein
Phantom/Duplikat bei Rückkehr, Ausfallstatus sichtbar, kein Referenzaustausch aus
ungültigen Daten, nach bestätigtem LEER genau ein Folgedart. Nach Ausfall bei
belegtem Board bleibt die Automatik zunächst gesperrt. Bereits ausgegebene Treffer
bleiben erhalten; ein noch nicht erkannter Wurf muss gegebenenfalls manuell ergänzt werden.

| Phase / ausgefallene IDs | S15 | S16 | S20 | S15+S16 | S15+S20 | S16+S20 | alle |
|---|---|---|---|---|---|---|---|
| Ruhe / LEER | G | G | G | G | G | G | G |
| Bewegung / Hand-Wurfphase | G | G | G | G | G | G | G |
| Dart erschienen, noch vor Auswertung | G | G | G | G | G | G | G |
| Treffer ausgegeben, noch nicht entnommen | G | G | G | G | G | G | G |
| Entnahme, LEER noch unbestätigt | G | G | G | G | G | G | G |
| Leerbildprüfung / Recapture | G | G | G | G | G | G | G |
| Während Archivierung vor Austausch | G | G | G | G | G | G | G |

Zusätzlich: alle sieben Mengen bei 0,49/0,51 s Inhaltsalter und Lesefehler-Rückkehr;
identischer Inhalt trotz neuer Empfangszeiten; Grenze 15/16 identische Bilder;
stehende, rückläufige und NaN-Einzelzeit für jede Kamera; zeitversetzte
Kamerainhalte um 0,2/0,4/0,7 s für alle sechs echten Teilmengen; Indexpermutation
nach Ausfall mit neuer Generation/Identitätsbestätigung; zweiter Recapture nach
abgebrochenem Archiv. Unterschiedliche, aber pro Kamera fortschreitende Zeiten
bleiben erlaubt. Nicht fortschreitende Zeiten senken die letzte gültige Zeit nicht.

Die laufende Leerreferenz wird nach Entnahme erneuert, die feste Erkennungsreferenz
bleibt erhalten. Ein abgebrochenes Archiv lässt den gesamten alten Automaten
installiert; eine spätere erfolgreiche Neuaufnahme baut ihn gemeinsam neu auf.
Weniger Sichten ergeben in den Proben höchstens `UNSICHER`; der Live-Quellpfad
verlangt weiterhin drei gesunde Kameras. PK-16i-2-Ablation ist keine Ausfallfreigabe.

## Rot belegte Befunde und Korrekturen

1. **PK-16i-2-Nachtrag:** Exakte Review-Geometrie (S15/S16 bei (0,130), S20
   bei (0,230), S20-Endpunktbudgets 1e200, übrige Felder Standard) wirft bei
   `budget ** 2` `OverflowError`. Nicht endlich darstellbare Drittachseninformation
   wird jetzt verworfen, Referenz (0,130) und `UNSICHER/endpunkt` bleiben erhalten.
   Der Normalfall verwendet weiterhin `** 2` mit identischer Rechenfolge.
2. **Einzelzeit übergangen:** Neun rote Fälle: Nur das gesamte Zeitstempeltupel
   wurde auf Änderung geprüft. Eine stehende/rückläufige/NaN-Kamera konnte mit
   frischen Nachbarn erneut geliefert werden. Jetzt sind endliche und je Kamera
   streng fortschreitende Inhaltszeiten nötig. Ein Generationswechsel erzwingt
   wie bisher zuerst `None` und neue Identitätsprüfung.
3. **Doppelt gezählter Dart:** Sechs rote Fälle bei 0,7 s versetzten Inhalten:
   Erste Sichten erzeugen Dart 1, spätere komplementäre Sichten desselben Darts
   erzeugen Dart 2. Jetzt sperrt die Maschine bei geometrisch kompatiblen,
   disjunkten Sichten mit `UNBEKANNT/kamera_zuordnung_unklar` bis LEER/Reset.
   Bekannte Darts bleiben erhalten. Genutzt werden vorhandene Nähe-/Achsbudgets;
   keine neue Erkennungsschwelle, keine Änderung an `observe.py` oder Fusionsteil B.
   Sechs Gegenproben mit anderem Einstichpunkt bleiben erkennbar. Gemeinsame
   Kameras laufen durch den bisherigen Folgedartpfad.

Rot-/Grünprotokolle liegen in `.local/pk16k/`. Zwischenlauf des neuen App-Tests:
Zunächst falsche Testannahme, dass `MatchView.darts` nur den aktuellen Visit enthält;
berichtigt auf Erhalt beider Visits. Kein Produktbefund. Ein bestehender Worker-Test
wartete auf irgendein altes LEER und scheiterte einmal (56 bestanden). Er wartet
jetzt auf LEER unter der erwarteten letzten Bindung 3; Assertions unverändert.
Erster App-Setupversuch
scheiterte an Windows-Rechten des Standard-pytest-Tempordners; danach eigene Tempordner.

## Offene Produktfragen und Grenzen

- **Wurf während Datenlücke:** Ohne Bildbeleg nicht rekonstruierbar. Bestehend:
  manuell nachtragen, Board leeren oder ausdrücklich resetten. Optionen:
  bestehende manuelle Klärung beibehalten oder verpflichtenden Abgleichdialog
  nach Rückkehr einführen. Keine automatische Trefferrekonstruktion implementiert.
- **Komplementäre Sichten:** Ein echter zweiter Dart nahe/am Achsenkorridor des
  ersten kann ebenfalls ununterscheidbar sein und wird vorsichtshalber gesperrt.
  Optionen für später: manuelle Klärung oder gesondert belegte Zuordnungsstrategie;
  kein automatisches Zusammenführen und keine zweite Buchung ohne Nachweis.
- **Wiederöffnen/andere Indizes:** Geprüft sind Rückkehr neuer Bilder und
  Identitäts-Rebinding innerhalb der drei konfigurierten Indizes. `CameraRig`
  öffnet fehlgeschlagene Handles derzeit nicht neu; ein harter USB-Ausfall kann
  einen Worker-Neustart erfordern. Neue Indizes außerhalb der konfigurierten
  Menge benötigen neue Konfiguration/Neustart. Automatisches Wiederöffnen bzw.
  Indexsuche und deren UX bleiben eine gesonderte Produkt-/Lifecyclefrage.
- Kein Qualitäts- oder Latenznachweis für reale Würfe. Fakes ersetzen Bildidentität,
  Homographiekompensation und Archiv-I/O der neuen Matrix. Einzelkameras können
  ein falsches Achsenende vorschlagen; geprüft werden Zählung und sichere Qualität,
  keine neue Einzelkamera-Feldgarantie. Beliebig alte gepufferte Inhalte mit
  plausiblen neuen Inhaltszeiten sind nicht allgemein durch CRC/Zeit prüfbar.
- **Simulation ≠ echter USB-Ausfall am Dell.** Kein Kamerazugriff (E-39), keine
  Originaldaten-/Kalibrierungs-/Ground-Truth-Änderung, keine Holdout-Daten.

## Ausgeführte Prüfungen

Alle Dateien einzeln in getrennten Prozessen, nacheinander; Hauptprojekt-venvs,
Start aus `vision/` bzw. `app/`, `-q --tb=short`, jeweils eindeutiges
`--basetemp` unter `%TEMP%`. Datenvariablen gemäß Auftrag. Keine volle Vision-Suite.

| Bereich / Datei | Ergebnis |
|---|---|
| Vision `test_pk16k_camera_outage.py` | 232 bestanden, 62,27 s |
| Vision `test_detection_fuse.py` | 92 bestanden |
| Vision `test_pk16i2_fusion.py` | 98 bestanden |
| Vision `test_live_source.py` | 15 bestanden |
| Vision `test_cameras_health.py` | 57 bestanden |
| Vision `test_detection_machine.py` | 89 bestanden |
| Vision `test_live_worker.py` | 57 bestanden |
| Vision `test_pk16c_entnahme.py` | 28 bestanden, 3 bekannte strikte xfail |
| Vision `test_reference_recapture.py` (Auswahl) | 23 bestanden, 102 abgewählt |
| App `test_pk16k_camera_outage.py` | 36 bestanden |
| App `test_live_bridge.py` | 70 bestanden, 1 bestehende Starlette-Warnung |

**797 bestanden, 3 bestehende xfail**, kein XPASS. Die Neuaufnahmeauswahl war
`-k 'camera_loss_during_archive or recapture_rejects_rebinding_while_archiving or
camera_freshness_is_required or long_archive_with or single_missing_set'`.
Protokolle `.local/pk16k/test-*.txt` und `app-test*.txt`. Rote Zwischenstände
bleiben gesondert erhalten; keine komplette Suite und kein Hardware-Abnahmenachweis.
