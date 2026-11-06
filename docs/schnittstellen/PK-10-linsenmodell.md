# PK-10b Schnittstelle Linsenmodell (Version 2, implementiert)

Grundlage: `docs/m3/PK-10-linsenmodell-analyse.md` (REPLAY). Entscheidung E-17. Ziel: genauere Abbildung Board ↔ Bild und reproduzierbare Neukalibrierung aus Leerbildern, ohne produktive Kalibrierungen zu überschreiben. Die Spitzenortung ist nicht Teil dieses Pakets (PK-05c).

## Modell `homography_radial_v1`
`u = H_u(board_mm)`, `v = u - c`, `r² = v·v / s²`, `pixel = c + v(1 + k1 r² + k2 r⁴)`. Vorgabe: `c=(640,360)`, `s=640`, `k2=0`. Kein volles K, kein Restfeld.

## Datei
Optionaler Block `projection` (siehe Analyse) mit `model`, `homography_undistorted`, `center_px`, `scale_px`, `k1`, `k2`, dazu `schema_version: 2`, `fit` (Bildhashes, Fit-Parameter, Geometriekonvention, Kreuzvalidierung in mm). `homography` bleibt als Näherung für ältere Leser. Dateien ohne `projection` verhalten sich exakt wie bisher. Unbekanntes `model` oder nicht endliche Werte: `CalibrationError`.

## `CameraCalibration`
- Neues optionales Feld `projection`. `to_image`, `to_board`, `mm_per_px` berücksichtigen es (`mm_per_px` aus dem vollständigen Jacobian). `to_board` invertiert die Radialabbildung mit Abbruch nach Residuum; nicht konvergent oder nicht monoton: `CalibrationError`.
- Jeder Code, der `homography` direkt verwendet (`validate`, `geometry`, `session`, Detection), arbeitet danach über die vollständige Abbildung.

Öffentliche Python-Signaturen (`localdarts_vision.calibration`, Implementierung in `model.py`):

```python
RadialProjection(homography_undistorted: np.ndarray,
                 center_px: tuple[float, float], scale_px: float,
                 k1: float, k2: float = 0.0,
                 model: str = "homography_radial_v1")
CameraCalibration(camera_id, homography, image_size, created_at, rms_px, source,
                  projection: RadialProjection | None = None, metadata: dict = ...)
load_calibration(path) -> CameraCalibration
save_calibration(path, calibration: CameraCalibration, *, fit=None) -> None
CameraCalibration.to_image(points_mm) -> np.ndarray
CameraCalibration.to_board(points_px) -> np.ndarray
CameraCalibration.mm_per_px(point_mm) -> float
CameraCalibration.undistort(points_px) -> np.ndarray
CameraCalibration.cropped(offset_px, image_size) -> CameraCalibration
```

Punktsequenzen ergeben Arrays der Form `(N, 2)` in float64. `mm_per_px` nimmt ein Koordinatenpaar. `projection` ist entweder `None` oder `RadialProjection`; `mapping_homography` liefert H_u, bei Legacy H. Der Loader erhält unbekannte Metadaten inklusive `points` und Provenienz in `metadata`. Der Writer erhält diese Felder und ersetzt Modellfelder durch die aktuellen Werte; ein übergebenes JSON-kompatibles `fit`-Dict wird unverändert gespeichert. Bei Projektion schreibt er Schema 2 und `undistorted=false`. Der Writer liest die Quelldatei nicht erneut; der CLI schützt vorhandene Ausgaben.

Die radiale Inverse verwendet begrenzte Newton-Schritte mit Bisektionsrückfall und bricht bei einem radialen Pixelresiduum unter `1e-11` px ab, spätestens nach 60 Iterationen. Die unverzeichnete radiale Domäne reicht bis zum 1,5-fachen maximalen Eckabstand von `center_px`, normiert durch `scale_px`. Die Ableitung muss auf der gesamten Domäne positiv sein; Pixel außerhalb ihres radialen Bildes werden abgelehnt. Dies ist eine numerische Domäne, keine Genauigkeitszusage außerhalb der vermessenen Boardfläche. Die inverse H-Matrix wird je Kalibrierobjekt zwischengespeichert.

## Baseline und Drift
- Die Baseline bindet die vollständige Abbildung samt Bildgröße. Dateien ohne `projection` behalten ihre bisherige Bindung.
- `compensate`: Merkmale vor dem Homographie-Fit entzerren, Korrektur in der entzerrten Domäne. `SessionCalibration` liefert dieselben Methoden wie `CameraCalibration`, damit Detection nichts unterscheiden muss.

`SessionCalibration.to_image(points_mm)`, `.to_board(points_px)`, `.mm_per_px(point_mm)` und `.cropped(offset_px, image_size)` tragen die Session-Korrektur. `base`, `correction`, `drift_px` und die Legacy-Näherung `homography` bleiben verfügbar. Bei Projektion gilt `D(C_u H_u(board))`. RANSAC verwendet die bestehende 3-px-Schwelle in **entzerrten** Pixeln (Legacy: rohe Pixel). Maske und maximale Drift werden im Rohbild mit vollständig projizierten Stützpunkten beurteilt. Die Korrektur wird nicht gespeichert.

