# PK-04 Schnittstelle Kalibrierung (Version 1)

Paket `localdarts_vision.calibration`. Nur numpy und OpenCV. Anforderungen: CAL-BASE-001, Fälle SYS-10, SYS-11. Vorhandene Kalibrierungen liegen als `board.json` vor; die Homographie bildet **Board-Millimeter auf Bildpixel** ab, +y zeigt zur 20, Ursprung ist der Bull.

```python
# board.py: reine Geometrie
SEGMENT_ORDER = (20, 1, 18, 4, 13, 6, 10, 15, 2, 17, 3, 19, 7, 16, 8, 11, 14, 9, 12, 5)   # im Uhrzeigersinn ab oben
@dataclass(frozen=True)
class BoardGeometry: bull_r=6.35; outer_bull_r=15.9; triple_inner_r=99.0; triple_outer_r=107.0;
                     double_inner_r=162.0; double_outer_r=170.0
segment_at(x_mm, y_mm, geometry=BoardGeometry()) -> str   # "S20", "D20", "T20", "S25", "D25", "MISS"
wire_distance_mm(x_mm, y_mm, geometry=...) -> float        # Abstand zur nächsten Feldgrenze
sector_point(sector: int, radius_mm: float) -> tuple[float, float]

# model.py
@dataclass(frozen=True)
class CameraCalibration:
    camera_id: str; homography: np.ndarray; image_size: tuple[int, int]; created_at: str
    rms_px: float | None; source: str
    def to_image(self, points_mm) -> np.ndarray
    def to_board(self, points_px) -> np.ndarray
    def mm_per_px(self, point_mm) -> float

load_calibration(path) -> CameraCalibration        # board.json; CalibrationError bei Fehlen, Form, Singularität
load_calibrations(directory) -> dict[str, CameraCalibration]

# validate.py
class CalibrationStatus(Enum): GUELTIG, GESPIEGELT, ORIENTIERUNG_UNKLAR, DRIFT, UNGUELTIG
@dataclass(frozen=True)
class ValidationResult: status: CalibrationStatus; rotation_steps: int | None; details: str
is_mirrored(calibration) -> bool                    # Umlaufsinn 20 → 6 → 3 im Bild
validate_orientation(calibration, frame) -> ValidationResult
# Prüft farblich an Rot/Grün-Abfolge der Doppel- und Triple-Ringe je Sektor und vergleicht mit dem
# für jede der 20 Rotationen erwarteten Muster. Kleiner Fitfehler allein ist nie Beweis (SYS-11).

# session.py
@dataclass(frozen=True)
class SessionCalibration: base: CameraCalibration; homography: np.ndarray; correction: np.ndarray; drift_px: float
compensate(base, reference_image, frame, config=DriftConfig()) -> SessionCalibration
# Bestimmt Referenz→aktuelles Bild per SIFT nur im Board-Bereich; gilt nur im Speicher.
# Die gespeicherte Kalibrierung wird nie verändert. Über max_drift_px: CalibrationError.
```

Regeln:
- Gespiegelte Bilder: `is_mirrored` beschreibt nur den Umlaufsinn. Eine nachweislich korrekt umgerechnete Spiegelung darf gültig sein (SYS-10), `validate_orientation` entscheidet.
- `segment_at` mit Grenzwerten: genau auf dem Radius gehört zum äußeren Feld; Sektorwinkel exakt ±9° um die Mitte, Grenzwinkel zum im Uhrzeigersinn folgenden Sektor.
- Eine Auto-Rekalibrierung während eines Spiels gibt es nicht.

## Festlegungen des Managers (05.11.2026)
- Exporte aus `localdarts_vision.calibration`: `CalibrationError`, `DriftConfig(max_drift_px=12.0)`, `compensate`, `load_calibration`, `load_calibrations`, `is_mirrored`, `validate_orientation`, `CalibrationStatus`. `load_calibrations` erwartet `<dir>/<Kamera>/board.json`. `to_image`/`to_board` nehmen `(N, 2)`-Arrays.
- `drift_px` ist die größte Verschiebung der Board-Stützpunkte unter der Korrektur.
- **Grenze im MVP:** Die Farbprüfung erkennt Drehungen um ungerade Sektorzahlen. Gerade Drehungen sind allein farblich nicht erkennbar. Das ist für vorhandene, per Overlay geprüfte Kalibrierungen hinnehmbar; die automatische Erstkalibrierung (P2) braucht eine Zahlenprüfung.
- Referenz für `compensate` ist das zur Kalibrierung gehörende `board_reference.png`.

