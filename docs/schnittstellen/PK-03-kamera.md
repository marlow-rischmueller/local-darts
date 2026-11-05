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

## Nachtrag Version 2 (Nachbesserung nach Review 1)

Version 1 oben bleibt als Ausgangsstand stehen; wo Version 2 abweicht, gilt Version 2.

**identity.py**
- Die Homographie wird nur aus Merkmalen im Board-Bereich bestimmt: konvexe Hülle der Referenz-`points`, vom Schwerpunkt aus um 15 % vergrößert (`BOARD_REGION_SCALE`). Hintergrund außerhalb zählt weder als Inlier noch für die Homographie.
- Räumliche Abdeckung: Die Inlier (in Referenzkoordinaten) müssen in mindestens 3 von 4 Quadranten um den Schwerpunkt liegen, je Quadrant mindestens `MIN_INLIERS_PER_QUADRANT` (8). Sonst gilt das Paar als kein Treffer (`inliers=0`, `drift_px=None`).
- Spannen die Referenzpunkte keine Fläche auf (weniger als 3 oder kollinear), liefert die Referenz nie einen Treffer.
- Folge für die Praxis: `min_inliers=150` zählt jetzt Inlier im Board-Bereich. Ob die Echtbilder das erreichen, ist am Dell/mit Echtaufnahmen zu prüfen.

**health.py**
- Empfangszeit und Zeit des letzten NEUEN Inhalts werden getrennt geführt. Identische Wiederholungen (gleiche Prüfsumme wie das Vorbild-Bild) erneuern die Inhaltsfrische nicht; ein Bild wird nach `stale_after_s` ohne neuen Inhalt `NICHT_FRISCH`, auch bei langsamer Wiederholung und unabhängig von `freeze_after_frames`.
- `snapshot()`: `last_age_s` = Alter des letzten neuen Inhalts; neu `received_age_s` (letzter Empfang) und `baseline_trusted`.
- Neu: `observe_detailed(frame) -> Observation(status, new_content, content_at, failed)`; `observe` bleibt und liefert `.status`.
- Kaltstart: Ohne vertrauenswürdiges Vorbild ist kein Bild `FRISCH`, bis `COLD_START_CLEAN_FRAMES` (3) aufeinanderfolgende NEUE Bilder ohne Bandmuster vorlagen. Wiederholungen zählen nicht; Schwarz, Beschädigung und Lesefehler setzen die Zählung zurück. Ohne Vorbild wird zusätzlich absolut geprüft, ob die untersten `MAGENTA_ABS_BAND_ROWS` (3) Zeilen des Vorschaubilds zu mindestens `MAGENTA_ABS_ROW_SHARE` (0,75) von Magenta dominiert sind (R und B je um `MAGENTA_ABS_MIN_EXCESS` (30) über G, oberste Zeile nicht), und das Bandmuster wird auch in Gegenrichtung gesucht (das bisherige Vergleichsbild war dann beschädigt und wird ersetzt). Bei gleichem Zustand nach dem Kaltstart gilt wie bisher nur der Vergleich mit dem Vorbild.

**rig.py**
- Bild, Zeit (Inhaltszeit nach Uhr der `FrameHealth`) und Status werden unter einem Lock gemeinsam veröffentlicht.
- `latest(device)` liefert nur ein aktuell frisches Bild, sonst `None`; auch nach Stillstand, Ausfall und `stop`. Ein Ausfall verwirft das gehaltene Bild.
- Neu: `frames() -> dict[int, tuple[np.ndarray, float]] | None` liefert einen konsistenten Gesamtsatz oder `None` (auch ohne Geräte, vor `start`, nach `stop`). `all_fresh()` wahr heißt: `latest` liefert für jedes Gerät ein Bild.
- Generation: Jedes Gerät hat `generation`, die bei jedem Lesefehler (Rückgabe `False`/`None`/fehlerhaftes Array, Ausnahme in `read`) oder Ausfall (Öffnen fehlgeschlagen oder abgelaufen) steigt. Neu: `generation(device)`, `confirm_identity(device, generation) -> bool` (nur die aktuelle Generation), `identity_valid(device)`, `ready()` (= alle Geräte frisch und Identität der aktuellen Generation bestätigt; vor der ersten Bestätigung falsch). `snapshot()` enthält je Gerät `generation` und `identity_valid`.
- Ablauf für Verbraucher: Generation lesen, DANN `frames()` holen, `identify` ausführen, `confirm_identity(device, generation)` je Gerät aufrufen. Ein Fehler dazwischen lässt die Bestätigung scheitern (sicher). Ein Stillstand ohne Lesefehler erhöht die Generation nicht.
- Öffnen: Ein einziger Öffner-Thread öffnet die Geräte nacheinander in Listenreihenfolge, jede Öffnung in einem Hilfsthread mit Zeitgrenze (`open_timeout_s`, Standard 10 s). Nach Ablauf gilt das Gerät als `AUSGEFALLEN` (Generation steigt, `reader_stuck` wahr, solange der Aufruf hängt) und das nächste wird geöffnet. Die Fabrik wird nie von zwei Wartenden parallel aufgerufen; einzig ein nicht abbrechbarer, abgelaufener Aufruf kann noch laufen. Kehrt dessen Handle später doch zurück, wird es sofort freigegeben und nie gelesen. Abgelaufene Geräte werden nicht automatisch erneut geöffnet. `stop` während des Öffnens ist sicher (es wird kein weiteres Gerät geöffnet, ein spät zurückkehrendes Handle wird freigegeben).
- Hängender Treiber: Es gibt keine Geräteprozesse. Ein dauerhaft blockiertes `read`/`open` lässt sich nicht abbrechen; es wird als `reader_stuck=True` gemeldet (`read` länger als `stuck_after_s`, Standard 3 s; abgelaufenes Öffnen; nach `stop` jeder noch lebende Thread). `stop` kehrt nach höchstens `stop_timeout_s` (Standard 3 s) zurück. **Die Freigabe des Handles erfolgt in diesem Fall erst mit dem Prozessende; die App muss dem Nutzer dann einen Neustart anzeigen.**
- Konstruktor: neue Schlüsselwortargumente `open_timeout_s`, `stuck_after_s`, `stop_timeout_s`.

**Bekannte Grenze:** Ein Gerät, das nur stillsteht und danach ohne Lesefehler wieder Bilder liefert (z. B. Hub-Pause), erhöht die Generation nicht; die Identität gilt weiter, die Bilder sind in der Zwischenzeit `NICHT_FRISCH`.

**Bekannte Grenze (Referenz):** Eine von Beginn an durchgehend beschädigte Bildfolge kann als Vorbild (vertrauenswürdige Referenz) übernommen werden. M1b zeigte nur sporadische Schäden; `identify` gegen die Referenz ist die zweite Hürde. Ein Bildstreifen unter dem Prüfbereich bleibt unentdeckt.

**Bekannte Grenze (Öffnen beim Stop, Manager-Entscheidung):** Zwischen der Prüfung unter dem Rig-Lock und dem Eintritt in die Fabrik bleibt ein unvermeidbares Fenster, solange die Fabrik nicht unter dem Lock läuft; das würde `stop()` blockieren. Wird dieses Fenster getroffen, gilt der Aufruf als bereits laufend: Das Handle wird bei Rückkehr sofort freigegeben und nie gelesen. Im schlimmsten Fall ist eine Kamera nach `stop()` kurz geöffnet.
