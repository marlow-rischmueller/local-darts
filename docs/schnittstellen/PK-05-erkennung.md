# PK-05 Schnittstelle Erkennung (Version 1)

Paket `localdarts_vision.detection`. Nur numpy und OpenCV. Keine Thread-, Uhr- oder Kamera-Abhängigkeit: Alles läuft als reine Funktionen und ein Automat, der Bilder und Zeiten übergeben bekommt, damit Replay Live-Kameras ersetzt. Anforderungen: DET-BASE-001/002, GAME-007/008, Fälle EVT-05, 06, 07, 15.

## Teil a: Dart aus Vorher-/Nachher-Bildern

```python
@dataclass(frozen=True)
class DetectionConfig:
    diff_threshold: int = 25; min_area_px: int = 120; max_area_px: int = 60000
    agreement_mm: float = 6.0; ...        # alle Schwellen benannt, keine Magie im Code

@dataclass(frozen=True)
class CameraObservation:
    camera_id: str; found: bool; reason: str; area_px: int
    tip_px: tuple[float, float] | None
    axis_px: tuple[tuple[float, float], tuple[float, float]] | None   # zwei Punkte der Schaftachse
    tip_mm: tuple[float, float] | None
    axis_mm: tuple[tuple[float, float], tuple[float, float]] | None    # Achse in der Board-Ebene

observe_camera(before, after, calibration, config=DetectionConfig()) -> CameraObservation
```
- Differenz vor/nach, Vordergrund, größte zusammenhängende, längliche Struktur.
- Die Schaftachse wird robust gefittet (PCA oder Hough). Die Spitze ist das boardseitige Ende der Achse.
- Sehr große Differenzen (Hand, Beleuchtung) ergeben `found=False`, `reason="zu_gross"`.

```python
class DartQuality(Enum): SICHER, UNSICHER, KEIN_TREFFER

@dataclass(frozen=True)
class FusedDart:
    quality: DartQuality; x_mm: float | None; y_mm: float | None; segment: str | None
    used_cameras: tuple[str, ...]; spread_mm: float | None; wire_distance_mm: float | None
    observations: tuple[CameraObservation, ...]

fuse(observations, config=DetectionConfig()) -> FusedDart
```
- Die Achsen werden in der Board-Ebene geschnitten. Je Kamerapaar entsteht ein Schnittpunkt mit Fehler = Abstand zu den Einzelspitzen der beteiligten Kameras. Gewählt wird das Paar mit dem kleinsten Fehler (Grundlage: Autodarts-Auswertung im Altbericht, eigene Umsetzung).
- Fast parallele Achsen liefern keinen Schnittpunkt. Dann gilt die Mitte der zwei einigsten Einzelspitzen.
- `SICHER` nur, wenn mindestens zwei Kameras innerhalb `agreement_mm` übereinstimmen. Eine einzelne Kamera: `UNSICHER`. Keine: `KEIN_TREFFER`, `segment=None`. Es wird nie ein Treffer erfunden.
- Liegt die Position näher als `spread_mm` an einem Draht: `UNSICHER`, wahrscheinlichster Wert bleibt.

## Teil b: Zustandsautomat

```python
class BoardObservation(Enum): LEER, BELEGT, TEILENTNAHME, UNBEKANNT

@dataclass(frozen=True)
class DartDetected: at: float; dart: FusedDart
@dataclass(frozen=True)
class BoardChanged: at: float; board: BoardObservation; evidence: str

class DetectionMachine:
    def __init__(self, calibrations, config=MachineConfig())
    def set_empty_reference(self, frames: dict[str, np.ndarray]) -> None
    def feed(self, frames: dict[str, np.ndarray] | None, at: float) -> list[DartDetected | BoardChanged]
    def reset_visit(self) -> None
    @property
    def state(self) -> str
```
- Zustände: `RUHE`, `BEWEGUNG`, `BEREIT_ZUR_AUSWERTUNG`, `ENTNAHME`, `GESPERRT`.
- `frames=None` oder fehlende Kamera: `BoardChanged(UNBEKANNT)`, keine Treffer und kein `LEER` (EVT-15).
- Nach Bewegung wird gewartet, bis `settle_s` lang keine Änderung vorliegt. Danach Vergleich mit dem letzten ruhigen Stand.
- Kleine, längliche Änderung: `DartDetected`. Große Änderung mit Rückkehr zur Leer-Referenz: `BoardChanged(LEER)`.
- `LEER` nur, wenn alle Kameras aktuell sind und über `empty_confirm_s` Sekunden nahe an der Leer-Referenz liegen. Timeouts erzeugen nie `LEER` (EVT-06).
- Teilweise Rückkehr zur Referenz: `TEILENTNAHME` (EVT-05). Große Abdeckung ohne Rückkehr: `UNBEKANNT`.
- Ein bereits gemeldeter Dart wird bei Bewegung anderer Darts nicht doppelt gemeldet.
- Der Automat kennt keine Spielregeln, Spieler oder Visits.
