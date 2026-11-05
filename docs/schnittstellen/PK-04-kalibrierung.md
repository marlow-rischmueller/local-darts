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
