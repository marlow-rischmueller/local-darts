# PK-03 Schnittstelle Kamerabetrieb (Version 1)

Paket `localdarts_vision.cameras`. Nur numpy und OpenCV (gepinnt). Hardware ist über eine Fabrik injizierbar; Tests laufen ohne Kameras. Grundlage: E-03, Anforderungen CAM-001…007, CAM-BASE-001, Fälle EVT-15, EVT-16.

```python
# identity.py
@dataclass(frozen=True)
class Reference: camera_id: str; image: np.ndarray; points: np.ndarray   # Nx2 Kalibrierpunkte im Bild

load_references(directory) -> dict[str, Reference]
# Erwartet <dir>/<camera_id>/board_reference.png und board.json mit {"points": {name: [x, y]}}

@dataclass(frozen=True)
class IdentityConfig: min_inliers: int = 150; min_ratio: float = 3.0; max_drift_px: float = 12.0

class IdentityStatus(Enum): EINDEUTIG, MEHRDEUTIG, UNBEKANNT

@dataclass(frozen=True)
class CameraMatch: device: int; camera_id: str | None; inliers: int; runner_up: int; drift_px: float | None

@dataclass(frozen=True)
class IdentityResult: status: IdentityStatus; assignment: dict[str, int]; matches: tuple[CameraMatch, ...]

identify(frames: dict[int, np.ndarray], references: dict[str, Reference], config=IdentityConfig()) -> IdentityResult
# EINDEUTIG nur, wenn jede Referenz genau einem Gerät zugeordnet ist (bijektiv), jedes min_inliers
# erreicht, inliers/runner_up >= min_ratio gilt und drift_px <= max_drift_px bleibt.
# Zwei Geräte mit derselben Referenz: MEHRDEUTIG, assignment leer. Zu wenige Treffer: UNBEKANNT.
# Nie eine Zuordnung raten; DSHOW-Indizes haben keine eigene Bedeutung.

# health.py
class FrameStatus(Enum): FRISCH, NICHT_FRISCH, SCHWARZ, BESCHAEDIGT, AUSGEFALLEN

class FrameHealth:
    def __init__(self, stale_after_s=0.5, freeze_after_frames=15, black_mean=8.0, clock=time.monotonic)
    def observe(self, frame: np.ndarray | None) -> FrameStatus
    def status(self) -> FrameStatus        # berücksichtigt Alter des letzten Bildes über clock
    def snapshot(self) -> dict             # frames, failures, repeats, fps, last_age_s, status
# Offenes Handle ohne neue Bilder: NICHT_FRISCH. Identische Bilder über freeze_after_frames: NICHT_FRISCH.
# Magenta-Einbruch ab einer Zeile (M1b E-5) und None: BESCHAEDIGT bzw. AUSGEFALLEN.

# rig.py
class CameraRig:
    def __init__(self, devices: Sequence[int], open_camera: Callable[[int], CameraHandle],
                 health_factory=FrameHealth)
    def start(self) -> None
    def stop(self) -> None                 # gibt alle Handles frei, auch nach Fehlern
    def latest(self, device: int) -> tuple[np.ndarray, float] | None   # Bild, monotone Zeit
    def snapshot(self) -> dict[int, dict]
    def all_fresh(self) -> bool

def open_dshow(index: int) -> CameraHandle  # MJPG 1280×720 30 fps, Parameter beim open (bewährter M1a-Pfad)
```

Regeln:
- Je Gerät ein Lesethread, der nur das neueste Bild behält. Stockt ein Gerät, stoppt das die anderen nicht (EVT-15).
- `CameraHandle` entspricht der von `recording/live.py` genutzten Teilmenge von `cv2.VideoCapture`; vorhandene Kameraöffnung wiederverwenden, nicht duplizieren.
- Ein Ausfall sperrt nur über den Status; `CameraRig` trifft keine Spielentscheidung (CAM-005, CAM-007). Kein Rig-Start darf die App bei null Kameras abbrechen.
- Ein wiedergekehrtes Gerät gilt erst nach neuem `identify` als gültig (CAM-006, EVT-16).
