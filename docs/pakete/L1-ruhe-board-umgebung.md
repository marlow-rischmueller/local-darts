# L1 – Leerbild-Übernahme und Ruheprüfung robust (kritisch, Erkennung)

Anlass: HW1 (28.11.) – 16 von 18 Leerbild-Übernahmen abgelehnt („Board während Leerbildaufnahme verändert“), Freigabe nach
dem Ziehen gefühlt zu lang. Bericht `docs/analysen/bericht-2026-11-28-hw1.md`.

## Ursache (REPLAY, HW1-Aufnahmen `AKTUELLE_HARDWARE`)
Das Bewegungsmaß `DetectionMachine._moving_cameras` (`vision/src/localdarts_vision/detection/machine.py`) zählt geänderte
Pixel im **ganzen** verkleinerten Kamerabild. Kamera S15 sieht oberhalb des Boards Wand/Schrankecke; dort ändert sich die
Helligkeit zeitweise (A14: 4–39 % der Bildpaare ≥ 40 px). Vorversuch `.local/hw1/bewegung_roi.py` (Maske = Boardebene
Radius 260 mm, um 30 px dilatiert, im verkleinerten Bild angewandt):

| Aufnahme | ganzes Bild (Anteil Paare mit Bewegung, max px) | Board-Umgebung |
|---|---|---|
| A14 leer, S15, 0,4 s | 39 %, 374 | 0 %, 0 |
| A1/A2/A9/A10 leer bzw. Person vorbei | 0 % | 0 % |
| A3 Hand, 0,2 s | 15–38 % | 14–26 % (bleibt erkannt) |
| A12 Lichtwechsel | 28–93 % | 27–90 % (bleibt erkannt) |

Dasselbe Maß setzt im Spiel die Ruhe vor LEER zurück (`empty_confirm_s` = 1 s) → gleiche Ursache für lange Freigabe.

## Festlegungen
1. **Bewegungsmaß nur in der Board-Umgebung** je Kamera: Pixel, deren Boardebenen-Radius ≤ `motion_roi_radius_mm` (Vorgabe
   260 mm; Board-Außenrand ≈ 225 mm) liegt, plus Dilatation `motion_roi_dilate_px` (Vorgabe 30 px im Vollbild, deckt
   herausragende Darts/Hände). Maske einmal je Kalibrierung (inkl. kompensierter Homographie) berechnen und auf die
   verkleinerte Auflösung bringen. Konfigurierbar in `DetectionConfig`; Schwelle `motion_threshold`/`motion_min_px`
   unverändert. Gilt überall, wo `_moving_cameras`/`_moved` verwendet wird (Spiel-Ruhebarriere, Recapture-Ruhe,
   Recapture-Prüfung `live.py` `_recapture_step`).
2. **Sicherheit unverändert:** Objektveto, Vollbild-Leerprüfung (`refresh_confirmed_empty`, Schlusstor E-83/E-84),
   manuelle Leerbild-Bestätigung bleiben wie sie sind. Keine automatische Leerfreigabe (M1 abgelehnt). Kein Pfad darf
   LEER früher oder mit weniger Prüfungen erreichen als bisher, außer dass Bewegung **außerhalb** der Board-Umgebung
   die Ruhe nicht mehr unterbricht. Darts im Zahlenring/Surround liegen innerhalb der Maske.
3. **Diagnose:** Bei Ablehnung „Board verändert“ (alle drei Stellen in `live.py`) Kennzahlen je Kamera ins Ereignis
   (`measurements.motion`: geänderte Pixel in Maske, Stelle der Ablehnung). Keine Bilder zusätzlich speichern.
4. **Licht-Hinweis:** Ist bei einer Ablehnung in allen Kameras ein großer Teil der Maske geändert (Vorgabe ≥ 25 %) oder
   scheitert die Driftbestimmung (zu wenige Inlier), lautet die Meldung zusätzlich „Starke Helligkeitsänderung – Lichtring
   / Board-Licht prüfen.“ Rein textlich, keine Logikänderung.
5. Kleinste Änderung; keine neuen Abhängigkeiten.

## Abnahme
- Tests zuerst (eigener Commit): Maske (synthetisch: Bewegung nur außerhalb → keine Bewegung; Hand-/Dartbewegung in der
  Board-Umgebung → Bewegung; Rand des Zahlenrings/Surrounds liegt in der Maske); Recapture scheitert nicht mehr an
  Hintergrundbewegung, scheitert weiter bei Bewegung auf dem Board; Diagnosefelder; Licht-Hinweis.
- Echtdaten-Test (überspringen, wenn Daten fehlen; Pfad per Umgebungsvariable `LOCALDARTS_HW1_DATA`, Standard
  `%USERPROFILE%\LocalDartsData\hw1`): HW1 A1/A2/A9/A10/A14 → 0 Paare mit Bewegung (0,2 s und 2,6 s Abstand); A3, A12 → Bewegung erkannt.
- Regressionsnachweis: alle Vision-Testdateien, die `_moved`/`_moving_cameras`/Ruhe nutzen (mind. `test_detection_motion`,
  `test_detection_machine`, `test_reference_recapture`, `test_live_worker`, `test_live_object_veto`, `test_pk16k_*`,
  `test_replay_timing`, `test_dataset_regressions`, `test_autofreigabe_replay`) grün mit Echtdaten. Bestehende Assertions
  nicht abschwächen; wo ein Test ganzes-Bild-Verhalten festschreibt, begründet anpassen. Replay der Echtaufnahmen
  (live501, Datensätze) vorher/nachher: Wurferkennung (Segmente, Anzahl Darts, LEER-Entscheidungen) identisch oder
  jede Abweichung einzeln begründet.
- Unabhängiges Review in frischer Session.

## Danach
Hardware-Gegentest (≈ 5 min, nur nach Bereitschaftsmeldung): Leerbild 5× übernehmen, 1 Leg spielen, Freigabezeit messen.
