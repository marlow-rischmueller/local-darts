# PK-10b Schnittstelle Linsenmodell (Version 1)

Grundlage: `docs/m3/PK-10-linsenmodell-analyse.md` (REPLAY). Entscheidung E-17. Ziel: genauere Abbildung Board ↔ Bild und reproduzierbare Neukalibrierung aus Leerbildern, ohne produktive Kalibrierungen zu überschreiben. Die Spitzenortung ist nicht Teil dieses Pakets (PK-05c).

## Modell `homography_radial_v1`
`u = H_u(board_mm)`, `v = u - c`, `r² = v·v / s²`, `pixel = c + v(1 + k1 r² + k2 r⁴)`. Vorgabe: `c=(640,360)`, `s=640`, `k2=0`. Kein volles K, kein Restfeld.

## Datei
Optionaler Block `projection` (siehe Analyse) mit `model`, `homography_undistorted`, `center_px`, `scale_px`, `k1`, `k2`, dazu `schema_version: 2`, `fit` (Bildhashes, Fit-Parameter, Geometriekonvention, Kreuzvalidierung in mm). `homography` bleibt als Näherung für ältere Leser. Dateien ohne `projection` verhalten sich exakt wie bisher. Unbekanntes `model` oder nicht endliche Werte: `CalibrationError`.

## `CameraCalibration`
- Neues optionales Feld `projection`. `to_image`, `to_board`, `mm_per_px` berücksichtigen es (`mm_per_px` aus dem vollständigen Jacobian). `to_board` invertiert die Radialabbildung mit Abbruch nach Residuum; nicht konvergent oder nicht monoton: `CalibrationError`.
- Jeder Code, der `homography` direkt verwendet (`validate`, `geometry`, `session`, Detection), arbeitet danach über die vollständige Abbildung.

## Baseline und Drift
- Die Baseline bindet die vollständige Abbildung samt Bildgröße. Dateien ohne `projection` behalten ihre bisherige Bindung.
- `compensate`: Merkmale vor dem Homographie-Fit entzerren, Korrektur in der entzerrten Domäne. `SessionCalibration` liefert dieselben Methoden wie `CameraCalibration`, damit Detection nichts unterscheiden muss.

## Fit
`calibration/fit.py`: `fit_projection(images, start, geometry) -> FitResult`. Kantenpunkte auf Ringmittellinien und Sektorübergängen, Normalbedingungen, Huber-Gewichte, gemeinsamer Fit von H und k1, räumliche Kreuzvalidierung über zusammenhängende Sektoren. Deterministisch. Weicht die Abbildung vom Start stärker ab als `max_start_shift_mm` oder bleibt zu wenig Sektorabdeckung, Ergebnis `FitStatus.ABGELEHNT` mit Grund, nie eine stille Datei.

## Werkzeug
`python -m localdarts_vision calibrate-fit --camera S15 --images <Ordner> --start <board.json> --out <Ordner>` schreibt `board.json`, Baseline, `overlay.png` (Ringe und Drähte im Bild) und `fit-report.json` in einen **neuen** Ordner. Bestehende `board.json` am Ziel: Abbruch. Identische Eingaben ergeben identische Ausgaben bis auf Zeitstempel. Kein Kamerazugriff; Bilder liefert ein getrennter Schritt.