Die neue Baseline-Bindung umfasst Modellname, H_u, Zentrum, Skala, beide Koeffizienten, Bildgröße und die versionierte Konvention `ring_midlines_and_sector_transitions_v1`. Der bestehende Feldname `homography_hash` bleibt; reine H-Dateien verwenden unverändert den bisherigen normalisierten H-Hash. `cropped` verschiebt bei radialer Projektion sowohl H_u als auch das radiale Zentrum; Detection verwendet dadurch dieselbe vollständige Abbildung in Ausschnitten.

## Fit
`calibration/fit.py` (auch aus `localdarts_vision.calibration` exportiert):

```python
fit_projection(images, start: CameraCalibration, geometry: BoardGeometry, *,
               max_start_shift_mm=20.0, min_sectors=14,
               max_cv_rms_mm=1.5, max_train_rms_mm=1.5,
               max_image_rms_mm=1.8) -> FitResult
FitResult(status: FitStatus, calibration: CameraCalibration | None,
          details: str, report: dict)
FitStatus.ANGENOMMEN
FitStatus.ABGELEHNT
```

`images` ist eine Sequenz von BGR-uint8-Arrays in `start.image_size`, keine Dateipfade. Kantenpunkte auf Ringmittellinien und Sektorübergängen, Normalbedingungen, Huber-Gewichte ab 1,5 mm, gemeinsamer Fit von H_u und k1 bei festem Zentrum/Skala und k2=0. Ringmittellinien entstehen aus gepaarten halben Farbkontrasten im Startchart; Sektordrähte aus halbem Helligkeitskontrast. Das radiale Suchfenster reicht 40 mm über jede Bandgrenze hinaus. Sektorabdeckung verlangt radiale und tangentiale Beobachtungen je Sektor.

Fünffache räumliche Kreuzvalidierung hält jeweils vier zusammenhängende Sektoren samt sämtlichen Radien aus **allen** Bildern zurück. Jeder Fold trainiert eine gemeinsame Abbildung auf den übrigen Sektoren aller Bilder; Wiederholbilder sind keine unabhängige Validierung. Jeder Fold enthält `held_out_sectors` (Indizes 0..19), `rms_mm` und `homography_rms_mm`. Letzteres ist die **unveränderte Legacy-H des Starts**, kein neu gefitteter H-Vergleich; beide Werte verwenden dieselben Testkanten. `report` enthält außerdem `image_hashes` (SHA-256 der dekodierten BGR-Bytes, sortiert), `parameters` einschließlich Qualitätsgrenzen, `geometry`, `sectors_used`, gemessenen `max_start_shift_mm`, `normal_rms_mm`, `image_rms_mm` (Bildhash → RMS unter dem gemeinsamen finalen Modell) und `cross_validation` mit `folds` und den RMS-Aggregaten. Überschreitungen liefern `cv_zu_gross`, `rest_zu_gross` oder `bewegung_zwischen_bildern`. Diese Werte messen sichtbare Geometriekanten, keine Treffergüte.

Deterministisch einschließlich Bildreihenfolge. Zunächst sucht der Fit eine grobe Translation innerhalb 12 px (Raster 2 px) mit robusten Normalbedingungen und extrahiert die Kanten im korrigierten Startchart erneut. `coarse_translation_px` dokumentiert die Korrektur. Der Fit prüft danach den maximalen Abstand `search_start.to_board(candidate.to_image(support)) - support` auf Bull und Stützringen bis zum Doppelaußenring (3°-Schritte). Überschreitet er `max_start_shift_mm` oder bleibt zu wenig Sektorabdeckung, folgt `ABGELEHNT`, `calibration=None` und ein Grund in `details`.

Die Fremdobjektprüfung vergleicht Aufnahmen im gemeinsamen entzerrten Boardchart (1 mm Raster) miteinander und mit robusten Lab-Farbverteilungen der erwarteten Zellen je Sektor und Ring. Die vier Boardfarben werden zusätzlich über die Zellen hinweg verglichen, damit vollständig verdeckte Einzelzellen nicht ihre eigene Referenz bilden. Draht-/Farbgrenzen und schmale Interpolationssäume bleiben aus der Flächenprüfung ausgenommen. Zusammenhängende Abweichungen ab 20 mm² bei mindestens 10 mm Ausdehnung ergeben `fremdobjekt_verdacht`; die Flächen je Bild stehen unter `foreign_objects`. Das ist eine geometrische Bildprüfung, kein universeller Objekterkenner; sehr kleine oder farblich ununterscheidbare Verdeckungen bleiben eine Grenze. Das Overlay ist weiterhin visuell zu prüfen. Die Funktion liest und schreibt keine Dateien.