## Nachtrag Version 2 (Review 1, 05.11.2026)
- `validate_orientation(calibration, frame, mirrored_input=False)`: Stimmen `is_mirrored(calibration)` und `mirrored_input` nicht überein, ist der Status `GESPIEGELT`. Nur mit `mirrored_input=True` und gespiegelter Homographie ist ein gespiegeltes Bild gültig (SYS-10). Das Farbmuster allein ist spiegelungssymmetrisch und beweist keine Spiegelung.
- Ringprüfung: Triple- und Doppelring getrennt (innen/außen Probepunkte, Einzelfeld-Gegenproben, Farbwechsel an den Sektorgrenzen bei +-7 Grad) plus Kantenanpassung (gemeinsame Verschiebung dx/dy, Versatz je Kante, RMS). Skalierung, Drehung um 6 Grad und Verschiebungen ab ca. 10 px sind nicht gültig. Gerade Sektordrehungen bleiben eine dokumentierte Grenze.
- Grenze: Eine Verschiebung von 5 px (ca. 2,6 mm) ist nicht von der Abweichung der echten Kalibrierungen zu trennen (gemessen am 05.11.: scheinbare Ringverschiebung S16 3,4 mm, S20 3,3 mm, S15 1,2 mm). Das Limit `MAX_TRANSLATION_MM` liegt daher bei 4,5 mm. Engere Prüfung erfordert eine genauere Neukalibrierung (P2).
- Geometrie: `triple_inner_r=99.4`, `triple_outer_r=107.4`, `double_inner_r=162.0`, `double_outer_r=170.0` (UKDA-Regel 4.1j, konventionelle Drähte). Gemessene scheinbare Farbbänder in den echten Leerbildern: Triple ca. 96,4-106,5 mm, Doppel ca. 159,3-170,0 mm (Kantenbreite durch Drahtdicke und Parallaxe ca. 9,7 mm statt 8 mm).
- `segment_at`: Sektorgrenzen mit Toleranz `ANGLE_EPS=1e-9` gegen Rundungsfehler. `wire_distance_mm`: Sektordrähte nur zwischen Außenbull und Doppelaußenring (begrenzte Segmente).
- `compensate`: Merkmale nur innerhalb 0,98 x `double_outer_r` (kein Rand); jedes Framemerkmal höchstens einmal; Mindestzahl (`MIN_MATCHES`, `MIN_INLIERS`), Mindestquote (`MIN_INLIER_RATIO`) und Verteilung (mindestens 3 von 4 Quadranten um den Bull mit je 8 Inliern, nur Inlier mit Abstand >= 40 mm vom Bull). Sonst `CalibrationError`.

## Nachtrag Version 3 (Review 3: Basiswert je Kamera)
- `measure_geometry(calibration, frame) -> GeometryMeasurement(geometry_error_mm, sectors_used, per_sector)`: je Sektor radiale Abweichung der äußeren Doppelkante (Median über 5 Strahlen) und tangentiale Abweichung des Sektordrahts bei 130 mm; `geometry_error_mm` ist das 90-%-Quantil von sqrt(radial² + tangential²) über die Sektoren (`None`, wenn weniger als 14 von 20 auswertbar).
- `CalibrationBaseline(camera_id, geometry_error_mm, measured_at, calibration_created_at, per_sector_mm=None)`, `make_baseline`, `save_baseline(path, baseline)` (atomar, eigene Datei, nie `board.json`), `load_baseline(path)`. Passen `camera_id` oder `calibration_created_at` nicht zur Kalibrierung, ist der Basiswert ungültig (`UNGUELTIG`).
- `validate_orientation(calibration, frame, mirrored_input=False, baseline=None)` liefert zusätzlich `geometry_error_mm` und `baseline_used`. Mit Basiswert: GUELTIG nur, wenn das 90-%-Quantil der Differenzvektoren je Sektor gegen den Basiswert höchstens `MAX_BASELINE_DELTA_MM = 1,5` beträgt (der skalare Wert allein genügt nicht: eine Verschiebung kann ihn senken, gemessen an echten Kalibrierungen). Ohne Basiswert: `geometry_error_mm <= MAX_ABSOLUTE_ERROR_MM = 8,0` (deckt die echten Kalibrierungen: 6,7 / 6,2 / 2,6 mm).
- Grenze: Die Prüfung erkennt Veränderung gegenüber dem Basiswert und beweist keine absolute Genauigkeit. Ohne Basiswert bleibt eine Lücke für anisotrope Skalierung unter etwa 2,5 %. Die echte Abweichung von 2 bis 7 mm am Doppelring ist vermutlich fehlende Linsenentzerrung (eigenes Paket). Die bisherigen Prüfungen (Probepunkte, Kantenanpassung) bleiben als grobe Vorstufe.

## Nachtrag Version 4 (Review 4)
- Basiswert: `per_sector_mm` ist Pflicht (kein skalarer Rückfall); nicht endliche Zahlen, fehlende oder weniger als 14 auswertbare Sektoren werden beim Laden abgelehnt. Mit Basiswert werden mindestens 14 gemeinsame auswertbare Sektoren und ein endliches Vergleichsergebnis verlangt, sonst nicht GUELTIG.
- Bindung: `CalibrationBaseline` enthält zusätzlich `homography_hash` (SHA-256 über die auf `h[2,2]` normalisierte, auf 8 signifikante Stellen formatierte Homographie) und `image_size`. Stimmen Kamera-ID, Erstellungszeit, Hash oder Bildgröße nicht, ist das Ergebnis `UNGUELTIG`; diese Prüfung läuft vor allen anderen.
- Drahtmessung: Profile mit zusätzlichen Übergängen (Verdeckung, z. B. Darts; Schmitt-Trigger-Zählung) werden ausgeschlossen, die übrigen Sektoren zählen.
- Belichtung: Einzelfeldhelligkeit wird auf einen Zielwert normiert, gesättigte Kanäle fließen nicht in die Helligkeit ein; die Ringkante nutzt Rot/Grün oder ersatzweise Helligkeit; die Probepunktschwelle ist relativ zum gemessenen Ringkontrast.

**Bekannte Grenze (Manager-Entscheidung):** Bei einem starken Helligkeitssprung ab etwa +35 % mit Kanalsättigung kann eine unveränderte Kalibrierung als `ORIENTIERUNG_UNKLAR` abgelehnt werden. Das ist die sichere Richtung: Die Automatik bleibt gesperrt, das Spiel ist manuell bedienbar. Der Lichtring liefert feste Beleuchtung; der Fall tritt im Regelbetrieb nicht auf.
