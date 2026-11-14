# PK-16k – Kameraausfall im Live-Worker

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
