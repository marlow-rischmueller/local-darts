# PK-16k – Kameraausfall im Live-Worker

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

**Offen:** Das Ziel 0/20 ohne Versetzung ist für schnelle Sichtwechsel nicht allgemein
erreicht. Die alte Lag-Attrappe rendert alte Boardinhalte mit neuem Rauschen und neuen
Empfangszeiten. Eine zeitliche Barriere kann diese scheinbar frischen Inhalte nicht von
einem neuen nahen Dart unterscheiden. `source_t` ist auch produktiv ein Empfangs-/
Inhaltszeitpunkt, kein Hardwarestempel der Belichtung. Ohne zusätzliche Aufnahme- oder
Zuordnungsinformation bleibt hier die sichtbare Rückfallsperre. Die Quote wird nicht
als behoben dargestellt; Klärfrage an den Manager gestellt. Das 1-s-Fenster ist eine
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

**Offen:** +0,4 s bei so alten Teilbildern akzeptieren oder den Quellversatz in einer
gesonderten Aufnahme-/Hardwarearbeit reduzieren. Keine Ruhebedingung zugunsten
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