## Werkzeug
`python -m localdarts_vision calibrate-fit --camera S15 --images <Ordner> --start <board.json> --out <Ordner> --confirm-board-empty` veröffentlicht `board.json`, `baseline.json`, `board_reference.png`, `overlay.png` (Ringe und Drähte im Bild) und `fit-report.json` in einem **neuen** Ordner. Jeder bestehende Zielordner, insbesondere eine bestehende `board.json`, führt vor dem Fit zum Abbruch. Die Kamera-ID muss zur Startdatei passen. Referenz ist das nach BGR-Hash erste Leerbild; jedes Eingabebild muss die Fit- und Fremdobjektprüfung bestehen. Fit, Baseline und PNG-Kodierung werden vor dem Schreiben geprüft. Alle Artefakte entstehen in einem temporären Nachbarordner; erst ein abschließendes Umbenennen veröffentlicht den vollständigen Zielordner. Schreibfehler und Unterbrechungen hinterlassen keinen Zielordner; bei einem harten Prozessabbruch kann ein unveröffentlichter Tempordner verbleiben. Abgelehnte Fits erzeugen keine `board.json`. Erfolg: Exitcode 0, Verweigerung/Fehler: 1. Identische Eingaben ergeben identische Ausgaben bis auf Zeitstempel. Kein Kamerazugriff; Bilder liefert ein getrennter Schritt.

## Nachtrag nach Codex-Runde 1 (06.11.2026)
Review: `.local/reviews/pk-10b-review-1.md`. Festlegungen:
1. **Qualitätsgrenzen:** `max_cv_rms_mm=1.5`, `max_train_rms_mm=1.5` (Messung: 0,69 bis 0,84 mm CV). Darüber `ABGELEHNT`, Gründe `cv_zu_gross`, `rest_zu_gross`.
2. **Kreuzvalidierung:** Sie bewertet das ausgegebene Modell: Alle Bilder fließen gemeinsam ein, zurückgehalten werden ganze Sektorblöcke. Zusätzlich wird der Restfehler je Bild unter dem gemeinsamen Modell gemessen; `max_image_rms_mm=1.8`, Grund `bewegung_zwischen_bildern`.
3. **Fremdobjekte:** Fit prüft Bilder gegen Abweichungen untereinander (Bewegung im Satz) und gegen das erwartete Boardmuster im entzerrten Bild (Zellen je Sektor und Ring). Grund `fremdobjekt_verdacht`. Hand und Dart im Bild führen zu `ABGELEHNT`; die vorhandenen Leerbilder bleiben `ANGENOMMEN`. `overlay.png` bleibt zusätzlich zur Sichtprüfung nötig.
4. **Starttoleranz:** Vor dem Fit läuft eine grobe Translationssuche bis 12 px; `max_start_shift_mm` zählt erst danach und liegt bei 20. Ein Start, der um ±6 px in x oder y danebenliegt, ist auf den echten Leerbildern anzunehmen. Falsche Kameras bleiben abgelehnt.
5. **Atomar:** Das Werkzeug schreibt alles in einen Temp-Ordner neben dem Ziel und benennt ihn zuletzt um. Ein abgebrochener Lauf hinterlässt keinen Zielordner.

## Nachtrag nach Codex-Runde 2 (06.11.2026)

Review: `.local/reviews/pk-10b-review-2.md`, letzter offener Befund 3. Die Aussage aus Runde 1, dass jeder Dart zur Ablehnung führt, gilt nicht: Dünne Darts können trotz Fremdobjektprüfung unerkannt bleiben. Es gibt keinen zuverlässigen Bildbeweis für ein leeres Board. Ein Dart im Bildsatz macht die Leerreferenz fragwürdig; die Geometrie bleibt durch räumliche Kreuzvalidierung (CV) und die unveränderten Qualitätsgrenzen geprüft. Ein angenommener Fit bestätigt daher keine dartfreie Referenz.

Die Absicherung erfolgt über ausdrückliche Nutzerbestätigung eines leeren Boards in **allen** Eingabebildern und anschließende Overlay-Sichtprüfung. `calibrate_fit(*, camera, images, start, out, confirm_board_empty: bool = False)` bricht ohne `confirm_board_empty=True` mit `CalibrationError` ab, bevor ein Fit läuft oder Dateien geschrieben werden. Die CLI verlangt dafür `--confirm-board-empty` (`store_true`); ohne Option folgen eine klare Meldung und Exitcode 1. Die Bestätigung umgeht keine Qualitätsprüfung: Abgelehnte Fits bleiben abgelehnt.

`fit-report.json` und der `fit`-Block von `board.json` erhalten denselben zusätzlichen Eintrag:

```json
"board_empty": {
  "confirmed_by_user": true,
  "confirmed_at": "<ISO-8601 UTC>",
  "limitation": "Bildprüfung schließt dünne Darts nicht aus; Bestätigung und Overlay-Sichtprüfung nötig"
}
```

Nach Erfolg gibt die CLI den Pfad von `overlay.png` und den Hinweis auf die nötige Sichtprüfung aus. Nutzer müssen Overlay und Leerreferenz auf Darts und andere Fremdobjekte prüfen; der Zeitstempel dokumentiert die Bestätigung, keinen automatisch erbrachten Leerbildnachweis.
